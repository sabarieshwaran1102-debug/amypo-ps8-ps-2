"""Deterministic claim extraction suitable for offline verification."""

import re
import hashlib
from dataclasses import dataclass, asdict
from typing import Any


def extract_claims(answer: str) -> list[str]:
    """Split an answer into non-empty independently reviewable statements."""
    if not answer or not answer.strip():
        return []
    parts = re.split(r"(?<=[.!?])\s+|\n+|;\s+", answer.strip())
    return [part.strip() for part in parts if part.strip()]


@dataclass(frozen=True)
class AtomicClaim:
    id: str
    text: str
    numbers: tuple[str, ...]
    units: tuple[str, ...]
    negated: bool
    comparison: str | None
    citations: tuple[str, ...]
    step: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_NUMBER = r"[-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?"
_UNIT_PATTERN = re.compile(
    rf"{_NUMBER}\s*(?P<unit>(?i:m/s|km/h|kg|mol|ohms?|hz|cm(?:\^\d+)?)|g|V|A|Ω|%|N|J|W)(?![a-zA-Z])"
)


def extract_atomic_claims(answer: str) -> list[AtomicClaim]:
    """Extract stable, conservatively structured claims without inventing facts."""
    claims: list[AtomicClaim] = []
    for index, text in enumerate(extract_claims(answer), start=1):
        # Keep compound clauses intact unless a safe conjunction separates them.
        pieces = re.split(r"\s+(?:and also|and then)\s+", text, flags=re.I)
        for piece in pieces:
            value = piece.strip()
            if not value:
                continue
            numbers = tuple(re.findall(_NUMBER, value, flags=re.I))
            units = tuple(match.group("unit") for match in _UNIT_PATTERN.finditer(value))
            citations = tuple(re.findall(r"(?:\[[^\]]+\]|(?:source|document|chunk|page)\s*[:#][\w./-]+)", value, flags=re.I))
            lowered = value.casefold()
            comparison = next((op for op in ("greater than", "less than", "equal to", ">=", "<=", "=", ">", "<") if op in lowered), None)
            negated = bool(re.search(r"\b(?:not|never|no|cannot|isn't|aren't|doesn't|don't)\b", lowered))
            step_match = re.search(r"\b(?:step|stage)\s*(\d+)\b", lowered)
            digest = hashlib.sha256(f"{index}:{value}".encode("utf-8")).hexdigest()[:16]
            claims.append(AtomicClaim(digest, value, numbers, units, negated, comparison, citations, int(step_match.group(1)) if step_match else None))
    return claims
