"""Isolated persistence tests for the PS8-to-PS2 integration record."""

from copy import deepcopy

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from apps.api.models import (
    GenerationIntegrationDB,
    GenerationRunDB,
    QuestionVariationDB,
    VerificationRunDB,
)
from apps.api.repository import (
    GenerationIntegrationRepository,
    GenerationRepository,
    VerificationRepository,
)
from apps.orchestrator.candidate_verification import CandidateVerificationService
from apps.verification.nli_provider import NLIResult
from apps.verification.service import VerificationService
from packages.schemas.models import (
    GenerationIntegrationRecord,
    GenerationMetrics,
    GenerationRequest,
    GenerationResponse,
    VariationOutput,
)
from apps.api.database import Base


@pytest.fixture()
def db_session(tmp_path):
    database_path = tmp_path / "generation-persistence.db"
    engine = create_engine(f"sqlite:///{database_path}")
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine)
    session = session_factory()
    try:
        yield session, session_factory, engine
    finally:
        session.close()
        engine.dispose()


def _evidence(chunk_id: str, text: str, *, source: str = "lesson.md", page=2, section="Core"):
    return {
        "id": chunk_id,
        "score": 0.91,
        "metadata": {
            "chunk_id": chunk_id,
            "document_id": "doc-1",
            "source": source,
            "title": "Lesson",
            "domain": "Physics",
            "page": page,
            "section": section,
            "heading_hierarchy": ["Unit 1", section],
            "text": text,
        },
    }


def _record(run_id: str, candidate_id: str, evidence=None):
    return GenerationIntegrationRecord(
        generation_run_id=run_id,
        candidate_id=candidate_id,
        question="What is velocity?",
        answer_key="Velocity is displacement divided by time.",
        domain="Physics",
        learning_objective="Apply the velocity formula.",
        retrieval_query="Physics velocity formula",
        retrieved_evidence=deepcopy(evidence or []),
        provenance_status="evidence_available" if evidence else "empty_or_unavailable",
    )


def test_saves_and_retrieves_one_record_with_lossless_evidence(db_session):
    session, _, _ = db_session
    record = _record(
        "run-1",
        "candidate-1",
        [_evidence("chunk-1", "Velocity equals displacement over time.")],
    )

    saved = GenerationIntegrationRepository(session).save_record(record)
    session.close()
    reopened = db_session[1]()
    try:
        result = GenerationIntegrationRepository(reopened).get("run-1", "candidate-1")
        assert saved.id == result["id"]
        assert result["retrieved_evidence"] == record.retrieved_evidence
        assert result["retrieved_evidence"][0]["metadata"]["document_id"] == "doc-1"
        assert result["retrieved_evidence"][0]["metadata"]["page"] == 2
        assert result["retrieved_evidence"][0]["metadata"]["section"] == "Core"
    finally:
        reopened.close()


def test_multiple_candidates_and_passages_are_isolated_by_run_and_position(db_session):
    session, _, _ = db_session
    repository = GenerationIntegrationRepository(session)
    first = _record("run-1", "candidate-1", [_evidence("chunk-1", "First."), _evidence("chunk-2", "Second.")])
    second = _record("run-1", "candidate-2", [_evidence("chunk-3", "Third.", source="other.md")])
    other_run = _record("run-2", "candidate-1", [_evidence("chunk-4", "Other run.")])

    repository.save_record(first)
    repository.save_record(second)
    repository.save_record(other_run)

    run_one = repository.list_for_run("run-1")
    by_candidate = {item["candidate_id"]: item for item in run_one}
    assert set(by_candidate) == {"candidate-1", "candidate-2"}
    assert [item["id"] for item in by_candidate["candidate-1"]["retrieved_evidence"]] == ["chunk-1", "chunk-2"]
    assert repository.get("run-2", "candidate-1")["retrieved_evidence"][0]["id"] == "chunk-4"


def test_duplicate_save_is_idempotent_and_conflicting_content_is_rejected(db_session):
    session, _, _ = db_session
    repository = GenerationIntegrationRepository(session)
    record = _record("run-1", "candidate-1", [_evidence("chunk-1", "Original.")])
    first = repository.save_record(record)
    second = repository.save_record(record)
    assert first.id == second.id
    assert session.query(GenerationIntegrationDB).count() == 1
    assert session.query(GenerationIntegrationDB.evidence.property.mapper.class_).count() == 1

    conflicting = _record("run-1", "candidate-1", [_evidence("chunk-1", "Changed.")])
    with pytest.raises(ValueError, match="different candidate or evidence"):
        repository.save_record(conflicting)


def test_verification_links_to_the_correct_candidate_and_preserves_old_verification_rows(db_session):
    session, _, _ = db_session
    old_report = {
        "question": "Old question",
        "answer": "Old answer",
        "domain": "Physics",
        "claims": [],
        "reliability": {"score": 0.0, "status": "requires_human_review"},
        "limitations": [],
    }
    old = VerificationRepository(session).save_report(old_report)

    record = _record("run-1", "candidate-1", [_evidence("chunk-1", "Velocity equals displacement over time.")])
    repository = GenerationIntegrationRepository(session)
    result = CandidateVerificationService(
        verification_service=VerificationService(),
        persistence_repository=repository,
    ).verify_candidate(record)

    assert result.status == "completed"
    stored = repository.get("run-1", "candidate-1")
    assert stored["verification_status"] == "completed"
    assert stored["verification_run_id"] != old.id
    assert stored["verification"]["question"] == record.question
    assert repository.get("run-1", "candidate-2") is None
    assert VerificationRepository(session).get_report(old.id)["question"] == "Old question"


def test_missing_evidence_and_failed_verification_are_persisted_explicitly(db_session):
    session, _, _ = db_session
    repository = GenerationIntegrationRepository(session)
    missing = _record("run-1", "candidate-empty")
    missing_result = CandidateVerificationService(
        verification_service=VerificationService(),
        persistence_repository=repository,
    ).verify_candidate(missing)
    assert missing_result.status == "missing_evidence"
    assert repository.get("run-1", "candidate-empty")["verification_status"] == "missing_evidence"
    assert repository.get("run-1", "candidate-empty")["verification_run_id"] is not None

    class FailingVerificationService:
        def verify(self, **kwargs):
            raise RuntimeError("backend unavailable")

    failed = _record("run-1", "candidate-failed", [_evidence("chunk-f", "Evidence.")])
    failed_result = CandidateVerificationService(
        verification_service=FailingVerificationService(),
        persistence_repository=repository,
    ).verify_candidate(failed)
    assert failed_result.status == "verification_failed"
    stored = repository.get("run-1", "candidate-failed")
    assert stored["verification_status"] == "verification_failed"
    assert "backend unavailable" in stored["verification_error"]
    assert stored["verification_run_id"] is None


def test_optional_semantic_nli_is_persisted_with_availability_status(db_session):
    session, _, _ = db_session
    repository = GenerationIntegrationRepository(session)
    record = _record("run-nli", "candidate-nli", [_evidence("chunk-nli", "Velocity equals displacement over time.")])

    class EntailmentProvider:
        name = "test-nli"

        def predict(self, premise, hypothesis):
            return NLIResult(
                label="entailment",
                score=0.99,
                provider=self.name,
                available=True,
            )

    result = CandidateVerificationService(
        verification_service=VerificationService(),
        persistence_repository=repository,
    ).verify_candidate(
        record,
        semantic_consistency=True,
        nli_provider=EntailmentProvider(),
        evaluation_metrics={"faithfulness": 0.8, "answer_relevance": 0.7},
    )

    assert result.status == "completed"
    stored = repository.get("run-nli", "candidate-nli")
    assert stored["semantic_nli_status"] == "available"
    assert stored["semantic_nli"]["enabled"] is True
    assert stored["evaluation_metrics"] == {"faithfulness": 0.8, "answer_relevance": 0.7}


def test_generation_repository_persists_run_and_candidate_links_without_changing_response(db_session):
    session, _, _ = db_session
    records = [
        _record("run-generation", "candidate-1", [_evidence("chunk-1", "First.")]),
        _record("run-generation", "candidate-2", [_evidence("chunk-2", "Second.")]),
    ]
    response = GenerationResponse(
        variations=[
            VariationOutput(question=item.question, answer_key=item.answer_key, difficulty=0.5)
            for item in records
        ],
        duplicate_rate=0.0,
    )
    metrics = GenerationMetrics(
        requested_count=2,
        generated_count=2,
        accepted_count=2,
        rejected_count=0,
        duplicate_count=0,
        duplicate_rate=0.0,
        low_confidence_count=0,
        objective_failure_count=0,
        answer_failure_count=0,
        generation_time_seconds=0.1,
    )
    run = GenerationRepository(session).save_run(
        request=GenerationRequest(seed_question="Velocity", domain="Physics", count=2),
        response=response,
        metrics=metrics,
        reviews=[],
        integration_records=records,
    )
    assert run.id == "run-generation"
    assert session.query(QuestionVariationDB).filter_by(run_id=run.id).count() == 2
    persisted = GenerationIntegrationRepository(session).list_for_run(run.id)
    assert {item["candidate_id"] for item in persisted} == {"candidate-1", "candidate-2"}
    assert {
        item["candidate_id"]: item["retrieved_evidence"][0]["id"]
        for item in persisted
    } == {"candidate-1": "chunk-1", "candidate-2": "chunk-2"}


def test_existing_generation_rows_remain_readable_with_nullable_candidate_link(db_session):
    session, _, _ = db_session
    legacy_run = GenerationRunDB(
        id="legacy-run",
        seed_question="Legacy seed",
        domain="Physics",
        requested_count=1,
        accepted_count=1,
        duplicate_count=0,
        duplicate_rate=0.0,
        generation_time_seconds=0.2,
    )
    session.add(legacy_run)
    session.add(
        QuestionVariationDB(
            run_id="legacy-run",
            question="Legacy question",
            answer_key="Legacy answer",
            difficulty=0.5,
        )
    )
    session.commit()

    loaded = GenerationRepository(session).get_run("legacy-run")
    variations = GenerationRepository(session).list_variations_for_run("legacy-run")
    assert loaded.seed_question == "Legacy seed"
    assert variations[0].question == "Legacy question"
    assert variations[0].candidate_id is None

