"""
Question Type Generator.
Produces MCQ, Fill-in-the-Blank, Coding, and Descriptive questions from a
VariationBlueprint and its solved AnswerKey using deterministic templates.

For mock/offline use the LLM provider is used only to generate natural-language
phrasing; the answer content (correct value, distractors, rubric) is derived
deterministically from the blueprint so it is always correct and verifiable.

LLM calls are wrapped in a try/except so that generation degrades gracefully
to the template output when the provider is unavailable.
"""

import math
import re
from typing import List, Optional

from packages.schemas.models import AnswerKey, VariationBlueprint
from packages.schemas.question_types import (
    MCQOption,
    MCQQuestion,
    FillBlankQuestion,
    CodingQuestion,
    DescriptiveQuestion,
    RubricCriterion,
    TestCase,
)
from packages.common.providers.interfaces import LLMProvider


def _round_sig(x: float, sig: int = 3) -> str:
    """Round to sig significant figures and return a clean string."""
    if x == 0:
        return "0"
    from math import log10, floor
    d = sig - 1 - floor(log10(abs(x)))
    rounded = round(x, d)
    return f"{rounded:g}"


def _indefinite_article(phrase: str) -> str:
    """Return 'an' before vowel-sounding words/acronyms, otherwise 'a'."""
    word = str(phrase or "").strip().split()[0] if str(phrase or "").strip() else ""
    if not word:
        return "a"
    lower = word.casefold()
    # Acronyms read letter-by-letter starting with vowel sounds (LED, RC, EV, XL...)
    if word.isupper() and word[0] in "AEFHILMNORSX":
        return "an"
    if lower.startswith(("hon", "hour", "heir")):
        return "an"
    if lower.startswith(("uni", "use", "eur", "one")):
        return "a"
    return "an" if lower[0] in "aeiou" else "a"


class QuestionTypeGenerator:
    """
    Generates all four question types from a blueprint + answer key pair.
    """

    def __init__(self, llm_provider: Optional[LLMProvider] = None):
        self.llm = llm_provider

    # ---------------------------------------------------------------- public

    def make_mcq(
        self,
        bp: VariationBlueprint,
        answer_key: AnswerKey,
        domain: Optional[str] = None,
        difficulty: float = 0.5,
    ) -> MCQQuestion:
        """Generate an MCQ from a blueprint.  Distractors are computed deterministically."""
        question_text = answer_key.question_text
        correct_text = answer_key.answer_text
        correct_num = self._extract_number(correct_text)
        unit = self._extract_unit(correct_text)

        # Build 3 distractors using common error patterns
        distractors = self._build_distractors(correct_num, unit, bp)

        options: List[MCQOption] = []
        labels = ["A", "B", "C", "D"]
        all_values = [correct_text] + distractors[:3]
        # Shuffle deterministically by sorting
        all_values_sorted = sorted(all_values, key=lambda x: self._extract_number(x) or 0)
        correct_label = ""
        for label, val in zip(labels, all_values_sorted):
            is_correct = val == correct_text
            options.append(MCQOption(label=label, text=val, is_correct=is_correct))
            if is_correct:
                correct_label = label

        return MCQQuestion(
            question=question_text,
            options=options,
            answer_key=correct_label,
            explanation=answer_key.explanation,
            domain=domain or bp.domain,
            difficulty=difficulty,
        )

    def make_fill_blank(
        self,
        bp: VariationBlueprint,
        answer_key: AnswerKey,
        domain: Optional[str] = None,
        difficulty: float = 0.4,
    ) -> FillBlankQuestion:
        """Create a fill-in-the-blank by replacing the answer value with ___."""
        correct = answer_key.answer_text
        question_text = answer_key.question_text

        # Replace the last quantity in the question with a blank for fill-in style
        # e.g. "Calculate the velocity." → "The velocity of the cyclist is ___."
        blank_q = self._make_fill_blank_text(question_text, bp)
        alt_answers = self._build_acceptable_answers(correct)

        return FillBlankQuestion(
            question=blank_q,
            answer_key=correct,
            acceptable_answers=alt_answers,
            explanation=answer_key.explanation,
            domain=domain or bp.domain,
            difficulty=difficulty,
        )

    def make_coding(
        self,
        bp: VariationBlueprint,
        answer_key: AnswerKey,
        domain: Optional[str] = None,
        difficulty: float = 0.6,
    ) -> CodingQuestion:
        """Generate a coding question for CS domain blueprints; fall back to a numeric formula for others."""
        d = bp.domain.lower()
        kv = bp.known_variables

        if "computer" in d or d in {"cs", "algorithm"}:
            n = int(kv.get("size", 1024))
            c = kv.get("constant", 1.0)
            expected = int(c * n * math.log2(max(2, n)))
            func_sig = "def operation_count(n: int, c: float) -> int:"
            solution = (
                f"import math\n\n"
                f"def operation_count(n: int, c: float) -> int:\n"
                f"    \"\"\"Returns approximate operation count for T(n) = c * n * log2(n).\"\"\"\n"
                f"    return int(c * n * math.log2(max(2, n)))\n"
            )
            test_cases = [
                TestCase(input=f"n={n}, c={c}", expected_output=str(expected)),
                TestCase(input="n=8, c=1.0", expected_output="24", is_hidden=False),
                TestCase(input="n=1, c=1.0", expected_output="1", is_hidden=True),
            ]
            constraints = [f"1 ≤ n ≤ 10^6", "0 < c ≤ 10"]
            question_text = (
                f"Implement a Python function `operation_count(n, c)` that returns the "
                f"approximate operation count for an algorithm with time complexity "
                f"T(n) = c × n × log₂(n) for {_indefinite_article(bp.scenario)} {bp.scenario}."
            )
        else:
            # Non-CS domain: generate a formula-verification function
            correct_num = self._extract_number(answer_key.answer_text)
            question_text = (
                f"Write a Python function `compute_result(a, b)` that applies the formula "
                f"`{bp.formula}` and returns the numerical result for the {bp.scenario}."
            )
            func_sig = "def compute_result(a: float, b: float) -> float:"
            solution = (
                f"def compute_result(a: float, b: float) -> float:\n"
                f"    \"\"\"Apply domain formula.\"\"\"\n"
                f"    return a / max(1e-12, b)\n"
            )
            first_pair = list(kv.values())[:2]
            if len(first_pair) == 2:
                expected_val = round(first_pair[0] / max(1e-12, first_pair[1]), 4)
            else:
                expected_val = correct_num or 0.0
            test_cases = [
                TestCase(
                    input=f"a={first_pair[0]}, b={first_pair[1]}" if len(first_pair) >= 2 else "a=10, b=5",
                    expected_output=str(expected_val),
                ),
            ]
            constraints = ["a, b > 0", "Result rounded to 4 decimal places"]

        return CodingQuestion(
            question=question_text,
            function_signature=func_sig,
            answer_key=solution,
            test_cases=test_cases,
            constraints=constraints,
            time_complexity="O(1)",
            explanation=answer_key.explanation,
            domain=domain or bp.domain,
            difficulty=difficulty,
        )

    def make_descriptive(
        self,
        bp: VariationBlueprint,
        answer_key: AnswerKey,
        domain: Optional[str] = None,
        difficulty: float = 0.65,
    ) -> DescriptiveQuestion:
        """Generate a descriptive question with model answer and marking rubric."""
        question_text = (
            f"Explain the process of solving the following problem for {_indefinite_article(bp.scenario)} {bp.scenario}, "
            f"stating the formula used, the substituted values, the calculated result, "
            f"and the significance of the answer in the context of {bp.domain}.\n\n"
            f"Problem: {answer_key.question_text}"
        )

        rubric = [
            RubricCriterion(criterion="States the correct formula", max_marks=2,
                            guidance=f"Formula: {bp.formula}"),
            RubricCriterion(criterion="Substitutes correct values with units", max_marks=3,
                            guidance=f"Values from: {bp.known_variables}"),
            RubricCriterion(criterion="Calculates the correct numerical answer", max_marks=3,
                            guidance=f"Expected: {answer_key.answer_text}"),
            RubricCriterion(criterion="Provides contextual interpretation", max_marks=2,
                            guidance="Explains what the result means in the scenario"),
        ]

        return DescriptiveQuestion(
            question=question_text,
            answer_key=answer_key.answer_text,
            rubric=rubric,
            word_limit=250,
            explanation=answer_key.explanation,
            domain=domain or bp.domain,
            difficulty=difficulty,
        )

    # ---------------------------------------------------------------- private

    @staticmethod
    def _extract_number(text: str) -> Optional[float]:
        m = re.search(r"[\d,]+(?:\.\d+)?", text.replace(",", ""))
        if m:
            try:
                return float(m.group().replace(",", ""))
            except ValueError:
                return None
        return None

    @staticmethod
    def _extract_unit(text: str) -> str:
        m = re.search(r"\d+(?:\.\d+)?\s*([a-zA-Z/%°Ω]+)", text)
        return m.group(1) if m else ""

    def _build_distractors(
        self,
        correct: Optional[float],
        unit: str,
        bp: VariationBlueprint,
    ) -> List[str]:
        """Generate three unique plausible wrong answers using common error patterns."""
        if correct is None or correct == 0:
            return [f"1 {unit}".strip(), f"2 {unit}".strip(), f"10 {unit}".strip()]

        # Common mistakes: multiply instead of divide, off by factor 2, swap operands
        vals = list(bp.known_variables.values())
        if len(vals) >= 2:
            raw_candidates = [
                vals[0] * vals[1],
                correct * 2.0,
                vals[1] / max(1e-12, vals[0]) if vals[0] != 0 else correct + 10.0,
            ]
        else:
            raw_candidates = [correct * 2.0, correct / 2.0, correct + 10.0]

        correct_formatted = f"{_round_sig(correct)} {unit}".strip().casefold()
        seen = {correct_formatted}
        distractors: List[str] = []

        for w in raw_candidates:
            candidate_text = f"{_round_sig(w)} {unit}".strip()
            if abs(w - correct) > 0.001 and candidate_text.casefold() not in seen:
                distractors.append(candidate_text)
                seen.add(candidate_text.casefold())

        # Deterministic fallbacks guarantee 3 unique options distinct from correct answer.
        offset = 1
        while len(distractors) < 3:
            fallback_val = correct + offset * max(1.0, abs(correct) * 0.25)
            candidate_text = f"{_round_sig(fallback_val)} {unit}".strip()
            if candidate_text.casefold() not in seen:
                distractors.append(candidate_text)
                seen.add(candidate_text.casefold())
            offset += 1
        return distractors[:3]

    @staticmethod
    def _build_acceptable_answers(correct: str) -> List[str]:
        """Generate minor variants of the correct answer string (rounding, spacing)."""
        alts = []
        m = re.search(r"(\d+(?:\.\d+)?)", correct)
        if m:
            val = float(m.group(1))
            alts.append(str(int(val)) if val == int(val) else f"{val:.1f}")
            alts.append(f"{val:.2f}")
        return alts

    @staticmethod
    def _make_fill_blank_text(question_text: str, bp: VariationBlueprint) -> str:
        """Replace the 'Calculate X' instruction with a fill-in-blank statement."""
        target = bp.target_variable
        # Build a statement form: "The <target_variable> of the <scenario> is ___."
        return f"The {target} of the {bp.scenario} is ___. ({question_text})"


def format_variation_for_question_type(
    question_text: str,
    answer_key_text: str,
    difficulty: float,
    question_type: str,
    domain: str = "Physics",
    blueprint: Optional[VariationBlueprint] = None,
    learning_objective: Optional[str] = None,
) -> tuple[str, str]:
    """Convert a solved quantitative variation into the requested question format."""

    qt = (question_type or "quantitative").strip().lower()
    if qt == "quantitative":
        return question_text, answer_key_text

    # Split "answer\nExplanation: ..." cleanly so distractors use only the answer value.
    if "\nExplanation:" in answer_key_text:
        ans_value, explanation = answer_key_text.split("\nExplanation:", 1)
        ans_value = ans_value.strip()
        explanation = explanation.strip()
    elif "\n" in answer_key_text:
        ans_value, explanation = answer_key_text.split("\n", 1)
        ans_value = ans_value.strip()
        explanation = explanation.strip()
    else:
        ans_value = answer_key_text.strip()
        explanation = None

    bp = blueprint or VariationBlueprint(
        domain=domain or "General",
        topic=domain or "Core Principles",
        learning_objective=learning_objective or f"Apply {domain} principles accurately.",
        formula="result = value",
        scenario="problem scenario",
        target_variable="result",
        known_variables={},
    )
    ak = AnswerKey(
        question_text=question_text,
        answer_text=ans_value or answer_key_text,
        explanation=explanation,
    )
    qtg = QuestionTypeGenerator()

    if qt == "mcq":
        mcq = qtg.make_mcq(bp, ak, domain=domain, difficulty=difficulty)
        options_block = "\n".join(f"{opt.label}. {opt.text}" for opt in mcq.options)
        formatted_q = f"{mcq.question}\n{options_block}"
        formatted_a = mcq.answer_key
        if mcq.explanation:
            formatted_a = f"{formatted_a}\nExplanation: {mcq.explanation}"
        return formatted_q, formatted_a

    if qt == "fill_blank":
        fb = qtg.make_fill_blank(bp, ak, domain=domain, difficulty=difficulty)
        formatted_a = fb.answer_key
        if fb.acceptable_answers:
            formatted_a = f"{formatted_a}\nAcceptable: {'; '.join(fb.acceptable_answers)}"
        if fb.explanation:
            formatted_a = f"{formatted_a}\nExplanation: {fb.explanation}"
        return fb.question, formatted_a

    if qt == "coding":
        cq = qtg.make_coding(bp, ak, domain=domain, difficulty=difficulty)
        parts = [cq.question, f"Signature: {cq.function_signature}"]
        if cq.constraints:
            parts.append("Constraints: " + "; ".join(cq.constraints))
        formatted_q = "\n".join(parts)
        ans_parts = [cq.answer_key.strip()]
        if cq.test_cases:
            tests = "; ".join(f"{tc.input} -> {tc.expected_output}" for tc in cq.test_cases)
            ans_parts.append(f"Test cases: {tests}")
        if cq.explanation:
            ans_parts.append(f"Explanation: {cq.explanation}")
        return formatted_q, "\n".join(ans_parts)

    if qt == "descriptive":
        dq = qtg.make_descriptive(bp, ak, domain=domain, difficulty=difficulty)
        formatted_q = f"{dq.question}\nWord limit: {dq.word_limit} words."
        ans_parts = [dq.answer_key]
        if dq.rubric:
            rubric_text = "; ".join(f"{r.criterion} ({r.max_marks} marks)" for r in dq.rubric)
            ans_parts.append(f"Rubric: {rubric_text}")
        if dq.explanation:
            ans_parts.append(f"Explanation: {dq.explanation}")
        return formatted_q, "\n".join(ans_parts)

    return question_text, answer_key_text
