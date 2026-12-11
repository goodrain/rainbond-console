# -*- coding: utf-8 -*-
import json
import sys
import types
import unittest
from unittest.mock import MagicMock


def _ensure_stub_exception():
    if "console.exception.main" not in sys.modules:
        exc_pkg = types.ModuleType("console.exception")
        exc_mod = types.ModuleType("console.exception.main")

        class ServiceHandleException(Exception):
            def __init__(self, msg="", msg_show="", status_code=400, error_code=None, details=None):
                super().__init__(msg)
                self.msg = msg
                self.msg_show = msg_show
                self.status_code = status_code
                self.error_code = error_code or status_code
                self.details = details

        exc_mod.ServiceHandleException = ServiceHandleException
        sys.modules["console.exception"] = exc_pkg
        sys.modules["console.exception.main"] = exc_mod


_ensure_stub_exception()

from console.services.mcp_platform_capability_tools import MCPPlatformCapabilityTools  # noqa: E402
from console.services.mcp_result_text import COMPACT_MAX_CHARS, render_result_text  # noqa: E402


class MCPPlatformCapabilityToolsTest(unittest.TestCase):
    def setUp(self):
        self.tools = MCPPlatformCapabilityTools()

    def test_list_tools_exposes_six_capability_tools(self):
        names = [t["name"] for t in self.tools.list_tools()]
        self.assertEqual(
            set(names),
            {
                "rainbond_list_kubeblocks_engines",
                "rainbond_create_kubeblocks_cluster",
                "rainbond_get_kubeblocks_connection",
                "rainbond_delete_kubeblocks_cluster",
                "rainbond_get_cnb_build_capabilities",
                "rainbond_validate_app_topology_plan",
            },
        )

    def test_validate_app_topology_plan_happy_path_orders_providers_first(self):
        result = self.tools.validate_app_topology_plan({
            "components": [
                {
                    "name": "web",
                    "k8s_component_name": "order-web",
                    "source_kind": "source",
                    "ports": [{"port": 80, "protocol": "http"}],
                    "depends_on": ["api"],
                },
                {
                    "name": "api",
                    "k8s_component_name": "order-api",
                    "source_kind": "source",
                    "ports": [{"port": 3000, "protocol": "http"}],
                    "depends_on": ["postgres", "redis"],
                },
                {
                    "name": "postgres",
                    "k8s_component_name": "order-postgres",
                    "source_kind": "kubeblocks",
                    "ports": [{"port": 5432, "protocol": "tcp"}],
                },
                {
                    "name": "redis",
                    "k8s_component_name": "order-redis",
                    "source_kind": "kubeblocks",
                    "ports": [{"port": 6379, "protocol": "tcp"}],
                },
            ]
        })
        self.assertTrue(result["valid"])
        self.assertEqual(result["errors"], [])
        order = result["recommended_execution_order"]
        self.assertLess(order.index("postgres"), order.index("api"))
        self.assertLess(order.index("redis"), order.index("api"))
        self.assertLess(order.index("api"), order.index("web"))

    def test_validate_app_topology_plan_flags_stream_and_db_image_and_cycles(self):
        result = self.tools.validate_app_topology_plan({
            "components": [
                {
                    "name": "redis",
                    "k8s_component_name": "Bad_Name",
                    "source_kind": "image",
                    "image": "redis:7-alpine",
                    "ports": [{"port": 6379, "protocol": "stream"}],
                    "depends_on": ["api"],
                },
                {
                    "name": "api",
                    "source_kind": "source",
                    "ports": [{"port": 3000, "protocol": "bogus"}],
                    "depends_on": ["redis"],
                },
            ]
        })
        self.assertFalse(result["valid"])
        err_codes = {e["code"] for e in result["errors"]}
        warn_codes = {w["code"] for w in result["warnings"]}
        self.assertIn("E_INVALID_K8S_NAME", err_codes)
        self.assertIn("E_INVALID_PORT_PROTOCOL", err_codes)
        self.assertIn("E_DEPENDENCY_CYCLE", err_codes)
        self.assertIn("W_LEGACY_STREAM_PROTOCOL", warn_codes)
        self.assertIn("W_PREFER_KUBEBLOCKS", warn_codes)
        self.assertIn("W_MISSING_DB_STORAGE", warn_codes)

    def test_render_result_text_compact_strips_noise_and_caps_budget(self):
        payload = {
            "items": [
                {
                    "service_id": f"svc-{i}",
                    "status": "running",
                    "create_time": "2026-01-01",
                    "update_time": "2026-01-02",
                    "tenant_id": "t-1",
                    "logo": "x" * 200,
                    "detail": "y" * 500,
                }
                for i in range(30)
            ]
        }
        compact_text = render_result_text(payload, detail_level="compact")
        self.assertLessEqual(len(compact_text), COMPACT_MAX_CHARS + 500)
        parsed = json.loads(compact_text)
        self.assertNotIn("create_time", parsed["items"][0])
        self.assertNotIn("tenant_id", parsed["items"][0])
        self.assertEqual(parsed["items"][0]["status"], "running")

    def test_get_kubeblocks_connection_redacts_secrets(self):
        fake_kb = MagicMock()
        fake_kb.get_cluster_detail.return_value = {
            "connection_info": {
                "host": "pg-cluster.ns.svc",
                "port": 5432,
                "username": "postgres",
                "password": "super-secret-password",
                "root_token": "tok-123",
            }
        }
        fake_kb.get_kubeblocks_service_status.return_value = {"status": "running"}
        fake_mod = types.ModuleType("console.services.kubeblocks_service")
        fake_mod.kubeblocks_service = fake_kb
        sys.modules["console.services.kubeblocks_service"] = fake_mod

        fake_service = MagicMock(service_id="svc-pg", service_cname="postgres")
        fake_host = MagicMock()
        fake_host._get_team_app_service_context.return_value = (MagicMock(), MagicMock(), fake_service)

        res = self.tools.get_kubeblocks_connection(
            MagicMock(),
            {"team_name": "default", "region_name": "rainbond", "app_id": 1, "service_id": "svc-pg"},
            host_service=fake_host,
        )
        self.assertEqual(res["connection"]["host"], "pg-cluster.ns.svc")
        self.assertEqual(res["connection"]["password"], "[REDACTED]")
        self.assertEqual(res["connection"]["root_token"], "[REDACTED]")
        self.assertIn("password", res["redacted_secret_keys"])


if __name__ == "__main__":
    unittest.main()
