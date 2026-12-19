# AMYPO Project Memory

Document state inspected: 2026-12-19.

## READ THIS FIRST - AMYPO AI CONTEXT

AMYPO is the current repository/product name. The Python package and API retain the historical name AMIGO. It is a full-stack academic question-variation generator for PS8 with a separate PS2 answer-verification and evaluation subsystem.

Observed branch: feature/rag-implementation. The working tree contains existing user changes. Preserve them. Do not reset, clean, revert, stash, switch branches, modify main, commit, or push without permission.

Core paths: apps/api/routes.py -> apps/api/dependencies.py -> apps/orchestrator/agent.py for generation; apps/api/routes.py -> apps/verification/service.py for verification; apps/api/database.py, models.py and repository.py for persistence; packages/common/rag_modules and packages/common/rag.py for document/RAG behavior; FRONTEND/src for the UI; tests/ for backend tests.

Current important limitations are the Mathematics 51/60 shortfall, heuristic rather than calibrated reliability/evaluation, evidence-derived rather than durable source freshness, the shadowed verification review-list route, and unavailable Docker runtime validation.

Read README.md, this file, docs/RESEARCH_IMPLEMENTATION_TRACEABILITY.md, docs/VERIFICATION.md, apps/api/routes.py, apps/api/dependencies.py, relevant models/repositories, orchestrators and tests before changing code.

## 1. Project overview

AMYPO accepts an academic seed question and generates up to 60 variations intended to preserve domain, topic, learning objective, solving method, answer type and approximate difficulty. It also verifies submitted answers against evidence.

PS8 provides constrained variation generation, answer keys, quality gates, duplicate detection, review routing, exports and assessment construction. PS2 provides claim-level verification, evidence matching, contradiction signals, citation checks, deterministic reliability summaries, consistency comparison and persisted human review.

Generation and verification are related but are not currently one automatic workflow. POST /api/v1/generate does not automatically verify every generated answer through PS2.

### PS8 workflow

1. POST /api/v1/generate validates and canonicalizes the domain.
2. apps/api/dependencies.py creates providers, synchronizes data/knowledge_base into Chroma, and builds MasterAgent.
3. MasterAgent analyzes the seed, retrieves RAG context, creates blueprints, generates candidates and answer keys.
4. Quality gates check objective, Bloom, answer, difficulty and duplicates. Failed candidates may be repaired and regenerated within bounded attempts; low-confidence candidates may enter review.
5. Accepted candidates are ranked and passed to diversity selection.
6. GenerationRepository persists generation runs, variations and review items.

### PS2 workflow

1. POST /api/v1/verify receives a question, answer and optional evidence.
2. VerificationService filters malformed passages and extracts atomic claims.
3. Claims are matched with evidence and checked for deterministic contradictions, citations and source status.
4. Reliability components, verdicts, limitations and claim results are returned.
5. VerificationRepository persists the run and claims. Review decisions and history are persisted separately.

## 2. Architecture

~~~mermaid
flowchart LR
    UI[React Vite frontend] --> API[FastAPI API]
    API --> GEN[MasterAgent]
    API --> VER[VerificationService]
    API --> DB[(SQLite SQLAlchemy)]
    GEN --> SEED[Parser and SeedAnalyzer]
    GEN --> RAG[KnowledgeContextProvider]
    RAG --> LOAD[DocumentLoader]
    LOAD --> CHUNK[Heading-aware Chunker]
    CHUNK --> INDEX[KnowledgeBaseIndexer]
    INDEX --> CHROMA[(Persistent Chroma)]
    GEN --> PLAN[Planner and Blueprint]
    PLAN --> LLM[Mock or Ollama provider]
    GEN --> SOLVER[AnswerSolver]
    GEN --> GATE[Quality gates]
    GATE --> DUP[Duplicate detector]
    GEN --> SELECT[Ranking and selection]
    VER --> CLAIMS[Claims and evidence]
    VER --> CONTRA[Contradictions and citations]
    VER --> SCORE[Reliability scorer]
    SCORE --> DB
~~~

Architectural decisions:

- FastAPI and Pydantic define HTTP contracts.
- SQLAlchemy and SQLite provide shared local persistence.
- MasterAgent is the dependency-wired production generation path. GenerationOrchestrator is an alternate lower-level composition and is tested.
- Knowledge RAG storage and duplicate-detection storage are separate.
- Mock providers support offline/CI use. Local generation and embeddings use Ollama.
- Database initialization uses SQLAlchemy create_all plus lightweight additive migrations; there is no Alembic history.
- The frontend uses typed API helpers but no client-side router.

## 3. Repository structure

~~~text
AMYPO 1/
|-- apps/api/              FastAPI routes, dependencies, models, repositories
|-- apps/evaluator/        PS8 quality gates and duplicate checks
|-- apps/generator/        Parsing, objectives, blueprints, variation, solver
|-- apps/orchestrator/     MasterAgent and GenerationOrchestrator
|-- apps/verification/     PS2 claims, evidence, citations and metrics
|-- packages/common/       Config, providers, RAG and document intelligence
|-- packages/schemas/      Pydantic domain/API models
|-- data/knowledge_base/   Five-domain Markdown corpus
|-- data/amigo.db          Default SQLite database
|-- FRONTEND/src/          React screens and API client
|-- tests/                 Backend and provider tests
|-- docs/                  Architecture and traceability documentation
|-- Dockerfile
|-- docker-compose.yml
|-- pyproject.toml
|-- .env.example
|-- start.ps1
`-- test_all_endpoints.ps1
~~~

Generated folders such as .venv, build, frontend dist, test-results and Chroma data are not source architecture.

## 4. Important implementation modules

### Verification

| File | Responsibility | Limitation |
|---|---|---|
| apps/verification/claim_extractor.py | Atomic claims, stable IDs, numbers, units, comparisons, citations, negation and steps | Regex/conservative splitting |
| evidence_matcher.py | Lexical overlap and best passage | No semantic entailment |
| contradiction_detector.py | Numeric and negation conflict signals | Limited units, comparisons and opposite assertions |
| citation_validator.py | Citation-token matching against supplied metadata | No independent source resolution |
| source_registry.py | In-memory source/chunk registry and page/section checks | Request-scoped and evidence-derived |
| consistency.py | Agreement/disagreement across 2-10 samples | Agreement is not truth |
| reliability_scorer.py | Weighted deterministic components and verdict | Not calibrated probability |
| service.py | Coordinates extraction, matching, contradiction and scoring | Default API instance has no retriever |
| evaluation.py | Relevance, precision, recall and correctness helpers | Not validated RAGAS |
| benchmark.py | Labeled verification benchmark runner | Dataset validity is not independently established |

Empty and malformed evidence is discarded. No-evidence reports do not mark claims supported and explain that human review is needed.

### Generation

| File | Responsibility |
|---|---|
| parser.py | SeedQuestion to ParsedQuestion through configured LLM |
| objective.py | Learning-objective extraction |
| seed_analyzer.py | Topic, Bloom, concepts, variables, formulas and solution method |
| planner.py | Rotating VariationBlueprint generation and feedback-driven repair |
| blueprint.py | Domain strategies, scenarios, variables and formulas |
| variation.py | Blueprint-to-question generation and sanitization |
| solver.py | Deterministic formula answers for supported domain families |
| answer.py | Answer-key generation |
| assessment.py and question_type_generator.py | Assessment and five output formats |
| ranking.py | Weighted score over objective, difficulty, Bloom, answer and diversity |
| diversity.py | Five deterministic diversity labels |
| selection.py | Greedy valid-candidate selection and exact-duplicate exclusion |
| diagnostics.py | Bounded attempt and rejection summaries |

Quality gates are in apps/evaluator: answer validation, objective preservation, difficulty equivalence, Bloom evaluation and duplicate detection. duplicate.py combines lexical, structural and embedding similarity.

### Orchestration

MasterAgent in apps/orchestrator/agent.py performs seed analysis, RAG retrieval, planning, generation, solving, quality evaluation, duplicate detection, bounded regeneration, review routing, fine-tuning output, ranking, selection and export.

GenerationOrchestrator in apps/orchestrator/pipeline.py accepts lower-level interfaces and performs the corresponding pipeline. Both return GenerationResponse, GenerationMetrics and review items, and both include selection metadata with selected, excluded, selected_count and shortfall.

### RAG and document intelligence

| File | Responsibility |
|---|---|
| packages/common/rag_modules/document_loader.py | Markdown/text, JSON, HTML, optional PDF and DOCX ZIP/XML loading with metadata |
| chunker.py | DocumentChunk values with IDs, title/heading/section, source document and domain metadata |
| concepts.py | Deterministic topics, subtopics, objectives, definitions, formulas, variables/units, examples and prerequisites |
| knowledge_base_indexer.py | Load, chunk, embed missing chunks, synchronize metadata/text and delete stale chunks |
| packages/common/rag.py | Retriever interfaces, domain filtering, Chroma search and KnowledgeContextProvider |
| apps/api/dependencies.py | Persistent Chroma under data/chroma and synchronization of data/knowledge_base |

DOCX and heading-aware chunking exist at module level. There is no dedicated document-ingestion API and concept extraction is not exposed as a standalone endpoint.

### Stage 1 PS8/RAG provenance

`RAGKnowledgeContext.retrieved_evidence` now retains deep-copied original
retriever records alongside the unchanged text-only `benchmark_examples` used
by prompts. Records preserve top-level chunk ID and similarity plus available
document ID, source, title, domain, page, section, heading hierarchy and text
without inventing missing metadata. Internal `QuestionVariation` candidates
retain the same evidence records, and `MasterAgent.last_rag_context` keeps the
most recent context available internally after orchestration. Public
`VariationOutput`, API responses, persistence and PS2 verification were not
changed. Evidence is not yet persisted with generation runs or automatically
sent to PS2; retrieval failures remain indistinguishable from empty results
where existing retriever implementations swallow exceptions.

### Stage 2 internal integration record

`apps/orchestrator/integration.py` builds a typed
`GenerationIntegrationRecord` for each generated `QuestionVariation`. A
`MasterAgent` orchestration creates one internal run UUID, while each candidate
uses its existing UUID. Records contain question, answer key, domain, learning
objective, retrieval query, candidate-owned retrieved evidence and explicit
provenance status. Candidate evidence is authoritative, so records do not rely
on shared `last_rag_context` state; separate candidates and runs retain
separate evidence lists.

The current `GenerationRunDB`/`QuestionVariationDB` schema cannot store this
record without a migration, and the repository creates its database run ID
after orchestration. Stage 2 therefore keeps records internal and does not
claim database persistence or database-ID linkage. Stage 3 must add the safe
persistence/linkage design. Public generation responses, prompts and PS2
behavior remain unchanged.

### Stage 3 one-candidate PS8 to PS2 verification

`apps/orchestrator/candidate_verification.py::CandidateVerificationService`
accepts one `GenerationIntegrationRecord` and calls the existing
`VerificationService` with that record's question, answer key, domain and an
explicit deep copy of its retrieved evidence. Passing the evidence explicitly,
including an empty list, prevents the verification service from silently
retrieving different passages. The result is an internal
`GenerationCandidateVerificationResult` containing the original generation
run ID, candidate ID, evidence count, verification report and one of the
explicit statuses `completed`, `missing_evidence` or `verification_failed`.

The generated answer key is passed as the candidate `answer`; it is not used as
`reference_answer`. Deterministic PS2 claim status remains authoritative, and
semantic NLI is forwarded only when explicitly enabled. Source metadata is
preserved in the candidate evidence records and the resulting verification
report when supplied, but no source metadata is invented. This stage is
internal and one-candidate only: it adds no public endpoint, automatic
all-candidate verification, database migration or persistence.

### Stage 4 durable generation-to-verification persistence

`apps/api/models.py` adds `GenerationIntegrationDB` and ordered
`GenerationEvidenceDB` tables. One integration row is unique per logical
`generation_run_id`/`candidate_id`; one candidate can retain multiple evidence
rows. The evidence table stores common source fields (chunk/document ID,
source, title, domain, page, section, heading hierarchy and similarity) and a
lossless `record_json` copy of the original Chroma/retriever record, so unknown
future metadata is not discarded. The integration row stores the answer key,
objective, retrieval query, provenance status, verification status/error,
verification run ID, optional semantic NLI JSON/status and evaluation metrics.

`apps/api/repository.py::GenerationIntegrationRepository` provides idempotent
save/retrieve/list operations and links a persisted PS2 `VerificationRunDB`
through `verification_run_id`. Re-saving identical content does not duplicate
evidence; conflicting content for the same run/candidate is rejected. The
existing `GenerationRepository.save_run` accepts internal integration records,
uses the stable MasterAgent run UUID when supplied, and saves selected
candidate IDs without changing `GenerationResponse`. `MasterAgent` exposes
all attached internal records for this persistence handoff, while
`CandidateVerificationService` persists a result only when an explicit
integration repository is supplied. It never automatically verifies all
candidates.

The only schema migration is the additive nullable `candidate_id` column on
`question_variations`; new integration/evidence tables are created by the
existing `Base.metadata.create_all` startup path. Existing generation and
verification rows remain readable, public API response schemas are unchanged,
and no PS2 semantics were changed. Durable retrieval is currently through the
internal repository; no public integration-history endpoint was added.

### Stage 5 end-to-end integration coverage

`tests/test_ps8_rag_ps2_e2e.py` exercises the actual `/api/v1/generate` route,
`MasterAgent`, `DefaultKnowledgeContextProvider`, mock-backed
`InMemoryKnowledgeRetriever`, `GenerationRepository`, and the existing PS2
`VerificationService`. It covers each of the five domains independently,
checks source/chunk/document/page/section metadata after reload and PS2
verification, then persists and reloads deterministic and mock NLI results.
The public generation response shape is asserted unchanged.

The suite covers empty retrieval, a raised retrieval failure, missing source
metadata, unsupported evidence, digit-based contradiction, unavailable and
failing NLI, verification/persistence failures, idempotent and conflicting
duplicate persistence, multiple candidates, and cross-run evidence isolation.
Multi-candidate coverage confirms a newly generated candidate remains
`not_verified` until the caller explicitly invokes the one-candidate service.
All provider behavior is mocked; this validates integration and provenance,
not model quality. The deterministic contradiction detector recognizes digit
values but did not detect the probed number-word conflict (“three” versus “4”);
that lexical limitation remains open. Retrievers that turn exceptions into
empty lists still report `empty_or_unavailable` because the retriever interface
does not preserve an error cause.

### Providers

packages/common/providers/interfaces.py defines LLMProvider, EmbeddingProvider and VectorStore. mock_provider.py supplies deterministic text, structured output, hash embeddings and in-memory search. local_provider.py and ollama_embedding_provider.py call Ollama. chroma_vector_store.py provides persistent Chroma storage.

packages/common/config.py reads LLM_PROVIDER, LOCAL_MODEL, LOCAL_BASE_URL, LLM_TIMEOUT, LLM_MAX_RETRIES, EMBEDDING_PROVIDER, EMBEDDING_MODEL, EMBEDDING_DIMENSION, DUPLICATE_THRESHOLD, EQUIVALENCE_TOLERANCE, MAX_REGENERATION_ATTEMPTS, LOG_LEVEL and DB_PATH.

## 5. API reference

All routes are mounted below /api/v1 by apps/api/main.py.

### Health and domains

| Method/path | Behavior |
|---|---|
| GET /api/v1/health | Provider/model statuses, version, phase and database status; local providers are probed |
| GET /api/v1/verification/health | Deterministic verification availability and retrieval flag |
| GET /api/v1/domains | Five DomainInfo records |

### Generation and assessment

POST /api/v1/generate accepts GenerationRequest:

~~~json
{
  "seed_question": "A car travels 300 m in 15 seconds. Calculate its velocity.",
  "domain": "Physics",
  "count": 5,
  "target_difficulty": 0.5
}
~~~

count is 1-60. Optional query question_type accepts quantitative, mcq, fill_blank, coding or descriptive. Empty seed/domain returns 400, invalid domain 422 and pipeline exceptions 500.

Response shape:

~~~json
{
  "variations": [{"question": "...", "answer_key": "...", "difficulty": 0.5}],
  "duplicate_rate": 0.05,
  "selection": {
    "selected": [],
    "excluded": [],
    "selected_count": 1,
    "shortfall": 0
  }
}
~~~

POST /api/v1/assessment accepts AssessmentRequest with domain, topic, total_questions 1-100, difficulty_distribution, question_types, learning_objective and bloom_level. It returns an assessment ID, counts, types and question rows. Invalid domain is 422.

### Review and exports

| Method/path | Behavior |
|---|---|
| GET /api/v1/reviews?status=... | Lists generation review records |
| PATCH /api/v1/reviews/{review_id}?status=... | Sets pending, approved or rejected; invalid status 422, missing item 404 |
| GET /api/v1/runs/{run_id}/export/json | JSON export of persisted variations; missing run 404 |
| GET /api/v1/runs/{run_id}/export/csv | CSV export; missing run 404 |
| GET /api/v1/runs/{run_id}/export/{format} | Other formats return 422 |

### Verification and evaluation

POST /api/v1/verify accepts non-empty question and answer, optional domain/evidence and top_k from 1 to 20:

~~~json
{
  "question": "What is current?",
  "answer": "Current is voltage divided by resistance.",
  "evidence": [
    {"id": "chunk-1", "metadata": {
      "source": "circuits.md",
      "section": "Ohm's law",
      "text": "Current is voltage divided by resistance."
    }}
  ]
}
~~~

The response contains a persisted ID, claims, flagged_claims, evidence_count, reliability, limitations and timestamp. Claims include status, score, reason, atomic metadata, contradiction records, citation result, source_status and evidence metadata.

POST /api/v1/evaluate accepts question, answer, optional reference_answer, evidence, optional reference_evidence and domain. It returns deterministic metrics, the verification report, explanations, limitations and persistence identifiers.

POST /api/v1/verification/consistency accepts 2-10 strings and returns sample_count, claim_agreement, agreements, disagreements and a truth limitation.

GET /api/v1/verification/{verification_id} returns a report or 404. GET /api/v1/verification/history?page=1&page_size=20 returns paginated reports; page is >=1 and page_size is 1-100.

GET /api/v1/verification/reviews is declared to list pending claims, but the dynamic GET /verification/{verification_id} route is registered before it. In the observed application, literal /verification/reviews is captured as an ID and returns 404. This is a known route-order bug.

PATCH /api/v1/verification/reviews/{claim_id} accepts decision approved, rejected or corrected plus optional notes. Invalid data is 422 and unknown claims are 404. GET /api/v1/verification/reviews/{claim_id}/history returns review history.

### Repairs

POST /api/v1/repairs accepts candidate_id, optional generation_job_id, original question/answer, failure information, repair strategy, optional repaired content, attempt_number >=1 and optional validation_result. GET /api/v1/repairs/{candidate_id} returns ordered repairs. Missing candidates return an empty array. The model has no uniqueness constraint for candidate/attempt pairs.

## 6. Database and persistence

apps/api/database.py creates SQLite using DB_PATH or data/amigo.db. SessionLocal is the session factory and get_db yields/closes sessions. dependencies.py runs Base.metadata.create_all and _run_migrations at import.

There is no Alembic/versioned migration system, downgrade path or migration history. Migrations are additive ALTER TABLE operations for known legacy columns.

| Model/table | Purpose | Relationship/index |
|---|---|---|
| GenerationRunDB / generation_runs | Generation request and telemetry | One-to-many QuestionVariationDB |
| QuestionVariationDB / question_variations | Accepted questions and answer keys | FK run_id |
| ReviewItemDB / review_items | Low-confidence generation review queue | Scores, status and metadata |
| VerificationRunDB / verification_runs | Original answer, aggregate reliability, metrics and timestamp | One-to-many claims; created-at index |
| VerificationClaimDB / verification_claims | Claim, status, score, reason, evidence JSON and current review fields | FK run_id with cascade; run index |
| VerificationReviewHistoryDB / verification_review_history | Append-only claim review decisions | FK claim_id with cascade; claim index |
| CandidateRepairDB / candidate_repairs | Original/repaired content, failure, strategy, attempt and validation JSON | Candidate/job indexes; no generation FK |

Evidence, metrics and repair validation are stored as JSON text. Current claim review fields are updated in place while review history is appended.

~~~mermaid
erDiagram
    GENERATION_RUNS ||--o{ QUESTION_VARIATIONS : contains
    VERIFICATION_RUNS ||--o{ VERIFICATION_CLAIMS : contains
    VERIFICATION_CLAIMS ||--o{ VERIFICATION_REVIEW_HISTORY : records
    GENERATION_RUNS { string id PK text seed_question string domain }
    QUESTION_VARIATIONS { string id PK string run_id FK text question text answer_key }
    REVIEW_ITEMS { string id PK text question_text string status float confidence_score }
    VERIFICATION_RUNS { string id PK text question text answer float reliability_score }
    VERIFICATION_CLAIMS { string id PK string run_id FK text claim string status float score }
    VERIFICATION_REVIEW_HISTORY { string id PK string claim_id FK string decision text notes }
    CANDIDATE_REPAIRS { string id PK string candidate_id int attempt_number text original_answer }
~~~

## 7. Frontend architecture

The frontend is React 19, TypeScript and Vite. Tailwind packages are present and App.tsx also uses local CSS. Navigation is local state with screen IDs dashboard, generate, assessments, review, verification, library, export and settings.

src/api/client.ts provides HTTP helpers; useApi.ts provides loading/error/reload behavior; endpoints.ts wraps health, domains, generation, reviews, exports, assessments, verification, evaluation and repairs; types.ts mirrors primary backend contracts.

Rendered screens include dashboard, generation, assessment builder, generation review queue, library, export center, settings/health and the basic verification form. API wrappers exist for verification history, verification decisions and repair history, but dedicated rendered screens for verification history, human review, evaluation dashboard, document intelligence, repair history and candidate-selection details were not found. No browser integration test suite was found. The production build passed, but complete browser workflow testing is unverified.

The frontend VerificationResponse type does not model all backend fields such as source_status and selection metadata.

## 8. Research traceability

Five GitHub repositories and two supporting concepts are identified:

1. OpenTest - https://github.com/felipepov/opentest
2. CoDiQ - https://github.com/ALEX-nlp/CoDiQ
3. SelfCheckGPT - https://github.com/potsawee/selfcheckgpt
4. RAGAS - https://github.com/vibrantlabsai/ragas
5. ML6 RAG Evaluation - https://github.com/ml6team/rag-evaluation
6. Benchmark dataset and evaluation pipeline (supporting concept, not a repository)
7. Evidence-quality measurement (supporting concept overlapping with RAGAS, not a repository)

| Source/concept | Research ideas | Exact AMYPO implementation | Supporting tests and relevant names | Status |
|---|---|---|---|---|
| OpenTest | Document ingestion, topic/focus detection, source-grounded generation, teacher review and source-passage traceability | `packages/common/rag_modules/document_loader.py`, `chunker.py`, `concepts.py`, `knowledge_base_indexer.py`, `packages/common/rag.py`, `apps/api/routes.py`, verification evidence modules | `tests/test_generator.py::test_learning_objective_analyzer`; `tests/test_phase3_agentic.py::test_seed_analyzer`, `test_rag_knowledge_context`; `tests/test_domain_rag_retrieval.py::test_context_provider_uses_requested_domain`, `test_retrieval_returns_only_requested_domain`; `tests/test_verification.py::test_matching_evidence_is_traceable`, `test_human_review_decision_is_audited` | Partial |
| CoDiQ | Controllable difficult generation, progressive difficulty, solvability, hybrid ranking and six difficulty-enhancement strategies | `apps/generator/planner.py`, `blueprint.py`, `variation.py`, `solver.py`, evaluator validators, `ranking.py`, `diversity.py`, `selection.py` | `tests/test_phase3_agentic.py::test_variation_planner`, `test_all_domains_produce_60_variations`, `test_all_domains_questions_are_unique`; `tests/test_solver_verification.py::TestSolverVerification::test_all_150_blueprints_solve_without_error`; `tests/test_evaluator.py::test_difficulty_analyzer`, `test_difficulty_equivalence_validator`; `tests/test_semantic_preservation.py::test_case_e_near_duplicate_detection` | Partial |
| SelfCheckGPT | Sample consistency; optional local NLI; BERTScore, QA/MQAG, n-gram and LLM-prompt approaches remain separate concepts | `apps/verification/consistency.py`, `nli_provider.py`, `claim_extractor.py`, `contradiction_detector.py`, `service.py`, `apps/api/routes.py` | `tests/test_verification.py::test_independent_consistency_separates_agreement_from_truth`; `tests/test_semantic_consistency.py::test_semantic_entailment_contradiction_and_neutral_are_distinct`, `test_multiple_samples_use_majority_threshold_and_preserve_outcomes`, `test_verification_adds_semantic_results_without_replacing_deterministic_status` | Partial; optional NLI subset with deterministic fallback, no real-model inference recorded |
| RAGAS | Faithfulness, correctness, context precision/recall, relevance, test-data generation and feedback loops | `apps/verification/evaluation.py`, `apps/api/routes.py`, `benchmark.py`, `data/verification_benchmark.json` | `tests/test_verification.py::test_evaluate_returns_explicit_metrics`, `test_evaluation_uses_numeric_tolerance_and_reference_context`; no dedicated RAGAS-equivalence test | Partial; labels are not validated RAGAS equivalents |
| ML6 RAG Evaluation | Hit Rate@K, MRR@K and NDCG@K retrieval metrics | `apps/verification/retrieval_metrics.py`, `apps/verification/retrieval_benchmark.py`, `data/retrieval_benchmark.json` | `tests/test_retrieval_metrics.py::test_hit_rate_at_k_with_and_without_relevant_results`, `test_mrr_uses_first_relevant_rank_within_k`, `test_ndcg_uses_graded_gain_and_ideal_ranking`, `test_runner_aggregates_per_domain_and_preserves_domain_filter` | Partial overall; independent metrics are complete, but the benchmark is small and mock-embedding-backed |
| Benchmark dataset/evaluation pipeline | Reproducible labeled data, benchmark reports and regression tests | `data/verification_benchmark.json`, `apps/verification/benchmark.py`, `data/retrieval_benchmark.json`, `apps/verification/retrieval_benchmark.py` | `tests/test_verification.py::test_empty_evidence_is_unsupported`; `tests/test_retrieval_metrics.py::test_malformed_benchmark_data_is_rejected`, `test_repository_benchmark_dataset_loads_with_five_domain_queries` | Partial; ranked retrieval metrics exist, but provenance and dataset scale remain limited |
| Evidence-quality measurement | Whether retrieved passages support generated claims, overlapping with RAGAS | `apps/verification/evidence_matcher.py`, `contradiction_detector.py`, `citation_validator.py`, `source_registry.py`, `reliability_scorer.py` | `tests/test_verification.py::test_matching_evidence_is_traceable`, `test_empty_or_malformed_passages_are_not_evidence`, `test_invalid_citation_is_explicit`, `test_evaluate_returns_explicit_metrics` | Partial; lexical/deterministic support is not semantic entailment |

The research inventory is aligned with the five repositories and two supporting
concepts identified in the current project documentation. No other repository
names are inferred. The detailed source-to-test matrix is in
`docs/RESEARCH_IMPLEMENTATION_TRACEABILITY.md`.

### CoDiQ six-strategy detail

AMYPO has related parameter/constraint variation and formula-aware solving, but
does not claim a complete implementation of all six CoDiQ strategies:

| Strategy | Status |
|---|---|
| Dimensionality/constraints | Partial |
| Mathematical abstraction | Partial |
| Inverse/constructive reasoning | Missing |
| State explosion | Missing |
| Theorem disguise | Missing |
| Edge-case/rigor | Partial; not demonstrated as the named strategy |

### ML6 retrieval metric detail

Hit Rate@K, Mean Reciprocal Rank (MRR@K) and Normalized Discounted Cumulative
Gain (NDCG@K) are implemented in `apps/verification/retrieval_metrics.py` and
covered by `tests/test_retrieval_metrics.py`. The benchmark runner uses the
existing domain-aware retriever and reports aggregate and per-domain values.
The measured local run used Chroma with AMYPO's deterministic mock embedding
provider; it is not a real-model retrieval result and is not an ML6 framework
equivalence claim.

### SelfCheckGPT semantic subset detail

`apps/verification/nli_provider.py` provides a lazy, optional Transformers NLI
provider with `local_files_only=True` by default. It never loads weights during
ordinary startup. `apps/verification/consistency.py` adds claim-level semantic
comparison and majority-threshold aggregation (default threshold `0.5`) for
independently supplied samples or evidence passages. `FallbackNLIProvider`
uses `DeterministicNLIProvider` only when explicitly allowed, and every result
identifies its provider and limitations. Semantic agreement is additive: the
existing deterministic PS2 status remains authoritative and no claim is
approved or rejected solely because samples agree.

This milestone does not implement BERTScore, QA/MQAG, n-gram SelfCheck, an
independent LLM-prompt SelfCheck workflow, or calibrated truth probabilities.

The fixed local NLI benchmark is `data/nli_benchmark.json` with 36 examples
(12 per label) across all five AMYPO domains. `apps/verification/nli_benchmark.py`
reports accuracy, macro precision/recall/F1, a confusion matrix, per-example
scores and latency. The actual local-only run used model revision
`fa2804872c3b4bd748f38c0185cc85775361e735`: accuracy `0.75`, macro precision
`0.780556`, macro recall `0.75`, macro F1 `0.742424`, average inference latency
`79.521 ms`, and 9 incorrect predictions. These scores are not calibrated
factual probabilities and no threshold was tuned on the benchmark.

The benchmark audit preserved `data/nli_benchmark.json` as the v1 baseline and
found one material ambiguity: `edu-con-05` treats “binary search always has
O(n squared) time complexity” as a contradiction to `O(log n)`. Since Big-O is
an upper-bound relation, that wording is not strictly contradictory. The
separately versioned `data/nli_benchmark_v2.json` changes only that hypothesis
to an explicit quadratic-growth statement and keeps the contradiction label.
The loader accepts both versions, while the recorded 75% result remains the
uncorrected v1 run. Other labels are defensible, but several neutral examples
depend on uncontrolled classroom or real-world context; this is a smoke
benchmark, not a calibrated educational NLI evaluation.

The targeted reliability follow-up added strict Transformers `id2label`
validation: only the three recognized NLI labels are accepted, and malformed
or unknown mappings produce an explicit provider configuration error rather
than silently becoming neutral. The evaluator now preserves successful rows
when individual inference calls fail, records `failed_examples`, reports
`total_count`, `evaluated_count`, `failed_count` and `complete`/`partial`/`failed`
status, and excludes failures from metrics. It exposes `macro_precision` and
`macro_recall` while retaining legacy `precision` and `recall` aliases. No
thresholds or baseline labels were changed, and no new accuracy claim was made.

## 9. Testing and confirmed results

Confirmed during the release audit on 2026-12-19. The full-suite result used a fresh temporary SQLite database.

| Area | Command/check | Result |
|---|---|---|
| Full backend suite | .venv/Scripts/python.exe -m pytest -q with fresh DB_PATH | 326 passed, 1 failed, 2 skipped in 276.88s; only Mathematics 51/60 failed |
| Current full regression after SelfCheck semantic consistency | .venv/Scripts/python.exe -m pytest -q with fresh temporary DB_PATH | 330 passed, 1 failed, 25 skipped in 46.82s; only Mathematics 51/60 failed |
| SelfCheck semantic consistency tests | .venv/Scripts/python.exe -m pytest tests/test_semantic_consistency.py -q | 10 passed in 2.04s |
| NLI benchmark evaluator tests (pre-audit baseline) | .venv/Scripts/python.exe -m pytest tests/test_nli_benchmark.py -q | 7 passed in 3.55s |
| NLI benchmark audit regression | .venv/Scripts/python.exe -m pytest tests/test_nli_benchmark.py tests/test_semantic_consistency.py tests/test_verification.py -q | 35 passed in 11.35s; includes v2 shape/label-preservation check |
| NLI reliability improvements | .venv/Scripts/python.exe -m pytest tests/test_nli_benchmark.py tests/test_semantic_consistency.py tests/test_verification.py -q | 42 passed in 25.02s; strict mappings, partial/complete failures, macro aliases and PS2 regression |
| Cached local NLI benchmark | AMYPO_NLI_LOCAL_FILES_ONLY=1; `run_nli_benchmark('data/nli_benchmark.json')` | 36 examples; accuracy 0.75, macro precision 0.780556, macro recall 0.75, macro F1 0.742424; average inference 79.521 ms; 9 incorrect |
| ML6 retrieval benchmark | .venv/Scripts/python.exe -c "from apps.verification.retrieval_benchmark import run_retrieval_benchmark; ..." | Completed against the configured Chroma path with deterministic mock embeddings; 5 queries, K=1/3/5; aggregate Hit Rate=0.4/0.6/1.0, MRR=0.4/0.5/0.59, NDCG=0.4/0.5262/0.6897 |
| PS2/repair tests | pytest tests/test_verification.py -q with fresh DB | 17 passed in 1.51s |
| Orchestrator regressions | pytest tests/test_orchestrator.py tests/test_phase3_agentic.py::test_master_agent_execution -q | 2 passed |
| Stage 1 provenance and compatibility | .venv/Scripts/python.exe -m pytest tests/test_rag_provenance.py tests/test_domain_rag_retrieval.py tests/test_generator.py -q | 14 passed in 2.15s |
| Stage 1 MasterAgent/RAG smoke tests | .venv/Scripts/python.exe -m pytest tests/test_phase3_agentic.py -k "test_rag_knowledge_context or test_master_agent_execution or test_json_export_schema" -q | 3 passed, 13 deselected in 0.52s |
| Stage 2 integration-record tests | .venv/Scripts/python.exe -m pytest tests/test_generation_integration.py tests/test_rag_provenance.py tests/test_domain_rag_retrieval.py tests/test_generator.py tests/test_phase3_agentic.py -k "not all_domains_produce_60_variations and not all_domains_questions_are_unique and not duplicate_rate_below_threshold and not bulk_export_csv_and_json and not csv_export_contains_correct_rows" -q | 28 passed, 9 deselected in 4.11s |
| Stage 2 generation regression | .venv/Scripts/python.exe -m pytest tests/test_orchestrator.py tests/test_phase3_agentic.py -q | 16 passed, 1 failed; known Mathematics 51/60 shortfall, unchanged |
| Stage 4 durable persistence | .venv/Scripts/python.exe -m pytest tests/test_generation_persistence.py tests/test_candidate_verification.py tests/test_generation_integration.py tests/test_rag_provenance.py tests/test_verification.py tests/test_semantic_consistency.py -q with isolated DB_PATH | 55 passed in 26.15s |
| Stage 4 final full regression | .venv/Scripts/python.exe -m pytest -q with fresh temporary DB_PATH | 374 passed, 1 failed, 25 skipped in 82.10s; only the known Mathematics 51/60 generation test failed |
| Stage 5 E2E and focused regressions | .venv/Scripts/python.exe -m pytest tests/test_ps8_rag_ps2_e2e.py tests/test_generation_persistence.py tests/test_rag_provenance.py tests/test_generation_integration.py tests/test_candidate_verification.py tests/test_verification.py tests/test_semantic_consistency.py tests/test_generator.py tests/test_orchestrator.py -q with isolated DB_PATH | 75 passed in 14.33s |
| Stage 5 full backend suite | .venv/Scripts/python.exe -m pytest -q with fresh temporary DB_PATH | 389 passed, 1 failed, 25 skipped in 57.46s; sole failure is the known Mathematics 51/60 generation test |
| Frontend build | From FRONTEND: npm.cmd run build | Passed; Vite 8.4.0, 21 modules |
| Python syntax | py_compile over apps and packages | Passed for 67 files |
| Whitespace | git diff --check | Passed; only LF/CRLF warnings |
| Environment | Version commands | Python 3.12.6, pip 26.3.1, pytest 9.2.0 |
| Docker | docker --version | Blocked; Docker unavailable |

The first full run against data/amigo.db reported 325 passed, 2 failed and 2 skipped because old repair rows polluted a fixed candidate ID. The fresh-DB result is the authoritative isolated result.

Reproduce Mathematics with:

~~~powershell
.\.venv\Scripts\python.exe -m pytest tests/test_phase3_agentic.py -k Mathematics -vv
~~~

That run reported requested 60, generated 192, accepted 51, rejected 141 and duplicate_rate 0.7344. No claim is made that 60/60 is achieved. Stored benchmark artifacts are not proof of a new real-model benchmark. Ollama tests require Ollama and its models and are not equivalent to mock-backed tests.

## 10. Known limitations and technical debt

| Limitation | Current behavior | Files | Next action |
|---|---|---|---|
| Mathematics shortfall | 51/60 after bounded retries; structural repetition remains | apps/generator/planner.py, blueprint.py, variation.py, orchestrators | Instrument strategy/variable coverage and redesign Mathematics planning before changing thresholds |
| Source registry scope | Evidence-derived, not a durable indexed authority | source_registry.py, service.py, citation_validator.py | Introduce shared registry and stale-source integration tests |
| Semantic entailment | Lexical overlap and deterministic contradiction signals only | evidence_matcher.py, contradiction_detector.py, evaluation.py | Add local semantic entailment with deterministic fallback |
| Reliability calibration | Scores/confidence/hallucination are heuristics | reliability_scorer.py | Validate against labeled data before probabilistic interpretation |
| Verification review-list route | GET /verification/reviews returns 404 because dynamic route shadows it | apps/api/routes.py | Register static routes first and add a regression test |
| Frontend completeness | New wrappers lack dedicated history/evaluation/document/repair/selection screens | FRONTEND/src/App.tsx and src/api | Add screens and browser tests |
| Document API | DOCX/chunking/concepts are modules only | packages/common/rag_modules, routes.py | Define ingestion persistence/security before adding route |
| Diversity semantics | SequenceMatcher thresholds are not calibrated semantic diversity | apps/generator/diversity.py, selection.py | Add labeled diversity evaluation |
| Repair isolation | Shared DB can accumulate fixed candidate IDs | tests/test_verification.py, database.py | Use per-test DB fixtures or unique IDs |
| Real-model benchmark | Ollama support exists but no independently confirmed run is recorded | tests/test_ollama_*.py, benchmark artifacts | Record provider, model, hardware, duration, acceptance and rejection breakdown |
| Semantic NLI model availability | Cached `cross-encoder/nli-deberta-v3-small` was validated offline; benchmark accuracy was 0.75 with 9/36 incorrect predictions | apps/verification/nli_provider.py, apps/verification/nli_benchmark.py, data/nli_benchmark.json | Expand and independently validate the labeled set before interpreting model performance |
| Docker runtime | Static files exist; runtime unavailable | Dockerfile, docker-compose.yml | Run compose, health checks and tests on a Docker host |
| Research traceability | Five repositories and two supporting concepts are documented; ML6-inspired metrics are implemented with a small mock-backed benchmark | docs/RESEARCH_IMPLEMENTATION_TRACEABILITY.md, apps/verification/retrieval_metrics.py, apps/verification/retrieval_benchmark.py | Expand labeled retrieval coverage and capture provider/model provenance before interpreting performance |

## 11. Setup and execution guide

### Python

Observed version: Python 3.12.6.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
~~~

pyproject.toml is authoritative. It declares FastAPI, Uvicorn, Pydantic, SQLAlchemy, NumPy, HTTPX and ChromaDB, with pytest and pytest-asyncio in the dev extra. No requirements.txt was found.

### Mock backend

~~~powershell
$env:LLM_PROVIDER = "mock"
$env:EMBEDDING_PROVIDER = "mock"
.\.venv\Scripts\uvicorn.exe apps.api.main:app --host 0.0.0.0 --port 8000 --reload
~~~

The database defaults to data/amigo.db. For isolated tests, set DB_PATH to a separate scratch SQLite path.

### Frontend

~~~powershell
cd FRONTEND
npm install
npm run dev
~~~

Vite defaults to port 5173 and the backend to port 8000. Production build:

~~~powershell
cd FRONTEND
npm.cmd run build
~~~

### Ollama

~~~powershell
ollama serve
ollama pull qwen3:4b
ollama pull nomic-embed-text
.\start.ps1 -Mode local
~~~

Local mode requires LLM_PROVIDER=local and EMBEDDING_PROVIDER=ollama. The dependency factory rejects mock embeddings combined with local generation.

### Launcher caveat

start.ps1 opens backend and frontend PowerShell windows. Its frontend command currently uses $root\frontend while the repository directory is FRONTEND; verify that path before relying on it. Direct backend startup plus npm from FRONTEND is the reliable fallback.

### Tests and benchmark

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest tests/test_verification.py -v
.\.venv\Scripts\python.exe -m pytest tests/test_orchestrator.py -v
.\test_all_endpoints.ps1
~~~

The endpoint script requires a running backend. Benchmark command:

~~~powershell
.\.venv\Scripts\python.exe -c "from apps.verification.benchmark import run_benchmark; import json; print(json.dumps(run_benchmark('data/verification_benchmark.json'), indent=2))"
~~~

Record dataset, provider, model, command and output for benchmark claims. Do not treat mock results as real-model results.

### Docker

~~~powershell
docker compose up --build
docker compose exec api python -m pytest -q
~~~

Compose defaults to mock providers, mounts ./data at /app/data, sets DB_PATH=/app/data/amigo.db, exposes port 8000 and checks /api/v1/health. Runtime has not been validated on the observed host.

## 12. Instructions for Future AI Coding Agents

1. Inspect existing code and git status before changing anything.
2. Preserve the existing architecture and provider interfaces.
3. Avoid duplicate implementations under similar filenames.
4. Preserve backward-compatible API fields.
5. Never weaken validation merely to pass a count test.
6. Never fabricate benchmark results, source credibility, diversity or model availability.
7. Distinguish mock-backed results from real-model results.
8. Run focused tests after each scoped change.
9. Run the full regression suite before declaring completion.
10. Preserve all uncommitted user changes.
11. Never switch branches or modify main without permission.
12. Never commit or push without permission.
13. Update MEMORY.md when architecture, API, database or workflow behavior changes.
14. Maintain requirement-to-code-to-test traceability.
15. Explain limitations honestly and record blocked checks.

The branch above is an observation, not a permanent assumption. Always check the current branch.

## 13. Requirements traceability matrix

Complete means implemented and tested within the stated scope. Partial means the concept exists with important limitations. Missing means no implementation was found. Unverified means evidence is insufficient.

| Requirement | Source | Implementation/files | Evidence | Status | Limitation |
|---|---|---|---|---|---|
| Atomic claim extraction | PS2/SelfCheckGPT | claim_extractor.py | Verification tests | Partial | Regex/conservative split |
| Numeric/unit metadata | PS2 | claim_extractor.py | Atomic claim test | Partial | Limited normalization |
| Evidence matching | PS2 | evidence_matcher.py, service.py | Matching tests | Partial | No entailment |
| Contradictions | PS2/SelfCheckGPT | contradiction_detector.py | Numeric test | Partial | Limited unit/comparison logic |
| Empty evidence | PS2 | service.py | Empty/malformed tests | Complete in heuristic scope | Default API has no retriever |
| Citation validation | PS2 | citation_validator.py | Invalid citation test | Partial | Supplied evidence only |
| Source freshness | PS2 | source_registry.py, service.py | Direct probes | Partial | Not durable/global |
| Reliability | PS2 | reliability_scorer.py | Verification/evaluation tests | Partial | Uncalibrated |
| Consistency | PS2/SelfCheckGPT | consistency.py and route | Consistency test | Partial | Agreement is not truth |
| Human review | PS2 | models.py, repository.py, routes.py | Review tests | Partial | Review-list route shadowed |
| Evaluation metrics | PS2/RAGAS | evaluation.py, routes.py | Evaluation tests | Partial | Not validated RAGAS |
| Verification persistence | PS2 | models.py, repository.py, database.py | 17 focused tests | Complete in schema scope | JSON fields/additive migrations |
| Five domains | PS8 | routes.py, schemas/models.py | API tests | Complete | Fixed list |
| Seed/objective analysis | PS8 | parser.py, objective.py, seed_analyzer.py | Generator tests | Partial | Provider-dependent |
| Variation planning | PS8/CoDiQ | planner.py, blueprint.py | Planner tests | Partial | Mathematics repetition |
| Formula answers | PS8 | solver.py, answer.py | Solver tests | Complete for supported formulas | Not general symbolic solving |
| Assessment formats | PS8 | assessment.py, question_type_generator.py | Assessment tests | Complete in supported formats | Basic integration |
| Difficulty equivalence | PS8 | difficulty.py | Evaluator tests | Partial | Heuristic |
| Duplicate detection | PS8/CoDiQ | duplicate.py | Duplicate/generator tests | Partial | Threshold calibration |
| Diversity classification | PS8/CoDiQ | diversity.py | Generation evidence | Partial | Not calibrated semantic diversity |
| Candidate ranking | PS8 | ranking.py, both orchestrators | Smoke/regression tests | Partial | Some metrics simplified |
| Final selection | PS8 | selection.py, agent.py, pipeline.py | Orchestrator smoke check | Partial | No global optimization |
| Self-correction | PS8 | planner.py, orchestrators | Generation tests | Partial | Limited persisted diagnostics |
| Up to 60 | PS8 | schemas/models.py, orchestrators | Full suite | Partial | Mathematics is 51/60 |
| DOCX ingestion | OpenTest | document_loader.py | Loader tests | Partial | No HTTP ingestion |
| Heading chunking | OpenTest | chunker.py | Chunker tests | Partial | Broader table/formula tests needed |
| Concept extraction | OpenTest | concepts.py | Module inspection | Unverified | Not public/integrated |
| RAG grounding | OpenTest | knowledge_base_indexer.py, rag.py | RAG tests | Partial | Source authority gap |
| ML6 Hit Rate | ML6 RAG Evaluation | retrieval_metrics.py, retrieval_benchmark.py | test_hit_rate_at_k_with_and_without_relevant_results | Complete in metric scope | End-to-end result is mock-embedding-backed |
| ML6 MRR | ML6 RAG Evaluation | retrieval_metrics.py, retrieval_benchmark.py | test_mrr_uses_first_relevant_rank_within_k | Complete in metric scope | End-to-end result is mock-embedding-backed |
| ML6 NDCG | ML6 RAG Evaluation | retrieval_metrics.py, retrieval_benchmark.py | test_ndcg_uses_graded_gain_and_ideal_ranking | Complete in metric scope | Small graded-label dataset |
| Benchmark dataset/pipeline | Supporting concept | retrieval_benchmark.py and data/retrieval_benchmark.json | test_runner_aggregates_per_domain_and_preserves_domain_filter, test_malformed_benchmark_data_is_rejected | Partial | Provider/model provenance not yet captured |
| Evidence-quality measurement | Supporting concept/RAGAS | evidence_matcher.py, contradiction_detector.py, citation_validator.py, source_registry.py | Verification tests | Partial | Lexical/heuristic support is not entailment |

## 14. Quick operational checklist

1. Confirm branch and inspect all uncommitted changes.
2. Use Python 3.12 and start mock mode first.
3. Verify /api/v1/health.
4. Run focused generation and tests/test_verification.py.
5. For generation changes, run the Mathematics reproduction and inspect rejection reasons before changing thresholds.
6. For verification changes, test empty evidence, numeric contradiction, citation mismatch, source status and persisted history.
7. Treat GET /api/v1/verification/reviews as a known route-order bug until fixed and regression-tested.
8. Run frontend build from FRONTEND, not repository root.
9. Run the full suite with isolated DB_PATH when testing persistence.
10. Update this document and traceability docs when status changes.

## 15. Consistency notes

- Endpoint names were checked against apps/api/routes.py.
- Database names and relationships were checked against apps/api/models.py.
- Provider/setup commands were checked against pyproject.toml, .env.example, start.ps1, Dockerfile and docker-compose.yml.
- Frontend screen IDs were checked against FRONTEND/src/App.tsx.
- Test totals are labelled as confirmed audit results or historical results.
- Mermaid diagrams use standard flowchart and erDiagram syntax.
- This file is the only file intentionally created by the memory-document task.

## 16. Stage 6 full-system evaluation baseline

The versioned evaluation dataset is `data/system_evaluation_v1.json`
(`amypo-ps8-rag-ps2-system-v1`, version 1): five examples, one per AMYPO
domain, with learning objective, seed, question characteristics, reference
answer, required evidence/source metadata, and expected PS2 outcome. The
reference answer is used only after generation for scoring, never passed into
generation or verification. Every expected label is currently `supported`, so
this is an integration smoke baseline, not a balanced quality benchmark.

`apps/verification/system_evaluation.py` composes the existing answer/context
metrics from `apps/verification/evaluation.py` with Hit Rate/MRR/NDCG from
`apps/verification/retrieval_metrics.py`; it records per-domain/per-example
results, stage failures, persistence linkage, provider/model configuration,
and latency. The mock-controlled baseline completed all 5 workflows: 100%
generation, acceptance, answer-key correctness, objective/difficulty
compliance, retrieval coverage/ranking, supported PS2 claims, source validity,
and provenance/persistence checks. Question-characteristic compliance was
0.8 (Physics and Electrical Engineering each scored 0.5 and remain reported).
Citation validity was unavailable because no example answer cited a source.
The mock NLI agreed with deterministic PS2 on 5/5 claims; this is not evidence
of factual truth. See `docs/SYSTEM_EVALUATION_BASELINE.md` for all per-domain
results, local-model outputs, timings, exact test names, and limitations.

An opt-in offline integration run exercised cached
`cross-encoder/nli-deberta-v3-small` through CandidateVerificationService on
the same five mock-generated/RAG cases. Local NLI was available 5/5, agreed
with deterministic PS2 5/5, and failed 0/5. The model's config reported
`id2label={0: contradiction, 1: entailment, 2: neutral}`; all five outputs were
entailment. Its immutable commit revision was not exposed by the cached config
and remains unknown. Returned NLI scores are uncalibrated. This was a hybrid
mock-generation/mock-retrieval plus real local-NLI run, not a full local-model
PS8 evaluation.

The full backend suite, run with a temporary isolated DB_PATH, finished with
**398 passed, 1 failed, 26 skipped**. The single failure remains the known
Mathematics 60-variation case: **51/60 accepted, 192 generated, 141 rejected**.
The focused integration/provenance/PS2/persistence group finished with **69
passed, 1 skipped**; the opt-in cached local NLI test separately finished with
**1 passed**. A numeric contradiction regression now recognizes number words
against digits (`four` versus `3`) and avoids flagging equivalent values
(`three` versus `3`). Built-in RAG retrievers now retain error status separately
from successful empty results through `retrieve_with_status`; list-only
third-party retrievers that swallow their errors remain ambiguous. A flaky
generation-persistence test was corrected to assert candidate/evidence links
without assuming UUID tie-break ordering. Details and
reproduction commands are in `docs/SYSTEM_EVALUATION_BASELINE.md`.

Historical test totals in earlier sections are retained as historical results;
the Stage 6 totals above are the latest executed run for this change.

