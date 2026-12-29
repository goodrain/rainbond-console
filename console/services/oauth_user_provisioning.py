# -*- coding: utf-8 -*-
"""Provision ordinary users from explicitly trusted platform OAuth services (GitLab / Custom)."""
import re
from typing import Any

from django.contrib.auth.hashers import make_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction

from console.exception.main import ServiceHandleException
from console.models.main import OAuthServices, UserOAuthServices
from www.models.main import TenantEnterprise, Users
from console.services.user_identity import check_login_identifiers_available, oauth_username

SUPPORTED_PROVISIONING_OAUTH_TYPES = ("gitlab", "custom")


@transaction.atomic
def provision_oauth_user(service_id: int, identity: Any, access_token: str, refresh_token: str, code: str) -> Users:
    # Share the service-row lock used by OAuth reauthorization. It also serializes first logins.
    service = OAuthServices.objects.select_for_update().filter(
        pk=service_id, oauth_type__in=SUPPORTED_PROVISIONING_OAUTH_TYPES, system=True, is_console=True,
        auto_create_user=True, enable=True, is_deleted=False).first()
    if not service or not service.eid:
        raise ServiceHandleException("OAuth provisioning disabled", "该 OAuth 服务未开启自动创建账号", status_code=403)
    if not TenantEnterprise.objects.filter(enterprise_id=service.eid).exists():
        raise ServiceHandleException("enterprise not found", "OAuth 服务所属企业不存在", status_code=403)

    is_gitlab = service.oauth_type == "gitlab"
    raw_id = getattr(identity, "id", None)
    external_id = "" if raw_id is None else str(raw_id).strip()
    if is_gitlab:
        if not re.fullmatch(r"[1-9][0-9]{0,19}", external_id):
            raise ServiceHandleException("invalid GitLab identity", "GitLab 未返回有效用户身份")
    else:
        if not external_id or len(external_id) > 255:
            raise ServiceHandleException("invalid OAuth identity", "OAuth 服务未返回有效用户身份")

    bindings = list(UserOAuthServices.objects.filter(service_id=service.pk, oauth_user_id=external_id))
    if len(bindings) > 1:
        raise ServiceHandleException("ambiguous OAuth binding", "账号存在重复绑定，请联系管理员处理", status_code=409)
    binding = bindings[0] if bindings else UserOAuthServices(service_id=service.pk, oauth_user_id=external_id)

    if binding.user_id is not None:
        user = Users.objects.select_for_update().filter(pk=binding.user_id, enterprise_id=service.eid).first()
        if not user or not user.is_active:
            raise ServiceHandleException("OAuth user unavailable", "关联的 Rainbond 账号不可用，请联系管理员", status_code=403)
    else:
        # Do not bootstrap an enterprise or trigger the legacy first-user administrator fallback.
        if not Users.objects.filter(enterprise_id=service.eid).exists():
            raise ServiceHandleException("enterprise not initialized", "请先完成平台管理员初始化", status_code=403)
        email = (getattr(identity, "email", None) or "").strip()
        if is_gitlab or email:
            try:
                validate_email(email)
            except ValidationError:
                if is_gitlab:
                    raise ServiceHandleException("invalid GitLab email", "GitLab 未返回有效邮箱，请补充邮箱后重试")
                raise ServiceHandleException("invalid OAuth email", "OAuth 服务返回的邮箱格式无效，请联系管理员")
            max_email_length = Users._meta.get_field("email").max_length
            if max_email_length is not None and len(email) > max_email_length:
                if is_gitlab:
                    raise ServiceHandleException("invalid GitLab email", "GitLab 返回的邮箱过长，请联系管理员")
                raise ServiceHandleException("invalid OAuth email", "OAuth 服务返回的邮箱过长，请联系管理员")
        # An email address alone is not proof of ownership of an existing Rainbond account.
        username = oauth_username(service.oauth_type, service.pk, external_id)
        email_conflict = bool(email) and Users.objects.filter(email__iexact=email).exists()
        if email_conflict or Users.objects.filter(nick_name__iexact=username).exists():
            raise ServiceHandleException(
                "existing account requires binding",
                "账号信息与已有账号冲突，请先登录已有 Rainbond 账号并绑定第三方账号",
                status_code=409)
        check_login_identifiers_available(nick_name=username, email=email or None)
        display_name = (getattr(identity, "name", None) or external_id)[:64]
        user = Users.objects.create(
            nick_name=username, real_name=display_name, email=email,
            enterprise_id=service.eid, is_active=True, sys_admin=False, password=make_password(None))

    binding.user_id = user.pk
    binding.oauth_user_name = (getattr(identity, "name", None) or external_id)[:64]
    binding.oauth_user_email = (getattr(identity, "email", None) or "")[:64]
    binding.access_token = access_token
    binding.refresh_token = refresh_token
    binding.code = code
    binding.is_authenticated = True
    binding.is_expired = False
    binding.save()
    return user


# Backward-compatible alias for existing callers and tests.
provision_gitlab_user = provision_oauth_user
