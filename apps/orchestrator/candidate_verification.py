"""Internal one-candidate PS8 to PS2 verification adapter."""

from copy import deepcopy
from typing import Any, Optional

from apps.verification.service import VerificationService
from packages.schemas.models import (
    GenerationCandidateVerificationResult,
    GenerationIntegrationRecord,
)


class CandidateVerificationService:
    """Verify one integration record without performing a new retrieval."""

    def __init__(
        self,
        verification_service: Optional[VerificationService] = None,
        persistence_repository: Optional[Any] = None,
    ):
        self.verification_service = verification_service or VerificationService()
        self.persistence_repository = persistence_repository

    def verify_candidate(
        self,
        record: GenerationIntegrationRecord,
        *,
        semantic_consistency: bool = False,
        nli_provider: Optional[Any] = None,
        allow_deterministic_nli_fallback: bool = True,
        evaluation_metrics: Optional[dict[str, Any]] = None,
    ) -> GenerationCandidateVerificationResult:
        """Verify exactly the question, answer key and evidence in ``record``.

        Evidence is copied from the record and passed explicitly, including
        when it is empty. Therefore a configured retriever on the underlying
        VerificationService cannot silently replace the candidate's evidence.
        """

        evidence = deepcopy(record.retrieved_evidence)
        try:
            report = self.verification_service.verify(
                question=record.question,
                answer=record.answer_key,
                domain=record.domain,
                evidence=evidence,
                semantic_consistency=semantic_consistency,
                nli_provider=nli_provider,
                allow_deterministic_nli_fallback=allow_deterministic_nli_fallback,
            )
        except Exception as exc:
            result = GenerationCandidateVerificationResult(
                generation_run_id=record.generation_run_id,
                candidate_id=record.candidate_id,
                status="verification_failed",
                evidence_count=len(evidence),
                error=f"{type(exc).__name__}: {exc}",
                limitations=[
                    "The candidate verification service failed; no verification result was invented.",
                ],
            )
            return self._persist_result(record, result, evaluation_metrics)

        status = "completed" if evidence else "missing_evidence"
        limitations = [
            "The generated answer key was verified as the candidate answer; it was not used as a reference answer.",
            "Deterministic PS2 claim status remains authoritative over optional semantic consistency.",
        ]
        if not evidence:
            limitations.append("No evidence was supplied by the candidate integration record.")

        result = GenerationCandidateVerificationResult(
            generation_run_id=record.generation_run_id,
            candidate_id=record.candidate_id,
            status=status,
            verification=report,
            evidence_count=len(evidence),
            limitations=limitations,
        )
        return self._persist_result(record, result, evaluation_metrics)

    def _persist_result(
        self,
        record: GenerationIntegrationRecord,
        result: GenerationCandidateVerificationResult,
        evaluation_metrics: Optional[dict[str, Any]],
    ) -> GenerationCandidateVerificationResult:
        """Persist only when an explicit repository was supplied by the caller."""

        if self.persistence_repository is None:
            return result
        try:
            self.persistence_repository.save_verification(
                record,
                result,
                evaluation_metrics=evaluation_metrics,
            )
        except Exception as exc:
            return result.model_copy(
                update={
                    "status": "persistence_failed",
                    "error": f"{type(exc).__name__}: {exc}",
                    "limitations": [
                        *result.limitations,
                        "Verification completed or failed, but its durable integration record could not be saved.",
                    ],
                }
            )
        return result


__all__ = ["CandidateVerificationService"]
