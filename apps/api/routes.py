"""
FastAPI route definitions — official PS8 API endpoints + extended endpoints.

Official PS8 endpoints (unchanged contract):
  POST /api/v1/generate
  GET  /api/v1/domains
  GET  /api/v1/health

Extended endpoints:
  GET  /api/v1/reviews
  PATCH /api/v1/reviews/{id}
  GET  /api/v1/runs/{id}/export/{format}
  POST /api/v1/assessment           (T7)
"""

import csv
import io
import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from typing import List, Optional

from packages.schemas.models import (
    GenerationRequest,
    GenerationResponse,
    DomainListResponse,
    DomainInfo,
)
from apps.orchestrator.interfaces import OrchestratorInterface
from apps.api.repository import GenerationRepository
from apps.api.dependencies import get_orchestrator, get_repository, get_verification_repository, get_repair_repository
from apps.api.repository import VerificationRepository, RepairRepository
from apps.verification.service import VerificationService
from apps.verification.consistency import compare_samples, compare_samples_semantic
from apps.verification.evaluation import answer_relevance, context_precision, context_recall, answer_correctness

router = APIRouter(prefix="/api/v1", tags=["AMIGO PS8"])


class VerificationRequest(BaseModel):
    question: str = Field(..., min_length=1)
    answer: str = Field(..., min_length=1)
    domain: Optional[str] = None
    evidence: Optional[List[dict]] = None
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


@router.post("/verify", status_code=200)
def verify_response(request: VerificationRequest, repository: VerificationRepository = Depends(get_verification_repository)):
    """Verify claims conservatively against supplied evidence.

    Evidence is optional so offline clients can receive an explicit
    insufficient-context result rather than an invented citation.
    """
    report = VerificationService().verify(
        question=request.question,
        answer=request.answer,
        domain=request.domain,
        evidence=request.evidence,
        top_k=request.top_k,
        comparison_samples=request.samples,
        semantic_consistency=request.semantic_consistency,
        allow_deterministic_nli_fallback=request.allow_deterministic_nli_fallback,
    )
    run = repository.save_report(report)
    report["id"] = run.id
    report["created_at"] = run.created_at.isoformat() if run.created_at else None
    return report


@router.post("/evaluate", status_code=200)
def evaluate_response(request: EvaluationRequest, repository: VerificationRepository = Depends(get_verification_repository)):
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
        "explanations": {"answer_relevance": relevance, "context_precision": precision, "context_recall": recall, "answer_correctness": correctness},
        "limitations": ["These are deterministic benchmark metrics, not validated RAGAS probabilities."],
    }
    run = repository.save_report(report, metrics=payload["metrics"])
    payload["id"] = run.id
    payload["created_at"] = run.created_at.isoformat() if run.created_at else None
    return payload


@router.get("/verification/health", status_code=200)
def verification_health():
    return {"status": "available", "mode": "deterministic", "retrieval_configured": False}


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
):
    reports, total = repository.list_reports(offset=(page - 1) * page_size, limit=page_size)
    return {"items": reports, "page": page, "page_size": page_size, "total": total, "pages": (total + page_size - 1) // page_size}


@router.get("/verification/reviews", status_code=200)
def list_verification_reviews(repository: VerificationRepository = Depends(get_verification_repository)):
    return {"reviews": repository.list_pending_reviews()}


@router.get("/verification/{verification_id}", status_code=200)
def get_verification(verification_id: str, repository: VerificationRepository = Depends(get_verification_repository)):
    report = repository.get_report(verification_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Verification report not found.")
    return report


@router.patch("/verification/reviews/{claim_id}", status_code=200)
def review_verification_claim(claim_id: str, request: VerificationReviewRequest, repository: VerificationRepository = Depends(get_verification_repository)):
    result = repository.review_claim(claim_id, request.decision, request.notes)
    if result is None:
        raise HTTPException(status_code=404, detail="Verification claim not found.")
    return result


@router.get("/verification/reviews/{claim_id}/history", status_code=200)
def verification_review_history(claim_id: str, repository: VerificationRepository = Depends(get_verification_repository)):
    if repository.get_claim(claim_id) is None:
        raise HTTPException(status_code=404, detail="Verification claim not found.")
    return {"history": repository.review_history(claim_id)}

@router.post("/repairs", status_code=201)
def save_repair(request: RepairRequest, repository: RepairRepository = Depends(get_repair_repository)):
    payload = request.model_dump(exclude={"validation_result"})
    payload["validation_result_json"] = json.dumps(request.validation_result, ensure_ascii=False) if request.validation_result is not None else None
    return repository.serialize(repository.save(payload))

@router.get("/repairs/{candidate_id}", status_code=200)
def get_repairs(candidate_id: str, repository: RepairRepository = Depends(get_repair_repository)):
    return {"repairs": repository.list_for_candidate(candidate_id)}

# ------------------------------------------------------------------ domain list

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

# ------------------------------------------------------------------ health

@router.get("/health", status_code=200)
def health_check():
    """
    Health check.  Reports actual LLM and embedding model availability
    by probing the configured provider rather than assuming it is up.
    """
    from packages.common.config import settings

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

    # Database check
    db_status = "ok"
    try:
        from apps.api.database import engine
        with engine.connect() as conn:
            conn.execute(__import__("sqlalchemy").text("SELECT 1"))
    except Exception:
        db_status = "error"

    return {
        "status": "healthy",
        "version": "1.5.0",
        "phase": "Phase 5 — Complete System",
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


# ------------------------------------------------------------------ domains

@router.get("/domains", response_model=DomainListResponse, status_code=200)
def list_domains():
    """Return list of selectable academic domains (PS8 requirement: ≥ 5)."""
    return DomainListResponse(domains=AVAILABLE_DOMAINS)


# ------------------------------------------------------------------ generate

@router.post("/generate", response_model=GenerationResponse, status_code=200)
def generate_variations(
    request: GenerationRequest,
    question_type: Optional[str] = Query(
        default=None,
        description="Optional question type filter: mcq | fill_blank | coding | descriptive | quantitative",
    ),
    orchestrator: OrchestratorInterface = Depends(get_orchestrator),
    repository: GenerationRepository = Depends(get_repository),
):
    """
    Official PS8 endpoint: generate N question variations from a seed question.
    Optional question_type query parameter selects the output type for the response
    (default: quantitative / open-ended variations).
    """
    if not request.seed_question or not request.seed_question.strip():
        raise HTTPException(status_code=400, detail="seed_question cannot be empty.")

    if not request.domain or not request.domain.strip():
        raise HTTPException(status_code=400, detail="domain cannot be empty.")

    resolved_domain = _DOMAIN_LOOKUP.get(request.domain.strip().lower())
    if resolved_domain is None:
        raise HTTPException(
            status_code=422,
            detail=f"domain must be one of: {', '.join(d.name for d in AVAILABLE_DOMAINS)}",
        )
    # Normalise domain to canonical name
    request = request.model_copy(update={"domain": resolved_domain})

    allowed_question_types = {"quantitative", "mcq", "fill_blank", "coding", "descriptive"}
    qt = (question_type or "quantitative").strip().lower()
    if qt not in allowed_question_types:
        raise HTTPException(
            status_code=422,
            detail=f"question_type must be one of: {', '.join(sorted(allowed_question_types))}",
        )

    try:
        if qt == "quantitative":
            response, metrics, review_items = orchestrator.orchestrate_generation(request)
        else:
            response, metrics, review_items = orchestrator.orchestrate_generation(
                request, question_type=qt
            )
        repository.save_run(
            request=request,
            response=response,
            metrics=metrics,
            reviews=review_items,
            question_type=qt,
            integration_records=getattr(orchestrator, "last_integration_records", None),
        )
        return response
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Generation pipeline failed: {exc}")


# ------------------------------------------------------------------ reviews

@router.get("/reviews", status_code=200)
def list_reviews(
    filter_status: Optional[str] = Query(default=None, alias="status"),
    repository: GenerationRepository = Depends(get_repository),
):
    """List review queue items with all stored fields."""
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
):
    """Update review status to: pending | approved | rejected."""
    if status_value not in {"pending", "approved", "rejected"}:
        raise HTTPException(status_code=422, detail="status must be pending, approved, or rejected.")
    rev = repository.update_review_status(review_id, status_value)
    if rev is None:
        raise HTTPException(status_code=404, detail="Review item not found.")
    return {"id": rev.id, "status": rev.status}


# ------------------------------------------------------------------ export

@router.get("/runs/{run_id}/export/{export_format}", status_code=200)
def export_run(
    run_id: str,
    export_format: str,
    repository: GenerationRepository = Depends(get_repository),
):
    """
    Export accepted variations for a generation run as CSV or JSON.
    Includes question, answer_key, difficulty, domain, and question_type.
    """
    run = repository.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Generation run not found.")

    variations = repository.list_variations_for_run(run_id)
    payload = [
        {
            "question":      v.question,
            "answer_key":    v.answer_key,
            "difficulty":    v.difficulty,
            "domain":        v.domain or "",
            "question_type": v.question_type or "quantitative",
        }
        for v in variations
    ]

    fmt = export_format.lower()

    if fmt == "json":
        return JSONResponse(content=payload)

    if fmt == "csv":
        output = io.StringIO(newline="")
        writer = csv.DictWriter(
            output,
            fieldnames=["question", "answer_key", "difficulty", "domain", "question_type"],
        )
        writer.writeheader()
        writer.writerows(payload)
        return PlainTextResponse(
            content=output.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="run-{run_id}.csv"'},
        )

    raise HTTPException(status_code=422, detail="export_format must be csv or json.")


# ------------------------------------------------------------------ assessment

class AssessmentRequest(BaseModel):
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


@router.post("/assessment", status_code=200)
def generate_assessment(request: AssessmentRequest):
    """
    Generate a complete assessment with configurable difficulty distribution
    and all four question types (MCQ, Fill-in-the-Blank, Coding, Descriptive).
    """
    resolved = _DOMAIN_LOOKUP.get(request.domain.strip().lower())
    if resolved is None:
        raise HTTPException(
            status_code=422,
            detail=f"domain must be one of: {', '.join(d.name for d in AVAILABLE_DOMAINS)}",
        )
    try:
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
        return {
            "id": assessment.id,
            "domain": assessment.domain,
            "topic": assessment.topic,
            "total_questions": assessment.total_questions,
            "difficulty_counts": {
                "easy": assessment.easy_count,
                "medium": assessment.medium_count,
                "hard": assessment.hard_count,
            },
            "question_types": assessment.question_types,
            "questions": assessment.to_export_list(),
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Assessment generation failed: {exc}")
