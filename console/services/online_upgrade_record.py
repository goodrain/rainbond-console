"""Server-side platform upgrade record persistence, distributed atomic claim,
pre-mutation immutable snapshots, and interrupted-submission reconciliation.

Design invariants:
1. Cross-process & cross-replica atomic claim: uses ConsoleSysConfig UNIQUE key
   row lock (MySQL & SQLite) + OS-level fcntl.flock lockfile on record_dir so
   two independent Gunicorn workers or Kubernetes replicas cannot race between
   duplicate detection and record creation.
2. Hard-fail persistence: when a durable store (DB or record_dir) is configured
   and fails to persist the pre-mutation record/snapshot, abort BEFORE patching
   any cluster image.
3. Strict task & target ownership: validate record_id and owner_token on writes;
   never mix a different target version into an existing partial_failed record.
4. Interrupted-submission reconciliation: when a submitting record outlives its
   live worker lease (e.g., Console restarted mid-POST) or times out, query
   every planned cluster read-only to classify applied / partial / not_applied
   instead of polling forever or blindly resubmitting.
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

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback
    fcntl = None  # type: ignore[assignment]

logger = logging.getLogger("default")

RECORD_SCHEMA_VERSION = 1
ACTIVE_RECORD_STATUSES = frozenset(("submitting", "upgrading", "partial_failed", "unconfirmed"))
SUBMITTING_LEASE_SECONDS = 120
SUBMITTING_RECONCILE_AFTER_SECONDS = 30

_MEM_LOCKS_GUARD = threading.Lock()
_MEM_LOCKS: Dict[str, threading.Lock] = {}


class UpgradeRecordPersistenceError(RuntimeError):
    """Raised when the mandatory pre-mutation upgrade record cannot be persisted."""


class UpgradeSubmissionConflictError(RuntimeError):
    """Raised when an active or incomplete upgrade blocks a concurrent/conflicting submit."""

    def __init__(self, code: str, message: str, record: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(message)
        self.code = code
        self.record = record


def _utc_now_dt() -> datetime.datetime:
    return datetime.datetime.utcnow()


def _utc_now() -> str:
    return _utc_now_dt().strftime("%Y-%m-%dT%H:%M:%SZ")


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


def _lock_config_key(enterprise_id: str) -> str:
    digest = hashlib.sha1((enterprise_id or "default").encode("utf-8")).hexdigest()[:20]
    return "UPG_LK_{0}".format(digest)


def _mem_lock(enterprise_id: str) -> threading.Lock:
    key = enterprise_id or "default"
    with _MEM_LOCKS_GUARD:
        lock = _MEM_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _MEM_LOCKS[key] = lock
        return lock


def _atomic_write_text(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / ".{0}.tmp.{1}.{2}".format(path.name, os.getpid(), uuid.uuid4().hex[:8])
    try:
        with tmp_path.open("w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(tmp_path), str(path))
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def extract_observed_current_images(response: Any, targets: Dict[str, str]) -> Dict[str, str]:
    """Extract currently running/configured component images observed during read-only planning."""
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


def _targets_match_snapshot(targets: Dict[str, str], snapshot: Any) -> bool:
    if not isinstance(targets, dict) or not targets or not isinstance(snapshot, dict):
        return False
    regions = snapshot.get("regions")
    if not isinstance(regions, dict) or not regions:
        return False
    combined: Dict[str, str] = {}
    for comps in regions.values():
        if isinstance(comps, dict):
            for k, v in comps.items():
                if isinstance(k, str) and isinstance(v, str) and v:
                    combined.setdefault(k, v)
    return bool(combined) and all(combined.get(name) == image for name, image in targets.items())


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
                if isinstance(cname, str) and isinstance(image, str) and image and cname not in bucket:
                    bucket[cname] = image

    snapshot["regions"] = regions_map
    if "sqlite_backup_state" not in snapshot and sqlite_backup_state is not None:
        snapshot["sqlite_backup_state"] = sqlite_backup_state
    return snapshot


def compute_auto_recovery_policy(record: Dict[str, Any]) -> Dict[str, Any]:
    """Explicitly classify what can be auto-handled online vs requires operator DB recovery."""
    status = record.get("status")
    submission = record.get("submission") if isinstance(record.get("submission"), dict) else {}
    regions = submission.get("regions") if isinstance(submission.get("regions"), list) else []
    snapshot = record.get("pre_upgrade_snapshot") if isinstance(record.get("pre_upgrade_snapshot"), dict) else {}
    snap_regions = snapshot.get("regions") if isinstance(snapshot.get("regions"), dict) else {}

    failed_regions: List[str] = []
    console_patched = False
    all_patched_have_prev = True
    for item in regions:
        if not isinstance(item, dict):
            continue
        rname = item.get("region_name")
        if item.get("success") is False and isinstance(rname, str):
            failed_regions.append(rname)
        comps = item.get("components") if isinstance(item.get("components"), list) else []
        prev_map = snap_regions.get(rname) if isinstance(rname, str) and isinstance(snap_regions.get(rname), dict) else {}
        for comp in comps:
            if not isinstance(comp, dict):
                continue
            cname = comp.get("name")
            if comp.get("status") == "Accepted":
                if cname == "rbd-app-ui":
                    console_patched = True
                if isinstance(cname, str) and not (
                    isinstance(comp.get("previous_image"), str) and comp.get("previous_image")
                    or isinstance(prev_map.get(cname), str) and prev_map.get(cname)
                ):
                    all_patched_have_prev = False

    image_only_rollback_safe = (not console_patched) and all_patched_have_prev and bool(snap_regions)
    if status == "upgrading":
        tier = "auto_polling"
        reason = "集群已接受升级请求，系统自动轮询并在控制台重启期间自动重连核实。"
    elif status == "partial_failed":
        tier = "controlled_online_recovery" if not console_patched else "operator_offline_recovery"
        if not console_patched:
            reason = "控制台未变更数据库结构，可在线仅重试失败集群或安全回退已变更组件镜像。"
        else:
            reason = "控制台镜像已下发并可能触发数据库迁移，禁止盲目覆盖可能已有新写入的数据库；需核实库兼容性或由集群运维按基线快照评估恢复。"
    elif status == "unconfirmed":
        tier = "controlled_online_recovery"
        reason = "上次提交结果未确认或未落盘到集群，请先核实各集群状态后再决定重试或清除。"
    else:
        tier = "auto_polling"
        reason = ""

    return {
        "tier": tier,
        "failed_regions": failed_regions,
        "can_retry_failed_regions": status == "partial_failed" and bool(failed_regions),
        "image_only_rollback_safe": image_only_rollback_safe,
        "requires_operator_db_check": console_patched and status in ("partial_failed", "unconfirmed"),
        "reason": reason,
    }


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


class _LeaseHandle:
    def __init__(
        self,
        enterprise_id: str,
        owner_token: str,
        db_lock_key: Optional[str] = None,
        db_lock_value: Optional[str] = None,
        file_fd: Optional[int] = None,
        file_path: Optional[Path] = None,
        mem_lock: Optional[threading.Lock] = None,
    ) -> None:
        self.enterprise_id = enterprise_id
        self.owner_token = owner_token
        self.db_lock_key = db_lock_key
        self.db_lock_value = db_lock_value
        self.file_fd = file_fd
        self.file_path = file_path
        self.mem_lock = mem_lock


class UpgradeRecordStore:
    """Persist platform upgrade records with atomic multi-process/multi-replica locking."""

    def _console_config_model(self) -> Any:
        try:
            from console.models.main import ConsoleSysConfig
            return ConsoleSysConfig
        except Exception:
            return None

    def _db_table_usable(self) -> bool:
        model = self._console_config_model()
        if model is None:
            return False
        try:
            model.objects.filter(key="__probe__").exists()
            return True
        except Exception:
            return False

    def _load_db_record(self, enterprise_id: str) -> Optional[Dict[str, Any]]:
        model = self._console_config_model()
        if model is None:
            return None
        try:
            row = model.objects.filter(key=_config_key(enterprise_id)).first()
            if row is None or not row.value:
                return None
            parsed = json.loads(row.value)
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

    def _save_db_record(self, enterprise_id: str, record: Dict[str, Any]) -> Tuple[bool, Optional[Exception]]:
        model = self._console_config_model()
        if model is None or not self._db_table_usable():
            return False, None
        try:
            payload = json.dumps(record, ensure_ascii=False, sort_keys=True)
            model.objects.update_or_create(
                key=_config_key(enterprise_id),
                defaults={
                    "type": "platform_upgrade",
                    "value": payload,
                    "desc": "Platform online upgrade state record",
                    "enable": True,
                    "enterprise_id": enterprise_id[:32],
                },
            )
            return True, None
        except Exception as exc:
            return False, exc

    def _record_file(self, enterprise_id: str) -> Optional[Path]:
        rec_dir = _resolve_record_dir()
        if rec_dir is None:
            return None
        return rec_dir / "platform-upgrade-record-{0}.json".format(_safe_id(enterprise_id))

    def _lock_file(self, enterprise_id: str) -> Optional[Path]:
        rec_dir = _resolve_record_dir()
        if rec_dir is None:
            return None
        return rec_dir / ".upgrade-submit-{0}.lock".format(_safe_id(enterprise_id))

    def _load_file_record(self, enterprise_id: str) -> Optional[Dict[str, Any]]:
        path = self._record_file(enterprise_id)
        if path is None or not path.is_file():
            return None
        try:
            parsed = json.loads(path.read_text(encoding="utf-8"))
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

    def _save_file_record(
        self,
        enterprise_id: str,
        record: Dict[str, Any],
        write_immutable_snapshot: bool = False,
    ) -> Tuple[bool, Optional[Exception]]:
        path = self._record_file(enterprise_id)
        if path is None:
            return False, None
        try:
            payload = json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
            _atomic_write_text(path, payload)
            if write_immutable_snapshot and isinstance(record.get("record_id"), str):
                stamp = _utc_now_dt().strftime("%Y%m%d-%H%M%S")
                snap_path = path.parent / "platform-upgrade-pre-{0}-{1}.json".format(stamp, record["record_id"][:8])
                if not snap_path.exists():
                    _atomic_write_text(snap_path, payload)
            return True, None
        except Exception as exc:
            logger.warning("failed to mirror upgrade record to disk: %s", type(exc).__name__)
            return False, exc

    def _acquire_db_lease(self, enterprise_id: str, owner_token: str) -> Tuple[Optional[bool], Optional[str], Optional[str]]:
        """Acquire atomic DB-level UNIQUE row lease. Returns (None, None, None) if DB unavailable."""
        model = self._console_config_model()
        if model is None or not self._db_table_usable():
            return None, None, None
        try:
            from django.db import IntegrityError
        except Exception:
            IntegrityError = Exception  # type: ignore[assignment,misc]

        lock_key = _lock_config_key(enterprise_id)
        now = _utc_now_dt()
        expires = now + datetime.timedelta(seconds=SUBMITTING_LEASE_SECONDS)
        lease_value = json.dumps({
            "owner": owner_token,
            "pid": os.getpid(),
            "acquired_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "expires_at": expires.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }, sort_keys=True)
        try:
            model.objects.create(
                key=lock_key,
                type="platform_upgrade_lock",
                value=lease_value,
                desc="Atomic platform upgrade submission lease",
                enable=True,
                enterprise_id=enterprise_id[:32],
            )
            return True, lock_key, lease_value
        except IntegrityError:
            # Another worker/replica holds the unique lock key; inspect expiration atomically.
            existing = model.objects.filter(key=lock_key).first()
            if existing is None:
                return False, None, None
            old_val = existing.value or ""
            try:
                parsed = json.loads(old_val)
                exp_dt = _parse_utc(parsed.get("expires_at")) if isinstance(parsed, dict) else None
            except Exception:
                exp_dt = None
            if exp_dt is not None and exp_dt > now:
                return False, None, None
            # Expired lease: atomically compare-and-swap via WHERE value = old_val.
            updated = model.objects.filter(key=lock_key, value=old_val).update(value=lease_value)
            if updated == 1:
                return True, lock_key, lease_value
            return False, None, None

    def _acquire_file_lease(self, enterprise_id: str, owner_token: str) -> Tuple[Optional[bool], Optional[int], Optional[Path]]:
        lock_path = self._lock_file(enterprise_id)
        if lock_path is None:
            return None, None, None
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o644)
        if fcntl is not None:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                os.close(fd)
                return False, None, None
        now = _utc_now_dt()
        expires = now + datetime.timedelta(seconds=SUBMITTING_LEASE_SECONDS)
        payload = json.dumps({
            "owner": owner_token,
            "pid": os.getpid(),
            "acquired_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "expires_at": expires.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }).encode("utf-8")
        os.ftruncate(fd, 0)
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, payload)
        os.fsync(fd)
        return True, fd, lock_path

    def acquire_lease(self, enterprise_id: str) -> Optional[_LeaseHandle]:
        """Acquire atomic cross-process / cross-replica submission lease (non-blocking)."""
        owner_token = uuid.uuid4().hex
        db_ok, db_key, db_val = self._acquire_db_lease(enterprise_id, owner_token)
        if db_ok is False:
            return None
        file_ok, file_fd, file_path = self._acquire_file_lease(enterprise_id, owner_token)
        if file_ok is False:
            if db_ok and db_key and db_val:
                self._release_db_lease(db_key, db_val)
            return None
        mem_lock: Optional[threading.Lock] = None
        if db_ok is None and file_ok is None:
            lock = _mem_lock(enterprise_id)
            if not lock.acquire(blocking=False):
                return None
            mem_lock = lock
        return _LeaseHandle(
            enterprise_id=enterprise_id,
            owner_token=owner_token,
            db_lock_key=db_key,
            db_lock_value=db_val,
            file_fd=file_fd,
            file_path=file_path,
            mem_lock=mem_lock,
        )

    def _release_db_lease(self, lock_key: str, lock_value: str) -> None:
        model = self._console_config_model()
        if model is None:
            return
        try:
            model.objects.filter(key=lock_key, value=lock_value).delete()
        except Exception:
            pass

    def release_lease(self, handle: Optional[_LeaseHandle]) -> None:
        if handle is None:
            return
        if handle.db_lock_key and handle.db_lock_value:
            self._release_db_lease(handle.db_lock_key, handle.db_lock_value)
        if handle.file_fd is not None:
            try:
                if fcntl is not None:
                    fcntl.flock(handle.file_fd, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                os.close(handle.file_fd)
            except OSError:
                pass
        if handle.mem_lock is not None:
            try:
                handle.mem_lock.release()
            except RuntimeError:
                pass

    def is_lease_held(self, enterprise_id: str) -> bool:
        """Non-destructively probe whether another live worker currently holds the submit lease."""
        handle = self.acquire_lease(enterprise_id)
        if handle is None:
            return True
        self.release_lease(handle)
        return False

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

    def save(
        self,
        enterprise_id: str,
        record: Dict[str, Any],
        write_immutable_snapshot: bool = False,
        require_persistence: bool = True,
    ) -> Dict[str, Any]:
        record["updated_at"] = _utc_now()
        record["recovery_policy"] = compute_auto_recovery_policy(record)
        db_configured = self._db_table_usable()
        file_configured = self._record_file(enterprise_id) is not None

        db_ok, db_err = self._save_db_record(enterprise_id, record) if db_configured else (False, None)
        file_ok, file_err = self._save_file_record(
            enterprise_id, record, write_immutable_snapshot=write_immutable_snapshot
        ) if file_configured else (False, None)

        if require_persistence and (db_configured or file_configured):
            if db_configured and not db_ok:
                raise UpgradeRecordPersistenceError(
                    "failed to persist platform upgrade record to database: {0}".format(db_err)
                )
            if file_configured and not file_ok:
                raise UpgradeRecordPersistenceError(
                    "failed to persist immutable upgrade snapshot to disk: {0}".format(file_err)
                )
        return record

    def claim_submission(
        self,
        enterprise_id: str,
        version: str,
        original_targets: Dict[str, str],
        expected_regions: List[str],
        plans: List[Dict[str, Any]],
        observed_by_region: Dict[str, Dict[str, str]],
        live_rollout_active: bool = False,
        operator: str = "",
        idempotency_key: str = "",
        allow_retry_failed: bool = False,
        require_recovery_point: Optional[bool] = None,
    ) -> Tuple[_LeaseHandle, Dict[str, Any]]:
        """Atomically acquire lease, check duplicates/conflicts, and persist pre-mutation snapshot."""
        lease = self.acquire_lease(enterprise_id)
        if lease is None:
            active = self.get_active_record(enterprise_id)
            raise UpgradeSubmissionConflictError(
                "UPGRADE_ALREADY_IN_PROGRESS",
                "已有升级请求正在提交中，请勿重复点击，稍后刷新查看进度",
                record=active,
            )

        try:
            existing = self.get_active_record(enterprise_id)
            if existing is not None:
                status = existing.get("status")
                if status == "submitting":
                    raise UpgradeSubmissionConflictError(
                        "UPGRADE_ALREADY_IN_PROGRESS",
                        "上一次升级提交尚未确认完成，请先刷新核实各集群实际状态，切勿重复提交",
                        record=existing,
                    )
                if status == "upgrading":
                    if existing.get("original_targets") != original_targets:
                        raise UpgradeSubmissionConflictError(
                            "UPGRADE_ALREADY_IN_PROGRESS",
                            "当前已有其他目标版本的升级任务尚未完成，请等待完成或核实后再发起新版本升级",
                            record=existing,
                        )
                    if not allow_retry_failed:
                        if idempotency_key and existing.get("idempotency_key") == idempotency_key:
                            raise UpgradeSubmissionConflictError(
                                "UPGRADE_ALREADY_IN_PROGRESS",
                                "相同升级任务已在执行中，已直接返回当前任务记录",
                                record=existing,
                            )
                        if live_rollout_active:
                            raise UpgradeSubmissionConflictError(
                                "UPGRADE_ALREADY_IN_PROGRESS",
                                "当前版本升级正在滚动进行中，无需重复提交",
                                record=existing,
                            )
                if status == "partial_failed":
                    same_targets = (
                        existing.get("original_targets") == original_targets
                        and existing.get("expected_regions") == expected_regions
                    )
                    is_rollback = _targets_match_snapshot(original_targets, existing.get("pre_upgrade_snapshot"))
                    if not same_targets and not is_rollback:
                        raise UpgradeSubmissionConflictError(
                            "UPGRADE_PREVIOUS_INCOMPLETE",
                            "上一次升级任务存在未处理失败，请先重试失败集群、回退原镜像或确认清除后再发起不同版本升级",
                            record=existing,
                        )

            reuse_snapshot = (
                existing is not None
                and existing.get("status") in ("partial_failed", "upgrading")
                and (existing.get("status") == "partial_failed" or allow_retry_failed)
                and existing.get("original_targets") == original_targets
                and existing.get("expected_regions") == expected_regions
                and isinstance(existing.get("pre_upgrade_snapshot"), dict)
            )
            existing_snapshot = existing.get("pre_upgrade_snapshot") if reuse_snapshot and existing is not None else None
            snapshot = merge_pre_upgrade_snapshot(
                existing_snapshot=existing_snapshot,
                observed_by_region=observed_by_region,
                sqlite_backup_state=_read_sqlite_backup_state(),
            )
            # Validate recovery-point completeness whenever durable persistence is active.
            durable_active = self._db_table_usable() or (self._record_file(enterprise_id) is not None)
            enforce_recovery_point = durable_active if require_recovery_point is None else require_recovery_point
            missing_prev: List[str] = []
            snap_regions = snapshot.get("regions", {})
            for plan in plans:
                rname = plan.get("region_name")
                rtargets = plan.get("targets") if isinstance(plan.get("targets"), dict) else {}
                rmap = snap_regions.get(rname, {}) if isinstance(snap_regions, dict) and isinstance(rname, str) else {}
                for cname in rtargets:
                    if not (isinstance(rmap, dict) and isinstance(rmap.get(cname), str) and rmap.get(cname)):
                        missing_prev.append("{0}/{1}".format(rname, cname))
            snapshot["recovery_point_complete"] = len(missing_prev) == 0
            snapshot["missing_previous_images"] = missing_prev
            if enforce_recovery_point and missing_prev:
                raise UpgradeRecordPersistenceError(
                    "无法采集升级前完整原镜像恢复点（缺少: {0}），已拦截本次升级以保障可回退".format(
                        ", ".join(missing_prev[:8])
                    )
                )
            plan_regions = [{
                "region_name": plan["region_name"],
                "namespace": plan["namespace"],
                "targets": dict(plan["targets"]),
                "omitted_components": list(plan["omitted_components"]),
            } for plan in plans]
            now = _utc_now()
            record_id = (
                str(existing.get("record_id"))
                if reuse_snapshot and existing is not None and existing.get("record_id")
                else uuid.uuid4().hex
            )
            record: Dict[str, Any] = {
                "schema_version": RECORD_SCHEMA_VERSION,
                "record_id": record_id,
                "owner_token": lease.owner_token,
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
            saved = self.save(
                enterprise_id,
                record,
                write_immutable_snapshot=not reuse_snapshot,
                require_persistence=True,
            )
            return lease, saved
        except Exception:
            self.release_lease(lease)
            raise

    def finish_submission(
        self,
        enterprise_id: str,
        record: Dict[str, Any],
        owner_token: str,
        success: bool,
        http_status: int,
        message: str,
        results: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        # Verify record ownership before overwriting persisted state.
        current = self.load_latest(enterprise_id)
        if current is not None and current.get("record_id") and current.get("owner_token"):
            if current.get("record_id") != record.get("record_id") or current.get("owner_token") != owner_token:
                raise UpgradeSubmissionConflictError(
                    "UPGRADE_RECORD_OWNERSHIP_LOST",
                    "升级任务记录已被更新任务接管，放弃写入过期回执",
                    record=current,
                )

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
        return self.save(enterprise_id, record, write_immutable_snapshot=False, require_persistence=False)

    def reconcile_submitting_record(self, enterprise_id: str, client: Any) -> Optional[Dict[str, Any]]:
        """Reconcile an interrupted/timed-out submitting record via read-only cluster status queries."""
        record = self.get_active_record(enterprise_id)
        if record is None or record.get("status") != "submitting":
            return record

        updated_dt = _parse_utc(record.get("updated_at") or record.get("created_at"))
        elapsed = (_utc_now_dt() - updated_dt).total_seconds() if updated_dt else SUBMITTING_RECONCILE_AFTER_SECONDS + 1
        # If another live worker still holds the lease and hasn't exceeded reconcile grace, let it finish.
        if elapsed < SUBMITTING_RECONCILE_AFTER_SECONDS and self.is_lease_held(enterprise_id):
            return record

        lease = self.acquire_lease(enterprise_id)
        if lease is None:
            return self.get_active_record(enterprise_id)
        try:
            fresh = self.get_active_record(enterprise_id)
            if fresh is None or fresh.get("status") != "submitting":
                return fresh
            plan = fresh.get("plan") if isinstance(fresh.get("plan"), dict) else {}
            plan_regions = plan.get("regions") if isinstance(plan.get("regions"), list) else []
            if not plan_regions:
                fresh["status"] = "unconfirmed"
                fresh["reconciled_outcome"] = "missing_plan"
                return self.save(enterprise_id, fresh, require_persistence=False)

            snap_regions = (
                fresh.get("pre_upgrade_snapshot", {}).get("regions", {})
                if isinstance(fresh.get("pre_upgrade_snapshot"), dict) else {}
            )
            reconciled_regions: List[Dict[str, Any]] = []
            outcomes: List[str] = []
            for rplan in plan_regions:
                rname = rplan.get("region_name")
                rtargets = rplan.get("targets") if isinstance(rplan.get("targets"), dict) else {}
                namespace = rplan.get("namespace", "rbd-system")
                omitted = rplan.get("omitted_components", [])
                prev_map = snap_regions.get(rname, {}) if isinstance(snap_regions, dict) and isinstance(rname, str) else {}
                try:
                    resp = client.list_upgrade_status(rname, targets=rtargets, planning=True)
                    items = resp.get("list") if isinstance(resp, dict) and isinstance(resp.get("list"), list) else []
                except Exception:
                    outcomes.append("unreachable")
                    reconciled_regions.append({
                        "region_name": rname,
                        "targets": rtargets,
                        "previous_targets": dict(prev_map) if isinstance(prev_map, dict) else {},
                        "namespace": namespace,
                        "omitted_components": omitted,
                        "phase": "submit",
                        "success": False,
                        "components": [],
                        "error": "无法读取集群实际状态，请稍后重新核实",
                        "http_status": 502,
                        "preflight_code": "",
                    })
                    continue

                by_name = {item.get("name"): item for item in items if isinstance(item, dict) and isinstance(item.get("name"), str)}
                applied_count = 0
                completed_count = 0
                comp_receipts: List[Dict[str, Any]] = []
                for cname, timg in rtargets.items():
                    obs = by_name.get(cname, {})
                    obs_status = obs.get("status", "")
                    obs_msg = str(obs.get("message") or "")
                    obs_cur = str(obs.get("current_image") or "")
                    mismatch = "does not match" in obs_msg.lower() or (obs_cur and obs_cur != timg and obs_status == "Failed")
                    if obs_status == "Completed":
                        completed_count += 1
                        applied_count += 1
                        comp_receipts.append({
                            "name": cname,
                            "target_image": timg,
                            "previous_image": prev_map.get(cname, "") if isinstance(prev_map, dict) else "",
                            "status": "Accepted",
                            "generation": obs.get("generation", 1),
                        })
                    elif obs_status == "Upgrading" or (not mismatch and obs_cur == timg):
                        applied_count += 1
                        comp_receipts.append({
                            "name": cname,
                            "target_image": timg,
                            "previous_image": prev_map.get(cname, "") if isinstance(prev_map, dict) else "",
                            "status": "Accepted",
                            "generation": obs.get("generation", 1),
                        })
                    else:
                        comp_receipts.append({
                            "name": cname,
                            "target_image": timg,
                            "previous_image": prev_map.get(cname, obs_cur) if isinstance(prev_map, dict) else obs_cur,
                            "status": "Failed",
                            "message": obs_msg or "目标镜像尚未下发到该组件",
                            "generation": obs.get("generation", 0),
                        })

                if completed_count == len(rtargets) and rtargets:
                    outcomes.append("completed")
                    reg_ok = True
                    reg_err = ""
                elif applied_count == len(rtargets) and rtargets:
                    outcomes.append("applied")
                    reg_ok = True
                    reg_err = ""
                elif applied_count > 0:
                    outcomes.append("partial")
                    reg_ok = False
                    reg_err = "提交中断，仅部分组件镜像已变更，请核实后处理"
                else:
                    outcomes.append("not_applied")
                    reg_ok = False
                    reg_err = "提交中断，该集群镜像尚未变更"

                reconciled_regions.append({
                    "region_name": rname,
                    "targets": rtargets,
                    "previous_targets": dict(prev_map) if isinstance(prev_map, dict) else {},
                    "namespace": namespace,
                    "omitted_components": omitted,
                    "phase": "submit",
                    "success": reg_ok,
                    "components": comp_receipts,
                    "error": reg_err,
                    "http_status": 200 if reg_ok else 502,
                    "preflight_code": "",
                })

            fresh["reconciled_at"] = _utc_now()
            if all(o == "completed" for o in outcomes):
                fresh["status"] = "completed"
                fresh["reconciled_outcome"] = "completed"
                fresh["completed_at"] = _utc_now()
                http_code = 200
                msg = "经核实，所有集群目标镜像已完成升级"
                sub_ok = True
            elif all(o in ("applied", "completed") for o in outcomes):
                fresh["status"] = "upgrading"
                fresh["reconciled_outcome"] = "applied"
                http_code = 200
                msg = "上次提交中断，经只读核实各集群均已应用目标镜像，正在继续跟踪滚动进度"
                sub_ok = True
            elif all(o == "not_applied" for o in outcomes):
                fresh["status"] = "unconfirmed"
                fresh["reconciled_outcome"] = "not_applied"
                http_code = 502
                msg = "上次升级提交中断，经核实所有集群均未变更镜像，可清除记录后重新发起"
                sub_ok = False
            else:
                fresh["status"] = "partial_failed"
                fresh["reconciled_outcome"] = "partial_or_unreachable"
                http_code = 502
                msg = "上次提交中断，部分集群已变更或暂不可达，已保留原镜像快照，请核实后仅重试失败集群"
                sub_ok = False

            fresh["submission"] = {
                "success": sub_ok,
                "http_status": http_code,
                "message": msg,
                "regions": copy.deepcopy(reconciled_regions),
                "reconciled": True,
                "submitted_at": fresh.get("created_at") or _utc_now(),
            }
            if fresh["status"] in ("upgrading", "completed", "partial_failed"):
                fresh["submission_receipt"] = {
                    "_code": http_code,
                    "status_code": http_code,
                    "response_data": {
                        "code": http_code,
                        "msg": "success" if sub_ok else "upgrade request failed",
                        "msg_show": msg,
                        "data": {
                            "success": sub_ok,
                            "plan_version": 1,
                            "expected_regions": list(fresh.get("expected_regions", [])),
                            "regions": copy.deepcopy(reconciled_regions),
                        },
                    },
                }
            return self.save(enterprise_id, fresh, require_persistence=False)
        finally:
            self.release_lease(lease)

    def record_rollback_execution(
        self,
        enterprise_id: str,
        record_id: str,
        rollback_results: List[Dict[str, Any]],
        success: bool,
        message: str,
    ) -> Optional[Dict[str, Any]]:
        record = self.load_latest(enterprise_id)
        if record is None or (record_id and record.get("record_id") != record_id):
            return record
        history = record.get("rollback_history")
        if not isinstance(history, list):
            history = []
        history.append({
            "executed_at": _utc_now(),
            "success": success,
            "message": message,
            "regions": copy.deepcopy(rollback_results),
        })
        record["rollback_history"] = history
        record["status"] = "rolled_back" if success else "partial_failed"
        return self.save(enterprise_id, record, write_immutable_snapshot=False, require_persistence=False)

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
        return self.save(enterprise_id, record, write_immutable_snapshot=False, require_persistence=False)


upgrade_record_store = UpgradeRecordStore()
