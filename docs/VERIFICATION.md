# Verification

AMYPO verification is evidence-aware and conservative. It extracts stable
claim records, compares them with supplied passages, detects deterministic
numeric and negation conflicts, validates citation tokens, and records human
review decisions without overwriting the automated result.

Statuses include `supported`, `unsupported`, `contradicted`,
`insufficient_evidence`, and `requires_human_review`.

The reliability value is a transparent heuristic. It is not a calibrated
probability or a guarantee of correctness. Independent sample agreement is
reported separately from evidence support.

Endpoints:

- `POST /api/v1/verify`
- `POST /api/v1/verification/consistency`
- `GET /api/v1/verification/{id}`
- `GET /api/v1/verification/history`
- `GET /api/v1/verification/reviews`
- `PATCH /api/v1/verification/reviews/{claim_id}`
- `GET /api/v1/verification/reviews/{claim_id}/history`
