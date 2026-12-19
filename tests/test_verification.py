from fastapi.testclient import TestClient
from uuid import uuid4

from apps.api.main import app
from apps.verification.claim_extractor import extract_claims
from apps.verification.service import VerificationService
from apps.verification.claim_extractor import extract_atomic_claims
from apps.verification.consistency import compare_samples


def test_claim_extraction_splits_independent_statements():
    assert extract_claims("The current is 2 A. The resistor is 6 ohms.") == [
        "The current is 2 A.", "The resistor is 6 ohms."
    ]


def test_empty_evidence_is_unsupported():
    report = VerificationService().verify("What is current?", "The current is 2 A.")
    assert report["evidence_count"] == 0
    assert report["claims"][0]["status"] == "unsupported"
    assert "No evidence" in report["limitations"][0]


def test_empty_or_malformed_passages_are_not_evidence():
    report = VerificationService().verify(
        "What is current?",
        "The current is 2 A.",
        evidence=[{}, {"metadata": {"source": "empty.md", "text": "   "}}, "not-a-passage"],
    )
    assert report["claims"][0]["status"] == "unsupported"
    assert report["claims"][0]["evidence"] is None
    assert report["evidence_count"] == 0


def test_matching_evidence_is_traceable():
    evidence = [{"id": "chunk-1", "metadata": {"source": "circuits.md", "section": "Ohm's law", "text": "Current is voltage divided by resistance."}}]
    report = VerificationService().verify("What is current?", "Current is voltage divided by resistance.", evidence=evidence)
    assert report["claims"][0]["status"] == "supported"
    assert report["claims"][0]["evidence"]["source"] == "circuits.md"


def test_atomic_claims_have_stable_ids_and_numeric_metadata():
    claims = extract_atomic_claims("Step 1: current is 2 A and voltage is 12 V.")
    assert claims[0].id == extract_atomic_claims("Step 1: current is 2 A and voltage is 12 V.")[0].id
    assert "2" in claims[0].numbers
    assert "A" in claims[0].units
    assert claims[0].step == 1


def test_numeric_contradiction_is_not_reported_as_support():
    report = VerificationService().verify(
        "What is current?", "The current is 3 A.",
        evidence=[{"id": "chunk-1", "metadata": {"source": "circuits.md", "text": "The current is 2 A."}}],
    )
    assert report["claims"][0]["status"] == "contradicted"
    assert report["claims"][0]["contradictions"][0]["type"] == "numeric"


def test_number_word_and_digit_mismatch_is_a_deterministic_contradiction():
    report = VerificationService().verify(
        "How many sides does a triangle have?",
        "A triangle has four sides.",
        evidence=[
            {
                "id": "triangle-fact",
                "metadata": {
                    "source": "geometry.md",
                    "text": "A triangle has 3 sides.",
                },
            }
        ],
    )

    assert report["claims"][0]["status"] == "contradicted"
    assert report["claims"][0]["contradictions"][0]["type"] == "numeric"


def test_number_words_are_compared_without_reordering_claim_or_evidence():
    report = VerificationService().verify(
        "How many sides does a triangle have?",
        "A triangle has three sides.",
        evidence=[
            {
                "id": "triangle-fact",
                "metadata": {
                    "source": "geometry.md",
                    "text": "A triangle has 4 sides.",
                },
            }
        ],
    )

    assert report["claims"][0]["status"] == "contradicted"


def test_equivalent_number_word_and_digit_are_not_a_contradiction():
    report = VerificationService().verify(
        "How many sides does a triangle have?",
        "A triangle has three sides.",
        evidence=[
            {
                "id": "triangle-fact",
                "metadata": {
                    "source": "geometry.md",
                    "text": "A triangle has 3 sides.",
                },
            }
        ],
    )

    assert report["claims"][0]["status"] == "supported"
    assert report["claims"][0]["contradictions"] == []


def test_invalid_citation_is_explicit():
    report = VerificationService().verify(
        "What is current?", "The current is 2 A [source:missing].",
        evidence=[{"id": "chunk-1", "metadata": {"source": "circuits.md", "text": "The current is 2 A."}}],
    )
    assert report["claims"][0]["citation"]["valid"] is False


def test_independent_consistency_separates_agreement_from_truth():
    result = compare_samples(["The current is 2 A.", "The current is 2 A.", "The current is 3 A."])
    assert result["sample_count"] == 3
    assert result["disagreements"]
    assert "not factual truth" in result["limitations"][0]


def test_api_validation_and_health():
    client = TestClient(app)
    assert client.get("/api/v1/verification/health").status_code == 200
    assert client.post("/api/v1/verify", json={"question": "", "answer": "x"}).status_code == 422


def test_verification_persists_and_can_be_retrieved():
    client = TestClient(app)
    response = client.post("/api/v1/verify", json={
        "question": "What is current?", "answer": "The current is 2 A.",
        "evidence": [{"id": "chunk-1", "metadata": {"source": "circuits.md", "text": "Current is voltage divided by resistance."}}],
    })
    assert response.status_code == 200
    verification_id = response.json()["id"]
    fetched = client.get(f"/api/v1/verification/{verification_id}")
    assert fetched.status_code == 200
    assert fetched.json()["claims"][0]["evidence"]["source"] == "circuits.md"


def test_verification_history_paginates_and_missing_id_is_404():
    client = TestClient(app)
    assert client.get("/api/v1/verification/history?page=1&page_size=1").status_code == 200
    assert client.get("/api/v1/verification/not-a-real-id").status_code == 404


def test_human_review_decision_is_audited():
    client = TestClient(app)
    created = client.post("/api/v1/verify", json={"question": "What is current?", "answer": "The current is 2 A."}).json()
    claim_id = created["claims"][0]["id"]
    reviewed = client.patch(f"/api/v1/verification/reviews/{claim_id}", json={"decision": "corrected", "notes": "Checked against lab record."})
    assert reviewed.status_code == 200
    history = client.get(f"/api/v1/verification/reviews/{claim_id}/history")
    assert history.status_code == 200
    assert history.json()["history"][0]["decision"] == "corrected"


def test_human_review_rejects_invalid_decision_and_missing_claim():
    client = TestClient(app)
    assert client.patch("/api/v1/verification/reviews/no-such-claim", json={"decision": "maybe"}).status_code == 422
    assert client.patch("/api/v1/verification/reviews/no-such-claim", json={"decision": "approved"}).status_code == 404


def test_evaluate_returns_explicit_metrics():
    client = TestClient(app)
    response = client.post("/api/v1/evaluate", json={"question": "What is 2+2?", "answer": "4", "reference_answer": "4"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["metrics"]["answer_correctness"] == 1.0
    assert payload["metrics"]["context_recall"] is None
    assert payload["metrics"]["answer_relevance"] == 0.0
    assert payload["report"]["reliability"]["verdict"] == "fabricated"


def test_repair_history_persists_multiple_attempts_and_original_content():
    client = TestClient(app)
    candidate_id = f"candidate-test-repair-history-{uuid4()}"
    original = {"candidate_id": candidate_id, "generation_job_id": "job-1", "original_question": "What is 2+2?", "original_answer": "5", "failed_validation": "answer", "failure_explanation": "Incorrect result", "affected_dimension": "numerical", "repair_strategy": "recompute", "repaired_question": "What is 2+2?", "repaired_answer": "4", "attempt_number": 1, "validation_result": {"answer_valid": True}}
    second = {**original, "repair_strategy": "regenerate", "repaired_answer": "4", "attempt_number": 2}
    assert client.post("/api/v1/repairs", json=original).status_code == 201
    assert client.post("/api/v1/repairs", json=second).status_code == 201
    response = client.get(f"/api/v1/repairs/{candidate_id}")
    assert response.status_code == 200
    repairs = response.json()["repairs"]
    assert [item["attempt_number"] for item in repairs] == [1, 2]
    assert all(item["original_answer"] == "5" for item in repairs)


def test_repair_history_missing_candidate_is_empty_and_invalid_data_rejected():
    client = TestClient(app)
    assert client.get("/api/v1/repairs/missing").json() == {"repairs": []}
    assert client.post("/api/v1/repairs", json={"candidate_id": "x"}).status_code == 422


def test_matching_claim_with_additional_evidence_numbers_is_not_contradicted():
    report = VerificationService().verify(
        "A car travels 300 m in 15 s. Calculate velocity.",
        "The velocity of the object is 20 m/s.",
        evidence=[
            {
                "id": "ev1",
                "metadata": {
                    "source": "kinematics_ref.md",
                    "text": "The velocity of the object is 20 m/s when traveling 300 m in 15 s.",
                },
            }
        ],
    )
    assert report["claims"][0]["status"] == "supported"
    assert report["claims"][0]["contradictions"] == []


def test_conflicting_unit_value_with_additional_evidence_numbers_is_contradicted():
    report = VerificationService().verify(
        "A car travels 300 m in 15 s. Calculate velocity.",
        "The velocity of the object is 25 m/s.",
        evidence=[
            {
                "id": "ev1",
                "metadata": {
                    "source": "kinematics_ref.md",
                    "text": "The velocity of the object is 20 m/s when traveling 300 m in 15 s.",
                },
            }
        ],
    )
    assert report["claims"][0]["status"] == "contradicted"
    assert report["claims"][0]["contradictions"][0]["type"] == "numeric"


def test_claim_with_non_overlapping_units_is_not_falsely_contradicted():
    report = VerificationService().verify(
        "Calculate velocity.",
        "The velocity of the object is 20 m/s.",
        evidence=[
            {
                "id": "ev1",
                "metadata": {
                    "source": "kinematics_ref.md",
                    "text": "The object traveled 300 m in 15 s.",
                },
            }
        ],
    )
    assert report["claims"][0]["contradictions"] == []


def test_unit_extraction_respects_word_boundaries():
    claims = extract_atomic_claims("The velocity of the object is 20 m/s.")
    assert claims[0].units == ("m/s",)

    triangle_claims = extract_atomic_claims("A triangle has 3 sides.")
    assert triangle_claims[0].units == ()


def test_verification_reviews_route_not_shadowed():
    client = TestClient(app)
    res = client.get("/api/v1/verification/reviews")
    assert res.status_code == 200
    body = res.json()
    assert "reviews" in body
    assert isinstance(body["reviews"], list)


def test_nli_provider_instance_is_cached(monkeypatch):
    from apps.verification.nli_provider import get_nli_provider, _CACHED_NLI_PROVIDERS

    monkeypatch.setenv("AMYPO_NLI_MODEL", "cross-encoder/nli-deberta-v3-small")
    monkeypatch.setenv("AMYPO_NLI_LOCAL_FILES_ONLY", "1")
    _CACHED_NLI_PROVIDERS.clear()
    first = get_nli_provider(allow_deterministic_fallback=False)
    second = get_nli_provider(allow_deterministic_fallback=False)
    assert first is second


def test_evaluation_uses_numeric_tolerance_and_reference_context():
    client = TestClient(app)
    response = client.post("/api/v1/evaluate", json={
        "question": "What is speed?", "answer": "Speed is 10 m/s.", "reference_answer": "10.0000001 m/s",
        "evidence": [{"id": "p", "metadata": {"text": "Speed is distance divided by time."}}],
        "reference_evidence": [{"id": "p", "metadata": {"text": "Speed is distance divided by time."}}],
    })
    assert response.status_code == 200
    metrics = response.json()["metrics"]
    assert metrics["answer_correctness"] == 1.0
    assert metrics["context_recall"] == 1.0
