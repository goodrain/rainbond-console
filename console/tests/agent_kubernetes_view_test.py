# -*- coding: utf-8 -*-
from typing import TYPE_CHECKING
import json
import os
import sys
from contextlib import ExitStack
from types import ModuleType, SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "openapi-client")))
sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")


def _load_test_dependencies():
    """Keep the existing post-Django-setup import order and module bindings."""
    import django
    from django.test import SimpleTestCase
    from rest_framework.response import Response
    from rest_framework.test import APIRequestFactory, force_authenticate

    django.setup()

    from console.views.agent_kubernetes import (
        AgentKubernetesBootstrapView,
        AgentKubernetesEncryptionKeyView,
        AgentKubernetesEncryptionResetView,
    )
    return (
        django,
        SimpleTestCase,
        Response,
        APIRequestFactory,
        force_authenticate,
        AgentKubernetesBootstrapView,
        AgentKubernetesEncryptionKeyView,
        AgentKubernetesEncryptionResetView,
    )


(
    django,
    _RuntimeSimpleTestCase,
    Response,
    APIRequestFactory,
    force_authenticate,
    AgentKubernetesBootstrapView,
    AgentKubernetesEncryptionKeyView,
    AgentKubernetesEncryptionResetView,
) = _load_test_dependencies()

if TYPE_CHECKING:
    from django.test import SimpleTestCase
else:
    SimpleTestCase = _RuntimeSimpleTestCase


class AgentKubernetesBootstrapViewTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.view = AgentKubernetesBootstrapView.as_view()

    @staticmethod
    def _user(enterprise_id="eid"):
        return SimpleNamespace(
            user_id=1,
            nick_name="admin",
            enterprise_id=enterprise_id,
            is_authenticated=True,
        )

    def _post(self, data, *, user=None, is_admin=True, enterprise_id="eid", region_name="rainbond"):
        request = self.factory.post(
            "/console/enterprise/{}/regions/{}/agent-kubernetes/bootstrap".format(enterprise_id, region_name),
            data=json.dumps(data),
            content_type="application/json",
        )
        force_authenticate(request, user=user or self._user())

        stack = ExitStack()
        enterprise_filter = stack.enter_context(mock.patch("console.views.base.TenantEnterprise.objects.filter"))
        enterprise_filter.return_value.first.return_value = SimpleNamespace(enterprise_id=enterprise_id)
        stack.enter_context(mock.patch("console.views.base.enterprise_user_perm_repo.is_admin", return_value=is_admin))
        stack.enter_context(mock.patch("console.views.base.user_services.list_roles", return_value=[]))
        stack.enter_context(mock.patch("console.views.base.perms.list_enterprise_perm_codes_by_roles", return_value=[]))
        bootstrap = stack.enter_context(mock.patch("console.views.agent_kubernetes.region_api.bootstrap_agent_kubeconfig"))
        proxy = stack.enter_context(mock.patch("console.views.agent_kubernetes.region_api.proxy"))
        proxy.return_value = Response({"ok": True}, status=200)
        return request, stack, bootstrap, proxy

    def test_post_defaults_to_ops_profile_and_forwards_resolved_fields(self):
        request, stack, bootstrap, proxy = self._post({})
        bootstrap.return_value = (None, {
            "bean": {
                "region_name": "rainbond",
                "credential_profile": "ops",
                "service_account": "rainbond-agent",
                "context_id": "rainbond",
                "kubeconfig": "secret-kubeconfig",
            }
        })

        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(200, response.status_code)
        bootstrap.assert_called_once_with("eid", "rainbond", {
            "region_name": "rainbond",
            "context_id": "rainbond",
            "credential_profile": "ops",
            "service_account": "rainbond-agent",
        })
        agent_payload = json.loads(proxy.call_args.kwargs["requests_args"]["body"])
        self.assertEqual("ops", agent_payload["credential_profile"])
        self.assertEqual("rainbond-agent", agent_payload["service_account"])
        self.assertEqual("rainbond", agent_payload["context_id"])
        self.assertEqual("secret-kubeconfig", agent_payload["kubeconfig"])
        self.assertEqual(
            "/v2/platform/backend/plugins/rainbond-agent/api/v1/kubernetes/credentials/bootstrap",
            proxy.call_args.args[1],
        )
        self.assertEqual("rainbond", proxy.call_args.args[2])

    def test_post_readonly_uses_reader_identity_and_forwards_region_response(self):
        request, stack, bootstrap, proxy = self._post({"credential_profile": "readonly"})
        bootstrap.return_value = (None, {
            "bean": {
                "region_name": "rainbond",
                "credential_profile": "readonly",
                "service_account": "rainbond-agent-reader",
                "context_id": "region-context:readonly",
                "kubeconfig": "reader-kubeconfig",
            }
        })

        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(200, response.status_code)
        bootstrap.assert_called_once_with(
            "eid", "rainbond", {
                "credential_profile": "readonly",
                "region_name": "rainbond",
                "context_id": "rainbond:readonly",
                "service_account": "rainbond-agent-reader",
            })
        agent_payload = json.loads(proxy.call_args.kwargs["requests_args"]["body"])
        self.assertEqual("readonly", agent_payload["credential_profile"])
        self.assertEqual("rainbond-agent-reader", agent_payload["service_account"])
        self.assertEqual("region-context:readonly", agent_payload["context_id"])

    def test_post_rejects_readonly_with_non_reader_service_account(self):
        request, stack, bootstrap, proxy = self._post({
            "credential_profile": "readonly",
            "service_account": "rainbond-agent",
        })

        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(400, response.status_code)
        bootstrap.assert_not_called()
        proxy.assert_not_called()

    def test_post_rejects_readonly_with_non_readonly_context(self):
        request, stack, bootstrap, proxy = self._post({
            "credential_profile": "readonly",
            "context_id": "rainbond",
        })

        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(400, response.status_code)
        bootstrap.assert_not_called()
        proxy.assert_not_called()

    def test_post_accepts_explicit_readonly_context(self):
        request, stack, bootstrap, proxy = self._post({
            "credential_profile": "readonly",
            "context_id": "rainbond:readonly",
        })
        bootstrap.return_value = (None, {
            "bean": {
                "region_name": "rainbond",
                "credential_profile": "readonly",
                "service_account": "rainbond-agent-reader",
                "context_id": "rainbond:readonly",
                "kubeconfig": "reader-kubeconfig",
            }
        })

        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(200, response.status_code)
        bootstrap.assert_called_once_with(
            "eid", "rainbond", {
                "credential_profile": "readonly",
                "context_id": "rainbond:readonly",
                "region_name": "rainbond",
                "service_account": "rainbond-agent-reader",
            })
        proxy.assert_called_once()

    def test_post_rejects_unknown_credential_profile(self):
        request, stack, bootstrap, proxy = self._post({"credential_profile": "administrator"})

        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(400, response.status_code)
        bootstrap.assert_not_called()
        proxy.assert_not_called()

    def test_post_rejects_non_string_credential_profile(self):
        request, stack, bootstrap, proxy = self._post({"credential_profile": []})

        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(400, response.status_code)
        bootstrap.assert_not_called()
        proxy.assert_not_called()

    def test_post_keeps_non_admin_forbidden(self):
        request, stack, bootstrap, proxy = self._post({}, is_admin=False)

        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(403, response.status_code)
        bootstrap.assert_not_called()
        proxy.assert_not_called()

    def test_post_keeps_enterprise_ownership_forbidden(self):
        request, stack, bootstrap, proxy = self._post({}, user=self._user("other-eid"))

        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(403, response.status_code)
        bootstrap.assert_not_called()
        proxy.assert_not_called()


class AgentKubernetesEncryptionKeyViewTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.view = AgentKubernetesEncryptionKeyView.as_view()

    @staticmethod
    def _user(enterprise_id="eid"):
        return SimpleNamespace(
            user_id=1,
            nick_name="admin",
            enterprise_id=enterprise_id,
            is_authenticated=True,
        )

    def _request(self, method="get", data=None, *, is_admin=True, user=None):
        request_data = data or {}
        if method != "get":
            request_data = json.dumps(request_data)
        request = getattr(self.factory, method)(
            "/console/enterprise/eid/regions/rainbond/agent-kubernetes/encryption-key",
            data=request_data,
            content_type="application/json",
        )
        force_authenticate(request, user=user or self._user())
        stack = ExitStack()
        enterprise_filter = stack.enter_context(mock.patch("console.views.base.TenantEnterprise.objects.filter"))
        enterprise_filter.return_value.first.return_value = SimpleNamespace(enterprise_id="eid")
        stack.enter_context(mock.patch("console.views.base.enterprise_user_perm_repo.is_admin", return_value=is_admin))
        stack.enter_context(mock.patch("console.views.base.user_services.list_roles", return_value=[]))
        stack.enter_context(mock.patch("console.views.base.perms.list_enterprise_perm_codes_by_roles", return_value=[]))
        return request, stack

    def test_get_returns_persisted_non_sensitive_status(self):
        request, stack = self._request()
        expected = {
            "status": "configured",
            "configured": True,
            "key_source": "shared",
            "service_alias": "rainbond-agent-api",
        }
        status = stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.platform_plugin_service.get_agent_credential_encryption_key_status",
                return_value=expected,
            ))
        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(200, response.status_code)
        self.assertEqual(expected, response.data["data"]["bean"])
        status.assert_called_once_with("eid", "rainbond")

    def test_get_rejects_non_admin(self):
        request, stack = self._request(is_admin=False)
        status = stack.enter_context(
            mock.patch("console.views.agent_kubernetes.platform_plugin_service.get_agent_credential_encryption_key_status"))
        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(403, response.status_code)
        status.assert_not_called()

    def test_post_requires_explicit_confirmation(self):
        request, stack = self._request("post", {})
        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")
        self.assertEqual(400, response.status_code)
        self.assertEqual("credential_key_confirmation_required", response.data["msg"])

    def test_post_hot_installs_a_generated_key_without_restart(self):
        request, stack = self._request("post", {"confirm_create": True})
        stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.region_api.get_agent_plugin_encryption_status",
                return_value=(None, {
                    "data": {
                        "status": "missing"
                    }
                }),
            ))
        stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.platform_plugin_service.get_agent_credential_encryption_key_value",
                return_value=None,
            ))
        store = stack.enter_context(
            mock.patch("console.views.agent_kubernetes.platform_plugin_service.store_agent_credential_encryption_key"))
        proxy = stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.region_api.proxy",
                return_value=Response({"data": {
                    "status": "ready"
                }}, status=200),
            ))
        ensure = stack.enter_context(
            mock.patch("console.views.agent_kubernetes.platform_plugin_service.ensure_agent_credential_encryption_key"))
        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(200, response.status_code)
        store.assert_called_once()
        self.assertEqual("eid", store.call_args.args[0])
        self.assertEqual("rainbond", store.call_args.args[1])
        self.assertEqual(64, len(store.call_args.args[2]))
        payload = json.loads(proxy.call_args.kwargs["requests_args"]["body"])
        self.assertEqual(store.call_args.args[2], payload["key"])
        self.assertEqual(
            "/v2/platform/backend/plugins/rainbond-agent/api/v1/kubernetes/credentials/encryption/key",
            proxy.call_args.args[1],
        )
        ensure.assert_not_called()

    def test_post_reinstalls_the_persisted_key_after_restart(self):
        request, stack = self._request("post", {"confirm_create": True})
        stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.region_api.get_agent_plugin_encryption_status",
                return_value=(None, {
                    "data": {
                        "status": "recovery_required"
                    }
                }),
            ))
        stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.platform_plugin_service.get_agent_credential_encryption_key_value",
                return_value="persisted-key",
            ))
        proxy = stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.region_api.proxy",
                return_value=Response({"data": {
                    "status": "ready"
                }}, status=200),
            ))
        ensure = stack.enter_context(
            mock.patch("console.views.agent_kubernetes.platform_plugin_service.ensure_agent_credential_encryption_key"))
        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(200, response.status_code)
        payload = json.loads(proxy.call_args.kwargs["requests_args"]["body"])
        self.assertEqual("persisted-key", payload["key"])
        ensure.assert_not_called()

    def test_post_blocks_recovery_required_without_a_persisted_key(self):
        request, stack = self._request("post", {"confirm_create": True})
        stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.region_api.get_agent_plugin_encryption_status",
                return_value=(None, {
                    "data": {
                        "status": "recovery_required"
                    }
                }),
            ))
        stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.platform_plugin_service.get_agent_credential_encryption_key_value",
                return_value=None,
            ))
        proxy = stack.enter_context(mock.patch("console.views.agent_kubernetes.region_api.proxy"))
        ensure = stack.enter_context(
            mock.patch("console.views.agent_kubernetes.platform_plugin_service.ensure_agent_credential_encryption_key"))
        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(412, response.status_code)
        self.assertEqual("credential_key_recovery_required", response.data["msg"])
        proxy.assert_not_called()
        ensure.assert_not_called()

    def test_post_falls_back_to_restart_when_hot_install_fails(self):
        request, stack = self._request("post", {"confirm_create": True})
        stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.region_api.get_agent_plugin_encryption_status",
                return_value=(None, {
                    "data": {
                        "status": "missing"
                    }
                }),
            ))
        stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.platform_plugin_service.get_agent_credential_encryption_key_value",
                return_value=None,
            ))
        stack.enter_context(
            mock.patch("console.views.agent_kubernetes.platform_plugin_service.store_agent_credential_encryption_key"))
        stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.region_api.proxy",
                side_effect=RuntimeError("agent endpoint unavailable"),
            ))
        ensure = stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.platform_plugin_service.ensure_agent_credential_encryption_key",
                return_value={
                    "status": "generated",
                    "restart_requested": True
                },
            ))
        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(200, response.status_code)
        ensure.assert_called_once_with("eid", "rainbond", mock.ANY, {"status": "missing"})

    def test_post_returns_503_when_agent_status_is_unavailable(self):
        request, stack = self._request("post", {"confirm_create": True})
        stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.region_api.get_agent_plugin_encryption_status",
                side_effect=RuntimeError("connection failed"),
            ))
        ensure = stack.enter_context(
            mock.patch("console.views.agent_kubernetes.platform_plugin_service.ensure_agent_credential_encryption_key"))
        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(503, response.status_code)
        self.assertEqual("agent_encryption_status_unavailable", response.data["msg"])
        ensure.assert_not_called()


class AgentKubernetesEncryptionResetViewTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.view = AgentKubernetesEncryptionResetView.as_view()

    def _request(self, confirm=True):
        request = self.factory.post(
            "/console/enterprise/eid/regions/rainbond/agent-kubernetes/encryption/reset",
            data=json.dumps({"confirm_reset": confirm}),
            content_type="application/json",
        )
        force_authenticate(request,
                           user=SimpleNamespace(user_id=1, nick_name="admin", enterprise_id="eid", is_authenticated=True))
        stack = ExitStack()
        enterprise_filter = stack.enter_context(mock.patch("console.views.base.TenantEnterprise.objects.filter"))
        enterprise_filter.return_value.first.return_value = SimpleNamespace(enterprise_id="eid")
        stack.enter_context(mock.patch("console.views.base.enterprise_user_perm_repo.is_admin", return_value=True))
        stack.enter_context(mock.patch("console.views.base.user_services.list_roles", return_value=[]))
        stack.enter_context(mock.patch("console.views.base.perms.list_enterprise_perm_codes_by_roles", return_value=[]))
        return request, stack

    def test_reset_clears_data_then_hot_installs_a_new_key(self):
        request, stack = self._request()
        proxy = stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.region_api.proxy",
                side_effect=[Response({}, status=200),
                             Response({"data": {
                                 "status": "ready"
                             }}, status=200)],
            ))
        store = stack.enter_context(
            mock.patch("console.views.agent_kubernetes.platform_plugin_service.store_agent_credential_encryption_key"))
        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")

        self.assertEqual(200, response.status_code)
        self.assertEqual(2, proxy.call_count)
        self.assertIn("/credentials/encryption/reset", proxy.call_args_list[0].args[1])
        self.assertIn("/credentials/encryption/key", proxy.call_args_list[1].args[1])
        key = json.loads(proxy.call_args_list[1].kwargs["requests_args"]["body"])["key"]
        self.assertEqual(64, len(key))
        store.assert_called_once_with("eid", "rainbond", key, mock.ANY)

    def test_reset_requires_explicit_confirmation(self):
        request, stack = self._request(confirm=False)
        proxy = stack.enter_context(mock.patch("console.views.agent_kubernetes.region_api.proxy"))
        with stack:
            response = self.view(request, enterprise_id="eid", region_name="rainbond")
        self.assertEqual(400, response.status_code)
        proxy.assert_not_called()


class AgentKubernetesCrossClusterRoutingTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

    @staticmethod
    def _admin_user():
        return SimpleNamespace(
            user_id=1,
            nick_name="admin",
            enterprise_id="eid",
            is_authenticated=True,
        )

    def _enterprise_auth_stack(self):
        stack = ExitStack()
        enterprise_filter = stack.enter_context(mock.patch("console.views.base.TenantEnterprise.objects.filter"))
        enterprise_filter.return_value.first.return_value = SimpleNamespace(enterprise_id="eid")
        stack.enter_context(mock.patch("console.views.base.enterprise_user_perm_repo.is_admin", return_value=True))
        stack.enter_context(mock.patch("console.views.base.user_services.list_roles", return_value=[]))
        stack.enter_context(mock.patch("console.views.base.perms.list_enterprise_perm_codes_by_roles", return_value=[]))
        return stack

    def test_bootstrap_generates_kubeconfig_on_target_region_and_stores_on_agent_host_region(self):
        request = self.factory.post(
            "/console/enterprise/eid/regions/x86-cluster/agent-kubernetes/bootstrap",
            data=json.dumps({}),
            content_type="application/json",
        )
        force_authenticate(request, user=self._admin_user())
        stack = self._enterprise_auth_stack()
        bootstrap = stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.region_api.bootstrap_agent_kubeconfig",
                return_value=(None, {
                    "bean": {
                        "region_name": "x86-cluster",
                        "credential_profile": "ops",
                        "service_account": "rainbond-agent",
                        "context_id": "x86-cluster",
                        "kubeconfig": "x86-secret-kubeconfig",
                    }
                }),
            ))
        resolve = stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.platform_plugin_service.resolve_agent_plugin_region",
                return_value="rainbond",
            ))
        proxy = stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.region_api.proxy",
                return_value=Response({"ok": True}, status=200),
            ))

        with stack:
            response = AgentKubernetesBootstrapView.as_view()(request, enterprise_id="eid", region_name="x86-cluster")

        self.assertEqual(200, response.status_code)
        bootstrap.assert_called_once_with("eid", "x86-cluster", {
            "region_name": "x86-cluster",
            "context_id": "x86-cluster",
            "credential_profile": "ops",
            "service_account": "rainbond-agent",
        })
        resolve.assert_called_once_with("eid", "x86-cluster")
        self.assertEqual("rainbond", proxy.call_args.args[2])
        payload = json.loads(proxy.call_args.kwargs["requests_args"]["body"])
        self.assertEqual("x86-cluster", payload["region_name"])
        self.assertEqual("x86-secret-kubeconfig", payload["kubeconfig"])

    def test_encryption_key_get_routes_to_agent_host_region(self):
        request = self.factory.get("/console/enterprise/eid/regions/x86-cluster/agent-kubernetes/encryption-key")
        force_authenticate(request, user=self._admin_user())
        stack = self._enterprise_auth_stack()
        stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.platform_plugin_service.resolve_agent_plugin_region",
                return_value="rainbond",
            ))
        status = stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.platform_plugin_service.get_agent_credential_encryption_key_status",
                return_value={"status": "configured", "configured": True},
            ))

        with stack:
            response = AgentKubernetesEncryptionKeyView.as_view()(request, enterprise_id="eid", region_name="x86-cluster")

        self.assertEqual(200, response.status_code)
        status.assert_called_once_with("eid", "rainbond")

    def test_encryption_reset_routes_to_agent_host_region(self):
        request = self.factory.post(
            "/console/enterprise/eid/regions/x86-cluster/agent-kubernetes/encryption/reset",
            data=json.dumps({"confirm_reset": True}),
            content_type="application/json",
        )
        force_authenticate(request, user=self._admin_user())
        stack = self._enterprise_auth_stack()
        stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.platform_plugin_service.resolve_agent_plugin_region",
                return_value="rainbond",
            ))
        proxy = stack.enter_context(
            mock.patch(
                "console.views.agent_kubernetes.region_api.proxy",
                side_effect=[Response({}, status=200), Response({"data": {"status": "ready"}}, status=200)],
            ))
        store = stack.enter_context(
            mock.patch("console.views.agent_kubernetes.platform_plugin_service.store_agent_credential_encryption_key"))

        with stack:
            response = AgentKubernetesEncryptionResetView.as_view()(
                request, enterprise_id="eid", region_name="x86-cluster")

        self.assertEqual(200, response.status_code)
        self.assertEqual("rainbond", proxy.call_args_list[0].args[2])
        self.assertEqual("rainbond", proxy.call_args_list[1].args[2])
        store.assert_called_once_with("eid", "rainbond", mock.ANY, mock.ANY)
