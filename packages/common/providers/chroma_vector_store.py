from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

import chromadb

from packages.common.providers.interfaces import VectorStore


class ChromaVectorStore(VectorStore):
    """Persistent ChromaDB vector store used by AMYPO's RAG knowledge base.

    Embeddings are generated externally by AMYPO's EmbeddingProvider. This
    class stores and searches vectors and supports Chroma metadata filters so
    callers can restrict retrieval to one academic domain.
    """

    def __init__(
        self,
        persist_directory: str = "data/chroma",
        collection_name: str = "amypo_knowledge",
        expected_dimension: Optional[int] = 768,
    ) -> None:
        if expected_dimension is not None and expected_dimension <= 0:
            raise ValueError("expected_dimension must be positive.")

        self.persist_directory = Path(persist_directory)
        self.persist_directory.mkdir(parents=True, exist_ok=True)

        self.collection_name = collection_name
        self.expected_dimension = expected_dimension
        self.client = chromadb.PersistentClient(path=str(self.persist_directory))
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def _validate_vector(self, vector: List[float]) -> List[float]:
        """Validate embedding values and dimensions before calling ChromaDB."""
        if not isinstance(vector, list) or not vector:
            raise ValueError("Embedding vector must be a non-empty list.")

        validated: List[float] = []
        for value in vector:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("Embedding values must be numeric.")
            number = float(value)
            if not math.isfinite(number):
                raise ValueError("Embedding values must be finite.")
            validated.append(number)

        if (
            self.expected_dimension is not None
            and len(validated) != self.expected_dimension
        ):
            raise ValueError(
                f"Expected {self.expected_dimension} dimensions, "
                f"received {len(validated)}."
            )
        return validated

    @staticmethod
    def _prepare_metadata(
        metadata: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Convert metadata to Chroma-compatible scalar values."""
        prepared: Dict[str, Any] = {}

        for key, value in (metadata or {}).items():
            if value is None:
                continue
            key = str(key)

            if isinstance(value, bool):
                prepared[key] = value
            elif isinstance(value, int):
                prepared[key] = value
            elif isinstance(value, float):
                if math.isfinite(value):
                    prepared[key] = value
            elif isinstance(value, str):
                prepared[key] = value
            else:
                prepared[key] = json.dumps(
                    value,
                    ensure_ascii=False,
                    default=str,
                )

        if not prepared:
            prepared["_amypo_record"] = True
        return prepared

    @staticmethod
    def _validate_where(where: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Validate a simple Chroma metadata where-clause."""
        if where is None:
            return None
        if not isinstance(where, dict) or not where:
            raise ValueError("where must be a non-empty metadata filter dictionary.")

        for key, value in where.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError("Metadata filter keys must be non-empty strings.")
            if isinstance(value, (dict, list)):
                raise ValueError(
                    "Metadata filters in this VectorStore support scalar values only."
                )
            if value is None:
                raise ValueError("Metadata filter values cannot be None.")
        return where

    def add(
        self,
        item_id: str,
        vector: List[float],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Insert or update a vector using its stable ID."""
        if not isinstance(item_id, str) or not item_id.strip():
            raise ValueError("item_id must be a non-empty string.")

        validated_vector = self._validate_vector(vector)
        source_metadata = dict(metadata or {})
        document_text = source_metadata.pop("text", None)
        chroma_metadata = self._prepare_metadata(source_metadata)

        arguments: Dict[str, Any] = {
            "ids": [item_id],
            "embeddings": [validated_vector],
            "metadatas": [chroma_metadata],
        }
        if document_text is not None:
            arguments["documents"] = [str(document_text)]

        # Stable IDs make repeated indexing idempotent.
        self.collection.upsert(**arguments)

    def search(
        self,
        vector: List[float],
        top_k: int = 5,
        where: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Return nearest vectors, optionally restricted by metadata.

        Example domain filter:
            store.search(query_vector, top_k=3, where={"domain": "Chemistry"})
        """
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
            raise ValueError("top_k must be a positive integer.")

        validated_vector = self._validate_vector(vector)
        where = self._validate_where(where)
        current_count = self.collection.count()
        if current_count == 0:
            return []

        query_arguments: Dict[str, Any] = {
            "query_embeddings": [validated_vector],
            "n_results": min(top_k, current_count),
            "include": ["metadatas", "documents", "distances"],
        }
        if where is not None:
            query_arguments["where"] = where

        response = self.collection.query(**query_arguments)
        ids = response.get("ids", [[]])[0] or []
        metadatas = response.get("metadatas", [[]])[0] or []
        documents = response.get("documents", [[]])[0] or []
        distances = response.get("distances", [[]])[0] or []

        results: List[Dict[str, Any]] = []
        for index, item_id in enumerate(ids):
            metadata = dict(metadatas[index] or {}) if index < len(metadatas) else {}
            document_text = documents[index] if index < len(documents) else None
            if document_text is not None:
                metadata["text"] = document_text

            distance = float(distances[index]) if index < len(distances) else 1.0
            similarity = max(0.0, min(1.0, 1.0 - distance))
            results.append(
                {
                    "id": item_id,
                    "similarity": similarity,
                    "metadata": metadata,
                }
            )
        return results

    def clear(self) -> None:
        """Delete all records from this collection."""
        self.client.delete_collection(name=self.collection_name)
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def count(self) -> int:
        """Return the total number of stored vectors."""
        return self.collection.count()

    def get_ids(self) -> List[str]:
        """Return IDs of all stored chunks."""
        response = self.collection.get(include=["metadatas"])
        return response.get("ids", []) or []

    def delete_many(self, item_ids: List[str]) -> None:
        """Delete selected chunks."""
        valid_ids = [
            item_id
            for item_id in item_ids
            if isinstance(item_id, str) and item_id.strip()
        ]
        if valid_ids:
            self.collection.delete(ids=valid_ids)
