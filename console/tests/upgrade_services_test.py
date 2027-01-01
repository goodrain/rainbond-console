# -*- coding: utf-8 -*-
import collections
import os
import sys
from types import ModuleType, SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch

for attr in ("Mapping", "MutableMapping", "Sequence", "Iterable", "Iterator"):
    if not hasattr(collections, attr):
        setattr(collections, attr, getattr(collections.abc, attr))

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "openapi-client")))
sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))
if "openapi_client" not in sys.modules:
    openapi_client_module = ModuleType("openapi_client")
    configuration_module = ModuleType("openapi_client.configuration")
    rest_module = ModuleType("openapi_client.rest")

    class _DummyConfiguration(object):
        def __init__(self):
            self.client_side_validation = False
            self.host = ""
            self.api_key = {}

    class _DummyApiException(Exception):
        status = 500
        body = ""

    openapi_client_module.ApiClient = object
    openapi_client_module.MarketOpenapiApi = object
    configuration_module.Configuration = _DummyConfiguration
    rest_module.ApiException = _DummyApiException

    sys.modules["openapi_client"] = openapi_client_module
    sys.modules["openapi_client.configuration"] = configuration_module
    sys.modules["openapi_client.rest"] = rest_module

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")

import django  # noqa: E402

django.setup()

from console.models.main import AppUpgradeRecordType, UpgradeStatus  # noqa: E402
from console.exception.main import ServiceHandleException  # noqa: E402
from console.services import upgrade_services as upgrade_services_module  # noqa: E402
from console.services.upgrade_services import UpgradeService  # noqa: E402


class UpgradeFailedComponentRetryTests(TestCase):
    def test_retry_dispatches_failed_components_and_preserves_successful_components(self):
        service = UpgradeService()
        tenant, user = object(), object()
        for operation, failure, active in (
                (AppUpgradeRecordType.UPGRADE.value, UpgradeStatus.UPGRADE_FAILED.value, UpgradeStatus.UPGRADING.value),
                (AppUpgradeRecordType.ROLLBACK.value, UpgradeStatus.ROLLBACK_FAILED.value, UpgradeStatus.ROLLING.value)):
            with self.subTest(operation=operation):
                record = MagicMock(ID=33, record_type=operation)
                record.can_deploy.return_value = True
                failed = SimpleNamespace(event_id="failed-event", service_id="java", status=failure)
                successful = SimpleNamespace(event_id="success-event", service_id="mysql",
                                             status=UpgradeStatus.UPGRADED.value)
                events = [{"service_id": "java", "event_id": "retry-event"}]
                with patch.object(upgrade_services_module.component_upgrade_record_repo, "list_by_app_record_id",
                                  return_value=[successful, failed]), \
                        patch.object(upgrade_services_module.app_manage_service, "batch_operations",
                                     return_value=events) as dispatch, \
                        patch.object(upgrade_services_module.upgrade_repo, "change_app_record_status") as status, \
                        patch.object(service, "_update_component_records") as update:
                    self.assertEqual(service.deploy(tenant, "region", user, record), events)
                dispatch.assert_called_once_with(tenant, "region", user, "deploy", ["java"])
                status.assert_called_once_with(record, active)
                self.assertEqual(list(update.call_args.args[1]), [failed])


class FakeAppRecord(object):
    def __init__(self, record_type, status):
        self.record_type = record_type
        self.status = status


class FakeComponentRecord(object):
    def __init__(self, status):
        self.status = status


# capability_id: console.app-upgrade.runtime-readiness
class UpgradeRuntimeReadinessTests(TestCase):
    def setUp(self):
        self.service = UpgradeService()
        self.record = SimpleNamespace(ID=7, tenant_id="tenant")
        self.components = [
            {"service_id": "active", "service_cname": "backend", "event_id": "event"},
            {"service_id": "optional", "service_cname": "health", "event_id": None},
        ]
        tenant_patch = patch.object(upgrade_services_module.Tenants.objects, "get",
                                    return_value=SimpleNamespace(enterprise_id="enterprise"))
        self.tenant = tenant_patch.start()
        self.addCleanup(tenant_patch.stop)
        api_patch = patch.object(upgrade_services_module.region_api, "service_status")
        self.api = api_patch.start()
        self.addCleanup(api_patch.stop)

    def runtime(self, statuses):
        self.api.return_value = {"list": [{"service_id": key, "status": value} for key, value in statuses.items()]}
        return self.service.get_upgrade_runtime_state("team", "region", self.record, self.components)

    def test_successful_operation_can_still_wait_for_new_workload(self):
        result = self.runtime({"active": "upgrade", "optional": "closed"})
        self.assertEqual(result["status"], "pending")
        self.assertEqual(result["components"][0], {
            "service_id": "active", "service_cname": "backend", "status": "upgrade"})
        self.tenant.assert_called_once_with(tenant_id="tenant", tenant_name="team")

    def test_running_target_and_unchanged_closed_component_are_ready(self):
        self.assertEqual(self.runtime({"active": "running", "optional": "closed"})["status"], "ready")

    def test_operated_closed_component_is_not_ready(self):
        self.components[1]["event_id"] = "another-event"
        self.assertEqual(self.runtime({"active": "running", "optional": "closed"})["status"], "pending")

    def test_abnormal_is_distinct_from_waiting(self):
        self.assertEqual(self.runtime({"active": "abnormal", "optional": "closed"})["status"], "abnormal")

    def test_missing_runtime_is_unknown(self):
        self.assertEqual(self.runtime({"active": "running"})["status"], "unknown")

    def test_unavailable_api_is_unknown_and_does_not_break_record(self):
        self.api.side_effect = RuntimeError("unavailable")
        result = self.service.get_upgrade_runtime_state("team", "region", self.record, self.components)
        self.assertEqual(result["status"], "unknown")

    def test_wrong_tenant_does_not_query_region(self):
        self.tenant.side_effect = upgrade_services_module.Tenants.DoesNotExist
        result = self.service.get_upgrade_runtime_state("other-team", "region", self.record, self.components)
        self.assertEqual(result["status"], "unknown")
        self.api.assert_not_called()

    def test_detail_keeps_existing_status_and_adds_runtime_state(self):
        record = SimpleNamespace(ID=7, is_finished=lambda: True)
        runtime = {"status": "pending", "components": []}
        with patch.object(upgrade_services_module.upgrade_repo, "get_by_record_id", return_value=record), \
                patch.object(self.service, "serialized_upgrade_record", return_value={"status": 3, "service_record": []}), \
                patch.object(self.service, "get_upgrade_runtime_state", return_value=runtime, create=True):
            result = self.service.get_app_upgrade_record("team", "region", "7")
        self.assertEqual(result["status"], 3)
        self.assertEqual(result["runtime_state"], runtime)


# capability_id: console.app-upgrade.record-status-summary
class UpgradeServiceRecordStatusTests(TestCase):
    def setUp(self):
        self.service = UpgradeService()

    def test_update_app_record_status_keeps_upgrading_when_any_component_unfinished(self):
        app_record = FakeAppRecord(AppUpgradeRecordType.UPGRADE.value, UpgradeStatus.UPGRADING.value)
        component_records = [
            FakeComponentRecord(UpgradeStatus.UPGRADED.value),
            FakeComponentRecord(UpgradeStatus.UPGRADING.value),
        ]

        self.service._update_app_record_status(app_record, component_records)

        self.assertEqual(UpgradeStatus.UPGRADING.value, app_record.status)

    def test_update_app_record_status_marks_partial_upgrade_for_mixed_success_and_failure(self):
        app_record = FakeAppRecord(AppUpgradeRecordType.UPGRADE.value, UpgradeStatus.UPGRADING.value)
        component_records = [
            FakeComponentRecord(UpgradeStatus.UPGRADED.value),
            FakeComponentRecord(UpgradeStatus.UPGRADE_FAILED.value),
        ]

        self.service._update_app_record_status(app_record, component_records)

        self.assertEqual(UpgradeStatus.PARTIAL_UPGRADED.value, app_record.status)

    def test_update_app_record_status_marks_partial_upgrade_when_component_records_empty(self):
        app_record = FakeAppRecord(AppUpgradeRecordType.UPGRADE.value, UpgradeStatus.UPGRADING.value)

        self.service._update_app_record_status(app_record, [])

        self.assertEqual(UpgradeStatus.PARTIAL_UPGRADED.value, app_record.status)


class FakeTeam(object):
    def __init__(self):
        self.tenant_id = "tenant-1"
        self.enterprise_id = "ent-1"


# capability_id: console.app-upgrade.openapi-upgrade-group-id
class OpenapiUpgradeGroupIdTests(TestCase):
    """openapi_upgrade_app_models must always pass upgrade_group_id to
    get_or_create_upgrade_record (which requires it as a positional arg).

    Regression for the missing-argument crash: the OpenAPI upgrade endpoint
    and the MCP upgrade tool both reached get_or_create_upgrade_record without
    upgrade_group_id, raising TypeError. The value comes from the request when
    supplied, otherwise falls back to the component's tenant_service_group_id.
    """

    def setUp(self):
        self.service = upgrade_services_module.upgrade_service
        self.team = FakeTeam()

    def _run(self, update_version):
        exist_component = MagicMock()
        exist_component.tenant_service_group_id = 2878
        services = MagicMock()
        services.first.return_value = exist_component

        created_record = MagicMock()
        created_record.ID = 99

        data = {"update_versions": [update_version]}

        with patch.object(upgrade_services_module.group_service, "get_rainbond_services", return_value=services), \
                patch.object(upgrade_services_module, "PropertiesChanges"), \
                patch.object(self.service, "get_upgrade_info", return_value=({}, {})), \
                patch.object(self.service, "get_or_create_upgrade_record",
                             return_value=created_record) as mock_get_or_create, \
                patch.object(self.service, "synchronous_upgrade_status"), \
                patch.object(upgrade_services_module.AppUpgradeRecord.objects, "get", return_value=created_record), \
                patch.object(upgrade_services_module.service_repo,
                             "get_services_by_service_ids_and_group_key", return_value=[]), \
                patch.object(self.service, "upgrade_database"), \
                patch.object(self.service, "send_upgrade_request"), \
                patch.object(upgrade_services_module.upgrade_repo, "change_app_record_status"):
            self.service.openapi_upgrade_app_models(
                user=MagicMock(), team=self.team, region_name="rainbond",
                oauth_instance=None, app_id="3199", data=data)

        return mock_get_or_create

    def test_uses_upgrade_group_id_from_request_when_provided(self):
        mock_get_or_create = self._run({
            "app_model_id": "model-1",
            "app_model_version": "1.14.4",
            "market_name": "market-1",
            "upgrade_group_id": 2867,
        })

        self.assertEqual(2867, mock_get_or_create.call_args[1]["upgrade_group_id"])

    def test_falls_back_to_component_group_id_when_request_omits_it(self):
        mock_get_or_create = self._run({
            "app_model_id": "model-1",
            "app_model_version": "1.14.4",
            "market_name": "market-1",
        })

        self.assertEqual(2878, mock_get_or_create.call_args[1]["upgrade_group_id"])


class RBDPluginLifecycleReconciliationTests(TestCase):
    def setUp(self):
        self.service = UpgradeService()
        self.tenant = MagicMock(tenant_id="tenant-1", enterprise_id="enterprise-1")
        self.region = MagicMock(region_name="rainbond")
        self.user = MagicMock(enterprise_id="enterprise-1")
        self.app = MagicMock(ID=23)
        self.component_group = MagicMock(group_key="agent-model", group_alias="AI助手")
        self.source = MagicMock()
        self.source.is_install_from_cloud.return_value = True
        self.source.get_market_name.return_value = "platform-plugin"
        self.target_template = {"platform_plugin": {"plugin_id": "rainbond-agent"}}

    def test_full_upgrade_reconciles_target_template_after_primary_success(self):
        record = MagicMock(group_id=23, group_key="agent-model", upgrade_group_id=81)
        record.can_upgrade.return_value = True
        upgraded_record = MagicMock(ID=99)
        app_upgrade = MagicMock()
        app_upgrade.upgrade.return_value = upgraded_record

        with patch.object(upgrade_services_module.tenant_service_group_repo, "get_component_group",
                          return_value=self.component_group), \
                patch.object(self.service, "_ensure_no_active_operation"), \
                patch.object(self.service, "_app_template_source", return_value=self.source), \
                patch.object(self.service, "_app_template", return_value=self.target_template), \
                patch.object(upgrade_services_module, "AppUpgrade", return_value=app_upgrade), \
                patch.object(self.service, "serialized_upgrade_record", return_value={"ID": 99}), \
                patch.object(upgrade_services_module.rbd_plugin_sync_service, "reconcile") as reconcile:
            result = self.service.upgrade(
                self.tenant, self.region, self.user, self.app, "2.0.0", record)

        self.assertEqual(({"ID": 99}, "AI助手"), result)
        app_upgrade.upgrade.assert_called_once_with()
        reconcile.assert_called_once_with(
            tenant=self.tenant,
            region=self.region,
            app_template=self.target_template,
            app_id=23,
        )

    def test_full_upgrade_failure_does_not_reconcile(self):
        record = MagicMock(group_id=23, group_key="agent-model", upgrade_group_id=81)
        record.can_upgrade.return_value = True
        app_upgrade = MagicMock()
        app_upgrade.upgrade.side_effect = RuntimeError("upgrade failed")

        with patch.object(upgrade_services_module.tenant_service_group_repo, "get_component_group",
                          return_value=self.component_group), \
                patch.object(self.service, "_ensure_no_active_operation"), \
                patch.object(self.service, "_app_template_source", return_value=self.source), \
                patch.object(self.service, "_app_template", return_value=self.target_template), \
                patch.object(upgrade_services_module, "AppUpgrade", return_value=app_upgrade), \
                patch.object(upgrade_services_module.rbd_plugin_sync_service, "reconcile") as reconcile:
            with self.assertRaises(RuntimeError):
                self.service.upgrade(
                    self.tenant, self.region, self.user, self.app, "2.0.0", record)

        reconcile.assert_not_called()

    def test_full_upgrade_sync_failure_reports_committed_record_id(self):
        record = MagicMock(group_id=23, group_key="agent-model", upgrade_group_id=81)
        record.can_upgrade.return_value = True
        upgraded_record = MagicMock(ID=99)
        app_upgrade = MagicMock()
        app_upgrade.upgrade.return_value = upgraded_record
        sync_error = ServiceHandleException(
            msg="rbd_plugin_sync_apply_region_rbdplugin_failed",
            msg_show="插件注册同步失败",
            status_code=502,
            bean={"phase": "apply_region_rbdplugin"},
        )

        with patch.object(upgrade_services_module.tenant_service_group_repo, "get_component_group",
                          return_value=self.component_group), \
                patch.object(self.service, "_ensure_no_active_operation"), \
                patch.object(self.service, "_app_template_source", return_value=self.source), \
                patch.object(self.service, "_app_template", return_value=self.target_template), \
                patch.object(upgrade_services_module, "AppUpgrade", return_value=app_upgrade), \
                patch.object(upgrade_services_module.rbd_plugin_sync_service, "reconcile",
                             side_effect=sync_error):
            with self.assertRaises(ServiceHandleException) as context:
                self.service.upgrade(
                    self.tenant, self.region, self.user, self.app, "2.0.0", record)

        self.assertIs(sync_error, context.exception)
        self.assertTrue(context.exception.bean["operation_committed"])
        self.assertEqual(99, context.exception.bean["upgrade_record_id"])

    def test_component_upgrade_reconciles_complete_target_template(self):
        component = MagicMock(
            upgrade_group_id=81,
            tenant_id="tenant-1",
            component_id="svc-ui",
            service_key="ui-key",
        )
        app_upgrade = MagicMock()

        with patch.object(upgrade_services_module.tenant_service_group_repo, "get_component_group",
                          return_value=self.component_group), \
                patch.object(upgrade_services_module.service_source_repo, "get_service_source",
                             return_value=self.source), \
                patch.object(self.service, "_app_template", return_value=self.target_template), \
                patch.object(upgrade_services_module, "AppUpgrade", return_value=app_upgrade), \
                patch.object(upgrade_services_module.rbd_plugin_sync_service, "reconcile") as reconcile:
            self.service.upgrade_component(
                self.tenant, self.region, self.user, self.app, component, "2.0.0")

        app_upgrade.upgrade.assert_called_once_with()
        reconcile.assert_called_once_with(
            tenant=self.tenant,
            region=self.region,
            app_template=self.target_template,
            app_id=23,
        )

    def test_component_upgrade_failure_does_not_reconcile(self):
        component = MagicMock(
            upgrade_group_id=81,
            tenant_id="tenant-1",
            component_id="svc-ui",
            service_key="ui-key",
        )
        app_upgrade = MagicMock()
        app_upgrade.upgrade.side_effect = RuntimeError("component upgrade failed")

        with patch.object(upgrade_services_module.tenant_service_group_repo, "get_component_group",
                          return_value=self.component_group), \
                patch.object(upgrade_services_module.service_source_repo, "get_service_source",
                             return_value=self.source), \
                patch.object(self.service, "_app_template", return_value=self.target_template), \
                patch.object(upgrade_services_module, "AppUpgrade", return_value=app_upgrade), \
                patch.object(upgrade_services_module.rbd_plugin_sync_service, "reconcile") as reconcile:
            with self.assertRaises(RuntimeError):
                self.service.upgrade_component(
                    self.tenant, self.region, self.user, self.app, component, "2.0.0")

        reconcile.assert_not_called()

    def test_restore_loads_old_version_template_and_reconciles_after_success(self):
        record = MagicMock(
            group_id=23,
            group_key="agent-model",
            upgrade_group_id=81,
            old_version="1.0.0",
        )
        record.can_rollback.return_value = True
        restored_record = MagicMock(ID=100)
        restored_group = MagicMock(group_alias="AI助手")
        app_restore = MagicMock()
        app_restore.restore.return_value = (restored_record, restored_group)

        with patch.object(upgrade_services_module.tenant_service_group_repo, "get_component_group",
                          return_value=self.component_group), \
                patch.object(self.service, "_ensure_no_active_operation"), \
                patch.object(self.service, "_app_template_source", return_value=self.source) as template_source, \
                patch.object(self.service, "_app_template", return_value=self.target_template) as load_template, \
                patch.object(upgrade_services_module, "AppRestore", return_value=app_restore), \
                patch.object(self.service, "serialized_upgrade_record", return_value={"ID": 100}), \
                patch.object(upgrade_services_module.rbd_plugin_sync_service, "reconcile") as reconcile:
            result = self.service.restore(
                self.tenant, self.region, self.user, self.app, record)

        template_source.assert_called_once_with(23, "agent-model", 81)
        load_template.assert_called_once_with("enterprise-1", "agent-model", "1.0.0", self.source)
        app_restore.restore.assert_called_once_with()
        reconcile.assert_called_once_with(
            tenant=self.tenant,
            region=self.region,
            app_template=self.target_template,
            app_id=23,
        )
        self.assertEqual(({"ID": 100}, "AI助手"), result)

    def test_restore_failure_does_not_reconcile(self):
        record = MagicMock(
            group_id=23,
            group_key="agent-model",
            upgrade_group_id=81,
            old_version="1.0.0",
        )
        record.can_rollback.return_value = True
        app_restore = MagicMock()
        app_restore.restore.side_effect = RuntimeError("restore failed")

        with patch.object(upgrade_services_module.tenant_service_group_repo, "get_component_group",
                          return_value=self.component_group), \
                patch.object(self.service, "_ensure_no_active_operation"), \
                patch.object(self.service, "_app_template_source", return_value=self.source), \
                patch.object(self.service, "_app_template", return_value=self.target_template), \
                patch.object(upgrade_services_module, "AppRestore", return_value=app_restore), \
                patch.object(upgrade_services_module.rbd_plugin_sync_service, "reconcile") as reconcile:
            with self.assertRaises(RuntimeError):
                self.service.restore(
                    self.tenant, self.region, self.user, self.app, record)

        reconcile.assert_not_called()


class UpgradeRollbackConcurrencyGuardTests(TestCase):
    def setUp(self):
        self.service = UpgradeService()
        self.tenant = SimpleNamespace(tenant_id="tenant-1", tenant_name="team-a")
        self.app = SimpleNamespace(ID=232, app_id=232, app_name="demo", region_name="rainbond")

    def test_active_rollback_blocks_new_upgrade_record_with_409(self):
        rolling_record = SimpleNamespace(
            ID=80,
            status=UpgradeStatus.ROLLING.value,
            record_type=AppUpgradeRecordType.ROLLBACK.value,
            is_finished=lambda: False,
        )
        with patch.object(upgrade_services_module.upgrade_repo, "get_active_upgrade_record", return_value=rolling_record), \
                patch.object(self.service, "sync_record"):
            with self.assertRaises(ServiceHandleException) as ctx:
                self.service._ensure_no_active_operation(self.tenant, self.app, 81, allow_draft_record=False)
        self.assertEqual(ctx.exception.status_code, 409)

    def test_completed_rollback_event_with_pending_runtime_rollout_still_blocks_upgrade(self):
        finished_rollback = SimpleNamespace(
            ID=80,
            status=UpgradeStatus.ROLLBACK.value,
            record_type=AppUpgradeRecordType.ROLLBACK.value,
            is_finished=lambda: True,
        )
        with patch.object(upgrade_services_module.upgrade_repo, "get_active_upgrade_record", return_value=None), \
                patch.object(upgrade_services_module.upgrade_repo, "get_last_upgrade_record", return_value=finished_rollback), \
                patch.object(self.service, "_record_runtime_state", return_value={"status": "pending", "components": []}):
            with self.assertRaises(ServiceHandleException) as ctx:
                self.service._ensure_no_active_operation(self.tenant, self.app, 81, allow_draft_record=False)
        self.assertEqual(ctx.exception.status_code, 409)

    def test_ready_runtime_rollout_allows_new_upgrade_record(self):
        finished_rollback = SimpleNamespace(
            ID=80,
            status=UpgradeStatus.ROLLBACK.value,
            record_type=AppUpgradeRecordType.ROLLBACK.value,
            is_finished=lambda: True,
        )
        with patch.object(upgrade_services_module.upgrade_repo, "get_active_upgrade_record", return_value=None), \
                patch.object(upgrade_services_module.upgrade_repo, "get_last_upgrade_record", return_value=finished_rollback), \
                patch.object(self.service, "_record_runtime_state", return_value={"status": "ready", "components": []}):
            self.service._ensure_no_active_operation(self.tenant, self.app, 81, allow_draft_record=False)

    def test_sync_unfinished_records_calls_is_finished_method(self):
        unfinished = SimpleNamespace(ID=80, is_finished=lambda: False)
        with patch.object(self.service, "sync_record") as sync_record:
            self.service.sync_unfinished_records("team-a", "rainbond", [unfinished])
        sync_record.assert_called_once_with("team-a", "rainbond", unfinished)
