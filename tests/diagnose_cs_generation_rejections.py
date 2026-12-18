r"""Print why the mock Computer Science 60-question regression rejects candidates.

Run with:
    .\.venv\Scripts\python.exe .\tests\diagnose_cs_generation_rejections.py

This is diagnostic only; it does not change application files or call Ollama.
"""
from collections import Counter

from packages.schemas.models import SeedQuestion
from packages.common.providers.mock_provider import (
    MockLLMProvider, MockEmbeddingProvider, MockVectorStore,
)
from packages.common.rag import DefaultKnowledgeContextProvider
from apps.generator.parser import DefaultQuestionParser
from apps.generator.objective import DefaultLearningObjectiveAnalyzer
from apps.generator.seed_analyzer import DefaultSeedAnalyzer
from apps.generator.planner import DefaultVariationPlanner
from apps.generator.blueprint import DefaultBlueprintGenerator
from apps.generator.solver import DefaultAnswerSolver
from apps.generator.answer import DefaultAnswerKeyGenerator
from apps.generator.variation import DefaultVariationGenerator
from apps.evaluator.bloom import DefaultBloomClassifier, DefaultBloomEvaluator
from apps.evaluator.difficulty import DefaultDifficultyAnalyzer, DefaultDifficultyEquivalenceValidator
from apps.evaluator.duplicate import DefaultDuplicateDetector
from apps.evaluator.answer_validator import DefaultAnswerValidator
from apps.evaluator.objective_validator import DefaultLearningObjectiveConsistencyValidator
from apps.evaluator.specialized import SpecializedQualityGate


def main() -> None:
    llm = MockLLMProvider()
    parser = DefaultQuestionParser(llm)
    objective_analyzer = DefaultLearningObjectiveAnalyzer(llm)
    seed_analyzer = DefaultSeedAnalyzer(parser, objective_analyzer, llm)
    planner = DefaultVariationPlanner()
    knowledge_provider = DefaultKnowledgeContextProvider()
    solver = DefaultAnswerSolver()
    answer_generator = DefaultAnswerKeyGenerator(llm, solver)
    generator = DefaultVariationGenerator(llm, answer_generator, DefaultBlueprintGenerator())
    embedder = MockEmbeddingProvider()
    vector_store = MockVectorStore()
    duplicate_detector = DefaultDuplicateDetector(embedder, vector_store)
    quality_gate = SpecializedQualityGate(
        objective_validator=DefaultLearningObjectiveConsistencyValidator(),
        answer_validator=DefaultAnswerValidator(),
        difficulty_analyzer=DefaultDifficultyAnalyzer(),
        equivalence_validator=DefaultDifficultyEquivalenceValidator(),
        duplicate_detector=duplicate_detector,
        bloom_evaluator=DefaultBloomEvaluator(classifier=DefaultBloomClassifier()),
    )

    seed = SeedQuestion(
        text="An array of 1024 elements is sorted with merge sort. Estimate the comparisons.",
        domain="Computer Science",
    )
    analysis = seed_analyzer.analyze_seed(seed)
    parsed = parser.parse(seed)
    objective = objective_analyzer.extract_objective(parsed)
    rag_context = knowledge_provider.get_context(
        domain=seed.domain, topic=analysis.topic, bloom_level=analysis.bloom_level
    )

    accepted = []
    reasons = Counter()
    total_generated = 0
    attempts = 0
    duplicate_count = 0
    objective_failures = 0
    answer_failures = 0

    while len(accepted) < 60 and attempts < 12:
        needed = 60 - len(accepted)
        batch_start = total_generated
        planned_blueprints = planner.plan_variations(
            analysis=analysis, count=needed, rag_context=rag_context, start_index=batch_start
        )
        # Mirror the current MasterAgent call: the planner blueprints are created
        # but are not yet passed into generate_variations. This makes the
        # diagnostic representative of the currently installed call path.
        candidates = generator.generate_variations(
            seed=seed, parsed=parsed, objective=objective, count=needed,
            target_domain=seed.domain, start_index=batch_start,
        )
        assert len(planned_blueprints) == len(candidates)
        attempts += 1
        total_generated += len(candidates)

        for candidate in candidates:
            result = quality_gate.evaluate_candidate(
                candidate=candidate, seed=seed, existing_variations=accepted,
                seed_bloom_level=analysis.bloom_level,
            )
            if result.is_valid:
                vector = embedder.embed_text(candidate.question)
                vector_store.add(candidate.id, vector, {"text": candidate.question, "type": "variation"})
                accepted.append(candidate)
            else:
                reasons.update(result.reasons or ["(no rejection reason supplied)"])
                if candidate.duplicate_result and candidate.duplicate_result.is_duplicate:
                    duplicate_count += 1
                if not result.objective_valid:
                    objective_failures += 1
                if not result.answer_valid:
                    answer_failures += 1
            if len(accepted) >= 60:
                break

    print("\n=== COMPUTER SCIENCE MOCK REJECTION DIAGNOSTICS ===")
    print(f"Accepted: {len(accepted)}/60")
    print(f"Generated: {total_generated}; attempts: {attempts}; duplicates: {duplicate_count}")
    print(f"Objective failures: {objective_failures}; answer failures: {answer_failures}")
    print("Most common rejection reasons:")
    for reason, count in reasons.most_common(20):
        print(f"  {count:>4}  {reason}")


if __name__ == "__main__":
    main()
