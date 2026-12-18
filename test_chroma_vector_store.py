
from packages.common.rag_modules import (
    DocumentLoader,
    MarkdownChunker,
)

from packages.common.providers.ollama_embedding_provider import (
    OllamaEmbeddingProvider,
)

from packages.common.providers.chroma_vector_store import (
    ChromaVectorStore,
)


def main():
    print("\n========== AMYPO CHROMADB TEST ==========")

    # 1. Load the knowledge documents.
    loader = DocumentLoader(
        knowledge_base_dir="data/knowledge_base"
    )
    documents = loader.load_directory()

    # 2. Split documents into chunks.
    chunker = MarkdownChunker(
        chunk_size_chars=2000,
        overlap_chars=320,
    )
    chunks = chunker.chunk_documents(documents)

    print("Documents loaded:", len(documents))
    print("Chunks created:", len(chunks))

    assert documents, "No documents loaded."
    assert chunks, "No chunks created."

    # 3. Connect to the existing Ollama embedding model.
    embedding_provider = OllamaEmbeddingProvider(
        base_url="http://localhost:11434",
        model_name="nomic-embed-text:latest",
        expected_dimension=768,
        timeout=60.0,
    )

    # Generate embeddings in one batch.
    vectors = embedding_provider.embed_batch(
        [chunk.text for chunk in chunks]
    )

    assert len(vectors) == len(chunks)

    print("Embeddings generated:", len(vectors))
    print("Embedding dimension:", len(vectors[0]))

    # 4. Open a dedicated TEST collection.
    # This is separate from the future production knowledge store.
    store = ChromaVectorStore(
        persist_directory="data/chroma_knowledge_test",
        collection_name="kinematics_test",
        expected_dimension=768,
    )

    # Clear only this test collection before indexing.
    store.clear()

    # 5. Store every chunk and its embedding.
    for chunk, vector in zip(chunks, vectors):
        metadata = {
            **chunk.metadata,
            "text": chunk.text,
        }

        store.add(
            item_id=chunk.id,
            vector=vector,
            metadata=metadata,
        )

    print("Vectors stored:", store.count())

    assert store.count() == len(chunks)

    # 6. Reopen the same persistent collection.
    reopened_store = ChromaVectorStore(
        persist_directory="data/chroma_knowledge_test",
        collection_name="kinematics_test",
        expected_dimension=768,
    )

    print("Vectors after reopening:", reopened_store.count())

    assert reopened_store.count() == len(chunks)

    # 7. Search using a new question.
    query = (
        "Explain the difference between average "
        "speed and average velocity."
    )

    query_vector = embedding_provider.embed_text(query)

    results = reopened_store.search(
        query_vector,
        top_k=3,
    )

    print("\nRetrieved results:")

    for index, result in enumerate(results, start=1):
        print(f"\nResult {index}")
        print("ID:", result["id"])
        print("Similarity:", round(result["similarity"], 4))
        print("Source:", result["metadata"].get("source"))
        print("Content:")
        print(result["metadata"].get("text", "")[:400])

    assert results, "No search results returned."
    assert all(
        result["metadata"].get("text")
        for result in results
    ), "Retrieved document text is missing."

    print("\n========== CHROMADB TEST COMPLETED ==========")


if __name__ == "__main__":
    main()
