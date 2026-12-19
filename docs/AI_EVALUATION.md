# AMYPO v2.0.0 — AI Evaluation Strategy & Benchmarks

## Separation of Evaluation Modes

AMYPO strictly separates:
1. **Deterministic verification & validation** (exact numeric/unit/formula/polarity/evidence checks, SymPy, MCQ uniqueness).
2. **Mock-mode pipeline checks** (CI/regression reproducibility without GPU/LLM latency).
3. **Live Ollama LLM evaluation** (`qwen3:4b` + `nomic-embed-text:latest` on CPU-only Intel i3-1315U).

**Heuristic scores are never calibrated probabilities of truth.** Every PS2 report includes `"reason": "Aggregate heuristic score; not a calibrated probability."`

## Phase 4 Labelled Deterministic PS2 Evaluation

Test: `tests/test_phase4_readiness.py::test_ps2_labelled_evaluation_benchmark` (mode: deterministic, `allow_deterministic_nli_fallback=True`, N=8 categories).

| Category | Expected Issue | Predicted Issue | Claim Status | Heuristic Score | Verdict |
|---|---|---|---|---|---|
| `correct` | No | No | `supported` | `0.85` | `trustworthy` |
| `formula_constant` | No | No | `supported` | `0.85` | `trustworthy` |
| `incorrect_numeric` | Yes | Yes | `contradicted` | `0.05` | `misleading` |
| `contradicted_polarity` | Yes | Yes | `contradicted` | `0.05` | `misleading` |
| `unsupported` | Yes | Yes | `insufficient_evidence` | `0.20` | `partially_reliable` |
| `conflicting_sources` | Yes | Yes | `contradicted` | `0.05` | `misleading` |
| `missing_evidence` | Yes | Yes | `unsupported` | `0.00` | `fabricated` |
| `ratio_match` | No | No | `supported` | `0.85` | `trustworthy` |

### Summary Metrics (N=8 Smoke Benchmark)

- **TP:** `5` | **FP:** `0` | **TN:** `3` | **FN:** `0`
- **Precision:** `1.0000`
- **Recall:** `1.0000`
- **F1:** `1.0000`
- **FPR:** `0.0000`
- **FNR:** `0.0000`

> Note: This small N=8 deterministic regression benchmark validates core classification behavior across key failure modes. It is not a population-level statistical calibration study.

## Prior Live Ollama & Mock-Mode PS8 Context

- **Live Ollama (Phase 3, CPU-only i3-1315U, 5 domains x 2 variations, NO mock fallback):** `10/10` accepted & validated, `0` false `"misleading"` verdicts (down from `2` in Phase 2), `0` errors, `0` timeouts, `277.01 s` total, embedding LRU cache hits `17/45` (`37.8%`).
- **Mock-mode 60-variation PS8 (excluded duplication items unchanged):** Physics `0.0%`, EE `1.64%`, Chemistry `6.25%`, Mathematics `21.57%` (excluded), CS `38.27%` (excluded).
