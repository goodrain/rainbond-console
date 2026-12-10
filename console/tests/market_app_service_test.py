# -*- coding: utf-8 -*-
import collections
import datetime
import os
import sys
import importlib
import json
import typing
from types import ModuleType
from unittest import TestCase as UnitTestCase
from unittest import mock
from unittest.mock import patch

for attr in ("Mapping", "MutableMapping", "Sequence", "Iterable", "Iterator"):
    if not hasattr(collections, attr):
        setattr(collections, attr, getattr(collections.abc, attr))
if not hasattr(typing, "NotRequired"):
    try:
        from typing_extensions import NotRequired
        typing.NotRequired = NotRequired
    except ImportError:
        typing.NotRequired = lambda item: item

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "openapi-client")))
sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))
openapi_client = ModuleType("openapi_client")
openapi_client.MarketOpenapiApi = type("MarketOpenapiApi", (), {})
openapi_client.ApiClient = type("ApiClient", (), {"__init__": lambda self, configuration=None: None})
sys.modules.setdefault("openapi_client", openapi_client)
openapi_client_configuration = ModuleType("openapi_client.configuration")


class StubConfiguration(object):
    def __init__(self):
        self.api_key = {}
        self.client_side_validation = False
        self.host = ""


openapi_client_configuration.Configuration = StubConfiguration
sys.modules.setdefault("openapi_client.configuration", openapi_client_configuration)
openapi_client_rest = ModuleType("openapi_client.rest")
openapi_client_rest.ApiException = type("ApiException", (Exception,), {})
sys.modules.setdefault("openapi_client.rest", openapi_client_rest)
market_openapi_api = ModuleType("openapi_client.api.market_openapi_api")
market_openapi_api.MarketOpenapiApi = type("MarketOpenapiApi", (), {})
sys.modules.setdefault("openapi_client.api.market_openapi_api", market_openapi_api)
sys.modules.setdefault("rest_framework_simplejwt", ModuleType("rest_framework_simplejwt"))
simplejwt_tokens = ModuleType("rest_framework_simplejwt.tokens")
simplejwt_tokens.AccessToken = type("AccessToken", (), {})
sys.modules.setdefault("rest_framework_simplejwt.tokens", simplejwt_tokens)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")

import django  # noqa: E402
from django.test import SimpleTestCase  # noqa: E402

django.setup()

from django.db.models.query import QuerySet  # noqa: E402

if not hasattr(QuerySet, "__class_getitem__"):
    QuerySet.__class_getitem__ = classmethod(lambda cls, item: cls)


class Obj(object):
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)
        if "data" in kwargs and "META" not in kwargs:
            self.META = {}


# capability_id: console.resource-quota.actionable-errors
class MarketAppQuotaErrorTests(SimpleTestCase):
    @staticmethod
    def quota_errors():
        from console.exception.main import (ErrTenantLackOfCPU, ErrTenantLackOfMemory,
                                            ErrTenantQuotaCPULack, ErrTenantQuotaMemoryLack)
        return (ErrTenantLackOfCPU(), ErrTenantLackOfMemory(), ErrTenantQuotaCPULack(), ErrTenantQuotaMemoryLack())

    def test_region_quota_errors_return_actionable_business_responses(self):
        from console.exception.main import ServiceHandleException
        from console.views.base import custom_exception_handler
        from www.apiclient.regionapibaseclient import RegionApiBaseHttpClient

        cases = (
            ("tenant_lack_of_cpu", 10418, "CPU", "总限额"),
            ("tenant_lack_of_memory", 10413, "内存", "总限额"),
            ("tenant_quota_cpu_lack", 10419, "CPU", "启动"),
            ("tenant_quota_memory_lack", 10420, "内存", "启动"),
        )
        for message, code, resource, scope in cases:
            with self.subTest(message=message):
                with self.assertRaises(ServiceHandleException) as raised:
                    RegionApiBaseHttpClient()._check_status(
                        "/v2/tenants/team-a/services", "POST", 412, json.dumps({"msg": message}).encode("utf-8"))
                response = custom_exception_handler(raised.exception, {})
                self.assertEqual(response.status_code, 412)
                self.assertEqual(response.data["code"], code)
                self.assertIn(resource, response.data["msg_show"])
                self.assertIn(scope, response.data["msg_show"])
                self.assertIn("当前集群", response.data["msg_show"])
                self.assertIn("企业管理员", response.data["msg_show"])
                self.assertIn("资源限额", response.data["msg_show"])

    def test_install_rolls_back_created_components_and_preserves_quota_error(self):
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1", enterprise_id="eid-1")
        region = Obj(region_name="region-a")
        group = Obj(ID=9)
        service = Obj(service_id="new-service", service_key="component-a")
        market_app = Obj(app_id="model-1", app_name="Demo App")
        version = Obj(version="1.0.0", update_time=None, app_template=json.dumps({
            "apps": [{"service_id": "old-service", "service_key": "component-a"}],
        }))

        for error in self.quota_errors():
            with self.subTest(code=error.error_code), \
                    patch("console.services.market_app_service.region_services.get_enterprise_region_by_region_name",
                          return_value=region), \
                    patch.object(market_app_service, "_ensure_vm_template_allowed"), \
                    patch.object(market_app_service, "_create_tenant_service_group", return_value=group), \
                    patch.object(market_app_service, "_MarketAppService__save_component_meta", return_value=service), \
                    patch.object(market_app_service, "_MarketAppService__save_service_deps"), \
                    patch.object(market_app_service, "_MarketAppService__create_region_services", side_effect=error), \
                    patch("console.services.market_app_service.tenant_service_group_repo."
                          "delete_tenant_service_group_by_pk") as delete_group, \
                    patch("console.services.market_app_service.app_manage_service.truncate_service") as truncate:
                with self.assertRaises(type(error)) as raised:
                    market_app_service.install_service(tenant, "region-a", Obj(), 7, market_app, version, True, False)

                self.assertIs(raised.exception, error)
                delete_group.assert_called_once_with(group.ID)
                truncate.assert_called_once_with(tenant, service)

    def test_predeploy_and_deploy_preserve_quota_error_details(self):
        from console.services.market_app.app_upgrade import AppUpgrade

        upgrade = AppUpgrade.__new__(AppUpgrade)
        upgrade.app_template = {"group_name": "demo", "group_version": "1.0.0"}
        for entrypoint, operation in (("_install_predeploy", "predeploy"), ("_install_deploy", "deploy")):
            for error in self.quota_errors():
                with self.subTest(entrypoint=entrypoint, code=error.error_code), \
                        patch.object(upgrade, operation, side_effect=error):
                    with self.assertRaises(type(error)) as raised:
                        getattr(upgrade, entrypoint)()
                    self.assertIs(raised.exception, error)

    def test_unexpected_deploy_errors_still_use_install_failure(self):
        from console.exception.main import ServiceHandleException
        from console.services.market_app.app_upgrade import AppUpgrade

        upgrade = AppUpgrade.__new__(AppUpgrade)
        with patch.object(upgrade, "deploy", side_effect=RuntimeError("unexpected failure")):
            with self.assertRaises(ServiceHandleException) as raised:
                upgrade._install_deploy()
        self.assertEqual(raised.exception.msg, "install app failure")


class MarketAppServiceTelemetryTests(SimpleTestCase):
    def test_market_preflight_view_returns_structured_result(self):
        from console.views.center_pool.apps import CenterAppPreflightView

        preflight = {"status": "pass", "should_block": False, "summary": "可以安装", "checks": []}
        view = CenterAppPreflightView()
        view.tenant = Obj(tenant_id="tenant-1", tenant_name="team-a", enterprise_id="eid-1", creater="u-1")
        view.region = Obj(region_name="region-a")
        view.region_name = "region-a"
        view.user = Obj(enterprise_id="eid-1", nick_name="tester")
        request = Obj(data={
            "group_id": 7,
            "app_id": "model-1",
            "app_version": "1.2.3",
            "market_name": "localApplication",
            "install_from_cloud": False,
        })

        with patch("console.views.center_pool.apps.check_account_quota", return_value=True), \
                patch("console.views.center_pool.apps.market_app_service.preflight_install_app",
                      return_value=preflight) as preflight_install_app:
            response = view.post(request)

        preflight_install_app.assert_called_once_with(
            view.tenant, view.region, view.user, 7, "model-1", "1.2.3", "localApplication", False)
        self.assertEqual(200, response.status_code)
        self.assertEqual(preflight, response.data["data"]["bean"])

    def test_preflight_install_app_returns_structured_result(self):
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1", tenant_name="team-a", enterprise_id="eid-1")
        region = Obj(region_name="region-a")
        user = Obj(enterprise_id="eid-1", nick_name="tester")
        app = Obj(ID=7, governance_mode="KUBERNETES_NATIVE_SERVICE", app_id="app-7")
        market_app = Obj(app_id="model-1", app_name="Demo App", source="")
        app_template = {"apps": [], "arch": "amd64"}
        preflight = {"status": "warning", "should_block": False, "summary": "部分检测未完成", "checks": []}

        with patch("console.services.market_app_service.group_repo.get_group_by_id", return_value=app), \
                patch.object(market_app_service, "get_app_template", return_value=(app_template, market_app)), \
                patch.object(market_app_service, "_ensure_vm_template_allowed"), \
                patch("console.services.market_app_service.market_install_preflight_service.run",
                      return_value=preflight) as run_preflight:
            result = market_app_service.preflight_install_app(
                tenant, region, user, 7, "model-1", "1.2.3", "localApplication", False)

        self.assertEqual(preflight, result)
        run_preflight.assert_called_once_with(tenant, region, app_template, check_images=False)

    def test_preflight_install_app_does_not_require_target_app(self):
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1", tenant_name="team-a", enterprise_id="eid-1")
        region = Obj(region_name="region-a")
        user = Obj(enterprise_id="eid-1", nick_name="tester")
        market_app = Obj(app_id="model-1", app_name="Demo App", source="")
        app_template = {"apps": [], "arch": "amd64"}
        preflight = {"status": "pass", "should_block": False, "summary": "可以安装", "checks": []}

        with patch("console.services.market_app_service.group_repo.get_group_by_id", return_value=None), \
                patch.object(market_app_service, "get_app_template", return_value=(app_template, market_app)), \
                patch.object(market_app_service, "_ensure_vm_template_allowed"), \
                patch("console.services.market_app_service.market_install_preflight_service.run",
                      return_value=preflight):
            result = market_app_service.preflight_install_app(
                tenant, region, user, 0, "model-1", "1.2.3", "localApplication", False)

        self.assertEqual(preflight, result)

    def test_install_app_blocks_when_market_preflight_has_fatal_issue(self):
        from console.exception.main import AbortRequest
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1", tenant_name="team-a", enterprise_id="eid-1")
        region = Obj(region_name="region-a")
        user = Obj(enterprise_id="eid-1", nick_name="tester")
        app = Obj(ID=7, governance_mode="KUBERNETES_NATIVE_SERVICE", app_id="app-7")
        market_app = Obj(app_id="model-1", app_name="Demo App", source="")
        app_template = {"apps": [], "arch": "amd64"}
        preflight = {
            "status": "block",
            "should_block": True,
            "summary": "内存不足：预计需要1024Mi，当前可用512Mi",
            "checks": [{"name": "resource_capacity", "status": "block"}],
        }

        with patch("console.services.market_app_service.group_repo.get_group_by_id", return_value=app), \
                patch.object(market_app_service, "get_app_template", return_value=(app_template, market_app)), \
                patch.object(market_app_service, "_ensure_vm_template_allowed"), \
                patch("console.services.market_app_service.market_install_preflight_service.run",
                      return_value=preflight) as run_preflight:
            with self.assertRaises(AbortRequest) as ctx:
                market_app_service.install_app(
                    tenant, region, user, 7, "model-1", "1.2.3", "localApplication", False, is_deploy=True)

        self.assertEqual(412, ctx.exception.status_code)
        self.assertEqual("market app preflight blocked", ctx.exception.msg)
        self.assertEqual(preflight, ctx.exception.bean)
        run_preflight.assert_called_once_with(tenant, region, app_template, check_images=False)

    def test_install_app_tracks_market_install_after_successful_ui_install(self):
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1", tenant_name="team-a", enterprise_id="eid-1")
        region = Obj(region_name="region-a")
        user = Obj(enterprise_id="eid-1", nick_name="tester")
        app = Obj(ID=7, governance_mode="KUBERNETES_NATIVE_SERVICE", app_id="app-7")
        market_app = Obj(app_id="model-1", app_name="Demo App", source="")
        app_template = {"apps": [], "arch": "amd64"}
        app_upgrade = mock.Mock()
        app_upgrade.install.return_value = []
        app_upgrade.new_app.components.return_value = []

        with patch("console.services.market_app_service.group_repo.get_group_by_id", return_value=app), \
                patch.object(market_app_service, "get_app_template", return_value=(app_template, market_app)), \
                patch("console.services.market_app_service.region_api.get_cluster_nodes_arch",
                      return_value=(None, {"list": ["amd64"]})), \
                patch("console.services.market_app_service.market_install_preflight_service.run",
                      return_value={"status": "pass", "should_block": False, "summary": "ok", "checks": []}), \
                patch.object(market_app_service, "_create_tenant_service_group", return_value=Obj()), \
                patch("console.services.market_app_service.AppUpgrade", return_value=app_upgrade), \
                patch("console.services.market_app_service.enterprise_first_deploy_service.safe_bind_events"), \
                patch.object(market_app_service, "_create_rbdplugin_if_needed") as reconcile_plugin, \
                patch("console.services.market_app_service.telemetry_service", create=True) as telemetry:
            app_name = market_app_service.install_app(
                tenant, region, user, 7, "model-1", "1.2.3", "localApplication", False, is_deploy=False)

        self.assertEqual("Demo App", app_name)
        telemetry.track_market_app_installed.assert_called_once_with(
            tenant=tenant,
            region_name="region-a",
            app_model_version="1.2.3",
            market_type="local",
        )
        reconcile_plugin.assert_called_once_with(tenant, region, app_template, "app-7")

    # capability_id: console.cleanup.cloud-template-reference
    def test_cloud_install_protects_transient_template_without_local_market_row(self):
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1", tenant_name="team-a", enterprise_id="eid-1")
        region = Obj(region_name="region-a")
        user = Obj(enterprise_id="eid-1", nick_name="tester")
        app = Obj(ID=7, governance_mode="KUBERNETES_NATIVE_SERVICE", app_id="app-7")
        market_app = Obj(app_id="model-1", app_name="Demo App", source="market")
        app_template = {"apps": [{"image": "goodrain.me/team/demo:v1"}], "arch": "amd64"}
        app_upgrade = mock.Mock()
        app_upgrade.install.return_value = []
        app_upgrade.new_app.components.return_value = []

        with patch("console.services.market_app_service.group_repo.get_group_by_id", return_value=app), \
                patch.object(market_app_service, "get_app_template", return_value=(app_template, market_app)), \
                patch("console.services.market_app_service.region_api.get_cluster_nodes_arch",
                      return_value=(None, {"list": ["amd64"]})), \
                patch("console.services.market_app_service.market_install_preflight_service.run",
                      return_value={"status": "pass", "should_block": False, "summary": "ok", "checks": []}), \
                patch.object(market_app_service, "_create_tenant_service_group", return_value=Obj()) as create_group, \
                patch("console.services.market_app_service.AppUpgrade", return_value=app_upgrade), \
                patch("console.services.market_app_service.enterprise_first_deploy_service.safe_bind_events"), \
                patch.object(market_app_service, "_create_rbdplugin_if_needed"), \
                patch.object(market_app_service, "_track_market_app_installed"):
            market_app_service.install_app(
                tenant, region, user, 7, "model-1", "1.2.3", "RainbondMarket", True, is_deploy=False)

        create_group.assert_called_once_with(
            "region-a", "tenant-1", "app-7", "model-1", "1.2.3", "Demo App",
            external_template=app_template)

    def test_install_app_dry_run_does_not_reconcile_rbdplugin(self):
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1", tenant_name="team-a", enterprise_id="eid-1")
        region = Obj(region_name="region-a")
        user = Obj(enterprise_id="eid-1", nick_name="tester")
        app = Obj(ID=7, tenant_id="tenant-1", governance_mode="KUBERNETES_NATIVE_SERVICE", app_id="app-7")
        market_app = Obj(app_id="model-1", app_name="Demo App", source="")
        app_template = {
            "apps": [],
            "arch": "amd64",
            "platform_plugin": {"is_platform_plugin": True, "plugin_id": "rainbond-agent"},
        }
        app_upgrade = mock.Mock()
        app_upgrade.new_app.components.return_value = []

        with patch("console.services.market_app_service.group_repo.get_group_by_id", return_value=app), \
                patch("console.services.market_app_service.ServiceGroup.objects.first", return_value=app), \
                patch("console.services.market_app_service.Tenants.objects.get", return_value=tenant), \
                patch.object(market_app_service, "get_app_template", return_value=(app_template, market_app)), \
                patch("console.services.market_app_service.market_install_preflight_service.run",
                      return_value={"status": "pass", "should_block": False, "summary": "ok", "checks": []}), \
                patch.object(market_app_service, "_create_tenant_service_group", return_value=Obj()), \
                patch("console.services.market_app_service.AppUpgrade", return_value=app_upgrade), \
                patch("console.services.market_app_service.enterprise_first_deploy_service.safe_bind_events"), \
                patch.object(market_app_service, "_create_rbdplugin_if_needed") as reconcile_plugin:
            result = market_app_service.install_app(
                tenant, region, user, 7, "model-1", "1.2.3", "localApplication", False,
                is_deploy=False, dry_run=True)

        self.assertEqual("Demo App", result)
        app_upgrade.preinstall.assert_called_once_with()
        app_upgrade.install.assert_not_called()
        reconcile_plugin.assert_not_called()

    def test_legacy_rbdplugin_helper_propagates_sync_failure(self):
        from console.exception.main import ServiceHandleException
        from console.services.market_app_service import market_app_service

        error = ServiceHandleException(
            msg="rbd_plugin_sync_validate_template_failed",
            msg_show="插件注册同步失败",
            status_code=502,
        )
        with patch("console.services.market_app_service.rbd_plugin_sync_service.reconcile",
                   side_effect=error):
            with self.assertRaises(ServiceHandleException) as context:
                market_app_service._create_rbdplugin_if_needed(
                    Obj(), Obj(), {"platform_plugin": {"is_platform_plugin": True}}, 23)

        self.assertIs(error, context.exception)

    def test_command_install_delegates_rbdplugin_reconciliation_after_install(self):
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1", tenant_name="team-a", enterprise_id="eid-1")
        region = Obj(region_name="region-a")
        user = Obj(enterprise_id="eid-1")
        app = Obj(app_id=7)
        app_template = {
            "group_key": "agent-model",
            "group_name": "AI助手",
            "arch": "amd64",
            "platform_plugin": {"is_platform_plugin": True, "plugin_id": "rainbond-agent"},
        }
        share_app = Obj(app_id="agent-model", arch="amd64")
        app_upgrade = mock.Mock()

        with patch("console.services.market_app_service.group_repo.get_group_by_id", return_value=app), \
                patch.object(market_app_service, "get_app_template_cmd", return_value=app_template), \
                patch("console.services.market_app_service.share_service.get_app_by_key", return_value=share_app), \
                patch("console.services.market_app_service.share_service.update_or_create_rainbond_center_app_version"), \
                patch("console.services.market_app_service.region_api.get_cluster_nodes_arch",
                      return_value=(None, {"list": ["amd64"]})), \
                patch.object(market_app_service, "_create_tenant_service_group", return_value=Obj()), \
                patch("console.services.market_app_service.AppUpgrade", return_value=app_upgrade), \
                patch.object(market_app_service, "_create_rbdplugin_if_needed") as reconcile_plugin:
            result = market_app_service.install_app_by_cmd(
                tenant, region, user, "7", "agent-model", "1.0.0", "https://market", "market-1")

        app_upgrade.install.assert_called_once_with()
        reconcile_plugin.assert_called_once_with(tenant, region, app_template, 7)
        self.assertEqual("AI助手", result)

    def test_plugin_install_delegates_rbdplugin_reconciliation_after_install(self):
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1", tenant_name="team-a", enterprise_id="eid-1")
        region = Obj(region_name="region-a")
        user = Obj(enterprise_id="eid-1")
        app = Obj(app_id=7)
        market_app = Obj(app_id="agent-model", app_name="AI助手")
        app_template = {
            "platform_plugin": {"is_platform_plugin": True, "plugin_id": "rainbond-agent"},
        }
        app_upgrade = mock.Mock()

        with patch("console.services.market_app_service.group_repo.get_or_create_default_group", return_value=app), \
                patch.object(market_app_service, "get_app_template", return_value=(app_template, market_app)), \
                patch.object(market_app_service, "_create_tenant_service_group", return_value=Obj()) as create_group, \
                patch("console.services.market_app_service.AppUpgrade", return_value=app_upgrade), \
                patch.object(market_app_service, "_create_rbdplugin_if_needed") as reconcile_plugin:
            result = market_app_service.install_plugin_app(
                tenant, region, user, "agent-model", "1.0.0", "market-1", True,
                "tenant-1", "region-a")

        app_upgrade.install_plugins.assert_called_once_with()
        create_group.assert_called_once_with(
            "region-a", "tenant-1", 7, "agent-model", "1.0.0", "AI助手",
            external_template=app_template)
        reconcile_plugin.assert_called_once_with(tenant, region, app_template, 7)
        self.assertEqual("AI助手", result)

    def test_install_service_tracks_market_install_after_successful_service_install(self):
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1", tenant_name="team-a", enterprise_id="eid-1")
        user = Obj(enterprise_id="eid-1", nick_name="tester")
        region = Obj(region_name="region-a")
        tenant_service_group = Obj(ID=9)
        market_app = Obj(app_id="model-1", app_name="Demo App", source="")
        market_app_version = Obj(
            version="1.2.3",
            update_time=None,
            app_template=json.dumps({
                "apps": [{"service_id": "old-service", "service_key": "component-a"}],
                "app_config_groups": [],
            }),
        )
        service = Obj(service_id="new-service", service_key="component-a")

        with patch("console.services.market_app_service.region_services.get_enterprise_region_by_region_name",
                   return_value=region), \
                patch.object(market_app_service, "_ensure_vm_template_allowed"), \
                patch.object(market_app_service, "_create_tenant_service_group",
                             return_value=tenant_service_group) as create_group, \
                patch.object(market_app_service, "_MarketAppService__save_component_meta", return_value=service), \
                patch.object(market_app_service, "_MarketAppService__save_service_deps"), \
                patch.object(market_app_service, "_MarketAppService__create_region_services", return_value=[service]), \
                patch.object(market_app_service, "_MarketAppService__create_service_plugins"), \
                patch.object(market_app_service, "_MarketAppService__create_dep_mnt"), \
                patch("console.services.market_app_service.telemetry_service", create=True) as telemetry:
            install_info = market_app_service.install_service(
                tenant, "region-a", user, 7, market_app, market_app_version, False, True, market_name="goodrain")

        self.assertEqual((tenant_service_group, []), install_info)
        expected_external_template = json.loads(market_app_version.app_template)
        expected_external_template["apps"][0]["update_time"] = None
        create_group.assert_called_once_with(
            "region-a", "tenant-1", 7, "model-1", "1.2.3", "Demo App",
            external_template=expected_external_template)
        telemetry.track_market_app_installed.assert_called_once_with(
            tenant=tenant,
            region_name="region-a",
            app_model_version="1.2.3",
            market_type="cloud",
        )


class MarketAppServicePlatformPluginPreflightTests(SimpleTestCase):
    def setUp(self):
        self.tenant = Obj(tenant_id="tenant-1", tenant_name="team-a", enterprise_id="eid-1")
        self.region = Obj(region_name="region-a")
        self.user = Obj(enterprise_id="eid-1", nick_name="tester")
        self.default_market = Obj(
            name="__platform_plugin__",
            url="https://default-market.example.com",
            domain="enterprise",
            access_key="default-market-access-key",
            enterprise_id="eid-1",
        )
        self.market_app = Obj(app_id="commercial-app-key", app_name="Commercial Plugin", source="market")
        self.app_version = Obj(
            app_template=json.dumps({"apps": []}),
            update_time="2026-08-13T00:00:00Z",
            arch="arm64",
        )
        self.preflight = {
            "status": "pass",
            "should_block": False,
            "summary": "ok",
            "checks": [],
        }

    def _preflight(self, app_model_key, market_name="__platform_plugin__"):
        from console.services.market_app_service import market_app_service

        return market_app_service.preflight_install_app(
            self.tenant,
            self.region,
            self.user,
            0,
            app_model_key,
            "2.3.4",
            market_name,
            True,
        )

    def test_authorized_commercial_plugin_uses_target_region_license_market(self):
        from console.repositories.app import (
            PLATFORM_PLUGIN_DEFAULT_URL,
            PLATFORM_PLUGIN_MARKET_DOMAIN,
            PLATFORM_PLUGIN_MARKET_NAME,
        )

        with patch("console.services.market_app_service.app_market_service.get_app_market",
                   return_value=(None, self.default_market)) as get_market, \
                patch("console.services.license.license_service.get_license_status", return_value={
                    "bean": {
                        "valid": True,
                        "plugin_mapping": {"rainbond-pipeline-ARM64": "commercial-app-key"},
                        "access_key": "licensed-market-access-key",
                    }
                }) as get_license_status, \
                patch("console.services.market_app_service.app_market_service.cloud_app_model_to_db_model",
                      return_value=(self.market_app, self.app_version)) as cloud_conversion, \
                patch("console.services.market_app_service.market_install_preflight_service.run",
                      return_value=self.preflight), \
                patch("console.services.market_app_service.vms.ensure_vm_platform_running"):
            result = self._preflight("commercial-app-key")

        get_market.assert_called_once_with("eid-1", PLATFORM_PLUGIN_MARKET_NAME, raise_exception=True)
        get_license_status.assert_called_once_with("eid-1", "region-a")
        market, app_key, version = cloud_conversion.call_args[0][:3]
        self.assertIsNot(market, self.default_market)
        self.assertEqual(PLATFORM_PLUGIN_MARKET_NAME, market.name)
        self.assertEqual(PLATFORM_PLUGIN_DEFAULT_URL, market.url)
        self.assertEqual(PLATFORM_PLUGIN_MARKET_DOMAIN, market.domain)
        self.assertEqual("licensed-market-access-key", market.access_key)
        self.assertEqual("eid-1", market.enterprise_id)
        self.assertEqual("commercial-app-key", app_key)
        self.assertEqual("2.3.4", version)
        self.assertTrue(cloud_conversion.call_args[1]["for_install"])
        self.assertEqual(self.preflight, result)
        self.assertNotIn("licensed-market-access-key", repr(result))

    def test_free_plugin_preserves_exact_synthetic_market_when_license_maps_other_plugins(self):
        with patch("console.services.market_app_service.app_market_service.get_app_market",
                   return_value=(None, self.default_market)), \
                patch("console.services.license.license_service.get_license_status", return_value={
                    "bean": {
                        "valid": True,
                        "plugin_mapping": {"rainbond-pipeline": "other-commercial-app-key"},
                        "access_key": "licensed-market-access-key",
                    }
                }), \
                patch("console.services.market_app_service.app_market_service.cloud_app_model_to_db_model",
                      return_value=(self.market_app, self.app_version)) as cloud_conversion, \
                patch("console.services.market_app_service.market_install_preflight_service.run",
                      return_value=self.preflight), \
                patch("console.services.market_app_service.vms.ensure_vm_platform_running"):
            result = self._preflight("free-app-key")

        self.assertIs(self.default_market, cloud_conversion.call_args[0][0])
        self.assertEqual("default-market-access-key", cloud_conversion.call_args[0][0].access_key)
        self.assertEqual("free-app-key", cloud_conversion.call_args[0][1])
        self.assertEqual(self.preflight, result)

    def test_authorized_commercial_plugin_without_access_key_fails_before_market_fetch(self):
        from console.exception.main import ServiceHandleException

        with patch("console.services.market_app_service.app_market_service.get_app_market",
                   return_value=(None, self.default_market)), \
                patch("console.services.license.license_service.get_license_status", return_value={
                    "bean": {
                        "valid": True,
                        "plugin_mapping": {"rainbond-pipeline": "commercial-app-key"},
                        "access_key": "",
                    }
                }), \
                patch("console.services.market_app_service.app_market_service.cloud_app_model_to_db_model",
                      return_value=(self.market_app, self.app_version)) as cloud_conversion:
            with self.assertRaises(ServiceHandleException) as context:
                self._preflight("commercial-app-key")

        self.assertIn("access_key", context.exception.msg)
        cloud_conversion.assert_not_called()

    def test_license_failure_does_not_break_free_plugin_preflight(self):
        with patch("console.services.market_app_service.app_market_service.get_app_market",
                   return_value=(None, self.default_market)), \
                patch("console.services.license.license_service.get_license_status",
                      side_effect=RuntimeError("license service unavailable")), \
                patch("console.services.market_app_service.app_market_service.cloud_app_model_to_db_model",
                      return_value=(self.market_app, self.app_version)) as cloud_conversion, \
                patch("console.services.market_app_service.market_install_preflight_service.run",
                      return_value=self.preflight), \
                patch("console.services.market_app_service.vms.ensure_vm_platform_running"):
            result = self._preflight("free-app-key")

        self.assertIs(self.default_market, cloud_conversion.call_args[0][0])
        self.assertEqual(self.preflight, result)

    def test_malformed_license_response_does_not_break_free_plugin_preflight(self):
        with patch("console.services.market_app_service.app_market_service.get_app_market",
                   return_value=(None, self.default_market)), \
                patch("console.services.license.license_service.get_license_status",
                      return_value={"bean": ["unexpected"]}), \
                patch("console.services.market_app_service.app_market_service.cloud_app_model_to_db_model",
                      return_value=(self.market_app, self.app_version)) as cloud_conversion, \
                patch("console.services.market_app_service.market_install_preflight_service.run",
                      return_value=self.preflight), \
                patch("console.services.market_app_service.vms.ensure_vm_platform_running"):
            result = self._preflight("free-app-key")

        self.assertIs(self.default_market, cloud_conversion.call_args[0][0])
        self.assertEqual(self.preflight, result)

    def test_non_boolean_license_valid_field_preserves_default_market(self):
        with patch("console.services.market_app_service.app_market_service.get_app_market",
                   return_value=(None, self.default_market)), \
                patch("console.services.license.license_service.get_license_status", return_value={
                    "bean": {
                        "valid": "false",
                        "plugin_mapping": {"rainbond-pipeline": "commercial-app-key"},
                        "access_key": "licensed-market-access-key",
                    }
                }), \
                patch("console.services.market_app_service.app_market_service.cloud_app_model_to_db_model",
                      return_value=(self.market_app, self.app_version)) as cloud_conversion, \
                patch("console.services.market_app_service.market_install_preflight_service.run",
                      return_value=self.preflight), \
                patch("console.services.market_app_service.vms.ensure_vm_platform_running"):
            result = self._preflight("commercial-app-key")

        self.assertIs(self.default_market, cloud_conversion.call_args[0][0])
        self.assertEqual("default-market-access-key", cloud_conversion.call_args[0][0].access_key)
        self.assertEqual(self.preflight, result)

    def test_non_platform_market_does_not_query_license(self):
        non_platform_market = Obj(name="goodrain", access_key="default-market-access-key")
        with patch("console.services.market_app_service.app_market_service.get_app_market",
                   return_value=(None, non_platform_market)), \
                patch("console.services.license.license_service.get_license_status") as get_license_status, \
                patch("console.services.market_app_service.app_market_service.cloud_app_model_to_db_model",
                      return_value=(self.market_app, self.app_version)) as cloud_conversion, \
                patch("console.services.market_app_service.market_install_preflight_service.run",
                      return_value=self.preflight), \
                patch("console.services.market_app_service.vms.ensure_vm_platform_running"):
            result = self._preflight("app-key", market_name="goodrain")

        get_license_status.assert_not_called()
        self.assertIs(non_platform_market, cloud_conversion.call_args[0][0])
        self.assertEqual(self.preflight, result)


class MarketAppServiceOfflineUpgradeTests(SimpleTestCase):
    class SourceCollection(list):
        def filter(self, *args, **kwargs):
            return self

    # capability_id: console.market-app.local-snapshot-offline-upgrade
    def test_local_snapshot_offline_upgrade_is_detected(self):
        from console.services.market_app_service import market_app_service

        installed_at = datetime.datetime(2026, 8, 14, 9, 0, 0)
        tenant = Obj(tenant_id="tenant-1", tenant_name="team-1", enterprise_id="enterprise-1")
        application = Obj(ID=23)
        component_group = Obj(ID=7, group_version="1.0.2")
        component = Obj(service_id="service-1", tenant_service_group_id=7)
        component_source = Obj(
            service_id="service-1",
            group_key="snapshot-template-1",
            version="1.0.2",
            get_market_name=lambda: None,
            is_install_from_cloud=lambda: False,
            get_template_update_time=lambda: installed_at,
        )
        local_app = Obj(
            app_id="snapshot-template-1",
            app_name="Snapshot App",
            create_user=1,
            create_team="team-1",
            pic="",
            source="local",
            describe="local snapshot",
            is_official=False,
            details="",
        )
        local_upgrade_version = Obj(version="1.0.3", update_time=installed_at)
        not_upgrade_record = Obj(ID=1, status="")
        component_groups = mock.MagicMock()
        component_groups.values_list.return_value = [7]
        component_groups.__iter__.return_value = iter([component_group])

        with patch("console.services.market_app_service.is_cloud_market_disabled", return_value=True), \
                patch("console.services.market_app_service.tenant_service_group_repo.get_group_by_app_id",
                      return_value=component_groups), \
                patch("console.services.market_app_service.group_service.get_component_and_resource_by_group_ids",
                      return_value=([component], [component_source])), \
                patch.object(market_app_service, "_get_gray_release_info_from_db", return_value={}), \
                patch("console.services.market_app_service.rainbond_app_repo.get_rainbond_app_and_version",
                      return_value=(local_app, None)), \
                patch("console.services.market_app_service.rainbond_app_repo.get_rainbond_app_versions",
                      return_value=[local_upgrade_version]), \
                patch("console.services.market_app_service.upgrade_service.get_app_not_upgrade_record",
                      return_value=not_upgrade_record):
            result = market_app_service.get_market_apps_in_app("rainbond", tenant, application)

        self.assertEqual(1, len(result))
        self.assertEqual("1.0.2", result[0]["current_version"])
        self.assertTrue(result[0]["can_upgrade"])
        self.assertIn("1.0.3", result[0]["upgrade_versions"])

    # capability_id: console.market-app.local-snapshot-offline-upgrade
    def test_local_snapshot_versions_still_use_local_repository_when_offline(self):
        from console.services.market_app_service import market_app_service

        installed_at = datetime.datetime(2026, 8, 14, 9, 0, 0)
        tenant = Obj(enterprise_id="enterprise-1")
        service = Obj(tenant_id="tenant-1", service_id="service-1")
        component_source = Obj(
            group_key="snapshot-template-1",
            version="1.0.2",
            get_market_name=lambda: None,
            is_install_from_cloud=lambda: False,
            get_template_update_time=lambda: installed_at,
        )
        local_upgrade_version = Obj(version="1.0.3", update_time=installed_at)

        with patch("console.services.market_app_service.is_cloud_market_disabled", return_value=True), \
                patch("console.services.market_app_service.service_source_repo.get_service_source",
                      return_value=component_source), \
                patch("console.services.market_app_service.rainbond_app_repo.get_rainbond_app_versions",
                      return_value=[local_upgrade_version]) as get_local_versions, \
                patch("console.services.market_app_service.app_market_repo.get_app_market_by_name") as get_market:
            result = market_app_service.list_upgradeable_versions(tenant, service)

        self.assertEqual(["1.0.3"], result)
        get_local_versions.assert_called_once_with("snapshot-template-1")
        get_market.assert_not_called()

    # capability_id: console.app-upgrade.remote-offline-market-guard
    def test_remote_component_versions_skip_market_lookup_when_offline(self):
        from console.services.market_app_service import market_app_service

        tenant = Obj(enterprise_id="enterprise-1")
        service = Obj(tenant_id="tenant-1", service_id="service-1")
        component_source = Obj(
            group_key="cloud-template-1",
            version="1.0.2",
            get_market_name=lambda: "goodrain",
            is_install_from_cloud=lambda: True,
            get_template_update_time=lambda: None,
        )

        with patch("console.services.market_app_service.is_cloud_market_disabled", return_value=True), \
                patch("console.services.market_app_service.service_source_repo.get_service_source",
                      return_value=component_source), \
                patch("console.services.market_app_service.app_market_repo.get_app_market_by_name") as get_market:
            result = market_app_service.list_upgradeable_versions(tenant, service)

        self.assertEqual([], result)
        get_market.assert_not_called()

    # capability_id: console.app-upgrade.remote-offline-market-guard
    def test_remote_model_versions_skip_market_lookup_when_offline(self):
        from console.services.market_app_service import market_app_service

        component_source = Obj(
            group_key="cloud-template-1",
            version="1.0.2",
            get_market_name=lambda: "goodrain",
            is_install_from_cloud=lambda: True,
            get_template_update_time=lambda: None,
        )
        sources = self.SourceCollection([component_source])

        with patch("console.services.market_app_service.is_cloud_market_disabled", return_value=True), \
                patch("console.services.market_app_service.group_service.get_component_and_resource_by_group_ids",
                      return_value=([], sources)), \
                patch("console.services.market_app_service.app_market_repo.get_app_market_by_name") as get_market:
            result = market_app_service.get_models_upgradeable_version(
                "enterprise-1", "cloud-template-1", "app-1", "7")

        self.assertEqual([], result)
        get_market.assert_not_called()

    # capability_id: console.app-upgrade.remote-offline-market-guard
    def test_remote_record_versions_skip_market_lookup_when_offline(self):
        from console.services.market_app_service import market_app_service

        source = Obj(
            get_market_name=lambda: "goodrain",
            get_template_update_time=lambda: None,
        )
        component_group = Obj(
            app_model_key="cloud-template-1",
            version="1.0.2",
            app_template_source=lambda: source,
            is_install_from_cloud=lambda: True,
        )
        record = Obj(upgrade_group_id=7, old_version="1.0.2")

        with patch("console.services.market_app_service.is_cloud_market_disabled", return_value=True), \
                patch("console.services.market_app_service.tenant_service_group_repo.get_component_group"), \
                patch("console.services.market_app_service.ComponentGroup", return_value=component_group), \
                patch("console.services.market_app_service.app_market_repo.get_app_market_by_name") as get_market:
            result = market_app_service.list_app_upgradeable_versions("enterprise-1", record)

        self.assertEqual([], result)
        get_market.assert_not_called()


class MarketAppServiceResourceLimitTests(UnitTestCase):
    # capability_id: console.market-app.install-unlimited-resources
    def test_init_component_from_market_app_preserves_explicit_unlimited_cpu_and_memory(self):
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1")
        user = Obj(pk=1)
        app = {
            "service_cname": "nginx",
            "service_key": "service-1",
            "image": "registry.example.com/nginx:alpine",
            "share_image": "goodrain.me/nginx:20260622152758",
            "cmd": "",
            "extend_method": "stateless_multiple",
            "version": "alpine",
            "deploy_version": "20260622152758",
            "service_type": "application",
            "memory": 0,
            "cpu": 0,
            "extend_method_map": {
                "min_node": 1,
                "min_memory": 64,
                "init_memory": 0,
                "max_memory": 65536,
                "step_memory": 64,
            },
        }

        with mock.patch("console.services.market_app_service.TenantServiceInfo.save"):
            component = market_app_service._MarketAppService__init_component_from_market_app(
                tenant, "demo-region", user, app, 7)

        self.assertEqual(0, component.min_memory)
        self.assertEqual(0, component.min_cpu)
        self.assertEqual(0, component.total_memory)

    def test_init_component_from_market_app_defaults_daemonset_node_when_node_scaling_is_absent(self):
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1")
        user = Obj(pk=1)
        app = {
            "service_cname": "agent",
            "service_key": "service-1",
            "image": "registry.example.com/agent:alpine",
            "share_image": "goodrain.me/agent:20260622152758",
            "cmd": "",
            "extend_method": "daemonset",
            "version": "alpine",
            "deploy_version": "20260622152758",
            "service_type": "application",
            "extend_method_map": {
                "min_memory": 64,
                "init_memory": 1024,
                "max_memory": 65536,
                "step_memory": 64,
                "container_cpu": 600,
            },
        }

        with mock.patch("console.services.market_app_service.TenantServiceInfo.save"):
            component = market_app_service._MarketAppService__init_component_from_market_app(
                tenant, "demo-region", user, app, 7)

        self.assertEqual(1, component.min_node)
        self.assertEqual(1024, component.min_memory)
        self.assertEqual(600, component.min_cpu)
        self.assertEqual(1024, component.total_memory)


class MarketAppServiceCreateRainbondAppTests(SimpleTestCase):
    def create_rainbond_app(self, market_app_service, enterprise_id, app_info, app_id):
        return market_app_service.create_rainbond_app.__wrapped__(
            market_app_service, enterprise_id, app_info, app_id)

    # capability_id: console.market-app.create-template-scope-name
    def test_create_rainbond_app_allows_enterprise_template_named_like_team_snapshot(self):
        from console.services.market_app_service import market_app_service

        existing_team_snapshot = Obj(app_name="demo-app", enterprise_id="eid-1", scope="team", create_team="demo-team")

        class QuerySet(object):
            def __init__(self, first_result):
                self.first_result = first_result

            def first(self):
                return self.first_result

        class Manager(object):
            def __init__(self):
                self.calls = []

            def filter(self, **kwargs):
                self.calls.append(kwargs)
                if kwargs.get("enterprise_id") == "eid-1" and kwargs.get("scope") == "enterprise":
                    return QuerySet(None)
                return QuerySet(existing_team_snapshot)

        manager = Manager()

        def build_app(**kwargs):
            return Obj(save=mock.Mock(), **kwargs)

        app_info = {
            "app_name": "demo-app",
            "create_user": 7,
            "create_team": "demo-team",
            "pic": "",
            "source": "local",
            "dev_status": "",
            "scope": "enterprise",
            "describe": "publish snapshot to internal library",
            "details": "",
            "tag_ids": [],
        }

        with mock.patch("console.services.market_app_service.RainbondCenterApp") as app_model, \
                mock.patch("console.services.market_app_service.app_tag_repo.create_app_tags_relation"):
            app_model.objects = manager
            app_model.side_effect = build_app

            created = self.create_rainbond_app(market_app_service, "eid-1", app_info, "enterprise-app-id")

        self.assertIsNotNone(created)
        self.assertEqual(created.scope, "enterprise")
        self.assertEqual(created.app_name, "demo-app")
        self.assertEqual(manager.calls[0], {
            "app_name": "demo-app",
            "enterprise_id": "eid-1",
            "scope": "enterprise",
        })

    # capability_id: console.market-app.create-template-scope-name
    def test_create_rainbond_app_rejects_duplicate_enterprise_template_name_in_same_enterprise(self):
        from console.services.market_app_service import market_app_service

        existing_enterprise_template = Obj(
            app_name="demo-app", enterprise_id="eid-1", scope="enterprise", create_team="demo-team")
        duplicate_query = mock.Mock()
        duplicate_query.first.return_value = existing_enterprise_template

        app_info = {
            "app_name": "demo-app",
            "create_user": 7,
            "create_team": "demo-team",
            "pic": "",
            "source": "local",
            "dev_status": "",
            "scope": "enterprise",
            "describe": "duplicate enterprise template",
            "details": "",
            "tag_ids": [],
        }

        with mock.patch("console.services.market_app_service.RainbondCenterApp") as app_model:
            app_model.objects.filter.return_value = duplicate_query

            created = self.create_rainbond_app(market_app_service, "eid-1", app_info, "enterprise-app-id")

        self.assertIsNone(created)
        app_model.assert_not_called()

    # capability_id: console.market-app.create-template-scope-name
    def test_create_rainbond_app_rejects_duplicate_team_template_name_in_same_team(self):
        from console.services.market_app_service import market_app_service

        existing_team_template = Obj(app_name="demo-app", enterprise_id="eid-1", scope="team", create_team="demo-team")
        duplicate_query = mock.Mock()
        duplicate_query.filter.return_value = duplicate_query
        duplicate_query.first.return_value = existing_team_template

        app_info = {
            "app_name": "demo-app",
            "create_user": 7,
            "create_team": "demo-team",
            "pic": "",
            "source": "local",
            "dev_status": "",
            "scope": "team",
            "describe": "duplicate team template",
            "details": "",
            "tag_ids": [],
        }

        with mock.patch("console.services.market_app_service.RainbondCenterApp") as app_model:
            app_model.objects.filter.return_value = duplicate_query

            created = self.create_rainbond_app(market_app_service, "eid-1", app_info, "team-app-id")

        self.assertIsNone(created)
        app_model.objects.filter.assert_called_once_with(app_name="demo-app", enterprise_id="eid-1", scope="team")
        duplicate_query.filter.assert_called_once_with(create_team="demo-team")
        app_model.assert_not_called()

    # capability_id: console.market-app.create-template-scope-name
    def test_create_rainbond_app_allows_team_template_named_like_another_team_snapshot(self):
        from console.services.market_app_service import market_app_service

        existing_other_team_template = Obj(
            app_name="demo-app", enterprise_id="eid-1", scope="team", create_team="other-team")
        duplicate_query = mock.Mock()
        duplicate_query.first.return_value = existing_other_team_template
        target_team_query = mock.Mock()
        target_team_query.first.return_value = None
        duplicate_query.filter.return_value = target_team_query

        def build_app(**kwargs):
            return Obj(save=mock.Mock(), **kwargs)

        app_info = {
            "app_name": "demo-app",
            "create_user": 7,
            "create_team": "target-team",
            "pic": "",
            "source": "local",
            "dev_status": "",
            "scope": "team",
            "describe": "publish snapshot to another team",
            "details": "",
            "tag_ids": [],
        }

        with mock.patch("console.services.market_app_service.RainbondCenterApp") as app_model, \
                mock.patch("console.services.market_app_service.app_tag_repo.create_app_tags_relation"):
            app_model.objects.filter.return_value = duplicate_query
            app_model.side_effect = build_app

            created = self.create_rainbond_app(market_app_service, "eid-1", app_info, "team-app-id")

        self.assertIsNotNone(created)
        self.assertEqual(created.scope, "team")
        self.assertEqual(created.create_team, "target-team")
        app_model.objects.filter.assert_called_once_with(app_name="demo-app", enterprise_id="eid-1", scope="team")
        duplicate_query.filter.assert_called_once_with(create_team="target-team")
        target_team_query.first.assert_called_once_with()


class MarketAppServicePortPersistenceTests(SimpleTestCase):

    def test_legacy_install_normalizes_port_service_flags(self):
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1")
        region = Obj(region_id="region-1")
        service = Obj(tenant_id="tenant-1", service_id="service-1", service_alias="gr123456")
        ports = [
            {"container_port": 5000},
            {"container_port": 5001, "is_inner_service": "false", "is_outer_service": 0},
            {"container_port": 5002, "is_inner_service": False, "is_outer_service": True},
        ]

        with patch("console.services.market_app_service.port_repo.bulk_create") as bulk_create, \
                patch("console.services.market_app_service.domain_service.create_default_gateway_rule") as create_rule:
            market_app_service._MarketAppService__save_port(tenant, region, service, ports, {}, "app-1")

        saved_ports = bulk_create.call_args.args[0]
        self.assertEqual([(False, False), (False, False), (True, True)], [
            (port.is_inner_service, port.is_outer_service) for port in saved_ports
        ])
        create_rule.assert_called_once_with(tenant, region, service, saved_ports[2], "app-1")

    @patch("console.services.market_app_service.group_repo.get_by_service_id")
    @patch("console.services.market_app_service.MarketAppService._MarketAppService__handle_k8s_service_name")
    def test_legacy_install_creates_connect_info_for_outer_port_with_inner_disabled(
            self, mock_handle_k8s_service_name, mock_get_group_by_service_id):
        from console.enum.app import GovernanceModeEnum
        from console.services.market_app_service import market_app_service

        mock_get_group_by_service_id.return_value = Obj(
            governance_mode=GovernanceModeEnum.KUBERNETES_NATIVE_SERVICE.name
        )
        mock_handle_k8s_service_name.return_value = "web-service"
        tenant = Obj(tenant_id="tenant-1")
        service = Obj(service_id="service-1", service_alias="gr123456")

        _, outer_envs = market_app_service._MarketAppService__handle_service_connect_info(
            tenant,
            service,
            [{"container_port": 5000, "port_alias": "WEB", "is_inner_service": False, "is_outer_service": True}],
            [],
        )

        self.assertEqual({"WEB_HOST": "web-service", "WEB_PORT": 5000}, {
            env["attr_name"]: env["attr_value"] for env in outer_envs
        })

    # capability_id: console.market-app.persist-ports-before-tcp-rules
    def test_save_outer_tcp_ports_creates_gateway_rules_after_persisting_ports(self):
        from console.services.market_app_service import market_app_service

        domain_module = importlib.import_module("console.services.app_config.domain_service")
        tenant = Obj(tenant_id="tenant-1", tenant_name="team-1")
        region = Obj(region_id="region-1")
        service = Obj(service_id="service-1", service_alias="gr123456", service_cname="Database",
                      service_region="region-1")
        ports = [
            {"container_port": port, "protocol": "tcp", "is_outer_service": True}
            for port in (3306, 6379)
        ]
        persisted_ports = {}

        def persist_ports(created_ports):
            persisted_ports.update({port.container_port: port for port in created_ports})

        def find_port(tenant_id, service_id, container_port):
            return persisted_ports.get(container_port)

        with patch("console.services.market_app_service.port_repo.bulk_create", side_effect=persist_ports), \
                patch.object(domain_module.port_repo, "get_service_port_by_port", side_effect=find_port), \
                patch.object(domain_module.region_api, "api_gateway_bind_tcp_domain",
                             side_effect=[{"bean": 30001}, {"bean": 30002}]) as bind_tcp, \
                patch.object(domain_module.tcp_domain, "create_service_tcp_domains") as save_rule:
            market_app_service._MarketAppService__save_port(tenant, region, service, ports, {}, "app-1")

        self.assertEqual([3306, 6379], sorted(persisted_ports))
        self.assertEqual([
            mock.call(region="region-1", tenant_name="team-1", k8s_service_name="gr123456",
                      container_port=port, app_id="app-1", protocol="tcp")
            for port in (3306, 6379)
        ], bind_tcp.call_args_list)
        self.assertEqual(["0.0.0.0:30001", "0.0.0.0:30002"], [call.args[2] for call in save_rule.call_args_list])

    @patch("console.services.market_app_service.group_repo.get_by_service_id")
    @patch("console.services.market_app_service.MarketAppService._MarketAppService__handle_k8s_service_name")
    def test_handle_service_connect_info_tracks_resolved_names_per_port(
            self, mock_handle_k8s_service_name, mock_get_group_by_service_id):
        from console.enum.app import GovernanceModeEnum
        from console.services.market_app_service import market_app_service

        mock_get_group_by_service_id.return_value = Obj(
            governance_mode=GovernanceModeEnum.KUBERNETES_NATIVE_SERVICE.name
        )
        mock_handle_k8s_service_name.side_effect = ["java-maven-demo-gray", "java-maven-demo-gray-admin"]

        tenant = Obj(tenant_id="tenant-1")
        service = Obj(service_id="service-1", service_alias="gr123456")
        ports = [
            {
                "container_port": 5000,
                "port_alias": "WEB",
                "is_inner_service": True,
                "k8s_service_name": "java-maven-demo",
            },
            {
                "container_port": 5001,
                "port_alias": "ADMIN",
                "is_inner_service": True,
                "k8s_service_name": "java-maven-demo-admin",
            },
        ]

        port_k8s_svc_name, outer_envs = market_app_service._MarketAppService__handle_service_connect_info(
            tenant, service, ports, []
        )

        self.assertEqual({
            "service-1:5000": "java-maven-demo-gray",
            "service-1:5001": "java-maven-demo-gray-admin",
        }, port_k8s_svc_name)
        env_map = {env["attr_name"]: env["attr_value"] for env in outer_envs}
        self.assertEqual("java-maven-demo-gray", env_map["WEB_HOST"])
        self.assertEqual(5000, env_map["WEB_PORT"])
        self.assertEqual("java-maven-demo-gray-admin", env_map["ADMIN_HOST"])
        self.assertEqual(5001, env_map["ADMIN_PORT"])

    @patch("console.services.market_app_service.port_repo.bulk_create")
    def test_save_port_uses_resolved_k8s_service_names(self, mock_bulk_create):
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1")
        region = Obj(region_id="region-1")
        service = Obj(tenant_id="tenant-1", service_id="service-1", service_alias="gr123456")
        ports = [
            {
                "container_port": 5000,
                "protocol": "http",
                "port_alias": "WEB",
                "is_inner_service": True,
                "is_outer_service": False,
                "k8s_service_name": "java-maven-demo",
            },
            {
                "container_port": 5001,
                "protocol": "http",
                "port_alias": "ADMIN",
                "is_inner_service": True,
                "is_outer_service": False,
                "k8s_service_name": "java-maven-demo-admin",
            },
        ]

        market_app_service._MarketAppService__save_port(
            tenant=tenant,
            region=region,
            service=service,
            ports=ports,
            port_k8s_svc_name={
                "service-1:5000": "java-maven-demo-gray",
                "service-1:5001": "java-maven-demo-gray-admin",
            },
            app_id="app-1",
            skip_create_domain=True,
        )

        created_ports = mock_bulk_create.call_args[0][0]
        self.assertEqual(["java-maven-demo-gray", "java-maven-demo-gray-admin"],
                         [port.k8s_service_name for port in created_ports])

    # capability_id: console.market-app.skip-default-domain-for-gray-install
    @patch("console.services.market_app_service.port_repo.bulk_create")
    @patch("console.services.market_app_service.domain_service.create_default_gateway_rule")
    def test_save_outer_port_skips_default_domain_for_gray_install(self, mock_create_default_gateway_rule,
                                                                   mock_bulk_create):
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1")
        region = Obj(region_id="region-1")
        service = Obj(tenant_id="tenant-1", service_id="service-1", service_alias="gr123456")
        ports = [{
            "container_port": 5000,
            "protocol": "http",
            "port_alias": "WEB",
            "is_inner_service": True,
            "is_outer_service": True,
            "k8s_service_name": "java-maven-demo",
        }]

        market_app_service._MarketAppService__save_port(
            tenant=tenant,
            region=region,
            service=service,
            ports=ports,
            port_k8s_svc_name={"service-1:5000": "java-maven-demo-gray"},
            app_id="app-1",
            skip_create_domain=True,
        )

        mock_create_default_gateway_rule.assert_not_called()
        mock_bulk_create.assert_called_once()
        created_ports = mock_bulk_create.call_args.args[0]
        self.assertEqual(1, len(created_ports))
        self.assertEqual("service-1", created_ports[0].service_id)
        self.assertEqual(5000, created_ports[0].container_port)
        self.assertTrue(created_ports[0].is_outer_service)
        self.assertEqual("java-maven-demo-gray", created_ports[0].k8s_service_name)


class MarketAppServiceVMGuardTests(SimpleTestCase):
    def test_market_app_service_imports_with_app_version_service(self):
        sys.modules.pop("console.services.market_app_service", None)
        sys.modules.pop("console.services.app_version_service", None)

        market_app_service_module = importlib.import_module("console.services.market_app_service")
        app_version_service_module = importlib.import_module("console.services.app_version_service")

        self.assertTrue(hasattr(market_app_service_module, "market_app_service"))
        self.assertTrue(hasattr(app_version_service_module, "app_version_service"))

    # capability_id: console.market-app.vm-runtime-status-guard
    def test_install_app_rejects_vm_template_when_vm_plugin_not_running(self):
        from console.exception.main import ServiceHandleException
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1", tenant_name="demo-team", enterprise_id="eid")
        region = Obj(region_name="demo-region")
        user = Obj(enterprise_id="eid", nick_name="tester")
        app = Obj(ID=7, governance_mode="KUBERNETES_NATIVE_SERVICE", app_id="app-7")
        market_app = Obj(app_id="model-1", app_name="vm-template")
        app_template = {
            "apps": [
                {
                    "service_cname": "vm-service",
                    "extend_method": "vm",
                    "service_type": "vm",
                }
            ]
        }

        with patch("console.services.market_app_service.group_repo.get_group_by_id", return_value=app), \
                patch.object(market_app_service, "get_app_template", return_value=(app_template, market_app)), \
                patch("console.services.market_app_service.region_api.get_cluster_nodes_arch",
                      return_value=(None, {"list": ["amd64"]})), \
                patch("console.services.market_app_service.vms.ensure_vm_platform_running",
                      side_effect=ServiceHandleException(
                          msg="vm plugin not running",
                          msg_show="虚拟机功能未正常运行，不允许执行虚拟机相关操作",
                          status_code=412,
                      )) as ensure_guard:
            with self.assertRaises(ServiceHandleException) as context:
                market_app_service.install_app(
                    tenant,
                    region,
                    user,
                    7,
                    "model-1",
                    "1.0.0",
                    None,
                    False,
                    False,
                    False,
                )

        ensure_guard.assert_called_once_with("eid", "demo-region")
        self.assertEqual(412, context.exception.status_code)
        self.assertEqual("虚拟机功能未正常运行，不允许执行虚拟机相关操作", context.exception.msg_show)

    # capability_id: console.market-app.vm-runtime-status-guard
    def test_install_app_ignores_stale_vm_service_type_for_container_template(self):
        from console.services.market_app_service import market_app_service

        tenant = Obj(tenant_id="tenant-1", tenant_name="demo-team", enterprise_id="eid")
        app_template = {
            "apps": [
                {
                    "service_cname": "rabbitmq",
                    "extend_method": "stateless_multiple",
                    "service_source": "docker_image",
                    "service_type": "vm",
                }
            ]
        }

        with patch("console.services.market_app_service.vms.ensure_vm_platform_running") as ensure_guard:
            market_app_service._ensure_vm_template_allowed(tenant, "demo-region", app_template)

        ensure_guard.assert_not_called()


# capability_id: console.market-app.delete-version-endpoint
class CenterPoolAppVersionViewTests(SimpleTestCase):
    def test_delete_version_looks_up_app_by_app_id_before_deleting(self):
        from console.views.center_pool.apps import AppVersionUDView

        view = AppVersionUDView()
        view.user = Obj(user_id="user-1", enterprise_id="enterprise-1")
        app = Obj(app_name="Demo App")

        with patch(
                "console.views.center_pool.apps.rainbond_app_repo.get_rainbond_app_by_app_id",
                return_value=app) as get_app, \
                patch("console.views.center_pool.apps.market_app_service.delete_rainbond_app_version") as delete_version, \
                patch("console.views.center_pool.apps.operation_log_service.generate_generic_comment",
                      return_value="delete version") as generate_comment, \
                patch("console.views.center_pool.apps.operation_log_service.create_component_library_log") as create_log:
            response = view.delete(Obj(), "enterprise-1", "app-1", "1.0.0")

        self.assertEqual(200, response.status_code)
        get_app.assert_called_once_with("app-1")
        delete_version.assert_called_once_with("enterprise-1", "app-1", "1.0.0")
        generate_comment.assert_called_once()
        create_log.assert_called_once_with(user=view.user, comment="delete version", enterprise_id="enterprise-1")


# capability_id: console.market-app.version-order-desc
class MarketAppVersionOrderingTests(SimpleTestCase):
    def test_visible_market_app_versions_are_sorted_newest_first(self):
        from console.services.market_app_service import market_app_service

        app = Obj(app_id="app-1")
        versions = [
            Obj(app_id="app-1", version="0.1", version_alias="", dev_status="", arch="", is_complete=True,
                app_template="{}"),
            Obj(app_id="app-1", version="0.2", version_alias="", dev_status="", arch="", is_complete=True,
                app_template="{}"),
            Obj(app_id="app-1", version="0.3", version_alias="", dev_status="", arch="", is_complete=True,
                app_template="{}"),
        ]

        with patch("console.services.market_app_service.rainbond_app_repo.get_rainbond_app_version_by_app_ids",
                   return_value=versions), \
                patch.object(market_app_service, "_get_rainbond_app_min_memory", return_value={"app-1": 0}):
            market_app_service._patch_rainbond_app_versions([app], True, ["app-1"])

        self.assertEqual(["0.3", "0.2", "0.1"], [item["version"] for item in app.versions_info])
