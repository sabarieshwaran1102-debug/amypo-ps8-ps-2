"""Tests for the deterministic NLI benchmark evaluator."""

import json

import pytest

from apps.verification.nli_benchmark import (
    evaluate_nli_examples,
    load_nli_benchmark,
    run_nli_benchmark,
)
from apps.verification.nli_provider import (
    NLIProviderConfigurationError,
    NLIResult,
    TransformersNLIProvider,
    UnavailableNLIProvider,
)


class MockPredictionProvider:
    name = "mock-nli"

    def __init__(self, labels):
        self.labels = list(labels)
        self.calls = []

    def predict(self, premise, hypothesis):
        self.calls.append((premise, hypothesis))
        return NLIResult(
            label=self.labels.pop(0),
            score=0.75,
            provider=self.name,
            available=True,
        )


class ScriptedPredictionProvider:
    name = "scripted-nli"

    def __init__(self, actions):
        self.actions = list(actions)

    def predict(self, premise, hypothesis):
        action = self.actions.pop(0)
        if isinstance(action, BaseException):
            raise action
        return action


class FakeModel:
    def __init__(self, id2label):
        self.config = type("Config", (), {"id2label": id2label})()


def _examples():
    return [
        {"id": "e1", "domain": "Mathematics", "category": "x", "label": "entailment", "premise": "p1", "hypothesis": "h1"},
        {"id": "e2", "domain": "Mathematics", "category": "x", "label": "entailment", "premise": "p2", "hypothesis": "h2"},
        {"id": "c1", "domain": "Physics", "category": "x", "label": "contradiction", "premise": "p3", "hypothesis": "h3"},
        {"id": "n1", "domain": "Chemistry", "category": "x", "label": "neutral", "premise": "p4", "hypothesis": "h4"},
    ]


def test_evaluator_reports_accuracy_macro_metrics_and_confusion_matrix():
    report = evaluate_nli_examples(
        _examples(),
        MockPredictionProvider(["entailment", "contradiction", "contradiction", "neutral"]),
    )
    assert report["count"] == 4
    assert report["metrics"]["accuracy"] == 0.75
    assert report["metrics"]["macro_precision"] == pytest.approx(0.833333, abs=1e-6)
    assert report["metrics"]["macro_recall"] == pytest.approx(0.833333, abs=1e-6)
    assert report["metrics"]["precision"] == pytest.approx(0.833333, abs=1e-6)
    assert report["metrics"]["recall"] == pytest.approx(0.833333, abs=1e-6)
    assert report["metrics"]["macro_f1"] == pytest.approx(0.777778, abs=1e-6)
    assert report["metrics"]["per_label"]["entailment"] == {
        "precision": 1.0,
        "recall": 0.5,
        "f1": pytest.approx(0.666667, abs=1e-6),
    }
    assert report["metrics"]["confusion_matrix"]["entailment"]["contradiction"] == 1
    assert len(report["incorrect_predictions"]) == 1


def test_evaluator_preserves_premise_hypothesis_order_and_scores():
    provider = MockPredictionProvider(["neutral"])
    report = evaluate_nli_examples([_examples()[0]], provider)
    assert provider.calls == [("p1", "h1")]
    assert report["results"][0]["score"] == 0.75
    assert report["results"][0]["provider"] == "mock-nli"


def test_unavailable_prediction_is_not_scored():
    report = evaluate_nli_examples(_examples()[:1], UnavailableNLIProvider("no model"))
    assert report["status"] == "failed"
    assert report["evaluated_count"] == 0
    assert report["failed_count"] == 1
    assert report["failed_examples"][0]["id"] == "e1"
    assert "no model" in report["failed_examples"][0]["error"]
    assert report["metrics"] is None


def test_evaluator_preserves_successes_and_reports_partial_failures():
    report = evaluate_nli_examples(
        _examples(),
        ScriptedPredictionProvider(
            [
                NLIResult("entailment", 0.9, "scripted-nli", True),
                RuntimeError("temporary inference failure"),
                NLIResult("contradiction", 0.8, "scripted-nli", True),
                UnavailableNLIProvider("cached model unavailable").predict("p4", "h4"),
            ]
        ),
    )
    assert report["status"] == "partial"
    assert report["total_count"] == 4
    assert report["evaluated_count"] == 2
    assert report["failed_count"] == 2
    assert [row["id"] for row in report["results"]] == ["e1", "c1"]
    assert [row["id"] for row in report["failed_examples"]] == ["e2", "n1"]
    assert report["metrics"]["accuracy"] == 1.0


def test_evaluator_reports_complete_failure_without_inventing_predictions():
    report = evaluate_nli_examples(
        _examples()[:2],
        ScriptedPredictionProvider(
            [RuntimeError("first failure"), RuntimeError("second failure")]
        ),
    )
    assert report["status"] == "failed"
    assert report["total_count"] == 2
    assert report["evaluated_count"] == 0
    assert report["failed_count"] == 2
    assert report["results"] == []
    assert report["metrics"] is None
    assert {row["id"] for row in report["failed_examples"]} == {"e1", "e2"}


def test_configured_deberta_label_mapping_is_supported():
    model = FakeModel({0: "CONTRADICTION", 1: "ENTAILMENT", 2: "NEUTRAL"})
    assert TransformersNLIProvider._label_name(model, 0) == "contradiction"
    assert TransformersNLIProvider._label_name(model, 1) == "entailment"
    assert TransformersNLIProvider._label_name(model, 2) == "neutral"


@pytest.mark.parametrize(
    "mapping, message",
    [
        ({0: "LABEL_0", 1: "ENTAILMENT", 2: "NEUTRAL"}, "Unsupported NLI model label"),
        ({0: "ENTAILMENT", 1: "NEUTRAL"}, "must contain exactly"),
        ({"zero": "ENTAILMENT", 1: "CONTRADICTION", 2: "NEUTRAL"}, "non-integer"),
        ({0: "ENTAILMENT", "0": "CONTRADICTION", 1: "NEUTRAL"}, "duplicate"),
    ],
)
def test_invalid_model_label_mappings_raise_clear_configuration_errors(mapping, message):
    with pytest.raises(NLIProviderConfigurationError, match=message):
        TransformersNLIProvider._validated_label_mapping(FakeModel(mapping))


def test_dataset_has_36_examples_and_all_three_labels():
    examples = load_nli_benchmark("data/nli_benchmark.json")
    assert len(examples) == 36
    assert {example["label"] for example in examples} == {
        "entailment",
        "contradiction",
        "neutral",
    }
    assert {example["domain"] for example in examples} == {
        "Mathematics",
        "Physics",
        "Electrical Engineering",
        "Chemistry",
        "Computer Science",
    }


def test_audit_version_preserves_baseline_shape_with_clarified_big_o_case():
    baseline = load_nli_benchmark("data/nli_benchmark.json")
    corrected = load_nli_benchmark("data/nli_benchmark_v2.json")

    assert len(corrected) == len(baseline) == 36
    assert [example["id"] for example in corrected] == [example["id"] for example in baseline]
    assert corrected[4]["label"] == baseline[4]["label"] == "entailment"
    baseline_case = next(example for example in baseline if example["id"] == "edu-con-05")
    corrected_case = next(example for example in corrected if example["id"] == "edu-con-05")
    assert corrected_case["label"] == baseline_case["label"] == "contradiction"
    assert corrected_case["hypothesis"] != baseline_case["hypothesis"]
    assert "quadratic" in corrected_case["hypothesis"]


@pytest.mark.parametrize(
    "payload",
    [
        {"version": 1, "examples": []},
        {"version": 1, "examples": [{"id": "x"} for _ in range(30)]},
    ],
)
def test_malformed_benchmark_is_rejected(tmp_path, payload):
    path = tmp_path / "bad-nli.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        load_nli_benchmark(path)


def test_runner_with_mock_predictions_returns_report_without_model_loading(tmp_path):
    path = tmp_path / "mock-nli.json"
    examples = [
        {**example, "id": f"{example['id']}-{batch}"}
        for batch in range(8)
        for example in _examples()
    ]
    path.write_text(
        json.dumps({"version": 1, "examples": examples}),
        encoding="utf-8",
    )
    provider = MockPredictionProvider(["entailment"] * 32)
    report = run_nli_benchmark(path, provider=provider)
    assert report["status"] == "complete"
    assert report["count"] == 32
    assert report["metrics"]["accuracy"] == 0.5
    assert report["first_load_latency_ms"] == 0.0


def test_runner_preserves_partial_status_and_counts(tmp_path):
    path = tmp_path / "partial-nli.json"
    examples = [
        {**example, "id": f"{example['id']}-{batch}"}
        for batch in range(8)
        for example in _examples()
    ]
    path.write_text(
        json.dumps({"version": 1, "examples": examples}),
        encoding="utf-8",
    )
    actions = [NLIResult("entailment", 0.75, "scripted-nli", True)] * 31
    actions.append(RuntimeError("one example failed"))
    report = run_nli_benchmark(path, provider=ScriptedPredictionProvider(actions))

    assert report["status"] == "partial"
    assert report["total_count"] == 32
    assert report["evaluated_count"] == 31
    assert report["failed_count"] == 1
    assert len(report["results"]) == 31
    assert len(report["failed_examples"]) == 1
