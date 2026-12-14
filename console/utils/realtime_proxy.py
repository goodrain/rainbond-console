# -*- coding: utf-8 -*-
import logging
import os
import posixpath
import time
from urllib.parse import quote, unquote, urlsplit

import requests
import urllib3
from django.conf import settings
from django.http import HttpResponse, HttpResponseBadRequest, StreamingHttpResponse
from django.http.request import UnreadablePostError

from console.repositories.region_repo import region_repo
from www.apiclient.certificate_bundle import materialize_certificate_bundle

logger = logging.getLogger("default")

REALTIME_PROXY_PATH = "/console/regions/{region_name}/websocket"
DOCKER_CONSOLE_IDLE_TIMEOUT_SECONDS = 30 * 60
WEBSOCKET_PROXY_READ_TIMEOUT_SECONDS = 30
WEBTTY_PING_MESSAGE = "2"
WEBTTY_OUTPUT_WINDOW_BYTES = 64 * 1024

HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
}


def _strip_slashes(value):
    return (value or "").strip("/")


def normalize_proxy_path(proxy_path):
    proxy_path = _strip_slashes(proxy_path)
    if not proxy_path:
        return ""
    return "/" + proxy_path


def build_console_realtime_proxy_path(region_name, proxy_path=""):
    return REALTIME_PROXY_PATH.format(region_name=region_name) + normalize_proxy_path(proxy_path)


def _request_is_secure(request):
    forwarded_proto = request.META.get("HTTP_X_FORWARDED_PROTO", "")
    if forwarded_proto:
        return forwarded_proto.split(",", 1)[0].strip().lower() == "https"
    return request.is_secure()


def build_console_realtime_proxy_url(request, region_name, proxy_path="", scheme_type="http"):
    secure = _request_is_secure(request)
    if scheme_type == "ws":
        scheme = "wss" if secure else "ws"
    else:
        scheme = "https" if secure else "http"
    return "{scheme}://{host}{path}".format(
        scheme=scheme,
        host=request.get_host(),
        path=build_console_realtime_proxy_path(region_name, proxy_path),
    )


def build_console_file_proxy_url(request, region_name, tenant_name, service_alias):
    scheme = "wss" if _request_is_secure(request) else "ws"
    parts = [quote(str(value), safe="") for value in (region_name, tenant_name, service_alias)]
    path = "/console/regions/{}/teams/{}/apps/{}/file-proxy".format(*parts)
    return "{}://{}{}".format(scheme, request.get_host(), path)


def is_file_operation_path(proxy_path):
    path = posixpath.normpath("/" + unquote(proxy_path or "").lstrip("/"))
    return path == "/v2/file-operate" or path.startswith("/v2/file-operate/")


def _auto_region_wsurl(request):
    if request is None:
        raise ValueError("request is required when region websocket url is auto")
    host = request.get_host().split(":", 1)[0]
    return "ws://{0}:6060".format(host)


def get_region_wsurl(region_name, request=None):
    region = region_repo.get_region_by_region_name(region_name)
    proxy_target = os.environ.get("REGION_WS_PROXY_TARGET")
    proxy_region = os.environ.get("REGION_WS_PROXY_REGION", "rainbond")
    if proxy_target and region_name == proxy_region:
        return proxy_target.rstrip("/")
    if not region or not getattr(region, "wsurl", None) or region.wsurl == "auto":
        return _auto_region_wsurl(request)
    return region.wsurl.rstrip("/")


def _convert_scheme(url, scheme_type):
    if scheme_type == "ws":
        if url.startswith("https://"):
            return "wss://" + url[len("https://"):]
        if url.startswith("http://"):
            return "ws://" + url[len("http://"):]
        return url
    if url.startswith("wss://"):
        return "https://" + url[len("wss://"):]
    if url.startswith("ws://"):
        return "http://" + url[len("ws://"):]
    return url


def build_region_realtime_proxy_url(region_name, proxy_path="", query_string="", request=None, scheme_type="http"):
    base_url = _convert_scheme(get_region_wsurl(region_name, request=request), scheme_type).rstrip("/")
    target_url = base_url + normalize_proxy_path(proxy_path)
    if query_string:
        target_url = target_url + "?" + query_string
    return target_url


def build_region_file_proxy_url(region_name, proxy_path, query_string=""):
    try:
        return build_region_realtime_proxy_url(region_name, proxy_path, query_string, scheme_type="http")
    except ValueError:
        # Automatic websocket addressing must use a server-configured host.
        # Never send Region credentials to a host selected by the browser.
        region = region_repo.get_region_by_region_name(region_name)
        configured = urlsplit(getattr(region, "url", "") or "")
        if configured.scheme not in ("http", "https") or not configured.hostname:
            raise ValueError("file proxy upstream is not configured")
        host = configured.hostname
        if ":" in host:
            host = "[{}]".format(host)
        target_url = "http://{}:6060{}".format(host, normalize_proxy_path(proxy_path))
        return target_url + ("?" + query_string if query_string else "")


def _region_ssl_verify_enabled():
    return os.environ.get("REGION_SSL_VERIFY", "false").lower() == "true"


def _has_complete_mtls_credentials(region):
    configured_url = getattr(region, "url", "") or ""
    configured = urlsplit(configured_url)
    if (configured.scheme != "https" or not configured.hostname or configured.username is not None
            or configured.password is not None or configured.query or configured.fragment):
        return False
    materials = tuple(getattr(region, name, "") for name in ("ssl_ca_cert", "cert_file", "key_file"))
    return all(materials)


def _file_proxy_connection(region_name, proxy_path, query_string):
    region = region_repo.get_region_by_region_name(region_name)
    region_token = (getattr(region, "token", "") or "").strip()
    env_token = (os.environ.get("REGION_TOKEN", "") or "").strip()

    if region_token:
        parts = region_token.split()
        if len(parts) == 2:
            return build_region_file_proxy_url(region_name, proxy_path, query_string), region_token, {}
        # Legacy Rainbond installs may store a bare 32-char token/UUID or
        # placeholder in region_info.token even when the cluster authenticates
        # via HTTPS mTLS client certificates. Use mTLS when complete cert
        # credentials are configured; otherwise fail closed.
        if len(parts) != 1 or not _has_complete_mtls_credentials(region):
            raise ValueError("file proxy credentials are not configured")
    elif env_token:
        if len(env_token.split()) != 2:
            raise ValueError("file proxy credentials are not configured")
        return build_region_file_proxy_url(region_name, proxy_path, query_string), env_token, {}

    # Client certificates are verified only by the main HTTPS API listener.
    # Neither a browser Host nor the websocket address may select this target.
    configured_url = getattr(region, "url", "") or ""
    configured = urlsplit(configured_url)
    if (configured.scheme != "https" or not configured.hostname or configured.username is not None
            or configured.password is not None or configured.query or configured.fragment):
        raise ValueError("file proxy HTTPS upstream is not configured")
    materials = tuple(getattr(region, name, "") for name in ("ssl_ca_cert", "cert_file", "key_file"))
    if not all(materials):
        raise ValueError("file proxy credentials are not configured")
    ca_cert, cert_file, key_file = materialize_certificate_bundle(
        os.path.join(settings.BASE_DIR, "data", "region-certificate-bundles"), *materials)
    target_url = configured_url.rstrip("/") + normalize_proxy_path(proxy_path)
    if query_string:
        target_url += "?" + query_string
    # Match RegionApiBaseHttpClient's REGION_SSL_VERIFY policy: existing
    # Rainbond cluster server certs share the CA subject without AKI, which
    # OpenSSL 3 rejects as self-signed when strict server verification is on.
    if _region_ssl_verify_enabled():
        verify = ca_cert
    else:
        verify = False
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    return target_url, "", {"verify": verify, "cert": (cert_file, key_file)}


def build_region_status_probe_url(api_host, token):
    return "http://{0}:6060/helm_install/region_status/{1}".format(api_host, token)


def _header_name(meta_key):
    return "-".join([part.capitalize() for part in meta_key.split("_")])


def build_forward_headers(request):
    headers = {}
    for key, value in request.META.items():
        if key.startswith("HTTP_"):
            header = _header_name(key[5:])
        elif key in ("CONTENT_TYPE", "CONTENT_LENGTH"):
            header = _header_name(key)
        else:
            continue
        if header.lower() in HOP_BY_HOP_HEADERS or header.lower() == "host":
            continue
        headers[header] = value
    return headers


def _is_multipart_request(request):
    return request.META.get("CONTENT_TYPE", "").lower().startswith("multipart/form-data")


def _should_forward_raw_multipart(proxy_path):
    normalized_path = normalize_proxy_path(proxy_path)
    return (
        normalized_path == "/v2/file-operate/upload"
        or (normalized_path.startswith("/v2/file-operate/transfers/") and normalized_path.endswith("/chunk"))
        or normalized_path.startswith("/app/upload/")
        or normalized_path.startswith("/package_build/component/events/")
    )


def build_multipart_payload(request):
    data = {}
    file_items = []
    for key, values in request.POST.lists():
        data[key] = values if len(values) > 1 else values[0]
    for key, uploaded_files in request.FILES.lists():
        for uploaded_file in uploaded_files:
            file_items.append(
                (key, (
                    uploaded_file.name,
                    uploaded_file,
                    uploaded_file.content_type or "application/octet-stream",
                ))
            )
    files = dict(file_items) if len(file_items) == 1 else file_items
    return data, files


class LimitedRequestBody(object):
    def __init__(self, body_stream, content_length):
        self.body_stream = body_stream
        self.remaining = content_length

    def read(self, size=-1):
        if self.remaining <= 0:
            return b""
        if size is None or size < 0 or size > self.remaining:
            size = self.remaining
        chunk = self.body_stream.read(size)
        if not chunk:
            return b""
        self.remaining -= len(chunk)
        return chunk


def _request_body_stream(request):
    content_length = request.META.get("CONTENT_LENGTH")
    if request.method in ("GET", "HEAD", "OPTIONS") or content_length in (None, "", "0"):
        return None
    try:
        content_length = int(content_length)
    except (TypeError, ValueError):
        return None
    return LimitedRequestBody(request, content_length)


def _is_interrupted_client_upload(error):
    pending = [error]
    seen = set()
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, UnreadablePostError):
            return True
        if isinstance(current, BaseException):
            pending.extend(current.args)
            pending.extend([current.__cause__, current.__context__])
        elif isinstance(current, (list, tuple)):
            pending.extend(current)
    return False


def proxy_http_request(request, region_name, proxy_path, file_scope=None, file_actor=None):
    connection_options = {}
    token = ""
    try:
        # A request-derived Host must never select an upstream receiving the
        # server's region credentials. File transfers require a configured URL.
        if file_scope is not None:
            target_url, token, connection_options = _file_proxy_connection(region_name, proxy_path,
                                                                           request.META.get("QUERY_STRING", ""))
        else:
            target_url = build_region_realtime_proxy_url(
                region_name, proxy_path, request.META.get("QUERY_STRING", ""), request=request, scheme_type="http")
    except (OSError, ValueError):
        if file_scope is None:
            raise
        return HttpResponse("file proxy upstream or credentials are not configured", status=503)
    headers = build_forward_headers(request)
    if file_scope is not None:
        protected_headers = {
            "authorization", "cookie", "x-original-authorization", "x-rainbond-file-tenant", "x-rainbond-file-service",
            "x-rainbond-file-actor"
        }
        headers = {key: value for key, value in headers.items() if key.lower() not in protected_headers}
        headers.update({
            "X-Rainbond-File-Tenant": file_scope[0],
            "X-Rainbond-File-Service": file_scope[1],
        })
        if token:
            headers["Authorization"] = token
        if file_actor is not None:
            headers["X-Rainbond-File-Actor"] = str(file_actor)
    data = _request_body_stream(request)
    files = None
    if request.method in ("POST", "PUT", "PATCH") and _is_multipart_request(request):
        if _should_forward_raw_multipart(proxy_path):
            headers["Content-Length"] = request.META.get("CONTENT_LENGTH", "0")
        else:
            headers.pop("Content-Type", None)
            headers.pop("Content-Length", None)
            data, files = build_multipart_payload(request)

    try:
        response = requests.request(
            request.method,
            target_url,
            headers=headers,
            data=data,
            files=files,
            stream=True,
            timeout=(10, 3600),
            allow_redirects=False,
            **connection_options,
        )
    except (requests.ConnectionError, UnreadablePostError) as error:
        if not _is_interrupted_client_upload(error):
            raise
        logger.info("realtime proxy client upload interrupted")
        return HttpResponseBadRequest("client upload interrupted")

    excluded_headers = HOP_BY_HOP_HEADERS | {"content-encoding"}
    response_headers = {
        key: value for key, value in response.headers.items()
        if key.lower() not in excluded_headers
    }

    if request.method == "HEAD":
        proxy_response = HttpResponse(status=response.status_code)
        response.close()
    else:
        proxy_response = StreamingHttpResponse(
            _iter_response_content(response),
            status=response.status_code,
        )
        # Also close an upstream whose client disconnected before requesting
        # the first generator item (its finally block has not run yet).
        proxy_response._resource_closers.append(response.close)
    for key, value in response_headers.items():
        proxy_response[key] = value
    return proxy_response


def _iter_response_content(response):
    try:
        for chunk in response.iter_content(chunk_size=64 * 1024):
            if chunk:
                yield chunk
    finally:
        response.close()


def _websocket_subprotocols(request):
    protocols = request.META.get("HTTP_SEC_WEBSOCKET_PROTOCOL", "")
    return [item.strip() for item in protocols.split(",") if item.strip()]


def _backend_websocket_subprotocols(request, proxy_path):
    protocols = _websocket_subprotocols(request)
    if protocols:
        return protocols
    if normalize_proxy_path(proxy_path) == "/docker_console":
        return ["webtty"]
    return []


def _websocket_headers(request):
    headers = []
    for header in ("Origin", "Cookie", "Authorization", "X-Forwarded-For"):
        meta_key = "HTTP_" + header.upper().replace("-", "_")
        value = request.META.get(meta_key)
        if value:
            headers.append("{0}: {1}".format(header, value))
    return headers


def _is_webtty_output_ack(message):
    if isinstance(message, bytes):
        try:
            message = message.decode("ascii")
        except UnicodeDecodeError:
            return False
    if not isinstance(message, str) or not 2 <= len(message) <= 6 or message[0] != "4":
        return False
    count = message[1:]
    # Match the Region's positive ASCII byte-count frame, not arbitrary input.
    return all("0" <= digit <= "9" for digit in count) and 0 < int(count) <= WEBTTY_OUTPUT_WINDOW_BYTES


class DockerConsoleActivityTracker(object):
    def __init__(self, proxy_path, idle_timeout_seconds=DOCKER_CONSOLE_IDLE_TIMEOUT_SECONDS, now=None):
        self.enabled = normalize_proxy_path(proxy_path) == "/docker_console"
        self.idle_timeout_seconds = idle_timeout_seconds
        self.now = now or time.time
        self.last_user_activity_at = self.now()

    def mark_client_message(self, message):
        if not self.enabled:
            return
        if message == WEBTTY_PING_MESSAGE or _is_webtty_output_ack(message):
            return
        self.last_user_activity_at = self.now()

    def is_idle_expired(self, now=None):
        if not self.enabled:
            return False
        current_time = self.now() if now is None else now
        return current_time - self.last_user_activity_at > self.idle_timeout_seconds


def open_backend_websocket(create_connection, target_url, request, proxy_path):
    backend_ws = create_connection(
        target_url,
        timeout=10,
        header=_websocket_headers(request),
        subprotocols=_backend_websocket_subprotocols(request, proxy_path),
    )
    backend_ws.settimeout(WEBSOCKET_PROXY_READ_TIMEOUT_SECONDS)
    return backend_ws


def proxy_websocket_request(request, region_name, proxy_path):
    client_ws = getattr(request, "environ", {}).get("wsgi.websocket")
    if client_ws is None:
        client_ws = request.META.get("wsgi.websocket")
    if client_ws is None:
        return HttpResponseBadRequest("websocket upgrade required")

    try:
        import gevent
        from geventwebsocket.exceptions import WebSocketError
        from websocket import ABNF, WebSocketConnectionClosedException, WebSocketTimeoutException, create_connection
    except ImportError:
        logger.exception("websocket proxy dependencies are missing")
        return HttpResponse("websocket proxy dependencies are missing", status=500)

    target_url = build_region_realtime_proxy_url(
        region_name,
        proxy_path,
        request.META.get("QUERY_STRING", ""),
        request=request,
        scheme_type="ws",
    )
    backend_ws = open_backend_websocket(
        create_connection,
        target_url,
        request,
        proxy_path,
    )
    activity_tracker = DockerConsoleActivityTracker(proxy_path)

    def client_to_backend():
        while True:
            try:
                message = client_ws.receive()
                if message is None:
                    break
                activity_tracker.mark_client_message(message)
                if isinstance(message, bytes):
                    backend_ws.send_binary(message)
                else:
                    backend_ws.send(message)
            except (WebSocketError, WebSocketConnectionClosedException, ConnectionResetError):
                break
            except Exception:
                logger.exception("websocket proxy client->backend failed")
                break

    def backend_to_client():
        while True:
            try:
                if activity_tracker.is_idle_expired():
                    logger.info("docker console websocket idle timeout reached")
                    break
                opcode, data = backend_ws.recv_data()
                if opcode == ABNF.OPCODE_CLOSE:
                    break
                if opcode == ABNF.OPCODE_BINARY:
                    client_ws.send(data, binary=True)
                elif opcode == ABNF.OPCODE_TEXT:
                    if isinstance(data, bytes):
                        data = data.decode("utf-8")
                    client_ws.send(data)
                elif opcode == ABNF.OPCODE_PING:
                    backend_ws.pong(data)
            except WebSocketTimeoutException:
                continue
            except (WebSocketError, WebSocketConnectionClosedException, ConnectionResetError):
                break
            except Exception:
                logger.exception("websocket proxy backend->client failed")
                break

    jobs = [gevent.spawn(client_to_backend), gevent.spawn(backend_to_client)]
    try:
        gevent.joinall(jobs, count=1)
    finally:
        for job in jobs:
            job.kill()
        try:
            backend_ws.close()
        except Exception:
            logger.debug("close backend websocket failed", exc_info=True)
        try:
            client_ws.close()
        except Exception:
            logger.debug("close client websocket failed", exc_info=True)
    return HttpResponse(status=204)
