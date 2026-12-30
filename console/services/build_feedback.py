# -*- coding: utf-8 -*-
"""Read-only build feedback, pre-pagination latest build summary, and bounded failure diagnosis.

First-batch scope:
- Ordinary source code, Dockerfile, and container image manual builds only.
- Pure read-only analysis; never alters build execution, database schema, or Region behavior.
"""
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
import logging
import re
import threading
import time
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple
from urllib.parse import urlsplit, urlunsplit

logger = logging.getLogger("default")

# Supported manual build service sources / region build kinds for Batch 1.
SUPPORTED_MANUAL_BUILD_SOURCES = frozenset({
    "source_code",
    "docker_image",
    "docker_run",
    "docker_compose",
})
EXCLUDED_MANUAL_BUILD_SOURCES = frozenset({
    "market",
    "vm_run",
    "kubeblocks",
    "third_party",
    "package_build",
})
SUPPORTED_MANUAL_BUILD_KINDS = frozenset({
    "build_from_source_code",
    "source",
    "build_from_image",
})
BUILD_EVENT_OPT_TYPES = frozenset({"build-service"})

VALID_EVENT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
URL_RE = re.compile(r"https?://[^\s\"'<>]+")
CREDENTIAL_KV_RE = re.compile(
    r"(?i)(\b(?:authorization|password|passwd|pwd|token|access[_-]?token|refresh[_-]?token|api[_-]?key|secret|private[_-]?key)"
    r"\s*[:=]\s*(?:bearer\s+|basic\s+)?)([^\s,;\"']+)"
)
BASIC_AUTH_URL_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s@:]+):([^/\s@]+)@")
ZERO_GO_TIME_PREFIX = "0001-01-01"

# Bounded diagnosis limits to protect Console under load.
MAX_DIAGNOSE_CONCURRENCY = 8
MAX_DIAGNOSE_LINES = 4000
MAX_DIAGNOSE_BYTES = 2 * 1024 * 1024
DIAGNOSE_RATE_WINDOW_SECONDS = 10.0
DIAGNOSE_RATE_MAX_REQUESTS = 15
DIAGNOSE_CACHE_MAX_ENTRIES = 256
DIAGNOSE_CACHE_TTL_SECONDS = 300.0

_deploy_submission_capture: ContextVar[Optional[Dict[str, Any]]] = ContextVar(
    "component_deploy_submission_capture", default=None)


class BuildFeedbackError(Exception):
    def __init__(self, status_code: int, msg: str, msg_show: str) -> None:
        super(BuildFeedbackError, self).__init__(msg)
        self.status_code = status_code
        self.msg = msg
        self.msg_show = msg_show


@contextmanager
def capture_deploy_submission() -> Iterator[Dict[str, Any]]:
    """Capture the actual build action dispatched to Region during a manual deploy call."""
    bucket: Dict[str, Any] = {}
    token = _deploy_submission_capture.set(bucket)
    try:
        yield bucket
    finally:
        _deploy_submission_capture.reset(token)


def record_deploy_submission(event_id: str, action: str, kind: Optional[str] = None) -> None:
    bucket = _deploy_submission_capture.get()
    if bucket is None:
        return
    bucket["event_id"] = str(event_id or "").strip()
    bucket["action"] = str(action or "").strip()
    if kind is not None:
        bucket["kind"] = str(kind).strip()


def is_supported_manual_build_service(service: Any, kind: Optional[str] = None) -> bool:
    if service is None:
        return False
    extend_method = str(getattr(service, "extend_method", "") or "").strip().lower()
    if extend_method in ("vm", "kubeblocks_component"):
        return False
    source = str(getattr(service, "service_source", "") or "").strip().lower()
    if source in EXCLUDED_MANUAL_BUILD_SOURCES:
        return False
    if source in SUPPORTED_MANUAL_BUILD_SOURCES:
        return True
    normalized_kind = str(kind or "").strip().lower()
    return not source and normalized_kind in SUPPORTED_MANUAL_BUILD_KINDS


def build_deploy_response_bean(
    service: Any,
    event_id: Any,
    submission: Optional[Dict[str, Any]] = None,
    group_version: Any = None,
) -> Dict[str, Any]:
    """Build the backward-compatible POST /deploy data.bean extension.

    Only populates event_id and upgrade_requested for eligible ordinary manual builds.
    Never derives upgrade_requested from request input; omits unknown/empty values.
    """
    bean: Dict[str, Any] = {}
    if group_version:
        return bean
    captured = submission if isinstance(submission, dict) else {}
    if not is_supported_manual_build_service(service, kind=captured.get("kind")):
        return bean
    normalized_event_id = str(event_id or "").strip()
    if normalized_event_id:
        bean["event_id"] = normalized_event_id
    action = str(captured.get("action") or "").strip().lower()
    if action == "upgrade":
        bean["upgrade_requested"] = True
    elif action == "deploy":
        bean["upgrade_requested"] = False
    return bean


def validate_event_id(event_id: Any) -> str:
    raw = str(event_id or "").strip()
    if not raw or not VALID_EVENT_ID_RE.match(raw):
        raise BuildFeedbackError(400, "invalid event_id", "事件标识格式无效")
    return raw


def normalize_timestamp(raw: Any) -> Optional[str]:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text.startswith(ZERO_GO_TIME_PREFIX):
        return None
    return text


def _parse_sortable_timestamp(raw: Optional[str]) -> Optional[float]:
    if not raw:
        return None
    candidate = raw.strip()
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(candidate)
        return dt.timestamp()
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(candidate[:19], fmt).timestamp()
        except ValueError:
            continue
    return None


def map_version_status_to_build_state(final_status: Any) -> str:
    """Map VersionInfo.final_status (version terminal status) to normalized build state."""
    status = str(final_status or "").strip().lower()
    if status == "success":
        return "succeeded"
    if status == "failure":
        return "failed"
    if status == "":
        return "running"
    return "unconfirmed"


def select_latest_build_summary(raw_versions: Optional[Sequence[Dict[str, Any]]]) -> Optional[Dict[str, Any]]:
    """Select latest valid build record BEFORE pagination on GET /version.

    Never guesses when records share an identical timestamp and cannot be reliably ordered.
    Version IDs are always preserved as strings.
    """
    if not raw_versions:
        return None

    candidates: List[Tuple[Tuple[int, float, str], Dict[str, Any]]] = []
    for item in raw_versions:
        if not isinstance(item, dict):
            continue
        event_id = str(item.get("event_id") or "").strip()
        build_version = str(item.get("build_version") or "").strip()
        if not event_id and not build_version:
            continue
        created_at = normalize_timestamp(item.get("create_time"))
        ts = _parse_sortable_timestamp(created_at)
        sort_key = (1 if ts is not None else 0, ts if ts is not None else 0.0, build_version)
        candidates.append((sort_key, {
            "event_id": event_id,
            "build_version": build_version or None,
            "created_at": created_at,
            "state": map_version_status_to_build_state(item.get("final_status")),
        }))

    if not candidates:
        return None

    candidates.sort(key=lambda pair: pair[0], reverse=True)
    if len(candidates) >= 2:
        top_key, top_item = candidates[0]
        second_key, second_item = candidates[1]
        # Same timestamp and identical/missing build_version -> cannot reliably rank.
        if top_key == second_key and top_item.get("event_id") != second_item.get("event_id"):
            return None

    return candidates[0][1]


def _event_field(event: Dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in event and event[key] is not None:
            return event[key]
    return None


def map_region_event_to_build_state(event: Dict[str, Any]) -> str:
    """Map Region ServiceEvent (final_status + status) to normalized build state.

    Never shares string mapping with version final_status.
    final_status == 'complete' only indicates completion; status determines outcome.
    """
    final_status = str(_event_field(event, "final_status", "FinalStatus") or "").strip().lower()
    status = str(_event_field(event, "status", "Status") or "").strip().lower()
    start_time = normalize_timestamp(_event_field(event, "start_time", "StartTime"))

    if final_status == "complete":
        if status == "success":
            return "succeeded"
        if status in ("failure", "timeout"):
            return "failed"
        return "unconfirmed"

    if final_status in ("failure", "timeout"):
        return "failed"

    if final_status in ("", "empty", "running"):
        if status == "failure":
            return "failed"
        if status == "success":
            return "succeeded"
        if final_status == "running" or status == "checking" or start_time:
            return "running"
        return "submitted"

    return "unconfirmed"


def verify_event_belongs_to_component(
    event: Optional[Dict[str, Any]],
    expected_event_id: str,
    expected_service_id: str,
    allowed_tenant_ids: Sequence[str],
    require_build_opt_type: bool = True,
) -> bool:
    if not isinstance(event, dict):
        return False
    event_id = str(_event_field(event, "event_id", "EventID") or "").strip()
    if event_id != expected_event_id:
        return False
    tenant_id = str(_event_field(event, "tenant_id", "TenantID") or "").strip()
    normalized_tenants = {str(tid).strip() for tid in allowed_tenant_ids if tid}
    if not normalized_tenants or tenant_id not in normalized_tenants:
        return False
    target = str(_event_field(event, "target", "Target") or "").strip().lower()
    if target and target != "service":
        return False
    service_id = str(_event_field(event, "service_id", "ServiceID") or "").strip()
    target_id = str(_event_field(event, "target_id", "TargetID") or "").strip()
    if expected_service_id not in (service_id, target_id):
        return False
    if require_build_opt_type:
        opt_type = str(_event_field(event, "opt_type", "OptType") or "").strip().lower()
        if opt_type not in BUILD_EVENT_OPT_TYPES:
            return False
    return True


def sanitize_log_text(raw: Any) -> str:
    text = ANSI_ESCAPE_RE.sub("", str(raw or ""))
    text = BASIC_AUTH_URL_RE.sub(r"\1[redacted]@", text)

    def _clean_url(match: Any) -> str:
        raw_url = match.group(0)
        try:
            parsed = urlsplit(raw_url)
            netloc = parsed.netloc
            if "@" in netloc:
                netloc = "[redacted]@" + netloc.split("@", 1)[1]
            return urlunsplit((parsed.scheme, netloc, parsed.path, "", ""))
        except Exception:
            return "[url-redacted]"

    text = URL_RE.sub(_clean_url, text)
    text = CREDENTIAL_KV_RE.sub(r"\1[redacted]", text)
    text = text.replace("\r", " ").replace("\n", " ").strip()
    if len(text) > 512:
        text = text[:512] + "..."
    return text


def _normalize_log_entries(raw_logs: Optional[Sequence[Any]]) -> List[Dict[str, Optional[str]]]:
    entries: List[Dict[str, Optional[str]]] = []
    if not raw_logs:
        return entries

    # Bound scanned tail so huge logs cannot exhaust memory.
    sliced = list(raw_logs[-MAX_DIAGNOSE_LINES:])
    total_bytes = 0
    bounded: List[Any] = []
    for item in reversed(sliced):
        msg = item.get("message", "") if isinstance(item, dict) else str(item or "")
        size = len(str(msg).encode("utf-8", errors="ignore"))
        if bounded and total_bytes + size > MAX_DIAGNOSE_BYTES:
            break
        total_bytes += size
        bounded.append(item)
    bounded.reverse()

    for item in bounded:
        if isinstance(item, dict):
            msg = str(item.get("message") or "")
            ts = normalize_timestamp(item.get("time"))
            step = str(item.get("step") or "").strip().lower()
            status = str(item.get("status") or "").strip().lower()
        else:
            msg = str(item or "")
            ts = None
            step = ""
            status = ""
        if not msg.strip():
            continue
        entries.append({
            "message": msg,
            "clean": ANSI_ESCAPE_RE.sub("", msg).strip(),
            "time": ts,
            "step": step,
            "status": status,
        })
    return entries


def _slice_last_effective_attempt(entries: List[Dict[str, Optional[str]]]) -> List[Dict[str, Optional[str]]]:
    """Focus diagnosis on the last effective attempt, ignoring earlier retried & recovered failures."""
    if not entries:
        return []
    attempt_start = 0
    restart_markers = (
        "start with the image build application task",
        "build app version from source code start",
        "failed to execute，will try",
        "failed to execute, will try",
        "will try",
    )
    for idx, entry in enumerate(entries):
        lower = (entry.get("clean") or "").lower()
        if any(marker in lower for marker in restart_markers) and idx < len(entries) - 1:
            attempt_start = idx
    return entries[attempt_start:]


def _infer_stage_from_line(entry: Dict[str, Optional[str]]) -> Optional[str]:
    lower = (entry.get("clean") or "").lower()
    step = (entry.get("step") or "").lower()
    if _is_generic_boilerplate(lower):
        return None

    if step == "pushimage" or any(k in lower for k in (
        "[pushimage]",
        "push image",
        "pushing layer",
        "pushing to",
        "===> exporting",
        "exporting layers",
        "blobs/uploads",
    )):
        return "push_image"

    if step == "pullimage" or any(k in lower for k in (
        "[pullimage]",
        "pull image",
        "pulling from",
        "pull access denied",
        "failed to resolve source metadata",
        "拉取镜像",
        "镜像拉取",
    )):
        return "pull_image"

    if any(k in lower for k in (
        "downloading from",
        "npm err!",
        "npm ci",
        "npm install",
        "yarn install",
        "pnpm install",
        "pip install",
        "go mod download",
        "go: downloading",
        "non-resolvable parent pom",
        "could not resolve dependencies",
        "could not transfer artifact",
        "repo.maven.apache.org",
        "registry.npmjs.org",
        "pypi.org",
    )):
        return "dependencies"

    if step in ("clone-code", "pull-code", "code-version") or any(k in lower for k in (
        "git clone",
        "pull or clone code",
        "checkout svn code",
        "pull source code",
    )):
        return "fetch_source"

    if any(k in lower for k in (
        "waiting for scheduling",
        "unschedulable",
        "failedscheduling",
        "insufficient memory",
        "insufficient cpu",
        "build container created; waiting for scheduling",
    )):
        return "scheduling"

    if step == "build-code" or any(k in lower for k in (
        "===> building",
        "===> detecting",
        "start compiling the source code",
        "start parse dockerfile",
        "starting cnb build",
        "compiling ",
        "mvn ",
        "buildkit",
    )):
        return "compile"

    return None


def extract_stage_and_last_output(
    entries: List[Dict[str, Optional[str]]],
) -> Tuple[str, Optional[str]]:
    last_stage = "unknown"
    last_output_at: Optional[str] = None
    for entry in entries:
        clean = entry.get("clean") or ""
        if not clean.startswith("[BUILD STATUS]"):
            if entry.get("time"):
                last_output_at = entry["time"]
        inferred = _infer_stage_from_line(entry)
        if inferred:
            last_stage = inferred
    return last_stage, last_output_at


def _build_evidence_slice(
    entries: List[Dict[str, Optional[str]]],
    anchor_index: int,
    max_items: int = 3,
) -> List[Dict[str, Optional[str]]]:
    if not entries or anchor_index < 0 or anchor_index >= len(entries):
        return []
    start = max(0, anchor_index - 1)
    end = min(len(entries), start + max_items)
    result: List[Dict[str, Optional[str]]] = []
    seen = set()
    for entry in entries[start:end]:
        sanitized = sanitize_log_text(entry.get("clean") or entry.get("message") or "")
        if not sanitized:
            continue
        key = (entry.get("time"), sanitized)
        if key in seen:
            continue
        seen.add(key)
        result.append({
            "message": sanitized,
            "time": entry.get("time"),
        })
    return result


_GENERIC_BOILERPLATE_MARKERS = (
    "build failed, please check build logs",
    "compiling the source code failure",
    "cnb build failed",
    "cnb build job failed",
    "build code job exec failed",
    "please try again or contact customer service",
)

_PUSH_ACTION_MARKERS = (
    "pushimage",
    "push image",
    "failed to push",
    "pushing layer",
    "pushing to",
    "/blobs/uploads",
    "exporting to image",
    "write image",
)
_PUSH_DENIED_MARKERS = (
    "401",
    "403",
    "unauthorized",
    "authentication required",
    "denied",
    "forbidden",
    "access denied",
    "身份验证失败",
    "没有访问",
)

_PULL_ACTION_MARKERS = (
    "pullimage",
    "pull image",
    "pulling ",
    "pulling from",
    "pull access denied",
    "failed to resolve source metadata",
    "load metadata for ",
    "拉取镜像",
    "镜像拉取",
    "镜像不存在",
)
_PULL_FAILURE_MARKERS = (
    "401",
    "403",
    "404",
    "unauthorized",
    "authentication failed",
    "pull access denied",
    "manifest unknown",
    "not found",
    "no such host",
    "x509",
    "certificate",
    "timed out",
    "timeout",
    "connection refused",
    "network is unreachable",
    "failed",
    "失败",
)

_DEP_ACTION_MARKERS = (
    "downloading from",
    "could not transfer artifact",
    "non-resolvable parent pom",
    "maven",
    "mvn ",
    "repo.maven.apache.org",
    "npm err!",
    "npm ci",
    "npm install",
    "registry.npmjs.org",
    "yarn ",
    "pnpm ",
    "pip ",
    "pypi.org",
    "go mod",
    "go: downloading",
    "gradle",
    "composer",
    "bundle install",
    "apt-get",
    "apk add",
)
_TIMEOUT_MARKERS = (
    "timed out",
    "etimedout",
    "i/o timeout",
    "read timeout",
    "connect timeout",
    "connection timeout",
    "context deadline exceeded",
    "sockettimeoutexception",
    "超时",
)
_WHOLE_BUILD_TIMEOUT_MARKERS = (
    "exceeded maximum build time",
    "build timeout, exceeded",
)
_DOCKERFILE_CONTEXT_MARKERS = (
    "start parse dockerfile",
    "[dockerfile]",
    "[buildkit]",
    "dockerfile",
    "run npm ",
    "run pip ",
    "run mvn ",
    "run apt-get",
    "run apk ",
)


def _is_generic_boilerplate(lower: str) -> bool:
    stripped = lower.strip()
    if stripped in ("exit status 1", "exit code: 1", "error"):
        return True
    return any(marker in stripped for marker in _GENERIC_BOILERPLATE_MARKERS)


def _find_concrete_error_index(entries: List[Dict[str, Optional[str]]]) -> int:
    error_tokens = ("error", "err!", "fatal", "exception", "failed", "unauthorized", "denied", "timed out", "失败", "超时")
    for idx in range(len(entries) - 1, -1, -1):
        lower = (entries[idx].get("clean") or "").lower()
        if not lower or lower.startswith("[build status]") or _is_generic_boilerplate(lower):
            continue
        if any(tok in lower for tok in error_tokens):
            return idx
    return -1


def diagnose_failed_build_logs(
    raw_logs: Optional[Sequence[Any]],
    event_message: Optional[str] = None,
    can_manage_registry: bool = False,
) -> Tuple[str, Optional[str], Dict[str, Any]]:
    """Run deterministic Batch 1 diagnosis rules on confirmed failed build logs.

    Returns (stage, last_output_at, diagnosis_dict).
    """
    all_entries = _normalize_log_entries(raw_logs)
    attempt_entries = _slice_last_effective_attempt(all_entries)
    stage, last_output_at = extract_stage_and_last_output(attempt_entries)

    if not attempt_entries:
        return stage, last_output_at, {
            "kind": "unknown",
            "summary": "暂未获取到可分析的构建日志，未能自动识别具体原因",
            "evidence": [],
            "next_action": "none",
        }

    # Check if there is an explicit upgrade dispatch failure after build success.
    all_lower = "\n".join((e.get("clean") or "").lower() for e in attempt_entries)
    is_dockerfile = any(m in all_lower for m in _DOCKERFILE_CONTEXT_MARKERS)

    # Identify the final stage window so earlier recovered issues do not trigger false matches.
    last_stage_start = 0
    for idx in range(len(attempt_entries) - 1, -1, -1):
        inferred = _infer_stage_from_line(attempt_entries[idx])
        if inferred and inferred != stage and stage != "unknown":
            last_stage_start = idx + 1
            break
    final_window = attempt_entries[last_stage_start:] if last_stage_start < len(attempt_entries) else attempt_entries

    # Rule 1: target_push_denied (must observe BOTH push action AND denial/auth rejection in final step).
    push_action_seen = any(
        (e.get("step") == "pushimage") or any(m in (e.get("clean") or "").lower() for m in _PUSH_ACTION_MARKERS)
        for e in final_window
    )
    if push_action_seen:
        for idx in range(len(final_window) - 1, -1, -1):
            lower = (final_window[idx].get("clean") or "").lower()
            if any(m in lower for m in _PUSH_DENIED_MARKERS):
                evidence = _build_evidence_slice(final_window, idx)
                return "push_image", last_output_at, {
                    "kind": "target_push_denied",
                    "summary": "镜像推送失败，目标仓库拒绝了推送请求（认证或授权未通过）",
                    "evidence": evidence,
                    "next_action": "check_registry" if can_manage_registry else "contact_admin",
                }

    # Rule 2: source_image_pull_failed (must observe BOTH pull action AND explicit pull failure).
    pull_action_seen = any(
        (e.get("step") == "pullimage") or any(m in (e.get("clean") or "").lower() for m in _PULL_ACTION_MARKERS)
        for e in final_window
    )
    if pull_action_seen and stage not in ("push_image", "dependencies"):
        for idx in range(len(final_window) - 1, -1, -1):
            lower = (final_window[idx].get("clean") or "").lower()
            if _is_generic_boilerplate(lower):
                continue
            has_pull_ctx = (
                final_window[idx].get("step") == "pullimage"
                or any(m in lower for m in _PULL_ACTION_MARKERS)
                or pull_action_seen
            )
            if has_pull_ctx and any(m in lower for m in _PULL_FAILURE_MARKERS):
                evidence = _build_evidence_slice(final_window, idx)
                if "401" in lower or "unauthorized" in lower or "身份验证失败" in lower:
                    summary = "拉取源镜像失败，源仓库认证未通过，请核对镜像路径、标签及拉取权限"
                elif "404" in lower or "not found" in lower or "manifest unknown" in lower or "不存在" in lower:
                    summary = "拉取源镜像失败，未找到对应镜像或标签，请核对源镜像路径与标签"
                elif "x509" in lower or "certificate" in lower:
                    summary = "拉取源镜像失败，目标仓库证书校验未通过，请核对镜像地址与证书配置"
                elif any(t in lower for t in _TIMEOUT_MARKERS) or "no such host" in lower:
                    summary = "拉取源镜像失败，连接或解析源镜像仓库异常，请核对镜像地址与节点网络"
                else:
                    summary = "拉取源镜像失败，请核对镜像路径、标签、仓库解析及拉取权限"
                return "pull_image", last_output_at, {
                    "kind": "source_image_pull_failed",
                    "summary": summary,
                    "evidence": evidence,
                    "next_action": "check_source",
                }

    # Rule 3: dependency_timeout (must observe BOTH dependency download action AND timeout;
    # whole-build timeout alone must NOT match).
    dep_action_seen = any(
        any(m in (e.get("clean") or "").lower() for m in _DEP_ACTION_MARKERS)
        for e in final_window
    )
    if dep_action_seen:
        for idx in range(len(final_window) - 1, -1, -1):
            lower = (final_window[idx].get("clean") or "").lower()
            if any(w in lower for w in _WHOLE_BUILD_TIMEOUT_MARKERS):
                continue
            if any(m in lower for m in _TIMEOUT_MARKERS):
                evidence = _build_evidence_slice(final_window, idx)
                if is_dockerfile:
                    return "dependencies", last_output_at, {
                        "kind": "dependency_timeout",
                        "summary": "Dockerfile 内依赖下载超时，请回代码仓库核对 Dockerfile 依赖源配置及构建节点网络",
                        "evidence": evidence,
                        "next_action": "view_log",
                    }
                return "dependencies", last_output_at, {
                    "kind": "dependency_timeout",
                    "summary": "依赖下载超时，请核对实际依赖源配置与构建节点网络",
                    "evidence": evidence,
                    "next_action": "check_source",
                }

    # Fallback: unknown (never blame user code; omit locate button when evidence is empty).
    err_idx = _find_concrete_error_index(final_window)
    evidence = _build_evidence_slice(final_window, err_idx) if err_idx >= 0 else []
    return stage, last_output_at, {
        "kind": "unknown",
        "summary": "构建失败，暂未能自动识别明确原因，请查看原始日志进一步核实",
        "evidence": evidence,
        "next_action": "view_log" if evidence else "none",
    }


def _detect_upgrade_dispatch_failure(event: Dict[str, Any], raw_logs: Optional[Sequence[Any]] = None) -> bool:
    msg = str(_event_field(event, "message", "Message") or "").lower()
    reason = str(_event_field(event, "reason", "Reason") or "").lower()
    if "send upgrade action failed" in msg or "send upgrade action failed" in reason:
        return True
    if raw_logs:
        for entry in _normalize_log_entries(raw_logs)[-20:]:
            if "send upgrade action failed" in (entry.get("clean") or "").lower():
                return True
    return False


class _ScopedDiagnosisCache(object):
    """Thread-safe, bounded, scope-isolated TTL cache with rate limiting."""

    def __init__(self, max_entries: int = DIAGNOSE_CACHE_MAX_ENTRIES, ttl: float = DIAGNOSE_CACHE_TTL_SECONDS) -> None:
        self._lock = threading.Lock()
        self._entries: "OrderedDict[Tuple[Any, ...], Tuple[float, Dict[str, Any]]]" = OrderedDict()
        self._rate_buckets: Dict[Tuple[Any, ...], List[float]] = {}
        self._max_entries = max_entries
        self._ttl = ttl
        self._semaphore = threading.BoundedSemaphore(MAX_DIAGNOSE_CONCURRENCY)

    def check_rate_limit(self, scope_key: Tuple[Any, ...], now: Optional[float] = None) -> bool:
        ts = now if now is not None else time.monotonic()
        with self._lock:
            hits = [t for t in self._rate_buckets.get(scope_key, []) if ts - t < DIAGNOSE_RATE_WINDOW_SECONDS]
            if len(hits) >= DIAGNOSE_RATE_MAX_REQUESTS:
                self._rate_buckets[scope_key] = hits
                return False
            hits.append(ts)
            self._rate_buckets[scope_key] = hits
            return True

    def get(self, cache_key: Tuple[Any, ...], now: Optional[float] = None) -> Optional[Dict[str, Any]]:
        ts = now if now is not None else time.monotonic()
        with self._lock:
            item = self._entries.get(cache_key)
            if not item:
                return None
            expires_at, payload = item
            if ts > expires_at:
                self._entries.pop(cache_key, None)
                return None
            self._entries.move_to_end(cache_key)
            return dict(payload)

    def set(self, cache_key: Tuple[Any, ...], payload: Dict[str, Any], now: Optional[float] = None) -> None:
        ts = now if now is not None else time.monotonic()
        with self._lock:
            self._entries[cache_key] = (ts + self._ttl, dict(payload))
            self._entries.move_to_end(cache_key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._rate_buckets.clear()

    @contextmanager
    def acquire_slot(self) -> Iterator[None]:
        acquired = self._semaphore.acquire(blocking=False)
        if not acquired:
            raise BuildFeedbackError(429, "diagnosis concurrency limit exceeded", "当前诊断请求较多，请稍后再试")
        try:
            yield
        finally:
            self._semaphore.release()


class ComponentBuildFeedbackService(object):
    def __init__(self) -> None:
        self.cache = _ScopedDiagnosisCache()

    def _get_region_clients(self) -> Tuple[Any, Any]:
        from console.repositories.region_repo import region_repo
        from www.apiclient.regionapi import RegionInvokeApi
        return region_repo, RegionInvokeApi()

    def _resolve_allowed_tenant_ids(self, tenant: Any, region_name: str, region_repo_inst: Any) -> List[str]:
        tenant_region = region_repo_inst.get_team_region_by_tenant_and_region(tenant.tenant_id, region_name)
        if tenant_region and getattr(tenant_region, "region_tenant_id", None):
            return [str(tenant_region.region_tenant_id)]
        return []

    def _fetch_verified_event(
        self,
        tenant: Any,
        service: Any,
        region_name: str,
        event_id: str,
        region_repo_inst: Any,
        region_api_inst: Any,
    ) -> Dict[str, Any]:
        allowed_tenant_ids = self._resolve_allowed_tenant_ids(tenant, region_name, region_repo_inst)
        if not allowed_tenant_ids:
            raise BuildFeedbackError(404, "tenant region mapping not found", "未找到组件所属集群的团队映射")

        try:
            body = region_api_inst.get_tenant_events(region_name, tenant.tenant_name, [event_id])
        except Exception as exc:
            logger.warning("get_tenant_events failed for event %s in region %s: %s", event_id, region_name, exc)
            raise BuildFeedbackError(502, "region event query failed", "上游集群事件服务暂不可用，请稍后重试")

        events = body.get("list") if isinstance(body, dict) else None
        if not isinstance(events, list):
            raise BuildFeedbackError(502, "invalid region event response", "上游集群事件响应异常")

        matched = None
        for item in events:
            if verify_event_belongs_to_component(
                item,
                expected_event_id=event_id,
                expected_service_id=service.service_id,
                allowed_tenant_ids=allowed_tenant_ids,
                require_build_opt_type=True,
            ):
                matched = item
                break

        if matched is None:
            raise BuildFeedbackError(404, "build event not found", "未找到属于该组件的构建事件记录")
        return matched

    def _find_event_version_record(
        self,
        tenant: Any,
        service: Any,
        region_name: str,
        event_id: str,
        region_api_inst: Any,
    ) -> Optional[Dict[str, Any]]:
        try:
            body = region_api_inst.get_service_build_versions(region_name, tenant.tenant_name, service.service_alias)
        except Exception as exc:
            logger.debug("get_service_build_versions failed while enriching build %s: %s", event_id, exc)
            return None
        versions = (body.get("bean") or {}).get("list") if isinstance(body, dict) else None
        if not isinstance(versions, list):
            return None
        for item in versions:
            if isinstance(item, dict) and str(item.get("event_id") or "").strip() == event_id:
                return item
        return None

    def get_build_detail(
        self,
        user: Any,
        tenant: Any,
        service: Any,
        event_id: str,
        diagnose: bool = False,
        can_manage_registry: bool = False,
    ) -> Dict[str, Any]:
        clean_event_id = validate_event_id(event_id)
        region_name = str(getattr(service, "service_region", "") or "").strip()
        if not region_name:
            raise BuildFeedbackError(404, "service region missing", "未找到组件所属集群")

        region_repo_inst, region_api_inst = self._get_region_clients()
        event = self._fetch_verified_event(tenant, service, region_name, clean_event_id, region_repo_inst, region_api_inst)

        state = map_region_event_to_build_state(event)
        version_record = self._find_event_version_record(tenant, service, region_name, clean_event_id, region_api_inst)
        build_version = None
        version_state = None
        if version_record:
            raw_ver = str(version_record.get("build_version") or "").strip()
            build_version = raw_ver or None
            version_state = map_version_status_to_build_state(version_record.get("final_status"))

        started_at = normalize_timestamp(_event_field(event, "start_time", "StartTime", "create_time", "CreateTime"))
        finished_at = normalize_timestamp(_event_field(event, "end_time", "EndTime"))
        stage = "unknown"
        last_output_at: Optional[str] = None
        diagnosis: Optional[Dict[str, Any]] = None
        upgrade_dispatch_failed = False

        # Reconcile state conflict between event and version record for the SAME event_id.
        event_failed_version_succeeded = (state == "failed" and version_state == "succeeded")
        if event_failed_version_succeeded:
            if _detect_upgrade_dispatch_failure(event):
                state = "succeeded"
                upgrade_dispatch_failed = True
            else:
                state = "unconfirmed"
        elif state == "succeeded" and version_state == "failed":
            state = "unconfirmed"

        # Default status queries MUST NOT read logs. Only run bounded log parsing on confirmed failures
        # (or conflict reconciliation when event failed but version succeeded) when diagnose=1.
        if diagnose and (state == "failed" or event_failed_version_succeeded):
            enterprise_id = str(getattr(tenant, "enterprise_id", "") or getattr(user, "enterprise_id", "") or "")
            user_id = str(getattr(user, "user_id", "") or "")
            visibility_scope = "registry_admin" if can_manage_registry else "viewer"
            rate_scope = (enterprise_id, tenant.tenant_id, service.service_id, user_id)
            if not self.cache.check_rate_limit(rate_scope):
                raise BuildFeedbackError(429, "diagnosis rate limited", "诊断查询过于频繁，请稍后再试")

            cache_key = (enterprise_id, tenant.tenant_id, region_name, service.service_id, clean_event_id, visibility_scope)
            cached = self.cache.get(cache_key)
            if cached is not None:
                stage = cached["stage"]
                last_output_at = cached["last_output_at"]
                diagnosis = cached["diagnosis"]
            else:
                with self.cache.acquire_slot():
                    try:
                        res, rt_data = region_api_inst.get_events_log(tenant.tenant_name, region_name, clean_event_id)
                        ok_log = res and int(res.status) == 200 and isinstance(rt_data, dict)
                        raw_logs = rt_data.get("list", []) if ok_log else None
                    except Exception as exc:
                        logger.warning("get_events_log failed during build diagnosis for %s: %s", clean_event_id, exc)
                        raise BuildFeedbackError(503, "event log upstream unavailable", "构建日志服务暂不可用，请稍后重试")

                    if raw_logs is None:
                        raise BuildFeedbackError(503, "event log upstream unavailable", "构建日志服务暂不可用，请稍后重试")

                    if _detect_upgrade_dispatch_failure(event, raw_logs) and version_state == "succeeded":
                        state = "succeeded"
                        upgrade_dispatch_failed = True
                    elif state == "failed":
                        stage, last_output_at, diagnosis = diagnose_failed_build_logs(
                            raw_logs,
                            event_message=str(_event_field(event, "message", "Message") or ""),
                            can_manage_registry=can_manage_registry,
                        )
                        # Never cache empty/late-arriving logs permanently.
                        if raw_logs:
                            self.cache.set(cache_key, {
                                "stage": stage,
                                "last_output_at": last_output_at,
                                "diagnosis": diagnosis,
                            })

        result: Dict[str, Any] = {
            "event_id": clean_event_id,
            "build_version": build_version,
            "state": state,
            "stage": stage,
            "started_at": started_at,
            "finished_at": finished_at,
            "last_output_at": last_output_at,
            "diagnosis": diagnosis,
        }
        if upgrade_dispatch_failed:
            result["upgrade_dispatch_failed"] = True
        return result

    def verify_event_log_access(
        self,
        user: Any,
        tenant: Any,
        region_name: str,
        event_id: str,
        is_enterprise_admin: bool = False,
        perm_apps: Optional[Sequence[int]] = None,
        service_alias: Optional[str] = None,
    ) -> None:
        """Verify tenant, region, component, and event ownership for historical event log access."""
        clean_event_id = validate_event_id(event_id)
        if clean_event_id.startswith("vm-disk-restore-"):
            return

        region_repo_inst, region_api_inst = self._get_region_clients()
        allowed_tenant_ids = self._resolve_allowed_tenant_ids(tenant, region_name, region_repo_inst)
        if not allowed_tenant_ids:
            raise BuildFeedbackError(404, "tenant region mapping not found", "未找到团队所属集群映射")

        from console.services.group_service import group_service
        from www.models.main import TenantServiceInfo

        expected_service = None
        if service_alias:
            expected_service = TenantServiceInfo.objects.filter(
                service_alias=service_alias, tenant_id=tenant.tenant_id).first()
            if not expected_service:
                raise BuildFeedbackError(404, "service not found", "组件不存在或不属于当前团队")
            if expected_service.service_region:
                region_name = expected_service.service_region
                allowed_tenant_ids = self._resolve_allowed_tenant_ids(tenant, region_name, region_repo_inst)

        try:
            body = region_api_inst.get_tenant_events(region_name, tenant.tenant_name, [clean_event_id])
        except Exception as exc:
            logger.warning("verify_event_log_access get_tenant_events failed for %s: %s", clean_event_id, exc)
            raise BuildFeedbackError(502, "region event query failed", "上游集群事件服务暂不可用")

        events = body.get("list") if isinstance(body, dict) else None
        if not isinstance(events, list) or not events:
            raise BuildFeedbackError(404, "event not found", "未找到对应的事件记录")

        event = next(
            (item for item in events if isinstance(item, dict)
             and str(_event_field(item, "event_id", "EventID") or "").strip() == clean_event_id),
            None,
        )
        if event is None:
            raise BuildFeedbackError(404, "event not found", "未找到对应的事件记录")

        ev_tenant_id = str(_event_field(event, "tenant_id", "TenantID") or "").strip()
        if ev_tenant_id not in allowed_tenant_ids:
            raise BuildFeedbackError(404, "event tenant mismatch", "事件不属于当前团队或集群")

        ev_target = str(_event_field(event, "target", "Target") or "").strip().lower()
        ev_service_id = str(
            _event_field(event, "service_id", "ServiceID") or _event_field(event, "target_id", "TargetID") or ""
        ).strip()
        if expected_service is not None:
            if expected_service.service_id not in (
                str(_event_field(event, "service_id", "ServiceID") or "").strip(),
                str(_event_field(event, "target_id", "TargetID") or "").strip(),
            ):
                raise BuildFeedbackError(404, "event service mismatch", "事件不属于当前组件")
        if ev_target == "service" and ev_service_id:
            svc = expected_service or TenantServiceInfo.objects.filter(
                service_id=ev_service_id, tenant_id=tenant.tenant_id).first()
            if not svc:
                raise BuildFeedbackError(404, "event service not found", "事件关联的组件不属于当前团队")
            if not is_enterprise_admin and perm_apps is not None and -1 not in perm_apps:
                app = group_service.get_service_group_info(svc.service_id)
                if not app or app.ID not in perm_apps:
                    raise BuildFeedbackError(403, "no component permission", "无权查看该组件的事件日志")

    def verify_sse_event_stream_access(self, user: Any, region_name: str, event_id: str) -> None:
        """Verify authenticated user has team/region/component access to an SSE event stream."""
        clean_event_id = validate_event_id(event_id)
        if not region_name:
            raise BuildFeedbackError(400, "region_name is required", "缺少集群名称")

        from console.repositories.enterprise_repo import enterprise_user_perm_repo
        from console.repositories.perm_repo import optimized_role_perm_repo
        from console.repositories.region_repo import region_repo
        from console.services.group_service import group_service
        from www.apiclient.regionapi import RegionInvokeApi
        from www.models.main import ServiceGroup, TenantRegionInfo, Tenants, TenantServiceInfo, PermRelTenant

        enterprise_id = str(getattr(user, "enterprise_id", "") or "").strip()
        if not enterprise_id or not region_repo.get_enterprise_region_by_region_name(enterprise_id, region_name):
            raise BuildFeedbackError(404, "region not found", "集群不存在或无权访问")

        is_enterprise_admin = bool(enterprise_user_perm_repo.is_admin(enterprise_id, user.user_id))
        region_api_inst = RegionInvokeApi()
        try:
            body = region_api_inst.get_events_by_event_ids(region_name, [clean_event_id])
        except Exception as exc:
            logger.warning("verify_sse_event_stream_access failed for %s: %s", clean_event_id, exc)
            raise BuildFeedbackError(502, "region event query failed", "上游集群事件服务暂不可用")

        events = body.get("list") if isinstance(body, dict) else None
        event = None
        if isinstance(events, list):
            event = next(
                (item for item in events if isinstance(item, dict)
                 and str(_event_field(item, "event_id", "EventID") or "").strip() == clean_event_id),
                None,
            )
        if event is None:
            raise BuildFeedbackError(404, "event not found", "未找到对应的事件记录")

        region_tenant_id = str(_event_field(event, "tenant_id", "TenantID") or "").strip()
        tenant_region = TenantRegionInfo.objects.filter(
            region_name=region_name, region_tenant_id=region_tenant_id).first()
        if not tenant_region:
            raise BuildFeedbackError(404, "event tenant not found", "事件所属团队不存在")
        tenant = Tenants.objects.filter(tenant_id=tenant_region.tenant_id, enterprise_id=enterprise_id).first()
        if not tenant:
            raise BuildFeedbackError(404, "event tenant mismatch", "无权访问其他企业的事件日志")

        if is_enterprise_admin or str(tenant.creater) == str(user.user_id):
            return

        in_team = PermRelTenant.objects.filter(tenant_id=tenant.ID, user_id=user.user_id).exists()
        if not in_team:
            raise BuildFeedbackError(403, "not team member", "无权访问该团队的事件日志")

        ev_target = str(_event_field(event, "target", "Target") or "").strip().lower()
        ev_service_id = str(
            _event_field(event, "service_id", "ServiceID") or _event_field(event, "target_id", "TargetID") or ""
        ).strip()
        if ev_target == "service" and ev_service_id:
            svc = TenantServiceInfo.objects.filter(service_id=ev_service_id, tenant_id=tenant.tenant_id).first()
            if not svc:
                raise BuildFeedbackError(404, "event service not found", "事件关联组件不存在")
            all_perms = optimized_role_perm_repo.get_user_team_all_perms(
                user_id=user.user_id, tenant_id=tenant.tenant_id)
            global_perms = all_perms.get("global_perms", [])
            if 300002 in global_perms:
                return
            app = group_service.get_service_group_info(svc.service_id)
            if not app:
                raise BuildFeedbackError(403, "no component permission", "无权查看该组件日志")
            app_perms = all_perms.get("app_perms", {}).get(app.ID, [])
            is_app_creator = ServiceGroup.objects.filter(
                ID=app.ID, tenant_id=tenant.tenant_id, username=user.nick_name).exists()
            if 300002 not in app_perms and not is_app_creator:
                raise BuildFeedbackError(403, "no component permission", "无权查看该组件日志")


component_build_feedback_service = ComponentBuildFeedbackService()
