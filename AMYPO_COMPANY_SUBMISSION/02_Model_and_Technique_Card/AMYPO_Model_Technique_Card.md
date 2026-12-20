# AMYPO — Model and Technique Card

**Document Version:** 2.0.0 (aligned with repository `pyproject.toml` & `apps/api/main.py`)  
**Internal Package Name:** `amigo` (historical Python package name)  
**Hackathon Tracks:** PS8 (Question Iteration and Variation Generation) & PS2 (AI Hallucination Detection and Reliability Verification)  
**Status:** Verified against repository source code, evaluation artifacts, and local runtime inspection (2026-12-20)

> **Disclosure on Scores & Modes:** All PS2 reliability scores, `hallucination_estimate` values, and NLI outputs reported by AMYPO are **uncalibrated heuristic indicators**, not statistically calibrated probabilities of factual truth. Benchmark results below are strictly separated by evaluation mode (**Deterministic**, **Mock**, **Hybrid Local NLI**, and **Live Ollama**); results from different modes are never combined.

---

## 1. Project Overview

**AMYPO (Learning Intelligence)** is a unified educational AI platform integrating two core problem statements over a shared **RAG + evidence-provenance** backbone and persistent **SQLite (WAL)** storage:

- **PS8 — Question Iteration and Variation Generation:** Parses seed academic questions, extracts learning objectives and Bloom's cognitive levels, produces structured variation blueprints across five domains (*Mathematics*, *Physics*, *Electrical Engineering*, *Chemistry*, *Computer Science*) and five formats (`mcq`, `fill_blank`, `coding`, `descriptive`, `quantitative`), solves answers deterministically, filters duplicates/invalid candidates, performs bounded targeted regeneration, and routes low-confidence items to a human review queue.
- **PS2 — AI Hallucination Detection and Reliability Verification:** Decomposes submitted answers into atomic factual claims, matches each claim against candidate-specific RAG evidence or user-supplied context, validates citations, runs role-/unit-/formula-aware numeric and polarity contradiction checks, optionally integrates local NLI scoring, computes transparent heuristic reliability indicators, and records auditable human review decisions.

The platform ships with a FastAPI `2.0.0` backend (`apps/api/`), a React 19 + TypeScript + Tailwind CSS v4 frontend (`FRONTEND/`, supporting Dark/Light/System themes and responsive layouts), optional JWT/RBAC auth (`AUTH_ENABLED`), an AST-guarded optional Docker coding sandbox, and WAL-safe backup/recovery (`scripts/backup_db.py`).

---

## 2. AI Models & Runtime Configuration

### 2.1 Tested Local Configuration (Zero Paid APIs)

Verified via `ollama list`, `ollama --version`, and `http://127.0.0.1:11434/api/tags` on the current Windows host:

| Component | Model / Runtime | Format / Quantization | Size | Context / Dimension | Role in AMYPO |
| --- | --- | --- | --- | --- | --- |
| **Generation LLM** | `qwen3:4b` (4.0B params, `qwen3` family) | GGUF, `Q4_K_M` | `2.5 GB` (`2,497,293,931 B`) | Model max `262,144`; AMYPO sets `num_ctx=2048` by default | Variation generation & structured JSON authoring via `LocalLLMProvider` (`packages/common/providers/local_provider.py`) |
| **Embedding Model** | `nomic-embed-text:latest` (137M params, `nomic-bert` family) | GGUF, `F16` | `274 MB` (`274,302,450 B`) | `2,048` ctx; **`768`-dim** vectors | Chunk indexing, RAG retrieval, and semantic duplicate similarity via `OllamaEmbeddingProvider` |
| **Inference Runtime** | Ollama (`0.40.25` current host; `0.40.24` prior CPU benchmark host) | Local HTTP API | — | `stream: false`, `think: false`, `keep_alive: "10m"` | Local model serving (`http://127.0.0.1:11434` on host; `http://host.docker.internal:11434` in Docker Compose) |

**Key Provider Safeguards (verified in code):**
- `LocalLLMProvider`: strips residual `<think>...</think>` blocks via `_strip_think_blocks()`, enforces bounded `num_predict` and `num_ctx=2048` (overridable), retries transient failures up to `LLM_MAX_RETRIES=3` (`LLM_TIMEOUT=180.0s`).
- `OllamaEmbeddingProvider`: validates finite numeric vectors and expected dimension (`768`), batches missing items, and uses a thread-safe LRU cache (`_EMBED_CACHE_MAX = 512`).
- **Safety coupling:** `apps/api/dependencies.py` rejects `EMBEDDING_PROVIDER=mock` when `LLM_PROVIDER` is `local` or `ollama`, preventing accidental mock-embedding RAG paired with live LLM generation.

### 2.2 Optional / Non-Default Configurations

| Option | Module / Env | Status & Role |
| --- | --- | --- |
| **Local NLI Model** | `cross-encoder/nli-deberta-v3-small` (`apps/verification/nli_provider.py`) | **Optional.** Lazily imported, defaults to `local_files_only=True`. Tested once in a hybrid CPU benchmark (see Section 7.4). Never required for startup. |
| **Mock LLM & Mock Embeddings** | `LLM_PROVIDER=mock`, `EMBEDDING_PROVIDER=mock` (`mock_provider.py`) | **Testing/CI only.** Deterministic offline execution for regression tests and UI demos; does **not** measure real LLM quality. |
| **PostgreSQL** | `DATABASE_URL` (`apps/api/database.py`) | **Optional.** Supported for multi-node scaling; SQLite WAL is the tested default. |
| **Docker Coding Sandbox** | `apps/evaluator/code_sandbox.py` | **Optional.** Hardened container execution (`--network none`, read-only FS, non-root `65534:65534`). Falls back to AST static checks (`sandbox_unavailable`) when Docker is absent; never executes untrusted code on the host. |

### 2.3 Training & Fine-Tuning Status

- **Pretrained open-weight models only:** **No** model in AMYPO was trained, fine-tuned, or LoRA/PEFT-adapted for this submission.
- **Evidence checked (`2026-12-20`):** `models/` contains only `models/README.md` (`413` B), and no training/fine-tuning scripts exist anywhere in the repository.
- **Note on `data/fine_tuning_dataset.jsonl`:** This file (`8,701` JSONL lines as of `2026-12-20`) is solely an **append-only output log** written by `MasterAgent` (`apps/orchestrator/agent.py:100`). It has **not** been used to fine-tune any model.

---

## 3. PS8 Techniques — Question Iteration & Variation Generation

Implemented across `apps/generator/`, `apps/evaluator/`, and `apps/orchestrator/`:

1. **Seed-Question Parsing & Analysis** (`parser.py`, `seed_analyzer.py`): Extracts numeric parameters, units, domain entities, structural cues, and question type from the submitted seed problem.
2. **Learning Objective Extraction** (`objective.py`): Derives the target competency/objective so generated variations test the same underlying concept rather than drifting off-topic.
3. **Variation Blueprint Generation** (`blueprint.py` — `DefaultBlueprintGenerator`): Constructs structured variation blueprints specifying scenario parameters, mathematical/logical constraints, and target format (`mcq`, `fill_blank`, `coding`, `descriptive`, `quantitative`) prior to surface realization.
4. **Scenario & Context Transformation** (`variation.py`, `question_type_generator.py`): Re-contextualizes wording and numeric parameters across template/scenario families while keeping problem solvability intact.
5. **Bloom's Taxonomy Guidance & Classification** (`apps/evaluator/bloom.py` — `BloomClassifier`, `BloomEvaluator`): Classifies cognitive level across the six Bloom levels (`Remember`, `Understand`, `Apply`, `Analyze`, `Evaluate`, `Create`) using keyword heuristics and checks equivalence to flag cognitive-level shifts.
6. **RAG-Grounded Generation** (`apps/orchestrator/integration.py`, `apps/api/dependencies.py`): Retrieves domain-scoped Markdown chunks from ChromaDB, attaches them to each candidate, and records exact provenance links in SQLite (`generation_integrations`, `generation_evidence`).
7. **Deterministic Answer Solving** (`apps/generator/solver.py` — `DefaultAnswerSolver`): Computes and cross-verifies canonical answers for core quantitative formulas (`_verify_velocity`, `_verify_voltage`, `_verify_yield`, `_verify_complexity`, `_verify_ratio`, tolerances `1e-6` / `1e-4`), raising `SolverVerificationError` on inconsistency.
8. **Answer-Key & Format Validation** (`apps/evaluator/answer_validator.py`, `objective_validator.py`, `specialized.py`, `code_sandbox.py`): Validates answer-key correctness, objective alignment, MCQ option integrity, and coding AST policy.
9. **Difficulty-Equivalence Checking** (`apps/evaluator/difficulty.py` — `DefaultDifficultyAnalyzer`, `DefaultDifficultyEquivalenceValidator`): Compares seed vs. variation difficulty scores against `EQUIVALENCE_TOLERANCE = 0.25`.
10. **Hybrid Duplicate Detection** (`apps/evaluator/duplicate.py` — `DefaultDuplicateDetector`): Preserves numeric values during comparison and combines three signals (exact normalized matches always rejected with `1.0`):
    $$\text{similarity} = 0.45 \cdot \text{semantic} + 0.40 \cdot \text{lexical} + 0.15 \cdot \text{structural}$$
    Candidates are rejected as near-duplicates when combined similarity reaches `DUPLICATE_THRESHOLD = 0.85`.
11. **Post-Gate Candidate Ranking** (`apps/generator/ranking.py` — `rank_candidates`, `RankingWeights`): Scores mandatory-gate-passing candidates using documented weights: `objective=0.25`, `answer=0.25`, `difficulty=0.20`, `bloom=0.15`, `diversity=0.15`.
12. **Diverse Final Selection** (`apps/generator/selection.py` — `select_diverse`, `diversity.py` — `classify_diversity`): Greedy quality-ordered selection classifying candidate pairs as `exact_duplicate` (excluded), `near_duplicate` (`>=0.88`), `same_structure_different_numbers` (`>=0.65` with changed numbers), `same_concept_different_scenario` (`>=0.55`), or `pedagogically_distinct`.
13. **Targeted Regeneration** (`apps/orchestrator/pipeline.py`): Retries rejected slots inside a bounded loop (`MAX_REGENERATION_ATTEMPTS = 12` default; `4` used in the live CPU benchmark) while tracking rejection reasons and duplicate rates.
14. **Low-Confidence Review Queue** (`apps/orchestrator/pipeline.py`, `GET/PATCH /api/v1/reviews`): Flags candidates with quality/shift flags as `ReviewItem` records (assigned `confidence_score=0.75` for flagged pipeline items) for human `approved` / `rejected` / `pending` review.

---

## 4. PS2 Techniques — Hallucination Detection & Reliability Verification

Implemented in `apps/verification/` and exposed via `/api/v1/verify`, `/api/v1/verification/*`, and `/api/v1/runs/{run_id}/verify`:

1. **Atomic Claim Extraction** (`claim_extractor.py` — `extract_atomic_claims`, `extract_claims`): Splits answer text into stable, auditable `AtomicClaim` units for independent scoring and review tracking.
2. **Evidence Retrieval** (`apps/orchestrator/candidate_verification.py`, `packages/common/rag.py`): Uses caller-supplied `evidence` / `source_context` or retrieves candidate-specific stored RAG provenance from SQLite / ChromaDB, explicitly distinguishing successful empty retrieval (`empty`) from retrieval errors (`failed`).
3. **Evidence Matching** (`evidence_matcher.py` — `match_evidence`): Matches each atomic claim against retrieved/supplied passages using normalized lexical overlap and tracks supporting vs. contradicting passages.
4. **Citation Validation** (`citation_validator.py` — `validate_citations`): Validates explicit citation tokens against supplied evidence metadata/sources (marked unavailable when an answer contains no citations).
5. **Numeric, Unit- & Role-Aware Contradiction Detection** (`contradiction_detector.py`): Classifies numeric mentions by role (`measurement`, `formula_constant`, `example`, `ratio`), normalizes English cardinal words (`three` ↔ `3`), handles percentages (`%`) and SI-convertible units (`km/h` ↔ `m/s`), and distinguishes formula constants (e.g., `100%`, `log2`) from scenario measurements to eliminate false `"misleading"` verdicts.
6. **Polarity Contradiction Detection** (`contradiction_detector.py`): Flags opposing negation/assertion signals between claims and matched evidence.
7. **Semantic Consistency Evaluation** (`consistency.py` — `compare_samples`, `evaluate_claim_semantics`, `compare_samples_semantic`): Compares independent answer samples separately from evidence support so self-consistency is not confused with factual grounding.
8. **NLI Integration & Explicit Fallback** (`nli_provider.py`, `service.py`): Supports optional local `TransformersNLIProvider` (`cross-encoder/nli-deberta-v3-small`, `local_files_only=True`). If Transformers/PyTorch/weights are unavailable, returns an explicit `unavailable` result or—when `allow_deterministic_nli_fallback=True`—applies `DeterministicNLIProvider` (clearly labelled `deterministic+nli_fallback` and explicitly noted as *not* a trained NLI model). Deterministic PS2 status remains authoritative.
9. **Heuristic Reliability Scoring** (`reliability_scorer.py` — `score_claim`, `decompose_reliability`, `summarize_claims`):
   - Per-claim heuristic scores: `supported` (`0.85` with evidence, `0.55` without), `insufficient_evidence` (`0.20`), `contradiction` (`0.10`), `contradicted` (`0.05`), `unsupported` (`0.00`).
   - Aggregate decomposition weights (`DEFAULT_WEIGHTS`): `support=0.35`, `contradiction=0.25`, `citation=0.15`, `consistency=0.15`, `uncertainty=0.10`.
   - Verdicts: `misleading` (any `contradicted`), `trustworthy` (all `supported`), `fabricated` (any `unsupported`), else `partially_reliable`.
10. **Hallucination Estimation**: Computed transparently as `hallucination_estimate = round(1.0 - score, 4)` (also exposed under the official PS2 alias `hallucination_probability`). **Uncalibrated heuristic only.**
11. **Explainable Claim-Level Verification**: Every claim emits status, score, reason, `verification_method`, supporting evidence excerpts, and contradicting evidence excerpts.
12. **Human Review Workflow**: Stores reviewer decisions and audit trail in `verification_claims` and `verification_review_history` via `PATCH /api/v1/verification/reviews/{claim_id}` without overwriting the original automated result.

---

## 5. RAG Architecture & Knowledge Sources

- **Knowledge Base (`data/knowledge_base/`):** **45 curated Markdown (`.md`) files** — **9 files per domain** across `chemistry`, `computer_science`, `electrical_engineering`, `mathematics`, and `physics` (0 PDFs currently stored; `pypdf` is imported lazily only if PDFs are loaded).
- **Chunking & Indexing (`packages/common/rag_modules/`):** `DocumentLoader` loads domain Markdown; `MarkdownChunker` splits text with `chunk_size_chars=2000` and `overlap_chars=320`; `KnowledgeBaseIndexer.sync()` performs incremental synchronization once per `(model_name, dimension)` per process so unchanged chunks are not re-embedded.
- **Vector Store (`packages/common/providers/chroma_vector_store.py`):** Persistent ChromaDB (`chromadb 1.5.9`) stored at `data/chroma/` using cosine HNSW space (`metadata={"hnsw:space": "cosine"}`), dimension validation, and scalar metadata filtering for domain scoping.
- **Collection Naming:** Scoped safely per embedding configuration (`amypo_knowledge_<model>_<dim>`), e.g., `768`-dim collections for `nomic-embed-text:latest`.
- **Caching:** Thread-safe LRU embedding cache (`max_size=512`) and TTL RAG retrieval cache reduce repeated embedding latency.
- **Evidence Provenance:** Every retrieved chunk (source path, title, section, excerpt, score) is persisted per candidate in SQLite (`generation_integrations`, `generation_evidence`). PS2 verifies each candidate against its own stored provenance rather than shared global context.
- **Dual Role:** Evidence grounds **PS8 generation** (domain formulas, terminology, worked concepts) and anchors **PS2 verification** (claim matching, contradiction checks, explainable excerpts).

---

## 6. Hardware & Deployment Environments

Two distinct physical machines are referenced in repository records and live checks—kept strictly separate below:

### 6.1 Current Host Machine (Verified Live on 2026-12-20)

| Item | Verified Specification |
| --- | --- |
| **OS** | Microsoft Windows 11 Home Single Language (`10.0.26200`, 64-bit) |
| **CPU** | 13th Gen Intel Core i7-13620H (`10` cores / `16` logical processors) |
| **RAM** | ~23.6 GiB (`25,380,823,040` bytes) |
| **GPU** | NVIDIA GeForce RTX 5050 Laptop GPU (`8151 MiB` ≈ 8 GB VRAM, driver `592.82`) + Intel UHD Graphics |
| **Ollama** | `0.40.25` (`qwen3:4b` `2.5 GB`, `nomic-embed-text:latest` `274 MB`) |
| **GPU Acceleration Status** | **Not yet runtime-verified.** At inspection time `ollama ps` listed no active loaded model and `nvidia-smi` showed `0 MiB` VRAM used. Verify active GPU offload with `ollama ps` during live inference. |
| **Docker** | Docker Desktop `4.103.0` / Engine `29.10.2` / Compose `v5.8.1` (WSL 2 `desktop-linux` context). **Live stack running & healthy** (`api` on `:8000`, `frontend` on `:8080`, `Up 3 hours (healthy)`): `GET /api/v1/health` verified `database: "ok"`, `llm_status: "available"`, `embedding_status: "available"`. |

### 6.2 Prior Live Benchmark Machine (Recorded 2026-12-19 in `docs/PERFORMANCE.md`)

- **CPU-only host:** Intel Core i3-1315U (`6` cores / `8` logical threads), `16,027.8 MB` RAM, Ollama `0.40.24`, no GPU. All live Ollama timing numbers in Section 7.5 were measured on **this CPU-only machine**, *not* on the RTX 5050 laptop.

### 6.3 Persistence & Container Architecture

- **SQLite WAL database:** `./data/amigo.db` (+ `amigo.db-wal`, `amigo.db-shm`), verified read-only (`2026-12-20`) with **`214`** runs, **`4,555`** variations, **`619`** review items, **`191`** verification runs, **`517`** verification claims, **`6`** assessments (**`336`** questions), and **`6,684`** evidence links.
- **ChromaDB vectors:** `./data/chroma/`.
- **Docker Compose bind mounts:** `./data:/app/data` (read-write) and `./data/knowledge_base:/app/data/knowledge_base:ro` (read-only). Frontend served via Nginx on `:8080`, proxying `/api/` → `http://api:8000/api/`; backend exposed on `:8000` with `/api/v1/health/live` healthcheck.

### 6.4 Resource Footprint & Pending Runtime Measurements

- **Verified static artifact sizes:** `qwen3:4b` weights `2.5 GB` (`2,497,293,931` B); `nomic-embed-text:latest` weights `274 MB` (`274,302,450` B); `data/fine_tuning_dataset.jsonl` `8,701` lines; host capacity ~23.6 GiB RAM and `8,151 MiB` GPU VRAM.
- **Active inference profiling — PENDING:** Runtime RAM usage, CPU utilization, active GPU offload (`ollama ps`), and peak VRAM consumption during live `qwen3:4b` generation on the i7-13620H / RTX 5050 host have **not** been collected yet and are explicitly marked **PENDING**.

---

## 7. Evaluation & Results (Separated by Mode)

### 7.1 PS2 Deterministic Labelled Benchmarks (No LLM / No NLI Weights)

| Benchmark | Mode | Size (`N`) | TP | FP | TN | FN | Precision | Recall | F1 | FPR | FNR | Latency |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Phase 4 Smoke (`test_phase4_readiness.py`) | Deterministic | `8` | `5` | `0` | `3` | `0` | `1.0000` | `1.0000` | `1.0000` | `0.0000` | `0.0000` | — |
| Phase 5 Expanded (`test_phase5_evaluation.py`) | Deterministic | `24` | `14` | `0` | `10` | `0` | `1.0000` | `1.0000` | `1.0000` | `0.0000` | `0.0000` | `14.08 ms` total (`0.59 ms`/case) |

*Note:* Small deterministic regression suites validating rule behavior across exact support, formula constants, ratios, numeric/polarity/unit contradictions, conflicting sources, irrelevant/missing evidence, and hedged claims. Not a population-level statistical calibration study.

*Standalone deterministic `POST /api/v1/verify` latency (15 runs, `docs/PERFORMANCE.md`):* p50 **`7.32 ms`**, p95 **`11.81 ms`**, p99 **`12.07 ms`**.

### 7.2 PS8 60-Variation Mock-Mode Benchmark (`docs/PERFORMANCE.md`, 2026-12-19)

**Mode:** **Mock LLM / Mock Embeddings** (`duplicate_threshold=0.85`). Measures pipeline, validation, and template diversity — **not** live Ollama quality.

| Domain | Requested | Accepted | Rejected | Duplicate Rate | Elapsed | Status vs. `<10%` Dup Target |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Physics | 60 | 60 | 0 | **0.00%** | `1.393 s` | Met |
| Electrical Engineering | 60 | 60 | 1 | **1.64%** | `2.639 s` | Met |
| Chemistry | 60 | 60 | 4 | **6.25%** | `2.956 s` | Met |
| Mathematics | 60 | 60 | 42 | **21.57%** | `4.507 s` | **Above 10%** (improved from prior `51/60`, `73.44%`) |
| Computer Science | 60 | 60 | 102 | **38.27%** | `11.220 s` | **Above 10%** |

### 7.3 Mock-Mode Golden & End-to-End Baselines

- **`data/golden_evaluation_report.json`** (**Mock**, `5` seeds × `10` = `50` requested): `total_generated=68`, `total_accepted=46`, `total_rejected=22` (all duplicates; `0` objective failures, `0` answer failures), `objective_preservation_rate=1.0`, `answer_key_validity_rate=1.0`, `duplicate_rate=0.3235` (driven by `golden_cs_01` at `0.7857`; other 4 seeds `0.0`), `avg_difficulty_difference=0.0587`, `valid_variation_rate=0.6765`, `0.26 s` total.
- **`data/system_evaluation_v1.json`** (**Mock** end-to-end, `N=5` examples, 1/domain, all expected `supported`): workflow/acceptance `5/5 (1.0)`, answer-key correctness `1.0`, objective/difficulty compliance `1.0/1.0`, question-characteristic compliance `0.8`, answer-relevance heuristic `0.6081`, Hit Rate/MRR/NDCG@1,3,5 `1.0`, PS2 claims `5/5 supported`, mean reliability heuristic `0.85` (uncalibrated), end-to-end mean latency `21.050 ms`.

### 7.4 Hybrid Local NLI Benchmark (`docs/SYSTEM_EVALUATION_BASELINE.md`, 2026-12-19)

**Mode:** Real local `cross-encoder/nli-deberta-v3-small` (`local_files_only=True`, CPU inference) over the **same 5 mocked candidate/evidence pairs** (Python 3.12.6, PyTorch 2.16.0, Transformers 5.27.1, 8-thread Intel CPU):
- First load: **`5,582.778 ms`** | Warm call latency: mean **`65.100 ms`** (p50 `63.944 ms`, p95 `69.899 ms`).
- Availability / failure: `5/5` available, `0/5` failed | Agreement with deterministic PS2 labels: **`5/5 (1.0)`**.
- Returned entailment scores (uncalibrated): Math `0.9793`, Physics `0.9715`, EE `0.9925`, Chem `0.9832`, CS `0.9644`.
- *(Separate Playwright warm-singleton note in `docs/PERFORMANCE.md`: `7,569 ms` cold first call → `183 ms` warm cached singleton.)*

### 7.5 Live Ollama Benchmarks (NO Mock Fallback — CPU-Only Intel i3-1315U)

**Mode:** **Live Ollama** (`qwen3:4b` + `nomic-embed-text:latest`, `num_ctx=2048`, `max_regeneration_attempts=4`, `count=2`/domain, `10` live variations total, `0` errors, `0` timeouts).

| Domain | Topic | Req / Acc | Dup Rate | Gen Time | Det. PS2 Time | Ev. | Ans. Valid | PS2 Verdict (Heuristic) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Physics | Kinematics | `2/2` | `0.0%` | `48.38 s` | `2.61 ms` | `2` | `2/2` | `partially_reliable` (`0.20`) |
| Electrical Engineering | Ohm's Law | `2/2` | `0.0%` | `42.05 s` | `2.02 ms` | `2` | `2/2` | `partially_reliable` (`0.3625`) |
| Chemistry | Percent Yield | `2/2` | `0.0%` | `42.58 s` | `2.37 ms` | `2` | `2/2` | `partially_reliable` (`0.6875`) |
| Mathematics | Ratios & Unit Rates | `2/2` | `0.0%` | `47.60 s` | `1.39 ms` | `2` | `2/2` | `partially_reliable` (`0.20`) |
| Computer Science | Algorithm Op Count | `2/2` | `50.0%` | `96.40 s` | `5.67 ms` | `2` | `2/2` | `partially_reliable` (`0.20`) |

- **Totals (Phase 3):** `10/10` accepted, `10/10` valid answers, **`0` false `"misleading"` verdicts** (down from `2` in Phase 2), **`277.01 s`** total (Phase 2: `280.57 s`).
- **Component latencies:** LLM cold **`22,295.6 ms`**, LLM warm **`15,949.6 ms`** (Phase 2: `23,222.3 ms` / `14,480.3 ms`); single embed **`879.0 ms`**, batch of 5 **`418.5 ms`** (`83.7 ms`/item); LRU cache hits **`17/45` (`37.8%`)**.
- **Phase 5 live Ollama smoke check (2026-12-19, same CPU-only host):** `nomic-embed-text:latest` `dim=768`, **`386.14 ms`** first call / **`0.03 ms`** cached; `qwen3:4b` cold **`25,980.87 ms`**; unavailable host gracefully returned `is_available() == False`.
- **Note on PS2 verdicts above:** All 5 live runs scored `partially_reliable` (not `trustworthy`) because deterministic lexical overlap alone is conservative on free-form generated explanations — demonstrating that AMYPO avoids over-claiming truth.

### 7.6 Automated QA & Build Summary

- **Phase 5 Backend (`pytest tests/ -q`, isolated DB):** `474 passed, 3 skipped, 0 failed` (`327.09 s`).
- **Frontend (current session, 2026-12-20, post theme + ReviewQueue upgrade):** `npx tsc --noEmit` **`0` errors**, Vitest **`13/13 passed`** (`6.40 s`), Vite production build **`715 ms`**.
- **Prior Phase 5 Playwright E2E v2:** `16/16 passed`, `0` console/page/HTTP errors. *(Predates 2026-12-20 frontend UI upgrade.)*

---

## 8. Known Limitations

1. **PS8 Near-Duplicate Rates (Math & CS):** In 60-variation mock benchmarks, **Mathematics (`21.57%`)** and **Computer Science (`38.27%`)** exceed the `<10%` near-duplicate target due to limited template diversity (`duplicate_threshold=0.85` intentionally preserved). In the live 10-variation run, CS also observed `50.0%` duplicate rate (`1` rejected before accepting `2/2`). Earlier QA baseline saw `51/60` acceptance in Math prior to expanding `_MATH_CANONICAL_TEMPLATE_VARIANTS`.
2. **60-Variation Real-Model `< 5 min` Target Not Demonstrated:** On CPU-only Intel i3-1315U (~`21–24 s` per accepted variation), 60 live `qwen3:4b` variations extrapolate to **`~22–25+ minutes`**. GPU-accelerated 60-variation benchmarking on the RTX 5050 host has **not** been executed yet.
3. **Uncalibrated Heuristic Scores:** PS2 reliability scores, `hallucination_estimate` (`hallucination_probability`), and NLI outputs are **heuristic indicators — not statistically calibrated probabilities of truth**.
4. **Small Evaluation Sample Sizes:** Deterministic PS2 benchmarks (`N=8`, `N=24`), golden mock (`5` seeds), system baseline (`N=5`), and hybrid NLI (`N=5`) are regression/smoke suites, not large-scale population evaluations.
5. **Retrieval & Citation Limits:** When answers contain no citation tokens, citation validity is reported as unavailable. Third-party list-only retrievers that swallow exceptions remain ambiguous (`empty_or_unavailable`).
6. **NLI Cold-Start & Residual Thinking:** First local DeBERTa NLI call incurs ~`5.6–7.6 s` CPU cold load. Even with `think: false`, `qwen3:4b` can emit brief residual reasoning on unprimed short prompts (mitigated by `_strip_think_blocks()`).
7. **Deployment / Scaling & Official Evaluation Limits:** Docker Compose is **running and healthy locally** (`api :8000` + `frontend :8080`), while a **fresh-clone** `docker compose up --build` test and the **official hackathon evaluation harness** remain **PENDING**. In-process rate limiting, job cancel events, and SQLite WAL target single-node deployments (PostgreSQL recommended for multi-node scale). If `SECRET_KEY` is unset, an ephemeral random secret is generated per restart.
8. **Consolidated Evaluation Report:** See [AMYPO_Final_Evaluation_Report.md](AMYPO_Final_Evaluation_Report.md) for the complete mode-separated PS2 & PS8 evaluation summary and pending measurements list.

---

## 9. Reproducibility

Commands copied from `README.md`, `docs/SYSTEM_EVALUATION_BASELINE.md`, and `docs/DOCKER_SETUP.md` (Windows PowerShell 5.1):

### 9.1 Environment & Local Models

```powershell
# Pull exact local Ollama models (no paid APIs)
ollama pull qwen3:4b
ollama pull nomic-embed-text:latest

# Live Ollama environment variables (matches .env)
$env:LLM_PROVIDER = "ollama"        # "local" is also accepted by dependencies.py
$env:EMBEDDING_PROVIDER = "ollama"
$env:LOCAL_MODEL = "qwen3:4b"
$env:LOCAL_BASE_URL = "http://127.0.0.1:11434"
$env:EMBEDDING_MODEL = "nomic-embed-text:latest"
$env:EMBEDDING_DIMENSION = "768"
```

*(Mock mode for offline CI/demos: `$env:LLM_PROVIDER = "mock"`, `$env:EMBEDDING_PROVIDER = "mock"`.)*

### 9.2 Local Startup

```powershell
# Backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --reload

# Frontend (separate terminal)
Set-Location FRONTEND
npm run dev
```

### 9.3 Evaluation & Test Commands (Isolated DB)

```powershell
# Full backend pytest suite (protects live data/amigo.db)
$env:DATABASE_URL = "sqlite:///$env:TEMP/amypo_pytest.db"
.\.venv\Scripts\python.exe -m pytest tests/ -q

# Fixed PS8-RAG-PS2 mock system evaluation
$env:DB_PATH = Join-Path $env:TEMP ("amypo-system-eval-" + [guid]::NewGuid().ToString("N") + ".db")
.\.venv\Scripts\python.exe -m pytest tests/test_system_evaluation.py::test_fixed_dataset_runs_through_mocked_generation_rag_ps2_and_persistence -q -s

# Opt-in cached local NLI workflow evaluation
$env:AMYPO_SYSTEM_EVAL_LOCAL_NLI = "1"
$env:AMYPO_NLI_MODEL = "cross-encoder/nli-deberta-v3-small"
$env:AMYPO_NLI_LOCAL_FILES_ONLY = "1"
.\.venv\Scripts\python.exe -m pytest tests/test_system_evaluation.py::test_cached_local_nli_full_workflow -q -s

# Frontend tests, typecheck & build
Set-Location FRONTEND
npx tsc --noEmit
npm test
npm run build
```

### 9.4 Docker Compose Deployment (Windows + Host Ollama)

```powershell
Set-Location C:\amypo\amypo-ps8-ps-2-main
# Recommended WAL-safe backup first
.\.venv\Scripts\python.exe scripts\backup_db.py
# Stop local uvicorn/vite on ports 8000/5173 before starting
docker compose config
docker compose up --build -d
docker compose ps
Invoke-RestMethod http://localhost:8000/api/v1/health | ConvertTo-Json -Depth 4
# Safe stop (never run down -v / volume prune / system prune)
docker compose stop
```

---

## Primary Source Evidence Used

- Code: `pyproject.toml`, `apps/api/main.py`, `apps/api/database.py`, `apps/api/dependencies.py`, `apps/generator/{blueprint,solver,ranking,selection,diversity}.py`, `apps/evaluator/{bloom,difficulty,duplicate}.py`, `apps/orchestrator/pipeline.py`, `apps/verification/{claim_extractor,evidence_matcher,citation_validator,contradiction_detector,consistency,nli_provider,reliability_scorer,service}.py`, `packages/common/providers/{local_provider,ollama_embedding_provider,chroma_vector_store}.py`, `packages/common/rag_modules/chunker.py`.
- Reports & Data: `README.md`, `docs/AI_EVALUATION.md`, `docs/PERFORMANCE.md`, `docs/PHASE_5_FINAL_REPORT.md`, `docs/SYSTEM_EVALUATION_BASELINE.md`, `docs/KNOWN_ISSUES.md`, `docs/VERIFICATION.md`, `docs/DOCKER_SETUP.md`, `data/evaluation_report.json`, `data/golden_evaluation_report.json`, `data/knowledge_base/`.
- Live read-only checks (2026-12-20): `Get-CimInstance`, `nvidia-smi`, `ollama --version`, `ollama list`, `ollama ps`, read-only SQLite table count check, `docker compose config`.
