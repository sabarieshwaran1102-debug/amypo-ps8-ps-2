"""Reproducible local NLI benchmark evaluation for AMYPO."""

from __future__ import annotations

import json
import math
import os
import platform
import time
from collections import Counter
from pathlib import Path
from typing import Any, Mapping, Sequence

from .nli_provider import NLIResult, TransformersNLIProvider


LABELS = ("entailment", "contradiction", "neutral")
SUPPORTED_BENCHMARK_VERSIONS = (1, 2)


def load_nli_benchmark(path: str | Path = "data/nli_benchmark.json") -> list[dict[str, str]]:
    """Load and validate the fixed benchmark without changing its labels."""

    benchmark_path = Path(path)
    try:
        payload = json.loads(benchmark_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"NLI benchmark does not exist: {benchmark_path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"NLI benchmark is not valid JSON: {exc}") from exc

    if (
        not isinstance(payload, Mapping)
        or payload.get("version") not in SUPPORTED_BENCHMARK_VERSIONS
    ):
        supported = ", ".join(str(version) for version in SUPPORTED_BENCHMARK_VERSIONS)
        raise ValueError(f"NLI benchmark must be an object with version in ({supported}).")
    examples = payload.get("examples")
    if not isinstance(examples, list) or not 30 <= len(examples) <= 50:
        raise ValueError("NLI benchmark must contain between 30 and 50 examples.")

    seen: set[str] = set()
    validated: list[dict[str, str]] = []
    for index, item in enumerate(examples):
        if not isinstance(item, Mapping):
            raise ValueError(f"NLI benchmark example {index} must be an object.")
        required = ("id", "domain", "category", "label", "premise", "hypothesis")
        missing = [field for field in required if field not in item]
        if missing:
            raise ValueError(
                f"NLI benchmark example {index} is missing: {', '.join(missing)}"
            )
        values = {field: item[field] for field in required}
        if any(not isinstance(value, str) or not value.strip() for value in values.values()):
            raise ValueError(f"NLI benchmark example {index} contains an invalid field.")
        if values["id"] in seen:
            raise ValueError(f"Duplicate NLI benchmark ID: {values['id']}")
        if values["label"] not in LABELS:
            raise ValueError(f"Unsupported NLI benchmark label: {values['label']}")
        seen.add(values["id"])
        validated.append({field: value.strip() for field, value in values.items()})
    return validated


def _empty_metric_rows() -> dict[str, dict[str, float]]:
    return {
        label: {"precision": 0.0, "recall": 0.0, "f1": 0.0}
        for label in LABELS
    }


def _classification_metrics(
    expected: Sequence[str],
    predicted: Sequence[str],
) -> tuple[dict[str, Any], dict[str, dict[str, int]]]:
    if len(expected) != len(predicted) or not expected:
        raise ValueError("Expected and predicted label lists must have equal non-zero length.")
    if any(label not in LABELS for label in expected + predicted):
        raise ValueError("Expected and predicted labels must be standard NLI labels.")

    matrix = {
        actual: {guess: 0 for guess in LABELS}
        for actual in LABELS
    }
    for actual, guess in zip(expected, predicted):
        matrix[actual][guess] += 1

    per_label = _empty_metric_rows()
    for label in LABELS:
        true_positive = matrix[label][label]
        false_positive = sum(matrix[actual][label] for actual in LABELS if actual != label)
        false_negative = sum(matrix[label][guess] for guess in LABELS if guess != label)
        precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
        recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_label[label] = {
            "precision": round(precision, 6),
            "recall": round(recall, 6),
            "f1": round(f1, 6),
        }

    accuracy = sum(actual == guess for actual, guess in zip(expected, predicted)) / len(expected)
    return (
        {
            "accuracy": round(accuracy, 6),
            "macro_precision": round(sum(row["precision"] for row in per_label.values()) / len(LABELS), 6),
            "macro_recall": round(sum(row["recall"] for row in per_label.values()) / len(LABELS), 6),
            "precision": round(sum(row["precision"] for row in per_label.values()) / len(LABELS), 6),
            "recall": round(sum(row["recall"] for row in per_label.values()) / len(LABELS), 6),
            "macro_f1": round(sum(row["f1"] for row in per_label.values()) / len(LABELS), 6),
            "per_label": per_label,
            "confusion_matrix": matrix,
        },
        matrix,
    )


def _environment(provider: Any) -> dict[str, Any]:
    environment: dict[str, Any] = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "provider": getattr(provider, "name", provider.__class__.__name__),
    }
    try:
        import torch

        environment["torch"] = torch.__version__
        environment["device"] = "cuda" if torch.cuda.is_available() else "cpu"
        environment["cuda_available"] = bool(torch.cuda.is_available())
    except Exception as exc:
        environment["torch"] = None
        environment["device"] = "unavailable"
        environment["torch_error"] = str(exc)
    try:
        import transformers

        environment["transformers"] = transformers.__version__
    except Exception as exc:
        environment["transformers"] = None
        environment["transformers_error"] = str(exc)
    return environment


def _cached_revision(model_name: str) -> str | None:
    """Read the local Hugging Face main ref without contacting the network."""

    if os.path.isdir(model_name):
        return None
    cache_root = Path(os.getenv("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
    model_directory = cache_root / ("models--" + model_name.replace("/", "--"))
    ref = model_directory / "refs" / "main"
    if ref.is_file():
        value = ref.read_text(encoding="utf-8").strip()
        return value or None
    return None


def evaluate_nli_examples(
    examples: Sequence[Mapping[str, str]],
    provider: Any,
) -> dict[str, Any]:
    """Evaluate fixed examples with mocked or real provider predictions."""

    rows: list[dict[str, Any]] = []
    failed_examples: list[dict[str, Any]] = []
    expected: list[str] = []
    predicted: list[str] = []
    for example in examples:
        premise = example.get("premise")
        hypothesis = example.get("hypothesis")
        label = example.get("label")
        if not all(isinstance(value, str) and value.strip() for value in (premise, hypothesis, label)):
            raise ValueError("Every NLI example needs non-empty premise, hypothesis and label.")
        started = time.perf_counter()
        latency_ms = (time.perf_counter() - started) * 1000
        try:
            result = provider.predict(premise=premise, hypothesis=hypothesis)
            latency_ms = (time.perf_counter() - started) * 1000
            if isinstance(result, NLIResult):
                serialized = result.to_dict()
            elif isinstance(result, Mapping):
                serialized = dict(result)
            else:
                raise ValueError("NLI provider must return NLIResult or a mapping.")
            if not serialized.get("available", False):
                raise RuntimeError(
                    f"NLI inference unavailable: {serialized.get('error', 'unknown error')}"
                )
            prediction = serialized.get("label")
            if prediction not in LABELS:
                raise ValueError(f"NLI provider returned unsupported label: {prediction}")
            expected.append(label)
            predicted.append(prediction)
            rows.append(
                {
                    "id": example.get("id"),
                    "domain": example.get("domain"),
                    "category": example.get("category"),
                    "expected": label,
                    "predicted": prediction,
                    "score": serialized.get("score"),
                    "latency_ms": round(latency_ms, 3),
                    "correct": prediction == label,
                    "provider": serialized.get("provider"),
                }
            )
        except Exception as exc:
            latency_ms = (time.perf_counter() - started) * 1000
            failed_examples.append(
                {
                    "id": example.get("id"),
                    "domain": example.get("domain"),
                    "category": example.get("category"),
                    "error": f"{type(exc).__name__}: {exc}",
                    "latency_ms": round(latency_ms, 3),
                }
            )

    metrics = _classification_metrics(expected, predicted)[0] if expected else None
    evaluated_count = len(rows)
    failed_count = len(failed_examples)
    status = "complete" if failed_count == 0 else "partial" if evaluated_count else "failed"
    attempted_latencies = [row["latency_ms"] for row in rows] + [
        row["latency_ms"] for row in failed_examples
    ]
    return {
        "count": len(rows),
        "total_count": evaluated_count + failed_count,
        "evaluated_count": evaluated_count,
        "failed_count": failed_count,
        "status": status,
        "available": evaluated_count > 0,
        "metrics": metrics,
        "average_inference_latency_ms": round(
            sum(attempted_latencies) / len(attempted_latencies), 3
        ) if attempted_latencies else 0.0,
        "failed_examples": failed_examples,
        "incorrect_predictions": [row for row in rows if not row["correct"]],
        "results": rows,
        "limitations": [
            "Model scores are uncalibrated NLI confidence scores, not factual-truth probabilities.",
            "This benchmark is a small fixed evaluation set and is not a generalization guarantee.",
            "Failed examples are excluded from metrics and do not receive invented predictions.",
        ],
    }


def run_nli_benchmark(
    path: str | Path = "data/nli_benchmark.json",
    *,
    provider: Any | None = None,
    local_files_only: bool = True,
) -> dict[str, Any]:
    """Run the benchmark with the cached local model and no deterministic fallback."""

    examples = load_nli_benchmark(path)
    selected = provider or TransformersNLIProvider(local_files_only=local_files_only)
    first_load_ms = 0.0
    if hasattr(selected, "_load"):
        started = time.perf_counter()
        loaded = bool(selected._load())
        first_load_ms = (time.perf_counter() - started) * 1000
        if not loaded:
            error = getattr(selected, "_load_error", "NLI model could not be loaded.")
            return {
                "status": "failed",
                "available": False,
                "count": 0,
                "total_count": len(examples),
                "evaluated_count": 0,
                "failed_count": len(examples),
                "model": getattr(selected, "model_name", None),
                "revision": _cached_revision(getattr(selected, "model_name", "")),
                "local_files_only": local_files_only,
                "first_load_latency_ms": round(first_load_ms, 3),
                "error": error,
                "failed_examples": [
                    {
                        "id": example.get("id"),
                        "domain": example.get("domain"),
                        "category": example.get("category"),
                        "error": f"Model load failed: {error}",
                    }
                    for example in examples
                ],
                "results": [],
            }
    report = evaluate_nli_examples(examples, selected)
    report.update(
        {
            "dataset": str(path),
            "model": getattr(selected, "model_name", None),
            "revision": _cached_revision(getattr(selected, "model_name", "")),
            "local_files_only": local_files_only,
            "first_load_latency_ms": round(first_load_ms, 3),
            "environment": _environment(selected),
        }
    )
    return report


__all__ = [
    "LABELS",
    "evaluate_nli_examples",
    "load_nli_benchmark",
    "run_nli_benchmark",
]
