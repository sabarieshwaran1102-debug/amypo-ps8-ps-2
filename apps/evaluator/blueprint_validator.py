"""
Blueprint-to-question consistency validation.

In addition to checking blueprint numbers, Mathematics and Computer Science
candidates are checked against an explicit allow-list of scenario/formula pairs
and their independently recomputed numerical answer.
"""

import json
import math
import re
from typing import List, Optional, Tuple

from packages.schemas.models import QuestionVariation, VariationBlueprint

_NUMBER_RE = re.compile(
    r"(?<![\w.])[-+]?(?:(?:\d{1,3}(?:,\d{3})+)|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?"
)

_MATH_REQUIREMENTS = {
    "unit_price": (("price", "cost"), ("per kilogram", "per kg", "unit price")),
    "map_scale": (("map", "scale"), ("centimetre", "centimeter", "cm")),
    "gear_ratio": (("gear",), ("teeth",)),
    "aspect_ratio": (("aspect ratio", "display"), ("width",), ("height",)),
    "recipe_ratio": (("recipe",), ("serving", "portion")),
    "slope": (("slope", "gradient"), ("rise",), ("run",)),
    "density": (("density",), ("mass",), ("volume",)),
    "productivity_rate": (("production rate", "productivity", "assembly line"), ("components",), ("hour",)),
    "fuel_economy": (("fuel economy", "fuel efficiency"), ("fuel",), ("km/l", "kilometres per litre", "kilometers per liter")),
    "concentration": (("concentration",), ("solute",), ("solution", "g/l", "grams per litre")),
}

_CS_REQUIREMENTS = {
    "merge_sort": (("merge sort",),),
    "heapsort": (("heapsort", "heap sort"),),
    "quicksort_average": (("quicksort", "quick sort"),),
    "huffman_heap": (("huffman",), ("priority queue", "priority-queue", "tree construction", "tree")),
    "radix2_fft": (("fft", "fourier transform"), ("butterfly", "transform", "operation")),
    "balanced_bst": (("balanced bst", "binary search tree", "bst"),),
    "avl_tree": (("avl",), ("tree",)),
    "tree_sort": (("tree sort",),),
    "b_tree": (("b-tree", "b tree"),),
    "external_merge_sort": (("external merge sort", "external merge"),),
}


def _scenario_key(scenario: str) -> str:
    """Normalise scenario family while retaining context-specific descriptions."""
    prefix = str(scenario or "").split(":", 1)[0].strip().casefold()
    prefix = re.sub(r"^(?:alternative\s+)+", "", prefix)
    prefix = re.sub(r"\s+-\s+variant set\s+\d+$", "", prefix)
    return prefix.strip()


def _matches_groups(text: str, groups: tuple[tuple[str, ...], ...]) -> bool:
    lowered = text.casefold()
    return all(any(term in lowered for term in group) for group in groups)


def _numbers(text: str) -> List[float]:
    return [float(token.replace(",", "")) for token in _NUMBER_RE.findall(text or "")]


def _close(actual: float, expected: float) -> bool:
    return math.isclose(actual, expected, rel_tol=0.015, abs_tol=0.02)


class DefaultBlueprintQuestionConsistencyValidator:
    """Validate formula, scenario, input parameters and answer consistency."""

    FORBIDDEN_VELOCITY_CONCEPTS = {
        "mach number", "shockwave angle", "magnetic flux", "magnetic drive",
        "cyclotron", "ballistic pendulum", "spring constant", "incline friction coefficient",
        "orbital radius", "thrust force", "rebound height", "coefficient of restitution",
        "bank angle", "drag coefficient", "rotational acceleration",
    }

    def validate_blueprint_consistency(
        self,
        candidate: QuestionVariation,
        blueprint: Optional[VariationBlueprint] = None,
    ) -> Tuple[bool, List[str]]:
        reasons: List[str] = []
        bp = blueprint

        if bp is None and candidate.context_changes:
            try:
                data = json.loads(candidate.context_changes)
                if isinstance(data, dict) and "known_variables" in data:
                    bp = VariationBlueprint(**data)
            except (TypeError, ValueError, json.JSONDecodeError):
                bp = None

        if bp is None:
            return True, []

        question = candidate.question or ""
        answer = candidate.answer_key or ""
        q_lower = question.casefold()
        domain = (bp.domain or "").casefold()
        formula = (bp.formula or "").casefold().replace(" ", "")
        scenario_key = _scenario_key(bp.scenario)
        question_numbers = _numbers(question)
        answer_numbers = _numbers(answer.splitlines()[0] if answer else "")

        # Existing physics hallucination guard.
        target = (bp.target_variable or "velocity").casefold()
        if "v=d/t" in formula or "velocity" in target or "speed" in target:
            for forbidden in self.FORBIDDEN_VELOCITY_CONCEPTS:
                if forbidden in q_lower:
                    reasons.append(
                        f"Question introduces unrelated physics concept '{forbidden}'."
                    )
                    break

        # Every numeric input must be present as a complete numeric token.
        for name, value in bp.known_variables.items():
            if not any(math.isclose(found, float(value), rel_tol=1e-6, abs_tol=1e-6) for found in question_numbers):
                reasons.append(f"Blueprint input {name}={value} is missing from the question.")

        # Mathematics: only scenarios whose context genuinely uses A / B.
        expected_value = None
        if "math" in domain:
            if formula != "result=parameter_a/parameter_b":
                reasons.append("Mathematics blueprint must use result = parameter_a / parameter_b.")
            if scenario_key not in _MATH_REQUIREMENTS:
                reasons.append(f"Unsupported Mathematics ratio scenario '{bp.scenario}'.")
            elif not _matches_groups(question, _MATH_REQUIREMENTS[scenario_key]):
                reasons.append(f"Question context does not match Mathematics scenario '{scenario_key}'.")
            values = bp.known_variables
            if "parameter_a" in values and "parameter_b" in values:
                denominator = float(values["parameter_b"])
                if denominator == 0:
                    reasons.append("Mathematics ratio denominator must be non-zero.")
                else:
                    expected_value = float(values["parameter_a"]) / denominator

        # Computer Science: the algorithm must match the declared n-log-n model.
        elif "computer" in domain or domain in {"cs", "algorithm"}:
            if formula != "t(n)=c*n*log2(n)":
                reasons.append("Computer Science scenario must explicitly use T(n) = c * n * log2(n).")
            if scenario_key not in _CS_REQUIREMENTS:
                reasons.append(f"Unsupported Computer Science n-log-n scenario '{bp.scenario}'.")
            elif not _matches_groups(question, _CS_REQUIREMENTS[scenario_key]):
                reasons.append(f"Question does not identify the specified algorithm scenario '{scenario_key}'.")
            values = bp.known_variables
            if "size" in values and "constant" in values:
                n = float(values["size"])
                c = float(values["constant"])
                if n < 2 or c <= 0:
                    reasons.append("Computer Science model requires n >= 2 and c > 0.")
                else:
                    # The question must state the model assumption, not just the algorithm name.
                    if not ("log" in q_lower and ("t(n)" in q_lower or "n log" in q_lower or "n × log" in q_lower)):
                        reasons.append("Question must state the supplied T(n) = c × n × log₂(n) model assumption.")
                    expected_value = c * n * math.log2(n)

        # Check deterministic solver output for the two repaired domains.
        if expected_value is not None:
            if not answer_numbers:
                reasons.append("Answer key does not begin with a numeric result.")
            elif not _close(answer_numbers[0], expected_value):
                reasons.append(
                    f"Answer key result {answer_numbers[0]:.8g} does not match blueprint result {expected_value:.8g}."
                )

        return len(reasons) == 0, reasons
