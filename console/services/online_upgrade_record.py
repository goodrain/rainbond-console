"""Server-side platform upgrade record persistence, pre-mutation snapshots,
and concurrent/duplicate submission protection.

Stores the active record in ConsoleSysConfig (works across multi-replica MySQL
and single-replica SQLite with zero schema migrations) and mirrors an atomic
JSON recovery snapshot to disk for out-of-band disaster recovery when Console
or its database cannot start.
"""
import copy
import datetime
import hashlib
import json
import logging
import os
import re
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("default")

RECORD_SCHEMA_VERSION = 1
ACTIVE_RECORD_STATUSES = frozenset(("submitting", "upgrading", "partial_failed"))
SUBMITTING_STALE_SECONDS = 300

_SUBMIT_LOCKS_GUARD = threading.Lock()
_SUBMIT_LOCKS: Dict[str, threading.Lock] = {}


def _utc_now() -> str:
    return datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_utc(raw: Any) -> Optional[datetime.datetime]:
    if not isinstance(raw, str) or not raw:
        return None
    try:
        return datetime.datetime.strptime(raw, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None


def _safe_id(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", (raw or "").strip()).strip("-.")
    return cleaned[:48] or "default"


def _config_key(enterprise_id: str) -> str:
    digest = hashlib.sha1((enterprise_id or "default").encode("utf-8")).hexdigest()[:24]
    return "UPG_{0}".format(digest)


def _enterprise_lock(enterprise_id: str) -> threading.Lock:
    key = enterprise_id or "default"
    with _SUBMIT_LOCKS_GUARD:
        lock = _SUBMIT_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _SUBMIT_LOCKS[key] = lock
        return lock


def extract_observed_current_images(response: Any, targets: Dict[str, str]) -> Dict[str, str]:
    """Extract currently running component images observed during read-only planning."""
    if not isinstance(response, dict) or not isinstance(targets, dict) or not targets:
        return {}
    items = response.get("list")
    if not isinstance(items, list):
        return {}
    observed: Dict[str, str] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if not isinstance(name, str) or name not in targets:
            continue
        image = item.get("current_image") or item.get("previous_image")
        if not isinstance(image, str) or not image.strip():
            pods = item.get("pod_images")
            if isinstance(pods, list):
                for pod in pods:
                    if isinstance(pod, dict) and isinstance(pod.get("image"), str) and pod["image"].strip():
                        image = pod["image"].strip()
                        break
        if isinstance(image, str) and image.strip():
            observed[name] = image.strip()
    return observed


def response_has_active_rollout(response: Any, targets: Dict[str, str]) -> bool:
    """Return True if read-only planning status shows target rollout already in progress."""
    if not isinstance(response, dict) or not isinstance(targets, dict) or not targets:
        return False
    items = response.get("list")
    if not isinstance(items, list) or not items:
        return False
    for item in items:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if isinstance(name, str) and name in targets and item.get("target_image") == targets[name]:
            if item.get("status") == "Upgrading":
                return True
    return False


def merge_pre_upgrade_snapshot(
    existing_snapshot: Optional[Dict[str, Any]],
    observed_by_region: Dict[str, Dict[str, str]],
    receipt_by_region: Optional[Dict[str, Dict[str, str]]] = None,
    sqlite_backup_state: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build or backfill pre-upgrade snapshot WITHOUT overwriting existing original images."""
    snapshot: Dict[str, Any] = copy.deepcopy(existing_snapshot) if isinstance(existing_snapshot, dict) else {}
    snapshot.setdefault("captured_at", _utc_now())
    snapshot.setdefault("console_release", os.getenv("RELEASE_DESC", "").strip())
    regions_map: Dict[str, Dict[str, str]] = {}
    existing_regions = snapshot.get("regions")
    if isinstance(existing_regions, dict):
        for rname, comps in existing_regions.items():
            if isinstance(rname, str) and isinstance(comps, dict):
                regions_map[rname] = {
                    k: v
                    for k, v in comps.items()
                    if isinstance(k, str) and isinstance(v, str) and v
                }

    for source in (observed_by_region, receipt_by_region or {}):
        for rname, comps in source.items():
            if not isinstance(rname, str) or not isinstance(comps, dict):
                continue
            bucket = regions_map.setdefault(rname, {})
            for cname, image in comps.items():
                # Never overwrite an already-captured pre-upgrade image during retries.
                if isinstance(cname, str) and isinstance(image, str) and image and cname not in bucket:
                    bucket[cname] = image

    snapshot["regions"] = regions_map
    if "sqlite_backup_state" not in snapshot and sqlite_backup_state is not None:
        snapshot["sqlite_backup_state"] = sqlite_backup_state
    return snapshot


def _read_sqlite_backup_state() -> Optional[Dict[str, Any]]:
    if os.getenv("DB_TYPE", "").strip().lower() == "mysql":
        return None
    db_path = Path(os.getenv("SQLITE_DB_PATH", "/app/data/db.sqlite3").strip() or "/app/data/db.sqlite3")
    backup_dir_raw = os.getenv("SQLITE_BACKUP_DIR", "").strip()
    backup_dir = Path(backup_dir_raw) if backup_dir_raw else db_path.parent / "backups"
    state_path = backup_dir / "{0}.backup-state.json".format(db_path.name)
    if not state_path.is_file():
        return None
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _resolve_record_dir() -> Optional[Path]:
    explicit = os.getenv("PLATFORM_UPGRADE_RECORD_DIR", "").strip()
    if explicit:
        return Path(explicit)
    backup_dir = os.getenv("SQLITE_BACKUP_DIR", "").strip()
    if backup_dir:
        return Path(backup_dir)
    data_dir = os.getenv("DATA_DIR", "").strip()
    if data_dir and Path(data_dir).is_dir():
        return Path(data_dir) / "backups"
    default_data = Path("/app/data")
    if default_data.is_dir():
        return default_data / "backups"
    return None


class UpgradeRecordStore:
    """Persist platform upgrade records in ConsoleSysConfig + optional on-disk mirror."""

    def _load_db_record(self, enterprise_id: str) -> Optional[Dict[str, Any]]:
        try:
            from console.models.main import ConsoleSysConfig
            row = ConsoleSysConfig.objects.filter(key=_config_key(enterprise_id)).first()
            if row is None or not row.value:
                return None
            parsed = json.loads(row.value)
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

    def _save_db_record(self, enterprise_id: str, record: Dict[str, Any]) -> bool:
        try:
            from console.models.main import ConsoleSysConfig
            payload = json.dumps(record, ensure_ascii=False, sort_keys=True)
            ConsoleSysConfig.objects.update_or_create(
                key=_config_key(enterprise_id),
                defaults={
                    "type": "platform_upgrade",
                    "value": payload,
                    "desc": "Platform online upgrade state record",
                    "enable": True,
                    "enterprise_id": enterprise_id[:32],
                },
            )
            return True
        except Exception:
            return False

    def _record_file(self, enterprise_id: str) -> Optional[Path]:
        rec_dir = _resolve_record_dir()
        if rec_dir is None:
            return None
        return rec_dir / "platform-upgrade-record-{0}.json".format(_safe_id(enterprise_id))

    def _load_file_record(self, enterprise_id: str) -> Optional[Dict[str, Any]]:
        path = self._record_file(enterprise_id)
        if path is None or not path.is_file():
            return None
        try:
            parsed = json.loads(path.read_text(encoding="utf-8"))
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

    def _save_file_record(self, enterprise_id: str, record: Dict[str, Any], write_immutable_snapshot: bool = False) -> None:
        path = self._record_file(enterprise_id)
        if path is None:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
            tmp_path = path.parent / ".{0}.tmp.{1}".format(path.name, os.getpid())
            tmp_path.write_text(payload, encoding="utf-8")
            os.replace(str(tmp_path), str(path))

            if write_immutable_snapshot and isinstance(record.get("record_id"), str):
                stamp = datetime.datetime.utcnow().strftime("%Y%m%d-%H%M%S")
                snap_path = path.parent / "platform-upgrade-pre-{0}-{1}.json".format(stamp, record["record_id"][:8])
                if not snap_path.exists():
                    snap_tmp = path.parent / ".{0}.tmp.{1}".format(snap_path.name, os.getpid())
                    snap_tmp.write_text(payload, encoding="utf-8")
                    os.replace(str(snap_tmp), str(snap_path))
        except Exception as exc:
            logger.warning("failed to mirror upgrade record to disk: %s", type(exc).__name__)

    def load_latest(self, enterprise_id: str) -> Optional[Dict[str, Any]]:
        db_record = self._load_db_record(enterprise_id)
        if db_record is not None:
            return db_record
        return self._load_file_record(enterprise_id)

    def get_active_record(self, enterprise_id: str) -> Optional[Dict[str, Any]]:
        record = self.load_latest(enterprise_id)
        if record is None:
            return None
        if record.get("status") not in ACTIVE_RECORD_STATUSES:
            return None
        return record

    def save(self, enterprise_id: str, record: Dict[str, Any], write_immutable_snapshot: bool = False) -> Dict[str, Any]:
        record["updated_at"] = _utc_now()
        self._save_db_record(enterprise_id, record)
        self._save_file_record(enterprise_id, record, write_immutable_snapshot=write_immutable_snapshot)
        return record

    def detect_duplicate_submission(
        self,
        enterprise_id: str,
        original_targets: Dict[str, str],
        live_rollout_active: bool = False,
        idempotency_key: str = "",
    ) -> Tuple[bool, Optional[Dict[str, Any]], str]:
        """Return (is_duplicate, existing_record, message) if an active upgrade would be duplicated."""
        existing = self.get_active_record(enterprise_id)
        if existing is None:
            return False, None, ""
        status = existing.get("status")
        if status == "submitting":
            updated = _parse_utc(existing.get("updated_at") or existing.get("created_at"))
            if updated is None or (datetime.datetime.utcnow() - updated).total_seconds() < SUBMITTING_STALE_SECONDS:
                return True, existing, "已有升级请求正在提交中，请勿重复点击，稍后刷新查看进度"
        if status == "upgrading" and existing.get("original_targets") == original_targets:
            if idempotency_key and existing.get("idempotency_key") == idempotency_key:
                return True, existing, "相同升级任务已在执行中，已直接返回当前任务记录"
            if live_rollout_active:
                return True, existing, "当前版本升级正在滚动进行中，无需重复提交"
        return False, existing, ""

    def begin_submission(
        self,
        enterprise_id: str,
        version: str,
        original_targets: Dict[str, str],
        expected_regions: List[str],
        plans: List[Dict[str, Any]],
        observed_by_region: Dict[str, Dict[str, str]],
        operator: str = "",
        idempotency_key: str = "",
    ) -> Dict[str, Any]:
        existing = self.get_active_record(enterprise_id)
        reuse_snapshot = (
            existing is not None
            and existing.get("status") == "partial_failed"
            and isinstance(existing.get("pre_upgrade_snapshot"), dict)
        )
        existing_snapshot = existing.get("pre_upgrade_snapshot") if reuse_snapshot and existing is not None else None
        snapshot = merge_pre_upgrade_snapshot(
            existing_snapshot=existing_snapshot,
            observed_by_region=observed_by_region,
            sqlite_backup_state=_read_sqlite_backup_state(),
        )
        plan_regions = [{
            "region_name": plan["region_name"],
            "namespace": plan["namespace"],
            "targets": dict(plan["targets"]),
            "omitted_components": list(plan["omitted_components"]),
        } for plan in plans]
        now = _utc_now()
        record: Dict[str, Any] = {
            "schema_version": RECORD_SCHEMA_VERSION,
            "record_id": str(existing.get("record_id")) if reuse_snapshot and existing is not None and existing.get("record_id") else uuid.uuid4().hex,
            "enterprise_id": enterprise_id,
            "version": version or (str(existing.get("version")) if reuse_snapshot and existing is not None and existing.get("version") else ""),
            "status": "submitting",
            "plan_version": 1,
            "expected_regions": list(expected_regions),
            "original_targets": dict(original_targets),
            "plan": {
                "plan_version": 1,
                "expected_regions": list(expected_regions),
                "regions": plan_regions,
            },
            "pre_upgrade_snapshot": snapshot,
            "submission": None,
            "submission_receipt": None,
            "operator": operator,
            "idempotency_key": idempotency_key,
            "created_at": str(existing.get("created_at")) if reuse_snapshot and existing is not None and existing.get("created_at") else now,
            "updated_at": now,
        }
        return self.save(enterprise_id, record, write_immutable_snapshot=not reuse_snapshot)

    def finish_submission(
        self,
        enterprise_id: str,
        record: Dict[str, Any],
        success: bool,
        http_status: int,
        message: str,
        results: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        receipt_prev: Dict[str, Dict[str, str]] = {}
        for item in results:
            rname = item.get("region_name")
            prev = item.get("previous_targets")
            if isinstance(rname, str) and isinstance(prev, dict) and prev:
                receipt_prev[rname] = {
                    k: v for k, v in prev.items() if isinstance(k, str) and isinstance(v, str) and v
                }

        record["pre_upgrade_snapshot"] = merge_pre_upgrade_snapshot(
            existing_snapshot=record.get("pre_upgrade_snapshot"),
            observed_by_region={},
            receipt_by_region=receipt_prev,
        )
        # Ensure each region entry also exposes the best-known pre-upgrade images.
        snapshot_regions = record["pre_upgrade_snapshot"].get("regions", {})
        for item in results:
            rname = item.get("region_name")
            if isinstance(rname, str) and isinstance(snapshot_regions, dict):
                known_prev = snapshot_regions.get(rname)
                if isinstance(known_prev, dict) and known_prev:
                    merged_prev = dict(known_prev)
                    if isinstance(item.get("previous_targets"), dict):
                        for k, v in item["previous_targets"].items():
                            merged_prev.setdefault(k, v)
                    item["previous_targets"] = merged_prev

        record["status"] = "upgrading" if success else "partial_failed"
        record["submission"] = {
            "success": success,
            "http_status": http_status,
            "message": message,
            "regions": copy.deepcopy(results),
            "submitted_at": _utc_now(),
        }
        record["submission_receipt"] = {
            "_code": http_status,
            "status_code": http_status,
            "response_data": {
                "code": http_status,
                "msg": "success" if success else "upgrade request failed",
                "msg_show": message,
                "data": {
                    "success": success,
                    "plan_version": 1,
                    "expected_regions": list(record.get("expected_regions", [])),
                    "regions": copy.deepcopy(results),
                },
            },
        }
        return self.save(enterprise_id, record, write_immutable_snapshot=False)

    def mark_status(self, enterprise_id: str, action: str, record_id: str = "") -> Optional[Dict[str, Any]]:
        if action not in ("complete", "dismiss"):
            return None
        record = self.load_latest(enterprise_id)
        if record is None:
            return None
        if record_id and record.get("record_id") != record_id:
            return record
        record["status"] = "completed" if action == "complete" else "dismissed"
        if action == "complete":
            record["completed_at"] = _utc_now()
        else:
            record["dismissed_at"] = _utc_now()
        return self.save(enterprise_id, record, write_immutable_snapshot=False)

    def acquire_lock(self, enterprise_id: str, blocking: bool = False) -> bool:
        return _enterprise_lock(enterprise_id).acquire(blocking=blocking)

    def release_lock(self, enterprise_id: str) -> None:
        lock = _enterprise_lock(enterprise_id)
        try:
            lock.release()
        except RuntimeError:
            pass


upgrade_record_store = UpgradeRecordStore()
