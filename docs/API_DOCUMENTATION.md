# AMYPO API Documentation (v2.0.0)

Base prefix: `/api/v1`  
Interactive OpenAPI: `http://localhost:8000/docs`  
Backward compatibility: All official PS8 and PS2 v1.0 contracts remain intact.

---

## 1. Health & Domains

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/health` | Probes DB (`SELECT 1`), configured LLM & embedding providers, and reports `version`, `environment`, `auth_enabled`, `rate_limit_enabled`. |
| `GET` | `/api/v1/domains` | Lists canonical academic domains (`Computer Science`, `Physics`, `Mathematics`, `Electrical Engineering`, `Chemistry`). |
| `GET` | `/api/v1/dashboard/stats` | Returns real database aggregates (runs, acceptance rate, duplicate rate, claim status breakdown, difficulty distribution, domain breakdown, daily trends, recent runs/verifications, active jobs, assessments). |

---

## 2. Optional Authentication & RBAC

Active enforcement requires `AUTH_ENABLED=true`. Roles: `admin`, `instructor`, `reviewer`.

| Method | Path | Body / Notes |
|---|---|---|
| `GET` | `/api/v1/auth/status` | `{ auth_enabled, roles }` |
| `POST` | `/api/v1/auth/register` | `{ email, username, password (>=8 chars), role }`. Password hashed with `bcrypt`. Self-assigning `admin` is blocked once an admin exists. |
| `POST` | `/api/v1/auth/login` | `{ username_or_email, password }` → HS256 bearer token. |
| `GET` | `/api/v1/auth/me` | Validates Bearer token and returns active user profile. |

---

## 3. PS8 Question Generation & Persistent Runs

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/v1/generate` | Body: `{ seed_question, domain, count (1..60), target_difficulty? }`. Query params: `question_type` (`quantitative\|mcq\|fill_blank\|coding\|descriptive`), `topic`, `subtopic`, `learning_objective`, `auto_verify`, `semantic_consistency`, `include_run_metadata`. **By default returns exact 3-key JSON `{ variations, duplicate_rate, selection }`** plus `X-AMYPO-Run-Id`, `X-AMYPO-Status`, `X-AMYPO-Accepted-Count`, `X-AMYPO-Rejected-Count`, `X-AMYPO-Verification-Status` headers. Set `include_run_metadata=true` to include those fields in JSON. |
| `POST` | `/api/v1/generation-jobs` | Schedules bounded background job (`ThreadPoolExecutor(max_workers=2)`). Returns `202` with job record (`QUEUED`). |
| `GET` | `/api/v1/generation-jobs` | Lists recent jobs (owner-scoped when auth enabled). |
| `GET` | `/api/v1/generation-jobs/{job_id}` | Returns live status (`QUEUED`, `RUNNING`, `VALIDATING`, `VERIFYING`, `COMPLETED`, `PARTIAL`, `FAILED`, `CANCELLED`), `progress_pct`, `stage_message`, and candidate counters. |
| `POST` | `/api/v1/generation-jobs/{job_id}/cancel` | Requests cancellation safely (stops before next attempt/candidate). |
| `GET` | `/api/v1/runs` | Paginated persistent run history. Filters: `domain`, `status`, `question_type`, `verification_status`, `search`, `sort_by`, `sort_order`. |
| `GET` | `/api/v1/runs/{run_id}` | Run metadata plus approved/pending/verified/stored-rejected counts. |
| `GET` | `/api/v1/runs/{run_id}/candidates` | Paginated candidates for a run (`state=all\|accepted\|rejected\|pending`, `approval_status`, `verification_status`, `search`, `sort_by`, `sort_order`) with exact `retrieved_evidence` and verification summaries. |
| `PATCH` | `/api/v1/runs/{run_id}/candidates/{candidate_id}` | Updates candidate `approval_status` (`pending\|approved\|rejected`). Rejected candidates cannot be approved directly without regeneration (`422`). |
| `POST` | `/api/v1/runs/{run_id}/candidates/bulk-approve` | Approves accepted candidates (`{ candidate_ids?, only_verified? }`). |
| `POST` | `/api/v1/runs/{run_id}/candidates/{candidate_id}/regenerate` | Generates one replacement candidate under the same run ID and updates integration linkage. |
| `POST` | `/api/v1/runs/{run_id}/verify` | Runs PS2 `CandidateVerificationService` strictly against each candidate's stored `GenerationEvidenceDB` passages (`{ candidate_ids?, only_accepted?, semantic_consistency?, allow_deterministic_nli_fallback?, force_rerun? }`). |
| `GET` | `/api/v1/runs/{run_id}/candidates/{candidate_id}/verification-history` | Append-only history of verification attempts for that candidate. |
| `GET` | `/api/v1/runs/{run_id}/export/{format}` | Formats: `json`, `csv`, `lms` (`amypo-lms-v1`). Optional `?approved_only=true`. Preserves `question`, `answer_key`, `difficulty`, `domain`, `topic`, `question_type`, `learning_objective`, `run_id`, `candidate_id`, `verification_status`, `approval_status`, `source_references`. |
| `GET` | `/api/v1/questions` | Global searchable persistent Question Library (`domain`, `topic`, `question_type`, `difficulty_band=easy\|medium\|hard`, `verification_status`, `approval_status`, `include_rejected`, `run_id`, `search`, pagination). |

---

## 4. PS2 Verification, Consistency & Human Review

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/v1/verify` | Accepts AMYPO format (`{ question, answer, domain?, evidence?, samples?, semantic_consistency?, allow_deterministic_nli_fallback?, top_k? }`) **and** official PS2 v1.0 format (`{ response_text, source_context? }`). When `answer` is sent without `response_text`, non-empty `question` is required (`422`). Returns `claims` (with `verification_method`, `supporting_evidence`, `contradicting_evidence`, `source_title`, `verified_at`, and rich contradiction metadata including `claim_value`, `evidence_value`, `reason`, `page`, `section`, `chunk_id`, `excerpt` from Phase 3 role-aware numeric detection), `flagged_claims`, `reliability`, plus additive official fields (`reliability_score`, `hallucination_probability`, `verdict`, `flagged_spans`, `score_calibration_note`). |
| `POST` | `/api/v1/evaluate` | Computes deterministic evaluation indicators (`faithfulness`, `answer_relevance`, `context_precision`, `context_recall`, `answer_correctness`, `citation_validity`). |
| `GET` | `/api/v1/verification/health` | Reports PS2 status, mode (`deterministic+optional_local_nli`), retrieval availability, and official alias support. |
| `POST` | `/api/v1/verification/consistency` | Compares 2–10 independent samples lexically and optionally via local NLI. |
| `GET` | `/api/v1/verification/history` | Paginated persisted PS2 verification reports. |
| `GET` | `/api/v1/verification/reviews` | Lists pending claim reviews (static route registered before `/{verification_id}`). |
| `GET` | `/api/v1/verification/{verification_id}` | Retrieves one stored verification report. |
| `PATCH` | `/api/v1/verification/reviews/{claim_id}` | Persists reviewer decision (`approved\|rejected\|corrected`) and notes. |
| `GET` | `/api/v1/verification/reviews/{claim_id}/history` | Append-only claim review history. |

---

## 5. Persistent Assessments, PS8 Reviews & Repairs

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/v1/assessment` | Generates and persists an assessment, **or** assembles one from persisted `source_variation_ids` with duplicate-question warnings. |
| `GET` | `/api/v1/assessments` | Paginated saved assessments. |
| `GET` | `/api/v1/assessments/{assessment_id}` | Full persisted assessment including linked `source_run_id` / `source_candidate_id` / `source_variation_id`. |
| `PATCH` | `/api/v1/assessments/{assessment_id}` | Updates `title`, `approval_status`, or `question_order`. |
| `GET` | `/api/v1/reviews` | Lists PS8 review queue items (`?status=pending\|approved\|rejected`). |
| `PATCH` | `/api/v1/reviews/{review_id}` | Updates PS8 review item status. |
| `POST` / `GET` | `/api/v1/repairs` / `/api/v1/repairs/{candidate_id}` | Stores and lists candidate repair attempts. |

---

## 6. Isolated Coding Sandbox (Phase 2)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/sandbox/health` | Reports `docker_available`, `mode` (`docker_isolated\|static_ast_only`), `host_execution_allowed: false`, and resource limits (`128m`, `0.5` CPU, `32` PIDs, `network: none`). |
| `POST` | `/api/v1/coding/execute` | Body: `{ code, test_cases: [{ input, expected_output, is_hidden? }], function_signature?, timeout_seconds (0.5..15), run_id?, candidate_id?, variation_id? }`. Runs static AST policy first (`policy_rejected` on disallowed imports/builtins/dunders), then Docker container execution if available (`passed\|failed\|error\|timeout`). When Docker is absent, returns `status: "sandbox_unavailable"` honestly without running code on host. Persists result to `coding_execution_results`. |
| `GET` | `/api/v1/coding/executions/{candidate_id}` | Lists persisted coding execution records linked to a `candidate_id` or `variation_id` (owner-scoped when auth enabled). |


## Phase 4 Endpoints (2026-12-19)

- `GET /api/v1/health/live` — liveness probe (`{"status": "alive", "version": "2.0.0"}`).
- `GET /api/v1/health/ready` — component readiness probe (`api`, `database`, `llm_provider`, `embedding_provider`, `rag`, `verification`, `coding_sandbox`; HTTP `503` if DB unavailable).
- `GET /api/v1/admin/backups` — lists WAL-safe SQLite backup manifests (`admin` role required when `AUTH_ENABLED=true`).
- Auth/ownership scoping added to `GET /verification/history`, `GET /verification/{id}`, `GET /verification/reviews`, `GET /verification/reviews/{claim_id}/history`, `GET /reviews`, `POST /repairs`, and `GET /repairs/{candidate_id}`.
