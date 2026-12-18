"""Offline regression tests for formula-aligned Mathematics and CS blueprints."""
import math
from types import SimpleNamespace

import pytest

from packages.schemas.models import QuestionVariation
from apps.generator.blueprint import DefaultBlueprintGenerator, MATH_SCENARIO_CONFIG
from apps.generator.variation import _build_canonical_question
from apps.generator.solver import DefaultAnswerSolver
from apps.evaluator.blueprint_validator import DefaultBlueprintQuestionConsistencyValidator


@pytest.mark.parametrize("domain", ["Mathematics", "Computer Science"])
def test_sixty_blueprints_have_domain_valid_formula_and_distinct_parameters(domain):
    parsed = SimpleNamespace(domain=domain, concept="Core topic")
    objective = SimpleNamespace(objective="Apply the domain model", blooms_level="Apply")
    blueprints = DefaultBlueprintGenerator().generate_blueprints(parsed, objective, 60)
    assert len(blueprints) == 60
    assert len({(bp.scenario, tuple(sorted(bp.known_variables.items()))) for bp in blueprints}) == 60

    for bp in blueprints:
        question = _build_canonical_question(bp)
        answer = DefaultAnswerSolver().solve(bp)
        assert question
        assert answer.answer_text
        if domain == "Mathematics":
            key = bp.scenario.split(":", 1)[0]
            assert key in MATH_SCENARIO_CONFIG
            assert bp.formula == "result = parameter_a / parameter_b"
            assert key.split("_")[0] in question.casefold() or any(
                token in question.casefold()
                for token in ("cost", "map", "gear", "display", "recipe", "slope", "density", "assembly", "fuel", "solution")
            )
        else:
            assert bp.formula == "T(n) = c * n * log2(n)"
            assert "log₂(n)" in question
            assert "c =" in question


def test_math_context_mismatch_is_rejected():
    parsed = SimpleNamespace(domain="Mathematics", concept="Ratios and Proportions")
    objective = SimpleNamespace(objective="Calculate a ratio", blooms_level="Apply")
    bp = DefaultBlueprintGenerator().generate_blueprints(parsed, objective, 1)[0]
    key = bp.scenario.split(":", 1)[0]
    # Select a known, first scenario (unit price) and use a deliberately unrelated prompt.
    assert key == "unit_price"
    solver_answer = DefaultAnswerSolver().solve(bp)
    bad = QuestionVariation(
        question=(
            f"In a definite integral over a closed interval, parameter A = "
            f"{bp.known_variables['parameter_a']} and parameter B = "
            f"{bp.known_variables['parameter_b']}. Calculate A / B."
        ),
        answer_key=solver_answer.answer_text,
        domain="Mathematics",
        context_changes=bp.model_dump_json(),
    )
    valid, reasons = DefaultBlueprintQuestionConsistencyValidator().validate_blueprint_consistency(bad)
    assert not valid
    assert any("context does not match" in reason for reason in reasons)


def test_math_correct_scenario_and_answer_pass_validator():
    parsed = SimpleNamespace(domain="Mathematics", concept="Ratios and Proportions")
    objective = SimpleNamespace(objective="Calculate a unit rate", blooms_level="Apply")
    bp = DefaultBlueprintGenerator().generate_blueprints(parsed, objective, 1)[0]
    question = _build_canonical_question(bp)
    key = DefaultAnswerSolver().solve(bp)
    candidate = QuestionVariation(
        question=question,
        answer_key=key.answer_text + "\n" + (key.explanation or ""),
        domain="Mathematics",
        context_changes=bp.model_dump_json(),
    )
    valid, reasons = DefaultBlueprintQuestionConsistencyValidator().validate_blueprint_consistency(candidate)
    assert valid, reasons


def test_computer_science_wrong_numerical_answer_is_rejected():
    parsed = SimpleNamespace(domain="Computer Science", concept="Algorithm Analysis")
    objective = SimpleNamespace(objective="Estimate operation count", blooms_level="Analyze")
    bp = DefaultBlueprintGenerator().generate_blueprints(parsed, objective, 1)[0]
    question = _build_canonical_question(bp)
    correct = DefaultAnswerSolver().solve(bp)
    candidate = QuestionVariation(
        question=question,
        answer_key="999 operations",
        domain="Computer Science",
        context_changes=bp.model_dump_json(),
    )
    valid, reasons = DefaultBlueprintQuestionConsistencyValidator().validate_blueprint_consistency(candidate)
    assert not valid
    assert any("does not match blueprint result" in reason for reason in reasons)


def test_computer_science_correct_model_and_answer_pass_validator():
    parsed = SimpleNamespace(domain="Computer Science", concept="Algorithm Analysis")
    objective = SimpleNamespace(objective="Estimate operation count", blooms_level="Analyze")
    bp = DefaultBlueprintGenerator().generate_blueprints(parsed, objective, 1)[0]
    question = _build_canonical_question(bp)
    key = DefaultAnswerSolver().solve(bp)
    candidate = QuestionVariation(
        question=question,
        answer_key=key.answer_text + "\n" + (key.explanation or ""),
        domain="Computer Science",
        context_changes=bp.model_dump_json(),
    )
    valid, reasons = DefaultBlueprintQuestionConsistencyValidator().validate_blueprint_consistency(candidate)
    assert valid, reasons


def test_repaired_math_scenario_keeps_canonical_template_and_validation():
    """An 'alternative' repair label must not erase the Math scenario family."""
    parsed = SimpleNamespace(domain="Mathematics", concept="Ratios and Proportions")
    objective = SimpleNamespace(objective="Calculate a unit rate", blooms_level="Apply")
    bp = DefaultBlueprintGenerator().generate_blueprints(parsed, objective, 2)[1]
    bp.scenario = "alternative " + bp.scenario

    question = _build_canonical_question(bp)
    answer = DefaultAnswerSolver().solve(bp)
    candidate = QuestionVariation(
        question=question,
        answer_key=answer.answer_text + "\n" + (answer.explanation or ""),
        domain="Mathematics",
        context_changes=bp.model_dump_json(),
    )
    valid, reasons = DefaultBlueprintQuestionConsistencyValidator().validate_blueprint_consistency(candidate)
    assert valid, reasons
