"""Offline verification benchmark runner with explicit ground-truth labels."""

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .service import VerificationService


def run_benchmark(path: str | Path = "data/verification_benchmark.json") -> dict[str, Any]:
    cases = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = []
    for case in cases:
        report = VerificationService().verify(case["question"], case["answer"], case["domain"], case["evidence"])
        predicted = report["claims"][0]["status"] if report["claims"] else "requires_human_review"
        rows.append({"id": case["id"], "domain": case["domain"], "expected": case["expected_status"], "predicted": predicted})
    labels = sorted({row["expected"] for row in rows} | {row["predicted"] for row in rows})
    matrix = {expected: {predicted: sum(row["expected"] == expected and row["predicted"] == predicted for row in rows) for predicted in labels} for expected in labels}
    by_domain = defaultdict(list)
    for row in rows: by_domain[row["domain"]].append(row)
    return {"count": len(rows), "accuracy": sum(row["expected"] == row["predicted"] for row in rows) / max(1, len(rows)), "confusion_matrix": matrix, "per_domain": {domain: sum(r["expected"] == r["predicted"] for r in values) / len(values) for domain, values in by_domain.items()}, "rows": rows}
