# AMYPO Changelog

## v2.0.0 — Phase 3: AI Quality, Reliability & Performance (2026-12-19)

### Added & Improved
- **PS2 Role-Aware Numeric Contradiction Detection (`apps/verification/contradiction_detector.py`):** Distinguishes formula-definition constants (e.g. `100%` multiplier), identifiers containing digits (`log2`, `H2O`, `CO2`), explanatory examples (`e.g., 50 m/s`), ratios (`3:5`), SI-convertible units (`72 km/h == 20 m/s`), and conservative decimal rounding without suppressing genuine numeric contradictions. Eliminated false `"misleading"` verdicts on live Chemistry (`0.4875 → 0.6875`) and Computer Science (`0.125 → 0.20`).
- **Vite 8.4 Config Cleanup (`FRONTEND/vite.config.ts`):** Migrated `__dirname` → `import.meta.dirname` and JSON import to `with { type: 'json' }`; production build now emits **0 warnings**.
- **AI Performance & Caching (`packages/common/providers/ollama_embedding_provider.py`, `packages/common/rag.py`, `packages/common/providers/local_provider.py`):** Added thread-safe LRU embedding cache (`512` entries, `17/45` hits = `37.8%` in live 5-domain run), bounded TTL RAG context cache (`300 s`, `64` entries, errors never cached), and lowered default `num_ctx` (`4096 → 2048`) to reduce CPU KV-cache pressure.
- **Background Job Restart Recovery (`apps/orchestrator/jobs.py`, `apps/api/main.py`):** Added `recover_orphaned_jobs()` on FastAPI lifespan startup to mark stale non-terminal jobs from prior restarts as `FAILED`, plus DB rollback protection in `_update_job()`.
- **Coding Sandbox Phase 3 Hardening (`apps/evaluator/code_sandbox.py`):** Added `--ipc none`, `MAX_TEST_CASES=50` enforcement inside `execute()`, symlink rejection on temp directories, and `__AMYPO_SANDBOX_JSON__:` sentinel-delimited harness output parsing.
- **Frontend Accessibility Polish (`FRONTEND/src/components/{Shell,ui,Toast}.tsx`):** Escape closes mobile drawer, `Modal` restores focus to trigger on close, and error toasts emit `role="alert"`.

### Verification
- Full backend `pytest tests/ -q` (isolated DB): **468 passed, 0 failed, 3 skipped** (`290.12 s`).
- Frontend `npx tsc --noEmit` (**0 errors**), `npm run test` (**11/11 passed**, `5.05 s`), `npm run build` (`538 ms`, **0 warnings**).
- Playwright E2E v2 (`5174 → 8010`, isolated DB): **16/16 passed**, 0 console/page/HTTP `>=400` errors, 0 overflow.
- Live Ollama 5-domain benchmark (`qwen3:4b` + `nomic-embed-text:latest`): **PASS** (0 errors, 0 timeouts, 10/10 accepted & validated, `0` false `"misleading"` verdicts).

## v2.0.0 — Phase 2 Stabilization (2026-12-19)

### Added
- **Sandboxed Coding Question Execution (`apps/evaluator/code_sandbox.py`):** Two-stage validator — Stage A static AST security policy (blocks disallowed imports, dangerous builtins, dunder escapes, syntax errors) + Stage B hardened Docker runner (`--network none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m --memory 128m --cpus 0.5 --pids-limit 32 --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 -I`). Never executes untrusted code on host (`status: "sandbox_unavailable"` when Docker is absent). Persisted via `coding_execution_results` (`CodingExecutionResultDB`) and exposed at `GET /api/v1/sandbox/health`, `POST /api/v1/coding/execute`, `GET /api/v1/coding/executions/{candidate_id}`.
- **Frontend Unit Tests (Vitest + React Testing Library):** Added `FRONTEND/vitest.config.ts`, `FRONTEND/src/test/setup.ts`, `FRONTEND/src/test/screens.test.tsx`, and `"test": "vitest run"` script covering all 8 screens + `AuthGate` (`10/10` passing).
- **Docker Full-Stack Configs:** Added `FRONTEND/Dockerfile` (multi-stage Node 22 → Nginx 1.27 Alpine), `FRONTEND/nginx.conf`, `.dockerignore`, and `frontend` service in `docker-compose.yml`. Runtime Docker validation remains `BLOCKED` (Docker CLI not installed).
- **Security Audit Tests (`tests/test_security_audit.py`):** Added automated checks for JWT tampering/expiry (`401`), duplicate admin self-assignment (`403`), SQLi/XSS hygiene, rate limiter (`429`), PS8 3-key + `X-AMYPO-*` headers, and PS2 heuristic disclaimer.
- **Live Ollama Benchmark:** Measured real `qwen3:4b` + `nomic-embed-text:latest` across all 5 official domains (0 errors, 0 timeouts, 10/10 generated & validated; documented in `docs/PERFORMANCE.md` and `docs/KNOWN_ISSUES.md`).

### Verification
- Full backend `pytest tests/ -q` (isolated DB): **457 passed, 0 failed, 3 skipped** (`295.17 s`).
- Frontend `npx tsc --noEmit` (**0 errors**), `npm run test` (**10/10 passed**), `npm run build` (`503 ms`).
- Playwright E2E v2 (`5174 → 8010`, isolated DB): **16/16 passed**, 0 console/page/HTTP `>=400` errors, 0 overflow.

## v2.0.0 — 2026-12-19 (Unified PS8 + RAG + PS2 Master System Upgrade)

### Added
- **Persistent runs, candidates & history:** `GET /api/v1/runs`, `GET /api/v1/runs/{run_id}`, `GET /api/v1/runs/{run_id}/candidates`, `PATCH /api/v1/runs/{run_id}/candidates/{candidate_id}`, `POST /api/v1/runs/{run_id}/candidates/bulk-approve`, `POST /api/v1/runs/{run_id}/candidates/{candidate_id}/regenerate`, `GET /api/v1/questions`, `GET /api/v1/dashboard/stats`.
- **Automatic & on-demand PS8→PS2 integration:** `POST /api/v1/runs/{run_id}/verify`, `GET /api/v1/runs/{run_id}/candidates/{candidate_id}/verification-history`, `auto_verify` & `include_run_metadata` query parameters on `POST /api/v1/generate`, plus `X-AMYPO-Run-Id` and status response headers (preserving the exact 3-key default PS8 response contract).
- **Bounded background generation jobs:** `apps/orchestrator/jobs.py` (`ThreadPoolExecutor(max_workers=2)`), `POST /api/v1/generation-jobs`, `GET /api/v1/generation-jobs`, `GET /api/v1/generation-jobs/{job_id}`, `POST /api/v1/generation-jobs/{job_id}/cancel` with genuine stages `QUEUED`, `RUNNING`, `VALIDATING`, `VERIFYING`, `COMPLETED`, `PARTIAL`, `FAILED`, `CANCELLED`.
- **Persistent assessments:** `assessments` and `assessment_questions` tables; `POST /api/v1/assessment` persists fresh or candidate-linked assessments (`source_variation_ids` with duplicate warnings); `GET /api/v1/assessments`, `GET/PATCH /api/v1/assessments/{assessment_id}`.
- **LMS export & approved-only filtering:** `GET /api/v1/runs/{run_id}/export/{json|csv|lms}?approved_only=true` with full provenance (`run_id`, `candidate_id`, `topic`, `learning_objective`, `verification_status`, `approval_status`, `source_references`).
- **Optional Auth, RBAC & Hardening:** `apps/api/security.py` (`bcrypt`, stdlib HS256 JWT, `admin`/`instructor`/`reviewer` roles, ownership checks, path-traversal validator), env-configured `CORS_ORIGINS` allowlist, security headers, `MAX_REQUEST_BODY_BYTES` (`413`), optional sliding-window rate limiter (`429`), safe global exception handler, non-root `Dockerfile`, updated `docker-compose.yml`, and `.env.example`.
- **PS2 official contract & explainability:** `POST /api/v1/verify` accepts `{ response_text, source_context }` aliases alongside AMYPO's `{ question, answer, evidence }`, emitting additive `reliability_score`, `hallucination_probability` (explicitly annotated heuristic), `verdict`, `flagged_spans`, `verification_method`, `supporting_evidence`, `contradicting_evidence`, `source_title`, `verified_at`.
- **Frontend v2 upgrades:** Database-driven Dashboard with dependency-free SVG charts (`TrendColumnChart`, `DonutBreakdown`, `HorizontalBarChart`), `React.lazy` screen code-splitting (`-31%` gzipped entry bundle), tracked background-job Generate workspace with candidate approval/rejection/regeneration/PS2 verification, persistent Question Library with lineage & provenance modal, persistent Assessment reopen/approve, LMS Export Center, and side-by-side Verification Claim vs Evidence cards.
- **Documentation & tests:** `tests/test_master_upgrade.py`, `docs/SYSTEM_UPGRADE_AUDIT.md`, `docs/API_DOCUMENTATION.md`, `docs/DATABASE_DESIGN.md`, `docs/SECURITY.md`, `docs/PERFORMANCE.md`, `docs/DEPLOYMENT.md`, `docs/KNOWN_ISSUES.md`, `docs/CHANGELOG.md`.

### Fixed
- **Mathematics 60-variation shortfall (`51/60` → `60/60`):** Expanded `_MATH_CANONICAL_TEMPLATE_VARIANTS` in `apps/generator/variation.py` with 7 distinct domain-accurate phrasings per scenario family while keeping `duplicate_threshold=0.85` untouched.
- **Candidate ID linkage across formats:** `GenerationRepository.save_run()` now maps `candidate_id` explicitly before `question_type` formatting (`mcq`/`fill_blank`/`coding`/`descriptive`).
- **Grammar & distractor quality:** Added `_indefinite_article()` helper (`"an aircraft"`), SymPy safe equivalence checking (`are_math_equivalent`), SI unit conversions (`km/h ↔ m/s`, `km ↔ m`, etc.), and unique MCQ option enforcement (`validate_mcq_options`).
- **Previous 11 QA fixes preserved:** Numeric contradiction matching, pipe-delimited MCQ options, `/verification/reviews` route ordering, `question_type` propagation, single skip-to-content link, singleton-cached NLI (`183 ms` warm), Tailwind `@layer` CSS resets, Assessment preview & CSV `options`, clean review reason strings, word-bounded unit extraction, and responsive polish.

## v1.5.0 — Earlier Validation
- Frontend redesign, button-by-button Playwright QA report (`docs/AMYPO_BUTTON_BY_BUTTON_TEST_REPORT.md`), and 11 QA fixes (`docs/AMYPO_REGRESSION_TEST_REPORT.md`).


## Phase 4 — Product Readiness & Production Hardening (2026-12-19)

### Added
- `apps/api/backup.py` & `scripts/backup_db.py` — WAL-safe SQLite + ChromaDB backup, SHA-256 verification, retention pruning, and non-destructive restore CLI.
- `apps/api/observability.py` — structured JSON event logging with recursive secret/PII scrubbing and string truncation.
- `GET /api/v1/health/live`, `GET /api/v1/health/ready`, and `GET /api/v1/admin/backups`.
- `tests/test_phase4_readiness.py` — backup/restore, observability scrubbing, readiness probes, cross-user auth/ownership isolation, and labelled 8-category PS2 evaluation benchmark.
- Phase 4 documentation: `docs/BACKUP_AND_RECOVERY.md`, `docs/MONITORING_AND_LOGGING.md`, `docs/PRODUCTION_READINESS.md`, `docs/RELEASE_CHECKLIST.md`, `docs/AI_EVALUATION.md`.

### Security
- Closed auth/ownership gaps on `GET /verification/history`, `GET /verification/{id}`, `GET /verification/reviews`, `GET /verification/reviews/{claim_id}/history`, `GET /reviews`, `POST /repairs`, and `GET /repairs/{candidate_id}`.
