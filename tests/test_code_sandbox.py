"""Security & functional tests for apps.evaluator.code_sandbox and API routes."""

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from apps.api.database import Base, get_db
from apps.api.main import app
from apps.evaluator.code_sandbox import (
    CodeSandboxService,
    analyze_python_ast,
    build_docker_run_command,
)


@pytest.fixture()
def isolated_client(tmp_path):
    db_file = tmp_path / "sandbox_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.pop(get_db, None)
    engine.dispose()


@pytest.mark.parametrize(
    "bad_code",
    [
        "import os\ndef f(x): return os.listdir('.')",
        "from subprocess import Popen\ndef f(x): return x",
        "import socket\ndef f(x): return x",
        "def f(x): return eval('1+1')",
        "def f(x): return exec('pass')",
        "def f(x): return open('/etc/passwd').read()",
        "def f(x): return __import__('os')",
        "def f(x): return x.__class__.__subclasses__()",
        "def f(x): return __builtins__",
        "def broken(: return 1",
    ],
)
def test_static_ast_policy_blocks_unsafe_or_invalid_code(bad_code):
    res = analyze_python_ast(bad_code)
    assert res.passed is False
    assert len(res.issues) >= 1


def test_static_ast_policy_allows_safe_math_solution():
    code = "import math\ndef operation_count(n: int, c: float) -> int:\n    return int(c * n * math.log2(max(2, n)))\n"
    res = analyze_python_ast(code)
    assert res.passed is True
    assert "operation_count" in res.functions_found


def test_docker_command_enforces_hard_isolation(tmp_path):
    cmd = build_docker_run_command(mount_dir=tmp_path)
    joined = " ".join(cmd)
    for flag in [
        "--rm",
        "--network none",
        "--read-only",
        "--tmpfs /tmp:rw,noexec,nosuid,size=64m",
        "--memory 128m",
        "--cpus 0.5",
        "--pids-limit 32",
        "--cap-drop ALL",
        "--security-opt no-new-privileges",
        "--user 65534:65534",
        "-I",
    ]:
        assert flag in joined, f"Missing isolation flag: {flag}"


def test_sandbox_never_executes_on_host_when_docker_unavailable():
    svc = CodeSandboxService()
    marker = Path.cwd() / "_should_never_exist_sandbox_marker.txt"
    code = f"def solve(x):\n    return x * 2\n"
    res = svc.execute(
        code,
        [{"input": "x=4", "expected_output": "8"}],
        force_docker_check=False,
    )
    assert res.status == "sandbox_unavailable"
    assert res.sandbox_backend == "static_ast_only"
    assert res.static_check.passed is True
    assert not marker.exists()
    assert any("not proof that the question itself is invalid" in lim for lim in res.limitations)


def test_sandbox_docker_execution_passed_and_timeout_mocked():
    svc = CodeSandboxService()
    code = "def add(a, b):\n    return a + b\n"
    fake_stdout = json.dumps({
        "results": [
            {"index": 0, "input": "a=2, b=3", "expected_output": "5", "actual_output": "5", "passed": True, "is_hidden": False, "error": None}
        ]
    })
    completed = subprocess.CompletedProcess(args=["docker"], returncode=0, stdout=fake_stdout, stderr="")
    with patch("apps.evaluator.code_sandbox.subprocess.run", return_value=completed):
        res = svc.execute(code, [{"input": "a=2, b=3", "expected_output": "5"}], force_docker_check=True)
    assert res.status == "passed"
    assert res.sandbox_backend == "docker"
    assert res.passed_count == 1
    assert res.total_count == 1

    with patch("apps.evaluator.code_sandbox.subprocess.run", side_effect=subprocess.TimeoutExpired(cmd=["docker"], timeout=1.0)):
        tres = svc.execute(code, [{"input": "a=2, b=3", "expected_output": "5"}], timeout_seconds=1.0, force_docker_check=True)
    assert tres.status == "timeout"
    assert tres.timed_out is True


def test_sandbox_api_endpoints_persist_and_link_to_candidate(isolated_client):
    h = isolated_client.get("/api/v1/sandbox/health")
    assert h.status_code == 200
    assert h.json()["host_execution_allowed"] is False

    # Policy-rejected code persisted
    bad = isolated_client.post(
        "/api/v1/coding/execute",
        json={
            "code": "import os\ndef f(): return os.getcwd()",
            "test_cases": [],
            "candidate_id": "cand-sec-1",
            "run_id": "run-sec-1",
        },
    )
    assert bad.status_code == 200, bad.text
    assert bad.json()["status"] == "policy_rejected"

    # Safe code without Docker returns sandbox_unavailable cleanly and persists
    safe = isolated_client.post(
        "/api/v1/coding/execute",
        json={
            "code": "def add(a, b):\n    return a + b\n",
            "test_cases": [{"input": "a=2, b=3", "expected_output": "5"}],
            "candidate_id": "cand-sec-1",
            "run_id": "run-sec-1",
        },
    )
    assert safe.status_code == 200, safe.text
    assert safe.json()["status"] in {"sandbox_unavailable", "passed"}

    hist = isolated_client.get("/api/v1/coding/executions/cand-sec-1")
    assert hist.status_code == 200
    assert len(hist.json()["executions"]) == 2
