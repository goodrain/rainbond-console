# -*- coding: utf-8 -*-
import json
from contextlib import ExitStack
from types import SimpleNamespace
from unittest import TestCase, mock
from urllib.parse import parse_qs, urlsplit

from console.tests.upgrade_view_test import upgrade_view
from rest_framework.test import APIRequestFactory, force_authenticate

from console.tests.upgrade_planning_fixtures import (accepted_upgrade_receipt, managed_planning_response, upgrade_targets)

TARGETS = upgrade_targets("registry.internal:5000")
ACCEPTED = accepted_upgrade_receipt(TARGETS)
PREFLIGHT_FAILURE = {
    "bean": {
        "success":
        False,
        "preflight_code":
        "registry_identity_missing",
        "components": [{
            "name": "rbd-api",
            "target_image": TARGETS["rbd-api"],
            "status": "Failed",
            "message": "identity projection missing"
        }]
    },
    "list": ["rbd-api: identity projection missing"]
}


def raw_response(status, body):
    return status, json.dumps(body).encode("utf-8")


# capability_id: console.upgrade.transport-outcomes
class UpgradeTransportOutcomeTests(TestCase):
    def setUp(self):
        self.view = upgrade_view.UpgradeView()
        self.view.user = SimpleNamespace(enterprise_id="enterprise-a")
        self.request = SimpleNamespace(data=TARGETS, META={})
        self.context = ExitStack()
        self.addCleanup(self.context.close)
        self.context.enter_context(
            mock.patch.object(upgrade_view.region_api,
                              "_RegionInvokeApi__get_region_access_info",
                              return_value=("https://region.internal", "")))
        self.context.enter_context(mock.patch.object(upgrade_view.region_api, "_set_headers"))

    def post(self, raw_responses, targets=None):
        upgrade_view.upgrade_record_store.mark_status(self.view.user.enterprise_id, "dismiss")
        if targets is not None:
            self.request.data = targets
        regions = [SimpleNamespace(region_name="region-" + str(index)) for index in range(len(raw_responses))]
        submissions = iter(raw_responses)

        def request(url, method, **kwargs):
            if method == "GET":
                query = parse_qs(urlsplit(url).query)
                self.assertEqual(query["planning"], ["true"])
                self.assertEqual(json.loads(query["targets"][0]), self.request.data)
                return raw_response(200, managed_planning_response())
            self.assertEqual(method, "POST")
            return next(submissions)

        with mock.patch.object(upgrade_view.region_repo, "get_regions_by_enterprise_id", return_value=regions), \
                mock.patch.object(upgrade_view.region_api, "_request", side_effect=request) as transport:
            response = self.view.post(self.request)
        return response, transport

    def test_real_409_decode_preserves_preflight_receipt_and_continues_other_region(self):
        response, transport = self.post([raw_response(409, PREFLIGHT_FAILURE), raw_response(200, ACCEPTED)])
        data = response.data["data"]
        self.assertEqual(response.status_code, 502)
        self.assertFalse(data["success"])
        self.assertEqual(transport.call_count, 4)
        self.assertEqual(data["regions"][0]["components"], PREFLIGHT_FAILURE["bean"]["components"])
        self.assertIn("identity projection missing", data["regions"][0]["error"])
        self.assertEqual(data["regions"][0]["preflight_code"], "registry_identity_missing")
        self.assertEqual(data["regions"][0]["http_status"], 409)
        self.assertEqual(data["bean"]["region-0"]["bean"]["preflight_code"], "registry_identity_missing")
        self.assertEqual(data["bean"]["region-0"]["http_status"], 409)
        self.assertTrue(data["regions"][1]["success"])

    def test_generic_structured_preflight_does_not_require_a_code_or_preserve_unknown_fields(self):
        body = json.loads(json.dumps(PREFLIGHT_FAILURE))
        body["bean"].pop("preflight_code")
        body["bean"]["transport_metadata"] = "opaque metadata"
        body["bean"]["components"][0]["transport_metadata"] = "opaque metadata"
        response, _ = self.post([raw_response(409, body)])
        data = response.data["data"]
        self.assertEqual(response.status_code, 502)
        self.assertEqual(data["regions"][0]["components"], PREFLIGHT_FAILURE["bean"]["components"])
        self.assertEqual(data["regions"][0]["http_status"], 409)
        self.assertNotIn("transport_metadata", json.dumps(response.data))

    def test_real_502_decode_preserves_component_errors(self):
        response, _ = self.post([raw_response(502, PREFLIGHT_FAILURE)])
        self.assertEqual(response.status_code, 502)
        region = response.data["data"]["regions"][0]
        self.assertEqual(region["components"], PREFLIGHT_FAILURE["bean"]["components"])
        self.assertEqual(region["http_status"], 502)

    def test_all_upstream_400_rejections_are_classified_as_invalid_input(self):
        response, transport = self.post([raw_response(400, {"msg": "invalid upgrade targets"})] * 2,
                                        targets=dict(TARGETS, **{"rbd-api": "UPPERCASE/repo:v1"}))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], 400)
        self.assertFalse(response.data["data"]["success"])
        self.assertEqual(transport.call_count, 4)
        self.assertTrue(all(item["http_status"] == 400 for item in response.data["data"]["regions"]))

    def test_upstream_400_with_an_accepted_region_remains_partial_failure(self):
        response, transport = self.post([raw_response(200, ACCEPTED), raw_response(400, {"msg": "invalid upgrade targets"})])
        self.assertEqual(response.status_code, 502)
        self.assertEqual(transport.call_count, 4)
        self.assertTrue(response.data["data"]["regions"][0]["success"])
        self.assertEqual(response.data["data"]["regions"][1]["http_status"], 400)

    def test_any_accepted_component_prevents_all_400_input_classification(self):
        body = {"bean": {"success": False, "components": ACCEPTED["bean"]["components"]}, "list": []}
        response, _ = self.post([raw_response(400, body)])
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.data["data"]["regions"][0]["components"][0]["status"], "Accepted")

    def test_status_for_valid_target_map_larger_than_16k_is_forwarded_under_core_limit(self):
        targets = {"rbd-" + str(index): "registry.internal/" + "a" * 1900 + ":v1" for index in range(9)}
        encoded = json.dumps(targets)
        self.assertGreater(len(encoded), 16384)
        self.assertLess(len(encoded), 64 * 1024)
        statuses = [{
            "name": name,
            "target_image": image,
            "status": "Upgrading",
            "progress": 0
        } for name, image in targets.items()]
        request = SimpleNamespace(query_params={"targets": encoded})
        raw_status = raw_response(200, {"list": statuses})
        with mock.patch.object(upgrade_view.region_repo, "get_enterprise_region_by_region_name", return_value=True), \
                mock.patch.object(upgrade_view.region_api, "_request", return_value=raw_status) as raw:
            response = self.view.get(request, "region-a")
        self.assertEqual(response.status_code, 200)
        raw.assert_called_once()
        self.assertEqual(response.data["data"]["list"], statuses)
        request.query_params = {"targets": "a" * (64 * 1024 + 1)}
        with mock.patch.object(upgrade_view.region_repo, "get_enterprise_region_by_region_name", return_value=True), \
                mock.patch.object(upgrade_view.region_api, "_request") as raw:
            response = self.view.get(request, "region-a")
        self.assertEqual(response.status_code, 400)
        raw.assert_not_called()

    def test_non_upgrade_conflict_and_opaque_error_are_not_exposed_as_upgrade_receipts(self):
        for raw in (raw_response(409, {"list": ["opaque transport metadata"]}), (502, b"opaque upstream error page"),
                    raw_response(502, {"raw": "opaque transport metadata"})):
            with self.subTest(raw=raw):
                response, _ = self.post([raw])
                self.assertEqual(response.status_code, 502)
                self.assertEqual(response.data["data"]["regions"][0]["components"], [])
                self.assertNotIn("opaque", json.dumps(response.data))

    def test_invalid_image_shapes_are_rejected_before_any_region_request(self):
        for image in ("https://example.invalid/image:v1", "not a valid image", "registry/image\tv1", "repo:v1?query",
                      "repo:v1#fragment"):
            with self.subTest(image=image):
                response, transport = self.post([raw_response(200, ACCEPTED)], targets=dict(TARGETS, **{"rbd-api": image}))
                self.assertEqual(response.status_code, 400)
                transport.assert_not_called()

    def test_private_registry_port_tag_and_digest_remain_accepted(self):
        for image in ("registry.internal:5000/team/rbd-api:v6.13", "registry.internal:5000/team/rbd-api@sha256:" + "a" * 64,
                      "registry.internal:5000/team/rbd-api:v6.13@sha256:" + "b" * 64):
            with self.subTest(image=image):
                targets = dict(TARGETS, **{"rbd-api": image})
                body = accepted_upgrade_receipt(targets)
                response, transport = self.post([raw_response(200, body)], targets=targets)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(transport.call_count, 2)


class UpgradeDispatchAccessTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.view = upgrade_view.UpgradeView.as_view()
        self.user = SimpleNamespace(user_id=7, enterprise_id="enterprise-a", is_authenticated=True)
        self.region_a = SimpleNamespace(region_name="region-a", enterprise_id="enterprise-a")
        self.context = ExitStack()
        self.addCleanup(self.context.close)
        enterprises = self.context.enter_context(mock.patch("console.views.base.TenantEnterprise.objects.filter"))
        enterprises.return_value.first.return_value = SimpleNamespace(enterprise_id="enterprise-a")
        self.is_admin = self.context.enter_context(
            mock.patch("console.views.base.enterprise_user_perm_repo.is_admin", return_value=True))
        self.context.enter_context(mock.patch("console.views.base.user_services.list_roles", return_value=["admin"]))
        self.context.enter_context(mock.patch("console.views.base.perms.list_enterprise_perm_codes_by_roles", return_value=[]))
        self.regions = self.context.enter_context(
            mock.patch.object(upgrade_view.region_repo,
                              "get_regions_by_enterprise_id",
                              side_effect=lambda eid: [self.region_a] if eid == "enterprise-a" else []))
        self.membership = self.context.enter_context(
            mock.patch.object(upgrade_view.region_repo,
                              "get_enterprise_region_by_region_name",
                              side_effect=lambda eid, name: self.region_a
                              if (eid, name) == ("enterprise-a", "region-a") else None))
        self.context.enter_context(
            mock.patch.object(upgrade_view.region_api,
                              "_RegionInvokeApi__get_region_access_info",
                              return_value=("https://region.internal", "")))
        self.context.enter_context(mock.patch.object(upgrade_view.region_api, "_set_headers"))
        self.transport = self.context.enter_context(
            mock.patch.object(upgrade_view.region_api, "_request", side_effect=self.raw_region_request))
        upgrade_view.upgrade_record_store.mark_status(self.user.enterprise_id, "dismiss")

    def raw_region_request(self, url, method, **kwargs):
        if method == "GET":
            query = parse_qs(urlsplit(url).query)
            self.assertEqual(query["planning"], ["true"])
            self.assertEqual(json.loads(query["targets"][0]), TARGETS)
            return raw_response(200, managed_planning_response())
        self.assertEqual(method, "POST")
        return raw_response(200, ACCEPTED)

    def test_member_is_denied_by_real_drf_dispatch_without_mutation(self):
        self.is_admin.return_value = False
        request = self.factory.post("/console/update", TARGETS, format="json")
        force_authenticate(request, user=self.user)
        response = self.view(request)
        self.assertEqual(response.status_code, 403)
        self.is_admin.assert_called_once_with("enterprise-a", 7)
        self.regions.assert_not_called()
        self.transport.assert_not_called()

    def test_admin_dispatch_uses_current_enterprise_and_only_owned_regions(self):
        request = self.factory.post("/console/update", TARGETS, format="json")
        force_authenticate(request, user=self.user)
        response = self.view(request)
        self.assertEqual(response.status_code, 200)
        self.is_admin.assert_called_once_with("enterprise-a", 7)
        self.regions.assert_called_once_with("enterprise-a")
        self.assertEqual(self.transport.call_count, 2)
        self.assertEqual([call.args[1] for call in self.transport.call_args_list], ["GET", "POST"])
        self.assertTrue(all(call.kwargs["region"] == "region-a" for call in self.transport.call_args_list))
        self.assertEqual([item["region_name"] for item in response.data["data"]["regions"]], ["region-a"])

    def test_admin_cannot_read_other_enterprise_status_through_dispatch(self):
        request = self.factory.get("/console/update/regions/region-b/status")
        force_authenticate(request, user=self.user)
        response = self.view(request, region_name="region-b")
        self.assertEqual(response.status_code, 404)
        self.membership.assert_called_once_with("enterprise-a", "region-b")
        self.transport.assert_not_called()
