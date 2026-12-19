"""
SQLite database engine setup, session management, and schema migration.

On startup, _run_migrations() adds any columns that exist in the ORM models
but are missing from the on-disk database.  This is a lightweight additive
migration — it never drops columns or tables, so existing data is preserved.
"""

import logging
import os

from sqlalchemy import create_engine, text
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

DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# ---------------------------------------------------------------------------
# Lightweight additive schema migration
# ---------------------------------------------------------------------------

# Columns to add per table: {table: [(column, sql_type, default_expr)]}
_MIGRATIONS = {
    "question_variations": [
        ("question_type", "VARCHAR(50)", "NULL"),
        ("candidate_id", "VARCHAR(255)", "NULL"),
    ],
    "review_items": [
        ("domain",           "VARCHAR(100)", "NULL"),
        ("question_type",    "VARCHAR(50)",  "NULL"),
        ("difficulty_score", "FLOAT",        "NULL"),
        ("objective_score",  "FLOAT",        "NULL"),
        ("bloom_score",      "FLOAT",        "NULL"),
        ("duplicate_score",  "FLOAT",        "NULL"),
    ],
    "verification_claims": [
        ("review_status", "VARCHAR(30)", "'pending'"),
        ("reviewer_decision", "VARCHAR(30)", "NULL"),
        ("reviewer_notes", "TEXT", "NULL"),
        ("reviewed_at", "DATETIME", "NULL"),
    ],
    "generation_integrations": [
        ("retrieval_error", "TEXT", "NULL"),
    ],
}


def _run_migrations() -> None:
    """Add any missing columns to existing tables without touching existing data."""
    with engine.connect() as conn:
        for table, columns in _MIGRATIONS.items():
            # Get existing column names
            result = conn.execute(text(f"PRAGMA table_info({table})"))
            existing = {row[1] for row in result.fetchall()}  # row[1] = column name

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


def get_db():
    """FastAPI dependency for yielding a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
