# AMYPO v2.0.0 — Production Readiness & Configuration Checklist

## Environment Separation

| Setting | Development | Testing | Production |
|---|---|---|---|
| `APP_ENV` | `development` | `test` | `production` |
| `DATABASE_URL` | `sqlite:///./data/amigo.db` | Isolated scratch `.db` | PostgreSQL (recommended) or dedicated WAL SQLite volume |
| `AUTH_ENABLED` | `false` (local convenience) | Both `false` and `true` tested | `true` (mandatory for multi-user) |
| `JWT_SECRET` | Dev fallback | Test fixture | Strong random >= 32 bytes from secret manager |
| `CORS_ORIGINS` | `http://localhost:5173` | Test client | Explicit HTTPS allowlist (no `*`) |
| `RATE_LIMIT_ENABLED` | Optional | Optional | `true` |
| `LLM_PROVIDER` | `mock` or `ollama` | `mock` (default) / `ollama` (live) | `ollama` (GPU recommended) or managed LLM |
| `EMBEDDING_PROVIDER` | `mock` or `ollama` | `mock` (default) / `ollama` (live) | `ollama` (`nomic-embed-text:latest`) |
| `CODING_SANDBOX` | Docker if installed | Docker mocked/skipped when absent | Dedicated Docker runner (`--network none`, `--ipc none`) |

## Security & Ownership Readiness

- Phase 4 closed ownership/auth gaps on:
  - `GET /api/v1/verification/history` (now scoped by `owner_id` when authenticated as non-admin)
  - `GET /api/v1/verification/{verification_id}` (enforces `ensure_owner_or_admin`)
  - `GET /api/v1/verification/reviews` (scoped by `owner_id` via join to `verification_runs`)
  - `GET /api/v1/verification/reviews/{claim_id}/history` (enforces `ensure_role`)
  - `GET /api/v1/reviews` (enforces `ensure_role`)
  - `POST /api/v1/repairs` & `GET /api/v1/repairs/{candidate_id}` (enforces `ensure_role`)
  - `GET /api/v1/admin/backups` (enforces `admin` role)
- All endpoints remain backward-compatible when `AUTH_ENABLED=false` and no token is sent.

## Pre-Production Checklist

- [x] WAL-safe SQLite backup, integrity check, retention, and non-destructive restore verified
- [x] Structured JSON event logging with secret/PII scrubbing implemented
- [x] `/api/v1/health/live` and `/api/v1/health/ready` probes implemented
- [x] Cross-user auth/ownership isolation verified across verification, reviews, repairs, and admin backups
- [x] Frontend TypeScript, Vitest unit tests, and Vite production build pass with 0 warnings
- [ ] **Docker runtime validation** (`docker compose up --build` and `--profile ollama`) — **BLOCKED** (Docker CLI not installed on current host)
- [ ] **GPU 60-variation live Ollama benchmark** (`< 5 min` target) — **BLOCKED** (CPU-only i3-1315U host)
- [ ] **PostgreSQL multi-user migration validation** — recommended before horizontal scaling
- [ ] Align `pyproject.toml` version (`1.5.0`) with API version (`2.0.0`) during release tagging
