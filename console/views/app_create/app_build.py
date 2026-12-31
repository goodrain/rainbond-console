# -*- coding: utf8 -*-
"""
  Created on 18/2/1.
"""
import logging
from typing import Any

from console.exception.bcode import ErrComponentBuildFailed
from console.exception.main import (ErrInsufficientResource, ServiceHandleException)
from console.repositories.deploy_repo import deploy_repo
from console.services.app import app_service
from console.services.app_actions import app_manage_service, event_service
from console.services.app_config import (dependency_service, env_var_service, port_service, probe_service, volume_service)
from console.services.app_config.arch_service import arch_service
from console.services.compose_service import compose_service
from console.services.enterprise_first_deploy_service import enterprise_first_deploy_service
from console.services.operation_log import operation_log_service, Operation
from console.views.app_config.base import AppBaseView
from console.views.base import (CloudEnterpriseCenterView, RegionTenantHeaderCloudEnterpriseCenterView)
from django.db import transaction
from console.utils.cache_decorators import never_cache
from rest_framework.request import Request
from rest_framework.response import Response
from www.apiclient.baseclient import HttpClient
from www.utils.return_message import error_message, general_message, get_exception_message

logger = logging.getLogger("default")


class AppBuild(AppBaseView, CloudEnterpriseCenterView):
    @never_cache
    @transaction.atomic
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        组件构建
        ---
        parameters:
            - name: tenantName
              description: 租户名
              required: true
              type: string
              paramType: path
            - name: serviceAlias
              description: 组件别名
              required: true
              type: string
              paramType: path

        """
        probe = None
        is_deploy = request.data.get("is_deploy", True)
        tracker = None
        try:
            # if not check_account_quota(self.user.user_id, self.region.region_name, "deploy"):
            #     raise ServiceHandleException(msg="not enough quota", error_code=20002)
            if self.service.service_source == "third_party":
                is_deploy = False
                # create third component from region
                new_service = app_service.create_third_party_service(
                    self.tenant, self.service, self.user.nick_name)  # type: ignore[arg-type]
            else:
                # 数据中心创建组件
                new_service = app_service.create_region_service(
                    self.tenant, self.service, self.user.nick_name)  # type: ignore[arg-type]

            self.service = new_service

            if is_deploy:
                tracker = enterprise_first_deploy_service.safe_begin_deploy_tracking(
                    enterprise_id=self.tenant.enterprise_id,  # type: ignore[arg-type]
                    tenant_name=self.tenant.tenant_name,
                    region_name=self.service.service_region,
                    deploy_type=enterprise_first_deploy_service.get_deploy_type(
                        self.service.service_source),  # type: ignore[arg-type]
                    operator=self.user.nick_name,  # type: ignore[arg-type]
                    source_language=self.service.language or "",
                    service_id=self.service.service_id,
                    service_alias=self.service.service_alias,
                    service=self.service,
                    trigger="create_and_deploy",
                    attempt_id=enterprise_first_deploy_service.get_attempt_id_from_request(request),
                    app_context=enterprise_first_deploy_service.build_service_app_context(self.app))
                try:
                    arch_service.update_affinity_by_arch(self.service.arch, self.tenant, self.region.region_name, self.service)
                    code, msg, event_id = app_manage_service.deploy(
                        self.tenant, self.service, self.user, oauth_instance=self.oauth_instance)
                    if code != 200:
                        enterprise_first_deploy_service.safe_mark_failure(tracker, reason=msg)
                        result = general_message(code, "deploy app error", msg)
                        return Response(result, status=code)
                    enterprise_first_deploy_service.safe_bind_events(tracker, [event_id])
                except ErrInsufficientResource as e:
                    enterprise_first_deploy_service.safe_mark_failure(tracker, reason=getattr(e, "msg", str(e)))
                    result = general_message(e.error_code, e.msg, e.msg_show)
                    return Response(result, status=e.status_code)
                except ServiceHandleException as e:
                    enterprise_first_deploy_service.safe_mark_failure(tracker, reason=getattr(e, "message", str(e)))
                    raise e
                except Exception as e:
                    enterprise_first_deploy_service.safe_mark_failure(tracker, reason=str(e))
                    logger.exception(e)
                    err = ErrComponentBuildFailed()
                    result = general_message(err.error_code, str(e), err.msg_show)
                    return Response(result, status=400)
                # 添加组件部署关系
                deploy_repo.create_deploy_relation_by_service_id(service_id=self.service.service_id)

            result = general_message(200, "success", "构建成功")
            comment = operation_log_service.generate_component_comment(
                operation=Operation.BUILD,
                module_name=self.service.service_cname,
                region=self.service.service_region,
                team_name=self.tenant.tenant_name,
                service_alias=self.service.service_alias)
            operation_log_service.create_component_log(
                user=self.user,
                comment=comment,
                enterprise_id=self.user.enterprise_id,
                team_name=self.tenant.tenant_name,
                app_id=self.app.ID,
                service_alias=self.service.service_alias)
            return Response(result, status=result["code"])
        except HttpClient.CallApiError as e:
            logger.exception(e)
            if e.status == 403:
                result = general_message(10407, "no cloud permission", get_exception_message(e))
                status = e.status
            elif e.status == 400:
                exc_msg = get_exception_message(e)
                body_text = str(exc_msg.get("body", "") if isinstance(exc_msg, dict) else exc_msg)
                if "k8s component name exists" in body_text or '"code":10106' in body_text or '"code": 10106' in body_text:
                    result = general_message(20802, "k8s component name exists", "组件英文名已存在，请修改组件英文名后重试")
                elif "is exist" in body_text:
                    result = general_message(400, "the service is exist in region", "该组件在数据中心已存在，你可能重复创建？")
                else:
                    result = general_message(400, "call cloud api failure", exc_msg)
                status = e.status
            else:
                result = general_message(400, "call cloud api failure", get_exception_message(e))
                status = 400
        # 删除probe
        # 删除region端数据
        if probe:
            probe_service.delete_service_probe(self.tenant, self.service, probe.probe_id)
        if self.service.service_source != "third_party":
            event_service.delete_service_events(self.service)
            port_service.delete_region_port(self.tenant, self.service)
            volume_service.delete_region_volumes(self.tenant, self.service)
            env_var_service.delete_region_env(self.tenant, self.service)
            dependency_service.delete_region_dependency(self.tenant, self.service)
            app_manage_service.delete_region_service(self.tenant, self.service)
        self.service.create_status = "checked"
        self.service.save()
        return Response(result, status=status)

    def is_need_to_add_default_probe(self) -> bool:
        if self.service.service_source != "source_code":
            return True
        else:
            ports = port_service.get_service_ports(self.service)
            for p in ports:
                if p.container_port == 5000:
                    return False
            return True


class ComposeBuildView(RegionTenantHeaderCloudEnterpriseCenterView):
    @never_cache
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        docker-compose组件检测
        ---
        parameters:
            - name: tenantName
              description: 租户名
              required: true
              type: string
              paramType: path
            - name: group_id
              description: 组ID
              required: true
              type: string
              paramType: path
            - name: compose_id
              description: group_compose ID
              required: true
              type: string
              paramType: form
        """
        probe_map: dict = dict()
        services = None

        try:
            compose_id = request.data.get("compose_id", None)
            if not compose_id:
                return Response(general_message(400, "params error", "参数异常"), status=400)
            group_compose = compose_service.get_group_compose_by_compose_id(compose_id)
            services = compose_service.get_compose_services(compose_id)
            # 数据中心创建组件
            new_app_list = []
            for service in services:
                new_service = app_service.create_region_service(
                    self.tenant, service, self.user.nick_name)  # type: ignore[arg-type]
                new_app_list.append(new_service)
            # NOTE: get_group_compose_by_compose_id may return None; backlog
            group_compose.create_status = "complete"  # type: ignore[union-attr]
            group_compose.save()  # type: ignore[union-attr]
            tracker = None
            if new_app_list:
                tracker = enterprise_first_deploy_service.safe_begin_deploy_tracking(
                    enterprise_id=self.tenant.enterprise_id,  # type: ignore[arg-type]
                    tenant_name=self.tenant.tenant_name,
                    region_name=self.region_name,
                    deploy_type=enterprise_first_deploy_service.DEPLOY_TYPE_DOCKER_COMPOSE,
                    operator=self.user.nick_name,  # type: ignore[arg-type]
                    source_language="docker-compose",
                    trigger="compose_build",
                    attempt_id=enterprise_first_deploy_service.get_attempt_id_from_request(request),
                    app_context=enterprise_first_deploy_service.build_service_app_context(
                        getattr(self, "app", None),
                        component_count=len(new_app_list)),
                    workload_context=enterprise_first_deploy_service.build_docker_compose_workload_context(
                        compose_id=compose_id or "",
                        compose_file_path=getattr(group_compose, "compose_file_path", "") or ""))
            event_ids = []
            service_ids = []
            service_aliases = []
            for s in new_app_list:
                try:
                    code, msg, event_id = app_manage_service.deploy(
                        self.tenant, s, self.user, oauth_instance=self.oauth_instance)
                    if code != 200:
                        enterprise_first_deploy_service.safe_mark_failure(tracker, reason=msg)
                        continue
                    if event_id:
                        event_ids.append(event_id)
                    if getattr(s, "service_id", ""):
                        service_ids.append(s.service_id)
                    if getattr(s, "service_alias", ""):
                        service_aliases.append(s.service_alias)
                except ErrInsufficientResource as e:
                    enterprise_first_deploy_service.safe_mark_failure(tracker, reason=getattr(e, "msg", str(e)))
                    result = general_message(e.error_code, e.msg, e.msg_show)
                    return Response(result, status=e.status_code)
                except Exception as e:
                    enterprise_first_deploy_service.safe_mark_failure(tracker, reason=str(e))
                    logger.exception(e)
                    continue
            enterprise_first_deploy_service.safe_bind_events(
                tracker,
                event_ids,
                service_ids=service_ids,
                service_aliases=service_aliases)

            result = general_message(200, "success", "构建成功")
        except Exception as e:
            logger.exception(e)
            result = error_message(get_exception_message(e))  # type: ignore[attr-defined]
            if services:
                for service in services:
                    if probe_map:
                        probe_id = probe_map.get(service.service_id)
                        probe_service.delete_service_probe(self.tenant, service, probe_id)  # type: ignore[arg-type]
                    event_service.delete_service_events(service)
                    port_service.delete_region_port(self.tenant, service)
                    volume_service.delete_region_volumes(self.tenant, service)
                    env_var_service.delete_region_env(self.tenant, service)
                    dependency_service.delete_region_dependency(self.tenant, service)
                    app_manage_service.delete_region_service(self.tenant, service)
                    service.create_status = "checked"
                    service.save()
            raise e
        return Response(result, status=result["code"])


class CodeBuildLangVersionView(AppBaseView):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        源码构建组件获取构建环境版本。
        ---
        parameters:
            - name: tenantName
              description: 租户名
              required: true
              type: string
              paramType: path
            - name: group_id
              description: 组ID
              required: true
              type: string
              paramType: path
            - name: compose_id
              description: group_compose ID
              required: true
              type: string
              paramType: path
        """
        lang = request.GET.get("lang", "")
        show = request.GET.get("show", "")
        build_strategy = request.GET.get("build_strategy", "")
        data = app_service.get_code_long_build_version(
            self.enterprise.enterprise_id, self.region_name, lang, show, build_strategy)
        result = general_message(200, "success", "查询成功", list=data)
        return Response(result, status=result["code"])
