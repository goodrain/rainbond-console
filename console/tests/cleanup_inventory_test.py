import json
import hashlib
import hmac
import unittest

from console.services.cleanup_inventory import (template_resource, verify_source_request, version_resources,
                                                deployment_resource, failed_scope_label,
                                                reference_inventory_complete)


class CleanupInventoryProjectionTests(unittest.TestCase):
    def test_platform_plugin_non_workloads_do_not_invalidate_template_images(self):
        for api, kind in (("rainbond.io/v1alpha1", "RBDPlugin"),
                          ("aquasecurity.github.io/v1alpha1", "ClusterComplianceReport"),
                          ("admissionregistration.k8s.io/v1", "MutatingWebhookConfiguration")):
            row = {"ID": 1, "app_template": json.dumps({
                "apps": [{"image": "goodrain.me/retained:v1"}],
                "k8s_resources": [{"content": "apiVersion: {}\nkind: {}\nspec: {{}}\n".format(api, kind)}]})}
            with self.subTest(kind=kind):
                result = template_resource(row, "r", False)
                self.assertTrue(result["observed"])
                self.assertEqual(result["images"], ["goodrain.me/retained:v1"])

    def test_vm_snapshot_disk_layout_preserves_container_disk_reference(self):
        from console.services.cleanup_inventory import snapshot_reference_resource
        component = {"service_base": {"service_id": "vm", "image": "goodrain.me/root:v1"},
                     "component_k8s_attributes": [
                         {"name": "vm_asset_id", "attribute_value": "42"},
                         {"name": "vm_boot_source_format", "attribute_value": "qcow2"},
                         {"name": "vm_os_name", "attribute_value": "linux"},
                         {"name": "vm_disk_layout", "attribute_value": json.dumps([
                             {"disk_key": "disk", "source_kind": "volume"},
                             {"disk_key": "tools", "source_kind": "container_disk", "image": "goodrain.me/tools:keep"}])}]}
        row = {"ID": 4, "snapshot": json.dumps({"components": [component]})}
        result = snapshot_reference_resource(row, "r")
        self.assertTrue(result["observed"])
        self.assertEqual(result["images"], ["goodrain.me/root:v1", "goodrain.me/tools:keep"])
        for layout in ([{"source_kind": "container_disk"}], [{"source_kind": "installer"}],
                       [{"source_kind": "unknown"}], {"disks": []}):
            component["component_k8s_attributes"][-1]["attribute_value"] = json.dumps(layout)
            row["snapshot"] = json.dumps({"components": [component]})
            with self.subTest(layout=layout):
                self.assertFalse(snapshot_reference_resource(row, "r")["observed"])

    def test_reference_inventory_is_complete_only_without_failures(self):
        self.assertTrue(reference_inventory_complete([]))
        self.assertFalse(reference_inventory_complete(["component-unavailable"]))

    def test_registry_component_references_include_unbuilt_images_without_identity(self):
        from console.services.cleanup_inventory import registry_reference_resource
        row = {"ID": 42, "service_source": "docker_image", "image": "goodrain.me/owned:pending",
               "create_status": "complete", "service_cname": "private-name", "tenant_id": "private-team",
               "password": "not-exported"}
        result = registry_reference_resource(row, "components", "r", bytes(32))
        self.assertTrue(result["observed"])
        self.assertEqual(result["images"], ["goodrain.me/owned:pending"])
        self.assertNotIn("private-", json.dumps(result))
        self.assertNotIn("password", json.dumps(result))
        row["image"] = ""
        self.assertFalse(registry_reference_resource(row, "components", "r", bytes(32))["observed"])
        for source in ("source_code", "third_party", "kubeblocks"):
            row["service_source"] = source
            self.assertTrue(registry_reference_resource(row, "components", "r", bytes(32))["observed"])
        row.update(service_source="docker_image", create_status="creating")
        self.assertTrue(registry_reference_resource(row, "components", "r", bytes(32))["observed"])
        row.update(service_source="third_party", create_status="complete", image=" ")
        self.assertTrue(registry_reference_resource(row, "components", "r", bytes(32))["observed"])
        row["image"] = ":"
        self.assertTrue(registry_reference_resource(row, "components", "r", bytes(32))["observed"])
        row["service_source"] = "docker_image"
        self.assertFalse(registry_reference_resource(row, "components", "r", bytes(32))["observed"])
        row["service_source"] = "third_party"
        row["image"] = "https://invalid.example/image"
        self.assertFalse(registry_reference_resource(row, "components", "r", bytes(32))["observed"])

    def test_creating_component_does_not_require_version_inventory(self):
        from console.services.cleanup_inventory import version_inventory_required
        self.assertFalse(version_inventory_required({"create_status": "creating"}))
        self.assertTrue(version_inventory_required({"create_status": "complete"}))
        self.assertTrue(version_inventory_required({"create_status": None}))

    def test_detached_team_has_no_collectable_region_versions(self):
        from console.services.cleanup_inventory import version_inventory_required, registry_reference_resource
        component = {"ID": 273, "create_status": "complete", "service_source": "docker_image",
                     "image": "goodrain.me/retained:v1"}
        self.assertFalse(version_inventory_required(component, region_attached=False))
        self.assertTrue(version_inventory_required(component, region_attached=True))
        reference = registry_reference_resource(component, "components", "r", bytes(32))
        self.assertTrue(reference["observed"])
        self.assertEqual(reference["images"], ["goodrain.me/retained:v1"])

    def test_uncreated_component_missing_versions_are_expected(self):
        from console.services.cleanup_inventory import version_inventory_missing_before_creation, version_inventory_required
        component = {"create_status": "checked", "deploy_version": ""}
        self.assertTrue(version_inventory_required(component))
        self.assertTrue(version_inventory_missing_before_creation(component, 404))
        for status in (401, 403, 500, 503, None):
            self.assertFalse(version_inventory_missing_before_creation(component, status))
        for component in ({"create_status": "complete", "deploy_version": ""},
                          {"create_status": "checked", "deploy_version": "deployed"},
                          {"create_status": None, "deploy_version": ""}):
            self.assertFalse(version_inventory_missing_before_creation(component, 404))

    def test_package_build_does_not_need_a_declared_image_before_building(self):
        from console.services.cleanup_inventory import registry_reference_resource
        component = {"ID": 42, "service_source": "package_build", "create_status": "checked", "image": ""}
        result = registry_reference_resource(component, "components", "r", bytes(32))
        self.assertTrue(result["observed"])
        self.assertEqual(result["images"], [])
        component["image"] = "goodrain.me/retained:built"
        self.assertEqual(registry_reference_resource(component, "components", "r", bytes(32))["images"],
                         ["goodrain.me/retained:built"])
        component["image"] = "https://invalid.example/image"
        self.assertFalse(registry_reference_resource(component, "components", "r", bytes(32))["observed"])

    def test_version_collection_ignores_only_expected_precreation_404(self):
        import ast
        from pathlib import Path
        from types import SimpleNamespace
        from console.services.cleanup_inventory import version_inventory_required, version_inventory_missing_before_creation

        class CallError(Exception):
            def __init__(self, status):
                self.status = status

        class ServiceError(Exception):
            def __init__(self, status):
                self.status_code = status

        source = Path(__file__).resolve().parents[1] / 'views/cleanup_inventory.py'
        tree = ast.parse(source.read_text())
        loop = next(node for node in ast.walk(tree) if isinstance(node, ast.For)
                    and isinstance(node.target, ast.Name) and node.target.id == 'component'
                    and isinstance(node.iter, ast.Name) and node.iter.id == 'page')
        function = ast.parse('def collect():\n    pass').body[0]
        function.body = [loop]
        module = ast.fix_missing_locations(ast.Module(body=[function], type_ignores=[]))
        cases = [(state, error(404), expected) for error in (CallError, ServiceError)
                 for state, expected in (('checked', []), ('complete', ['component']))]
        cases += [('checked', ServiceError(status), ['component']) for status in (401, 403, 500, 503)]
        cases += [('checked', None, [])]
        cases = [(state, failure, expected, {'team'}) for state, failure, expected in cases]
        cases.append(('complete', CallError(404), [], set()))
        for state, failure, expected, region_teams in cases:
            def load(*args):
                if failure:
                    raise failure
                return {'bean': {'list': ['history']}}
            api = SimpleNamespace(CallApiError=CallError, get_service_build_versions=load)
            values = dict(page=[dict(create_status=state, deploy_version='', tenant_id='team', service_alias='alias',
                                     service_id='component')], api=api,
                          ServiceHandleException=ServiceError, region_name='r', names={'team': 'team'},
                          protected_components=set(), references_complete=True, resources=[], failures=[],
                          region_teams=region_teams,
                          version_inventory_required=version_inventory_required,
                          version_inventory_missing_before_creation=version_inventory_missing_before_creation,
                          version_resources=lambda component, payload, region: payload['list'],
                          failed_scope_label=lambda component: component['service_id'])
            exec(compile(module, str(source), 'exec'), values)
            values['collect']()
            self.assertEqual(values['failures'], expected)
            self.assertEqual(values['resources'], [] if failure else ['history'])

    def test_registry_reference_projection_hides_template_identity(self):
        from console.services.cleanup_inventory import registry_reference_resource
        row = {"ID": 7, "app_id": "private-app", "version": "private-version", "share_team": "private-team",
               "app_template": json.dumps({"group_name": "private-title", "apps": [{"share_image": "goodrain.me/app:v1"}]})}
        result = registry_reference_resource(row, "templates", "r", bytes(32))
        self.assertTrue(result["observed"])
        self.assertEqual(result["images"], ["goodrain.me/app:v1"])
        self.assertNotIn("private-", json.dumps(result))
        self.assertNotIn("retirement", result)
        row["app_template"] = json.dumps({"apps": [{}]})
        self.assertFalse(registry_reference_resource(row, "templates", "r", bytes(32))["observed"])

    def test_registry_reference_allows_explicit_source_build_without_saved_image(self):
        from console.services.cleanup_inventory import registry_reference_resource
        row = {
            "ID": 8,
            "app_template": json.dumps({"apps": [{"service_source": "source_code"}]})
        }
        result = registry_reference_resource(row, "templates", "r", bytes(32))
        self.assertTrue(result["observed"])
        self.assertEqual(result["images"], [])

    def test_failed_component_keeps_identifier_and_readable_context(self):
        self.assertEqual(failed_scope_label({"service_id": "s1", "service_cname": "支付接口", "owner_name": "研发 / 商城"}),
                         "研发 / 商城 / 支付接口 (s1)")
        self.assertEqual(failed_scope_label({"service_id": "s1"}), "s1")

    def test_version_owner_uses_team_and_application_label(self):
        component = {"service_id": "component-id", "service_cname": "订单接口", "owner_name": "研发团队 / 订单系统"}
        result = version_resources(component, {"list": [{"build_version": "v1"}]}, "r")[0]
        self.assertEqual(result["name"], "订单接口 / v1")
        self.assertEqual(result["owner"], "研发团队 / 订单系统")
        self.assertEqual(result["id"], "version:r:component-id:v1")

    def test_deployment_reference_is_readable_without_changing_key(self):
        row = {"ID": 1, "service_id": "component-id", "service_cname": "订单接口", "owner_name": "研发团队 / 订单系统",
               "app_upgrade_record_id": 9, "app_upgrade_record__group_name": "订单系统",
               "app_upgrade_record__old_version": "v1", "app_upgrade_record__version": "v2"}
        result = deployment_resource(row, "r")
        self.assertEqual(result["owner"], "研发团队 / 订单系统")
        self.assertEqual(result["references"][0]["key"], "app-record:9")
        self.assertIn("订单系统", result["references"][0]["name"])

    def test_template_uses_published_chinese_name_and_keeps_stable_id(self):
        row = {"ID": 3, "app_id": "opaque-id", "version": "v2",
               "share_team": "team-id", "owner_name": "研发团队 / 订单系统",
               "app_template": json.dumps({"group_name": "订单管理系统", "apps": []})}
        result = template_resource(row, "r", False)
        self.assertEqual(result["name"], "订单管理系统 / v2")
        self.assertEqual(result["id"], "template:r:3")
        self.assertEqual(result["owner"], "")
        self.assertEqual(result["protection"], "reference_unknown")

    def test_snapshot_name_and_legacy_name_fallback(self):
        for template, expected in [({"group_name": "数据库备份"}, "数据库备份"),
                                   ({"group_name": " ", "app_name": "旧版模板"}, "旧版模板"),
                                   ({"group_name": {}}, "opaque-id"), ({}, "opaque-id")]:
            result = template_resource({"ID": 4, "app_id": "opaque-id", "version": "v1",
                                        "app_template": json.dumps(template)}, "r", True)
            self.assertEqual(result["name"], expected + " / v1")
            self.assertEqual(result["resourceType"], "application_snapshot")
            self.assertEqual(result["owner"], "")

    def test_deployment_record_is_read_only_evidence_not_a_rollback_guarantee(self):
        row = {"ID": 8, "service_id": "s", "service_cname": "web", "status": 3,
               "app_upgrade_record__version": "v2", "app_upgrade_record__old_version": "v1",
               "app_upgrade_record__record_type": "upgrade", "app_upgrade_record_id": 4,
               "update": "do-not-export"}
        result = deployment_resource(row, "r")
        self.assertEqual(result["resourceType"], "recorded_upgrade")
        self.assertEqual(result["usageStatus"], "history_unverified")
        self.assertEqual(result["recordStatus"], "upgraded")
        self.assertIsNone(result["unusedSince"])
        self.assertNotIn("do-not-export", json.dumps(result))
        row["status"] = 4
        row["app_upgrade_record__record_type"] = "rollback"
        self.assertEqual(deployment_resource(row, "r")["usageStatus"], "referenced")

    def test_template_schema_failure_does_not_crash_or_claim_observation(self):
        for section in (None, {}, "bad", [None]):
            result = template_resource({"ID": 1, "app_template": json.dumps({"apps": section})}, "r", False)
            self.assertFalse(result["observed"])

    def test_source_signature_binds_method_path_scope_and_time(self):
        key = bytes(range(32))
        path = "/console/cleanup/internal/inventory/e/r?kind=templates"
        raw = "\n".join(["cleanup-inventory-v1", "GET", path, "e", "r", "1000"])
        signature = hmac.new(key, raw.encode("utf-8"), hashlib.sha256).hexdigest()
        self.assertTrue(verify_source_request("GET", path, "e", "r", "1000", signature, key, now=1000))
        for method, target, enterprise, region, timestamp, signed, now in [
                ("POST", path, "e", "r", "1000", signature, 1000),
                ("GET", path + "&cursor=1", "e", "r", "1000", signature, 1000),
                ("GET", path, "other", "r", "1000", signature, 1000),
                ("GET", path, "e", "other", "1000", signature, 1000),
                ("GET", path, "e", "r", "1000", signature, 1201),
                ("GET", path, "e", "r", "invalid", signature, 1000),
                ("GET", path, "e", "r", "1000", "invalid", 1000)]:
            self.assertFalse(verify_source_request(method, target, enterprise, region, timestamp, signed, key, now=now))

    def test_template_projection_keeps_images_but_excludes_configuration(self):
        row = {"ID": 3, "app_id": "app", "version": "v1", "app_template": json.dumps({
            "apps": [{"share_image": "registry/app:v1", "envs": [{"name": "PRIVATE", "value": "do-not-export"}]}],
            "plugins": [{"image": "registry/sidecar:v1"}], "opaque_configuration": "do-not-export"})}
        result = template_resource(row, "r1", False)
        self.assertEqual(result["images"], ["registry/app:v1", "registry/sidecar:v1"])
        self.assertFalse(result["sizeKnown"])
        self.assertIsNone(result["unusedSince"])
        self.assertNotIn("do-not-export", json.dumps(result))
        self.assertEqual(template_resource(row, "r1", True)["resourceType"], "application_snapshot")

    def test_template_size_uses_install_image_without_dropping_reference_evidence(self):
        row = {"ID": 3, "app_id": "app", "version": "v1", "app_template": json.dumps({
            "apps": [{"share_image": "goodrain.me/app:v1", "image": "upstream/app:base",
                      "service_image": {"image_url": "app:v1"}}], "plugins": [{"image": "goodrain.me/sidecar:v1"}]})}
        result = template_resource(row, "r", False)
        self.assertEqual(result["sizeImages"], ["goodrain.me/app:v1", "goodrain.me/sidecar:v1"])
        self.assertIn("upstream/app:base", result["images"])
        self.assertIn("app:v1", result["images"])
        self.assertEqual(result["protection"], "reference_unknown")
        row["app_template"] = json.dumps({"apps": [{"image": "goodrain.me/app:v1"}, {}]})
        self.assertEqual(template_resource(row, "r", False)["sizeImages"], [])

    def test_version_size_prefers_runtime_image_over_delivery_alias(self):
        payload = {"list": [{"build_version": "v1", "delivered_type": "image",
                             "image_name": "goodrain.me/app:v1", "delivered_path": "app:v1"}]}
        row = version_resources({"service_id": "s"}, payload, "r")[0]
        self.assertEqual(row["sizeImages"], ["goodrain.me/app:v1"])
        self.assertIn("app:v1", row["images"])

    def test_template_embedded_workload_images_are_reference_evidence(self):
        resource = {
            "content":
            ("apiVersion: apps/v1\nkind: Deployment\nspec:\n  template:\n    spec:\n"
             "      containers:\n      - name: app\n        image: goodrain.me/embedded:v1\n"
             "      initContainers:\n      - name: init\n        image: goodrain.me/init:v1\n")
        }
        row = {
            "ID": 4,
            "app_id": "app",
            "version": "v1",
            "app_template": json.dumps({"k8s_resources": [resource]})
        }
        result = template_resource(row, "r", False)
        self.assertIn("goodrain.me/embedded:v1", result["images"])
        self.assertIn("goodrain.me/init:v1", result["images"])
        resource[
            "content"] = "apiVersion: example/v1\nkind: UnrecognizedWorkload\nspec: {}"
        row["app_template"] = json.dumps({"k8s_resources": [resource]})
        self.assertFalse(template_resource(row, "r", False)["observed"])

    def test_large_single_document_crd_is_non_workload_evidence(self):
        padding = "x" * 1048576
        crd = "apiVersion: apiextensions.k8s.io/v1\nkind: CustomResourceDefinition\nspec:\n  padding: " + padding
        row = {"ID": 7, "app_template": json.dumps({"k8s_resources": [{"content": crd}]})}
        self.assertTrue(template_resource(row, "r", False)["observed"])

        unknown = crd.replace("CustomResourceDefinition", "UnknownLargeResource", 1)
        row["app_template"] = json.dumps({"k8s_resources": [{"content": unknown}]})
        self.assertFalse(template_resource(row, "r", False)["observed"])

        multiple = crd + "\n---\napiVersion: apps/v1\nkind: Deployment\nspec: {}\n"
        row["app_template"] = json.dumps({"k8s_resources": [{"content": multiple}]})
        self.assertFalse(template_resource(row, "r", False)["observed"])

    def test_template_kubeblocks_resources_export_literal_images(self):
        resources = [{"content": content} for content in [
            """apiVersion: apiextensions.k8s.io/v1
kind: CustomResourceDefinition
spec:
  versions:
  - schema:
      openAPIV3Schema:
        properties:
          image:
            type: string
""",
            """apiVersion: apps.kubeblocks.io/v1
kind: ComponentVersion
spec:
  releases:
  - images:
      app: goodrain.me/kubeblocks-app:v1
      helper: goodrain.me/kubeblocks-helper:v1
""",
            """apiVersion: dataprotection.kubeblocks.io/v1alpha1
kind: ActionSet
spec:
  backup:
    backupData:
      image: '{{ .Images.app }}'
    preDelete:
      image: goodrain.me/kubeblocks-action:v1
  restore:
    prepareData:
      image: $(KB_RESTORE_IMAGE):v1
    postReady:
    - job:
        image: goodrain.me/${KB_POST_READY_IMAGE}
""",
            """apiVersion: extensions.kubeblocks.io/v1alpha1
kind: Addon
spec:
  helm:
    chartsImage: goodrain.me/kubeblocks-chart:v1
""",
            """apiVersion: apps.kubeblocks.io/v1alpha1
kind: OpsDefinition
spec:
  actions:
  - workload:
      podSpec:
        containers:
        - image: goodrain.me/kubeblocks-ops:v1
""",
            """apiVersion: parameters.kubeblocks.io/v1alpha1
kind: ParametersDefinition
spec:
  reloadAction:
    shellTrigger:
      toolsSetup:
        toolConfigs:
        - image: goodrain.me/kubeblocks-tools:v1
""",
            """apiVersion: apps.kubeblocks.io/v1
kind: ComponentDefinition
spec:
  runtime:
    containers:
    - imagePullPolicy: IfNotPresent
""",
            """apiVersion: scheduling.k8s.io/v1
kind: PriorityClass
value: 1000
""",
            """apiVersion: v1
kind: Endpoints
subsets: []
""",
        ]]
        row = {
            "ID": 5,
            "app_id": "database",
            "version": "v1",
            "app_template": json.dumps({
                "apps": [{"share_image": "goodrain.me/database:v1"}],
                "k8s_resources": resources,
            }),
        }

        result = template_resource(row, "r", False)

        self.assertTrue(result["observed"])
        self.assertEqual(set(result["images"]), {
            "goodrain.me/database:v1",
            "goodrain.me/kubeblocks-action:v1",
            "goodrain.me/kubeblocks-app:v1",
            "goodrain.me/kubeblocks-chart:v1",
            "goodrain.me/kubeblocks-helper:v1",
            "goodrain.me/kubeblocks-ops:v1",
            "goodrain.me/kubeblocks-tools:v1",
        })
        self.assertNotIn("IfNotPresent", result["images"])

    def test_template_kubeblocks_invalid_literal_image_stays_incomplete(self):
        for image in ("https://invalid.example/image", "$(MISSING", "${MISSING", "prefix $(BROKEN"):
            resource = {
                "content":
                """apiVersion: apps.kubeblocks.io/v1
kind: ComponentVersion
spec:
  releases:
  - images:
      app: {image}
""".format(image=image)
            }
            row = {"ID": 6, "app_template": json.dumps({"k8s_resources": [resource]})}
            with self.subTest(image=image):
                self.assertFalse(template_resource(row, "r", False)["observed"])

    def test_invalid_template_is_visible_and_never_claims_complete_references(self):
        result = template_resource({"ID": 1, "app_id": "app", "version": "v", "app_template": "bad-json"}, "r1", False)
        self.assertEqual(result["protection"], "reference_unknown")
        self.assertEqual(result["usageStatus"], "unknown")

    def test_build_history_does_not_claim_successful_deployment_or_idle_time(self):
        component = {"service_id": "s", "service_cname": "backend", "service_alias": "svc"}
        payload = {"deploy_version": "v2", "list": [
            {"build_version": "v1", "image_name": "registry/app:v1", "final_status": "success", "repo_url": "do-not-export"},
            {"build_version": "v2", "image_name": "registry/app:v2", "final_status": "success"}]}
        rows = version_resources(component, payload, "r1")
        self.assertEqual(rows[0]["usageStatus"], "history_unverified")
        self.assertEqual(rows[1]["usageStatus"], "current_deployment")
        self.assertIsNone(rows[0]["unusedSince"])
        self.assertNotIn("do-not-export", json.dumps(rows))

    def test_retirement_requires_complete_fresh_reference_evidence(self):
        component = {"service_id": "s", "retirement_references_complete": True, "snapshot_referenced": False}
        version = {"build_version": "v1", "event_id": "event1", "final_status": "success",
                   "delivered_type": "image", "image_name": "registry/app:v1"}
        inspection = {"protocol": 2, "current_version": "v2", "active_operation": False,
                      "checkpoints": {"event1": "activation1"}}
        payload = {"deploy_version": "v2", "list": [version], "retirement": inspection}
        result = version_resources(component, payload, "r")[0]
        self.assertEqual(result["retirement"]["expected"]["activation_revision"], "activation1")
        self.assertIsNone(result["unusedSince"])
        for changes in ({"snapshot_referenced": True}, {"retirement_references_complete": False}):
            with self.subTest(changes=changes):
                self.assertNotIn("retirement", version_resources(dict(component, **changes), payload, "r")[0])
        for changes in ({"current_version": "v3"}, {"active_operation": True}, {"checkpoints": {}},
                        {"protocol": 0}, {"protocol": 1}):
            with self.subTest(changes=changes):
                stale = dict(payload, retirement=dict(inspection, **changes))
                projected = version_resources(component, stale, "r")[0]
                self.assertNotIn("retirement", projected)
                if changes.get("protocol") in (0, 1):
                    self.assertEqual(projected["protection"], "core_upgrade_required")
        current = dict(payload, deploy_version="v1", retirement=dict(inspection, current_version="v1"))
        self.assertNotIn("retirement", version_resources(component, current, "r")[0])

    def test_empty_payload_is_not_an_empty_successful_inventory(self):
        with self.assertRaises(ValueError):
            version_resources({"service_id": "s"}, {}, "r1")


if __name__ == "__main__":
    unittest.main()
