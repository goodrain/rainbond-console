# -*- coding: utf-8 -*-
import datetime
import hashlib
import logging
import os
import platform
import queue
import re
import threading
import uuid

from django.utils import timezone
from django.db.models import F

from console.models.main import ConsoleSysConfig
from console.services.telemetry_switch import get_external_telemetry_enabled
from www.models.main import TenantEnterprise


logger = logging.getLogger("default")

DEFAULT_POSTHOG_PROJECT_TOKEN = "phc_oCoPwcxutKCU9AZtUT63dMTNhWezUxCXCLtSZE6a4wvE"
DEFAULT_POSTHOG_SERVER_HOST = "https://posthog.goodrain.com"
INSTANCE_ID_KEY = "RBD_TELEMETRY_INSTANCE_ID"
REGISTERED_KEY = "RBD_TELEMETRY_REGISTERED"
FIRST_APP_KEY = "RBD_TEL_FIRST_APP_CREATED"
FIRST_APP_DEPLOY_SUCCESS_KEY = "RBD_TEL_FIRST_APP_RUNNING"
COMPONENT_BUILD_RESULT_KEY_PREFIX = "RBD_TEL_BUILD_"
FIRST_APP_DEPLOY_FAILED_KEY_PREFIX = "RBD_TEL_DEPLOY_FAIL_"
HEARTBEAT_KEY_PREFIX = "RBD_TEL_HB_"
REQUEST_TIMEOUT = 2
TELEMETRY_QUEUE_MAX_SIZE = 100
TELEMETRY_SCHEMA_VERSION = 2
_enterprise_id_cache = None

TELEMETRY_DEPLOY_TYPES = frozenset((
    "source_code", "app_market", "image", "database", "virtual_machine", "k8s_resource", "yaml", "helm",
    "docker_compose", "other",
))
TELEMETRY_LANGUAGES = frozenset((
    "c", "c++", "dotnet", "go", "golang", "java", "java-maven", "java-jar", "java-war", "gradle", "node",
    "node.js", "nodejs", "nodejsstatic", "static", ".netcore", "php", "python", "ruby", "rust", "dockerfile",
    "docker", "nodejsdockerfile", "clojure", "grails", "oss",
))
TELEMETRY_ERROR_CODES = frozenset((
    "source_fetch_timeout", "source_auth_failed", "source_repo_unreachable", "source_branch_missing", "compile_failed",
    "image_pull_failed", "image_push_failed", "version_info_failed", "runtime_timeout", "pod_crash_loop",
    "resource_insufficient", "pvc_unbound", "no_available_nodes", "build_timeout", "unknown",
))
TELEMETRY_FAILURE_STAGES = frozenset(("preflight", "source_check", "build", "runtime", "unknown"))

SENSITIVE_KEY_RE = re.compile(
    r"(token|password|secret|authorization|cookie|key|dsn|email|phone|git|repo|repository|url|domain|image|"
    r"app_name|service_name|component_name|team_name|user_name|nick_name)",
    re.I,
)
SENSITIVE_VALUE_RE = re.compile(
    r"\b((?:token|password|secret|authorization|cookie|dsn|api[_-]?key|access[_-]?key|secret[_-]?key|email|phone)"
    r"\s*[:=]\s*)(?:bearer\s+)?[^&\s\"'<>]+",
    re.I,
)
BEARER_VALUE_RE = re.compile(r"\b(bearer\s+)[a-z0-9._~+/=-]+", re.I)


def str_to_bool(value):
    if value is True:
        return True
    if not isinstance(value, str):
        return False
    return value.lower() in ("true", "1", "yes", "on")


def hash_identifier(instance_id, identifier):
    raw = "{0}:{1}".format(instance_id or "", identifier)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _get_enterprise_id():
    global _enterprise_id_cache
    if _enterprise_id_cache:
        return _enterprise_id_cache
    try:
        enterprise = TenantEnterprise.objects.order_by(F("create_time").asc(nulls_last=True), "pk").first()
    except Exception as exc:
        logger.debug("posthog telemetry enterprise lookup failed: %s", exc)
        return ""
    enterprise_id = enterprise.enterprise_id.strip() if enterprise and enterprise.enterprise_id else ""
    if enterprise_id:
        _enterprise_id_cache = enterprise_id
    return enterprise_id


def normalize_arch(value):
    value = (value or "").lower()
    if value in ("amd64", "x86_64", "x86-64"):
        return "amd64"
    if value in ("arm64", "aarch64"):
        return "arm64"
    return ""


def sanitize_properties(value, depth=0):
    if depth > 4:
        return "[MaxDepth]"
    if isinstance(value, str):
        return BEARER_VALUE_RE.sub(r"\1[Filtered]", SENSITIVE_VALUE_RE.sub(r"\1[Filtered]", value))
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if SENSITIVE_KEY_RE.search(str(key)):
                result[key] = "[Filtered]"
            else:
                result[key] = sanitize_properties(item, depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [sanitize_properties(item, depth + 1) for item in list(value)[:20]]
    return value


def _utc_now():
    return timezone.now()


def to_utc(value):
    if timezone.is_naive(value):
        value = timezone.make_aware(value, timezone.get_default_timezone())
    return value.astimezone(datetime.timezone.utc)


class NullTransport(object):
    def post(self, *args, **kwargs):
        raise RuntimeError("telemetry transport unavailable")


class AsyncTelemetryDispatcher(object):
    """Queue telemetry work so business requests never wait for the network."""

    def __init__(self, maxsize=TELEMETRY_QUEUE_MAX_SIZE):
        self._queue = queue.Queue(maxsize=maxsize)
        self._thread = None
        self._thread_lock = threading.Lock()

    def submit(self, callback):
        try:
            self._queue.put_nowait(callback)
        except queue.Full:
            logger.debug("posthog telemetry queue is full; dropping event")
            return False
        self._start_worker()
        return True

    def _start_worker(self):
        with self._thread_lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._drain)
            self._thread.daemon = True
            self._thread.start()

    def _drain(self):
        while True:
            callback = self._queue.get()
            try:
                callback()
            except Exception as exc:
                logger.debug("posthog telemetry worker failed: %s", exc)
            finally:
                self._queue.task_done()


_default_dispatcher = AsyncTelemetryDispatcher()


class RainbondTelemetryService(object):
    def __init__(self, env=None, transport=None, now=None, dispatcher=None):
        self.env = os.environ if env is None else env
        self.transport = transport or self._load_default_transport()
        self.now = now or _utc_now
        self.dispatcher = dispatcher or _default_dispatcher

    @staticmethod
    def _load_default_transport():
        try:
            import requests
            return requests
        except Exception:
            return NullTransport()

    def is_enabled(self):
        if not get_external_telemetry_enabled(self.env):
            return False
        if str_to_bool(self.env.get("RAINBOND_POSTHOG_DISABLED")) or str_to_bool(self.env.get("POSTHOG_DISABLED")):
            return False
        if "RAINBOND_POSTHOG_ENABLED" in self.env:
            return str_to_bool(self.env.get("RAINBOND_POSTHOG_ENABLED"))
        if "POSTHOG_ENABLED" in self.env:
            return str_to_bool(self.env.get("POSTHOG_ENABLED"))
        return True

    def get_project_token(self):
        return DEFAULT_POSTHOG_PROJECT_TOKEN

    def get_server_host(self):
        for key in (
            "RAINBOND_POSTHOG_SERVER_HOST",
            "RAINBOND_POSTHOG_PROXY_TARGET",
            "RAINBOND_POSTHOG_API_HOST",
            "POSTHOG_HOST",
            "POSTHOG_API_HOST",
            "RAINBOND_POSTHOG_UI_HOST",
        ):
            value = self.env.get(key)
            if value and value.startswith("http"):
                return value.rstrip("/")
        return DEFAULT_POSTHOG_SERVER_HOST

    def get_or_create_instance_id(self):
        record = ConsoleSysConfig.objects.filter(key=INSTANCE_ID_KEY, enable=True).first()
        if record and record.value:
            return record.value
        instance_id = uuid.uuid4().hex
        record, created = ConsoleSysConfig.objects.get_or_create(
            key=INSTANCE_ID_KEY,
            defaults={
                "type": "string",
                "value": instance_id,
                "desc": "Rainbond telemetry anonymous instance id",
                "enable": True,
            },
        )
        if not created and not record.value:
            record.value = instance_id
            record.enable = True
            record.save(update_fields=["value", "enable"])
        return record.value

    def get_install_time(self):
        record = ConsoleSysConfig.objects.filter(key=INSTANCE_ID_KEY, enable=True).first()
        if not record or not record.create_time:
            return ""
        return to_utc(record.create_time).isoformat()

    def get_days_since_install(self):
        record = ConsoleSysConfig.objects.filter(key=INSTANCE_ID_KEY, enable=True).first()
        if not record or not record.create_time:
            return 0
        now = self.now()
        create_time = record.create_time
        if timezone.is_naive(now) != timezone.is_naive(create_time):
            if timezone.is_naive(now):
                now = timezone.make_aware(now, datetime.timezone.utc)
            if timezone.is_naive(create_time):
                create_time = timezone.make_aware(create_time, datetime.timezone.utc)
        return max((now - create_time).days, 0)

    def get_instance_properties(self):
        console_version = ""
        try:
            from django.conf import settings
            console_version = getattr(settings, "VERSION", "") or ""
        except Exception:
            console_version = ""
        instance_id = self.get_or_create_instance_id()
        edition = self.env.get("ENTERPRISE_EDITION", "") or self.env.get("RAINBOND_EDITION", "")
        instance_arch = normalize_arch(self.env.get("RAINBOND_ARCH", "")) or normalize_arch(platform.machine())
        properties = {
            "instance_id": instance_id,
            "console_version": console_version,
            "rainbond_version": self.env.get("RAINBOND_VERSION", "") or self.env.get("RELEASE_DESC", "") or "",
            "edition": edition or ("enterprise" if str_to_bool(self.env.get("IS_ENTERPRISE_EDITION")) else "open_source"),
            "instance_arch": instance_arch,
            "telemetry_schema_version": TELEMETRY_SCHEMA_VERSION,
            "install_time": self.get_install_time(),
            "days_since_install": self.get_days_since_install(),
        }
        enterprise_id = _get_enterprise_id()
        if enterprise_id:
            properties["enterprise_id_hash"] = hashlib.md5(enterprise_id.encode("utf-8")).hexdigest()
        return properties

    def build_payload(self, event_name, properties=None, distinct_id=None):
        instance_properties = self.get_instance_properties()
        merged_properties = instance_properties.copy()
        merged_properties.update(properties or {})
        merged_properties["$groups"] = {"instance": instance_properties["instance_id"]}
        return {
            "api_key": self.get_project_token(),
            "batch": [{
                "event": event_name,
                "distinct_id": distinct_id or instance_properties["instance_id"],
                "timestamp": to_utc(self.now()).isoformat(),
                "properties": sanitize_properties(merged_properties),
            }],
        }

    def capture(self, event_name, properties=None, distinct_id=None):
        if not event_name or not self.is_enabled():
            return False
        try:
            return self.dispatcher.submit(
                lambda: self._send_payload(event_name, properties, distinct_id)
            )
        except Exception as exc:
            logger.debug("posthog telemetry capture failed: %s", exc)
            return False

    def _send_payload(self, event_name, properties=None, distinct_id=None):
        if not self.is_enabled():
            return False
        try:
            self.transport.post(
                self.get_server_host() + "/batch/",
                json=self.build_payload(event_name, properties, distinct_id),
                headers={"Content-Type": "application/json"},
                timeout=REQUEST_TIMEOUT,
            )
            return True
        except Exception as exc:
            logger.debug("posthog telemetry capture failed: %s", exc)
            return False

    def _create_flag_if_absent(self, key):
        _, created = ConsoleSysConfig.objects.get_or_create(
            key=key,
            defaults={
                "type": "string",
                "value": "true",
                "desc": "Rainbond telemetry marker",
                "enable": True,
            },
        )
        return created

    @staticmethod
    def _normalize_deploy_type(deploy_type):
        return deploy_type if deploy_type in TELEMETRY_DEPLOY_TYPES else "other"

    @staticmethod
    def _normalize_language(language):
        language = (language or "").lower()
        return language if language in TELEMETRY_LANGUAGES else ""

    @staticmethod
    def _normalize_error_code(error_code):
        return error_code if error_code in TELEMETRY_ERROR_CODES else "unknown"

    @staticmethod
    def _component_build_result_key(service_id):
        digest = hashlib.sha256(str(service_id).encode("utf-8")).hexdigest()[:18]
        return "{}{}".format(COMPONENT_BUILD_RESULT_KEY_PREFIX, digest)

    @staticmethod
    def _normalize_failure_stage(failure_stage):
        return failure_stage if failure_stage in TELEMETRY_FAILURE_STAGES else "unknown"

    @staticmethod
    def _first_app_deploy_failed_key(attempt_id):
        digest = hashlib.sha256(str(attempt_id).encode("utf-8")).hexdigest()[:18]
        return "{}{}".format(FIRST_APP_DEPLOY_FAILED_KEY_PREFIX, digest)

    def _build_deploy_result_properties(self, attempt_id, deploy_type, language):
        properties = {
            "attempt_id": attempt_id,
            "deploy_type": self._normalize_deploy_type(deploy_type),
            "source": "backend",
        }
        language = self._normalize_language(language)
        if language:
            properties["language"] = language
        return properties

    def track_first_component_build_result(self,
                                           service_id,
                                           attempt_id,
                                           deploy_type,
                                           language="",
                                           success=False,
                                           error_code="",
                                           attempt_id_source="backend"):
        try:
            if not self.is_enabled() or not service_id or not attempt_id:
                return False
            if not self._create_flag_if_absent(self._component_build_result_key(service_id)):
                return False
            properties = self._build_deploy_result_properties(attempt_id, deploy_type, language)
            properties.update({
                "success": bool(success),
                "attempt_id_source": attempt_id_source if attempt_id_source in ("frontend", "backend") else "backend",
            })
            if not success:
                properties["error_code"] = self._normalize_error_code(error_code)
            return self.capture("first_component_build_result", properties)
        except Exception as exc:
            logger.debug("posthog telemetry build result failed: %s", exc)
            return False

    def mark_first_app_deploy_observed(self):
        if not self.is_enabled():
            return False
        return self._create_flag_if_absent(FIRST_APP_DEPLOY_SUCCESS_KEY)

    def track_first_app_deploy_success(self, attempt_id, deploy_type, language="", attempt_id_source="backend"):
        try:
            if not self.is_enabled() or not attempt_id:
                return False
            if not self._create_flag_if_absent(FIRST_APP_DEPLOY_SUCCESS_KEY):
                return False
            properties = self._build_deploy_result_properties(attempt_id, deploy_type, language)
            properties["attempt_id_source"] = (
                attempt_id_source if attempt_id_source in ("frontend", "backend") else "backend")
            deployed = self.capture("first_app_deploy_success", properties)
            meaningful_properties = dict(properties)
            meaningful_properties["action_type"] = "first_app_deploy"
            meaningful = self.capture("meaningful_active", meaningful_properties)
            return deployed and meaningful
        except Exception as exc:
            logger.debug("posthog telemetry first app deploy failed: %s", exc)
            return False

    def track_first_app_deploy_failed(self,
                                      attempt_id,
                                      deploy_type,
                                      failure_stage="",
                                      failure_category="",
                                      language="",
                                      attempt_id_source="backend"):
        """Report a failed deploy attempt made before the instance's first successful deploy.

        Each attempt is reported at most once. Nothing is sent once the first deploy has succeeded,
        so the funnel only counts failures on the way to the first running application.
        """
        try:
            if not self.is_enabled() or not attempt_id:
                return False
            if ConsoleSysConfig.objects.filter(key=FIRST_APP_DEPLOY_SUCCESS_KEY).exists():
                return False
            if not self._create_flag_if_absent(self._first_app_deploy_failed_key(attempt_id)):
                return False
            properties = self._build_deploy_result_properties(attempt_id, deploy_type, language)
            properties.update({
                "attempt_id_source": attempt_id_source if attempt_id_source in ("frontend", "backend") else "backend",
                "failure_stage": self._normalize_failure_stage(failure_stage),
                "failure_category": self._normalize_error_code(failure_category),
            })
            return self.capture("first_app_deploy_failed", properties)
        except Exception as exc:
            logger.debug("posthog telemetry first app deploy failure failed: %s", exc)
            return False

    def track_instance_registered(self):
        try:
            if not self._create_flag_if_absent(REGISTERED_KEY):
                return False
            return self.capture("rainbond_instance_registered")
        except Exception as exc:
            logger.debug("posthog telemetry registration failed: %s", exc)
            return False

    def track_instance_heartbeat(self):
        try:
            day_key = HEARTBEAT_KEY_PREFIX + self.now().strftime("%Y%m%d")
            if not self._create_flag_if_absent(day_key):
                return False
            return self.capture("rainbond_instance_heartbeat")
        except Exception as exc:
            logger.debug("posthog telemetry heartbeat failed: %s", exc)
            return False

    def track_app_created(self, tenant=None, region_name="", app=None, source="rainbond"):
        try:
            is_first_app = self._create_flag_if_absent(FIRST_APP_KEY)
            return self.capture("rainbond_app_created", {
                "region_name": region_name,
                "source": source,
                "app_type": getattr(app, "app_type", "") if app is not None else "",
                "is_first_app": is_first_app,
                "days_since_install": self.get_days_since_install(),
            })
        except Exception as exc:
            logger.debug("posthog telemetry app event failed: %s", exc)
            return False

    def track_component_created(self, tenant=None, region_name="", component=None, source_type=""):
        try:
            return self.capture("rainbond_component_created", {
                "region_name": region_name,
                "source_type": source_type or getattr(component, "service_source", "") or "",
                "category": getattr(component, "category", "") if component is not None else "",
                "service_type": getattr(component, "service_type", "") if component is not None else "",
                "language": getattr(component, "language", "") if component is not None else "",
                "arch": getattr(component, "arch", "") if component is not None else "",
            })
        except Exception as exc:
            logger.debug("posthog telemetry component event failed: %s", exc)
            return False

    def track_market_app_installed(self, tenant=None, region_name="", app_model_version="", market_type=""):
        try:
            return self.capture("rainbond_market_app_installed", {
                "region_name": region_name,
                "app_model_version": app_model_version,
                "market_type": market_type,
            })
        except Exception as exc:
            logger.debug("posthog telemetry market event failed: %s", exc)
            return False

    def track_version_upgraded(self,
                               tenant=None,
                               region_name="",
                               from_version="",
                               to_version="",
                               upgrade_type="app",
                               upgrade_count=0):
        try:
            return self.capture("rainbond_version_upgraded", {
                "region_name": region_name,
                "from_version": from_version,
                "to_version": to_version,
                "upgrade_type": upgrade_type,
                "upgrade_count": upgrade_count,
            })
        except Exception as exc:
            logger.debug("posthog telemetry upgrade event failed: %s", exc)
            return False

    def boot(self):
        try:
            self.track_instance_registered()
            self.track_instance_heartbeat()
        except Exception as exc:
            logger.debug("posthog telemetry boot failed: %s", exc)


telemetry_service = RainbondTelemetryService()
