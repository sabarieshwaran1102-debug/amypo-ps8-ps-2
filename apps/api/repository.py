"""
Repository layer — CRUD for generation runs, variations, and review items.
"""

import json
from datetime import datetime, timezone
from typing import Any, List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from packages.schemas.models import (
    GenerationRequest, GenerationResponse, GenerationMetrics, ReviewItem,
    GenerationIntegrationRecord, GenerationCandidateVerificationResult,
)
from apps.api.models import (
    GenerationRunDB,
    QuestionVariationDB,
    ReviewItemDB,
    VerificationRunDB,
    VerificationClaimDB,
    VerificationReviewHistoryDB,
    CandidateRepairDB,
    GenerationIntegrationDB,
    GenerationEvidenceDB,
    CandidateVerificationHistoryDB,
    GenerationJobDB,
    AssessmentDB,
    AssessmentQuestionDB,
)


def _loads_safe(value: Optional[str], default: Any = None) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _validation_summary_for_candidate(candidate: Any) -> Optional[dict[str, Any]]:
    val = getattr(candidate, "validation_result", None)
    if val is None:
        return None
    diff_score = getattr(val, "difficulty_score", None)
    return {
        "is_valid": bool(val.is_valid),
        "objective_valid": bool(val.objective_valid),
        "answer_valid": bool(val.answer_valid),
        "is_difficulty_equivalent": bool(val.is_difficulty_equivalent),
        "difficulty_score": getattr(diff_score, "score", None) if diff_score else None,
        "blooms_level": getattr(diff_score, "blooms_level", None) if diff_score else None,
        "reasons": list(val.reasons or []),
    }


class GenerationRepository:

    def __init__(self, db: Session):
        self.db = db

    # ---------------------------------------------------------------- runs

    def save_run(
        self,
        request: GenerationRequest,
        response: GenerationResponse,
        metrics: GenerationMetrics,
        reviews: List[ReviewItem],
        question_type: str = "quantitative",
        integration_records: Optional[List[GenerationIntegrationRecord]] = None,
        *,
        topic: Optional[str] = None,
        subtopic: Optional[str] = None,
        learning_objective: Optional[str] = None,
        run_status: Optional[str] = None,
        owner_id: Optional[str] = None,
        job_id: Optional[str] = None,
        error_detail: Optional[str] = None,
        accepted_candidates_meta: Optional[List[dict[str, Any]]] = None,
        rejected_candidates: Optional[List[Any]] = None,
        run_id_override: Optional[str] = None,
    ) -> GenerationRunDB:
        integration_records = list(integration_records or [])
        if integration_records:
            run_ids = {item.generation_run_id for item in integration_records}
            if len(run_ids) != 1:
                raise ValueError("All integration records must belong to one generation run.")

        effective_status = run_status
        if not effective_status:
            if (response.selection or {}).get("cancelled"):
                effective_status = "cancelled"
            elif metrics.accepted_count == 0 and metrics.requested_count > 0:
                effective_status = "failed"
            elif metrics.accepted_count < metrics.requested_count:
                effective_status = "partial"
            else:
                effective_status = "completed"

        resolved_run_id = (
            integration_records[0].generation_run_id
            if integration_records
            else run_id_override
        )

        run = GenerationRunDB(
            id=resolved_run_id,
            seed_question=request.seed_question,
            domain=request.domain,
            topic=topic,
            subtopic=subtopic,
            learning_objective=learning_objective,
            question_type=question_type,
            target_difficulty=request.target_difficulty,
            status=effective_status,
            requested_count=metrics.requested_count,
            generated_count=metrics.generated_count,
            accepted_count=metrics.accepted_count,
            rejected_count=metrics.rejected_count,
            duplicate_count=metrics.duplicate_count,
            duplicate_rate=metrics.duplicate_rate,
            generation_time_seconds=metrics.generation_time_seconds,
            verification_status="not_verified",
            error_detail=error_detail,
            owner_id=owner_id,
            job_id=job_id,
        )
        self.db.add(run)
        self.db.flush()

        # Persist accepted variations using explicit candidate_id map first so
        # formatted question_type outputs (mcq/fill_blank/coding/descriptive)
        # preserve exact linkage to GenerationIntegrationDB evidence records.
        remaining_records = list(integration_records)
        accepted_meta = list(accepted_candidates_meta or [])
        for idx, v in enumerate(response.variations):
            meta = accepted_meta[idx] if idx < len(accepted_meta) else {}
            candidate_id = meta.get("candidate_id")
            if candidate_id:
                remaining_records = [r for r in remaining_records if r.candidate_id != candidate_id]
            else:
                for candidate_index, candidate in enumerate(remaining_records):
                    if candidate.question == v.question and candidate.answer_key == v.answer_key:
                        candidate_id = candidate.candidate_id
                        remaining_records.pop(candidate_index)
                        break

            var = QuestionVariationDB(
                run_id=run.id,
                candidate_id=candidate_id,
                question=v.question,
                answer_key=v.answer_key,
                difficulty=v.difficulty,
                domain=meta.get("domain") or request.domain,
                topic=topic,
                question_type=question_type,
                seed_question=request.seed_question,
                learning_objective=meta.get("learning_objective") or learning_objective,
                is_accepted=1,
                approval_status="pending",
                verification_status="not_verified",
                duplicate_score=meta.get("duplicate_score"),
                validation_summary_json=(
                    json.dumps(meta.get("validation_summary"), ensure_ascii=False)
                    if meta.get("validation_summary") is not None else None
                ),
                owner_id=owner_id,
            )
            self.db.add(var)

        # Persist rejected candidates separately (is_accepted=0) so history is
        # honest and rejected candidates are never mixed into accepted outputs.
        for cand in (rejected_candidates or []):
            val_summary = _validation_summary_for_candidate(cand)
            reasons = (val_summary or {}).get("reasons") or []
            dup = getattr(cand, "duplicate_result", None)
            rej = QuestionVariationDB(
                run_id=run.id,
                candidate_id=getattr(cand, "id", None),
                question=getattr(cand, "question", ""),
                answer_key=getattr(cand, "answer_key", ""),
                difficulty=float(getattr(cand, "difficulty", 0.5)),
                domain=getattr(cand, "domain", None) or request.domain,
                topic=topic,
                question_type=question_type,
                seed_question=request.seed_question,
                learning_objective=getattr(cand, "learning_objective", None) or learning_objective,
                is_accepted=0,
                approval_status="rejected",
                verification_status="not_verified",
                duplicate_score=getattr(dup, "similarity_score", None) if dup else None,
                validation_summary_json=(
                    json.dumps(val_summary, ensure_ascii=False) if val_summary is not None else None
                ),
                rejection_reasons_json=json.dumps(reasons, ensure_ascii=False),
                owner_id=owner_id,
            )
            self.db.add(rej)

        for rev in reviews:
            vr = rev.variation
            rev_db = ReviewItemDB(
                question_text=vr.question,
                answer_key=vr.answer_key,
                difficulty=vr.difficulty,
                domain=vr.domain or request.domain,
                question_type=question_type,
                difficulty_score=(
                    vr.validation_result.difficulty_score.score
                    if vr.validation_result else None
                ),
                objective_score=(
                    1.0 if (vr.validation_result and vr.validation_result.objective_valid) else 0.0
                    if vr.validation_result else None
                ),
                bloom_score=None,
                duplicate_score=(
                    vr.duplicate_result.similarity_score
                    if vr.duplicate_result else None
                ),
                reason=rev.reason,
                confidence_score=rev.confidence_score,
                status=rev.status,
            )
            self.db.add(rev_db)

        integration_repository = GenerationIntegrationRepository(self.db)
        for record in integration_records:
            integration_repository.save_record(record, owner_id=owner_id, commit=False)

        self.db.commit()
        self.db.refresh(run)
        return run

    def get_run(self, run_id: str) -> Optional[GenerationRunDB]:
        return self.db.query(GenerationRunDB).filter(GenerationRunDB.id == run_id).first()

    def list_variations_for_run(
        self,
        run_id: str,
        *,
        include_rejected: bool = False,
        approved_only: bool = False,
    ) -> List[QuestionVariationDB]:
        q = self.db.query(QuestionVariationDB).filter(QuestionVariationDB.run_id == run_id)
        if not include_rejected:
            q = q.filter(QuestionVariationDB.is_accepted == 1)
        if approved_only:
            q = q.filter(QuestionVariationDB.approval_status == "approved")
        return q.order_by(QuestionVariationDB.created_at.asc(), QuestionVariationDB.id.asc()).all()

    @staticmethod
    def serialize_run(run: GenerationRunDB, extra: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        payload = {
            "id": run.id,
            "seed_question": run.seed_question,
            "domain": run.domain,
            "topic": run.topic,
            "subtopic": run.subtopic,
            "learning_objective": run.learning_objective,
            "question_type": run.question_type or "quantitative",
            "target_difficulty": run.target_difficulty,
            "status": run.status or "completed",
            "requested_count": run.requested_count,
            "generated_count": run.generated_count or (run.accepted_count + (run.rejected_count or 0)),
            "accepted_count": run.accepted_count,
            "rejected_count": run.rejected_count or 0,
            "duplicate_count": run.duplicate_count,
            "duplicate_rate": run.duplicate_rate,
            "generation_time_seconds": run.generation_time_seconds,
            "verification_status": run.verification_status or "not_verified",
            "error_detail": run.error_detail,
            "owner_id": run.owner_id,
            "job_id": run.job_id,
            "created_at": run.created_at.isoformat() if run.created_at else None,
        }
        if extra:
            payload.update(extra)
        return payload

    def list_runs(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        domain: Optional[str] = None,
        run_status: Optional[str] = None,
        question_type: Optional[str] = None,
        verification_status: Optional[str] = None,
        search: Optional[str] = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        owner_id: Optional[str] = None,
    ) -> tuple[list[dict[str, Any]], int]:
        q = self.db.query(GenerationRunDB)
        if owner_id is not None:
            q = q.filter(or_(GenerationRunDB.owner_id == owner_id, GenerationRunDB.owner_id.is_(None)))
        if domain:
            q = q.filter(GenerationRunDB.domain == domain)
        if run_status:
            q = q.filter(GenerationRunDB.status == run_status)
        if question_type:
            q = q.filter(GenerationRunDB.question_type == question_type)
        if verification_status:
            q = q.filter(GenerationRunDB.verification_status == verification_status)
        if search and search.strip():
            like = f"%{search.strip()}%"
            q = q.filter(
                or_(
                    GenerationRunDB.seed_question.ilike(like),
                    GenerationRunDB.topic.ilike(like),
                    GenerationRunDB.learning_objective.ilike(like),
                    GenerationRunDB.id.ilike(like),
                )
            )
        total = q.count()
        sort_map = {
            "created_at": GenerationRunDB.created_at,
            "accepted_count": GenerationRunDB.accepted_count,
            "duplicate_rate": GenerationRunDB.duplicate_rate,
            "domain": GenerationRunDB.domain,
            "generation_time_seconds": GenerationRunDB.generation_time_seconds,
        }
        col = sort_map.get(sort_by, GenerationRunDB.created_at)
        order_col = col.asc() if sort_order.lower() == "asc" else col.desc()
        rows = q.order_by(order_col).offset((page - 1) * page_size).limit(page_size).all()

        # Attach real verification & approval counts per run in bulk
        run_ids = [r.id for r in rows]
        var_counts: dict[str, dict[str, int]] = {}
        if run_ids:
            grouped = (
                self.db.query(
                    QuestionVariationDB.run_id,
                    QuestionVariationDB.is_accepted,
                    QuestionVariationDB.approval_status,
                    QuestionVariationDB.verification_status,
                    func.count(QuestionVariationDB.id),
                )
                .filter(QuestionVariationDB.run_id.in_(run_ids))
                .group_by(
                    QuestionVariationDB.run_id,
                    QuestionVariationDB.is_accepted,
                    QuestionVariationDB.approval_status,
                    QuestionVariationDB.verification_status,
                )
                .all()
            )
            for rid, is_acc, app_st, ver_st, cnt in grouped:
                bucket = var_counts.setdefault(rid, {"approved_count": 0, "verified_count": 0, "stored_rejected_count": 0})
                if is_acc == 0:
                    bucket["stored_rejected_count"] += cnt
                else:
                    if app_st == "approved":
                        bucket["approved_count"] += cnt
                    if ver_st in {"completed", "missing_evidence"}:
                        bucket["verified_count"] += cnt

        return [
            self.serialize_run(r, var_counts.get(r.id, {"approved_count": 0, "verified_count": 0, "stored_rejected_count": 0}))
            for r in rows
        ], total

    def _serialize_candidate(
        self,
        var: QuestionVariationDB,
        integration: Optional[GenerationIntegrationDB] = None,
        verification_summary: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        evidence_list = []
        provenance_status = "not_configured"
        retrieval_error = None
        if integration is not None:
            provenance_status = integration.provenance_status
            retrieval_error = integration.retrieval_error
            evidence_list = [_loads_safe(row.record_json, {}) for row in integration.evidence]
        return {
            "id": var.id,
            "run_id": var.run_id,
            "candidate_id": var.candidate_id,
            "question": var.question,
            "answer_key": var.answer_key,
            "difficulty": var.difficulty,
            "domain": var.domain,
            "topic": var.topic,
            "question_type": var.question_type or "quantitative",
            "seed_question": var.seed_question,
            "learning_objective": var.learning_objective,
            "is_accepted": bool(var.is_accepted),
            "approval_status": var.approval_status or ("rejected" if not var.is_accepted else "pending"),
            "verification_status": var.verification_status or "not_verified",
            "verification_run_id": var.verification_run_id or (integration.verification_run_id if integration else None),
            "duplicate_score": var.duplicate_score,
            "validation_summary": _loads_safe(var.validation_summary_json),
            "rejection_reasons": _loads_safe(var.rejection_reasons_json, []),
            "provenance_status": provenance_status,
            "retrieval_error": retrieval_error,
            "evidence_count": len(evidence_list),
            "retrieved_evidence": evidence_list,
            "verification_summary": verification_summary,
            "created_at": var.created_at.isoformat() if var.created_at else None,
        }

    def list_candidates(
        self,
        run_id: str,
        *,
        state: Optional[str] = None,  # all | accepted | rejected | pending
        approval_status: Optional[str] = None,
        verification_status: Optional[str] = None,
        search: Optional[str] = None,
        sort_by: str = "created_at",
        sort_order: str = "asc",
        page: int = 1,
        page_size: int = 60,
    ) -> tuple[list[dict[str, Any]], int]:
        q = self.db.query(QuestionVariationDB).filter(QuestionVariationDB.run_id == run_id)
        if state == "accepted":
            q = q.filter(QuestionVariationDB.is_accepted == 1)
        elif state == "rejected":
            q = q.filter(QuestionVariationDB.is_accepted == 0)
        elif state == "pending":
            q = q.filter(QuestionVariationDB.is_accepted == 1, QuestionVariationDB.approval_status == "pending")
        if approval_status:
            q = q.filter(QuestionVariationDB.approval_status == approval_status)
        if verification_status:
            q = q.filter(QuestionVariationDB.verification_status == verification_status)
        if search and search.strip():
            like = f"%{search.strip()}%"
            q = q.filter(or_(QuestionVariationDB.question.ilike(like), QuestionVariationDB.answer_key.ilike(like)))
        total = q.count()
        sort_map = {
            "created_at": QuestionVariationDB.created_at,
            "difficulty": QuestionVariationDB.difficulty,
            "duplicate_score": QuestionVariationDB.duplicate_score,
            "approval_status": QuestionVariationDB.approval_status,
            "verification_status": QuestionVariationDB.verification_status,
        }
        col = sort_map.get(sort_by, QuestionVariationDB.created_at)
        order_col = col.desc() if sort_order.lower() == "desc" else col.asc()
        rows = q.order_by(order_col, QuestionVariationDB.id.asc()).offset((page - 1) * page_size).limit(page_size).all()

        cand_ids = [r.candidate_id for r in rows if r.candidate_id]
        integrations: dict[str, GenerationIntegrationDB] = {}
        if cand_ids:
            for item in (
                self.db.query(GenerationIntegrationDB)
                .filter(
                    GenerationIntegrationDB.generation_run_id == run_id,
                    GenerationIntegrationDB.candidate_id.in_(cand_ids),
                )
                .all()
            ):
                integrations[item.candidate_id] = item

        ver_run_ids = list({
            r.verification_run_id or (integrations[r.candidate_id].verification_run_id if r.candidate_id in integrations else None)
            for r in rows
        } - {None})
        ver_summaries: dict[str, dict[str, Any]] = {}
        if ver_run_ids:
            for vr in self.db.query(VerificationRunDB).filter(VerificationRunDB.id.in_(ver_run_ids)).all():
                claim_counts: dict[str, int] = {}
                for c in vr.claims:
                    claim_counts[c.status] = claim_counts.get(c.status, 0) + 1
                ver_summaries[vr.id] = {
                    "verification_run_id": vr.id,
                    "reliability_score": vr.reliability_score,
                    "reliability_status": vr.reliability_status,
                    "claim_counts": claim_counts,
                    "created_at": vr.created_at.isoformat() if vr.created_at else None,
                }

        results = []
        for r in rows:
            integ = integrations.get(r.candidate_id) if r.candidate_id else None
            vrid = r.verification_run_id or (integ.verification_run_id if integ else None)
            results.append(self._serialize_candidate(r, integ, ver_summaries.get(vrid) if vrid else None))
        return results, total

    def update_candidate_approval(
        self, run_id: str, identifier: str, approval_status: str
    ) -> Optional[dict[str, Any]]:
        if approval_status not in {"pending", "approved", "rejected"}:
            raise ValueError("approval_status must be pending, approved, or rejected.")
        var = (
            self.db.query(QuestionVariationDB)
            .filter(
                QuestionVariationDB.run_id == run_id,
                or_(QuestionVariationDB.id == identifier, QuestionVariationDB.candidate_id == identifier),
            )
            .first()
        )
        if var is None:
            return None
        if not var.is_accepted and approval_status == "approved":
            raise ValueError("Rejected candidates cannot be approved directly; regenerate first.")
        var.approval_status = approval_status
        self.db.commit()
        self.db.refresh(var)
        integ = None
        if var.candidate_id:
            integ = (
                self.db.query(GenerationIntegrationDB)
                .filter(
                    GenerationIntegrationDB.generation_run_id == run_id,
                    GenerationIntegrationDB.candidate_id == var.candidate_id,
                )
                .first()
            )
        return self._serialize_candidate(var, integ)

    def bulk_approve_candidates(
        self,
        run_id: str,
        candidate_ids: Optional[List[str]] = None,
        *,
        only_verified: bool = False,
    ) -> dict[str, Any]:
        q = self.db.query(QuestionVariationDB).filter(
            QuestionVariationDB.run_id == run_id,
            QuestionVariationDB.is_accepted == 1,
        )
        if candidate_ids:
            q = q.filter(
                or_(
                    QuestionVariationDB.id.in_(candidate_ids),
                    QuestionVariationDB.candidate_id.in_(candidate_ids),
                )
            )
        if only_verified:
            q = q.filter(QuestionVariationDB.verification_status == "completed")
        rows = q.all()
        updated = 0
        for row in rows:
            if row.approval_status != "approved":
                row.approval_status = "approved"
                updated += 1
        self.db.commit()
        return {"run_id": run_id, "approved_count": updated, "matched_count": len(rows)}

    def list_questions(
        self,
        *,
        page: int = 1,
        page_size: int = 24,
        search: Optional[str] = None,
        domain: Optional[str] = None,
        topic: Optional[str] = None,
        question_type: Optional[str] = None,
        difficulty_band: Optional[str] = None,  # easy | medium | hard
        verification_status: Optional[str] = None,
        approval_status: Optional[str] = None,
        include_rejected: bool = False,
        run_id: Optional[str] = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        owner_id: Optional[str] = None,
    ) -> tuple[list[dict[str, Any]], int]:
        q = self.db.query(QuestionVariationDB)
        if owner_id is not None:
            q = q.filter(or_(QuestionVariationDB.owner_id == owner_id, QuestionVariationDB.owner_id.is_(None)))
        if not include_rejected:
            q = q.filter(QuestionVariationDB.is_accepted == 1)
        if run_id:
            q = q.filter(QuestionVariationDB.run_id == run_id)
        if domain:
            q = q.filter(QuestionVariationDB.domain == domain)
        if topic:
            q = q.filter(QuestionVariationDB.topic.ilike(f"%{topic.strip()}%"))
        if question_type:
            q = q.filter(QuestionVariationDB.question_type == question_type)
        if difficulty_band == "easy":
            q = q.filter(QuestionVariationDB.difficulty < 0.36)
        elif difficulty_band == "medium":
            q = q.filter(QuestionVariationDB.difficulty >= 0.36, QuestionVariationDB.difficulty <= 0.65)
        elif difficulty_band == "hard":
            q = q.filter(QuestionVariationDB.difficulty > 0.65)
        if verification_status:
            q = q.filter(QuestionVariationDB.verification_status == verification_status)
        if approval_status:
            q = q.filter(QuestionVariationDB.approval_status == approval_status)
        if search and search.strip():
            like = f"%{search.strip()}%"
            q = q.filter(
                or_(
                    QuestionVariationDB.question.ilike(like),
                    QuestionVariationDB.answer_key.ilike(like),
                    QuestionVariationDB.learning_objective.ilike(like),
                    QuestionVariationDB.topic.ilike(like),
                )
            )
        total = q.count()
        sort_map = {
            "created_at": QuestionVariationDB.created_at,
            "difficulty": QuestionVariationDB.difficulty,
            "domain": QuestionVariationDB.domain,
            "verification_status": QuestionVariationDB.verification_status,
            "approval_status": QuestionVariationDB.approval_status,
        }
        col = sort_map.get(sort_by, QuestionVariationDB.created_at)
        order_col = col.asc() if sort_order.lower() == "asc" else col.desc()
        rows = q.order_by(order_col, QuestionVariationDB.id.asc()).offset((page - 1) * page_size).limit(page_size).all()

        # Fetch integration metadata for returned rows
        run_cand_pairs = [(r.run_id, r.candidate_id) for r in rows if r.candidate_id]
        integ_map: dict[tuple[str, str], GenerationIntegrationDB] = {}
        if run_cand_pairs:
            rids = list({pair[0] for pair in run_cand_pairs})
            cids = list({pair[1] for pair in run_cand_pairs})
            for integ in (
                self.db.query(GenerationIntegrationDB)
                .filter(
                    GenerationIntegrationDB.generation_run_id.in_(rids),
                    GenerationIntegrationDB.candidate_id.in_(cids),
                )
                .all()
            ):
                integ_map[(integ.generation_run_id, integ.candidate_id)] = integ

        return [
            self._serialize_candidate(r, integ_map.get((r.run_id, r.candidate_id)) if r.candidate_id else None)
            for r in rows
        ], total

    def dashboard_stats(self, *, owner_id: Optional[str] = None) -> dict[str, Any]:
        run_q = self.db.query(GenerationRunDB)
        var_q = self.db.query(QuestionVariationDB)
        ver_q = self.db.query(VerificationRunDB)
        if owner_id is not None:
            run_q = run_q.filter(or_(GenerationRunDB.owner_id == owner_id, GenerationRunDB.owner_id.is_(None)))
            var_q = var_q.filter(or_(QuestionVariationDB.owner_id == owner_id, QuestionVariationDB.owner_id.is_(None)))
            ver_q = ver_q.filter(or_(VerificationRunDB.owner_id == owner_id, VerificationRunDB.owner_id.is_(None)))

        runs_all = run_q.order_by(GenerationRunDB.created_at.desc()).all()
        total_runs = len(runs_all)
        total_requested = sum(r.requested_count or 0 for r in runs_all)
        total_accepted = sum(r.accepted_count or 0 for r in runs_all)
        total_rejected = sum(r.rejected_count or 0 for r in runs_all)
        total_generated = sum(
            (r.generated_count if (r.generated_count or 0) > 0 else (r.accepted_count or 0) + (r.rejected_count or 0))
            for r in runs_all
        )
        avg_dup_rate = round(sum(r.duplicate_rate or 0.0 for r in runs_all) / max(1, total_runs), 4) if total_runs else 0.0
        acceptance_rate = round(total_accepted / max(1, total_requested), 4) if total_requested else 0.0

        total_variations_stored = var_q.filter(QuestionVariationDB.is_accepted == 1).count()
        total_approved_questions = var_q.filter(QuestionVariationDB.is_accepted == 1, QuestionVariationDB.approval_status == "approved").count()
        total_verified_questions = var_q.filter(QuestionVariationDB.is_accepted == 1, QuestionVariationDB.verification_status.in_(["completed", "missing_evidence"])).count()

        # Difficulty distribution from real stored accepted variations
        diff_easy = var_q.filter(QuestionVariationDB.is_accepted == 1, QuestionVariationDB.difficulty < 0.36).count()
        diff_medium = var_q.filter(QuestionVariationDB.is_accepted == 1, QuestionVariationDB.difficulty >= 0.36, QuestionVariationDB.difficulty <= 0.65).count()
        diff_hard = var_q.filter(QuestionVariationDB.is_accepted == 1, QuestionVariationDB.difficulty > 0.65).count()

        # Domain breakdown
        domain_map: dict[str, dict[str, Any]] = {}
        for r in runs_all:
            d = domain_map.setdefault(r.domain, {"domain": r.domain, "runs": 0, "accepted": 0, "requested": 0, "duplicate_rate_sum": 0.0})
            d["runs"] += 1
            d["accepted"] += r.accepted_count or 0
            d["requested"] += r.requested_count or 0
            d["duplicate_rate_sum"] += r.duplicate_rate or 0.0
        domain_breakdown = sorted(
            [
                {
                    "domain": item["domain"],
                    "runs": item["runs"],
                    "accepted": item["accepted"],
                    "requested": item["requested"],
                    "acceptance_rate": round(item["accepted"] / max(1, item["requested"]), 4),
                    "avg_duplicate_rate": round(item["duplicate_rate_sum"] / max(1, item["runs"]), 4),
                }
                for item in domain_map.values()
            ],
            key=lambda x: x["runs"],
            reverse=True,
        )

        # Daily trends from real timestamps (latest 14 distinct days present)
        day_map: dict[str, dict[str, Any]] = {}
        for r in runs_all:
            day_key = r.created_at.strftime("%Y-%m-%d") if r.created_at else "unknown"
            bucket = day_map.setdefault(day_key, {"date": day_key, "runs": 0, "accepted": 0, "requested": 0})
            bucket["runs"] += 1
            bucket["accepted"] += r.accepted_count or 0
            bucket["requested"] += r.requested_count or 0
        generation_trends = sorted(day_map.values(), key=lambda x: x["date"])[-14:]

        # Verification & claim breakdown
        total_verifications = ver_q.count()
        claim_rows = (
            self.db.query(VerificationClaimDB.status, func.count(VerificationClaimDB.id))
            .group_by(VerificationClaimDB.status)
            .all()
        )
        claim_counts = {status_key: count for status_key, count in claim_rows}

        pending_reviews = self.db.query(ReviewItemDB).filter(ReviewItemDB.status == "pending").count()
        total_reviews = self.db.query(ReviewItemDB).count()
        pending_claim_reviews = self.db.query(VerificationClaimDB).filter(VerificationClaimDB.review_status == "pending").count()
        active_jobs = self.db.query(GenerationJobDB).filter(
            GenerationJobDB.status.in_(["QUEUED", "RUNNING", "VALIDATING", "VERIFYING"])
        ).count()
        total_assessments = self.db.query(AssessmentDB).count()

        recent_runs = [self.serialize_run(r) for r in runs_all[:8]]
        recent_verifications = [
            {
                "id": vr.id,
                "question": vr.question,
                "domain": vr.domain,
                "reliability_score": vr.reliability_score,
                "reliability_status": vr.reliability_status,
                "created_at": vr.created_at.isoformat() if vr.created_at else None,
            }
            for vr in ver_q.order_by(VerificationRunDB.created_at.desc()).limit(6).all()
        ]

        return {
            "totals": {
                "runs": total_runs,
                "questions_requested": total_requested,
                "questions_generated": total_generated,
                "accepted_candidates": total_accepted,
                "rejected_candidates": total_rejected,
                "stored_variations": total_variations_stored,
                "approved_questions": total_approved_questions,
                "verified_questions": total_verified_questions,
                "verification_runs": total_verifications,
                "pending_reviews": pending_reviews,
                "total_reviews": total_reviews,
                "pending_claim_reviews": pending_claim_reviews,
                "active_jobs": active_jobs,
                "assessments": total_assessments,
            },
            "rates": {
                "acceptance_rate": acceptance_rate,
                "average_duplicate_rate": avg_dup_rate,
            },
            "claims": {
                "supported": claim_counts.get("supported", 0),
                "contradicted": claim_counts.get("contradicted", 0),
                "unsupported": claim_counts.get("unsupported", 0),
                "insufficient_evidence": claim_counts.get("insufficient_evidence", 0),
                "requires_human_review": claim_counts.get("requires_human_review", 0),
                "total": sum(claim_counts.values()),
            },
            "difficulty_distribution": {
                "easy": diff_easy,
                "medium": diff_medium,
                "hard": diff_hard,
            },
            "domain_breakdown": domain_breakdown,
            "generation_trends": generation_trends,
            "recent_runs": recent_runs,
            "recent_verifications": recent_verifications,
        }

    # ---------------------------------------------------------------- reviews

    def list_reviews(self, status: Optional[str] = None) -> List[ReviewItemDB]:
        q = self.db.query(ReviewItemDB)
        if status:
            q = q.filter(ReviewItemDB.status == status)
        return q.order_by(ReviewItemDB.created_at.desc()).all()

    def update_review_status(self, review_id: str, status_value: str) -> Optional[ReviewItemDB]:
        rev = self.db.query(ReviewItemDB).filter(ReviewItemDB.id == review_id).first()
        if rev is None:
            return None
        rev.status = status_value
        self.db.commit()
        self.db.refresh(rev)
        return rev


class GenerationIntegrationRepository:
    """Persist and retrieve internal PS8-to-PS2 integration records."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _metadata(record: dict[str, Any]) -> dict[str, Any]:
        value = record.get("metadata")
        return dict(value) if isinstance(value, dict) else {}

    @staticmethod
    def _first(record: dict[str, Any], metadata: dict[str, Any], *names: str) -> Any:
        for name in names:
            if record.get(name) is not None:
                return record.get(name)
            if metadata.get(name) is not None:
                return metadata.get(name)
        return None

    @staticmethod
    def _text(value: Any) -> Optional[str]:
        return None if value is None else str(value)

    @staticmethod
    def _float(value: Any) -> Optional[float]:
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @classmethod
    def _evidence_model(cls, integration_id: str, position: int, record: dict[str, Any]) -> GenerationEvidenceDB:
        metadata = cls._metadata(record)
        heading_hierarchy = cls._first(record, metadata, "heading_hierarchy", "headings")
        text_value = cls._first(record, metadata, "text", "passage")
        return GenerationEvidenceDB(
            integration_id=integration_id,
            position=position,
            chunk_id=cls._text(cls._first(record, metadata, "chunk_id", "id")),
            document_id=cls._text(cls._first(record, metadata, "document_id")),
            source_path=cls._text(cls._first(record, metadata, "source_path", "source")),
            title=cls._text(cls._first(record, metadata, "title")),
            domain=cls._text(cls._first(record, metadata, "domain")),
            page=(str(cls._first(record, metadata, "page")) if cls._first(record, metadata, "page") is not None else None),
            section=cls._text(cls._first(record, metadata, "section")),
            heading_hierarchy_json=(
                json.dumps(heading_hierarchy, ensure_ascii=False)
                if heading_hierarchy is not None else None
            ),
            similarity_score=cls._float(cls._first(record, metadata, "similarity", "score")),
            passage_text=str(text_value or ""),
            record_json=json.dumps(record, ensure_ascii=False, sort_keys=True, default=str),
        )

    @staticmethod
    def _record_payload(record: GenerationIntegrationRecord) -> dict[str, Any]:
        return {
            "question": record.question,
            "answer_key": record.answer_key,
            "domain": record.domain,
            "learning_objective": record.learning_objective,
            "retrieval_query": record.retrieval_query,
            "provenance_status": record.provenance_status,
            "retrieval_error": record.retrieval_error,
            "retrieved_evidence": record.retrieved_evidence,
        }

    @classmethod
    def _matches_record(cls, item: GenerationIntegrationDB, record: GenerationIntegrationRecord) -> bool:
        if item.generation_run_id != record.generation_run_id or item.candidate_id != record.candidate_id:
            return False
        if any(getattr(item, key) != value for key, value in cls._record_payload(record).items() if key != "retrieved_evidence"):
            return False
        stored_evidence = [json.loads(row.record_json) for row in item.evidence]
        return stored_evidence == record.retrieved_evidence

    def save_record(
        self,
        record: GenerationIntegrationRecord,
        *,
        verification_result: Optional[GenerationCandidateVerificationResult | dict[str, Any]] = None,
        evaluation_metrics: Optional[dict[str, Any]] = None,
        owner_id: Optional[str] = None,
        commit: bool = True,
    ) -> GenerationIntegrationDB:
        """Save one immutable candidate record, idempotently for the same IDs."""

        item = (
            self.db.query(GenerationIntegrationDB)
            .filter(
                GenerationIntegrationDB.generation_run_id == record.generation_run_id,
                GenerationIntegrationDB.candidate_id == record.candidate_id,
            )
            .first()
        )
        if item is not None:
            if not self._matches_record(item, record):
                raise ValueError(
                    "An integration record already exists with different candidate or evidence content."
                )
        else:
            item = GenerationIntegrationDB(
                generation_run_id=record.generation_run_id,
                candidate_id=record.candidate_id,
                question=record.question,
                answer_key=record.answer_key,
                domain=record.domain,
                learning_objective=record.learning_objective,
                retrieval_query=record.retrieval_query,
                provenance_status=record.provenance_status,
                retrieval_error=record.retrieval_error,
                owner_id=owner_id,
            )
            self.db.add(item)
            self.db.flush()
            for position, evidence in enumerate(record.retrieved_evidence):
                self.db.add(self._evidence_model(item.id, position, evidence))

        if verification_result is not None:
            self._save_verification(item, verification_result, evaluation_metrics)

        if commit:
            self.db.commit()
            self.db.refresh(item)
        return item

    def _sync_variation_and_run_status(self, item: GenerationIntegrationDB) -> None:
        """Mirror candidate verification outcome onto QuestionVariationDB and GenerationRunDB."""
        var = (
            self.db.query(QuestionVariationDB)
            .filter(
                QuestionVariationDB.run_id == item.generation_run_id,
                QuestionVariationDB.candidate_id == item.candidate_id,
            )
            .first()
        )
        if var is not None:
            var.verification_status = item.verification_status
            var.verification_run_id = item.verification_run_id

        run = self.db.query(GenerationRunDB).filter(GenerationRunDB.id == item.generation_run_id).first()
        if run is not None:
            accepted_rows = (
                self.db.query(QuestionVariationDB.verification_status)
                .filter(QuestionVariationDB.run_id == run.id, QuestionVariationDB.is_accepted == 1)
                .all()
            )
            statuses = [r[0] or "not_verified" for r in accepted_rows]
            if not statuses:
                run.verification_status = item.verification_status
            elif all(s == "completed" for s in statuses):
                run.verification_status = "completed"
            elif any(s in {"completed", "missing_evidence", "verification_failed"} for s in statuses):
                run.verification_status = "partial"
            else:
                run.verification_status = "not_verified"

    def _save_verification(
        self,
        item: GenerationIntegrationDB,
        result: GenerationCandidateVerificationResult | dict[str, Any],
        evaluation_metrics: Optional[dict[str, Any]],
        *,
        allow_rerun: bool = False,
    ) -> None:
        payload = result.model_dump() if isinstance(result, GenerationCandidateVerificationResult) else dict(result)
        item.verification_status = str(payload.get("status") or "verification_failed")
        item.verification_error = payload.get("error")
        report = payload.get("verification")
        reliability_score = None
        if isinstance(report, dict):
            reliability_score = (report.get("reliability") or {}).get("score")
            if item.verification_run_id is None or allow_rerun:
                verification_run = VerificationRepository(self.db).save_report(
                    report,
                    metrics=evaluation_metrics,
                    owner_id=item.owner_id,
                    commit=False,
                )
                item.verification_run_id = verification_run.id

            semantic = report.get("semantic_consistency")
            if not isinstance(semantic, dict):
                item.semantic_nli_status = "disabled"
                item.semantic_nli_json = None
            else:
                item.semantic_nli_json = json.dumps(semantic, ensure_ascii=False)
                outcomes = [
                    outcome
                    for claim in semantic.get("claim_results", [])
                    if isinstance(claim, dict)
                    for outcome in claim.get("outcomes", [])
                    if isinstance(outcome, dict)
                ]
                item.semantic_nli_status = (
                    "available" if any(outcome.get("available") for outcome in outcomes)
                    else "unavailable"
                )
            if evaluation_metrics is not None:
                item.evaluation_metrics_json = json.dumps(evaluation_metrics, ensure_ascii=False)

        self.db.add(
            CandidateVerificationHistoryDB(
                generation_run_id=item.generation_run_id,
                candidate_id=item.candidate_id,
                verification_run_id=item.verification_run_id,
                status=item.verification_status,
                evidence_count=int(payload.get("evidence_count") or len(item.evidence)),
                reliability_score=reliability_score,
                error=item.verification_error,
            )
        )
        self._sync_variation_and_run_status(item)

    def get(self, generation_run_id: str, candidate_id: str) -> Optional[dict[str, Any]]:
        item = (
            self.db.query(GenerationIntegrationDB)
            .filter(
                GenerationIntegrationDB.generation_run_id == generation_run_id,
                GenerationIntegrationDB.candidate_id == candidate_id,
            )
            .first()
        )
        return self.serialize(item) if item else None

    def get_by_id(self, integration_id: str) -> Optional[dict[str, Any]]:
        item = self.db.query(GenerationIntegrationDB).filter(GenerationIntegrationDB.id == integration_id).first()
        return self.serialize(item) if item else None

    def list_for_run(self, generation_run_id: str) -> list[dict[str, Any]]:
        rows = (
            self.db.query(GenerationIntegrationDB)
            .filter(GenerationIntegrationDB.generation_run_id == generation_run_id)
            .order_by(GenerationIntegrationDB.created_at.asc(), GenerationIntegrationDB.id.asc())
            .all()
        )
        return [self.serialize(row) for row in rows]

    def list_verification_history(self, generation_run_id: str, candidate_id: str) -> list[dict[str, Any]]:
        rows = (
            self.db.query(CandidateVerificationHistoryDB)
            .filter(
                CandidateVerificationHistoryDB.generation_run_id == generation_run_id,
                CandidateVerificationHistoryDB.candidate_id == candidate_id,
            )
            .order_by(CandidateVerificationHistoryDB.created_at.desc())
            .all()
        )
        return [
            {
                "id": row.id,
                "verification_run_id": row.verification_run_id,
                "status": row.status,
                "evidence_count": row.evidence_count,
                "reliability_score": row.reliability_score,
                "error": row.error,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ]

    def save_verification(
        self,
        record: GenerationIntegrationRecord,
        result: GenerationCandidateVerificationResult | dict[str, Any],
        *,
        evaluation_metrics: Optional[dict[str, Any]] = None,
        allow_rerun: bool = False,
    ) -> dict[str, Any]:
        item = (
            self.db.query(GenerationIntegrationDB)
            .filter(
                GenerationIntegrationDB.generation_run_id == record.generation_run_id,
                GenerationIntegrationDB.candidate_id == record.candidate_id,
            )
            .first()
        )
        if item is None:
            self.save_record(record, commit=False)
            item = (
                self.db.query(GenerationIntegrationDB)
                .filter(
                    GenerationIntegrationDB.generation_run_id == record.generation_run_id,
                    GenerationIntegrationDB.candidate_id == record.candidate_id,
                )
                .first()
            )
        if item is None:
            raise RuntimeError("Could not create the integration record before verification persistence.")
        self._save_verification(item, result, evaluation_metrics, allow_rerun=allow_rerun)
        self.db.commit()
        self.db.refresh(item)
        return self.serialize(item)

    def serialize(self, item: GenerationIntegrationDB) -> dict[str, Any]:
        verification = None
        if item.verification_run_id:
            verification = VerificationRepository(self.db).get_report(item.verification_run_id)
        return {
            "id": item.id,
            "generation_run_id": item.generation_run_id,
            "candidate_id": item.candidate_id,
            "question": item.question,
            "answer_key": item.answer_key,
            "domain": item.domain,
            "learning_objective": item.learning_objective,
            "retrieval_query": item.retrieval_query,
            "provenance_status": item.provenance_status,
            "retrieval_error": item.retrieval_error,
            "verification_status": item.verification_status,
            "verification_run_id": item.verification_run_id,
            "verification_error": item.verification_error,
            "semantic_nli_status": item.semantic_nli_status,
            "semantic_nli": _loads_safe(item.semantic_nli_json),
            "evaluation_metrics": _loads_safe(item.evaluation_metrics_json),
            "retrieved_evidence": [_loads_safe(row.record_json, {}) for row in item.evidence],
            "verification": verification,
            "created_at": item.created_at.isoformat() if item.created_at else None,
        }


class VerificationRepository:
    """Persistence adapter for verification reports using the shared DB session."""

    def __init__(self, db: Session):
        self.db = db

    def save_report(
        self,
        report: dict[str, Any],
        metrics: Optional[dict[str, Any]] = None,
        *,
        owner_id: Optional[str] = None,
        commit: bool = True,
    ) -> VerificationRunDB:
        reliability = report.get("reliability") or {}
        run = VerificationRunDB(
            question=report["question"], answer=report["answer"], domain=report.get("domain"),
            reliability_score=float(reliability.get("score", 0.0)),
            reliability_status=str(reliability.get("status", "requires_human_review")),
            metrics_json=json.dumps(metrics, ensure_ascii=False) if metrics is not None else None,
            limitations_json=json.dumps(report.get("limitations", []), ensure_ascii=False),
            owner_id=owner_id,
        )
        self.db.add(run)
        self.db.flush()
        now = datetime.now(timezone.utc)
        for item in report.get("claims", []):
            ev = item.get("evidence")
            claim = VerificationClaimDB(
                run_id=run.id, claim=item["claim"], status=item["status"],
                score=float(item.get("score", 0.0)), reason=item.get("reason", ""),
                evidence_json=json.dumps(ev, ensure_ascii=False),
                verification_method=str(item.get("verification_method") or "deterministic"),
                supporting_evidence_json=json.dumps(item.get("supporting_evidence"), ensure_ascii=False) if item.get("supporting_evidence") is not None else None,
                contradicting_evidence_json=json.dumps(item.get("contradicting_evidence"), ensure_ascii=False) if item.get("contradicting_evidence") is not None else None,
                source_title=item.get("source_title") or ((ev or {}).get("title") if isinstance(ev, dict) else None),
                verified_at=now,
            )
            self.db.add(claim)
            self.db.flush()
            item["id"] = claim.id
        if commit:
            self.db.commit()
            self.db.refresh(run)
        return run

    @staticmethod
    def _serialize(run: VerificationRunDB) -> dict[str, Any]:
        claims = []
        for item in run.claims:
            claims.append({
                "id": item.id,
                "claim": item.claim,
                "status": item.status,
                "score": item.score,
                "reason": item.reason,
                "verification_method": getattr(item, "verification_method", None) or "deterministic",
                "evidence": _loads_safe(item.evidence_json),
                "supporting_evidence": _loads_safe(getattr(item, "supporting_evidence_json", None), []),
                "contradicting_evidence": _loads_safe(getattr(item, "contradicting_evidence_json", None), []),
                "source_title": getattr(item, "source_title", None),
                "verified_at": item.verified_at.isoformat() if getattr(item, "verified_at", None) else None,
                "review": {
                    "status": item.review_status,
                    "decision": item.reviewer_decision,
                    "notes": item.reviewer_notes,
                    "reviewed_at": item.reviewed_at.isoformat() if item.reviewed_at else None,
                },
            })
        return {
            "id": run.id, "question": run.question, "answer": run.answer, "domain": run.domain,
            "evidence_count": sum(1 for item in claims if item["evidence"] is not None),
            "claims": claims, "reliability": {"score": run.reliability_score, "status": run.reliability_status},
            "metrics": _loads_safe(run.metrics_json),
            "limitations": _loads_safe(run.limitations_json, []),
            "created_at": run.created_at.isoformat() if run.created_at else None,
        }

    def get_report(self, verification_id: str) -> Optional[dict[str, Any]]:
        run = self.db.query(VerificationRunDB).filter(VerificationRunDB.id == verification_id).first()
        return self._serialize(run) if run else None

    def get_report_owner_id(self, verification_id: str) -> Optional[str]:
        run = self.db.query(VerificationRunDB).filter(VerificationRunDB.id == verification_id).first()
        return run.owner_id if run else None

    def list_reports(
        self,
        offset: int = 0,
        limit: int = 20,
        owner_id: Optional[str] = None,
    ) -> tuple[list[dict[str, Any]], int]:
        query = self.db.query(VerificationRunDB)
        if owner_id is not None:
            query = query.filter(
                or_(VerificationRunDB.owner_id == owner_id, VerificationRunDB.owner_id.is_(None))
            )
        query = query.order_by(VerificationRunDB.created_at.desc())
        total = query.count()
        return [self._serialize(item) for item in query.offset(offset).limit(limit).all()], total

    def get_claim(self, claim_id: str) -> Optional[VerificationClaimDB]:
        return self.db.query(VerificationClaimDB).filter(VerificationClaimDB.id == claim_id).first()

    def list_pending_reviews(
        self,
        limit: int = 100,
        owner_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        query = self.db.query(VerificationClaimDB).filter(VerificationClaimDB.review_status == "pending")
        if owner_id is not None:
            query = query.join(
                VerificationRunDB, VerificationClaimDB.run_id == VerificationRunDB.id
            ).filter(
                or_(VerificationRunDB.owner_id == owner_id, VerificationRunDB.owner_id.is_(None))
            )
        claims = query.limit(limit).all()
        return [{"id": item.id, "run_id": item.run_id, "claim": item.claim, "status": item.status, "score": item.score, "reason": item.reason} for item in claims]

    def review_claim(self, claim_id: str, decision: str, notes: Optional[str] = None) -> Optional[dict[str, Any]]:
        if decision not in {"approved", "rejected", "corrected"}:
            raise ValueError("decision must be approved, rejected, or corrected")
        claim = self.get_claim(claim_id)
        if claim is None:
            return None
        now = datetime.now(timezone.utc)
        claim.review_status = decision
        claim.reviewer_decision = decision
        claim.reviewer_notes = notes
        claim.reviewed_at = now
        self.db.add(VerificationReviewHistoryDB(claim_id=claim.id, decision=decision, notes=notes, created_at=now))
        self.db.commit()
        self.db.refresh(claim)
        return {"id": claim.id, "status": claim.review_status, "decision": claim.reviewer_decision, "notes": claim.reviewer_notes, "reviewed_at": claim.reviewed_at.isoformat()}

    def review_history(self, claim_id: str) -> list[dict[str, Any]]:
        rows = self.db.query(VerificationReviewHistoryDB).filter(VerificationReviewHistoryDB.claim_id == claim_id).order_by(VerificationReviewHistoryDB.created_at.asc()).all()
        return [{"id": row.id, "decision": row.decision, "notes": row.notes, "created_at": row.created_at.isoformat()} for row in rows]


class GenerationJobRepository:
    """CRUD helper for persistent background generation jobs."""

    def __init__(self, db: Session):
        self.db = db

    def create(self, payload: dict[str, Any]) -> GenerationJobDB:
        now = datetime.now(timezone.utc)
        job = GenerationJobDB(**payload, status="QUEUED", progress_pct=0.0, created_at=now, updated_at=now)
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def get(self, job_id: str) -> Optional[GenerationJobDB]:
        return self.db.query(GenerationJobDB).filter(GenerationJobDB.id == job_id).first()

    def list_jobs(self, limit: int = 20, owner_id: Optional[str] = None) -> list[dict[str, Any]]:
        q = self.db.query(GenerationJobDB)
        if owner_id is not None:
            q = q.filter(or_(GenerationJobDB.owner_id == owner_id, GenerationJobDB.owner_id.is_(None)))
        return [self.serialize(j) for j in q.order_by(GenerationJobDB.created_at.desc()).limit(limit).all()]

    def request_cancel(self, job_id: str) -> Optional[GenerationJobDB]:
        job = self.get(job_id)
        if job is None:
            return None
        if job.status in {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}:
            return job
        job.cancel_requested = True
        job.stage_message = "Cancellation requested."
        if job.status == "QUEUED":
            job.status = "CANCELLED"
            job.completed_at = datetime.now(timezone.utc)
        job.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(job)
        return job

    @staticmethod
    def serialize(job: GenerationJobDB) -> dict[str, Any]:
        return {
            "id": job.id,
            "run_id": job.run_id,
            "domain": job.domain,
            "topic": job.topic,
            "subtopic": job.subtopic,
            "learning_objective": job.learning_objective,
            "seed_question": job.seed_question,
            "question_type": job.question_type,
            "requested_count": job.requested_count,
            "target_difficulty": job.target_difficulty,
            "auto_verify": bool(job.auto_verify),
            "semantic_consistency": bool(job.semantic_consistency),
            "status": job.status,
            "progress_pct": round(float(job.progress_pct or 0.0), 1),
            "stage_message": job.stage_message,
            "generated_count": job.generated_count or 0,
            "accepted_count": job.accepted_count or 0,
            "rejected_count": job.rejected_count or 0,
            "verified_count": job.verified_count or 0,
            "cancel_requested": bool(job.cancel_requested),
            "error_detail": job.error_detail,
            "result_summary": _loads_safe(job.result_summary_json),
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "updated_at": job.updated_at.isoformat() if job.updated_at else None,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        }


class AssessmentRepository:
    """Persistent CRUD for assessments linked to original generation candidates."""

    def __init__(self, db: Session):
        self.db = db

    def save_assessment(
        self,
        *,
        title: str,
        domain: str,
        topic: str,
        learning_objective: Optional[str],
        bloom_level: str,
        difficulty_distribution: dict[str, Any],
        question_types: list[str],
        questions: list[dict[str, Any]],
        assessment_id: Optional[str] = None,
        owner_id: Optional[str] = None,
    ) -> dict[str, Any]:
        easy = sum(1 for q in questions if float(q.get("difficulty", 0.5)) < 0.36)
        hard = sum(1 for q in questions if float(q.get("difficulty", 0.5)) > 0.65)
        med = len(questions) - easy - hard
        ver_statuses = [q.get("verification_status") or "not_verified" for q in questions]
        if ver_statuses and all(s == "completed" for s in ver_statuses):
            ver_status = "completed"
        elif any(s in {"completed", "missing_evidence"} for s in ver_statuses):
            ver_status = "partial"
        else:
            ver_status = "not_verified"
        now = datetime.now(timezone.utc)
        item = AssessmentDB(
            id=assessment_id,
            title=title,
            domain=domain,
            topic=topic,
            learning_objective=learning_objective,
            bloom_level=bloom_level,
            total_questions=len(questions),
            difficulty_distribution_json=json.dumps(difficulty_distribution, ensure_ascii=False),
            difficulty_counts_json=json.dumps({"easy": easy, "medium": med, "hard": hard}),
            question_types_json=json.dumps(question_types, ensure_ascii=False),
            verification_status=ver_status,
            approval_status="draft",
            owner_id=owner_id,
            created_at=now,
            updated_at=now,
        )
        self.db.add(item)
        self.db.flush()
        for pos, q in enumerate(questions):
            opts = q.get("options")
            rubric = q.get("rubric")
            acc = q.get("acceptable_answers")
            self.db.add(
                AssessmentQuestionDB(
                    assessment_id=item.id,
                    position=pos,
                    source_run_id=q.get("source_run_id") or q.get("run_id"),
                    source_candidate_id=q.get("source_candidate_id") or q.get("candidate_id"),
                    source_variation_id=q.get("source_variation_id"),
                    question_type=q.get("question_type") or q.get("type") or "quantitative",
                    question=str(q.get("question") or ""),
                    answer_key=str(q.get("answer_key") or ""),
                    options_json=json.dumps(opts, ensure_ascii=False) if opts is not None else None,
                    difficulty=float(q.get("difficulty", 0.5)),
                    domain=q.get("domain") or domain,
                    learning_objective=q.get("learning_objective") or learning_objective,
                    explanation=q.get("explanation"),
                    rubric_json=json.dumps(rubric, ensure_ascii=False) if rubric is not None else None,
                    acceptable_answers_json=json.dumps(acc, ensure_ascii=False) if acc is not None else None,
                    verification_status=q.get("verification_status") or "not_verified",
                    approval_status=q.get("approval_status") or "pending",
                )
            )
        self.db.commit()
        self.db.refresh(item)
        return self.serialize(item)

    def get(self, assessment_id: str) -> Optional[AssessmentDB]:
        return self.db.query(AssessmentDB).filter(AssessmentDB.id == assessment_id).first()

    def list_assessments(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        domain: Optional[str] = None,
        owner_id: Optional[str] = None,
    ) -> tuple[list[dict[str, Any]], int]:
        q = self.db.query(AssessmentDB)
        if owner_id is not None:
            q = q.filter(or_(AssessmentDB.owner_id == owner_id, AssessmentDB.owner_id.is_(None)))
        if domain:
            q = q.filter(AssessmentDB.domain == domain)
        total = q.count()
        rows = q.order_by(AssessmentDB.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
        return [self.serialize(r, include_questions=False) for r in rows], total

    def update(
        self,
        assessment_id: str,
        *,
        title: Optional[str] = None,
        approval_status: Optional[str] = None,
        question_order: Optional[List[str]] = None,
    ) -> Optional[dict[str, Any]]:
        item = self.get(assessment_id)
        if item is None:
            return None
        if title is not None and title.strip():
            item.title = title.strip()
        if approval_status is not None:
            if approval_status not in {"draft", "pending", "approved", "rejected"}:
                raise ValueError("Invalid approval_status.")
            item.approval_status = approval_status
        if question_order:
            by_id = {q.id: q for q in item.questions}
            for new_pos, qid in enumerate(question_order):
                if qid in by_id:
                    by_id[qid].position = new_pos
        item.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(item)
        return self.serialize(item)

    @staticmethod
    def serialize(item: AssessmentDB, include_questions: bool = True) -> dict[str, Any]:
        payload = {
            "id": item.id,
            "title": item.title,
            "domain": item.domain,
            "topic": item.topic,
            "learning_objective": item.learning_objective,
            "bloom_level": item.bloom_level,
            "total_questions": item.total_questions,
            "difficulty_distribution": _loads_safe(item.difficulty_distribution_json, {}),
            "difficulty_counts": _loads_safe(item.difficulty_counts_json, {"easy": 0, "medium": 0, "hard": 0}),
            "question_types": _loads_safe(item.question_types_json, []),
            "verification_status": item.verification_status,
            "approval_status": item.approval_status,
            "owner_id": item.owner_id,
            "created_at": item.created_at.isoformat() if item.created_at else None,
            "updated_at": item.updated_at.isoformat() if item.updated_at else None,
        }
        if include_questions:
            payload["questions"] = [
                {
                    "id": q.id,
                    "position": q.position,
                    "source_run_id": q.source_run_id,
                    "source_candidate_id": q.source_candidate_id,
                    "source_variation_id": q.source_variation_id,
                    "question_type": q.question_type,
                    "type": q.question_type,
                    "question": q.question,
                    "answer_key": q.answer_key,
                    "options": _loads_safe(q.options_json),
                    "difficulty": q.difficulty,
                    "domain": q.domain,
                    "learning_objective": q.learning_objective,
                    "explanation": q.explanation,
                    "rubric": _loads_safe(q.rubric_json),
                    "acceptable_answers": _loads_safe(q.acceptable_answers_json),
                    "verification_status": q.verification_status,
                    "approval_status": q.approval_status,
                }
                for q in sorted(item.questions, key=lambda x: x.position)
            ]
        return payload


class RepairRepository:
    def __init__(self, db: Session): self.db = db

    def save(self, payload: dict[str, Any]) -> CandidateRepairDB:
        item = CandidateRepairDB(**payload)
        self.db.add(item); self.db.commit(); self.db.refresh(item)
        return item

    @staticmethod
    def serialize(item: CandidateRepairDB) -> dict[str, Any]:
        return {"id": item.id, "candidate_id": item.candidate_id, "generation_job_id": item.generation_job_id, "original_question": item.original_question, "original_answer": item.original_answer, "failed_validation": item.failed_validation, "failure_explanation": item.failure_explanation, "affected_dimension": item.affected_dimension, "repair_strategy": item.repair_strategy, "repaired_question": item.repaired_question, "repaired_answer": item.repaired_answer, "attempt_number": item.attempt_number, "validation_result": _loads_safe(item.validation_result_json), "created_at": item.created_at.isoformat() if item.created_at else None}

    def list_for_candidate(self, candidate_id: str) -> list[dict[str, Any]]:
        rows = self.db.query(CandidateRepairDB).filter(CandidateRepairDB.candidate_id == candidate_id).order_by(CandidateRepairDB.attempt_number.asc()).all()
        return [self.serialize(row) for row in rows]
