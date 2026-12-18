r"""Real Qwen3 4B validation: 10 questions for each of five AMYPO domains.

This test is deliberately gated. It makes 50 real local-model generation calls
and should only be run deliberately:

    $env:AMYPO_RUN_REAL_OLLAMA_TESTS = "1"
    .\.venv\Scripts\python.exe -m pytest tests/test_ollama_50_questions.py -v -s

The test uses Qwen3 4B and Nomic Embed Text. MockVectorStore is used only as
an in-memory store for this isolated generation test; persistent ChromaDB is
not covered here.
"""
from __future__ import annotations

import csv
import json
import math
import os
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any

import pytest


_RUN_REAL_OLLAMA = os.getenv("AMYPO_RUN_REAL_OLLAMA_TESTS", "").strip().lower() in {
    "1", "true", "yes", "on"
}
pytestmark = pytest.mark.skipif(
    not _RUN_REAL_OLLAMA,
    reason="Set AMYPO_RUN_REAL_OLLAMA_TESTS=1 to run 50 real Ollama generations.",
)

QUESTIONS_PER_DOMAIN = 10
DUPLICATE_THRESHOLD = 0.85
ANSWER_REL_TOLERANCE = 0.015

DOMAIN_CASES = [
    {
        "domain": "Physics",
        "seed": "A car travels 300 m in 15 seconds. Calculate its velocity.",
        "terms": (
            "velocity", "speed", "distance", "time", "m/s", "motion",
            "cyclist", "train", "runner", "vehicle", "travels", "moves",
        ),
    },
    {
        "domain": "Electrical Engineering",
        "seed": "A circuit carries 2 A through a 10 ohm resistor. Calculate the voltage using Ohm's law.",
        "terms": (
            "voltage", "current", "resistance", "ohm", "circuit", "resistor",
            "ampere", "volt", "led", "motor", "battery", "electrical",
        ),
    },
    {
        "domain": "Chemistry",
        "seed": "A reaction produces 18 g of product when the theoretical yield is 20 g. Calculate the percent yield.",
        "terms": (
            "yield", "reaction", "theoretical", "actual", "product", "mass",
            "percent", "percentage", "synthesis", "chemical", "reactant",
        ),
    },
    {
        "domain": "Computer Science",
        "seed": "An array of 1024 elements is sorted using merge sort. Estimate the number of comparisons or its time complexity.",
        "terms": (
            "algorithm", "sort", "merge", "array", "complexity", "operation",
            "comparison", "input", "element", "logarithmic", "log2", "runtime",
            "traversal", "search",
        ),
    },
    {
        "domain": "Mathematics",
        "seed": "Two quantities are in a ratio. Parameter A is 48 units and parameter B is 6 units. Calculate A divided by B.",
        "terms": (
            "ratio", "proportion", "parameter", "quantity", "fraction", "quotient",
            "divide", "divided", "scale", "comparison", "value", "units", "result",
            "price", "cost per", "map", "gear", "teeth", "aspect", "width", "height",
            "recipe", "serving", "slope", "rise", "run", "density", "mass", "volume",
            "production rate", "components", "fuel economy", "concentration", "solute",
        ),
    },
]


def _build_real_ollama_agent():
    """Build the same real-provider MasterAgent composition as the 5-domain test."""
    from packages.common.providers.local_provider import LocalLLMProvider
    from packages.common.providers.ollama_embedding_provider import OllamaEmbeddingProvider
    from packages.common.providers.mock_provider import (
        MockEmbeddingProvider,
        MockLLMProvider,
        MockVectorStore,
    )
    from packages.common.rag import DefaultKnowledgeContextProvider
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

    llm = LocalLLMProvider(
        model_name=os.getenv("LOCAL_MODEL", "qwen3:4b"),
        timeout=float(os.getenv("AMYPO_OLLAMA_TEST_TIMEOUT", "180")),
    )
    embedder = OllamaEmbeddingProvider(
        model_name=os.getenv("EMBEDDING_MODEL", "nomic-embed-text:latest"),
        expected_dimension=int(os.getenv("EMBEDDING_DIMENSION", "768")),
    )

    assert llm.is_available(), (
        f"Ollama LLM model is unavailable: {os.getenv('LOCAL_MODEL', 'qwen3:4b')}"
    )
    assert embedder.is_available(), (
        "Ollama embedding model is unavailable: "
        f"{os.getenv('EMBEDDING_MODEL', 'nomic-embed-text:latest')}"
    )
    assert not isinstance(llm, MockLLMProvider), "LLM provider must be LocalLLMProvider, not mock"
    assert not isinstance(embedder, MockEmbeddingProvider), "Embedding provider must use Ollama, not mock"

    # Count variation-generation calls explicitly. variation.py supplies both
    # domain and index when it asks the LLM to generate each question.
    llm_generation_calls: Counter[str] = Counter()
    original_generate_text = llm.generate_text

    def tracked_generate_text(*args: Any, **kwargs: Any):
        if kwargs.get("domain") and kwargs.get("index") is not None:
            llm_generation_calls[str(kwargs["domain"])] += 1
        return original_generate_text(*args, **kwargs)

    llm.generate_text = tracked_generate_text

    vector_store = MockVectorStore()
    solver = DefaultAnswerSolver()
    answer_generator = DefaultAnswerKeyGenerator(llm_provider=llm, solver=solver)
    generator = DefaultVariationGenerator(
        llm_provider=llm,
        answer_generator=answer_generator,
        blueprint_generator=DefaultBlueprintGenerator(),
    )

    # MasterAgent converts internal QuestionVariation candidates into the
    # public VariationOutput schema, which intentionally contains only
    # question, answer_key and difficulty. Capture blueprint metadata here,
    # before that conversion, keyed by the exact generated question text.
    blueprints_by_question: dict[str, dict[str, Any]] = {}
    original_generate_variations = generator.generate_variations

    def tracked_generate_variations(*args: Any, **kwargs: Any):
        candidates = original_generate_variations(*args, **kwargs)
        for candidate in candidates:
            raw_blueprint = getattr(candidate, "context_changes", None)
            if isinstance(raw_blueprint, dict):
                blueprint_data = raw_blueprint
            elif isinstance(raw_blueprint, str) and raw_blueprint.strip():
                try:
                    blueprint_data = json.loads(raw_blueprint)
                except json.JSONDecodeError as exc:
                    raise AssertionError(
                        "Generator candidate contains invalid JSON blueprint metadata."
                    ) from exc
            else:
                raise AssertionError(
                    "Generator candidate is missing context_changes blueprint metadata."
                )

            if not isinstance(blueprint_data, dict):
                raise AssertionError(
                    "Generator candidate blueprint metadata must be a JSON object."
                )
            question_key = _normalise_question(str(candidate.question or ""))
            if not question_key:
                raise AssertionError("Generator candidate has empty question text.")
            blueprints_by_question[question_key] = blueprint_data
        return candidates

    generator.generate_variations = tracked_generate_variations

    duplicate_detector = DefaultDuplicateDetector(
        embedding_provider=embedder,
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
        embedding_provider=embedder,
        vector_store=vector_store,
    )
    return agent, embedder, llm_generation_calls, blueprints_by_question


def _normalise_question(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split())


def _load_blueprint(
    question: str,
    blueprints_by_question: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Retrieve the internal blueprint captured before API response conversion."""
    question_key = _normalise_question(question)
    blueprint = blueprints_by_question.get(question_key)
    if blueprint is None:
        raise AssertionError(
            "No captured internal blueprint matches this returned question: "
            f"{question[:160]!r}"
        )
    return blueprint


_NUMBER_RE = re.compile(
    r"[-+]?(?:(?:\d{1,3}(?:,\d{3})+)|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?"
)


def _first_answer_number(answer_key: str) -> float:
    first_line = str(answer_key or "").splitlines()[0]
    match = _NUMBER_RE.search(first_line)
    if not match:
        raise AssertionError(f"Could not extract a numeric answer from: {first_line!r}")
    return float(match.group(0).replace(",", ""))


def _expected_answer(domain: str, blueprint: dict[str, Any]) -> float:
    values = blueprint.get("known_variables") or {}
    target = str(blueprint.get("target_variable", "")).casefold()

    if domain == "Physics":
        if target in {"time", "duration"}:
            return float(values["distance"]) / float(values["velocity"])
        return float(values["distance"]) / float(values["time"])
    if domain == "Electrical Engineering":
        return float(values["current"]) * float(values["resistance"])
    if domain == "Chemistry":
        return float(values["actual"]) / float(values["theoretical"]) * 100.0
    if domain == "Computer Science":
        n = float(values["size"])
        c = float(values["constant"])
        return c * n * math.log2(n)
    if domain == "Mathematics":
        return float(values["parameter_a"]) / float(values["parameter_b"])
    raise AssertionError(f"No numerical-answer validator configured for domain {domain!r}")


def _similarity_summary(questions: list[str], embedder) -> tuple[float, list[dict[str, Any]]]:
    """Mirror the application's hybrid duplicate score over the complete batch."""
    from apps.evaluator.duplicate import DefaultDuplicateDetector

    probe = DefaultDuplicateDetector(embedding_provider=embedder, vector_store=None)
    vectors = [probe._normalised_embedding(question) for question in questions]
    suspicious_pairs: list[dict[str, Any]] = []
    max_similarity = 0.0

    for i in range(len(questions)):
        for j in range(i + 1, len(questions)):
            semantic = probe._cosine_similarity(vectors[i], vectors[j])
            lexical = probe._lexical_similarity(questions[i], questions[j])
            structural = probe._structural_similarity(questions[i], questions[j])
            combined = 0.45 * semantic + 0.40 * lexical + 0.15 * structural
            max_similarity = max(max_similarity, combined)
            if combined >= DUPLICATE_THRESHOLD:
                suspicious_pairs.append({
                    "question_a_index": i,
                    "question_b_index": j,
                    "score": round(combined, 4),
                    "question_a": questions[i],
                    "question_b": questions[j],
                })

    return max_similarity, suspicious_pairs


def _write_report(report: dict[str, Any], rows: list[dict[str, Any]]) -> tuple[Path, Path]:
    output_dir = Path("test-results")
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "ollama_50_question_report.json"
    csv_path = output_dir / "ollama_50_question_report.csv"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    columns = [
        "domain", "question_number", "question", "answer_key", "difficulty",
        "bloom_target", "scenario", "expected_answer", "generated_answer",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    return json_path, csv_path


def test_real_qwen_generates_ten_valid_questions_for_each_domain():
    """Generate 50 questions with real Ollama and check count, answers and diversity."""
    from packages.schemas.models import GenerationRequest

    agent, embedder, llm_generation_calls, blueprints_by_question = _build_real_ollama_agent()
    all_questions: list[str] = []
    all_rows: list[dict[str, Any]] = []
    domain_summaries: dict[str, Any] = {}
    warnings: list[str] = []
    started_all = time.perf_counter()

    for case in DOMAIN_CASES:
        domain = case["domain"]
        started_domain = time.perf_counter()
        request = GenerationRequest(
            seed_question=case["seed"],
            domain=domain,
            count=QUESTIONS_PER_DOMAIN,
        )
        response, _metrics, _extra = agent.orchestrate_generation(request)
        variations = response.variations

        assert len(variations) == QUESTIONS_PER_DOMAIN, (
            f"{domain}: expected {QUESTIONS_PER_DOMAIN} variations, got {len(variations)}"
        )

        domain_questions: list[str] = []
        bloom_targets: Counter[str] = Counter()
        answer_errors: list[str] = []
        vocabulary_hits = 0
        math_scenario_warnings: list[str] = []

        for index, variation in enumerate(variations, start=1):
            question = str(variation.question or "").strip()
            answer_key = str(variation.answer_key or "").strip()
            assert question, f"{domain} #{index}: question text is empty"
            assert answer_key, f"{domain} #{index}: answer key is empty"
            assert "[Variation #" not in question, (
                f"{domain} #{index}: output resembles mock-provider text: {question}"
            )
            assert 0.0 <= float(variation.difficulty) <= 1.0, (
                f"{domain} #{index}: difficulty outside [0, 1]: {variation.difficulty}"
            )

            lowered = question.casefold()
            if any(term.casefold() in lowered for term in case["terms"]):
                vocabulary_hits += 1

            # VariationOutput intentionally omits context_changes; resolve the
            # blueprint captured from the internal QuestionVariation candidate.
            blueprint = _load_blueprint(question, blueprints_by_question)
            bloom = str(blueprint.get("target_bloom_level") or "Unspecified")
            bloom_targets[bloom] += 1
            expected = _expected_answer(domain, blueprint)
            generated = _first_answer_number(answer_key)
            if not math.isclose(
                generated,
                expected,
                rel_tol=ANSWER_REL_TOLERANCE,
                abs_tol=0.02,
            ):
                answer_errors.append(
                    f"#{index}: expected about {expected:.8g}, answer key says {generated:.8g}"
                )

            scenario = str(blueprint.get("scenario", ""))
            if domain == "Mathematics":
                scenario_kind = scenario.split(":", 1)[0].strip().casefold()
                supported_math_scenarios = {
                    "unit_price", "map_scale", "gear_ratio", "aspect_ratio", "recipe_ratio",
                    "slope", "density", "productivity_rate", "fuel_economy", "concentration",
                }
                if scenario_kind not in supported_math_scenarios:
                    math_scenario_warnings.append(scenario)

            domain_questions.append(question)
            all_questions.append(question)
            row = {
                "domain": domain,
                "question_number": index,
                "question": question,
                "answer_key": answer_key,
                "difficulty": float(variation.difficulty),
                "bloom_target": bloom,
                "scenario": scenario,
                "expected_answer": round(expected, 8),
                "generated_answer": generated,
            }
            all_rows.append(row)
            print(f"\n[{domain} #{index}] {question}")
            print(f"Answer: {answer_key.splitlines()[0]}")

        normalised = [_normalise_question(q) for q in domain_questions]
        assert len(set(normalised)) == QUESTIONS_PER_DOMAIN, (
            f"{domain}: duplicate or near-identical normalized question text detected."
        )
        minimum_vocabulary_hits = math.ceil(QUESTIONS_PER_DOMAIN * 0.8)
        assert vocabulary_hits >= minimum_vocabulary_hits, (
            f"{domain}: only {vocabulary_hits}/{QUESTIONS_PER_DOMAIN} questions contained "
            f"recognisable domain vocabulary; need at least {minimum_vocabulary_hits}."
        )
        assert not answer_errors, (
            f"{domain}: numerical answer validation failed:\n" + "\n".join(answer_errors)
        )
        assert llm_generation_calls[domain] >= QUESTIONS_PER_DOMAIN, (
            f"{domain}: expected at least {QUESTIONS_PER_DOMAIN} real LLM variation calls, "
            f"observed {llm_generation_calls[domain]}"
        )

        if math_scenario_warnings:
            warning = (
                "Mathematics blueprint scenarios may not align with the A/B ratio formula: "
                + ", ".join(math_scenario_warnings)
            )
            warnings.append(warning)
            print(f"\n[QUALITY WARNING] {warning}")

        elapsed_domain = round(time.perf_counter() - started_domain, 2)
        domain_summaries[domain] = {
            "question_count": len(variations),
            "unique_normalized_questions": len(set(normalised)),
            "domain_vocabulary_hits": vocabulary_hits,
            "numeric_answers_validated": len(variations),
            "llm_variation_generation_calls": llm_generation_calls[domain],
            "planned_bloom_targets": dict(bloom_targets),
            "elapsed_seconds": elapsed_domain,
            "math_scenario_warnings": math_scenario_warnings,
        }
        print(
            f"\n[{domain}] PASS — {len(variations)} questions; "
            f"vocabulary {vocabulary_hits}/10; "
            f"Bloom targets {dict(bloom_targets)}; {elapsed_domain}s"
        )

    all_normalised = [_normalise_question(q) for q in all_questions]
    assert len(set(all_normalised)) == len(all_questions), (
        "Duplicate normalized question text exists across the 50-question set."
    )

    max_hybrid_similarity, suspicious_pairs = _similarity_summary(all_questions, embedder)
    assert not suspicious_pairs, (
        f"Found {len(suspicious_pairs)} pair(s) at or above the application's "
        f"{DUPLICATE_THRESHOLD:.2f} duplicate threshold. First pair: {suspicious_pairs[0]}"
    )

    total_elapsed = round(time.perf_counter() - started_all, 2)
    report = {
        "provider": os.getenv("LOCAL_MODEL", "qwen3:4b"),
        "embedding_model": os.getenv("EMBEDDING_MODEL", "nomic-embed-text:latest"),
        "domains": domain_summaries,
        "total_questions": len(all_questions),
        "total_llm_variation_generation_calls": sum(llm_generation_calls.values()),
        "unique_normalized_questions": len(set(all_normalised)),
        "max_hybrid_pair_similarity": round(max_hybrid_similarity, 4),
        "duplicate_threshold": DUPLICATE_THRESHOLD,
        "suspicious_duplicate_pairs": suspicious_pairs,
        "elapsed_seconds": total_elapsed,
        "warnings": warnings,
        "questions": all_rows,
    }
    json_path, csv_path = _write_report(report, all_rows)

    print("\n========== REAL OLLAMA 50-QUESTION SUMMARY ==========")
    print(f"Total questions: {len(all_questions)}")
    print(f"LLM variation-generation calls: {sum(llm_generation_calls.values())}")
    print(f"Unique normalized questions: {len(set(all_normalised))}/50")
    print(f"Maximum hybrid similarity: {max_hybrid_similarity:.4f}")
    print(f"Total elapsed time: {total_elapsed}s")
    print(f"JSON report: {json_path}")
    print(f"CSV report:  {csv_path}")
    if warnings:
        print("Quality warnings:")
        for warning in warnings:
            print(f" - {warning}")
    print("Real Ollama generated 10 questions in each of the five AMYPO domains.")
