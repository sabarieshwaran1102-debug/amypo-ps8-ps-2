"""
Local / Open-Weight LLM Provider for AMYPO.

Connects to Ollama through its local HTTP API. The provider supports bounded
output generation, bounded context, model keep-alive, structured JSON output,
and explicit timeout errors. It never falls back to a mock provider.
"""

from __future__ import annotations

import json
import logging
import re
import socket
import urllib.error
import urllib.request
from typing import Any, Optional, Type, TypeVar

from pydantic import BaseModel, ValidationError

from packages.common.config import settings
from packages.common.exceptions import ProviderError
from packages.common.providers.interfaces import LLMProvider

T = TypeVar("T", bound=BaseModel)
logger = logging.getLogger("amypo.providers.local")

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def _strip_think_blocks(text: str) -> str:
    """Remove residual Qwen <think>...</think> blocks."""
    return _THINK_RE.sub("", text).strip()


def _http_post(endpoint: str, payload: dict, timeout: float) -> dict:
    """POST to Ollama and return its non-streaming JSON response."""
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ProviderError(
                f"Ollama model '{payload.get('model')}' not found (HTTP 404). "
                f"Run: ollama pull {payload.get('model')}"
            ) from exc
        raise ProviderError(f"Ollama HTTP error {exc.code}: {exc.reason}") from exc
    except (TimeoutError, socket.timeout) as exc:
        raise ProviderError(
            f"Ollama request timed out after {timeout:g} seconds. "
            "The model may be overloaded or the prompt may be too expensive. "
            "Try a smaller num_predict/context or check Ollama resource usage."
        ) from exc
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", None)
        if isinstance(reason, (TimeoutError, socket.timeout)):
            raise ProviderError(
                f"Ollama request timed out after {timeout:g} seconds."
            ) from exc
        raise ProviderError(
            f"Ollama runtime unreachable at {endpoint}. "
            "Is Ollama running? Start with: ollama serve"
        ) from exc
    except json.JSONDecodeError as exc:
        raise ProviderError(f"Ollama returned invalid JSON: {exc}") from exc


def _generation_options(
    kwargs: dict[str, Any],
    *,
    default_num_predict: int,
    default_temperature: float,
) -> dict[str, Any]:
    """Build conservative, explicitly bounded Ollama generation options."""
    options: dict[str, Any] = {
        "temperature": float(kwargs.get("temperature", default_temperature)),
        "num_predict": int(kwargs.get("num_predict", default_num_predict)),
    }

    # A conservative context limit reduces KV-cache memory usage and prompt
    # evaluation cost on CPU-only hosts. Callers can override num_ctx explicitly.
    num_ctx = kwargs.get("num_ctx", 2048)
    if num_ctx is not None:
        options["num_ctx"] = int(num_ctx)

    for key in ("top_p", "top_k", "repeat_penalty", "seed"):
        if key in kwargs and kwargs[key] is not None:
            options[key] = kwargs[key]

    if options["num_predict"] <= 0:
        raise ValueError("num_predict must be greater than zero.")
    if "num_ctx" in options and options["num_ctx"] <= 0:
        raise ValueError("num_ctx must be greater than zero.")

    return options


class LocalLLMProvider(LLMProvider):
    """LLM provider calling a locally running Ollama instance."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        model_name: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> None:
        self.base_url = (base_url or settings.local_base_url).rstrip("/")
        self.model_name = model_name or settings.local_model
        self.timeout = float(timeout if timeout is not None else settings.llm_timeout)
        self.max_retries = max(
            1,
            int(max_retries if max_retries is not None else settings.llm_max_retries),
        )
        if self.timeout <= 0:
            raise ValueError("timeout must be greater than zero.")

    def _base_payload(self, kwargs: dict[str, Any]) -> dict[str, Any]:
        return {
            "model": self.model_name,
            "stream": False,
            "think": False,
            # Keep Qwen loaded across the seed/generation calls in one run.
            "keep_alive": kwargs.get("keep_alive", "10m"),
        }

    def generate_text(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        **kwargs: Any,
    ) -> str:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string.")

        endpoint = f"{self.base_url}/api/generate"
        payload = self._base_payload(kwargs)
        payload["prompt"] = prompt
        payload["options"] = _generation_options(
            kwargs,
            default_num_predict=192,
            default_temperature=0.4,
        )
        if system_prompt:
            payload["system"] = system_prompt

        last_error: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                result = _http_post(endpoint, payload, self.timeout)
                text = str(result.get("response", "") or "").strip()
                text = _strip_think_blocks(text)
                if not text:
                    raise ProviderError("Ollama returned an empty text response.")
                logger.debug(
                    "Ollama text generation completed: model=%s prompt_tokens=%s "
                    "output_tokens=%s duration_ns=%s",
                    self.model_name,
                    result.get("prompt_eval_count", "n/a"),
                    result.get("eval_count", "n/a"),
                    result.get("total_duration", "n/a"),
                )
                return text
            except ProviderError as exc:
                last_error = exc
                logger.warning(
                    "Text generation attempt %d/%d failed: %s",
                    attempt,
                    self.max_retries,
                    exc,
                )
                # Repeating a long timed-out request usually makes the full
                # pipeline slower without improving the chance of success.
                if "timed out" in str(exc).lower():
                    break

        if last_error is not None:
            raise last_error
        raise ProviderError("Ollama text generation failed without a response.")

    def generate_structured(
        self,
        prompt: str,
        schema: Type[T],
        system_prompt: Optional[str] = None,
        **kwargs: Any,
    ) -> T:
        """Generate and validate a structured Pydantic object using Ollama JSON mode."""
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string.")

        schema_json = schema.model_json_schema()
        properties = schema_json.get("properties", {})
        required_fields = schema_json.get("required", [])
        field_lines = "\n".join(
            f'  "{field}": <{properties.get(field, {}).get("type", "string")}>'
            for field in required_fields
        )
        effective_system_prompt = system_prompt or (
            "You are a precise academic assistant. Output ONLY one valid JSON object "
            "with the requested keys populated using actual values. Do not output "
            "a schema or Markdown.\n\n"
            f"Required keys and types:\n{{\n{field_lines}\n}}"
        )

        endpoint = f"{self.base_url}/api/generate"
        payload = self._base_payload(kwargs)
        payload.update(
            {
                "prompt": prompt,
                "system": effective_system_prompt,
                "format": "json",
                "options": _generation_options(
                    kwargs,
                    default_num_predict=512,
                    default_temperature=0.2,
                ),
            }
        )

        last_error: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                result = _http_post(endpoint, payload, self.timeout)
                raw = _strip_think_blocks(
                    str(result.get("response", "") or "").strip()
                )
                if not raw:
                    raise ProviderError("Ollama returned an empty structured response.")
                if raw.startswith("```"):
                    raw = raw.strip("`").strip()
                    if raw[:4].lower() == "json":
                        raw = raw[4:].strip()

                parsed = json.loads(raw)
                if "properties" in parsed and not any(
                    key in parsed for key in schema.model_fields
                ):
                    raise ProviderError(
                        "Model returned a schema description instead of a data instance."
                    )
                return schema.model_validate(parsed)
            except (ProviderError, json.JSONDecodeError, ValidationError) as exc:
                last_error = ProviderError(str(exc))
                logger.warning(
                    "Structured generation attempt %d/%d failed for %s: %s",
                    attempt,
                    self.max_retries,
                    schema.__name__,
                    exc,
                )
                if "timed out" in str(exc).lower():
                    break

        raise ProviderError(
            f"LocalLLMProvider could not produce valid output for schema "
            f"'{schema.__name__}' after {self.max_retries} attempt(s): {last_error}"
        )

    def is_available(self) -> bool:
        """Return whether Ollama is reachable and the configured model is installed."""
        try:
            endpoint = f"{self.base_url}/api/tags"
            request = urllib.request.Request(endpoint, method="GET")
            with urllib.request.urlopen(request, timeout=5.0) as response:
                data = json.loads(response.read().decode("utf-8"))
            model_names = [item.get("name", "") for item in data.get("models", [])]
            base_name = self.model_name.split(":", 1)[0]
            return any(base_name in name for name in model_names)
        except Exception:
            return False
