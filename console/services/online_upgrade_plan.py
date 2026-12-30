"""Build per-region upgrade targets from explicit read-only Core inventory."""
import json
import re
from typing import Any, Dict, List, Optional, Set, Tuple

REQUIRED_COMPONENTS = frozenset(("rbd-api", "rbd-worker", "rbd-chaos"))
OPTIONAL_UI = "rbd-app-ui"
PLANNING_COMPONENTS = REQUIRED_COMPONENTS | {OPTIONAL_UI, "rbd-mq"}
SUPERVISOR_ACTIVE_PHASES = frozenset(("CandidateVerifying", "RollingOut", "Observing", "AutoRollingBack"))
SUPERVISOR_RETRYABLE_FAILED_PHASES = frozenset(("AbortedBeforeCutover", "RolledBack"))


class UpgradePlanningError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class RetryScopeError(ValueError):
    def __init__(self, code: str, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.code = code
        self.status = status


def extract_submission_batch_id(record: Any) -> str:
    """Return the canonical execution batch identifier for the latest submission."""
    if not isinstance(record, dict):
        return ""
    sub = record.get("submission")
    if not isinstance(sub, dict):
        return ""
    raw_batch = sub.get("batch_id")
    if isinstance(raw_batch, str) and raw_batch.strip():
        return raw_batch.strip()
    raw_submitted_at = sub.get("submitted_at")
    if isinstance(raw_submitted_at, str) and raw_submitted_at.strip():
        return raw_submitted_at.strip()
    return ""


def parse_confirmed_retry_regions(raw_value: Any) -> Optional[List[str]]:
    """Parse optional user-confirmed retry region list from header or query param.

    Returns None when omitted/empty (legacy UI compatibility); raises RetryScopeError(400)
    when explicitly provided but malformed.
    """
    if raw_value is None:
        return None
    items: Any
    if isinstance(raw_value, str):
        stripped = raw_value.strip()
        if not stripped:
            return None
        if stripped.startswith("["):
            try:
                items = json.loads(stripped)
            except ValueError:
                raise RetryScopeError("INVALID_RETRY_REGIONS", "确认重试的集群名单格式无效", status=400)
        else:
            items = [part.strip() for part in stripped.split(",")]
    elif isinstance(raw_value, (list, tuple)):
        items = list(raw_value)
    else:
        raise RetryScopeError("INVALID_RETRY_REGIONS", "确认重试的集群名单格式无效", status=400)

    if not isinstance(items, list) or not items:
        raise RetryScopeError("INVALID_RETRY_REGIONS", "确认重试的集群名单不能为空", status=400)
    cleaned: List[str] = []
    seen: Set[str] = set()
    for entry in items:
        if not isinstance(entry, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", entry) or entry in seen:
            raise RetryScopeError("INVALID_RETRY_REGIONS", "确认重试的集群名单包含无效或重复集群", status=400)
        seen.add(entry)
        cleaned.append(entry)
    return cleaned


def classify_live_region_upgrade_status(
    response: Any,
    targets: Dict[str, str],
    expected_upgrade_id: str = "",
) -> str:
    """Classify one cluster's live upgrade response strictly into:
    'completed' | 'upgrading' | 'failed' | 'conflict' | 'rollback_failed' | 'unknown'.

    - Active watchdog phases always block retry ('conflict' if upgrade_id differs,
      otherwise 'upgrading' even when expected_upgrade_id is absent after a lost submit reply).
    - Incomplete rollback ('RollbackFailed') returns 'rollback_failed' (never auto-retried).
    - A mismatched supervisor upgrade_id returns 'conflict' instead of trusting list rows.
    - When using component status rows, 'Upgrading' takes precedence over 'Failed'.
    - Empty lists, missing components, mismatched target images, malformed payloads,
      or transport errors return 'unknown'.
    """
    if not isinstance(response, dict) or not isinstance(targets, dict) or not targets:
        return "unknown"

    expected_uid = expected_upgrade_id.strip() if isinstance(expected_upgrade_id, str) else ""
    bean = response.get("bean")
    if isinstance(bean, dict):
        sup_state = bean.get("supervisor_state")
        if isinstance(sup_state, dict):
            raw_obs_uid = sup_state.get("upgrade_id")
            obs_uid = raw_obs_uid.strip() if isinstance(raw_obs_uid, str) else ""
            raw_phase = sup_state.get("phase")
            phase = raw_phase.strip() if isinstance(raw_phase, str) else ""

            uid_conflict = bool(expected_uid and obs_uid and obs_uid != expected_uid)
            if phase == "RollbackFailed":
                return "conflict" if uid_conflict else "rollback_failed"
            if phase in SUPERVISOR_ACTIVE_PHASES:
                return "conflict" if uid_conflict else "upgrading"
            if uid_conflict:
                return "conflict"
            if expected_uid and obs_uid == expected_uid and phase:
                if phase in SUPERVISOR_RETRYABLE_FAILED_PHASES:
                    return "failed"
                if phase == "Completed":
                    return "completed"

    items = response.get("list")
    if not isinstance(items, list) or not items:
        return "unknown"

    by_name: Dict[str, Dict[str, Any]] = {}
    for item in items:
        if not isinstance(item, dict):
            return "unknown"
        name = item.get("name")
        if not isinstance(name, str) or not name or name in by_name:
            return "unknown"
        by_name[name] = item

    statuses: List[str] = []
    for cname, timg in targets.items():
        obs = by_name.get(cname)
        if not isinstance(obs, dict):
            return "unknown"
        obs_status = obs.get("status")
        if obs_status not in ("Completed", "Upgrading", "Failed"):
            return "unknown"
        if "target_image" in obs and obs.get("target_image") != timg:
            return "unknown"
        statuses.append(obs_status)

    if any(s == "Upgrading" for s in statuses):
        return "upgrading"
    if any(s == "Failed" for s in statuses):
        return "failed"
    if statuses and all(s == "Completed" for s in statuses):
        return "completed"
    return "unknown"


def resolve_retry_failed_regions(
    active_rec: Any,
    original_targets: Dict[str, str],
    current_region_names: List[str],
    client: Any,
    target_version: str = "",
    expected_record_id: str = "",
    confirmed_retry_regions: Optional[List[str]] = None,
    expected_batch_id: str = "",
    max_verify_attempts: int = 2,
) -> Dict[str, Any]:
    """Determine the strictly scoped set of failed regions to retry for an active task.

    Verifies live status for every cluster in the recorded task (including regions whose
    earlier submit response was lost), separates confirmed failures, active rollouts,
    completed clusters, incomplete rollbacks, task conflicts, and temporarily unverifiable
    clusters. When confirmed_retry_regions is supplied by the UI, requires exact match
    without silently adding newly failed clusters.
    """
    prev_sub = active_rec.get("submission") if isinstance(active_rec, dict) else None
    prev_regions = prev_sub.get("regions") if isinstance(prev_sub, dict) else None
    if (not isinstance(active_rec, dict)
            or active_rec.get("status") not in ("partial_failed", "upgrading")
            or not isinstance(prev_regions, list)):
        raise RetryScopeError(
            "RETRY_FAILED_NO_ACTIVE_RECORD",
            "未找到匹配的活跃升级记录，无法执行仅重试失败集群，已拦截以避免重复更新全部集群",
        )

    if active_rec.get("original_targets") != original_targets:
        raise RetryScopeError(
            "RETRY_FAILED_TASK_MISMATCH",
            "当前活跃升级任务的目标组件镜像已变化，无法执行仅重试失败集群，请刷新页面核实",
        )

    rec_id_raw = active_rec.get("record_id")
    record_id = rec_id_raw.strip() if isinstance(rec_id_raw, str) else ""
    if expected_record_id and (not record_id or record_id != expected_record_id.strip()):
        raise RetryScopeError(
            "RETRY_FAILED_TASK_MISMATCH",
            "重试请求对应的升级任务已变化，请刷新页面核实后再操作",
        )

    rec_ver_raw = active_rec.get("version")
    record_version = rec_ver_raw.strip() if isinstance(rec_ver_raw, str) else ""
    if target_version and record_version and record_version != target_version.strip():
        raise RetryScopeError(
            "RETRY_FAILED_TASK_MISMATCH",
            "当前活跃升级任务的目标版本已变化，请刷新页面核实后再操作",
        )

    current_batch_id = extract_submission_batch_id(active_rec)
    if expected_batch_id:
        if not current_batch_id or current_batch_id != expected_batch_id.strip():
            raise RetryScopeError(
                "RETRY_FAILED_BATCH_MISMATCH",
                "当前升级任务的执行批次已变化，请刷新页面核实最新结果后重新确认",
            )
    elif current_batch_id:
        raise RetryScopeError(
            "RETRY_FAILED_BATCH_REQUIRED",
            "缺少打开确认窗口时的执行批次标识，请刷新页面核实最新结果后重新确认",
        )

    raw_expected = active_rec.get("expected_regions")
    if (not isinstance(raw_expected, list) or not raw_expected
            or any(not isinstance(r, str) or not r.strip() for r in raw_expected)
            or len(set(raw_expected)) != len(raw_expected)):
        raise RetryScopeError(
            "RETRY_FAILED_NO_ACTIVE_RECORD",
            "活跃升级记录缺少有效的集群名单，已拦截以避免误扩大重试范围",
        )
    task_region_names: List[str] = list(raw_expected)
    task_region_set = set(task_region_names)
    current_region_set = set(current_region_names)

    if confirmed_retry_regions is not None:
        out_of_scope = [r for r in confirmed_retry_regions if r not in task_region_set]
        if out_of_scope:
            raise RetryScopeError(
                "RETRY_FAILED_SCOPE_CHANGED",
                "确认重试的集群（{0}）不在原升级任务范围内，请刷新页面重新确认".format("、".join(out_of_scope)),
            )

    prev_by_name: Dict[str, Dict[str, Any]] = {
        item["region_name"]: dict(item)
        for item in prev_regions
        if isinstance(item, dict) and isinstance(item.get("region_name"), str)
    }
    plan_by_name: Dict[str, Dict[str, Any]] = {}
    raw_plan = active_rec.get("plan")
    if isinstance(raw_plan, dict) and isinstance(raw_plan.get("regions"), list):
        for pitem in raw_plan["regions"]:
            if isinstance(pitem, dict) and isinstance(pitem.get("region_name"), str):
                plan_by_name[pitem["region_name"]] = pitem

    retry_subset: List[str] = []
    preserved_succeeded: Dict[str, Dict[str, Any]] = {}
    retry_evidence: Dict[str, str] = {}
    unconfirmed_regions: List[str] = []
    conflict_regions: List[str] = []
    rollback_incomplete_regions: List[str] = []
    missing_regions: List[str] = []

    for rname in task_region_names:
        prev_item = prev_by_name.get(rname)
        plan_item = plan_by_name.get(rname, {})
        raw_rtargets = (
            prev_item.get("targets")
            if isinstance(prev_item, dict) and isinstance(prev_item.get("targets"), dict) and prev_item.get("targets")
            else plan_item.get("targets")
        )
        rtargets: Dict[str, str] = (
            dict(raw_rtargets)
            if isinstance(raw_rtargets, dict) and raw_rtargets
            else dict(original_targets)
        )
        raw_uid = prev_item.get("upgrade_id") if isinstance(prev_item, dict) else ""
        expected_uid = raw_uid if isinstance(raw_uid, str) else ""

        if rname not in current_region_set:
            if isinstance(prev_item, dict) and prev_item.get("success") is False:
                missing_regions.append(rname)
            else:
                unconfirmed_regions.append(rname)
            continue

        state = "unknown"
        attempts = max(1, int(max_verify_attempts))
        for _ in range(attempts):
            try:
                live_resp = client.list_upgrade_status(rname, targets=rtargets, planning=True)
            except Exception:
                state = "unknown"
            else:
                state = classify_live_region_upgrade_status(
                    live_resp,
                    rtargets,
                    expected_upgrade_id=expected_uid,
                )
            if state != "unknown":
                break

        if state == "conflict":
            conflict_regions.append(rname)
        elif state == "rollback_failed":
            rollback_incomplete_regions.append(rname)
        elif state == "failed":
            retry_subset.append(rname)
            retry_evidence[rname] = "live_failed"
        elif state in ("completed", "upgrading"):
            if isinstance(prev_item, dict) and prev_item.get("success") is True:
                preserved_succeeded[rname] = prev_item
            else:
                preserved_succeeded[rname] = {
                    "region_name": rname,
                    "targets": rtargets,
                    "previous_targets": (
                        dict(prev_item.get("previous_targets", {}))
                        if isinstance(prev_item, dict) and isinstance(prev_item.get("previous_targets"), dict)
                        else {}
                    ),
                    "namespace": plan_item.get("namespace", "rbd-system"),
                    "omitted_components": list(plan_item.get("omitted_components", [])),
                    "phase": "submit",
                    "success": True,
                    "components": [{
                        "name": cname,
                        "target_image": timg,
                        "status": "Accepted",
                    } for cname, timg in rtargets.items()],
                    "error": "",
                    "http_status": 200,
                    "preflight_code": "",
                }
        else:
            unconfirmed_regions.append(rname)

    if conflict_regions:
        raise RetryScopeError(
            "RETRY_FAILED_TASK_CONFLICT",
            "集群 {0} 当前任务编号已变化或正在执行其他升级任务，已安全中止本次重试，请刷新页面核实".format(
                "、".join(conflict_regions)
            ),
        )

    if rollback_incomplete_regions:
        raise RetryScopeError(
            "RETRY_FAILED_ROLLBACK_INCOMPLETE",
            "集群 {0} 的回退尚未完成，不能直接重升，请先核实回退恢复状态".format(
                "、".join(rollback_incomplete_regions)
            ),
        )

    if unconfirmed_regions:
        raise RetryScopeError(
            "RETRY_FAILED_REGION_STATUS_UNKNOWN",
            "集群 {0} 状态暂时无法确认，为避免重复升级已成功或仍在升级的集群，已安全中止本次重试，请刷新页面核实后再试".format(
                "、".join(unconfirmed_regions)
            ),
        )

    if missing_regions:
        raise RetryScopeError(
            "RETRY_FAILED_REGION_MISSING",
            "待重试的失败集群已不在当前企业集群列表中（{0}），请刷新页面核实后再操作".format(
                "、".join(missing_regions)
            ),
        )

    if not retry_subset:
        raise RetryScopeError(
            "NO_FAILED_REGIONS_TO_RETRY",
            "当前所有集群均已完成或正在正常滚动，没有需要重试的失败集群",
        )

    if confirmed_retry_regions is not None and set(retry_subset) != set(confirmed_retry_regions):
        raise RetryScopeError(
            "RETRY_FAILED_SCOPE_CHANGED",
            "失败集群名单已变化（当前失败: {0}，确认名单: {1}），已中止重试，请刷新页面重新确认".format(
                "、".join(retry_subset),
                "、".join(confirmed_retry_regions),
            ),
        )

    submission_batch_id = current_batch_id
    raw_rb_hist = active_rec.get("rollback_history")
    rollback_history_count = len(raw_rb_hist) if isinstance(raw_rb_hist, list) else 0

    return {
        "task_region_names": task_region_names,
        "retry_subset": retry_subset,
        "preserved_succeeded": preserved_succeeded,
        "retry_evidence": retry_evidence,
        "prev_by_name": prev_by_name,
        "record_id": record_id,
        "record_version": record_version,
        "submission_batch_id": submission_batch_id,
        "rollback_history_count": rollback_history_count,
    }


def validate_planning_metadata(response: Any,
                               requested_targets: Optional[Dict[str, str]] = None) -> Tuple[str, Dict[str, Dict[str, Any]]]:
    bean = response.get("bean") if isinstance(response, dict) else None
    if not isinstance(bean, dict) or "target_planning" not in bean:
        raise UpgradePlanningError("UPGRADE_PLANNING_UNSUPPORTED", "集群不支持可信升级目标规划，请先完成集群端兼容升级")
    metadata = bean["target_planning"]
    if not isinstance(metadata, dict):
        raise UpgradePlanningError("UPGRADE_PLANNING_INVALID", "集群升级规划信息格式无效")
    if type(metadata.get("protocol_version")) is not int or metadata["protocol_version"] != 1:
        raise UpgradePlanningError("UPGRADE_PLANNING_UNSUPPORTED", "集群升级规划协议不受支持")
    namespace = metadata.get("namespace")
    rows = metadata.get("components")
    if (not isinstance(namespace, str) or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", namespace)
            or not isinstance(rows, list)):
        raise UpgradePlanningError("UPGRADE_PLANNING_INVALID", "集群命名空间或组件规划信息无效")
    components: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"name", "cr_present", "workload_present", "ready"}
                or not isinstance(row.get("name"), str) or row["name"] not in PLANNING_COMPONENTS or row["name"] in components
                or any(type(row.get(flag)) is not bool for flag in ("cr_present", "workload_present", "ready"))):
            raise UpgradePlanningError("UPGRADE_PLANNING_INVALID", "组件升级规划信息不完整或存在重复")
        components[row["name"]] = row
    if not (REQUIRED_COMPONENTS | {OPTIONAL_UI}).issubset(components):
        raise UpgradePlanningError("UPGRADE_PLANNING_INVALID", "缺少平台必需组件的升级规划信息")
    if requested_targets is not None:
        if not set(requested_targets).issubset(components):
            raise UpgradePlanningError("UPGRADE_COMPONENT_NOT_MANAGED", "集群未提供全部请求组件的管理信息")
        expected_components = REQUIRED_COMPONENTS | {OPTIONAL_UI}
        if "rbd-mq" in requested_targets:
            expected_components = expected_components | {"rbd-mq"}
        if set(components) != expected_components:
            raise UpgradePlanningError("UPGRADE_PLANNING_INVALID", "组件升级规划信息与请求范围不一致")
    return namespace, components


def plan_region_targets(
    response: Any,
    original_targets: Dict[str, str],
    allow_unready_recovery: bool = False,
) -> Dict[str, Any]:
    namespace, components = validate_planning_metadata(response, original_targets)
    targets = dict(original_targets)
    omitted = []
    for name in original_targets:
        target_component = components.get(name)
        if target_component is None:
            raise UpgradePlanningError("UPGRADE_COMPONENT_NOT_MANAGED", "集群未提供目标组件的管理信息：" + name)
        if name == OPTIONAL_UI and not target_component["cr_present"] and not target_component[
                "workload_present"] and not target_component["ready"]:
            targets.pop(name)
            omitted.append({"name": OPTIONAL_UI, "reason": "not_managed_in_region"})
        elif target_component["cr_present"] != target_component["workload_present"] or (not target_component["cr_present"]
                                                                                        and target_component["ready"]):
            raise UpgradePlanningError("UPGRADE_COMPONENT_INCONSISTENT", "目标组件管理状态不一致：" + name)
        elif not target_component["cr_present"] or not target_component["workload_present"]:
            raise UpgradePlanningError("UPGRADE_COMPONENT_UNAVAILABLE", "目标组件未完整管理或尚未就绪：" + name)
        elif not target_component["ready"] and not allow_unready_recovery:
            raise UpgradePlanningError("UPGRADE_COMPONENT_UNAVAILABLE", "目标组件未完整管理或尚未就绪：" + name)
    if not targets:
        raise UpgradePlanningError("NO_APPLICABLE_TARGETS", "本集群没有适用的升级目标，未提交升级")
    plan: Dict[str, Any] = {"targets": targets, "omitted_components": omitted, "namespace": namespace}
    bean = response.get("bean") if isinstance(response, dict) else None
    preflight = bean.get("preflight") if isinstance(bean, dict) else None
    if isinstance(preflight, dict):
        plan["preflight"] = preflight
        raw_status = preflight.get("status")
        plan["preflight_status"] = raw_status if isinstance(raw_status, str) and raw_status else "unknown"
        raw_code = preflight.get("code")
        code: str = raw_code if isinstance(raw_code, str) and raw_code else "CLUSTER_PREFLIGHT_FAILED"
        raw_msg = preflight.get("message")
        msg: str = raw_msg if isinstance(raw_msg, str) and raw_msg else "集群升级前只读预检未通过"
        if raw_status == "fail" or preflight.get("ready") is False:
            raise UpgradePlanningError(code, msg)
        checks = preflight.get("checks")
        if isinstance(checks, list):
            for chk in checks:
                if not isinstance(chk, dict):
                    continue
                chk_name = chk.get("name")
                chk_status = chk.get("status")
                if chk_name in ("registry_coordination", "database_writable", "mq_guard") and chk_status != "pass":
                    chk_code_raw = chk.get("code")
                    chk_msg_raw = chk.get("message")
                    chk_code: str = chk_code_raw if isinstance(chk_code_raw, str) and chk_code_raw else "REQUIRED_PREFLIGHT_UNVERIFIED"
                    chk_msg: str = chk_msg_raw if isinstance(chk_msg_raw, str) and chk_msg_raw else "必需升级前置检查未通过或无法确认：" + str(chk_name)
                    raise UpgradePlanningError(chk_code, chk_msg)
    else:
        # Legacy Core (e.g. 6.13.1) does not return bean.preflight: expose transparently
        # instead of silently pretending full node/DB preflight passed.
        plan["preflight_status"] = "legacy_core_no_preflight"
        plan["preflight"] = {
            "ready": True,
            "status": "unknown",
            "legacy_core": True,
            "code": "LEGACY_CORE_PREFLIGHT_UNAVAILABLE",
            "message": "该集群 Core 为旧版本，未上报节点/磁盘/数据库只读预检，将基于组件托管状态与 Console 侧校验继续",
            "checks": [{
                "name": "core_preflight",
                "status": "unknown",
                "code": "LEGACY_CORE_PREFLIGHT_UNAVAILABLE",
                "message": "旧版 Core 未提供节点与数据库只读预检",
            }],
        }
    return plan


def collect_region_upgrade_plans(
    region_names: List[str],
    targets: Dict[str, str],
    client: Any,
    raw_observations: Optional[Dict[str, Any]] = None,
    allow_unready_regions: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    """Observe every snapshotted region before validating or allowing any write."""
    observations: List[Tuple[str, Any, bool]] = []
    for name in region_names:
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            observations.append((name, None, False))
            continue
        try:
            observed = client.list_upgrade_status(name, targets=targets, planning=True)
            observations.append((name, observed, False))
            if raw_observations is not None:
                raw_observations[name] = observed
        except Exception as error:
            # Only retain a numeric status; exception text may embed credentials.
            status = getattr(error, "status", None)
            observations.append((name, {"http_status": status if type(status) is int else None}, True))
    plans: List[Dict[str, Any]] = []
    for name, response, read_failed in observations:
        plan: Dict[str, Any] = {
            "region_name": name,
            "success": False,
            "phase": "preflight",
            "preflight_code": "",
            "targets": {},
            "omitted_components": [],
            "components": [],
            "http_status": None,
            "error": ""
        }
        try:
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", name) or region_names.count(name) != 1:
                raise UpgradePlanningError("UPGRADE_PLANNING_INVALID", "集群列表包含无效或重复区域")
            if read_failed:
                plan["http_status"] = response["http_status"]
                if plan["http_status"] == 400:
                    raise UpgradePlanningError("UPGRADE_PLANNING_INVALID_TARGETS", "集群拒绝了升级目标，请检查组件镜像")
                raise UpgradePlanningError("UPGRADE_PLANNING_READ_FAILED", "无法读取集群升级管理信息，请检查集群连接及权限")
            plan.update(
                plan_region_targets(
                    response,
                    targets,
                    allow_unready_recovery=bool(allow_unready_regions and name in allow_unready_regions),
                )
            )
            plan["success"] = True
            plan["phase"] = "planned"
        except UpgradePlanningError as error:
            plan["preflight_code"] = error.code
            plan["error"] = str(error)
        plans.append(plan)
    if any(not plan["success"] for plan in plans):
        for plan in plans:
            if plan["success"]:
                plan.update(success=False,
                            phase="preflight",
                            preflight_code="UPGRADE_PLANNING_ABORTED",
                            error="其他集群升级预检失败，本次未提交任何集群升级")
    return plans
