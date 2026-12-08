# -*- coding: utf-8 -*-
"""Auth0 code-flow verification uses real signatures and isolated HTTP responses."""
import hashlib
import json
import os
import time
from types import SimpleNamespace
from unittest import TestCase, mock
from urllib.parse import parse_qs, urlsplit

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.test_settings")
import django  # noqa: E402

django.setup()

import jwt  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from console.services.oauth_identity_accounts import IdentityError  # noqa: E402
from console.services.oauth_identity_config import ProviderProfile  # noqa: E402
from console.utils.oauth.auth0_api import Auth0Api  # noqa: E402
from console.utils.oauth.oauth_types import get_oauth_instance, get_support_oauth_servers  # noqa: E402

from django.test import RequestFactory  # noqa: E402
from console.models.main import OAuthIdentityFlow, UserOAuthServices  # noqa: E402
from console.services.config_service import EnterpriseConfigService  # noqa: E402
from console.services.oauth_identity_config import serialize_identity_service  # noqa: E402
from console.tests.oauth_identity_accounts_test import IdentityFixture  # noqa: E402
from console.views.oauth_identity import OAuthIdentityLogin, OAuthIdentityCallback, OAuthIdentityComplete  # noqa: E402


# capability_id: console.oauth.auth0-oidc
class Auth0ApiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(cls.key.public_key()))
        cls.jwk.update(kid="test-key", use="sig", alg="RS256")

    def setUp(self):
        self.service = SimpleNamespace(pk=7,
                                       home_url="https://tenant.auth0.com",
                                       client_id="$CLIENT_ID",
                                       client_secret="$CLIENT_SECRET",
                                       oauth_type="auth0",
                                       redirect_uri="https://console.example.com/console/oauth/identity/callback")
        self.flow = SimpleNamespace(verifier="v" * 64, nonce="$OIDC_NONCE")
        self.api = Auth0Api()
        self.api.set_oauth_service(self.service)
        self.claims = {
            "iss": self.service.home_url + "/",
            "aud": self.service.client_id,
            "iat": int(time.time()) - 10,
            "exp": int(time.time()) + 120,
            "sub": "auth0|subject",
            "nonce": self.flow.nonce
        }
        self.userinfo = {
            "sub": self.claims["sub"],
            "name": "External user",
            "email": "member@example.invalid",
            "email_verified": True
        }
        self.http = mock.patch("console.utils.oauth.auth0_api.request_json").start()
        self.addCleanup(mock.patch.stopall)
        self.responses()

    def responses(self, claims=None, key=None, header=None, userinfo=None, jwks=None, token_extra=None):
        id_token = jwt.encode(claims or self.claims, key or self.key, algorithm="RS256", headers=header or {"kid": "test-key"})
        tokens = {"id_token": id_token, "access_token": "$ACCESS_TOKEN", "token_type": "Bearer"}
        tokens.update(token_extra or {})
        self.http.side_effect = [
            tokens, jwks if jwks is not None else {
                "keys": [self.jwk]
            }, self.userinfo if userinfo is None else userinfo
        ]

    def rejected(self):
        with self.assertRaises(IdentityError) as caught:
            self.api.exchange_identity("$CODE", self.flow)
        self.assertEqual(caught.exception.code, "authentication_failed")
        self.assertNotIn("$", str(caught.exception))

    def test_authorization_uses_state_nonce_and_s256_without_exposing_verifier_or_secret(self):
        from base64 import urlsafe_b64encode
        url = self.api.authorize_url(self.flow, "$OPAQUE_STATE")
        parts = urlsplit(url)
        query = parse_qs(parts.query)
        self.assertEqual(parts.path, "/authorize")
        self.assertEqual(parts.netloc, "tenant.auth0.com")
        self.assertEqual(query["state"], ["$OPAQUE_STATE"])
        self.assertEqual(query["nonce"], [self.flow.nonce])
        self.assertEqual(query["scope"], ["openid profile email"])
        self.assertEqual(query["redirect_uri"], [self.service.redirect_uri])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        expected = urlsafe_b64encode(hashlib.sha256(self.flow.verifier.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(query["code_challenge"], [expected])
        self.assertNotIn(self.flow.verifier, url)
        self.assertNotIn("client_secret", query)

    def test_real_signature_claims_and_userinfo_return_only_normalized_profile(self):
        profile = self.api.exchange_identity("$CODE", self.flow)
        self.assertEqual(profile, ProviderProfile("auth0|subject", "External user", "member@example.invalid", True))
        calls = self.http.call_args_list
        self.assertEqual([call.args[:2] for call in calls], [("POST", self.service.home_url + "/oauth/token"),
                                                             ("GET", self.service.home_url + "/.well-known/jwks.json"),
                                                             ("GET", self.service.home_url + "/userinfo")])
        body = calls[0].kwargs["data"]
        self.assertEqual(body["client_secret"], "$CLIENT_SECRET")
        self.assertEqual(body["code_verifier"], self.flow.verifier)
        self.assertEqual(body["redirect_uri"], self.service.redirect_uri)
        self.assertEqual(calls[2].kwargs["headers"], {"Authorization": "Bearer $ACCESS_TOKEN"})
        self.assertEqual(set(profile.as_dict()), {"subject", "name", "email", "email_verified", "tenant_key"})

    def test_registry_activates_auth0_without_changing_legacy_types(self):
        self.assertIn("auth0", get_support_oauth_servers())
        self.assertIsInstance(get_oauth_instance("auth0", oauth_service=self.service), Auth0Api)
        self.assertTrue(
            {"github", "gitlab", "gitee", "gitea", "aliyun", "dingtalk", "dbox"} <= set(get_support_oauth_servers()))
        self.assertEqual(self.api.get_authorize_url(), "/console/oauth/identity/7/login")
        self.assertFalse(self.api.is_git_oauth())
        self.assertFalse(self.api.is_communication_oauth())
        with self.assertRaises(IdentityError):
            self.api.get_user_info("$CODE")

    def test_endpoint_methods_use_configured_origin_only(self):
        self.assertEqual(self.api.get_auth_url("https://login.example.com"), "https://login.example.com/authorize")
        self.assertEqual(self.api.get_access_token_url("https://login.example.com"), "https://login.example.com/oauth/token")
        self.assertEqual(self.api.get_user_url("https://login.example.com"), "https://login.example.com/userinfo")
        for value in ("http://tenant.auth0.com", "https://127.0.0.1", "https://tenant.auth0.com/path", "https://x.local"):
            with self.subTest(origin=value), self.assertRaises(IdentityError):
                self.api.get_auth_url(value)

    def test_wrong_signature_or_standard_claim_is_rejected(self):
        variants = [{
            "iss": "https://other.auth0.com/"
        }, {
            "aud": "$OTHER_CLIENT"
        }, {
            "nonce": "$OTHER_NONCE"
        }, {
            "exp": int(time.time()) - 20
        }, {
            "iat": int(time.time()) + 120
        }, {
            "sub": ""
        }]
        for change in variants:
            with self.subTest(change=list(change)):
                self.responses(dict(self.claims, **change))
                self.rejected()
        self.responses(key=self.other_key)
        self.rejected()

    def test_missing_required_claims_and_invalid_types_are_rejected(self):
        for name in ("iss", "aud", "exp", "iat", "sub", "nonce"):
            claims = dict(self.claims)
            del claims[name]
            with self.subTest(missing=name):
                self.responses(claims)
                self.rejected()
        for name, value in (("sub", 123), ("nonce", 123), ("exp", True), ("iat", "123")):
            with self.subTest(claim=name):
                self.responses(dict(self.claims, **{name: value}))
                self.rejected()

    def test_multi_audience_requires_matching_authorized_party(self):
        for claims in (dict(self.claims, aud=[self.service.client_id, "another"]), dict(
                self.claims, azp="another"), dict(self.claims, aud=[self.service.client_id, "another"], azp="another")):
            self.responses(claims)
            self.rejected()
        self.responses(dict(self.claims, aud=[self.service.client_id, "another"], azp=self.service.client_id))
        self.assertEqual(self.api.exchange_identity("$CODE", self.flow).subject, self.claims["sub"])

    def test_unsupported_algorithm_or_remote_key_header_rejected_before_key_request(self):
        token = jwt.encode(self.claims, "$HMAC_TEST_VALUE", algorithm="HS256", headers={"kid": "test-key"})
        for headers in ({
                "kid": "test-key",
                "jku": "https://attacker.example/keys"
        }, {
                "kid": "test-key",
                "x5u": "https://attacker.example/key"
        }):
            self.responses(header=headers)
            self.rejected()
            self.assertEqual(self.http.call_count, 1)
            self.http.reset_mock()
        self.http.side_effect = [{"id_token": token, "access_token": "$ACCESS_TOKEN", "token_type": "Bearer"}]
        self.rejected()
        self.assertEqual(self.http.call_count, 1)

    def test_invalid_missing_or_ambiguous_jwks_key_rejected(self):
        variants = [{}, {
            "keys": []
        }, {
            "keys": [dict(self.jwk, kid="other")]
        }, {
            "keys": [self.jwk, self.jwk]
        }, {
            "keys": [dict(self.jwk, use="enc")]
        }, {
            "keys": [dict(self.jwk, key_ops=["encrypt"])]
        }, {
            "keys": [dict(self.jwk, kty="EC")]
        }, {
            "keys": [dict(self.jwk, alg="HS256")]
        }, {
            "keys": [dict(self.jwk, n="bad")]
        }]
        for keys in variants:
            with self.subTest(keys=list(keys)):
                self.responses(jwks=keys)
                self.rejected()

    def test_userinfo_subject_must_match_and_fields_are_bounded(self):
        for fields in ({
                "sub": "different"
        }, {
                "sub": None
        }, {
                "name": []
        }, {
                "email": 42
        }, {
                "email": "x" * 129 + "@example.com"
        }, {
                "sub": "x" * 256
        }, {
                "email": "invalid"
        }):
            with self.subTest(fields=list(fields)):
                self.responses(userinfo=dict(self.userinfo, **fields))
                self.rejected()

    def test_missing_or_unverified_email_permits_identity_but_not_trusted_provisioning(self):
        for verified in (False, "true", 1, None):
            self.responses(userinfo=dict(self.userinfo, email_verified=verified))
            self.assertFalse(self.api.exchange_identity("$CODE", self.flow).email_verified)
        self.responses(userinfo={"sub": self.claims["sub"]})
        result = self.api.exchange_identity("$CODE", self.flow)
        self.assertEqual(result.email, "")
        self.assertFalse(result.email_verified)
        self.assertEqual(result.name, self.claims["sub"])

    def test_invalid_token_payload_http_failure_or_bad_jwt_never_leaks_upstream_data(self):
        from console.utils.oauth.identity_http import IdentityHTTPError
        for payload in ([], {}, {
                "error": "$UPSTREAM_SECRET"
        }, {
                "id_token": "bad",
                "access_token": "$ACCESS_TOKEN"
        }, {
                "id_token": "x" * 20000,
                "access_token": "$ACCESS_TOKEN"
        }, {
                "id_token": "$ID_TOKEN",
                "access_token": "bad\r\nheader"
        }):
            self.http.side_effect = [payload]
            self.rejected()
        self.http.side_effect = IdentityHTTPError()
        self.rejected()
        self.http.side_effect = TimeoutError("$PRIVATE_RESPONSE")
        self.rejected()

    def test_adapter_rejects_invalid_server_flow_and_missing_service(self):
        for flow in (SimpleNamespace(verifier="short", nonce="$NONCE"), SimpleNamespace(verifier="v" * 64, nonce="")):
            with self.subTest(flow=flow), self.assertRaises(IdentityError):
                self.api.authorize_url(flow, "$STATE")
        self.api.set_oauth_service(None)
        with self.assertRaises(IdentityError):
            self.api.get_authorize_url()


# capability_id: console.oauth.auth0-console-integration
class Auth0ConsoleIntegrationTests(IdentityFixture, TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(cls.key.public_key()))
        cls.jwk.update(kid="integration-key", use="sig", alg="RS256")

    def setUp(self):
        super().setUp()
        self.factory = RequestFactory()
        self.cookies = {}
        self.http = mock.patch("console.utils.oauth.auth0_api.request_json", side_effect=self.respond).start()
        mock.patch("console.views.oauth_identity.issue_jwt", return_value="$LOCAL_JWT").start()
        mock.patch("console.views.oauth_identity.JwtManager").start()
        self.addCleanup(mock.patch.stopall)

    def respond(self, method, url, **kwargs):
        if url.endswith("/oauth/token"):
            flow = OAuthIdentityFlow.objects.latest("pk")
            now = int(time.time())
            claims = {
                "iss": self.service.home_url + "/",
                "aud": self.service.client_id,
                "iat": now - 5,
                "exp": now + 120,
                "sub": self.profile.subject,
                "nonce": flow.nonce
            }
            return {
                "access_token": "$ACCESS_TOKEN",
                "token_type": "Bearer",
                "id_token": jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": "integration-key"})
            }
        if url.endswith("/.well-known/jwks.json"):
            return {"keys": [self.jwk]}
        return {
            "sub": self.profile.subject,
            "name": self.profile.name,
            "email": self.profile.email,
            "email_verified": self.profile.email_verified
        }

    def request(self, method="get", values=None):
        request = getattr(self.factory, method)("/console/oauth/identity/test",
                                                values or {},
                                                secure=True,
                                                HTTP_ORIGIN="https://console.example.com")
        request.COOKIES.update(self.cookies)
        return request

    def remember(self, response):
        self.cookies.update({key: value.value for key, value in response.cookies.items() if value.value})

    def test_real_registered_adapter_drives_http_login_and_single_use_completion(self):
        self.binding()
        start = OAuthIdentityLogin.as_view()(self.request(), service_id=str(self.service.pk))
        self.assertEqual(start.status_code, 302)
        self.remember(start)
        state = parse_qs(urlsplit(start["Location"]).query)["state"][0]
        callback = OAuthIdentityCallback.as_view()(self.request(values={"state": state, "code": "$CODE"}))
        self.assertIn("identity_result=1", callback["Location"])
        self.assertNotIn("$CODE", callback["Location"])
        self.remember(callback)
        self.assertEqual(OAuthIdentityFlow.objects.latest("pk").status, "ready")
        complete = OAuthIdentityComplete.as_view()(self.request("post"))
        self.assertEqual(complete.data["data"]["bean"]["token"], "$LOCAL_JWT")
        self.assertEqual(self.http.call_count, 3)
        binding = UserOAuthServices.objects.get(service_id=self.service.pk)
        self.assertEqual(binding.user_id, self.user.pk)
        self.assertIsNone(binding.access_token)
        self.assertIsNone(binding.refresh_token)
        self.assertIsNone(binding.code)
        self.assertEqual(OAuthIdentityFlow.objects.latest("pk").profile, {})
        replay = OAuthIdentityComplete.as_view()(self.request("post"))
        self.assertEqual(replay.status_code, 400)

    def test_public_configuration_uses_platform_start_url_and_omits_provider_details(self):
        public = next(entry for entry in EnterpriseConfigService(self.eid, self.user.pk).get_oauth_services()
                      if entry["service_id"] == self.service.pk)
        self.assertEqual(public["authorize_url"], "/console/oauth/identity/{}/login".format(self.service.pk))
        self.assertFalse({"client_secret", "client_id", "provider_config", "home_url"} & public.keys())
        private = serialize_identity_service(self.service, public=False)
        self.assertTrue(private["has_client_secret"])
        self.assertNotIn("client_secret", private)
