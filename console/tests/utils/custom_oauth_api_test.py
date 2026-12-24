# -*- coding: utf-8 -*-
"""Unit and repository tests for custom OAuth 2.0 service URL and path binding."""
import os
from types import SimpleNamespace
from unittest import TestCase, mock
from urllib.parse import parse_qs, urlsplit

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.test_settings")
import django  # noqa: E402

django.setup()

from django.db import connection  # noqa: E402
from console.exception.main import ServiceHandleException  # noqa: E402
from console.models.main import OAuthServices, UserOAuthServices  # noqa: E402
from console.repositories.oauth_repo import oauth_repo  # noqa: E402
from console.utils.oauth.base.exception import NoAccessKeyErr  # noqa: E402
from console.utils.oauth.custom_api import CustomOAuth2Api, build_custom_endpoint_url  # noqa: E402
from console.utils.oauth.oauth_types import get_oauth_instance, get_support_oauth_servers  # noqa: E402
from www.models.main import TenantEnterprise, Users  # noqa: E402


# capability_id: console.oauth.custom-oauth2
class CustomOAuth2ApiTests(TestCase):
    def setUp(self):
        self.service = SimpleNamespace(
            ID=3,
            oauth_type="custom",
            home_url="https://iam.qiuer.net",
            auth_url="https://iam.qiuer.net/esc-sso/oauth2.0/authorize",
            access_token_url="https://iam.qiuer.net/esc-sso/oauth2.0/accessToken",
            api_url="https://iam.qiuer.net/esc-sso/oauth2.0/profile",
            client_id="f7318ccc55954e4cd578",
            client_secret="secret-key",
            redirect_uri="https://rainbond-lab.gtjaqh.cloud/console/oauth/redirect",
        )
        self.api = CustomOAuth2Api()
        self.api.set_oauth_service(self.service)

    def test_registry_registers_custom_oauth_as_non_git_provider(self):
        self.assertIn("custom", get_support_oauth_servers())
        instance = get_oauth_instance("custom", oauth_service=self.service)
        self.assertIsInstance(instance, CustomOAuth2Api)
        self.assertFalse(instance.is_git_oauth())

    def test_authorize_url_uses_configured_custom_path_without_extra_oauth_prefix(self):
        url = self.api.get_authorize_url()
        parts = urlsplit(url)
        self.assertEqual(parts.scheme + "://" + parts.netloc + parts.path,
                         "https://iam.qiuer.net/esc-sso/oauth2.0/authorize")
        query = parse_qs(parts.query)
        self.assertEqual(query["client_id"], ["f7318ccc55954e4cd578"])
        self.assertEqual(query["redirect_uri"], ["https://rainbond-lab.gtjaqh.cloud/console/oauth/redirect?service_id=3"])
        self.assertEqual(query["response_type"], ["code"])

    def test_authorize_url_preserves_custom_query_params_on_auth_path(self):
        self.service.auth_url = "https://iam.qiuer.net/esc-sso/oauth2.0/authorize?scope=snsapi_login"
        url = self.api.get_authorize_url()
        self.assertEqual(url.count("?"), 1)
        query = parse_qs(urlsplit(url).query)
        self.assertEqual(query["scope"], ["snsapi_login"])
        self.assertEqual(query["response_type"], ["code"])

    def test_get_user_info_falls_back_to_query_token_and_parses_esc_sso_attributes(self):
        token_resp = mock.Mock(status_code=200, text="access_token=AT-123&expires=3600")
        token_resp.json.side_effect = ValueError("not json")
        bearer_resp = mock.Mock(status_code=401)
        profile_resp = mock.Mock(status_code=200)
        profile_resp.json.return_value = {
            "id": "emp-883",
            "attributes": {
                "cn": ["张三"],
                "mail": ["zhangsan@gtjaqh.invalid"],
            },
        }
        with mock.patch.object(self.api._session, "request", side_effect=[token_resp, bearer_resp, profile_resp]) as req:
            user, access_token, _ = self.api.get_user_info(code="ST-code")
        self.assertEqual(access_token, "AT-123")
        self.assertEqual(user.id, "emp-883")
        self.assertEqual(user.name, "张三")
        self.assertEqual(user.email, "zhangsan@gtjaqh.invalid")
        self.assertEqual(req.call_args_list[0].kwargs["url"], "https://iam.qiuer.net/esc-sso/oauth2.0/accessToken")
        self.assertEqual(req.call_args_list[2].kwargs["url"], "https://iam.qiuer.net/esc-sso/oauth2.0/profile")
        self.assertEqual(req.call_args_list[2].kwargs["params"], {"access_token": "AT-123"})

    def test_get_user_info_retries_basic_auth_on_401_and_parses_standard_json(self):
        unauth_resp = mock.Mock(status_code=401)
        basic_resp = mock.Mock(status_code=200)
        basic_resp.json.return_value = {"access_token": "tok-json", "refresh_token": "ref-1"}
        info_resp = mock.Mock(status_code=200)
        info_resp.json.return_value = {"sub": "u-42", "name": "Alice", "email": "alice@example.com"}
        with mock.patch.object(self.api._session, "request", side_effect=[unauth_resp, basic_resp, info_resp]) as req:
            user, access_token, refresh_token = self.api.get_user_info(code="code-42")
        self.assertEqual((user.id, user.name, user.email), ("u-42", "Alice", "alice@example.com"))
        self.assertEqual((access_token, refresh_token), ("tok-json", "ref-1"))
        self.assertEqual(req.call_args_list[1].kwargs["auth"], ("f7318ccc55954e4cd578", "secret-key"))

    def test_rejects_unsafe_urls_and_missing_user_identifiers(self):
        for bad_home, bad_path in (
            ("ftp://iam.qiuer.net", "/authorize"),
            ("https://127.0.0.1", "/authorize"),
            ("https://169.254.169.254", "/latest/meta-data"),
            ("https://user:pass@iam.qiuer.net", "/authorize"),
            ("https://iam.qiuer.net", "//evil.example.com/authorize"),
        ):
            with self.subTest(home=bad_home, path=bad_path), self.assertRaises(ServiceHandleException):
                build_custom_endpoint_url(bad_home, bad_path)

        bad_token = mock.Mock(status_code=200)
        bad_token.json.return_value = {"access_token": "tok"}
        bad_info = mock.Mock(status_code=200)
        bad_info.json.return_value = {"email": "only-mail@example.com"}
        with mock.patch.object(self.api._session, "request", side_effect=[bad_token, bad_info, bad_info]):
            with self.assertRaises(NoAccessKeyErr):
                self.api.get_user_info(code="c1")


# capability_id: console.oauth.custom-oauth2-repo
class CustomOAuthRepoPersistenceTests(TestCase):
    created_models = ()

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        existing = set(connection.introspection.table_names())
        created = []
        with connection.schema_editor() as schema:
            for model in (TenantEnterprise, Users, OAuthServices, UserOAuthServices):
                if model._meta.db_table not in existing:
                    schema.create_model(model)
                    created.append(model)
        cls.created_models = tuple(created)

    @classmethod
    def tearDownClass(cls):
        if cls.created_models:
            with connection.schema_editor() as schema:
                for model in reversed(cls.created_models):
                    schema.delete_model(model)
        super().tearDownClass()

    def setUp(self):
        self.eid = "custom-oauth-eid"
        TenantEnterprise.objects.create(enterprise_id=self.eid, enterprise_name="Custom OAuth Ent")
        self.admin = Users.objects.create(
            nick_name="custom-oauth-admin",
            email="custom-admin@example.invalid",
            enterprise_id=self.eid,
            is_active=True,
            sys_admin=True,
        )
        self.addCleanup(self.cleanup)

    def cleanup(self):
        ids = list(OAuthServices.objects.filter(eid=self.eid).values_list("pk", flat=True))
        UserOAuthServices.objects.filter(service_id__in=ids).delete()
        OAuthServices.objects.filter(eid=self.eid).delete()
        Users.objects.filter(enterprise_id=self.eid).delete()
        TenantEnterprise.objects.filter(enterprise_id=self.eid).delete()

    def test_create_update_and_disable_preserve_custom_paths(self):
        oauth_repo.create_or_update_oauth_services([
            {
                "name": "竹云SSO",
                "eid": self.eid,
                "oauth_type": "custom",
                "home_url": "https://iam.qiuer.net/",
                "auth_path": "/esc-sso/oauth2.0/authorize",
                "access_token_path": "/esc-sso/oauth2.0/accessToken",
                "api_path": "/esc-sso/oauth2.0/profile",
                "client_id": "cid-1",
                "client_secret": "sec-1",
                "redirect_uri": "https://rainbond-lab.gtjaqh.cloud/console/oauth/redirect",
                "enable": True,
                "is_auto_login": False,
                "is_console": True,
                "system": True,
            }
        ], self.eid, str(self.admin.user_id))
        svc = OAuthServices.objects.get(eid=self.eid, name="竹云SSO")
        self.assertEqual(svc.home_url, "https://iam.qiuer.net")
        self.assertEqual(svc.auth_url, "https://iam.qiuer.net/esc-sso/oauth2.0/authorize")
        self.assertEqual(svc.access_token_url, "https://iam.qiuer.net/esc-sso/oauth2.0/accessToken")
        self.assertEqual(svc.api_url, "https://iam.qiuer.net/esc-sso/oauth2.0/profile")
        self.assertFalse(svc.is_git)

        # Simulate oauthTable.js disable action resending stored URLs without *_path fields
        oauth_repo.create_or_update_oauth_services([
            {
                "service_id": svc.ID,
                "name": "竹云SSO",
                "eid": self.eid,
                "oauth_type": "custom",
                "home_url": svc.home_url,
                "auth_url": svc.auth_url,
                "access_token_url": svc.access_token_url,
                "api_url": svc.api_url,
                "client_id": svc.client_id,
                "client_secret": svc.client_secret,
                "redirect_uri": svc.redirect_uri,
                "enable": False,
                "is_auto_login": False,
                "is_console": True,
                "system": True,
            }
        ], self.eid, str(self.admin.user_id))
        svc.refresh_from_db()
        self.assertFalse(svc.enable)
        self.assertEqual(svc.auth_url, "https://iam.qiuer.net/esc-sso/oauth2.0/authorize")
        self.assertEqual(svc.access_token_url, "https://iam.qiuer.net/esc-sso/oauth2.0/accessToken")
        self.assertEqual(svc.api_url, "https://iam.qiuer.net/esc-sso/oauth2.0/profile")

        # Update path on edit
        oauth_repo.create_or_update_oauth_services([
            {
                "service_id": svc.ID,
                "name": "竹云SSO",
                "eid": self.eid,
                "oauth_type": "custom",
                "home_url": "https://iam2.qiuer.net",
                "auth_path": "/v2/authorize",
                "access_token_path": "/v2/token",
                "api_path": "/v2/userinfo",
                "client_id": "cid-2",
                "client_secret": "sec-2",
                "redirect_uri": svc.redirect_uri,
                "enable": True,
                "is_auto_login": True,
                "is_console": True,
                "system": True,
            }
        ], self.eid, str(self.admin.user_id))
        svc.refresh_from_db()
        self.assertEqual(svc.home_url, "https://iam2.qiuer.net")
        self.assertEqual(svc.auth_url, "https://iam2.qiuer.net/v2/authorize")
        self.assertEqual(svc.access_token_url, "https://iam2.qiuer.net/v2/token")
        self.assertEqual(svc.api_url, "https://iam2.qiuer.net/v2/userinfo")
        self.assertEqual(svc.client_id, "cid-2")
