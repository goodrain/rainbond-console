# -*- coding: utf8 -*-
"""
  Created on 18/2/1.
"""
import json
import logging
import shlex
from typing import Any, Dict, Optional, Tuple

import yaml
from console.utils.vm_restore_attributes import reject_private_vm_attribute
from console.constants import AppConstants
from console.enum.component_enum import ComponentType
from console.exception.bcode import ErrComponentPortExists
from console.exception.main import ErrVolumePath, ServiceHandleException
from console.repositories.app import service_source_repo
from console.repositories.app_config import domain_repo, env_var_repo, port_repo, service_endpoints_repo, tcp_domain
from console.repositories.group import group_repo
from console.repositories.k8s_attribute import k8s_attribute_repo
from console.repositories.oauth_repo import oauth_repo, oauth_user_repo
from console.services.app_config import compile_env_service, env_var_service, label_service, port_service, volume_service
from console.services.source_build_state_service import source_build_state_service
from console.services.vm_login_security import (
    VM_LOGIN_SECRET_ATTRIBUTE_NAMES,
    is_vm_login_log_redacted_attribute_name,
)
from console.services.region_services import region_services
from console.utils import cnb_build as cnb_build_utils
from console.utils.source_build_state import (
    build_compile_env_payload,
    normalize_detected_languages,
    pick_preferred_language,
    read_compile_env_state,
)
from console.utils.oauth.oauth_types import get_oauth_instance
from django.db import transaction
from www.apiclient.regionapi import RegionInvokeApi
from www.models.main import Tenants, TenantServiceInfo, Users

region_api = RegionInvokeApi()
logger = logging.getLogger("default")
CNB_BUILD_ENV_NAMES = cnb_build_utils.CNB_BUILD_ENV_NAMES
extract_cnb_envs_from_runtime_info = cnb_build_utils.extract_cnb_envs_from_runtime_info
PYTHON_SYNCED_ENV_NAMES = (
    "BUILD_PYTHON_PACKAGE_MANAGER",
    "BUILD_AUTO_PROCFILE",
    "START_COMMAND_SOURCE",
)
K8S_SEQUENCE_ATTRIBUTE_NAMES = {"cmd", "args"}


def supports_cnb_build_strategy(language: str) -> bool:
    helper = getattr(cnb_build_utils, "supports_cnb_build_strategy", None)
    if callable(helper):
        return helper(language)

    normalized = getattr(cnb_build_utils, "normalize_language", lambda value: (value or "").replace(".", "").strip().lower())(
        language)
    compact = normalized.replace("-", "").replace("_", "").replace(" ", "")
    if "dockerfile" in normalized:
        return False
    if compact in ("netcore", "dotnet", "dotnetcore"):
        return True
    policy_helper = getattr(cnb_build_utils, "get_cnb_policy_definition", None)
    return callable(policy_helper) and policy_helper(language) is not None


def resolve_lang_update_build_strategy(language: str, service_build_strategy: str = "") -> str:
    helper = getattr(cnb_build_utils, "resolve_lang_update_build_strategy", None)
    if callable(helper):
        return helper(language, service_build_strategy)

    current = (service_build_strategy or "").strip().lower()
    if supports_cnb_build_strategy(language):
        return current or "cnb"
    return ""


class AppCheckService(object):
    DETECTED_DEFAULT_MEMORY_FALLBACK = 128
    DETECTED_DEFAULT_MEMORY_ALIGN_STEP = 32
    DETECTED_DEFAULT_CPU_MILLI = 500
    JAVA_DEFAULT_MEMORY = 1024

    @staticmethod
    def _effective_language(language: str) -> str:
        return pick_preferred_language(language) or language

    @staticmethod
    def _is_java_build_language(language: str) -> bool:
        policy = cnb_build_utils.get_cnb_policy_definition(language)
        return bool(policy and policy.get("policy_key") == "java")

    def normalize_detected_default_resources(self, service_info: dict) -> dict:
        memory = service_info.get("memory", self.DETECTED_DEFAULT_MEMORY_FALLBACK)
        normalized_memory = memory - memory % self.DETECTED_DEFAULT_MEMORY_ALIGN_STEP
        if self._is_java_build_language(service_info.get("language", "")):
            normalized_memory = max(normalized_memory, self.JAVA_DEFAULT_MEMORY)
        return {
            "min_memory": normalized_memory,
            "min_cpu": self.DETECTED_DEFAULT_CPU_MILLI,
        }

    @staticmethod
    def _uses_java_cnb_build_envs(service: TenantServiceInfo) -> bool:
        if str(getattr(service, "build_strategy", "") or "").strip().lower() != "cnb":
            return False
        policy = cnb_build_utils.get_cnb_policy_definition(service.language)
        return bool(policy and policy.get("policy_key") == "java")

    @staticmethod
    def _normalize_java_cnb_envs_for_save(service: TenantServiceInfo, envs: Optional[list]) -> Optional[list]:
        if not envs or not AppCheckService._uses_java_cnb_build_envs(service):
            return envs

        env_dict = {env["name"]: env.get("value", "") for env in envs if env.get("name")}
        normalized_env_dict = cnb_build_utils.normalize_java_cnb_env_dict_for_save(env_dict, service.language,
                                                                                   service.build_strategy)
        if normalized_env_dict == env_dict:
            return envs
        return [{"name": name, "value": value} for name, value in normalized_env_dict.items()]

    def __get_service_region_type(self, service_source: str) -> Optional[str]:  # type: ignore[return]
        # NOTE: implicit None fall-through for unknown service_source (e.g. MARKET,
        # DOCKER_COMPOSE). Return is Optional; downstream stores it into body dict.
        if service_source == AppConstants.SOURCE_CODE:
            return "sourcecode"
        elif service_source == AppConstants.DOCKER_RUN or service_source == AppConstants.DOCKER_IMAGE:
            return "docker-run"
        elif service_source == AppConstants.THIRD_PARTY:
            return "third-party-service"
        elif service_source == AppConstants.PACKAGE_BUILD:
            return "package_build"
        elif service_source == AppConstants.VM_RUN:
            return "vm-run"

    def check_service(self, tenant: Tenants, service: TenantServiceInfo, is_again: bool, event_id: str,
                      user: Optional[Users] = None) -> Tuple[int, str, Optional[dict]]:
        body: dict = dict()
        body["tenant_id"] = tenant.tenant_id
        # NOTE: service_source is a null=True CharField (str | None); helper expects
        # str. Runtime value is "" by default, never None in practice.
        body["source_type"] = self.__get_service_region_type(service.service_source)  # type: ignore[arg-type]
        effective_build_strategy = getattr(service, "build_strategy", "") or ("cnb" if not is_again else "")
        # source_body may hold null=True model fields (docker_cmd/git_url) → str | None.
        source_body: Optional[str] = ""
        service_source = service_source_repo.get_service_source(tenant.tenant_id, service.service_id)
        # user_name/password may be populated from null=True model fields (str | None).
        user_name: Optional[str] = ""
        password: Optional[str] = ""
        service.service_source = self.__get_service_source(service)
        if service_source:
            user_name = service_source.user_name
            password = service_source.password
        if service.service_source == AppConstants.PACKAGE_BUILD:
            sb = {
                "server_type": service.server_type,
                "repository_url": "/grdata/package_build/components/" + service.service_id + "/events/" + event_id,
                "branch": "",
                "user": "",
                "password": "",
                "tenant_id": tenant.tenant_id,
                "build_strategy": effective_build_strategy,
            }
            source_body = json.dumps(sb)
        if service.service_source == AppConstants.SOURCE_CODE:
            if service.oauth_service_id:
                try:
                    # NOTE: oauth_service_id is an IntegerField used as a str identifier
                    # (.ID-as-str pattern); repo expects str.
                    oauth_service = oauth_repo.get_oauth_services_by_service_id(
                        service.oauth_service_id)  # type: ignore[arg-type]
                    # NOTE: user is Optional[Users]; SOURCE_CODE+oauth flow assumes a
                    # logged-in user. Potential latent None-bug if user is None here.
                    # user_id/oauth_service_id are int (AutoField/IntegerField) used as
                    # str identifiers; repo expects str.
                    oauth_user = oauth_user_repo.get_user_oauth_by_user_id(
                        service_id=service.oauth_service_id,  # type: ignore[arg-type]
                        user_id=user.user_id)  # type: ignore[union-attr,arg-type]
                except Exception as e:
                    logger.debug(e)
                    return 400, "未找到oauth服务, 请检查该服务是否存在且属于开启状态", None
                if oauth_user is None:
                    return 400, "未成功获取第三方用户信息", None

                try:
                    # NOTE: oauth_service is Optional[OAuthServices]; if the repo lookup
                    # returned None this raises AttributeError, caught below as 400.
                    # Potential latent None-bug (no explicit None guard before access).
                    instance = get_oauth_instance(
                        oauth_service.oauth_type,  # type: ignore[union-attr]
                        oauth_service, oauth_user)
                except Exception as e:
                    logger.debug(e)
                    return 400, "未找到OAuth服务", None
                if not instance.is_git_oauth():
                    return 400, "该OAuth服务不是代码仓库类型", None
                tenant = Tenants.objects.get(tenant_name=tenant.tenant_name)
                try:
                    service_code_clone_url = instance.get_clone_url(service.git_url)
                except Exception as e:
                    logger.debug(e)
                    return 400, "Access Token 已过期", None
            else:
                service_code_clone_url = service.git_url
            sb = {
                "server_type": service.server_type,
                "repository_url": service_code_clone_url,
                "branch": service.code_version,
                "user": user_name,
                "password": password,
                "tenant_id": tenant.tenant_id,
                "build_strategy": effective_build_strategy,
            }
            source_body = json.dumps(sb)
        elif service.service_source == AppConstants.DOCKER_RUN or service.service_source == AppConstants.DOCKER_IMAGE:
            source_body = service.docker_cmd
        elif service.service_source == AppConstants.THIRD_PARTY:
            # endpoints信息
            service_endpoints = service_endpoints_repo.get_service_endpoints_by_service_id(service.service_id).first()
            if service_endpoints and service_endpoints.endpoints_type == "discovery":
                source_body = service_endpoints.endpoints_info
        elif service.service_source == AppConstants.VM_RUN:
            source_body = service.git_url

        body["username"] = user_name
        body["password"] = password
        body["source_body"] = source_body
        body["namespace"] = tenant.namespace
        service_arch = (getattr(service, "arch", "") or "").strip()
        if service_arch:
            body["arch"] = service_arch
        res, body = region_api.service_source_check(service.service_region, tenant.tenant_name, body)
        # NOTE: service_source_check returns Optional[dict]; success path always
        # yields a body. Invariant assumed (region returns 200 -> non-None body).
        bean = body["bean"]  # type: ignore[index]
        service.check_uuid = bean["check_uuid"]
        service.check_event_id = bean["event_id"]
        # 更新创建状态
        if not is_again:
            service.create_status = "checking"
        service.save()
        bean = dict()
        bean.update(service.to_dict())
        bean.update({"user_name": user_name, "password": password})
        bean.update(self.__wrap_check_service(service))
        return 200, "success", bean

    def __get_service_source(self, service: TenantServiceInfo) -> str:
        if service.service_source:
            return service.service_source
        else:
            if service.category == "application":
                return AppConstants.SOURCE_CODE
            if service.category == "app_publish":
                return AppConstants.MARKET
            if service.category == "package":
                return AppConstants.PACKAGE_BUILD
            if service.language == "docker-compose":
                return AppConstants.DOCKER_COMPOSE
            if service.language == "docker-image":
                return AppConstants.DOCKER_IMAGE
            return AppConstants.DOCKER_RUN

    def __wrap_check_service(self, service: TenantServiceInfo) -> dict:
        return {
            "service_code_from": service.code_from,
            "service_code_clone_url": service.git_url,
            "service_code_version": service.code_version,
        }

    def get_service_check_info(self, tenant: Tenants, region: str, check_uuid: str) -> Tuple[int, str, dict]:
        rt_msg: dict = dict()
        try:
            res, body = region_api.get_service_check_info(region, tenant.tenant_name, check_uuid)
            # NOTE: get_service_check_info returns Optional[dict]; success path yields
            # a non-None body. Invariant assumed.
            bean = body["bean"]  # type: ignore[index]
            if not bean["check_status"]:
                bean["check_status"] = "checking"
            bean["check_status"] = bean["check_status"].lower()
            rt_msg = bean
        except region_api.CallApiError as e:
            rt_msg["error_infos"] = [{
                "error_type": "api invoke error",
                "solve_advice": "重新尝试",
                "error_info": "{}".format(getattr(e, "msg", getattr(e, "message", str(e))))
            }]
            rt_msg["check_status"] = "failure"
            rt_msg["service_info"] = []
            logger.exception(e)

        return 200, "success", rt_msg

    def update_service_check_info(self, tenant: Tenants, service: TenantServiceInfo, data: dict) -> None:
        if data["check_status"] != "success":
            return
        sid = None
        try:
            sid = transaction.savepoint()
            # NOTE: service.language is a null=True CharField (str | None);
            # _effective_language tolerates falsy values via `or`.
            source_build_state_service.save_user_snapshot(
                service, self._effective_language(service.language))  # type: ignore[arg-type]
            # 删除原有build类型env，保存新检测build类型env
            self.upgrade_service_env_info(tenant, service, data)
            # 重新检测后对端口做加法
            try:
                self.add_service_check_port(tenant, service, data)
            except ErrComponentPortExists:
                logger.info("skip duplicate component port while applying source check result")
            raw_language = data["service_info"][0]["language"]
            lang = self._effective_language(raw_language)
            if lang == "dockerfile" or lang == "static":
                service.cmd = ""
            elif service.service_source == AppConstants.SOURCE_CODE:
                service.cmd = "start web"
            service.language = lang
            service.build_strategy = resolve_lang_update_build_strategy(lang, getattr(service, "build_strategy", ""))
            service.save()
            primary_snapshot = source_build_state_service.build_snapshot(
                service,
                language=lang,
                compile_env_payload=compile_env_service.get_service_default_env_by_language(lang))
            source_build_state_service.save_detected_defaults(
                service,
                raw_language,
                primary_snapshot=primary_snapshot,
                detected_ports=data["service_info"][0].get("ports"),
                dockerfile_ports=data["service_info"][0].get("dockerfile_ports"))
            transaction.savepoint_commit(sid)
        except Exception as e:
            logger.exception(e)
            if sid:
                transaction.savepoint_rollback(sid)
            raise ServiceHandleException(
                status_code=400, msg="handle check service code info failure", msg_show="处理检测结果失败")

    def reconcile_service_check_runtime(self, tenant: Tenants, service: TenantServiceInfo, data: dict) -> None:
        """Overlay automatic cached detection with the current policy for display/save.

        This does not overwrite an existing explicit build configuration or the
        historical code-check record, which may be shared by a multi-module check.
        """
        from console.services.service_services import base_service
        for info in data.get("service_info") or []:
            runtime = info.get("runtime_info") or {}
            if runtime.get("version_source") != "default":
                continue
            language = runtime.get("language") or info.get("language") or service.language
            definition = cnb_build_utils.get_cnb_policy_definition(language)
            if not definition:
                continue
            summary = base_service._get_cnb_version_policy(tenant, service, language=language)
            envs = cnb_build_utils.reconcile_cnb_runtime_envs(
                language,
                extract_cnb_envs_from_runtime_info(runtime),
                summary,
                validate=False,
                prefer_allowed_default=True)
            version = envs.get(cnb_build_utils.CNB_RUNTIME_ENV_KEYS[definition["policy_key"]][0])
            if version:
                runtime["language_version"] = version
                for env in info.get("envs") or []:
                    if env.get("name") in cnb_build_utils.CNB_RUNTIME_ENV_KEYS[definition["policy_key"]]:
                        env["value"] = version
            runtime["cnb_runtime"] = summary.get(definition["policy_key"], {}).get(definition["runtime_key"], {})

    def save_service_check_info(self, tenant: Tenants, app_id: str, service: TenantServiceInfo, data: dict) -> None:
        # save the detection properties but does not throw any exception.
        logger.info("[compose-debug] save_service_check_info called, check_status={0}, create_status={1}".format(
            data.get("check_status"), service.create_status))
        if data["check_status"] == "success" and service.create_status in ("checking", "check_failed"):
            logger.debug("checking service info install,save info into database")
            service_info_list = data["service_info"]
            logger.info("[compose-debug] service_info_list length={0}, keys={1}".format(
                len(service_info_list), list(service_info_list[0].keys()) if service_info_list else "empty"))
            sid = None
            try:
                sid = transaction.savepoint()
                if service.extend_method != "vm":
                    self.save_service_info(tenant, service, service_info_list[0])
                # save service info, checked 表示检测完成
                service.create_status = "checked"
                service.save()
                transaction.savepoint_commit(sid)
            except Exception as e:
                if sid:
                    transaction.savepoint_rollback(sid)
                logger.exception(e)

    def upgrade_service_env_info(self, tenant: Tenants, service: TenantServiceInfo, data: dict) -> None:
        # 更新构建时环境变量
        if data["check_status"] == "success":
            service_info_list = data["service_info"]
            self.upgrade_service_info(tenant, service, service_info_list[0])

    def add_service_check_port(self, tenant: Tenants, service: TenantServiceInfo, data: dict) -> None:
        # 更新构建时环境变量
        if data["check_status"] == "success":
            service_info_list = data["service_info"]
            self.add_check_ports(tenant, service, service_info_list[0])

    def add_check_ports(self, tenant: Tenants, service: TenantServiceInfo, check_service_info: dict) -> None:
        service_info = check_service_info
        ports = service_info.get("ports", None)
        if not ports:
            return
        # 更新构建时环境变量
        self.__save_check_port(tenant, service, ports)

    def upgrade_service_info(self, tenant: Tenants, service: TenantServiceInfo, check_service_info: dict) -> None:
        service_info = check_service_info
        envs = service_info["envs"]
        # 更新构建时环境变量
        self.__upgrade_env(tenant, service, envs)
        self.sync_cnb_build_envs(tenant, service, service_info)

    def __save_check_port(self, tenant: Tenants, service: TenantServiceInfo, ports: list) -> None:
        if not ports:
            return
        for port in ports:
            code, msg, port_data = port_service.add_service_port(tenant, service, int(port["container_port"]), port["protocol"],
                                                                 service.service_alias.upper() + str(port["container_port"]))
            if code != 200:
                logger.error("save service check info port error {0}".format(msg))

    def __upgrade_env(self, tenant: Tenants, service: TenantServiceInfo, envs: list) -> None:
        if envs:
            # 删除原有的build类型环境变量
            env_var_service.delete_service_build_env(tenant, service)
            SENSITIVE_ENV_NAMES = ('TENANT_ID', 'SERVICE_ID', 'TENANT_NAME', 'SERVICE_NAME', 'SERVICE_VERSION', 'MEMORY_SIZE',
                                   'SERVICE_EXTEND_METHOD', 'SLUG_URL', 'DEPEND_SERVICE', 'REVERSE_DEPEND_SERVICE', 'POD_ORDER',
                                   'PATH', 'PORT', 'POD_NET_IP', 'LOG_MATCH')
            for env in envs:
                if env["name"] in SENSITIVE_ENV_NAMES:
                    continue
                # BUILD_开头的env保存为build类型的环境变量
                elif env["name"].startswith("BUILD_"):
                    code, msg, data = env_var_service.add_service_build_env_var(tenant, service, 0, env["name"], env["name"],
                                                                                env["value"], True)
                    if code != 200:
                        logger.error("save service check info env error {0}".format(msg))

    @staticmethod
    def _is_image_command_source(service: TenantServiceInfo) -> bool:
        return getattr(service, "service_source", "") in (
            AppConstants.DOCKER_RUN,
            AppConstants.DOCKER_IMAGE,
            AppConstants.DOCKER_COMPOSE,
        )

    @staticmethod
    def _format_shell_tokens(tokens: Any) -> str:
        if isinstance(tokens, str):
            return tokens.strip()
        if not isinstance(tokens, (list, tuple)):
            return ""
        parts = [str(item) for item in tokens if item is not None and str(item) != ""]
        if not parts:
            return ""
        return " ".join(shlex.quote(part) for part in parts)

    def save_service_info(self, tenant: Tenants, service: TenantServiceInfo, check_service_info: dict) -> None:
        service_info = check_service_info
        logger.info("[compose-debug] save_service_info called for service={0}, all keys={1}".format(
            service.service_cname, list(service_info.keys())))
        raw_language = service_info.get("language", "")
        service.language = self._effective_language(raw_language)
        service.build_strategy = resolve_lang_update_build_strategy(
            service.language, getattr(service, "build_strategy", ""))
        normalized_resources = self.normalize_detected_default_resources(service_info)
        service.min_memory = normalized_resources["min_memory"]
        service.min_cpu = normalized_resources["min_cpu"]
        # Set the deployment type based on the test results
        logger.debug("save svc extend_method {0}".format(
            service_info.get("service_type", ComponentType.stateless_multiple.value)))
        service.extend_method = service_info.get("service_type", ComponentType.stateless_multiple.value)
        is_image_source = self._is_image_command_source(service)
        args = service_info.get("args", None)
        logger.info("[compose-debug] service={0}, args={1}".format(service.service_cname, args))
        if is_image_source:
            # Image-based components use K8s attributes (cmd/args/workingDir) as
            # the single source of truth; never dual-write legacy service.cmd.
            service.cmd = ""
            if args:
                self.__save_k8s_attribute(tenant, service, "args", args, save_type="yaml")
            else:
                self.__delete_k8s_attribute(service, "args")
        elif args:
            service.cmd = " ".join(args)
        else:
            service.cmd = ""
        image = service_info.get("image", None)
        if image:
            service_image = image["name"] + ":" + image["tag"]
            service.image = service_image
            service.version = image["tag"]
        envs = self._normalize_java_cnb_envs_for_save(service, service_info.get("envs", None))
        ports = service_info.get("ports", None)
        volumes = service_info.get("volumes", None)
        service_runtime_os = service_info.get("os", "linux")
        if service_runtime_os == "windows":
            label_service.set_service_os_label(tenant, service, service_runtime_os)
        self.__save_compile_env(tenant, service, service.language)
        # save env
        self.__save_env(tenant, service, envs)
        self.sync_cnb_build_envs(tenant, service, service_info)
        effective_auto_ports = self._effective_check_ports(service, ports)
        source_build_state_service.save_detected_defaults(
            service,
            raw_language,
            primary_snapshot=source_build_state_service.build_snapshot(service, language=service.language),
            detected_ports=ports,
            dockerfile_ports=service_info.get("dockerfile_ports"),
            auto_ports=effective_auto_ports)
        self.__save_port(tenant, service, ports)
        self.__save_volume(tenant, service, volumes)
        # save entrypoint as K8s command via ComponentK8sAttribute
        command = service_info.get("command", None)
        logger.info("[compose-debug] service={0}, command={1}".format(service.service_cname, command))
        if command:
            self.__save_k8s_command(tenant, service, command)
        elif is_image_source:
            self.__delete_k8s_attribute(service, "cmd")
        # save working_dir as K8s workingDir via ComponentK8sAttribute
        working_dir = service_info.get("working_dir", "")
        logger.info("[compose-debug] service={0}, working_dir={1}".format(service.service_cname, working_dir))
        if working_dir:
            self.__save_k8s_attribute(tenant, service, "workingDir", working_dir, save_type="string")
        elif is_image_source:
            self.__delete_k8s_attribute(service, "workingDir")

    def __save_compile_env(self, tenant: Tenants, service: TenantServiceInfo, language: str) -> None:
        # 删除原有 compile env
        logger.debug("save tenant {0} compile service env {1}".format(tenant.tenant_name, service.service_cname))
        current_compile_env = compile_env_service.get_service_compile_env(service)
        _, state = read_compile_env_state(current_compile_env.user_dependency if current_compile_env else None)
        compile_env_service.delete_service_compile_env(service)
        if not language:
            # NOTE: original code assigns bool False to a str-typed local to force a
            # falsy language payload downstream. Behavior preserved.
            language = False  # type: ignore[assignment]
        check_dependency = {
            "language": language,
        }
        check_dependency_json = json.dumps(check_dependency)
        # 添加默认编译环境
        user_dependency = compile_env_service.get_service_default_env_by_language(language)
        user_dependency_json = json.dumps(build_compile_env_payload(user_dependency, state))
        compile_env_service.save_compile_env(service, language, check_dependency_json, user_dependency_json)

    def __save_env(self, tenant: Tenants, service: TenantServiceInfo, envs: Optional[list]) -> None:
        if envs:
            uses_java_cnb_build_envs = self._uses_java_cnb_build_envs(service)
            # 删除原有env
            env_var_service.delete_service_env(tenant, service)
            # 删除原有的build类型环境变量
            env_var_service.delete_service_build_env(tenant, service)
            SENSITIVE_ENV_NAMES = ('TENANT_ID', 'SERVICE_ID', 'TENANT_NAME', 'SERVICE_NAME', 'SERVICE_VERSION', 'MEMORY_SIZE',
                                   'SERVICE_EXTEND_METHOD', 'SLUG_URL', 'DEPEND_SERVICE', 'REVERSE_DEPEND_SERVICE', 'POD_ORDER',
                                   'PATH', 'POD_NET_IP')
            for env in envs:
                is_java_cnb_build_env = False
                if uses_java_cnb_build_envs:
                    is_java_cnb_build_env = env["name"] in cnb_build_utils.JAVA_CNB_BP_KEYS
                if env["name"] in SENSITIVE_ENV_NAMES:
                    continue
                # BUILD_开头的env保存为build类型的环境变量
                elif env["name"].startswith("BUILD_") or is_java_cnb_build_env:
                    code, msg, data = env_var_service.add_service_build_env_var(tenant, service, 0, env["name"], env["name"],
                                                                                env["value"], True)
                    if code != 200:
                        logger.error("save service check info env error {0}".format(msg))
                else:
                    code, msg, env_data = env_var_service.add_service_env_var(tenant, service, 0, env["name"], env["name"],
                                                                              env["value"], True, "inner")
                    if code != 200:
                        logger.error("save service check info env error {0}".format(msg))

    @staticmethod
    def _effective_check_ports(service: TenantServiceInfo, ports: Optional[list]) -> list:
        normalized = []
        if ports:
            for port in ports:
                protocol = port.get("protocol", "tcp")
                if protocol not in ["tcp", "udp", "http"]:
                    protocol = "tcp"
                normalized.append({
                    "container_port": int(port["container_port"]),
                    "protocol": protocol,
                })
        elif service.service_source in [AppConstants.SOURCE_CODE, AppConstants.PACKAGE_BUILD]:
            normalized.append({"container_port": 5000, "protocol": "http"})
        return normalized

    @staticmethod
    def _cleanup_draft_port_artifacts(tenant: Tenants, service: TenantServiceInfo) -> None:
        if getattr(service, "create_status", "") == "complete":
            return
        existing_ports = list(port_repo.get_service_ports(tenant.tenant_id, service.service_id) or [])
        for existing_port in existing_ports:
            env_var_repo.delete_service_env_by_port(tenant.tenant_id, service.service_id, existing_port.container_port)
        domain_repo.delete_service_domain(service.service_id)
        tcp_domain.delete_service_tcp_domain(service.service_id)
        port_service.delete_service_port(tenant, service)

    @staticmethod
    def _port_signature(ports: list) -> set:
        sig = set()
        for item in ports or []:
            if isinstance(item, dict):
                port_num = int(item["container_port"])
                proto = str(item.get("protocol") or "tcp").strip().lower() or "tcp"
            else:
                port_num = int(item.container_port)
                proto = str(getattr(item, "protocol", "") or "tcp").strip().lower() or "tcp"
            sig.add((port_num, proto))
        return sig

    def replace_service_check_ports(self, tenant: Tenants, service: TenantServiceInfo,
                                    ports: Optional[list]) -> Optional[Tuple[int, str]]:
        if not tenant or not service:
            return None
        if getattr(service, "create_status", "") == "complete":
            return 200, "skipped"

        recorded_auto = source_build_state_service.get_auto_ports(service)
        current_ports = list(port_repo.get_service_ports(tenant.tenant_id, service.service_id) or [])
        if recorded_auto is not None:
            if self._port_signature(current_ports) != self._port_signature(recorded_auto):
                logger.info("skip auto port replacement because user customized draft ports for service %s", service.service_id)
                return 200, "preserved"

        effective_ports = self._effective_check_ports(service, ports)
        app = group_repo.get_by_service_id(tenant.tenant_id, service.service_id)
        region_info = region_services.get_enterprise_region_by_region_name(
            tenant.enterprise_id, service.service_region)  # type: ignore[arg-type]

        with transaction.atomic():
            self._cleanup_draft_port_artifacts(tenant, service)
            for port in effective_ports:
                container_port = int(port["container_port"])
                protocol = port["protocol"]
                k8s_name = service.k8s_component_name if getattr(service, "k8s_component_name", None) else None
                code, msg, port_data = port_service.add_service_port(
                    tenant, service, container_port, protocol,
                    service.service_alias.upper() + str(container_port), True, True,
                    k8s_service_name=k8s_name)
                if code != 200 or port_data is None:
                    status_code = code if isinstance(code, int) and 400 <= code < 600 else 500
                    raise ServiceHandleException(
                        msg="replace draft port failed: {0}".format(msg),
                        msg_show=msg or "更新组件端口失败",
                        status_code=status_code)
                if not ports and container_port == 5000 and (service.language or "").strip().lower() == "php":
                    env_code, env_msg, _ = env_var_service.add_service_env_var(
                        tenant, service, 5000, "端口", "PORT", 5000, False, scope="outer")
                    if env_code not in (200, 412):
                        raise ServiceHandleException(
                            msg="save php default PORT env failed: {0}".format(env_msg),
                            msg_show=env_msg or "更新组件端口环境变量失败",
                            status_code=500)
                if region_info:
                    open_result = port_service.defalut_open_outer(tenant, service, region_info, port_data, app)
                    if isinstance(open_result, tuple) and len(open_result) >= 2 and open_result[0] != 200:
                        err_code, err_msg = open_result[0], open_result[1]
                        status_code = err_code if isinstance(err_code, int) and 400 <= err_code < 600 else 500
                        raise ServiceHandleException(
                            msg="open default outer port failed: {0}".format(err_msg),
                            msg_show=str(err_msg) or "创建默认访问地址失败",
                            status_code=status_code)
            source_build_state_service.save_auto_ports(service, effective_ports)
        return 200, "success"

    def __save_port(self, tenant: Tenants, service: TenantServiceInfo,
                    ports: Optional[list]) -> Optional[Tuple[int, str]]:
        app = group_repo.get_by_service_id(tenant.tenant_id, service.service_id)
        if not tenant or not service:
            return None
        if ports:
            # delete ports (and stale draft domains/port envs) before add
            if getattr(service, "create_status", "") != "complete":
                self._cleanup_draft_port_artifacts(tenant, service)
            else:
                port_service.delete_service_port(tenant, service)
            # NOTE: enterprise_id is a null=True CharField (str | None); callee expects
            # str. Runtime value defaults to "" (set on tenant creation).
            region_info = region_services.get_enterprise_region_by_region_name(
                tenant.enterprise_id, service.service_region)  # type: ignore[arg-type]
            for port in ports:
                if port["protocol"] not in ["tcp", "udp", "http"]:
                    port["protocol"] = "tcp"
                code, msg, port_data = port_service.add_service_port(
                    tenant, service, int(port["container_port"]), port["protocol"],
                    service.service_alias.upper() + str(port["container_port"]), True, True,
                    k8s_service_name=service.k8s_component_name if service.k8s_component_name else None)
                if code != 200:
                    logger.error("save service check info port error {0}".format(msg))
                try:
                    port_service.defalut_open_outer(tenant, service, region_info, port_data, app)
                except Exception as e:
                    logger.error("defalut_open_outer failed: {0}".format(e))
        else:
            if service.service_source in [AppConstants.SOURCE_CODE, AppConstants.PACKAGE_BUILD]:
                if getattr(service, "create_status", "") != "complete":
                    self._cleanup_draft_port_artifacts(tenant, service)
                else:
                    port_service.delete_service_port(tenant, service)
                _, _, t_port = port_service.add_service_port(tenant, service, 5000, "http",
                                                             service.service_alias.upper() + str(5000), True, True)
                if (service.language or "").strip().lower() == "php":
                    code, msg, env = env_var_service.add_service_env_var(
                        tenant, service, 5000, "端口", "PORT", 5000, False, scope="outer")
                    if code not in (200, 412):
                        logger.error("save php default PORT env error {0}".format(msg))
                # NOTE: enterprise_id is null=True (str | None); callee expects str.
                region_info = region_services.get_enterprise_region_by_region_name(
                    tenant.enterprise_id, service.service_region)  # type: ignore[arg-type]
                if not region_info:
                    logger.error("get region {0} from enterprise {1} failure".format(tenant.enterprise_id,
                                                                                     service.service_region))
                try:
                    port_service.defalut_open_outer(tenant, service, region_info, t_port, app)
                except Exception as e:
                    logger.error("defalut_open_outer failed: {0}".format(e))

        return 200, "success"

    def __save_volume(self, tenant: Tenants, service: TenantServiceInfo, volumes: Optional[list]) -> None:
        if volumes:
            volume_service.delete_service_volumes(service)
            index = 0
            for volume in volumes:
                index += 1
                volume_name = service.service_alias.upper() + "_" + str(index)
                if "file_content" in list(volume.keys()):
                    volume_service.add_service_volume(tenant, service, volume["volume_path"], volume["volume_type"],
                                                      volume_name, volume["file_content"], mode=volume.get("mode"))
                else:
                    settings = {}
                    settings["volume_capacity"] = volume["volume_capacity"]
                    try:
                        volume_service.add_service_volume(tenant, service, volume["volume_path"], volume["volume_type"],
                                                          volume_name, None, settings)
                    except ErrVolumePath:
                        logger.warning("Volume Path {0} error".format(volume["volume_path"]))

    def __save_k8s_command(self, tenant: Tenants, service: TenantServiceInfo, command: Any) -> None:
        """Save entrypoint as K8s command via ComponentK8sAttribute."""
        self.__save_k8s_attribute(tenant, service, "cmd", command, save_type="yaml")

    def __delete_k8s_attribute(self, service: TenantServiceInfo, name: str) -> None:
        """Remove a stale K8s attribute from console DB when re-detection omits it."""
        reject_private_vm_attribute(name)
        try:
            existing = k8s_attribute_repo.get_by_component_id_name(service.service_id, name)
            if existing.exists():
                k8s_attribute_repo.delete(service.service_id, name)
                logger.info("[compose-debug] deleted stale k8s attribute {0} for service {1}".format(
                    name, service.service_id))
        except Exception as e:
            logger.error("[compose-debug] delete K8s attribute {0} for service {1} FAILED: {2}".format(
                name, service.service_id, e))

    def __serialize_k8s_sequence_attribute(self, value: Any) -> str:
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    value = parsed
                else:
                    value = [value]
            except (TypeError, ValueError):
                value = [value]
        if not isinstance(value, list):
            value = [value]
        value = [str(item) for item in value]
        return yaml.safe_dump(value, default_flow_style=False, allow_unicode=True)

    def __save_k8s_attribute(self, tenant: Tenants, service: TenantServiceInfo, name: str, value: Any,
                             save_type: str = "json") -> None:
        """Save a K8s attribute to console DB only. Region sync happens later in create_region_service."""
        reject_private_vm_attribute(name)
        if name in VM_LOGIN_SECRET_ATTRIBUTE_NAMES:
            raise ServiceHandleException(
                msg="VM login credentials are managed by the server",
                msg_show="虚拟机登录凭据由系统管理，不能通过此接口修改",
                status_code=403,
            )
        if name in K8S_SEQUENCE_ATTRIBUTE_NAMES:
            save_type = "yaml"
            value = self.__serialize_k8s_sequence_attribute(value)
        log_value = "<redacted>" if is_vm_login_log_redacted_attribute_name(name) else value
        logger.info("[compose-debug] __save_k8s_attribute called: service={0}, name={1}, value={2}".format(
            service.service_id, name, log_value))
        try:
            existing = k8s_attribute_repo.get_by_component_id_name(service.service_id, name)
            if existing.exists():
                k8s_attribute_repo.update(service.service_id, name, save_type=save_type, attribute_value=value)
                logger.info("[compose-debug] updated k8s attribute {0} for service {1}".format(name, service.service_id))
            else:
                k8s_attribute_repo.create(
                    tenant_id=tenant.tenant_id,
                    component_id=service.service_id,
                    name=name,
                    save_type=save_type,
                    attribute_value=value,
                )
                logger.info("[compose-debug] created k8s attribute {0} for service {1}".format(name, service.service_id))
        except Exception as e:
            logger.error("[compose-debug] save K8s attribute {0} for service {1} FAILED: {2}".format(
                name, service.service_id, e))

    def wrap_service_check_info(self, service: TenantServiceInfo, data: dict) -> dict:
        rt_info: dict = dict()
        rt_info["check_status"] = data["check_status"]
        rt_info["error_infos"] = data["error_infos"]
        if data["service_info"] and len(data["service_info"]) > 1:
            rt_info["is_multi"] = True
        else:
            rt_info["is_multi"] = False
        service_info_list = data["service_info"]
        service_list = []
        if service_info_list:
            service_info = service_info_list[0]
            service_list = self.wrap_check_info(service, service_info)

            # service_middle_ware_bean = {}
            # sub_bean_list.append(service_middle_ware_bean)
            # service_list.append(sub_bean_list)

        rt_info["service_info"] = service_list
        return rt_info

    def wrap_check_info(self, service: TenantServiceInfo, service_info: dict) -> list:
        service_attr_list: list = []
        if service_info["ports"]:
            service_port_bean = {
                "type": "ports",
                "key": "端口信息",
                "value": [str(port["container_port"]) + "(" + port["protocol"] + ")" for port in service_info["ports"]]
            }
            service_attr_list.append(service_port_bean)
        if service_info["volumes"]:
            service_volume_bean = {
                "type": "volumes",
                "key": "持久化目录",
                "value": [volume["volume_path"] + "(" + volume["volume_type"] + ")" for volume in service_info["volumes"]]
            }
            service_attr_list.append(service_volume_bean)
        if service_info.get("tar_images"):
            tar_images_bean = {"type": "tar_images", "key": "tar包镜像", "value": service_info.get("tar_images")}
            service_attr_list.append(tar_images_bean)
        service_code_from: Dict[str, Any] = {}
        service_language: Dict[str, Any] = {}
        if service.service_source == AppConstants.SOURCE_CODE:
            service_code_from = {
                "type": "source_from",
                "key": "源码信息",
                "value": "{0}  branch: {1}".format(service.git_url, service.code_version)
            }
            service_language = {
                "type": "language",
                "key": "代码语言",
                "value": normalize_detected_languages(service_info["language"])
            }
        elif service.service_source == AppConstants.DOCKER_RUN or service.service_source == AppConstants.DOCKER_IMAGE:
            service_code_from = {"type": "source_from", "key": "镜像名称", "value": service.image}
            command_text = self._format_shell_tokens(service_info.get("command"))
            args_text = self._format_shell_tokens(service_info.get("args"))
            working_dir = (service_info.get("working_dir") or "").strip()
            if command_text:
                service_attr_list.append({"type": "source_from", "key": "镜像入口命令", "value": command_text})
            if args_text:
                service_attr_list.append({"type": "source_from", "key": "镜像启动命令", "value": args_text})
            elif not command_text and service.cmd:
                service_attr_list.append({"type": "source_from", "key": "镜像启动命令", "value": service.cmd})
            if working_dir:
                service_attr_list.append({"type": "source_from", "key": "工作目录", "value": working_dir})
        elif service.service_source == AppConstants.PACKAGE_BUILD:
            service_code_from = {"type": "source_from", "key": "源码信息", "value": "本地文件"}
            service_language = {
                "type": "language",
                "key": "代码语言",
                "value": normalize_detected_languages(service_info["language"])
            }
        if service_language:
            service_attr_list.append(service_language)

        # 优先使用结构化的 runtime_info，如果不存在则从 envs 中提取 (向后兼容)
        runtime_info = service_info.get("runtime_info")
        if runtime_info:
            # 使用新的结构化 runtime_info
            self._append_runtime_info(runtime_info, service_attr_list)
        else:
            # 回退到从环境变量中提取 (向后兼容)
            envs_dict = self._extract_envs_dict(service_info)
            self._append_framework_info(envs_dict, service_attr_list)
            self._append_node_version_info(envs_dict, service_attr_list)
            self._append_package_manager_info(envs_dict, service_attr_list)
            self._append_config_files_info(envs_dict, service_attr_list)

        if service_info.get("dockerfiles"):
            dockerfiles_bean = {"type": "dockerfiles", "key": "Dockerfile文件", "value": service_info.get("dockerfiles")}
            service_attr_list.append(dockerfiles_bean)
        if service_code_from and service_code_from.get("value") != ":":
            service_attr_list.append(service_code_from)
        return service_attr_list

    def _append_runtime_info(self, runtime_info: dict, service_attr_list: list) -> None:
        """
        从结构化的 runtime_info 中提取检测信息并添加到服务属性列表。

        Args:
            runtime_info: 结构化的运行时信息字典
            service_attr_list: 服务属性列表
        """
        if not runtime_info or not isinstance(runtime_info, dict):
            return

        # 添加框架信息
        framework = runtime_info.get("framework")
        if framework:
            framework_info = {
                "name": framework.get("name", ""),
                "display_name": framework.get("display_name", framework.get("name", "")),
                "version": framework.get("version", ""),
                "type": framework.get("type", ""),
            }
            # 从 build_config 中提取构建相关信息
            build_config = runtime_info.get("build_config")
            if build_config:
                framework_info["output_dir"] = build_config.get("output_dir", "")
                framework_info["build_script"] = build_config.get("build_command", "")
                framework_info["start_cmd"] = build_config.get("start_command", "")

            framework_bean = {
                "type": "framework",
                "key": "框架",
                "value": framework_info.get("display_name", framework_info.get("name", "")),
                "data": framework_info
            }
            service_attr_list.append(framework_bean)
            logger.debug("CNB framework detected from runtime_info: %s", framework.get("name"))

        # 添加语言版本信息
        language_version = runtime_info.get("language_version")
        if language_version:
            version_info = {
                "version": language_version,
                "source": runtime_info.get("version_source", ""),
                "language": runtime_info.get("language", ""),
            }
            version_bean = {
                "type": "node_version",
                "key": "运行时版本",
                "value": language_version,
                "data": version_info
            }
            service_attr_list.append(version_bean)

        # 添加包管理器信息
        package_manager = runtime_info.get("package_manager")
        if package_manager:
            pm_info = {
                "manager": package_manager.get("name", ""),
                "version": package_manager.get("version", ""),
                "lock_file": package_manager.get("lock_file", ""),
            }
            pm_bean = {
                "type": "package_manager",
                "key": "包管理器",
                "value": package_manager.get("name", ""),
                "data": pm_info
            }
            service_attr_list.append(pm_bean)

        # 添加配置文件信息
        config_files = runtime_info.get("config_files")
        if config_files:
            has_npmrc = config_files.get("has_npmrc", False)
            has_yarnrc = config_files.get("has_yarnrc", False)

            if has_npmrc or has_yarnrc:
                config_items = []
                if has_npmrc:
                    config_items.append(".npmrc")
                if has_yarnrc:
                    config_items.append(".yarnrc")

                config_bean = {
                    "type": "config_files",
                    "key": "配置文件",
                    "value": ", ".join(config_items),
                    "data": {
                        "has_npmrc": has_npmrc,
                        "has_yarnrc": has_yarnrc,
                    }
                }
                service_attr_list.append(config_bean)

    def cleanup_cnb_build_envs(self, tenant: Tenants, service: TenantServiceInfo,
                               remove_build_type: bool = False,
                               extra_env_names: Optional[Any] = None) -> None:
        env_names = list(CNB_BUILD_ENV_NAMES)
        if (service.language or "").strip().lower() == "python":
            env_names.extend(PYTHON_SYNCED_ENV_NAMES)
        if remove_build_type:
            env_names.append("BUILD_TYPE")
        if extra_env_names:
            for name in extra_env_names:
                if name and name not in env_names:
                    env_names.append(name)

        build_envs = env_var_service.get_service_build_envs(service) or []
        for build_env in build_envs:
            attr_name = build_env.attr_name
            if attr_name not in env_names:
                continue
            if attr_name == "BUILD_TYPE" and str(build_env.attr_value or "").lower() != "cnb":
                continue
            build_env.delete()

    def sync_cnb_build_envs(self, tenant: Tenants, service: TenantServiceInfo, service_info: dict) -> None:
        runtime_info = service_info.get("runtime_info") or {}
        language = service_info.get("language") or runtime_info.get("language") or service.language

        # NOTE: language falls back to service.language (null=True, str | None);
        # supports_cnb_build_strategy normalizes falsy/None safely internally.
        if not supports_cnb_build_strategy(language):  # type: ignore[arg-type]
            self.cleanup_cnb_build_envs(tenant, service, remove_build_type=True)
            return

        cnb_envs = extract_cnb_envs_from_runtime_info(runtime_info)
        from console.services.service_services import base_service
        cnb_envs = base_service.reconcile_cnb_build_envs(
            tenant, service, cnb_envs, validate=False, language=language, prefer_allowed_default=True)
        definition = cnb_build_utils.get_cnb_policy_definition(language)
        runtime_keys = cnb_build_utils.CNB_RUNTIME_ENV_KEYS[definition["policy_key"]] if definition else ()
        resolved_version = cnb_envs.get(runtime_keys[0], "") if runtime_keys else ""
        is_default_source = (
            runtime_info.get("version_source") == "default"
            or cnb_envs.get("CNB_RUNTIME_VERSION_SOURCE") == "default"
        )
        if is_default_source and resolved_version:
            runtime_info["language_version"] = resolved_version
            for env in service_info.get("envs") or []:
                if isinstance(env, dict) and env.get("name") in runtime_keys:
                    env["value"] = resolved_version
        extra_cleanup_names: list = []
        if is_default_source and resolved_version and runtime_keys:
            existing_build_envs = env_var_service.get_service_build_envs(service) or []
            for build_env in existing_build_envs:
                if build_env.attr_name in runtime_keys:
                    extra_cleanup_names.append(build_env.attr_name)
                    cnb_envs[build_env.attr_name] = resolved_version
        self.cleanup_cnb_build_envs(
            tenant, service, remove_build_type=False, extra_env_names=extra_cleanup_names)
        for name, value in cnb_envs.items():
            if value:
                env_var_service.add_service_build_env_var(
                    tenant, service, 0, name, name, value, True)

    def _extract_envs_dict(self, service_info: dict) -> Dict[str, Any]:
        """
        从 service_info 中提取环境变量为字典格式。

        Args:
            service_info: 服务信息字典

        Returns:
            dict: 环境变量名称-值对
        """
        if not service_info or not isinstance(service_info, dict):
            return {}

        envs = service_info.get("envs")
        if not envs or not isinstance(envs, list):
            return {}

        return {
            env.get("name", ""): env.get("value", "")
            for env in envs
            if isinstance(env, dict)
        }

    def _append_framework_info(self, envs_dict: dict, service_attr_list: list) -> None:
        """添加框架检测信息到服务属性列表。"""
        framework_name = envs_dict.get("BUILD_FRAMEWORK")
        if not framework_name:
            return

        framework_info = {
            "name": framework_name,
            "display_name": envs_dict.get("BUILD_FRAMEWORK_DISPLAY_NAME", framework_name),
            "version": envs_dict.get("BUILD_FRAMEWORK_VERSION", ""),
            "type": envs_dict.get("BUILD_RUNTIME_TYPE", ""),
            "output_dir": envs_dict.get("BUILD_OUTPUT_DIR", ""),
            "build_script": envs_dict.get("BUILD_BUILD_CMD", ""),
            "start_cmd": envs_dict.get("BUILD_START_CMD", ""),
        }
        framework_bean = {
            "type": "framework",
            "key": "框架",
            "value": framework_info.get("display_name", framework_info.get("name", "")),
            "data": framework_info
        }
        service_attr_list.append(framework_bean)
        logger.debug("CNB framework detected: %s", framework_name)

    def _append_node_version_info(self, envs_dict: dict, service_attr_list: list) -> None:
        """添加 Node.js 版本信息到服务属性列表。"""
        node_version = envs_dict.get("BUILD_RUNTIMES")
        if not node_version:
            return

        version_info = {
            "version": node_version,
            "original": envs_dict.get("BUILD_NODE_VERSION_ORIGINAL", ""),
            "source": envs_dict.get("BUILD_NODE_VERSION_SOURCE", ""),
        }
        version_bean = {
            "type": "node_version",
            "key": "Node.js版本",
            "value": node_version,
            "data": version_info
        }
        service_attr_list.append(version_bean)

    def _append_package_manager_info(self, envs_dict: dict, service_attr_list: list) -> None:
        """添加包管理器信息到服务属性列表。"""
        package_tool = envs_dict.get("BUILD_PACKAGE_TOOL")
        if not package_tool:
            return

        pm_info = {
            "manager": package_tool,
            "version": envs_dict.get("BUILD_PACKAGE_MANAGER_VERSION", ""),
            "lock_file": envs_dict.get("BUILD_PACKAGE_LOCK_FILE", ""),
        }
        pm_bean = {
            "type": "package_manager",
            "key": "包管理器",
            "value": package_tool,
            "data": pm_info
        }
        service_attr_list.append(pm_bean)

    def _append_config_files_info(self, envs_dict: dict, service_attr_list: list) -> None:
        """添加配置文件检测信息到服务属性列表。"""
        has_npmrc = envs_dict.get("BUILD_HAS_NPMRC") == "true"
        has_yarnrc = envs_dict.get("BUILD_HAS_YARNRC") == "true"

        if not (has_npmrc or has_yarnrc):
            return

        config_items = []
        if has_npmrc:
            config_items.append(".npmrc")
        if has_yarnrc:
            config_items.append(".yarnrc")

        config_bean = {
            "type": "config_files",
            "key": "配置文件",
            "value": ", ".join(config_items),
            "data": {
                "has_npmrc": has_npmrc,
                "has_yarnrc": has_yarnrc,
            }
        }
        service_attr_list.append(config_bean)


app_check_service = AppCheckService()
