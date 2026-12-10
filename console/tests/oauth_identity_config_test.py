# -*- coding: utf-8 -*-
"""Platform identity configuration permissions, upgrades, and safe metadata."""
import os
from types import SimpleNamespace
from unittest import TestCase, mock

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.test_settings")
import django  # noqa: E402

django.setup()

from console.exception.main import ServiceHandleException  # noqa: E402
from console.models.main import OAuthIdentityFlow, OAuthServices, UserOAuthServices  # noqa: E402
from console.repositories.oauth_repo import oauth_repo, oauth_user_repo  # noqa: E402
from console.services.oauth_identity_config import (  # noqa: E402
    identity_service_fingerprint, serialize_identity_service, ProviderProfile,
)
from console.services.config_service import EnterpriseConfigService, PlatformConfigService  # noqa: E402
from console.views.oauth import EnterpriseOauthService, OauthService, OauthConfig  # noqa: E402
from www.models.main import TenantEnterprise, Users  # noqa: E402


# capability_id: console.oauth.identity-config
class IdentityConfigTests(TestCase):
    def setUp(self):
        self.eid = "identity-config-test"
        self.enterprise = TenantEnterprise.objects.create(enterprise_id=self.eid, enterprise_name="Identity config")
        self.admin = Users.objects.create(nick_name="identity-config-admin",
                                          email="identity-admin@example.invalid",
                                          enterprise_id=self.eid,
                                          is_active=True,
                                          sys_admin=True)
        self.member = Users.objects.create(nick_name="identity-config-member",
                                           email="identity-member@example.invalid",
                                           enterprise_id=self.eid,
                                           is_active=True,
                                           sys_admin=False)
        self.addCleanup(self.cleanup)

    def cleanup(self):
        service_ids = list(OAuthServices.objects.filter(eid__startswith=self.eid).values_list("pk", flat=True))
        UserOAuthServices.objects.filter(service_id__in=service_ids).delete()
        OAuthIdentityFlow.objects.filter(service_id__in=service_ids).delete()
        OAuthServices.objects.filter(eid__startswith=self.eid).delete()
        Users.objects.filter(enterprise_id__startswith=self.eid).delete()
        TenantEnterprise.objects.filter(enterprise_id__startswith=self.eid).delete()

    def config(self, **overrides):
        values = dict(name="Identity",
                      oauth_type="auth0",
                      client_id="$CLIENT_ID",
                      client_secret="$CLIENT_SECRET",
                      home_url="https://example.auth0.com",
                      redirect_uri="https://console.example.com/console/oauth/identity/callback",
                      eid=self.eid,
                      system=True,
                      is_console=True,
                      enable=True,
                      is_auto_login=False,
                      auto_create_user=False,
                      provider_config={})
        values.update(overrides)
        return values

    def save(self, values=None, actor=None, eid=None):
        oauth_repo.create_or_update_oauth_services([values or self.config()], eid or self.eid, (actor or self.admin).pk)
        return OAuthServices.objects.get(eid=self.eid, name="Identity")

    def test_admin_creates_platform_auth0_before_provider_registration(self):
        service = self.save()
        self.assertEqual(service.oauth_type, "auth0")
        self.assertTrue(service.system)
        self.assertTrue(service.is_console)
        self.assertFalse(service.is_git)
        self.assertEqual(service.auth_url, "https://example.auth0.com/authorize")
        self.assertEqual(service.access_token_url, "https://example.auth0.com/oauth/token")

    def test_admin_creates_feishu_with_required_tenant(self):
        service = self.save(
            self.config(oauth_type="feishu",
                        home_url="https://open.feishu.cn",
                        provider_config={"tenant_key": "$FEISHU_TENANT"},
                        auto_create_user=True))
        self.assertEqual(service.provider_config, {"tenant_key": "$FEISHU_TENANT"})
        self.assertTrue(service.auto_create_user)

    def test_non_admin_and_inactive_admin_cannot_create(self):
        for actor in (self.member, self.admin):
            if actor == self.admin:
                actor.is_active = False
                actor.save()
            with self.subTest(actor=actor.pk), self.assertRaises(ServiceHandleException):
                self.save(actor=actor)
        self.assertFalse(OAuthServices.objects.filter(eid=self.eid).exists())

    def test_scope_cannot_be_forged_on_create(self):
        for override in ({
                "eid": self.eid + "-other"
        }, {
                "system": False
        }, {
                "is_console": False
        }, {
                "is_git": True
        }, {
                "enable": "true"
        }, {
                "auto_create_user": "true"
        }):
            with self.subTest(override=override), self.assertRaises(ServiceHandleException):
                self.save(self.config(**override))

    def test_invalid_auth0_or_callback_urls_are_rejected(self):
        for url in ("http://example.auth0.com", "https://127.0.0.1", "https://localhost", "https://10.0.0.1",
                    "https://user:pass@example.com", "https://example.com/path", "https://example.com?x=1"):
            with self.subTest(url=url), self.assertRaises(ServiceHandleException):
                self.save(self.config(home_url=url))
        for uri in ("http://console.example.com/console/oauth/identity/callback", "https://console.example.com/other",
                    "https://console.example.com/console/oauth/identity/callback?x=1"):
            with self.subTest(uri=uri), self.assertRaises(ServiceHandleException):
                self.save(self.config(redirect_uri=uri))

    def test_empty_or_unknown_provider_configuration_is_rejected(self):
        for config in ({}, {"tenant_key": ""}, {"tenant_key": "$FEISHU_TENANT", "url": "https://example.com"}):
            with self.subTest(config=config), self.assertRaises(ServiceHandleException):
                self.save(self.config(oauth_type="feishu", provider_config=config))
        with self.assertRaises(ServiceHandleException):
            self.save(self.config(provider_config={"tenant_key": "unexpected"}))

    def test_create_requires_secret_and_update_omission_or_blank_preserves_it(self):
        with self.assertRaises(ServiceHandleException):
            self.save(self.config(client_secret=""))
        service = self.save()
        for omit in (True, False):
            values = self.config(service_id=service.pk, client_secret="")
            if omit:
                values.pop("client_secret")
            self.save(values)
            service.refresh_from_db()
            self.assertEqual(service.client_secret, "$CLIENT_SECRET")
        self.save(self.config(service_id=service.pk, client_secret="$ROTATED_CLIENT_SECRET"))
        service.refresh_from_db()
        self.assertEqual(service.client_secret, "$ROTATED_CLIENT_SECRET")

    def test_other_admin_in_same_enterprise_can_update_but_cross_enterprise_cannot(self):
        service = self.save()
        self.member.sys_admin = True
        self.member.save()
        self.save(self.config(service_id=service.pk, auto_create_user=True), actor=self.member)
        service.refresh_from_db()
        self.assertTrue(service.auto_create_user)
        self.member.enterprise_id = self.eid + "-other"
        self.member.save()
        with self.assertRaises(ServiceHandleException):
            self.save(self.config(service_id=service.pk), actor=self.member, eid=self.member.enterprise_id)

    def test_existing_identity_service_cannot_be_updated_through_legacy_type(self):
        service = self.save()
        with self.assertRaises(ServiceHandleException):
            self.save(self.config(service_id=service.pk, oauth_type="gitlab"))
        service.refresh_from_db()
        self.assertEqual(service.oauth_type, "auth0")

    def test_bound_identity_authentication_domain_cannot_change(self):
        service = self.save()
        UserOAuthServices.objects.create(service_id=service.pk, oauth_user_id="subject", user_id=self.admin.pk)
        for override in ({"home_url": "https://different.auth0.com"}, {"client_id": "$OTHER_CLIENT_ID"}):
            with self.subTest(override=override), self.assertRaises(ServiceHandleException):
                self.save(self.config(service_id=service.pk, **override))
        self.save(self.config(service_id=service.pk, client_secret="$ROTATED_CLIENT_SECRET"))
        self.assertEqual(UserOAuthServices.objects.get(service_id=service.pk).user_id, self.admin.pk)

    def test_non_admin_cannot_update_delete_or_convert_existing_service(self):
        service = self.save()
        with self.assertRaises(ServiceHandleException):
            self.save(self.config(service_id=service.pk), actor=self.member)
        with self.assertRaises(ServiceHandleException):
            oauth_repo.delete_oauth_service(service.pk, self.eid, self.member.pk)
        self.assertTrue(OAuthServices.objects.filter(pk=service.pk).exists())

    def test_identity_config_console_endpoint_requires_platform_scope(self):
        with self.assertRaises(ServiceHandleException):
            oauth_repo.create_or_update_console_oauth_services([self.config()], self.eid, self.admin.pk, False)

    def test_public_metadata_is_minimal_and_admin_secret_is_write_only(self):
        service = self.save()
        public = serialize_identity_service(service)
        self.assertEqual(public["authorize_url"], "/console/oauth/identity/{}/login".format(service.pk))
        self.assertNotIn("client_secret", public)
        self.assertNotIn("provider_config", public)
        self.assertNotIn("home_url", public)
        self.assertNotIn("client_id", public)
        admin = serialize_identity_service(service, public=False)
        self.assertNotIn("client_secret", admin)
        self.assertTrue(admin["has_client_secret"])
        self.assertEqual(admin["provider_config"], {})

    def test_public_and_personal_config_do_not_require_registered_adapter(self):
        service = self.save()
        config = EnterpriseConfigService.__new__(EnterpriseConfigService)
        config.enterprise_id, config.user_id = self.eid, self.admin.pk
        with mock.patch("console.services.config_service.enterprise_services.get_enterprise_by_enterprise_id",
                        return_value=self.enterprise):
            items = config.get_oauth_services()
        self.assertEqual(items[0]["service_id"], service.pk)
        self.assertNotIn("provider_config", items[0])
        platform = PlatformConfigService.__new__(PlatformConfigService)
        items = [item for item in platform.get_all_oauth_service() if item["service_id"] == service.pk]
        self.assertEqual(len(items), 1)
        personal = oauth_user_repo.get_user_oauth_services_info(self.eid, self.admin.pk)
        self.assertEqual(personal[0]["authorize_url"], items[0]["authorize_url"])
        self.assertNotIn("client_secret", personal[0])

    def test_admin_views_never_return_secret_and_reject_cross_enterprise_listing(self):
        self.save()
        OAuthServices.objects.create(name="Other identity",
                                     oauth_type="auth0",
                                     eid=self.eid + "-other",
                                     system=True,
                                     is_console=True,
                                     client_id="",
                                     client_secret="",
                                     redirect_uri="")
        view = EnterpriseOauthService()
        view.user = self.admin
        request = SimpleNamespace(GET={"system": "true"}, user=self.admin)
        response = view.get(request, self.eid)
        self.assertNotIn("client_secret", response.data["data"]["list"][0])
        with self.assertRaises(ServiceHandleException):
            view.get(request, self.eid + "-other")
        other = OauthService()
        other.user = self.admin
        response = other.get(request)
        self.assertNotIn("client_secret", response.data["data"]["list"][0])

    def test_fingerprint_changes_for_credentials_or_policy_but_never_contains_them(self):
        service = self.save()
        original = identity_service_fingerprint(service)
        self.assertEqual(len(original), 64)
        service.auto_create_user = True
        self.assertNotEqual(identity_service_fingerprint(service), original)
        service.auto_create_user = False
        service.client_secret = "$ROTATED_CLIENT_SECRET"
        self.assertNotEqual(identity_service_fingerprint(service), original)

    def test_flow_and_subject_storage_have_safe_bounds(self):
        self.assertEqual(UserOAuthServices._meta.get_field("oauth_user_id").max_length, 255)
        self.assertEqual(
            UserOAuthServices._meta.get_field("oauth_user_email").max_length,
            Users._meta.get_field("email").max_length)
        self.assertTrue(OAuthIdentityFlow._meta.get_field("state_hash").unique)
        fields = {field.name for field in OAuthIdentityFlow._meta.fields}
        self.assertTrue({"browser_hash", "config_hash", "profile", "verifier", "nonce", "purpose", "status"} <= fields)
        self.assertFalse({"access_token", "refresh_token", "code", "token"} & fields)

    def test_non_admin_cannot_toggle_global_oauth_policy(self):
        view = OauthConfig()
        view.user = self.member
        request = SimpleNamespace(data={"oauth_services": {"enable": False}}, user=self.member)
        with self.assertRaises(ServiceHandleException):
            view.put(request)

    def test_admin_post_results_do_not_echo_secret(self):
        request = SimpleNamespace(data={"oauth_services": [self.config()], "system": True}, user=self.admin)
        view = EnterpriseOauthService()
        view.user = self.admin
        with mock.patch("console.views.oauth.operation_log_service"):
            response = view.post(request, self.eid)
        result = response.data["data"]["bean"]["oauth_services"][0]
        self.assertTrue(result["has_client_secret"])
        self.assertNotIn("client_secret", result)

    def test_console_post_returns_safe_config(self):
        request = SimpleNamespace(data={"oauth_services": [self.config()], "system": True}, user=self.admin)
        view = OauthService()
        view.user = self.admin
        with mock.patch("console.views.oauth.operation_log_service"):
            response = view.post(request)
        self.assertNotIn("client_secret", response.data["data"]["bean"]["oauth_services"][0])

    def test_failed_batch_rolls_back_prior_identity_configuration(self):
        with self.assertRaises(ServiceHandleException):
            oauth_repo.create_or_update_oauth_services([self.config(), self.config(name="Other", client_id=None)], self.eid,
                                                       self.admin.pk)
        self.assertFalse(OAuthServices.objects.filter(eid=self.eid).exists())

    def test_feishu_tenant_cannot_change_after_binding(self):
        service = self.save(
            self.config(oauth_type="feishu",
                        home_url="https://open.feishu.cn",
                        provider_config={"tenant_key": "$FEISHU_TENANT"}))
        UserOAuthServices.objects.create(service_id=service.pk, oauth_user_id="subject", user_id=self.admin.pk)
        with self.assertRaises(ServiceHandleException):
            self.save(
                self.config(service_id=service.pk,
                            oauth_type="feishu",
                            home_url="https://open.feishu.cn",
                            provider_config={"tenant_key": "$OTHER_TENANT"}))

    def test_profile_validation_preserves_subject_and_rejects_malformed_provider_identity(self):
        profile = ProviderProfile(subject="auth0|subject", name="Name", email="person@example.invalid", email_verified=True)
        self.assertEqual(profile.as_dict()["subject"], "auth0|subject")
        for values in ({
                "subject": ""
        }, {
                "subject": None
        }, {
                "subject": "x" * 256
        }, {
                "name": None
        }, {
                "email": "invalid"
        }, {
                "email": "a" * 129
        }, {
                "email_verified": "true"
        }, {
                "tenant_key": None
        }):
            arguments = dict(subject="valid", name="Name")
            arguments.update(values)
            with self.subTest(values=values), self.assertRaises(ServiceHandleException):
                ProviderProfile(**arguments)

    def test_member_personal_list_includes_safe_identity_metadata_and_private_git_service(self):
        service = self.save()
        UserOAuthServices.objects.create(service_id=service.pk,
                                         oauth_user_id="subject",
                                         user_id=self.member.pk,
                                         is_authenticated=True,
                                         oauth_user_name="Bound member")
        git = OAuthServices.objects.create(name="Private git",
                                           oauth_type="gitlab",
                                           eid=self.eid,
                                           system=False,
                                           is_console=False,
                                           user_id=self.member.pk,
                                           client_id="",
                                           client_secret="",
                                           home_url="https://gitlab.example.com",
                                           auth_url="https://gitlab.example.com/oauth/authorize",
                                           redirect_uri="https://console.example.com/callback")
        view = EnterpriseOauthService()
        view.user = self.member
        response = view.get(SimpleNamespace(GET={"system": "false"}), self.eid)
        items = {item["service_id"]: item for item in response.data["data"]["list"]}
        self.assertIn(git.pk, items)
        self.assertTrue(items[service.pk]["is_authenticated"])
        self.assertEqual(items[service.pk]["oauth_user_name"], "Bound member")
        self.assertFalse({"client_id", "client_secret", "provider_config", "home_url"} & set(items[service.pk]))
        with self.assertRaises(ServiceHandleException):
            view.get(SimpleNamespace(GET={"system": "true"}), self.eid)
