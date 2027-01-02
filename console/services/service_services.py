# -*- coding: utf-8 -*-
import json
import logging
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit, urlunsplit

from www.models.main import TenantServiceInfo, Tenants

from console.exception.main import RbdAppNotFound, ServiceHandleException
from console.repositories.app import service_source_repo, service_repo
from console.repositories.app_config import env_var_repo
from console.utils.cnb_build import (build_cnb_version_policy, get_cnb_policy_definition, summarize_build_env,
                                     sanitize_build_env_dict_for_language, resolve_build_strategy,
                                     normalize_java_cnb_env_dict_for_response, normalize_python_cnb_env_dict_for_response,
                                     normalize_php_cnb_env_dict_for_response, normalize_golang_cnb_env_dict_for_response,
                                     normalize_dotnet_cnb_env_dict_for_response)
from console.utils.cnb_build import reconcile_cnb_runtime_envs
from console.utils.oauth.oauth_types import support_oauth_type
from www.apiclient.regionapi import RegionInvokeApi
from www.db.base import BaseConnection

region_api = RegionInvokeApi()
logger = logging.getLogger("default")


def strip_url_userinfo(url: Optional[str]) -> str:
    url = (url or "").strip()
    if "@" not in url:
        return url
    try:
        parsed = urlsplit(url)
    except Exception:
        return url
    if not parsed.scheme or not parsed.netloc or "@" not in parsed.netloc:
        return url

    sanitized_netloc = parsed.netloc.rsplit("@", 1)[-1]
    if not sanitized_netloc:
        return url
    return urlunsplit((parsed.scheme, sanitized_netloc, parsed.path, parsed.query, parsed.fragment))


class BaseService(object):
    def _get_cnb_version_policy(self, tenant: Tenants, service: TenantServiceInfo, language: Optional[str] = None) -> dict:
        language = language or service.language
        definition = get_cnb_policy_definition(language)
        if not definition:
            return {}

        from console.services.region_lang_version import region_lang_version

        records: list = []
        try:
            response = region_lang_version.show_long_version(
                tenant.enterprise_id, service.service_region, definition["lang_key"],  # type: ignore[arg-type]
                "cnb", architecture=getattr(service, "arch", "") or "")  # type: ignore[arg-type]
            records = response.get("list", []) if isinstance(response, dict) else []
        except Exception as err:
            reason = "构建环境尚未就绪，请稍后重试或联系管理员检查镜像准备状态"
            body = getattr(err, "body", None)
            if getattr(err, "status", None) == 503 and isinstance(body, dict):
                detail = body.get("msg")
                if isinstance(detail, str) and 0 < len(detail) <= 512 and not any(char in detail for char in ("\r", "\n")):
                    reason = detail
            raise ServiceHandleException(status_code=503, msg="cnb build environment unavailable", msg_show=reason) from None

        return build_cnb_version_policy(language, records, [], target_architecture=getattr(service, "arch", "") or "")

    def _get_cnb_version_policy_optional(
        self, tenant: Tenants, service: TenantServiceInfo, language: Optional[str] = None
    ) -> Tuple[dict, str]:
        try:
            return self._get_cnb_version_policy(tenant, service, language=language), ""
        except ServiceHandleException as err:
            if getattr(err, "status_code", None) != 503:
                raise
            reason = getattr(err, "msg_show", None) or "构建环境尚未就绪，请稍后重试或联系管理员检查镜像准备状态"
            logger.warning(
                "cnb build environment unavailable while inspecting service %s: %s",
                getattr(service, "service_id", ""),
                reason,
            )
            return {}, str(reason)

    def reconcile_cnb_build_envs(self, tenant: Tenants, service: TenantServiceInfo, envs: Optional[dict],
                                 summary: Optional[dict] = None, current_envs: Optional[dict] = None,
                                 validate: bool = True, persist: bool = False, language: Optional[str] = None,
                                 prefer_allowed_default: bool = False) -> dict:
        language = language or service.language
        if summary is None:
            summary = self._get_cnb_version_policy(tenant, service, language=language)
        try:
            result = reconcile_cnb_runtime_envs(
                language, envs, summary, current_envs=current_envs, validate=validate,
                prefer_allowed_default=prefer_allowed_default)
        except ValueError as err:
            raise ServiceHandleException(status_code=409, msg="cnb runtime configuration changed", msg_show=str(err))
        if persist:
            for key, value in result.items():
                if value != (envs or {}).get(key):
                    env_var_repo.update_or_create_env_var(tenant.tenant_id, service.service_id, key, value)
        return result

    def get_services_list(self, team_id: str, region_name: str) -> Any:
        dsn = BaseConnection()
        query_sql = '''
            SELECT
                t.service_id,
                t.service_alias,
                t.service_cname,
                t.service_type,
                t.deploy_version,
                t.version,
                t.update_time,
                r.group_id,
                g.group_name,
                h.tenant_name,
                i.region_id
            FROM
                tenant_service t
                LEFT JOIN service_group_relation r ON t.service_id = r.service_id
                LEFT JOIN service_group g ON r.group_id = g.ID
                LEFT JOIN tenant_info h ON t.tenant_id = h.tenant_id
                LEFT JOIN region_info i ON t.service_region = i.region_name

            WHERE
                t.tenant_id = "{team_id}"
                AND t.service_region = "{region_name}"
            ORDER BY
                t.update_time DESC;
        '''.format(team_id=team_id, region_name=region_name)
        services = dsn.query(query_sql)
        return services

    def get_group_services_list(self, team_id: str, region_name: str, group_id: str, query: str = "") -> Any:
        dsn = BaseConnection()
        query_sql = '''
            SELECT
                t.service_id,
                t.service_alias,
                t.create_status,
                t.service_cname,
                t.service_type,
                t.deploy_version,
                t.version,
                t.update_time,
                t.min_cpu AS container_cpu,
                t.min_memory AS container_memory,
                t.min_node AS current_node,
                t.min_memory * t.min_node AS min_memory,
                g.group_name
            FROM
                tenant_service t
                LEFT JOIN service_group_relation r ON t.service_id = r.service_id
                LEFT JOIN service_group g ON r.group_id = g.ID
            WHERE
                t.tenant_id = "{team_id}"
                AND t.service_region = "{region_name}"
                AND r.group_id = "{group_id}"
                AND t.service_cname like "%{service_cname}%"
            ORDER BY
                t.update_time DESC;
        '''.format(team_id=team_id, region_name=region_name, group_id=group_id, service_cname=query)
        services = dsn.query(query_sql)
        return services

    def get_no_group_services_list(self, team_id: str, region_name: str) -> Any:
        dsn = BaseConnection()
        query_sql = '''
            SELECT
                t.service_id,
                t.service_alias,
                t.service_cname,
                t.service_type,
                t.create_status,
                t.deploy_version,
                t.version,
                t.update_time,
                t.min_memory * t.min_node AS min_memory,
                g.group_name
            FROM
                tenant_service t
                LEFT JOIN service_group_relation r ON t.service_id = r.service_id
                LEFT JOIN service_group g ON r.group_id = g.ID
            WHERE
                t.tenant_id = "{team_id}"
                AND t.service_region = "{region_name}"
                AND r.group_id IS NULL
            ORDER BY
                t.update_time DESC;
        '''.format(team_id=team_id, region_name=region_name)
        services = dsn.query(query_sql)
        return services

    def get_fuzzy_services_list(self, team_id: str, region_name: str, query_key: str, fields: str, order: str) -> Any:
        if fields != "update_time" and fields != "ID":
            fields = "ID"
        if order != "desc" and order != "asc":
            order = "desc"
        dsn = BaseConnection()
        query_sql = '''
            SELECT
                t.create_status,
                t.service_id,
                t.service_cname,
                t.min_memory * t.min_node AS min_memory,
                t.service_alias,
                t.service_type,
                t.deploy_version,
                t.version,
                t.update_time,
                r.group_id,
                g.group_name
            FROM
                tenant_service t
                LEFT JOIN service_group_relation r ON t.service_id = r.service_id
                LEFT JOIN service_group g ON r.group_id = g.ID
            WHERE
                t.tenant_id = "{team_id}"
                AND t.service_region = "{region_name}"
                AND t.service_cname LIKE "%{query_key}%"
            ORDER BY
                t.{fields} {order};
        '''.format(team_id=team_id, region_name=region_name, query_key=query_key, fields=fields, order=order)
        services = dsn.query(query_sql)
        return services

    def status_multi_service(self, region: str, tenant_name: str, service_ids: Any, enterprise_id: str) -> list:
        try:
            body = region_api.service_status(region, tenant_name, {"service_ids": service_ids, "enterprise_id": enterprise_id})
            # NOTE: service_status may return None; a None index raises and is caught below (returns []).
            status_list = body["list"]  # type: ignore[index]

            # 处理 KubeBlocks 组件状态和资源替换
            status_list = self._process_kubeblocks_status(status_list, service_ids, region)

            return status_list
        except Exception as e:
            logger.exception(e)
            return []

    def _process_kubeblocks_status(self, status_list: list, service_ids: Any, region: str) -> list:
        """处理 KubeBlocks 组件状态和资源信息替换"""
        try:
            from console.enum.component_enum import is_kubeblocks
            from console.services.kubeblocks_service import kubeblocks_service

            services = service_repo.get_services_by_service_ids(service_ids)
            kubeblocks_services = [s for s in services if is_kubeblocks(s.extend_method)]

            if not kubeblocks_services:
                return status_list

            kb_status_map = kubeblocks_service.get_kubeblocks_components_info(region,
                                                                              [s.service_id for s in kubeblocks_services])
            # 替换状态列表中的 KubeBlocks 组件信息
            for i, status in enumerate(status_list):
                if status["service_id"] in kb_status_map:
                    kb_info = kb_status_map[status["service_id"]]
                    status_list[i] = {
                        "service_id": status["service_id"],
                        "status": kb_info.get("status", "failure"),
                        "status_cn": kb_info.get("status_cn", "获取状态失败"),
                        "used_mem": kb_info.get("used_mem", 0)
                    }

            return status_list
        except Exception as e:
            logger.exception(f"处理 KubeBlocks 状态失败: {str(e)}")
            return status_list

    def get_watch_managed(self, region_name: str, tenant_name: str, region_app_id: str) -> Any:
        try:
            body = region_api.watch_operator_managed(region_name, tenant_name, region_app_id)
            # NOTE: watch_operator_managed may return None; a None .get raises and is caught below (returns {}).
            return body.get("bean")  # type: ignore[union-attr]
        except Exception as e:
            logger.exception(e)
            return {}

    def get_apps_deploy_versions(self, region: str, tenant_name: str, service_ids: Any) -> list:
        data = {"service_ids": service_ids}
        try:
            res, body = region_api.get_team_services_deploy_version(region, tenant_name, data)
            # NOTE: get_team_services_deploy_version may return None body; None index raises and is caught (returns []).
            return body["list"]  # type: ignore[index]
        except Exception as e:
            logger.exception(e)
            return []

    def get_app_deploy_version(self, region: str, tenant_name: str, service_alias: str) -> Any:
        try:
            res, body = region_api.get_service_deploy_version(region, tenant_name, service_alias)
            # NOTE: get_service_deploy_version may return None body; None index raises and is caught (returns None).
            return body["bean"]  # type: ignore[index]
        except Exception as e:
            logger.exception(e)
            return None

    def get_enterprise_group_services(self, enterprise_id: str) -> Any:
        from addict import Dict as AddictDict
        from django.db import connection

        sql = """
            SELECT group_id, service_id
            FROM service_group_relation
            WHERE group_id IN (
                SELECT ID FROM service_group
                WHERE tenant_id IN (
                    SELECT tenant_id FROM tenant_info WHERE enterprise_id = %s
                )
            )
            ORDER BY group_id
        """
        grouped: Dict[Any, List[Any]] = {}
        with connection.cursor() as cursor:
            cursor.execute(sql, [enterprise_id])
            for group_id, service_id in cursor.fetchall():
                grouped.setdefault(group_id, []).append(service_id)
        return [AddictDict(group_id=group_id, service_ids=json.dumps(service_ids)) for group_id, service_ids in grouped.items()]

    def get_build_infos(self, tenant: Tenants, service_ids: Any) -> dict:
        from console.repositories.service_repo import service_repo
        apps: dict = dict()
        markets: dict = dict()
        build_infos: dict = dict()
        services = service_repo.list_by_component_ids(service_ids=service_ids)
        svc_sources = service_source_repo.get_service_sources(team_id=tenant.tenant_id, service_ids=service_ids)
        service_sources = {svc_ss.service_id: svc_ss for svc_ss in svc_sources}

        for service in services:
            service_source = service_sources.get(service.service_id, None)
            code_from = service.code_from
            oauth_type = list(support_oauth_type.keys())
            if code_from in oauth_type:
                service.git_url = strip_url_userinfo(service.git_url)
            build_env_dict = sanitize_build_env_dict_for_language(
                env_var_repo.get_build_envs(tenant.tenant_id, service.service_id), service.language)
            build_strategy = resolve_build_strategy(getattr(service, "build_strategy", ""), build_env_dict)
            build_env_dict = normalize_java_cnb_env_dict_for_response(build_env_dict, service.language, build_strategy)
            build_env_dict = normalize_python_cnb_env_dict_for_response(build_env_dict, service.language, build_strategy)
            build_env_dict = normalize_php_cnb_env_dict_for_response(build_env_dict, service.language, build_strategy)
            build_env_dict = normalize_golang_cnb_env_dict_for_response(build_env_dict, service.language, build_strategy)
            build_env_dict = normalize_dotnet_cnb_env_dict_for_response(build_env_dict, service.language, build_strategy)
            bean = {
                "user_name": "",
                "password": "",
                "service_source": service.service_source,
                "image": service.image,
                "cmd": service.cmd,
                "code_from": service.code_from,
                "version": service.version,
                "docker_cmd": service.docker_cmd,
                "create_time": service.create_time,
                "git_url": service.git_url,
                "code_version": service.code_version,
                "server_type": service.server_type,
                "language": service.language,
                "build_strategy": build_strategy,
                "oauth_service_id": service.oauth_service_id,
                "full_name": service.git_full_name,
                "dockerfile": service.dockerfile or ""
            }
            bean["build_env_dict"] = build_env_dict
            if service_source:
                bean["user"] = service_source.user_name
                bean["password"] = service_source.password
            if service.service_source == "package_build":
                from console.services.app import package_upload_service
                package_name = package_upload_service.get_name_by_component_id([service.service_id])
                bean["package_name"] = package_name
            if service.service_source == 'market':
                from console.services.app import app_market_service
                from console.services.market_app_service import market_app_service
                if not service_source:
                    build_infos[service.service_id] = bean
                    continue

                # get from cloud
                app = None
                if service_source.extend_info:
                    extend_info = json.loads(service_source.extend_info)
                    if extend_info and extend_info.get("install_from_cloud", False):
                        market_name = extend_info.get("market_name")
                        bean["install_from_cloud"] = True
                        try:
                            market = markets.get(market_name, None)
                            if not market:
                                market = app_market_service.get_app_market_by_name(
                                    # NOTE: tenant.enterprise_id is Optional[str]; potential None passed as str
                                    tenant.enterprise_id,  # type: ignore[arg-type]
                                    market_name,
                                    raise_exception=True)  # type: ignore[arg-type]
                                markets[market_name] = market

                            app = apps.get(service_source.group_key, None)
                            if not app:
                                # NOTE: service_source.group_key is Optional[str]; potential None passed as app_id str
                                app, _ = app_market_service.cloud_app_model_to_db_model(  # type: ignore[arg-type]
                                    market, service_source.group_key,  # type: ignore[arg-type]
                                    None)  # type: ignore[arg-type]
                                apps[service_source.group_key] = app

                            bean["market_error_code"] = 200
                            bean["market_status"] = 1
                        except ServiceHandleException as e:
                            logger.debug(e)
                            bean["market_status"] = 0
                            bean["market_error_code"] = e.error_code
                            bean["version"] = service_source.version
                            bean["app_version"] = service_source.version
                            build_infos[service.service_id] = bean
                            continue

                        bean["install_from_cloud"] = True
                        bean["app_detail_url"] = app.describe
                if not app:
                    try:
                        # tenant.enterprise_id / service_source.group_key are Optional[str]; get_rainbond_app declares str
                        app = market_app_service.get_rainbond_app(tenant.enterprise_id,  # type: ignore[arg-type]
                                                                  service_source.group_key)  # type: ignore[arg-type]
                    except RbdAppNotFound:
                        app = None
                    if not bean.get("install_from_cloud"):
                        from console.services.delivery_catalog import catalog_version_available
                        from console.services.delivery_upgrade_source import delivery_upgrade_source
                        group_key = service_source.group_key or ""
                        source_version = service_source.version or ""
                        if not app or not catalog_version_available(group_key, source_version):
                            delivery_app = delivery_upgrade_source.model(
                                str(tenant.enterprise_id or ""), group_key)
                            if delivery_app:
                                app = delivery_app
                    if not app:
                        logger.warning("not found app {0} version {1} in local market".format(
                            service_source.group_key, service_source.version))
                if app:
                    bean["rain_app_name"] = app.app_name
                    bean["details"] = app.details
                    bean["group_key"] = app.app_id
                    if getattr(app, "is_delivery_source", False):
                        bean["is_delivery_source"] = True
                if service_source.version:
                    bean["app_version"] = service_source.version
                    bean["version"] = service_source.version
            cnb_version_policy: dict = {}
            cnb_unavailable_reason = ""
            if bean.get("build_strategy") == "cnb":
                cnb_version_policy, cnb_unavailable_reason = self._get_cnb_version_policy_optional(tenant, service)
                if not cnb_unavailable_reason:
                    # Reading build info must not silently mutate saved component
                    # build envs; saving and building persist reconciled values.
                    build_env_dict = self.reconcile_cnb_build_envs(
                        tenant, service, build_env_dict, cnb_version_policy, validate=False, persist=False)
                    bean["build_env_dict"] = build_env_dict
            if cnb_version_policy:
                bean["cnb_version_policy"] = cnb_version_policy
            if cnb_unavailable_reason:
                bean["cnb_runtime"] = {
                    "state": "unavailable",
                    "ready": False,
                    "message": cnb_unavailable_reason,
                }
                bean["cnb_warning"] = cnb_unavailable_reason
            build_summary = summarize_build_env(service.language, bean.get("build_strategy"), build_env_dict, cnb_version_policy)
            bean["builder_image"] = build_summary.get("builder_image", "")
            bean["yaml_observable"] = build_summary.get("yaml_observable", {})
            bean["start_command_source"] = build_summary.get("start_command_source", "")
            build_infos[service.service_id] = bean
        return build_infos

    def get_not_run_services_request_memory(self, tenant: Tenants, services: Any) -> int:
        if not services or len(services) == 0:
            return 0
        not_run_service_ids: list = []
        memory = 0
        service_ids = [service.service_id for service in services]
        # NOTE: Tenants.enterprise_id is Optional[str]; only forwarded into a request body dict, so None is benign here.
        service_status_list = self.status_multi_service(services[0].service_region, tenant.tenant_name, service_ids,
                                                        tenant.enterprise_id)  # type: ignore[arg-type]
        if service_status_list:
            for status_map in service_status_list:
                if status_map.get("status") in ["undeploy", "closed"]:
                    not_run_service_ids.append(status_map.get("service_id"))
            if not_run_service_ids:
                for service in services:
                    if service.service_id in not_run_service_ids:
                        memory += int(service.min_memory) * int(service.min_node)
        return memory


base_service = BaseService()
