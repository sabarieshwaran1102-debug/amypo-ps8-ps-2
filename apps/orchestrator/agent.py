
"""
Master Agent / Orchestrator implementation for AMYPO.

Coordinates:
- Seed-question analysis
- RAG knowledge retrieval
- Variation blueprint planning
- RAG-grounded LLM question generation
- Answer generation
- Quality evaluation
- Duplicate detection
- Targeted regeneration
- Low-confidence review routing
- Fine-tuning dataset recording
- CSV and JSON export

The seed is analyzed once per generation request.
RAG context is retrieved once and reused across generation attempts.

The planner's blueprints are passed directly to the generator,
so planning and generation use the same authoritative specifications.
"""

import csv
import json
import logging
import os
import time

from typing import Callable, List, Tuple, Optional
from uuid import uuid4

from packages.schemas.models import (
    SeedQuestion,
    GenerationRequest,
    GenerationResponse,
    VariationOutput,
    QuestionVariation,
    GenerationMetrics,
    ReviewItem,
    SeedQuestionAnalysis,
    RAGKnowledgeContext,
    FineTuningRecord,
    ValidationResult,
    VariationBlueprint,
    GenerationIntegrationRecord,
)

from packages.common.providers.interfaces import (
    EmbeddingProvider,
    VectorStore,
)

from packages.common.config import settings
from packages.common.rag import KnowledgeContextProvider

from apps.generator.seed_analyzer import SeedAnalyzer
from apps.generator.planner import VariationPlanner

from apps.generator.interfaces import (
    VariationGenerator,
    AnswerKeyGenerator,
)

from apps.generator.solver import AnswerSolver
from apps.evaluator.specialized import QualityEvaluator
from apps.evaluator.interfaces import DuplicateDetector
from apps.orchestrator.interfaces import OrchestratorInterface
from apps.orchestrator.integration import attach_generation_integration_record
from apps.generator.ranking import rank_candidates
from apps.generator.selection import select_diverse
from apps.generator.question_type_generator import format_variation_for_question_type


logger = logging.getLogger("amypo.orchestrator.agent")


class MasterAgent(OrchestratorInterface):
    """
    Main AMYPO orchestration agent.

    Connects seed analysis, RAG retrieval, blueprint planning,
    LLM generation, answer solving, quality evaluation,
    duplicate detection, and result assembly.
    """

    def __init__(
        self,
        seed_analyzer: SeedAnalyzer,
        knowledge_provider: KnowledgeContextProvider,
        planner: VariationPlanner,
        generator: VariationGenerator,
        answer_solver: AnswerSolver,
        answer_generator: AnswerKeyGenerator,
        quality_gate: QualityEvaluator,
        duplicate_detector: DuplicateDetector,
        embedding_provider: EmbeddingProvider,
        vector_store: VectorStore,
        dataset_path: str = "data/fine_tuning_dataset.jsonl",
        max_regeneration_attempts: int = 12,
    ):
        self.seed_analyzer = seed_analyzer
        self.knowledge_provider = knowledge_provider
        self.planner = planner
        self.generator = generator
        self.answer_solver = answer_solver
        self.answer_generator = answer_generator
        self.quality_gate = quality_gate
        self.duplicate_detector = duplicate_detector
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store
        self.dataset_path = dataset_path
        self.max_regeneration_attempts = max_regeneration_attempts
        # Internal diagnostic handle for the most recent generation run. It is
        # not the authoritative candidate provenance source and is not part of
        # the public GenerationResponse.
        self.last_rag_context: Optional[RAGKnowledgeContext] = None
        self.last_generation_run_id: Optional[str] = None
        self.last_integration_records: List[GenerationIntegrationRecord] = []
        self.last_analysis: Optional[SeedQuestionAnalysis] = None
        self.last_accepted_variations: List[QuestionVariation] = []
        self.last_rejected_variations: List[QuestionVariation] = []
        self.last_selected_candidate_map: List[dict] = []
        self.last_blueprints_by_id: dict[str, VariationBlueprint] = {}

        if self.max_regeneration_attempts <= 0:
            raise ValueError(
                "max_regeneration_attempts must be greater than zero."
            )

        dataset_directory = os.path.dirname(self.dataset_path)

        if dataset_directory:
            os.makedirs(dataset_directory, exist_ok=True)

    # ------------------------------------------------------------------
    # Main orchestration entry point
    # ------------------------------------------------------------------

    def orchestrate_generation(
        self,
        request: GenerationRequest,
        question_type: str = "quantitative",
        *,
        cancel_check: Optional[Callable[[], bool]] = None,
        progress_callback: Optional[Callable[[dict], None]] = None,
    ) -> Tuple[
        GenerationResponse,
        GenerationMetrics,
        List[ReviewItem],
    ]:

        start_time = time.time()
        generation_run_id = str(uuid4())
        self.last_generation_run_id = generation_run_id
        self.last_integration_records = []
        self.last_analysis = None
        self.last_accepted_variations = []
        self.last_rejected_variations = []
        self.last_selected_candidate_map = []
        self.last_blueprints_by_id = {}

        provider_name = settings.llm_provider.lower()

        model_name = (
            settings.local_model
            if provider_name in {"local", "ollama"}
            else "MockLLM"
        )

        logger.info(
            "AMYPO generation starting: "
            "provider=%s, model=%s, domain=%s, requested_count=%d",
            provider_name,
            model_name,
            request.domain,
            request.count,
        )

        # IMPORTANT:
        # This vector store belongs to duplicate detection.
        # It is not the persistent ChromaDB RAG knowledge store.
        #
        # Clearing it must never delete the RAG knowledge base.
        self.vector_store.clear()

        # --------------------------------------------------------------
        # Step 1: Construct the seed question
        # --------------------------------------------------------------

        seed = SeedQuestion(
            text=request.seed_question,
            domain=request.domain,
            difficulty=request.target_difficulty,
            metadata={
                "id": str(uuid4())
            },
        )

        # --------------------------------------------------------------
        # Step 2: Add seed embedding to duplicate-detection store
        # --------------------------------------------------------------

        seed_vector = self.embedding_provider.embed_text(
            seed.text
        )

        self.vector_store.add(
            seed.metadata["id"],
            seed_vector,
            {
                "text": seed.text,
                "type": "seed",
            },
        )

        # --------------------------------------------------------------
        # Step 3: Analyze seed question once
        # --------------------------------------------------------------

        analysis: SeedQuestionAnalysis = (
            self.seed_analyzer.analyze_seed(seed)
        )
        self.last_analysis = analysis

        logger.info(
            "Seed analysis completed: domain=%s, topic=%s, bloom=%s",
            analysis.domain,
            analysis.topic,
            analysis.bloom_level,
        )

        # --------------------------------------------------------------
        # Step 4: Extract parsed seed and learning objective once
        # --------------------------------------------------------------

        parsed_seed = (
            self.seed_analyzer.parser.parse(seed)
            if hasattr(self.seed_analyzer, "parser")
            else None
        )

        extracted_obj = (
            self.seed_analyzer.objective_analyzer.extract_objective(
                parsed_seed
            )
            if (
                parsed_seed is not None
                and hasattr(
                    self.seed_analyzer,
                    "objective_analyzer",
                )
            )
            else None
        )

        # --------------------------------------------------------------
        # Step 5: Retrieve RAG knowledge context once
        # --------------------------------------------------------------

        rag_context: RAGKnowledgeContext = (
            self.knowledge_provider.get_context(
                domain=request.domain,
                topic=analysis.topic,
                bloom_level=analysis.bloom_level,
            )
        )
        self.last_rag_context = rag_context

        logger.info(
            "RAG context retrieved: domain=%s, topic=%s, bloom=%s",
            request.domain,
            analysis.topic,
            analysis.bloom_level,
        )

        # --------------------------------------------------------------
        # Step 6: Initialize generation tracking
        # --------------------------------------------------------------

        accepted_variations: List[QuestionVariation] = []
        rejected_variations: List[QuestionVariation] = []
        review_items: List[ReviewItem] = []
        blueprints_by_id: dict[str, VariationBlueprint] = {}
        cancelled = False

        total_generated = 0
        total_duplicates = 0
        total_rejected = 0
        total_low_confidence = 0

        objective_failures = 0
        answer_failures = 0

        # Repaired duplicate blueprints are queued and consumed on the next
        # generation pass, rather than being modified and then discarded.
        repaired_blueprint_queue: List[VariationBlueprint] = []

        target_count = request.count
        current_attempt = 0

        # --------------------------------------------------------------
        # Step 7: Iterative generation and regeneration
        # --------------------------------------------------------------

        while (
            len(accepted_variations) < target_count
            and current_attempt < self.max_regeneration_attempts
        ):
            if cancel_check and cancel_check():
                cancelled = True
                logger.info("Generation cancelled before attempt %d.", current_attempt + 1)
                break

            needed = target_count - len(accepted_variations)

            # Advance indices across attempts so that new scenarios
            # can be selected instead of repeating previous candidates.
            batch_start = total_generated

            logger.info(
                "Generation attempt %d/%d: "
                "needed=%d, start_index=%d",
                current_attempt + 1,
                self.max_regeneration_attempts,
                needed,
                batch_start,
            )

            # ----------------------------------------------------------
            # Step 7A: Plan variation blueprints
            # ----------------------------------------------------------

            blueprints = self.planner.plan_variations(
                analysis=analysis,
                count=needed,
                rag_context=rag_context,
                start_index=batch_start,
            )

            if len(blueprints) != needed:
                raise RuntimeError(
                    f"Planner returned {len(blueprints)} blueprints "
                    f"but {needed} were requested."
                )

            # Reuse repaired blueprints first. Any remaining positions retain
            # the fresh blueprints created for this attempt.
            repaired_count = min(len(repaired_blueprint_queue), needed)
            for repaired_index in range(repaired_count):
                blueprints[repaired_index] = repaired_blueprint_queue.pop(0)

            # ----------------------------------------------------------
            # Step 7B: Generate questions using SAME blueprints
            #         and retrieved RAG context
            # ----------------------------------------------------------

            raw_candidates = self.generator.generate_variations(
                seed=seed,
                parsed=parsed_seed,
                objective=extracted_obj,
                count=needed,
                target_domain=request.domain,
                start_index=batch_start,

                # Critical RAG integration:
                blueprints=blueprints,
                rag_context=rag_context,
            )

            total_generated += len(raw_candidates)
            current_attempt += 1

            for idx, candidate in enumerate(raw_candidates):
                if idx < len(blueprints):
                    blueprints_by_id[candidate.id] = blueprints[idx]
                integration_record = attach_generation_integration_record(
                    candidate,
                    generation_run_id=generation_run_id,
                    domain=request.domain,
                    rag_context=rag_context,
                    learning_objective=analysis.learning_objective,
                )
                self.last_integration_records.append(integration_record)

            if not raw_candidates:
                logger.warning(
                    "Generator returned no candidates on attempt %d.",
                    current_attempt,
                )
                continue

            # ----------------------------------------------------------
            # Step 8: Evaluate generated candidates
            # ----------------------------------------------------------

            for offset, candidate in enumerate(raw_candidates):
                if cancel_check and cancel_check():
                    cancelled = True
                    logger.info("Generation cancelled during validation on attempt %d.", current_attempt)
                    break

                val_result: ValidationResult = (
                    self.quality_gate.evaluate_candidate(
                        candidate=candidate,
                        seed=seed,
                        existing_variations=accepted_variations,
                        seed_bloom_level=analysis.bloom_level,
                    )
                )

                candidate.validation_result = val_result

                # ------------------------------------------------------
                # Track evaluation failures
                # ------------------------------------------------------

                if not val_result.objective_valid:
                    objective_failures += 1

                if not val_result.answer_valid:
                    answer_failures += 1

                if (
                    candidate.duplicate_result
                    and candidate.duplicate_result.is_duplicate
                ):
                    total_duplicates += 1

                # ------------------------------------------------------
                # Record fine-tuning trajectory
                # ------------------------------------------------------

                self._record_fine_tuning_data(
                    seed=seed,
                    candidate=candidate,
                    val_result=val_result,
                    bloom_level=analysis.bloom_level,
                )

                # ------------------------------------------------------
                # Step 8A: Accept valid candidate
                # ------------------------------------------------------

                if val_result.is_valid:

                    candidate_vector = (
                        self.embedding_provider.embed_text(
                            candidate.question
                        )
                    )

                    self.vector_store.add(
                        candidate.id,
                        candidate_vector,
                        {
                            "text": candidate.question,
                            "type": "variation",
                        },
                    )

                    accepted_variations.append(candidate)

                    logger.info(
                        "Candidate accepted: id=%s, accepted=%d/%d",
                        candidate.id,
                        len(accepted_variations),
                        target_count,
                    )

                # ------------------------------------------------------
                # Step 8B: Handle rejected candidate
                # ------------------------------------------------------

                else:

                    total_rejected += 1
                    rejected_variations.append(candidate)

                    logger.debug(
                        "Candidate rejected: id=%s, reasons=%s",
                        candidate.id,
                        val_result.reasons,
                    )

                    # Repair only duplicate-rejected blueprints. The repaired
                    # copy is queued and supplied to the generator on the next
                    # attempt; previously it was changed locally and discarded.
                    duplicate_is = (
                        candidate.duplicate_result.is_duplicate
                        if candidate.duplicate_result
                        else False
                    )

                    if (
                        duplicate_is
                        and hasattr(self.planner, "repair_blueprint")
                        and offset < len(blueprints)
                    ):
                        try:
                            repaired_blueprint = self.planner.repair_blueprint(
                                blueprints[offset],
                                val_result.reasons,
                            )
                            if repaired_blueprint is not None:
                                repaired_blueprint_queue.append(repaired_blueprint)

                            logger.debug(
                                "Queued repaired blueprint for candidate %s",
                                candidate.id,
                            )
                        except Exception as exc:
                            logger.warning(
                                "Blueprint repair skipped: %s",
                                exc,
                            )

                    # --------------------------------------------------
                    # Step 8C: Low-confidence review routing
                    # --------------------------------------------------

                    duplicate_is = (
                        candidate.duplicate_result.is_duplicate
                        if candidate.duplicate_result
                        else False
                    )

                    if (
                        not duplicate_is
                        and val_result.answer_valid
                        and not val_result.is_difficulty_equivalent
                    ):

                        total_low_confidence += 1

                        reasons_text = "; ".join(
                            str(r).strip() for r in (val_result.reasons or []) if str(r).strip()
                        )
                        if reasons_text.startswith("Difficulty shift flag:"):
                            review_reason = reasons_text
                        elif reasons_text:
                            review_reason = f"Difficulty shift flag: {reasons_text}"
                        else:
                            review_reason = "Difficulty shift flag"

                        review_items.append(
                            ReviewItem(
                                id=str(uuid4()),
                                variation=candidate,
                                reason=review_reason,
                                confidence_score=0.75,
                                status="pending",
                            )
                        )

                # Stop processing once the requested count is reached.
                if len(accepted_variations) >= target_count:
                    break

            if progress_callback:
                try:
                    progress_callback({
                        "stage": "VALIDATING",
                        "generated_count": total_generated,
                        "accepted_count": len(accepted_variations),
                        "rejected_count": total_rejected,
                        "requested_count": target_count,
                        "attempt": current_attempt,
                        "max_attempts": self.max_regeneration_attempts,
                    })
                except Exception:
                    pass
            if cancelled:
                break

        # --------------------------------------------------------------
        # Step 9: Assemble final generation results
        # --------------------------------------------------------------

        ranked = rank_candidates([
            {
                "candidate_id": variation.id,
                "objective": 1.0 if variation.validation_result and variation.validation_result.objective_valid else 0.0,
                "difficulty": variation.validation_result.difficulty_score.score if variation.validation_result else 0.0,
                "bloom": 1.0,
                "answer": 1.0 if variation.validation_result and variation.validation_result.answer_valid else 0.0,
                "diversity": 1.0 - (variation.duplicate_result.similarity_score if variation.duplicate_result else 0.0),
                "mandatory_valid": True,
            }
            for variation in accepted_variations
        ])
        rank_order = {item.candidate_id: index for index, item in enumerate(ranked)}
        accepted_variations.sort(key=lambda item: rank_order.get(item.id, len(rank_order)))

        elapsed_time = round(
            time.time() - start_time,
            3,
        )

        duplicate_rate = round(
            total_duplicates / max(1, total_generated),
            4,
        )

        logger.info(
            "AMYPO generation completed: "
            "generated=%d, accepted=%d, rejected=%d, "
            "duplicates=%d, duration=%.3fs",
            total_generated,
            len(accepted_variations),
            total_rejected,
            total_duplicates,
            elapsed_time,
        )

        # --------------------------------------------------------------
        # Step 10: Build API response
        # --------------------------------------------------------------

        selection_input = [{"id": v.id, "question": v.question, "score": rank_order.get(v.id, 0) / max(1, len(rank_order)), "mandatory_valid": True} for v in accepted_variations]
        selected_meta, excluded_meta = select_diverse(selection_input, target_count)
        selected_ids = {item["id"] for item in selected_meta}
        selected_variations = [v for v in accepted_variations if v.id in selected_ids]
        qt = (question_type or "quantitative").strip().lower()
        response_variations = []
        selected_candidate_map: List[dict] = []
        for variation in selected_variations[:target_count]:
            q_text, a_text = format_variation_for_question_type(
                question_text=variation.question,
                answer_key_text=variation.answer_key,
                difficulty=variation.difficulty,
                question_type=qt,
                domain=variation.domain or request.domain,
                blueprint=blueprints_by_id.get(variation.id),
                learning_objective=variation.learning_objective or analysis.learning_objective,
            )
            val = variation.validation_result
            dup = variation.duplicate_result
            selected_candidate_map.append({
                "candidate_id": variation.id,
                "question": q_text,
                "answer_key": a_text,
                "original_question": variation.question,
                "original_answer_key": variation.answer_key,
                "difficulty": variation.difficulty,
                "domain": variation.domain or request.domain,
                "learning_objective": variation.learning_objective or analysis.learning_objective,
                "duplicate_score": dup.similarity_score if dup else 0.0,
                "validation_summary": {
                    "is_valid": val.is_valid if val else True,
                    "objective_valid": val.objective_valid if val else True,
                    "answer_valid": val.answer_valid if val else True,
                    "is_difficulty_equivalent": val.is_difficulty_equivalent if val else True,
                    "difficulty_score": val.difficulty_score.score if val else variation.difficulty,
                    "blooms_level": val.difficulty_score.blooms_level if val else analysis.bloom_level,
                    "reasons": list(val.reasons) if val else [],
                } if val else None,
            })
            response_variations.append(
                VariationOutput(
                    question=q_text,
                    answer_key=a_text,
                    difficulty=variation.difficulty,
                )
            )

        self.last_accepted_variations = list(selected_variations[:target_count])
        self.last_rejected_variations = rejected_variations
        self.last_selected_candidate_map = selected_candidate_map
        self.last_blueprints_by_id = dict(blueprints_by_id)

        response = GenerationResponse(
            variations=response_variations,
            duplicate_rate=duplicate_rate,
            selection={
                "selected": selected_meta,
                "excluded": excluded_meta,
                "selected_count": len(response_variations),
                "shortfall": max(0, target_count - len(response_variations)),
                "cancelled": cancelled,
            },
        )

        # --------------------------------------------------------------
        # Step 11: Build generation metrics
        # --------------------------------------------------------------

        metrics = GenerationMetrics(
            requested_count=target_count,
            generated_count=total_generated,
            accepted_count=len(response_variations),
            rejected_count=total_rejected,
            duplicate_count=total_duplicates,
            duplicate_rate=duplicate_rate,
            low_confidence_count=total_low_confidence,
            objective_failure_count=objective_failures,
            answer_failure_count=answer_failures,
            generation_time_seconds=elapsed_time,
        )

        return response, metrics, review_items

    # ------------------------------------------------------------------
    # Fine-tuning dataset recording
    # ------------------------------------------------------------------

    def _record_fine_tuning_data(
        self,
        seed: SeedQuestion,
        candidate: QuestionVariation,
        val_result: ValidationResult,
        bloom_level: str,
    ) -> None:
        """
        Append the generation trajectory to the fine-tuning dataset.

        Recording failures must not interrupt question generation.
        """

        try:

            record = FineTuningRecord(
                seed_question=seed.text,

                blueprint={
                    "context": candidate.context_changes
                },

                generated_question=candidate.question,

                accepted=val_result.is_valid,

                rejection_reasons=val_result.reasons,

                evaluator_scores={
                    "difficulty": val_result.difficulty_score.score
                },

                answer_correctness=val_result.answer_valid,

                duplicate_score=(
                    candidate.duplicate_result.similarity_score
                    if candidate.duplicate_result
                    else 0.0
                ),

                difficulty_score=val_result.difficulty_score.score,

                bloom_level=bloom_level,

                timestamp=time.time(),
            )

            with open(
                self.dataset_path,
                "a",
                encoding="utf-8",
            ) as file:

                file.write(
                    json.dumps(record.model_dump()) + "\n"
                )

        except Exception as exc:

            logger.warning(
                "Failed to write fine-tuning record: %s",
                exc,
            )

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------

    def export_csv(
        self,
        variations: List[VariationOutput],
        file_path: str,
    ) -> None:
        """Export generated variations to CSV."""

        directory = os.path.dirname(file_path)

        if directory:
            os.makedirs(directory, exist_ok=True)

        with open(
            file_path,
            "w",
            newline="",
            encoding="utf-8",
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=[
                    "question",
                    "answer_key",
                    "difficulty",
                ],
            )

            writer.writeheader()

            for variation in variations:
                writer.writerow(
                    variation.model_dump()
                )

    # ------------------------------------------------------------------
    # JSON export
    # ------------------------------------------------------------------

    def export_json(
        self,
        variations: List[VariationOutput],
        file_path: str,
    ) -> None:
        """Export generated variations to JSON."""

        directory = os.path.dirname(file_path)

        if directory:
            os.makedirs(directory, exist_ok=True)

        with open(
            file_path,
            "w",
            encoding="utf-8",
        ) as file:

            json.dump(
                [
                    variation.model_dump()
                    for variation in variations
                ],
                file,
                indent=2,
                ensure_ascii=False,
            )
