"""Exercise the actual share methods without Django/database startup."""
import ast
import copy
from pathlib import Path
from typing import Any, Optional
import unittest


ROOT = Path(__file__).resolve().parents[2]


def share_service():
    tree = ast.parse((ROOT / "console/services/share_services.py").read_text())
    source = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ShareService")
    methods = {"normalize_platform_plugin_positions", "_build_platform_plugin_config",
               "_build_publish_template_from_snapshot"}
    selected = [n for n in source.body if isinstance(n, ast.FunctionDef) and n.name in methods]
    module = ast.Module(
        body=[ast.ClassDef(name="ShareService", bases=[], keywords=[], body=selected, decorator_list=[])],
        type_ignores=[],
    )
    env = {"Any": Any, "Optional": Optional, "copy": copy,
           "filter_vm_login_transfer_attributes": lambda rows: rows}
    exec(compile(ast.fix_missing_locations(module), str(ROOT / "console/services/share_services.py"), "exec"), env)
    cls = env["ShareService"]
    cls.PLATFORM_PLUGIN_NO_INJECT = "NoInject"
    cls._resolve_publish_template_version = staticmethod(lambda _: "v2")
    return cls()


class BasePluginShareMetadataTest(unittest.TestCase):
    def info(self, plugin="rainbond-enterprise-base", protocol=1):
        return {"is_platform_plugin": True, "plugin_id": plugin, "plugin_type": "JSInject",
                "frontend_component": "基础插件", "entry_path": "/static/main.js",
                "inject_position": ["Platform"], "cleanup_installation_protocol": protocol,
                "bundled_disk_cleanup": True}

    def test_snapshot_publish_retains_protocol_and_compatibility_annotation(self):
        service = share_service()
        snapshot = {"apps": [], "annotations": {"describe": "base"}}
        original = copy.deepcopy(snapshot)
        published = service._build_publish_template_from_snapshot(
            snapshot, "public-model", "基础功能扩展", "4.0.5", "KUBERNETES_NATIVE_SERVICE", self.info())
        plugin = published["platform_plugin"]
        self.assertIs(plugin["bundled_disk_cleanup"], True)
        self.assertEqual(plugin["cleanup_installation_protocol"], 1)
        self.assertEqual(published["annotations"]["rainbond.io/cleanup-installation-protocol"], "1")
        self.assertEqual(published["annotations"]["describe"], "base")
        self.assertEqual(snapshot, original)

    def test_architecture_specific_base_ids_keep_the_protocol(self):
        for plugin in ("rainbond-enterprise-base-AMD64", "rainbond-enterprise-base-ARM64"):
            with self.subTest(plugin=plugin):
                config = share_service()._build_platform_plugin_config(self.info(plugin))
                self.assertEqual(config["cleanup_installation_protocol"], 1)

    def test_snapshot_without_annotations_gets_a_protocol_marker(self):
        service = share_service()
        for snapshot in ({"apps": []}, {"apps": [], "annotations": None}):
            with self.subTest(snapshot=snapshot):
                published = service._build_publish_template_from_snapshot(
                    snapshot, "model", "基础功能扩展", "4.0.5", "RAINBOND", self.info())
                self.assertEqual(published["annotations"]["rainbond.io/cleanup-installation-protocol"], "1")

    def test_unsupported_or_spoofed_protocol_is_rejected(self):
        for plugin, protocol in (("other", 1), ("rainbond-enterprise-base", True),
                                 ("rainbond-enterprise-base", "1"), ("rainbond-enterprise-base", 2)):
            with self.subTest(plugin=plugin, protocol=protocol):
                with self.assertRaises(ValueError):
                    share_service()._build_platform_plugin_config(self.info(plugin, protocol))

    def test_unrelated_and_legacy_metadata_stays_unchanged(self):
        service = share_service()
        for plugin in ("other", "rainbond-enterprise-base"):
            info = self.info(plugin)
            info.pop("cleanup_installation_protocol")
            info.pop("bundled_disk_cleanup")
            config = service._build_platform_plugin_config(info)
            self.assertNotIn("cleanup_installation_protocol", config)
            self.assertNotIn("bundled_disk_cleanup", config)


if __name__ == "__main__":
    unittest.main()
