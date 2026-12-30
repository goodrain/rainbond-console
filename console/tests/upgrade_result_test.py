# -*- coding: utf-8 -*-
import json
import os
from types import SimpleNamespace
from unittest import TestCase, mock
from urllib.parse import parse_qs, urlsplit

from console.tests.upgrade_view_test import upgrade_view

from console.tests.upgrade_planning_fixtures import (accepted_upgrade_receipt, managed_planning_response, upgrade_targets)

TARGETS = upgrade_targets()
ACCEPTED = accepted_upgrade_receipt(TARGETS)


# capability_id: console.upgrade.result-propagation
class UpgradeResultTests(TestCase):
    def setUp(self):
        self.view = upgrade_view.UpgradeView()
        self.view.user = SimpleNamespace(enterprise_id="enterprise-a")
        self.request = SimpleNamespace(data=TARGETS, query_params={}, META={})
        self.region_access = mock.patch.object(upgrade_view.region_repo,
                                               "get_enterprise_region_by_region_name",
                                               return_value=SimpleNamespace(region_name="region-a"))
        self.region_access.start()
        self.addCleanup(self.region_access.stop)

    def post(self, responses, names=("region-a", "region-b")):
        upgrade_view.upgrade_record_store.mark_status(self.view.user.enterprise_id, "dismiss")
        regions = [SimpleNamespace(region_name=name) for name in names]
        with mock.patch.object(upgrade_view.region_repo, "get_regions_by_enterprise_id", return_value=regions), \
                mock.patch.object(upgrade_view.region_api, "list_upgrade_status", return_value=managed_planning_response()), \
                mock.patch.object(upgrade_view.region_api, "upgrade_region", side_effect=responses) as call:
            response = self.view.post(self.request)
        return response, call

    def test_all_regions_accept_without_claiming_rollout_completed(self):
        response, call = self.post([ACCEPTED, {"list": []}])
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["data"]["success"])
        self.assertEqual(len(response.data["data"]["regions"]), 2)
        self.assertEqual(response.data["data"]["regions"][0]["components"][0]["status"], "Accepted")
        self.assertEqual(response.data["data"]["bean"]["region-b"], {"list": []})
        self.assertEqual(call.call_count, 2)

    def test_partial_failure_keeps_all_region_and_component_results(self):
        failed = {
            "bean": {
                "success":
                False,
                "components": [{
                    "name": "rbd-api",
                    "target_image": TARGETS["rbd-api"],
                    "status": "Failed",
                    "message": "patch forbidden"
                }]
            },
            "list": ["rbd-api patch forbidden"]
        }
        response, call = self.post([failed, ACCEPTED])
        self.assertEqual(response.status_code, 502)
        self.assertFalse(response.data["data"]["success"])
        self.assertEqual(response.data["data"]["regions"][0]["components"], failed["bean"]["components"])
        self.assertFalse(response.data["data"]["regions"][0]["success"])
        self.assertTrue(response.data["data"]["regions"][1]["success"])
        self.assertEqual(call.call_count, 2)

    def test_legacy_component_errors_are_not_success(self):
        response, _ = self.post([{"list": ["rbd-api get forbidden"]}], names=("region-a", ))
        self.assertEqual(response.status_code, 502)
        self.assertIn("rbd-api get forbidden", response.data["data"]["regions"][0]["error"])

    def test_unknown_or_incomplete_responses_fail_closed(self):
        for body in (None, {}, [], {
                "list": None
        }, {
                "bean": {
                    "success": True
                }
        }, {
                "bean": {
                    "success": True,
                    "components": []
                }
        }, {
                "bean": {
                    "success": True,
                    "components": [{
                        "name": "rbd-api",
                        "status": "Accepted"
                    }]
                }
        }, dict(ACCEPTED, http_status=502)):
            with self.subTest(body=body):
                response, _ = self.post([body], names=("region-a", ))
                self.assertEqual(response.status_code, 502)
                self.assertFalse(response.data["data"]["success"])

    def test_network_failure_does_not_abort_remaining_regions_or_expose_exception(self):
        response, call = self.post([RuntimeError("request transport detail"), ACCEPTED])
        self.assertEqual(response.status_code, 502)
        self.assertEqual(call.call_count, 2)
        self.assertNotIn("transport detail", json.dumps(response.data))
        self.assertTrue(response.data["data"]["regions"][1]["success"])

    def test_empty_regions_and_invalid_requests_fail_without_mutation(self):
        response, call = self.post([], names=())
        self.assertEqual(response.status_code, 409)
        call.assert_not_called()
        for value in ({}, [], {"rbd-api": ""}, {"rbd-api": 123}, {"rbd-api-": "image:v1"}):
            self.request.data = value
            response, call = self.post([ACCEPTED], names=("region-a", ))
            self.assertEqual(response.status_code, 400)
            call.assert_not_called()

    def test_polling_passes_explicit_target_images(self):
        self.request.query_params = {"targets": json.dumps(TARGETS)}
        status = [{
            "name": name,
            "target_image": image,
            "status": "Upgrading",
            "progress": 0
        } for name, image in TARGETS.items()]
        with mock.patch.object(upgrade_view.region_api, "list_upgrade_status", return_value={"list": status}) as call:
            response = self.view.get(self.request, "region-a")
        call.assert_called_once_with("region-a", targets=TARGETS, planning=True)
        self.assertEqual(response.data["data"]["list"], status)

    def test_old_core_or_missing_target_component_cannot_appear_complete(self):
        self.request.query_params = {"targets": json.dumps(TARGETS)}
        for statuses in ([{
                "name": "rbd-api",
                "status": "Completed",
                "progress": 100
        }], [{
                "name": "rbd-worker",
                "status": "Completed",
                "target_image": TARGETS["rbd-api"]
        }]):
            with mock.patch.object(upgrade_view.region_api, "list_upgrade_status", return_value={"list": statuses}):
                response = self.view.get(self.request, "region-a")
            self.assertEqual(response.status_code, 502)
            self.assertFalse(response.data["data"]["success"])

    def test_legacy_polling_without_targets_keeps_original_call(self):
        with mock.patch.object(upgrade_view.region_api,
                               "list_upgrade_status",
                               return_value={"list": [{
                                   "name": "rbd-api",
                                   "status": "Completed",
                                   "progress": 100
                               }]}) as call:
            response = self.view.get(self.request, "region-a")
        self.assertEqual(response.status_code, 200)
        call.assert_called_once_with("region-a")

    def test_invalid_targets_are_rejected_before_region_call(self):
        for targets in ("{", "[]", "{}", '{"rbd-api": ""}'):
            self.request.query_params = {"targets": targets}
            with mock.patch.object(upgrade_view.region_api, "list_upgrade_status") as call:
                response = self.view.get(self.request, "region-a")
            self.assertEqual(response.status_code, 400)
            call.assert_not_called()

    def test_status_transport_or_invalid_response_cannot_appear_complete(self):
        for value in (None, {}, {
                "list": []
        }, {
                "list": "Completed"
        }, RuntimeError("transport detail"), {
                "list": [{
                    "name": "rbd-api",
                    "status": "Completed"
                }, {
                    "name": "rbd-api",
                    "status": "Completed"
                }]
        }):
            with mock.patch.object(upgrade_view.region_api, "list_upgrade_status") as call:
                if isinstance(value, Exception):
                    call.side_effect = value
                else:
                    call.return_value = value
                response = self.view.get(self.request, "region-a")
            self.assertEqual(response.status_code, 502)
            self.assertFalse(response.data["data"]["success"])
            self.assertNotIn("transport detail", json.dumps(response.data))


# capability_id: console.upgrade.enterprise-access
class UpgradeEnterpriseAccessTests(TestCase):
    def test_all_upgrade_views_require_existing_enterprise_admin_flag(self):
        for view_class in (upgrade_view.UpgradeView, upgrade_view.UpgradeVersionLView, upgrade_view.UpgradeVersionRView,
                           upgrade_view.UpgradeVersionImagesView):
            view = view_class()
            with mock.patch.object(upgrade_view.JWTAuthApiView, "initial"), \
                    mock.patch.object(upgrade_view.region_api, "upgrade_region") as call:
                with self.assertRaises(upgrade_view.PermissionDenied):
                    view.initial(mock.Mock())
            call.assert_not_called()
            view.is_enterprise_admin = True
            with mock.patch.object(upgrade_view.JWTAuthApiView, "initial"):
                view.initial(mock.Mock())

    def test_missing_enterprise_context_is_denied_before_region_access(self):
        for enterprise_id in (None, ""):
            view = upgrade_view.UpgradeView()
            view.user = SimpleNamespace(enterprise_id=enterprise_id)
            request = SimpleNamespace(data=TARGETS, query_params={}, META={})
            with mock.patch.object(upgrade_view.region_repo, "get_regions_by_enterprise_id") as regions, \
                    mock.patch.object(upgrade_view.region_repo, "get_enterprise_region_by_region_name") as membership, \
                    mock.patch.object(upgrade_view.region_api, "_request") as transport:
                with self.assertRaises(upgrade_view.PermissionDenied):
                    view.post(request)
                with self.assertRaises(upgrade_view.PermissionDenied):
                    view.get(request, "region-a")
            regions.assert_not_called()
            membership.assert_not_called()
            transport.assert_not_called()

    def test_trigger_uses_only_current_enterprise_regions(self):
        view = upgrade_view.UpgradeView()
        view.user = SimpleNamespace(enterprise_id="enterprise-a")
        request = SimpleNamespace(data=TARGETS, META={})
        with mock.patch.object(upgrade_view.region_repo, "get_regions_by_enterprise_id", return_value=[
                SimpleNamespace(region_name="region-a")]) as regions, \
                mock.patch.object(upgrade_view.region_repo, "get_all_regions") as all_regions, \
                mock.patch.object(upgrade_view.region_api, "list_upgrade_status", return_value=managed_planning_response()), \
                mock.patch.object(upgrade_view.region_api, "upgrade_region", return_value=ACCEPTED):
            response = view.post(request)
        self.assertEqual(response.status_code, 200)
        regions.assert_called_once_with("enterprise-a")
        all_regions.assert_not_called()

    def test_foreign_region_status_is_rejected_without_region_request(self):
        view = upgrade_view.UpgradeView()
        view.user = SimpleNamespace(enterprise_id="enterprise-a")
        with mock.patch.object(upgrade_view.region_repo, "get_enterprise_region_by_region_name", return_value=None) as region, \
                mock.patch.object(upgrade_view.region_api, "list_upgrade_status") as call:
            response = view.get(SimpleNamespace(query_params={}), "foreign-region")
        self.assertEqual(response.status_code, 404)
        region.assert_called_once_with("enterprise-a", "foreign-region")
        call.assert_not_called()


# capability_id: console.upgrade.region-protocol
class UpgradeRegionProtocolTests(TestCase):
    def setUp(self):
        self.client = upgrade_view.RegionInvokeApi()
        self.access = mock.patch.object(self.client,
                                        "_RegionInvokeApi__get_region_access_info",
                                        return_value=("https://region.internal", "test-only"))
        self.access.start()
        self.addCleanup(self.access.stop)
        self.headers = mock.patch.object(self.client, "_set_headers")
        self.headers.start()
        self.addCleanup(self.headers.stop)

    def test_accepted_receipt_is_returned_unchanged(self):
        with mock.patch.object(self.client, "_post", return_value=(SimpleNamespace(status=200), ACCEPTED)) as post:
            response = self.client.upgrade_region("region-a", TARGETS)
        self.assertEqual(response, ACCEPTED)
        self.assertEqual(json.loads(post.call_args.kwargs["body"]), TARGETS)

    def test_non_json_http_failure_is_not_converted_to_success(self):
        error = self.client.CallApiError("region", "https://region.internal", "POST", SimpleNamespace(status=502), None)
        with mock.patch.object(self.client, "_post", side_effect=error):
            with self.assertRaises(self.client.CallApiError):
                self.client.upgrade_region("region-a", TARGETS)

    def test_structured_http_error_receipt_is_preserved(self):
        failed = {"bean": {"success": False, "components": [{"name": "rbd-api", "status": "Failed"}]}, "list": ["denied"]}
        error = self.client.CallApiError("region", "https://region.internal", "POST", SimpleNamespace(status=502), failed)
        with mock.patch.object(self.client, "_post", side_effect=error):
            response = self.client.upgrade_region("region-a", TARGETS)
        self.assertEqual(response["bean"], failed["bean"])
        self.assertEqual(response["http_status"], 502)

    def test_status_target_query_preserves_image_with_digest(self):
        targets = {"rbd-api": "registry.internal/rbd-api@sha256:" + "a" * 64}
        with mock.patch.object(self.client, "_get", return_value=(SimpleNamespace(status=200), {"list": []})) as get:
            self.client.list_upgrade_status("region-a", targets=targets)
        query = parse_qs(urlsplit(get.call_args.args[0]).query)
        self.assertEqual(json.loads(query["targets"][0]), targets)

    def test_legacy_status_url_is_unchanged(self):
        with mock.patch.object(self.client, "_get", return_value=(SimpleNamespace(status=200), {"list": []})) as get:
            self.client.list_upgrade_status("region-a")
        self.assertEqual(get.call_args.args[0], "https://region.internal/v2/cluster/rbd-upgrade/status")


# capability_id: console.upgrade.internal-version-feed
class UpgradeInternalFeedTests(TestCase):
    def setUp(self):
        upgrade_view.clear_version_info_cache()

    def tearDown(self):
        upgrade_view.clear_version_info_cache()

    def test_explicit_feed_is_used_when_cloud_market_disabled(self):
        response = mock.Mock()
        response.json.return_value = [{"version": "v6.13"}]
        with mock.patch.dict(os.environ, {"VERSION_INFO_URL": "http://versions.internal/feed.json", "VERSION_INFO_TIMEOUT": ""}), \
                mock.patch.object(upgrade_view, "is_cloud_market_disabled", return_value=True), \
                mock.patch.object(upgrade_view.requests, "get", return_value=response) as get:
            result = upgrade_view.fetch_json_data()
        self.assertEqual(result, [{"version": "v6.13"}])
        get.assert_called_once_with("http://versions.internal/feed.json", timeout=upgrade_view.VERSION_INFO_TIMEOUT)

    def test_blank_feed_does_not_fall_back_to_public_cloud_when_disabled(self):
        with mock.patch.dict(os.environ, {"VERSION_INFO_URL": "  "}), \
                mock.patch.object(upgrade_view, "is_cloud_market_disabled", return_value=True), \
                mock.patch.object(upgrade_view.requests, "get") as get:
            result = upgrade_view.fetch_json_data()
        self.assertIsNone(result)
        get.assert_not_called()
