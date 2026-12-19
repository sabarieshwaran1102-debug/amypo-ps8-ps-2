"""Evidence-grounded answer verification with explicit uncertainty."""

from datetime import datetime, timezone
from typing import Any, Optional

from .claim_extractor import extract_claims
from .claim_extractor import extract_atomic_claims
from .citation_validator import validate_citations
from .contradiction_detector import detect_contradictions
from .evidence_matcher import match_evidence
from .reliability_scorer import score_claim, summarize_claims
from .source_registry import SourceRegistry
from .consistency import evaluate_claim_semantics


def _evidence_excerpt(passage: dict[str, Any]) -> dict[str, Any]:
    metadata = passage.get("metadata") or {}
    text = str(metadata.get("text") or passage.get("text") or "")
    source = metadata.get("source") or metadata.get("source_path")
    return {
        "source": source,
        "title": metadata.get("title") or source,
        "page": metadata.get("page"),
        "section": metadata.get("section"),
        "chunk_id": metadata.get("chunk_id") or passage.get("id"),
        "excerpt": text[:400],
    }


class VerificationService:
    def __init__(self, retriever: Optional[Any] = None):
        self.retriever = retriever

    def verify(
        self,
        question: str,
        answer: str,
        domain: Optional[str] = None,
        evidence: Optional[list[dict[str, Any]]] = None,
        top_k: int = 5,
        comparison_samples: Optional[list[str]] = None,
        semantic_consistency: bool = False,
        nli_provider: Optional[Any] = None,
        allow_deterministic_nli_fallback: bool = True,
    ) -> dict[str, Any]:
        passages = evidence
        if passages is None and self.retriever is not None:
            passages = self.retriever.retrieve(f"{question}\n{answer}", top_k=top_k, domain=domain)
        passages = [
            item for item in (passages or [])
            if isinstance(item, dict)
            and str((item.get("metadata") or {}).get("text") or item.get("text") or "").strip()
        ]
        source_registry = SourceRegistry(passages)
        results = []
        semantic_inputs = comparison_samples if comparison_samples is not None else passages
        verified_at = datetime.now(timezone.utc).isoformat()
        for atomic in extract_atomic_claims(answer):
            claim = atomic.text
            match = match_evidence(claim, passages)
            contradictions = detect_contradictions(atomic.to_dict(), passages)
            citation = validate_citations(atomic.to_dict(), passages)
            if contradictions:
                status = "contradicted"
            elif match["supported"]:
                status = "supported"
            elif not passages:
                status = "unsupported"
            else:
                status = "insufficient_evidence"
            score, reason = score_claim(status, bool(passages))
            best = match.get("best_match")
            passage = (best or {}).get("passage", {})
            metadata = passage.get("metadata") or {}
            source_id = metadata.get("source") or metadata.get("source_path") if best else None
            source_title = (metadata.get("title") or source_id) if best else None
            source_status = source_registry.validate(source_id, metadata.get("page"), metadata.get("section")) if source_id else {"valid": False, "status": "missing_source"}
            if best and citation.get("valid") is False:
                source_status = {**source_status, "valid": False, "status": "invalid_citation"}

            supporting_evidence = []
            if best and match.get("supported"):
                supporting_evidence.append({
                    **_evidence_excerpt(passage),
                    "score": best.get("score"),
                })

            contradicting_evidence = [
                {
                    "source": c.get("source"),
                    "title": c.get("title") or c.get("source"),
                    "page": c.get("page"),
                    "section": c.get("section"),
                    "chunk_id": c.get("chunk_id"),
                    "excerpt": str(c.get("evidence_text") or c.get("excerpt") or "")[:400],
                    "reason": c.get("reason") or "Deterministic contradiction detected.",
                }
                for c in contradictions
            ]

            verification_method = "deterministic"
            claim_result = {
                "id": atomic.id,
                "claim": claim,
                "status": status,
                "score": score,
                "reason": reason,
                "verification_method": verification_method,
                "verified_at": verified_at,
                "source_title": source_title,
                "atomic": atomic.to_dict(),
                "contradictions": contradictions,
                "supporting_evidence": supporting_evidence,
                "contradicting_evidence": contradicting_evidence,
                "citation": citation,
                "source_status": source_status,
                "evidence": (
                    {
                        "source": source_id,
                        "title": source_title,
                        "page": metadata.get("page"),
                        "section": metadata.get("section"),
                        "chunk_id": metadata.get("chunk_id") or passage.get("id"),
                        "excerpt": str(metadata.get("text") or passage.get("text") or "")[:400],
                    }
                    if best else None
                ),
            }
            if semantic_consistency:
                sem = evaluate_claim_semantics(
                    claim,
                    semantic_inputs or [],
                    provider=nli_provider,
                    allow_deterministic_fallback=allow_deterministic_nli_fallback,
                )
                claim_result["semantic_consistency"] = sem
                outcomes = sem.get("outcomes") or [] if isinstance(sem, dict) else []
                providers_used = {
                    str(o.get("provider") or o.get("method") or "")
                    for o in outcomes if isinstance(o, dict) and o.get("available")
                }
                if any("transformer" in p.lower() or "nli" in p.lower() or "deberta" in p.lower() for p in providers_used):
                    claim_result["verification_method"] = "deterministic+nli_model"
                elif providers_used:
                    claim_result["verification_method"] = "deterministic+nli_fallback"
            results.append(claim_result)

        flagged = [item for item in results if item["status"] != "supported"]
        reliability = summarize_claims(results)
        score_note = "Heuristic reliability indicator based on deterministic claim checks (not a statistically calibrated probability of truth)."
        limitations = (
            [score_note]
            if passages
            else ["No evidence was available; claims require human review.", score_note]
        )
        report = {
            "question": question,
            "answer": answer,
            "domain": domain,
            "claims": results,
            "flagged_claims": flagged,
            "evidence_count": len(passages),
            "reliability": reliability,
            # Official PS2 v1.0 response contract aliases (additive)
            "reliability_score": reliability.get("score", 0.0),
            "hallucination_probability": reliability.get("hallucination_estimate", round(1.0 - float(reliability.get("score", 0.0)), 4)),
            "verdict": reliability.get("verdict", "partially_reliable"),
            "flagged_spans": [
                {"text": item["claim"], "reason": item["reason"], "status": item["status"]}
                for item in flagged
            ],
            "score_calibration_note": score_note,
            "verified_at": verified_at,
            "limitations": limitations,
        }
        if semantic_consistency:
            report["semantic_consistency"] = {
                "enabled": True,
                "samples_evaluated": len(semantic_inputs or []),
                "claim_results": [item.get("semantic_consistency") for item in results],
                "limitations": [
                    "Semantic consistency is additive and does not replace deterministic verification.",
                    "Agreement or entailment between samples does not prove factual correctness.",
                ],
            }
        return report
