"""Transparent post-gate candidate ranking for PS8 selection."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RankingWeights:
    objective: float = 0.25
    difficulty: float = 0.20
    bloom: float = 0.15
    answer: float = 0.25
    diversity: float = 0.15


@dataclass(frozen=True)
class RankedCandidate:
    candidate_id: str
    score: float
    metrics: dict[str, float]
    reasons: list[str] = field(default_factory=list)


def rank_candidates(candidates: list[dict[str, Any]], weights: RankingWeights | None = None) -> list[RankedCandidate]:
    weights = weights or RankingWeights()
    ranked: list[RankedCandidate] = []
    for index, item in enumerate(candidates):
        metrics = {key: float(item.get(key, 0.0)) for key in ("objective", "difficulty", "bloom", "answer", "diversity")}
        mandatory = item.get("mandatory_valid", True)
        score = sum(getattr(weights, key) * value for key, value in metrics.items()) if mandatory else 0.0
        reasons = [] if mandatory else ["Excluded because a mandatory quality gate failed."]
        ranked.append(RankedCandidate(str(item.get("candidate_id", index)), round(score, 4), metrics, reasons))
    return sorted(ranked, key=lambda item: item.score, reverse=True)
