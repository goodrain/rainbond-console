# -*- coding: utf-8 -*-
"""Feishu login through the browser-bound console identity flow."""
from urllib.parse import urlencode

from console.services.oauth_identity_accounts import IdentityError
from console.services.oauth_identity_config import (
    FEISHU_AUTHORIZE_URL,
    FEISHU_TOKEN_URL,
    FEISHU_USERINFO_URL,
    ProviderProfile,
    identity_login_url,
    validate_identity_callback,
)
from console.utils.oauth.base.oauth import OAuth2Interface
from console.utils.oauth.identity_http import pkce_challenge, request_json


class FeishuApi(OAuth2Interface):
    def _tenant(self):
        config = self.oauth_service.provider_config
        tenant = config.get("tenant_key") if isinstance(config, dict) else None
        if (not isinstance(tenant, str) or not tenant or len(tenant) > 255 or any(c.isspace() for c in tenant)
                or set(config) != {"tenant_key"}):
            raise IdentityError("authentication_failed")
        return tenant

    def get_auth_url(self, home_url=None):
        return FEISHU_AUTHORIZE_URL

    def get_access_token_url(self, home_url=None):
        return FEISHU_TOKEN_URL

    def get_user_url(self, home_url=None):
        return FEISHU_USERINFO_URL

    def get_authorize_url(self):
        if getattr(self, "oauth_service", None) is None:
            raise IdentityError("authentication_failed")
        return identity_login_url(self.oauth_service)

    def get_user_info(self, code=None):
        raise IdentityError("invalid_flow")

    def authorize_url(self, flow, state):
        try:
            self._tenant()
            if not isinstance(state, str) or not state or len(state) > 128:
                raise IdentityError("authentication_failed")
            scopes = ["contact:user.base:readonly"]
            if self.oauth_service.auto_create_user is True:
                scopes.append("contact:user.employee:readonly")
            params = {
                "response_type": "code",
                "client_id": self.oauth_service.client_id,
                "redirect_uri": validate_identity_callback(self.oauth_service.redirect_uri),
                "scope": " ".join(scopes),
                "state": state,
                "code_challenge": pkce_challenge(flow.verifier),
                "code_challenge_method": "S256",
            }
            return FEISHU_AUTHORIZE_URL + "?" + urlencode(params)
        except Exception:
            raise IdentityError("authentication_failed") from None

    def exchange_identity(self, code, flow):
        try:
            tenant = self._tenant()
            pkce_challenge(flow.verifier)
            if not isinstance(code, str) or not code or len(code) > 4096:
                raise IdentityError("authentication_failed")
            tokens = request_json("POST",
                                  FEISHU_TOKEN_URL,
                                  data={
                                      "grant_type": "authorization_code",
                                      "client_id": self.oauth_service.client_id,
                                      "client_secret": self.oauth_service.client_secret,
                                      "code": code,
                                      "redirect_uri": validate_identity_callback(self.oauth_service.redirect_uri),
                                      "code_verifier": flow.verifier,
                                  })
            if (not isinstance(tokens, dict) or type(tokens.get("code")) is not int or tokens["code"] != 0 or "error" in tokens
                    or not isinstance(tokens.get("token_type"), str) or tokens["token_type"].lower() != "bearer"):
                raise IdentityError("authentication_failed")
            access_token = tokens.get("access_token")
            if (not isinstance(access_token, str) or not access_token or len(access_token) > 16384
                    or any(ord(c) <= 32 or ord(c) > 126 for c in access_token)):
                raise IdentityError("authentication_failed")
            result = request_json("GET", FEISHU_USERINFO_URL, headers={"Authorization": "Bearer " + access_token})
            if (not isinstance(result, dict) or type(result.get("code")) is not int or result["code"] != 0
                    or not isinstance(result.get("data"), dict)):
                raise IdentityError("authentication_failed")
            info = result["data"]
            if info.get("tenant_key") != tenant:
                raise IdentityError("authentication_failed")
            for field in ("name", "email", "enterprise_email"):
                if field in info and not isinstance(info[field], str):
                    raise IdentityError("authentication_failed")
            subject = info.get("open_id")
            name = (info.get("name") or subject)
            if not isinstance(name, str):
                raise IdentityError("authentication_failed")
            enterprise_email = info.get("enterprise_email", "")
            # Feishu's ordinary email is a contact attribute, not verified mailbox ownership.
            # Validate the selected mailbox only; an invalid managed mailbox must not fall back.
            return ProviderProfile(subject=subject,
                                   name=name[:64],
                                   email=enterprise_email or info.get("email", ""),
                                   email_verified=bool(enterprise_email),
                                   tenant_key=tenant)
        except Exception:
            raise IdentityError("authentication_failed") from None
