#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Create and protect a verified pre-upgrade SQLite baseline snapshot.

Design invariants:
1. Before an unverified upgrade mutates an existing SQLite database, capture a
   hot snapshot via SQLite's online backup API (converted to self-contained
   DELETE journal mode), verify PRAGMA integrity_check and table presence, and
   pin it in backup-state.json with fsync + atomic rename.
2. Same-target CrashLoopBackOff restarts during a failed migration preserve the
   pinned pre-upgrade baseline snapshot untouched (never overwritten or rotated).
3. Switching to a DIFFERENT target release while a prior upgrade was never
   marked verified MUST FAIL FAST rather than silently reusing an outdated
   snapshot (which would miss data written in the intermediate release) or
   capturing a possibly half-migrated database.
4. Corrupted/unreadable backup-state.json or orphaned baseline snapshots without
   a state file MUST FAIL FAST while preserving all existing files on disk.
5. Once startup migrations and schema verification pass (--mark-verified),
   promote the baseline to verified history (failing non-zero if state cannot
   be saved) and rotate only older verified baselines beyond `keep`.
6. Normal restarts on an already-verified release do not require a new baseline
   and never block service startup on low disk space.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_DB_PATH = "/app/data/db.sqlite3"
DEFAULT_KEEP = 3
MIN_HEADROOM_BYTES = 8 * 1024 * 1024
STATE_SCHEMA_VERSION = 1


class BackupRequiredError(RuntimeError):
    """Raised when a mandatory pre-upgrade SQLite recovery point cannot be secured or verified."""


def _utc_now() -> str:
    return datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_label(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", (raw or "").strip()).strip("-.")
    return cleaned[:48] or "upgrade"


def _current_release(version_label: Optional[str]) -> str:
    raw = version_label if version_label is not None else os.getenv("RELEASE_DESC", "")
    cleaned = (raw or "").strip()
    return cleaned or "unknown"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _table_count(db_path: Path) -> int:
    conn = sqlite3.connect(str(db_path), timeout=30)
    try:
        cur = conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table'")
        row = cur.fetchone()
        return int(row[0]) if row else 0
    finally:
        conn.close()


def verify_sqlite_backup(backup_path: Path, expected_sha256: Optional[str] = None) -> Dict[str, Any]:
    """Verify a SQLite snapshot exists, matches checksum if given, and passes integrity_check."""
    if not backup_path.is_file() or backup_path.stat().st_size == 0:
        raise BackupRequiredError("SQLite backup file is missing or empty: {0}".format(backup_path))
    actual_sha256 = _sha256_file(backup_path)
    if expected_sha256 and actual_sha256 != expected_sha256:
        raise BackupRequiredError(
            "SQLite backup checksum mismatch for {0} (expected={1}, actual={2})".format(
                backup_path, expected_sha256, actual_sha256
            )
        )
    try:
        conn = sqlite3.connect("file:{0}?mode=ro&immutable=1".format(backup_path), uri=True, timeout=30)
        try:
            integrity_rows = conn.execute("PRAGMA integrity_check;").fetchall()
            if integrity_rows != [("ok",)]:
                raise BackupRequiredError(
                    "SQLite backup failed integrity_check for {0}: {1}".format(backup_path, integrity_rows)
                )
            row = conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()
            table_count = int(row[0]) if row else 0
            if table_count <= 0:
                raise BackupRequiredError("SQLite backup contains no tables: {0}".format(backup_path))
        finally:
            conn.close()
    except BackupRequiredError:
        raise
    except sqlite3.Error as exc:
        raise BackupRequiredError("SQLite backup verification failed for {0}: {1}".format(backup_path, exc)) from exc
    return {
        "path": str(backup_path),
        "sha256": actual_sha256,
        "table_count": table_count,
        "size_bytes": backup_path.stat().st_size,
    }


def _state_file(source: Path, target_dir: Path) -> Path:
    return target_dir / "{0}.backup-state.json".format(source.name)


def _baseline_glob_pattern(source: Path) -> str:
    return "{0}.baseline-pre-*.sqlite3".format(source.name)


def _load_state(state_path: Path, source: Path, target_dir: Path) -> Dict[str, Any]:
    """Load backup state strictly: fail closed on corruption or orphaned baselines."""
    if not state_path.exists():
        existing_baselines = sorted(target_dir.glob(_baseline_glob_pattern(source)))
        if existing_baselines:
            raise BackupRequiredError(
                "SQLite backup state file {0} is missing while existing pre-upgrade baseline "
                "snapshot(s) exist ({1}); preserving existing files and refusing to guess "
                "whether the live database was partially migrated.".format(
                    state_path, existing_baselines[-1].name
                )
            )
        return {
            "schema_version": STATE_SCHEMA_VERSION,
            "last_verified_release": None,
            "active_upgrade": None,
            "verified_baselines": [],
        }

    try:
        raw_text = state_path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except Exception as exc:
        raise BackupRequiredError(
            "SQLite backup state file {0} is corrupted or unreadable ({1}); "
            "preserving existing backup snapshots on disk and blocking migration "
            "until an operator verifies the clean recovery point.".format(state_path, exc)
        ) from exc

    if not isinstance(data, dict) or data.get("schema_version") != STATE_SCHEMA_VERSION:
        raise BackupRequiredError(
            "SQLite backup state file {0} has invalid schema; preserving existing snapshots "
            "and blocking migration until verified.".format(state_path)
        )
    active = data.get("active_upgrade")
    if active is not None and not isinstance(active, dict):
        raise BackupRequiredError(
            "SQLite backup state file {0} has invalid active_upgrade entry; blocking migration.".format(state_path)
        )
    verified = data.get("verified_baselines")
    if verified is None:
        data["verified_baselines"] = []
    elif not isinstance(verified, list):
        raise BackupRequiredError(
            "SQLite backup state file {0} has invalid verified_baselines entry; blocking migration.".format(state_path)
        )
    data.setdefault("last_verified_release", None)
    data.setdefault("active_upgrade", None)
    return data


def _save_state(state_path: Path, state: Dict[str, Any]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.parent / ".{0}.tmp.{1}".format(state_path.name, os.getpid())
    payload = json.dumps(state, indent=2, sort_keys=True) + "\n"
    with tmp_path.open("w", encoding="utf-8") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(str(tmp_path), str(state_path))


def _required_space_bytes(source: Path) -> int:
    db_size = source.stat().st_size
    wal = Path(str(source) + "-wal")
    if wal.is_file():
        db_size += wal.stat().st_size
    return db_size + MIN_HEADROOM_BYTES


def check_backup_disk_space(db_path: str = DEFAULT_DB_PATH, backup_dir: Optional[str] = None) -> Dict[str, Any]:
    source = Path(db_path)
    if not source.is_file() or source.stat().st_size == 0:
        return {"ok": True, "skipped": True, "reason": "database not initialized yet"}
    target_dir = Path(backup_dir) if backup_dir else source.parent / "backups"
    probe_dir = target_dir if target_dir.exists() else source.parent
    required_bytes = _required_space_bytes(source)
    free_bytes = shutil.disk_usage(str(probe_dir)).free
    return {
        "ok": free_bytes >= required_bytes,
        "free_bytes": free_bytes,
        "required_bytes": required_bytes,
        "backup_dir": str(target_dir),
    }


def _rotate_verified_baselines(state: Dict[str, Any], keep: int) -> None:
    if keep < 1:
        return
    active = state.get("active_upgrade")
    pinned_path = active.get("baseline_path") if isinstance(active, dict) else None
    verified: List[Dict[str, Any]] = [
        item for item in state.get("verified_baselines", []) if isinstance(item, dict) and item.get("baseline_path")
    ]
    if len(verified) <= keep:
        state["verified_baselines"] = verified
        return
    keep_entries = verified[-keep:]
    keep_paths = {item["baseline_path"] for item in keep_entries}
    if pinned_path:
        keep_paths.add(pinned_path)
    for stale in verified[:-keep]:
        stale_path = stale.get("baseline_path")
        if stale_path and stale_path not in keep_paths:
            try:
                Path(stale_path).unlink()
            except OSError:
                pass
    state["verified_baselines"] = keep_entries


def backup_sqlite_database(
    db_path: str = DEFAULT_DB_PATH,
    backup_dir: Optional[str] = None,
    version_label: Optional[str] = None,
    keep: int = DEFAULT_KEEP,
    require_on_upgrade: bool = True,
) -> Optional[Path]:
    """Ensure a verified pre-upgrade baseline exists before migrations run.

    - Empty/non-existent DB: returns None (nothing to protect yet).
    - Corrupted backup-state.json or orphaned baselines: fails fast with
      BackupRequiredError while keeping all snapshots intact.
    - Active unverified upgrade for the SAME release: verifies and preserves
      the original pinned baseline snapshot without overwriting or rotating it.
    - Active unverified upgrade for a DIFFERENT release: fails fast with
      BackupRequiredError instead of silently reusing an outdated baseline or
      capturing a possibly half-migrated DB.
    - Already verified for the current release (normal restart): returns None
      without failing startup or churning backups.
    - New release on an existing DB: captures a hot snapshot, verifies
      integrity_check + sha256, pins it in backup-state.json atomically.
    """
    source = Path(db_path)
    if not source.is_file() or source.stat().st_size == 0:
        return None
    if _table_count(source) == 0:
        return None

    target_dir = Path(backup_dir) if backup_dir else source.parent / "backups"
    target_dir.mkdir(parents=True, exist_ok=True)
    state_path = _state_file(source, target_dir)
    state = _load_state(state_path, source, target_dir)
    release = _current_release(version_label)

    # 1. Active unverified upgrade already exists: distinguish same-target retry vs target-version switch!
    active = state.get("active_upgrade")
    if isinstance(active, dict) and active.get("baseline_path"):
        pinned = Path(active["baseline_path"])
        active_release = str(active.get("to_release") or "")
        if active_release != release:
            raise BackupRequiredError(
                "Previous upgrade to release '{0}' was never marked verified (original baseline "
                "preserved at {1}); refusing to silently reuse an outdated baseline or snapshot "
                "a possibly half-migrated DB for new target release '{2}'. Verify or recover "
                "the prior upgrade state before proceeding.".format(active_release, pinned, release)
            )
        verify_sqlite_backup(pinned, expected_sha256=active.get("baseline_sha256"))
        print("INFO: preserving pinned pre-upgrade SQLite baseline backup at {0}".format(pinned))
        return pinned

    # 2. Normal restart on an already-verified release: do not block startup or churn backups.
    if state.get("last_verified_release") == release and release != "unknown":
        print("INFO: release {0} already verified; skipping mandatory pre-upgrade SQLite backup".format(release))
        return None

    # 3. New upgrade on an existing DB: capture, verify, and pin a baseline snapshot.
    required_bytes = _required_space_bytes(source)
    free_bytes = shutil.disk_usage(str(target_dir)).free
    if free_bytes < required_bytes:
        msg = (
            "insufficient disk space for mandatory pre-upgrade SQLite baseline backup "
            "(free={0}B, required={1}B)".format(free_bytes, required_bytes)
        )
        if require_on_upgrade:
            raise BackupRequiredError(msg)
        print("WARN: skipping pre-migration SQLite backup; {0}".format(msg), file=sys.stderr)
        return None

    label = _safe_label(release)
    stamp = datetime.datetime.utcnow().strftime("%Y%m%d-%H%M%S-%f")
    prefix = "{0}.baseline-pre-".format(source.name)
    final_path = target_dir / "{0}{1}-{2}.sqlite3".format(prefix, label, stamp)
    tmp_path = target_dir / ".{0}.tmp.{1}".format(final_path.name, os.getpid())

    src_conn = sqlite3.connect(str(source), timeout=30)
    dst_conn = sqlite3.connect(str(tmp_path), timeout=30)
    try:
        src_conn.backup(dst_conn)
        dst_conn.execute("PRAGMA journal_mode = DELETE;")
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

    try:
        verified_meta = verify_sqlite_backup(tmp_path)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise

    os.replace(str(tmp_path), str(final_path))
    state["active_upgrade"] = {
        "upgrade_id": uuid.uuid4().hex,
        "from_release": state.get("last_verified_release"),
        "to_release": release,
        "baseline_path": str(final_path),
        "baseline_sha256": verified_meta["sha256"],
        "table_count": verified_meta["table_count"],
        "size_bytes": verified_meta["size_bytes"],
        "created_at": _utc_now(),
    }
    _save_state(state_path, state)
    print(
        "INFO: pinned verified pre-upgrade SQLite baseline backup at {0} (tables={1}, sha256={2})".format(
            final_path, verified_meta["table_count"], verified_meta["sha256"][:12]
        )
    )
    return final_path


def mark_migration_verified(
    db_path: str = DEFAULT_DB_PATH,
    backup_dir: Optional[str] = None,
    version_label: Optional[str] = None,
    keep: int = DEFAULT_KEEP,
) -> Dict[str, Any]:
    """Promote active pre-upgrade baseline to verified history and rotate old verified baselines."""
    source = Path(db_path)
    if not source.is_file() or source.stat().st_size == 0:
        return {}
    target_dir = Path(backup_dir) if backup_dir else source.parent / "backups"
    target_dir.mkdir(parents=True, exist_ok=True)
    state_path = _state_file(source, target_dir)
    state = _load_state(state_path, source, target_dir)
    release = _current_release(version_label)

    active = state.get("active_upgrade")
    if isinstance(active, dict) and active.get("baseline_path"):
        active_release = str(active.get("to_release") or "")
        if active_release and active_release != release:
            raise BackupRequiredError(
                "Cannot mark release '{0}' verified while active unverified baseline belongs to '{1}'.".format(
                    release, active_release
                )
            )
        entry = dict(active)
        entry["verified_release"] = release
        entry["verified_at"] = _utc_now()
        state["verified_baselines"].append(entry)
        state["active_upgrade"] = None
    state["last_verified_release"] = release
    _rotate_verified_baselines(state, keep)
    _save_state(state_path, state)
    print("INFO: marked SQLite upgrade release {0} as verified".format(release))
    return state


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Manage pinned pre-upgrade SQLite baseline snapshots.")
    parser.add_argument("--mark-verified", action="store_true", help="Mark current upgrade migration as verified.")
    parser.add_argument("--check-space", action="store_true", help="Check SQLite backup disk space without writing.")
    args = parser.parse_args(argv)

    if os.getenv("DB_TYPE", "").strip().lower() == "mysql":
        return 0
    db_path = os.getenv("SQLITE_DB_PATH", DEFAULT_DB_PATH).strip() or DEFAULT_DB_PATH
    backup_dir = os.getenv("SQLITE_BACKUP_DIR", "").strip() or None
    try:
        keep = int(os.getenv("SQLITE_BACKUP_KEEP", str(DEFAULT_KEEP)))
    except ValueError:
        keep = DEFAULT_KEEP

    if args.check_space:
        report = check_backup_disk_space(db_path=db_path, backup_dir=backup_dir)
        print(json.dumps(report))
        return 0 if report.get("ok") else 1

    if args.mark_verified:
        try:
            mark_migration_verified(db_path=db_path, backup_dir=backup_dir, keep=keep)
        except Exception as exc:
            print("ERROR: failed to record SQLite migration verification state: {0}".format(exc), file=sys.stderr)
            return 1
        return 0

    allow_unsafe = os.getenv("SQLITE_ALLOW_UNSAFE_NO_BACKUP", "").strip().lower() in ("1", "true", "yes")
    try:
        backup_sqlite_database(
            db_path=db_path,
            backup_dir=backup_dir,
            keep=keep,
            require_on_upgrade=not allow_unsafe,
        )
    except BackupRequiredError as exc:
        print("ERROR: {0}".format(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print("ERROR: pre-migration SQLite backup failed: {0}".format(exc), file=sys.stderr)
        return 0 if allow_unsafe else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
