"""Reproducible evaluation runner for AMYPO's PS8-RAG-PS2 workflow.

This module composes existing answer/evidence and retrieval metrics. It does
not implement alternate versions of Hit Rate, MRR, NDCG, answer correctness,
context precision, or context recall.
"""

from __future__ import annotations

import json
import importlib.metadata
import os
import platform
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

from apps.evaluator.difficulty import DefaultDifficultyEquivalenceValidator
from apps.evaluator.objective_validator import DefaultLearningObjectiveConsistencyValidator
from apps.orchestrator.candidate_verification import CandidateVerificationService
from apps.verification.evaluation import (
    answer_correctness,
    answer_relevance,
    context_precision,
    context_recall,
)
from apps.verification.retrieval_metrics import evaluate_query
from apps.verification.nli_provider import get_nli_provider
from packages.schemas.models import DifficultyScore, GenerationIntegrationRecord, GenerationRequest


SYSTEM_EVALUATION_VERSION = 1
REQUIRED_DOMAINS = {
    "Mathematics",
    "Physics",
    "Electrical Engineering",
    "Chemistry",
    "Computer Science",
}
EXPECTED_VERIFICATION_STATUSES = {
    "supported",
    "contradicted",
    "unsupported",
    "insufficient_evidence",
    "requires_human_review",
}
REQUIRED_EXAMPLE_FIELDS = {
    "id",
    "domain",
    "learning_objective",
    "seed_content",
    "expected_question_characteristics",
    "reference_answer",
    "expected_evidence",
    "expected_verification_outcome",
}


class _TimedKnowledgeProvider:
    def __init__(self, delegate: Any, timings: dict[str, float]):
        self.delegate = delegate
        self.timings = timings

    def get_context(self, *args: Any, **kwargs: Any) -> Any:
        started = time.perf_counter()
        try:
            return self.delegate.get_context(*args, **kwargs)
        finally:
            self.timings["rag_context_ms"] = (time.perf_counter() - started) * 1000


class _TimedVerificationService:
    def __init__(self, delegate: Any, timings: dict[str, float]):
        self.delegate = delegate
        self.timings = timings

    def verify(self, **kwargs: Any) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            return self.delegate.verify(**kwargs)
        finally:
            self.timings["ps2_verification_ms"] = (time.perf_counter() - started) * 1000


class _TimedNLIProvider:
    def __init__(self, delegate: Any, timings: dict[str, float]):
        self.delegate = delegate
        self.timings = timings
        self.name = getattr(delegate, "name", delegate.__class__.__name__)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.delegate, name)

    def predict(self, premise: str, hypothesis: str) -> Any:
        started = time.perf_counter()
        try:
            return self.delegate.predict(premise=premise, hypothesis=hypothesis)
        finally:
            self.timings["nli_provider_call_ms"] = self.timings.get(
                "nli_provider_call_ms", 0.0
            ) + (time.perf_counter() - started) * 1000


class _TimedIntegrationRepository:
    def __init__(self, delegate: Any, timings: dict[str, float]):
        self.delegate = delegate
        self.timings = timings

    def save_verification(self, *args: Any, **kwargs: Any) -> Any:
        started = time.perf_counter()
        try:
            return self.delegate.save_verification(*args, **kwargs)
        finally:
            self.timings["verification_persistence_ms"] = (
                time.perf_counter() - started
            ) * 1000


def load_system_evaluation_dataset(path: str | Path) -> dict[str, Any]:
    """Load and validate a versioned system evaluation dataset."""

    source = Path(path)
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"System evaluation dataset does not exist: {source}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"System evaluation dataset is invalid JSON: {exc}") from exc

    if not isinstance(payload, Mapping) or payload.get("version") != SYSTEM_EVALUATION_VERSION:
        raise ValueError(f"System evaluation dataset must have version={SYSTEM_EVALUATION_VERSION}.")
    examples = payload.get("examples")
    if not isinstance(examples, list) or not examples:
        raise ValueError("System evaluation dataset needs a non-empty examples list.")

    seen: set[str] = set()
    domains: set[str] = set()
    validated: list[dict[str, Any]] = []
    for index, example in enumerate(examples):
        if not isinstance(example, Mapping):
            raise ValueError(f"Example {index} must be an object.")
        missing = REQUIRED_EXAMPLE_FIELDS - set(example)
        if missing:
            raise ValueError(f"Example {index} is missing: {', '.join(sorted(missing))}.")
        example_id = example["id"]
        domain = example["domain"]
        if not isinstance(example_id, str) or not example_id.strip() or example_id in seen:
            raise ValueError(f"Example {index} has a missing or duplicate ID.")
        if not isinstance(domain, str) or not domain.strip():
            raise ValueError(f"Example {example_id} has an invalid domain.")
        if example["expected_verification_outcome"] not in EXPECTED_VERIFICATION_STATUSES:
            raise ValueError(f"Example {example_id} has an unknown expected verification outcome.")
        expected_evidence = example["expected_evidence"]
        if not isinstance(expected_evidence, Mapping):
            raise ValueError(f"Example {example_id} expected_evidence must be an object.")
        required_ids = expected_evidence.get("required_chunk_ids", [])
        relevance = expected_evidence.get("relevance", {})
        if not isinstance(required_ids, list) or not isinstance(relevance, Mapping):
            raise ValueError(f"Example {example_id} has malformed evidence labels.")
        if any(item_id not in relevance for item_id in required_ids):
            raise ValueError(f"Example {example_id} lacks a relevance label for a required chunk.")
        if not isinstance(example["expected_question_characteristics"], Mapping):
            raise ValueError(f"Example {example_id} question characteristics must be an object.")
        seen.add(example_id)
        domains.add(domain)
        validated.append(dict(example))

    if domains != REQUIRED_DOMAINS:
        missing_domains = sorted(REQUIRED_DOMAINS - domains)
        unexpected_domains = sorted(domains - REQUIRED_DOMAINS)
        raise ValueError(
            "System evaluation v1 must cover the five AMYPO domains; "
            f"missing={missing_domains}, unexpected={unexpected_domains}."
        )

    result = {
        "dataset_id": str(payload.get("dataset_id") or source.stem),
        "version": SYSTEM_EVALUATION_VERSION,
        "description": str(payload.get("description") or ""),
        "expected_status_vocabulary": list(payload.get("expected_status_vocabulary") or []),
        "examples": validated,
        "domains": sorted(domains),
        "path": str(source),
    }
    return result


def _rate(numerator: int, denominator: int) -> Optional[float]:
    return round(numerator / denominator, 4) if denominator else None


def _mean_metric(rows: Sequence[Mapping[str, Any]], name: str) -> dict[str, Any]:
    values = [row.get(name) for row in rows if isinstance(row.get(name), (int, float))]
    unavailable = len(rows) - len(values)
    result = {
        "value": round(statistics.mean(values), 4) if values else None,
        "evaluated_count": len(values),
        "unavailable_count": unavailable,
        "example_count": len(rows),
    }
    return result


def _question_characteristics(question: str, criteria: Mapping[str, Any]) -> dict[str, Any]:
    words = set(re.findall(r"[a-z0-9]+", question.casefold()))
    required = criteria.get("must_include_all", [])
    alternatives = criteria.get("must_include_any", [])
    required_ok = [str(term).casefold() in words for term in required]
    alternatives_ok = not alternatives or any(str(term).casefold() in words for term in alternatives)
    checks = required_ok + ([alternatives_ok] if alternatives else [])
    return {
        "passed": all(checks) if checks else None,
        "score": round(sum(checks) / len(checks), 4) if checks else None,
        "required_terms": list(required),
        "required_terms_found": [term for term, passed in zip(required, required_ok) if passed],
        "alternative_terms": list(alternatives),
        "alternative_requirement_met": alternatives_ok if alternatives else None,
        "rubric": "Literal token checks from the fixed dataset; this is not a semantic quality score.",
    }


def _retrieved_id(item: Mapping[str, Any]) -> Optional[str]:
    metadata = item.get("metadata") or {}
    item_id = metadata.get("chunk_id") or item.get("chunk_id") or item.get("id")
    return str(item_id) if item_id is not None and str(item_id).strip() else None


def _retrieval_summary(
    example: Mapping[str, Any],
    evidence: list[dict[str, Any]],
    k_values: Sequence[int],
    retrieval_status: str,
) -> dict[str, Any]:
    labels = example["expected_evidence"]
    required_ids = labels.get("required_chunk_ids", [])
    relevance = labels.get("relevance", {})
    ids = [_retrieved_id(item) for item in evidence]
    valid_ids = [item_id for item_id in ids if item_id is not None]
    expected_ids = set(required_ids)
    coverage = {
        "value": _rate(len(expected_ids & set(valid_ids)), len(expected_ids)),
        "covered_count": len(expected_ids & set(valid_ids)),
        "required_count": len(expected_ids),
        "available": bool(expected_ids),
    }
    metrics: Optional[dict[str, Any]] = None
    error: Optional[str] = None
    if retrieval_status in {"failed", "empty_or_unavailable", "not_configured", "not_observed"}:
        error = f"Retrieval status {retrieval_status!r}; ranking metrics are unavailable."
    elif required_ids and len(valid_ids) == len(ids):
        try:
            metrics = evaluate_query(valid_ids, required_ids, relevance, k_values)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
    elif required_ids:
        error = "One or more retrieved evidence records had no stable chunk or record ID."

    reference_passages = labels.get("reference_passages")
    if retrieval_status in {"failed", "empty_or_unavailable", "not_configured", "not_observed"}:
        context_metrics = {
            "precision": {"score": None, "available": False, "explanation": error},
            "recall": {"score": None, "available": False, "explanation": error},
        }
    else:
        context_metrics = {
            "precision": context_precision(example.get("seed_content", ""), evidence),
            "recall": context_recall(reference_passages, evidence),
        }
    return {
        "retrieved_ids": valid_ids,
        "ranking_metrics": metrics,
        "ranking_metrics_error": error,
        "evidence_coverage": coverage,
        "context_precision": context_metrics["precision"],
        "context_recall": context_metrics["recall"],
    }


def _metadata_completeness(example: Mapping[str, Any], evidence: list[dict[str, Any]]) -> dict[str, Any]:
    required_fields = example["expected_evidence"].get("required_metadata", [])
    expected_sources = set(example["expected_evidence"].get("required_sources", []))
    checks = []
    for item in evidence:
        metadata = item.get("metadata") if isinstance(item.get("metadata"), Mapping) else {}
        missing = [field for field in required_fields if metadata.get(field) is None]
        source_ok = not expected_sources or metadata.get("source") in expected_sources
        checks.append({
            "chunk_id": _retrieved_id(item),
            "complete": not missing and source_ok,
            "missing_fields": missing,
            "source_matches_expected": source_ok,
        })
    passage_count = len(checks)
    complete_count = sum(item["complete"] for item in checks)
    return {
        "value": _rate(complete_count, passage_count),
        "complete_passage_count": complete_count,
        "passage_count": passage_count,
        "required_fields": list(required_fields),
        "checks": checks,
        "available": bool(passage_count and required_fields),
    }


def _nli_metrics(report: Optional[Mapping[str, Any]], deterministic_claims: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if not isinstance(report, Mapping):
        return {
            "status": "disabled",
            "availability_rate": None,
            "deterministic_agreement_rate": None,
            "failure_rate": None,
            "attempt_count": 0,
            "available_count": 0,
            "failed_count": 0,
            "limitations": ["Optional NLI was not enabled; these metrics are unavailable, not zero."],
        }

    attempts = []
    for claim in report.get("claim_results", []):
        if not isinstance(claim, Mapping):
            continue
        attempts.extend(item for item in claim.get("outcomes", []) if isinstance(item, Mapping))
    available = [item for item in attempts if item.get("available") is True]
    failed = [item for item in attempts if item.get("available") is not True]
    expected_by_status = {
        "supported": "entailment",
        "contradicted": "contradiction",
        "unsupported": "neutral",
        "insufficient_evidence": "neutral",
    }
    nli_claims: list[tuple[str, str]] = []
    for claim_result in report.get("claim_results", []):
        if not isinstance(claim_result, Mapping):
            continue
        status = next(
            (
                claim.get("status")
                for claim in deterministic_claims
                if claim.get("claim") == claim_result.get("claim")
            ),
            None,
        )
        expected_label = expected_by_status.get(status)
        predicted = claim_result.get("label")
        if expected_label and predicted in {"entailment", "contradiction", "neutral"}:
            nli_claims.append((expected_label, str(predicted)))
    agreements = sum(expected == predicted for expected, predicted in nli_claims)
    return {
        "status": "available" if available else "unavailable" if attempts else "no_claim_attempts",
        "availability_rate": _rate(len(available), len(attempts)),
        "deterministic_agreement_rate": _rate(agreements, len(nli_claims)),
        "failure_rate": _rate(len(failed), len(attempts)),
        "attempt_count": len(attempts),
        "available_count": len(available),
        "failed_count": len(failed),
        "agreement_count": agreements,
        "agreement_denominator": len(nli_claims),
        "limitations": [
            "Agreement is consistency between NLI labels and deterministic PS2 outcomes; it does not prove factual truth.",
            "NLI scores are uncalibrated and are not interpreted as probabilities.",
        ],
    }


def _verification_rates(claims: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    statuses = Counter(str(claim.get("status")) for claim in claims)
    denominator = len(claims)
    source_checks = [claim.get("source_status", {}).get("valid") for claim in claims if isinstance(claim.get("source_status"), Mapping) and isinstance(claim.get("source_status", {}).get("valid"), bool)]
    citation_checks = [claim.get("citation", {}).get("valid") for claim in claims if isinstance(claim.get("citation"), Mapping) and isinstance(claim.get("citation", {}).get("valid"), bool)]
    return {
        "claim_count": denominator,
        "status_counts": {key: statuses.get(key, 0) for key in sorted(EXPECTED_VERIFICATION_STATUSES)},
        "supported_claim_rate": _rate(statuses.get("supported", 0), denominator),
        "contradicted_claim_rate": _rate(statuses.get("contradicted", 0), denominator),
        "unsupported_claim_rate": _rate(statuses.get("unsupported", 0), denominator),
        "insufficient_evidence_claim_rate": _rate(statuses.get("insufficient_evidence", 0), denominator),
        "source_validity_rate": _rate(sum(source_checks), len(source_checks)),
        "source_check_count": len(source_checks),
        "citation_validity_rate": _rate(sum(citation_checks), len(citation_checks)),
        "cited_claim_count": len(citation_checks),
    }


def _aggregate_examples(
    rows: Sequence[Mapping[str, Any]],
    k_values: Sequence[int],
    *,
    include_per_domain: bool = True,
) -> dict[str, Any]:
    completed = [row for row in rows if row.get("generation_status") == "completed"]
    generated = sum(int(row.get("generated_count") or 0) for row in rows)
    accepted = sum(int(row.get("accepted_count") or 0) for row in rows)
    claim_rows = [claim for row in rows for claim in row.get("claims", [])]
    retrieval_examples = [
        row.get("retrieval") if isinstance(row.get("retrieval"), Mapping) else {}
        for row in rows
    ]
    ranking: dict[str, Any] = {}
    for k in k_values:
        metric_rows = [
            ((row.get("ranking_metrics") or {}).get(str(k)) or {})
            for row in retrieval_examples
        ]
        ranking[str(k)] = {
            metric: _mean_metric([item for item in metric_rows if isinstance(item, Mapping)], metric)
            for metric in ("hit_rate", "mrr", "ndcg")
        }
    nli_rows = [row.get("nli", {}) for row in rows]
    nli_attempts = sum(int(row.get("attempt_count") or 0) for row in nli_rows)
    nli_available = sum(int(row.get("available_count") or 0) for row in nli_rows)
    nli_failed = sum(int(row.get("failed_count") or 0) for row in nli_rows)
    nli_agreement_count = sum(int(row.get("agreement_count") or 0) for row in nli_rows)
    nli_agreement_denominator = sum(int(row.get("agreement_denominator") or 0) for row in nli_rows)
    domain_groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        domain_groups[str(row.get("domain", "unknown"))].append(row)
    return {
        "example_count": len(rows),
        "generation_success_rate": _rate(len(completed), len(rows)),
        "workflow_success_rate": _rate(
            sum(row.get("workflow_status") == "complete" for row in rows), len(rows)
        ),
        "acceptance_rate": _rate(accepted, generated),
        "generated_candidate_count": generated,
        "accepted_candidate_count": accepted,
        "answer_key_correctness": _mean_metric([row.get("ps8", {}) for row in rows], "answer_key_correctness"),
        "question_characteristics_compliance": _mean_metric([row.get("ps8", {}) for row in rows], "question_characteristics_compliance"),
        "learning_objective_compliance": _mean_metric([row.get("ps8", {}) for row in rows], "learning_objective_compliance"),
        "difficulty_compliance": _mean_metric([row.get("ps8", {}) for row in rows], "difficulty_compliance"),
        "answer_relevance": _mean_metric([row.get("ps8", {}) for row in rows], "answer_relevance_score"),
        "verification_outcome_accuracy": _mean_metric(rows, "verification_outcome_match"),
        "retrieval": {
            "ranking_metrics": ranking,
            "evidence_coverage": _mean_metric([row.get("retrieval", {}) for row in rows], "evidence_coverage_rate"),
            "context_precision": _mean_metric([row.get("retrieval", {}) for row in rows], "context_precision_score"),
            "context_recall": _mean_metric([row.get("retrieval", {}) for row in rows], "context_recall_score"),
            "empty_result_count": sum(row.get("retrieval_status") == "empty" for row in rows),
            "exception_count": sum(row.get("retrieval_status") == "failed" for row in rows),
            "ambiguous_empty_count": sum(row.get("retrieval_status") == "empty_or_unavailable" for row in rows),
        },
        "ps2": {
            **_verification_rates(claim_rows),
            "reliability_score": _mean_metric(
                [row.get("ps2", {}) for row in rows], "reliability_score"
            ),
        },
        "nli": {
            "status": (
                "disabled"
                if all(row.get("status") == "disabled" for row in nli_rows)
                else "enabled_no_attempts"
                if not nli_attempts
                else "measured"
            ),
            "availability_rate": _rate(nli_available, nli_attempts),
            "deterministic_agreement_rate": _rate(nli_agreement_count, nli_agreement_denominator),
            "failure_rate": _rate(nli_failed, nli_attempts),
            "attempt_count": nli_attempts,
            "available_count": nli_available,
            "failed_count": nli_failed,
            "agreement_count": nli_agreement_count,
            "agreement_denominator": nli_agreement_denominator,
        },
        "provenance": {
            "candidate_generation_linkage_rate": _mean_metric([row.get("provenance", {}) for row in rows], "candidate_generation_linked"),
            "evidence_preservation_rate": _mean_metric([row.get("provenance", {}) for row in rows], "evidence_preserved"),
            "source_metadata_completeness": _mean_metric([row.get("provenance", {}) for row in rows], "source_metadata_completeness"),
            "verification_linkage_rate": _mean_metric([row.get("provenance", {}) for row in rows], "verification_linked"),
            "persistence_success_rate": _mean_metric([row.get("provenance", {}) for row in rows], "persistence_success"),
        },
        "performance": {
            field: _latency_summary([row.get("latency", {}).get(field) for row in rows])
            for field in (
                "end_to_end_ms", "generation_pipeline_ms", "ps8_generation_ms",
                "rag_context_ms", "generation_persistence_ms",
                "ps2_verification_ms", "nli_provider_call_ms",
                "verification_persistence_ms",
            )
        },
        "failure_rate_by_stage": {
            stage: _rate(sum(stage in row.get("stage_failures", []) for row in rows), len(rows))
            for stage in (
                "generation", "integration", "rag", "generation_persistence",
                "verification", "verification_persistence",
            )
        },
        "per_domain": (
            {
                domain: _aggregate_examples(group, k_values, include_per_domain=False)
                for domain, group in sorted(domain_groups.items())
            }
            if include_per_domain
            else {}
        ),
    }


def _latency_summary(values: Sequence[Any]) -> dict[str, Any]:
    samples = sorted(float(value) for value in values if isinstance(value, (int, float)))
    if not samples:
        return {"mean_ms": None, "p50_ms": None, "p95_ms": None, "sample_count": 0}
    p95_index = min(len(samples) - 1, max(0, int(0.95 * len(samples) + 0.999) - 1))
    return {
        "mean_ms": round(statistics.mean(samples), 3),
        "p50_ms": round(statistics.median(samples), 3),
        "p95_ms": round(samples[p95_index], 3),
        "sample_count": len(samples),
    }


def _package_version(distribution: str) -> Optional[str]:
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return None


def run_system_evaluation(
    dataset_path: str | Path,
    *,
    orchestrator: Any,
    generation_repository: Any,
    integration_repository: Any,
    verification_service: Optional[Any] = None,
    nli_provider: Optional[Any] = None,
    semantic_consistency: bool = False,
    allow_deterministic_nli_fallback: bool = False,
    k_values: Sequence[int] = (1, 3, 5),
    seed: int = 0,
    configuration: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """Run fixed examples through generation, RAG, PS2, and persistence.

    ``orchestrator`` must expose the production ``orchestrate_generation``
    interface and its internal ``last_integration_records`` handoff.
    ``GenerationRepository`` and ``GenerationIntegrationRepository`` should
    share an isolated SQLAlchemy session. Optional NLI is injected explicitly.
    """

    dataset = load_system_evaluation_dataset(dataset_path)
    if not k_values or any(isinstance(k, bool) or not isinstance(k, int) or k <= 0 for k in k_values):
        raise ValueError("k_values must contain positive integers.")
    selected_k = list(dict.fromkeys(k_values))
    rows: list[dict[str, Any]] = []
    objective_validator = DefaultLearningObjectiveConsistencyValidator()
    difficulty_validator = DefaultDifficultyEquivalenceValidator()
    original_context_provider = getattr(orchestrator, "knowledge_provider", None)
    resolved_verifier = verification_service
    resolved_nli_provider = nli_provider
    if semantic_consistency and resolved_nli_provider is None:
        resolved_nli_provider = get_nli_provider(
            allow_deterministic_fallback=allow_deterministic_nli_fallback
        )

    for example in dataset["examples"]:
        case_started = time.perf_counter()
        timing: dict[str, float] = {}
        stage_failures: list[str] = []
        row: dict[str, Any] = {
            "example_id": example["id"],
            "domain": example["domain"],
            "expected_verification_outcome": example["expected_verification_outcome"],
            "generation_status": "failed",
            "retrieval_status": "not_observed",
            "stage_failures": stage_failures,
            "claims": [],
            "nli": (
                _nli_metrics(None, [])
                if not semantic_consistency
                else {
                    "status": "enabled_no_attempts",
                    "availability_rate": None,
                    "deterministic_agreement_rate": None,
                    "failure_rate": None,
                    "attempt_count": 0,
                    "available_count": 0,
                    "failed_count": 0,
                }
            ),
            "latency": {},
        }
        current_stage = "generation"
        timed_provider = None
        try:
            if original_context_provider is not None:
                timed_provider = _TimedKnowledgeProvider(original_context_provider, timing)
                orchestrator.knowledge_provider = timed_provider

            generation_started = time.perf_counter()
            response, generation_metrics, review_items = orchestrator.orchestrate_generation(
                GenerationRequest(
                    seed_question=example["seed_content"],
                    domain=example["domain"],
                    count=1,
                    target_difficulty=example.get("target_difficulty"),
                )
            )
            timing["generation_pipeline_ms"] = (time.perf_counter() - generation_started) * 1000
            timing["ps8_generation_ms"] = max(
                0.0,
                timing["generation_pipeline_ms"] - timing.get("rag_context_ms", 0.0),
            )
            row["generated_count"] = int(generation_metrics.generated_count)
            row["accepted_count"] = int(generation_metrics.accepted_count)
            row["rejected_count"] = int(generation_metrics.rejected_count)
            row["generation_status"] = "completed" if response.variations else "no_candidate"
            current_stage = "integration"
            if not response.variations:
                stage_failures.append("generation")
                row["error"] = "Generation returned no selected candidate."
                continue

            output = response.variations[0]
            records = list(getattr(orchestrator, "last_integration_records", []) or [])
            record = next(
                (
                    candidate
                    for candidate in records
                    if candidate.question == output.question and candidate.answer_key == output.answer_key
                ),
                None,
            )
            if record is None:
                stage_failures.append("integration")
                row["generation_status"] = "integration_record_missing"
                row["error"] = "The selected response candidate had no matching GenerationIntegrationRecord."
                continue

            row["retrieval_status"] = record.provenance_status
            row["retrieval_error"] = record.retrieval_error
            row["candidate_id"] = record.candidate_id
            row["generation_run_id"] = record.generation_run_id
            evidence = list(record.retrieved_evidence)
            retrieval = _retrieval_summary(
                example, evidence, selected_k, record.provenance_status
            )
            row["retrieval"] = {
                "ranking_metrics": retrieval["ranking_metrics"],
                "ranking_metrics_error": retrieval["ranking_metrics_error"],
                "retrieved_ids": retrieval["retrieved_ids"],
                "evidence_coverage_rate": retrieval["evidence_coverage"]["value"],
                "evidence_coverage": retrieval["evidence_coverage"],
                "context_precision_score": retrieval["context_precision"].get("score"),
                "context_precision": retrieval["context_precision"],
                "context_recall_score": retrieval["context_recall"].get("score"),
                "context_recall": retrieval["context_recall"],
            }
            metadata_completeness = _metadata_completeness(example, evidence)
            required_ids = set(example["expected_evidence"].get("required_chunk_ids", []))
            actual_ids = set(retrieval["retrieved_ids"])
            row["provenance"] = {
                "candidate_generation_linked": None,
                "evidence_preserved": None,
                "source_metadata_completeness": metadata_completeness.get("value"),
                "verification_linked": None,
                "persistence_success": None,
                "metadata": metadata_completeness,
            }

            objective_compliance = objective_validator.validate_objective(
                seed_question_text=example.get("learning_objective") or example["seed_content"],
                candidate_text=output.question,
                domain=example["domain"],
            )
            target_difficulty = example.get("target_difficulty")
            difficulty_compliance = None
            if target_difficulty is not None:
                difficulty_compliance = difficulty_validator.validate_equivalence(
                    DifficultyScore(score=float(target_difficulty)),
                    DifficultyScore(score=float(output.difficulty)),
                )
            characteristics = _question_characteristics(
                output.question,
                example["expected_question_characteristics"],
            )
            correctness = answer_correctness(output.answer_key, example.get("reference_answer"))
            relevance = answer_relevance(output.question, output.answer_key)
            row["ps8"] = {
                "question": output.question,
                "answer_key": output.answer_key,
                "reference_answer": example.get("reference_answer"),
                "answer_key_correctness": correctness.get("score"),
                "answer_correctness_details": correctness,
                "answer_relevance": relevance,
                "answer_relevance_score": relevance.get("score"),
                "question_characteristics_compliance": characteristics.get("score"),
                "question_characteristics": characteristics,
                "learning_objective_compliance": float(objective_compliance),
                "difficulty_compliance": float(difficulty_compliance) if difficulty_compliance is not None else None,
                "candidate_difficulty": float(output.difficulty),
                "target_difficulty": target_difficulty,
                "acceptance_rate": _rate(int(generation_metrics.accepted_count), int(generation_metrics.generated_count)),
            }

            persistence_started = time.perf_counter()
            current_stage = "generation_persistence"
            try:
                generation_repository.save_run(
                    request=GenerationRequest(
                        seed_question=example["seed_content"],
                        domain=example["domain"],
                        count=1,
                        target_difficulty=target_difficulty,
                    ),
                    response=response,
                    metrics=generation_metrics,
                    reviews=review_items,
                    integration_records=records,
                )
            except Exception:
                stage_failures.append("generation_persistence")
                row["provenance"]["persistence_success"] = False
                raise
            timing["generation_persistence_ms"] = (time.perf_counter() - persistence_started) * 1000
            persisted = integration_repository.get(record.generation_run_id, record.candidate_id)
            if not persisted:
                row["provenance"]["persistence_success"] = False
                raise RuntimeError("Generation integration record was not readable after save_run.")
            row["provenance"]["candidate_generation_linked"] = (
                persisted["generation_run_id"] == record.generation_run_id
                and persisted["candidate_id"] == record.candidate_id
            )
            row["provenance"]["evidence_preserved"] = persisted["retrieved_evidence"] == evidence
            row["provenance"]["persistence_success"] = bool(
                row["provenance"]["candidate_generation_linked"]
                and row["provenance"]["evidence_preserved"]
            )

            if resolved_verifier is None:
                from apps.verification.service import VerificationService
                resolved_verifier = VerificationService()
            timed_verifier = _TimedVerificationService(resolved_verifier, timing)
            timed_repository = _TimedIntegrationRepository(integration_repository, timing)
            timed_nli_provider = (
                _TimedNLIProvider(resolved_nli_provider, timing)
                if semantic_consistency and resolved_nli_provider is not None
                else None
            )
            evaluation_metrics = {
                "retrieval": retrieval["ranking_metrics"],
                "evidence_coverage": retrieval["evidence_coverage"],
                "context_precision": retrieval["context_precision"],
                "context_recall": retrieval["context_recall"],
                "answer_correctness": correctness,
            }
            verification_started = time.perf_counter()
            current_stage = "verification"
            verification_result = CandidateVerificationService(
                verification_service=timed_verifier,
                persistence_repository=timed_repository,
            ).verify_candidate(
                GenerationIntegrationRecord.model_validate(persisted),
                semantic_consistency=semantic_consistency,
                nli_provider=timed_nli_provider,
                allow_deterministic_nli_fallback=allow_deterministic_nli_fallback,
                evaluation_metrics=evaluation_metrics,
            )
            timing["verification_workflow_ms"] = (time.perf_counter() - verification_started) * 1000
            current_stage = "verification_persistence"
            loaded = integration_repository.get(record.generation_run_id, record.candidate_id)
            if loaded is None:
                raise RuntimeError("Integration record disappeared after verification persistence.")
            # The persistence serializer intentionally keeps a compact legacy
            # report and omits source/citation detail. Use the live PS2 report
            # for those metrics, while using the reloaded row for durability.
            report = verification_result.verification or loaded.get("verification") or {}
            claims = report.get("claims", []) if isinstance(report, Mapping) else []
            row["claims"] = claims
            row["verification_status"] = verification_result.status
            row["verification_run_id"] = loaded.get("verification_run_id")
            row["verification_outcome_match"] = bool(claims) and all(
                claim.get("status") == example["expected_verification_outcome"]
                for claim in claims
            )
            row["ps2"] = _verification_rates(claims)
            reliability = report.get("reliability") if isinstance(report, Mapping) else None
            row["ps2"]["reliability_score"] = (
                reliability.get("score") if isinstance(reliability, Mapping) else None
            )
            row["ps2"]["reliability_status"] = (
                reliability.get("status") if isinstance(reliability, Mapping) else None
            )
            semantic_report = (
                report.get("semantic_consistency")
                if isinstance(report, Mapping)
                else None
            ) or loaded.get("semantic_nli")
            row["nli"] = _nli_metrics(semantic_report, claims)
            row["nli_details"] = semantic_report
            row["provenance"]["verification_linked"] = bool(
                loaded.get("verification_run_id")
                and loaded.get("verification", {}).get("id") == loaded.get("verification_run_id")
            )
            row["provenance"]["persistence_success"] = bool(
                row["provenance"]["persistence_success"]
                and row["provenance"]["verification_linked"]
            )
            if verification_result.status in {"verification_failed", "persistence_failed"}:
                stage = "verification" if verification_result.status == "verification_failed" else "verification_persistence"
                stage_failures.append(stage)
                row["error"] = verification_result.error
            if verification_result.status == "missing_evidence":
                row["evidence_warning"] = (
                    "Candidate had no retrieved evidence; PS2 did not treat absence as support."
                )
            if row["retrieval_status"] == "failed":
                stage_failures.append("rag")
            row["persisted_evaluation_metrics"] = loaded.get("evaluation_metrics")
            row["workflow_status"] = (
                "complete"
                if not stage_failures
                and verification_result.status not in {"verification_failed", "persistence_failed"}
                and row["provenance"]["verification_linked"]
                else "partial"
            )
        except Exception as exc:
            if current_stage not in stage_failures:
                stage_failures.append(current_stage)
            if current_stage == "generation":
                row["generation_status"] = "failed"
            row["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            if timed_provider is not None:
                orchestrator.knowledge_provider = original_context_provider
            row["latency"].update({key: round(value, 3) for key, value in timing.items()})
            row["latency"]["end_to_end_ms"] = round((time.perf_counter() - case_started) * 1000, 3)
            rows.append(row)

    aggregate = _aggregate_examples(rows, selected_k)
    examples_by_domain = Counter(example["domain"] for example in dataset["examples"])
    for domain in dataset["domains"]:
        aggregate["per_domain"].setdefault(
            domain,
            {"example_count": examples_by_domain[domain], "generation_success_rate": 0.0},
        )

    report_configuration = {
        "seed": seed,
        "seed_policy": (
            "The runner records the requested seed. Provider-specific sampling must be configured "
            "by the injected provider; mock providers used in tests are deterministic."
        ),
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "processor": platform.processor() or None,
            "cpu_count": os.cpu_count(),
            "torch_version": _package_version("torch"),
            "transformers_version": _package_version("transformers"),
        },
        "k_values": selected_k,
        "semantic_consistency_enabled": semantic_consistency,
        "allow_deterministic_nli_fallback": allow_deterministic_nli_fallback,
        "providers": {
            "llm": type(getattr(getattr(orchestrator, "generator", None), "llm_provider", None)).__name__
            if getattr(getattr(orchestrator, "generator", None), "llm_provider", None) is not None
            else type(getattr(orchestrator, "generator", None)).__name__,
            "embedding": type(getattr(orchestrator, "embedding_provider", None)).__name__,
            "retriever": type(getattr(original_context_provider, "retriever", None)).__name__,
            "nli": type(resolved_nli_provider).__name__ if resolved_nli_provider is not None else None,
        },
        "nli_model": getattr(resolved_nli_provider, "model_name", None),
        "nli_revision": getattr(resolved_nli_provider, "revision", None),
        "nli_local_files_only": getattr(resolved_nli_provider, "local_files_only", None),
        "nli_revision_status": (
            "reported"
            if getattr(resolved_nli_provider, "revision", None) is not None
            else "not_exposed_by_provider"
            if getattr(resolved_nli_provider, "model_name", None) is not None
            else "not_applicable"
        ),
        **dict(configuration or {}),
    }
    failed_count = sum(bool(row["stage_failures"]) for row in rows)
    return {
        "status": "complete" if failed_count == 0 else "partial",
        "dataset": {
            "id": dataset["dataset_id"],
            "version": dataset["version"],
            "path": dataset["path"],
            "example_count": len(dataset["examples"]),
            "per_domain_count": dict(sorted(examples_by_domain.items())),
            "domains": dataset["domains"],
            "description": dataset["description"],
            "tuning_policy": "Evaluation examples and thresholds are fixed; this runner does not tune system thresholds.",
        },
        "configuration": report_configuration,
        "summary": aggregate,
        "failed_example_count": failed_count,
        "skipped_example_count": 0,
        "examples": rows,
        "limitations": [
            "Answer relevance, context precision, context recall, and source completeness include deterministic heuristics.",
            "NLI agreement is not factual truth, and model scores are not calibrated probabilities.",
            "Reference answers are evaluation labels and are never passed into generation or candidate verification.",
            "A list-only retriever that swallows its own exception may still report an ambiguous empty result.",
            "The first measured NLI provider call can include lazy model loading; call latency is not pure forward-pass latency.",
        ],
    }


__all__ = [
    "SYSTEM_EVALUATION_VERSION",
    "load_system_evaluation_dataset",
    "run_system_evaluation",
]
