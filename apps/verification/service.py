"""Evidence-grounded answer verification with explicit uncertainty."""

from typing import Any, Optional

from .claim_extractor import extract_claims
from .claim_extractor import extract_atomic_claims
from .citation_validator import validate_citations
from .contradiction_detector import detect_contradictions
from .evidence_matcher import match_evidence
from .reliability_scorer import score_claim, summarize_claims
from .source_registry import SourceRegistry
from .consistency import evaluate_claim_semantics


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
            source_id = metadata.get("source") if best else None
            source_status = source_registry.validate(source_id, metadata.get("page"), metadata.get("section")) if source_id else {"valid": False, "status": "missing_source"}
            if best and citation.get("valid") is False:
                source_status = {**source_status, "valid": False, "status": "invalid_citation"}
            claim_result = {"id": atomic.id, "claim": claim, "status": status, "score": score, "reason": reason, "atomic": atomic.to_dict(), "contradictions": contradictions, "citation": citation, "source_status": source_status, "evidence": {"source": source_id, "page": metadata.get("page"), "section": metadata.get("section"), "chunk_id": metadata.get("chunk_id") or passage.get("id")} if best else None}
            if semantic_consistency:
                claim_result["semantic_consistency"] = evaluate_claim_semantics(
                    claim,
                    semantic_inputs or [],
                    provider=nli_provider,
                    allow_deterministic_fallback=allow_deterministic_nli_fallback,
                )
            results.append(claim_result)
        flagged = [item for item in results if item["status"] != "supported"]
        report = {"question": question, "answer": answer, "domain": domain, "claims": results, "flagged_claims": flagged, "evidence_count": len(passages), "reliability": summarize_claims(results), "limitations": ["Scores are deterministic heuristics, not calibrated probabilities."] if passages else ["No evidence was available; claims require human review."]}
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
