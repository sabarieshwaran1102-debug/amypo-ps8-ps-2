"""Real Qwen3 4B integration test across all five AMYPO domains.

This test is deliberately gated so a normal pytest run does not unexpectedly
start five local-model generations. Enable it with:
    $env:AMYPO_RUN_REAL_OLLAMA_TESTS = "1"
    python -m pytest tests/test_ollama_five_domains.py -v -s
"""

from __future__ import annotations

import os

import pytest


_RUN_REAL_OLLAMA = os.getenv("AMYPO_RUN_REAL_OLLAMA_TESTS", "").strip().lower() in {
    "1", "true", "yes", "on"
}

pytestmark = pytest.mark.skipif(
    not _RUN_REAL_OLLAMA,
    reason=(
        "Set AMYPO_RUN_REAL_OLLAMA_TESTS=1 to run the real Qwen3/Nomic "
        "five-domain integration test."
    ),
)


DOMAIN_CASES = [
    {
        "domain": "Physics",
        "seed": "A car travels 300 m in 15 seconds. Calculate its velocity.",
        "terms": ("velocity", "speed", "distance", "time", "m/s", "motion"),
    },
    {
        "domain": "Electrical Engineering",
        "seed": "A circuit carries 2 A through a 10 ohm resistor. Calculate the voltage using Ohm's law.",
        "terms": ("voltage", "current", "resistance", "ohm", "circuit", "resistor"),
    },
    {
        "domain": "Chemistry",
        "seed": "A reaction produces 18 g of product when the theoretical yield is 20 g. Calculate the percent yield.",
        "terms": ("yield", "reaction", "theoretical", "product", "mass", "percent"),
    },
    {
        "domain": "Computer Science",
        "seed": "An array of 1024 elements is sorted using merge sort. Estimate the number of comparisons or its time complexity.",
        "terms": ("merge sort", "algorithm", "comparisons", "array", "complexity", "sorting"),
    },
    {
        "domain": "Mathematics",
        "seed": "Parameter A is 48 units and parameter B is 6 units. Calculate the ratio A:B.",
        "terms": ("ratio", "proportion", "parameter", "quantity", "48", "6"),
    },
]


def _build_real_ollama_agent():
    """Build the same MasterAgent composition used by the proven Ollama test."""
    from packages.common.providers.local_provider import LocalLLMProvider
    from packages.common.providers.ollama_embedding_provider import OllamaEmbeddingProvider
    from packages.common.providers.mock_provider import (
        MockEmbeddingProvider,
        MockLLMProvider,
        MockVectorStore,
    )
    from packages.schemas.models import GenerationRequest  # noqa: F401 - validates import availability
    from apps.generator.parser import DefaultQuestionParser
    from apps.generator.objective import DefaultLearningObjectiveAnalyzer
    from apps.generator.answer import DefaultAnswerKeyGenerator
    from apps.generator.variation import DefaultVariationGenerator
    from apps.generator.seed_analyzer import DefaultSeedAnalyzer
    from apps.generator.planner import DefaultVariationPlanner
    from apps.generator.blueprint import DefaultBlueprintGenerator
    from apps.generator.solver import DefaultAnswerSolver
    from apps.evaluator.difficulty import (
        DefaultDifficultyAnalyzer,
        DefaultDifficultyEquivalenceValidator,
    )
    from apps.evaluator.duplicate import DefaultDuplicateDetector
    from apps.evaluator.answer_validator import DefaultAnswerValidator
    from apps.evaluator.objective_validator import DefaultLearningObjectiveConsistencyValidator
    from apps.evaluator.bloom import DefaultBloomClassifier, DefaultBloomEvaluator
    from apps.evaluator.specialized import SpecializedQualityGate
    from apps.orchestrator.agent import MasterAgent
    from packages.common.rag import DefaultKnowledgeContextProvider

    llm = LocalLLMProvider(
        model_name=os.getenv("LOCAL_MODEL", "qwen3:4b"),
        timeout=float(os.getenv("AMYPO_OLLAMA_TEST_TIMEOUT", "180")),
    )
    emb = OllamaEmbeddingProvider(
        model_name=os.getenv("EMBEDDING_MODEL", "nomic-embed-text:latest"),
        expected_dimension=int(os.getenv("EMBEDDING_DIMENSION", "768")),
    )

    # Fail early with a useful message if the requested local models are unavailable.
    assert llm.is_available(), (
        f"Ollama LLM model is unavailable: {os.getenv('LOCAL_MODEL', 'qwen3:4b')}"
    )
    assert emb.is_available(), (
        "Ollama embedding model is unavailable: "
        f"{os.getenv('EMBEDDING_MODEL', 'nomic-embed-text:latest')}"
    )
    assert not isinstance(llm, MockLLMProvider), "LLM must be a real LocalLLMProvider, not a mock"
    assert not isinstance(emb, MockEmbeddingProvider), "Embeddings must use Ollama, not a mock"

    # The vector store is intentionally in-memory for this generation test.
    # Persistent ChromaDB storage is a separate integration concern.
    vector_store = MockVectorStore()
    solver = DefaultAnswerSolver()
    answer_generator = DefaultAnswerKeyGenerator(llm_provider=llm, solver=solver)
    generator = DefaultVariationGenerator(
        llm_provider=llm,
        answer_generator=answer_generator,
        blueprint_generator=DefaultBlueprintGenerator(),
    )
    duplicate_detector = DefaultDuplicateDetector(
        embedding_provider=emb,
        vector_store=vector_store,
    )
    quality_gate = SpecializedQualityGate(
        objective_validator=DefaultLearningObjectiveConsistencyValidator(),
        answer_validator=DefaultAnswerValidator(),
        difficulty_analyzer=DefaultDifficultyAnalyzer(),
        equivalence_validator=DefaultDifficultyEquivalenceValidator(),
        duplicate_detector=duplicate_detector,
        bloom_evaluator=DefaultBloomEvaluator(classifier=DefaultBloomClassifier()),
    )

    agent = MasterAgent(
        seed_analyzer=DefaultSeedAnalyzer(
            DefaultQuestionParser(llm),
            DefaultLearningObjectiveAnalyzer(llm),
            llm,
        ),
        knowledge_provider=DefaultKnowledgeContextProvider(),
        planner=DefaultVariationPlanner(),
        generator=generator,
        answer_solver=solver,
        answer_generator=answer_generator,
        quality_gate=quality_gate,
        duplicate_detector=duplicate_detector,
        embedding_provider=emb,
        vector_store=vector_store,
    )
    return agent


def test_real_qwen_generates_one_valid_question_for_each_domain():
    """Run one real local-model generation for each of AMYPO's five domains."""
    from packages.schemas.models import GenerationRequest

    agent = _build_real_ollama_agent()
    generated_questions: list[str] = []
    results: list[tuple[str, str]] = []

    for case in DOMAIN_CASES:
        request = GenerationRequest(
            seed_question=case["seed"],
            domain=case["domain"],
            count=1,
        )
        response, _metrics, _extra = agent.orchestrate_generation(request)

        variations = response.variations
        assert len(variations) == 1, (
            f"{case['domain']}: expected 1 variation, received {len(variations)}"
        )

        variation = variations[0]
        question = variation.question.strip()
        answer_key = variation.answer_key.strip()

        assert question, f"{case['domain']}: generated question is empty"
        assert answer_key, f"{case['domain']}: answer key is empty"
        assert "[Variation #" not in question, (
            f"{case['domain']}: question resembles mock-provider output: {question}"
        )
        assert 0.0 <= variation.difficulty <= 1.0, (
            f"{case['domain']}: difficulty is outside [0, 1]: {variation.difficulty}"
        )

        question_lower = question.casefold()
        has_domain_term = any(term.casefold() in question_lower for term in case["terms"])
        assert has_domain_term, (
            f"{case['domain']}: generated question lacks expected domain vocabulary. "
            f"Expected one of {case['terms']}; got: {question}"
        )

        generated_questions.append(question.casefold())
        results.append((case["domain"], question))
        print(f"\n[{case['domain']}] {question}")
        print(f"Answer key: {answer_key}")

    assert len(set(generated_questions)) == len(DOMAIN_CASES), (
        "The five generated questions are not all distinct."
    )

    print("\nReal Ollama generation succeeded for all five AMYPO domains.")
