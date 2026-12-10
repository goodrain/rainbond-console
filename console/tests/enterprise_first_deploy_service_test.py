# -*- coding: utf-8 -*-
import collections
import json
import os
import sys
import typing
import conftest
from addict import Dict
from copy import deepcopy
from types import ModuleType
from unittest import TestCase, mock
import pytest

for attr in ("Mapping", "MutableMapping", "Sequence", "Iterable", "Iterator"):
    if not hasattr(collections, attr):
        setattr(collections, attr, getattr(collections.abc, attr))
if not hasattr(typing, "NotRequired"):
    typing.NotRequired = typing.Optional
if not hasattr(typing, "TypedDict"):
    try:
        from typing_extensions import TypedDict
        typing.TypedDict = TypedDict
    except ImportError:
        class _TypedDict(dict):
            pass

        typing.TypedDict = _TypedDict

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "openapi-client")))
sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))


class RegionInvokeApiStub(object):
    def get_tenant_events(self, *args, **kwargs):
        raise NotImplementedError

    def get_events_log(self, *args, **kwargs):
        raise NotImplementedError

    def get_event_log(self, *args, **kwargs):
        raise NotImplementedError

    def get_region_resources(self, *args, **kwargs):
        raise NotImplementedError

    def get_cluster_nodes_arch(self, *args, **kwargs):
        raise NotImplementedError

    def get_target_events_list(self, *args, **kwargs):
        raise NotImplementedError

    def get_service_pods(self, *args, **kwargs):
        raise NotImplementedError

    def pod_detail(self, *args, **kwargs):
        raise NotImplementedError

    def yaml_resource_import(self, *args, **kwargs):
        raise NotImplementedError

    def import_upload_chart_resource(self, *args, **kwargs):
        raise NotImplementedError


regionapi_stub = ModuleType("www.apiclient.regionapi")
regionapi_stub.RegionInvokeApi = RegionInvokeApiStub
sys.modules.setdefault("www.apiclient.regionapi", regionapi_stub)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")
os.environ.setdefault("DISABLE_FIRST_DEPLOY_SWEEPER", "1")

import django  # noqa: E402

django.setup()

from django.db import models, transaction  # noqa: E402
from django.db.models.query import QuerySet  # noqa: E402

if not hasattr(QuerySet, "__class_getitem__"):
    QuerySet.__class_getitem__ = classmethod(lambda cls, item: cls)

    class _SubscriptableQuerySetMeta(type(QuerySet)):
        def __getitem__(cls, item):
            return cls

    class SubscriptableQuerySet(QuerySet, metaclass=_SubscriptableQuerySetMeta):
        pass

    models.QuerySet = SubscriptableQuerySet

from console.repositories.first_deploy_repo import enterprise_first_deploy_repo  # noqa: E402
from console.services.enterprise_first_deploy_service import EnterpriseFirstDeployService  # noqa: E402


# capability_id: console.deploy-diagnostics.v3
# capability_id: console.deploy-diagnostics.source-check
# capability_id: console.deploy-diagnostics.offline-mode


class Obj(object):
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class FirstDeployRepoStub(object):
    def __init__(self, payload):
        self.record = Obj(key="record-key")
        self.attempt_record = Obj(key="attempt-key")
        self.payload = deepcopy(payload)
        self.attempt_payload = {}
        self.saved_payloads = []
        self.created_payloads = []
        self.deleted_records = []

    def get_by_enterprise_id(self, _enterprise_id):
        return self.record

    def update_payload(self, _record, payload):
        if getattr(_record, "key", "") == self.attempt_record.key:
            self.attempt_payload = json.loads(json.dumps(payload))
        else:
            self.payload = json.loads(json.dumps(payload))
        self.saved_payloads.append(json.loads(json.dumps(payload)))
        return _record

    def get_by_key(self, _key):
        if _key == self.attempt_record.key:
            return self.attempt_record
        return self.record

    def list_tracking_records(self):
        records = [self.record]
        if self.attempt_payload:
            records.append(self.attempt_record)
        return records

    def load_payload(self, _record):
        if getattr(_record, "key", "") == self.attempt_record.key:
            return json.loads(json.dumps(self.attempt_payload))
        return json.loads(json.dumps(self.payload))

    def create_attempt(self, enterprise_id, payload):
        deploy_attempt_id = (payload.get("deployment_context") or {}).get("deploy_attempt_id")
        self.attempt_record.key = self.build_attempt_key(enterprise_id, deploy_attempt_id)
        self.attempt_payload = deepcopy(payload)
        self.created_payloads.append(deepcopy(payload))
        return self.attempt_record, True

    def delete_payload(self, record):
        self.deleted_records.append(getattr(record, "key", ""))
        if getattr(record, "key", "") == self.attempt_record.key:
            self.attempt_payload = {}

    @staticmethod
    def build_attempt_key(_enterprise_id, deploy_attempt_id):
        return "attempt-key-{}".format(deploy_attempt_id)

    def create_if_absent(self, _enterprise_id, payload):
        self.payload = deepcopy(payload)
        self.created_payloads.append(deepcopy(payload))
        return self.record, True


class EnterpriseFirstDeployServiceTests(TestCase):
    def setUp(self):
        self._enable_telemetry = mock.patch.dict(
            os.environ,
            {"RAINBOND_TELEMETRY_DISABLED": "0", "RAINBOND_ERROR_REPORTING_DISABLED": "0"},
        )
        self._enable_telemetry.start()
        self.addCleanup(self._enable_telemetry.stop)
        self.service = EnterpriseFirstDeployService()
        self.service.RUNTIME_OBSERVE_WINDOW = 30
        self.service.READINESS_FINAL_OBSERVE_WINDOW = 90
        self.service.BUILD_FAILURE_LOG_WAIT_WINDOW = 10
        self.service.COMPILE_FAILURE_LOG_WAIT_WINDOW = 10
        self.service.BUILD_FAILURE_LOG_RETRY_INTERVAL = 1
        self.service.report_async = False

    def test_complete_tracking_emits_first_component_build_failure_with_stable_error_code(self):
        payload = {
            "deploy_type": self.service.DEPLOY_TYPE_SOURCE_CODE,
            "source_language": "java",
            "deployment_context": {"deploy_attempt_id": "attempt-1", "trigger": "create_and_deploy"},
            "service_ids": ["service-1"],
            "terminal_event_eligible": True,
            "build_status": self.service.STATUS_FAILURE,
            "build_failure_category": self.service.FAILURE_CATEGORY_COMPILE_FAILED,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
        }
        repo = FirstDeployRepoStub(payload)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.telemetry_service") as telemetry, \
                mock.patch.object(self.service, "_report_if_needed"), \
                mock.patch(
                    "console.services.enterprise_first_deploy_service.transaction.on_commit",
                    side_effect=lambda callback: callback()):
            self.service._complete_tracking(repo.record, payload, self.service.STATUS_FAILURE)

        telemetry.track_first_component_build_result.assert_called_once_with(
            service_id="service-1",
            attempt_id="attempt-1",
            deploy_type=self.service.DEPLOY_TYPE_SOURCE_CODE,
            language="java",
            success=False,
            error_code=self.service.FAILURE_CATEGORY_COMPILE_FAILED,
            attempt_id_source="backend",
        )
        telemetry.track_first_app_deploy_success.assert_not_called()

    def test_complete_tracking_emits_first_running_events_after_runtime_readiness(self):
        payload = {
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "deployment_context": {"deploy_attempt_id": "attempt-1", "trigger": "create_and_deploy"},
            "service_ids": ["service-1"],
            "terminal_event_eligible": True,
            "build_status": self.service.STATUS_SUCCESS,
            "runtime_status": self.service.STATUS_SUCCESS,
        }
        repo = FirstDeployRepoStub(payload)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.telemetry_service") as telemetry, \
                mock.patch.object(self.service, "_report_if_needed"), \
                mock.patch(
                    "console.services.enterprise_first_deploy_service.platform_first_app_service._get_config",
                    return_value=False), \
                mock.patch(
                    "console.services.enterprise_first_deploy_service.transaction.on_commit",
                    side_effect=lambda callback: callback()):
            self.service._complete_tracking(repo.record, payload, self.service.STATUS_SUCCESS)

        telemetry.track_first_component_build_result.assert_called_once_with(
            service_id="service-1",
            attempt_id="attempt-1",
            deploy_type=self.service.DEPLOY_TYPE_IMAGE,
            language="",
            success=True,
            error_code="",
            attempt_id_source="backend",
        )
        telemetry.track_first_app_deploy_success.assert_called_once_with(
            attempt_id="attempt-1",
            deploy_type=self.service.DEPLOY_TYPE_IMAGE,
            language="",
            attempt_id_source="backend",
        )

    def test_first_running_event_uses_deployment_baseline_when_page_marks_running(self):
        payload = {
            "enterprise_id": "eid-1",
            "report_type": self.service.REPORT_TYPE_FIRST_DEPLOY,
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "terminal_event_eligible": True,
            "build_status": self.service.STATUS_SUCCESS,
            "runtime_status": self.service.STATUS_SUCCESS,
            "instance_deployed_before_tracking": False,
            "deployment_context": {"deploy_attempt_id": "attempt-1", "trigger": "create_and_deploy"},
        }
        repo = FirstDeployRepoStub(payload)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.telemetry_service") as telemetry, \
                mock.patch(
                    "console.services.enterprise_first_deploy_service.platform_first_app_service._get_config",
                    return_value=Obj(value="1")):
            self.service._track_posthog_terminal_events(payload, self.service.STATUS_SUCCESS)

        telemetry.track_first_app_deploy_success.assert_called_once()
        telemetry.mark_first_app_deploy_observed.assert_not_called()

    def test_runtime_failure_emits_first_app_deploy_failed_with_stage_and_category(self):
        payload = {
            "enterprise_id": "eid-1",
            "report_type": self.service.REPORT_TYPE_FIRST_DEPLOY,
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "terminal_event_eligible": True,
            "build_status": self.service.STATUS_SUCCESS,
            "runtime_status": self.service.STATUS_FAILURE,
            "failure_stage": self.service.FAILURE_STAGE_RUNTIME,
            "failure_category": self.service.FAILURE_CATEGORY_POD_CRASH_LOOP,
            "instance_deployed_before_tracking": False,
            "deployment_context": {"deploy_attempt_id": "attempt-1", "trigger": "create_and_deploy"},
        }

        with mock.patch("console.services.enterprise_first_deploy_service.telemetry_service") as telemetry:
            self.service._track_posthog_terminal_events(payload, self.service.STATUS_FAILURE)

        telemetry.track_first_app_deploy_success.assert_not_called()
        telemetry.track_first_app_deploy_failed.assert_called_once_with(
            attempt_id="attempt-1",
            deploy_type=self.service.DEPLOY_TYPE_IMAGE,
            failure_stage=self.service.FAILURE_STAGE_RUNTIME,
            failure_category=self.service.FAILURE_CATEGORY_POD_CRASH_LOOP,
            language="",
            attempt_id_source="backend",
        )

    def test_existing_instance_failure_does_not_emit_first_app_deploy_failed(self):
        payload = {
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "terminal_event_eligible": True,
            "build_status": self.service.STATUS_FAILURE,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "failure_stage": self.service.FAILURE_STAGE_BUILD,
            "failure_category": self.service.FAILURE_CATEGORY_COMPILE_FAILED,
            "instance_deployed_before_tracking": True,
            "deployment_context": {"deploy_attempt_id": "attempt-1", "trigger": "create_and_deploy"},
        }

        with mock.patch("console.services.enterprise_first_deploy_service.telemetry_service") as telemetry:
            self.service._track_posthog_terminal_events(payload, self.service.STATUS_FAILURE)

        telemetry.track_first_app_deploy_failed.assert_not_called()

    def test_begin_tracking_persists_instance_deployment_baseline(self):
        repo = mock.Mock()
        repo.get_by_enterprise_id.return_value = None
        repo.create_if_absent.return_value = (Obj(key="record-key"), True)
        enterprise = Obj(enterprise_alias="demo-enterprise", enterprise_name="demo-enterprise")

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch(
                    "console.services.enterprise_first_deploy_service.TenantEnterprise.objects.filter") as filter_enterprise, \
                mock.patch(
                    "console.services.enterprise_first_deploy_service.platform_first_app_service._get_config",
                    return_value=Obj(value="0")), \
                mock.patch("console.services.enterprise_first_deploy_service.transaction.on_commit"):
            filter_enterprise.return_value.first.return_value = enterprise
            self.service.begin_tracking(
                enterprise_id="eid-1", tenant_name="team", region_name="region",
                deploy_type=self.service.DEPLOY_TYPE_IMAGE, trigger="create_and_deploy")

        payload = repo.create_if_absent.call_args[0][1]
        self.assertFalse(payload["instance_deployed_before_tracking"])

    def test_existing_instance_baseline_prevents_first_running_event(self):
        payload = {
            "enterprise_id": "eid-1",
            "report_type": self.service.REPORT_TYPE_FIRST_DEPLOY,
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "terminal_event_eligible": True,
            "build_status": self.service.STATUS_SUCCESS,
            "runtime_status": self.service.STATUS_SUCCESS,
            "instance_deployed_before_tracking": True,
            "deployment_context": {"deploy_attempt_id": "attempt-1", "trigger": "create_and_deploy"},
        }

        with mock.patch("console.services.enterprise_first_deploy_service.telemetry_service") as telemetry:
            self.service._track_posthog_terminal_events(payload, self.service.STATUS_SUCCESS)

        telemetry.track_first_app_deploy_success.assert_not_called()
        telemetry.mark_first_app_deploy_observed.assert_called_once()

    def test_manual_deploy_never_emits_first_deploy_events(self):
        payload = {
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "terminal_event_eligible": True,
            "build_status": self.service.STATUS_SUCCESS,
            "runtime_status": self.service.STATUS_SUCCESS,
            "deployment_context": {"deploy_attempt_id": "attempt-1", "trigger": "manual_deploy"},
        }

        with mock.patch("console.services.enterprise_first_deploy_service.telemetry_service") as telemetry:
            self.service._track_posthog_terminal_events(payload, self.service.STATUS_SUCCESS)

        telemetry.track_first_component_build_result.assert_not_called()
        telemetry.track_first_app_deploy_success.assert_not_called()

    def test_terminal_tracking_is_discarded_when_transaction_rolls_back(self):
        payload = {
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "terminal_event_eligible": True,
            "build_status": self.service.STATUS_SUCCESS,
            "runtime_status": self.service.STATUS_SUCCESS,
            "deployment_context": {"deploy_attempt_id": "attempt-1", "trigger": "create_and_deploy"},
        }

        with mock.patch.object(self.service, "_track_posthog_terminal_events") as track_events:
            with self.assertRaises(RuntimeError):
                with transaction.atomic():
                    self.service._schedule_posthog_terminal_events(payload, self.service.STATUS_SUCCESS)
                    raise RuntimeError("rollback")

        track_events.assert_not_called()

    def test_terminal_tracking_swallows_telemetry_exception(self):
        payload = {
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "terminal_event_eligible": True,
            "build_status": self.service.STATUS_SUCCESS,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "service_ids": ["service-1"],
            "deployment_context": {"deploy_attempt_id": "attempt-1", "trigger": "create_and_deploy"},
        }

        with mock.patch("console.services.enterprise_first_deploy_service.telemetry_service") as telemetry:
            telemetry.track_first_component_build_result.side_effect = RuntimeError("telemetry unavailable")
            self.service._track_posthog_terminal_events(payload, self.service.STATUS_FAILURE)

        telemetry.track_first_component_build_result.assert_called_once()

    def test_build_payload_uses_valid_frontend_attempt_id(self):
        payload = self.service._build_payload(
            enterprise_id="enterprise-1", tenant_name="team", region_name="region",
            deploy_type=self.service.DEPLOY_TYPE_IMAGE, attempt_id="7991c273-0f24-4b1d-b4b0-d7900ba30c18")

        context = payload["deployment_context"]
        self.assertEqual(context["deploy_attempt_id"], "7991c273-0f24-4b1d-b4b0-d7900ba30c18")
        self.assertEqual(context["attempt_id_source"], "frontend")

    def test_build_payload_replaces_invalid_attempt_id(self):
        payload = self.service._build_payload(
            enterprise_id="enterprise-1", tenant_name="team", region_name="region",
            deploy_type=self.service.DEPLOY_TYPE_IMAGE, attempt_id="not-a-uuid")

        context = payload["deployment_context"]
        self.assertEqual(context["attempt_id_source"], "backend")
        self.assertRegex(context["deploy_attempt_id"], r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

    def test_mark_success_and_empty_events_do_not_emit_terminal_events(self):
        payload = {
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "deployment_context": {"deploy_attempt_id": "attempt-1", "trigger": "create_and_deploy"},
            "service_ids": ["service-1"],
            "build_status": self.service.STAGE_STATUS_PENDING,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
        }
        repo = FirstDeployRepoStub(payload)
        tracker = {"key": repo.record.key, "enterprise_id": "enterprise-1", "service_id": "service-1"}

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.telemetry_service") as telemetry, \
                mock.patch.object(self.service, "_report_if_needed"):
            self.service.bind_events(tracker, [])
            self.service.mark_success(tracker)

        telemetry.track_first_component_build_result.assert_not_called()
        telemetry.track_first_app_deploy_success.assert_not_called()

    def test_sync_record_keeps_multi_component_build_results_separate(self):
        payload = {
            "enterprise_id": "eid-1", "deploy_type": self.service.DEPLOY_TYPE_SOURCE_CODE,
            "status": self.service.STATUS_PENDING, "build_status": self.service.STAGE_STATUS_PENDING,
            "runtime_status": self.service.STAGE_STATUS_PENDING, "event_ids": ["event-a", "event-b"],
            "terminal_event_eligible": True,
            "deployment_context": {"deploy_attempt_id": "attempt-1", "trigger": "create_and_deploy"},
        }
        repo = FirstDeployRepoStub(payload)
        events = [
            {"EventID": "event-a", "ServiceID": "service-a", "Status": "success", "OptType": "build"},
            {"EventID": "event-b", "ServiceID": "service-b", "Status": "failure", "OptType": "build",
             "Message": "compile failed"},
        ]

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": events}), \
                mock.patch.object(self.service, "_report_if_needed"), \
                mock.patch.object(self.service, "_collect_failure_logs"), \
                mock.patch("console.services.enterprise_first_deploy_service.telemetry_service") as telemetry, \
                mock.patch(
                    "console.services.enterprise_first_deploy_service.transaction.on_commit",
                    side_effect=lambda callback: callback()):
            self.assertEqual(self.service._sync_record(repo.record, payload, "team", "region"), self.service.STATUS_FAILURE)

        self.assertEqual(repo.payload["component_build_results"]["service-a"]["status"], self.service.STATUS_SUCCESS)
        self.assertEqual(repo.payload["component_build_results"]["service-b"]["status"], self.service.STATUS_FAILURE)
        self.assertEqual(telemetry.track_first_component_build_result.call_count, 2)
        self.assertEqual(
            {
                call.kwargs["service_id"]: call.kwargs["success"]
                for call in telemetry.track_first_component_build_result.call_args_list
            },
            {"service-a": True, "service-b": False})

    def test_offline_mode_does_not_start_report_sweeper(self):
        with mock.patch.dict(os.environ, {"DISABLE_DEFAULT_APP_MARKET": "true"}, clear=True), \
                mock.patch("console.services.enterprise_first_deploy_service.threading.Thread") as mock_thread:
            EnterpriseFirstDeployService()

        mock_thread.assert_not_called()

    def test_online_mode_starts_report_sweeper(self):
        worker = mock.Mock()

        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch("console.services.enterprise_first_deploy_service.threading.Thread",
                           return_value=worker) as mock_thread:
            service = EnterpriseFirstDeployService()

        mock_thread.assert_called_once_with(target=service._resume_pending_trackers_loop)
        self.assertTrue(worker.daemon)
        worker.start.assert_called_once_with()

    def test_report_sweeper_resets_database_connection_after_error(self):
        with mock.patch.object(
                self.service,
                "_resume_pending_trackers_once",
                side_effect=RuntimeError("database connection lost"),
        ), mock.patch(
                "console.services.enterprise_first_deploy_service.close_old_connections",
        ) as mock_close_old_connections, mock.patch(
                "console.services.enterprise_first_deploy_service.connections.close_all",
        ) as mock_close_all, mock.patch(
                "console.services.enterprise_first_deploy_service.time.sleep",
                side_effect=KeyboardInterrupt,
        ):
            with self.assertRaises(KeyboardInterrupt):
                self.service._resume_pending_trackers_loop()

        mock_close_old_connections.assert_called_once_with()
        mock_close_all.assert_called_once_with()

    def test_report_worker_manages_database_connection_lifecycle(self):
        repo = mock.Mock()
        repo.get_by_key.return_value = None

        with mock.patch(
                "console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo",
                repo,
        ), mock.patch(
                "console.services.enterprise_first_deploy_service.close_old_connections",
        ) as mock_close_old_connections, mock.patch(
                "console.services.enterprise_first_deploy_service.connections.close_all",
        ) as mock_close_all:
            self.service._report_by_key("record-key")

        mock_close_old_connections.assert_called_once_with()
        mock_close_all.assert_called_once_with()

    def test_environment_worker_manages_database_connection_lifecycle(self):
        repo = mock.Mock()
        repo.get_by_key.return_value = None

        with mock.patch(
                "console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo",
                repo,
        ), mock.patch(
                "console.services.enterprise_first_deploy_service.close_old_connections",
        ) as mock_close_old_connections, mock.patch(
                "console.services.enterprise_first_deploy_service.connections.close_all",
        ) as mock_close_all:
            self.service._collect_environment_by_key("record-key", "enterprise-id", "region-name")

        mock_close_old_connections.assert_called_once_with()
        mock_close_all.assert_called_once_with()

    def test_offline_mode_skips_report_request(self):
        with mock.patch.dict(os.environ, {"DISABLE_DEFAULT_APP_MARKET": "true"}, clear=True), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post") as mock_post, \
                mock.patch("console.services.enterprise_first_deploy_service.time.sleep") as mock_sleep:
            result = self.service._post_report_payload({"eid": "eid-1"})

        self.assertTrue(result)
        mock_post.assert_not_called()
        mock_sleep.assert_not_called()

    def test_telemetry_disabled_skips_report_request(self):
        with mock.patch.dict(os.environ, {"RAINBOND_TELEMETRY_DISABLED": "true"}, clear=True), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post") as mock_post, \
                mock.patch("console.services.enterprise_first_deploy_service.time.sleep") as mock_sleep:
            result = self.service._post_report_payload({"eid": "eid-1"})

        self.assertTrue(result)
        mock_post.assert_not_called()
        mock_sleep.assert_not_called()

    def test_blocked_report_fails_even_when_reporting_swallows_the_error(self):
        blocked_request_count = conftest.blocked_external_http_request_count()
        self.service.REPORT_URL = "https://example.invalid/first-deploy"

        with mock.patch("console.services.enterprise_first_deploy_service.time.sleep"):
            self.assertFalse(self.service._post_report_payload({"eid": "eid-1"}))

        with pytest.raises(pytest.fail.Exception):
            conftest.fail_for_blocked_external_http_requests_since(blocked_request_count)

    def test_offline_mode_does_not_create_deploy_tracking(self):
        repo = mock.Mock()
        begin_methods = (
            self.service.begin_tracking,
            self.service.begin_deploy_attempt_tracking,
            self.service.begin_deploy_tracking,
        )

        with mock.patch.dict(os.environ, {"DISABLE_DEFAULT_APP_MARKET": "true"}, clear=True), \
                mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo):
            for begin_tracking in begin_methods:
                with self.subTest(begin_tracking=begin_tracking.__name__):
                    tracker = begin_tracking(
                        enterprise_id="eid-1",
                        tenant_name="demo-team",
                        region_name="demo-region",
                        deploy_type=self.service.DEPLOY_TYPE_IMAGE)
                    self.assertIsNone(tracker)

        self.assertEqual(repo.mock_calls, [])

    def test_offline_mode_does_not_persist_source_check_failure(self):
        repo = mock.Mock()
        repo.get_by_enterprise_id.return_value = None
        repo.create_if_absent.return_value = (Obj(key="record-key"), True)

        with mock.patch.dict(os.environ, {"DISABLE_DEFAULT_APP_MARKET": "true"}, clear=True), \
                mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.TenantEnterprise.objects.filter"):
            self.service.report_source_check_failure(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                reason="source repository unreachable")

        self.assertEqual(repo.mock_calls, [])

    def test_offline_mode_marks_first_deploy_report_handled_without_thread(self):
        payload = {
            "enterprise_id": "eid-1",
            "report_type": self.service.REPORT_TYPE_FIRST_DEPLOY,
            "status": self.service.STATUS_SUCCESS,
            "reported": False,
        }
        repo = FirstDeployRepoStub(payload)
        self.service.report_async = True

        with mock.patch.dict(os.environ, {"DISABLE_DEFAULT_APP_MARKET": "true"}, clear=True), \
                mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch.object(self.service, "_start_report_thread") as mock_start_report_thread, \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post") as mock_post:
            self.service._report_if_needed(repo.record, payload, async_report=True)

        self.assertTrue(repo.payload["reported"])
        mock_start_report_thread.assert_not_called()
        mock_post.assert_not_called()

    def test_telemetry_disabled_marks_first_deploy_report_handled_without_thread(self):
        payload = {
            "enterprise_id": "eid-1",
            "report_type": self.service.REPORT_TYPE_FIRST_DEPLOY,
            "status": self.service.STATUS_SUCCESS,
            "reported": False,
        }
        repo = FirstDeployRepoStub(payload)
        self.service.report_async = True

        with mock.patch.dict(os.environ, {"RAINBOND_TELEMETRY_DISABLED": "true"}, clear=True), \
                mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch.object(self.service, "_start_report_thread") as mock_start_report_thread, \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post") as mock_post:
            self.service._report_if_needed(repo.record, payload, async_report=True)

        self.assertTrue(repo.payload["reported"])
        mock_start_report_thread.assert_not_called()
        mock_post.assert_not_called()

    def test_offline_mode_removes_unreported_deploy_attempt(self):
        payload = {
            "enterprise_id": "eid-1",
            "report_type": self.service.REPORT_TYPE_DEPLOY_ATTEMPT,
            "status": self.service.STATUS_FAILURE,
            "reported": False,
        }
        repo = FirstDeployRepoStub({"status": self.service.STATUS_SUCCESS, "reported": True})
        repo.attempt_payload = deepcopy(payload)
        self.service.report_async = True

        with mock.patch.dict(os.environ, {"DISABLE_DEFAULT_APP_MARKET": "true"}, clear=True), \
                mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch.object(self.service, "_start_report_thread") as mock_start_report_thread, \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post") as mock_post:
            self.service._report_if_needed(repo.attempt_record, payload, async_report=True, key=repo.attempt_record.key)

        self.assertEqual(repo.deleted_records, [repo.attempt_record.key])
        mock_start_report_thread.assert_not_called()
        mock_post.assert_not_called()

    def test_offline_mode_forgets_unpersisted_report(self):
        payload = {
            "enterprise_id": "eid-1",
            "report_type": self.service.REPORT_TYPE_FIRST_DEPLOY,
            "status": self.service.STATUS_SUCCESS,
            "reported": False,
        }
        key = "memory-report-key"
        self.service._save_memory_payload(key, payload)

        with mock.patch.dict(os.environ, {"DISABLE_DEFAULT_APP_MARKET": "true"}, clear=True), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post") as mock_post:
            self.service._report_if_needed(None, payload, async_report=True, key=key)

        self.assertIsNone(self.service._load_memory_payload(key))
        mock_post.assert_not_called()

    def test_build_payload_seeds_service_ids_for_runtime_watch(self):
        enterprise = Obj(enterprise_alias="demo-enterprise", enterprise_name="demo-enterprise")
        with mock.patch("console.services.enterprise_first_deploy_service.TenantEnterprise.objects.filter") as mock_filter:
            mock_filter.return_value.first.return_value = enterprise
            payload = self.service._build_payload(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                deploy_type=self.service.DEPLOY_TYPE_SOURCE_CODE,
                operator="admin",
                source_language="Java",
                service_id="service-1")

        self.assertEqual(payload["service_ids"], ["service-1"])

    def test_build_payload_marks_first_deploy_report_type(self):
        enterprise = Obj(enterprise_alias="demo-enterprise", enterprise_name="demo-enterprise")
        with mock.patch("console.services.enterprise_first_deploy_service.TenantEnterprise.objects.filter") as mock_filter:
            mock_filter.return_value.first.return_value = enterprise
            payload = self.service._build_payload(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                deploy_type=self.service.DEPLOY_TYPE_IMAGE)

        self.assertEqual(payload["report_type"], self.service.REPORT_TYPE_FIRST_DEPLOY)
        self.assertTrue(payload["is_first_deploy"])

    def test_get_deploy_type_classifies_extended_deploy_sources(self):
        cases = {
            "source_code": self.service.DEPLOY_TYPE_SOURCE_CODE,
            "package_build": self.service.DEPLOY_TYPE_SOURCE_CODE,
            "market": self.service.DEPLOY_TYPE_APP_MARKET,
            "docker_image": self.service.DEPLOY_TYPE_IMAGE,
            "docker_run": self.service.DEPLOY_TYPE_IMAGE,
            "docker_compose": self.service.DEPLOY_TYPE_DOCKER_COMPOSE,
            "kubeblocks": self.service.DEPLOY_TYPE_DATABASE,
            "kubeblocks_component": self.service.DEPLOY_TYPE_DATABASE,
            "vm_run": self.service.DEPLOY_TYPE_VIRTUAL_MACHINE,
            "k8s_resource": self.service.DEPLOY_TYPE_K8S_RESOURCE,
            "yaml": self.service.DEPLOY_TYPE_YAML,
            "helm": self.service.DEPLOY_TYPE_HELM,
        }

        for service_source, expected_deploy_type in cases.items():
            self.assertEqual(self.service.get_deploy_type(service_source), expected_deploy_type)

    def test_preflight_failure_stage_is_preserved(self):
        payload = {
            "enterprise_id": "eid-1",
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "status": self.service.STATUS_PENDING,
        }

        self.service._set_stage_failure(
            payload,
            self.service.FAILURE_STAGE_PREFLIGHT,
            reason="仓库地址格式不正确",
            failure_logs=[])

        self.assertEqual(payload["failure_stage"], self.service.FAILURE_STAGE_PREFLIGHT)
        self.assertEqual(payload["preflight_status"], self.service.STATUS_FAILURE)
        self.assertEqual(payload["preflight_failure_reason"], "仓库地址格式不正确")

    def test_workload_context_builders_do_not_include_sensitive_raw_values(self):
        database_context = self.service.build_database_workload_context({
            "database_type": "mysql",
            "version": "8.0.30",
            "cpu": "500m",
            "memory": "512Mi",
            "storage_size": "10Gi",
            "backup_repo": "team-a-prod",
            "password": "plain-secret",
        })
        helm_context = self.service.build_helm_workload_context(
            app_id=12,
            chart="bitnami/mysql",
            version="8.0.30",
            overrides=["mysql.auth.rootPassword=plain-secret"])
        yaml_context = self.service.build_yaml_workload_context(
            event_id="event-1",
            imported={
                "k8s_resources": [{
                    "kind": "Secret"
                }, {
                    "kind": "Deployment"
                }],
                "component": [{
                    "name": "api"
                }],
            })

        self.assertEqual(database_context["source_type"], "database")
        self.assertEqual(database_context["database_type"], "mysql")
        self.assertEqual(database_context["backup_repo_configured"], True)
        self.assertNotIn("password", str(database_context).lower())
        self.assertEqual(helm_context["source_type"], "helm")
        self.assertEqual(helm_context["override_count"], 1)
        self.assertNotIn("plain-secret", str(helm_context))
        self.assertEqual(yaml_context["source_type"], "yaml")
        self.assertEqual(yaml_context["resource_count"], 2)
        self.assertEqual(yaml_context["component_count"], 1)
        self.assertNotIn("Secret", yaml_context["resource_kinds"])

    def test_extract_deploy_failure_reasons_reads_batch_deploy_result(self):
        services = [
            Obj(service_alias="grapi", service_cname="api", _last_deploy_result={
                "code": 500,
                "msg": "builder failed",
            }),
            Obj(service_alias="grweb", service_cname="web", _last_deploy_result={
                "code": 200,
                "msg": "success",
            }),
        ]

        reasons = self.service.extract_deploy_failure_reasons(services)

        self.assertEqual(reasons, ["api: builder failed"])

    def test_safe_begin_deploy_tracking_never_blocks_business_flow(self):
        with mock.patch.object(self.service, "begin_deploy_tracking", side_effect=Exception("report server down")):
            tracker = self.service.safe_begin_deploy_tracking(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                deploy_type=self.service.DEPLOY_TYPE_IMAGE)

        self.assertIsNone(tracker)

    def test_begin_deploy_attempt_tracking_uses_recoverable_attempt_record_after_first_deploy_finished(self):
        repo = FirstDeployRepoStub({
            "enterprise_id": "eid-1",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "status": self.service.STATUS_SUCCESS,
            "reported": True,
        })
        service = Obj(
            service_id="service-1",
            service_alias="grdemo",
            service_cname="demo",
            service_source="source_code",
            language="Java",
        )

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.TenantEnterprise.objects.filter") as mock_filter, \
                mock.patch("console.services.enterprise_first_deploy_service.transaction.on_commit",
                           side_effect=lambda _func: None):
            mock_filter.return_value.first.return_value = Obj(enterprise_alias="demo-enterprise")
            tracker = self.service.begin_deploy_attempt_tracking(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                deploy_type=self.service.DEPLOY_TYPE_SOURCE_CODE,
                operator="admin",
                source_language="Java",
                service_id="service-1",
                service_alias="grdemo",
                service=service,
                trigger="manual_deploy")

        self.assertIsNotNone(tracker)
        self.assertNotIn("memory_only", tracker)
        self.assertEqual(len(repo.created_payloads), 1)
        self.assertEqual(repo.attempt_payload["report_type"], self.service.REPORT_TYPE_DEPLOY_ATTEMPT)
        self.assertFalse(repo.attempt_payload["is_first_deploy"])
        self.assertEqual(repo.attempt_payload["deployment_context"]["trigger"], "manual_deploy")
        self.assertTrue(repo.attempt_payload["instance_deployed_before_tracking"])
        self.assertEqual(tracker["key"], repo.attempt_record.key)
        self.assertEqual(repo.payload["status"], self.service.STATUS_SUCCESS)

    def test_begin_deploy_tracking_creates_first_deploy_record_when_enterprise_has_no_record(self):
        repo = mock.Mock()
        repo.get_by_enterprise_id.return_value = None
        repo.create_if_absent.return_value = (Obj(key="record-key"), True)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch.object(self.service, "_start_environment_collect_thread", create=True) as mock_start_collect, \
                mock.patch("console.services.enterprise_first_deploy_service.transaction.on_commit",
                           side_effect=lambda func: func()), \
                mock.patch("console.services.enterprise_first_deploy_service.TenantEnterprise.objects.filter") as mock_filter:
            mock_filter.return_value.first.return_value = Obj(enterprise_alias="demo-enterprise")
            tracker = self.service.begin_deploy_tracking(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                deploy_type=self.service.DEPLOY_TYPE_IMAGE,
                trigger="create_and_deploy")

        self.assertEqual(tracker["key"], "record-key")
        repo.create_if_absent.assert_called_once()
        mock_start_collect.assert_called_once_with("record-key", "eid-1", "demo-region")

    def test_begin_deploy_tracking_creates_deploy_attempt_after_first_deploy_finished(self):
        repo = FirstDeployRepoStub({
            "enterprise_id": "eid-1",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "status": self.service.STATUS_SUCCESS,
            "reported": True,
        })
        service = Obj(
            service_id="service-1",
            service_alias="grdemo",
            service_cname="demo",
            service_source="docker_image",
            language="",
        )

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.TenantEnterprise.objects.filter") as mock_filter, \
                mock.patch("console.services.enterprise_first_deploy_service.transaction.on_commit",
                           side_effect=lambda _func: None):
            mock_filter.return_value.first.return_value = Obj(enterprise_alias="demo-enterprise")
            tracker = self.service.begin_deploy_tracking(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                deploy_type=self.service.DEPLOY_TYPE_IMAGE,
                service_id="service-1",
                service_alias="grdemo",
                service=service,
                trigger="create_and_deploy")

        self.assertIsNotNone(tracker)
        self.assertEqual(tracker["key"], repo.attempt_record.key)
        self.assertEqual(repo.attempt_payload["report_type"], self.service.REPORT_TYPE_DEPLOY_ATTEMPT)
        self.assertFalse(repo.attempt_payload["is_first_deploy"])
        self.assertEqual(repo.attempt_payload["deployment_context"]["trigger"], "create_and_deploy")
        self.assertTrue(repo.attempt_payload["instance_deployed_before_tracking"])
        self.assertEqual(repo.payload["status"], self.service.STATUS_SUCCESS)

    def test_deploy_attempt_mark_failure_posts_and_removes_recoverable_attempt_record(self):
        repo = FirstDeployRepoStub({
            "enterprise_id": "eid-1",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "status": self.service.STATUS_SUCCESS,
            "reported": True,
        })
        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.TenantEnterprise.objects.filter") as mock_filter, \
                mock.patch("console.services.enterprise_first_deploy_service.transaction.on_commit",
                           side_effect=lambda _func: None), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=Obj(status_code=200)) as mock_post:
            mock_filter.return_value.first.return_value = Obj(enterprise_alias="demo-enterprise")
            tracker = self.service.begin_deploy_attempt_tracking(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                deploy_type=self.service.DEPLOY_TYPE_IMAGE,
                trigger="manual_deploy")
            self.service.mark_failure(tracker, reason="container startup failed")

        self.assertEqual(len(repo.saved_payloads), 1)
        self.assertEqual(repo.saved_payloads[0]["status"], self.service.STATUS_FAILURE)
        self.assertEqual(repo.attempt_payload, {})
        self.assertEqual(repo.deleted_records, [repo.attempt_record.key])
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["report_type"], self.service.REPORT_TYPE_DEPLOY_ATTEMPT)
        self.assertFalse(report_payload["is_first_deploy"])
        self.assertFalse(report_payload["is_success"])
        self.assertEqual(report_payload["failure_reason"], "container startup failed")

    def test_bind_events_reports_deploy_attempt_dispatch_success_immediately(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "payload_version": 3,
            "report_type": self.service.REPORT_TYPE_DEPLOY_ATTEMPT,
            "is_first_deploy": False,
            "status": self.service.STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": [],
            "service_ids": ["service-1"],
            "deployment_context": {
                "deploy_attempt_id": "attempt-dispatch-1",
                "trigger": "manual_deploy",
            },
            "app_context": {},
            "environment_context": {},
            "workload_context": {},
            "success_events": [],
            "failure_events": [],
            "failure_logs": [],
        }
        repo = FirstDeployRepoStub({"status": self.service.STATUS_SUCCESS, "reported": True})
        repo.attempt_payload = deepcopy(payload)
        repo.attempt_record.key = "attempt-key"
        tracker = {
            "enterprise_id": "eid-1",
            "key": "attempt-key",
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "service_id": "service-1",
        }

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.transaction.on_commit",
                           side_effect=lambda func: func()), \
                mock.patch.object(self.service, "_start_sync_thread") as mock_start_sync_thread, \
                mock.patch.object(self.service, "_post_report_payload", return_value=True) as mock_post:
            self.service.bind_events(tracker, ["deploy-event-1"])

        report_payload = mock_post.call_args[0][0]
        self.assertEqual(report_payload["report_type"], self.service.REPORT_TYPE_DEPLOY_ATTEMPT)
        self.assertTrue(report_payload["is_success"])
        self.assertEqual(report_payload["deployment_context"]["deploy_attempt_id"], "attempt-dispatch-1")
        self.assertEqual(report_payload["success_events"][0]["event_id"], "deploy-event-1")
        self.assertEqual(repo.attempt_payload["status"], self.service.STATUS_PENDING)
        mock_start_sync_thread.assert_called_once_with("attempt-key", "demo-team", "demo-region")

    def test_deploy_attempt_completion_reports_without_background_thread(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "payload_version": 3,
            "report_type": self.service.REPORT_TYPE_DEPLOY_ATTEMPT,
            "is_first_deploy": False,
            "status": self.service.STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["deploy-event-1"],
            "service_ids": ["service-1"],
            "deployment_context": {
                "deploy_attempt_id": "attempt-failure-1",
                "trigger": "manual_deploy",
            },
            "app_context": {},
            "environment_context": {},
            "workload_context": {},
            "success_events": [],
            "failure_events": [],
            "failure_logs": [],
        }
        repo = FirstDeployRepoStub({"status": self.service.STATUS_SUCCESS, "reported": True})
        repo.attempt_payload = deepcopy(payload)
        repo.attempt_record.key = "attempt-key"
        self.service.report_async = True

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch.object(self.service, "_start_report_thread") as mock_start_report_thread, \
                mock.patch.object(self.service, "_post_report_payload", return_value=True) as mock_post:
            self.service._set_stage_failure(payload, self.service.FAILURE_STAGE_BUILD, reason="build failed")
            self.service._complete_tracking(repo.attempt_record, payload, self.service.STATUS_FAILURE, key="attempt-key")

        self.assertEqual(mock_post.call_count, 1)
        self.assertFalse(mock_start_report_thread.called)
        self.assertEqual(repo.deleted_records, ["attempt-key"])

    def test_build_payload_includes_v3_diagnostic_context(self):
        enterprise = Obj(enterprise_alias="demo-enterprise", enterprise_name="demo-enterprise")
        service = Obj(
            service_id="service-1",
            service_alias="grabc123",
            service_cname="用户订单服务",
            service_source="source_code",
            language="Java-maven",
            arch="amd64",
            build_strategy="cnb",
            min_memory=512,
            min_cpu=100,
            min_node=2,
            total_memory=1024,
        )
        app_context = {
            "app_name": "客户生产应用",
            "market_app_name": "WordPress",
            "app_model_key": "wordpress",
            "app_model_version": "1.0.0",
            "component_count": 2,
        }
        environment_context = {
            "collect_status": "success",
            "node_count": 3,
            "ready_nodes": 2,
            "arch": ["amd64"],
        }

        with mock.patch("console.services.enterprise_first_deploy_service.TenantEnterprise.objects.filter") as mock_filter:
            mock_filter.return_value.first.return_value = enterprise
            payload = self.service._build_payload(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                deploy_type=self.service.DEPLOY_TYPE_SOURCE_CODE,
                operator="admin",
                source_language="Java",
                service_id="service-1",
                service_alias="grabc123",
                service=service,
                trigger="create_and_deploy",
                app_context=app_context,
                environment_context=environment_context)

        self.assertEqual(payload["payload_version"], 3)
        self.assertEqual(payload["deployment_context"]["trigger"], "create_and_deploy")
        self.assertEqual(payload["deployment_context"]["service_source"], "source_code")
        self.assertEqual(payload["app_context"]["market_app_name"], "WordPress")
        self.assertEqual(payload["app_context"]["app_name_hash"], self.service._hash_identifier("eid-1", "客户生产应用"))
        self.assertNotIn("app_name", payload["app_context"])
        self.assertEqual(payload["environment_context"]["node_count"], 3)
        self.assertEqual(payload["workload_context"]["total_memory"], 1024)
        self.assertEqual(payload["workload_context"]["min_node"], 2)

    def test_begin_tracking_does_not_block_on_pending_report(self):
        self.service.report_async = True
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_SOURCE_CODE,
            "source_language": "Java",
            "status": self.service.STATUS_FAILURE,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-build-1"],
            "service_ids": ["service-1"],
        }
        repo = FirstDeployRepoStub(payload)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch.object(self.service, "_start_report_thread", create=True) as mock_start_report, \
                mock.patch.object(self.service, "_start_environment_collect_thread", create=True) as mock_start_collect, \
                mock.patch("console.services.enterprise_first_deploy_service.TenantEnterprise.objects.filter") as mock_filter, \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post") as mock_post:
            mock_filter.return_value.first.return_value = Obj(
                enterprise_alias="demo-enterprise",
                enterprise_name="demo-enterprise")
            tracker = self.service.begin_tracking(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                deploy_type=self.service.DEPLOY_TYPE_SOURCE_CODE,
                operator="admin",
                source_language="Java",
                service_id="service-1")

        self.assertIsNone(tracker)
        mock_start_report.assert_called_once_with("record-key")
        mock_start_collect.assert_not_called()
        self.assertFalse(mock_post.called)
        self.assertEqual(len(repo.created_payloads), 0)

    def test_begin_tracking_skips_after_first_success_result(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "status": self.service.STATUS_SUCCESS,
            "reported": True,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": [],
            "service_ids": [],
        }
        repo = FirstDeployRepoStub(payload)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch.object(self.service, "_start_report_thread", create=True) as mock_start_report, \
                mock.patch.object(self.service, "_start_environment_collect_thread", create=True) as mock_start_collect:
            tracker = self.service.begin_tracking(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                deploy_type=self.service.DEPLOY_TYPE_IMAGE)

        self.assertIsNone(tracker)
        self.assertEqual(len(repo.created_payloads), 0)
        mock_start_report.assert_not_called()
        mock_start_collect.assert_not_called()

    def test_begin_tracking_skips_after_first_failure_result(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_SOURCE_CODE,
            "source_language": "Java",
            "status": self.service.STATUS_FAILURE,
            "reported": True,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-build-1"],
            "service_ids": ["service-1"],
            "failure_stage": self.service.FAILURE_STAGE_BUILD,
            "failure_reason": "build failed",
        }
        repo = FirstDeployRepoStub(payload)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch.object(self.service, "_start_report_thread", create=True) as mock_start_report, \
                mock.patch.object(self.service, "_start_environment_collect_thread", create=True) as mock_start_collect:
            tracker = self.service.begin_tracking(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                deploy_type=self.service.DEPLOY_TYPE_SOURCE_CODE)

        self.assertIsNone(tracker)
        self.assertEqual(len(repo.created_payloads), 0)
        mock_start_report.assert_not_called()
        mock_start_collect.assert_not_called()

    def test_begin_tracking_creates_first_enterprise_record(self):
        repo = mock.Mock()
        repo.get_by_enterprise_id.return_value = None
        repo.create_if_absent.return_value = (Obj(key="record-key"), True)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch.object(self.service, "_start_environment_collect_thread", create=True) as mock_start_collect, \
                mock.patch("console.services.enterprise_first_deploy_service.transaction.on_commit",
                           side_effect=lambda func: func()), \
                mock.patch("console.services.enterprise_first_deploy_service.TenantEnterprise.objects.filter") as mock_filter:
            mock_filter.return_value.first.return_value = Obj(enterprise_alias="demo-enterprise")
            tracker = self.service.begin_tracking(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                deploy_type=self.service.DEPLOY_TYPE_IMAGE)

        self.assertEqual(tracker["key"], "record-key")
        repo.create_if_absent.assert_called_once()
        mock_start_collect.assert_called_once_with("record-key", "eid-1", "demo-region")

    def test_safe_begin_tracking_returns_none_when_collection_setup_fails(self):
        repo = mock.Mock()
        repo.get_by_enterprise_id.side_effect = RuntimeError("db unavailable")

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo):
            tracker = self.service.safe_begin_tracking(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                deploy_type=self.service.DEPLOY_TYPE_SOURCE_CODE)

        self.assertIsNone(tracker)

    def test_sync_record_reports_build_failure_with_redacted_logs(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_SOURCE_CODE,
            "source_language": "Java",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STAGE_STATUS_PENDING,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-build-1"],
            "service_ids": ["service-1"],
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "event-build-1",
                               "service_id": "service-1",
                               "opt_type": "build-service",
                               "status": "failure",
                               "final_status": "complete",
                               "message": "build failed",
                               "reason": "compile error",
                               "start_time": "2026-05-06 10:00:00",
                               "end_time": "2026-05-06 10:03:00",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                           return_value=(Obj(status=200), {"list": [{
                               "time": "2026-05-06 10:02:59",
                               "message": "PASSWORD=plain-text",
                           }]})), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_stage"], self.service.FAILURE_STAGE_BUILD)
        self.assertEqual(report_payload["payload_version"], self.service.PAYLOAD_VERSION)
        self.assertEqual(report_payload["failure_reason"], "build failed")
        self.assertEqual(report_payload["failure_events"][0]["event_id"], "event-build-1")
        self.assertEqual(report_payload["failure_logs"][0]["stage"], self.service.FAILURE_STAGE_BUILD)
        self.assertEqual(report_payload["failure_logs"][0]["lines"][0]["message"], "PASSWORD=<redacted>")
        self.assertTrue(repo.payload["reported"])

    def test_sync_record_falls_back_to_service_event_log_for_build_failure(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_SOURCE_CODE,
            "source_language": "Go",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STAGE_STATUS_PENDING,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-build-1"],
            "service_ids": ["service-1"],
            "service_alias": "grbuild1",
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "event-build-1",
                               "service_id": "",
                               "opt_type": "build-service",
                               "status": "failure",
                               "final_status": "complete",
                               "message": "编译失败，请查看构建日志",
                               "reason": "",
                               "start_time": "2026-05-06 10:00:00",
                               "end_time": "2026-05-06 10:03:00",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                           side_effect=RuntimeError("event log api down")), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_event_log",
                           return_value=(Obj(status=200), {"list": [
                               {"time": "2026-05-06 10:02:58", "message": "go: module example.com/missing not found"},
                               {"time": "2026-05-06 10:02:59", "message": "make: *** [build] Error 1"},
                           ]})) as mock_service_log, \
                mock.patch("console.services.enterprise_first_deploy_service.time.sleep"), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["log_collect_status"], self.service.LOG_COLLECT_STATUS_COLLECTED)
        self.assertEqual(report_payload["failure_logs"][0]["source"], "service_event_log")
        self.assertIn("go: module example.com/missing not found", report_payload["failure_logs"][0]["lines"][0]["message"])
        mock_service_log.assert_called()

    def test_report_failure_includes_v3_context_and_ignores_send_errors(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_SOURCE_CODE,
            "source_language": "Java",
            "payload_version": 3,
            "status": self.service.STATUS_FAILURE,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-build-1"],
            "service_ids": ["service-1"],
            "deployment_context": {
                "deploy_attempt_id": "attempt-1",
                "trigger": "create_and_deploy",
                "service_source": "source_code",
            },
            "app_context": {
                "app_name_hash": "hash-app",
                "component_count": 1,
            },
            "environment_context": {
                "collect_status": "failed",
                "error": "region unavailable",
            },
            "workload_context": {
                "min_memory": 512,
            },
            "failure_stage": self.service.FAILURE_STAGE_BUILD,
            "failure_reason": "build failed",
            "failure_category": self.service.FAILURE_CATEGORY_COMPILE_FAILED,
            "log_collect_status": self.service.LOG_COLLECT_STATUS_NO_EVENT_ID,
            "failure_events": [],
            "failure_logs": [],
        }
        repo = FirstDeployRepoStub(payload)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           side_effect=RuntimeError("network down")) as mock_post:
            self.service._report_if_needed(repo.record, payload, async_report=False)

        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["payload_version"], 3)
        self.assertEqual(report_payload["deployment_context"]["deploy_attempt_id"], "attempt-1")
        self.assertEqual(report_payload["environment_context"]["collect_status"], "failed")
        self.assertEqual(report_payload["workload_context"]["min_memory"], 512)
        self.assertFalse(repo.payload.get("reported"))

    def test_report_payload_includes_deploy_attempt_routing_fields(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "payload_version": 3,
            "report_type": self.service.REPORT_TYPE_DEPLOY_ATTEMPT,
            "is_first_deploy": False,
            "status": self.service.STATUS_SUCCESS,
            "reported": False,
            "deployment_context": {
                "deploy_attempt_id": "attempt-1",
                "trigger": "manual_deploy",
            },
            "app_context": {},
            "environment_context": {},
            "workload_context": {},
        }

        report_payload = self.service._build_report_payload(payload)

        self.assertEqual(report_payload["report_type"], self.service.REPORT_TYPE_DEPLOY_ATTEMPT)
        self.assertFalse(report_payload["is_first_deploy"])
        self.assertTrue(report_payload["is_success"])
        self.assertNotIn("failure_logs", report_payload)

    def test_post_report_payload_logs_non_success_response(self):
        report_payload = {
            "eid": "eid-1",
            "enterprise_name": "",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "is_success": True,
            "report_type": self.service.REPORT_TYPE_DEPLOY_ATTEMPT,
            "is_first_deploy": False,
            "deployment_context": {"deploy_attempt_id": "attempt-1"},
        }

        with mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                        return_value=Obj(status_code=400, text="bad request")), \
                mock.patch("console.services.enterprise_first_deploy_service.time.sleep"), \
                mock.patch("console.services.enterprise_first_deploy_service.logger.warning") as mock_warning:
            result = self.service._post_report_payload(report_payload)

        self.assertFalse(result)
        self.assertEqual(mock_warning.call_count, 3)
        warning_args = mock_warning.call_args[0]
        self.assertIn("status=%s", warning_args[0])
        self.assertEqual(warning_args[1], 400)
        self.assertEqual(warning_args[2], "bad request")
        self.assertEqual(warning_args[3], self.service.REPORT_TYPE_DEPLOY_ATTEMPT)
        self.assertEqual(warning_args[6], "attempt-1")

    def test_report_payload_uses_stable_eid_when_enterprise_id_is_empty(self):
        payload = {
            "enterprise_id": "",
            "enterprise_name": "",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "payload_version": 3,
            "report_type": self.service.REPORT_TYPE_DEPLOY_ATTEMPT,
            "is_first_deploy": False,
            "status": self.service.STATUS_SUCCESS,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "deployment_context": {
                "deploy_attempt_id": "attempt-empty-eid-1",
                "trigger": "manual_deploy",
            },
            "app_context": {},
            "environment_context": {},
            "workload_context": {},
        }

        report_payload = self.service._build_report_payload(payload)

        self.assertEqual(len(report_payload["eid"]), 32)
        self.assertNotEqual(report_payload["eid"], "")
        self.assertEqual(report_payload["eid"], self.service._report_eid(payload))

    def test_sync_record_retries_build_failure_logs_before_reporting(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_SOURCE_CODE,
            "source_language": "Node.js",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STAGE_STATUS_PENDING,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-build-1"],
            "service_ids": ["service-1"],
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)
        empty_log_response = (Obj(status=200), {"list": []})
        ready_log_response = (Obj(status=200), {"list": [{"time": "2026-05-06 10:02:59", "message": "npm ERR! build failed"}]})

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "event-build-1",
                               "service_id": "service-1",
                               "opt_type": "build-service",
                               "status": "failure",
                               "final_status": "complete",
                               "message": "build failed",
                               "reason": "compile error",
                               "start_time": "2026-05-06 10:00:00",
                               "end_time": "2026-05-06 10:03:00",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                           side_effect=[empty_log_response, ready_log_response]) as mock_get_logs, \
                mock.patch("console.services.enterprise_first_deploy_service.time.sleep") as mock_sleep, \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        self.assertEqual(mock_get_logs.call_count, 2)
        mock_sleep.assert_called_once_with(self.service.BUILD_FAILURE_LOG_RETRY_INTERVAL)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_logs"][0]["lines"][0]["message"], "npm ERR! build failed")

    def test_compile_failure_uses_compile_log_wait_window(self):
        self.service.BUILD_FAILURE_LOG_WAIT_WINDOW = 10
        self.service.COMPILE_FAILURE_LOG_WAIT_WINDOW = 30
        self.service.BUILD_FAILURE_LOG_RETRY_INTERVAL = 5

        compile_attempts = self.service._failure_log_collect_attempts(
            self.service.FAILURE_STAGE_BUILD,
            self.service.FAILURE_CATEGORY_COMPILE_FAILED)
        image_push_attempts = self.service._failure_log_collect_attempts(
            self.service.FAILURE_STAGE_BUILD,
            self.service.FAILURE_CATEGORY_IMAGE_PUSH_FAILED)

        self.assertEqual(compile_attempts, 7)
        self.assertEqual(image_push_attempts, 3)

    def test_sync_record_reports_build_diagnostic_when_event_log_stays_empty(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_SOURCE_CODE,
            "source_language": "Node.js",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STAGE_STATUS_PENDING,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-build-1"],
            "service_ids": ["service-1"],
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "event-build-1",
                               "service_id": "service-1",
                               "opt_type": "build-service",
                               "status": "failure",
                               "final_status": "complete",
                               "message": "编译失败，请查看构建日志",
                               "reason": "",
                               "start_time": "2026-05-06 10:00:00",
                               "end_time": "2026-05-06 10:03:00",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                           return_value=(Obj(status=200), {"list": []})), \
                mock.patch("console.services.enterprise_first_deploy_service.time.sleep"), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_category"], "compile_failed")
        self.assertEqual(report_payload["log_collect_status"], "event_log_empty_after_retry")
        self.assertEqual(report_payload["failure_events"][0]["failure_category"], "compile_failed")
        self.assertEqual(report_payload["failure_logs"][0]["source"], "diagnostic_summary")
        self.assertIn("event_log_empty_after_retry", report_payload["failure_logs"][0]["lines"][0]["message"])

    def test_collect_failure_logs_accepts_return_success_bean_shape(self):
        event = {
            "event_id": "event-build-1",
            "opt_type": "build-service",
            "status": "failure",
            "message": "编译失败，请查看构建日志",
        }
        body = {"bean": [{"message": "dotnet restore failed: package NotFound"}]}

        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                        return_value=(Obj(status=200), body)):
            logs, status = self.service._collect_failure_logs_with_status(
                "demo-team",
                "demo-region",
                [event],
                self.service.FAILURE_STAGE_BUILD,
                self.service.FAILURE_CATEGORY_COMPILE_FAILED,
                "编译失败，请查看构建日志")

        self.assertEqual(status, self.service.LOG_COLLECT_STATUS_COLLECTED)
        self.assertEqual(logs[0]["source"], "event_log")
        self.assertEqual(logs[0]["lines"][0]["message"], "dotnet restore failed: package NotFound")

    def test_collect_failure_logs_accepts_region_dict_status_response(self):
        event = {
            "event_id": "event-build-1",
            "opt_type": "build-service",
            "status": "failure",
            "message": "编译失败，请查看构建日志",
        }

        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                        return_value=({"status": 200}, {"list": [{
                            "message": "main.go:21:12: pattern all:frontend/dist: no matching files found",
                        }]})):
            logs, status = self.service._collect_failure_logs_with_status(
                "demo-team",
                "demo-region",
                [event],
                self.service.FAILURE_STAGE_BUILD,
                self.service.FAILURE_CATEGORY_COMPILE_FAILED,
                "编译失败，请查看构建日志")

        self.assertEqual(status, self.service.LOG_COLLECT_STATUS_COLLECTED)
        self.assertEqual(logs[0]["source"], "event_log")
        self.assertIn("all:frontend/dist", logs[0]["lines"][0]["message"])

    def test_collect_failure_logs_accepts_region_addict_status_response(self):
        event = {
            "event_id": "event-build-1",
            "opt_type": "build-service",
            "status": "failure",
            "message": "编译失败，请查看构建日志",
        }

        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                        return_value=(Dict({"status": 200}), {"list": [{
                            "message": "failed to execute 'go build': exit status 1",
                        }]})):
            logs, status = self.service._collect_failure_logs_with_status(
                "demo-team",
                "demo-region",
                [event],
                self.service.FAILURE_STAGE_BUILD,
                self.service.FAILURE_CATEGORY_COMPILE_FAILED,
                "编译失败，请查看构建日志")

        self.assertEqual(status, self.service.LOG_COLLECT_STATUS_COLLECTED)
        self.assertEqual(logs[0]["source"], "event_log")
        self.assertIn("go build", logs[0]["lines"][0]["message"])

    def test_collect_failure_logs_tries_bound_build_event_when_failure_event_log_is_empty(self):
        self.service.COMPILE_FAILURE_LOG_WAIT_WINDOW = 0
        failed_event = {
            "event_id": "failure-summary-event",
            "opt_type": "build-service",
            "status": "failure",
            "message": "编译失败，请查看构建日志",
        }
        payload = {
            "build_event_id": "real-build-event",
            "event_ids": ["real-build-event", "failure-summary-event"],
        }

        def fake_get_events_log(_tenant_name, _region_name, event_id):
            if event_id == "real-build-event":
                return Obj(status=200), {"list": [{
                    "time": "2026-06-23T23:12:54+08:00",
                    "message": "main.go:21:12: pattern all:frontend/dist: no matching files found",
                }]}
            return Obj(status=200), {"list": []}

        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                        side_effect=fake_get_events_log), \
                mock.patch("console.services.enterprise_first_deploy_service.time.sleep"):
            logs, status = self.service._collect_failure_logs_with_status(
                "demo-team",
                "demo-region",
                [failed_event],
                self.service.FAILURE_STAGE_BUILD,
                self.service.FAILURE_CATEGORY_COMPILE_FAILED,
                "编译失败，请查看构建日志",
                payload)

        self.assertEqual(status, self.service.LOG_COLLECT_STATUS_COLLECTED)
        self.assertEqual(logs[0]["event_id"], "real-build-event")
        self.assertEqual(logs[0]["source"], "event_log")
        self.assertIn("all:frontend/dist", logs[0]["lines"][0]["message"])

    def test_collect_failure_logs_reports_service_event_log_fallback_failure(self):
        event = {
            "event_id": "event-build-1",
            "opt_type": "build-service",
            "status": "failure",
            "message": "编译失败，请查看构建日志",
        }
        payload = {
            "enterprise_id": "eid-1",
            "service_alias": "grbuild1",
            "deployment_context": {
                "service_alias": "grbuild1",
            },
        }

        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                        side_effect=RuntimeError("event log api down")), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_event_log",
                           return_value=(Obj(status=500), {"msg": "event store unavailable"})), \
                mock.patch("console.services.enterprise_first_deploy_service.time.sleep"):
            logs, status = self.service._collect_failure_logs_with_status(
                "demo-team",
                "demo-region",
                [event],
                self.service.FAILURE_STAGE_BUILD,
                self.service.FAILURE_CATEGORY_COMPILE_FAILED,
                "编译失败，请查看构建日志",
                payload)

        self.assertEqual(status, self.service.LOG_COLLECT_STATUS_API_ERROR)
        self.assertEqual(logs[0]["source"], "diagnostic_summary")
        self.assertIn("event_log_api_error", logs[0]["lines"][0]["message"])
        self.assertIn("service_event_log_status=500", logs[0]["lines"][0]["message"])
        self.assertIn("service_alias=grbuild1", logs[0]["lines"][0]["message"])
        self.assertIn("event_id=event-build-1", logs[0]["lines"][0]["message"])

    def test_collect_failure_logs_uses_service_event_log_info_level_fallback(self):
        event = {
            "event_id": "event-build-1",
            "opt_type": "build-service",
            "status": "failure",
            "message": "编译失败，请查看构建日志",
        }
        payload = {
            "enterprise_id": "eid-1",
            "service_alias": "grbuild1",
            "deployment_context": {
                "service_alias": "grbuild1",
            },
        }

        def fake_get_event_log(_region_name, _tenant_name, _service_alias, body):
            if body.get("level") == "debug":
                return Obj(status=200), {"list": []}
            if body.get("level") == "info":
                return Obj(status=200), {"list": [{"message": "go: module example.com/missing not found"}]}
            return Obj(status=200), {"list": []}

        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                        return_value=(Obj(status=200), {"list": []})), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_event_log",
                           side_effect=fake_get_event_log), \
                mock.patch("console.services.enterprise_first_deploy_service.time.sleep"):
            logs, status = self.service._collect_failure_logs_with_status(
                "demo-team",
                "demo-region",
                [event],
                self.service.FAILURE_STAGE_BUILD,
                self.service.FAILURE_CATEGORY_COMPILE_FAILED,
                "编译失败，请查看构建日志",
                payload)

        self.assertEqual(status, self.service.LOG_COLLECT_STATUS_COLLECTED)
        self.assertEqual(logs[0]["source"], "service_event_log")
        self.assertIn("go: module example.com/missing not found", logs[0]["lines"][0]["message"])

    def test_source_compile_failure_collects_full_build_log_window(self):
        event = {
            "event_id": "event-build-1",
            "opt_type": "build-service",
            "status": "failure",
            "message": "编译失败，请查看构建日志",
        }
        body = {"list": [{"message": "line-{}".format(index)} for index in range(350)]}

        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                        return_value=(Obj(status=200), body)):
            logs, status = self.service._collect_failure_logs_with_status(
                "demo-team",
                "demo-region",
                [event],
                self.service.FAILURE_STAGE_BUILD,
                self.service.FAILURE_CATEGORY_COMPILE_FAILED,
                "编译失败，请查看构建日志")

        self.assertEqual(status, self.service.LOG_COLLECT_STATUS_COLLECTED)
        self.assertEqual(len(logs[0]["lines"]), 350)
        self.assertEqual(logs[0]["lines"][0]["message"], "line-0")

    def test_report_source_check_failure_sends_pre_deploy_diagnostic(self):
        report_response = Obj(status_code=200)
        repo = FirstDeployRepoStub({})
        repo.record = Obj(key="record-key")

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.TenantEnterprise.objects.filter") as mock_filter, \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            mock_filter.return_value.first.return_value = Obj(enterprise_alias="demo-enterprise")
            self.service.report_source_check_failure(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                reason="获取代码超时 请确认源码仓库能否正常访问",
                service=Obj(
                    service_id="svc-1",
                    service_alias="grsource",
                    service_cname="源码组件",
                    service_source="source_code",
                    language="",
                    arch="amd64",
                    min_memory=512,
                    min_cpu=100,
                    min_node=1,
                    total_memory=128,
                ),
                app_context={"app_id": 12, "component_count": 1},
                source_context={
                    "git_url": "https://git.example.com/demo.git",
                    "code_version": "master",
                    "server_type": "git",
                    "check_uuid": "check-1",
                })

        report_payload = mock_post.call_args[1]["json"]
        self.assertFalse(report_payload["is_success"])
        self.assertEqual(report_payload["deploy_type"], "source_code")
        self.assertEqual(report_payload["failure_stage"], "source_check")
        self.assertEqual(report_payload["failure_category"], "source_fetch_timeout")
        self.assertEqual(report_payload["log_collect_status"], "provided")
        self.assertEqual(report_payload["failure_events"][0]["opt_type"], "source-check")
        self.assertEqual(report_payload["deployment_context"]["deploy_attempt_id"], "check-1")
        self.assertEqual(report_payload["deployment_context"]["trigger"], "source_check")
        self.assertEqual(report_payload["app_context"]["source_context"]["server_type"], "git")
        self.assertIn("repo_host=git.example.com", report_payload["failure_logs"][0]["lines"][0]["message"])
        self.assertIn("component_alias=grsource", report_payload["failure_logs"][0]["lines"][0]["message"])
        self.assertEqual(repo.payload["status"], self.service.STATUS_FAILURE)
        self.assertTrue(repo.payload["reported"])

    def test_report_source_check_failure_skips_after_first_result(self):
        repo = FirstDeployRepoStub({
            "enterprise_id": "eid-1",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "status": self.service.STATUS_SUCCESS,
            "reported": True,
        })

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch.object(self.service, "_start_report_thread") as mock_start_report, \
                mock.patch.object(self.service, "_post_report_payload") as mock_post_report:
            self.service.report_source_check_failure(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                reason="获取代码超时",
                source_context={"git_url": "https://git.example.com/demo.git", "check_uuid": "check-1"},
                async_report=True)

        self.assertEqual(len(repo.created_payloads), 0)
        mock_start_report.assert_not_called()
        mock_post_report.assert_not_called()

    def test_report_source_check_failure_can_send_in_background(self):
        self.service.report_async = True
        repo = FirstDeployRepoStub({})
        repo.record = Obj(key="record-key")

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.TenantEnterprise.objects.filter") as mock_filter, \
                mock.patch.object(self.service, "_start_report_thread") as mock_start_report, \
                mock.patch.object(self.service, "_post_report_payload") as mock_post_report:
            mock_filter.return_value.first.return_value = Obj(enterprise_alias="demo-enterprise")
            with mock.patch.object(repo, "get_by_enterprise_id", return_value=None):
                self.service.report_source_check_failure(
                    enterprise_id="eid-1",
                    tenant_name="demo-team",
                    region_name="demo-region",
                    reason="获取代码超时 请确认源码仓库能否正常访问",
                    service=Obj(
                        service_id="svc-1",
                        service_alias="grsource",
                        service_cname="源码组件",
                        service_source="source_code"),
                    source_context={"git_url": "https://git.example.com/demo.git", "check_uuid": "check-1"},
                    async_report=True)

        mock_start_report.assert_called_once_with("record-key")
        mock_post_report.assert_not_called()
        self.assertEqual(repo.payload["failure_stage"], "source_check")
        self.assertEqual(repo.payload["deployment_context"]["deploy_attempt_id"], "check-1")

    def test_safe_report_source_check_failure_defaults_to_background_report(self):
        with mock.patch.object(self.service, "report_source_check_failure") as mock_report:
            self.service.safe_report_source_check_failure(
                enterprise_id="eid-1",
                tenant_name="demo-team",
                region_name="demo-region",
                reason="获取代码超时")

        self.assertTrue(mock_report.call_args[1]["async_report"])

    def test_source_check_context_redacts_repo_credentials(self):
        context = self.service._sanitize_source_context(
            "eid-1",
            {
                "git_url": "https://user:secret@git.example.com/org/demo.git",
                "code_version": "master",
                "server_type": "git",
                "check_uuid": "check-1",
            })

        self.assertEqual(context["repo_host"], "git.example.com")
        self.assertIn("repo_url_hash", context)
        self.assertNotIn("secret", str(context))
        self.assertNotIn("user:secret", str(context))

    def test_sync_record_reports_build_image_pull_event_details(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_SOURCE_CODE,
            "source_language": "Dockerfile",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STAGE_STATUS_PENDING,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-build-1"],
            "service_ids": ["service-1"],
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "event-build-1",
                               "service_id": "service-1",
                               "opt_type": "build-service",
                               "status": "failure",
                               "final_status": "complete",
                               "message": "拉取镜像失败，请排查镜像是否可以访问: goodrain.me/demo:v1",
                               "reason": "x509: certificate signed by unknown authority",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                           return_value=(Obj(status=200), {"list": []})), \
                mock.patch("console.services.enterprise_first_deploy_service.time.sleep"), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_stage"], self.service.FAILURE_STAGE_BUILD)
        self.assertEqual(report_payload["failure_category"], "image_pull_failed")
        self.assertIn("goodrain.me/demo:v1", report_payload["failure_events"][0]["message"])
        self.assertIn("x509", report_payload["failure_events"][0]["reason"])
        self.assertIn("x509", report_payload["failure_logs"][0]["lines"][0]["message"])

    def test_sync_record_reports_build_image_push_failure(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_APP_MARKET,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STAGE_STATUS_PENDING,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-build-1"],
            "service_ids": ["service-1"],
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "event-build-1",
                               "service_id": "service-1",
                               "opt_type": "build-service",
                               "status": "failure",
                               "final_status": "complete",
                               "message": "推送镜像至镜像仓库失败",
                               "reason": "denied: requested access to the resource is denied",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                           return_value=(Obj(status=200), {"list": []})), \
                mock.patch("console.services.enterprise_first_deploy_service.time.sleep"), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_stage"], self.service.FAILURE_STAGE_BUILD)
        self.assertEqual(report_payload["failure_category"], "image_push_failed")
        self.assertIn("denied", report_payload["failure_logs"][0]["lines"][0]["message"])

    def test_sync_record_reports_version_info_failure_reason(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_APP_MARKET,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STAGE_STATUS_PENDING,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-build-1"],
            "service_ids": ["service-1"],
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "event-build-1",
                               "service_id": "service-1",
                               "opt_type": "create-app-version",
                               "status": "failure",
                               "final_status": "complete",
                               "message": "应用版本信息异常: helm render failed",
                               "reason": "missing values.yaml",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                           return_value=(Obj(status=200), {"list": []})), \
                mock.patch("console.services.enterprise_first_deploy_service.time.sleep"), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_category"], "version_info_failed")
        self.assertEqual(report_payload["failure_reason"], "应用版本信息异常: helm render failed")
        self.assertIn("missing values.yaml", report_payload["failure_events"][0]["reason"])

    def test_sync_record_reports_no_event_id_diagnostic_for_build_failure(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_APP_MARKET,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STAGE_STATUS_PENDING,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-build-1"],
            "service_ids": ["service-1"],
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "",
                               "service_id": "service-1",
                               "opt_type": "",
                               "status": "failure",
                               "final_status": "complete",
                               "message": "",
                               "reason": "",
                               "start_time": "2026-05-06 10:00:00",
                               "end_time": "2026-05-06 10:03:00",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log") as mock_get_logs, \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        self.assertFalse(mock_get_logs.called)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_category"], "unknown")
        self.assertEqual(report_payload["log_collect_status"], "no_event_id")
        self.assertEqual(report_payload["failure_reason"], "build failure: no failure reason reported")
        self.assertEqual(report_payload["failure_logs"][0]["source"], "diagnostic_summary")
        self.assertIn("build failure: no failure reason reported", report_payload["failure_logs"][0]["lines"][0]["message"])
        self.assertIn("no_event_id", report_payload["failure_logs"][0]["lines"][0]["message"])

    def test_redact_log_message_masks_quoted_and_bare_secrets(self):
        message = 'PASSWORD="plain text" token=abc123 https://user:pass@example.com'

        redacted = self.service._redact_log_message(message)

        self.assertEqual(redacted, 'PASSWORD="<redacted>" token=<redacted> https://<redacted>@example.com')

    def test_sync_record_reports_runtime_failure_without_build_logs(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS,
            "build_started_at": "2026-05-06 10:00:00",
            "build_finished_at": "2026-05-06 10:03:00",
            "build_event_id": "deploy-event-1",
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["deploy-event-1"],
            "service_ids": ["service-1"],
            "runtime_started_at": "2026-05-06 10:03:00",
            "runtime_watch_started_at": "2026-05-06 10:03:00",
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "deploy-event-1",
                               "service_id": "service-1",
                               "opt_type": "start-service",
                               "status": "success",
                               "final_status": "complete",
                               "message": "deploy success",
                               "reason": "",
                               "start_time": "2026-05-06 10:00:00",
                               "end_time": "2026-05-06 10:03:00",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_target_events_list",
                           return_value=(Obj(status=200), {"list": [{
                               "event_id": "event-runtime-1",
                               "service_id": "service-1",
                               "target": "pod",
                               "target_id": "pod-1",
                               "opt_type": "ContainerExitError",
                               "status": "failure",
                               "final_status": "complete",
                               "message": "start service failed",
                               "reason": "pod schedule failed",
                               "start_time": "2026-05-06T10:03:05+08:00",
                               "end_time": "2026-05-06T10:03:06+08:00",
                               "create_time": "2026-05-06T10:03:05+08:00",
                           }]})), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                           return_value=(Obj(status=200), {"list": []})) as mock_get_logs, \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_stage"], self.service.FAILURE_STAGE_RUNTIME)
        self.assertEqual(report_payload["failure_reason"], "start service failed")
        self.assertEqual(report_payload["failure_events"][0]["opt_type"], "ContainerExitError")
        self.assertEqual(report_payload["log_collect_status"], "event_log_empty_after_retry")
        self.assertEqual(report_payload["failure_logs"][0]["source"], "diagnostic_summary")
        self.assertIn("event-runtime-1", report_payload["failure_logs"][0]["lines"][0]["message"])
        self.assertTrue(mock_get_logs.called)

    def test_mark_failure_reports_explicit_reason_without_events(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_APP_MARKET,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STAGE_STATUS_PENDING,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": [],
            "service_ids": ["service-1"],
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)
        tracker = {"enterprise_id": "eid-1"}

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            self.service.mark_failure(
                tracker,
                reason="install request failed",
                failure_stage=self.service.FAILURE_STAGE_UNKNOWN)

        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_stage"], self.service.FAILURE_STAGE_BUILD)
        self.assertEqual(report_payload["failure_reason"], "install request failed")
        self.assertEqual(report_payload["failure_events"], [])
        self.assertEqual(report_payload["failure_category"], "unknown")
        self.assertEqual(report_payload["log_collect_status"], "no_event_id")
        self.assertEqual(report_payload["failure_logs"][0]["source"], "diagnostic_summary")

    def test_sync_record_enters_runtime_observe_window_after_deploy_success(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STAGE_STATUS_PENDING,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["deploy-event-1"],
        }
        repo = FirstDeployRepoStub(payload)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "deploy-event-1",
                               "service_id": "service-1",
                               "opt_type": "start-service",
                               "status": "success",
                               "final_status": "complete",
                               "message": "deploy success",
                               "reason": "",
                               "start_time": "2026-05-06 10:00:00",
                               "end_time": "2026-05-06 10:03:00",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_target_events_list",
                           return_value=(Obj(status=200), {"list": []})), \
                mock.patch.object(self.service, "_now", return_value="2026-05-06 10:03:00"), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post") as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertIsNone(status)
        self.assertEqual(repo.payload["runtime_watch_started_at"], "2026-05-06 10:03:00")
        self.assertEqual(repo.payload["service_ids"], ["service-1"])
        self.assertEqual(repo.payload["build_status"], self.service.STATUS_SUCCESS)
        self.assertFalse(mock_post.called)

    def test_sync_record_reports_success_events_after_runtime_success(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STAGE_STATUS_PENDING,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["deploy-event-1"],
        }
        repo = FirstDeployRepoStub(payload)
        event_body = {"list": [{
            "event_id": "deploy-event-1",
            "service_id": "service-1",
            "opt_type": "start-service",
            "status": "success",
            "final_status": "complete",
            "message": "deploy success",
            "reason": "",
            "start_time": "2026-05-06 10:00:00",
            "end_time": "2026-05-06 10:03:00",
        }]}

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value=event_body), \
                mock.patch.object(self.service, "_inspect_runtime_status", return_value=self.service.STATUS_SUCCESS), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=Obj(status_code=200)) as mock_post:
            self.assertIsNone(self.service._sync_record(repo.record, payload, "demo-team", "demo-region"))
            status = self.service._sync_record(repo.record, repo.payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_SUCCESS)
        report_payload = mock_post.call_args[1]["json"]
        self.assertTrue(report_payload["is_success"])
        self.assertEqual(report_payload["success_events"][0]["event_id"], "deploy-event-1")
        self.assertEqual(report_payload["success_events"][0]["service_id"], "service-1")
        self.assertEqual(report_payload["success_events"][0]["opt_type"], "start-service")
        self.assertNotIn("failure_events", report_payload)

    def test_sync_record_reports_runtime_failure_after_deploy_event_success(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS,
            "build_started_at": "2026-05-06 10:00:00",
            "build_finished_at": "2026-05-06 10:03:00",
            "build_event_id": "deploy-event-1",
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["deploy-event-1"],
            "service_ids": ["service-1"],
            "runtime_started_at": "2026-05-06 10:03:00",
            "runtime_watch_started_at": "2026-05-06 10:03:00",
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "deploy-event-1",
                               "service_id": "service-1",
                               "opt_type": "start-service",
                               "status": "success",
                               "final_status": "complete",
                               "message": "deploy success",
                               "reason": "",
                               "start_time": "2026-05-06 10:00:00",
                               "end_time": "2026-05-06 10:03:00",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_target_events_list",
                           return_value=(Obj(status=200), {"list": [{
                               "event_id": "runtime-event-1",
                               "service_id": "service-1",
                               "target": "pod",
                               "target_id": "pod-1",
                               "opt_type": "ContainerExitError",
                               "status": "failure",
                               "final_status": "complete",
                               "message": "container startup failed",
                               "reason": "exit code 1",
                               "start_time": "2026-05-06T10:03:05+08:00",
                               "end_time": "2026-05-06T10:03:06+08:00",
                               "create_time": "2026-05-06T10:03:05+08:00",
                           }]})), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                           return_value=(Obj(status=200), {"list": [{
                               "time": "2026-05-06 10:03:05",
                               "message": "runtime stack trace line",
                           }]})), \
                mock.patch.object(self.service, "_now", return_value="2026-05-06 10:03:10"), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_stage"], self.service.FAILURE_STAGE_RUNTIME)
        self.assertEqual(report_payload["failure_events"][0]["event_id"], "runtime-event-1")
        self.assertEqual(report_payload["failure_logs"][0]["event_id"], "runtime-event-1")
        self.assertEqual(report_payload["failure_logs"][0]["lines"][0]["message"], "runtime stack trace line")

    def test_deploy_attempt_runtime_failure_report_keeps_logs(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "payload_version": 3,
            "report_type": self.service.REPORT_TYPE_DEPLOY_ATTEMPT,
            "is_first_deploy": False,
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS,
            "build_event_id": "deploy-event-1",
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["deploy-event-1"],
            "service_ids": ["service-1"],
            "runtime_watch_started_at": "2026-05-06 10:03:00",
        }
        repo = FirstDeployRepoStub(payload)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "deploy-event-1",
                               "service_id": "service-1",
                               "opt_type": "start-service",
                               "status": "success",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_target_events_list",
                           return_value=(Obj(status=200), {"list": [{
                               "event_id": "runtime-event-1",
                               "service_id": "service-1",
                               "target": "pod",
                               "opt_type": "ContainerExitError",
                               "status": "failure",
                               "message": "container failed",
                               "create_time": "2026-05-06T10:03:05+08:00",
                           }]})), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_events_log",
                           return_value=(Obj(status=200), {"list": [{
                               "message": "runtime log line",
                           }]})), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=Obj(status_code=200)) as mock_post:
            self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["report_type"], self.service.REPORT_TYPE_DEPLOY_ATTEMPT)
        self.assertFalse(report_payload["is_first_deploy"])
        self.assertEqual(report_payload["failure_logs"][0]["lines"][0]["message"], "runtime log line")

    def test_sync_record_reports_runtime_failure_from_pod_events(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS,
            "build_started_at": "2026-05-06 10:00:00",
            "build_finished_at": "2026-05-06 10:03:00",
            "build_event_id": "deploy-event-1",
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["deploy-event-1"],
            "service_ids": ["service-1"],
            "service_alias": "demo-service",
            "runtime_started_at": "2026-05-06 10:03:00",
            "runtime_watch_started_at": "2026-05-06 10:03:00",
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "deploy-event-1",
                               "service_id": "service-1",
                               "opt_type": "start-service",
                               "status": "success",
                               "final_status": "complete",
                               "message": "deploy success",
                               "reason": "",
                               "start_time": "2026-05-06 10:00:00",
                               "end_time": "2026-05-06 10:03:00",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                           return_value={"bean": {"new_pods": [{
                               "pod_name": "pod-1",
                               "pod_status": "INITIATING",
                               "container": [{"container_name": "main"}],
                           }], "old_pods": []}}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           return_value={"bean": {
                               "name": "pod-1",
                               "status": {
                                   "type_str": "ABNORMAL",
                                   "reason": "ContainersNotReady",
                                   "message": "Failed to pull image",
                               },
                               "init_containers": [{
                                   "image": "goodrain.me/default-demo:v1",
                                   "state": "Waiting",
                                   "reason": "ImagePullBackOff",
                               }],
                               "containers": [{
                                   "image": "goodrain.me/default-demo:v1",
                                   "state": "Waiting",
                                   "reason": "ErrImagePull",
                               }],
                               "events": [{
                                   "type": "Warning",
                                   "reason": "Failed",
                                   "message": "lookup goodrain.me on 100.96.0.3:53: no such host",
                               }],
                           }}), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_stage"], self.service.FAILURE_STAGE_RUNTIME)
        self.assertEqual(report_payload["failure_events"][0]["opt_type"], "ImagePullBackOff")
        self.assertIn("goodrain.me", report_payload["failure_logs"][0]["lines"][0]["message"])

    def test_sync_record_reports_runtime_pod_failed_event_lines_when_status_is_generic(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_APP_MARKET,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS,
            "build_started_at": "2026-05-06 10:00:00",
            "build_finished_at": "2026-05-06 10:03:00",
            "build_event_id": "deploy-event-1",
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["deploy-event-1"],
            "service_ids": ["service-1"],
            "service_alias": "demo-service",
            "runtime_started_at": "2026-05-06 10:03:00",
            "runtime_watch_started_at": "2026-05-06 10:03:00",
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "deploy-event-1",
                               "service_id": "service-1",
                               "opt_type": "start-service",
                               "status": "success",
                               "final_status": "complete",
                               "message": "deploy success",
                               "reason": "",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                           return_value={"bean": {"new_pods": [{
                               "pod_name": "pod-1",
                               "pod_status": "FAILED",
                           }], "old_pods": []}}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           return_value={"bean": {
                               "name": "pod-1",
                               "status": {"type_str": "FAILED", "reason": "PodFailed", "message": "容器启动失败，请查看日志"},
                               "events": [
                                   {"reason": "Started", "message": "Started container app", "age": "2s ago"},
                                   {"reason": "Killing", "message": "Stopping container app", "age": "1s ago"},
                               ],
                               "containers": [{
                                   "container_name": "app",
                                   "image": "goodrain.me/default-demo:v1",
                                   "state": "Terminated",
                                   "reason": "Error",
                                   "exit_code": 1,
                                   "message": "process exited with status 1",
                               }],
                               "init_containers": [],
                           }}), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        lines = mock_post.call_args[1]["json"]["failure_logs"][0]["lines"]
        messages = [line["message"] for line in lines]
        self.assertTrue(any("Started container app" in message for message in messages))
        self.assertTrue(any("Stopping container app" in message for message in messages))
        self.assertTrue(any("image=goodrain.me/default-demo:v1" in message for message in messages))
        self.assertTrue(any("exit_code=1" in message for message in messages))

    def test_sync_record_marks_runtime_timeout_when_pod_never_reaches_running(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS,
            "build_started_at": "2026-05-06 10:00:00",
            "build_finished_at": "2026-05-06 10:03:00",
            "build_event_id": "deploy-event-1",
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["deploy-event-1"],
            "service_ids": ["service-1"],
            "service_alias": "demo-service",
            "runtime_started_at": "2026-05-06 10:03:00",
            "runtime_watch_started_at": "2026-05-06 10:03:00",
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "deploy-event-1",
                               "service_id": "service-1",
                               "opt_type": "start-service",
                               "status": "success",
                               "final_status": "complete",
                               "message": "deploy success",
                               "reason": "",
                               "start_time": "2026-05-06 10:00:00",
                               "end_time": "2026-05-06 10:03:00",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                           return_value={"bean": {"new_pods": [{
                               "pod_name": "pod-1",
                               "pod_status": "INITIATING",
                               "container": [{"container_name": "main"}],
                           }], "old_pods": []}}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           return_value={"bean": {
                               "name": "pod-1",
                               "status": {
                                   "type_str": "INITIATING",
                                   "reason": "PodInitializing",
                                   "message": "pod still initializing",
                               },
                               "events": [],
                           }}), \
                mock.patch.object(self.service, "_now", return_value="2026-05-06 10:06:05"), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_reason"], "pod still initializing")
        self.assertNotEqual(report_payload["failure_logs"], [])

    def test_sync_record_includes_pod_events_in_runtime_timeout_failure(self):
        """Non-readiness pod timeout with events includes pod events in failure logs."""
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_SOURCE_CODE,
            "source_language": "Java-maven",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS,
            "build_started_at": "2026-05-06 10:00:00",
            "build_finished_at": "2026-05-06 10:03:00",
            "build_event_id": "deploy-event-1",
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["deploy-event-1"],
            "service_ids": ["service-1"],
            "service_alias": "demo-service",
            "runtime_started_at": "2026-05-06 10:03:00",
            "runtime_watch_started_at": "2026-05-06 10:03:00",
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "deploy-event-1",
                               "service_id": "service-1",
                               "opt_type": "start-service",
                               "status": "success",
                               "final_status": "complete",
                               "message": "deploy success",
                               "reason": "",
                               "start_time": "2026-05-06 10:00:00",
                               "end_time": "2026-05-06 10:03:00",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                           return_value={"bean": {"new_pods": [{
                               "pod_name": "pod-1",
                               "pod_status": "INITIATING",
                           }], "old_pods": []}}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           return_value={"bean": {
                               "name": "pod-1",
                               "status": {
                                   "type_str": "INITIATING",
                                   "reason": "PodInitializing",
                                   "message": "pod still initializing",
                               },
                               "events": [{
                                   "type": "Warning",
                                   "reason": "BackOff",
                                   "message": "Back-off restarting failed container app",
                                   "age": "5s",
                               }],
                           }}), \
                mock.patch.object(self.service, "_now", return_value="2026-05-06 10:06:05"), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertNotEqual(report_payload["failure_logs"], [])
        self.assertIn("Back-off", report_payload["failure_logs"][0]["lines"][0]["message"])

    def test_sync_record_checks_runtime_even_when_build_event_query_returns_empty(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS,
            "build_started_at": "2026-05-06 10:00:00",
            "build_finished_at": "2026-05-06 10:03:00",
            "build_event_id": "deploy-event-1",
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["deploy-event-1"],
            "service_ids": ["service-1"],
            "service_alias": "demo-service",
            "runtime_started_at": "2026-05-06 10:03:00",
            "runtime_watch_started_at": "2026-05-06 10:03:00",
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": []}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                           return_value={"bean": {"new_pods": [{
                               "pod_name": "pod-1",
                               "pod_status": "INITIATING",
                               "container": [{"container_name": "main"}],
                           }], "old_pods": []}}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           return_value={"bean": {
                               "name": "pod-1",
                               "status": {
                                   "type_str": "ABNORMAL",
                                   "reason": "ContainersNotReady",
                                   "message": "Failed to pull image",
                               },
                               "events": [{
                                   "type": "Warning",
                                   "reason": "Failed",
                                   "message": "lookup goodrain.me on 100.96.0.3:53: no such host",
                               }],
                           }}), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        self.assertIn("goodrain.me", mock_post.call_args[1]["json"]["failure_logs"][0]["lines"][0]["message"])

    def test_poll_until_finished_continues_after_single_runtime_exception(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "reported": False,
            "event_ids": ["deploy-event-1"],
        }
        repo = FirstDeployRepoStub(payload)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch.object(self.service, "_sync_record",
                                  side_effect=[RuntimeError("boom"), self.service.STATUS_SUCCESS]) as mock_sync, \
                mock.patch("console.services.enterprise_first_deploy_service.close_old_connections") as mock_close_old, \
                mock.patch("console.services.enterprise_first_deploy_service.connections.close_all") as mock_close_all:
            self.service.POLL_INTERVAL = 0
            self.service.POLL_TIMEOUT = 1
            self.service._poll_until_finished("record-key", "demo-team", "demo-region")

        self.assertEqual(mock_sync.call_count, 2)
        self.assertGreaterEqual(mock_close_old.call_count, 2)
        self.assertGreaterEqual(mock_close_all.call_count, 2)

    def test_resume_pending_trackers_restarts_runtime_polling(self):
        payload = {
            "enterprise_id": "eid-1",
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "status": self.service.STATUS_PENDING,
            "event_ids": ["deploy-event-1"],
            "runtime_watch_started_at": "2026-05-06 10:03:00",
        }
        repo = FirstDeployRepoStub(payload)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch.object(self.service, "_start_sync_thread") as mock_start_sync_thread:
            self.service._resume_pending_trackers_once()

        mock_start_sync_thread.assert_called_once_with("record-key", "demo-team", "demo-region")

    def test_resume_pending_trackers_reports_finished_unreported_attempt(self):
        repo = FirstDeployRepoStub({
            "enterprise_id": "eid-1",
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "status": self.service.STATUS_SUCCESS,
            "reported": True,
        })
        repo.attempt_payload = {
            "enterprise_id": "eid-1",
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "deploy_type": self.service.DEPLOY_TYPE_IMAGE,
            "report_type": self.service.REPORT_TYPE_DEPLOY_ATTEMPT,
            "status": self.service.STATUS_FAILURE,
            "reported": False,
            "deployment_context": {"deploy_attempt_id": "attempt-1"},
        }

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch.object(self.service, "_report_if_needed") as mock_report, \
                mock.patch.object(self.service, "_start_sync_thread") as mock_start_sync_thread:
            self.service._resume_pending_trackers_once()

        mock_report.assert_called_once()
        report_args, report_kwargs = mock_report.call_args
        self.assertEqual(report_args[0], repo.attempt_record)
        self.assertEqual(report_args[1]["report_type"], self.service.REPORT_TYPE_DEPLOY_ATTEMPT)
        self.assertTrue(report_kwargs["async_report"])
        self.assertEqual(report_kwargs["key"], repo.attempt_record.key)
        mock_start_sync_thread.assert_not_called()

    def test_readiness_probe_failure_within_observe_window_does_not_immediately_fail(self):
        """ContainersNotReady during observe window should not trigger immediate FAILURE."""
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_APP_MARKET,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS,
            "build_started_at": "2026-05-07 18:18:07",
            "build_finished_at": "2026-05-07 18:18:10",
            "build_event_id": "event-1",
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-1"],
            "service_ids": ["service-1"],
            "service_alias": "demo-service",
            "service_aliases": [],
            "runtime_started_at": "2026-05-07 18:18:10",
            "runtime_watch_started_at": "2026-05-07 18:18:10",
        }
        repo = FirstDeployRepoStub(payload)

        # _now returns a time still within the 30s observe window
        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{"event_id": "event-1", "status": "success",
                                                   "opt_type": "start-service", "service_id": "service-1",
                                                   "final_status": "complete", "message": "", "reason": "",
                                                   "start_time": "2026-05-07 18:18:07",
                                                   "end_time": "2026-05-07 18:18:10"}]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                           return_value={
                               "bean": {
                                   "new_pods": [{"pod_name": "pod-1", "pod_status": "UNHEALTHY"}],
                                   "old_pods": [],
                               }
                           }), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           return_value={"bean": {
                               "name": "pod-1",
                               "status": {"type_str": "UNHEALTHY", "reason": "ContainersNotReady",
                                          "message": "就绪检查失败，请查看日志或调整健康检查配置"},
                               "events": [{"message": "Readiness probe failed: connection refused", "age": "3s ago"}],
                               "containers": [],
                               "init_containers": [],
                           }}), \
                mock.patch.object(self.service, "_now", return_value="2026-05-07 18:18:17"):
            # Only 7 seconds elapsed — within the 30s observe window
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        # Should NOT immediately fail; container is still initializing
        self.assertIsNone(status)

    def test_readiness_probe_failure_after_first_window_waits_for_final_window(self):
        """ContainersNotReady after first observe window should keep polling until final window."""
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_APP_MARKET,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS,
            "build_started_at": "2026-05-07 18:18:07",
            "build_finished_at": "2026-05-07 18:18:10",
            "build_event_id": "event-1",
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-1"],
            "service_ids": ["service-1"],
            "service_alias": "demo-service",
            "service_aliases": [],
            "runtime_started_at": "2026-05-07 18:18:10",
            "runtime_watch_started_at": "2026-05-07 18:18:10",
            "runtime_failure_reason": "就绪检查失败，请查看日志或调整健康检查配置",
            "runtime_failure_logs": [{"stage": "runtime", "event_id": "pod-1", "source": "pod_event",
                                      "truncated": False, "lines": [{"time": "3s ago", "message": "Readiness probe failed"}]}],
        }
        repo = FirstDeployRepoStub(payload)
        report_response = mock.Mock(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{"event_id": "event-1", "status": "success",
                                                   "opt_type": "start-service", "service_id": "service-1",
                                                   "final_status": "complete", "message": "", "reason": "",
                                                   "start_time": "2026-05-07 18:18:07",
                                                   "end_time": "2026-05-07 18:18:10"}]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                           return_value={
                               "bean": {
                                   "new_pods": [{"pod_name": "pod-1", "pod_status": "UNHEALTHY"}],
                                   "old_pods": [],
                               }
                           }), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           return_value={"bean": {
                               "name": "pod-1",
                               "status": {"type_str": "UNHEALTHY", "reason": "ContainersNotReady",
                                          "message": "就绪检查失败，请查看日志或调整健康检查配置"},
                               "events": [{"message": "Readiness probe failed: connection refused", "age": "35s ago"}],
                               "containers": [],
                               "init_containers": [],
                           }}), \
                mock.patch.object(self.service, "_now", return_value="2026-05-07 18:18:45"), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            # 35 seconds elapsed — past the first observe window but before final failure window
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertIsNone(status)
        self.assertFalse(mock_post.called)

    def test_readiness_probe_failure_after_final_window_reports_failure(self):
        """ContainersNotReady after final readiness window should report FAILURE."""
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_APP_MARKET,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS,
            "build_started_at": "2026-05-07 18:18:07",
            "build_finished_at": "2026-05-07 18:18:10",
            "build_event_id": "event-1",
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-1"],
            "service_ids": ["service-1"],
            "service_alias": "demo-service",
            "service_aliases": [],
            "runtime_started_at": "2026-05-07 18:18:10",
            "runtime_watch_started_at": "2026-05-07 18:18:10",
            "runtime_failure_reason": "就绪检查失败，请查看日志或调整健康检查配置",
            "runtime_failure_logs": [{"stage": "runtime", "event_id": "pod-1", "source": "pod_event",
                                      "truncated": False, "lines": [{"time": "60s ago", "message": "Readiness probe failed"}]}],
        }
        repo = FirstDeployRepoStub(payload)
        report_response = mock.Mock(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{"event_id": "event-1", "status": "success",
                                                   "opt_type": "start-service", "service_id": "service-1",
                                                   "final_status": "complete", "message": "", "reason": "",
                                                   "start_time": "2026-05-07 18:18:07",
                                                   "end_time": "2026-05-07 18:18:10"}]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                           return_value={
                               "bean": {
                                   "new_pods": [{"pod_name": "pod-1", "pod_status": "UNHEALTHY"}],
                                   "old_pods": [],
                               }
                           }), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           return_value={"bean": {
                               "name": "pod-1",
                               "status": {"type_str": "UNHEALTHY", "reason": "ContainersNotReady",
                                          "message": "就绪检查失败，请查看日志或调整健康检查配置"},
                               "events": [{"message": "Readiness probe failed: connection refused", "age": "95s ago"}],
                               "containers": [],
                               "init_containers": [],
                           }}), \
                mock.patch.object(self.service, "_now", return_value="2026-05-07 18:19:45"), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            # 95 seconds elapsed — past final failure window
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_stage"], self.service.FAILURE_STAGE_RUNTIME)
        self.assertIn("就绪检查", report_payload["failure_reason"])

    def test_runtime_timeout_reports_diagnostic_snapshot_when_no_pods_observed(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_APP_MARKET,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS,
            "build_started_at": "2026-05-07 18:18:07",
            "build_finished_at": "2026-05-07 18:18:10",
            "build_event_id": "event-1",
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-1"],
            "service_ids": ["service-1"],
            "service_alias": "demo-service",
            "service_aliases": [],
            "runtime_started_at": "2026-05-07 18:18:10",
            "runtime_watch_started_at": "2026-05-07 18:18:10",
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{"event_id": "event-1", "status": "success",
                                                   "opt_type": "start-service", "service_id": "service-1",
                                                   "final_status": "complete", "message": "", "reason": "",
                                                   "start_time": "2026-05-07 18:18:07",
                                                   "end_time": "2026-05-07 18:18:10"}]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                           return_value={"bean": {"new_pods": [], "old_pods": []}}), \
                mock.patch.object(self.service, "_now", return_value="2026-05-07 18:19:45"), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_reason"],
                         "runtime timeout: no pods observed for service_alias demo-service")
        self.assertEqual(report_payload["failure_events"][0]["opt_type"], "RuntimeVerificationTimeout")
        self.assertEqual(report_payload["failure_logs"][0]["source"], "runtime_snapshot")
        self.assertIn("no pods observed", report_payload["failure_logs"][0]["lines"][0]["message"])

    def test_runtime_timeout_includes_service_failure_events_when_no_pods_observed(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_APP_MARKET,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS,
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-1"],
            "service_ids": ["service-1"],
            "service_alias": "demo-service",
            "service_aliases": [],
            "runtime_started_at": "2026-05-07 18:18:10",
            "runtime_watch_started_at": "2026-05-07 18:18:10",
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)
        runtime_event = {
            "event_id": "sched-1",
            "status": "failure",
            "target": "pod",
            "opt_type": "FailedScheduling",
            "service_id": "service-1",
            "message": "0/1 nodes are available: 1 Insufficient memory.",
            "reason": "FailedScheduling",
            "create_time": "2026-05-07 18:18:30",
        }

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{"event_id": "event-1", "status": "success",
                                                   "opt_type": "start-service", "service_id": "service-1",
                                                   "final_status": "complete", "message": "", "reason": "",
                                                   "start_time": "2026-05-07 18:18:07",
                                                   "end_time": "2026-05-07 18:18:10"}]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_target_events_list",
                           return_value=(Obj(status=200), {"list": [runtime_event]})), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                           return_value={"bean": {"new_pods": [], "old_pods": []}}), \
                mock.patch.object(self.service, "_now", return_value="2026-05-07 18:19:45"), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_events"][0]["event_id"], "sched-1")
        self.assertEqual(report_payload["failure_events"][0]["failure_category"], "resource_insufficient")
        log_messages = "\n".join(line["message"] for log in report_payload["failure_logs"] for line in log["lines"])
        self.assertIn("no pods observed", log_messages)
        self.assertIn("FailedScheduling", log_messages)
        self.assertIn("Insufficient memory", log_messages)

    def test_runtime_timeout_reports_partial_no_pods_for_multi_component_app(self):
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_APP_MARKET,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS,
            "build_started_at": "2026-05-07 18:18:07",
            "build_finished_at": "2026-05-07 18:18:10",
            "build_event_id": "event-1",
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["event-1"],
            "service_ids": ["service-a", "service-b"],
            "service_alias": "",
            "service_aliases": ["svc-a", "svc-b"],
            "runtime_started_at": "2026-05-07 18:18:10",
            "runtime_watch_started_at": "2026-05-07 18:18:10",
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        def fake_get_service_pods(region_name, tenant_name, service_alias, enterprise_id):
            if service_alias == "svc-a":
                return {"bean": {"new_pods": [{"pod_name": "pod-a-1", "pod_status": "RUNNING"}], "old_pods": []}}
            return {"bean": {"new_pods": [], "old_pods": []}}

        def fake_pod_detail(region_name, tenant_name, service_alias, pod_name):
            return {"bean": {
                "name": pod_name,
                "status": {"type_str": "RUNNING"},
                "events": [],
                "containers": [],
                "init_containers": [],
            }}

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{"event_id": "event-1", "status": "success",
                                                   "opt_type": "start-service", "service_id": "service-a",
                                                   "final_status": "complete", "message": "", "reason": "",
                                                   "start_time": "2026-05-07 18:18:07",
                                                   "end_time": "2026-05-07 18:18:10"}]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                           side_effect=fake_get_service_pods), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           side_effect=fake_pod_detail), \
                mock.patch.object(self.service, "_now", return_value="2026-05-07 18:19:45"), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_reason"],
                         "runtime timeout: no pods observed for service_alias svc-b")
        log_messages = "\n".join(
            line["message"] for failure_log in report_payload["failure_logs"] for line in failure_log["lines"])
        self.assertIn("svc-b", log_messages)

    def test_sync_record_multi_component_app_market_pod_failure(self):
        """Multi-component app_market: service_aliases used, failure in one component triggers FAILURE."""
        payload = {
            "enterprise_id": "eid-1",
            "enterprise_name": "demo-enterprise",
            "deploy_type": self.service.DEPLOY_TYPE_APP_MARKET,
            "source_language": "",
            "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS,
            "build_started_at": "2026-05-06 10:00:00",
            "build_finished_at": "2026-05-06 10:03:00",
            "build_event_id": "deploy-event-1",
            "runtime_status": self.service.STAGE_STATUS_PENDING,
            "reported": False,
            "tenant_name": "demo-team",
            "region_name": "demo-region",
            "event_ids": ["deploy-event-1"],
            "service_ids": ["service-a", "service-b"],
            "service_alias": "",
            "service_aliases": ["svc-a", "svc-b"],
            "runtime_started_at": "2026-05-06 10:03:00",
            "runtime_watch_started_at": "2026-05-06 10:03:00",
        }
        repo = FirstDeployRepoStub(payload)
        report_response = Obj(status_code=200)

        def fake_get_service_pods(region_name, tenant_name, service_alias, enterprise_id):
            # svc-a is running, svc-b has a failing pod
            if service_alias == "svc-a":
                return {"bean": {"new_pods": [{"pod_name": "pod-a-1", "pod_status": "RUNNING"}], "old_pods": []}}
            return {"bean": {"new_pods": [{"pod_name": "pod-b-1", "pod_status": "RUNNING"}], "old_pods": []}}

        def fake_pod_detail(region_name, tenant_name, service_alias, pod_name):
            if service_alias == "svc-a":
                return {"bean": {
                    "name": "pod-a-1",
                    "status": {"type_str": "RUNNING"},
                    "events": [],
                    "containers": [],
                    "init_containers": [],
                }}
            return {"bean": {
                "name": "pod-b-1",
                "status": {"type_str": "RUNNING"},
                "events": [],
                "containers": [{"container_name": "app", "reason": "ImagePullBackOff"}],
                "init_containers": [],
            }}

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{
                               "event_id": "deploy-event-1",
                               "service_id": "service-a",
                               "opt_type": "start-service",
                               "status": "success",
                               "final_status": "complete",
                               "message": "",
                               "reason": "",
                               "start_time": "2026-05-06 10:00:00",
                               "end_time": "2026-05-06 10:03:00",
                           }]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                           side_effect=fake_get_service_pods), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           side_effect=fake_pod_detail), \
                mock.patch("console.services.enterprise_first_deploy_service.requests.post",
                           return_value=report_response) as mock_post:
            status = self.service._sync_record(repo.record, payload, "demo-team", "demo-region")

        self.assertEqual(status, self.service.STATUS_FAILURE)
        report_payload = mock_post.call_args[1]["json"]
        self.assertEqual(report_payload["failure_stage"], self.service.FAILURE_STAGE_RUNTIME)
        self.assertIn("ImagePullBackOff", report_payload["failure_reason"])

    def test_failure_categories_cover_pvc_and_resource_constraints(self):
        cases = [
            ("0/3 nodes are available: Insufficient cpu.", self.service.FAILURE_CATEGORY_RESOURCE_INSUFFICIENT),
            ("Insufficient nvidia.com/gpu", self.service.FAILURE_CATEGORY_RESOURCE_INSUFFICIENT),
            ("Insufficient hugepages-2Mi", self.service.FAILURE_CATEGORY_RESOURCE_INSUFFICIENT),
            ("内存资源不足", self.service.FAILURE_CATEGORY_RESOURCE_INSUFFICIENT),
            ("pod has unbound immediate PersistentVolumeClaims", self.service.FAILURE_CATEGORY_PVC_UNBOUND),
            ("insufficient permissions to access registry", self.service.FAILURE_CATEGORY_UNKNOWN),
            ("insufficient privileges to access registry", self.service.FAILURE_CATEGORY_UNKNOWN),
            ("Insufficient cpu-manager state", self.service.FAILURE_CATEGORY_UNKNOWN),
            ("非资源不足", self.service.FAILURE_CATEGORY_UNKNOWN),
            ("不是资源不足", self.service.FAILURE_CATEGORY_UNKNOWN),
            ("并不是资源不足", self.service.FAILURE_CATEGORY_UNKNOWN),
            ("未发现资源不足", self.service.FAILURE_CATEGORY_UNKNOWN),
        ]
        for reason, expected in cases:
            with self.subTest(reason=reason):
                self.assertEqual(
                    self.service._detect_failure_category(self.service.FAILURE_STAGE_RUNTIME, [], reason), expected)

    def test_report_payload_includes_v2_rule_and_nonempty_rbd_version(self):
        report_payload = self.service._build_report_payload({
            "enterprise_id": "eid-1",
            "status": self.service.STATUS_SUCCESS,
            "payload_version": 3,
            "environment_context": {"collect_status": "pending", "rbd_version": ""},
        })

        self.assertEqual(report_payload["decision_rule_version"], "runtime-readiness-v2")
        self.assertEqual(report_payload["environment_context"]["rbd_version"], "unknown")

    def test_environment_collection_marks_pending_context_failed_after_retry_limit(self):
        payload = {
            "environment_context": {"collect_status": "pending"},
            "environment_collect_retry_count": 2,
        }
        with mock.patch.object(self.service, "_save_tracking_payload") as save_payload:
            self.service._retry_environment_collection(None, payload, "record-key", "demo-region")

        self.assertEqual(payload["environment_context"]["collect_status"], "failed")
        save_payload.assert_called_once_with(None, payload, key="record-key")

    def test_environment_collection_does_not_finalize_while_retry_is_running(self):
        payload = {
            "environment_context": {"collect_status": "pending"},
            "environment_collect_retry_count": 2,
        }
        self.service._environment_collecting_keys.add("record-key")
        with mock.patch.object(self.service, "_save_tracking_payload") as save_payload:
            self.service._retry_environment_collection(None, payload, "record-key", "demo-region")

        self.assertEqual(payload["environment_context"]["collect_status"], "pending")
        save_payload.assert_not_called()

    def test_dependency_context_sorts_limits_and_distinguishes_missing_pods(self):
        relations = [Obj(dep_service_id="dep-b"), Obj(dep_service_id="dep-a"), Obj(dep_service_id="dep-missing")]
        services = [Obj(service_id="dep-a", service_alias="a"), Obj(service_id="dep-b", service_alias="b")]

        with mock.patch("console.services.enterprise_first_deploy_service.TenantServiceRelation.objects.filter",
                        return_value=relations), \
                mock.patch("console.services.enterprise_first_deploy_service.TenantServiceInfo.objects.filter",
                           return_value=services), \
                mock.patch.object(self.service, "_get_service_pods_for_runtime",
                                  side_effect=[[], [{"pod_name": "pod-b", "pod_status": "RUNNING"}]]), \
                mock.patch.object(self.service, "_get_runtime_pod_detail",
                                  return_value={"status": {"type_str": "RUNNING", "reason": ""}}):
            context = self.service._collect_dependency_context({"service_ids": ["service-1"]}, "team", "region")

        self.assertEqual([item["service_id"] for item in context["dependencies"]], ["dep-a", "dep-b", "dep-missing"])
        self.assertEqual([item["status"] for item in context["dependencies"]], ["NO_PODS", "RUNNING", "MISSING"])

    def test_runtime_region_shape_baseline_matrix(self):
        """Exercise Region DescribePodStatus shapes at the 60/180-second boundaries."""
        self.service.RUNTIME_OBSERVE_WINDOW = 60
        self.service.READINESS_FINAL_OBSERVE_WINDOW = 180
        ready = {"status": {"type_str": "RUNNING"}, "events": [], "containers": [], "init_containers": []}
        not_ready = {"status": {"type_str": "NOTREADY", "reason": "ContainersNotReady"},
                     "events": [], "containers": [], "init_containers": []}
        initializing = {"status": {"type_str": "INITIATING", "reason": "PodInitializing"},
                        "events": [], "containers": [], "init_containers": []}
        creating = {"status": {"type_str": "NOTREADY", "reason": "ContainersNotReady"}, "events": [],
                    "containers": [{"state": "Waiting", "reason": "ContainerCreating"}], "init_containers": []}
        hard_failures = {
            "crash_loop": {"containers": [{"reason": "CrashLoopBackOff"}]},
            "image_pull_backoff": {"containers": [{"reason": "ImagePullBackOff"}]},
            "err_image_pull": {"containers": [{"reason": "ErrImagePull"}]},
            "oom_killed": {"containers": [{"reason": "OOMKilled"}]},
            "init_crash_loop": {"init_containers": [{"reason": "CrashLoopBackOff"}]},
        }
        cases = [
            ("healthy", {"svc-a": [{"pod_name": "pod-a", "pod_status": "RUNNING"}]}, {"pod-a": ready},
             [self.service.STATUS_SUCCESS] * 3),
            ("healthy_historical_unhealthy", {"svc-a": [{"pod_name": "pod-a", "pod_status": "RUNNING"}]},
             {"pod-a": dict(ready, events=[{"reason": "Unhealthy", "message": "probe failed"}])},
             [self.service.STATUS_SUCCESS] * 3),
            ("containers_not_ready", {"svc-a": [{"pod_name": "pod-a", "pod_status": "NOTREADY"}]},
             {"pod-a": not_ready}, [None, None, self.service.STATUS_FAILURE]),
            ("pod_initializing", {"svc-a": [{"pod_name": "pod-a", "pod_status": "INITIATING"}]},
             {"pod-a": initializing}, [None, None, self.service.STATUS_FAILURE]),
            ("container_creating", {"svc-a": [{"pod_name": "pod-a", "pod_status": "NOTREADY"}]},
             {"pod-a": creating}, [None, None, self.service.STATUS_FAILURE]),
            ("unschedulable", {"svc-a": [{"pod_name": "pod-a", "pod_status": "SCHEDULING"}]},
             {"pod-a": {"status": {"type_str": "SCHEDULING", "reason": "Unschedulable", "message": "no nodes"},
                        "events": [], "containers": [], "init_containers": []}},
             [None, self.service.STATUS_FAILURE, self.service.STATUS_FAILURE]),
            ("abnormal_without_diagnostic", {"svc-a": [{"pod_name": "pod-a", "pod_status": "ABNORMAL"}]},
             {"pod-a": {"status": {"type_str": "ABNORMAL"}, "events": [], "containers": [],
                        "init_containers": []}},
             [None, self.service.STATUS_FAILURE, self.service.STATUS_FAILURE]),
            ("new_ready_old_terminating", {"svc-a": [
                {"pod_name": "pod-a", "pod_status": "RUNNING", "_group": "new_pods"},
                {"pod_name": "pod-old", "pod_status": "TEMINATING", "_group": "old_pods"},
            ]},
             {"pod-a": ready, "pod-old": {"status": {"type_str": "TEMINATING"}}},
             [self.service.STATUS_SUCCESS] * 3),
            ("replicas_ready_and_not_ready", {"svc-a": [
                {"pod_name": "pod-a", "pod_status": "RUNNING"},
                {"pod_name": "pod-b", "pod_status": "NOTREADY"},
            ]},
             {"pod-a": ready, "pod-b": not_ready}, [None, None, self.service.STATUS_FAILURE]),
            ("replica_wait_and_not_ready", {"svc-a": [
                {"pod_name": "pod-a", "pod_status": "NOTREADY"},
                {"pod_name": "pod-b", "pod_status": "NOTREADY"},
            ]},
             {"pod-a": creating, "pod-b": {
                 "status": {"type_str": "NOTREADY"}, "events": [], "containers": [], "init_containers": [],
             }},
             [None, self.service.STATUS_FAILURE, self.service.STATUS_FAILURE]),
            ("waiting_and_missing_component", {"svc-a": [{"pod_name": "pod-a", "pod_status": "NOTREADY"}], "svc-b": []},
             {"pod-a": not_ready}, [None, self.service.STATUS_FAILURE, self.service.STATUS_FAILURE]),
            ("waiting_and_ready_component", {"svc-a": [{"pod_name": "pod-a", "pod_status": "NOTREADY"}],
                                             "svc-b": [{"pod_name": "pod-b", "pod_status": "RUNNING"}]},
             {"pod-a": not_ready, "pod-b": ready}, [None, None, self.service.STATUS_FAILURE]),
        ]
        for name, pods_by_alias, details, expected in cases:
            for elapsed, outcome in zip((5, 65, 185), expected):
                with self.subTest(name=name, elapsed=elapsed):
                    payload = {
                        "enterprise_id": "eid-1", "service_ids": ["service-1"], "service_alias": "svc-a",
                        "service_aliases": ["svc-b"] if "svc-b" in pods_by_alias else [],
                        "runtime_watch_started_at": "2026-11-20 10:00:00",
                    }

                    def get_pods(_region, _tenant, alias, _enterprise):
                        new_pods = []
                        old_pods = []
                        for pod in pods_by_alias.get(alias, []):
                            if pod.get("_group") == "old_pods":
                                old_pods.append(pod)
                            else:
                                new_pods.append(pod)
                        return {"bean": {"new_pods": new_pods, "old_pods": old_pods}}

                    def pod_detail(_region, _tenant, _alias, pod_name):
                        return {"bean": details.get(pod_name, {})}
                    now = "2026-11-20 10:{:02d}:{:02d}".format(elapsed // 60, elapsed % 60)
                    with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                                    side_effect=get_pods), \
                            mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                                       side_effect=pod_detail), \
                            mock.patch.object(self.service, "_now", return_value=now):
                        self.assertEqual(
                            self.service._inspect_runtime_status(None, payload, "team", "region"), outcome,
                            msg="{} at {} seconds".format(name, elapsed))
        for name, detail in hard_failures.items():
            with self.subTest(name=name):
                payload = {
                    "enterprise_id": "eid-1", "service_ids": ["service-1"], "service_alias": "svc-a",
                    "runtime_watch_started_at": "2026-11-20 10:00:00",
                }
                detail.update({
                    "status": {"type_str": "ABNORMAL"}, "events": [], "containers": detail.get("containers", []),
                    "init_containers": detail.get("init_containers", []),
                })
                with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                                return_value={"bean": {
                                    "new_pods": [{"pod_name": "pod-a", "pod_status": "ABNORMAL"}], "old_pods": []}}), \
                        mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                                   return_value={"bean": detail}), \
                        mock.patch.object(self.service, "_now", return_value="2026-11-20 10:00:05"):
                    self.assertEqual(
                        self.service._inspect_runtime_status(None, payload, "team", "region"),
                        self.service.STATUS_FAILURE)

    def test_runtime_query_errors_do_not_timeout_ready_component(self):
        self.service.RUNTIME_OBSERVE_WINDOW = 60
        self.service.READINESS_FINAL_OBSERVE_WINDOW = 180
        ready_detail = {"status": {"type_str": "RUNNING"}, "events": [], "containers": [], "init_containers": []}
        waiting_detail = {"status": {"type_str": "NOTREADY", "reason": "ContainersNotReady"},
                          "events": [], "containers": [], "init_containers": []}
        for name, transient_result in (("request_error", RuntimeError("region returned 502")),
                                       ("empty_result", {"bean": {"new_pods": [], "old_pods": []}}),
                                       ("empty_response", None)):
            with self.subTest(name=name):
                payload = {
                    "enterprise_id": "eid-1", "service_ids": ["service-a", "service-b"],
                    "service_alias": "svc-a", "service_aliases": ["svc-b"],
                    "runtime_watch_started_at": "2026-11-20 10:00:00",
                }
                current_time = {"value": "2026-11-20 10:00:05"}

                def get_pods(_region, _tenant, alias, _enterprise):
                    if current_time["value"] == "2026-11-20 10:00:05":
                        pod_status = "RUNNING" if alias == "svc-a" else "NOTREADY"
                        return {"bean": {"new_pods": [{"pod_name": "{}-pod".format(alias),
                                                       "pod_status": pod_status}], "old_pods": []}}
                    if current_time["value"] == "2026-11-20 10:01:10" and alias == "svc-a":
                        if isinstance(transient_result, Exception):
                            raise transient_result
                        return transient_result
                    return {"bean": {"new_pods": [{"pod_name": "{}-pod".format(alias),
                                                   "pod_status": "RUNNING"}], "old_pods": []}}

                def pod_detail(_region, _tenant, alias, _pod_name):
                    return {"bean": waiting_detail if current_time["value"] == "2026-11-20 10:00:05" and
                            alias == "svc-b" else ready_detail}

                with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                                side_effect=get_pods), \
                        mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                                   side_effect=pod_detail), \
                        mock.patch.object(self.service, "_now", side_effect=lambda: current_time["value"]):
                    self.assertIsNone(self.service._inspect_runtime_status(None, payload, "team", "region"))
                    current_time["value"] = "2026-11-20 10:01:10"
                    self.assertIsNone(self.service._inspect_runtime_status(None, payload, "team", "region"))
                    current_time["value"] = "2026-11-20 10:01:25"
                    self.assertEqual(self.service._inspect_runtime_status(None, payload, "team", "region"),
                                     self.service.STATUS_SUCCESS)

    def test_runtime_pod_detail_query_error_preserves_wait_window(self):
        self.service.RUNTIME_OBSERVE_WINDOW = 60
        self.service.READINESS_FINAL_OBSERVE_WINDOW = 180
        payload = {
            "enterprise_id": "eid-1", "service_ids": ["service-1"], "service_alias": "svc-a",
            "runtime_watch_started_at": "2026-11-20 10:00:00",
        }
        current_time = {"value": "2026-11-20 10:00:05"}

        def pod_detail(_region, _tenant, _alias, _pod_name):
            if current_time["value"] == "2026-11-20 10:00:05":
                return {"bean": {
                    "status": {"type_str": "NOTREADY", "reason": "ContainersNotReady"},
                    "events": [], "containers": [{"state": "Waiting", "reason": "ContainerCreating"}],
                    "init_containers": [],
                }}
            if current_time["value"] == "2026-11-20 10:01:10":
                raise RuntimeError("detail endpoint 502")
            return {"bean": {
                "status": {"type_str": "RUNNING"},
                "events": [], "containers": [], "init_containers": [],
            }}

        def get_pods(_region, _tenant, _alias, _enterprise):
            pod_status = "NOTREADY" if current_time["value"] != "2026-11-20 10:01:25" else "RUNNING"
            return {"bean": {"new_pods": [{"pod_name": "pod-a", "pod_status": pod_status}], "old_pods": []}}

        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                        side_effect=get_pods), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           side_effect=pod_detail), \
                mock.patch.object(self.service, "_now", side_effect=lambda: current_time["value"]):
            self.assertIsNone(self.service._inspect_runtime_status(None, payload, "team", "region"))
            current_time["value"] = "2026-11-20 10:01:10"
            self.assertIsNone(self.service._inspect_runtime_status(None, payload, "team", "region"))
            current_time["value"] = "2026-11-20 10:01:25"
            self.assertEqual(self.service._inspect_runtime_status(None, payload, "team", "region"),
                             self.service.STATUS_SUCCESS)

    def test_runtime_empty_pod_detail_response_preserves_wait_window(self):
        self.service.RUNTIME_OBSERVE_WINDOW = 60
        self.service.READINESS_FINAL_OBSERVE_WINDOW = 180
        payload = {
            "enterprise_id": "eid-1", "service_ids": ["service-1"], "service_alias": "svc-a",
            "runtime_watch_started_at": "2026-11-20 10:00:00",
        }
        current_time = {"value": "2026-11-20 10:00:05"}

        def pod_detail(_region, _tenant, _alias, _pod_name):
            if current_time["value"] == "2026-11-20 10:00:05":
                return {"bean": {
                    "status": {"type_str": "NOTREADY", "reason": "ContainersNotReady"},
                    "containers": [{"state": "Waiting", "reason": "ContainerCreating"}],
                }}
            if current_time["value"] == "2026-11-20 10:01:10":
                return None
            return {"bean": {"status": {"type_str": "RUNNING"}}}

        def get_pods(_region, _tenant, _alias, _enterprise):
            pod_status = "RUNNING" if current_time["value"] == "2026-11-20 10:01:25" else "NOTREADY"
            return {"bean": {"new_pods": [{"pod_name": "pod-a", "pod_status": pod_status}], "old_pods": []}}

        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                        side_effect=get_pods), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           side_effect=pod_detail), \
                mock.patch.object(self.service, "_now", side_effect=lambda: current_time["value"]):
            self.assertIsNone(self.service._inspect_runtime_status(None, payload, "team", "region"))
            current_time["value"] = "2026-11-20 10:01:10"
            self.assertIsNone(self.service._inspect_runtime_status(None, payload, "team", "region"))
            current_time["value"] = "2026-11-20 10:01:25"
            self.assertEqual(self.service._inspect_runtime_status(None, payload, "team", "region"),
                             self.service.STATUS_SUCCESS)

    def test_runtime_query_error_times_out_at_final_window_with_error_reason(self):
        self.service.RUNTIME_OBSERVE_WINDOW = 60
        self.service.READINESS_FINAL_OBSERVE_WINDOW = 180
        payload = {
            "enterprise_id": "eid-1", "service_ids": ["service-1"], "service_alias": "svc-a",
            "runtime_watch_started_at": "2026-11-20 10:00:00",
        }
        current_time = {"value": "2026-11-20 10:00:05"}
        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                        side_effect=RuntimeError("region returned 502")), \
                mock.patch.object(self.service, "_now", side_effect=lambda: current_time["value"]):
            self.assertIsNone(self.service._inspect_runtime_status(None, payload, "team", "region"))
            current_time["value"] = "2026-11-20 10:03:05"
            self.assertEqual(self.service._inspect_runtime_status(None, payload, "team", "region"),
                             self.service.STATUS_FAILURE)

        self.assertIn("region returned 502", payload["failure_reason"])
        self.assertEqual(payload["runtime_status"], self.service.STAGE_STATUS_TIMEOUT)

    def test_runtime_probe_wait_timeout_uses_v2_timeout_classification(self):
        self.service.RUNTIME_OBSERVE_WINDOW = 60
        self.service.READINESS_FINAL_OBSERVE_WINDOW = 180
        payload = {
            "enterprise_id": "eid-1", "service_ids": ["service-1"], "service_alias": "svc-a",
            "runtime_watch_started_at": "2026-11-20 10:00:00",
        }
        pod_detail = {
            "status": {"type_str": "UNHEALTHY", "reason": "ContainersNotReady"},
            "events": [{"reason": "Unhealthy", "message": "Readiness probe failed"}],
            "containers": [], "init_containers": [],
        }
        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                        return_value={"bean": {"new_pods": [{"pod_name": "pod-a", "pod_status": "NOTREADY"}],
                                               "old_pods": []}}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           return_value={"bean": pod_detail}), \
                mock.patch.object(self.service, "_now", return_value="2026-11-20 10:03:05"):
            self.assertEqual(self.service._inspect_runtime_status(None, payload, "team", "region"),
                             self.service.STATUS_FAILURE)

        self.assertEqual(payload["runtime_status"], self.service.STAGE_STATUS_TIMEOUT)
        self.assertEqual(payload["failure_category"], self.service.FAILURE_CATEGORY_RUNTIME_TIMEOUT)
        self.assertEqual(payload["failure_events"][0]["opt_type"], "RuntimeVerificationTimeout")

    def test_is_runtime_component_ready_requires_every_replica_ready(self):
        self.assertTrue(self.service.is_runtime_component_ready([self.service.RUNTIME_POD_READY]))
        self.assertFalse(self.service.is_runtime_component_ready([
            self.service.RUNTIME_POD_READY, self.service.RUNTIME_POD_NOT_READY]))

    def test_unschedulable_waits_and_reports_resource_reason(self):
        self.service.RUNTIME_OBSERVE_WINDOW = 60
        self.service.READINESS_FINAL_OBSERVE_WINDOW = 180
        payload = {
            "enterprise_id": "eid-1", "service_ids": ["service-1"], "service_alias": "svc-a",
            "runtime_watch_started_at": "2026-11-20 10:00:00",
        }
        pod_detail = {
            "status": {
                "type_str": "SCHEDULING", "reason": "Unschedulable",
                "message": "0/1 nodes are available: 1 Insufficient memory.",
            },
            "events": [], "containers": [], "init_containers": [],
        }
        current_time = {"value": "2026-11-20 10:00:05"}
        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                        return_value={"bean": {"new_pods": [{"pod_name": "pod-a", "pod_status": "SCHEDULING"}],
                                               "old_pods": []}}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           return_value={"bean": pod_detail}), \
                mock.patch.object(self.service, "_now", side_effect=lambda: current_time["value"]):
            self.assertIsNone(self.service._inspect_runtime_status(None, payload, "team", "region"))
            current_time["value"] = "2026-11-20 10:01:05"
            self.assertEqual(self.service._inspect_runtime_status(None, payload, "team", "region"),
                             self.service.STATUS_FAILURE)

        self.assertEqual(payload["failure_reason"], "0/1 nodes are available: 1 Insufficient memory.")
        self.assertEqual(payload["failure_category"], self.service.FAILURE_CATEGORY_RESOURCE_INSUFFICIENT)

    def test_unschedulable_can_recover_before_observe_window(self):
        self.service.RUNTIME_OBSERVE_WINDOW = 60
        payload = {
            "enterprise_id": "eid-1", "service_ids": ["service-1"], "service_alias": "svc-a",
            "runtime_watch_started_at": "2026-11-20 10:00:00",
        }
        current_time = {"value": "2026-11-20 10:00:05"}

        def pod_detail(_region, _tenant, _alias, _pod_name):
            if current_time["value"] == "2026-11-20 10:00:05":
                return {"bean": {"status": {"type_str": "SCHEDULING", "reason": "Unschedulable"}}}
            return {"bean": {"status": {"type_str": "RUNNING"}}}

        def get_pods(_region, _tenant, _alias, _enterprise):
            status = "SCHEDULING" if current_time["value"] == "2026-11-20 10:00:05" else "RUNNING"
            return {"bean": {"new_pods": [{"pod_name": "pod-a", "pod_status": status}], "old_pods": []}}

        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                        side_effect=get_pods), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           side_effect=pod_detail), \
                mock.patch.object(self.service, "_now", side_effect=lambda: current_time["value"]):
            self.assertIsNone(self.service._inspect_runtime_status(None, payload, "team", "region"))
            current_time["value"] = "2026-11-20 10:00:20"
            self.assertEqual(self.service._inspect_runtime_status(None, payload, "team", "region"),
                             self.service.STATUS_SUCCESS)

    def test_sync_record_persists_observed_component_for_temporary_empty_pods(self):
        self.service.RUNTIME_OBSERVE_WINDOW = 60
        self.service.READINESS_FINAL_OBSERVE_WINDOW = 180
        payload = {
            "enterprise_id": "eid-1", "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS, "event_ids": ["event-1"],
            "service_ids": ["service-a", "service-b"], "service_alias": "svc-a",
            "service_aliases": ["svc-b"], "runtime_watch_started_at": "2026-11-20 10:00:00",
        }
        repo = FirstDeployRepoStub(payload)
        current_time = {"value": "2026-11-20 10:00:05"}

        def get_pods(_region, _tenant, alias, _enterprise):
            if current_time["value"] == "2026-11-20 10:01:10" and alias == "svc-a":
                return {"bean": {"new_pods": [], "old_pods": []}}
            pod_status = "NOTREADY" if current_time["value"] == "2026-11-20 10:00:05" and alias == "svc-b" else "RUNNING"
            return {"bean": {"new_pods": [{"pod_name": "{}-pod".format(alias), "pod_status": pod_status}],
                             "old_pods": []}}

        def pod_detail(_region, _tenant, alias, _pod_name):
            status = {"type_str": "NOTREADY", "reason": "ContainersNotReady"} \
                if current_time["value"] == "2026-11-20 10:00:05" and alias == "svc-b" else {"type_str": "RUNNING"}
            return {"bean": {"status": status, "events": [], "containers": [], "init_containers": []}}

        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": [{"event_id": "event-1", "status": "success"}]}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                           side_effect=get_pods), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           side_effect=pod_detail), \
                mock.patch.object(self.service, "_now", side_effect=lambda: current_time["value"]):
            self.assertIsNone(self.service._sync_record(repo.record, repo.load_payload(repo.record), "team", "region"))
            current_time["value"] = "2026-11-20 10:01:10"
            self.assertIsNone(self.service._sync_record(repo.record, repo.load_payload(repo.record), "team", "region"))

        self.assertTrue(repo.payload["runtime_component_observed"]["svc-a"])

    def test_sync_record_persists_observation_when_event_query_is_empty(self):
        payload = {
            "enterprise_id": "eid-1", "status": self.service.STATUS_PENDING,
            "build_status": self.service.STATUS_SUCCESS, "event_ids": ["event-1"],
            "service_ids": ["service-1"], "service_alias": "svc-a",
            "runtime_watch_started_at": "2026-11-20 10:00:00",
        }
        repo = FirstDeployRepoStub(payload)
        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                           return_value={"list": []}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                           return_value={"bean": {"new_pods": [{"pod_name": "pod-a", "pod_status": "NOTREADY"}],
                                                  "old_pods": []}}), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           return_value={"bean": {
                               "status": {"type_str": "NOTREADY", "reason": "ContainersNotReady"},
                           }}), \
                mock.patch.object(self.service, "_now", return_value="2026-11-20 10:00:05"):
            self.assertIsNone(self.service._sync_record(repo.record, repo.load_payload(repo.record), "team", "region"))

        self.assertTrue(repo.payload["runtime_component_observed"]["svc-a"])
        self.assertTrue(repo.saved_payloads)

    def test_complete_tracking_removes_runtime_observation_fields(self):
        payload = {
            "status": self.service.STATUS_PENDING,
            "runtime_component_observed": {"svc-a": True},
            "runtime_component_states": {"svc-a": "not_ready"},
            "runtime_component_diagnostics": {"svc-a": {"reason": "pending"}},
            "runtime_query_errors": {"svc-a": "temporary"},
        }
        repo = FirstDeployRepoStub(payload)
        with mock.patch("console.services.enterprise_first_deploy_service.enterprise_first_deploy_repo", repo), \
                mock.patch.object(self.service, "_report_if_needed"), \
                mock.patch.object(self.service, "_now", return_value="2026-11-20 10:01:05"):
            self.service._complete_tracking(repo.record, payload, self.service.STATUS_SUCCESS)

        for key in ("runtime_component_observed", "runtime_component_states",
                    "runtime_component_diagnostics", "runtime_query_errors"):
            self.assertNotIn(key, repo.payload)

    def test_component_not_ready_diagnostic_is_independent_of_pod_order(self):
        self.service.RUNTIME_OBSERVE_WINDOW = 60
        resource_pod = {"pod_name": "pod-resource", "pod_status": "SCHEDULING"}
        pending_pod = {"pod_name": "pod-pending", "pod_status": "PENDING"}
        details = {
            "pod-resource": {"status": {
                "type_str": "SCHEDULING", "reason": "Unschedulable",
                "message": "0/1 nodes are available: 1 Insufficient memory.",
            }},
            "pod-pending": {"status": {"type_str": "PENDING", "message": "waiting for scheduling"}},
        }
        for pods in ((resource_pod, pending_pod), (pending_pod, resource_pod)):
            with self.subTest(pod_order=[pod["pod_name"] for pod in pods]):
                payload = {
                    "enterprise_id": "eid-1", "service_ids": ["service-1"], "service_alias": "svc-a",
                    "runtime_watch_started_at": "2026-11-20 10:00:00",
                }
                with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                                return_value={"bean": {"new_pods": list(pods), "old_pods": []}}), \
                        mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                                   side_effect=lambda _r, _t, _a, name: {"bean": details[name]}), \
                        mock.patch.object(self.service, "_now", return_value="2026-11-20 10:01:05"):
                    self.assertEqual(self.service._inspect_runtime_status(None, payload, "team", "region"),
                                     self.service.STATUS_FAILURE)

                self.assertEqual(payload["failure_reason"], "0/1 nodes are available: 1 Insufficient memory.")
                self.assertEqual(payload["failure_category"], self.service.FAILURE_CATEGORY_RESOURCE_INSUFFICIENT)

    def test_component_waiting_diagnostic_is_independent_of_pod_order(self):
        self.service.READINESS_FINAL_OBSERVE_WINDOW = 180
        probe_pod = {"pod_name": "pod-probe", "pod_status": "NOTREADY"}
        initializing_pod = {"pod_name": "pod-initializing", "pod_status": "INITIATING"}
        details = {
            "pod-probe": {"status": {
                "type_str": "NOTREADY", "reason": "ContainersNotReady", "message": "probe waiting",
            }},
            "pod-initializing": {"status": {
                "type_str": "INITIATING", "reason": "PodInitializing", "message": "initializing",
            }},
        }
        for pods in ((probe_pod, initializing_pod), (initializing_pod, probe_pod)):
            with self.subTest(pod_order=[pod["pod_name"] for pod in pods]):
                payload = {
                    "enterprise_id": "eid-1", "service_ids": ["service-1"], "service_alias": "svc-a",
                    "runtime_watch_started_at": "2026-11-20 10:00:00",
                }
                with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                                return_value={"bean": {"new_pods": list(pods), "old_pods": []}}), \
                        mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                                   side_effect=lambda _r, _t, _a, name: {"bean": details[name]}), \
                        mock.patch.object(self.service, "_now", return_value="2026-11-20 10:03:05"):
                    self.assertEqual(self.service._inspect_runtime_status(None, payload, "team", "region"),
                                     self.service.STATUS_FAILURE)

                self.assertEqual(payload["failure_reason"], "probe waiting")

    def test_runtime_timeout_prefers_categorized_component_diagnostic(self):
        self.service.RUNTIME_OBSERVE_WINDOW = 60
        for primary_alias, secondary_alias in (("svc-empty", "svc-resource"), ("svc-resource", "svc-empty")):
            with self.subTest(alias_order=[primary_alias, secondary_alias]):
                payload = {
                    "enterprise_id": "eid-1", "service_ids": ["service-1"], "service_alias": primary_alias,
                    "service_aliases": [secondary_alias], "runtime_watch_started_at": "2026-11-20 10:00:00",
                }

                def get_pods(_region, _tenant, alias, _enterprise):
                    if alias == "svc-empty":
                        return {"bean": {"new_pods": [], "old_pods": []}}
                    return {"bean": {"new_pods": [{"pod_name": "pod-resource", "pod_status": "SCHEDULING"}],
                                     "old_pods": []}}

                with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                                side_effect=get_pods), \
                        mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                                   return_value={"bean": {"status": {
                                       "type_str": "SCHEDULING", "reason": "Unschedulable",
                                       "message": "0/1 nodes are available: 1 Insufficient memory.",
                                   }}}), \
                        mock.patch.object(self.service, "_now", return_value="2026-11-20 10:01:05"):
                    self.assertEqual(self.service._inspect_runtime_status(None, payload, "team", "region"),
                                     self.service.STATUS_FAILURE)

                self.assertEqual(payload["failure_reason"], "0/1 nodes are available: 1 Insufficient memory.")
                self.assertEqual(payload["failure_category"], self.service.FAILURE_CATEGORY_RESOURCE_INSUFFICIENT)

    def test_bean_null_is_no_pod_not_query_error(self):
        self.service.RUNTIME_OBSERVE_WINDOW = 60
        payload = {
            "enterprise_id": "eid-1", "service_ids": ["service-1"], "service_alias": "svc-a",
            "runtime_watch_started_at": "2026-11-20 10:00:00",
        }
        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                        return_value={"bean": None}), \
                mock.patch.object(self.service, "_now", return_value="2026-11-20 10:01:05"):
            self.assertEqual(self.service._inspect_runtime_status(None, payload, "team", "region"),
                             self.service.STATUS_FAILURE)

        self.assertEqual(payload["failure_reason"], "runtime timeout: no pods observed for service_alias svc-a")
        self.assertEqual(payload["runtime_query_errors"], {})

    def test_runtime_timeout_uses_only_blocking_component_logs(self):
        self.service.RUNTIME_OBSERVE_WINDOW = 60
        payload = {
            "enterprise_id": "eid-1", "service_ids": ["service-a", "service-b"],
            "service_alias": "svc-a", "service_aliases": ["svc-b"],
            "runtime_watch_started_at": "2026-11-20 10:00:00",
        }

        def get_pods(_region, _tenant, alias, _enterprise):
            if alias == "svc-b":
                return {"bean": {"new_pods": [], "old_pods": []}}
            return {"bean": {"new_pods": [{"pod_name": "pod-a", "pod_status": "NOTREADY"}], "old_pods": []}}

        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_service_pods",
                        side_effect=get_pods), \
                mock.patch("console.services.enterprise_first_deploy_service.region_api.pod_detail",
                           return_value={"bean": {
                               "status": {"type_str": "NOTREADY", "reason": "ContainersNotReady"},
                               "events": [{"reason": "Pulling", "message": "pulling image"}],
                               "containers": [{"state": "Waiting", "reason": "ContainerCreating"}],
                           }}), \
                mock.patch.object(self.service, "_now", return_value="2026-11-20 10:01:05"):
            self.assertEqual(self.service._inspect_runtime_status(None, payload, "team", "region"),
                             self.service.STATUS_FAILURE)

        log_messages = "\n".join(
            line["message"] for failure_log in payload["failure_logs"] for line in failure_log["lines"])
        self.assertIn("svc-b", log_messages)
        self.assertNotIn("pulling image", log_messages)

    def test_request_attempt_id_is_read_from_http_headers(self):
        request = Obj(headers={"X-Rainbond-Attempt-Id": "7991c273-0f24-4b1d-b4b0-d7900ba30c18"})

        self.assertEqual(
            self.service.get_attempt_id_from_request(request),
            "7991c273-0f24-4b1d-b4b0-d7900ba30c18",
        )

    def test_sync_record_maps_build_timeout_to_component_result(self):
        payload = {
            "enterprise_id": "eid-1",
            "event_ids": ["event-1"],
            "service_ids": ["service-1"],
            "build_status": self.service.STAGE_STATUS_PENDING,
            "deployment_context": {"deploy_attempt_id": "attempt-1", "trigger": "create_and_deploy"},
        }
        repo = FirstDeployRepoStub(payload)
        event = {"EventID": "event-1", "Status": "timeout", "ServiceID": "service-1"}

        with mock.patch("console.services.enterprise_first_deploy_service.region_api.get_tenant_events",
                        return_value={"list": [event]}), \
                mock.patch.object(self.service, "_complete_tracking") as complete_tracking:
            result = self.service._sync_record(repo.record, payload, "team", "region")

        self.assertEqual(result, self.service.STATUS_FAILURE)
        self.assertEqual(payload["component_build_results"]["service-1"]["status"], "timeout")
        complete_tracking.assert_called_once_with(repo.record, payload, self.service.STATUS_FAILURE, key="")

    def test_reused_compose_attempt_creates_an_independent_build_tracker(self):
        frontend_attempt_id = "7991c273-0f24-4b1d-b4b0-d7900ba30c18"
        enterprise = Obj(enterprise_alias="demo-enterprise")
        with mock.patch(
                "console.services.enterprise_first_deploy_service.TenantEnterprise.objects.filter") as filter_enterprise, \
                mock.patch(
                    "console.services.enterprise_first_deploy_service.platform_first_app_service._get_config",
                    return_value=Obj(value="0")), \
                mock.patch("console.services.enterprise_first_deploy_service.transaction.on_commit"):
            filter_enterprise.return_value.first.return_value = enterprise
            check_tracker = self.service.begin_deploy_attempt_tracking(
                enterprise_id="eid-compose-reused", tenant_name="team", region_name="region",
                deploy_type=self.service.DEPLOY_TYPE_DOCKER_COMPOSE, trigger="compose_check", attempt_id=frontend_attempt_id)
            check_record = enterprise_first_deploy_repo.get_by_key(check_tracker["key"])
            check_payload = enterprise_first_deploy_repo.load_payload(check_record)
            check_payload["status"] = self.service.STATUS_FAILURE
            enterprise_first_deploy_repo.update_payload(check_record, check_payload)
            build_tracker = self.service.begin_deploy_attempt_tracking(
                enterprise_id="eid-compose-reused", tenant_name="team", region_name="region",
                deploy_type=self.service.DEPLOY_TYPE_DOCKER_COMPOSE, trigger="compose_build", attempt_id=frontend_attempt_id)

        self.assertNotEqual(check_tracker["key"], build_tracker["key"])
        build_record = enterprise_first_deploy_repo.get_by_key(build_tracker["key"])
        build_payload = enterprise_first_deploy_repo.load_payload(build_record)
        self.assertEqual(build_payload["status"], self.service.STATUS_PENDING)
        self.assertEqual(build_payload["deployment_context"]["trigger"], "compose_build")
