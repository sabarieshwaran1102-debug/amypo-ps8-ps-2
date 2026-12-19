"""
SQLite database engine setup, session management, and schema migration.

On startup, _run_migrations() adds any columns that exist in the ORM models
but are missing from the on-disk database.  This is a lightweight additive
migration — it never drops columns or tables, so existing data is preserved.
"""

import logging
import os

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, declarative_base

logger = logging.getLogger("amigo.database")

# ---------------------------------------------------------------------------
# Path resolution — respect DB_PATH env var or fall back to data/amigo.db
# ---------------------------------------------------------------------------
_DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data"
)
os.makedirs(_DEFAULT_DATA_DIR, exist_ok=True)

_DB_PATH_ENV = os.getenv("DB_PATH", "")
if _DB_PATH_ENV:
    DB_PATH = _DB_PATH_ENV
else:
    DB_PATH = os.path.join(_DEFAULT_DATA_DIR, "amigo.db")

DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{DB_PATH}"

_IS_SQLITE = DATABASE_URL.startswith("sqlite")
_engine_kwargs = {"connect_args": {"check_same_thread": False, "timeout": 15}} if _IS_SQLITE else {"pool_pre_ping": True}
engine = create_engine(DATABASE_URL, **_engine_kwargs)

if _IS_SQLITE:
    @event.listens_for(engine, "connect")
    def _configure_sqlite(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
        except Exception:
            pass
        finally:
            cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# ---------------------------------------------------------------------------
# Lightweight additive schema migration
# ---------------------------------------------------------------------------

# Columns to add per table: {table: [(column, sql_type, default_expr)]}
_MIGRATIONS = {
    "generation_runs": [
        ("status", "VARCHAR(40)", "'completed'"),
        ("topic", "VARCHAR(255)", "NULL"),
        ("subtopic", "VARCHAR(255)", "NULL"),
        ("learning_objective", "TEXT", "NULL"),
        ("question_type", "VARCHAR(50)", "'quantitative'"),
        ("target_difficulty", "FLOAT", "NULL"),
        ("generated_count", "INTEGER", "0"),
        ("rejected_count", "INTEGER", "0"),
        ("verification_status", "VARCHAR(40)", "'not_verified'"),
        ("error_detail", "TEXT", "NULL"),
        ("owner_id", "VARCHAR(36)", "NULL"),
        ("job_id", "VARCHAR(36)", "NULL"),
    ],
    "question_variations": [
        ("question_type", "VARCHAR(50)", "NULL"),
        ("candidate_id", "VARCHAR(255)", "NULL"),
        ("is_accepted", "INTEGER", "1"),
        ("approval_status", "VARCHAR(30)", "'pending'"),
        ("verification_status", "VARCHAR(40)", "'not_verified'"),
        ("verification_run_id", "VARCHAR(36)", "NULL"),
        ("learning_objective", "TEXT", "NULL"),
        ("topic", "VARCHAR(255)", "NULL"),
        ("validation_summary_json", "TEXT", "NULL"),
        ("rejection_reasons_json", "TEXT", "NULL"),
        ("duplicate_score", "FLOAT", "NULL"),
        ("seed_question", "TEXT", "NULL"),
        ("owner_id", "VARCHAR(36)", "NULL"),
    ],
    "review_items": [
        ("domain",           "VARCHAR(100)", "NULL"),
        ("question_type",    "VARCHAR(50)",  "NULL"),
        ("difficulty_score", "FLOAT",        "NULL"),
        ("objective_score",  "FLOAT",        "NULL"),
        ("bloom_score",      "FLOAT",        "NULL"),
        ("duplicate_score",  "FLOAT",        "NULL"),
    ],
    "verification_runs": [
        ("owner_id", "VARCHAR(36)", "NULL"),
    ],
    "verification_claims": [
        ("review_status", "VARCHAR(30)", "'pending'"),
        ("reviewer_decision", "VARCHAR(30)", "NULL"),
        ("reviewer_notes", "TEXT", "NULL"),
        ("reviewed_at", "DATETIME", "NULL"),
        ("verification_method", "VARCHAR(50)", "'deterministic'"),
        ("supporting_evidence_json", "TEXT", "NULL"),
        ("contradicting_evidence_json", "TEXT", "NULL"),
        ("source_title", "TEXT", "NULL"),
        ("verified_at", "DATETIME", "NULL"),
    ],
    "generation_integrations": [
        ("retrieval_error", "TEXT", "NULL"),
        ("owner_id", "VARCHAR(36)", "NULL"),
    ],
}

# Additive indexes created if missing
_INDEXES = [
    ("generation_runs", "ix_generation_runs_created_at", "created_at"),
    ("generation_runs", "ix_generation_runs_domain", "domain"),
    ("generation_runs", "ix_generation_runs_status", "status"),
    ("generation_runs", "ix_generation_runs_owner_id", "owner_id"),
    ("question_variations", "ix_question_variations_run_id", "run_id"),
    ("question_variations", "ix_question_variations_domain", "domain"),
    ("question_variations", "ix_question_variations_approval_status", "approval_status"),
    ("question_variations", "ix_question_variations_verification_status", "verification_status"),
    ("question_variations", "ix_question_variations_is_accepted", "is_accepted"),
    ("review_items", "ix_review_items_status", "status"),
    ("review_items", "ix_review_items_created_at", "created_at"),
]


def _run_migrations() -> None:
    """Add any missing columns and indexes without touching existing data."""
    if not _IS_SQLITE:
        return
    with engine.connect() as conn:
        for table, columns in _MIGRATIONS.items():
            # Get existing column names
            result = conn.execute(text(f"PRAGMA table_info({table})"))
            existing = {row[1] for row in result.fetchall()}  # row[1] = column name
            if not existing:
                continue

            for col_name, col_type, default in columns:
                if col_name not in existing:
                    try:
                        default_clause = f"DEFAULT {default}" if default != "NULL" else ""
                        conn.execute(
                            text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type} {default_clause}")
                        )
                        conn.commit()
                        logger.info("Migration: added column %s.%s", table, col_name)
                    except Exception as exc:
                        logger.warning("Migration skipped for %s.%s: %s", table, col_name, exc)

        for table, index_name, column_expr in _INDEXES:
            try:
                result = conn.execute(text(f"PRAGMA table_info({table})"))
                existing = {row[1] for row in result.fetchall()}
                if existing and column_expr in existing:
                    conn.execute(
                        text(f"CREATE INDEX IF NOT EXISTS {index_name} ON {table} ({column_expr})")
                    )
                    conn.commit()
            except Exception as exc:
                logger.warning("Index creation skipped for %s.%s: %s", table, index_name, exc)


def get_db():
    """FastAPI dependency for yielding a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
