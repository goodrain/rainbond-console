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
from typing import Any, Dict, Iterator, List, Optional, Sequence, Set, Tuple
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


_STAGE_LABELS_CN = {
    "scheduling": "等待调度",
    "fetch_source": "拉取代码",
    "pull_image": "拉取镜像",
    "dependencies": "下载依赖",
    "compile": "编译构建",
    "push_image": "推送镜像",
}

_HTTP_401_403_RE = re.compile(
    r"(?:\bhttp(?:/\d(?:\.\d)?)?\s+|\bstatus(?:\s+code)?\s*[:=]?\s*|\bcode\s*[:=]?\s*|\breturned\s+)(?:401|403)\b"
    r"|\b(?:401\s+unauthorized|403\s+forbidden)\b",
    re.IGNORECASE,
)
_HTTP_404_RE = re.compile(
    r"(?:\bhttp(?:/\d(?:\.\d)?)?\s+|\bstatus(?:\s+code)?\s*[:=]?\s*|\bcode\s*[:=]?\s*|\breturned\s+)404\b"
    r"|\b404\s+not\s+found\b",
    re.IGNORECASE,
)
_HTTP_5XX_RE = re.compile(
    r"(?:\bhttp(?:/\d(?:\.\d)?)?\s+|\bstatus(?:\s+code)?\s*[:=]?\s*|\bcode\s*[:=]?\s*|\breturned\s+)50[0234]\b"
    r"|\b50[0234]\s+(?:internal\s+server\s+error|bad\s+gateway|service\s+unavailable|gateway\s+time-?out)\b",
    re.IGNORECASE,
)
_TS_ERROR_RE = re.compile(r"\bts\d{4}\s*:", re.IGNORECASE)
_RUST_ERROR_RE = re.compile(r"\berror\[e\d{4}\]", re.IGNORECASE)
_SCHEDULING_NODES_RE = re.compile(r"\b0/\d+\s+nodes?\s+are\s+available\b", re.IGNORECASE)
_GO_VERSION_REQ_RE = re.compile(r"\b(?:requires\s+go\s+1\.|go\.mod\s+file\s+indicates\s+go\s+1\.)", re.IGNORECASE)
_DEP_RECOVERY_RE = re.compile(
    r"\badded\s+\d+\s+packages?\b|\baudited\s+\d+\s+packages?\b|\bup\s+to\s+date\s+in\b"
    r"|\bsuccessfully\s+installed\b|\bfinished\s+downloading\b|\ball\s+dependencies\s+resolved\b",
    re.IGNORECASE,
)
_VALID_GIT_URL_PREFIXES = ("http://", "https://", "ssh://", "git@", "svn://", "svn+ssh://", "/")


def _infer_stage_from_line(entry: Dict[str, Optional[str]]) -> Optional[str]:
    lower = (entry.get("clean") or "").lower()
    step = (entry.get("step") or "").lower()
    if _is_generic_boilerplate(lower):
        return None

    if step in ("pushimage", "push_image", "push-image") or any(k in lower for k in (
        "[pushimage]",
        "开始推送镜像",
        "成功推送镜像",
        "push image",
        "pushing layer",
        "pushing to",
        "===> exporting",
        "exporting layers",
        "blobs/uploads",
    )):
        return "push_image"

    if step in ("pullimage", "pull_image", "pull-image") or any(k in lower for k in (
        "[pullimage]",
        "start get image:",
        "success pull image",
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

    if step in ("clone_code", "clone-code", "pull-code", "pull_code", "code-version", "code_version") or any(
        k in lower for k in (
            "start clone source code",
            "git clone",
            "pull or clone code",
            "checkout svn code",
            "update svn code",
            "pull source code",
            "访问仓库失败",
            "仓库不存在",
            "仓库为空",
            "分支不存在",
            "ssh 密钥认证失败",
            "获取代码超时",
        )
    ):
        return "fetch_source"

    if any(k in lower for k in (
        "waiting for scheduling",
        "unschedulable",
        "failedscheduling",
        "insufficient memory",
        "insufficient cpu",
        "untolerated taint",
        "build container created; waiting for scheduling",
        "build container state: pending",
    )) or _SCHEDULING_NODES_RE.search(lower):
        return "scheduling"

    if step in ("build-code", "build_code") or any(k in lower for k in (
        "===> building",
        "===> detecting",
        "[build stage] starting cnb lifecycle",
        "start compiling the source code",
        "start parse dockerfile",
        "starting cnb build",
        "compiling ",
        "mvn ",
        "buildkit",
        "npm run build",
        "yarn build",
        "pnpm build",
        "vite build",
        "next build",
        "nuxt build",
        "webpack",
        "go build",
        "cargo build",
        "gradle build",
        "dotnet build",
        "tsc ",
        "> tsc",
    )) or _has_concrete_compile_error(lower) or _has_tool_version_conflict(lower):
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


def extract_observed_stages(entries: List[Dict[str, Optional[str]]]) -> List[str]:
    observed: List[str] = []
    for entry in entries:
        inferred = _infer_stage_from_line(entry)
        if inferred and inferred not in observed:
            observed.append(inferred)
    return observed


def _build_evidence_slice(
    entries: List[Dict[str, Optional[str]]],
    anchor_index: int,
    max_items: int = 3,
    count_scope: Optional[List[Dict[str, Optional[str]]]] = None,
) -> List[Dict[str, Any]]:
    if not entries or anchor_index < 0 or anchor_index >= len(entries):
        return []
    scope_entries = count_scope if count_scope is not None else entries
    counts: Dict[str, int] = {}
    for entry in scope_entries:
        sanitized = sanitize_log_text(entry.get("clean") or entry.get("message") or "")
        if sanitized:
            counts[sanitized] = counts.get(sanitized, 0) + 1

    # Anchor on the concrete failing line first, then include up to 1 preceding non-boilerplate
    # context line and 1 following detail line while merging duplicate messages with occurrence count.
    candidate_indices = [anchor_index]
    if anchor_index - 1 >= 0:
        prev_lower = (entries[anchor_index - 1].get("clean") or "").lower()
        if prev_lower and not _is_generic_boilerplate(prev_lower):
            candidate_indices.insert(0, anchor_index - 1)
    if anchor_index + 1 < len(entries) and len(candidate_indices) < max_items:
        next_lower = (entries[anchor_index + 1].get("clean") or "").lower()
        if next_lower and not _is_generic_boilerplate(next_lower):
            candidate_indices.append(anchor_index + 1)

    result: List[Dict[str, Any]] = []
    seen_messages = set()
    for idx in candidate_indices:
        entry = entries[idx]
        sanitized = sanitize_log_text(entry.get("clean") or entry.get("message") or "")
        if not sanitized or sanitized in seen_messages:
            continue
        seen_messages.add(sanitized)
        result.append({
            "message": sanitized,
            "time": entry.get("time"),
            "count": counts.get(sanitized, 1),
            "is_primary": idx == anchor_index,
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
    "开始推送镜像",
    "push image",
    "failed to push",
    "pushing layer",
    "pushing to",
    "/blobs/uploads",
    "exporting to image",
    "write image",
)
_PUSH_DENIED_MARKERS = (
    "unauthorized",
    "authentication required",
    "denied",
    "forbidden",
    "access denied",
    "身份验证失败",
    "没有访问",
)
_PUSH_INFRA_FAILURE_MARKERS = (
    "x509",
    "certificate",
    "tls handshake",
    "no such host",
    "connection refused",
    "network is unreachable",
    "unexpected eof",
    "server gave http response to https client",
)
_DEP_FETCH_FAILURE_MARKERS = (
    "e401",
    "e403",
    "e404",
    "unauthorized",
    "forbidden",
    "checksum",
    "integrity check failed",
    "shasum check failed",
    "could not find artifact",
    "no matching distribution found",
    "unknown revision",
    "non-resolvable parent pom",
    "is not in this registry",
)
_LANGUAGE_DETECT_FAILURE_MARKERS = (
    "no buildpack groups passed detection",
    "unable to detect",
    "could not detect",
    "language not supported",
    "unrecognized language",
    "dockerfile not found",
    "no dockerfile",
    "cannot find dockerfile",
    "未识别到项目语言",
    "不支持的语言",
    "未检测到支持的开发语言",
    "找不到 dockerfile",
)

_PULL_ACTION_MARKERS = (
    "pullimage",
    "start get image:",
    "pull image",
    "pulling ",
    "pulling from",
    "pull access denied",
    "failed to resolve source metadata",
    "load metadata for ",
    "拉取镜像",
    "镜像拉取",
    "镜像不存在",
    "镜像架构不匹配",
)
_PULL_ARCH_MISMATCH_MARKERS = (
    "镜像架构不匹配",
    "no match for platform in manifest",
    "no match for platform",
    "no matching manifest",
    "no manifest found for platform",
    "does not match the specified platform",
    "does not match the detected host platform",
    "image might be filtered out",
)
_PULL_FAILURE_MARKERS = (
    *_PULL_ARCH_MISMATCH_MARKERS,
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

_GIT_ACTION_MARKERS = (
    "start clone source code",
    "pull or clone code",
    "git clone",
    "checkout svn code",
    "update svn code",
    "pull source code",
)
_GIT_FAILURE_MARKERS = (
    "访问仓库失败",
    "仓库不存在",
    "仓库为空",
    "分支不存在",
    "访问权限不足",
    "用户名或密码错误",
    "ssh 密钥认证失败",
    "create ssh public keys error",
    "获取代码超时",
    "网络连接失败",
    "repository not found",
    "authentication failed",
    "could not read username",
    "couldn't find remote ref",
    "permission denied (publickey)",
    "fatal: unable to access",
    "fatal: remote error",
    "checkout svn code failed",
    "update svn code failed",
)
_GIT_NETWORK_MARKERS = (
    "网络连接失败",
    "获取代码超时",
    "dial tcp",
    "connection refused",
    "no route to host",
    "network is unreachable",
    "no such host",
    "i/o timeout",
    "connection timed out",
    "context deadline exceeded",
)

_SCHEDULING_FAILURE_MARKERS = (
    "unschedulable",
    "failedscheduling",
    "insufficient cpu",
    "insufficient memory",
    "untolerated taint",
    "didn't match pod",
    "didn't match node",
)
_OOM_MARKERS = (
    "oomkilled",
    "out of memory",
    "java.lang.outofmemoryerror",
    "javascript heap out of memory",
    "cgroup out of memory",
    "killed process",
)
_DISK_FULL_MARKERS = (
    "no space left on device",
    "enospc",
    "diskpressure",
    "ephemeral-storage",
    "exceeded its local ephemeral storage limit",
)
_TOOL_VERSION_MARKERS = (
    "unsupportedclassversionerror",
    "class file has wrong version",
    "invalid target release",
    "source option ",
    "target option ",
    "unsupported engine",
    "engine \"node\" is incompatible",
    "requires a different python",
    "requires php ",
)
_COMPILE_ERROR_MARKERS = (
    "compilation error",
    "cannot find symbol",
    "does not exist",
    "maven-compiler-plugin",
    "syntaxerror:",
    "referenceerror:",
    "cannot find module",
    "module not found:",
    "cannot find package",
    "syntax error:",
    "indentationerror:",
    "modulenotfounderror:",
    "importerror:",
    "undefined:",
    "fatal error:",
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


_BENIGN_BUILDKIT_WARNING_MARKERS = (
    "failed check for fsverity support",
    "enable fsverity failed",
    "local cache import at ",
)
_BUILDKIT_LOAD_META_RE = re.compile(r"^#(\d+)\s+\[internal\]\s+load metadata for\b", re.IGNORECASE)
_BUILDKIT_FROM_STEP_RE = re.compile(r"^#(\d+)\s+\[[^\]]+\]\s+from\b", re.IGNORECASE)
_BUILDKIT_STEP_DONE_RE = re.compile(r"^#(\d+)\s+done\b", re.IGNORECASE)
_BUILDKIT_BUILD_STEP_RE = re.compile(
    r"^#\d+\s+\[[^\]]+\]\s+(?:run|copy|add|workdir|env|cmd|entrypoint)\b",
    re.IGNORECASE,
)
_BUILDKIT_PROCESS_ERROR_RE = re.compile(
    r"^#\d+\s+error:\s+process\s+\".*\"\s+did not complete successfully:\s+exit code:\s+\d+",
    re.IGNORECASE,
)


def _is_benign_buildkit_warning(lower: str) -> bool:
    if any(marker in lower for marker in _BENIGN_BUILDKIT_WARNING_MARKERS):
        return True
    return "level=warning" in lower and ("fsverity" in lower or "cache import" in lower)


def _is_generic_boilerplate(lower: str) -> bool:
    stripped = lower.strip()
    if stripped in ("exit status 1", "exit code: 1", "error") or re.fullmatch(
        r"(?:command\s+)?exited\s+with\s+(?:status|code)\s+\d+|exit\s+(?:status|code)\s*:?\s*\d+",
        stripped,
    ):
        return True
    return any(marker in stripped for marker in _GENERIC_BOILERPLATE_MARKERS)


def _slice_pull_window(entries: List[Dict[str, Optional[str]]]) -> List[Dict[str, Optional[str]]]:
    """Slice after recovered pull steps, including BuildKit metadata/FROM steps followed by DONE or RUN."""
    window = _slice_after_recovery(entries, ("success pull image", "成功拉取镜像"))
    if not window:
        return []
    buildkit_pull_steps: Set[str] = set()
    completed_pull_steps: Set[str] = set()
    last_pull_done_idx = -1
    first_build_step_after_pull = -1
    for idx, entry in enumerate(window):
        clean = (entry.get("clean") or "").strip()
        meta_match = _BUILDKIT_LOAD_META_RE.match(clean)
        if meta_match:
            buildkit_pull_steps.add(meta_match.group(1))
            continue
        from_match = _BUILDKIT_FROM_STEP_RE.match(clean)
        if from_match:
            buildkit_pull_steps.add(from_match.group(1))
            continue
        done_match = _BUILDKIT_STEP_DONE_RE.match(clean)
        if done_match and done_match.group(1) in buildkit_pull_steps:
            completed_pull_steps.add(done_match.group(1))
            last_pull_done_idx = idx
            continue
        if buildkit_pull_steps and first_build_step_after_pull < 0 and _BUILDKIT_BUILD_STEP_RE.match(clean):
            first_build_step_after_pull = idx
    if buildkit_pull_steps and (buildkit_pull_steps <= completed_pull_steps or first_build_step_after_pull >= 0):
        cut = max(last_pull_done_idx + 1, first_build_step_after_pull)
        return window[cut:] if cut < len(window) else []
    return window


def _slice_after_recovery(
    entries: List[Dict[str, Optional[str]]],
    recovery_markers: Tuple[str, ...],
) -> List[Dict[str, Optional[str]]]:
    cut = 0
    for idx, entry in enumerate(entries):
        lower = (entry.get("clean") or "").lower()
        if any(m in lower for m in recovery_markers):
            cut = idx + 1
    return entries[cut:] if cut < len(entries) else []


def _slice_after_regex_recovery(
    entries: List[Dict[str, Optional[str]]],
    pattern: Any,
) -> List[Dict[str, Optional[str]]]:
    cut = 0
    for idx, entry in enumerate(entries):
        clean = entry.get("clean") or ""
        if pattern.search(clean):
            cut = idx + 1
    return entries[cut:] if cut < len(entries) else []


def _find_concrete_error_index(entries: List[Dict[str, Optional[str]]]) -> int:
    """Return the FIRST concrete non-boilerplate error line in the final failing window."""
    error_tokens = ("error", "err!", "fatal", "exception", "failed", "unauthorized", "denied", "timed out", "失败", "超时")
    for idx, entry in enumerate(entries):
        lower = (entry.get("clean") or "").lower()
        if not lower or lower.startswith("[build status]") or _is_generic_boilerplate(lower) or _is_benign_buildkit_warning(lower):
            continue
        if any(tok in lower for tok in error_tokens):
            return idx
    return -1


def _has_tool_version_conflict(lower: str) -> bool:
    if any(m in lower for m in _TOOL_VERSION_MARKERS):
        if "source option " in lower or "target option " in lower:
            return "no longer supported" in lower
        return True
    return bool(_GO_VERSION_REQ_RE.search(lower))


def _has_concrete_compile_error(lower: str) -> bool:
    if _is_generic_boilerplate(lower) or lower.startswith("[build status]"):
        return False
    if any(m in lower for m in _COMPILE_ERROR_MARKERS):
        if "does not exist" in lower and "package " not in lower:
            return False
        if "fatal error:" in lower and "no such file" not in lower and "cannot" not in lower:
            return False
        return True
    return bool(_TS_ERROR_RE.search(lower) or _RUST_ERROR_RE.search(lower))


def _diagnosis_payload(
    kind: str,
    summary: str,
    first_responder: str,
    handoff: str,
    evidence: List[Dict[str, Any]],
    next_action: str,
) -> Dict[str, Any]:
    return {
        "kind": kind,
        "summary": summary,
        "first_responder": first_responder,
        "handoff": handoff,
        "evidence": evidence,
        "next_action": next_action,
    }


def diagnose_failed_build_logs(
    raw_logs: Optional[Sequence[Any]],
    event_message: Optional[str] = None,
    can_manage_registry: bool = False,
) -> Tuple[str, Optional[str], Dict[str, Any]]:
    """Run deterministic diagnosis rules on confirmed failed build logs.

    Returns (stage, last_output_at, diagnosis_dict).
    """
    all_entries = _normalize_log_entries(raw_logs)
    attempt_entries = _slice_last_effective_attempt(all_entries)
    stage, last_output_at = extract_stage_and_last_output(attempt_entries)

    if not attempt_entries:
        return stage, last_output_at, _diagnosis_payload(
            kind="unknown",
            summary="暂未获取到可分析的构建日志，未能自动识别具体原因",
            first_responder="暂未获取到可分析的构建日志，请尝试重新获取诊断，或联系平台运维核对构建事件与日志服务。",
            handoff="平台构建日志服务可能存在异常，如重试后仍无法获取，请复制诊断信息并联系平台技术支持。",
            evidence=[],
            next_action="none",
        )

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

    # Rule 1: pod_scheduling_failed (only on confirmed failure; pending/running is handled separately).
    if stage in ("scheduling", "unknown"):
        for idx, entry in enumerate(final_window):
            lower = (entry.get("clean") or "").lower()
            if any(m in lower for m in _SCHEDULING_FAILURE_MARKERS) or _SCHEDULING_NODES_RE.search(lower):
                evidence = _build_evidence_slice(final_window, idx, count_scope=attempt_entries)
                return "scheduling", last_output_at, _diagnosis_payload(
                    kind="pod_scheduling_failed",
                    summary="构建任务调度失败，未能为构建 Pod 分配可用节点",
                    first_responder="当前没有满足资源要求的构建节点，请联系集群管理员检查节点资源余量、污点及调度配置。",
                    handoff="",
                    evidence=evidence,
                    next_action="contact_admin",
                )

    # Rule 2: build_oom_killed (explicit OOM evidence required; bare exit code 137 MUST NOT match).
    for idx, entry in enumerate(final_window):
        lower = (entry.get("clean") or "").lower()
        if any(m in lower for m in _OOM_MARKERS):
            if "killed process" in lower and "out of memory" not in lower:
                continue
            evidence = _build_evidence_slice(final_window, idx, count_scope=attempt_entries)
            return stage, last_output_at, _diagnosis_payload(
                kind="build_oom_killed",
                summary="构建容器因内存限制被终止",
                first_responder="构建过程超出容器内存限制，请联系运维核对构建容器内存限额，并结合应用开发者排查编译阶段内存用量。",
                handoff="",
                evidence=evidence,
                next_action="contact_admin",
            )

    # Rule 3: build_disk_full (never claim the entire node disk is full).
    for idx, entry in enumerate(final_window):
        lower = (entry.get("clean") or "").lower()
        if any(m in lower for m in _DISK_FULL_MARKERS):
            evidence = _build_evidence_slice(final_window, idx, count_scope=attempt_entries)
            return stage, last_output_at, _diagnosis_payload(
                kind="build_disk_full",
                summary="构建写入时提示空间不足",
                first_responder="构建写入空间不足，请联系运维核对构建容器临时存储限额与缓存目录空间，并排查构建产物及缓存体积。",
                handoff="",
                evidence=evidence,
                next_action="contact_admin",
            )

    # Rule 4: target_push_denied (push action + denial/HTTP 401/403 in same unrecovered push window).
    push_window = _slice_after_recovery(final_window, ("成功推送镜像", "success push image"))
    push_action_seen = any(
        (e.get("step") in ("pushimage", "push_image", "push-image"))
        or any(m in (e.get("clean") or "").lower() for m in _PUSH_ACTION_MARKERS)
        for e in push_window
    )
    if push_action_seen:
        for idx, entry in enumerate(push_window):
            lower = (entry.get("clean") or "").lower()
            if any(m in lower for m in _PUSH_DENIED_MARKERS) or _HTTP_401_403_RE.search(lower):
                evidence = _build_evidence_slice(push_window, idx, count_scope=attempt_entries)
                return "push_image", last_output_at, _diagnosis_payload(
                    kind="target_push_denied",
                    summary="镜像推送失败，目标仓库拒绝了推送请求",
                    first_responder="目标镜像仓库拒绝了推送请求，请联系仓库管理员或平台运维核对目标仓地址、推送账号及写权限。",
                    handoff="",
                    evidence=evidence,
                    next_action="check_registry" if can_manage_registry else "contact_admin",
                )
        for idx, entry in enumerate(push_window):
            lower = (entry.get("clean") or "").lower()
            if (
                _HTTP_5XX_RE.search(lower)
                or any(m in lower for m in _PUSH_INFRA_FAILURE_MARKERS)
                or any(t in lower for t in _TIMEOUT_MARKERS)
            ):
                evidence = _build_evidence_slice(push_window, idx, count_scope=attempt_entries)
                if "x509" in lower or "certificate" in lower or "tls" in lower:
                    summary = "镜像推送失败，目标镜像仓库证书或 TLS 校验异常"
                elif _HTTP_5XX_RE.search(lower):
                    summary = "镜像推送失败，目标镜像仓库服务返回异常（5xx）"
                else:
                    summary = "镜像推送失败，连接目标镜像仓库超时或网络异常"
                return "push_image", last_output_at, _diagnosis_payload(
                    kind="target_push_failed",
                    summary=summary,
                    first_responder="目标镜像仓库服务或网络连接异常，请联系仓库管理员或平台运维检查目标仓状态、TLS 证书及网络连通性。",
                    handoff="",
                    evidence=evidence,
                    next_action="check_registry" if can_manage_registry else "contact_admin",
                )

    # Rule 5: git_fetch_failed (Git action or explicit Git failure in fetch_source stage).
    git_action_seen = stage == "fetch_source" or any(
        (e.get("step") in ("clone_code", "clone-code", "pull-code", "pull_code", "code-version", "code_version"))
        or any(m in (e.get("clean") or "").lower() for m in _GIT_ACTION_MARKERS)
        for e in final_window
    )
    if git_action_seen and stage in ("fetch_source", "unknown"):
        for idx, entry in enumerate(final_window):
            lower = (entry.get("clean") or "").lower()
            if _is_generic_boilerplate(lower):
                continue
            if (
                any(m in lower for m in _GIT_FAILURE_MARKERS)
                or _HTTP_401_403_RE.search(lower)
                or _HTTP_404_RE.search(lower)
            ):
                evidence = _build_evidence_slice(final_window, idx, count_scope=attempt_entries)
                is_net_err = any(m in lower for m in _GIT_NETWORK_MARKERS)
                if is_net_err:
                    summary = "拉取代码失败，构建环境无法连接 Git 仓库"
                    first_responder = (
                        "构建环境无法连接目标 Git 仓库，请先核对仓库地址；若地址正确，请联系运维人员检查构建环境的网络连通性与 DNS 解析。"
                    )
                else:
                    summary = "拉取代码失败，无法访问 Git 仓库"
                    first_responder = "请核对仓库地址、分支及访问权限。若配置正确，请联系运维人员检查构建环境的网络连通性。"
                return "fetch_source", last_output_at, _diagnosis_payload(
                    kind="git_fetch_failed",
                    summary=summary,
                    first_responder=first_responder,
                    handoff="",
                    evidence=evidence,
                    next_action="check_source",
                )

    # Rule 6: source_image_pull_failed (pull action + failure in same unrecovered pull window).
    pull_window = _slice_pull_window(final_window)
    pull_action_idx = -1
    for idx, entry in enumerate(pull_window):
        if (entry.get("step") in ("pullimage", "pull_image", "pull-image")) or any(
            m in (entry.get("clean") or "").lower() for m in _PULL_ACTION_MARKERS
        ):
            pull_action_idx = idx
            break
    pull_action_seen = pull_action_idx >= 0
    if pull_action_seen and stage not in ("push_image", "dependencies", "fetch_source"):
        active_pull_window = pull_window[pull_action_idx:]
        for idx, entry in enumerate(active_pull_window):
            lower = (entry.get("clean") or "").lower()
            if _is_generic_boilerplate(lower) or _is_benign_buildkit_warning(lower):
                continue
            if any(m in lower for m in _PULL_ARCH_MISMATCH_MARKERS):
                evidence = _build_evidence_slice(active_pull_window, idx, count_scope=attempt_entries)
                return "pull_image", last_output_at, _diagnosis_payload(
                    kind="source_image_pull_failed",
                    summary="拉取源镜像失败，镜像架构与当前构建环境不匹配",
                    first_responder="源镜像不包含当前构建环境架构对应的镜像版本，请更换支持当前架构的镜像（或多架构镜像），或在对应架构的集群节点上构建部署。",
                    handoff="",
                    evidence=evidence,
                    next_action="check_source",
                )
        for idx, entry in enumerate(active_pull_window):
            lower = (entry.get("clean") or "").lower()
            if (
                _is_generic_boilerplate(lower)
                or _is_benign_buildkit_warning(lower)
                or _BUILDKIT_PROCESS_ERROR_RE.match(lower.strip())
            ):
                continue
            if (
                any(m in lower for m in _PULL_FAILURE_MARKERS)
                or _HTTP_401_403_RE.search(lower)
                or _HTTP_404_RE.search(lower)
            ):
                evidence = _build_evidence_slice(active_pull_window, idx, count_scope=attempt_entries)
                if _HTTP_401_403_RE.search(lower) or "unauthorized" in lower or "身份验证失败" in lower:
                    summary = "拉取源镜像失败，源仓库未通过认证或授权"
                elif _HTTP_404_RE.search(lower) or "not found" in lower or "manifest unknown" in lower or "不存在" in lower:
                    summary = "拉取源镜像失败，未找到对应镜像或标签"
                elif "x509" in lower or "certificate" in lower:
                    summary = "拉取源镜像失败，源仓库证书校验未通过"
                elif any(t in lower for t in _TIMEOUT_MARKERS) or "no such host" in lower:
                    summary = "拉取源镜像失败，连接或解析源镜像仓库异常"
                else:
                    summary = "拉取源镜像失败，无法读取源镜像"
                return "pull_image", last_output_at, _diagnosis_payload(
                    kind="source_image_pull_failed",
                    summary=summary,
                    first_responder="请核对源镜像地址与标签；如为私有镜像仓库，请联系仓库管理员确认拉取权限及网络连通性。",
                    handoff="",
                    evidence=evidence,
                    next_action="check_source",
                )

    # Rule 7: dependency_timeout & dependency_fetch_failed
    # (only inside unrecovered dependency window and NOT after logs have transitioned into compile).
    dep_window = _slice_after_regex_recovery(final_window, _DEP_RECOVERY_RE)
    dep_action_seen = stage != "compile" and any(
        any(m in (e.get("clean") or "").lower() for m in _DEP_ACTION_MARKERS)
        for e in dep_window
    )
    if dep_action_seen:
        for idx, entry in enumerate(dep_window):
            lower = (entry.get("clean") or "").lower()
            if any(w in lower for w in _WHOLE_BUILD_TIMEOUT_MARKERS):
                continue
            if any(m in lower for m in _TIMEOUT_MARKERS):
                evidence = _build_evidence_slice(dep_window, idx, count_scope=attempt_entries)
                if is_dockerfile:
                    return "dependencies", last_output_at, _diagnosis_payload(
                        kind="dependency_timeout",
                        summary="Dockerfile 内依赖下载超时",
                        first_responder="请核对代码仓库 Dockerfile 中的依赖源地址；若使用共享源或需代理出网，请联系运维检查构建环境网络。",
                        handoff="",
                        evidence=evidence,
                        next_action="view_log",
                    )
                return "dependencies", last_output_at, _diagnosis_payload(
                    kind="dependency_timeout",
                    summary="依赖下载超时",
                    first_responder="请核对构建源中的依赖源配置；若使用共享源或需要代理访问外网，请联系运维检查构建环境网络。",
                    handoff="",
                    evidence=evidence,
                    next_action="check_source",
                )
        for idx, entry in enumerate(dep_window):
            lower = (entry.get("clean") or "").lower()
            if _is_generic_boilerplate(lower):
                continue
            if (
                any(m in lower for m in _DEP_FETCH_FAILURE_MARKERS)
                or _HTTP_401_403_RE.search(lower)
                or _HTTP_404_RE.search(lower)
            ):
                evidence = _build_evidence_slice(dep_window, idx, count_scope=attempt_entries)
                if (
                    _HTTP_401_403_RE.search(lower)
                    or "e401" in lower
                    or "e403" in lower
                    or "unauthorized" in lower
                    or "forbidden" in lower
                ):
                    summary = "依赖下载失败，依赖仓库未通过认证或权限校验"
                elif "checksum" in lower or "integrity" in lower or "shasum" in lower:
                    summary = "依赖下载失败，依赖包完整性校验未通过"
                else:
                    summary = "依赖下载失败，未找到对应依赖包或版本"
                return "dependencies", last_output_at, _diagnosis_payload(
                    kind="dependency_fetch_failed",
                    summary=summary,
                    first_responder=(
                        "请核对项目依赖声明版本与构建源中的私有依赖源配置；涉及私库授权时请联系仓库管理员核对。"
                        if not is_dockerfile
                        else "请核对代码仓库 Dockerfile 中的依赖版本号、源地址与访问凭证。"
                    ),
                    handoff="",
                    evidence=evidence,
                    next_action="view_log" if is_dockerfile else "check_source",
                )

    # Rule 8: language_detect_failed (unrecognized project language or missing Dockerfile).
    for idx, entry in enumerate(final_window):
        lower = (entry.get("clean") or "").lower()
        if any(m in lower for m in _LANGUAGE_DETECT_FAILURE_MARKERS):
            evidence = _build_evidence_slice(final_window, idx, count_scope=attempt_entries)
            resolved_stage = stage if stage != "unknown" else "compile"
            return resolved_stage, last_output_at, _diagnosis_payload(
                kind="language_detect_failed",
                summary="未能识别项目语言或构建方式",
                first_responder=(
                    "请核对代码仓库根目录结构、语言特征文件（如 pom.xml、package.json、Dockerfile）"
                    "以及构建源中的子目录或 Dockerfile 路径。"
                ),
                handoff="",
                evidence=evidence,
                next_action="check_source",
            )

    # Rule 8: tool_version_mismatch (explicit language/tool version conflict).
    for idx, entry in enumerate(final_window):
        lower = (entry.get("clean") or "").lower()
        if _has_tool_version_conflict(lower):
            evidence = _build_evidence_slice(final_window, idx, count_scope=attempt_entries)
            resolved_stage = stage if stage != "unknown" else "compile"
            return resolved_stage, last_output_at, _diagnosis_payload(
                kind="tool_version_mismatch",
                summary="构建工具或语言版本与项目要求冲突",
                first_responder="当前编译环境与项目要求的工具或语言版本不匹配，请前往构建源调整对应版本后重新构建。",
                handoff="",
                evidence=evidence,
                next_action="check_source",
            )

    # Rule 9: compile_error (explicit compile/syntax/module error; bare exit code stays unknown).
    if stage not in ("scheduling", "fetch_source", "pull_image", "push_image"):
        for idx, entry in enumerate(final_window):
            lower = (entry.get("clean") or "").lower()
            if _has_concrete_compile_error(lower):
                evidence = _build_evidence_slice(final_window, idx, count_scope=attempt_entries)
                resolved_stage = stage if stage != "unknown" else "compile"
                return resolved_stage, last_output_at, _diagnosis_payload(
                    kind="compile_error",
                    summary="代码编译或打包失败，日志中存在明确报错",
                    first_responder="代码编译或打包阶段存在明确报错，请应用开发者查看首个有效报错信息，核对代码、依赖声明与构建工具版本。",
                    handoff="",
                    evidence=evidence,
                    next_action="view_log",
                )

    # Fallback: unknown (preserve confirmed stage; never blame user code or force responsibility).
    err_idx = _find_concrete_error_index(final_window)
    evidence = _build_evidence_slice(final_window, err_idx, count_scope=attempt_entries) if err_idx >= 0 else []
    stage_cn = _STAGE_LABELS_CN.get(stage)
    summary = f"在「{stage_cn}」阶段构建失败，暂未能自动识别明确原因" if stage_cn else "构建失败，暂未能自动识别明确原因"
    return stage, last_output_at, _diagnosis_payload(
        kind="unknown",
        summary=summary,
        first_responder="请对照上方关键报错与下方原始日志核对构建配置和运行环境；如需进一步排查，请联系运维协助检查。",
        handoff="",
        evidence=evidence,
        next_action="view_log" if evidence else "none",
    )


def evaluate_build_preflight(service: Any) -> Dict[str, Any]:
    """Run deterministic, zero-network read-only pre-build configuration checks.

    Deterministic syntax/missing-required-field issues return level="error" (blocking).
    Ambiguous or mutable settings return level="warning" (advisory, still allowed to proceed).
    Never performs external network calls from Console to avoid false blocks on private networks.
    """
    if not is_supported_manual_build_service(service):
        return {"eligible": False, "can_proceed": True, "items": []}

    source = str(getattr(service, "service_source", "") or "").strip().lower()
    items: List[Dict[str, str]] = []

    if source == "source_code":
        git_url = str(getattr(service, "git_url", "") or "").strip()
        code_version = str(getattr(service, "code_version", "") or "").strip()
        if not git_url:
            items.append({
                "level": "error",
                "code": "missing_git_url",
                "title": "未配置代码仓库地址",
                "detail": "请先在构建源中填写有效的代码仓库地址后再发起构建。",
                "action": "check_source",
            })
        elif any(ch.isspace() for ch in git_url) or not git_url.lower().startswith(_VALID_GIT_URL_PREFIXES):
            items.append({
                "level": "error",
                "code": "invalid_git_url",
                "title": "代码仓库地址格式无效",
                "detail": "仓库地址包含空白字符或缺少有效协议前缀（如 https://、git@、ssh://），请先在构建源修正。",
                "action": "check_source",
            })
        if not code_version:
            items.append({
                "level": "warning",
                "code": "empty_code_version",
                "title": "未指定构建分支或标签",
                "detail": "当前未明确填写分支或标签，将按默认分支拉取；如非预期可先前往构建源核对，也可直接继续构建。",
                "action": "check_source",
            })
    elif source in ("docker_image", "docker_run", "docker_compose"):
        image = str(getattr(service, "image", "") or "").strip()
        if not image:
            items.append({
                "level": "error",
                "code": "missing_image",
                "title": "未配置源镜像地址",
                "detail": "请先在构建源中填写源镜像地址后再发起构建。",
                "action": "check_source",
            })
        elif any(ch.isspace() for ch in image):
            items.append({
                "level": "error",
                "code": "invalid_image",
                "title": "源镜像地址格式无效",
                "detail": "源镜像地址包含空白字符，请先在构建源修正后再发起构建。",
                "action": "check_source",
            })
        else:
            last_segment = image.rsplit("/", 1)[-1]
            has_digest = "@sha256:" in image.lower()
            has_tag = ":" in last_segment
            is_latest = has_tag and last_segment.rsplit(":", 1)[-1].lower() == "latest"
            if not has_digest and (not has_tag or is_latest):
                items.append({
                    "level": "warning",
                    "code": "mutable_image_tag",
                    "title": "源镜像未锁定固定版本标签",
                    "detail": "当前镜像未指定固定标签或使用 latest，构建结果可能随上游镜像变动；可先修改构建源，也可直接继续构建。",
                    "action": "check_source",
                })

    has_blocking = any(item["level"] == "error" for item in items)
    return {
        "eligible": True,
        "can_proceed": not has_blocking,
        "items": items,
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
        observed_stages: List[str] = []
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
                observed_stages = list(cached.get("observed_stages") or [])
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
                        attempt_entries = _slice_last_effective_attempt(_normalize_log_entries(raw_logs))
                        observed_stages = extract_observed_stages(attempt_entries)
                        stage, last_output_at, diagnosis = diagnose_failed_build_logs(
                            raw_logs,
                            event_message=str(_event_field(event, "message", "Message") or ""),
                            can_manage_registry=can_manage_registry,
                        )
                        if stage != "unknown" and stage not in observed_stages:
                            observed_stages.append(stage)
                        # Never cache empty/late-arriving logs permanently.
                        if raw_logs:
                            self.cache.set(cache_key, {
                                "stage": stage,
                                "observed_stages": observed_stages,
                                "last_output_at": last_output_at,
                                "diagnosis": diagnosis,
                            })

        result: Dict[str, Any] = {
            "event_id": clean_event_id,
            "build_version": build_version,
            "state": state,
            "stage": stage,
            "observed_stages": observed_stages,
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
