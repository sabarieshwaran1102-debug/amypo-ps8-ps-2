"""Operator CLI for WAL-safe AMYPO SQLite + ChromaDB backup and recovery.

Usage:
    python scripts/backup_db.py backup [--db data/amigo.db] [--out data/backups] [--keep 10]
    python scripts/backup_db.py verify <backup_bundle_dir>
    python scripts/backup_db.py restore <backup_bundle_dir> --target <new_db_path> [--overwrite]
    python scripts/backup_db.py list [--out data/backups]
    python scripts/backup_db.py prune [--out data/backups] [--keep 10]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.api.backup import (  # noqa: E402
    DEFAULT_BACKUP_DIR,
    DEFAULT_RETENTION_KEEP,
    create_backup,
    list_backups,
    prune_backups,
    restore_backup,
    verify_backup,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="AMYPO WAL-safe backup & recovery CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_bak = sub.add_parser("backup", help="Create a WAL-safe backup snapshot")
    p_bak.add_argument("--db", default="data/amigo.db")
    p_bak.add_argument("--out", default=str(DEFAULT_BACKUP_DIR))
    p_bak.add_argument("--chroma", default="data/chroma")
    p_bak.add_argument("--no-chroma", action="store_true")
    p_bak.add_argument("--label", default="amypo")
    p_bak.add_argument("--keep", type=int, default=DEFAULT_RETENTION_KEEP)

    p_ver = sub.add_parser("verify", help="Verify backup SHA-256 and SQLite integrity")
    p_ver.add_argument("backup_path")

    p_res = sub.add_parser("restore", help="Restore a verified backup to a target path")
    p_res.add_argument("backup_path")
    p_res.add_argument("--target", required=True)
    p_res.add_argument("--target-chroma", default=None)
    p_res.add_argument("--overwrite", action="store_true")

    p_lst = sub.add_parser("list", help="List available backups")
    p_lst.add_argument("--out", default=str(DEFAULT_BACKUP_DIR))

    p_prn = sub.add_parser("prune", help="Prune old backups keeping N newest")
    p_prn.add_argument("--out", default=str(DEFAULT_BACKUP_DIR))
    p_prn.add_argument("--keep", type=int, default=DEFAULT_RETENTION_KEEP)

    args = parser.parse_args()
    if args.command == "backup":
        result = create_backup(
            args.db,
            args.out,
            include_chroma=not args.no_chroma,
            chroma_dir=args.chroma,
            label=args.label,
            retention_keep=args.keep,
        )
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "verify":
        result = verify_backup(args.backup_path)
        print(json.dumps(result, indent=2))
        return 0 if result["valid"] else 1
    if args.command == "restore":
        result = restore_backup(
            args.backup_path,
            args.target,
            overwrite=args.overwrite,
            target_chroma_dir=args.target_chroma,
        )
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "list":
        print(json.dumps({"backups": list_backups(args.out)}, indent=2))
        return 0
    if args.command == "prune":
        removed = prune_backups(args.out, keep=args.keep)
        print(json.dumps({"removed": removed, "kept": args.keep}, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
