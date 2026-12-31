# -*- coding: utf-8 -*-
import collections
from contextlib import ExitStack
import os
import sys
from types import ModuleType
from unittest import TestCase
from unittest.mock import Mock, patch

for attr in ("Mapping", "MutableMapping", "Sequence", "Iterable", "Iterator"):
    if not hasattr(collections, attr):
        setattr(collections, attr, getattr(collections.abc, attr))

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "openapi-client")))
sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")


def _load_test_dependencies():
    """Keep the existing post-Django-setup import order and module bindings."""
    import django

    django.setup()

    from console.services import app_check_service as app_check_service_module
    from console.services.app_check_service import AppCheckService
    return (
        django,
        app_check_service_module,
        AppCheckService,
    )


django, app_check_service_module, AppCheckService = _load_test_dependencies()


class DummyTenant(object):
    tenant_id = "team-1"
    tenant_name = "team-a"
    enterprise_id = "eid-1"
    namespace = "team-a"


class DummyService(object):
    def __init__(self, build_strategy=""):
        self.service_cname = "demo"
        self.language = ""
        self.build_strategy = build_strategy
        self.min_memory = 0
        self.min_cpu = 0
        self.extend_method = "stateless_multiple"
        self.cmd = ""
        self.image = ""
        self.version = ""
        self.service_source = "source_code"
        self.server_type = "git"
        self.code_from = "git"
        self.oauth_service_id = ""
        self.service_region = "region-a"
        self.code_version = "main"
        self.git_url = "https://example.com/demo.git"
        self.tenant_id = "team-1"
        self.service_id = "service-1"
        self.service_alias = "demo"
        self.k8s_component_name = ""
        self.create_status = "complete"

    def save(self):
        return None

    def to_dict(self):
        return {}


class AppCheckServiceBuildStrategyTests(TestCase):
    def setUp(self):
        self.service_helper = AppCheckService()
        self.tenant = DummyTenant()

    def patch_side_effects(self, patch_save_env=True):
        stack = ExitStack()
        service_patches = {
            "_AppCheckService__save_compile_env": lambda *args, **kwargs: None,
            "_AppCheckService__save_port": lambda *args, **kwargs: None,
            "_AppCheckService__save_volume": lambda *args, **kwargs: None,
            "sync_cnb_build_envs": lambda *args, **kwargs: None,
        }
        if patch_save_env:
            service_patches["_AppCheckService__save_env"] = lambda *args, **kwargs: None
        stack.enter_context(patch.multiple(self.service_helper, **service_patches))
        stack.enter_context(
            patch.object(app_check_service_module, "source_build_state_service",
                         Mock(
                             build_snapshot=Mock(return_value={}),
                             save_detected_defaults=Mock(),
                             save_user_snapshot=Mock(),
                         )))
        return stack

    # capability_id: console.component-check.duplicate-port-noise
    def test_update_service_check_info_logs_duplicate_detected_port_as_info(self):
        service = DummyService()
        data = {
            "check_status": "success",
            "service_info": [{
                "language": "Java-maven"
            }],
        }

        with patch.object(self.service_helper, "upgrade_service_env_info"), \
                patch.object(
                    self.service_helper,
                    "add_service_check_port",
                    side_effect=app_check_service_module.ErrComponentPortExists,
                ), patch.object(
                    app_check_service_module,
                    "source_build_state_service",
                    Mock(
                        build_snapshot=Mock(return_value={}),
                        save_detected_defaults=Mock(),
                        save_user_snapshot=Mock(),
                    ),
                ), patch.object(
                    app_check_service_module.compile_env_service,
                    "get_service_default_env_by_language",
                    return_value={},
                ), patch.object(app_check_service_module.logger, "info") as info_log, \
                patch.object(app_check_service_module.logger, "error") as error_log:
            self.service_helper.update_service_check_info(self.tenant, service, data)

        info_log.assert_called_once_with("skip duplicate component port while applying source check result")
        error_log.assert_not_called()

    def test_save_service_info_defaults_supported_language_to_cnb(self):
        service = DummyService()

        with self.patch_side_effects():
            self.service_helper.save_service_info(self.tenant, service, {
                "language": "Java-maven",
                "memory": 256,
            })

        self.assertEqual(service.build_strategy, "cnb")
        self.assertEqual(service.language, "Java-maven")

    def test_save_service_info_prefers_non_dockerfile_language_for_composite_detection(self):
        service = DummyService()

        with self.patch_side_effects():
            self.service_helper.save_service_info(self.tenant, service, {
                "language": "dockerfile,Java-maven",
                "memory": 256,
            })

        self.assertEqual(service.language, "Java-maven")
        self.assertEqual(service.build_strategy, "cnb")

    def test_normalize_detected_default_resources_rounds_memory_to_32mb_and_sets_cpu(self):
        resources = self.service_helper.normalize_detected_default_resources({"memory": 257})

        self.assertEqual(resources["min_memory"], 256)
        self.assertEqual(resources["min_cpu"], 500)

    def test_normalize_detected_default_resources_defaults_missing_memory_to_128(self):
        resources = self.service_helper.normalize_detected_default_resources({})

        self.assertEqual(resources["min_memory"], 128)
        self.assertEqual(resources["min_cpu"], 500)

    def test_normalize_detected_default_resources_defaults_java_builds_to_1g(self):
        for language in ("Java-maven", "Java-jar", "Java-war", "Gradle"):
            with self.subTest(language=language):
                resources = self.service_helper.normalize_detected_default_resources({
                    "language": language,
                    "memory": 512,
                })

                self.assertEqual(resources["min_memory"], 1024)
                self.assertEqual(resources["min_cpu"], 500)

    def test_save_service_info_keeps_explicit_slug_strategy(self):
        service = DummyService(build_strategy="slug")

        with self.patch_side_effects():
            self.service_helper.save_service_info(self.tenant, service, {
                "language": "Python",
                "memory": 256,
            })

        self.assertEqual(service.build_strategy, "slug")

    @patch.object(app_check_service_module, "env_var_service")
    def test_save_service_info_normalizes_multi_module_java_cnb_envs(self, env_var_service):
        service = DummyService(build_strategy="cnb")
        env_var_service.add_service_build_env_var.return_value = (200, "success", Mock())
        env_var_service.add_service_env_var.return_value = (200, "success", Mock())

        with self.patch_side_effects(patch_save_env=False):
            self.service_helper.save_service_info(
                self.tenant, service, {
                    "language":
                    "Java-maven",
                    "memory":
                    256,
                    "envs": [
                        {
                            "name": "BUILD_MAVEN_CUSTOM_GOALS",
                            "value": "clean package -pl service-a -am"
                        },
                        {
                            "name": "BUILD_MAVEN_CUSTOM_OPTS",
                            "value": "-DskipTests"
                        },
                        {
                            "name": "BUILD_MAVEN_BUILT_MODULE",
                            "value": "service-a"
                        },
                        {
                            "name": "BUILD_MAVEN_BUILT_ARTIFACT",
                            "value": "service-a/target/app.jar"
                        },
                        {
                            "name": "SPRING_PROFILES_ACTIVE",
                            "value": "prod"
                        },
                    ],
                })

        saved_build_envs = {call.args[4]: call.args[5] for call in env_var_service.add_service_build_env_var.call_args_list}
        self.assertEqual(
            saved_build_envs, {
                "BP_MAVEN_BUILD_ARGUMENTS": "clean package -pl service-a -am",
                "BP_MAVEN_ADDITIONAL_BUILD_ARGUMENTS": "-DskipTests",
                "BP_MAVEN_BUILT_MODULE": "service-a",
                "BP_MAVEN_BUILT_ARTIFACT": "service-a/target/app.jar",
            })
        env_var_service.add_service_env_var.assert_called_once_with(self.tenant, service, 0, "SPRING_PROFILES_ACTIVE",
                                                                    "SPRING_PROFILES_ACTIVE", "prod", True, "inner")

    @patch.object(app_check_service_module, "env_var_service")
    def test_save_env_treats_java_cnb_bp_keys_as_build_envs(self, env_var_service):
        service = DummyService(build_strategy="cnb")
        service.language = "Java-maven"
        env_var_service.add_service_build_env_var.return_value = (200, "success", Mock())
        env_var_service.add_service_env_var.return_value = (200, "success", Mock())
        envs = [{
            "name": name,
            "value": "value-{0}".format(index)
        } for index, name in enumerate(app_check_service_module.cnb_build_utils.JAVA_CNB_BP_KEYS)]
        envs.append({"name": "SPRING_PROFILES_ACTIVE", "value": "prod"})

        self.service_helper._AppCheckService__save_env(self.tenant, service, envs)

        saved_build_env_names = {call.args[4] for call in env_var_service.add_service_build_env_var.call_args_list}
        self.assertEqual(saved_build_env_names, set(app_check_service_module.cnb_build_utils.JAVA_CNB_BP_KEYS))
        env_var_service.add_service_env_var.assert_called_once_with(self.tenant, service, 0, "SPRING_PROFILES_ACTIVE",
                                                                    "SPRING_PROFILES_ACTIVE", "prod", True, "inner")

    @patch.object(app_check_service_module, "env_var_service")
    def test_save_env_keeps_java_bp_key_as_runtime_env_for_java_slug(self, env_var_service):
        service = DummyService(build_strategy="slug")
        service.language = "Java-maven"
        env_var_service.add_service_build_env_var.return_value = (200, "success", Mock())
        env_var_service.add_service_env_var.return_value = (200, "success", Mock())

        self.service_helper._AppCheckService__save_env(self.tenant, service, [{
            "name": "BP_MAVEN_BUILT_MODULE",
            "value": "service-a"
        }])

        env_var_service.add_service_build_env_var.assert_not_called()
        env_var_service.add_service_env_var.assert_called_once_with(self.tenant, service, 0, "BP_MAVEN_BUILT_MODULE",
                                                                    "BP_MAVEN_BUILT_MODULE", "service-a", True, "inner")

    @patch.object(app_check_service_module, "env_var_service")
    def test_save_env_keeps_java_bp_key_as_runtime_env_for_python_cnb(self, env_var_service):
        service = DummyService(build_strategy="cnb")
        service.language = "Python"
        env_var_service.add_service_build_env_var.return_value = (200, "success", Mock())
        env_var_service.add_service_env_var.return_value = (200, "success", Mock())

        self.service_helper._AppCheckService__save_env(self.tenant, service, [{
            "name": "BP_MAVEN_BUILT_MODULE",
            "value": "service-a"
        }])

        env_var_service.add_service_build_env_var.assert_not_called()
        env_var_service.add_service_env_var.assert_called_once_with(self.tenant, service, 0, "BP_MAVEN_BUILT_MODULE",
                                                                    "BP_MAVEN_BUILT_MODULE", "service-a", True, "inner")

    def test_supports_cnb_build_strategy_falls_back_when_helper_symbol_is_missing(self):
        with patch.object(app_check_service_module.cnb_build_utils, "supports_cnb_build_strategy", None):
            self.assertTrue(app_check_service_module.supports_cnb_build_strategy("Python"))
            self.assertFalse(app_check_service_module.supports_cnb_build_strategy("dockerfile"))

    def test_resolve_lang_update_build_strategy_falls_back_when_helper_symbol_is_missing(self):
        with patch.object(app_check_service_module.cnb_build_utils, "resolve_lang_update_build_strategy", None):
            self.assertEqual(app_check_service_module.resolve_lang_update_build_strategy("Java-maven", ""), "cnb")
            self.assertEqual(app_check_service_module.resolve_lang_update_build_strategy("java-maven", "slug"), "slug")

    @patch.object(app_check_service_module, "service_source_repo")
    @patch.object(app_check_service_module, "region_api")
    def test_check_service_forwards_build_strategy_in_source_body(self, region_api, service_source_repo):
        service = DummyService(build_strategy="cnb")
        region_api.service_source_check.return_value = (
            None,
            {
                "bean": {
                    "check_uuid": "chk-1",
                    "event_id": "evt-1"
                }
            },
        )
        service_source_repo.get_service_source.return_value = None

        code, msg, _ = self.service_helper.check_service(self.tenant, service, False, "evt-1", user=Mock(user_id="u-1"))

        self.assertEqual(code, 200)
        self.assertEqual(msg, "success")
        args, _ = region_api.service_source_check.call_args
        request_body = args[2]
        self.assertIn("source_body", request_body)
        source_body = request_body["source_body"]
        self.assertIn('"build_strategy": "cnb"', source_body)

    @patch.object(app_check_service_module, "service_source_repo")
    @patch.object(app_check_service_module, "region_api")
    def test_check_service_defaults_first_source_check_to_cnb(self, region_api, service_source_repo):
        service = DummyService(build_strategy="")
        region_api.service_source_check.return_value = (
            None,
            {
                "bean": {
                    "check_uuid": "chk-1",
                    "event_id": "evt-1"
                }
            },
        )
        service_source_repo.get_service_source.return_value = None

        code, msg, _ = self.service_helper.check_service(self.tenant, service, False, "evt-1", user=Mock(user_id="u-1"))

        self.assertEqual(code, 200)
        self.assertEqual(msg, "success")
        args, _ = region_api.service_source_check.call_args
        source_body = args[2]["source_body"]
        self.assertIn('"build_strategy": "cnb"', source_body)

    @patch.object(app_check_service_module, "service_source_repo")
    @patch.object(app_check_service_module, "region_api")
    def test_check_service_keeps_recheck_without_strategy_empty(self, region_api, service_source_repo):
        service = DummyService(build_strategy="")
        region_api.service_source_check.return_value = (
            None,
            {
                "bean": {
                    "check_uuid": "chk-1",
                    "event_id": "evt-1"
                }
            },
        )
        service_source_repo.get_service_source.return_value = None

        code, msg, _ = self.service_helper.check_service(self.tenant, service, True, "evt-1", user=Mock(user_id="u-1"))

        self.assertEqual(code, 200)
        self.assertEqual(msg, "success")
        args, _ = region_api.service_source_check.call_args
        source_body = args[2]["source_body"]
        self.assertIn('"build_strategy": ""', source_body)

    @patch.object(app_check_service_module, "service_source_repo")
    @patch.object(app_check_service_module, "region_api")
    def test_check_service_forwards_component_arch_for_docker_image(self, region_api, service_source_repo):
        service = DummyService()
        service.service_source = "docker_image"
        service.docker_cmd = "m.daocloud.io/docker.io/arm64v8/nginx:alpine"
        service.arch = "amd64"
        region_api.service_source_check.return_value = (
            None,
            {
                "bean": {
                    "check_uuid": "chk-arch",
                    "event_id": "evt-arch"
                }
            },
        )
        service_source_repo.get_service_source.return_value = None

        code, msg, _ = self.service_helper.check_service(self.tenant, service, False, "evt-arch", user=Mock(user_id="u-1"))

        self.assertEqual(code, 200)
        self.assertEqual(msg, "success")
        args, _ = region_api.service_source_check.call_args
        request_body = args[2]
        self.assertEqual(request_body.get("arch"), "amd64")
        self.assertEqual(request_body.get("source_type"), "docker-run")
        self.assertEqual(request_body.get("source_body"), "m.daocloud.io/docker.io/arm64v8/nginx:alpine")

    @patch.object(app_check_service_module, "env_var_service")
    @patch.object(app_check_service_module, "domain_service", create=True)
    @patch.object(app_check_service_module, "region_services")
    @patch.object(app_check_service_module, "port_service")
    @patch.object(app_check_service_module, "group_repo")
    def test_save_port_adds_visible_port_env_for_php_default_port(self, group_repo, port_service, region_services,
                                                                  domain_service, env_var_service):
        service = DummyService()
        service.language = "php"
        group_repo.get_by_service_id.return_value = Mock(app_id=1)
        port_service.add_service_port.return_value = (200, "success", Mock(container_port=5000))
        region_services.get_enterprise_region_by_region_name.return_value = None
        env_var_service.add_service_env_var.return_value = (200, "success", Mock())

        code, msg = self.service_helper._AppCheckService__save_port(self.tenant, service, None)

        self.assertEqual(code, 200)
        self.assertEqual(msg, "success")
        env_var_service.add_service_env_var.assert_called_once_with(self.tenant,
                                                                    service,
                                                                    5000,
                                                                    "端口",
                                                                    "PORT",
                                                                    5000,
                                                                    False,
                                                                    scope="outer")

    @patch.object(app_check_service_module, "env_var_service")
    @patch.object(app_check_service_module, "domain_service", create=True)
    @patch.object(app_check_service_module, "region_services")
    @patch.object(app_check_service_module, "port_service")
    @patch.object(app_check_service_module, "group_repo")
    def test_save_port_skips_visible_port_env_for_non_php_default_port(self, group_repo, port_service, region_services,
                                                                       domain_service, env_var_service):
        service = DummyService()
        service.language = "python"
        group_repo.get_by_service_id.return_value = Mock(app_id=1)
        port_service.add_service_port.return_value = (200, "success", Mock(container_port=5000))
        region_services.get_enterprise_region_by_region_name.return_value = None

        code, msg = self.service_helper._AppCheckService__save_port(self.tenant, service, None)

        self.assertEqual(code, 200)
        self.assertEqual(msg, "success")
        env_var_service.add_service_env_var.assert_not_called()

    @patch.object(app_check_service_module, "env_var_service")
    @patch.object(app_check_service_module, "domain_service", create=True)
    @patch.object(app_check_service_module, "region_services")
    @patch.object(app_check_service_module, "port_service")
    @patch.object(app_check_service_module, "group_repo")
    def test_save_port_delegates_default_gateway_creation_to_default_open_outer(self, group_repo, port_service, region_services,
                                                                                domain_service, env_var_service):
        service = DummyService()
        app = Mock(app_id=1)
        region = Mock()
        port = Mock(container_port=80, protocol="http")
        group_repo.get_by_service_id.return_value = app
        region_services.get_enterprise_region_by_region_name.return_value = region
        port_service.add_service_port.return_value = (200, "success", port)

        code, msg = self.service_helper._AppCheckService__save_port(self.tenant, service, [{
            "container_port": 80,
            "protocol": "http",
        }])

        self.assertEqual(code, 200)
        self.assertEqual(msg, "success")
        domain_service.create_default_gateway_rule.assert_not_called()
        port_service.defalut_open_outer.assert_called_once_with(self.tenant, service, region, port, app)

    @patch("console.services.region_lang_version.region_lang_version.show_long_version")
    @patch.object(app_check_service_module, "env_var_service")
    def test_sync_cnb_build_envs_cleans_build_rows_without_runtime_env_delete_calls(
            self, env_var_service, show_long_version):
        service = DummyService(build_strategy="cnb")
        service.language = "Node.js"
        existing_cnb_env = Mock(attr_name="CNB_FRAMEWORK", attr_value="nextjs")
        existing_build_type = Mock(attr_name="BUILD_TYPE", attr_value="cnb")
        env_var_service.get_service_build_envs.return_value = [existing_cnb_env, existing_build_type]
        show_long_version.return_value = {
            "list": [{
                "lang": "node",
                "version": "24.13.0",
                "build_strategy": "cnb",
                "show": True,
                "is_allowed": True,
                "is_available": True,
                "first_choice": True,
                "supported_architectures": ["amd64", "arm64"],
                "cnb_runtime": {
                    "state": "verified",
                    "identity": "a" * 64,
                    "images": {
                        "builder": "registry.example/ubuntu-noble-builder:0.0.238@sha256:" + "a" * 64,
                        "run": "registry.example/ubuntu-noble-run:0.0.238@sha256:" + "b" * 64,
                    },
                },
            }]
        }

        self.service_helper.sync_cnb_build_envs(
            self.tenant, service, {
                "language": "Node.js",
                "runtime_info": {
                    "language": "nodejs",
                    "framework": {
                        "name": "react"
                    },
                    "package_manager": {
                        "name": "npm"
                    },
                    "config_files": {
                        "has_npmrc": False,
                        "has_yarnrc": False
                    }
                }
            })

        show_long_version.assert_called_once_with(
            self.tenant.enterprise_id, service.service_region, "node", "cnb", architecture="")
        existing_cnb_env.delete.assert_called_once_with()
        existing_build_type.delete.assert_not_called()
        env_var_service.delete_env_by_attr_name.assert_not_called()
        env_var_service.add_service_build_env_var.assert_called()
