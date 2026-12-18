
from packages.common.rag_modules.document_loader import DocumentLoader
from packages.common.rag_modules.chunker import MarkdownChunker
from packages.common.rag_modules.knowledge_base_indexer import (
    KnowledgeBaseIndexer,
)

from packages.common.providers.ollama_embedding_provider import (
    OllamaEmbeddingProvider,
)

from packages.common.providers.chroma_vector_store import (
    ChromaVectorStore,
)


def main():
    print("\n========== AMYPO KNOWLEDGE INDEXER TEST ==========")

    loader = DocumentLoader(
        knowledge_base_dir="data/knowledge_base"
    )

    chunker = MarkdownChunker(
        chunk_size_chars=2000,
        overlap_chars=320,
    )

    embedding_provider = OllamaEmbeddingProvider(
        base_url="http://localhost:11434",
        model_name="nomic-embed-text:latest",
        expected_dimension=768,
    )

    store = ChromaVectorStore(
        persist_directory="data/chroma_knowledge_test",
        collection_name="kinematics_indexer_test",
        expected_dimension=768,
    )

    indexer = KnowledgeBaseIndexer(
        loader=loader,
        chunker=chunker,
        embedding_provider=embedding_provider,
        vector_store=store,
    )

    # First synchronization.
    first = indexer.sync()

    print("\nFirst synchronization:")
    print(first)

    assert first.documents == 45
    assert first.chunks == 55
    assert first.inserted + first.unchanged == 55
    assert first.stored == 55

    # Second synchronization should not embed unchanged chunks again.
    second = indexer.sync()

    print("\nSecond synchronization:")
    print(second)

    assert second.documents == 45
    assert second.chunks == 55
    assert second.inserted == 0
    assert second.unchanged == 55
    assert second.deleted == 0
    assert second.stored == 55

    print("\n========== TEST COMPLETED ==========")


if __name__ == "__main__":
    main()
