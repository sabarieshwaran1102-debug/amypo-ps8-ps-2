"""
Regression & integration tests for the AMYPO Master System Upgrade (v2.0.0).

Uses isolated temporary SQLite databases — never touches data/amigo.db.
"""

import json
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from apps.api.database import Base, get_db
from apps.api.main import app
from apps.api.models import UserDB
from apps.api.repository import GenerationIntegrationRepository, GenerationRepository
from apps.api.security import (
    create_access_token,
    hash_password,
    validate_safe_upload_path,
    verify_password,
)
from apps.evaluator.answer_validator import (
    DefaultAnswerValidator,
    are_math_equivalent,
    are_quantities_equivalent,
    convert_to_si,
    validate_mcq_options,
)
from apps.generator.blueprint import DefaultBlueprintGenerator
from apps.generator.question_type_generator import QuestionTypeGenerator, _indefinite_article
from apps.generator.solver import DefaultAnswerSolver
from packages.common.config import settings
from packages.schemas.models import GenerationRequest


@pytest.fixture()
def isolated_client(tmp_path, monkeypatch):
    db_file = tmp_path / "master_upgrade_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    # Ensure background jobs also write to the isolated test DB
    monkeypatch.setattr("apps.orchestrator.jobs.SessionLocal", TestingSession)
    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as client:
        yield client, TestingSession
    app.dependency_overrides.pop(get_db, None)
    engine.dispose()


# ------------------------------------------------------------------ 1. PS8 quality & validators

def test_sympy_math_equivalence_and_unit_conversions():
    assert are_math_equivalent("2*(x + 3)", "2*x + 6") is True
    assert are_math_equivalent("1/2", "0.5") is True
    assert are_math_equivalent("x + 1", "x + 2") is False
    # Unsafe expressions rejected cleanly without executing code
    assert are_math_equivalent("__import__('os').system('echo 1')", "0") is False

    assert convert_to_si(72, "km/h")[1] == pytest.approx(20.0, rel=1e-4)
    assert are_quantities_equivalent(72, "km/h", 20, "m/s") is True
    assert are_quantities_equivalent(1.5, "km", 1500, "m") is True
    assert are_quantities_equivalent(10, "m", 10, "s") is None

    validator = DefaultAnswerValidator()
    # Converted unit answer should pass Stage 4 velocity sanity check
    assert validator.validate_answer("A car travels 300 m in 15 s. Calculate its velocity.", "72 km/h") is True
    # Wrong converted velocity should fail
    assert validator.validate_answer("A car travels 300 m in 15 s. Calculate its velocity.", "180 km/h") is False


def test_mcq_option_uniqueness_and_indefinite_article():
    assert _indefinite_article("aircraft") == "an"
    assert _indefinite_article("LED indicator") == "an"
    assert _indefinite_article("cyclist") == "a"
    assert _indefinite_article("unit price") == "a"

    parsed = SimpleNamespace(domain="Physics", concept="Kinematics")
    obj = SimpleNamespace(objective="Calculate velocity", blooms_level="Apply")
    bp = DefaultBlueprintGenerator().generate_blueprints(parsed, obj, 1)[0]
    bp.known_variables = {"distance": 4.0, "time": 2.0}
    ak = DefaultAnswerSolver().solve(bp)
    mcq = QuestionTypeGenerator().make_mcq(bp, ak, domain="Physics", difficulty=0.5)
    ok, reasons = validate_mcq_options([o.model_dump() for o in mcq.options], mcq.answer_key)
    assert ok, reasons
    # Duplicate option text must fail
    bad_opts = [
        {"label": "A", "text": "2 m/s", "is_correct": True},
        {"label": "B", "text": "2 m/s", "is_correct": False},
    ]
    ok_bad, _ = validate_mcq_options(bad_opts, "A")
    assert not ok_bad


# ------------------------------------------------------------------ 2. Official PS2 aliases & claim provenance

def test_verify_supports_official_ps2_aliases_and_claim_provenance(isolated_client):
    client, _ = isolated_client
    res = client.post(
        "/api/v1/verify",
        json={
            "response_text": "Velocity equals distance divided by time. For 300 m in 15 s, the velocity is 20 m/s.",
            "source_context": [
                "Velocity equals distance divided by time. An object traveling 300 m in 15 s has a velocity of 20 m/s."
            ],
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    for key in ("reliability_score", "hallucination_probability", "verdict", "flagged_spans", "score_calibration_note", "verified_at"):
        assert key in body
    assert body["claims"], "Expected extracted claims"
    first = body["claims"][0]
    assert first["verification_method"] == "deterministic"
    assert isinstance(first["supporting_evidence"], list)
    assert isinstance(first["contradicting_evidence"], list)
    assert first["verified_at"] is not None


# ------------------------------------------------------------------ 3. Persistent runs, candidate linkage, verification, approval, LMS export

def test_end_to_end_persistent_run_mcq_linkage_verify_approve_export(isolated_client):
    client, _ = isolated_client

    # Default response preserves exact 3-key official PS8 contract + exposes X-AMYPO-Run-Id header
    r_official = client.post(
        "/api/v1/generate?question_type=mcq",
        json={
            "seed_question": "A car travels 300 m in 15 s. Calculate its velocity.",
            "domain": "Physics",
            "count": 3,
        },
    )
    assert r_official.status_code == 200, r_official.text
    assert set(r_official.json().keys()) == {"variations", "duplicate_rate", "selection"}
    run_id = r_official.headers.get("X-AMYPO-Run-Id")
    assert run_id

    # Persisted run appears in GET /api/v1/runs and GET /api/v1/runs/{id}
    runs_res = client.get("/api/v1/runs")
    assert runs_res.status_code == 200
    assert any(item["id"] == run_id for item in runs_res.json()["items"])

    detail_res = client.get(f"/api/v1/runs/{run_id}")
    assert detail_res.status_code == 200
    assert detail_res.json()["question_type"] == "mcq"

    # Candidate linkage works even for formatted MCQ text!
    cands_res = client.get(f"/api/v1/runs/{run_id}/candidates?state=accepted")
    assert cands_res.status_code == 200
    cands = cands_res.json()["items"]
    assert len(cands) == 3
    assert all(c["candidate_id"] for c in cands), "MCQ candidates must retain candidate_id linkage"

    # Verify single candidate via PS8->PS2 endpoint
    target = cands[0]
    ver_res = client.post(
        f"/api/v1/runs/{run_id}/verify",
        json={"candidate_ids": [target["candidate_id"]], "force_rerun": True},
    )
    assert ver_res.status_code == 200, ver_res.text
    assert ver_res.json()["verified_count"] == 1

    # Verification history persists
    hist_res = client.get(f"/api/v1/runs/{run_id}/candidates/{target['candidate_id']}/verification-history")
    assert hist_res.status_code == 200
    assert len(hist_res.json()["history"]) >= 1

    # Approve one candidate, verify approved_only export filters accurately
    patch_res = client.patch(
        f"/api/v1/runs/{run_id}/candidates/{target['id']}",
        json={"approval_status": "approved"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["approval_status"] == "approved"

    exp_all = client.get(f"/api/v1/runs/{run_id}/export/json")
    exp_approved = client.get(f"/api/v1/runs/{run_id}/export/json?approved_only=true")
    exp_csv = client.get(f"/api/v1/runs/{run_id}/export/csv?approved_only=true")
    exp_lms = client.get(f"/api/v1/runs/{run_id}/export/lms?approved_only=true")
    assert len(exp_all.json()) == 3
    assert len(exp_approved.json()) == 1
    assert exp_approved.json()[0]["run_id"] == run_id
    assert "source_references" in exp_csv.text.splitlines()[0]
    assert exp_lms.json()["format"] == "amypo-lms-v1"
    assert exp_lms.json()["item_count"] == 1

    # Library search returns the persisted question
    lib_res = client.get(f"/api/v1/questions?domain=Physics&approval_status=approved")
    assert lib_res.status_code == 200
    assert lib_res.json()["total"] == 1

    # Build persistent assessment from source_variation_ids & reopen + approve
    assess_res = client.post(
        "/api/v1/assessment",
        json={
            "title": "Physics Approved Set",
            "domain": "Physics",
            "topic": "Kinematics",
            "source_variation_ids": [target["id"]],
        },
    )
    assert assess_res.status_code == 200, assess_res.text
    assess_id = assess_res.json()["id"]
    assert assess_res.json()["questions"][0]["source_candidate_id"] == target["candidate_id"]

    list_a = client.get("/api/v1/assessments")
    assert list_a.status_code == 200
    assert any(a["id"] == assess_id for a in list_a.json()["items"])

    upd_a = client.patch(f"/api/v1/assessments/{assess_id}", json={"approval_status": "approved", "title": "Approved Final Set"})
    assert upd_a.status_code == 200
    assert upd_a.json()["approval_status"] == "approved"
    assert upd_a.json()["title"] == "Approved Final Set"

    # Dashboard stats reflect exact real DB aggregates
    stats_res = client.get("/api/v1/dashboard/stats")
    assert stats_res.status_code == 200
    stats = stats_res.json()
    assert stats["totals"]["runs"] == 1
    assert stats["totals"]["approved_questions"] == 1
    assert stats["totals"]["assessments"] == 1


def test_include_run_metadata_and_auto_verify(isolated_client):
    client, _ = isolated_client
    res = client.post(
        "/api/v1/generate?include_run_metadata=true&auto_verify=true",
        json={
            "seed_question": "A resistor of 10 ohms carries 2 A. Calculate the voltage.",
            "domain": "Electrical Engineering",
            "count": 2,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["run_id"]
    assert body["accepted_count"] == 2
    assert body["verification_summary"] is not None


# ------------------------------------------------------------------ 4. Background generation job lifecycle

def test_generation_job_lifecycle_completes_and_persists(isolated_client):
    client, _ = isolated_client
    create_res = client.post(
        "/api/v1/generation-jobs",
        json={
            "seed_question": "A cyclist rides 240 m in 12 s. Calculate the velocity.",
            "domain": "Physics",
            "count": 3,
            "auto_verify": False,
        },
    )
    assert create_res.status_code == 202, create_res.text
    job_id = create_res.json()["id"]

    deadline = time.time() + 15
    final = None
    while time.time() < deadline:
        poll = client.get(f"/api/v1/generation-jobs/{job_id}")
        assert poll.status_code == 200
        data = poll.json()
        if data["status"] in {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}:
            final = data
            break
        time.sleep(0.15)
    assert final is not None, "Job did not finish within timeout"
    assert final["status"] == "COMPLETED"
    assert final["run_id"]
    assert final["accepted_count"] == 3


# ------------------------------------------------------------------ 5. Security, Auth, RBAC, Ownership & Hardening

def test_security_headers_cors_and_body_size_guard(isolated_client):
    client, _ = isolated_client
    res = client.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
    assert res.status_code == 200
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert res.headers.get("X-Request-Id")
    assert res.headers.get("access-control-allow-origin") == "http://localhost:5173"

    evil_origin = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert evil_origin.headers.get("access-control-allow-origin") != "https://evil.example"

    oversized = client.post(
        "/api/v1/verify",
        content=b"a" * (settings.max_request_body_bytes + 100),
        headers={"Content-Type": "application/json"},
    )
    assert oversized.status_code == 413


def test_auth_bcrypt_rbac_and_ownership(isolated_client, monkeypatch, tmp_path):
    client, _ = isolated_client
    hashed = hash_password("StrongPass123!")
    assert verify_password("StrongPass123!", hashed) is True
    assert verify_password("wrong", hashed) is False

    with pytest.raises(ValueError):
        validate_safe_upload_path(str(tmp_path), "../../etc/passwd.md", 10)
    with pytest.raises(ValueError):
        validate_safe_upload_path(str(tmp_path), "malware.exe", 10)

    # Register two instructors
    u1 = client.post("/api/v1/auth/register", json={"email": "a@amypo.edu", "username": "inst_a", "password": "Password123!", "role": "instructor"})
    u2 = client.post("/api/v1/auth/register", json={"email": "b@amypo.edu", "username": "inst_b", "password": "Password123!", "role": "instructor"})
    assert u1.status_code == 201 and u2.status_code == 201
    t1 = u1.json()["access_token"]
    t2 = u2.json()["access_token"]

    # Create private run as inst_a
    r1 = client.post(
        "/api/v1/generate?include_run_metadata=true",
        json={"seed_question": "A car moves 100 m in 5 s. Find velocity.", "domain": "Physics", "count": 1},
        headers={"Authorization": f"Bearer {t1}"},
    )
    assert r1.status_code == 200
    run_id = r1.json()["run_id"]

    # inst_b cannot access inst_a's private run
    denied = client.get(f"/api/v1/runs/{run_id}", headers={"Authorization": f"Bearer {t2}"})
    assert denied.status_code == 403

    # Enforce AUTH_ENABLED=true requires token
    monkeypatch.setattr(settings, "auth_enabled", True)
    unauth = client.get("/api/v1/runs")
    assert unauth.status_code == 401
    ok_auth = client.get("/api/v1/runs", headers={"Authorization": f"Bearer {t1}"})
    assert ok_auth.status_code == 200
