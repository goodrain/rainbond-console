# -*- coding: utf8 -*-
import copy
import logging
import os
import traceback
from typing import Any, List, Optional

from addict import Dict
from console.exception.exceptions import AuthenticationInfoHasExpiredError, ConfigExistError
from console.exception.main import (BusinessException, NoPermissionsError, ResourceNotEnoughException, ServiceHandleException,
                                    AbortRequest)
from console.models.main import EnterpriseUserPerm, OAuthServices, PermsInfo, UserOAuthServices, RegionConfig
# repository
from console.repositories.enterprise_repo import (enterprise_repo, enterprise_user_perm_repo)
from console.repositories.group import group_repo
from console.repositories.user_repo import user_repo
from console.repositories.upgrade_repo import upgrade_repo
from console.repositories.region_repo import region_repo
from console.repositories.perm_repo import optimized_role_perm_repo
# service
from console.services.group_service import group_service
from console.services.user_services import user_services
from console.utils.database_errors import is_transient_database_error
from console.utils.external_http_errors import is_retryable_external_http_error
from console.utils import perms
from console.utils.oauth.oauth_types import get_oauth_instance
from django.core.exceptions import PermissionDenied
from django.db import OperationalError
from django.http import Http404
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as trans

from console.utils.perms import get_perms, APP
from default_region import make_uuid
from goodrain_web import errors
from rest_framework import exceptions, status
from rest_framework.exceptions import ErrorDetail, NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView, set_rollback
from www.apiclient.regionapibaseclient import RegionApiBaseHttpClient
from www.models.main import TenantEnterprise, Tenants, TenantServiceInfo, ServiceGroup, Users
from www.utils.return_message import get_exception_message
from console.login.jwt_authentication import (JSONWebTokenAuthentication, JWTAuthenticationSafe)  # noqa: F401
from console.services.auth.authentication import InternalTokenAuthentication

logger = logging.getLogger("default")


def _normalize_error_detail(detail: Any) -> Any:
    if isinstance(detail, ErrorDetail):
        return str(detail)
    if isinstance(detail, dict):
        return {key: _normalize_error_detail(value) for key, value in detail.items()}
    if isinstance(detail, list):
        return [_normalize_error_detail(value) for value in detail]
    if isinstance(detail, tuple):
        return tuple(_normalize_error_detail(value) for value in detail)
    return detail


class BaseApiView(APIView):
    permission_classes = (AllowAny, )
    authentication_classes = (JWTAuthenticationSafe, )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super(BaseApiView, self).__init__(*args, **kwargs)
        self.report = Dict({"ok": True})


class AlowAnyApiView(APIView):
    """
    该API不需要通过任何认证
    """
    permission_classes = (AllowAny, )
    authentication_classes = ()

    user: Any

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super(AlowAnyApiView, self).__init__(*args, **kwargs)
        self.report = Dict({"ok": True})
        self.user = None

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        self.user = request.user


class JWTAuthApiView(APIView):
    permission_classes = (IsAuthenticated, )
    authentication_classes = (InternalTokenAuthentication, JSONWebTokenAuthentication)

    # Context attributes are populated in initial() before any handler runs; type them
    # to the runtime contract so subclass views get clean self.<attr> access. The None
    # defaults in __init__ are a transient pre-initial state (see P5 progress doc).
    user: Users
    enterprise: TenantEnterprise
    user_perms: List[Any]
    is_enterprise_admin: bool
    tenant_name: str
    tenant: Tenants
    team: Tenants

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super(JWTAuthApiView, self).__init__(*args, **kwargs)
        self.report = Dict({"ok": True})
        self.user = None  # type: ignore[assignment]
        self.enterprise = None  # type: ignore[assignment]
        self.is_enterprise_admin = False
        self.user_perms = None  # type: ignore[assignment]

    def check_perms(self, request: Request, *args: Any, **kwargs: Any) -> None:
        """
        校验用户是否具有指定的权限。
        Args:
            request: 请求对象。
            args: 位置参数。
            kwargs: 关键字参数。
        Raises:
            NoPermissionsError: 如果用户缺少权限，则引发此异常。
        """
        if kwargs.get("__message"):
            # 如果消息中没有当前请求方法对应的权限，则抛出权限错误
            if kwargs["__message"].get(request.META.get("REQUEST_METHOD").lower()) is None:  # type: ignore[union-attr]
                raise NoPermissionsError
            # 获取当前请求方法需要的权限
            request_perms = kwargs["__message"][request.META.get("REQUEST_METHOD").lower()]["perms"]  # type: ignore[union-attr]
            if kwargs.get("app_id"):
                pass
            # 检查用户是否具有请求所需的所有权限
            if request_perms and (len(set(request_perms) & set(self.user_perms)) != len(set(request_perms))):
                logger.info("no permission. request perms: {}. user perms: {}".format(request_perms, self.user_perms))
                raise NoPermissionsError

    def has_perms(self, request_perms: Any) -> None:
        if request_perms and (len(set(request_perms) & set(self.user_perms)) != len(set(request_perms))):
            print("---------------")
            logger.info("no permission. request perms: {}. user perms: {}".format(request_perms, self.user_perms))
            raise NoPermissionsError

    def get_perms(self) -> None:
        self.user_perms = []
        # NOTE: Users.user_id is an int AutoField and enterprise_id is nullable, but the
        # service signatures take str — systemic int-as-str / nullable mismatch (backlog).
        admin_roles = user_services.list_roles(self.user.enterprise_id, self.user.user_id)  # type: ignore[arg-type]
        self.user_perms = list(perms.list_enterprise_perm_codes_by_roles(admin_roles))

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        self.user = request.user  # type: ignore[assignment]
        self.enterprise = TenantEnterprise.objects.filter(
            enterprise_id=self.user.enterprise_id).first()  # type: ignore[assignment]
        self.is_enterprise_admin = enterprise_user_perm_repo.is_admin(self.user.enterprise_id,  # type: ignore[arg-type]
                                                                      self.user.user_id)  # type: ignore[arg-type]
        self.get_perms()
        self.check_perms(request, *args, **kwargs)
        self.tenant_name = kwargs.get("tenantName", None)  # type: ignore[assignment]
        if self.tenant_name:
            try:
                self.tenant = Tenants.objects.get(tenant_name=self.tenant_name, enterprise_id=self.user.enterprise_id)
                self.team = self.tenant
            except Tenants.DoesNotExist:
                raise ServiceHandleException(msg="team not found", msg_show="团队不存在")


class EnterpriseAdminView(JWTAuthApiView):
    ent_user: Users

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super(EnterpriseAdminView, self).__init__(*args, **kwargs)
        self.ent_user = None  # type: ignore[assignment]

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super(EnterpriseAdminView, self).initial(request, *args, **kwargs)
        user_id = kwargs.get("user_id")
        if user_id:
            user = user_repo.get_enterprise_user_by_id(self.enterprise.enterprise_id, user_id)
            if not user:
                raise ServiceHandleException("user not found", "用户不存在", status_code=404)
            self.ent_user = user


class CloudEnterpriseCenterView(JWTAuthApiView):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super(CloudEnterpriseCenterView, self).__init__(*args, **kwargs)
        self.oauth_instance = None
        self.oauth = None
        self.oauth_user = None

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super(CloudEnterpriseCenterView, self).initial(request, *args, **kwargs)
        if not os.getenv("IS_PUBLIC", False):
            return
        try:
            oauth_service = OAuthServices.objects.get(oauth_type="enterprisecenter", ID=1, user_id=self.user.user_id)
            pre_enterprise_center = os.getenv("PRE_ENTERPRISE_CENTER", None)
            if pre_enterprise_center:
                oauth_service = OAuthServices.objects.get(name=pre_enterprise_center,
                                                          oauth_type="enterprisecenter",
                                                          user_id=self.user.user_id)
            oauth_user = UserOAuthServices.objects.get(service_id=oauth_service.ID, user_id=self.user.user_id)
        except OAuthServices.DoesNotExist:
            raise NotFound("enterprise center oauth server not found")
        except UserOAuthServices.DoesNotExist:
            msg = _('用户身份未在企业中心认证')
            raise AuthenticationInfoHasExpiredError(msg)
        self.oauth_instance = get_oauth_instance(oauth_service.oauth_type, oauth_service, oauth_user)
        if not self.oauth_instance:
            msg = _('未找到企业中心OAuth服务类型')
            raise AuthenticationInfoHasExpiredError(msg)


class TenantHeaderView(JWTAuthApiView):
    team_name: str
    perm_app_id: Any
    perm_apps: List[Any]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super(TenantHeaderView, self).__init__(*args, **kwargs)
        self.tenant_name = None  # type: ignore[assignment]
        self.team_name = None  # type: ignore[assignment]
        self.tenant = None  # type: ignore[assignment]
        self.team = None  # type: ignore[assignment]
        self.report = Dict({"ok": True})
        self.user = None  # type: ignore[assignment]
        self.is_team_owner = False
        self.perm_app_id = ""
        self.perm_apps = []

    def get_perms(self) -> None:
        """
        获取用户的权限列表。

        用户权限由以下几部分组成：
        1. 用户拥有的管理员角色的权限；
        2. 如果用户是团队所有者，则包含团队权限和团队所有者权限；
        3. 如果用户是团队成员，则根据其角色获取相应的权限；
        4. 如果用户有指定的应用权限，则添加该应用的权限；
        5. 如果用户有指定的应用组权限，则添加该应用组的权限。

        Returns:
            list: 用户的权限列表。
        """
        # 初始化用户权限列表
        self.user_perms = []

        # 获取用户拥有的管理员角色
        # NOTE: systemic int-as-str / nullable enterprise_id mismatch (backlog).
        admin_roles = user_services.list_roles(self.user.enterprise_id, self.user.user_id)  # type: ignore[arg-type]
        self.user_perms = list(perms.list_enterprise_perm_codes_by_roles(admin_roles))

        # 如果用户是团队所有者，添加团队权限和团队所有者权限
        if self.is_team_owner:
            team_perms = list(PermsInfo.objects.filter(kind="team").values_list("code", flat=True))
            self.user_perms.extend(team_perms)
            self.user_perms.append(100001)
            self.perm_apps = [-1]
        else:
            # ========== 优化：使用 JOIN 查询替代嵌套子查询 ==========
            # 一次性获取用户在团队中的所有权限（全局 + 应用）
            all_perms = optimized_role_perm_repo.get_user_team_all_perms(
                user_id=self.user.user_id,  # type: ignore[arg-type]
                tenant_id=self.tenant.tenant_id)

            # 添加全局团队权限（app_id = -1）
            global_perm_codes = all_perms.get('global_perms', [])
            self.user_perms.extend(global_perm_codes)

            # 检查是否有全局应用管理权限（300002）
            # 同时检查企业级权限，让企业管理员也能看到所有应用
            if 300002 in global_perm_codes or 300002 in self.user_perms:
                self.perm_apps = [-1]

            # 如果指定了特定应用ID
            if self.perm_app_id or self.perm_app_id == 0:
                app = ServiceGroup.objects.filter(ID=self.perm_app_id).first()
                if self.perm_app_id == 0 or (app and app.username == self.user.nick_name):
                    app_perms = get_perms(copy.deepcopy(APP), "app", "app")
                    code = [a[2] for a in app_perms]
                    self.user_perms.extend(code)
                else:
                    # 优化：使用 JOIN 查询获取应用权限
                    app_perm_codes = all_perms.get('app_perms', {}).get(self.perm_app_id, [])
                    self.user_perms.extend(app_perm_codes)

            if not self.perm_apps:
                # 收集所有有 300002 权限的应用
                app_perms_dict = all_perms.get('app_perms', {})
                self.perm_apps = [app_id for app_id, perm_codes in app_perms_dict.items() if 300002 in perm_codes]
                # 添加用户创建的应用
                created_app_ids = ServiceGroup.objects.filter(tenant_id=self.tenant.tenant_id,
                                                              username=self.user.nick_name).values_list("ID", flat=True)
                self.perm_apps.extend(created_app_ids)
                self.perm_apps = list(set(self.perm_apps))
        self.user_perms = list(set(self.user_perms))

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        """
        初始化请求相关的实例变量，包括用户信息、企业信息、团队信息和权限信息。

        Args:
            request (Request): 请求对象。
            *args: 其他位置参数。
            **kwargs: 其他关键字参数。

        Raises:
            AbortRequest: 如果无法找到team_name或tenant，则抛出请求中止异常。
        """
        request_path = getattr(request, 'path', '') or getattr(request, 'path_info', '')
        is_resource_center_log_request = '/resource-center/pods/' in request_path and request_path.endswith('/logs')
        # 设置当前用户
        self.user = request.user  # type: ignore[assignment]

        # 根据用户的enterprise_id获取企业信息
        self.enterprise = TenantEnterprise.objects.filter(
            enterprise_id=self.user.enterprise_id).first()  # type: ignore[assignment]

        # 根据企业ID和用户ID获取用户权限信息，设置企业管理员标识
        enterprise_user_perms = EnterpriseUserPerm.objects.filter(enterprise_id=self.user.enterprise_id,
                                                                  user_id=self.user.user_id).first()
        if enterprise_user_perms:
            self.is_enterprise_admin = True

        # 获取租户名称
        self.tenant_name = kwargs.get("tenantName", None)  # type: ignore[assignment]
        if not self.tenant_name:
            self.tenant_name = kwargs.get("team_name", None)  # type: ignore[assignment]
        if not self.tenant_name:
            self.tenant_name = request.META.get('HTTP_X_TEAM_NAME', None)  # type: ignore[assignment]
        if not self.tenant_name:
            self.tenant_name = self.request.COOKIES.get('team', None)  # type: ignore[assignment]
        if not self.tenant_name:
            self.tenant_name = self.request.COOKIES.get('team_name', None)  # type: ignore[assignment]
        if not self.tenant_name:
            self.tenant_name = self.request.GET.get('team_name', None)  # type: ignore[assignment]
        self.team_name = self.tenant_name

        # 如果租户名称不存在，抛出异常
        if not self.tenant_name:
            if is_resource_center_log_request:
                logger.warning("resource center log tenant resolution failed path=%s", request.get_full_path())
            raise AbortRequest(msg="team_name not found!", msg_show="请求参数缺少team_name", status_code=404)

        try:
            # 尝试根据租户名称获取租户信息
            self.tenant = Tenants.objects.get(tenant_name=self.tenant_name)
            self.team = self.tenant
        except Tenants.DoesNotExist:
            try:
                # 如果根据租户名称获取失败，尝试根据租户ID获取租户信息
                self.tenant = Tenants.objects.get(tenant_id=self.tenant_name)
                self.team = self.tenant
            except Tenants.DoesNotExist:
                raise AbortRequest(msg="tenant {0} not found".format(self.tenant_name), msg_show="团队不存在", status_code=404)

        if is_resource_center_log_request:
            logger.info(
                "resource center log tenant context user_id=%s team_name=%s region_name=%s team_namespace=%s",
                getattr(self.user, "user_id", ""),
                self.tenant_name,
                kwargs.get("region_name", None),
                getattr(self.tenant, "namespace", ""),
            )

        # 获取权限应用ID
        if kwargs.get("app_id"):
            try:
                self.perm_app_id = int(kwargs.get("app_id"))  # type: ignore[arg-type]
            except Exception:
                self.perm_app_id = -1
        if request.GET.get("group_id"):
            try:
                self.perm_app_id = int(request.GET.get("group_id"))  # type: ignore[arg-type]
            except Exception:
                self.perm_app_id = -1
        if request.GET.get("app_id"):
            try:
                self.perm_app_id = int(request.GET.get("app_id"))  # type: ignore[arg-type]
            except Exception:
                self.perm_app_id = -1
        if kwargs.get("group_id"):
            try:
                self.perm_app_id = int(kwargs.get("group_id"))  # type: ignore[arg-type]
            except Exception:
                self.perm_app_id = -1
        request_data = None
        try:
            request_data = request.data
        except exceptions.UnsupportedMediaType:
            request_data = None
        if isinstance(request_data, dict) and request_data.get("group_id"):
            if request_data.get("is_demo"):
                self.perm_app_id = -1
            else:
                try:
                    self.perm_app_id = int(request_data.get("group_id"))  # type: ignore[arg-type]
                except Exception:
                    self.perm_app_id = -1
        if isinstance(request_data, dict) and request_data.get("app_id"):
            try:
                self.perm_app_id = int(request_data.get("app_id"))  # type: ignore[arg-type]
            except Exception:
                self.perm_app_id = -1
        # 根据服务别名获取服务信息，并设置权限应用ID
        if kwargs.get("serviceAlias"):
            service_alias = kwargs.get("serviceAlias")
            services = TenantServiceInfo.objects.filter(service_alias=service_alias, tenant_id=self.tenant.tenant_id)
            if services:
                s_groups = group_service.get_service_group_info(services[0].service_id)
                if s_groups:
                    self.perm_app_id = s_groups.ID

        if self.user.user_id == self.tenant.creater:
            self.is_team_owner = True
        self.enterprise = TenantEnterprise.objects.filter(
            enterprise_id=self.tenant.enterprise_id).first()  # type: ignore[assignment]
        self.is_enterprise_admin = False
        enterprise_user_perms = EnterpriseUserPerm.objects.filter(enterprise_id=self.tenant.enterprise_id,
                                                                  user_id=self.user.user_id).first()
        if enterprise_user_perms:
            self.is_enterprise_admin = True
        self.get_perms()
        self.check_perms(request, *args, **kwargs)


class RegionTenantHeaderView(TenantHeaderView):
    response_region: str
    region_name: str
    region: RegionConfig

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super(RegionTenantHeaderView, self).__init__(*args, **kwargs)
        self.response_region = None  # type: ignore[assignment]
        self.region_name = None  # type: ignore[assignment]
        self.region = None  # type: ignore[assignment]

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super(RegionTenantHeaderView, self).initial(request, *args, **kwargs)
        self.response_region = kwargs.get("region_name", None)  # type: ignore[assignment]
        if not self.response_region:
            self.response_region = request.GET.get("region_name", None)  # type: ignore[assignment]
        if not self.response_region:
            self.response_region = request.GET.get("region", None)  # type: ignore[assignment]
        if not self.response_region:
            self.response_region = request.META.get('HTTP_X_REGION_NAME', None)  # type: ignore[assignment]
        if not self.response_region:
            self.response_region = self.request.COOKIES.get('region_name', None)  # type: ignore[assignment]
        self.region_name = self.response_region
        if not self.response_region:
            raise ImportError("region_name not found !")
        region = region_repo.get_region_by_region_name(self.region_name)
        if not region:
            raise AbortRequest("region not found", "数据中心不存在", status_code=404, error_code=404)
        self.region = region


class RegionTenantHeaderCloudEnterpriseCenterView(RegionTenantHeaderView, CloudEnterpriseCenterView):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super(RegionTenantHeaderCloudEnterpriseCenterView, self).__init__(*args, **kwargs)

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        RegionTenantHeaderView.initial(self, request, *args, **kwargs)
        CloudEnterpriseCenterView.initial(self, request, *args, **kwargs)


class ApplicationView(RegionTenantHeaderView):
    app: ServiceGroup
    app_id: Any

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super(ApplicationView, self).__init__(*args, **kwargs)
        self.app = None  # type: ignore[assignment]
        self.app_id = None

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super(ApplicationView, self).initial(request, *args, **kwargs)
        app_id = kwargs.get("app_id") if kwargs.get("app_id") else kwargs.get("group_id")
        app_id = app_id if app_id else request.data.get("group_id")

        if app_id == "源码构建示例":
            groups = ServiceGroup.objects.filter(tenant_id=self.tenant.tenant_id,
                                                 region_name=self.region_name,
                                                 group_name="源码构建示例")
            k8s_app_name = "sourcecode-demo"
            if groups:
                app_id = groups[0].ID
            else:
                k8s_apps = ServiceGroup.objects.filter(tenant_id=self.tenant.tenant_id,
                                                       region_name=self.region_name,
                                                       k8s_app="sourcecode-demo")
                if k8s_apps:
                    k8s_app_name += make_uuid()[:6]
                # NOTE: demo path passes None for several create_app str params and a
                # nullable enterprise_id; legacy caller-side mismatch (behavior preserved).
                data = group_service.create_app(
                    self.tenant,
                    self.region_name,
                    "源码构建示例",
                    None,  # type: ignore[arg-type]
                    self.user.get_username(),
                    None,  # type: ignore[arg-type]
                    None,  # type: ignore[arg-type]
                    None,  # type: ignore[arg-type]
                    None,  # type: ignore[arg-type]
                    self.user.enterprise_id,  # type: ignore[arg-type]
                    None,  # type: ignore[arg-type]
                    k8s_app=k8s_app_name)
                app_id = data["group_id"]

        app = group_repo.get_group_by_pk(self.tenant.tenant_id, self.region_name, app_id)  # type: ignore[arg-type]
        if not app:
            raise ServiceHandleException("app not found", "应用不存在", status_code=404)
        self.app = app
        self.app_id = self.app.ID

        # update update_time if the http method is not a get.
        if request.method != 'GET':
            group_repo.update_group_time(app_id)  # type: ignore[arg-type]


class AppUpgradeRecordView(ApplicationView):
    app_upgrade_record: Any

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super(AppUpgradeRecordView, self).__init__(*args, **kwargs)
        self.app_upgrade_record = None

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super(AppUpgradeRecordView, self).initial(request, *args, **kwargs)
        record_id = kwargs.get("record_id") if kwargs.get("record_id") else kwargs.get("upgrade_record_id")
        self.app_upgrade_record = upgrade_repo.get_by_record_id(record_id)  # type: ignore[arg-type]


class ApplicationViewCloudEnterpriseCenterView(ApplicationView, CloudEnterpriseCenterView):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super(ApplicationViewCloudEnterpriseCenterView, self).__init__(*args, **kwargs)

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        ApplicationView.initial(self, request, *args, **kwargs)
        CloudEnterpriseCenterView.initial(self, request, *args, **kwargs)


class TeamOwnerView(RegionTenantHeaderView):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super(TeamOwnerView, self).__init__(*args, **kwargs)

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super(TeamOwnerView, self).initial(request, *args, **kwargs)
        if not self.is_team_owner:
            raise NoPermissionsError


class EnterpriseHeaderView(JWTAuthApiView):
    enterprise_id: str

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super(EnterpriseHeaderView, self).__init__(*args, **kwargs)
        self.enterprise = None  # type: ignore[assignment]
        self.enterprise_id = None  # type: ignore[assignment]

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super(EnterpriseHeaderView, self).initial(request, *args, **kwargs)
        eid = kwargs.get("eid", None)
        enterprise_id = kwargs.get("enterprise_id", eid)
        if not enterprise_id:
            raise ImportError("enterprise_id not found !")
        self.enterprise = enterprise_repo.get_enterprise_by_enterprise_id(enterprise_id)  # type: ignore[assignment]
        if not self.enterprise:
            raise NotFound("enterprise id: {};enterprise not found".format(enterprise_id))
        self.enterprise_id = enterprise_id


def custom_exception_handler(exc: Exception, context: Any) -> Optional[Response]:
    """
        Returns the response that should be used for any given exception.

        By default we handle the REST framework `APIException`, and also
        Django's built-in `Http404` and `PermissionDenied` exceptions.

        Any unhandled exceptions may return `None`, which will cause a 500 error
        to be raised.
    """
    if isinstance(exc, RegionApiBaseHttpClient.InvalidLicenseError):
        data = {"code": 10400, "msg": "invalid license", "msg_show": "license不正确或已过期"}
        return Response(data, status=401)
    if isinstance(exc, OperationalError) and is_transient_database_error(exc):
        logger.warning("transient database connection failure")
        error = ServiceHandleException(
            msg="database unavailable",
            msg_show="数据库暂不可用，请稍后重试",
            status_code=503,
            error_code=503,
            details={
                "retryable": True,
                "reason": "database_connection"
            },
        )
        response = error.response
        response["Retry-After"] = "3"
        return response
    if isinstance(exc, ConfigExistError):
        return ServiceHandleException(
            msg="config already exists",
            msg_show=str(exc),
            status_code=409,
            error_code=409,
        ).response
    if is_retryable_external_http_error(exc):
        logger.warning("external HTTP service unavailable")
        error = ServiceHandleException(
            msg="external service unavailable",
            msg_show="外部服务暂不可用，请稍后重试",
            status_code=502,
            error_code=502,
            details={
                "retryable": True,
                "reason": "external_http"
            },
        )
        response = error.response
        response["Retry-After"] = "3"
        return response
    if isinstance(exc, ServiceHandleException):
        response = exc.response
        if exc.status_code == 503 and isinstance(exc.details, dict) and exc.details.get("retryable") is True:
            response["Retry-After"] = "3"
        return response
    elif isinstance(exc, ResourceNotEnoughException):
        data = {
            "code": 10406,
            "msg": "resource is not enough",
            "msg_show": get_exception_message(exc),
        }  # type: ignore[attr-defined]
        return Response(data, status=412)
    elif isinstance(exc, RegionApiBaseHttpClient.CallApiFrequentError):
        data = {"code": 409, "msg": "wait a moment please", "msg_show": "操作过于频繁，请稍后再试"}
        return Response(data, status=409)
    elif isinstance(exc, RegionApiBaseHttpClient.CallApiError):
        message = get_exception_message(exc)
        try:
            upstream_status = int(message.get("httpcode") or 0)
        except (TypeError, ValueError):
            upstream_status = 0
        if upstream_status == 404:
            data = {"code": 404, "msg": "region no found this resource", "msg_show": "数据中心资源不存在"}
        elif upstream_status >= 500:
            error = ServiceHandleException(
                msg="region upstream error",
                msg_show="数据中心服务异常，请稍后重试",
                status_code=502,
                error_code=502,
                details={
                    "retryable": True,
                    "reason": "region_upstream_error",
                    "upstream_status": upstream_status,
                },
            )
            response = error.response
            response["Retry-After"] = "3"
            return response
        else:
            error_body = message.get('body', {})
            if isinstance(error_body, dict) and error_body.get('msg'):
                core_error = error_body['msg']
            else:
                core_error = str(message)
            data = {"code": 400, "msg": message, "msg_show": "数据中心操作故障 {}".format(core_error)}
        return Response(data, status=data["code"])  # type: ignore[arg-type]
    elif isinstance(exc, ValidationError):
        logger.debug(exc)
        return Response(
            {
                "detail": "参数错误",
                "err": _normalize_error_detail(exc.detail),
                "code": 20400,
                "error_type": exc.__class__.__name__,
            },
            status=exc.status_code)
    elif isinstance(exc, exceptions.APIException):
        headers = {}
        if getattr(exc, 'auth_header', None):
            headers['WWW-Authenticate'] = exc.auth_header  # type: ignore[attr-defined]
        if getattr(exc, 'wait', None):
            headers['Retry-After'] = '%d' % exc.wait  # type: ignore[attr-defined]

        if isinstance(exc.detail, dict):
            data = exc.detail  # type: ignore[assignment]
        else:
            data = {'detail': exc.detail}

        set_rollback()
        # 处理数据为标准返回格式
        msg_show = "{0}".format(exc.detail)
        if isinstance(exc, exceptions.PermissionDenied):
            detail_text = "{0}".format(exc.detail)
            if detail_text == "enterprise administrator access required":
                msg_show = "仅平台管理员可执行该操作"
            elif detail_text == "enterprise context required":
                msg_show = "缺少企业上下文，无法执行该操作"
            else:
                msg_show = "您无权限执行此操作"
        data.update({
            "code": exc.status_code,
            "msg": "{0}".format(exc.detail),
            "msg_show": msg_show,
            "error_type": exc.__class__.__name__,
        })
        return Response(data, status=exc.status_code, headers=headers)
    elif isinstance(exc, AuthenticationInfoHasExpiredError):
        data = {"code": 10405, "msg": "Signature has expired.", "msg_show": "身份认证信息失败，请登录"}
        return Response(data, status=401)
    elif isinstance(exc, Http404):
        msg = trans('Not found.')
        data = {'detail': str(msg)}
        # 处理数据为标准返回格式
        data.update({"code": status.HTTP_404_NOT_FOUND, "msg": "{0}".format(str(msg)), "msg_show": "{0}".format(str(msg))})
        set_rollback()
        return Response(data, status=status.HTTP_404_NOT_FOUND)
    elif isinstance(exc, PermissionDenied):
        msg = trans('Permission denied.')
        data = {'detail': str(msg)}
        # 处理数据为标准返回格式
        data.update({"code": status.HTTP_403_FORBIDDEN, "msg": "{0}".format(str(msg)), "msg_show": "{0}".format("不允许的操作")})
        set_rollback()
        return Response(data, status=status.HTTP_403_FORBIDDEN)
    elif isinstance(exc, errors.PermissionDenied):
        msg = trans('Permission denied.')
        data = {'detail': str(msg)}
        # 处理数据为标准返回格式
        data.update({"code": status.HTTP_403_FORBIDDEN, "msg": "{0}".format(str(msg)), "msg_show": "{0}".format("您无权限执行此操作")})
        set_rollback()
        return Response(data, status=status.HTTP_403_FORBIDDEN)
    elif isinstance(exc, BusinessException):
        return exc.get_response()
    elif isinstance(exc, ImportError):
        # 处理数据为标准返回格式
        data = {
            "code": status.HTTP_400_BAD_REQUEST,
            "msg": get_exception_message(exc) if hasattr(exc, 'message') else '',
            "msg_show": "{0}".format("请求参数不全")
        }
        return Response(data, status=status.HTTP_400_BAD_REQUEST)
    else:
        logger.exception(exc)
        error_info = {
            "code": 10401,
            "msg": "internal server error",
            "msg_show": "服务器内部错误，请稍后重试",
            "error_type": exc.__class__.__name__,
        }
        return Response(error_info, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
