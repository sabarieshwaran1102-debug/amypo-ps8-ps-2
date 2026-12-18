
from collections import Counter

from packages.common.rag_modules import (
    DocumentLoader,
    MarkdownChunker,
)


def main():
    loader = DocumentLoader(
        knowledge_base_dir="data/knowledge_base"
    )

    documents = loader.load_directory()

    chunker = MarkdownChunker(
        chunk_size_chars=2000,
        overlap_chars=320,
    )

    chunks = chunker.chunk_documents(documents)

    print("\n========== AMYPO CHUNKER TEST ==========")

    print("Documents loaded:", len(documents))
    print("Total chunks created:", len(chunks))

    assert documents, "No documents were loaded."
    assert chunks, "No chunks were created."

    # Every chunk should contain text and source information.
    for chunk in chunks:
        assert chunk.text.strip()
        assert chunk.metadata.get("document_id")
        assert chunk.metadata.get("source")
        assert len(chunk.text) <= chunker.chunk_size_chars

    # Chunk IDs must be unique.
    chunk_ids = [chunk.id for chunk in chunks]
    assert len(chunk_ids) == len(set(chunk_ids))

    # Confirm every loaded document was represented.
    loaded_sources = {
        doc.metadata["source"] for doc in documents
    }

    chunked_sources = {
        chunk.metadata["source"] for chunk in chunks
    }

    assert loaded_sources.issubset(chunked_sources)

    source_counts = Counter(
        chunk.metadata["source"] for chunk in chunks
    )

    print("\nChunks per document:")

    for source, count in sorted(source_counts.items()):
        print(f"{source}: {count} chunks")

    print("\nFirst chunk preview:")
    print(chunks[0].text[:500])

    print("\nFirst chunk metadata:")
    print(chunks[0].metadata)

    print("\n========== TEST COMPLETED ==========")


if __name__ == "__main__":
    main()
