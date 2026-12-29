# -*- coding: utf-8 -*-
import logging
import os
from functools import wraps
from typing import Any, Callable, List, Optional, ParamSpec, Tuple, TypeVar, Union

from console.exception.bcode import ErrOauthServiceExists, ErrOauthUserNotFound, ErrOauthServiceNotFound
from console.exception.main import ServiceHandleException
from console.models.main import OAuthServices, UserOAuthServices
from console.utils.oauth.oauth_types import (get_oauth_instance, support_oauth_type)
from console.services.oauth_identity_config import (
    is_identity_type, normalize_identity_config, require_identity_admin, serialize_identity_service,
)
from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet

logger = logging.getLogger('default')

P = ParamSpec("P")
T = TypeVar("T")


def oauth_name_transaction(method: Callable[P, T]) -> Callable[P, T]:
    @wraps(method)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
        try:
            with transaction.atomic():
                return method(*args, **kwargs)
        except IntegrityError as exc:
            message = str(exc)
            if "uk_oauth_name_scope" in message or "oauth_service.name_scope, oauth_service.name" in message:
                raise ErrOauthServiceExists() from exc
            raise
    return wrapped


class OAuthRepo(object):
    @staticmethod
    def _auto_create_user_value(value: Any, eid: Optional[str], user_id: Optional[str],
                                service: Optional[OAuthServices] = None, system: bool = False) -> bool:
        current = service.auto_create_user if service is not None else False
        enabled = value.get("auto_create_user", current)
        if not isinstance(enabled, bool):
            raise ServiceHandleException("invalid auto_create_user", "自动创建账号开关必须为布尔值")
        if not enabled and not current:
            return False
        if not eid or not user_id:
            raise ServiceHandleException("administrator required", "仅平台管理员可配置自动创建账号", status_code=403)
        from console.repositories.enterprise_repo import enterprise_user_perm_repo
        from www.models.main import Users
        actor = Users.objects.filter(user_id=user_id, enterprise_id=eid, is_active=True).first()
        if not actor or not (actor.sys_admin or enterprise_user_perm_repo.is_admin(eid or "", user_id or "")):
            raise ServiceHandleException("administrator required", "仅平台管理员可配置自动创建账号", status_code=403)
        is_system = service.system if service is not None else system
        oauth_type = service.oauth_type if service is not None else value["oauth_type"]
        service_eid = service.eid if service is not None else value["eid"]
        if service_eid != eid or value["eid"] != eid:
            raise ServiceHandleException("OAuth enterprise mismatch", "不能修改其他企业的 OAuth 自动创建账号配置", status_code=403)
        if enabled and (is_system is not True or oauth_type not in ("gitlab", "custom") or not value["is_console"]):
            raise ServiceHandleException("unsupported provisioning service", "仅当前企业的平台 GitLab 或自定义 OAuth 服务支持自动创建账号")
        return enabled

    def get_conosle_oauth_service(self, eid: str, user_id: str) -> Optional[OAuthServices]:
        return OAuthServices.objects.filter(eid=eid, is_deleted=False, is_console=True, user_id=user_id).first()

    def get_all_oauth_services(self, eid: str, user_id: str) -> "QuerySet[OAuthServices]":
        return OAuthServices.objects.filter(eid=eid, is_deleted=False, user_id=user_id)

    def get_oauth_services(self, eid: str, user_id: str) -> "QuerySet[OAuthServices]":
        return OAuthServices.objects.filter(eid=eid, is_deleted=False, enable=True, user_id=user_id)

    def get_oauth_services_by_type(self, oauth_type: str, eid: str, user_id: str) -> "QuerySet[OAuthServices]":
        return OAuthServices.objects.filter(oauth_type=oauth_type, eid=eid, enable=True, is_deleted=False, user_id=user_id)

    def get_all_oauth_services_by_system(self, eid: str, is_system: bool = True) -> "QuerySet[OAuthServices]":
        """
        Get all OAuth services filtered by system status
        :param eid: enterprise ID
        :param is_system: if True, get only system (public) services; if False, get non-system (private) services
        :return: QuerySet of OAuthServices
        """
        return OAuthServices.objects.filter(eid=eid, is_deleted=False, system=is_system)

    def get_oauth_services_by_service_id(self, service_id: Optional[str] = None) -> Optional[OAuthServices]:
        if not service_id:
            pre_enterprise_center = os.getenv("PRE_ENTERPRISE_CENTER", None)
            if pre_enterprise_center:
                return OAuthServices.objects.get(name=pre_enterprise_center, oauth_type="enterprisecenter")
            return OAuthServices.objects.filter(oauth_type="enterprisecenter", enable=True, is_deleted=False).first()
        try:
            service_pk = int(service_id)
        except (TypeError, ValueError):
            raise ErrOauthServiceNotFound
        try:
            return OAuthServices.objects.get(ID=service_pk, enable=True, is_deleted=False)
        except OAuthServices.DoesNotExist:
            raise ErrOauthServiceNotFound

    @staticmethod
    def get_by_client_id(client_id: str, user_id: str) -> OAuthServices:
        try:
            return OAuthServices.objects.get(client_id=client_id, enable=True, is_deleted=False, user_id=user_id)
        except OAuthServices.DoesNotExist:
            raise ErrOauthServiceNotFound

    def open_get_oauth_services_by_service_id(self, service_id: str) -> Optional[OAuthServices]:
        return OAuthServices.objects.filter(ID=service_id, is_deleted=False).first()

    @staticmethod
    def get_by_name(name: str, user_id: Union[int, str], eid: Optional[str], system: bool = False,
                    exclude_id: Optional[int] = None, oauth_type: Optional[str] = None) -> OAuthServices:
        scope = OAuthServices.get_name_scope(eid, user_id, system, oauth_type=oauth_type)
        queryset: QuerySet[OAuthServices] = OAuthServices.objects.all()
        if exclude_id is not None:
            queryset = queryset.exclude(ID=exclude_id)
        return queryset.get(name=name, name_scope=scope)

    @staticmethod
    def _resolve_oauth_endpoints(instance: Any, value: dict[str, Any],
                                 old_service: Optional[OAuthServices] = None) -> Tuple[str, str, str]:
        home_url = value["home_url"]
        oauth_type = value.get("oauth_type") or (old_service.oauth_type if old_service is not None else "")
        if oauth_type == "custom":
            auth_input = (value.get("auth_path") or value.get("auth_url")
                          or (old_service.auth_url if old_service is not None and old_service.home_url == home_url else ""))
            token_input = (value.get("access_token_path") or value.get("access_token_url")
                           or (old_service.access_token_url
                               if old_service is not None and old_service.home_url == home_url else ""))
            api_input = (value.get("api_path") or value.get("api_url")
                         or (old_service.api_url if old_service is not None and old_service.home_url == home_url else ""))
            return (
                instance.get_auth_url(home_url=home_url, auth_path=auth_input),
                instance.get_access_token_url(home_url=home_url, access_token_path=token_input),
                instance.get_user_url(home_url=home_url, api_path=api_input),
            )
        return (
            instance.get_auth_url(home_url=home_url),
            instance.get_access_token_url(home_url=home_url),
            instance.get_user_url(home_url=home_url),
        )

    @oauth_name_transaction
    def create_or_update_oauth_services(self, values: Any, eid: Optional[str] = None,
                                        user_id: str = "") -> "QuerySet[OAuthServices]":
        querysetlist = []
        identity_changed = False
        for value in values:
            existing = OAuthServices.objects.filter(pk=value.get("service_id")).first() if value.get("service_id") else None
            if is_identity_type(value.get("oauth_type")) or (existing and is_identity_type(existing.oauth_type)):
                self._save_identity_service(value, eid, user_id)
                identity_changed = True
                continue
            instance = get_oauth_instance(value["oauth_type"])
            value["home_url"] = value["home_url"].strip().strip("/")
            auth_url, access_token_url, api_url = self._resolve_oauth_endpoints(instance, value, existing)
            is_git = instance.is_git_oauth()
            if value.get("service_id") is None:
                if not value.get("is_deleted", False):
                    try:
                        self.get_by_name(value["name"], user_id, value["eid"], value.get("system", False),
                                         oauth_type=value["oauth_type"])
                        raise ErrOauthServiceExists
                    except OAuthServices.DoesNotExist:
                        pass

                querysetlist.append(
                    OAuthServices(
                        name=value["name"],
                        name_scope=OAuthServices.get_name_scope(
                            value["eid"], user_id, value.get("system", False), value.get("is_deleted", False),
                            value["oauth_type"]),
                        client_id=value["client_id"],
                        eid=value["eid"],
                        client_secret=value["client_secret"],
                        redirect_uri=value["redirect_uri"],
                        oauth_type=value["oauth_type"],
                        home_url=value["home_url"],
                        auth_url=auth_url,
                        access_token_url=access_token_url,
                        api_url=api_url,
                        is_auto_login=value["is_auto_login"],
                        is_console=value["is_console"],
                        is_deleted=value.get("is_deleted", False),
                        is_git=is_git,
                        user_id=user_id,
                        system=value.get("system", False),
                        auto_create_user=self._auto_create_user_value(value, eid, user_id, system=value.get("system", False)),
                    )
                )
            else:
                if value.get("is_deleted"):
                    self.delete_oauth_service(service_id=value.get("service_id"), eid=eid, user_id=user_id)
                else:
                    old_service = self.open_get_oauth_services_by_service_id(service_id=value.get("service_id"))
                    if old_service is None:
                        raise ErrOauthServiceNotFound
                    try:
                        self.get_by_name(value["name"], old_service.user_id, old_service.eid, old_service.system,
                                         exclude_id=old_service.ID, oauth_type=old_service.oauth_type)
                        raise ErrOauthServiceExists
                    except OAuthServices.DoesNotExist:
                        pass
                    auto_create_user = self._auto_create_user_value(value, eid, user_id, service=old_service)
                    if old_service.home_url != value["home_url"]:
                        UserOAuthServices.objects.filter(service_id=value.get("service_id")).delete()
                    OAuthServices.objects.filter(ID=value["service_id"]).update(
                        name=value["name"],
                        eid=old_service.eid,
                        client_id=value.get("client_id") or old_service.client_id,
                        client_secret=value.get("client_secret") or old_service.client_secret,
                        redirect_uri=value["redirect_uri"],
                        home_url=value["home_url"],
                        auth_url=auth_url,
                        access_token_url=access_token_url,
                        api_url=api_url,
                        enable=value["enable"],
                        is_auto_login=value["is_auto_login"],
                        is_console=value["is_console"],
                        auto_create_user=auto_create_user)
            if eid is None:
                eid = value["eid"]
        OAuthServices.objects.bulk_create(querysetlist)
        owned = Q(user_id=user_id)
        if identity_changed:
            owned |= Q(oauth_type__in=("auth0", "feishu"), system=True)
        return OAuthServices.objects.filter(owned, eid=eid)

    def _save_identity_service(self, value: dict[str, Any], eid: Optional[str], user_id: str) -> None:
        service_id = value.get("service_id")
        service = OAuthServices.objects.select_for_update().filter(pk=service_id).first() if service_id else None
        if service_id and service is None:
            raise ErrOauthServiceNotFound
        fields = normalize_identity_config(value, eid, user_id, service)
        try:
            self.get_by_name(fields["name"], user_id, eid, True, exclude_id=service_id, oauth_type=fields["oauth_type"])
            raise ErrOauthServiceExists
        except OAuthServices.DoesNotExist:
            pass
        if value.get("is_deleted"):
            if service is None:
                raise ErrOauthServiceNotFound
            self.delete_oauth_service(str(service.pk), eid, user_id)
        elif service is None:
            OAuthServices.objects.create(**fields)
        else:
            for key, item in fields.items():
                setattr(service, key, item)
            service.save()

    @oauth_name_transaction
    def create_or_update_console_oauth_services(self, values: Any, eid: str, user_id: str,
                                                system: bool) -> Optional["QuerySet[OAuthServices]"]:
        old_oauth_service = OAuthServices.objects.filter(
            eid=eid, is_console=True, user_id=user_id, system=system, is_deleted=False).first()
        for value in values[:1]:
            existing = OAuthServices.objects.filter(pk=value.get("service_id")).first() if value.get("service_id") else None
            if is_identity_type(value.get("oauth_type")) or (existing and is_identity_type(existing.oauth_type)):
                if system is not True:
                    raise ServiceHandleException("identity platform scope required", "身份认证只支持平台级登录服务")
                self._save_identity_service(dict(value, system=system), eid, user_id)
                return OAuthServices.objects.filter(eid=eid, is_console=True, system=True)
            if value["oauth_type"] in list(support_oauth_type.keys()):
                instance = get_oauth_instance(value["oauth_type"])
                value["home_url"] = value["home_url"].strip().strip("/")
                auth_url, access_token_url, api_url = self._resolve_oauth_endpoints(instance, value, old_oauth_service)
                is_git = instance.is_git_oauth()
                if value.get("service_id") is None and old_oauth_service is None:
                    try:
                        self.get_by_name(value["name"], user_id, value["eid"], system, oauth_type=value["oauth_type"])
                        raise ErrOauthServiceExists
                    except OAuthServices.DoesNotExist:
                        pass
                    OAuthServices.objects.create(
                        name=value["name"],
                        client_id=value["client_id"],
                        eid=value["eid"],
                        client_secret=value["client_secret"],
                        redirect_uri=value["redirect_uri"],
                        oauth_type=value["oauth_type"],
                        home_url=value["home_url"],
                        auth_url=auth_url,
                        access_token_url=access_token_url,
                        api_url=api_url,
                        enable=value["enable"],
                        is_auto_login=value["is_auto_login"],
                        is_console=value["is_console"],
                        is_git=is_git,
                        user_id=user_id,
                        system=system,
                        auto_create_user=self._auto_create_user_value(value, eid, user_id, system=system),
                    )
                elif old_oauth_service is not None and value.get("service_id") == old_oauth_service.ID:
                    try:
                        self.get_by_name(value["name"], old_oauth_service.user_id, old_oauth_service.eid,
                                         old_oauth_service.system, exclude_id=old_oauth_service.ID,
                                         oauth_type=old_oauth_service.oauth_type)
                        raise ErrOauthServiceExists
                    except OAuthServices.DoesNotExist:
                        pass
                    auto_create_user = self._auto_create_user_value(value, eid, user_id, service=old_oauth_service)
                    OAuthServices.objects.filter(ID=value["service_id"], user_id=user_id).update(
                        name=value["name"],
                        eid=old_oauth_service.eid,
                        redirect_uri=value["redirect_uri"],
                        home_url=value["home_url"],
                        auth_url=auth_url,
                        access_token_url=access_token_url,
                        api_url=api_url,
                        enable=value["enable"],
                        is_auto_login=value["is_auto_login"],
                        is_console=value["is_console"],
                        auto_create_user=auto_create_user)
            else:
                raise Exception("未找到该OAuth类型")
            rst = OAuthServices.objects.filter(eid=eid, is_console=True, user_id=user_id)
            return rst
        return None

    def delete_oauth_service(self, service_id: str, eid: Optional[str] = None, user_id: Optional[str] = None) -> None:
        service = OAuthServices.objects.filter(ID=service_id).first()
        if service is not None and is_identity_type(service.oauth_type):
            require_identity_admin(eid, user_id)
            if service.eid != eid or not service.system:
                raise ServiceHandleException("identity service ownership mismatch", "无权删除该认证服务", status_code=403)
        elif service is not None and service.auto_create_user:
            self._auto_create_user_value(
                {"auto_create_user": False, "eid": service.eid, "is_console": service.is_console},
                eid, user_id, service=service)
        OAuthServices.objects.filter(ID=service_id).delete()


class UserOAuthRepo(object):
    @transaction.atomic
    def reauthorize_git_user(self, service_id: int, user_id: int, oauth_user_id: str,
                             user_name: str, user_email: str, access_token: str,
                             refresh_token: str, code: str) -> bool:
        # Serialize binding changes for this service, including first-time bindings.
        OAuthServices.objects.select_for_update().get(pk=service_id, enable=True, is_deleted=False)
        bindings = UserOAuthServices.objects.filter(service_id=service_id)
        targets = bindings.filter(oauth_user_id=oauth_user_id)
        if targets.exclude(user_id=user_id).filter(user_id__isnull=False).exists():
            return False
        current = bindings.filter(user_id=user_id).first()
        target = targets.first()
        binding = current or target or UserOAuthServices(service_id=service_id)
        # Remove only unbound duplicate rows; never change another user's binding.
        targets.filter(user_id__isnull=True).exclude(pk=binding.pk).delete()
        binding.oauth_user_id = oauth_user_id
        binding.oauth_user_name = user_name
        binding.oauth_user_email = user_email
        binding.user_id = user_id
        binding.access_token = access_token
        binding.refresh_token = refresh_token
        binding.code = code
        binding.is_authenticated = True
        binding.is_expired = False
        binding.save()
        return True

    def save_oauth(self, *args: Any, **kwargs: Any) -> Optional[UserOAuthServices]:
        try:
            user = UserOAuthServices.objects.get(
                oauth_user_id=kwargs.get("oauth_user_id"), service_id=kwargs.get("service_id"), user_id=kwargs.get("user_id"))
        except UserOAuthServices.DoesNotExist:
            user = UserOAuthServices.objects.create(
                oauth_user_id=kwargs.get("oauth_user_id"),
                oauth_user_name=kwargs.get("oauth_user_name"),
                oauth_user_email=kwargs.get("oauth_user_email"),
                service_id=kwargs.get("service_id"),
                is_auto_login=kwargs.get("is_auto_login"),
                is_authenticated=kwargs.get("is_authenticated"),
                is_expired=kwargs.get("is_expired"),
                access_token=kwargs.get("access_token"),
                refresh_token=kwargs.get("refresh_token"),
                user_id=kwargs.get("user_id"),
                code=kwargs.get("code"))
        except Exception as e:
            logger.exception(e)
        return user

    def update_oauth(self, *args: Any, **kwargs: Any) -> Optional[UserOAuthServices]:
        user = self.get_user_by_oauth_user_id(
            service_id=kwargs.get("service_id"), oauth_user_id=kwargs.get("oauth_user_id"))  # type: ignore[arg-type]
        if user is not None:
            user.oauth_user_id = kwargs.get("oauth_user_id")
            user.oauth_user_name = kwargs.get("oauth_user_name")
            user.oauth_user_email = kwargs.get("oauth_user_email")
            user.access_token = kwargs.get("access_token")
            user.refresh_token = kwargs.get("refresh_token")
            user.save()
        return user

    def get_user_by_oauth_user_id(self, service_id: str, oauth_user_id: str) -> Optional[UserOAuthServices]:
        try:
            oauth_user = UserOAuthServices.objects.get(service_id=service_id, oauth_user_id=oauth_user_id)
            return oauth_user
        except UserOAuthServices.DoesNotExist:
            return None

    def get_by_oauth_user_id(selfself, service_id: str, oauth_user_id: str) -> UserOAuthServices:
        try:
            return UserOAuthServices.objects.get(service_id=service_id, oauth_user_id=oauth_user_id)
        except UserOAuthServices.DoesNotExist:
            raise ErrOauthUserNotFound

    def user_oauth_exists(self, service_id: str, oauth_user_id: str) -> Optional[UserOAuthServices]:
        try:
            oauth_user = UserOAuthServices.objects.get(service_id=service_id, oauth_user_id=oauth_user_id)
            return oauth_user
        except UserOAuthServices.DoesNotExist:
            return None

    def get_by_oauths_user_id(self, service_ids: Any, user_id: str) -> "QuerySet[UserOAuthServices]":
        return UserOAuthServices.objects.filter(service_id__in=service_ids, user_id=user_id)

    def get_all_user_oauth(self, user_id: str) -> "QuerySet[UserOAuthServices]":
        return UserOAuthServices.objects.filter(user_id=user_id)

    def get_user_oauth_by_user_id(self, service_id: str, user_id: str) -> Optional[UserOAuthServices]:
        try:
            oauth_user = UserOAuthServices.objects.get(service_id=service_id, user_id=user_id)
            return oauth_user
        except UserOAuthServices.DoesNotExist:
            return None

    def get_enterprise_center_user_by_user_id(
            self, user_id: str) -> Tuple[Optional[UserOAuthServices], Optional[OAuthServices]]:
        try:
            oauth_service = OAuthServices.objects.get(oauth_type="enterprisecenter", ID=1)
            pre_enterprise_center = os.getenv("PRE_ENTERPRISE_CENTER", None)
            if pre_enterprise_center:
                oauth_service = OAuthServices.objects.get(name=pre_enterprise_center, oauth_type="enterprisecenter")
            logger.debug(oauth_service.ID, user_id)
            oauth_user = UserOAuthServices.objects.filter(service_id=oauth_service.ID, user_id=user_id).first()
            return oauth_user, oauth_service
        except (OAuthServices.DoesNotExist, UserOAuthServices.DoesNotExist):
            return None, None

    def get_user_oauth_by_id(self, service_id: str, id: str) -> Optional[UserOAuthServices]:
        try:
            oauth_user = UserOAuthServices.objects.get(service_id=service_id, ID=id)
            return oauth_user
        except UserOAuthServices.DoesNotExist:
            return None

    def get_user_oauth_by_code(self, service_id: str, code: str) -> Optional[UserOAuthServices]:
        try:
            oauth_user = UserOAuthServices.objects.get(service_id=service_id, code=code)
            return oauth_user
        except UserOAuthServices.DoesNotExist:
            return None

    def get_user_oauth_by_oauth_user_name(self, service_id: str, oauth_user_name: str) -> Optional[UserOAuthServices]:
        try:
            oauth_user = UserOAuthServices.objects.get(service_id=service_id, oauth_user_name=oauth_user_name)
            return oauth_user
        except UserOAuthServices.DoesNotExist:
            return None

    def user_oauth_is_link(self, service_id: str, oauth_user_id: str) -> bool:
        data = UserOAuthServices.objects.get(service_id=service_id, oauth_user_id=oauth_user_id)
        if data["user_id"]:  # type: ignore[index]  # model instance, not subscriptable (latent bug)
            return True
        else:
            return False

    def get_user_oauth_services_info(self, eid: str, user_id: str) -> List[dict]:
        oauth_services = []
        system_services = OAuthServices.objects.filter(eid=eid, is_deleted=False, enable=True, system=True)
        user_services = OAuthServices.objects.filter(eid=eid, is_deleted=False, enable=True, user_id=user_id)
        services = system_services.union(user_services)
        for service in services:
            user_service = self.get_user_oauth_by_user_id(
                service_id=service.ID, user_id=user_id)  # type: ignore[arg-type]  # service.ID is int PK
            if is_identity_type(service.oauth_type):
                entry = serialize_identity_service(service)
                entry.update(service_name=service.name, is_authenticated=bool(user_service and user_service.is_authenticated),
                             is_expired=bool(user_service and user_service.is_expired),
                             oauth_user_name=user_service.oauth_user_name if user_service else "")
                oauth_services.append(entry)
                continue
            api = get_oauth_instance(service.oauth_type, service, None)
            authorize_url = api.get_authorize_url()
            if user_service:
                oauth_services.append({
                    "service_id": service.ID,
                    "service_name": service.name,
                    "oauth_type": service.oauth_type,
                    "is_authenticated": user_service.is_authenticated,
                    "is_expired": user_service.is_expired,
                    "auth_url": service.auth_url,
                    "client_id": service.client_id,
                    "redirect_uri": service.redirect_uri,
                    "is_git": service.is_git,
                    "authorize_url": authorize_url,
                    "oauth_user_name": user_service.oauth_user_name,
                })
            else:
                oauth_services.append({
                    "service_id": service.ID,
                    "service_name": service.name,
                    "oauth_type": service.oauth_type,
                    "is_authenticated": False,
                    "is_expired": False,
                    "auth_url": service.auth_url,
                    "client_id": service.client_id,
                    "redirect_uri": service.redirect_uri,
                    "is_git": service.is_git,
                    "authorize_url": authorize_url,
                    "oauth_user_name": "",
                })
        return oauth_services

    def delete_users_by_services_id(self, service_id: str) -> None:
        users = UserOAuthServices.objects.filter(service_id=service_id)
        users.delete()


oauth_repo = OAuthRepo()
oauth_user_repo = UserOAuthRepo()
