"""Structured JSON event logging with automatic secret/PII scrubbing."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

LOGGER = logging.getLogger("amypo.events")

_SENSITIVE_KEY_PARTS = (
    "password",
    "passwd",
    "secret",
    "token",
    "authorization",
    "api_key",
    "apikey",
    "credential",
    "cookie",
    "private_key",
)

_MAX_STRING_LEN = 500


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in _SENSITIVE_KEY_PARTS)


def scrub_payload(value: Any) -> Any:
    """Recursively redact sensitive fields and truncate oversized strings."""
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            key_str = str(key)
            if _is_sensitive_key(key_str):
                cleaned[key_str] = "[REDACTED]"
            else:
                cleaned[key_str] = scrub_payload(item)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [scrub_payload(item) for item in value[:50]]
    if isinstance(value, str):
        if len(value) > _MAX_STRING_LEN:
            return value[:_MAX_STRING_LEN] + "...[truncated]"
        return value
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:_MAX_STRING_LEN]


def build_event(
    event: str,
    *,
    status: str = "ok",
    request_id: str | None = None,
    run_id: str | None = None,
    job_id: str | None = None,
    operation: str | None = None,
    error_category: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Build a scrubbed structured event dict suitable for JSON logging."""
    payload: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "status": status,
    }
    if request_id is not None:
        payload["request_id"] = request_id
    if run_id is not None:
        payload["run_id"] = run_id
    if job_id is not None:
        payload["job_id"] = job_id
    if operation is not None:
        payload["operation"] = operation
    if error_category is not None:
        payload["error_category"] = error_category
    if extra:
        payload.update(scrub_payload(extra))
    return payload


def log_event(
    event: str,
    *,
    level: int = logging.INFO,
    status: str = "ok",
    request_id: str | None = None,
    run_id: str | None = None,
    job_id: str | None = None,
    operation: str | None = None,
    error_category: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Emit a scrubbed structured JSON log line and return the event dict."""
    record = build_event(
        event,
        status=status,
        request_id=request_id,
        run_id=run_id,
        job_id=job_id,
        operation=operation,
        error_category=error_category,
        **extra,
    )
    LOGGER.log(level, json.dumps(record, ensure_ascii=False, sort_keys=True, default=str))
    return record
