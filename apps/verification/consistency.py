"""SelfCheck-inspired deterministic and optional semantic consistency analysis."""

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from .claim_extractor import extract_atomic_claims
from .nli_provider import (
    DeterministicNLIProvider,
    FallbackNLIProvider,
    NLIProvider,
    get_nli_provider,
)


def compare_samples(samples: list[str]) -> dict[str, Any]:
    usable = [sample.strip() for sample in samples if isinstance(sample, str) and sample.strip()]
    claim_sets = [extract_atomic_claims(sample) for sample in usable]
    normalized = [Counter(" ".join(claim.text.casefold().split()) for claim in claims) for claims in claim_sets]
    all_claims = sorted({claim for counts in normalized for claim in counts})
    agreements = []
    disagreements = []
    for claim in all_claims:
        present = sum(1 for counts in normalized if claim in counts)
        item = {"claim": claim, "samples_present": present, "sample_count": len(usable), "agreement": round(present / max(1, len(usable)), 4)}
        (agreements if present == len(usable) else disagreements).append(item)
    return {"sample_count": len(usable), "claim_agreement": round(sum(item["agreement"] for item in agreements + disagreements) / max(1, len(agreements) + len(disagreements)), 4), "agreements": agreements, "disagreements": disagreements, "limitations": ["Agreement measures consistency between samples, not factual truth or evidence support."]}


def _comparison_text(item: str | Mapping[str, Any]) -> str:
    if isinstance(item, str):
        return item.strip()
    if isinstance(item, Mapping):
        metadata = item.get("metadata") or {}
        return str(metadata.get("text") or item.get("text") or "").strip()
    return ""


def _comparison_metadata(item: str | Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(item, Mapping):
        return {}
    metadata = item.get("metadata")
    return dict(metadata) if isinstance(metadata, Mapping) else {}


def _semantic_outcome(
    claim: str,
    comparisons: Sequence[str | Mapping[str, Any]],
    provider: NLIProvider,
    *,
    threshold: float,
) -> dict[str, Any]:
    usable = [
        (index, item, _comparison_text(item))
        for index, item in enumerate(comparisons)
        if _comparison_text(item)
    ]
    if not usable:
        return {
            "claim": claim,
            "label": "insufficient_evidence",
            "score": None,
            "samples_evaluated": 0,
            "aggregation": "majority_threshold",
            "threshold": threshold,
            "outcomes": [],
            "limitations": ["No comparison samples were available."],
        }

    outcomes: list[dict[str, Any]] = []
    for index, item, text in usable:
        try:
            prediction = provider.predict(premise=text, hypothesis=claim)
            serialized = prediction.to_dict() if hasattr(prediction, "to_dict") else dict(prediction)
        except Exception as exc:
            serialized = {
                "label": "unavailable",
                "score": None,
                "provider": getattr(provider, "name", provider.__class__.__name__),
                "available": False,
                "error": f"NLI provider failure: {exc}",
            }
        outcomes.append(
            {
                "comparison_index": index,
                "source": _comparison_metadata(item).get("source"),
                "page": _comparison_metadata(item).get("page"),
                "section": _comparison_metadata(item).get("section"),
                **serialized,
            }
        )

    available = [item for item in outcomes if item.get("available")]
    if not available:
        return {
            "claim": claim,
            "label": "unavailable",
            "score": None,
            "samples_evaluated": len(outcomes),
            "aggregation": "majority_threshold",
            "threshold": threshold,
            "outcomes": outcomes,
            "limitations": ["The configured NLI model/provider was unavailable or failed."],
        }

    labels = Counter(item.get("label") for item in available)
    total = len(available)
    entailment_fraction = labels.get("entailment", 0) / total
    contradiction_fraction = labels.get("contradiction", 0) / total
    if entailment_fraction >= threshold:
        label = "entailment"
        score = entailment_fraction
    elif contradiction_fraction >= threshold:
        label = "contradiction"
        score = contradiction_fraction
    else:
        label = "neutral"
        score = max(entailment_fraction, contradiction_fraction)

    return {
        "claim": claim,
        "label": label,
        "score": round(score, 4),
        "samples_evaluated": len(outcomes),
        "available_samples": total,
        "aggregation": "majority_threshold",
        "threshold": threshold,
        "label_counts": dict(labels),
        "outcomes": outcomes,
        "limitations": [
            "Semantic agreement is not factual correctness or evidence support.",
            "NLI scores are uncalibrated model/fallback scores, not truth probabilities.",
        ],
    }


def evaluate_claim_semantics(
    claim: str,
    comparisons: Sequence[str | Mapping[str, Any]],
    *,
    provider: NLIProvider | None = None,
    threshold: float = 0.5,
    allow_deterministic_fallback: bool = True,
) -> dict[str, Any]:
    """Compare one claim with samples or evidence passages using optional NLI."""

    if not isinstance(claim, str) or not claim.strip():
        return {
            "claim": claim,
            "label": "insufficient_evidence",
            "score": None,
            "samples_evaluated": 0,
            "aggregation": "majority_threshold",
            "threshold": threshold,
            "outcomes": [],
            "limitations": ["The claim was empty or malformed."],
        }
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0.5 <= float(threshold) <= 1:
        raise ValueError("threshold must be between 0.5 and 1.0.")
    if isinstance(comparisons, (str, bytes)):
        raise TypeError("comparisons must be a collection of samples or evidence objects.")
    selected_provider = provider or get_nli_provider(
        allow_deterministic_fallback=allow_deterministic_fallback
    )
    if allow_deterministic_fallback and not isinstance(
        selected_provider,
        (FallbackNLIProvider, DeterministicNLIProvider),
    ):
        selected_provider = FallbackNLIProvider(
            selected_provider,
            DeterministicNLIProvider(),
        )
    return _semantic_outcome(
        claim.strip(),
        comparisons,
        selected_provider,
        threshold=float(threshold),
    )


def compare_samples_semantic(
    samples: Sequence[str],
    *,
    provider: NLIProvider | None = None,
    threshold: float = 0.5,
    allow_deterministic_fallback: bool = True,
) -> dict[str, Any]:
    """Run claim-level semantic consistency across independently supplied samples.

    The first sample containing each normalized claim is used as the claim
    source; the remaining samples are comparison passages.  This makes the
    individual NLI outcomes auditable while keeping the existing lexical
    ``compare_samples`` response unchanged unless this function is requested.
    """

    if isinstance(samples, (str, bytes)):
        raise TypeError("samples must be a collection of strings.")
    usable: list[str] = []
    invalid_count = 0
    for sample in samples:
        if isinstance(sample, str) and sample.strip():
            usable.append(sample.strip())
        else:
            invalid_count += 1
    if len(usable) < 2:
        return {
            "status": "insufficient_evidence",
            "sample_count": len(usable),
            "invalid_sample_count": invalid_count,
            "samples_evaluated": 0,
            "aggregation": {"method": "majority_threshold", "threshold": threshold},
            "claim_results": [],
            "limitations": ["At least two usable samples are required for semantic comparison."],
        }

    claims_by_key: dict[str, tuple[int, str]] = {}
    for sample_index, sample in enumerate(usable):
        for claim in extract_atomic_claims(sample):
            key = " ".join(claim.text.casefold().split())
            claims_by_key.setdefault(key, (sample_index, claim.text))

    if not claims_by_key:
        return {
            "status": "insufficient_evidence",
            "sample_count": len(usable),
            "invalid_sample_count": invalid_count,
            "samples_evaluated": 0,
            "aggregation": {"method": "majority_threshold", "threshold": threshold},
            "claim_results": [],
            "limitations": ["No atomic claims could be extracted from the samples."],
        }

    selected_provider = provider or get_nli_provider(
        allow_deterministic_fallback=allow_deterministic_fallback
    )
    claim_results = []
    for source_index, claim in claims_by_key.values():
        comparisons = [
            sample
            for index, sample in enumerate(usable)
            if index != source_index
        ]
        result = evaluate_claim_semantics(
            claim,
            comparisons,
            provider=selected_provider,
            threshold=threshold,
            allow_deterministic_fallback=allow_deterministic_fallback,
        )
        result["source_sample_index"] = source_index
        claim_results.append(result)

    available_count = sum(
        1 for result in claim_results if result["label"] not in {"unavailable", "insufficient_evidence"}
    )
    labels = Counter(result["label"] for result in claim_results)
    if available_count == 0:
        status = "unavailable"
    else:
        status = "available"
    return {
        "status": status,
        "sample_count": len(usable),
        "invalid_sample_count": invalid_count,
        "samples_evaluated": len(usable),
        "aggregation": {"method": "majority_threshold", "threshold": float(threshold)},
        "provider": getattr(selected_provider, "name", selected_provider.__class__.__name__),
        "label_counts": dict(labels),
        "claim_results": claim_results,
        "limitations": [
            "Semantic agreement measures consistency between samples, not factual truth or evidence support.",
            "NLI scores and deterministic fallback scores are uncalibrated.",
        ],
    }
