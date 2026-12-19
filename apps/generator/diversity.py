"""Deterministic diversity classification for candidate questions."""

import re
from difflib import SequenceMatcher
from typing import Any


def classify_diversity(candidate: str, existing: list[dict[str, Any]]) -> dict[str, Any]:
    text = " ".join(str(candidate).casefold().split())
    numbers = set(re.findall(r"[-+]?\d+(?:\.\d+)?", text))
    best = None
    for item in existing:
        other = " ".join(str(item.get("question", "")).casefold().split())
        score = SequenceMatcher(None, text, other, autojunk=False).ratio()
        if best is None or score > best["similarity"]:
            best = {"id": item.get("id"), "similarity": score, "numbers": set(re.findall(r"[-+]?\d+(?:\.\d+)?", other)), "question": other}
    if not best:
        return {"classification": "pedagogically_distinct", "similarity": 0.0, "related_candidate_ids": [], "reason": "No comparable candidate exists."}
    if text == best["question"]:
        category = "exact_duplicate"
    elif best["similarity"] >= 0.88:
        category = "near_duplicate"
    elif best["similarity"] >= 0.65 and numbers != best["numbers"]:
        category = "same_structure_different_numbers"
    elif best["similarity"] >= 0.55:
        category = "same_concept_different_scenario"
    else:
        category = "pedagogically_distinct"
    return {"classification": category, "similarity": round(best["similarity"], 4), "related_candidate_ids": [best["id"]] if best["id"] else [], "reason": f"Compared with highest lexical-structural similarity candidate ({best['similarity']:.3f})."}
