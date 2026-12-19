"""Tests for the internal one-candidate PS8 to PS2 verification adapter."""

from copy import deepcopy

from apps.orchestrator.candidate_verification import CandidateVerificationService
from apps.verification.nli_provider import NLIResult
from apps.verification.service import VerificationService
from packages.schemas.models import GenerationIntegrationRecord


def _evidence(chunk_id: str, text: str, **metadata):
    return {
        "id": chunk_id,
        "similarity": metadata.pop("similarity", 0.9),
        "metadata": {"text": text, **metadata},
    }


def _record(
    run_id: str,
    candidate_id: str,
    answer: str,
    evidence=None,
):
    return GenerationIntegrationRecord(
        generation_run_id=run_id,
        candidate_id=candidate_id,
        question="What is the current?",
        answer_key=answer,
        domain="Electrical Engineering",
        learning_objective="Apply Ohm's law.",
        retrieval_query="Electrical Engineering current resistance",
        retrieved_evidence=deepcopy(evidence or []),
        provenance_status="evidence_available" if evidence else "empty_or_unavailable",
    )


def test_valid_candidate_uses_exact_evidence_and_preserves_source_metadata():
    record = _record(
        "run-1",
        "candidate-1",
        "The current is 2 A.",
        [_evidence("chunk-1", "The current is 2 A.", source="circuits.md", section="Ohm's law")],
    )

    result = CandidateVerificationService().verify_candidate(record)

    assert result.status == "completed"
    assert result.generation_run_id == "run-1"
    assert result.candidate_id == "candidate-1"
    assert result.evidence_count == 1
    assert result.verification["claims"][0]["status"] == "supported"
    assert result.verification["claims"][0]["evidence"]["source"] == "circuits.md"
    assert result.verification["claims"][0]["evidence"]["section"] == "Ohm's law"


def test_empty_evidence_is_explicit_and_not_treated_as_support():
    result = CandidateVerificationService().verify_candidate(
        _record("run-empty", "candidate-empty", "The current is 2 A.")
    )

    assert result.status == "missing_evidence"
    assert result.evidence_count == 0
    assert result.verification["evidence_count"] == 0
    assert result.verification["claims"][0]["status"] == "unsupported"


def test_missing_source_metadata_is_preserved_without_inventing_a_source():
    result = CandidateVerificationService().verify_candidate(
        _record(
            "run-minimal",
            "candidate-minimal",
            "The current is 2 A.",
            [_evidence("minimal", "The current is 2 A.", domain="Electrical Engineering")],
        )
    )

    claim = result.verification["claims"][0]
    assert result.status == "completed"
    assert claim["evidence"]["source"] is None
    assert claim["source_status"]["status"] == "missing_source"


def test_candidates_and_runs_do_not_share_evidence():
    first = _record(
        "run-1",
        "candidate-1",
        "The current is 2 A.",
        [_evidence("chunk-1", "The current is 2 A.", source="one.md")],
    )
    second = _record(
        "run-2",
        "candidate-2",
        "The current is 5 A.",
        [_evidence("chunk-2", "The current is 5 A.", source="two.md")],
    )
    service = CandidateVerificationService()

    first_result = service.verify_candidate(first)
    second_result = service.verify_candidate(second)

    assert first_result.generation_run_id != second_result.generation_run_id
    assert first_result.verification["claims"][0]["evidence"]["source"] == "one.md"
    assert second_result.verification["claims"][0]["evidence"]["source"] == "two.md"


class EntailmentProvider:
    name = "test-entailment"

    def predict(self, premise, hypothesis):
        return NLIResult(
            label="entailment",
            score=0.99,
            provider=self.name,
            available=True,
        )


def test_deterministic_status_remains_authoritative_with_optional_nli():
    record = _record(
        "run-contradiction",
        "candidate-contradiction",
        "The current is 2 A.",
        [_evidence("chunk-3", "The current is 3 A.", source="circuits.md")],
    )

    result = CandidateVerificationService().verify_candidate(
        record,
        semantic_consistency=True,
        nli_provider=EntailmentProvider(),
        allow_deterministic_nli_fallback=False,
    )

    claim = result.verification["claims"][0]
    assert claim["status"] == "contradicted"
    assert "semantic_consistency" in claim
    assert result.verification["semantic_consistency"]["enabled"] is True


def test_optional_nli_can_be_disabled():
    record = _record(
        "run-no-nli",
        "candidate-no-nli",
        "The current is 2 A.",
        [_evidence("chunk-4", "The current is 2 A.", source="circuits.md")],
    )

    result = CandidateVerificationService().verify_candidate(record, semantic_consistency=False)

    assert "semantic_consistency" not in result.verification
    assert "semantic_consistency" not in result.verification["claims"][0]


class FailingVerificationService:
    def verify(self, **kwargs):
        raise RuntimeError("verification backend failed")


def test_verification_failure_is_reported_explicitly():
    record = _record(
        "run-failure",
        "candidate-failure",
        "The current is 2 A.",
        [_evidence("chunk-5", "The current is 2 A.")],
    )

    result = CandidateVerificationService(FailingVerificationService()).verify_candidate(record)

    assert result.status == "verification_failed"
    assert result.verification is None
    assert "verification backend failed" in result.error


def test_verifier_does_not_receive_a_reference_answer_or_different_evidence():
    class RecordingVerificationService:
        def __init__(self):
            self.kwargs = None

        def verify(self, **kwargs):
            self.kwargs = kwargs
            return {"claims": [], "evidence_count": len(kwargs["evidence"])}

    verifier = RecordingVerificationService()
    evidence = [_evidence("exact", "The current is 2 A.", source="exact.md")]
    record = _record("run-recording", "candidate-recording", "The current is 2 A.", evidence)

    result = CandidateVerificationService(verifier).verify_candidate(record)

    assert result.status == "completed"
    assert verifier.kwargs["question"] == record.question
    assert verifier.kwargs["answer"] == record.answer_key
    assert verifier.kwargs["domain"] == record.domain
    assert verifier.kwargs["evidence"] == evidence
    assert "reference_answer" not in verifier.kwargs

