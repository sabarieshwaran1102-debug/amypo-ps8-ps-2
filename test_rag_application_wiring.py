
from apps.api.dependencies import (
    get_embedding_provider,
    _get_knowledge_retriever,
)


def main():
    print("\n========== AMYPO RAG APPLICATION TEST ==========")

    # Use the embedding provider configured for AMYPO.
    embedding_provider = get_embedding_provider()

    # Initialize persistent knowledge retrieval.
    retriever = _get_knowledge_retriever(embedding_provider)

    # A second call should reuse the same store.
    retriever_again = _get_knowledge_retriever(embedding_provider)

    assert retriever.vector_store is retriever_again.vector_store

    print("Persistent store reused: OK")
    print("Stored knowledge chunks:", retriever.vector_store.count())

    # Test retrieval from actual Physics knowledge.
    query = (
        "Explain the difference between average speed "
        "and average velocity."
    )

    results = retriever.retrieve(query, top_k=3)

    print("\nRetrieved results:")

    for index, result in enumerate(results, start=1):
        print(f"\nResult {index}")
        print("Similarity:", round(result["similarity"], 4))
        print("Source:", result["metadata"].get("source"))
        print("Preview:", result["metadata"].get("text", "")[:250])

    assert results, "No RAG results returned."

    assert any(
        "speed_and_velocity" in result["metadata"].get("source", "")
        for result in results
    ), "Expected speed and velocity document was not retrieved."

    print("\n========== TEST COMPLETED ==========")


if __name__ == "__main__":
    main()
