"""Existing published desktop disks must not depend on their retired input URI."""
# capability_id: rainbond-console.vm-source.qualified-existing-artifact
import copy
import json
from types import SimpleNamespace
from unittest import mock

# Reuse the repository's dependency setup; the view, resolver and ORM stay real.
from console.tests.vm_asset_instantiation_test import (ComponentK8sAttributes, TenantServiceInfo, VirtualMachineImage,
                                                       VMRunCreateView, APIRequestFactory, VMDK_TRACKING_PATCH, VMDK_VIEW_PATCH,
                                                       vms)
from django.test import TestCase
from www.models.main import Tenants

TENANT = "d" * 32
REGION = "qualified-region"
TEAM = "qualified-team"
VERSION = "20261203010001"
EVENT = "e" * 32


class QualifiedExistingArtifactTests(TestCase):
    def setUp(self):
        self.sequence = 0
        Tenants.objects.create(tenant_id=TENANT, tenant_name=TEAM, namespace="qualified-ns", enterprise_id="enterprise")

    def fixture(self, disk_format="vmdk", original="", **version_changes):
        self.sequence += 1
        sid = "a{:031x}".format(self.sequence)
        image = "registry.example/qualified-ns:vm-" + sid
        asset = VirtualMachineImage.objects.create(tenant_id=TENANT,
                                                   name="published-{}-{}".format(disk_format, self.sequence),
                                                   image_url=image,
                                                   format=disk_format,
                                                   os_name="Windows 10",
                                                   source_type="upload",
                                                   source_uri=original,
                                                   status="ready",
                                                   extra_json=json.dumps({
                                                       "vm_source_media":
                                                       "disk",
                                                       "vm_source_media_status":
                                                       "verified",
                                                       "source_format":
                                                       disk_format,
                                                       "disks": [{
                                                           "disk_role": "root",
                                                           "source_type": "registry",
                                                           "image_url": image,
                                                           "format": disk_format,
                                                           "source_uri": original,
                                                           "checksum": "stale-input-checksum"
                                                       }]
                                                   }))
        source = TenantServiceInfo.objects.create(tenant_id=TENANT,
                                                  service_id=sid,
                                                  service_alias="grsource" + str(self.sequence),
                                                  service_cname="original",
                                                  service_region=REGION,
                                                  image=image,
                                                  git_url=original,
                                                  extend_method="vm",
                                                  service_source="vm_run",
                                                  create_status="complete",
                                                  version=VERSION)
        ComponentK8sAttributes.objects.create(tenant_id=TENANT,
                                              component_id=sid,
                                              name="vm_asset_id",
                                              save_type="string",
                                              attribute_value=str(asset.ID))
        row = {
            "service_id": sid,
            "build_version": VERSION,
            "event_id": EVENT,
            "kind": "build_from_vm",
            "final_status": "success",
            "delivered_type": "image",
            "image_name": image,
            "delivered_path": image,
            "vm_source_media": "disk"
        }
        row.update(version_changes)
        return asset, source, {"code": 200, "bean": {"deploy_version": VERSION, "list": [row]}}

    def invoke(self, asset, response, replacement=None):
        view = VMRunCreateView()
        view.tenant = SimpleNamespace(tenant_id=TENANT, tenant_name=TEAM, namespace="qualified-ns", enterprise_id="enterprise")
        view.response_region = REGION
        view.user = SimpleNamespace(pk=1, nick_name="tester")
        request = view.initialize_request(APIRequestFactory().post("/console/teams/qualified-team/apps/vm_run", {
            "group_id": 7,
            "service_cname": "reuse-" + str(self.sequence),
            "k8s_component_name": "reuse-" + str(self.sequence),
            "image_name": asset.name,
            "asset_id": asset.ID,
            "source_type": "existing",
            "format": asset.format,
            "status": "ready",
            "vm_source_media": "disk",
            "vm_source_media_status": "verified",
            "builder_runtime_image": asset.image_url,
        },
                                                                   format="json"))
        new_sid = "b{:031x}".format(self.sequence)
        service = SimpleNamespace(service_id=new_sid,
                                  service_alias="grreuse",
                                  service_source="vm_run",
                                  create_status="creating",
                                  save=mock.Mock(),
                                  to_dict=lambda: {"service_id": new_sid})
        before = copy.deepcopy({k: getattr(asset, k) for k in ("format", "image_url", "source_uri", "extra_json")})
        created = (200, "created", service)
        source_resolver = vms.resolve_vm_disk_build_source
        from console.views.app_create.vm_run import vm_repo
        asset_reader = vm_repo.get_vm_image_instance_by_id
        with mock.patch(VMDK_VIEW_PATCH + "app_service.is_k8s_component_name_duplicate", return_value=False), \
                mock.patch(VMDK_VIEW_PATCH + "vms.ensure_vm_platform_running"), \
                mock.patch(VMDK_TRACKING_PATCH, return_value=None), \
                mock.patch.object(vm_repo, "get_vm_image_instance_by_id", wraps=asset_reader,
                                  side_effect=[asset, replacement] if replacement is not None else None), \
                mock.patch(VMDK_VIEW_PATCH + "app_service.create_vm_run_app", return_value=created) as create, \
                mock.patch(VMDK_VIEW_PATCH + "group_service.add_service_to_group", return_value=(200, "success")), \
                mock.patch("console.services.virtual_machine.region_api.get_service_build_versions", return_value=response,
                           side_effect=response if callable(response) else None), \
                mock.patch.object(vms, "resolve_vm_disk_build_source", wraps=source_resolver) as original_source, \
                mock.patch.object(vms, "bind_vm_builder_runtime_asset", wraps=vms.bind_vm_builder_runtime_asset) as bind:
            result = view.post(request)
        asset.refresh_from_db()
        self.assertEqual(before, {k: getattr(asset, k) for k in before})
        return result, create, original_source, bind, service

    def test_real_existing_view_uses_qualified_registry_without_original_input(self):
        for disk_format in ("vmdk", "vdi", "vhd", "vhdx"):
            for original in ("", "/grdata/source-already-cleaned", "/grdata/package_build/temp/events/old-upload-event",
                             "https://gone.invalid/original." + disk_format):
                with self.subTest(disk_format=disk_format, original=original):
                    asset, source, response = self.fixture(disk_format, original)
                    immutable_response = copy.deepcopy(response)
                    result, create, original_source, bind, service = self.invoke(asset, response)
                    self.assertEqual(200, result.status_code)
                    self.assertEqual(asset.image_url, create.call_args.args[5])
                    self.assertEqual(("", ""), create.call_args.args[7:9])
                    original_source.assert_not_called()
                    bind.assert_not_called()
                    service.save.assert_not_called()
                    attrs = {
                        r.name: r.attribute_value
                        for r in ComponentK8sAttributes.objects.filter(component_id=service.service_id)
                    }
                    root = json.loads(attrs["vm_disk_imports"])["disk"]
                    self.assertEqual("registry", root["source_type"])
                    self.assertEqual(asset.image_url, root["image_url"])
                    self.assertEqual(disk_format, root["format"])
                    self.assertEqual("", root["checksum"])
                    self.assertEqual(original, root["source_uri"])
                    self.assertEqual(disk_format, attrs["vm_boot_source_format"])
                    self.assertEqual("uefi", attrs["vm_boot_mode"])
                    source.refresh_from_db()
                    self.assertEqual(asset.image_url, source.image)
                    self.assertEqual(original, source.git_url)
                    self.assertEqual(VERSION, source.version)
                    self.assertEqual(immutable_response, response)

    def test_forged_or_unbound_media_cannot_skip_legacy_source_validation(self):
        changes = [
            {
                "vm_source_media": ""
            },
            {
                "vm_source_media": "forged-disk"
            },
            {
                "service_id": "f" * 32
            },
            {
                "event_id": "not-a-build-event"
            },
            {
                "kind": "build_from_image"
            },
            {
                "final_status": "failure"
            },
            {
                "build_version": "20261203010002"
            },
            {
                "image_name": "registry.example/another:artifact"
            },
            {
                "delivered_path": "foreign.example/qualified-ns:wrong"
            },
        ]
        for change in changes:
            with self.subTest(change=change):
                asset, _, response = self.fixture(**change)
                result, create, _, _, _ = self.invoke(asset, response)
                self.assertEqual(400, result.status_code)
                create.assert_not_called()

    def test_foreign_region_or_team_source_does_not_qualify_asset(self):
        for media in ("disk", "iso"):
            for field, value in (("service_region", "another-region"), ("tenant_id", "foreign-team")):
                with self.subTest(field=field, media=media):
                    asset, source, response = self.fixture(vm_source_media=media)
                    setattr(source, field, value)
                    source.save(update_fields=[field])
                    result, create, _, _, _ = self.invoke(asset, response)
                    self.assertEqual(400, result.status_code)
                    create.assert_not_called()

    def test_legacy_existing_asset_with_managed_original_keeps_republication(self):
        original = "/grdata/package_build/temp/events/legacy-existing-event"
        asset, _, response = self.fixture(original=original, vm_source_media="")
        result, create, original_source, _, service = self.invoke(asset, response)
        self.assertEqual(200, result.status_code)
        original_source.assert_called_once()
        self.assertEqual(original, create.call_args.args[8])
        service.save.assert_called_once_with(update_fields=["image"])
        attrs = {r.name: r.attribute_value for r in ComponentK8sAttributes.objects.filter(component_id=service.service_id)}
        root = json.loads(attrs["vm_disk_imports"])["disk"]
        self.assertEqual("qualified-ns:vm-" + service.service_id, root["image_url"])

    def test_current_region_clone_proof_governs_view_and_downstream_root_import(self):
        asset, owner, owner_response = self.fixture()
        owner.service_region = "foreign-region"
        owner.save(update_fields=["service_region"])
        clone_sid = "c" * 32
        TenantServiceInfo.objects.create(tenant_id=TENANT,
                                         service_id=clone_sid,
                                         service_alias="grclone",
                                         service_cname="clone",
                                         service_region=REGION,
                                         image=asset.image_url,
                                         git_url="",
                                         extend_method="vm",
                                         service_source="vm_run",
                                         create_status="complete",
                                         version=VERSION)
        ComponentK8sAttributes.objects.create(tenant_id=TENANT,
                                              component_id=clone_sid,
                                              name="vm_asset_id",
                                              save_type="string",
                                              attribute_value=str(asset.ID))
        clone_response = copy.deepcopy(owner_response)
        clone_response["bean"]["list"][0]["service_id"] = clone_sid
        owner_response["bean"]["list"][0]["vm_source_media"] = "iso"

        def region_response(region, team, alias):
            self.assertEqual(TEAM, team)
            return clone_response if region == REGION and alias == "grclone" else owner_response

        result, create, original_source, _, service = self.invoke(asset, region_response)
        self.assertEqual(200, result.status_code)
        original_source.assert_not_called()
        self.assertEqual(asset.image_url, create.call_args.args[5])
        attrs = {r.name: r.attribute_value for r in ComponentK8sAttributes.objects.filter(component_id=service.service_id)}
        root = json.loads(attrs["vm_disk_imports"])["disk"]
        self.assertEqual("vmdk", root["format"])
        self.assertEqual(asset.image_url, root["image_url"])
        with mock.patch("console.services.virtual_machine.region_api.get_service_build_versions", side_effect=region_response):
            imports = vms.build_vm_create_disk_imports(asset=asset, region_name=REGION, tenant_name=TEAM)
        self.assertEqual(1, len(imports))
        self.assertEqual("vmdk", imports[0]["format"])

    def test_asset_reloaded_with_different_identity_or_artifact_is_rejected_before_create(self):
        for field, value in (("ID", 9999), ("tenant_id", "foreign-team"), ("image_url", "registry.example/another:image"),
                             ("format", "raw")):
            with self.subTest(field=field):
                asset, _, response = self.fixture()
                replacement = copy.copy(asset)
                setattr(replacement, field, value)
                result, create, _, _, _ = self.invoke(asset, response, replacement=replacement)
                self.assertEqual(400, result.status_code)
                create.assert_not_called()

    def test_authoritative_iso_keeps_the_existing_installer_path(self):
        asset, _, response = self.fixture(vm_source_media="iso")
        result, create, original_source, _, service = self.invoke(asset, response)
        self.assertEqual(200, result.status_code)
        original_source.assert_not_called()
        self.assertEqual(asset.image_url, create.call_args.args[5])
        attrs = {r.name: r.attribute_value for r in ComponentK8sAttributes.objects.filter(component_id=service.service_id)}
        self.assertEqual("iso", attrs["vm_boot_source_format"])
        self.assertNotIn("vm_disk_imports", attrs)
