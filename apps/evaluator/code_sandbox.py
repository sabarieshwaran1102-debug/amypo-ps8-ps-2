"""
Secure, isolated coding-question execution & validation service.

Security design:
1. Untrusted generated or submitted Python code is NEVER executed directly on
   the host machine (no host exec(), eval(), or host python subprocess).
2. Stage A — Static AST Policy Check (always runs, zero execution):
   Parses Python AST to verify syntax and reject disallowed imports (os, sys,
   subprocess, socket, shutil, pathlib, ctypes, urllib, http, requests, etc.),
   dangerous builtins (eval, exec, compile, open, __import__, input, globals,
   locals, getattr, setattr, delattr), and dunder attribute escapes.
3. Stage B — Isolated Docker Container Execution (only when Docker CLI/daemon
   is available):
   Runs the test harness inside python:3.12-slim with:
     --rm --network none --read-only
     --tmpfs /tmp:rw,noexec,nosuid,size=64m
     --memory 128m --cpus 0.5 --pids-limit 32
     --cap-drop ALL --security-opt no-new-privileges
     --user 65534:65534
   Mounts a temporary directory read-only, enforces a hard wall-clock timeout,
   truncates stdout/stderr, and removes the temporary directory in finally.
4. When no OS/container sandbox backend is available, Stage B returns
   status="sandbox_unavailable" honestly alongside Stage A static findings.
   Execution failure or unavailability is NEVER treated as proof that a
   question itself is invalid.
"""

from __future__ import annotations

import ast
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, List, Optional

logger = logging.getLogger("amypo.code_sandbox")

# Disallowed modules that can touch filesystem, processes, network, or internals.
DISALLOWED_IMPORTS = frozenset({
    "os", "sys", "subprocess", "socket", "shutil", "pathlib", "ctypes",
    "urllib", "http", "https", "requests", "httpx", "ftplib", "smtplib",
    "multiprocessing", "threading", "signal", "resource", "pty", "fcntl",
    "importlib", "builtins", "inspect", "gc", "pickle", "marshal", "shelve",
    "tempfile", "glob", "io", "codecs", "webbrowser", "asyncio", "concurrent",
})

DISALLOWED_CALLS = frozenset({
    "eval", "exec", "compile", "open", "__import__", "input", "globals",
    "locals", "vars", "dir", "getattr", "setattr", "delattr", "breakpoint",
    "help", "exit", "quit",
})

DISALLOWED_ATTR_PREFIX = "__"

DEFAULT_MEMORY_LIMIT = "128m"
DEFAULT_CPU_LIMIT = "0.5"
DEFAULT_PIDS_LIMIT = 32
DEFAULT_TIMEOUT_SECONDS = 5.0
MAX_TIMEOUT_SECONDS = 15.0
MAX_CODE_BYTES = 32 * 1024
MAX_TEST_CASES = 50
MAX_OUTPUT_CHARS = 8192
SANDBOX_IMAGE = os.getenv("CODE_SANDBOX_IMAGE", "python:3.12-slim")
RESULT_SENTINEL = "__AMYPO_SANDBOX_JSON__:"


@dataclass
class StaticPolicyResult:
    passed: bool
    issues: List[str] = field(default_factory=list)
    functions_found: List[str] = field(default_factory=list)


@dataclass
class TestCaseInput:
    input: str
    expected_output: str
    is_hidden: bool = False


@dataclass
class TestCaseResult:
    index: int
    input: str
    expected_output: str
    actual_output: str
    passed: bool
    is_hidden: bool = False
    error: Optional[str] = None


@dataclass
class SandboxExecutionResult:
    status: str  # passed | failed | error | timeout | policy_rejected | sandbox_unavailable
    sandbox_backend: str  # docker | static_ast_only
    static_check: StaticPolicyResult
    test_results: List[TestCaseResult] = field(default_factory=list)
    passed_count: int = 0
    total_count: int = 0
    stdout: str = ""
    stderr: str = ""
    error_message: Optional[str] = None
    timed_out: bool = False
    duration_ms: float = 0.0
    limitations: List[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "sandbox_backend": self.sandbox_backend,
            "static_check": asdict(self.static_check),
            "test_results": [asdict(tr) for tr in self.test_results],
            "passed_count": self.passed_count,
            "total_count": self.total_count,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "error_message": self.error_message,
            "timed_out": self.timed_out,
            "duration_ms": round(self.duration_ms, 2),
            "limitations": self.limitations,
        }


def analyze_python_ast(code: str) -> StaticPolicyResult:
    """Safely validate syntax and block dangerous Python constructs without execution."""
    if not isinstance(code, str) or not code.strip():
        return StaticPolicyResult(passed=False, issues=["Code input cannot be empty."])
    if len(code.encode("utf-8")) > MAX_CODE_BYTES:
        return StaticPolicyResult(
            passed=False,
            issues=[f"Code exceeds maximum allowed size of {MAX_CODE_BYTES} bytes."],
        )

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return StaticPolicyResult(
            passed=False,
            issues=[f"SyntaxError on line {exc.lineno}: {exc.msg}"],
        )

    issues: List[str] = []
    functions: List[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            functions.append(node.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".", 1)[0]
                if root_mod in DISALLOWED_IMPORTS:
                    issues.append(f"Disallowed import '{alias.name}' (line {node.lineno}).")
        elif isinstance(node, ast.ImportFrom):
            root_mod = (node.module or "").split(".", 1)[0]
            if root_mod in DISALLOWED_IMPORTS:
                issues.append(f"Disallowed import from '{node.module}' (line {node.lineno}).")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in DISALLOWED_CALLS:
                issues.append(f"Disallowed call '{node.func.id}()' (line {node.lineno}).")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith(DISALLOWED_ATTR_PREFIX) and node.attr.endswith("__"):
                issues.append(f"Disallowed dunder attribute access '{node.attr}' (line {node.lineno}).")
        elif isinstance(node, ast.Name) and node.id in {"__builtins__", "__loader__", "__spec__"}:
            issues.append(f"Disallowed internal name '{node.id}' (line {node.lineno}).")

    return StaticPolicyResult(
        passed=len(issues) == 0,
        issues=issues,
        functions_found=functions,
    )


def _truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n...[truncated]"


def is_docker_sandbox_available() -> bool:
    """Return True only if Docker CLI exists and the daemon responds."""
    if shutil.which("docker") is None:
        return False
    try:
        proc = subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return proc.returncode == 0 and bool(proc.stdout.strip())
    except Exception:
        return False


def build_docker_run_command(
    *,
    mount_dir: Path,
    image: str = SANDBOX_IMAGE,
    memory_limit: str = DEFAULT_MEMORY_LIMIT,
    cpu_limit: str = DEFAULT_CPU_LIMIT,
    pids_limit: int = DEFAULT_PIDS_LIMIT,
) -> List[str]:
    """Construct hardened Docker command with zero network & minimal privileges."""
    return [
        "docker", "run", "--rm",
        "--network", "none",
        "--ipc", "none",
        "--read-only",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
        "--memory", memory_limit,
        "--memory-swap", memory_limit,
        "--cpus", cpu_limit,
        "--pids-limit", str(pids_limit),
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--user", "65534:65534",
        "-e", "PYTHONDONTWRITEBYTECODE=1",
        "-e", "PYTHONNOUSERSITE=1",
        "-v", f"{mount_dir.resolve()}:/sandbox:ro",
        "-w", "/sandbox",
        image,
        "python", "-I", "/sandbox/harness.py",
    ]


_HARNESS_TEMPLATE = r'''import json
import math
import sys

def _parse_args(expr):
    """Parse safe keyword/positional literal test arguments like 'n=8, c=1.0'."""
    expr = (expr or "").strip()
    if not expr:
        return [], {}
    import ast
    # Wrap as a dummy call to parse positional and keyword arguments safely.
    tree = ast.parse(f"_f({expr})", mode="eval")
    call = tree.body
    args = [ast.literal_eval(a) for a in call.args]
    kwargs = {kw.arg: ast.literal_eval(kw.value) for kw in call.keywords if kw.arg}
    return args, kwargs

def main():
    with open("/sandbox/payload.json", "r", encoding="utf-8") as fh:
        payload = json.load(fh)
    code = payload["code"]
    tests = payload.get("test_cases", [])
    func_name = payload.get("function_name")

    ns = {"__builtins__": {
        "abs": abs, "all": all, "any": any, "bool": bool, "dict": dict,
        "enumerate": enumerate, "float": float, "int": int, "len": len,
        "list": list, "max": max, "min": min, "pow": pow, "print": print,
        "range": range, "round": round, "set": set, "sorted": sorted,
        "str": str, "sum": sum, "tuple": tuple, "zip": zip,
        "__import__": lambda name, *a, **kw: __import__(name, *a, **kw) if name in {"math"} else (_ for _ in ()).throw(ImportError(f"Blocked import: {name}")),
    }}
    exec(compile(code, "<candidate>", "exec"), ns, ns)

    fn = ns.get(func_name) if func_name else None
    if fn is None:
        callables = [v for k, v in ns.items() if callable(v) and not k.startswith("_") and k != "__builtins__"]
        fn = callables[0] if callables else None

    results = []
    for idx, tc in enumerate(tests):
        expected = str(tc.get("expected_output", "")).strip()
        raw_in = str(tc.get("input", ""))
        try:
            if fn is None:
                raise RuntimeError("No callable function found in submitted code.")
            args, kwargs = _parse_args(raw_in)
            out = fn(*args, **kwargs)
            actual = str(out).strip()
            passed = actual == expected
            if not passed:
                try:
                    passed = math.isclose(float(actual), float(expected), rel_tol=1e-4, abs_tol=1e-4)
                except Exception:
                    pass
            results.append({
                "index": idx,
                "input": raw_in,
                "expected_output": expected,
                "actual_output": actual,
                "passed": bool(passed),
                "is_hidden": bool(tc.get("is_hidden", False)),
                "error": None,
            })
        except Exception as exc:
            results.append({
                "index": idx,
                "input": raw_in,
                "expected_output": expected,
                "actual_output": "",
                "passed": False,
                "is_hidden": bool(tc.get("is_hidden", False)),
                "error": f"{type(exc).__name__}: {exc}",
            })
    print("__AMYPO_SANDBOX_JSON__:" + json.dumps({"results": results}))

if __name__ == "__main__":
    main()
'''


def _infer_function_name(code: str, signature: Optional[str] = None) -> Optional[str]:
    if signature:
        m = re.search(r"\bdef\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(", signature)
        if m:
            return m.group(1)
    try:
        tree = ast.parse(code)
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                return node.name
    except SyntaxError:
        return None
    return None


class CodeSandboxService:
    """Validates and executes coding-question test cases in an isolated container."""

    def __init__(
        self,
        *,
        image: str = SANDBOX_IMAGE,
        memory_limit: str = DEFAULT_MEMORY_LIMIT,
        cpu_limit: str = DEFAULT_CPU_LIMIT,
        pids_limit: int = DEFAULT_PIDS_LIMIT,
    ) -> None:
        self.image = image
        self.memory_limit = memory_limit
        self.cpu_limit = cpu_limit
        self.pids_limit = pids_limit

    def health(self) -> dict[str, Any]:
        docker_ok = is_docker_sandbox_available()
        return {
            "docker_available": docker_ok,
            "mode": "docker_isolated" if docker_ok else "static_ast_only",
            "sandbox_image": self.image,
            "host_execution_allowed": False,
            "limits": {
                "memory": self.memory_limit,
                "cpus": self.cpu_limit,
                "pids_limit": self.pids_limit,
                "default_timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
                "max_timeout_seconds": MAX_TIMEOUT_SECONDS,
                "network": "none",
            },
        }

    def execute(
        self,
        code: str,
        test_cases: List[dict[str, Any]],
        *,
        function_signature: Optional[str] = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        force_docker_check: Optional[bool] = None,
    ) -> SandboxExecutionResult:
        t0 = time.perf_counter()
        bounded_timeout = max(0.5, min(float(timeout_seconds), MAX_TIMEOUT_SECONDS))
        base_note = (
            "Execution results validate submitted code against supplied test cases only; "
            "an execution failure or unavailable sandbox is not proof that the question itself is invalid."
        )

        if len(test_cases) > MAX_TEST_CASES:
            return SandboxExecutionResult(
                status="policy_rejected",
                sandbox_backend="static_ast_only",
                static_check=StaticPolicyResult(passed=False, issues=[f"Too many test cases ({len(test_cases)} > {MAX_TEST_CASES})."]),
                total_count=len(test_cases),
                error_message=f"Maximum allowed test cases exceeded ({MAX_TEST_CASES}).",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                limitations=[base_note],
            )

        static_res = analyze_python_ast(code)
        if not static_res.passed:
            return SandboxExecutionResult(
                status="policy_rejected",
                sandbox_backend="static_ast_only",
                static_check=static_res,
                total_count=len(test_cases),
                error_message="Code failed static AST security policy checks.",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                limitations=[base_note],
            )

        docker_ok = is_docker_sandbox_available() if force_docker_check is None else force_docker_check
        if not docker_ok:
            return SandboxExecutionResult(
                status="sandbox_unavailable",
                sandbox_backend="static_ast_only",
                static_check=static_res,
                total_count=len(test_cases),
                error_message=(
                    "Isolated Docker sandbox runtime is unavailable on this host. "
                    "Static AST validation passed; untrusted code was NOT executed on the host machine."
                ),
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                limitations=[
                    base_note,
                    "Install and start Docker to enable isolated container test-case execution.",
                ],
            )

        tmpdir = Path(tempfile.mkdtemp(prefix="amypo_sandbox_"))
        try:
            payload = {
                "code": code,
                "function_name": _infer_function_name(code, function_signature),
                "test_cases": test_cases,
            }
            (tmpdir / "payload.json").write_text(json.dumps(payload), encoding="utf-8")
            (tmpdir / "harness.py").write_text(_HARNESS_TEMPLATE, encoding="utf-8")

            # Guard against unexpected symlinks in temporary mount directory.
            for entry in tmpdir.iterdir():
                if entry.is_symlink():
                    raise ValueError("Symlinks are disallowed inside sandbox directory.")

            cmd = build_docker_run_command(
                mount_dir=tmpdir,
                image=self.image,
                memory_limit=self.memory_limit,
                cpu_limit=self.cpu_limit,
                pids_limit=self.pids_limit,
            )
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=bounded_timeout,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                return SandboxExecutionResult(
                    status="timeout",
                    sandbox_backend="docker",
                    static_check=static_res,
                    total_count=len(test_cases),
                    stdout=_truncate(str(exc.stdout or "")),
                    stderr=_truncate(str(exc.stderr or "")),
                    error_message=f"Execution timed out after {bounded_timeout:g}s.",
                    timed_out=True,
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                    limitations=[base_note],
                )

            raw_stdout = proc.stdout or ""
            stdout = _truncate(raw_stdout)
            stderr = _truncate(proc.stderr or "")
            if proc.returncode != 0:
                return SandboxExecutionResult(
                    status="error",
                    sandbox_backend="docker",
                    static_check=static_res,
                    total_count=len(test_cases),
                    stdout=stdout,
                    stderr=stderr,
                    error_message=f"Sandbox exited with non-zero code {proc.returncode}.",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                    limitations=[base_note],
                )

            sentinel_line = None
            for line in reversed(raw_stdout.splitlines()):
                if line.startswith(RESULT_SENTINEL):
                    sentinel_line = line[len(RESULT_SENTINEL):]
                    break
            # Fallback to last non-empty JSON line for backward compatibility with older harness output.
            if sentinel_line is None:
                non_empty = [ln for ln in raw_stdout.splitlines() if ln.strip()]
                sentinel_line = non_empty[-1] if non_empty else "{}"
            parsed = json.loads(sentinel_line)
            test_rows = [TestCaseResult(**row) for row in parsed.get("results", [])]
            passed_count = sum(1 for r in test_rows if r.passed)
            overall = "passed" if (test_rows and passed_count == len(test_rows)) else "failed"
            return SandboxExecutionResult(
                status=overall,
                sandbox_backend="docker",
                static_check=static_res,
                test_results=test_rows,
                passed_count=passed_count,
                total_count=len(test_rows),
                stdout=stdout,
                stderr=stderr,
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                limitations=[base_note],
            )
        except Exception as exc:
            logger.warning("Docker sandbox execution failed: %s", exc)
            return SandboxExecutionResult(
                status="error",
                sandbox_backend="docker",
                static_check=static_res,
                total_count=len(test_cases),
                error_message=f"Sandbox execution error: {type(exc).__name__}",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                limitations=[base_note],
            )
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
