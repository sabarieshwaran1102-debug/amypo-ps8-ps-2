# AMYPO v2.0.0 — Backup and Recovery Guide

## Overview

AMYPO persists relational state in SQLite (`data/amigo.db`) configured in **WAL (Write-Ahead Logging)** mode (`data/amigo.db-wal`, `data/amigo.db-shm`) and vector embeddings in ChromaDB (`data/chroma/`).

**Never copy an active SQLite WAL database with plain `cp`/`Copy-Item` while writers are active.** Use the WAL-safe backup utility (`apps/api/backup.py` and `scripts/backup_db.py`), which uses `sqlite3.Connection.backup()` over a read-only source URI (`?mode=ro`).

## Components

- **Core module:** `apps/api/backup.py`
  - `create_backup(db_path, backup_dir, include_chroma=True, chroma_dir="data/chroma", label="amypo", retention_keep=10)`
  - `verify_backup(backup_path)` — checks `manifest.json`, SHA-256 digest, and `PRAGMA integrity_check`
  - `restore_backup(backup_path, target_db_path, overwrite=False, target_chroma_dir=None)` — refuses invalid backups and refuses to overwrite existing files unless `overwrite=True`
  - `list_backups(backup_dir)` — newest-first manifest listing
  - `prune_backups(backup_dir, keep=10)` — retention pruning
- **Operator CLI:** `scripts/backup_db.py`
- **Admin API:** `GET /api/v1/admin/backups` (requires `admin` role when `AUTH_ENABLED=true`)

## Commands

```powershell
# Create a WAL-safe snapshot (SQLite + ChromaDB) keeping the 10 newest
.\.venv\Scripts\python.exe scripts/backup_db.py backup --db data/amigo.db --out data/backups --keep 10

# Create a SQLite-only snapshot
.\.venv\Scripts\python.exe scripts/backup_db.py backup --db data/amigo.db --out data/backups --no-chroma --label pre_release

# Verify manifest SHA-256 checksum and SQLite integrity
.\.venv\Scripts\python.exe scripts/backup_db.py verify data/backups/<backup_id>

# Non-destructive restore test to an isolated path (never overwrites live DB)
.\.venv\Scripts\python.exe scripts/backup_db.py restore data/backups/<backup_id> --target data/restore_test.db

# List and prune backups
.\.venv\Scripts\python.exe scripts/backup_db.py list --out data/backups
.\.venv\Scripts\python.exe scripts/backup_db.py prune --out data/backups --keep 10
```

## Phase 4 Verification Drill (2026-12-19)

Executed against live `data/amigo.db` (read-only snapshot) into an isolated scratch directory; live database was not modified:

- **Backup ID:** `live_drill_20261219T150233Z`
- **Size:** `26,755,072` bytes
- **SHA-256:** `4129ce0375c99e63c7e060d53a4e47be4476fc29a83dbc100ae6628d0384c410`
- **Integrity Check:** `ok` (backup & restore)
- **Verified Table Counts:** `generation_runs=171`, `question_variations=4101`, `review_items=496`, `verification_runs=82`, `verification_claims=82`, `verification_review_history=17`, `generation_integrations=1651`, `generation_evidence=4953`, `candidate_repairs=16`
- **Retention & Tamper Rejection:** Verified in `tests/test_phase4_readiness.py::test_wal_safe_backup_verify_restore_and_prune`
