# -*- coding: utf-8 -*-
"""Configuration and safe metadata shared by console identity providers."""
import ipaddress
import json
import re
from dataclasses import asdict, dataclass
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils.crypto import salted_hmac

from console.exception.main import ServiceHandleException

IDENTITY_TYPES = frozenset(("auth0", "feishu"))
IDENTITY_CALLBACK_PATH = "/console/oauth/identity/callback"
FEISHU_HOME = "https://open.feishu.cn"
FEISHU_AUTHORIZE_URL = "https://accounts.feishu.cn/open-apis/authen/v1/authorize"
FEISHU_TOKEN_URL = "https://accounts.feishu.cn/oauth/v3/token"
FEISHU_USERINFO_URL = "https://open.feishu.cn/open-apis/authen/v1/user_info"


def is_identity_type(oauth_type):
    return isinstance(oauth_type, str) and oauth_type in IDENTITY_TYPES


def _invalid(message="认证服务配置无效"):
    raise ServiceHandleException("invalid identity configuration", message)


def identity_origin(value, public=False):
    """Validate an HTTPS origin without making a network request.

    Provider transports must additionally reject non-public DNS results at use time.
    Platform callbacks may use an intranet address; Auth0 must use a public hostname.
    """
    if not isinstance(value, str) or not value or len(value) > 255 or any(c.isspace() for c in value):
        _invalid("请输入有效的 HTTPS 地址")
    try:
        parts = urlsplit(value)
        host, port = parts.hostname, parts.port
        if (parts.scheme != "https" or not host or parts.username is not None or parts.password is not None or parts.query
                or parts.fragment or parts.path not in ("", "/")):
            _invalid("请输入不含路径、参数或用户信息的 HTTPS 域名")
        ascii_host = host.encode("idna").decode("ascii").lower()
        if public:
            if port not in (None, 443):
                _invalid("Auth0 域名只支持标准 HTTPS 端口")
            try:
                ipaddress.ip_address(ascii_host)
            except ValueError:
                pass
            else:
                _invalid("Auth0 必须使用公共域名")
            if ("." not in ascii_host or ascii_host.endswith((".localhost", ".local", ".internal", ".invalid"))
                    or not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?", ascii_host)
                    or any(not label or label.startswith("-") or label.endswith("-") for label in ascii_host.split("."))):
                _invalid("Auth0 必须使用公共域名")
        authority = "[{}]".format(ascii_host) if ":" in ascii_host else ascii_host
        if port is not None and port != 443:
            authority += ":{}".format(port)
        return "https://" + authority
    except (ValueError, UnicodeError):
        _invalid("请输入有效的 HTTPS 地址")


def validate_identity_callback(value):
    if not isinstance(value, str) or len(value) > 255:
        _invalid("认证回调地址无效")
    try:
        parts = urlsplit(value)
        if parts.path != IDENTITY_CALLBACK_PATH or parts.query or parts.fragment:
            _invalid("请使用平台生成的身份认证回调地址")
        origin = identity_origin("{}://{}".format(parts.scheme, parts.netloc))
        return origin + IDENTITY_CALLBACK_PATH
    except ValueError:
        _invalid("认证回调地址无效")


def require_identity_admin(eid, user_id):
    from console.repositories.enterprise_repo import enterprise_user_perm_repo
    from www.models.main import TenantEnterprise, Users
    actor = Users.objects.filter(user_id=user_id, enterprise_id=eid, is_active=True).first() if eid and user_id else None
    if (not actor or not TenantEnterprise.objects.filter(enterprise_id=eid).exists()
            or not (actor.sys_admin or enterprise_user_perm_repo.is_admin(eid, user_id))):
        raise ServiceHandleException("identity administrator required", "仅当前企业管理员可管理身份认证服务", status_code=403)
    return actor


def normalize_identity_config(value, eid, user_id, service=None):
    """Return validated model fields; persisted ownership always wins on edit."""
    from console.models.main import UserOAuthServices
    require_identity_admin(eid, user_id)
    if not isinstance(value, dict):
        _invalid()
    old_type = service.oauth_type if service is not None else None
    oauth_type = value.get("oauth_type", old_type)
    if not is_identity_type(oauth_type) or (service is not None and old_type != oauth_type):
        _invalid("不能修改已有认证服务类型，请创建新服务")
    if service is not None and (service.eid != eid or not service.system or not service.is_console or service.is_deleted):
        raise ServiceHandleException("identity service ownership mismatch", "无权修改该认证服务", status_code=403)
    if value.get("eid", eid) != eid:
        raise ServiceHandleException("identity enterprise mismatch", "不能修改其他企业的认证服务", status_code=403)
    for key in ("system", "is_console"):
        if value.get(key, getattr(service, key, False)) is not True:
            _invalid("身份认证只支持平台级登录服务")
    if value.get("is_git", False) is not False:
        _invalid("身份认证服务不能用作代码仓库")
    if "is_deleted" in value and not isinstance(value["is_deleted"], bool):
        _invalid("删除开关必须为布尔值")
    result = {"oauth_type": oauth_type, "eid": eid, "system": True, "is_console": True, "is_git": False}
    for key in ("enable", "is_auto_login", "auto_create_user"):
        current = getattr(service, key, key == "enable")
        result[key] = value.get(key, current)
        if not isinstance(result[key], bool):
            _invalid("认证服务开关必须为布尔值")
    for key, limit in (("name", 32), ("client_id", 255)):
        current = getattr(service, key, "")
        text = value.get(key, current)
        if not isinstance(text, str) or not text.strip() or len(text) > limit:
            _invalid("认证服务名称或客户端标识无效")
        result[key] = text.strip()
    secret = value.get("client_secret")
    if secret is None or secret == "":
        secret = service.client_secret if service is not None else ""
    if (not isinstance(secret, str) or not secret.strip() or len(secret) > 255
            or secret.strip() in ("***", "******", "********")):
        _invalid("请填写有效的客户端密钥")
    result["client_secret"] = secret
    result["redirect_uri"] = validate_identity_callback(value.get("redirect_uri", getattr(service, "redirect_uri", "")))
    config = value.get("provider_config", getattr(service, "provider_config", {}))
    if not isinstance(config, dict):
        _invalid("身份源配置必须为对象")
    if oauth_type == "auth0":
        if config:
            _invalid("Auth0 不支持额外身份源配置")
        origin = identity_origin(value.get("home_url", getattr(service, "home_url", "")), public=True)
        result.update(home_url=origin,
                      auth_url=origin + "/authorize",
                      access_token_url=origin + "/oauth/token",
                      api_url=origin + "/userinfo",
                      provider_config={})
    else:
        tenant = config.get("tenant_key")
        if (set(config) != {"tenant_key"} or not isinstance(tenant, str) or not tenant.strip() or len(tenant) > 255
                or any(c.isspace() for c in tenant)):
            _invalid("请填写允许登录的飞书企业 tenant_key")
        home = value.get("home_url", FEISHU_HOME)
        if home not in ("", FEISHU_HOME, FEISHU_HOME + "/"):
            _invalid("飞书身份认证仅使用官方端点")
        result.update(home_url=FEISHU_HOME,
                      auth_url=FEISHU_AUTHORIZE_URL,
                      access_token_url=FEISHU_TOKEN_URL,
                      api_url=FEISHU_USERINFO_URL,
                      provider_config={"tenant_key": tenant})
    if service is not None and UserOAuthServices.objects.filter(service_id=service.pk).exists():
        if any(result[key] != getattr(service, key) for key in ("home_url", "client_id", "provider_config")):
            _invalid("该服务已有账号绑定，更换身份域或客户端请创建新服务")
    if service is None:
        result["user_id"] = user_id
    return result


def identity_login_url(service):
    return "/console/oauth/identity/{}/login".format(service.pk)


def serialize_identity_service(service, public=True):
    """Never expose credentials or private provider settings in public login metadata."""
    result = {
        "service_id": service.pk,
        "name": service.name,
        "oauth_type": service.oauth_type,
        "enable": service.enable,
        "is_console": service.is_console,
        "is_git": False,
        "is_auto_login": service.is_auto_login,
        "eid": service.eid,
        "authorize_url": identity_login_url(service)
    }
    if not public:
        result.update(client_id=service.client_id,
                      home_url=service.home_url,
                      redirect_uri=service.redirect_uri,
                      provider_config=service.provider_config,
                      has_client_secret=bool(service.client_secret),
                      auto_create_user=service.auto_create_user,
                      system=service.system,
                      enterprise_id=service.eid)
    return result


def identity_service_fingerprint(service):
    fields = ("oauth_type", "eid", "system", "is_console", "is_git", "enable", "is_deleted", "home_url", "client_id",
              "client_secret", "redirect_uri", "provider_config", "auto_create_user")
    payload = json.dumps({key: getattr(service, key) for key in fields}, sort_keys=True, separators=(",", ":"))
    return salted_hmac("console.oauth.identity-config", payload, algorithm="sha256").hexdigest()


@dataclass(frozen=True)
class ProviderProfile:
    subject: str
    name: str
    email: str = ""
    email_verified: bool = False
    tenant_key: str = ""

    def __post_init__(self):
        from www.models.main import Users
        if (not isinstance(self.subject, str) or not self.subject.strip() or len(self.subject) > 255
                or not isinstance(self.name, str) or not isinstance(self.email, str)
                or len(self.email) > Users._meta.get_field("email").max_length or not isinstance(self.email_verified, bool)
                or not isinstance(self.tenant_key, str) or len(self.tenant_key) > 255):
            raise ServiceHandleException("invalid identity profile", "身份认证失败，请重试")
        if self.email:
            try:
                validate_email(self.email)
            except ValidationError:
                raise ServiceHandleException("invalid identity profile", "身份认证失败，请重试")

    def as_dict(self):
        return asdict(self)
