"""Optional local NLI providers with an explicit deterministic fallback.

No model package or model weights are required for ordinary AMYPO startup or
tests.  ``TransformersNLIProvider`` imports Transformers lazily and defaults to
``local_files_only=True`` so it never downloads weights unless a caller
explicitly opts into that behavior through configuration.  When Transformers,
PyTorch, or the requested local model is unavailable, callers receive an
explicit ``unavailable`` result or may opt into ``DeterministicNLIProvider``.
"""

from __future__ import annotations

import math
import os
import re
import threading
from dataclasses import dataclass
from typing import Any, Mapping, Protocol


NLI_LABELS = {"entailment", "contradiction", "neutral", "unavailable"}
MODEL_NLI_LABELS = {"entailment", "contradiction", "neutral"}


class NLIProviderConfigurationError(ValueError):
    """Raised when a model cannot be safely interpreted as a three-way NLI model."""


@dataclass(frozen=True)
class NLIResult:
    """One auditable premise/hypothesis prediction."""

    label: str
    score: float | None
    provider: str
    available: bool
    error: str | None = None

    def __post_init__(self) -> None:
        if self.label not in NLI_LABELS:
            raise ValueError(f"Unsupported NLI label: {self.label}")
        if self.score is not None and (
            not isinstance(self.score, (int, float))
            or not math.isfinite(float(self.score))
            or self.score < 0
            or self.score > 1
        ):
            raise ValueError("NLI score must be between 0 and 1 when supplied.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "score": round(float(self.score), 6) if self.score is not None else None,
            "provider": self.provider,
            "available": self.available,
            "error": self.error,
        }


class NLIProvider(Protocol):
    """Provider contract for local NLI inference."""

    def predict(self, premise: str, hypothesis: str) -> NLIResult:
        """Classify the relationship between premise and hypothesis."""


class UnavailableNLIProvider:
    """Provider used to make unavailable model state explicit in results."""

    name = "unavailable"

    def __init__(self, reason: str = "NLI model is unavailable.") -> None:
        self.reason = reason

    def predict(self, premise: str, hypothesis: str) -> NLIResult:
        return NLIResult(
            label="unavailable",
            score=None,
            provider=self.name,
            available=False,
            error=self.reason,
        )


def _terms(text: str) -> set[str]:
    return {
        term
        for term in re.findall(r"[a-zA-Z0-9]+", text.casefold())
        if len(term) > 2
    }


def _numbers(text: str) -> list[str]:
    return re.findall(r"[-+]?\d+(?:\.\d+)?", text)


def _negated(text: str) -> bool:
    return bool(
        re.search(
            r"\b(?:not|never|no|cannot|isn't|aren't|doesn't|don't|without)\b",
            text.casefold(),
        )
    )


class DeterministicNLIProvider:
    """Conservative lexical fallback, explicitly not a trained NLI model."""

    name = "deterministic-nli-fallback"

    def predict(self, premise: str, hypothesis: str) -> NLIResult:
        if not isinstance(premise, str) or not isinstance(hypothesis, str):
            return NLIResult(
                label="unavailable",
                score=None,
                provider=self.name,
                available=False,
                error="Premise and hypothesis must be strings.",
            )

        premise_terms = _terms(premise)
        hypothesis_terms = _terms(hypothesis)
        if not premise_terms or not hypothesis_terms:
            return NLIResult(
                label="neutral",
                score=0.0,
                provider=self.name,
                available=True,
            )

        shared = premise_terms & hypothesis_terms
        premise_numbers = _numbers(premise)
        hypothesis_numbers = _numbers(hypothesis)
        numeric_conflict = bool(
            premise_numbers
            and hypothesis_numbers
            and premise_numbers[-1] != hypothesis_numbers[-1]
            and shared
        )
        negation_conflict = _negated(premise) != _negated(hypothesis) and bool(shared)
        if numeric_conflict or negation_conflict:
            return NLIResult(
                label="contradiction",
                score=0.9,
                provider=self.name,
                available=True,
            )

        normalized_premise = " ".join(premise.casefold().split())
        normalized_hypothesis = " ".join(hypothesis.casefold().split())
        if normalized_premise == normalized_hypothesis or hypothesis_terms <= premise_terms:
            return NLIResult(
                label="entailment",
                score=0.85,
                provider=self.name,
                available=True,
            )

        return NLIResult(
            label="neutral",
            score=0.35 if shared else 0.1,
            provider=self.name,
            available=True,
        )


class TransformersNLIProvider:
    """Lazy local Transformers sequence-classification provider.

    The default model is a small NLI checkpoint name, but loading is deferred
    until ``predict`` and is local-only by default.  A model must already exist
    in the local Transformers cache or at the configured local path.
    """

    name = "transformers-local-nli"

    def __init__(
        self,
        model_name: str | None = None,
        *,
        local_files_only: bool | None = None,
    ) -> None:
        self.model_name = model_name or os.getenv(
            "AMYPO_NLI_MODEL",
            "cross-encoder/nli-deberta-v3-small",
        )
        if local_files_only is None:
            local_files_only = os.getenv("AMYPO_NLI_LOCAL_FILES_ONLY", "1").lower() not in {
                "0",
                "false",
                "no",
            }
        self.local_files_only = bool(local_files_only)
        self._tokenizer: Any = None
        self._model: Any = None
        self._torch: Any = None
        self._load_error: str | None = None
        self._load_lock = threading.Lock()

    @property
    def loaded(self) -> bool:
        return self._tokenizer is not None and self._model is not None

    def _load(self) -> bool:
        if self.loaded:
            return True
        with self._load_lock:
            if self.loaded:
                return True
            if self._load_error is not None:
                return False
            try:
                import torch
                from transformers import AutoModelForSequenceClassification, AutoTokenizer

                self._torch = torch
                self._tokenizer = AutoTokenizer.from_pretrained(
                    self.model_name,
                    local_files_only=self.local_files_only,
                )
                self._model = AutoModelForSequenceClassification.from_pretrained(
                    self.model_name,
                    local_files_only=self.local_files_only,
                )
                self._validated_label_mapping(self._model)
                self._model.eval()
                return True
            except NLIProviderConfigurationError as exc:
                self._load_error = f"NLI provider configuration error: {exc}"
                self._tokenizer = None
                self._model = None
                return False
            except Exception as exc:
                self._load_error = f"Could not load local NLI model {self.model_name!r}: {exc}"
                self._tokenizer = None
                self._model = None
                return False

    @classmethod
    def _validated_label_mapping(cls, model: Any) -> dict[int, str]:
        config = getattr(model, "config", None)
        raw_mapping = getattr(config, "id2label", None)
        if not isinstance(raw_mapping, Mapping) or not raw_mapping:
            raise NLIProviderConfigurationError(
                "NLI model config must provide a non-empty id2label mapping."
            )

        mapping: dict[int, str] = {}
        for raw_index, raw_label in raw_mapping.items():
            try:
                index = int(raw_index)
            except (TypeError, ValueError) as exc:
                raise NLIProviderConfigurationError(
                    f"NLI model id2label contains a non-integer label ID: {raw_index!r}."
                ) from exc
            if index in mapping:
                raise NLIProviderConfigurationError(
                    f"NLI model id2label contains duplicate label ID: {index}."
                )
            if not isinstance(raw_label, str) or not raw_label.strip():
                raise NLIProviderConfigurationError(
                    f"NLI model id2label[{index}] must be a non-empty string."
                )
            label = raw_label.strip().casefold()
            if label not in MODEL_NLI_LABELS:
                supported = ", ".join(sorted(MODEL_NLI_LABELS))
                raise NLIProviderConfigurationError(
                    f"Unsupported NLI model label {raw_label!r} at ID {index}; "
                    f"expected one of: {supported}."
                )
            mapping[index] = label

        expected_ids = set(range(len(mapping)))
        if set(mapping) != expected_ids:
            raise NLIProviderConfigurationError(
                "NLI model id2label IDs must be contiguous starting at 0."
            )
        if set(mapping.values()) != MODEL_NLI_LABELS:
            raise NLIProviderConfigurationError(
                "NLI model id2label must contain exactly entailment, contradiction, and neutral."
            )
        return mapping

    @classmethod
    def _label_name(cls, model: Any, index: int) -> str:
        mapping = cls._validated_label_mapping(model)
        try:
            return mapping[index]
        except KeyError as exc:
            raise NLIProviderConfigurationError(
                f"NLI model produced label ID {index}, which is absent from id2label."
            ) from exc

    def predict(self, premise: str, hypothesis: str) -> NLIResult:
        if not isinstance(premise, str) or not isinstance(hypothesis, str):
            return UnavailableNLIProvider("Premise and hypothesis must be strings.").predict(
                premise,
                hypothesis,
            )
        if not self._load():
            return NLIResult(
                label="unavailable",
                score=None,
                provider=self.name,
                available=False,
                error=self._load_error or "NLI model could not be loaded.",
            )
        try:
            inputs = self._tokenizer(
                premise,
                hypothesis,
                return_tensors="pt",
                truncation=True,
            )
            with self._torch.no_grad():
                logits = self._model(**inputs).logits
            probabilities = self._torch.softmax(logits, dim=-1)[0]
            index = int(self._torch.argmax(probabilities).item())
            return NLIResult(
                label=self._label_name(self._model, index),
                score=float(probabilities[index].item()),
                provider=self.name,
                available=True,
            )
        except Exception as exc:
            return NLIResult(
                label="unavailable",
                score=None,
                provider=self.name,
                available=False,
                error=f"NLI inference failed: {exc}",
            )


class FallbackNLIProvider:
    """Use a local model when available and a labeled deterministic fallback otherwise."""

    name = "local-nli-with-deterministic-fallback"

    def __init__(self, primary: NLIProvider, fallback: NLIProvider) -> None:
        self.primary = primary
        self.fallback = fallback

    def predict(self, premise: str, hypothesis: str) -> NLIResult:
        primary_result = self.primary.predict(premise, hypothesis)
        if primary_result.available:
            return primary_result
        fallback_result = self.fallback.predict(premise, hypothesis)
        if fallback_result.available:
            return NLIResult(
                label=fallback_result.label,
                score=fallback_result.score,
                provider=fallback_result.provider,
                available=True,
                error=(
                    "Primary local NLI unavailable; deterministic fallback used: "
                    + (primary_result.error or "unknown model error")
                ),
            )
        return primary_result


_NLI_PROVIDER_LOCK = threading.Lock()
_CACHED_NLI_PROVIDERS: dict[tuple[str, bool], TransformersNLIProvider] = {}


def get_nli_provider(*, allow_deterministic_fallback: bool = True) -> NLIProvider:
    """Return a cached optional provider without eagerly loading weights."""

    model_name = os.getenv("AMYPO_NLI_MODEL", "cross-encoder/nli-deberta-v3-small")
    local_files_only = os.getenv("AMYPO_NLI_LOCAL_FILES_ONLY", "1").lower() not in {
        "0",
        "false",
        "no",
    }
    cache_key = (model_name, local_files_only)
    with _NLI_PROVIDER_LOCK:
        primary = _CACHED_NLI_PROVIDERS.get(cache_key)
        if primary is None:
            primary = TransformersNLIProvider(
                model_name=model_name,
                local_files_only=local_files_only,
            )
            _CACHED_NLI_PROVIDERS[cache_key] = primary
    if allow_deterministic_fallback:
        return FallbackNLIProvider(primary, DeterministicNLIProvider())
    return primary


__all__ = [
    "DeterministicNLIProvider",
    "FallbackNLIProvider",
    "NLIProvider",
    "NLIProviderConfigurationError",
    "NLIResult",
    "TransformersNLIProvider",
    "UnavailableNLIProvider",
    "get_nli_provider",
]
