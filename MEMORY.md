# AMYPO Project Memory

Last updated: **2026-12-19 (v2.0.0 — Phase 3 Complete)**  
Project root: `D:\Projects\AMYPO 1` | Branch: `feature/rag-implementation` (uncommitted working tree — **do not commit, push, reset, clean, stash, or switch branches without explicit permission**).

---

## 1. Quick Orientation

AMYPO (legacy internal package name: **AMIGO**) integrates:
- **PS8 — Question Variation Generation:** Up to 60 variations across 5 official domains (`Mathematics`, `Physics`, `Electrical Engineering`, `Chemistry`, `Computer Science`) and 5 formats (`quantitative`, `mcq`, `fill_blank`, `coding`, `descriptive`).
- **RAG — Knowledge Retrieval & Provenance:** `data/knowledge_base` → heading-aware chunking → persistent ChromaDB (`data/chroma`) → lossless `GenerationIntegrationDB` / `GenerationEvidenceDB`.
- **PS2 — Hallucination Detection & Verification:** Atomic claims, evidence matching, role-aware numeric/unit/ratio/formula-constant/negation contradiction detection (`contradiction_detector.py`), citations, source checks, optional cached local DeBERTa NLI (`cross-encoder/nli-deberta-v3-small`), and human review.
- **Coding Sandbox (Phase 2–3):** `apps/evaluator/code_sandbox.py` — static AST policy validation + `MAX_TEST_CASES=50` cap + hardened Docker execution (`--network none`, `--ipc none`, read-only FS, non-root `65534:65534`, sentinel-delimited JSON output, symlink guard, CPU/RAM/PID limits, timeout); never runs untrusted code on the host machine.

No paid APIs required. `mock` is strictly for testing/dev; live local inference uses **Ollama `0.40.24`** (`qwen3:4b` + `nomic-embed-text:latest`).

---

## 2. Core Files & Architecture

- **API & middleware:** `apps/api/main.py` (CORS allowlist, security headers, `413` body guard, optional `429` rate limiter, safe global exception handler, `X-Request-Id`).
- **Routes:** `apps/api/routes.py` (PS8, RAG, PS2, runs, jobs, library, assessments, LMS/CSV/JSON exports, auth, dashboard stats, coding sandbox).
- **Config & security:** `packages/common/config.py`, `apps/api/security.py` (`bcrypt`, HS256 JWT, `AUTH_ENABLED=false` default, RBAC, ownership, path-traversal validator).
- **Database:** `apps/api/database.py` (SQLite WAL + `busy_timeout=5000` + `foreign_keys=ON`, additive `_run_migrations()`, optional `DATABASE_URL`), `apps/api/models.py` (15 ORM tables incl. `coding_execution_results`), `apps/api/repository.py`.
- **Orchestration & generation:** `apps/orchestrator/agent.py`, `apps/orchestrator/jobs.py` (`ThreadPoolExecutor(max_workers=2)`), `apps/orchestrator/candidate_verification.py`, `apps/generator/*`, `apps/evaluator/{answer_validator,code_sandbox}.py`.
- **Verification:** `apps/verification/{service,claim_extractor,contradiction_detector,reliability_scorer,nli_provider,consistency,evaluation}.py`.
- **Frontend:** `FRONTEND/src/` (`App.tsx` with `React.lazy` splitting + `AuthGate`, `api/*`, `components/{Shell,Charts,Toast,ui}.tsx`, 8 screens, `src/test/screens.test.tsx` with Vitest + RTL).
- **Docker:** `Dockerfile`, `FRONTEND/Dockerfile`, `FRONTEND/nginx.conf`, `.dockerignore`, `docker-compose.yml` (adds `frontend` service + optional `ollama` profile).

---

## 3. Critical Decisions & Gotchas

1. **Backward-compatible `POST /api/v1/generate`:** Exact 3-key JSON (`variations`, `duplicate_rate`, `selection`) preserved; persisted run ID returned in `X-AMYPO-Run-Id` header (and JSON when `?include_run_metadata=true`).
2. **Backward-compatible `POST /api/v1/verify`:** Accepts both `{question, answer, evidence}` and official PS2 v1.0 `{response_text, source_context}`. Emits additive `reliability_score`, `hallucination_probability` (explicitly annotated uncalibrated heuristic), `verdict`, `flagged_spans`, `verification_method`, `supporting_evidence`, `contradicting_evidence`.
3. **Static route ordering:** `GET /api/v1/verification/reviews` MUST remain above `GET /api/v1/verification/{verification_id}`.
4. **Never execute untrusted code on host:** Without Docker, `/api/v1/coding/execute` runs static AST checks only and returns `status: "sandbox_unavailable"`. Execution failure/unavailability is never treated as proof that a question is invalid.
5. **Vite dev proxy env var:** Reads `VITE_API_URL` (defaults to `http://localhost:8000`). Always set `$env:VITE_API_URL = "http://127.0.0.1:8010"` BEFORE starting Vite in isolated QA tests.
6. **Live DB baseline:** `data/amigo.db` (`generation_runs=171`, `question_variations=4101`, `review_items=496`, `verification_runs=82`). Always isolate tests via `$env:DB_PATH`.
7. **Excluded work (Phase 2):** Mathematics (`21.57%`) and Computer Science (`38.27%`) mock-mode duplicate rates remain intentionally untouched and documented as known limitations; `duplicate_threshold=0.85` unchanged.
8. **Live Ollama hardware & Phase 3 note:** Measured on Intel i3-1315U (6C/8T, 16 GB RAM, CPU-only). Phase 3 lowered `num_ctx` default `4096 → 2048`, added thread-safe LRU embedding caching (`512` entries, `17/45` hits = `37.8%` requests eliminated in live 5-domain run), and added TTL RAG context caching (`300 s`, `64` entries, errors never cached). Total 5-domain 2-variation wall time: `280.57 s → 277.01 s` (CPU-bound token generation dominates).
9. **PS2 formula-constant fix (Phase 3):** Role-aware numeric contradiction detection eliminated false `"misleading"` flags on both live Chemistry (`0.4875 misleading → 0.6875 partially_reliable`) and live CS (`0.125 misleading → 0.20 partially_reliable`) without suppressing genuine formula-constant, SI-converted, ratio, decimal, or integer contradictions.
10. **Job restart recovery (Phase 3):** `recover_orphaned_jobs()` runs in `apps/api/main.py` lifespan startup to transition stale `QUEUED`/`RUNNING`/`VALIDATING`/`VERIFYING` jobs left by a crash/restart to `FAILED`.

---

## 4. Key Commands

```powershell
# Backend (mock / dev)
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --reload

# Backend (live Ollama)
$env:LLM_PROVIDER="local"; $env:EMBEDDING_PROVIDER="ollama"
$env:LOCAL_MODEL="qwen3:4b"; $env:EMBEDDING_MODEL="nomic-embed-text:latest"
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000

# Backend full test suite (isolated DB)
$env:DB_PATH = "$env:TEMP\amypo_pytest.db"
.\.venv\Scripts\python.exe -m pytest tests/ -q

# Frontend checks & tests
Set-Location FRONTEND
npx tsc --noEmit
npm run test
npm run build
```

---

## 5. Latest Verified Status (2026-12-19)

- **Backend `pytest tests/ -q`:** **468 passed, 0 failed, 3 skipped** (`290.12 s`).
- **Frontend `npx tsc --noEmit`:** **0 errors** | **Vitest (`npm run test`):** **11/11 passed** (`5.05 s`) | **Vite build:** `538 ms`, **0 warnings** (`index-*.js` `261.70 kB` / `81.92 kB` gz).
- **Playwright E2E v2 (`5174 → 8010`, isolated DB):** **16/16 passed**, 0 console/page/HTTP `>=400` errors, 0 overflow.
- **Live Ollama benchmark (`qwen3:4b` + `nomic-embed-text:latest`):** **PASS** (0 errors, 0 timeouts, 10/10 accepted & validated, `0` false `"misleading"` verdicts across all 5 domains, `17/45` embedding cache hits).
- **Docker runtime validation:** **BLOCKED** (Docker CLI/Desktop not installed in this environment). Config artifacts ready (`FRONTEND/Dockerfile`, `FRONTEND/nginx.conf`, `.dockerignore`, updated `docker-compose.yml`).
- **Remaining tasks:** Docker runtime verification + live container sandbox test on a Docker-enabled host; live Ollama GPU/server 60-variation benchmark; minor grammar quirk in Chemistry `"In a aspirin"` template; reduce Math/CS duplicate rates in a future authorized phase.


---

## Phase 4 — Final Product Readiness & Production Hardening (2026-12-19)

- **WAL-safe backup & recovery:** `apps/api/backup.py`, `scripts/backup_db.py`, `GET /api/v1/admin/backups`, `docs/BACKUP_AND_RECOVERY.md`. Verified live read-only drill (`live_drill_20261219T150233Z`, `26,755,072` bytes, SHA-256 `4129ce0375c99e63c7e060d53a4e47be4476fc29a83dbc100ae6628d0384c410`, `PRAGMA integrity_check = ok`, non-destructive restore verified).
- **Observability & probes:** `apps/api/observability.py` (structured JSON `log_event` with recursive secret/PII scrubbing & 500-char string truncation), `GET /api/v1/health/live`, `GET /api/v1/health/ready` (`api`, `database`, `llm_provider`, `embedding_provider`, `rag`, `verification`, `coding_sandbox`; returns `503` on DB failure).
- **Auth & ownership hardening:** Closed ownership/role gaps on `GET /verification/history`, `GET /verification/{id}`, `GET /verification/reviews`, `GET /verification/reviews/{claim_id}/history`, `GET /reviews`, `POST /repairs`, `GET /repairs/{candidate_id}`, and `GET /admin/backups`. Preserves 100% backward compatibility when `AUTH_ENABLED=false`.
- **Labelled PS2 evaluation (N=8 deterministic):** `precision=1.0`, `recall=1.0`, `f1=1.0`, `fpr=0.0`, `fnr=0.0` (see `docs/AI_EVALUATION.md`).
- **New Phase 4 docs:** `docs/BACKUP_AND_RECOVERY.md`, `docs/MONITORING_AND_LOGGING.md`, `docs/PRODUCTION_READINESS.md`, `docs/RELEASE_CHECKLIST.md`, `docs/AI_EVALUATION.md`.
- **Remaining blockers (unchanged):** Docker CLI not installed on this host; CPU-only Intel i3-1315U host (GPU 60-variation Ollama SLA `< 5 min` pending GPU hardware).
- **Version note:** API reports `2.0.0`; `pyproject.toml` remains `1.5.0` (documented in `docs/RELEASE_CHECKLIST.md`).


---

## Phase 5 — Final Production Readiness & Release Validation (2026-12-19)

- **Version aligned:** `pyproject.toml` `1.5.0` → **`2.0.0`**.
- **`.gitignore` hardened:** Added `data/*.db-wal`, `data/*.db-shm`, `data/backups/`, `data/fine_tuning_dataset.jsonl` (note: these files remain tracked in commit `46dde9d` until the user runs `git rm --cached` in a follow-up commit).
- **Sensitive-data check:** `data/amigo.db` `users=0`; `data/fine_tuning_dataset.jsonl` `0` email/secret hits; source scan `0` hardcoded secrets; `npm audit --omit=dev` `0` vulnerabilities.
- **Expanded PS2 evaluation (`N=24`, deterministic):** `TP=14, FP=0, TN=10, FN=0`, `precision=1.0`, `recall=1.0`, `f1=1.0`, `fpr=0.0`, `fnr=0.0`, `14.08 ms` (`tests/test_phase5_evaluation.py`).
- **Live Ollama smoke check:** `nomic-embed-text:latest` `386.14 ms` → cached `0.03 ms` (`dim=768`); `qwen3:4b` cold smoke `25,980.87 ms` (`ok=true`); unavailable host handled gracefully.
- **Final suites:** Backend `474 passed, 3 skipped, 0 failed` (`327.09 s`), `tsc --noEmit` `0` errors, Vitest `11/11`, `vite build` `0` warnings (`803 ms`), Playwright E2E v2 **`16/16 passed`**.
- **Report:** `docs/PHASE_5_FINAL_REPORT.md`.
- **Release status:** **READY WITH DOCUMENTED LIMITATIONS** (Docker CLI absent on host; CPU-only host for GPU SLA).
