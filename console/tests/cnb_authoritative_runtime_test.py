"""Console consumes the API inventory without inventing CNB image or version data."""
import logging
import sys
from types import ModuleType, SimpleNamespace
from unittest import TestCase, mock

from cnb_default_entrypoints_test import ConfigurationError, production_methods
from console.utils import cnb_build


# capability_id: console.cnb-build.api-authority
class CNBAPIAuthorityTests(TestCase):
    def setUp(self):
        self.images = {
            "builder": "registry.example:5000/team/ubuntu-noble-builder:0.0.80@sha256:" + "a" * 64,
            "run": "registry.example:5000/team/ubuntu-noble-run:0.0.72@sha256:" + "b" * 64
        }
        self.tenant = SimpleNamespace(enterprise_id="enterprise")
        self.service = SimpleNamespace(language="Python", service_region="region", arch="amd64")
        self.loader = mock.Mock()
        module = ModuleType("console.services.region_lang_version")
        module.region_lang_version = SimpleNamespace(show_long_version=self.loader)
        self.modules = mock.patch.dict(sys.modules, {"console.services.region_lang_version": module})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        cls = production_methods(
            "services/service_services.py", "BaseService", ["_get_cnb_version_policy"], {
                "get_cnb_policy_definition": cnb_build.get_cnb_policy_definition,
                "build_cnb_version_policy": cnb_build.build_cnb_version_policy,
                "ServiceHandleException": ConfigurationError,
                "logger": logging.getLogger(__name__)
            })
        self.base = cls()

    def policy(self, state="verified"):
        return cnb_build.build_cnb_version_policy("Python", [{
            "version": "3.14.2",
            "build_strategy": "cnb",
            "show": True,
            "is_allowed": True,
            "is_available": True,
            "first_choice": True,
            "supported_architectures": ["amd64"],
            "cnb_runtime": {
                "state": state,
                "identity": "c" * 64,
                "images": self.images
            }
        }], [], "amd64")

    def test_region_not_ready_is_a_fast_failure_instead_of_an_empty_policy(self):
        self.loader.side_effect = RuntimeError("registry transport details")
        with self.assertRaises(ConfigurationError) as failure:
            self.base._get_cnb_version_policy(self.tenant, self.service)
        self.assertEqual(failure.exception.status_code, 503)
        self.assertNotIn("transport", str(failure.exception))
        self.loader.assert_called_once_with("enterprise", "region", "python", "cnb", architecture="amd64")

    def test_api_preparation_failure_reason_reaches_page_without_transport_metadata(self):
        error = RuntimeError("opaque URL and transport details")
        error.status = 503
        error.body = {"msg": "unsupported CNB Builder: capability Labels are absent"}
        self.loader.side_effect = error
        with self.assertRaises(ConfigurationError) as failure:
            self.base._get_cnb_version_policy(self.tenant, self.service)
        self.assertEqual(str(failure.exception), error.body["msg"])

    def test_ready_policy_retains_selected_image_evidence_for_build_source_display(self):
        policy = self.policy()
        self.assertEqual(policy["python"]["cpython"]["images"], self.images)
        summary = cnb_build.summarize_build_env("Python", "cnb", {}, policy)
        self.assertEqual(summary["builder_image"], self.images["builder"])
        php_policy = cnb_build.build_cnb_version_policy("PHP", [{
            "lang": "php",
            "version": "8.3",
            "build_strategy": "cnb",
            "show": True,
            "is_allowed": True,
            "is_available": True,
            "first_choice": True,
            "supported_architectures": ["amd64", "arm64"],
            "cnb_runtime": {
                "state": "verified",
                "identity": "c" * 64,
                "images": self.images
            }
        }], [], "arm64")
        self.assertEqual(php_policy["php"]["php"]["images"], self.images)
        self.assertEqual(php_policy["php"]["php"]["visible_versions"], ["8.3"])
        self.assertEqual(cnb_build.summarize_build_env("PHP", "cnb", {}, php_policy)["builder_image"], self.images["builder"])

    def test_summary_never_invents_images_without_ready_api_evidence(self):
        for language in ("Python", "PHP", "Node.js"):
            with self.subTest(language=language):
                self.assertEqual(cnb_build.summarize_build_env(language, "cnb", {})["builder_image"], "")
        self.assertEqual(cnb_build.summarize_build_env("Python", "cnb", {}, self.policy("updating"))["builder_image"], "")

    def test_explicit_version_requires_ready_inventory_and_must_be_available(self):
        envs = {"BP_CPYTHON_VERSION": "3.14", "CNB_RUNTIME_VERSION_SOURCE": "user"}
        for policy in ({}, self.policy("updating")):
            with self.subTest(policy=policy):
                with self.assertRaisesRegex(ValueError, "构建环境"):
                    cnb_build.reconcile_cnb_runtime_envs("Python", envs, policy)
        with self.assertRaisesRegex(ValueError, "不支持|不存在|不可用"):
            cnb_build.reconcile_cnb_runtime_envs("Python", {"BP_CPYTHON_VERSION": "2.7"}, self.policy())
        self.assertEqual(cnb_build.reconcile_cnb_runtime_envs("Python", envs, self.policy()), envs)

    # capability_id: console.cnb-build.architecture-transport
    def test_region_language_helper_passes_target_architecture_to_existing_endpoint(self):
        api = mock.Mock()
        cls = production_methods("services/region_lang_version.py", "RegionLongVersion", ["show_long_version"], {
            "region_api": api,
            "_normalize_long_version_response": lambda value: value
        })
        cls().show_long_version("enterprise", "region", "python", "cnb", architecture="arm64")
        api.get_lang_version.assert_called_once_with("enterprise", "region", "python", "", "cnb", architecture="arm64")

    def test_region_http_client_encodes_optional_architecture(self):
        from urllib.parse import urlencode
        cls = production_methods("../www/apiclient/regionapi.py", "RegionInvokeApi", ["get_lang_version"],
                                 {"urlencode": urlencode})
        api = cls()
        api.get_enterprise_region_info = mock.Mock(
            return_value=SimpleNamespace(url="https://region.example", region_name="region"))
        api.default_headers = {}
        api._get = mock.Mock(return_value=(None, {"list": []}))
        api.get_lang_version("enterprise", "region", "php", "", "cnb", architecture="arm64")
        api._get.assert_called_once_with(
            "https://region.example/v2/cluster/langVersion?language=php&show=&build_strategy=cnb&architecture=arm64", {},
            region="region")

    def test_static_build_still_requires_ready_builder_environment(self):
        with self.assertRaisesRegex(ValueError, "构建环境"):
            cnb_build.reconcile_cnb_runtime_envs("static", {"CNB_OUTPUT_DIR": "."}, {})
