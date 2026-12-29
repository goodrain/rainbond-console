# -*- coding: utf8 -*-
import json
import logging
import os
import secrets
from typing import Any, Dict, List, Optional, Set, Tuple

from console.appstore.appstore import app_store
from console.exception.main import ServiceHandleException
from console.models.main import AppMarket
from console.repositories.app import (
    PLATFORM_PLUGIN_DEFAULT_URL,
    PLATFORM_PLUGIN_MARKET_DOMAIN,
    PLATFORM_PLUGIN_MARKET_NAME,
    app_market_repo,
)
from console.repositories.group import group_repo, tenant_service_group_repo
from console.repositories.region_app import region_app_repo
from console.repositories.region_repo import region_repo
from console.services.app_config import env_var_service
from console.services.app import app_market_service
from console.services.app_actions import app_manage_service
from console.services.enterprise_first_deploy_service import enterprise_first_deploy_service
from console.services.group_service import group_service
from console.services.license import license_service
from console.services.market_app.app_upgrade import AppUpgrade
from console.services.market_app_preflight_service import market_install_preflight_service
from console.services.market_app_service import market_app_service
from console.services.region_services import region_services
from console.services.team_services import team_services
from console.utils import jwt_issuer
from console.utils.coalesced_read_cache import CoalescedReadCache
from console.utils.offline import is_cloud_market_disabled
from www.apiclient.regionapi import RegionInvokeApi
from www.models.main import ServiceGroup, ServiceGroupRelation, TenantServiceInfo, Tenants

region_api = RegionInvokeApi()
logger = logging.getLogger("default")

# 合成市场名 / domain / 兜底 URL 都从 repository 层导入, 跟通用升级链路的解析逻辑保持一致.
# 这里给两个别名 (MARKET_HOST / MARKET_DOMAIN) 仅为兼容现有引用; 新代码请直接用 PLATFORM_PLUGIN_* 常量.
MARKET_HOST = PLATFORM_PLUGIN_DEFAULT_URL
MARKET_DOMAIN = PLATFORM_PLUGIN_MARKET_DOMAIN
PLUGIN_TEAM_NAME = "rbd-plugins"
PLUGIN_TEAM_ALIAS = "平台插件"
VM_PLATFORM_PLUGIN_ID = "rainbond-vm"
AGENT_PLATFORM_PLUGIN_ID = "rainbond-agent"
AGENT_PLUGIN_NAMES = ("rainbond-agent", "rainbond-copilot")
AGENT_HOST_REGION_CACHE_TTL_SECONDS = 60
AGENT_OPS_CREDENTIAL_PROFILE = "ops"
AGENT_SERVICE_ENV_AUTHORIZATION = "COPILOT_SERVICE_AUTHORIZATION"
AGENT_SERVICE_ENV_COOKIE = "COPILOT_SERVICE_COOKIE"
AGENT_CREDENTIAL_ENCRYPTION_ENV = "COPILOT_CREDENTIAL_ENCRYPTION_KEY"
AGENT_LEGACY_KUBE_ENCRYPTION_ENV = "COPILOT_KUBE_CREDENTIAL_KEY"
VM_PLATFORM_RUNTIME_GUARD_MSG = "虚拟机功能未正常运行，不允许执行虚拟机相关操作"
MARKET_PLUGIN_CACHE_TTL_SECONDS = 60
REGION_ARCH_CACHE_TTL_SECONDS = 60
KNOWN_ARCHES = ("amd64", "arm64")
DEFAULT_ARCH = "amd64"


class PlatformPluginService(object):
    ARCH_PLUGIN_SUFFIXES = ("-ARM64", "-AMD64")

    def __init__(self) -> None:
        self._market_plugin_cache = CoalescedReadCache()
        self._region_arch_cache = CoalescedReadCache()
        self._agent_host_region_cache = CoalescedReadCache()

    def clear_market_plugin_cache(self) -> None:
        self._market_plugin_cache.clear()

    def clear_region_arches_cache(self) -> None:
        self._region_arch_cache.clear()

    def clear_agent_host_region_cache(self) -> None:
        self._agent_host_region_cache.clear()

    @staticmethod
    def _get_agent_host_region_cache_ttl_seconds() -> int:
        try:
            return int(os.environ.get("AGENT_HOST_REGION_CACHE_TTL_SECONDS", AGENT_HOST_REGION_CACHE_TTL_SECONDS))
        except (TypeError, ValueError):
            return AGENT_HOST_REGION_CACHE_TTL_SECONDS

    @staticmethod
    def _region_has_plugin(enterprise_id: str, region_name: str, plugin_name: str) -> bool:
        try:
            return bool(region_api.cluster_plugin_exists(enterprise_id, region_name, plugin_name))
        except ServiceHandleException as exc:
            if exc.status_code != 404:
                logger.warning("probe plugin existence failed region=%s plugin=%s: %s", region_name, plugin_name, exc)
                return False
        except Exception as exc:
            logger.warning("probe plugin existence failed region=%s plugin=%s: %s", region_name, plugin_name, exc)
            return False

        try:
            _, body = region_api.list_plugins(enterprise_id, region_name, False)
            for plugin in (body or {}).get("list") or []:
                if isinstance(plugin, dict) and plugin.get("name") == plugin_name:
                    return True
        except Exception as exc:
            logger.warning("fallback list plugins failed region=%s plugin=%s: %s", region_name, plugin_name, exc)
        return False

    def resolve_agent_plugin_region(self,
                                    enterprise_id: Optional[str],
                                    requested_region_name: str,
                                    plugin_name: str = AGENT_PLATFORM_PLUGIN_ID,
                                    now: Optional[float] = None) -> str:
        """Resolve which region hosts the AI agent plugin for this enterprise.

        Only applies to AI agent plugin names (`rainbond-agent`, `rainbond-copilot`).
        Prefers `requested_region_name` if the plugin is installed there; otherwise
        falls back to the first usable region within the SAME enterprise that has
        the plugin installed. Never crosses enterprise boundaries and falls back to
        `requested_region_name` on any lookup error.
        """
        if plugin_name not in AGENT_PLUGIN_NAMES or not requested_region_name:
            return requested_region_name

        resolved_eid = (enterprise_id or "").strip()
        if not resolved_eid:
            try:
                region = region_repo.get_region_by_region_name(requested_region_name)
                resolved_eid = str(getattr(region, "enterprise_id", "") or "").strip()
            except Exception as exc:
                logger.debug("resolve agent host enterprise failed region=%s: %s", requested_region_name, exc)
                return requested_region_name
        if not resolved_eid:
            return requested_region_name

        cache_key = "{}:{}:{}".format(resolved_eid, requested_region_name, plugin_name)
        return self._agent_host_region_cache.get(
            cache_key,
            self._get_agent_host_region_cache_ttl_seconds(),
            lambda: self._lookup_agent_host_region(resolved_eid, requested_region_name, plugin_name),
            now=now,
        )

    def _lookup_agent_host_region(self, enterprise_id: str, requested_region_name: str, plugin_name: str) -> str:
        if self._region_has_plugin(enterprise_id, requested_region_name, plugin_name):
            return requested_region_name
        try:
            regions = list(region_repo.get_usable_regions(enterprise_id) or [])
        except Exception as exc:
            logger.warning("list usable regions for agent host lookup failed enterprise_id=%s: %s", enterprise_id, exc)
            return requested_region_name

        for region in regions:
            candidate_region = getattr(region, "region_name", "")
            if not candidate_region or candidate_region == requested_region_name:
                continue
            if self._region_has_plugin(enterprise_id, candidate_region, plugin_name):
                logger.info(
                    "resolved platform-wide agent host region enterprise_id=%s requested=%s host=%s plugin=%s",
                    enterprise_id,
                    requested_region_name,
                    candidate_region,
                    plugin_name,
                )
                return candidate_region
        return requested_region_name

    @staticmethod
    def _get_region_arch_cache_ttl_seconds() -> int:
        try:
            return int(os.environ.get("REGION_ARCH_CACHE_TTL_SECONDS", REGION_ARCH_CACHE_TTL_SECONDS))
        except (TypeError, ValueError):
            return REGION_ARCH_CACHE_TTL_SECONDS

    def _get_plugin_arch(self, plugin_info: Any) -> str:
        """读取 market plugin 记录的 arch 字段, 兜底为 amd64.

        market platform-plugins 接口在返回结构里携带顶层 arch 字段
        (rbd-app-server PortalSite 0f3cd4a77 起), 取值 amd64 / arm64.
        老版本市场或异常值兜底 amd64, 与 app_template 默认行为保持一致.
        """
        if not isinstance(plugin_info, dict):
            return DEFAULT_ARCH
        arch = (plugin_info.get("arch") or "").strip().lower()
        if arch in KNOWN_ARCHES:
            return arch
        return DEFAULT_ARCH

    def _get_region_arches(self, region_name: str, now: Optional[float] = None) -> Set[str]:
        """返回集群节点支持的架构集合.

        失败 fallback 为全集 {amd64, arm64}, 避免单点接口异常导致 ARM 集群
        看不到 ARM 版本插件. 同 region 60s 内缓存, 避免顶栏轮询打爆 region API.
        """
        return self._region_arch_cache.get(region_name,
                                           self._get_region_arch_cache_ttl_seconds(),
                                           lambda: self._read_region_arches(region_name),
                                           now=now)

    @staticmethod
    def _read_region_arches(region_name: str) -> Set[str]:
        try:
            _, body = region_api.get_cluster_nodes_arch(region_name)
            raw = (body or {}).get("list") or []
            arches = {str(item).strip().lower() for item in raw if item}
            arches = {a for a in arches if a in KNOWN_ARCHES}
            if not arches:
                arches = set(KNOWN_ARCHES)
        except Exception as e:
            logger.warning("get region arches failed region=%s: %s", region_name, e)
            arches = set(KNOWN_ARCHES)

        return arches

    @staticmethod
    def _get_market_plugin_cache_ttl_seconds() -> int:
        try:
            return int(os.environ.get("MARKET_PLUGIN_CACHE_TTL_SECONDS", MARKET_PLUGIN_CACHE_TTL_SECONDS))
        except (TypeError, ValueError):
            return MARKET_PLUGIN_CACHE_TTL_SECONDS

    def _strip_plugin_arch_suffix(self, plugin_id: Any) -> str:
        plugin_id = str(plugin_id or "").strip()
        upper_plugin_id = plugin_id.upper()
        for suffix in self.ARCH_PLUGIN_SUFFIXES:
            if upper_plugin_id.endswith(suffix):
                return plugin_id[:-len(suffix)]
        return plugin_id

    def _resolve_plugin_mapping_app_keys(self, plugin_mapping: Any, plugin_id: Any) -> List[str]:
        plugin_id = str(plugin_id or "").strip()
        if not plugin_id or not isinstance(plugin_mapping, dict):
            return []
        keys: List[str] = []
        exact = plugin_mapping.get(plugin_id)
        if exact:
            keys.append(exact)
        normalized_plugin_id = self._strip_plugin_arch_suffix(plugin_id)
        for mapping_plugin_id, app_key in plugin_mapping.items():
            if not app_key:
                continue
            if self._strip_plugin_arch_suffix(mapping_plugin_id) == normalized_plugin_id and app_key not in keys:
                keys.append(app_key)
        return keys

    def _resolve_plugin_mapping_app_key(self, plugin_mapping: Any, plugin_id: Any) -> Optional[str]:
        keys = self._resolve_plugin_mapping_app_keys(plugin_mapping, plugin_id)
        return keys[0] if keys else None

    def _is_plugin_authorized(self, plugin_mapping: Any, plugin_id: Any) -> bool:
        return bool(self._resolve_plugin_mapping_app_key(plugin_mapping, plugin_id))

    def _extract_arch_hint(self, plugin_info: Any) -> Any:
        if not isinstance(plugin_info, dict):
            return ""
        arch_keys = [
            "arch",
            "architecture",
            "architectures",
            "arches",
            "supported_arch",
            "supported_arches",
            "supported_architectures",
            "support_arch",
            "support_arches",
            "support_architectures",
            "build_arch",
            "build_arches",
            "version_arch",
            "version_arches",
            "latest_version_arch",
            "latest_version_arches",
            "template_arch",
            "template_arches",
        ]
        for key in arch_keys:
            value = plugin_info.get(key)
            if value not in (None, "", [], {}):
                return value
        return ""

    def _plugin_debug_summary(self, plugin_info: Any) -> Dict[str, Any]:
        if not plugin_info:
            return {}
        return {
            "plugin_id": plugin_info.get("plugin_id", ""),
            "app_key": plugin_info.get("appKeyID") or plugin_info.get("app_key", ""),
            "app_level": self._normalize_app_level(plugin_info),
            "plugin_name": plugin_info.get("plugin_name") or plugin_info.get("name", ""),
            "latest_version": plugin_info.get("latest_version", ""),
            "arch_hint": self._extract_arch_hint(plugin_info),
            "keys": sorted(plugin_info.keys()),
        }

    def _get_license_bean(self, enterprise_id: str, region_name: str) -> Dict[str, Any]:
        try:
            body = license_service.get_license_status(enterprise_id, region_name)
            return body.get("bean", {}) if body else {}
        except Exception as e:
            logger.warning("Failed to get license status: %s", e)
            return {}

    def _get_default_market(self, enterprise_id: str) -> AppMarket:
        markets = app_market_repo.get_app_markets(enterprise_id)
        app_market_repo.create_default_app_market_if_not_exists(markets, enterprise_id, None)
        market = app_market_repo.get_app_markets(enterprise_id).first()
        if not market:
            raise ServiceHandleException(msg="no found app market", msg_show="默认应用市场不存在", status_code=404)
        return market

    def _build_platform_market(self, enterprise_id: str) -> AppMarket:
        default_market = self._get_default_market(enterprise_id)
        return AppMarket(
            name=PLATFORM_PLUGIN_MARKET_NAME,
            url=default_market.url or MARKET_HOST,
            domain=MARKET_DOMAIN,
            access_key=default_market.access_key,
        )

    def _get_market_platform_plugins(self, enterprise_id: str) -> Tuple[AppMarket, List[Any]]:
        market = self._build_platform_market(enterprise_id)
        if is_cloud_market_disabled():
            logger.debug("platform plugin market fetch skipped because cloud market is disabled enterprise_id=%s",
                         enterprise_id)
            return market, []
        logger.debug(
            "platform plugin market fetch enterprise_id=%s market_url=%s market_domain=%s has_access_key=%s",
            enterprise_id,
            market.url,
            market.domain,
            bool(market.access_key),
        )
        data = app_store.get_platform_plugins(market, page=1, page_size=-1)
        plugins = data.get("plugins", []) if data else []
        logger.debug(
            "platform plugin market fetch result enterprise_id=%s plugin_count=%s",
            enterprise_id,
            len(plugins),
        )
        return market, plugins

    def _get_market_platform_plugins_cached(self,
                                            enterprise_id: str,
                                            now: Optional[float] = None) -> Tuple[AppMarket, List[Any]]:
        return self._market_plugin_cache.get(enterprise_id,
                                             self._get_market_plugin_cache_ttl_seconds(),
                                             lambda: self._get_market_platform_plugins(enterprise_id),
                                             now=now)

    def _get_installed_plugins(self, enterprise_id: str, region_name: str) -> Dict[str, Any]:
        installed_plugins = {}
        try:
            _, body = region_api.list_plugins(enterprise_id, region_name, False)
            plugins = body.get("list") or [  # type: ignore[union-attr]
            ]  # type: ignore[union-attr]  # NOTE: body is dict|None; callers already wrap in try/except
            for plugin in plugins:
                installed_plugins[plugin.get("name", "")] = plugin
        except Exception as e:
            logger.warning("Failed to list region plugins: %s", e)
        return installed_plugins

    def _get_installed_plugins_strict(self,
                                      enterprise_id: str,
                                      region_name: str,
                                      region_api_client: Any = None) -> Dict[str, Any]:
        try:
            client = region_api_client if region_api_client is not None else region_api
            response, body = client.list_plugins(enterprise_id, region_name, False, connect_timeout=2, timeout=3, retries=0)
            valid_response = isinstance(response, dict) and response.get("status") == 200
            plugin_list = body.get("list") if isinstance(body, dict) else None
            valid_body = (isinstance(body, dict) and "list" in body and (plugin_list is None or isinstance(plugin_list, list)))
            if not valid_response or not valid_body:
                raise ServiceHandleException(
                    msg="platform plugin state unavailable",
                    msg_show="无法确认平台插件安装状态，请稍后重试",
                    status_code=503,
                    error_code="platform_plugin_state_unavailable",
                )
            return {
                plugin.get("name", ""): plugin
                for plugin in plugin_list or [] if isinstance(plugin, dict) and plugin.get("name")
            }
        except ServiceHandleException:
            raise
        except Exception:
            logger.warning("Failed to strictly list region plugins", exc_info=True)
            raise ServiceHandleException(
                msg="platform plugin state unavailable",
                msg_show="无法确认平台插件安装状态，请稍后重试",
                status_code=503,
                error_code="platform_plugin_state_unavailable",
            )

    def list_installed_platform_plugins(self,
                                        enterprise_id: str,
                                        region_name: str,
                                        region_api_client: Any = None) -> List[dict]:
        """Return cluster-installed plugins without consulting any application market."""
        installed_plugins = self._get_installed_plugins_strict(enterprise_id, region_name, region_api_client=region_api_client)
        return sorted(
            [
                dict(plugin)
                for plugin in installed_plugins.values() if str(plugin.get("enable_status", "true")).strip().lower() != "false"
            ],
            key=lambda plugin: (
                str(plugin.get("status", "") or "").upper() == "RUNNING",
                plugin.get("name", ""),
            ),
        )

    def get_vm_plugin_status(self, enterprise_id: str, region_name: str) -> str:
        installed_plugins = self._get_installed_plugins(enterprise_id, region_name)
        vm_plugin = installed_plugins.get(VM_PLATFORM_PLUGIN_ID) or {}
        return str(vm_plugin.get("status", "") or "").upper()

    def is_vm_plugin_running(self, enterprise_id: str, region_name: str) -> bool:
        return self.get_vm_plugin_status(enterprise_id, region_name) == "RUNNING"

    def ensure_vm_plugin_running(self, enterprise_id: str, region_name: str) -> None:
        if self.is_vm_plugin_running(enterprise_id, region_name):
            return
        raise ServiceHandleException(
            msg="vm plugin not running",
            msg_show=VM_PLATFORM_RUNTIME_GUARD_MSG,
            status_code=412,
        )

    def _get_region_app_id_map(self, region_name: str, installed_plugins: Dict[str, Any]) -> Dict[str, Any]:
        region_app_id_map: Dict[str, Any] = {}
        region_app_ids: List[Any] = []
        for plugin in installed_plugins.values():
            region_app_id = plugin.get("region_app_id", "")
            if region_app_id:
                region_app_ids.append(region_app_id)
        if not region_app_ids:
            return region_app_id_map
        try:
            region_apps = region_app_repo.list_by_region_app_ids(region_name, region_app_ids)
            for region_app in region_apps:
                region_app_id_map[region_app.region_app_id] = region_app.app_id
        except Exception as e:
            logger.warning("Failed to map region_app_ids: %s", e)
        return region_app_id_map

    def _normalize_app_level(self, plugin_info: Any) -> str:
        return plugin_info.get("appLevel") or plugin_info.get("app_level") or "enterprise"

    def _select_market_plugin(self, market_plugins: List[Any], plugin_id: str, plugin_mapping: Any) -> Optional[Any]:
        candidates = [item for item in market_plugins if item.get("plugin_id") == plugin_id]
        if not candidates:
            logger.debug("platform plugin select plugin_id=%s reason=no_candidates", plugin_id)
            return None

        candidate_summaries = [self._plugin_debug_summary(item) for item in candidates]
        free_candidates = [item for item in candidates if self._normalize_app_level(item) == "free"]
        if free_candidates:
            selected = free_candidates[0]
            logger.debug(
                "platform plugin select plugin_id=%s reason=prefer_free candidates=%s selected=%s",
                plugin_id,
                json.dumps(candidate_summaries, ensure_ascii=False, sort_keys=True),
                json.dumps(self._plugin_debug_summary(selected), ensure_ascii=False, sort_keys=True),
            )
            return selected

        authorized_app_keys = set(self._resolve_plugin_mapping_app_keys(plugin_mapping, plugin_id))
        if authorized_app_keys:
            for item in candidates:
                item_app_key = item.get("appKeyID") or item.get("app_key")
                if item_app_key in authorized_app_keys:
                    logger.debug(
                        "platform plugin select plugin_id=%s reason=match_license_app_key candidates=%s selected=%s",
                        plugin_id,
                        json.dumps(candidate_summaries, ensure_ascii=False, sort_keys=True),
                        json.dumps(self._plugin_debug_summary(item), ensure_ascii=False, sort_keys=True),
                    )
                    return item

        selected = candidates[0]
        logger.debug(
            "platform plugin select plugin_id=%s reason=first_candidate candidates=%s selected=%s",
            plugin_id,
            json.dumps(candidate_summaries, ensure_ascii=False, sort_keys=True),
            json.dumps(self._plugin_debug_summary(selected), ensure_ascii=False, sort_keys=True),
        )
        return selected

    def _resolve_installed_sku(self, installed_plugin: Any, region_app_id_map: Dict[str, Any], candidates: List[Any],
                               installation_by_app_id: Dict[int, Any]) -> Optional[Any]:
        """根据已安装 RBDPlugin 的 region_app_id 反查安装时的 app_key, 从 market 候选里
        找到对应 SKU 记录, 用来锚定 latest_version 与 installed_arch.
        失败/拿不到时返回 None, 由上层退化为按集群 arch 选中的 SKU.
        """
        if not installed_plugin or not candidates:
            return None
        region_app_id = installed_plugin.get("region_app_id", "")
        console_app_id = region_app_id_map.get(region_app_id)
        if not console_app_id:
            return None
        installation = installation_by_app_id.get(console_app_id)
        if installation is None:
            return None
        installed_app_key = installation.group_key
        if not installed_app_key:
            return None
        for c in candidates:
            ak = c.get("appKeyID") or c.get("app_key")
            if ak == installed_app_key:
                return c
        return None

    def _build_plugin_info(self, plugin_id: str, selected: Any, display_sku: Any, installed_sku: Optional[Any],
                           installed_plugins: Dict[str, Any], region_app_id_map: Dict[str, Any], candidates: List[Any],
                           installation_by_app_id: Dict[int, Any]) -> Dict[str, Any]:
        """构造单条 plugin 返回 dict. display_sku 决定 latest_version 等版本类字段,
        selected 决定 app_level/路由/前端组件等运行时字段.
        """
        app_level = self._normalize_app_level(selected)
        plugin_info = {
            "plugin_id": plugin_id,
            "app_key": display_sku.get("appKeyID") or display_sku.get("app_key", ""),
            "plugin_name": display_sku.get("plugin_name") or plugin_id,
            "name": display_sku.get("name") or plugin_id,
            "description": display_sku.get("description", ""),
            "logo": display_sku.get("logo", ""),
            "app_level": app_level,
            "latest_version": display_sku.get("latest_version", ""),
            "plugin_type": display_sku.get("plugin_type", ""),
            "plugin_views": display_sku.get("plugin_views", []),
            "frontend_component": display_sku.get("frontend_component", ""),
            "entry_path": display_sku.get("entry_path", ""),
            "menu_title": display_sku.get("menu_title", ""),
            "route_path": display_sku.get("route_path", ""),
            "installed": False,
            "status": "",
            "installed_version": "",
            "upgradeable": False,
            "can_upgrade": False,
            "team_name": "",
            "app_id": -1,
            "author": "Rainbond 官方",
            "selected_arch": self._get_plugin_arch(selected),
            "installed_arch": self._get_plugin_arch(installed_sku) if installed_sku else None,
            "available_arches": sorted({self._get_plugin_arch(c)
                                        for c in candidates}),
        }
        if plugin_id in installed_plugins:
            plugin_info["installed"] = True
            installed_plugin = installed_plugins[plugin_id]
            plugin_info["status"] = installed_plugin.get("status", "")
            plugin_info["team_name"] = installed_plugin.get("team_name", "")
            region_app_id = installed_plugin.get("region_app_id", "")
            console_app_id = region_app_id_map.get(region_app_id, -1)
            plugin_info["app_id"] = console_app_id
            plugin_info["plugin_type"] = installed_plugin.get("plugin_type", plugin_info["plugin_type"])
            plugin_info["plugin_views"] = installed_plugin.get("plugin_views", plugin_info["plugin_views"])
            if console_app_id > 0:
                installation = installation_by_app_id.get(console_app_id)
                if installation is not None:
                    plugin_info["installed_version"] = installation.group_version or ""
            # installed_sku 为 None = 当前安装的 app 跟列表里选中的 market SKU 不是同一份
            # (例如本地 import 的 app model 跟市场上同名 plugin_id 的 SKU), 跨源比对版本会
            # 假阳性报"可升级", 而升级页按 service_source.group_key 拉本地版本会"暂无新版本"
            # 形成 UI 矛盾. 这里显式锁住: 跨源时强制不报可升级, latest 等同于 installed.
            if not installed_sku:
                plugin_info["latest_version"] = plugin_info["installed_version"]
                plugin_info["upgradeable"] = False
                plugin_info["can_upgrade"] = False
            elif plugin_info["latest_version"] and plugin_info["installed_version"]:
                plugin_info["upgradeable"] = plugin_info["latest_version"] != plugin_info["installed_version"]
                plugin_info["can_upgrade"] = plugin_info["upgradeable"]
        return plugin_info

    def list_platform_plugins(self, enterprise_id: str, region_name: str, strict: bool = False) -> List[Dict[str, Any]]:
        """
        List platform plugins from app store.

        Rules:
        - 按集群节点支持的 arch 过滤候选 (混合架构集群保留所有匹配 arch 的候选, AMD 优先选中)
        - 未授权前: 展示应用市场中的全部平台插件
        - 已授权后: 只展示免费插件 + 已授权企业插件
        - 已安装插件的 latest_version 锚定到"安装时的物理 SKU", 避免跨架构误报可升级
        """
        if is_cloud_market_disabled():
            logger.debug(
                "platform plugin list skipped because cloud market is disabled enterprise_id=%s region_name=%s",
                enterprise_id,
                region_name,
            )
            if strict:
                raise ServiceHandleException(
                    msg="platform plugin market unavailable",
                    msg_show="平台插件市场当前不可用",
                    status_code=503,
                    error_code="platform_plugin_market_unavailable",
                )
            return []
        bean = self._get_license_bean(enterprise_id, region_name)
        plugin_mapping = bean.get("plugin_mapping", {}) or {}
        has_valid_license = bool(bean.get("valid"))
        installed_plugins = (self._get_installed_plugins_strict(enterprise_id, region_name)
                             if strict else self._get_installed_plugins(enterprise_id, region_name))
        region_app_id_map = self._get_region_app_id_map(region_name, installed_plugins)
        if strict:
            unmapped = [
                plugin_id for plugin_id, plugin in installed_plugins.items()
                if not plugin.get("region_app_id") or plugin.get("region_app_id") not in region_app_id_map
            ]
            if unmapped:
                raise ServiceHandleException(
                    msg="platform plugin state unavailable",
                    msg_show="无法确认已安装平台插件的应用信息，请稍后重试",
                    status_code=503,
                    error_code="platform_plugin_state_unavailable",
                    details={"plugins": sorted(unmapped)},
                )
        region_arches = self._get_region_arches(region_name)
        try:
            _, market_plugins = self._get_market_platform_plugins_cached(enterprise_id)
        except Exception as e:
            logger.warning("Failed to get market platform plugins: %s", e)
            if strict:
                raise ServiceHandleException(
                    msg="platform plugin market unavailable",
                    msg_show="无法获取平台插件目录，请稍后重试",
                    status_code=503,
                    error_code="platform_plugin_market_unavailable",
                )
            market_plugins = []

        logger.debug(
            "platform plugin list source summary enterprise_id=%s region_name=%s "
            "license_valid=%s mapping_keys=%s market_plugin_count=%s region_arches=%s",
            enterprise_id,
            region_name,
            has_valid_license,
            list(plugin_mapping.keys()),
            len(market_plugins),
            sorted(region_arches),
        )

        # 按 plugin_id 分组所有 market SKU
        grouped: Dict[str, List[Any]] = {}
        for mp in market_plugins:
            pid = mp.get("plugin_id", "")
            if pid:
                grouped.setdefault(pid, []).append(mp)

        selected_plugins = []
        for plugin_id, candidates in grouped.items():
            # 1. 按集群 arch 过滤候选
            arch_matched = [c for c in candidates if self._get_plugin_arch(c) in region_arches]
            if not arch_matched:
                logger.debug(
                    "platform plugin filtered by arch enterprise_id=%s region_name=%s "
                    "plugin_id=%s region_arches=%s candidate_arches=%s",
                    enterprise_id,
                    region_name,
                    plugin_id,
                    sorted(region_arches),
                    sorted({self._get_plugin_arch(c)
                            for c in candidates}),
                )
                continue

            # 2. 混合架构集群 tie-breaker: AMD 优先 (保持老用户体验稳定)
            arch_matched = sorted(
                arch_matched,
                key=lambda c: 0 if self._get_plugin_arch(c) == DEFAULT_ARCH else 1,
            )

            # 3. 在 arch 匹配的候选里按 free → license app_key → first 选
            selected = self._select_market_plugin(arch_matched, plugin_id, plugin_mapping)
            if not selected:
                continue

            # 4. license 过滤 (按 plugin_id 基名)
            app_level = self._normalize_app_level(selected)
            if has_valid_license and app_level != "free" and not self._is_plugin_authorized(plugin_mapping, plugin_id):
                logger.debug(
                    "platform plugin filtered by license enterprise_id=%s region_name=%s "
                    "plugin_id=%s app_level=%s mapping_keys=%s",
                    enterprise_id,
                    region_name,
                    plugin_id,
                    app_level,
                    list(plugin_mapping.keys()),
                )
                continue

            selected_plugins.append((plugin_id, candidates, selected))

        installed_app_ids = {
            region_app_id_map.get(installed_plugins[plugin_id].get("region_app_id"))
            for plugin_id, _, _ in selected_plugins if plugin_id in installed_plugins
        }
        installation_by_app_id = tenant_service_group_repo.get_latest_groups_by_app_ids(
            [app_id for app_id in installed_app_ids if app_id and app_id > 0])
        result = []
        for plugin_id, candidates, selected in selected_plugins:

            # 5. installed SKU 锚定 latest_version
            installed_sku = None
            if plugin_id in installed_plugins:
                installed_sku = self._resolve_installed_sku(installed_plugins[plugin_id], region_app_id_map, candidates,
                                                            installation_by_app_id)
            display_sku = installed_sku or selected

            plugin_info = self._build_plugin_info(
                plugin_id=plugin_id,
                selected=selected,
                display_sku=display_sku,
                installed_sku=installed_sku,
                installed_plugins=installed_plugins,
                region_app_id_map=region_app_id_map,
                candidates=candidates,
                installation_by_app_id=installation_by_app_id,
            )
            result.append(plugin_info)

        if strict:
            listed_plugin_ids = {item.get("plugin_id") for item in result}
            for plugin_id, installed_plugin in installed_plugins.items():
                if plugin_id in listed_plugin_ids:
                    continue
                region_app_id = installed_plugin.get("region_app_id", "")
                result.append({
                    "plugin_id": plugin_id,
                    "plugin_name": installed_plugin.get("plugin_name") or plugin_id,
                    "name": installed_plugin.get("name") or plugin_id,
                    "installed": True,
                    "status": installed_plugin.get("status", ""),
                    "installed_version": installed_plugin.get("version", ""),
                    "latest_version": installed_plugin.get("version", ""),
                    "upgradeable": False,
                    "can_upgrade": False,
                    "team_name": installed_plugin.get("team_name", ""),
                    "app_id": region_app_id_map[region_app_id],
                    "plugin_type": installed_plugin.get("plugin_type", ""),
                    "plugin_views": installed_plugin.get("plugin_views", []),
                    "catalog_available": False,
                })
            result.sort(key=lambda item: item.get("plugin_id", ""))

        logger.debug(
            "platform plugin list result summary enterprise_id=%s region_name=%s result_count=%s result_plugins=%s",
            enterprise_id,
            region_name,
            len(result),
            [item.get("plugin_id", "") for item in result],
        )
        return result

    def list_platform_plugins_strict(self, enterprise_id: str, region_name: str) -> List[Dict[str, Any]]:
        return self.list_platform_plugins(enterprise_id, region_name, strict=True)

    def install_platform_plugin(self, enterprise_id: str, region_name: str, plugin_id: str, user: Any) -> Dict[str, Any]:
        """
        Install a platform plugin: auto-create team/app, fetch from market, install.

        - 候选先按集群 arch 过滤, 避免 ARM 集群装 AMD 模板时被 region 端 arch 校验拒掉
        - 在 arch 匹配候选中按 free → license app_key → first 选物理 SKU
        """
        bean = self._get_license_bean(enterprise_id, region_name)
        plugin_mapping = bean.get("plugin_mapping", {}) or {}
        plugin_names = bean.get("plugin_names", {}) or {}
        license_access_key = bean.get("access_key", "")

        platform_market, market_plugins = self._get_market_platform_plugins(enterprise_id)
        region_arches = self._get_region_arches(region_name)
        candidates_all = [mp for mp in market_plugins if mp.get("plugin_id") == plugin_id]
        candidates = [c for c in candidates_all if self._get_plugin_arch(c) in region_arches]
        # 混合架构集群 tie-breaker: AMD 优先 (与 list 接口保持一致)
        candidates = sorted(
            candidates,
            key=lambda c: 0 if self._get_plugin_arch(c) == DEFAULT_ARCH else 1,
        )
        logger.info(
            "platform plugin install request enterprise_id=%s region_name=%s plugin_id=%s "
            "license_valid=%s mapping_keys=%s region_arches=%s arch_matched=%s/%s",
            enterprise_id,
            region_name,
            plugin_id,
            bool(bean.get("valid")),
            list(plugin_mapping.keys()),
            sorted(region_arches),
            len(candidates),
            len(candidates_all),
        )
        logger.info(
            "platform plugin install market candidates plugin_id=%s candidates=%s",
            plugin_id,
            json.dumps(
                [self._plugin_debug_summary(item) for item in candidates],
                ensure_ascii=False,
                sort_keys=True,
            ),
        )
        if candidates_all and not candidates:
            raise ServiceHandleException(
                msg="no arch-matched plugin",
                msg_show="当前集群架构({})没有匹配的{}版本".format(",".join(sorted(region_arches)), plugin_id),
                status_code=404,
            )
        market_plugin = self._select_market_plugin(candidates, plugin_id, plugin_mapping)
        if not market_plugin:
            raise ServiceHandleException(msg="plugin not found", msg_show="应用市场中未找到该插件", status_code=404)

        app_level = self._normalize_app_level(market_plugin)
        plugin_name = market_plugin.get("plugin_name") or plugin_names.get(plugin_id, plugin_id)
        logger.info(
            "platform plugin install selected plugin plugin_id=%s selected=%s",
            plugin_id,
            json.dumps(self._plugin_debug_summary(market_plugin), ensure_ascii=False, sort_keys=True),
        )

        if app_level == "free":
            market = platform_market
            app_key = market_plugin.get("appKeyID") or market_plugin.get("app_key")
            logger.info(
                "platform plugin install resolved as free plugin plugin_id=%s app_key=%s latest_version=%s",
                plugin_id,
                app_key,
                market_plugin.get("latest_version", ""),
            )
        else:
            authorized_app_key = self._resolve_plugin_mapping_app_key(plugin_mapping, plugin_id)
            if not authorized_app_key:
                logger.warning(
                    "platform plugin install unauthorized enterprise plugin plugin_id=%s selected=%s mapping_keys=%s",
                    plugin_id,
                    json.dumps(self._plugin_debug_summary(market_plugin), ensure_ascii=False, sort_keys=True),
                    list(plugin_mapping.keys()),
                )
                raise ServiceHandleException(msg="plugin not authorized", msg_show="该插件未授权")
            if not license_access_key:
                raise ServiceHandleException(msg="no access_key in license", msg_show="授权信息中缺少 access_key")
            # 优先使用已按目标集群架构筛选出的市场 SKU appKeyID，避免多集群跨架构下
            # license plugin_mapping 中的单一架构 app_key 覆盖掉当前集群架构的 SKU。
            selected_app_key = market_plugin.get("appKeyID") or market_plugin.get("app_key")
            app_key = selected_app_key or authorized_app_key
            market = AppMarket(
                name=PLATFORM_PLUGIN_MARKET_NAME,
                url=getattr(platform_market, "url", None) or MARKET_HOST,
                domain=MARKET_DOMAIN,
                access_key=license_access_key,
            )
            logger.info(
                "platform plugin install resolved as enterprise plugin plugin_id=%s app_key=%s authorized_app_key=%s latest_version=%s",
                plugin_id,
                app_key,
                authorized_app_key,
                market_plugin.get("latest_version", ""),
            )

        latest_version = market_plugin.get("latest_version", "")
        if not latest_version:
            versions_data = app_store.get_app_versions(market, app_key)
            if not versions_data or not versions_data.versions:
                raise ServiceHandleException(msg="no versions found", msg_show="应用市场中未找到该插件的版本")
            latest_version = versions_data.versions[0].app_version

        region = region_repo.get_enterprise_region_by_region_name(enterprise_id, region_name)
        if not region:
            raise ServiceHandleException(msg="region not found", msg_show="集群不存在")
        # 4. Find or create the "rbd-plugins" team
        tenant = self._ensure_plugin_team(enterprise_id, region_name, user)
        # 5. Get app template from market
        market_app, app_version = app_market_service.cloud_app_model_to_db_model(market,
                                                                                 app_key,
                                                                                 latest_version,
                                                                                 for_install=True)
        if not app_version:
            raise ServiceHandleException(msg="app version not found", msg_show="未找到插件版本模板")

        app_template = json.loads(app_version.app_template)
        app_template["update_time"] = app_version.update_time
        app_template["arch"] = app_version.arch

        preflight = market_install_preflight_service.run(tenant, region, app_template, check_images=False)
        if preflight.get("should_block"):
            raise ServiceHandleException(
                msg="platform plugin preflight blocked",
                msg_show=preflight.get("summary") or "当前环境不满足平台插件安装条件",
                status_code=412,
                error_code=10412,
                bean=preflight,
            )

        # 6. Find or create app group for this plugin
        app = self._ensure_plugin_app(tenant, region_name, plugin_name, enterprise_id, plugin_id)
        if app is None:
            raise ServiceHandleException(msg="plugin app not found", msg_show="插件应用创建失败")

        # 7. Reuse existing component group on retry or create a new one, then install
        component_group = None
        if getattr(app, "_reused_existing_app", None) is True:
            component_group = self._find_existing_plugin_component_group(
                app.ID,  # type: ignore[union-attr]
                market_app.app_id,  # type: ignore[union-attr]
                latest_version,
            )
        if component_group is None:
            component_group = market_app_service._create_tenant_service_group(
                region_name,
                tenant.tenant_id,
                app.ID,  # type: ignore[arg-type]
                market_app.
                # NOTE: app is Optional[ServiceGroup]; _ensure_plugin_app only returns None when get_group_by_id returns None
                # (pk lookup, should not happen post-create); app.ID is int but _create_tenant_service_group expects str (pre-
                # existing callers pass int)
                app_id,  # type: ignore[union-attr, arg-type]
                latest_version,
                market_app.app_name,
                external_template=app_template)

        app_upgrade = AppUpgrade(
            enterprise_id,
            tenant,
            region,
            user,
            app,  # type: ignore[arg-type]  # NOTE: app is Optional[ServiceGroup]; see above
            latest_version,
            component_group,
            app_template,
            True,
            PLATFORM_PLUGIN_MARKET_NAME,
            is_deploy=True)
        app_context = enterprise_first_deploy_service.build_market_app_context(app, market_app, app_key, latest_version,
                                                                               PLATFORM_PLUGIN_MARKET_NAME, True, app_template)
        app_context.update({
            "plugin_id": plugin_id,
            "plugin_name": plugin_name,
            "install_source": "extension",
        })
        tracker = enterprise_first_deploy_service.safe_begin_deploy_tracking(
            enterprise_id=enterprise_id,
            tenant_name=tenant.tenant_name,
            region_name=region.region_name,
            deploy_type=enterprise_first_deploy_service.DEPLOY_TYPE_APP_MARKET,
            operator=getattr(user, "nick_name", "") or "",
            trigger="platform_plugin_install",
            app_context=app_context,
            workload_context=enterprise_first_deploy_service.build_market_workload_context(app_template))
        try:
            events = app_upgrade.install()
        except Exception as e:
            enterprise_first_deploy_service.safe_mark_failure(tracker, reason=str(e))
            raise
        new_components = app_upgrade.new_app.components() or []
        component_service_ids = [
            cpt.component.component_id for cpt in new_components if getattr(cpt.component, "component_id", None)
        ]
        component_service_alias = ""
        component_service_aliases = []
        if len(new_components) == 1:
            component_service_alias = getattr(new_components[0].component, "service_alias", "") or ""
        elif len(new_components) > 1:
            component_service_aliases = [
                a for a in (getattr(cpt.component, "service_alias", "") or "" for cpt in new_components) if a
            ]
        enterprise_first_deploy_service.safe_bind_events(tracker,
                                                         market_app_service._extract_event_ids(events),
                                                         service_ids=component_service_ids,
                                                         service_alias=component_service_alias,
                                                         service_aliases=component_service_aliases)

        # 8. Create RBDPlugin CR if template has platform_plugin info
        market_app_service._create_rbdplugin_if_needed(
            tenant, region, app_template, app.ID)  # type: ignore[union-attr]  # app is present after _ensure_plugin_app
        credential_bootstrap = None
        service_mcp_bootstrap = None
        credential_encryption_bootstrap = None
        if plugin_id == AGENT_PLATFORM_PLUGIN_ID:
            self.clear_agent_host_region_cache()
            credential_encryption_bootstrap = self.bootstrap_agent_credential_encryption_key(
                tenant, app, region_name, new_components, user)
            service_mcp_bootstrap = self.bootstrap_agent_service_mcp_credentials(tenant, app, region_name, new_components, user)
            if credential_encryption_bootstrap.get("status") in ("synced", "already_configured"):
                credential_bootstrap = self.bootstrap_agent_kubernetes_credentials(enterprise_id, region_name, user)

        result = {
            "plugin_id": plugin_id,
            "plugin_name": plugin_name,
            "version": latest_version,
            "team_name": tenant.tenant_name,
            "app_id": app.ID,  # type: ignore[union-attr]  # NOTE: app is Optional[ServiceGroup]; see above
        }
        if service_mcp_bootstrap:
            result["service_mcp_credential_bootstrap"] = service_mcp_bootstrap
        if credential_encryption_bootstrap:
            result["credential_encryption_bootstrap"] = credential_encryption_bootstrap
        if credential_bootstrap:
            result["kubernetes_credential_bootstrap"] = credential_bootstrap
        return result

    def bootstrap_agent_service_mcp_credentials(self, tenant: Tenants, app: ServiceGroup, region_name: str, components: Any,
                                                user: Any) -> Dict[str, Any]:
        """Inject service-state Rainbond MCP credentials into rainbond-agent api.

        The token is generated by console and written to the component as
        runtime env vars. It is never returned to the caller.
        """
        try:
            service = self._resolve_agent_api_component(tenant, app, region_name, components)
            if not service:
                raise ServiceHandleException(
                    msg="rainbond-agent api component not found",
                    msg_show="未找到 AI 助手 API 组件",
                    status_code=404,
                )
            token = jwt_issuer.issue_agent_service_jwt(user)
            credentials = {
                AGENT_SERVICE_ENV_AUTHORIZATION: "{} {}".format(jwt_issuer.JWT_AUTH_HEADER_PREFIX, token),
                AGENT_SERVICE_ENV_COOKIE: "{}={}".format(jwt_issuer.JWT_AUTH_COOKIE, token),
            }
            self._upsert_agent_service_envs(tenant, service, credentials, user)
            service_alias = getattr(service, "service_alias", "") or ""
            logger.info(
                "rainbond-agent service mcp credentials injected region_name=%s service_alias=%s",
                region_name,
                service_alias,
            )
            return {"status": "synced", "service_alias": service_alias}
        except ServiceHandleException as e:
            logger.warning(
                "rainbond-agent service mcp credential injection deferred region_name=%s reason=%s",
                region_name,
                e.msg,
            )
            return {"status": "deferred", "region_name": region_name, "message": e.msg_show or e.msg}
        except Exception as e:
            logger.warning(
                "rainbond-agent service mcp credential injection deferred region_name=%s error_type=%s",
                region_name,
                e.__class__.__name__,
            )
            return {
                "status": "deferred",
                "region_name": region_name,
                "message": "服务态 MCP 凭据自动注入失败，请稍后重新安装或更新 AI 助手插件",
            }

    def _resolve_agent_api_component(self, tenant: Tenants, app: ServiceGroup, region_name: str,
                                     components: Any) -> Optional[TenantServiceInfo]:
        app_id = getattr(app, "ID", None)
        if not isinstance(app_id, int):
            return None
        service_ids = list(
            ServiceGroupRelation.objects.filter(
                tenant_id=tenant.tenant_id,
                region_name=region_name,
                group_id=app_id,
            ).values_list("service_id", flat=True))
        if not service_ids:
            return None
        allowed_service_ids = set(service_ids)
        component_list = []
        for item in components or []:
            component = getattr(item, "component", item)
            if component and getattr(component, "service_id", None) in allowed_service_ids:
                component_list.append(component)

        service = self._pick_agent_api_component(component_list)
        if service:
            return service

        query = TenantServiceInfo.objects.filter(
            tenant_id=tenant.tenant_id,
            service_region=region_name,
            service_id__in=service_ids,
        )
        return self._pick_agent_api_component(list(query))

    @staticmethod
    def _pick_agent_api_component(components: List[Any]) -> Optional[TenantServiceInfo]:
        if not components:
            return None
        for component in components:
            names = [
                getattr(component, "service_cname", "") or "",
                getattr(component, "service_name", "") or "",
                getattr(component, "service_alias", "") or "",
                getattr(component, "k8s_component_name", "") or "",
            ]
            normalized = [str(name).strip().lower() for name in names if name]
            if "api" in normalized:
                return component
            if any(name.endswith("-api") or name.endswith("_api") for name in normalized):
                return component
        if len(components) == 1:
            return components[0]
        return None

    def _upsert_agent_service_envs(self, tenant: Tenants, service: TenantServiceInfo, values: Dict[str, str],
                                   user: Any) -> None:
        user_name = ""
        if hasattr(user, "get_username"):
            user_name = user.get_username()
        if not user_name:
            user_name = getattr(user, "nick_name", "") or ""

        for attr_name, attr_value in values.items():
            name = attr_name
            existing = env_var_service.get_env_by_attr_name(tenant, service, attr_name)
            if existing:
                code, msg, _ = env_var_service.update_env_by_env_id(tenant, service, str(existing.ID), name, attr_value,
                                                                    user_name)
            else:
                code, msg, _ = env_var_service.add_service_env_var(
                    tenant=tenant,
                    service=service,
                    container_port=0,
                    name=name,
                    attr_name=attr_name,
                    attr_value=attr_value,
                    # 加密密钥也必须标记为变更，否则组件升级/重建可能丢失该环境变量。
                    is_change=True,
                    scope="inner",
                    user_name=user_name,
                )
            if code != 200:
                raise ServiceHandleException(
                    msg="failed to upsert rainbond-agent service env {}".format(attr_name),
                    msg_show=msg,
                    status_code=code,
                )

    def _resolve_installed_agent_context(self, enterprise_id: str,
                                         region_name: str) -> Tuple[Tenants, ServiceGroup, TenantServiceInfo]:
        installed = self._get_installed_plugins(enterprise_id, region_name)
        agent_plugin = installed.get(AGENT_PLATFORM_PLUGIN_ID) or {}
        region_app_id_value = agent_plugin.get("region_app_id")
        region_app_id = region_app_id_value if isinstance(region_app_id_value, str) else ""
        app_id = self._get_region_app_id_map(region_name, installed).get(region_app_id)
        tenant = Tenants.objects.filter(namespace=PLUGIN_TEAM_NAME, enterprise_id=enterprise_id).first()
        if not tenant or not app_id:
            raise ServiceHandleException(
                msg="agent_api_component_not_found",
                msg_show="未找到当前企业和集群的 AI 助手 API 组件",
                status_code=404,
            )
        app = ServiceGroup.objects.filter(
            ID=app_id,
            tenant_id=tenant.tenant_id,
            region_name=region_name,
        ).first()
        if not app:
            raise ServiceHandleException(
                msg="agent_api_component_not_found",
                msg_show="未找到当前企业和集群的 AI 助手应用",
                status_code=404,
            )
        service = self._resolve_agent_api_component(tenant, app, region_name, [])
        if not service:
            raise ServiceHandleException(
                msg="agent_api_component_not_found",
                msg_show="未找到当前企业和集群的 AI 助手 API 组件",
                status_code=404,
            )
        return tenant, app, service

    @staticmethod
    def _read_agent_encryption_env(tenant: Tenants, service: TenantServiceInfo) -> Tuple[Optional[Any], Optional[str]]:
        shared = env_var_service.get_env_by_attr_name(tenant, service, AGENT_CREDENTIAL_ENCRYPTION_ENV)
        if shared and str(getattr(shared, "attr_value", "") or "").strip():
            return shared, "shared"
        legacy = env_var_service.get_env_by_attr_name(tenant, service, AGENT_LEGACY_KUBE_ENCRYPTION_ENV)
        if legacy and str(getattr(legacy, "attr_value", "") or "").strip():
            return legacy, "legacy"
        return None, None

    def get_agent_credential_encryption_key_status(self, enterprise_id: str, region_name: str) -> Dict[str, Any]:
        tenant, _, service = self._resolve_installed_agent_context(enterprise_id, region_name)
        _, key_source = self._read_agent_encryption_env(tenant, service)
        return {
            "status": "configured" if key_source else "missing",
            "configured": bool(key_source),
            "key_source": key_source,
            "service_alias": getattr(service, "service_alias", "") or "",
        }

    def get_agent_credential_encryption_key_value(self, enterprise_id: str, region_name: str) -> Optional[str]:
        """Return the persisted key material for host-internal hot installation."""
        tenant, _, service = self._resolve_installed_agent_context(enterprise_id, region_name)
        env, _ = self._read_agent_encryption_env(tenant, service)
        value = str(getattr(env, "attr_value", "") or "").strip()
        return value or None

    def store_agent_credential_encryption_key(self, enterprise_id: str, region_name: str, key: str, user: Any) -> None:
        """Persist the key without restarting the Agent; the Agent hot-loads it."""
        tenant, _, service = self._resolve_installed_agent_context(enterprise_id, region_name)
        self._upsert_agent_service_envs(tenant, service, {AGENT_CREDENTIAL_ENCRYPTION_ENV: key}, user)

    def ensure_agent_credential_encryption_key(self, enterprise_id: str, region_name: str, user: Any,
                                               agent_status: Dict[str, Any]) -> Dict[str, Any]:
        from django.db import transaction

        status = str(agent_status.get("status") or "")
        if status == "recovery_required":
            raise ServiceHandleException(
                msg="credential_key_recovery_required",
                msg_show="检测到历史密文无法解密，请恢复原加密密钥",
                status_code=412,
            )
        if status not in ("missing", "ready", "legacy_ready"):
            raise ServiceHandleException(
                msg="agent_encryption_status_unavailable",
                msg_show="无法确认 AI 助手加密状态，请稍后重试",
                status_code=503,
            )

        tenant, _, service = self._resolve_installed_agent_context(enterprise_id, region_name)
        generated = False
        restart_requested = False
        key_source = None
        with transaction.atomic():
            locked_service = TenantServiceInfo.objects.select_for_update().get(pk=service.ID)
            _, key_source = self._read_agent_encryption_env(tenant, locked_service)
            if not key_source:
                if status != "missing":
                    raise ServiceHandleException(
                        msg="credential_key_generation_conflict",
                        msg_show="加密密钥状态已变化，请刷新后重试",
                        status_code=409,
                    )
                generated_key = secrets.token_hex(32)
                self._upsert_agent_service_envs(
                    tenant,
                    locked_service,
                    {AGENT_CREDENTIAL_ENCRYPTION_ENV: generated_key},
                    user,
                )
                generated = True
                key_source = "shared"
                restart_requested = True
            elif status == "missing":
                # Console has persisted the key but the running Agent has not loaded it yet.
                restart_requested = True

        if restart_requested:
            code, msg = app_manage_service.restart(tenant, locked_service, user, None)
            if code != 200:
                raise ServiceHandleException(
                    msg="agent_restart_failed",
                    msg_show=msg or "加密密钥已保存，但 AI 助手 API 重启失败",
                    status_code=503,
                )

        service_alias = getattr(locked_service, "service_alias", "") or ""
        result = {
            "status": "generated" if generated else "already_configured",
            "generated": generated,
            "restart_requested": restart_requested,
            "service_alias": service_alias,
        }
        if not generated:
            result["key_source"] = key_source
        return result

    def bootstrap_agent_credential_encryption_key(self, tenant: Tenants, app: ServiceGroup, region_name: str, components: Any,
                                                  user: Any) -> Dict[str, Any]:
        try:
            service = self._resolve_agent_api_component(tenant, app, region_name, components)
            if not service:
                raise ServiceHandleException(
                    msg="agent_api_component_not_found",
                    msg_show="未找到 AI 助手 API 组件",
                    status_code=404,
                )
            _, key_source = self._read_agent_encryption_env(tenant, service)
            if key_source:
                return {
                    "status": "already_configured",
                    "key_source": key_source,
                    "service_alias": getattr(service, "service_alias", "") or "",
                }
            self._upsert_agent_service_envs(
                tenant,
                service,
                {AGENT_CREDENTIAL_ENCRYPTION_ENV: secrets.token_hex(32)},
                user,
            )
            code, msg = app_manage_service.restart(tenant, service, user, None)
            if code != 200:
                raise ServiceHandleException(
                    msg="agent_restart_failed",
                    msg_show=msg or "加密密钥已保存，但 AI 助手 API 重启失败",
                    status_code=503,
                )
            return {
                "status": "synced",
                "service_alias": getattr(service, "service_alias", "") or "",
                "restart_requested": True,
            }
        except Exception as e:
            logger.warning(
                "rainbond-agent credential encryption bootstrap deferred region_name=%s error_type=%s",
                region_name,
                e.__class__.__name__,
            )
            return {
                "status": "deferred",
                "region_name": region_name,
                "message": "凭据加密密钥自动初始化失败，请在 Kubernetes 多集群凭据页重试",
            }

    def bootstrap_agent_kubernetes_credentials(self, enterprise_id: str, region_name: str, user: Any) -> Dict[str, Any]:
        """Generate region kubeconfig and store it in the rainbond-agent backend.

        The generated kubeconfig is never logged or returned. Installation should
        not fail only because the freshly deployed agent backend is still starting;
        administrators can re-run credential sync from the plugin page.
        """
        try:
            bootstrap_payload = {
                "region_name": region_name,
                "context_id": region_name,
                "credential_profile": AGENT_OPS_CREDENTIAL_PROFILE,
                "service_account": AGENT_PLATFORM_PLUGIN_ID,
            }
            _, body = region_api.bootstrap_agent_kubeconfig(enterprise_id, region_name, bootstrap_payload)
            bean = body.get("bean") if isinstance(body, dict) else body
            if not isinstance(bean, dict) or not bean.get("kubeconfig"):
                raise ServiceHandleException(
                    msg="invalid kubeconfig response",
                    msg_show="目标集群未返回有效 kubeconfig",
                )

            agent_payload = {
                "enterprise_id": enterprise_id,
                "region_name": bean.get("region_name") or region_name,
                "region_alias": bean.get("region_name") or region_name,
                "kubeconfig": bean.get("kubeconfig"),
                "credential_profile": bean.get("credential_profile") or bootstrap_payload["credential_profile"],
                "service_account": bean.get("service_account") or bootstrap_payload["service_account"],
                "context_id": bean.get("context_id") or bootstrap_payload["context_id"],
            }
            region_api.bootstrap_agent_plugin_credential(enterprise_id, region_name, agent_payload, user)
            logger.info(
                "rainbond-agent kubernetes credential bootstrap succeeded enterprise_id=%s region_name=%s",
                enterprise_id,
                region_name,
            )
            return {"status": "synced", "region_name": region_name}
        except Exception as e:
            logger.warning(
                "rainbond-agent kubernetes credential bootstrap deferred enterprise_id=%s region_name=%s error=%s",
                enterprise_id,
                region_name,
                e,
            )
            return {"status": "deferred", "region_name": region_name, "message": str(e)}

    def _ensure_plugin_team(self, enterprise_id: str, region_name: str, user: Any) -> Tenants:
        """Find or create the rbd-plugins team and ensure it's initialized on the region."""
        try:
            tenant = Tenants.objects.get(namespace=PLUGIN_TEAM_NAME, enterprise_id=enterprise_id)
        except Tenants.DoesNotExist:
            from www.models.main import TenantEnterprise
            enterprise = TenantEnterprise.objects.get(enterprise_id=enterprise_id)
            tenant = team_services.create_team(user, enterprise, team_alias=PLUGIN_TEAM_ALIAS, namespace=PLUGIN_TEAM_NAME)
        # Ensure tenant is initialized on the region
        region_services.create_tenant_on_region(enterprise_id, tenant.tenant_name, region_name, PLUGIN_TEAM_NAME)
        return tenant

    def _ensure_plugin_app(self, tenant: Tenants, region_name: str, plugin_name: str, eid: str,
                           plugin_id: str) -> Optional[ServiceGroup]:
        """Find or create an app group for the plugin under the rbd-plugins team."""
        apps = group_repo.get_tenant_region_groups(tenant.tenant_id, region_name)
        for app in apps:
            if app.group_name == plugin_name:
                setattr(app, "_reused_existing_app", True)
                return app
        result = group_service.create_app(tenant, region_name, plugin_name, eid=eid, k8s_app=plugin_id)
        return group_repo.get_group_by_id(result["app_id"])

    @staticmethod
    def _find_existing_plugin_component_group(app_id: Any, app_key: str, latest_version: str) -> Optional[Any]:
        groups = list(tenant_service_group_repo.get_group_by_app_id(str(app_id)))
        matched = None
        for group in groups:
            if getattr(group, "group_key", "") == app_key:
                matched = group
        if matched is None and len(groups) == 1:
            matched = groups[0]
        if matched is not None and latest_version and getattr(matched, "group_version", "") != latest_version:
            matched.group_version = latest_version
            matched.save()
        return matched


platform_plugin_service = PlatformPluginService()
