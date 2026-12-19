"""End-to-end PS8 -> RAG -> PS2 provenance and persistence checks."""

from copy import deepcopy
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from apps.api.database import Base
from apps.api.dependencies import get_orchestrator, get_repository
from apps.api.main import app
from apps.api.repository import GenerationIntegrationRepository, GenerationRepository
from apps.evaluator.duplicate import DefaultDuplicateDetector
from apps.generator.answer import DefaultAnswerKeyGenerator
from apps.generator.blueprint import DefaultBlueprintGenerator
from apps.generator.objective import DefaultLearningObjectiveAnalyzer
from apps.generator.parser import DefaultQuestionParser
from apps.generator.planner import DefaultVariationPlanner
from apps.generator.seed_analyzer import DefaultSeedAnalyzer
from apps.generator.solver import DefaultAnswerSolver
from apps.orchestrator.agent import MasterAgent
from apps.orchestrator.candidate_verification import CandidateVerificationService
from apps.verification.nli_provider import NLIResult, UnavailableNLIProvider
from apps.verification.service import VerificationService
from packages.common.providers.mock_provider import (
    MockEmbeddingProvider,
    MockLLMProvider,
    MockVectorStore,
)
from packages.common.rag import DefaultKnowledgeContextProvider, InMemoryKnowledgeRetriever
from packages.schemas.models import (
    DifficultyScore,
    GenerationIntegrationRecord,
    QuestionVariation,
    ValidationResult,
)


DOMAIN_CASES = {
    "Mathematics": {
        "seed": "Explain a property of a Euclidean triangle.",
        "chunk_id": "math-triangle",
        "question": "What is the sum of the interior angles of a Euclidean triangle?",
        "answer": "The interior angles of a Euclidean triangle sum to 180 degrees.",
        "evidence": "The interior angles of a Euclidean triangle sum to 180 degrees.",
        "source": "geometry.md",
    },
    "Physics": {
        "seed": "Explain the definition of velocity.",
        "chunk_id": "physics-velocity",
        "question": "How is average velocity defined?",
        "answer": "Average velocity is displacement divided by elapsed time.",
        "evidence": "Average velocity is displacement divided by elapsed time.",
        "source": "kinematics.md",
    },
    "Electrical Engineering": {
        "seed": "Explain the relationship in Ohm's law.",
        "chunk_id": "ee-ohms-law",
        "question": "What relationship does Ohm's law state?",
        "answer": "Ohm's law states that voltage equals current multiplied by resistance.",
        "evidence": "Ohm's law states that voltage equals current multiplied by resistance.",
        "source": "circuits.md",
    },
    "Chemistry": {
        "seed": "Describe the composition of a water molecule.",
        "chunk_id": "chem-water",
        "question": "Which atoms make up a water molecule?",
        "answer": "A water molecule contains two hydrogen atoms and one oxygen atom.",
        "evidence": "A water molecule contains two hydrogen atoms and one oxygen atom.",
        "source": "molecular-structure.md",
    },
    "Computer Science": {
        "seed": "Explain binary search complexity.",
        "chunk_id": "cs-binary-search",
        "question": "What is the time complexity of binary search on a sorted array?",
        "answer": "Binary search on a sorted array has O(log n) time complexity.",
        "evidence": "Binary search on a sorted array has O(log n) time complexity.",
        "source": "search-algorithms.md",
    },
}


class ControlledCandidateGenerator:
    """Mock PS8 generator that binds each candidate to one retrieved chunk."""

    def __init__(self, scenarios_by_domain=None):
        self.scenarios_by_domain = scenarios_by_domain or {
            domain: [case] for domain, case in DOMAIN_CASES.items()
        }

    def generate_variations(
        self,
        *,
        seed,
        parsed,
        objective,
        count,
        target_domain,
        start_index,
        blueprints,
        rag_context,
    ):
        scenarios = self.scenarios_by_domain[target_domain]
        candidates = []
        for offset in range(count):
            scenario = scenarios[(start_index + offset) % len(scenarios)]
            evidence = [
                deepcopy(record)
                for record in rag_context.retrieved_evidence
                if (record.get("metadata") or {}).get("chunk_id") == scenario.get("chunk_id")
            ]
            candidates.append(
                QuestionVariation(
                    id=str(uuid4()),
                    question=scenario["question"],
                    answer_key=scenario["answer"],
                    difficulty=0.5,
                    domain=target_domain,
                    learning_objective=f"Verify the core {target_domain} concept.",
                    retrieved_evidence=evidence,
                )
            )
        return candidates


class PassingQualityGate:
    def evaluate_candidate(self, candidate, seed, existing_variations, seed_bloom_level="Apply"):
        return ValidationResult(
            is_valid=True,
            difficulty_score=DifficultyScore(score=0.5),
            is_difficulty_equivalent=True,
            answer_valid=True,
            objective_valid=True,
        )


class RecordingNLIProvider:
    name = "e2e-mock-nli"

    def __init__(self, label="entailment", fail=False):
        self.label = label
        self.fail = fail
        self.calls = []

    def predict(self, premise, hypothesis):
        self.calls.append((premise, hypothesis))
        if self.fail:
            raise RuntimeError("mock NLI inference failed")
        return NLIResult(
            label=self.label,
            score=0.91,
            provider=self.name,
            available=True,
        )


def _build_agent(tmp_path, documents, *, retriever=None, scenarios_by_domain=None):
    llm = MockLLMProvider()
    embedder = MockEmbeddingProvider()
    knowledge_vector_store = MockVectorStore()
    if retriever is None:
        retriever = InMemoryKnowledgeRetriever(embedder, knowledge_vector_store)
        for domain, docs in documents.items():
            for case in docs:
                metadata = {
                    "chunk_id": case["chunk_id"],
                    "document_id": f"doc-{case['chunk_id']}",
                    "source": case["source"],
                    "title": f"{case['chunk_id']} source document",
                    "domain": domain,
                    "page": 3,
                    "section": "Core concept",
                    "heading_hierarchy": ["Chapter 1", "Core concept"],
                }
                if case.get("metadata_overrides"):
                    metadata.update(case["metadata_overrides"])
                if case.get("remove_source_metadata"):
                    metadata.pop("source", None)
                retriever.ingest_document(case["chunk_id"], case["evidence"], metadata)

    parser = DefaultQuestionParser(llm)
    objective_analyzer = DefaultLearningObjectiveAnalyzer(llm)
    seed_analyzer = DefaultSeedAnalyzer(parser, objective_analyzer, llm)
    solver = DefaultAnswerSolver()
    answer_generator = DefaultAnswerKeyGenerator(llm, solver)
    duplicate_vector_store = MockVectorStore()
    duplicate_detector = DefaultDuplicateDetector(embedder, duplicate_vector_store)
    quality_gate = PassingQualityGate()
    agent = MasterAgent(
        seed_analyzer=seed_analyzer,
        knowledge_provider=DefaultKnowledgeContextProvider(retriever),
        planner=DefaultVariationPlanner(),
        generator=ControlledCandidateGenerator(scenarios_by_domain),
        answer_solver=solver,
        answer_generator=answer_generator,
        quality_gate=quality_gate,
        duplicate_detector=duplicate_detector,
        embedding_provider=embedder,
        vector_store=MockVectorStore(),
        dataset_path=str(tmp_path / "fine-tuning.jsonl"),
        max_regeneration_attempts=1,
    )
    return agent


@pytest.fixture
def e2e_factory(tmp_path):
    resources = []

    def create(documents, *, retriever=None, scenarios_by_domain=None):
        engine = create_engine(f"sqlite:///{tmp_path / f'e2e-{len(resources)}.db'}")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()
        repo = GenerationRepository(session)
        agent = _build_agent(
            tmp_path,
            documents,
            retriever=retriever,
            scenarios_by_domain=scenarios_by_domain,
        )
        app.dependency_overrides[get_orchestrator] = lambda: agent
        app.dependency_overrides[get_repository] = lambda: repo
        client = TestClient(app)
        resources.append((client, session, engine))
        return client, session, repo, agent

    yield create

    app.dependency_overrides.pop(get_orchestrator, None)
    app.dependency_overrides.pop(get_repository, None)
    for client, session, engine in resources:
        client.close()
        session.close()
        engine.dispose()


def _post_generation(client, domain, seed, count=1):
    response = client.post(
        "/api/v1/generate",
        json={"seed_question": seed, "domain": domain, "count": count},
    )
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"variations", "duplicate_rate", "selection"}
    return response.json()


@pytest.mark.parametrize("domain", list(DOMAIN_CASES))
def test_full_generation_rag_verification_persistence_for_each_domain(e2e_factory, domain):
    case = DOMAIN_CASES[domain] | {"domain": domain}
    client, _, _, agent = e2e_factory({domain: [case]})

    response = _post_generation(client, domain, case["seed"])
    assert len(response["variations"]) == 1
    generation_run_id = agent.last_generation_run_id
    integration_repo = GenerationIntegrationRepository(
        # The route's repository uses the same injected isolated session.
        client.app.dependency_overrides[get_repository]().db
    )
    persisted = integration_repo.list_for_run(generation_run_id)
    assert len(persisted) == 1
    stored = persisted[0]
    assert stored["candidate_id"] == agent.last_integration_records[0].candidate_id
    assert stored["retrieved_evidence"][0]["metadata"]["source"] == case["source"]
    assert stored["retrieved_evidence"][0]["metadata"]["document_id"] == f"doc-{case['chunk_id']}"
    assert stored["retrieved_evidence"][0]["metadata"]["page"] == 3
    assert stored["retrieved_evidence"][0]["metadata"]["section"] == "Core concept"

    reloaded_record = GenerationIntegrationRecord.model_validate(stored)
    nli = RecordingNLIProvider()
    verification = CandidateVerificationService(
        verification_service=VerificationService(),
        persistence_repository=integration_repo,
    ).verify_candidate(
        reloaded_record,
        semantic_consistency=True,
        nli_provider=nli,
        allow_deterministic_nli_fallback=False,
    )
    assert verification.status == "completed"
    assert verification.generation_run_id == generation_run_id
    assert verification.candidate_id == stored["candidate_id"]
    assert verification.verification["claims"][0]["status"] == "supported"
    assert verification.verification["claims"][0]["semantic_consistency"]["label"] == "entailment"
    assert nli.calls
    after_restart = integration_repo.get(generation_run_id, stored["candidate_id"])
    assert after_restart["verification"]["claims"][0]["status"] == "supported"
    assert after_restart["verification"]["claims"][0]["evidence"]["source"] == case["source"]
    assert after_restart["semantic_nli_status"] == "available"
    assert after_restart["retrieved_evidence"] == stored["retrieved_evidence"]


def test_empty_retrieval_never_implies_correctness_and_is_persisted(e2e_factory):
    case = DOMAIN_CASES["Physics"] | {"domain": "Physics"}
    client, _, _, agent = e2e_factory({"Physics": []})
    _post_generation(client, "Physics", case["seed"])

    stored = GenerationIntegrationRepository(
        client.app.dependency_overrides[get_repository]().db
    ).get(agent.last_generation_run_id, agent.last_integration_records[0].candidate_id)
    assert stored["retrieved_evidence"] == []
    assert stored["provenance_status"] == "empty"
    verification = CandidateVerificationService(
        verification_service=VerificationService(),
        persistence_repository=GenerationIntegrationRepository(
            client.app.dependency_overrides[get_repository]().db
        ),
    ).verify_candidate(GenerationIntegrationRecord.model_validate(stored))
    assert verification.status == "missing_evidence"
    assert verification.verification["claims"][0]["status"] == "unsupported"


def test_retrieval_exception_fails_generation_without_substitute_or_persisted_run(e2e_factory):
    class RaisingRetriever:
        def retrieve(self, **kwargs):
            raise RuntimeError("retrieval backend failed")

    case = DOMAIN_CASES["Physics"] | {"domain": "Physics"}
    client, session, _, _ = e2e_factory(
        {"Physics": []},
        retriever=RaisingRetriever(),
    )
    response = client.post(
        "/api/v1/generate",
        json={"seed_question": case["seed"], "domain": "Physics", "count": 1},
    )
    assert response.status_code == 500
    assert "retrieval backend failed" in response.json()["detail"]
    from apps.api.models import GenerationIntegrationDB, GenerationRunDB

    assert session.query(GenerationRunDB).count() == 0
    assert session.query(GenerationIntegrationDB).count() == 0


def test_missing_source_metadata_survives_and_is_flagged_without_invention(e2e_factory):
    case = DOMAIN_CASES["Physics"] | {
        "domain": "Physics",
        "remove_source_metadata": True,
    }
    client, _, _, agent = e2e_factory({"Physics": [case]})
    _post_generation(client, "Physics", case["seed"])
    repo = GenerationIntegrationRepository(client.app.dependency_overrides[get_repository]().db)
    stored = repo.get(agent.last_generation_run_id, agent.last_integration_records[0].candidate_id)
    assert "source" not in stored["retrieved_evidence"][0]["metadata"]
    result = CandidateVerificationService(VerificationService(), repo).verify_candidate(
        GenerationIntegrationRecord.model_validate(stored)
    )
    assert result.verification["claims"][0]["status"] == "supported"
    assert result.verification["claims"][0]["source_status"]["status"] == "missing_source"


@pytest.mark.parametrize(
    ("evidence_text", "answer", "expected_status"),
    [
        (
            "Photosynthesis converts light energy into chemical energy in plants.",
            "A triangle has three sides.",
            "insufficient_evidence",
        ),
        (
            "A triangle has 3 sides.",
            "A triangle has 4 sides.",
            "contradicted",
        ),
    ],
)
def test_unsupported_and_contradictory_evidence_are_deterministic(
    e2e_factory, evidence_text, answer, expected_status
):
    case = DOMAIN_CASES["Mathematics"] | {
        "domain": "Mathematics",
        "evidence": evidence_text,
        "answer": answer,
    }
    client, _, _, agent = e2e_factory(
        {"Mathematics": [case]},
        scenarios_by_domain={"Mathematics": [case]},
    )
    _post_generation(client, "Mathematics", case["seed"])
    repo = GenerationIntegrationRepository(client.app.dependency_overrides[get_repository]().db)
    stored = repo.get(agent.last_generation_run_id, agent.last_integration_records[0].candidate_id)
    result = CandidateVerificationService(VerificationService(), repo).verify_candidate(
        GenerationIntegrationRecord.model_validate(stored)
    )
    assert result.verification["claims"][0]["status"] == expected_status


@pytest.mark.parametrize("provider", [UnavailableNLIProvider("weights absent"), RecordingNLIProvider(fail=True)])
def test_nli_unavailable_and_inference_failure_are_explicit_and_persisted(e2e_factory, provider):
    case = DOMAIN_CASES["Physics"] | {"domain": "Physics"}
    client, _, _, agent = e2e_factory({"Physics": [case]})
    _post_generation(client, "Physics", case["seed"])
    repo = GenerationIntegrationRepository(client.app.dependency_overrides[get_repository]().db)
    stored = repo.get(agent.last_generation_run_id, agent.last_integration_records[0].candidate_id)
    result = CandidateVerificationService(VerificationService(), repo).verify_candidate(
        GenerationIntegrationRecord.model_validate(stored),
        semantic_consistency=True,
        nli_provider=provider,
        allow_deterministic_nli_fallback=False,
    )
    assert result.verification["claims"][0]["status"] == "supported"
    semantic = result.verification["claims"][0]["semantic_consistency"]
    assert semantic["label"] == "unavailable"
    assert repo.get(stored["generation_run_id"], stored["candidate_id"])["semantic_nli_status"] == "unavailable"


def test_verification_and_persistence_failures_are_reported(e2e_factory):
    case = DOMAIN_CASES["Physics"] | {"domain": "Physics"}
    client, _, _, agent = e2e_factory({"Physics": [case]})
    _post_generation(client, "Physics", case["seed"])
    record = GenerationIntegrationRecord.model_validate(agent.last_integration_records[0])

    class FailingVerifier:
        def verify(self, **kwargs):
            raise RuntimeError("verification backend failed")

    repo = GenerationIntegrationRepository(client.app.dependency_overrides[get_repository]().db)
    failed = CandidateVerificationService(FailingVerifier(), repo).verify_candidate(record)
    assert failed.status == "verification_failed"
    assert "verification backend failed" in failed.error

    class FailingPersistence:
        def save_verification(self, *args, **kwargs):
            raise RuntimeError("database unavailable")

    persistence_failed = CandidateVerificationService(
        VerificationService(),
        FailingPersistence(),
    ).verify_candidate(record)
    assert persistence_failed.status == "persistence_failed"
    assert "database unavailable" in persistence_failed.error


def test_multiple_candidates_and_runs_keep_evidence_and_ids_isolated(e2e_factory):
    first = {
        "domain": "Physics",
        "seed": "Explain velocity and acceleration.",
        "chunk_id": "physics-velocity",
        "question": "How is average velocity defined?",
        "answer": "Average velocity is displacement divided by elapsed time.",
        "evidence": "Average velocity is displacement divided by elapsed time.",
        "source": "kinematics.md",
    }
    second = {
        "domain": "Physics",
        "seed": "Explain velocity and acceleration.",
        "chunk_id": "physics-acceleration",
        "question": "How is average acceleration defined?",
        "answer": "Average acceleration is change in velocity divided by elapsed time.",
        "evidence": "Average acceleration is change in velocity divided by elapsed time.",
        "source": "acceleration.md",
    }
    client, _, _, agent = e2e_factory(
        {"Physics": [first, second]},
        scenarios_by_domain={"Physics": [first, second]},
    )

    _post_generation(client, "Physics", first["seed"], count=2)
    first_run = agent.last_generation_run_id
    repo = GenerationIntegrationRepository(client.app.dependency_overrides[get_repository]().db)
    first_run_records = repo.list_for_run(first_run)
    assert len(first_run_records) == 2
    by_candidate = {row["candidate_id"]: row for row in first_run_records}
    first_candidate_records = agent.last_integration_records
    assert len(first_candidate_records) == 2
    for record in first_candidate_records:
        stored = repo.get(record.generation_run_id, record.candidate_id)
        assert stored["retrieved_evidence"][0]["metadata"]["chunk_id"] == record.retrieved_evidence[0]["metadata"]["chunk_id"]
        assert stored["verification_status"] == "not_verified"
    assert len({row["retrieved_evidence"][0]["metadata"]["source"] for row in by_candidate.values()}) == 2

    selected_record = GenerationIntegrationRecord.model_validate(
        repo.get(first_candidate_records[0].generation_run_id, first_candidate_records[0].candidate_id)
    )
    result = CandidateVerificationService(VerificationService(), repo).verify_candidate(selected_record)
    assert result.verification["claims"][0]["status"] == "supported"
    assert repo.get(first_run, first_candidate_records[1].candidate_id)["verification_status"] == "not_verified"

    _post_generation(client, "Physics", first["seed"], count=1)
    second_run = agent.last_generation_run_id
    assert second_run != first_run
    assert len(repo.list_for_run(second_run)) == 1
    assert len(repo.list_for_run(first_run)) == 2


def test_duplicate_persistence_is_idempotent_and_conflicts_are_rejected(e2e_factory):
    case = DOMAIN_CASES["Physics"] | {"domain": "Physics"}
    client, _, _, agent = e2e_factory({"Physics": [case]})
    _post_generation(client, "Physics", case["seed"])
    repo = GenerationIntegrationRepository(client.app.dependency_overrides[get_repository]().db)
    record = agent.last_integration_records[0]
    original = repo.get(record.generation_run_id, record.candidate_id)
    first_id = repo.save_record(record).id
    second_id = repo.save_record(record).id
    assert first_id == second_id

    conflict = record.model_copy(deep=True)
    conflict.retrieved_evidence[0]["metadata"]["text"] = "different passage"
    with pytest.raises(ValueError, match="different candidate or evidence"):
        repo.save_record(conflict)
    assert repo.get(record.generation_run_id, record.candidate_id)["retrieved_evidence"] == original["retrieved_evidence"]

