# AMYPO — Complete System Upgrade Audit (Phase 1)

**Date:** 2026-12-19  
**Repository:** `D:\Projects\AMYPO 1` (`feature/rag-implementation`)  
**Scope:** Unified audit of PS8 (Question Iteration & Variation Generation), RAG (Knowledge Retrieval & Evidence Provenance), PS2 (Hallucination Detection & Reliability Scoring), Backend/API, Database, Frontend, Security, Performance, Testing, Deployment, and Documentation.

---

## 1. Official Requirements Baseline

Derived from the local official reference documents (kept untouched outside this repository):

| Source Document | Key Official Requirements |
|---|---|
| `D:\Projects\amypo\ps8 doc.pdf` | Generate up to 60 distinct, difficulty-equivalent, objective-preserving variations per seed question; ≥ 5 academic domains (Mathematics, Physics, Electrical Engineering, Chemistry, Computer Science); near-duplicate rate `< 10%`; generation target `< 5 min / 60`; REST API (`POST /api/v1/generate`, `GET /api/v1/domains`, `GET /api/v1/health`); CSV/JSON export; human review queue; local open-weight LLM (no paid APIs). |
| `D:\Projects\amypo\PS2_Hallucination_Detection.pdf` | Claim-level verification & hallucination detection; contradiction detection; source/citation checks; explainable verdicts (`trustworthy`, `partially_reliable`, `misleading`, `fabricated`); reliability score & flagged spans; official REST schema supporting `response_text` + optional `source_context`; analysis latency target `< 10s`; no paid third-party APIs. |
| `D:\Projects\amypo\ps8,2_n.pdf` | Combined PS8 + RAG + PS2 Stage 1 workflow: instructor input → generation → quality validation → RAG provenance → verification → review → assessment export. |

---

## 2. Existing Architecture

- **Backend:** FastAPI (`apps/api/main.py`, `routes.py`, `dependencies.py`), SQLAlchemy 2.1 (`apps/api/models.py`, `database.py`, `repository.py`), SQLite (`data/amigo.db`).
- **PS8 Generator:** `apps/generator/` (`parser.py`, `objective.py`, `seed_analyzer.py`, `planner.py`, `blueprint.py`, `variation.py`, `solver.py`, `answer.py`, `question_type_generator.py`, `assessment.py`, `ranking.py`, `selection.py`).
- **PS8 Evaluators:** `apps/evaluator/` (`difficulty.py`, `duplicate.py`, `answer_validator.py`, `objective_validator.py`, `bloom.py`, `specialized.py`).
- **Orchestrator & Integration:** `apps/orchestrator/` (`agent.py`, `pipeline.py`, `interfaces.py`, `integration.py`, `candidate_verification.py`).
- **RAG Layer:** `packages/common/rag.py`, `packages/common/rag_modules/` (`document_loader.py`, `chunker.py`, `knowledge_base_indexer.py`), `packages/common/providers/` (`chroma_vector_store.py`, `ollama_embedding_provider.py`, `local_provider.py`, `mock_provider.py`).
- **PS2 Verification:** `apps/verification/` (`service.py`, `claim_extractor.py`, `contradiction_detector.py`, `citation_validator.py`, `evidence_matcher.py`, `source_registry.py`, `reliability_scorer.py`, `consistency.py`, `nli_provider.py`, `evaluation.py`).
- **Frontend:** React 19, TypeScript 5.7, Vite 8.1.7, Tailwind CSS v4 (`FRONTEND/src/screens/`, `components/`, `api/`, `store/`).

---

## 3. Audit Findings Matrix

| # | Category | Finding | Severity | Affected Files | Planned Fix |
|---|---|---|---|---|---|
| 1 | Working | PS8 `POST /api/v1/generate`, `GET /api/v1/domains`, `GET /api/v1/health`, CSV/JSON export, review queue, and all 5 `question_type` formats (`quantitative`, `mcq`, `fill_blank`, `coding`, `descriptive`) work. | — | `apps/api/routes.py`, `apps/orchestrator/agent.py`, `apps/generator/question_type_generator.py` | Preserve contracts; extend additively. |
| 2 | Working | `GenerationIntegrationDB`, `GenerationEvidenceDB`, and `CandidateVerificationService` already store lossless per-candidate evidence and avoid substituting unrelated passages. | — | `apps/api/models.py`, `apps/api/repository.py`, `apps/orchestrator/candidate_verification.py` | Expose via public APIs rather than duplicating. |
| 3 | Working | Singleton-cached `TransformersNLIProvider` drops warm NLI inference from `11,293ms` → `183ms`. | — | `apps/verification/nli_provider.py` | Preserve; surface method metadata. |
| 4 | Broken | **Mathematics 60-variation shortfall (`51/60`):** `_MATH_CANONICAL_TEMPLATES` has only 10 single-sentence lambdas, causing 141/141 rejections as near-duplicates (`duplicate_rate=0.7344`, score `0.8618 > 0.85`). | **High** | `apps/generator/variation.py` | Add multiple distinct domain-accurate wording templates per scenario family while keeping `0.85` threshold and requirement checks unchanged. |
| 5 | Broken | `GenerationRepository.save_run()` matches `candidate_id` by exact `question`/`answer_key` equality, which breaks linkage whenever `question_type != "quantitative"` transforms the text. | **High** | `apps/api/repository.py`, `apps/orchestrator/agent.py`, `packages/schemas/models.py` | Link `candidate_id` explicitly by candidate ID/index map before formatting output text. |
| 6 | Broken | Grammar bug `"for a {bp.scenario}"` (e.g., `"a aircraft"`) in coding/descriptive templates. | **Low** | `apps/generator/question_type_generator.py:144,193` | Use proper indefinite-article helper (`"a"` vs `"an"`). |
| 7 | Partial / Missing | `POST /api/v1/generate` does not return the persisted `run_id`, status, accepted/rejected counts, or optional `auto_verify`. Rejected candidates are not persisted to the run history. | **High** | `apps/api/routes.py`, `apps/api/repository.py`, `apps/api/models.py`, `packages/schemas/models.py` | Add additive run fields and persist both accepted and rejected candidates with rejection reasons and validation summaries. |
| 8 | Missing | No public REST APIs for persistent runs (`GET /api/v1/runs`, `/{run_id}`, `/{run_id}/candidates`, candidate approval/bulk-approve/regenerate, `POST /api/v1/runs/{run_id}/verify`, LMS export, `approved_only` filter), persistent library (`GET /api/v1/questions`), dashboard stats (`GET /api/v1/dashboard/stats`), or background jobs (`POST/GET/cancel /api/v1/generation-jobs`). | **High** | `apps/api/routes.py`, `apps/api/repository.py`, `apps/orchestrator/jobs.py` | Implement full additive REST endpoints using existing SQLAlchemy repos and bounded `ThreadPoolExecutor(max_workers=2)`. |
| 9 | Missing | `POST /api/v1/assessment` does not persist assessments to SQLite or link questions back to persisted generation candidates. | **High** | `apps/api/models.py`, `apps/api/repository.py`, `apps/api/routes.py` | Add `assessments` and `assessment_questions` tables plus `GET/PATCH /api/v1/assessments[/{id}]`. |
| 10 | Partial | PS2 `POST /api/v1/verify` uses `{question, answer, evidence}` rather than also accepting the official `{response_text, source_context}` shape; per-claim output lacks explicit `verification_method`, `supporting_evidence`, `contradicting_evidence`, `source_title`, and `timestamp`; top-level response omits `reliability_score`, `hallucination_probability` (annotated heuristic), `verdict`, and `flagged_spans`. | **Medium** | `apps/api/routes.py`, `apps/verification/service.py`, `apps/verification/reliability_scorer.py` | Support both input schemas and emit additive official-contract + explainability fields while keeping heuristic disclaimer explicit. |
| 11 | Partial | `DefaultAnswerValidator` lacks SymPy mathematical equivalence validation, unit conversions (`km/h ↔ m/s`, `km ↔ m`, `g ↔ kg`, `min/h ↔ s`), and MCQ distractor uniqueness checks. | **Medium** | `apps/evaluator/answer_validator.py`, `apps/generator/question_type_generator.py` | Add deterministic SymPy/unit/MCQ validators (no host execution of untrusted code). |
| 12 | Frontend Gap | `Dashboard`, `Library`, `Assessment Builder`, and `Export Center` rely on `localStorage` (`sessionStore.ts`) rather than database-backed backend APIs; no charts on Dashboard; no live background job polling or candidate verify/approve workflow on Generate; no side-by-side Verification view or `verification_method` badges. | **High** | `FRONTEND/src/screens/*`, `FRONTEND/src/api/*` | Connect all screens to persistent backend endpoints with lazy-loaded routes, SVG charts, and real progress polling. |
| 13 | Security | Unrestricted `allow_origins=["*"]` with `allow_credentials=True` in `apps/api/main.py`; no global safe exception handler (routes leak raw `str(exc)`), no security headers, no body-size limit, no lightweight rate limiting, no auth/RBAC/ownership support. | **High** | `apps/api/main.py`, `apps/api/routes.py`, `apps/api/security.py`, `packages/common/config.py` | Explicit `CORS_ORIGINS` allowlist, safe error handler, security headers, size limits, rate limiter, structured logging, and optional env-gated JWT/HMAC + `bcrypt` auth (`AUTH_ENABLED=false` default for backward compatibility). |
| 14 | Database / Performance | Missing indexes on `generation_runs(created_at, domain, status)`, `question_variations(run_id, domain, approval_status, verification_status)`, `review_items(status, created_at)`. `Dockerfile` copies `data ./data` directly. | **Medium** | `apps/api/database.py`, `apps/api/models.py`, `Dockerfile`, `docker-compose.yml` | Add additive indexes via `_run_migrations()`, harden Dockerfile/compose, document `.env.example`, profile p50/p95/p99 latencies. |
| 15 | Documentation | Docs lag behind redesigned frontend, new persistent run/job/assessment/verification/auth endpoints, and latest QA/benchmark measurements. | **Medium** | `MEMORY.md`, `README.md`, `docs/*` | Synchronize after implementation and validation pass. |

---

## 4. Phased Implementation Plan

1. **Phase 2:** Additive SQLite schema migrations & indexes + ORM tables (`generation_jobs`, `assessments`, `assessment_questions`, `users`) + fixed `candidate_id` linkage + persisted rejected candidates + bounded job manager + full persistent REST endpoints (`/runs`, `/runs/{id}/verify`, `/generation-jobs`, `/questions`, `/assessments`, `/dashboard/stats`, LMS & `approved_only` exports).
2. **Phase 3:** Fix Mathematics `51/60` (`60/60`), indefinite-article grammar helper, SymPy + unit-conversion + MCQ-uniqueness validators, PS2 official contract aliases + per-claim provenance/`verification_method`.
3. **Phase 4:** Security hardening (`CORS_ORIGINS`, headers, request size limit, rate limit, safe global exception handler, structured logging, optional `AUTH_ENABLED` bcrypt+HS256 RBAC/ownership), Dockerfile, `docker-compose.yml`, `.env.example`.
4. **Phase 5:** Frontend upgrade to persistent backend APIs, `React.lazy` code-splitting, SVG Dashboard charts, Generate job progress + candidate review/verify/regenerate, side-by-side Verification view, persistent Library, Assessment save/reopen, LMS Export Center, optional Auth UI when backend enables auth.
5. **Phase 6:** Full backend pytest suite (isolated DB), frontend `tsc` + production build, full Playwright E2E workflow + negative/responsive tests, latency/throughput benchmarking (mock vs real Ollama separated).
6. **Phase 7:** Update `MEMORY.md`, `README.md`, existing `docs/*`, and add focused missing docs (`API_DOCUMENTATION.md`, `DATABASE_DESIGN.md`, `SECURITY.md`, `PERFORMANCE.md`, `DEPLOYMENT.md`, `KNOWN_ISSUES.md`, `CHANGELOG.md`).

---

## 5. Phase 2 Stabilization Status (2026-12-19)

| Workstream | Status | Notes |
|---|---|---|
| Live Ollama 5-domain benchmark (`qwen3:4b` + `nomic-embed-text:latest`) | **PASS** | 0 errors, 0 timeouts, 10/10 generated & validated across 5 domains on CPU-only i3-1315U. Surfaced PS2 formula-constant contradiction edge case in Chemistry/CS. |
| Sandboxed coding execution (`apps/evaluator/code_sandbox.py`) | **PARTIAL** | Implemented with strict AST policy, hardened Docker runner flags, DB persistence (`coding_execution_results`), REST routes, and `15/15` unit/API tests. Live container execution unverified (Docker absent). |
| Frontend unit testing (Vitest + RTL) | **PASS** | `10/10` passing across all 8 screens + `AuthGate` via `npm run test`. |
| Docker config & deployment validation | **BLOCKED (runtime)** | Added `FRONTEND/Dockerfile`, `FRONTEND/nginx.conf`, `.dockerignore`, and `frontend` service in `docker-compose.yml`. Runtime `docker compose up --build` blocked because Docker CLI/Desktop is not installed. |
| Security & contract audit (`tests/test_security_audit.py`) | **PASS** | Verified JWT tampering/expiry (`401`), admin self-assignment block (`403`), SQLi/XSS response hygiene, rate limiting (`429`), body size (`413`), PS8 3-key + `X-AMYPO-*` headers, PS2 heuristic disclaimer. |
| Math & CS duplicate-rate optimization | **EXCLUDED** | Explicitly excluded per Phase 2 instructions; `duplicate_threshold=0.85` unchanged. |

---

## 6. Phase 3 AI Quality, Performance & Final Engineering Status (2026-12-19)

| Workstream | Status | Evidence |
|---|---|---|
| PS2 role-aware numeric contradiction detection | **PASS** | Fixed Chemistry `90%` vs `100%` multiplier (`misleading → partially_reliable`, `0.4875 → 0.6875`) and CS `10,240` vs `log2` (`misleading → partially_reliable`, `0.125 → 0.20`). Preserved genuine formula, SI unit, ratio, decimal, and integer contradictions with full provenance. |
| Vite 8.4 native-config cleanup | **PASS** | Replaced `__dirname` with `import.meta.dirname` and added `with { type: 'json' }` in `FRONTEND/vite.config.ts`; build emits **0 warnings**. |
| AI generation performance & caching | **PASS** | Added thread-safe LRU embedding cache (`17/45` live hits = `37.8%`), bounded TTL RAG context cache, and `num_ctx=2048` default. Before/after live Ollama benchmark documented in `PERFORMANCE.md`. |
| Background job restart recovery | **PASS** | `recover_orphaned_jobs()` runs on FastAPI lifespan startup; DB rollback guard added to `_update_job()`. |
| Coding sandbox Phase 3 hardening | **PARTIAL** | Added `--ipc none`, `MAX_TEST_CASES=50`, symlink check, and sentinel-delimited JSON output parsing. Live container execution remains blocked (Docker absent). |
| Frontend accessibility polish & tests | **PASS** | `Shell` Escape closes mobile drawer, `Modal` restores focus on close, `Toast` uses `role="alert"` on errors; Vitest `11/11` passing; Playwright E2E v2 `16/16` passing. |
| Docker runtime validation | **BLOCKED** | Docker CLI/Desktop unavailable on this host. |
| Math & CS duplicate-rate optimization | **EXCLUDED** | Strictly excluded per instructions; `duplicate_threshold=0.85` untouched. |



## Phase 4 Audit Update (2026-12-19)

- Closed remaining auth/ownership isolation gaps on verification history/detail/reviews, `/reviews`, `/repairs`, and added admin-gated `/admin/backups`.
- Added WAL-safe backup & restore (`apps/api/backup.py`, `scripts/backup_db.py`), structured secret-scrubbing logging (`apps/api/observability.py`), `/health/live`, and `/health/ready`.
- Verified live `data/amigo.db` intact (`171 / 4101 / 496 / 82`, `integrity_check = ok`).
