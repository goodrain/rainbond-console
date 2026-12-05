# -*- coding: utf-8 -*-
import collections
import json
import os
import sys
from contextlib import nullcontext
from datetime import datetime, timedelta
from types import ModuleType, SimpleNamespace
from unittest import TestCase, mock

for attr in ("Mapping", "MutableMapping", "Sequence", "Iterable", "Iterator"):
    if not hasattr(collections, attr):
        setattr(collections, attr, getattr(collections.abc, attr))

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "openapi-client")))
sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))
if "openapi_client" not in sys.modules:
    openapi_client_module = ModuleType("openapi_client")
    configuration_module = ModuleType("openapi_client.configuration")
    rest_module = ModuleType("openapi_client.rest")

    class ApiException(Exception):
        def __init__(self, status=None, reason=None, body=None):
            super(ApiException, self).__init__(reason)
            self.status = status
            self.reason = reason
            self.body = body

    rest_module.ApiException = ApiException
    configuration_module.Configuration = object
    openapi_client_module.ApiClient = object
    openapi_client_module.MarketOpenapiApi = object
    openapi_client_module.configuration = configuration_module
    openapi_client_module.rest = rest_module
    sys.modules["openapi_client"] = openapi_client_module
    sys.modules["openapi_client.configuration"] = configuration_module
    sys.modules["openapi_client.rest"] = rest_module

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")

import django  # noqa: E402
from django.test import TestCase as DatabaseTestCase  # noqa: E402
from django.test.utils import CaptureQueriesContext  # noqa: E402
from django.db import connection  # noqa: E402
from django.utils import timezone  # noqa: E402
from rest_framework.test import APIRequestFactory  # noqa: E402

django.setup()

from console.exception.main import ServiceHandleException  # noqa: E402
from console.models.main import AppUpgradeRecord, ServiceSourceInfo, ServiceUpgradeRecord, UpgradeStatus  # noqa: E402
from console.services import app_version_service as app_version_service_module  # noqa: E402
from console.services import market_app_service as market_app_service_module  # noqa: E402
from console.services.app_version_service import app_version_service  # noqa: E402
from console.services.market_app import app_restore as app_restore_module  # noqa: E402
from console.services.market_app import market_app as market_app_module  # noqa: E402
from console.services.market_app import new_app as new_app_module  # noqa: E402
from console.views import app_version as app_version_view_module  # noqa: E402
from console.views.app_version import AppVersionSnapshotDetailView, AppVersionSnapshotListView  # noqa: E402
from www.models.main import TenantServiceEnvVar, TenantServiceInfo, TenantServicesPort  # noqa: E402


# capability_id: console.market-app.preserve-component-history
class MarketComponentHistoryPreservationTests(DatabaseTestCase):
    def setUp(self):
        self.component = self.make_component("web")
        self.record, self.history = self.make_history(self.component)

    @staticmethod
    def make_component(name):
        return TenantServiceInfo.objects.create(
            service_id="service-" + name, tenant_id="tenant", service_key=name, service_alias=name,
            service_cname=name, service_region="region", category="application", version="0.2",
            image="nginx:v2", min_memory=256, cmd="run", desc="current", is_web_service=True)

    @staticmethod
    def make_history(component, record_type="upgrade", status=UpgradeStatus.UPGRADED.value):
        record = AppUpgradeRecord.objects.create(
            tenant_id="tenant", group_id=42, group_key="library", group_name="app",
            version="0.2", old_version="0.1", record_type=record_type, status=status)
        history = ServiceUpgradeRecord.objects.create(
            app_upgrade_record=record, service=component, service_cname=component.service_cname,
            event_id="event-" + str(record.ID), update="{}", status=status)
        return record, history

    @staticmethod
    def snapshot_component(component):
        return TenantServiceInfo(**component.to_dict())

    def test_component_restore_preserves_upgrade_and_rollback_history_and_related_source(self):
        rollback, rollback_history = self.make_history(
            self.component, record_type="rollback", status=UpgradeStatus.ROLLBACK.value)
        source = ServiceSourceInfo.objects.create(service=self.component, team_id="tenant", version="0.2")
        restored = self.snapshot_component(self.component)
        restored.image, restored.version, restored.min_memory = "nginx:v1", "0.1", 128

        new_app_module.service_repo.bulk_update([restored])

        self.component.refresh_from_db()
        self.assertEqual((self.component.ID, self.component.image, self.component.version, self.component.min_memory),
                         (restored.ID, "nginx:v1", "0.1", 128))
        self.assertEqual(list(ServiceUpgradeRecord.objects.order_by("ID").values_list("ID", flat=True)),
                         [self.history.ID, rollback_history.ID])
        self.assertEqual(ServiceUpgradeRecord.objects.get(ID=self.history.ID).service.ID, self.component.ID)
        self.assertTrue(ServiceSourceInfo.objects.filter(ID=source.ID, service_id=self.component.service_id).exists())
        self.record.refresh_from_db()
        rollback.refresh_from_db()
        self.assertEqual((self.record.status, rollback.status), (UpgradeStatus.UPGRADED.value, UpgradeStatus.ROLLBACK.value))

    def test_pending_upgrade_can_finish_after_restore_while_configuration_is_overwritten(self):
        self.record.status = self.history.status = UpgradeStatus.UPGRADING.value
        self.record.save()
        self.history.save()
        ServiceSourceInfo.objects.create(service=self.component, team_id="tenant", group_key="library", version="0.2")
        TenantServiceEnvVar.objects.create(service_id=self.component.service_id, tenant_id="tenant",
                                           attr_name="MODE", attr_value="v2")
        TenantServicesPort.objects.create(service_id=self.component.service_id, container_port=80, protocol="http")
        restored = self.snapshot_component(self.component)
        restored.image, restored.version = "nginx:v1", "0.1"
        new_app = new_app_module.NewApp.__new__(new_app_module.NewApp)
        new_app.update_components = [SimpleNamespace(
            component=restored,
            component_source=ServiceSourceInfo(service_id=self.component.service_id, team_id="tenant",
                                               group_key="library", version="0.1"),
            envs=[TenantServiceEnvVar(service_id=self.component.service_id, tenant_id="tenant",
                                      attr_name="MODE", attr_value="v1")],
            ports=[TenantServicesPort(service_id=self.component.service_id, container_port=8080, protocol="http")],
            volumes=[], config_files=[], probes=[], extend_info=None, monitors=[], graphs=[], labels=[], k8s_attributes=[])]

        new_app._update_components()
        with mock.patch("console.services.upgrade_services.region_api.get_tenant_events", return_value={
                "list": [{"event_id": self.history.event_id, "status": "success"}]}):
            result = app_version_service_module.upgrade_service.get_app_upgrade_record("team", "region", self.record.ID)

        self.assertEqual(result["status"], UpgradeStatus.UPGRADED.value)
        self.assertEqual([row["ID"] for row in result["service_record"]], [self.history.ID])
        self.history.refresh_from_db()
        self.assertEqual(self.history.status, UpgradeStatus.UPGRADED.value)
        self.assertEqual(ServiceSourceInfo.objects.get(service_id=self.component.service_id).version, "0.1")
        self.assertEqual(list(TenantServiceEnvVar.objects.filter(service_id=self.component.service_id)
                              .values_list("attr_value", flat=True)), ["v1"])
        self.assertEqual(list(TenantServicesPort.objects.filter(service_id=self.component.service_id)
                              .values_list("container_port", flat=True)), [8080])

    def test_multiple_updates_preserve_history_and_leave_other_components_unchanged(self):
        second, untouched = self.make_component("api"), self.make_component("other")
        _, second_history = self.make_history(second)
        _, untouched_history = self.make_history(untouched)
        restored = [self.snapshot_component(component) for component in (self.component, second)]
        for component in restored:
            component.image = "nginx:v1"

        new_app_module.service_repo.bulk_update(restored)

        self.assertEqual(TenantServiceInfo.objects.filter(image="nginx:v1").count(), 2)
        untouched.refresh_from_db()
        self.assertEqual(untouched.image, "nginx:v2")
        self.assertEqual(set(ServiceUpgradeRecord.objects.values_list("ID", flat=True)),
                         {self.history.ID, second_history.ID, untouched_history.ID})

    def test_restore_writes_null_zero_and_false_values(self):
        restored = self.snapshot_component(self.component)
        restored.cmd, restored.desc, restored.deploy_version = None, None, None
        restored.min_memory, restored.is_web_service = 0, False

        new_app_module.service_repo.bulk_update([restored])

        self.component.refresh_from_db()
        self.assertEqual((self.component.cmd, self.component.desc, self.component.deploy_version,
                          self.component.min_memory, self.component.is_web_service), (None, None, None, 0, False))

    def test_restore_preserves_creation_time_and_refreshes_update_time(self):
        original_time = timezone.now() - timedelta(days=1)
        TenantServiceInfo.objects.filter(ID=self.component.ID).update(create_time=original_time, update_time=original_time)
        self.component.refresh_from_db()
        restored = self.snapshot_component(self.component)
        restored.create_time = original_time - timedelta(days=1)
        before = timezone.now()

        new_app_module.service_repo.bulk_update([restored])

        self.component.refresh_from_db()
        self.assertEqual(self.component.create_time, original_time)
        self.assertGreaterEqual(self.component.update_time, before)
        self.assertLessEqual(self.component.update_time, timezone.now())

    def test_empty_update_does_not_touch_existing_rows(self):
        with self.assertNumQueries(0):
            new_app_module.service_repo.bulk_update([])
        self.assertTrue(ServiceUpgradeRecord.objects.filter(ID=self.history.ID).exists())


# capability_id: console.app-version.view-diff
class AppVersionServiceDiffSummaryTestCase(TestCase):
    def test_summarize_diff_ignores_snapshot_form_runtime_flags(self):
        current_template = {
            "apps": [
                {
                    "service_alias": "web",
                    "service_env_map_list": [
                        {
                            "attr_name": "DEBUG",
                            "attr_value": "false",
                        }
                    ],
                }
            ]
        }
        snapshot_template = {
            "apps": [
                {
                    "service_alias": "web",
                    "service_env_map_list": [
                        {
                            "attr_name": "DEBUG",
                            "attr_value": "false",
                            "is_change": True,
                        }
                    ],
                }
            ]
        }

        diff_summary = app_version_service._summarize_diff(current_template, snapshot_template)

        self.assertFalse(diff_summary["has_changes"])
        self.assertEqual(diff_summary["updated_count"], 0)

    # capability_id: console.app-version.diff-summary
    def test_summarize_diff_keeps_real_component_changes(self):
        current_template = {
            "apps": [
                {
                    "service_alias": "web",
                    "service_env_map_list": [
                        {
                            "attr_name": "DEBUG",
                            "attr_value": "true",
                        }
                    ],
                }
            ]
        }
        snapshot_template = {
            "apps": [
                {
                    "service_alias": "web",
                    "service_env_map_list": [
                        {
                            "attr_name": "DEBUG",
                            "attr_value": "false",
                            "is_change": True,
                        }
                    ],
                }
            ]
        }

        diff_summary = app_version_service._summarize_diff(current_template, snapshot_template)

        self.assertTrue(diff_summary["has_changes"])
        self.assertEqual(diff_summary["updated_count"], 1)


class AppVersionServiceTemplateNormalizationTestCase(TestCase):
    # capability_id: console.app-version.create-snapshot
    def test_assemble_app_template_serializes_default_k8s_resources(self):
        class ResourceValues(object):
            def __init__(self, fields=()):
                self.fields = fields

            def values(self, *fields):
                return ResourceValues(fields)

            def __iter__(self):
                resource = {
                    "ID": 1,
                    "app_id": "app-1",
                    "name": "monitoring-role",
                    "kind": "Role",
                    "content": "kind: Role",
                    "error_overview": "",
                    "state": 2,
                    "create_time": datetime(2026, 11, 6, 10, 0),
                    "update_time": datetime(2026, 11, 6, 10, 1),
                }
                return iter([{key: resource[key] for key in self.fields} if self.fields else resource])

        resources = ResourceValues()
        with mock.patch.object(
                app_version_service_module.share_service,
                "config_groups",
                return_value=[]), mock.patch.object(
                    app_version_service_module.share_service,
                    "_list_http_ingresses",
                    return_value=[]), mock.patch(
                        "console.services.share_services.k8s_resources_repo.list_available_resources",
                        return_value=resources):
            template = app_version_service._assemble_app_template(
                mock.Mock(tenant_id="tenant-1", tenant_name="demo-team"),
                mock.Mock(region_name="demo-region"),
                mock.Mock(group_name="demo-app", governance_mode=None),
                "hidden-app-id",
                "1.0.0",
                [],
                [],
                list(app_version_service_module.share_service.get_k8s_resources("app-1")),
            )

        self.assertEqual(template["k8s_resources"][0]["name"], "monitoring-role")
        self.assertTrue(hasattr(template["k8s_resources"][0]["create_time"], "isoformat"))
        json.dumps(template, cls=app_version_service_module.DjangoJSONEncoder)

    # capability_id: console.app-version.snapshot-share-image-fallback
    def test_assemble_app_template_falls_back_to_image_when_share_image_missing(self):
        services = [
            {
                "service_id": "service-1",
                "service_key": "service-1",
                "service_alias": "web",
                "image": "registry.example.com/demo/web:1.0.0",
            }
        ]
        plugins = [
            {
                "plugin_id": "plugin-1",
                "plugin_alias": "demo-plugin",
                "image": "registry.example.com/demo/plugin:1.0.0",
            }
        ]

        with mock.patch.object(
                app_version_service_module.share_service,
                "config_groups",
                return_value=[]), mock.patch.object(
                    app_version_service_module.share_service,
                    "_list_http_ingresses",
                    return_value=[]):
            template = app_version_service._assemble_app_template(
                mock.Mock(tenant_id="tenant-1", tenant_name="demo-team"),
                mock.Mock(region_name="demo-region"),
                mock.Mock(group_name="demo-app", governance_mode=None),
                "hidden-app-id",
                "1.0.0",
                services,
                plugins,
                [],
            )

        self.assertEqual(template["apps"][0]["share_image"], services[0]["image"])
        self.assertEqual(template["plugins"][0]["share_image"], plugins[0]["image"])

    def test_assemble_app_template_uses_delivered_image_for_snapshot_source_components(self):
        services = [
            {
                "service_id": "service-1",
                "service_key": "service-1",
                "service_alias": "web",
                "service_region": "demo-region",
                "deploy_version": "20260403120000",
                "image": "goodrain.me/runner:latest-amd64",
            }
        ]

        with mock.patch.object(
                app_version_service_module.region_api,
                "get_service_build_versions",
                return_value={
                    "bean": {
                        "deploy_version": "20260403120000",
                        "list": [
                            {
                                "build_version": "20260403120000",
                                "final_status": "success",
                                "delivered_type": "image",
                                "delivered_path": "goodrain.me/service-1:20260403120000",
                            }
                        ],
                    }
                }), mock.patch.object(
                    app_version_service_module.share_service,
                    "config_groups",
                    return_value=[]), mock.patch.object(
                        app_version_service_module.share_service,
                        "_list_http_ingresses",
                        return_value=[]):
            template = app_version_service._assemble_app_template(
                mock.Mock(tenant_name="demo-team", tenant_id="tenant-1"),
                mock.Mock(region_name="demo-region"),
                mock.Mock(group_name="demo-app", governance_mode=None),
                "hidden-app-id",
                "1.0.0",
                services,
                [],
                [],
            )

        self.assertEqual(template["apps"][0]["share_image"], "goodrain.me/service-1:20260403120000")
        self.assertEqual(template["apps"][0]["service_image"]["image_url"], "goodrain.me/service-1:20260403120000")


class AppVersionServiceComponentDiffDetailTestCase(TestCase):
    # capability_id: console.app-version.component-diff-details
    def test_build_component_diff_details_tracks_added_removed_and_field_updates(self):
        current_template = {
            "apps": [
                {
                    "service_alias": "web",
                    "service_cname": "nginx",
                    "service_env_map_list": [
                        {"attr_name": "DEBUG", "attr_value": "true"},
                        {"attr_name": "LOG_LEVEL", "attr_value": "info"},
                    ],
                    "port_map_list": [
                        {"container_port": 8080, "protocol": "tcp", "port_alias": "WEB"},
                        {"container_port": 8081, "protocol": "tcp", "port_alias": "METRICS"},
                    ],
                    "service_volume_map_list": [
                        {"volume_name": "data", "volume_path": "/data", "volume_capacity": 20},
                    ],
                    "probes": [
                        {
                            "probe_id": "ready",
                            "mode": "readiness",
                            "port": 8080,
                            "path": "/healthz",
                            "failure_threshold": 5,
                        }
                    ],
                },
                {
                    "service_alias": "worker",
                    "service_cname": "worker-consumer",
                    "service_env_map_list": [],
                    "port_map_list": [],
                    "service_volume_map_list": [],
                    "probes": [],
                },
            ]
        }
        previous_template = {
            "apps": [
                {
                    "service_alias": "web",
                    "service_cname": "nginx",
                    "service_env_map_list": [
                        {"attr_name": "DEBUG", "attr_value": "false"},
                        {"attr_name": "OLD_FLAG", "attr_value": "1"},
                    ],
                    "port_map_list": [
                        {"container_port": 8080, "protocol": "tcp", "port_alias": "WEB"},
                    ],
                    "service_volume_map_list": [
                        {"volume_name": "data", "volume_path": "/data", "volume_capacity": 10},
                        {"volume_name": "cache", "volume_path": "/cache", "volume_capacity": 5},
                    ],
                    "probes": [
                        {
                            "probe_id": "ready",
                            "mode": "readiness",
                            "port": 8080,
                            "path": "/health",
                            "failure_threshold": 3,
                        }
                    ],
                },
                {
                    "service_alias": "api",
                    "service_cname": "api-service",
                    "service_env_map_list": [],
                    "port_map_list": [],
                    "service_volume_map_list": [],
                    "probes": [],
                },
            ]
        }

        diff_detail = app_version_service._build_component_diff_details(current_template, previous_template)

        self.assertEqual(diff_detail["added_components"], [{"component_name": "worker-consumer"}])
        self.assertEqual(diff_detail["removed_components"], [{"component_name": "api-service"}])
        self.assertEqual(len(diff_detail["updated_components"]), 1)
        updated_component = diff_detail["updated_components"][0]
        self.assertEqual(updated_component["component_name"], "nginx")

        field_changes = {item["field_key"]: item for item in updated_component["field_changes"]}

        env_change = field_changes["service_env_map_list"]
        self.assertEqual(env_change["field_label"], "环境变量")
        self.assertEqual([item["identity"] for item in env_change["added"]], ["LOG_LEVEL"])
        self.assertEqual([item["identity"] for item in env_change["removed"]], ["OLD_FLAG"])
        self.assertEqual([item["identity"] for item in env_change["updated"]], ["DEBUG"])
        self.assertEqual(env_change["updated"][0]["before"]["attr_value"], "false")
        self.assertEqual(env_change["updated"][0]["after"]["attr_value"], "true")

        port_change = field_changes["port_map_list"]
        self.assertEqual([item["identity"] for item in port_change["added"]], ["8081/tcp/METRICS"])

        volume_change = field_changes["service_volume_map_list"]
        self.assertEqual([item["identity"] for item in volume_change["removed"]], ["cache@/cache"])
        self.assertEqual([item["identity"] for item in volume_change["updated"]], ["data@/data"])
        self.assertEqual(volume_change["updated"][0]["before"]["volume_capacity"], 10)
        self.assertEqual(volume_change["updated"][0]["after"]["volume_capacity"], 20)

        probe_change = field_changes["probes"]
        self.assertEqual([item["identity"] for item in probe_change["updated"]], ["ready"])
        self.assertEqual(probe_change["updated"][0]["before"]["path"], "/health")
        self.assertEqual(probe_change["updated"][0]["after"]["path"], "/healthz")

    # capability_id: console.app-version.component-diff-details
    def test_build_component_diff_details_tracks_connect_envs_and_other_changes(self):
        current_template = {
            "apps": [
                {
                    "service_alias": "web",
                    "service_env_map_list": [],
                    "service_connect_info_map_list": [
                        {"attr_name": "DATABASE_URL", "attr_value": "mysql://new"},
                    ],
                    "port_map_list": [],
                    "service_volume_map_list": [],
                    "probes": [],
                    "deploy_version": "build-2",
                },
            ]
        }
        previous_template = {
            "apps": [
                {
                    "service_alias": "web",
                    "service_env_map_list": [],
                    "service_connect_info_map_list": [
                        {"attr_name": "DATABASE_URL", "attr_value": "mysql://old"},
                    ],
                    "port_map_list": [],
                    "service_volume_map_list": [],
                    "probes": [],
                    "deploy_version": "build-1",
                },
            ]
        }

        diff_detail = app_version_service._build_component_diff_details(current_template, previous_template)

        self.assertEqual(len(diff_detail["updated_components"]), 1)
        updated_component = diff_detail["updated_components"][0]
        field_changes = {item["field_key"]: item for item in updated_component["field_changes"]}
        self.assertEqual(field_changes["service_connect_info_map_list"]["field_label"], "连接信息")
        self.assertEqual(
            [item["identity"] for item in field_changes["service_connect_info_map_list"]["updated"]],
            ["DATABASE_URL"],
        )

        other_changes = {item["field_key"]: item for item in updated_component["other_changes"]}
        self.assertEqual(other_changes["deploy_version"]["field_label"], "构建版本")
        self.assertEqual(other_changes["deploy_version"]["before"], "build-1")
        self.assertEqual(other_changes["deploy_version"]["after"], "build-2")


class AppVersionServiceSnapshotDetailTestCase(TestCase):
    # capability_id: console.app-version.snapshot-detail
    def test_get_snapshot_detail_includes_previous_version_and_field_diff(self):
        relation = mock.Mock(app_model_id="hidden-app-id")
        current_template = {
            "apps": [{
                "service_alias": "web",
                "service_cname": "nginx",
                "service_env_map_list": [{"attr_name": "DEBUG", "attr_value": "true"}],
                "port_map_list": [],
                "service_volume_map_list": [],
                "probes": [],
            }]
        }
        previous_template = {
            "apps": [{
                "service_alias": "web",
                "service_cname": "nginx",
                "service_env_map_list": [{"attr_name": "DEBUG", "attr_value": "false"}],
                "port_map_list": [],
                "service_volume_map_list": [],
                "probes": [],
            }]
        }
        current_version = mock.Mock(
            ID=12,
            version="1.0.3",
            version_alias="stable",
            app_version_info="snapshot current",
            create_time=datetime(2026, 3, 24, 10, 0, 0),
            app_template=json.dumps(current_template),
        )
        previous_version = mock.Mock(
            ID=11,
            version="1.0.2",
            version_alias="prev",
            app_version_info="snapshot previous",
            create_time=datetime(2026, 3, 24, 9, 0, 0),
            app_template=json.dumps(previous_template),
        )
        query = mock.Mock()
        query.first.return_value = current_version
        query.order_by.return_value = [current_version, previous_version]

        with mock.patch.object(
                app_version_service, "get_hidden_template", return_value=(relation, mock.Mock())), \
                mock.patch.object(
                    app_version_service_module.RainbondCenterAppVersion.objects,
                    "filter",
                    return_value=query):
            detail = app_version_service.get_snapshot_detail(42, 12)

        self.assertEqual(detail["previous_version"], "1.0.2")
        self.assertTrue(detail["has_previous_version"])
        self.assertTrue(detail["diff_summary"]["has_changes"])
        self.assertEqual(detail["diff_summary"]["updated_components"], ["web"])
        updated_components = detail["component_diff_details"]["updated_components"]
        self.assertEqual(len(updated_components), 1)
        self.assertEqual(updated_components[0]["component_name"], "nginx")
        self.assertEqual(updated_components[0]["field_changes"][0]["field_key"], "service_env_map_list")


class AppVersionServiceOverviewTestCase(TestCase):
    class VersionQuery(list):
        def first(self):
            return self[0] if self else None

        def count(self):
            return len(self)

    @staticmethod
    def _version(version_id, version, create_time, template):
        return mock.Mock(
            ID=version_id,
            version=version,
            create_time=create_time,
            app_template=json.dumps(template),
        )

    @staticmethod
    def _snapshot_versions_query(versions):
        root_query = mock.Mock()
        filtered_query = mock.Mock()
        root_query.filter.return_value = filtered_query
        filtered_query.order_by.return_value = AppVersionServiceOverviewTestCase.VersionQuery(versions)
        return root_query

    @staticmethod
    def _rollback_query(record):
        filtered_query = mock.Mock()
        ordered_query = mock.Mock()
        filtered_query.order_by.return_value = ordered_query
        ordered_query.first.return_value = record
        return filtered_query

    # capability_id: console.app-version.overview
    def test_get_overview_promotes_latest_successful_rollback_target_to_current_version(self):
        tenant = mock.Mock(tenant_name="demo-team")
        relation = mock.Mock(app_model_id="hidden-app-id")
        runtime_template = {
            "apps": [{
                "service_alias": "web",
                "service_cname": "nginx",
                "service_env_map_list": [{"attr_name": "DEBUG", "attr_value": "true"}],
                "port_map_list": [],
                "service_volume_map_list": [],
                "probes": [],
            }]
        }
        baseline_template = {
            "apps": [{
                "service_alias": "web",
                "service_cname": "nginx",
                "service_env_map_list": [{"attr_name": "DEBUG", "attr_value": "false"}],
                "port_map_list": [],
                "service_volume_map_list": [],
                "probes": [],
            }]
        }
        latest_snapshot = self._version(22, "0.0.3", datetime(2026, 3, 24, 17, 0, 0), runtime_template)
        rollback_target_snapshot = self._version(21, "0.0.2", datetime(2026, 3, 24, 15, 0, 0), baseline_template)
        rollback_record = mock.Mock(
            version="0.0.2",
            update_time=datetime(2026, 3, 24, 18, 30, 0),
        )

        with mock.patch.object(
                app_version_service,
                "get_hidden_template",
                return_value=(relation, mock.Mock())), \
                mock.patch.object(
                    app_version_service_module.share_repo,
                    "get_last_shared_app_version_by_group_id",
                    return_value=None), \
                mock.patch.object(
                    app_version_service,
                    "_build_app_template",
                    return_value=runtime_template), \
                mock.patch.object(
                    app_version_service_module.rainbond_app_repo,
                    "get_rainbond_app_versions",
                    return_value=self._snapshot_versions_query([latest_snapshot, rollback_target_snapshot])), \
                mock.patch.object(
                    app_version_service_module.AppUpgradeRecord.objects,
                    "filter",
                    return_value=self._rollback_query(rollback_record)):
            with mock.patch.object(app_version_service_module.TenantServiceGroup.objects, "filter") as source_groups:
                source_groups.return_value.count.return_value = 2
                overview = app_version_service.get_overview(tenant, mock.Mock(), mock.Mock(), mock.Mock(ID=42))
                self.assertEqual(overview["source_template_count"], 2)

        self.assertEqual(overview["current_version"], "0.0.2")
        self.assertEqual(overview["current_version_id"], 21)
        self.assertEqual(overview["latest_snapshot_version"], "0.0.3")
        self.assertEqual(overview["latest_snapshot_version_id"], 22)
        self.assertTrue(overview["has_changes"])
        self.assertEqual(overview["change_summary"]["updated_count"], 1)
        self.assertEqual(len(overview["component_diff_details"]["updated_components"]), 1)
        self.assertEqual(overview["component_diff_details"]["updated_components"][0]["component_name"], "nginx")

    # capability_id: console.app-version.overview
    def test_get_overview_keeps_latest_snapshot_as_current_version_when_newer_than_rollback(self):
        tenant = mock.Mock(tenant_name="demo-team")
        relation = mock.Mock(app_model_id="hidden-app-id")
        runtime_template = {
            "apps": [{
                "service_alias": "web",
                "service_env_map_list": [{"attr_name": "DEBUG", "attr_value": "true"}],
                "port_map_list": [],
                "service_volume_map_list": [],
                "probes": [],
            }]
        }
        rollback_target_template = {
            "apps": [{
                "service_alias": "web",
                "service_env_map_list": [{"attr_name": "DEBUG", "attr_value": "false"}],
                "port_map_list": [],
                "service_volume_map_list": [],
                "probes": [],
            }]
        }
        latest_snapshot = self._version(22, "0.0.3", datetime(2026, 3, 24, 19, 0, 0), runtime_template)
        rollback_target_snapshot = self._version(21, "0.0.2", datetime(2026, 3, 24, 15, 0, 0), rollback_target_template)
        rollback_record = mock.Mock(
            version="0.0.2",
            update_time=datetime(2026, 3, 24, 18, 30, 0),
        )

        with mock.patch.object(
                app_version_service,
                "get_hidden_template",
                return_value=(relation, mock.Mock())), \
                mock.patch.object(
                    app_version_service_module.share_repo,
                    "get_last_shared_app_version_by_group_id",
                    return_value=None), \
                mock.patch.object(
                    app_version_service,
                    "_build_app_template",
                    return_value=runtime_template), \
                mock.patch.object(
                    app_version_service_module.rainbond_app_repo,
                    "get_rainbond_app_versions",
                    return_value=self._snapshot_versions_query([latest_snapshot, rollback_target_snapshot])), \
                mock.patch.object(
                    app_version_service_module.AppUpgradeRecord.objects,
                    "filter",
                    return_value=self._rollback_query(rollback_record)):
            with mock.patch.object(app_version_service_module.TenantServiceGroup.objects, "filter") as source_groups:
                source_groups.return_value.count.return_value = 2
                overview = app_version_service.get_overview(tenant, mock.Mock(), mock.Mock(), mock.Mock(ID=42))
                self.assertEqual(overview["source_template_count"], 2)

        self.assertEqual(overview["current_version"], "0.0.3")
        self.assertEqual(overview["current_version_id"], 22)
        self.assertEqual(overview["latest_snapshot_version"], "0.0.3")
        self.assertEqual(overview["latest_snapshot_version_id"], 22)
        self.assertFalse(overview["has_changes"])
        self.assertEqual(overview["component_diff_details"], app_version_service._empty_component_diff_details())

    # capability_id: console.app-version.overview
    def test_get_overview_promotes_partial_rollback_target_to_current_version(self):
        tenant = mock.Mock(tenant_name="demo-team")
        relation = mock.Mock(app_model_id="hidden-app-id")
        rollback_target_template = {
            "apps": [
                {
                    "service_alias": "web",
                    "service_cname": "nginx",
                    "service_env_map_list": [],
                    "port_map_list": [],
                    "service_volume_map_list": [],
                    "probes": [],
                },
                {
                    "service_alias": "worker",
                    "service_cname": "demo-2048",
                    "service_env_map_list": [],
                    "port_map_list": [],
                    "service_volume_map_list": [],
                    "probes": [],
                },
            ]
        }
        latest_snapshot_template = {
            "apps": [
                {
                    "service_alias": "web",
                    "service_cname": "nginx",
                    "service_env_map_list": [],
                    "port_map_list": [],
                    "service_volume_map_list": [],
                    "probes": [],
                },
            ]
        }
        latest_snapshot = self._version(22, "0.0.3", datetime(2026, 3, 24, 17, 0, 0), latest_snapshot_template)
        rollback_target_snapshot = self._version(
            21, "0.0.2", datetime(2026, 3, 24, 15, 0, 0), rollback_target_template
        )
        rollback_record = mock.Mock(
            version="0.0.2",
            update_time=datetime(2026, 3, 25, 10, 57, 30),
        )

        with mock.patch.object(
                app_version_service,
                "get_hidden_template",
                return_value=(relation, mock.Mock())), \
                mock.patch.object(
                    app_version_service_module.share_repo,
                    "get_last_shared_app_version_by_group_id",
                    return_value=None), \
                mock.patch.object(
                    app_version_service,
                    "_build_app_template",
                    return_value=rollback_target_template), \
                mock.patch.object(
                    app_version_service_module.rainbond_app_repo,
                    "get_rainbond_app_versions",
                    return_value=self._snapshot_versions_query([latest_snapshot, rollback_target_snapshot])), \
                mock.patch.object(
                    app_version_service_module.AppUpgradeRecord.objects,
                    "filter",
                    return_value=self._rollback_query(rollback_record)) as rollback_filter_mock:
            with mock.patch.object(app_version_service_module.TenantServiceGroup.objects, "filter") as source_groups:
                source_groups.return_value.count.return_value = 2
                overview = app_version_service.get_overview(tenant, mock.Mock(), mock.Mock(), mock.Mock(ID=42))
                self.assertEqual(overview["source_template_count"], 2)

        self.assertEqual(
            rollback_filter_mock.call_args[1]["status__in"],
            [5, 7],
        )
        self.assertEqual(overview["current_version"], "0.0.2")
        self.assertEqual(overview["current_version_id"], 21)
        self.assertEqual(overview["latest_snapshot_version"], "0.0.3")
        self.assertEqual(overview["latest_snapshot_version_id"], 22)
        self.assertFalse(overview["has_changes"])


class AppVersionServiceDeleteSnapshotTestCase(TestCase):
    def setUp(self):
        self.relation = mock.Mock(app_model_id="hidden-app-id")

    def mock_snapshot_query(self, target_version, latest_version):
        root_query = mock.Mock()
        versions_query = mock.Mock()
        target_query = mock.Mock()
        ordered_query = mock.Mock()
        root_query.filter.return_value = versions_query
        versions_query.filter.return_value = target_query
        target_query.first.return_value = target_version
        versions_query.order_by.return_value = ordered_query
        ordered_query.first.return_value = latest_version
        return root_query

    # capability_id: console.app-version.snapshot-delete-guard
    def test_delete_snapshot_rejects_latest_version(self):
        latest_version = mock.Mock(ID=12)
        root_query = self.mock_snapshot_query(latest_version, latest_version)

        with mock.patch.object(
                app_version_service, "get_hidden_template", return_value=(self.relation, mock.Mock())), \
                mock.patch.object(
                    app_version_service_module.rainbond_app_repo,
                    "get_rainbond_app_versions",
                    return_value=root_query):
            with self.assertRaises(ServiceHandleException) as context:
                app_version_service.delete_snapshot(42, 12)

        self.assertEqual(context.exception.status_code, 400)
        self.assertEqual(context.exception.msg_show, "当前版本不允许删除")

    # capability_id: console.app-version.snapshot-delete-history
    def test_delete_snapshot_removes_historical_version(self):
        target_version = mock.Mock(ID=11)
        latest_version = mock.Mock(ID=12)
        root_query = self.mock_snapshot_query(target_version, latest_version)

        with mock.patch.object(
                app_version_service, "get_hidden_template", return_value=(self.relation, mock.Mock())), \
                mock.patch.object(
                    app_version_service_module.rainbond_app_repo,
                    "get_rainbond_app_versions",
                    return_value=root_query):
            result = app_version_service.delete_snapshot(42, 11)

        self.assertTrue(result)
        target_version.delete.assert_called_once_with()


class AppVersionServiceHiddenTemplateTestCase(TestCase):
    # capability_id: console.app-version.hidden-template-create
    def test_get_or_create_hidden_template_creates_hidden_app(self):
        tenant = mock.Mock(
            tenant_name="demo-team",
            tenant_id="tenant-id",
            enterprise_id="enterprise-id",
        )
        user = mock.Mock(user_id="user-id")
        app = mock.Mock(ID=42, group_name="demo-app")
        relation = mock.Mock()
        hidden_app = mock.Mock(app_name="demo-app")
        expected_hidden_app_id = app_version_service._build_hidden_template_id_by_app_id(app.ID)

        with mock.patch.object(app_version_service, "get_hidden_template", return_value=(None, None)), \
                mock.patch.object(
                    app_version_service_module.rainbond_app_repo,
                    "get_rainbond_app_by_app_id",
                    return_value=None) as get_app_mock, \
                mock.patch.object(
                    app_version_service_module.rainbond_app_repo,
                    "add_basic_app_info",
                    return_value=hidden_app) as add_app_mock, \
                mock.patch.object(
                    app_version_service_module.app_version_template_relation_repo,
                    "get_or_create",
                    return_value=relation) as get_or_create_mock:
            result_relation, result_hidden_app = app_version_service.get_or_create_hidden_template(
                tenant, user, app
            )

        self.assertIs(result_relation, relation)
        self.assertIs(result_hidden_app, hidden_app)
        get_app_mock.assert_called_once_with(expected_hidden_app_id)
        add_app_mock.assert_called_once_with(
            app_id=expected_hidden_app_id,
            app_name="demo-app",
            create_user="user-id",
            create_team="demo-team",
            source="local",
            dev_status="",
            scope=app_version_service.HIDDEN_TEMPLATE_SCOPE,
            describe="App version template for app 42",
            is_ingerit=False,
            enterprise_id="enterprise-id",
            install_number=0,
            is_official=False,
            details="",
            arch="amd64",
            is_version=True,
        )
        get_or_create_mock.assert_called_once_with(
            42,
            defaults={
                "tenant_id": "tenant-id",
                "app_model_id": expected_hidden_app_id,
                "app_model_name": "demo-app",
                "template_type": "application_version",
            },
        )

    # capability_id: console.app-version.hidden-template-create
    def test_get_or_create_hidden_template_avoids_imported_template_id_collision(self):
        tenant = mock.Mock(
            tenant_name="demo-team",
            tenant_id="tenant-id",
            enterprise_id="enterprise-id",
        )
        user = mock.Mock(user_id="user-id")
        app = mock.Mock(ID=3, group_name="image-manager")
        imported_app = mock.Mock(app_id="5cca1d55101a3e8b09110443a10d0599", app_name="rehab", source="import")
        hidden_app = mock.Mock(
            app_name="image-manager",
            source="local",
            scope=app_version_service.HIDDEN_TEMPLATE_SCOPE,
            is_ingerit=False,
            describe="App version template for app 3",
        )
        relation = mock.Mock()
        expected_default_id = app_version_service._build_hidden_template_id_by_app_id(app.ID)
        expected_collision_safe_id = app_version_service._build_collision_safe_hidden_template_id(app.ID)

        def get_app(app_id):
            if app_id == expected_default_id:
                return imported_app
            if app_id == expected_collision_safe_id:
                return None
            raise AssertionError("unexpected app_id: {0}".format(app_id))

        with mock.patch.object(app_version_service, "get_hidden_template", return_value=(None, None)), \
                mock.patch.object(
                    app_version_service_module.rainbond_app_repo,
                    "get_rainbond_app_by_app_id",
                    side_effect=get_app) as get_app_mock, \
                mock.patch.object(
                    app_version_service_module.rainbond_app_repo,
                    "add_basic_app_info",
                    return_value=hidden_app) as add_app_mock, \
                mock.patch.object(
                    app_version_service_module.app_version_template_relation_repo,
                    "get_or_create",
                    return_value=relation) as get_or_create_mock:
            result_relation, result_hidden_app = app_version_service.get_or_create_hidden_template(
                tenant, user, app
            )

        self.assertIs(result_relation, relation)
        self.assertIs(result_hidden_app, hidden_app)
        self.assertEqual(
            [call.args[0] for call in get_app_mock.call_args_list],
            [expected_default_id, expected_collision_safe_id],
        )
        imported_app.save.assert_not_called()
        add_app_mock.assert_called_once_with(
            app_id=expected_collision_safe_id,
            app_name="image-manager",
            create_user="user-id",
            create_team="demo-team",
            source="local",
            dev_status="",
            scope=app_version_service.HIDDEN_TEMPLATE_SCOPE,
            describe="App version template for app 3",
            is_ingerit=False,
            enterprise_id="enterprise-id",
            install_number=0,
            is_official=False,
            details="",
            arch="amd64",
            is_version=True,
        )
        get_or_create_mock.assert_called_once_with(
            3,
            defaults={
                "tenant_id": "tenant-id",
                "app_model_id": expected_collision_safe_id,
                "app_model_name": "image-manager",
                "template_type": "application_version",
            },
        )

    # capability_id: console.app-version.hidden-template-create
    def test_get_or_create_hidden_template_repairs_relation_bound_to_imported_template(self):
        tenant = mock.Mock(
            tenant_name="demo-team",
            tenant_id="tenant-id",
            enterprise_id="enterprise-id",
        )
        user = mock.Mock(user_id="user-id")
        app = mock.Mock(ID=3, group_name="image-manager")
        imported_app = mock.Mock(app_id="5cca1d55101a3e8b09110443a10d0599", app_name="rehab", source="import")
        hidden_app = mock.Mock(
            app_name="image-manager",
            source="local",
            scope=app_version_service.HIDDEN_TEMPLATE_SCOPE,
            is_ingerit=False,
            describe="App version template for app 3",
        )
        relation = mock.Mock(app_model_id=imported_app.app_id, app_model_name="rehab")
        expected_collision_safe_id = app_version_service._build_collision_safe_hidden_template_id(app.ID)
        snapshot_version = mock.Mock(
            app_id=imported_app.app_id,
            app_template=json.dumps({
                "group_key": imported_app.app_id,
                "group_name": "image-manager",
                "apps": [],
            }),
        )

        def get_app(app_id):
            if app_id == imported_app.app_id:
                return imported_app
            if app_id == expected_collision_safe_id:
                return hidden_app
            raise AssertionError("unexpected app_id: {0}".format(app_id))

        with mock.patch.object(
                app_version_service_module.app_version_template_relation_repo,
                "get_by_group_id",
                return_value=relation), \
                mock.patch.object(
                    app_version_service_module.rainbond_app_repo,
                    "get_rainbond_app_by_app_id",
                    side_effect=get_app), \
                mock.patch.object(
                    app_version_service_module.rainbond_app_repo,
                    "add_basic_app_info") as add_app_mock, \
                mock.patch.object(
                    app_version_service_module.RainbondCenterAppVersion.objects,
                    "filter",
                    return_value=[snapshot_version]) as version_filter_mock:
            result_relation, result_hidden_app = app_version_service.get_or_create_hidden_template(
                tenant, user, app
            )

        self.assertIs(result_relation, relation)
        self.assertIs(result_hidden_app, hidden_app)
        self.assertEqual(relation.app_model_id, expected_collision_safe_id)
        self.assertEqual(relation.app_model_name, "image-manager")
        self.assertEqual(relation.template_type, "application_version")
        relation.save.assert_called_once_with()
        imported_app.save.assert_not_called()
        add_app_mock.assert_not_called()
        version_filter_mock.assert_called_once_with(
            app_id=imported_app.app_id,
            group_id=app.ID,
            template_type=app_version_service.SNAPSHOT_TEMPLATE_TYPE,
        )
        self.assertEqual(snapshot_version.app_id, expected_collision_safe_id)
        self.assertEqual(json.loads(snapshot_version.app_template)["group_key"], expected_collision_safe_id)
        snapshot_version.save.assert_called_once_with()


class AppVersionTemplateDeleteTestCase(TestCase):
    # capability_id: console.app-version.hidden-template-cleanup
    def test_delete_rainbond_app_all_info_by_id_cleans_snapshot_relation(self):
        relation = mock.Mock(group_id=42, app_model_id="snapshot-template-id")
        relation_repo = mock.Mock()
        relation_repo.get_by_app_model_id.return_value = relation

        with mock.patch.object(
                market_app_service_module.rainbond_app_repo,
                "delete_app_tag_by_id") as delete_tag_mock, \
                mock.patch.object(
                    market_app_service_module.rainbond_app_repo,
                    "delete_app_version_by_id") as delete_version_mock, \
                mock.patch.object(
                    market_app_service_module.rainbond_app_repo,
                    "delete_app_by_id") as delete_app_mock, \
                mock.patch.object(
                    market_app_service_module,
                    "app_version_template_relation_repo",
                    relation_repo,
                    create=True):
            market_app_service_module.market_app_service.delete_rainbond_app_all_info_by_id(
                "enterprise-id", "snapshot-template-id"
            )

        delete_tag_mock.assert_called_once_with("enterprise-id", "snapshot-template-id")
        delete_version_mock.assert_called_once_with("snapshot-template-id")
        delete_app_mock.assert_called_once_with("snapshot-template-id")
        relation_repo.get_by_app_model_id.assert_called_once_with("snapshot-template-id")
        relation_repo.delete_by_app_model_id.assert_called_once_with("snapshot-template-id")


# capability_id: console.app-version.delete-snapshot
class AppVersionSnapshotDetailViewDeleteTestCase(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.view = AppVersionSnapshotDetailView()
        self.view.app = mock.Mock(ID=42)

    # capability_id: console.app-version.delete-snapshot-endpoint
    def test_delete_returns_success_response(self):
        request = self.factory.delete("/console/teams/demo-team/groups/42/app-versions/11")

        with mock.patch.object(
            app_version_service_module.app_version_service,
            "delete_snapshot",
            return_value=True,
        ) as delete_mock:
            response = self.view.delete(request, 42, 11)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["msg"], "success")
        self.assertEqual(response.data["msg_show"], "删除成功")
        delete_mock.assert_called_once_with(42, 11)


class AppVersionRollbackRecordServiceTestCase(TestCase):
    def setUp(self):
        self.relation = mock.Mock(app_model_id="hidden-app-id")

    # capability_id: console.app-version.rollback-record-query
    def test_list_rollback_records_filters_app_version_records(self):
        rollback_record = mock.Mock(to_dict=mock.Mock(return_value={"ID": 9, "status": 4}))
        query = mock.Mock()
        ordered_query = [rollback_record]
        query.order_by.return_value = ordered_query

        with mock.patch.object(
                app_version_service,
                "get_hidden_template",
                return_value=(self.relation, mock.Mock())), \
                mock.patch.object(
                    app_version_service_module.AppUpgradeRecord.objects,
                    "filter",
                    return_value=query) as filter_mock:
            records = app_version_service.list_rollback_records("demo-team", "demo-region", 42)

        self.assertEqual(records, [{"ID": 9, "status": 4}])
        self.assertEqual(filter_mock.call_args[1]["group_id"], 42)
        self.assertEqual(filter_mock.call_args[1]["group_key"], "hidden-app-id")
        self.assertEqual(filter_mock.call_args[1]["record_type"], app_version_service_module.AppUpgradeRecordType.ROLLBACK.value)
        self.assertEqual(filter_mock.call_args[1]["parent_id"], 0)

    # capability_id: console.app-version.rollback-record-sync
    def test_get_rollback_record_detail_syncs_unfinished_record(self):
        rollback_record = mock.Mock(ID=9)
        rollback_record.is_finished.return_value = False
        query = mock.Mock()
        filtered_query = mock.Mock()
        filtered_query.first.return_value = rollback_record
        query.order_by.return_value = query
        query.filter.return_value = filtered_query

        with mock.patch.object(
                app_version_service,
                "get_hidden_template",
                return_value=(self.relation, mock.Mock())), \
                mock.patch.object(
                    app_version_service_module.AppUpgradeRecord.objects,
                    "filter",
                    return_value=query), \
                mock.patch.object(
                    app_version_service_module.upgrade_service,
                    "sync_record") as sync_record_mock, \
                mock.patch.object(
                    app_version_service_module.upgrade_service,
                    "serialized_upgrade_record",
                    return_value={"ID": 9, "status": 4}) as serialized_mock:
            record = app_version_service.get_rollback_record("demo-team", "demo-region", 42, 9)

        self.assertEqual(record, {"ID": 9, "status": 4})
        sync_record_mock.assert_called_once_with("demo-team", "demo-region", rollback_record)
        serialized_mock.assert_called_once_with(rollback_record)

    # capability_id: console.app-version.rollback-record-guard
    def test_delete_rollback_record_rejects_unfinished_record(self):
        rollback_record = mock.Mock()
        rollback_record.is_finished.return_value = False
        query = mock.Mock()
        filtered_query = mock.Mock()
        filtered_query.first.return_value = rollback_record
        query.order_by.return_value = query
        query.filter.return_value = filtered_query

        with mock.patch.object(
                app_version_service,
                "get_hidden_template",
                return_value=(self.relation, mock.Mock())), \
                mock.patch.object(
                    app_version_service_module.AppUpgradeRecord.objects,
                    "filter",
                    return_value=query):
            with self.assertRaises(ServiceHandleException) as context:
                app_version_service.delete_rollback_record(42, 9)

        self.assertEqual(context.exception.status_code, 400)
        self.assertEqual(context.exception.msg_show, "进行中的回滚记录不允许删除")

    # capability_id: console.app-version.rollback-record-finished-delete
    def test_delete_rollback_record_removes_finished_record(self):
        rollback_record = mock.Mock()
        rollback_record.is_finished.return_value = True
        query = mock.Mock()
        filtered_query = mock.Mock()
        filtered_query.first.return_value = rollback_record
        query.order_by.return_value = query
        query.filter.return_value = filtered_query

        with mock.patch.object(
                app_version_service,
                "get_hidden_template",
                return_value=(self.relation, mock.Mock())), \
                mock.patch.object(
                    app_version_service_module.AppUpgradeRecord.objects,
                    "filter",
                    return_value=query):
            result = app_version_service.delete_rollback_record(42, 9)

        self.assertTrue(result)
        rollback_record.delete.assert_called_once_with()


# capability_id: console.app-version.create-snapshot
# capability_id: console.app-version.snapshot-source-version-dedup
class AppVersionSnapshotSourceVersionTests(TestCase):
    def setUp(self):
        self.tenant = mock.Mock(tenant_id="tenant")
        self.region = mock.Mock(region_name="region")
        self.app = mock.Mock(ID=42)
        self.sources = [{"ID": 8, "group_key": "template", "group_version": "0.2"}]
        self.previous = mock.Mock(
            version="1.0.0", app_template=json.dumps({"apps": [], "source_component_groups": self.sources}))
        patches = [
            mock.patch("console.services.cleanup_coordination.protect_region_references", return_value=nullcontext()),
            mock.patch.object(app_version_service_module.ServiceGroup.objects, "select_for_update"),
            mock.patch.object(app_version_service, "get_or_create_hidden_template",
                              return_value=(mock.Mock(app_model_id="hidden"), mock.Mock())),
            mock.patch.object(app_version_service_module.rainbond_app_repo, "get_rainbond_app_versions"),
            mock.patch.object(app_version_service_module.rainbond_app_repo, "get_app_version", return_value=None),
            mock.patch.object(app_version_service, "_build_app_template", return_value={"apps": [], "arch": "amd64"}),
            mock.patch.object(app_version_service, "_snapshot_source_groups", return_value=self.sources, create=True),
            mock.patch.object(app_version_service, "_take_restore_snapshot", return_value=mock.Mock(snapshot_id="snapshot")),
            mock.patch.object(app_version_service_module.RainbondCenterAppVersion.objects, "create"),
            mock.patch.object(app_version_service, "_serialize_version", return_value={"version": "1.0.1"}),
        ]
        started = [patch.start() for patch in patches]
        for patch in patches:
            self.addCleanup(patch.stop)
        started[3].return_value.filter.return_value.order_by.return_value.first.return_value = self.previous
        self.save_version = started[8]

    def test_same_configuration_with_changed_market_version_creates_new_snapshot(self):
        self.previous.app_template = json.dumps({
            "apps": [], "source_component_groups": [{"ID": 8, "group_key": "template", "group_version": "0.1"}]})
        result = app_version_service.create_snapshot(self.tenant, self.region, mock.Mock(), self.app)
        self.assertTrue(result["created"])
        template = json.loads(self.save_version.call_args.kwargs["app_template"])
        self.assertEqual(template["source_component_groups"], self.sources)

    def test_same_configuration_and_sources_does_not_duplicate_snapshot(self):
        result = app_version_service.create_snapshot(self.tenant, self.region, mock.Mock(), self.app)
        self.assertFalse(result["created"])
        self.save_version.assert_not_called()

    def test_automatic_snapshot_rejects_missing_deployed_component(self):
        component = mock.Mock(service_id="missing", service_source="market")
        with mock.patch.object(app_version_service_module.group_service, "get_group_services", return_value=[component]):
            with self.assertRaises(ServiceHandleException):
                app_version_service.create_snapshot(self.tenant, self.region, mock.Mock(), self.app, require_complete=True)
        self.save_version.assert_not_called()

    # capability_id: console.app-version.manual-snapshot-acknowledgement
    def test_successful_manual_snapshot_acknowledges_old_task(self):
        from console.services.app_version_auto_snapshot import app_version_auto_snapshot_service
        app_version_service._build_app_template.return_value = {"apps": [{"service_id": "s1"}], "arch": "amd64"}
        with mock.patch.object(app_version_auto_snapshot_service, "acknowledge_manual_snapshot", create=True) as acknowledge:
            result = app_version_service.create_snapshot(self.tenant, self.region, mock.Mock(), self.app)
        self.assertTrue(result["created"])
        acknowledge.assert_called_once_with(self.app, {"s1"})

    # capability_id: console.app-version.manual-snapshot-acknowledgement
    def test_failed_manual_snapshot_does_not_acknowledge_old_task(self):
        from console.services.app_version_auto_snapshot import app_version_auto_snapshot_service
        app_version_service._build_app_template.side_effect = RuntimeError("snapshot failed")
        with mock.patch.object(app_version_auto_snapshot_service, "acknowledge_manual_snapshot", create=True) as acknowledge:
            with self.assertRaises(RuntimeError):
                app_version_service.create_snapshot(self.tenant, self.region, mock.Mock(), self.app)
        acknowledge.assert_not_called()

    # capability_id: console.app-version.manual-snapshot-acknowledgement
    def test_matching_manual_baseline_acknowledges_without_duplicate_snapshot(self):
        from console.services.app_version_auto_snapshot import app_version_auto_snapshot_service
        app_version_service._build_app_template.return_value = {"apps": [{"service_id": "s1"}], "arch": "amd64"}
        self.previous.app_template = json.dumps({"apps": [{"service_id": "s1"}], "source_component_groups": self.sources})
        with mock.patch.object(app_version_auto_snapshot_service, "acknowledge_manual_snapshot") as acknowledge:
            result = app_version_service.create_snapshot(self.tenant, self.region, mock.Mock(), self.app)
        self.assertFalse(result["created"])
        acknowledge.assert_called_once_with(self.app, {"s1"})

    # capability_id: console.app-version.manual-snapshot-acknowledgement
    def test_automatic_snapshot_cannot_acknowledge_its_own_task(self):
        from console.services.app_version_auto_snapshot import app_version_auto_snapshot_service
        app_version_service._build_app_template.return_value = {"apps": [{"service_id": "s1"}], "arch": "amd64"}
        component = mock.Mock(service_id="s1", service_source="market")
        with mock.patch.object(app_version_auto_snapshot_service, "acknowledge_manual_snapshot") as acknowledge, \
                mock.patch.object(app_version_service_module.group_service, "get_group_services", return_value=[component]):
            result = app_version_service.create_snapshot(self.tenant, self.region, mock.Mock(), self.app, require_complete=True)
        self.assertTrue(result["created"])
        acknowledge.assert_not_called()


# capability_id: console.app-version.automatic-snapshot-api
class AutomaticSnapshotOverviewContractTests(TestCase):
    def test_overview_exposes_snapshot_state_without_changing_existing_fields(self):
        view = app_version_view_module.AppVersionOverviewView()
        view.tenant, view.region, view.user, view.app = mock.Mock(), mock.Mock(), mock.Mock(), mock.Mock()
        with mock.patch.object(app_version_service, "get_overview", return_value={"snapshot_count": 2}), \
                mock.patch.object(app_version_view_module, "app_version_auto_snapshot_service", create=True) as tracker:
            response = view.get(mock.Mock(), 42)
        self.assertEqual(response.data["data"]["bean"], {
            "snapshot_count": 2, "automatic_snapshot": {}})
        tracker.status.assert_not_called()


# capability_id: console.app-version.market-deploy-snapshot-hook
class MarketDeploymentSnapshotHookTests(TestCase):
    def test_runtime_does_not_start_legacy_automatic_snapshot_jobs(self):
        import runpy
        from console.services import app_version_auto_snapshot as automatic_module
        with mock.patch.object(automatic_module.threading, "Thread") as worker, \
                mock.patch.dict(os.environ, {"DISABLE_APP_SNAPSHOT_WORKER": "0"}):
            runpy.run_path(automatic_module.__file__)
        worker.assert_not_called()

    def test_template_install_and_upgrade_do_not_create_application_snapshots(self):
        upgrade_class = market_app_service_module.AppUpgrade
        instance = upgrade_class.__new__(upgrade_class)
        instance.tenant, instance.user, instance.app = mock.Mock(), mock.Mock(), mock.Mock()
        instance.region_name, instance.app_id = "region", 42
        events = [{"service_id": "service", "event_id": "event"}]
        with mock.patch.object(market_app_module.MarketApp, "deploy", return_value=events), \
                mock.patch("console.services.market_app.app_upgrade.app_version_auto_snapshot_service", create=True) as tracker:
            for record in (None, mock.Mock(ID=1)):
                instance.record = record
                self.assertEqual(instance.deploy(), events)
                tracker.track.assert_not_called()

    def test_failed_dispatch_never_registers_success_snapshot(self):
        instance = market_app_service_module.AppUpgrade.__new__(market_app_service_module.AppUpgrade)
        with mock.patch.object(market_app_module.MarketApp, "deploy", side_effect=RuntimeError("dispatch failed")), \
                mock.patch("console.services.market_app.app_upgrade.app_version_auto_snapshot_service", create=True) as tracker:
            with self.assertRaises(RuntimeError):
                instance.deploy()
        tracker.track.assert_not_called()

    def test_template_and_snapshot_rollbacks_do_not_enqueue_application_snapshots(self):
        events = [{"service_id": "service", "event_id": "rollback-event"}]
        for restore_class, should_track in ((app_restore_module.AppRestore, False),
                                            (app_version_service_module.AppVersionRollbackRestore, False)):
            instance = restore_class.__new__(restore_class)
            instance.tenant, instance.user, instance.app = mock.Mock(), mock.Mock(), mock.Mock(ID=42)
            instance.region_name = "region"
            with mock.patch.object(market_app_module.MarketApp, "deploy", return_value=events), \
                    mock.patch("console.services.market_app.app_restore.app_version_auto_snapshot_service",
                               create=True) as tracker:
                self.assertEqual(instance.deploy(), events)
                self.assertEqual(tracker.track.called, should_track)

    def test_template_upgrade_does_not_wait_for_application_snapshot_creation(self):
        from console.services.market_app import app_upgrade as upgrade_module
        instance = upgrade_module.AppUpgrade.__new__(upgrade_module.AppUpgrade)
        instance.app_model_key, instance.version, instance.region_name = "model", "2.0", "region"
        instance.tenant, instance.region, instance.user, instance.app = mock.Mock(), mock.Mock(), mock.Mock(), mock.Mock()
        instance.record, instance.app_template, instance.install_from_cloud = mock.Mock(ID=9), {}, False
        instance.is_delivery_source = True
        for method in ("install_plugins", "sync_new_app", "_save_app", "_deploy"):
            setattr(instance, method, mock.Mock())
        with mock.patch("console.services.cleanup_retirement.lock_template_use", return_value=nullcontext()) as admission, \
                mock.patch.object(upgrade_module.AppUpgradeRecord.objects, "filter") as records, \
                mock.patch.object(upgrade_module, "app_version_auto_snapshot_service", create=True) as tracker:
            tracker.before_upgrade.side_effect = AssertionError("Application snapshots must not block template upgrades")
            self.assertEqual(instance.upgrade(), instance.record)
            tracker.before_upgrade.assert_not_called()
            instance._deploy.assert_called_once_with(instance.record)
            records.return_value.update.assert_called_once_with(
                version="2.0", status=UpgradeStatus.UPGRADING.value)
            self.assertIs(admission.call_args.kwargs["external_template"], instance.app_template)

    def test_source_template_rollback_is_not_mistaken_for_snapshot_baseline_with_same_version_number(self):
        with mock.patch.object(app_version_service_module.AppUpgradeRecord.objects, "filter") as records:
            app_version_service._latest_successful_rollback_record(42)
        self.assertEqual(records.call_args.kwargs["upgrade_group_id"], 0)
        self.assertEqual(records.call_args.kwargs["parent_id"], 0)


# capability_id: console.app-version.snapshot-pagination
class AppVersionSnapshotPaginationTests(DatabaseTestCase):
    def setUp(self):
        self.relation = mock.patch.object(app_version_service, "get_hidden_template", return_value=(
            SimpleNamespace(app_model_id="page-template"), None))
        self.relation.start()
        self.addCleanup(self.relation.stop)
        model = app_version_service_module.RainbondCenterAppVersion
        for index in range(23):
            model.objects.create(
                app_id="page-template", version=str(index), record_id=0, share_user=1, share_team="team", group_id=42,
                template_type=app_version_service.SNAPSHOT_TEMPLATE_TYPE,
                app_template=json.dumps({"apps": [{"service_id": "web", "service_cname": "Web", "version": str(index)}]}))
        model.objects.create(app_id="other-template", version="other", record_id=0, share_user=1, share_team="team",
                             app_template="{}", template_type=app_version_service.SNAPSHOT_TEMPLATE_TYPE)

    def test_page_is_bounded_and_keeps_previous_version_across_page_boundary(self):
        with CaptureQueriesContext(connection) as queries:
            page = app_version_service.list_snapshot_versions_page(42, page=2, page_size=10)
        self.assertTrue(any("LIMIT 11 OFFSET 10" in query["sql"] for query in queries.captured_queries))
        self.assertEqual((page["total"], page["page"], page["page_size"]), (23, 2, 10))
        self.assertEqual([row["version"] for row in page["list"]], [str(i) for i in range(12, 2, -1)])
        self.assertEqual(page["list"][-1]["diff_summary"]["updated_count"], 1)
        self.assertEqual(page["list"][0]["component_names"], ["Web"])
        self.assertNotIn("template", page["list"][0])

    def test_last_page_and_empty_history_have_consistent_metadata(self):
        page = app_version_service.list_snapshot_versions_page(42, page=99, page_size=10)
        self.assertEqual((page["page"], len(page["list"])), (3, 3))
        self.assertFalse(page["has_more"])
        with mock.patch.object(app_version_service, "get_hidden_template", return_value=(None, None)):
            empty = app_version_service.list_snapshot_versions_page(42)
        self.assertEqual((empty["list"], empty["total"], empty["page"], empty["has_template"]), ([], 0, 1, False))

    def test_view_defaults_to_ten_rows_and_rejects_invalid_pagination(self):
        view = AppVersionSnapshotListView()
        view.app = SimpleNamespace(ID=42)
        factory = APIRequestFactory()
        response = view.get(factory.get("/snapshots"), "42")
        self.assertEqual(len(response.data["data"]["list"]), 10)
        self.assertEqual(response.data["data"]["bean"]["total"], 23)
        for query in ["page=0", "page=bad", "page_size=0", "page_size=101"]:
            with self.assertRaises(ServiceHandleException):
                view.get(factory.get("/snapshots?" + query), "42")


class AppVersionSnapshotListViewPostTestCase(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.view = AppVersionSnapshotListView()
        self.view.tenant = mock.Mock()
        self.view.region = mock.Mock()
        self.view.user = mock.Mock()
        self.view.app = mock.Mock(ID=42)

    def make_request(self, payload):
        return self.view.initialize_request(
            self.factory.post(
                "/console/teams/demo-team/groups/42/app-versions",
                payload,
                format="json",
            )
        )

    # capability_id: console.app-version.snapshot-no-change
    def test_post_returns_no_change_message_when_snapshot_not_created(self):
        request = self.make_request(
            {
                "version": "1.0.3",
                "app_version_info": "demo",
                "share_service_list": [],
                "share_plugin_list": [],
                "share_k8s_resources": [],
            }
        )
        expected_result = {"version": "1.0.2", "created": False}

        with mock.patch.object(
            app_version_service_module.app_version_service,
            "create_snapshot",
            return_value=expected_result,
        ) as create_mock:
            response = self.view.post(request, 42)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["bean"], expected_result)
        self.assertEqual(response.data["msg_show"], "当前没有新的变更，无需创建快照")
        create_mock.assert_called_once()


class AppVersionRollbackRecordViewTestCase(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

    # capability_id: console.app-version.rollback-record-list
    def test_list_returns_rollback_records(self):
        request = self.factory.get("/console/teams/demo-team/groups/42/app-version-rollback-records")
        view = app_version_view_module.AppVersionRollbackRecordListView()
        view.app = mock.Mock(ID=42)
        view.tenant_name = "demo-team"
        view.region_name = "demo-region"

        with mock.patch.object(
                app_version_view_module.app_version_service,
                "list_rollback_records",
                return_value=[{"ID": 9, "status": 4}]) as list_mock:
            response = view.get(request, 42)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["list"], [{"ID": 9, "status": 4}])
        list_mock.assert_called_once_with("demo-team", "demo-region", 42)

    # capability_id: console.app-version.rollback-record-detail
    def test_detail_returns_single_rollback_record(self):
        request = self.factory.get("/console/teams/demo-team/groups/42/app-version-rollback-records/9")
        view = app_version_view_module.AppVersionRollbackRecordDetailView()
        view.app = mock.Mock(ID=42)
        view.tenant_name = "demo-team"
        view.region_name = "demo-region"

        with mock.patch.object(
                app_version_view_module.app_version_service,
                "get_rollback_record",
                return_value={"ID": 9, "status": 4}) as detail_mock:
            response = view.get(request, 42, 9)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["bean"], {"ID": 9, "status": 4})
        detail_mock.assert_called_once_with("demo-team", "demo-region", 42, 9)

    # capability_id: console.app-version.delete-rollback-record
    def test_delete_removes_rollback_record(self):
        request = self.factory.delete("/console/teams/demo-team/groups/42/app-version-rollback-records/9")
        view = app_version_view_module.AppVersionRollbackRecordDetailView()
        view.app = mock.Mock(ID=42)

        with mock.patch.object(
                app_version_view_module.app_version_service,
                "delete_rollback_record",
                return_value=True) as delete_mock:
            response = view.delete(request, 42, 9)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["msg_show"], "删除成功")
        delete_mock.assert_called_once_with(42, 9)


class AppRestoreSnapshotCompatibilityTestCase(TestCase):
    # capability_id: console.app-version.restore-component-without-source
    def test_create_component_allows_snapshot_without_service_source(self):
        restore = app_restore_module.AppRestore.__new__(app_restore_module.AppRestore)
        restore.support_labels = []
        snap = {
            "service_base": {"service_id": "service-id"},
            "service_source": None,
            "service_env_vars": [],
            "service_ports": [],
            "service_volumes": [],
            "service_config_file": [],
            "service_probes": [],
            "service_monitors": [],
            "component_graphs": [],
            "service_labels": [],
            "component_k8s_attributes": [],
            "action_type": "nothing",
        }

        with mock.patch.object(
            app_restore_module,
            "TenantServiceInfo",
            return_value=mock.Mock(service_id="service-id"),
        ):
            component = restore._create_component(snap, {})

        self.assertIsNone(component.component_source)
        self.assertEqual(component.action_type, "nothing")


class AppVersionRollbackRestoreActionTypeTestCase(TestCase):
    # capability_id: console.app-version.restore-legacy-action-type
    def test_create_component_keeps_snapshot_action_type_for_legacy_snapshot(self):
        restore = app_version_service_module.AppVersionRollbackRestore.__new__(
            app_version_service_module.AppVersionRollbackRestore
        )
        restore.support_labels = []
        snap = {
            "service_base": {"service_id": "service-id"},
            "service_source": None,
            "service_env_vars": [],
            "service_ports": [],
            "service_volumes": [],
            "service_config_file": [],
            "service_probes": [],
            "service_monitors": [],
            "component_graphs": [],
            "service_labels": [],
            "component_k8s_attributes": [],
            "action_type": "nothing",
        }

        with mock.patch.object(
            app_restore_module,
            "TenantServiceInfo",
            return_value=mock.Mock(service_id="service-id"),
        ):
            component = restore._create_component(snap, {})

        self.assertEqual(component.action_type, app_restore_module.ActionType.NOTHING.value)


# capability_id: console.app-version.rollback-recorded-build-version
class SnapshotRollbackBuildVersionTests(TestCase):
    def make_restore(self, versions, actions=None, restore_class=None):
        restore_class = restore_class or app_version_service_module.AppVersionRollbackRestore
        restore = restore_class.__new__(restore_class)
        actions = actions or {key: app_restore_module.ActionType.UPDATE.value for key in versions}
        restore.snapshot_build_versions = versions
        restore.snapshot_unversioned_components = set()
        components = [mock.Mock(component=mock.Mock(component_id=key), action_type=action)
                      for key, action in actions.items()]
        restore.new_app = mock.Mock(components=mock.Mock(return_value=components), region_name="region")
        restore.new_app.tenant.tenant_name = "team"
        restore.tenant, restore.user, restore.app = mock.Mock(), mock.Mock(), mock.Mock(ID=42)
        restore.region_name = "region"
        return restore

    def deploy_body(self, restore):
        with mock.patch.object(market_app_module, "region_api") as api, \
                mock.patch.object(app_restore_module, "app_version_auto_snapshot_service", create=True):
            api.batch_operation_service.return_value = (None, {"bean": {"batch_result": []}})
            restore.deploy()
        return api.batch_operation_service.call_args.args[2]

    def test_rollback_selects_snapshot_build_version(self):
        restore = self.make_restore({"service-1": "20261103095207"})
        restore.new_app.components()[0].component.deploy_version = "20261103101403"
        body = self.deploy_body(restore)
        self.assertEqual(body["operation"], "upgrade")
        self.assertEqual(body["upgrade_infos"], [
            {"service_id": "service-1", "upgrade_version": "20261103095207"}])

    def test_constructor_binds_template_before_parent_loads_snapshot_and_deploys(self):
        template = {"apps": [{"service_id": "web", "deploy_version": "recorded-build"}]}
        snapshot = {"components": [{"component_id": "web", "service_base": {"service_id": "web"}}]}

        def prepare_parent(restore, tenant, region, user, app, group, record):
            restore.user, restore.upgrade_record = user, record
            restore.snapshot = restore._get_snapshot()
            component = mock.Mock(component=mock.Mock(component_id="web"),
                                  action_type=app_restore_module.ActionType.UPDATE.value)
            restore.new_app = mock.Mock(components=mock.Mock(return_value=[component]), region_name=region.region_name)
            restore.new_app.tenant.tenant_name = "team"

        with mock.patch.object(app_restore_module.AppRestore, "__init__", new=prepare_parent), \
                mock.patch.object(app_version_service_module.app_snapshot_repo, "get_by_snapshot_id",
                                  return_value=mock.Mock(snapshot=json.dumps(snapshot))):
            restore = app_version_service_module.AppVersionRollbackRestore(
                mock.Mock(), mock.Mock(region_name="region"), mock.Mock(), mock.Mock(), mock.Mock(),
                mock.Mock(snapshot_id="snapshot"), "1.0.2", "1.0.1", target_template=template)
        self.assertEqual(self.deploy_body(restore)["upgrade_infos"], [
            {"service_id": "web", "upgrade_version": "recorded-build"}])

    def test_each_updated_component_uses_its_own_recorded_version(self):
        restore = self.make_restore({"web": "old-web", "api": "old-api"})
        body = self.deploy_body(restore)
        self.assertEqual(body["upgrade_infos"], [
            {"service_id": "web", "upgrade_version": "old-web"},
            {"service_id": "api", "upgrade_version": "old-api"}])

    def test_unchanged_components_are_not_redeployed(self):
        restore = self.make_restore({"web": "old-web", "api": "old-api"}, {
            "web": app_restore_module.ActionType.UPDATE.value,
            "api": app_restore_module.ActionType.NOTHING.value})
        body = self.deploy_body(restore)
        self.assertEqual(body["upgrade_infos"], [{"service_id": "web", "upgrade_version": "old-web"}])

    def test_missing_target_version_cannot_silently_upgrade_current_build(self):
        restore = self.make_restore({}, {"web": app_restore_module.ActionType.UPDATE.value})
        with mock.patch.object(market_app_module, "region_api") as api:
            with self.assertRaises(ServiceHandleException):
                restore.deploy()
        api.batch_operation_service.assert_not_called()

    def test_legacy_market_rollback_keeps_its_existing_request_contract(self):
        restore = self.make_restore({"web": "old-web"}, restore_class=app_restore_module.AppRestore)
        self.assertEqual(self.deploy_body(restore)["upgrade_infos"], [{"service_id": "web"}])

    def snapshot_restore(self, template, components=None):
        restore = app_version_service_module.AppVersionRollbackRestore.__new__(
            app_version_service_module.AppVersionRollbackRestore)
        restore.upgrade_record = mock.Mock(snapshot_id="snapshot-id")
        restore.target_template = template
        restore.snapshot_build_versions = None
        restore.snapshot_unversioned_components = set()
        snapshot = {"components": components or [{
            "component_id": "web", "service_base": {"service_id": "web", "service_alias": "web-alias"}}]}
        return restore, snapshot

    def load_snapshot(self, restore, snapshot):
        with mock.patch.object(app_version_service_module.app_snapshot_repo, "get_by_snapshot_id",
                               return_value=mock.Mock(snapshot=json.dumps(snapshot))):
            return restore._get_snapshot()

    def test_recorded_template_version_takes_precedence_over_stale_console_backup(self):
        restore, snapshot = self.snapshot_restore({"apps": [{"service_id": "web", "deploy_version": "recorded"}]})
        snapshot["components"][0]["service_base"]["deploy_version"] = "stale-console-version"
        self.load_snapshot(restore, snapshot)
        self.assertEqual(restore.snapshot_build_versions, {"web": "recorded"})

    def test_legacy_template_without_service_id_matches_stable_alias(self):
        restore, snapshot = self.snapshot_restore({"apps": [{"service_alias": "web-alias", "deploy_version": "old"}]})
        self.load_snapshot(restore, snapshot)
        self.assertEqual(restore.snapshot_build_versions, {"web": "old"})

    def test_missing_invalid_or_ambiguous_recorded_version_fails_during_preparation(self):
        cases = [[], [{"service_id": "web"}], [{"service_id": "web", "deploy_version": True}],
                 [{"service_id": "web", "deploy_version": "  "}],
                 [{"service_id": "foreign", "service_alias": "web-alias", "deploy_version": "old"}],
                 [{"service_id": "web", "deploy_version": "one"}, {"service_id": "web", "deploy_version": "two"}]]
        for apps in cases:
            with self.subTest(apps=apps):
                restore, snapshot = self.snapshot_restore({"apps": apps})
                with self.assertRaises(ServiceHandleException):
                    self.load_snapshot(restore, snapshot)

    def test_invalid_template_component_shape_is_rejected_as_snapshot_error(self):
        for apps in ("not-a-list", [None], ["not-an-object"]):
            with self.subTest(apps=apps):
                restore, snapshot = self.snapshot_restore({"apps": apps})
                with self.assertRaises(ServiceHandleException):
                    self.load_snapshot(restore, snapshot)

    def test_conflicting_snapshot_component_identifiers_are_rejected_before_restore(self):
        restore, snapshot = self.snapshot_restore({"apps": [{"service_id": "foreign", "deploy_version": "old"}]})
        snapshot["components"][0]["component_id"] = "foreign"
        with self.assertRaises(ServiceHandleException):
            self.load_snapshot(restore, snapshot)

    def test_legacy_service_key_matches_component_id(self):
        restore, snapshot = self.snapshot_restore({"apps": [{"service_key": "web", "deploy_version": "old"}]})
        self.load_snapshot(restore, snapshot)
        self.assertEqual(restore.snapshot_build_versions, {"web": "old"})

    def test_legacy_restore_without_target_template_preserves_request_contract(self):
        restore = self.make_restore(None, {"web": app_restore_module.ActionType.UPDATE.value})
        self.assertEqual(self.deploy_body(restore)["upgrade_infos"], [{"service_id": "web"}])

    def test_all_unchanged_components_do_not_dispatch_deployment(self):
        restore = self.make_restore({"web": "old"}, {"web": app_restore_module.ActionType.NOTHING.value})
        with mock.patch.object(market_app_module, "region_api") as api:
            self.assertEqual(restore.deploy(), [])
        api.batch_operation_service.assert_not_called()

    def test_changed_component_with_legacy_build_action_selects_existing_artifact_instead_of_rebuilding(self):
        restore = self.make_restore({"web": "old"})
        restore.changed_component_identities = {"web-alias"}
        restore.restored_component_identities = set()
        restore.snapshot = {"components": [{
            "component_id": "web", "service_base": {"service_id": "web", "service_alias": "web-alias"}}]}
        restore.original_app = mock.Mock(components=mock.Mock(return_value=[
            mock.Mock(component=mock.Mock(component_id="web", service_id="web"), volumes=[])]))
        component = mock.Mock(component=mock.Mock(component_id="web", service_id="web"),
                              action_type=app_restore_module.ActionType.BUILD.value)
        restore._create_component = mock.Mock(return_value=component)
        for name in ("_create_component_deps", "ensure_component_deps", "_create_volume_deps", "ensure_volume_deps",
                     "list_original_plugins", "_create_plugins_deps", "_create_plugins_configs"):
            setattr(restore, name, mock.Mock(return_value=[]))
        restore._create_component_group = mock.Mock()
        with mock.patch.object(app_version_service_module, "NewApp"):
            restore._create_new_app()
        self.assertEqual(component.action_type, app_restore_module.ActionType.UPDATE.value)

    def test_snapshot_components_deleted_from_runtime_keep_their_recorded_versions(self):
        restore, snapshot = self.snapshot_restore({"apps": [
            {"service_id": "web", "deploy_version": "old-web"},
            {"service_id": "deleted", "deploy_version": "old-deleted"}]}, [
                {"component_id": "web", "service_base": {"service_id": "web"}},
                {"component_id": "deleted", "service_base": {"service_id": "deleted"}}])
        result = self.load_snapshot(restore, snapshot)
        self.assertEqual(len(result["components"]), 2)
        self.assertEqual(restore.snapshot_build_versions, {"web": "old-web", "deleted": "old-deleted"})

    def test_third_party_component_does_not_require_a_build_version(self):
        restore, snapshot = self.snapshot_restore({"apps": []}, [{
            "component_id": "external", "service_base": {"service_id": "external", "service_source": "third_party"}}])
        self.load_snapshot(restore, snapshot)
        self.assertEqual(restore.snapshot_build_versions, {})
        self.assertEqual(restore.snapshot_unversioned_components, {"external"})

    def test_unversioned_third_party_update_keeps_existing_contract(self):
        restore = self.make_restore({}, {"external": app_restore_module.ActionType.UPDATE.value})
        restore.snapshot_unversioned_components = {"external"}
        self.assertEqual(self.deploy_body(restore)["upgrade_infos"], [{"service_id": "external"}])

    def test_rollback_service_passes_the_selected_template_to_restore(self):
        template = {"snapshot_id": "snapshot-id", "apps": [{"service_id": "web", "deploy_version": "old"}]}
        target = mock.Mock(version="1.0.1", app_template=json.dumps(template))
        app, tenant, region = mock.Mock(ID=42), mock.Mock(tenant_id="tenant"), mock.Mock(region_name="region")
        with mock.patch.object(app_version_service, "get_hidden_template",
                               return_value=(mock.Mock(app_model_id="hidden"), None)), \
                mock.patch.object(app_version_service_module.RainbondCenterAppVersion.objects, "filter") as versions, \
                mock.patch.object(app_version_service_module.ServiceGroup.objects, "select_for_update"), \
                mock.patch("console.services.app_version_auto_snapshot.app_version_auto_snapshot_service.cancel"), \
                mock.patch.object(app_version_service, "_list_snapshot_version_objects",
                                  return_value=[mock.Mock(version="1.0.2")]), \
                mock.patch.object(app_version_service, "_latest_successful_rollback_record", return_value=None), \
                mock.patch.object(app_version_service, "_build_app_template", return_value=template), \
                mock.patch.object(app_version_service_module, "AppVersionRollbackRestore") as restore_class:
            versions.return_value.first.return_value = target
            restore_class.return_value.restore.return_value = (mock.Mock(to_dict=mock.Mock(return_value={})), None)
            app_version_service.rollback_snapshot(tenant, region, mock.Mock(), app, 9)
        self.assertEqual(restore_class.call_args.kwargs["target_template"], template)


# capability_id: console.app-version.rollback-current-baseline
class SnapshotRollbackCurrentBaselineTests(TestCase):
    def rollback_from(self, snapshot_time, rollback_time):
        template = {"snapshot_id": "snapshot-id", "apps": []}
        target = mock.Mock(version="1.0.4", app_template=json.dumps(template))
        snapshots = [mock.Mock(version="1.0.4", create_time=snapshot_time),
                     mock.Mock(version="1.0.3", create_time=datetime(2026, 11, 3, 13, 0))]
        previous_rollback = mock.Mock(version="1.0.3", update_time=rollback_time) if rollback_time else None
        with mock.patch.object(app_version_service, "get_hidden_template",
                               return_value=(mock.Mock(app_model_id="hidden"), None)), \
                mock.patch.object(app_version_service_module.RainbondCenterAppVersion.objects, "filter") as targets, \
                mock.patch.object(app_version_service_module.ServiceGroup.objects, "select_for_update"), \
                mock.patch("console.services.app_version_auto_snapshot.app_version_auto_snapshot_service.cancel"), \
                mock.patch.object(app_version_service_module.rainbond_app_repo, "get_rainbond_app_versions",
                                  return_value=AppVersionServiceOverviewTestCase._snapshot_versions_query(snapshots)), \
                mock.patch.object(app_version_service, "_latest_successful_rollback_record", return_value=previous_rollback), \
                mock.patch.object(app_version_service, "_build_app_template", return_value=template), \
                mock.patch.object(app_version_service_module, "AppVersionRollbackRestore") as restore:
            targets.return_value.first.return_value = target
            restore.return_value.restore.return_value = (mock.Mock(to_dict=mock.Mock(return_value={})), None)
            app_version_service.rollback_snapshot(mock.Mock(tenant_id="team"), mock.Mock(region_name="region"),
                                                  mock.Mock(), mock.Mock(ID=42), 9)
        args = restore.call_args.args
        return args[5].old_version, args[6]

    def test_next_rollback_records_the_current_baseline_after_a_previous_rollback(self):
        recorded, passed = self.rollback_from(datetime(2026, 11, 3, 14, 0), datetime(2026, 11, 3, 15, 0))
        self.assertEqual(recorded, "1.0.3")
        self.assertEqual(passed, "1.0.3")

    def test_new_snapshot_after_rollback_becomes_the_recorded_current_version(self):
        recorded, passed = self.rollback_from(datetime(2026, 11, 3, 16, 0), datetime(2026, 11, 3, 15, 0))
        self.assertEqual(recorded, "1.0.4")
        self.assertEqual(passed, "1.0.4")

    def test_first_rollback_records_the_latest_snapshot(self):
        recorded, passed = self.rollback_from(datetime(2026, 11, 3, 14, 0), None)
        self.assertEqual(recorded, "1.0.4")
        self.assertEqual(passed, "1.0.4")


class AppVersionServiceRollbackPlanTestCase(TestCase):
    # capability_id: console.app-version.rollback-plan
    def test_build_rollback_component_plan_marks_changed_and_restored_components(self):
        current_template = {
            "apps": [
                {
                    "service_alias": "web",
                    "service_cname": "nginx",
                    "service_env_map_list": [{"attr_name": "DEBUG", "attr_value": "false"}],
                    "port_map_list": [],
                    "service_volume_map_list": [],
                    "probes": [],
                },
            ]
        }
        target_template = {
            "apps": [
                {
                    "service_alias": "web",
                    "service_cname": "nginx",
                    "service_env_map_list": [{"attr_name": "DEBUG", "attr_value": "true"}],
                    "port_map_list": [],
                    "service_volume_map_list": [],
                    "probes": [],
                },
                {
                    "service_alias": "demo",
                    "service_cname": "demo-2048",
                    "service_env_map_list": [],
                    "port_map_list": [],
                    "service_volume_map_list": [],
                    "probes": [],
                },
            ]
        }

        plan = app_version_service._build_rollback_component_plan(current_template, target_template)

        self.assertEqual(plan["changed"], {"web"})
        self.assertEqual(plan["restored"], {"demo"})


# capability_id: console.app-version.rollback-vm-snapshot-guard
class AppVersionServiceRollbackVMSnapshotGuardTestCase(TestCase):
    def test_serialize_version_marks_vm_snapshot_not_rollbackable(self):
        version_obj = mock.Mock(
            ID=12,
            version="1.0.0",
            version_alias="",
            app_version_info="vm snapshot",
            create_time=None,
            update_time=None,
            group_id=42,
            app_id="hidden-app-id",
            template_type=app_version_service.SNAPSHOT_TEMPLATE_TYPE,
            arch="amd64",
            app_template=json.dumps({
                "apps": [{
                    "service_alias": "vm-service",
                    "extend_method": "vm",
                    "service_type": "vm",
                    "service_source": "vm_run",
                }]
            }),
        )

        result = app_version_service._serialize_version(version_obj)

        self.assertFalse(result["can_rollback"])
        self.assertEqual(result["rollback_disabled_reason"], "携带虚拟机类型的模板快照不支持回滚升级")

    def test_rollback_snapshot_rejects_vm_component_template_before_restore(self):
        relation = mock.Mock(app_model_id="hidden-app-id")
        target_template = {
            "snapshot_id": "snapshot-id",
            "apps": [{
                "service_alias": "vm-service",
                "extend_method": "vm",
                "service_type": "vm",
                "service_source": "vm_run",
            }],
        }
        target_version = mock.Mock(
            ID=12,
            version="1.0.0",
            app_template=json.dumps(target_template),
        )
        target_query = mock.Mock()
        target_query.first.return_value = target_version
        versions_query = mock.Mock()
        filtered_versions = mock.Mock()
        ordered_versions = mock.Mock()
        versions_query.filter.return_value = filtered_versions
        filtered_versions.order_by.return_value = ordered_versions
        ordered_versions.first.return_value = target_version

        restore_instance = mock.Mock()
        restore_instance.restore.return_value = (mock.Mock(to_dict=mock.Mock(return_value={"ID": 9})), None)

        with mock.patch.object(
                app_version_service,
                "get_hidden_template",
                return_value=(relation, mock.Mock())), \
                mock.patch.object(
                    app_version_service_module.RainbondCenterAppVersion.objects,
                    "filter",
                    return_value=target_query), \
                mock.patch.object(
                    app_version_service_module.rainbond_app_repo,
                    "get_rainbond_app_versions",
                    return_value=versions_query), \
                mock.patch.object(
                    app_version_service,
                    "_build_app_template",
                    return_value={"apps": []}), \
                mock.patch.object(
                    app_version_service_module,
                    "AppVersionRollbackRestore",
                    return_value=restore_instance) as restore_cls:
            with self.assertRaises(ServiceHandleException) as context:
                app_version_service.rollback_snapshot(
                    mock.Mock(tenant_id="tenant-id"),
                    mock.Mock(region_name="demo-region"),
                    mock.Mock(),
                    mock.Mock(ID=42, group_name="demo-app"),
                    12,
                )

        self.assertEqual(context.exception.status_code, 400)
        self.assertEqual(context.exception.msg_show, "携带虚拟机类型的模板快照不支持回滚升级")
        restore_cls.assert_not_called()


# capability_id: console.app-version.rollback-restore-components
class AppVersionRollbackRestoreSnapshotCoverageTestCase(TestCase):
    def test_get_snapshot_keeps_components_missing_from_current_runtime(self):
        restore = app_version_service_module.AppVersionRollbackRestore.__new__(
            app_version_service_module.AppVersionRollbackRestore
        )
        restore.upgrade_record = mock.Mock(snapshot_id="snapshot-id")
        restore.original_app = mock.Mock(
            components=mock.Mock(
                return_value=[
                    mock.Mock(component=mock.Mock(component_id="existing-component")),
                ]
            )
        )
        snapshot = {
            "components": [
                {"component_id": "existing-component"},
                {"component_id": "restored-component"},
            ],
            "component_group": {"group_version": "0.0.2"},
        }

        with mock.patch.object(
            app_version_service_module.app_snapshot_repo,
            "get_by_snapshot_id",
            return_value=mock.Mock(snapshot=json.dumps(snapshot)),
        ):
            result = restore._get_snapshot()

        self.assertEqual(
            [component["component_id"] for component in result["components"]],
            ["existing-component", "restored-component"],
        )

    # capability_id: console.app-version.rollback-source-versions
    def test_restore_source_groups_restores_version_only_within_original_application(self):
        restore = app_version_service_module.AppVersionRollbackRestore.__new__(
            app_version_service_module.AppVersionRollbackRestore)
        restore.tenant = mock.Mock(tenant_id="tenant-1")
        restore.region_name = "region-1"
        restore.app = mock.Mock(ID=42)
        restore.snapshot = {"component_groups": [{"ID": 8, "group_key": "template", "group_version": "0.1"}]}
        with mock.patch.object(app_version_service_module.TenantServiceGroup.objects, "filter") as groups:
            restore._restore_source_groups()
        groups.assert_called_once_with(
            ID=8, tenant_id="tenant-1", region_name="region-1", service_group_id=42, group_key="template")
        groups.return_value.update.assert_called_once_with(group_version="0.1")

    def test_restore_source_groups_accepts_legacy_snapshot(self):
        restore = app_version_service_module.AppVersionRollbackRestore.__new__(
            app_version_service_module.AppVersionRollbackRestore)
        restore.snapshot = {"components": []}
        with mock.patch.object(app_version_service_module.TenantServiceGroup.objects, "filter") as groups:
            restore._restore_source_groups()
        groups.assert_not_called()

    # capability_id: console.app-version.rollback-create-new-app
    def test_create_new_app_restores_snapshot_components_missing_from_runtime(self):
        restore = app_version_service_module.AppVersionRollbackRestore.__new__(
            app_version_service_module.AppVersionRollbackRestore
        )
        restore.tenant = mock.Mock(tenant_id="tenant-id")
        restore.region_name = "test-region"
        restore.app = mock.Mock(ID=42)
        restore.changed_component_identities = set()
        restore.restored_component_identities = {"restored-service"}
        restore.snapshot = {
            "components": [
                {"service_base": {"service_id": "existing-component", "service_alias": "existing-service"}},
                {"service_base": {"service_id": "restored-component", "service_alias": "restored-service"}},
            ],
            "component_group": {"group_version": "0.0.2"},
        }
        restore.original_app = mock.Mock(
            components=mock.Mock(
                return_value=[
                    mock.Mock(component=mock.Mock(component_id="existing-component"), volumes=[]),
                ]
            ),
            config_groups=[],
            config_group_components=[],
            config_group_items=[],
        )
        restore._create_component = mock.Mock(
            side_effect=lambda snap, now_volumes: mock.Mock(
                component=mock.Mock(
                    component_id=snap["service_base"]["service_id"],
                    service_id=snap["service_base"]["service_id"],
                ),
                service_group_rel=None,
                action_type=app_restore_module.ActionType.NOTHING.value,
            )
        )
        restore._create_component_deps = mock.Mock(return_value=[])
        restore.ensure_component_deps = mock.Mock(return_value=[])
        restore._create_volume_deps = mock.Mock(return_value=[])
        restore.ensure_volume_deps = mock.Mock(return_value=[])
        restore.list_original_plugins = mock.Mock(return_value=[])
        restore._create_component_group = mock.Mock(return_value="component-group")
        restore._create_plugins_deps = mock.Mock(return_value=[])
        restore._create_plugins_configs = mock.Mock(return_value=[])

        with mock.patch.object(
            app_version_service_module,
            "ServiceGroupRelation",
            side_effect=lambda **kwargs: kwargs,
            create=True,
        ), mock.patch.object(
            app_restore_module,
            "NewApp",
            side_effect=lambda **kwargs: kwargs,
        ), mock.patch.object(
            app_version_service_module,
            "NewApp",
            side_effect=lambda **kwargs: kwargs,
            create=True,
        ):
            new_app = restore._create_new_app()

        self.assertEqual(
            [component.component.component_id for component in new_app["update_components"]],
            ["existing-component"],
        )
        self.assertEqual(
            new_app["update_components"][0].action_type,
            app_restore_module.ActionType.NOTHING.value,
        )
        self.assertEqual(
            [component.component.component_id for component in new_app["new_components"]],
            ["restored-component"],
        )
        self.assertEqual(
            new_app["new_components"][0].action_type,
            app_restore_module.ActionType.NOTHING.value,
        )
        self.assertEqual(
            new_app["new_components"][0].service_group_rel,
            {
                "service_id": "restored-component",
                "group_id": 42,
                "tenant_id": "tenant-id",
                "region_name": "test-region",
            },
        )

    # capability_id: console.app-version.rollback-create-new-app
    def test_create_new_app_marks_changed_existing_components_for_update(self):
        restore = app_version_service_module.AppVersionRollbackRestore.__new__(
            app_version_service_module.AppVersionRollbackRestore
        )
        restore.tenant = mock.Mock(tenant_id="tenant-id")
        restore.region_name = "test-region"
        restore.app = mock.Mock(ID=42)
        restore.changed_component_identities = {"existing-service"}
        restore.restored_component_identities = set()
        restore.snapshot = {
            "components": [
                {"service_base": {"service_id": "existing-component", "service_alias": "existing-service"}},
            ],
            "component_group": {"group_version": "0.0.2"},
        }
        restore.original_app = mock.Mock(
            components=mock.Mock(
                return_value=[
                    mock.Mock(component=mock.Mock(component_id="existing-component"), volumes=[]),
                ]
            ),
            config_groups=[],
            config_group_components=[],
            config_group_items=[],
        )
        restore._create_component = mock.Mock(
            return_value=mock.Mock(
                component=mock.Mock(component_id="existing-component", service_id="existing-component"),
                service_group_rel=None,
                action_type=app_restore_module.ActionType.NOTHING.value,
            )
        )
        restore._create_component_deps = mock.Mock(return_value=[])
        restore.ensure_component_deps = mock.Mock(return_value=[])
        restore._create_volume_deps = mock.Mock(return_value=[])
        restore.ensure_volume_deps = mock.Mock(return_value=[])
        restore.list_original_plugins = mock.Mock(return_value=[])
        restore._create_component_group = mock.Mock(return_value="component-group")
        restore._create_plugins_deps = mock.Mock(return_value=[])
        restore._create_plugins_configs = mock.Mock(return_value=[])

        with mock.patch.object(
            app_restore_module,
            "NewApp",
            side_effect=lambda **kwargs: kwargs,
        ), mock.patch.object(
            app_version_service_module,
            "NewApp",
            side_effect=lambda **kwargs: kwargs,
            create=True,
        ):
            new_app = restore._create_new_app()

        self.assertEqual(
            new_app["update_components"][0].action_type,
            app_restore_module.ActionType.UPDATE.value,
        )


class NewAppUpdateComponentsTestCase(TestCase):
    # capability_id: console.app-version.restore-update-service-sources
    def test_update_components_overwrites_service_sources_when_snapshot_missing_source(self):
        new_app = new_app_module.NewApp.__new__(new_app_module.NewApp)
        component = mock.Mock(component_id="service-id")
        new_app.update_components = [
            mock.Mock(
                component=component,
                component_source=None,
                envs=[],
                ports=[],
                volumes=[],
                config_files=[],
                probes=[],
                extend_info=None,
                monitors=[],
                graphs=[],
                labels=[],
                k8s_attributes=[],
            )
        ]

        with mock.patch.object(new_app_module.service_repo, "bulk_update"), \
                mock.patch.object(new_app_module.service_source_repo, "bulk_update") as bulk_update_mock, \
                mock.patch.object(
                    new_app_module.service_source_repo,
                    "overwrite_by_component_ids",
                    create=True) as overwrite_mock, \
                mock.patch.object(new_app_module.extend_repo, "bulk_create_or_update"), \
                mock.patch.object(new_app_module.env_var_repo, "overwrite_by_component_ids"), \
                mock.patch.object(new_app_module.port_repo, "overwrite_by_component_ids"), \
                mock.patch.object(new_app_module.volume_repo, "overwrite_by_component_ids"), \
                mock.patch.object(new_app_module.config_file_repo, "overwrite_by_component_ids"), \
                mock.patch.object(new_app_module.probe_repo, "overwrite_by_component_ids"), \
                mock.patch.object(new_app_module.service_monitor_repo, "overwrite_by_component_ids"), \
                mock.patch.object(new_app_module.component_graph_repo, "overwrite_by_component_ids"), \
                mock.patch.object(new_app_module.service_label_repo, "overwrite_by_component_ids"), \
                mock.patch.object(new_app_module.k8s_attribute_repo, "overwrite_by_component_ids"):
            new_app._update_components()

        bulk_update_mock.assert_not_called()
        overwrite_mock.assert_called_once_with(["service-id"], [])


class NewAppSaveComponentsTestCase(TestCase):
    # capability_id: console.app-version.restore-k8s-attributes
    def test_save_components_overwrites_k8s_attributes_for_new_components(self):
        new_app = new_app_module.NewApp.__new__(new_app_module.NewApp)
        component = mock.Mock(component_id="service-id")
        extend_info = mock.Mock(ID=56)
        new_app.new_components = [
            mock.Mock(
                component=component,
                component_source=None,
                envs=[],
                ports=[],
                http_rules=[],
                http_rule_configs=[],
                volumes=[],
                config_files=[],
                probes=[],
                extend_info=extend_info,
                monitors=[],
                graphs=[],
                service_group_rel=mock.Mock(),
                labels=[],
                k8s_attributes=[mock.Mock(ID=88, component_id="service-id")],
            )
        ]

        with mock.patch.object(new_app_module.service_repo, "bulk_create"), \
                mock.patch.object(new_app_module.service_source_repo, "bulk_create"), \
                mock.patch.object(new_app_module.env_var_repo, "bulk_create"), \
                mock.patch.object(new_app_module.port_repo, "bulk_create"), \
                mock.patch.object(new_app_module.domain_repo, "bulk_create"), \
                mock.patch.object(new_app_module.configuration_repo, "bulk_create"), \
                mock.patch.object(new_app_module.volume_repo, "bulk_create"), \
                mock.patch.object(new_app_module.config_file_repo, "bulk_create"), \
                mock.patch.object(new_app_module.probe_repo, "bulk_create"), \
                mock.patch.object(
                    new_app_module.extend_repo,
                    "bulk_create") as extend_bulk_create_mock, \
                mock.patch.object(
                    new_app_module.extend_repo,
                    "bulk_create_or_update") as extend_bulk_create_or_update_mock, \
                mock.patch.object(new_app_module.service_monitor_repo, "bulk_create"), \
                mock.patch.object(new_app_module.component_graph_repo, "bulk_create"), \
                mock.patch.object(new_app_module.service_group_relation_repo, "bulk_create"), \
                mock.patch.object(new_app_module.service_label_repo, "bulk_create"), \
                mock.patch.object(
                    new_app_module.k8s_attribute_repo,
                    "bulk_create") as bulk_create_k8s_attribute_mock, \
                mock.patch.object(
                    new_app_module.k8s_attribute_repo,
                    "overwrite_by_component_ids") as overwrite_k8s_attribute_mock:
            new_app._save_components()

        extend_bulk_create_mock.assert_not_called()
        extend_bulk_create_or_update_mock.assert_called_once_with([extend_info])
        bulk_create_k8s_attribute_mock.assert_not_called()
        overwrite_k8s_attribute_mock.assert_called_once()
        self.assertEqual(
            overwrite_k8s_attribute_mock.call_args[0][0],
            ["service-id"],
        )


class MarketAppBuildGenerationTestCase(TestCase):
    # capability_id: console.app-version.restore-builds
    def test_generate_builds_allows_components_without_source_metadata(self):
        market_app = market_app_module.MarketApp.__new__(market_app_module.MarketApp)
        market_app.user = mock.Mock(nick_name="tester")
        market_app.new_app = mock.Mock(
            region_name="test-region",
            tenant=mock.Mock(tenant_name="demo-team"),
            components=mock.Mock(return_value=[
                mock.Mock(
                    action_type=market_app_module.ActionType.BUILD.value,
                    component=mock.Mock(
                        component_id="service-id",
                        build_upgrade=False,
                        image="nginx:latest",
                        cmd="nginx -g 'daemon off;'",
                    ),
                    component_source=None,
                )
            ]),
        )

        builds = market_app._generate_builds()

        self.assertEqual(len(builds), 1)
        self.assertEqual(builds[0]["service_id"], "service-id")
        self.assertEqual(builds[0]["image_info"]["image_url"], "nginx:latest")
        self.assertIsNone(builds[0]["image_info"]["user"])
        self.assertIsNone(builds[0]["image_info"]["password"])


class AppRestoreRollbackRecordTestCase(TestCase):
    # capability_id: console.app-version.rollback-record-update-ignore-missing
    def test_update_rollback_record_ignores_missing_record(self):
        restore = app_restore_module.AppRestore.__new__(app_restore_module.AppRestore)
        restore.rollback_record = None

        restore._update_rollback_record(5)


class CleanupPublicationBoundaryTestCase(TestCase):
    def test_publish_dispatch_and_template_write_share_one_protection(self):
        from contextlib import contextmanager
        from console.services.share_services import ShareService, rainbond_app_repo
        cases = [("sync_event", "_sync_event_protected", (object(), "region", "team", mock.Mock(record_id="record"))),
                 ("sync_service_plugin_event", "_sync_service_plugin_event_protected",
                  (object(), "region", "team", "record", mock.Mock(record_id="record")))]
        for public, implementation, arguments in cases:
            with self.subTest(method=public):
                order = []
                result = object()

                @contextmanager
                def protection(region, team):
                    self.assertEqual((region, team), ("region", "team"))
                    order.append("protected")
                    yield
                    order.append("committed")

                def dispatch(*args):
                    self.assertEqual(order, ["protected"])
                    order.append("dispatch-and-save")
                    return result

                with mock.patch("console.services.cleanup_coordination.protect_region_references", protection), \
                     mock.patch.object(ShareService, implementation, side_effect=dispatch, create=True), \
                     mock.patch.object(rainbond_app_repo, "get_rainbond_app_version_by_record_id",
                                       side_effect=AssertionError("unguarded publication body reached")):
                    method = getattr(ShareService, public)
                    method = getattr(method, "__wrapped__", method)
                    returned = method(ShareService.__new__(ShareService), *arguments)
                self.assertIs(returned, result)
                self.assertEqual(order, ["protected", "dispatch-and-save", "committed"])
