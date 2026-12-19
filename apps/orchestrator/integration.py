"""Internal PS8 generation-to-RAG integration records."""

from copy import deepcopy
from typing import Optional

from packages.schemas.models import (
    GenerationIntegrationRecord,
    QuestionVariation,
    RAGKnowledgeContext,
)


def attach_generation_integration_record(
    candidate: QuestionVariation,
    *,
    generation_run_id: str,
    domain: str,
    rag_context: Optional[RAGKnowledgeContext],
    learning_objective: Optional[str] = None,
) -> GenerationIntegrationRecord:
    """Attach one isolated integration record to one internal candidate.

    Candidate-owned evidence is authoritative. The context is used only as a
    compatibility fallback for generators that have not copied Stage 1
    evidence onto the candidate yet; this function never uses shared
    ``last_rag_context`` state.
    """

    evidence = deepcopy(candidate.retrieved_evidence)
    if not evidence and rag_context is not None and rag_context.retrieved_evidence:
        evidence = deepcopy(rag_context.retrieved_evidence)
        candidate.retrieved_evidence = deepcopy(evidence)

    if evidence:
        provenance_status = "evidence_available"
    elif rag_context is None:
        provenance_status = "not_configured"
    else:
        provenance_status = rag_context.retrieval_status or "empty_or_unavailable"

    record = GenerationIntegrationRecord(
        generation_run_id=generation_run_id,
        candidate_id=candidate.id,
        question=candidate.question,
        answer_key=candidate.answer_key,
        domain=domain,
        learning_objective=learning_objective or candidate.learning_objective,
        retrieval_query=rag_context.retrieval_query if rag_context is not None else None,
        retrieved_evidence=evidence,
        provenance_status=provenance_status,
        retrieval_error=rag_context.retrieval_error if rag_context is not None else None,
    )
    candidate.integration_record = record
    return record


__all__ = ["attach_generation_integration_record"]
