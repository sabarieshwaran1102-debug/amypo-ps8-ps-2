# AMYPO v2.0.0 — Release Checklist

## Version Alignment Note

- FastAPI app (`apps/api/main.py`, `apps/api/routes.py`): **`2.0.0`**
- `pyproject.toml`: **`1.5.0`** (left unchanged in Phase 4 to avoid unrequested metadata/lock changes; align to `2.0.0` at release tag time).

## Release Verification Gates

- [x] Git branch preserved (`feature/rag-implementation`); no commits, pushes, resets, or branch switches performed
- [x] Live database `data/amigo.db` intact (`171` runs, `4,101` variations, `496` reviews, `82` verification runs, `PRAGMA integrity_check = ok`)
- [x] WAL-safe backup & restore drill verified (`live_drill_20261219T150233Z`)
- [x] Backward compatibility preserved: `POST /api/v1/generate` default 3-key body, `X-AMYPO-Run-Id` header, `GET /api/v1/health`, and PS2 request/response aliases
- [x] Auth/ownership isolation verified with `AUTH_ENABLED=true` and `AUTH_ENABLED=false`
- [x] Excluded items untouched: Mathematics and Computer Science generation templates and `duplicate_threshold=0.85` unchanged
- [x] Frontend production build clean (`vite build` 0 warnings, `tsc --noEmit` 0 errors, Vitest `11/11`)
- [ ] Docker build/startup validation on Docker-enabled host (**BLOCKED** on current host)
- [ ] Live GPU benchmark for 60-variation Ollama SLA (**BLOCKED** on CPU-only host)
- [ ] Set `AUTH_ENABLED=true`, strong `JWT_SECRET`, and explicit `CORS_ORIGINS` before exposing to multi-user traffic
