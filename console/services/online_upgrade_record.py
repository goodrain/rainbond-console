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
ACTIVE_RECORD_STATUSES = frozenset(("submitting", "upgrading", "partial_failed", "unconfirmed", "rolling_back"))
TERMINAL_RECORD_STATUSES = frozenset(("completed", "dismissed", "aborted", "rolled_back"))
SUPERVISOR_ACTIVE_PHASES = frozenset(("CandidateVerifying", "RollingOut", "Observing", "AutoRollingBack"))
SUPERVISOR_TERMINAL_PHASES = frozenset(("AbortedBeforeCutover", "RolledBack", "RollbackFailed", "Completed"))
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


def upgrade_record_for_display(
    record: Optional[Dict[str, Any]],
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Keep terminal records out of the active task API, returning only a completion identity."""
    if not record:
        return None, None
    if record.get("status") in ACTIVE_RECORD_STATUSES:
        return record, None
    if record.get("status") != "completed":
        return None, None
    fields = ("record_id", "version", "expected_regions")
    if not all(record.get(field) for field in fields):
        return None, None
    return None, {field: record[field] for field in fields}


def compute_auto_recovery_policy(record: Dict[str, Any]) -> Dict[str, Any]:
    """Explicitly classify what can be auto-handled online vs requires operator DB recovery."""
    status = record.get("status")
    raw_submission = record.get("submission")
    submission: Dict[str, Any] = raw_submission if isinstance(raw_submission, dict) else {}
    raw_regions = submission.get("regions")
    regions: List[Any] = raw_regions if isinstance(raw_regions, list) else []
    raw_snapshot = record.get("pre_upgrade_snapshot")
    snapshot: Dict[str, Any] = raw_snapshot if isinstance(raw_snapshot, dict) else {}
    raw_snap_regions = snapshot.get("regions")
    snap_regions: Dict[str, Any] = raw_snap_regions if isinstance(raw_snap_regions, dict) else {}

    failed_regions: List[str] = []
    console_patched = False
    all_patched_have_prev = True
    for item in regions:
        if not isinstance(item, dict):
            continue
        rname = item.get("region_name")
        if item.get("success") is False and isinstance(rname, str):
            failed_regions.append(rname)
        raw_comps = item.get("components")
        comps: List[Any] = raw_comps if isinstance(raw_comps, list) else []
        raw_prev_map = snap_regions.get(rname) if isinstance(rname, str) else None
        prev_map: Dict[str, Any] = raw_prev_map if isinstance(raw_prev_map, dict) else {}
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
    if status == "rolling_back":
        tier = "rolling_back"
        reason = "平台正在将目标集群回退至升级前原镜像，请等待旧版本镜像与核心接口核实就绪。"
    elif status == "upgrading":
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


def _extract_region_upgrade_ids(record: Dict[str, Any]) -> Dict[str, str]:
    """Return {region_name: upgrade_id} bound to this specific upgrade record."""
    result: Dict[str, str] = {}
    sources: List[Any] = []
    sub = record.get("submission")
    if isinstance(sub, dict) and isinstance(sub.get("regions"), list):
        sources.append(sub["regions"])
    receipt = record.get("submission_receipt")
    if isinstance(receipt, dict):
        resp_data = receipt.get("response_data")
        if isinstance(resp_data, dict):
            data = resp_data.get("data")
            if isinstance(data, dict) and isinstance(data.get("regions"), list):
                sources.append(data["regions"])
    for region_list in sources:
        for item in region_list:
            if not isinstance(item, dict):
                continue
            rname = item.get("region_name")
            uid = item.get("upgrade_id")
            if isinstance(rname, str) and rname.strip() and isinstance(uid, str) and uid.strip():
                result.setdefault(rname.strip(), uid.strip())
    return result


def _sanitize_supervisor_observation(state: Dict[str, Any]) -> Dict[str, Any]:
    """Extract only structured non-sensitive watchdog fields for persistence."""
    out: Dict[str, Any] = {}
    for key in (
        "upgrade_id",
        "phase",
        "target_version",
        "previous_version",
        "message",
        "failure_reason",
        "updated_at",
    ):
        val = state.get(key)
        if isinstance(val, str):
            out[key] = val.strip()[:512]
    for bkey in ("old_version_available", "auto_rollback_triggered", "db_rollback_blocked_due_to_new_writes"):
        if isinstance(state.get(bkey), bool):
            out[bkey] = state[bkey]
    rb_comps = state.get("rolled_back_components")
    if isinstance(rb_comps, list):
        out["rolled_back_components"] = [str(c) for c in rb_comps if isinstance(c, str)][:16]
    return out


def _apply_supervisor_consensus(record: Dict[str, Any]) -> bool:
    """Transition an upgrading record once EVERY expected region reports a matched terminal phase.

    Returns True if record status changed. Never fires on missing/mismatched upgrade_id or
    while any cluster is still active.
    """
    if record.get("status") != "upgrading":
        return False
    raw_expected = record.get("expected_regions")
    expected_regions: List[str] = (
        [r for r in raw_expected if isinstance(r, str) and r]
        if isinstance(raw_expected, list) else []
    )
    if not expected_regions:
        return False
    expected_uids = _extract_region_upgrade_ids(record)
    if not expected_uids:
        return False
    raw_obs = record.get("supervisor_observations")
    observations: Dict[str, Any] = raw_obs if isinstance(raw_obs, dict) else {}

    matched_by_region: Dict[str, Dict[str, Any]] = {}
    for rname in expected_regions:
        expected_uid = expected_uids.get(rname, "")
        obs = observations.get(rname)
        if not expected_uid or not isinstance(obs, dict):
            return False
        obs_uid = obs.get("upgrade_id")
        phase = obs.get("phase")
        if not isinstance(obs_uid, str) or obs_uid.strip() != expected_uid:
            return False
        if not isinstance(phase, str) or phase not in SUPERVISOR_TERMINAL_PHASES:
            return False
        matched_by_region[rname] = obs

    phases = {rname: str(obs.get("phase", "")) for rname, obs in matched_by_region.items()}
    now = _utc_now()
    if all(p == "AbortedBeforeCutover" for p in phases.values()):
        reasons = [
            "{0}: {1}".format(r, obs.get("failure_reason") or obs.get("message") or "切换前验证未通过")
            for r, obs in matched_by_region.items()
        ]
        record["status"] = "aborted"
        record["aborted_at"] = now
        record["old_version_available"] = all(
            obs.get("old_version_available") is True for obs in matched_by_region.values()
        )
        record["terminal_reason"] = "; ".join(reasons)
        return True

    if all(p == "RolledBack" for p in phases.values()):
        reasons = [
            "{0}: {1}".format(r, obs.get("failure_reason") or obs.get("message") or "新版本验证异常已自动回退")
            for r, obs in matched_by_region.items()
        ]
        record["status"] = "rolled_back"
        record["rolled_back_at"] = now
        record["old_version_available"] = all(
            obs.get("old_version_available") is True for obs in matched_by_region.values()
        )
        record["terminal_reason"] = "; ".join(reasons)
        raw_hist = record.get("rollback_history")
        history: List[Any] = raw_hist if isinstance(raw_hist, list) else []
        already_recorded = any(
            isinstance(h, dict) and h.get("source") == "watchdog_auto_rollback"
            for h in history
        )
        if not already_recorded:
            history.append({
                "executed_at": now,
                "verified_at": now,
                "source": "watchdog_auto_rollback",
                "status": "rolled_back",
                "success": True,
                "message": "; ".join(reasons),
                "regions": [{
                    "region_name": r,
                    "upgrade_id": obs.get("upgrade_id", ""),
                    "phase": "RolledBack",
                    "old_version_available": obs.get("old_version_available") is True,
                    "rolled_back_components": obs.get("rolled_back_components", []),
                } for r, obs in matched_by_region.items()],
            })
            record["rollback_history"] = history
        return True

    if all(p == "Completed" for p in phases.values()):
        record["status"] = "completed"
        record["completed_at"] = now
        return True

    # Any RollbackFailed OR mixed multi-cluster outcome (e.g. A Completed + B AbortedBeforeCutover/RolledBack)
    # MUST transition to partial_failed (stays active to block blind duplicate submits until reconciled!).
    detail_parts = []
    for r, obs in matched_by_region.items():
        reason = obs.get("failure_reason") or obs.get("message") or obs.get("phase") or ""
        detail_parts.append("{0}({1}): {2}".format(r, obs.get("phase", ""), reason))
    record["status"] = "partial_failed"
    record["terminal_reason"] = "; ".join(detail_parts)
    return True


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
        expected_record_id: str = "",
        expected_submission_batch_id: str = "",
        expected_retry_regions: Optional[List[str]] = None,
        expected_rollback_history_count: Optional[int] = None,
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
            if allow_retry_failed:
                if existing is None or existing.get("status") not in ("partial_failed", "upgrading"):
                    raise UpgradeSubmissionConflictError(
                        "RETRY_FAILED_TASK_CHANGED",
                        "原升级任务状态已变化，无法执行仅重试失败集群，请刷新页面核实最新状态",
                        record=existing,
                    )
                if expected_record_id and existing.get("record_id") != expected_record_id:
                    raise UpgradeSubmissionConflictError(
                        "RETRY_FAILED_TASK_CHANGED",
                        "原升级任务已变更，请刷新页面核实最新状态后再重试",
                        record=existing,
                    )
                if existing.get("original_targets") != original_targets:
                    raise UpgradeSubmissionConflictError(
                        "RETRY_FAILED_TASK_CHANGED",
                        "原升级任务的目标组件镜像已变化，请刷新页面核实后再重试",
                        record=existing,
                    )
                if existing.get("expected_regions") != expected_regions:
                    raise UpgradeSubmissionConflictError(
                        "RETRY_FAILED_TASK_CHANGED",
                        "原升级任务的集群名单已变化，请刷新页面核实后再重试",
                        record=existing,
                    )
                existing_version = existing.get("version")
                if version and isinstance(existing_version, str) and existing_version and existing_version != version:
                    raise UpgradeSubmissionConflictError(
                        "RETRY_FAILED_TASK_CHANGED",
                        "原升级任务的目标版本已变化，请刷新页面核实后再重试",
                        record=existing,
                    )
                existing_sub = existing.get("submission")
                raw_cur_batch = existing_sub.get("batch_id") if isinstance(existing_sub, dict) else ""
                raw_cur_sub_at = existing_sub.get("submitted_at") if isinstance(existing_sub, dict) else ""
                current_batch_id = (
                    raw_cur_batch.strip()
                    if isinstance(raw_cur_batch, str) and raw_cur_batch.strip()
                    else (raw_cur_sub_at.strip() if isinstance(raw_cur_sub_at, str) else "")
                )
                if expected_submission_batch_id:
                    if current_batch_id != expected_submission_batch_id:
                        raise UpgradeSubmissionConflictError(
                            "RETRY_FAILED_BATCH_MISMATCH",
                            "原升级任务的执行批次已变化，请刷新页面核实最新结果后重新确认",
                            record=existing,
                        )
                elif current_batch_id:
                    raise UpgradeSubmissionConflictError(
                        "RETRY_FAILED_BATCH_REQUIRED",
                        "缺少打开确认窗口时的执行批次标识，请刷新页面核实最新结果后重新确认",
                        record=existing,
                    )
                if expected_rollback_history_count is not None:
                    raw_hist = existing.get("rollback_history")
                    cur_hist_len = len(raw_hist) if isinstance(raw_hist, list) else 0
                    if cur_hist_len != expected_rollback_history_count:
                        raise UpgradeSubmissionConflictError(
                            "RETRY_FAILED_TASK_CHANGED",
                            "原升级任务期间发生了新的回退记录，请刷新页面重新确认后再试",
                            record=existing,
                        )
                if expected_retry_regions is not None:
                    retry_set = set(expected_retry_regions)
                    if not retry_set or not retry_set.issubset(set(expected_regions)):
                        raise UpgradeSubmissionConflictError(
                            "RETRY_FAILED_SCOPE_CHANGED",
                            "确认重试的集群名单与当前任务不一致，请刷新页面重新确认",
                            record=existing,
                        )
                    # Cross-check persisted matched supervisor observations under the lock so a newly
                    # failed or rollback-incomplete cluster is never silently absorbed or retried.
                    expected_uids = _extract_region_upgrade_ids(existing)
                    raw_obs = existing.get("supervisor_observations")
                    if isinstance(raw_obs, dict):
                        for rname in expected_regions:
                            obs = raw_obs.get(rname)
                            if not isinstance(obs, dict):
                                continue
                            obs_uid = obs.get("upgrade_id")
                            obs_phase = obs.get("phase")
                            exp_uid = expected_uids.get(rname, "")
                            if not (isinstance(obs_phase, str) and obs_phase):
                                continue
                            if exp_uid and isinstance(obs_uid, str) and obs_uid.strip() and obs_uid.strip() != exp_uid:
                                raise UpgradeSubmissionConflictError(
                                    "RETRY_FAILED_TASK_CONFLICT",
                                    "集群 {0} 任务编号已变化，请刷新页面核实后再试".format(rname),
                                    record=existing,
                                )
                            if obs_phase == "RollbackFailed":
                                raise UpgradeSubmissionConflictError(
                                    "RETRY_FAILED_ROLLBACK_INCOMPLETE",
                                    "集群 {0} 的回退尚未完成，不能直接重升，请先核实回退状态".format(rname),
                                    record=existing,
                                )
                            if rname in retry_set and (obs_phase == "Completed" or obs_phase in SUPERVISOR_ACTIVE_PHASES):
                                raise UpgradeSubmissionConflictError(
                                    "RETRY_FAILED_SCOPE_CHANGED",
                                    "待重试集群 {0} 状态已变更为 {1}，请刷新页面重新确认".format(rname, obs_phase),
                                    record=existing,
                                )
                            if (rname not in retry_set
                                    and exp_uid
                                    and isinstance(obs_uid, str)
                                    and obs_uid.strip() == exp_uid
                                    and obs_phase in ("AbortedBeforeCutover", "RolledBack")):
                                raise UpgradeSubmissionConflictError(
                                    "RETRY_FAILED_SCOPE_CHANGED",
                                    "集群 {0} 已新增失败，为避免擅自扩大重试范围，请刷新页面重新确认".format(rname),
                                    record=existing,
                                )
            if existing is not None:
                status = existing.get("status")
                if status == "rolling_back":
                    raise UpgradeSubmissionConflictError(
                        "UPGRADE_ROLLBACK_IN_PROGRESS",
                        "当前正在安全回退至升级前版本，请等待旧版本核实完成后再操作",
                        record=existing,
                    )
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
                plan_region_name = plan.get("region_name")
                raw_rtargets = plan.get("targets")
                rtargets: Dict[str, Any] = raw_rtargets if isinstance(raw_rtargets, dict) else {}
                rmap = (
                    snap_regions.get(plan_region_name, {})
                    if isinstance(snap_regions, dict) and isinstance(plan_region_name, str)
                    else {}
                )
                for cname in rtargets:
                    if not (isinstance(rmap, dict) and isinstance(rmap.get(cname), str) and rmap.get(cname)):
                        missing_prev.append("{0}/{1}".format(plan_region_name, cname))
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
            if reuse_snapshot and existing is not None:
                if isinstance(existing.get("rollback_history"), list):
                    record["rollback_history"] = copy.deepcopy(existing["rollback_history"])
                if isinstance(existing.get("rollback_state"), dict):
                    record["rollback_state"] = copy.deepcopy(existing["rollback_state"])
                if isinstance(existing.get("supervisor_observations"), dict):
                    record["supervisor_observations"] = copy.deepcopy(existing["supervisor_observations"])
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
            "batch_id": uuid.uuid4().hex,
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
            raw_plan = fresh.get("plan")
            plan: Dict[str, Any] = raw_plan if isinstance(raw_plan, dict) else {}
            raw_plan_regions = plan.get("regions")
            plan_regions: List[Any] = raw_plan_regions if isinstance(raw_plan_regions, list) else []
            if not plan_regions:
                fresh["status"] = "unconfirmed"
                fresh["reconciled_outcome"] = "missing_plan"
                return self.save(enterprise_id, fresh, require_persistence=False)

            raw_pre_snap = fresh.get("pre_upgrade_snapshot")
            pre_snap: Dict[str, Any] = raw_pre_snap if isinstance(raw_pre_snap, dict) else {}
            raw_snap_regs = pre_snap.get("regions")
            snap_regions: Dict[str, Any] = raw_snap_regs if isinstance(raw_snap_regs, dict) else {}
            reconciled_regions: List[Dict[str, Any]] = []
            outcomes: List[str] = []
            for rplan in plan_regions:
                if not isinstance(rplan, dict):
                    continue
                rname = rplan.get("region_name")
                raw_rt = rplan.get("targets")
                rtargets: Dict[str, Any] = raw_rt if isinstance(raw_rt, dict) else {}
                namespace = rplan.get("namespace", "rbd-system")
                omitted = rplan.get("omitted_components", [])
                raw_pm = snap_regions.get(rname) if isinstance(rname, str) else None
                prev_map: Dict[str, Any] = raw_pm if isinstance(raw_pm, dict) else {}
                try:
                    resp = client.list_upgrade_status(rname, targets=rtargets, planning=True)
                    raw_items = resp.get("list") if isinstance(resp, dict) else None
                    items: List[Any] = raw_items if isinstance(raw_items, list) else []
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
                "batch_id": uuid.uuid4().hex,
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

    def start_rollback_execution(
        self,
        enterprise_id: str,
        record_id: str,
        rollback_regions: List[str],
        rollback_targets_by_region: Dict[str, Dict[str, str]],
        rollback_results: List[Dict[str, Any]],
        success: bool,
        message: str,
    ) -> Dict[str, Any]:
        """Atomically persist an in-progress rollback as rolling_back (never rolled_back on Accepted)."""
        lease = self.acquire_lease(enterprise_id)
        if lease is None:
            raise UpgradeSubmissionConflictError(
                "UPGRADE_LOCK_BUSY",
                "当前有另一项升级或回退操作正在写入，请稍后重试",
                record=self.load_latest(enterprise_id),
            )
        try:
            record = self.load_latest(enterprise_id)
            if record is None:
                raise UpgradeSubmissionConflictError("NO_ACTIVE_UPGRADE_RECORD", "没有可回退的活跃升级记录")
            if record_id and record.get("record_id") != record_id:
                raise UpgradeSubmissionConflictError(
                    "UPGRADE_RECORD_ID_MISMATCH",
                    "回退请求的任务 ID 与当前活跃升级记录不一致，已拦截",
                    record=record,
                )
            if record.get("status") not in ("upgrading", "partial_failed", "unconfirmed", "rolling_back"):
                raise UpgradeSubmissionConflictError(
                    "UPGRADE_RECORD_NOT_ROLLBACKABLE",
                    "当前升级记录状态不允许发起回退",
                    record=record,
                )
            raw_snap = record.get("pre_upgrade_snapshot")
            snap: Dict[str, Any] = raw_snap if isinstance(raw_snap, dict) else {}
            raw_snap_regions = snap.get("regions")
            snap_regions: Dict[str, Any] = raw_snap_regions if isinstance(raw_snap_regions, dict) else {}
            for rname in rollback_regions:
                if rname not in snap_regions:
                    raise UpgradeSubmissionConflictError(
                        "ROLLBACK_REGION_OUT_OF_SCOPE",
                        "回退集群不在本次升级快照范围内: {0}".format(rname),
                        record=record,
                    )

            now = _utc_now()
            raw_hist = record.get("rollback_history")
            history: List[Any] = raw_hist if isinstance(raw_hist, list) else []
            history.append({
                "executed_at": now,
                "status": "rolling_back" if success else "failed",
                "success": success,
                "message": message,
                "regions": copy.deepcopy(rollback_results),
            })
            record["rollback_history"] = history
            record["rollback_state"] = {
                "started_at": now,
                "regions": list(rollback_regions),
                "targets_by_region": copy.deepcopy(rollback_targets_by_region),
                "results": copy.deepcopy(rollback_results),
                "message": message,
            }
            # Accepted != rolled_back! Keep status rolling_back until old images & service are verified Ready.
            record["status"] = "rolling_back" if success else "partial_failed"
            return self.save(enterprise_id, record, write_immutable_snapshot=False, require_persistence=True)
        finally:
            self.release_lease(lease)

    def complete_rollback_execution(
        self,
        enterprise_id: str,
        record_id: str,
        client: Any = None,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """Verify rollback targets genuinely reached Completed on clusters before marking rolled_back."""
        lease = self.acquire_lease(enterprise_id)
        if lease is None:
            return False, "当前有另一项操作正在进行，请稍后重试", self.load_latest(enterprise_id)
        try:
            record = self.load_latest(enterprise_id)
            if record is None:
                return False, "未找到活跃升级记录", None
            if record_id and record.get("record_id") != record_id:
                return False, "任务 ID 不匹配，拒绝完成回退", record
            if record.get("status") != "rolling_back":
                if record.get("status") == "rolled_back":
                    return True, "回退已完成", record
                return False, "当前任务不处于回退中状态", record

            raw_rb_state = record.get("rollback_state")
            rb_state: Dict[str, Any] = raw_rb_state if isinstance(raw_rb_state, dict) else {}
            raw_targets_map = rb_state.get("targets_by_region")
            targets_map: Dict[str, Any] = raw_targets_map if isinstance(raw_targets_map, dict) else {}
            if not targets_map:
                return False, "缺少回退目标镜像记录，无法核实回退完成", record

            if client is not None:
                for rname, raw_t in targets_map.items():
                    if not isinstance(rname, str) or not isinstance(raw_t, dict) or not raw_t:
                        continue
                    try:
                        resp = client.list_upgrade_status(rname, targets=raw_t, planning=True)
                        raw_items = resp.get("list") if isinstance(resp, dict) else None
                        items: List[Any] = raw_items if isinstance(raw_items, list) else []
                    except Exception:
                        return False, "无法读取集群 {0} 状态，暂不能确认回退完成".format(rname), record
                    by_name = {
                        item.get("name"): item
                        for item in items
                        if isinstance(item, dict) and isinstance(item.get("name"), str)
                    }
                    for cname, prev_img in raw_t.items():
                        obs = by_name.get(cname)
                        if (not isinstance(obs, dict)
                                or obs.get("status") != "Completed"
                                or obs.get("target_image") != prev_img):
                            return (
                                False,
                                "集群 {0} 的 {1} 尚未恢复为原镜像并就绪，继续保持回退中状态".format(rname, cname),
                                record,
                            )

            now = _utc_now()
            record["status"] = "rolled_back"
            record["rolled_back_at"] = now
            history = record.get("rollback_history")
            if isinstance(history, list) and history and isinstance(history[-1], dict):
                history[-1]["status"] = "rolled_back"
                history[-1]["verified_at"] = now
            saved = self.save(enterprise_id, record, write_immutable_snapshot=False, require_persistence=False)
            return True, "已核实所有回退集群恢复原镜像并就绪", saved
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
        """Backwards-compatible wrapper that keeps rolling_back semantics."""
        rb_regions: List[str] = []
        rb_targets: Dict[str, Dict[str, str]] = {}
        for item in rollback_results:
            if not isinstance(item, dict):
                continue
            rname = item.get("region_name")
            tmap = item.get("targets")
            if isinstance(rname, str):
                rb_regions.append(rname)
                if isinstance(tmap, dict):
                    rb_targets[rname] = {k: v for k, v in tmap.items() if isinstance(k, str) and isinstance(v, str)}
        return self.start_rollback_execution(
            enterprise_id=enterprise_id,
            record_id=record_id,
            rollback_regions=rb_regions,
            rollback_targets_by_region=rb_targets,
            rollback_results=rollback_results,
            success=success,
            message=message,
        )

    def sync_supervisor_observation(
        self,
        enterprise_id: str,
        region_name: str,
        supervisor_state: Any,
        record_id: str = "",
    ) -> Optional[Dict[str, Any]]:
        """Record a matched cluster watchdog observation and advance upgrading -> terminal safely.

        Strictly binds to (record_id, region_name, expected upgrade_id) under the enterprise lease
        so an unrelated or stale watchdog ConfigMap can NEVER mutate a different task.
        """
        if not region_name or not isinstance(supervisor_state, dict):
            return None
        raw_uid = supervisor_state.get("upgrade_id")
        if not isinstance(raw_uid, str) or not raw_uid.strip():
            return None
        obs_uid = raw_uid.strip()

        lease = self.acquire_lease(enterprise_id)
        if lease is None:
            return None
        try:
            record = self.load_latest(enterprise_id)
            if record is None or record.get("status") != "upgrading":
                return record
            if record_id and record.get("record_id") != record_id:
                return record
            expected_uids = _extract_region_upgrade_ids(record)
            if expected_uids.get(region_name) != obs_uid:
                return record

            sanitized = _sanitize_supervisor_observation(supervisor_state)
            raw_obs = record.get("supervisor_observations")
            obs_map: Dict[str, Any] = dict(raw_obs) if isinstance(raw_obs, dict) else {}
            prev_obs = obs_map.get(region_name)
            obs_map[region_name] = sanitized
            record["supervisor_observations"] = obs_map
            changed_status = _apply_supervisor_consensus(record)
            if changed_status or prev_obs != sanitized:
                return self.save(enterprise_id, record, write_immutable_snapshot=False, require_persistence=False)
            return record
        finally:
            self.release_lease(lease)

    def reconcile_upgrading_record(self, enterprise_id: str, client: Any) -> Optional[Dict[str, Any]]:
        """Read-only reconciliation for an active upgrading record with supervised upgrade_ids.

        Queries clusters outside the write lease, verifies strict record_id + upgrade_id ownership
        inside the lease before saving, and returns the record only if it remains active.
        """
        current = self.get_active_record(enterprise_id)
        if current is None or current.get("status") != "upgrading":
            return current
        expected_uids = _extract_region_upgrade_ids(current)
        if not expected_uids or client is None:
            return current
        raw_rid = current.get("record_id")
        target_record_id = raw_rid if isinstance(raw_rid, str) else ""
        raw_plan = current.get("plan")
        plan_regions = raw_plan.get("regions") if isinstance(raw_plan, dict) else None
        if not isinstance(plan_regions, list) or not plan_regions:
            return current

        collected: Dict[str, Dict[str, Any]] = {}
        for rplan in plan_regions:
            if not isinstance(rplan, dict):
                continue
            rname = rplan.get("region_name")
            rtargets = rplan.get("targets")
            if not isinstance(rname, str) or not rname or rname not in expected_uids:
                continue
            expected_uid = expected_uids[rname]
            try:
                resp = (
                    client.list_upgrade_status(rname, targets=rtargets, planning=True)
                    if isinstance(rtargets, dict) and rtargets
                    else client.list_upgrade_status(rname)
                )
            except Exception:
                continue
            bean = resp.get("bean") if isinstance(resp, dict) else None
            sup_state = bean.get("supervisor_state") if isinstance(bean, dict) else None
            if not isinstance(sup_state, dict):
                continue
            obs_uid = sup_state.get("upgrade_id")
            if isinstance(obs_uid, str) and obs_uid.strip() == expected_uid:
                collected[rname] = _sanitize_supervisor_observation(sup_state)

        if not collected:
            return current

        lease = self.acquire_lease(enterprise_id)
        if lease is None:
            return self.get_active_record(enterprise_id)
        try:
            fresh = self.load_latest(enterprise_id)
            if fresh is None or fresh.get("status") != "upgrading":
                return fresh if isinstance(fresh, dict) and fresh.get("status") in ACTIVE_RECORD_STATUSES else None
            if target_record_id and fresh.get("record_id") != target_record_id:
                # A different task replaced this enterprise's record while we polled — NEVER touch it!
                return fresh if fresh.get("status") in ACTIVE_RECORD_STATUSES else None
            fresh_uids = _extract_region_upgrade_ids(fresh)
            raw_obs = fresh.get("supervisor_observations")
            obs_map: Dict[str, Any] = dict(raw_obs) if isinstance(raw_obs, dict) else {}
            changed = False
            for rname, sanitized in collected.items():
                if fresh_uids.get(rname) != sanitized.get("upgrade_id"):
                    continue
                if obs_map.get(rname) != sanitized:
                    obs_map[rname] = sanitized
                    changed = True
            fresh["supervisor_observations"] = obs_map
            changed_status = _apply_supervisor_consensus(fresh)
            if changed or changed_status:
                fresh = self.save(enterprise_id, fresh, write_immutable_snapshot=False, require_persistence=False)
            return fresh if fresh.get("status") in ACTIVE_RECORD_STATUSES else None
        finally:
            self.release_lease(lease)

    def finalize_terminal_status(
        self,
        enterprise_id: str,
        action: str,
        record_id: str = "",
        client: Any = None,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """Strictly scoped terminal record update validated by record_id and (for watchdog actions) cluster evidence."""
        if action not in ("complete", "dismiss", "abort", "auto_rolled_back"):
            return False, "不支持的状态更新操作", None

        # For watchdog-driven abort / auto_rolled_back, require explicit record_id and reconcile cluster evidence first.
        if action in ("abort", "auto_rolled_back"):
            if not record_id:
                return False, "缺少任务 ID，拒绝变更升级记录状态", self.load_latest(enterprise_id)
            if client is not None:
                self.reconcile_upgrading_record(enterprise_id, client)
            lease = self.acquire_lease(enterprise_id)
            if lease is None:
                return False, "当前有另一项操作正在进行，请稍后重试", self.load_latest(enterprise_id)
            try:
                record = self.load_latest(enterprise_id)
                if record is None:
                    return False, "未找到对应的升级记录", None
                if record.get("record_id") != record_id:
                    return False, "任务 ID 不匹配，拒绝覆盖其他升级任务", record
                want_status = "aborted" if action == "abort" else "rolled_back"
                if record.get("status") == want_status:
                    return True, "升级记录终态已同步", record
                if record.get("status") in TERMINAL_RECORD_STATUSES:
                    return False, "该升级记录已处于其他终态，拒绝覆盖", record
                _apply_supervisor_consensus(record)
                if record.get("status") == want_status:
                    saved = self.save(enterprise_id, record, write_immutable_snapshot=False, require_persistence=False)
                    return True, "升级记录终态已同步", saved
                return False, "尚未核实所有集群对应的看门狗终态，暂不变更服务端记录", record
            finally:
                self.release_lease(lease)

        # complete / dismiss: lease-protected, strict record_id match when supplied, never overwrite different terminal state.
        lease = self.acquire_lease(enterprise_id)
        if lease is None:
            return False, "当前有另一项操作正在进行，请稍后重试", self.load_latest(enterprise_id)
        try:
            record = self.load_latest(enterprise_id)
            if record is None:
                return True, "状态已更新", None
            if record_id and record.get("record_id") != record_id:
                return False, "任务 ID 不匹配，拒绝覆盖其他升级任务", record
            target_status = "completed" if action == "complete" else "dismissed"
            if record.get("status") == target_status:
                return True, "状态已更新", record
            if record.get("status") in TERMINAL_RECORD_STATUSES:
                return False, "该升级记录已处于其他终态，拒绝覆盖", record
            record["status"] = target_status
            if action == "complete":
                record["completed_at"] = _utc_now()
            else:
                record["dismissed_at"] = _utc_now()
            saved = self.save(enterprise_id, record, write_immutable_snapshot=False, require_persistence=False)
            return True, "状态已更新", saved
        finally:
            self.release_lease(lease)

    def mark_status(self, enterprise_id: str, action: str, record_id: str = "") -> Optional[Dict[str, Any]]:
        if action not in ("complete", "dismiss"):
            return None
        _, _, updated = self.finalize_terminal_status(enterprise_id, action, record_id=record_id)
        return updated


upgrade_record_store = UpgradeRecordStore()
