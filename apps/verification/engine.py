"""Deterministic, evidence-grounded response verification.

This module deliberately avoids presenting embedding similarity or heuristic
scores as calibrated probabilities. Scores are transparent lexical coverage
signals intended for review prioritisation, not proof of truth.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Iterable

_TOKEN_RE = re.compile(r"[a-zA-Z0-9]+(?:[.'/-][a-zA-Z0-9]+)*")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\\s+|\\n+")
_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by",
    "for", "from", "has", "have", "in", "into", "is", "it", "its", "of",
    "on", "or", "that", "the", "their", "this", "to", "was", "were",
    "which", "with", "will", "would", "can", "could", "should", "may",
}


def _tokens(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text or "") if t.lower() not in _STOPWORDS]


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_RE.split(text or "") if len(s.strip()) >= 12]


def _coverage(claim: str, evidence: str) -> float:
    claim_terms = set(_tokens(claim))
    evidence_terms = set(_tokens(evidence))
    if not claim_terms or not evidence_terms:
        return 0.0
    return len(claim_terms & evidence_terms) / len(claim_terms)


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in re.findall(r"(?<![A-Za-z])\\d+(?:\\.\\d+)?", text or "")}


def _source(item: dict[str, Any], index: int) -> dict[str, Any]:
    metadata = item.get("metadata") or {}
    return {
        "source": metadata.get("source") or metadata.get("filename") or metadata.get("file_name") or "Knowledge base",
        "page": metadata.get("page"),
        "section": metadata.get("section") or metadata.get("title"),
        "chunk_id": item.get("id") or metadata.get("chunk_id") or metadata.get("document_id"),
        "score": item.get("score") if isinstance(item.get("score"), (int, float)) else None,
        "text": str(metadata.get("text") or item.get("text") or ""),
        "rank": index + 1,
    }


class VerificationEngine:
    """Assess claims against retrieved passages and optional independent samples."""

    def __init__(self, support_threshold: float = 0.55) -> None:
        if not 0.0 < support_threshold <= 1.0:
            raise ValueError("support_threshold must be between 0 and 1.")
        self.support_threshold = support_threshold

    def verify(
        self,
        response: str,
        evidence: Iterable[dict[str, Any]],
        sampled_responses: list[str] | None = None,
        reference_answer: str | None = None,
    ) -> dict[str, Any]:
        if not response or not response.strip():
            raise ValueError("response cannot be empty.")
        sources = [_source(item, i) for i, item in enumerate(evidence)]
        claims = _sentences(response)
        results = []
        for claim in claims:
            scored = sorted(
                (( _coverage(claim, src["text"]), src) for src in sources if src["text"]),
                key=lambda pair: pair[0], reverse=True,
            )
            best_score, best_source = scored[0] if scored else (0.0, None)
            claim_numbers = _numbers(claim)
            evidence_numbers = _numbers(best_source["text"]) if best_source else set()
            numeric_conflict = bool(claim_numbers and evidence_numbers and not claim_numbers.issubset(evidence_numbers))
            status = "unsupported"
            if best_score >= self.support_threshold and not numeric_conflict:
                status = "supported"
            elif best_score >= self.support_threshold and numeric_conflict:
                status = "possible_contradiction"
            results.append({
                "claim": claim,
                "status": status,
                "evidence_coverage": round(best_score, 4),
                "numeric_conflict": numeric_conflict,
                "best_source": ({k: v for k, v in best_source.items() if k != "text"} if best_source else None),
            })

        supported = sum(c["status"] == "supported" for c in results)
        contradiction = sum(c["status"] == "possible_contradiction" for c in results)
        unsupported = sum(c["status"] == "unsupported" for c in results)
        total = len(results)
        sample_consistency = None
        if sampled_responses:
            sample_claim_sets = [set(_tokens(s)) for s in sampled_responses if s.strip()]
            base = set(_tokens(response))
            if sample_claim_sets and base:
                sample_consistency = round(sum(
                    len(base & terms) / max(1, len(base | terms)) for terms in sample_claim_sets
                ) / len(sample_claim_sets), 4)

        metrics: dict[str, Any] = {
            "claim_count": total,
            "supported_claims": supported,
            "unsupported_claims": unsupported,
            "possible_contradictions": contradiction,
            "evidence_support_rate": round(supported / total, 4) if total else 0.0,
            "context_precision": round(sum(c["evidence_coverage"] >= self.support_threshold for c in results) / total, 4) if total else 0.0,
            "sample_consistency": sample_consistency,
            "reference_answer_available": bool(reference_answer),
        }
        if reference_answer:
            ref_terms = set(_tokens(reference_answer))
            response_terms = set(_tokens(response))
            metrics["reference_term_recall"] = round(len(ref_terms & response_terms) / len(ref_terms), 4) if ref_terms else 0.0
            metrics["reference_term_precision"] = round(len(ref_terms & response_terms) / len(response_terms), 4) if response_terms else 0.0
        return {
            "status": "review_recommended" if unsupported or contradiction else "evidence_aligned",
            "claims": results,
            "sources": [{k: v for k, v in s.items() if k != "text"} for s in sources],
            "metrics": metrics,
            "score_semantics": "Heuristic lexical coverage; not a calibrated probability or proof of factuality.",
        }
