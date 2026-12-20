# AMYPO Performance Benchmarks (v2.0.0)

**Date:** 2026-12-19  
**Mode:** **Mock LLM / Mock Embeddings** on an isolated copy of `data/amigo.db` (`171` runs, `4,101` variations, `496` reviews, `82` verification runs).  
**Important:** Mock-mode numbers measure pipeline, database, serialization, and deterministic verification overhead only — they are **not** real Ollama LLM generation benchmarks.

---

## 1. Backend API Read Latency (`15` samples after `2` warmups)

Target: `< 500 ms`.

| Endpoint | p50 | p95 | p99 | Mean | Target |
|---|---:|---:|---:|---:|---|
| `GET /api/v1/health` | `3.90 ms` | `5.83 ms` | `6.54 ms` | `4.22 ms` | Met |
| `GET /api/v1/dashboard/stats` | `15.38 ms` | `18.12 ms` | `19.16 ms` | `15.58 ms` | Met |
| `GET /api/v1/runs?page=1&page_size=20` | `8.53 ms` | `10.50 ms` | `10.63 ms` | `8.20 ms` | Met |
| `GET /api/v1/questions?page=1&page_size=24` | `21.51 ms` | `34.83 ms` | `57.65 ms` | `24.44 ms` | Met |
| `GET /api/v1/reviews` | `18.80 ms` | `19.94 ms` | `20.25 ms` | `18.74 ms` | Met |

---

## 2. PS2 Verification Latency

Target: `< 10 s`.

| Mode | p50 | p95 | p99 | Source |
|---|---:|---:|---:|---|
| Deterministic `POST /api/v1/verify` (15 runs) | `7.32 ms` | `11.81 ms` | `12.07 ms` | `benchmark_v2.py` |
| Local DeBERTa NLI — cold first call | `7,569 ms` | — | — | Prior Playwright regression run |
| Local DeBERTa NLI — warm cached singleton | `183 ms` | — | — | Prior Playwright regression run (down from `11,293 ms`) |

---

## 3. PS8 60-Variation Generation (Mock Mode)

Targets: `< 5 min / 60`, `< 10%` near-duplicate rate.

| Domain | Requested | Accepted | Rejected | Duplicate Rate | Elapsed | Status |
|---|---:|---:|---:|---:|---:|---|
| Physics | 60 | **60** | 0 | **0.00%** | `1.393 s` | Met |
| Electrical Engineering | 60 | **60** | 1 | **1.64%** | `2.639 s` | Met |
| Chemistry | 60 | **60** | 4 | **6.25%** | `2.956 s` | Met |
| Mathematics | 60 | **60** | 42 | `21.57%` | `4.507 s` | **60/60 fixed** (dup rate still >10%) |
| Computer Science | 60 | **60** | 102 | `38.27%` | `11.220 s` | 60/60 met (dup rate still >10%) |

*Note on Mathematics:* Prior to v2.0.0, Mathematics accepted only `51/60` (`73.44%` duplicate rate, `192` generated, `141` rejected). Expanding `_MATH_CANONICAL_TEMPLATE_VARIANTS` to 7 distinct wording variants per scenario family raised acceptance to **60/60** and cut duplicate rejections by ~70% without lowering the `0.85` threshold.

---

## 4. Frontend Production Bundle (Vite 8.4.0, `React.lazy` Code-Splitting)

| Asset | Raw | Gzip | Notes |
|---|---:|---:|---|
| Entry chunk `index-*.js` | `261.70 kB` | `81.92 kB` | Down from pre-split `341.36 kB` / `94.00 kB` gzip |
| Stylesheet `index-*.css` | `49.04 kB` | `9.83 kB` | Tailwind v4 `@layer` architecture |
| Lazy screen chunks (8 screens) | `8.80–38.03 kB` | `2.71–9.02 kB` | Loaded on demand |
| Production build time | `538 ms` | — | `npx tsc --noEmit` 0 errors; Vitest `11/11` passing; **0 Vite native-config warnings** |

---

## 5. Live Ollama Benchmark (`qwen3:4b` + `nomic-embed-text:latest` — NO Mock Fallback)

**Date:** 2026-12-19  
**Host hardware:** Intel Core i3-1315U (6 cores / 8 logical threads, CPU-only), `16,027.8 MB` RAM.  
**Ollama version:** `0.40.24` (`qwen3:4b` `2.5 GB`, `nomic-embed-text:latest` `274 MB`).  
**Scope:** Isolated DB, sequential execution (`max_regeneration_attempts=4`), `count=2` per domain across all 5 official domains (10 live variations total). **0 errors, 0 timeouts.**

### Phase 2 vs. Phase 3 Comparison (`num_ctx=2048` + LRU Embedding Cache + TTL RAG Cache)

| Metric | Phase 2 (Before) | Phase 3 (After) | Notes |
|---|---:|---:|---|
| LLM cold first call (`qwen3:4b`) | `23,222.3 ms` | `22,295.6 ms` | Model load + generation |
| LLM warm second call (`qwen3:4b`) | `14,480.3 ms` | `15,949.6 ms` | CPU-only unprimed variance |
| Embedding single (`nomic-embed-text`) | `927.2 ms` | `879.0 ms` | Cold single vector |
| Embedding batch of 5 | `428.4 ms` (`85.7 ms/item`) | `418.5 ms` (`83.7 ms/item`) | ~10.5× faster per item vs single |
| Embedding LRU cache hits | — | `17 / 45` (`37.8%`) | `28` unique texts cached |
| Total 5-domain generation wall time | `280.57 s` | `277.01 s` | CPU-bound LLM token generation dominates |
| False `"misleading"` PS2 verdicts | `2` (Chem, CS) | **`0`** | Fixed via role-aware numeric detection |

### Phase 3 Per-Domain Live Results

| Domain | Topic | Req/Acc | Dup Rate | Gen Time | Det. PS2 Time | Ev. Count | Ans. Valid | PS2 Verdict |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Physics | Kinematics | `2/2` | `0.0%` | `48.38 s` | `2.61 ms` | `2` | `2/2` | `partially_reliable` (`0.20`) |
| Electrical Engineering | Ohm's Law | `2/2` | `0.0%` | `42.05 s` | `2.02 ms` | `2` | `2/2` | `partially_reliable` (`0.3625`) |
| Chemistry | Percent Yield | `2/2` | `0.0%` | `42.58 s` | `2.37 ms` | `2` | `2/2` | `partially_reliable` (`0.6875`) |
| Mathematics | Ratios & Unit Rates | `2/2` | `0.0%` | `47.60 s` | `1.39 ms` | `2` | `2/2` | `partially_reliable` (`0.20`) |
| Computer Science | Algorithm Op Count | `2/2` | `50.0%` | `96.40 s` | `5.67 ms` | `2` | `2/2` | `partially_reliable` (`0.20`) |

**CPU-only 60-variation extrapolation:** At `~21–24 s` per accepted variation on CPU-only i3-1315U, 60 live variations would take `~22–25+ min` (above the `<5 min / 60` GPU/server target). GPU inference is recommended for production bulk generation.

## 6. Remaining Performance Follow-Ups

- Benchmark live Ollama on GPU-backed hardware for full 60-variation throughput.
- CS and Mathematics mock-mode duplicate rates remain above `10%` (explicitly excluded from Phase 2 & Phase 3).


## Phase 4 Notes (2026-12-19)

- No changes were made to the bounded background job executor, LRU embedding cache, TTL RAG cache, or live Ollama model configuration.
- Previous Phase 2/3 benchmarks remain current; live 60-variation `< 5 min` SLA remains **BLOCKED** on CPU-only Intel i3-1315U hardware.
- Deterministic PS2 labelled smoke benchmark (N=8): `precision=1.0`, `recall=1.0`, `f1=1.0`, `fpr=0.0`, `fnr=0.0` (see `docs/AI_EVALUATION.md`).
