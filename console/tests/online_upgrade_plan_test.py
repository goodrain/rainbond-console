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

    def _run_retry_scenario(
        self,
        retry_read_fn,
        retry_regions=None,
        retry_version="6.13.3",
        mutate_record_before_retry=None,
        mutate_record_during_plan=None,
        retry_record_id=None,
        confirmed_retry_regions=None,
        retry_batch_id=None,
    ):
        import os
        import tempfile
        import uuid
        from console.services.online_upgrade_record import UpgradeRecordStore
        from console.tests.upgrade_planning_fixtures import accepted_upgrade_receipt, managed_planning_response

        targets = dict(TARGETS)
        submitted = []
        isolated_eid = "retry-scope-" + uuid.uuid4().hex[:10]
        orig_user = self.view.user
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"PLATFORM_UPGRADE_RECORD_DIR": tmp, "DB_TYPE": "mysql"}):
            store = UpgradeRecordStore()
            store._db_table_usable = mock.Mock(return_value=False)
            store._load_db_record = mock.Mock(return_value=None)
            self.view.user = SimpleNamespace(enterprise_id=isolated_eid)
            try:
                with mock.patch.object(upgrade_view, "upgrade_record_store", store), \
                        mock.patch.object(upgrade_view.region_repo, "get_regions_by_enterprise_id") as get_regions, \
                        mock.patch.object(upgrade_view.region_api, "list_upgrade_status") as list_status, \
                        mock.patch.object(upgrade_view.region_api, "upgrade_region") as upgrade_region:
                    get_regions.return_value = [SimpleNamespace(region_name=n) for n in ("A", "B")]

                    def first_read(region_name, targets=None, planning=False):
                        resp = managed_planning_response()
                        resp["bean"]["preflight"] = {"status": "pass", "ready": True, "checks": []}
                        resp["list"] = [
                            {
                                "name": n,
                                "current_image": img.replace(":v6.13", ":v6.12"),
                                "target_image": img,
                                "status": "Failed",
                            }
                            for n, img in targets.items()
                        ]
                        return resp

                    def first_upgrade(region_name, target_map, **kwargs):
                        submitted.append(region_name)
                        if region_name == "B":
                            raise TimeoutError("response lost after submission")
                        receipt = accepted_upgrade_receipt(target_map)
                        if region_name == "A":
                            receipt["bean"]["upgrade_id"] = "a-old"
                        return receipt

                    list_status.side_effect = first_read
                    upgrade_region.side_effect = first_upgrade
                    req1 = SimpleNamespace(
                        data=dict(targets),
                        META={"HTTP_X_UPGRADE_VERSION": "6.13.3"},
                        query_params={},
                    )
                    first_res = self.view.post(req1)
                    self.assertEqual(first_res.status_code, 502)
                    self.assertEqual(submitted, ["A", "B"])
                    initial_rec = store.load_latest(isolated_eid)
                    initial_snapshot = dict(initial_rec["pre_upgrade_snapshot"]["regions"])
                    initial_batch_id = initial_rec["submission"]["batch_id"]

                    if mutate_record_before_retry is not None:
                        mutate_record_before_retry(store, isolated_eid)

                    submitted.clear()
                    get_regions.return_value = [
                        SimpleNamespace(region_name=n) for n in (retry_regions or ("A", "B"))
                    ]

                    def retry_read_wrapper(region_name, targets=None, planning=False):
                        result = retry_read_fn(region_name, targets=targets, planning=planning)
                        if mutate_record_during_plan is not None:
                            mutate_record_during_plan(store, isolated_eid, region_name)
                        return result

                    def retry_upgrade(region_name, target_map, **kwargs):
                        submitted.append(region_name)
                        return accepted_upgrade_receipt(target_map)

                    list_status.side_effect = retry_read_wrapper
                    upgrade_region.side_effect = retry_upgrade
                    meta = {
                        "HTTP_X_UPGRADE_VERSION": retry_version,
                        "HTTP_X_UPGRADE_RETRY_FAILED": "true",
                    }
                    if retry_record_id == "CURRENT":
                        meta["HTTP_X_UPGRADE_RECORD_ID"] = initial_rec["record_id"]
                    elif isinstance(retry_record_id, str) and retry_record_id:
                        meta["HTTP_X_UPGRADE_RECORD_ID"] = retry_record_id
                    if retry_batch_id == "CURRENT":
                        meta["HTTP_X_UPGRADE_BATCH_ID"] = initial_batch_id
                    elif isinstance(retry_batch_id, str) and retry_batch_id:
                        meta["HTTP_X_UPGRADE_BATCH_ID"] = retry_batch_id
                    if confirmed_retry_regions is not None:
                        meta["HTTP_X_UPGRADE_RETRY_REGIONS"] = confirmed_retry_regions
                    req2 = SimpleNamespace(
                        data=dict(targets),
                        META=meta,
                        query_params={"retry_failed_only": "true"},
                    )
                    retry_res = self.view.post(req2)
                    latest = store.load_latest(isolated_eid)
                    return retry_res, list(submitted), latest, initial_snapshot
            finally:
                self.view.user = orig_user

    # capability_id: console.upgrade.retry-failed-view-scope
    def test_retry_failed_only_view_never_resubmits_completed_upgrading_unknown_or_new_cluster(self):
        import os
        import tempfile
        import uuid
        from console.services.online_upgrade_record import UpgradeRecordStore
        from console.tests.upgrade_planning_fixtures import accepted_upgrade_receipt, managed_planning_response

        def make_resp(comp_status, targets_map, current_matches=False):
            resp = managed_planning_response()
            resp["bean"]["preflight"] = {"status": "pass", "ready": True, "checks": []}
            resp["list"] = [
                {
                    "name": n,
                    "current_image": img if current_matches else img.replace(":v6.13", ":v6.12"),
                    "target_image": img,
                    "status": comp_status,
                }
                for n, img in targets_map.items()
            ]
            return resp

        # 1. A first read times out then recovers Completed -> only B submitted (confirmed protocol with batch_id).
        reads_a = [0]

        def timeout_once_a(rname, targets=None, planning=False):
            if rname == "A":
                reads_a[0] += 1
                if reads_a[0] == 1:
                    raise TimeoutError("transient timeout")
                return make_resp("Completed", targets, current_matches=True)
            return make_resp("Failed", targets)

        res1, calls1, latest1, snap1 = self._run_retry_scenario(
            timeout_once_a,
            retry_record_id="CURRENT",
            confirmed_retry_regions="B",
            retry_batch_id="CURRENT",
        )
        self.assertEqual(res1.status_code, 200)
        self.assertEqual(calls1, ["B"])
        self.assertEqual(reads_a[0], 2)
        self.assertEqual(latest1["pre_upgrade_snapshot"]["regions"], snap1)

        # 1b. Pre-batch request (omitting batch_id) and legacy request (omitting all confirmation headers)
        #     MUST both fail closed (409 RETRY_FAILED_BATCH_REQUIRED) with ZERO submits!
        res1b, calls1b, _, _ = self._run_retry_scenario(
            lambda rname, targets=None, planning=False: make_resp(
                "Completed" if rname == "A" else "Failed", targets, current_matches=(rname == "A")
            ),
            retry_record_id="CURRENT",
            confirmed_retry_regions="B",
            retry_batch_id=None,
        )
        self.assertEqual(res1b.status_code, 409)
        self.assertEqual(res1b.data["data"]["bean"]["preflight_code"], "RETRY_FAILED_BATCH_REQUIRED")
        self.assertEqual(calls1b, [])

        res1c, calls1c, _, _ = self._run_retry_scenario(
            lambda rname, targets=None, planning=False: make_resp(
                "Completed" if rname == "A" else "Failed", targets, current_matches=(rname == "A")
            ),
            retry_record_id=None,
            confirmed_retry_regions=None,
            retry_batch_id=None,
        )
        self.assertEqual(res1c.status_code, 409)
        self.assertEqual(res1c.data["data"]["bean"]["preflight_code"], "RETRY_FAILED_BATCH_REQUIRED")
        self.assertEqual(calls1c, [])

        # 2. Lost submit reply on B + empty component status list -> 409 safe abort, nobody submitted.
        def empty_b(rname, targets=None, planning=False):
            if rname == "A":
                return make_resp("Completed", targets, current_matches=True)
            resp = managed_planning_response()
            resp["bean"]["preflight"] = {"status": "pass", "ready": True, "checks": []}
            resp["list"] = []
            return resp

        res2, calls2, latest2, snap2 = self._run_retry_scenario(
            empty_b,
            retry_record_id="CURRENT",
            confirmed_retry_regions="B",
            retry_batch_id="CURRENT",
        )
        self.assertEqual(res2.status_code, 409)
        self.assertEqual(res2.data["data"]["bean"]["preflight_code"], "RETRY_FAILED_REGION_STATUS_UNKNOWN")
        self.assertEqual(calls2, [])
        self.assertEqual(latest2["pre_upgrade_snapshot"]["regions"], snap2)

        # 3. Lost submit reply on B + active watchdog without recorded id + Failed list -> 409, nobody submitted.
        def live_watchdog_b(rname, targets=None, planning=False):
            if rname == "A":
                return make_resp("Completed", targets, current_matches=True)
            resp = make_resp("Failed", targets)
            resp["bean"]["supervisor_state"] = {"phase": "RollingOut", "upgrade_id": "b-active"}
            return resp

        res3a, calls3a, _, _ = self._run_retry_scenario(
            live_watchdog_b,
            retry_record_id="CURRENT",
            confirmed_retry_regions="B",
            retry_batch_id="CURRENT",
        )
        self.assertEqual(res3a.status_code, 409)
        self.assertEqual(res3a.data["data"]["bean"]["preflight_code"], "NO_FAILED_REGIONS_TO_RETRY")
        self.assertEqual(calls3a, [])

        # 4. B has mixed Upgrading + Failed components -> 409, nobody submitted.
        def mixed_b(rname, targets=None, planning=False):
            if rname == "A":
                return make_resp("Completed", targets, current_matches=True)
            resp = make_resp("Failed", targets)
            resp["list"][0]["status"] = "Upgrading"
            return resp

        res3b, calls3b, _, _ = self._run_retry_scenario(
            mixed_b,
            retry_record_id="CURRENT",
            confirmed_retry_regions="B",
            retry_batch_id="CURRENT",
        )
        self.assertEqual(res3b.status_code, 409)
        self.assertEqual(res3b.data["data"]["bean"]["preflight_code"], "NO_FAILED_REGIONS_TO_RETRY")
        self.assertEqual(calls3b, [])

        # 5. A returns different active upgrade_id + Failed list -> 409 task conflict, NEVER submits A!
        def conflict_a(rname, targets=None, planning=False):
            resp = make_resp("Failed", targets)
            if rname == "A":
                resp["bean"]["supervisor_state"] = {"phase": "RollingOut", "upgrade_id": "a-new"}
            return resp

        res3c, calls3c, _, _ = self._run_retry_scenario(
            conflict_a,
            retry_record_id="CURRENT",
            confirmed_retry_regions="B",
            retry_batch_id="CURRENT",
        )
        self.assertEqual(res3c.status_code, 409)
        self.assertEqual(res3c.data["data"]["bean"]["preflight_code"], "RETRY_FAILED_TASK_CONFLICT")
        self.assertEqual(calls3c, [])

        # 6. Modal confirmed only B, then A also failed before OK -> 409 scope changed, ZERO submits, snapshot intact.
        def both_failed_now(rname, targets=None, planning=False):
            return make_resp("Failed", targets)

        res_scope, calls_scope, latest_scope, snap_scope = self._run_retry_scenario(
            both_failed_now,
            retry_record_id="CURRENT",
            confirmed_retry_regions="B",
            retry_batch_id="CURRENT",
        )
        self.assertEqual(res_scope.status_code, 409)
        self.assertEqual(calls_scope, [])
        self.assertEqual(latest_scope["pre_upgrade_snapshot"]["regions"], snap_scope)

        # 7. Modal had task 1 record_id (v6.13.3), but active task changed to new record_id (same version) -> 409, ZERO submits.
        def normal_read(rname, targets=None, planning=False):
            return make_resp("Completed" if rname == "A" else "Failed", targets, current_matches=(rname == "A"))

        res_stale_id, calls_stale_id, latest_stale_id, snap_stale_id = self._run_retry_scenario(
            normal_read,
            retry_record_id="old-record-same-version",
            confirmed_retry_regions="B",
            retry_batch_id="CURRENT",
        )
        self.assertEqual(res_stale_id.status_code, 409)
        self.assertEqual(calls_stale_id, [])
        self.assertEqual(latest_stale_id["pre_upgrade_snapshot"]["regions"], snap_stale_id)

        # 8. A still Upgrading + newly added cluster C -> only B submitted, C excluded, rollback history kept.
        def upgrading_a(rname, targets=None, planning=False):
            if rname == "A":
                return make_resp("Upgrading", targets)
            return make_resp("Failed", targets)

        def add_rollback_history(store, eid):
            rec = store.load_latest(eid)
            store.start_rollback_execution(
                enterprise_id=eid,
                record_id=rec["record_id"],
                rollback_regions=["B"],
                rollback_targets_by_region={"B": rec["pre_upgrade_snapshot"]["regions"]["B"]},
                rollback_results=[{"region_name": "B", "targets": {}, "success": False, "error": "rb err"}],
                success=False,
                message="initial rollback failed",
            )

        res3, calls3, latest3, snap3 = self._run_retry_scenario(
            upgrading_a,
            retry_regions=("A", "B", "C"),
            mutate_record_before_retry=add_rollback_history,
            retry_record_id="CURRENT",
            confirmed_retry_regions="B",
            retry_batch_id="CURRENT",
        )
        self.assertEqual(res3.status_code, 200)
        self.assertEqual(calls3, ["B"])
        self.assertEqual(latest3["expected_regions"], ["A", "B"])
        self.assertEqual(latest3["pre_upgrade_snapshot"]["regions"], snap3)
        self.assertEqual(len(latest3.get("rollback_history", [])), 1)
        self.assertEqual(latest3["rollback_history"][0]["message"], "initial rollback failed")

        # 9. Concurrent task completion during planning -> claim_submission rejects with 409 and submits nothing.
        mutated = [False]

        def mutate_to_completed(store, eid, rname):
            if rname == "B" and not mutated[0]:
                mutated[0] = True
                rec = store.load_latest(eid)
                store.mark_status(eid, "complete", record_id=rec["record_id"])

        res4, calls4, _, _ = self._run_retry_scenario(
            normal_read,
            mutate_record_during_plan=mutate_to_completed,
            retry_record_id="CURRENT",
            confirmed_retry_regions="B",
            retry_batch_id="CURRENT",
        )
        self.assertEqual(res4.status_code, 409)
        self.assertEqual(calls4, [])

        # 10. B recovered to Completed before planning finishes -> 409 NO_FAILED_REGIONS_TO_RETRY, ZERO submits.
        def both_completed(rname, targets=None, planning=False):
            return make_resp("Completed", targets, current_matches=True)

        res5, calls5, _, _ = self._run_retry_scenario(
            both_completed,
            retry_record_id="CURRENT",
            confirmed_retry_regions="B",
            retry_batch_id="CURRENT",
        )
        self.assertEqual(res5.status_code, 409)
        self.assertEqual(res5.data["data"]["bean"]["preflight_code"], "NO_FAILED_REGIONS_TO_RETRY")
        self.assertEqual(calls5, [])

        # 11. Two-admin stale modal test: same record_id, round 1 -> Admin 1 retries B -> B rolls back (round 2) ->
        #     Admin 2's stale modal (round 1 batch_id) MUST be rejected with 409 and ZERO submits;
        #     after refreshing to round 2 batch_id, re-confirming succeeds and retries only B!
        eid = "retry-two-admins-" + uuid.uuid4().hex[:10]
        orig_user = self.view.user
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"PLATFORM_UPGRADE_RECORD_DIR": tmp, "DB_TYPE": "mysql"}):
            store = UpgradeRecordStore()
            store._db_table_usable = mock.Mock(return_value=False)
            store._load_db_record = mock.Mock(return_value=None)
            self.view.user = SimpleNamespace(enterprise_id=eid)
            try:
                with mock.patch.object(upgrade_view, "upgrade_record_store", store), \
                        mock.patch.object(upgrade_view.region_repo, "get_regions_by_enterprise_id") as get_regions, \
                        mock.patch.object(upgrade_view.region_api, "list_upgrade_status") as list_status, \
                        mock.patch.object(upgrade_view.region_api, "upgrade_region") as upgrade_region:
                    get_regions.return_value = [SimpleNamespace(region_name=n) for n in ("A", "B")]
                    sends = []
                    live = {}
                    attempts = {"A": 0, "B": 0}

                    def two_admin_read(rname, targets=None, planning=False):
                        done = rname in live and live[rname]["phase"] == "Completed"
                        resp = make_resp("Completed" if done else "Failed", targets, current_matches=done)
                        if rname in live:
                            resp["bean"]["supervisor_state"] = dict(live[rname])
                        return resp

                    def two_admin_submit(rname, images, **kwargs):
                        sends.append(rname)
                        attempts[rname] += 1
                        receipt = accepted_upgrade_receipt(images)
                        receipt["bean"]["upgrade_id"] = rname + str(attempts[rname])
                        receipt["bean"]["watchdog_status"] = "launched"
                        return receipt

                    def mark_phase(rname, phase):
                        live[rname] = {
                            "phase": phase,
                            "upgrade_id": rname + str(attempts[rname]),
                            "target_version": "6.13.3",
                            "old_version_available": phase == "RolledBack",
                        }
                        store.sync_supervisor_observation(eid, rname, live[rname])

                    list_status.side_effect = two_admin_read
                    upgrade_region.side_effect = two_admin_submit
                    init_res = self.view.post(SimpleNamespace(
                        data=dict(TARGETS), META={"HTTP_X_UPGRADE_VERSION": "6.13.3"}, query_params={}
                    ))
                    self.assertEqual(init_res.status_code, 200)
                    mark_phase("A", "Completed")
                    mark_phase("B", "RolledBack")
                    round1 = store.load_latest(eid)
                    self.assertEqual(round1["status"], "partial_failed")
                    round1_snap = dict(round1["pre_upgrade_snapshot"]["regions"])

                    def make_dialog_req(rec):
                        return SimpleNamespace(
                            data=dict(TARGETS),
                            META={
                                "HTTP_X_UPGRADE_VERSION": "6.13.3",
                                "HTTP_X_UPGRADE_RETRY_FAILED": "true",
                                "HTTP_X_UPGRADE_RECORD_ID": rec["record_id"],
                                "HTTP_X_UPGRADE_BATCH_ID": rec["submission"]["batch_id"],
                                "HTTP_X_UPGRADE_RETRY_REGIONS": "B",
                            },
                            query_params={"retry_failed_only": "true"},
                        )

                    admin1_req = make_dialog_req(round1)
                    admin2_stale_req = make_dialog_req(round1)
                    sends.clear()
                    r1_res = self.view.post(admin1_req)
                    self.assertEqual(r1_res.status_code, 200)
                    self.assertEqual(sends, ["B"])

                    # Round 2 rolls back on B -> record_id unchanged, batch_id changed.
                    mark_phase("B", "RolledBack")
                    round2 = store.load_latest(eid)
                    self.assertEqual(round2["record_id"], round1["record_id"])
                    self.assertNotEqual(round2["submission"]["batch_id"], round1["submission"]["batch_id"])

                    # Admin 2 submits stale round 1 dialog -> 409 RETRY_FAILED_BATCH_MISMATCH, ZERO submits!
                    sends.clear()
                    stale_res = self.view.post(admin2_stale_req)
                    self.assertEqual(stale_res.status_code, 409)
                    self.assertEqual(stale_res.data["data"]["bean"]["preflight_code"], "RETRY_FAILED_BATCH_MISMATCH")
                    self.assertEqual(sends, [])

                    # Legacy page omitting record_id/batch_id/retry_regions on round 2 RolledBack -> 409, ZERO submits!
                    sends.clear()
                    legacy_stale_req = SimpleNamespace(
                        data=dict(TARGETS),
                        META={"HTTP_X_UPGRADE_VERSION": "6.13.3", "HTTP_X_UPGRADE_RETRY_FAILED": "true"},
                        query_params={"retry_failed_only": "true"},
                    )
                    legacy_res = self.view.post(legacy_stale_req)
                    self.assertEqual(legacy_res.status_code, 409)
                    self.assertEqual(legacy_res.data["data"]["bean"]["preflight_code"], "RETRY_FAILED_BATCH_REQUIRED")
                    self.assertEqual(sends, [])

                    # After refreshing to round 2 and re-confirming -> 200, retries only B, snapshot intact!
                    sends.clear()
                    fresh_res = self.view.post(make_dialog_req(round2))
                    self.assertEqual(fresh_res.status_code, 200)
                    self.assertEqual(sends, ["B"])
                    self.assertEqual(store.load_latest(eid)["pre_upgrade_snapshot"]["regions"], round1_snap)
            finally:
                self.view.user = orig_user
