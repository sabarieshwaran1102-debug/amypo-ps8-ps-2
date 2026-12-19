"""
FastAPI route definitions — official PS8 & PS2 API contracts plus unified
persistent AMYPO endpoints.

Preserved official contracts:
  POST /api/v1/generate   (exact 3-key body by default + X-AMYPO-Run-Id header)
  POST /api/v1/verify     (accepts both AMYPO schema and official PS2 response_text/source_context)
  GET  /api/v1/domains
  GET  /api/v1/health

Unified persistent endpoints:
  Auth (env-gated via AUTH_ENABLED): /auth/status, /auth/register, /auth/login, /auth/me
  Dashboard:        GET /dashboard/stats
  Runs & History:   GET /runs, GET /runs/{run_id}, GET /runs/{run_id}/candidates
                    PATCH /runs/{run_id}/candidates/{candidate_id}
                    POST /runs/{run_id}/candidates/bulk-approve
                    POST /runs/{run_id}/candidates/{candidate_id}/regenerate
                    POST /runs/{run_id}/verify
                    GET /runs/{run_id}/candidates/{candidate_id}/verification-history
                    GET /runs/{run_id}/export/{json|csv|lms}?approved_only=...
  Generation Jobs:  POST/GET /generation-jobs, GET /generation-jobs/{job_id}, POST .../cancel
  Question Library: GET /questions
  Assessments:      POST /assessment, GET /assessments, GET/PATCH /assessments/{id}
  Reviews & Repair: /reviews, /verification/reviews, /verification/history, /repairs
"""

import csv
import io
import json
import logging
from typing import Any, List, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from apps.api.backup import DEFAULT_BACKUP_DIR, list_backups
from apps.api.observability import log_event
from apps.api.database import get_db
from apps.api.dependencies import (
    get_generation_integration_repository,
    get_orchestrator,
    get_repair_repository,
    get_repository,
    get_verification_repository,
)
from apps.api.models import CodingExecutionResultDB, QuestionVariationDB, UserDB
from apps.api.repository import (
    AssessmentRepository,
    GenerationIntegrationRepository,
    GenerationJobRepository,
    GenerationRepository,
    RepairRepository,
    VerificationRepository,
)
from apps.api.security import (
    VALID_ROLES,
    create_access_token,
    ensure_owner_or_admin,
    ensure_role,
    get_current_user_optional,
    hash_password,
    verify_password,
)
from apps.evaluator.code_sandbox import CodeSandboxService
from apps.orchestrator.candidate_verification import CandidateVerificationService
from apps.orchestrator.interfaces import OrchestratorInterface
from apps.orchestrator.jobs import signal_cancel, submit_generation_job
from apps.verification.consistency import compare_samples, compare_samples_semantic
from apps.verification.evaluation import (
    answer_correctness,
    answer_relevance,
    context_precision,
    context_recall,
)
from apps.verification.service import VerificationService
from packages.common.config import settings
from packages.schemas.models import (
    DomainInfo,
    DomainListResponse,
    GenerationIntegrationRecord,
    GenerationRequest,
)

logger = logging.getLogger("amypo.api.routes")
router = APIRouter(prefix="/api/v1", tags=["AMYPO Unified API"])

_ALLOWED_QUESTION_TYPES = {"quantitative", "mcq", "fill_blank", "coding", "descriptive"}


# ------------------------------------------------------------------ schemas

class AuthRegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    username: str = Field(..., min_length=2, max_length=100)
    password: str = Field(..., min_length=8, max_length=128)
    role: str = Field(default="instructor")


class AuthLoginRequest(BaseModel):
    username_or_email: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class VerificationRequest(BaseModel):
    # AMYPO schema fields
    question: Optional[str] = None
    answer: Optional[str] = None
    domain: Optional[str] = None
    evidence: Optional[List[dict]] = None
    # Official PS2 v1.0 schema aliases
    response_text: Optional[str] = None
    source_context: Optional[List[Any]] = None
    samples: Optional[List[str]] = Field(default=None, min_length=2, max_length=10)
    semantic_consistency: bool = False
    allow_deterministic_nli_fallback: bool = True
    top_k: int = Field(default=5, ge=1, le=20)


class EvaluationRequest(BaseModel):
    question: str = Field(..., min_length=1)
    answer: str = Field(..., min_length=1)
    reference_answer: Optional[str] = None
    evidence: List[dict] = Field(default_factory=list)
    reference_evidence: Optional[List[dict]] = None
    domain: Optional[str] = None


class ConsistencyRequest(BaseModel):
    samples: List[str] = Field(..., min_length=2, max_length=10)
    semantic: bool = False
    allow_deterministic_nli_fallback: bool = True


class VerificationReviewRequest(BaseModel):
    decision: str = Field(..., pattern="^(approved|rejected|corrected)$")
    notes: Optional[str] = Field(default=None, max_length=2000)


class RepairRequest(BaseModel):
    candidate_id: str = Field(..., min_length=1)
    generation_job_id: Optional[str] = None
    original_question: str = Field(..., min_length=1)
    original_answer: str = Field(..., min_length=1)
    failed_validation: str = Field(..., min_length=1)
    failure_explanation: str = Field(..., min_length=1)
    affected_dimension: Optional[str] = None
    repair_strategy: str = Field(..., min_length=1)
    repaired_question: Optional[str] = None
    repaired_answer: Optional[str] = None
    attempt_number: int = Field(..., ge=1)
    validation_result: Optional[dict] = None


class CandidateApprovalRequest(BaseModel):
    approval_status: str = Field(..., pattern="^(pending|approved|rejected)$")


class BulkApproveRequest(BaseModel):
    candidate_ids: Optional[List[str]] = None
    only_verified: bool = False


class RunVerifyRequest(BaseModel):
    candidate_ids: Optional[List[str]] = None
    only_accepted: bool = True
    semantic_consistency: bool = False
    allow_deterministic_nli_fallback: bool = True
    force_rerun: bool = False


class GenerationJobRequest(BaseModel):
    seed_question: str = Field(..., min_length=1)
    domain: str = Field(..., min_length=1)
    count: int = Field(default=10, ge=1, le=60)
    target_difficulty: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    question_type: str = Field(default="quantitative")
    topic: Optional[str] = Field(default=None, max_length=255)
    subtopic: Optional[str] = Field(default=None, max_length=255)
    learning_objective: Optional[str] = Field(default=None, max_length=1000)
    auto_verify: bool = False
    semantic_consistency: bool = False


class AssessmentRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=255)
    domain: str = Field(..., description="Academic domain")
    topic: str = Field(default="Core Principles", description="Specific subtopic")
    total_questions: int = Field(default=20, ge=1, le=100)
    difficulty_distribution: dict = Field(
        default={"easy": 0.34, "medium": 0.33, "hard": 0.33},
        description='Fraction per level, e.g. {"easy":0.3,"medium":0.5,"hard":0.2}',
    )
    question_types: List[str] = Field(
        default=["mcq", "fill_blank", "coding", "descriptive"],
        description="Question types to include",
    )
    learning_objective: Optional[str] = Field(default=None)
    bloom_level: str = Field(default="Apply")
    source_variation_ids: Optional[List[str]] = Field(
        default=None,
        description="Optional persisted question variation IDs to assemble into the assessment.",
    )


class AssessmentUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=255)
    approval_status: Optional[str] = Field(default=None, pattern="^(draft|pending|approved|rejected)$")
    question_order: Optional[List[str]] = None


class CodingTestCaseInput(BaseModel):
    input: str = Field(default="")
    expected_output: str = Field(default="")
    is_hidden: bool = False


class CodingExecuteRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=32768)
    test_cases: List[CodingTestCaseInput] = Field(default_factory=list, max_length=50)
    function_signature: Optional[str] = Field(default=None, max_length=255)
    timeout_seconds: float = Field(default=5.0, ge=0.5, le=15.0)
    run_id: Optional[str] = None
    candidate_id: Optional[str] = None
    variation_id: Optional[str] = None


# ------------------------------------------------------------------ domains

AVAILABLE_DOMAINS = [
    DomainInfo(id="cs",      name="Computer Science",       description="Algorithms, data structures, software engineering"),
    DomainInfo(id="physics", name="Physics",                description="Classical mechanics, electromagnetism, thermodynamics"),
    DomainInfo(id="math",    name="Mathematics",            description="Calculus, linear algebra, probability, statistics"),
    DomainInfo(id="ee",      name="Electrical Engineering", description="Circuit analysis, signal processing, digital logic"),
    DomainInfo(id="chem",    name="Chemistry",              description="Stoichiometry, reaction kinetics, thermodynamics"),
]

_DOMAIN_LOOKUP = {}
for _d in AVAILABLE_DOMAINS:
    _DOMAIN_LOOKUP[_d.id.lower()] = _d.name
    _DOMAIN_LOOKUP[_d.name.lower()] = _d.name


def _resolve_domain(domain: str) -> str:
    resolved = _DOMAIN_LOOKUP.get((domain or "").strip().lower())
    if resolved is None:
        raise HTTPException(
            status_code=422,
            detail=f"domain must be one of: {', '.join(d.name for d in AVAILABLE_DOMAINS)}",
        )
    return resolved


def _resolve_question_type(qt: Optional[str]) -> str:
    normalized = (qt or "quantitative").strip().lower()
    if normalized not in _ALLOWED_QUESTION_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"question_type must be one of: {', '.join(sorted(_ALLOWED_QUESTION_TYPES))}",
        )
    return normalized


def _normalize_source_context(source_context: Optional[List[Any]]) -> Optional[List[dict]]:
    if source_context is None:
        return None
    normalized: List[dict] = []
    for idx, item in enumerate(source_context):
        if isinstance(item, dict):
            normalized.append(item)
        elif isinstance(item, str) and item.strip():
            normalized.append({
                "id": f"ctx-{idx + 1}",
                "text": item.strip(),
                "metadata": {"source": f"supplied_context_{idx + 1}", "text": item.strip()},
            })
    return normalized


def _verify_candidates_for_run(
    run_id: str,
    *,
    db: Session,
    integ_repo: GenerationIntegrationRepository,
    candidate_ids: Optional[List[str]] = None,
    only_accepted: bool = True,
    semantic_consistency: bool = False,
    allow_deterministic_nli_fallback: bool = True,
    force_rerun: bool = False,
) -> dict[str, Any]:
    """Verify candidates strictly against their own persisted RAG evidence."""
    all_records = integ_repo.list_for_run(run_id)
    if not all_records:
        raise HTTPException(status_code=404, detail="No integration evidence records found for this run.")

    accepted_cand_ids = None
    if only_accepted:
        rows = (
            db.query(QuestionVariationDB.candidate_id)
            .filter(
                QuestionVariationDB.run_id == run_id,
                QuestionVariationDB.is_accepted == 1,
                QuestionVariationDB.candidate_id.is_not(None),
            )
            .all()
        )
        accepted_cand_ids = {r[0] for r in rows}

    # Resolve UI variation UUIDs to integration candidate_ids if needed.
    resolved_filter = None
    if candidate_ids:
        id_rows = (
            db.query(QuestionVariationDB.id, QuestionVariationDB.candidate_id)
            .filter(QuestionVariationDB.run_id == run_id)
            .all()
        )
        var_to_cand = {vid: cid for vid, cid in id_rows if cid}
        resolved_filter = {var_to_cand.get(x, x) for x in candidate_ids}

    targets = []
    for rec in all_records:
        cid = rec["candidate_id"]
        if resolved_filter is not None and cid not in resolved_filter:
            continue
        if resolved_filter is None and accepted_cand_ids is not None and accepted_cand_ids and cid not in accepted_cand_ids:
            continue
        targets.append(rec)

    if not targets:
        raise HTTPException(status_code=404, detail="No matching candidates found to verify.")

    verifier = CandidateVerificationService(persistence_repository=integ_repo)
    results = []
    counts: dict[str, int] = {"completed": 0, "missing_evidence": 0, "verification_failed": 0, "skipped": 0}
    for stored in targets:
        if stored.get("verification_run_id") and not force_rerun:
            counts["skipped"] += 1
            results.append({
                "candidate_id": stored["candidate_id"],
                "status": stored["verification_status"],
                "verification_run_id": stored["verification_run_id"],
                "evidence_count": len(stored.get("retrieved_evidence") or []),
                "skipped": True,
            })
            continue
        rec_model = GenerationIntegrationRecord.model_validate(stored)
        result = verifier.verify_candidate(
            rec_model,
            semantic_consistency=semantic_consistency,
            allow_deterministic_nli_fallback=allow_deterministic_nli_fallback,
        )
        saved = integ_repo.save_verification(
            rec_model,
            result,
            allow_rerun=force_rerun,
        )
        counts[result.status] = counts.get(result.status, 0) + 1
        ver = saved.get("verification") or {}
        results.append({
            "candidate_id": stored["candidate_id"],
            "status": result.status,
            "verification_run_id": saved.get("verification_run_id"),
            "evidence_count": result.evidence_count,
            "reliability_score": (ver.get("reliability") or {}).get("score"),
            "verdict": (ver.get("reliability") or {}).get("verdict"),
            "error": result.error,
            "skipped": False,
        })

    return {
        "run_id": run_id,
        "verified_count": len(results) - counts["skipped"],
        "counts": counts,
        "results": results,
    }


def _safe_orchestrate(orchestrator: OrchestratorInterface, request: GenerationRequest, question_type: str):
    if question_type == "quantitative":
        return orchestrator.orchestrate_generation(request)
    return orchestrator.orchestrate_generation(request, question_type=question_type)


# ------------------------------------------------------------------ auth

@router.get("/auth/status", status_code=200)
def auth_status():
    return {"auth_enabled": settings.auth_enabled, "roles": sorted(VALID_ROLES)}


@router.post("/auth/register", status_code=201)
def register_user(request: AuthRegisterRequest, db: Session = Depends(get_db)):
    role = (request.role or "instructor").strip().lower()
    if role not in VALID_ROLES:
        raise HTTPException(status_code=422, detail=f"role must be one of: {', '.join(sorted(VALID_ROLES))}")
    email = request.email.strip().lower()
    username = request.username.strip()
    if db.query(UserDB).filter((UserDB.email == email) | (UserDB.username == username)).first():
        raise HTTPException(status_code=409, detail="A user with that email or username already exists.")
    # Prevent self-assigning admin when an admin already exists.
    if role == "admin" and db.query(UserDB).filter(UserDB.role == "admin").first():
        raise HTTPException(status_code=403, detail="Admin role cannot be self-assigned.")
    user = UserDB(
        email=email,
        username=username,
        password_hash=hash_password(request.password),
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.username, user.role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "username": user.username, "role": user.role},
    }


@router.post("/auth/login", status_code=200)
def login_user(request: AuthLoginRequest, db: Session = Depends(get_db)):
    key = request.username_or_email.strip()
    user = db.query(UserDB).filter(
        (UserDB.email == key.lower()) | (UserDB.username == key),
        UserDB.is_active.is_(True),
    ).first()
    if user is None or not verify_password(request.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials.")
    token = create_access_token(user.id, user.username, user.role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "username": user.username, "role": user.role},
    }


@router.get("/auth/me", status_code=200)
def get_me(user: Optional[UserDB] = Depends(get_current_user_optional)):
    if user is None:
        return {"authenticated": False, "auth_enabled": settings.auth_enabled, "user": None}
    return {
        "authenticated": True,
        "auth_enabled": settings.auth_enabled,
        "user": {"id": user.id, "email": user.email, "username": user.username, "role": user.role},
    }


# ------------------------------------------------------------------ verification (PS2)

@router.post("/verify", status_code=200)
def verify_response(
    request: VerificationRequest,
    repository: VerificationRepository = Depends(get_verification_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    """Verify claims conservatively against supplied evidence.

    Accepts both AMYPO ({question, answer, evidence}) and official PS2 v1.0
    ({response_text, source_context}) request formats.
    """
    resolved_answer = (request.answer or request.response_text or "").strip()
    if not resolved_answer:
        raise HTTPException(status_code=422, detail="Either 'answer' or 'response_text' is required.")
    if request.response_text is None:
        if request.question is None or not request.question.strip():
            raise HTTPException(status_code=422, detail="question cannot be empty.")
        resolved_question = request.question.strip()
    else:
        resolved_question = (request.question or "General factual verification request").strip()
        if not resolved_question:
            resolved_question = "General factual verification request"
    resolved_evidence = request.evidence if request.evidence is not None else _normalize_source_context(request.source_context)

    report = VerificationService().verify(
        question=resolved_question,
        answer=resolved_answer,
        domain=request.domain,
        evidence=resolved_evidence,
        top_k=request.top_k,
        comparison_samples=request.samples,
        semantic_consistency=request.semantic_consistency,
        allow_deterministic_nli_fallback=request.allow_deterministic_nli_fallback,
    )
    run = repository.save_report(report, owner_id=user.id if user else None)
    report["id"] = run.id
    report["created_at"] = run.created_at.isoformat() if run.created_at else None
    return report


@router.post("/evaluate", status_code=200)
def evaluate_response(
    request: EvaluationRequest,
    repository: VerificationRepository = Depends(get_verification_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    """Return reproducible, clearly-labelled verification metrics."""
    report = VerificationService().verify(
        question=request.question,
        answer=request.answer,
        domain=request.domain,
        evidence=request.evidence,
    )
    supported = [c for c in report["claims"] if c["status"] == "supported"]
    relevance = answer_relevance(request.question, request.answer)
    precision = context_precision(request.question, request.evidence)
    recall = context_recall(request.reference_evidence, request.evidence)
    correctness = answer_correctness(request.answer, request.reference_answer)
    payload = {
        "metrics": {
            "faithfulness": round(len(supported) / max(1, len(report["claims"])), 4),
            "answer_relevance": relevance["score"],
            "context_precision": precision["score"],
            "context_recall": recall["score"],
            "answer_correctness": correctness["score"],
            "citation_validity": round(sum(1 for c in report["claims"] if c.get("evidence")) / max(1, len(report["claims"])), 4),
        },
        "report": report,
        "explanations": {
            "answer_relevance": relevance,
            "context_precision": precision,
            "context_recall": recall,
            "answer_correctness": correctness,
        },
        "limitations": ["These are deterministic benchmark metrics, not validated RAGAS probabilities."],
    }
    run = repository.save_report(report, metrics=payload["metrics"], owner_id=user.id if user else None)
    payload["id"] = run.id
    payload["created_at"] = run.created_at.isoformat() if run.created_at else None
    return payload


@router.get("/verification/health", status_code=200)
def verification_health():
    return {
        "status": "available",
        "mode": "deterministic+optional_local_nli",
        "retrieval_configured": True,
        "official_ps2_aliases_supported": True,
    }


@router.post("/verification/consistency", status_code=200)
def verify_consistency(request: ConsistencyRequest):
    report = compare_samples(request.samples)
    if request.semantic:
        report["semantic_consistency"] = compare_samples_semantic(
            request.samples,
            allow_deterministic_fallback=request.allow_deterministic_nli_fallback,
        )
    return report


@router.get("/verification/history", status_code=200)
def verification_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    repository: VerificationRepository = Depends(get_verification_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    owner_scope = None if (user is None or user.role == "admin") else user.id
    reports, total = repository.list_reports(
        offset=(page - 1) * page_size,
        limit=page_size,
        owner_id=owner_scope,
    )
    return {
        "items": reports,
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": (total + page_size - 1) // page_size,
    }


# Static route MUST stay registered before /{verification_id}
@router.get("/verification/reviews", status_code=200)
def list_verification_reviews(
    repository: VerificationRepository = Depends(get_verification_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    owner_scope = None if (user is None or user.role == "admin") else user.id
    return {"reviews": repository.list_pending_reviews(owner_id=owner_scope)}


@router.get("/verification/{verification_id}", status_code=200)
def get_verification(
    verification_id: str,
    repository: VerificationRepository = Depends(get_verification_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    report = repository.get_report(verification_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Verification report not found.")
    ensure_owner_or_admin(user, repository.get_report_owner_id(verification_id))
    return report


@router.patch("/verification/reviews/{claim_id}", status_code=200)
def review_verification_claim(
    claim_id: str,
    request: VerificationReviewRequest,
    repository: VerificationRepository = Depends(get_verification_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    ensure_role(user, {"admin", "reviewer", "instructor"})
    result = repository.review_claim(claim_id, request.decision, request.notes)
    if result is None:
        raise HTTPException(status_code=404, detail="Verification claim not found.")
    log_event(
        "verification.claim_reviewed",
        operation="review_verification_claim",
        claim_id=claim_id,
        decision=request.decision,
    )
    return result


@router.get("/verification/reviews/{claim_id}/history", status_code=200)
def verification_review_history(
    claim_id: str,
    repository: VerificationRepository = Depends(get_verification_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    ensure_role(user, {"admin", "reviewer", "instructor"})
    if repository.get_claim(claim_id) is None:
        raise HTTPException(status_code=404, detail="Verification claim not found.")
    return {"history": repository.review_history(claim_id)}


@router.post("/repairs", status_code=201)
def save_repair(
    request: RepairRequest,
    repository: RepairRepository = Depends(get_repair_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    ensure_role(user, {"admin", "reviewer", "instructor"})
    payload = request.model_dump(exclude={"validation_result"})
    payload["validation_result_json"] = (
        json.dumps(request.validation_result, ensure_ascii=False)
        if request.validation_result is not None else None
    )
    return repository.serialize(repository.save(payload))


@router.get("/repairs/{candidate_id}", status_code=200)
def get_repairs(
    candidate_id: str,
    repository: RepairRepository = Depends(get_repair_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    ensure_role(user, {"admin", "reviewer", "instructor"})
    return {"repairs": repository.list_for_candidate(candidate_id)}


# ------------------------------------------------------------------ health & domains

@router.get("/health", status_code=200)
def health_check():
    """Health check reporting live provider, DB, RAG, and security mode."""
    llm_status = "mock"
    emb_status = "mock"

    if settings.llm_provider.lower() in {"local", "ollama"}:
        try:
            from packages.common.providers.local_provider import LocalLLMProvider
            llm_status = "available" if LocalLLMProvider().is_available() else "unavailable"
        except Exception:
            llm_status = "unavailable"

    if settings.embedding_provider.lower() in {"ollama", "local"}:
        try:
            from packages.common.providers.ollama_embedding_provider import OllamaEmbeddingProvider
            emb_status = (
                "available"
                if OllamaEmbeddingProvider(
                    base_url=settings.local_base_url,
                    model_name=settings.embedding_model,
                ).is_available()
                else "unavailable"
            )
        except Exception:
            emb_status = "unavailable"

    db_status = "ok"
    try:
        from apps.api.database import engine
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    return {
        "status": "healthy" if db_status == "ok" else "degraded",
        "version": "2.0.0",
        "phase": "Unified PS8 + RAG + PS2 Platform",
        "environment": settings.app_env,
        "auth_enabled": settings.auth_enabled,
        "rate_limit_enabled": settings.rate_limit_enabled,
        "providers": {
            "llm_provider": settings.llm_provider,
            "llm_model": settings.local_model,
            "llm_status": llm_status,
            "embedding_provider": settings.embedding_provider,
            "embedding_model": settings.embedding_model,
            "embedding_status": emb_status,
        },
        "database": db_status,
    }


@router.get("/health/live", status_code=200)
def liveness_check():
    """Lightweight liveness probe confirming the API process is responsive."""
    return {"status": "alive", "version": "2.0.0"}


@router.get("/health/ready", status_code=200)
def readiness_check():
    """Detailed readiness probe distinguishing API, DB, LLM, embeddings, RAG, verification, and sandbox."""
    from pathlib import Path

    db_status = "ok"
    try:
        from apps.api.database import engine
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"
        log_event("health.ready", level=logging.ERROR, status="error", operation="db_check", error_category="database")

    llm_status = "mock"
    if settings.llm_provider.lower() in {"local", "ollama"}:
        try:
            from packages.common.providers.local_provider import LocalLLMProvider
            llm_status = "available" if LocalLLMProvider().is_available() else "unavailable"
        except Exception:
            llm_status = "unavailable"

    emb_status = "mock"
    if settings.embedding_provider.lower() in {"ollama", "local"}:
        try:
            from packages.common.providers.ollama_embedding_provider import OllamaEmbeddingProvider
            emb_status = (
                "available"
                if OllamaEmbeddingProvider(
                    base_url=settings.local_base_url,
                    model_name=settings.embedding_model,
                ).is_available()
                else "unavailable"
            )
        except Exception:
            emb_status = "unavailable"

    chroma_dir = Path("data/chroma")
    kb_dir = Path("data/knowledge_base")
    rag_ready = chroma_dir.exists() or kb_dir.exists()
    sandbox_available = False
    try:
        sandbox_available = bool(CodeSandboxService().health().get("docker_available"))
    except Exception:
        sandbox_available = False

    components = {
        "api": "ready",
        "database": db_status,
        "llm_provider": llm_status,
        "embedding_provider": emb_status,
        "rag": "available" if rag_ready else "uninitialized",
        "verification": "available",
        "coding_sandbox": "docker_available" if sandbox_available else "unavailable",
    }
    is_ready = db_status == "ok"
    overall = "ready" if is_ready else "not_ready"
    if is_ready and (llm_status == "unavailable" or emb_status == "unavailable"):
        overall = "degraded"
    payload = {
        "status": overall,
        "ready": is_ready,
        "version": "2.0.0",
        "components": components,
    }
    return JSONResponse(status_code=200 if is_ready else 503, content=payload)


@router.get("/admin/backups", status_code=200)
def list_admin_backups(
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    """List available WAL-safe SQLite backups (admin-only when AUTH_ENABLED=true)."""
    ensure_role(user, {"admin"})
    log_event("backup.list", operation="list_admin_backups")
    return {"backup_dir": str(DEFAULT_BACKUP_DIR), "backups": list_backups(DEFAULT_BACKUP_DIR)}


@router.get("/domains", response_model=DomainListResponse, status_code=200)
def list_domains():
    """Return list of selectable academic domains (PS8 requirement: >= 5)."""
    return DomainListResponse(domains=AVAILABLE_DOMAINS)


# ------------------------------------------------------------------ dashboard stats

@router.get("/dashboard/stats", status_code=200)
def get_dashboard_stats(
    repository: GenerationRepository = Depends(get_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    owner_scope = None if (user is None or user.role == "admin") else user.id
    stats = repository.dashboard_stats(owner_id=owner_scope)
    stats["providers"] = {
        "llm_provider": settings.llm_provider,
        "llm_model": settings.local_model,
        "embedding_provider": settings.embedding_provider,
        "embedding_model": settings.embedding_model,
    }
    return stats


# ------------------------------------------------------------------ generate (PS8)

@router.post("/generate", status_code=200)
def generate_variations(
    request: GenerationRequest,
    response_obj: Response,
    question_type: Optional[str] = Query(
        default=None,
        description="Optional question type: mcq | fill_blank | coding | descriptive | quantitative",
    ),
    topic: Optional[str] = Query(default=None, max_length=255),
    subtopic: Optional[str] = Query(default=None, max_length=255),
    learning_objective: Optional[str] = Query(default=None, max_length=1000),
    auto_verify: bool = Query(default=False, description="Optionally run PS2 verification on accepted candidates."),
    semantic_consistency: bool = Query(default=False),
    include_run_metadata: bool = Query(
        default=False,
        description="When true, includes persisted run_id/counts/verification_summary inside JSON body.",
    ),
    orchestrator: OrchestratorInterface = Depends(get_orchestrator),
    repository: GenerationRepository = Depends(get_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    """Official PS8 endpoint: generate N question variations from a seed question.

    Preserves exact 3-key body ({variations, duplicate_rate, selection}) by default
    while exposing X-AMYPO-Run-Id and status headers on every call.
    """
    ensure_role(user, {"admin", "instructor"})
    if not request.seed_question or not request.seed_question.strip():
        raise HTTPException(status_code=400, detail="seed_question cannot be empty.")
    if not request.domain or not request.domain.strip():
        raise HTTPException(status_code=400, detail="domain cannot be empty.")

    resolved_domain = _resolve_domain(request.domain)
    request = request.model_copy(update={"domain": resolved_domain})
    qt = _resolve_question_type(question_type)

    try:
        gen_response, metrics, review_items = _safe_orchestrate(orchestrator, request, qt)
        analysis = getattr(orchestrator, "last_analysis", None)
        run = repository.save_run(
            request=request,
            response=gen_response,
            metrics=metrics,
            reviews=review_items,
            question_type=qt,
            integration_records=getattr(orchestrator, "last_integration_records", None),
            topic=topic or (analysis.topic if analysis else None),
            subtopic=subtopic or (analysis.subtopic if analysis else None),
            learning_objective=learning_objective or (analysis.learning_objective if analysis else None),
            owner_id=user.id if user else None,
            accepted_candidates_meta=getattr(orchestrator, "last_selected_candidate_map", None),
            rejected_candidates=getattr(orchestrator, "last_rejected_variations", None),
        )

        verification_summary = None
        if auto_verify and metrics.accepted_count > 0:
            integ_repo = GenerationIntegrationRepository(repository.db)
            verification_summary = _verify_candidates_for_run(
                run.id,
                db=repository.db,
                integ_repo=integ_repo,
                only_accepted=True,
                semantic_consistency=semantic_consistency,
            )
            repository.db.refresh(run)

        response_obj.headers["X-AMYPO-Run-Id"] = run.id
        response_obj.headers["X-AMYPO-Status"] = run.status
        response_obj.headers["X-AMYPO-Accepted-Count"] = str(run.accepted_count)
        response_obj.headers["X-AMYPO-Rejected-Count"] = str(run.rejected_count or 0)
        response_obj.headers["X-AMYPO-Verification-Status"] = run.verification_status or "not_verified"

        if include_run_metadata:
            payload = gen_response.model_dump()
            payload.update({
                "run_id": run.id,
                "status": run.status,
                "question_type": qt,
                "accepted_count": run.accepted_count,
                "rejected_count": run.rejected_count or 0,
                "verification_status": run.verification_status,
                "verification_summary": verification_summary,
                "created_at": run.created_at.isoformat() if run.created_at else None,
            })
            return payload
        return gen_response
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Generation pipeline failed for domain=%s", request.domain)
        if settings.app_env.lower() == "production":
            raise HTTPException(status_code=500, detail="Generation pipeline failed. Check server logs for details.")
        safe_msg = str(exc).splitlines()[0][:240]
        raise HTTPException(status_code=500, detail=f"Generation pipeline failed: {safe_msg}")


# ------------------------------------------------------------------ persistent runs & candidates

@router.get("/runs", status_code=200)
def list_runs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    domain: Optional[str] = None,
    run_status: Optional[str] = Query(default=None, alias="status"),
    question_type: Optional[str] = None,
    verification_status: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: str = Query(default="created_at"),
    sort_order: str = Query(default="desc"),
    repository: GenerationRepository = Depends(get_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    owner_scope = None if (user is None or user.role == "admin") else user.id
    resolved_domain = _resolve_domain(domain) if domain else None
    items, total = repository.list_runs(
        page=page,
        page_size=page_size,
        domain=resolved_domain,
        run_status=run_status,
        question_type=question_type,
        verification_status=verification_status,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        owner_id=owner_scope,
    )
    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": (total + page_size - 1) // page_size,
    }


@router.get("/runs/{run_id}", status_code=200)
def get_run(
    run_id: str,
    repository: GenerationRepository = Depends(get_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    run = repository.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Generation run not found.")
    ensure_owner_or_admin(user, run.owner_id)
    accepted_vars = repository.list_variations_for_run(run_id, include_rejected=False)
    rejected_vars = [
        v for v in repository.list_variations_for_run(run_id, include_rejected=True)
        if not v.is_accepted
    ]
    return repository.serialize_run(run, {
        "approved_count": sum(1 for v in accepted_vars if v.approval_status == "approved"),
        "pending_count": sum(1 for v in accepted_vars if v.approval_status == "pending"),
        "verified_count": sum(1 for v in accepted_vars if v.verification_status in {"completed", "missing_evidence"}),
        "stored_rejected_count": len(rejected_vars),
    })


@router.get("/runs/{run_id}/candidates", status_code=200)
def list_run_candidates(
    run_id: str,
    state: Optional[str] = Query(default="all", pattern="^(all|accepted|rejected|pending)$"),
    approval_status: Optional[str] = None,
    verification_status: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: str = Query(default="created_at"),
    sort_order: str = Query(default="asc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=60, ge=1, le=200),
    repository: GenerationRepository = Depends(get_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    run = repository.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Generation run not found.")
    ensure_owner_or_admin(user, run.owner_id)
    items, total = repository.list_candidates(
        run_id,
        state=state,
        approval_status=approval_status,
        verification_status=verification_status,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    return {
        "run_id": run_id,
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": (total + page_size - 1) // page_size,
    }


@router.patch("/runs/{run_id}/candidates/{candidate_id}", status_code=200)
def update_run_candidate(
    run_id: str,
    candidate_id: str,
    request: CandidateApprovalRequest,
    repository: GenerationRepository = Depends(get_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    ensure_role(user, {"admin", "instructor", "reviewer"})
    run = repository.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Generation run not found.")
    ensure_owner_or_admin(user, run.owner_id)
    try:
        updated = repository.update_candidate_approval(run_id, candidate_id, request.approval_status)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if updated is None:
        raise HTTPException(status_code=404, detail="Candidate not found in this run.")
    return updated


# ------------------------------------------------------------------ coding sandbox

@router.get("/sandbox/health", status_code=200)
def sandbox_health():
    """Report isolated coding-execution backend availability honestly."""
    return CodeSandboxService().health()


@router.post("/coding/execute", status_code=200)
def execute_coding_question(
    request: CodingExecuteRequest,
    db: Session = Depends(get_db),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    """Validate coding question solution safely via AST policy + Docker sandbox.

    Never executes untrusted code on the host machine. When Docker is unavailable,
    persists and returns status='sandbox_unavailable' alongside static AST checks.
    """
    ensure_role(user, {"admin", "instructor", "reviewer"})
    sandbox = CodeSandboxService()
    tc_dicts = [tc.model_dump() for tc in request.test_cases]
    exec_result = sandbox.execute(
        request.code,
        tc_dicts,
        function_signature=request.function_signature,
        timeout_seconds=request.timeout_seconds,
    )
    payload = exec_result.to_dict()

    row = CodingExecutionResultDB(
        run_id=request.run_id,
        candidate_id=request.candidate_id,
        variation_id=request.variation_id,
        code=request.code,
        function_signature=request.function_signature,
        status=payload["status"],
        sandbox_backend=payload["sandbox_backend"],
        static_check_passed=bool(payload["static_check"]["passed"]),
        static_issues_json=json.dumps(payload["static_check"]["issues"], ensure_ascii=False),
        test_results_json=json.dumps(payload["test_results"], ensure_ascii=False),
        passed_count=payload["passed_count"],
        total_count=payload["total_count"],
        stdout=payload["stdout"],
        stderr=payload["stderr"],
        error_message=payload["error_message"],
        timed_out=payload["timed_out"],
        duration_ms=payload["duration_ms"],
        limitations_json=json.dumps(payload["limitations"], ensure_ascii=False),
        owner_id=user.id if user else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    payload["id"] = row.id
    payload["run_id"] = row.run_id
    payload["candidate_id"] = row.candidate_id
    payload["variation_id"] = row.variation_id
    payload["executed_at"] = row.executed_at.isoformat() if row.executed_at else None
    return payload


@router.get("/coding/executions/{candidate_id}", status_code=200)
def list_coding_executions(
    candidate_id: str,
    db: Session = Depends(get_db),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    rows = (
        db.query(CodingExecutionResultDB)
        .filter(
            (CodingExecutionResultDB.candidate_id == candidate_id)
            | (CodingExecutionResultDB.variation_id == candidate_id)
        )
        .order_by(CodingExecutionResultDB.executed_at.desc())
        .all()
    )
    out = []
    for row in rows:
        ensure_owner_or_admin(user, row.owner_id)
        out.append({
            "id": row.id,
            "run_id": row.run_id,
            "candidate_id": row.candidate_id,
            "variation_id": row.variation_id,
            "status": row.status,
            "sandbox_backend": row.sandbox_backend,
            "static_check_passed": row.static_check_passed,
            "static_issues": json.loads(row.static_issues_json) if row.static_issues_json else [],
            "test_results": json.loads(row.test_results_json) if row.test_results_json else [],
            "passed_count": row.passed_count,
            "total_count": row.total_count,
            "stdout": row.stdout,
            "stderr": row.stderr,
            "error_message": row.error_message,
            "timed_out": row.timed_out,
            "duration_ms": row.duration_ms,
            "limitations": json.loads(row.limitations_json) if row.limitations_json else [],
            "executed_at": row.executed_at.isoformat() if row.executed_at else None,
        })
    return {"candidate_id": candidate_id, "executions": out}


@router.post("/runs/{run_id}/candidates/bulk-approve", status_code=200)
def bulk_approve_run_candidates(
    run_id: str,
    request: BulkApproveRequest,
    repository: GenerationRepository = Depends(get_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    ensure_role(user, {"admin", "instructor", "reviewer"})
    run = repository.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Generation run not found.")
    ensure_owner_or_admin(user, run.owner_id)
    return repository.bulk_approve_candidates(
        run_id,
        candidate_ids=request.candidate_ids,
        only_verified=request.only_verified,
    )


@router.post("/runs/{run_id}/candidates/{candidate_id}/regenerate", status_code=200)
def regenerate_single_candidate(
    run_id: str,
    candidate_id: str,
    orchestrator: OrchestratorInterface = Depends(get_orchestrator),
    repository: GenerationRepository = Depends(get_repository),
    integ_repo: GenerationIntegrationRepository = Depends(get_generation_integration_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    ensure_role(user, {"admin", "instructor"})
    run = repository.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Generation run not found.")
    ensure_owner_or_admin(user, run.owner_id)

    target = (
        repository.db.query(QuestionVariationDB)
        .filter(
            QuestionVariationDB.run_id == run_id,
            (QuestionVariationDB.id == candidate_id) | (QuestionVariationDB.candidate_id == candidate_id),
        )
        .first()
    )
    if target is None:
        raise HTTPException(status_code=404, detail="Candidate not found in this run.")

    req = GenerationRequest(
        seed_question=run.seed_question,
        domain=run.domain,
        count=1,
        target_difficulty=run.target_difficulty,
    )
    qt = target.question_type or run.question_type or "quantitative"
    gen_resp, _metrics, _reviews = _safe_orchestrate(orchestrator, req, qt)
    if not gen_resp.variations:
        raise HTTPException(status_code=422, detail="Could not regenerate a valid replacement candidate.")

    replacement = gen_resp.variations[0]
    new_cand_id = str(uuid4())
    meta_list = getattr(orchestrator, "last_selected_candidate_map", None) or []
    meta = meta_list[0] if meta_list else {}
    raw_records = getattr(orchestrator, "last_integration_records", None) or []
    if raw_records:
        rec = raw_records[0].model_copy(update={"generation_run_id": run.id, "candidate_id": new_cand_id})
        integ_repo.save_record(rec, owner_id=run.owner_id, commit=False)
        new_cand_id = rec.candidate_id

    target.candidate_id = new_cand_id
    target.question = replacement.question
    target.answer_key = replacement.answer_key
    target.difficulty = replacement.difficulty
    target.is_accepted = 1
    target.approval_status = "pending"
    target.verification_status = "not_verified"
    target.verification_run_id = None
    target.rejection_reasons_json = None
    if meta.get("validation_summary") is not None:
        target.validation_summary_json = json.dumps(meta["validation_summary"], ensure_ascii=False)
    repository.db.commit()
    repository.db.refresh(target)
    items, _ = repository.list_candidates(run_id, state="all", page=1, page_size=200)
    match = next((x for x in items if x["id"] == target.id), None)
    return match or {"id": target.id, "candidate_id": target.candidate_id, "question": target.question, "answer_key": target.answer_key}


@router.post("/runs/{run_id}/verify", status_code=200)
def verify_run_candidates(
    run_id: str,
    request: RunVerifyRequest,
    repository: GenerationRepository = Depends(get_repository),
    integ_repo: GenerationIntegrationRepository = Depends(get_generation_integration_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    ensure_role(user, {"admin", "instructor", "reviewer"})
    run = repository.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Generation run not found.")
    ensure_owner_or_admin(user, run.owner_id)
    return _verify_candidates_for_run(
        run_id,
        db=repository.db,
        integ_repo=integ_repo,
        candidate_ids=request.candidate_ids,
        only_accepted=request.only_accepted,
        semantic_consistency=request.semantic_consistency,
        allow_deterministic_nli_fallback=request.allow_deterministic_nli_fallback,
        force_rerun=request.force_rerun,
    )


@router.get("/runs/{run_id}/candidates/{candidate_id}/verification-history", status_code=200)
def candidate_verification_history(
    run_id: str,
    candidate_id: str,
    repository: GenerationRepository = Depends(get_repository),
    integ_repo: GenerationIntegrationRepository = Depends(get_generation_integration_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    run = repository.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Generation run not found.")
    ensure_owner_or_admin(user, run.owner_id)
    row = (
        repository.db.query(QuestionVariationDB)
        .filter(
            QuestionVariationDB.run_id == run_id,
            (QuestionVariationDB.id == candidate_id) | (QuestionVariationDB.candidate_id == candidate_id),
        )
        .first()
    )
    resolved_cid = row.candidate_id if (row and row.candidate_id) else candidate_id
    return {"run_id": run_id, "candidate_id": resolved_cid, "history": integ_repo.list_verification_history(run_id, resolved_cid)}


# ------------------------------------------------------------------ background generation jobs

@router.post("/generation-jobs", status_code=202)
def create_generation_job(
    request: GenerationJobRequest,
    db: Session = Depends(get_db),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    ensure_role(user, {"admin", "instructor"})
    resolved_domain = _resolve_domain(request.domain)
    qt = _resolve_question_type(request.question_type)
    job_repo = GenerationJobRepository(db)
    job = job_repo.create({
        "owner_id": user.id if user else None,
        "domain": resolved_domain,
        "topic": request.topic,
        "subtopic": request.subtopic,
        "learning_objective": request.learning_objective,
        "seed_question": request.seed_question.strip(),
        "question_type": qt,
        "requested_count": request.count,
        "target_difficulty": request.target_difficulty,
        "auto_verify": request.auto_verify,
        "semantic_consistency": request.semantic_consistency,
        "stage_message": "Queued for generation.",
    })
    submit_generation_job(job.id, get_orchestrator)
    return job_repo.serialize(job)


@router.get("/generation-jobs", status_code=200)
def list_generation_jobs(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    owner_scope = None if (user is None or user.role == "admin") else user.id
    return {"items": GenerationJobRepository(db).list_jobs(limit=limit, owner_id=owner_scope)}


@router.get("/generation-jobs/{job_id}", status_code=200)
def get_generation_job(
    job_id: str,
    db: Session = Depends(get_db),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    job_repo = GenerationJobRepository(db)
    job = job_repo.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Generation job not found.")
    ensure_owner_or_admin(user, job.owner_id)
    return job_repo.serialize(job)


@router.post("/generation-jobs/{job_id}/cancel", status_code=200)
def cancel_generation_job(
    job_id: str,
    db: Session = Depends(get_db),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    ensure_role(user, {"admin", "instructor"})
    job_repo = GenerationJobRepository(db)
    existing = job_repo.get(job_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Generation job not found.")
    ensure_owner_or_admin(user, existing.owner_id)
    signal_cancel(job_id)
    job = job_repo.request_cancel(job_id)
    return job_repo.serialize(job)


# ------------------------------------------------------------------ persistent question library

@router.get("/questions", status_code=200)
def list_questions_library(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=100),
    search: Optional[str] = None,
    domain: Optional[str] = None,
    topic: Optional[str] = None,
    question_type: Optional[str] = None,
    difficulty_band: Optional[str] = Query(default=None, pattern="^(easy|medium|hard)$"),
    verification_status: Optional[str] = None,
    approval_status: Optional[str] = None,
    include_rejected: bool = False,
    run_id: Optional[str] = None,
    sort_by: str = Query(default="created_at"),
    sort_order: str = Query(default="desc"),
    repository: GenerationRepository = Depends(get_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    owner_scope = None if (user is None or user.role == "admin") else user.id
    resolved_domain = _resolve_domain(domain) if domain else None
    items, total = repository.list_questions(
        page=page,
        page_size=page_size,
        search=search,
        domain=resolved_domain,
        topic=topic,
        question_type=question_type,
        difficulty_band=difficulty_band,
        verification_status=verification_status,
        approval_status=approval_status,
        include_rejected=include_rejected,
        run_id=run_id,
        sort_by=sort_by,
        sort_order=sort_order,
        owner_id=owner_scope,
    )
    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": (total + page_size - 1) // page_size,
    }


# ------------------------------------------------------------------ reviews

@router.get("/reviews", status_code=200)
def list_reviews(
    filter_status: Optional[str] = Query(default=None, alias="status"),
    repository: GenerationRepository = Depends(get_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    """List review queue items with all stored fields."""
    ensure_role(user, {"admin", "reviewer", "instructor"})
    reviews = repository.list_reviews(status=filter_status)
    return {
        "reviews": [
            {
                "id": r.id,
                "question": r.question_text,
                "answer_key": r.answer_key,
                "domain": r.domain,
                "difficulty": r.difficulty,
                "question_type": r.question_type,
                "scores": {
                    "difficulty": r.difficulty_score,
                    "objective": r.objective_score,
                    "bloom": r.bloom_score,
                    "duplicate": r.duplicate_score,
                },
                "reason": r.reason,
                "confidence_score": r.confidence_score,
                "status": r.status,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in reviews
        ]
    }


@router.patch("/reviews/{review_id}", status_code=200)
def update_review(
    review_id: str,
    status_value: str = Query(..., alias="status"),
    repository: GenerationRepository = Depends(get_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    """Update review status to: pending | approved | rejected."""
    ensure_role(user, {"admin", "reviewer", "instructor"})
    if status_value not in {"pending", "approved", "rejected"}:
        raise HTTPException(status_code=422, detail="status must be pending, approved, or rejected.")
    rev = repository.update_review_status(review_id, status_value)
    if rev is None:
        raise HTTPException(status_code=404, detail="Review item not found.")
    return {"id": rev.id, "status": rev.status}


# ------------------------------------------------------------------ export (JSON, CSV, LMS)

@router.get("/runs/{run_id}/export/{export_format}", status_code=200)
def export_run(
    run_id: str,
    export_format: str,
    approved_only: bool = Query(default=False, description="Export only approved accepted candidates."),
    repository: GenerationRepository = Depends(get_repository),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    """Export accepted variations for a generation run as JSON, CSV, or LMS-compatible CSV/JSON."""
    run = repository.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Generation run not found.")
    ensure_owner_or_admin(user, run.owner_id)

    candidates, _ = repository.list_candidates(run_id, state="accepted", page=1, page_size=500)
    if approved_only:
        candidates = [c for c in candidates if c.get("approval_status") == "approved"]

    payload = []
    for c in candidates:
        sources = [
            str((ev.get("metadata") or {}).get("source") or (ev.get("metadata") or {}).get("source_path") or "")
            for ev in (c.get("retrieved_evidence") or [])
            if isinstance(ev, dict)
        ]
        source_refs = "; ".join(sorted({s for s in sources if s}))
        payload.append({
            "question": c["question"],
            "answer_key": c["answer_key"],
            "difficulty": c["difficulty"],
            "domain": c["domain"] or run.domain,
            "topic": c.get("topic") or run.topic or "",
            "question_type": c.get("question_type") or "quantitative",
            "learning_objective": c.get("learning_objective") or run.learning_objective or "",
            "run_id": run_id,
            "candidate_id": c.get("candidate_id") or "",
            "verification_status": c.get("verification_status") or "not_verified",
            "approval_status": c.get("approval_status") or "pending",
            "source_references": source_refs,
        })

    fmt = export_format.lower()
    if fmt == "json":
        return JSONResponse(content=payload)

    if fmt == "csv":
        fieldnames = [
            "question", "answer_key", "difficulty", "domain", "topic",
            "question_type", "learning_objective", "run_id", "candidate_id",
            "verification_status", "approval_status", "source_references",
        ]
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(payload)
        return PlainTextResponse(
            content=output.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="run-{run_id}.csv"'},
        )

    if fmt == "lms":
        # LMS-compatible tabular import schema (Canvas/Moodle-friendly flat CSV/JSON pack)
        lms_rows = [
            {
                "item_id": f"{run_id[:8]}-{idx + 1:03d}",
                "type": row["question_type"],
                "prompt": row["question"],
                "correct_answer": row["answer_key"],
                "points": 1 if row["difficulty"] < 0.36 else (2 if row["difficulty"] <= 0.65 else 3),
                "difficulty_band": "easy" if row["difficulty"] < 0.36 else ("medium" if row["difficulty"] <= 0.65 else "hard"),
                "category": f"{row['domain']} / {row['topic'] or 'General'}",
                "learning_objective": row["learning_objective"],
                "verification_status": row["verification_status"],
                "approval_status": row["approval_status"],
                "source_references": row["source_references"],
            }
            for idx, row in enumerate(payload)
        ]
        return JSONResponse(
            content={
                "format": "amypo-lms-v1",
                "run_id": run_id,
                "approved_only": approved_only,
                "item_count": len(lms_rows),
                "items": lms_rows,
            },
            headers={"Content-Disposition": f'attachment; filename="run-{run_id}-lms.json"'},
        )

    raise HTTPException(status_code=422, detail="export_format must be csv, json, or lms.")


# ------------------------------------------------------------------ assessments (persistent)

@router.post("/assessment", status_code=200)
def generate_assessment(
    request: AssessmentRequest,
    db: Session = Depends(get_db),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    """Build and persist an assessment (freshly generated or assembled from library IDs)."""
    ensure_role(user, {"admin", "instructor"})
    resolved = _resolve_domain(request.domain)
    assess_repo = AssessmentRepository(db)

    try:
        if request.source_variation_ids:
            rows = (
                db.query(QuestionVariationDB)
                .filter(
                    QuestionVariationDB.id.in_(request.source_variation_ids),
                    QuestionVariationDB.is_accepted == 1,
                )
                .all()
            )
            if not rows:
                raise HTTPException(status_code=404, detail="No matching accepted questions found for source_variation_ids.")
            by_id = {r.id: r for r in rows}
            ordered = [by_id[vid] for vid in request.source_variation_ids if vid in by_id]
            questions_payload = [
                {
                    "source_run_id": r.run_id,
                    "source_candidate_id": r.candidate_id,
                    "source_variation_id": r.id,
                    "question_type": r.question_type or "quantitative",
                    "question": r.question,
                    "answer_key": r.answer_key,
                    "difficulty": r.difficulty,
                    "domain": r.domain or resolved,
                    "learning_objective": r.learning_objective or request.learning_objective,
                    "verification_status": r.verification_status or "not_verified",
                    "approval_status": r.approval_status or "pending",
                }
                for r in ordered
            ]
            # Lightweight normalized duplicate check inside the assembled assessment
            seen_norm: set[str] = set()
            dup_count = 0
            for q in questions_payload:
                norm = " ".join(q["question"].lower().split())
                if norm in seen_norm:
                    dup_count += 1
                seen_norm.add(norm)
            saved = assess_repo.save_assessment(
                title=request.title or f"{resolved} — {request.topic}",
                domain=resolved,
                topic=request.topic,
                learning_objective=request.learning_objective,
                bloom_level=request.bloom_level,
                difficulty_distribution=request.difficulty_distribution,
                question_types=sorted({q["question_type"] for q in questions_payload}),
                questions=questions_payload,
                owner_id=user.id if user else None,
            )
            saved["duplicate_warnings"] = dup_count
            return saved

        from apps.generator.assessment import AssessmentGenerator
        gen = AssessmentGenerator()
        assessment = gen.build(
            domain=resolved,
            topic=request.topic,
            total_questions=request.total_questions,
            difficulty_distribution=request.difficulty_distribution,
            question_types=request.question_types,
            learning_objective=request.learning_objective,
            bloom_level=request.bloom_level,
        )
        export_list = assessment.to_export_list()
        saved = assess_repo.save_assessment(
            assessment_id=assessment.id,
            title=request.title or f"{assessment.domain} — {assessment.topic}",
            domain=assessment.domain,
            topic=assessment.topic,
            learning_objective=request.learning_objective,
            bloom_level=request.bloom_level,
            difficulty_distribution=request.difficulty_distribution,
            question_types=assessment.question_types,
            questions=export_list,
            owner_id=user.id if user else None,
        )
        saved["duplicate_warnings"] = 0
        return saved
    except HTTPException:
        raise
    except Exception:
        logger.exception("Assessment generation failed for domain=%s", resolved)
        raise HTTPException(status_code=500, detail="Assessment generation failed. Check server logs for details.")


@router.get("/assessments", status_code=200)
def list_assessments(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    domain: Optional[str] = None,
    db: Session = Depends(get_db),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    owner_scope = None if (user is None or user.role == "admin") else user.id
    resolved_domain = _resolve_domain(domain) if domain else None
    items, total = AssessmentRepository(db).list_assessments(
        page=page, page_size=page_size, domain=resolved_domain, owner_id=owner_scope
    )
    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": (total + page_size - 1) // page_size,
    }


@router.get("/assessments/{assessment_id}", status_code=200)
def get_assessment(
    assessment_id: str,
    db: Session = Depends(get_db),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    repo = AssessmentRepository(db)
    item = repo.get(assessment_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    ensure_owner_or_admin(user, item.owner_id)
    return repo.serialize(item)


@router.patch("/assessments/{assessment_id}", status_code=200)
def update_assessment(
    assessment_id: str,
    request: AssessmentUpdateRequest,
    db: Session = Depends(get_db),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    ensure_role(user, {"admin", "instructor", "reviewer"})
    repo = AssessmentRepository(db)
    existing = repo.get(assessment_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    ensure_owner_or_admin(user, existing.owner_id)
    try:
        updated = repo.update(
            assessment_id,
            title=request.title,
            approval_status=request.approval_status,
            question_order=request.question_order,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return updated


# ------------------------------------------------------------------ coding sandbox

@router.get("/sandbox/health", status_code=200)
def sandbox_health():
    """Report isolated coding-execution backend availability honestly."""
    return CodeSandboxService().health()


@router.post("/coding/execute", status_code=200)
def execute_coding_question(
    request: CodingExecuteRequest,
    db: Session = Depends(get_db),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    """Validate coding question solution safely via AST policy + Docker sandbox.

    Never executes untrusted code on the host machine. When Docker is unavailable,
    persists and returns status='sandbox_unavailable' alongside static AST checks.
    """
    ensure_role(user, {"admin", "instructor", "reviewer"})
    sandbox = CodeSandboxService()
    tc_dicts = [tc.model_dump() for tc in request.test_cases]
    exec_result = sandbox.execute(
        request.code,
        tc_dicts,
        function_signature=request.function_signature,
        timeout_seconds=request.timeout_seconds,
    )
    payload = exec_result.to_dict()

    row = CodingExecutionResultDB(
        run_id=request.run_id,
        candidate_id=request.candidate_id,
        variation_id=request.variation_id,
        code=request.code,
        function_signature=request.function_signature,
        status=payload["status"],
        sandbox_backend=payload["sandbox_backend"],
        static_check_passed=bool(payload["static_check"]["passed"]),
        static_issues_json=json.dumps(payload["static_check"]["issues"], ensure_ascii=False),
        test_results_json=json.dumps(payload["test_results"], ensure_ascii=False),
        passed_count=payload["passed_count"],
        total_count=payload["total_count"],
        stdout=payload["stdout"],
        stderr=payload["stderr"],
        error_message=payload["error_message"],
        timed_out=payload["timed_out"],
        duration_ms=payload["duration_ms"],
        limitations_json=json.dumps(payload["limitations"], ensure_ascii=False),
        owner_id=user.id if user else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    payload["id"] = row.id
    payload["run_id"] = row.run_id
    payload["candidate_id"] = row.candidate_id
    payload["variation_id"] = row.variation_id
    payload["executed_at"] = row.executed_at.isoformat() if row.executed_at else None
    return payload


@router.get("/coding/executions/{candidate_id}", status_code=200)
def list_coding_executions(
    candidate_id: str,
    db: Session = Depends(get_db),
    user: Optional[UserDB] = Depends(get_current_user_optional),
):
    rows = (
        db.query(CodingExecutionResultDB)
        .filter(
            (CodingExecutionResultDB.candidate_id == candidate_id)
            | (CodingExecutionResultDB.variation_id == candidate_id)
        )
        .order_by(CodingExecutionResultDB.executed_at.desc())
        .all()
    )
    out = []
    for row in rows:
        ensure_owner_or_admin(user, row.owner_id)
        out.append({
            "id": row.id,
            "run_id": row.run_id,
            "candidate_id": row.candidate_id,
            "variation_id": row.variation_id,
            "status": row.status,
            "sandbox_backend": row.sandbox_backend,
            "static_check_passed": row.static_check_passed,
            "static_issues": json.loads(row.static_issues_json) if row.static_issues_json else [],
            "test_results": json.loads(row.test_results_json) if row.test_results_json else [],
            "passed_count": row.passed_count,
            "total_count": row.total_count,
            "stdout": row.stdout,
            "stderr": row.stderr,
            "error_message": row.error_message,
            "timed_out": row.timed_out,
            "duration_ms": row.duration_ms,
            "limitations": json.loads(row.limitations_json) if row.limitations_json else [],
            "executed_at": row.executed_at.isoformat() if row.executed_at else None,
        })
    return {"candidate_id": candidate_id, "executions": out}
