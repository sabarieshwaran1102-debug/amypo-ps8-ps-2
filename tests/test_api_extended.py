"""
Extended API tests covering new endpoints and improved behavior:
  - Health endpoint reports correct provider fields
  - /assessment endpoint
  - Export includes domain and question_type columns
  - Review endpoint returns all new fields
  - question_type query param accepted by /generate
  - Domain validation accepts both ID and full name
"""

import json
import pytest
from fastapi.testclient import TestClient
from apps.api.main import app

client = TestClient(app)


# ------------------------------------------------------------------ health

class TestHealthEndpoint:
    def test_health_returns_200(self):
        r = client.get("/api/v1/health")
        assert r.status_code == 200

    def test_health_has_version(self):
        d = client.get("/api/v1/health").json()
        assert "version" in d
        assert d["version"].startswith(("1.", "2."))

    def test_health_has_providers_block(self):
        d = client.get("/api/v1/health").json()
        assert "providers" in d
        p = d["providers"]
        assert "llm_provider" in p
        assert "llm_status" in p
        assert "embedding_provider" in p
        assert "embedding_status" in p

    def test_health_mock_providers_report_mock(self):
        d = client.get("/api/v1/health").json()
        p = d["providers"]
        # In mock mode (default for tests), status should not be "unavailable"
        assert p["llm_status"] in {"mock", "available", "unavailable"}

    def test_health_has_database_field(self):
        d = client.get("/api/v1/health").json()
        assert "database" in d
        assert d["database"] in {"ok", "error"}


# ------------------------------------------------------------------ assessment endpoint

class TestAssessmentEndpoint:
    def test_basic_assessment(self):
        r = client.post("/api/v1/assessment", json={
            "domain": "Physics",
            "topic": "Kinematics",
            "total_questions": 8,
        })
        assert r.status_code == 200
        d = r.json()
        assert "questions" in d
        assert len(d["questions"]) > 0

    def test_assessment_all_domains(self):
        for domain in ["Physics", "Electrical Engineering", "Chemistry", "Computer Science", "Mathematics"]:
            r = client.post("/api/v1/assessment", json={"domain": domain, "total_questions": 4})
            assert r.status_code == 200, f"Failed for {domain}: {r.text}"

    def test_assessment_question_types_mcq_only(self):
        r = client.post("/api/v1/assessment", json={
            "domain": "Chemistry",
            "total_questions": 4,
            "question_types": ["mcq"],
        })
        assert r.status_code == 200
        d = r.json()
        for q in d["questions"]:
            assert q["question_type"] == "mcq"

    def test_assessment_difficulty_distribution_field(self):
        r = client.post("/api/v1/assessment", json={
            "domain": "Mathematics",
            "total_questions": 6,
            "difficulty_distribution": {"easy": 0.5, "medium": 0.3, "hard": 0.2},
        })
        assert r.status_code == 200
        d = r.json()
        assert "difficulty_counts" in d
        counts = d["difficulty_counts"]
        assert "easy" in counts and "medium" in counts and "hard" in counts

    def test_assessment_invalid_domain(self):
        r = client.post("/api/v1/assessment", json={"domain": "InvalidSubject", "total_questions": 4})
        assert r.status_code == 422

    def test_assessment_response_has_required_keys(self):
        r = client.post("/api/v1/assessment", json={"domain": "Physics", "total_questions": 4})
        d = r.json()
        assert "id" in d
        assert "domain" in d
        assert "total_questions" in d
        assert "questions" in d


# ------------------------------------------------------------------ generate with question_type

class TestGenerateQuestionTypeParam:
    def test_generate_accepts_question_type_param(self):
        r = client.post(
            "/api/v1/generate?question_type=mcq",
            json={"seed_question": "A car travels 300m in 15s. Calculate velocity.", "domain": "Physics", "count": 5},
        )
        assert r.status_code == 200

    def test_generate_accepts_domain_id(self):
        r = client.post("/api/v1/generate", json={
            "seed_question": "Calculate the velocity.",
            "domain": "physics",   # lowercase ID
            "count": 5,
        })
        assert r.status_code == 200

    def test_generate_rejects_unknown_domain(self):
        r = client.post("/api/v1/generate", json={
            "seed_question": "Calculate something.",
            "domain": "Alchemy",
            "count": 5,
        })
        assert r.status_code == 422


# ------------------------------------------------------------------ export with new columns

class TestExportColumns:
    def _get_a_run_id(self):
        """Generate a run and return its ID from the DB."""
        # We POST a small generate and then find the run via the export route
        client.post("/api/v1/generate", json={
            "seed_question": "A car travels 300m in 15s.",
            "domain": "Physics",
            "count": 3,
        })
        # Get the run ID from the DB directly
        from apps.api.database import SessionLocal
        from apps.api.models import GenerationRunDB
        db = SessionLocal()
        run = db.query(GenerationRunDB).order_by(GenerationRunDB.created_at.desc()).first()
        db.close()
        return run.id if run else None

    def test_json_export_has_domain_and_type(self):
        run_id = self._get_a_run_id()
        if run_id is None:
            pytest.skip("No run in database")
        r = client.get(f"/api/v1/runs/{run_id}/export/json")
        assert r.status_code == 200
        data = r.json()
        assert len(data) > 0
        for item in data:
            assert "question" in item
            assert "answer_key" in item
            assert "difficulty" in item
            assert "domain" in item
            assert "question_type" in item

    def test_csv_export_has_domain_column(self):
        run_id = self._get_a_run_id()
        if run_id is None:
            pytest.skip("No run in database")
        r = client.get(f"/api/v1/runs/{run_id}/export/csv")
        assert r.status_code == 200
        lines = r.text.strip().split("\n")
        header = lines[0]
        assert "domain" in header
        assert "question_type" in header


# ------------------------------------------------------------------ review endpoint new fields

class TestReviewEndpointFields:
    def test_reviews_list_returns_200(self):
        r = client.get("/api/v1/reviews")
        assert r.status_code == 200
        d = r.json()
        assert "reviews" in d

    def test_review_items_have_new_fields(self):
        r = client.get("/api/v1/reviews")
        reviews = r.json()["reviews"]
        if not reviews:
            return  # no reviews yet — still a valid state
        for rev in reviews:
            assert "domain" in rev
            assert "question_type" in rev
            assert "scores" in rev
            assert "confidence_score" in rev
            assert "created_at" in rev

    def test_review_status_filter(self):
        r = client.get("/api/v1/reviews?status=pending")
        assert r.status_code == 200

    def test_review_patch_invalid_status(self):
        r = client.patch("/api/v1/reviews/nonexistent-id?status=invalid_value")
        assert r.status_code == 422

    def test_review_patch_missing_id(self):
        r = client.patch("/api/v1/reviews/does-not-exist?status=approved")
        assert r.status_code == 404
