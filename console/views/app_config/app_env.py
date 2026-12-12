# -*- coding: utf8 -*-
"""
  Created on 18/1/15.
"""
import json
import logging
from typing import Any, Tuple

from console.repositories.app import service_repo
from console.repositories.app_config import env_var_repo
from console.services.app_config.env_service import AppEnvVarService
from console.services.app_check_service import supports_cnb_build_strategy
from console.services.operation_log import operation_log_service, Operation
from console.services.service_services import base_service
from console.services.source_build_state_service import source_build_state_service
from console.utils.cnb_build import (CNB_BUILD_ENV_NAMES, compose_build_env_response, sanitize_build_env_dict_for_language,
                                     resolve_build_strategy, normalize_java_cnb_env_dict_for_response,
                                     normalize_java_cnb_env_dict_for_save,
                                     normalize_python_cnb_env_dict_for_response,
                                     normalize_python_cnb_env_dict_for_save,
                                     normalize_php_cnb_env_dict_for_response,
                                     normalize_php_cnb_env_dict_for_save,
                                     normalize_golang_cnb_env_dict_for_response,
                                     normalize_golang_cnb_env_dict_for_save,
                                     normalize_dotnet_cnb_env_dict_for_response,
                                     normalize_dotnet_cnb_env_dict_for_save)
from console.utils.reqparse import parse_item
from console.utils.response import MessageResponse
from console.views.app_config.base import AppBaseView
from django.db import connection
from django.forms.models import model_to_dict
from console.utils.cache_decorators import never_cache
from rest_framework.request import Request
from rest_framework.response import Response
from www.utils.return_message import general_message
from console.exception.main import AbortRequest, ServiceHandleException

logger = logging.getLogger("default")

env_var_service = AppEnvVarService()


class AppEnvView(AppBaseView):
    @staticmethod
    def _get_page_limit(total: int, page: int, page_size: int) -> Tuple[int, int]:
        page = max(page, 1)
        page_size = max(page_size, 1)
        start = (page - 1) * page_size
        return start, min(page_size, max(total - start, 0))

    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        获取组件的环境变量参数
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
            - name: env_type
              description: 环境变量类型[对内环境变量（inner）|对外环境变量（outer）]
              required: true
              type: string
              paramType: query
        """
        env_type = request.GET.get("env_type", None)
        page = int(request.GET.get("page", 1))
        page_size = int(request.GET.get("page_size", 10))
        env_name = request.GET.get("env_name", None)

        if not env_type:
            return Response(general_message(400, "param error", "参数异常"), status=400)
        if env_type not in ("inner", "outer"):
            return Response(general_message(400, "param error", "参数异常"), status=400)
        env_list = []
        if env_type == "inner":
            if env_name:
                # 获取总数
                cursor = connection.cursor()
                cursor.execute("select count(*) from tenant_service_env_var where tenant_id='{0}' and \
                        service_id='{1}' and scope='inner' and attr_name like '%{2}%';".format(
                    self.service.tenant_id, self.service.service_id, env_name))
                env_count = cursor.fetchall()

                total = env_count[0][0]
                start, end = self._get_page_limit(total, page, page_size)
                env_tuples = []
                if end > 0:
                    cursor = connection.cursor()
                    cursor.execute("select ID, tenant_id, service_id, container_port, name, attr_name, \
                            attr_value, is_change, scope, create_time from tenant_service_env_var \
                                where tenant_id='{0}' and service_id='{1}' and scope='inner' and \
                                    attr_name like '%{2}%' order by attr_name LIMIT {3},{4};".format(
                        self.service.tenant_id, self.service.service_id, env_name, start, end))
                    env_tuples = cursor.fetchall()
            else:

                cursor = connection.cursor()
                cursor.execute("select count(*) from tenant_service_env_var where tenant_id='{0}' and service_id='{1}'\
                         and scope='inner';".format(self.service.tenant_id, self.service.service_id))
                env_count = cursor.fetchall()

                total = env_count[0][0]
                start, end = self._get_page_limit(total, page, page_size)
                env_tuples = []
                if end > 0:
                    cursor = connection.cursor()
                    cursor.execute("select ID, tenant_id, service_id, container_port, name, attr_name, attr_value,\
                             is_change, scope, create_time from tenant_service_env_var where tenant_id='{0}' \
                                 and service_id='{1}' and scope='inner' order by attr_name LIMIT {2},{3};".format(
                        self.service.tenant_id, self.service.service_id, start, end))
                    env_tuples = cursor.fetchall()
            if len(env_tuples) > 0:
                for env_tuple in env_tuples:
                    env_dict = dict()
                    env_dict["ID"] = env_tuple[0]
                    env_dict["tenant_id"] = env_tuple[1]
                    env_dict["service_id"] = env_tuple[2]
                    env_dict["container_port"] = env_tuple[3]
                    env_dict["name"] = env_tuple[4]
                    env_dict["attr_name"] = env_tuple[5]
                    env_dict["attr_value"] = env_tuple[6]
                    env_dict["is_change"] = env_tuple[7]
                    env_dict["scope"] = env_tuple[8]
                    env_dict["create_time"] = env_tuple[9]
                    env_list.append(env_dict)
            bean = {"total": total}

        else:
            if env_name:

                cursor = connection.cursor()
                cursor.execute("select count(*) from tenant_service_env_var where tenant_id='{0}' and service_id='{1}'\
                         and scope='outer' and attr_name like '%{2}%';".format(self.service.tenant_id, self.service.service_id,
                                                                               env_name))
                env_count = cursor.fetchall()

                total = env_count[0][0]
                start, end = self._get_page_limit(total, page, page_size)
                env_tuples = []
                if end > 0:
                    cursor = connection.cursor()
                    cursor.execute("select ID, tenant_id, service_id, container_port, name, attr_name, attr_value, is_change, \
                            scope, create_time from tenant_service_env_var where tenant_id='{0}' and service_id='{1}'\
                                 and scope='outer' and attr_name like '%{2}%' order by attr_name LIMIT {3},{4};".format(
                        self.service.tenant_id, self.service.service_id, env_name, start, end))
                    env_tuples = cursor.fetchall()
            else:

                cursor = connection.cursor()
                cursor.execute("select count(*) from tenant_service_env_var where tenant_id='{0}' and service_id='{1}' \
                        and scope='outer';".format(self.service.tenant_id, self.service.service_id))
                env_count = cursor.fetchall()

                total = env_count[0][0]
                start, end = self._get_page_limit(total, page, page_size)
                env_tuples = []
                if end > 0:
                    cursor = connection.cursor()
                    cursor.execute("select ID, tenant_id, service_id, container_port, name, attr_name, attr_value, is_change,\
                             scope, create_time from tenant_service_env_var where tenant_id='{0}' and service_id='{1}'\
                                  and scope='outer' order by attr_name LIMIT {2},{3};".format(
                        self.service.tenant_id, self.service.service_id, start, end))
                    env_tuples = cursor.fetchall()
            if len(env_tuples) > 0:
                for env_tuple in env_tuples:
                    env_dict = dict()
                    env_dict["ID"] = env_tuple[0]
                    env_dict["tenant_id"] = env_tuple[1]
                    env_dict["service_id"] = env_tuple[2]
                    env_dict["container_port"] = env_tuple[3]
                    env_dict["name"] = env_tuple[4]
                    env_dict["attr_name"] = env_tuple[5]
                    env_dict["attr_value"] = env_tuple[6]
                    env_dict["is_change"] = env_tuple[7]
                    env_dict["scope"] = env_tuple[8]
                    env_dict["create_time"] = env_tuple[9]
                    env_list.append(env_dict)
            bean = {"total": total}

        result = general_message(200, "success", "查询成功", bean=bean, list=env_list)
        return Response(result, status=result["code"])

    @never_cache
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        为组件添加环境变量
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
            - name: name
              description: 环境变量说明
              required: false
              type: string
              paramType: form
            - name: attr_name
              description: 环境变量名称 大写
              required: true
              type: string
              paramType: form
            - name: attr_value
              description: 环境变量值
              required: true
              type: string
              paramType: form
            - name: scope
              description: 生效范围 inner(对内),outer(对外)
              required: true
              type: string
              paramType: form
            - name: is_change
              description: 是否可更改 (默认可更改)
              required: false
              type: string
              paramType: form

        """
        name = request.data.get("name", "")
        attr_name = request.data.get("attr_name", "")
        attr_value = request.data.get("attr_value", "")
        scope = request.data.get('scope', "")
        is_change = request.data.get('is_change', True)
        # try:
        if not scope or not attr_name:
            return Response(general_message(400, "params error", "参数异常"), status=400)
        if scope not in ("inner", "outer"):
            return Response(general_message(400, "params error", "scope范围只能是inner或outer"), status=400)
        # NOTE: nick_name is str|None (backlog)
        code, msg, data = env_var_service.add_service_env_var(
            self.tenant, self.service, 0, name, attr_name, attr_value,
            is_change, scope, self.user.nick_name)  # type: ignore[arg-type]
        if code != 200:
            result = general_message(code, "add env error", msg)
            return Response(result, status=code)
        # NOTE: add_service_env_var may return None data (backlog)
        result = general_message(code, msg, "环境变量添加成功", bean=data.to_dict())  # type: ignore[union-attr]
        new_information = env_var_service.json_service_env_var(attr_name=attr_name, attr_value=attr_value, name=name)
        comment = operation_log_service.generate_component_comment(
            operation=Operation.ADD,
            module_name=self.service.service_cname,
            region=self.service.service_region,
            team_name=self.tenant.tenant_name,
            service_alias=self.service.service_alias,
            suffix=" 下的环境变量 {}".format(attr_name))
        operation_log_service.create_component_log(
            user=self.user,
            comment=comment,
            enterprise_id=self.user.enterprise_id,
            team_name=self.tenant.tenant_name,
            app_id=self.app.ID,
            service_alias=self.service.service_alias,
            new_information=new_information)
        return Response(result, status=result["code"])


class AppEnvManageView(AppBaseView):
    @never_cache
    def delete(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        删除组件的某个环境变量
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
            - name: attr_name
              description: 环境变量名称 大写
              required: true
              type: string
              paramType: path

        """
        env_id = kwargs.get("env_id", None)
        if not env_id:
            return Response(general_message(400, "env_id not specify", "环境变量ID未指定"))
        env = env_var_service.delete_env_by_env_id(
            self.tenant, self.service, env_id, self.user.nick_name)  # type: ignore[arg-type]
        old_information = env_var_service.json_service_env_var(
            attr_name=env.attr_name, attr_value=env.attr_value, name=env.name)
        result = general_message(200, "success", "删除成功")
        comment = operation_log_service.generate_component_comment(
            operation=Operation.DELETE,
            module_name=self.service.service_cname,
            region=self.service.service_region,
            team_name=self.tenant.tenant_name,
            service_alias=self.service.service_alias,
            suffix=" 下的环境变量 {}".format(env.attr_name))
        operation_log_service.create_component_log(
            user=self.user,
            comment=comment,
            enterprise_id=self.user.enterprise_id,
            team_name=self.tenant.tenant_name,
            app_id=self.app.ID,
            service_alias=self.service.service_alias,
            old_information=old_information)
        return Response(result, status=result["code"])

    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        获取组件的某个环境变量详情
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
            - name: attr_name
              description: 环境变量名称 大写
              required: true
              type: string
              paramType: path

        """
        attr_name = kwargs.get("attr_name", None)
        if not attr_name:
            return Response(general_message(400, "attr_name not specify", "环境变量名未指定"))
        env = env_var_service.get_env_by_attr_name(self.tenant, self.service, attr_name)

        # NOTE: get_env_by_attr_name may return None (backlog)
        result = general_message(200, "success", "查询成功", bean=model_to_dict(env))  # type: ignore[arg-type]
        return Response(result, status=result["code"])

    @never_cache
    def put(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        修改组件环境变量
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
            - name: env_id
              description: 环境变量ID
              required: true
              type: string
              paramType: path
             - name: name
              description: 环境变量说明
              required: false
              type: string
              paramType: form
            - name: attr_value
              description: 环境变量值
              required: true
              type: string
              paramType: form

        """
        env_id = kwargs.get("env_id", None)
        if not env_id:
            return Response(general_message(400, "env_id not specify", "环境变量ID未指定"))
        name = request.data.get("name", "")
        attr_name = request.data.get("attr_name", None)
        attr_value = request.data.get("attr_value", "")
        env = env_var_repo.get_env_by_ids_and_env_id(self.tenant.tenant_id, self.service.service_id, env_id)
        old_information = env_var_service.json_service_env_var(
            attr_name=env.attr_name, attr_value=env.attr_value, name=env.name)
        new_information = env_var_service.json_service_env_var(attr_name=attr_name or env.attr_name, attr_value=attr_value,
                                                               name=name)
        code, msg, env = env_var_service.update_env_by_env_id(
            self.tenant, self.service, env_id, name, attr_value,
            self.user.nick_name, attr_name=attr_name)  # type: ignore[arg-type]
        if code != 200:
            raise AbortRequest(msg="update value error", msg_show=msg, status_code=code)
        # NOTE: update_env_by_env_id may return None env (backlog)
        result = general_message(200, "success", "更新成功", bean=model_to_dict(env))  # type: ignore[arg-type]
        comment = operation_log_service.generate_component_comment(
            operation=Operation.UPDATE,
            module_name=self.service.service_cname,
            region=self.service.service_region,
            team_name=self.tenant.tenant_name,
            service_alias=self.service.service_alias,
            suffix=" 下的环境变量 {}".format(env.attr_name))  # type: ignore[union-attr]
        operation_log_service.create_component_log(
            user=self.user,
            comment=comment,
            enterprise_id=self.user.enterprise_id,
            team_name=self.tenant.tenant_name,
            app_id=self.app.ID,
            service_alias=self.service.service_alias,
            new_information=new_information,
            old_information=old_information)
        return Response(result, status=result["code"])

    @never_cache
    def patch(self, request: Request, env_id: str, *args: Any, **kwargs: Any) -> MessageResponse:
        """变更环境变量范围"""
        scope = parse_item(request, 'scope', required=True, error="scope is is a required parameter")
        # NOTE: nick_name is str|None (backlog)
        env = env_var_service.patch_env_scope(
            self.tenant, self.service, env_id, scope, self.user.nick_name)  # type: ignore[arg-type]
        # NOTE: env may be None here (deref precedes the `if env:` guard below) (backlog)
        old_information = env_var_service.json_service_env_var(
            attr_name=env.attr_name, attr_value=env.attr_value, name=env.name)  # type: ignore[union-attr]
        if env:
            comment = operation_log_service.generate_component_comment(
                operation=Operation.TRANSFER,
                module_name=self.service.service_cname,
                region=self.service.service_region,
                team_name=self.tenant.tenant_name,
                service_alias=self.service.service_alias,
                suffix=" 下的环境变量 {}".format(env.attr_name))
            operation_log_service.create_component_log(
                user=self.user,
                comment=comment,
                enterprise_id=self.user.enterprise_id,
                team_name=self.tenant.tenant_name,
                app_id=self.app.ID,
                service_alias=self.service.service_alias,
                old_information=old_information)
            return MessageResponse(msg="success", msg_show="更新成功", bean=env.to_dict())
        else:
            return MessageResponse(msg="success", msg_show="更新成功", bean={})


class AppBuildEnvView(AppBaseView):
    @never_cache
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        获取构建组件的环境变量参数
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
            - name: env_type
              description: 环境变量类型[构建运行时环境变量（build)]
              required: true
              type: string
              paramType: query
        """
        # 获取组件构建时环境变量
        build_env_dict = dict()
        build_envs = env_var_service.get_service_build_envs(self.service)
        # NOTE: service.language is str|None (backlog)
        if build_envs and not supports_cnb_build_strategy(self.service.language):  # type: ignore[arg-type]
            for build_env in build_envs:
                if build_env.attr_name in CNB_BUILD_ENV_NAMES:
                    build_env.delete()
                    continue
                if build_env.attr_name == "BUILD_TYPE" and str(build_env.attr_value or "").lower() == "cnb":
                    build_env.delete()
            build_envs = env_var_service.get_service_build_envs(self.service)
        if build_envs:
            for build_env in build_envs:
                build_env_dict[build_env.attr_name] = build_env.attr_value
        build_env_dict = sanitize_build_env_dict_for_language(build_env_dict, self.service.language)
        build_strategy = resolve_build_strategy(getattr(self.service, "build_strategy", ""), build_env_dict)
        build_env_dict = normalize_java_cnb_env_dict_for_response(build_env_dict, self.service.language, build_strategy)
        build_env_dict = normalize_python_cnb_env_dict_for_response(build_env_dict, self.service.language, build_strategy)
        build_env_dict = normalize_php_cnb_env_dict_for_response(build_env_dict, self.service.language, build_strategy)
        build_env_dict = normalize_golang_cnb_env_dict_for_response(build_env_dict, self.service.language, build_strategy)
        build_env_dict = normalize_dotnet_cnb_env_dict_for_response(build_env_dict, self.service.language, build_strategy)
        cnb_version_policy: dict = {}
        cnb_unavailable_reason = ""
        if build_strategy == "cnb":
            try:
                cnb_version_policy = base_service._get_cnb_version_policy(self.tenant, self.service)
                # Reading the page must not pin the current default; saving and
                # building persist the reconciled values.
                build_env_dict = base_service.reconcile_cnb_build_envs(
                    self.tenant, self.service, build_env_dict, cnb_version_policy, validate=False)
            except ServiceHandleException as err:
                if getattr(err, "status_code", None) != 503:
                    raise
                cnb_unavailable_reason = getattr(err, "msg_show", None) or "构建环境尚未就绪，请稍后重试或联系管理员检查镜像准备状态"
                logger.warning("cnb build environment unavailable while loading build envs for service %s: %s",
                               self.service.service_id, cnb_unavailable_reason)
        bean = compose_build_env_response(build_env_dict, build_strategy, cnb_version_policy)
        if cnb_unavailable_reason:
            bean["cnb_runtime"] = {
                "state": "unavailable",
                "ready": False,
                "message": cnb_unavailable_reason,
            }
            bean["cnb_warning"] = cnb_unavailable_reason
        result = general_message(200, "success", "查询成功", bean=bean)
        return Response(result, status=result["code"])

    # 全量更新，build_env_dict必须为包含环境变量
    def put(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """
        修改构建运行时环境变量
        :param request:
        :param args:
        :param kwargs:
        :return:
        """
        raw_request_env_dict = request.data.get("build_env_dict", None)
        build_env_dict = dict(raw_request_env_dict or {}) if isinstance(raw_request_env_dict, dict) else raw_request_env_dict
        if isinstance(build_env_dict, dict):
            build_env_dict.pop("build_strategy", None)
            build_env_dict.pop("cnb_version_policy", None)
            build_env_dict.pop("cnb_runtime", None)
            build_env_dict.pop("cnb_warning", None)
        build_env_dict = sanitize_build_env_dict_for_language(build_env_dict, self.service.language)
        build_envs = env_var_service.get_service_build_envs(self.service)
        current_build_env_dict = {}
        if build_envs:
            for build_env in build_envs:
                current_build_env_dict[build_env.attr_name] = build_env.attr_value
        current_build_env_dict = sanitize_build_env_dict_for_language(current_build_env_dict, self.service.language)
        current_build_strategy = resolve_build_strategy(getattr(self.service, "build_strategy", ""), current_build_env_dict)
        build_env_dict = normalize_java_cnb_env_dict_for_save(build_env_dict, self.service.language, current_build_strategy)
        build_env_dict = normalize_python_cnb_env_dict_for_save(
            build_env_dict, self.service.language, current_build_strategy, current_build_env_dict)
        build_env_dict = normalize_php_cnb_env_dict_for_save(
            build_env_dict, self.service.language, current_build_strategy)
        build_env_dict = normalize_golang_cnb_env_dict_for_save(
            build_env_dict, self.service.language, current_build_strategy)
        build_env_dict = normalize_dotnet_cnb_env_dict_for_save(
            build_env_dict, self.service.language, current_build_strategy)
        if current_build_strategy == "cnb" and build_env_dict:
            build_env_dict = base_service.reconcile_cnb_build_envs(
                self.tenant, self.service, build_env_dict, current_envs=current_build_env_dict)
        # 传入为空，清除
        if not build_env_dict:
            if isinstance(raw_request_env_dict, dict) and raw_request_env_dict and current_build_strategy != "cnb":
                return Response(general_message(200, "success", "设置成功"))
            for build_env in build_envs:
                build_env.delete()
            return Response(general_message(200, "success", "设置成功"))

        # 传入有值，清空再添加
        old_build_env_dict = dict()
        if build_envs:
            for build_env in build_envs:
                old_build_env_dict[build_env.attr_name] = build_env.attr_value
                build_env.delete()
        old_information = json.dumps(old_build_env_dict, ensure_ascii=False)

        if not getattr(self.service, "build_strategy", "").strip() and current_build_strategy == "cnb":
            service_repo.update(self.tenant.tenant_id, self.service.service_id, build_strategy="cnb")
            self.service.build_strategy = "cnb"

        for key, value in list(build_env_dict.items()):
            name = "构建运行时环境变量"
            attr_name = key
            attr_value = value
            is_change = True
            code, msg, data = env_var_service.add_service_build_env_var(self.tenant, self.service, 0, name, attr_name,
                                                                        attr_value, is_change)
            if code != 200:
                continue
        new_build_env_dict = dict()
        new_build_envs = env_var_service.get_service_build_envs(self.service)
        for build_env in new_build_envs:
            new_build_env_dict[build_env.attr_name] = build_env.attr_value

        source_build_state_service.save_user_snapshot(self.service, self.service.language)  # type: ignore[arg-type]
        new_information = json.dumps(new_build_env_dict, ensure_ascii=False)
        result = general_message(200, "success", "环境变量添加成功")
        comment = operation_log_service.generate_component_comment(
            operation=Operation.CHANGE,
            module_name=self.service.service_cname,
            region=self.service.service_region,
            team_name=self.tenant.tenant_name,
            service_alias=self.service.service_alias,
            suffix="的源码构建参数")
        operation_log_service.create_component_log(
            user=self.user,
            comment=comment,
            enterprise_id=self.user.enterprise_id,
            team_name=self.tenant.tenant_name,
            app_id=self.app.ID,
            service_alias=self.service.service_alias,
            old_information=old_information,
            new_information=new_information)
        return Response(result, status=result["code"])
