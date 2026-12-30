"""Isolated database tests: no platform settings, credentials, cluster or snapshots."""
import copy
import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace
from django.conf import settings

settings.configure(INSTALLED_APPS=[],
                   DATABASES={"default": {
                       "ENGINE": "django.db.backends.sqlite3",
                       "NAME": ":memory:"
                   }},
                   SECRET_KEY="test-placeholder",
                   USE_TZ=True)


def _load_test_dependencies():
    """Keep the existing post-Django-setup import order and module bindings."""
    import django

    django.setup()
    from django.db import connection
    from console.services.delivery_manifest import DeliveryError, baseline, compare, prepare

    spec = importlib.util.spec_from_file_location("isolated_delivery_models",
                                                  Path(__file__).parents[1] / "models/delivery_template.py")
    models = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(models)
    from console.services.delivery_templates import DeliveryService
    return (
        django,
        connection,
        DeliveryError,
        baseline,
        compare,
        prepare,
        spec,
        models,
        DeliveryService,
    )


django, connection, DeliveryError, baseline, compare, prepare, spec, models, DeliveryService = _load_test_dependencies()

USER = SimpleNamespace(user_id=1, nick_name="Publisher", enterprise_id="enterprise")
SCOPE = dict(enterprise_id="enterprise", team_name="team", region_name="region", app_id="123")
SOURCE = {
    "template_version":
    "v2",
    "governance_mode":
    "KUBERNETES_NATIVE_SERVICE",
    "apps": [{
        "service_id":
        "web",
        "service_key":
        "web",
        "service_share_uuid":
        "web+web",
        "service_cname":
        "Web",
        "service_alias":
        "web",
        "deploy_version":
        "build-1",
        "delivered_path":
        "registry.test/source:web-build-1",
        "delivered_type":
        "image",
        "extend_method":
        "stateless",
        "service_source":
        "source_code",
        "git_url":
        "https://example.test/app.git",
        "dep_service_map_list": [],
        "port_map_list": [{
            "container_port": 80
        }],
        "service_env_map_list": [{
            "attr_name": "LOG_LEVEL",
            "attr_value": "info"
        }, {
            "attr_name": "PASSWORD",
            "attr_value": ""
        }],
        "extend_method_map": {
            "min_node": 1,
            "max_node": 3,
            "step_node": 1,
            "init_memory": 128,
            "container_cpu": 100
        }
    }]
}
PAYLOAD = {
    "template_name":
    "App",
    "version":
    "1.0.0",
    "description":
    "First",
    "service_ids": ["web"],
    "component_overrides": [{
        "service_id":
        "web",
        "service_env_map_list": [{
            "attr_name": "LOG_LEVEL",
            "attr_value": "debug"
        }, {
            "attr_name": "PASSWORD",
            "attr_value": ""
        }],
        "extend_method_map": {
            "min_node": 1,
            "max_node": 4,
            "step_node": 1,
            "init_memory": 0,
            "container_cpu": 0
        }
    }]
}


class Gateway:
    def __init__(self):
        self.calls = []
        self.fail = False

    def source(self, scope):
        return copy.deepcopy(SOURCE), "Source app"

    def dispatch(self, task, item):
        self.calls.append(item.component["deploy_version"])
        if self.fail:
            raise DeliveryError("同步失败", 502)
        return {"share_id": "remote", "event_id": "event", "image_name": "registry.test/frozen:build-1"}

    def status(self, task, item):
        return {"status": "success"}

    def export(self, task):
        return {"event_id": "export-event"}

    def export_status(self, task):
        return {"status": "success", "download_path": "/v2/app/download/package.tgz"}

    def install(self, task):
        return {"app_id": "target-app", "event_ids": ["deploy-event"], "region_name": "region"}

    def installation_status(self, task):
        return "succeeded"

    def prepare_catalog(self, task):
        task.result["market_app_id"] = "store-app"

    def validate_market(self, enterprise_id, market_id, actor_id):
        return SimpleNamespace(name=market_id)

    def publish_catalog(self, task):
        return {"catalog_id": "catalog"}


class DeliveryWorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables = [
            models.DeliveryTemplate, models.DeliveryTemplateVersion, models.DeliveryTask, models.DeliveryTaskItem,
            models.DeliveryListingRequest, models.DeliveryReviewPolicy
        ]
        from django.db.migrations.state import ProjectState
        migration_path = Path(__file__).parents[1] / "migrations/0011_independent_delivery_templates.py"
        migration_spec = importlib.util.spec_from_file_location("isolated_delivery_migration", migration_path)
        migration_module = importlib.util.module_from_spec(migration_spec)
        migration_spec.loader.exec_module(migration_module)
        from django.db import migrations, models as fields
        legacy = migrations.Migration("catalog_note_baseline", "console")
        legacy.operations = [
            migrations.CreateModel(name="RainbondCenterAppVersion",
                                   fields=[("ID", fields.AutoField(primary_key=True)),
                                           ("app_version_info", fields.CharField(max_length=255))],
                                   options={"db_table": "rainbond_center_app_version"})
        ]
        with connection.schema_editor() as editor:
            state = legacy.apply(ProjectState(), editor)
            state = migration_module.Migration("0011_independent_delivery_templates", "console").apply(state, editor)
            next_spec = importlib.util.spec_from_file_location(
                "delivery_metadata_migration",
                Path(__file__).parents[1] / "migrations/0012_delivery_template_metadata.py")
            next_module = importlib.util.module_from_spec(next_spec)
            next_spec.loader.exec_module(next_module)
            state = next_module.Migration("0012_delivery_template_metadata", "console").apply(state, editor)
            details_spec = importlib.util.spec_from_file_location(
                "delivery_details_migration",
                Path(__file__).parents[1] / "migrations/0013_delivery_template_details.py")
            details_module = importlib.util.module_from_spec(details_spec)
            details_spec.loader.exec_module(details_module)
            state = details_module.Migration("0013_delivery_template_details", "console").apply(state, editor)
            policy_spec = importlib.util.spec_from_file_location(
                "delivery_policy_migration", Path(__file__).parents[1] / "migrations/0014_delivery_review_policy.py")
            policy_module = importlib.util.module_from_spec(policy_spec)
            policy_spec.loader.exec_module(policy_module)
            legacy_template = state.apps.get_model("console", "DeliveryTemplate").objects.create(
                enterprise_id="legacy", team_name="team", region_name="region", app_id="1", app_name="Legacy")
            legacy_version = state.apps.get_model("console", "DeliveryTemplateVersion").objects.create(
                template=legacy_template, version="1.0", creator_id=1, creator_name="Legacy", manifest={},
                source_baseline={}, digest="legacy")
            legacy_listing = state.apps.get_model("console", "DeliveryListingRequest").objects.create(
                version_id=legacy_version.id, destination={}, reason="Legacy", applicant_id=1, applicant_name="Legacy")
            approved_listing = state.apps.get_model("console", "DeliveryListingRequest").objects.create(
                version_id=legacy_version.id, destination={"type": "local"}, reason="Approved", applicant_id=1,
                applicant_name="Legacy", status="approved", publication_status="published", reviewer_name="Reviewer")
            policy_module.Migration("0014_delivery_review_policy", "console").apply(state, editor)
            approved = models.DeliveryListingRequest.objects.get(id=approved_listing.id)
            assert approved.review_required is True and approved.status == "approved"
            assert approved.publication_status == "published" and approved.reviewer_name == "Reviewer"
            migrated = models.DeliveryListingRequest.objects.get(id=legacy_listing.id)
            assert migrated.review_required is True and migrated.status == "pending"
            assert migrated.publication_task_id is None
            assert not models.DeliveryReviewPolicy.objects.exists()

    def setUp(self):
        with connection.cursor() as cursor:
            for table in reversed(self.tables):
                cursor.execute('DELETE FROM "{}"'.format(table._meta.db_table))
        self.gateway = Gateway()
        self.service = DeliveryService(models=models, gateway=self.gateway)
        # Existing scenarios explicitly exercise the opt-in review workflow.
        self.service.update_review_policy(SCOPE["enterprise_id"], True)

    def create_version(self, data, request_key=None):
        if not self.service.repo.templates(SCOPE).exists():
            self.service.update_metadata(USER, SCOPE, data)
        return self.service.create(USER, SCOPE, data, request_key)

    def publish(self):
        job = self.service.start(USER, SCOPE, PAYLOAD, "request-1")
        self.service.advance(job.id)
        self.service.advance(job.id)
        return self.service.publish(USER, SCOPE, job.id)

    def test_policy_defaults_off_and_is_isolated_by_enterprise(self):
        self.assertFalse(self.service.review_policy("new-enterprise")["local_market_review_enabled"])
        self.service.update_review_policy("new-enterprise", True)
        self.assertTrue(self.service.review_policy("new-enterprise")["local_market_review_enabled"])
        self.assertFalse(self.service.review_policy("another-enterprise")["local_market_review_enabled"])
        for invalid in (None, 0, 1, "false", "true", {}, []):
            with self.subTest(invalid=invalid), self.assertRaises(DeliveryError):
                self.service.update_review_policy("new-enterprise", invalid)
        self.service.update_review_policy("new-enterprise", False)
        self.assertFalse(self.service.review_policy("new-enterprise")["local_market_review_enabled"])

    def test_review_disabled_publishes_without_reason_and_preserves_approved_history(self):
        self.service.update_review_policy(SCOPE["enterprise_id"], False)
        version = self.create_version(PAYLOAD)
        listing = self.service.listing(USER, SCOPE, version.id, {})
        self.assertEqual(listing.status, "approved")
        self.assertFalse(listing.review_required)
        self.assertEqual(listing.publication_status, "publishing")
        self.assertEqual(listing.reviewer_name, "")
        self.assertIsNotNone(listing.reviewed_at)
        self.service.advance(listing.publication_task_id)
        self.service.advance(listing.publication_task_id)
        listing.refresh_from_db()
        self.assertEqual(listing.publication_status, "published")
        self.service.update_review_policy(SCOPE["enterprise_id"], True)
        result = self.service.listing_data(listing)
        self.assertEqual(result["status"], "approved")
        self.assertTrue(result["auto_approved"])
        self.assertFalse(result["review_required"])
        with self.assertRaises(DeliveryError):
            self.service.review(USER, listing.id, "approved", "", admin=True)
        with self.assertRaises(DeliveryError):
            self.service.listing(USER, SCOPE, version.id, {"reason": "Again"})

    def test_disabling_review_keeps_pending_until_cancelled_and_resubmitted(self):
        version = self.create_version(PAYLOAD)
        old = self.service.listing(USER, SCOPE, version.id, {"reason": "Review"})
        self.service.update_review_policy(SCOPE["enterprise_id"], False)
        old.refresh_from_db()
        self.assertEqual(old.status, "pending")
        self.assertTrue(old.review_required)
        self.assertIsNone(old.publication_task_id)
        with self.assertRaises(DeliveryError):
            self.service.listing(USER, SCOPE, version.id, {})
        self.service.withdraw_listing(USER, SCOPE, version.id, old.id, "cancel")
        new = self.service.listing(USER, SCOPE, version.id, {})
        self.assertNotEqual(new.id, old.id)
        self.assertEqual(new.status, "approved")
        self.assertFalse(new.review_required)
        self.assertEqual(new.publication_status, "publishing")
        old.refresh_from_db()
        self.assertEqual(old.status, "cancelled")
        self.assertEqual(version.listings.count(), 2)

    def test_pending_request_can_still_be_reviewed_after_policy_is_disabled(self):
        version = self.create_version(PAYLOAD)
        listing = self.service.listing(USER, SCOPE, version.id, {"reason": "Review"})
        self.service.update_review_policy(SCOPE["enterprise_id"], False)
        self.service.review(USER, listing.id, "approved", "Reviewed", admin=True)
        listing.refresh_from_db()
        self.assertTrue(self.service.listing_data(listing)["review_required"])
        self.assertFalse(self.service.listing_data(listing)["auto_approved"])
        self.assertEqual(listing.reviewer_name, "Publisher")

    def test_enabled_review_cannot_be_bypassed_by_client_flags(self):
        version = self.create_version(PAYLOAD)
        with self.assertRaises(DeliveryError):
            self.service.listing(USER, SCOPE, version.id, {"review_required": False})
        listing = self.service.listing(USER, SCOPE, version.id, {"reason": "Review", "review_required": False})
        self.assertEqual(listing.status, "pending")
        self.assertTrue(listing.review_required)
        self.assertIsNone(listing.publication_task_id)

    def test_failed_automatic_publication_can_retry_without_becoming_pending(self):
        from unittest import mock
        self.service.update_review_policy(SCOPE["enterprise_id"], False)
        listing = self.service.listing(USER, SCOPE, self.create_version(PAYLOAD).id, {})
        with mock.patch.object(self.gateway, "prepare_catalog", side_effect=DeliveryError("Unavailable", 502)):
            self.service.advance(listing.publication_task_id)
        listing.refresh_from_db()
        self.assertEqual(listing.publication_status, "failed")
        self.assertEqual(listing.status, "approved")
        import sys
        from rest_framework.views import APIView
        view_spec = importlib.util.spec_from_file_location(
            "isolated_retry_views", Path(__file__).parents[1] / "views/delivery_templates.py")
        module = importlib.util.module_from_spec(view_spec)
        with mock.patch.dict(sys.modules, {"console.views.base": SimpleNamespace(JWTAuthApiView=APIView)}):
            view_spec.loader.exec_module(module)
        view = module.DeliveryTaskRetryView()
        view.user, view.delivery, view.is_enterprise_admin = USER, self.service, False
        with self.assertRaises(DeliveryError):
            view.post(SimpleNamespace(), listing.publication_task_id)
        view.is_enterprise_admin = True
        view.post(SimpleNamespace(), listing.publication_task_id)
        self.service.update_review_policy(SCOPE["enterprise_id"], True)
        self.service.advance(listing.publication_task_id)
        self.service.advance(listing.publication_task_id)
        listing.refresh_from_db()
        self.assertEqual(listing.publication_status, "published")
        self.assertFalse(self.service.listing_data(listing)["review_required"])

    def test_policy_endpoint_requires_current_enterprise_administrator(self):
        import sys
        from unittest import mock
        from rest_framework.views import APIView
        # Isolate platform login infrastructure; exercise the real delivery view and DB service.
        view_spec = importlib.util.spec_from_file_location(
            "isolated_policy_views", Path(__file__).parents[1] / "views/delivery_templates.py")
        module = importlib.util.module_from_spec(view_spec)
        with mock.patch.dict(sys.modules, {"console.views.base": SimpleNamespace(JWTAuthApiView=APIView)}):
            view_spec.loader.exec_module(module)
        view = module.DeliveryReviewPolicyView()
        view.user, view.delivery = USER, self.service
        request = SimpleNamespace(data={"local_market_review_enabled": False})
        for admin, enterprise in ((False, USER.enterprise_id), (True, "another-enterprise")):
            view.is_enterprise_admin = admin
            for method in (view.get, view.put):
                with self.assertRaises(DeliveryError) as error:
                    method(request, enterprise)
                self.assertEqual(error.exception.status, 403)
            self.assertTrue(self.service.review_policy(USER.enterprise_id)["local_market_review_enabled"])
        view.is_enterprise_admin = True
        response = view.put(request, USER.enterprise_id)
        self.assertFalse(response.data["data"]["bean"]["local_market_review_enabled"])
        self.assertFalse(view.get(request, USER.enterprise_id).data["data"]["bean"]["local_market_review_enabled"])
        with self.assertRaises(DeliveryError):
            view.put(SimpleNamespace(data={}), USER.enterprise_id)

    def test_legacy_pending_destination_requires_cancel_before_automatic_listing(self):
        version = self.create_version(PAYLOAD)
        old = models.DeliveryListingRequest.objects.create(
            version=version, destination={}, reason="Legacy", applicant_id=1, applicant_name="Publisher")
        self.service.update_review_policy(USER.enterprise_id, False)
        for destination in ({"type": "local"}, {"type": "local", "review_required": False}):
            with self.assertRaises(DeliveryError):
                self.service.listing(USER, SCOPE, version.id, {"destination": destination})
        self.service.withdraw_listing(USER, SCOPE, version.id, old.id, "cancel")
        new = self.service.listing(USER, SCOPE, version.id, {})
        self.assertEqual(new.status, "approved")
        self.assertTrue(old.review_required)

    def test_automatic_listing_is_atomic_when_publication_task_creation_fails(self):
        from unittest import mock
        version = self.create_version(PAYLOAD)
        self.service.update_review_policy(USER.enterprise_id, False)
        with mock.patch.object(models.DeliveryTask.objects, "create", side_effect=RuntimeError("Unavailable")):
            with self.assertRaises(RuntimeError):
                self.service.listing(USER, SCOPE, version.id, {})
        self.assertFalse(version.listings.exists())

    def test_independent_publish_freezes_source_and_has_no_snapshot_fields(self):
        job = self.service.start(USER, SCOPE, PAYLOAD, "request-1")
        self.assertEqual(models.DeliveryTemplateVersion.objects.count(), 0)
        self.service.advance(job.id)
        self.service.advance(job.id)
        version = self.service.publish(USER, SCOPE, job.id)
        self.assertEqual(version.manifest["apps"][0]["service_env_map_list"][0]["attr_value"], "debug")
        self.assertEqual(SOURCE["apps"][0]["service_env_map_list"][0]["attr_value"], "info")
        self.assertEqual(version.manifest["apps"][0]["cpu"], 0)
        self.assertEqual(self.gateway.calls, ["build-1"])
        self.assertEqual(version.id, self.service.publish(USER, SCOPE, job.id).id)
        self.assertFalse(any("snapshot" in field.name for model in self.tables for field in model._meta.fields))

    def test_pending_listing_can_be_cancelled_and_reapplication_requires_a_new_review(self):
        version = self.create_version(PAYLOAD)
        row = self.service.listing(USER, SCOPE, version.id, {"reason": "Review this version"})
        result = self.service.withdraw_listing(USER, SCOPE, version.id, row.id, "cancel")
        self.assertEqual(result.status, "cancelled")
        self.assertEqual(result.publication_status, "cancelled")
        self.service.withdraw_listing(USER, SCOPE, version.id, row.id, "cancel")
        self.assertEqual(models.DeliveryTask.objects.filter(kind="listing_withdrawal").count(), 1)
        with self.assertRaises(DeliveryError):
            self.service.review(USER, row.id, "approved", "", admin=True)
        new = self.service.listing(USER, SCOPE, version.id, {"reason": "Request again"})
        self.assertNotEqual(new.id, row.id)
        self.assertEqual(new.status, "pending")
        self.assertIsNone(new.publication_task_id)

    def test_approved_local_listing_cannot_be_withdrawn_or_reapplied_in_any_publication_phase(self):
        version = self.create_version(PAYLOAD)
        row = self.service.listing(USER, SCOPE, version.id, {"reason": "Publish this version"})
        self.service.review(USER, row.id, "approved", "Approved", admin=True)
        row.refresh_from_db()
        self.service.advance(row.publication_task_id)
        self.service.advance(row.publication_task_id)
        installed = models.DeliveryTask.objects.create(
            template=version.template, version=version, kind="delivery", status="succeeded", actor_id=1,
            actor_name="Installer", request_key="existing-install", payload={"target": {"app_id": "production"}},
            result={"service_ids": ["existing-component"]})
        for phase in ("publishing", "published", "failed", "cancelled", "unlisted"):
            with self.subTest(phase=phase):
                row.publication_status = phase
                row.save(update_fields=["publication_status"])
                for action in ("cancel", "unlist"):
                    with self.assertRaises(DeliveryError) as error:
                        self.service.withdraw_listing(USER, SCOPE, version.id, row.id, action)
                    self.assertEqual(error.exception.status, 409)
                with self.assertRaises(DeliveryError) as error:
                    self.service.listing(USER, SCOPE, version.id, {"reason": "Request again"})
                self.assertEqual(error.exception.status, 409)
                row.refresh_from_db()
                self.assertEqual(row.status, "approved")
                self.assertEqual(row.publication_status, phase)
        row.destination = {}
        row.save(update_fields=["destination"])
        with self.assertRaises(DeliveryError):
            self.service.listing(USER, SCOPE, version.id, {"reason": "Legacy approval must remain locked"})
        self.assertEqual(version.listings.count(), 1)
        self.assertEqual(version.tasks.filter(kind="listing_withdrawal").count(), 0)
        installed.refresh_from_db()
        self.assertEqual(installed.status, "succeeded")
        self.assertEqual(installed.result, {"service_ids": ["existing-component"]})

    def test_approval_blocks_a_stale_pending_cancellation_without_stopping_publication(self):
        version = self.create_version(PAYLOAD)
        row = self.service.listing(USER, SCOPE, version.id, {"reason": "Publish this version"})
        self.service.review(USER, row.id, "approved", "", admin=True)
        row.refresh_from_db()
        for scope in ({**SCOPE, "app_id": "other"}, {**SCOPE, "enterprise_id": "other"}):
            with self.assertRaises(DeliveryError):
                self.service.withdraw_listing(USER, scope, version.id, row.id, "cancel")
        with self.assertRaises(DeliveryError):
            self.service.withdraw_listing(USER, SCOPE, version.id, row.id, "cancel")
        self.service.advance(row.publication_task_id)
        self.service.advance(row.publication_task_id)
        row.refresh_from_db()
        self.assertEqual(row.publication_status, "published")
        self.assertEqual(row.publication_task.status, "succeeded")
        self.assertEqual(version.tasks.filter(kind="listing_withdrawal").count(), 0)

    def test_rejected_request_can_be_reapplied_but_existing_approval_prevents_duplicate_review(self):
        version = self.create_version(PAYLOAD)
        row = self.service.listing(USER, SCOPE, version.id, {"reason": "First request"})
        self.service.review(USER, row.id, "rejected", "Please update the description", admin=True)
        new = self.service.listing(USER, SCOPE, version.id, {"reason": "Updated request"})
        self.assertNotEqual(new.id, row.id)
        self.service.review(USER, new.id, "approved", "", admin=True)
        duplicate = models.DeliveryListingRequest.objects.create(
            version=version, destination={"type": "local"}, reason="Legacy duplicate", applicant_id=1,
            applicant_name="Publisher", status="pending")
        with self.assertRaises(DeliveryError):
            self.service.review(USER, duplicate.id, "approved", "", admin=True)
        duplicate.refresh_from_db()
        self.assertEqual(duplicate.status, "pending")
        self.assertIsNone(duplicate.publication_task_id)

    def test_optional_resource_overrides_inherit_existing_defaults(self):
        payload = copy.deepcopy(PAYLOAD)
        payload["component_overrides"][0]["extend_method_map"] = {"max_node": None, "step_node": ""}
        manifest = prepare(SOURCE, payload, "template")
        self.assertEqual(manifest["apps"][0]["extend_method_map"], SOURCE["apps"][0]["extend_method_map"])
        payload["component_overrides"][0]["extend_method_map"] = {"container_cpu": 0}
        manifest = prepare(SOURCE, payload, "template")
        self.assertEqual(manifest["apps"][0]["cpu"], 0)
        self.assertEqual(manifest["apps"][0]["memory"], 128)
        payload["component_overrides"][0]["extend_method_map"] = {"max_node": -1}
        with self.assertRaises(DeliveryError):
            prepare(SOURCE, payload, "template")

    def test_installation_reuses_frozen_environment_without_exposing_or_requesting_values(self):
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        source = copy.deepcopy(SOURCE)
        source["apps"][0]["service_env_map_list"][1]["attr_value"] = "$SOURCE_VALUE"
        with mock.patch.object(self.gateway, "source", return_value=(source, "App")):
            version = self.create_version(PAYLOAD)
        public = self.service.version_data(version)
        self.assertEqual(public["installation_parameters"], [])
        self.assertNotIn("encrypted_environment", public["manifest"])
        self.assertEqual(public["manifest"]["apps"][0]["service_env_map_list"][1]["attr_value"], "")
        self.assertNotIn("$SOURCE_VALUE", str(version.manifest))
        task = self.service.operation(USER, SCOPE, version.id, "delivery",
                                      {"target": {
                                          "team_name": "team",
                                          "region_name": "region"
                                      }})
        gateway = DeliveryGateway()
        with mock.patch.object(gateway, "source", side_effect=AssertionError("New versions must not read live configuration")):
            manifest, _ = gateway.installation_manifest(task)
        variable = manifest["apps"][0]["service_env_map_list"][1]
        self.assertEqual(variable["attr_value"], "$SOURCE_VALUE")
        self.assertNotIn("required_on_install", variable)
        self.assertNotIn("encrypted_environment", manifest)

    def test_legacy_installation_recovers_automatically_cleared_environment(self):
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        version = self.create_version(PAYLOAD)
        version.manifest.pop("encrypted_environment", None)
        variable = version.manifest["apps"][0]["service_env_map_list"][1]
        variable.update(attr_value="", is_sensitive=True, required_on_install=True)
        version.save()
        task = self.service.operation(USER, SCOPE, version.id, "delivery",
                                      {"target": {
                                          "team_name": "team",
                                          "region_name": "region"
                                      }})
        source = copy.deepcopy(SOURCE)
        source["apps"][0]["service_env_map_list"][1]["attr_value"] = "$SOURCE_VALUE"
        gateway = DeliveryGateway()
        with mock.patch.object(gateway, "source", return_value=(source, "App")):
            manifest, _ = gateway.installation_manifest(task)
        self.assertEqual(manifest["apps"][0]["service_env_map_list"][1]["attr_value"], "$SOURCE_VALUE")
        self.assertNotIn("required_on_install", manifest["apps"][0]["service_env_map_list"][1])

    def test_legacy_delivery_task_reaches_existing_installer_without_environment_input(self):
        import sys
        import types
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        version = self.create_version(PAYLOAD)
        version.manifest.pop("encrypted_environment", None)
        version.manifest["apps"][0]["service_env_map_list"][1].update(attr_value="",
                                                                      is_sensitive=True,
                                                                      required_on_install=True)
        version.save()
        task = self.service.operation(USER, SCOPE, version.id, "delivery",
                                      {"target": {
                                          "team_name": "team",
                                          "region_name": "region",
                                          "app_name": "Delivered App"
                                      }})
        source = copy.deepcopy(SOURCE)
        source["apps"][0]["service_env_map_list"][1]["attr_value"] = "$SOURCE_VALUE"
        main = types.ModuleType("www.models.main")
        for name in ("Tenants", "ServiceGroup", "Users", "TenantServiceGroup"):
            setattr(main, name, mock.Mock())
        tenant = SimpleNamespace(tenant_id="target-team-id", tenant_name="team", enterprise_id="enterprise")
        region = SimpleNamespace(region_name="region")
        target_app = SimpleNamespace(ID=42)
        main.Tenants.objects.get.return_value = tenant
        main.Users.objects.get.return_value = USER
        main.ServiceGroup.objects.filter.return_value.first.return_value = None
        main.ServiceGroup.objects.get.return_value = target_app
        main.TenantServiceGroup.objects.filter.return_value.first.return_value = None
        models_main = types.ModuleType("console.models.main")
        models_main.RegionConfig = mock.Mock()
        models_main.RegionConfig.objects.get.return_value = region
        group_module = types.ModuleType("console.services.group_service")
        group_module.group_service = mock.Mock()
        group_module.group_service.create_app.return_value = {"group_id": 42}
        market_module = types.ModuleType("console.services.market_app_service")
        market_module.market_app_service = mock.Mock()
        market_module.market_app_service._extract_event_ids.return_value = ["deploy-event"]
        upgrade = types.ModuleType("console.services.market_app.app_upgrade")
        upgrade.AppUpgrade = mock.Mock()
        installer = upgrade.AppUpgrade.return_value
        installer.new_app.components.return_value = [SimpleNamespace(component=SimpleNamespace(component_id="new-web"))]
        preflight = types.ModuleType("console.services.market_app_preflight_service")
        preflight.market_install_preflight_service = mock.Mock()
        preflight.market_install_preflight_service.run.return_value = {"should_block": False}
        store = types.ModuleType("console.appstore.appstore")
        store.app_store = mock.Mock()
        store.app_store.get_app_hub_info.return_value = {}
        modules = {
            "www.models.main": main,
            "console.models.main": models_main,
            "console.services.group_service": group_module,
            "console.services.market_app_service": market_module,
            "console.services.market_app.app_upgrade": upgrade,
            "console.services.market_app_preflight_service": preflight,
            "console.appstore.appstore": store
        }
        gateway = DeliveryGateway()
        service = DeliveryService(models=models, gateway=gateway)
        with mock.patch.dict(sys.modules, modules), mock.patch.object(gateway, "source", return_value=(source, "App")):
            service.advance(task.id)
        task.refresh_from_db()
        self.assertEqual(task.status, "running")
        self.assertEqual(task.error, "")
        self.assertEqual(task.result["app_id"], "42")
        self.assertEqual(task.result["service_ids"], ["new-web"])
        self.assertEqual(task.result["event_ids"], ["deploy-event"])
        group_module.group_service.create_app.assert_called_once()
        installer.install.assert_called_once_with()
        args = upgrade.AppUpgrade.call_args
        self.assertTrue(args.kwargs["is_deploy"])
        self.assertEqual(args.args[7]["apps"][0]["service_env_map_list"][1]["attr_value"], "$SOURCE_VALUE")
        self.assertNotIn("required_on_install", args.args[7]["apps"][0]["service_env_map_list"][1])
        self.assertNotIn("encrypted_environment", args.args[7])
        self.assertNotIn("environment", task.payload)
        source["apps"][0]["service_env_map_list"][1]["attr_value"] = ""
        empty_task = self.service.operation(
            USER, SCOPE, version.id, "delivery",
            {"target": {
                "team_name": "team",
                "region_name": "region",
                "app_name": "Empty defaults"
            }})
        with mock.patch.dict(sys.modules, modules), mock.patch.object(gateway, "source", return_value=(source, "App")):
            service.advance(empty_task.id)
        empty_task.refresh_from_db()
        self.assertEqual(empty_task.status, "running")
        self.assertEqual(empty_task.error, "")
        self.assertEqual(upgrade.AppUpgrade.call_args.args[7]["apps"][0]["service_env_map_list"][1]["attr_value"], "")

    def test_environment_names_and_scaling_are_server_validated(self):
        invalid = copy.deepcopy(PAYLOAD)
        invalid["component_overrides"][0]["service_env_map_list"].pop()
        with self.assertRaises(DeliveryError):
            prepare(SOURCE, invalid, "template")
        invalid = copy.deepcopy(PAYLOAD)
        invalid["component_overrides"][0]["extend_method_map"]["max_node"] = 0
        with self.assertRaises(DeliveryError):
            prepare(SOURCE, invalid, "template")

    def test_source_baseline_excludes_overrides_and_detects_ports(self):
        version = self.publish()
        self.assertEqual(compare(version.source_baseline, baseline(SOURCE))["status"], "unchanged")
        changed = copy.deepcopy(SOURCE)
        changed["apps"][0]["port_map_list"][0]["container_port"] = 81
        self.assertEqual(compare(version.source_baseline, baseline(changed))["status"], "changed")

    def test_failed_sync_can_resume_without_repeating_completed_items(self):
        job = self.service.start(USER, SCOPE, PAYLOAD, "request-1")
        self.gateway.fail = True
        self.service.advance(job.id)
        job.refresh_from_db()
        self.assertEqual(job.status, "failed")
        with self.assertRaises(DeliveryError):
            self.service.publish(USER, SCOPE, job.id)
        self.gateway.fail = False
        self.service.retry(SCOPE, job.id)
        self.service.advance(job.id)
        self.service.advance(job.id)
        self.service.publish(USER, SCOPE, job.id)

    def test_scope_and_deleted_version_cannot_be_bypassed(self):
        version = self.publish()
        with self.assertRaises(DeliveryError):
            self.service.publish(USER, {**SCOPE, "team_name": "other"}, version.sync_id)
        self.service.delete(USER, SCOPE, version.id)
        version.refresh_from_db()
        self.assertIsNotNone(version.deleted_at)
        self.assertEqual(models.DeliveryTemplateVersion.objects.count(), 1)
        with self.assertRaises(DeliveryError):
            self.service.operation(USER, SCOPE, version.id, "offline", {})

    def test_export_does_not_require_listing_and_tracks_real_result(self):
        version = self.publish()
        task = self.service.operation(USER, SCOPE, version.id, "offline", {}, "export-1")
        self.service.advance(task.id)
        self.service.advance(task.id)
        task.refresh_from_db()
        self.assertEqual(task.status, "succeeded")
        self.assertEqual(models.DeliveryListingRequest.objects.count(), 0)

    def test_approval_is_separate_from_catalog_publication(self):
        version = self.publish()
        listing = self.service.listing(USER, SCOPE, version.id, {"reason": "Release", "destination": {"type": "local"}})
        self.service.review(USER, listing.id, "approved", "", admin=True)
        listing.refresh_from_db()
        self.assertEqual(listing.status, "approved")
        self.assertNotEqual(listing.publication_status, "published")
        self.service.advance(listing.publication_task_id)
        listing.refresh_from_db()
        self.assertEqual(listing.publication_status, "publishing")
        self.service.advance(listing.publication_task_id)
        listing.refresh_from_db()
        self.assertEqual(listing.publication_status, "published")

    def test_request_deduplication_and_test_install_records_are_distinct(self):
        version = self.publish()
        data = {"target": {"team_name": "team", "region_name": "region", "app_name": "Installed"}}
        task = self.service.operation(USER, SCOPE, version.id, "test", data, "install-1")
        duplicate = self.service.operation(USER, SCOPE, version.id, "test", data, "install-1")
        self.assertEqual(task.id, duplicate.id)
        self.service.advance(task.id)
        self.service.advance(task.id)
        task.refresh_from_db()
        self.assertEqual(task.kind, "test")
        self.assertEqual(task.result["app_id"], "target-app")

    def test_cancelled_candidate_never_becomes_a_version(self):
        task = self.service.start(USER, SCOPE, PAYLOAD, "cancel-1")
        self.service.cancel(SCOPE, task.id)
        self.service.advance(task.id)
        with self.assertRaises(DeliveryError):
            self.service.publish(USER, SCOPE, task.id)
        self.assertEqual(models.DeliveryTemplateVersion.objects.count(), 0)

    def test_other_enterprise_cannot_mutate_versions(self):
        version = self.publish()
        other = SimpleNamespace(user_id=1, enterprise_id="other", nick_name="Other")
        for action in [
                lambda: self.service.delete(other, SCOPE, version.id),
                lambda: self.service.listing(other, SCOPE, version.id, {"reason": "Release"}),
                lambda: self.service.operation(other, SCOPE, version.id, "offline", {})
        ]:
            with self.assertRaises(DeliveryError):
                action()

    def test_renaming_new_version_keeps_the_template_identity(self):
        first = self.publish()
        task = self.service.start(USER, SCOPE, {**PAYLOAD, "template_name": "Renamed", "version": "1.1.0"}, "rename-1")
        self.service.advance(task.id)
        self.service.advance(task.id)
        second = self.service.publish(USER, SCOPE, task.id)
        self.assertEqual(first.template_id, second.template_id)
        self.assertEqual(models.DeliveryTemplate.objects.count(), 1)

    def test_daemonset_vm_and_zero_resources_keep_their_own_semantics(self):
        daemonset = copy.deepcopy(SOURCE)
        daemonset["apps"][0]["extend_method"] = "daemonset"
        manifest = prepare(daemonset, PAYLOAD, "template")
        self.assertNotIn("min_node", manifest["apps"][0]["extend_method_map"])
        self.assertEqual(manifest["apps"][0]["extend_method_map"]["container_cpu"], 0)
        vm = copy.deepcopy(SOURCE)
        vm["apps"][0]["extend_method"] = "vm"
        vm["apps"][0]["vm"] = {"disk_layout": []}
        payload = copy.deepcopy(PAYLOAD)
        payload["component_overrides"][0].pop("extend_method_map")
        self.assertEqual(prepare(vm, payload, "template")["apps"][0]["vm"], {"disk_layout": []})

    def test_unbuilt_selected_component_is_rejected_without_requiring_a_snapshot(self):
        source = copy.deepcopy(SOURCE)
        source["apps"][0]["delivery_available"] = False
        with self.assertRaises(DeliveryError):
            prepare(source, PAYLOAD, "template")

    def test_sensitive_changes_detected_but_values_and_transport_credentials_not_returned(self):
        from console.services.delivery_manifest import public_manifest
        changed = copy.deepcopy(SOURCE)
        changed["apps"][0]["service_env_map_list"][1]["attr_value"] = "test-placeholder"
        public = public_manifest(changed)
        self.assertEqual(public["apps"][0]["service_env_map_list"][1]["attr_value"], "")
        self.assertEqual(compare(baseline(SOURCE), baseline(changed))["status"], "changed")
        public = public_manifest({"service_image": {"hub_password": "test-placeholder"}})
        self.assertEqual(public, {})

    def test_installation_parameters_are_encrypted_and_not_exposed_as_task_data(self):
        from console.services.delivery_credentials import seal, open_environment
        environment = {"web": {"PASSWORD": "test-placeholder"}}
        encrypted = seal(environment)
        self.assertNotIn("test-placeholder", encrypted)
        self.assertEqual(open_environment(encrypted), environment)
        version = self.publish()
        task = self.service.operation(USER, SCOPE, version.id, "delivery", {"encrypted_environment": encrypted})
        self.assertNotIn("encrypted_environment", self.service.task_data(task))

    def test_review_reject_requires_reason_and_admin_flag(self):
        version = self.publish()
        listing = self.service.listing(USER, SCOPE, version.id, {"reason": "Release"})
        with self.assertRaises(DeliveryError):
            self.service.review(USER, listing.id, "approved", "", admin=False)
        with self.assertRaises(DeliveryError):
            self.service.review(USER, listing.id, "rejected", "", admin=True)
        self.service.review(USER, listing.id, "rejected", "Revise", admin=True)
        retry = self.service.listing(USER, SCOPE, version.id, {"reason": "Revised"})
        self.assertNotEqual(listing.id, retry.id)

    def test_different_destinations_have_independent_listing_requests(self):
        version = self.publish()
        first = self.service.listing(USER, SCOPE, version.id, {"reason": "Catalog", "destination": {"type": "local"}})
        second = self.service.listing(USER, SCOPE, version.id, {
            "reason": "Store",
            "destination": {
                "type": "market",
                "market_id": "store"
            }
        })
        self.assertNotEqual(first.id, second.id)

    def test_deleting_version_cancels_pending_review_but_preserves_tasks_and_audit(self):
        version = self.publish()
        listing = self.service.listing(USER, SCOPE, version.id, {"reason": "Release"})
        export = self.service.operation(USER, SCOPE, version.id, "offline", {})
        self.service.delete(USER, SCOPE, version.id)
        listing.refresh_from_db()
        export.refresh_from_db()
        self.assertEqual(listing.status, "cancelled")
        self.assertEqual(export.version_id, version.id)
        self.assertEqual(models.DeliveryListingRequest.objects.count(), 1)

    def test_http_status_read_does_not_advance_jobs_and_admin_identity_is_server_derived(self):
        import sys
        from unittest import mock
        from rest_framework.views import APIView
        from rest_framework.permissions import IsAuthenticated
        from rest_framework.test import APIRequestFactory, force_authenticate
        import types

        class Base(APIView):
            authentication_classes = []
            permission_classes = [IsAuthenticated]

            def initial(inner, request, *args, **kwargs):
                super(Base, inner).initial(request, *args, **kwargs)
                inner.user = request.user
                inner.is_enterprise_admin = False

        base = types.ModuleType("console.views.base")
        base.JWTAuthApiView = Base
        from www.utils.return_message import get_exception_message
        message = types.ModuleType("www.utils.return_message")
        message.get_exception_message = get_exception_message
        message.general_message = lambda code, msg, show, **kwargs: {"code": code, "msg_show": show, "data": kwargs}
        with mock.patch.dict(sys.modules, {"console.views.base": base, "www.utils.return_message": message}):
            path = Path(__file__).parents[1] / "views/delivery_templates.py"
            view_spec = importlib.util.spec_from_file_location("isolated_delivery_views", path)
            views = importlib.util.module_from_spec(view_spec)
            view_spec.loader.exec_module(views)
        task = self.service.start(USER, SCOPE, PAYLOAD, "http-1")
        factory = APIRequestFactory()
        user = SimpleNamespace(**USER.__dict__, is_authenticated=True)
        request = factory.get("/sync/" + str(task.id))
        force_authenticate(request, user=user)
        with mock.patch.object(views, "DeliveryService", return_value=self.service), \
             mock.patch.object(views, "start_delivery_worker"), \
             mock.patch.object(views.DeliverySyncTaskView, "scope", return_value=SCOPE):
            response = views.DeliverySyncTaskView.as_view()(request, team_name="team", app_id="123", task_id=str(task.id))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.gateway.calls, [])
        request = factory.post("/review", {"decision": "approved", "is_enterprise_admin": True}, format="json")
        force_authenticate(request, user=user)
        with mock.patch.object(views, "DeliveryService", return_value=self.service), mock.patch.object(
                views, "start_delivery_worker"):
            response = views.DeliveryReviewView.as_view()(request, enterprise_id="enterprise", request_id=str(task.id))
        self.assertEqual(response.status_code, 403)

    def test_online_catalog_waits_for_real_artifact_sync_before_publishing(self):
        version = self.publish()
        listing = self.service.listing(USER, SCOPE, version.id, {
            "reason": "Release",
            "destination": {
                "type": "market",
                "market_id": "store"
            }
        })
        self.assertEqual(listing.status, "not_required")
        listing.refresh_from_db()
        self.service.advance(listing.publication_task_id)
        listing.refresh_from_db()
        self.assertEqual(listing.publication_status, "publishing")
        self.service.advance(listing.publication_task_id)
        listing.refresh_from_db()
        self.assertEqual(listing.publication_status, "published")

    def test_source_url_configuration_is_retained_without_install_time_parameters(self):
        source = copy.deepcopy(SOURCE)
        source["apps"][0]["service_env_map_list"][0] = {
            "attr_name": "DATABASE_URL",
            "attr_value": "https://test-user:test-placeholder@example.test/db"
        }
        payload = copy.deepcopy(PAYLOAD)
        payload["component_overrides"][0]["service_env_map_list"][0] = {"attr_name": "DATABASE_URL", "attr_value": ""}
        manifest = prepare(source, payload, "template")
        variable = manifest["apps"][0]["service_env_map_list"][0]
        self.assertEqual(variable["attr_value"], source["apps"][0]["service_env_map_list"][0]["attr_value"])
        self.assertNotIn("required_on_install", variable)

    def test_legacy_slug_cannot_produce_an_incomplete_successful_template(self):
        source = copy.deepcopy(SOURCE)
        source["apps"][0]["delivered_type"] = "slug"
        with self.assertRaisesRegex(DeliveryError, "镜像构建"):
            prepare(source, PAYLOAD, "template")

    def test_target_team_requires_create_permission_and_completed_publication(self):
        import sys
        import types
        from unittest import mock
        from console.services import delivery_access
        version = self.publish()
        target = {"team_name": "other-team", "region_name": "region", "app_name": "Installed"}
        main = types.ModuleType("www.models.main")
        main.TenantRegionInfo = mock.Mock()
        main.TenantRegionInfo.objects.filter.return_value.exists.return_value = True
        with mock.patch.dict(sys.modules, {"www.models.main": main}), \
             mock.patch.object(delivery_access, "team_access", return_value=SimpleNamespace(tenant_id="target-id")) as access:
            with self.assertRaises(DeliveryError):
                delivery_access.target_access(USER, target, SCOPE, version, "delivery")
            access.assert_called_with(USER, "other-team", 300001, admin=False)
            listing = self.service.listing(USER, SCOPE, version.id, {"reason": "Release"})
            self.service.review(USER, listing.id, "approved", "", admin=True)
            with self.assertRaises(DeliveryError):
                delivery_access.target_access(USER, target, SCOPE, version, "delivery")
            listing.refresh_from_db()
            self.service.advance(listing.publication_task_id)
            with self.assertRaises(DeliveryError):
                delivery_access.target_access(USER, target, SCOPE, version, "delivery")
            self.service.advance(listing.publication_task_id)
            delivery_access.target_access(USER, target, SCOPE, version, "delivery")
            with self.assertRaises(DeliveryError):
                delivery_access.target_access(USER, target, SCOPE, version, "test", admin=False)

    def test_actual_artifact_gateway_copies_retained_output_without_reading_source_app(self):
        import sys
        import types
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        version = self.publish()
        task = models.DeliveryTask.objects.create(template=version.template,
                                                  version=version,
                                                  kind="catalog_publish",
                                                  actor_id=USER.user_id,
                                                  actor_name=USER.nick_name,
                                                  request_key="gateway-test",
                                                  payload={"destination": {
                                                      "type": "market",
                                                      "market_id": "store"
                                                  }},
                                                  result={"market_app_id": "remote-app"})
        item = models.DeliveryTaskItem.objects.create(task=task, key="web", component=version.manifest["apps"][0])
        app = types.ModuleType("console.services.app")
        app.app_market_service = mock.Mock()
        store = types.ModuleType("console.appstore.appstore")
        store.app_store = mock.Mock()
        store.app_store.get_app_hub_info.return_value = {
            "hub_url": "registry.test",
            "hub_user": "test-user",
            "hub_password": "test-placeholder"
        }
        store.app_store.get_slug_hub_info.return_value = {}
        api = mock.Mock()
        api.share_delivery_artifact.return_value = (None, {
            "bean": {
                "share_id": "remote-job",
                "image_name": "market.test/web:1"
            }
        })
        gateway = DeliveryGateway()
        with mock.patch.dict(sys.modules, {"console.services.app": app, "console.appstore.appstore": store}), \
             mock.patch.object(gateway, "region_api", return_value=api):
            result = gateway.dispatch_catalog_artifact(task, item)
        body = api.share_delivery_artifact.call_args.args[2]
        self.assertEqual(body["source_image"], "registry.test/frozen:build-1")
        self.assertEqual(body["version"], "1.0.0")
        self.assertNotIn("hub_password", result)
        self.assertEqual(result["share_id"], "remote-job")

    def test_source_comparison_ignores_variable_order_but_preserves_resource_content(self):
        reordered = copy.deepcopy(SOURCE)
        reordered["apps"][0]["service_env_map_list"].reverse()
        self.assertEqual(compare(baseline(SOURCE), baseline(reordered))["status"], "unchanged")
        reordered["apps"][0]["extend_method_map"]["container_cpu"] = 1500
        self.assertEqual(compare(baseline(SOURCE), baseline(reordered))["status"], "changed")

    def test_retirement_before_listing_lock_does_not_create_a_pending_request(self):
        from unittest import mock
        from django.utils import timezone
        stale_version = self.publish()
        models.DeliveryTemplateVersion.objects.filter(pk=stale_version.pk).update(deleted_at=timezone.now(),
                                                                                  deleted_by="First actor")
        # Model a read completed before another transaction retired the version.
        with mock.patch.object(self.service.repo, "version", return_value=stale_version):
            with self.assertRaises(DeliveryError):
                self.service.listing(USER, SCOPE, stale_version.id, {"reason": "Release"})
        self.assertEqual(models.DeliveryListingRequest.objects.count(), 0)

    def test_concurrent_delete_preserves_the_first_retirement_actor(self):
        from unittest import mock
        from django.utils import timezone
        stale_version = self.publish()
        retired_at = timezone.now()
        models.DeliveryTemplateVersion.objects.filter(pk=stale_version.pk).update(deleted_at=retired_at,
                                                                                  deleted_by="First actor")
        with mock.patch.object(self.service.repo, "version", return_value=stale_version):
            with self.assertRaises(DeliveryError):
                self.service.delete(USER, SCOPE, stale_version.id)
        stale_version.refresh_from_db()
        self.assertEqual(stale_version.deleted_by, "First actor")
        self.assertEqual(stale_version.deleted_at, retired_at)

    def test_empty_application_source_does_not_call_a_nonempty_component_endpoint(self):
        import json
        import sys
        import types
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        main = types.ModuleType("www.models.main")
        main.Tenants = mock.Mock()
        main.Tenants.objects.get.return_value = SimpleNamespace(tenant_name="team", tenant_id="tenant")
        main.ServiceGroup = mock.Mock()
        main.ServiceGroup.objects.filter.return_value.first.return_value = SimpleNamespace(
            ID=123, group_name="Empty application", governance_mode="KUBERNETES_NATIVE_SERVICE")
        main.ServiceGroupRelation = mock.Mock()
        main.ServiceGroupRelation.objects.filter.return_value.values_list.return_value = []
        shared = types.ModuleType("console.services.share_services")
        shared.share_service = mock.Mock()
        shared.share_service.query_share_service_info.return_value = []
        shared.share_service.get_group_services_used_plugins.return_value = []
        shared.share_service.get_k8s_resources.return_value = []
        shared.share_service.config_groups.return_value = []
        shared.share_service._list_http_ingresses.return_value = []
        encoder = types.ModuleType("console.services.app_import_and_export_service")
        encoder.MyEncoder = json.JSONEncoder
        gateway, api = DeliveryGateway(), mock.Mock()
        api.get_team_services_deploy_version.return_value = (None, {"list": None})
        modules = {
            "www.models.main": main,
            "console.services.share_services": shared,
            "console.services.app_import_and_export_service": encoder
        }
        with mock.patch.dict(sys.modules, modules), mock.patch.object(gateway, "region_api", return_value=api):
            manifest, name = gateway.source(SCOPE)
        self.assertEqual(manifest["apps"], [])
        self.assertEqual(name, "Empty application")
        api.get_team_services_deploy_version.assert_not_called()

    def test_platform_plugin_source_preserves_resources_without_database_metadata(self):
        import datetime
        import json
        import sys
        import types
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        main = types.ModuleType("www.models.main")
        main.Tenants = mock.Mock()
        main.Tenants.objects.get.return_value = SimpleNamespace(tenant_name="team", tenant_id="tenant")
        main.ServiceGroup = mock.Mock()
        main.ServiceGroup.objects.filter.return_value.first.return_value = SimpleNamespace(
            ID=123, group_name="Platform plugin", governance_mode="KUBERNETES_NATIVE_SERVICE")
        main.ServiceGroupRelation = mock.Mock()
        main.ServiceGroupRelation.objects.filter.return_value.values_list.return_value = []
        shared = types.ModuleType("console.services.share_services")
        shared.share_service = mock.Mock()
        shared.share_service.query_share_service_info.return_value = []
        shared.share_service.get_group_services_used_plugins.return_value = []
        resources = [{"ID": 7, "app_id": "123", "name": "plugin-account", "kind": "ServiceAccount",
                      "content": "apiVersion: v1\nkind: ServiceAccount\nmetadata:\n  name: plugin-account\n",
                      "create_time": datetime.datetime(2026, 11, 24), "update_time": datetime.datetime(2026, 11, 24),
                      "state": 1, "error_overview": ""},
                     {"ID": 8, "name": "platform-plugin", "kind": "RBDPlugin", "content": "kind: RBDPlugin\n",
                      "create_time": datetime.datetime(2026, 11, 24)}]
        shared.share_service.get_k8s_resources.return_value = resources
        shared.share_service.config_groups.return_value = []
        shared.share_service._list_http_ingresses.return_value = []
        encoder = types.ModuleType("console.services.app_import_and_export_service")
        encoder.MyEncoder = json.JSONEncoder
        modules = {"www.models.main": main, "console.services.share_services": shared,
                   "console.services.app_import_and_export_service": encoder}
        with mock.patch.dict(sys.modules, modules):
            manifest, name = DeliveryGateway().source(SCOPE)
        self.assertEqual(name, "Platform plugin")
        self.assertEqual(manifest["k8s_resources"], [
            {key: resource[key] for key in ("name", "kind", "content")} for resource in resources])
        self.assertIsInstance(resources[0]["create_time"], datetime.datetime)

    def test_direct_creation_saves_fixed_artifacts_without_a_sync_job(self):
        version = self.create_version(PAYLOAD, "direct-1")
        self.assertEqual(version.manifest["apps"][0]["share_image"], "registry.test/source:web-build-1")
        self.assertEqual(models.DeliveryTask.objects.count(), 0)
        self.assertEqual(self.gateway.calls, [])
        self.assertIsNone(version.sync_id)
        duplicate = self.create_version(PAYLOAD, "direct-1")
        self.assertEqual(duplicate.id, version.id)

    def test_long_release_notes_and_template_metadata_are_preserved(self):
        notes = "新增功能与修复记录\n" * 300
        version = self.create_version(
            {
                **PAYLOAD, "description": notes,
                "template_description": "应用用途简介",
                "logo": "/media/uploads/app.png"
            }, "metadata-1")
        self.assertEqual(version.description, notes)
        self.assertEqual(version.manifest["annotations"]["describe"], "应用用途简介")
        self.assertEqual(version.manifest["annotations"]["version_info"], notes)
        self.assertEqual(self.service.version_data(version)["logo"], "/media/uploads/app.png")

    def test_metadata_edit_does_not_rewrite_existing_version(self):
        version = self.create_version(PAYLOAD, "edit-1")
        before = copy.deepcopy(version.manifest)
        self.service.update_metadata(USER, SCOPE, {
            "template_name": "New name",
            "template_description": "New overview",
            "logo": "/media/uploads/new.png"
        })
        version.refresh_from_db()
        self.assertEqual(version.manifest, before)
        self.assertEqual(self.service.list(SCOPE)["template"]["name"], "New name")
        self.assertEqual(models.DeliveryTask.objects.count(), 0)

    def test_local_catalog_sync_starts_only_after_review(self):
        version = self.create_version(PAYLOAD, "review-sync-1")
        listing = self.service.listing(USER, SCOPE, version.id, {"reason": "Release"})
        self.assertEqual(self.gateway.calls, [])
        self.service.review(USER, listing.id, "approved", "", admin=True)
        listing.refresh_from_db()
        self.assertEqual(self.gateway.calls, [])
        self.service.advance(listing.publication_task_id)
        listing.refresh_from_db()
        self.assertEqual(listing.publication_status, "publishing")
        self.assertEqual(self.gateway.calls, ["build-1"])
        self.service.advance(listing.publication_task_id)
        listing.refresh_from_db()
        self.assertEqual(listing.publication_status, "published")

    def test_online_market_publishes_without_review_or_fabricated_audit(self):
        version = self.create_version(PAYLOAD)
        listing = self.service.listing(USER, SCOPE, version.id, {
            "destination": {"type": "market", "market_id": "store"}})
        self.assertEqual(listing.status, "not_required")
        self.assertEqual(listing.publication_status, "publishing")
        self.assertIsNone(listing.reviewed_at)
        self.assertEqual(listing.reviewer_name, "")
        self.assertEqual(listing.publication_task.actor_id, USER.user_id)
        self.assertFalse(self.service.listing_data(listing)["review_required"])
        with self.assertRaises(DeliveryError):
            self.service.review(USER, listing.id, "approved", "", admin=True)
        with self.assertRaises(DeliveryError):
            self.service.listing(USER, SCOPE, version.id, {"destination": listing.destination})
        self.service.advance(listing.publication_task_id)
        self.service.advance(listing.publication_task_id)
        listing.refresh_from_db()
        self.assertEqual(listing.publication_status, "published")
        self.assertEqual(listing.status, "not_required")
        self.assertIsNone(listing.reviewed_at)

    def test_market_authorization_matches_legacy_status_token_and_write_rules(self):
        import sys
        import types
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        app = types.ModuleType("console.services.app")
        app.app_market_service = mock.Mock()
        market = SimpleNamespace(access_key="$MARKET_ACCESS_KEY")
        gateway = DeliveryGateway()
        with mock.patch.dict(sys.modules, {"console.services.app": app}), \
                mock.patch("console.utils.offline.is_cloud_market_disabled", return_value=False):
            for info, key in [({"status": 1, "access_actions": ["ReadInstall", "OnlyRead"]}, "$MARKET_ACCESS_KEY"),
                              ({"status": 0, "access_actions": ["Write"]}, "$MARKET_ACCESS_KEY"),
                              ({"status": 1, "access_actions": ["Write"]}, "")]:
                market.access_key = key
                app.app_market_service.get_app_market.return_value = info, market
                with self.assertRaises(DeliveryError):
                    gateway.validate_market("enterprise", "store", 1)
            market.access_key = "$MARKET_ACCESS_KEY"
            app.app_market_service.get_app_market.return_value = {"status": 1, "access_actions": ["Write"]}, market
            self.assertIs(gateway.validate_market("enterprise", "store", 1), market)
            app.app_market_service.get_app_market.assert_called_with(
                "enterprise", "store", user_id="1", extend="true", raise_exception=True)

    def test_unauthorized_online_market_does_not_create_a_publication_task(self):
        from unittest import mock
        version = self.create_version(PAYLOAD)
        with mock.patch.object(self.gateway, "validate_market", side_effect=DeliveryError("没有发布权限", 403)):
            with self.assertRaises(DeliveryError):
                self.service.listing(USER, SCOPE, version.id, {"destination": {"type": "market", "market_id": "readonly"}})
        self.assertEqual(models.DeliveryListingRequest.objects.count(), 0)
        self.assertEqual(models.DeliveryTask.objects.count(), 0)

    def test_legacy_pending_online_request_can_resume_direct_sync_without_an_admin(self):
        version = self.create_version(PAYLOAD)
        listing = models.DeliveryListingRequest.objects.create(
            version=version, destination={"type": "market", "market_id": "store"}, reason="Old request",
            applicant_id=USER.user_id, applicant_name="Publisher")
        resumed = self.service.listing(USER, SCOPE, version.id, {"destination": listing.destination})
        self.assertEqual(resumed.id, listing.id)
        self.assertEqual(resumed.status, "not_required")
        self.assertIsNotNone(resumed.publication_task_id)
        self.assertIsNone(resumed.reviewed_at)

    def test_direct_version_can_install_and_export_without_listing(self):
        version = self.create_version(PAYLOAD, "private-use-1")
        install = self.service.operation(USER, SCOPE, version.id, "delivery",
                                         {"target": {
                                             "team_name": "team",
                                             "region_name": "region",
                                             "app_name": "Private"
                                         }})
        export = self.service.operation(USER, SCOPE, version.id, "offline", {"format": "docker-compose"})
        self.assertEqual(install.kind, "delivery")
        self.assertEqual(self.service.task_data(export)["export_format"], "docker-compose")
        self.assertEqual(models.DeliveryListingRequest.objects.count(), 0)
        with self.assertRaises(DeliveryError):
            self.service.operation(USER, SCOPE, version.id, "offline", {"format": "unsupported"})

    def test_export_reuses_active_format_and_retains_completed_records(self):
        version = self.create_version(PAYLOAD)
        first = self.service.operation(USER, SCOPE, version.id, "offline", {"format": "helm-chart"}, "export-one")
        second = self.service.operation(USER, SCOPE, version.id, "offline", {"format": "helm-chart"}, "export-two")
        self.assertEqual(first.id, second.id)
        different = self.service.operation(USER, SCOPE, version.id, "offline", {"format": "docker-compose"})
        self.assertNotEqual(first.id, different.id)
        self.service.advance(first.id)
        self.service.advance(first.id)
        first.refresh_from_db()
        self.assertTrue(self.service.task_data(first)["download_url"])
        next_export = self.service.operation(USER, SCOPE, version.id, "offline", {"format": "helm-chart"}, "export-three")
        self.assertNotEqual(first.id, next_export.id)
        self.assertEqual(version.tasks.filter(kind="offline").count(), 3)
        with self.assertRaises(DeliveryError):
            self.service.operation(USER, SCOPE, version.id, "offline", {"format": "docker-compose"}, "export-one")

    def test_local_catalog_gateway_publishes_copied_artifacts_and_frozen_metadata(self):
        import sys
        import types
        import json
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        version = self.create_version({**PAYLOAD, "logo": "/uploads/logo.png", "template_description": "Application summary"})
        task = models.DeliveryTask.objects.create(template=version.template,
                                                  version=version,
                                                  kind="catalog_publish",
                                                  actor_id=1,
                                                  actor_name="Reviewer",
                                                  request_key="local-catalog",
                                                  payload={"destination": {
                                                      "type": "local"
                                                  }})
        models.DeliveryTaskItem.objects.create(task=task,
                                               key="web",
                                               component=version.manifest["apps"][0],
                                               result={"image_name": "catalog.test/web:1.0.0"},
                                               status="succeeded")
        main, app = types.ModuleType("console.models.main"), types.ModuleType("console.services.app")
        main.RainbondCenterApp = mock.Mock()
        main.RainbondCenterAppVersion = mock.Mock()
        app.app_market_service = mock.Mock()
        with mock.patch.dict(sys.modules, {"console.models.main": main, "console.services.app": app}), \
                mock.patch.object(DeliveryGateway, "sync_market_metadata", return_value={
                    "name": "App", "logo": "", "desc": "", "introduction": ""}):
            result = DeliveryGateway().publish_catalog(task)
        saved = main.RainbondCenterAppVersion.objects.update_or_create.call_args.kwargs["defaults"]
        self.assertEqual(saved["template_type"], "application_template")
        manifest = json.loads(saved["app_template"])
        self.assertEqual(manifest["apps"][0]["share_image"], "catalog.test/web:1.0.0")
        self.assertEqual(result["published_manifest"]["apps"][0]["share_image"], "catalog.test/web:1.0.0")
        metadata = main.RainbondCenterApp.objects.update_or_create.call_args.kwargs["defaults"]
        self.assertEqual(metadata["pic"], "/uploads/logo.png")
        self.assertEqual(metadata["describe"], "Application summary")
        self.assertEqual(version.manifest["apps"][0]["share_image"], "registry.test/source:web-build-1")
        app.app_market_service.create_market_app_model_version.assert_not_called()

    def test_export_gateway_preserves_selected_formats_and_existing_image_references(self):
        import sys
        import types
        import json
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        version = self.create_version(PAYLOAD)
        encoder = types.ModuleType("console.services.app_import_and_export_service")
        encoder.export_service = mock.Mock()
        encoder.export_service._AppExportService__normalize_export_template.side_effect = copy.deepcopy
        store = types.ModuleType("console.appstore.appstore")
        store.app_store = mock.Mock()
        store.app_store.get_app_hub_info.return_value = {}
        gateway, api = DeliveryGateway(), mock.Mock()
        modules = {"console.services.app_import_and_export_service": encoder, "console.appstore.appstore": store}
        with mock.patch.dict(sys.modules, modules), mock.patch.object(gateway, "region_api", return_value=api):
            for format_name in ("rainbond-app", "docker-compose", "helm-chart", "slug"):
                task = self.service.operation(USER, SCOPE, version.id, "offline", {"format": format_name})
                gateway.export(task)
                body = api.export_app.call_args.args[2]
                self.assertEqual(body["format"], format_name)
                manifest = json.loads(body["group_metadata"])
                self.assertEqual(manifest["apps"][0]["share_image"], "registry.test/source:web-build-1")
                self.assertEqual(manifest["helm_chart"]["image_handle"], "image_save")

    def test_install_manifest_uses_private_artifact_until_cross_team_publication(self):
        from console.services.delivery_gateway import DeliveryGateway
        version = self.create_version(PAYLOAD)
        task = self.service.operation(USER, SCOPE, version.id, "delivery",
                                      {"target": {
                                          "team_name": "team",
                                          "region_name": "region"
                                      }})
        gateway = DeliveryGateway()
        self.assertEqual(gateway.installation_manifest(task)[0]["apps"][0]["share_image"], "registry.test/source:web-build-1")
        listing = self.service.listing(USER, SCOPE, version.id, {"reason": "List"})
        listing = self.service.review(USER, listing.id, "approved", "", admin=True)
        published = copy.deepcopy(version.manifest)
        published["apps"][0]["share_image"] = "catalog.test/web:1.0.0"
        publication = listing.publication_task
        publication.result = {"published_manifest": published}
        publication.save()
        listing.publication_status = "published"
        listing.save()
        task.payload["target"]["team_name"] = "another-team"
        self.assertEqual(gateway.installation_manifest(task)[0]["apps"][0]["share_image"], "catalog.test/web:1.0.0")

    def test_online_catalog_normalizes_ingress_headers_without_mutating_frozen_version(self):
        import sys
        import types
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        version = self.create_version(PAYLOAD)
        task = models.DeliveryTask.objects.create(
            template=version.template, version=version, kind="catalog_publish", actor_id=1,
            actor_name="Publisher", request_key="online-ingress-headers",
            payload={"destination": {"type": "market", "market_id": "store"}},
            result={"market_app_id": "remote-app"})
        models.DeliveryTaskItem.objects.create(
            task=task, key="web", component=version.manifest["apps"][0], status="success",
            result={"image_name": "catalog.test/web:1.0.0"})
        main, app = types.ModuleType("console.models.main"), types.ModuleType("console.services.app")
        main.RainbondCenterApp, main.RainbondCenterAppVersion = mock.Mock(), mock.Mock()
        app.app_market_service = mock.Mock()
        cases = [([], {}),
                 ([{"item_key": "X-Trace", "item_value": "enabled"},
                   {"item_key": "X-Empty", "item_value": ""},
                   {"item_key": "", "item_value": "ignored"}], {"X-Trace": "enabled", "X-Empty": ""}),
                 ({"X-Existing": "keep"}, {"X-Existing": "keep"})]
        for headers, expected in cases:
            with self.subTest(headers=headers):
                version.manifest["ingress_http_routes"] = [{"component_key": "web", "proxy_header": copy.deepcopy(headers)}]
                frozen = copy.deepcopy(version.manifest)
                with mock.patch.dict(sys.modules, {"console.models.main": main, "console.services.app": app}), \
                        mock.patch.object(DeliveryGateway, "sync_market_metadata", return_value={
                            "name": "App", "logo": "", "desc": "", "introduction": ""}):
                    result = DeliveryGateway().publish_catalog(task)
                body = app.app_market_service.create_market_app_model_version.call_args.args[2]
                self.assertEqual(body["template"]["ingress_http_routes"][0]["proxy_header"], expected)
                self.assertEqual(result["published_manifest"]["ingress_http_routes"][0]["proxy_header"], expected)
                self.assertEqual(version.manifest, frozen)
                self.assertEqual(body["template"]["apps"][0]["share_image"], "catalog.test/web:1.0.0")

    def test_online_catalog_version_includes_required_sdk_release_version(self):
        import os
        import sys
        import types
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        version = self.create_version(PAYLOAD)
        task = models.DeliveryTask.objects.create(
            template=version.template, version=version, kind="catalog_publish", actor_id=1,
            actor_name="Publisher", request_key="online-version-contract",
            payload={"destination": {"type": "market", "market_id": "store"}},
            result={"market_app_id": "remote-app"})
        models.DeliveryTaskItem.objects.create(
            task=task, key="web", component=version.manifest["apps"][0], status="success",
            result={"image_name": "catalog.test/web:1.0.0"})
        main, app = types.ModuleType("console.models.main"), types.ModuleType("console.services.app")
        main.RainbondCenterApp, main.RainbondCenterAppVersion = mock.Mock(), mock.Mock()
        app.app_market_service = mock.Mock()

        def validate_request(market, app_id, body):
            self.assertEqual(app_id, "remote-app")
            # The market validates templateType as RAM/OAM; application_template
            # is only the Console's internal catalog classification.
            self.assertEqual(body["template_type"], "RAM")
            self.assertIsInstance(body.get("rainbond_version"), str)
            self.assertTrue(body["rainbond_version"])
            self.assertEqual(body["template"]["group_key"], "remote-app")
            self.assertEqual(body["template"]["apps"][0]["share_image"], "catalog.test/web:1.0.0")
        app.app_market_service.create_market_app_model_version.side_effect = validate_request
        with mock.patch.dict(sys.modules, {"console.models.main": main, "console.services.app": app}), \
                mock.patch.object(DeliveryGateway, "sync_market_metadata", return_value={
                    "name": "App", "logo": "", "desc": "", "introduction": ""}):
            with mock.patch.dict(os.environ, {"RELEASE_DESC": "v6.11.0-dev"}):
                DeliveryGateway().publish_catalog(task)
                self.assertEqual(app.app_market_service.create_market_app_model_version.call_args.args[2][
                    "rainbond_version"], "v6.11.0-dev")
            with mock.patch.dict(os.environ):
                os.environ.pop("RELEASE_DESC", None)
                DeliveryGateway().publish_catalog(task)
                self.assertEqual(app.app_market_service.create_market_app_model_version.call_args.args[2][
                    "rainbond_version"], "public-cloud")
        main.RainbondCenterApp.objects.update_or_create.assert_not_called()
        main.RainbondCenterAppVersion.objects.update_or_create.assert_not_called()

    def test_market_candidate_metadata_accepts_empty_versions_and_excludes_private_fields(self):
        import json
        import sys
        import types
        from unittest import mock
        module = types.ModuleType("console.utils.restful_client")
        module.apiException = lambda function: function
        response = mock.Mock(data=json.dumps({"apps": [
            {"appKeyID": "empty", "name": "Empty", "versions": None, "publishUser": "private-user"},
            {"appKeyID": "old", "name": "Existing", "status": "upShelves",
             "versions": [{"appVersion": "3.1"}]}]}).encode())
        module.get_market_client = mock.Mock()
        module.get_market_client.return_value.get_app_temp_list.return_value = response
        spec = importlib.util.spec_from_file_location(
            "isolated_market_candidates", Path(__file__).parents[1] / "services/delivery_market_targets.py")
        adapter = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, {"console.utils.restful_client": module}):
            spec.loader.exec_module(adapter)
            rows = adapter.market_template_candidates(SimpleNamespace(access_key="test-placeholder", url="https://store.test",
                                                                      domain="enterprise"))
        self.assertEqual(rows[0], {"id": "empty", "name": "Empty", "status": "", "versions": []})
        self.assertEqual(rows[1]["versions"], ["3.1"])
        self.assertNotIn("publishUser", str(rows))
        response.release_conn.assert_called_once()

    def test_listing_validates_selected_template_before_creating_a_publication(self):
        from unittest import mock
        version = self.create_version(PAYLOAD)
        self.gateway.validate_market_target = mock.Mock(side_effect=DeliveryError("没有权限", 403))
        with self.assertRaises(DeliveryError):
            self.service.listing(USER, SCOPE, version.id, {"destination": {
                "type": "market", "market_id": "store", "mode": "existing", "app_id": "foreign"}})
        self.assertEqual(models.DeliveryListingRequest.objects.count(), 0)
        with self.assertRaises(DeliveryError):
            self.service.listing(USER, SCOPE, version.id, {"destination": {
                "type": "market", "market_id": "store", "mode": "existing"}})

    def test_market_publication_reuses_explicit_target_without_creating_a_template(self):
        import sys
        import types
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        version = self.create_version(PAYLOAD)
        task = models.DeliveryTask.objects.create(
            template=version.template, version=version, kind="catalog_publish", actor_id=1,
            actor_name="Publisher", request_key="explicit-market-target",
            payload={"destination": {"type": "market", "market_id": "store", "mode": "existing", "app_id": "original"}})
        app, store = types.ModuleType("console.services.app"), types.ModuleType("console.appstore.appstore")
        app.app_market_service, store.app_store = mock.Mock(), mock.Mock()
        gateway = DeliveryGateway()
        with mock.patch.dict(sys.modules, {"console.services.app": app, "console.appstore.appstore": store,
                                           "console.models.delivery_template": models}), \
                mock.patch.object(gateway, "validate_market"), \
                mock.patch.object(gateway, "validate_market_target", return_value={"id": "original", "name": "Existing"}):
            gateway.prepare_catalog(task)
        self.assertEqual(task.result["market_app_id"], "original")
        self.assertEqual(task.result["market_app_name"], "Existing")
        store.app_store.create_app.assert_not_called()

    def test_market_target_validation_rejects_foreign_templates_and_existing_versions(self):
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        gateway = DeliveryGateway()
        rows = [{"id": "owned", "name": "Existing", "versions": ["1.0"]}]
        with mock.patch.object(gateway, "market_templates", return_value=rows):
            self.assertEqual(gateway.validate_market_target("enterprise", "store", 1, "owned", "2.0")["id"], "owned")
            with self.assertRaises(DeliveryError) as denied:
                gateway.validate_market_target("enterprise", "store", 1, "foreign", "2.0")
            self.assertEqual(denied.exception.status, 403)
            with self.assertRaises(DeliveryError) as duplicate:
                gateway.validate_market_target("enterprise", "store", 1, "owned", "1.0")
            self.assertEqual(duplicate.exception.status, 409)

    def test_explicit_new_market_template_does_not_reuse_an_earlier_target(self):
        import sys
        import types
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        version = self.create_version(PAYLOAD)
        for key, result in [("old-target", {"market_app_id": "previous"}), ("new-target", {})]:
            task = models.DeliveryTask.objects.create(
                template=version.template, version=version, kind="catalog_publish", actor_id=1,
                actor_name="Publisher", request_key=key,
                payload={"destination": {"type": "market", "market_id": "store", "mode": "new"}}, result=result)
        app, store = types.ModuleType("console.services.app"), types.ModuleType("console.appstore.appstore")
        app.app_market_service, store.app_store = mock.Mock(), mock.Mock()
        store.app_store.create_app.return_value = {"app_key_id": "created"}
        gateway = DeliveryGateway()
        with mock.patch.dict(sys.modules, {"console.services.app": app, "console.appstore.appstore": store,
                                           "console.models.delivery_template": models}), \
                mock.patch.object(gateway, "validate_market"):
            gateway.prepare_catalog(task)
        self.assertEqual(task.result["market_app_id"], "created")
        store.app_store.create_app.assert_called_once()

    def test_market_metadata_sync_uses_renamed_profile_and_preserves_market_settings(self):
        import sys
        import types
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        version = self.create_version({**PAYLOAD, "template_name": "Original"})
        self.service.update_metadata(USER, SCOPE, {"template_name": "Renamed", "template_description": "Current summary",
                                                   "logo": "/uploads/current.png", "template_details": "Current introduction"})
        version.template.refresh_from_db()
        task = SimpleNamespace(template=version.template, version=version, payload={})
        store = types.ModuleType("console.appstore.appstore")
        store.app_store = mock.Mock()
        store.app_store.get_app.return_value = {"name": "Original", "publish_type": "private", "status": "upShelves",
                                                "desc": "Keep summary", "features": "Keep features", "use_doc": "Keep docs"}
        gateway = DeliveryGateway()
        with mock.patch.dict(sys.modules, {"console.appstore.appstore": store}):
            gateway.sync_market_metadata(task, "market", "original")
        body = store.app_store.update_app.call_args.args[2]
        self.assertEqual(body["name"], "Renamed")
        self.assertEqual(body["desc"], "Keep summary")
        self.assertEqual(body["publishType"], "private")
        self.assertEqual(body["features"], "Keep features")
        self.assertEqual(body["useDoc"], "Keep docs")
        self.assertNotIn("status", body)
        self.assertEqual(version.manifest["group_name"], "Original")
        store.app_store.update_app.reset_mock()
        store.app_store.get_app.return_value = {"name": "Renamed", "publish_type": ""}
        with mock.patch.dict(sys.modules, {"console.appstore.appstore": store}):
            gateway.sync_market_metadata(task, "market", "original")
        store.app_store.update_app.assert_not_called()

    def test_market_application_metadata_is_separate_from_long_release_notes(self):
        import sys
        import types
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        version = self.create_version({
            **PAYLOAD, "logo": "/uploads/logo.png",
            "template_description": "Application summary",
            "description": "Release notes\n" * 300
        })
        task = models.DeliveryTask.objects.create(template=version.template,
                                                  version=version,
                                                  kind="catalog_publish",
                                                  actor_id=1,
                                                  actor_name="Reviewer",
                                                  request_key="market-metadata",
                                                  payload={"destination": {
                                                      "type": "market",
                                                      "market_id": "store"
                                                  }})
        app, store = types.ModuleType("console.services.app"), types.ModuleType("console.appstore.appstore")
        app.app_market_service, store.app_store = mock.Mock(), mock.Mock()
        app.app_market_service.get_app_market.return_value = (
            {"status": 1, "access_actions": ["Write"]}, SimpleNamespace(access_key="$MARKET_ACCESS_KEY"))
        store.app_store.create_app.return_value = {"app_id": "remote-app"}
        with mock.patch.dict(sys.modules, {
                "console.services.app": app,
                "console.appstore.appstore": store,
                "console.models.delivery_template": models
        }):
            DeliveryGateway().prepare_catalog(task)
        metadata = store.app_store.create_app.call_args.args[1]
        self.assertEqual(metadata["desc"], "Application summary")
        self.assertEqual(metadata["logo"], "/uploads/logo.png")
        self.assertEqual(task.result["market_app_id"], "remote-app")

    def test_template_can_be_created_before_any_version_or_component_sync(self):
        self.service.gateway.source = lambda scope: self.fail("Metadata creation must not read component build artifacts")
        template = self.service.update_metadata(USER, SCOPE, {
            "template_name": "Team template",
            "logo": "/uploads/team.png",
            "template_description": "Purpose"
        })
        self.assertEqual(self.service.list(SCOPE)["template"]["id"], str(template.id))
        self.assertEqual(self.service.list(SCOPE)["items"], [])
        self.assertEqual(models.DeliveryTask.objects.count(), 0)

    def test_version_creation_requires_an_existing_template(self):
        with self.assertRaises(DeliveryError):
            self.service.create(USER, SCOPE, {"version": "1.0.0", "service_ids": ["web"]})
        self.assertFalse(models.DeliveryTemplate.objects.exists())

    def test_publishing_version_uses_current_metadata_without_modifying_it(self):
        template = self.service.update_metadata(USER, SCOPE, {
            "template_name": "Current template",
            "logo": "/uploads/current.png",
            "template_description": "Current description"
        })
        version = self.service.create(USER, SCOPE, {
            **PAYLOAD, "template_name": "Stale name",
            "logo": "/uploads/stale.png",
            "template_description": "Stale description"
        })
        template.refresh_from_db()
        self.assertEqual(template.name, "Current template")
        self.assertEqual(template.logo, "/uploads/current.png")
        self.assertEqual(version.manifest["group_name"], "Current template")
        self.assertEqual(version.manifest["annotations"]["describe"], "Current description")
        self.assertEqual(version.manifest["annotations"]["logo"], "/uploads/current.png")

    def test_metadata_edits_apply_to_new_versions_while_old_versions_remain_frozen(self):
        first = self.create_version(PAYLOAD)
        self.service.update_metadata(USER, SCOPE, {
            "template_name": "Updated template",
            "logo": "/uploads/updated.png",
            "template_description": "Updated purpose"
        })
        second = self.service.create(
            USER, SCOPE, {
                "version": "1.0.1",
                "description": "New release",
                "service_ids": PAYLOAD["service_ids"],
                "component_overrides": PAYLOAD["component_overrides"]
            })
        first.refresh_from_db()
        self.assertEqual(first.manifest["group_name"], PAYLOAD["template_name"])
        self.assertEqual(second.manifest["group_name"], "Updated template")
        self.assertEqual(second.manifest["annotations"]["logo"], "/uploads/updated.png")
        self.assertEqual(first.template_id, second.template_id)
        self.assertEqual(second.template.versions.count(), 2)

    def test_catalog_profile_payload_creates_and_edits_only_private_template_information(self):
        template = self.service.save_catalog_metadata(USER, SCOPE, {
            "name": "Private template",
            "pic": "/uploads/private.png",
            "describe": "Purpose"
        })
        self.assertEqual(template.logo, "/uploads/private.png")
        self.assertFalse(template.versions.exists())
        self.assertEqual(models.DeliveryTask.objects.count(), 0)
        updated = self.service.save_catalog_metadata(USER, SCOPE, {
            "name": "Updated template",
            "describe": "New purpose"
        }, template.id.hex)
        self.assertEqual(updated.id, template.id)
        self.assertEqual(updated.name, "Updated template")
        with self.assertRaises(DeliveryError):
            self.service.save_catalog_metadata(USER, SCOPE, {"name": "Wrong app"}, "0" * 32)
        with self.assertRaises(DeliveryError):
            self.service.save_catalog_metadata(USER, SCOPE, {"name": "Duplicate"})

    def test_catalog_metadata_source_requires_same_enterprise_and_application_permission(self):
        import sys
        import types
        from unittest import mock
        from console.services.delivery_access import catalog_metadata_scope
        main = types.ModuleType("www.models.main")
        main.ServiceGroup = mock.Mock()
        main.ServiceGroup.objects.filter.return_value.exists.return_value = True
        source = {"team_name": "team", "region_name": "region", "app_id": "123"}
        with mock.patch.dict(sys.modules, {"www.models.main": main}), \
             mock.patch("console.services.delivery_access.team_access") as access:
            self.assertEqual(catalog_metadata_scope(USER, "enterprise", source), SCOPE)
            access.assert_called_once_with(USER, "team", 310001, "123", False)
            with self.assertRaises(DeliveryError):
                catalog_metadata_scope(USER, "another-enterprise", source)
            main.ServiceGroup.objects.filter.return_value.exists.return_value = False
            with self.assertRaises(DeliveryError):
                catalog_metadata_scope(USER, "enterprise", source)

    def test_listing_exposes_current_profile_separately_from_the_frozen_version(self):
        version = self.create_version(PAYLOAD)
        listing = self.service.listing(USER, SCOPE, version.id, {"reason": "Review"})
        self.service.update_metadata(USER, SCOPE, {
            "template_name": "Current profile",
            "template_description": "Current purpose"
        })
        listing = models.DeliveryListingRequest.objects.select_related("version__template").get(id=listing.id)
        data = self.service.listing_data(listing)
        self.assertEqual(data["template_profile"]["name"], "Current profile")
        self.assertEqual(data["template"]["template_name"], PAYLOAD["template_name"])

    def test_listing_response_retains_publication_task_for_failed_publication_retry(self):
        version = self.create_version(PAYLOAD)
        listing = self.service.listing(USER, SCOPE, version.id, {"reason": "Release"})
        self.assertEqual(self.service.listing_data(listing).get("publication_task_id"), "")
        listing = self.service.review(USER, listing.id, "approved", "Ready", admin=True)
        task = listing.publication_task
        task.status = "failed"
        task.save(update_fields=["status"])
        listing.publication_status = "failed"
        listing.save(update_fields=["publication_status"])
        response = self.service.listing_data(listing)
        self.assertEqual(response["publication_status"], "failed")
        self.assertEqual(response["publication_task_id"], str(task.id))
        self.assertNotIn("payload", response)

    def test_delivered_app_upgrade_uses_actual_target_group_and_current_version(self):
        import datetime
        import sys
        import types
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        main = types.ModuleType("www.models.main")
        main.TenantServiceInfo, main.TenantServiceGroup = mock.Mock(), mock.Mock()
        main.ServiceGroup = mock.Mock()
        main.ServiceGroup.objects.filter.return_value.exists.return_value = True
        main.ServiceGroup.objects.filter.return_value.first.return_value = SimpleNamespace(
            group_name="Installed app", update_time=None)
        main.TenantServiceInfo.objects.filter.return_value.values_list.return_value = [73]
        group = SimpleNamespace(ID=73, group_key="actual-market-key", group_version="1.0.0")
        main.TenantServiceGroup.objects.filter.return_value = [group]
        market = types.ModuleType("console.services.market_app_service")
        market.market_app_service = mock.Mock()
        market.market_app_service.get_models_upgradeable_version.return_value = ["2.0.0", "1.1.0"]
        upgrade_models = types.ModuleType("console.models.main")
        upgrade_models.AppUpgradeRecord = mock.Mock()
        pending = upgrade_models.AppUpgradeRecord.objects.filter.return_value.order_by.return_value.first
        pending.return_value = None
        states = {"UPGRADING": 2, "PARTIAL_UPGRADED": 6, "UPGRADE_FAILED": 8, "DEPLOY_FAILED": 10}
        upgrade_models.UpgradeStatus = SimpleNamespace(
            **{name: SimpleNamespace(value=value) for name, value in states.items()})
        tenant = SimpleNamespace(tenant_id="target-tenant", tenant_name="target", enterprise_id="enterprise")
        task = SimpleNamespace(kind="delivery", status="succeeded", template=SimpleNamespace(enterprise_id="enterprise"),
                               version=SimpleNamespace(version="1.0.0"),
                               payload={"target": {"team_name": "target", "region_name": "production", "app_name": "App"}},
                               updated_at=datetime.datetime(2026, 11, 15, 10, 0, tzinfo=datetime.timezone.utc),
                               result={"app_id": "42", "service_ids": ["installed-component"]})
        with mock.patch.dict(sys.modules, {
                "www.models.main": main, "console.services.market_app_service": market,
                "console.models.main": upgrade_models}), \
             mock.patch("console.services.delivery_access.team_access", return_value=tenant) as permission:
            result = DeliveryGateway().upgrade_info(task, USER)
            permission.assert_called_once_with(USER, "target", 330003, "42", False)
            self.assertTrue(result["available"])
            self.assertEqual(result["current_version"], "1.0.0")
            self.assertEqual(result["latest_version"], "2.0.0")
            self.assertEqual(result["upgrade_group_id"], "73")
            self.assertEqual(result["app_model_id"], "actual-market-key")
            self.assertEqual(result["target"]["app_id"], "42")
            self.assertEqual(result["target"]["app_name"], "Installed app")
            app = main.ServiceGroup.objects.filter.return_value.first.return_value
            app.update_time = task.updated_at + datetime.timedelta(hours=2)
            refreshed = DeliveryGateway().upgrade_info(task, USER)
            self.assertEqual(refreshed["updated_at"], app.update_time.isoformat())
            app.update_time = None
            market.market_app_service.get_models_upgradeable_version.assert_called_with(
                "enterprise", "actual-market-key", "42", "73")
            group.group_version = "2.0.0"
            market.market_app_service.get_models_upgradeable_version.return_value = []
            current = DeliveryGateway().upgrade_info(task, USER)
            self.assertFalse(current["available"])
            self.assertEqual(current["current_version"], "2.0.0")
            self.assertEqual(current["updated_at"], task.updated_at.isoformat())
            pending.return_value = SimpleNamespace(ID=33, status=6, version="2.0.0", update_time=task.updated_at)
            resume = DeliveryGateway().upgrade_info(task, USER)
            self.assertTrue(resume["available"])
            self.assertEqual(resume["resume_record_id"], "33")
            self.assertEqual(resume["latest_version"], "2.0.0")
            pending.return_value = SimpleNamespace(ID=34, status=3, version="2.0.0",
                                                   update_time=task.updated_at + datetime.timedelta(hours=1))
            self.assertFalse(DeliveryGateway().upgrade_info(task, USER)["available"])
            current = DeliveryGateway().upgrade_info(task, USER)
            self.assertEqual(current["updated_at"], pending.return_value.update_time.isoformat())
            pending.return_value = None
            main.TenantServiceGroup.objects.filter.return_value = []
            incomplete = DeliveryGateway().upgrade_info(task, USER)
            self.assertFalse(incomplete["available"])
            self.assertTrue(incomplete["version_unavailable"])
            self.assertEqual(incomplete["delivered_version"], "1.0.0")
            self.assertEqual(incomplete["updated_at"], task.updated_at.isoformat())
            permission.side_effect = DeliveryError("应用不存在", 404)
            deleted = DeliveryGateway().upgrade_info(task, USER)
            self.assertTrue(deleted["target_deleted"])
            self.assertEqual(deleted["delivered_version"], "1.0.0")
            self.assertEqual(deleted["updated_at"], task.updated_at.isoformat())
            self.assertFalse(deleted["available"])
            permission.side_effect = DeliveryError("团队不存在", 404)
            with self.assertRaises(DeliveryError):
                DeliveryGateway().upgrade_info(task, USER)
            permission.side_effect = DeliveryError("无权升级", 403)
            with self.assertRaises(DeliveryError):
                DeliveryGateway().upgrade_info(task, USER)

    def test_upgrade_entry_excludes_exports_tests_and_unsuccessful_deliveries(self):
        from console.services.delivery_gateway import DeliveryGateway
        for kind, status in [("test", "succeeded"), ("offline", "succeeded"), ("delivery", "queued"),
                             ("delivery", "running"), ("delivery", "failed")]:
            task = SimpleNamespace(kind=kind, status=status, result={"app_id": "42"})
            self.assertEqual(DeliveryGateway().upgrade_info(task, USER), {"available": False})

    def test_private_delivery_versions_are_upgrade_sources_without_market_or_snapshot_records(self):
        from console.services.delivery_upgrade_source import DeliveryUpgradeSource
        first = self.create_version(PAYLOAD)
        second = self.create_version({**PAYLOAD, "version": "2.0.0", "description": "Second release"})
        source = DeliveryUpgradeSource(models=models, gateway=self.gateway)
        key = first.template.id.hex
        self.assertEqual(source.model("enterprise", key).app_name, first.template.name)
        self.assertEqual([row.version for row in source.version_options("enterprise", key, "team")], ["2.0.0", "1.0.0"])
        self.assertEqual(source.version_options("enterprise", key, "another-team"), [])
        self.assertIsNone(source.version_options("another-enterprise", key, "team"))
        self.assertIsNone(source.model("enterprise", "legacy-market-model"))
        self.gateway.upgrade_manifest = lambda version, published=None: {
            "group_version": version.version, "apps": version.manifest["apps"]}
        self.assertEqual(source.manifest("enterprise", key, "2.0.0", "team")["group_version"], "2.0.0")
        with self.assertRaises(DeliveryError):
            source.manifest("enterprise", key, "2.0.0", "another-team")
        self.service.delete(USER, SCOPE, second.id)
        self.assertEqual([row.version for row in source.version_options("enterprise", key, "team")], ["1.0.0"])
        self.assertEqual(models.DeliveryListingRequest.objects.count(), 0)

    def test_cross_team_upgrade_sources_only_include_published_local_versions(self):
        from console.services.delivery_upgrade_source import DeliveryUpgradeSource
        version = self.create_version(PAYLOAD)
        listing = self.service.listing(USER, SCOPE, version.id, {"reason": "Publish"})
        source = DeliveryUpgradeSource(models=models, gateway=self.gateway)
        key = version.template.id.hex
        self.assertEqual(source.version_options("enterprise", key, "another-team"), [])
        self.service.review(USER, listing.id, "approved", "", admin=True)
        listing.refresh_from_db()
        self.service.advance(listing.publication_task_id)
        self.service.advance(listing.publication_task_id)
        self.assertEqual([row.version for row in source.version_options("enterprise", key, "another-team")], ["1.0.0"])

    def test_full_template_introduction_is_separate_from_summary_and_frozen_for_versions(self):
        template = self.service.save_catalog_metadata(USER, SCOPE, {
            "name": "Application",
            "describe": "One-line summary",
            "details": "Full introduction\nFeatures\nUsage"
        })
        self.assertEqual(self.service.metadata_data(template)["details"], "Full introduction\nFeatures\nUsage")
        version = self.service.create(USER, SCOPE, PAYLOAD)
        self.assertEqual(version.manifest["annotations"]["details"], template.details)
        self.assertEqual(version.manifest["annotations"]["describe"], "One-line summary")
        self.service.save_catalog_metadata(USER, SCOPE, {"name": "Application", "describe": "Updated summary"}, template.id.hex)
        template.refresh_from_db()
        self.assertEqual(template.details, "Full introduction\nFeatures\nUsage")
        version.refresh_from_db()
        self.assertEqual(version.manifest["annotations"]["details"], "Full introduction\nFeatures\nUsage")

    def test_local_catalog_publish_notifies_pipeline_hook_after_listing_published(self):
        version = self.create_version(PAYLOAD)
        listing = self.service.listing(USER, SCOPE, version.id, {"reason": "Publish"})
        self.service.review(USER, listing.id, "approved", "", admin=True)
        listing.refresh_from_db()
        observed = []

        def on_published(task):
            current_listing = models.DeliveryListingRequest.objects.get(id=listing.id)
            current_task = models.DeliveryTask.objects.get(id=task.id)
            observed.append((task.id, current_task.status, current_listing.publication_status))

        self.gateway.notify_catalog_published = on_published
        self.service.advance(listing.publication_task_id)
        self.assertEqual(observed, [])
        self.service.advance(listing.publication_task_id)
        self.assertEqual(observed, [(listing.publication_task_id, "succeeded", "published")])
        # Advancing an already succeeded task must not trigger the pipeline hook again.
        self.service.advance(listing.publication_task_id)
        self.assertEqual(len(observed), 1)

    def test_local_catalog_publish_hook_error_does_not_fail_publication(self):
        from console.services import delivery_templates as delivery_templates_module
        version = self.create_version(PAYLOAD)
        listing = self.service.listing(USER, SCOPE, version.id, {"reason": "Publish"})
        self.service.review(USER, listing.id, "approved", "", admin=True)
        listing.refresh_from_db()

        def failing_hook(_task):
            raise RuntimeError("pipeline timeout")

        self.gateway.notify_catalog_published = failing_hook
        self.service.advance(listing.publication_task_id)
        with self.assertLogs(delivery_templates_module.logger, level="ERROR") as logs:
            self.service.advance(listing.publication_task_id)
        listing.refresh_from_db()
        task = models.DeliveryTask.objects.get(id=listing.publication_task_id)
        self.assertEqual(task.status, "succeeded")
        self.assertEqual(listing.publication_status, "published")
        self.assertTrue(any("Error notifying pipeline" in line for line in logs.output))

    def test_market_catalog_publish_does_not_trigger_local_pipeline_hook(self):
        version = self.create_version(PAYLOAD)
        listing = self.service.listing(USER, SCOPE, version.id, {
            "reason": "",
            "destination": {
                "type": "market",
                "market_id": "store",
                "mode": "new",
            },
        })
        called = []
        self.gateway.notify_catalog_published = lambda task: called.append(task.id)
        self.service.advance(listing.publication_task_id)
        self.service.advance(listing.publication_task_id)
        listing.refresh_from_db()
        self.assertEqual(listing.publication_status, "published")
        self.assertEqual(called, [])

    def test_gateway_notify_catalog_published_triggers_enterprise_pipeline_for_local_version(self):
        import sys
        import types
        from unittest import mock
        from console.services.delivery_gateway import DeliveryGateway
        version = self.create_version(PAYLOAD)
        task = models.DeliveryTask.objects.create(template=version.template,
                                                  version=version,
                                                  kind="catalog_publish",
                                                  actor_id=7,
                                                  actor_name="Reviewer",
                                                  request_key="local-pipeline-hook",
                                                  payload={"destination": {"type": "local"}})
        app_version = SimpleNamespace(ID=42, app_id=version.template.id.hex, version=version.version)
        main = types.ModuleType("console.models.main")
        main.RainbondCenterAppVersion = mock.Mock()
        main.RainbondCenterAppVersion.objects.filter.return_value.first.return_value = app_version
        share_module = types.ModuleType("console.services.share_services")
        share_module.share_service = mock.Mock()

        with mock.patch.dict(sys.modules, {"console.models.main": main, "console.services.share_services": share_module}):
            DeliveryGateway().notify_catalog_published(task)
            main.RainbondCenterAppVersion.objects.filter.assert_called_once_with(
                app_id=version.template.id.hex,
                version=version.version,
                enterprise_id=version.template.enterprise_id,
                scope="enterprise",
                is_complete=True,
            )
            share_module.share_service._handle_pipeline_plugin_for_enterprise.assert_called_once()
            tenant_arg, version_arg, record_arg, user_id_arg, region_arg = (
                share_module.share_service._handle_pipeline_plugin_for_enterprise.call_args.args
            )
            self.assertEqual(tenant_arg.enterprise_id, version.template.enterprise_id)
            self.assertEqual(tenant_arg.tenant_name, version.template.team_name)
            self.assertIs(version_arg, app_version)
            self.assertIsNone(record_arg)
            self.assertEqual(user_id_arg, "7")
            self.assertEqual(region_arg, version.template.region_name)

            # Market destination is ignored.
            share_module.share_service._handle_pipeline_plugin_for_enterprise.reset_mock()
            task.payload = {"destination": {"type": "market", "market_id": "store"}}
            DeliveryGateway().notify_catalog_published(task)
            share_module.share_service._handle_pipeline_plugin_for_enterprise.assert_not_called()

            # Missing catalog version skips cleanly.
            task.payload = {"destination": {"type": "local"}}
            main.RainbondCenterAppVersion.objects.filter.return_value.first.return_value = None
            DeliveryGateway().notify_catalog_published(task)
            share_module.share_service._handle_pipeline_plugin_for_enterprise.assert_not_called()


if __name__ == "__main__":
    unittest.main()
