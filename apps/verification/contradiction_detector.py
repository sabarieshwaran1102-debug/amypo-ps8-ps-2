"""Deterministic contradiction signals with formula/example/unit awareness.

Distinguishes:
- Measured/computed scenario values vs. formula-definition constants (e.g. "multiplied by 100%")
- Mathematical/chemical identifiers containing digits (e.g. log2, cm^3, H2O, CO2)
- Explanatory examples (e.g. "e.g., 50 m/s", "for example, 10 g")
- Ratios (e.g. 3:5), percentages (%), and SI-convertible physical units (km/h <-> m/s)
- Conservative rounding tolerance without suppressing genuine numeric contradictions

Absence of evidence is never treated as a contradiction.
"""

from dataclasses import dataclass
import math
import re
from typing import Any

from apps.evaluator.answer_validator import convert_to_si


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
    r"^\s*(?P<unit>(?i:km/hr|km/h|m/s|mph|kg|mg|mol|ohms?|kohms?|hz|cm(?:\^\d+)?|mm|km|ms|mins?|minutes?|hrs?|hours?|secs?|seconds?|s|m)|g|kV|mV|V|mA|A|kΩ|Ω|%|N|J|W)(?![a-zA-Z])"
)
_NOUN_QUALIFIER = re.compile(r"^\s*([a-zA-Z]{3,})")
_IGNORED_QUALIFIERS = {
    "the", "and", "for", "with", "that", "from", "when", "then", "than",
    "was", "were", "are", "has", "have", "per", "into", "over", "about",
    "more", "less", "total", "value", "equal", "equals", "times", "units",
}

_THOUSANDS_COMMA_RE = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_IDENTIFIER_DIGITS_RE = re.compile(
    r"\b(?:log|ln|exp|sqrt|sin|cos|tan|nylon|poly|step|stage|fig|figure|table|section|eq|h2o|co2|ch4|nh3|o2|n2)[_-]?\d+\b"
    r"|\b[a-z]+\d+[a-z]*\b"
    r"|log[₀₁₂₃₄₅₆₇₈₉]+",
    re.IGNORECASE,
)
_RATIO_RE = re.compile(r"(?<!\w)(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)(?!\w)")
_STEP_PREFIX_RE = re.compile(r"\b(?:step|stage|equation|eq|section|table|figure|fig)\s*\d+\b", re.IGNORECASE)
_FORMULA_SENTENCE_RE = re.compile(
    r"\b(?:equals|formula|defined\s+as|is\s+given\s+by|equation|model|law|asymptotic)\b|T\s*\(\s*n\s*\)\s*=",
    re.IGNORECASE,
)
_CONSTANT_BEFORE_RE = re.compile(
    r"(?:multiplied\s+by|divided\s+by|factor\s+of|times|plus|minus|[×*÷/+])\s*$",
    re.IGNORECASE,
)
_EXAMPLE_BEFORE_RE = re.compile(
    r"(?:e\.g\.?|for\s+example|such\s+as|for\s+instance)\s*[,:]?\s*$",
    re.IGNORECASE,
)
_EXPONENT_BEFORE_RE = re.compile(r"\^\s*$")
_NEGATION_RE = re.compile(r"\b(?:not|never|no|cannot|isn't|aren't|doesn't|don't)\b", re.IGNORECASE)


@dataclass(frozen=True)
class _NumericEntry:
    value: float
    unit: str | None
    si_dim: str | None
    si_value: float | None
    noun: str | None
    decimals: int
    role: str  # measurement | formula_constant | example | ratio
    raw: str


def _normalize_text_for_scan(text: str) -> str:
    """Normalize thousands separators while keeping offsets predictable via masking."""
    return _THOUSANDS_COMMA_RE.sub("", text)


def _decimal_places(num_str: str) -> int:
    s = num_str.strip()
    if "." not in s:
        return 0
    return len(s.split(".", 1)[1])


def _mask_span_preserve_len(match: re.Match[str]) -> str:
    return " " * len(match.group(0))


def _classify_role(norm_text: str, start: int, end: int) -> str:
    prefix = norm_text[max(0, start - 36):start]
    if _EXAMPLE_BEFORE_RE.search(prefix):
        return "example"
    if _CONSTANT_BEFORE_RE.search(prefix):
        # Look within the current sentence for formula-definition wording.
        sent_start = max(norm_text.rfind(".", 0, start), norm_text.rfind("\n", 0, start), 0)
        sent_end_candidates = [pos for pos in (norm_text.find(".", end), norm_text.find("\n", end)) if pos != -1]
        sent_end = min(sent_end_candidates) if sent_end_candidates else len(norm_text)
        sentence = norm_text[sent_start:sent_end]
        if _FORMULA_SENTENCE_RE.search(sentence) or ("(" in sentence and ")" in sentence and ("=" in sentence or "multiplied by" in sentence.casefold() or "divided by" in sentence.casefold())):
            return "formula_constant"
    return "measurement"


def _numeric_entries(text: str) -> list[_NumericEntry]:
    """Extract role-aware numeric, ratio, SI-unit, and noun-qualified entries."""
    norm = _normalize_text_for_scan(text or "")
    entries: list[_NumericEntry] = []

    # Extract explicit ratios (e.g. "3:5") first, then mask them so their
    # halves are not re-emitted as unrelated bare numbers.
    ratio_masked = norm
    for rmatch in _RATIO_RE.finditer(norm):
        left, right = float(rmatch.group(1)), float(rmatch.group(2))
        if right != 0:
            entries.append(_NumericEntry(
                value=left / right,
                unit="ratio",
                si_dim=None,
                si_value=None,
                noun=None,
                decimals=4,
                role="ratio",
                raw=rmatch.group(0),
            ))
    ratio_masked = _RATIO_RE.sub(_mask_span_preserve_len, ratio_masked)

    # Mask step/stage labels and digits embedded inside identifiers (log2, H2O, CO2).
    scan = _STEP_PREFIX_RE.sub(_mask_span_preserve_len, ratio_masked)
    scan = _IDENTIFIER_DIGITS_RE.sub(_mask_span_preserve_len, scan)

    pattern = re.compile(r"[-+]?\d+(?:\.\d+)?|[a-zA-Z]+")
    matches = list(pattern.finditer(scan))

    current = 0
    total = 0
    in_words = False
    word_start = 0
    last_end = 0

    def _qualifiers_at(pos: int) -> tuple[str | None, str | None, str | None, float | None, str]:
        tail = norm[pos:pos + 28]
        unit_match = _UNIT_QUALIFIER.match(tail)
        if unit_match:
            raw_unit = unit_match.group("unit")
            canon_unit = raw_unit.casefold()
            return canon_unit, None, None, None, raw_unit
        noun_match = _NOUN_QUALIFIER.match(tail)
        if noun_match:
            noun = noun_match.group(1).casefold()
            if noun not in _IGNORED_QUALIFIERS:
                return None, noun, None, None, ""
        return None, None, None, None, ""

    def _build_entry(val: float, start: int, end: int, decimals: int, num_raw: str) -> _NumericEntry:
        unit, noun, _, _, raw_unit = _qualifiers_at(end)
        si_dim = None
        si_val = None
        if unit:
            si = convert_to_si(val, unit)
            if si is not None:
                si_dim, si_val = si
        role = _classify_role(norm, start, end)
        if raw_unit == "%":
            raw = f"{num_raw}%"
        else:
            raw = f"{num_raw} {raw_unit}".strip() if raw_unit else num_raw
        return _NumericEntry(
            value=val,
            unit=unit,
            si_dim=si_dim,
            si_value=si_val,
            noun=noun,
            decimals=decimals,
            role=role,
            raw=raw,
        )

    def flush_words() -> None:
        nonlocal current, total, in_words
        if in_words:
            val = float(total + current)
            entries.append(_build_entry(val, word_start, last_end, 0, norm[word_start:last_end]))
        current = 0
        total = 0
        in_words = False

    for match in matches:
        token = match.group(0)
        lowered = token.casefold()
        if re.fullmatch(r"[-+]?\d+(?:\.\d+)?", token):
            flush_words()
            # Skip exponents like "^2" or "^3" (already attached to expressions like x^2).
            if _EXPONENT_BEFORE_RE.search(norm[max(0, match.start() - 4):match.start()]):
                continue
            entries.append(_build_entry(float(token), match.start(), match.end(), _decimal_places(token), token))
        elif lowered in _NUMBER_WORDS:
            if not in_words:
                word_start = match.start()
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
    return [entry.value for entry in _numeric_entries(text)]


def _values_match(left: float, right: float, left_dec: int = 0, right_dec: int = 0) -> bool:
    """Compare values strictly for integers, and with conservative rounding tolerance for decimals."""
    if math.isclose(left, right, rel_tol=1e-6, abs_tol=1e-6):
        return True
    if left_dec != right_dec and min(left_dec, right_dec) >= 1:
        half_ulp = 0.5 * (10.0 ** (-min(left_dec, right_dec)))
        tol = min(half_ulp + 1e-9, 0.01 * max(abs(left), abs(right), 1.0))
        return abs(left - right) <= tol
    return False


def _compare_numeric_conflict(
    claim_entries: list[_NumericEntry],
    evidence_entries: list[_NumericEntry],
) -> tuple[bool, str | None, str | None, str | None]:
    """Return (has_conflict, claim_value_raw, evidence_value_raw, reason)."""
    if not claim_entries or not evidence_entries:
        return False, None, None, None

    # Exclude explanatory examples from contradiction matching on both sides.
    c_active = [e for e in claim_entries if e.role != "example"]
    e_active = [e for e in evidence_entries if e.role != "example"]
    if not c_active or not e_active:
        return False, None, None, None

    matched_any = False

    # 1. Formula constants are compared ONLY against formula constants of the same unit.
    for c in (x for x in c_active if x.role == "formula_constant" and x.unit):
        same = [e for e in e_active if e.role == "formula_constant" and e.unit == c.unit]
        if same:
            matched_any = True
            if not any(_values_match(c.value, e.value, c.decimals, e.decimals) for e in same):
                return True, c.raw, same[0].raw, f"Formula constant mismatch: claim specifies {c.raw} vs evidence {same[0].raw}."

    # Keep measured/computed entries separate from formula constants for all remaining checks.
    c_meas = [e for e in c_active if e.role != "formula_constant"]
    e_meas = [e for e in e_active if e.role != "formula_constant"]
    if not c_meas or not e_meas:
        return False, None, None, None

    # 2. Ratios (e.g. 3:5 vs 4:5).
    for c in (x for x in c_meas if x.role == "ratio"):
        same_ratio = [e for e in e_meas if e.role == "ratio"]
        if same_ratio:
            matched_any = True
            if not any(math.isclose(c.value, e.value, rel_tol=1e-3, abs_tol=1e-3) for e in same_ratio):
                return True, c.raw, same_ratio[0].raw, f"Ratio mismatch: claim states {c.raw} vs evidence {same_ratio[0].raw}."

    # 3. SI-convertible physical units (e.g. 72 km/h == 20 m/s; 90 km/h != 20 m/s).
    for c in (x for x in c_meas if x.si_dim is not None and x.si_value is not None):
        same_dim = [e for e in e_meas if e.si_dim == c.si_dim and e.si_value is not None]
        if same_dim:
            matched_any = True
            if not any(math.isclose(c.si_value, e.si_value, rel_tol=0.01, abs_tol=1e-4) for e in same_dim):
                return (
                    True,
                    c.raw,
                    same_dim[0].raw,
                    f"Numeric mismatch for {c.si_dim}: claim states {c.raw} ({c.si_value:g} SI) vs evidence {same_dim[0].raw} ({same_dim[0].si_value:g} SI).",
                )

    # 4. Non-SI identical units (e.g. %, mol, cm^3).
    for c in (x for x in c_meas if x.unit and x.unit != "ratio" and x.si_dim is None):
        same_unit = [e for e in e_meas if e.unit == c.unit]
        if same_unit:
            matched_any = True
            if not any(_values_match(c.value, e.value, c.decimals, e.decimals) for e in same_unit):
                return True, c.raw, same_unit[0].raw, f"Numeric mismatch for unit '{c.unit}': claim states {c.raw} vs evidence {same_unit[0].raw}."

    # 5. Same following noun for unitless values (e.g. "4 sides" vs "3 sides").
    for c in (x for x in c_meas if not x.unit and x.noun):
        same_noun = [e for e in e_meas if not e.unit and e.noun == c.noun]
        if same_noun:
            matched_any = True
            if not any(_values_match(c.value, e.value, c.decimals, e.decimals) for e in same_noun):
                return True, c.raw, same_noun[0].raw, f"Numeric mismatch for '{c.noun}': claim states {c.raw} vs evidence {same_noun[0].raw}."

    if matched_any:
        return False, None, None, None

    # 6. If qualifiers exist on both sides without overlapping, do NOT raise false conflicts
    #    (e.g. claim reports "20 m/s" while evidence only mentions "300 m in 15 s").
    if any(c.unit or c.si_dim for c in c_meas) and any(e.unit or e.si_dim for e in e_meas):
        return False, None, None, None
    if any(c.unit or c.si_dim for c in c_meas) and not any(e.unit or e.si_dim for e in e_meas):
        return False, None, None, None

    # 7. Unitless fallback: compare target value against unitless evidence measurements.
    target = c_meas[-1]
    e_unitless = [e for e in e_meas if not e.unit and not e.si_dim]
    if not e_unitless:
        return False, None, None, None
    if not any(_values_match(target.value, e.value, target.decimals, e.decimals) for e in e_unitless):
        return True, target.raw, e_unitless[0].raw, f"Numeric mismatch: claim states {target.raw} vs evidence {e_unitless[0].raw}."
    return False, None, None, None


def _has_numeric_conflict(
    claim_entries: list[_NumericEntry],
    evidence_entries: list[_NumericEntry],
) -> bool:
    return _compare_numeric_conflict(claim_entries, evidence_entries)[0]


def detect_contradictions(claim: dict[str, Any], evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    claim_text = str(claim.get("text") or claim.get("claim") or "")
    claim_entries = _numeric_entries(claim_text)
    claim_negated = bool(_NEGATION_RE.search(claim_text))
    conflicts = []
    for item in evidence:
        if not isinstance(item, dict):
            continue
        metadata = item.get("metadata") or {}
        text = str(metadata.get("text") or item.get("text") or "")
        if not text.strip():
            continue
        if not _shared_subject(claim_text, text):
            continue
        source = metadata.get("source") or metadata.get("source_path")
        base_meta = {
            "source": source,
            "title": metadata.get("title") or source,
            "page": metadata.get("page"),
            "section": metadata.get("section"),
            "chunk_id": metadata.get("chunk_id") or item.get("id"),
            "evidence": text,
            "evidence_text": text,
            "excerpt": text[:400],
        }
        evidence_entries = _numeric_entries(text)
        has_conflict, c_val, e_val, reason = _compare_numeric_conflict(claim_entries, evidence_entries)
        if has_conflict:
            conflicts.append({
                "type": "numeric",
                **base_meta,
                "claim_value": c_val,
                "evidence_value": e_val,
                "reason": reason or "Deterministic numeric contradiction detected.",
            })
        evidence_negated = bool(_NEGATION_RE.search(text))
        if claim_negated != evidence_negated:
            conflicts.append({
                "type": "negation",
                **base_meta,
                "reason": "Polarity mismatch (negation signal differs between claim and evidence).",
            })
    return conflicts


def _shared_subject(left: str, right: str) -> bool:
    left_terms = {word for word in re.findall(r"[a-zA-Z]{4,}", left.casefold())}
    right_terms = {word for word in re.findall(r"[a-zA-Z]{4,}", right.casefold())}
    return len(left_terms & right_terms) >= 1
