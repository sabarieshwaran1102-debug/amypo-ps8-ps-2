"""AMYPO's local Retrieval-Augmented Generation knowledge layer.

Knowledge retrieval is scoped to the requested academic domain. ChromaDB uses
metadata filtering at query time; simpler in-memory VectorStore implementations
are supported through a safe metadata-filtering fallback.
"""

from abc import ABC, abstractmethod
from collections import OrderedDict
from copy import deepcopy
import inspect
from threading import Lock
import time
from typing import Any, Dict, List, Optional

from packages.schemas.models import RAGKnowledgeContext
from packages.common.providers.interfaces import EmbeddingProvider, VectorStore


BLOOM_DEFINITIONS = {
    "Remember": "Recall facts and basic concepts (define, list, state, identify).",
    "Understand": "Explain ideas or concepts (describe, summarize, interpret, classify).",
    "Apply": "Use information in new situations (calculate, compute, solve, apply).",
    "Analyze": "Draw connections among ideas (analyze, compare, contrast, differentiate).",
    "Evaluate": "Justify a stand or decision (evaluate, critique, judge, assess).",
    "Create": "Produce new or original work (design, construct, formulate, synthesize).",
}


DOMAIN_ALIASES = {
    "physics": "Physics",
    "electrical engineering": "Electrical Engineering",
    "electrical": "Electrical Engineering",
    "ee": "Electrical Engineering",
    "circuits": "Electrical Engineering",
    "chemistry": "Chemistry",
    "chem": "Chemistry",
    "computer science": "Computer Science",
    "computer": "Computer Science",
    "cs": "Computer Science",
    "algorithms": "Computer Science",
    "mathematics": "Mathematics",
    "mathematics and statistics": "Mathematics",
    "math": "Mathematics",
    "maths": "Mathematics",
}


def canonical_domain(domain: Optional[str]) -> Optional[str]:
    """Map common domain aliases to the exact labels stored in chunk metadata."""
    if domain is None:
        return None
    key = " ".join(str(domain).strip().lower().replace("_", " ").replace("-", " ").split())
    return DOMAIN_ALIASES.get(key, str(domain).strip())


DIFFICULTY_RUBRICS = {
    "Physics": {
        "easy": "Direct one-step substitution using a familiar motion formula (0.1–0.35).",
        "medium": "Two-step kinematics, graph interpretation, or unit conversion (0.36–0.65).",
        "hard": "Multi-stage motion analysis, signed quantities, or linked equations (0.66–1.0).",
    },
    "Electrical Engineering": {
        "easy": "Direct one-step calculation using Ohm's law or electrical power (0.1–0.35).",
        "medium": "Series/parallel equivalent resistance or a two-step circuit calculation (0.36–0.65).",
        "hard": "Multi-stage DC network analysis or combined power, energy, and circuit constraints (0.66–1.0).",
    },
    "Chemistry": {
        "easy": "Direct mole, molar-mass, or percentage-yield calculation (0.1–0.35).",
        "medium": "Balanced-equation stoichiometry or limiting-reactant calculation (0.36–0.65).",
        "hard": "Multi-stage stoichiometry involving limiting reactants, excess quantities, and yield (0.66–1.0).",
    },
    "Computer Science": {
        "easy": "Identify a basic operation count or a familiar Big-O class (0.1–0.35).",
        "medium": "Analyze nested loops, searching, sorting, or a standard recurrence (0.36–0.65).",
        "hard": "Compare algorithmic approaches or justify complexity under multiple constraints (0.66–1.0).",
    },
    "Mathematics": {
        "easy": "Simplify a ratio or calculate a direct unit rate (0.1–0.35).",
        "medium": "Solve a proportion or a direct/inverse variation problem (0.36–0.65).",
        "hard": "Translate a multi-step context into proportional relationships and justify the model (0.66–1.0).",
    },
}


DOMAIN_BENCHMARK_EXAMPLES = {
    "Physics": [
        "A cyclist travels 240 m in 12 s. Calculate the average speed.",
    ],
    "Electrical Engineering": [
        "A 12 V supply is connected across a 6 Ω resistor. Calculate the current using Ohm's law.",
    ],
    "Chemistry": [
        "A reaction produces 18 g of product when the theoretical yield is 20 g. Calculate the percentage yield.",
    ],
    "Computer Science": [
        "An algorithm performs 5n + 12 operations. State its asymptotic Big-O complexity and justify the dominant term.",
    ],
    "Mathematics": [
        "A quantity is divided in the ratio 3:5. If the total is 40, calculate each share.",
    ],
}


DOMAIN_GENERATION_PATTERNS = {
    "Physics": [
        "Use a physically meaningful motion scenario and preserve direction and SI units where relevant.",
        "Vary the requested kinematics quantity only when the supplied formula and values support it.",
        "Distinguish distance from displacement and speed from velocity when the topic requires it.",
    ],
    "Electrical Engineering": [
        "Identify the circuit configuration and use consistent voltage, current, and resistance units.",
        "Use Ohm's law or the appropriate series/parallel and power relationship for the stated circuit.",
        "Do not apply a simple resistor model to a component unless the assumptions are stated.",
    ],
    "Chemistry": [
        "Use balanced equations and distinguish coefficients, subscripts, moles, and masses.",
        "Identify the limiting reactant before calculating theoretical product when amounts are supplied.",
        "State whether a requested yield is actual, theoretical, or percentage yield.",
    ],
    "Computer Science": [
        "Define the input size and the basic operation being counted.",
        "Distinguish exact operation counts from asymptotic Big-O classification.",
        "State assumptions such as average-case or worst-case behaviour when relevant.",
    ],
    "Mathematics": [
        "Preserve the order and units of quantities when forming a ratio.",
        "Identify whether a relationship is a proportion, direct variation, or inverse variation.",
        "Check calculated values in the original relationship and state non-zero denominator restrictions.",
    ],
}


class Retriever(ABC):
    """Abstract interface for domain-aware knowledge retrieval."""

    @abstractmethod
    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        domain: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Retrieve relevant knowledge, restricted to domain when provided."""
        raise NotImplementedError


class KnowledgeContextProvider(ABC):
    """Abstract interface for building RAG contexts."""

    @abstractmethod
    def get_context(
        self,
        domain: str,
        topic: Optional[str] = None,
        bloom_level: Optional[str] = None,
    ) -> RAGKnowledgeContext:
        raise NotImplementedError


def _metadata_domain_matches(metadata: Dict[str, Any], target_domain: str) -> bool:
    stored_domain = metadata.get("domain")
    return canonical_domain(stored_domain) == target_domain


def _search_store(
    vector_store: VectorStore,
    vector: List[float],
    top_k: int,
    domain: Optional[str],
) -> List[Dict[str, Any]]:
    """Search a VectorStore with a server-side filter when supported.

    ChromaVectorStore exposes an optional ``where`` argument and applies the
    filter before nearest-neighbour ranking. The MockVectorStore and older
    compatible stores do not; for those, retrieve their available candidates
    and apply the same exact-domain check locally.
    """
    target_domain = canonical_domain(domain)
    search_method = vector_store.search

    if target_domain is None:
        return search_method(vector, top_k=top_k)

    try:
        parameters = inspect.signature(search_method).parameters
        supports_where = "where" in parameters or any(
            parameter.kind == inspect.Parameter.VAR_KEYWORD
            for parameter in parameters.values()
        )
    except (TypeError, ValueError):
        supports_where = False

    if supports_where:
        return search_method(
            vector,
            top_k=top_k,
            where={"domain": target_domain},
        )

    # Compatibility fallback for test doubles and third-party VectorStores.
    count_method = getattr(vector_store, "count", None)
    if callable(count_method):
        try:
            candidate_count = int(count_method())
        except Exception:
            candidate_count = top_k * 100
    else:
        items = getattr(vector_store, "_items", None)
        candidate_count = len(items) if isinstance(items, dict) else top_k * 100

    candidates = search_method(
        vector,
        top_k=max(top_k, candidate_count),
    )
    filtered = [
        result
        for result in candidates
        if _metadata_domain_matches(result.get("metadata") or {}, target_domain)
    ]
    return filtered[:top_k]


class DefaultRetriever(Retriever):
    """Local vector-store retriever with optional domain filtering."""

    def __init__(self, embedding_provider: EmbeddingProvider, vector_store: VectorStore):
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        domain: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        results, _error = self.retrieve_with_status(query, top_k=top_k, domain=domain)
        return results

    def retrieve_with_status(
        self,
        query: str,
        top_k: int = 3,
        domain: Optional[str] = None,
    ) -> tuple[List[Dict[str, Any]], Optional[str]]:
        if not query or not query.strip() or top_k <= 0:
            return [], None
        try:
            vector = self.embedding_provider.embed_text(query)
            return _search_store(self.vector_store, vector, top_k, domain), None
        except Exception as exc:
            return [], f"{type(exc).__name__}: {exc}"


class InMemoryKnowledgeRetriever(Retriever):
    """Ingest and retrieve approved knowledge through AMYPO provider interfaces."""

    def __init__(self, embedding_provider: EmbeddingProvider, vector_store: VectorStore):
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store

    def ingest_document(
        self,
        document_id: str,
        text: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        if not text or not text.strip():
            raise ValueError("Knowledge document text cannot be empty.")
        vector = self.embedding_provider.embed_text(text)
        self.vector_store.add(
            document_id,
            vector,
            {**(metadata or {}), "text": text},
        )

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        domain: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        results, _error = self.retrieve_with_status(query, top_k=top_k, domain=domain)
        return results

    def retrieve_with_status(
        self,
        query: str,
        top_k: int = 3,
        domain: Optional[str] = None,
    ) -> tuple[List[Dict[str, Any]], Optional[str]]:
        if not query or not query.strip() or top_k <= 0:
            return [], None
        try:
            vector = self.embedding_provider.embed_text(query)
            return _search_store(self.vector_store, vector, top_k, domain), None
        except Exception as exc:
            return [], f"{type(exc).__name__}: {exc}"


class DefaultKnowledgeContextProvider(KnowledgeContextProvider):
    """Build domain-grounded RAG context for the question generator."""

    def __init__(self, retriever: Optional[Retriever] = None, cache_ttl_seconds: float = 300.0, cache_max_size: int = 64):
        self.retriever = retriever
        self._cache_ttl = float(cache_ttl_seconds)
        self._cache_max = max(0, int(cache_max_size))
        self._cache_lock = Lock()
        self._cache: "OrderedDict[tuple[str, str, str], tuple[float, RAGKnowledgeContext]]" = OrderedDict()

    def clear_cache(self) -> None:
        with self._cache_lock:
            self._cache.clear()

    def get_context(
        self,
        domain: str,
        topic: Optional[str] = None,
        bloom_level: Optional[str] = None,
    ) -> RAGKnowledgeContext:
        canonical = canonical_domain(domain) or str(domain).strip()
        level = bloom_level or "Apply"
        cache_key = (canonical, (topic or "").strip().casefold(), level.casefold())

        if self.retriever is not None and self._cache_ttl > 0 and self._cache_max > 0:
            now = time.monotonic()
            with self._cache_lock:
                entry = self._cache.get(cache_key)
                if entry is not None and (now - entry[0]) < self._cache_ttl:
                    self._cache.move_to_end(cache_key)
                    return deepcopy(entry[1])
                if entry is not None:
                    self._cache.pop(cache_key, None)

        rubric = DIFFICULTY_RUBRICS.get(
            canonical,
            {
                "easy": "Single-step use of a clearly stated core principle (0.1–0.35).",
                "medium": "A standard multi-step application of the domain principle (0.36–0.65).",
                "hard": "A multi-stage problem requiring justified decisions or linked concepts (0.66–1.0).",
            },
        )

        # Keep the fallback examples domain-specific. Physics examples must
        # never be injected into an EE, Chemistry, CS, or Mathematics prompt.
        benchmark_examples = list(
            DOMAIN_BENCHMARK_EXAMPLES.get(
                canonical,
                [f"Apply a core {canonical} principle to a clearly stated practical situation."],
            )
        )

        retrieved: List[Dict[str, Any]] = []
        retrieval_query: Optional[str] = None
        retrieval_status = "not_configured"
        retrieval_error: Optional[str] = None
        if self.retriever is not None:
            retrieval_query = (
                f"{canonical} {topic or ''} {level} relevant concepts "
                "definitions formulas worked examples and question-generation guidance"
            )
            status_retrieval = getattr(self.retriever, "retrieve_with_status", None)
            if callable(status_retrieval):
                retrieved, retrieval_error = status_retrieval(
                    query=retrieval_query,
                    top_k=3,
                    domain=canonical,
                )
                retrieval_status = "failed" if retrieval_error else "available" if retrieved else "empty"
            else:
                # Preserve legacy third-party behavior: exceptions still
                # propagate, while list-only providers cannot distinguish an
                # empty result from an internally swallowed retrieval failure.
                retrieved = self.retriever.retrieve(
                    query=retrieval_query,
                    top_k=3,
                    domain=canonical,
                )

        # Keep original retriever records, including IDs, similarity and source
        # metadata, alongside the legacy text-only prompt representation.
        retrieved_evidence = [
            deepcopy(item)
            for item in retrieved
            if isinstance(item, dict)
            and _metadata_domain_matches(item.get("metadata") or {}, canonical)
        ]
        if callable(getattr(self.retriever, "retrieve_with_status", None)):
            retrieval_status = (
                "failed" if retrieval_error
                else "available" if retrieved_evidence
                else "empty"
            )
        retrieved_text = [
            str(item.get("metadata", {}).get("text", ""))
            for item in retrieved_evidence
            if item.get("metadata", {}).get("text")
        ]
        if self.retriever is not None and not callable(getattr(self.retriever, "retrieve_with_status", None)):
            # Maintain an explicit ambiguity state for legacy list-only
            # providers that may catch their own exceptions.
            retrieval_status = "available" if retrieved_evidence else "empty_or_unavailable"

        patterns = DOMAIN_GENERATION_PATTERNS.get(
            canonical,
            [
                f"Use accurate terminology and established principles from {canonical}.",
                "Preserve the stated learning objective and all supplied constraints.",
                "Do not introduce unsupported facts, data, or formulas.",
            ],
        )

        context = RAGKnowledgeContext(
            taxonomy={"domain": canonical, "topic": topic or "General STEM"},
            topic_info=(
                f"Core principles of {topic or canonical} within the {canonical} domain. "
                "Use the domain-filtered knowledge passages as the factual source."
            ),
            difficulty_rubric=rubric,
            bloom_definitions=BLOOM_DEFINITIONS,
            generation_patterns=patterns,
            # Retrieved items follow the fallback example so downstream code
            # that takes the last few examples prioritises retrieved passages.
            benchmark_examples=benchmark_examples + retrieved_text,
            retrieved_evidence=retrieved_evidence,
            retrieval_query=retrieval_query,
            retrieval_status=retrieval_status,
            retrieval_error=retrieval_error,
        )
        # Cache only successful non-empty retrievals; never cache failures or empty errors.
        if (
            self.retriever is not None
            and self._cache_ttl > 0
            and self._cache_max > 0
            and retrieval_status == "available"
            and not retrieval_error
        ):
            with self._cache_lock:
                self._cache[cache_key] = (time.monotonic(), deepcopy(context))
                self._cache.move_to_end(cache_key)
                while len(self._cache) > self._cache_max:
                    self._cache.popitem(last=False)
        return context
