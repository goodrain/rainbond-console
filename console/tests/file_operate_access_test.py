# -*- coding: utf-8 -*-
from types import SimpleNamespace
from unittest import mock
from urllib.parse import urlsplit

from django.test import RequestFactory, SimpleTestCase
from django.http import HttpResponse
from django.core.exceptions import ObjectDoesNotExist
from django.urls import resolve
from rest_framework.exceptions import UnsupportedMediaType
from rest_framework.test import APIRequestFactory, force_authenticate

from console.repositories.tenant_region_repo import tenant_region_repo
from console.utils import realtime_proxy
from console.views.app_config.base import AppBaseView
from console.views.file_operate import ComponentFileAccessView, FileOperateProxyView
from console.views.realtime_proxy import RegionRealtimeProxyView


class FileOperateAccessTests(SimpleTestCase):
    # capability_id: console.file-manager.scoped-batch-operations
    def test_batch_operations_use_authenticated_component_proxy_and_routes(self):
        for method, operation in (("GET", "list"), ("POST", "archive"), ("POST", "delete")):
            request = self.factory.generic(method, "/file-proxy", b"names=a&names=b",
                                           content_type="application/x-www-form-urlencoded",
                                           HTTP_AUTHORIZATION="GRJWT test-only")
            force_authenticate(request, user=self.user)
            upstream_response = SimpleNamespace(status_code=200, headers={}, iter_content=lambda chunk_size: iter([b"ok"]),
                                                close=lambda: None)
            region = SimpleNamespace(wsurl="ws://region.internal:6060", token="Token test-region-only")
            with mock.patch.object(AppBaseView, "initial", self.base_context()), \
                    mock.patch.object(realtime_proxy.region_repo, "get_region_by_region_name", return_value=region), \
                    mock.patch.object(realtime_proxy.requests, "request", return_value=upstream_response) as upstream:
                response = FileOperateProxyView.as_view()(request, **dict(self.kwargs,
                                                                          proxy_path="v2/file-operate/" + operation))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b"".join(response.streaming_content), b"ok")
            self.assertEqual(upstream.call_args.args[0], method)
            self.assertEqual(upstream.call_args.kwargs["headers"]["X-Rainbond-File-Service"], "service-a")
            route = "/console/regions/region-a/teams/team-a/apps/component-a/file-proxy/v2/file-operate/" + operation
            self.assertIs(resolve(route).func.view_class, FileOperateProxyView)

    def test_automatic_file_upstream_uses_configured_region_host(self):
        request = self.factory.get("/file-proxy", HTTP_AUTHORIZATION="GRJWT test-only", HTTP_HOST="untrusted.example")
        force_authenticate(request, user=self.user)
        region = SimpleNamespace(wsurl="auto", url="http://region.internal:8888", token="Token test-region-only")
        upstream_response = SimpleNamespace(status_code=200, headers={}, iter_content=lambda chunk_size: iter([b"ok"]),
                                            close=lambda: None)
        with mock.patch.object(AppBaseView, "initial", self.base_context()), \
                mock.patch.object(realtime_proxy.region_repo, "get_region_by_region_name", return_value=region), \
                mock.patch.object(realtime_proxy.requests, "request", return_value=upstream_response) as upstream:
            response = FileOperateProxyView.as_view()(request, **dict(self.kwargs, proxy_path="v2/file-operate/list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(upstream.call_args.args[1], "http://region.internal:6060/v2/file-operate/list")
        self.assertEqual(b"".join(response.streaming_content), b"ok")

    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = SimpleNamespace(is_authenticated=True, user_id=7, enterprise_id="enterprise-a")
        self.kwargs = dict(region_name="region-a",
                           tenantName="team-a",
                           serviceAlias="component-a",
                           proxy_path="v2/file-operate/upload")
        patcher = mock.patch.object(tenant_region_repo,
                                    "get_by_tenant_id_and_region_name",
                                    return_value=SimpleNamespace(region_tenant_id="region-tenant-a"))
        self.region_mapping = patcher.start()
        self.addCleanup(patcher.stop)

    def base_context(self):
        def initial(view, request, *args, **kwargs):
            return self.component_context(view, request, *args, **kwargs)

        return initial

    def component_context(self, view, request, *args, **kwargs):
        # AppBaseView's tenant setup probes request.data. The proxy must leave
        # the original multipart stream available after that probe.
        try:
            request.data
        except UnsupportedMediaType:
            pass
        view.user = request.user
        view.tenant = SimpleNamespace(tenant_id="tenant-a", enterprise_id="enterprise-a")
        view.service = SimpleNamespace(service_id="service-a", service_region="region-a")
        view.region_name = kwargs.get("region_name")
        view.user_perms = [300018]
        view.check_perms(request, *args, **kwargs)

    # capability_id: console.file-operate.authenticated-component-proxy
    def test_anonymous_request_never_reaches_component_lookup_or_upstream(self):
        request = self.factory.post("/file-proxy/v2/file-operate/upload", {})
        with mock.patch.object(AppBaseView, "initial") as initial, \
                mock.patch.object(realtime_proxy.requests, "request") as upstream:
            response = FileOperateProxyView.as_view()(request, **self.kwargs)
        self.assertIn(response.status_code, (401, 403))
        initial.assert_not_called()
        upstream.assert_not_called()

    def test_authenticated_user_without_storage_permission_is_rejected(self):
        def no_permission(view, request, *args, **kwargs):
            self.component_context(view, request, *args, **kwargs)
            view.user_perms = []
            view.check_perms(request, *args, **kwargs)

        request = self.factory.post("/file-proxy/v2/file-operate/upload", {}, HTTP_AUTHORIZATION="GRJWT test-only")
        force_authenticate(request, user=self.user)
        with mock.patch.object(AppBaseView, "initial", no_permission), \
                mock.patch.object(realtime_proxy.requests, "request") as upstream:
            response = FileOperateProxyView.as_view()(request, **self.kwargs)
        self.assertEqual(response.status_code, 403)
        upstream.assert_not_called()

    def test_cross_enterprise_and_region_requests_are_rejected(self):
        for scenario in ("enterprise", "region"):

            def wrong_context(view, request, *args, **kwargs):
                self.component_context(view, request, *args, **kwargs)
                if scenario == "enterprise":
                    view.tenant.enterprise_id = "enterprise-b"
                else:
                    view.service.service_region = "region-b"

            request = self.factory.post("/file-proxy/v2/file-operate/upload", {}, HTTP_AUTHORIZATION="GRJWT test-only")
            force_authenticate(request, user=self.user)
            with mock.patch.object(AppBaseView, "initial", wrong_context), \
                    mock.patch.object(realtime_proxy.requests, "request") as upstream:
                response = FileOperateProxyView.as_view()(request, **self.kwargs)
            self.assertEqual(response.status_code, 403)
            upstream.assert_not_called()

    # capability_id: console.file-operate.raw-authorized-transfer
    def test_authorized_upload_preserves_raw_multipart_and_replaces_scope_headers(self):
        body = (b'--boundary\r\nContent-Disposition: form-data; name="files"; filename="folder/file.txt"\r\n'
                b'\r\ncontent\r\n--boundary--\r\n')
        request = self.factory.generic("POST",
                                       "/file-proxy/v2/file-operate/upload",
                                       body,
                                       content_type="multipart/form-data; boundary=boundary",
                                       HTTP_AUTHORIZATION="GRJWT test-only",
                                       HTTP_X_RAINBOND_FILE_TENANT="forged",
                                       HTTP_X_RAINBOND_FILE_SERVICE="forged",
                                       HTTP_X_RAINBOND_FILE_ACTOR="forged")
        force_authenticate(request, user=self.user)
        upstream_response = SimpleNamespace(status_code=200,
                                            headers={},
                                            iter_content=lambda chunk_size: iter([b"ok"]),
                                            close=lambda: None)
        region = SimpleNamespace(wsurl="ws://region.internal:6060", token="Token test-region-only")
        with mock.patch.object(AppBaseView, "initial", self.base_context()), \
                mock.patch.object(realtime_proxy.region_repo, "get_region_by_region_name", return_value=region), \
                mock.patch.object(realtime_proxy.requests, "request", return_value=upstream_response) as upstream:
            response = FileOperateProxyView.as_view()(request, **self.kwargs)
        headers = upstream.call_args.kwargs["headers"]
        self.assertEqual(headers["Authorization"], region.token)
        self.assertEqual(headers["X-Rainbond-File-Tenant"], "region-tenant-a")
        self.region_mapping.assert_called_once_with("tenant-a", "region-a")
        self.assertEqual(headers["X-Rainbond-File-Service"], "service-a")
        self.assertEqual(headers["X-Rainbond-File-Actor"], "7")
        self.assertEqual(upstream.call_args.kwargs["data"].read(), body)
        self.assertEqual(b"".join(response.streaming_content), b"ok")

    def test_missing_region_credential_fails_closed(self):
        request = self.factory.post("/file-proxy/v2/file-operate/upload", {}, HTTP_AUTHORIZATION="GRJWT test-only")
        force_authenticate(request, user=self.user)
        region = SimpleNamespace(wsurl="ws://region.internal:6060", token="")
        with mock.patch.object(AppBaseView, "initial", self.base_context()), \
                mock.patch.object(realtime_proxy.region_repo, "get_region_by_region_name", return_value=region), \
                mock.patch.dict("os.environ", {"REGION_TOKEN": ""}), \
                mock.patch.object(realtime_proxy.requests, "request") as upstream:
            response = FileOperateProxyView.as_view()(request, **self.kwargs)
        self.assertEqual(response.status_code, 503)
        upstream.assert_not_called()

    def test_automatic_upstream_cannot_send_region_credentials_to_request_host(self):
        request = self.factory.get("/file-proxy", HTTP_AUTHORIZATION="GRJWT test-only", HTTP_HOST="untrusted.example")
        force_authenticate(request, user=self.user)
        region = SimpleNamespace(wsurl="auto", token="Token test-region-only")
        upstream_response = SimpleNamespace(status_code=200,
                                            headers={},
                                            iter_content=lambda chunk_size: iter([b"ok"]),
                                            close=lambda: None)
        with mock.patch.object(AppBaseView, "initial", self.base_context()), \
                mock.patch.object(realtime_proxy.region_repo, "get_region_by_region_name", return_value=region), \
                mock.patch.dict("os.environ", {"REGION_WS_PROXY_TARGET": ""}), \
                mock.patch.object(realtime_proxy.requests, "request", return_value=upstream_response) as upstream:
            response = FileOperateProxyView.as_view()(request, **dict(self.kwargs,
                                                                      proxy_path="v2/file-operate/download/file.txt"))
        self.assertEqual(response.status_code, 503)
        upstream.assert_not_called()

    # capability_id: console.file-operate.generic-proxy-denial
    def test_generic_proxy_rejects_file_operations_including_encoded_paths(self):
        for path in ("v2/file-operate/upload", "v2/file-operate/download/file.txt", "v2/file-operate/mkdir",
                     "//v2/file-operate/upload", "v2/%66ile-operate/upload", "app/../v2/file-operate/upload"):
            with self.subTest(path=path), mock.patch("console.views.realtime_proxy.proxy_http_request") as upstream:
                response = RegionRealtimeProxyView.as_view()(RequestFactory().get("/proxy"),
                                                             region_name="region-a",
                                                             proxy_path=path)
                self.assertEqual(response.status_code, 403)
                upstream.assert_not_called()

    def test_unsupported_operation_and_method_never_reach_upstream(self):
        for method, path in (("GET", "v2/file-operate/upload"), ("POST", "v2/file-operate/download/file.txt"),
                             ("POST", "v2/file-operate/unknown")):
            request = self.factory.generic(method, "/file-proxy", HTTP_AUTHORIZATION="GRJWT test-only")
            force_authenticate(request, user=self.user)
            with mock.patch.object(AppBaseView, "initial", self.base_context()), \
                    mock.patch.object(realtime_proxy.requests, "request") as upstream:
                response = FileOperateProxyView.as_view()(request, **dict(self.kwargs, proxy_path=path))
            self.assertIn(response.status_code, (404, 405))
            upstream.assert_not_called()

    def test_component_access_requires_explicit_authorization_header(self):
        request = self.factory.get("/file-manage")
        force_authenticate(request, user=self.user)
        with mock.patch.object(AppBaseView, "initial") as initial:
            response = ComponentFileAccessView.as_view()(request, **self.kwargs)
        self.assertIn(response.status_code, (401, 403))
        initial.assert_not_called()

    def test_team_owner_and_enterprise_admin_keep_file_access(self):
        for role in ("is_team_owner", "is_enterprise_admin"):
            view = ComponentFileAccessView()
            setattr(view, role, True)
            view.user_perms = []
            request = RequestFactory().get("/file-manage")
            view.check_perms(request)

    def test_missing_or_uninitialized_region_mapping_never_reaches_upstream(self):
        for missing in (True, False):
            self.region_mapping.side_effect = ObjectDoesNotExist() if missing else None
            self.region_mapping.return_value = SimpleNamespace(region_tenant_id="")
            request = self.factory.get("/file-proxy", HTTP_AUTHORIZATION="GRJWT test-only")
            force_authenticate(request, user=self.user)
            with mock.patch.object(AppBaseView, "initial", self.base_context()), \
                    mock.patch.object(realtime_proxy.requests, "request") as upstream:
                response = FileOperateProxyView.as_view()(request, **dict(self.kwargs,
                                                                          proxy_path="v2/file-operate/download/file.txt"))
            self.assertIn(response.status_code, (403, 404))
            upstream.assert_not_called()

    def test_authorized_download_and_mkdir_use_component_scoped_upstream(self):
        for method, operation in (("GET", "download/file.txt"), ("POST", "mkdir")):
            request = self.factory.generic(method, "/file-proxy", HTTP_AUTHORIZATION="GRJWT test-only")
            force_authenticate(request, user=self.user)
            region = SimpleNamespace(wsurl="ws://region.internal:6060", token="Token test-region-only")
            upstream_response = SimpleNamespace(status_code=200,
                                                headers={"Content-Type": "application/octet-stream"},
                                                iter_content=lambda chunk_size: iter([b"file content"]),
                                                close=lambda: None)
            with mock.patch.object(AppBaseView, "initial", self.base_context()), \
                    mock.patch.object(realtime_proxy.region_repo, "get_region_by_region_name", return_value=region), \
                    mock.patch.object(realtime_proxy.requests, "request", return_value=upstream_response) as upstream:
                response = FileOperateProxyView.as_view()(request, **dict(self.kwargs,
                                                                          proxy_path="v2/file-operate/" + operation))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b"".join(response.streaming_content), b"file content")
            self.assertEqual(upstream.call_args.args[1], "http://region.internal:6060/v2/file-operate/" + operation)

    # capability_id: console.file-operate.scoped-file-url
    def test_file_list_returns_a_component_proxy_url_compatible_with_existing_ui(self):
        from console.views import app_overview
        request = RequestFactory(HTTP_HOST="console.example.com").get("/file-manage", {"region_name": "region-a"})
        view = app_overview.ManageFile()
        view.tenant_name = "team-a"
        view.tenant = SimpleNamespace(namespace="namespace-a", tenant_id="tenant-a")
        view.service = SimpleNamespace(service_alias="component-a", service_region="region-a", k8s_component_name="app")
        with mock.patch.object(app_overview.group_service, "get_file_and_dir", return_value=[]):
            response = view.get(request)
        base = response.data["data"]["bean"]["ws_url"]
        for operation in ("download/file.txt", "upload", "mkdir"):
            match = resolve(urlsplit(base).path + "/v2/file-operate/" + operation)
            self.assertIs(match.func.view_class, FileOperateProxyView)
            self.assertEqual(match.kwargs["tenantName"], "team-a")
            self.assertEqual(match.kwargs["serviceAlias"], "component-a")
            self.assertEqual(match.kwargs["region_name"], "region-a")

    def test_metadata_only_file_context_does_not_list_the_container(self):
        from console.views import app_overview
        request = RequestFactory(HTTP_HOST="console.example.com").get("/file-manage", {"metadata_only": "true"})
        view = app_overview.ManageFile()
        view.tenant_name = "team-a"
        view.tenant = SimpleNamespace(namespace="namespace-a", tenant_id="tenant-a")
        view.service = SimpleNamespace(service_alias="component-a", service_region="region-a", k8s_component_name="app")
        with mock.patch.object(app_overview.group_service, "get_file_and_dir") as listing:
            response = view.get(request)
        listing.assert_not_called()
        self.assertEqual(response.data["data"]["bean"]["namespace"], "namespace-a")

    # capability_id: console.file-transfer.native-download
    def test_native_download_uses_login_cookie_and_preserves_range_headers(self):
        transfer_id = 'a' * 32
        operation = 'v2/file-operate/transfers/' + transfer_id + '/content'
        for method, status_code in (("GET", 206), ("HEAD", 200), ("GET", 416)):
            with self.subTest(method=method, status=status_code):
                request = self.factory.generic(method, "/file-proxy", HTTP_RANGE="bytes=4-",
                                               HTTP_IF_RANGE='"snapshot"')
                request.COOKIES['token'] = 'test-only'
                force_authenticate(request, user=self.user)
                close = mock.Mock()
                headers = {'Content-Range': 'bytes 4-7/8', 'ETag': '"snapshot"', 'Accept-Ranges': 'bytes',
                           'Content-Length': '4'}
                upstream_response = SimpleNamespace(status_code=status_code, headers=headers,
                                                    iter_content=lambda chunk_size: iter([b'efgh']), close=close)
                region = SimpleNamespace(wsurl="ws://region.internal:6060", token="Token test-region-only")
                with mock.patch.object(AppBaseView, "initial", self.base_context()), \
                        mock.patch.object(realtime_proxy.region_repo, "get_region_by_region_name", return_value=region), \
                        mock.patch.object(realtime_proxy.requests, "request", return_value=upstream_response) as upstream:
                    response = FileOperateProxyView.as_view()(request, **dict(self.kwargs, proxy_path=operation))
                self.assertEqual(response.status_code, status_code)
                self.assertEqual(response['ETag'], '"snapshot"')
                self.assertEqual(upstream.call_args.kwargs['headers']['Range'], 'bytes=4-')
                self.assertEqual(upstream.call_args.kwargs['headers']['If-Range'], '"snapshot"')
                if method == 'GET':
                    self.assertEqual(b''.join(response.streaming_content), b'efgh')
                response.close()
                self.assertTrue(close.called)
                route = '/console/regions/region-a/teams/team-a/apps/component-a/file-proxy/' + operation
                self.assertIs(resolve(route).func.view_class, FileOperateProxyView)

    def test_cookie_only_cannot_create_upload_poll_or_cancel_transfers(self):
        for method, operation in (("POST", "transfers/uploads"), ("POST", "transfers/downloads"),
                                  ("GET", "transfers/" + 'a' * 32),
                                  ("POST", "transfers/" + 'a' * 32 + '/cancel')):
            request = self.factory.generic(method, '/file-proxy')
            request.COOKIES['token'] = 'test-only'
            force_authenticate(request, user=self.user)
            with mock.patch.object(AppBaseView, 'initial') as initial, \
                    mock.patch.object(realtime_proxy.requests, 'request') as upstream:
                response = FileOperateProxyView.as_view()(request, **dict(self.kwargs,
                                                                          proxy_path='v2/file-operate/' + operation))
            self.assertIn(response.status_code, (401, 403))
            initial.assert_not_called()
            upstream.assert_not_called()

    # capability_id: console.file-transfer.scoped-proxy
    def test_transfer_operations_are_allowlisted_and_component_scoped(self):
        transfer = 'transfers/' + 'a' * 32
        operations = (("POST", "transfers/uploads"), ("POST", "transfers/downloads"), ("GET", transfer),
                      ("POST", transfer + '/chunk'), ("POST", transfer + '/complete'), ("POST", transfer + '/cancel'))
        for method, operation in operations:
            request = self.factory.generic(method, '/file-proxy', HTTP_AUTHORIZATION='GRJWT test-only')
            force_authenticate(request, user=self.user)
            with mock.patch.object(AppBaseView, 'initial', self.base_context()), \
                    mock.patch('console.views.file_operate.proxy_http_request', return_value=HttpResponse()) as proxy:
                response = FileOperateProxyView.as_view()(request, **dict(self.kwargs,
                                                                          proxy_path='v2/file-operate/' + operation))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(proxy.call_args.kwargs['file_scope'], ('region-tenant-a', 'service-a'))
            self.assertEqual(proxy.call_args.kwargs['file_actor'], 7)
            route = '/console/regions/region-a/teams/team-a/apps/component-a/file-proxy/v2/file-operate/' + operation
            self.assertIs(resolve(route).func.view_class, FileOperateProxyView)

    def test_transfer_chunk_forwards_raw_body_and_closes_an_unstarted_stream(self):
        boundary = '----transfer-test'
        body = (b'------transfer-test\r\nContent-Disposition: form-data; name="files"; filename="chunk"\r\n'
                b'Content-Type: application/octet-stream\r\n\r\nchunk-content\r\n------transfer-test--\r\n')
        request = self.factory.post('/file-proxy', body,
                                    content_type='multipart/form-data; boundary=' + boundary,
                                    HTTP_AUTHORIZATION='GRJWT test-only')
        force_authenticate(request, user=self.user)
        upstream_response = SimpleNamespace(status_code=200, headers={},
                                            iter_content=lambda chunk_size: iter([b'ok']), close=mock.Mock())
        region = SimpleNamespace(wsurl='ws://region.internal:6060', token='Token test-region-only')
        with mock.patch.object(AppBaseView, 'initial', self.base_context()), \
                mock.patch.object(realtime_proxy.region_repo, 'get_region_by_region_name', return_value=region), \
                mock.patch.object(realtime_proxy.requests, 'request', return_value=upstream_response) as upstream:
            response = FileOperateProxyView.as_view()(request, **dict(
                self.kwargs, proxy_path='v2/file-operate/transfers/' + 'a' * 32 + '/chunk'))
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(upstream.call_args.kwargs['files'])
        self.assertEqual(upstream.call_args.kwargs['data'].read(), body)
        response.close()
        upstream_response.close.assert_called_once()
