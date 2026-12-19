"""Deterministic contradiction signals; absence of evidence is not contradiction."""

import math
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

_UNIT_QUALIFIER = re.compile(
    r"^\s*(?P<unit>(?i:m/s|km/h|kg|mol|ohms?|hz|cm(?:\^\d+)?|mm|km|ms|min|hr|hrs|sec|s|m)|g|V|A|Ω|%|N|J|W)(?![a-zA-Z])"
)
_NOUN_QUALIFIER = re.compile(r"^\s*([a-zA-Z]{3,})")
_IGNORED_QUALIFIERS = {
    "the", "and", "for", "with", "that", "from", "when", "then", "than",
    "was", "were", "are", "has", "have", "per", "into", "over", "about",
    "more", "less", "total", "value", "equal", "equals",
}


def _numeric_entries(text: str) -> list[tuple[float, str | None, str | None]]:
    """Extract (value, canonical_unit, following_noun) entries from text."""

    pattern = re.compile(r"[-+]?\d+(?:\.\d+)?|[a-zA-Z]+")
    matches = list(pattern.finditer(text))
    entries: list[tuple[float, str | None, str | None]] = []

    current = 0
    total = 0
    in_words = False
    last_end = 0

    def _qualifiers_at(pos: int) -> tuple[str | None, str | None]:
        tail = text[pos:pos + 24]
        unit_match = _UNIT_QUALIFIER.match(tail)
        if unit_match:
            return unit_match.group("unit").casefold(), None
        noun_match = _NOUN_QUALIFIER.match(tail)
        if noun_match:
            noun = noun_match.group(1).casefold()
            if noun not in _IGNORED_QUALIFIERS:
                return None, noun
        return None, None

    def flush_words() -> None:
        nonlocal current, total, in_words
        if in_words:
            unit, noun = _qualifiers_at(last_end)
            entries.append((float(total + current), unit, noun))
        current = 0
        total = 0
        in_words = False

    for match in matches:
        token = match.group(0)
        lowered = token.casefold()
        if re.fullmatch(r"[-+]?\d+(?:\.\d+)?", token):
            flush_words()
            unit, noun = _qualifiers_at(match.end())
            entries.append((float(token), unit, noun))
        elif lowered in _NUMBER_WORDS:
            in_words = True
            current += _NUMBER_WORDS[lowered]
            last_end = match.end()
        elif lowered == "hundred" and in_words:
            current = max(1, current) * 100
            last_end = match.end()
        elif lowered in {"thousand", "million"} and in_words:
            multiplier = 1_000 if lowered == "thousand" else 1_000_000
            total += max(1, current) * multiplier
            current = 0
            last_end = match.end()
        elif lowered == "and" and in_words:
            continue
        else:
            flush_words()
    flush_words()
    return entries


def _numeric_values(text: str) -> list[float]:
    """Extract digit values and common cardinal number-word phrases."""
    return [value for value, _, _ in _numeric_entries(text)]


def _close(left: float, right: float) -> bool:
    return math.isclose(left, right, rel_tol=1e-6, abs_tol=1e-6)


def _has_numeric_conflict(
    claim_entries: list[tuple[float, str | None, str | None]],
    evidence_entries: list[tuple[float, str | None, str | None]],
) -> bool:
    """Detect conflicts without flagging unrelated trailing numbers in evidence."""

    if not claim_entries or not evidence_entries:
        return False

    evidence_values = [val for val, _, _ in evidence_entries]
    matched_any_qualifier = False

    # 1. Compare numbers that share the same physical unit (e.g., m/s vs m/s, A vs A).
    for c_val, c_unit, _ in claim_entries:
        if not c_unit:
            continue
        same_unit = [e_val for e_val, e_unit, _ in evidence_entries if e_unit == c_unit]
        if same_unit:
            matched_any_qualifier = True
            if not any(_close(c_val, e_val) for e_val in same_unit):
                return True

    # 2. Compare numbers that share the same following noun (e.g., "4 sides" vs "3 sides").
    for c_val, c_unit, c_noun in claim_entries:
        if c_unit or not c_noun:
            continue
        same_noun = [e_val for e_val, e_unit, e_noun in evidence_entries if not e_unit and e_noun == c_noun]
        if same_noun:
            matched_any_qualifier = True
            if not any(_close(c_val, e_val) for e_val in same_noun):
                return True

    if matched_any_qualifier:
        return False

    # 3. If qualifiers did not overlap at all:
    #    - If claim has a unit that evidence lacks, extra evidence numbers with
    #      different units (e.g., "300 m in 15 s" for "20 m/s") are NOT conflicts.
    if any(c_unit for _, c_unit, _ in claim_entries) and any(e_unit for _, e_unit, _ in evidence_entries):
        return False

    #    - Otherwise (unitless statements), flag only if the claim's numeric
    #      values do not appear anywhere in the evidence numbers.
    target_value = claim_entries[-1][0]
    return not any(_close(target_value, e_val) for e_val in evidence_values)


def detect_contradictions(claim: dict[str, Any], evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    claim_text = str(claim.get("text") or claim.get("claim") or "")
    claim_entries = _numeric_entries(claim_text)
    claim_negated = bool(re.search(r"\b(?:not|never|no|cannot|isn't|aren't|doesn't|don't)\b", claim_text.casefold()))
    conflicts = []
    for item in evidence:
        metadata = item.get("metadata") or {}
        text = str(metadata.get("text") or item.get("text") or "")
        if not text.strip():
            continue
        evidence_entries = _numeric_entries(text)
        if _shared_subject(claim_text, text) and _has_numeric_conflict(claim_entries, evidence_entries):
            conflicts.append({"type": "numeric", "source": metadata.get("source"), "evidence": text})
        evidence_negated = bool(re.search(r"\b(?:not|never|no|cannot|isn't|aren't|doesn't|don't)\b", text.casefold()))
        if claim_negated != evidence_negated and _shared_subject(claim_text, text):
            conflicts.append({"type": "negation", "source": metadata.get("source"), "evidence": text})
    return conflicts


def _shared_subject(left: str, right: str) -> bool:
    left_terms = {word for word in re.findall(r"[a-zA-Z]{4,}", left.casefold())}
    right_terms = {word for word in re.findall(r"[a-zA-Z]{4,}", right.casefold())}
    return len(left_terms & right_terms) >= 1
