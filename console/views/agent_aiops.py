# -*- coding: utf-8 -*-
import datetime
import logging
import re
import secrets
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from console.enum.enterprise_enum import EnterpriseRolesEnum
from console.exception.main import ServiceHandleException
from console.login.jwt_authentication import JSONWebTokenAuthentication
from console.models.main import EnterpriseUserPerm, RoleInfo, RolePerms, UserRole
from console.repositories.region_repo import region_repo
from console.services.platform_plugin_service import platform_plugin_service
from console.utils.perms import DEFAULT_TEAM_ROLE_PERMS
from console.views.agent_kubernetes import (
    OPS_CREDENTIAL_PROFILE,
    OPS_SERVICE_ACCOUNT,
    READONLY_CREDENTIAL_PROFILE,
    READONLY_SERVICE_ACCOUNT,
    SUPPORTED_CREDENTIAL_PROFILES,
)
from console.views.agent_llm_config import (
    _decode_agent_service_token,
    _positive_int,
    _require_agent_service_token,
)
from www.apiclient.regionapi import RegionInvokeApi
from www.models.main import (
    PermRelTenant,
    ServiceDomain,
    ServiceEvent,
    ServiceGroup,
    ServiceGroupRelation,
    ServiceProbe,
    TenantEnterprise,
    TenantRegionInfo,
    Tenants,
    TenantServiceInfo,
    TenantServicesPort,
    TenantServiceVolume,
    Users,
)
from www.utils.return_message import general_message

logger = logging.getLogger("default")
region_api = RegionInvokeApi()

_AI_MODEL_PREFIX_KEYWORDS = (
    "ai-engine",
    "ai_engine",
    "vllm",
    "ollama",
    "sglang",
    "xinference",
    "triton",
    "text-generation-inference",
    "model-serving",
    "comfyui",
    "stable-diffusion",
    "llama",
    "qwen",
    "deepseek",
    "whisper",
    "embedding",
)

_AI_MODEL_EXACT_TOKENS = (
    "llm",
    "gpu",
)

_STATEFUL_DB_PREFIX_KEYWORDS = (
    "mysql",
    "postgres",
    "redis",
    "mongo",
    "mariadb",
    "kafka",
    "rabbitmq",
    "zookeeper",
    "elasticsearch",
    "clickhouse",
    "minio",
    "memcached",
    "pulsar",
    "tidb",
    "oracle",
    "mssql",
    "cassandra",
    "influxdb",
    "timescale",
)

_STATEFUL_DB_EXACT_TOKENS = (
    "etcd",
    "nats",
)

_WORKER_EXACT_TOKENS = (
    "worker",
    "celery",
    "consumer",
    "cron",
    "scheduler",
    "batch",
    "queue",
)

_DEPLOY_EVENT_TYPES = frozenset({
    "deploy",
    "build",
    "upgrade",
    "callback",
    "callback-update",
    "create",
    "restart",
    "start",
    "rollback",
    "market_sync",
    "app_upgrade",
    "vertical_upgrade",
    "horizontal_upgrade",
})

_ACTIVE_DEPLOY_EVENT_MAX_AGE_SECONDS = 20 * 60

_STOP_EVENT_TYPES = frozenset({
    "stop",
    "close",
    "shutdown",
})

_WRITE_TEAM_IDENTITIES = frozenset({
    "owner",
    "admin",
    "developer",
    "拥有者",
    "管理员",
    "开发者",
})

_WRITE_ROLE_NAMES = frozenset({
    "管理员",
    "开发者",
    "拥有者",
    "admin",
    "developer",
    "owner",
})

_READONLY_TEAM_PERM_CODES = frozenset(DEFAULT_TEAM_ROLE_PERMS.get("观察者", []))


def _check_enterprise_scope(request: Request, enterprise_id: str) -> Optional[Response]:
    is_global_admin = bool(getattr(request.user, "sys_admin", False))
    caller_enterprise_id = str(_decode_agent_service_token(request).get("enterprise_id") or "")
    if not is_global_admin and caller_enterprise_id and caller_enterprise_id != enterprise_id:
        return Response(general_message(403, "forbidden", "企业范围不匹配"), status=403)
    return None


def _ensure_region_encryption_key_best_effort(enterprise_id: str, region_name: str, user: Any) -> Optional[str]:
    """Best-effort read/persist of the Agent credential encryption key.

    Never raises and never logs key material. Returns the key string when
    available so the internal auto-bootstrap endpoint can hot-load it into
    Agent memory on first startup without requiring a manual restart.
    """
    try:
        existing = platform_plugin_service.get_agent_credential_encryption_key_value(enterprise_id, region_name)
        if existing:
            return str(existing).strip()
        status = platform_plugin_service.get_agent_credential_encryption_key_status(enterprise_id, region_name)
        if isinstance(status, dict) and status.get("configured"):
            return None
        key = secrets.token_hex(32)
        platform_plugin_service.store_agent_credential_encryption_key(enterprise_id, region_name, key, user)
        return key
    except Exception as exc:
        logger.debug(
            "auto-bootstrap encryption key check skipped enterprise_id=%s region_name=%s error_type=%s",
            enterprise_id,
            region_name,
            exc.__class__.__name__,
        )
        return None


def _get_console_timezone() -> datetime.tzinfo:
    try:
        from django.utils import timezone as dj_timezone
        tz = dj_timezone.get_default_timezone()
        if tz is not None:
            return tz
    except Exception:
        pass
    return datetime.datetime.now().astimezone().tzinfo or datetime.timezone.utc


def _parse_to_utc_datetime(value: Any) -> Optional[datetime.datetime]:
    if value is None:
        return None
    dt: Optional[datetime.datetime] = None
    if isinstance(value, datetime.datetime):
        dt = value
    else:
        text = str(value).strip()
        if not text:
            return None
        normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
        try:
            dt = datetime.datetime.fromisoformat(normalized)
        except ValueError:
            for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
                try:
                    dt = datetime.datetime.strptime(text, fmt)
                    break
                except ValueError:
                    continue
            if dt is None:
                return None

    if dt.tzinfo is None:
        local_tz = _get_console_timezone()
        if hasattr(local_tz, "localize"):
            dt = local_tz.localize(dt)
        else:
            dt = dt.replace(tzinfo=local_tz)
    return dt.astimezone(datetime.timezone.utc)


def _format_iso_timestamp(value: Any) -> Optional[str]:
    if value is None:
        return None
    dt = _parse_to_utc_datetime(value)
    if dt is not None:
        return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    text = str(value).strip()
    return text or None


def _is_deploy_event(event: Any) -> bool:
    event_type = str(getattr(event, "type", "") or "").strip().lower()
    if not event_type:
        return False
    if event_type in _DEPLOY_EVENT_TYPES:
        return True
    return any(
        token in event_type
        for token in (
            "deploy",
            "build",
            "upgrade",
            "rollback",
            "start",
            "restart",
            "update",
            "scale",
            "probe",
            "port",
            "env",
            "volume",
        )
    )


def _build_service_access_urls(domains: Iterable[Any]) -> List[str]:
    urls: List[str] = []
    seen: Set[str] = set()
    for domain in domains:
        domain_name = str(getattr(domain, "domain_name", "") or "").strip()
        if not domain_name:
            continue
        cert_id = getattr(domain, "certificate_id", 0) or 0
        protocol = str(getattr(domain, "protocol", "") or "").strip().lower()
        scheme = "https" if (cert_id or protocol == "https") else "http"
        url = "{}://{}".format(scheme, domain_name)
        domain_path = str(getattr(domain, "domain_path", "") or "").strip()
        if domain_path and domain_path != "/":
            if not domain_path.startswith("/"):
                domain_path = "/" + domain_path
            url += domain_path
        if url not in seen:
            seen.add(url)
            urls.append(url)
    return urls


def _matches_keywords(
    haystack: str,
    prefix_keywords: Tuple[str, ...] = (),
    exact_tokens: Tuple[str, ...] = (),
) -> bool:
    for keyword in prefix_keywords:
        if re.search(r"(?:^|[^a-z0-9])" + re.escape(keyword), haystack):
            return True
    for token in exact_tokens:
        if re.search(r"(?:^|[^a-z0-9])" + re.escape(token) + r"(?:$|[^a-z0-9])", haystack):
            return True
    return False


def _infer_app_type_hint(
    service: Any,
    app: Any,
    ports: List[Any],
    access_urls: List[str],
) -> str:
    gpu_count = getattr(service, "container_gpu", 0) or 0
    if isinstance(gpu_count, (int, float)) and gpu_count > 0:
        return "ai_model"

    text_parts = [
        getattr(service, "service_cname", "") or "",
        getattr(service, "service_name", "") or "",
        getattr(service, "k8s_component_name", "") or "",
        getattr(service, "image", "") or "",
        getattr(service, "service_type", "") or "",
        getattr(app, "group_name", "") if app else "",
        getattr(app, "k8s_app", "") if app else "",
        getattr(app, "app_template_name", "") if app else "",
    ]
    combined = " ".join(str(part).lower() for part in text_parts if part)
    if _matches_keywords(combined, _AI_MODEL_PREFIX_KEYWORDS, _AI_MODEL_EXACT_TOKENS):
        return "ai_model"

    extend_method = str(getattr(service, "extend_method", "") or "").strip().lower()
    category = str(getattr(service, "category", "") or "").strip().lower()
    service_type = str(getattr(service, "service_type", "") or "").strip().lower()

    is_stateful_method = (
        extend_method.startswith("state_")
        or extend_method in ("stateful", "kubeblocks_component", "job", "cronjob")
    )
    if is_stateful_method:
        return "stateful_worker"
    if category in ("cache", "store", "database", "middleware"):
        return "stateful_worker"
    if _matches_keywords(service_type, _STATEFUL_DB_PREFIX_KEYWORDS, _STATEFUL_DB_EXACT_TOKENS) or _matches_keywords(
        combined, _STATEFUL_DB_PREFIX_KEYWORDS, _STATEFUL_DB_EXACT_TOKENS
    ):
        return "stateful_worker"

    has_outer_web_port = any(
        bool(getattr(port, "is_outer_service", False))
        and str(getattr(port, "protocol", "") or "").strip().lower() in ("http", "https")
        for port in ports
    )
    if not access_urls and not has_outer_web_port and _matches_keywords(combined, (), _WORKER_EXACT_TOKENS):
        return "stateful_worker"

    return "web_api"


def _is_event_actively_in_progress(event: Any, now_utc: Optional[datetime.datetime] = None) -> bool:
    if event is None:
        return False
    final_status = str(getattr(event, "final_status", "") or "").strip()
    if final_status:
        return False
    start_utc = _parse_to_utc_datetime(getattr(event, "start_time", None))
    if start_utc is None:
        return True
    ref_now = now_utc or datetime.datetime.now(datetime.timezone.utc)
    age_seconds = (ref_now - start_utc).total_seconds()
    return -300 <= age_seconds <= _ACTIVE_DEPLOY_EVENT_MAX_AGE_SECONDS


def _derive_desired_status(
    service: Any,
    tenant_region: Any,
    latest_event: Any,
    now_utc: Optional[datetime.datetime] = None,
) -> str:
    create_status = str(getattr(service, "create_status", "") or "").strip().lower()
    if create_status == "creating":
        return "deploying"

    if latest_event is not None:
        event_type = str(getattr(latest_event, "type", "") or "").strip().lower()
        event_status = str(getattr(latest_event, "status", "") or "").strip().lower()
        if _is_deploy_event(latest_event) and _is_event_actively_in_progress(latest_event, now_utc):
            return "deploying"
        if event_type in _STOP_EVENT_TYPES and event_status == "success":
            return "stopped"
        if _is_deploy_event(latest_event) and event_status == "success":
            return "running"

    min_node = getattr(service, "min_node", None)
    if min_node is not None and min_node == 0:
        return "stopped"

    if tenant_region is not None:
        region_service_status = getattr(tenant_region, "service_status", None)
        if region_service_status in (0, 2):
            return "stopped"

    if create_status == "complete":
        return "running"

    return "unknown"


def _is_enterprise_admin_identity(identity: Any) -> bool:
    parts = [part.strip() for part in str(identity or "").split(",") if part.strip()]
    return EnterpriseRolesEnum.admin.name in parts


def _parse_service_ids_param(raw: Any) -> List[str]:
    text = str(raw or "").strip()
    if not text:
        return []
    result: List[str] = []
    seen: Set[str] = set()
    for part in text.split(","):
        item = part.strip()
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result


class AgentKubernetesAutoBootstrapView(APIView):
    """Auto-bootstrap ServiceAccount kubeconfigs across active regions for RainAgent AIOps."""

    authentication_classes = (JSONWebTokenAuthentication, )
    permission_classes = (IsAuthenticated, )

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        denied = _require_agent_service_token(request)
        if denied:
            return denied

        data = request.data if request.data is not None else {}
        if not isinstance(data, dict):
            return Response(general_message(400, "invalid_request", "请求体必须是 JSON 对象"), status=400)

        credential_profile = data.get("credential_profile")
        if credential_profile is None or credential_profile == "":
            credential_profile = OPS_CREDENTIAL_PROFILE
        if not isinstance(credential_profile, str) or credential_profile not in SUPPORTED_CREDENTIAL_PROFILES:
            return Response(
                general_message(400, "invalid_credential_profile", "不支持的 Kubernetes 凭据类型"),
                status=400,
            )

        raw_enterprise_id = data.get("enterprise_id")
        if raw_enterprise_id is not None and not isinstance(raw_enterprise_id, str):
            return Response(general_message(400, "invalid_request", "enterprise_id 必须是字符串"), status=400)
        enterprise_id = (raw_enterprise_id or "").strip()

        raw_region_name = data.get("region_name")
        if raw_region_name is not None and not isinstance(raw_region_name, str):
            return Response(general_message(400, "invalid_request", "region_name 必须是字符串"), status=400)
        region_name = (raw_region_name or "").strip()

        caller_enterprise_id = str(_decode_agent_service_token(request).get("enterprise_id") or "")
        is_global_admin = bool(getattr(request.user, "sys_admin", False))

        if enterprise_id:
            scope_denied = _check_enterprise_scope(request, enterprise_id)
            if scope_denied:
                return scope_denied
            if not TenantEnterprise.objects.filter(enterprise_id=enterprise_id).exists():
                return Response(general_message(404, "enterprise_not_found", "企业不存在"), status=404)
        else:
            enterprise = TenantEnterprise.objects.filter(is_active=1).first() or TenantEnterprise.objects.first()
            if enterprise:
                candidate_eid = str(getattr(enterprise, "enterprise_id", "") or "").strip()
                if not is_global_admin and caller_enterprise_id and candidate_eid != caller_enterprise_id:
                    scoped = TenantEnterprise.objects.filter(enterprise_id=caller_enterprise_id).first()
                    if not scoped:
                        return Response(general_message(403, "forbidden", "企业范围不匹配"), status=403)
                    enterprise_id = caller_enterprise_id
                else:
                    enterprise_id = candidate_eid
            elif caller_enterprise_id:
                enterprise_id = caller_enterprise_id
            if not enterprise_id:
                return Response(general_message(404, "enterprise_not_found", "未找到可用企业"), status=404)

        if region_name:
            target_region = region_repo.get_enterprise_region_by_region_name(enterprise_id, region_name)
            if not target_region:
                return Response(general_message(404, "region_not_found", "集群不存在"), status=404)
            target_regions = [target_region]
        else:
            target_regions = list(region_repo.get_usable_regions(enterprise_id))

        service_account = (
            READONLY_SERVICE_ACCOUNT if credential_profile == READONLY_CREDENTIAL_PROFILE else OPS_SERVICE_ACCOUNT
        )

        items: List[Dict[str, Any]] = []
        errors: List[Dict[str, str]] = []
        resolved_encryption_key: Optional[str] = None

        for region in target_regions:
            rname = str(getattr(region, "region_name", "") or "").strip()
            ralias = str(getattr(region, "region_alias", "") or "").strip() or rname
            if not rname:
                continue
            context_id = "{}:readonly".format(rname) if credential_profile == READONLY_CREDENTIAL_PROFILE else rname

            region_key = _ensure_region_encryption_key_best_effort(enterprise_id, rname, request.user)
            if region_key and not resolved_encryption_key:
                resolved_encryption_key = region_key

            payload = {
                "region_name": rname,
                "context_id": context_id,
                "credential_profile": credential_profile,
                "service_account": service_account,
            }
            try:
                _, body = region_api.bootstrap_agent_kubeconfig(enterprise_id, rname, payload)
            except ServiceHandleException as exc:
                logger.warning(
                    "auto-bootstrap kubeconfig failed enterprise_id=%s region_name=%s status=%s",
                    enterprise_id,
                    rname,
                    exc.status_code,
                )
                errors.append({
                    "region_name": rname,
                    "message": str(exc.msg_show or exc.msg or "bootstrap failed"),
                })
                continue
            except Exception as exc:
                logger.warning(
                    "auto-bootstrap kubeconfig error enterprise_id=%s region_name=%s error_type=%s",
                    enterprise_id,
                    rname,
                    exc.__class__.__name__,
                )
                errors.append({
                    "region_name": rname,
                    "message": str(exc) or exc.__class__.__name__,
                })
                continue

            bean = body.get("bean") if isinstance(body, dict) else body
            kubeconfig = bean.get("kubeconfig") if isinstance(bean, dict) else None
            if not isinstance(bean, dict) or not kubeconfig:
                errors.append({
                    "region_name": rname,
                    "message": "目标集群未返回有效 kubeconfig",
                })
                continue

            items.append({
                "enterprise_id": enterprise_id,
                "region_name": bean.get("region_name") or rname,
                "region_alias": ralias,
                "context_id": bean.get("context_id") or context_id,
                "credential_profile": bean.get("credential_profile") or credential_profile,
                "service_account": bean.get("service_account") or service_account,
                "kubeconfig": kubeconfig,
            })

        response_bean: Dict[str, Any] = {
            "enterprise_id": enterprise_id,
            "items": items,
            "errors": errors,
        }
        if resolved_encryption_key:
            response_bean["encryption_key"] = resolved_encryption_key

        return Response(
            general_message(
                200,
                "success",
                "获取成功",
                bean=response_bean,
            ),
            status=200,
        )


class AgentAIOpsResourceMapView(APIView):
    """Return Rainbond team -> app -> component resource topology map for AIOps correlation."""

    authentication_classes = (JSONWebTokenAuthentication, )
    permission_classes = (IsAuthenticated, )

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        denied = _require_agent_service_token(request)
        if denied:
            return denied

        enterprise_id = str(request.GET.get("enterprise_id") or "").strip()
        if not enterprise_id:
            return Response(general_message(400, "invalid_request", "enterprise_id 必填"), status=400)

        scope_denied = _check_enterprise_scope(request, enterprise_id)
        if scope_denied:
            return scope_denied

        region_name = str(request.GET.get("region_name") or "").strip()
        service_id_filter = _parse_service_ids_param(request.GET.get("service_ids"))

        tenants = list(Tenants.objects.filter(enterprise_id=enterprise_id, is_active=True))
        if not tenants:
            return Response(
                general_message(
                    200,
                    "success",
                    "获取成功",
                    bean={
                        "enterprise_id": enterprise_id,
                        "region_name": region_name,
                        "items": [],
                        "apps": [],
                    },
                ),
                status=200,
            )

        tenant_by_id = {tenant.tenant_id: tenant for tenant in tenants}
        tenant_ids = list(tenant_by_id.keys())

        tr_filters: Dict[str, Any] = {"tenant_id__in": tenant_ids}
        if region_name:
            tr_filters["region_name"] = region_name
        tenant_regions = list(TenantRegionInfo.objects.filter(**tr_filters))
        tenant_region_map = {(tr.tenant_id, tr.region_name): tr for tr in tenant_regions}

        service_filters: Dict[str, Any] = {"tenant_id__in": tenant_ids}
        if region_name:
            service_filters["service_region"] = region_name
        if service_id_filter:
            service_filters["service_id__in"] = service_id_filter
        services = list(TenantServiceInfo.objects.filter(**service_filters))
        svc_by_id = {svc.service_id: svc for svc in services}
        svc_ids = list(svc_by_id.keys())

        relations = list(ServiceGroupRelation.objects.filter(service_id__in=svc_ids)) if svc_ids else []
        group_id_by_service_id: Dict[str, int] = {}
        group_ids: List[int] = []
        seen_group_ids: Set[int] = set()
        component_count_by_group_id: Dict[int, int] = {}
        inferred_tenant_by_group_id: Dict[int, str] = {}
        inferred_region_by_group_id: Dict[int, str] = {}
        for rel in relations:
            group_id_by_service_id[rel.service_id] = rel.group_id
            if rel.group_id:
                component_count_by_group_id[rel.group_id] = component_count_by_group_id.get(rel.group_id, 0) + 1
                rel_svc = svc_by_id.get(rel.service_id)
                if rel_svc is not None:
                    if rel.group_id not in inferred_tenant_by_group_id and getattr(rel_svc, "tenant_id", ""):
                        inferred_tenant_by_group_id[rel.group_id] = rel_svc.tenant_id
                    if rel.group_id not in inferred_region_by_group_id and getattr(rel_svc, "service_region", ""):
                        inferred_region_by_group_id[rel.group_id] = rel_svc.service_region
                if rel.group_id not in seen_group_ids:
                    seen_group_ids.add(rel.group_id)
                    group_ids.append(rel.group_id)

        group_by_id: Dict[int, Any] = {}
        if service_id_filter:
            if group_ids:
                for grp in ServiceGroup.objects.filter(ID__in=group_ids):
                    group_by_id[grp.ID] = grp
        else:
            all_group_filters: Dict[str, Any] = {"tenant_id__in": tenant_ids}
            if region_name:
                all_group_filters["region_name"] = region_name
            for grp in ServiceGroup.objects.filter(**all_group_filters):
                group_by_id[grp.ID] = grp
            missing_group_ids = [gid for gid in group_ids if gid not in group_by_id]
            if missing_group_ids:
                for grp in ServiceGroup.objects.filter(ID__in=missing_group_ids):
                    group_by_id[grp.ID] = grp

        principal_usernames: Set[str] = set()
        creator_user_ids: Set[int] = set()
        for grp in group_by_id.values():
            uname = str(getattr(grp, "username", "") or "").strip()
            if uname:
                principal_usernames.add(uname)
        for tenant in tenants:
            cid = int(getattr(tenant, "creater", 0) or 0)
            if cid > 0:
                creator_user_ids.add(cid)

        user_by_nick: Dict[str, Any] = {}
        user_by_id: Dict[int, Any] = {}
        if principal_usernames:
            try:
                for usr in Users.objects.filter(
                    enterprise_id=enterprise_id, is_active=True, nick_name__in=list(principal_usernames)
                ):
                    nick = str(getattr(usr, "nick_name", "") or "").strip()
                    if nick:
                        user_by_nick[nick] = usr
                    uid_val = int(getattr(usr, "user_id", 0) or 0)
                    if uid_val > 0:
                        user_by_id[uid_val] = usr
            except Exception:
                pass
        missing_creator_ids = [cid for cid in creator_user_ids if cid not in user_by_id]
        if missing_creator_ids:
            try:
                for usr in Users.objects.filter(
                    enterprise_id=enterprise_id, is_active=True, user_id__in=missing_creator_ids
                ):
                    uid_val = int(getattr(usr, "user_id", 0) or 0)
                    if uid_val > 0:
                        user_by_id[uid_val] = usr
            except Exception:
                pass

        app_items: List[Dict[str, Any]] = []
        for grp in group_by_id.values():
            grp_tid = str(getattr(grp, "tenant_id", "") or "").strip() or inferred_tenant_by_group_id.get(grp.ID, "")
            app_tenant = tenant_by_id.get(grp_tid)
            if not app_tenant:
                continue
            app_region = (
                str(getattr(grp, "region_name", "") or "").strip()
                or inferred_region_by_group_id.get(grp.ID, "")
                or region_name
            )
            if region_name and app_region and app_region != region_name:
                continue
            app_tr = tenant_region_map.get((app_tenant.tenant_id, app_region))
            app_namespace = (
                str(getattr(app_tenant, "namespace", "") or "").strip()
                or (
                    str(getattr(app_tr, "namespace", "") or "").strip()
                    if app_tr is not None
                    else ""
                )
                or app_tenant.tenant_id
            )
            principal_uname = str(getattr(grp, "username", "") or "").strip()
            principal_user = user_by_nick.get(principal_uname) if principal_uname else None
            creater_uid = int(getattr(app_tenant, "creater", 0) or 0)
            creator_user = user_by_id.get(creater_uid) if creater_uid > 0 else None
            app_items.append({
                "team_id": app_tenant.tenant_id,
                "team_name": app_tenant.tenant_name,
                "team_alias": getattr(app_tenant, "tenant_alias", "") or app_tenant.tenant_name,
                "namespace": app_namespace,
                "region_name": app_region,
                "app_id": grp.ID,
                "app_name": getattr(grp, "group_name", "") or "",
                "k8s_app": str(getattr(grp, "k8s_app", "") or "").strip(),
                "is_default": bool(getattr(grp, "is_default", False)),
                "principal_username": principal_uname,
                "principal_user_id": str(principal_user.user_id) if principal_user else "",
                "principal_name": (
                    getattr(principal_user, "real_name", "") or getattr(principal_user, "nick_name", "")
                    if principal_user
                    else principal_uname
                ),
                "team_creator_user_id": str(creater_uid) if creater_uid > 0 else "",
                "team_creator_name": (
                    getattr(creator_user, "real_name", "") or getattr(creator_user, "nick_name", "")
                    if creator_user
                    else ""
                ),
                "component_count": component_count_by_group_id.get(grp.ID, 0),
            })

        if not services:
            return Response(
                general_message(
                    200,
                    "success",
                    "获取成功",
                    bean={
                        "enterprise_id": enterprise_id,
                        "region_name": region_name,
                        "items": [],
                        "apps": app_items,
                    },
                ),
                status=200,
            )

        ports = list(TenantServicesPort.objects.filter(service_id__in=svc_ids))
        ports_by_service_id: Dict[str, List[Any]] = {}
        for port in ports:
            ports_by_service_id.setdefault(port.service_id, []).append(port)

        domains = list(ServiceDomain.objects.filter(service_id__in=svc_ids, is_outer_service=True))
        domains_by_service_id: Dict[str, List[Any]] = {}
        for domain in domains:
            domains_by_service_id.setdefault(domain.service_id, []).append(domain)

        events = list(ServiceEvent.objects.filter(service_id__in=svc_ids).order_by("-start_time", "-ID"))
        latest_event_by_service_id: Dict[str, Any] = {}
        latest_deploy_event_by_service_id: Dict[str, Any] = {}
        for event in events:
            sid = event.service_id
            if sid not in latest_event_by_service_id:
                latest_event_by_service_id[sid] = event
            if sid not in latest_deploy_event_by_service_id and _is_deploy_event(event):
                latest_deploy_event_by_service_id[sid] = event

        active_probe_service_ids: Set[str] = set()
        try:
            for probe in ServiceProbe.objects.filter(service_id__in=svc_ids):
                if bool(getattr(probe, "is_used", False)):
                    active_probe_service_ids.add(probe.service_id)
        except Exception:
            pass

        persistent_volume_service_ids: Set[str] = set()
        try:
            for vol in TenantServiceVolume.objects.filter(service_id__in=svc_ids):
                vtype = str(getattr(vol, "volume_type", "") or "").strip().lower()
                if vtype not in ("config-file", "memoryfs"):
                    persistent_volume_service_ids.add(vol.service_id)
        except Exception:
            pass

        items: List[Dict[str, Any]] = []
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        for svc in services:
            tenant = tenant_by_id.get(svc.tenant_id)
            if not tenant:
                continue
            group_id = group_id_by_service_id.get(svc.service_id)
            app = group_by_id.get(group_id) if group_id else None
            svc_ports = ports_by_service_id.get(svc.service_id, [])
            svc_domains = domains_by_service_id.get(svc.service_id, [])
            access_urls = _build_service_access_urls(svc_domains)
            latest_event = latest_event_by_service_id.get(svc.service_id)
            latest_deploy_event = latest_deploy_event_by_service_id.get(svc.service_id)
            tenant_region = tenant_region_map.get((svc.tenant_id, svc.service_region))

            recent_deploy_at = None
            if latest_deploy_event is not None:
                if _is_event_actively_in_progress(latest_deploy_event, now_utc):
                    recent_deploy_at = _format_iso_timestamp(now_utc)
                else:
                    recent_deploy_at = _format_iso_timestamp(
                        getattr(latest_deploy_event, "end_time", None)
                        or getattr(latest_deploy_event, "start_time", None)
                    )

            component_name = (
                getattr(svc, "service_cname", "")
                or getattr(svc, "k8s_component_name", "")
                or getattr(svc, "service_name", "")
                or getattr(svc, "service_alias", "")
            )
            team_namespace = (
                str(getattr(tenant, "namespace", "") or "").strip()
                or (
                    str(getattr(tenant_region, "namespace", "") or "").strip()
                    if tenant_region is not None
                    else ""
                )
                or tenant.tenant_id
            )
            service_source = str(getattr(svc, "service_source", "") or "").strip()
            extend_method = str(getattr(svc, "extend_method", "") or "").strip()
            k8s_component_name = str(getattr(svc, "k8s_component_name", "") or "").strip()
            k8s_app = str(getattr(app, "k8s_app", "") or "").strip() if app else ""
            container_memory = int(getattr(svc, "min_memory", 0) or 0)
            container_cpu = int(getattr(svc, "min_cpu", 0) or 0)
            replicas = int(getattr(svc, "min_node", 1) if getattr(svc, "min_node", None) is not None else 1)
            latest_event_type = str(getattr(latest_event, "type", "") or "").strip() if latest_event else ""
            latest_event_status = str(getattr(latest_event, "status", "") or "").strip() if latest_event else ""
            latest_event_final_status = (
                str(getattr(latest_event, "final_status", "") or "").strip() if latest_event else ""
            )
            latest_event_message = str(getattr(latest_event, "message", "") or "").strip() if latest_event else ""

            items.append({
                "team_id": tenant.tenant_id,
                "team_name": tenant.tenant_name,
                "team_alias": tenant.tenant_alias or tenant.tenant_name,
                "namespace": team_namespace,
                "app_id": app.ID if app else 0,
                "app_name": app.group_name if app else "",
                "k8s_app": k8s_app,
                "service_id": svc.service_id,
                "component_alias": svc.service_alias,
                "component_name": component_name,
                "k8s_component_name": k8s_component_name,
                "service_source": service_source,
                "extend_method": extend_method,
                "region_name": svc.service_region,
                "desired_status": _derive_desired_status(svc, tenant_region, latest_event, now_utc),
                "access_urls": access_urls,
                "app_type_hint": _infer_app_type_hint(svc, app, svc_ports, access_urls),
                "recent_deploy_at": recent_deploy_at,
                "container_memory": container_memory,
                "container_cpu": container_cpu,
                "replicas": replicas,
                "has_probe": svc.service_id in active_probe_service_ids,
                "has_persistent_volume": svc.service_id in persistent_volume_service_ids,
                "latest_event_type": latest_event_type,
                "latest_event_status": latest_event_status,
                "latest_event_final_status": latest_event_final_status,
                "latest_event_message": latest_event_message,
            })

        return Response(
            general_message(
                200,
                "success",
                "获取成功",
                bean={
                    "enterprise_id": enterprise_id,
                    "region_name": region_name,
                    "items": items,
                    "apps": app_items,
                },
            ),
            status=200,
        )


class AgentAIOpsTeamMembersView(APIView):
    """Resolve enterprise/team members and write capabilities for AIOps routing and approvals."""

    authentication_classes = (JSONWebTokenAuthentication, )
    permission_classes = (IsAuthenticated, )

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        denied = _require_agent_service_token(request)
        if denied:
            return denied

        enterprise_id = str(request.GET.get("enterprise_id") or "").strip()
        if not enterprise_id:
            return Response(general_message(400, "invalid_request", "enterprise_id 必填"), status=400)

        scope_denied = _check_enterprise_scope(request, enterprise_id)
        if scope_denied:
            return scope_denied

        team_name = str(request.GET.get("team_name") or "").strip()
        raw_app_id = request.GET.get("app_id")
        raw_user_id = request.GET.get("user_id")

        app_id = 0
        if raw_app_id is not None and str(raw_app_id).strip() != "":
            app_id = _positive_int(raw_app_id)
            if app_id <= 0:
                return Response(general_message(400, "invalid_request", "app_id 必须是正整数"), status=400)

        filter_user_id = 0
        if raw_user_id is not None and str(raw_user_id).strip() != "":
            filter_user_id = _positive_int(raw_user_id)
            if filter_user_id <= 0:
                return Response(general_message(400, "invalid_request", "user_id 必须是正整数"), status=400)

        target_team: Optional[Tenants] = None
        if team_name:
            target_team = Tenants.objects.filter(enterprise_id=enterprise_id, tenant_name=team_name).first()
            if not target_team:
                return Response(general_message(404, "team_not_found", "团队不存在"), status=404)

        if app_id > 0:
            app = ServiceGroup.objects.filter(ID=app_id).first()
            if not app:
                return Response(general_message(404, "app_not_found", "应用不存在"), status=404)
            app_team = Tenants.objects.filter(enterprise_id=enterprise_id, tenant_id=app.tenant_id).first()
            if not app_team:
                return Response(general_message(404, "app_not_found", "应用不属于该企业"), status=404)
            if target_team and target_team.tenant_id != app_team.tenant_id:
                return Response(general_message(404, "app_not_found", "应用不属于该团队"), status=404)
            target_team = app_team

        ent_perms = list(EnterpriseUserPerm.objects.filter(enterprise_id=enterprise_id))
        admin_user_ids: Set[int] = {
            int(perm.user_id)
            for perm in ent_perms
            if getattr(perm, "user_id", None) is not None and _is_enterprise_admin_identity(getattr(perm, "identity", ""))
        }

        if target_team is not None:
            items = self._resolve_team_members(
                enterprise_id=enterprise_id,
                team=target_team,
                app_id=app_id,
                filter_user_id=filter_user_id,
                admin_user_ids=admin_user_ids,
            )
            resolved_team_name = target_team.tenant_name
        else:
            items = self._resolve_enterprise_members(
                enterprise_id=enterprise_id,
                filter_user_id=filter_user_id,
                admin_user_ids=admin_user_ids,
            )
            resolved_team_name = ""

        return Response(
            general_message(
                200,
                "success",
                "获取成功",
                bean={
                    "enterprise_id": enterprise_id,
                    "team_name": resolved_team_name,
                    "items": items,
                },
            ),
            status=200,
        )

    def _resolve_team_members(
        self,
        enterprise_id: str,
        team: Tenants,
        app_id: int,
        filter_user_id: int,
        admin_user_ids: Set[int],
    ) -> List[Dict[str, Any]]:
        perm_rows = list(PermRelTenant.objects.filter(tenant_id=team.ID))
        identities_by_uid: Dict[int, Set[str]] = {}
        candidate_user_ids: Set[int] = set()

        for row in perm_rows:
            uid = int(row.user_id)
            candidate_user_ids.add(uid)
            ident = str(getattr(row, "identity", "") or "").strip().lower()
            if ident:
                identities_by_uid.setdefault(uid, set()).add(ident)

        creater_id = int(getattr(team, "creater", 0) or 0)
        if creater_id > 0:
            candidate_user_ids.add(creater_id)

        if filter_user_id > 0:
            if filter_user_id not in candidate_user_ids and filter_user_id not in admin_user_ids:
                # Still check if the requested user is a sys_admin in this enterprise.
                sys_admin_user = Users.objects.filter(
                    user_id=filter_user_id,
                    enterprise_id=enterprise_id,
                    is_active=True,
                    sys_admin=True,
                ).first()
                if not sys_admin_user:
                    return []
                candidate_user_ids = {filter_user_id}
            else:
                candidate_user_ids = {filter_user_id}

        if not candidate_user_ids:
            return []

        users = list(
            Users.objects.filter(
                user_id__in=list(candidate_user_ids),
                enterprise_id=enterprise_id,
                is_active=True,
            ).order_by("user_id")
        )
        if not users:
            return []

        rbac_write_uids = self._find_team_rbac_write_users(team, [u.user_id for u in users], app_id=app_id)

        items: List[Dict[str, Any]] = []
        for user in users:
            uid = int(user.user_id)
            is_ent_admin = bool(getattr(user, "sys_admin", False)) or uid in admin_user_ids
            user_identities = identities_by_uid.get(uid, set())
            can_write = (
                is_ent_admin
                or uid == creater_id
                or bool(user_identities & _WRITE_TEAM_IDENTITIES)
                or uid in rbac_write_uids
            )
            items.append(self._serialize_member(user, is_ent_admin, can_write))
        return items

    def _resolve_enterprise_members(
        self,
        enterprise_id: str,
        filter_user_id: int,
        admin_user_ids: Set[int],
    ) -> List[Dict[str, Any]]:
        user_filters: Dict[str, Any] = {
            "enterprise_id": enterprise_id,
            "is_active": True,
        }
        if filter_user_id > 0:
            user_filters["user_id"] = filter_user_id

        users = list(Users.objects.filter(**user_filters).order_by("user_id"))
        if not users:
            return []

        user_ids = [int(u.user_id) for u in users]
        teams = list(Tenants.objects.filter(enterprise_id=enterprise_id, is_active=True))
        team_pks = [t.ID for t in teams]
        creater_uids = {int(t.creater) for t in teams if getattr(t, "creater", 0)}

        perm_write_uids: Set[int] = set()
        if team_pks:
            for row in PermRelTenant.objects.filter(tenant_id__in=team_pks, user_id__in=user_ids):
                ident = str(getattr(row, "identity", "") or "").strip().lower()
                if ident in _WRITE_TEAM_IDENTITIES:
                    perm_write_uids.add(int(row.user_id))

        rbac_write_uids: Set[int] = set()
        for team in teams:
            rbac_write_uids.update(self._find_team_rbac_write_users(team, user_ids, app_id=0))

        items: List[Dict[str, Any]] = []
        for user in users:
            uid = int(user.user_id)
            is_ent_admin = bool(getattr(user, "sys_admin", False)) or uid in admin_user_ids
            can_write = (
                is_ent_admin
                or uid in creater_uids
                or uid in perm_write_uids
                or uid in rbac_write_uids
            )
            items.append(self._serialize_member(user, is_ent_admin, can_write))
        return items

    @staticmethod
    def _find_team_rbac_write_users(team: Tenants, user_ids: List[int], app_id: int = 0) -> Set[int]:
        if not user_ids:
            return set()
        roles = list(RoleInfo.objects.filter(kind="team", kind_id=team.tenant_id))
        if not roles:
            return set()

        role_name_by_id = {str(role.ID): str(getattr(role, "name", "") or "").strip().lower() for role in roles}
        role_id_strs = list(role_name_by_id.keys())
        role_id_ints = [role.ID for role in roles]

        user_id_strs = [str(uid) for uid in user_ids]
        user_roles = list(UserRole.objects.filter(role_id__in=role_id_strs, user_id__in=user_id_strs))
        if not user_roles:
            return set()

        role_perms_qs = RolePerms.objects.filter(role_id__in=role_id_ints)
        write_role_ids: Set[str] = set()
        for rp in role_perms_qs:
            rp_app_id = getattr(rp, "app_id", -1)
            if app_id > 0 and rp_app_id not in (-1, app_id):
                continue
            if getattr(rp, "perm_code", None) not in _READONLY_TEAM_PERM_CODES:
                write_role_ids.add(str(rp.role_id))

        write_uids: Set[int] = set()
        for ur in user_roles:
            rid = str(ur.role_id)
            rname = role_name_by_id.get(rid, "")
            if rid in write_role_ids or rname in _WRITE_ROLE_NAMES:
                try:
                    write_uids.add(int(ur.user_id))
                except (TypeError, ValueError):
                    continue
        return write_uids

    @staticmethod
    def _serialize_member(user: Any, is_enterprise_admin: bool, can_write: bool) -> Dict[str, Any]:
        nick_name = str(getattr(user, "nick_name", "") or "")
        return {
            "user_id": int(user.user_id),
            "username": nick_name,
            "nick_name": nick_name,
            "email": str(getattr(user, "email", "") or ""),
            "is_enterprise_admin": bool(is_enterprise_admin),
            "can_write": bool(can_write),
        }
