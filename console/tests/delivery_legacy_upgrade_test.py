"""Regression coverage for delivery versions upgrading legacy market installations."""
# capability_id: console.delivery.legacy-market-upgrade
import copy
import json
import uuid
from types import SimpleNamespace
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from console.models.delivery_template import DeliveryTemplate, DeliveryTemplateVersion, DeliveryListingRequest, DeliveryTask
from console.models.main import RainbondCenterApp, RainbondCenterAppVersion
from console.services.delivery_manifest import DeliveryError
from console.services.delivery_upgrade_source import DeliveryUpgradeSource
from www.models.main import ServiceGroup, Tenants


class DeliveryLegacyUpgradeTest(TestCase):
    def setUp(self):
        self.owner = Tenants.objects.create(tenant_id=uuid.uuid4().hex,
                                            tenant_name="source",
                                            namespace="source",
                                            enterprise_id="enterprise")
        self.target = Tenants.objects.create(tenant_id=uuid.uuid4().hex,
                                             tenant_name="production",
                                             namespace="production",
                                             enterprise_id="enterprise")
        self.app = ServiceGroup.objects.create(tenant_id=self.owner.tenant_id,
                                               group_name="Application",
                                               region_name="region",
                                               create_time=timezone.now(),
                                               update_time=timezone.now())
        self.key = uuid.uuid4().hex
        self.catalog = RainbondCenterApp.objects.create(app_id=self.key,
                                                        app_name="Legacy application",
                                                        source="local",
                                                        scope="enterprise",
                                                        create_team="source",
                                                        enterprise_id="enterprise")
        self.old_manifest = {
            "group_key":
            self.key,
            "group_version":
            "0.2.26",
            "apps": [{
                "service_id": "web",
                "service_key": "legacy-web",
                "service_share_uuid": "legacy+web",
                "share_image": "old/web:26"
            }]
        }
        self.old = RainbondCenterAppVersion.objects.create(app_id=self.key,
                                                           enterprise_id="enterprise",
                                                           version="0.2.26",
                                                           record_id=1,
                                                           share_user=1,
                                                           share_team="source",
                                                           scope="enterprise",
                                                           source="local",
                                                           group_id=self.app.ID,
                                                           is_complete=True,
                                                           app_template=json.dumps(self.old_manifest))
        self.template = DeliveryTemplate.objects.create(enterprise_id="enterprise",
                                                        team_name="source",
                                                        region_name="region",
                                                        app_id=str(self.app.ID),
                                                        name="Delivery application",
                                                        app_name="Application")
        self.frozen = {
            "group_key":
            self.template.id.hex,
            "group_version":
            "0.2.27",
            "apps": [{
                "service_id": "web",
                "service_key": "web",
                "service_share_uuid": "web+web",
                "share_image": "new/web:27",
                "dep_service_map_list": [{
                    "dep_service_key": "web+web"
                }]
            }],
            "ingress_http_routes": [{
                "component_key": "web"
            }]
        }
        self.version = DeliveryTemplateVersion.objects.create(template=self.template,
                                                              version="0.2.27",
                                                              manifest=self.frozen,
                                                              source_baseline={},
                                                              digest="test",
                                                              creator_id=1,
                                                              creator_name="Owner")
        self.gateway = mock.Mock()
        self.gateway.upgrade_manifest.side_effect = lambda version, published=None: copy.deepcopy(published or version.manifest)
        self.source = DeliveryUpgradeSource(gateway=self.gateway)

    def publish(self, **overrides):
        task = DeliveryTask.objects.create(template=self.template,
                                           version=self.version,
                                           kind="catalog_publish",
                                           actor_id=1,
                                           actor_name="Admin",
                                           request_key=uuid.uuid4().hex,
                                           status="succeeded",
                                           result={"published_manifest": self.frozen})
        return DeliveryListingRequest.objects.create(version=self.version,
                                                     destination={"type": "local"},
                                                     reason="Release",
                                                     status="approved",
                                                     publication_status="published",
                                                     applicant_id=1,
                                                     applicant_name="Owner",
                                                     publication_task=task,
                                                     **overrides)

    def options(self, team="production"):
        return [row.version for row in self.source.version_options("enterprise", self.key, team) or []]

    def test_published_delivery_version_is_available_alongside_legacy_versions(self):
        self.publish()
        self.assertCountEqual(self.options(), ["0.2.26", "0.2.27"])
        from console.services import market_app_service as module
        with mock.patch.object(module, "delivery_upgrade_source", self.source):
            versions = module.market_app_service._MarketAppService__get_upgradeable_versions("enterprise",
                                                                                             self.key,
                                                                                             "0.2.26",
                                                                                             None,
                                                                                             team_name="production")
        self.assertEqual(versions, ["0.2.27"])

    def test_unpublished_unlisted_deleted_and_remote_only_versions_are_not_cross_team_upgrades(self):
        self.assertEqual(self.options(), ["0.2.26"])
        listing = self.publish()
        for field, value in [("publication_status", "unlisted"), ("publication_status", "failed"),
                             ("destination", {
                                 "type": "market",
                                 "market_id": "remote"
                             })]:
            with self.subTest(field=field, value=value):
                listing.publication_status, listing.destination = "published", {"type": "local"}
                setattr(listing, field, value)
                listing.save()
                self.assertEqual(self.options(), ["0.2.26"])
        listing.publication_status, listing.destination = "published", {"type": "local"}
        listing.save()
        self.version.deleted_at = timezone.now()
        self.version.save()
        self.assertEqual(self.options(), ["0.2.26"])

    def test_private_version_remains_available_to_its_source_team(self):
        self.assertCountEqual(self.options("source"), ["0.2.26", "0.2.27"])
        with self.assertRaises(DeliveryError):
            self.source.manifest("enterprise", self.key, "0.2.27", "production")

    def test_frozen_manifest_preserves_legacy_component_and_application_identity(self):
        self.publish()
        result = self.source.manifest("enterprise", self.key, "0.2.27", "production")
        self.assertEqual(result["group_key"], self.key)
        component = result["apps"][0]
        self.assertEqual(component["service_key"], "legacy-web")
        self.assertEqual(component["service_share_uuid"], "legacy+web")
        self.assertEqual(component["share_image"], "new/web:27")
        self.assertEqual(component["dep_service_map_list"], [{"dep_service_key": "legacy+web"}])
        self.assertEqual(result["ingress_http_routes"], [{"component_key": "legacy-web"}])
        self.version.refresh_from_db()
        self.assertEqual(self.version.manifest, self.frozen)

    def test_existing_versions_use_the_original_manifest_even_when_delivery_has_same_version(self):
        self.version.version = "0.2.26"
        self.version.save()
        self.publish()
        self.assertEqual(self.options(), ["0.2.26"])
        self.assertIsNone(self.source.manifest("enterprise", self.key, "0.2.26", "production"))
        from console.services import upgrade_services as module
        source = mock.Mock(team_id=self.target.tenant_id)
        source.is_install_from_cloud.return_value = False
        with mock.patch.object(module, "delivery_upgrade_source", self.source):
            result = module.UpgradeService._app_template("enterprise", self.key, "0.2.26", source)
        self.assertEqual(result["apps"], self.old_manifest["apps"])

    def test_upgrade_comparison_loads_published_delivery_through_the_installed_legacy_key(self):
        self.publish()
        from console.services import upgrade_services as module
        source = mock.Mock(team_id=self.target.tenant_id)
        source.is_install_from_cloud.return_value = False
        with mock.patch.object(module, "delivery_upgrade_source", self.source):
            result = module.UpgradeService._app_template("enterprise", self.key, "0.2.27", source)
        self.assertEqual(result["group_key"], self.key)
        self.assertEqual(result["apps"][0]["share_image"], "new/web:27")

    def test_component_upgrade_listing_passes_the_target_team(self):
        from console.services import market_app_service as module
        source = mock.Mock(group_key=self.key, version="0.2.26")
        source.is_install_from_cloud.return_value = False
        source.get_market_name.return_value = None
        source.get_template_update_time.return_value = None
        service = SimpleNamespace(tenant_id=self.target.tenant_id, service_id="target-web")
        with mock.patch.object(module.service_source_repo, "get_service_source", return_value=source), \
                mock.patch.object(module, "delivery_upgrade_source", self.source):
            self.publish()
            result = module.market_app_service.list_upgradeable_versions(self.target, service)
        self.assertEqual(result, ["0.2.27"])

    def test_no_name_based_or_cross_enterprise_source_matching(self):
        self.publish()
        self.assertIsNone(self.source.template("other-enterprise", self.key))
        self.old.group_id = 0
        self.old.save()
        self.assertIsNone(self.source.template("enterprise", self.key))

    def test_ambiguous_historical_sources_are_not_automatically_mapped(self):
        self.publish()
        self.old.pk = None
        self.old.group_id = self.app.ID + 100
        self.old.version = "0.2.25"
        self.old.save()
        self.assertIsNone(self.source.template("enterprise", self.key))

    def test_source_team_region_and_catalog_type_are_verified(self):
        for field, value in [("team_name", "other-team"), ("region_name", "other-region"),
                             ("enterprise_id", "other-enterprise")]:
            with self.subTest(field=field):
                original = getattr(self.template, field)
                setattr(self.template, field, value)
                self.template.save()
                self.assertIsNone(self.source.template("enterprise", self.key))
                setattr(self.template, field, original)
                self.template.save()
        self.catalog.scope = "team"
        self.catalog.save()
        self.assertIsNone(self.source.template("enterprise", self.key))

    def test_missing_target_team_keeps_legacy_versions_without_exposing_private_delivery(self):
        self.assertEqual(self.options(None), ["0.2.26"])

    def test_component_comparison_reads_the_same_published_version_as_application_upgrade(self):
        self.publish()
        from console.services.app_actions.properties_changes import get_upgrade_app_template, get_template_component
        source = mock.Mock(team_id=self.target.tenant_id, group_key=self.key, service_share_uuid="legacy+web")
        source.is_install_from_cloud.return_value = False
        pc = SimpleNamespace(install_from_cloud=False, service_source=source)
        with mock.patch("console.services.delivery_upgrade_source.delivery_upgrade_source", self.source):
            result = get_upgrade_app_template(self.target, "0.2.27", pc)
        self.assertEqual(get_template_component(result, source)["share_image"], "new/web:27")

    def test_manifest_remapping_does_not_change_environment_values_or_new_components(self):
        manifest = copy.deepcopy(self.frozen)
        manifest["apps"][0]["service_env_map_list"] = [{"attr_name": "REFERENCE", "attr_value": "web"}]
        manifest["apps"].append({
            "service_id": "new-component",
            "service_key": "new-component",
            "service_share_uuid": "new+component"
        })
        manifest["app_config_groups"] = [{"component_keys": ["web"]}]
        result = self.source._legacy_manifest("enterprise", self.key, manifest)
        self.assertEqual(result["apps"][0]["service_env_map_list"][0]["attr_value"], "web")
        self.assertEqual(result["apps"][1], manifest["apps"][1])
        self.assertEqual(result["app_config_groups"][0]["component_keys"], ["legacy-web"])

    def test_published_version_without_synced_manifest_is_rejected(self):
        listing = self.publish()
        listing.publication_task.result = {}
        listing.publication_task.save()
        with self.assertRaises(DeliveryError) as error:
            self.source.manifest("enterprise", self.key, "0.2.27", "production")
        self.assertEqual(error.exception.status, 409)

    def test_single_component_upgrade_registers_the_delivery_manifest_as_an_external_template(self):
        self.publish()
        from console.services import upgrade_services as module
        source = mock.Mock(team_id=self.target.tenant_id)
        source.is_install_from_cloud.return_value = False
        group = SimpleNamespace(group_key=self.key)
        with mock.patch.object(module, "delivery_upgrade_source", self.source), \
                mock.patch.object(module.tenant_service_group_repo, "get_component_group", return_value=group), \
                mock.patch.object(module.service_source_repo, "get_service_source", return_value=source), \
                mock.patch.object(module, "AppUpgrade") as executor, \
                mock.patch.object(module.upgrade_service, "_reconcile_rbd_plugin"):
            module.upgrade_service.upgrade_component(
                self.target, SimpleNamespace(region_name="region"), SimpleNamespace(enterprise_id="enterprise"),
                SimpleNamespace(ID=42),
                SimpleNamespace(upgrade_group_id=92,
                                tenant_id=self.target.tenant_id,
                                component_id="target-web",
                                service_key="legacy-web"), "0.2.27")
        self.assertTrue(executor.call_args.kwargs["is_delivery_source"])
        self.assertEqual(executor.call_args.args[7]["group_key"], self.key)

    def test_native_delivery_sources_still_use_their_own_identity(self):
        key = self.template.id.hex
        self.assertEqual(self.source.model("enterprise", key).app_id, key)
        self.assertEqual([row.version for row in self.source.version_options("enterprise", key, "source")], ["0.2.27"])
        self.assertEqual(self.source.version_options("enterprise", key, None), [])
        self.assertEqual(self.source.manifest("enterprise", key, "0.2.27", "source"), self.frozen)
        self.assertIsNone(self.source.template("enterprise", "invalid-template-key"))
        self.assertIsNone(self.source.manifest("enterprise", "invalid-template-key", "0.2.27", "source"))

    def test_incomplete_snapshot_and_missing_source_records_do_not_define_a_legacy_origin(self):
        self.old.is_complete = False
        self.old.save()
        self.assertIsNone(self.source.template("enterprise", self.key))
        self.old.is_complete, self.old.template_type = True, "application_version"
        self.old.save()
        self.assertIsNone(self.source.template("enterprise", self.key))
        self.old.template_type = "application_template"
        self.old.save()
        self.catalog.create_team = "unrelated-team"
        self.catalog.save()
        self.assertIsNone(self.source.template("enterprise", self.key))
        self.catalog.create_team = "source"
        self.catalog.save()
        self.owner.enterprise_id = "other-enterprise"
        self.owner.save()
        self.assertIsNone(self.source.template("enterprise", self.key))
        self.owner.enterprise_id = "enterprise"
        self.owner.save()
        self.app.delete()
        self.assertIsNone(self.source.template("enterprise", self.key))

    def test_corrupt_legacy_manifest_is_rejected_without_using_component_names(self):
        self.publish()
        self.old.app_template = "invalid-json"
        self.old.save()
        with self.assertRaises(DeliveryError) as error:
            self.source.manifest("enterprise", self.key, "0.2.27", "production")
        self.assertEqual(error.exception.status, 409)
