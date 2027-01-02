# -*- coding: utf8 -*-
"""
  Created on 18/3/5.
"""
import datetime
import json
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple, cast

# enum
import requests

from console.constants import AppConstants
from console.enum.app import GovernanceModeEnum
from console.enum.component_enum import ComponentType
# exception
from console.exception.bcode import (ErrAppConfigGroupExists, ErrK8sServiceNameExists)
from console.exception.main import (AbortRequest, ErrVolumePath, MarketAppLost, RbdAppNotFound, ServiceHandleException)
from console.models.main import (AppMarket, AppUpgradeRecord, RainbondCenterApp, RainbondCenterAppVersion, RegionConfig)
from console.repositories.app import (PLATFORM_PLUGIN_DEFAULT_URL, PLATFORM_PLUGIN_MARKET_DOMAIN,
                                      PLATFORM_PLUGIN_MARKET_NAME, app_market_repo, app_tag_repo,
                                      service_source_repo)
from console.repositories.app_config import (env_var_repo, extend_repo, port_repo, volume_repo)
from console.repositories.app_version_repo import app_version_template_relation_repo
from console.repositories.base import BaseConnection
from console.repositories.group import group_repo, tenant_service_group_repo
from console.repositories.market_app_repo import (app_import_record_repo, rainbond_app_repo)
from console.repositories.plugin import plugin_repo
from console.repositories.plugin.plugin import plugin_version_repo
from console.repositories.service_repo import service_repo
from console.repositories.team_repo import team_repo
from console.services.app import app_market_service, app_service
from console.services.app_actions import app_manage_service
from console.services.app_config import (AppMntService, domain_service, port_service, probe_service, volume_service)
from console.services.app_config.app_relation_service import \
    AppServiceRelationService
from console.services.app_config.component_graph import component_graph_service
from console.services.app_config.service_monitor import service_monitor_repo
from console.services.app_config_group import app_config_group_service
from console.services.enterprise_first_deploy_service import enterprise_first_deploy_service
from console.services.group_service import group_service
from console.services.license import license_service
from console.services.market_app.app_upgrade import AppUpgrade
from console.services.delivery_upgrade_source import delivery_upgrade_source, target_team_name
from console.services.market_app.utils import apply_hostname_remap, collect_install_hostname_remap, resolve_none_placeholders
from console.services.market_app_preflight_service import market_install_preflight_service
from console.services.rbd_plugin_sync_service import rbd_plugin_sync_service
# market app
from console.services.market_app.component_group import ComponentGroup
from console.services.plugin import (app_plugin_service, plugin_config_service, plugin_service, plugin_version_service)
from console.services.region_services import region_services
from console.services.share_services import share_service
from console.services.telemetry import telemetry_service
from console.services.upgrade_services import upgrade_service
from console.services.virtual_machine import vms
from console.utils.offline import is_cloud_market_disabled
from console.utils.version import compare_version, sorted_versions
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.db.models.query import QuerySet
# www
from www.apiclient.regionapi import RegionInvokeApi
# model
from www.models.main import (TenantEnterprise, TenantEnterpriseToken, TenantServiceEnvVar, TenantServiceInfo,
                             TenantServicesPort, Users, ServiceGroup, Tenants)
from www.models.plugin import ServicePluginConfigVar
from www.tenantservice.baseservice import BaseTenantService
from www.utils.crypt import make_uuid

logger = logging.getLogger("default")
baseService = BaseTenantService()
app_relation_service = AppServiceRelationService()
region_api = RegionInvokeApi()
mnt_service = AppMntService()


class MarketAppService(object):
    @staticmethod
    def _ensure_vm_template_allowed(tenant: Tenants, region_name: str, app_template: dict) -> None:
        from console.services.app_version_service import AppVersionService
        if AppVersionService._template_has_vm_component(app_template):
            vms.ensure_vm_platform_running(tenant.enterprise_id, region_name)

    @staticmethod
    def _is_true(value: Any) -> bool:
        if isinstance(value, str):
            return value.lower() in ("true", "1", "yes", "on")
        return bool(value)

    def _get_market_install_type(self, market_app: Any, install_from_cloud: Any) -> str:
        source = getattr(market_app, "source", "") or ""
        if source:
            return source
        return "cloud" if self._is_true(install_from_cloud) else "local"

    def _track_market_app_installed(self, tenant: Any, region_name: str, app_model_version: Any,
                                    market_app: Any, install_from_cloud: Any) -> None:
        try:
            telemetry_service.track_market_app_installed(
                tenant=tenant,
                region_name=region_name,
                app_model_version=app_model_version or "",
                market_type=self._get_market_install_type(market_app, install_from_cloud),
            )
        except Exception as exc:
            logger.debug("posthog telemetry market install event failed: %s", exc)

    def preflight_install_app(self,
                              tenant: Tenants,
                              region: RegionConfig,
                              user: Users,
                              app_id: str,
                              app_model_key: str,
                              version: str,
                              market_name: str,
                              install_from_cloud: bool) -> Dict[str, Any]:
        app_template, _ = self.get_app_template(app_model_key, install_from_cloud, market_name, region, tenant, user,
                                                version)
        self._ensure_vm_template_allowed(tenant, region.region_name, app_template)
        return market_install_preflight_service.run(tenant, region, app_template, check_images=False)

    def install_app(self,
                    tenant: Tenants,
                    region: RegionConfig,
                    user: Users,
                    app_id: str,
                    app_model_key: str,
                    version: str,
                    market_name: str,
                    install_from_cloud: bool,
                    is_deploy: bool = False,
                    dry_run: bool = False,
                    return_details: bool = False,
                    attempt_id: str = "") -> Any:
        tracker = None
        app = group_repo.get_group_by_id(app_id)
        if dry_run:
            app = ServiceGroup.objects.first()
            # NOTE: dry_run-only test path; .first() may return None and is accessed
            # before the guard below — latent None-risk confined to dry_run.
            tenant = Tenants.objects.get(tenant_id=app.tenant_id)  # type: ignore[union-attr]
            app.governance_mode = "KUBERNETES_NATIVE_SERVICE"  # type: ignore[union-attr]
        if not app:
            raise AbortRequest("app not found", "应用不存在", status_code=404, error_code=404)

        app_template, market_app = self.get_app_template(app_model_key, install_from_cloud, market_name, region, tenant, user,
                                                         version)
        self._ensure_vm_template_allowed(tenant, region.region_name, app_template)
        preflight = market_install_preflight_service.run(tenant, region, app_template, check_images=False)
        if preflight.get("should_block"):
            raise AbortRequest(
                "market app preflight blocked",
                preflight.get("summary") or "当前环境不满足应用市场安装条件",
                status_code=412,
                error_code=10412,
                bean=preflight)
        if not app_template.get("goavernance_mode"):
            app_template["governance_mode"] = GovernanceModeEnum.KUBERNETES_NATIVE_SERVICE.name
        if app.governance_mode == GovernanceModeEnum.KUBERNETES_NATIVE_SERVICE.name:
            app_template["governance_mode"] = GovernanceModeEnum.KUBERNETES_NATIVE_SERVICE.name
        component_group = self._create_tenant_service_group(
            region.region_name,
            tenant.tenant_id,
            app.app_id,
            market_app.app_id,
            version,
            market_app.app_name,
            external_template=app_template if install_from_cloud else None)

        app_upgrade = AppUpgrade(
            user.enterprise_id,  # type: ignore[arg-type]  # NOTE: nullable enterprise_id model field, runtime-safe
            tenant,
            region,
            user,
            app,
            version,
            component_group,
            app_template,
            install_from_cloud,
            market_name,
            is_deploy=is_deploy)
        if is_deploy and not dry_run:
            tracker = enterprise_first_deploy_service.safe_begin_deploy_tracking(
                # NOTE: tenant.enterprise_id / user.nick_name are Optional[str] model fields
                enterprise_id=tenant.enterprise_id,  # type: ignore[arg-type]
                tenant_name=tenant.tenant_name,
                region_name=region.region_name,
                deploy_type=enterprise_first_deploy_service.DEPLOY_TYPE_APP_MARKET,
                operator=user.nick_name,  # type: ignore[arg-type]
                trigger="market_install",
                attempt_id=attempt_id,
                app_context=enterprise_first_deploy_service.build_market_app_context(
                    app, market_app, app_model_key, version, market_name, install_from_cloud, app_template),
                workload_context=enterprise_first_deploy_service.build_market_workload_context(app_template))
        try:
            if dry_run:
                app_upgrade.preinstall()
                events = []
            else:
                events = app_upgrade.install()
        except Exception as e:
            enterprise_first_deploy_service.safe_mark_failure(tracker, reason=str(e))
            raise
        new_components = app_upgrade.new_app.components() or []
        component_service_ids = [
            cpt.component.component_id for cpt in new_components
            if getattr(cpt.component, "component_id", None)
        ]
        # For single-component installs use service_alias (pod-based monitoring).
        # For multi-component installs use service_aliases so each component's pods are checked.
        component_service_alias = ""
        component_service_aliases = []
        if len(new_components) == 1:
            component_service_alias = getattr(new_components[0].component, "service_alias", "") or ""
        elif len(new_components) > 1:
            component_service_aliases = [
                a for a in (getattr(cpt.component, "service_alias", "") or "" for cpt in new_components) if a
            ]
        enterprise_first_deploy_service.safe_bind_events(
            tracker,
            self._extract_event_ids(events),
            service_ids=component_service_ids,
            service_alias=component_service_alias,
            service_aliases=component_service_aliases)
        if not dry_run:
            self._create_rbdplugin_if_needed(tenant, region, app_template, app.app_id)
            self._track_market_app_installed(tenant, region.region_name, version, market_app, install_from_cloud)
        if return_details:
            return {
                "app_name": market_app.app_name,
                "event_ids": self._extract_event_ids(events),
                "service_ids": component_service_ids,
            }
        return market_app.app_name

    def get_app_template(self, app_model_key: str, install_from_cloud: bool, market_name: str, region: RegionConfig,
                         tenant: Tenants, user: Users, version: str) -> Tuple[dict, RainbondCenterApp]:
        if install_from_cloud:
            _, market = app_market_service.get_app_market(
                tenant.enterprise_id, market_name, raise_exception=True)  # type: ignore[arg-type]
            if market_name == PLATFORM_PLUGIN_MARKET_NAME:
                market = self._resolve_platform_plugin_install_market(
                    market, cast(str, tenant.enterprise_id), region.region_name, app_model_key)
            market_app, app_version = app_market_service.cloud_app_model_to_db_model(
                market, app_model_key, version, for_install=True)
        else:
            market_app, app_version = market_app_service.get_rainbond_app_and_version(
                user.enterprise_id, app_model_key, version)  # type: ignore[arg-type]
            if app_version and app_version.region_name and app_version.region_name != region.region_name:
                raise AbortRequest(
                    msg="app version can not install to this region",
                    msg_show="该应用版本属于{}集群，无法跨集群安装，若需要跨集群，请在企业设置中配置跨集群访问的镜像仓库后重新发布。".format(app_version.region_name))
        if not market_app:
            raise AbortRequest("market app not found", "应用市场应用不存在", status_code=404, error_code=404)
        if not app_version:
            raise AbortRequest("app version not found", "应用市场应用版本不存在", status_code=404, error_code=404)
        if not install_from_cloud:
            from console.services.delivery_catalog import catalog_version_available
            if not catalog_version_available(app_model_key, version):
                raise AbortRequest("app version not listed", "此模板版本尚未上架或已取消上架", status_code=409)
        app_template = json.loads(app_version.app_template)
        app_template["update_time"] = app_version.update_time
        app_template["arch"] = app_version.arch
        return app_template, market_app

    @staticmethod
    def _resolve_platform_plugin_install_market(default_market: AppMarket, enterprise_id: str,
                                                region_name: str, app_model_key: str) -> AppMarket:
        try:
            body = license_service.get_license_status(enterprise_id, region_name)
        except Exception:
            logger.warning(
                "failed to get platform plugin license status enterprise_id=%s region_name=%s",
                enterprise_id,
                region_name,
            )
            return default_market

        if not isinstance(body, dict):
            return default_market
        bean = body.get("bean")
        if not isinstance(bean, dict) or bean.get("valid") is not True:
            return default_market
        plugin_mapping = bean.get("plugin_mapping")
        if not isinstance(plugin_mapping, dict) or app_model_key not in plugin_mapping.values():
            return default_market

        access_key = bean.get("access_key")
        if not isinstance(access_key, str) or not access_key.strip():
            raise ServiceHandleException(msg="no access_key in license", msg_show="授权信息中缺少 access_key")
        return AppMarket(
            name=PLATFORM_PLUGIN_MARKET_NAME,
            url=PLATFORM_PLUGIN_DEFAULT_URL,
            domain=PLATFORM_PLUGIN_MARKET_DOMAIN,
            access_key=access_key,
            enterprise_id=enterprise_id,
        )

    def _create_rbdplugin_if_needed(self, tenant: Tenants, region: RegionConfig, app_template: dict,
                                    app_id: Any = None) -> None:
        """Compatibility delegate for callers that still use the legacy helper."""
        rbd_plugin_sync_service.reconcile(tenant, region, app_template, app_id)

    def install_app_by_cmd(self, tenant: Tenants, region: RegionConfig, user: Users, app_id: str, app_model_key: str,
                           version: str, market_domain: str, market_id: str) -> Optional[str]:
        app = group_repo.get_group_by_id(app_id)
        if not app:
            raise AbortRequest("app not found", "应用不存在", status_code=404, error_code=404)
        app_template = self.get_app_template_cmd(app_model_key, version, market_domain, market_id)
        if app_template:
            share_app = share_service.get_app_by_key(key=app_template["group_key"])
            if not share_app:
                center_app = {
                    "app_id": app_template["group_key"],
                    "app_name": app_template["group_name"],
                    "create_team": tenant.tenant_name,
                    "source": "cmd",
                    "scope": "enterprise",
                    "pic": "",
                    "describe": "",
                    "enterprise_id": tenant.enterprise_id,
                    "details": "",
                    "arch": app_template["arch"],
                }
                self.cmd_create_center_app(**center_app)
                share_app = share_service.get_app_by_key(key=app_template["group_key"])
            # NOTE: share_app may be None (get_app_by_key returns Optional); assumed non-None on this path
            share_service.update_or_create_rainbond_center_app_version(
                tenant, region, user, share_app.app_id, version, app_template)  # type: ignore[union-attr]
            res, body = region_api.get_cluster_nodes_arch(region.region_name)
            chaos_arch = list(set(body.get("list")))  # type: ignore[union-attr,arg-type]
            template_arch = share_app.arch if share_app.arch else "amd64"  # type: ignore[union-attr]
            if template_arch not in chaos_arch and len(chaos_arch) < 2:
                raise AbortRequest("app arch does not match build node arch", "应用架构与构建节点架构不匹配", status_code=404, error_code=404)

            component_group = self._create_tenant_service_group(region.region_name, tenant.tenant_id, app.app_id,
                                                                app_template["group_key"], version, app_template["group_name"])
            app_upgrade = AppUpgrade(
                user.enterprise_id,  # type: ignore[arg-type]  # NOTE: nullable enterprise_id model field, runtime-safe
                tenant,
                region,
                user,
                app,
                version,
                component_group,
                app_template,
                False,
                "",
                is_deploy=True)
            app_upgrade.install()
            self._create_rbdplugin_if_needed(tenant, region, app_template, app.app_id)
            return app_template["group_name"]
        return None

    def get_app_template_cmd(self, app_model_key: str, version: str, market_domain: str,
                             market_id: str) -> Optional[dict]:
        url = "{0}/app-server/markets/{1}/apps/{2}/version/{3}/cmd".format(market_domain, market_id, app_model_key, version)
        res = requests.get(url)
        if res.status_code == 200:
            cmd = res.json()
            template = cmd["cmd"]
            arch = cmd["arch"]
            if template:
                temp = json.loads(template)
                temp["arch"] = arch
                return temp
        else:
            err = res.json()
            raise AbortRequest(err["msg"], status_code=400, error_code=err["code"])
        return None

    def cmd_create_center_app(self, **kwargs: Any) -> None:
        logger.info("begin create center app by cmd")
        return RainbondCenterApp(**kwargs).save()

    def install_service(self,
                        tenant: Tenants,
                        region_name: str,
                        user: Users,
                        group_id: str,
                        market_app: RainbondCenterApp,
                        market_app_version: RainbondCenterAppVersion,
                        is_deploy: bool,
                        install_from_cloud: bool,
                        market_name: Optional[str] = None,
                        skip_create_domain: bool = False) -> Tuple[Any, Any]:
        service_list = []
        service_key_dep_key_map = {}
        key_service_map = {}
        tenant_service_group = None
        app_plugin_map = {}  # 新装组件对应的安装的插件映射
        old_new_id_map = {}  # 新旧组件映射关系
        svc_key_id_map = {}  # service_key与组件映射关系
        try:
            region = region_services.get_enterprise_region_by_region_name(
                tenant.enterprise_id, region_name)  # type: ignore[arg-type]
            app_templates = json.loads(market_app_version.app_template)
            self._ensure_vm_template_allowed(tenant, region_name, app_templates)
            apps = app_templates["apps"]
            resolve_none_placeholders(apps)
            hostname_remap = collect_install_hostname_remap(tenant.tenant_id, apps)
            apply_hostname_remap(apps, hostname_remap)
            tenant_service_group = self._create_tenant_service_group(
                region_name,
                tenant.tenant_id,
                group_id,
                market_app.app_id,
                market_app_version.version,
                market_app.app_name,
                external_template=app_templates if install_from_cloud else None)
            # install plugin for tenant
            plugins = app_templates.get("plugins", [])
            if plugins:
                self.create_plugin_for_tenant(region_name, user, tenant, plugins)

            app_map = {}
            for app in apps:
                start = datetime.datetime.now()
                app_map[app.get("service_share_uuid")] = app
                app["update_time"] = market_app_version.update_time
                ts = self.__save_component_meta(
                    tenant, region, tenant_service_group, group_id, app, market_app_version,  # type: ignore[arg-type]
                    market_app.app_id, market_name, install_from_cloud, user, skip_create_domain)

                service_list.append(ts)
                old_new_id_map[app["service_id"]] = ts
                svc_key_id_map[app["service_key"]] = ts
                if app.get("service_share_uuid", None):
                    dep_apps_key = app.get("dep_service_map_list", None)
                    if dep_apps_key:
                        service_key_dep_key_map[app.get("service_share_uuid")] = dep_apps_key
                    key_service_map[app.get("service_share_uuid")] = ts
                else:
                    dep_apps_key = app.get("dep_service_map_list", None)
                    if dep_apps_key:
                        service_key_dep_key_map[ts.service_key] = dep_apps_key
                    key_service_map[ts.service_key] = ts
                app_plugin_map[ts.service_id] = app.get("service_related_plugin_config")

            # save component dep info
            self.__save_service_deps(tenant, service_key_dep_key_map, key_service_map)

            # create component to region
            logger.debug("start create component to region")
            start = datetime.datetime.now()
            new_service_list = self.__create_region_services(tenant, region, user, service_list)
            logger.debug("create component to region success, take time {}".format(datetime.datetime.now() - start))

            # config groups
            config_groups = app_templates["app_config_groups"] if app_templates.get("app_config_groups") else []
            for config_group in config_groups:
                component_ids = []
                for service_key in config_group.get("component_keys", []):
                    if not svc_key_id_map.get(service_key):
                        continue
                    component_ids.append(svc_key_id_map.get(service_key).service_id)  # type: ignore[union-attr]
                config_items = config_group.get("config_items", {})
                items = [{"item_key": key, "item_value": config_items[key]} for key in config_items]
                try:
                    app_config_group_service.create_config_group(
                        group_id, config_group["name"], items, config_group["injection_type"], True, component_ids,
                        region.region_name, tenant.tenant_name)  # type: ignore[union-attr]
                except ErrAppConfigGroupExists:
                    app_config_group_service.create_config_group(
                        group_id, config_group["name"] + "-" + make_uuid()[:4], items,
                        config_group["injection_type"], True, component_ids,
                        region.region_name, tenant.tenant_name)  # type: ignore[union-attr]

            # create plugin for component
            self.__create_service_plugins(region, tenant, service_list, app_plugin_map, old_new_id_map)  # type: ignore[arg-type]
            logger.info("create plugin for component success")
            # dependent volume
            self.__create_dep_mnt(tenant, apps, app_map, key_service_map)
            events: Any = []
            if is_deploy:
                logger.debug("start deploy all component")
                start = datetime.datetime.now()
                events = self.__deploy_services(tenant, user, new_service_list, app_templates)
                logger.debug("deploy component success, take time {}".format(datetime.datetime.now() - start))
            if not skip_create_domain:
                self._track_market_app_installed(
                    tenant, region_name, getattr(market_app_version, "version", ""), market_app, install_from_cloud)
            return tenant_service_group, events
        except Exception as e:
            logger.exception(e)
            if tenant_service_group:
                tenant_service_group_repo.delete_tenant_service_group_by_pk(tenant_service_group.ID)
            for service in service_list:
                try:
                    app_manage_service.truncate_service(tenant, service)
                except Exception as le:
                    logger.exception(le)
            if isinstance(e, ServiceHandleException):
                raise
            raise ServiceHandleException(msg="install app failure", msg_show="安装应用发生异常{}".format(e))

    def install_service_when_upgrade_app(self,
                                         tenant: Tenants,
                                         region_name: str,
                                         user: Users,
                                         group_id: str,
                                         market_app_version: RainbondCenterAppVersion,
                                         services: Any,
                                         is_deploy: bool,
                                         upgrade_group_id: str,
                                         install_from_cloud: bool = False,
                                         market_name: Optional[str] = None) -> dict:
        service_list = []
        service_key_dep_key_map = {}
        key_service_map = {}
        tenant_service_group = None
        app_plugin_map = {}  # 新装组件对应的安装的插件映射
        old_new_id_map = {}  # 新旧组件映射关系
        svc_key_id_map = {}  # service_key与组件映射关系

        for service in services:
            service_share_uuid = service.service_source_info.service_share_uuid
            if service_share_uuid:
                key_service_map[service_share_uuid] = service
            else:
                key_service_map[service.service_key] = service
        market_app_template = json.loads(market_app_version.app_template)
        app_map = {app.get('service_share_uuid'): app for app in market_app_template["apps"]}

        try:
            region = region_services.get_enterprise_region_by_region_name(
                tenant.enterprise_id, region_name)  # type: ignore[arg-type]
            apps = market_app_template["apps"]
            resolve_none_placeholders(apps)
            hostname_remap = collect_install_hostname_remap(tenant.tenant_id, apps)
            apply_hostname_remap(apps, hostname_remap)
            tenant_service_group = tenant_service_group_repo.get_component_group(upgrade_group_id)

            self.create_plugin_for_tenant(region_name, user, tenant, market_app_template.get("plugins", []))

            for app in apps:
                ts = self.__save_component_meta(
                    tenant, region, tenant_service_group, group_id, app, market_app_version,  # type: ignore[arg-type]
                    market_app_version.app_id, market_name, install_from_cloud, user)
                service_list.append(ts)
                old_new_id_map[app["service_id"]] = ts
                svc_key_id_map[app["service_key"]] = ts
                if app.get("service_share_uuid", None):
                    dep_apps_key = app.get("dep_service_map_list", None)
                    if dep_apps_key:
                        service_key_dep_key_map[app.get("service_share_uuid")] = dep_apps_key
                    key_service_map[app.get("service_share_uuid")] = ts
                else:
                    dep_apps_key = app.get("dep_service_map_list", None)
                    if dep_apps_key:
                        service_key_dep_key_map[ts.service_key] = dep_apps_key
                    key_service_map[ts.service_key] = ts
                app_plugin_map[ts.service_id] = app.get("service_related_plugin_config")

            # create new component in region
            new_service_list = self.__create_region_services(tenant, region_name, user, service_list)

            # config groups
            config_groups = market_app_template["app_config_groups"] if market_app_template.get("app_config_groups") else []
            for config_group in config_groups:
                component_ids = []
                for service_key in config_group.get("component_keys", []):
                    if not svc_key_id_map.get(service_key):
                        continue
                    component_ids.append(svc_key_id_map.get(service_key).service_id)  # type: ignore[union-attr]
                config_items = config_group.get("config_items", {})
                items = [{"item_key": key, "item_value": config_items[key]} for key in config_items]
                try:
                    app_config_group_service.create_config_group(group_id, config_group["name"], items,
                                                                 config_group["injection_type"], True, component_ids,
                                                                 region_name, tenant.tenant_name)
                except ErrAppConfigGroupExists:
                    old_cgroup = app_config_group_service.get_config_group(region_name, group_id, config_group["name"])
                    old_cgroup_service_ids = [
                        old_service["service_id"] for old_service in old_cgroup["services"]
                        if old_service["service_id"] not in component_ids
                    ]
                    old_cgroup_items = [{
                        "item_key": old_item["item_key"],
                        "item_value": old_item["item_value"]
                    } for old_item in old_cgroup["config_items"] if not config_items.get(old_item["item_key"])]

                    component_ids.extend(old_cgroup_service_ids)
                    items.extend(old_cgroup_items)

                    app_config_group_service.update_config_group(region_name, group_id, config_group["name"], items, True,
                                                                 component_ids, tenant.tenant_name)

            # open plugin for component
            for app in apps:
                service = old_new_id_map[app["service_id"]]
                plugin_component_configs = app_plugin_map[service.service_id]
                self.__create_service_pluginsv2(tenant, region_name, service, market_app_version.version, apps,
                                                plugin_component_configs)

            events: Any = {}
            if is_deploy:
                # 部署所有组件
                logger.debug("start deploy new create component")
                start = datetime.datetime.now()
                events = self.__deploy_services(tenant, user, new_service_list, market_app_template)
                logger.debug("deploy component success, take time {}".format(datetime.datetime.now() - start))
            return {
                "tenant_service_group": tenant_service_group,
                "events": events,
                "service_key_dep_key_map": service_key_dep_key_map,
                "key_service_map": key_service_map,
                "apps": apps,
                "app_map": app_map,
            }
        except Exception as e:
            logger.exception(e)
            for service in service_list:
                try:
                    app_manage_service.truncate_service(tenant, service)
                except Exception as le:
                    logger.exception(le)
            raise e

    def __save_component_meta(self, tenant: Tenants, region: RegionConfig, tenant_service_group: Any, application_id: str,
                              app: dict, market_app_version: RainbondCenterAppVersion, market_app_id: str,
                              market_name: Optional[str], install_from_cloud: bool, user: Users,
                              skip_create_domain: bool = False) -> TenantServiceInfo:
        start = datetime.datetime.now()
        app["update_time"] = market_app_version.update_time
        ts = self.__init_component_from_market_app(tenant, region.region_name, user, app, tenant_service_group.ID)
        self.__init_service_source(ts, app, market_app_id, market_app_version.version, install_from_cloud, market_name)
        group_service.add_service_to_group(tenant, region.region_name, application_id, ts.service_id)

        # handle service connect info env
        port_k8s_svc_name, outer_envs = self.__handle_service_connect_info(tenant, ts, app.get("port_map_list", []),
                                                                           app.get("service_connect_info_map_list", []))
        app["service_connect_info_map_list"] = outer_envs
        # first save env before save port
        self.__save_env(tenant, ts, app.get("service_env_map_list", []), app.get("service_connect_info_map_list", []))
        # save port
        self.__save_port(tenant, region, ts, app.get("port_map_list", []), port_k8s_svc_name, application_id, skip_create_domain)
        # save volume
        self.__save_volume(tenant, ts, app["service_volume_map_list"])

        # save component probe info
        self.__save_probe_info(tenant, ts, app.get("probes", None))

        self.__save_extend_info(ts, app["extend_method_map"])

        # component monitors
        component_monitors = app.get("component_monitors") if app.get("component_monitors") else []
        self.__create_component_monitor(tenant, ts, component_monitors)
        # component graphs
        component_graphs = app.get("component_graphs") if app.get("component_graphs") else []
        # NOTE: component_graphs/arch opaque/Optional (latent).
        component_graph_service.bulk_create(ts.service_id, component_graphs, ts.arch)  # type: ignore[arg-type]
        logger.debug("create component {0} take time {1}".format(ts.service_alias, datetime.datetime.now() - start))
        return ts

    def save_service_deps_when_upgrade_app(self, tenant: Tenants, service_key_dep_key_map: dict, key_service_map: dict,
                                           apps: Any, app_map: dict) -> None:
        # 保存依赖关系
        self.__save_service_deps(tenant, service_key_dep_key_map, key_service_map)
        # dependent volume
        self.__create_dep_mnt(tenant, apps, app_map, key_service_map)

    def save_app_config_groups_when_upgrade_app(self, region_name: str, tenant: Tenants, app_id: str,
                                                upgrade_service_infos: dict) -> None:
        if not upgrade_service_infos:
            return
        # 数据库中当前应用下的所有配置组
        old_app_config_groups = app_config_group_service.list(region_name, app_id)

        new_config_groups: Dict[str, Any] = {}  # 需要被新创建的应用配置组
        need_update_config_groups: Dict[str, Any] = {}  # 需要被更新的应用配置组
        for service_id in upgrade_service_infos:
            if not upgrade_service_infos[service_id].get("app_config_groups"):
                continue
            for app_config_group in upgrade_service_infos[service_id]["app_config_groups"]["add"]:
                if not old_app_config_groups.get(app_config_group["name"]):
                    # 如果应用配置组不在数据库中，但是已存在于待创建配置组中，则只追加生效组件ID
                    if new_config_groups.get(app_config_group["name"]):
                        new_config_groups[app_config_group["name"]]["component_ids"].append(service_id)
                        continue
                    # 如果应用配置组不在数据库也不在待创建的配置组中，则将其加入待创建配置组
                    new_config_groups.update({app_config_group["name"]: app_config_group})
                    continue
                need_update_config_groups.update({app_config_group["name"]: app_config_group})

        # 创建新的应用配置组
        if new_config_groups:
            for new_cgroup_name in new_config_groups:
                config_items = new_config_groups[new_cgroup_name]["config_items"]
                items = [{"item_key": key, "item_value": config_items[key]} for key in config_items]
                app_config_group_service.create_config_group(
                    app_id, new_cgroup_name, items, new_config_groups[new_cgroup_name]["injection_type"], True,
                    new_config_groups[new_cgroup_name]["component_ids"], region_name, tenant.tenant_name)
        # 更新已有应用配置组
        if need_update_config_groups:
            for update_cgroup_name in need_update_config_groups:
                config_items = need_update_config_groups[update_cgroup_name]["config_items"]
                new_service_ids = need_update_config_groups[update_cgroup_name]["component_ids"]
                # 获取原有配置组的配置项和生效组件
                old_cgroup = app_config_group_service.get_config_group(region_name, app_id, update_cgroup_name)
                old_cgroup_service_ids = [
                    old_service["service_id"] for old_service in old_cgroup["services"]
                    if old_service["service_id"] not in new_service_ids
                ]
                old_cgroup_items = [{
                    "item_key": old_item["item_key"],
                    "item_value": old_item["item_value"]
                } for old_item in old_cgroup["config_items"] if not config_items.get(old_item["item_key"])]

                # 将需要升级的生效组件ID与原有配置组生效组件ID连接起来，构成更新配置组需要的组件ID列表
                new_service_ids.extend(old_cgroup_service_ids)
                # 将需要升级的配置项与原有配置组配置项连接起来，构成更新配置组需要的配置项列表
                new_items = [{"item_key": key, "item_value": config_items[key]} for key in config_items]
                new_items.extend(old_cgroup_items)
                app_config_group_service.update_config_group(region_name, app_id, update_cgroup_name, new_items, True,
                                                             new_service_ids, tenant.tenant_name)

    def __create_dep_mnt(self, tenant: Tenants, apps: Any, app_map: dict, key_service_map: dict) -> None:
        for app in apps:
            # dependent volume
            dep_mnts = app.get("mnt_relation_list", None)
            service = key_service_map.get(app.get("service_share_uuid"))
            if dep_mnts:
                for item in dep_mnts:
                    dep_service = key_service_map.get(item["service_share_uuid"])
                    if not dep_service:
                        logger.info("Service share uuid: {}; dependent service not found".format(item["service_share_uuid"]))
                        continue
                    dep_app = app_map.get(item["service_share_uuid"])
                    if not dep_app:
                        logger.debug("Service share uuid: {}; ; app not found".format(item["service_share_uuid"]))
                        continue
                    volume_list = dep_app.get("service_volume_map_list")
                    if volume_list:
                        for volume in volume_list:
                            if volume["volume_name"] == item["mnt_name"]:
                                dep_volume = volume_repo.get_by_sid_name(dep_service.service_id, item["mnt_name"])
                                if dep_volume:
                                    mnt_service.add_service_mnt_relation(tenant, service, item["mnt_dir"], dep_volume)

    def __create_service_plugins(self, region: RegionConfig, tenant: Tenants, service_list: Any, app_plugin_map: dict,
                                 old_new_id_map: dict) -> None:
        try:
            # NOTE: RegionConfig vs region-name str (latent, backlog).
            plugin_version_service.update_plugin_build_status(region, tenant)  # type: ignore[arg-type]

            for service in service_list:
                plugins = app_plugin_map.get(service.service_id)
                if plugins:
                    for plugin_config in plugins:
                        plugin_key = plugin_config["plugin_key"]
                        p = plugin_repo.get_plugin_by_origin_share_id(tenant.tenant_id, plugin_key)
                        plugin_id = p[0].plugin_id
                        service_plugin_config_vars = plugin_config["attr"]
                        plugin_version = plugin_version_service.get_newest_plugin_version(tenant.tenant_id, plugin_id)
                        build_version = plugin_version.build_version  # type: ignore[union-attr]

                        self.__save_service_config_values(service, plugin_id, build_version, service_plugin_config_vars,
                                                          old_new_id_map)

                        # 2.从console数据库取数据生成region数据
                        region_config = app_plugin_service.get_region_config_from_db(service, plugin_id, build_version)

                        data = dict()
                        data["plugin_id"] = plugin_id
                        data["switch"] = True
                        data["version_id"] = build_version
                        data.update(region_config)
                        app_plugin_service.create_service_plugin_relation(tenant.tenant_id, service.service_id, plugin_id,
                                                                          build_version)

                        region_api.install_service_plugin(service.service_region, tenant.tenant_name, service.service_alias,
                                                          data)

        except Exception as e:
            logger.exception(e)

    def __create_service_pluginsv2(self, tenant: Tenants, region_name: str, service: TenantServiceInfo, version: str,
                                   components: Any, plugins: Any) -> None:
        try:
            app_plugin_service.create_plugin_4marketsvc(region_name, tenant, service, version, components, plugins)
        except ServiceHandleException as e:
            logger.warning("plugin data: {0}; failed to create plugin: {1}".format(plugins, e.msg))

    def __save_service_config_values(self, service: TenantServiceInfo, plugin_id: str, build_version: str,
                                     service_plugin_config_vars: Any, old_new_id_map: dict) -> None:
        config_list = []

        for config in service_plugin_config_vars:
            dest_service_id, dest_service_alias = "", ""
            if config["service_meta_type"] == "downstream_port":
                ts = old_new_id_map[config["dest_service_id"]]
                if ts:
                    dest_service_id, dest_service_alias = ts.service_id, ts.service_alias
            config_list.append(
                ServicePluginConfigVar(
                    service_id=service.service_id,
                    plugin_id=plugin_id,
                    build_version=build_version,
                    service_meta_type=config["service_meta_type"],
                    injection=config["injection"],
                    dest_service_id=dest_service_id,
                    dest_service_alias=dest_service_alias,
                    container_port=config["container_port"],
                    attrs=config["attrs"],
                    protocol=config["protocol"]))
        ServicePluginConfigVar.objects.bulk_create(config_list)  # type: ignore[attr-defined]

    def create_plugin_for_tenant(self, region_name: str, user: Users, tenant: Tenants, plugins: Any) -> None:
        for plugin in plugins:
            # check plugin whether to install.
            tenant_plugin = plugin_repo.get_plugin_by_origin_share_id(tenant.tenant_id, plugin["plugin_key"])
            if not tenant_plugin:
                try:
                    logger.info("start install plugin {} for tenant {}".format(plugin["plugin_key"], tenant.tenant_id))
                    status, msg = self.__install_plugin(region_name, user, tenant, plugin)
                    if status != 200:
                        raise ServiceHandleException(
                            msg="install plugin failure {}".format(msg), msg_show="创建插件失败", status_code=status)
                except Exception as e:
                    logger.exception(e)
                    raise ServiceHandleException(msg="install plugin failure", msg_show="创建插件失败", status_code=500)
            else:
                logger.debug("plugin {} is exist in tenant {}".format(plugin["plugin_key"], tenant.tenant_id))

    def __install_plugin(self, region_name: str, user: Users, tenant: Tenants,
                         plugin_template: dict) -> Tuple[int, str]:
        image = None
        image_tag = None
        if plugin_template["share_image"]:
            image_and_tag = plugin_template["share_image"].rsplit(":", 1)
            if len(image_and_tag) > 1:
                image = image_and_tag[0]
                image_tag = image_and_tag[1]
            else:
                image = image_and_tag[0]
                image_tag = "latest"

        plugin_params = {
            "tenant_id": tenant.tenant_id,
            "region": region_name,
            "create_user": user.user_id,
            "desc": plugin_template["desc"],
            "plugin_alias": plugin_template["plugin_alias"],
            "category": plugin_template["category"],
            "build_source": "image",
            "image": image,
            "code_repo": plugin_template["code_repo"],
            "username": plugin_template["plugin_image"]["hub_user"],
            "password": plugin_template["plugin_image"]["hub_password"]
        }
        status, msg, plugin_base_info = plugin_service.create_tenant_plugin(plugin_params)
        if status != 200:
            return status, msg

        # NOTE: plugin_base_info Optional after create_tenant_plugin (latent).
        plugin_base_info.origin = 'local_market'  # type: ignore[union-attr]
        plugin_base_info.origin_share_id = plugin_template.get("plugin_key")  # type: ignore[union-attr]
        plugin_base_info.save()  # type: ignore[union-attr]

        build_version = plugin_template.get('build_version')
        min_memory = plugin_template.get('min_memory', 128)

        plugin_build_version = plugin_version_service.create_build_version(
            region_name,
            plugin_base_info.plugin_id,  # type: ignore[union-attr]
            tenant.tenant_id,
            user.user_id,  # type: ignore[arg-type]
            "",
            "unbuild",
            min_memory,
            image_tag=image_tag,  # type: ignore[arg-type]
            code_version="",
            build_version=build_version)

        share_config_groups = plugin_template.get('config_groups', [])

        plugin_config_service.create_config_groups(
            plugin_base_info.plugin_id, build_version, share_config_groups)  # type: ignore[union-attr, arg-type]

        event_id = make_uuid()
        plugin_build_version.event_id = event_id
        plugin_build_version.plugin_version_status = "fixed"

        plugin_service.create_region_plugin(region_name, tenant, plugin_base_info, image_tag=image_tag)  # type: ignore[arg-type]

        ret = plugin_service.build_plugin(
            region_name, plugin_base_info, plugin_build_version, user, tenant, event_id,  # type: ignore[arg-type]
            plugin_template.get("plugin_image", None))
        plugin_build_version.build_status = ret.get('bean').get('status')
        plugin_build_version.save()
        return 200, "success"

    def _create_tenant_service_group(self, region_name: str, tenant_id: str, group_id: str, app_key: str,
                                     app_version: str, app_name: str,
                                     external_template: Optional[dict] = None) -> Any:
        group_name = self.__generator_group_name("gr")
        params = {
            "tenant_id": tenant_id,
            "group_name": group_name,
            "group_alias": app_name,
            "group_key": app_key,
            "group_version": app_version,
            "region_name": region_name,
            "service_group_id": 0 if group_id == -1 else group_id
        }
        from console.services.cleanup_retirement import lock_template_use, RetirementConflict
        from console.services.cleanup_coordination import CoordinationUnavailable
        try:
            with lock_template_use(
                    app_key,
                    app_version,
                    region_name,
                    Tenants.objects.get(tenant_id=tenant_id).tenant_name,
                    external_template=external_template):
                return tenant_service_group_repo.create_tenant_service_group(**params)
        except CoordinationUnavailable:
            raise ServiceHandleException("cleanup coordination unavailable", "仓库清理协调未就绪或存在冲突，请稍后重试", status_code=409)
        except RetirementConflict:
            raise ServiceHandleException("template retired", "模板版本已变化或退役，请刷新后重试", status_code=409)

    def __generator_group_name(self, group_name: str) -> str:
        return '_'.join([group_name, make_uuid()[-4:]])

    def __create_region_services(self, tenant: Tenants, region_name: Any, user: Users, service_list: Any) -> list:
        new_service_list = []
        for service in service_list:
            # create component in region
            new_service = app_service.create_region_service(tenant, service, user.nick_name)  # type: ignore[arg-type]
            new_service_list.append(new_service)
        return new_service_list

    def __deploy_services(self, tenant: Tenants, user: Users, service_list: Any,
                          app_templates: dict) -> Optional[dict]:
        try:
            body: Any = dict()
            code, data = app_manage_service.deploy_services_info(
                body, service_list, tenant, user, oauth_instance=None, template_apps=app_templates, upgrade=False)
            data['operator'] = user.nick_name
            if code == 200:
                # 获取数据中心信息
                one_service = service_list[0]
                region_name = one_service.service_region
                try:
                    _, body = region_api.batch_operation_service(region_name, tenant.tenant_name, data)
                    result = body["bean"]["batch_result"]
                    events = {item.event_id: item.service_id for item in result}
                    return events
                except region_api.CallApiError as e:
                    logger.debug(data)
                    logger.exception(e)
                    return {}
        except Exception as e:
            logger.exception("batch deploy service error {0}".format(e))
            return {}
        return None

    def __save_service_deps(self, tenant: Tenants, service_key_dep_key_map: dict, key_service_map: dict) -> None:
        if service_key_dep_key_map:
            for service_key in list(service_key_dep_key_map.keys()):
                ts = key_service_map[service_key]
                dep_keys = service_key_dep_key_map[service_key]
                for dep_key in dep_keys:
                    if dep_key["dep_service_key"] in key_service_map:
                        dep_service = key_service_map[dep_key["dep_service_key"]]
                        code, msg, d = app_relation_service.add_service_dependency(tenant, ts, dep_service.service_id, True)
                        if code != 200:
                            logger.error("save component dependency relation error {0}".format(msg))

    def __handle_service_connect_info(self, tenant: Tenants, service: TenantServiceInfo, ports: Any,
                                      outer_envs: Any) -> Tuple[dict, list]:
        if not ports:
            return {}, []
        from console.services.market_app.port_utils import normalize_template_port_service_flags

        ports = [normalize_template_port_service_flags(port, default_inner_service=False) for port in ports]
        port_k8s_svc_name = dict()
        envs = {oe.get("attr_name", "None"): oe for oe in outer_envs}
        app = group_repo.get_by_service_id(tenant.tenant_id, service.service_id)
        for port in ports:
            # Process the k8s_service_name of each port
            component_port = port["container_port"]
            k8s_service_name = cast(str, port.get("k8s_service_name") or service.service_alias)
            k8s_service_name = self.__handle_k8s_service_name(tenant, service, k8s_service_name, component_port)
            # Use component ID and port number as unique identification
            port_k8s_svc_name["{}:{}".format(service.service_id, component_port)] = k8s_service_name
            if not port.get("is_inner_service", False):
                continue
            port_alias = port["port_alias"] if port.get("port_alias") else service.service_alias.upper() + str(
                port["container_port"])
            env_prefix = port_alias.upper()
            host_value = k8s_service_name \
                if app.governance_mode != GovernanceModeEnum.BUILD_IN_SERVICE_MESH.name else "127.0.0.1"
            if envs.get(env_prefix + "_HOST"):
                envs[env_prefix + "_HOST"]["attr_value"] = host_value
            else:
                outer_envs.append({
                    "name": "连接信息",
                    "attr_name": env_prefix + "_HOST",
                    "is_change": True,
                    "attr_value": host_value
                })
            if envs.get(env_prefix + "_PORT"):
                envs[env_prefix + "_PORT"]["attr_value"] = component_port
            else:
                outer_envs.append({
                    "name": "端口",
                    "attr_name": env_prefix + "_PORT",
                    "is_change": True,
                    "attr_value": component_port
                })
        return port_k8s_svc_name, outer_envs

    def __save_env(self, tenant: Tenants, service: TenantServiceInfo, inner_envs: Any, outer_envs: Any) -> None:
        if not inner_envs and not outer_envs:
            return
        envs = []
        if inner_envs is None:
            inner_envs = []
        if outer_envs is None:
            outer_envs = []
        for env in inner_envs:
            if env.get("attr_name"):
                envs.append(
                    TenantServiceEnvVar(
                        tenant_id=tenant.tenant_id,
                        service_id=service.service_id,
                        container_port=0,
                        name=env.get("name"),
                        attr_name=env.get("attr_name"),
                        attr_value=env.get("attr_value"),
                        is_change=env.get("is_change", True),
                        scope="inner"))
        for env in outer_envs:
            if env.get("attr_name"):
                container_port = env.get("container_port", 0)
                attr_val = env.get("attr_value")
                # attr_value may be non-string (e.g. an int port for auto-generated
                # _PORT connection envs), so guard before string ops.
                if isinstance(attr_val, str) and (
                        attr_val == "**None**" or (attr_val.startswith("**None:") and attr_val.endswith("**"))):
                    env["attr_value"] = make_uuid()[:8]
                envs.append(
                    TenantServiceEnvVar(
                        tenant_id=tenant.tenant_id,
                        service_id=service.service_id,
                        container_port=container_port,
                        name=env.get("name"),
                        attr_name=env.get("attr_name"),
                        attr_value=env.get("attr_value"),
                        is_change=env.get("is_change", True),
                        scope="outer"))
        if len(envs) > 0:
            env_var_repo.bulk_create_component_env(envs)

    def __handle_k8s_service_name(self, tenant: Tenants, service: TenantServiceInfo, k8s_service_name: str,
                                  component_port: Any) -> str:
        try:
            port_service.check_k8s_service_name(tenant.tenant_id, k8s_service_name)
        except ErrK8sServiceNameExists:
            k8s_service_name = k8s_service_name + "-" + make_uuid()[:4]
        except AbortRequest:
            k8s_service_name = service.service_alias + "-" + str(component_port)
        return k8s_service_name

    def __save_port(self, tenant: Tenants, region: RegionConfig, service: TenantServiceInfo, ports: Any,
                    port_k8s_svc_name: dict, app_id: str, skip_create_domain: bool = False) -> None:
        if not ports:
            return
        from console.services.market_app.port_utils import normalize_template_port_service_flags

        ports = [normalize_template_port_service_flags(port, default_inner_service=False) for port in ports]
        create_ports = []
        for port in ports:
            component_port = port["container_port"]
            port_map_key = "{}:{}".format(service.service_id, component_port)
            k8s_service_name = port_k8s_svc_name.get(
                port_map_key, port.get("k8s_service_name", service.service_alias)
            )

            t_port = TenantServicesPort(
                tenant_id=tenant.tenant_id,
                service_id=service.service_id,
                container_port=int(component_port),
                mapping_port=int(component_port),
                lb_mapping_port=0,
                protocol=port.get("protocol", "tcp"),
                port_alias=port.get("port_alias", ""),
                is_inner_service=port.get("is_inner_service", False),
                is_outer_service=port.get("is_outer_service", False),
                k8s_service_name=k8s_service_name,
            )
            create_ports.append(t_port)
        if len(create_ports) > 0:
            port_repo.bulk_create(create_ports)
        # TCP gateway rules look up their component port, so persist ports first.
        for port in create_ports:
            if port.is_outer_service and not skip_create_domain:
                domain_service.create_default_gateway_rule(tenant, region, service, port, app_id)

    def __save_volume(self, tenant: Tenants, service: TenantServiceInfo,
                      volumes: Any) -> Optional[Tuple[int, str]]:
        if not volumes:
            return 200, "success"
        for volume in volumes:
            try:
                if "file_content" in list(volume.keys()) and volume["file_content"] != "":
                    volume_service.add_service_volume(tenant, service, volume["volume_path"], volume["volume_type"],
                                                      volume["volume_name"], volume["file_content"])
                else:
                    original_volume_type = volume["volume_type"]
                    volume["volume_type"], settings = volume_service.resolve_market_restore_volume_settings(
                        tenant, service, volume)
                    if settings["changed"]:
                        logger.debug('volume type changed from {0} to {1}'.format(original_volume_type,
                                                                                  volume["volume_type"]))
                    volume_service.add_service_volume(tenant, service, volume["volume_path"], volume["volume_type"],
                                                      volume["volume_name"], None, settings)
            except ErrVolumePath:
                logger.warning("Volume {0} Path {1} error".format(volume["volume_name"], volume["volume_path"]))
        return None

    def __save_extend_info(self, service: TenantServiceInfo, extend_info: dict) -> Optional[Tuple[int, str]]:
        if not extend_info:
            return 200, "success"
        if len(service.version) > 255:
            service.version = service.version[:255]
        params = {
            "service_key": service.service_key,
            "app_version": service.version,
            "min_node": extend_info.get("min_node", 1),
            "max_node": extend_info.get("max_node", 1),
            "step_node": extend_info.get("step_node", 1),
            "min_memory": extend_info.get("min_memory", 64),
            "max_memory": extend_info.get("max_memory", 65536),
            "step_memory": extend_info.get("step_memory", 64),
            "is_restart": extend_info.get("is_restart", 0)
        }
        extend_repo.create_extend_method(**params)
        return None

    def __save_probe_info(self, tenant: Tenants, service: TenantServiceInfo, probes: Any) -> None:
        if not probes or len(probes) == 0:
            return
        for probe in probes:
            probe_service.add_service_probe(tenant, service, probe)

    def __create_component_monitor(self, tenant: Tenants, service: TenantServiceInfo, monitors: Any) -> None:
        if not monitors or len(monitors) == 0:
            return
        service_monitor_repo.bulk_create_component_service_monitors(tenant, service, monitors)

    def __init_component_from_market_app(self, tenant: Tenants, region_name: str, user: Users, app: dict,
                                         tenant_service_group_id: Any) -> TenantServiceInfo:
        """
        初始化应用市场创建的应用默认数据
        """
        tenant_service = TenantServiceInfo()
        tenant_service.tenant_id = tenant.tenant_id
        tenant_service.service_id = make_uuid()
        tenant_service.service_cname = app.get("service_cname", "default-name")
        tenant_service.service_alias = "gr" + tenant_service.service_id[-6:]
        tenant_service.creater = user.pk
        tenant_service.image = app.get("share_image", app["image"])
        tenant_service.cmd = app.get("cmd", "")
        tenant_service.service_region = region_name
        tenant_service.service_key = app.get("service_key")  # type: ignore[assignment]
        tenant_service.desc = "install from market app"
        tenant_service.category = "app_publish"
        tenant_service.setting = ""
        # handle service type
        extend_method = app["extend_method"]
        if extend_method:
            if extend_method == "state":
                tenant_service.extend_method = ComponentType.state_multiple.value
            elif extend_method == "stateless":
                tenant_service.extend_method = ComponentType.stateless_multiple.value
            else:
                tenant_service.extend_method = extend_method

        extend_info = app.get("extend_method_map", {})
        tenant_service.min_node = extend_info.get("min_node", 1)
        init_memory = extend_info.get("init_memory")
        app_memory = app.get("memory")
        min_memory = extend_info.get("min_memory")
        if init_memory is not None:
            tenant_service.min_memory = init_memory
        elif app_memory is not None:
            tenant_service.min_memory = app_memory
        elif min_memory is not None:
            tenant_service.min_memory = min_memory
        else:
            tenant_service.min_memory = 512
        container_cpu = extend_info.get("container_cpu")
        app_cpu = app.get("cpu")
        if container_cpu is not None:
            tenant_service.min_cpu = container_cpu
        elif app_cpu is not None:
            tenant_service.min_cpu = app_cpu
        else:
            tenant_service.min_cpu = baseService.calculate_service_cpu(region_name, tenant_service.min_memory)
        tenant_service.version = app.get("version")  # type: ignore[assignment]
        if app.get("service_image", None) and app.get("service_image", {}).get("namespace"):
            tenant_service.namespace = app.get("service_image", {}).get("namespace")
        else:
            tenant_service.namespace = "default"
        tenant_service.update_version = 1
        tenant_service.port_type = "multi_outer"
        tenant_service.create_time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        tenant_service.deploy_version = app.get("deploy_version")
        tenant_service.git_project_id = 0
        is_vm_component = app.get("vm") or app.get("extend_method") == "vm" or app.get("service_source") == "vm_run"
        tenant_service.service_type = "vm" if is_vm_component else "application"
        tenant_service.total_memory = tenant_service.min_node * tenant_service.min_memory
        tenant_service.volume_mount_path = ""
        tenant_service.host_path = ""
        tenant_service.inner_port = 0
        tenant_service.env = ","
        tenant_service.code_from = ""
        tenant_service.language = ""
        tenant_service.service_source = AppConstants.MARKET
        tenant_service.create_status = "creating"
        tenant_service.tenant_service_group_id = tenant_service_group_id
        tenant_service.save()
        return tenant_service

    def __init_service_source(self, ts: TenantServiceInfo, component: dict, app_id: str, version: str,
                              install_from_cloud: bool = False, market_name: Optional[str] = None) -> Any:
        slug = component.get("service_slug", None)
        extend_info = {}
        if slug:
            extend_info = slug
            extend_info["slug_path"] = component.get("share_slug_path", "")
        else:
            extend_info = component.get("service_image")  # type: ignore[assignment]
        extend_info["source_deploy_version"] = component.get("deploy_version")
        extend_info["source_service_share_uuid"] = component.get("service_share_uuid") if component.get(
            "service_share_uuid", None) else component.get("service_key", "")
        if "update_time" in component:
            if isinstance(component["update_time"], datetime.datetime):
                extend_info["update_time"] = component["update_time"].strftime('%Y-%m-%d %H:%M:%S')
            elif isinstance(component["update_time"], str):
                extend_info["update_time"] = component["update_time"]
        if install_from_cloud:
            extend_info["install_from_cloud"] = True
            extend_info["market"] = "default"
            extend_info["market_name"] = market_name
        service_source_params = {
            "team_id":
            ts.tenant_id,
            "service_id":
            ts.service_id,
            "user_name":
            "",
            "password":
            "",
            "extend_info":
            json.dumps(extend_info),
            "group_key":
            app_id,
            "version":
            version,
            "service_share_uuid":
            component.get("service_share_uuid") if component.get("service_share_uuid", None) else component.get("service_key")
        }
        service_source_repo.create_service_source(**service_source_params)

    def get_visiable_apps(self,
                          scope: str,
                          app_name: str,
                          is_complete: bool = True,
                          page: int = 1,
                          page_size: int = 10,
                          need_install: str = "",
                          arch: str = "",
                          tenant_name: str = "",
                          is_plugin: Any = None) -> Tuple[Any, Any, list]:
        teams = []
        if (scope == "team" or scope == "") and tenant_name:
            teams = [tenant_name]
        apps, count = rainbond_app_repo.get_rainbond_ceneter_app_by(scope, app_name, teams, page, page_size,
                                                                    need_install, arch, is_plugin)
        if not apps:
            return [], count, []
        for app in apps:
            app.arch = str.split(app.arch, ",")  # type: ignore[assignment]
        app_ids = [app.app_id for app in apps]
        self._patch_rainbond_app_versions(apps, is_complete, app_ids)
        return apps, count, app_ids

    # patch rainbond app tag
    def _patch_rainbond_app_tag(self, eid: str, apps: Any) -> None:
        app_ids = [app.app_id for app in apps]
        tags = app_tag_repo.get_multi_apps_tags(eid, app_ids)
        if not tags:
            return
        app_with_tags: Dict[Any, list] = dict()
        for tag in tags:
            if not app_with_tags.get(tag.app_id):
                app_with_tags[tag.app_id] = []
            app_with_tags[tag.app_id].append({"tag_id": tag.ID, "name": tag.name})

        for app in apps:
            app.tags = app_with_tags.get(app.app_id)

    def _get_rainbond_app_min_memory(self, apps_model_versions: Any) -> dict:
        apps_min_memory = dict()
        for app_model_version in apps_model_versions:
            min_memory = 0
            try:
                app_temp = json.loads(app_model_version.app_template)
                apps = list()
                if app_temp.get("apps", []):
                    apps = app_temp.get("apps", [])
                for app in apps:
                    if app.get("extend_method_map"):
                        try:
                            if app.get("extend_method_map").get("init_memory"):
                                min_memory += int(app.get("extend_method_map").get("init_memory"))
                            else:
                                min_memory += int(app.get("extend_method_map").get("min_memory"))
                        except Exception:
                            pass
                apps_min_memory[app_model_version.app_id] = min_memory
            except ValueError:
                pass
            if min_memory <= apps_min_memory.get(app_model_version.app_id, 0):
                apps_min_memory[app_model_version.app_id] = min_memory
        return apps_min_memory

    # patch rainbond app versions
    def _patch_rainbond_app_versions(self, apps: Any, is_complete: bool, app_ids: list) -> None:
        versions: Any = rainbond_app_repo.get_rainbond_app_version_by_app_ids(app_ids, is_complete)
        if not versions:
            for app in apps:
                app.versions_info = list()

        app_with_versions: Dict[Any, dict] = dict()
        # Save the version numbers of release and normal versions for sorting
        app_release_ver_nums: Dict[Any, list] = dict()
        app_not_release_ver_nums: Dict[Any, list] = dict()
        for version in versions:
            if not app_with_versions.get(version.app_id):
                app_with_versions[version.app_id] = dict()
                app_release_ver_nums[version.app_id] = []
                app_not_release_ver_nums[version.app_id] = []
            # 提取所有 memory 的值（确保是独立字段，避免匹配 memory 这种字段名的一部分）
            memory_list = re.findall(r'"memory"\s*:\s*(\d+)', version.app_template)
            # 提取所有 container_cpu 的值
            cpu_list = re.findall(r'"container_cpu"\s*:\s*(\d+)', version.app_template)

            # 转换为整数并求和
            total_memory = sum(int(m) for m in memory_list)
            total_cpu = sum(int(c) for c in cpu_list)
            version_info = {
                "is_complete": version.is_complete,
                "version": version.version,
                "version_alias": version.version_alias,
                "dev_status": version.dev_status,
                "arch": version.arch if version.arch else "amd64",
                "cpu": total_cpu,
                "memory": total_memory
            }
            # If the versions are the same, take the last version information
            app_with_versions[version.app_id][version_info["version"]] = version_info
            if version_info["version"] in app_release_ver_nums[version.app_id]:
                app_release_ver_nums[version.app_id].remove(version_info["version"])
            if version_info["version"] in app_not_release_ver_nums[version.app_id]:
                app_not_release_ver_nums[version.app_id].remove(version_info["version"])
            if version_info["dev_status"] == "release":
                app_release_ver_nums[version.app_id].append(version_info["version"])
                continue
            app_not_release_ver_nums[version.app_id].append(version_info["version"])

        apps_min_memory = self._get_rainbond_app_min_memory(versions)
        for app in apps:
            app.dev_status = ""
            app.versions_info = []
            app.min_memory = apps_min_memory.get(app.app_id, 0)
            if len(app_with_versions.get(app.app_id, {})) == 0:
                continue

            versions = []
            # sort rainbond app versions by version
            release_ver_nums = app_release_ver_nums.get(app.app_id, [])
            not_release_ver_nums = app_not_release_ver_nums.get(app.app_id, [])
            # If there is a version to release, set the application to release state
            if len(release_ver_nums) > 0:
                app.dev_status = "release"
                release_ver_nums = sorted_versions(release_ver_nums)
            if len(not_release_ver_nums) > 0:
                not_release_ver_nums = sorted_versions(not_release_ver_nums)
            # Obtain version information according to the sorted version number and construct the returned data
            release_ver_nums.extend(not_release_ver_nums)
            for ver_num in release_ver_nums:
                versions.append(app_with_versions[app.app_id][ver_num])
            app.versions_info = versions

    def get_visiable_apps_v2(self, tenant: Tenants, scope: str, app_name: str, dev_status: str, page: int,
                             page_size: int) -> Any:
        params: List[Any] = [tenant.enterprise_id]
        where = "WHERE A.is_complete = 1 AND A.enterprise_id IN ('public', %s)"
        if scope:
            if scope == "team":
                where += " AND A.share_team = %s"
                params.append(tenant.tenant_name)
            else:
                where += " AND A.scope = %s"
                params.append(scope)
        else:
            where += " AND (A.share_team = %s OR A.scope IN ('goodrain', 'enterprise'))"
            params.append(tenant.tenant_name)
        if app_name:
            where += " AND A.group_name LIKE %s"
            params.append("{0}%".format(app_name))
        if dev_status:
            where += " AND A.dev_status = %s"
            params.append(dev_status)

        limit = ""
        if page is not None and page_size is not None:
            offset = max((int(page) - 1) * int(page_size), 0)
            limit = " LIMIT %s OFFSET %s"
            params.extend([int(page_size), offset])

        sql = """
            SELECT A.*
            FROM rainbond_center_app A
            {where}
            GROUP BY A.group_key, A.version
            ORDER BY A.create_time DESC
            {limit}
        """.format(where=where, limit=limit)
        conn = BaseConnection()
        result = conn.query(sql, params)
        if not result:
            return result

        group_keys = list({row["group_key"] for row in result if row.get("group_key") is not None})
        tags_by_pair: Dict[Tuple[Any, Any], List[Dict[str, Any]]] = {}
        if group_keys:
            placeholders = ", ".join(["%s"] * len(group_keys))
            tag_sql = """
                SELECT B.group_key, B.enterprise_id, C.ID AS tag_id, C.name
                FROM rainbond_center_app_tag_relation B
                INNER JOIN rainbond_center_app_tag C ON B.tag_id = C.ID
                WHERE B.group_key IN ({0})
            """.format(placeholders)
            for tag_row in conn.query(tag_sql, group_keys):
                pair = (tag_row["group_key"], tag_row["enterprise_id"])
                tags_by_pair.setdefault(pair, []).append({
                    "tag_id": str(tag_row["tag_id"]),
                    "name": tag_row["name"],
                })
        for row in result:
            tags = tags_by_pair.get((row.get("group_key"), row.get("enterprise_id")), [])
            row["tags"] = json.dumps(tags) if tags else None
        return result

    def get_current_team_shared_apps(self, enterprise_id: str, current_team_name: str) -> QuerySet:
        return rainbond_app_repo.get_current_enter_visable_apps(  # type: ignore[attr-defined]
            enterprise_id).filter(share_team=current_team_name)

    def get_current_enterprise_shared_apps(self, enterprise_id: str) -> QuerySet:
        tenants = team_repo.get_teams_by_enterprise_id(enterprise_id)
        tenant_names = [t.tenant_name for t in tenants]
        # 获取企业分享的应用，并且排除返回在团队内的
        return rainbond_app_repo.get_current_enter_visable_apps(  # type: ignore[attr-defined]
            enterprise_id).filter(share_team__in=tenant_names).exclude(scope="team")

    def get_public_market_shared_apps(self, enterprise_id: str) -> QuerySet:
        return rainbond_app_repo.get_current_enter_visable_apps(  # type: ignore[attr-defined]
            enterprise_id).filter(scope="goodrain")

    def get_team_visiable_apps(self, tenant: Tenants) -> QuerySet:
        tenants = team_repo.get_teams_by_enterprise_id(tenant.enterprise_id)  # type: ignore[arg-type]
        tenant_names = [t.tenant_name for t in tenants]
        public_apps = Q(scope="goodrain")
        enterprise_apps = Q(share_team__in=tenant_names, scope="enterprise")
        team_apps = Q(share_team=tenant.tenant_name, scope="team")

        return rainbond_app_repo.get_current_enter_visable_apps(  # type: ignore[attr-defined]
            tenant.enterprise_id).filter(public_apps | enterprise_apps | team_apps)

    def get_rain_bond_app_by_pk(self, pk: str) -> Tuple[int, Optional[RainbondCenterApp]]:
        app = rainbond_app_repo.get_rainbond_app_by_id(pk)  # type: ignore[attr-defined]
        if not app:
            return 404, None
        return 200, app

    def check_market_service_info(self, tenant: Tenants, service: TenantServiceInfo) -> None:
        app_not_found = MarketAppLost("当前云市应用已删除")
        service_source = service_source_repo.get_service_source(tenant.tenant_id, service.service_id)
        if not service_source:
            logger.info("app has been delete on market:{0}".format(service.service_cname))
            raise app_not_found
        extend_info_str = service_source.extend_info
        extend_info = json.loads(extend_info_str) if extend_info_str else {}
        if not extend_info.get("install_from_cloud", False):
            rainbond_app, rainbond_app_version = None, None
            try:
                rainbond_app, rainbond_app_version = market_app_service.get_rainbond_app_and_version(
                    tenant.enterprise_id, service_source.group_key, service_source.version)  # type: ignore[arg-type]
            except RbdAppNotFound:
                pass
            if not rainbond_app or not rainbond_app_version:
                template = delivery_upgrade_source.template(
                    str(tenant.enterprise_id or ""), service_source.group_key or "")
                has_delivery_version = bool(
                    template and template.versions.filter(
                        version=service_source.version or "", deleted_at__isnull=True).exists()
                )
                if not has_delivery_version:
                    logger.info("app has been delete on market:{0}".format(service.service_cname))
                    raise app_not_found
        else:
            # get from cloud
            try:
                market = app_market_service.get_app_market_by_name(
                    tenant.enterprise_id, extend_info.get("market_name"), raise_exception=True)  # type: ignore[arg-type]
                resp = app_market_service.get_market_app_model_version(
                    market, service_source.group_key, service_source.version)  # type: ignore[arg-type]
                if not resp:
                    raise app_not_found
            except region_api.CallApiError as e:
                logger.exception("get market app failed: {0}".format(e))
                if e.status == 404:
                    raise app_not_found
                raise MarketAppLost("云市应用查询失败")

    def get_rainbond_app_and_version(
            self, enterprise_id: str, app_id: str,
            app_version: str) -> Tuple[RainbondCenterApp, Optional[RainbondCenterAppVersion]]:
        app, app_version = rainbond_app_repo.get_rainbond_app_and_version(enterprise_id, app_id, app_version)
        if not app:
            raise RbdAppNotFound("未找到该应用")
        return app, app_version

    def get_rainbond_app_version(self, eid: str, app_id: str,
                                 app_version: str) -> Optional[RainbondCenterAppVersion]:
        app_versions = rainbond_app_repo.get_rainbond_app_version_by_app_id_and_version(  # type: ignore[call-arg]
            eid, app_id, app_version)
        if not app_versions:
            return None
        return app_versions

    def get_rainbond_app(self, eid: str, app_id: str) -> Optional[RainbondCenterApp]:
        return rainbond_app_repo.get_rainbond_app_by_app_id(app_id)

    def update_rainbond_app_install_num(self, enterprise_id: str, app_id: str, app_version: str) -> None:
        rainbond_app_repo.add_rainbond_install_num(enterprise_id, app_id, app_version)  # type: ignore[attr-defined]

    def get_service_app_from_cloud(self, tenant: Tenants, group_key: str, group_version: str,
                                   service_source: Any) -> dict:
        extent_info = json.loads(service_source.extend_info)
        market = app_market_service.get_app_market_by_name(
            tenant.enterprise_id, extent_info.get("market_name"), raise_exception=True)  # type: ignore[arg-type]
        _, market_app_version = app_market_service.cloud_app_model_to_db_model(market, group_key, group_version)
        if market_app_version:
            apps_template = json.loads(market_app_version.app_template)
            apps = apps_template.get("apps")

            def func(x: dict) -> bool:
                result = x.get("service_share_uuid", None) == service_source.service_share_uuid \
                         or x.get("service_key", None) == service_source.service_share_uuid
                return result

            app = next(iter([x for x in apps if func(x)]), None)
        if app is None:
            fmt = "Group key: {0}; version: {1}; service_share_uuid: {2}; Rainbond app not found."
            raise RbdAppNotFound(fmt.format(service_source.group_key, group_version, service_source.service_share_uuid))
        return app

    def conversion_cloud_version_to_app(
            self, cloud_version: Any) -> Tuple[RainbondCenterApp, RainbondCenterAppVersion]:
        app = RainbondCenterApp(app_id=cloud_version.app_key_id, app_name="", source="cloud", scope="market")
        app_version = RainbondCenterAppVersion(
            app_id=cloud_version.app_key_id,
            version=cloud_version.app_version,
            share_user=0,
            record_id=0,
            source="cloud",
            scope="market",
            app_template=json.dumps(cloud_version.templete.to_dict()),
            is_complete=True,
            template_version=cloud_version.templete_version)
        return app, app_version

    def get_all_goodrain_market_apps(self, app_name: str, is_complete: Any) -> QuerySet:
        if app_name:
            return rainbond_app_repo.get_all_rainbond_apps().filter(  # type: ignore[attr-defined]
                scope="goodrain", source="market", group_name__icontains=app_name)
        if is_complete:
            if is_complete == "true":
                return rainbond_app_repo.get_all_rainbond_apps().filter(  # type: ignore[attr-defined]
                    scope="goodrain", source="market", is_complete=True)
            else:
                return rainbond_app_repo.get_all_rainbond_apps().filter(  # type: ignore[attr-defined]
                    scope="goodrain", source="market", is_complete=False)
        return rainbond_app_repo.get_all_rainbond_apps().filter(  # type: ignore[attr-defined]
            scope="goodrain", source="market")

    def list_upgradeable_versions(self, tenant: Tenants, service: TenantServiceInfo) -> Optional[list]:
        component_source = service_source_repo.get_service_source(service.tenant_id, service.service_id)
        if component_source:
            market_name = component_source.get_market_name()
            market = None
            install_from_cloud = component_source.is_install_from_cloud()
            if install_from_cloud and is_cloud_market_disabled():
                return []
            if install_from_cloud and market_name:
                market = app_market_repo.get_app_market_by_name(
                    tenant.enterprise_id, market_name, raise_exception=True)  # type: ignore[arg-type]
            return self.__get_upgradeable_versions(
                tenant.enterprise_id, component_source.group_key, component_source.version,  # type: ignore[arg-type]
                component_source.get_template_update_time(), install_from_cloud, market, getattr(tenant, "tenant_name", None))
        return []

    def get_enterprise_access_token(self, enterprise_id: str,
                                    access_target: str) -> Optional[TenantEnterpriseToken]:
        enter = TenantEnterprise.objects.get(enterprise_id=enterprise_id)
        try:
            return TenantEnterpriseToken.objects.get(enterprise_id=enter.pk, access_target=access_target)
        except TenantEnterpriseToken.DoesNotExist:
            return None

    def _get_gray_release_info_from_db(self, tenant_id: str, app_id: str, upgrade_app_models: dict) -> dict:
        """
        Get gray release information from database
        Returns a dict mapping upgrade_key to gray release information
        """
        from console.repositories.gray_release_repo import gray_release_repo
        from console.models.main import GrayReleaseStatus

        gray_release_info = {}

        # Get all active gray release records for this app
        records = gray_release_repo.list_by_app(
            tenant_id, app_id, status=GrayReleaseStatus.ACTIVE
        )

        # Map upgrade_group_id to gray release info
        for record in records:
            # Find the upgrade_key for original service group
            for upgrade_key in upgrade_app_models:
                upgrade_group_id = int(upgrade_key.split("-")[1])

                if upgrade_group_id == record.original_upgrade_group_id:
                    gray_release_info[upgrade_key] = {
                        'is_gray_release': True,
                        'gray_release_type': 'original',
                        'gray_ratio': record.gray_ratio,
                        'domain_name': record.domain_name,
                        'record_id': record.ID
                    }
                elif upgrade_group_id == record.gray_upgrade_group_id:
                    gray_release_info[upgrade_key] = {
                        'is_gray_release': True,
                        'gray_release_type': 'gray',
                        'gray_ratio': record.gray_ratio,
                        'domain_name': record.domain_name,
                        'record_id': record.ID
                    }

        return gray_release_info

    def count_upgradeable_market_apps(self, tenant: Tenants, region_name: str, application: ServiceGroup) -> int:
        apps = [app for app in self.get_market_apps_in_app(region_name, tenant, application) if app["can_upgrade"]]
        return len(apps)

    def get_market_apps_in_app(self, region_name: Any, tenant: Tenants, application: ServiceGroup) -> list:
        component_groups = tenant_service_group_repo.get_group_by_app_id(application.ID)  # type: ignore[arg-type]
        group_ids = component_groups.values_list('ID', flat=True)
        # NOTE: model .ID is int AutoField used as a str identifier across the codebase.
        components, service_sources = group_service.get_component_and_resource_by_group_ids(
            application.ID, group_ids)  # type: ignore[arg-type]
        upgrade_app_models: Dict[str, Any] = dict()
        component_groups_cache = {}
        for component in components:
            if component.tenant_service_group_id:
                component_groups_cache[component.service_id] = component.tenant_service_group_id

        component_groups = {cg.ID: cg for cg in component_groups}

        for ss in service_sources:
            if ss.service_id in component_groups_cache:
                upgrade_group_id = component_groups_cache[ss.service_id]
                component_group = component_groups[upgrade_group_id]
                upgrade_app_key = "{0}-{1}".format(ss.group_key, upgrade_group_id)
                if (upgrade_app_key not in upgrade_app_models) or compare_version(
                        upgrade_app_models[upgrade_app_key]['version'], ss.version) == -1:
                    # The version of the component group is the version of the application
                    upgrade_app_models[upgrade_app_key] = {'version': component_group.group_version, 'component_source': ss}

        # Get gray release info from database
        gray_release_info = self._get_gray_release_info_from_db(
            tenant.tenant_id, application.ID, upgrade_app_models)  # type: ignore[arg-type]

        iterator = self.yield_app_info(upgrade_app_models, tenant, application.ID, gray_release_info)  # type: ignore[arg-type]
        app_info_list = [app_info for app_info in iterator]

        return app_info_list

    def yield_app_info(self, app_models: dict, tenant: Tenants, app_id: str,
                       gray_release_info: Optional[dict] = None) -> Any:
        if gray_release_info is None:
            gray_release_info = {}

        for upgrade_key in app_models:
            app_model_key = upgrade_key.split("-")[0]
            upgrade_group_id = upgrade_key.split("-")[1]
            version = app_models[upgrade_key]['version']
            component_source = app_models[upgrade_key]['component_source']
            app_model = None
            market_name = component_source.get_market_name()
            market = None
            install_from_cloud = component_source.is_install_from_cloud()
            if install_from_cloud and is_cloud_market_disabled():
                continue
            if install_from_cloud and market_name:
                market = app_market_repo.get_app_market_by_name(
                    tenant.enterprise_id, market_name, raise_exception=True)  # type: ignore[arg-type]
                if market:
                    app_model, _ = app_market_service.cloud_app_model_to_db_model(market, app_model_key, version=None)
            else:
                app_model = delivery_upgrade_source.model(str(tenant.enterprise_id), app_model_key)
                if app_model is None:
                    app_model, _ = rainbond_app_repo.get_rainbond_app_and_version(
                        tenant.enterprise_id, app_model_key, version)  # type: ignore[arg-type]
            if not app_model:
                continue
            dat = {
                'group_key': app_model_key,
                'upgrade_group_id': upgrade_group_id,
                'group_name': app_model.app_name,
                'app_model_name': app_model.app_name,
                'app_model_id': app_model_key,
                'share_user': app_model.create_user,
                'share_team': app_model.create_team,
                'tenant_service_group_id': app_model.app_id,
                'pic': app_model.pic,
                'source': app_model.source,
                'market_name': market_name,
                'describe': app_model.describe,
                'enterprise_id': tenant.enterprise_id,
                'is_official': app_model.is_official,
                'details': app_model.details
            }
            dat['is_delivery_source'] = bool(getattr(app_model, 'is_delivery_source', False))
            not_upgrade_record = upgrade_service.get_app_not_upgrade_record(tenant.tenant_id, app_id, app_model_key)
            versions = self.__get_upgradeable_versions(tenant.enterprise_id, app_model_key, version,  # type: ignore[arg-type]
                                                       component_source.get_template_update_time(), install_from_cloud, market,
                                                       tenant.tenant_name)

            # Add gray release information
            gray_info = gray_release_info.get(upgrade_key, {})
            dat.update({
                'current_version': version,
                'can_upgrade': bool(versions),
                'upgrade_versions': (set(versions) if versions else []),
                'not_upgrade_record_id': not_upgrade_record.ID,
                'not_upgrade_record_status': not_upgrade_record.status,
                'is_gray_release': gray_info.get('is_gray_release', False),
                'gray_release_type': gray_info.get('gray_release_type', None),
                'gray_ratio': gray_info.get('gray_ratio', None),
                'gray_domain_name': gray_info.get('domain_name', None),
                'gray_record_id': gray_info.get('record_id', None),
            })
            yield dat

    def __get_upgradeable_versions(self,
                                   enterprise_id: str,
                                   app_model_key: str,
                                   current_version: Optional[str],
                                   current_version_time: Any,
                                   install_from_cloud: bool = False,
                                   market: Optional[AppMarket] = None,
                                   team_name: Optional[str] = None) -> Optional[list]:
        # Simply determine if there is a version that can be upgraded, not attribute changes.
        if install_from_cloud and is_cloud_market_disabled():
            return []
        versions = []
        if install_from_cloud and market:
            app_version_list = app_market_service.get_market_app_model_versions(market, app_model_key)
        else:
            delivery_versions = delivery_upgrade_source.version_options(enterprise_id, app_model_key, team_name)
            app_version_list = (delivery_versions if delivery_versions is not None else
                                rainbond_app_repo.get_rainbond_app_versions(app_model_key))  # type: ignore[assignment]
        if not app_version_list:
            return None
        for version in app_version_list:
            new_version_time = time.mktime(version.update_time.timetuple())
            # If the current version cannot be found, all versions are upgradable by default.
            if current_version:
                compare = compare_version(version.version, current_version)
                if compare == 1:
                    versions.append(version.version)
                elif current_version_time:
                    version_time = time.mktime(current_version_time.timetuple())
                    logger.debug("current version time: {}; new version time: {}; need update: {}".format(
                        new_version_time, version_time, new_version_time > version_time))
                    if compare == 0 and new_version_time > version_time:
                        versions.append(version.version)
            else:
                versions.append(version.version)
        versions = sorted_versions(list(set(versions)))
        return versions

    def get_current_version(self, enterprise_id: str, app_model_key: str, app_id: str,
                            upgrade_group_id: str) -> Tuple[Any, Any, bool, Optional[AppMarket]]:
        service_sources: Any = []
        if upgrade_group_id:
            _, service_sources = group_service.get_component_and_resource_by_group_ids(app_id, [upgrade_group_id])
            service_sources = service_sources.filter(Q(group_key=app_model_key))
        else:
            service_sources = group_service.get_group_service_sources(app_id).filter(Q(group_key=app_model_key))
        install_from_cloud = False
        market = None
        current_version = None
        if service_sources and len(service_sources) > 0:
            current_version = service_sources[0].version
            component_source = service_sources[0]
            for source in service_sources:
                if compare_version(source.version, current_version) == 1:
                    current_version = source.version
                    component_source = source
            market_name = component_source.get_market_name()
            install_from_cloud = component_source.is_install_from_cloud()
            if install_from_cloud and market_name and not is_cloud_market_disabled():
                market = app_market_repo.get_app_market_by_name(enterprise_id, market_name, raise_exception=True)
        return current_version, component_source.get_template_update_time(), install_from_cloud, market

    def get_models_upgradeable_version(self, enterprise_id: str, app_model_key: str, app_id: str,
                                       upgrade_group_id: str) -> Optional[list]:
        current_version, current_version_update_time, install_from_cloud, market = self.get_current_version(
            enterprise_id, app_model_key, app_id, upgrade_group_id)
        team_name = None
        if not install_from_cloud and delivery_upgrade_source.template(enterprise_id, app_model_key):
            app = ServiceGroup.objects.filter(ID=app_id).first()
            team_name = target_team_name(enterprise_id, app.tenant_id) if app else None
        return self.__get_upgradeable_versions(enterprise_id, app_model_key, current_version, current_version_update_time,
                                               install_from_cloud, market, team_name)

    def list_app_upgradeable_versions(self, enterprise_id: str,
                                      record: AppUpgradeRecord) -> Optional[list]:
        component_group = tenant_service_group_repo.get_component_group(record.upgrade_group_id)  # type: ignore[arg-type]
        component_group = ComponentGroup(enterprise_id, component_group, record.old_version)
        app_template_source = component_group.app_template_source()
        install_from_cloud = component_group.is_install_from_cloud()
        if install_from_cloud and is_cloud_market_disabled():
            return []
        market = None
        if install_from_cloud:
            market_name = app_template_source.get_market_name()
            if market_name:
                market = app_market_repo.get_app_market_by_name(enterprise_id, market_name)
        team_name = None
        if not install_from_cloud and delivery_upgrade_source.template(enterprise_id, component_group.app_model_key):
            team_name = target_team_name(enterprise_id, record.tenant_id)
        return self.__get_upgradeable_versions(enterprise_id, component_group.app_model_key, component_group.version,
                                               app_template_source.get_template_update_time(),
                                               install_from_cloud, market, team_name)

    def delete_rainbond_app_all_info_by_id(self, enterprise_id: str, app_id: str) -> None:
        sid = transaction.savepoint()
        try:
            relation = app_version_template_relation_repo.get_by_app_model_id(app_id)
            rainbond_app_repo.delete_app_tag_by_id(enterprise_id, app_id)
            rainbond_app_repo.delete_app_version_by_id(app_id)
            rainbond_app_repo.delete_app_by_id(app_id)
            if relation:
                app_version_template_relation_repo.delete_by_app_model_id(app_id)
            transaction.savepoint_commit(sid)
        except Exception as e:
            logger.exception(e)
            if sid:
                transaction.savepoint_rollback(sid)

    @transaction.atomic
    def update_rainbond_app(self, enterprise_id: str, app_id: str, app_info: dict) -> None:
        app = rainbond_app_repo.get_rainbond_app_by_app_id(app_id)
        if not app:
            raise RbdAppNotFound(msg="app not found")
        app.app_name = app_info.get("name")  # type: ignore[assignment]
        app.describe = app_info.get("describe")
        app.pic = app_info.get("pic")
        app.details = app_info.get("details")
        app.dev_status = app_info.get("dev_status")
        app_tag_repo.create_app_tags_relation(app, app_info.get("tag_ids"))
        app.scope = app_info.get("scope")  # type: ignore[assignment]  # NOTE: model field Optional/QuerySet reuse; runtime-safe
        if app.scope == "team":
            # update create team
            create_team = app_info.get("create_team")
            if create_team:
                team = team_repo.get_team_by_team_name(create_team)
                if team:
                    app.create_team = create_team
        app.save()

    def json_rainbond_app(self, name: str, scope: str, tag_names: Any, describe: str, logo: str) -> str:
        return json.dumps({
            "名称": name,
            "发布范围": "当前企业" if scope == "enterprise" else "团队",
            "分类标签": ",".join(tag_names),
            "简介": describe,
            "LOGO": logo
        },
                          ensure_ascii=False)

    @transaction.atomic
    def create_rainbond_app(self, enterprise_id: str, app_info: dict,
                            app_id: str) -> Optional[RainbondCenterApp]:
        scope = app_info.get("scope")
        duplicate_apps = RainbondCenterApp.objects.filter(
            app_name=app_info.get("app_name"),
            enterprise_id=enterprise_id,
            scope=scope,
        )
        if scope == "team":
            duplicate_apps = duplicate_apps.filter(create_team=app_info.get("create_team"))
        if duplicate_apps.first():
            return None
        app = RainbondCenterApp(  # type: ignore[misc]  # NOTE: django-stubs model/TypedDict strictness; runtime-safe
            app_id=app_id,
            app_name=app_info.get("app_name"),
            create_user=app_info.get("create_user"),
            create_team=app_info.get("create_team"),
            pic=app_info.get("pic"),
            source=app_info.get("source"),
            dev_status=app_info.get("dev_status"),
            scope=app_info.get("scope"),
            describe=app_info.get("describe"),
            enterprise_id=enterprise_id,
            details=app_info.get("details"),
        )
        app.save()
        # save app and tag relation
        if app_info.get("tag_ids"):
            app_tag_repo.create_app_tags_relation(app, app_info.get("tag_ids"))
        return app

    def update_rainbond_app_version_info(self, app_id: str, version: str,
                                         **body: Any) -> RainbondCenterAppVersion:
        version = rainbond_app_repo.update_app_version(app_id, version, **body)
        if not version:
            raise ServiceHandleException(msg="can't get version", msg_show="应用下无该版本", status_code=404)
        return version

    def delete_rainbond_app_version(self, enterprise_id: str, app_id: str, version: str) -> None:
        try:
            rainbond_app_repo.delete_app_version_by_id(app_id, version)
        except Exception as e:
            logger.exception(e)
            raise e

    def get_rainbond_app_and_versions(self, enterprise_id: str, app_id: str, page: int,
                                      page_size: int) -> Tuple[dict, Any, int]:
        app = rainbond_app_repo.get_rainbond_app_by_app_id(app_id)
        if not app:
            raise RbdAppNotFound("未找到该应用")
        app_versions = rainbond_app_repo.get_rainbond_app_version_by_app_ids([app_id]).values()

        apv_ver_nums = []
        app_release = False
        app_with_versions = dict()
        for version in app_versions:
            if version["dev_status"] == "release":
                app_release = True

            version["release_user"] = ""  # type: ignore[misc]  # NOTE: django-stubs model/TypedDict strictness; runtime-safe
            version["share_user_id"] = version["share_user"]  # type: ignore[misc]
            version["share_user"] = ""  # type: ignore[typeddict-item]  # NOTE: django-stubs .values() TypedDict; runtime-safe
            user = Users.objects.filter(user_id=version["release_user_id"]).first()  # type: ignore[misc]
            share_user = Users.objects.filter(user_id=version["share_user_id"]).first()  # type: ignore[misc]
            if user:
                version["release_user"] = user.nick_name  # type: ignore[misc]
            if share_user:
                version["share_user"] = share_user.nick_name  # type: ignore[typeddict-item]
            else:
                record = app_import_record_repo.get_import_record(version["record_id"])  # type: ignore[arg-type]
                if record:
                    version["share_user"] = record.user_name  # type: ignore[typeddict-item]

            app_with_versions[version["version"]] = version
            if version["version"] not in apv_ver_nums:
                apv_ver_nums.append(version["version"])

        # Obtain version information according to the sorted version number and construct the returned data
        sort_versions: List[dict] = []
        apv_ver_nums = sorted_versions(apv_ver_nums)
        for ver_num in apv_ver_nums:
            sort_versions.append(app_with_versions.get(ver_num, {}))  # type: ignore[arg-type]

        tag_list = []
        tags = app_tag_repo.get_app_tags(enterprise_id, app_id)
        for t in tags:
            tag = app_tag_repo.get_tag_name(enterprise_id, t.tag_id)  # type: ignore[arg-type]
            tag_list.append({"tag_id": t.tag_id, "name": tag.name})

        app = app.to_dict()
        app["tags"] = tag_list
        if app_release:
            app["dev_status"] = 'release'
        else:
            app["dev_status"] = ''
        p = Paginator(sort_versions, page_size)
        total = p.count
        if len(sort_versions) > 0:
            return app, p.page(page).object_list, total
        return app, None, 0

    def list_rainbond_app_components(self, enterprise_id: str, tenant: Tenants, app_id: str, model_app_key: str,
                                     upgrade_group_id: str) -> list:
        """
        return the list of the rainbond app.
        """
        # list components by app_id
        _, component_sources = group_service.get_component_and_resource_by_group_ids(app_id, [upgrade_group_id])
        component_sources = component_sources.filter(Q(group_key=model_app_key))
        if not component_sources:
            return []
        component_ids = [cs.service_id for cs in component_sources]
        components = service_repo.list_by_component_ids(component_ids)

        versions = self.list_app_versions(enterprise_id, component_sources[0])

        # make a map of component_sources
        component_sources = {cs.service_id: cs for cs in component_sources}

        result = []
        for component in components:
            component_source = component_sources[component.service_id]
            cpt = component.to_dict()
            cpt["upgradable_versions"] = self.__upgradable_versions(component_source, versions)
            cpt["current_version"] = component_source.version
            result.append(cpt)

        return result

    def install_plugin_app(self,
                           tenant: Tenants,
                           region: RegionConfig,
                           user: Users,
                           app_model_key: str,
                           version: str,
                           market_name: str,
                           install_from_cloud: bool,
                           tenant_id: str,
                           region_name: str,
                           is_deploy: bool = False) -> str:
        app = group_repo.get_or_create_default_group(tenant, region_name)

        if not app:
            raise AbortRequest("app not found", "应用不存在", status_code=404, error_code=404)

        app_template, market_app = self.get_app_template(app_model_key, install_from_cloud, market_name, region, tenant, user,
                                                         version)

        component_group = self._create_tenant_service_group(
            region.region_name,
            tenant.tenant_id,
            app.app_id,
            market_app.app_id,
            version,
            market_app.app_name,
            external_template=app_template if install_from_cloud else None)

        app_upgrade = AppUpgrade(
            user.enterprise_id,  # type: ignore[arg-type]  # NOTE: nullable enterprise_id model field, runtime-safe
            tenant,
            region,
            user,
            app,
            version,
            component_group,
            app_template,
            install_from_cloud,
            market_name,
            is_deploy=is_deploy)
        app_upgrade.install_plugins()
        # If the app template contains platform_plugin info, create RBDPlugin CR
        self._create_rbdplugin_if_needed(tenant, region, app_template, app.app_id)
        return market_app.app_name

    def get_plugin_install_status(self, tenant: Tenants, region: RegionConfig, user: Users, app_model_key: str,
                                  version: str, market_name: str, install_from_cloud: Any) -> str:
        install_from_cloud = True if install_from_cloud == "true" else False
        app_template, market_app = self.get_app_template(app_model_key, install_from_cloud, market_name, region, tenant, user,
                                                         version)
        if not app_template.get("plugins"):
            raise ServiceHandleException(msg_show="当前应用无可安装的插件", msg="The current app has no plugins to install")

        plugin_templates = app_template.get("plugins")
        plugin_keys = {pt["plugin_key"]: pt for pt in plugin_templates}  # type: ignore[union-attr]
        team_plugins = plugin_repo.list_by_tenant_id(tenant.tenant_id, region.region_name)
        plugin_original_share_ids = {plugin.origin_share_id: plugin for plugin in team_plugins}

        plugin_ids = [plugin.plugin_id for plugin in team_plugins]
        build_versions = plugin_version_repo.list_by_plugin_ids(plugin_ids)
        plugin_build_versions = {ver.plugin_id: ver for ver in build_versions}

        for plugin_key in plugin_keys:
            plugin_tmpl = plugin_keys[plugin_key]
            if not plugin_original_share_ids.get(plugin_key):
                return "Installable"

            original_plugin = plugin_original_share_ids[plugin_key]
            original_plugin_image = plugin_original_share_ids[plugin_key].image
            original_plugin_build_version = plugin_build_versions.get(original_plugin.plugin_id)
            if original_plugin_build_version:
                original_plugin_image = plugin_original_share_ids[
                    plugin_key].image + ":" + original_plugin_build_version.image_tag

            if plugin_tmpl["share_image"] != original_plugin_image:
                new_build_time = self.get_build_time_by_image(plugin_tmpl["share_image"])
                old_build_time = self.get_build_time_by_image(original_plugin_image)

                if new_build_time and new_build_time > old_build_time:
                    return "Upgradeable"
        return "AlreadyInstalled"

    def get_build_time_by_image(self, image: str) -> str:
        build_time = ""
        image_and_tag = image.rsplit(":", 1)
        if len(image_and_tag) > 1:
            tags = image_and_tag[1].rsplit("_")
            build_time = tags[len(tags) - 2] if len(tags) > 2 else ""
        return build_time

    @staticmethod
    def _extract_event_ids(events: Any) -> list:
        if not events:
            return []
        if isinstance(events, dict):
            return [event_id for event_id in list(events.keys()) if event_id]

        event_ids = []
        for event in events:
            if isinstance(event, dict):
                event_id = event.get("event_id") or event.get("EventID")
            else:
                event_id = getattr(event, "event_id", None)
            if event_id:
                event_ids.append(event_id)
        return event_ids

    @staticmethod
    def __upgradable_versions(component_source: Any, versions: Any) -> list:
        current_version = component_source.version
        current_version_time = component_source.get_template_update_time()
        result = []
        for version in versions:
            new_version_time = time.mktime(version.update_time.timetuple())
            compare = compare_version(version.version, current_version)
            if compare == 1:
                result.append(version.version)
            elif current_version_time:
                version_time = time.mktime(current_version_time.timetuple())
                if compare == 0 and new_version_time > version_time:
                    result.append(version.version)
        result = list(set(result))
        result.sort(reverse=True)
        return result

    @staticmethod
    def list_app_versions(enterprise_id: str, component_source: Any) -> Any:
        market_name = component_source.get_market_name()
        install_from_cloud = component_source.is_install_from_cloud()
        if install_from_cloud and market_name:
            market = app_market_repo.get_app_market_by_name(enterprise_id, market_name, raise_exception=True)
            versions = app_market_service.get_market_app_model_versions(
                market, component_source.group_key)  # type: ignore[arg-type]
        else:
            delivery_versions = None
            if delivery_upgrade_source.template(enterprise_id, component_source.group_key):
                delivery_versions = delivery_upgrade_source.version_options(
                    enterprise_id, component_source.group_key, target_team_name(enterprise_id, component_source.team_id))
            versions = (delivery_versions if delivery_versions is not None else
                        rainbond_app_repo.get_rainbond_app_versions(component_source.group_key))  # type: ignore[assignment]
        return versions


market_app_service = MarketAppService()
