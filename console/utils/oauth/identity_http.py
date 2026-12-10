# -*- coding: utf-8 -*-
"""Small HTTPS JSON client for identity providers, with DNS address pinning."""
import base64
import hashlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
from urllib.parse import urlencode, urlsplit

from console.services.oauth_identity_config import identity_origin

MAX_JSON_BYTES = 262144
HTTP_TIMEOUT = 10


class IdentityHTTPError(Exception):
    def __init__(self):
        super().__init__("Identity provider request failed")


def pkce_challenge(verifier):
    if not isinstance(verifier, str) or not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}", verifier):
        raise IdentityHTTPError()
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")


def _public_address(address):
    ip = ipaddress.ip_address(address)
    if (not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_unspecified
            or (isinstance(ip, ipaddress.IPv6Address) and
                (ip.is_site_local or ip.ipv4_mapped is not None or ip.sixtofour is not None or ip.teredo is not None
                 or ip in ipaddress.ip_network("64:ff9b::/96") or ip in ipaddress.ip_network("64:ff9b:1::/48")))):
        raise IdentityHTTPError()


def _resolve_public(host):
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not addresses or len(addresses) > 32:
        raise IdentityHTTPError()
    for family, kind, protocol, _, address in addresses:
        if family not in (socket.AF_INET, socket.AF_INET6) or kind != socket.SOCK_STREAM or address[1] != 443:
            raise IdentityHTTPError()
        _public_address(address[0])
    return addresses


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connect only to vetted socket addresses; TLS still verifies the original host.

    Direct socket.connect avoids a second name lookup and ignores proxy environment
    variables. Alternate addresses are tried before any HTTP request is transmitted.
    """
    def __init__(self, host, addresses, timeout=HTTP_TIMEOUT):
        super().__init__(host, port=443, timeout=timeout, context=ssl.create_default_context())
        self.addresses = addresses

    def connect(self):
        for family, kind, protocol, _, address in self.addresses:
            sock = socket.socket(family, kind, protocol)
            try:
                sock.settimeout(self.timeout)
                sock.connect(address)
                self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
                return
            except OSError:
                sock.close()
        raise IdentityHTTPError()


def request_json(method, url, data=None, headers=None):
    """GET a JSON object or POST a form to a fixed provider URL, without redirects.

    All failures are intentionally generic: upstream payloads, headers, credentials,
    authorization codes and exceptions must never reach logs or browser responses.
    """
    connection = None
    try:
        if method not in ("GET", "POST") or not isinstance(url, str) or len(url) > 2048:
            raise IdentityHTTPError()
        parts = urlsplit(url)
        origin = identity_origin("{}://{}".format(parts.scheme, parts.netloc), public=True)
        if parts.query or parts.fragment or not parts.path.startswith("/") or parts.path.startswith("//"):
            raise IdentityHTTPError()
        host = urlsplit(origin).hostname
        request_headers = {"Host": host, "Accept": "application/json", "Connection": "close"}
        for name, value in (headers or {}).items():
            if (name != "Authorization" or not isinstance(value, str) or not value or len(value) > 16384
                    or any(ord(c) < 32 or ord(c) > 126 for c in value)):
                raise IdentityHTTPError()
            request_headers[name] = value
        body = None
        if data is not None:
            if method != "POST" or not isinstance(data, dict) or not data:
                raise IdentityHTTPError()
            if any(not isinstance(k, str) or not isinstance(v, str) for k, v in data.items()):
                raise IdentityHTTPError()
            body = urlencode(data).encode("ascii")
            if len(body) > 32768:
                raise IdentityHTTPError()
            request_headers["Content-Type"] = "application/x-www-form-urlencoded"
        addresses = _resolve_public(host)
        connection = PinnedHTTPSConnection(host, addresses, timeout=HTTP_TIMEOUT)
        connection.request(method, parts.path, body=body, headers=request_headers)
        response = connection.getresponse()
        if response.status != 200:
            raise IdentityHTTPError()
        content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise IdentityHTTPError()
        length = response.getheader("Content-Length")
        if length is not None and (not length.isdecimal() or int(length) > MAX_JSON_BYTES):
            raise IdentityHTTPError()
        raw = response.read(MAX_JSON_BYTES + 1)
        if len(raw) > MAX_JSON_BYTES:
            raise IdentityHTTPError()
        result = json.loads(raw.decode("utf-8"), parse_constant=lambda _: _invalid_json())
        if not isinstance(result, dict):
            raise IdentityHTTPError()
        return result
    except Exception:
        raise IdentityHTTPError() from None
    finally:
        if connection is not None:
            try:
                connection.close()
            except OSError:
                pass


def _invalid_json():
    raise IdentityHTTPError()
