# AMYPO Learning Intelligence

AMYPO is an educational question-generation and evidence-verification project. It combines **PS8 question variation**, **retrieval-augmented generation (RAG)**, and **PS2 answer verification**. The Python package and some API metadata retain the legacy name **AMIGO**.

This README describes the current repository, setup, API, evaluation evidence, and known limits. The detailed traceability and evaluation reports are in [docs/RESEARCH_IMPLEMENTATION_TRACEABILITY.md](docs/RESEARCH_IMPLEMENTATION_TRACEABILITY.md) and [docs/SYSTEM_EVALUATION_BASELINE.md](docs/SYSTEM_EVALUATION_BASELINE.md).

## Current status

The repository contains a FastAPI backend, a React/Vite frontend, SQLite persistence, a persistent ChromaDB knowledge index, mock providers, optional local Ollama generation and embeddings, and evidence-aware verification with optional local NLI.

Latest recorded backend validation on 2026-12-19:

- Full backend suite: **398 passed, 1 failed, 26 skipped**.
- The remaining failure is the Mathematics bulk-generation case: **51 of 60** candidates accepted, from 192 generated and 141 rejected. The quality thresholds were not lowered to force 60 accepted variations.
- Focused PS8–RAG–PS2, provenance, persistence, and verification tests: **69 passed, 1 skipped**.
- The opt-in cached local NLI integration test: **1 passed**.
- Python compilation, evaluation-dataset JSON parsing, and git diff --check passed for that validation snapshot.

The five-example system baseline uses controlled generation and retrieval providers. A separate hybrid run used the actual locally cached NLI model while keeping generation and retrieval controlled. These results are not a production-model generation or retrieval benchmark. Docker runtime validation is still pending.

## Capabilities

| Area | Current implementation |
|---|---|
| Question generation (PS8) | Seed analysis, learning-objective planning, domain-specific variation blueprints, answer generation/solving, validation gates, candidate ranking and final-set selection. A request can ask for up to 60 questions; that count is a target, not a guarantee. |
| Quality checks | Objective preservation, Bloom-level and difficulty checks, answer validation, duplicate detection, diversity/selection metadata, and review routing. Several checks are deterministic or heuristic. |
| RAG | Markdown knowledge-base loading, heading-aware chunking, ChromaDB indexing, domain-filtered retrieval, and passage/source metadata preservation. |
| PS2 verification | Claim extraction, evidence matching, deterministic contradiction checks, source/citation checks, verification history, and human-review decisions. Missing evidence is not treated as proof of correctness. |
| Semantic consistency | Optional independent-sample consistency and local Transformer NLI. NLI outputs are reported separately and cannot replace deterministic evidence-based PS2 results. |
| Persistence | SQLite records for generation runs, candidates, integration/evidence provenance, verification results, review history, and repair attempts. Schema updates are additive. |
| Evaluation | Existing answer/context metrics, Hit Rate, MRR, NDCG, and a versioned five-domain PS8–RAG–PS2 smoke dataset. See the baseline report for actual results and limitations. |

The public POST /api/v1/generate endpoint does **not** automatically verify every generated variation. Candidate verification is available through the internal integration service and the system-evaluation workflow.

## Domains and question formats

The API supports these five domains:

- Mathematics
- Physics
- Electrical Engineering
- Chemistry
- Computer Science

Generation supports quantitative questions and optional mcq, fill_blank, coding, and descriptive formats. The assessment endpoint can assemble questions with requested difficulty distributions and question types.

The repository includes domain learning materials under [data/knowledge_base/](data/knowledge_base/). The API dependency layer synchronizes these documents into a persistent ChromaDB store under data/chroma/ for the configured embedding model.

## Architecture and data flow

~~~text
React/Vite frontend
       │ /api/*
       ▼
FastAPI routes ─────────────── SQLite repositories
       │                       generation, provenance,
       │                       verification, review, repair
       ├── PS8 MasterAgent
       │     seed analysis → RAG context → planning/generation
       │     → answer solving → quality gates → selection
       │
       ├── RAG
       │     knowledge documents → chunking/indexing → ChromaDB
       │     retrieved passages + source metadata → candidate record
       │
       └── PS2 VerificationService
             claims + candidate-associated evidence → deterministic
             support/contradiction/source checks → optional local NLI
~~~

The generation integration record links a generation run and candidate to the question, answer key, domain, objective, retrieval query, and retrieved evidence. The internal candidate-verification service uses that candidate's associated evidence; it does not silently substitute a new retrieval result. NLI agreement is not a factuality guarantee, and heuristic reliability scores are not calibrated probabilities.

## Frontend

The React application is in `FRONTEND/`. Its navigation includes Dashboard, Generate, Assessment Builder, Review Queue, Verification, Question Library, Export Center, and Settings. The Vite development server proxies `/api` requests to the backend at `http://localhost:8000` by default. Set `VITE_API_URL` when the backend uses another address. The frontend package currently provides a production build command but no dedicated automated frontend test script.

## Repository layout

~~~text
apps/
  api/                 FastAPI routes, dependency injection, SQLAlchemy models/repositories
  evaluator/           Generation quality validators
  generator/           Seed analysis, planning, variation, answer solving, ranking and selection
  orchestrator/        MasterAgent, integration records, candidate verification
  verification/        PS2 verification, NLI, retrieval metrics and system evaluation
packages/
  common/              Configuration, model providers, RAG and document indexing
  schemas/             Pydantic and internal data models
FRONTEND/              React 19, TypeScript, Vite and Tailwind
data/
  knowledge_base/      Domain source documents
  system_evaluation_v1.json  Fixed five-domain integration dataset
docs/                  Architecture, verification, traceability and baseline reports
tests/                 Backend unit and integration tests
pyproject.toml         Python package and dependency configuration
~~~

## Requirements

- Python **3.10 or newer**; Python **3.12.6** was used for the latest recorded validation.
- Node.js and Corepack/pnpm for the frontend. A pnpm-lock.yaml is provided.
- Ollama and the configured models only when running local generation/embedding providers.
- Docker for container runtime validation; Docker runtime has not been verified in the recorded validation.

Python dependencies are declared in pyproject.toml; there is no root requirements.txt. The base project uses FastAPI, SQLAlchemy, Pydantic, NumPy, HTTPX, and ChromaDB. Pytest tooling is in the dev extra. The optional NLI provider additionally requires compatible torch and transformers installations; SentencePiece is needed by the validated DeBERTa checkpoint and these are not part of the base dependency list.

## Local setup

Run these commands from the repository root in PowerShell:

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
~~~

Install frontend packages from the frontend directory:

~~~powershell
Set-Location FRONTEND
corepack pnpm install
Set-Location ..
~~~

### Start in mock mode

Mock LLM and embedding providers are the defaults and do not require Ollama. Start the backend and frontend in separate terminals:

~~~powershell
# Terminal 1, repository root
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --reload
~~~

~~~powershell
# Terminal 2
Set-Location FRONTEND
corepack pnpm dev
~~~

Alternatively, .\start.ps1 -Mode mock launches both development servers in separate PowerShell windows.

Open the frontend at <http://localhost:5173>, the API at <http://localhost:8000>, and the OpenAPI/Swagger page at <http://localhost:8000/docs>. The health endpoint is <http://localhost:8000/api/v1/health>.

### Run with local Ollama generation and embeddings

Install and start Ollama, then make the configured models available:

~~~powershell
ollama pull qwen3:4b
ollama pull nomic-embed-text
ollama serve
~~~

In the backend terminal:

~~~powershell
$env:LLM_PROVIDER = "local"
$env:EMBEDDING_PROVIDER = "ollama"
$env:LOCAL_MODEL = "qwen3:4b"
$env:EMBEDDING_MODEL = "nomic-embed-text:latest"
$env:EMBEDDING_DIMENSION = "768"
$env:LOCAL_BASE_URL = "http://localhost:11434"
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --reload
~~~

Local generation requires a real compatible embedding provider; mock embeddings cannot be paired with a local LLM. See [.env.example](.env.example) for the available configuration fields. The settings module reads environment variables; copying or editing .env.example alone does not load a dotenv file automatically.

### Optional local NLI

The Transformers NLI provider is lazy-loaded and local-files-only by default. Its default checkpoint is cross-encoder/nli-deberta-v3-small; weights must already be in the local cache or at a local path. No hosted API is required. Configure it with:

~~~powershell
$env:AMYPO_NLI_MODEL = "cross-encoder/nli-deberta-v3-small"
$env:AMYPO_NLI_LOCAL_FILES_ONLY = "1"
~~~

The model revision was not available in the recorded run (_commit_hash was null). The model scores are not calibrated factual probabilities.

## API overview

All routes are under /api/v1. The interactive OpenAPI page at /docs is the authoritative schema reference.

### Generation and assessment

| Method | Path | Purpose |
|---|---|---|
| POST | /api/v1/generate | Generate variations from seed_question, domain, optional count (1–60), and optional target_difficulty (0–1). Optional question_type query parameter selects a format. |
| POST | /api/v1/assessment | Build an assessment with a topic, question count, difficulty distribution, question types, and optional learning objective. |
| GET | /api/v1/domains | List supported domains. |
| GET | /api/v1/health | Report backend, database, and configured provider availability. |
| GET | /api/v1/reviews | List generation review items; optional status filter. |
| PATCH | /api/v1/reviews/{review_id}?status=approved | Update a generation review decision (pending, approved, or rejected). |
| GET | /api/v1/runs/{run_id}/export/json | Export accepted variations as JSON. |
| GET | /api/v1/runs/{run_id}/export/csv | Export accepted variations as CSV. |

Example generation request:

~~~json
{
  "seed_question": "A car travels 300 m in 15 seconds. Calculate its velocity.",
  "domain": "Physics",
  "count": 10,
  "target_difficulty": 0.5
}
~~~

The response contains accepted variations, duplicate_rate, and final-set selection metadata. A request for 60 does not guarantee 60 accepted candidates; see the current Mathematics result above.

### Verification and evaluation

| Method | Path | Purpose |
|---|---|---|
| POST | /api/v1/verify | Verify answer claims against supplied evidence and optionally compare independent samples or enable semantic consistency. |
| POST | /api/v1/evaluate | Return deterministic faithfulness, answer relevance/correctness, context precision/recall, citation-related metrics, and explanations. |
| GET | /api/v1/verification/health | Report verification mode and retrieval configuration. |
| POST | /api/v1/verification/consistency | Compare 2–10 answer samples; semantic comparison is optional. |
| GET | /api/v1/verification/history | Paginated verification history (page, page_size). |
| GET | /api/v1/verification/{verification_id} | Retrieve one saved verification report. |
| GET | /api/v1/verification/reviews | List claims awaiting human review. |
| PATCH | /api/v1/verification/reviews/{claim_id} | Save an approved, rejected, or corrected review decision and optional notes. |
| GET | /api/v1/verification/reviews/{claim_id}/history | Retrieve review history for a claim. |
| POST | /api/v1/repairs | Persist a candidate repair attempt. |
| GET | /api/v1/repairs/{candidate_id} | Retrieve repair attempts for a candidate. |

Example verification request:

~~~json
{
  "question": "How many sides does a triangle have?",
  "answer": "A triangle has three sides.",
  "domain": "Mathematics",
  "evidence": [
    {
      "chunk_id": "geometry-chunk-1",
      "document_id": "geometry-basics",
      "text": "A triangle is a polygon with three sides.",
      "source_path": "geometry/triangles.md",
      "page": 1,
      "section": "Triangles"
    }
  ],
  "semantic_consistency": false
}
~~~

Verification statuses include supported, unsupported, contradicted, insufficient_evidence, and requires_human_review. Reliability is a heuristic, not a calibrated probability. The public verify endpoint evaluates supplied evidence; the internal PS8 candidate workflow uses the candidate's preserved evidence record.

## System evaluation and reproducibility

The fixed dataset is [data/system_evaluation_v1.json](data/system_evaluation_v1.json), version amypo-ps8-rag-ps2-system-v1. It contains one example per supported domain and records expected question attributes, answer, evidence/source requirements, and verification outcome. All five expected outcomes are supported, so this is an integration smoke baseline, not a broad accuracy benchmark.

The runner composes existing implementations for answer/context metrics and Hit Rate, MRR, and NDCG. It records failures and unavailable metrics instead of inventing values. Detailed overall/per-domain results, latency, model configuration, and caveats are in [docs/SYSTEM_EVALUATION_BASELINE.md](docs/SYSTEM_EVALUATION_BASELINE.md).

Run the controlled mock-provider end-to-end evaluation test with an isolated temporary database:

~~~powershell
$env:DB_PATH = Join-Path $env:TEMP ("amypo-system-eval-" + [guid]::NewGuid().ToString("N") + ".db")
.\.venv\Scripts\python.exe -m pytest tests/test_system_evaluation.py::test_fixed_dataset_runs_through_mocked_generation_rag_ps2_and_persistence -q -s
~~~

Run the opt-in offline local NLI integration test (the model must already be cached):

~~~powershell
$env:DB_PATH = Join-Path $env:TEMP ("amypo-local-nli-" + [guid]::NewGuid().ToString("N") + ".db")
$env:AMYPO_SYSTEM_EVAL_LOCAL_NLI = "1"
$env:AMYPO_NLI_MODEL = "cross-encoder/nli-deberta-v3-small"
$env:AMYPO_NLI_LOCAL_FILES_ONLY = "1"
.\.venv\Scripts\python.exe -m pytest tests/test_system_evaluation.py::test_cached_local_nli_full_workflow -q -s
~~~

The recorded local NLI run used Python 3.12.6, PyTorch 2.16.0, Transformers 5.27.1, and CPU inference. Generation and retrieval for that hybrid run were controlled mocks; only NLI used the real local model.

## Tests and builds

Run the backend suite with an isolated database so import-time initialization and tests do not write to the working database:

~~~powershell
$env:DB_PATH = Join-Path $env:TEMP ("amypo-suite-" + [guid]::NewGuid().ToString("N") + ".db")
.\.venv\Scripts\python.exe -m pytest -q
~~~

Run focused provenance, integration, and verification tests:

~~~powershell
.\.venv\Scripts\python.exe -m pytest tests/test_rag_provenance.py tests/test_ps8_rag_ps2_e2e.py tests/test_candidate_verification.py tests/test_verification.py tests/test_system_evaluation.py -q
~~~

Build the frontend:

~~~powershell
Set-Location FRONTEND
corepack pnpm build
~~~

The frontend package currently defines development, production build, preview, and formatting scripts; it does not define a dedicated frontend test script.

## Docker

The repository includes a Dockerfile and Docker Compose configuration. Runtime validation remains pending, so these commands document the configured entry point but are not a claim that the image has been tested in this environment:

~~~powershell
docker compose up --build
~~~

The Compose service maps port 8000 and persists the application database through the `data/` volume. When Docker is available, verify the service with:

~~~powershell
Invoke-WebRequest http://localhost:8000/api/v1/health
~~~

## Configuration reference

| Variable | Default | Purpose |
|---|---|---|
| LLM_PROVIDER | mock | mock or local/Ollama generation. |
| LOCAL_MODEL | qwen3:4b | Ollama generation model. |
| LOCAL_BASE_URL | http://localhost:11434 | Ollama service URL. |
| LLM_TIMEOUT | 180.0 | Generation request timeout in seconds. |
| LLM_MAX_RETRIES | 3 | Retry limit for generation calls. |
| EMBEDDING_PROVIDER | mock | mock or Ollama embeddings. |
| EMBEDDING_MODEL | nomic-embed-text:latest | Embedding model name. |
| EMBEDDING_DIMENSION | 768 | Expected local embedding dimension. |
| DUPLICATE_THRESHOLD | 0.85 | Near-duplicate threshold. |
| EQUIVALENCE_TOLERANCE | 0.25 | Difficulty-equivalence tolerance. |
| MAX_REGENERATION_ATTEMPTS | 12 | Generation retry bound. |
| DB_PATH | data/amigo.db | SQLite database path. |
| AMYPO_NLI_MODEL | cross-encoder/nli-deberta-v3-small | Optional local NLI checkpoint. |
| AMYPO_NLI_LOCAL_FILES_ONLY | 1 | Prevent NLI model download by default. |

The complete existing environment template is [.env.example](.env.example).

## Known limitations

- The Mathematics 60-variation test currently accepts 51 of 60; do not interpret requested count as an acceptance guarantee.
- The system evaluation dataset contains only five examples, all with supported expected outcomes and one relevant chunk each.
- Per-domain baseline values each come from one example. Lexical relevance/context scores and objective/difficulty checks are deterministic heuristics.
- The local NLI model revision hash was not available. NLI labels/scores and agreement with deterministic PS2 do not prove truth.
- Common number-word/digit conflicts are handled, but general unit conversion and mathematical equivalence are not.
- Built-in retrievers distinguish errors from successful empty results. A legacy list-only provider that swallows its own error can still be ambiguous.
- Real local-model PS8 generation and production Chroma retrieval were not measured in the Stage 6 baseline.
- Docker configuration exists, but Docker runtime validation remains pending.
- The API currently allows wildcard CORS and does not provide authentication; deploy only behind an appropriate access-control boundary.

## Further documentation

- [Architecture reference](docs/architecture.md)
- [Verification behavior](docs/VERIFICATION.md)
- [Research implementation traceability](docs/RESEARCH_IMPLEMENTATION_TRACEABILITY.md)
- [PS8–RAG–PS2 system evaluation baseline](docs/SYSTEM_EVALUATION_BASELINE.md)
- [Project memory and historical validation notes](MEMORY.md)
