"""Tests for the internal PS8 generation-to-RAG integration record."""

from copy import deepcopy

from apps.orchestrator.integration import attach_generation_integration_record
from packages.schemas.models import (
    GenerationResponse,
    QuestionVariation,
    RAGKnowledgeContext,
    VariationOutput,
)


def _evidence(chunk_id: str, text: str, **metadata):
    return {
        "id": chunk_id,
        "similarity": metadata.pop("similarity", 0.8),
        "metadata": {"text": text, **metadata},
    }


def _candidate(candidate_id: str, evidence=None):
    return QuestionVariation(
        id=candidate_id,
        question=f"Question for {candidate_id}?",
        answer_key=f"Answer for {candidate_id}.",
        domain="Physics",
        learning_objective="Apply kinematics.",
        retrieved_evidence=deepcopy(evidence or []),
    )


def test_record_has_stable_run_and_candidate_identifiers():
    candidate = _candidate("candidate-1", [_evidence("chunk-1", "Passage one.")])

    record = attach_generation_integration_record(
        candidate,
        generation_run_id="generation-run-1",
        domain="Physics",
        rag_context=RAGKnowledgeContext(
            retrieval_query="Physics kinematics",
            retrieval_status="available",
            retrieved_evidence=deepcopy(candidate.retrieved_evidence),
        ),
    )

    assert record.generation_run_id == "generation-run-1"
    assert record.candidate_id == "candidate-1"
    assert record.question == candidate.question
    assert record.answer_key == candidate.answer_key
    assert record.provenance_status == "evidence_available"
    assert candidate.integration_record == record


def test_multiple_candidates_keep_individual_evidence_records():
    first = _candidate("candidate-1", [_evidence("chunk-1", "First passage.")])
    second = _candidate("candidate-2", [_evidence("chunk-2", "Second passage.")])
    context = RAGKnowledgeContext(retrieval_status="available")

    first_record = attach_generation_integration_record(
        first,
        generation_run_id="generation-run-1",
        domain="Physics",
        rag_context=context,
    )
    second_record = attach_generation_integration_record(
        second,
        generation_run_id="generation-run-1",
        domain="Physics",
        rag_context=context,
    )

    assert first_record.candidate_id != second_record.candidate_id
    assert first_record.retrieved_evidence[0]["id"] == "chunk-1"
    assert second_record.retrieved_evidence[0]["id"] == "chunk-2"
    assert first_record.retrieved_evidence != second_record.retrieved_evidence


def test_separate_runs_do_not_share_record_identity_or_provenance():
    first = _candidate("candidate-run-1", [_evidence("chunk-run-1", "Run one.")])
    second = _candidate("candidate-run-2", [_evidence("chunk-run-2", "Run two.")])

    first_record = attach_generation_integration_record(
        first,
        generation_run_id="generation-run-1",
        domain="Physics",
        rag_context=None,
    )
    second_record = attach_generation_integration_record(
        second,
        generation_run_id="generation-run-2",
        domain="Physics",
        rag_context=None,
    )

    first_record.retrieved_evidence[0]["metadata"]["text"] = "changed"
    assert first_record.generation_run_id != second_record.generation_run_id
    assert first_record.retrieved_evidence[0]["id"] != second_record.retrieved_evidence[0]["id"]
    assert second_record.retrieved_evidence[0]["metadata"]["text"] == "Run two."


def test_empty_evidence_has_explicit_provenance_status():
    candidate = _candidate("candidate-empty")
    record = attach_generation_integration_record(
        candidate,
        generation_run_id="generation-empty",
        domain="Physics",
        rag_context=RAGKnowledgeContext(
            retrieval_query="Physics kinematics",
            retrieval_status="empty_or_unavailable",
        ),
    )

    assert record.retrieved_evidence == []
    assert record.provenance_status == "empty_or_unavailable"


def test_missing_optional_metadata_is_preserved_without_inventing_source():
    evidence = [_evidence("minimal", "Minimal passage.", domain="Physics")]
    record = attach_generation_integration_record(
        _candidate("candidate-minimal", evidence),
        generation_run_id="generation-minimal",
        domain="Physics",
        rag_context=None,
    )

    assert record.retrieved_evidence == evidence
    assert "source" not in record.retrieved_evidence[0]["metadata"]
    assert "document_id" not in record.retrieved_evidence[0]["metadata"]


def test_candidate_evidence_is_authoritative_over_shared_context():
    candidate = _candidate("candidate-authoritative", [_evidence("candidate-chunk", "Candidate evidence.")])
    context = RAGKnowledgeContext(
        retrieval_status="available",
        retrieved_evidence=[_evidence("other-chunk", "Other context evidence.")],
    )

    record = attach_generation_integration_record(
        candidate,
        generation_run_id="generation-authoritative",
        domain="Physics",
        rag_context=context,
    )

    assert record.retrieved_evidence[0]["id"] == "candidate-chunk"


def test_public_generation_response_remains_unchanged():
    response = GenerationResponse(
        variations=[
            VariationOutput(
                question="Question?",
                answer_key="Answer.",
                difficulty=0.5,
            )
        ],
        duplicate_rate=0.0,
        selection={"selected_count": 1},
    )

    assert set(response.model_dump()) == {
        "variations",
        "duplicate_rate",
        "selection",
    }
    assert "integration_record" not in response.model_dump()

