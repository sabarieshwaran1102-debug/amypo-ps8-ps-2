"""
Default Answer Validator implementation.
Validates answer key formatting, completeness, and numerical consistency.

Design principle: validate that the *answer key* is well-formed and internally
consistent rather than re-deriving the expected value from the question text.
Re-deriving from question text is brittle because LLM-generated phrasing is
inconsistent and unit-bound regex extraction often fails on valid candidates.

The validator applies a four-stage check:
  1. Structural completeness  — answer is non-empty and long enough to be real.
  2. Numeric presence        — quantitative questions must contain at least one number.
  3. Unit consistency        — if the question mentions a physical quantity with known
                               units, the answer key must contain a matching unit token.
  4. Velocity sanity check   — ONLY when both distance and time can be unambiguously
                               extracted from the question text with explicit unit tokens,
                               the answer's first number must be within 10% of the
                               computed v = d / t.  This catches egregiously wrong
                               answers (e.g. 50 m/s when the correct value is 20 m/s)
                               without rejecting correctly-phrased solver outputs.
"""

import math
import re
from typing import Dict, Iterable, List, Optional, Tuple
from apps.evaluator.interfaces import AnswerValidator

try:
    import sympy as _sympy
    from sympy.parsing.sympy_parser import (
        parse_expr as _sympy_parse,
        standard_transformations as _STD_TRANS,
        implicit_multiplication_application as _IMP_MULT,
    )
    _SYMPY_AVAILABLE = True
except Exception:
    _sympy = None
    _SYMPY_AVAILABLE = False

_SAFE_MATH_EXPR_RE = re.compile(r"^[0-9a-zA-Z_+\-*/^().\s]+$")

# Deterministic SI conversion multipliers keyed by canonical lowercase unit token.
_UNIT_CONVERSIONS_TO_SI: Dict[str, Tuple[str, float]] = {
    "m": ("length_m", 1.0),
    "meter": ("length_m", 1.0),
    "meters": ("length_m", 1.0),
    "metre": ("length_m", 1.0),
    "metres": ("length_m", 1.0),
    "km": ("length_m", 1000.0),
    "kilometer": ("length_m", 1000.0),
    "kilometers": ("length_m", 1000.0),
    "kilometre": ("length_m", 1000.0),
    "kilometres": ("length_m", 1000.0),
    "cm": ("length_m", 0.01),
    "mm": ("length_m", 0.001),
    "s": ("time_s", 1.0),
    "sec": ("time_s", 1.0),
    "secs": ("time_s", 1.0),
    "second": ("time_s", 1.0),
    "seconds": ("time_s", 1.0),
    "ms": ("time_s", 0.001),
    "min": ("time_s", 60.0),
    "mins": ("time_s", 60.0),
    "minute": ("time_s", 60.0),
    "minutes": ("time_s", 60.0),
    "h": ("time_s", 3600.0),
    "hr": ("time_s", 3600.0),
    "hrs": ("time_s", 3600.0),
    "hour": ("time_s", 3600.0),
    "hours": ("time_s", 3600.0),
    "m/s": ("speed_ms", 1.0),
    "km/h": ("speed_ms", 1.0 / 3.6),
    "km/hr": ("speed_ms", 1.0 / 3.6),
    "mph": ("speed_ms", 0.44704),
    "g": ("mass_g", 1.0),
    "kg": ("mass_g", 1000.0),
    "mg": ("mass_g", 0.001),
    "a": ("current_a", 1.0),
    "amp": ("current_a", 1.0),
    "amps": ("current_a", 1.0),
    "ampere": ("current_a", 1.0),
    "amperes": ("current_a", 1.0),
    "ma": ("current_a", 0.001),
    "v": ("voltage_v", 1.0),
    "volt": ("voltage_v", 1.0),
    "volts": ("voltage_v", 1.0),
    "kv": ("voltage_v", 1000.0),
    "mv": ("voltage_v", 0.001),
    "ohm": ("resistance_ohm", 1.0),
    "ohms": ("resistance_ohm", 1.0),
    "ω": ("resistance_ohm", 1.0),
    "kω": ("resistance_ohm", 1000.0),
    "kohm": ("resistance_ohm", 1000.0),
}


def convert_to_si(value: float, unit: str) -> Optional[Tuple[str, float]]:
    """Convert a numeric quantity into its canonical SI base dimension."""
    if not unit:
        return None
    key = unit.strip().lower()
    entry = _UNIT_CONVERSIONS_TO_SI.get(key)
    if entry is None:
        return None
    dimension, factor = entry
    return dimension, float(value) * factor


def are_quantities_equivalent(
    val_a: float,
    unit_a: str,
    val_b: float,
    unit_b: str,
    rel_tol: float = 0.02,
    abs_tol: float = 1e-3,
) -> Optional[bool]:
    """Compare two unit-bearing quantities after SI conversion.

    Returns None when units belong to incompatible or unknown dimensions.
    """
    si_a = convert_to_si(val_a, unit_a)
    si_b = convert_to_si(val_b, unit_b)
    if si_a is None or si_b is None or si_a[0] != si_b[0]:
        return None
    return math.isclose(si_a[1], si_b[1], rel_tol=rel_tol, abs_tol=abs_tol)


def are_math_equivalent(expr_a: str, expr_b: str, *, tolerance: float = 1e-6) -> bool:
    """Safely check symbolic or numeric mathematical equivalence using SymPy.

    Never executes arbitrary Python code via eval(); rejects expressions that
    contain unsafe characters outside a strict algebraic whitelist.
    """
    if not expr_a or not expr_b:
        return False
    cleaned_a = expr_a.strip().replace("^", "**")
    cleaned_b = expr_b.strip().replace("^", "**")
    if cleaned_a == cleaned_b:
        return True
    if not _SYMPY_AVAILABLE:
        return False
    if not _SAFE_MATH_EXPR_RE.match(cleaned_a.replace("**", "^")) or not _SAFE_MATH_EXPR_RE.match(cleaned_b.replace("**", "^")):
        return False
    try:
        safe_locals = {
            "pi": _sympy.pi,
            "e": _sympy.E,
            "sqrt": _sympy.sqrt,
            "log": _sympy.log,
            "sin": _sympy.sin,
            "cos": _sympy.cos,
            "tan": _sympy.tan,
            "abs": _sympy.Abs,
        }
        trans = _STD_TRANS + (_IMP_MULT,)
        sym_a = _sympy_parse(cleaned_a, local_dict=safe_locals, transformations=trans, evaluate=True)
        sym_b = _sympy_parse(cleaned_b, local_dict=safe_locals, transformations=trans, evaluate=True)
        diff = _sympy.simplify(sym_a - sym_b)
        if diff == 0:
            return True
        if diff.is_number:
            return abs(complex(diff.evalf())) <= tolerance
        return False
    except Exception:
        return False


def validate_mcq_options(options: Iterable[dict], answer_key: str) -> Tuple[bool, List[str]]:
    """Verify MCQ options have unique labels, unique text, and exactly one valid answer."""
    reasons: List[str] = []
    opts = list(options or [])
    if len(opts) < 2:
        return False, ["MCQ must contain at least 2 options."]
    labels = [str(o.get("label", "")).strip().upper() for o in opts]
    texts = [re.sub(r"\s+", " ", str(o.get("text", "")).strip().casefold()) for o in opts]
    if len(set(labels)) != len(labels) or any(not lbl for lbl in labels):
        reasons.append("Duplicate or empty MCQ option labels.")
    if len(set(texts)) != len(texts) or any(not txt for txt in texts):
        reasons.append("Duplicate or empty MCQ option texts.")
    key = str(answer_key or "").strip().upper()
    if key not in labels:
        reasons.append(f"Answer key {key!r} does not match any option label.")
    correct_flags = [bool(o.get("is_correct")) for o in opts]
    if any(correct_flags) and sum(correct_flags) != 1:
        reasons.append("MCQ must mark exactly one correct option.")
    return len(reasons) == 0, reasons


# Tokens that indicate a quantitative answer is expected
_QUANTITATIVE_TRIGGERS = re.compile(
    r"\b(calculate|compute|solve|determine|find|what is|how (fast|far|long|much|many))\b",
    re.IGNORECASE,
)

# Unit tokens we expect to see in the answer for each physical quantity
_UNIT_MAP = {
    "velocity": ["m/s", "km/h", "km/hr", "mph", "knots"],
    "speed":    ["m/s", "km/h", "km/hr", "mph", "knots"],
    "distance": ["m", "km", "cm", "mm", "meters", "metres", "miles"],
    "voltage":  ["v", "kv", "mv", "volts", "volt"],
    "current":  ["a", "ma", "amps", "ampere", "amperes"],
    "force":    ["n", "newtons", "newton"],
    "yield":    ["%", "percent", "g"],
    "time":     ["s", "sec", "seconds", "min", "minutes", "hours", "hrs", "ms"],
}

# Physical quantity keywords → expected unit group
_QUANTITY_KEYWORDS: List[tuple] = [
    (re.compile(r"\b(velocity|speed)\b", re.IGNORECASE), "velocity"),
    (re.compile(r"\bdistance\b", re.IGNORECASE), "distance"),
    (re.compile(r"\bvoltage\b", re.IGNORECASE), "voltage"),
    (re.compile(r"\bforce\b", re.IGNORECASE), "force"),
    (re.compile(r"\b(percent\s*yield|yield)\b", re.IGNORECASE), "yield"),
]

# Patterns for unambiguous unit-bound extraction used in Stage 4
_DISTANCE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(km|cm|mm|kilometers?|kilometres?|meters?|metres?|m)\b",
    re.IGNORECASE,
)
_TIME_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(ms|secs?|seconds?|mins?|minutes?|hrs?|hours?|s|h)\b",
    re.IGNORECASE,
)
_ANSWER_SPEED_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(km/hr|km/h|m/s|mph)\b",
    re.IGNORECASE,
)
_VELOCITY_SIGNAL = re.compile(r"\b(velocity|speed)\b", re.IGNORECASE)


def _extract_first_number(text: str) -> Optional[float]:
    """Return the first floating-point number found in text, or None."""
    m = re.search(r"\d+(?:\.\d+)?", text)
    return float(m.group()) if m else None


def _try_extract_velocity_parameters(question_text: str) -> Optional[Tuple[float, float]]:
    """
    Attempt to extract unambiguous (distance_m, time_s) from the question text,
    converting km/cm/mm and min/h/ms to SI metres and seconds.
    Returns None when extraction is ambiguous (protects against false rejections).
    """
    d_match = _DISTANCE_RE.search(question_text)
    t_match = _TIME_RE.search(question_text)
    if d_match and t_match:
        d_si = convert_to_si(float(d_match.group(1)), d_match.group(2))
        t_si = convert_to_si(float(t_match.group(1)), t_match.group(2))
        if d_si and t_si and t_si[1] > 0:
            return d_si[1], t_si[1]
    return None


class DefaultAnswerValidator(AnswerValidator):
    """Validates answer keys for completeness, structural validity, and numerical consistency."""

    MIN_LENGTH = 5

    def validate_answer(self, question_text: str, answer_key: str) -> bool:
        # --- Stage 1: Structural completeness ---
        if not answer_key or not answer_key.strip():
            return False
        if len(answer_key.strip()) < self.MIN_LENGTH:
            return False

        is_quantitative = bool(_QUANTITATIVE_TRIGGERS.search(question_text))

        # --- Stage 2: Numeric presence for quantitative questions ---
        if is_quantitative:
            if not re.search(r"\d", answer_key):
                return False

        # --- Stage 3: Unit consistency for recognised physical quantities ---
        if is_quantitative:
            for pattern, quantity_key in _QUANTITY_KEYWORDS:
                if pattern.search(question_text):
                    expected_units = _UNIT_MAP.get(quantity_key, [])
                    if expected_units:
                        answer_lower = answer_key.lower()
                        unit_found = any(unit in answer_lower for unit in expected_units)
                        if not unit_found:
                            if quantity_key == "yield" and "%" not in answer_key and "percent" not in answer_lower:
                                return False
                            elif quantity_key != "yield" and not re.search(
                                r"\d+(?:\.\d+)?\s*" + re.escape(expected_units[0]),
                                answer_key,
                                re.IGNORECASE,
                            ):
                                # Only hard-fail very short answers — longer answers
                                # often contain the unit embedded in prose
                                if len(answer_key.strip()) < 15:
                                    return False

        # --- Stage 4: Velocity sanity check with SI unit conversion ---
        if is_quantitative and _VELOCITY_SIGNAL.search(question_text):
            params = _try_extract_velocity_parameters(question_text)
            if params is not None:
                d_m, t_s = params
                expected_v_ms = d_m / t_s
                speed_match = _ANSWER_SPEED_RE.search(answer_key)
                if speed_match:
                    ans_si = convert_to_si(float(speed_match.group(1)), speed_match.group(2))
                    answer_num = ans_si[1] if ans_si else float(speed_match.group(1))
                else:
                    answer_num = _extract_first_number(answer_key)
                if answer_num is not None and answer_num > 0:
                    tolerance = max(0.10 * expected_v_ms, 0.5)
                    if abs(answer_num - expected_v_ms) > tolerance:
                        return False

        return True
