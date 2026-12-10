# -*- coding: utf-8 -*-
"""Browser-bound single-use external login and authenticated binding endpoints."""
import os
from datetime import timedelta
from types import SimpleNamespace
from unittest import TestCase, mock
from urllib.parse import parse_qs, urlsplit

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.test_settings")
import django  # noqa: E402

django.setup()

from django.contrib.auth.models import AnonymousUser  # noqa: E402
from django.test import RequestFactory, override_settings  # noqa: E402
from django.utils import timezone  # noqa: E402
from rest_framework.test import APIRequestFactory, force_authenticate  # noqa: E402
from console.models.main import OAuthIdentityFlow, UserOAuthServices  # noqa: E402
from console.services import oauth_identity_flow as flow_service  # noqa: E402
from console.services.oauth_identity_accounts import IdentityError  # noqa: E402
from console.tests.oauth_identity_accounts_test import IdentityFixture  # noqa: E402
from console.views.oauth_identity import (  # noqa: E402
    OAuthIdentityLogin, OAuthIdentityBind, OAuthIdentityCallback, OAuthIdentityComplete,
)
from console.views.oauth import OAuthServerAuthorize, OAuthServerUserAuthorize, UserOAuthLink  # noqa: E402
from console.services.oauth_service import oauth_sev_user_service  # noqa: E402


# capability_id: console.oauth.identity-flow
# capability_id: console.oauth.identity-legacy-guard
class IdentityFlowTests(IdentityFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.factory = RequestFactory()
        self.cookies = {}
        self.adapter = mock.Mock()
        self.adapter.authorize_url.side_effect = lambda flow, state: "https://example.auth0.com/authorize?state=" + state
        self.adapter.exchange_identity.return_value = self.profile
        self.dispatch = mock.patch("console.services.oauth_identity_flow.get_oauth_instance", return_value=self.adapter).start()
        self.jwt = mock.patch("console.views.oauth_identity.issue_jwt", return_value="$LOCAL_JWT").start()
        mock.patch("console.views.oauth_identity.JwtManager").start()
        self.addCleanup(mock.patch.stopall)

    def request(self, method="get", data=None, user=None, origin="https://console.example.com", cookies=None):
        request = getattr(self.factory, method)("/console/oauth/identity/test", data or {}, secure=True, HTTP_ORIGIN=origin)
        request.COOKIES.update(self.cookies if cookies is None else cookies)
        request.user = user or AnonymousUser()
        return request

    def keep_cookies(self, response):
        for name, value in response.cookies.items():
            if value.value:
                self.cookies[name] = value.value
            else:
                self.cookies.pop(name, None)

    def start(self, purpose="login", user=None):
        if purpose == "bind":
            response = OAuthIdentityBind().post(self.request("post", user=user or self.user), str(self.service.pk))
            authorize = response.data["data"]["bean"]["authorize_url"]
        else:
            response = OAuthIdentityLogin().get(self.request(), str(self.service.pk))
            authorize = response["Location"]
        self.keep_cookies(response)
        state = parse_qs(urlsplit(authorize).query)["state"][0]
        return response, state, OAuthIdentityFlow.objects.latest("pk")

    def callback(self, state, error=None, cookies=None):
        data = {"state": state, "code": "$AUTHORIZATION_CODE"}
        if error:
            data = {"state": state, "error": error, "error_description": "$PRIVATE_UPSTREAM_DETAIL"}
        response = OAuthIdentityCallback().get(self.request(data=data, cookies=cookies))
        self.keep_cookies(response)
        return response

    def complete(self, user=None, origin="https://console.example.com", cookies=None):
        response = OAuthIdentityComplete().post(self.request("post", user=user, origin=origin, cookies=cookies))
        self.keep_cookies(response)
        return response

    def test_bound_login_end_to_end_and_no_provider_secret_in_url(self):
        self.binding()
        start, state, flow = self.start()
        self.assertEqual(start.status_code, 302)
        self.assertTrue(flow_service.BROWSER_COOKIE.startswith("__Host-"))
        self.assertTrue(flow_service.RESULT_COOKIE.startswith("__Host-"))
        self.assertEqual(flow_service.COOKIE_PATH, "/")
        self.assertNotIn(flow.verifier, start["Location"])
        self.assertNotIn(flow.nonce, start["Location"])
        self.assertNotEqual(flow.state_hash, state)
        self.assertTrue(43 <= len(flow.verifier) <= 128)
        for cookie in start.cookies.values():
            self.assertTrue(cookie["httponly"])
            self.assertTrue(cookie["secure"])
            self.assertEqual(cookie["samesite"], "Lax")
            self.assertEqual(cookie["path"], "/")
            self.assertEqual(cookie["domain"], "")
        callback = self.callback(state)
        self.assertEqual(callback["Location"], "/#/oauth/callback?identity_result=1")
        self.assertNotIn("$AUTHORIZATION_CODE", callback["Location"])
        result_cookie = callback.cookies[flow_service.RESULT_COOKIE]
        self.assertTrue(result_cookie["secure"])
        self.assertTrue(result_cookie["httponly"])
        self.assertEqual(result_cookie["samesite"], "Lax")
        self.assertEqual(result_cookie["path"], "/")
        self.assertEqual(result_cookie["domain"], "")
        flow.refresh_from_db()
        self.assertEqual(flow.status, "ready")
        self.assertFalse(flow.verifier or flow.nonce)
        response = self.complete()
        self.assertEqual(response.data["data"]["bean"]["token"], "$LOCAL_JWT")
        deleted = response.cookies[flow_service.RESULT_COOKIE]
        self.assertEqual(deleted["path"], "/")
        self.assertEqual(deleted["domain"], "")
        self.assertTrue(deleted["secure"])
        flow.refresh_from_db()
        self.assertEqual(flow.status, "consumed")
        self.assertEqual(flow.profile, {})

    def test_replayed_callback_and_completion_never_exchange_or_login_twice(self):
        self.binding()
        _, state, _ = self.start()
        self.callback(state)
        ready_cookies = dict(self.cookies)
        self.complete()
        self.assertEqual(self.complete(cookies=ready_cookies).data["identity_error"], "invalid_flow")
        self.callback(state)
        self.assertEqual(self.adapter.exchange_identity.call_count, 1)
        self.assertEqual(self.jwt.call_count, 1)

    def test_cross_browser_or_malformed_state_is_rejected_without_exchange(self):
        _, state, _ = self.start()
        for data in ({"state": state, "code": "$CODE"}, {"state": "x" * 2000, "code": "$CODE"}, {}):
            response = OAuthIdentityCallback().get(self.request(data=data, cookies={}))
            self.assertEqual(response.status_code, 302)
        self.adapter.exchange_identity.assert_not_called()

    def test_expired_pending_and_ready_results_fail(self):
        self.binding()
        _, state, flow = self.start()
        OAuthIdentityFlow.objects.filter(pk=flow.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.callback(state)
        self.adapter.exchange_identity.assert_not_called()
        _, state, flow = self.start()
        self.callback(state)
        OAuthIdentityFlow.objects.filter(pk=flow.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.complete().data["identity_error"], "invalid_flow")

    def test_denial_consumes_state_and_returns_only_generic_failure(self):
        _, state, flow = self.start()
        response = self.callback(state, error="access_denied")
        self.assertNotIn("PRIVATE_UPSTREAM", str(response))
        self.assertEqual(self.complete().data["identity_error"], "authentication_failed")
        self.adapter.exchange_identity.assert_not_called()
        flow.refresh_from_db()
        self.assertEqual(flow.status, "consumed")

    def test_upstream_exception_never_exposes_details(self):
        self.adapter.exchange_identity.side_effect = ValueError("$PRIVATE_UPSTREAM_DETAIL")
        _, state, _ = self.start()
        self.callback(state)
        result = self.complete()
        self.assertEqual(result.data["identity_error"], "authentication_failed")
        self.assertNotIn("PRIVATE_UPSTREAM_DETAIL", str(result.data))

    def test_config_change_or_disable_between_steps_invalidates_flow(self):
        self.binding()
        for step in ("callback", "complete"):
            _, state, flow = self.start()
            if step == "complete":
                self.callback(state)
            self.service.client_id += "x"
            self.service.save()
            if step == "callback":
                self.callback(state)
            self.assertIn(self.complete().data["identity_error"], ("invalid_flow", "identity_unavailable"))
        _, state, _ = self.start()
        self.callback(state)
        self.policy.enable = False
        self.policy.save()
        self.assertEqual(self.complete().data["identity_error"], "identity_unavailable")

    def test_binding_happens_only_on_complete_for_original_active_user(self):
        _, state, _ = self.start("bind")
        self.callback(state)
        self.assertFalse(UserOAuthServices.objects.filter(service_id=self.service.pk).exists())
        response = self.complete(user=self.user)
        self.assertEqual(response.data["data"]["bean"]["result"], "bound")
        self.jwt.assert_not_called()
        self.assertEqual(UserOAuthServices.objects.get(service_id=self.service.pk).user_id, self.user.pk)

    def test_switched_or_absent_local_login_cannot_complete_binding(self):
        for user in (None, self.other):
            _, state, _ = self.start("bind")
            self.callback(state)
            self.assertEqual(self.complete(user=user).data["identity_error"], "identity_unavailable")
            self.assertFalse(UserOAuthServices.objects.filter(service_id=self.service.pk).exists())

    def test_binding_origin_and_completion_origin_are_checked(self):
        request = self.request("post", user=self.user, origin="https://attacker.example")
        response = OAuthIdentityBind().post(request, str(self.service.pk))
        self.assertEqual(response.data["identity_error"], "invalid_flow")
        self.binding()
        _, state, _ = self.start()
        self.callback(state)
        self.assertEqual(self.complete(origin="https://attacker.example").data["identity_error"], "invalid_flow")
        self.jwt.assert_not_called()

    def test_same_browser_cookie_is_reused_for_parallel_starts(self):
        _, first, _ = self.start()
        browser = self.cookies[flow_service.BROWSER_COOKIE]
        _, second, _ = self.start()
        self.assertEqual(browser, self.cookies[flow_service.BROWSER_COOKIE])
        self.assertNotEqual(first, second)
        self.callback(first)
        self.assertEqual(self.adapter.exchange_identity.call_count, 1)

    @override_settings(ROUTE_MODE="history")
    def test_history_redirect_is_fixed(self):
        _, state, _ = self.start()
        with mock.patch.dict(os.environ, {"ROUTE_MODE": "history"}):
            self.assertEqual(self.callback(state)["Location"], "/oauth/callback?identity_result=1")

    def test_disabled_or_unknown_service_and_anonymous_bind_rejected(self):
        response = OAuthIdentityBind().post(self.request("post"), str(self.service.pk))
        self.assertEqual(response.data["identity_error"], "identity_unavailable")
        self.service.enable = False
        self.service.save()
        response = OAuthIdentityLogin().get(self.request(), str(self.service.pk))
        self.assertEqual(response.status_code, 400)
        response = OAuthIdentityLogin().get(self.request(), "9999999")
        self.assertEqual(response.status_code, 400)

    def test_http_views_integrate_authentication_and_response_shape(self):
        self.binding()
        factory = APIRequestFactory()
        response = OAuthIdentityLogin.as_view()(factory.get("/start", secure=True), service_id=str(self.service.pk))
        self.assertEqual(response.status_code, 302)
        request = factory.post("/bind", {}, secure=True, HTTP_ORIGIN="https://console.example.com")
        force_authenticate(request, self.user)
        response = OAuthIdentityBind.as_view()(request, service_id=str(self.service.pk))
        self.assertEqual(response.status_code, 200)
        self.assertIn("authorize_url", response.data["data"]["bean"])

    def test_new_types_rejected_by_every_legacy_binding_path(self):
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
                with mock.patch("console.views.oauth.get_oauth_instance") as get_instance:
                    response = view.get(request) if isinstance(view, OAuthServerAuthorize) else view.post(request)
                    self.assertEqual(response.data["identity_error"], "invalid_flow")
                    get_instance.assert_not_called()
        with self.assertRaises(IdentityError):
            oauth_sev_user_service.set_oauth_user_relation(self.adapter, self.service, self.profile, "", "", "")
        self.assertFalse(UserOAuthServices.objects.filter(service_id=self.service.pk).exists())

    def test_anonymous_bind_is_rejected_by_http_authentication(self):
        request = APIRequestFactory().post("/bind", {}, secure=True, HTTP_ORIGIN="https://console.example.com")
        response = OAuthIdentityBind.as_view()(request, service_id=str(self.service.pk))
        self.assertIn(response.status_code, (401, 403))
        self.assertFalse(OAuthIdentityFlow.objects.filter(service_id=self.service.pk).exists())

    def test_origin_validation_rejects_null_malformed_and_host_header_tricks(self):
        for value in ("null", "https://console.example.com/path", "https://console.example.com#fragment",
                      "https://console.example.com@attacker.example", "http://console.example.com", "https://["):
            with self.subTest(origin=value):
                request = self.request("post", user=self.user, origin=value)
                request.META["HTTP_HOST"] = "console.example.com"
                response = OAuthIdentityBind().post(request, str(self.service.pk))
                self.assertEqual(response.data["identity_error"], "invalid_flow")
        request = self.request("post", user=self.user)
        del request.META["HTTP_ORIGIN"]
        request.META["HTTP_REFERER"] = "https://console.example.com/account"
        self.assertEqual(OAuthIdentityBind().post(request, str(self.service.pk)).status_code, 200)
        del request.META["HTTP_REFERER"]
        self.assertEqual(OAuthIdentityBind().post(request, str(self.service.pk)).data["identity_error"], "invalid_flow")

    def test_expired_storage_is_cleaned_in_bounded_batches(self):
        _, _, old = self.start()
        OAuthIdentityFlow.objects.filter(pk=old.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.start()
        self.assertFalse(OAuthIdentityFlow.objects.filter(pk=old.pk).exists())

    def test_failed_start_does_not_leave_live_verifier(self):
        self.adapter.authorize_url.side_effect = ValueError("$PRIVATE_DETAIL")
        response = OAuthIdentityLogin().get(self.request(), str(self.service.pk))
        self.assertEqual(response.data["identity_error"], "authentication_failed")
        flow = OAuthIdentityFlow.objects.latest("pk")
        self.assertEqual(flow.status, "consumed")
        self.assertFalse(flow.verifier or flow.nonce)
        self.assertNotIn("PRIVATE_DETAIL", str(response.data))

    def test_result_cookie_requires_valid_signature_shape_and_same_browser(self):
        from django.core import signing
        self.binding()
        _, state, _ = self.start()
        self.callback(state)
        valid = dict(self.cookies)
        for wrong in ("tampered", signing.dumps("not-an-id", salt=flow_service.RESULT_SALT)):
            cookies = dict(valid, **{flow_service.RESULT_COOKIE: wrong})
            self.assertEqual(self.complete(cookies=cookies).data["identity_error"], "invalid_flow")
        cookies = dict(valid)
        cookies[flow_service.BROWSER_COOKIE] = signing.dumps("different-browser" * 3, salt=flow_service.BROWSER_SALT)
        self.assertEqual(self.complete(cookies=cookies).data["identity_error"], "invalid_flow")
        self.jwt.assert_not_called()

    def test_flow_expiring_during_exchange_is_never_completed(self):
        _, state, flow = self.start()

        def exchange(*args):
            OAuthIdentityFlow.objects.filter(pk=flow.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
            return self.profile

        self.adapter.exchange_identity.side_effect = exchange
        self.callback(state)
        self.assertEqual(self.complete().data["identity_error"], "invalid_flow")
        self.jwt.assert_not_called()

    def test_feishu_tenant_mismatch_does_not_reach_accounts(self):
        self.service.oauth_type = "feishu"
        self.service.provider_config = {"tenant_key": "$TENANT"}
        self.service.save()
        _, state, _ = self.start()
        self.callback(state)
        self.assertEqual(self.complete().data["identity_error"], "authentication_failed")
        self.assertFalse(UserOAuthServices.objects.filter(service_id=self.service.pk).exists())

    def test_disabled_or_deleted_identity_legacy_link_rejects_without_mutation(self):
        binding = self.binding()
        request = SimpleNamespace(data={
            "service_id": str(self.service.pk),
            "oauth_user_id": self.profile.subject
        },
                                  user=self.other)
        for provider in ("auth0", "feishu"):
            for field, value in (("enable", False), ("is_deleted", True)):
                with self.subTest(provider=provider, field=field):
                    self.service.oauth_type = provider
                    self.service.enable = True
                    self.service.is_deleted = False
                    setattr(self.service, field, value)
                    self.service.save()
                    response = UserOAuthLink().post(request)
                    self.assertEqual(response.data["status"], 404)
                    self.assertIsNone(response.data["data"]["bean"])
                    binding.refresh_from_db()
                    self.assertEqual(binding.user_id, self.user.pk)
