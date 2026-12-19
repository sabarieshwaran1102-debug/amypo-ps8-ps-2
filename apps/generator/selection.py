"""Greedy final-set selection balancing quality and diversity."""

from typing import Any

from .diversity import classify_diversity


def select_diverse(candidates: list[dict[str, Any]], count: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if count <= 0:
        return [], list(candidates)
    valid = [item for item in candidates if item.get("mandatory_valid", True)]
    valid.sort(key=lambda item: float(item.get("score", 0.0)), reverse=True)
    selected: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for item in valid:
        diversity = classify_diversity(item.get("question", ""), selected)
        item["diversity"] = diversity
        # Near-duplicate candidates have already passed the authoritative
        # embedding/lexical duplicate gate upstream. Keep them selectable but
        # expose the classification; only an exact duplicate is excluded here.
        if diversity["classification"] == "exact_duplicate":
            item["exclusion_reason"] = diversity["classification"]
            excluded.append(item)
            continue
        item["selection_order"] = len(selected) + 1
        selected.append(item)
        if len(selected) >= count:
            break
    return selected, excluded
