# -*- coding: utf-8 -*-
"""Auth0 OIDC login through the browser-bound console identity flow."""
import hmac
import json
import math
from urllib.parse import urlencode

import jwt

from console.services.oauth_identity_accounts import IdentityError
from console.services.oauth_identity_config import (
    ProviderProfile,
    identity_login_url,
    identity_origin,
    validate_identity_callback,
)
from console.utils.oauth.base.oauth import OAuth2Interface
from console.utils.oauth.identity_http import pkce_challenge, request_json


class Auth0Api(OAuth2Interface):
    def _origin(self, home_url=None):
        try:
            return identity_origin(home_url if home_url is not None else self.oauth_service.home_url, public=True)
        except Exception:
            raise IdentityError("authentication_failed") from None

    def get_auth_url(self, home_url=None):
        return self._origin(home_url) + "/authorize"

    def get_access_token_url(self, home_url=None):
        return self._origin(home_url) + "/oauth/token"

    def get_user_url(self, home_url=None):
        return self._origin(home_url) + "/userinfo"

    def get_authorize_url(self):
        if getattr(self, "oauth_service", None) is None:
            raise IdentityError("authentication_failed")
        return identity_login_url(self.oauth_service)

    def get_user_info(self, code=None):
        # New providers may never enter legacy code exchange or email auto-linking.
        raise IdentityError("invalid_flow")

    def authorize_url(self, flow, state):
        try:
            if (not isinstance(state, str) or not state or len(state) > 128 or not isinstance(flow.nonce, str) or not flow.nonce
                    or len(flow.nonce) > 128):
                raise IdentityError("authentication_failed")
            params = {
                "response_type": "code",
                "client_id": self.oauth_service.client_id,
                "redirect_uri": validate_identity_callback(self.oauth_service.redirect_uri),
                "scope": "openid profile email",
                "state": state,
                "nonce": flow.nonce,
                "code_challenge": pkce_challenge(flow.verifier),
                "code_challenge_method": "S256"
            }
            return self.get_auth_url() + "?" + urlencode(params)
        except Exception:
            raise IdentityError("authentication_failed") from None

    def exchange_identity(self, code, flow):
        try:
            origin = self._origin()
            pkce_challenge(flow.verifier)  # Enforce the server-side verifier format before sending credentials.
            if not isinstance(code, str) or not code or len(code) > 4096:
                raise IdentityError("authentication_failed")
            tokens = request_json("POST",
                                  origin + "/oauth/token",
                                  data={
                                      "grant_type": "authorization_code",
                                      "client_id": self.oauth_service.client_id,
                                      "client_secret": self.oauth_service.client_secret,
                                      "code": code,
                                      "redirect_uri": validate_identity_callback(self.oauth_service.redirect_uri),
                                      "code_verifier": flow.verifier,
                                  })
            if not isinstance(tokens, dict) or str(tokens.get("token_type", "")).lower() != "bearer":
                raise IdentityError("authentication_failed")
            access_token, id_token = tokens.get("access_token"), tokens.get("id_token")
            if (not isinstance(access_token, str) or not access_token or len(access_token) > 16384
                    or any(ord(c) <= 32 or ord(c) > 126 for c in access_token) or not isinstance(id_token, str) or not id_token
                    or len(id_token) > 16384):
                raise IdentityError("authentication_failed")
            header = jwt.get_unverified_header(id_token)
            kid = header.get("kid")
            if (header.get("alg") != "RS256" or not isinstance(kid, str) or not kid or len(kid) > 255
                    or any(key in header for key in ("jku", "x5u", "jwk", "crit"))):
                raise IdentityError("authentication_failed")
            jwks = request_json("GET", origin + "/.well-known/jwks.json")
            keys = jwks.get("keys") if isinstance(jwks, dict) else None
            if not isinstance(keys, list) or not 1 <= len(keys) <= 32:
                raise IdentityError("authentication_failed")
            matched = [key for key in keys if isinstance(key, dict) and key.get("kid") == kid]
            if len(matched) != 1:
                raise IdentityError("authentication_failed")
            jwk = matched[0]
            operations = jwk.get("key_ops", ["verify"])
            if (jwk.get("kty") != "RSA" or jwk.get("alg", "RS256") != "RS256" or jwk.get("use", "sig") != "sig"
                    or not isinstance(operations, list) or "verify" not in operations or "d" in jwk):
                raise IdentityError("authentication_failed")
            key = jwt.algorithms.RSAAlgorithm.from_jwk(json.dumps(jwk))
            if key.key_size < 2048:
                raise IdentityError("authentication_failed")
            claims = jwt.decode(id_token,
                                key,
                                algorithms=["RS256"],
                                issuer=origin + "/",
                                audience=self.oauth_service.client_id,
                                options={"require": ["iss", "aud", "exp", "iat", "sub", "nonce"]})
            for field in ("exp", "iat"):
                value = claims[field]
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                    raise IdentityError("authentication_failed")
            subject = claims["sub"]
            if not isinstance(subject, str) or not subject.strip() or len(subject) > 255:
                raise IdentityError("authentication_failed")
            nonce = claims["nonce"]
            if not isinstance(nonce, str) or not nonce or not hmac.compare_digest(nonce, flow.nonce):
                raise IdentityError("authentication_failed")
            audience = claims["aud"]
            if (isinstance(audience, list) and len(audience) > 1) or "azp" in claims:
                if claims.get("azp") != self.oauth_service.client_id:
                    raise IdentityError("authentication_failed")
            info = request_json("GET", origin + "/userinfo", headers={"Authorization": "Bearer " + access_token})
            if not isinstance(info, dict) or info.get("sub") != subject:
                raise IdentityError("authentication_failed")
            for field in ("name", "nickname", "email"):
                if field in info and not isinstance(info[field], str):
                    raise IdentityError("authentication_failed")
            email = info.get("email", "")
            return ProviderProfile(subject=subject,
                                   name=(info.get("name") or info.get("nickname") or subject)[:64],
                                   email=email,
                                   email_verified=bool(email) and info.get("email_verified") is True)
        except Exception:
            raise IdentityError("authentication_failed") from None
