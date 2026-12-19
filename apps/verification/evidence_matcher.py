"""Conservative lexical evidence matching; similarity is not proof."""

import re
from typing import Any


def _terms(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-zA-Z0-9]+", text.lower()) if len(t) > 2}


def match_evidence(claim: str, passages: list[dict[str, Any]]) -> dict[str, Any]:
    claim_terms = _terms(claim)
    ranked = []
    for passage in passages:
        if not isinstance(passage, dict):
            continue
        metadata = passage.get("metadata") or {}
        text = str(metadata.get("text") or passage.get("text") or "")
        if not text.strip() or not claim_terms:
            continue
        overlap = len(claim_terms & _terms(text)) / max(1, len(claim_terms))
        ranked.append({"passage": passage, "overlap": round(overlap, 4)})
    ranked.sort(key=lambda item: item["overlap"], reverse=True)
    best = ranked[0] if ranked else None
    return {"supported": bool(best and best["overlap"] >= 0.35), "best_match": best, "matches": ranked}
