# -*- coding: utf-8 -*-
"""Custom OAuth 2.0 adapter supporting user-configured service base URL and endpoint paths."""
import ipaddress
import logging
import urllib.parse
from typing import Any, Dict, Optional, Tuple

from console.exception.main import ServiceHandleException
from console.utils.oauth.base.exception import NoAccessKeyErr, NoOAuthServiceErr
from console.utils.oauth.base.oauth import OAuth2Interface, OAuth2User

logger = logging.getLogger("default")

DEFAULT_AUTH_PATH = "/oauth/authorize"
DEFAULT_TOKEN_PATH = "/oauth/token"
DEFAULT_USER_PATH = "/oauth/userinfo"
HTTP_TIMEOUT = 10
METADATA_HOSTS = frozenset(("169.254.169.254", "100.100.100.200", "metadata.google.internal"))

USER_ID_KEYS = (
    "userID",
    "user_id",
    "userId",
    "id",
    "sub",
    "uid",
    "open_id",
    "openid",
    "account",
    "loginName",
    "username",
    "login",
)
USER_NAME_KEYS = (
    "username",
    "name",
    "nick_name",
    "nickname",
    "nick",
    "preferred_username",
    "loginName",
    "login",
    "cn",
    "realName",
)
USER_EMAIL_KEYS = ("email", "mail", "user_email", "enterprise_email")


def _invalid_endpoint(message: str) -> None:
    raise ServiceHandleException("invalid custom oauth url", message, status_code=400)


def validate_custom_http_url(url: str, label: str = "认证地址") -> str:
    if not isinstance(url, str) or not url.strip() or len(url.strip()) > 255 or any(c.isspace() for c in url.strip()):
        _invalid_endpoint("请输入有效的" + label)
    cleaned = url.strip()
    parts = urllib.parse.urlsplit(cleaned)
    host = parts.hostname
    if parts.scheme not in ("http", "https") or not host or parts.username is not None or parts.password is not None:
        _invalid_endpoint(label + "必须为合法的 HTTP/HTTPS 地址且不含账号密码")
    if parts.fragment:
        _invalid_endpoint(label + "不能包含 URL 锚点(#)")
    lower_host = host.lower()
    if lower_host in METADATA_HOSTS or lower_host in ("localhost", ):
        _invalid_endpoint(label + "不允许使用本机或云元数据地址")
    try:
        ip = ipaddress.ip_address(lower_host)
    except ValueError:
        pass
    else:
        if ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast:
            _invalid_endpoint(label + "不允许使用环回或链路本地 IP")
    return cleaned


def build_custom_endpoint_url(home_url: str, path_or_url: str = "", default_path: str = "") -> str:
    if not isinstance(home_url, str) or not home_url.strip():
        _invalid_endpoint("请输入有效的服务地址")
    base = validate_custom_http_url(home_url.strip().rstrip("/"), "服务地址")
    target = (path_or_url or "").strip() or default_path
    if not target:
        _invalid_endpoint("请输入有效的接口路径")
    if target.lower().startswith(("http://", "https://")):
        return validate_custom_http_url(target, "接口地址")
    if target.startswith("//"):
        _invalid_endpoint("接口路径不能以 // 开头")
    normalized_path = target if target.startswith("/") else "/" + target
    return validate_custom_http_url(base + normalized_path, "接口地址")


def _unwrap_scalar(value: Any) -> Any:
    if isinstance(value, list) and len(value) == 1:
        return value[0]
    return value


def extract_custom_oauth_user(payload: Dict[str, Any]) -> Tuple[str, str, str]:
    if not isinstance(payload, dict) or payload.get("error"):
        raise NoAccessKeyErr("can not get user info")
    candidates = [payload]
    for wrapper_key in ("data", "result", "user", "userInfo", "user_info"):
        nested = payload.get(wrapper_key)
        if isinstance(nested, dict):
            candidates.insert(0, nested)
    attr_dicts = []
    for item in list(candidates):
        attrs = item.get("attributes")
        if isinstance(attrs, dict):
            attr_dicts.append(attrs)
    search_chain = candidates + attr_dicts

    user_id: Optional[str] = None
    for source in search_chain:
        for key in USER_ID_KEYS:
            raw = _unwrap_scalar(source.get(key))
            if isinstance(raw, int) and not isinstance(raw, bool):
                user_id = str(raw)
                break
            if isinstance(raw, str) and raw.strip():
                user_id = raw.strip()
                break
        if user_id:
            break
    if not user_id:
        raise NoAccessKeyErr("can not parse user id from oauth userinfo")

    username: Optional[str] = None
    for source in search_chain:
        for key in USER_NAME_KEYS:
            raw = _unwrap_scalar(source.get(key))
            if isinstance(raw, str) and raw.strip():
                username = raw.strip()
                break
        if username:
            break
    if not username:
        username = user_id

    email = ""
    for source in search_chain:
        for key in USER_EMAIL_KEYS:
            raw = _unwrap_scalar(source.get(key))
            if isinstance(raw, str) and "@" in raw and raw.strip():
                email = raw.strip()
                break
        if email:
            break

    return username[:64], user_id[:255], email


class CustomOAuth2Api(OAuth2Interface):
    def __init__(self) -> None:
        super(CustomOAuth2Api, self).set_session()
        self.oauth_service: Any = None
        self.oauth_user: Any = None
        self.request_params = {
            "response_type": "code",
        }

    def get_auth_url(self, home_url: Optional[str] = "", auth_path: str = "") -> str:
        return build_custom_endpoint_url(home_url or "", auth_path, DEFAULT_AUTH_PATH)

    def get_access_token_url(self, home_url: Optional[str] = "", access_token_path: str = "") -> str:
        return build_custom_endpoint_url(home_url or "", access_token_path, DEFAULT_TOKEN_PATH)

    def get_user_url(self, home_url: Optional[str] = "", api_path: str = "") -> str:
        return build_custom_endpoint_url(home_url or "", api_path, DEFAULT_USER_PATH)

    def _resolved_auth_url(self) -> str:
        if not self.oauth_service:
            raise NoOAuthServiceErr("no found oauth service")
        if getattr(self.oauth_service, "auth_url", None):
            return validate_custom_http_url(self.oauth_service.auth_url, "授权地址")
        return self.get_auth_url(self.oauth_service.home_url)

    def _resolved_token_url(self) -> str:
        if not self.oauth_service:
            raise NoOAuthServiceErr("no found oauth service")
        if getattr(self.oauth_service, "access_token_url", None):
            return validate_custom_http_url(self.oauth_service.access_token_url, "Token 地址")
        return self.get_access_token_url(self.oauth_service.home_url)

    def _resolved_user_url(self) -> str:
        if not self.oauth_service:
            raise NoOAuthServiceErr("no found oauth service")
        if getattr(self.oauth_service, "api_url", None):
            return validate_custom_http_url(self.oauth_service.api_url, "用户信息地址")
        return self.get_user_url(self.oauth_service.home_url)

    def get_authorize_url(self) -> str:
        if not self.oauth_service:
            raise NoOAuthServiceErr("no found oauth service")
        auth_url = self._resolved_auth_url()
        parts = urllib.parse.urlsplit(auth_url)
        existing_params = dict(urllib.parse.parse_qsl(parts.query, keep_blank_values=True))
        callback = self.oauth_service.redirect_uri + "?service_id=" + str(self.oauth_service.ID)
        existing_params["client_id"] = self.oauth_service.client_id
        existing_params["redirect_uri"] = callback
        existing_params.setdefault("response_type", "code")
        query = urllib.parse.urlencode(existing_params)
        return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))

    def _parse_token_payload(self, response: Any) -> Tuple[Optional[str], Optional[str]]:
        data: Any = None
        try:
            data = response.json()
        except Exception:
            parsed_qs = urllib.parse.parse_qs(response.text or "")
            if parsed_qs:
                data = {k: v[0] for k, v in parsed_qs.items() if v}
        if not isinstance(data, dict) or data.get("error"):
            return None, None
        token_source = data["data"] if "access_token" not in data and isinstance(data.get("data"), dict) else data
        if not isinstance(token_source, dict):
            return None, None
        return token_source.get("access_token"), token_source.get("refresh_token")

    def _get_access_token(self, code: Optional[str] = None) -> Tuple[str, Optional[str]]:
        if not self.oauth_service:
            raise NoOAuthServiceErr("no found oauth service")
        if not code:
            raise NoAccessKeyErr("authorization code is required")
        token_url = self._resolved_token_url()
        callback = self.oauth_service.redirect_uri + "?service_id=" + str(self.oauth_service.ID)
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
            "Connection": "close",
        }
        form_data = {
            "client_id": self.oauth_service.client_id,
            "client_secret": self.oauth_service.client_secret,
            "code": code,
            "redirect_uri": callback,
            "grant_type": "authorization_code",
        }
        try:
            rst = self._session.request(method="POST", url=token_url, headers=headers, data=form_data, timeout=HTTP_TIMEOUT)
            if rst.status_code == 401:
                basic_data = {
                    "code": code,
                    "redirect_uri": callback,
                    "grant_type": "authorization_code",
                }
                rst = self._session.request(
                    method="POST",
                    url=token_url,
                    headers=headers,
                    data=basic_data,
                    auth=(self.oauth_service.client_id, self.oauth_service.client_secret),
                    timeout=HTTP_TIMEOUT,
                )
        except Exception as exc:
            logger.exception(exc)
            raise NoAccessKeyErr("can not get access key")
        if rst.status_code != 200:
            raise NoAccessKeyErr("can not get access key")
        access_token, refresh_token = self._parse_token_payload(rst)
        if not access_token:
            raise NoAccessKeyErr("can not get access key")
        self.update_access_token(access_token, refresh_token)
        return access_token, refresh_token

    def _fetch_user_payload(self, access_token: str) -> Dict[str, Any]:
        user_url = self._resolved_user_url()
        bearer_headers = {
            "Accept": "application/json",
            "Authorization": "Bearer " + access_token,
            "Connection": "close",
        }
        try:
            rst = self._session.request(method="GET", url=user_url, headers=bearer_headers, timeout=HTTP_TIMEOUT)
            if rst.status_code == 200:
                data = rst.json()
                if isinstance(data, dict) and not data.get("error"):
                    try:
                        extract_custom_oauth_user(data)
                        return data
                    except NoAccessKeyErr:
                        pass
            query_rst = self._session.request(
                method="GET",
                url=user_url,
                headers={"Accept": "application/json", "Connection": "close"},
                params={"access_token": access_token},
                timeout=HTTP_TIMEOUT,
            )
            if query_rst.status_code == 200:
                data = query_rst.json()
                if isinstance(data, dict):
                    return data
        except Exception as exc:
            logger.exception(exc)
            raise NoAccessKeyErr("can not get user info")
        raise NoAccessKeyErr("can not get user info")

    def get_user_info(self, code: Optional[str] = None) -> Tuple[OAuth2User, str, Optional[str]]:
        access_token, refresh_token = self._get_access_token(code=code)
        raw_user = self._fetch_user_payload(access_token)
        username, user_id, email = extract_custom_oauth_user(raw_user)
        return OAuth2User(username, user_id, email), access_token, refresh_token
