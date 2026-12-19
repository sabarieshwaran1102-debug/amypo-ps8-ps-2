# AMYPO Learning Intelligence

AMYPO is a unified educational AI platform combining **PS8 question variation generation**, **RAG knowledge retrieval & evidence provenance**, **PS2 hallucination detection & claim-level verification**, and **AST-guarded Docker coding-question execution**. (The Python package retains the historical internal name **AMIGO**.)

## Current status (v2.0.0 — Phase 3 Stabilized, 2026-12-19)

| Check | Result | Notes |
|---|---|---|
| Backend `pytest tests/ -q` (isolated DB) | **468 passed, 0 failed, 3 skipped** (`290.12s`) | Includes `test_phase3_improvements.py` (11), `test_code_sandbox.py` (15), `test_security_audit.py` (5), `test_master_upgrade.py` (8), `test_api_extended.py` (21), and live Ollama tests. |
| Frontend `npx tsc --noEmit` | **0 errors** | Strict TypeScript 5.7 |
| Frontend `npm run test` (Vitest + RTL) | **11/11 passed** (`5.05s`) | Covers all 8 screens, `AuthGate`, `Modal` Escape/focus-restore, and `Toast` `role="alert"` |
| Frontend `npm run build` (Vite 8.4.0) | **Built in `538ms`, 0 warnings** | Entry `index-*.js` `261.70 kB` (`81.92 kB` gz); `vite.config.ts` migrated to `import.meta.dirname` + JSON import attributes |
| Playwright E2E v2 (`5174 → 8010`, isolated DB) | **16/16 passed** | 0 console/page/HTTP `>=400` errors, 0 overflow (`390px`, `768px`, `1440px`) |
| Live Ollama 5-domain benchmark (`qwen3:4b` + `nomic-embed-text:latest`) | **PASS (0 errors, 0 timeouts)** | 10/10 accepted & validated, **0 false `"misleading"` verdicts** (Chem `0.4875 → 0.6875`, CS `0.125 → 0.20`), `17/45` embedding cache hits (37.8%) |
| Coding sandbox (`apps/evaluator/code_sandbox.py`) | **PARTIAL (Docker runtime absent)** | Static AST policy + `MAX_TEST_CASES=50` + sentinel JSON parsing + `--ipc none` + symlink guard; never executes untrusted code on host. |
| Docker runtime (`docker compose up --build`) | **BLOCKED (Docker not installed)** | Full stack configs (`Dockerfile`, `FRONTEND/Dockerfile`, `FRONTEND/nginx.conf`, `.dockerignore`, `docker-compose.yml`) ready. |
| Live `data/amigo.db` | **Unchanged** | `171` runs, `4,101` variations, `496` review items, `82` verification runs. |

## Mock Mode vs. Live Ollama Mode

- **Mock mode (`LLM_PROVIDER=mock`, `EMBEDDING_PROVIDER=mock`):** Deterministic offline mode for unit tests, CI, and UI demos. Fast (`1.39–11.22 s` for 60 variations), but does **not** measure real LLM quality.
- **Live Ollama mode (`LLM_PROVIDER=local`, `EMBEDDING_PROVIDER=ollama`):** Uses open-weight local models (`qwen3:4b` + `nomic-embed-text:latest`) with zero paid APIs. Always pair `LLM_PROVIDER=local` with real Ollama embeddings. On CPU-only laptops, expect ~`22–25 s` per accepted variation; GPU acceleration is recommended for 60-variation `<5 min` throughput.

## Quick Start (PowerShell)

### 1. Install
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"

Set-Location FRONTEND
npm install
Set-Location ..
```

### 2. Start in mock mode (testing / offline dev)
```powershell
# Terminal 1
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2
Set-Location FRONTEND
npm run dev
```

### 3. Start with live local Ollama (no paid APIs)
```powershell
ollama pull qwen3:4b
ollama pull nomic-embed-text
$env:LLM_PROVIDER = "local"
$env:EMBEDDING_PROVIDER = "ollama"
$env:LOCAL_MODEL = "qwen3:4b"
$env:EMBEDDING_MODEL = "nomic-embed-text:latest"
$env:APP_ENV = "production"
$env:CORS_ORIGINS = "http://localhost:5173"
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
```

### 4. Docker Compose (on a Docker-enabled host)
```powershell
docker compose up --build
# With optional Ollama container:
docker compose --profile ollama up --build
```

### 5. Run Test Suites
```powershell
# Backend (isolated DB — never touch live data/amigo.db)
$env:DB_PATH = "$env:TEMP\amypo_pytest.db"
.\.venv\Scripts\python.exe -m pytest tests/ -q

# Frontend
Set-Location FRONTEND
npx tsc --noEmit
npm run test
npm run build
```

## Documentation Index

- [MEMORY.md](MEMORY.md) — Architecture, gotchas, commands, and status
- [docs/SYSTEM_UPGRADE_AUDIT.md](docs/SYSTEM_UPGRADE_AUDIT.md) — Phase 1 audit & Phase 2 tracking
- [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) — Complete REST API reference (incl. coding sandbox)
- [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) — Schema, indexes, WAL, and PostgreSQL notes
- [docs/SECURITY.md](docs/SECURITY.md) — Auth, RBAC, CORS, sandbox isolation, and audit results
- [docs/PERFORMANCE.md](docs/PERFORMANCE.md) — Mock **and** live Ollama benchmarks separated
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — Local, Ollama, and Docker stack instructions
- [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) — Honest known limitations & pending items
- [docs/CHANGELOG.md](docs/CHANGELOG.md) — v2.0.0 and Phase 2 release notes

## Key Limitations

- Mathematics (`21.57%`) and Computer Science (`38.27%`) mock-mode duplicate rates remain above `10%` (explicitly excluded from Phase 2 & Phase 3; `duplicate_threshold=0.85` untouched).
- Reliability scores, `hallucination_probability`, and NLI outputs are **uncalibrated heuristics**, not statistically calibrated probabilities of truth.
- Coding sandbox execution falls back to static AST-only (`sandbox_unavailable`) when Docker is absent; untrusted code is never executed on the host.
- Docker runtime validation has not been executed on this machine (Docker CLI/Desktop unavailable).
- On CPU-only hardware, `qwen3:4b` 60-variation throughput extrapolates to `~22–25+ min`; GPU acceleration is recommended for production bulk generation.


## Phase 4 Operations (Backup, Readiness & Hardening)

- **WAL-safe SQLite + ChromaDB backups:** `python scripts/backup_db.py backup|verify|restore|list|prune` (see [docs/BACKUP_AND_RECOVERY.md](docs/BACKUP_AND_RECOVERY.md)).
- **Probes:** `GET /api/v1/health/live` (liveness) and `GET /api/v1/health/ready` (DB, LLM, embeddings, RAG, verification, coding sandbox; see [docs/MONITORING_AND_LOGGING.md](docs/MONITORING_AND_LOGGING.md)).
- **Production checklist & release notes:** [docs/PRODUCTION_READINESS.md](docs/PRODUCTION_READINESS.md), [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md), [docs/AI_EVALUATION.md](docs/AI_EVALUATION.md).
