"""Phase 4 readiness tests: WAL-safe backup/restore, auth/ownership isolation,
liveness/readiness probes, secret-scrubbing observability, and labelled PS2 evaluation."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.backup import (
    create_backup,
    list_backups,
    prune_backups,
    restore_backup,
    verify_backup,
)
from apps.api.database import SessionLocal, engine
from apps.api.main import app
from apps.api.models import Base, UserDB, VerificationClaimDB, VerificationRunDB
from apps.api.observability import build_event, scrub_payload
from apps.api.security import create_access_token, hash_password
from apps.verification.service import VerificationService
from packages.common.config import settings


def _make_wal_db(db_path: Path) -> Path:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT);")
        conn.execute("INSERT INTO items (name) VALUES ('alpha'), ('beta'), ('gamma');")
        conn.commit()
    finally:
        conn.close()
    return db_path


def test_wal_safe_backup_verify_restore_and_prune(tmp_path: Path):
    src_db = _make_wal_db(tmp_path / "source.db")
    backup_dir = tmp_path / "backups"
    chroma_dir = tmp_path / "chroma"
    chroma_dir.mkdir()
    (chroma_dir / "index.bin").write_bytes(b"chroma-data")

    created = create_backup(
        src_db,
        backup_dir,
        include_chroma=True,
        chroma_dir=chroma_dir,
        label="unit",
        retention_keep=5,
    )
    bundle_dir = Path(created["bundle_path"])
    assert created["integrity_check"].lower() == "ok"
    assert created["table_counts"]["items"] == 3
    assert created["chroma"]["included"] is True
    assert created["chroma"]["file_count"] == 1

    verified = verify_backup(bundle_dir)
    assert verified["valid"] is True
    assert verified["checksum_match"] is True

    # Non-destructive restore to an isolated target path
    restored_db = tmp_path / "restored.db"
    restored_chroma = tmp_path / "restored_chroma"
    restored = restore_backup(
        bundle_dir,
        restored_db,
        overwrite=False,
        target_chroma_dir=restored_chroma,
    )
    assert restored["restored"] is True
    assert restored["table_counts"]["items"] == 3
    assert (restored_chroma / "index.bin").read_bytes() == b"chroma-data"

    # Refuse overwrite unless explicitly requested
    with pytest.raises(FileExistsError):
        restore_backup(bundle_dir, restored_db, overwrite=False)

    # Tampered backup must fail verification and refuse restore
    tampered_db = bundle_dir / "source.db"
    tampered_db.write_bytes(tampered_db.read_bytes() + b"corrupt")
    bad = verify_backup(bundle_dir)
    assert bad["valid"] is False
    assert bad["checksum_match"] is False
    with pytest.raises(RuntimeError):
        restore_backup(bundle_dir, tmp_path / "should_not_exist.db")

    # Create additional valid backups and test retention pruning
    create_backup(src_db, backup_dir, include_chroma=False, label="unit", retention_keep=None)
    create_backup(src_db, backup_dir, include_chroma=False, label="unit", retention_keep=None)
    assert len(list_backups(backup_dir)) == 3
    removed = prune_backups(backup_dir, keep=1)
    assert len(removed) == 2
    assert len(list_backups(backup_dir)) == 1


def test_observability_scrubs_secrets_and_truncates():
    long_text = "x" * 700
    payload = scrub_payload({
        "password": "super-secret-password",
        "access_token": "jwt-token-value",
        "nested": {"api_key": "sk-123", "Authorization": "Bearer abc", "ok": "visible"},
        "note": long_text,
    })
    assert payload["password"] == "[REDACTED]"
    assert payload["access_token"] == "[REDACTED]"
    assert payload["nested"]["api_key"] == "[REDACTED]"
    assert payload["nested"]["Authorization"] == "[REDACTED]"
    assert payload["nested"]["ok"] == "visible"
    assert payload["note"].endswith("...[truncated]")

    event = build_event(
        "test.event",
        request_id="req-1",
        run_id="run-1",
        status="error",
        error_category="validation",
        secret_field="hide-me",
    )
    assert event["event"] == "test.event"
    assert event["request_id"] == "req-1"
    assert event["run_id"] == "run-1"
    assert event["secret_field"] == "[REDACTED]"
    assert json.dumps(event)


def test_health_live_and_ready_probes():
    client = TestClient(app)
    live = client.get("/api/v1/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "alive"

    ready = client.get("/api/v1/health/ready")
    assert ready.status_code == 200
    body = ready.json()
    assert body["ready"] is True
    components = body["components"]
    for key in ("api", "database", "llm_provider", "embedding_provider", "rag", "verification", "coding_sandbox"):
        assert key in components
    assert components["database"] == "ok"


def test_auth_and_ownership_isolation_phase4(monkeypatch):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    run_id = None
    claim_id = None
    try:
        for email in ("p4_alice@example.com", "p4_bob@example.com", "p4_admin@example.com"):
            existing = db.query(UserDB).filter(UserDB.email == email).first()
            if existing:
                db.delete(existing)
        db.commit()
        alice = UserDB(
            email="p4_alice@example.com",
            username="p4_alice",
            password_hash=hash_password("AlicePass123!"),
            role="instructor",
        )
        bob = UserDB(
            email="p4_bob@example.com",
            username="p4_bob",
            password_hash=hash_password("BobPass123!"),
            role="instructor",
        )
        admin = UserDB(
            email="p4_admin@example.com",
            username="p4_admin",
            password_hash=hash_password("AdminPass123!"),
            role="admin",
        )
        db.add_all([alice, bob, admin])
        db.commit()
        db.refresh(alice)
        db.refresh(bob)
        db.refresh(admin)

        run = VerificationRunDB(
            question="What is Ohm's law?",
            answer="V = I * R.",
            domain="Electrical Engineering",
            reliability_score=0.9,
            reliability_status="reliable",
            owner_id=alice.id,
        )
        db.add(run)
        db.flush()
        claim = VerificationClaimDB(
            run_id=run.id,
            claim="V = I * R.",
            status="supported",
            score=0.9,
            reason="Direct match",
            review_status="pending",
        )
        db.add(claim)
        db.commit()
        run_id = run.id
        claim_id = claim.id

        alice_headers = {"Authorization": f"Bearer {create_access_token(alice.id, alice.role, alice.email)}"}
        bob_headers = {"Authorization": f"Bearer {create_access_token(bob.id, bob.role, bob.email)}"}
        admin_headers = {"Authorization": f"Bearer {create_access_token(admin.id, admin.role, admin.email)}"}

        monkeypatch.setattr(settings, "auth_enabled", True)
        client = TestClient(app)

        # Unauthenticated blocked when AUTH_ENABLED=true
        assert client.get("/api/v1/verification/history").status_code == 401
        assert client.get(f"/api/v1/verification/{run_id}").status_code == 401
        assert client.get("/api/v1/verification/reviews").status_code == 401
        assert client.get("/api/v1/reviews").status_code == 401
        assert client.get("/api/v1/admin/backups").status_code == 401

        # Cross-user isolation: Bob cannot read Alice's report or see it in history/reviews
        assert client.get(f"/api/v1/verification/{run_id}", headers=bob_headers).status_code == 403
        bob_history = client.get("/api/v1/verification/history", headers=bob_headers).json()["items"]
        assert all(item["id"] != run_id for item in bob_history)
        bob_reviews = client.get("/api/v1/verification/reviews", headers=bob_headers).json()["reviews"]
        assert all(item["run_id"] != run_id for item in bob_reviews)

        # Owner (Alice) and admin can access
        assert client.get(f"/api/v1/verification/{run_id}", headers=alice_headers).status_code == 200
        assert client.get(f"/api/v1/verification/{run_id}", headers=admin_headers).status_code == 200
        assert client.get(f"/api/v1/verification/reviews/{claim_id}/history", headers=alice_headers).status_code == 200

        # Non-admin blocked from admin backups endpoint; admin allowed
        assert client.get("/api/v1/admin/backups", headers=alice_headers).status_code == 403
        assert client.get("/api/v1/admin/backups", headers=admin_headers).status_code == 200

        # Repairs require role when AUTH_ENABLED=true
        assert client.get("/api/v1/repairs/cand-1").status_code == 401
        assert client.get("/api/v1/repairs/cand-1", headers=alice_headers).status_code == 200

        # Backward compat when AUTH_ENABLED=false
        monkeypatch.setattr(settings, "auth_enabled", False)
        assert client.get("/api/v1/verification/history").status_code == 200
        assert client.get("/api/v1/admin/backups").status_code == 200
    finally:
        if claim_id is not None:
            db.query(VerificationClaimDB).filter(VerificationClaimDB.id == claim_id).delete()
        if run_id is not None:
            db.query(VerificationRunDB).filter(VerificationRunDB.id == run_id).delete()
        for email in ("p4_alice@example.com", "p4_bob@example.com", "p4_admin@example.com"):
            db.query(UserDB).filter(UserDB.email == email).delete()
        db.commit()
        db.close()


def test_ps2_labelled_evaluation_benchmark():
    """Deterministic labelled PS2 evaluation covering 8 claim categories."""
    svc = VerificationService()
    cases = [
        # (category, expected_positive_issue, question, answer, evidence)
        (
            "correct",
            False,
            "What is Ohm's law?",
            "Ohm's law states that voltage equals current multiplied by resistance.",
            [{"text": "Ohm's law states that voltage equals current multiplied by resistance.", "source": "EE Textbook"}],
        ),
        (
            "formula_constant",
            False,
            "What is the percentage yield if actual is 9 g and theoretical is 10 g?",
            "The percentage yield is 90%.",
            [{"text": "Percentage yield = (actual yield / theoretical yield) * 100%.", "source": "Chem Notes"}],
        ),
        (
            "incorrect_numeric",
            True,
            "What is the acceleration due to gravity on Earth?",
            "The acceleration due to gravity on Earth is 19.8 m/s^2.",
            [{"text": "The acceleration due to gravity on Earth is 9.8 m/s^2.", "source": "Physics Ref"}],
        ),
        (
            "contradicted_polarity",
            True,
            "Does resistance increase current at constant voltage?",
            "Increasing resistance increases electric current at constant voltage.",
            [{"text": "Increasing resistance does not increase electric current at constant voltage.", "source": "EE Ref"}],
        ),
        (
            "unsupported",
            True,
            "Who discovered penicillin?",
            "Penicillin was discovered by Isaac Newton in 1687.",
            [{"text": "Water boils at 100 C at standard atmospheric pressure.", "source": "General Sci"}],
        ),
        (
            "conflicting_sources",
            True,
            "What is the boiling point of liquid X?",
            "Liquid X boils at 85 C.",
            [
                {"text": "Liquid X boils at 85 C.", "source": "Source A"},
                {"text": "Liquid X boils at 120 C.", "source": "Source B"},
            ],
        ),
        (
            "missing_evidence",
            True,
            "What is the half-life of isotope Z?",
            "The half-life of isotope Z is 42 days.",
            [],
        ),
        (
            "ratio_match",
            False,
            "What is the gear ratio?",
            "The gear ratio is 3:1.",
            [{"text": "The output gear ratio is 3:1 for this transmission.", "source": "Mech Notes"}],
        ),
    ]

    tp = fp = tn = fn = 0
    for category, expect_issue, question, answer, evidence in cases:
        report = svc.verify(
            question=question,
            answer=answer,
            domain="General",
            evidence=evidence,
            allow_deterministic_nli_fallback=True,
        )
        statuses = [c["status"] for c in report["claims"]]
        predicted_issue = any(s != "supported" for s in statuses) or not statuses
        if expect_issue and predicted_issue:
            tp += 1
        elif not expect_issue and predicted_issue:
            fp += 1
        elif not expect_issue and not predicted_issue:
            tn += 1
        else:
            fn += 1

    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    f1 = (2 * precision * recall) / max(1e-9, precision + recall)
    fpr = fp / max(1, fp + tn)
    fnr = fn / max(1, fn + tp)

    assert precision >= 0.75, f"precision too low: {precision}"
    assert recall >= 0.75, f"recall too low: {recall}"
    assert f1 >= 0.75, f"f1 too low: {f1}"
    assert fpr <= 0.34, f"fpr too high: {fpr}"
    assert fnr <= 0.25, f"fnr too high: {fnr}"
