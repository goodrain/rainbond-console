import importlib
import sys
import types
from unittest import TestCase
from unittest.mock import MagicMock


class DummyService(object):
    def __init__(self):
        self.service_id = "svc-1"
        self.service_source = "source_code"
        self.image = ""
        self.cmd = ""
        self.code_from = "gitlab"
        self.version = "v1"
        self.docker_cmd = ""
        self.create_time = "2026-03-24"
        self.git_url = "https://example.com/demo.git"
        self.code_version = "main"
        self.server_type = "source"
        self.language = "Python"
        self.build_strategy = "cnb"
        self.oauth_service_id = ""
        self.git_full_name = "demo/demo"
        self.service_region = "region-a"
        self.dockerfile = ""


class DummyJavaService(DummyService):
    def __init__(self):
        super(DummyJavaService, self).__init__()
        self.language = "java-maven"


class DummyTenant(object):
    enterprise_id = "eid"
    tenant_id = "team-1"


class DummyRegionInvokeApi(object):
    pass


class DummyServiceHandleException(Exception):
    def __init__(self, msg="", msg_show="", status_code=400, **kwargs):
        self.msg = msg
        self.msg_show = msg_show
        self.status_code = status_code
        super(DummyServiceHandleException, self).__init__(msg_show or msg)


def install_stub(module_name, **attrs):
    module = types.ModuleType(module_name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[module_name] = module


class BuildSourceInfoServiceTests(TestCase):
    def tearDown(self):
        for module_name in (
            "console.exception.main",
            "console.repositories.app",
            "console.repositories.service_repo",
            "console.services.region_lang_version",
            "console.services.service_services",
            "console.utils.oauth.oauth_types",
            "www.apiclient.regionapi",
            "www.db.base",
        ):
            sys.modules.pop(module_name, None)

    def import_service_module(self):
        return self.import_service_module_with_service(DummyService())

    def import_service_module_with_service(self, service):
        service_repo = MagicMock()
        service_repo.list_by_component_ids.return_value = [service]

        service_source_repo = MagicMock()
        service_source_repo.get_service_sources.return_value = []
        env_var_repo = MagicMock()
        env_var_repo.get_build_envs.return_value = {
            "BUILD_TYPE": "cnb",
            "BUILD_RUNTIMES": "3.11"
        }

        install_stub(
            "console.exception.main",
            AbortRequest=Exception,
            RbdAppNotFound=Exception,
            ServiceHandleException=DummyServiceHandleException,
        )
        install_stub("console.repositories.app", service_repo=service_repo, service_source_repo=service_source_repo)
        install_stub("console.repositories.service_repo", service_repo=service_repo)
        install_stub("console.repositories.app_config", env_var_repo=env_var_repo)
        install_stub("console.utils.oauth.oauth_types", support_oauth_type={})
        install_stub("www.apiclient.regionapi", RegionInvokeApi=DummyRegionInvokeApi)
        install_stub("www.db.base", BaseConnection=object)
        install_stub(
            "console.services.region_lang_version",
            region_lang_version=types.SimpleNamespace(show_long_version=MagicMock(return_value={
                "list": [{
                    "lang": "python",
                    "version": "python-3.11.9",
                    "build_strategy": "cnb",
                    "show": True,
                    "is_allowed": True,
                    "first_choice": True
                }]
            })),
        )
        service_module = importlib.import_module("console.services.service_services")
        service_module.service_source_repo = service_source_repo
        service_module.env_var_repo = env_var_repo
        return service_module

    # capability_id: console.cnb.architecture-policy
    def test_service_architecture_is_attached_to_region_cnb_capability(self):
        service = DummyService()
        service.language = "PHP"
        service.arch = "arm64"
        service_module = self.import_service_module_with_service(service)
        response = sys.modules["console.services.region_lang_version"].region_lang_version.show_long_version
        response.return_value = {
            "list": [{
                "lang": "php",
                "version": "8.3",
                "build_strategy": "cnb",
                "show": True,
                "is_allowed": True,
                "first_choice": True,
                "supported_architectures": ["amd64"]
            }]
        }
        policy = service_module.base_service._get_cnb_version_policy(DummyTenant(), service)
        self.assertEqual(policy["php"]["php"]["supported_architectures"], ["amd64"])
        self.assertEqual(policy["php"]["php"]["target_architecture"], "arm64")
        self.assertEqual(policy["php"]["php"]["visible_versions"], [])

    def test_build_infos_attach_cnb_version_policy(self):
        service_module = self.import_service_module()

        build_infos = service_module.base_service.get_build_infos(DummyTenant(), ["svc-1"])

        self.assertEqual(
            build_infos["svc-1"]["cnb_version_policy"],
            {"python": {
                "cpython": {
                    "visible_versions": ["3.11"],
                    "allowed_versions": ["3.11"],
                    "default_version": "3.11"
                }
            }})
        self.assertEqual(build_infos["svc-1"]["builder_image"], "")
        self.assertEqual(build_infos["svc-1"]["start_command_source"], "buildpack-default")
        self.assertEqual(build_infos["svc-1"]["yaml_observable"]["annotations"]["rainbond.io/cnb-language"], "python")
        self.assertNotIn("build_migration_status", build_infos["svc-1"])
        self.assertNotIn("build_migration_message", build_infos["svc-1"])

    # capability_id: console.cnb-build.api-authority
    def test_slug_build_info_does_not_depend_on_cnb_readiness(self):
        service = DummyService()
        service.build_strategy = "slug"
        service_module = self.import_service_module_with_service(service)
        loader = sys.modules["console.services.region_lang_version"].region_lang_version.show_long_version
        loader.side_effect = RuntimeError("CNB not ready")
        result = service_module.base_service.get_build_infos(DummyTenant(), ["svc-1"])
        self.assertEqual(result["svc-1"]["build_strategy"], "slug")
        loader.assert_not_called()

    def test_java_build_infos_use_cnb_long_version_records(self):
        service_repo = MagicMock()
        service_repo.list_by_component_ids.return_value = [DummyJavaService()]

        service_source_repo = MagicMock()
        service_source_repo.get_service_sources.return_value = []
        env_var_repo = MagicMock()
        env_var_repo.get_build_envs.return_value = {
            "BUILD_TYPE": "cnb",
            "BUILD_RUNTIMES": "17"
        }

        install_stub(
            "console.exception.main",
            AbortRequest=Exception,
            RbdAppNotFound=Exception,
            ServiceHandleException=DummyServiceHandleException,
        )
        install_stub("console.repositories.app", service_repo=service_repo, service_source_repo=service_source_repo)
        install_stub("console.repositories.service_repo", service_repo=service_repo)
        install_stub("console.repositories.app_config", env_var_repo=env_var_repo)
        install_stub("console.utils.oauth.oauth_types", support_oauth_type={})
        install_stub("www.apiclient.regionapi", RegionInvokeApi=DummyRegionInvokeApi)
        install_stub("www.db.base", BaseConnection=object)
        install_stub(
            "console.services.region_lang_version",
            region_lang_version=types.SimpleNamespace(show_long_version=MagicMock(
                return_value={
                    "list": [
                        {
                            "lang": "openJDK",
                            "version": "1.8",
                            "build_strategy": "cnb",
                            "show": True,
                            "is_allowed": True,
                            "first_choice": False
                        },
                        {
                            "lang": "openJDK",
                            "version": "17.0.12",
                            "build_strategy": "cnb",
                            "show": True,
                            "is_allowed": True,
                            "first_choice": True
                        },
                        {
                            "lang": "openJDK",
                            "version": "21.0.4",
                            "build_strategy": "cnb",
                            "show": True,
                            "is_allowed": True,
                            "first_choice": False
                        },
                    ]
                })),
        )
        service_module = importlib.import_module("console.services.service_services")
        service_module.service_source_repo = service_source_repo
        service_module.env_var_repo = env_var_repo

        build_infos = service_module.base_service.get_build_infos(DummyTenant(), ["svc-1"])

        self.assertEqual(build_infos["svc-1"]["cnb_version_policy"], {
            "java": {
                "jdk": {
                    "visible_versions": ["8", "17", "21"],
                    "allowed_versions": ["8", "17", "21"],
                    "default_version": "17"
                }
            }
        })
        self.assertEqual(build_infos["svc-1"]["build_env_dict"]["BP_JVM_VERSION"], "17")
        self.assertNotIn("BUILD_RUNTIMES", build_infos["svc-1"]["build_env_dict"])

    def test_build_infos_preserve_github_proxy_url_for_oauth_source(self):
        service = DummyService()
        service.code_from = "github"
        service.git_url = "https://ghfast.top/https://github.com/duxianwei520/react.git"
        service_module = self.import_service_module_with_service(service)
        service_module.support_oauth_type = {"github": object}

        build_infos = service_module.base_service.get_build_infos(DummyTenant(), ["svc-1"])

        self.assertEqual(
            build_infos["svc-1"]["git_url"],
            "https://ghfast.top/https://github.com/duxianwei520/react.git",
        )

    def test_build_infos_strip_userinfo_only_for_oauth_source(self):
        service = DummyService()
        service.code_from = "github"
        service.git_url = "https://git-user:secret-token@github.com/duxianwei520/react.git"
        service_module = self.import_service_module_with_service(service)
        service_module.support_oauth_type = {"github": object}

        build_infos = service_module.base_service.get_build_infos(DummyTenant(), ["svc-1"])

        self.assertEqual(
            build_infos["svc-1"]["git_url"],
            "https://github.com/duxianwei520/react.git",
        )

    def test_cnb_unavailable_503_degrades_gracefully_on_build_source_info(self):
        service = DummyService()
        service_module = self.import_service_module_with_service(service)
        loader = sys.modules["console.services.region_lang_version"].region_lang_version.show_long_version
        error = RuntimeError("region api 503")
        error.status = 503
        error.body = {"msg": "build environment is preparing"}
        loader.side_effect = error

        build_infos = service_module.base_service.get_build_infos(DummyTenant(), ["svc-1"])

        bean = build_infos["svc-1"]
        self.assertEqual(bean["git_url"], "https://example.com/demo.git")
        self.assertEqual(bean["code_version"], "main")
        self.assertEqual(bean["build_strategy"], "cnb")
        self.assertEqual(bean["language"], "Python")
        self.assertEqual(bean["builder_image"], "")
        self.assertNotIn("cnb_version_policy", bean)
        self.assertEqual(bean["cnb_runtime"], {
            "state": "unavailable",
            "ready": False,
            "message": "build environment is preparing",
        })
        self.assertEqual(bean["cnb_warning"], "build environment is preparing")
        service_module.env_var_repo.update_or_create_env_var.assert_not_called()

        with self.assertRaises(DummyServiceHandleException) as ctx:
            service_module.base_service._get_cnb_version_policy(DummyTenant(), service)
        self.assertEqual(ctx.exception.status_code, 503)
