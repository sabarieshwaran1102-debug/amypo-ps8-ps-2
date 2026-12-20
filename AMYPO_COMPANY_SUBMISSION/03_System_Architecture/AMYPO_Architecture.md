# AMYPO System Architecture (PS8 + RAG + PS2, v2.0.0)

**Companion Diagrams:**
- [AMYPO_Architecture.png](AMYPO_Architecture.png) — High-resolution landscape presentation diagram (`2400×1350` px)
- [AMYPO_Architecture.pdf](AMYPO_Architecture.pdf) — Print-ready landscape PDF architecture sheet

This document describes the **verified, implemented architecture** of AMYPO (`amigo` `2.0.0`). Every component, table name, and connector maps directly to source code in `FRONTEND/`, `apps/`, and `packages/`. No imaginary components or unverified GPU claims are included.

---

## 1. Frontend Layer (`FRONTEND/src/`)

Built with **React 19**, **TypeScript 5.7**, **Vite 8.4**, and **Tailwind CSS v4** (Dark / Light / System themes with responsive layouts; served in Docker by **Nginx `1.27-alpine`** on port `8080`, proxying `/api/` → `http://api:8000/api/`):

| Component / Screen | Source File | Role |
| --- | --- | --- |
| **Dashboard** | `src/screens/Dashboard.tsx` | Live SQLite KPIs, SVG trends/breakdowns, provider status, quick actions |
| **Question Generation** | `src/screens/Generate.tsx` | Seed submission, domain/difficulty/format config, sync or job generation, candidate actions & Verify handoff |
| **Question Bank / Assessments** | `src/screens/Library.tsx`, `src/screens/Assessments.tsx` | Persistent run & question library with lineage modal; multi-step assessment builder |
| **Review Queue** | `src/screens/ReviewQueue.tsx` | Responsive mobile cards / tablet table / sticky desktop inspector; `approve` / `reject` / `pending` |
| **AI Verification** | `src/screens/Verification.tsx` | Claim vs. evidence viewer, consistency comparison, NLI progress/cancel |
| **Verification Reports & History** | `src/screens/Verification.tsx` | Persisted verification report history and human claim-review decisions |
| **Export Center & Settings** | `src/screens/ExportCenter.tsx`, `src/screens/Settings.tsx` | JSON/CSV/LMS exports; runtime diagnostics & Appearance selector |

*(Optional `AuthGate` renders in `src/App.tsx` when `AUTH_ENABLED=true`.)*

---

## 2. API & Orchestration Layer (`apps/api/`, `apps/orchestrator/`)

**FastAPI `2.0.0` + Uvicorn (`:8000`, prefix `/api/v1`)** with `45` unique documented endpoints (`docs/AMYPO_OpenAPI.yaml`):

- **REST API & Routing** (`apps/api/routes.py`, `apps/api/main.py`): Exposes PS8, PS2, Question Bank, Review, Export, Auth, and Admin routes (note: 3 coding-sandbox decorators are duplicated in `routes.py`).
- **Request Validation** (`packages/schemas/`, `apps/api/models.py`): Pydantic v2 models enforce field types, limits, and `2 MB` body-size middleware (`413`).
- **Auth & Authorization** (`apps/api/security.py`): Env-gated HS256 JWT + `bcrypt` hashing (`AUTH_ENABLED=true|false`), RBAC (`admin`, `instructor`, `reviewer`), and `ensure_owner_or_admin()` resource scoping.
- **Health & Readiness**: `GET /api/v1/health`, `/health/live` (Docker healthcheck), `/health/ready` (`503` if DB down), `/verification/health`, `/sandbox/health`.
- **Backend Orchestration**: `MasterAgent` (`apps/orchestrator/agent.py`), `GenerationPipeline` (`pipeline.py`), bounded `ThreadPoolExecutor(max_workers=2)` background jobs (`jobs.py`), and `CandidateVerificationService` (`candidate_verification.py`).

---

## 3. PS8 Question Generation Pipeline (`apps/generator/`, `apps/evaluator/`, `apps/orchestrator/`)

Executed in sequence on `POST /api/v1/generate` (sync) or `POST /api/v1/generation-jobs` (async `202`):

1. **Seed Submission**: User supplies `seed_question`, `domain`, `count` (`1..60`), optional `target_difficulty`, `question_type`, and metadata.
2. **Seed Parsing & Analysis** (`parser.py`, `seed_analyzer.py`): Extracts numeric parameters, units, entities, and structure.
3. **Learning Objective Extraction** (`objective.py`): Captures the core competency to preserve across variations.
4. **Variation Planning & Blueprints** (`planner.py`, `blueprint.py`): Generates structured `VariationBlueprint` objects before LLM surface realization.
5. **Domain-Specific RAG Retrieval** (`packages/common/rag.py`, `apps/api/dependencies.py`): Retrieves relevant Markdown chunks **once per run** from ChromaDB (cosine HNSW) and reuses them across generation attempts.
6. **Local LLM Question Generation** (`LocalLLMProvider` → Ollama `qwen3:4b`): Generates variations (`num_ctx=2048`, `think: false`, `_strip_think_blocks()`).
7. **Answer Key & Deterministic Solving** (`solver.py`, `answer.py`): Cross-verifies quantitative formulas (`tol=1e-6`/`1e-4`) and formats question types (`mcq`, `fill_blank`, `coding`, `descriptive`, `quantitative`).
8. **Learning Objective Validation** (`objective_validator.py`): Confirms alignment with the extracted objective.
9. **Bloom's Taxonomy & Difficulty Validation** (`bloom.py`, `difficulty.py`): Classifies Bloom level (`Remember → Create`) and checks `|seed - var| ≤ 0.25`.
10. **Hybrid Duplicate & Near-Duplicate Detection** (`duplicate.py`): Exact normalized rejection (`1.0`) + hybrid score `0.45·semantic + 0.40·lexical(numbers kept) + 0.15·structural` (reject if `≥ 0.85`).
11. **Candidate Ranking & Diverse Selection** (`ranking.py`, `selection.py`, `diversity.py`): Post-gate weighted ranking (`objective 0.25`, `answer 0.25`, `difficulty 0.20`, `bloom 0.15`, `diversity 0.15`) + greedy diverse selection.
12. **Targeted Regeneration** (`pipeline.py`): Retries rejected slots inside a bounded loop (`MAX_REGENERATION_ATTEMPTS = 12` default).
13. **Persist Accepted Questions**: Saved to SQLite `generation_runs`, `question_variations`, `generation_integrations`, and `generation_evidence` (plus `coding_execution_results` / `candidate_repairs` when used).
14. **Route Low-Confidence Items**: Flagged candidates are persisted as `review_items` (`confidence_score=0.75`) for the human Review Queue.

---

## 4. PS2 Hallucination Verification Pipeline (`apps/verification/`)

Runs either **integrated** via `CandidateVerificationService` (`auto_verify=true` or `POST /api/v1/runs/{run_id}/verify`) or **standalone** via `POST /api/v1/verify` / `/evaluate` / `/verification/consistency`:

1. **AI-Generated Answer Input**: Accepts candidate `answer_key` (integrated) or caller-supplied `answer` / `response_text` (standalone).
2. **Atomic Claim Extraction** (`claim_extractor.py`): Segments text into stable `AtomicClaim` items.
3. **Evidence Retrieval**: Uses **exact stored** `generation_evidence` (integrated mode — never silently replaced) or caller-supplied `evidence` / `source_context` / retriever (standalone).
4. **Evidence Matching** (`evidence_matcher.py`): Lexical overlap matching returning supporting and contradicting excerpts.
5. **Citation Validation** (`citation_validator.py`): Checks explicit citation tokens against evidence metadata (unavailable when uncited).
6. **Numeric & Unit-Aware Contradiction Detection** (`contradiction_detector.py`): Role-aware checks (`measurement`, `formula_constant`, `example`, `ratio`), cardinal-word normalization (`three ↔ 3`), `%`, and SI units (`km/h ↔ m/s`).
7. **Polarity Contradiction Detection** (`contradiction_detector.py`): Flags opposing negation/assertion signals.
8. **Semantic Consistency & Optional NLI** (`consistency.py`, `nli_provider.py`): Compares independent samples separately from factual grounding; optionally invokes lazy cached `cross-encoder/nli-deberta-v3-small` (`local_files_only=True`) or explicit `deterministic+nli_fallback`.
9. **Heuristic Reliability Scoring** (`reliability_scorer.py`): Per-claim scores + weighted decomposition (`support 0.35`, `contradiction 0.25`, `citation 0.15`, `consistency 0.15`, `uncertainty 0.10`).
10. **Hallucination Estimation**: `hallucination_estimate = round(1.0 - score, 4)` (alias: `hallucination_probability`). **Uncalibrated heuristic — NOT a statistically calibrated probability of truth.**
11. **Explainable Claim-Level Results**: Per-claim status, score, reason, `verification_method`, and supporting/contradicting excerpts.
12. **Human Review & History**: Persisted in `verification_runs`, `verification_claims`, `candidate_verification_history`, and `verification_review_history` without overwriting automated scores.

---

## 5. AI Model Layer (`packages/common/providers/`)

| Model | Runtime | Quant / Size | Responsibility |
| --- | --- | --- | --- |
| **`qwen3:4b`** | Local Ollama (`:11434` / `host.docker.internal:11434`) | GGUF `Q4_K_M` · `2.5 GB` · `num_ctx=2048` | **Generation only** — variation authoring & structured JSON (`LocalLLMProvider`, `think: false`, `_strip_think_blocks()`) |
| **`nomic-embed-text:latest`** | Local Ollama (`:11434` / `host.docker.internal:11434`) | GGUF `F16` · `274 MB` · `768`-dim | **Embeddings only** — KB chunk indexing, RAG vector search, semantic duplicate detection (`OllamaEmbeddingProvider`, LRU cache `max=512`) |
| **`cross-encoder/nli-deberta-v3-small`** *(Optional)* | Local PyTorch/Transformers (CPU, lazy, `local_files_only=True`) | Cached local weights | **Optional NLI** — secondary entailment/contradiction scoring inside PS2; falls back explicitly if absent |

> **GPU Disclosure:** Current Windows 11 host has an NVIDIA RTX 5050 Laptop GPU (`8151 MiB`), but active Ollama GPU offload is **not runtime-verified** (`ollama ps` empty and `0 MiB` VRAM used at inspection). Prior live Ollama timings were collected on a CPU-only Intel Core i3-1315U host.

> **Deployment Status (`2026-12-20`):** Docker Compose (`api` on `:8000`, `frontend` on `:8080`) is **running and healthy locally** (`GET /api/v1/health` reports `database: "ok"`, `llm_status: "available"`, `embedding_status: "available"` via `host.docker.internal:11434`). Fresh-clone deployment testing and active GPU inference profiling remain pending.

---

## 6. Data & Persistence Layer (`./data/` bind-mounted to `/app/data`)

- **Knowledge Base Documents** (`data/knowledge_base/`): `45` Markdown files (`9` per domain × `5` domains), mounted read-only (`:ro`) in Docker Compose.
- **ChromaDB Vector Store** (`data/chroma/`): Cosine HNSW collections scoped by embedding model and dimension (`amypo_knowledge_<model>_<dim>`), built from `2,000`-char / `320`-overlap chunks.
- **SQLite Database** (`data/amigo.db` + `amigo.db-wal`, `amigo.db-shm`, WAL mode, `foreign_keys=ON`, `busy_timeout=5000`):
  - **Auth:** `users`
  - **PS8 Core:** `generation_runs`, `question_variations`, `generation_jobs`, `review_items`, `candidate_repairs`, `coding_execution_results`
  - **Assessments:** `assessments`, `assessment_questions`
  - **Shared Provenance:** `generation_integrations`, `generation_evidence`
  - **PS2 Core:** `verification_runs`, `verification_claims`, `candidate_verification_history`, `verification_review_history`

---

## 7. Combined PS8 + PS2 Integration (Actual Execution Paths)

- **Normal PS8 Path (solid green arrows):** Seed → PS8 pipeline → RAG context (reused across attempts) → accepted variations saved to `generation_runs` / `question_variations` / `generation_integrations` / `generation_evidence` → flagged items saved to `review_items`.
- **Optional Integrated PS2 Path (dashed cyan arrows):** Triggered only when `auto_verify=true` on `POST /generate` or explicitly via `POST /runs/{run_id}/verify`. `CandidateVerificationService` copies the exact `question`, `answer_key`, and `retrieved_evidence` from `generation_integrations` / `generation_evidence` into `VerificationService` (preventing silent evidence substitution), then records results in `candidate_verification_history`, `verification_runs`, and `verification_claims`.
- **Standalone PS2 Path (dashed amber/white arrow):** Direct calls to `POST /api/v1/verify` (or `/evaluate`, `/verification/consistency`) bypass PS8 completely and verify caller-supplied text against supplied evidence or the retriever.
- **Human-in-the-Loop:** Reviewers resolve flagged PS8 items via `/reviews` (`review_items`) and flagged PS2 claims via `/verification/reviews` (`verification_review_history`) without mutating automated scores.
