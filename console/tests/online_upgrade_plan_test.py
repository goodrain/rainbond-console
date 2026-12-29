# -*- coding: utf-8 -*-
import json
from contextlib import ExitStack
from types import SimpleNamespace
from unittest import TestCase, mock
from urllib.parse import parse_qs, urlsplit

from console.tests.upgrade_view_test import upgrade_view

REQUIRED = ("rbd-api", "rbd-worker", "rbd-chaos")
TARGETS = {name: "registry.internal/" + name + ":v6.13" for name in REQUIRED + ("rbd-app-ui", )}


def inventory(ui=True):
    rows = [{"name": name, "cr_present": True, "workload_present": True, "ready": True} for name in REQUIRED]
    rows.append({"name": "rbd-app-ui", "cr_present": ui, "workload_present": ui, "ready": ui})
    return {"bean": {"target_planning": {"protocol_version": 1, "namespace": "rbd-system", "components": rows}}, "list": []}


# capability_id: console.upgrade.region-target-planning
class OnlineUpgradePlanningTests(TestCase):
    def setUp(self):
        self.client = upgrade_view.region_api
        self.view = upgrade_view.UpgradeView()
        self.view.user = SimpleNamespace(enterprise_id="enterprise-a")
        self.targets = dict(TARGETS)
        self.request = SimpleNamespace(data=self.targets, META={})
        self.context = ExitStack()
        self.addCleanup(self.context.close)
        self.context.enter_context(
            mock.patch.object(self.client,
                              "_RegionInvokeApi__get_region_access_info",
                              return_value=("https://region.internal", "")))
        self.context.enter_context(mock.patch.object(self.client, "_set_headers"))
        self.events = []
        self.sent_targets = []

    def post(self, observations, post_override=None, preview=False):
        upgrade_view.upgrade_record_store.mark_status(self.view.user.enterprise_id, "dismiss")
        regions = [SimpleNamespace(region_name=name) for name in observations]

        def raw(url, method, **kwargs):
            region = kwargs["region"]
            self.events.append((method, region))
            if method == "GET":
                query = parse_qs(urlsplit(url).query)
                self.assertEqual(query["planning"], ["true"])
                self.assertEqual(json.loads(query["targets"][0]), self.request.data)
                observed = observations[region]
                if isinstance(observed, Exception):
                    raise observed
                status, body = observed if isinstance(observed, tuple) else (200, observed)
            else:
                actual = json.loads(kwargs["body"])
                self.sent_targets.append((region, dict(actual)))
                body = {
                    "bean": {
                        "success":
                        True,
                        "components": [{
                            "name": name,
                            "target_image": image,
                            "status": "Accepted"
                        } for name, image in actual.items()]
                    },
                    "list": []
                }
                status = 200
                if post_override is not None:
                    status, body = post_override
            return status, json.dumps(body).encode("utf-8")

        with mock.patch.object(upgrade_view.region_repo, "get_regions_by_enterprise_id", return_value=regions), \
                mock.patch.object(self.client, "_request", side_effect=raw):
            if preview:
                request = SimpleNamespace(query_params={"planning": "true", "targets": json.dumps(self.request.data)})
                return self.view.get(request)
            return self.view.post(self.request)

    def assert_preflight_failure(self, observations, code=None):
        response = self.post(observations)
        data = response.data["data"]
        self.assertEqual(response.status_code, 409)
        self.assertFalse(data["success"])
        self.assertEqual(data["plan_version"], 1)
        self.assertEqual(data["expected_regions"], list(observations))
        self.assertEqual(self.events, [("GET", name) for name in observations])
        self.assertEqual(len(data["regions"]), len(observations))
        self.assertTrue(
            all(not row["success"] and row["phase"] == "preflight" and row["preflight_code"] for row in data["regions"]))
        if code:
            self.assertEqual(data["regions"][0]["preflight_code"], code)
        self.assertEqual(self.targets, TARGETS)
        return data

    def test_per_region_ui_plans_observe_all_before_writes_without_mutating_input(self):
        response = self.post({"region-a": inventory(), "region-b": inventory(False)})
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertEqual(data["plan_version"], 1)
        self.assertEqual(data["expected_regions"], ["region-a", "region-b"])
        self.assertEqual(self.events, [("GET", "region-a"), ("GET", "region-b"), ("POST", "region-a"), ("POST", "region-b")])
        self.assertEqual(data["regions"][0]["namespace"], "rbd-system")
        self.assertEqual(data["regions"][0]["targets"], TARGETS)
        self.assertEqual(data["regions"][0]["omitted_components"], [])
        self.assertEqual(data["regions"][1]["targets"], {name: TARGETS[name] for name in REQUIRED})
        self.assertEqual(data["regions"][1]["omitted_components"], [{"name": "rbd-app-ui", "reason": "not_managed_in_region"}])
        self.assertEqual(len(data["regions"][1]["components"]), 3)
        self.assertEqual(self.targets, TARGETS)

    def test_read_only_preview_uses_same_plan_and_post_reobserves_authoritatively(self):
        preview = self.post({"region-a": inventory(False)}, preview=True)
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(self.events, [("GET", "region-a")])
        plan = preview.data["data"]["regions"][0]
        self.assertEqual(plan["namespace"], "rbd-system")
        self.assertEqual(plan["targets"], {name: TARGETS[name] for name in REQUIRED})
        self.assertFalse(plan.get("components"))
        self.events.clear()
        submitted = self.post({"region-a": inventory()})
        self.assertEqual(submitted.status_code, 200)
        self.assertEqual(submitted.data["data"]["regions"][0]["targets"], TARGETS)
        self.assertEqual(self.events, [("GET", "region-a"), ("POST", "region-a")])

    def test_preview_rejects_invalid_input_or_unsupported_region_before_writes(self):
        for query in ({}, {
                "planning": "false",
                "targets": json.dumps(TARGETS)
        }, {
                "planning": "true",
                "targets": "{}"
        }, {
                "planning": "true",
                "targets": "null"
        }):
            with mock.patch.object(self.client, "_request") as raw:
                response = self.view.get(SimpleNamespace(query_params=query))
            self.assertEqual(response.status_code, 400)
            raw.assert_not_called()
        response = self.post({"region-a": {"list": []}, "region-b": inventory()}, preview=True)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.events, [("GET", "region-a"), ("GET", "region-b")])

    def test_every_planning_400_remains_input_error_without_writes(self):
        response = self.post({"region-a": (400, {"msg": "invalid upgrade targets"})})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["data"]["success"])
        self.assertEqual(self.events, [("GET", "region-a")])

    def test_ui_partial_presence_unready_or_contradictory_ready_blocks_every_post(self):
        for cr, workload, ready in ((True, False, False), (False, True, False), (True, True, False), (False, False, True)):
            self.events.clear()
            body = inventory()
            body["bean"]["target_planning"]["components"][-1].update(cr_present=cr, workload_present=workload, ready=ready)
            self.assert_preflight_failure({"region-a": body, "region-b": inventory()})

    def test_legacy_or_unknown_protocol_fails_before_writes(self):
        future = inventory()
        future["bean"]["target_planning"]["protocol_version"] = 2
        for body in ({"list": []}, {"bean": {}}, None, future):
            self.events.clear()
            self.assert_preflight_failure({"region-a": body, "region-b": inventory()}, "UPGRADE_PLANNING_UNSUPPORTED")

    def test_read_denied_transport_and_server_error_are_not_absence_and_still_read_all(self):
        for observed in ((403, {"msg": "forbidden"}), (502, {"msg": "unavailable"}), RuntimeError("opaque metadata")):
            self.events.clear()
            data = self.assert_preflight_failure({
                "region-a": observed,
                "region-b": inventory()
            }, "UPGRADE_PLANNING_READ_FAILED")
            self.assertEqual(data["regions"][0]["omitted_components"], [])
            self.assertNotIn("opaque", json.dumps(data))

    def test_required_anchor_missing_absent_or_unready_blocks_all_writes(self):
        for mode in ("row_missing", "both_absent", "cr_absent", "workload_absent", "unready"):
            self.events.clear()
            body = inventory()
            rows = body["bean"]["target_planning"]["components"]
            if mode == "row_missing":
                rows.pop(0)
            else:
                rows[0].update(cr_present=mode in ("workload_absent", "unready"),
                               workload_present=mode in ("cr_absent", "unready"),
                               ready=False)
            self.assert_preflight_failure({"region-a": body, "region-b": inventory()})

    def test_malformed_flags_duplicates_and_unknown_shape_fail_closed(self):
        changes = (lambda p: p.update(protocol_version=True), lambda p: p.update(namespace=" "),
                   lambda p: p["components"][0].update(cr_present=1), lambda p: p["components"][0].update(ready="true"),
                   lambda p: p["components"][0].update(workload_present="false"),
                   lambda p: p["components"].append(dict(p["components"][0])),
                   lambda p: p["components"].append({
                       "name": "unknown",
                       "cr_present": True,
                       "workload_present": True,
                       "ready": True
                   }), lambda p: p["components"][0].pop("ready"))
        for change in changes:
            self.events.clear()
            body = inventory()
            change(body["bean"]["target_planning"])
            self.assert_preflight_failure({"region-a": body, "region-b": inventory()})

    def test_invalid_namespace_and_authorized_region_scope_cannot_enable_writes(self):
        for namespace in ("UpperCase", "bad namespace", "bad_underscore", "a" * 64, "-invalid", "invalid-"):
            self.events.clear()
            body = inventory()
            body["bean"]["target_planning"]["namespace"] = namespace
            self.assert_preflight_failure({"region-a": body})
        for name in ("", "bad/region", "white space", None):
            self.events.clear()
            response = self.post({name: inventory(), "region-a": inventory()})
            self.assertEqual(response.status_code, 409)
            self.assertEqual(self.events, [("GET", "region-a")])
        self.events.clear()
        response = self.post({})
        self.assertEqual(response.status_code, 409)
        self.assertFalse(response.data["data"]["success"])
        self.assertEqual(self.events, [])

    def test_unsupported_online_roles_are_rejected_before_reads_or_writes(self):
        for role in ("rainbond-operator", "unmanaged-component"):
            self.request.data = dict(TARGETS, **{role: "registry.internal/role:v6.13"})
            response = self.post({"region-a": inventory()})
            self.assertEqual(response.status_code, 400)
            self.assertEqual(self.events, [])
            response = self.post({"region-a": inventory()}, preview=True)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(self.events, [])

    def test_inventory_roles_match_fixed_anchors_and_requested_mq_exactly(self):
        for role in ("rainbond-operator", "rbd-mq"):
            self.events.clear()
            body = inventory()
            body["bean"]["target_planning"]["components"].append({
                "name": role,
                "cr_present": True,
                "workload_present": True,
                "ready": True
            })
            self.assert_preflight_failure({"region-a": body})
        self.events.clear()
        self.request.data = dict(TARGETS, **{"rbd-mq": "registry.internal/rbd-mq:v6.13"})
        body = inventory()
        body["bean"]["target_planning"]["components"].append({
            "name": "rbd-mq",
            "cr_present": True,
            "workload_present": True,
            "ready": True
        })
        response = self.post({"region-a": body})
        self.assertEqual(response.status_code, 200)
        self.assertIn("rbd-mq", response.data["data"]["regions"][0]["targets"])

    def test_requested_extra_component_requires_management_metadata(self):
        self.request.data = dict(TARGETS, **{"rbd-mq": "registry.internal/rbd-mq:v6.13"})
        response = self.post({"region-a": inventory()})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.events, [("GET", "region-a")])
        self.assertEqual(response.data["data"]["regions"][0]["preflight_code"], "UPGRADE_COMPONENT_NOT_MANAGED")

    def test_null_or_empty_requests_are_rejected_before_observation(self):
        for value in (None, {}, []):
            self.events.clear()
            self.request.data = value
            response = self.post({"region-a": inventory()})
            self.assertEqual(response.status_code, 400)
            self.assertEqual(self.events, [])
            self.assertEqual(self.request.data, value)

    def test_nonempty_role_subsets_preserve_original_targets_in_preview_and_actual_post(self):
        for role in ("rbd-api", "rbd-worker", "rbd-chaos", "rbd-app-ui", "rbd-mq"):
            with self.subTest(role=role):
                self.events.clear()
                self.sent_targets.clear()
                original = {role: "registry.internal/" + role + ":v6.13"}
                self.request.data = dict(original)
                observed = inventory()
                if role == "rbd-mq":
                    observed["bean"]["target_planning"]["components"].append({
                        "name": role,
                        "cr_present": True,
                        "workload_present": True,
                        "ready": True
                    })
                preview = self.post({"region-a": observed}, preview=True)
                self.assertEqual(preview.status_code, 200)
                self.assertEqual(preview.data["data"]["regions"][0]["targets"], original)
                self.assertEqual(self.sent_targets, [])
                submitted = self.post({"region-a": observed})
                self.assertEqual(submitted.status_code, 200)
                self.assertEqual(submitted.data["data"]["regions"][0]["targets"], original)
                self.assertEqual(self.sent_targets, [("region-a", original)])
                self.assertEqual(self.request.data, original)

    def test_unrequested_roles_readiness_does_not_expand_or_block_api_only_request(self):
        original = {"rbd-api": TARGETS["rbd-api"]}
        self.request.data = dict(original)
        observed = inventory()
        for row in observed["bean"]["target_planning"]["components"]:
            if row["name"] != "rbd-api":
                row.update(cr_present=False, workload_present=False, ready=False)
        response = self.post({"region-a": observed})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.sent_targets, [("region-a", original)])
        self.assertEqual(response.data["data"]["regions"][0]["omitted_components"], [])
        self.assertEqual(self.request.data, original)

    def test_ui_only_double_absence_yields_no_applicable_targets_and_blocks_all_posts(self):
        original = {"rbd-app-ui": TARGETS["rbd-app-ui"]}
        self.request.data = dict(original)
        for preview in (False, True):
            self.events.clear()
            response = self.post({"region-a": inventory(False), "region-b": inventory()}, preview=preview)
            self.assertEqual(response.status_code, 409)
            data = response.data["data"]
            self.assertFalse(data["success"])
            self.assertEqual(data["regions"][0]["preflight_code"], "NO_APPLICABLE_TARGETS")
            self.assertEqual(self.events, [("GET", "region-a"), ("GET", "region-b")])
            self.assertEqual(self.sent_targets, [])
            self.assertEqual(self.request.data, original)

    def test_client_omitted_ui_still_requires_supported_planning_protocol(self):
        self.request.data = {name: TARGETS[name] for name in REQUIRED}
        response = self.post({"region-a": {"list": []}})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.events, [("GET", "region-a")])
        self.assertNotIn("rbd-app-ui", self.request.data)

    def test_actual_receipt_must_match_targets_after_optional_omission(self):
        forged = {
            "bean": {
                "success": True,
                "components": [{
                    "name": name,
                    "target_image": image,
                    "status": "Accepted"
                } for name, image in TARGETS.items()]
            },
            "list": []
        }
        response = self.post({"region-a": inventory(False)}, post_override=(200, forged))
        self.assertEqual(response.status_code, 502)
        self.assertFalse(response.data["data"]["success"])
        self.assertNotIn("rbd-app-ui", response.data["data"]["regions"][0]["targets"])

    def test_combined_planning_and_target_query_and_poll_metadata_forwarding(self):
        payload = inventory(False)
        payload["list"] = [{"name": name, "target_image": image, "status": "Upgrading"} for name, image in TARGETS.items()]
        with mock.patch.object(self.client, "_request", return_value=(200, json.dumps(payload).encode())) as raw:
            self.client.list_upgrade_status("region-a", targets=TARGETS, planning=True)
        query = parse_qs(urlsplit(raw.call_args.args[0]).query)
        self.assertEqual(query["planning"], ["true"])
        self.assertEqual(json.loads(query["targets"][0]), TARGETS)
        request = SimpleNamespace(query_params={"targets": json.dumps(TARGETS)})
        with mock.patch.object(upgrade_view.region_repo, "get_enterprise_region_by_region_name", return_value=True), \
                mock.patch.object(self.client, "_request", return_value=(200, json.dumps(payload).encode())) as raw:
            response = self.view.get(request, "region-a")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["target_planning"], payload["bean"]["target_planning"])
        self.assertEqual(parse_qs(urlsplit(raw.call_args.args[0]).query)["planning"], ["true"])
