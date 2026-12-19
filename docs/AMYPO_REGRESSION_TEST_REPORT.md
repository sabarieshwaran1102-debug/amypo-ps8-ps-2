# AMYPO — Regression Test Report

**Test Date:** 2026-12-19  
**Source of Truth:** [AMYPO_BUTTON_BY_BUTTON_TEST_REPORT.md](file:///d:/Projects/AMYPO%201/docs/AMYPO_BUTTON_BY_BUTTON_TEST_REPORT.md)  
**Final Verdict:** **PASS WITH ISSUES** *(all 11 reported QA failures fixed and verified; remaining issues are strictly pre-existing out-of-scope baseline items)*

---

## 1. Executive Summary

| Verification Suite | Command / Stack | Result |
|---|---|---|
| Targeted backend regression tests | `pytest tests/test_verification.py tests/test_api.py tests/test_orchestrator.py tests/test_evaluator.py -q` (isolated `pytest_unit.db`) | **39 passed, 0 failed** (`6.81s`) |
| Full backend test suite (clean sequential) | `pytest tests/ -q` (isolated `pytest_final_clean.db`, no concurrent load) | **428 passed, 1 failed, 3 skipped** (`8m59s`) — *both Ollama tests passed; sole failure is pre-existing Mathematics `51/60` shortfall* |
| Frontend type-check & production build | `npx tsc --noEmit` + `npm run build` in `FRONTEND/` | **PASS** (`0` TS errors; built in `497ms`; `dist/assets/index-BiiBQtvM.js` `341.36 kB` / `94.00 kB` gzip) |
| Playwright end-to-end regression suite (final clean run) | `node run_regression.mjs` (`5174 → 8010`, fresh `qa_amigo_final.db`) | **49 / 49 PASS, 0 FAIL** (`1m11s`) — `0` console errors, `0` warnings, `0` page errors, `0` unexpected HTTP ≥400 |
| Mobile `44px` touch-target probe | Verified in final Playwright run (`390×844`) | **PASS** (`menu: 44×44px`, `refresh: 44×44px`, `viewAll: 85×32px` single-line, `overflow: false`) |
| Responsive overflow sweep | 8 screens × 3 viewports (`1440×900`, `768×1024`, `390×844`) | **24 / 24 PASS** (`0` horizontal overflows) |
| Live database integrity (`data/amigo.db`) | Read-only SQLite count check pre- vs post-testing | **Unchanged** (`171` runs, `4,101` variations, `496` reviews, `82` verification runs) |

---

## 2. All Files Modified

### Backend (`apps/` & `tests/`)
- [contradiction_detector.py](file:///d:/Projects/AMYPO%201/apps/verification/contradiction_detector.py) — Fix #1 (unit/noun-qualified numeric contradiction matching with `math.isclose`)
- [claim_extractor.py](file:///d:/Projects/AMYPO%201/apps/verification/claim_extractor.py) — Fix #10 (number-preceded, word-bounded unit extraction regex)
- [nli_provider.py](file:///d:/Projects/AMYPO%201/apps/verification/nli_provider.py) — Fix #6 (thread-safe singleton cache for `TransformersNLIProvider`)
- [routes.py](file:///d:/Projects/AMYPO%201/apps/api/routes.py) — Fix #3 (register `/verification/reviews` before `/verification/{verification_id}`), Fix #4 (validate & pass `question_type` to orchestrator)
- [question_type_generator.py](file:///d:/Projects/AMYPO%201/apps/generator/question_type_generator.py) — Fix #4 (added `format_variation_for_question_type()`)
- [interfaces.py](file:///d:/Projects/AMYPO%201/apps/orchestrator/interfaces.py) — Fix #4 (optional `question_type: str = "quantitative"`)
- [agent.py](file:///d:/Projects/AMYPO%201/apps/orchestrator/agent.py) — Fix #4 (`question_type` formatting using candidate blueprints), Fix #9 (clean human-readable `reason` strings)
- [pipeline.py](file:///d:/Projects/AMYPO%201/apps/orchestrator/pipeline.py) — Fix #4 (matching `question_type` parameter and formatting)
- [test_verification.py](file:///d:/Projects/AMYPO%201/tests/test_verification.py) — Regression tests for Fixes #1, #3, #6, #10
- [test_api.py](file:///d:/Projects/AMYPO%201/tests/test_api.py) — Regression tests for Fix #4 (`mcq`, `fill_blank`, `coding`, `descriptive`, `quantitative`, invalid `422`)

### Frontend (`FRONTEND/`)
- [site.json](file:///d:/Projects/AMYPO%201/FRONTEND/.figma/make/site.json) — Fix #5 (disabled duplicate Vite Figma bypass link)
- [index.css](file:///d:/Projects/AMYPO%201/FRONTEND/src/index.css) — Fix #7 (moved resets to `@layer base` and component classes to `@layer components`)
- [client.ts](file:///d:/Projects/AMYPO%201/FRONTEND/src/api/client.ts) — Fix #6 (`AbortSignal` support)
- [endpoints.ts](file:///d:/Projects/AMYPO%201/FRONTEND/src/api/endpoints.ts) — Fix #3 (updated route comment), Fix #6 (`AbortSignal` forwarding)
- [types.ts](file:///d:/Projects/AMYPO%201/FRONTEND/src/api/types.ts) — Fix #2 (`options?: string | string[]`, plus optional `acceptable_answers`, `rubric`, `total_marks`, `word_limit`)
- [ui.tsx](file:///d:/Projects/AMYPO%201/FRONTEND/src/components/ui.tsx) — Fixes #2 & #9 (`parseMcqOptions()`, `formatReviewReason()`)
- [Shell.tsx](file:///d:/Projects/AMYPO%201/FRONTEND/src/components/Shell.tsx) — Fix #11 (`44px × 44px` mobile touch targets + body scroll lock when drawer open)
- [Dashboard.tsx](file:///d:/Projects/AMYPO%201/FRONTEND/src/screens/Dashboard.tsx) — Fix #11 (`Backend unreachable` offline sublabel, `whitespace-nowrap shrink-0` on `View all`)
- [Assessments.tsx](file:///d:/Projects/AMYPO%201/FRONTEND/src/screens/Assessments.tsx) — Fixes #2 & #8 (parse/render MCQ options, dynamic Step 3 preview row label, `options` column in CSV export)
- [Verification.tsx](file:///d:/Projects/AMYPO%201/FRONTEND/src/screens/Verification.tsx) — Fixes #3, #6, #11 (updated route note, NLI cold-start notice, elapsed timer + `Cancel` button, stacked evidence metadata inputs)
- [ReviewQueue.tsx](file:///d:/Projects/AMYPO%201/FRONTEND/src/screens/ReviewQueue.tsx) — Fixes #7 & #9 (`z-10` search icon, `formatReviewReason()`)
- [Library.tsx](file:///d:/Projects/AMYPO%201/FRONTEND/src/screens/Library.tsx) — Fixes #7 & #9 (`z-10` search icon, `formatReviewReason()`)
- [Settings.tsx](file:///d:/Projects/AMYPO%201/FRONTEND/src/screens/Settings.tsx) — Fix #3 (updated limitations bullet)

### Documentation
- [AMYPO_BUTTON_BY_BUTTON_TEST_REPORT.md](file:///d:/Projects/AMYPO%201/docs/AMYPO_BUTTON_BY_BUTTON_TEST_REPORT.md) — Updated with §13 Remediation table
- [AMYPO_REGRESSION_TEST_REPORT.md](file:///d:/Projects/AMYPO%201/docs/AMYPO_REGRESSION_TEST_REPORT.md) — This report

---

## 3. Status of All 11 Reported Fixes

| # | Severity | Issue | Final Status | Key Verification Evidence |
|---|---|---|---|---|
| 1 | High | Numeric contradiction false positive | **FIXED** | `20 m/s` vs `20 m/s when traveling 300 m in 15 s` → `supported`, `contradictions=0`, `verdict=trustworthy`; `25 m/s` → `contradicted` |
| 2 | High | Assessment Builder hidden MCQ options | **FIXED** | `8` MCQ option `<li>` items rendered for `2` MCQs; correct choice highlighted when expanded |
| 3 | High | Shadowed `GET /api/v1/verification/reviews` | **FIXED** | Returns `HTTP 200`, `{"reviews": [...]}` (`68` items on QA DB copy) |
| 4 | Medium | `question_type` ignored in generation pipeline | **FIXED** | All 5 types verified via `pytest` + Playwright (`mcq`, `fill_blank`, `coding`, `descriptive`, `quantitative`); invalid type → `422` |
| 5 | Medium | Duplicate `Skip to content` bypass links | **FIXED** | Exactly `1` link (`href="#main-content"`) in DOM and screenshots |
| 6 | Medium | NLI cold-start latency & missing UX feedback | **FIXED** | Singleton cache dropped warm inference from **`11,293ms` → `191ms`**; cold-start warning, elapsed timer, and `AbortController` Cancel verified |
| 7 | Low | Unlayered CSS overriding Tailwind v4 utilities | **FIXED** | `All types` select shrunk `1091px → 109px`; Library domain select `252px → 154px`; search `paddingLeft` changed `12px → 31.5px` (`2.25rem` at `14px` root font-size); icons unobstructed |
| 8 | Low | Assessment Step 3 `"first 10 of 6"` + CSV missing `options` | **FIXED** | Heading reads `"Preview (all 6 rows)"`; CSV header `number,question_type,question,options,answer_key,difficulty,topic` |
| 9 | Low | Raw Python list repr in review `reason` | **FIXED** | Clean prose rendered in table & inspector for all legacy rows and new `MasterAgent` items |
| 10 | Low | Unit extraction regex matched letters in words | **FIXED** | `extract_atomic_claims("The velocity of the object is 20 m/s.")[0].units == ("m/s",)`; triangle sentence `()` |
| 11 | Low | Offline label, mobile touch targets, wrapping, evidence clipping | **FIXED** | Offline card shows `"Backend unreachable"`; mobile buttons **`44×44px`**; `"View all →"` single-line (`85×32px`); evidence Source input `398px` wide above `195px` Page/Section |

---

## 4. Final Clean Validation Results (Sequential, Zero Concurrent Load)

After updating `Shell.tsx` to explicit `h-[44px] w-[44px]` and updating the three `14px`-root `rem` assertions in `run_regression.mjs` (`pl-9` = `2.25rem × 14px` = `31.5px`), the final clean validation run achieved:

- **Full backend pytest suite:** **428 passed, 1 failed, 3 skipped** (`8m59s`) — both previously timed-out `test_ollama_integration.py` tests passed when run without concurrent CPU contention.
- **Playwright regression suite:** **49 / 49 PASS, 0 FAIL** (`1m11s`) — NLI cold start `7,569ms`, cached warm call **`183ms`**, mobile touch targets `menu=44px` / `refresh=44px`, `viewAllH=32px` (single line), `paddingLeft=31.5px`, `All types=109px / 1091px`, `Library domain select=154px`, `0` console errors, `0` warnings, `0` page errors, `0` unexpected HTTP ≥400, `24/24` zero horizontal overflows.

### Mathematics `51/60` Root-Cause Investigation

Diagnostic run against the exact `tests/test_phase3_agentic.py` `phase3_master_agent` configuration (`"Parameter A = 48 units and parameter B = 6 units. Calculate the result."`, `domain="Mathematics"`, `count=60`):

- `requested`: `60` | `generated`: `192` (`max_regeneration_attempts = 12`) | `accepted`: `51` | `rejected`: `141`
- `objective_failures`: `0` | `answer_failures`: `0` | `low_confidence`: `0`
- **All `141 / 141` rejections (`100%`)** are: `Near-duplicate candidate: similarity score (X) exceeds threshold.` (`duplicate_rate = 0.7344`; sample score `0.8618`).
- **Root cause:** `apps/generator/blueprint.py` defines only `10` distinct scenario templates in `MATH_SCENARIO_CONFIG` (cycled across `MATH_SCENARIOS`, length `30`). After `51` accepted items, newly generated candidates exceed the `0.85` duplicate similarity threshold across all `12` regeneration attempts. Not modified here because it is pre-existing, unrelated to the 11 approved QA fixes, and documented in `MEMORY.md`.

---

## 5. Regression Screenshots

- [reg_01_generate_mcq.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/reg_screenshots/reg_01_generate_mcq.png) — Generate returning real MCQ options + letter answer key
- [reg_02_verification_fixed.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/reg_screenshots/reg_02_verification_fixed.png) — `Trustworthy` (`supported`), single skip link, stacked evidence metadata, NLI cold-start notice
- [reg_03_assessment_mcq_fixed.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/reg_screenshots/reg_03_assessment_mcq_fixed.png) — Inline `All types` select + rendered MCQ options with expanded correct highlight
- [reg_04_assessment_export_fixed.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/reg_screenshots/reg_04_assessment_export_fixed.png) — `"Preview (all 6 rows)"`
- [reg_05_review_queue_fixed.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/reg_screenshots/reg_05_review_queue_fixed.png) — Normalized review reasons + unobstructed search icon
- [reg_06_library_fixed.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/reg_screenshots/reg_06_library_fixed.png) — Compact domain select + unobstructed search icon
- [reg_07_mobile_dashboard_fixed.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/reg_screenshots/reg_07_mobile_dashboard_fixed.png) — Mobile `390×844` single-line `View all →` and zero overflow

---

## 6. Remaining Issues (Pre-Existing / Out of Scope)

1. **Mathematics 60-variation shortfall (`51/60`)**: Pre-existing failure in `tests/test_phase3_agentic.py::test_all_domains_produce_60_variations[Mathematics-...]` — `141/141` rejections are near-duplicates (`duplicate_rate=0.7344`) driven by `MATH_SCENARIO_CONFIG` having `10` wording templates in `apps/generator/blueprint.py`.
2. **Minor template grammar quirk**: `QuestionTypeGenerator` / `blueprint.py` emits `"a aircraft"` on one Physics template (`reg_04_assessment_export_fixed.png`).
3. **Documented backend API gaps**: No `GET /api/v1/runs`, no `GET /api/v1/questions`, and `POST /api/v1/generate` does not return persisted `run_id`.

---

## 7. Final Verdict

**PASS WITH ISSUES** — All 11 reported QA failures are fixed and verified (`49/49` Playwright checks PASS, `0` console/page/unexpected API errors, `24/24` responsive checks zero overflow, live DB untouched). The verdict is `PASS WITH ISSUES` strictly because of the single pre-existing Mathematics `51/60` shortfall in the full backend suite (`428 passed, 1 failed, 3 skipped`).
