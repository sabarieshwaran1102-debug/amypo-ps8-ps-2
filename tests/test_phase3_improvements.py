"""Phase 3 tests: PS2 role-aware numeric contradiction detection, caching, job recovery, sandbox hardening."""

from unittest.mock import patch
import json
import subprocess

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from apps.api.database import Base
from apps.api.models import GenerationJobDB
from apps.evaluator.code_sandbox import (
    CodeSandboxService,
    MAX_TEST_CASES,
    RESULT_SENTINEL,
    _HARNESS_TEMPLATE,
    build_docker_run_command,
)
from apps.orchestrator.jobs import recover_orphaned_jobs
from apps.verification.contradiction_detector import _numeric_entries, detect_contradictions
from apps.verification.service import VerificationService
from packages.common.providers.ollama_embedding_provider import (
    OllamaEmbeddingProvider,
    clear_embedding_cache,
    embedding_cache_stats,
)
from packages.common.rag import DefaultKnowledgeContextProvider


# ------------------------------------------------------------------ 1. PS2 numeric contradiction detection

def test_chemistry_formula_constant_100_percent_does_not_contradict_90_percent_answer():
    evidence = [
        {
            "id": "kb-chem-1",
            "metadata": {
                "source": "chemistry.md",
                "page": 2,
                "section": "Percent Yield",
                "text": (
                    "Stoichiometry: Percent yield equals (actual yield / theoretical yield) "
                    "multiplied by 100%. Actual and theoretical yields must share the same mass unit."
                ),
            },
        }
    ]
    report = VerificationService().verify(
        "Calculate the percent yield.",
        "90.00%\nStep 1: actual = 4.5 g, theoretical = 5.0 g.\nStep 2: yield% = (4.5 / 5.0) * 100 = 90.00%.",
        domain="Chemistry",
        evidence=evidence,
    )
    assert all(c["status"] != "contradicted" for c in report["claims"]), report["claims"]
    assert report["verdict"] != "misleading"


def test_chemistry_wrong_formula_constant_is_still_contradicted():
    evidence = [
        {
            "id": "kb-chem-1",
            "metadata": {
                "source": "chemistry.md",
                "text": "Percent yield equals (actual yield / theoretical yield) multiplied by 100%.",
            },
        }
    ]
    conflicts = detect_contradictions(
        {"text": "The percent yield formula equals actual divided by theoretical multiplied by 50%."},
        evidence,
    )
    assert len(conflicts) == 1
    assert conflicts[0]["type"] == "numeric"
    assert "50%" in conflicts[0]["reason"] and "100%" in conflicts[0]["reason"]


def test_scenario_percentage_conflict_is_contradicted():
    evidence = [{"id": "c1", "metadata": {"source": "lab.md", "text": "The reaction percent yield was 90%."}}]
    conflicts = detect_contradictions({"text": "The reaction percent yield was 75%."}, evidence)
    assert len(conflicts) == 1
    assert conflicts[0]["type"] == "numeric"
    assert conflicts[0]["source"] == "lab.md"
    assert conflicts[0]["claim_value"] == "75 %" or "75" in conflicts[0]["claim_value"]


def test_cs_log2_identifier_and_thousands_comma_do_not_false_contradict():
    evidence = [
        {
            "id": "kb-cs-1",
            "metadata": {
                "source": "computer_science.md",
                "page": 4,
                "section": "Asymptotic Analysis",
                "text": (
                    "Asymptotic Analysis: For divide-and-conquer models with operation count "
                    "T(n) = c * n * log2(n), doubling n scales operations slightly more than linearly."
                ),
            },
        }
    ]
    report = VerificationService().verify(
        "Estimate total operation count.",
        "approximately 10,240 operations",
        domain="Computer Science",
        evidence=evidence,
    )
    assert report["claims"][0]["status"] != "contradicted"
    assert report["verdict"] != "misleading"

    # Thousands separator parsed as single number
    entries = _numeric_entries("approximately 10,240 operations")
    assert any(e.value == 10240.0 and e.noun == "operations" for e in entries)

    # Genuine mismatch on comma-formatted numbers still contradicts
    conflicts = detect_contradictions(
        {"text": "The run performs 12,000 operations."},
        [{"id": "e1", "metadata": {"source": "bench.md", "text": "The run performs 10,240 operations."}}],
    )
    assert len(conflicts) == 1
    assert conflicts[0]["type"] == "numeric"


def test_si_unit_conversion_equivalence_and_conflict():
    ev = [{"id": "p1", "metadata": {"source": "kinematics.md", "page": 3, "section": "Speed", "text": "The vehicle travels at 20 m/s."}}]
    assert detect_contradictions({"text": "The vehicle velocity is 72 km/h."}, ev) == []

    conflicts = detect_contradictions({"text": "The vehicle velocity is 90 km/h."}, ev)
    assert len(conflicts) == 1
    assert conflicts[0]["type"] == "numeric"
    assert conflicts[0]["page"] == 3
    assert conflicts[0]["section"] == "Speed"
    assert conflicts[0]["chunk_id"] == "p1"
    assert "speed_ms" in conflicts[0]["reason"]
    assert conflicts[0]["excerpt"]


def test_rounding_tolerance_vs_genuine_error_and_integers():
    ev = [{"id": "r1", "metadata": {"source": "math.md", "text": "The speed is 3.3333 m/s."}}]
    assert detect_contradictions({"text": "The speed is 3.33 m/s."}, ev) == []
    assert len(detect_contradictions({"text": "The speed is 3.40 m/s."}, ev)) == 1

    ev_int = [{"id": "t1", "metadata": {"source": "geo.md", "text": "A triangle has 3 sides."}}]
    assert len(detect_contradictions({"text": "A triangle has 4 sides."}, ev_int)) == 1


def test_ratios_and_explanatory_examples():
    ev_ratio = [{"id": "r1", "metadata": {"source": "ratios.md", "text": "The gear ratio is 3:5."}}]
    assert detect_contradictions({"text": "The gear ratio is 3:5."}, ev_ratio) == []
    assert len(detect_contradictions({"text": "The gear ratio is 4:5."}, ev_ratio)) == 1

    ev_example = [{"id": "ex1", "metadata": {"source": "physics.md", "text": "Velocity is measured in m/s (e.g., 50 m/s for a racing car)."}}]
    assert detect_contradictions({"text": "The cyclist velocity is 20 m/s."}, ev_example) == []


# ------------------------------------------------------------------ 2. Embedding & RAG caches

def test_ollama_embedding_lru_cache_batches_only_misses():
    clear_embedding_cache()
    provider = OllamaEmbeddingProvider(model_name="nomic-embed-text:latest", expected_dimension=3)
    calls = []

    def fake_request(texts):
        calls.append(list(texts))
        return [[float(len(t)), 1.0, 2.0] for t in texts]

    with patch.object(provider, "_request_embeddings", side_effect=fake_request):
        v1 = provider.embed_text("alpha")
        v1_again = provider.embed_text("alpha")
        batch = provider.embed_batch(["alpha", "beta", "gamma"])

    assert v1 == v1_again == batch[0]
    assert calls == [["alpha"], ["beta", "gamma"]]
    stats = embedding_cache_stats()
    assert stats["hits"] == 2
    assert stats["misses"] == 3
    clear_embedding_cache()


def test_rag_context_cache_skips_errors_and_caches_hits():
    class CountingRetriever:
        def __init__(self):
            self.calls = 0
            self.should_fail = False

        def retrieve_with_status(self, query, top_k=3, domain=None):
            self.calls += 1
            if self.should_fail:
                return [], "RuntimeError: transient failure"
            return [{"id": "c1", "metadata": {"domain": domain, "text": "v = d / t", "source": "phy.md"}}], None

    retriever = CountingRetriever()
    provider = DefaultKnowledgeContextProvider(retriever=retriever, cache_ttl_seconds=60.0)

    c1 = provider.get_context("Physics", "Kinematics", "Apply")
    c2 = provider.get_context("Physics", "Kinematics", "Apply")
    assert retriever.calls == 1
    assert c1.retrieved_evidence == c2.retrieved_evidence
    # Returned copies must be isolated
    c1.retrieved_evidence[0]["metadata"]["text"] = "mutated"
    c3 = provider.get_context("Physics", "Kinematics", "Apply")
    assert c3.retrieved_evidence[0]["metadata"]["text"] == "v = d / t"

    # Failures must never be cached
    retriever.should_fail = True
    bad1 = provider.get_context("Chemistry", "Yield", "Apply")
    bad2 = provider.get_context("Chemistry", "Yield", "Apply")
    assert bad1.retrieval_status == "failed" and bad2.retrieval_status == "failed"
    assert retriever.calls == 3


# ------------------------------------------------------------------ 3. Orphaned background job recovery

def test_recover_orphaned_jobs_only_marks_non_terminal_rows(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'jobs.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    for jid, st in [
        ("j-queued", "QUEUED"),
        ("j-running", "RUNNING"),
        ("j-valid", "VALIDATING"),
        ("j-verify", "VERIFYING"),
        ("j-done", "COMPLETED"),
        ("j-cancel", "CANCELLED"),
    ]:
        db.add(GenerationJobDB(id=jid, domain="Physics", seed_question="Seed", requested_count=2, status=st))
    db.commit()
    db.close()

    count = recover_orphaned_jobs(Session)
    assert count == 4

    db = Session()
    statuses = {r.id: r.status for r in db.query(GenerationJobDB).all()}
    db.close()
    engine.dispose()

    assert statuses["j-queued"] == "FAILED"
    assert statuses["j-running"] == "FAILED"
    assert statuses["j-valid"] == "FAILED"
    assert statuses["j-verify"] == "FAILED"
    assert statuses["j-done"] == "COMPLETED"
    assert statuses["j-cancel"] == "CANCELLED"


# ------------------------------------------------------------------ 4. Coding sandbox Phase 3 hardening

def test_sandbox_sentinel_parsing_ipc_none_and_test_case_cap(tmp_path):
    cmd = build_docker_run_command(mount_dir=tmp_path)
    joined = " ".join(cmd)
    assert "--ipc none" in joined

    # Reject > 50 test cases
    svc = CodeSandboxService()
    too_many = [{"input": "x=1", "expected_output": "1"}] * (MAX_TEST_CASES + 1)
    res_cap = svc.execute("def f(x): return x", too_many, force_docker_check=False)
    assert res_cap.status == "policy_rejected"

    # Parse sentinel line even if candidate code printed arbitrary noisy stdout lines
    noisy_stdout = (
        "debug print from candidate\n"
        "not valid json {{{\n"
        + RESULT_SENTINEL
        + json.dumps({
            "results": [
                {"index": 0, "input": "a=2, b=3", "expected_output": "5", "actual_output": "5", "passed": True, "is_hidden": False, "error": None}
            ]
        })
        + "\n"
    )
    completed = subprocess.CompletedProcess(args=["docker"], returncode=0, stdout=noisy_stdout, stderr="")
    with patch("apps.evaluator.code_sandbox.subprocess.run", return_value=completed):
        res = svc.execute("def add(a, b):\n    print('hi')\n    return a + b\n", [{"input": "a=2, b=3", "expected_output": "5"}], force_docker_check=True)
    assert res.status == "passed"
    assert res.passed_count == 1

    # Confirm harness uses ast.literal_eval (not eval) for test inputs
    assert "ast.literal_eval" in _HARNESS_TEMPLATE
