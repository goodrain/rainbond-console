"""Execute the actual service/view methods with isolated repository boundaries."""
import ast
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock

from console.utils import cnb_build


ROOT = Path(__file__).resolve().parents[1]


class ConfigurationError(Exception):
    def __init__(self, **kwargs):
        self.status_code = kwargs["status_code"]
        self.msg_show = kwargs["msg_show"]
        super().__init__(kwargs["msg_show"])


def production_methods(path, class_name, methods, scope):
    """Use real method bodies, without importing unrelated cloud SDKs or databases."""
    tree = ast.parse((ROOT / path).read_text())
    original = next(item for item in tree.body if isinstance(item, ast.ClassDef) and item.name == class_name)
    isolated = ast.ClassDef(name=class_name, bases=[], keywords=[], decorator_list=[], body=[
        item for item in original.body if isinstance(item, ast.FunctionDef) and item.name in methods])
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), isolated],
                        type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), str(ROOT / path), "exec"), scope)
    return scope[class_name]


# capability_id: rainbond-console.cnb-runtime.default-consistency
class CNBDefaultEntrypointTests(TestCase):
    def setUp(self):
        self.tenant = SimpleNamespace(tenant_id="team", tenant_name="team", enterprise_id="enterprise")
        self.service = SimpleNamespace(language="Node.js", service_id="component", build_strategy="cnb", arch="amd64",
                                       service_region="region", service_cname="component", service_alias="component")
        self.policy_calls = []
        self.current = "24.23.0"
        self.state = "verified"
        self.available = ["24.13.0", "24.23.0"]
        self.repo = mock.Mock()

        def policy(tenant, service, language=None):
            self.policy_calls.append(self.current)
            rows = [{"version": value, "build_strategy": "cnb", "show": True, "is_allowed": True,
                     "is_available": value in self.available, "first_choice": value == self.current,
                     "supported_architectures": ["amd64"],
                     "cnb_runtime": {"state": self.state, "identity": "a" * 64}}
                    for value in ["24.13.0", "24.23.0"]]
            return cnb_build.build_cnb_version_policy(language or service.language, rows, [], "amd64")

        service_class = production_methods("services/service_services.py", "BaseService", ["reconcile_cnb_build_envs"], {
            "reconcile_cnb_runtime_envs": cnb_build.reconcile_cnb_runtime_envs,
            "ServiceHandleException": ConfigurationError, "env_var_repo": self.repo})
        self.base = service_class()
        self.base._get_cnb_version_policy = policy

    def test_service_reloads_policy_and_persists_auto_before_build_snapshot(self):
        old = {"CNB_NODE_VERSION": "0.0.1", "CNB_RUNTIME_VERSION_SOURCE": "default"}
        new = self.base.reconcile_cnb_build_envs(self.tenant, self.service, old, persist=True)
        self.assertEqual(new["CNB_NODE_VERSION"], "24.23.0")
        self.repo.update_or_create_env_var.assert_any_call("team", "component", "CNB_NODE_VERSION", "24.23.0")
        self.current = "24.13.0"
        self.available = ["24.13.0"]
        rollback = self.base.reconcile_cnb_build_envs(self.tenant, self.service, new, persist=True)
        self.assertEqual(rollback["CNB_NODE_VERSION"], "24.13.0")
        self.assertEqual(self.policy_calls, ["24.23.0", "24.13.0"])
        self.assertEqual(rollback["CNB_RUNTIME_VERSION_SOURCE"], "default")

    # capability_id: console.cnb-build.static-runtime-independent
    def test_static_build_submission_does_not_persist_a_node_runtime(self):
        self.service.language = "static"
        envs = {"BUILD_TYPE": "cnb", "CNB_OUTPUT_DIR": "."}
        for default in ("", "24.23.0"):
            with self.subTest(default=default):
                self.current = default
                result = self.base.reconcile_cnb_build_envs(self.tenant, self.service, envs, persist=True)
                self.assertEqual(result, envs)
                self.repo.update_or_create_env_var.assert_not_called()

    def view(self):
        envs = {"CNB_NODE_VERSION": "24.13.0", "CNB_RUNTIME_VERSION_SOURCE": "default"}
        records = [SimpleNamespace(attr_name=key, attr_value=value, delete=mock.Mock()) for key, value in envs.items()]
        env_service = mock.Mock()
        env_service.get_service_build_envs.side_effect = [records, []]
        env_service.add_service_build_env_var.return_value = (200, "success", {})
        scope = {name: getattr(cnb_build, name) for name in dir(cnb_build) if not name.startswith("_")}
        scope.update({"env_var_service": env_service, "base_service": self.base, "service_repo": mock.Mock(),
                      "source_build_state_service": mock.Mock(), "operation_log_service": mock.Mock(),
                      "Operation": SimpleNamespace(CHANGE="change"), "json": __import__("json"),
                      "ServiceHandleException": ConfigurationError, "logger": mock.Mock(),
                      "general_message": lambda code, msg, text, **kwargs: {"code": code, **kwargs},
                      "Response": lambda body, **kwargs: SimpleNamespace(data=body)})
        scope["never_cache"] = lambda func: func
        view_class = production_methods("views/app_config/app_env.py", "AppBuildEnvView", ["get", "put"], scope)
        view = view_class()
        view.tenant, view.service = self.tenant, self.service
        view.user = SimpleNamespace(enterprise_id="enterprise")
        view.app = SimpleNamespace(ID="application")
        return view, env_service, records

    def test_reading_build_envs_does_not_write_reconciled_values(self):
        view, env_service, records = self.view()
        self.repo.reset_mock()
        self.current = "24.23.0"
        self.available = ["24.23.0"]
        result = view.get(SimpleNamespace(data={}))
        self.assertEqual(result.data["code"], 200)
        self.repo.update_or_create_env_var.assert_not_called()
        env_service.add_service_build_env_var.assert_not_called()
        self.assertTrue(all(not item.delete.called for item in records))

    def test_save_rechecks_before_deleting_and_persists_correct_actual_value(self):
        view, env_service, records = self.view()
        request = SimpleNamespace(data={"build_env_dict": {
            "CNB_NODE_VERSION": "24.13.0", "CNB_RUNTIME_VERSION_SOURCE": "default"}})
        result = view.put(request)
        self.assertEqual(result.data["code"], 200)
        writes = {call.args[4]: call.args[5] for call in env_service.add_service_build_env_var.call_args_list}
        self.assertEqual(writes["CNB_NODE_VERSION"], "24.13.0")
        self.assertEqual(writes["CNB_RUNTIME_VERSION_SOURCE"], "default")
        self.assertTrue(all(item.delete.call_count == 1 for item in records))

    def test_rollout_window_rejection_keeps_existing_configuration_intact(self):
        view, env_service, records = self.view()
        self.state = "updating"
        self.available = ["24.23.0"]
        with self.assertRaises(ConfigurationError) as error:
            view.put(SimpleNamespace(data={"build_env_dict": {
                "CNB_NODE_VERSION": "24.13.0", "CNB_RUNTIME_VERSION_SOURCE": "default"}}))
        self.assertEqual(error.exception.status_code, 409)
        self.assertTrue(all(not item.delete.called for item in records))
        env_service.add_service_build_env_var.assert_not_called()

    def test_reading_build_envs_degrades_gracefully_on_503_while_put_fails_fast(self):
        view, env_service, records = self.view()

        def unavailable(*args, **kwargs):
            raise ConfigurationError(status_code=503, msg="cnb build environment unavailable",
                                     msg_show="build environment is preparing")

        self.base._get_cnb_version_policy = unavailable
        result = view.get(SimpleNamespace(data={}))
        self.assertEqual(result.data["code"], 200)
        bean = result.data["bean"]
        self.assertEqual(bean["build_strategy"], "cnb")
        self.assertNotIn("cnb_version_policy", bean)
        self.assertEqual(bean["cnb_runtime"], {
            "state": "unavailable",
            "ready": False,
            "message": "build environment is preparing",
        })
        self.assertEqual(bean["cnb_warning"], "build environment is preparing")
        self.assertTrue(all(not item.delete.called for item in records))

        with self.assertRaises(ConfigurationError) as error:
            view.put(SimpleNamespace(data={"build_env_dict": {
                "CNB_NODE_VERSION": "24.13.0", "CNB_RUNTIME_VERSION_SOURCE": "default"}}))
        self.assertEqual(error.exception.status_code, 503)
        self.assertTrue(all(not item.delete.called for item in records))

    def test_code_check_reconcile_and_sync_replace_disabled_builder_default_with_allowed_version(self):
        import sys
        from types import ModuleType

        rows = [
            {"version": "20.20.1", "build_strategy": "cnb", "show": True, "is_allowed": True,
             "is_available": True, "first_choice": False, "supported_architectures": ["amd64"],
             "cnb_runtime": {"state": "verified", "identity": "a" * 64}},
            {"version": "20.20.2", "build_strategy": "cnb", "show": True, "is_allowed": True,
             "is_available": True, "first_choice": False, "supported_architectures": ["amd64"],
             "cnb_runtime": {"state": "verified", "identity": "a" * 64}},
            {"version": "24.23.0", "build_strategy": "cnb", "show": False, "is_allowed": False,
             "is_available": True, "first_choice": False, "supported_architectures": ["amd64"],
             "cnb_runtime": {"state": "verified", "identity": "a" * 64}},
        ]

        def disabled_default_policy(tenant, service, language=None):
            return cnb_build.build_cnb_version_policy(language or service.language, rows, [], "amd64")

        self.base._get_cnb_version_policy = disabled_default_policy
        service_services_mod = ModuleType("console.services.service_services")
        service_services_mod.base_service = self.base

        stale_build_runtimes = SimpleNamespace(attr_name="BUILD_RUNTIMES", attr_value="24.23.0", delete=mock.Mock())
        env_service = mock.Mock()
        env_service.get_service_build_envs.return_value = [stale_build_runtimes]

        scope = {
            "cnb_build_utils": cnb_build,
            "extract_cnb_envs_from_runtime_info": cnb_build.extract_cnb_envs_from_runtime_info,
            "supports_cnb_build_strategy": cnb_build.supports_cnb_build_strategy,
            "CNB_BUILD_ENV_NAMES": cnb_build.CNB_BUILD_ENV_NAMES,
            "PYTHON_SYNCED_ENV_NAMES": (),
            "env_var_service": env_service,
            "Optional": __import__("typing").Optional,
            "Any": __import__("typing").Any,
            "Tenants": object,
            "TenantServiceInfo": object,
        }
        check_cls = production_methods(
            "services/app_check_service.py",
            "AppCheckService",
            ["reconcile_service_check_runtime", "cleanup_cnb_build_envs", "sync_cnb_build_envs"],
            scope,
        )
        checker = check_cls()

        with mock.patch.dict(sys.modules, {"console.services.service_services": service_services_mod}):
            # 1. Check overlay updates both runtime_info and BUILD_RUNTIMES in place.
            check_data = {
                "service_info": [{
                    "language": "Node.js",
                    "runtime_info": {
                        "language": "Node.js",
                        "language_version": "24.23.0",
                        "version_source": "default",
                    },
                    "envs": [
                        {"name": "BUILD_RUNTIMES", "value": "24.23.0"},
                        {"name": "BUILD_NODE_VERSION_SOURCE", "value": "default"},
                    ],
                }]
            }
            checker.reconcile_service_check_runtime(self.tenant, self.service, check_data)
            info = check_data["service_info"][0]
            self.assertEqual(info["runtime_info"]["language_version"], "20.20.2")
            self.assertEqual(info["envs"][0]["value"], "20.20.2")

            # 2. Direct sync_cnb_build_envs (without prior overlay) also replaces stale BUILD_RUNTIMES
            #    and produces a buildable configuration.
            raw_info = {
                "language": "Node.js",
                "runtime_info": {
                    "language": "Node.js",
                    "language_version": "24.23.0",
                    "version_source": "default",
                },
                "envs": [{"name": "BUILD_RUNTIMES", "value": "24.23.0"}],
            }
            checker.sync_cnb_build_envs(self.tenant, self.service, raw_info)
            self.assertEqual(raw_info["runtime_info"]["language_version"], "20.20.2")
            self.assertEqual(raw_info["envs"][0]["value"], "20.20.2")
            stale_build_runtimes.delete.assert_called_once_with()
            written = {call.args[4]: call.args[5] for call in env_service.add_service_build_env_var.call_args_list}
            self.assertEqual(written["CNB_NODE_VERSION"], "20.20.2")
            self.assertEqual(written["BUILD_RUNTIMES"], "20.20.2")
            self.assertEqual(written["CNB_RUNTIME_VERSION_SOURCE"], "default")

            # 3. Clicking Build (validate=True) succeeds instead of failing with HTTP 409.
            built_envs = self.base.reconcile_cnb_build_envs(self.tenant, self.service, written, persist=True)
            self.assertEqual(built_envs["CNB_NODE_VERSION"], "20.20.2")

            # 4. Explicit project constraint (engines.node) is never overridden and still fails with 409 on Build.
            env_service.add_service_build_env_var.reset_mock()
            env_service.get_service_build_envs.return_value = []
            explicit_info = {
                "language": "Node.js",
                "runtime_info": {
                    "language": "Node.js",
                    "language_version": "24.23.0",
                    "version_source": "engines.node",
                },
                "envs": [{"name": "BUILD_RUNTIMES", "value": "24.23.0"}],
            }
            checker.reconcile_service_check_runtime(self.tenant, self.service, {"service_info": [explicit_info]})
            checker.sync_cnb_build_envs(self.tenant, self.service, explicit_info)
            self.assertEqual(explicit_info["runtime_info"]["language_version"], "24.23.0")
            explicit_written = {call.args[4]: call.args[5] for call in env_service.add_service_build_env_var.call_args_list}
            self.assertEqual(explicit_written["CNB_NODE_VERSION"], "24.23.0")
            with self.assertRaises(ConfigurationError) as error:
                self.base.reconcile_cnb_build_envs(self.tenant, self.service, explicit_written, persist=True)
            self.assertEqual(error.exception.status_code, 409)

    def test_put_strips_cnb_runtime_and_warning_metadata_without_persisting(self):
        # 1. CNB component save strips response-only metadata keys before writing build env vars.
        view, env_service, _ = self.view()
        self.repo.reset_mock()
        result = view.put(SimpleNamespace(data={"build_env_dict": {
            "CNB_NODE_VERSION": "24.13.0",
            "CNB_RUNTIME_VERSION_SOURCE": "default",
            "build_strategy": "cnb",
            "cnb_version_policy": {"nodejs": {"node": {"visible_versions": ["24.13.0"]}}},
            "cnb_runtime": {"state": "unavailable", "ready": False, "message": "build environment is preparing"},
            "cnb_warning": "build environment is preparing",
        }}))
        self.assertEqual(result.data["code"], 200)
        writes = {call.args[4]: call.args[5] for call in env_service.add_service_build_env_var.call_args_list}
        self.assertEqual(writes, {
            "CNB_NODE_VERSION": "24.13.0",
            "CNB_RUNTIME_VERSION_SOURCE": "default",
        })
        for meta_key in ("build_strategy", "cnb_version_policy", "cnb_runtime", "cnb_warning"):
            self.assertNotIn(meta_key, writes)
        self.repo.update_or_create_env_var.assert_not_called()

        # 2. Slug component save strips response-only metadata keys and never writes them as env vars.
        self.service.language = "Java-maven"
        self.service.build_strategy = "slug"
        slug_records = [SimpleNamespace(attr_name="BUILD_NO_CACHE", attr_value="true", delete=mock.Mock())]
        view, env_service, _ = self.view()
        env_service.get_service_build_envs.side_effect = [slug_records, []]
        result = view.put(SimpleNamespace(data={"build_env_dict": {
            "BUILD_NO_CACHE": "true",
            "cnb_runtime": {"state": "unavailable", "ready": False, "message": "build environment is preparing"},
            "cnb_warning": "build environment is preparing",
        }}))
        self.assertEqual(result.data["code"], 200)
        slug_writes = {call.args[4]: call.args[5] for call in env_service.add_service_build_env_var.call_args_list}
        self.assertEqual(slug_writes, {"BUILD_NO_CACHE": "true"})

        # 3. Payload containing only metadata keys does not trigger add_service_build_env_var.
        view, env_service, _ = self.view()
        env_service.get_service_build_envs.side_effect = [slug_records, []]
        result = view.put(SimpleNamespace(data={"build_env_dict": {
            "cnb_runtime": {"state": "unavailable", "ready": False, "message": "build environment is preparing"},
            "cnb_warning": "build environment is preparing",
        }}))
        self.assertEqual(result.data["code"], 200)
        env_service.add_service_build_env_var.assert_not_called()

    def test_change_lang_and_package_tool_strips_cnb_runtime_and_warning_metadata(self):
        env_var_repo = mock.Mock()
        env_var_repo.get_build_envs.return_value = {}
        service_repo = mock.Mock()
        scope = {name: getattr(cnb_build, name) for name in dir(cnb_build) if not name.startswith("_")}
        scope.update({
            "Optional": __import__("typing").Optional,
            "Tuple": __import__("typing").Tuple,
            "Tenants": object,
            "TenantServiceInfo": object,
            "env_var_repo": env_var_repo,
            "base_service": self.base,
            "service_repo": service_repo,
            "source_build_state_service": mock.Mock(),
            "logger": mock.Mock(),
        })
        manager_cls = production_methods(
            "services/app_actions/app_manage.py",
            "AppManageService",
            ["change_lang_and_package_tool"],
            scope,
        )
        manager = manager_cls()
        code, msg = manager.change_lang_and_package_tool(
            self.tenant,
            self.service,
            "Node.js",
            "pnpm",
            "dist",
            build_strategy="cnb",
            build_env_dict={
                "CNB_NODE_VERSION": "24.13.0",
                "CNB_RUNTIME_VERSION_SOURCE": "default",
                "build_strategy": "cnb",
                "cnb_version_policy": {"nodejs": {}},
                "cnb_runtime": {"state": "unavailable", "ready": False, "message": "build environment is preparing"},
                "cnb_warning": "build environment is preparing",
            },
        )
        self.assertEqual((code, msg), (200, "success"))
        written_keys = {call.args[2] for call in env_var_repo.update_or_create_env_var.call_args_list}
        self.assertIn("CNB_NODE_VERSION", written_keys)
        for meta_key in ("build_strategy", "cnb_version_policy", "cnb_runtime", "cnb_warning"):
            self.assertNotIn(meta_key, written_keys)

    def test_sanitize_build_env_dict_strips_response_metadata_for_all_languages(self):
        payload = {
            "BUILD_NO_CACHE": "true",
            "build_strategy": "cnb",
            "cnb_version_policy": {"nodejs": {}},
            "cnb_runtime": {"state": "unavailable", "ready": False, "message": "preparing"},
            "cnb_warning": "preparing",
        }
        for language in ("Node.js", "static", "Python", "Java-maven", "Ruby"):
            with self.subTest(language=language):
                sanitized = cnb_build.sanitize_build_env_dict_for_language(payload, language)
                self.assertEqual(sanitized, {"BUILD_NO_CACHE": "true"})
