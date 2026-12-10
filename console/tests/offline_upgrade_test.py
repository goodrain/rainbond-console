import io
import json
from types import SimpleNamespace
from unittest import TestCase, mock

from rest_framework.exceptions import NotFound, PermissionDenied

from console.services.offline_upgrade import allowed_request, bounded_chunks, collect_runtime_usage, proxy_region_request
from console.exception.main import ServiceHandleException
from console.views.offline_upgrade import OfflineUpgradeView


class OfflineUpgradeTests(TestCase):
    def setUp(self):
        self.usage = {"schema_version": 1, "complete": True, "components": []}
        patch = mock.patch("console.views.offline_upgrade.collect_runtime_usage", return_value=self.usage)
        self.collect_usage = patch.start()
        self.addCleanup(patch.stop)

    # capability_id: console.offline-upgrade.admin-proxy
    def test_non_admin_and_foreign_regions_are_rejected_before_forwarding(self):
        view = OfflineUpgradeView()
        view.user = SimpleNamespace(enterprise_id="enterprise")
        view.is_enterprise_admin = False
        with self.assertRaises(PermissionDenied):
            view.check_region("region")
        view.is_enterprise_admin = True
        with mock.patch("console.views.offline_upgrade.region_repo.get_enterprise_region_by_region_name", return_value=None), \
                self.assertRaises(NotFound):
            view.check_region("foreign")
        with mock.patch("console.views.offline_upgrade.region_repo.get_enterprise_region_by_region_name",
                        return_value=SimpleNamespace(enterprise_id="enterprise")) as get_region:
            self.assertEqual(view.check_region("region"), "enterprise")
            get_region.assert_called_once_with("enterprise", "region")

    # capability_id: console.offline-upgrade.admin-proxy
    def test_only_fixed_method_path_pairs_are_forwarded(self):
        identity = "a" * 32
        self.assertTrue(allowed_request("PUT", "/packages/" + identity + "/content"))
        self.assertTrue(allowed_request("POST", "/build-environments/" + "b" * 64 + "/plans"))
        for method, path in [("DELETE", "/packages"), ("POST", "/packages/../operations"),
                             ("GET", "https://foreign.invalid/packages"), ("GET", "/operations?token=x"),
                             ("GET", "/packages/%2e%2e"), ("GET", "/operations/" + identity + "/retry")]:
            self.assertFalse(allowed_request(method, path))

    # capability_id: console.offline-upgrade.streaming-upload
    def test_upload_is_forwarded_in_bounded_reads_without_replaying_it(self):
        class Stream(io.BytesIO):
            def read(self, size=-1):
                if not 0 < size <= 65536:
                    raise AssertionError("unbounded upload read")
                return super().read(size)

        data = b"data" * 40000
        chunks = bounded_chunks(Stream(data), len(data))
        self.assertEqual(b"".join(chunks), data)
        with self.assertRaises(ValueError):
            list(bounded_chunks(io.BytesIO(b"short"), 9))

    # capability_id: console.offline-upgrade.admin-proxy
    def test_transport_preserves_accepted_conflict_and_server_owned_credentials(self):
        configuration = SimpleNamespace(verify_ssl=False, cert_file="", key_file="")
        response = SimpleNamespace(status=202,
                                   read=mock.Mock(return_value=b'{"code":202,"data":{"bean":{"id":"op"}}}'),
                                   release_conn=mock.Mock())
        client = SimpleNamespace(request=mock.Mock(return_value=response), clear=mock.Mock())
        api = SimpleNamespace(create_client=mock.Mock(return_value=client))
        region = SimpleNamespace(url="https://region.invalid")
        with mock.patch("console.services.offline_upgrade.Configuration", return_value=configuration):
            status, result = proxy_region_request(api, region, region.url, "server-owned", "POST", "/operations",
                                                  b'{"plan_id":"plan"}', {"Idempotency-Key": "operation-attempt"})
        self.assertEqual(status, 202)
        self.assertEqual(result["data"]["bean"]["id"], "op")
        call = client.request.call_args
        self.assertEqual(call.args, ("POST", "https://region.invalid/v2/cluster/offline/operations"))
        self.assertFalse(call.kwargs["retries"])
        self.assertFalse(call.kwargs["redirect"])
        self.assertEqual(call.kwargs["headers"]["Authorization"], "server-owned")
        self.assertTrue(configuration.verify_ssl)
        response.release_conn.assert_called_once()
        client.clear.assert_called_once()

    # capability_id: console.offline-upgrade.streaming-upload
    def test_view_does_not_read_binary_body_or_parse_it_as_json(self):
        class Request:
            META = {"CONTENT_LENGTH": "7", "HTTP_UPLOAD_OFFSET": "4", "CONTENT_TYPE": "application/octet-stream"}
            stream = io.BytesIO(b"payload")

            @property
            def body(self):
                raise AssertionError("raw body should not be buffered")

            @property
            def data(self):
                raise AssertionError("binary content should not be parsed")

        view = OfflineUpgradeView()
        view.check_region = mock.Mock(return_value="enterprise")
        with mock.patch("console.views.offline_upgrade.region_api.offline_upgrade_request",
                        return_value=(200, {
                            "code": 200,
                            "data": {
                                "bean": {
                                    "offset": 11
                                }
                            }
                        })) as forward:
            response = view.put(Request(), region_name="region", resource="packages/" + "a" * 32 + "/content")
        self.assertEqual(response.status_code, 200)
        self.assertIs(forward.call_args.kwargs["body"], Request.stream)
        self.assertEqual(forward.call_args.kwargs["headers"], {"Content-Length": "7", "Upload-Offset": "4"})

    def test_upload_rejects_invalid_size_or_offset_without_forwarding(self):
        view = OfflineUpgradeView()
        view.check_region = mock.Mock(return_value="enterprise")
        for length, offset in [("0", "0"), (str(21 << 20), "0"), ("3", "-1"), ("unknown", "0")]:
            request = SimpleNamespace(META={"CONTENT_LENGTH": length, "HTTP_UPLOAD_OFFSET": offset}, stream=io.BytesIO(b"bad"))
            with mock.patch("console.views.offline_upgrade.region_api.offline_upgrade_request") as forward:
                response = view.put(request, region_name="region", resource="packages/" + "a" * 32 + "/content")
            self.assertEqual(response.status_code, 400)
            forward.assert_not_called()

    def test_json_request_preserves_region_status(self):
        view = OfflineUpgradeView()
        view.check_region = mock.Mock(return_value="enterprise")
        request = SimpleNamespace(META={"CONTENT_LENGTH": "20"}, data={"plan_id": "current"})
        with mock.patch("console.views.offline_upgrade.region_api.offline_upgrade_request",
                        return_value=(409, {
                            "code": 409,
                            "msg": "baseline changed"
                        })) as forward:
            response = view.post(request, region_name="region", resource="operations")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(json.loads(forward.call_args.kwargs["body"]), {"plan_id": "current", "runtime_usage": self.usage})

    # capability_id: console.offline-upgrade.streaming-upload
    def test_transport_streams_one_chunk_with_length_and_offset(self):
        configuration = SimpleNamespace(verify_ssl=False, cert_file="fixture.crt", key_file="fixture.key")
        response = SimpleNamespace(status=409,
                                   read=mock.Mock(return_value=b'{"msg":"offset changed"}'),
                                   release_conn=mock.Mock())
        observed = {}

        def send(method, url, **kwargs):
            observed.update(kwargs)
            observed["uploaded"] = b"".join(kwargs["body"])
            return response

        client = SimpleNamespace(request=mock.Mock(side_effect=send), clear=mock.Mock())
        api = SimpleNamespace(create_client=mock.Mock(return_value=client))
        region = SimpleNamespace(url="https://region.invalid")
        with mock.patch("console.services.offline_upgrade.Configuration", return_value=configuration):
            status, result = proxy_region_request(api, region, region.url, "", "PUT", "/packages/" + "a" * 32 + "/content",
                                                  io.BytesIO(b"payload"), {
                                                      "Content-Length": "7",
                                                      "Upload-Offset": "10"
                                                  })
        self.assertEqual((status, result), (409, {"msg": "offset changed"}))
        self.assertEqual(observed["uploaded"], b"payload")
        self.assertEqual(observed["headers"], {
            "Content-Type": "application/octet-stream",
            "Content-Length": "7",
            "Upload-Offset": "10"
        })
        self.assertFalse(observed["retries"])

    # capability_id: console.offline-upgrade.admin-proxy
    def test_transport_rejects_unsafe_origins_headers_and_unbounded_responses(self):
        api = SimpleNamespace(create_client=mock.Mock())
        region = SimpleNamespace(url="https://region.invalid")
        for endpoint in ["http://region.invalid", "https://region.invalid/unexpected", "https://user@region.invalid"]:
            with self.assertRaises(ServiceHandleException):
                proxy_region_request(api, region, endpoint, "server-owned", "GET", "/packages")
        api.create_client.assert_not_called()
        with self.assertRaises(ValueError):
            proxy_region_request(api,
                                 region,
                                 region.url,
                                 "server-owned",
                                 "GET",
                                 "/packages",
                                 headers={"Authorization": "caller"})
        with self.assertRaises(ValueError):
            proxy_region_request(api, region, region.url, "server-owned", "POST", "/operations", b"x" * ((1 << 20) + 1))
        configuration = SimpleNamespace(verify_ssl=False, cert_file="", key_file="")
        response = SimpleNamespace(status=200, read=mock.Mock(return_value=b"x" * ((4 << 20) + 1)), release_conn=mock.Mock())
        client = SimpleNamespace(request=mock.Mock(return_value=response), clear=mock.Mock())
        api.create_client.return_value = client
        with mock.patch("console.services.offline_upgrade.Configuration", return_value=configuration):
            with self.assertRaises(ServiceHandleException):
                proxy_region_request(api, region, region.url, "", "GET", "/packages")
            with self.assertRaises(ServiceHandleException):
                proxy_region_request(api, region, region.url, "server-owned", "GET", "/packages")
        response.release_conn.assert_called_once()
        client.clear.assert_called_once()

    # capability_id: console.offline-upgrade.admin-proxy
    def test_get_normalizes_actual_region_envelopes_for_ui(self):
        view = OfflineUpgradeView()
        view.check_region = mock.Mock(return_value="enterprise")
        with mock.patch("console.views.offline_upgrade.region_api.offline_upgrade_request",
                        return_value=(200, {
                            "list": [{
                                "id": "package"
                            }]
                        })):
            response = view.get(SimpleNamespace(), region_name="region", resource="packages")
        self.assertEqual(response.data["data"]["list"], [{"id": "package"}])
        self.assertEqual(response.data["code"], 200)

    def test_json_limits_reject_before_reading_large_metadata(self):
        view = OfflineUpgradeView()
        view.check_region = mock.Mock(return_value="enterprise")
        request = SimpleNamespace(META={"CONTENT_LENGTH": str((1 << 20) + 1)})
        self.assertEqual(view.post(request, region_name="region", resource="packages").status_code, 413)
        request = SimpleNamespace(META={}, data=[])
        self.assertEqual(view.post(request, region_name="region", resource="packages").status_code, 400)
        request = SimpleNamespace(META={"HTTP_IDEMPOTENCY_KEY": "valid-attempt"}, data={"plan_id": "current"})
        with mock.patch("console.views.offline_upgrade.region_api.offline_upgrade_request",
                        return_value=(202, {
                            "bean": {
                                "id": "op"
                            }
                        })) as forward:
            self.assertEqual(view.post(request, region_name="region", resource="operations").status_code, 202)
        self.assertEqual(forward.call_args.kwargs["headers"], {"Idempotency-Key": "valid-attempt"})

    # capability_id: console.offline-upgrade.runtime-usage
    def test_activation_and_execution_replace_browser_claims_with_server_inventory(self):
        view = OfflineUpgradeView()
        view.check_region = mock.Mock(return_value="enterprise")
        for resource, data in [("packages/" + "a" * 32 + "/plans", {
                "action": "activate"
        }), ("build-environments/" + "b" * 64 + "/plans", {}), ("operations", {
                "plan_id": "plan"
        }), ("operations/" + "c" * 32 + "/retry", {})]:
            request = SimpleNamespace(META={}, data={**data, "runtime_usage": {"complete": True, "components": ["forged"]}})
            with mock.patch("console.views.offline_upgrade.region_api.offline_upgrade_request",
                            return_value=(200, {
                                "bean": {}
                            })) as forward:
                view.post(request, region_name="region", resource=resource)
            sent = json.loads(forward.call_args.kwargs["body"])
            self.assertEqual(sent["runtime_usage"], self.usage)
        self.assertEqual(self.collect_usage.call_count, 4)
        self.collect_usage.assert_called_with("enterprise", "region")

    # capability_id: console.offline-upgrade.runtime-usage
    def test_retry_cannot_reuse_browser_inventory_when_server_inventory_is_unavailable(self):
        view = OfflineUpgradeView()
        view.check_region = mock.Mock(return_value="enterprise")
        request = SimpleNamespace(META={}, data={"runtime_usage": {"schema_version": 1, "complete": True, "components": []}})
        self.collect_usage.side_effect = ServiceHandleException("runtime inventory unavailable", status_code=503)
        with mock.patch("console.views.offline_upgrade.region_api.offline_upgrade_request",
                        return_value=(202, {"bean": {"id": "operation"}})) as forward, \
                self.assertRaises(ServiceHandleException) as failure:
            view.post(request, region_name="region", resource="operations/" + "c" * 32 + "/retry")
        self.assertEqual(failure.exception.status_code, 503)
        forward.assert_not_called()

    def test_reads_and_binary_uploads_do_not_collect_runtime_inventory(self):
        view = OfflineUpgradeView()
        view.check_region = mock.Mock(return_value="enterprise")
        with mock.patch("console.views.offline_upgrade.region_api.offline_upgrade_request", return_value=(200, {"list": []})):
            view.get(SimpleNamespace(), region_name="region", resource="packages")
            request = SimpleNamespace(META={"CONTENT_LENGTH": "3", "HTTP_UPLOAD_OFFSET": "0"}, stream=io.BytesIO(b"tar"))
            view.put(request, region_name="region", resource="packages/" + "a" * 32 + "/content")
        self.collect_usage.assert_not_called()


class OfflineRuntimeUsageTests(TestCase):
    # capability_id: console.offline-upgrade.runtime-usage
    def test_inventory_keeps_component_architecture_and_accepts_legacy_empty_architecture(self):
        services = [
            SimpleNamespace(service_id="a" * 32, tenant_id="team", language="Node.js", build_strategy="cnb", arch="arm64"),
            SimpleNamespace(service_id="b" * 32, tenant_id="team", language="Python", build_strategy="cnb")
        ]
        query = mock.Mock()
        query.order_by.return_value.iterator.return_value = iter(services)
        env_query = mock.Mock()
        env_query.filter.return_value.values_list.side_effect = [[("CNB_NODE_VERSION", "22")], [("BP_CPYTHON_VERSION", "3.13")]]
        with mock.patch("console.services.offline_upgrade.service_repo.get_service_by_region", return_value=query), \
                mock.patch("console.services.offline_upgrade.env_var_repo.get_service_env", return_value=env_query):
            result = collect_runtime_usage("enterprise", "region")
        self.assertEqual(result["components"][0]["arch"], "arm64")
        self.assertEqual(result["components"][1].get("arch", ""), "")

    # capability_id: console.offline-upgrade.runtime-usage
    def test_inventory_scopes_region_and_supports_legacy_build_type_without_exposing_other_envs(self):
        services = [
            SimpleNamespace(service_id="a" * 32, tenant_id="team-a", language="Node.js", build_strategy=""),
            SimpleNamespace(service_id="b" * 32, tenant_id="team-b", language="Java-maven", build_strategy="cnb"),
            SimpleNamespace(service_id="c" * 32, tenant_id="team-a", language="Python", build_strategy="slug")
        ]
        query = mock.Mock()
        query.order_by.return_value.iterator.return_value = iter(services)
        values = [[("BUILD_TYPE", "cnb"), ("CNB_NODE_VERSION", "22.22.0")], [("BP_JVM_VERSION", "17")], []]
        env_query = mock.Mock()
        env_query.filter.return_value.values_list.side_effect = values
        with mock.patch("console.services.offline_upgrade.service_repo.get_service_by_region",
                        return_value=query) as list_services, \
                mock.patch("console.services.offline_upgrade.env_var_repo.get_service_env", return_value=env_query) as envs:
            result = collect_runtime_usage("enterprise", "region")
        list_services.assert_called_once_with("enterprise", "region")
        self.assertEqual(
            result, {
                "schema_version":
                1,
                "complete":
                True,
                "components": [{
                    "service_id": "a" * 32,
                    "language": "nodejs",
                    "version": "22.22.0",
                    "unknown": False
                }, {
                    "service_id": "b" * 32,
                    "language": "java",
                    "version": "17",
                    "unknown": False
                }]
            })
        self.assertEqual(envs.call_args_list[0].args, ("team-a", "a" * 32))
        selected = env_query.filter.call_args.kwargs["attr_name__in"]
        self.assertNotIn("DB_PASSWORD", selected)
        self.assertNotIn("CNB_MIRROR_NPMRC", selected)

    # capability_id: console.offline-upgrade.runtime-usage
    def test_missing_versions_and_unknown_languages_are_preserved_as_unknown(self):
        services = [
            SimpleNamespace(service_id="a" * 32, tenant_id="team", language="Python", build_strategy="cnb"),
            SimpleNamespace(service_id="b" * 32, tenant_id="team", language="unrecognized-language", build_strategy="")
        ]
        query = mock.Mock()
        query.order_by.return_value.iterator.return_value = iter(services)
        env_query = mock.Mock()
        env_query.filter.return_value.values_list.side_effect = [[], [("BUILD_TYPE", "cnb")]]
        with mock.patch("console.services.offline_upgrade.service_repo.get_service_by_region", return_value=query), \
                mock.patch("console.services.offline_upgrade.env_var_repo.get_service_env", return_value=env_query):
            result = collect_runtime_usage("enterprise", "region")
        self.assertEqual(len(result["components"]), 2)
        self.assertTrue(all(item["unknown"] for item in result["components"]))
        self.assertEqual(result["components"][0]["language"], "python")
        self.assertEqual(result["components"][1]["language"], "")

    def test_database_failure_cannot_be_reported_as_an_empty_complete_inventory(self):
        with mock.patch("console.services.offline_upgrade.service_repo.get_service_by_region",
                        side_effect=RuntimeError("unavailable")), \
                self.assertRaises(ServiceHandleException):
            collect_runtime_usage("enterprise", "region")

    def test_pure_static_build_does_not_claim_a_node_runtime(self):
        query = mock.Mock()
        query.order_by.return_value.iterator.return_value = iter(
            [SimpleNamespace(service_id="a" * 32, tenant_id="team", language="static", build_strategy="cnb")])
        env_query = mock.Mock()
        env_query.filter.return_value.values_list.return_value = []
        with mock.patch("console.services.offline_upgrade.service_repo.get_service_by_region", return_value=query), \
                mock.patch("console.services.offline_upgrade.env_var_repo.get_service_env", return_value=env_query):
            result = collect_runtime_usage("enterprise", "region")
        self.assertEqual(result["components"], [])
