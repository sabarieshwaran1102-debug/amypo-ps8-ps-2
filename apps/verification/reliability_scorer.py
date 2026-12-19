"""Transparent, uncalibrated reliability scoring."""

from typing import Any


DEFAULT_WEIGHTS = {
    "support": 0.35,
    "contradiction": 0.25,
    "citation": 0.15,
    "consistency": 0.15,
    "uncertainty": 0.10,
}


def score_claim(status: str, evidence_available: bool) -> tuple[float, str]:
    if status == "supported":
        return (0.85 if evidence_available else 0.55, "Lexical overlap with retrieved evidence; not a calibrated probability.")
    if status == "contradiction":
        return (0.10, "A deterministic contradiction signal was found.")
    if status == "contradicted":
        return (0.05, "A deterministic contradiction signal was found.")
    if status == "insufficient_evidence":
        return (0.20, "Evidence was supplied but did not adequately support this claim.")
    if status == "unsupported":
        return (0.0, "No supplied evidence supports this claim.")
    return (0.25 if evidence_available else 0.0, "Evidence was insufficient to verify this claim.")


def summarize_claims(claims: list[dict[str, Any]]) -> dict[str, Any]:
    if not claims:
        return {"score": 0.0, "status": "requires_human_review", "reason": "No verifiable claims were extracted."}
    score = sum(item["score"] for item in claims) / len(claims)
    status = "supported" if all(item["status"] == "supported" for item in claims) else "requires_human_review"
    components = decompose_reliability(claims)
    hallucination = round(1.0 - score, 4)
    if any(item["status"] == "contradicted" for item in claims):
        verdict = "misleading"
    elif all(item["status"] == "supported" for item in claims):
        verdict = "trustworthy"
    elif any(item["status"] == "unsupported" for item in claims):
        verdict = "fabricated"
    else:
        verdict = "partially_reliable"
    return {"score": round(score, 4), "confidence": round(score, 4), "hallucination_estimate": hallucination, "verdict": verdict, "status": status, "factual_consistency": components["support"], "contradiction_assessment": components["contradiction_free"], "reason": "Aggregate heuristic score; not a calibrated probability.", "components": components}


def decompose_reliability(claims: list[dict[str, Any]], weights: dict[str, float] | None = None) -> dict[str, Any]:
    """Return transparent components; weights are documented heuristics, not probabilities."""
    weights = weights or DEFAULT_WEIGHTS
    total = max(1, len(claims))
    support = sum(item.get("status") == "supported" for item in claims) / total
    contradiction = sum(item.get("status") == "contradicted" for item in claims) / total
    citation = sum((item.get("citation") or {}).get("valid") is True for item in claims) / total
    uncertain = sum(item.get("status") in {"insufficient_evidence", "requires_human_review", "unsupported"} for item in claims) / total
    consistency = sum(item.get("consistency_agreement", 0.0) for item in claims) / total
    weighted = weights["support"] * support + weights["contradiction"] * (1 - contradiction) + weights["citation"] * citation + weights["consistency"] * consistency + weights["uncertainty"] * (1 - uncertain)
    return {"support": round(support, 4), "contradiction_free": round(1 - contradiction, 4), "citation_validity": round(citation, 4), "independent_consistency": round(consistency, 4), "uncertainty_free": round(1 - uncertain, 4), "weighted_score": round(weighted, 4), "weights": weights, "explanation": "Weighted deterministic indicators; not calibrated correctness probabilities."}
