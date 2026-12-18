import json
from pathlib import Path
from collections import Counter

path = Path("data/fine_tuning_dataset.jsonl")

if not path.exists():
    print("Fine-tuning dataset not found.")
    raise SystemExit(1)

records = []

with path.open("r", encoding="utf-8") as f:
    for line in f:
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue

recent = records[-300:]

print("\n========== AMYPO REJECTION DIAGNOSTICS ==========")
print("Records found:", len(records))
print("Recent records examined:", len(recent))

accepted = sum(1 for r in recent if r.get("accepted"))
rejected = len(recent) - accepted

print("Accepted:", accepted)
print("Rejected:", rejected)

reasons = Counter()

for record in recent:
    if not record.get("accepted"):
        for reason in record.get("rejection_reasons", []):
            reasons[reason] += 1

print("\n========== REJECTION REASONS ==========")

for reason, count in reasons.most_common(20):
    print(f"{count:4} occurrences: {reason}")

print("\n========== RECENT REJECTED EXAMPLES ==========")

examples = [
    r for r in recent
    if not r.get("accepted")
]

for record in examples[-5:]:
    print("\nQuestion:", record.get("generated_question"))
    print("Reasons:", record.get("rejection_reasons"))

print("\n========== DIAGNOSTIC COMPLETED ==========")
