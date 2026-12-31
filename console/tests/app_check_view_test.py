# -*- coding: utf-8 -*-
import collections
import contextlib
import copy
import datetime
import os
import sys
import typing
from types import ModuleType
from unittest import TestCase, mock

for attr in ("Mapping", "MutableMapping", "Sequence", "Iterable", "Iterator"):
    if not hasattr(collections, attr):
        setattr(collections, attr, getattr(collections.abc, attr))
if not hasattr(typing, "NotRequired"):
    typing.NotRequired = typing.Optional

sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))
if "openapi_client" not in sys.modules:
    openapi_client_module = ModuleType("openapi_client")
    configuration_module = ModuleType("openapi_client.configuration")
    rest_module = ModuleType("openapi_client.rest")

    class _Configuration(object):
        def __init__(self):
            self.host = ""
            self.api_key = {}

    configuration_module.Configuration = _Configuration
    rest_module.ApiException = type("ApiException", (Exception,), {})
    openapi_client_module.ApiClient = object
    openapi_client_module.MarketOpenapiApi = object
    openapi_client_module.configuration = configuration_module
    openapi_client_module.rest = rest_module
    sys.modules["openapi_client"] = openapi_client_module
    sys.modules["openapi_client.configuration"] = configuration_module
    sys.modules["openapi_client.rest"] = rest_module
if "rest_framework_simplejwt.tokens" not in sys.modules:
    simplejwt_module = ModuleType("rest_framework_simplejwt")
    tokens_module = ModuleType("rest_framework_simplejwt.tokens")
    tokens_module.AccessToken = object
    simplejwt_module.tokens = tokens_module
    sys.modules["rest_framework_simplejwt"] = simplejwt_module
    sys.modules["rest_framework_simplejwt.tokens"] = tokens_module

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")

import django  # noqa: E402

django.setup()

from django.db.models.query import QuerySet  # noqa: E402
from django.test import RequestFactory  # noqa: E402

if not hasattr(QuerySet, "__class_getitem__"):
    QuerySet.__class_getitem__ = classmethod(lambda cls, item: cls)

from console.exception.main import ServiceHandleException  # noqa: E402
from console.services.app import app_service  # noqa: E402
from console.views.app_create.app_build import AppBuild  # noqa: E402
from console.views.app_create.app_check import AppCheck, LangUpdate  # noqa: E402
from www.apiclient.baseclient import HttpClient  # noqa: E402


# capability_id: console.deploy-diagnostics.source-check


class Obj(object):
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class _FakePortStore(object):
    """In-memory stateful fake for ports, HTTP/TCP domains, port envs, and auto_ports."""

    def __init__(self, ports=None, http_domains=None, tcp_domains=None, port_envs=None, auto_ports=None):
        self.state = {
            "ports": list(ports or []),
            "http_domains": list(http_domains or []),
            "tcp_domains": list(tcp_domains or []),
            "port_envs": list(port_envs or []),
            "auto_ports": copy.deepcopy(auto_ports),
        }

    @contextlib.contextmanager
    def atomic(self):
        snapshot = copy.deepcopy(self.state)
        try:
            yield
        except Exception:
            self.state = snapshot
            raise

    def get_service_ports(self, tenant_id, service_id):
        return [Obj(container_port=p["container_port"], protocol=p["protocol"]) for p in self.state["ports"]]

    def delete_service_port(self, tenant, service):
        self.state["ports"] = []

    def delete_service_env_by_port(self, tenant_id, service_id, container_port):
        self.state["port_envs"] = [e for e in self.state["port_envs"] if e["container_port"] != container_port]

    def delete_service_domain(self, service_id):
        self.state["http_domains"] = []

    def delete_service_tcp_domain(self, service_id):
        self.state["tcp_domains"] = []

    def add_service_port(self, tenant, service, container_port, protocol, alias, is_inner, is_outer, k8s_service_name=None):
        row = {"container_port": int(container_port), "protocol": protocol}
        self.state["ports"].append(row)
        return 200, "success", Obj(container_port=int(container_port), protocol=protocol)

    def default_open_outer(self, tenant, service, region_info, port_data, app):
        if port_data.protocol == "http":
            self.state["http_domains"].append(port_data.container_port)
        else:
            self.state["tcp_domains"].append(port_data.container_port)
        return 200, "success"

    def get_auto_ports(self, service):
        return copy.deepcopy(self.state["auto_ports"])

    def save_auto_ports(self, service, ports):
        self.state["auto_ports"] = copy.deepcopy(ports)


class AppCheckSourceDiagnosticTests(TestCase):
    def test_get_reports_source_check_failure_without_changing_response(self):
        view = AppCheck()
        save = mock.Mock()
        view.tenant = Obj(tenant_name="demo-team", enterprise_id="eid-1")
        view.service = Obj(
            service_region="rainbond",
            service_id="svc-1",
            service_alias="grsource",
            service_cname="源码组件",
            service_source="source_code",
            code_from="gitlab_manual",
            git_url="https://git.example.com/demo.git",
            code_version="master",
            server_type="git",
            create_status="checking",
            save=save,
        )
        view.app = Obj(ID=12, group_name="demo-app")
        data = {
            "check_status": "failure",
            "error_infos": [{"error_info": "获取代码超时 请确认源码仓库能否正常访问"}],
            "service_info": [],
        }

        request = RequestFactory().get("/console/check", {"check_uuid": "check-1"})
        with mock.patch("console.views.app_create.app_check.app_check_service.get_service_check_info",
                        return_value=(200, "success", data)), \
                mock.patch("console.views.app_create.app_check.app_check_service.wrap_service_check_info",
                           return_value={"check_status": "failure", "error_infos": data["error_infos"], "service_info": []}):
            with mock.patch(
                    "console.views.app_create.app_check.enterprise_first_deploy_service.safe_report_source_check_failure"
            ) as mock_report:
                response = view.get(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["bean"]["check_status"], "failure")
        self.assertEqual(view.service.create_status, "check_failed")
        save.assert_called_once_with(update_fields=["create_status"])
        mock_report.assert_called_once()
        kwargs = mock_report.call_args[1]
        self.assertEqual(kwargs["reason"], "获取代码超时 请确认源码仓库能否正常访问")
        self.assertEqual(kwargs["source_context"]["git_url"], "https://git.example.com/demo.git")
        self.assertEqual(kwargs["source_context"]["check_uuid"], "check-1")


class AppCheckMultiModuleLanguageTests(TestCase):
    def get_multi_module_check(self, language, check_status="success", build_strategy="slug", extra_first_info=None):
        view = AppCheck()
        save = mock.Mock()
        view.tenant = Obj(tenant_name="demo-team", enterprise_id="eid-1")
        view.service = Obj(
            service_region="rainbond",
            service_id="svc-1",
            service_alias="grsource",
            service_cname="源码组件",
            service_source="source_code",
            code_from="git",
            git_url="https://git.example.com/demo.git",
            code_version="master",
            server_type="git",
            create_status="checking",
            language="",
            build_strategy=build_strategy,
            save=save,
        )
        view.app = Obj(ID=12, group_name="demo-app")
        first_info = {"language": language, "service_name": "service-a"}
        if extra_first_info:
            first_info.update(extra_first_info)
        data = {
            "check_status": check_status,
            "service_info": [
                first_info,
                {"language": language, "service_name": "service-b"},
            ],
        }
        request = RequestFactory().get("/console/check", {"check_uuid": "check-1"})

        with mock.patch("console.views.app_create.app_check.app_check_service.get_service_check_info",
                        return_value=(200, "success", data)), \
                mock.patch("console.views.app_create.app_check.app_check_service.wrap_service_check_info",
                           return_value=data), \
                mock.patch("console.views.app_create.app_check.app_check_service.save_service_check_info") as mock_save_info:
            response = view.get(request)

        return view.service, response, save, mock_save_info

    def test_get_persists_only_language_for_successful_java_maven_multi_module_check(self):
        service, response, save, mock_save_info = self.get_multi_module_check("Java-maven")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(service.language, "Java-maven")
        self.assertEqual(service.build_strategy, "slug")
        save.assert_called_once_with(update_fields=["language"])
        mock_save_info.assert_not_called()

    def test_get_does_not_persist_language_for_other_multi_module_projects(self):
        service, response, save, mock_save_info = self.get_multi_module_check("Python")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(service.language, "")
        save.assert_not_called()
        mock_save_info.assert_not_called()

    def test_get_does_not_persist_java_language_before_check_succeeds(self):
        service, response, save, mock_save_info = self.get_multi_module_check("Java-maven", check_status="checking")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(service.language, "")
        save.assert_not_called()
        mock_save_info.assert_not_called()

    def test_get_saves_dockerfile_ports_for_multi_module_java_check(self):
        df_ports = {"Dockerfile": [{"container_port": 8080, "protocol": "http"}]}
        with mock.patch("console.views.app_create.app_check.source_build_state_service.save_detected_defaults") as mock_defaults:
            service, response, save, mock_save_info = self.get_multi_module_check(
                "dockerfile,Java-maven",
                extra_first_info={"dockerfile_ports": df_ports, "ports": [{"container_port": 5000, "protocol": "http"}]},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(service.language, "Java-maven")
        mock_defaults.assert_called_once_with(
            service,
            "dockerfile,Java-maven",
            detected_ports=[{"container_port": 5000, "protocol": "http"}],
            dockerfile_ports=df_ports,
            auto_ports=[],
        )


class LangUpdatePortSwitchTests(TestCase):
    def _make_view(self, language="static", dockerfile="", create_status="checked"):
        view = LangUpdate()
        view.tenant = Obj(tenant_name="demo-team", tenant_id="team-1", enterprise_id="eid-1")
        view.service = Obj(
            service_id="svc-1",
            service_alias="grdf",
            service_region="rainbond",
            service_source="source_code",
            k8s_component_name="demo-comp",
            language=language,
            build_strategy="cnb" if language != "dockerfile" else "",
            cmd="",
            dockerfile=dockerfile,
            create_status=create_status,
            save=mock.Mock(),
        )
        return view

    @contextlib.contextmanager
    def _patch_real_port_pipeline(self, store, restored, add_port_side_effect=None, open_outer_side_effect=None):
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch("console.views.app_create.app_check.transaction.atomic", side_effect=store.atomic))
            stack.enter_context(mock.patch("console.services.app_check_service.transaction.atomic", side_effect=store.atomic))
            stack.enter_context(mock.patch("console.views.app_create.app_check.source_build_state_service.save_user_snapshot"))
            stack.enter_context(mock.patch(
                "console.views.app_create.app_check.source_build_state_service.restore_language",
                return_value=restored))
            stack.enter_context(mock.patch("console.views.app_create.app_check.app_check_service.cleanup_cnb_build_envs"))
            stack.enter_context(mock.patch("console.views.app_create.app_check.env_var_service.delete_service_build_env"))
            stack.enter_context(mock.patch(
                "console.services.app_check_service.source_build_state_service.get_auto_ports",
                side_effect=store.get_auto_ports))
            stack.enter_context(mock.patch(
                "console.services.app_check_service.source_build_state_service.save_auto_ports",
                side_effect=store.save_auto_ports))
            stack.enter_context(mock.patch(
                "console.services.app_check_service.port_repo.get_service_ports",
                side_effect=store.get_service_ports))
            stack.enter_context(mock.patch(
                "console.services.app_check_service.port_service.delete_service_port",
                side_effect=store.delete_service_port))
            stack.enter_context(mock.patch(
                "console.services.app_check_service.env_var_repo.delete_service_env_by_port",
                side_effect=store.delete_service_env_by_port))
            stack.enter_context(mock.patch(
                "console.services.app_check_service.domain_repo.delete_service_domain",
                side_effect=store.delete_service_domain))
            stack.enter_context(mock.patch(
                "console.services.app_check_service.tcp_domain.delete_service_tcp_domain",
                side_effect=store.delete_service_tcp_domain))
            stack.enter_context(mock.patch(
                "console.services.app_check_service.port_service.add_service_port",
                side_effect=add_port_side_effect or store.add_service_port))
            stack.enter_context(mock.patch(
                "console.services.app_check_service.port_service.defalut_open_outer",
                side_effect=open_outer_side_effect or store.default_open_outer))
            stack.enter_context(mock.patch(
                "console.services.app_check_service.group_repo.get_by_service_id",
                return_value=Obj(ID=12)))
            stack.enter_context(mock.patch(
                "console.services.app_check_service.region_services.get_enterprise_region_by_region_name",
                return_value=Obj(region_name="rainbond")))
            yield

    def test_put_unchanged_dockerfile_next_step_preserves_rainbondfile_port_8080(self):
        view = self._make_view(language="dockerfile", dockerfile="Dockerfile")
        store = _FakePortStore(
            ports=[{"container_port": 8080, "protocol": "http"}],
            http_domains=[8080],
            auto_ports=[{"container_port": 8080, "protocol": "http"}],
        )
        request = RequestFactory().put("/console/lang-update?lang=dockerfile")
        request.data = {"dockerfile_path": "Dockerfile"}
        restored = {"dockerfile_ports": {"Dockerfile": []}}

        with self._patch_real_port_pipeline(store, restored):
            response = view.put(request)

        self.assertEqual(response.status_code, 200)
        view.service.save.assert_not_called()
        self.assertEqual(store.state["ports"], [{"container_port": 8080, "protocol": "http"}])
        self.assertEqual(store.state["http_domains"], [8080])

    def test_put_switch_static_to_dockerfile_cleans_stale_domains_and_port_envs(self):
        view = self._make_view(language="static")
        store = _FakePortStore(
            ports=[{"container_port": 8080, "protocol": "http"}],
            http_domains=[8080],
            tcp_domains=[8080],
            port_envs=[{"container_port": 8080, "name": "PORT_8080"}],
            auto_ports=[{"container_port": 8080, "protocol": "http"}],
        )
        request = RequestFactory().put("/console/lang-update?lang=dockerfile")
        request.data = {"dockerfile_path": "docker/Dockerfile.prod"}
        restored = {
            "build_strategy": "",
            "cmd": "",
            "build_env_dict": {},
            "dockerfile_ports": {
                "Dockerfile": [{"container_port": 80, "protocol": "http"}],
                "docker/Dockerfile.prod": [{"container_port": 8081, "protocol": "http"}],
            },
        }

        with self._patch_real_port_pipeline(store, restored):
            response = view.put(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(view.service.language, "dockerfile")
        self.assertEqual(view.service.dockerfile, "docker/Dockerfile.prod")
        self.assertEqual(store.state["ports"], [{"container_port": 8081, "protocol": "http"}])
        self.assertEqual(store.state["http_domains"], [8081])
        self.assertEqual(store.state["tcp_domains"], [])
        self.assertEqual(store.state["port_envs"], [])
        self.assertEqual(store.state["auto_ports"], [{"container_port": 8081, "protocol": "http"}])

    def test_put_unmatched_dockerfile_path_does_not_fallback_to_other_dockerfile(self):
        view = self._make_view(language="static")
        store = _FakePortStore(
            ports=[{"container_port": 8080, "protocol": "http"}],
            http_domains=[8080],
            auto_ports=[{"container_port": 8080, "protocol": "http"}],
        )
        request = RequestFactory().put("/console/lang-update?lang=dockerfile")
        request.data = {"dockerfile_path": "docker/Missing.Dockerfile"}
        restored = {
            "dockerfile_ports": {
                "Dockerfile": [{"container_port": 80, "protocol": "http"}],
                "docker/Dockerfile.prod": [{"container_port": 8081, "protocol": "http"}],
            },
        }

        with self._patch_real_port_pipeline(store, restored):
            response = view.put(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(store.state["ports"], [{"container_port": 8080, "protocol": "http"}])
        self.assertEqual(store.state["http_domains"], [8080])

    def test_put_preserves_manually_edited_and_manually_cleared_draft_ports(self):
        for label, current_ports, current_domains in [
            ("edited", [{"container_port": 9090, "protocol": "http"}], [9090]),
            ("cleared", [], []),
        ]:
            with self.subTest(case=label):
                view = self._make_view(language="static")
                store = _FakePortStore(
                    ports=current_ports,
                    http_domains=current_domains,
                    auto_ports=[{"container_port": 8080, "protocol": "http"}],
                )
                request = RequestFactory().put("/console/lang-update?lang=dockerfile")
                request.data = {"dockerfile_path": "Dockerfile"}
                restored = {"dockerfile_ports": {"Dockerfile": [{"container_port": 80, "protocol": "http"}]}}

                with self._patch_real_port_pipeline(store, restored):
                    response = view.put(request)

                self.assertEqual(response.status_code, 200)
                self.assertEqual(store.state["ports"], current_ports)
                self.assertEqual(store.state["http_domains"], current_domains)

    def test_put_rolls_back_and_raises_when_port_add_or_outer_domain_fails(self):
        for label, add_err, outer_err in [
            ("add_port_fail", lambda *a, **kw: (500, "port write error", None), None),
            ("open_outer_fail", None, lambda *a, **kw: (400, "domain conflict")),
        ]:
            with self.subTest(case=label):
                view = self._make_view(language="static")
                store = _FakePortStore(
                    ports=[{"container_port": 8080, "protocol": "http"}],
                    http_domains=[8080],
                    auto_ports=[{"container_port": 8080, "protocol": "http"}],
                )
                request = RequestFactory().put("/console/lang-update?lang=dockerfile")
                request.data = {"dockerfile_path": "Dockerfile"}
                restored = {"dockerfile_ports": {"Dockerfile": [{"container_port": 80, "protocol": "http"}]}}

                with self._patch_real_port_pipeline(
                    store, restored, add_port_side_effect=add_err, open_outer_side_effect=outer_err
                ):
                    with self.assertRaises(ServiceHandleException):
                        view.put(request)

                self.assertEqual(store.state["ports"], [{"container_port": 8080, "protocol": "http"}])
                self.assertEqual(store.state["http_domains"], [8080])

    def test_put_does_not_replace_ports_for_completed_service(self):
        view = self._make_view(language="static", create_status="complete")
        store = _FakePortStore(
            ports=[{"container_port": 8080, "protocol": "http"}],
            http_domains=[8080],
            auto_ports=[{"container_port": 8080, "protocol": "http"}],
        )
        request = RequestFactory().put("/console/lang-update?lang=dockerfile")
        request.data = {"dockerfile_path": "Dockerfile"}
        restored = {"dockerfile_ports": {"Dockerfile": [{"container_port": 80, "protocol": "http"}]}}

        with self._patch_real_port_pipeline(store, restored):
            response = view.put(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(store.state["ports"], [{"container_port": 8080, "protocol": "http"}])
        self.assertEqual(store.state["http_domains"], [8080])


class DuplicateComponentNameTests(TestCase):
    def test_active_draft_blocks_duplicate_while_reclaimable_drafts_release_name_and_cleanup_resources(self):
        now = datetime.datetime.now()
        recent = now - datetime.timedelta(minutes=5)
        expired = now - datetime.timedelta(minutes=45)

        relation_qs = mock.Mock()
        relation_qs.values_list.return_value = [
            "svc-active-checking",
            "svc-active-checked",
            "svc-failed",
            "svc-expired",
            "svc-complete",
        ]
        components = [
            Obj(service_id="svc-active-checking", tenant_id="t-1", k8s_component_name="qa-active",
                create_status="checking", create_time=recent),
            Obj(service_id="svc-active-checked", tenant_id="t-1", k8s_component_name="qa-editing",
                create_status="checked", create_time=recent),
            Obj(service_id="svc-failed", tenant_id="t-1", k8s_component_name="qa-failed",
                create_status="check_failed", create_time=recent),
            Obj(service_id="svc-expired", tenant_id="t-1", k8s_component_name="qa-expired",
                create_status="checked", create_time=expired),
            Obj(service_id="svc-complete", tenant_id="t-1", k8s_component_name="qa-live",
                create_status="complete", create_time=expired),
        ]

        with mock.patch("console.services.app.service_group_relation_repo.get_components_by_app_id", return_value=relation_qs), \
                mock.patch("console.services.app.service_repo.list_by_ids", return_value=components), \
                mock.patch("console.services.app.port_repo.get_service_ports",
                           return_value=[Obj(container_port=8080)]) as mock_get_ports, \
                mock.patch("console.services.app.env_var_repo.delete_service_env_by_port") as mock_del_env, \
                mock.patch("console.services.app.port_repo.delete_service_port") as mock_del_port, \
                mock.patch("console.services.app.http_rule_repo.delete_service_domain") as mock_del_http, \
                mock.patch("console.services.app.tcp_domain.delete_service_tcp_domain") as mock_del_tcp:
            # Active recent drafts must STILL block concurrent duplicates.
            self.assertTrue(app_service.is_k8s_component_name_duplicate("141", "qa-active"))
            self.assertTrue(app_service.is_k8s_component_name_duplicate("141", "qa-editing"))
            mock_del_port.assert_not_called()

            # Failed check and expired drafts release the name AND clean up stale ports/domains.
            self.assertFalse(app_service.is_k8s_component_name_duplicate("141", "qa-failed"))
            self.assertFalse(app_service.is_k8s_component_name_duplicate("141", "qa-expired"))
            self.assertEqual(mock_get_ports.call_count, 2)
            self.assertEqual(mock_del_env.call_args_list, [
                mock.call("t-1", "svc-failed", 8080),
                mock.call("t-1", "svc-expired", 8080),
            ])
            self.assertEqual(mock_del_port.call_args_list, [
                mock.call("t-1", "svc-failed"),
                mock.call("t-1", "svc-expired"),
            ])
            self.assertEqual(mock_del_http.call_args_list, [mock.call("svc-failed"), mock.call("svc-expired")])
            self.assertEqual(mock_del_tcp.call_args_list, [mock.call("svc-failed"), mock.call("svc-expired")])

            # Completed components always block duplicates unless it is the same component.
            self.assertTrue(app_service.is_k8s_component_name_duplicate("141", "qa-live"))
            self.assertFalse(app_service.is_k8s_component_name_duplicate("141", "qa-live", component_id="svc-complete"))

    def test_create_region_service_rechecks_completed_duplicate_before_region_create(self):
        tenant = Obj(tenant_id="t-1", tenant_name="demo-team")
        service = Obj(
            tenant_id="t-1",
            service_id="svc-new",
            service_alias="grnew",
            service_region="rainbond",
            k8s_component_name="qa-live",
            check_uuid="chk-1",
            job_strategy="",
            arch="amd64",
            save=mock.Mock(),
        )
        empty_qs = mock.Mock()
        empty_qs.values.return_value = []

        with mock.patch.object(app_service, "_AppService__init_create_data", return_value={}), \
                mock.patch.object(app_service, "_AppService__get_component_k8s_attributes_payload", return_value=[]), \
                mock.patch.object(app_service, "_AppService__region_service_exists", return_value=False), \
                mock.patch("console.services.app.dep_relation_repo.get_service_dependencies", return_value=[]), \
                mock.patch("console.services.app.port_repo.get_service_ports", return_value=empty_qs), \
                mock.patch("console.services.app.env_var_repo.get_service_env", return_value=empty_qs), \
                mock.patch("console.services.app.volume_repo.get_service_volumes_with_config_file", return_value=[]), \
                mock.patch("console.services.app.mnt_repo.get_service_mnts", return_value=[]), \
                mock.patch("console.services.app.label_service.get_service_os_name", return_value="linux"), \
                mock.patch("console.services.app.service_group_relation_repo.get_group_id_by_service", return_value="141"), \
                mock.patch("console.services.app.region_app_repo.get_region_app_id", return_value="r-app-1"), \
                mock.patch("console.services.app.service_monitor_repo.get_component_service_monitors", return_value=empty_qs), \
                mock.patch("console.services.app.probe_repo.get_service_probe", return_value=empty_qs), \
                mock.patch("console.services.app.http_rule_repo.get_service_domains", return_value=[]), \
                mock.patch("console.services.app.tcp_domain.get_service_tcpdomains", return_value=[]), \
                mock.patch.object(app_service, "is_k8s_component_name_duplicate", return_value=True) as mock_dup, \
                mock.patch("console.services.app.region_api.create_service") as mock_create:
            with self.assertRaises(ServiceHandleException) as ctx:
                app_service.create_region_service(tenant, service, "tester")

        self.assertEqual(ctx.exception.error_code, 20802)
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("组件英文名已存在", ctx.exception.msg_show)
        mock_dup.assert_called_once_with("141", "qa-live", "svc-new", include_active_drafts=False)
        mock_create.assert_not_called()

    def test_app_build_translates_region_duplicate_k8s_component_name_error(self):
        view = AppBuild()
        view.tenant = Obj(tenant_id="t-1", tenant_name="demo-team", enterprise_id="eid-1")
        view.user = Obj(nick_name="tester", enterprise_id="eid-1")
        view.app = Obj(ID=141, group_name="demo-app")
        view.service = Obj(
            service_id="svc-new",
            service_alias="grnew",
            service_source="source_code",
            create_status="checked",
            save=mock.Mock(),
        )
        request = RequestFactory().post("/console/build")
        request.data = {"is_deploy": True}
        api_err = HttpClient.CallApiError(
            "source",
            "http://region/v2/tenants/demo-team/services",
            "POST",
            Obj(status=400),
            '{"code":10106,"msg":"k8s component name exists"}',
        )

        with mock.patch("console.views.app_create.app_build.app_service.create_region_service", side_effect=api_err), \
                mock.patch("console.views.app_create.app_build.event_service.delete_service_events"), \
                mock.patch("console.views.app_create.app_build.port_service.delete_region_port"), \
                mock.patch("console.views.app_create.app_build.volume_service.delete_region_volumes"), \
                mock.patch("console.views.app_create.app_build.env_var_service.delete_region_env"), \
                mock.patch("console.views.app_create.app_build.dependency_service.delete_region_dependency"), \
                mock.patch("console.views.app_create.app_build.app_manage_service.delete_region_service"):
            response = AppBuild.post.__wrapped__.__wrapped__(view, request)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], 20802)
        self.assertEqual(response.data["msg_show"], "组件英文名已存在，请修改组件英文名后重试")
