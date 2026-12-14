# -*- coding: utf-8 -*-
"""Service-level unit tests for rainbond_get_app_topology and rainbond_manage_gateway_rules."""
import os
import sys
from types import ModuleType
from unittest.mock import patch

import django
from django.test import SimpleTestCase

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "openapi-client")))
sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")
django.setup()


def _load_dependencies():
    from console.exception.main import ServiceHandleException
    from console.services.mcp_query_service import mcp_query_service
    from console.services.rainskills_tool_audit_policy import classify_tool
    return mcp_query_service, ServiceHandleException, classify_tool


mcp_query_service, ServiceHandleException, classify_tool = _load_dependencies()


class _Obj(object):
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)

    def to_dict(self):
        return dict(self.__dict__)


def _team():
    return _Obj(tenant_name="team1", tenant_id="tid-1", enterprise_id="eid-1")


def _app():
    return _Obj(ID=7, group_name="demo-app", region_name="rainbond")


class WorkbenchMcpToolsTests(SimpleTestCase):

    def test_tools_are_registered_in_catalog_and_audit_policy(self):
        names = {tool["name"] for tool in mcp_query_service.list_tools()}
        self.assertIn("rainbond_get_app_topology", names)
        self.assertIn("rainbond_manage_gateway_rules", names)

        topo_policy = classify_tool("rainbond_get_app_topology")
        self.assertEqual(topo_policy.operation_class, "read")
        self.assertEqual(topo_policy.scope, "app")

        gw_read = classify_tool("rainbond_manage_gateway_rules", {"operation": "list_http"})
        self.assertEqual(gw_read.operation_class, "read")
        self.assertEqual(gw_read.scope, "app")

        gw_write = classify_tool("rainbond_manage_gateway_rules", {"operation": "delete_http"})
        self.assertEqual(gw_write.operation_class, "write")
        self.assertEqual(gw_write.scope, "app")

    def test_get_app_topology_normalizes_nodes_edges_and_gateway(self):
        graph = {
            "json_data": {
                "svc-ui": {
                    "service_id": "svc-ui",
                    "service_cname": "ui",
                    "service_alias": "gr_ui",
                    "cur_status": "running",
                    "status_cn": "运行中",
                    "is_internet": True,
                    "node_num": 2,
                    "component_memory": 512,
                },
                "svc-api": {
                    "service_id": "svc-api",
                    "service_cname": "api",
                    "service_alias": "gr_api",
                    "cur_status": "abnormal",
                    "status_cn": "异常",
                    "is_internet": False,
                    "node_num": 1,
                    "component_memory": 1024,
                },
            },
            "json_svg": {"svc-ui": ["svc-api"], "svc-api": []},
        }
        with patch.object(mcp_query_service, "_get_team_app_context", return_value=(_team(), _app())):
            with patch(
                "console.services.mcp_query_service.topological_service.get_group_topological_graph",
                return_value=graph,
            ):
                with patch(
                    "console.services.mcp_query_service.domain_service.get_component_access_infos",
                    return_value=["http://ui.rainbond.local"],
                ):
                    result = mcp_query_service.call_tool(
                        _Obj(nick_name="admin"),
                        "rainbond_get_app_topology",
                        {"team_name": "team1", "region_name": "rainbond", "app_id": 7},
                    )
        self.assertEqual(result["app_id"], 7)
        self.assertEqual(len(result["nodes"]), 2)
        self.assertEqual(result["edges"], [{"source": "svc-ui", "target": "svc-api"}])
        self.assertEqual(result["gateway_edges"], [{"source": "gateway", "target": "svc-ui"}])
        ui_node = next(n for n in result["nodes"] if n["service_id"] == "svc-ui")
        self.assertEqual(ui_node["access_infos"], ["http://ui.rainbond.local"])

    def test_manage_gateway_rules_summary_and_cross_app_delete_guard(self):
        services = [_Obj(service_id="svc-ui")]
        http_rule = _Obj(http_rule_id="hr-1", service_id="svc-ui", domain_name="demo.local", container_port=80)
        tcp_rule = _Obj(tcp_rule_id="tr-1", service_id="svc-ui", end_point="0.0.0.0:20001", container_port=6379)
        foreign_rule = _Obj(http_rule_id="hr-foreign", service_id="svc-other-app")

        with patch.object(mcp_query_service, "_get_team_app_context", return_value=(_team(), _app())):
            with patch("console.services.mcp_query_service.group_service.get_group_services", return_value=services):
                with patch("console.services.mcp_query_service.domain_service.get_http_rules_by_app_id", return_value=[http_rule]):
                    with patch("console.services.mcp_query_service.domain_service.get_tcp_rules_by_app_id", return_value=[tcp_rule]):
                        with patch("console.services.mcp_query_service.domain_service.get_certificate", return_value=([{"id": 1, "alias": "tls"}], 1)):
                            summary = mcp_query_service.call_tool(
                                _Obj(nick_name="admin"),
                                "rainbond_manage_gateway_rules",
                                {"team_name": "team1", "region_name": "rainbond", "app_id": 7, "operation": "summary"},
                            )
        self.assertEqual(summary["http_total"], 1)
        self.assertEqual(summary["tcp_total"], 1)
        self.assertEqual(summary["certificate_total"], 1)

        with patch.object(mcp_query_service, "_get_team_app_context", return_value=(_team(), _app())):
            with patch("console.services.mcp_query_service.group_service.get_group_services", return_value=services):
                with patch("console.services.mcp_query_service.domain_service.get_http_rule_by_id", return_value=foreign_rule):
                    with self.assertRaises(ServiceHandleException) as raised:
                        mcp_query_service.call_tool(
                            _Obj(nick_name="admin"),
                            "rainbond_manage_gateway_rules",
                            {
                                "team_name": "team1",
                                "region_name": "rainbond",
                                "app_id": 7,
                                "operation": "delete_http",
                                "http_rule_id": "hr-foreign",
                            },
                        )
        self.assertEqual(raised.exception.status_code, 404)
