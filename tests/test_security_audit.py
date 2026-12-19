"""Phase 2 security, RBAC, contract, and resilience audit tests."""

import time
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from apps.api.database import Base, get_db
from apps.api.main import _RATE_BUCKETS, app
from apps.api.security import create_access_token
from packages.common.config import settings


@pytest.fixture()
def sec_client(tmp_path):
    db_file = tmp_path / "sec_audit.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    _RATE_BUCKETS.clear()
    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as client:
        yield client
    _RATE_BUCKETS.clear()
    app.dependency_overrides.pop(get_db, None)
    engine.dispose()


def test_jwt_tampering_and_expiry_rejected(sec_client, monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    # Tampered signature
    tok = create_access_token("u-1", "alice", "instructor", ttl_minutes=10)
    tampered = tok[:-2] + ("AA" if tok[-2:] != "AA" else "BB")
    r1 = sec_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tampered}"})
    assert r1.status_code == 401

    # Expired token
    expired = create_access_token("u-1", "alice", "instructor", ttl_minutes=-1)
    r2 = sec_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert r2.status_code == 401

    # Missing bearer token
    r3 = sec_client.get("/api/v1/runs")
    assert r3.status_code == 401


def test_admin_self_assignment_blocked_after_first_admin(sec_client):
    r1 = sec_client.post(
        "/api/v1/auth/register",
        json={"email": "admin1@amypo.edu", "username": "admin1", "password": "Password123!", "role": "admin"},
    )
    assert r1.status_code == 201
    r2 = sec_client.post(
        "/api/v1/auth/register",
        json={"email": "admin2@amypo.edu", "username": "admin2", "password": "Password123!", "role": "admin"},
    )
    assert r2.status_code == 403


def test_sql_injection_and_xss_payloads_handled_safely(sec_client):
    sqli = "' OR '1'='1; DROP TABLE generation_runs; --"
    r1 = sec_client.get("/api/v1/questions", params={"search": sqli})
    assert r1.status_code == 200
    assert r1.json()["total"] == 0

    r2 = sec_client.get("/api/v1/runs", params={"search": sqli})
    assert r2.status_code == 200
    assert r2.json()["total"] == 0

    # Verify JSON API returns application/json with nosniff header even for script input
    xss = "<script>alert(1)</script>"
    r3 = sec_client.post(
        "/api/v1/verify",
        json={"question": xss, "answer": f"Claim {xss} is unsupported.", "evidence": []},
    )
    assert r3.status_code == 200
    assert r3.headers["content-type"].startswith("application/json")
    assert r3.headers["x-content-type-options"] == "nosniff"
    assert r3.headers["x-frame-options"] == "DENY"


def test_rate_limiter_enforces_429_when_enabled(sec_client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_per_minute", 3)
    codes = [sec_client.get("/api/v1/domains").status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200]
    assert 429 in codes[3:]


def test_ps8_default_contract_headers_and_ps2_heuristic_disclaimer(sec_client):
    r_gen = sec_client.post(
        "/api/v1/generate",
        json={
            "seed_question": "A runner moves 100 m in 10 s. Calculate velocity.",
            "domain": "Physics",
            "count": 2,
        },
    )
    assert r_gen.status_code == 200
    assert set(r_gen.json().keys()) == {"variations", "duplicate_rate", "selection"}
    for h in [
        "x-amypo-run-id",
        "x-amypo-status",
        "x-amypo-accepted-count",
        "x-amypo-rejected-count",
        "x-amypo-verification-status",
        "x-request-id",
    ]:
        assert h in r_gen.headers, f"Missing header {h}"

    r_ver = sec_client.post(
        "/api/v1/verify",
        json={"response_text": "Light travels at 300000 km/s in vacuum."},
    )
    assert r_ver.status_code == 200
    note = r_ver.json().get("score_calibration_note", "").lower()
    assert "not" in note and "calibrated" in note
