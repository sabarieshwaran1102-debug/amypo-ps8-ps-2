"""Transparent RAG evaluation helpers; unavailable inputs remain unavailable."""

import re
from typing import Any


def _terms(text: str) -> set[str]:
    return {term for term in re.findall(r"[a-zA-Z0-9]+", text.casefold()) if len(term) > 2}


def answer_relevance(question: str, answer: str) -> dict[str, Any]:
    q, a = _terms(question), _terms(answer)
    overlap = len(q & a) / max(1, len(q))
    return {"score": round(overlap, 4), "matched_terms": sorted(q & a), "explanation": "Fraction of meaningful question terms present in the answer; it does not judge truth."}


def context_precision(question: str, passages: list[dict[str, Any]]) -> dict[str, Any]:
    q = _terms(question)
    rows = []
    for item in passages:
        metadata = item.get("metadata") or {} if isinstance(item, dict) else {}
        text = str(metadata.get("text") or item.get("text") or "") if isinstance(item, dict) else ""
        overlap = len(q & _terms(text)) / max(1, len(q))
        rows.append({"id": item.get("id") if isinstance(item, dict) else None, "relevant": overlap >= 0.2, "overlap": round(overlap, 4)})
    return {"score": round(sum(row["relevant"] for row in rows) / max(1, len(rows)), 4), "passages": rows, "explanation": "A passage is relevant when at least 20% of meaningful question terms overlap; this is a deterministic heuristic."}


def context_recall(reference_evidence: list[dict[str, Any]] | None, retrieved: list[dict[str, Any]]) -> dict[str, Any]:
    if not reference_evidence:
        return {"score": None, "available": False, "explanation": "Reference evidence was not supplied."}
    retrieved_text = " ".join(str((item.get("metadata") or {}).get("text") or item.get("text") or "") for item in retrieved)
    covered = sum(bool(_terms(str((item.get("metadata") or {}).get("text") or item.get("text") or "")) & _terms(retrieved_text)) for item in reference_evidence)
    return {"score": round(covered / len(reference_evidence), 4), "available": True, "explanation": "Fraction of reference passages sharing meaningful terms with retrieved context."}


def answer_correctness(answer: str, reference: str | None, tolerance: float = 1e-6) -> dict[str, Any]:
    if reference is None:
        return {"score": None, "available": False, "explanation": "No reference answer was supplied."}
    left = re.findall(r"[-+]?\d+(?:\.\d+)?", answer)
    right = re.findall(r"[-+]?\d+(?:\.\d+)?", reference)
    if left and right:
        try:
            ok = abs(float(left[-1]) - float(right[-1])) <= tolerance
        except ValueError:
            ok = False
    else:
        ok = " ".join(answer.casefold().split()) == " ".join(reference.casefold().split())
    return {"score": float(ok), "available": True, "explanation": "Numeric answers use absolute tolerance; non-numeric answers use normalized exact matching."}
