# AMYPO — Company & Hackathon Submission Index

**Project:** AMYPO Learning Intelligence Platform (internal package: `amigo`)  
**Version:** `2.0.0`  
**Prepared:** `2026-12-20`  
**Source Repository:** `C:\amypo\amypo-ps8-ps-2-main`  
**Purpose:** Complete, organized copy-only submission package for company review, hackathon evaluation, and technical handover. All original repository files remain untouched in their original locations.

---

## Folder Structure & Included Documents (`21` Copied Files)

### `01_Project_Overview/`
Entry point summarizing AMYPO's PS8 + PS2 purpose, implemented features, technology stack, Docker quick start (`docker compose up --build`), service URLs, and documentation links.

| File | What It Demonstrates |
| --- | --- |
| `README.md` | Complete evaluator overview, prerequisites, Docker/local startup commands, feature summary, and known limitations. |

### `02_Model_and_Technique_Card/`
Comprehensive, source-verified model and technique documentation covering pretrained open-weight models (`qwen3:4b`, `nomic-embed-text:latest`, optional `cross-encoder/nli-deberta-v3-small`), PS8/PS2 algorithms, RAG architecture, hardware disclosures, and training status (pretrained-only, no fine-tuning).

| File | What It Demonstrates |
| --- | --- |
| `AMYPO_Model_Technique_Card.md` | Full 9-section technical card with formulas, separated benchmark modes, disclosures, and reproducibility commands. |
| `AMYPO_Model_Technique_Card.pdf` | Formatted 5-page A4 PDF submission version with architecture diagram and benchmark charts. |
| `AMYPO_Model_Technique_Card.png` | `1400×1820` executive visual summary poster for quick judge review. |

### `03_System_Architecture/`
Complete system architecture across Frontend, FastAPI/Orchestration, 14-step PS8 pipeline, 12-step PS2 pipeline, AI Model layer, and SQLite/ChromaDB Persistence layer — clearly separating primary PS8, optional integrated PS2, and standalone PS2 workflows.

| File | What It Demonstrates |
| --- | --- |
| `AMYPO_Architecture.md` | Detailed written walkthrough of all 6 layers, 15 SQLite tables, and combined PS8+PS2 data flow. |
| `AMYPO_Architecture.pdf` | Print-ready 1-page landscape vector PDF diagram (copied; original remains in `docs/`). |
| `AMYPO_Architecture.png` | `2400×1350` widescreen presentation diagram (copied; original remains in `docs/`). |

### `04_API_Documentation/`
Validated API contract artifacts covering all `45` unique `/api/v1` endpoints, authentication/RBAC rules, Pydantic request schemas, and examples.

| File | What It Demonstrates |
| --- | --- |
| `AMYPO_OpenAPI.yaml` | OpenAPI `3.1.0` specification (`45/45` unique FastAPI operations, `29` schemas, `BearerAuth`). |
| `AMYPO_Postman_Collection.json` | Postman Collection `v2.1.0` (`10` folders, `45` requests, variables, bearer auth, `12` post-response scripts). |

### `05_Evaluation_and_Testing/`
Strictly mode-separated benchmark results, deterministic/mock/hybrid-NLI/live-Ollama evaluations, QA reports, release checklist, and known limitations.

| File | What It Demonstrates |
| --- | --- |
| `AMYPO_Final_Evaluation_Report.md` | Consolidated final evaluation report separating PS2 and PS8, mock vs. live results, and pending official harness status. |
| `AI_EVALUATION.md` | Evaluation methodology and Phase 4 deterministic PS2 smoke benchmark (`N=8`). |
| `PERFORMANCE.md` | API read latencies, mock 60-variation PS8 benchmarks, and Phase 2/3 live Ollama CPU-only benchmarks. |
| `SYSTEM_EVALUATION_BASELINE.md` | Fixed 5-domain mock baseline (`system_evaluation_v1.json`) and hybrid cached local DeBERTa NLI test (`N=5`). |
| `KNOWN_ISSUES.md` | Documented limitations (Math/CS dup rates, CPU throughput, uncalibrated heuristic scores, scaling notes). |
| `AMYPO_REGRESSION_TEST_REPORT.md` | Historical QA regression report across UI, API, and Ollama verification runs. |
| `AMYPO_BUTTON_BY_BUTTON_TEST_REPORT.md` | Initial end-to-end button-by-button UI/UX QA audit report. |
| `PHASE_5_FINAL_REPORT.md` | Phase 5 production-readiness audit (`474` backend tests passed, `N=24` PS2 eval, security & DB integrity checks). |
| `RELEASE_CHECKLIST.md` | Historical release readiness checklist. |

### `06_Docker_and_Deployment/`
Deployment, containerization, and operational readiness runbooks.

| File | What It Demonstrates |
| --- | --- |
| `DOCKER_SETUP.md` | Windows + Docker Desktop + host Ollama runbook (`./data:/app/data` bind mount, `host.docker.internal:11434`). |
| `DEPLOYMENT.md` | Local, Ollama, and Docker deployment guide and production checklist. |
| `PRODUCTION_READINESS.md` | Environment separation, security flags, and operational readiness checklist. |

### `07_Official_Problem_Statements/`
Reserved for the original organizer-supplied PS8 and PS2 problem statement PDFs.

- **Status:** **Empty — originals not found inside `C:\amypo`.** Place the original organizer-supplied PS8 and PS2 PDFs here manually before external submission. No substitute or recreated documents were added.

---

## Missing Documents

| Expected Document | Status |
| --- | --- |
| Original PS8 problem statement PDF | **Missing** (not present in `C:\amypo`) |
| Original PS2 problem statement PDF | **Missing** (not present in `C:\amypo`) |

---

## Outstanding / Pending Evaluation Items

- **Official Hackathon Evaluation Harness (PS8 + PS2):** **PENDING** — organizer-supplied harness and hidden/official benchmark datasets have not yet been identified or executed.
- **Active RTX 5050 GPU Inference & Resource Profiling:** **PENDING** — active GPU offload (`ollama ps`), peak VRAM, RAM, CPU utilization, and live 60-variation throughput on the i7-13620H / RTX 5050 host have not yet been measured.
- **Fresh-Clone Docker Test:** **PENDING** — local Docker Compose stack is running and healthy (`:8000` + `:8080`), while a clean fresh-clone `docker compose up --build` test has not yet been performed.
- **Post-UI-Upgrade Playwright E2E:** **PENDING** — re-running Playwright E2E after the `2026-12-20` theme and responsive Review Queue upgrade.
- **Known Technical Limitations (Disclosed):** Mock 60-variation near-duplicate rates above `10%` in Mathematics (`21.57%`) and Computer Science (`38.27%`), CPU-only i3-1315U extrapolation of `~22–25+ min` for 60 live `qwen3:4b` variations, and uncalibrated heuristic PS2 reliability/hallucination scores.

---

## Integrity Note

All `21` copied files were verified byte-for-byte (matching file size and SHA-256 hash) against their originals. No source code, Docker files, `.env`, SQLite database (`data/amigo.db`), or ChromaDB files (`data/chroma/`) were copied or modified.
