# AMYPO Research Implementation Traceability

Documentation-only audit performed on 2026-12-19 against the current local
workspace. A related filename is not treated as proof that a research method is
implemented. Statuses use the requested vocabulary:

- **Complete** — functionality is present and supported by meaningful tests.
- **Partial** — some functionality exists, but significant research elements or
  validation are absent.
- **Missing** — no implementation evidence was found.
- **Unverified** — related code exists, but the available tests do not establish
  the claimed behavior or effectiveness.

## Research source inventory

The current project documentation identifies five repositories and two
supporting engineering concepts:

1. [OpenTest](https://github.com/felipepov/opentest)
2. [CoDiQ](https://github.com/ALEX-nlp/CoDiQ)
3. [SelfCheckGPT](https://github.com/potsawee/selfcheckgpt)
4. [RAGAS](https://github.com/vibrantlabsai/ragas)
5. [ML6 RAG Evaluation](https://github.com/ml6team/rag-evaluation)
6. Benchmark dataset and evaluation pipeline (supporting concept, not a
   repository)
7. Evidence-quality measurement (supporting concept overlapping with RAGAS,
   not a repository)

No additional repository names are inferred.

## OpenTest

The OpenTest README and architecture describe document preparation, topic and
focus detection, source-grounded generation, teacher review, cited evidence,
and retrieval evaluation. AMYPO has related infrastructure, but the audit did
not find evidence of a complete OpenTest-equivalent workflow.

| Research contribution | AMYPO implementation and exact source files | Supporting tests and relevant names | Status | Limitations and evidence gaps |
|---|---|---|---|---|
| Document ingestion and preparation | `packages/common/rag_modules/document_loader.py`; `packages/common/rag_modules/chunker.py`; `packages/common/rag_modules/knowledge_base_indexer.py` | `tests/test_chunker.py` is a script with `main()`, not a pytest test; `test_document_loader.py` and `test_knowledge_base_indexer.py` are also executable smoke scripts | Partial | Loader/chunker behavior is not covered by dedicated pytest assertions; no persisted ingestion job or dedicated ingestion API was verified |
| Topic/focus and learning-concept extraction | `packages/common/rag_modules/concepts.py`; `apps/generator/seed_analyzer.py`; `apps/generator/planner.py` | `tests/test_generator.py::test_learning_objective_analyzer`; `tests/test_phase3_agentic.py::test_seed_analyzer` | Partial | Deterministic extraction and seed analysis are not validated against a labeled concept/topic set |
| Source-grounded generation | `packages/common/rag.py`; `packages/common/rag_modules/knowledge_base_indexer.py`; `apps/api/dependencies.py`; `apps/generator/planner.py` | `tests/test_domain_rag_retrieval.py::test_context_provider_uses_requested_domain`; `tests/test_domain_rag_retrieval.py::test_retrieval_returns_only_requested_domain`; `tests/test_phase3_agentic.py::test_rag_knowledge_context` | Partial | Retrieval wiring is tested, but there is no independent retrieval recall or generation-entailment benchmark |
| Human review/approval | `apps/api/routes.py`; `apps/api/repository.py`; `apps/api/models.py`; generation review routes and verification review routes | `tests/test_api_extended.py::TestReviewEndpoint::test_reviews_list_returns_200`; `tests/test_api_extended.py::TestReviewEndpoint::test_review_items_have_new_fields`; `tests/test_verification.py::test_human_review_decision_is_audited` | Partial | AMYPO has review infrastructure, but no source-document approval workflow equivalent to OpenTest; the review-list route-shadowing issue remains recorded |
| Source-passage traceability | `packages/common/rag_modules/chunker.py`; `packages/common/rag_modules/knowledge_base_indexer.py`; `apps/verification/evidence_matcher.py`; `apps/verification/citation_validator.py`; `apps/verification/source_registry.py` | `tests/test_verification.py::test_matching_evidence_is_traceable`; `tests/test_verification.py::test_invalid_citation_is_explicit`; `tests/test_domain_rag_retrieval.py::test_chroma_metadata_filter` | Partial | Metadata and citation checks exist, but the source registry is request/evidence-derived rather than a durable authoritative registry |

### Stage 1: PS8 RAG provenance preservation

Stage 1 preserves the original retrieved RAG records internally without
changing public generation responses or PS2 behavior. `RAGKnowledgeContext`
now retains `retrieved_evidence` alongside the existing text-only
`benchmark_examples` prompt representation. `DefaultKnowledgeContextProvider`
deep-copies the domain-filtered retriever records, preserving their IDs,
similarity values, text and available metadata. Internal `QuestionVariation`
objects retain the same records for candidate-level provenance, and
`MasterAgent.last_rag_context` retains the context for the most recent run.

Supporting tests are in `tests/test_rag_provenance.py`:
`test_context_preserves_text_metadata_and_individual_chunk_identity`,
`test_context_deep_copies_records_without_mutating_retriever_data`,
`test_empty_retrieval_is_supported_without_inventing_evidence`,
`test_missing_optional_metadata_does_not_crash_or_create_source_reference`,
and `test_generated_internal_candidate_keeps_rag_records_and_prompt_behavior`.
Existing RAG and generation tests remain compatible.

This is internal provenance only. `VariationOutput`, `/api/v1/generate`, the
generation database schema and PS2 verification were not extended. Evidence is
not yet persisted with generation runs, returned to frontend clients, or
automatically passed to `VerificationService`. The current retriever interface
also returns only a list, so retrieval exceptions that are converted to empty
results by existing retrievers cannot yet be distinguished from successful
zero-result retrievals.

### Stage 2: Internal generation/evidence integration record

Stage 2 adds `GenerationIntegrationRecord` in
`packages/schemas/models.py` and the internal builder
`apps/orchestrator/integration.py::attach_generation_integration_record`.
`MasterAgent` creates one run UUID per orchestration and attaches a typed record
to every generated `QuestionVariation` before candidate evaluation and final
selection. Each record contains the run ID, existing candidate UUID, question,
answer key, domain, learning objective, retrieval query when available, the
candidate-owned retrieved evidence, and an explicit provenance status.

Candidate-owned evidence is authoritative; the shared context is only a
compatibility fallback for generators that have not copied Stage 1 evidence.
This prevents separate candidates or runs from sharing mutable evidence. The
public `GenerationResponse` and prompts remain unchanged.

The existing persistence model was inspected. `GenerationRunDB` and
`QuestionVariationDB` have no safe provenance/integration-record column, and
adding one would require a migration. Stage 2 therefore keeps records internal
and defers persistence and generation-run database-ID linkage to Stage 3. The
internal run UUID is intentionally not claimed to be the current database run
ID, which is generated later by `GenerationRepository.save_run`.

Supporting tests are in `tests/test_generation_integration.py` and cover run
and candidate IDs, per-candidate evidence, run isolation, empty evidence,
missing metadata, candidate evidence precedence, and unchanged public response
shape.

### Stage 3: One-candidate PS2 verification

`apps/orchestrator/candidate_verification.py::CandidateVerificationService`
accepts one `GenerationIntegrationRecord` and invokes the existing
`apps/verification/service.py::VerificationService` with the record's question,
answer key, domain and a deep copy of the record's exact retrieved evidence.
Evidence is passed explicitly even when empty, so the adapter does not silently
perform a new retrieval or substitute evidence from another candidate or run.
The internal `GenerationCandidateVerificationResult` in
`packages/schemas/models.py` preserves `generation_run_id` and `candidate_id`,
reports the evidence count, and makes `completed`, `missing_evidence` and
`verification_failed` explicit.

The answer key is passed as the candidate `answer`, not as `reference_answer`.
Deterministic PS2 claim status remains authoritative; optional semantic NLI is
forwarded only when requested and is additive rather than a truth guarantee.
Source and section metadata remain in the supplied evidence records without
invented values. This is an internal, one-candidate adapter only: there is no
public endpoint, automatic verification of every variation, database
persistence, or migration in Stage 3.

Supporting tests in `tests/test_candidate_verification.py` cover exact evidence
forwarding, empty evidence, missing metadata, candidate/run isolation,
deterministic-status authority with optional NLI, NLI disabled, explicit
verification failures, answer-key/reference-answer separation, and legacy PS2
compatibility. Together with the Stage 2 provenance/integration tests and the
existing verification and semantic-consistency tests, the focused Stage 3 run
reported 47 passing tests.

### Stage 4: Durable generation-to-verification persistence

`apps/api/models.py::GenerationIntegrationDB` stores one durable candidate
integration per logical `generation_run_id` and `candidate_id`, with a unique
constraint preventing duplicate links. `GenerationEvidenceDB` is an ordered
child table, allowing multiple passages per candidate while retaining the
common chunk/document/source/page/section fields. Its `record_json` column
preserves the complete original Chroma/retriever record, including metadata
not yet represented by a dedicated column.

`apps/api/repository.py::GenerationIntegrationRepository` persists and
retrieves records, is idempotent for identical content, rejects conflicting
content for an existing run/candidate pair, and links optional PS2 results to
the existing `VerificationRunDB` through `verification_run_id`. It also stores
explicit missing/failed verification status, optional semantic NLI payload and
availability status, and evaluation metrics when supplied. Existing
verification persistence is reused; `VerificationRepository.save_report` only
gained an internal `commit=False` option for transaction composition.

`GenerationRepository.save_run` accepts internal integration records and the
production `generate` flow passes the attached candidate records exposed by
`MasterAgent.last_integration_records`. Returned variations are mapped to
matching candidate IDs, while rejected candidates retain their internal
provenance records. This preserves the public `GenerationResponse`, generation
prompts and PS2 behavior. Verification is
still one-candidate and opt-in: `CandidateVerificationService` persists a
result only when given an explicit `GenerationIntegrationRepository`; it does
not verify every generated variation automatically.

The additive database change is a nullable `candidate_id` column on
`question_variations`. New integration/evidence tables are created by the
existing SQLAlchemy `create_all` initialization path, so existing records are
not rewritten. The logical run ID is intentionally not a hard foreign key
because Stage 3 creates it before the legacy generation row may be persisted;
the normal generation handoff stores the same ID on both records. There is no
public integration-history endpoint in this stage.

`tests/test_generation_persistence.py` covers one-record save/retrieval,
lossless metadata and restart, multiple candidates and passages, run
isolation, idempotency/conflicts, verification linkage, missing evidence,
failed verification, optional NLI availability, evaluation metrics, existing
verification-row readability and generation-run handoff. The isolated focused
Stage 4/PS2 run reported **55 passed in 26.15s**.
The final full backend regression reported **374 passed, 1 failed and 25
skipped in 82.10s**. The only failure was the known Mathematics 51/60
generation test; no persistence or PS2 test failed.

### Stage 5: End-to-end PS8, RAG and PS2 integration tests

`tests/test_ps8_rag_ps2_e2e.py` exercises the real `/api/v1/generate` route
with the actual `MasterAgent`, RAG context provider and mock-backed in-memory
retriever. A controlled mock generator creates candidates; the test reloads
the durable integration record, invokes `CandidateVerificationService` for one
candidate, then reloads its PS2 verification and optional NLI result. Source
metadata is checked in the RAG record, persisted evidence, and PS2 claim
evidence. Mock LLM, embedding, vector-store and NLI providers avoid external
model downloads. Public generation response keys are checked for compatibility.

The 15 cases are provided by:

- `test_full_generation_rag_verification_persistence_for_each_domain` (five parametrized domains).
- `test_empty_retrieval_never_implies_correctness_and_is_persisted`.
- `test_retrieval_exception_fails_generation_without_substitute_or_persisted_run`.
- `test_missing_source_metadata_survives_and_is_flagged_without_invention`.
- `test_unsupported_and_contradictory_evidence_are_deterministic` (two cases).
- `test_nli_unavailable_and_inference_failure_are_explicit_and_persisted` (two cases).
- `test_verification_and_persistence_failures_are_reported`.
- `test_multiple_candidates_and_runs_keep_evidence_and_ids_isolated`.
- `test_duplicate_persistence_is_idempotent_and_conflicts_are_rejected`.

In the multi-candidate case, both candidates persist, but only the explicitly
chosen candidate is verified; its sibling stays `not_verified`. The combined
E2E, provenance, generation, PS2 and persistence run reported **75 passed in
14.33s**. These mock-backed tests prove integration behavior, not real-model
generation or NLI quality.

The complete backend run after adding Stage 5 reported **389 passed, 1 failed
and 25 skipped in 57.46s**. The only failure remained
`tests/test_phase3_agentic.py::test_all_domains_produce_60_variations[Mathematics-Parameter A = 48 units and parameter B = 6 units. Calculate the result.]`, with 51/60 accepted (192 generated, 141 rejected). It was not changed or hidden by the integration tests. The skipped tests include environment-dependent local Ollama/provider checks.

The tests expose two existing limitations: the deterministic contradiction
detector recognizes numeric digits, but the tested word-number conflict
(“three” versus “4”) was not detected; retrievers that catch their own errors
return an ambiguous empty result because the interface has no error channel. A
retriever that raises is tested to ensure the API returns failure without
substitute retrieval or persistence.

## CoDiQ

The CoDiQ README describes controllable difficult-question generation, six
difficulty-enhancement strategies, hybrid difficulty estimation/ranking and
solvability verification. The AMYPO mapping below distinguishes related
variation machinery from those named strategies.

| Research contribution | AMYPO implementation and exact source files | Supporting tests and relevant names | Status | Limitations and evidence gaps |
|---|---|---|---|---|
| Controllable generation | `apps/generator/blueprint.py`; `apps/generator/planner.py`; `apps/generator/variation.py` | `tests/test_generator.py::test_variation_generator`; `tests/test_phase3_agentic.py::test_variation_planner`; `tests/test_domain_blueprint_quality.py::test_sixty_blueprints_have_domain_valid_formula_and_distinct_parameters` | Partial | Controls are heuristic and domain-specific; no CoDiQ strategy coverage matrix is tested |
| Progressive difficulty scaling | `apps/evaluator/difficulty.py`; `apps/evaluator/objective_validator.py`; `apps/generator/blueprint.py` | `tests/test_evaluator.py::test_difficulty_analyzer`; `tests/test_evaluator.py::test_difficulty_equivalence_validator`; `tests/test_validators_improved.py::TestDifficultyAnalyzer::test_equivalence` | Partial | Difficulty equivalence is tested, but there is no explicit progressive curriculum or validated monotonic difficulty curve |
| Solvability verification | `apps/generator/solver.py`; `apps/evaluator/answer.py`; `apps/evaluator/objective_validator.py` | `tests/test_solver_verification.py::TestSolverVerification::test_all_150_blueprints_solve_without_error`; `tests/test_solver_verification.py::test_answer_key_has_all_fields`; `tests/test_validators_improved.py::TestAnswerValidator::test_valid_velocity_answer_passes` | Complete | Complete only for supported deterministic formula families; not a general reasoner or symbolic solver |
| Hybrid difficulty ranking | `apps/generator/ranking.py`; `apps/generator/selection.py`; `apps/evaluator/difficulty.py`; `apps/evaluator/bloom.py` | `tests/test_evaluator.py::test_variation_evaluator`; `tests/test_semantic_preservation.py::test_case_a_same_learning_objective_pass`; `tests/test_phase3_agentic.py::test_duplicate_rate_below_threshold` | Partial | Ranking fields exist, but no research-level ranking validation or calibrated value model was found |
| Dimensionality and constraints strategy | `apps/generator/variation.py`; `apps/generator/blueprint.py`; `apps/generator/solver.py` | `tests/test_domain_blueprint_quality.py::test_sixty_blueprints_have_domain_valid_formula_and_distinct_parameters`; solver tests listed above | Partial | Related parameter/constraint variation exists, but it is not isolated or benchmarked as the named CoDiQ strategy |
| Mathematical abstraction strategy | `apps/generator/variation.py`; `apps/generator/blueprint.py` | `tests/test_domain_blueprint_quality.py::test_repaired_math_scenario_keeps_canonical_template_and_validation`; `tests/test_solver_verification.py::TestSolverMath::test_ratio` | Partial | Formula/variable changes exist, but no explicit abstraction strategy or comparison benchmark was found |
| Inverse/constructive reasoning strategy | No verified AMYPO implementation found | No supporting test found | Missing | Generic variation is not evidence of inverse or constructive reasoning |
| State-explosion strategy | No verified AMYPO implementation found | No supporting test found | Missing | No implementation evidence |
| Theorem-disguise strategy | No verified AMYPO implementation found | No supporting test found | Missing | No implementation evidence |
| Edge-case/rigor strategy | `apps/generator/variation.py`; `apps/generator/solver.py`; answer validators | `tests/test_solver_verification.py::TestSolverVerification::test_zero_time_handled`; `tests/test_validators_improved.py::TestAnswerValidator::test_voltage_answer_requires_v_unit` | Partial | Some boundary and unit gates exist, but not the named CoDiQ strategy |
| Diversity-aware selection | `apps/generator/diversity.py`; `apps/generator/selection.py`; `apps/generator/ranking.py` | `tests/test_semantic_preservation.py::test_case_e_near_duplicate_detection`; `tests/test_validators_improved.py::TestDuplicateDetectorMetrics::test_duplicate_rate_calculation`; `tests/test_phase3_agentic.py::test_all_domains_questions_are_unique` | Partial | SequenceMatcher/heuristic diversity is not calibrated semantic diversity |
| Reliable 60-variation generation | `apps/orchestrator/pipeline.py`; `apps/orchestrator/agent.py`; `apps/orchestrator/diagnostics.py`; generator planner/selection modules | `tests/test_phase3_agentic.py::test_all_domains_produce_60_variations`; `tests/test_orchestrator.py::test_orchestrator_workflow_60_variations` | Partial | Bounded retries and diagnostics exist, but the recorded Mathematics result is 51/60; quality gates were not weakened |

## SelfCheckGPT

SelfCheckGPT provides independent sampled passages and several consistency
methods: BERTScore, QA/MQAG, n-gram overlap, NLI and LLM prompting. AMYPO has a
deterministic claim-agreement fallback, not the full SelfCheckGPT method.

| Research contribution | AMYPO implementation and exact source files | Supporting tests and relevant names | Status | Limitations and evidence gaps |
|---|---|---|---|---|
| Multiple independently generated samples | `apps/verification/consistency.py`; `apps/api/routes.py` (`/verification/consistency`) | `tests/test_verification.py::test_independent_consistency_separates_agreement_from_truth`; `tests/test_semantic_consistency.py::test_multiple_samples_use_majority_threshold_and_preserve_outcomes` | Partial | The caller supplies 2-10 samples; no sampling orchestration or independent generation control was verified |
| Claim-level agreement/disagreement | `apps/verification/consistency.py`; `apps/verification/claim_extractor.py` | `tests/test_verification.py::test_independent_consistency_separates_agreement_from_truth`; `tests/test_verification.py::test_atomic_claims_have_stable_ids_and_numeric_metadata` | Partial | Normalized deterministic comparisons do not establish factual truth |
| Optional local NLI consistency | `apps/verification/nli_provider.py::TransformersNLIProvider`; `apps/verification/consistency.py::evaluate_claim_semantics`; `apps/api/routes.py` opt-in semantic fields | `tests/test_semantic_consistency.py::test_semantic_entailment_contradiction_and_neutral_are_distinct`; `tests/test_semantic_consistency.py::test_unavailable_model_is_explicit_when_fallback_is_disabled`; `tests/test_semantic_consistency.py::test_transformers_provider_is_lazy_and_local_only_by_default` | Partial | A cached local model now runs, but this is only an NLI-inspired subset and the benchmark is small |
| NLI contradiction probability | `apps/verification/nli_provider.py::TransformersNLIProvider` returns local model scores when a cached model is available | `tests/test_semantic_consistency.py::test_semantic_entailment_contradiction_and_neutral_are_distinct` uses mocked NLI outputs; no real-model test | Partial | Model scores are uncalibrated and cannot be interpreted as factual-truth probabilities |
| BERTScore | No BERTScore dependency or implementation found | No supporting test found | Missing | No embedding similarity method equivalent was verified |
| QA/MQAG | No QA/MQAG evaluator found | No supporting test found | Missing | No implementation evidence |
| N-gram self-check | No dedicated n-gram self-check found | No supporting test found | Missing | Existing lexical overlap in evidence matching is not SelfCheckGPT n-gram sampling |
| LLM-prompt self-check | No separate self-check prompt workflow found | No supporting test found | Missing | Local-provider support does not by itself implement SelfCheckGPT prompting |
| Claim/contradiction fallback | `apps/verification/claim_extractor.py`; `apps/verification/contradiction_detector.py`; `apps/verification/nli_provider.py::DeterministicNLIProvider`; `apps/verification/service.py` | `tests/test_verification.py::test_numeric_contradiction_is_not_reported_as_support`; `tests/test_verification.py::test_claim_extraction_splits_independent_statements`; `tests/test_semantic_consistency.py::test_deterministic_fallback_is_labeled_and_does_not_claim_truth` | Partial | Useful deterministic fallback, but it is not semantic NLI or a calibrated hallucination detector |
| Model failure and fallback auditability | `apps/verification/nli_provider.py::FallbackNLIProvider`; `apps/verification/service.py` additive semantic fields | `tests/test_semantic_consistency.py::test_inference_failure_is_returned_as_unavailable_without_crashing`; `tests/test_semantic_consistency.py::test_verification_adds_semantic_results_without_replacing_deterministic_status` | Partial | Fallback is opt-out capable; no automatic approval/rejection is performed |
| Fixed local NLI benchmark | `data/nli_benchmark.json`; audit correction `data/nli_benchmark_v2.json`; `apps/verification/nli_benchmark.py` | `tests/test_nli_benchmark.py::test_evaluator_reports_accuracy_macro_metrics_and_confusion_matrix`; `tests/test_nli_benchmark.py::test_evaluator_preserves_premise_hypothesis_order_and_scores`; `tests/test_nli_benchmark.py::test_evaluator_preserves_successes_and_reports_partial_failures`; `tests/test_nli_benchmark.py::test_evaluator_reports_complete_failure_without_inventing_predictions`; `tests/test_nli_benchmark.py::test_configured_deberta_label_mapping_is_supported`; `tests/test_nli_benchmark.py::test_invalid_model_label_mappings_raise_clear_configuration_errors`; `tests/test_nli_benchmark.py::test_audit_version_preserves_baseline_shape_with_clarified_big_o_case` | Partial | Strict mapping validation and partial reports are implemented. The actual cached-model run completed at 75% accuracy on the preserved v1 baseline; 36 examples are not a generalization benchmark and scores are uncalibrated |

### Cached local NLI benchmark result

`data/nli_benchmark.json` contains 36 fixed examples: 12 entailment, 12
contradiction and 12 neutral examples across Mathematics, Physics, Electrical
Engineering, Chemistry and Computer Science. The evaluator uses the standard
premise/hypothesis order and does not tune thresholds against this set.

The actual offline run used `cross-encoder/nli-deberta-v3-small`, local snapshot
`fa2804872c3b4bd748f38c0185cc85775361e735`, Python 3.12.6, PyTorch 2.16.0+cpu,
Transformers 5.27.1 and CPU inference. First model load was 6805.221 ms and
average inference latency was 79.521 ms per example. Results:

| Metric | Value |
|---|---:|
| Accuracy | 0.750000 |
| Macro precision | 0.780556 |
| Macro recall | 0.750000 |
| Macro F1 | 0.742424 |

Confusion matrix (rows are expected labels; columns are predicted labels):

| Expected \\ Predicted | Entailment | Contradiction | Neutral |
|---|---:|---:|---:|
| Entailment | 7 | 2 | 3 |
| Contradiction | 1 | 8 | 3 |
| Neutral | 0 | 0 | 12 |

Incorrect predictions were: `edu-ent-01` entailment→neutral (0.996617),
`edu-ent-07` entailment→contradiction (0.514843), `edu-ent-08`
entailment→contradiction (0.981342), `edu-ent-10` entailment→neutral
(0.991457), `edu-ent-12` entailment→neutral (0.935654), `edu-con-02`
contradiction→entailment (0.974635), `edu-con-05` contradiction→neutral
(0.988226), `edu-con-08` contradiction→neutral (0.831113), and `edu-con-10`
contradiction→neutral (0.998721). Scores are model confidence outputs, not
calibrated factual probabilities.

### NLI benchmark quality audit

All 36 baseline examples were reviewed for label direction, ambiguity and
educational realism. The baseline is preserved unchanged. One material wording
problem was found: `edu-con-05` labels the claim that binary search “always has
O(n squared) time complexity” as a contradiction to `O(log n)`. Under standard
Big-O notation, `O(log n)` is also an `O(n squared)` upper bound, so the pair is
not strictly contradictory as written. The separately versioned
`data/nli_benchmark_v2.json` changes only that hypothesis to an explicit
quadratic-growth claim and preserves the contradiction label. The loader accepts
both versions; the recorded 75% result remains the v1 baseline result and was
not recomputed or tuned after the wording correction.

The other labels are defensible for their stated premises, but many neutral
examples use weak real-world or classroom-context assumptions (for example,
that a law is used in laboratories or that a low-yield reaction is expensive).
The dataset is therefore useful for a fixed smoke benchmark, not for calibrated
NLI quality or broad educational verification effectiveness.

The evaluator now reports explicit `macro_precision` and `macro_recall` fields
while retaining the legacy `precision` and `recall` aliases. Per-example
inference failures are recorded by ID in `failed_examples`; successful examples
alone contribute to metrics. Reports are `complete`, `partial`, or `failed`,
with evaluated and failed counts. A Transformers provider rejects missing,
malformed, incomplete or unknown `id2label` mappings instead of defaulting an
unknown label to neutral. These changes improve auditability but do not alter
model thresholds or establish improved model accuracy.

## RAGAS

RAGAS is an evaluation toolkit with objective metrics and test-data/feedback
workflows. AMYPO has similarly named heuristic metrics; the audit does not
equate those values with validated RAGAS metrics.

| Research contribution | AMYPO implementation and exact source files | Supporting tests and relevant names | Status | Limitations and evidence gaps |
|---|---|---|---|---|
| Faithfulness / claim support | `apps/verification/evaluation.py`; `apps/verification/evidence_matcher.py`; `apps/verification/service.py`; `apps/api/routes.py` (`/evaluate`) | `tests/test_verification.py::test_evaluate_returns_explicit_metrics`; `tests/test_verification.py::test_evaluation_uses_numeric_tolerance_and_reference_context` | Partial | Claim support is lexical/deterministic; no validated entailment model or claim-level RAGAS comparison |
| Answer correctness | `apps/verification/evaluation.py`; `apps/verification/service.py` | `tests/test_verification.py::test_evaluation_uses_numeric_tolerance_and_reference_context`; `tests/test_verification.py::test_evaluate_returns_explicit_metrics` | Partial | Exact normalization and numeric tolerance exist; structured/domain comparison is limited |
| Answer relevance | `apps/verification/evaluation.py` | `tests/test_verification.py::test_evaluate_returns_explicit_metrics` | Partial | Meaningful-term overlap is not semantic relevance; the test checks returned metrics, not external validity |
| Context precision | `apps/verification/evaluation.py` | `tests/test_verification.py::test_evaluate_returns_explicit_metrics` | Partial | Passage relevance uses a heuristic overlap threshold; no ranked/context precision benchmark |
| Context recall | `apps/verification/evaluation.py` | `tests/test_verification.py::test_evaluation_uses_numeric_tolerance_and_reference_context` | Partial | Reference-term coverage is not entailment or information-complete recall |
| Citation validity | `apps/verification/citation_validator.py`; `apps/verification/source_registry.py`; `apps/verification/service.py` | `tests/test_verification.py::test_invalid_citation_is_explicit`; `tests/test_verification.py::test_matching_evidence_is_traceable` | Partial | Source validation is scoped to supplied/indexed metadata; no independently maintained source registry was verified |
| Test-data generation | `apps/verification/benchmark.py`; `data/verification_benchmark.json` | `tests/test_verification.py::test_evaluate_returns_explicit_metrics`; no dedicated benchmark-regression test found | Partial | The dataset is hand-authored and the runner reports metrics; no RAGAS test-data generator or methodology validation |
| Evaluation feedback loop | `apps/verification/evaluation.py`; API response explanations/limitations | No dedicated feedback-loop test found | Missing | No automated evaluator-to-retriever or evaluator-to-generator repair loop was verified |
| RAGAS equivalence | No equivalence implementation or validation found | No supporting test found | Missing | Similar metric labels do not establish RAGAS compatibility |

## ML6 RAG Evaluation

The ML6 repository demonstrates retrieval benchmarking with Hit Rate, MRR and
NDCG. Its Azure-specific services are not treated as AMYPO requirements, but
the portable metrics are required for a positive mapping.

| Research contribution | AMYPO implementation and exact source files | Supporting tests and relevant names | Status | Limitations and evidence gaps |
|---|---|---|---|---|
| Hit Rate@K | `apps/verification/retrieval_metrics.py::hit_rate_at_k`; `apps/verification/retrieval_benchmark.py` | `tests/test_retrieval_metrics.py::test_hit_rate_at_k_with_and_without_relevant_results`; `tests/test_retrieval_metrics.py::test_runner_aggregates_per_domain_and_preserves_domain_filter` | Complete | Metric implementation and deterministic runner coverage exist; no claim of ML6 framework equivalence |
| Mean Reciprocal Rank (MRR@K) | `apps/verification/retrieval_metrics.py::mean_reciprocal_rank_at_k`; `apps/verification/retrieval_benchmark.py` | `tests/test_retrieval_metrics.py::test_mrr_uses_first_relevant_rank_within_k`; `tests/test_retrieval_metrics.py::test_evaluate_query_returns_actual_values_for_each_k` | Complete | Metric implementation is tested; benchmark size is intentionally small |
| Normalized Discounted Cumulative Gain (NDCG@K) | `apps/verification/retrieval_metrics.py::ndcg_at_k`; `apps/verification/retrieval_benchmark.py` | `tests/test_retrieval_metrics.py::test_ndcg_uses_graded_gain_and_ideal_ranking`; `tests/test_retrieval_metrics.py::test_missing_relevance_labels_are_explicitly_zero_or_rejected` | Complete | Graded labels and ideal ranking are tested; label coverage beyond the dataset is not established |
| Retrieval wiring and domain filtering | `packages/common/rag.py`; `packages/common/rag_modules/knowledge_base_indexer.py`; `apps/api/dependencies.py`; `apps/verification/retrieval_benchmark.py` | `tests/test_domain_rag_retrieval.py::test_retrieval_returns_only_requested_domain`; `tests/test_domain_rag_retrieval.py::test_context_provider_uses_requested_domain`; `tests/test_domain_rag_retrieval.py::test_chroma_metadata_filter`; `tests/test_retrieval_metrics.py::test_runner_aggregates_per_domain_and_preserves_domain_filter` | Partial | The configured path was exercised with mock embeddings and Chroma; no real-model/provider result is asserted |

### Metric definitions and runner usage

`apps/verification/retrieval_metrics.py` implements independent deterministic
functions:

- Hit Rate@K is `1.0` when any relevant ID occurs in the first K results,
  otherwise `0.0`.
- MRR@K is the reciprocal rank of the first relevant result within K, or zero
  when no relevant result is present.
- NDCG@K uses gain `2^relevance - 1`, discount `log2(rank + 1)`, and normalizes
  against the ideal descending relevance order.

Invalid K values, malformed IDs, duplicate retrieved IDs, and invalid numeric
labels raise `ValueError` rather than being silently corrected. Empty results
or empty relevance sets score zero. NDCG treats an ID absent from the relevance
map as zero by default and records those IDs as `unlabeled_retrieved_ids` in the
runner report; strict callers can request an error policy.

The dataset at `data/retrieval_benchmark.json` has version 1 and five labeled
queries, one per AMYPO domain. Each query contains `id`, `query`, `domain`,
`relevant_ids`, and graded `relevance` labels. The IDs are deterministic chunk
IDs derived from the current local knowledge base; retrieval results are not
stored in the dataset.

Run the benchmark through the existing configured retriever with:

~~~powershell
\.venv\Scripts\python.exe -c "from apps.verification.retrieval_benchmark import run_retrieval_benchmark; import json; print(json.dumps(run_retrieval_benchmark(), indent=2))"
~~~

The runner records dataset path, K values, aggregate metrics, per-domain
metrics, per-query retrieved IDs, and unavailable-infrastructure errors. The
local run completed through Chroma using AMYPO's deterministic mock embedding
provider. It produced aggregate values of Hit Rate `0.4/0.6/1.0`, MRR
`0.4/0.5/0.59`, and NDCG `0.4/0.5262/0.6897` at K `1/3/5` respectively. These
are measured mock-backed retrieval results, not real-model performance and not
an equivalence claim for the complete ML6 framework.

## Supporting concept: benchmark dataset and evaluation pipeline

| Supporting contribution | AMYPO implementation and exact source files | Supporting tests and relevant names | Status | Limitations and evidence gaps |
|---|---|---|---|---|
| Labeled verification dataset | `data/verification_benchmark.json` | `tests/test_verification.py::test_evaluate_returns_explicit_metrics`; no dedicated dataset-schema test found | Partial | Dataset exists, but coverage and external validity are not established |
| Benchmark runner and per-domain output | `apps/verification/benchmark.py` | No dedicated benchmark-runner test found | Partial | Runner reports accuracy/confusion/per-domain output, but no regression assertion protects results |
| Verification regression cases | `tests/test_verification.py` covers supported, unsupported, contradiction, missing evidence and invalid citation cases | `tests/test_verification.py::test_empty_evidence_is_unsupported`; `tests/test_verification.py::test_numeric_contradiction_is_not_reported_as_support`; `tests/test_verification.py::test_invalid_citation_is_explicit` | Complete | Complete for the tested deterministic verification scope, not a research benchmark |
| Retrieval benchmark pipeline | `data/retrieval_benchmark.json`; `apps/verification/retrieval_benchmark.py`; `apps/verification/retrieval_metrics.py` | `tests/test_retrieval_metrics.py::test_runner_aggregates_per_domain_and_preserves_domain_filter`; `tests/test_retrieval_metrics.py::test_malformed_benchmark_data_is_rejected`; `tests/test_retrieval_metrics.py::test_repository_benchmark_dataset_loads_with_five_domain_queries` | Partial | Labeled dataset and runner exist, but the dataset is small and retrieved IDs outside the label map are recorded as explicit zero relevance |
| Reproducible retrieval benchmark reporting | `apps/verification/retrieval_benchmark.py` records dataset, K values, aggregate, per-domain and per-query results; `MEMORY.md` records command/results | `tests/test_retrieval_metrics.py::test_runner_reports_unavailable_default_retrieval`; `tests/test_retrieval_metrics.py::test_runner_aggregates_per_domain_and_preserves_domain_filter` | Partial | The retrieval-only runner still lacks full provider/hardware provenance; Stage 6 system evaluation records environment and provider configuration |

## Supporting concept: evidence-quality measurement

This is an engineering concept, not a repository. It overlaps with RAGAS
faithfulness and citation validity, but is reported separately so lexical
evidence matching is not mistaken for RAGAS entailment.

| Supporting contribution | AMYPO implementation and exact source files | Supporting tests and relevant names | Status | Limitations and evidence gaps |
|---|---|---|---|---|
| Claim-to-passage matching | `apps/verification/evidence_matcher.py`; `apps/verification/service.py` | `tests/test_verification.py::test_matching_evidence_is_traceable`; `tests/test_verification.py::test_empty_or_malformed_passages_are_not_evidence` | Partial | Lexical overlap/normalization is not semantic entailment |
| Contradiction signals | `apps/verification/contradiction_detector.py`; `apps/verification/claim_extractor.py` | `tests/test_verification.py::test_numeric_contradiction_is_not_reported_as_support`; `tests/test_verification.py::test_claim_extraction_splits_independent_statements` | Partial | Numeric/negation checks are limited and do not provide NLI probabilities |
| Citation and source metadata | `apps/verification/citation_validator.py`; `apps/verification/source_registry.py`; `packages/common/rag_modules/chunker.py` | `tests/test_verification.py::test_invalid_citation_is_explicit`; `tests/test_verification.py::test_matching_evidence_is_traceable` | Partial | Unknown/stale/invalid metadata paths exist, but freshness is not a durable global registry |
| Evidence-informed reliability | `apps/verification/reliability_scorer.py`; `apps/verification/service.py` | `tests/test_verification.py::test_evaluate_returns_explicit_metrics`; `tests/test_verification.py::test_empty_evidence_is_unsupported` | Partial | Heuristic, uncalibrated score; not a probability |
| Evidence-quality benchmark | `data/verification_benchmark.json`; `apps/verification/benchmark.py` | Verification cases above; no semantic entailment or ranking-metric test found | Partial | Does not establish semantic entailment or retrieval ranking quality |

## Cross-source status summary

| Capability | Source(s) | Status | Evidence gap |
|---|---|---|---|
| Document ingestion and source metadata | OpenTest | Partial | Smoke scripts and metadata tests do not establish a complete ingestion workflow |
| Source-grounded generation | OpenTest, RAGAS | Partial | Retrieval wiring exists; no independent entailment/retrieval-effectiveness benchmark |
| Teacher/reviewer approval | OpenTest and PS2 | Partial | Review infrastructure exists; no source-document approval workflow |
| Controlled difficult generation | CoDiQ | Partial | Related blueprint/variation controls, not all named strategies |
| Solvability verification | CoDiQ | Complete | Complete only for supported deterministic formula families |
| All six named CoDiQ strategies | CoDiQ | Missing | Inverse, state explosion and theorem disguise were not found; remaining mappings are partial |
| Sample consistency | SelfCheckGPT | Partial | Deterministic claim agreement plus optional local NLI subset; no BERTScore/QA/MQAG/n-gram implementation |
| Faithfulness/relevance/context metrics | RAGAS | Partial | Heuristic metrics are present but not validated RAGAS equivalents |
| Hit Rate/MRR/NDCG | ML6 RAG Evaluation | Complete for independent metric functions; Partial for end-to-end evaluation | `retrieval_metrics.py` and focused tests now exist; actual run used mock embeddings |
| Reproducible benchmark pipeline | Supporting concept | Partial | Stage 6 adds a versioned five-domain PS8–RAG–PS2 integration dataset and per-domain reports; scale and real production-provider coverage remain limited |
| Evidence-quality measurement | Supporting concept/RAGAS | Partial | Lexical/deterministic support is not semantic entailment |

## Preserved limitations and recorded results

- Earlier release-audit baseline: **326 passed, 1 failed, 2 skipped**.
- Current fresh-database backend suite after the semantic-consistency milestone:
  **330 passed, 1 failed, 25 skipped**, recorded on 2026-12-19.
- Remaining failure: Mathematics bulk generation accepted **51 of 60** requested
  questions. This was not changed by this documentation-only audit.
- Docker validation remains blocked because Docker was unavailable.
- The verification review route-shadowing issue remains recorded in `MEMORY.md`.
- Frontend API wrappers exceed the dedicated rendered verification/evaluation
  screens; complete browser workflow testing is unverified.
- A real cached-model NLI benchmark is recorded below in `MEMORY.md`; it is a
  small fixed evaluation set and not a calibrated factual-truth benchmark.

## Files inspected

`MEMORY.md`; verification modules under `apps/verification/`; generator,
evaluator and orchestrator modules; RAG/document modules under
`packages/common/rag_modules/`; `apps/api/routes.py`; and the cited tests under
`tests/`. The five linked repository READMEs were also inspected. This report
does not copy external repository code or claim that a similarly named module
is equivalent to a research method without direct evidence.

## Stage 6: PS8–RAG–PS2 system evaluation

This is a supporting engineering evaluation pipeline, not a sixth research
repository. It reuses existing metric implementations rather than defining
parallel Hit Rate/MRR/NDCG or answer/context metric formulas.

| Contribution | Exact AMYPO implementation | Supporting tests and relevant names | Status | Limitations and evidence gaps |
|---|---|---|---|---|
| Fixed five-domain system dataset | `data/system_evaluation_v1.json` | `tests/test_system_evaluation.py::test_dataset_is_versioned_and_covers_all_five_domains`; `tests/test_system_evaluation.py::test_dataset_rejects_missing_domain` | Partial | One example per domain; all expected outcomes are supported; no broad quality inference |
| PS8 success, acceptance, answer-key, objective, difficulty and question-characteristic measures | `apps/verification/system_evaluation.py`; existing objective and difficulty validators | `tests/test_system_evaluation.py::test_fixed_dataset_runs_through_mocked_generation_rag_ps2_and_persistence` | Partial | Controlled mock generator; objective/difficulty validators and literal characteristics checks are heuristic |
| Retrieval ranking and evidence coverage | `apps/verification/system_evaluation.py`; `apps/verification/retrieval_metrics.py`; existing `apps/verification/evaluation.py` | `tests/test_system_evaluation.py::test_retrieval_exception_is_unavailable_but_successful_empty_is_zero`; end-to-end test above | Partial | Five queries and one labeled relevant chunk each; all retrieval providers in the mock baseline are controlled |
| PS2 claim outcomes and source/citation validity | `apps/verification/system_evaluation.py`; `apps/verification/service.py`; `apps/verification/source_registry.py` | `tests/test_system_evaluation.py::test_fixed_dataset_runs_through_mocked_generation_rag_ps2_and_persistence`; PS2 regression tests | Partial | No benchmark answer includes a citation, so citation validity is unavailable; expected outcomes only cover supported claims |
| NLI availability, failures and deterministic agreement | `apps/verification/system_evaluation.py`; `apps/verification/consistency.py`; `apps/verification/nli_provider.py` | `tests/test_system_evaluation.py::test_fixed_dataset_runs_through_mocked_generation_rag_ps2_and_persistence`; opt-in `tests/test_system_evaluation.py::test_cached_local_nli_full_workflow` | Partial | Local NLI result uses mock generation and retrieval; five comparisons do not validate factual truth or calibrate scores |
| Persisted candidate/evidence/verification linkage and timings | `apps/verification/system_evaluation.py`; `apps/api/repository.py`; `apps/api/models.py` | `tests/test_system_evaluation.py::test_fixed_dataset_runs_through_mocked_generation_rag_ps2_and_persistence`; `tests/test_generation_persistence.py::test_generation_repository_persists_run_and_candidate_links_without_changing_response`; `tests/test_ps8_rag_ps2_e2e.py` | Partial | Integration persistence is exercised on temporary SQLite; production concurrency and deployment latency were not measured |
| Distinguish retrieval exception from successful empty result | `packages/common/rag.py`; `packages/schemas/models.py`; `apps/orchestrator/integration.py`; `apps/api/models.py`; `apps/api/database.py`; `apps/api/repository.py` | `tests/test_rag_provenance.py::test_builtin_retriever_exposes_retrieval_exception_separately_from_empty`; `tests/test_system_evaluation.py::test_retrieval_exception_is_unavailable_but_successful_empty_is_zero` | Partial | Built-in retrieval carries explicit status; legacy list-only providers that swallow errors remain ambiguous |
| Number-word versus digit contradiction check | `apps/verification/contradiction_detector.py` | `tests/test_verification.py::test_number_word_and_digit_mismatch_is_a_deterministic_contradiction`; `tests/test_verification.py::test_number_words_are_compared_without_reordering_claim_or_evidence`; `tests/test_verification.py::test_equivalent_number_word_and_digit_are_not_a_contradiction` | Partial | Common English cardinal values only; units and mathematical equivalence are not normalized generally |

The executed mock baseline completed 5/5 examples, with question-characteristic
compliance 0.8 (Physics and Electrical Engineering each 0.5), answer-key
correctness 1.0, retrieval metrics 1.0 at K=1/3/5, five supported PS2 claims,
and complete provenance/persistence checks. Citation validity was unavailable
because no example cited a source. The offline local NLI pass returned
entailment for all five claims and agreed with deterministic PS2 5/5; the model
revision hash was not available. Full results, per-domain values, timings,
reproduction commands, and limitations are in
`docs/SYSTEM_EVALUATION_BASELINE.md`.

Latest isolated full backend run: **398 passed, 1 failed, 26 skipped**. The only
failure remains the known Mathematics generation case (51/60 accepted; 192
generated; 141 rejected). The focused Stage 6/provenance/PS2/persistence group
reported **69 passed, 1 skipped**, and the opt-in offline local NLI test
reported **1 passed**. See the baseline report for the exact commands and
scope distinctions. The persistence linkage assertion was made independent
of UUID tie-break order and passed in isolation; repository ordering behavior
was not changed.
