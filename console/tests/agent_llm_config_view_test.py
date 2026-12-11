# -*- coding: utf-8 -*-
from typing import TYPE_CHECKING
import json
import os
import sys
from types import ModuleType, SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "openapi-client")))
sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")


def _load_test_dependencies():
    """Keep the existing post-Django-setup import order and module bindings."""
    import django
    from django.test import SimpleTestCase, override_settings
    from rest_framework.test import APIRequestFactory, force_authenticate

    django.setup()

    from console.views.agent_llm_config import (
        AgentLLMRuntimeConfigView,
        AgentFeishuRuntimeIdentityView,
        AgentMCPDelegatedCredentialsView,
        AgentMCPGroupDelegatedCredentialsView,
        AgentMCPRuntimeCredentialsView,
        AgentMCPServiceCredentialsView,
        AgentMCPUserDelegatedCredentialsView,
    )
    return (
        django,
        SimpleTestCase,
        override_settings,
        APIRequestFactory,
        force_authenticate,
        AgentLLMRuntimeConfigView,
        AgentFeishuRuntimeIdentityView,
        AgentMCPDelegatedCredentialsView,
        AgentMCPGroupDelegatedCredentialsView,
        AgentMCPRuntimeCredentialsView,
        AgentMCPServiceCredentialsView,
        AgentMCPUserDelegatedCredentialsView,
    )


(
    django,
    _RuntimeSimpleTestCase,
    override_settings,
    APIRequestFactory,
    force_authenticate,
    AgentLLMRuntimeConfigView,
    AgentFeishuRuntimeIdentityView,
    AgentMCPDelegatedCredentialsView,
    AgentMCPGroupDelegatedCredentialsView,
    AgentMCPRuntimeCredentialsView,
    AgentMCPServiceCredentialsView,
    AgentMCPUserDelegatedCredentialsView,
) = _load_test_dependencies()

if TYPE_CHECKING:
    from django.test import SimpleTestCase
else:
    SimpleTestCase = _RuntimeSimpleTestCase


class AgentLLMConfigViewTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.runtime_view = AgentLLMRuntimeConfigView.as_view()
        self.mcp_credentials_view = AgentMCPRuntimeCredentialsView.as_view()
        self.service_credentials_view = AgentMCPServiceCredentialsView.as_view()
        self.delegated_credentials_view = AgentMCPDelegatedCredentialsView.as_view()
        self.user_delegated_credentials_view = AgentMCPUserDelegatedCredentialsView.as_view()
        self.group_delegated_credentials_view = AgentMCPGroupDelegatedCredentialsView.as_view()
        self.feishu_identity_view = AgentFeishuRuntimeIdentityView.as_view()

    def _admin_user(self):
        return SimpleNamespace(user_id=1, nick_name="admin", enterprise_id="eid", is_authenticated=True, sys_admin=False)

    def _normal_user(self):
        return SimpleNamespace(user_id=2, nick_name="user", enterprise_id="eid", is_authenticated=True)

    def test_runtime_config_accepts_cluster_internal_enterprise_token(self):
        request = self.factory.get(
            "/console/internal/agent-llm-config/runtime",
            HTTP_X_INTERNAL_TOKEN="eid",
            REMOTE_ADDR="10.42.0.10",
        )

        with mock.patch("console.services.auth.authentication.TenantEnterprise.objects.filter") as enterprise_filter, \
                mock.patch("console.services.auth.authentication.Users.objects.filter") as users_filter, \
                mock.patch("console.views.agent_llm_config.agent_llm_config_service.get_runtime_config",
                           return_value={"OPENAI_API_KEY": "sk-runtime", "OPENAI_MODEL": "gpt-4o-mini"}):
            enterprise_filter.return_value.exists.return_value = True
            users_filter.return_value.first.return_value = self._admin_user()
            response = self.runtime_view(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual("sk-runtime", response.data["data"]["bean"]["OPENAI_API_KEY"])

    def test_runtime_config_rejects_request_through_public_gateway(self):
        request = self.factory.get(
            "/console/internal/agent-llm-config/runtime",
            HTTP_X_INTERNAL_TOKEN="5ae43b0db81042d0ba8005386022d1c5",
            HTTP_X_FORWARDED_FOR="203.0.113.7",
        )

        response = self.runtime_view(request)

        self.assertIn(response.status_code, (401, 403))

    def test_runtime_config_rejects_public_source_ip(self):
        request = self.factory.get(
            "/console/internal/agent-llm-config/runtime",
            HTTP_X_INTERNAL_TOKEN="5ae43b0db81042d0ba8005386022d1c5",
            REMOTE_ADDR="8.8.8.8",
        )

        response = self.runtime_view(request)

        self.assertIn(response.status_code, (401, 403))

    def test_runtime_config_rejects_unknown_token(self):
        request = self.factory.get(
            "/console/internal/agent-llm-config/runtime",
            HTTP_X_INTERNAL_TOKEN="not-an-enterprise-id",
        )

        with mock.patch("console.services.auth.authentication.TenantEnterprise.objects.filter") as enterprise_filter:
            enterprise_filter.return_value.exists.return_value = False
            response = self.runtime_view(request)

        self.assertIn(response.status_code, (401, 403))

    def test_runtime_config_rejects_missing_internal_token(self):
        request = self.factory.get("/console/internal/agent-llm-config/runtime")

        response = self.runtime_view(request)

        self.assertIn(response.status_code, (401, 403))

    @override_settings(INTERNAL_API_TOKEN=None)
    def test_mcp_runtime_credentials_preserves_cluster_internal_authentication(self):
        request = self.factory.get(
            "/console/internal/agent-mcp-credentials/runtime",
            HTTP_X_INTERNAL_TOKEN="eid",
            REMOTE_ADDR="10.42.0.10",
        )

        with mock.patch("console.services.auth.authentication.TenantEnterprise.objects.filter") as enterprise_filter, \
                mock.patch("console.services.auth.authentication.Users.objects.filter") as users_filter, \
                mock.patch("console.views.agent_llm_config.jwt_issuer.issue_jwt", return_value="jwt-token"):
            enterprise_filter.return_value.exists.return_value = True
            users_filter.return_value.first.return_value = self._admin_user()
            response = self.mcp_credentials_view(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual("GRJWT jwt-token", response.data["data"]["bean"]["authorization"])
        self.assertEqual("token=jwt-token", response.data["data"]["bean"]["cookie"])

    @override_settings(INTERNAL_API_TOKEN=None)
    def test_service_credentials_issue_short_lived_purpose_token_for_internal_agent(self):
        request = self.factory.get(
            "/console/internal/agent-mcp-credentials/service",
            HTTP_X_INTERNAL_TOKEN="eid",
            REMOTE_ADDR="10.42.0.10",
        )

        with mock.patch("console.services.auth.authentication.TenantEnterprise.objects.filter") as enterprise_filter, \
                mock.patch("console.services.auth.authentication.Users.objects.filter") as users_filter, \
                mock.patch("console.views.agent_llm_config.jwt_issuer.issue_agent_service_jwt",
                           return_value="service-jwt") as issue_jwt:
            enterprise_filter.return_value.exists.return_value = True
            users_filter.return_value.first.return_value = self._admin_user()
            response = self.service_credentials_view(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual("GRJWT service-jwt", response.data["data"]["bean"]["authorization"])
        self.assertEqual("token=service-jwt", response.data["data"]["bean"]["cookie"])
        self.assertEqual("eid", response.data["data"]["bean"]["enterprise_id"])
        self.assertEqual(1800, response.data["data"]["bean"]["expires_in"])
        issue_jwt.assert_called_once_with(self._admin_user(), enterprise_id="eid", lifetime_seconds=1800)

    def test_service_credentials_reject_public_gateway_request(self):
        request = self.factory.get(
            "/console/internal/agent-mcp-credentials/service",
            HTTP_X_INTERNAL_TOKEN="eid",
            HTTP_X_FORWARDED_FOR="203.0.113.7",
            REMOTE_ADDR="10.42.0.10",
        )

        response = self.service_credentials_view(request)

        self.assertIn(response.status_code, (401, 403))

    @override_settings(INTERNAL_API_TOKEN="legacy-internal-token")
    def test_delegated_credentials_use_bound_enterprise_admin_identity(self):
        request = self.factory.post(
            "/console/internal/agent-mcp-credentials/delegated",
            data=json.dumps({
                "enterprise_id": "eid",
                "user_id": "7"
            }),
            content_type="application/json",
            HTTP_AUTHORIZATION="GRJWT service-token",
        )
        force_authenticate(request, user=self._admin_user(), token="service-token")
        delegated_user = SimpleNamespace(
            user_id=7,
            nick_name="bound-admin",
            email="admin@example.com",
            is_authenticated=True,
        )

        with mock.patch("console.views.agent_llm_config.jwt_issuer.decode_jwt",
                        return_value={"token_purpose": "agent_service", "enterprise_id": "eid"}), \
                mock.patch("console.views.agent_llm_config.TenantEnterprise.objects.filter") as enterprise_filter, \
                mock.patch("console.views.agent_llm_config.EnterpriseUserPerm.objects.filter") as perm_filter, \
                mock.patch("console.views.agent_llm_config.Users.objects.filter") as users_filter, \
                mock.patch("console.views.agent_llm_config.jwt_issuer.issue_short_lived_jwt",
                           return_value="delegated-jwt") as issue_jwt:
            enterprise_filter.return_value.exists.return_value = True
            perm_filter.return_value.exists.return_value = True
            perm_filter.return_value.first.return_value = SimpleNamespace(identity="admin")
            users_filter.return_value.first.return_value = delegated_user
            response = self.delegated_credentials_view(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual("GRJWT delegated-jwt", response.data["data"]["bean"]["authorization"])
        self.assertEqual("token=delegated-jwt", response.data["data"]["bean"]["cookie"])
        self.assertEqual("7", response.data["data"]["bean"]["user_id"])
        self.assertEqual(perm_filter.call_args_list, [
            mock.call(enterprise_id="eid", user_id=1, identity="admin"),
            mock.call(enterprise_id="eid", user_id=7, identity="admin"),
        ])
        self.assertEqual(1800, response.data["data"]["bean"]["expires_in"])
        issue_jwt.assert_called_once_with(delegated_user, lifetime_seconds=1800)

    def test_group_delegated_credentials_issue_mcp_only_admin_equivalent_identity(self):
        request = self.factory.post(
            "/console/internal/agent-mcp-credentials/group-delegated",
            data=json.dumps({
                "enterprise_id": "eid",
                "operator_user_id": "7",
                "delegated_by_user_id": "1",
                "group_policy_id": "fgp-1",
                "member_grant_id": "fgg-1",
                "policy_revision": 2,
            }),
            content_type="application/json",
            HTTP_AUTHORIZATION="GRJWT service-token",
        )
        force_authenticate(request, user=self._admin_user(), token="service-token")
        operator = SimpleNamespace(user_id=7,
                                   nick_name="employee",
                                   email="employee@example.com",
                                   enterprise_id="eid",
                                   is_active=True,
                                   is_authenticated=True)

        with mock.patch("console.views.agent_llm_config.jwt_issuer.decode_jwt",
                        return_value={"token_purpose": "agent_service", "enterprise_id": "eid"}), \
                mock.patch("console.views.agent_llm_config.TenantEnterprise.objects.filter") as enterprise_filter, \
                mock.patch("console.views.agent_llm_config.EnterpriseUserPerm.objects.filter") as perm_filter, \
                mock.patch("console.views.agent_llm_config.Users.objects.filter") as users_filter, \
                mock.patch("console.views.agent_llm_config.jwt_issuer.issue_group_mcp_jwt",
                           return_value="group-jwt") as issue_jwt:
            enterprise_filter.return_value.exists.return_value = True
            perm_filter.return_value.exists.return_value = True
            users_filter.return_value.first.return_value = operator
            response = self.group_delegated_credentials_view(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["bean"]["authorization"], "GRJWT group-jwt")
        self.assertEqual(response.data["data"]["bean"]["operator_user_id"], "7")
        issue_jwt.assert_called_once_with(
            operator,
            enterprise_id="eid",
            delegated_by_user_id="1",
            group_policy_id="fgp-1",
            member_grant_id="fgg-1",
            policy_revision=2,
            lifetime_seconds=300,
        )

    def test_feishu_runtime_identity_returns_current_employee_without_elevating_roles(self):
        request = self.factory.post(
            "/console/internal/agent-feishu/identity",
            data=json.dumps({
                "enterprise_id": "eid",
                "user_id": "7"
            }),
            content_type="application/json",
            HTTP_AUTHORIZATION="GRJWT service-token",
        )
        force_authenticate(request, user=self._admin_user(), token="service-token")
        employee = SimpleNamespace(user_id=7,
                                   nick_name="employee",
                                   real_name="Employee",
                                   enterprise_id="eid",
                                   is_active=True,
                                   sys_admin=False)
        with mock.patch("console.views.agent_llm_config.jwt_issuer.decode_jwt",
                        return_value={"token_purpose": "agent_service", "enterprise_id": "eid"}), \
                mock.patch("console.views.agent_llm_config.Users.objects.filter") as users_filter, \
                mock.patch("console.views.agent_llm_config.EnterpriseUserPerm.objects.filter") as perm_filter:
            users_filter.return_value.first.return_value = employee
            perm_filter.return_value.exists.return_value = False
            response = self.feishu_identity_view(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["bean"]["user_id"], "7")
        self.assertEqual(response.data["data"]["bean"]["roles"], [])

    def test_delegated_credentials_accept_real_authorization_header_bytes(self):
        request = self.factory.post(
            "/console/internal/agent-mcp-credentials/delegated",
            data=json.dumps({
                "enterprise_id": "eid",
                "user_id": "7"
            }),
            content_type="application/json",
            HTTP_AUTHORIZATION="GRJWT service-token",
        )
        service_user = self._admin_user()
        service_user.username = service_user.nick_name
        delegated_user = SimpleNamespace(
            user_id=7,
            nick_name="bound-admin",
            email="admin@example.com",
            is_authenticated=True,
        )
        service_payload = {
            "user_id": service_user.user_id,
            "username": service_user.nick_name,
            "token_purpose": "agent_service",
            "enterprise_id": "eid",
        }

        def decode_service_token(raw_token):
            if raw_token != b"service-token":
                raise ValueError("unexpected token representation")
            return service_payload

        with mock.patch("console.views.agent_llm_config.jwt_issuer.decode_jwt",
                        side_effect=decode_service_token) as decode_jwt, \
                mock.patch("console.login.jwt_authentication.JSONWebTokenAuthentication.authenticate_credentials",
                           return_value=service_user), \
                mock.patch("console.login.jwt_authentication.JwtManager"), \
                mock.patch("console.login.jwt_authentication.LoginEvent"), \
                mock.patch("console.views.agent_llm_config.TenantEnterprise.objects.filter") as enterprise_filter, \
                mock.patch("console.views.agent_llm_config.EnterpriseUserPerm.objects.filter") as perm_filter, \
                mock.patch("console.views.agent_llm_config.Users.objects.filter") as users_filter, \
                mock.patch("console.views.agent_llm_config.jwt_issuer.issue_short_lived_jwt",
                           return_value="delegated-jwt"):
            enterprise_filter.return_value.exists.return_value = True
            perm_filter.return_value.exists.return_value = True
            perm_filter.return_value.first.return_value = SimpleNamespace(identity="admin")
            users_filter.return_value.first.return_value = delegated_user
            response = self.delegated_credentials_view(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual("GRJWT delegated-jwt", response.data["data"]["bean"]["authorization"])
        self.assertEqual(3, decode_jwt.call_count)
        self.assertTrue(all(item == mock.call(b"service-token") for item in decode_jwt.call_args_list))

    def test_delegated_credentials_reject_cross_enterprise_and_non_admin(self):
        cross_enterprise = self.factory.post(
            "/console/internal/agent-mcp-credentials/delegated",
            data=json.dumps({
                "enterprise_id": "other",
                "user_id": "7"
            }),
            content_type="application/json",
            HTTP_X_INTERNAL_TOKEN="eid",
        )
        force_authenticate(cross_enterprise, user=self._admin_user())
        self.assertEqual(self.delegated_credentials_view(cross_enterprise).status_code, 403)

        non_admin = self.factory.post(
            "/console/internal/agent-mcp-credentials/delegated",
            data=json.dumps({
                "enterprise_id": "eid",
                "user_id": "7"
            }),
            content_type="application/json",
            HTTP_X_INTERNAL_TOKEN="eid",
        )
        force_authenticate(non_admin, user=self._admin_user())
        with mock.patch("console.views.agent_llm_config.TenantEnterprise.objects.filter") as enterprise_filter, \
                mock.patch("console.views.agent_llm_config.EnterpriseUserPerm.objects.filter") as perm_filter:
            enterprise_filter.return_value.exists.return_value = True
            perm_filter.return_value.first.return_value = None
            response = self.delegated_credentials_view(non_admin)
        self.assertEqual(response.status_code, 403)

    def test_delegated_credentials_reject_enterprise_id_as_service_token(self):
        request = self.factory.post(
            "/console/internal/agent-mcp-credentials/delegated",
            data=json.dumps({
                "enterprise_id": "eid",
                "user_id": "7"
            }),
            content_type="application/json",
            HTTP_X_INTERNAL_TOKEN="eid",
        )

        with mock.patch("console.views.agent_llm_config.TenantEnterprise.objects.filter") as enterprise_filter, \
                mock.patch("console.views.agent_llm_config.EnterpriseUserPerm.objects.filter") as perm_filter, \
                mock.patch("console.views.agent_llm_config.Users.objects.filter") as users_filter, \
                mock.patch("console.views.agent_llm_config.jwt_issuer.issue_short_lived_jwt",
                           return_value="delegated-jwt"):
            enterprise_filter.return_value.exists.return_value = True
            perm_filter.return_value.exists.return_value = True
            perm_filter.return_value.first.return_value = SimpleNamespace(identity="admin")
            users_filter.return_value.first.return_value = self._admin_user()
            response = self.delegated_credentials_view(request)

        self.assertIn(response.status_code, (401, 403))

    def test_delegated_credentials_reject_invalid_user_id_types(self):
        for invalid_user_id in (None, [], {}, True, "not-a-number"):
            request = self.factory.post(
                "/console/internal/agent-mcp-credentials/delegated",
                data=json.dumps({
                    "enterprise_id": "eid",
                    "user_id": invalid_user_id
                }),
                content_type="application/json",
                HTTP_AUTHORIZATION="GRJWT service-token",
            )
            force_authenticate(request, user=self._admin_user(), token="service-token")
            with mock.patch("console.views.agent_llm_config.jwt_issuer.decode_jwt",
                            return_value={
                                "token_purpose": "agent_service",
                                "enterprise_id": "eid"
                            }):
                response = self.delegated_credentials_view(request)
            self.assertEqual(response.status_code, 400)

    def test_user_delegated_and_legacy_delegated_routes_are_registered(self):
        from django.urls import resolve

        legacy_match = resolve("/console/internal/agent-mcp-credentials/delegated")
        user_match = resolve("/console/internal/agent-mcp-credentials/user-delegated")
        self.assertIs(legacy_match.func.view_class, AgentMCPDelegatedCredentialsView)
        self.assertIs(user_match.func.view_class, AgentMCPUserDelegatedCredentialsView)

    def test_user_delegated_credentials_issue_short_lived_jwt_for_normal_active_user(self):
        from console.models.main import EnterpriseUserPerm
        from console.utils import jwt_issuer

        request = self.factory.post(
            "/console/internal/agent-mcp-credentials/user-delegated",
            data=json.dumps({
                "enterprise_id": "eid",
                "user_id": "2",
            }),
            content_type="application/json",
            HTTP_AUTHORIZATION="GRJWT service-token",
        )
        force_authenticate(request, user=self._admin_user(), token="service-token")
        normal_user = SimpleNamespace(
            pk=2,
            id=2,
            user_id=2,
            nick_name="normal-member",
            email="member@example.com",
            enterprise_id="eid",
            is_active=True,
            is_authenticated=True,
        )

        with mock.patch("console.views.agent_llm_config.jwt_issuer.decode_jwt",
                        return_value={"token_purpose": "agent_service", "enterprise_id": "eid"}), \
                mock.patch("console.views.agent_llm_config.TenantEnterprise.objects.filter") as enterprise_filter, \
                mock.patch("console.views.agent_llm_config.Users.objects.filter") as users_filter, \
                mock.patch("console.repositories.enterprise_repo.EnterpriseUserPerm.objects.get",
                           side_effect=EnterpriseUserPerm.DoesNotExist):
            enterprise_filter.return_value.exists.return_value = True
            users_filter.return_value.first.return_value = normal_user
            response = self.user_delegated_credentials_view(request)

        self.assertEqual(response.status_code, 200)
        bean = response.data["data"]["bean"]
        self.assertEqual(bean["user_id"], "2")
        self.assertEqual(bean["enterprise_id"], "eid")
        self.assertIs(bean["is_enterprise_admin"], False)
        self.assertEqual(bean["expires_in"], 1800)
        self.assertTrue(bean["authorization"].startswith("GRJWT "))
        raw_token = bean["authorization"].split(" ", 1)[1]
        self.assertEqual(bean["cookie"], "token={}".format(raw_token))
        users_filter.assert_called_once_with(user_id=2, enterprise_id="eid", is_active=True)

        decoded = jwt_issuer.decode_jwt(raw_token)
        self.assertEqual(str(decoded["user_id"]), "2")
        self.assertEqual(decoded["username"], "normal-member")
        self.assertNotIn("token_purpose", decoded)
        self.assertGreaterEqual(decoded["exp"] - decoded["iat"], 1795)
        self.assertLessEqual(decoded["exp"] - decoded["iat"], 1805)

    def test_user_delegated_credentials_issue_short_lived_jwt_for_enterprise_admin_user(self):
        request = self.factory.post(
            "/console/internal/agent-mcp-credentials/user-delegated",
            data=json.dumps({
                "enterprise_id": "eid",
                "user_id": 7,
            }),
            content_type="application/json",
            HTTP_AUTHORIZATION="GRJWT service-token",
        )
        force_authenticate(request, user=self._admin_user(), token="service-token")
        admin_target = SimpleNamespace(
            user_id=7,
            nick_name="ent-admin",
            email="admin7@example.com",
            enterprise_id="eid",
            is_active=True,
            is_authenticated=True,
        )

        with mock.patch("console.views.agent_llm_config.jwt_issuer.decode_jwt",
                        return_value={"token_purpose": "agent_service", "enterprise_id": "eid"}), \
                mock.patch("console.views.agent_llm_config.TenantEnterprise.objects.filter") as enterprise_filter, \
                mock.patch("console.views.agent_llm_config.Users.objects.filter") as users_filter, \
                mock.patch("console.repositories.enterprise_repo.EnterpriseUserPerm.objects.get",
                           return_value=SimpleNamespace(identity="admin,app_store")), \
                mock.patch("console.views.agent_llm_config.jwt_issuer.issue_short_lived_jwt",
                           return_value="admin-user-jwt") as issue_jwt:
            enterprise_filter.return_value.exists.return_value = True
            users_filter.return_value.first.return_value = admin_target
            response = self.user_delegated_credentials_view(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["bean"], {
            "authorization": "GRJWT admin-user-jwt",
            "cookie": "token=admin-user-jwt",
            "user_id": "7",
            "enterprise_id": "eid",
            "is_enterprise_admin": True,
            "expires_in": 1800,
        })
        users_filter.assert_called_once_with(user_id=7, enterprise_id="eid", is_active=True)
        issue_jwt.assert_called_once_with(admin_target, lifetime_seconds=1800)

    def test_user_delegated_credentials_reject_cross_enterprise_mismatch(self):
        request = self.factory.post(
            "/console/internal/agent-mcp-credentials/user-delegated",
            data=json.dumps({
                "enterprise_id": "other-eid",
                "user_id": "2",
            }),
            content_type="application/json",
            HTTP_AUTHORIZATION="GRJWT service-token",
        )
        force_authenticate(request, user=self._admin_user(), token="service-token")

        with mock.patch("console.views.agent_llm_config.jwt_issuer.decode_jwt",
                        return_value={"token_purpose": "agent_service", "enterprise_id": "eid"}):
            response = self.user_delegated_credentials_view(request)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["msg"], "forbidden")

    def test_user_delegated_credentials_reject_missing_invalid_nonexistent_or_inactive_user(self):
        for bad_payload in (
            {"enterprise_id": "eid"},
            {"user_id": "2"},
            {"enterprise_id": "", "user_id": "2"},
            {"enterprise_id": ["eid"], "user_id": "2"},
            {"enterprise_id": "eid", "user_id": None},
            {"enterprise_id": "eid", "user_id": ""},
            {"enterprise_id": "eid", "user_id": 0},
            {"enterprise_id": "eid", "user_id": -3},
            {"enterprise_id": "eid", "user_id": True},
            {"enterprise_id": "eid", "user_id": "abc"},
        ):
            request = self.factory.post(
                "/console/internal/agent-mcp-credentials/user-delegated",
                data=json.dumps(bad_payload),
                content_type="application/json",
                HTTP_AUTHORIZATION="GRJWT service-token",
            )
            force_authenticate(request, user=self._admin_user(), token="service-token")
            with mock.patch("console.views.agent_llm_config.jwt_issuer.decode_jwt",
                            return_value={"token_purpose": "agent_service", "enterprise_id": "eid"}):
                response = self.user_delegated_credentials_view(request)
            self.assertEqual(response.status_code, 400)

        missing_user_request = self.factory.post(
            "/console/internal/agent-mcp-credentials/user-delegated",
            data=json.dumps({"enterprise_id": "eid", "user_id": "999"}),
            content_type="application/json",
            HTTP_AUTHORIZATION="GRJWT service-token",
        )
        force_authenticate(missing_user_request, user=self._admin_user(), token="service-token")
        with mock.patch("console.views.agent_llm_config.jwt_issuer.decode_jwt",
                        return_value={"token_purpose": "agent_service", "enterprise_id": "eid"}), \
                mock.patch("console.views.agent_llm_config.TenantEnterprise.objects.filter") as enterprise_filter, \
                mock.patch("console.views.agent_llm_config.Users.objects.filter") as users_filter:
            enterprise_filter.return_value.exists.return_value = True
            users_filter.return_value.first.return_value = None
            missing_response = self.user_delegated_credentials_view(missing_user_request)
        self.assertEqual(missing_response.status_code, 404)
        self.assertEqual(missing_response.data["msg"], "user_not_found")

        inactive_user_record = SimpleNamespace(
            user_id=8,
            nick_name="inactive-user",
            enterprise_id="eid",
            is_active=False,
        )

        def filter_active_only(**kwargs):
            queryset = mock.MagicMock()
            if kwargs.get("is_active") is True:
                queryset.first.return_value = None
            else:
                queryset.first.return_value = inactive_user_record
            return queryset

        inactive_request = self.factory.post(
            "/console/internal/agent-mcp-credentials/user-delegated",
            data=json.dumps({"enterprise_id": "eid", "user_id": "8"}),
            content_type="application/json",
            HTTP_AUTHORIZATION="GRJWT service-token",
        )
        force_authenticate(inactive_request, user=self._admin_user(), token="service-token")
        with mock.patch("console.views.agent_llm_config.jwt_issuer.decode_jwt",
                        return_value={"token_purpose": "agent_service", "enterprise_id": "eid"}), \
                mock.patch("console.views.agent_llm_config.TenantEnterprise.objects.filter") as enterprise_filter, \
                mock.patch("console.views.agent_llm_config.Users.objects.filter", side_effect=filter_active_only):
            enterprise_filter.return_value.exists.return_value = True
            inactive_response = self.user_delegated_credentials_view(inactive_request)
        self.assertEqual(inactive_response.status_code, 404)
        self.assertEqual(inactive_response.data["msg"], "user_not_found")

    def test_user_delegated_credentials_reject_non_agent_service_tokens(self):
        for invalid_payload in (
            {"user_id": 2, "username": "user", "enterprise_id": "eid"},
            {"token_purpose": "agent_group_mcp", "enterprise_id": "eid"},
            {"token_purpose": "agent_service", "enterprise_id": ""},
        ):
            request = self.factory.post(
                "/console/internal/agent-mcp-credentials/user-delegated",
                data=json.dumps({"enterprise_id": "eid", "user_id": "2"}),
                content_type="application/json",
                HTTP_AUTHORIZATION="GRJWT non-service-token",
            )
            force_authenticate(request, user=self._normal_user(), token="non-service-token")
            with mock.patch("console.views.agent_llm_config.jwt_issuer.decode_jwt", return_value=invalid_payload):
                response = self.user_delegated_credentials_view(request)
            self.assertEqual(response.status_code, 403)

        internal_header_only = self.factory.post(
            "/console/internal/agent-mcp-credentials/user-delegated",
            data=json.dumps({"enterprise_id": "eid", "user_id": "2"}),
            content_type="application/json",
            HTTP_X_INTERNAL_TOKEN="eid",
        )
        self.assertIn(self.user_delegated_credentials_view(internal_header_only).status_code, (401, 403))
