# AMYPO — Learning Intelligence Platform (`v2.0.0`)

**AMYPO** is an integrated, local-first educational AI platform combining two problem statements over a shared **RAG + evidence-provenance** backbone and persistent **SQLite (WAL)** storage (internal Python package name: `amigo`, version **`2.0.0`**):

- **PS8 — Question Iteration and Variation Generation:** Parses seed academic questions, extracts learning objectives and Bloom's levels, generates structured variation blueprints across five academic domains and five formats, solves canonical answers deterministically, filters duplicates/invalid candidates, runs bounded targeted regeneration, and routes low-confidence items to a human review queue.
- **PS2 — AI Hallucination Detection and Evidence-Based Answer Verification:** Decomposes AI-generated or submitted answers into atomic factual claims, matches claims against candidate-specific stored RAG evidence or caller-supplied context, validates citations, detects numeric/unit/role and polarity contradictions, optionally runs local NLI, computes transparent **uncalibrated heuristic** reliability indicators, and records auditable human review decisions.

---

## How PS8 and PS2 Work Together

1. **PS8** retrieves domain-specific Markdown chunks from ChromaDB (`data/chroma/`), generates RAG-grounded variations via local Ollama (`qwen3:4b`), and saves accepted questions, answer keys, and exact retrieved evidence chunks in SQLite (`generation_runs`, `question_variations`, `generation_integrations`, `generation_evidence`).
2. **PS2** can verify candidate answers either **integrated** (`auto_verify=true` on `POST /api/v1/generate` or `POST /api/v1/runs/{run_id}/verify` — locking each candidate's exact stored provenance so a retriever cannot silently swap evidence) or **standalone** (`POST /api/v1/verify`, `/evaluate`, `/verification/consistency`).
3. **Human-in-the-loop:** Flagged PS8 items go to `review_items` (**Review Queue**), and flagged PS2 claims go to `verification_claims` / `verification_review_history` (**Verification Review**) without overwriting automated outputs.

See the full diagram: [docs/AMYPO_Architecture.png](docs/AMYPO_Architecture.png) · [docs/AMYPO_Architecture.pdf](docs/AMYPO_Architecture.pdf) · [docs/AMYPO_Architecture.md](docs/AMYPO_Architecture.md).

---

## Implemented Features

### PS8 — Question Generation & Bank
- **Five supported academic domains:** Physics, Mathematics, Electrical Engineering, Chemistry, and Computer Science (`45` curated `.md` docs = `9` per domain).
- **Five question formats:** `quantitative`, `mcq`, `fill_blank`, `coding`, and `descriptive`.
- **Seed parsing & learning objective extraction:** Extracts numeric values, units, entities, and core competency (`parser.py`, `seed_analyzer.py`, `objective.py`).
- **Blueprint planning & variation generation:** Structured parameter/scenario blueprints realized via Ollama `qwen3:4b` (or deterministic `mock` mode for CI/tests).
- **Deterministic answer solving & validation:** Formula cross-checks (`solver.py`), answer-key/objective validation, MCQ option checks, and AST-guarded optional Docker coding sandbox (`code_sandbox.py`).
- **Difficulty & Bloom's taxonomy evaluation:** 6-level Bloom classification (*Remember → Create*) and difficulty-equivalence gating (`EQUIVALENCE_TOLERANCE = 0.25`).
- **Hybrid duplicate detection & ranking:** Preserves numeric values (`0.45·semantic + 0.40·lexical + 0.15·structural`, `DUPLICATE_THRESHOLD = 0.85`), post-gate weighted ranking, greedy diverse selection, and bounded targeted regeneration (`MAX_REGENERATION_ATTEMPTS = 12`).
- **Question Bank, Review Queue, Assessments & Exports:** Persistent Library, multi-step Assessment Builder, responsive Review Queue, background jobs (`POST /api/v1/generation-jobs`), and JSON / CSV / `amypo-lms-v1` exports (including `?approved_only=true`).

### PS2 — Hallucination Detection & Verification
- **Atomic claim extraction & evidence retrieval:** Splits answers into auditable `AtomicClaim` items; distinguishes empty retrieval (`empty`) from retrieval errors (`failed`).
- **Evidence matching & citation validation:** Overlap matching with excerpts; verifies explicit citation tokens (marked unavailable when answers contain no citations).
- **Numeric, unit-, role- & polarity-aware contradiction checks:** Separates `formula_constant`, `ratio`, `example`, and `measurement`; converts SI units (`km/h ↔ m/s`); normalizes English cardinal words (`three ↔ 3`); flags opposing polarity.
- **Optional local NLI & explicit fallback:** Supports lazy cached `cross-encoder/nli-deberta-v3-small` (`local_files_only=True`) or labelled `deterministic+nli_fallback`.
- **Verification history & human review:** Persists `verification_runs`, `verification_claims`, `candidate_verification_history`, and `verification_review_history`.

### Frontend & Platform
- **8 lazy-loaded React screens:** Dashboard, Generate, Assessment Builder, Review Queue (mobile cards / tablet table / sticky desktop inspector), Verification, Question Library, Export Center, and Settings.
- **App-wide theme system:** **Dark** (default), **Light**, and **System** (live Windows OS theme sync), persisted under `localStorage` key `amypo_theme_mode_v1`.
- **Optional Auth, RBAC & backups:** Env-gated JWT/bcrypt authentication (`AUTH_ENABLED=true|false`) with `admin`/`instructor`/`reviewer` roles, owner-scoped reads, and WAL-safe backup CLI (`scripts/backup_db.py`).

---

## Technology Stack

| Layer | Technology & Verified Version |
| --- | --- |
| **Frontend** | React `19.0`, TypeScript `5.7`, Vite `8.4`, Tailwind CSS `4.0`, `lucide-react` `1.84` (served by Nginx `1.27-alpine` in Docker) |
| **Backend API** | Python `3.12`, FastAPI `0.168.3` (API v`2.0.0`), Pydantic `2.14.4`, Uvicorn |
| **LLM Runtime & Model** | **Ollama** (`0.40.25` current host / `0.40.24` prior CPU bench) serving **`qwen3:4b`** (GGUF `Q4_K_M`, `2.5 GB`, `num_ctx=2048`) |
| **Embeddings** | **`nomic-embed-text:latest`** (GGUF `F16`, `274 MB`, `768`-dim vectors, LRU cache `max=512`) |
| **Optional NLI Model** | `cross-encoder/nli-deberta-v3-small` *(optional, lazy import, `local_files_only=True` — not required for startup)* |
| **Vector Store & DB** | ChromaDB `1.5.9` (cosine HNSW, `data/chroma/`) + SQLAlchemy `2.1.10` / SQLite WAL (`data/amigo.db`) |
| **Containers** | Docker Desktop `4.103.0`, Docker Engine `29.10.2`, Docker Compose `v5.8.1` (WSL 2) |
| **Testing** | `pytest` (`tests/`), Vitest `5.1.2` + React Testing Library (`FRONTEND/`), Playwright E2E |

> **Pretrained Models Only:** AMYPO uses pretrained open-weight models served locally as-is. **No** fine-tuning, LoRA, or custom model training was performed (`models/` contains no weights; `data/fine_tuning_dataset.jsonl` is an append-only generation log only).

---

## Quick Start — Docker Compose (Primary Evaluator Command)

### Prerequisites
- **Docker Desktop** with Docker Compose (WSL 2 backend on Windows)
- **Ollama** running on the host machine with both models pulled:
  ```powershell
  ollama pull qwen3:4b
  ollama pull nomic-embed-text:latest
  ```
- Optional: copy `.env.example` to `.env` if customizing settings (defaults target local Ollama + SQLite WAL).

> **Important:** If local `uvicorn` (`:8000`) or `vite` (`:5173`) processes are already running, stop them before launching Docker to avoid port conflicts and concurrent writes to `data/amigo.db-wal`.

### Start the Stack

```powershell
Set-Location C:\amypo\amypo-ps8-ps-2-main
docker compose up --build
```

*(Add `-d` to run detached in the background.)*

### Service URLs

| Service | URL |
| --- | --- |
| **Frontend (React App via Nginx)** | http://localhost:8080 |
| **Backend API (FastAPI)** | http://localhost:8000 |
| **Interactive Swagger Docs** | http://localhost:8000/docs |
| **Live OpenAPI JSON** | http://localhost:8000/openapi.json |
| **Health Summary (DB + Ollama)** | http://localhost:8000/api/v1/health |
| **Liveness Probe** | http://localhost:8000/api/v1/health/live |
| **Readiness Probe** | http://localhost:8000/api/v1/health/ready |

### Data Persistence & Safe Shutdown
- `docker-compose.yml` bind-mounts `./data:/app/data` (preserving `amigo.db`, `amigo.db-wal`, `amigo.db-shm`, and `chroma/`) and `./data/knowledge_base:/app/data/knowledge_base:ro` (read-only Markdown corpus).
- Backend reaches host Windows Ollama via `DOCKER_LOCAL_BASE_URL` (default `http://host.docker.internal:11434`), keeping `.env`'s `LOCAL_BASE_URL=http://127.0.0.1:11434` intact for non-Docker runs.
- **Safe shutdown:** run `docker compose stop` or `docker compose down`. **Never** run `docker compose down -v`, `docker volume prune`, or `docker system prune`.
- **Verification note:** On this host (`2026-12-20`), both `api` (`:8000`) and `frontend` (`:8080`) containers are running and healthy (`database: ok`, `llm_status: available`, `embedding_status: available`). A **fresh-clone** `docker compose up --build` test has **not** yet been performed.

### Troubleshooting
- **Ollama unreachable from container:** If `/api/v1/health` reports `unavailable`, verify Ollama is running (`ollama list`). On Windows, if loopback blocks access, set `OLLAMA_HOST=0.0.0.0:11434` for your User env and restart Ollama (see [docs/DOCKER_SETUP.md](docs/DOCKER_SETUP.md)).
- **Port `8000` or `8080` already in use:** Stop the conflicting process or override `API_PORT` / `FRONTEND_PORT` in `.env`.
- **Backup before upgrades:** Never copy an active WAL DB with plain file copy — run `.\.venv\Scripts\python.exe scripts\backup_db.py`.

---

## Local Non-Docker Development (Optional)

```powershell
# Backend (from project root)
.\.venv\Scripts\Activate.ps1
$env:LLM_PROVIDER = "ollama"        # or "mock" for offline CI/testing
$env:EMBEDDING_PROVIDER = "ollama"  # or "mock"
python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --reload

# Frontend (separate terminal)
Set-Location FRONTEND
npm install
npm run dev   # http://localhost:5173
```

---

## Submission Deliverables & Documentation Index

### Official Hackathon Submission Artifacts
- **Model & Technique Card:** [Markdown](docs/AMYPO_Model_Technique_Card.md) · [PDF](docs/AMYPO_Model_Technique_Card.pdf) · [PNG](docs/AMYPO_Model_Technique_Card.png)
- **OpenAPI 3.1 Specification (`45/45` unique endpoints):** [docs/AMYPO_OpenAPI.yaml](docs/AMYPO_OpenAPI.yaml)
- **Postman Collection v2.1 (`10` folders, `45` requests):** [docs/AMYPO_Postman_Collection.json](docs/AMYPO_Postman_Collection.json)
- **System Architecture Diagram:** [Markdown](docs/AMYPO_Architecture.md) · [PDF (Landscape)](docs/AMYPO_Architecture.pdf) · [PNG (`2400×1350`)](docs/AMYPO_Architecture.png)
- **Consolidated Evaluation Report:** [docs/AMYPO_Final_Evaluation_Report.md](docs/AMYPO_Final_Evaluation_Report.md)

### Engineering & Operations Docs
- [docs/DOCKER_SETUP.md](docs/DOCKER_SETUP.md) — Windows + Docker Desktop + host Ollama runbook
- [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) — REST API overview
- [docs/AI_EVALUATION.md](docs/AI_EVALUATION.md) · [docs/PERFORMANCE.md](docs/PERFORMANCE.md) · [docs/SYSTEM_EVALUATION_BASELINE.md](docs/SYSTEM_EVALUATION_BASELINE.md) — Detailed benchmarks
- [docs/PHASE_5_FINAL_REPORT.md](docs/PHASE_5_FINAL_REPORT.md) · [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) · [docs/VERIFICATION.md](docs/VERIFICATION.md)
- [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) · [docs/BACKUP_AND_RECOVERY.md](docs/BACKUP_AND_RECOVERY.md) · [docs/SECURITY.md](docs/SECURITY.md) · [docs/MONITORING_AND_LOGGING.md](docs/MONITORING_AND_LOGGING.md) · [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)

---

## Evaluation Summary & Known Limitations

Modes are **strictly separated** — never treat mock or small deterministic tests as live LLM or official benchmark results:

| Mode | Scope / Size | Key Result |
| --- | --- | --- |
| **Official Hackathon Harness** | PS8 & PS2 official datasets | **PENDING** *(not yet identified/executed)* |
| **Deterministic PS2** | `N=8` (Ph.4) & `N=24` (Ph.5) | `Precision=1.0`, `Recall=1.0`, `F1=1.0`, `FPR=0.0` (`14.08 ms` total for `N=24`); small rule suites |
| **Hybrid Local NLI** | `N=5` mocked pairs, CPU DeBERTa | `5/5` agreement with deterministic PS2 (`5.58 s` cold load, `65.10 ms` warm mean) |
| **Mock PS8 (60-var)** | 5 domains × 60 (`dup_thresh=0.85`) | Physics `0.00%`, EE `1.64%`, Chemistry `6.25%`, **Math `21.57%`**, **CS `38.27%`** |
| **Live Ollama (No Mock)** | 5 domains × 2 (`10` var, CPU-only i3-1315U) | `10/10` accepted & valid, `0` false `misleading`, `277.01 s` total (CS `50%` dup retry) |
| **Automated Tests** | Backend (`pytest`) / Frontend (`vitest`) | Backend `474 passed, 3 skipped, 0 failed` (Ph.5); Frontend `13/13 passed`, `tsc` `0` errors, `vite build` `715 ms` (`2026-12-20`) |

### Key Disclosures
- **Near-duplicates (Math & CS):** Mock 60-variation duplicate rates remain above `10%` in Mathematics (`21.57%`) and Computer Science (`38.27%`); live 2-variation CS run observed `50.0%`.
- **Real-model throughput:** On CPU-only Intel i3-1315U, 60 live `qwen3:4b` variations extrapolate to `~22–25+ min` (above the `<5 min` target). Active RTX 5050 GPU offload, peak RAM/CPU/VRAM profiling, and a GPU 60-variation benchmark remain **PENDING**.
- **Uncalibrated heuristic scores:** PS2 `reliability_score` and `hallucination_probability` / `hallucination_estimate` are transparent rule indicators — **not** statistically calibrated probabilities of factual truth.
- **Single-node architecture:** SQLite WAL and in-process rate limits/job cancel events suit single-node deployments; enable `AUTH_ENABLED=true` with a persistent `SECRET_KEY` for multi-user environments.

See [docs/AMYPO_Final_Evaluation_Report.md](docs/AMYPO_Final_Evaluation_Report.md) and [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) for full details.

---

## Running Tests (Isolated Database)

```powershell
# Backend tests (never touches live data/amigo.db)
$env:DATABASE_URL = "sqlite:///$env:TEMP/amypo_pytest.db"
.\.venv\Scripts\python.exe -m pytest tests/ -q

# Frontend typecheck, unit tests & production build
Set-Location FRONTEND
npx tsc --noEmit
npm test
npm run build
```
