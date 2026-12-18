"""
AMYPO Duplicate Detector.

Uses a hybrid similarity score while preserving numeric values during lexical
comparison. This is important for quantitative questions: changing 100 m to
200 m can produce a genuinely different problem and should not be erased
before comparison.

Similarity signals:
- Semantic similarity from the configured embedding provider
- Lexical similarity from normalized text (numbers are retained)
- Structural similarity from numeric values, units, and operators

Exact normalized duplicates are always rejected. Near-duplicates are rejected
only when the combined similarity reaches the configured threshold.
"""

import re
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional

import numpy as np

from packages.schemas.models import DuplicateResult
from packages.common.providers.interfaces import EmbeddingProvider, VectorStore
from apps.evaluator.interfaces import DuplicateDetector


_NUMBER_RE = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?", re.IGNORECASE)


class DefaultDuplicateDetector(DuplicateDetector):
    """Hybrid semantic, lexical, and structural duplicate detector."""

    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        vector_store: VectorStore,
    ):
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store
        self._total_checked = 0
        self._total_duplicates = 0

    # ------------------------------------------------------------------
    # Metrics
    # ------------------------------------------------------------------

    def reset_metrics(self) -> None:
        self._total_checked = 0
        self._total_duplicates = 0

    def get_metrics(self) -> Dict[str, Any]:
        rate = self._total_duplicates / max(1, self._total_checked)
        return {
            "total_checked": self._total_checked,
            "total_duplicates": self._total_duplicates,
            "duplicate_rate": round(rate, 4),
        }

    # ------------------------------------------------------------------
    # Main API
    # ------------------------------------------------------------------

    def check_duplicate(
        self,
        candidate_text: str,
        existing_texts: List[str],
        threshold: float = 0.85,
    ) -> DuplicateResult:
        self._total_checked += 1

        candidate_text = str(candidate_text or "").strip()
        if not candidate_text or not existing_texts:
            return DuplicateResult(
                is_duplicate=False,
                similarity_score=0.0,
                matched_question_id=None,
            )

        candidate_normalised = self._normalise(candidate_text)

        # Fast path: exact textual duplicates after case/spacing/punctuation
        # normalization. This does not depend on embedding quality.
        for index, existing_text in enumerate(existing_texts):
            if candidate_normalised == self._normalise(str(existing_text or "")):
                self._total_duplicates += 1
                return DuplicateResult(
                    is_duplicate=True,
                    similarity_score=1.0,
                    matched_question_id=f"var_{index + 1}",
                )

        candidate_vector = self._normalised_embedding(candidate_text)

        max_similarity = 0.0
        matched_id: Optional[str] = None

        for index, existing_text in enumerate(existing_texts):
            existing_text = str(existing_text or "")
            if not existing_text.strip():
                continue

            existing_vector = self._normalised_embedding(existing_text)
            semantic = self._cosine_similarity(candidate_vector, existing_vector)
            lexical = self._lexical_similarity(candidate_text, existing_text)
            structural = self._structural_similarity(candidate_text, existing_text)

            # Keeping a substantial lexical component with numbers retained
            # prevents different numerical exercises from being treated as
            # duplicates merely because their sentence templates are similar.
            combined = (
                0.45 * semantic
                + 0.40 * lexical
                + 0.15 * structural
            )

            if combined > max_similarity:
                max_similarity = combined
                matched_id = f"var_{index + 1}"

        is_duplicate = max_similarity >= threshold
        if is_duplicate:
            self._total_duplicates += 1

        return DuplicateResult(
            is_duplicate=is_duplicate,
            similarity_score=round(max_similarity, 4),
            matched_question_id=matched_id if is_duplicate else None,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _normalise(text: str) -> str:
        """
        Normalize punctuation and whitespace, but KEEP numeric tokens.

        The previous implementation replaced every number with '<num>'.
        That caused questions with different given values to become almost
        textually identical after normalization.
        """
        text = str(text or "").lower()
        text = text.replace(",", "")  # 1,000 -> 1000
        text = re.sub(r"[^\w\s.%Ωμ]", " ", text)
        return " ".join(text.split())

    @classmethod
    def _lexical_similarity(cls, a: str, b: str) -> float:
        normalized_a = cls._normalise(a)
        normalized_b = cls._normalise(b)

        if not normalized_a or not normalized_b:
            return 0.0

        sequence_score = SequenceMatcher(
            None,
            normalized_a,
            normalized_b,
            autojunk=False,
        ).ratio()

        tokens_a = set(normalized_a.split())
        tokens_b = set(normalized_b.split())
        union = tokens_a | tokens_b
        jaccard_score = (
            len(tokens_a & tokens_b) / len(union)
            if union
            else 0.0
        )

        # Sequence score captures word order; Jaccard captures token overlap.
        return 0.65 * sequence_score + 0.35 * jaccard_score

    @staticmethod
    def _structural_similarity(a: str, b: str) -> float:
        def tokens(text: str) -> set:
            lowered = str(text or "").lower()

            # Numbers are preserved here too. Commas in thousands separators
            # are ignored, so 1,000 and 1000 are equivalent.
            lowered = lowered.replace(",", "")
            numbers = {
                match.group(0).lower()
                for match in _NUMBER_RE.finditer(lowered)
            }

            units = set(
                re.findall(
                    r"\b(?:m|s|kg|n|v|a|ohm|hz|km|sec|seconds?|meters?|"
                    r"distance|time|velocity|speed|percent)\b|%",
                    lowered,
                )
            )
            operators = set(re.findall(r"[=/*+^×÷-]", lowered))
            return numbers | units | operators

        tokens_a = tokens(a)
        tokens_b = tokens(b)
        union = tokens_a | tokens_b

        return (
            len(tokens_a & tokens_b) / len(union)
            if union
            else 0.0
        )

    def _normalised_embedding(self, text: str) -> np.ndarray:
        vector = np.asarray(
            self.embedding_provider.embed_text(text),
            dtype=np.float64,
        ).reshape(-1)

        norm = float(np.linalg.norm(vector))
        if norm > 0:
            vector = vector / norm
        return vector

    @staticmethod
    def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
        if a.size == 0 or b.size == 0 or a.shape != b.shape:
            return 0.0

        similarity = float(np.dot(a, b))
        return max(0.0, min(1.0, similarity))
