# -*- coding: utf-8 -*-
import logging
import os
import re
import uuid
import threading
import time
from copy import deepcopy
from datetime import datetime
from urllib.parse import urlparse
from typing import Any, Dict, List, Optional, Tuple

import requests

from console.models.main import ConsoleSysConfig
from console.repositories.first_deploy_repo import enterprise_first_deploy_repo
from console.services.telemetry import telemetry_service
from console.services.platform_first_app_service import platform_first_app_service
from console.utils.offline import is_external_telemetry_disabled, is_offline_mode
from django.db import close_old_connections, connections, transaction
from www.apiclient.regionapi import RegionInvokeApi
from www.models.main import TenantEnterprise, TenantServiceInfo, TenantServiceRelation

logger = logging.getLogger("default")
region_api = RegionInvokeApi()


class EnterpriseFirstDeployService(object):
    REPORT_URL = os.getenv("FIRST_DEPLOY_REPORT_URL", "https://log.rainbond.com/api/enterprise/first-deploy")
    PAYLOAD_VERSION = 3
    STATUS_PENDING = "pending"
    STATUS_SUCCESS = "success"
    STATUS_FAILURE = "failure"
    FINAL_STATUSES = {STATUS_SUCCESS, STATUS_FAILURE}
    STAGE_STATUS_PENDING = "pending"
    STAGE_STATUS_TIMEOUT = "timeout"
    STAGE_STATUS_SKIPPED = "skipped"
    STAGE_FINAL_STATUSES = {STATUS_SUCCESS, STATUS_FAILURE, STAGE_STATUS_TIMEOUT, STAGE_STATUS_SKIPPED}
    POLL_INTERVAL = 5
    POLL_TIMEOUT = 60 * 20
    DEPLOY_TYPE_SOURCE_CODE = "source_code"
    DEPLOY_TYPE_APP_MARKET = "app_market"
    DEPLOY_TYPE_IMAGE = "image"
    DEPLOY_TYPE_DATABASE = "database"
    DEPLOY_TYPE_VIRTUAL_MACHINE = "virtual_machine"
    DEPLOY_TYPE_K8S_RESOURCE = "k8s_resource"
    DEPLOY_TYPE_YAML = "yaml"
    DEPLOY_TYPE_HELM = "helm"
    DEPLOY_TYPE_DOCKER_COMPOSE = "docker_compose"
    REPORT_TYPE_FIRST_DEPLOY = "first_deploy"
    REPORT_TYPE_DEPLOY_ATTEMPT = "deploy_attempt"
    CREATION_TRIGGERS = frozenset((
        "create_and_deploy", "compose_build", "vm_create",
        "market_install", "kubeblocks_create", "source_auto_create", "package_auto_create",
    ))
    FAILURE_STAGE_PREFLIGHT = "preflight"
    FAILURE_STAGE_SOURCE_CHECK = "source_check"
    FAILURE_STAGE_BUILD = "build"
    FAILURE_STAGE_RUNTIME = "runtime"
    FAILURE_STAGE_UNKNOWN = "unknown"
    FAILURE_CATEGORY_SOURCE_FETCH_TIMEOUT = "source_fetch_timeout"
    FAILURE_CATEGORY_SOURCE_AUTH_FAILED = "source_auth_failed"
    FAILURE_CATEGORY_SOURCE_REPO_UNREACHABLE = "source_repo_unreachable"
    FAILURE_CATEGORY_SOURCE_BRANCH_MISSING = "source_branch_missing"
    FAILURE_CATEGORY_COMPILE_FAILED = "compile_failed"
    FAILURE_CATEGORY_IMAGE_PULL_FAILED = "image_pull_failed"
    FAILURE_CATEGORY_IMAGE_PUSH_FAILED = "image_push_failed"
    FAILURE_CATEGORY_VERSION_INFO_FAILED = "version_info_failed"
    FAILURE_CATEGORY_RUNTIME_TIMEOUT = "runtime_timeout"
    FAILURE_CATEGORY_POD_CRASH_LOOP = "pod_crash_loop"
    FAILURE_CATEGORY_RESOURCE_INSUFFICIENT = "resource_insufficient"
    FAILURE_CATEGORY_PVC_UNBOUND = "pvc_unbound"
    FAILURE_CATEGORY_NO_AVAILABLE_NODES = "no_available_nodes"
    FAILURE_CATEGORY_UNKNOWN = "unknown"
    LOG_COLLECT_STATUS_COLLECTED = "event_log_collected"
    LOG_COLLECT_STATUS_EMPTY_AFTER_RETRY = "event_log_empty_after_retry"
    LOG_COLLECT_STATUS_API_ERROR = "event_log_api_error"
    LOG_COLLECT_STATUS_NO_EVENT_ID = "no_event_id"
    LOG_COLLECT_STATUS_PROVIDED = "provided"
    EVENT_LOG_FALLBACK_LEVELS = ("debug", "info", "error")
    MAX_FAILURE_EVENTS = 20
    MAX_FAILURE_LOG_LINES = 50
    MAX_BUILD_FAILURE_LOG_LINES = 1000
    MAX_FAILURE_LOG_LINE_LENGTH = 4096
    MAX_FAILURE_REASON_LENGTH = 1024
    RUNTIME_OBSERVE_WINDOW = 60
    READINESS_FINAL_OBSERVE_WINDOW = 180
    DECISION_RULE_VERSION = "runtime-readiness-v2"
    MAX_DEPENDENCY_SNAPSHOT = 10
    BUILD_FAILURE_LOG_WAIT_WINDOW = 60
    COMPILE_FAILURE_LOG_WAIT_WINDOW = 180
    BUILD_FAILURE_LOG_RETRY_INTERVAL = 5
    RUNTIME_EVENT_QUERY_SIZE = 20
    RESUME_INTERVAL = 15
    BUILD_OPT_KEYWORDS = ("build", "slug", "package")
    RUNTIME_OPT_KEYWORDS = ("start", "deploy", "upgrade", "rollback", "restart", "run")
    POD_RUNTIME_FAILURE_REASONS = {
        "imagepullbackoff",
        "errimagepull",
        "crashloopbackoff",
        "createcontainerconfigerror",
        "oomkilled",
        "containerexiterror",
        "abnormalexited",
        "readinessprobefailed",
        "livenessprobefailed",
        "startupprobefailure",
        "failedscheduling",
    }
    RUNTIME_FAILURE_OPT_TYPES = {
        "containerexiterror",
        "crashloopbackoff",
        "oomkilled",
        "abnormalexited",
        "livenessprobefailed",
        "readinessprobefailed",
        "imagepullbackoff",
        "createcontainerconfigerror",
        "evicted",
        "readinessunhealthy",
        "startupprobefailure",
        "livenessrestart",
        "initiating",
    }
    RUNTIME_POD_READY = "ready"
    RUNTIME_POD_HARD_FAIL = "hard_fail"
    RUNTIME_POD_PROBE_WAIT = "probe_wait"
    RUNTIME_POD_INIT_WAIT = "init_wait"
    RUNTIME_POD_NOT_READY = "not_ready"
    RUNTIME_POD_NO_POD = "no_pod"
    RUNTIME_POD_QUERY_ERROR = "query_error"
    RUNTIME_WAITING_POD_STATES = {RUNTIME_POD_PROBE_WAIT, RUNTIME_POD_INIT_WAIT, RUNTIME_POD_QUERY_ERROR}
    RUNTIME_HARD_FAILURE_REASONS = {
        "imagepullbackoff", "errimagepull", "crashloopbackoff", "createcontainerconfigerror", "oomkilled",
        "containerexiterror", "abnormalexited", "evicted",
    }
    DEPENDENCY_SNAPSHOT_STATUSES = {"RUNNING", "INITIATING", "PENDING", "UNHEALTHY", "ABNORMAL", "UNKNOWN"}
    RESOURCE_INSUFFICIENT_RE = re.compile(
        r"\binsufficient\s+(?:cpu(?![-\w])|memory(?![-\w])|pods(?![-\w])|ephemeral-storage(?![-\w])|"
        r"hugepages-[\w-]+|[\w.-]+/[\w.-]+)(?=$|[\s.,;:])", re.IGNORECASE)
    RESOURCE_INSUFFICIENT_CN_RE = re.compile(r"(?<!非)资源不足")
    RESOURCE_INSUFFICIENT_CN_NEGATION_RE = re.compile(r"(?:非|不是|并不是|未发现)资源不足")
    SENSITIVE_QUOTED_ASSIGNMENT_RE = re.compile(
        r"\b((?:password|passwd|pwd|token|secret|authorization|api[_-]?key))(\s*[:=]\s*)([\"'])(.*?)(\3)",
        re.IGNORECASE)
    SENSITIVE_BARE_ASSIGNMENT_RE = re.compile(
        r"\b((?:password|passwd|pwd|token|secret|authorization|api[_-]?key))(\s*[:=]\s*)([^,\s\"';&]+)",
        re.IGNORECASE)
    AUTH_TOKEN_RE = re.compile(r"\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
    URL_CREDENTIAL_RE = re.compile(r"(https?://)[^:/\s]+:[^@\s]+@", re.IGNORECASE)

    def __init__(self) -> None:
        self._running_keys = set()  # type: set
        self._reporting_keys = set()  # type: set
        self._environment_collecting_keys = set()  # type: set
        self._memory_payloads = {}  # type: Dict[str, dict]
        self._lock = threading.Lock()
        self.report_async = True
        if not is_offline_mode() and os.getenv("DISABLE_FIRST_DEPLOY_SWEEPER") != "1":
            sweeper = threading.Thread(target=self._resume_pending_trackers_loop)
            sweeper.daemon = True
            sweeper.start()

    def begin_tracking(self,
                       enterprise_id: str,
                       tenant_name: str,
                       region_name: str,
                       deploy_type: str,
                       operator: str = "",
                       source_language: str = "",
                       service_id: str = "",
                       service_alias: str = "",
                       service: Any = None,
                       trigger: str = "",
                       app_context: Optional[dict] = None,
                       workload_context: Optional[dict] = None,
                       attempt_id: str = "") -> Optional[dict]:
        if is_offline_mode():
            return None
        existing_record = enterprise_first_deploy_repo.get_by_enterprise_id(enterprise_id)
        if existing_record:
            existing = enterprise_first_deploy_repo.load_payload(existing_record)
            if self._first_deploy_finished(existing):
                self._report_if_needed(existing_record, existing, async_report=True)
                return None
            if existing.get("status") == self.STATUS_PENDING and not existing.get("event_ids") and self._is_expired(existing):
                self._set_stage_failure(existing, self.FAILURE_STAGE_BUILD)
                self._complete_tracking(existing_record, existing, self.STATUS_FAILURE)
            self._report_if_needed(existing_record, existing, async_report=True)
            if existing.get("status") == self.STATUS_PENDING and existing.get("event_ids"):
                transaction.on_commit(lambda: self._start_sync_thread(existing_record.key, tenant_name, region_name))
            return None

        payload = self._build_payload(
            enterprise_id=enterprise_id,
            tenant_name=tenant_name,
            region_name=region_name,
            deploy_type=deploy_type,
            operator=operator,
            source_language=source_language,
            service_id=service_id,
            service_alias=service_alias,
            service=service,
            trigger=trigger,
            app_context=app_context,
            workload_context=workload_context,
            attempt_id=attempt_id,
        )
        payload["instance_deployed_before_tracking"] = self._instance_deployed_before_tracking()
        record, created = enterprise_first_deploy_repo.create_if_absent(enterprise_id, payload)
        if not created:
            existing = enterprise_first_deploy_repo.load_payload(record)
            if self._first_deploy_finished(existing):
                self._report_if_needed(record, existing, async_report=True)
                return None
            if existing.get("status") == self.STATUS_PENDING and not existing.get("event_ids") and self._is_expired(existing):
                self._set_stage_failure(existing, self.FAILURE_STAGE_BUILD)
                self._complete_tracking(record, existing, self.STATUS_FAILURE)
            self._report_if_needed(record, existing, async_report=True)
            if existing.get("status") == self.STATUS_PENDING and existing.get("event_ids"):
                transaction.on_commit(lambda: self._start_sync_thread(record.key, tenant_name, region_name))
            return None
        tracker = {
            "enterprise_id": enterprise_id,
            "key": record.key,
            "tenant_name": tenant_name,
            "region_name": region_name,
            "service_id": payload.get("deployment_context", {}).get("service_id") or "",
            "service_alias": payload.get("deployment_context", {}).get("service_alias") or "",
        }
        transaction.on_commit(lambda: self._start_environment_collect_thread(record.key, enterprise_id, region_name))
        return tracker

    def begin_deploy_attempt_tracking(self,
                                      enterprise_id: str,
                                      tenant_name: str,
                                      region_name: str,
                                      deploy_type: str,
                                      operator: str = "",
                                      source_language: str = "",
                                      service_id: str = "",
                                      service_alias: str = "",
                                      service: Any = None,
                                      trigger: str = "",
                                      app_context: Optional[dict] = None,
                                      workload_context: Optional[dict] = None,
                                      attempt_id: str = "",
                                      instance_deployed_before_tracking: Optional[bool] = None) -> Optional[dict]:
        if is_offline_mode():
            return None
        payload = self._build_payload(
            enterprise_id=enterprise_id,
            tenant_name=tenant_name,
            region_name=region_name,
            deploy_type=deploy_type,
            operator=operator,
            source_language=source_language,
            service_id=service_id,
            service_alias=service_alias,
            service=service,
            trigger=trigger,
            app_context=app_context,
            workload_context=workload_context,
            attempt_id=attempt_id,
            report_type=self.REPORT_TYPE_DEPLOY_ATTEMPT,
            is_first_deploy=False,
        )
        if instance_deployed_before_tracking is None:
            existing_record = enterprise_first_deploy_repo.get_by_enterprise_id(enterprise_id)
            existing_payload = enterprise_first_deploy_repo.load_payload(existing_record) if existing_record else None
            instance_deployed_before_tracking = self._instance_deployed_before_tracking(existing_payload)
        payload["instance_deployed_before_tracking"] = instance_deployed_before_tracking
        record, _ = enterprise_first_deploy_repo.create_attempt(enterprise_id, payload)
        if not record:
            return None
        tracker = {
            "enterprise_id": enterprise_id,
            "key": record.key,
            "tenant_name": tenant_name,
            "region_name": region_name,
            "service_id": payload.get("deployment_context", {}).get("service_id") or "",
            "service_alias": payload.get("deployment_context", {}).get("service_alias") or "",
        }
        transaction.on_commit(lambda: self._start_environment_collect_thread(record.key, enterprise_id, region_name))
        return tracker

    def begin_deploy_tracking(self,
                              enterprise_id: str,
                              tenant_name: str,
                              region_name: str,
                              deploy_type: str,
                              operator: str = "",
                              source_language: str = "",
                              service_id: str = "",
                              service_alias: str = "",
                              service: Any = None,
                              trigger: str = "",
                              app_context: Optional[dict] = None,
                              workload_context: Optional[dict] = None,
                              attempt_id: str = "") -> Optional[dict]:
        if is_offline_mode():
            return None
        existing_record = enterprise_first_deploy_repo.get_by_enterprise_id(enterprise_id)
        if existing_record:
            existing = enterprise_first_deploy_repo.load_payload(existing_record)
            if self._first_deploy_finished(existing):
                self._report_if_needed(existing_record, existing, async_report=True)
                logger.info(
                    "deploy diagnostic tracking selected deploy_attempt: enterprise_id_empty=%s tenant=%s "
                    "region=%s deploy_type=%s trigger=%s service_id=%s",
                    not bool(enterprise_id),
                    tenant_name,
                    region_name,
                    deploy_type,
                    trigger,
                    service_id or getattr(service, "service_id", "") or "",
                )
                return self.begin_deploy_attempt_tracking(
                    enterprise_id=enterprise_id,
                    tenant_name=tenant_name,
                    region_name=region_name,
                    deploy_type=deploy_type,
                    operator=operator,
                    source_language=source_language,
                    service_id=service_id,
                    service_alias=service_alias,
                    service=service,
                    trigger=trigger,
                    app_context=app_context,
                    workload_context=workload_context,
                    attempt_id=attempt_id,
                    instance_deployed_before_tracking=self._instance_deployed_before_tracking(existing),
                )
        logger.info(
            "deploy diagnostic tracking selected first_deploy: enterprise_id_empty=%s tenant=%s "
            "region=%s deploy_type=%s trigger=%s service_id=%s",
            not bool(enterprise_id),
            tenant_name,
            region_name,
            deploy_type,
            trigger,
            service_id or getattr(service, "service_id", "") or "",
        )
        return self.begin_tracking(
            enterprise_id=enterprise_id,
            tenant_name=tenant_name,
            region_name=region_name,
            deploy_type=deploy_type,
            operator=operator,
            source_language=source_language,
            service_id=service_id,
            service_alias=service_alias,
            service=service,
            trigger=trigger,
            app_context=app_context,
            workload_context=workload_context,
            attempt_id=attempt_id,
        )

    def safe_begin_tracking(self, *args: Any, **kwargs: Any) -> Optional[dict]:
        try:
            return self.begin_tracking(*args, **kwargs)
        except Exception as exc:
            logger.debug("begin deploy diagnostic tracking failed: %s", exc)
            return None

    def safe_begin_deploy_tracking(self, *args: Any, **kwargs: Any) -> Optional[dict]:
        try:
            return self.begin_deploy_tracking(*args, **kwargs)
        except Exception as exc:
            logger.warning("begin deploy diagnostic tracking failed: %s", exc)
            return None

    def safe_begin_deploy_attempt_tracking(self, *args: Any, **kwargs: Any) -> Optional[dict]:
        try:
            return self.begin_deploy_attempt_tracking(*args, **kwargs)
        except Exception as exc:
            logger.warning("begin deploy attempt diagnostic tracking failed: %s", exc)
            return None

    def safe_bind_events(self, tracker: Optional[dict], *args: Any, **kwargs: Any) -> None:
        try:
            self.bind_events(tracker, *args, **kwargs)
        except Exception as exc:
            logger.warning("bind deploy diagnostic events failed: %s", exc)

    def safe_mark_success(self, tracker: Optional[dict]) -> None:
        try:
            self.mark_success(tracker)
        except Exception as exc:
            logger.debug("mark deploy diagnostic success failed: %s", exc)

    def safe_mark_failure(self, tracker: Optional[dict], reason: str = "", failure_stage: str = "") -> None:
        try:
            self.mark_failure(tracker, reason=reason, failure_stage=failure_stage)
        except Exception as exc:
            logger.warning("mark deploy diagnostic failure failed: %s", exc)

    def safe_report_source_check_failure(self, *args: Any, **kwargs: Any) -> None:
        try:
            kwargs.setdefault("async_report", True)
            self.report_source_check_failure(*args, **kwargs)
        except Exception as exc:
            logger.debug("report source check diagnostic failed: %s", exc)

    def report_source_check_failure(
            self,
            enterprise_id: str,
            tenant_name: str,
            region_name: str,
            reason: str,
            service: Any = None,
            operator: str = "",
            app_context: Optional[dict] = None,
            source_context: Optional[dict] = None,
            async_report: bool = False) -> None:
        if is_offline_mode():
            return
        existing_record = enterprise_first_deploy_repo.get_by_enterprise_id(enterprise_id)
        if existing_record:
            existing = enterprise_first_deploy_repo.load_payload(existing_record)
            if self._first_deploy_finished(existing):
                self._report_if_needed(existing_record, existing, async_report=async_report)
                return
            record = existing_record
        else:
            record = None
        payload = self._build_payload(
            enterprise_id=enterprise_id,
            tenant_name=tenant_name,
            region_name=region_name,
            deploy_type=self.DEPLOY_TYPE_SOURCE_CODE,
            operator=operator,
            source_language=getattr(service, "language", "") or "",
            service_id=getattr(service, "service_id", "") or "",
            service_alias=getattr(service, "service_alias", "") or "",
            service=service,
            trigger=self.FAILURE_STAGE_SOURCE_CHECK,
            app_context=self._merge_source_context(enterprise_id, app_context or {}, source_context or {}),
        )
        source_check_id = (source_context or {}).get("check_uuid")
        if source_check_id:
            payload["deployment_context"]["deploy_attempt_id"] = str(source_check_id)
        failed_event = self._build_source_check_event(payload, reason, source_context or {})
        payload["event_ids"] = [failed_event["event_id"]] if failed_event.get("event_id") else []
        payload["service_ids"] = (
            [failed_event["service_id"]] if failed_event.get("service_id") else payload.get("service_ids", []))
        self._set_stage_failure(
            payload,
            self.FAILURE_STAGE_SOURCE_CHECK,
            failed_events=[failed_event],
            reason=reason,
            failure_logs=[self._build_source_check_diagnostic_log(payload, failed_event, reason)])
        payload["status"] = self.STATUS_FAILURE
        payload["finished_at"] = self._now()
        if record is None:
            record, created = enterprise_first_deploy_repo.create_if_absent(enterprise_id, payload)
            if not created:
                existing = enterprise_first_deploy_repo.load_payload(record)
                if self._first_deploy_finished(existing):
                    return
        else:
            enterprise_first_deploy_repo.update_payload(record, payload)
        self._report_if_needed(record, payload, async_report=async_report)

    def _resume_legacy_enterprise_record(self, enterprise_id: str, tenant_name: str, region_name: str) -> None:
        record = enterprise_first_deploy_repo.get_by_enterprise_id(enterprise_id)
        if not record:
            return
        payload = enterprise_first_deploy_repo.load_payload(record)
        if payload.get("status") == self.STATUS_PENDING and not payload.get("event_ids") and self._is_expired(payload):
            self._set_stage_failure(payload, self.FAILURE_STAGE_BUILD)
            self._complete_tracking(record, payload, self.STATUS_FAILURE)
        self._report_if_needed(record, payload, async_report=True)
        if payload.get("status") == self.STATUS_PENDING and payload.get("event_ids"):
            transaction.on_commit(lambda: self._start_sync_thread(record.key, tenant_name, region_name))

    def _first_deploy_finished(self, payload: dict) -> bool:
        return payload.get("status") in self.FINAL_STATUSES

    def _save_memory_payload(self, key: str, payload: dict) -> None:
        with self._lock:
            self._memory_payloads[key] = payload

    def _load_memory_payload(self, key: str) -> Optional[dict]:
        with self._lock:
            return self._memory_payloads.get(key)

    def _forget_memory_payload(self, key: str) -> None:
        with self._lock:
            self._memory_payloads.pop(key, None)

    def _load_tracker_payload(self, tracker: dict) -> Tuple[Optional[ConsoleSysConfig], dict]:
        key = tracker.get("key", "")
        if tracker.get("memory_only"):
            payload = tracker.get("payload") or self._load_memory_payload(key) or {}
            if payload and not tracker.get("payload"):
                tracker["payload"] = payload
            return None, payload
        record = (
            enterprise_first_deploy_repo.get_by_key(key)
            or enterprise_first_deploy_repo.get_by_enterprise_id(tracker["enterprise_id"]))
        if not record:
            return None, {}
        return record, enterprise_first_deploy_repo.load_payload(record)

    def _save_tracking_payload(self, record: Optional[ConsoleSysConfig], payload: dict, key: str = "") -> None:
        if record:
            enterprise_first_deploy_repo.update_payload(record, payload)
            return
        if key:
            self._save_memory_payload(key, payload)

    def bind_events(self,
                    tracker: Optional[dict],
                    event_ids: Any,
                    service_ids: Any = None,
                    service_alias: Optional[str] = None,
                    service_aliases: Any = None) -> None:
        if not tracker:
            return
        record, payload = self._load_tracker_payload(tracker)
        key = tracker.get("key", "")
        if not payload:
            return
        if payload.get("status") in self.FINAL_STATUSES:
            self._report_if_needed(record, payload, key=key)
            return

        event_ids = [str(event_id) for event_id in (event_ids or []) if event_id]
        payload["event_ids"] = sorted(set(event_ids))
        payload["terminal_event_eligible"] = bool(event_ids)
        if event_ids:
            payload["build_event_id"] = event_ids[0]
        tracker_service_id = str(tracker.get("service_id") or "")
        if tracker_service_id and tracker_service_id not in payload.get("service_ids", []):
            payload.setdefault("service_ids", []).append(tracker_service_id)
        for sid in (service_ids or []):
            sid = str(sid)
            if sid and sid not in payload.get("service_ids", []):
                payload.setdefault("service_ids", []).append(sid)
        if service_alias and not payload.get("service_alias"):
            payload["service_alias"] = service_alias
        if service_aliases and not payload.get("service_aliases"):
            payload["service_aliases"] = [str(a) for a in service_aliases if a]
        if not payload["event_ids"]:
            self._mark_stage_success(payload, self.FAILURE_STAGE_BUILD, service_id=tracker_service_id)
            self._mark_stage_success(payload, self.FAILURE_STAGE_RUNTIME, service_id=tracker_service_id)
            payload["terminal_event_eligible"] = False
            self._complete_tracking(record, payload, self.STATUS_SUCCESS, key=key)
            return

        sync_key = key
        if not sync_key and record:
            sync_key = record.key
        if not sync_key:
            return
        self._save_tracking_payload(record, payload, key=sync_key)
        logger.info(
            "deploy diagnostic events bound: report_type=%s tenant=%s region=%s deploy_type=%s "
            "deploy_attempt_id=%s event_count=%s service_id=%s",
            payload.get("report_type"),
            payload.get("tenant_name"),
            payload.get("region_name"),
            payload.get("deploy_type"),
            (payload.get("deployment_context") or {}).get("deploy_attempt_id"),
            len(event_ids),
            tracker_service_id,
        )
        self._report_deploy_attempt_dispatch_success(payload, event_ids, tracker_service_id)
        transaction.on_commit(lambda: self._start_sync_thread(sync_key, tracker["tenant_name"], tracker["region_name"]))

    def mark_success(self, tracker: Optional[dict]) -> None:
        if not tracker:
            return
        record, payload = self._load_tracker_payload(tracker)
        key = tracker.get("key", "")
        if not payload:
            return
        if payload.get("status") in self.FINAL_STATUSES:
            self._report_if_needed(record, payload, key=key)
            return
        self._mark_stage_success(payload, self.FAILURE_STAGE_BUILD)
        self._mark_stage_success(payload, self.FAILURE_STAGE_RUNTIME)
        payload["terminal_event_eligible"] = False
        self._complete_tracking(record, payload, self.STATUS_SUCCESS, key=key)

    def mark_failure(self, tracker: Optional[dict], reason: str = "", failure_stage: str = "") -> None:
        if not tracker:
            return
        record, payload = self._load_tracker_payload(tracker)
        key = tracker.get("key", "")
        if not payload:
            return
        if payload.get("status") in self.FINAL_STATUSES:
            self._report_if_needed(record, payload, key=key)
            return
        stage = self._normalize_stage(failure_stage)
        self._set_stage_failure(
            payload,
            stage,
            tenant_name=payload.get("tenant_name"),
            region_name=payload.get("region_name"),
            reason=reason)
        self._complete_tracking(record, payload, self.STATUS_FAILURE, key=key)

    def sync_once(self, enterprise_id: str, tenant_name: str, region_name: str) -> Optional[str]:
        record = enterprise_first_deploy_repo.get_by_enterprise_id(enterprise_id)
        if not record:
            return None
        payload = enterprise_first_deploy_repo.load_payload(record)
        return self._sync_record(record, payload, tenant_name, region_name)

    def _build_payload(self,
                       enterprise_id: str,
                       tenant_name: str,
                       region_name: str,
                       deploy_type: str,
                       operator: str = "",
                       source_language: str = "",
                       service_id: str = "",
                       service_alias: str = "",
                       service: Any = None,
                       trigger: str = "",
                       app_context: Optional[dict] = None,
                       environment_context: Optional[dict] = None,
                       workload_context: Optional[dict] = None,
                       report_type: str = REPORT_TYPE_FIRST_DEPLOY,
                       is_first_deploy: bool = True,
                       attempt_id: str = "") -> dict:
        enterprise = TenantEnterprise.objects.filter(enterprise_id=enterprise_id).first()
        service_id = service_id or getattr(service, "service_id", "") or ""
        service_alias = service_alias or getattr(service, "service_alias", "") or ""
        service_source = getattr(service, "service_source", "") or self._service_source_from_deploy_type(deploy_type)
        component_name = getattr(service, "service_cname", "") or ""
        built_app_context = self._build_app_context(enterprise_id, app_context or {}, component_name)
        built_workload_context = self._build_workload_context(service, workload_context or {})
        attempt_id, attempt_id_source = self._normalize_attempt_id(attempt_id)
        payload = {
            "enterprise_id": enterprise_id,
            "enterprise_name": self._get_enterprise_name(enterprise),
            "deploy_type": deploy_type,
            "source_language": source_language if deploy_type == self.DEPLOY_TYPE_SOURCE_CODE else "",
            "payload_version": self.PAYLOAD_VERSION,
            "report_type": report_type,
            "is_first_deploy": is_first_deploy,
            "deployment_context": {
                "deploy_attempt_id": attempt_id,
                "attempt_id_source": attempt_id_source,
                "trigger": trigger or "deploy",
                "deploy_type": deploy_type,
                "service_source": service_source,
                "service_id": service_id,
                "service_alias": service_alias,
                "component_name_hash": self._hash_identifier(enterprise_id, component_name) if component_name else "",
            },
            "app_context": built_app_context,
            "environment_context": environment_context or {"collect_status": "pending"},
            "workload_context": built_workload_context,
            "status": self.STATUS_PENDING,
            "reported": False,
            "reported_at": "",
            "started_at": self._now(),
            "finished_at": "",
            "tenant_name": tenant_name,
            "region_name": region_name,
            "operator": operator or "",
            "event_ids": [],
            "service_ids": [service_id] if service_id else [],
            "service_alias": service_alias or "",
            "service_aliases": [],
            "build_status": self.STAGE_STATUS_PENDING,
            "build_started_at": self._now(),
            "build_finished_at": "",
            "build_event_id": "",
            "build_success_events": [],
            "build_failure_reason": "",
            "build_failure_events": [],
            "build_failure_logs": [],
            "runtime_status": self.STAGE_STATUS_PENDING,
            "runtime_started_at": "",
            "runtime_finished_at": "",
            "runtime_event_id": "",
            "runtime_success_events": [],
            "runtime_failure_reason": "",
            "runtime_failure_events": [],
            "runtime_failure_logs": [],
            "runtime_watch_started_at": "",
            "failure_stage": "",
            "failure_reason": "",
            "failure_category": "",
            "log_collect_status": "",
            "success_events": [],
            "failure_events": [],
            "failure_logs": [],
            "terminal_event_eligible": False,
        }
        return payload

    @staticmethod
    def get_attempt_id_from_request(request: Any) -> str:
        headers = getattr(request, "headers", None)
        if headers:
            return headers.get("X-Rainbond-Attempt-Id", "")
        return getattr(request, "META", {}).get("HTTP_X_RAINBOND_ATTEMPT_ID", "")

    @staticmethod
    def _normalize_attempt_id(attempt_id: Any) -> Tuple[str, str]:
        try:
            return str(uuid.UUID(str(attempt_id))), "frontend"
        except (ValueError, TypeError, AttributeError):
            return str(uuid.uuid4()), "backend"

    def _merge_source_context(self, enterprise_id: str, app_context: dict, source_context: dict) -> dict:
        if not source_context:
            return app_context
        merged = dict(app_context or {})
        merged["source_context"] = self._sanitize_source_context(enterprise_id, source_context)
        return merged

    def _sanitize_source_context(self, enterprise_id: str, source_context: dict) -> dict:
        git_url = source_context.get("git_url") or ""
        parsed = urlparse(git_url)
        sanitized = {
            "server_type": source_context.get("server_type", ""),
            "code_version": source_context.get("code_version", ""),
            "check_uuid": source_context.get("check_uuid", ""),
            "repo_host": parsed.hostname or parsed.netloc or "",
        }
        if git_url:
            sanitized["repo_url_hash"] = self._hash_identifier(enterprise_id, git_url)
        return sanitized

    def _build_source_check_event(self, payload: dict, reason: str, source_context: dict) -> dict:
        deployment_context = payload.get("deployment_context") or {}
        source_context = self._sanitize_source_context(payload.get("enterprise_id") or "", source_context)
        return {
            "event_id": source_context.get("check_uuid") or deployment_context.get("deploy_attempt_id", ""),
            "service_id": deployment_context.get("service_id", ""),
            "opt_type": "source-check",
            "status": self.STATUS_FAILURE,
            "final_status": "complete",
            "message": self._shrink_text(reason, self.MAX_FAILURE_REASON_LENGTH),
            "reason": self._shrink_text(reason, self.MAX_FAILURE_REASON_LENGTH),
            "start_time": payload.get("started_at", ""),
            "end_time": self._now(),
            "source_context": source_context,
        }

    def _build_source_check_diagnostic_log(self, payload: dict, event: dict, reason: str) -> dict:
        deployment_context = payload.get("deployment_context") or {}
        source_context = event.get("source_context") or {}
        parts = [
            "failure_stage={}".format(self.FAILURE_STAGE_SOURCE_CHECK),
            "failure_category={}".format(self._detect_source_check_category(reason)),
            "component_alias={}".format(deployment_context.get("service_alias", "")),
            "repo_host={}".format(source_context.get("repo_host", "")),
            "code_version={}".format(source_context.get("code_version", "")),
            "reason={}".format(self._shrink_text(reason, self.MAX_FAILURE_REASON_LENGTH)),
        ]
        return {
            "stage": self.FAILURE_STAGE_SOURCE_CHECK,
            "event_id": event.get("event_id", ""),
            "source": "source_check",
            "failure_category": self._detect_source_check_category(reason),
            "log_collect_status": self.LOG_COLLECT_STATUS_PROVIDED,
            "truncated": False,
            "lines": [{"time": "", "message": "; ".join(parts)}],
        }

    def _sync_record(self, record: Optional[ConsoleSysConfig], payload: dict, tenant_name: str,
                     region_name: str, key: str = "") -> Optional[str]:
        if payload.get("status") in self.FINAL_STATUSES:
            self._report_if_needed(record, payload, key=key)
            return payload.get("status")

        event_ids = payload.get("event_ids") or []  # type: list
        if not event_ids:
            return None

        try:
            body = region_api.get_tenant_events(region_name, tenant_name, event_ids)
        except Exception as e:
            logger.exception("sync first deploy status failed: %s", e)
            return None

        # NOTE: potential latent None-bug — region_api.get_tenant_events returns
        # Optional[Dict]; if body is None this raises AttributeError at runtime
        # (currently unguarded). Preserving behavior, not fixing.
        events = body.get("list") or []  # type: ignore[union-attr]
        status_map = {}  # type: Dict[str, Any]
        for event in events:
            event_id = event.get("EventID") or event.get("event_id")
            status = event.get("Status") or event.get("status")
            if event_id and status:
                status_map[str(event_id)] = status

        normalized_events = [self._normalize_event_data(event) for event in events]
        component_results = self._component_build_results(normalized_events)
        if component_results:
            payload["component_build_results"] = component_results
        failed_events = [
            event for event in normalized_events
            if event.get("status") in (self.STATUS_FAILURE, "timeout")
        ]
        if failed_events:
            self._set_stage_failure(payload, self.FAILURE_STAGE_BUILD, tenant_name, region_name, failed_events=failed_events)
            self._complete_tracking(record, payload, self.STATUS_FAILURE, key=key)
            return self.STATUS_FAILURE

        if not status_map:
            if payload.get("build_status") == self.STATUS_SUCCESS:
                runtime_status = self._inspect_runtime_status(record, payload, tenant_name, region_name)
                if runtime_status == self.STATUS_FAILURE:
                    self._complete_tracking(record, payload, self.STATUS_FAILURE, key=key)
                    return self.STATUS_FAILURE
                if runtime_status == self.STATUS_SUCCESS:
                    self._complete_tracking(record, payload, self.STATUS_SUCCESS, key=key)
                    return self.STATUS_SUCCESS
                if payload.pop("runtime_observation_updated", False):
                    self._save_tracking_payload(record, payload, key=key)
            return None

        if len(status_map) < len(set(event_ids)):
            return None

        normalized = set(status_map.values())
        if normalized == {self.STATUS_SUCCESS}:
            build_service_id = self._merge_service_ids(payload, events)
            success_events = [
                event for event in normalized_events
                if event.get("status") == self.STATUS_SUCCESS
            ]
            if payload.get("build_status") == self.STAGE_STATUS_PENDING:
                self._mark_stage_success(
                    payload,
                    self.FAILURE_STAGE_BUILD,
                    event_id=payload.get("build_event_id") or (event_ids[0] if event_ids else ""),
                    service_id=build_service_id,
                    success_events=success_events)
                payload["runtime_started_at"] = self._now()
                payload["runtime_watch_started_at"] = payload["runtime_started_at"]
                self._save_tracking_payload(record, payload, key=key)
                return None

            runtime_status = self._inspect_runtime_status(record, payload, tenant_name, region_name)
            if runtime_status == self.STATUS_FAILURE:
                self._complete_tracking(record, payload, self.STATUS_FAILURE, key=key)
                return self.STATUS_FAILURE
            if runtime_status is None:
                if payload.pop("runtime_observation_updated", False):
                    self._save_tracking_payload(record, payload, key=key)
                return None
            self._complete_tracking(record, payload, self.STATUS_SUCCESS, key=key)
            return self.STATUS_SUCCESS

        if "timeout" in normalized:
            self._set_stage_failure(
                payload, self.FAILURE_STAGE_BUILD, tenant_name, region_name, stage_status=self.STAGE_STATUS_TIMEOUT)
            self._complete_tracking(record, payload, self.STATUS_FAILURE, key=key)
            return self.STATUS_FAILURE

        return None

    def _complete_tracking(self, record: Optional[ConsoleSysConfig], payload: dict, status: str, key: str = "") -> None:
        for runtime_key in (
                "runtime_component_observed", "runtime_observation_updated", "runtime_component_states",
                "runtime_component_diagnostics", "runtime_query_errors"):
            payload.pop(runtime_key, None)
        payload["status"] = status
        payload["finished_at"] = self._now()
        self._save_tracking_payload(record, payload, key=key)
        self._report_if_needed(
            record,
            payload,
            async_report=payload.get("report_type") != self.REPORT_TYPE_DEPLOY_ATTEMPT,
            key=key)
        self._schedule_posthog_terminal_events(payload, status)

    def _schedule_posthog_terminal_events(self, payload: dict, status: str) -> None:
        snapshot = deepcopy(payload)
        transaction.on_commit(lambda: self._track_posthog_terminal_events(snapshot, status))

    def _track_posthog_terminal_events(self, payload: dict, status: str) -> None:
        try:
            deployment_context = payload.get("deployment_context") or {}
            attempt_id = deployment_context.get("deploy_attempt_id") or ""
            if not attempt_id or not payload.get("terminal_event_eligible"):
                return
            if deployment_context.get("trigger") not in self.CREATION_TRIGGERS:
                return

            build_status = payload.get("build_status")
            if build_status in self.FINAL_STATUSES | {self.STAGE_STATUS_TIMEOUT}:
                self._track_component_build_results(payload, attempt_id)

            if status == self.STATUS_SUCCESS and payload.get("runtime_status") == self.STATUS_SUCCESS:
                if self._is_existing_instance_deployment(payload):
                    telemetry_service.mark_first_app_deploy_observed()
                    return
                telemetry_service.track_first_app_deploy_success(
                    attempt_id=attempt_id,
                    deploy_type=payload.get("deploy_type") or "",
                    language=payload.get("source_language") or "",
                    attempt_id_source=deployment_context.get("attempt_id_source") or "backend",
                )
            elif status == self.STATUS_FAILURE:
                if self._is_existing_instance_deployment(payload):
                    return
                telemetry_service.track_first_app_deploy_failed(
                    attempt_id=attempt_id,
                    deploy_type=payload.get("deploy_type") or "",
                    failure_stage=payload.get("failure_stage") or "",
                    failure_category=payload.get("failure_category") or "",
                    language=payload.get("source_language") or "",
                    attempt_id_source=deployment_context.get("attempt_id_source") or "backend",
                )
        except Exception as exc:
            logger.debug("posthog terminal telemetry failed: %s", exc)

    def _track_component_build_results(self, payload: dict, attempt_id: str) -> None:
        context = payload.get("deployment_context") or {}
        results = payload.get("component_build_results") or {
            service_id: {
                "status": payload.get("build_status"),
                "error_code": payload.get("build_failure_category") or self.FAILURE_CATEGORY_UNKNOWN,
            }
            for service_id in payload.get("service_ids") or [] if service_id
        }
        for service_id, result in results.items():
            success = result.get("status") == self.STATUS_SUCCESS
            error_code = "" if success else result.get("error_code") or self.FAILURE_CATEGORY_UNKNOWN
            if result.get("status") == "timeout":
                error_code = "build_timeout"
            telemetry_service.track_first_component_build_result(
                service_id=service_id,
                attempt_id=attempt_id,
                deploy_type=payload.get("deploy_type") or "",
                language=payload.get("source_language") or "",
                success=success,
                error_code=error_code,
                attempt_id_source=context.get("attempt_id_source") or "backend",
            )

    def _is_existing_instance_deployment(self, payload: dict) -> bool:
        if "instance_deployed_before_tracking" in payload:
            return bool(payload["instance_deployed_before_tracking"])
        first_app_config = platform_first_app_service._get_config()
        if first_app_config and first_app_config.value == "1":
            return True
        if payload.get("report_type") != self.REPORT_TYPE_DEPLOY_ATTEMPT:
            return False
        record = enterprise_first_deploy_repo.get_by_enterprise_id(payload.get("enterprise_id") or "")
        if not record:
            return False
        stored = enterprise_first_deploy_repo.load_payload(record)
        return stored is not payload and stored.get("status") == self.STATUS_SUCCESS

    @staticmethod
    def _instance_deployed_before_tracking(first_deploy_payload: Optional[dict] = None) -> bool:
        config = platform_first_app_service._get_config()
        return bool(
            (config and config.value == "1")
            or (first_deploy_payload or {}).get("status") == EnterpriseFirstDeployService.STATUS_SUCCESS
        )

    def _start_sync_thread(self, key: str, tenant_name: str, region_name: str) -> None:
        with self._lock:
            if key in self._running_keys:
                return
            self._running_keys.add(key)

        worker = threading.Thread(target=self._poll_until_finished, args=(key, tenant_name, region_name))
        worker.daemon = True
        worker.start()

    def _resume_pending_trackers_loop(self) -> None:
        while True:
            try:
                close_old_connections()
                self._resume_pending_trackers_once()
            except Exception as e:
                connections.close_all()
                logger.exception("resume first deploy trackers failed: %s", e)
            time.sleep(self.RESUME_INTERVAL)

    def _resume_pending_trackers_once(self) -> None:
        for record in enterprise_first_deploy_repo.list_tracking_records():
            payload = enterprise_first_deploy_repo.load_payload(record)
            if payload.get("status") in self.FINAL_STATUSES:
                if not payload.get("reported"):
                    self._report_if_needed(record, payload, async_report=True, key=record.key)
                continue
            if payload.get("status") != self.STATUS_PENDING:
                continue
            tenant_name = payload.get("tenant_name")
            region_name = payload.get("region_name")
            if not tenant_name or not region_name:
                continue
            if not payload.get("event_ids") and not payload.get("runtime_watch_started_at"):
                continue
            self._start_sync_thread(record.key, tenant_name, region_name)

    def _poll_until_finished(self, key: str, tenant_name: str, region_name: str) -> None:
        try:
            deadline = time.time() + self.POLL_TIMEOUT
            while time.time() < deadline:
                close_old_connections()
                record = None
                payload = self._load_memory_payload(key)
                if payload is None:
                    record = enterprise_first_deploy_repo.get_by_key(key)
                    if record:
                        payload = enterprise_first_deploy_repo.load_payload(record)
                if payload is None:
                    time.sleep(self.POLL_INTERVAL)
                    continue
                self._retry_environment_collection(record, payload, key, region_name)
                try:
                    status = self._sync_record(record, payload, tenant_name, region_name, key=key)
                except Exception as e:
                    connections.close_all()
                    logger.exception("poll first deploy status failed: %s", e)
                    time.sleep(self.POLL_INTERVAL)
                    continue
                if status in self.FINAL_STATUSES:
                    return
                time.sleep(self.POLL_INTERVAL)

            close_old_connections()
            record = None
            payload = self._load_memory_payload(key)
            if payload is None:
                record = enterprise_first_deploy_repo.get_by_key(key)
                if record:
                    payload = enterprise_first_deploy_repo.load_payload(record)
            if payload is None:
                return
            if payload.get("status") == self.STATUS_PENDING:
                stage = (
                    self.FAILURE_STAGE_BUILD
                    if payload.get("build_status") == self.STAGE_STATUS_PENDING else self.FAILURE_STAGE_RUNTIME)
                self._set_stage_failure(payload, stage, stage_status=self.STAGE_STATUS_TIMEOUT)
                self._complete_tracking(record, payload, self.STATUS_FAILURE, key=key)
        finally:
            connections.close_all()
            with self._lock:
                self._running_keys.discard(key)

    @staticmethod
    def _now() -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def _day() -> str:
        return datetime.now().strftime("%Y%m%d")

    def _is_expired(self, payload: dict) -> bool:
        started_at = payload.get("started_at")
        if not started_at:
            return False
        try:
            started = datetime.strptime(started_at, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return False
        return (datetime.now() - started).total_seconds() >= self.POLL_TIMEOUT

    @staticmethod
    def _get_enterprise_name(enterprise: Optional[TenantEnterprise]) -> str:
        if not enterprise:
            return ""
        return enterprise.enterprise_alias or enterprise.enterprise_name or ""

    def _merge_service_ids(self, payload: dict, tracked_events: Any) -> str:
        service_ids = payload.get("service_ids") or []
        for event in tracked_events or []:
            service_id = (event.get("ServiceID") or event.get("service_id") or "")
            if service_id and service_id not in service_ids:
                service_ids.append(service_id)
        payload["service_ids"] = service_ids
        return service_ids[0] if service_ids else ""

    def _component_build_results(self, events: Any) -> dict:
        results = {}
        for event in events or []:
            service_id = event.get("service_id") or ""
            status = event.get("status") or ""
            if not service_id or status not in (self.STATUS_SUCCESS, self.STATUS_FAILURE, "timeout"):
                continue
            results[service_id] = {
                "status": status,
                "error_code": self._detect_failure_category(
                    self.FAILURE_STAGE_BUILD, [event], event.get("reason") or "") if status != self.STATUS_SUCCESS else "",
            }
        return results

    def _mark_stage_success(self, payload: dict, stage: str, event_id: str = "",
                            service_id: Optional[str] = "", success_events: Any = None) -> None:
        now = self._now()
        payload["payload_version"] = self.PAYLOAD_VERSION
        payload["{}_status".format(stage)] = self.STATUS_SUCCESS
        payload["{}_finished_at".format(stage)] = now
        if not payload.get("{}_started_at".format(stage)):
            payload["{}_started_at".format(stage)] = now
        if event_id:
            payload["{}_event_id".format(stage)] = event_id
        if service_id and service_id not in payload.get("service_ids", []):
            payload.setdefault("service_ids", []).append(service_id)
        compact_events = self._shrink_success_events(success_events)
        if compact_events:
            payload["{}_success_events".format(stage)] = compact_events
            existing_events = payload.get("success_events") or []
            existing_ids = set([event.get("event_id") for event in existing_events])
            for event in compact_events:
                event_id_for_merge = event.get("event_id")
                if event_id_for_merge and event_id_for_merge in existing_ids:
                    continue
                existing_events.append(event)
                if event_id_for_merge:
                    existing_ids.add(event_id_for_merge)
            payload["success_events"] = existing_events
        payload["{}_failure_reason".format(stage)] = ""
        payload["{}_failure_events".format(stage)] = []
        payload["{}_failure_logs".format(stage)] = []

    def _set_stage_failure(self,
                           payload: dict,
                           stage: str,
                           tenant_name: Optional[str] = "",
                           region_name: Optional[str] = "",
                           failed_events: Any = None,
                           reason: str = "",
                           stage_status: str = "",
                           failure_logs: Any = None) -> None:
        failed_events = failed_events or []
        now = self._now()
        payload["payload_version"] = self.PAYLOAD_VERSION
        payload["{}_status".format(stage)] = stage_status or self.STATUS_FAILURE
        payload["{}_finished_at".format(stage)] = now
        if not payload.get("{}_started_at".format(stage)):
            payload["{}_started_at".format(stage)] = now
        compact_events = self._shrink_failure_events(failed_events)
        payload["{}_failure_events".format(stage)] = compact_events
        payload["{}_failure_reason".format(stage)] = self._failure_reason_or_default(stage, failed_events, reason)
        failure_category = self._detect_failure_category(stage, compact_events, payload["{}_failure_reason".format(stage)])
        payload["{}_failure_category".format(stage)] = failure_category
        if compact_events:
            for event in compact_events:
                event["failure_category"] = failure_category
            payload["{}_event_id".format(stage)] = compact_events[0].get("event_id", "")
            service_id = compact_events[0].get("service_id", "")
            if service_id and service_id not in payload.get("service_ids", []):
                payload.setdefault("service_ids", []).append(service_id)
        if failure_logs is not None:
            payload["{}_failure_logs".format(stage)] = failure_logs
            payload["{}_log_collect_status".format(stage)] = self.LOG_COLLECT_STATUS_PROVIDED
        else:
            logs, log_collect_status = self._collect_failure_logs_with_status(
                tenant_name or payload.get("tenant_name"),
                region_name or payload.get("region_name"),
                failed_events,
                stage,
                failure_category,
                payload["{}_failure_reason".format(stage)],
                payload)
            payload["{}_failure_logs".format(stage)] = logs
            payload["{}_log_collect_status".format(stage)] = log_collect_status
        payload["failure_stage"] = stage
        payload["failure_reason"] = payload["{}_failure_reason".format(stage)]
        payload["failure_category"] = payload["{}_failure_category".format(stage)]
        payload["log_collect_status"] = payload["{}_log_collect_status".format(stage)]
        payload["failure_events"] = payload["{}_failure_events".format(stage)]
        payload["failure_logs"] = payload["{}_failure_logs".format(stage)]

    def _inspect_runtime_status(self, _record: Optional[ConsoleSysConfig], payload: dict, tenant_name: str,
                                region_name: str) -> Optional[str]:
        runtime_watch_started_at = payload.get("runtime_watch_started_at")
        if not runtime_watch_started_at:
            return None

        payload["runtime_component_states"] = {}
        payload["runtime_query_errors"] = {}
        payload["runtime_component_diagnostics"] = {}
        runtime_pod_status = self._inspect_runtime_pods(payload, tenant_name, region_name, runtime_watch_started_at)
        if runtime_pod_status == self.STATUS_FAILURE:
            return self.STATUS_FAILURE
        if runtime_pod_status == self.STATUS_SUCCESS:
            self._mark_stage_success(
                payload,
                self.FAILURE_STAGE_RUNTIME,
                service_id=(payload.get("service_ids") or [""])[0])
            return self.STATUS_SUCCESS
        if payload.get("service_alias") or payload.get("service_aliases"):
            if self._runtime_window_elapsed(runtime_watch_started_at):
                states = set((payload.get("runtime_component_states") or {}).values())
                if states & {self.RUNTIME_POD_NO_POD, self.RUNTIME_POD_NOT_READY}:
                    pass
                elif states & self.RUNTIME_WAITING_POD_STATES and not \
                        self._readiness_final_window_elapsed(runtime_watch_started_at):
                    return None
                failed_events, failure_logs, timeout_reason = self._collect_runtime_timeout_snapshot(
                    payload, tenant_name, region_name, runtime_watch_started_at)
                diagnostic = self._runtime_timeout_diagnostic(payload)
                payload["dependency_context"] = self._collect_dependency_context(payload, tenant_name, region_name)
                selected_logs = diagnostic.get("logs") if diagnostic else \
                    payload.get("runtime_failure_logs") or failure_logs
                if diagnostic and not selected_logs:
                    selected_logs = self._runtime_timeout_logs_for_component(
                        failure_logs, diagnostic.get("service_alias", ""), payload)
                self._set_stage_failure(
                    payload,
                    self.FAILURE_STAGE_RUNTIME,
                    failed_events=payload.get("runtime_failure_events") or failed_events,
                    reason=diagnostic.get("reason") or payload.get("runtime_failure_reason") or timeout_reason,
                    stage_status=self.STAGE_STATUS_TIMEOUT,
                    failure_logs=selected_logs)
                return self.STATUS_FAILURE
            return None

        runtime_failed_events = self._list_runtime_failure_events(
            tenant_name,
            region_name,
            payload.get("service_ids") or [],
            runtime_watch_started_at)
        if runtime_failed_events:
            self._set_stage_failure(
                payload,
                self.FAILURE_STAGE_RUNTIME,
                tenant_name=tenant_name,
                region_name=region_name,
                failed_events=runtime_failed_events)
            return self.STATUS_FAILURE

        if self._runtime_window_elapsed(runtime_watch_started_at):
            failed_events, failure_logs, timeout_reason = self._collect_runtime_timeout_snapshot(
                payload, tenant_name, region_name, runtime_watch_started_at)
            payload["dependency_context"] = self._collect_dependency_context(payload, tenant_name, region_name)
            self._set_stage_failure(
                payload,
                self.FAILURE_STAGE_RUNTIME,
                failed_events=payload.get("runtime_failure_events") or failed_events,
                reason=payload.get("runtime_failure_reason") or timeout_reason,
                stage_status=self.STAGE_STATUS_TIMEOUT,
                failure_logs=payload.get("runtime_failure_logs") or failure_logs)
            return self.STATUS_FAILURE
        return None

    def _collect_runtime_timeout_snapshot(self, payload: dict, tenant_name: str, region_name: str,
                                          runtime_watch_started_at: str) -> Tuple[list, list, str]:
        aliases = self._runtime_service_aliases(payload)
        service_id = self._first_service_id(payload)
        lines = []  # type: List[Dict[str, Any]]
        runtime_failed_events = self._list_runtime_failure_events(
            tenant_name,
            region_name,
            payload.get("service_ids") or [],
            runtime_watch_started_at)
        observed_pods = False
        missing_pods = False
        not_running = False
        containers_not_ready = False
        detail_unavailable = False
        query_errors = []

        if not aliases:
            reason = "runtime timeout: no service alias configured"
            lines.append({"time": "", "message": reason})
            return (
                [self._build_runtime_timeout_event(service_id, reason, runtime_watch_started_at)],
                self._build_runtime_snapshot_logs(lines),
                reason,
            )

        for service_alias in aliases:
            pods = self._get_service_pods_for_runtime(payload, tenant_name, region_name, service_alias)
            if pods is None:
                query_error = (payload.get("runtime_query_errors") or {}).get(service_alias, "unknown error")
                query_errors.append("{}: {}".format(service_alias, query_error))
                lines.append({
                    "time": "",
                    "message": "runtime timeout: pod query failed for service_alias {}: {}".format(
                        service_alias, query_error),
                })
                continue
            if not pods:
                missing_pods = True
                was_observed = (payload.get("runtime_component_observed") or {}).get(service_alias)
                lines.append({
                    "time": "",
                    "message": "runtime timeout: no pods observed{} for service_alias {}".format(
                        " after observation" if was_observed else "", service_alias),
                })
                continue
            observed_pods = True
            candidate_pods = [pod for pod in pods if pod.get("_group") == "new_pods"] or pods
            for pod in candidate_pods:
                pod_name = pod.get("pod_name") or ""
                pod_status = pod.get("pod_status") or ""
                pod_detail = self._get_runtime_pod_detail(
                    region_name, tenant_name, service_alias, pod_name, payload=payload)
                if pod_detail is None:
                    detail_unavailable = True
                    query_error = (payload.get("runtime_query_errors") or {}).get(
                        "{}/{}".format(service_alias, pod_name), "unknown error")
                    query_errors.append("{}/{}: {}".format(service_alias, pod_name, query_error))
                status_info = (pod_detail or {}).get("status") or {}
                detail_status = status_info.get("type_str") or ""
                status_reason = status_info.get("reason") or ""
                status_message = status_info.get("message") or ""
                if pod_status.upper() != "RUNNING" or (detail_status and detail_status.upper() != "RUNNING"):
                    not_running = True
                if self._is_soft_runtime_text(status_reason) or self._is_soft_runtime_text(status_message):
                    containers_not_ready = True
                lines.append({
                    "time": "",
                    "message": self._runtime_pod_snapshot_message(
                        service_alias, pod_name, pod_status, detail_status, status_reason, status_message),
                })
                self._append_runtime_detail_snapshot_lines(lines, service_alias, pod_name, pod_detail)

        if query_errors:
            reason = "runtime timeout: pod query failed: {}".format("; ".join(query_errors))
        elif not observed_pods:
            reason = "runtime timeout: no pods observed"
        elif missing_pods:
            reason = "runtime timeout: some components have no pods observed"
        elif containers_not_ready:
            reason = "runtime timeout: containers not ready"
        elif not_running:
            reason = "runtime timeout: pods not running"
        elif detail_unavailable:
            reason = "runtime timeout: pod detail unavailable"
        else:
            reason = "runtime timeout: no diagnostic failure observed"
        self._append_runtime_event_snapshot_lines(lines, runtime_failed_events)
        return (
            runtime_failed_events or [self._build_runtime_timeout_event(service_id, reason, runtime_watch_started_at)],
            self._build_runtime_snapshot_logs(lines),
            reason,
        )

    def _runtime_timeout_diagnostic(self, payload: dict) -> dict:
        diagnostics = payload.get("runtime_component_diagnostics") or {}
        states = payload.get("runtime_component_states") or {}
        for target_states in (
                {self.RUNTIME_POD_NO_POD, self.RUNTIME_POD_NOT_READY},
                self.RUNTIME_WAITING_POD_STATES):
            candidates = []
            for service_alias in self._runtime_service_aliases(payload):
                if states.get(service_alias) in target_states:
                    diagnostic = dict(diagnostics.get(service_alias) or {})
                    diagnostic["service_alias"] = service_alias
                    candidates.append(diagnostic)
            if candidates:
                return min(candidates, key=self._runtime_timeout_diagnostic_sort_key)
        return {}

    def _runtime_timeout_diagnostic_sort_key(self, diagnostic: dict) -> Tuple[int, int, str]:
        category = self._detect_failure_category(
            self.FAILURE_STAGE_RUNTIME, [], str(diagnostic.get("reason", "")))
        return (
            0 if category not in {self.FAILURE_CATEGORY_UNKNOWN, self.FAILURE_CATEGORY_RUNTIME_TIMEOUT} else 1,
            0 if diagnostic.get("has_message") else 1,
            str(diagnostic.get("service_alias", "")),
        )

    def _runtime_timeout_logs_for_component(self, failure_logs: list, service_alias: str, payload: dict) -> list:
        if len(self._runtime_service_aliases(payload)) <= 1:
            return failure_logs
        matching_logs = []
        for failure_log in failure_logs or []:
            lines = [
                line for line in failure_log.get("lines") or []
                if "service_alias {}".format(service_alias) in (line.get("message") or "")
            ]
            if lines:
                matching_log = dict(failure_log)
                matching_log["lines"] = lines
                matching_logs.append(matching_log)
        return matching_logs

    def _runtime_service_aliases(self, payload: dict) -> list:
        aliases = []
        primary = payload.get("service_alias")
        if primary:
            aliases.append(primary)
        for alias in payload.get("service_aliases") or []:
            if alias and alias not in aliases:
                aliases.append(alias)
        return aliases

    @staticmethod
    def _first_service_id(payload: dict) -> str:
        return (payload.get("service_ids") or [""])[0]

    def _build_runtime_timeout_event(self, service_id: str, reason: str,
                                     runtime_watch_started_at: str) -> dict:
        now = self._now()
        return {
            "event_id": "runtime-timeout",
            "service_id": service_id or "",
            "opt_type": "RuntimeVerificationTimeout",
            "status": self.STAGE_STATUS_TIMEOUT,
            "final_status": "complete",
            "message": self._shrink_text(reason, self.MAX_FAILURE_REASON_LENGTH),
            "reason": self._shrink_text(reason, self.MAX_FAILURE_REASON_LENGTH),
            "start_time": runtime_watch_started_at or "",
            "end_time": now,
        }

    def _build_runtime_snapshot_logs(self, lines: list) -> list:
        normalized_lines, truncated = self._normalize_log_lines(lines)
        if not normalized_lines:
            return []
        return [{
            "stage": self.FAILURE_STAGE_RUNTIME,
            "event_id": "runtime-timeout",
            "source": "runtime_snapshot",
            "truncated": truncated,
            "lines": normalized_lines,
        }]

    def _runtime_pod_snapshot_message(self, service_alias: str, pod_name: str, pod_status: str, detail_status: str,
                                      status_reason: str, status_message: str) -> str:
        message = "service_alias {} pod {}: pod_status={}, detail_status={}".format(
            service_alias, pod_name or "-", pod_status or "-", detail_status or "-")
        if status_reason:
            message = "{} reason={}".format(message, status_reason)
        if status_message:
            message = "{} message={}".format(message, status_message)
        return message

    def _append_runtime_detail_snapshot_lines(self, lines: list, service_alias: str, pod_name: str,
                                              pod_detail: Any) -> None:
        for event in ((pod_detail or {}).get("events") or [])[:5]:
            message = event.get("message") or ""
            if message:
                lines.append({
                    "time": event.get("age") or "",
                    "message": "service_alias {} pod {} event {}: {}".format(
                        service_alias, pod_name or "-", event.get("reason") or "-", message),
                })
        for container_group in ("init_containers", "containers"):
            for container in ((pod_detail or {}).get(container_group) or [])[:5]:
                state = container.get("state") or container.get("status") or ""
                reason = container.get("reason") or ""
                image = container.get("image") or ""
                exit_code = container.get("exit_code")
                message = container.get("message") or ""
                if not state and not reason and not image and exit_code in (None, "") and not message:
                    continue
                details = [
                    "state={}".format(state or "-"),
                    "reason={}".format(reason or "-"),
                ]
                if image:
                    details.append("image={}".format(image))
                if exit_code not in (None, ""):
                    details.append("exit_code={}".format(exit_code))
                if message:
                    details.append("message={}".format(message))
                lines.append({
                    "time": "",
                    "message": "service_alias {} pod {} {} {}: {}".format(
                        service_alias, pod_name or "-", container_group, container.get("container_name") or "-",
                        ", ".join(details)),
                })

    def _append_runtime_event_snapshot_lines(self, lines: list, events: Any) -> None:
        for event in events or []:
            message = event.get("message") or event.get("reason") or ""
            if not message:
                continue
            lines.append({
                "time": event.get("create_time") or event.get("start_time") or event.get("end_time") or "",
                "message": "runtime event {} service_id={} target={}: {}".format(
                    event.get("opt_type") or "-",
                    event.get("service_id") or "-",
                    event.get("target") or "-",
                    self._redact_log_message(message)),
            })

    @staticmethod
    def _is_soft_runtime_text(value: Optional[str]) -> bool:
        value = (value or "").lower()
        if not value:
            return False
        return (
            "readiness" in value or
            "就绪" in value or
            "containersnotready" in value or
            "liveness" in value or
            "startup" in value
        )

    def _detect_failure_stage(self, deploy_type: str, failed_events: Any) -> str:
        for event in failed_events:
            opt_type = (event.get("opt_type") or "").lower()
            if any(keyword in opt_type for keyword in self.BUILD_OPT_KEYWORDS):
                return self.FAILURE_STAGE_BUILD
            if any(keyword in opt_type for keyword in self.RUNTIME_OPT_KEYWORDS):
                return self.FAILURE_STAGE_RUNTIME
        if deploy_type == self.DEPLOY_TYPE_SOURCE_CODE and failed_events:
            return self.FAILURE_STAGE_BUILD
        if failed_events:
            return self.FAILURE_STAGE_RUNTIME
        return self.FAILURE_STAGE_UNKNOWN

    def _normalize_stage(self, stage: str) -> str:
        if stage == self.FAILURE_STAGE_PREFLIGHT:
            return self.FAILURE_STAGE_PREFLIGHT
        if stage == self.FAILURE_STAGE_SOURCE_CHECK:
            return self.FAILURE_STAGE_SOURCE_CHECK
        if stage == self.FAILURE_STAGE_RUNTIME:
            return self.FAILURE_STAGE_RUNTIME
        return self.FAILURE_STAGE_BUILD

    @staticmethod
    def _detect_failure_reason(failed_events: Any) -> str:
        for event in failed_events:
            if event.get("message"):
                return event["message"]
            if event.get("reason"):
                return event["reason"]
        return ""

    def _failure_reason_or_default(self, failure_stage: str, failed_events: Any, reason: str) -> str:
        detected_reason = reason or self._detect_failure_reason(failed_events)
        if detected_reason:
            return self._shrink_text(detected_reason, self.MAX_FAILURE_REASON_LENGTH)
        return "{} failure: no failure reason reported".format(
            failure_stage or self.FAILURE_STAGE_UNKNOWN)

    def _report_deploy_attempt_dispatch_success(self, payload: dict, event_ids: Any, service_id: str = "") -> None:
        if payload.get("report_type") != self.REPORT_TYPE_DEPLOY_ATTEMPT or not event_ids:
            return
        dispatch_payload = dict(payload)
        dispatch_payload["status"] = self.STATUS_SUCCESS
        dispatch_payload["finished_at"] = self._now()
        success_events = list(payload.get("success_events") or [])
        existing_ids = set([event.get("event_id") for event in success_events])
        for event_id in event_ids:
            if not event_id or event_id in existing_ids:
                continue
            success_events.append({
                "event_id": str(event_id),
                "service_id": service_id or self._first_service_id(payload),
                "opt_type": "deploy-dispatch",
                "status": self.STATUS_SUCCESS,
                "final_status": "",
                "message": "deploy task accepted",
                "reason": "",
                "start_time": payload.get("started_at", ""),
                "end_time": dispatch_payload["finished_at"],
            })
            existing_ids.add(event_id)
        dispatch_payload["success_events"] = self._shrink_success_events(success_events)
        self._post_report_payload(self._build_report_payload(dispatch_payload))

    def _start_report_thread(self, key: str) -> None:
        with self._lock:
            if key in self._reporting_keys:
                return
            self._reporting_keys.add(key)

        worker = threading.Thread(target=self._report_by_key, args=(key,))
        worker.daemon = True
        worker.start()

    def _report_by_key(self, key: str) -> None:
        try:
            close_old_connections()
            record = None
            payload = self._load_memory_payload(key)
            if payload is None:
                record = enterprise_first_deploy_repo.get_by_key(key)
                if record:
                    payload = enterprise_first_deploy_repo.load_payload(record)
            if payload is None:
                return
            self._report_if_needed(record, payload, async_report=False, key=key)
        finally:
            connections.close_all()
            with self._lock:
                self._reporting_keys.discard(key)

    def _report_if_needed(self,
                          record: Optional[ConsoleSysConfig],
                          payload: dict,
                          async_report: bool = False,
                          key: str = "") -> None:
        if payload.get("status") not in self.FINAL_STATUSES or payload.get("reported"):
            return
        if is_external_telemetry_disabled():
            self._finalize_report(record, payload, key=key)
            return
        report_key = key or getattr(record, "key", "")
        if async_report and self.report_async and report_key:
            self._start_report_thread(report_key)
            return

        report_payload = self._build_report_payload(payload)
        if self._post_report_payload(report_payload):
            self._finalize_report(record, payload, key=key)

    def _finalize_report(self, record: Optional[ConsoleSysConfig], payload: dict, key: str = "") -> None:
        payload["reported"] = True
        payload["reported_at"] = self._now()
        if record:
            if payload.get("report_type") == self.REPORT_TYPE_DEPLOY_ATTEMPT:
                enterprise_first_deploy_repo.delete_payload(record)
            else:
                enterprise_first_deploy_repo.update_payload(record, payload)
        elif key:
            self._forget_memory_payload(key)

    def _build_report_payload(self, payload: dict) -> dict:
        self._ensure_report_environment_context(payload)
        report_payload = {
            "eid": self._report_eid(payload),
            "enterprise_name": payload.get("enterprise_name"),
            "deploy_type": payload.get("deploy_type"),
            "source_language": payload.get("source_language", ""),
            "is_success": payload.get("status") == self.STATUS_SUCCESS,
            "report_type": payload.get("report_type", self.REPORT_TYPE_FIRST_DEPLOY),
            "is_first_deploy": payload.get("is_first_deploy", True),
            "decision_rule_version": self.DECISION_RULE_VERSION,
        }
        if payload.get("payload_version", 1) >= 3:
            report_payload.update({
                "payload_version": payload.get("payload_version", self.PAYLOAD_VERSION),
                "deployment_context": payload.get("deployment_context") or {},
                "app_context": payload.get("app_context") or {},
                "environment_context": payload.get("environment_context") or {},
                "workload_context": payload.get("workload_context") or {},
            })
        if payload.get("success_events"):
            report_payload["success_events"] = payload.get("success_events") or []
        if payload.get("status") == self.STATUS_FAILURE:
            report_payload.update({
                "payload_version": payload.get("payload_version", self.PAYLOAD_VERSION),
                "failure_stage": payload.get("failure_stage", self.FAILURE_STAGE_UNKNOWN),
                "failure_reason": payload.get("failure_reason", ""),
                "failure_category": payload.get("failure_category", self.FAILURE_CATEGORY_UNKNOWN),
                "log_collect_status": payload.get("log_collect_status", ""),
                "failure_events": payload.get("failure_events") or [],
                "failure_logs": payload.get("failure_logs") or [],
                "dependency_context": payload.get("dependency_context") or {},
            })
        return report_payload

    @staticmethod
    def _ensure_report_environment_context(payload: dict) -> None:
        context = payload.get("environment_context") or {}
        context["rbd_version"] = context.get("rbd_version") or "unknown"
        payload["environment_context"] = context

    def _report_eid(self, payload: dict) -> str:
        enterprise_id = str(payload.get("enterprise_id") or "").strip()
        if enterprise_id:
            return enterprise_id
        deployment_context = payload.get("deployment_context") or {}
        tenant_region = "|".join([
            str(payload.get("tenant_name") or "").strip(),
            str(payload.get("region_name") or "").strip(),
        ]).strip("|")
        seed = tenant_region or str(deployment_context.get("deploy_attempt_id") or "").strip() or "unknown"
        return uuid.uuid5(uuid.NAMESPACE_URL, "rainbond-deploy-diagnostic:{}".format(seed)).hex

    def _post_report_payload(self, report_payload: dict) -> bool:
        if is_external_telemetry_disabled():
            return True
        for _ in range(3):
            try:
                response = requests.post(self.REPORT_URL, json=report_payload, timeout=5)
                if 200 <= response.status_code < 300:
                    logger.info(
                        "report deployment diagnostic success: report_type=%s is_success=%s deploy_type=%s "
                        "deploy_attempt_id=%s enterprise_name_empty=%s",
                        report_payload.get("report_type"),
                        report_payload.get("is_success"),
                        report_payload.get("deploy_type"),
                        (report_payload.get("deployment_context") or {}).get("deploy_attempt_id"),
                        not bool(report_payload.get("enterprise_name")),
                    )
                    return True
                logger.warning(
                    "report deployment diagnostic failed: status=%s body=%s report_type=%s is_success=%s "
                    "deploy_type=%s deploy_attempt_id=%s enterprise_name_empty=%s",
                    response.status_code,
                    self._shrink_text(getattr(response, "text", ""), self.MAX_FAILURE_REASON_LENGTH),
                    report_payload.get("report_type"),
                    report_payload.get("is_success"),
                    report_payload.get("deploy_type"),
                    (report_payload.get("deployment_context") or {}).get("deploy_attempt_id"),
                    not bool(report_payload.get("enterprise_name")),
                )
            except Exception as e:
                logger.warning("report first deploy log failed: %s", e)
            time.sleep(1)
        return False

    def _reserve_environment_collection(self, key: str) -> bool:
        with self._lock:
            if key in self._environment_collecting_keys:
                return False
            self._environment_collecting_keys.add(key)
        return True

    def _launch_environment_collect_thread(self, key: str, enterprise_id: str, region_name: str) -> None:
        worker = threading.Thread(target=self._collect_environment_by_key, args=(key, enterprise_id, region_name))
        worker.daemon = True
        try:
            worker.start()
        except Exception:
            with self._lock:
                self._environment_collecting_keys.discard(key)
            raise

    def _start_environment_collect_thread(self, key: str, enterprise_id: str, region_name: str) -> bool:
        if not self._reserve_environment_collection(key):
            return False
        self._launch_environment_collect_thread(key, enterprise_id, region_name)
        return True

    def _collect_environment_by_key(self, key: str, enterprise_id: str, region_name: str) -> None:
        try:
            close_old_connections()
            payload = self._load_memory_payload(key)
            if payload is not None:
                environment_context = self._collect_environment_context(enterprise_id, region_name)
                payload = self._load_memory_payload(key)
                if not payload or payload.get("status") in self.FINAL_STATUSES:
                    return
                payload["environment_context"] = self._merge_environment_context(
                    payload.get("environment_context") or {}, environment_context)
                self._save_memory_payload(key, payload)
                return
            record = enterprise_first_deploy_repo.get_by_key(key)
            if not record:
                return
            environment_context = self._collect_environment_context(enterprise_id, region_name)
            record = enterprise_first_deploy_repo.get_by_key(key)
            if not record:
                return
            payload = enterprise_first_deploy_repo.load_payload(record)
            if payload.get("status") in self.FINAL_STATUSES:
                return
            payload["environment_context"] = self._merge_environment_context(
                payload.get("environment_context") or {}, environment_context)
            enterprise_first_deploy_repo.update_payload(record, payload)
        except Exception:
            logger.warning("collect deployment diagnostic environment failed")
        finally:
            connections.close_all()
            with self._lock:
                self._environment_collecting_keys.discard(key)

    @staticmethod
    def _merge_environment_context(existing: dict, collected: dict) -> dict:
        if existing.get("collect_status") == "success" and collected.get("collect_status") != "success":
            return existing
        return collected

    def _retry_environment_collection(self, record: Optional[ConsoleSysConfig], payload: dict, key: str,
                                      region_name: str) -> None:
        environment_context = payload.get("environment_context") or {}
        if environment_context.get("collect_status") == "success":
            return
        with self._lock:
            if key in self._environment_collecting_keys:
                return
        retry_count = int(payload.get("environment_collect_retry_count") or 0)
        if retry_count >= 2:
            if environment_context.get("collect_status") != "failed":
                environment_context["collect_status"] = "failed"
                payload["environment_context"] = environment_context
                self._save_tracking_payload(record, payload, key=key)
            return
        if not self._reserve_environment_collection(key):
            return
        payload["environment_collect_retry_count"] = retry_count + 1
        try:
            self._save_tracking_payload(record, payload, key=key)
            self._launch_environment_collect_thread(key, payload.get("enterprise_id") or "", region_name)
        except Exception:
            with self._lock:
                self._environment_collecting_keys.discard(key)
            logger.warning("retry deployment diagnostic environment collection failed")

    def _collect_environment_context(self, enterprise_id: str, region_name: str) -> dict:
        context: Dict[str, Any] = {
            "collect_status": "success",
            "region_name": region_name,
        }
        try:
            _, body = region_api.get_region_resources(enterprise_id, region=region_name)
            bean = (body or {}).get("bean") or {}
            context.update({
                "total_memory": bean.get("cap_mem", 0),
                "used_memory": bean.get("req_mem", 0),
                "total_cpu": bean.get("cap_cpu", 0),
                "used_cpu": bean.get("req_cpu", 0),
                "total_disk": bean.get("cap_disk", 0),
                "used_disk": bean.get("req_disk", 0),
                "rbd_version": bean.get("rbd_version", ""),
                "k8s_version": bean.get("k8s_version", ""),
                "node_count": bean.get("all_node", 0),
                "ready_nodes": bean.get("node_ready", 0),
                "run_pod_number": bean.get("run_pod_number", 0),
                "resource_proxy_status": bean.get("resource_proxy_status", False),
            })
        except Exception as exc:
            context["collect_status"] = "failed"
            context["error"] = self._shrink_text(str(exc), self.MAX_FAILURE_REASON_LENGTH)
            return context
        try:
            _, arch_body = region_api.get_cluster_nodes_arch(region_name)
            context["arch"] = (arch_body or {}).get("list") or []
        except Exception as exc:
            context["arch_collect_status"] = "failed"
            context["arch_collect_error"] = self._shrink_text(str(exc), self.MAX_FAILURE_REASON_LENGTH)
        return context

    @staticmethod
    def _service_source_from_deploy_type(deploy_type: str) -> str:
        if deploy_type == EnterpriseFirstDeployService.DEPLOY_TYPE_SOURCE_CODE:
            return "source_code"
        if deploy_type == EnterpriseFirstDeployService.DEPLOY_TYPE_APP_MARKET:
            return "market"
        if deploy_type == EnterpriseFirstDeployService.DEPLOY_TYPE_IMAGE:
            return "image"
        if deploy_type == EnterpriseFirstDeployService.DEPLOY_TYPE_DATABASE:
            return "kubeblocks"
        if deploy_type == EnterpriseFirstDeployService.DEPLOY_TYPE_VIRTUAL_MACHINE:
            return "vm_run"
        return deploy_type or ""

    def _build_app_context(self, enterprise_id: str, app_context: dict, component_name: str = "") -> dict:
        result = {}
        for key, value in (app_context or {}).items():
            if key in ("app_name", "component_name", "service_name"):
                hash_key = "{}_hash".format(key)
                result[hash_key] = self._hash_identifier(enterprise_id, value)
                continue
            result[key] = value
        if component_name and "component_name_hash" not in result:
            result["component_name_hash"] = self._hash_identifier(enterprise_id, component_name)
        return result

    @staticmethod
    def _build_workload_context(service: Any = None, workload_context: Optional[dict] = None) -> dict:
        result = dict(workload_context or {})
        if service is None:
            return result
        field_map = {
            "service_source": "service_source",
            "language": "language",
            "arch": "arch",
            "build_strategy": "build_strategy",
            "min_memory": "min_memory",
            "min_cpu": "min_cpu",
            "min_node": "min_node",
            "total_memory": "total_memory",
            "service_type": "service_type",
            "category": "category",
        }
        for target_key, attr in field_map.items():
            value = getattr(service, attr, None)
            if value not in (None, ""):
                result.setdefault(target_key, value)
        return result

    def build_service_app_context(self, app: Any = None, component_count: int = 1) -> dict:
        context = {
            "component_count": component_count,
        }
        if app is None:
            return context
        app_id = getattr(app, "ID", None) or getattr(app, "app_id", "")
        app_name = getattr(app, "group_name", None) or getattr(app, "app_name", "")
        if app_id:
            context["app_id"] = app_id
        if app_name:
            context["app_name"] = app_name
        return context

    @staticmethod
    def build_market_app_context(app: Any,
                                 market_app: Any,
                                 app_model_key: str,
                                 version: str,
                                 market_name: str,
                                 install_from_cloud: bool,
                                 app_template: Optional[dict] = None) -> dict:
        context = {}
        app_id = getattr(app, "app_id", None) or getattr(app, "ID", "")
        app_name = getattr(app, "group_name", None) or getattr(app, "app_name", "")
        if app_id:
            context["app_id"] = app_id
        if app_name:
            context["app_name"] = app_name
        market_app_name = getattr(market_app, "app_name", "")
        if market_app_name:
            context["market_app_name"] = market_app_name
        if app_model_key:
            context["app_model_key"] = app_model_key
        if version:
            context["app_model_version"] = version
        if market_name:
            context["market_name"] = market_name
        context["install_from_cloud"] = bool(install_from_cloud)
        if app_template:
            apps = app_template.get("apps") or []
            plugins = app_template.get("plugins") or []
            context["component_count"] = len(apps)
            if plugins:
                context["plugin_count"] = len(plugins)
            governance_mode = app_template.get("governance_mode") or app_template.get("goavernance_mode")
            if governance_mode:
                context["governance_mode"] = governance_mode
            arch = app_template.get("arch")
            if arch:
                context["template_arch"] = arch
        return context

    @staticmethod
    def build_market_workload_context(app_template: Optional[dict] = None) -> dict:
        if not app_template:
            return {}
        apps = app_template.get("apps") or []
        total_memory = 0
        min_memory = None
        total_cpu = 0
        min_cpu = None
        min_node = 0
        for app in apps:
            memory = app.get("memory") or app.get("container_memory") or 0
            cpu = app.get("container_cpu") or app.get("cpu") or 0
            replicas = app.get("min_node") or app.get("replicas") or 1
            try:
                memory_value = int(memory)
            except (TypeError, ValueError):
                memory_value = 0
            try:
                cpu_value = int(cpu)
            except (TypeError, ValueError):
                cpu_value = 0
            try:
                replicas_value = int(replicas)
            except (TypeError, ValueError):
                replicas_value = 1
            total_memory += memory_value * replicas_value
            total_cpu += cpu_value * replicas_value
            min_node += replicas_value
            if memory_value and (min_memory is None or memory_value < min_memory):
                min_memory = memory_value
            if cpu_value and (min_cpu is None or cpu_value < min_cpu):
                min_cpu = cpu_value
        context = {
            "component_count": len(apps),
            "total_memory": total_memory,
            "total_cpu": total_cpu,
            "min_node": min_node,
        }
        if min_memory is not None:
            context["min_memory"] = min_memory
        if min_cpu is not None:
            context["min_cpu"] = min_cpu
        template_arch = app_template.get("arch")
        if template_arch:
            context["template_arch"] = template_arch
        return context

    @classmethod
    def build_database_workload_context(cls, params: Optional[dict] = None) -> dict:
        params = params or {}
        context: Dict[str, Any] = {"source_type": "database"}
        for key in ("database_type", "version", "cpu", "memory", "storage_size", "storage_class", "arch"):
            value = params.get(key)
            if value not in (None, ""):
                context[key] = cls._public_text(value)
        context["backup_repo_configured"] = bool(params.get("backup_repo"))
        return context

    @classmethod
    def build_virtual_machine_workload_context(cls, params: Optional[dict] = None) -> dict:
        params = params or {}
        context: Dict[str, Any] = {"source_type": "virtual_machine"}
        for key in ("arch", "image_name", "os_type", "os_name", "cpu", "memory", "disk_size", "boot_mode"):
            value = params.get(key)
            if value not in (None, ""):
                context[key] = cls._public_text(value)
        for key in ("asset_id", "vm_id"):
            value = params.get(key)
            if value not in (None, ""):
                context[key] = value
        return context

    @classmethod
    def build_k8s_resource_workload_context(cls, resources: Any = None) -> dict:
        context: Dict[str, Any] = {"source_type": "k8s_resource"}
        context.update(cls._summarize_k8s_resources(resources))
        return context

    @classmethod
    def build_yaml_workload_context(cls, event_id: str = "", imported: Optional[dict] = None) -> dict:
        context: Dict[str, Any] = {"source_type": "yaml"}
        if event_id:
            context["event_id"] = event_id
        if imported:
            summary = cls._summarize_k8s_resources(imported)
            context.update(summary)
            components = imported.get("component") or imported.get("components") or []
            context["component_count"] = len(components) if isinstance(components, list) else 0
        return context

    @classmethod
    def build_helm_workload_context(cls,
                                    app_id: Any = "",
                                    chart: str = "",
                                    version: str = "",
                                    repo_name: str = "",
                                    resource: Optional[dict] = None,
                                    overrides: Any = None) -> dict:
        resource = resource or {}
        context: Dict[str, Any] = {"source_type": "helm"}
        if app_id:
            context["app_id"] = app_id
        chart = chart or resource.get("chart") or resource.get("chart_name") or ""
        version = version or resource.get("version") or ""
        repo_name = repo_name or resource.get("repo_name") or ""
        if chart:
            context["chart"] = cls._public_text(chart)
        if version:
            context["version"] = cls._public_text(version)
        if repo_name:
            context["repo_name"] = cls._public_text(repo_name)
        if overrides is not None:
            context["override_count"] = len(overrides) if isinstance(overrides, (list, tuple, dict)) else 1
        elif "values" in resource or "overrides" in resource:
            value = resource.get("values") if "values" in resource else resource.get("overrides")
            context["override_count"] = len(value) if isinstance(value, (list, tuple, dict)) else 1
        return context

    @staticmethod
    def build_docker_compose_workload_context(compose_id: str = "", check_uuid: str = "", compose_file_path: str = "") -> dict:
        context = {"source_type": "docker-compose"}
        if compose_id:
            context["compose_id"] = compose_id
        if check_uuid:
            context["check_uuid"] = check_uuid
        if compose_file_path:
            context["compose_file_path"] = compose_file_path
        return context

    @staticmethod
    def extract_deploy_event_context(services: Any) -> Tuple[list, list, list]:
        event_ids = []
        service_ids = []
        service_aliases = []
        for service in services or []:
            event_id = getattr(service, "_last_deploy_event_id", "")
            if event_id:
                event_ids.append(event_id)
            service_id = getattr(service, "service_id", "")
            if service_id:
                service_ids.append(service_id)
            service_alias = getattr(service, "service_alias", "")
            if service_alias:
                service_aliases.append(service_alias)
        return event_ids, service_ids, service_aliases

    @staticmethod
    def extract_deploy_failure_reasons(services: Any) -> list:
        failure_reasons = []
        for service in services or []:
            result = getattr(service, "_last_deploy_result", None)
            if not isinstance(result, dict):
                continue
            try:
                code = int(result.get("code") or 0)
            except (TypeError, ValueError):
                code = 0
            if code == 0 or code == 200:
                continue
            reason = result.get("msg") or result.get("message") or "deploy failed"
            service_name = getattr(service, "service_cname", "") or getattr(service, "service_alias", "") or getattr(
                service, "service_id", "")
            if service_name:
                failure_reasons.append("{}: {}".format(service_name, reason))
            else:
                failure_reasons.append(str(reason))
        return failure_reasons

    @classmethod
    def _summarize_k8s_resources(cls, resources: Any) -> dict:
        docs = cls._normalize_k8s_resource_docs(resources)
        kinds = []
        for item in docs:
            kind = item.get("kind") if isinstance(item, dict) else ""
            if not kind or str(kind).lower() == "secret":
                continue
            kind = cls._public_text(kind)
            if kind not in kinds:
                kinds.append(kind)
        return {
            "resource_count": len(docs),
            "resource_kinds": kinds,
        }

    @staticmethod
    def _normalize_k8s_resource_docs(resources: Any) -> list:
        if not resources:
            return []
        if isinstance(resources, list):
            return [item for item in resources if isinstance(item, dict)]
        if isinstance(resources, dict):
            k8s_resources = resources.get("k8s_resources")
            if isinstance(k8s_resources, list):
                return [item for item in k8s_resources if isinstance(item, dict)]
            app_resource = resources.get("app_resource")
            if isinstance(app_resource, list):
                return [item for item in app_resource if isinstance(item, dict)]
            return [resources]
        if isinstance(resources, str):
            try:
                import yaml
                parsed_docs = list(yaml.safe_load_all(resources))
            except Exception:
                return []
            return [item for item in parsed_docs if isinstance(item, dict)]
        return []

    @staticmethod
    def _public_text(value: Any, limit: int = 128) -> str:
        text = str(value or "")
        text = EnterpriseFirstDeployService.AUTH_TOKEN_RE.sub(r"\1 ***", text)
        text = EnterpriseFirstDeployService.URL_CREDENTIAL_RE.sub(r"\1***:***@", text)
        text = EnterpriseFirstDeployService.SENSITIVE_QUOTED_ASSIGNMENT_RE.sub(r"\1\2\3***\3", text)
        text = EnterpriseFirstDeployService.SENSITIVE_BARE_ASSIGNMENT_RE.sub(r"\1\2***", text)
        if len(text) > limit:
            return text[:limit - 3] + "..."
        return text

    @staticmethod
    def _hash_identifier(instance_id: str, value: Any) -> str:
        import hashlib
        if value in (None, ""):
            return ""
        raw = "{}:{}".format(instance_id or "", value)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _shrink_failure_events(self, failed_events: Any) -> list:
        compact_events = []
        for event in (failed_events or [])[:self.MAX_FAILURE_EVENTS]:
            compact_events.append({
                "event_id": event.get("event_id", ""),
                "service_id": event.get("service_id", ""),
                "opt_type": event.get("opt_type", ""),
                "status": event.get("status", ""),
                "final_status": event.get("final_status", ""),
                "message": self._shrink_text(event.get("message", ""), self.MAX_FAILURE_REASON_LENGTH),
                "reason": self._shrink_text(event.get("reason", ""), self.MAX_FAILURE_REASON_LENGTH),
                "start_time": event.get("start_time", ""),
                "end_time": event.get("end_time", ""),
            })
        return compact_events

    def _shrink_success_events(self, success_events: Any) -> list:
        return self._shrink_failure_events(success_events)

    def _collect_failure_logs(self, tenant_name: str, region_name: str, failed_events: Any,
                              failure_stage: str) -> list:
        logs, _ = self._collect_failure_logs_with_status(
            tenant_name,
            region_name,
            failed_events,
            failure_stage,
            self.FAILURE_CATEGORY_UNKNOWN,
            self._detect_failure_reason(failed_events),
            None)
        return logs

    def _collect_failure_logs_with_status(
            self, tenant_name: Optional[str], region_name: Optional[str], failed_events: Any,
            failure_stage: str, failure_category: str, reason: str, payload: Optional[dict] = None) -> Tuple[list, str]:
        failure_event = self._select_failure_log_event(failed_events, failure_stage)
        if not failure_event or not tenant_name or not region_name:
            return (
                [self._build_failure_diagnostic_log(
                    failure_stage, failure_category, self.LOG_COLLECT_STATUS_NO_EVENT_ID, failed_events, reason)],
                self.LOG_COLLECT_STATUS_NO_EVENT_ID,
            )
        event_id = failure_event.get("event_id")
        if not event_id:
            return (
                [self._build_failure_diagnostic_log(
                    failure_stage, failure_category, self.LOG_COLLECT_STATUS_NO_EVENT_ID, failed_events, reason)],
                self.LOG_COLLECT_STATUS_NO_EVENT_ID,
            )
        candidate_events = self._failure_log_candidate_events(failed_events, failure_stage, payload)
        attempts = self._failure_log_collect_attempts(failure_stage, failure_category)
        max_lines = self.MAX_BUILD_FAILURE_LOG_LINES if failure_stage == self.FAILURE_STAGE_BUILD else self.MAX_FAILURE_LOG_LINES
        had_api_error = False
        diagnostic_details = []  # type: List[str]
        for attempt in range(attempts):
            for candidate_event in candidate_events:
                event_id = candidate_event.get("event_id")
                try:
                    res, body = region_api.get_events_log(tenant_name, region_name, event_id)
                except Exception as e:
                    logger.warning("get %s failure logs failed: %s", failure_stage, e)
                    res, body = None, None
                    had_api_error = True
                    self._append_diagnostic_detail(
                        diagnostic_details, "event_log_exception={} event_id={}".format(
                            self._shrink_text(str(e), self.MAX_FAILURE_REASON_LENGTH), event_id))
                if self._is_success_response(res):
                    lines, truncated = self._normalize_log_lines(self._extract_event_log_items(body), max_lines=max_lines)
                    if lines:
                        return [{
                            "stage": failure_stage,
                            "event_id": event_id,
                            "source": "event_log",
                            "failure_category": failure_category,
                            "log_collect_status": self.LOG_COLLECT_STATUS_COLLECTED,
                            "truncated": truncated,
                            "lines": lines,
                        }], self.LOG_COLLECT_STATUS_COLLECTED
                    self._append_diagnostic_detail(diagnostic_details, "event_log_empty=true event_id={}".format(event_id))
                elif res is not None:
                    had_api_error = True
                    self._append_diagnostic_detail(
                        diagnostic_details, "event_log_status={} event_id={}".format(self._response_status(res), event_id))
            if attempt < attempts - 1:
                time.sleep(self.BUILD_FAILURE_LOG_RETRY_INTERVAL)
        for candidate_event in candidate_events:
            fallback_logs, fallback_details, fallback_had_api_error = self._collect_service_event_logs(
                tenant_name,
                region_name,
                candidate_event.get("event_id"),
                failure_stage,
                failure_category,
                max_lines,
                payload)
            if fallback_logs:
                return fallback_logs, self.LOG_COLLECT_STATUS_COLLECTED
            had_api_error = had_api_error or fallback_had_api_error
            for detail in fallback_details:
                self._append_diagnostic_detail(diagnostic_details, detail)
        status = self.LOG_COLLECT_STATUS_API_ERROR if had_api_error else self.LOG_COLLECT_STATUS_EMPTY_AFTER_RETRY
        return (
            [self._build_failure_diagnostic_log(
                failure_stage, failure_category, status, failed_events, reason, diagnostic_details)],
            status,
        )

    def _failure_log_candidate_events(self, failed_events: Any, failure_stage: str, payload: Optional[dict]) -> list:
        candidates = []  # type: List[dict]
        selected = self._select_failure_log_event(failed_events, failure_stage)
        self._append_failure_log_candidate(candidates, selected)
        if failure_stage == self.FAILURE_STAGE_BUILD and payload:
            self._append_failure_log_candidate(
                candidates,
                {"event_id": payload.get("build_event_id", ""), "opt_type": "build-service"})
            for event_id in payload.get("event_ids") or []:
                self._append_failure_log_candidate(candidates, {"event_id": event_id})
        for event in failed_events or []:
            self._append_failure_log_candidate(candidates, event)
        return candidates

    @staticmethod
    def _append_failure_log_candidate(candidates: List[dict], event: Optional[dict]) -> None:
        if not event:
            return
        event_id = event.get("event_id")
        if not event_id:
            return
        for candidate in candidates:
            if candidate.get("event_id") == event_id:
                return
        candidates.append(event)

    def _collect_service_event_logs(self, tenant_name: str, region_name: str, event_id: str, failure_stage: str,
                                    failure_category: str, max_lines: int,
                                    payload: Optional[dict]) -> Tuple[list, List[str], bool]:
        details = []  # type: List[str]
        if failure_stage != self.FAILURE_STAGE_BUILD or not payload:
            return [], details, False
        service_alias = payload.get("service_alias") or (payload.get("deployment_context") or {}).get("service_alias")
        if not service_alias:
            details.append("service_event_log_skipped=no_service_alias")
            return [], details, False
        had_api_error = False
        for level in self.EVENT_LOG_FALLBACK_LEVELS:
            request_body = {
                "event_id": event_id,
                "level": level,
                "enterprise_id": payload.get("enterprise_id", ""),
            }
            try:
                res, body = region_api.get_event_log(region_name, tenant_name, service_alias, request_body)
            except Exception as e:
                logger.warning("get %s service event logs failed: %s", failure_stage, e)
                had_api_error = True
                details.append("service_event_log_exception={} level={} service_alias={}".format(
                    self._shrink_text(str(e), self.MAX_FAILURE_REASON_LENGTH), level, service_alias))
                continue
            if not self._is_success_response(res):
                had_api_error = True
                details.append("service_event_log_status={} level={} service_alias={}".format(
                    self._response_status(res), level, service_alias))
                continue
            lines, truncated = self._normalize_log_lines(self._extract_event_log_items(body), max_lines=max_lines)
            if not lines:
                details.append("service_event_log_empty=true level={} service_alias={}".format(level, service_alias))
                continue
            return [{
                "stage": failure_stage,
                "event_id": event_id,
                "source": "service_event_log",
                "failure_category": failure_category,
                "log_collect_status": self.LOG_COLLECT_STATUS_COLLECTED,
                "truncated": truncated,
                "lines": lines,
            }], details, had_api_error
        return [], details, had_api_error

    def _extract_event_log_items(self, body: Any) -> list:
        if not body:
            return []
        if isinstance(body, list):
            return body
        if not isinstance(body, dict):
            return [body]
        for key in ("list", "bean", "data"):
            value = body.get(key)
            if isinstance(value, list):
                return value
            if isinstance(value, dict):
                nested = self._extract_event_log_items(value)
                if nested:
                    return nested
            if value:
                return [value]
        return []

    def _build_failure_diagnostic_log(self, failure_stage: str, failure_category: str, log_collect_status: str,
                                      failed_events: Any, reason: str,
                                      diagnostic_details: Optional[List[str]] = None) -> dict:
        event = self._select_failure_log_event(failed_events, failure_stage) or {}
        diagnostic = {
            "stage": failure_stage,
            "event_id": event.get("event_id", ""),
            "source": "diagnostic_summary",
            "failure_category": failure_category,
            "log_collect_status": log_collect_status,
            "truncated": False,
            "lines": [{
                "time": "",
                "message": self._failure_diagnostic_message(
                    failure_stage, failure_category, log_collect_status, event, reason, diagnostic_details),
            }],
        }
        return diagnostic

    def _failure_diagnostic_message(self, failure_stage: str, failure_category: str, log_collect_status: str,
                                    event: dict, reason: str,
                                    diagnostic_details: Optional[List[str]] = None) -> str:
        parts = [
            "failure_stage={}".format(failure_stage or self.FAILURE_STAGE_UNKNOWN),
            "failure_category={}".format(failure_category or self.FAILURE_CATEGORY_UNKNOWN),
            "log_collect_status={}".format(log_collect_status),
        ]
        if event.get("event_id"):
            parts.append("event_id={}".format(event.get("event_id")))
        if event.get("opt_type"):
            parts.append("opt_type={}".format(event.get("opt_type")))
        if reason:
            parts.append("reason={}".format(self._shrink_text(reason, self.MAX_FAILURE_REASON_LENGTH)))
        event_reason = event.get("reason") or ""
        if event_reason and event_reason != reason:
            parts.append("event_reason={}".format(self._shrink_text(event_reason, self.MAX_FAILURE_REASON_LENGTH)))
        for detail in diagnostic_details or []:
            if detail:
                parts.append(detail)
        return self._shrink_text("; ".join(parts), self.MAX_FAILURE_LOG_LINE_LENGTH)

    @staticmethod
    def _append_diagnostic_detail(details: List[str], detail: str) -> None:
        if detail and detail not in details:
            details.append(detail)

    @staticmethod
    def _response_status(response: Any) -> str:
        status = EnterpriseFirstDeployService._extract_response_status(response)
        if status is None:
            return "unknown"
        return str(status)

    @staticmethod
    def _extract_response_status(response: Any) -> Any:
        if response is None:
            return None
        if isinstance(response, dict):
            status = response.get("status")
            if status is not None:
                return status
            status = response.get("status_code")
            if status is not None:
                return status
        status = getattr(response, "status", None)
        if status is not None:
            return status
        return getattr(response, "status_code", None)

    def _detect_failure_category(self, failure_stage: str, failed_events: Any, reason: str) -> str:
        event_text = " ".join([
            "{} {}".format(event.get("message") or "", event.get("reason") or "")
            for event in failed_events or []
        ])
        reason_text = "{} {}".format(reason or self._detect_failure_reason(failed_events) or "", event_text).lower()
        opt_types = " ".join([(event.get("opt_type") or "") for event in failed_events or []]).lower()
        if failure_stage == self.FAILURE_STAGE_SOURCE_CHECK:
            return self._detect_source_check_category(reason_text)
        if ("拉取镜像失败" in reason_text or "failed to pull image" in reason_text or
                "imagepull" in opt_types or "errimagepull" in opt_types or
                "imagepullbackoff" in reason_text or "errimagepull" in reason_text):
            return self.FAILURE_CATEGORY_IMAGE_PULL_FAILED
        if "推送镜像" in reason_text or "push image" in reason_text:
            return self.FAILURE_CATEGORY_IMAGE_PUSH_FAILED
        if "版本信息" in reason_text or "version info" in reason_text:
            return self.FAILURE_CATEGORY_VERSION_INFO_FAILED
        if failure_stage == self.FAILURE_STAGE_BUILD:
            if "编译失败" in reason_text or "build failed" in reason_text or "构建镜像失败" in reason_text:
                return self.FAILURE_CATEGORY_COMPILE_FAILED
            return self.FAILURE_CATEGORY_UNKNOWN
        if "crashloopbackoff" in opt_types or "back-off restarting" in reason_text:
            return self.FAILURE_CATEGORY_POD_CRASH_LOOP
        if ("unbound immediate persistentvolumeclaims" in reason_text or "pvc pending" in reason_text or
                "pvc未绑定" in reason_text or "pvc 未绑定" in reason_text):
            return self.FAILURE_CATEGORY_PVC_UNBOUND
        if ((self.RESOURCE_INSUFFICIENT_CN_RE.search(reason_text) and
             not self.RESOURCE_INSUFFICIENT_CN_NEGATION_RE.search(reason_text)) or
                "cluster lack of memory" in reason_text or
                self.RESOURCE_INSUFFICIENT_RE.search(reason_text)):
            return self.FAILURE_CATEGORY_RESOURCE_INSUFFICIENT
        if "没有可用节点" in reason_text or "nodes are available" in reason_text:
            return self.FAILURE_CATEGORY_NO_AVAILABLE_NODES
        if "runtimeverificationtimeout" in opt_types or "runtime timeout" in reason_text:
            return self.FAILURE_CATEGORY_RUNTIME_TIMEOUT
        return self.FAILURE_CATEGORY_UNKNOWN

    def _detect_source_check_category(self, reason: str) -> str:
        reason_text = (reason or "").lower()
        if "超时" in reason_text or "timeout" in reason_text or "timed out" in reason_text:
            return self.FAILURE_CATEGORY_SOURCE_FETCH_TIMEOUT
        if ("认证" in reason_text or "鉴权" in reason_text or "权限" in reason_text or
                "authentication" in reason_text or "unauthorized" in reason_text or "permission denied" in reason_text):
            return self.FAILURE_CATEGORY_SOURCE_AUTH_FAILED
        if ("分支" in reason_text or "branch" in reason_text or "revision" in reason_text or
                "reference not found" in reason_text):
            return self.FAILURE_CATEGORY_SOURCE_BRANCH_MISSING
        if ("仓库" in reason_text or "repo" in reason_text or "repository" in reason_text or
                "could not resolve host" in reason_text or "connection refused" in reason_text or
                "not found" in reason_text):
            return self.FAILURE_CATEGORY_SOURCE_REPO_UNREACHABLE
        return self.FAILURE_CATEGORY_UNKNOWN

    def _failure_log_collect_attempts(self, failure_stage: str, failure_category: str = "") -> int:
        if failure_stage != self.FAILURE_STAGE_BUILD:
            return 1
        retry_interval = max(int(self.BUILD_FAILURE_LOG_RETRY_INTERVAL), 1)
        if failure_category == self.FAILURE_CATEGORY_COMPILE_FAILED:
            wait_window = max(int(self.COMPILE_FAILURE_LOG_WAIT_WINDOW), 0)
        else:
            wait_window = max(int(self.BUILD_FAILURE_LOG_WAIT_WINDOW), 0)
        return max(int(wait_window / retry_interval) + 1, 1)

    def _select_failure_log_event(self, failed_events: Any, failure_stage: str) -> Optional[dict]:
        for event in failed_events:
            opt_type = (event.get("opt_type") or "").lower()
            if failure_stage == self.FAILURE_STAGE_BUILD and any(keyword in opt_type for keyword in self.BUILD_OPT_KEYWORDS):
                return event
            if failure_stage == self.FAILURE_STAGE_RUNTIME and self._is_runtime_failure_event(event):
                return event
        return failed_events[0] if failed_events else None

    def _normalize_log_lines(self, log_items: Any, max_lines: Optional[int] = None) -> Tuple[list, bool]:
        max_lines = max_lines or self.MAX_FAILURE_LOG_LINES
        truncated = len(log_items) > max_lines
        selected = log_items[-max_lines:]
        lines = []  # type: List[Dict[str, Any]]
        for item in selected:
            if isinstance(item, dict):
                message = item.get("message") or item.get("Message") or ""
                line_time = item.get("time") or item.get("Time") or item.get("utime") or ""
            else:
                message = str(item)
                line_time = ""
            message = self._redact_log_message(message)
            message, line_truncated = self._truncate_text(message, self.MAX_FAILURE_LOG_LINE_LENGTH)
            truncated = truncated or line_truncated
            if not message:
                continue
            lines.append({
                "time": line_time,
                "message": message,
            })
        return lines, truncated

    def _redact_log_message(self, message: Any) -> str:
        message = str(message or "")
        message = self.URL_CREDENTIAL_RE.sub(r"\1<redacted>@", message)
        message = self.AUTH_TOKEN_RE.sub(r"\1 <redacted>", message)
        message = self.SENSITIVE_QUOTED_ASSIGNMENT_RE.sub(self._redact_quoted_sensitive_assignment, message)
        return self.SENSITIVE_BARE_ASSIGNMENT_RE.sub(self._redact_bare_sensitive_assignment, message)

    @staticmethod
    def _redact_quoted_sensitive_assignment(match: Any) -> str:
        quote = match.group(3)
        return "{}{}{}<redacted>{}".format(match.group(1), match.group(2), quote, quote)

    @staticmethod
    def _redact_bare_sensitive_assignment(match: Any) -> str:
        return "{}{}<redacted>".format(
            match.group(1),
            match.group(2))

    @staticmethod
    def _truncate_text(value: Optional[str], limit: int) -> Tuple[str, bool]:
        value = value or ""
        if len(value) <= limit:
            return value, False
        return value[:limit], True

    def _shrink_text(self, value: Optional[str], limit: int) -> str:
        trimmed, _ = self._truncate_text(value, limit)
        return trimmed

    @staticmethod
    def _is_success_response(response: Any) -> bool:
        status = EnterpriseFirstDeployService._extract_response_status(response)
        try:
            # NOTE: status may be None; int(None) is caught by the except below (intentional).
            return 200 <= int(status) < 300  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return False

    @staticmethod
    def _normalize_event_data(event: dict) -> dict:
        return {
            "event_id": str(event.get("EventID") or event.get("event_id") or ""),
            "service_id": event.get("ServiceID") or event.get("service_id") or "",
            "target": event.get("Target") or event.get("target") or "",
            "target_id": event.get("TargetID") or event.get("target_id") or "",
            "opt_type": event.get("OptType") or event.get("opt_type") or "",
            "status": event.get("Status") or event.get("status") or "",
            "final_status": event.get("FinalStatus") or event.get("final_status") or "",
            "message": event.get("Message") or event.get("message") or "",
            "reason": event.get("Reason") or event.get("reason") or "",
            "create_time": event.get("CreateTime") or event.get("create_time") or "",
            "start_time": event.get("StartTime") or event.get("start_time") or "",
            "end_time": event.get("EndTime") or event.get("end_time") or "",
        }

    def _inspect_runtime_pods(self, payload: dict, tenant_name: str, region_name: str,
                              runtime_watch_started_at: str) -> Optional[str]:
        aliases = []
        primary = payload.get("service_alias")
        if primary:
            aliases.append(primary)
        for alias in payload.get("service_aliases") or []:
            if alias and alias not in aliases:
                aliases.append(alias)
        if not aliases:
            return None

        all_running = True
        for service_alias in aliases:
            result = self._inspect_service_pods(payload, tenant_name, region_name, runtime_watch_started_at, service_alias)
            if result == self.STATUS_FAILURE:
                return self.STATUS_FAILURE
            if result is None:
                all_running = False
        return self.STATUS_SUCCESS if all_running else None

    def _inspect_service_pods(self, payload: dict, tenant_name: str, region_name: str,
                              runtime_watch_started_at: str, service_alias: str) -> Optional[str]:
        pods = self._get_service_pods_for_runtime(payload, tenant_name, region_name, service_alias)
        observed_components = payload.setdefault("runtime_component_observed", {})
        if pods is None:
            state = self.RUNTIME_POD_QUERY_ERROR
            query_error = (payload.get("runtime_query_errors") or {}).get(service_alias, "unknown error")
            self._set_runtime_component_diagnostic(
                payload, service_alias, self.RUNTIME_POD_QUERY_ERROR,
                "runtime pod query failed: {}".format(query_error))
            payload["runtime_component_states"][service_alias] = state
            return None
        if not pods:
            state = self.RUNTIME_POD_QUERY_ERROR if observed_components.get(service_alias) else self.RUNTIME_POD_NO_POD
            reason = (
                "runtime timeout: no pods observed after observation for service_alias {}".format(service_alias)
                if state == self.RUNTIME_POD_QUERY_ERROR else
                "runtime timeout: no pods observed for service_alias {}".format(service_alias))
            self._set_runtime_component_diagnostic(payload, service_alias, state, reason)
            payload["runtime_component_states"][service_alias] = state
            return None

        if not observed_components.get(service_alias):
            observed_components[service_alias] = True
            payload["runtime_observation_updated"] = True
        candidate_pods = [pod for pod in pods if pod.get("_group") == "new_pods"] or pods
        states: List[str] = []
        diagnostics: List[Tuple[str, Dict[str, Any]]] = []
        for pod in candidate_pods:
            pod_name = pod.get("pod_name")
            pod_detail = self._get_runtime_pod_detail(
                region_name, tenant_name, service_alias, pod_name, payload=payload)
            if pod_detail is None:
                states.append(self.RUNTIME_POD_QUERY_ERROR)
                query_error = (payload.get("runtime_query_errors") or {}).get(
                    "{}/{}".format(service_alias, pod_name), "unknown error")
                diagnostics.append((self.RUNTIME_POD_QUERY_ERROR, {
                    "reason": "runtime pod detail query failed: {}".format(query_error), "logs": [],
                    "pod_name": pod_name or "", "has_message": True,
                }))
                continue
            state = self.classify_runtime_pod(pod, pod_detail)
            states.append(state)
            if state == self.RUNTIME_POD_HARD_FAIL:
                failure = self._extract_runtime_failure_from_pod(payload, pod, pod_detail)
                if not failure:
                    status = (pod_detail or {}).get("status") or {}
                    reason = status.get("reason") or status.get("type_str") or pod.get("pod_status") or "ABNORMAL"
                    failure = {
                        "event": {"event_id": pod_name, "service_id": self._first_service_id(payload),
                                  "opt_type": reason},
                        "reason": reason,
                        "logs": self._build_runtime_pod_logs(
                            pod_name, (pod_detail or {}).get("events") or [], status, pod_detail),
                    }
                self._set_stage_failure(
                    payload,
                    self.FAILURE_STAGE_RUNTIME,
                    failed_events=[failure["event"]],
                    reason=failure["reason"],
                    failure_logs=failure["logs"])
                return self.STATUS_FAILURE
            if state != self.RUNTIME_POD_READY:
                pod_status_info = (pod_detail or {}).get("status") or {}
                pod_status = (pod.get("pod_status") or "").upper()
                detail_status = pod_status_info.get("type_str", "")
                status_message = (pod_status_info.get("message") or pod_status_info.get("reason") or
                                  pod_status or detail_status or "runtime verification timeout")
                candidate_logs: List[Dict[str, Any]] = []
                payload["runtime_failure_opt_type"] = pod_status_info.get("reason") or pod_status or detail_status
                payload["runtime_failure_reason"] = self._shrink_text(status_message, self.MAX_FAILURE_REASON_LENGTH)
                if not payload.get("runtime_failure_logs"):
                    pod_events = (pod_detail or {}).get("events") or []
                    candidate_logs = self._build_runtime_pod_logs(pod_name, pod_events, pod_status_info, pod_detail)
                    if candidate_logs:
                        payload["runtime_failure_logs"] = candidate_logs
                diagnostics.append((state, {
                    "reason": self._shrink_text(status_message, self.MAX_FAILURE_REASON_LENGTH),
                    "logs": candidate_logs,
                    "pod_name": pod_name or "",
                    "has_message": bool(pod_status_info.get("message")),
                }))
        component_state = self._runtime_component_state(states)
        payload["runtime_component_states"][service_alias] = component_state
        if component_state != self.RUNTIME_POD_READY:
            candidates = [diagnostic for state, diagnostic in diagnostics if state == component_state]
            diagnostic: Dict[str, Any] = min(candidates, key=self._runtime_diagnostic_sort_key) if candidates else {}
            diagnostic_logs = diagnostic.get("logs")
            self._set_runtime_component_diagnostic(
                payload, service_alias, component_state, str(diagnostic.get("reason", "")),
                diagnostic_logs if isinstance(diagnostic_logs, list) else [],
                has_message=bool(diagnostic.get("has_message")))
        return self.STATUS_SUCCESS if component_state == self.RUNTIME_POD_READY else None

    def _runtime_diagnostic_sort_key(self, diagnostic: dict) -> Tuple[int, int, str]:
        category = self._detect_failure_category(
            self.FAILURE_STAGE_RUNTIME, [], str(diagnostic.get("reason", "")))
        return (
            0 if category not in {self.FAILURE_CATEGORY_UNKNOWN, self.FAILURE_CATEGORY_RUNTIME_TIMEOUT} else 1,
            0 if diagnostic.get("has_message") else 1,
            str(diagnostic.get("pod_name", "")),
        )

    def _runtime_component_state(self, states: List[str]) -> str:
        if self.is_runtime_component_ready(states):
            return self.RUNTIME_POD_READY
        for state in (self.RUNTIME_POD_NO_POD, self.RUNTIME_POD_NOT_READY,
                      self.RUNTIME_POD_PROBE_WAIT, self.RUNTIME_POD_INIT_WAIT,
                      self.RUNTIME_POD_QUERY_ERROR):
            if state in states:
                return state
        return next(state for state in states if state != self.RUNTIME_POD_READY)

    @staticmethod
    def _set_runtime_component_diagnostic(payload: dict, service_alias: str, state: str,
                                          reason: str, logs: Optional[list] = None,
                                          has_message: bool = False) -> None:
        payload.setdefault("runtime_component_diagnostics", {})[service_alias] = {
            "state": state,
            "reason": reason,
            "logs": logs or [],
            "has_message": has_message,
        }

    @classmethod
    def classify_runtime_pod(cls, pod: Optional[dict], pod_detail: Any) -> str:
        if not pod:
            return cls.RUNTIME_POD_NO_POD
        status = (pod_detail or {}).get("status") or {}
        pod_status = (pod.get("pod_status") or "").upper()
        detail_status = (status.get("type_str") or "").upper()
        values = [status.get("reason") or ""]
        for group in ("init_containers", "containers"):
            for container in (pod_detail or {}).get(group) or []:
                values.extend([container.get("state") or "", container.get("reason") or ""])
        normalized = {str(value).lower() for value in values}
        if normalized & cls.RUNTIME_HARD_FAILURE_REASONS:
            return cls.RUNTIME_POD_HARD_FAIL
        probe_failures = {"readinessprobefailed", "livenessprobefailed", "startupprobefailure"}
        if "containersnotready" in normalized or normalized & probe_failures:
            return cls.RUNTIME_POD_PROBE_WAIT
        if "podinitializing" in normalized or "containercreating" in normalized:
            return cls.RUNTIME_POD_INIT_WAIT
        if pod_status == "RUNNING" and (not detail_status or detail_status == "RUNNING"):
            return cls.RUNTIME_POD_READY
        return cls.RUNTIME_POD_NOT_READY

    @classmethod
    def is_runtime_component_ready(cls, pod_states: list) -> bool:
        return bool(pod_states) and all(state == cls.RUNTIME_POD_READY for state in pod_states)

    def _get_service_pods_for_runtime(self, payload: dict, tenant_name: str, region_name: str,
                                      service_alias: str) -> Optional[list]:
        try:
            # NOTE: payload always carries enterprise_id (set in _build_payload); .get
            # widens to Optional but the invariant holds at runtime.
            data = region_api.get_service_pods(
                region_name, tenant_name, service_alias,
                payload.get("enterprise_id"))  # type: ignore[arg-type]
        except Exception as e:
            logger.warning("get service pods failed for %s: %s", service_alias, e)
            payload.setdefault("runtime_query_errors", {})[service_alias] = self._shrink_text(str(e), 256)
            return None
        if isinstance(data, dict) and "bean" in data and data.get("bean") is None:
            return []
        if not isinstance(data, dict) or not isinstance(data.get("bean") or data.get("list"), dict):
            payload.setdefault("runtime_query_errors", {})[service_alias] = "empty or invalid response"
            return None
        return self._extract_component_pods(data)

    def _collect_dependency_context(self, payload: dict, tenant_name: str, region_name: str) -> dict:
        context: Dict[str, Any] = {"collect_status": "success", "dependencies": []}
        service_ids = payload.get("service_ids") or []
        if not service_ids:
            return context
        try:
            relations = TenantServiceRelation.objects.filter(service_id__in=service_ids)
            dependency_ids = sorted({relation.dep_service_id for relation in relations if relation.dep_service_id})[
                :self.MAX_DEPENDENCY_SNAPSHOT]
            if not dependency_ids:
                return context
            services = {
                service.service_id: service
                for service in TenantServiceInfo.objects.filter(service_id__in=dependency_ids)
            }
            for dependency_id in dependency_ids:
                service = services.get(dependency_id)
                if not service:
                    context["dependencies"].append({"service_id": dependency_id, "status": "MISSING", "reason": ""})
                    continue
                pods = self._get_service_pods_for_runtime(payload, tenant_name, region_name, service.service_alias)
                if not pods:
                    context["dependencies"].append({"service_id": dependency_id, "status": "NO_PODS", "reason": ""})
                    continue
                pod = ([item for item in pods if item.get("_group") == "new_pods"] or pods)[0]
                detail = self._get_runtime_pod_detail(region_name, tenant_name, service.service_alias, pod.get("pod_name"))
                status = (detail or {}).get("status") or {}
                context["dependencies"].append({
                    "service_id": dependency_id,
                    "status": self._dependency_snapshot_status(status.get("type_str") or pod.get("pod_status")),
                    "reason": self._dependency_status_reason(status.get("reason")),
                })
        except Exception:
            context["collect_status"] = "failed"
        return context

    @staticmethod
    def _dependency_status_reason(reason: Any) -> str:
        reason = str(reason or "")
        return reason if re.match(r"^[A-Za-z0-9_-]{1,128}$", reason) else ""

    def _dependency_snapshot_status(self, status: Any) -> str:
        normalized = str(status or "").upper()
        return normalized if normalized in self.DEPENDENCY_SNAPSHOT_STATUSES else "UNKNOWN"

    @staticmethod
    def _extract_component_pods(pods_data: Any) -> list:
        if not isinstance(pods_data, dict):
            return []
        pod_groups = {}  # type: dict
        if isinstance(pods_data.get("bean"), dict):
            pod_groups = pods_data.get("bean") or {}
        elif isinstance(pods_data.get("list"), dict):
            pod_groups = pods_data.get("list") or {}
        pods = []
        for group_name in ("new_pods", "old_pods"):
            group_items = pod_groups.get(group_name) or []
            if not isinstance(group_items, list):
                continue
            for pod in group_items:
                if not isinstance(pod, dict):
                    continue
                pod_copy = dict(pod)
                pod_copy["_group"] = group_name
                pods.append(pod_copy)
        return pods

    def _get_runtime_pod_detail(self, region_name: str, tenant_name: str, service_alias: str,
                                pod_name: str, payload: Optional[dict] = None) -> Optional[Any]:
        if not pod_name:
            return {}
        try:
            data = region_api.pod_detail(region_name, tenant_name, service_alias, pod_name)
        except Exception as e:
            logger.warning("get pod detail failed for %s: %s", pod_name, e)
            if payload is not None:
                payload.setdefault("runtime_query_errors", {})["{}/{}".format(service_alias, pod_name)] = \
                    self._shrink_text(str(e), 256)
            return None
        pod_detail = self._extract_region_pod_detail(data)
        if not isinstance(pod_detail, dict) or not pod_detail:
            if payload is not None:
                payload.setdefault("runtime_query_errors", {})["{}/{}".format(service_alias, pod_name)] = \
                    "empty or invalid response"
            return None
        return pod_detail

    @staticmethod
    def _extract_region_pod_detail(payload: Any) -> Any:
        if not isinstance(payload, dict):
            return payload or {}
        bean = payload.get("bean")
        if isinstance(bean, dict):
            return bean
        data = payload.get("data")
        if isinstance(data, dict) and isinstance(data.get("bean"), dict):
            return data.get("bean")
        return payload

    def _extract_runtime_failure_from_pod(self, payload: dict, pod: dict, pod_detail: Any) -> Optional[dict]:
        pod_name = pod.get("pod_name") or (pod_detail or {}).get("name") or ""
        service_id = (payload.get("service_ids") or [""])[0]
        status = (pod_detail or {}).get("status") or {}
        events = (pod_detail or {}).get("events") or []
        container_reason = self._find_runtime_container_reason(pod_detail)
        event_message = self._find_runtime_event_message(events)
        if container_reason:
            reason_text = event_message or status.get("message") or container_reason
            return {
                "reason": self._shrink_text(reason_text, self.MAX_FAILURE_REASON_LENGTH),
                "event": {
                    "event_id": pod_name,
                    "service_id": service_id,
                    "opt_type": container_reason,
                    "status": self.STATUS_FAILURE,
                    "final_status": "complete",
                    "message": self._shrink_text(reason_text, self.MAX_FAILURE_REASON_LENGTH),
                    "reason": container_reason,
                    "start_time": "",
                    "end_time": "",
                },
                "logs": self._build_runtime_pod_logs(pod_name, events, status, pod_detail),
            }
        status_type = (status.get("type_str") or "").upper()
        if status_type in ("ABNORMAL", "UNHEALTHY") and (status.get("message") or status.get("reason")):
            reason_text = status.get("message") or status.get("reason")
            return {
                "reason": self._shrink_text(reason_text, self.MAX_FAILURE_REASON_LENGTH),
                "event": {
                    "event_id": pod_name,
                    "service_id": service_id,
                    "opt_type": status.get("reason") or status_type,
                    "status": self.STATUS_FAILURE,
                    "final_status": "complete",
                    "message": self._shrink_text(reason_text, self.MAX_FAILURE_REASON_LENGTH),
                    "reason": status.get("reason") or status_type,
                    "start_time": "",
                    "end_time": "",
                },
                "logs": self._build_runtime_pod_logs(pod_name, events, status, pod_detail),
            }
        return None

    def _find_runtime_container_reason(self, pod_detail: Any) -> str:
        for container_group in ((pod_detail or {}).get("init_containers") or [], (pod_detail or {}).get("containers") or []):
            for container in container_group:
                reason = (container.get("reason") or "").lower()
                if reason in self.POD_RUNTIME_FAILURE_REASONS:
                    return container.get("reason")
        return ""

    def _find_runtime_event_message(self, events: Any) -> str:
        for event in events or []:
            message = event.get("message") or ""
            reason = (event.get("reason") or "").lower()
            if "imagepullbackoff" in message.lower() or "errimagepull" in message.lower():
                return message
            if reason in ("failed", "backoff") and message:
                return message
        return ""

    def _build_runtime_pod_logs(self, pod_name: str, events: Any, status: Any,
                                pod_detail: Any = None) -> list:
        lines = []  # type: List[Dict[str, Any]]
        for event in events or []:
            message = event.get("message") or ""
            if not message:
                continue
            lines.append({
                "time": event.get("age") or "",
                "message": self._shrink_text(self._redact_log_message(message), self.MAX_FAILURE_LOG_LINE_LENGTH),
            })
        for container_group in ("init_containers", "containers"):
            for container in ((pod_detail or {}).get(container_group) or [])[:5]:
                state = container.get("state") or container.get("status") or ""
                reason = container.get("reason") or ""
                image = container.get("image") or ""
                exit_code = container.get("exit_code")
                message = container.get("message") or ""
                if not state and not reason and not image and exit_code in (None, "") and not message:
                    continue
                details = [
                    "state={}".format(state or "-"),
                    "reason={}".format(reason or "-"),
                ]
                if image:
                    details.append("image={}".format(image))
                if exit_code not in (None, ""):
                    details.append("exit_code={}".format(exit_code))
                if message:
                    details.append("message={}".format(message))
                lines.append({
                    "time": "",
                    "message": self._shrink_text(
                        self._redact_log_message("{} {}: {}".format(
                            container_group, container.get("container_name") or "-", ", ".join(details))),
                        self.MAX_FAILURE_LOG_LINE_LENGTH),
                })
        if not lines and status:
            message = status.get("message") or status.get("reason") or ""
            if message:
                lines.append({
                    "time": "",
                    "message": self._shrink_text(self._redact_log_message(message), self.MAX_FAILURE_LOG_LINE_LENGTH),
                })
        if not lines:
            return []
        return [{
            "stage": self.FAILURE_STAGE_RUNTIME,
            "event_id": pod_name,
            "source": "pod_event",
            "truncated": False,
            "lines": lines[:self.MAX_FAILURE_LOG_LINES],
        }]

    def _list_runtime_failure_events(self, tenant_name: str, region_name: str, service_ids: Any,
                                     runtime_watch_started_at: str) -> list:
        failed_events = []  # type: List[dict]
        for service_id in service_ids or []:
            try:
                res, body = region_api.get_target_events_list(
                    region_name, tenant_name, "service", service_id, 1, self.RUNTIME_EVENT_QUERY_SIZE)
            except Exception as e:
                logger.warning("list runtime events failed for service %s: %s", service_id, e)
                continue
            if not self._is_success_response(res):
                continue
            for event in (body or {}).get("list") or []:
                normalized_event = self._normalize_event_data(event)
                if not self._is_runtime_failure_event(normalized_event):
                    continue
                if not self._event_in_runtime_window(normalized_event, runtime_watch_started_at):
                    continue
                failed_events.append(normalized_event)
        return failed_events

    def _is_runtime_failure_event(self, event: dict) -> bool:
        if event.get("status") != self.STATUS_FAILURE:
            return False
        opt_type = (event.get("opt_type") or "").lower()
        if opt_type in self.RUNTIME_FAILURE_OPT_TYPES:
            return True
        target = (event.get("target") or "").lower()
        return target == "pod"

    def _event_in_runtime_window(self, event: dict, runtime_watch_started_at: str) -> bool:
        event_time = self._parse_time(
            event.get("create_time") or event.get("start_time") or event.get("end_time"))
        watch_time = self._parse_time(runtime_watch_started_at)
        if not event_time or not watch_time:
            return True
        return event_time >= watch_time

    def _runtime_window_elapsed(self, runtime_watch_started_at: str) -> bool:
        watch_time = self._parse_time(runtime_watch_started_at)
        current_time = self._parse_time(self._now())
        if not watch_time or not current_time:
            return True
        return (current_time - watch_time).total_seconds() >= self.RUNTIME_OBSERVE_WINDOW

    def _readiness_final_window_elapsed(self, runtime_watch_started_at: str) -> bool:
        watch_time = self._parse_time(runtime_watch_started_at)
        current_time = self._parse_time(self._now())
        if not watch_time or not current_time:
            return True
        final_window = max(self.RUNTIME_OBSERVE_WINDOW, self.READINESS_FINAL_OBSERVE_WINDOW)
        return (current_time - watch_time).total_seconds() >= final_window

    @staticmethod
    def _parse_time(value: Optional[str]) -> Optional[datetime]:
        if not value:
            return None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S+08:00", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S"):
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        return None

    def get_deploy_type(self, service_source: str) -> str:
        if service_source in ("source_code", "package_build"):
            return self.DEPLOY_TYPE_SOURCE_CODE
        if service_source == "market":
            return self.DEPLOY_TYPE_APP_MARKET
        if service_source == "docker_compose":
            return self.DEPLOY_TYPE_DOCKER_COMPOSE
        if service_source in ("kubeblocks", "kubeblocks_component", "database"):
            return self.DEPLOY_TYPE_DATABASE
        if service_source in ("vm_run", "virtual_machine"):
            return self.DEPLOY_TYPE_VIRTUAL_MACHINE
        if service_source == "k8s_resource":
            return self.DEPLOY_TYPE_K8S_RESOURCE
        if service_source == "yaml":
            return self.DEPLOY_TYPE_YAML
        if service_source == "helm":
            return self.DEPLOY_TYPE_HELM
        return self.DEPLOY_TYPE_IMAGE


enterprise_first_deploy_service = EnterpriseFirstDeployService()
