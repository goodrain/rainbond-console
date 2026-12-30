import inspect
import json
import logging
import math
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import requests
from django.http import JsonResponse
from console.utils.cache_decorators import never_cache

from console.services.auth.authentication import AgentRuntimeAuthentication
from console.services.online_upgrade_plan import (PLANNING_COMPONENTS, RetryScopeError, UpgradePlanningError,
                                                  classify_live_region_upgrade_status, collect_region_upgrade_plans,
                                                  parse_confirmed_retry_regions, resolve_retry_failed_regions,
                                                  validate_planning_metadata)
from console.services.online_upgrade_record import (UpgradeRecordPersistenceError, UpgradeSubmissionConflictError,
                                                    extract_observed_current_images, response_has_active_rollout,
                                                    upgrade_record_for_display, upgrade_record_store)
from console.utils.jwt_issuer import issue_upgrade_probe_jwt
from scripts.backup_sqlite_before_migrate import check_backup_disk_space
from console.utils.offline import is_cloud_market_disabled
from console.views.base import JWTAuthApiView
from www.apiclient.regionapi import RegionInvokeApi
from console.repositories.region_repo import region_repo
from www.models.main import TenantEnterprise
from www.utils.return_message import general_message
from rest_framework.exceptions import PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response

logger = logging.getLogger("default")
region_api = RegionInvokeApi()
VERSION_INFO_TIMEOUT = 10
VERSION_INFO_CACHE_TTL = 300
VERSION_INFO_STALE_TTL = 3600
VERSION_NUMBER_PATTERN = re.compile(r"\d+")
_VERSION_INFO_CACHE_LOCK = threading.Lock()
_VERSION_INFO_CACHE: Dict[str, Tuple[float, Any]] = {}


def clear_version_info_cache() -> None:
    with _VERSION_INFO_CACHE_LOCK:
        _VERSION_INFO_CACHE.clear()


def _version_info_timeout() -> float:
    raw = os.getenv("VERSION_INFO_TIMEOUT", "").strip()
    if not raw:
        return VERSION_INFO_TIMEOUT
    try:
        parsed = float(raw)
    except ValueError:
        return VERSION_INFO_TIMEOUT
    return parsed if math.isfinite(parsed) and parsed > 0 else VERSION_INFO_TIMEOUT


def upgrade_version_sort_key(version: str) -> Tuple[Tuple[int, ...], str]:
    return tuple(int(part) for part in VERSION_NUMBER_PATTERN.findall(version)), version


def valid_upgrade_targets(value: Any) -> bool:
    return (isinstance(value, dict) and 0 < len(value) <= 32 and all(
        isinstance(name, str) and re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", name) and isinstance(image, str)
        and 0 < len(image) <= 2048 and not re.search(r"\s|://|[?#]", image) for name, image in value.items()))


def valid_online_upgrade_targets(value: Any) -> bool:
    return valid_upgrade_targets(value) and set(value).issubset(PLANNING_COMPONENTS)


def upgrade_region_result(response: Any, targets: dict) -> Tuple[bool, list, str]:
    """Read both structured receipts and the legacy list of component errors."""
    if not isinstance(response, dict):
        return False, [], "集群未返回有效升级结果"
    bean = response.get("bean")
    components = bean.get("components", []) if isinstance(bean, dict) else []
    if not isinstance(components, list) or any(not isinstance(item, dict) for item in components):
        return False, [], "集群未返回有效组件结果"
    errors = response.get("list")
    if isinstance(errors, list) and errors:
        return False, components, "; ".join(item for item in errors if isinstance(item, str)) or "组件升级请求失败"
    if response.get("http_status") == 400:
        return False, components, "目标组件镜像无效"
    if response.get("http_status", 200) != 200:
        return False, components, "集群升级请求失败"
    if "bean" in response:
        accepted = (isinstance(bean, dict) and bean.get("success") is True and len(components) == len(targets)
                    and {item.get("name")
                         for item in components if isinstance(item.get("name"), str)} == set(targets) and all(
                             item.get("status") == "Accepted" and item.get("target_image") == targets.get(item.get("name"))
                             for item in components))
        return accepted, components, "" if accepted else "组件升级请求失败或结果不完整"
    if errors == []:
        return True, [], ""
    return False, [], "集群未返回有效升级结果"


def extract_previous_targets(components: Any, targets: Dict[str, str]) -> Dict[str, str]:
    """Extract verified pre-upgrade component images, including partial failures."""
    if not isinstance(components, list) or not isinstance(targets, dict) or not targets:
        return {}
    previous: Dict[str, str] = {}
    for item in components:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        prev_image = item.get("previous_image")
        if (isinstance(name, str) and name in targets and isinstance(prev_image, str) and prev_image
                and valid_online_upgrade_targets({name: prev_image})):
            previous[name] = prev_image
    return previous


def _console_sqlite_backup_preflight(targets: Dict[str, str]) -> Optional[Dict[str, Any]]:
    """Verify standalone Console SQLite has disk headroom for mandatory backup BEFORE any cluster mutates."""
    if os.getenv("DB_TYPE", "").strip().lower() == "mysql":
        return None
    if "rbd-app-ui" not in targets:
        return None
    db_path = os.getenv("SQLITE_DB_PATH", "/app/data/db.sqlite3").strip() or "/app/data/db.sqlite3"
    backup_dir = os.getenv("SQLITE_BACKUP_DIR", "").strip() or None
    report = check_backup_disk_space(db_path=db_path, backup_dir=backup_dir)
    if report.get("ok"):
        return None
    return report


def upgrade_plan_response(region_names: List[str], plans: List[dict]) -> Response:
    success = bool(plans) and all(plan["success"] for plan in plans)
    status = 200 if success else 400 if plans and all(plan["http_status"] == 400 for plan in plans) else 409
    body = {
        plan["region_name"]: {
            "bean": {
                "success": False,
                "components": [],
                "preflight_code": plan["preflight_code"]
            },
            "msg": plan["error"]
        }
        for plan in plans
    } if not success else {}
    result = general_message(status,
                             "success" if success else "upgrade planning failed",
                             "升级目标规划完成，尚未提交升级" if success else "升级预检失败，未提交任何集群升级",
                             bean=body,
                             success=success,
                             plan_version=1,
                             expected_regions=region_names,
                             regions=plans)
    return Response(result, status=status)


class UpgradeAdminView(JWTAuthApiView):
    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super().initial(request, *args, **kwargs)
        if not self.is_enterprise_admin:
            raise PermissionDenied("enterprise administrator access required")


class UpgradeView(UpgradeAdminView):
    @never_cache
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        enterprise_id = self.user.enterprise_id
        if not enterprise_id:
            raise PermissionDenied("enterprise context required")
        if not valid_online_upgrade_targets(request.data):
            return Response(general_message(400, "invalid upgrade targets", "请提供支持的非空平台组件镜像集合", success=False), status=400)
        original_targets = dict(request.data)
        meta = getattr(request, "META", None)
        query_params = getattr(request, "query_params", None)
        target_version = ""
        idempotency_key = ""
        if isinstance(meta, dict):
            raw_ver = meta.get("HTTP_X_UPGRADE_VERSION", "")
            if isinstance(raw_ver, str):
                target_version = raw_ver.strip()[:64]
            raw_key = meta.get("HTTP_X_UPGRADE_IDEMPOTENCY_KEY", "")
            if isinstance(raw_key, str):
                idempotency_key = raw_key.strip()[:128]
        if not target_version and isinstance(query_params, dict):
            raw_qver = query_params.get("version", "")
            if isinstance(raw_qver, str):
                target_version = raw_qver.strip()[:64]

        region_names = [region.region_name for region in region_repo.get_regions_by_enterprise_id(enterprise_id)]
        retry_failed_only = False
        if isinstance(query_params, dict) and str(query_params.get("retry_failed_only", "")).lower() in ("1", "true", "yes"):
            retry_failed_only = True
        elif isinstance(meta, dict) and str(meta.get("HTTP_X_UPGRADE_RETRY_FAILED", "")).lower() in ("1", "true", "yes"):
            retry_failed_only = True

        requested_record_id = ""
        requested_batch_id = ""
        raw_retry_regions: Any = None
        if isinstance(meta, dict):
            raw_rid = meta.get("HTTP_X_UPGRADE_RECORD_ID", "")
            if isinstance(raw_rid, str):
                requested_record_id = raw_rid.strip()[:128]
            raw_bid = meta.get("HTTP_X_UPGRADE_BATCH_ID", "")
            if isinstance(raw_bid, str):
                requested_batch_id = raw_bid.strip()[:128]
            if "HTTP_X_UPGRADE_RETRY_REGIONS" in meta:
                raw_retry_regions = meta.get("HTTP_X_UPGRADE_RETRY_REGIONS")
        if not requested_record_id and isinstance(query_params, dict):
            raw_qrid = query_params.get("record_id", "")
            if isinstance(raw_qrid, str):
                requested_record_id = raw_qrid.strip()[:128]
        if not requested_batch_id and isinstance(query_params, dict):
            raw_qbid = query_params.get("batch_id", "")
            if isinstance(raw_qbid, str):
                requested_batch_id = raw_qbid.strip()[:128]
        if raw_retry_regions is None and isinstance(query_params, dict) and "retry_regions" in query_params:
            raw_retry_regions = query_params.get("retry_regions")

        preserved_succeeded: Dict[str, Dict[str, Any]] = {}
        retry_prev_by_name: Dict[str, Dict[str, Any]] = {}
        retry_record_id = ""
        retry_batch_id = ""
        retry_rollback_history_count: Optional[int] = None
        confirmed_retry_regions: Optional[List[str]] = None
        task_region_names = list(region_names)
        target_region_names = list(region_names)
        if retry_failed_only:
            try:
                confirmed_retry_regions = parse_confirmed_retry_regions(raw_retry_regions)
                active_rec = upgrade_record_store.get_active_record(enterprise_id)
                retry_scope = resolve_retry_failed_regions(
                    active_rec=active_rec,
                    original_targets=original_targets,
                    current_region_names=region_names,
                    client=region_api,
                    target_version=target_version,
                    expected_record_id=requested_record_id,
                    confirmed_retry_regions=confirmed_retry_regions,
                    expected_batch_id=requested_batch_id,
                )
            except RetryScopeError as scope_err:
                return Response(
                    general_message(
                        scope_err.status,
                        "retry failed regions unavailable",
                        str(scope_err),
                        bean={"preflight_code": scope_err.code},
                        success=False,
                        preflight_code=scope_err.code,
                    ),
                    status=scope_err.status,
                )
            task_region_names = retry_scope["task_region_names"]
            target_region_names = retry_scope["retry_subset"]
            preserved_succeeded = retry_scope["preserved_succeeded"]
            retry_prev_by_name = retry_scope["prev_by_name"]
            retry_record_id = retry_scope["record_id"]
            retry_batch_id = requested_batch_id or retry_scope["submission_batch_id"]
            retry_rollback_history_count = retry_scope["rollback_history_count"]

        sqlite_space_err = _console_sqlite_backup_preflight(original_targets)
        if sqlite_space_err is not None:
            msg = "控制台单机数据库所在磁盘空间不足，无法在升级前创建必选恢复点（可用 {0}B，需 {1}B），已拦截本次升级".format(
                sqlite_space_err.get("free_bytes", 0),
                sqlite_space_err.get("required_bytes", 0),
            )
            failed_plans = [{
                "region_name": name,
                "success": False,
                "phase": "preflight",
                "preflight_code": "CONSOLE_BACKUP_DISK_LOW",
                "targets": {},
                "omitted_components": [],
                "components": [],
                "http_status": 409,
                "error": msg,
            } for name in task_region_names]
            return upgrade_plan_response(task_region_names, failed_plans)

        raw_observations: Dict[str, Any] = {}
        plans = collect_region_upgrade_plans(
            target_region_names,
            original_targets,
            region_api,
            raw_observations=raw_observations,
            allow_unready_regions=set(target_region_names) if retry_failed_only else None,
        )
        if not plans or any(not plan["success"] for plan in plans):
            return upgrade_plan_response(target_region_names, plans)

        if retry_failed_only:
            filtered_plans: List[Dict[str, Any]] = []
            recheck_unknown: List[str] = []
            recheck_conflict: List[str] = []
            recheck_rollback_incomplete: List[str] = []
            for plan in plans:
                rname = plan["region_name"]
                prev_item = retry_prev_by_name.get(rname)
                expected_uid = (
                    prev_item.get("upgrade_id", "")
                    if isinstance(prev_item, dict) and isinstance(prev_item.get("upgrade_id"), str)
                    else ""
                )
                obs_state = classify_live_region_upgrade_status(
                    raw_observations.get(rname),
                    plan["targets"],
                    expected_upgrade_id=expected_uid,
                )
                if obs_state == "conflict":
                    recheck_conflict.append(rname)
                elif obs_state == "rollback_failed":
                    recheck_rollback_incomplete.append(rname)
                elif obs_state in ("completed", "upgrading"):
                    if isinstance(prev_item, dict) and prev_item.get("success") is True:
                        preserved_succeeded[rname] = prev_item
                    else:
                        preserved_succeeded[rname] = {
                            "region_name": rname,
                            "targets": dict(plan["targets"]),
                            "previous_targets": (
                                dict(prev_item.get("previous_targets", {}))
                                if isinstance(prev_item, dict) and isinstance(prev_item.get("previous_targets"), dict)
                                else {}
                            ),
                            "namespace": plan["namespace"],
                            "omitted_components": list(plan["omitted_components"]),
                            "phase": "submit",
                            "success": True,
                            "components": [{
                                "name": cname,
                                "target_image": timg,
                                "status": "Accepted",
                            } for cname, timg in plan["targets"].items()],
                            "error": "",
                            "http_status": 200,
                            "preflight_code": "",
                        }
                elif obs_state == "unknown":
                    recheck_unknown.append(rname)
                else:
                    filtered_plans.append(plan)
            if recheck_conflict:
                return Response(
                    general_message(
                        409,
                        "retry failed task conflict",
                        "提交前核实发现集群 {0} 任务编号已变化或正在执行其他升级，已安全中止本次重试，请刷新页面核实".format(
                            "、".join(recheck_conflict)
                        ),
                        bean={"preflight_code": "RETRY_FAILED_TASK_CONFLICT"},
                        success=False,
                        preflight_code="RETRY_FAILED_TASK_CONFLICT",
                    ),
                    status=409,
                )
            if recheck_rollback_incomplete:
                return Response(
                    general_message(
                        409,
                        "retry failed rollback incomplete",
                        "提交前核实发现集群 {0} 的回退尚未完成，不能直接重升，请先核实回退状态".format(
                            "、".join(recheck_rollback_incomplete)
                        ),
                        bean={"preflight_code": "RETRY_FAILED_ROLLBACK_INCOMPLETE"},
                        success=False,
                        preflight_code="RETRY_FAILED_ROLLBACK_INCOMPLETE",
                    ),
                    status=409,
                )
            if recheck_unknown:
                return Response(
                    general_message(
                        409,
                        "retry failed region status unknown",
                        "提交前核实发现集群 {0} 状态暂时无法确认，已安全中止本次重试，请刷新页面核实后再试".format(
                            "、".join(recheck_unknown)
                        ),
                        bean={"preflight_code": "RETRY_FAILED_REGION_STATUS_UNKNOWN"},
                        success=False,
                        preflight_code="RETRY_FAILED_REGION_STATUS_UNKNOWN",
                    ),
                    status=409,
                )
            if not filtered_plans:
                return Response(
                    general_message(
                        409,
                        "no failed regions to retry",
                        "当前所有集群均已完成或正在正常滚动，没有需要重试的失败集群",
                        bean={"preflight_code": "NO_FAILED_REGIONS_TO_RETRY"},
                        success=False,
                        preflight_code="NO_FAILED_REGIONS_TO_RETRY",
                    ),
                    status=409,
                )
            filtered_names = [p["region_name"] for p in filtered_plans]
            if confirmed_retry_regions is not None and set(filtered_names) != set(confirmed_retry_regions):
                return Response(
                    general_message(
                        409,
                        "retry failed scope changed",
                        "提交前核实发现失败集群名单已变化（当前: {0}，确认: {1}），请刷新页面重新确认".format(
                            "、".join(filtered_names),
                            "、".join(confirmed_retry_regions),
                        ),
                        bean={"preflight_code": "RETRY_FAILED_SCOPE_CHANGED"},
                        success=False,
                        preflight_code="RETRY_FAILED_SCOPE_CHANGED",
                    ),
                    status=409,
                )
            plans = filtered_plans

        live_rollout_active = any(
            response_has_active_rollout(raw_observations.get(plan["region_name"]), plan["targets"])
            for plan in plans
        )
        observed_by_region: Dict[str, Dict[str, str]] = {
            plan["region_name"]: extract_observed_current_images(
                raw_observations.get(plan["region_name"]), plan["targets"]
            )
            for plan in plans
        }
        operator = str(getattr(self.user, "nick_name", "") or getattr(self.user, "username", "") or "")
        full_plans_for_record: List[Dict[str, Any]] = []
        plan_by_name = {plan["region_name"]: plan for plan in plans}
        for rname in task_region_names:
            if rname in plan_by_name:
                full_plans_for_record.append(plan_by_name[rname])
            elif rname in preserved_succeeded:
                prev_item = preserved_succeeded[rname]
                full_plans_for_record.append({
                    "region_name": rname,
                    "namespace": prev_item.get("namespace", "rbd-system"),
                    "targets": dict(prev_item.get("targets", {})),
                    "omitted_components": list(prev_item.get("omitted_components", [])),
                })

        has_modern_core = any(plan.get("preflight_status") != "legacy_core_no_preflight" for plan in plans)
        try:
            lease, record = upgrade_record_store.claim_submission(
                enterprise_id=enterprise_id,
                version=target_version,
                original_targets=original_targets,
                expected_regions=task_region_names,
                plans=full_plans_for_record,
                observed_by_region=observed_by_region,
                live_rollout_active=live_rollout_active,
                operator=operator,
                idempotency_key=idempotency_key,
                allow_retry_failed=retry_failed_only,
                require_recovery_point=has_modern_core,
                expected_record_id=retry_record_id,
                expected_submission_batch_id=retry_batch_id,
                expected_retry_regions=list(plan_by_name.keys()) if retry_failed_only else None,
                expected_rollback_history_count=retry_rollback_history_count,
            )
        except UpgradeSubmissionConflictError as conflict:
            return Response(
                general_message(
                    409,
                    "upgrade submission conflict",
                    str(conflict),
                    bean={"preflight_code": conflict.code, "upgrade_record": conflict.record},
                    success=False,
                    plan_version=1,
                    expected_regions=task_region_names,
                    preflight_code=conflict.code,
                    upgrade_record=conflict.record,
                ),
                status=409,
            )
        except UpgradeRecordPersistenceError as persist_err:
            return Response(
                general_message(
                    503,
                    "upgrade record persistence failed",
                    str(persist_err) or "无法持久化升级前记录与原镜像快照，已拦截本次升级，未修改任何集群",
                    bean={"preflight_code": "UPGRADE_RECORD_PERSIST_FAILED"},
                    success=False,
                    plan_version=1,
                    expected_regions=task_region_names,
                    preflight_code="UPGRADE_RECORD_PERSIST_FAILED",
                ),
                status=503,
            )

        probe_jwt: Optional[str] = None
        try:
            if getattr(self.user, "user_id", None) is not None:
                probe_jwt = issue_upgrade_probe_jwt(self.user, lifetime_minutes=30)
        except Exception:
            probe_jwt = None
        supports_probe_kwarg = False
        try:
            sig = inspect.signature(region_api.upgrade_region)
            supports_probe_kwarg = "probe_token" in sig.parameters
        except (TypeError, ValueError):
            supports_probe_kwarg = False

        try:
            body: Dict[str, Any] = {}
            results: List[Dict[str, Any]] = []
            for rname in task_region_names:
                if rname in preserved_succeeded and rname not in plan_by_name:
                    # Keep already-succeeded region untouched during isolated failed-region retry.
                    results.append(preserved_succeeded[rname])
                    body[rname] = {"bean": {"success": True, "components": preserved_succeeded[rname].get("components", [])}}
                    continue
                plan = plan_by_name[rname]
                region_name = plan["region_name"]
                http_status = None
                preflight_code = ""
                upgrade_id = ""
                watchdog_status = ""
                watchdog_job = ""
                submission_outcome = "rejected"
                try:
                    if supports_probe_kwarg and probe_jwt:
                        response = region_api.upgrade_region(region_name, plan["targets"], probe_token=probe_jwt)
                    else:
                        response = region_api.upgrade_region(region_name, plan["targets"])
                    success, components, error = upgrade_region_result(response, plan["targets"])
                    submission_outcome = "accepted" if success else "rejected"
                    if isinstance(response, dict):
                        http_status = response.get("http_status", 200)
                        bean = response.get("bean")
                        if isinstance(bean, dict):
                            if isinstance(bean.get("preflight_code"), str):
                                preflight_code = bean["preflight_code"]
                            if isinstance(bean.get("upgrade_id"), str):
                                upgrade_id = bean["upgrade_id"]
                            if isinstance(bean.get("watchdog_status"), str):
                                watchdog_status = bean["watchdog_status"]
                            if isinstance(bean.get("watchdog_job"), str):
                                watchdog_job = bean["watchdog_job"]
                    body[region_name] = response
                except Exception:
                    # Transport exceptions may contain server URLs or authentication headers.
                    # Distinguish lost reply ("unconfirmed") from explicit cluster rejection.
                    success, components, error = False, [], "无法获取集群升级结果，请检查集群连接"
                    submission_outcome = "unconfirmed"
                    body[region_name] = {"msg": error}
                results.append({
                    "region_name": region_name,
                    "targets": plan["targets"],
                    "previous_targets": extract_previous_targets(components, plan["targets"]),
                    "namespace": plan["namespace"],
                    "omitted_components": plan["omitted_components"],
                    "phase": "submit",
                    "success": success,
                    "submission_outcome": submission_outcome,
                    "components": components,
                    "error": error,
                    "http_status": http_status,
                    "preflight_code": preflight_code,
                    **({"upgrade_id": upgrade_id} if upgrade_id else {}),
                    **({"watchdog_status": watchdog_status} if watchdog_status else {}),
                    **({"watchdog_job": watchdog_job} if watchdog_job else {}),
                })
            success = bool(results) and all(item["success"] for item in results)
            invalid_input = (bool(results) and all(item["http_status"] == 400 for item in results) and
                             not any(component.get("status") == "Accepted" for item in results for component in item["components"]))
            status = 200 if success else 400 if invalid_input else 502
            message = "升级请求已接受，请查看滚动状态" if success else "目标组件镜像无效" if invalid_input else "部分或全部集群升级请求失败"
            saved_record = upgrade_record_store.finish_submission(
                enterprise_id=enterprise_id,
                record=record,
                owner_token=lease.owner_token,
                success=success,
                http_status=status,
                message=message,
                results=results,
            )
            result = general_message(
                status,
                "success" if success else "invalid upgrade targets" if invalid_input else "upgrade request failed",
                message,
                bean=body,
                success=success,
                plan_version=1,
                expected_regions=task_region_names,
                regions=results,
                upgrade_record=saved_record)
            return Response(result, status=status)
        finally:
            upgrade_record_store.release_lease(lease)

    def get(self, request: Request, region_name: Optional[str] = None, *args: Any, **kwargs: Any) -> Response:
        enterprise_id = self.user.enterprise_id
        if not enterprise_id:
            raise PermissionDenied("enterprise context required")
        if region_name is not None and not region_repo.get_enterprise_region_by_region_name(enterprise_id, region_name):
            return Response(general_message(404, "region not found", "集群不存在", success=False), status=404)
        targets = None
        if "targets" in request.query_params:
            try:
                raw_targets = request.query_params["targets"]
                if len(raw_targets) > 64 * 1024:
                    raise ValueError("targets too large")
                targets = json.loads(raw_targets)
                if not valid_upgrade_targets(targets):
                    raise ValueError("invalid targets")
            except (ValueError, TypeError):
                return Response(general_message(400, "invalid upgrade targets", "目标组件镜像格式无效", success=False), status=400)
        if region_name is None:
            if request.query_params.get("planning") != "true" or targets is None or not valid_online_upgrade_targets(targets):
                return Response(general_message(400, "invalid upgrade targets", "请提供升级规划模式及支持的平台组件镜像", success=False),
                                status=400)
            region_names = [region.region_name for region in region_repo.get_regions_by_enterprise_id(enterprise_id)]
            sqlite_space_err = _console_sqlite_backup_preflight(dict(targets))
            if sqlite_space_err is not None:
                msg = "控制台单机数据库所在磁盘空间不足，无法在升级前创建必选恢复点（可用 {0}B，需 {1}B），已拦截本次升级".format(
                    sqlite_space_err.get("free_bytes", 0),
                    sqlite_space_err.get("required_bytes", 0),
                )
                failed_plans = [{
                    "region_name": name,
                    "success": False,
                    "phase": "preflight",
                    "preflight_code": "CONSOLE_BACKUP_DISK_LOW",
                    "targets": {},
                    "omitted_components": [],
                    "components": [],
                    "http_status": 409,
                    "error": msg,
                } for name in region_names]
                return upgrade_plan_response(region_names, failed_plans)
            plans = collect_region_upgrade_plans(region_names, dict(targets), region_api)
            return upgrade_plan_response(region_names, plans)
        try:
            response = (region_api.list_upgrade_status(region_name, targets=targets, planning=True)
                        if targets is not None else region_api.list_upgrade_status(region_name))
            statuses = response.get("list") if isinstance(response, dict) else None
            if (not isinstance(statuses, list) or not statuses
                    or any(not isinstance(item, dict) or not isinstance(item.get("name"), str) or item.get("status") not in
                           ("Completed", "Upgrading", "Failed") for item in statuses)):
                raise ValueError("invalid status response")
            if len({item["name"] for item in statuses}) != len(statuses):
                raise ValueError("duplicate component status")
            if targets is not None:
                by_name = {item["name"]: item for item in statuses}
                if any(by_name.get(name, {}).get("target_image") != image for name, image in targets.items()):
                    raise ValueError("target image evidence missing")
        except Exception:
            return Response(general_message(502, "upgrade status unavailable", "无法验证目标镜像升级状态，请检查集群连接及版本", success=False),
                            status=502)
        metadata = {}
        bean = response.get("bean") if isinstance(response, dict) else None
        if isinstance(bean, dict) and "target_planning" in bean:
            try:
                validate_planning_metadata(response, targets)
            except UpgradePlanningError:
                return Response(general_message(502, "invalid upgrade planning metadata", "集群升级管理信息无效", success=False),
                                status=502)
            metadata["target_planning"] = bean["target_planning"]
        if isinstance(bean, dict) and isinstance(bean.get("supervisor_state"), dict):
            metadata["supervisor_state"] = bean["supervisor_state"]
            try:
                upgrade_record_store.sync_supervisor_observation(enterprise_id, region_name, bean["supervisor_state"])
            except Exception:
                logger.warning("failed to sync supervisor observation for region %s", region_name)
        result = general_message(200,
                                 "success",
                                 "请求成功",
                                 list=statuses,
                                 success=all(item["status"] != "Failed" for item in statuses),
                                 **metadata)
        return Response(result, status=200)


def fetch_json_data() -> Any:
    configured_url = os.getenv("VERSION_INFO_URL", "").strip()
    if is_cloud_market_disabled() and not configured_url:
        return None

    JSON_URL = configured_url or "https://get.rainbond.com/upgrade-versions.json"
    now = time.monotonic()
    cached: Optional[Tuple[float, Any]] = None
    with _VERSION_INFO_CACHE_LOCK:
        cached = _VERSION_INFO_CACHE.get(JSON_URL)
        if cached is not None and (now - cached[0]) < VERSION_INFO_CACHE_TTL:
            return cached[1]

    try:
        response = requests.get(JSON_URL, timeout=_version_info_timeout())
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, list):
            raise ValueError("upgrade version feed must be a JSON list")
        with _VERSION_INFO_CACHE_LOCK:
            _VERSION_INFO_CACHE[JSON_URL] = (time.monotonic(), payload)
        return payload
    except Exception as exc:
        logger.warning("failed to fetch upgrade version feed: %s", type(exc).__name__)
        if cached is not None and (now - cached[0]) < VERSION_INFO_STALE_TTL:
            return cached[1]
        return None


class UpgradeVersionLView(UpgradeAdminView):
    def get(self, request: Request, *args: Any, **kwargs: Any) -> JsonResponse:
        data = fetch_json_data()
        if data is None:
            return JsonResponse([], status=200, safe=False)
        versions = sorted([item["version"] for item in data], key=upgrade_version_sort_key, reverse=True)
        return JsonResponse(versions, safe=False)


class UpgradeVersionRView(UpgradeAdminView):
    def get(self, request: Request, version: str, *args: Any, **kwargs: Any) -> JsonResponse:
        data = fetch_json_data()
        if data is None:
            return JsonResponse({}, status=200, safe=False)
        version_detail = next((item["detail"] for item in data if item["version"] == version), None)
        return JsonResponse(version_detail or {}, status=200, safe=False)


class UpgradeRecordView(UpgradeAdminView):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        enterprise_id = self.user.enterprise_id
        if not enterprise_id:
            raise PermissionDenied("enterprise context required")
        record = upgrade_record_store.load_latest(enterprise_id)
        if record is not None and record.get("status") == "submitting":
            record = upgrade_record_store.reconcile_submitting_record(enterprise_id, region_api)
        if record is not None and record.get("status") == "upgrading":
            record = upgrade_record_store.reconcile_upgrading_record(enterprise_id, region_api)
        active, completed = upgrade_record_for_display(record)
        return Response(general_message(200, "success", "查询成功", bean=active, record=active,
                                        completed_record=completed), status=200)

    @never_cache
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        enterprise_id = self.user.enterprise_id
        if not enterprise_id:
            raise PermissionDenied("enterprise context required")
        data = request.data if isinstance(request.data, dict) else {}
        action = data.get("action")
        raw_rid = data.get("record_id")
        record_id: str = raw_rid if isinstance(raw_rid, str) else ""
        if action == "rollback_complete":
            ok, msg, updated = upgrade_record_store.complete_rollback_execution(
                enterprise_id,
                record_id=record_id,
                client=region_api,
            )
            return Response(
                general_message(
                    200 if ok else 409,
                    "success" if ok else "rollback not verified",
                    msg,
                    bean=updated,
                    record=updated,
                    success=ok,
                ),
                status=200 if ok else 409,
            )
        if action not in ("complete", "dismiss", "abort", "auto_rolled_back"):
            return Response(
                general_message(
                    400,
                    "invalid action",
                    "仅支持 complete、dismiss、abort、auto_rolled_back 或 rollback_complete 操作",
                    success=False,
                ),
                status=400,
            )
        ok, msg, updated = upgrade_record_store.finalize_terminal_status(
            enterprise_id,
            action,
            record_id=record_id,
            client=region_api,
        )
        return Response(
            general_message(
                200 if ok else 409,
                "success" if ok else "record status conflict",
                msg,
                bean=updated,
                record=updated,
                success=ok,
            ),
            status=200 if ok else 409,
        )


class UpgradeRollbackView(UpgradeAdminView):
    """Execute a safe, page-driven image rollback using server-pinned pre-upgrade snapshots."""

    @never_cache
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        enterprise_id = self.user.enterprise_id
        if not enterprise_id:
            raise PermissionDenied("enterprise context required")
        record = upgrade_record_store.get_active_record(enterprise_id)
        if not isinstance(record, dict):
            return Response(
                general_message(409, "no active upgrade record", "没有可回退的升级记录", success=False),
                status=409,
            )
        data = request.data if isinstance(request.data, dict) else {}
        req_record_id = data.get("record_id")
        rec_id_raw = record.get("record_id")
        rec_id_str: str = rec_id_raw if isinstance(rec_id_raw, str) else ""
        if isinstance(req_record_id, str) and req_record_id.strip() and rec_id_str and req_record_id.strip() != rec_id_str:
            return Response(
                general_message(
                    409,
                    "record id mismatch",
                    "回退请求的任务 ID 与当前活跃升级记录不一致，请刷新页面后核实",
                    bean={"preflight_code": "UPGRADE_RECORD_ID_MISMATCH", "upgrade_record": record},
                    success=False,
                    preflight_code="UPGRADE_RECORD_ID_MISMATCH",
                ),
                status=409,
            )
        raw_policy = record.get("recovery_policy")
        policy: Dict[str, Any] = raw_policy if isinstance(raw_policy, dict) else {}
        if not policy.get("image_only_rollback_safe"):
            raw_reason = policy.get("reason")
            reason = raw_reason if isinstance(raw_reason, str) and raw_reason else (
                "控制台镜像可能已发生数据库变更，为避免覆盖新增数据，当前不可自动仅回退镜像"
            )
            return Response(
                general_message(
                    409,
                    "rollback requires db safety check",
                    reason,
                    bean={"preflight_code": "ROLLBACK_REQUIRES_DB_SAFETY_CHECK", "recovery_policy": policy},
                    success=False,
                    preflight_code="ROLLBACK_REQUIRES_DB_SAFETY_CHECK",
                ),
                status=409,
            )
        raw_snapshot = record.get("pre_upgrade_snapshot")
        snapshot: Dict[str, Any] = raw_snapshot if isinstance(raw_snapshot, dict) else {}
        raw_snap_regions = snapshot.get("regions")
        snap_regions: Dict[str, Any] = raw_snap_regions if isinstance(raw_snap_regions, dict) else {}
        if not snap_regions:
            return Response(
                general_message(409, "missing rollback snapshot", "缺少升级前原镜像快照，无法执行回退", success=False),
                status=409,
            )

        raw_requested = data.get("regions")
        if raw_requested is not None:
            if not isinstance(raw_requested, list) or not raw_requested or any(not isinstance(r, str) for r in raw_requested):
                return Response(
                    general_message(400, "invalid rollback regions", "回退集群参数格式无效", success=False),
                    status=400,
                )
            out_of_scope = [r for r in raw_requested if r not in snap_regions]
            if out_of_scope:
                return Response(
                    general_message(
                        400,
                        "rollback regions out of scope",
                        "指定回退的集群不在本次升级快照范围内: {0}".format(", ".join(out_of_scope)),
                        success=False,
                    ),
                    status=400,
                )
            region_list: List[str] = list(dict.fromkeys(raw_requested))
        else:
            region_list = [r for r in snap_regions.keys() if isinstance(r, str)]
        if not region_list:
            return Response(
                general_message(400, "no valid rollback regions", "未指定可回退的有效集群", success=False),
                status=400,
            )

        rollback_results: List[Dict[str, Any]] = []
        rollback_targets_by_region: Dict[str, Dict[str, str]] = {}
        body: Dict[str, Any] = {}
        for rname in region_list:
            raw_prev = snap_regions.get(rname)
            if not isinstance(raw_prev, dict):
                continue
            # Never touch rbd-mq during online rollback!
            prev_targets = {
                k: v for k, v in raw_prev.items()
                if isinstance(k, str) and k != "rbd-mq" and isinstance(v, str) and v
            }
            if not prev_targets or not valid_online_upgrade_targets(prev_targets):
                continue
            rollback_targets_by_region[rname] = prev_targets
            try:
                resp = region_api.upgrade_region(rname, prev_targets)
                ok, comps, err = upgrade_region_result(resp, prev_targets)
                body[rname] = resp
            except Exception:
                ok, comps, err = False, [], "回退请求失败，请检查集群连接"
                body[rname] = {"msg": err}
            rollback_results.append({
                "region_name": rname,
                "targets": prev_targets,
                "phase": "rollback",
                "success": ok,
                "components": comps,
                "error": err,
            })

        all_ok = bool(rollback_results) and all(item["success"] for item in rollback_results)
        msg = "已向目标集群发起安全回退，正在持续核实旧版本镜像与服务恢复就绪" if all_ok else "部分集群回退请求失败，请检查集群结果"
        try:
            updated = upgrade_record_store.start_rollback_execution(
                enterprise_id=enterprise_id,
                record_id=rec_id_str,
                rollback_regions=list(rollback_targets_by_region.keys()),
                rollback_targets_by_region=rollback_targets_by_region,
                rollback_results=rollback_results,
                success=all_ok,
                message=msg,
            )
        except UpgradeSubmissionConflictError as conflict:
            return Response(
                general_message(
                    409,
                    "rollback conflict",
                    str(conflict),
                    bean={"preflight_code": conflict.code, "upgrade_record": conflict.record},
                    success=False,
                    preflight_code=conflict.code,
                ),
                status=409,
            )
        except UpgradeRecordPersistenceError as persist_err:
            return Response(
                general_message(503, "rollback record persist failed", str(persist_err), success=False),
                status=503,
            )
        return Response(
            general_message(
                200 if all_ok else 502,
                "success" if all_ok else "rollback failed",
                msg,
                bean=body,
                success=all_ok,
                regions=rollback_results,
                upgrade_record=updated,
            ),
            status=200 if all_ok else 502,
        )


class UpgradeAuthVerifyView(UpgradeAdminView):
    """Cluster-internal post-cutover verification of real JWT auth, token issuance, and DB reads."""

    @never_cache
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        if not AgentRuntimeAuthentication._is_cluster_internal(request):
            raise PermissionDenied("upgrade auth verification is restricted to cluster-internal requests")
        enterprise_id = self.user.enterprise_id
        if not enterprise_id or not TenantEnterprise.objects.filter(enterprise_id=enterprise_id).exists():
            return Response(
                general_message(500, "enterprise lookup failed", "企业上下文核查失败", success=False),
                status=500,
            )
        fresh_token = issue_upgrade_probe_jwt(self.user, lifetime_minutes=10)
        return Response(
            general_message(
                200,
                "success",
                "登录认证与令牌签发核实通过",
                bean={
                    "login_pipeline_ok": True,
                    "token": fresh_token,
                    "user_id": self.user.user_id,
                    "enterprise_id": enterprise_id,
                },
            ),
            status=200,
        )


class UpgradeVersionImagesView(UpgradeAdminView):
    def get(self, request: Request, version: str, *args: Any, **kwargs: Any) -> JsonResponse:
        data = fetch_json_data()
        if data is None:
            return JsonResponse({}, status=200, safe=False)
        images_info = next((item["images"] for item in data if item["version"] == version), None)
        return JsonResponse(images_info or {}, status=200, safe=False)
