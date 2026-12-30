"""Build per-region upgrade targets from explicit read-only Core inventory."""
import re
from typing import Any, Dict, List, Optional, Set, Tuple

REQUIRED_COMPONENTS = frozenset(("rbd-api", "rbd-worker", "rbd-chaos"))
OPTIONAL_UI = "rbd-app-ui"
PLANNING_COMPONENTS = REQUIRED_COMPONENTS | {OPTIONAL_UI, "rbd-mq"}


class UpgradePlanningError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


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
