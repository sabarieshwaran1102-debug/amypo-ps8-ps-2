# AMYPO — Complete End-to-End Button & Functional Test Report

**Test Date:** 2026-12-19  
**Report Path:** `docs/AMYPO_BUTTON_BY_BUTTON_TEST_REPORT.md`  
**Final Verdict:** **PASS WITH ISSUES**

> Core workflows load cleanly with zero browser console errors, zero page errors, zero unexpected HTTP ≥400 responses, and zero horizontal overflows across 24 desktop/tablet/mobile viewport checks. However, **11 failing checks** remain across backend contracts, frontend rendering, CSS cascade specificity, and accessibility — including **3 High-severity defects** (MCQ options hidden in Assessment Builder, false-positive numeric contradiction in PS2 verification, and the shadowed `GET /api/v1/verification/reviews` endpoint).

---

## 1. Environment & Versions

| Component | Details |
|---|---|
| OS | Windows |
| Python / Backend | Python `3.12.6`, FastAPI `0.168.3`, Pydantic `2.14.4`, SQLAlchemy `2.1.10`, API `v1.5.0` |
| LLM / Embedding Mode | `llm_provider=mock` (`qwen3:4b`), `embedding_provider=mock` (`nomic-embed-text:latest`) |
| NLI (Semantic Consistency) | Local cached `cross-encoder/nli-deberta-v3-small` (loaded lazily on first semantic request) |
| Node / Frontend | Node `v24.13.1`, React `^19.0.0`, Vite `8.1.7`, Tailwind CSS `^4.0.0`, TypeScript `^5.7.0`, `lucide-react` `^1.84.0` |
| Browser Automation | `playwright-core` `^1.66.1` driving installed Google Chrome `159.0.8154.110` (headless) |
| Live Stack (Read-Only Check) | Backend `http://127.0.0.1:8000` (existing `data/amigo.db`), Frontend `http://127.0.0.1:5173` (verified in Run 1; Phase 1 read-only) |
| Isolated QA Stack (Mutations) | Backend `http://127.0.0.1:8010` using backup copies (`qa_amigo.db`, `qa_amigo_v2.db`), Frontend `http://127.0.0.1:5174` (`VITE_API_URL=http://127.0.0.1:8010`) |

### Database Isolation Verification

Baseline live `data/amigo.db` row counts before and after QA testing:

| Table | Before QA (Backup Snapshot) | After QA (Live DB Read-Only) |
|---|---:|---:|
| `generation_runs` | `171` | `171` |
| `question_variations` | `4,101` | `4,101` |
| `review_items` | `496` (`492` pending, `4` approved) | `496` |
| `verification_runs` | `82` | `82` |

No application code (`FRONTEND/`, `apps/`, `packages/`) or live database records were modified during this QA pass.

---

## 2. Test Execution Timeline & Scope

1. **Read-Only Live Check (`5173 → 8000`)**: Loaded app, confirmed title `AMYPO — Learning Intelligence`, visited all 8 sidebar screens, confirmed `0` console errors and `0` failed API requests.
2. **Playwright Suite Run 1 (`5174 → 8010`, `qa_amigo.db`)**: Tested Dashboard, Generate, Assessment Builder, Verification (all 4 tabs including real local NLI model load), Review Queue, Question Library, and Export Center backend exports. Caught lazy NLI cold-start timeout (>30 s), MCQ query-param contract mismatch, numeric contradiction false positive, and duplicate review-snippet selector issue in test script.
3. **Playwright Suite Run 2 (`5174 → 8010`, fresh `qa_amigo_v2.db`)**: Completed single-item Review Queue lifecycle (`Approve → Reject → Reopen` with backend SQLite confirmation), all 6 Export Center downloads (backend + session), Question Library `Clear session data`, Settings diagnostics, CSS/layout probes, all Phase 4 negative/edge tests, all 24 Phase 5 responsive viewport checks, and Phase 6 known-bug verification on both `8010` and live `8000`. Exit code: `0`.

---

## 3. Screens Tested

1. Dashboard (`/`, `Overview / Dashboard`)
2. Generate (`Authoring / Question Generation`)
3. Assessment Builder (`Authoring / Assessment Builder` — Steps 1, 2, 3)
4. Verification (`Quality & Integrity / Verification` — Verify Answer, Evaluate Metrics, Consistency, History & Reviews, Claim Review Modal)
5. Review Queue (`Quality & Integrity / Review Queue` — Table, Desktop Inspector, Mobile Modal)
6. Question Library (`Workspace / Question Library` — Table, Filters, Question Details Modal)
7. Export Center (`Workspace / Export Center`)
8. Settings (`Workspace / Settings & Health`)

---

## 4. Summary Counts

| Category | Total | Pass | Fail | Blocked | N/A |
|---|---:|---:|---:|---:|---:|
| Shell / Sidebar / Topbar | 12 | 11 | 1 | 0 | 0 |
| Dashboard | 10 | 10 | 0 | 0 | 0 |
| Generate | 18 | 16 | 2 | 0 | 0 |
| Assessment Builder | 16 | 13 | 3 | 0 | 0 |
| Verification (4 tabs + modal) | 20 | 19 | 1 | 0 | 0 |
| Review Queue | 10 | 8 | 2 | 0 | 0 |
| Question Library | 9 | 8 | 1 | 0 | 0 |
| Export Center | 6 | 5 | 0 | 0 | 1 |
| Settings | 2 | 2 | 0 | 0 | 0 |
| Negative & Edge Cases (Phase 4) | 5 | 5 | 0 | 0 | 0 |
| Responsive Viewports (Phase 5) | 3 | 3 | 0 | 0 | 0 |
| Known Backend Conflicts (Phase 6) | 3 | 0 | 1 | 0 | 2 |
| **Grand Total** | **114** | **100** | **11** | **0** | **3** |

*Note on automated script summaries:* Run 2's console summary printed `24 checks | PASS: 15 | FAIL: 9` because it focused on the newly isolated checks, CSS probes, downloads, edge cases, responsive suite, and known bugs, while Run 1 executed the full button-by-button pass across Dashboard, Generate, Verification, Assessment Builder, Review Queue, Library, and Export Center. Both runs are combined cleanly above with zero duplicated counts.

---

## 5. Complete Interactive-Control Inventory & Individual Test Results

### 5.1 Shell, Sidebar & Topbar

| Control | Accessible Name / Label | Intended Behavior | Actual Behavior | API Request | Result | Severity |
|---|---|---|---|---|---|---|
| Bypass link(s) | `Skip to content` | Single skip link targeting `#main-content` | **2 duplicate links** rendered (`#root` from Vite Figma plugin and `#main-content` from `Shell.tsx`) | — | **FAIL** | Medium |
| Sidebar nav button | `Dashboard` | Open Dashboard | Opened Dashboard (`h1="Learning Intelligence"`) | `GET /health`, `/verification/health`, `/domains`, `/reviews`, `/verification/history?page=1&page_size=5` | PASS | — |
| Sidebar nav button | `Generate` | Open Question Generation | Opened Generate (`h1="Question Generation"`) | `GET /domains` | PASS | — |
| Sidebar nav button | `Assessment Builder` | Open Assessment Builder | Opened Assessment Builder | `GET /domains` | PASS | — |
| Sidebar nav button | `Review Queue` (`492` badge) | Open Review Queue | Opened Review Queue; live pending count badge `492` accurate | `GET /reviews` | PASS | — |
| Sidebar nav button | `Verification` | Open Evidence Verification | Opened Verification | `GET /domains` | PASS | — |
| Sidebar nav button | `Question Library` | Open Question Library | Opened Question Library | `GET /reviews` | PASS | — |
| Sidebar nav button | `Export Center` | Open Export Center | Opened Export Center | — | PASS | — |
| Sidebar nav button | `Settings` | Open Settings & Health | Opened Settings (`h1="Settings & System Health"`) | `GET /health`, `/verification/health` | PASS | — |
| Sidebar provider card | `qwen3:4b / Mock provider` | Navigate to Settings | Navigated to Settings & System Health | `GET /health`, `/verification/health` | PASS | — |
| Topbar icon button | `Refresh system status` | Refresh health & pending reviews | Fired both `GET /api/v1/health:200` and `GET /api/v1/reviews?status=pending:200` | `GET /health`, `/reviews?status=pending` | PASS | — |
| Mobile drawer icon buttons | `Open navigation menu` / `Close menu` | Open & close responsive sidebar drawer | Drawer opened and closed cleanly across Tablet & Mobile (touch targets `32px`/`28px` noted below) | — | PASS | — |

### 5.2 Dashboard (`21` visible controls enumerated on desktop)

| Control | Intended Behavior | Actual Behavior | API Request | Result |
|---|---|---|---|---|
| Telemetry cards & 5-domain list | Render real backend counts | `Healthy`, `Mock mode`, `qwen3:4b`, `492` pending / `4` approved, `82` verification runs, all 5 domains | `GET /health`, `/verification/health`, `/domains`, `/reviews`, `/verification/history?page=1&page_size=5` | PASS |
| `Verify Answer` (header CTA) | Navigate to Verification | `h1="Evidence Verification"` | — | PASS |
| `New Generation` (header CTA) | Navigate to Generate | `h1="Question Generation"` | — | PASS |
| `Open queue` (card footer) | Navigate to Review Queue | `h1="Review Queue"` | — | PASS |
| `Inspect reports` (card footer) | Navigate to Verification | `h1="Evidence Verification"` | — | PASS |
| `View all` (Recent Verification) | Navigate to Verification | `h1="Evidence Verification"` | — | PASS |
| `Generate variations` (empty session CTA) | Navigate to Generate | `h1="Question Generation"` | — | PASS |
| `Build Assessment` (quick action card) | Navigate to Assessment Builder | `h1="Assessment Builder"` | — | PASS |
| `Inspect Review Queue` (quick action card) | Navigate to Review Queue | `h1="Review Queue"` | — | PASS |
| `Runtime Diagnostics` (quick action card) | Navigate to Settings | `h1="Settings & System Health"` | — | PASS |

### 5.3 Generate

| Control | Intended Behavior | Actual Behavior | API Request | Result | Severity |
|---|---|---|---|---|---|
| Seed question `<textarea>` | Disable submit when blank; accept text | Empty disables submit (`disabled=true`); 11,459-char input returned HTTP `200` | `POST /api/v1/generate` | PASS | — |
| Academic domain `<select>` | Select from `/api/v1/domains` | Switched `Physics` → `Computer Science` → `Physics` | `GET /api/v1/domains` | PASS | — |
| Variation count slider (`1–60`) | Update count & button label | Updated button to `"Generate 4 variations"` | — | PASS | — |
| `Send target difficulty` checkbox | Toggle difficulty override | Disabled slider and displayed `"Auto (from seed)"` when unchecked | — | PASS | — |
| Target difficulty slider (`0.00–1.00`) | Adjust target difficulty value | Updated value (`0.60`, Medium pill) | — | PASS | — |
| Format toggle: `Quantitative` | Send `?question_type=quantitative` | `aria-pressed="true"`, generated open-ended quantitative items | `POST /api/v1/generate?question_type=quantitative` | PASS | — |
| Format toggle: `MCQ` | Return MCQ variations when `?question_type=mcq` | HTTP `200`, `variations=2`, **no MCQ options** (`"A cyclist covers a distance of 240 m in 12 s. Calculate the velocity of the cyclist."`) | `POST /api/v1/generate?question_type=mcq` | **FAIL** | Medium |
| Format toggle: `Fill Blank` | Return fill-in-the-blank items when `?question_type=fill_blank` | HTTP `200`, **no `___` blank**; returned identical quantitative wording | `POST /api/v1/generate?question_type=fill_blank` | **FAIL** | Medium |
| Format toggle: `Coding` | Send `?question_type=coding` | HTTP `200`, `aria-pressed="true"` *(note: backend ignores `qt` in `orchestrate_generation()` and returns quantitative wording)* | `POST /api/v1/generate?question_type=coding` | PASS | — |
| Format toggle: `Descriptive` | Send `?question_type=descriptive` | HTTP `200`, `aria-pressed="true"` *(note: same backend `qt` caveat as Coding)* | `POST /api/v1/generate?question_type=descriptive` | PASS | — |
| `Generate 4 variations` submit | Execute generation & render cards | HTTP `200`, `apiCount=4`, `domCards=4`, `dupRate=0`, `question_type` sent as query param (not body) | `POST /api/v1/generate?question_type=quantitative` | PASS | — |
| `Selection metadata` toggle | Expand `response.selection` JSON | `<pre>` visible with API selection object | — | PASS | — |
| `Filter generated variations…` | Filter client-side & restore | `3 → 0` (unmatched) `→ 3` (cleared) | client filter | PASS | — |
| `Expand all` / `Collapse all answers` | Toggle all answer keys | Button flipped `"Collapse all answers"` ↔ `"Expand all answers"` | — | PASS | — |
| Single card `Show/Hide answer key` | Toggle `aria-expanded` & answer text | `false → true` | — | PASS | — |
| Variation card `Copy` button | Copy Q&A to clipboard | Button updated to `"Copied"` | `navigator.clipboard` | PASS | — |
| `JSON` export button | Download valid JSON array | Downloaded `amypo-variations-physics.json` (`3` items, keys: `question,answer_key,difficulty,domain,question_type`) | client Blob | PASS | — |
| `CSV` export button | Download valid CSV | Downloaded `amypo-variations-physics.csv` (`3` data rows, header matches) | client Blob | PASS | — |
| Variation card `Verify` button | Handoff Q&A to Verification | Opened Verification with `qLen=84`, `aLen=112` prefilled | — | PASS | — |

### 5.4 Assessment Builder

| Control | Intended Behavior | Actual Behavior | API Request | Result | Severity |
|---|---|---|---|---|---|
| Stepper (`Configure` / `Preview` / `Export`) | Navigate between steps after build | Moved `Step 1 ↔ Step 2 → Step 3` cleanly | — | PASS | — |
| Domain `<select>` | Select domain | Selected `Physics` | `GET /api/v1/domains` | PASS | — |
| Topic `<input>` | Require non-empty topic | Blank topic showed `"Assessment error: Topic is required."` | — | PASS | — |
| Total questions `<input>` | Accept 1–100 | Set `6` → returned `6` questions | `POST /api/v1/assessment` | PASS | — |
| Bloom level `<select>` | Set Bloom level | Selected `Analyze` | — | PASS | — |
| Learning objective `<textarea>` | Optional objective text | Accepted custom objective | — | PASS | — |
| Easy / Medium / Hard inputs | Enforce 100% sum | `60/60` displayed `"Total 120%"` and disabled Build button | — | PASS | — |
| Question type cards (`MCQ`, `Fill in Blank`, `Coding`, `Descriptive`) | Require ≥1 type | Deselecting all disabled Build button (`disabled=true`) | — | PASS | — |
| `Build assessment` submit | Build & transition to Step 2 | HTTP `200`, `apiTotal=6`, `domCards=6` | `POST /api/v1/assessment` | PASS | — |
| Step 2 difficulty chips (`All`/`Easy`/`Medium`/`Hard`) | Filter cards | `All=6`, `Easy=3` | client filter | PASS | — |
| Step 2 `All types` `<select>` | Inline compact dropdown (`w-auto`) | **Stretched `1091px / 1091px` (full width)** onto separate row; filtering itself works (`mcq=2`) | — | **FAIL** | Low |
| Step 2 MCQ choices display | Render A/B/C/D options on MCQ cards | **Hidden!** Backend sends `options` as pipe-delimited string (`"A. 0.05 m/s \| B. 20 m/s \| ..."`), UI checks `Array.isArray(question.options)` so only `"answer_key: B"` shows | `POST /api/v1/assessment` | **FAIL** | High |
| Step 2 `Edit config` button | Return to Step 1 | `#assess-topic` visible again | — | PASS | — |
| Step 2 `Continue to export` button | Advance to Step 3 | Rendered `"Assessment ready for export"` | — | PASS | — |
| Step 3 `Download JSON` + preview heading | Valid JSON + accurate preview label | JSON download passed (`6` questions); **preview heading reads `"Preview (first 10 of 6 rows)"`** | client Blob | **FAIL** | Low |
| Step 3 `Download CSV` | Valid CSV download | Downloaded `amypo-assessment-physics.csv` (`6` rows; note CSV omits `options` column for MCQ) | client Blob | PASS | — |

### 5.5 Verification

| Control | Intended Behavior | Actual Behavior | API Request | Result | Severity |
|---|---|---|---|---|---|
| Tabs (`Verify Answer`, `Evaluate Metrics`, `Consistency`, `History & Reviews`) | Switch verification views | All 4 tabs rendered cleanly | — | PASS | — |
| Verify inputs (`#v-q`, `#v-a`, `#v-domain`, `#v-topk`) | Validate required fields | Blank question showed `"Both question and submitted answer are required."` | none | PASS | — |
| `Add passage` button | Add draft evidence cards | Added `0 → 2` passages | — | PASS | — |
| `Remove passage 2` (icon button) | Remove target passage | Reduced `2 → 1` passages | — | PASS | — |
| Evidence passage text / source / page / section inputs | Capture metadata | Accepted and serialized properly *(note narrow input clipping on desktop 5-col form)* | — | PASS | — |
| Semantic NLI & fallback checkboxes | Reveal fallback option when enabled | Fallback checkbox appeared and sent `semantic_consistency: true` | — | PASS | — |
| `Verify answer` (no evidence) | Mark claim `unsupported` + show Limitations | HTTP `200`, `claimStatus=unsupported`, Limitations panel shown | `POST /api/v1/verify` | PASS | — |
| `Verify answer` (evidence + semantic NLI) | Mark identical `20 m/s` claim as `supported` | **False positive `contradicted` / `Misleading` (`score=0.05`)!** Local DeBERTa NLI returned **`entailment` (score `1`)** while `contradiction_detector.py` compared `claim_numbers[-1]` (`20`) vs `evidence_numbers[-1]` (`15`). Cold start `>30s`; warm latency `11,293ms` | `POST /api/v1/verify` | **FAIL** | High |
| Evaluate inputs (`#ev-q`, `#ev-a`, `#ev-ref`, evidence) | Accept reference answer & evidence | All fields accepted | — | PASS | — |
| `Compute metrics` submit | Return deterministic metrics | HTTP `200`, keys: `faithfulness,answer_relevance,context_precision,context_recall,answer_correctness,citation_validity` | `POST /api/v1/evaluate` | PASS | — |
| Consistency sample textareas | Reject `<2` samples | Showed `"Provide at least two non-empty samples to compare."` | none | PASS | — |
| `Add sample` button | Add up to 10 samples | `2 → 3` samples | — | PASS | — |
| `Remove` sample button | Remove extra sample | `3 → 2` samples | — | PASS | — |
| Consistency semantic NLI & fallback checkboxes | Enable semantic comparison | Sent `semantic: true` | — | PASS | — |
| `Compare samples` submit | Compare shared/diverging/semantic claims | HTTP `200`, `agreement=0.75`, Semantic Consistency panel rendered | `POST /api/v1/verification/consistency` | PASS | — |
| History `Next` / `Prev` pagination | Paginate persisted reports | Loaded `Page 2` and returned cleanly; shadow notice displayed | `GET /api/v1/verification/history?page=2&page_size=10` | PASS | — |
| Expandable run row button | Expand claims inside run | Expanded claims list & answers | — | PASS | — |
| `Review claim` button | Open claim review modal | Modal opened and fetched review history | `GET /api/v1/verification/reviews/{claim_id}/history` | PASS | — |
| Claim Review Modal (`approved`/`corrected`/`rejected`, notes, `Cancel`, `Escape`, `Close dialog`) | Change selection & close without saving | `Cancel` and `Escape` closed modal without calling PATCH | — | PASS | — |
| Claim Review Modal `Save decision` | Persist decision & show in history | HTTP `200`, badge updated to `Review: corrected`, reopening showed `"QA verified note — isolated DB copy"` | `PATCH /api/v1/verification/reviews/{claim_id}` | PASS | — |

### 5.6 Review Queue

| Control | Intended Behavior | Actual Behavior | API Request | Result | Severity |
|---|---|---|---|---|---|
| `Refresh` button | Refetch review queue | Fired `GET /api/v1/reviews` | `GET /api/v1/reviews` | PASS | — |
| Status filter tabs (`All`/`Pending`/`Approved`/`Rejected`) | Filter queue items | Filtered cleanly (`496` total, `492` pending, `4` approved, `0` rejected) | client filter | PASS | — |
| Search input (`Search question, domain, reason…`) | Clear padding for search icon (`pl-9`) & filter | Search filtering works, **but unlayered `.amypo-input` overrides `pl-9` → `paddingLeft: 12px`**, hiding magnifying glass behind input | client filter | **FAIL** | Low |
| Table row click | Open desktop inspector / mobile modal | Opened exact clicked item | — | PASS | — |
| Pagination `Prev` / `Next` | Page `25/page` across `496` items | `1–25 → 26–50 → 1–25` | client pagination | PASS | — |
| Inspector `Close` / mobile `Close dialog` | Dismiss detail view | Closed cleanly (`xl:block` removed) | — | PASS | — |
| `Approve` button | Persist `approved` in backend DB | HTTP `200`, verified via `GET /reviews?status=approved` (`dbApproved=true`), button disabled afterward | `PATCH /api/v1/reviews/47992077...?status=approved` | PASS | — |
| `Reject` button | Persist `rejected` in backend DB | HTTP `200`, verified via `GET /reviews?status=rejected` (`dbRejected=true`) | `PATCH /api/v1/reviews/47992077...?status=rejected` | PASS | — |
| `Return to pending` icon button | Persist `pending` in backend DB | HTTP `200`, verified via `GET /reviews?status=pending` (`dbReopened=true`) | `PATCH /api/v1/reviews/47992077...?status=pending` | PASS | — |
| Reason table cell display | Human-readable flag text | **Displays raw Python list string**: `Difficulty shift flag: ['Difficulty shift flag: candidate score (1.00) exceeds tolerance relative to seed (0.50).']` | `GET /api/v1/reviews` | **FAIL** | Low |

### 5.7 Question Library

| Control | Intended Behavior | Actual Behavior | API Request | Result | Severity |
|---|---|---|---|---|---|
| `Generate questions` CTA | Navigate to Generate | Opened Generate | — | PASS | — |
| `Clear session data` button | Clear `localStorage` session records | Both `amypo_session_runs_v1` and `amypo_session_assessments_v1` became `null` | `localStorage` | PASS | — |
| Source filter tabs (`All`/`Backend Reviews`/`Session Runs`/`Session Assessments`) | Distinguish persisted vs session items | After hard reload: `sessionGen=9`, `sessionAss=6`, `backendRevPage1=25` | `GET /reviews` + `localStorage` | PASS | — |
| Domain `<select>` filter | Filter by domain | Filtered cleanly *(width `252px` overridden by unlayered `.amypo-select`)* | client filter | PASS | — |
| Search `<input>` (`Search questions or answers…`) | Show icon unobstructed & filter | Filtering works, **but `paddingLeft: 12px` overrides `pl-9`**, hiding search icon | client filter | **FAIL** | Low |
| Pagination `Prev` / `Next` | Page across `511` items (`25/page`) | Paged cleanly (`1 / 21`) | client pagination | PASS | — |
| Table row click → Question Details modal | Open full Q&A modal | Modal visible | — | PASS | — |
| Modal `Copy Q&A` button | Copy formatted Q&A | Displayed `"Copied"` | `navigator.clipboard` | PASS | — |
| Modal `Verify in PS2` button | Handoff to Verification | Navigated to Verification with prefilled question & answer | — | PASS | — |

### 5.8 Export Center

| Control | Intended Behavior | Actual Behavior | API Request | Result | Severity |
|---|---|---|---|---|---|
| Backend run UUID `<input>` | Validate empty & 404 | Empty showed validation error; invalid ID returned HTTP `404` and clean banner `"API 404: Generation run not found."` | `GET /api/v1/runs/does-not-exist-0000/export/json` | PASS | — |
| Backend run `JSON` export | Download real DB variations JSON | Downloaded `run-4d2eddc0-74f0-4b07-8407-335f55067e4e.json` (`21,402` bytes, `60` valid items) | `GET /api/v1/runs/{id}/export/json` | PASS | — |
| Backend run `CSV` export | Download real DB variations CSV | Downloaded `run-4d2eddc0-74f0-4b07-8407-335f55067e4e.csv` (`14,973` bytes, `60` valid rows, header: `question,answer_key,difficulty,domain,question_type`) | `GET /api/v1/runs/{id}/export/csv` | PASS | — |
| Session run `JSON` & `CSV` buttons | Download session run files | Downloaded `amypo-physics-session-1797672555769-oh5vv.json` (`335` B, `1` item) and `.csv` (`281` B, `1` row) | client Blob | PASS | — |
| Session assessment `JSON` & `CSV` buttons | Download session assessment files | Downloaded `amypo-assessment-7de0740a.json` (`3,520` B, `6` items) and `.csv` (`1,138` B, `6` rows) | client Blob | PASS | — |
| Empty-state `Open Generate` button | Shown when 0 session runs | Not rendered because session runs existed during test | — | N/A | — |

### 5.9 Settings (`15` visible controls enumerated on desktop)

| Control | Intended Behavior | Actual Behavior | API Request | Result |
|---|---|---|---|---|
| `Refresh diagnostics` button | Refetch health & verification health | Fired `/api/v1/health`, `/api/v1/verification/health`, `/api/v1/reviews?status=pending` | `GET /health`, `/verification/health` | PASS |
| Diagnostics cards & read-only table | Reflect server state honestly | Shows `mock`/`qwen3:4b`, `nomic-embed-text:latest`, SQLite `Connected`, PS2 `deterministic`, `Automatic retrieval configured: No`, and full Documented Backend Limitations list | `GET /health`, `/verification/health` | PASS |

*Note:* No fake auth, account management, or server-side settings mutation controls exist; all server config is explicitly labeled `Read only`.

---

## 6. Negative & Edge-Case Tests (Phase 4)

| Scenario | Actual Behavior | Result |
|---|---|---|
| Very long seed input (`11,459` chars) | Returned HTTP `200`, UI remained stable | PASS |
| Simulated API `500` on `/generate` | Displayed readable error alert: `"Generation failed: API 500: Simulated pipeline failure"` (no crash) | PASS |
| Slow response (`1,200ms`) + navigate away mid-flight | Displayed `"Synthesizing"` skeleton, navigated to Dashboard without React crash or stale overwrite | PASS |
| Double-click / rapid submission guard | `dblclick({ force: true })` fired only **1** `POST` request due to disabled loading state | PASS |
| API unavailable (`connectionrefused` on `/health`) + empty lists | Displayed `"API Offline"` pill, `"Backend API unreachable"` banner with Retry button, and `"No verification runs yet"` empty state *(minor copy issue: LLM card sublabel still says `"Checking provider"`)* | PASS |
| Modal cancellation (`Cancel` / `Escape` / `Close dialog`) | Claim review modal closed without sending `PATCH` | PASS |
| Hard reload persistence check | Session-stored runs/assessments survived reload in `localStorage`; backend reviews/verifications reloaded cleanly from SQLite | PASS |

---

## 7. API Request/Response & Console Evidence

- **Browser Console Errors (normal flows):** `0`
- **Browser Console Warnings (normal flows):** `0`
- **Uncaught Page Errors:** `0`
- **Unexpected API ≥400 responses:** `0` *(only the intentional invalid export ID `404` and Phase 6 probe `GET /api/v1/verification/reviews → 404` returned errors)*
- **Verified Download Samples:**
  - `run-4d2eddc0-74f0-4b07-8407-335f55067e4e.json`: `21,402` bytes, valid JSON array of `60` objects (`question`, `answer_key`, `difficulty`, `domain`, `question_type`).
  - `run-4d2eddc0-74f0-4b07-8407-335f55067e4e.csv`: `14,973` bytes, RFC-4180 quoted multi-line CSV, `60` data rows.
  - `amypo-assessment-7de0740a.json`: `3,520` bytes, valid JSON object with `6` questions (`options` present as pipe-delimited string on MCQ items).
  - `amypo-assessment-7de0740a.csv`: `1,138` bytes, header `number,question_type,question,answer_key,difficulty,topic`, `6` data rows *(omits `options`)*.
- **Direct Root-Cause Code Evidence (read-only inspection):**
  - `apps/api/routes.py` line 161 (`@router.get("/verification/{verification_id}")`) precedes line 169 (`@router.get("/verification/reviews")`).
  - `apps/api/routes.py` line 323 calls `orchestrator.orchestrate_generation(request)` without passing `qt` (`question_type` query parameter); `qt` is only saved to the DB row.
  - `apps/verification/contradiction_detector.py` line 66 checks `claim_numbers[-1] != evidence_numbers[-1]` — comparing `[20.0][-1]` (`20.0`) against `[20.0, 300.0, 15.0][-1]` (`15.0`) causes a deterministic false positive whenever an evidence sentence contains trailing numbers!
  - `apps/verification/claim_extractor.py` line 32 `_UNIT` regex lacks word boundaries with `re.I`, matching single letters inside words (`units: ('v', 'j', 'm/s')` for `"The velocity of the object is 20 m/s."`).
  - `FRONTEND/src/screens/Assessments.tsx` checks `Array.isArray(question.options)`, but `AssessmentGenerator.to_export_list()` emits `"options": "A. 0.05 m/s | B. 20 m/s | C. 40 m/s | D. 2880 m/s"`.

---

## 8. Responsive Test Results (Phase 5)

| Viewport | Screens Checked | Horizontal Overflows | Notes |
|---|---:|---:|---|
| Desktop (`1440×900`) | 8 / 8 | `0` | Clean glassmorphic layout; slight ellipsis clipping on long domain option and narrow evidence metadata inputs |
| Tablet (`768×1024`) | 8 / 8 | `0` | Mobile drawer toggle active below `lg`, balanced 2-column KPI grid |
| Mobile (`390×844`) | 8 / 8 | `0` | Clean vertical stacking; drawer and review modal functional. Two topbar icon buttons measured below 36px (`Open navigation menu`: `32px`, `Refresh system status`: `28px`); `"View all →"` wraps onto 2 lines in narrow card header |

**Total responsive overflow checks:** `24 / 24` passed (`0` overflows).

---

## 9. Known Issues & Complete Defect List

| # | Area | Defect | Severity | Layer |
|---|---|---|---|---|
| 1 | Verification | **False-positive numeric contradiction**: `"The velocity of the object is 20 m/s."` vs `"The velocity of the object is 20 m/s when traveling 300 m in 15 s."` returns `contradicted` / `Misleading` (`score=0.05`) because `contradiction_detector.py:66` compares only `[-1]` numbers (`20.0 != 15.0`), contradicting local DeBERTa NLI (`entailment`, score `1`). | **High** | Backend |
| 2 | Assessment Builder | **MCQ answer choices completely hidden in Preview**: Backend returns `options` as a pipe-delimited string; `Assessments.tsx` checks `Array.isArray(question.options)` and renders only `answer_key: "B"`. | **High** | Frontend / Contract |
| 3 | Verification API | **Shadowed route `GET /api/v1/verification/reviews`**: Returns HTTP `404 {"detail":"Verification report not found."}` on both `8000` and `8010` because `/verification/{verification_id}` is registered first in `apps/api/routes.py`. | **High** | Backend |
| 4 | Generate | **`question_type` query parameter ignored during generation**: `mcq`, `fill_blank`, `coding`, and `descriptive` all return identical open-ended quantitative wording because `routes.py:323` does not pass `qt` into `orchestrator.orchestrate_generation()`. | **Medium** | Backend |
| 5 | Shell / A11y | **Duplicate `Skip to content` bypass links**: `vite.config.ts` (`site.json: "addBypassLinks": true`) injects a `#root` skip link and `Shell.tsx` renders a second `#main-content` skip link; both appear visibly on keyboard focus. | **Medium** | Frontend |
| 6 | Verification | **Cold-start NLI latency (>30s first call, 11.3s warm)**: Enabling semantic consistency lazily loads PyTorch/Transformers `cross-encoder/nli-deberta-v3-small` synchronously inside the HTTP request with no UI latency warning. | **Medium** | Backend + UX |
| 7 | Verification | **Unit regex matches letters inside ordinary words**: `claim_extractor.py:32` extracts `('v', 'j', 'm/s')` from `"velocity"` and `"object"`. | **Low** | Backend |
| 8 | Global CSS | **Unlayered `.amypo-input` / `.amypo-select` override Tailwind v4 `@layer utilities`**: Causes `All types` dropdown in Assessment Builder Step 2 to stretch `100%` (`1091px`), overrides `sm:w-44` on Question Library, and overrides `pl-9` → `12px` on Review Queue & Library search bars (hiding the magnifying glass icon behind the input). | **Low** | Frontend CSS |
| 9 | Review Queue | **Raw Python list repr in `reason` field**: UI displays `Difficulty shift flag: ['Difficulty shift flag: ...']` stored verbatim in `review_items.reason`. | **Low** | Backend / UI |
| 10 | Assessment Builder | **Step 3 heading hardcodes `"first 10"`**: Displays `"Preview (first 10 of 6 rows)"` when total questions `< 10`; CSV export also omits the `options` column for MCQ items. | **Low** | Frontend |
| 11 | Dashboard / Mobile Polish | Offline LLM card sublabel says `"Checking provider"` instead of `"Unavailable"`; mobile icon buttons measure `32px`/`28px` (below `44px` touch target); `"View all →"` wraps on `390px`; evidence metadata 3-col inputs clip slightly on desktop; backend grammar quirk `"a aircraft"`. | **Low** | Frontend / Minor Backend |

*Also confirmed as documented missing endpoints (not regressions):* `GET /api/v1/runs` → `404`, `GET /api/v1/questions` → `404`, and `POST /api/v1/generate` does not return the persisted `run_id`.

---

## 10. Screenshots

All screenshots are stored under the conversation scratch folder:

| Flow / Finding | Screenshot |
|---|---|
| Dashboard (desktop live data) | [01_dashboard.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/01_dashboard.png) |
| Generate results (`4/4`, duplicate rate `0.0%`) | [02_generate_results.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/02_generate_results.png) |
| **FAIL:** Verification false-positive contradiction vs NLI entailment + duplicate skip link + clipped evidence inputs | [03_verification_verify.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/03_verification_verify.png) |
| Verification claim review modal + duplicate skip link | [04_verification_history_modal.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/04_verification_history_modal.png) |
| **FAIL:** Assessment Builder Step 2 — hidden MCQ options + full-width `All types` select | [05_assessment_preview.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/05_assessment_preview.png) |
| **FAIL:** Assessment Builder Step 3 — `"first 10 of 6 rows"` | [06_assessment_export.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/06_assessment_export.png) |
| Review Queue (`496` items) — raw list `reason` & search icon padding | [07_review_queue.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/07_review_queue.png) |
| Question Library (`511` combined items after reload) — search input padding | [08_library.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/08_library.png) |
| Export Center (backend + session cards) | [09b_export_center_clean.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/09b_export_center_clean.png) |
| Settings & System Health (live diagnostics + toasts) | [10_settings.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/10_settings.png) |
| Tablet Dashboard (`768×1024`) | [11_tablet_dashboard.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/11_tablet_dashboard.png) |
| Mobile Dashboard (`390×844`) | [12_mobile_dashboard.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/12_mobile_dashboard.png) |
| Mobile navigation drawer (`390×844`) | [13_mobile_drawer.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/13_mobile_drawer.png) |
| Mobile Generate (`390×844`) | [14_mobile_generate.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/14_mobile_generate.png) |
| Mobile Review Queue modal (`390×844`) | [15_mobile_review_modal.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/15_mobile_review_modal.png) |
| Simulated API Offline & Empty States | [16_api_offline_empty.png](file:///C:/Users/sabar/.gemini/antigravity/brain/2ce08a0a-0533-46d3-9e90-6c76352e09fb/scratch/screenshots/16_api_offline_empty.png) |

---

## 11. Recommended Fixes in Priority Order

1. **[High · Backend]** Fix `apps/verification/contradiction_detector.py:66` to check whether the claim's numeric values actually conflict with the matched quantity in evidence (rather than comparing `claim_numbers[-1] != evidence_numbers[-1]`), and add regression tests with trailing context numbers (`"20 m/s when traveling 300 m in 15 s"`).
2. **[High · Backend]** Move `@router.get("/verification/reviews")` above `@router.get("/verification/{verification_id}")` in `apps/api/routes.py` so the route is no longer shadowed (`200` instead of `404`), and add a route-order regression test.
3. **[High · Frontend]** Parse pipe-delimited `question.options` strings (`string | string[]`) in `FRONTEND/src/screens/Assessments.tsx` (and include `options`, `explanation`, `rubric`, `acceptable_answers` in card preview + CSV export).
4. **[Medium · Backend]** Either wire `question_type` in `apps/api/routes.py:323` through `QuestionTypeGenerator` / `orchestrator`, or explicitly label the format selector on `Generate` as a stored tag rather than output transformation.
5. **[Medium · Frontend]** Set `"addBypassLinks": false` in `FRONTEND/.figma/make/site.json` (or remove the custom skip link in `Shell.tsx`) so only one accessible `Skip to content` link exists.
6. **[Medium · Frontend + Backend]** Add a cold-start latency note when enabling semantic NLI in `Verification.tsx` (and consider warming/caching the NLI pipeline optionally in backend).
7. **[Low · Frontend CSS]** Wrap base component styles (`.amypo-input`, `.amypo-select`, `.amypo-textarea`, `.btn-*`) inside `@layer components { ... }` in `FRONTEND/src/index.css` so Tailwind v4 utilities (`w-auto`, `sm:w-44`, `pl-9`, `py-1.5`) apply cleanly.
8. **[Low · Frontend Polish]** Fix Assessment Builder Step 3 heading to `Math.min(10, result.questions.length)`, display `Unavailable` instead of `"Checking provider"` when `health.error` is set on Dashboard, add `whitespace-nowrap shrink-0` to `"View all →"`, widen mobile topbar icon buttons to `40–44px`, add word boundaries to `_UNIT` regex in `claim_extractor.py`, format Python list strings cleanly in Review Queue `reason`, and stack evidence metadata fields nicely on narrow panes.

---

## 12. Final Verdict

**PASS WITH ISSUES**

All 8 screens, navigation flows, live backend integrations, Review Queue database mutations (`Approve → Reject → Reopen`), Claim Review persistence, JSON/CSV downloads, error handling, and responsive viewports (`24/24` zero horizontal overflow) work reliably with `0` console errors and `0` page errors. Fixing the **3 High-severity defects** and **3 Medium-severity defects** above will bring the platform to production-MVP quality.

*Awaiting your approval before modifying any frontend or backend code.*

---

## 13. Remediation & Regression Verification (Post-Approval Fixes)

All 11 approved failures were fixed with minimal, targeted edits and re-verified on isolated test databases (`pytest_unit.db`, `pytest_full.db`, `qa_amigo_reg.db`). Live `data/amigo.db` remained unchanged (`171` generation runs, `4,101` variations, `496` review items, `82` verification runs). See full regression report: [AMYPO_REGRESSION_TEST_REPORT.md](file:///d:/Projects/AMYPO%201/docs/AMYPO_REGRESSION_TEST_REPORT.md).

| # | Original Failure | Root Cause | Files Changed | Fix Implemented | Regression Test Added / Run | Actual Result |
|---|---|---|---|---|---|---|
| 1 | Verification false-positive numeric contradiction (`20 m/s` vs `20 m/s when traveling 300 m in 15 s` flagged `contradicted`) | `contradiction_detector.py:66` compared only `claim_numbers[-1] != evidence_numbers[-1]` (`20.0 != 15.0`) | `apps/verification/contradiction_detector.py` | Replaced naive `[-1]` comparison with unit- and noun-qualified matching using `math.isclose`, avoiding false positives when evidence has additional context numbers or non-overlapping units | `test_matching_claim_with_additional_evidence_numbers_is_not_contradicted`, `test_conflicting_unit_value_with_additional_evidence_numbers_is_contradicted`, `test_claim_with_non_overlapping_units_is_not_falsely_contradicted`, Playwright `Fix #1` | **PASS** (`supported`, `0` contradictions, `verdict=trustworthy`; conflicting `25 m/s` still `contradicted`) |
| 2 | Assessment Builder hid MCQ A/B/C/D options | Backend emits `options` as pipe-delimited string; UI checked `Array.isArray(question.options)` | `FRONTEND/src/api/types.ts`, `FRONTEND/src/components/ui.tsx`, `FRONTEND/src/screens/Assessments.tsx` | Updated type to `string \| string[]`; added `parseMcqOptions()` supporting both pipe-delimited strings and arrays; rendered options + expanded `explanation`/`acceptable_answers`/`rubric` | Playwright `Fix #2 / Assessment` (`reg_03_assessment_mcq_fixed.png`) | **PASS** (`8` option items rendered across `2` MCQs; correct option highlighted when expanded) |
| 3 | `GET /api/v1/verification/reviews` returned `404` | Registered after dynamic `/verification/{verification_id}` in `apps/api/routes.py` | `apps/api/routes.py`, `FRONTEND/src/api/endpoints.ts`, `FRONTEND/src/screens/Verification.tsx`, `FRONTEND/src/screens/Settings.tsx` | Moved `@router.get("/verification/reviews")` above `@router.get("/verification/{verification_id}")`; updated obsolete frontend notes | `test_verification_reviews_route_not_shadowed`, Playwright `Fix #3 / API` | **PASS** (`HTTP 200`, `reviews` array with `68` pending items on QA DB copy) |
| 4 | `question_type` query param ignored by generation pipeline | `routes.py:323` never passed `qt` into `orchestrator.orchestrate_generation()` | `apps/generator/question_type_generator.py`, `apps/orchestrator/interfaces.py`, `apps/orchestrator/agent.py`, `apps/orchestrator/pipeline.py`, `apps/api/routes.py` | Added `format_variation_for_question_type()` reusing `QuestionTypeGenerator`, optional `question_type` arg on orchestrators (backwards-compatible default `"quantitative"`), and `422` validation for unknown types | `test_generate_endpoint_propagates_all_question_types`, Playwright `Fix #4` (`reg_01_generate_mcq.png`) | **PASS** (MCQ has `A.–D.` + letter key; `fill_blank` has `___`; `coding` has `Signature:` + `def `; `descriptive` has `Word limit:` + `Rubric:`; `quantitative` unchanged; invalid → `422`) |
| 5 | Duplicate `Skip to content` bypass links | Both `site.json` (`addBypassLinks: true` → `#root`) and `Shell.tsx` (`#main-content`) rendered skip links | `FRONTEND/.figma/make/site.json` | Set `"addBypassLinks": false` so only the `#main-content` skip link remains | Playwright `Fix #5 / Shell` (`reg_02_verification_fixed.png`) | **PASS** (`count=1`, `href=#main-content`) |
| 6 | NLI cold-start >30s and warm calls ~11.3s with no UX feedback | `get_nli_provider()` instantiated a new `TransformersNLIProvider()` on every request (reloading weights each time); no elapsed timer/cancel control | `apps/verification/nli_provider.py`, `FRONTEND/src/api/client.ts`, `FRONTEND/src/api/endpoints.ts`, `FRONTEND/src/screens/Verification.tsx` | Added thread-safe singleton cache keyed by `(model_name, local_files_only)` + `_load_lock`; added cold-start notice, live elapsed timer, and `AbortController` Cancel button | `test_nli_provider_instance_is_cached`, Playwright `Fix #6` | **PASS** (warm cached latency dropped **`11,293ms → 191ms`**; cold-start notice + Cancel button verified) |
| 7 | Unlayered CSS overrode Tailwind v4 utilities (`All types` 1091px, `pl-9` → 12px) | Base styles in `index.css` were outside `@layer base` / `@layer components` | `FRONTEND/src/index.css`, `FRONTEND/src/screens/ReviewQueue.tsx`, `FRONTEND/src/screens/Library.tsx` | Wrapped resets in `@layer base` and component classes in `@layer components`; added `z-10` to search icons | Playwright `Fix #7` (`reg_03`, `reg_05`, `reg_06`) | **PASS** (`All types`: `1091px → 109px`; Library select: `252px → 154px`; search `paddingLeft`: `12px → 31.5px` = `2.25rem` at `14px` root font-size; icons clearly visible) |
| 8 | Assessment Step 3 heading read `"first 10 of 6 rows"`; CSV omitted MCQ `options` | Hardcoded `"first 10"` string and CSV header lacked `options` | `FRONTEND/src/screens/Assessments.tsx` | Dynamic heading (`all N` vs `first 10 of N`) and added `options` column to CSV export | Playwright `Fix #8` (`reg_04_assessment_export_fixed.png`) | **PASS** (`"Preview (all 6 rows)"`; CSV header includes `options` with `"A. 0.05 m/s \| B. 20 m/s \| ..."`) |
| 9 | Review Queue rendered raw Python list repr `['...']` | `agent.py` interpolated `val_result.reasons` list directly; legacy DB rows retain repr strings | `apps/orchestrator/agent.py`, `FRONTEND/src/components/ui.tsx`, `FRONTEND/src/screens/ReviewQueue.tsx`, `FRONTEND/src/screens/Library.tsx` | Joined `val_result.reasons` cleanly on write (`"; ".join(...)`) and added `formatReviewReason()` UI normalizer for legacy SQLite rows | Playwright `Fix #9` (`reg_05_review_queue_fixed.png`) | **PASS** (human-readable text, zero `['...']` or duplicate prefix) |
| 10 | `_UNIT` regex matched letters inside ordinary words (`'v'`, `'j'`) | Unbounded `re.I` single-letter unit pattern | `apps/verification/claim_extractor.py` | Required preceding number + case-sensitive single-letter SI units + trailing non-letter boundary | `test_unit_extraction_respects_word_boundaries`, Playwright `Fix #10` | **PASS** (`units == ["m/s"]` for velocity sentence; `()` for triangle sentence) |
| 11 | Offline LLM sublabel `"Checking provider"`, small mobile buttons (`32px`/`28px`), wrapping `"View all"`, clipped evidence inputs | Missing `health.error` branch, `h-8`/`h-9` sizing, missing `whitespace-nowrap`, 3-col narrow grid | `FRONTEND/src/screens/Dashboard.tsx`, `FRONTEND/src/components/Shell.tsx`, `FRONTEND/src/screens/Verification.tsx` | Updated offline label to `"Backend unreachable"`, added `whitespace-nowrap shrink-0`, upgraded mobile buttons to `44px × 44px` + drawer body scroll lock, stacked evidence metadata (`sm:grid-cols-2`, Source `sm:col-span-2`) | Playwright `Fix #11` + Chrome mobile touch probe (`reg_02`, `reg_07`) | **PASS** (`"Backend unreachable"` shown; `menu=44×44px`, `refresh=44×44px`, `viewAll=85×32px` single-line; `srcW=398px`, `pgW=195px`, `secW=195px`) |

