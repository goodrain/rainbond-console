# -*- coding: utf-8 -*-
"""Feishu OAuth mapping and registered console flow against isolated HTTP responses."""
import os
from types import SimpleNamespace
from unittest import TestCase, mock
from urllib.parse import parse_qs, urlsplit

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.test_settings")
import django  # noqa: E402

django.setup()

from django.test import RequestFactory  # noqa: E402
from django.contrib.auth.hashers import is_password_usable  # noqa: E402
from rest_framework.test import force_authenticate  # noqa: E402
from console.models.main import OAuthIdentityFlow, UserOAuthServices  # noqa: E402
from console.services.oauth_identity_accounts import IdentityError  # noqa: E402
from console.services.oauth_identity_config import (  # noqa: E402
    FEISHU_AUTHORIZE_URL, FEISHU_HOME, FEISHU_TOKEN_URL, FEISHU_USERINFO_URL, ProviderProfile,
)
from console.tests.oauth_identity_accounts_test import IdentityFixture  # noqa: E402
from console.utils.oauth.feishu_api import FeishuApi  # noqa: E402
from console.utils.oauth.identity_http import IdentityHTTPError, pkce_challenge  # noqa: E402
from console.utils.oauth.oauth_types import get_oauth_instance, get_support_oauth_servers  # noqa: E402
from console.views.oauth import OAuthServerAuthorize, OAuthServerUserAuthorize, UserOAuthLink  # noqa: E402
from console.views.oauth_identity import (  # noqa: E402
    OAuthIdentityLogin, OAuthIdentityBind, OAuthIdentityCallback, OAuthIdentityComplete,
)


# capability_id: console.oauth.feishu-oauth
class FeishuApiTests(TestCase):
    def setUp(self):
        self.service = SimpleNamespace(pk=9,
                                       oauth_type="feishu",
                                       home_url=FEISHU_HOME,
                                       client_id="$CLIENT_ID",
                                       client_secret="$CLIENT_SECRET",
                                       auto_create_user=False,
                                       redirect_uri="https://console.example.com/console/oauth/identity/callback",
                                       provider_config={"tenant_key": "allowed-tenant"})
        self.flow = SimpleNamespace(verifier="v" * 64)
        self.api = FeishuApi()
        self.api.set_oauth_service(self.service)
        self.userinfo = {
            "open_id": "ou-member",
            "name": "Member",
            "tenant_key": "allowed-tenant",
            "email": "contact@example.invalid",
            "enterprise_email": "employee@example.invalid"
        }
        self.http = mock.patch("console.utils.oauth.feishu_api.request_json").start()
        self.addCleanup(mock.patch.stopall)
        self.responses()

    def responses(self, token=None, info=None):
        self.http.side_effect = [
            {
                "code": 0,
                "access_token": "$ACCESS_TOKEN",
                "token_type": "Bearer"
            } if token is None else token,
            {
                "code": 0,
                "data": self.userinfo
            } if info is None else info,
        ]

    def rejected(self):
        with self.assertRaises(IdentityError) as caught:
            self.api.exchange_identity("$CODE", self.flow)
        self.assertEqual(caught.exception.code, "authentication_failed")
        self.assertNotIn("$", str(caught.exception))

    def test_authorization_uses_official_url_state_and_pkce_with_minimal_scope(self):
        url = self.api.authorize_url(self.flow, "$OPAQUE_STATE")
        parts = urlsplit(url)
        self.assertEqual(parts.scheme + "://" + parts.netloc + parts.path, FEISHU_AUTHORIZE_URL)
        query = parse_qs(parts.query)
        self.assertEqual(query["client_id"], [self.service.client_id])
        self.assertEqual(query["redirect_uri"], [self.service.redirect_uri])
        self.assertEqual(query["response_type"], ["code"])
        self.assertEqual(query["state"], ["$OPAQUE_STATE"])
        self.assertEqual(query["code_challenge"], [pkce_challenge(self.flow.verifier)])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["scope"], ["contact:user.base:readonly"])
        self.assertNotIn("client_secret", query)
        self.assertNotIn(self.flow.verifier, url)

    def test_provisioning_requests_enterprise_mail_permission_without_directory_or_offline_scope(self):
        self.service.auto_create_user = True
        query = parse_qs(urlsplit(self.api.authorize_url(self.flow, "$STATE")).query)
        self.assertEqual(set(query["scope"][0].split()), {"contact:user.base:readonly", "contact:user.employee:readonly"})

    def test_form_v3_exchange_and_tenant_matched_enterprise_email_return_only_profile(self):
        profile = self.api.exchange_identity("$CODE", self.flow)
        self.assertEqual(profile, ProviderProfile("ou-member", "Member", "employee@example.invalid", True, "allowed-tenant"))
        calls = self.http.call_args_list
        self.assertEqual([call.args[:2] for call in calls], [("POST", FEISHU_TOKEN_URL), ("GET", FEISHU_USERINFO_URL)])
        self.assertEqual(
            calls[0].kwargs["data"], {
                "client_id": "$CLIENT_ID",
                "client_secret": "$CLIENT_SECRET",
                "grant_type": "authorization_code",
                "code": "$CODE",
                "redirect_uri": self.service.redirect_uri,
                "code_verifier": self.flow.verifier
            })
        self.assertEqual(calls[1].kwargs["headers"], {"Authorization": "Bearer $ACCESS_TOKEN"})
        self.assertEqual(set(profile.as_dict()), {"subject", "name", "email", "email_verified", "tenant_key"})

    def test_ordinary_contact_email_is_not_verified_and_missing_email_is_allowed(self):
        for fields, expected in (({"email": "contact@example.invalid"}, "contact@example.invalid"), ({}, "")):
            self.userinfo = dict(open_id="ou-member", name="Member", tenant_key="allowed-tenant", **fields)
            self.responses()
            profile = self.api.exchange_identity("$CODE", self.flow)
            self.assertEqual(profile.email, expected)
            self.assertFalse(profile.email_verified)

    def test_valid_enterprise_email_ignores_malformed_or_overlong_unused_contact_email(self):
        for email in ("invalid-contact-mail", "x" * 129):
            with self.subTest(email_length=len(email)):
                self.userinfo["email"] = email
                self.responses()
                profile = self.api.exchange_identity("$CODE", self.flow)
                self.assertEqual(profile.email, "employee@example.invalid")
                self.assertTrue(profile.email_verified)

    def test_invalid_enterprise_email_cannot_fall_back_to_contact_email(self):
        self.userinfo["enterprise_email"] = "invalid-mail"
        self.responses()
        self.rejected()

    def test_missing_name_uses_open_id_and_long_names_are_bounded(self):
        for name in (None, "", "N" * 200):
            info = dict(self.userinfo)
            if name is None:
                info.pop("name")
            else:
                info["name"] = name
            self.responses(info={"code": 0, "data": info})
            profile = self.api.exchange_identity("$CODE", self.flow)
            self.assertEqual(profile.name, "N" * 64 if name else "ou-member")

    def test_wrong_or_missing_tenant_rejects_before_account_work(self):
        for tenant in (None, "", "other-tenant", 1, [], "T" * 256):
            info = dict(self.userinfo)
            if tenant is None:
                info.pop("tenant_key")
            else:
                info["tenant_key"] = tenant
            self.responses(info={"code": 0, "data": info})
            self.rejected()

    def test_invalid_identity_fields_are_rejected(self):
        for field, value in (("open_id", ""), ("open_id", None), ("open_id", "x" * 256), ("open_id", []), ("name", []),
                             ("email", None), ("email", "x" * 129), ("enterprise_email", [])):
            with self.subTest(field=field, value=value):
                info = dict(self.userinfo)
                info[field] = value
                if field == "email":
                    info["enterprise_email"] = ""
                self.responses(info={"code": 0, "data": info})
                self.rejected()

    def test_invalid_token_response_never_fetches_user_information(self):
        for payload in ([], {}, {
                "code": False,
                "access_token": "$ACCESS_TOKEN",
                "token_type": "Bearer"
        }, {
                "code": 20049,
                "error_description": "$PRIVATE_DETAIL"
        }, {
                "code": 0,
                "data": {
                    "access_token": "$OLD_TOKEN"
                }
        }, {
                "code": 0,
                "access_token": "",
                "token_type": "Bearer"
        }, {
                "code": 0,
                "access_token": "$ACCESS_TOKEN",
                "token_type": "MAC"
        }, {
                "code": 0,
                "access_token": "bad\r\nheader",
                "token_type": "Bearer"
        }, {
                "code": 0,
                "access_token": "x" * 16385,
                "token_type": "Bearer"
        }, {
                "code": 0,
                "access_token": "$ACCESS_TOKEN",
                "token_type": "Bearer",
                "error": "$ERROR"
        }):
            with self.subTest(payload_type=type(payload).__name__):
                self.http.reset_mock()
                self.responses(token=payload)
                self.rejected()
                self.assertEqual(self.http.call_count, 1)

    def test_malformed_or_failed_userinfo_is_generic(self):
        for payload in ([], {}, {
                "code": 1,
                "msg": "$PRIVATE_DETAIL"
        }, {
                "code": False,
                "data": self.userinfo
        }, {
                "code": 0,
                "data": []
        }, {
                "code": 0,
                "data": {}
        }):
            self.responses(info=payload)
            self.rejected()

    def test_upstream_failures_do_not_leak_credentials(self):
        for error in (IdentityHTTPError(), TimeoutError("$PRIVATE_DETAIL"), ValueError("$PRIVATE_DETAIL")):
            self.http.side_effect = error
            self.rejected()
        self.http.side_effect = [{
            "code": 0,
            "access_token": "$ACCESS_TOKEN",
            "token_type": "Bearer"
        }, TimeoutError("$PRIVATE_DETAIL")]
        self.rejected()

    def test_invalid_server_flow_configuration_or_code_fails_before_request(self):
        for config in ({}, {"tenant_key": ""}, {"tenant_key": []}, [], {"tenant_key": "wrong tenant"}):
            self.service.provider_config = config
            self.http.reset_mock()
            self.rejected()
            self.http.assert_not_called()
        self.service.provider_config = {"tenant_key": "allowed-tenant"}
        for code in (None, "", "x" * 4097):
            with self.assertRaises(IdentityError):
                self.api.exchange_identity(code, self.flow)
        for flow, state in ((SimpleNamespace(verifier="short"), "$STATE"), (self.flow, ""), (self.flow, [])):
            with self.assertRaises(IdentityError):
                self.api.authorize_url(flow, state)
        self.api.set_oauth_service(None)
        with self.assertRaises(IdentityError):
            self.api.get_authorize_url()

    def test_registry_fixed_urls_and_legacy_exchange_rejection(self):
        self.assertIn("feishu", get_support_oauth_servers())
        self.assertIsInstance(get_oauth_instance("feishu", oauth_service=self.service), FeishuApi)
        self.assertTrue(
            {"auth0", "github", "gitlab", "gitee", "gitea", "aliyun", "dingtalk", "dbox"} <= set(get_support_oauth_servers()))
        self.assertEqual(self.api.get_authorize_url(), "/console/oauth/identity/9/login")
        self.assertEqual(self.api.get_auth_url("https://attacker.example"), FEISHU_AUTHORIZE_URL)
        self.assertEqual(self.api.get_access_token_url(), FEISHU_TOKEN_URL)
        self.assertEqual(self.api.get_user_url(), FEISHU_USERINFO_URL)
        self.assertFalse(self.api.is_git_oauth())
        with self.assertRaises(IdentityError) as caught:
            self.api.get_user_info("$CODE")
        self.assertEqual(caught.exception.code, "invalid_flow")


# capability_id: console.oauth.feishu-console-integration
class FeishuConsoleIntegrationTests(IdentityFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.service.oauth_type, self.service.home_url = "feishu", FEISHU_HOME
        self.service.provider_config = {"tenant_key": "allowed-tenant"}
        self.service.save()
        self.profile = ProviderProfile("ou-member", "Member", "employee@example.invalid", True, "allowed-tenant")
        self.factory = RequestFactory()
        self.cookies = {}
        self.info = self.profile.as_dict()
        self.http = mock.patch("console.utils.oauth.feishu_api.request_json", side_effect=self.respond).start()
        mock.patch("console.views.oauth_identity.issue_jwt", return_value="$LOCAL_JWT").start()
        mock.patch("console.views.oauth_identity.JwtManager").start()
        self.addCleanup(mock.patch.stopall)

    def respond(self, method, url, **kwargs):
        if url == FEISHU_TOKEN_URL:
            return {"code": 0, "access_token": "$ACCESS_TOKEN", "token_type": "Bearer"}
        self.assertEqual((method, url), ("GET", FEISHU_USERINFO_URL))
        return {
            "code": 0,
            "data": {
                "open_id": self.info["subject"],
                "name": self.info["name"],
                "tenant_key": self.info["tenant_key"],
                "enterprise_email": self.info["email"] if self.info["email_verified"] else "",
                "email": self.info["email"]
            }
        }

    def request(self, method="get", values=None, user=None):
        request = getattr(self.factory, method)("/console/oauth/identity/test",
                                                values or {},
                                                secure=True,
                                                HTTP_ORIGIN="https://console.example.com")
        request.COOKIES.update(self.cookies)
        if user is not None:
            force_authenticate(request, user=user)
        return request

    def remember(self, response):
        for key, value in response.cookies.items():
            if value.value:
                self.cookies[key] = value.value
            else:
                self.cookies.pop(key, None)

    def complete_flow(self, bind=False):
        if bind:
            start = OAuthIdentityBind.as_view()(self.request("post", user=self.user), service_id=str(self.service.pk))
            authorize = start.data["data"]["bean"]["authorize_url"]
        else:
            start = OAuthIdentityLogin.as_view()(self.request(), service_id=str(self.service.pk))
            self.assertEqual(start.status_code, 302)
            authorize = start["Location"]
        self.remember(start)
        state = parse_qs(urlsplit(authorize).query)["state"][0]
        callback = OAuthIdentityCallback.as_view()(self.request(values={"state": state, "code": "$CODE"}))
        self.assertIn("identity_result=1", callback["Location"])
        self.assertNotIn("$CODE", callback["Location"])
        self.remember(callback)
        self.assertEqual(OAuthIdentityFlow.objects.latest("pk").status, "ready")
        return OAuthIdentityComplete.as_view()(self.request("post", user=self.user if bind else None))

    def test_bound_login_uses_registered_adapter_and_never_persists_credentials(self):
        self.binding()
        response = self.complete_flow()
        self.assertEqual(response.data["data"]["bean"]["token"], "$LOCAL_JWT")
        binding = UserOAuthServices.objects.get(service_id=self.service.pk)
        self.assertEqual(binding.user_id, self.user.pk)
        self.assertIsNone(binding.access_token)
        self.assertIsNone(binding.refresh_token)
        self.assertIsNone(binding.code)
        self.assertEqual(OAuthIdentityFlow.objects.latest("pk").profile, {})
        replay = OAuthIdentityComplete.as_view()(self.request("post"))
        self.assertEqual(replay.status_code, 400)

    def test_same_tenant_managed_enterprise_mail_allows_opt_in_ordinary_provisioning(self):
        self.service.auto_create_user = True
        self.service.save()
        response = self.complete_flow()
        self.assertEqual(response.status_code, 200)
        binding = UserOAuthServices.objects.get(service_id=self.service.pk)
        user = self.user.__class__.objects.get(pk=binding.user_id)
        self.assertEqual(user.email, "employee@example.invalid")
        self.assertFalse(user.sys_admin)
        self.assertFalse(is_password_usable(user.password))

    def test_contact_email_cannot_provision_but_can_explicitly_bind(self):
        self.service.auto_create_user = True
        self.service.save()
        self.info["email_verified"] = False
        response = self.complete_flow()
        self.assertEqual(response.data["identity_error"], "binding_required")
        self.assertFalse(UserOAuthServices.objects.filter(service_id=self.service.pk).exists())
        response = self.complete_flow(bind=True)
        self.assertEqual(response.data["data"]["bean"]["result"], "bound")
        self.assertEqual(UserOAuthServices.objects.get(service_id=self.service.pk).user_id, self.user.pk)

    def test_missing_email_can_bind_and_wrong_tenant_cannot_modify_existing_relation(self):
        self.info["email"], self.info["email_verified"] = "", False
        response = self.complete_flow(bind=True)
        self.assertEqual(response.data["data"]["bean"]["result"], "bound")
        self.info["tenant_key"] = "other-tenant"
        response = self.complete_flow()
        self.assertEqual(response.data["identity_error"], "authentication_failed")
        self.assertEqual(UserOAuthServices.objects.get(service_id=self.service.pk).user_id, self.user.pk)

    def test_all_legacy_binding_entrypoints_reject_registered_feishu(self):
        request = SimpleNamespace(GET={
            "service_id": str(self.service.pk),
            "code": "$CODE"
        },
                                  data={
                                      "service_id": str(self.service.pk),
                                      "code": "$CODE",
                                      "oauth_user_id": self.profile.subject
                                  },
                                  user=self.user)
        for view in (OAuthServerAuthorize(), OAuthServerUserAuthorize(), UserOAuthLink()):
            with self.subTest(view=type(view).__name__):
                response = view.get(request) if isinstance(view, OAuthServerAuthorize) else view.post(request)
                self.assertEqual(response.data["identity_error"], "invalid_flow")
        self.http.assert_not_called()
        self.assertFalse(UserOAuthServices.objects.filter(service_id=self.service.pk).exists())
