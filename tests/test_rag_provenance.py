"""Focused tests for preserving RAG records through internal PS8 generation."""

from copy import deepcopy

from apps.generator.answer import DefaultAnswerKeyGenerator
from apps.generator.variation import DefaultVariationGenerator
from packages.common.providers.mock_provider import MockLLMProvider, MockVectorStore
from packages.common.rag import (
    DefaultKnowledgeContextProvider,
    InMemoryKnowledgeRetriever,
)
from packages.schemas.models import RAGKnowledgeContext, SeedQuestion, VariationBlueprint


class StubRetriever:
    def __init__(self, records):
        self.records = records
        self.calls = []

    def retrieve(self, query, top_k=3, domain=None):
        self.calls.append((query, top_k, domain))
        return self.records


def _records():
    return [
        {
            "id": "chunk-physics-01",
            "similarity": 0.91,
            "metadata": {
                "document_id": "doc-physics-01",
                "source": "physics/kinematics/02_speed_and_velocity.md",
                "title": "Speed and Velocity",
                "domain": "Physics",
                "page": 2,
                "section": "Average speed",
                "heading_hierarchy": ["Kinematics", "Average speed"],
                "text": "Average speed equals total distance divided by elapsed time.",
            },
        },
        {
            "id": "chunk-physics-02",
            "similarity": 0.82,
            "metadata": {
                "document_id": "doc-physics-01",
                "source": "physics/kinematics/04_equations_of_motion.md",
                "title": "Equations of Motion",
                "domain": "Physics",
                "page": 4,
                "section": "Velocity equation",
                "heading_hierarchy": ["Kinematics", "Equations of Motion"],
                "text": "The relationship v = d / t can calculate average speed.",
            },
        },
    ]


def test_context_preserves_text_metadata_and_individual_chunk_identity():
    records = _records()
    context = DefaultKnowledgeContextProvider(StubRetriever(records)).get_context(
        domain="Physics",
        topic="Kinematics",
    )

    assert [item["id"] for item in context.retrieved_evidence] == [
        "chunk-physics-01",
        "chunk-physics-02",
    ]
    assert [item["metadata"]["text"] for item in context.retrieved_evidence] == [
        record["metadata"]["text"] for record in records
    ]
    assert context.retrieved_evidence[0]["metadata"]["source"] == records[0]["metadata"]["source"]
    assert context.retrieved_evidence[0]["metadata"]["heading_hierarchy"] == [
        "Kinematics",
        "Average speed",
    ]
    # Existing prompt text remains unchanged and available.
    assert context.benchmark_examples[-2:] == [
        record["metadata"]["text"] for record in records
    ]
    assert context.retrieval_query
    assert context.retrieval_status == "available"


def test_context_deep_copies_records_without_mutating_retriever_data():
    records = _records()
    original = deepcopy(records)
    context = DefaultKnowledgeContextProvider(StubRetriever(records)).get_context("Physics")

    context.retrieved_evidence[0]["metadata"]["text"] = "changed downstream"

    assert records == original


def test_empty_retrieval_is_supported_without_inventing_evidence():
    context = DefaultKnowledgeContextProvider(StubRetriever([])).get_context("Physics")

    assert context.retrieved_evidence == []
    assert context.benchmark_examples
    assert context.retrieval_status == "empty_or_unavailable"
    assert all("source" not in item for item in context.retrieved_evidence)


def test_builtin_retriever_exposes_retrieval_exception_separately_from_empty():
    class FailingEmbedder:
        def embed_text(self, _text):
            raise RuntimeError("embedding backend unavailable")

    retriever = InMemoryKnowledgeRetriever(FailingEmbedder(), MockVectorStore())
    context = DefaultKnowledgeContextProvider(retriever).get_context("Physics")

    assert context.retrieved_evidence == []
    assert context.retrieval_status == "failed"
    assert context.retrieval_error == "RuntimeError: embedding backend unavailable"


def test_missing_optional_metadata_does_not_crash_or_create_source_reference():
    record = {
        "id": "chunk-with-minimal-metadata",
        "similarity": 0.5,
        "metadata": {
            "domain": "Physics",
            "text": "A minimal retrieved passage.",
        },
    }
    context = DefaultKnowledgeContextProvider(StubRetriever([record])).get_context("Physics")

    assert context.retrieved_evidence == [record]
    assert "source" not in context.retrieved_evidence[0]["metadata"]
    assert context.benchmark_examples[-1] == record["metadata"]["text"]


def test_generated_internal_candidate_keeps_rag_records_and_prompt_behavior():
    records = _records()
    context = RAGKnowledgeContext(
        taxonomy={"domain": "Physics"},
        topic_info="Kinematics context",
        benchmark_examples=[record["metadata"]["text"] for record in records],
        retrieved_evidence=deepcopy(records),
    )
    blueprint = VariationBlueprint(
        domain="Physics",
        topic="Kinematics",
        learning_objective="Calculate average speed from distance and time.",
        formula="v = d / t",
        scenario="cyclist",
        target_variable="velocity",
        known_variables={"distance": 240.0, "time": 12.0},
        units={"distance": "m", "time": "s", "velocity": "m/s"},
    )
    generator = DefaultVariationGenerator(
        llm_provider=MockLLMProvider(),
        answer_generator=DefaultAnswerKeyGenerator(MockLLMProvider()),
    )

    variation = generator.generate_variations(
        seed=SeedQuestion(text="Calculate speed.", domain="Physics"),
        parsed=None,
        objective=None,
        count=1,
        target_domain="Physics",
        blueprints=[blueprint],
        rag_context=context,
    )[0]

    assert variation.question
    assert variation.answer_key
    assert variation.retrieved_evidence == records

