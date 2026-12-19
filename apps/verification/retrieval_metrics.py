"""Deterministic information-retrieval metrics for AMYPO benchmarks.

The functions in this module deliberately do not depend on a vector store,
embedding provider, or language model.  They operate on an ordered list of
retrieved IDs and benchmark relevance labels so retrieval effectiveness can be
tested independently from retrieval infrastructure.

Behavioral rules:

* ``k`` must be a positive integer.  Values larger than the result list are
  valid and use the available results.
* Retrieved IDs must be non-empty strings and must not repeat.  Duplicate IDs
  make rank-based metrics ambiguous, so they raise ``ValueError`` rather than
  being silently deduplicated.
* An empty result list or empty relevance set has score zero.
* NDCG treats a retrieved ID absent from ``relevance_labels`` as relevance zero
  by default.  Callers that require complete labels can pass
  ``missing_label_policy="error"``.  The benchmark runner records such
  unlabeled IDs explicitly when using the default zero policy.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping, Sequence
from typing import Any


def _validate_k(k: int) -> int:
    if isinstance(k, bool) or not isinstance(k, int) or k <= 0:
        raise ValueError("k must be a positive integer.")
    return k


def _validated_retrieved_ids(retrieved_ids: Sequence[str]) -> list[str]:
    if isinstance(retrieved_ids, (str, bytes)):
        raise TypeError("retrieved_ids must be a sequence of IDs, not a string.")

    ids = list(retrieved_ids)
    for item_id in ids:
        if not isinstance(item_id, str) or not item_id.strip():
            raise ValueError("Retrieved IDs must be non-empty strings.")
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate retrieved IDs are not allowed.")
    return ids


def _validated_relevant_ids(relevant_ids: Collection[str]) -> set[str]:
    if isinstance(relevant_ids, (str, bytes)):
        raise TypeError("relevant_ids must be a collection of IDs, not a string.")

    ids = list(relevant_ids)
    for item_id in ids:
        if not isinstance(item_id, str) or not item_id.strip():
            raise ValueError("Relevant IDs must be non-empty strings.")
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate relevant IDs are not allowed.")
    return set(ids)


def _validated_relevance_labels(
    relevance_labels: Mapping[str, int | float],
) -> dict[str, float]:
    if not isinstance(relevance_labels, Mapping):
        raise TypeError("relevance_labels must be a mapping of ID to relevance.")

    labels: dict[str, float] = {}
    for item_id, relevance in relevance_labels.items():
        if not isinstance(item_id, str) or not item_id.strip():
            raise ValueError("Relevance-label IDs must be non-empty strings.")
        if isinstance(relevance, bool) or not isinstance(relevance, (int, float)):
            raise ValueError(f"Relevance for {item_id!r} must be numeric.")
        value = float(relevance)
        if not math.isfinite(value) or value < 0:
            raise ValueError(
                f"Relevance for {item_id!r} must be finite and non-negative."
            )
        labels[item_id] = value
    return labels


def hit_rate_at_k(
    retrieved_ids: Sequence[str],
    relevant_ids: Collection[str],
    k: int,
) -> float:
    """Return 1.0 when any relevant ID occurs in the first ``k`` results."""

    limit = _validate_k(k)
    retrieved = _validated_retrieved_ids(retrieved_ids)
    relevant = _validated_relevant_ids(relevant_ids)
    if not retrieved or not relevant:
        return 0.0
    return float(bool(set(retrieved[:limit]) & relevant))


def mean_reciprocal_rank_at_k(
    retrieved_ids: Sequence[str],
    relevant_ids: Collection[str],
    k: int,
) -> float:
    """Return the reciprocal rank of the first relevant result within ``k``."""

    limit = _validate_k(k)
    retrieved = _validated_retrieved_ids(retrieved_ids)
    relevant = _validated_relevant_ids(relevant_ids)
    if not retrieved or not relevant:
        return 0.0

    for rank, item_id in enumerate(retrieved[:limit], start=1):
        if item_id in relevant:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(
    retrieved_ids: Sequence[str],
    relevance_labels: Mapping[str, int | float],
    k: int,
    *,
    missing_label_policy: str = "zero",
) -> float:
    """Return normalized discounted cumulative gain at ``k``.

    Relevance gain is ``2 ** relevance - 1`` and rank discount is
    ``log2(rank + 1)``.  The ideal ranking sorts all supplied labels in
    descending order and uses its first ``k`` entries.  With the default
    ``missing_label_policy="zero"``, an unlabelled retrieved ID is explicitly
    treated as non-relevant; ``"error"`` raises instead.
    """

    limit = _validate_k(k)
    retrieved = _validated_retrieved_ids(retrieved_ids)
    labels = _validated_relevance_labels(relevance_labels)
    if missing_label_policy not in {"zero", "error"}:
        raise ValueError("missing_label_policy must be 'zero' or 'error'.")
    if missing_label_policy == "error":
        missing = [item_id for item_id in retrieved[:limit] if item_id not in labels]
        if missing:
            raise ValueError(
                "Missing relevance labels for retrieved IDs: "
                + ", ".join(missing)
            )
    if not retrieved or not labels or not any(value > 0 for value in labels.values()):
        return 0.0

    def gain(value: float) -> float:
        return (2.0**value) - 1.0

    def dcg(values: Sequence[float]) -> float:
        return sum(
            gain(value) / math.log2(rank + 2)
            for rank, value in enumerate(values)
        )

    observed = [labels.get(item_id, 0.0) for item_id in retrieved[:limit]]
    ideal = sorted(labels.values(), reverse=True)[:limit]
    ideal_dcg = dcg(ideal)
    if ideal_dcg == 0.0:
        return 0.0
    return dcg(observed) / ideal_dcg


def evaluate_query(
    retrieved_ids: Sequence[str],
    relevant_ids: Collection[str],
    relevance_labels: Mapping[str, int | float],
    k_values: Collection[int],
    *,
    missing_label_policy: str = "zero",
) -> dict[str, dict[str, float]]:
    """Calculate all three metrics for one query at each requested K."""

    if isinstance(k_values, (str, bytes)) or not k_values:
        raise ValueError("k_values must contain at least one positive integer.")
    # Validate once so an invalid K fails before any partial report is built.
    unique_k_values = list(dict.fromkeys(_validate_k(k) for k in k_values))
    return {
        str(k): {
            "hit_rate": hit_rate_at_k(retrieved_ids, relevant_ids, k),
            "mrr": mean_reciprocal_rank_at_k(retrieved_ids, relevant_ids, k),
            "ndcg": ndcg_at_k(
                retrieved_ids,
                relevance_labels,
                k,
                missing_label_policy=missing_label_policy,
            ),
        }
        for k in unique_k_values
    }


__all__ = [
    "evaluate_query",
    "hit_rate_at_k",
    "mean_reciprocal_rank_at_k",
    "ndcg_at_k",
]
