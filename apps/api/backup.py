"""WAL-safe SQLite backup, integrity verification, retention, and restore helpers.

Uses ``sqlite3.Connection.backup()`` so active WAL databases are snapshotted
consistently without corrupting or modifying the live database file.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
DEFAULT_BACKUP_DIR = Path("data/backups")
DEFAULT_RETENTION_KEEP = 10


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sqlite_integrity_check(db_path: Path) -> str:
    conn = sqlite3.connect(str(db_path), timeout=30)
    try:
        row = conn.execute("PRAGMA integrity_check;").fetchone()
        return str(row[0]) if row else "unknown"
    finally:
        conn.close()


def _collect_table_counts(db_path: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    conn = sqlite3.connect(str(db_path), timeout=30)
    try:
        tables = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
            ).fetchall()
        ]
        for table in tables:
            safe = table.replace('"', '""')
            counts[table] = int(conn.execute(f'SELECT COUNT(*) FROM "{safe}";').fetchone()[0])
    finally:
        conn.close()
    return counts


def _timestamp_slug() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _safe_prefix(name: str) -> str:
    cleaned = _SAFE_NAME_RE.sub("_", name.strip())
    return cleaned.strip("._-") or "amypo"


def create_backup(
    db_path: str | Path = "data/amigo.db",
    backup_dir: str | Path = DEFAULT_BACKUP_DIR,
    *,
    include_chroma: bool = True,
    chroma_dir: str | Path = "data/chroma",
    label: str = "amypo",
    retention_keep: int | None = DEFAULT_RETENTION_KEEP,
) -> dict[str, Any]:
    """Create a WAL-safe snapshot of SQLite (and optional ChromaDB) with manifest."""
    source_db = Path(db_path).resolve()
    if not source_db.exists():
        raise FileNotFoundError(f"Source database not found: {source_db}")

    out_dir = Path(backup_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    slug = f"{_safe_prefix(label)}_{_timestamp_slug()}"
    bundle_dir = out_dir / slug
    suffix = 1
    while bundle_dir.exists():
        bundle_dir = out_dir / f"{slug}_{suffix:02d}"
        suffix += 1
    bundle_dir.mkdir(parents=True, exist_ok=False)

    backup_db = bundle_dir / source_db.name

    # Read-only source connection + SQLite Online Backup API handles WAL safely.
    src_uri = f"file:{source_db.as_posix()}?mode=ro"
    src_conn = sqlite3.connect(src_uri, uri=True, timeout=30)
    dst_conn = sqlite3.connect(str(backup_db), timeout=30)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    integrity = _sqlite_integrity_check(backup_db)
    if integrity.lower() != "ok":
        raise RuntimeError(f"Backup integrity check failed: {integrity}")

    table_counts = _collect_table_counts(backup_db)
    sha256 = _sha256_file(backup_db)

    chroma_info: dict[str, Any] = {"included": False, "path": None, "file_count": 0}
    src_chroma = Path(chroma_dir)
    if include_chroma and src_chroma.exists() and src_chroma.is_dir():
        dst_chroma = bundle_dir / "chroma"
        shutil.copytree(src_chroma, dst_chroma)
        file_count = sum(1 for p in dst_chroma.rglob("*") if p.is_file())
        chroma_info = {"included": True, "path": "chroma", "file_count": file_count}

    manifest: dict[str, Any] = {
        "backup_id": bundle_dir.name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_db": source_db.name,
        "db_file": backup_db.name,
        "size_bytes": backup_db.stat().st_size,
        "sha256": sha256,
        "integrity_check": integrity,
        "table_counts": table_counts,
        "chroma": chroma_info,
        "method": "sqlite3.Connection.backup (WAL-safe)",
    }
    manifest_path = bundle_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")

    pruned: list[str] = []
    if retention_keep is not None and retention_keep > 0:
        pruned = prune_backups(out_dir, keep=retention_keep)

    manifest["bundle_path"] = str(bundle_dir)
    manifest["manifest_path"] = str(manifest_path)
    manifest["pruned"] = pruned
    return manifest


def verify_backup(backup_path: str | Path) -> dict[str, Any]:
    """Verify a backup bundle's manifest, SHA-256 digest, and SQLite integrity."""
    target = Path(backup_path).resolve()
    bundle_dir = target.parent if target.is_file() else target
    manifest_path = bundle_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Backup manifest not found: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    db_file = bundle_dir / str(manifest["db_file"])
    if not db_file.exists():
        return {
            "valid": False,
            "backup_id": manifest.get("backup_id"),
            "error": f"Database file missing: {db_file.name}",
            "checksum_match": False,
            "integrity_check": "missing",
        }

    actual_sha = _sha256_file(db_file)
    checksum_match = actual_sha == manifest.get("sha256")
    integrity = _sqlite_integrity_check(db_file)
    integrity_ok = integrity.lower() == "ok"

    return {
        "valid": bool(checksum_match and integrity_ok),
        "backup_id": manifest.get("backup_id"),
        "db_file": db_file.name,
        "expected_sha256": manifest.get("sha256"),
        "actual_sha256": actual_sha,
        "checksum_match": checksum_match,
        "integrity_check": integrity,
        "size_bytes": db_file.stat().st_size,
        "table_counts": manifest.get("table_counts", {}),
    }


def restore_backup(
    backup_path: str | Path,
    target_db_path: str | Path,
    *,
    overwrite: bool = False,
    target_chroma_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Restore a verified backup to ``target_db_path`` without touching the live DB."""
    verification = verify_backup(backup_path)
    if not verification["valid"]:
        raise RuntimeError(f"Refusing to restore invalid backup: {verification}")

    target = Path(backup_path).resolve()
    bundle_dir = target.parent if target.is_file() else target
    src_db = bundle_dir / str(verification["db_file"])
    dst_db = Path(target_db_path).resolve()

    if dst_db.exists() and not overwrite:
        raise FileExistsError(
            f"Target database already exists: {dst_db}. Pass overwrite=True only for intentional replacement."
        )

    dst_db.parent.mkdir(parents=True, exist_ok=True)
    src_conn = sqlite3.connect(f"file:{src_db.as_posix()}?mode=ro", uri=True, timeout=30)
    dst_conn = sqlite3.connect(str(dst_db), timeout=30)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    integrity = _sqlite_integrity_check(dst_db)
    if integrity.lower() != "ok":
        raise RuntimeError(f"Restored database failed integrity check: {integrity}")

    chroma_restored = False
    src_chroma = bundle_dir / "chroma"
    if target_chroma_dir is not None and src_chroma.exists():
        dst_chroma = Path(target_chroma_dir).resolve()
        if dst_chroma.exists() and not overwrite:
            raise FileExistsError(f"Target Chroma dir already exists: {dst_chroma}")
        if dst_chroma.exists():
            shutil.rmtree(dst_chroma)
        shutil.copytree(src_chroma, dst_chroma)
        chroma_restored = True

    return {
        "restored": True,
        "backup_id": verification["backup_id"],
        "target_db": str(dst_db),
        "integrity_check": integrity,
        "size_bytes": dst_db.stat().st_size,
        "table_counts": _collect_table_counts(dst_db),
        "chroma_restored": chroma_restored,
    }


def list_backups(backup_dir: str | Path = DEFAULT_BACKUP_DIR) -> list[dict[str, Any]]:
    """List backup bundles in ``backup_dir`` newest-first."""
    base = Path(backup_dir)
    if not base.exists():
        return []
    items: list[dict[str, Any]] = []
    for manifest_path in sorted(base.glob("*/manifest.json"), reverse=True):
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            data["bundle_path"] = str(manifest_path.parent)
            items.append(data)
        except Exception:
            continue
    return items


def prune_backups(backup_dir: str | Path = DEFAULT_BACKUP_DIR, *, keep: int = DEFAULT_RETENTION_KEEP) -> list[str]:
    """Delete oldest backup bundles beyond ``keep`` newest snapshots."""
    if keep < 1:
        raise ValueError("keep must be >= 1")
    bundles = list_backups(backup_dir)
    removed: list[str] = []
    for entry in bundles[keep:]:
        bundle_path = Path(entry["bundle_path"])
        if bundle_path.exists() and bundle_path.is_dir():
            shutil.rmtree(bundle_path)
            removed.append(str(entry.get("backup_id", bundle_path.name)))
    return removed
