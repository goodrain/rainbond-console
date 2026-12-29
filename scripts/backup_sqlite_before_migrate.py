#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Create a hot SQLite backup before running Console startup migrations.

Uses SQLite's native online backup API so WAL databases are snapshotted safely,
writes atomically via a temporary file, and retains only the newest backups.
"""
import datetime
import os
import re
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Optional

DEFAULT_DB_PATH = "/app/data/db.sqlite3"
DEFAULT_KEEP = 3
MIN_HEADROOM_BYTES = 8 * 1024 * 1024


def _safe_label(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", (raw or "").strip()).strip("-.")
    return (cleaned[:48] or "upgrade")


def _table_count(db_path: Path) -> int:
    conn = sqlite3.connect(str(db_path), timeout=30)
    try:
        cur = conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table'")
        row = cur.fetchone()
        return int(row[0]) if row else 0
    finally:
        conn.close()


def _rotate_backups(backup_dir: Path, prefix: str, keep: int) -> None:
    if keep < 1:
        return
    backups = sorted(
        backup_dir.glob("{0}*.sqlite3".format(prefix)),
        key=lambda p: (p.stat().st_mtime, p.name),
        reverse=True,
    )
    for stale in backups[keep:]:
        try:
            stale.unlink()
        except OSError:
            pass


def backup_sqlite_database(
    db_path: str = DEFAULT_DB_PATH,
    backup_dir: Optional[str] = None,
    version_label: Optional[str] = None,
    keep: int = DEFAULT_KEEP,
) -> Optional[Path]:
    source = Path(db_path)
    if not source.is_file() or source.stat().st_size == 0:
        return None
    if _table_count(source) == 0:
        return None

    target_dir = Path(backup_dir) if backup_dir else source.parent / "backups"
    target_dir.mkdir(parents=True, exist_ok=True)

    db_size = source.stat().st_size
    wal = Path(str(source) + "-wal")
    if wal.is_file():
        db_size += wal.stat().st_size

    free_bytes = shutil.disk_usage(str(target_dir)).free
    required_bytes = db_size + MIN_HEADROOM_BYTES
    if free_bytes < required_bytes:
        print(
            "WARN: skipping pre-migration SQLite backup; insufficient disk space "
            "(free={0}B, required={1}B)".format(free_bytes, required_bytes),
            file=sys.stderr,
        )
        return None

    label = _safe_label(version_label if version_label is not None else os.getenv("RELEASE_DESC", ""))
    stamp = datetime.datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    prefix = "{0}.pre-".format(source.name)
    final_path = target_dir / "{0}{1}-{2}.sqlite3".format(prefix, label, stamp)
    tmp_path = target_dir / ".{0}.tmp.{1}".format(final_path.name, os.getpid())

    src_conn = sqlite3.connect(str(source), timeout=30)
    dst_conn = sqlite3.connect(str(tmp_path), timeout=30)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    except Exception:
        dst_conn.close()
        src_conn.close()
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise
    else:
        dst_conn.close()
        src_conn.close()

    os.replace(str(tmp_path), str(final_path))
    _rotate_backups(target_dir, prefix, keep)
    print("INFO: pre-migration SQLite backup created at {0}".format(final_path))
    return final_path


def main() -> int:
    if os.getenv("DB_TYPE", "").strip().lower() == "mysql":
        return 0
    db_path = os.getenv("SQLITE_DB_PATH", DEFAULT_DB_PATH).strip() or DEFAULT_DB_PATH
    backup_dir = os.getenv("SQLITE_BACKUP_DIR", "").strip() or None
    try:
        keep = int(os.getenv("SQLITE_BACKUP_KEEP", str(DEFAULT_KEEP)))
    except ValueError:
        keep = DEFAULT_KEEP
    try:
        backup_sqlite_database(db_path=db_path, backup_dir=backup_dir, keep=keep)
    except Exception as exc:
        print("WARN: pre-migration SQLite backup failed: {0}".format(exc), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
