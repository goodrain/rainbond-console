# -*- coding: utf8 -*-
"""
  Created on 18/1/11.
"""
import base64
import datetime
import json
import logging
import os
import random
import string
from typing import Any, Dict as TypingDict, List, Optional, Tuple
from addict import Dict

from django.db import transaction
from django.db.models import Q
from django.db.models import QuerySet
from django.forms.models import model_to_dict

# enum
from console.utils.vm_restore_attributes import is_private_vm_attribute
from console.enum.component_enum import ComponentType
# exception
from console.exception.main import AbortRequest
from console.exception.main import ServiceHandleException
from console.exception.bcode import ErrThirdComponentStartFailed
from console.constants import AppConstants, PluginImage, SourceCodeType
from console.appstore.appstore import app_store
from console.models.main import (AppMarket, RainbondCenterApp, RainbondCenterAppVersion, PackageUploadRecord)
from console.repositories.app import (app_market_repo, service_repo, service_source_repo)
from console.repositories.app_config import dep_relation_repo
from console.repositories.app_config import domain_repo as http_rule_repo
from console.repositories.app_config import (env_var_repo, mnt_repo, port_repo, service_endpoints_repo, tcp_domain, volume_repo)
from console.repositories.k8s_attribute import k8s_attribute_repo
from console.services.vm_login_security import is_vm_login_log_redacted_attribute_name
from console.services.vm_guest_status import normalize_vm_guest_status
from console.repositories.probe_repo import probe_repo
from console.repositories.region_app import region_app_repo
from console.repositories.service_group_relation_repo import \
    service_group_relation_repo
from console.services.app_config import label_service, volume_service
from console.services.app_config.arch_service import arch_service
from console.services.app_config.port_service import AppPortService
from console.services.app_config.probe_service import ProbeService
from console.services.app_config.service_monitor import service_monitor_repo
from console.services.telemetry import telemetry_service
from console.utils.oauth.oauth_types import support_oauth_type
from console.utils.offline import is_cloud_market_disabled
from console.utils.validation import validate_endpoints_info
from www.apiclient.regionapi import RegionInvokeApi
from www.github_http import GitHubApi
# model
from www.models.main import ServiceGroupRelation
from www.models.main import TenantServiceInfo
from www.models.main import ThirdPartyServiceEndpoints
from www.models.main import TenantServicesPort
from www.models.main import ServiceGroup
from www.models.main import Tenants
from www.models.main import Users
from www.tenantservice.baseservice import (BaseTenantService, CodeRepositoriesService, ServicePluginResource)
from www.utils.crypt import make_uuid
from www.utils.status_translate import get_status_info_map

logger = logging.getLogger("default")
region_api = RegionInvokeApi()
codeRepositoriesService = CodeRepositoriesService()
baseService = BaseTenantService()
servicePluginResource = ServicePluginResource()
gitHubClient = GitHubApi()
port_service = AppPortService()
probe_service = ProbeService()


class AppService(object):
    DEFAULT_COMPONENT_SOURCE_RESOURCES = {
        AppConstants.SOURCE_CODE: {
            "min_memory": 128,
            "cpu_mode": "calculated"
        },
        AppConstants.PACKAGE_BUILD: {
            "min_memory": 128,
            "cpu_mode": "calculated"
        },
        AppConstants.DOCKER_IMAGE: {
            "min_memory": 512,
            "cpu_mode": "fixed",
            "min_cpu": 0
        },
        AppConstants.DOCKER_RUN: {
            "min_memory": 512,
            "cpu_mode": "fixed",
            "min_cpu": 0
        },
    }

    INCOMPLETE_DRAFT_EXPIRE_SECONDS = 1800

    @classmethod
    def _is_reclaimable_draft(cls, component: Any) -> bool:
        create_status = getattr(component, "create_status", None)
        if not isinstance(create_status, str) or not create_status or create_status == "complete":
            return False
        if create_status == "check_failed":
            return True
        create_time = getattr(component, "create_time", None)
        if isinstance(create_time, datetime.datetime):
            now = datetime.datetime.now(create_time.tzinfo) if create_time.tzinfo else datetime.datetime.now()
            return (now - create_time).total_seconds() >= cls.INCOMPLETE_DRAFT_EXPIRE_SECONDS
        return False

    @staticmethod
    def _cleanup_reclaimable_draft_resources(component: Any) -> None:
        tenant_id = getattr(component, "tenant_id", "")
        service_id = getattr(component, "service_id", "")
        if not service_id:
            return
        try:
            if tenant_id:
                existing_ports = list(port_repo.get_service_ports(tenant_id, service_id) or [])
                for existing_port in existing_ports:
                    env_var_repo.delete_service_env_by_port(tenant_id, service_id, existing_port.container_port)
                port_repo.delete_service_port(tenant_id, service_id)
            http_rule_repo.delete_service_domain(service_id)
            tcp_domain.delete_service_tcp_domain(service_id)
        except Exception as e:
            logger.warning("cleanup reclaimable draft resources for %s failed: %s", service_id, e)

    def is_k8s_component_name_duplicate(self,
                                        app_id: str,
                                        k8s_component_name: str,
                                        component_id: str = "",
                                        include_active_drafts: bool = True) -> bool:
        components: Any = []
        component_ids = service_group_relation_repo.get_components_by_app_id(app_id).values_list("service_id")
        if len(component_ids) > 0:
            components = service_repo.list_by_ids(component_ids)
        for component in components:
            if component.k8s_component_name != k8s_component_name or component.service_id == component_id:
                continue
            create_status = getattr(component, "create_status", None)
            if isinstance(create_status, str) and create_status and create_status != "complete":
                if self._is_reclaimable_draft(component):
                    self._cleanup_reclaimable_draft_resources(component)
                    continue
                if not include_active_drafts:
                    continue
            return True
        return False

    def check_service_cname(self, tenant: Tenants, service_cname: str, region: str) -> Tuple[bool, str]:
        if not service_cname:
            return False, "组件名称不能为空"
        if len(service_cname) > 100:
            return False, "组件名称最多支持100个字符"
        return True, "success"

    def get_component_source_default_resources(self, region: str, service_source: str) -> dict:
        resource_spec = self.DEFAULT_COMPONENT_SOURCE_RESOURCES.get(service_source)
        if not resource_spec:
            raise ServiceHandleException(msg="unsupported service source", msg_show="不支持的组件来源", status_code=400)
        min_memory = resource_spec["min_memory"]
        if resource_spec["cpu_mode"] == "calculated":
            min_cpu = baseService.calculate_service_cpu(region, min_memory)
        else:
            min_cpu = resource_spec["min_cpu"]
        return {
            "min_memory": min_memory,
            "min_cpu": min_cpu,
            "total_memory": min_memory,
        }

    def __init_source_code_app(self, region: str) -> TenantServiceInfo:
        """
        初始化源码创建的组件默认数据,未存入数据库
        """
        default_resources = self.get_component_source_default_resources(region, AppConstants.SOURCE_CODE)
        tenant_service = TenantServiceInfo()
        tenant_service.service_region = region
        tenant_service.service_key = "application"
        tenant_service.desc = "application info"
        tenant_service.category = "application"
        tenant_service.image = PluginImage.RUNNER
        tenant_service.cmd = ""
        tenant_service.setting = ""
        tenant_service.extend_method = ComponentType.stateless_multiple.value
        tenant_service.env = ""
        tenant_service.min_node = 1
        tenant_service.min_memory = default_resources["min_memory"]
        tenant_service.min_cpu = default_resources["min_cpu"]
        tenant_service.inner_port = 5000
        tenant_service.version = "81701"
        tenant_service.namespace = "goodrain"
        tenant_service.update_version = 1
        tenant_service.port_type = "multi_outer"
        tenant_service.create_time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        tenant_service.deploy_version = ""
        tenant_service.git_project_id = 0
        tenant_service.service_type = "application"
        tenant_service.total_memory = default_resources["total_memory"]
        tenant_service.volume_mount_path = ""
        tenant_service.host_path = ""
        tenant_service.service_source = AppConstants.SOURCE_CODE
        tenant_service.create_status = "creating"
        return tenant_service

    def create_source_code_app(self,
                               region: str,
                               tenant: Tenants,
                               user: Users,
                               service_code_from: str,
                               service_cname: str,
                               service_code_clone_url: str,
                               service_code_id: str,
                               service_code_version: str,
                               server_type: str,
                               check_uuid: Optional[str] = None,
                               event_id: Optional[str] = None,
                               oauth_service_id: Optional[str] = None,
                               git_full_name: Optional[str] = None,
                               k8s_component_name: str = "",
                               arch: str = "amd64") -> Tuple[int, str, Optional[TenantServiceInfo]]:
        service_cname = service_cname.rstrip().lstrip()
        is_pass, msg = self.check_service_cname(tenant, service_cname, region)
        if not is_pass:
            return 412, msg, None
        new_service = self.__init_source_code_app(region)
        new_service.tenant_id = tenant.tenant_id
        new_service.service_cname = service_cname
        service_id = make_uuid(tenant.tenant_id)
        service_alias = self.create_service_alias(service_id)
        new_service.service_id = service_id
        new_service.service_alias = service_alias
        new_service.creater = user.pk
        new_service.server_type = server_type
        new_service.k8s_component_name = k8s_component_name if k8s_component_name else service_alias
        new_service.arch = arch
        new_service.build_strategy = "cnb"
        new_service.save()
        code, msg = self.init_repositories(new_service, user, service_code_from, service_code_clone_url, service_code_id,
                                           service_code_version, check_uuid, event_id, oauth_service_id, git_full_name)
        if code != 200:
            return code, msg, new_service
        self.ensure_source_build_default_locale_envs(tenant, new_service)
        logger.debug("service.create, user:{0} create service from source code".format(user.nick_name))
        ts = TenantServiceInfo.objects.get(service_id=new_service.service_id, tenant_id=new_service.tenant_id)
        telemetry_service.track_component_created(
            tenant=tenant,
            region_name=region,
            component=ts,
            source_type=AppConstants.SOURCE_CODE,
        )
        return 200, "创建成功", ts

    def ensure_source_build_default_locale_envs(self, tenant: Tenants, service: TenantServiceInfo) -> None:
        default_envs = (
            ("LANG", "C.UTF-8"),
            ("LC_ALL", "C.UTF-8"),
            ("TZ", "Asia/Shanghai"),
        )
        for name, value in default_envs:
            if env_var_repo.get_service_env_by_attr_name(tenant.tenant_id, service.service_id, name):
                continue
            env_var_repo.add_service_env(
                tenant_id=tenant.tenant_id,
                service_id=service.service_id,
                container_port=0,
                name=name,
                attr_name=name,
                attr_value=value,
                is_change=True,
                scope="inner",
            )

    def init_repositories(self, service: TenantServiceInfo, user: Users, service_code_from: str, service_code_clone_url: str,
                          service_code_id: str, service_code_version: str, check_uuid: Optional[str], event_id: Optional[str],
                          oauth_service_id: Optional[str], git_full_name: Optional[str]) -> Tuple[int, str]:
        if service_code_from == SourceCodeType.GITLAB_MANUAL or service_code_from == SourceCodeType.GITLAB_DEMO:
            service_code_id = "0"

        if service_code_from in (SourceCodeType.GITLAB_EXIT, SourceCodeType.GITLAB_MANUAL, SourceCodeType.GITLAB_DEMO):
            if not service_code_clone_url or not service_code_id:
                return 403, "代码信息不全"
            service.git_project_id = service_code_id
            service.git_url = service_code_clone_url
            service.code_from = service_code_from
            service.code_version = service_code_version
            service.save()
        elif service_code_from == SourceCodeType.GITHUB:
            if not service_code_clone_url:
                return 403, "代码信息不全"
            service.git_project_id = service_code_id if service_code_id not in (None, "") else 0
            service.git_url = service_code_clone_url
            service.code_from = service_code_from
            service.code_version = service_code_version
            service.save()
            github_token = getattr(user, "github_token", None)
            if github_token:
                code_user = service_code_clone_url.split("/")[3]
                code_project_name = service_code_clone_url.split("/")[4].split(".")[0]
                gitHubClient.createReposHook(code_user, code_project_name, github_token)
        elif service_code_from.split("oauth_")[-1] in list(support_oauth_type.keys()):

            if not service_code_clone_url:
                return 403, "代码信息不全"
            if check_uuid:
                service.check_uuid = check_uuid
            if event_id:
                service.check_event_id = event_id
            service.git_project_id = service_code_id if service_code_id not in (None, "") else 0
            service.git_url = service_code_clone_url
            service.code_from = service_code_from
            service.code_version = service_code_version
            service.oauth_service_id = oauth_service_id
            service.git_full_name = git_full_name
            service.save()

        return 200, "success"

    def create_service_source_info(self, tenant: Tenants, service: TenantServiceInfo, user_name: str, password: str) -> Any:
        params = {
            "team_id": tenant.tenant_id,
            "service_id": service.service_id,
            "user_name": user_name,
            "password": password,
        }
        return service_source_repo.update_or_create_service_source(**params)

    def __init_package_build_app(self, region: str) -> TenantServiceInfo:
        """
        初始化本地文件创建的组件默认数据,未存入数据库
        """
        default_resources = self.get_component_source_default_resources(region, AppConstants.PACKAGE_BUILD)
        tenant_service = TenantServiceInfo()
        tenant_service.service_region = region
        tenant_service.service_key = "application"
        tenant_service.desc = "application info"
        tenant_service.category = "package"
        tenant_service.image = PluginImage.RUNNER
        tenant_service.cmd = ""
        tenant_service.setting = ""
        tenant_service.extend_method = ComponentType.stateless_multiple.value
        tenant_service.env = ""
        tenant_service.min_node = 1
        tenant_service.min_memory = default_resources["min_memory"]
        tenant_service.min_cpu = default_resources["min_cpu"]
        tenant_service.inner_port = 5000
        tenant_service.version = "81701"
        tenant_service.namespace = "goodrain"
        tenant_service.update_version = 1
        tenant_service.port_type = "multi_outer"
        tenant_service.create_time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        tenant_service.deploy_version = ""
        tenant_service.git_project_id = 0
        tenant_service.service_type = "pkg"
        tenant_service.total_memory = default_resources["total_memory"]
        tenant_service.volume_mount_path = ""
        tenant_service.host_path = ""
        tenant_service.service_source = AppConstants.PACKAGE_BUILD
        tenant_service.create_status = "creating"
        return tenant_service

    def create_package_upload_info(self, region: str, tenant: Tenants, user: Users, service_cname: str, k8s_component_name: str,
                                   event_id: str, pkg_create_time: str, arch: str) -> Any:
        service_cname = service_cname.rstrip().lstrip()
        is_pass, msg = self.check_service_cname(tenant, service_cname, region)
        if not is_pass:
            return 412, msg, None
        new_service = self.__init_package_build_app(region)
        new_service.tenant_id = tenant.tenant_id
        new_service.service_cname = service_cname
        service_id = make_uuid(tenant.tenant_id)
        service_alias = self.create_service_alias(service_id)
        new_service.service_id = service_id
        new_service.service_alias = service_alias
        new_service.creater = user.pk
        new_service.server_type = "pkg"
        new_service.k8s_component_name = k8s_component_name if k8s_component_name else service_alias
        new_service.git_url = "/grdata/package_build/components/" + service_id + "/events/" + event_id
        new_service.code_version = pkg_create_time
        new_service.arch = arch
        new_service.build_strategy = "cnb"
        new_service.save()
        ts = TenantServiceInfo.objects.get(service_id=new_service.service_id, tenant_id=new_service.tenant_id)
        telemetry_service.track_component_created(
            tenant=tenant,
            region_name=region,
            component=ts,
            source_type=AppConstants.PACKAGE_BUILD,
        )
        return ts

    def change_package_upload_info(self,
                                   service_id: str,
                                   event_id: str,
                                   pkg_create_time: str,
                                   tenant_id: Optional[str] = None,
                                   expected_git_url: Optional[str] = None) -> int:
        data = {
            "git_url": "/grdata/package_build/components/" + service_id + "/events/" + event_id,
            "code_version": pkg_create_time
        }
        queryset = TenantServiceInfo.objects.filter(service_id=service_id)
        if tenant_id is not None:
            queryset = queryset.filter(tenant_id=tenant_id)
        if expected_git_url is not None:
            queryset = queryset.filter(git_url=expected_git_url)
        return queryset.update(**data)

    def restore_package_upload_info(self, service_id: str, tenant_id: str, expected_git_url: str, git_url: str,
                                    code_version: str) -> int:
        return TenantServiceInfo.objects.filter(
            service_id=service_id,
            tenant_id=tenant_id,
            git_url=expected_git_url,
        ).update(git_url=git_url, code_version=code_version)

    def __init_docker_image_app(self, region: str) -> TenantServiceInfo:
        """
        初始化docker image创建的组件默认数据,未存入数据库
        """
        default_resources = self.get_component_source_default_resources(region, AppConstants.DOCKER_IMAGE)
        tenant_service = TenantServiceInfo()
        tenant_service.service_region = region
        tenant_service.service_key = "0000"
        tenant_service.desc = "docker run application"
        tenant_service.category = "app_publish"
        tenant_service.setting = ""
        tenant_service.extend_method = ComponentType.stateless_multiple.value
        tenant_service.env = ","
        tenant_service.min_node = 1
        tenant_service.min_memory = default_resources["min_memory"]
        tenant_service.min_cpu = default_resources["min_cpu"]
        tenant_service.inner_port = 0
        tenant_service.version = "latest"
        tenant_service.namespace = "goodrain"
        tenant_service.update_version = 1
        tenant_service.port_type = "multi_outer"
        tenant_service.create_time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        tenant_service.deploy_version = ""
        tenant_service.git_project_id = 0
        tenant_service.service_type = "application"
        tenant_service.total_memory = default_resources["total_memory"]
        tenant_service.volume_mount_path = ""
        tenant_service.host_path = ""
        tenant_service.code_from = "image_manual"
        tenant_service.language = "docker-image"
        tenant_service.create_status = "creating"
        return tenant_service

    def __init_vm_image_app(self, region: str) -> TenantServiceInfo:
        """
        初始化vm image创建的组件默认数据,未存入数据库
        """
        tenant_service = TenantServiceInfo()
        tenant_service.service_region = region
        tenant_service.service_key = "00000"
        tenant_service.desc = "vm run application"
        tenant_service.category = "app_publish"
        tenant_service.setting = ""
        tenant_service.extend_method = ComponentType.vm.value
        tenant_service.min_node = 1
        tenant_service.min_memory = 1024 * 8
        tenant_service.min_cpu = 4000
        tenant_service.inner_port = 0
        tenant_service.version = ""
        tenant_service.namespace = "goodrain"
        tenant_service.update_version = 1
        tenant_service.port_type = "multi_outer"
        tenant_service.create_time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        tenant_service.deploy_version = ""
        tenant_service.git_project_id = 0
        tenant_service.service_type = "application"
        tenant_service.total_memory = 1024 * 8
        tenant_service.volume_mount_path = ""
        tenant_service.host_path = ""
        tenant_service.code_from = "image_manual"
        tenant_service.language = ""
        tenant_service.create_status = "creating"
        tenant_service.service_source = "vm_run"
        return tenant_service

    def create_service_alias(self, service_id: str) -> str:
        service_alias = "gr" + service_id[-6:]
        svc = service_repo.get_service_by_service_alias(service_alias)
        if svc is None:
            return service_alias
        service_alias = self.create_service_alias(make_uuid(service_id))
        return service_alias

    def create_docker_run_app(self,
                              region: str,
                              tenant: Tenants,
                              user: Users,
                              service_cname: str,
                              docker_cmd: str,
                              image_type: str,
                              k8s_component_name: str,
                              image: str = "",
                              arch: str = "amd64") -> Tuple[int, str, Optional[TenantServiceInfo]]:
        is_pass, msg = self.check_service_cname(tenant, service_cname, region)
        if not is_pass:
            return 412, msg, None
        new_service = self.__init_docker_image_app(region)
        new_service.tenant_id = tenant.tenant_id
        new_service.service_cname = service_cname
        new_service.service_source = image_type
        service_id = make_uuid(tenant.tenant_id)
        service_alias = self.create_service_alias(service_id)
        new_service.service_id = service_id
        new_service.service_alias = service_alias
        new_service.creater = user.pk
        new_service.host_path = "/grdata/tenant/" + tenant.tenant_id + "/service/" + service_id
        new_service.docker_cmd = docker_cmd
        new_service.k8s_component_name = k8s_component_name if k8s_component_name else service_alias
        new_service.image = image
        new_service.arch = arch
        new_service.save()
        # # 创建镜像和组件的关系（兼容老的流程）
        # if not image_service_relation_repo.get_image_service_relation(tenant.tenant_id, service_id):
        #     image_service_relation_repo.create_image_service_relation(tenant.tenant_id, service_id, docker_cmd,
        #                                                               service_cname)

        logger.debug("service.create", "user:{0} create service from docker run command !".format(user.nick_name))
        ts = TenantServiceInfo.objects.get(service_id=new_service.service_id, tenant_id=new_service.tenant_id)
        transaction.on_commit(lambda: telemetry_service.track_component_created(
            tenant=tenant,
            region_name=region,
            component=ts,
            source_type=image_type or AppConstants.DOCKER_IMAGE,
        ))

        return 200, "创建成功", ts

    def create_kubeblocks_component(self,
                                    region: str,
                                    tenant: Tenants,
                                    user: Users,
                                    service_cname: str,
                                    k8s_component_name: str = "",
                                    arch: str = "amd64") -> Tuple[int, str, Optional[TenantServiceInfo]]:
        """
        创建 KubeBlocks 组件

        KubeBlocks 组件是一种特殊的组件类型，用于在 Rainbond 中集成 KubeBlocks
        该组件遵循标准的 Rainbond 组件创建流程，但其工作负载的实际构建和
        生命周期由 KubeBlocks Operator 管理，Rainbond 主要负责服务发现和连接管理。
        """
        # 参数验证：检查组件名称是否合规
        service_cname = service_cname.rstrip().lstrip()
        is_pass, msg = self.check_service_cname(tenant, service_cname, region)
        if not is_pass:
            return 412, msg, None

        new_service = self.__init_kubeblocks_component(region)
        new_service.tenant_id = tenant.tenant_id
        new_service.service_cname = service_cname

        service_id = make_uuid(tenant.tenant_id)
        service_alias = self.create_service_alias(service_id)
        new_service.service_id = service_id
        new_service.service_alias = service_alias
        new_service.creater = user.pk

        new_service.k8s_component_name = k8s_component_name if k8s_component_name else service_alias
        new_service.arch = arch
        new_service.save()

        logger.debug("service.create", f"user:{user.nick_name} create kubeblocks component: {service_cname}")

        ts = TenantServiceInfo.objects.get(service_id=new_service.service_id, tenant_id=new_service.tenant_id)
        telemetry_service.track_component_created(
            tenant=tenant,
            region_name=region,
            component=ts,
            source_type="kubeblocks",
        )

        return 200, "创建成功", ts

    def create_vm_run_app(self,
                          region: str,
                          tenant: Tenants,
                          user: Users,
                          service_cname: str,
                          k8s_component_name: str,
                          image: str = "",
                          arch: str = "amd64",
                          event_id: str = "",
                          vm_url: str = "") -> Tuple[int, str, Optional[TenantServiceInfo]]:
        is_pass, msg = self.check_service_cname(tenant, service_cname, region)
        if not is_pass:
            return 412, msg, None
        new_service = self.__init_vm_image_app(region)
        new_service.tenant_id = tenant.tenant_id
        new_service.service_cname = service_cname
        service_id = make_uuid(tenant.tenant_id)
        service_alias = self.create_service_alias(service_id)
        new_service.service_id = service_id
        new_service.service_alias = service_alias
        new_service.creater = user.pk
        new_service.host_path = "/grdata/tenant/" + tenant.tenant_id + "/service/" + service_id
        new_service.k8s_component_name = k8s_component_name if k8s_component_name else service_alias
        new_service.image = image
        new_service.arch = arch
        if vm_url != "":
            new_service.git_url = vm_url
        if event_id != "":
            new_service.git_url = "/grdata/package_build/temp/events/" + event_id
        new_service.save()
        ts = TenantServiceInfo.objects.get(service_id=new_service.service_id, tenant_id=new_service.tenant_id)
        return 200, "创建成功", ts

    def __init_third_party_app(self, region: str) -> TenantServiceInfo:
        """
        初始化创建外置组件的默认数据,未存入数据库
        """
        tenant_service = TenantServiceInfo()
        tenant_service.service_region = region
        tenant_service.service_key = "application"
        tenant_service.desc = "third party service"
        tenant_service.category = "application"
        tenant_service.image = "third_party"
        tenant_service.cmd = ""
        tenant_service.setting = ""
        tenant_service.extend_method = ComponentType.stateless_multiple.value
        tenant_service.env = ""
        tenant_service.min_node = 0
        tenant_service.min_memory = 0
        tenant_service.min_cpu = 0
        tenant_service.version = "81701"
        tenant_service.namespace = "third_party"
        tenant_service.update_version = 1
        tenant_service.port_type = "multi_outer"
        tenant_service.create_time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        tenant_service.deploy_version = ""
        tenant_service.git_project_id = 0
        tenant_service.service_type = "application"
        tenant_service.total_memory = 0
        tenant_service.volume_mount_path = ""
        tenant_service.host_path = ""
        tenant_service.service_source = AppConstants.THIRD_PARTY
        tenant_service.create_status = "creating"
        return tenant_service

    def __init_kubeblocks_component(self, region: str) -> TenantServiceInfo:
        """
        初始化 KubeBlocks 组件的默认数据，未存入数据库

        KubeBlocks 组件是一种特殊的组件类型，用于集成 KubeBlocks 数据库集群。
        该组件在 region 层面仅作为 k8s service 资源存在，不需要实际的计算资源，
        主要用于服务发现和连接管理。

        Args:
            region (str): 区域名称

        Returns:
            TenantServiceInfo: 初始化的组件对象，包含默认配置
        """
        from console.enum.component_enum import ComponentType

        tenant_service = TenantServiceInfo()
        tenant_service.service_region = region
        tenant_service.service_key = "00000"
        tenant_service.desc = "KubeBlocks database component"
        tenant_service.category = "application"
        tenant_service.extend_method = ComponentType.kubeblocks.value
        tenant_service.env = ","

        # 仅占位
        tenant_service.min_node = 0
        tenant_service.min_memory = 0
        tenant_service.min_cpu = 0
        tenant_service.container_gpu = 0
        tenant_service.inner_port = 1
        tenant_service.version = "latest"
        tenant_service.namespace = "goodrain"
        tenant_service.update_version = 1
        tenant_service.port_type = "multi_outer"
        tenant_service.create_time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        tenant_service.deploy_version = ""
        tenant_service.git_project_id = 0
        tenant_service.service_type = "application"
        tenant_service.total_memory = 0
        tenant_service.volume_mount_path = ""
        tenant_service.host_path = ""
        tenant_service.code_from = ""
        tenant_service.language = ""
        tenant_service.service_source = "kubeblocks"
        tenant_service.service_origin = "assistant"  # 标识为 rainbond 创建
        tenant_service.create_status = "creating"

        return tenant_service

    def create_third_party_app(self,
                               region: str,
                               tenant: Tenants,
                               user: Users,
                               service_cname: str,
                               static_endpoints: Any,
                               endpoints_type: str,
                               source_config: dict = {},
                               k8s_component_name: str = "") -> Any:
        new_service = self._create_third_component(tenant, region, user, service_cname, k8s_component_name)
        new_service.save()
        if endpoints_type == "kubernetes":
            service_endpoints_repo.create_kubernetes_endpoints(tenant, new_service, source_config["service_name"],
                                                               source_config["namespace"])
        if endpoints_type == "static" and static_endpoints:
            from console.views.app_create.source_outer import check_endpoints
            errs, is_domain = check_endpoints(static_endpoints)
            if errs:
                return 400, "组件地址不合法", None
            port_list = []
            prefix = ""
            protocol = "tcp"
            for endpoint in static_endpoints:
                if 'https://' in endpoint:
                    endpoint = endpoint.split('https://')[1]
                    prefix = "https"
                    protocol = "http"
                if 'http://' in endpoint:
                    endpoint = endpoint.split('http://')[1]
                    prefix = "http"
                    protocol = "http"
                if ':' in endpoint:
                    port_list.append(endpoint.split(':')[1])
            if len(port_list) == 0 and is_domain is True and prefix != "":
                port_list.append(443 if prefix == "https" else 80)
            port_re = list(set(port_list))
            if len(port_re) == 1:
                port = int(port_re[0])
                if port:
                    port_alias = new_service.service_alias.upper().replace("-", "_") + str(port)
                    service_port = {
                        "tenant_id": tenant.tenant_id,
                        "service_id": new_service.service_id,
                        "container_port": port,
                        "mapping_port": port,
                        "protocol": protocol,
                        "port_alias": port_alias,
                        "is_inner_service": False,
                        "is_outer_service": False,
                        "k8s_service_name": new_service.service_alias + "-" + str(port),
                    }
                    port_repo.add_service_port(**service_port)
            service_endpoints_repo.update_or_create_endpoints(tenant, new_service, static_endpoints)

        ts = TenantServiceInfo.objects.get(service_id=new_service.service_id, tenant_id=new_service.tenant_id)
        return ts

    def create_third_components(self, tenant: Tenants, region_name: str, user: Users, app: ServiceGroup, component_type: str,
                                services: Any) -> None:
        if component_type != "kubernetes":
            raise AbortRequest("unsupported third component type: {}".format(component_type))
        components = self.create_third_components_kubernetes(tenant, region_name, user, app, services)

        # start the third components
        component_ids = [cpt.component_id for cpt in components]
        try:
            from console.services.app_actions import app_manage_service
            app_manage_service.batch_operations(tenant, region_name, user, "start", component_ids)
        except Exception as e:
            logger.exception(e)
            raise ErrThirdComponentStartFailed()

    @transaction.atomic
    def create_third_components_kubernetes(self, tenant: Tenants, region_name: str, user: Users, app: ServiceGroup,
                                           services: Any) -> list:
        components = []
        relations = []
        endpoints = []
        new_ports = []
        envs = []
        component_bodies = []
        for service in services:
            # components
            component_cname = service["service_name"]
            component = self._create_third_component(tenant, region_name, user, component_cname)
            component.create_status = "complete"
            components.append(component)

            relation = ServiceGroupRelation(
                group_id=app.app_id,
                tenant_id=component.tenant_id,
                service_id=component.component_id,
                region_name=region_name,
            )
            relations.append(relation)

            # endpoints
            endpoints.append(
                ThirdPartyServiceEndpoints(
                    tenant_id=component.tenant_id,
                    service_id=component.service_id,
                    service_cname=component_cname,
                    endpoints_type="kubernetes",
                    endpoints_info=json.dumps({
                        'serviceName': service["service_name"],
                        'namespace': service["namespace"],
                    }),
                ))
            endpoint = {
                "kubernetes": {
                    'serviceName': service["service_name"],
                    'namespace': service["namespace"],
                }
            }

            # ports
            ports = service.get("ports")
            if not ports:
                continue
            for port in ports:
                new_port = TenantServicesPort(
                    tenant_id=component.tenant_id,
                    service_id=component.service_id,
                    container_port=port["port"],
                    mapping_port=port["port"],
                    protocol="udp" if port["protocol"].lower() == "udp" else "tcp",
                    port_alias=component.service_alias.upper() + str(port["port"]),
                    is_inner_service=True,
                    is_outer_service=False,
                    k8s_service_name=component.service_alias + "-" + str(port["port"]),
                )
                new_ports.append(new_port)

                # port envs
                port_envs = port_service.create_envs_4_ports(component, new_port, app.governance_mode)
                envs.extend(port_envs)

            component_body = self._create_third_component_body(component, endpoint, new_ports, envs)
            component_bodies.append(component_body)

        region_app_id = region_app_repo.get_region_app_id(region_name, app.app_id)

        self._sync_third_components(tenant.tenant_name, region_name, region_app_id, component_bodies)

        try:
            self._save_third_components(components, relations, endpoints, new_ports, envs)
        except Exception as e:
            self._rollback_third_components(tenant.tenant_name, region_name, region_app_id, components)
            raise e

        return components

    def _create_third_component(self,
                                tenant: Tenants,
                                region_name: str,
                                user: Users,
                                service_cname: str,
                                k8s_component_name: str = "") -> TenantServiceInfo:
        service_cname = service_cname.rstrip().lstrip()
        is_pass, msg = self.check_service_cname(tenant, service_cname, region_name)
        if not is_pass:
            raise ServiceHandleException(msg=msg, msg_show="组件名称不合法", status_code=400, error_code=400)
        component = self.__init_third_party_app(region_name)
        component.tenant_id = tenant.tenant_id
        component.service_cname = service_cname
        service_id = make_uuid(tenant.tenant_id)
        service_alias = self.create_service_alias(service_id)
        component.service_id = service_id
        component.service_alias = service_alias
        component.creater = user.pk
        component.server_type = ''
        component.protocol = 'tcp'
        component.k8s_component_name = k8s_component_name if k8s_component_name else service_alias
        return component

    @staticmethod
    def _save_third_components(components: list, relations: list, third_endpoints: list, ports: list, envs: list) -> None:
        service_repo.bulk_create(components)
        service_group_relation_repo.bulk_create(relations)
        service_endpoints_repo.bulk_create(third_endpoints)
        port_repo.bulk_create(ports)
        env_var_repo.bulk_create(envs)

    @staticmethod
    def _create_third_component_body(component: TenantServiceInfo, endpoint: dict, ports: list, envs: list) -> dict:
        component_base = component.to_dict()
        component_base["component_id"] = component_base["service_id"]
        component_base["component_name"] = component_base["service_name"]
        component_base["component_alias"] = component_base["service_alias"]
        component_base["container_cpu"] = component.min_cpu
        component_base["container_memory"] = component.min_memory
        component_base["replicas"] = component.min_node
        component_base["kind"] = "third_party"

        return {
            "component_base": component_base,
            "envs": [env.to_dict() for env in envs],
            "ports": [port.to_dict() for port in ports],
            "endpoint": endpoint,
        }

    @staticmethod
    def _sync_third_components(tenant_name: str, region_name: str, region_app_id: str, component_bodies: list) -> None:
        body = {
            "components": component_bodies,
        }
        region_api.sync_components(tenant_name, region_name, region_app_id, body)

    @staticmethod
    def _rollback_third_components(tenant_name: str, region_name: str, region_app_id: str,
                                   components: List[TenantServiceInfo]) -> None:
        body = {
            "delete_component_ids": [component.component_id for component in components],
        }
        region_api.sync_components(tenant_name, region_name, region_app_id, body)

    def get_app_list(self, tenant_id: str, region: str, dep_app_name: str) -> QuerySet:
        q = Q(tenant_id=tenant_id, service_region=region)
        if dep_app_name:
            q &= Q(service_cname__contains=dep_app_name)

        return TenantServiceInfo.objects.filter(q)

    def get_service_status(self, tenant: Tenants, service: TenantServiceInfo, polling: bool = False) -> dict:
        """获取组件状态"""
        start_time = ""
        vm_installer_media_selected = None
        vm_guest = normalize_vm_guest_status(None, fallback_reason="read_failed")
        try:
            body = region_api.check_service_status(service.service_region,
                                                   tenant.tenant_name,
                                                   service.service_alias,
                                                   tenant.enterprise_id,  # type: ignore[arg-type]
                                                   polling=polling)  # type: ignore[arg-type]
            # NOTE: check_service_status may return None; guarded by the surrounding try/except.
            bean = body["bean"]  # type: ignore[index]
            status = bean["cur_status"]
            start_time = bean["start_time"]
            vm_restore = bean.get("vm_restore", {})
            if type(bean.get("vm_installer_media_selected")) is bool:
                vm_installer_media_selected = bean["vm_installer_media_selected"]
            vm_guest = normalize_vm_guest_status(bean.get("vm_guest"))
        except Exception as e:
            logger.exception(e)
            status = "unKnow"
            vm_restore = {}
        status_info_map = get_status_info_map(status)
        status_info_map["start_time"] = start_time
        status_info_map["vm_restore"] = vm_restore
        if getattr(service, "extend_method", "") == "vm":
            status_info_map["vm_guest"] = vm_guest
            if vm_installer_media_selected is not None:
                status_info_map["vm_installer_media_selected"] = vm_installer_media_selected
        return status_info_map

    def create_region_service(self,
                              tenant: Tenants,
                              service: TenantServiceInfo,
                              user_name: str,
                              do_deploy: bool = True,
                              dep_sids: Any = None) -> TenantServiceInfo:
        data = self.__init_create_data(tenant, service, user_name, do_deploy, dep_sids)
        service_dep_relations = dep_relation_repo.get_service_dependencies(tenant.tenant_id, service.service_id)
        # handle dependencies attribute
        depend_ids = [{
            "dep_order": dep.dep_order,
            "dep_service_type": dep.dep_service_type,
            "depend_service_id": dep.dep_service_id,
            "service_id": dep.service_id,
            "tenant_id": dep.tenant_id
        } for dep in service_dep_relations]
        data["depend_ids"] = depend_ids
        # handle port attribute
        ports = port_repo.get_service_ports(tenant.tenant_id, service.service_id)
        ports_info = ports.values('container_port', 'mapping_port', 'protocol', 'port_alias', 'is_inner_service',
                                  'is_outer_service', 'k8s_service_name')

        if ports_info:
            data["ports_info"] = list(ports_info)
        # handle env attribute
        envs_info = env_var_repo.get_service_env(tenant.tenant_id, service.service_id).values(
            'container_port', 'name', 'attr_name', 'attr_value', 'is_change', 'scope')
        if envs_info:
            data["envs_info"] = list(envs_info)
        # handle volume attribute
        volume_info = volume_repo.get_service_volumes_with_config_file(service.service_id)
        if volume_info:
            volume_list = []
            for volume in volume_info:
                volume_dict = model_to_dict(volume)
                if volume.volume_type == "config-file":
                    config_file = volume_repo.get_service_config_file(volume)
                    if config_file:
                        volume_dict.update({"file_content": config_file.file_content})
                volume_list.append(volume_dict)
            data["volumes_info"] = volume_list

        logger.debug(tenant.tenant_name + " start create_service:" + datetime.datetime.now().strftime('%Y%m%d%H%M%S'))
        # handle dep volume attribute
        mnt_info = mnt_repo.get_service_mnts(service.tenant_id, service.service_id)
        if mnt_info:
            data["dep_volumes_info"] = [{
                "dep_service_id": mnt.dep_service_id,
                "volume_path": mnt.mnt_dir,
                "volume_name": mnt.mnt_name
            } for mnt in mnt_info]

        # etcd keys
        data["etcd_key"] = service.check_uuid

        # runtime os name
        # label_service is the singleton from app_config/__init__.py (shadows the submodule); mypy can't see it
        data["os_type"] = label_service.get_service_os_name(service)  # type: ignore[attr-defined]

        # app id
        app_id = service_group_relation_repo.get_group_id_by_service(service)
        # NOTE: get_group_id_by_service may return None; potential latent None-bug.
        region_app_id = region_app_repo.get_region_app_id(service.service_region, app_id)  # type: ignore[arg-type]
        data["app_id"] = region_app_id

        # handle component monitor
        monitors = service_monitor_repo.get_component_service_monitors(tenant.tenant_id, service.service_id).values(
            'name', 'service_show_name', 'path', 'port', 'interval')
        if monitors:
            data["component_monitors"] = list(monitors)

        # handle component probe
        probes = probe_repo.get_service_probe(service.service_id).values(
            'service_id', 'probe_id', 'mode', 'scheme', 'path', 'port', 'cmd', 'http_header', 'initial_delay_second',
            'period_second', 'timeout_second', 'is_used', 'failure_threshold', 'success_threshold')
        if probes:
            probe_list: List[Any] = list(probes)
            for i in range(len(probe_list)):
                probe_list[i]['is_used'] = 1 if probe_list[i]['is_used'] else 0
            data["component_probes"] = probe_list
        # handle gateway rules
        http_rules = http_rule_repo.get_service_domains(service.service_id)
        if http_rules:
            rule_data = []
            for rule in http_rules:
                rule_data.append(self.__init_http_rule_for_region(tenant, service, rule, user_name))
            data["http_rules"] = rule_data

        stream_rule = tcp_domain.get_service_tcpdomains(service.service_id)
        if stream_rule:
            tcp_rule_data = []
            for tcp_rule in stream_rule:
                tcp_rule_data.append(self.__init_stream_rule_for_region(tenant, service, tcp_rule, user_name))
            data["tcp_rules"] = tcp_rule_data
        if not service.k8s_component_name:
            service.k8s_component_name = service.service_alias
        data["k8s_component_name"] = service.k8s_component_name
        data["job_strategy"] = service.job_strategy
        component_k8s_attributes = self.__get_component_k8s_attributes_payload(service)
        if component_k8s_attributes:
            data["component_k8s_attributes"] = component_k8s_attributes
        # Region 侧可能已经存在同名组件（镜像创建后再切换构建源、重复触发部署、
        # 或检查流程重置 create_status 后重跑本函数）。此时再调用 AddService 会让
        # rbd-api 的整笔事务回滚，端口/环境变量等子资源一并丢失，最终 k8s 里没有
        # Service、对外地址 404（2026-10-27 事故）。这里做成幂等：
        #   已存在 → 用 update_service 同步最新配置；不存在 → 走 create_service。
        if self.__region_service_exists(tenant, service):
            logger.info(
                "region service already exists, sync by update: %s/%s",
                tenant.tenant_name,
                service.service_alias,
            )
            region_api.update_service(service.service_region, tenant.tenant_name, service.service_alias, data)
        else:
            if app_id and service.k8s_component_name and self.is_k8s_component_name_duplicate(
                    app_id, service.k8s_component_name, service.service_id, include_active_drafts=False):
                raise ServiceHandleException(
                    msg="k8s component name exists",
                    msg_show="组件英文名已存在，请修改组件英文名后重试",
                    status_code=400,
                    error_code=20802)
            # Create in region and let region persist the current k8s attrs in the same request.
            region_api.create_service(service.service_region, tenant.tenant_name, data)
        # Legacy fallback: if the payload had no attrs, keep the old sync path.
        if not component_k8s_attributes:
            self.__sync_k8s_attributes_to_region(tenant, service)
        # conponent install complete
        service.create_status = "complete"
        service.save()
        arch_service.update_affinity_by_arch(service.arch, tenant, service.service_region, service)
        return service

    def __region_service_exists(self, tenant: Tenants, service: TenantServiceInfo) -> bool:
        """判断组件是否已在 region 注册。

        查不到（404）或查询失败都按「不存在」处理，保持原有创建行为；只有明确
        查到记录才切换成 update，避免把正常创建流程变成更新。
        """
        try:
            existing = region_api.get_service_info(service.service_region, tenant.tenant_name, service.service_alias)
        except Exception as exc:  # noqa: BLE001 - 查询失败不应阻塞创建
            logger.warning(
                "check region service failed, fallback to create: %s/%s err=%s",
                tenant.tenant_name,
                service.service_alias,
                exc,
            )
            return False
        return bool(existing)

    def __sync_k8s_attributes_to_region(self, tenant: Tenants, service: TenantServiceInfo) -> None:
        """Sync k8s attributes from console DB to region DB after component is registered in region."""
        try:
            attrs = k8s_attribute_repo.get_by_component_id(service.service_id)
            logger.info("[compose-debug] sync k8s attributes to region: service={0}, count={1}".format(
                service.service_id, attrs.count()))
            for attr in attrs:
                if is_private_vm_attribute(attr.name):
                    continue
                body = {"name": attr.name, "save_type": attr.save_type, "attribute_value": attr.attribute_value}
                log_value = "<redacted>" if is_vm_login_log_redacted_attribute_name(attr.name) else attr.attribute_value
                logger.info("[compose-debug] syncing k8s attribute to region: name={0}, value={1}".format(attr.name, log_value))
                try:
                    region_api.create_component_k8s_attribute(tenant.tenant_name, service.service_region, service.service_alias,
                                                              body)
                    logger.info("[compose-debug] synced k8s attribute {0} to region OK".format(attr.name))
                except Exception as e:
                    if "already exist" in str(e):
                        try:
                            region_api.update_component_k8s_attribute(tenant.tenant_name, service.service_region,
                                                                      service.service_alias, body)
                            logger.info("[compose-debug] updated existing k8s attribute {0} in region".format(attr.name))
                            continue
                        except Exception as update_err:
                            logger.warning("[compose-debug] update existing k8s attribute {0} to region FAILED: {1}".format(
                                attr.name, update_err))
                    logger.warning("[compose-debug] sync k8s attribute {0} to region FAILED: {1}".format(attr.name, e))
        except Exception as e:
            logger.warning("[compose-debug] query k8s attributes for sync FAILED: {0}".format(e))

    def __get_component_k8s_attributes_payload(self, service: TenantServiceInfo) -> list:
        attrs = k8s_attribute_repo.get_by_component_id(service.service_id)
        if not attrs:
            return []
        payload = []
        removed_vm_runtime_attrs = {
            "vm_network_mode",
            "vm_network_name",
            "vm_fixed_ip",
            "vm_gateway",
            "vm_dns_servers",
            "vm_os_family",
        }
        for attr in attrs:
            if is_private_vm_attribute(attr.name):
                continue
            if getattr(service, "extend_method", "") == "vm" and attr.name in removed_vm_runtime_attrs:
                continue
            payload.append({
                "name": attr.name,
                "save_type": attr.save_type,
                "attribute_value": attr.attribute_value,
            })
        return payload

    def __init_stream_rule_for_region(self, tenant: Tenants, service: TenantServiceInfo, rule: Any, user_name: str) -> dict:

        data: TypingDict[str, Any] = dict()
        data["tcp_rule_id"] = rule.tcp_rule_id
        data["service_id"] = service.service_id
        data["container_port"] = rule.container_port
        hp = rule.end_point.split(":")
        if len(hp) == 2:
            data["ip"] = hp[0]
            data["port"] = int(hp[1])
        if rule.rule_extensions:
            rule_extensions = []
            for ext in rule.rule_extensions.split(","):
                ext_info = ext.split(":")
                if len(ext_info) == 2:
                    rule_extensions.append({"key": ext_info[0], "value": ext_info[1]})
            data["rule_extensions"] = rule_extensions
        return data

    def __init_http_rule_for_region(self, tenant: Tenants, service: TenantServiceInfo, rule: Any, user_name: str) -> dict:
        certificate_info = None
        if rule.certificate_id:
            certificate_info = http_rule_repo.get_certificate_by_pk(int(rule.certificate_id))
        data: TypingDict[str, Any] = dict()
        data["uuid"] = make_uuid(rule.domain_name)
        data["domain"] = rule.domain_name
        data["service_id"] = service.service_id
        data["tenant_id"] = tenant.tenant_id
        data["tenant_name"] = tenant.tenant_name
        data["protocol"] = rule.protocol
        data["container_port"] = int(rule.container_port)
        data["add_time"] = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        data["add_user"] = user_name
        data["enterprise_id"] = tenant.enterprise_id
        data["http_rule_id"] = rule.http_rule_id
        data["path"] = rule.domain_path
        data["cookie"] = rule.domain_cookie
        data["header"] = rule.domain_heander
        data["weight"] = rule.the_weight
        if rule.rule_extensions:
            rule_extensions = []
            for ext in rule.rule_extensions.split(","):
                ext_info = ext.split(":")
                if len(ext_info) == 2:
                    rule_extensions.append({"key": ext_info[0], "value": ext_info[1]})
            data["rule_extensions"] = rule_extensions
        data["certificate"] = ""
        data["private_key"] = ""
        data["certificate_name"] = ""
        data["certificate_id"] = ""
        if certificate_info:
            data["certificate"] = base64.b64decode(certificate_info.certificate).decode()
            data["private_key"] = certificate_info.private_key
            data["certificate_name"] = certificate_info.alias
            data["certificate_id"] = certificate_info.certificate_id
        data["path_rewrite"] = rule.path_rewrite
        rewrites = rule.rewrites if rule.rewrites else []
        if isinstance(rewrites, str):
            rewrites = eval(rewrites)
        data["rewrites"] = rewrites
        return data

    def __init_create_data(self, tenant: Tenants, service: TenantServiceInfo, user_name: str, do_deploy: bool,
                           dep_sids: Any) -> dict:
        data: TypingDict[str, Any] = dict()
        data["tenant_id"] = tenant.tenant_id
        data["service_id"] = service.service_id
        data["service_key"] = service.service_key
        data["comment"] = service.desc
        data["image_name"] = service.image
        data["container_cpu"] = int(service.min_cpu)
        data["container_gpu"] = int(service.container_gpu)
        data["container_memory"] = int(service.min_memory)
        data["volume_path"] = "vol" + service.service_id[0:10]
        data["extend_method"] = service.extend_method
        data["status"] = 0
        data["replicas"] = service.min_node
        data["service_alias"] = service.service_alias
        data["service_version"] = service.version
        data["container_env"] = service.env
        data["container_cmd"] = service.cmd
        data["node_label"] = ""
        data["deploy_version"] = service.deploy_version if do_deploy else None
        data["domain"] = tenant.tenant_name
        data["category"] = service.category
        data["operator"] = user_name
        data["service_type"] = service.service_type
        data["extend_info"] = {"ports": [], "envs": []}
        data["namespace"] = service.namespace
        data["code_from"] = service.code_from
        data["dep_sids"] = dep_sids
        data["port_type"] = service.port_type
        data["ports_info"] = []
        data["envs_info"] = []
        data["volumes_info"] = []
        data["enterprise_id"] = tenant.enterprise_id
        data["service_name"] = service.service_name
        return data

    def add_service_default_porbe(self, tenant: Tenants, service: TenantServiceInfo) -> Tuple[int, str, Any]:
        ports = port_service.get_service_ports(service)
        port_length = len(ports)
        if port_length >= 1:
            container_port = ports[0].container_port
            for p in ports:
                if p.is_outer_service:
                    container_port = p.container_port
            data = {
                "service_id": service.service_id,
                "scheme": "tcp",
                "path": "",
                "port": container_port,
                "cmd": "",
                "http_header": "",
                "initial_delay_second": 4,
                "period_second": 3,
                "timeout_second": 5,
                "failure_threshold": 3,
                "success_threshold": 1,
                "is_used": True,
                "probe_id": make_uuid(),
                "mode": "readiness"
            }
            return probe_service.add_service_probe(tenant, service, data)
        return 200, "success", None

    def update_check_app(self, tenant: Tenants, service: TenantServiceInfo, data: dict, user: Users) -> Tuple[int, str]:

        service_source = service_source_repo.get_service_source(tenant.tenant_id, service.service_id)
        if service.extend_method == "vm":
            volumes = volume_repo.get_service_volumes_with_config_file(service.service_id)
            disk_cap = data.get("disk_cap")
            disk_volume_type = data.get("disk_volume_type")
            if len(volumes) == 0:
                settings = {'volume_capacity': disk_cap}
                # volume_service is the app_config/__init__.py singleton (shadows submodule); mypy can't see it
                settings, _ = volume_service.build_vm_live_migration_volume_settings(  # type: ignore[attr-defined]
                    tenant, service, disk_volume_type, settings)
                volume_service.add_service_volume(  # type: ignore[attr-defined]
                    tenant,
                    service,
                    "/disk",
                    disk_volume_type,
                    "disk",
                    "",
                    settings,
                    user.nick_name,
                    mode=None)
            else:
                # NOTE: in this else branch len(volumes) != 0, so volume is non-None (invariant).
                volume = volumes.filter(volume_name="disk").first() or volumes.first()
                settings = {'volume_capacity': disk_cap}
                if disk_volume_type:
                    settings, option = volume_service.build_vm_live_migration_volume_settings(  # type: ignore[attr-defined]
                        tenant, service, disk_volume_type, settings)
                    volume.volume_type = disk_volume_type  # type: ignore[union-attr]
                    volume.access_mode = settings.get("access_mode", volume.access_mode)  # type: ignore[union-attr]
                    volume.volume_provider_name = option.get("provisioner", "")  # type: ignore[union-attr]
                volume.volume_capacity = disk_cap  # type: ignore[union-attr]
                volume.save()  # type: ignore[union-attr]

        service_cname = data.get("service_cname", service.service_cname)
        image = data.get("image", service.image)
        cmd = data.get("cmd", service.cmd)
        docker_cmd = data.get("docker_cmd", service.docker_cmd)
        git_url = data.get("git_url", service.git_url)
        min_memory = data.get("min_memory", service.min_memory)
        min_memory = int(min_memory)
        min_cpu = data.get("min_cpu")
        job_strategy = data.get("job_strategy")
        if isinstance(min_cpu, str):
            min_cpu = int(min_cpu)
        if type(min_cpu) is not int or min_cpu < 0:
            min_cpu = baseService.calculate_service_cpu(service.service_region, min_memory)

        extend_method = data.get("extend_method", service.extend_method)

        service.service_cname = service_cname
        service.min_memory = min_memory
        service.min_cpu = min_cpu
        service.extend_method = extend_method
        service.image = image
        service.cmd = cmd
        service.git_url = git_url
        service.docker_cmd = docker_cmd
        service.job_strategy = job_strategy
        service.save()

        user_name = data.get("user_name", None)
        password = data.get("password", None)
        if user_name is not None:
            if not service_source:
                params = {
                    "team_id": tenant.tenant_id,
                    "service_id": service.service_id,
                    "user_name": user_name,
                    "password": password,
                }
                service_source_repo.create_service_source(**params)
            else:
                service_source.user_name = user_name
                service_source.password = password
                service_source.save()
        return 200, "success"

    def generate_service_cname(self, tenant: Tenants, service_cname: str, region: str) -> str:
        rt_name = service_cname
        while True:
            service = service_repo.get_service_by_region_tenant_and_name(tenant.tenant_id, rt_name, region)
            if service:
                temp_name = ''.join(random.sample(string.ascii_lowercase + string.digits, 4))
                rt_name = "{0}_{1}".format(service_cname, temp_name)
            else:
                break
        return rt_name

    def create_third_party_service(self,
                                   tenant: Tenants,
                                   service: TenantServiceInfo,
                                   user_name: str,
                                   is_inner_service: bool = False) -> TenantServiceInfo:
        data = self.__init_third_party_data(tenant, service, user_name)
        # env var
        envs_info = env_var_repo.get_service_env(tenant.tenant_id, service.service_id).values(
            'container_port', 'name', 'attr_name', 'attr_value', 'is_change', 'scope')
        if envs_info:
            data["envs_info"] = list(envs_info)
        # 端口
        ports = port_repo.get_service_ports(tenant.tenant_id, service.service_id)
        ports_info = ports.values('container_port', 'mapping_port', 'protocol', 'port_alias', 'is_inner_service',
                                  'is_outer_service', 'k8s_service_name')
        if ports_info:
            data["ports_info"] = list(ports_info)

        # endpoints
        endpoints = service_endpoints_repo.get_service_endpoints_by_service_id(service.service_id).first()
        if endpoints:
            if endpoints.endpoints_type == "static":
                eps = json.loads(endpoints.endpoints_info)
                validate_endpoints_info(eps)
            endpoints_dict = dict()
            # endpoint source config
            endpoints_dict[endpoints.endpoints_type] = json.loads(endpoints.endpoints_info)
            data["endpoints"] = endpoints_dict
        data["kind"] = service.service_source
        # etcd keys
        data["etcd_key"] = service.check_uuid
        # 数据中心创建
        app_id = service_group_relation_repo.get_group_id_by_service(service)
        # NOTE: get_group_id_by_service may return None; potential latent None-bug.
        region_app_id = region_app_repo.get_region_app_id(service.service_region, app_id)  # type: ignore[arg-type]
        data["app_id"] = region_app_id
        if not service.k8s_component_name:
            service.k8s_component_name = service.service_alias
        data["k8s_component_name"] = service.k8s_component_name
        logger.debug('create third component from region, data: {0}'.format(data))
        region_api.create_service(service.service_region, tenant.tenant_name, data)
        # 将组件创建状态变更为创建完成
        service.create_status = "complete"
        service.save()
        return service

    def __init_third_party_data(self, tenant: Tenants, service: TenantServiceInfo, user_name: str) -> dict:
        data: TypingDict[str, Any] = dict()
        data["tenant_id"] = tenant.tenant_id
        data["service_id"] = service.service_id
        data["service_alias"] = service.service_alias
        data["protocol"] = service.protocol
        data["ports_info"] = []
        data["enterprise_id"] = tenant.enterprise_id
        data["operator"] = user_name
        data["namespace"] = service.namespace
        data["service_key"] = service.service_key
        data["port_type"] = service.port_type
        return data

    def get_service_by_service_key(self, service: TenantServiceInfo, dep_service_key: str) -> Optional[TenantServiceInfo]:
        """
        get service according to service_key that is sometimes called service_share_uuid.
        """
        group_id = service_group_relation_repo.get_group_id_by_service(service)
        # NOTE: get_group_id_by_service may return None; potential latent None-bug.
        dep_services = service_repo.list_by_svc_share_uuids(group_id, [dep_service_key])  # type: ignore[arg-type]
        if not dep_services:
            logger.warning("service share uuid: {}; failed to get dep service: \
                service not found".format(dep_service_key))
            return None
        return dep_services[0]

    def get_code_long_build_version(self, eid: str, region: str, lang: str, show: Any, build_strategy: str = "") -> list:
        # NOTE: get_lang_version may return None; potential latent None-bug.
        return region_api.get_lang_version(eid, region, lang, show, build_strategy).get("list", [])  # type: ignore[union-attr]


class AppMarketService(object):
    def get_app_markets(self,
                        enterprise_id: str,
                        extend: str,
                        user_id: Optional[str] = None,
                        for_publish: bool = False) -> list:
        """获取应用市场列表"""
        markets = app_market_repo.get_app_markets(enterprise_id, user_id, for_publish)

        if for_publish:
            # 发布用途时创建默认应用市场（如果需要）
            app_market_repo.create_default_app_market_if_not_exists(markets, enterprise_id, user_id)
        else:
            # 非发布用途，创建默认的非个人应用市场
            app_market_repo.create_default_app_market_if_not_exists(markets, enterprise_id, None)

        market_list = []
        market: Any
        for market in markets:
            dt = {
                "access_key": market.access_key,
                "name": market.name,
                "url": market.url,
                "enterprise_id": market.enterprise_id,
                "type": market.type,
                "domain": market.domain,
                "ID": market.ID,
            }
            if extend == "true":
                version = "1.0"
                if is_cloud_market_disabled():
                    market.description = None
                    market.alias = market.name
                    market.status = 0
                    market.create_time = None
                    market.access_actions = []
                else:
                    try:
                        extend_info = app_store.get_market(market)
                        market.description = extend_info.description
                        market.alias = extend_info.name
                        market.status = extend_info.status
                        market.create_time = extend_info.create_time
                        market.access_actions = extend_info.access_actions
                        version = extend_info.version if hasattr(extend_info, "version") else version
                    except Exception as e:
                        logger.exception(e)
                        market.description = None
                        market.alias = market.name
                        market.status = 0
                        market.create_time = None
                        market.access_actions = []
                dt.update({
                    "description": market.description,
                    "alias": market.alias,
                    "status": market.status,
                    "access_actions": market.access_actions,
                    "version": version
                })
            market_list.append(dt)
        return market_list

    def get_app_market(self,
                       enterprise_id: str,
                       market_name: str,
                       user_id: Optional[str] = None,
                       extend: str = "false",
                       raise_exception: bool = False) -> Tuple[dict, Any]:
        market: Any = app_market_repo.get_app_market_by_name(enterprise_id,
                                                             market_name,
                                                             user_id=user_id if os.getenv("USE_SAAS") else None,
                                                             raise_exception=raise_exception)
        dt = {
            "access_key": market.access_key,
            "name": market.name,
            "url": market.url,
            "type": market.type,
            "domain": market.domain,
            "ID": market.ID,
        }
        if extend == "true":
            version = "1.0"
            if is_cloud_market_disabled():
                market.description = None
                market.alias = market.name
                market.status = 0
                market.access_actions = []
            else:
                try:
                    extend_info = app_store.get_market(market)
                    market.description = extend_info.description
                    market.alias = extend_info.name
                    market.status = extend_info.status
                    market.access_actions = extend_info.access_actions
                    version = extend_info.version if extend_info.version else version
                except Exception as e:
                    logger.debug(e)
                    market.description = None
                    market.alias = None
                    market.status = 0
                    market.access_actions = []
            if raise_exception and not is_cloud_market_disabled():
                if market.status == 0:
                    raise ServiceHandleException(msg="call market error", msg_show="应用商店状态异常")
            dt.update({
                "description": market.description,
                "alias": market.alias,
                "status": market.status,
                "access_actions": market.access_actions,
                "version": version
            })
        return dt, market

    def get_app_market_by_name(self,
                               enterprise_id: str,
                               name: str,
                               user_id: Optional[str] = None,
                               raise_exception: bool = False) -> Any:
        """根据名称获取应用市场"""
        return app_market_repo.get_app_market_by_name(enterprise_id,
                                                      name,
                                                      user_id=user_id if os.getenv("USE_SAAS") else None,
                                                      raise_exception=raise_exception)

    def get_app_market_by_domain_url(self, enterprise_id: str, domain: str, url: str, raise_exception: bool = False) -> Any:
        return app_market_repo.get_app_market_by_domain_url(enterprise_id, domain, url, raise_exception=raise_exception)

    def create_app_market(self, data: dict, user_id: Optional[str] = None) -> Any:
        """创建应用市场"""
        exit_market = app_market_repo.get_app_market_by_name(enterprise_id=data["enterprise_id"],
                                                             name=data["name"],
                                                             user_id=user_id if os.getenv("USE_SAAS") else None)
        if exit_market:
            raise ServiceHandleException(msg="name exist", msg_show="标识已存在", status_code=400)

        return app_market_repo.create_app_market(user_id=user_id, **data)

    @transaction.atomic
    def batch_create_app_market(self, eid: str, data: Any, user_id: Optional[str] = None) -> list:
        """批量创建应用市场"""
        if data is not None:
            for dt in data:
                exist_market = app_market_repo.get_app_market_by_name(enterprise_id=eid,
                                                                      name=dt["name"],
                                                                      user_id=user_id if os.getenv("USE_SAAS") else None)
                if exist_market:
                    # NOTE: update_access_key expects str user_id but user_id may be None; potential latent None-bug.
                    app_market_repo.update_access_key(enterprise_id=eid,
                                                      name=dt["name"],
                                                      access_key=dt["access_key"],
                                                      user_id=user_id)  # type: ignore[arg-type]
                    continue
                app_market_repo.create_app_market(user_id=user_id, **dt)
        return self.get_app_markets(eid, extend="true", user_id=user_id, for_publish=bool(user_id))

    def update_app_market(self, app_market: AppMarket, data: dict) -> AppMarket:
        exit_market = app_market_repo.get_app_market_by_name(enterprise_id=data["enterprise_id"], name=data["name"])
        if exit_market:
            if exit_market.ID != app_market.ID:
                raise ServiceHandleException(msg="name exist", msg_show="标识已存在", status_code=400)
        app_market.name = data["name"]
        app_market.type = data["type"]
        app_market.enterprise_id = data["enterprise_id"]
        app_market.url = data["url"]
        app_market.access_key = data["access_key"]
        app_market.domain = data["domain"]
        app_market.save()
        return app_market

    def app_models_serializers(self, market: AppMarket, data: Any, extend: bool = False) -> list:
        app_models = []

        if data:
            for dt in data:
                versions = []
                app_arch = dict()
                for version in dt.versions:
                    arch = version.arch if version.arch else "amd64"
                    app_arch[arch] = 1
                    versions.append({
                        "arch": arch,
                        "is_plugin": version.is_plugin,
                        "app_key_id": version.app_key_id,
                        "app_version": version.app_version,
                        "app_version_alias": version.app_version_alias,
                        "create_time": version.create_time,
                        "desc": version.desc,
                        "rainbond_version": version.desc,
                        "update_time": version.update_time,
                        "update_version": version.update_version,
                        "cpu": version.cpu,
                        "memory": version.memory,
                    })
                market_info = {
                    "app_id": dt.app_key_id,
                    "app_name": dt.name,
                    "update_time": dt.update_time,
                    "local_market_id": market.ID,
                    "local_market_name": market.name,
                    "enterprise_id": market.enterprise_id,
                    "source": "market",
                    "versions": versions,
                    "arch": app_arch.keys(),
                    "tags": [t for t in dt.tags],
                    "logo": dt.logo,
                    "market_id": dt.market_id,
                    "market_name": dt.market_name,
                    "market_url": dt.market_url,
                    "install_number": dt.install_count,
                    "describe": dt.desc,
                    "dev_status": dt.dev_status,
                    "app_detail_url": dt.app_detail_url,
                    "create_time": dt.create_time,
                    "download_number": dt.download_count,
                    "details": dt.introduction,
                    "details_html": dt.introduction_html,
                    "is_official": dt.is_official,
                    "publish_type": dt.publish_type,
                    "start_count": dt.start_count,
                }
                app_models.append(Dict(market_info))
        return app_models

    def app_model_serializers(self, market: AppMarket, data: Any, extend: bool = False) -> Any:
        app_model = {}
        if data:
            app_model = {
                "app_id": data.app_key_id,
                "app_name": data.name,
                "update_time": data.update_time,
                "local_market_id": market.ID,
                "enterprise_id": market.enterprise_id,
                "source": "market",
            }
            if extend:
                app_model.update({
                    "market_id": data.market_id,
                    "logo": data.logo,
                    "market_name": data.market_name,
                    "market_url": data.market_url,
                    "install_number": data.install_count,
                    "describe": data.desc,
                    "dev_status": data.dev_status,
                    "app_detail_url": data.app_detail_url,
                    "create_time": data.create_time,
                    "download_number": data.download_count,
                    "details": data.introduction,
                    "details_html": data.introduction_html,
                    "is_official": data.is_official,
                    "publish_type": data.publish_type,
                    "start_count": data.start_count,
                    "versions": data.versions,
                    "tags": data.tags,
                })
        return Dict(app_model)

    def app_model_versions_serializers(self, market: AppMarket, data: Any, extend: bool = False) -> list:
        app_models = []
        if data:
            for dt in data:
                version = {
                    "app_id": dt.app_key_id,
                    "version": dt.app_version,
                    "version_alias": dt.app_version_alias,
                    "update_version": dt.update_version,
                    "app_version_info": dt.desc,
                    "rainbond_version": dt.rainbond_version,
                    "create_time": dt.create_time,
                    "update_time": dt.update_time,
                    "enterprise_id": market.enterprise_id,
                    "local_market_id": market.ID,
                }
                app_models.append(Dict(version))
        return app_models

    def app_model_version_serializers(self, market: AppMarket, data: Any, extend: bool = False) -> Any:
        version = {}
        if data:
            version = {
                "is_plugin": data.is_plugin,
                "template_type": data.template_type,
                "template": data.template,
                "delivery_mode": data.delivery_mode,
                "update_time": data.update_time,
                "version": data.version,
                "version_alias": data.version_alias,
                "update_version": data.update_version,
                "app_version_info": data.description,
                "rainbond_version": data.rainbond_version,
                "create_time": data.create_time,
                "app_id": data.app_key_id,
                "app_name": data.app_name,
                "enterprise_id": market.enterprise_id,
                "local_market_id": market.ID,
            }
        return Dict(version)

    def get_market_app_list(self,
                            market: AppMarket,
                            page: int = 1,
                            page_size: int = 10,
                            query: Optional[str] = None,
                            query_all: bool = False,
                            extend: bool = False,
                            arch: str = "") -> Tuple[Any, Any, Any, Any]:
        if is_cloud_market_disabled():
            return [], page, page_size, 0
        results = app_store.get_apps(market, page=page, page_size=page_size, query=query, query_all=query_all, arch=arch)
        data = self.app_models_serializers(market, results.apps, extend=extend)
        return data, results.page, results.page_size, results.total

    def get_market_plugins_apps(self,
                                market: AppMarket,
                                page: int = 1,
                                page_size: int = 10,
                                query: Optional[str] = None,
                                query_all: bool = False,
                                extend: bool = False) -> Tuple[Any, Any, Any, Any]:
        if is_cloud_market_disabled():
            return [], page, page_size, 0
        results = app_store.get_plugins_apps(market, page=page, page_size=page_size, query=query, query_all=query_all)
        data = self.app_models_serializers(market, results.apps, extend=extend)
        return data, results.page, results.page_size, results.total

    def get_market_app_models(self,
                              market: AppMarket,
                              page: int = 1,
                              page_size: int = 10,
                              query: Optional[str] = None,
                              query_all: bool = False,
                              extend: bool = False) -> Tuple[Any, Any, Any, Any]:
        if is_cloud_market_disabled():
            return [], page, page_size, 0
        results = app_store.get_apps_templates(market, page=page, page_size=page_size, query=query, query_all=query_all)
        data = self.app_models_serializers(market, results.apps, extend=extend)
        return data, results.page, results.page_size, results.total

    def get_market_app_model(self, market: AppMarket, app_id: str, extend: bool = False) -> Any:
        if is_cloud_market_disabled():
            return Dict({})
        results = app_store.get_app(market, app_id)
        return self.app_model_serializers(market, results, extend=extend)

    def get_market_app_model_versions(self,
                                      market: AppMarket,
                                      app_id: str,
                                      query_all: bool = False,
                                      extend: bool = False) -> list:
        if not app_id:
            raise ServiceHandleException(msg="param app_id can`t be null", msg_show="参数app_id不能为空")
        if is_cloud_market_disabled():
            return []
        results = app_store.get_app_versions(market, app_id, query_all=query_all)
        data = self.app_model_versions_serializers(market, results.versions, extend=extend)
        return data

    def get_market_app_model_version(self,
                                     market: AppMarket,
                                     app_id: str,
                                     version: str,
                                     for_install: bool = False,
                                     extend: bool = False,
                                     get_template: bool = False) -> Any:
        if not app_id:
            raise ServiceHandleException(msg="param app_id can`t be null", msg_show="参数app_id不能为空")
        if is_cloud_market_disabled():
            return Dict({})
        results = app_store.get_app_version(market, app_id, version, for_install=for_install, get_template=get_template)
        data = self.app_model_version_serializers(market, results, extend=extend)
        return data

    def cloud_app_model_to_db_model(self,
                                    market: AppMarket,
                                    app_id: str,
                                    version: Optional[str],
                                    for_install: bool = False) -> Tuple[RainbondCenterApp, Optional[RainbondCenterAppVersion]]:
        app = app_store.get_app(market, app_id)
        rainbond_app_version = None
        app_template = None
        try:
            if version:
                app_template = app_store.get_app_version(market, app_id, version, for_install=for_install, get_template=True)
        except ServiceHandleException as e:
            if e.status_code != 404:
                logger.exception(e)
            app_template = None
        rainbond_app = RainbondCenterApp(app_id=app.app_key_id,
                                         app_name=app.name,
                                         dev_status=app.dev_status,
                                         source="market",
                                         scope="goodrain",
                                         describe=app.desc,
                                         details=app.introduction,
                                         pic=app.logo,
                                         create_time=app.create_time,
                                         update_time=app.update_time)
        rainbond_app.market_name = market.name  # type: ignore[attr-defined]
        if app_template:
            serialized_template = app_template.template
            for version_info in (getattr(app, "versions", None) or []):
                if getattr(version_info, "app_version", None) != app_template.version:
                    continue
                cpu = getattr(version_info, "cpu", None)
                memory = getattr(version_info, "memory", None)
                if cpu is not None or memory is not None:
                    template = json.loads(serialized_template)
                    template["_market_resource_requirements"] = {
                        "cpu": cpu,
                        "memory": memory,
                    }
                    serialized_template = json.dumps(template)
                break
            rainbond_app_version = RainbondCenterAppVersion(
                app_id=app.app_key_id,
                app_template=serialized_template,
                version=app_template.version,
                version_alias=app_template.version_alias,
                template_version=app_template.rainbond_version,
                app_version_info=app_template.description,
                update_time=app_template.update_time,
                is_official=True,
                arch=app_template.arch,
            )
            rainbond_app_version.template_type = app_template.template_type
        return rainbond_app, rainbond_app_version

    def create_market_app_model(self, market: AppMarket, body: dict) -> Any:
        return app_store.create_app(market, body)

    def create_market_app_model_version(self, market: AppMarket, app_id: str, body: dict) -> None:
        app_store.create_app_version(market, app_id, body)

    def list_bindable_markets(self, eid: str, market_name: str, market_url: str, access_key: str) -> list:
        if market_name:
            market = app_market_service.get_app_market_by_name(eid, market_name)
        else:
            market = AppMarket(url=market_url, access_key=access_key)

        bindable_markets = app_store.list_bindable_markets(market)
        if not bindable_markets:
            return []

        return [bm.to_dict() for bm in bindable_markets]

    def get_market_orgs(self, market: AppMarket) -> list:
        if is_cloud_market_disabled():
            return []
        results = app_store.get_orgs(market)
        return self.org_serializers(results)

    def org_serializers(self, data: Any) -> list:
        organizations = []
        if not data:
            return []
        for dt in data:
            org = {
                "eid": dt.eid,
                "name": dt.name,
                "org_id": dt.org_id,
                "desc": dt.desc,
            }
            organizations.append(Dict(org))
        return organizations

    def update_market_app(self, app_id: str, upgrade_group_id: str, app_model_key: str, version: str) -> None:
        # plugins
        # config groups
        # app
        # create update record
        # build, update or nothing
        return


class PackageUploadService(object):
    def get_upload_record(self, team_name: str, region: str, event_id: str) -> Optional[PackageUploadRecord]:
        return PackageUploadRecord.objects.filter(team_name=team_name, region=region, event_id=event_id).first()

    def create_upload_record(self, **params: Any) -> PackageUploadRecord:
        return PackageUploadRecord.objects.create(**params)

    def get_last_upload_record(self, team_name: str, region: str, component_id: str) -> Optional[PackageUploadRecord]:
        if component_id:
            return PackageUploadRecord.objects.filter(team_name=team_name,
                                                      region=region,
                                                      component_id=component_id,
                                                      status="unfinished").order_by("-create_time").first()
        return PackageUploadRecord.objects.filter(team_name=team_name, region=region,
                                                  status="unfinished").order_by("-create_time").first()

    def update_upload_record(self, team_name: str, event_id: str, **data: Any) -> int:
        return PackageUploadRecord.objects.filter(team_name=team_name, event_id=event_id).update(**data)

    def get_name_by_component_id(self, component_ids: Any) -> list:
        package_names = []
        for component_id in component_ids:
            res = PackageUploadRecord.objects.filter(component_id=component_id,
                                                     status="finished").order_by("-create_time").first()
            if res:
                # NOTE: res.source_dir may be None; potential latent None-bug.
                package_name = eval(res.source_dir)  # type: ignore[arg-type]
                package_names += package_name
        return package_names


app_service = AppService()
app_market_service = AppMarketService()
package_upload_service = PackageUploadService()
