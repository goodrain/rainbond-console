# -*- coding: utf-8 -*-
from types import SimpleNamespace
from unittest import mock

from django.test import RequestFactory, SimpleTestCase

from console.utils import realtime_proxy


# capability_id: console.file-operate.mutual-tls-upstream
class FileOperateMTLSTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.region = SimpleNamespace(url="https://region.internal:8443",
                                      wsurl="ws://region.internal:6060",
                                      token="",
                                      ssl_ca_cert="/configured/ca.pem",
                                      cert_file="/configured/client.pem",
                                      key_file="/configured/client.key.pem")
        patcher = mock.patch.dict("os.environ", {"REGION_TOKEN": "", "REGION_WS_PROXY_TARGET": "", "REGION_SSL_VERIFY": ""})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.scope = ("tenant-a", "service-a")

    def request(self, method="GET", operation="list", body=b"", **headers):
        return self.factory.generic(method,
                                    "/file-proxy/" + operation + "?path=%2Fdata&pod_name=pod-a",
                                    body,
                                    HTTP_HOST="browser-selected.example",
                                    HTTP_AUTHORIZATION="GRJWT test-browser-only",
                                    HTTP_COOKIE="token=test-browser-only",
                                    HTTP_X_ORIGINAL_AUTHORIZATION="browser-only",
                                    HTTP_X_RAINBOND_FILE_TENANT="forged",
                                    HTTP_X_RAINBOND_FILE_SERVICE="forged",
                                    HTTP_X_RAINBOND_FILE_ACTOR="forged",
                                    **headers)

    def proxy(self, request, operation="list", status=200):
        upstream_response = SimpleNamespace(status_code=status,
                                            headers={"Content-Type": "application/json"},
                                            iter_content=lambda chunk_size: iter([b"file-response"]),
                                            close=mock.Mock())
        with mock.patch.object(realtime_proxy.region_repo, "get_region_by_region_name", return_value=self.region), \
                mock.patch.object(realtime_proxy, "materialize_certificate_bundle",
                                  return_value=("/cache/ca.pem", "/cache/client.pem", "/cache/client.key.pem")) as bundle, \
                mock.patch.object(realtime_proxy.requests, "request", return_value=upstream_response) as upstream:
            response = realtime_proxy.proxy_http_request(request,
                                                         "rainbond",
                                                         "v2/file-operate/" + operation,
                                                         file_scope=self.scope,
                                                         file_actor=7)
        return response, upstream, bundle

    def test_certificate_region_uses_https_api_and_respects_region_ssl_verify_default(self):
        response, upstream, bundle = self.proxy(self.request())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"file-response")
        self.assertEqual(upstream.call_args.args[1],
                         "https://region.internal:8443/v2/file-operate/list?path=%2Fdata&pod_name=pod-a")
        bundle.assert_called_once()
        self.assertEqual(bundle.call_args.args[1:], (self.region.ssl_ca_cert, self.region.cert_file, self.region.key_file))
        self.assertIs(upstream.call_args.kwargs["verify"], False)
        self.assertEqual(upstream.call_args.kwargs["cert"], ("/cache/client.pem", "/cache/client.key.pem"))
        headers = upstream.call_args.kwargs["headers"]
        for key in ("authorization", "cookie", "x-original-authorization", "host"):
            self.assertNotIn(key, {name.lower() for name in headers})
        self.assertEqual(headers["X-Rainbond-File-Tenant"], self.scope[0])
        self.assertEqual(headers["X-Rainbond-File-Service"], self.scope[1])
        self.assertEqual(headers["X-Rainbond-File-Actor"], "7")
        self.assertFalse(upstream.call_args.kwargs["allow_redirects"])
        response.close()

    def test_certificate_region_uses_ca_bundle_when_region_ssl_verify_enabled(self):
        with mock.patch.dict("os.environ", {"REGION_SSL_VERIFY": "true"}):
            response, upstream, bundle = self.proxy(self.request())
        self.assertEqual(response.status_code, 200)
        bundle.assert_called_once()
        self.assertEqual(upstream.call_args.kwargs["verify"], "/cache/ca.pem")
        self.assertEqual(upstream.call_args.kwargs["cert"], ("/cache/client.pem", "/cache/client.key.pem"))
        response.close()

    def test_configured_token_keeps_websocket_upstream_and_hides_browser_credentials(self):
        self.region.token = "Token test-region-only"
        response, upstream, bundle = self.proxy(self.request())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(upstream.call_args.args[1],
                         "http://region.internal:6060/v2/file-operate/list?path=%2Fdata&pod_name=pod-a")
        bundle.assert_not_called()
        self.assertNotIn("cert", upstream.call_args.kwargs)
        self.assertEqual(upstream.call_args.kwargs["headers"]["Authorization"], self.region.token)
        self.assertNotIn("Cookie", upstream.call_args.kwargs["headers"])
        response.close()

    def test_incomplete_certificates_fail_closed(self):
        for missing in ("ssl_ca_cert", "cert_file", "key_file"):
            with self.subTest(missing=missing), mock.patch.object(self.region, missing, ""):
                response, upstream, bundle = self.proxy(self.request())
                self.assertEqual(response.status_code, 503)
                upstream.assert_not_called()
                bundle.assert_not_called()

    def test_mutual_tls_requires_configured_https_api_authority(self):
        for endpoint in ("", "http://region.internal:8888", "https:///", "https://user@region.internal:8443",
                         "https://region.internal:8443?target=other", "https://region.internal:8443#other"):
            with self.subTest(endpoint=endpoint), mock.patch.object(self.region, "url", endpoint):
                response, upstream, bundle = self.proxy(self.request())
                self.assertEqual(response.status_code, 503)
                upstream.assert_not_called()
                bundle.assert_not_called()

    def test_legacy_bare_region_token_uses_mtls_when_complete_certificates_exist(self):
        self.region.token = "a" * 32
        response, upstream, bundle = self.proxy(self.request())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(upstream.call_args.args[1],
                         "https://region.internal:8443/v2/file-operate/list?path=%2Fdata&pod_name=pod-a")
        bundle.assert_called_once()
        self.assertEqual(upstream.call_args.kwargs["cert"], ("/cache/client.pem", "/cache/client.key.pem"))
        self.assertNotIn("Authorization", upstream.call_args.kwargs["headers"])
        response.close()

    def test_malformed_configured_token_fails_closed_without_mtls_or_with_extra_parts(self):
        self.region.token = "Token too many parts"
        response, upstream, bundle = self.proxy(self.request())
        self.assertEqual(response.status_code, 503)
        upstream.assert_not_called()
        bundle.assert_not_called()

        self.region.token = "invalid"
        with mock.patch.object(self.region, "cert_file", ""):
            response, upstream, bundle = self.proxy(self.request())
        self.assertEqual(response.status_code, 503)
        upstream.assert_not_called()
        bundle.assert_not_called()

        self.region.token = ""
        with mock.patch.dict("os.environ", {"REGION_TOKEN": "invalid"}):
            response, upstream, bundle = self.proxy(self.request())
        self.assertEqual(response.status_code, 503)
        upstream.assert_not_called()
        bundle.assert_not_called()

    def test_mutual_tls_upload_preserves_raw_stream_and_does_not_follow_redirects(self):
        body = b'--boundary\r\nContent-Disposition: form-data; name="files"; filename="a.txt"\r\n\r\npayload\r\n--boundary--\r\n'
        request = self.request("POST", "upload", body, CONTENT_TYPE="multipart/form-data; boundary=boundary")
        response, upstream, _ = self.proxy(request, "upload", status=302)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(upstream.call_args.kwargs["data"].read(), body)
        self.assertEqual(upstream.call_args.kwargs["headers"]["Content-Length"], str(len(body)))
        self.assertFalse(upstream.call_args.kwargs["allow_redirects"])
        response.close()

    def test_unreadable_certificate_bundle_fails_closed_without_disclosing_material(self):
        with mock.patch.object(realtime_proxy.region_repo, "get_region_by_region_name", return_value=self.region), \
                mock.patch.object(realtime_proxy, "materialize_certificate_bundle",
                                  side_effect=OSError("sensitive certificate diagnostic")), \
                mock.patch.object(realtime_proxy.requests, "request") as upstream:
            response = realtime_proxy.proxy_http_request(self.request(),
                                                         "rainbond",
                                                         "v2/file-operate/list",
                                                         file_scope=self.scope,
                                                         file_actor=7)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b"sensitive certificate diagnostic", response.content)
        upstream.assert_not_called()

    def test_environment_token_keeps_existing_authentication_mode(self):
        with mock.patch.dict("os.environ", {"REGION_TOKEN": "Token test-environment-only"}):
            response, upstream, bundle = self.proxy(self.request())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(upstream.call_args.kwargs["headers"]["Authorization"], "Token test-environment-only")
        self.assertTrue(upstream.call_args.args[1].startswith("http://region.internal:6060/"))
        bundle.assert_not_called()
        response.close()

    def test_certificate_validation_failure_never_retries_with_verification_disabled(self):
        with mock.patch.dict("os.environ", {"REGION_SSL_VERIFY": "true"}), \
                mock.patch.object(realtime_proxy.region_repo, "get_region_by_region_name", return_value=self.region), \
                mock.patch.object(realtime_proxy, "materialize_certificate_bundle",
                                  return_value=("/cache/ca.pem", "/cache/client.pem", "/cache/client.key.pem")), \
                mock.patch.object(realtime_proxy.requests, "request",
                                  side_effect=realtime_proxy.requests.exceptions.SSLError("test trust failure")) as upstream:
            with self.assertRaises(realtime_proxy.requests.exceptions.SSLError):
                realtime_proxy.proxy_http_request(self.request(),
                                                  "rainbond",
                                                  "v2/file-operate/list",
                                                  file_scope=self.scope,
                                                  file_actor=7)
        upstream.assert_called_once()
        self.assertEqual(upstream.call_args.kwargs["verify"], "/cache/ca.pem")
