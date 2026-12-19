"""
Ollama Embedding Provider — nomic-embed-text (or any Ollama embedding model).

Error handling
--------------
* URLError       → ProviderError (Ollama not running)
* HTTPError 404  → ProviderError with pull hint
* Non-numeric / non-finite values in vector → ProviderError
* Dimension mismatch → ProviderError
* Empty input text → ProviderError
"""

from collections import OrderedDict
import json
import math
from threading import Lock
import urllib.error
import urllib.request
from typing import List, Optional

from packages.common.exceptions import ProviderError
from packages.common.providers.interfaces import EmbeddingProvider

_EMBED_CACHE_LOCK = Lock()
_EMBED_CACHE: "OrderedDict[tuple[str, Optional[int], str], List[float]]" = OrderedDict()
_EMBED_CACHE_MAX = 512
_EMBED_CACHE_HITS = 0
_EMBED_CACHE_MISSES = 0


def clear_embedding_cache() -> None:
    global _EMBED_CACHE_HITS, _EMBED_CACHE_MISSES
    with _EMBED_CACHE_LOCK:
        _EMBED_CACHE.clear()
        _EMBED_CACHE_HITS = 0
        _EMBED_CACHE_MISSES = 0


def embedding_cache_stats() -> dict:
    with _EMBED_CACHE_LOCK:
        return {
            "size": len(_EMBED_CACHE),
            "max_size": _EMBED_CACHE_MAX,
            "hits": _EMBED_CACHE_HITS,
            "misses": _EMBED_CACHE_MISSES,
        }


class OllamaEmbeddingProvider(EmbeddingProvider):
    """Generate embeddings through an Ollama-served open-weight model."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model_name: str = "nomic-embed-text",
        expected_dimension: Optional[int] = None,
        timeout: float = 60.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name
        self.expected_dimension = expected_dimension
        self.timeout = timeout

    # ------------------------------------------------------------------ public

    def embed_text(self, text: str) -> List[float]:
        if not isinstance(text, str) or not text.strip():
            raise ProviderError("Embedding input text must be a non-empty string.")
        return self.embed_batch([text])[0]

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        global _EMBED_CACHE_HITS, _EMBED_CACHE_MISSES
        if not isinstance(texts, list):
            raise ProviderError("Embedding batch input must be a list of strings.")
        if not texts:
            return []
        for t in texts:
            if not isinstance(t, str) or not t.strip():
                raise ProviderError("Every embedding batch item must be a non-empty string.")

        results: List[Optional[List[float]]] = [None] * len(texts)
        missing_indices: List[int] = []
        missing_texts: List[str] = []
        with _EMBED_CACHE_LOCK:
            for idx, t in enumerate(texts):
                key = (self.model_name, self.expected_dimension, t)
                cached = _EMBED_CACHE.get(key)
                if cached is not None:
                    _EMBED_CACHE.move_to_end(key)
                    _EMBED_CACHE_HITS += 1
                    results[idx] = list(cached)
                else:
                    _EMBED_CACHE_MISSES += 1
                    missing_indices.append(idx)
                    missing_texts.append(t)

        if missing_texts:
            fetched = self._request_embeddings(missing_texts)
            if len(fetched) != len(missing_texts):
                raise ProviderError(
                    f"Ollama returned {len(fetched)} embeddings for {len(missing_texts)} texts."
                )
            with _EMBED_CACHE_LOCK:
                for idx, txt, vec in zip(missing_indices, missing_texts, fetched):
                    key = (self.model_name, self.expected_dimension, txt)
                    _EMBED_CACHE[key] = list(vec)
                    _EMBED_CACHE.move_to_end(key)
                    while len(_EMBED_CACHE) > _EMBED_CACHE_MAX:
                        _EMBED_CACHE.popitem(last=False)
                    results[idx] = vec

        return [v for v in results if v is not None]

    def is_available(self) -> bool:
        """Return True if Ollama is running and the embedding model is accessible."""
        try:
            endpoint = f"{self.base_url}/api/tags"
            req = urllib.request.Request(endpoint)
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("name", "") for m in data.get("models", [])]
            base = self.model_name.split(":")[0]
            return any(base in m for m in models)
        except Exception:
            return False

    # ---------------------------------------------------------------- private

    def _request_embeddings(self, texts: List[str]) -> List[List[float]]:
        endpoint = f"{self.base_url}/api/embed"
        payload = {"model": self.model_name, "input": texts}

        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                result = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise ProviderError(
                    f"Ollama embedding model '{self.model_name}' not found (HTTP 404). "
                    f"Run: ollama pull {self.model_name}"
                ) from exc
            raise ProviderError(f"Ollama HTTP error {exc.code}: {exc.reason}") from exc
        except urllib.error.URLError as exc:
            raise ProviderError(
                f"Ollama embedding runtime unreachable at {self.base_url}. "
                f"Start with: ollama serve"
            ) from exc
        except json.JSONDecodeError as exc:
            raise ProviderError("Ollama returned invalid JSON for embedding request.") from exc

        raw_vectors = result.get("embeddings")
        if not isinstance(raw_vectors, list) or not raw_vectors:
            raise ProviderError("Ollama returned no valid embeddings list.")

        dimension = self.expected_dimension
        vectors: List[List[float]] = []

        for raw_vector in raw_vectors:
            if not isinstance(raw_vector, list) or not raw_vector:
                raise ProviderError("Ollama returned an empty or invalid embedding vector.")
            vector: List[float] = []
            for value in raw_vector:
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ProviderError("Ollama embedding contains a non-numeric value.")
                fval = float(value)
                if not math.isfinite(fval):
                    raise ProviderError("Ollama embedding contains a non-finite value.")
                vector.append(fval)
            if dimension is None:
                dimension = len(vector)
            elif len(vector) != dimension:
                raise ProviderError(
                    f"Ollama embedding dimension mismatch: expected {dimension}, got {len(vector)}."
                )
            vectors.append(vector)

        return vectors
