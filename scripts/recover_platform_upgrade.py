#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Out-of-band Rainbond platform upgrade recovery CLI.

Designed to work when Console (rbd-app-ui) and/or rbd-api cannot start and the
web UI is inaccessible. Zero third-party Python dependencies (stdlib only).

Subcommands:
  inspect           Inspect saved pre-upgrade images and verified SQLite baseline.
  restore-sqlite    Preserve failed DB forensics and atomically restore verified baseline.
  rollback-k8s      Generate (--dry-run) or execute (--apply) ordered kubectl rollback.
"""
import argparse
import datetime
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.backup_sqlite_before_migrate import (  # noqa: E402
    BackupRequiredError,
    DEFAULT_DB_PATH,
    verify_sqlite_backup,
)

FORBIDDEN_ROLLBACK_COMPONENTS = frozenset(("rbd-mq",))


def _utc_stamp() -> str:
    return datetime.datetime.utcnow().strftime("%Y%m%d-%H%M%S")


def _load_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def find_upgrade_records(backup_dir: Path) -> List[Path]:
    if not backup_dir.is_dir():
        return []
    records = sorted(
        backup_dir.glob("platform-upgrade-record-*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if records:
        return records
    return sorted(
        backup_dir.glob("platform-upgrade-pre-*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )


def load_backup_state(db_path: Path, backup_dir: Optional[Path] = None) -> Tuple[Path, Optional[Dict[str, Any]]]:
    target_dir = backup_dir if backup_dir else db_path.parent / "backups"
    state_path = target_dir / "{0}.backup-state.json".format(db_path.name)
    return state_path, _load_json(state_path)


def resolve_baseline_entry(state: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not isinstance(state, dict):
        return None
    active = state.get("active_upgrade")
    if isinstance(active, dict) and active.get("baseline_path"):
        return active
    verified = state.get("verified_baselines")
    if isinstance(verified, list) and verified:
        for item in reversed(verified):
            if isinstance(item, dict) and item.get("baseline_path"):
                return item
    return None


def inspect_recovery_state(
    db_path: str = DEFAULT_DB_PATH,
    backup_dir: Optional[str] = None,
    record_path: Optional[str] = None,
) -> Dict[str, Any]:
    db_file = Path(db_path)
    bdir = Path(backup_dir) if backup_dir else db_file.parent / "backups"
    state_path, state = load_backup_state(db_file, bdir)
    baseline_entry = resolve_baseline_entry(state)

    baseline_check: Dict[str, Any] = {"present": False, "valid": False, "error": ""}
    if baseline_entry and isinstance(baseline_entry.get("baseline_path"), str):
        bpath = Path(baseline_entry["baseline_path"])
        baseline_check["present"] = bpath.is_file()
        baseline_check["path"] = str(bpath)
        baseline_check["expected_sha256"] = baseline_entry.get("baseline_sha256", "")
        baseline_check["created_at"] = baseline_entry.get("created_at", "")
        baseline_check["to_release"] = baseline_entry.get("to_release", "")
        try:
            meta = verify_sqlite_backup(bpath, expected_sha256=baseline_entry.get("baseline_sha256"))
            baseline_check["valid"] = True
            baseline_check["table_count"] = meta["table_count"]
            baseline_check["size_bytes"] = meta["size_bytes"]
        except Exception as exc:
            baseline_check["error"] = str(exc)

    rec_file: Optional[Path] = Path(record_path) if record_path else None
    if rec_file is None:
        candidates = find_upgrade_records(bdir)
        rec_file = candidates[0] if candidates else None
    record = _load_json(rec_file) if rec_file is not None else None

    pre_images: Dict[str, Dict[str, str]] = {}
    if isinstance(record, dict):
        snap = record.get("pre_upgrade_snapshot")
        if isinstance(snap, dict) and isinstance(snap.get("regions"), dict):
            for rname, comps in snap["regions"].items():
                if isinstance(rname, str) and isinstance(comps, dict):
                    pre_images[rname] = {
                        k: v for k, v in comps.items() if isinstance(k, str) and isinstance(v, str) and v
                    }

    return {
        "db_path": str(db_file),
        "backup_dir": str(bdir),
        "backup_state_path": str(state_path),
        "active_upgrade_in_backup_state": bool(isinstance(state, dict) and state.get("active_upgrade")),
        "last_verified_release": state.get("last_verified_release") if isinstance(state, dict) else None,
        "sqlite_baseline": baseline_check,
        "upgrade_record_path": str(rec_file) if rec_file is not None else None,
        "upgrade_record_summary": {
            "record_id": record.get("record_id"),
            "version": record.get("version"),
            "status": record.get("status"),
            "created_at": record.get("created_at"),
            "updated_at": record.get("updated_at"),
        } if isinstance(record, dict) else None,
        "pre_upgrade_images": pre_images,
        "post_upgrade_data_policy": (
            "If restoring SQLite database, the current live DB (including any post-upgrade writes) "
            "is archived under <backup_dir>/forensic/ before replacing db.sqlite3. "
            "When schema is backward-compatible, prefer image-only rollback to keep post-upgrade writes."
        ),
    }


def _preserve_forensic_sqlite(db_file: Path, backup_dir: Path) -> Path:
    forensic_dir = backup_dir / "forensic"
    forensic_dir.mkdir(parents=True, exist_ok=True)
    stamp = _utc_stamp()
    forensic_db = forensic_dir / "{0}.failed-{1}.sqlite3".format(db_file.name, stamp)
    # Try online SQLite backup first so WAL contents are folded into a readable forensic DB.
    copied_clean = False
    try:
        src = sqlite3.connect(str(db_file), timeout=10)
        dst = sqlite3.connect(str(forensic_db), timeout=10)
        try:
            src.backup(dst)
            dst.execute("PRAGMA journal_mode = DELETE;")
            dst.commit()
            copied_clean = True
        finally:
            dst.close()
            src.close()
    except Exception:
        if forensic_db.exists():
            try:
                forensic_db.unlink()
            except OSError:
                pass
    if not copied_clean and db_file.is_file():
        shutil.copy2(str(db_file), str(forensic_db))
    # Also copy raw WAL/SHM sidecars if present for low-level forensics.
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(db_file) + suffix)
        if sidecar.is_file():
            shutil.copy2(str(sidecar), str(forensic_dir / "{0}{1}.failed-{2}".format(db_file.name, suffix, stamp)))
    return forensic_db


def restore_sqlite_from_baseline(
    db_path: str = DEFAULT_DB_PATH,
    backup_dir: Optional[str] = None,
    baseline_path: Optional[str] = None,
    writers_stopped: bool = False,
    dry_run: bool = False,
) -> Dict[str, Any]:
    if not writers_stopped and not dry_run:
        raise RuntimeError(
            "Refusing to overwrite SQLite database while writers may be running. "
            "Scale rbd-app-ui (or region writers) to 0 replicas first and pass --writers-stopped."
        )
    db_file = Path(db_path)
    bdir = Path(backup_dir) if backup_dir else db_file.parent / "backups"
    state_path, state = load_backup_state(db_file, bdir)
    entry = resolve_baseline_entry(state)

    expected_sha256: Optional[str] = None
    if baseline_path:
        target_baseline = Path(baseline_path)
        if entry and entry.get("baseline_path") == str(target_baseline):
            expected_sha256 = entry.get("baseline_sha256")
    else:
        if not entry or not isinstance(entry.get("baseline_path"), str):
            raise BackupRequiredError("No verified SQLite baseline found in {0}".format(state_path))
        target_baseline = Path(entry["baseline_path"])
        expected_sha256 = entry.get("baseline_sha256")

    verified = verify_sqlite_backup(target_baseline, expected_sha256=expected_sha256)
    if dry_run:
        return {
            "dry_run": True,
            "db_path": str(db_file),
            "baseline_path": str(target_baseline),
            "baseline_sha256": verified["sha256"],
            "table_count": verified["table_count"],
        }

    forensic_path: Optional[Path] = None
    if db_file.is_file() and db_file.stat().st_size > 0:
        forensic_path = _preserve_forensic_sqlite(db_file, bdir)

    db_file.parent.mkdir(parents=True, exist_ok=True)
    tmp_restore = db_file.parent / ".{0}.restore.{1}".format(db_file.name, os.getpid())
    shutil.copy2(str(target_baseline), str(tmp_restore))
    with tmp_restore.open("rb+") as fh:
        fh.flush()
        os.fsync(fh.fileno())

    # Remove stale WAL/SHM sidecars so failed-upgrade WAL frames are never replayed onto the restored DB.
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(db_file) + suffix)
        if sidecar.exists():
            sidecar.unlink()

    os.replace(str(tmp_restore), str(db_file))
    restored_meta = verify_sqlite_backup(db_file, expected_sha256=verified["sha256"])

    if isinstance(state, dict):
        state["active_upgrade"] = None
        state["last_restored"] = {
            "restored_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "baseline_path": str(target_baseline),
            "baseline_sha256": verified["sha256"],
            "forensic_backup_path": str(forensic_path) if forensic_path else None,
        }
        tmp_state = state_path.parent / ".{0}.tmp.{1}".format(state_path.name, os.getpid())
        tmp_state.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(str(tmp_state), str(state_path))

    return {
        "dry_run": False,
        "db_path": str(db_file),
        "baseline_path": str(target_baseline),
        "baseline_sha256": restored_meta["sha256"],
        "table_count": restored_meta["table_count"],
        "forensic_backup_path": str(forensic_path) if forensic_path else None,
    }


def build_k8s_rollback_plan(
    namespace: str,
    previous_images: Dict[str, str],
    restore_console_sqlite: bool = False,
    console_pvc_name: str = "rbd-app-ui-data",
) -> List[Dict[str, Any]]:
    if not previous_images:
        raise ValueError("previous_images must be non-empty")
    filtered = {
        name: img
        for name, img in sorted(previous_images.items())
        if name not in FORBIDDEN_ROLLBACK_COMPONENTS and isinstance(img, str) and img.strip()
    }
    if not filtered:
        raise ValueError("no rollback-eligible component images found (rbd-mq is excluded)")

    steps: List[Dict[str, Any]] = []
    if restore_console_sqlite:
        steps.append({
            "phase": "stop_writers",
            "description": "Pause rbd-app-ui writes before restoring SQLite baseline",
            "cmd": ["kubectl", "-n", namespace, "scale", "deployment/rbd-app-ui", "--replicas=0"],
        })
        steps.append({
            "phase": "wait_writers_stopped",
            "description": "Wait until all rbd-app-ui Pods have terminated",
            "cmd": ["kubectl", "-n", namespace, "wait", "--for=delete", "pod", "-l", "name=rbd-app-ui", "--timeout=120s"],
        })
        steps.append({
            "phase": "restore_sqlite_note",
            "description": (
                "Mount PVC {0} in a maintenance pod (using previous rbd-app-ui image) and execute: "
                "python scripts/recover_platform_upgrade.py restore-sqlite --writers-stopped"
            ).format(console_pvc_name),
            "cmd": None,
        })

    for name, image in filtered.items():
        patch = json.dumps({"spec": {"image": image}}, separators=(",", ":"))
        steps.append({
            "phase": "patch_component",
            "component": name,
            "image": image,
            "description": "Restore RbdComponent/{0} image to {1}".format(name, image),
            "cmd": ["kubectl", "-n", namespace, "patch", "rbdcomponent", name, "--type=merge", "-p", patch],
        })

    if restore_console_sqlite:
        steps.append({
            "phase": "restore_console_replicas",
            "description": "Bring rbd-app-ui back to 1 replica with restored SQLite DB and previous image",
            "cmd": ["kubectl", "-n", namespace, "scale", "deployment/rbd-app-ui", "--replicas=1"],
        })

    for name in filtered:
        kind = "daemonset" if name == "rbd-chaos" else "deployment"
        steps.append({
            "phase": "verify_rollout",
            "component": name,
            "description": "Wait for {0}/{1} rollout to become Ready".format(kind, name),
            "cmd": ["kubectl", "-n", namespace, "rollout", "status", "{0}/{1}".format(kind, name), "--timeout=300s"],
        })
    return steps


def _parse_image_overrides(items: List[str]) -> Dict[str, str]:
    parsed: Dict[str, str] = {}
    for raw in items:
        if "=" not in raw:
            raise ValueError("invalid --image value (expected component=image): {0}".format(raw))
        name, image = raw.split("=", 1)
        name = name.strip()
        image = image.strip()
        if not name or not image:
            raise ValueError("invalid --image value: {0}".format(raw))
        parsed[name] = image
    return parsed


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Out-of-band Rainbond platform upgrade recovery CLI.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="Inspect pre-upgrade images and SQLite recovery baseline.")
    p_inspect.add_argument("--db-path", default=os.getenv("SQLITE_DB_PATH", DEFAULT_DB_PATH))
    p_inspect.add_argument("--backup-dir", default=os.getenv("SQLITE_BACKUP_DIR", "") or None)
    p_inspect.add_argument("--record", default=None, help="Explicit path to platform-upgrade-record-*.json")

    p_restore = sub.add_parser("restore-sqlite", help="Preserve failed SQLite DB forensics and restore baseline.")
    p_restore.add_argument("--db-path", default=os.getenv("SQLITE_DB_PATH", DEFAULT_DB_PATH))
    p_restore.add_argument("--backup-dir", default=os.getenv("SQLITE_BACKUP_DIR", "") or None)
    p_restore.add_argument("--baseline", default=None, help="Explicit SQLite baseline file path")
    p_restore.add_argument("--writers-stopped", action="store_true", help="Confirm Console writers are scaled to 0")
    p_restore.add_argument("--dry-run", action="store_true", help="Validate baseline without writing to disk")

    p_k8s = sub.add_parser("rollback-k8s", help="Plan or execute cluster-side kubectl image rollback.")
    p_k8s.add_argument("--namespace", default="rbd-system")
    p_k8s.add_argument("--region", default="", help="Region name key in pre_upgrade_snapshot.regions")
    p_k8s.add_argument("--record", default=None, help="Path to saved platform-upgrade-record-*.json")
    p_k8s.add_argument("--image", action="append", default=[], help="Override component=previous_image (repeatable)")
    p_k8s.add_argument("--with-sqlite-restore", action="store_true", help="Include Console stop-write and SQLite restore steps")
    p_k8s.add_argument("--apply", action="store_true", help="Execute kubectl commands instead of printing dry-run plan")

    args = parser.parse_args(argv)
    if args.command == "inspect":
        report = inspect_recovery_state(db_path=args.db_path, backup_dir=args.backup_dir, record_path=args.record)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    if args.command == "restore-sqlite":
        result = restore_sqlite_from_baseline(
            db_path=args.db_path,
            backup_dir=args.backup_dir,
            baseline_path=args.baseline,
            writers_stopped=args.writers_stopped,
            dry_run=args.dry_run,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.command == "rollback-k8s":
        previous_images: Dict[str, str] = {}
        if args.record:
            rec = _load_json(Path(args.record))
            if not isinstance(rec, dict):
                print("ERROR: unable to read upgrade record: {0}".format(args.record), file=sys.stderr)
                return 1
            regions_map = (rec.get("pre_upgrade_snapshot") or {}).get("regions") or {}
            if args.region:
                previous_images.update(regions_map.get(args.region) or {})
            elif len(regions_map) == 1:
                previous_images.update(next(iter(regions_map.values())) or {})
            else:
                print("ERROR: record contains multiple regions; pass --region", file=sys.stderr)
                return 1
        previous_images.update(_parse_image_overrides(args.image))
        steps = build_k8s_rollback_plan(
            namespace=args.namespace,
            previous_images=previous_images,
            restore_console_sqlite=args.with_sqlite_restore,
        )
        if not args.apply:
            print(json.dumps({"dry_run": True, "steps": steps}, ensure_ascii=False, indent=2))
            return 0
        for step in steps:
            cmd = step.get("cmd")
            if not cmd:
                print("MANUAL STEP REQUIRED:", step["description"], file=sys.stderr)
                return 2
            print("+", " ".join(cmd), flush=True)
            subprocess.run(cmd, check=True)
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
