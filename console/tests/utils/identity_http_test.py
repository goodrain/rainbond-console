# -*- coding: utf-8 -*-
"""Outbound identity requests pin validated public addresses without following redirects."""
import socket
import ssl
from unittest import TestCase, mock

from console.utils.oauth import identity_http
from console.utils.oauth.identity_http import IdentityHTTPError, PinnedHTTPSConnection, request_json


# capability_id: console.oauth.identity-http
class IdentityHTTPTests(TestCase):
    def setUp(self):
        self.dns = mock.patch("console.utils.oauth.identity_http.socket.getaddrinfo").start()
        self.dns.return_value = [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("8.8.8.8", 443))]
        self.connection = mock.patch("console.utils.oauth.identity_http.PinnedHTTPSConnection").start()
        self.conn = self.connection.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.response.getheader.side_effect = lambda name, default=None: ("application/json; charset=utf-8"
                                                                          if name == "Content-Type" else default)
        self.response.read.return_value = b'{"sub":"member"}'
        self.addCleanup(mock.patch.stopall)

    def test_get_uses_checked_address_and_exact_tls_hostname(self):
        self.assertEqual(request_json("GET", "https://tenant.auth0.com/userinfo", headers={"Authorization": "Bearer $TOKEN"}),
                         {"sub": "member"})
        self.dns.assert_called_once_with("tenant.auth0.com", 443, type=socket.SOCK_STREAM)
        args, kwargs = self.connection.call_args
        self.assertEqual(args[0], "tenant.auth0.com")
        self.assertEqual(args[1][0][-1], ("8.8.8.8", 443))
        self.assertGreater(kwargs["timeout"], 0)
        call = self.conn.request.call_args
        self.assertEqual(call.args[:2], ("GET", "/userinfo"))
        self.assertEqual(call.kwargs["headers"]["Host"], "tenant.auth0.com")
        self.conn.close.assert_called_once()

    def test_post_sends_form_body_and_never_query_credentials(self):
        request_json("POST", "https://tenant.auth0.com/oauth/token", data={"client_secret": "$SECRET", "code": "$CODE"})
        call = self.conn.request.call_args
        self.assertEqual(call.args[:2], ("POST", "/oauth/token"))
        self.assertIn(b"client_secret=%24SECRET", call.kwargs["body"])
        self.assertEqual(call.kwargs["headers"]["Content-Type"], "application/x-www-form-urlencoded")

    def test_all_dns_answers_must_be_public(self):
        forbidden = [
            "127.0.0.1", "10.0.0.1", "169.254.169.254", "192.168.1.1", "0.0.0.0", "224.0.0.1", "::1", "fc00::1", "fe80::1",
            "fec0::1", "ff02::1", "::ffff:127.0.0.1", "64:ff9b::7f00:1"
        ]
        for ip in forbidden:
            family = socket.AF_INET6 if ":" in ip else socket.AF_INET
            address = (ip, 443, 0, 0) if family == socket.AF_INET6 else (ip, 443)
            with self.subTest(address=ip):
                self.dns.return_value = [(family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", address)]
                with self.assertRaises(IdentityHTTPError):
                    request_json("GET", "https://tenant.auth0.com/userinfo")
        self.dns.return_value = [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("8.8.8.8", 443)),
                                 (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("127.0.0.1", 443))]
        with self.assertRaises(IdentityHTTPError):
            request_json("GET", "https://tenant.auth0.com/userinfo")
        self.connection.assert_not_called()

    def test_url_method_and_header_boundaries_reject_without_network(self):
        for url in ("http://tenant.auth0.com/userinfo", "https://127.0.0.1/userinfo", "https://tenant.auth0.com:444/userinfo",
                    "https://user@tenant.auth0.com/userinfo", "https://tenant.auth0.com/userinfo?q=secret",
                    "https://tenant.auth0.com/userinfo#fragment", "https://x.local/userinfo"):
            with self.subTest(url=url), self.assertRaises(IdentityHTTPError):
                request_json("GET", url)
        for method, kwargs in (("DELETE", {}), ("GET", {
                "data": {
                    "secret": "$VALUE"
                }
        }), ("GET", {
                "headers": {
                    "Host": "attacker.example"
                }
        }), ("GET", {
                "headers": {
                    "Authorization": "bad\r\nvalue"
                }
        })):
            with self.subTest(method=method), self.assertRaises(IdentityHTTPError):
                request_json(method, "https://tenant.auth0.com/userinfo", **kwargs)
        self.connection.assert_not_called()

    def test_empty_dns_or_resolution_failure_does_not_connect(self):
        self.dns.return_value = []
        with self.assertRaises(IdentityHTTPError):
            request_json("GET", "https://tenant.auth0.com/userinfo")
        self.dns.side_effect = socket.gaierror("$PRIVATE_DNS_DETAIL")
        with self.assertRaises(IdentityHTTPError) as caught:
            request_json("GET", "https://tenant.auth0.com/userinfo")
        self.assertNotIn("PRIVATE", str(caught.exception))
        self.connection.assert_not_called()

    def test_status_redirect_bad_json_wrong_type_and_body_limit_fail_closed(self):
        for status in (301, 302, 400, 500):
            self.response.status = status
            with self.subTest(status=status), self.assertRaises(IdentityHTTPError):
                request_json("GET", "https://tenant.auth0.com/userinfo")
        self.response.status = 200
        for body in (b'bad-json', b'[]', b'null', b'\xff', b'x' * (identity_http.MAX_JSON_BYTES + 1)):
            self.response.read.return_value = body
            with self.subTest(size=len(body)), self.assertRaises(IdentityHTTPError):
                request_json("GET", "https://tenant.auth0.com/userinfo")
        self.assertEqual(self.response.read.call_args.args, (identity_http.MAX_JSON_BYTES + 1, ))

    def test_response_content_type_and_declared_size_checked_before_read(self):
        for header, value in (("Content-Type", "text/html"), ("Content-Length", str(identity_http.MAX_JSON_BYTES + 1)),
                              ("Content-Length", "invalid")):
            self.response.getheader.side_effect = lambda name, default=None, h=header, v=value: (
                v if name == h else "application/json" if name == "Content-Type" else default)
            with self.subTest(header=header), self.assertRaises(IdentityHTTPError):
                request_json("GET", "https://tenant.auth0.com/userinfo")
            self.response.read.assert_not_called()

    def test_connection_timeout_and_tls_errors_are_generic_and_closed(self):
        for error in (TimeoutError("$PRIVATE"), ssl.SSLError("$PRIVATE"), OSError("$PRIVATE")):
            self.conn.request.side_effect = error
            with self.subTest(error=type(error)), self.assertRaises(IdentityHTTPError) as caught:
                request_json("GET", "https://tenant.auth0.com/userinfo")
            self.assertNotIn("PRIVATE", str(caught.exception))
        self.assertEqual(self.conn.close.call_count, 3)

    def test_pinned_socket_connect_does_not_resolve_again_and_keeps_tls_checks(self):
        with mock.patch("console.utils.oauth.identity_http.ssl.create_default_context") as context_factory:
            with mock.patch("console.utils.oauth.identity_http.socket.socket") as socket_factory:
                context = context_factory.return_value
                connection = PinnedHTTPSConnection("tenant.auth0.com", self.dns.return_value, timeout=10)
                connection.connect()
                sock = socket_factory.return_value
                sock.connect.assert_called_once_with(("8.8.8.8", 443))
                context.wrap_socket.assert_called_once_with(sock, server_hostname="tenant.auth0.com")
                self.dns.assert_not_called()
                self.assertEqual(connection.sock, context.wrap_socket.return_value)

    def test_pinned_socket_falls_back_only_during_connect_and_closes_failed_socket(self):
        with mock.patch("console.utils.oauth.identity_http.ssl.create_default_context") as context_factory:
            with mock.patch("console.utils.oauth.identity_http.socket.socket") as socket_factory:
                first, second = mock.Mock(), mock.Mock()
                first.connect.side_effect = OSError("unreachable")
                socket_factory.side_effect = [first, second]
                addresses = self.dns.return_value * 2
                connection = PinnedHTTPSConnection("tenant.auth0.com", addresses, timeout=10)
                connection.connect()
                first.close.assert_called_once()
                context_factory.return_value.wrap_socket.assert_called_once_with(second, server_hostname="tenant.auth0.com")

    def test_pinned_socket_all_failures_close_and_raise(self):
        with mock.patch("console.utils.oauth.identity_http.ssl.create_default_context"):
            with mock.patch("console.utils.oauth.identity_http.socket.socket") as socket_factory:
                socket_factory.return_value.connect.side_effect = OSError("$PRIVATE")
                connection = PinnedHTTPSConnection("tenant.auth0.com", self.dns.return_value, timeout=10)
                with self.assertRaises(IdentityHTTPError):
                    connection.connect()
                socket_factory.return_value.close.assert_called_once()
