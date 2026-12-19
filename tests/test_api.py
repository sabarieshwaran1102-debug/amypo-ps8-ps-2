"""
API Endpoint Unit Tests using FastAPI TestClient.
Tests official PS8 contract for /generate, /domains, /health.
"""

from fastapi.testclient import TestClient
from apps.api.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "version" in data
    assert "phase" in data


def test_domains_endpoint():
    response = client.get("/api/v1/domains")
    assert response.status_code == 200
    data = response.json()
    assert "domains" in data
    domains = data["domains"]
    # PS8 requires at least 5 selectable domains
    assert len(domains) >= 5
    domain_names = [d["name"] for d in domains]
    assert "Computer Science" in domain_names
    assert "Physics" in domain_names
    assert "Mathematics" in domain_names


def test_generate_endpoint_official_ps8_contract():
    payload = {
        "seed_question": "Calculate velocity when distance is 100m and time is 5 seconds.",
        "domain": "Physics",
        "count": 60
    }

    response = client.post("/api/v1/generate", json=payload)
    assert response.status_code == 200
    data = response.json()

    # Verify official PS8 response structure:
    # { "variations": [ { "question": "...", "answer_key": "...", "difficulty": 0.0 } ], "duplicate_rate": 0.0 }
    assert "variations" in data
    assert "duplicate_rate" in data
    assert len(data["variations"]) == 60
    assert isinstance(data["duplicate_rate"], float)

    first_item = data["variations"][0]
    assert "question" in first_item
    assert "answer_key" in first_item
    assert "difficulty" in first_item
    assert isinstance(first_item["difficulty"], float)


def test_generate_endpoint_rejects_more_than_60():
    response = client.post("/api/v1/generate", json={
        "seed_question": "Calculate velocity",
        "domain": "Physics",
        "count": 61,
    })
    assert response.status_code == 422


def test_review_and_export_routes_exist():
    reviews = client.get("/api/v1/reviews")
    assert reviews.status_code == 200

    missing_export = client.get("/api/v1/runs/not-a-run/export/json")
    assert missing_export.status_code == 404


def test_generate_endpoint_invalid_request():
    # Test empty seed question
    payload = {
        "seed_question": "",
        "domain": "Physics",
        "count": 60
    }
    response = client.post("/api/v1/generate", json=payload)
    assert response.status_code == 400

    # Test invalid count constraint
    payload_invalid_count = {
        "seed_question": "Valid seed question",
        "domain": "Physics",
        "count": -10
    }
    response_ic = client.post("/api/v1/generate", json=payload_invalid_count)
    assert response_ic.status_code == 422


def test_generate_endpoint_propagates_all_question_types():
    base = {
        "seed_question": "A car travels 300 m in 15 seconds. Calculate its velocity.",
        "domain": "Physics",
        "count": 2,
    }

    mcq = client.post("/api/v1/generate?question_type=mcq", json=base)
    assert mcq.status_code == 200
    mcq_q = mcq.json()["variations"][0]["question"]
    assert all(marker in mcq_q for marker in ("A. ", "B. ", "C. ", "D. "))
    assert mcq.json()["variations"][0]["answer_key"].splitlines()[0].strip() in {"A", "B", "C", "D"}

    fb = client.post("/api/v1/generate?question_type=fill_blank", json=base)
    assert fb.status_code == 200
    assert "___" in fb.json()["variations"][0]["question"]

    coding = client.post("/api/v1/generate?question_type=coding", json=base)
    assert coding.status_code == 200
    coding_item = coding.json()["variations"][0]
    assert "Signature:" in coding_item["question"]
    assert "def " in coding_item["answer_key"]

    desc = client.post("/api/v1/generate?question_type=descriptive", json=base)
    assert desc.status_code == 200
    desc_item = desc.json()["variations"][0]
    assert "Word limit:" in desc_item["question"]
    assert "Rubric:" in desc_item["answer_key"]

    quant = client.post("/api/v1/generate?question_type=quantitative", json=base)
    assert quant.status_code == 200
    assert "A. " not in quant.json()["variations"][0]["question"]
    assert "___" not in quant.json()["variations"][0]["question"]

    invalid = client.post("/api/v1/generate?question_type=unknown_type", json=base)
    assert invalid.status_code == 422
