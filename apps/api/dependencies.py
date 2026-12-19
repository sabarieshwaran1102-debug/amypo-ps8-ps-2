
"""
Dependency injection container for API routes.

Provides:
- MasterAgent and application services
- SQLAlchemy repositories
- Mock and Ollama model providers
- Persistent ChromaDB knowledge retrieval
- Separate duplicate-detection vector storage
"""

import logging
import re
from threading import Lock
from typing import Dict, Set

from fastapi import Depends
from sqlalchemy.orm import Session

from packages.common.config import settings
from packages.common.exceptions import ProviderError

from packages.common.providers.mock_provider import (
    MockLLMProvider,
    MockEmbeddingProvider,
    MockVectorStore,
)
from packages.common.providers.local_provider import LocalLLMProvider
from packages.common.providers.ollama_embedding_provider import (
    OllamaEmbeddingProvider,
)
from packages.common.providers.chroma_vector_store import (
    ChromaVectorStore,
)

from packages.common.rag import (
    DefaultKnowledgeContextProvider,
    InMemoryKnowledgeRetriever,
)

from packages.common.rag_modules.document_loader import DocumentLoader
from packages.common.rag_modules.chunker import MarkdownChunker
from packages.common.rag_modules.knowledge_base_indexer import (
    KnowledgeBaseIndexer,
)

from apps.api.database import (
    get_db,
    engine,
    Base,
    _run_migrations,
)
from apps.api.repository import (
    GenerationRepository,
    VerificationRepository,
    GenerationIntegrationRepository,
    RepairRepository,
)

from apps.generator.parser import DefaultQuestionParser
from apps.generator.objective import DefaultLearningObjectiveAnalyzer
from apps.generator.answer import DefaultAnswerKeyGenerator
from apps.generator.variation import DefaultVariationGenerator
from apps.generator.seed_analyzer import DefaultSeedAnalyzer
from apps.generator.planner import DefaultVariationPlanner
from apps.generator.blueprint import DefaultBlueprintGenerator
from apps.generator.solver import DefaultAnswerSolver

from apps.evaluator.difficulty import (
    DefaultDifficultyAnalyzer,
    DefaultDifficultyEquivalenceValidator,
)
from apps.evaluator.duplicate import DefaultDuplicateDetector
from apps.evaluator.answer_validator import DefaultAnswerValidator
from apps.evaluator.objective_validator import (
    DefaultLearningObjectiveConsistencyValidator,
)
from apps.evaluator.bloom import (
    DefaultBloomClassifier,
    DefaultBloomEvaluator,
)
from apps.evaluator.specialized import SpecializedQualityGate

from apps.orchestrator.agent import MasterAgent
from apps.orchestrator.interfaces import OrchestratorInterface


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------
# Database initialization
# ---------------------------------------------------------------------

Base.metadata.create_all(bind=engine)
_run_migrations()


# ---------------------------------------------------------------------
# Vector store initialization
# ---------------------------------------------------------------------

# Duplicate detection remains separate from the RAG knowledge database.
# MasterAgent can clear this store without affecting knowledge documents.
_vector_store = MockVectorStore()


# Persistent RAG knowledge stores.
# Stores are cached by embedding model and dimension.
_knowledge_stores: Dict[str, ChromaVectorStore] = {}

# Tracks which embedding configurations have been synchronized
# during the current application process.
_knowledge_indexed: Set[str] = set()

# Prevents simultaneous initialization/indexing of the same store.
_knowledge_lock = Lock()


# ---------------------------------------------------------------------
# LLM provider factory
# ---------------------------------------------------------------------

def get_llm_provider():
    """
    Create the configured LLM provider.

    Supports:
    - local / ollama
    - mock

    Does not silently fall back to MockLLMProvider when a local
    provider has been configured.
    """

    from packages.common.config import settings as _s

    provider_name = _s.llm_provider.lower()

    if provider_name in {"local", "ollama"}:
        return LocalLLMProvider(
            base_url=_s.local_base_url,
            model_name=_s.local_model,
            timeout=_s.llm_timeout,
            max_retries=_s.llm_max_retries,
        )

    if provider_name == "mock":
        return MockLLMProvider()

    raise ProviderError(
        f"Unsupported LLM provider: {_s.llm_provider!r}. "
        "Set LLM_PROVIDER to 'local' or 'mock'."
    )


# ---------------------------------------------------------------------
# Embedding provider factory
# ---------------------------------------------------------------------

def get_embedding_provider():
    """
    Create the configured embedding provider.

    Supports:
    - Ollama / local embeddings
    - Mock embeddings

    Mock embeddings cannot be combined with a real local LLM.
    """

    from packages.common.config import settings as _s

    provider_name = _s.embedding_provider.lower()

    if provider_name in {"ollama", "local"}:
        return OllamaEmbeddingProvider(
            base_url=_s.local_base_url,
            model_name=_s.embedding_model,
            expected_dimension=_s.embedding_dimension,
            timeout=_s.embedding_timeout,
        )

    if provider_name == "mock":

        if _s.llm_provider.lower() in {"local", "ollama"}:
            raise ProviderError(
                "Mock embeddings cannot be used with local/ollama "
                "generation. Set EMBEDDING_PROVIDER=ollama."
            )

        return MockEmbeddingProvider(dimension=64)

    raise ProviderError(
        f"Unsupported embedding provider: {_s.embedding_provider!r}. "
        "Set EMBEDDING_PROVIDER to 'ollama' or 'mock'."
    )


# ---------------------------------------------------------------------
# Persistent RAG knowledge retrieval factory
# ---------------------------------------------------------------------

def _get_knowledge_retriever(embedding_provider):
    """
    Get a persistent ChromaDB knowledge store and synchronize
    the local knowledge base.

    The knowledge base is indexed once per embedding configuration
    during the current application process.

    Incremental synchronization avoids re-embedding unchanged chunks.
    """

    model_name = getattr(
        embedding_provider,
        "model_name",
        embedding_provider.__class__.__name__,
    )

    dimension = (
        getattr(embedding_provider, "expected_dimension", None)
        or getattr(embedding_provider, "dimension", None)
        or settings.embedding_dimension
    )

    embedding_key = f"{model_name}:{dimension}"

    # Generate a safe ChromaDB collection name.
    safe_model_name = re.sub(
        r"[^a-zA-Z0-9_-]",
        "_",
        str(model_name),
    ).strip("_").lower()[:28] or "embedding"

    collection_name = (
        f"amypo_knowledge_{safe_model_name}_{dimension}"
    )

    with _knowledge_lock:

        # Create or reuse the persistent ChromaDB store.
        if embedding_key not in _knowledge_stores:

            _knowledge_stores[embedding_key] = ChromaVectorStore(
                persist_directory="data/chroma",
                collection_name=collection_name,
                expected_dimension=dimension,
            )

        knowledge_store = _knowledge_stores[embedding_key]

        # Synchronize the document collection once per process.
        if embedding_key not in _knowledge_indexed:

            loader = DocumentLoader(
                knowledge_base_dir="data/knowledge_base"
            )

            chunker = MarkdownChunker(
                chunk_size_chars=2000,
                overlap_chars=320,
            )

            indexer = KnowledgeBaseIndexer(
                loader=loader,
                chunker=chunker,
                embedding_provider=embedding_provider,
                vector_store=knowledge_store,
            )

            summary = indexer.sync()

            logger.info(
                "AMYPO knowledge base synchronized: "
                "documents=%d, chunks=%d, inserted=%d, "
                "unchanged=%d, deleted=%d, stored=%d",
                summary.documents,
                summary.chunks,
                summary.inserted,
                summary.unchanged,
                summary.deleted,
                summary.stored,
            )

            _knowledge_indexed.add(embedding_key)

    # Return a retriever using the existing AMYPO interface.
    return InMemoryKnowledgeRetriever(
        embedding_provider,
        knowledge_store,
    )


# ---------------------------------------------------------------------
# MasterAgent factory
# ---------------------------------------------------------------------

def get_orchestrator() -> OrchestratorInterface:
    """
    Construct and configure the AMYPO MasterAgent.

    Uses:
    - Configured LLM provider
    - Configured embedding provider
    - Persistent ChromaDB knowledge retrieval
    - Separate duplicate-detection vector storage
    """

    llm = get_llm_provider()
    embedding_provider = get_embedding_provider()

    # -------------------------------------------------------------
    # Seed analysis
    # -------------------------------------------------------------

    parser = DefaultQuestionParser(
        llm_provider=llm
    )

    objective_analyzer = DefaultLearningObjectiveAnalyzer(
        llm_provider=llm
    )

    seed_analyzer = DefaultSeedAnalyzer(
        parser=parser,
        objective_analyzer=objective_analyzer,
        llm_provider=llm,
    )

    # -------------------------------------------------------------
    # RAG knowledge retrieval
    # -------------------------------------------------------------

    knowledge_retriever = _get_knowledge_retriever(
        embedding_provider
    )

    knowledge_provider = DefaultKnowledgeContextProvider(
        retriever=knowledge_retriever
    )

    # -------------------------------------------------------------
    # Question planning and generation
    # -------------------------------------------------------------

    planner = DefaultVariationPlanner()

    blueprint_generator = DefaultBlueprintGenerator()

    solver = DefaultAnswerSolver()

    answer_generator = DefaultAnswerKeyGenerator(
        llm_provider=llm,
        solver=solver,
    )

    generator = DefaultVariationGenerator(
        llm_provider=llm,
        answer_generator=answer_generator,
        blueprint_generator=blueprint_generator,
    )

    # -------------------------------------------------------------
    # Evaluation components
    # -------------------------------------------------------------

    diff_analyzer = DefaultDifficultyAnalyzer()

    equiv_validator = DefaultDifficultyEquivalenceValidator()

    # IMPORTANT:
    # Duplicate detection continues using its own vector store.
    # It never shares the persistent RAG knowledge collection.
    dup_detector = DefaultDuplicateDetector(
        embedding_provider=embedding_provider,
        vector_store=_vector_store,
    )

    ans_validator = DefaultAnswerValidator()

    obj_validator = DefaultLearningObjectiveConsistencyValidator()

    bloom_evaluator = DefaultBloomEvaluator(
        classifier=DefaultBloomClassifier()
    )

    quality_gate = SpecializedQualityGate(
        objective_validator=obj_validator,
        answer_validator=ans_validator,
        difficulty_analyzer=diff_analyzer,
        equivalence_validator=equiv_validator,
        duplicate_detector=dup_detector,
        bloom_evaluator=bloom_evaluator,
    )

    # -------------------------------------------------------------
    # MasterAgent construction
    # -------------------------------------------------------------

    agent = MasterAgent(
        seed_analyzer=seed_analyzer,
        knowledge_provider=knowledge_provider,
        planner=planner,
        generator=generator,
        answer_solver=solver,
        answer_generator=answer_generator,
        quality_gate=quality_gate,
        duplicate_detector=dup_detector,
        embedding_provider=embedding_provider,
        vector_store=_vector_store,
    )

    return agent


# ---------------------------------------------------------------------
# Repository dependency
# ---------------------------------------------------------------------

def get_repository(
    db: Session = Depends(get_db),
) -> GenerationRepository:
    """Provide a GenerationRepository bound to the current DB session."""

    return GenerationRepository(db)


def get_verification_repository(
    db: Session = Depends(get_db),
) -> VerificationRepository:
    return VerificationRepository(db)


def get_generation_integration_repository(
    db: Session = Depends(get_db),
) -> GenerationIntegrationRepository:
    return GenerationIntegrationRepository(db)

def get_repair_repository(db: Session = Depends(get_db)) -> RepairRepository:
    return RepairRepository(db)
