# -*- coding: utf8 -*-
"""
  Created on 18/2/1.
"""
import json
import logging
from re import split as re_spilt
from typing import Any

from console.serializer import TenantServiceUpdateSerilizer
from console.services.app_config import env_var_service
from console.services.app import app_service
from console.services.app_check_service import (app_check_service, resolve_lang_update_build_strategy,
                                                supports_cnb_build_strategy)
from console.services.enterprise_first_deploy_service import enterprise_first_deploy_service
from console.services.source_build_state_service import source_build_state_service
from console.utils.oauth.oauth_types import support_oauth_type
from console.utils.source_build_state import is_java_maven_language, pick_preferred_language
from console.views.app_config.base import AppBaseView
from console.utils.cache_decorators import never_cache
from django.db import transaction
from rest_framework.request import Request
from rest_framework.response import Response
from www.utils.return_message import general_message

logger = logging.getLogger("default")


class LangUpdate(AppBaseView):
    @never_cache
    def put(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        lang = request.GET.get('lang', None)
        dockerfile_path = request.data.get('dockerfile_path', '')
        if lang:
            prev_lang = (self.service.language or "").strip()
            prev_dockerfile = (getattr(self.service, "dockerfile", "") or "").strip()
            target_lang = lang.strip()
            target_dockerfile = (dockerfile_path or "").strip()
            lang_changed = prev_lang.lower() != target_lang.lower()
            dockerfile_changed = (
                target_lang.lower() == 'dockerfile'
                and bool(target_dockerfile)
                and target_dockerfile != prev_dockerfile
            )
            if not lang_changed and not dockerfile_changed:
                return Response(general_message(200, "更新检测语言成功", "更新检测语言成功"), status=200)

            with transaction.atomic():
                source_build_state_service.save_user_snapshot(self.service, self.service.language)  # type: ignore[arg-type]
                restored = source_build_state_service.restore_language(self.service, target_lang)
                self.service.language = target_lang
                self.service.build_strategy = restored.get("build_strategy") or resolve_lang_update_build_strategy(
                    target_lang, getattr(self.service, "build_strategy", ""))
                if not supports_cnb_build_strategy(target_lang):
                    app_check_service.cleanup_cnb_build_envs(self.tenant, self.service, remove_build_type=True)
                if target_lang.lower() == 'dockerfile':
                    self.service.cmd = ''
                    # 保存 dockerfile_path 到 service 的 dockerfile 字段
                    if target_dockerfile:
                        self.service.dockerfile = target_dockerfile
                    env_var_service.delete_service_build_env(self.tenant, self.service)
                else:
                    self.service.cmd = restored.get("cmd", self.service.cmd) or self.service.cmd
                    app_check_service.cleanup_cnb_build_envs(self.tenant, self.service, remove_build_type=True)
                    env_var_service.delete_service_build_env(self.tenant, self.service)
                    for key, value in restored.get("build_env_dict", {}).items():
                        if value in (None, ""):
                            continue
                        env_var_service.add_service_build_env_var(
                            self.tenant, self.service, 0, key, key, value, True)
                self.service.save()
                if getattr(self.service, "create_status", "") != "complete":
                    target_ports = None
                    if target_lang.lower() == 'dockerfile':
                        dockerfile_ports = restored.get("dockerfile_ports")
                        if isinstance(dockerfile_ports, dict):
                            selected_df = target_dockerfile or getattr(self.service, "dockerfile", "") or ""
                            if selected_df in dockerfile_ports:
                                target_ports = dockerfile_ports[selected_df]
                            elif not selected_df and len(dockerfile_ports) == 1:
                                target_ports = next(iter(dockerfile_ports.values()))
                        elif "ports" in restored:
                            target_ports = restored.get("ports")
                    elif "ports" in restored:
                        target_ports = restored.get("ports")
                    if target_ports is not None:
                        app_check_service.replace_service_check_ports(self.tenant, self.service, target_ports)
            return Response(general_message(200, "更新检测语言成功", "更新检测语言成功"), status=200)
        else:
            return Response(general_message(400, "params error", "参数错误，请求参数应该包含请求的lang"), status=400)


class AppCheck(AppBaseView):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        获取组件检测信息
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
            - name: check_uuid
              description: 检测id
              required: true
              type: string
              paramType: query

        """
        check_uuid = request.GET.get("check_uuid", None)
        if not check_uuid:
            return Response(general_message(400, "params error", "参数错误，请求参数应该包含请求的ID"), status=400)
        code, msg, data = app_check_service.get_service_check_info(self.tenant, self.service.service_region, check_uuid)
        app_check_service.reconcile_service_check_runtime(self.tenant, self.service, data)
        logger.debug("check resp! {0}".format(data))
        if data.get("check_status") == "failure":
            if getattr(self.service, "create_status", "") == "checking":
                self.service.create_status = "check_failed"
                if hasattr(self.service, "save"):
                    self.service.save(update_fields=["create_status"])
            self._report_source_check_failure(check_uuid, data)
        # 如果已创建完成
        if self.service.create_status == "complete":
            service_info = data.get("service_info")
            if service_info is not None and len(service_info) > 1 and is_java_maven_language(
                    service_info[0].get("language")):
                pass
            else:
                app_check_service.update_service_check_info(self.tenant, self.service, data)
            check_brief_info = app_check_service.wrap_service_check_info(self.service, data)
            return Response(general_message(200, "success", "请求成功", bean=check_brief_info))

        service_info_list = data.get("service_info") or []
        if service_info_list and len(service_info_list) < 2:
            # No need to save env, ports and other information for multiple services here.
            logger.debug("start save check info ! {0}".format(self.service.create_status))
            app_check_service.save_service_check_info(self.tenant, self.app.ID, self.service, data)
        elif data.get("check_status") == "success" and service_info_list and is_java_maven_language(
                service_info_list[0].get("language")):
            detected_language = pick_preferred_language(service_info_list[0].get("language"))
            if self.service.language != detected_language:
                self.service.language = detected_language
                self.service.save(update_fields=["language"])
            if service_info_list[0].get("dockerfile_ports"):
                source_build_state_service.save_detected_defaults(
                    self.service,
                    service_info_list[0].get("language"),
                    detected_ports=service_info_list[0].get("ports"),
                    dockerfile_ports=service_info_list[0].get("dockerfile_ports"),
                    auto_ports=[])
        check_brief_info = app_check_service.wrap_service_check_info(self.service, data)
        code_from = self.service.code_from
        if code_from in list(support_oauth_type.keys()):
            for i in check_brief_info["service_info"]:
                if i["type"] == "source_from":
                    result_url = re_spilt("[:,@]", i["value"])
                    if len(result_url) != 2:
                        i["value"] = result_url[0] + '//' + result_url[-2] + result_url[-1]
        result = general_message(200, "success", "请求成功", bean=check_brief_info)
        return Response(result, status=result["code"])

    def _report_source_check_failure(self, check_uuid: str, data: dict) -> None:
        error_infos = data.get("error_infos") or []
        first_error = error_infos[0] if error_infos else {}
        reason = first_error.get("error_info") or first_error.get("solve_advice") or "代码检测失败"
        enterprise_first_deploy_service.safe_report_source_check_failure(
            enterprise_id=self.tenant.enterprise_id,
            tenant_name=self.tenant.tenant_name,
            region_name=self.service.service_region,
            reason=reason,
            service=self.service,
            app_context=enterprise_first_deploy_service.build_service_app_context(self.app),
            source_context={
                "git_url": getattr(self.service, "git_url", ""),
                "code_version": getattr(self.service, "code_version", ""),
                "server_type": getattr(self.service, "server_type", ""),
                "check_uuid": check_uuid,
            })

    @never_cache
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        组件信息检测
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
        user = request.user
        is_again = request.data.get("is_again", False)
        event_id = request.data.get("event_id", "")
        code, msg, service_info = app_check_service.check_service(
            self.tenant, self.service, is_again, event_id, user)  # type: ignore[arg-type]
        if code != 200:
            result = general_message(code, "check service error", msg)
        else:
            result = general_message(200, "success", "操作成功", bean=service_info)
        return Response(result, status=result["code"])


class GetCheckUUID(AppBaseView):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        result = general_message(200, "success", "获取成功", bean={"check_uuid": self.service.check_uuid})
        return Response(result, status=200)


class AppCheckUpdate(AppBaseView):
    @never_cache
    def put(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        组件检测信息修改
        ---
        serializer: TenantServiceUpdateSerilizer
        """
        data = request.data

        serializer = TenantServiceUpdateSerilizer(data=data)
        if not serializer.is_valid():
            result = general_message(400, "{0}".format(serializer.errors), "参数异常")
            return Response(result, status=result["code"])
        params = dict(serializer.data)
        # job 任务策略
        schedule = request.data.get("schedule", "")
        if schedule:
            job_strategy = {
                'schedule': request.data.get("schedule", ""),
            }
            params['job_strategy'] = json.dumps(job_strategy)
        code, msg = app_service.update_check_app(self.tenant, self.service, params, self.user)
        if code != 200:
            return Response(general_message(code, "update service info error", msg), status=code)
        result = general_message(200, "success", "修改成功")
        return Response(result, status=result["code"])
