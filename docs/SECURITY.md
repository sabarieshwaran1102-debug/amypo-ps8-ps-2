# AMYPO Security Overview (v2.0.0)

## Controls Implemented

1. **CORS Allowlist (`apps/api/main.py`, `packages/common/config.py`)**
   - Replaced invalid credentialed wildcard (`allow_origins=["*"]`) with explicit `CORS_ORIGINS` env allowlist (defaults to local dev ports `5173`, `4173`, `3000`).
   - Exposes only required headers (`X-Request-Id`, `X-AMYPO-Run-Id`, `X-AMYPO-Status`, `X-AMYPO-Accepted-Count`, `X-AMYPO-Rejected-Count`, `X-AMYPO-Verification-Status`).
2. **Security Response Headers**
   - `X-Content-Type-Options: nosniff`
   - `X-Frame-Options: DENY`
   - `Referrer-Policy: strict-origin-when-cross-origin`
   - `Permissions-Policy: camera=(), microphone=(), geolocation=()`
   - Correlation `X-Request-Id` on every response.
3. **Request Limits & Optional Rate Limiting**
   - `Content-Length` payload guard (`MAX_REQUEST_BODY_BYTES`, default `2 MiB`) returns HTTP `413`.
   - Optional per-client sliding-window rate limiter (`RATE_LIMIT_ENABLED`, default `false` in dev, `true` in `docker-compose.yml`; returns `429` + `Retry-After: 60`).
4. **Safe Error Handling**
   - Global exception handler logs stack traces server-side and returns generic `{"detail": "An internal server error occurred.", "request_id": ...}`.
   - In `APP_ENV=production`, `POST /api/v1/generate` suppresses raw exception strings; in dev/test, returns concise single-line sanitized messages (`<=240` chars).
5. **Authentication, RBAC & Ownership (`apps/api/security.py`)**
   - Password hashing via `bcrypt` (minimum 8 characters).
   - Signed HS256 bearer tokens using stdlib `hmac` + `hashlib` (`SECRET_KEY`, configurable `TOKEN_TTL_MINUTES`).
   - Roles: `admin`, `instructor`, `reviewer`. Self-assignment of `admin` blocked once an admin exists.
   - Ownership checks (`ensure_owner_or_admin`) enforce `403` when another non-admin user requests a private run, job, or assessment.
   - `AUTH_ENABLED` defaults to `false` so unauthenticated official PS8/PS2 evaluations stay backward compatible. Enable `AUTH_ENABLED=true` with a strong persistent `SECRET_KEY` in multi-user deployments.
6. **Input, Code & File-Path Safety**
   - SymPy equivalence checking (`are_math_equivalent`) uses a strict character regex whitelist and restricted `local_dict`; never calls `eval()`.
   - Generated coding questions are never executed on the host machine.
   - `validate_safe_upload_path()` rejects null bytes, `..`, `/`, `\`, disallowed extensions, and files over `10 MiB`.
7. **Container Hardening (`Dockerfile`, `FRONTEND/Dockerfile`, `.dockerignore`)**
   - API runs as non-root user `amypo` (UID `10001`).
   - `.dockerignore` excludes `.git`, `.venv`, `.env*` (except `.env.example`), `data/amigo.db*`, `data/chroma`, `data/fine_tuning_dataset.jsonl`, `node_modules`, and `dist`.
   - Frontend Nginx adds `X-Content-Type-Options`, `X-Frame-Options`, and `Referrer-Policy`.
8. **Sandboxed Coding Question Execution (`apps/evaluator/code_sandbox.py`)**
   - Untrusted generated/submitted Python code is **never** executed directly on the host machine.
   - Stage A static AST policy blocks disallowed imports (`os`, `sys`, `subprocess`, `socket`, `pathlib`, `ctypes`, `urllib`, `http`, `requests`, `importlib`, etc.), dangerous calls (`eval`, `exec`, `compile`, `open`, `__import__`, `getattr`, `setattr`, `delattr`, `globals`, `locals`), and dunder attribute escapes (`__class__`, `__subclasses__`, etc.).
   - Stage B Docker command enforces `--rm --network none --ipc none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m --memory 128m --memory-swap 128m --cpus 0.5 --pids-limit 32 --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 -I`.
   - Phase 3 added `MAX_TEST_CASES=50` enforcement inside `execute()`, symlink rejection on mounted temp directories, and `__AMYPO_SANDBOX_JSON__:` sentinel-delimited harness output parsing (preventing noisy candidate `print()` output from spoofing or breaking result parsing).
   - Returns `status: "sandbox_unavailable"` honestly when Docker is absent.

## Phase 2 Security Audit Test Coverage (`tests/test_security_audit.py` + `tests/test_code_sandbox.py`)

- Tampered JWT signature (`401`), expired JWT (`401`), missing token with `AUTH_ENABLED=true` (`401`).
- Duplicate admin self-registration blocked (`403`).
- Record ownership isolation (`403` across two instructors in `test_master_upgrade.py`).
- SQL injection strings parameterized safely (`0` rows, no DB mutation).
- XSS input returned strictly as `application/json` with `X-Content-Type-Options: nosniff` and `X-Frame-Options: DENY`.
- Rate limiter returns `429` when `RATE_LIMIT_ENABLED=true`; oversized payloads return `413`.
- Static AST policy blocks all 10 tested unsafe/syntax-invalid snippets; non-host fallback verified.

## Known Security Limitations

- In-memory rate limiter is per-process (multi-worker production deployments should place rate limiting at a reverse proxy/gateway).
- Live Docker container isolation for coding execution has not been executed on this machine because Docker is not installed (Docker CLI command flags are unit-tested only).
- If `SECRET_KEY` is omitted, an ephemeral secret is generated at process start (invalidates tokens on restart). Always set a persistent `SECRET_KEY` when `AUTH_ENABLED=true`.
- Epistemic limitation: heuristic verification scores and NLI outputs must not be treated as security/truth guarantees.


## Phase 4 Auth & Ownership Hardening (2026-12-19)

- Added `owner_id` scoping to `VerificationRepository.list_reports()` and `VerificationRepository.list_pending_reviews()` (via `verification_runs` join).
- Added `ensure_owner_or_admin` on `GET /api/v1/verification/{verification_id}`.
- Added `ensure_role(..., {"admin", "reviewer", "instructor"})` on `GET /api/v1/verification/reviews/{claim_id}/history`, `GET /api/v1/reviews`, `POST /api/v1/repairs`, and `GET /api/v1/repairs/{candidate_id}`.
- Added `ensure_role(..., {"admin"})` on `GET /api/v1/admin/backups`.
- Structured logging (`apps/api/observability.py`) redacts sensitive keys (`password`, `token`, `secret`, `authorization`, `api_key`, etc.) and truncates long strings (> 500 chars).
- Verified with `tests/test_phase4_readiness.py::test_auth_and_ownership_isolation_phase4` (both `AUTH_ENABLED=true` and `AUTH_ENABLED=false`).
