"""ML6-inspired retrieval benchmark runner for AMYPO.

The runner uses AMYPO's existing ``Retriever.retrieve`` contract and keeps
metric calculations in :mod:`retrieval_metrics`.  A benchmark report marked
``unavailable`` contains no fabricated scores when the configured retrieval
provider, Chroma store, or embedding service cannot be initialized.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from .retrieval_metrics import evaluate_query


class RetrievalBenchmarkUnavailable(RuntimeError):
    """Raised when configured retrieval infrastructure cannot be used."""


def load_retrieval_benchmark(path: str | Path) -> list[dict[str, Any]]:
    """Load and validate a retrieval benchmark dataset.

    The JSON document must contain ``{"version": 1, "queries": [...]}``.
    Each query requires ``id``, ``query``, ``domain``, ``relevant_ids`` and a
    ``relevance`` mapping.  Every relevant ID must have a positive relevance
    label.  Retrieved IDs absent from that mapping are non-relevant by the
    metric's explicit zero-label policy and are reported by the runner.
    """

    benchmark_path = Path(path)
    try:
        payload = json.loads(benchmark_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"Retrieval benchmark does not exist: {benchmark_path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Retrieval benchmark is not valid JSON: {exc}") from exc

    if not isinstance(payload, Mapping) or payload.get("version") != 1:
        raise ValueError("Retrieval benchmark must be an object with version=1.")
    queries = payload.get("queries")
    if not isinstance(queries, list) or not queries:
        raise ValueError("Retrieval benchmark must contain a non-empty queries list.")

    validated: list[dict[str, Any]] = []
    seen_query_ids: set[str] = set()
    for index, query in enumerate(queries):
        if not isinstance(query, Mapping):
            raise ValueError(f"Benchmark query {index} must be an object.")
        required = ("id", "query", "domain", "relevant_ids", "relevance")
        missing = [field for field in required if field not in query]
        if missing:
            raise ValueError(
                f"Benchmark query {index} is missing fields: {', '.join(missing)}"
            )

        query_id = query["id"]
        text = query["query"]
        domain = query["domain"]
        relevant_ids = query["relevant_ids"]
        relevance = query["relevance"]
        if any(
            not isinstance(value, str) or not value.strip()
            for value in (query_id, text, domain)
        ):
            raise ValueError(f"Benchmark query {index} has invalid text fields.")
        if query_id in seen_query_ids:
            raise ValueError(f"Duplicate benchmark query ID: {query_id}")
        seen_query_ids.add(query_id)
        if not isinstance(relevant_ids, list):
            raise ValueError(f"Benchmark query {query_id} relevant_ids must be a list.")
        if any(not isinstance(item_id, str) or not item_id.strip() for item_id in relevant_ids):
            raise ValueError(f"Benchmark query {query_id} has invalid relevant IDs.")
        if len(relevant_ids) != len(set(relevant_ids)):
            raise ValueError(f"Benchmark query {query_id} has duplicate relevant IDs.")
        if not isinstance(relevance, Mapping) or not relevance:
            raise ValueError(f"Benchmark query {query_id} needs relevance labels.")
        if any(item_id not in relevance for item_id in relevant_ids):
            raise ValueError(
                f"Benchmark query {query_id} is missing a label for a relevant ID."
            )
        for item_id, value in relevance.items():
            if not isinstance(item_id, str) or not item_id.strip():
                raise ValueError(f"Benchmark query {query_id} has an invalid label ID.")
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
                or value < 0
            ):
                raise ValueError(f"Benchmark query {query_id} has an invalid relevance label.")
        if any(relevance[item_id] <= 0 for item_id in relevant_ids):
            raise ValueError(
                f"Benchmark query {query_id} relevant IDs must have positive labels."
            )

        validated.append(
            {
                "id": query_id,
                "query": text,
                "domain": domain,
                "relevant_ids": list(relevant_ids),
                "relevance": dict(relevance),
            }
        )
    return validated


def _default_retriever():
    """Build the configured AMYPO retriever lazily, preserving import boundaries."""

    try:
        from apps.api.dependencies import _get_knowledge_retriever, get_embedding_provider

        return _get_knowledge_retriever(get_embedding_provider())
    except Exception as exc:
        raise RetrievalBenchmarkUnavailable(
            "Configured AMYPO retrieval infrastructure is unavailable: "
            f"{exc}"
        ) from exc


def _retrieved_ids(results: Sequence[Mapping[str, Any]], query_id: str) -> list[str]:
    ids: list[str] = []
    for index, result in enumerate(results):
        if not isinstance(result, Mapping):
            raise ValueError(f"Retriever result {index} for {query_id} is not an object.")
        item_id = result.get("id")
        if not isinstance(item_id, str) or not item_id.strip():
            raise ValueError(f"Retriever result {index} for {query_id} has no valid id.")
        ids.append(item_id)
    return ids


def run_retrieval_benchmark(
    path: str | Path = "data/retrieval_benchmark.json",
    *,
    retriever: Any | None = None,
    k_values: Sequence[int] = (1, 3, 5),
) -> dict[str, Any]:
    """Run a benchmark through an AMYPO-compatible retriever.

    If no retriever is supplied and the configured provider cannot be started,
    the result is an explicit ``unavailable`` report without metric values.
    ``retriever`` is injectable so tests can run deterministically without
    Ollama, Chroma startup, network access, or external APIs.
    """

    queries = load_retrieval_benchmark(path)
    validated_k = list(dict.fromkeys(k_values))
    if not validated_k:
        raise ValueError("k_values must contain at least one value.")
    for value in validated_k:
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError("k_values must contain positive integers.")

    if retriever is None:
        try:
            retriever = _default_retriever()
        except RetrievalBenchmarkUnavailable as exc:
            return {
                "status": "unavailable",
                "available": False,
                "dataset": str(path),
                "query_count": len(queries),
                "k_values": validated_k,
                "error": str(exc),
                "results": [],
            }

    max_k = max(validated_k)
    rows: list[dict[str, Any]] = []
    for query in queries:
        query_id = query["id"]
        try:
            raw_results = retriever.retrieve(
                query=query["query"],
                top_k=max_k,
                domain=query["domain"],
            )
        except Exception as exc:
            raise RetrievalBenchmarkUnavailable(
                f"Retriever failed for benchmark query {query_id}: {exc}"
            ) from exc
        if not isinstance(raw_results, Sequence) or isinstance(raw_results, (str, bytes)):
            raise ValueError(f"Retriever results for {query_id} must be a sequence.")
        retrieved = _retrieved_ids(raw_results, query_id)
        missing_labels = [
            item_id
            for item_id in retrieved[:max_k]
            if item_id not in query["relevance"]
        ]
        metrics = evaluate_query(
            retrieved,
            query["relevant_ids"],
            query["relevance"],
            validated_k,
            missing_label_policy="zero",
        )
        rows.append(
            {
                "id": query_id,
                "domain": query["domain"],
                "retrieved_ids": retrieved,
                "unlabeled_retrieved_ids": missing_labels,
                "metrics": metrics,
            }
        )

    def averages(items: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
        return {
            str(k): {
                metric: sum(row["metrics"][str(k)][metric] for row in items) / len(items)
                for metric in ("hit_rate", "mrr", "ndcg")
            }
            for k in validated_k
        } if items else {}

    by_domain: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_domain[row["domain"]].append(row)

    return {
        "status": "complete",
        "available": True,
        "dataset": str(path),
        "query_count": len(rows),
        "k_values": validated_k,
        "aggregate": averages(rows),
        "per_domain": {
            domain: {"query_count": len(domain_rows), "metrics": averages(domain_rows)}
            for domain, domain_rows in sorted(by_domain.items())
        },
        "results": rows,
    }


__all__ = [
    "RetrievalBenchmarkUnavailable",
    "load_retrieval_benchmark",
    "run_retrieval_benchmark",
]
