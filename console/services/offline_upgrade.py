"""Fixed-path, bounded transport for administrator offline upgrade operations."""
import json
import re
from urllib.parse import urlsplit

import urllib3

from console.exception.main import ServiceHandleException
from console.repositories.app import service_repo
from console.repositories.app_config import env_var_repo
from console.utils.cnb_build import get_cnb_policy_definition, resolve_build_strategy, sanitize_build_env_dict_for_language
from django.db.models import Q
from www.apiclient.regionapibaseclient import Configuration

MAX_CHUNK_BYTES = 20 << 20
MAX_JSON_BYTES = 1 << 20
MAX_RESPONSE_BYTES = 4 << 20
_ID = r"[a-f0-9]{32}"
_ENVIRONMENT = r"[a-f0-9]{64}"
_PATHS = {
    "GET":
    re.compile(r"^/(?:packages(?:/" + _ID + r")?|operations(?:/" + _ID + r"(?:/logs)?)?|build-environments)$"),
    "POST": re.compile("".join((r"^/(?:packages|operations|packages/", _ID,
                                r"/(?:complete|plans)|operations/", _ID,
                                r"/retry|build-environments/", _ENVIRONMENT, r"/plans)$"))),
    "PUT":
    re.compile(r"^/packages/" + _ID + r"/content$"),
}

_RUNTIME_KEYS = {
    "java": ("BP_JVM_VERSION", "BUILD_RUNTIMES", "RUNTIMES"),
    "nodejs": ("CNB_NODE_VERSION", "BP_NODE_VERSION", "BUILD_RUNTIMES", "RUNTIMES"),
    "python": ("BP_CPYTHON_VERSION", "BUILD_RUNTIMES", "RUNTIMES"),
    "golang": ("BP_GO_VERSION", "BUILD_GOVERSION", "GOVERSION"),
    "dotnet": ("BP_DOTNET_FRAMEWORK_VERSION", ),
    "php": ("BP_PHP_VERSION", "BUILD_RUNTIMES", "RUNTIMES"),
}
_USAGE_FIELDS = tuple(sorted({"BUILD_TYPE", "TYPE"} | {key for keys in _RUNTIME_KEYS.values() for key in keys}))


def collect_runtime_usage(enterprise_id, region_name):
    """Build a server-owned inventory without reading unrelated environment values.

    Source-file constraints are not stored here. Missing or conflicting explicit
    runtime selections remain unknown, never an invented proof of compatibility.
    """
    components = []
    try:
        services = service_repo.get_service_by_region(enterprise_id, region_name).order_by("service_id")
        for index, service in enumerate(services.iterator(chunk_size=200)):
            if index >= 5000:
                raise ValueError("runtime inventory exceeds supported size")
            query = env_var_repo.get_service_env(service.tenant_id, service.service_id)
            build_scope = Q(attr_name__startswith="BUILD_") | Q(attr_name__startswith="CNB_") | Q(scope="build")
            raw = dict(query.filter(build_scope, attr_name__in=_USAGE_FIELDS).values_list("attr_name", "attr_value"))
            language = service.language or ""
            if str(language).strip().lower() == "static":
                # Pure static builds require Nginx, not a Node runtime. Combined
                # Node/static source types still follow normal Node policy below.
                continue
            sanitized = sanitize_build_env_dict_for_language(raw, language)
            strategy = resolve_build_strategy(service.build_strategy, sanitized)
            # Sanitization deliberately removes CNB markers on unknown languages;
            # retain those rows as unknown instead of claiming that they are unused.
            if strategy != "cnb" and resolve_build_strategy(service.build_strategy, raw) != "cnb":
                continue
            definition = get_cnb_policy_definition(language)
            canonical = definition["policy_key"] if definition else {
                "openjdk": "java",
                "node": "nodejs"
            }.get(str(language).strip().lower(), "")
            versions = [
                str(sanitized[key]).strip() for key in _RUNTIME_KEYS.get(canonical, ())
                if sanitized.get(key) is not None and str(sanitized[key]).strip()
            ]
            version = versions[0] if versions else ""
            unknown = any((not canonical, not version, len(set(versions)) > 1,
                           version.lower() in ("auto", "default", "latest", "*")))
            component = {"service_id": service.service_id, "language": canonical, "version": version, "unknown": unknown}
            arch = str(getattr(service, "arch", "") or "").strip().lower()
            if arch:
                component["arch"] = {"x86_64": "amd64", "x64": "amd64", "aarch64": "arm64"}.get(arch, arch)
            components.append(component)
        return {"schema_version": 1, "complete": True, "components": components}
    except Exception:
        raise ServiceHandleException("runtime usage inventory unavailable", msg_show="无法核实当前集群构建语言用量，请稍后重试",
                                     status_code=503) from None


def allowed_request(method, path):
    return isinstance(path, str) and method in _PATHS and _PATHS[method].fullmatch(path) is not None


def bounded_chunks(stream, length):
    """Read exactly one bounded chunk without buffering the complete upload."""
    remaining = length
    while remaining:
        block = stream.read(min(65536, remaining))
        if not block or not isinstance(block, bytes) or len(block) > remaining:
            raise ValueError("incomplete upload chunk")
        remaining -= len(block)
        yield block


def proxy_region_request(api, region, endpoint, token, method, path, body=None, headers=None):
    if not allowed_request(method, path):
        raise ValueError("unsupported offline operation")
    supplied = dict(headers or {})
    permitted = {"Content-Length", "Upload-Offset"} if method == "PUT" else {"Idempotency-Key"}
    if set(supplied) - permitted:
        raise ValueError("unsupported offline request headers")
    origin = urlsplit(endpoint)
    unsafe_origin = any((not region, origin.scheme != "https", not origin.hostname, origin.username, origin.password,
                         origin.query, origin.fragment, origin.path not in ("", "/")))
    if unsafe_origin or endpoint != region.url:
        raise ServiceHandleException("offline upgrade endpoint unavailable", status_code=503)
    if method == "PUT":
        length = int(supplied.get("Content-Length", "0"))
        offset = supplied.get("Upload-Offset", "")
        if not 1 <= length <= MAX_CHUNK_BYTES or not re.fullmatch(r"[0-9]{1,19}", offset):
            raise ValueError("invalid upload chunk")
        body = bounded_chunks(body, length)
        content_type = "application/octet-stream"
    else:
        if body is not None and (not isinstance(body, bytes) or len(body) > MAX_JSON_BYTES):
            raise ValueError("offline request exceeds metadata limit")
        attempt = supplied.get("Idempotency-Key", "")
        if attempt and not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", attempt):
            raise ValueError("invalid operation attempt")
        content_type = "application/json"
    client = response = None
    try:
        configuration = Configuration(region)
        configuration.verify_ssl = True
        if not token and not (configuration.cert_file and configuration.key_file):
            raise ValueError("missing region authentication")
        forwarded = {"Content-Type": content_type, **supplied}
        if token:
            forwarded["Authorization"] = token
        client = api.create_client(configuration, pools_size=1, maxsize=1)
        response = client.request(method,
                                  endpoint.rstrip("/") + "/v2/cluster/offline" + path,
                                  body=body,
                                  headers=forwarded,
                                  retries=False,
                                  redirect=False,
                                  preload_content=False,
                                  timeout=urllib3.Timeout(connect=5, read=90))
        raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES or not 200 <= response.status <= 599:
            raise ValueError("invalid region response")
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError("invalid region response")
        return response.status, result
    except Exception:
        raise ServiceHandleException("offline upgrade transport unavailable", msg_show="升级服务暂时不可用，请稍后重试",
                                     status_code=503) from None
    finally:
        for resource, close in ((response, "release_conn"), (client, "clear")):
            if resource is not None:
                try:
                    getattr(resource, close)()
                except Exception:
                    pass
