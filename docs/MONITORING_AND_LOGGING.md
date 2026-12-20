# AMYPO v2.0.0 — Monitoring, Logging and Diagnostics

## Structured Event Logging

Implemented in `apps/api/observability.py`:

- `build_event(event, *, status="ok", request_id=None, run_id=None, job_id=None, operation=None, error_category=None, **extra)`
- `log_event(event, level=logging.INFO, ...)` — emits compact JSON lines on logger `amypo.events`.
- `scrub_payload(value)` — recursively redacts any dict key containing:
  `password`, `passwd`, `secret`, `token`, `authorization`, `api_key`, `apikey`, `credential`, `cookie`, `private_key`
  and truncates strings longer than `500` characters to avoid leaking raw document bodies.

Events emitted include:
- `verification.claim_reviewed`
- `health.ready` (when DB check fails)
- `backup.list`

Unit tests in `tests/test_phase4_readiness.py::test_observability_scrubs_secrets_and_truncates` confirm nested secret redaction and string truncation.

## Health & Readiness Endpoints

| Endpoint | Purpose | HTTP Status |
|---|---|---|
| `GET /api/v1/health` | Backward-compatible summary health endpoint (API version, environment, auth/rate-limit flags, DB, LLM/embedding providers) | `200` |
| `GET /api/v1/health/live` | Lightweight liveness probe confirming the API process is responsive | `200` |
| `GET /api/v1/health/ready` | Component readiness probe checking `api`, `database` (`SELECT 1`), `llm_provider`, `embedding_provider`, `rag` (`data/chroma` or `data/knowledge_base`), `verification`, and `coding_sandbox` (`docker_available` vs `unavailable`) | `200` (`ready`/`degraded`) or `503` (`not_ready` when DB fails) |
| `GET /api/v1/verification/health` | Verification subsystem status (`deterministic+optional_local_nli`) | `200` |

## Honest Dependency Reporting

- `/api/v1/health/ready` distinguishes `available`, `unavailable`, `mock`, and `uninitialized` per component.
- If the database is unreachable, `/health/ready` returns `503` with `ready: false` and logs `health.ready` with `error_category: "database"`.
- If only an optional AI provider is unavailable while the DB is healthy, `/health/ready` returns `200` with `status: "degraded"` and exact per-component status.
