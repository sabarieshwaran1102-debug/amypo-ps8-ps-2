"""Tests that AMYPO RAG retrieval never mixes academic domains."""

import pytest

from packages.common.providers.mock_provider import MockEmbeddingProvider, MockVectorStore
from packages.common.rag import (
    DefaultKnowledgeContextProvider,
    InMemoryKnowledgeRetriever,
    canonical_domain,
)


DOMAIN_DOCUMENTS = {
    "Physics": "Physics kinematics: average velocity equals displacement divided by elapsed time.",
    "Electrical Engineering": "Electrical Engineering: Ohm's law states voltage equals current times resistance.",
    "Chemistry": "Chemistry stoichiometry: percentage yield equals actual yield divided by theoretical yield times 100.",
    "Computer Science": "Computer Science algorithms: Big O describes asymptotic growth with input size.",
    "Mathematics": "Mathematics proportions: equivalent ratios can be solved by cross multiplication.",
}


@pytest.fixture
def domain_retriever():
    embeddings = MockEmbeddingProvider(dimension=64)
    store = MockVectorStore()
    for index, (domain, text) in enumerate(DOMAIN_DOCUMENTS.items()):
        store.add(
            item_id=f"domain-doc-{index}",
            vector=embeddings.embed_text(text),
            metadata={
                "domain": domain,
                "source": f"{domain}/test.md",
                "text": text,
            },
        )
    return InMemoryKnowledgeRetriever(embeddings, store)


def test_retrieval_returns_only_requested_domain(domain_retriever):
    for domain in DOMAIN_DOCUMENTS:
        results = domain_retriever.retrieve(
            query=f"core concepts and worked examples for {domain}",
            top_k=5,
            domain=domain,
        )
        assert results, f"No results returned for {domain}"
        assert all(
            result["metadata"].get("domain") == domain
            for result in results
        ), f"Cross-domain result returned for {domain}: {results}"


def test_context_provider_uses_requested_domain(domain_retriever):
    provider = DefaultKnowledgeContextProvider(retriever=domain_retriever)

    for domain in DOMAIN_DOCUMENTS:
        context = provider.get_context(domain=domain, topic="core concepts")
        assert context.taxonomy["domain"] == domain
        assert context.benchmark_examples
        retrieved = context.benchmark_examples[-1]
        assert DOMAIN_DOCUMENTS[domain] == retrieved
        for other_domain, other_text in DOMAIN_DOCUMENTS.items():
            if other_domain != domain:
                assert other_text not in context.benchmark_examples


def test_domain_aliases_are_normalised():
    assert canonical_domain("EE") == "Electrical Engineering"
    assert canonical_domain("CS") == "Computer Science"
    assert canonical_domain("math") == "Mathematics"
    assert canonical_domain("chem") == "Chemistry"


def test_retrieval_without_domain_remains_backward_compatible(domain_retriever):
    results = domain_retriever.retrieve(
        query="general academic concepts",
        top_k=2,
    )
    assert len(results) <= 2
    assert results


def test_chroma_metadata_filter(tmp_path):
    """Exercise the real Chroma where-clause when ChromaDB is installed."""
    chromadb = pytest.importorskip("chromadb")
    from packages.common.providers.chroma_vector_store import ChromaVectorStore

    del chromadb  # Import check only; ChromaVectorStore owns the client.
    embeddings = MockEmbeddingProvider(dimension=64)
    store = ChromaVectorStore(
        persist_directory=str(tmp_path / "chroma-domain-filter"),
        collection_name="domain_filter_test",
        expected_dimension=64,
    )

    for index, (domain, text) in enumerate(DOMAIN_DOCUMENTS.items()):
        store.add(
            item_id=f"chroma-domain-doc-{index}",
            vector=embeddings.embed_text(text),
            metadata={"domain": domain, "source": f"{domain}/test.md", "text": text},
        )

    query_vector = embeddings.embed_text("Ohm law voltage current resistance")
    results = store.search(
        query_vector,
        top_k=5,
        where={"domain": "Electrical Engineering"},
    )

    assert results
    assert all(
        result["metadata"].get("domain") == "Electrical Engineering"
        for result in results
    )
