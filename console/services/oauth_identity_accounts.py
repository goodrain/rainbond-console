# -*- coding: utf-8 -*-
"""Explicit provider-subject bindings; email is never proof of an existing account."""
import hashlib

from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.db.models import Q

from console.exception.main import ServiceHandleException
from console.models.main import ConsoleSysConfig, OAuthServices, UserOAuthServices
from console.services.oauth_identity_config import is_identity_type, ProviderProfile, validate_identity_callback
from console.services.user_identity import check_login_identifiers_available
from www.models.main import TenantEnterprise, Users

IDENTITY_ERRORS = {
    "binding_required": "请先登录已有 Rainbond 账号，在「我的工作区 → OAuth 账号绑定」中绑定此身份",
    "identity_conflict": "身份绑定存在冲突，请联系管理员处理",
    "identity_unavailable": "认证服务或关联账号不可用，请联系管理员",
    "invalid_flow": "认证流程已失效，请重新登录或绑定",
    "authentication_failed": "身份认证失败，请重新尝试",
}


class IdentityError(ServiceHandleException):
    def __init__(self, code):
        self.code = code if code in IDENTITY_ERRORS else "authentication_failed"
        super().__init__(self.code, IDENTITY_ERRORS[self.code], status_code=400)


def identity_service(service_id, lock=False):
    if isinstance(service_id, bool):
        raise IdentityError("identity_unavailable")
    try:
        service_id = int(service_id)
    except (ValueError, TypeError):
        raise IdentityError("identity_unavailable")
    if not 0 < service_id <= 2147483647:
        raise IdentityError("identity_unavailable")
    query = OAuthServices.objects.select_for_update() if lock else OAuthServices.objects
    service = query.filter(pk=service_id, enable=True, is_deleted=False, system=True, is_console=True, is_git=False).first()
    if (service is None or not is_identity_type(service.oauth_type) or not service.eid
            or not TenantEnterprise.objects.filter(enterprise_id=service.eid).exists()
            or not ConsoleSysConfig.objects.filter(key="OAUTH_SERVICES", enable=True).exists()):
        raise IdentityError("identity_unavailable")
    if not isinstance(service.provider_config, dict):
        raise IdentityError("identity_unavailable")
    if service.oauth_type == "feishu" and not isinstance(service.provider_config.get("tenant_key"), str):
        raise IdentityError("identity_unavailable")
    if service.oauth_type == "feishu" and not service.provider_config.get("tenant_key"):
        raise IdentityError("identity_unavailable")
    try:
        validate_identity_callback(service.redirect_uri)
    except ServiceHandleException:
        raise IdentityError("identity_unavailable")
    return service


def active_identity_user(user_id, enterprise_id):
    user = Users.objects.filter(pk=user_id, enterprise_id=enterprise_id, is_active=True).first()
    if user is None:
        raise IdentityError("identity_unavailable")
    return user


@transaction.atomic
def resolve_identity_account(service, profile, purpose="login", user_id=None):
    """Serialize identity mutations on the service row, including concurrent first logins."""
    service = identity_service(service.pk, lock=True)
    if not isinstance(profile, ProviderProfile) or purpose not in ("login", "bind"):
        raise IdentityError("authentication_failed")
    if service.oauth_type == "feishu" and profile.tenant_key != service.provider_config.get("tenant_key"):
        raise IdentityError("identity_unavailable")
    # Opaque subjects stay exact even on case/accent-insensitive or PAD SPACE
    # columns. The database provides candidates; limit only after exact matching.
    matches = []
    candidates = UserOAuthServices.objects.filter(service_id=service.pk, oauth_user_id=profile.subject).iterator()
    for candidate in candidates:
        if candidate.oauth_user_id == profile.subject:
            matches.append(candidate)
            if len(matches) == 2:
                break
    if len(matches) > 1:
        raise IdentityError("identity_conflict")
    binding = matches[0] if matches else None
    if purpose == "bind":
        user = active_identity_user(user_id, service.eid)
        own_bindings = list(UserOAuthServices.objects.filter(service_id=service.pk, user_id=user.pk)[:2])
        if (len(own_bindings) > 1 or (own_bindings and own_bindings[0].oauth_user_id != profile.subject)
                or (binding is not None and binding.user_id not in (None, user.pk))):
            raise IdentityError("identity_conflict")
    elif binding is not None:
        if binding.user_id is None or binding.is_authenticated is not True:
            raise IdentityError("identity_unavailable")
        user = active_identity_user(binding.user_id, service.eid)
        if UserOAuthServices.objects.filter(service_id=service.pk, user_id=user.pk).exclude(pk=binding.pk).exists():
            raise IdentityError("identity_conflict")
    else:
        if service.auto_create_user is not True or not profile.email or profile.email_verified is not True:
            raise IdentityError("binding_required")
        # Emails are globally unique login identifiers, so serialize new-provider
        # provisioning across services AND enterprises on the shared policy row.
        policy = ConsoleSysConfig.objects.select_for_update().filter(key="OAUTH_SERVICES", enable=True).first()
        if policy is None:
            raise IdentityError("identity_unavailable")
        enterprise = TenantEnterprise.objects.select_for_update().filter(enterprise_id=service.eid).first()
        if enterprise is None:
            raise IdentityError("identity_unavailable")
        if not Users.objects.filter(enterprise_id=service.eid).exists():
            raise IdentityError("identity_unavailable")
        digest = hashlib.sha256((str(service.pk) + ":" + profile.subject).encode("utf-8")).hexdigest()[:20]
        username = "id-" + digest
        if Users.objects.filter(
                Q(email__iexact=profile.email) | Q(nick_name__iexact=profile.email)
                | Q(phone__iexact=profile.email) | Q(nick_name__iexact=username)).exists():
            raise IdentityError("binding_required")
        try:
            check_login_identifiers_available(nick_name=username, email=profile.email)
        except ServiceHandleException:
            raise IdentityError("binding_required")
        user = Users.objects.create(nick_name=username,
                                    email=profile.email,
                                    real_name=profile.name[:64],
                                    enterprise_id=service.eid,
                                    is_active=True,
                                    sys_admin=False,
                                    password=make_password(None))
    if binding is None:
        binding = UserOAuthServices(service_id=service.pk, oauth_user_id=profile.subject)
    binding.user_id = user.pk
    binding.oauth_user_name = profile.name[:64]
    binding.oauth_user_email = profile.email
    binding.is_authenticated = True
    binding.is_expired = False
    # New identity providers use fresh authorization each time; retain no provider credentials.
    binding.access_token = None
    binding.refresh_token = None
    binding.code = None
    binding.save()
    return user
