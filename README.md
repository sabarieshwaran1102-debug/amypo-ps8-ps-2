# AMYPO Learning Intelligence

AMYPO is a unified educational AI platform combining **PS8 question variation generation**, **RAG knowledge retrieval and evidence provenance**, **PS2 hallucination detection and claim-level verification**, and **AST-guarded Docker coding-question execution**. (The Python package retains the historical internal name `amigo` in `pyproject.toml`, aligned to version **`2.0.0`**.)

---

## Key Features

- **PS8 Question Generation & Variations:** Domain-aware question generation across Mathematics, Physics, Electrical Engineering, Chemistry, and Computer Science (`mcq`, `fill_blank`, `coding`, `descriptive`, `quantitative`) with bounded regeneration, difficulty/objective evaluation, and duplicate detection.
- **Persistent Runs & Background Jobs:** Database-backed generation runs (`GET /api/v1/runs`), question library (`GET /api/v1/questions`), candidate approval/rejection/regeneration, and cancellable background jobs (`POST /api/v1/generation-jobs`).
- **RAG Knowledge Retrieval & Provenance:** Indexes local Markdown knowledge bases into ChromaDB (`data/chroma/`) and attaches exact retrieved evidence chunks to generation candidates so PS2 verifies claims against candidate-specific provenance.
- **PS2 Hallucination Detection & Verification:** Claim extraction, unit- and formula-aware numeric contradiction detection, polarity/conflict checks, optional local DeBERTa NLI scoring, human claim review history, and explainable verification reports.
- **Assessment Builder & Exports:** Persistent assessments (`POST /api/v1/assessment`, `GET /api/v1/assessments`) plus JSON, CSV, and approved-only LMS exports (`GET /api/v1/runs/{run_id}/export/{export_format}`).
- **Optional Auth, RBAC & Hardening:** Environment-gated JWT authentication (`AUTH_ENABLED=true|false`) with `admin`, `instructor`, and `reviewer` roles, owner-scoped reads, explicit CORS allowlist, security headers, rate limiting, and secret-scrubbing structured JSON logs (`apps/api/observability.py`).
- **WAL-Safe Backup & Recovery:** Consistent SQLite WAL snapshots with SHA-256 manifests, `PRAGMA integrity_check`, retention pruning, and non-destructive restore (`scripts/backup_db.py`).

---

## Architecture & Technology Stack

| Layer | Technology |
|---|---|
| **Frontend** | React 19, TypeScript 5.7, Vite 8.4, Tailwind CSS 4, `lucide-react` |
| **Backend API** | Python 3.12, FastAPI `0.168.3`, Pydantic `2.14.4`, Uvicorn |
| **Persistence** | SQLAlchemy `2.1.10`, SQLite (WAL mode, `foreign_keys=ON`, `busy_timeout=5000`) |
| **RAG / Embeddings** | ChromaDB `1.5.9`, `nomic-embed-text:latest` via Ollama (or deterministic `mock` provider) |
| **LLM Generation** | `qwen3:4b` via local Ollama (or deterministic `mock` provider) |
| **Verification / NLI** | Deterministic extractors + contradiction detector + optional local `TransformersNLIProvider` |
| **Coding Sandbox** | AST policy validation + optional isolated Docker execution (`apps/evaluator/code_sandbox.py`) |
| **Testing** | pytest (`tests/`), Vitest 5.1 + React Testing Library (`FRONTEND/`), Playwright E2E |
| **Packaging / Deploy** | `Dockerfile`, `FRONTEND/Dockerfile`, `FRONTEND/nginx.conf`, `docker-compose.yml` |

---

## System Architecture Diagram

```mermaid
flowchart LR
    UI["React 19 Frontend (Vite :5173)"] --> API["FastAPI Backend (:8000 /api/v1)"]
    API --> AUTH["Auth & RBAC (Optional AUTH_ENABLED)"]
    API --> ORCH["Orchestrator & Background Jobs"]
    ORCH --> GEN["PS8 Generator & Answer Solver"]
    ORCH --> RAG["RAG Retriever (ChromaDB)"]
    KB["Knowledge Base (data/knowledge_base)"] --> RAG
    RAG --> EMB["Ollama nomic-embed-text / Mock"]
    GEN --> LLM["Ollama qwen3:4b / Mock"]
    GEN --> VAL["Quality, Difficulty & Duplicate Checks"]
    GEN --> SBX["AST + Optional Docker Code Sandbox"]
    ORCH --> VER["PS2 Verification & Contradiction Detector"]
    RAG --> VER
    VER --> NLI["Optional Local NLI Provider"]
    API --> DB["SQLite WAL Database (data/amigo.db)"]
    DB --> BAK["WAL-Safe Backup CLI (scripts/backup_db.py)"]
```

---

## Repository Structure

```text
AMYPO 1/
├── apps/
│   ├── api/                 # FastAPI app, routes, models, repos, security, backup, observability
│   ├── evaluator/           # Difficulty, objective, duplicate checks & coding sandbox
│   ├── generator/           # Question/variation/answer/question-type generators
│   ├── orchestrator/        # Pipeline agent, background jobs & candidate verification
│   └── verification/        # Claim extraction, contradiction detector, consistency, NLI & service
├── packages/
│   ├── common/              # Config/settings & LLM/embedding providers
│   └── schemas/             # Shared Pydantic schemas
├── FRONTEND/
│   ├── src/api/             # API client, endpoints & TypeScript types
│   ├── src/components/      # Shell, Modal, Toast, AuthGate & shared UI primitives
│   ├── src/screens/         # 8 screens (Dashboard .. Settings)
│   └── src/test/            # Vitest + React Testing Library tests
├── data/
│   ├── knowledge_base/      # Markdown source docs across 5 academic domains
│   ├── chroma/              # Local ChromaDB vector store (gitignored)
│   └── amigo.db             # Local SQLite database (runtime WAL mode)
├── docs/                    # Architecture, API, security, evaluation, QA & Phase 4–5 reports
├── scripts/backup_db.py     # WAL-safe SQLite + ChromaDB backup/verify/restore CLI
├── tests/                   # Backend unit, integration, security, sandbox & evaluation tests
├── docker-compose.yml       # Full-stack Docker Compose (+ optional ollama profile)
└── pyproject.toml           # Python package metadata (version 2.0.0)
```

---

## Prerequisites

- **Windows 10/11** with **PowerShell 5.1+** (commands below use PowerShell syntax)
- **Python 3.10+** (project validated on Python `3.12.6`)
- **Node.js 20+** (with `npm` or `corepack pnpm`)
- **Optional (Live AI Mode):** [Ollama](https://ollama.com/) running at `http://127.0.0.1:11434` with `qwen3:4b` and `nomic-embed-text:latest`
- **Optional (Containerized Sandbox / Deploy):** Docker Desktop / Docker Engine

---

## Installation and Setup

```powershell
cd "D:\Projects\AMYPO 1"

# 1. Create and activate virtual environment
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install backend + dev dependencies
python -m pip install -e ".[dev]"

# 3. Install frontend dependencies
Set-Location FRONTEND
npm install
Set-Location ..
```

### Mock Mode vs. Live Ollama Mode

| Mode | Environment Variables | Purpose |
|---|---|---|
| **Mock mode** | `LLM_PROVIDER=mock`, `EMBEDDING_PROVIDER=mock` | Fast, deterministic offline mode for CI, UI demos, and unit tests. Does **not** measure real LLM quality. |
| **Live Ollama mode** | `LLM_PROVIDER=local`, `EMBEDDING_PROVIDER=ollama`, `LOCAL_MODEL=qwen3:4b`, `EMBEDDING_MODEL=nomic-embed-text:latest` | Runs local open-weight models with zero paid APIs. GPU acceleration is recommended for large bulk jobs. |

---

## Running the Backend

```powershell
cd "D:\Projects\AMYPO 1"

.\.venv\Scripts\Activate.ps1

python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --reload
```

For live local Ollama mode, pull the models and set provider environment variables before starting Uvicorn:

```powershell
ollama pull qwen3:4b
ollama pull nomic-embed-text

$env:LLM_PROVIDER = "local"
$env:EMBEDDING_PROVIDER = "ollama"
$env:LOCAL_MODEL = "qwen3:4b"
$env:EMBEDDING_MODEL = "nomic-embed-text:latest"
$env:CORS_ORIGINS = "http://127.0.0.1:5173,http://localhost:5173"

python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
```

- **Swagger API Documentation:** `http://127.0.0.1:8000/docs`
- **Summary Health Endpoint:** `http://127.0.0.1:8000/api/v1/health` *(Note: root `/health` is not registered; use `/api/v1/health`.)*
- **Liveness Probe:** `http://127.0.0.1:8000/api/v1/health/live`
- **Readiness Probe:** `http://127.0.0.1:8000/api/v1/health/ready` *(checks API, DB, LLM, embeddings, RAG, verification, and coding sandbox; returns `503` if DB is unreachable)*

---

## Running the Frontend

In a separate terminal:

```powershell
cd "D:\Projects\AMYPO 1\FRONTEND"

corepack pnpm dev
```

*(If Corepack is not enabled, run `npm run dev` instead.)*

- **Application URL:** `http://127.0.0.1:5173/`

### Production Frontend Build

```powershell
cd "D:\Projects\AMYPO 1\FRONTEND"

corepack pnpm build
```

*(Equivalent to `npm run build`; runs Vite production bundling into `FRONTEND/dist/`.)*

### Docker Compose (on a Docker-enabled host)

```powershell
docker compose up --build

# With optional Ollama container profile:
docker compose --profile ollama up --build
```

---

## API Documentation and Endpoint Overview

All endpoints are mounted under **`/api/v1`** (interactive schema at `http://127.0.0.1:8000/docs`).

| Group | Endpoints | Notes |
|---|---|---|
| **Health & Ops** | `GET /health`, `GET /health/live`, `GET /health/ready`, `GET /admin/backups` | Readiness reports real component states; `/admin/backups` requires `admin` when auth enabled |
| **Auth (Optional)** | `GET /auth/status`, `POST /auth/register`, `POST /auth/login`, `GET /auth/me` | Gated by `AUTH_ENABLED` env var; bcrypt hashing + HS256 JWT |
| **Domains & Stats** | `GET /domains`, `GET /dashboard/stats` | Returns selectable academic domains and live DB statistics |
| **PS8 Generation** | `POST /generate`, `POST /generation-jobs`, `GET /generation-jobs`, `GET /generation-jobs/{job_id}`, `POST /generation-jobs/{job_id}/cancel` | `POST /generate` preserves the 3-key default PS8 contract and returns persisted run ID in header `X-AMYPO-Run-Id` |
| **Runs & Library** | `GET /runs`, `GET /runs/{run_id}`, `GET /runs/{run_id}/candidates`, `PATCH /runs/{run_id}/candidates/{candidate_id}`, `POST /runs/{run_id}/candidates/bulk-approve`, `POST /runs/{run_id}/candidates/{candidate_id}/regenerate`, `GET /questions` | Persistent SQLite history, filtering, approval/rejection, lineage & provenance |
| **PS2 Verification** | `POST /verify`, `POST /evaluate`, `GET /verification/health`, `POST /verification/consistency`, `GET /verification/history`, `GET /verification/reviews`, `GET /verification/{verification_id}`, `PATCH /verification/reviews/{claim_id}`, `GET /verification/reviews/{claim_id}/history`, `POST /runs/{run_id}/verify`, `GET /runs/{run_id}/candidates/{candidate_id}/verification-history` | Static `/verification/reviews` is registered before `/{verification_id}`; non-admin reads are owner-scoped when `AUTH_ENABLED=true` |
| **Reviews & Repairs** | `GET /reviews`, `PATCH /reviews/{review_id}`, `POST /repairs`, `GET /repairs/{candidate_id}` | Role-checked when `AUTH_ENABLED=true` |
| **Assessments** | `POST /assessment`, `GET /assessments`, `GET /assessments/{assessment_id}`, `PATCH /assessments/{assessment_id}` | Persistent assessments linked to candidate questions |
| **Exports** | `GET /runs/{run_id}/export/{export_format}` | Supports `json`, `csv`, and `lms` with optional `?approved_only=true` |
| **Coding Sandbox** | `GET /sandbox/health`, `POST /coding/execute`, `GET /coding/executions/{candidate_id}` | AST static policy + optional Docker container isolation |

---

## Frontend Screen Descriptions

The UI (`FRONTEND/src/`) uses a dark navy, cyan, and violet **glassmorphism** design system with responsive layouts across mobile (`390px`), tablet (`768px`), and desktop (`1440px`), keyboard-accessible `Modal` dialogs, and `role="alert"` toast notifications. All 8 screens are lazy-loaded:

1. **Dashboard** — Live database KPIs, SVG activity charts, system/provider health status, and quick navigation.
2. **Generate** — Seed question input, domain/difficulty/question-type controls, sync or background-job generation, candidate inspection, approval/rejection, regeneration, and Verify handoff.
3. **Assessments** — Multi-step assessment builder supporting topic, question count, difficulty distribution, question types, MCQ option rendering (`parseMcqOptions`), persistence, and JSON/CSV export.
4. **Verification** — Side-by-side claim vs. evidence viewer, NLI cold-start progress notice with cancel support, consistency comparison, verification evaluation metrics, history, and claim review modal.
5. **Review Queue** — Searchable, filterable pending review queue displaying normalized review reasons (`formatReviewReason`), scores, and approve/reject/reopen actions.
6. **Library** — Backend-persisted generation runs and question variations with search, filters, reload persistence, and lineage/provenance detail modal.
7. **Export Center** — Downloads validated JSON, CSV, and approved-only LMS JSON exports directly from persisted backend runs.
8. **Settings** — Displays runtime diagnostics, version (`2.0.0`), provider mode, `AUTH_ENABLED` state, and configuration status.

*(When `AUTH_ENABLED=true`, the frontend presents `AuthGate` for login/registration before accessing protected endpoints.)*

---

## RAG and Knowledge-Base Workflow

1. Curated Markdown reference documents live in `data/knowledge_base/` across 5 domains: Mathematics (`ratios_and_proportions`), Physics (`kinematics`), Electrical Engineering (`circuits`), Chemistry (`stoichiometry_and_yield`), and Computer Science (`algorithm_analysis`).
2. Documents are chunked, embedded (via `nomic-embed-text:latest` or mock embeddings with a thread-safe LRU cache), and persisted in ChromaDB (`data/chroma/`).
3. During generation and verification, relevant evidence chunks (with source path, title, section, and similarity score) are retrieved and cached (TTL cache).
4. Retrieved evidence is stored per candidate in SQLite (`generation_integrations` and `generation_evidence`) so verification always references exact candidate provenance rather than shared global context.

---

## Question Generation and Assessment Workflow

1. Instructor submits seed question, domain, topic, difficulty, question type (`mcq`, `fill_blank`, `coding`, `descriptive`, `quantitative`), and target count via `POST /api/v1/generate` or `POST /api/v1/generation-jobs`.
2. The orchestrator generates candidates and answer keys, applies question-type formatting, validates quality/difficulty/duplicates (including SymPy/unit/MCQ checks where applicable), and performs bounded regeneration for rejected items.
3. Accepted and rejected candidates are persisted to SQLite (`generation_runs`, `question_variations`) with lineage and `X-AMYPO-Run-Id`.
4. Instructors can bulk-approve/reject candidates, verify them via PS2 (`POST /api/v1/runs/{run_id}/verify`), assemble persistent assessments, and export JSON/CSV/LMS packages.

---

## Hallucination Detection and Verification Workflow

1. `VerificationService` extracts atomic factual claims from the answer (`apps/verification/claim_extractor.py`).
2. Evidence is supplied directly (`evidence` / `source_context`) or retrieved from the candidate's stored RAG provenance / knowledge base.
3. Each claim is evaluated by deterministic checks (exact/overlap matching, polarity, numeric/unit/formula-constant contradiction detection in `apps/verification/contradiction_detector.py`, and source conflict checks) plus optional local DeBERTa NLI (`TransformersNLIProvider`).
4. Claims receive explainable statuses (`supported`, `contradicted`, `unsupported`, `insufficient_evidence`, `requires_human_review`) and aggregate **uncalibrated heuristic indicators** (explicitly labelled `"Aggregate heuristic score; not a calibrated probability."`).
5. Verification reports and claim-review decisions are persisted to `verification_runs`, `verification_claims`, and `verification_review_history`.

---

## Testing and Validation

### Run Tests (PowerShell)

```powershell
# Backend (always use an isolated DB so live data/amigo.db is untouched)
$env:DATABASE_URL = "sqlite:///$env:TEMP/amypo_pytest.db"
.\.venv\Scripts\python.exe -m pytest tests/ -q

# Frontend
Set-Location FRONTEND
npx tsc --noEmit
npm run test
npm run build
```

### Recorded Test Baselines

| Suite / Report | Result | Notes |
|---|---|---|
| **Phase 5 Backend** (`pytest tests/ -q`, isolated DB) | **474 passed, 3 skipped, 0 failed** (`327.09s`) | Includes `test_phase4_readiness.py`, `test_phase5_evaluation.py` (`N=24`), `test_code_sandbox.py`, `test_security_audit.py`, and live Ollama tests. |
| **Phase 5 Frontend TypeScript** (`npx tsc --noEmit`) | **0 errors** | Strict TypeScript 5.7 |
| **Phase 5 Frontend Unit Tests** (`npm run test`, Vitest) | **11/11 passed** (`7.32s`) | All 8 screens, `AuthGate`, `Modal`, `Toast` |
| **Phase 5 Frontend Build** (`npm run build`, Vite 8.4.0) | **0 warnings** (`803ms`) | Clean production bundle |
| **Phase 5 Playwright E2E v2** (`5174 → 8010`, isolated DB) | **16/16 passed** | `0` console/page/HTTP `>=400` errors; `0` overflow at `390px`/`768px`/`1440px` |
| **Phase 5 PS2 Deterministic Eval** (`N=24`) | **TP=14, FP=0, TN=10, FN=0** (`F1=1.0`, `14.08ms`) | Small deterministic suite — not a population-level calibration study |
| **Phase 5 Live Ollama Smoke** (no mock fallback) | **PASS** | `nomic-embed-text:latest` `386.14ms` (cached `0.03ms`), `qwen3:4b` cold `25.98s`, unavailable host handled |
| **Historical QA Regression Baseline** (`docs/AMYPO_REGRESSION_TEST_REPORT.md`) | **428 passed, 1 failed, 3 skipped**; Playwright **49/49**; Responsive **24/24** | Pre-v2.0.0 QA remediation run. Both Ollama tests passed sequentially; sole failure was the Mathematics `51/60` near-duplicate shortfall. |
| **Live `data/amigo.db` Integrity** | **`ok` (unchanged)** | `generation_runs=171`, `question_variations=4,101`, `review_items=496`, `verification_runs=82`, `users=0` |
| **Frontend Prod Audit** (`npm audit --omit=dev`) | **0 vulnerabilities** | Clean |

---

## Known Limitations

- **Mathematics & Computer Science Duplication:** In mock-mode 60-variation benchmarks, Mathematics (`21.57%`) and Computer Science (`38.27%`) duplicate rates remain above `10%` due to limited template pools (earlier QA baseline also observed a `51/60` Mathematics acceptance shortfall). Both items and `duplicate_threshold=0.85` were intentionally left unchanged.
- **Uncalibrated Heuristic Scores:** PS2 reliability scores, `hallucination_estimate`, and NLI outputs are deterministic/heuristic indicators — **not** statistically calibrated probabilities of truth.
- **CPU-Only Ollama Throughput:** On CPU-only hardware (`i3-1315U`), `qwen3:4b` takes ~`22–26 s` per call, extrapolating 60-variation generation to ~`22–25+ min`. GPU acceleration is recommended for production bulk generation.
- **Docker Runtime Blocked on Current Host:** `docker` CLI is not installed in the current environment, so `docker compose up --build`, `--profile ollama`, and live container coding-sandbox tests are unverified at runtime. When Docker is absent, the coding sandbox performs AST static checks only and reports `sandbox_unavailable` (never executing untrusted code on the host).
- **Duplicate Route Declarations (Non-Blocking):** `apps/api/routes.py` registers `/sandbox/health`, `/coding/execute`, and `/coding/executions/{candidate_id}` twice.
- **Tracked Runtime Data Files in Git History:** `data/amigo.db`, `data/amigo.db-wal`, `data/amigo.db-shm`, and `data/fine_tuning_dataset.jsonl` were committed in `46dde9d`. `.gitignore` now excludes them, and removing them from tracking via `git rm --cached` in a follow-up commit will stop future tracking (without erasing prior history).
- **SQLite Scale:** SQLite WAL is suited for single-node deployments; PostgreSQL is recommended for multi-node production scaling.

---

## Troubleshooting

- **Backend fails to start / port `8000` in use:** Stop the existing Uvicorn process or pass `--port 8001` (and update `VITE_API_URL`).
- **Frontend shows "Backend unreachable":** Confirm Uvicorn is running on `http://127.0.0.1:8000` and check `http://127.0.0.1:8000/api/v1/health`.
- **`corepack pnpm` unavailable:** Enable Corepack (`corepack enable`) or use `npm run dev` / `npm run build` in `FRONTEND/`.
- **Slow first NLI verification:** Local `TransformersNLIProvider` downloads/initializes on first semantic verification (~`7–8 s` cold, ~`183 ms` warm cached). Use the UI `Cancel` button or deterministic fallback when offline.
- **Ollama unavailable errors:** Ensure `ollama serve` is running and `qwen3:4b` + `nomic-embed-text:latest` are pulled, or switch to `LLM_PROVIDER=mock` / `EMBEDDING_PROVIDER=mock`.
- **SQLite backup/restore:** Never copy an active WAL database with plain file copy. Use:
  ```powershell
  .\.venv\Scripts\python.exe scripts/backup_db.py backup --db data/amigo.db --out data/backups --keep 10
  .\.venv\Scripts\python.exe scripts/backup_db.py verify data/backups/<backup_id>
  .\.venv\Scripts\python.exe scripts/backup_db.py restore data/backups/<backup_id> --target data/restore_test.db
  ```

---

## Future Improvements

1. Run full Docker Compose (`--profile ollama`) and live container coding-sandbox validation on a Docker-enabled host.
2. Benchmark live 60-variation Ollama throughput on GPU hardware.
3. Expand Mathematics and Computer Science scenario-template diversity (separate from core PS8/PS2 hardening).
4. Validate PostgreSQL migration for multi-user horizontal scaling.
5. Remove duplicate coding-sandbox route registrations in `apps/api/routes.py` and untrack runtime DB artifacts from Git tracking.
6. Calibrate PS2 reliability scores on a larger, domain-balanced human-labelled evaluation dataset.

---

## Documentation Index

- [MEMORY.md](MEMORY.md) — Architecture notes, commands, and phase history
- [docs/PHASE_5_FINAL_REPORT.md](docs/PHASE_5_FINAL_REPORT.md) — Final Phase 5 production readiness & release report
- [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) — REST API reference
- [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) — Schema, indexes, WAL & migration details
- [docs/SECURITY.md](docs/SECURITY.md) — Auth, RBAC, CORS, sandbox isolation & audit notes
- [docs/BACKUP_AND_RECOVERY.md](docs/BACKUP_AND_RECOVERY.md) — WAL-safe backup & restore runbook
- [docs/MONITORING_AND_LOGGING.md](docs/MONITORING_AND_LOGGING.md) — Structured logging & readiness probes
- [docs/PRODUCTION_READINESS.md](docs/PRODUCTION_READINESS.md) — Environment separation & checklist
- [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md) — Final release checklist
- [docs/AI_EVALUATION.md](docs/AI_EVALUATION.md) — Evaluation methodology & benchmarks
- [docs/PERFORMANCE.md](docs/PERFORMANCE.md) — Mock and live Ollama benchmarks
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — Local, Ollama & Docker deployment instructions
- [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) — Open limitations & blockers
- [docs/CHANGELOG.md](docs/CHANGELOG.md) — Release history
- [docs/AMYPO_BUTTON_BY_BUTTON_TEST_REPORT.md](docs/AMYPO_BUTTON_BY_BUTTON_TEST_REPORT.md) — Initial QA button-by-button audit
- [docs/AMYPO_REGRESSION_TEST_REPORT.md](docs/AMYPO_REGRESSION_TEST_REPORT.md) — Historical 11-fix QA regression report
