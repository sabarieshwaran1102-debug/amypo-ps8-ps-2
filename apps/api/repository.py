"""
Repository layer — CRUD for generation runs, variations, and review items.
"""

import json
from typing import Any, List, Optional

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
)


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
    ) -> GenerationRunDB:
        integration_records = list(integration_records or [])
        if integration_records:
            run_ids = {item.generation_run_id for item in integration_records}
            if len(run_ids) != 1:
                raise ValueError("All integration records must belong to one generation run.")

        run = GenerationRunDB(
            id=integration_records[0].generation_run_id if integration_records else None,
            seed_question=request.seed_question,
            domain=request.domain,
            requested_count=metrics.requested_count,
            accepted_count=metrics.accepted_count,
            duplicate_count=metrics.duplicate_count,
            duplicate_rate=metrics.duplicate_rate,
            generation_time_seconds=metrics.generation_time_seconds,
        )
        self.db.add(run)
        self.db.flush()

        remaining_records = list(integration_records)
        for v in response.variations:
            candidate_id = None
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
                domain=request.domain,
                question_type=question_type,
            )
            self.db.add(var)

        for rev in reviews:
            vr = rev.variation
            rev_db = ReviewItemDB(
                question_text=vr.question,
                answer_key=vr.answer_key,
                difficulty=vr.difficulty,
                domain=vr.domain or request.domain,
                question_type=question_type,
                # Validation scores from ValidationResult if present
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
            integration_repository.save_record(record, commit=False)

        self.db.commit()
        self.db.refresh(run)
        return run

    def get_run(self, run_id: str) -> Optional[GenerationRunDB]:
        return self.db.query(GenerationRunDB).filter(GenerationRunDB.id == run_id).first()

    def list_variations_for_run(self, run_id: str) -> List[QuestionVariationDB]:
        return (
            self.db.query(QuestionVariationDB)
            .filter(QuestionVariationDB.run_id == run_id)
            .all()
        )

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

    def _save_verification(
        self,
        item: GenerationIntegrationDB,
        result: GenerationCandidateVerificationResult | dict[str, Any],
        evaluation_metrics: Optional[dict[str, Any]],
    ) -> None:
        payload = result.model_dump() if isinstance(result, GenerationCandidateVerificationResult) else dict(result)
        item.verification_status = str(payload.get("status") or "verification_failed")
        item.verification_error = payload.get("error")
        report = payload.get("verification")
        if not isinstance(report, dict):
            return

        if item.verification_run_id is None:
            verification_run = VerificationRepository(self.db).save_report(
                report,
                metrics=evaluation_metrics,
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

    def save_verification(
        self,
        record: GenerationIntegrationRecord,
        result: GenerationCandidateVerificationResult | dict[str, Any],
        *,
        evaluation_metrics: Optional[dict[str, Any]] = None,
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
        self._save_verification(item, result, evaluation_metrics)
        self.db.commit()
        self.db.refresh(item)
        return self.serialize(item)

    def serialize(self, item: GenerationIntegrationDB) -> dict[str, Any]:
        def loads(value: Optional[str], default: Any = None) -> Any:
            if not value:
                return default
            try:
                return json.loads(value)
            except (TypeError, ValueError):
                return default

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
            "semantic_nli": loads(item.semantic_nli_json),
            "evaluation_metrics": loads(item.evaluation_metrics_json),
            "retrieved_evidence": [loads(row.record_json, {}) for row in item.evidence],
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
        commit: bool = True,
    ) -> VerificationRunDB:
        reliability = report.get("reliability") or {}
        run = VerificationRunDB(
            question=report["question"], answer=report["answer"], domain=report.get("domain"),
            reliability_score=float(reliability.get("score", 0.0)),
            reliability_status=str(reliability.get("status", "requires_human_review")),
            metrics_json=json.dumps(metrics, ensure_ascii=False) if metrics is not None else None,
            limitations_json=json.dumps(report.get("limitations", []), ensure_ascii=False),
        )
        self.db.add(run)
        self.db.flush()
        for item in report.get("claims", []):
            claim = VerificationClaimDB(
                run_id=run.id, claim=item["claim"], status=item["status"],
                score=float(item.get("score", 0.0)), reason=item.get("reason", ""),
                evidence_json=json.dumps(item.get("evidence"), ensure_ascii=False),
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
            claims.append({"id": item.id, "claim": item.claim, "status": item.status, "score": item.score, "reason": item.reason, "evidence": json.loads(item.evidence_json) if item.evidence_json else None, "review": {"status": item.review_status, "decision": item.reviewer_decision, "notes": item.reviewer_notes, "reviewed_at": item.reviewed_at.isoformat() if item.reviewed_at else None}})
        return {
            "id": run.id, "question": run.question, "answer": run.answer, "domain": run.domain,
            "evidence_count": sum(1 for item in claims if item["evidence"] is not None),
            "claims": claims, "reliability": {"score": run.reliability_score, "status": run.reliability_status},
            "metrics": json.loads(run.metrics_json) if run.metrics_json else None,
            "limitations": json.loads(run.limitations_json) if run.limitations_json else [],
            "created_at": run.created_at.isoformat() if run.created_at else None,
        }

    def get_report(self, verification_id: str) -> Optional[dict[str, Any]]:
        run = self.db.query(VerificationRunDB).filter(VerificationRunDB.id == verification_id).first()
        return self._serialize(run) if run else None

    def list_reports(self, offset: int = 0, limit: int = 20) -> tuple[list[dict[str, Any]], int]:
        query = self.db.query(VerificationRunDB).order_by(VerificationRunDB.created_at.desc())
        total = query.count()
        return [self._serialize(item) for item in query.offset(offset).limit(limit).all()], total

    def get_claim(self, claim_id: str) -> Optional[VerificationClaimDB]:
        return self.db.query(VerificationClaimDB).filter(VerificationClaimDB.id == claim_id).first()

    def list_pending_reviews(self, limit: int = 100) -> list[dict[str, Any]]:
        claims = self.db.query(VerificationClaimDB).filter(VerificationClaimDB.review_status == "pending").limit(limit).all()
        return [{"id": item.id, "run_id": item.run_id, "claim": item.claim, "status": item.status, "score": item.score, "reason": item.reason} for item in claims]

    def review_claim(self, claim_id: str, decision: str, notes: Optional[str] = None) -> Optional[dict[str, Any]]:
        if decision not in {"approved", "rejected", "corrected"}:
            raise ValueError("decision must be approved, rejected, or corrected")
        claim = self.get_claim(claim_id)
        if claim is None:
            return None
        from datetime import datetime, timezone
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


class RepairRepository:
    def __init__(self, db: Session): self.db = db

    def save(self, payload: dict[str, Any]) -> CandidateRepairDB:
        item = CandidateRepairDB(**payload)
        self.db.add(item); self.db.commit(); self.db.refresh(item)
        return item

    @staticmethod
    def serialize(item: CandidateRepairDB) -> dict[str, Any]:
        return {"id": item.id, "candidate_id": item.candidate_id, "generation_job_id": item.generation_job_id, "original_question": item.original_question, "original_answer": item.original_answer, "failed_validation": item.failed_validation, "failure_explanation": item.failure_explanation, "affected_dimension": item.affected_dimension, "repair_strategy": item.repair_strategy, "repaired_question": item.repaired_question, "repaired_answer": item.repaired_answer, "attempt_number": item.attempt_number, "validation_result": json.loads(item.validation_result_json) if item.validation_result_json else None, "created_at": item.created_at.isoformat() if item.created_at else None}

    def list_for_candidate(self, candidate_id: str) -> list[dict[str, Any]]:
        rows = self.db.query(CandidateRepairDB).filter(CandidateRepairDB.candidate_id == candidate_id).order_by(CandidateRepairDB.attempt_number.asc()).all()
        return [self.serialize(row) for row in rows]
