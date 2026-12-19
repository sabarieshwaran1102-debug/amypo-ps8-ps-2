# AMYPO Database Design (v2.0.0)

Default engine: SQLite (`data/amigo.db`, configurable via `DB_PATH` or `DATABASE_URL`).  
Concurrency & safety: `PRAGMA busy_timeout=5000`, `PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL` enabled per SQLite connection in `apps/api/database.py`.  
Migrations: Additive-only `_run_migrations()` runs on startup via `PRAGMA table_info` + `ALTER TABLE ... ADD COLUMN` and `CREATE INDEX IF NOT EXISTS`. Existing rows are never dropped or rewritten.

---

## Tables

| Table | Purpose | Key Columns & Relationships |
|---|---|---|
| `users` | Optional RBAC user accounts (`AUTH_ENABLED=true`) | `id`, `email` (unique), `username` (unique), `password_hash` (bcrypt), `role` (`admin\|instructor\|reviewer`), `is_active`, `created_at` |
| `generation_runs` | Persisted PS8 run metadata | `id` (equals `MasterAgent` run UUID when integration records exist), `seed_question`, `domain`, `topic`, `subtopic`, `learning_objective`, `question_type`, `target_difficulty`, `status`, `requested_count`, `generated_count`, `accepted_count`, `rejected_count`, `duplicate_count`, `duplicate_rate`, `generation_time_seconds`, `verification_status`, `error_detail`, `owner_id`, `job_id`, `created_at` |
| `question_variations` | Accepted and rejected candidate records | `id`, `run_id` (FK → `generation_runs.id`), `candidate_id` (linked explicitly before formatting), `question`, `answer_key`, `difficulty`, `domain`, `topic`, `question_type`, `seed_question`, `learning_objective`, `is_accepted` (`1` accepted, `0` rejected), `approval_status`, `verification_status`, `verification_run_id`, `duplicate_score`, `validation_summary_json`, `rejection_reasons_json`, `owner_id`, `created_at` |
| `generation_integrations` | Lossless PS8→RAG→PS2 link per candidate | `id`, `generation_run_id` (logical link, unique with `candidate_id`), `candidate_id`, `question`, `answer_key`, `domain`, `learning_objective`, `retrieval_query`, `provenance_status`, `retrieval_error`, `verification_status`, `verification_run_id` (FK → `verification_runs.id`), `verification_error`, `semantic_nli_status`, `semantic_nli_json`, `evaluation_metrics_json`, `owner_id` |
| `generation_evidence` | Ordered lossless RAG passages per candidate | `id`, `integration_id` (FK CASCADE → `generation_integrations.id`), `position` (unique per integration), `chunk_id`, `document_id`, `source_path`, `title`, `domain`, `page`, `section`, `heading_hierarchy_json`, `similarity_score`, `passage_text`, `record_json` (lossless original retriever payload) |
| `candidate_verification_history` | Append-only candidate verification attempts | `id`, `generation_run_id`, `candidate_id`, `verification_run_id` (FK), `status`, `evidence_count`, `reliability_score`, `error`, `created_at` |
| `generation_jobs` | Background generation job lifecycle (orphaned non-terminal jobs recovered to `FAILED` on API startup in Phase 3) | `id`, `owner_id`, `run_id`, `domain`, `topic`, `subtopic`, `learning_objective`, `seed_question`, `question_type`, `requested_count`, `target_difficulty`, `auto_verify`, `semantic_consistency`, `status`, `progress_pct`, `stage_message`, `generated_count`, `accepted_count`, `rejected_count`, `verified_count`, `cancel_requested`, `error_detail`, `result_summary_json`, timestamps |
| `assessments` | Persistent assessments | `id`, `title`, `domain`, `topic`, `learning_objective`, `bloom_level`, `total_questions`, `difficulty_distribution_json`, `difficulty_counts_json`, `question_types_json`, `verification_status`, `approval_status`, `owner_id`, timestamps |
| `assessment_questions` | Questions inside persisted assessments | `id`, `assessment_id` (FK CASCADE), `position`, `source_run_id`, `source_candidate_id`, `source_variation_id`, `question_type`, `question`, `answer_key`, `options_json`, `difficulty`, `domain`, `learning_objective`, `explanation`, `rubric_json`, `acceptable_answers_json`, `verification_status`, `approval_status` |
| `verification_runs` | Persisted PS2 verification reports | `id`, `question`, `answer`, `domain`, `reliability_score`, `reliability_status`, `metrics_json`, `limitations_json`, `owner_id`, `created_at` |
| `verification_claims` | Per-claim verification results | `id`, `run_id` (FK CASCADE), `claim`, `status`, `score`, `reason`, `evidence_json`, `verification_method`, `supporting_evidence_json`, `contradicting_evidence_json`, `source_title`, `verified_at`, `review_status`, `reviewer_decision`, `reviewer_notes`, `reviewed_at` |
| `verification_review_history` | Append-only claim review history | `id`, `claim_id` (FK CASCADE), `decision`, `notes`, `created_at` |
| `review_items` | PS8 human review queue items | `id`, `question_text`, `answer_key`, `difficulty`, `domain`, `question_type`, score columns, `reason`, `confidence_score`, `status`, `created_at` |
| `candidate_repairs` | Repair attempt audit log | `id`, `candidate_id`, `generation_job_id`, original/repaired fields, `attempt_number`, `validation_result_json` |
| `coding_execution_results` | Persisted coding-sandbox validation runs (Phase 2) | `id`, `run_id`, `candidate_id`, `variation_id`, `code`, `function_signature`, `status` (`passed\|failed\|error\|timeout\|policy_rejected\|sandbox_unavailable`), `sandbox_backend`, `static_check_passed`, `static_issues_json`, `test_results_json`, `passed_count`, `total_count`, `stdout`, `stderr`, `error_message`, `timed_out`, `duration_ms`, `limitations_json`, `owner_id`, `executed_at` |

---

## Indexes

- `generation_runs`: `created_at`, `domain`, `status`, `owner_id`
- `question_variations`: `run_id`, `candidate_id`, `domain`, `approval_status`, `verification_status`, `is_accepted`
- `review_items`: `status`, `created_at`
- `verification_runs`: `created_at`
- `verification_claims`: `run_id`
- `generation_integrations`: `generation_run_id`, `verification_run_id`, unique `(generation_run_id, candidate_id)`
- `generation_evidence`: `integration_id`, `chunk_id`, unique `(integration_id, position)`
- `candidate_verification_history`: `(generation_run_id, candidate_id)`
- `generation_jobs`: `status`, `owner_id`, `created_at`
- `assessments`: `domain`, `created_at`, `owner_id`

## PostgreSQL Evaluation

`apps/api/database.py` honors `DATABASE_URL` with `pool_pre_ping=True` for non-SQLite backends. SQLite remains the default local/single-node store; moving to multi-user production should adopt PostgreSQL + Alembic versioned migrations.


## Phase 4 WAL-Safe Backup & Recovery (2026-12-19)

- Added `apps/api/backup.py` and `scripts/backup_db.py` using `sqlite3.Connection.backup()` over read-only source URI (`?mode=ro`) for WAL-consistent snapshots with SHA-256 manifests, `PRAGMA integrity_check`, optional ChromaDB directory copy, retention pruning, and non-destructive restore (`overwrite=False` default).
- Full runbook and Phase 4 drill results (`live_drill_20261219T150233Z`, `integrity_check = ok`): [BACKUP_AND_RECOVERY.md](BACKUP_AND_RECOVERY.md).
