from dataclasses import dataclass, field
from typing import Dict

from packages.common.providers.interfaces import EmbeddingProvider
from packages.common.providers.chroma_vector_store import ChromaVectorStore
from packages.common.rag_modules.document_loader import DocumentLoader
from packages.common.rag_modules.chunker import MarkdownChunker


@dataclass(frozen=True)
class IndexingSummary:
    documents: int
    chunks: int
    inserted: int
    unchanged: int
    deleted: int
    stored: int
    # Number of chunks indexed for each domain, useful for coverage checks.
    domain_counts: Dict[str, int] = field(default_factory=dict)


class KnowledgeBaseIndexer:
    """Synchronize Markdown knowledge documents with persistent ChromaDB."""

    def __init__(
        self,
        loader: DocumentLoader,
        chunker: MarkdownChunker,
        embedding_provider: EmbeddingProvider,
        vector_store: ChromaVectorStore,
    ):
        self.loader = loader
        self.chunker = chunker
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store

    def sync(self) -> IndexingSummary:
        # 1. Load all source documents.
        documents = self.loader.load_directory()
        if not documents:
            raise RuntimeError(
                "No knowledge documents found. "
                "Refusing to synchronize an empty knowledge base."
            )

        # 2. Convert documents into stable chunks.
        chunks = self.chunker.chunk_documents(documents)
        if not chunks:
            raise RuntimeError(
                "No chunks were generated from the knowledge documents."
            )

        expected_ids = [chunk.id for chunk in chunks]
        if len(expected_ids) != len(set(expected_ids)):
            raise RuntimeError("Duplicate chunk IDs detected.")

        # Domain metadata is required for safe domain-scoped retrieval.
        domain_counts: Dict[str, int] = {}
        for chunk in chunks:
            domain = (chunk.metadata or {}).get("domain")
            if not isinstance(domain, str) or not domain.strip():
                source = (chunk.metadata or {}).get("source", "unknown source")
                raise RuntimeError(
                    f"Chunk from {source!r} has no valid 'domain' metadata. "
                    "Domain metadata is required for filtered RAG retrieval."
                )
            domain_name = domain.strip()
            domain_counts[domain_name] = domain_counts.get(domain_name, 0) + 1

        # 3. Compare expected chunk IDs against persistent storage.
        existing_ids = set(self.vector_store.get_ids())
        expected_id_set = set(expected_ids)
        missing_chunks = [chunk for chunk in chunks if chunk.id not in existing_ids]
        stale_ids = existing_ids - expected_id_set

        # 4. Embed and insert only new chunks.
        if missing_chunks:
            vectors = self.embedding_provider.embed_batch(
                [chunk.text for chunk in missing_chunks]
            )
            if len(vectors) != len(missing_chunks):
                raise RuntimeError(
                    "Embedding count does not match missing chunk count."
                )

            for chunk, vector in zip(missing_chunks, vectors):
                metadata = dict(chunk.metadata)
                metadata["text"] = chunk.text
                self.vector_store.add(
                    item_id=chunk.id,
                    vector=vector,
                    metadata=metadata,
                )

        # 5. Delete stale chunks only after all new chunks were inserted.
        if stale_ids:
            self.vector_store.delete_many(sorted(stale_ids))

        return IndexingSummary(
            documents=len(documents),
            chunks=len(chunks),
            inserted=len(missing_chunks),
            unchanged=len(chunks) - len(missing_chunks),
            deleted=len(stale_ids),
            stored=self.vector_store.count(),
            domain_counts=dict(sorted(domain_counts.items())),
        )
