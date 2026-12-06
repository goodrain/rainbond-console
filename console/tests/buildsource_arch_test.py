# capability_id: console.build-source.empty-architectures
import ast
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest import TestCase, mock

from www.utils.return_message import general_message


SOURCE_PATH = Path(__file__).resolve().parents[1] / "views" / "app_overview.py"


class BuildSourceArchTests(TestCase):
    def setUp(self):
        tree = ast.parse(SOURCE_PATH.read_text(encoding="utf-8"))
        view_class = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "BuildSourceinfo")
        method = next(node for node in view_class.body if isinstance(node, ast.FunctionDef) and node.name == "get")
        method.decorator_list = []
        self.base_service = mock.Mock()
        self.base_service.get_build_infos.side_effect = lambda *args: {
            "component-1": {"server_type": "git", "git_url": "https://example.invalid/app.git"}
        }
        service_module = ModuleType("console.services.service_services")
        service_module.base_service = self.base_service
        self.region_api = mock.Mock()
        scope = {
            "Any": Any,
            "Request": object,
            "Response": lambda data, status: SimpleNamespace(data=data, status_code=status),
            "region_api": self.region_api,
            "general_message": general_message,
            "summarize_build_env": mock.Mock(return_value={}),
        }
        module = ast.Module(body=[method], type_ignores=[])
        exec(compile(ast.fix_missing_locations(module), str(SOURCE_PATH), "exec"), scope)
        self.get_build_source = scope["get"]
        self.view = SimpleNamespace(
            service=SimpleNamespace(service_id="component-1", language="Python", build_strategy="cnb"),
            tenant=SimpleNamespace(tenant_id="team-1"),
            region_name="region-1",
        )
        patcher = mock.patch.dict("sys.modules", {"console.services.service_services": service_module})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_empty_architectures_preserve_build_source_details(self):
        for body in (None, {}, {"list": None}, {"list": []}):
            with self.subTest(body=body):
                self.region_api.get_cluster_nodes_arch.return_value = (200, body)

                response = self.get_build_source(self.view, SimpleNamespace())

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data["data"]["bean"]["arch"], [])
                self.assertEqual(response.data["data"]["bean"]["git_url"], "https://example.invalid/app.git")

    def test_supported_architectures_are_deduplicated(self):
        self.region_api.get_cluster_nodes_arch.return_value = (200, {"list": ["arm64", "amd64", "arm64"]})

        response = self.get_build_source(self.view, SimpleNamespace())

        self.assertEqual(response.status_code, 200)
        self.assertCountEqual(response.data["data"]["bean"]["arch"], ["amd64", "arm64"])
        self.region_api.get_cluster_nodes_arch.assert_called_once_with("region-1")
        self.base_service.get_build_infos.assert_called_once_with(self.view.tenant, ["component-1"])

    def test_region_errors_propagate(self):
        self.region_api.get_cluster_nodes_arch.side_effect = RuntimeError("region unavailable")

        with self.assertRaisesRegex(RuntimeError, "region unavailable"):
            self.get_build_source(self.view, SimpleNamespace())
