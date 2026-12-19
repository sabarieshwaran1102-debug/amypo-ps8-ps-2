# AMYPO Deployment Guide (v2.0.0)

## Local Development (No Paid APIs)

Copy [.env.example](../.env.example) to configure environment variables (note: the backend reads OS environment variables directly rather than auto-loading `.env`).

### Mock mode (testing / offline demos)
```powershell
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --reload
```
```powershell
Set-Location FRONTEND
corepack pnpm dev
```

### Local Ollama mode (open-weight production inference)
```powershell
ollama pull qwen3:4b
ollama pull nomic-embed-text
$env:LLM_PROVIDER = "local"
$env:EMBEDDING_PROVIDER = "ollama"
$env:LOCAL_MODEL = "qwen3:4b"
$env:EMBEDDING_MODEL = "nomic-embed-text:latest"
$env:APP_ENV = "production"
$env:CORS_ORIGINS = "https://your-domain.example"
$env:AUTH_ENABLED = "true"
$env:SECRET_KEY = "<strong-random-32-plus-byte-secret>"
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --host 0.0.0.0 --port 8000
```

## Docker Compose

Stack files ready in repo:
- `Dockerfile` (API, non-root `amypo` UID `10001`, `/api/v1/health` healthcheck)
- `FRONTEND/Dockerfile` (multi-stage Node 22 build → Nginx 1.27 Alpine on port `8080`)
- `FRONTEND/nginx.conf` (serves SPA + proxies `/api/` → `http://api:8000/api/` + security headers)
- `.dockerignore` (excludes `.env*`, `.venv`, `data/amigo.db*`, `data/chroma`, `node_modules`, `dist`)
- `docker-compose.yml` (`api`, `frontend`, and optional `ollama` profile)

```powershell
# Full stack (API + Frontend, mock mode unless env vars overridden)
docker compose up --build

# With bundled optional local Ollama container
docker compose --profile ollama up --build
```

Persistent volumes:
- `amypo_data`: mounted at `/app/data` (stores `amigo.db` and ChromaDB `/app/data/chroma`)
- `./data/knowledge_base`: mounted read-only at `/app/data/knowledge_base`
- `ollama_models`: mounted at `/root/.ollama` (when `ollama` profile enabled)

**Validation Status (2026-12-19): BLOCKED.** Docker CLI and Docker Desktop are **not installed** in this environment (`docker CLI not found on PATH`; `C:\Program Files\Docker\...` absent). Run the commands above on a Docker-enabled host to verify image builds, healthchecks, non-root runtime, persistence across restarts, and isolated coding-sandbox execution.

## Production Checklist

1. Set `APP_ENV=production` so raw exceptions are never returned to clients.
2. Restrict `CORS_ORIGINS` to exact frontend origins.
3. Set `AUTH_ENABLED=true` and supply a persistent high-entropy `SECRET_KEY`.
4. Enable `RATE_LIMIT_ENABLED=true` (and enforce reverse-proxy rate limits when running multiple workers).
5. Pair `LLM_PROVIDER=local` with `EMBEDDING_PROVIDER=ollama` (never mock embeddings in production).
6. Pre-cache `cross-encoder/nli-deberta-v3-small` locally if using semantic NLI offline.


## Phase 4 Deployment Notes (2026-12-19)

- Added Kubernetes/orchestrator-ready probes: `GET /api/v1/health/live` and `GET /api/v1/health/ready` (`503` if DB unavailable).
- Added WAL-safe backup & restore runbook: [BACKUP_AND_RECOVERY.md](BACKUP_AND_RECOVERY.md).
- Added production configuration checklist: [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md).
- **Docker runtime status:** Still **BLOCKED** on this host (`docker CLI not found on PATH`). Run `docker compose up --build` and `docker compose --profile ollama up --build` on a Docker-enabled host.
