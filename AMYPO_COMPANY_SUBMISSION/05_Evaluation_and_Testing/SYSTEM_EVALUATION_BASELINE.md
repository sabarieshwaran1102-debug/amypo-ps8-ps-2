# AMYPO PS8–RAG–PS2 System Evaluation Baseline

Evaluation dataset: `data/system_evaluation_v1.json` (`amypo-ps8-rag-ps2-system-v1`).
This report records execution on 2026-12-19. The dataset is fixed and versioned;
the runner does not tune thresholds or generation settings against its examples.

## Dataset

The baseline contains five examples, one each for Mathematics, Physics,
Electrical Engineering, Chemistry, and Computer Science. Every example defines
a learning objective, seed content, target difficulty, literal question
characteristics, reference answer, expected evidence chunk/source/metadata, and
expected PS2 outcome. All five expected outcomes are `supported`.

The reference answers are evaluation labels only. The runner passes the seed
and target difficulty to generation, uses the candidate's associated retrieved
evidence for PS2, and compares the answer key with the reference afterward.
It never supplies the reference answer to generation or candidate
verification.

## Mock-provider end-to-end baseline

The measured full workflow uses AMYPO's `MasterAgent`, in-memory RAG and
SQLAlchemy repositories with mock embeddings, a controlled candidate
generator, an isolated SQLite database, and a mock NLI provider. It validates
the integration and persistence path; it does not measure production LLM
generation quality.

| Metric | Overall result |
|---|---:|
| Generation success / complete workflow | 5/5 (1.0 / 1.0) |
| Candidate acceptance | 5/5 (1.0) |
| Answer-key correctness | 1.0 |
| Question-characteristic compliance | 0.8 |
| Learning-objective heuristic compliance | 1.0 |
| Difficulty-equivalence compliance | 1.0 |
| Answer relevance heuristic | 0.6081 |
| Evidence coverage | 1.0 |
| Context precision / recall heuristics | 1.0 / 1.0 |
| Hit Rate, MRR, NDCG | 1.0 at each of K=1, 3, and 5 |
| PS2 claims | 5 supported; 0 contradicted; 0 unsupported; 0 insufficient-evidence |
| PS2 source validity | 5/5 (1.0) |
| Citation validity | Unavailable: none of the five answer keys supplied a citation |
| PS2 reliability heuristic | Mean score 0.85; not a calibrated probability |
| Mock NLI availability / deterministic agreement / failure | 5/5 / 5/5 / 0/5 |
| Candidate-run linkage / evidence preservation / verification linkage | 1.0 / 1.0 / 1.0 |
| Required source-metadata completeness / persistence success | 1.0 / 1.0 |

Per-domain mock results:

| Domain | Gen./acceptance | Answer key | Answer relevance heuristic | Question characteristics | Objective / difficulty | Coverage / context precision / recall | Hit Rate@1 / MRR@1 / NDCG@1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mathematics | 1.0 / 1.0 | 1.0 | 0.8571 | 1.0 | 1.0 / 1.0 | 1.0 / 1.0 / 1.0 | 1.0 / 1.0 / 1.0 |
| Physics | 1.0 / 1.0 | 1.0 | 0.5 | 0.5 | 1.0 / 1.0 | 1.0 / 1.0 / 1.0 | 1.0 / 1.0 / 1.0 |
| Electrical Engineering | 1.0 / 1.0 | 1.0 | 0.3333 | 0.5 | 1.0 / 1.0 | 1.0 / 1.0 / 1.0 | 1.0 / 1.0 / 1.0 |
| Chemistry | 1.0 / 1.0 | 1.0 | 0.6 | 1.0 | 1.0 / 1.0 | 1.0 / 1.0 / 1.0 | 1.0 / 1.0 / 1.0 |
| Computer Science | 1.0 / 1.0 | 1.0 | 0.75 | 1.0 | 1.0 / 1.0 | 1.0 / 1.0 / 1.0 | 1.0 / 1.0 / 1.0 |

Per-domain PS2 supported rate was 1.0, contradicted/unsupported rates were
0.0, source validity was 1.0, and heuristic reliability was 0.85. Mock NLI
availability/agreement was 1.0 and failure rate 0.0. Candidate linkage,
evidence preservation, source metadata completeness, verification linkage, and
persistence success were all 1.0 in each domain. Citation validity was
unavailable in every domain because no answer contained citations.

Physics and Electrical Engineering miss one literal expected question
characteristic each. These misses are retained as measured; the expected
requirements were not relaxed to match the controlled generator. All other
listed per-domain values are based on one example and should not be read as
population estimates.

One observed mock-run mean latency sample (milliseconds): end to end 21.050;
generation pipeline 1.786; PS8 work excluding timed RAG context 1.479; RAG
context 0.307; generation persistence 7.948; deterministic PS2 verification
0.296; mock NLI provider calls 0.008; verification persistence 6.795. Per-domain
`end-to-end / PS8 / RAG / PS2` means were Mathematics
`39.117/2.464/0.284/0.823`, Physics `16.254/1.210/0.261/0.166`, Electrical
Engineering `16.504/1.306/0.317/0.159`, Chemistry `16.553/1.094/0.277/0.174`,
and Computer Science `16.824/1.322/0.394/0.158`. These small in-process
timings include test-fixture and SQLite overhead and are not production
throughput claims.

## Real local NLI result (hybrid workflow)

The same five candidate claims and their retrieved evidence were sent through
AMYPO's actual `TransformersNLIProvider` with cached weights and
`local_files_only=true`. Generation, embeddings, and retrieval remained
controlled mocks. This is a real local-model NLI result inside the PS2 path,
not a real-model PS8 or production-RAG evaluation.

| Item | Result |
|---|---|
| Model | `cross-encoder/nli-deberta-v3-small` |
| Immutable model revision | Unavailable; Transformers config `_commit_hash` was `null` and the provider exposes no revision field |
| Model label mapping | `0=contradiction`, `1=entailment`, `2=neutral` (read from model `id2label`) |
| Loading mode | Local cache only; no download attempted |
| Environment | Python 3.12.6, PyTorch 2.16.0, Transformers 5.27.1 |
| Hardware | Windows 11; Intel CPU, 8 logical CPUs; inference device CPU |
| First model load | 5,582.778 ms |
| Warm provider-call latency | Mean 65.100 ms; p50 63.944 ms; p95 69.899 ms over 5 calls |
| NLI availability / failure | 5/5 available; 0/5 failed |
| Agreement with deterministic PS2 labels | 5/5 (1.0) |

| Domain | Actual NLI label | Returned model score |
|---|---|---:|
| Mathematics | Entailment | 0.979336 |
| Physics | Entailment | 0.971461 |
| Electrical Engineering | Entailment | 0.992465 |
| Chemistry | Entailment | 0.983213 |
| Computer Science | Entailment | 0.964369 |

The returned scores are uncalibrated model outputs. Neither NLI entailment nor
agreement with deterministic PS2 is evidence of factual truth by itself; the
deterministic PS2 status remains authoritative.

## Retrieval and contradiction handling

Built-in retrievers now expose `retrieve_with_status()` to the context layer.
The persisted internal record distinguishes successful zero-result retrieval
(`empty`) from a caught embedding/vector-store exception (`failed`) and retains
the exception description. The legacy list-returning `retrieve()` signature
remains compatible. A third-party list-only retriever that internally swallows
an exception is still ambiguous (`empty_or_unavailable`); the evaluator marks
ranking/context metrics unavailable for that state. Successful empty
retrieval, by contrast, receives zero retrieval scores.

Deterministic numeric contradiction checks now normalize common English
cardinal number words before comparing values, so `three` and `3` agree while
`four` and `3` conflict. This is not general unit conversion or mathematical
equivalence reasoning.

## Reproduction

From PowerShell, use Python 3.12 in the project virtual environment. The
temporary `DB_PATH` keeps import-time API database initialization out of the
workspace database.

~~~powershell
$env:DB_PATH = Join-Path $env:TEMP ("amypo-system-eval-" + [guid]::NewGuid().ToString("N") + ".db")
.\.venv\Scripts\python.exe -m pytest tests/test_system_evaluation.py::test_fixed_dataset_runs_through_mocked_generation_rag_ps2_and_persistence -q -s
~~~

To run the opt-in cached local NLI integration test, set the model and local
only flags. The test fails clearly if weights are absent and does not download
them.

~~~powershell
$env:DB_PATH = Join-Path $env:TEMP ("amypo-local-nli-" + [guid]::NewGuid().ToString("N") + ".db")
$env:AMYPO_SYSTEM_EVAL_LOCAL_NLI = "1"
$env:AMYPO_NLI_MODEL = "cross-encoder/nli-deberta-v3-small"
$env:AMYPO_NLI_LOCAL_FILES_ONLY = "1"
.\.venv\Scripts\python.exe -m pytest tests/test_system_evaluation.py::test_cached_local_nli_full_workflow -q -s
~~~

The evaluator reuses `apps/verification/evaluation.py` for answer/context
metrics and `apps/verification/retrieval_metrics.py` for Hit Rate, MRR, and
NDCG. It emits per-domain summaries, per-example failures, unavailable metric
counts, persisted linkage checks, provider/model configuration, and stage
latencies. A supplied `seed` is recorded; provider-specific sampling must be
seeded through that provider's configuration.

## Validation and remaining limits

- Focused PS8–RAG–PS2, persistence, provenance, and verification regression
  group: **69 passed, 1 skipped**.
- System evaluator module alone: **5 passed, 1 skipped**; the local-model test
  is opt-in in the default suite.
- Opt-in local NLI integration test: **1 passed** with cached local weights.
- Full backend suite with an isolated temporary SQLite database: **398 passed,
  1 failed, 26 skipped**.
- The only failure is the known Mathematics bulk-generation case in
  `tests/test_phase3_agentic.py::test_all_domains_produce_60_variations`: 51 of
  60 accepted, 192 generated, 141 rejected. It was not changed or hidden.
- A flaky persistence test had assumed UUID tie-break order for two same-run
  records. Its assertion now verifies each candidate's evidence mapping
  without requiring an order the repository does not promise;
  `tests/test_generation_persistence.py::test_generation_repository_persists_run_and_candidate_links_without_changing_response`
  passed when rerun alone.

The full suite was run with a generated temporary `DB_PATH` so API startup and
tests could not modify the workspace database:

~~~powershell
$env:DB_PATH = Join-Path $env:TEMP ("amypo-suite-" + [guid]::NewGuid().ToString("N") + ".db")
.\.venv\Scripts\python.exe -m pytest -q
~~~

This five-example smoke baseline is too small to estimate broad domain quality.
It has only supported expected labels, only one relevant chunk per example,
and no cited answer claims. Objective and difficulty compliance use existing
heuristics; answer correctness is exact/numeric comparison; relevance and
context measures are deterministic lexical metrics. Failure handling is
tested separately from the five successful dataset examples. Production local
LLM generation and production Chroma retrieval were not benchmarked here.
