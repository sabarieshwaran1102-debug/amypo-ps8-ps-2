# AMYPO — Final Evaluation Report (v2.0.0)

**Date:** 2026-12-20  
**Repository:** `C:\amypo\amypo-ps8-ps-2-main` (internal package `amigo`, version `2.0.0`)  
**Problem Statements:** PS8 (Question Iteration & Variation Generation) and PS2 (AI Hallucination Detection & Reliability Verification)

> **Official Hackathon Evaluation Harness Status: PENDING**  
> The official hackathon-supplied evaluation harness and hidden/official benchmark datasets have **not** yet been identified or executed against AMYPO. All metrics recorded below come strictly from internal repository benchmarks, deterministic regression suites, mock-provider baselines, a hybrid local-NLI test, and a small live Ollama CPU-only benchmark. **No results are fabricated, and results from different evaluation modes are never combined.**

---

## 1. Evaluation Mode Taxonomy

| Mode | LLM / Embeddings | NLI | Purpose & Caveat |
| --- | --- | --- | --- |
| **Deterministic** | N/A (rules & formulas) | Fallback / disabled | Validates contradiction, unit, polarity, formula-constant, and citation rules. Does not evaluate LLM output quality. |
| **Mock Provider** | `mock` / `mock` | Mock | Validates end-to-end orchestration, DB persistence, templates, and CI regression. Does **not** measure real LLM quality. |
| **Hybrid Local NLI** | `mock` / `mock` | Real `cross-encoder/nli-deberta-v3-small` (CPU, cached) | Tests real local NLI integration inside PS2 over 5 mocked pairs. |
| **Live Ollama (No Mock)** | `qwen3:4b` / `nomic-embed-text:latest` | Deterministic | Real local open-weight model execution. Executed on a **CPU-only Intel Core i3-1315U** host (`2026-12-19`), *not* yet benchmarked on the RTX 5050 host. |
| **Official Hackathon Harness** | **PENDING** | **PENDING** | **Not yet supplied/executed.** |

---

## 2. Model & Training Status

- **Pretrained open-weight models only:** No custom training, fine-tuning, LoRA, or PEFT was performed. `models/` contains only `models/README.md`, and zero training scripts exist in the repository.
- **Active runtime models:** `qwen3:4b` (GGUF `Q4_K_M`, `2.5 GB`, Ollama, `num_ctx=2048`, `think: false`) and `nomic-embed-text:latest` (GGUF `F16`, `274 MB`, `768`-dim, LRU cache `512`).
- **Optional NLI:** `cross-encoder/nli-deberta-v3-small` (`local_files_only=True`, lazy import).
- **Dataset log artifact:** `data/fine_tuning_dataset.jsonl` (`8,701` JSONL lines as of `2026-12-20`) is an **append-only generation log** written by `MasterAgent` (`apps/orchestrator/agent.py:100`); it has **not** been used to train or fine-tune any model.

---

## 3. PS2 — Hallucination Detection & Verification Evaluation

### 3.1 Methodology & Configuration
- `VerificationService` extracts atomic claims (`claim_extractor.py`), matches evidence (`evidence_matcher.py`), validates citations (`citation_validator.py`), checks role-/unit-/formula-aware numeric and polarity contradictions (`contradiction_detector.py`), and aggregates transparent heuristic scores (`reliability_scorer.py`).
- **Calibration disclosure:** Every PS2 report emits `"reason": "Aggregate heuristic score; not a calibrated probability."` `hallucination_estimate` (`hallucination_probability`) is `1.0 - score` — **not** a statistically calibrated probability of factual truth.

### 3.2 Deterministic Labelled Benchmarks (No LLM / No NLI Weights)

| Suite / Dataset | Mode | Sample Size (`N`) | TP | FP | TN | FN | Precision | Recall | F1 | FPR | FNR | Latency |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Phase 4 Smoke (`tests/test_phase4_readiness.py`) | Deterministic | `8` | `5` | `0` | `3` | `0` | `1.0000` | `1.0000` | `1.0000` | `0.0000` | `0.0000` | — |
| Phase 5 Expanded (`tests/test_phase5_evaluation.py`) | Deterministic | `24` | `14` | `0` | `10` | `0` | `1.0000` | `1.0000` | `1.0000` | `0.0000` | `0.0000` | `14.08 ms` total (`0.59 ms`/case) |

- **API Read/Verify Latency (`docs/PERFORMANCE.md`, 15 samples after warmups):** Deterministic `POST /api/v1/verify` achieved p50 `7.32 ms`, p95 `11.81 ms`, p99 `12.07 ms`.
- **Categories covered (`N=24`):** Exact/domain support, formula constants, ratios, numeric/polarity/unit contradictions, conflicting sources, irrelevant evidence, missing evidence, and ambiguous/hedged claims.
- **Limitation:** Small deterministic regression suites; **not** a population-level calibration or accuracy study.

### 3.3 Hybrid Local NLI Integration (`docs/SYSTEM_EVALUATION_BASELINE.md`, `2026-12-19`)
- **Dataset:** `data/system_evaluation_v1.json` (`amypo-ps8-rag-ps2-system-v1`, `N=5`, 1 example/domain, all expected `supported`).
- **Execution conditions:** Real cached `cross-encoder/nli-deberta-v3-small` (`local_files_only=True`, PyTorch `2.16.0`, Transformers `5.27.1`, CPU inference, 8 logical threads) over mocked generation/RAG outputs.
- **Results:** First load `5,582.778 ms`; warm mean `65.100 ms` (p50 `63.944 ms`, p95 `69.899 ms`); availability `5/5`, failures `0/5`, agreement with deterministic PS2 labels `5/5 (1.0)`. Uncalibrated entailment scores: Math `0.979336`, Physics `0.971461`, EE `0.992465`, Chemistry `0.983213`, CS `0.964369`.
- *(Separate Playwright warm-singleton timing recorded in `docs/PERFORMANCE.md`: `7,569 ms` cold first call → `183 ms` warm cached singleton.)*

### 3.4 PS2 Verdicts on Live Ollama Outputs (CPU-Only i3-1315U, `2026-12-19`)
- Across `10` live `qwen3:4b` variations (2 per domain, no mock fallback), **false `"misleading"` verdicts dropped from `2` (Phase 2) to `0` (Phase 3)** after role-aware numeric contradiction detection.
- Deterministic PS2 verification time ranged from `1.39 ms` (Math) to `5.67 ms` (CS).
- All 5 live domain runs received conservative heuristic verdict `partially_reliable` (`0.20`–`0.6875`) rather than over-claiming `trustworthy`, illustrating conservative lexical matching on free-form explanations.

### 3.5 Official PS2 Evaluation Harness
- **Status:** **PENDING.** Official hidden/supplied PS2 test sets and scoring scripts have not yet been provided or executed.

---

## 4. PS8 — Question Iteration & Variation Generation Evaluation

### 4.1 Methodology & Configuration
- `MasterAgent` + `GenerationPipeline` run seed analysis, objective extraction, variation blueprinting, RAG context retrieval (reused per run), generation, deterministic answer solving, objective/Bloom/difficulty validation (`EQUIVALENCE_TOLERANCE=0.25`), hybrid duplicate filtering (`0.45·semantic + 0.40·lexical(numbers kept) + 0.15·structural`, `DUPLICATE_THRESHOLD=0.85`), post-gate ranking, diverse selection, and bounded targeted regeneration (`MAX_REGENERATION_ATTEMPTS=12` default; `4` in live CPU benchmark).

### 4.2 Mock-Mode 60-Variation Benchmark (`docs/PERFORMANCE.md`, `2026-12-19`)
- **Mode:** **Mock LLM / Mock Embeddings** (`duplicate_threshold=0.85`, isolated copy of `data/amigo.db`). Measures pipeline, validation, and template diversity — **not** live Ollama quality.

| Domain | Requested | Accepted | Rejected | Duplicate Rate | Elapsed | Status vs. `<10%` Target |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Physics | 60 | 60 | 0 | `0.00%` | `1.393 s` | Met |
| Electrical Engineering | 60 | 60 | 1 | `1.64%` | `2.639 s` | Met |
| Chemistry | 60 | 60 | 4 | `6.25%` | `2.956 s` | Met |
| Mathematics | 60 | 60 | 42 | `21.57%` | `4.507 s` | **Above 10%** *(improved from prior `51/60`, `73.44%`)* |
| Computer Science | 60 | 60 | 102 | `38.27%` | `11.220 s` | **Above 10%** |

### 4.3 Mock-Mode Golden & End-to-End Baselines
- **`data/golden_evaluation_report.json`** (**Mock**, `5` seeds × `10` = `50` requested): `total_generated=68`, `total_accepted=46`, `total_rejected=22` (all duplicates), `objective_preservation_rate=1.0`, `answer_key_validity_rate=1.0`, `duplicate_rate=0.3235` (CS seed `0.7857`; other 4 seeds `0.0`), `average_difficulty_difference=0.0587`, `valid_variation_rate=0.6765`, elapsed `0.26 s`.
- **`data/system_evaluation_v1.json`** (**Mock**, `N=5`, 1/domain): generation/acceptance `5/5`, answer-key correctness `1.0`, objective/difficulty compliance `1.0/1.0`, question-characteristic compliance `0.8`, answer-relevance heuristic `0.6081`, Hit Rate/MRR/NDCG@1,3,5 `1.0`, citation validity unavailable (no citations in answer keys), mean end-to-end latency `21.050 ms`.

### 4.4 Live Ollama Benchmark — NO Mock Fallback (`docs/PERFORMANCE.md`, `2026-12-19`)
- **Execution host:** Intel Core **i3-1315U** (6C/8T, **CPU-only**), `16,027.8 MB` RAM, Ollama `0.40.24`. *(Not the RTX 5050 host.)*
- **Configuration:** `qwen3:4b` (`num_ctx=2048`), `nomic-embed-text:latest` (`768`-dim), `max_regeneration_attempts=4`, `count=2`/domain (`10` live variations total), sequential execution, isolated DB.

| Domain | Topic | Req / Acc | Dup Rate | Gen Time | Det. PS2 Time | Ev. | Ans. Valid |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Physics | Kinematics | `2/2` | `0.0%` | `48.38 s` | `2.61 ms` | `2` | `2/2` |
| Electrical Engineering | Ohm's Law | `2/2` | `0.0%` | `42.05 s` | `2.02 ms` | `2` | `2/2` |
| Chemistry | Percent Yield | `2/2` | `0.0%` | `42.58 s` | `2.37 ms` | `2` | `2/2` |
| Mathematics | Ratios & Unit Rates | `2/2` | `0.0%` | `47.60 s` | `1.39 ms` | `2` | `2/2` |
| Computer Science | Algorithm Op Count | `2/2` | `50.0%` | `96.40 s` | `5.67 ms` | `2` | `2/2` |

- **Totals (Phase 3):** `10/10` accepted, `10/10` valid answers, `0` errors, `0` timeouts, `277.01 s` total (Phase 2: `280.57 s`). LLM cold `22,295.6 ms`, warm `15,949.6 ms`; single embed `879.0 ms`, batch of 5 `418.5 ms` (`83.7 ms`/item); LRU cache hits `17/45` (`37.8%`).
- **Phase 5 live Ollama smoke (`2026-12-19`, same CPU-only host):** `nomic-embed-text:latest` `386.14 ms` first call / `0.03 ms` cached; `qwen3:4b` cold `25,980.87 ms`; unavailable host gracefully returned `is_available() == False`.
- **CPU extrapolation:** At `~21–24 s` per accepted variation on CPU-only i3-1315U, 60 live variations extrapolate to **`~22–25+ min`**, exceeding the `<5 min` target.

### 4.5 Official PS8 Evaluation Harness
- **Status:** **PENDING.** Official hackathon PS8 evaluation datasets and harness have not yet been supplied or executed.

---

## 5. Automated QA, Frontend & Deployment Verification Summary

| Check | Date | Result | Scope / Notes |
| --- | --- | --- | --- |
| Backend `pytest tests/ -q` (isolated DB) | `2026-12-19` | **`474 passed, 3 skipped, 0 failed`** (`327.09 s`) | Phase 5 report (`docs/PHASE_5_FINAL_REPORT.md`) |
| Frontend `npx tsc --noEmit` | `2026-12-20` | **`0` errors** | Strict TypeScript 5.7 (post theme + ReviewQueue upgrade) |
| Frontend `npm test` (Vitest) | `2026-12-20` | **`13/13 passed`** (`6.40 s`) | Covers 8 screens, `AuthGate`, theme modes, responsive `ReviewQueue` |
| Frontend `npm run build` (Vite 8.4.0) | `2026-12-20` | **Passed** (`715 ms`) | Production bundle built cleanly |
| Playwright E2E v2 (`5174 → 8010`) | `2026-12-19` | **`16/16 passed`** | Predates 2026-12-20 theme + ReviewQueue UI upgrade |
| Docker Compose live stack | `2026-12-20` | **Healthy** | `api` (`:8000`) and `frontend` (`:8080`) `Up 3 hours (healthy)`; `/api/v1/health` returns `database: ok`, `llm_status: available`, `embedding_status: available` |
| Live DB persistence check (read-only) | `2026-12-20` | **Verified** | `generation_runs=214`, `question_variations=4555`, `review_items=619`, `verification_runs=191`, `verification_claims=517`, `assessments=6` (`336` questions), `generation_evidence=6684` |
| Fresh-clone `docker compose up --build` test | — | **PENDING** | Not yet performed from a clean clone |

---

## 6. Alignment With Typical Hackathon Judging Criteria

| Criterion | Current Status | Evidence / Gap |
| --- | --- | --- |
| **PS8 Functional Completeness** | **Strong** | Full 14-step pipeline, 5 domains, 5 formats, deterministic solver, Review Queue, persistent Library/Assessments/Exports |
| **PS8 Diversity & Bulk SLA** | **Partial** | Mock duplicate rates >10% in Math (`21.57%`) & CS (`38.27%`); live 60-var `<5 min` target **PENDING** GPU benchmark |
| **PS2 Grounding & Explainability** | **Strong** | Atomic claims, exact stored RAG provenance, role-/unit-aware contradictions, `0` false `misleading` in Phase 3 live run, human review audit trail |
| **PS2 Calibration Rigor** | **Partial (Disclosed)** | Scores are explicitly documented uncalibrated heuristics; population-level calibration study **PENDING** |
| **Local / Open-Weight Stack** | **Strong** | Zero paid APIs; `qwen3:4b` + `nomic-embed-text:latest` via host Ollama, verified reachable from Docker |
| **Deployment & Documentation** | **Strong** | Live healthy Docker Compose stack, OpenAPI 3.1 YAML (`45/45` ops), Postman v2.1 collection, Model Card & Architecture PDF/PNG |
| **Official Evaluation Harness** | **PENDING** | Not yet identified/executed |

---

## 7. Pending Measurements & Known Failures / Limitations

1. **Official PS8 & PS2 hackathon evaluation harness results:** **PENDING** (not yet supplied/run).
2. **RTX 5050 Laptop GPU live inference & resource profiling:** **PENDING** — active GPU offload (`ollama ps`), peak VRAM, RAM, CPU utilization, and 60-variation live throughput on the i7-13620H / RTX 5050 host have **not** been measured yet.
3. **Math & CS near-duplicate rates:** Mock 60-variation duplicate rates remain `21.57%` (Math) and `38.27%` (CS); live 2-var CS run saw `50.0%` duplicate rate (`duplicate_threshold=0.85` intentionally preserved).
4. **Uncalibrated heuristic scores:** PS2 `reliability_score` and `hallucination_probability` / `hallucination_estimate` are uncalibrated rule indicators, not factual probabilities.
5. **Fresh-clone deployment verification:** **PENDING** (live local Docker stack is verified healthy; a clean-clone test has not been performed).
6. **Single-node scaling & auth defaults:** SQLite WAL and in-process rate limits/job cancel events target single-node deployments; enable `AUTH_ENABLED=true` with a persistent `SECRET_KEY` for multi-user production.
7. **Post-UI-upgrade Playwright E2E:** Re-running Playwright E2E after the 2026-12-20 theme + ReviewQueue responsive update is **PENDING**.

---

## 8. Source Evidence

- [docs/AI_EVALUATION.md](AI_EVALUATION.md)
- [docs/PERFORMANCE.md](PERFORMANCE.md)
- [docs/PHASE_5_FINAL_REPORT.md](PHASE_5_FINAL_REPORT.md)
- [docs/SYSTEM_EVALUATION_BASELINE.md](SYSTEM_EVALUATION_BASELINE.md)
- [docs/KNOWN_ISSUES.md](KNOWN_ISSUES.md)
- [data/golden_evaluation_report.json](../data/golden_evaluation_report.json)
- [data/evaluation_report.json](../data/evaluation_report.json)
- Live read-only checks executed `2026-12-20`: `docker compose ps`, `GET /api/v1/health`, `GET /api/v1/health/live`, `ollama ps`, `nvidia-smi`, read-only SQLite table counts.
