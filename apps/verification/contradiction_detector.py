"""Deterministic contradiction signals; absence of evidence is not contradiction."""

import re
from typing import Any


_NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30,
    "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90,
}


def _numeric_values(text: str) -> list[float]:
    """Extract digit values and common cardinal number-word phrases."""

    tokens = re.findall(r"[-+]?\d+(?:\.\d+)?|[a-z]+|[^\w\s]", text.casefold())
    values: list[float] = []
    current = 0
    total = 0
    in_words = False

    def flush_words() -> None:
        nonlocal current, total, in_words
        if in_words:
            values.append(float(total + current))
        current = 0
        total = 0
        in_words = False

    for token in tokens:
        if re.fullmatch(r"[-+]?\d+(?:\.\d+)?", token):
            flush_words()
            values.append(float(token))
        elif token in _NUMBER_WORDS:
            in_words = True
            current += _NUMBER_WORDS[token]
        elif token == "hundred" and in_words:
            current = max(1, current) * 100
        elif token in {"thousand", "million"} and in_words:
            multiplier = 1_000 if token == "thousand" else 1_000_000
            total += max(1, current) * multiplier
            current = 0
        elif token == "and" and in_words:
            continue
        else:
            flush_words()
    flush_words()
    return values


def detect_contradictions(claim: dict[str, Any], evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    claim_text = str(claim.get("text") or claim.get("claim") or "")
    claim_numbers = _numeric_values(claim_text)
    claim_negated = bool(re.search(r"\b(?:not|never|no|cannot|isn't|aren't|doesn't|don't)\b", claim_text.casefold()))
    conflicts = []
    for item in evidence:
        metadata = item.get("metadata") or {}
        text = str(metadata.get("text") or item.get("text") or "")
        if not text.strip():
            continue
        evidence_numbers = _numeric_values(text)
        if claim_numbers and evidence_numbers and claim_numbers[-1] != evidence_numbers[-1] and _shared_subject(claim_text, text):
            conflicts.append({"type": "numeric", "source": metadata.get("source"), "evidence": text})
        evidence_negated = bool(re.search(r"\b(?:not|never|no|cannot|isn't|aren't|doesn't|don't)\b", text.casefold()))
        if claim_negated != evidence_negated and _shared_subject(claim_text, text):
            conflicts.append({"type": "negation", "source": metadata.get("source"), "evidence": text})
    return conflicts


def _shared_subject(left: str, right: str) -> bool:
    left_terms = {word for word in re.findall(r"[a-zA-Z]{4,}", left.casefold())}
    right_terms = {word for word in re.findall(r"[a-zA-Z]{4,}", right.casefold())}
    return len(left_terms & right_terms) >= 1
