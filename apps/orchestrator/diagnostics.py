"""Generation diagnostics used to explain bounded under-target runs."""

from collections import Counter
from typing import Any


def summarize_generation_attempts(attempts: list[dict[str, Any]], requested: int, accepted: int) -> dict[str, Any]:
    reasons = Counter()
    durations = []
    for attempt in attempts:
        reasons.update(attempt.get("rejection_reasons", []))
        if isinstance(attempt.get("duration_seconds"), (int, float)):
            durations.append(float(attempt["duration_seconds"]))
    return {"requested": requested, "accepted": accepted, "shortfall": max(0, requested - accepted), "attempts": len(attempts), "rejection_reasons": dict(reasons), "total_attempt_seconds": round(sum(durations), 4), "status": "complete" if accepted >= requested else "under_target_after_bounded_retries"}
