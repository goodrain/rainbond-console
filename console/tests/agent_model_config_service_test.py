import json

from django.test import TestCase

from console.exception.main import ServiceHandleException
from console.models.main import ConsoleSysConfig
from console.services.agent_model_config_service import AgentModelConfigService


class AgentModelConfigServiceTest(TestCase):
    def test_admin_metadata_and_runtime_revisions(self):
        service = AgentModelConfigService("enterprise-fixture")
        created = service.save_provider({
            "provider": "custom",
            "display_name": "Fixture",
            "api_key": "fake-key-original",
            "profile": {"api": "openai-responses", "baseURL": "http://127.0.0.1:1234/v1",
                        "models": [{"id": "deployed-model"}]},
        })
        self.assertTrue(created["has_api_key"])
        self.assertNotIn("fake-key-original", json.dumps(created))
        provider_id = created["id"]
        with self.assertRaises(ServiceHandleException):
            service.save_provider({"expected_revision": 0}, provider_id)
        changed = service.save_provider({"expected_revision": 1, "api_key": "fake-key-replacement"}, provider_id)
        self.assertEqual(changed["revision"], 2)
        self.assertNotIn("default_selection", service.runtime())
        self.assertEqual(service.runtime(provider_id, 1)["api_key"], "fake-key-original")
        self.assertEqual(service.runtime(provider_id, 2)["api_key"], "fake-key-replacement")
        self.assertNotIn("fake-key", json.dumps(list(ConsoleSysConfig.objects.values_list("value", flat=True))))
        service.delete_provider(provider_id, 2)
        self.assertEqual(service.runtime()["providers"], [])
        self.assertEqual(service.runtime(provider_id, 1)["api_key"], "")

    def test_legacy_configuration_is_migrated_once_without_modifying_the_source(self):
        from console.services.agent_llm_config_service import AI_AGENT_LLM_CONFIG_KEY, agent_llm_config_service

        agent_llm_config_service.update_config({
            "openai_api_key": "fixture-only",
            "openai_base_url": "http://127.0.0.1:1234/v1",
            "openai_model": "legacy-model",
            "llm_provider": "openai-compatible",
            "llm_reasoning_effort": "high",
            "llm_thinking_enabled": False,
        })
        original = ConsoleSysConfig.objects.get(key=AI_AGENT_LLM_CONFIG_KEY).value
        service = AgentModelConfigService("enterprise-fixture")
        result = service.runtime()
        self.assertEqual(result["catalog_revision"], 1)
        self.assertEqual(result["providers"][0]["profile"]["models"][0]["id"], "legacy-model")
        self.assertEqual(result["providers"][0]["profile"]["baseURL"], "http://127.0.0.1:1234/v1")
        self.assertEqual(service.runtime(), result)
        self.assertEqual(ConsoleSysConfig.objects.get(key=AI_AGENT_LLM_CONFIG_KEY).value, original)

    def test_low_effort_and_legacy_key_removal(self):
        from console.services.agent_llm_config_service import agent_llm_config_service as legacy

        legacy.update_config({
            "openai_api_key": "fixture-only", "openai_model": "legacy-model",
            "openai_base_url": "http://127.0.0.1:1234/v1", "llm_provider": "deepseek",
            "llm_thinking_enabled": True, "llm_reasoning_effort": "low",
        })
        service = AgentModelConfigService("enterprise-fixture")
        before = service.runtime()
        self.assertEqual(before["providers"][0]["legacy_model"]["effort"], "low")
        legacy.clear_config()
        self.assertEqual(service.runtime()["providers"][0]["api_key"], "")
        self.assertEqual(service.runtime(before["providers"][0]["id"], 1)["api_key"], "")

    def test_provider_edits_are_validated_before_write(self):
        seen = []

        def validate(connection, selection):
            seen.append((connection["revision"], selection))
            if connection["profile"]["models"][0]["id"] == "invalid":
                raise ServiceHandleException("invalid_model_config", status_code=422)

        service = AgentModelConfigService("enterprise-fixture", validate_connection=validate)
        profile = {"api": "openai-completions", "baseURL": "http://127.0.0.1:1234/v1",
                   "models": [{"id": "one", "reasoningEfforts": {"low": "low"}}]}
        item = service.save_provider({"provider": "custom", "profile": profile, "api_key": "fixture"})
        with self.assertRaises(ServiceHandleException):
            service.save_provider({
                "expected_revision": 1,
                "profile": {**profile, "models": [{"id": "invalid"}]},
            }, item["id"])
        self.assertEqual(service.list_providers()[0]["revision"], 1)
        self.assertEqual(service.list_providers()[0]["profile"], profile)
        self.assertEqual(seen, [(1, None), (2, None)])

    def test_retired_default_does_not_block_model_edits_or_deletion(self):
        service = AgentModelConfigService("enterprise-fixture")
        profile = {"api": "openai-completions", "baseURL": "http://127.0.0.1:1234/v1",
                   "models": [{"id": "first"}, {"id": "second"}]}
        item = service.save_provider({"provider": "custom", "profile": profile, "api_key": "fixture"})
        row = ConsoleSysConfig.objects.get(key=service._key("state"))
        state = json.loads(row.value)
        state["default_selection"] = {"connection_id": item["id"], "model_id": "first"}
        state["default_revision"] = 1
        row.value = json.dumps(state)
        row.save(update_fields=["value"])

        changed = service.save_provider({
            "expected_revision": 1, "profile": {**profile, "models": [{"id": "second"}]},
        }, item["id"])
        self.assertEqual(changed["profile"]["models"], [{"id": "second"}])
        self.assertNotIn("default_selection", service.runtime())
        service.delete_provider(item["id"], 2)
        self.assertEqual(service.runtime()["providers"], [])

    def test_explicit_default_model_lifecycle_and_legacy_display_sync(self):
        from console.services.agent_llm_config_service import agent_llm_config_service as legacy

        legacy.update_config({
            "openai_api_key": "fixture-only", "openai_model": "legacy-model",
            "openai_base_url": "http://127.0.0.1:1234/v1", "llm_provider": "deepseek",
            "llm_thinking_enabled": True, "llm_reasoning_effort": "low",
        })
        service = AgentModelConfigService("enterprise-fixture")
        self.assertTrue(service.list_providers()[0]["has_api_key"])
        legacy.clear_config()
        self.assertFalse(service.list_providers()[0]["has_api_key"])

        profile = {"api": "openai-completions", "baseURL": "http://127.0.0.1:1234/v1",
                   "models": [{"id": "first"}, {"id": "second"}]}
        item = service.save_provider({"provider": "custom", "profile": profile, "api_key": "fixture"})
        updated = service.set_default({
            "expected_revision": 0,
            "selection": {"connection_id": item["id"], "model_id": "second"},
        })
        self.assertEqual(updated["revision"], 1)
        self.assertEqual(service.runtime()["default_selection"], {"connection_id": item["id"], "model_id": "second"})
        self.assertEqual(service.get_default()["selection"], {"connection_id": item["id"], "model_id": "second"})
        service.delete_provider(item["id"], 1)
        self.assertNotIn("default_selection", service.runtime())
        self.assertIsNone(service.get_default()["selection"])


class AgentModelInstallationContractTest(TestCase):
    def test_admin_write_validates_against_the_exact_installed_agent_name(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from rest_framework.test import APIRequestFactory, force_authenticate
        from console.views.agent_model_config import AgentModelProvidersView, region_api

        user = SimpleNamespace(user_id=7, nick_name="Fixture", enterprise_id="enterprise-fixture", is_authenticated=True)
        installation = "rainbond-agent-ARM64"
        request = APIRequestFactory().post(
            "/console/enterprise/enterprise-fixture/agent-model-providers",
            {"provider": "deepseek-official", "api_key": "local-fixture-key"},
            format="json", HTTP_X_REGION_NAME="region-fixture", HTTP_X_RAINBOND_AGENT_PLUGIN=installation,
        )
        force_authenticate(request, user=user)
        with patch("console.views.base.TenantEnterprise.objects.filter"), \
                patch("console.views.base.enterprise_user_perm_repo.is_admin", return_value=True), \
                patch("console.views.base.user_services.list_roles", return_value=[]), \
                patch("console.views.base.perms.list_enterprise_perm_codes_by_roles", return_value=[]), \
                patch.object(region_api, "list_plugins", return_value=({"status": 200}, {"list": [
                    {"name": "rainbond-agent"}, {"name": installation},
                ]})) as list_plugins, \
                patch.object(region_api, "_RegionInvokeApi__get_region_access_info_by_enterprise_id",
                             return_value=("http://127.0.0.1:8810", "")), \
                patch.object(region_api, "_request", return_value=(200, b'{"data":{"valid":true}}')) as forward:
            result = AgentModelProvidersView.as_view()(request, eid=user.enterprise_id)
        self.assertEqual(result.status_code, 200)
        list_plugins.assert_called_once_with(
            user.enterprise_id, "region-fixture", False, connect_timeout=2, timeout=3, retries=0)
        address, method = forward.call_args.args
        self.assertEqual(
            address,
            "http://127.0.0.1:8810/v2/platform/backend/plugins/rainbond-agent-ARM64/api/v1/model-config/validate")
        self.assertEqual(method, "POST")
        self.assertNotIn("local-fixture-key", forward.call_args.kwargs["body"])
        self.assertEqual(forward.call_args.kwargs["headers"]["X-Copilot-Enterprise-Id"], user.enterprise_id)

    def test_missing_header_resolves_unique_installed_agent_and_rejects_unknown_name(self):
        from unittest.mock import patch
        from console.views.agent_model_config import AgentModelAdminView, region_api

        with patch.object(region_api, "list_plugins", return_value=({"status": 200}, {"list": [
            {"name": "rainbond-agent-AMD64"},
        ]})):
            self.assertEqual(
                AgentModelAdminView.installed_agent_plugin("enterprise", "region", ""), "rainbond-agent-AMD64")
            with self.assertRaises(ServiceHandleException) as missing:
                AgentModelAdminView.installed_agent_plugin("enterprise", "region", "rainbond-agent-ARM64")
            self.assertEqual(missing.exception.status_code, 404)

    def test_empty_provider_list_returns_json_arrays_and_graceful_validation_degradation(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from rest_framework.test import APIRequestFactory, force_authenticate
        from console.views.agent_model_config import AgentModelDefaultView, AgentModelProvidersView, region_api

        user = SimpleNamespace(user_id=7, nick_name="Fixture", enterprise_id="enterprise-empty", is_authenticated=True)
        get_request = APIRequestFactory().get("/console/enterprise/enterprise-empty/agent-model-providers")
        force_authenticate(get_request, user=user)
        with patch("console.views.base.TenantEnterprise.objects.filter"), \
                patch("console.views.base.enterprise_user_perm_repo.is_admin", return_value=True), \
                patch("console.views.base.user_services.list_roles", return_value=[]), \
                patch("console.views.base.perms.list_enterprise_perm_codes_by_roles", return_value=[]):
            empty_res = AgentModelProvidersView.as_view()(get_request, eid=user.enterprise_id)
        self.assertEqual(empty_res.status_code, 200)
        self.assertEqual(empty_res.data["data"]["list"], [])
        self.assertEqual(empty_res.data["data"]["bean"]["providers"], [])
        self.assertIsNone(empty_res.data["data"]["bean"]["default_selection"])

        # Saving when agent validation endpoint is unreachable degrades gracefully to console static schema check.
        post_request = APIRequestFactory().post(
            "/console/enterprise/enterprise-empty/agent-model-providers",
            {"provider": "deepseek-official", "api_key": "local-fixture-key"},
            format="json", HTTP_X_REGION_NAME="region-fixture",
        )
        force_authenticate(post_request, user=user)
        with patch("console.views.base.TenantEnterprise.objects.filter"), \
                patch("console.views.base.enterprise_user_perm_repo.is_admin", return_value=True), \
                patch("console.views.base.user_services.list_roles", return_value=[]), \
                patch("console.views.base.perms.list_enterprise_perm_codes_by_roles", return_value=[]), \
                patch.object(region_api, "list_plugins", return_value=({"status": 200}, {"list": [{"name": "rainbond-agent"}]})), \
                patch.object(region_api, "validate_agent_model_config", side_effect=RuntimeError("pod restarting")):
            post_res = AgentModelProvidersView.as_view()(post_request, eid=user.enterprise_id)
        self.assertEqual(post_res.status_code, 200)
        created_id = post_res.data["data"]["bean"]["id"]

        put_default = APIRequestFactory().put(
            "/console/enterprise/enterprise-empty/agent-model-default",
            {"expected_revision": 0, "selection": {"connection_id": created_id, "model_id": "deepseek-flash"}},
            format="json",
        )
        force_authenticate(put_default, user=user)
        with patch("console.views.base.TenantEnterprise.objects.filter"), \
                patch("console.views.base.enterprise_user_perm_repo.is_admin", return_value=True), \
                patch("console.views.base.user_services.list_roles", return_value=[]), \
                patch("console.views.base.perms.list_enterprise_perm_codes_by_roles", return_value=[]):
            default_res = AgentModelDefaultView.as_view()(put_default, eid=user.enterprise_id)
        self.assertEqual(default_res.status_code, 200)
        self.assertEqual(default_res.data["data"]["bean"]["selection"]["model_id"], "deepseek-flash")
