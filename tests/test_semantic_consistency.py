"""Tests for optional SelfCheckGPT-inspired semantic consistency."""

from apps.api.main import app
from apps.verification.consistency import (
    compare_samples_semantic,
    evaluate_claim_semantics,
)
from apps.verification.nli_provider import (
    NLIResult,
    TransformersNLIProvider,
    UnavailableNLIProvider,
)
from apps.verification.service import VerificationService
from fastapi.testclient import TestClient


class StubNLIProvider:
    name = "stub-nli"

    def __init__(self, labels):
        self.labels = list(labels)
        self.calls = []

    def predict(self, premise, hypothesis):
        self.calls.append((premise, hypothesis))
        label = self.labels.pop(0) if self.labels else "neutral"
        return NLIResult(
            label=label,
            score=0.9,
            provider=self.name,
            available=True,
        )


class FailingNLIProvider:
    name = "failing-nli"

    def predict(self, premise, hypothesis):
        raise RuntimeError("inference failed")


def test_semantic_entailment_contradiction_and_neutral_are_distinct():
    entailment = evaluate_claim_semantics(
        "Current is 2 A.",
        ["Current is 2 A."],
        provider=StubNLIProvider(["entailment"]),
    )
    contradiction = evaluate_claim_semantics(
        "Current is 2 A.",
        ["Current is 3 A."],
        provider=StubNLIProvider(["contradiction"]),
    )
    neutral = evaluate_claim_semantics(
        "Current is 2 A.",
        ["Resistance is 6 ohms."],
        provider=StubNLIProvider(["neutral"]),
    )
    assert entailment["label"] == "entailment"
    assert contradiction["label"] == "contradiction"
    assert neutral["label"] == "neutral"
    assert neutral["label"] != "contradiction"


def test_multiple_samples_use_majority_threshold_and_preserve_outcomes():
    provider = StubNLIProvider(["entailment", "entailment"])
    result = evaluate_claim_semantics(
        "The current is 2 A.",
        ["The current is 2 A.", "The current is 2 A."],
        provider=provider,
    )
    assert result["label"] == "entailment"
    assert result["samples_evaluated"] == 2
    assert result["aggregation"] == "majority_threshold"
    assert len(result["outcomes"]) == 2
    assert len(provider.calls) == 2


def test_empty_and_malformed_samples_are_insufficient_evidence():
    result = compare_samples_semantic(["", None, "   "])
    assert result["status"] == "insufficient_evidence"
    assert result["sample_count"] == 0
    assert result["invalid_sample_count"] == 3

    claim_result = evaluate_claim_semantics("Current is 2 A.", [])
    assert claim_result["label"] == "insufficient_evidence"
    assert claim_result["samples_evaluated"] == 0


def test_unavailable_model_is_explicit_when_fallback_is_disabled():
    result = evaluate_claim_semantics(
        "Current is 2 A.",
        ["Current is 2 A."],
        provider=UnavailableNLIProvider("model missing"),
        allow_deterministic_fallback=False,
    )
    assert result["label"] == "unavailable"
    assert result["outcomes"][0]["available"] is False
    assert "model missing" in result["outcomes"][0]["error"]


def test_inference_failure_is_returned_as_unavailable_without_crashing():
    result = evaluate_claim_semantics(
        "Current is 2 A.",
        ["Current is 2 A."],
        provider=FailingNLIProvider(),
        allow_deterministic_fallback=False,
    )
    assert result["label"] == "unavailable"
    assert "inference failed" in result["outcomes"][0]["error"]


def test_deterministic_fallback_is_labeled_and_does_not_claim_truth():
    result = compare_samples_semantic(
        ["Current is 2 A.", "Current is 2 A."],
        provider=UnavailableNLIProvider("local checkpoint missing"),
        allow_deterministic_fallback=True,
    )
    assert result["status"] == "available"
    assert result["claim_results"][0]["label"] == "entailment"
    assert result["claim_results"][0]["outcomes"][0]["provider"] == "deterministic-nli-fallback"
    assert any("not factual truth" in text for text in result["limitations"])


def test_transformers_provider_is_lazy_and_local_only_by_default():
    provider = TransformersNLIProvider(local_files_only=True)
    assert provider.loaded is False
    assert provider.local_files_only is True


def test_verification_adds_semantic_results_without_replacing_deterministic_status():
    provider = StubNLIProvider(["entailment"])
    report = VerificationService().verify(
        "What is current?",
        "The current is 2 A.",
        evidence=[
            {
                "id": "chunk-1",
                "metadata": {
                    "source": "circuits.md",
                    "text": "The current is 2 A.",
                },
            }
        ],
        semantic_consistency=True,
        nli_provider=provider,
    )
    claim = report["claims"][0]
    assert claim["status"] == "supported"
    assert claim["semantic_consistency"]["label"] == "entailment"
    assert claim["evidence"]["source"] == "circuits.md"
    assert report["semantic_consistency"]["enabled"] is True


def test_consistency_api_keeps_legacy_shape_and_adds_opt_in_semantics():
    client = TestClient(app)
    legacy = client.post(
        "/api/v1/verification/consistency",
        json={"samples": ["Current is 2 A.", "Current is 2 A."]},
    )
    assert legacy.status_code == 200
    assert "semantic_consistency" not in legacy.json()

    semantic = client.post(
        "/api/v1/verification/consistency",
        json={
            "samples": ["Current is 2 A.", "Current is 2 A."],
            "semantic": True,
            "allow_deterministic_nli_fallback": True,
        },
    )
    assert semantic.status_code == 200
    payload = semantic.json()
    assert "semantic_consistency" in payload
    assert payload["semantic_consistency"]["sample_count"] == 2


def test_verify_api_accepts_opt_in_semantic_consistency():
    client = TestClient(app)
    response = client.post(
        "/api/v1/verify",
        json={
            "question": "What is current?",
            "answer": "The current is 2 A.",
            "evidence": [
                {
                    "id": "chunk-semantic",
                    "metadata": {"source": "circuits.md", "text": "The current is 2 A."},
                }
            ],
            "semantic_consistency": True,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["claims"][0]["status"] == "supported"
    assert "semantic_consistency" in payload["claims"][0]
