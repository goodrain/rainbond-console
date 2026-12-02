"""Trusted Region VM media projections; stored declarations remain unchanged."""

import copy
import json
from types import SimpleNamespace
from unittest import mock

# Reuse the existing dependency stubs and Django setup, without duplicating them.
from console.tests.virtual_machine_service_test import vms
from django.test import SimpleTestCase

TENANT = "tenant-source-media"
TEAM = "source-media-team"
REGION = "source-media-region"
SID = "1" * 32
EVENT = "2" * 32
UPLOAD_EVENT = "3" * 32
VERSION = "20261203010001"
IMAGE = "source-media-ns:vm-" + SID
DELIVERED = "goodrain.me/" + IMAGE
SOURCE_ALIAS = "grsource"
REQUIRED_FIELDS = ("vm_source_media", "vm_source_media_status", "declared_format", "effective_format")


def make_asset(declared="img", **changes):
    values = {
        "ID": 71,
        "tenant_id": TENANT,
        "name": "declared-source-image",
        "format": declared,
        "image_url": IMAGE,
        "source_type": "url",
        "source_uri": "https://example.invalid/original-source.img",
        "extra_json": "{}",
        "labels_json": "{}",
        "source_asset_id": None,
        "build_event_id": UPLOAD_EVENT,
        "arch": "amd64",
        "os_name": "Alpine Linux",
        "size_bytes": 66060288,
        "checksum": "",
        "status": "ready",
        "clone_mode": "",
        "is_public_template": False,
        "boot_mode": "bios",
        "storage_backend": "nfs-storage",
        "create_time": None,
        "update_time": None,
        "save": mock.Mock(),
    }
    values.update(changes)
    return SimpleNamespace(**values)


def make_source(image=IMAGE):
    return SimpleNamespace(tenant_id=TENANT,
                           service_id=SID,
                           service_alias=SOURCE_ALIAS,
                           service_region=REGION,
                           image=image,
                           extend_method="vm")


def make_version(media="iso", **changes):
    value = {
        "service_id": SID,
        "event_id": EVENT,
        "build_version": VERSION,
        "kind": "build_from_vm",
        "final_status": "success",
        "delivered_type": "image",
        "delivered_path": DELIVERED,
        "image_name": IMAGE,
        "finish_time": "2026-12-03T01:00:00Z",
        "vm_source_media": media,
    }
    value.update(changes)
    return value


def build_list(rows, active=VERSION):
    return {"code": 200, "bean": {"deploy_version": active, "list": rows}}


def projection(media="iso", declared="img", effective="iso"):
    return {
        "vm_source_media": media,
        "vm_source_media_status": "verified",
        "declared_format": declared,
        "effective_format": effective
    }


class VMSourceMediaTests(SimpleTestCase):
    def resolve(self, asset, response, source=None, lookup_error=None, api_error=None):
        original = {
            key: copy.deepcopy(getattr(asset, key))
            for key in ("name", "format", "image_url", "source_uri", "extra_json", "build_event_id", "source_asset_id")
        }
        with mock.patch.object(vms, "_get_vm_source_media_service", return_value=source,
                               side_effect=lookup_error, create=True), \
                mock.patch("console.services.virtual_machine.region_api.get_service_build_versions",
                           return_value=response, side_effect=api_error) as reader:
            result = vms._resolve_vm_source_media(asset, region_name=REGION, tenant_name=TEAM)
        self.assertIsInstance(result, dict)
        self.assertEqual(original, {key: getattr(asset, key) for key in original})
        asset.save.assert_not_called()
        return result, reader

    def assert_unknown(self, result, declared="img"):
        self.assertEqual(
            {
                "vm_source_media": "",
                "vm_source_media_status": "legacy_unknown",
                "declared_format": declared,
                "effective_format": declared,
            }, {key: result[key]
                for key in REQUIRED_FIELDS})

    # capability_id: rainbond-console.vm-source.trusted-media
    def test_authoritative_iso_overrides_img_and_uses_actual_build_event_not_upload_event(self):
        external = "harbor.example/team/disk:tag"
        # Relative references use the Region's configured registry. Complete
        # references retain their own registry and must never gain a prefix.
        for image, delivered in ((IMAGE, DELIVERED), (IMAGE, "harbor.example/" + IMAGE), (DELIVERED, DELIVERED), (external,
                                                                                                                  external)):
            with self.subTest(image=image, delivered=delivered):
                asset = make_asset(build_event_id=UPLOAD_EVENT, image_url=image)
                version = make_version(image_name=image, delivered_path=delivered)
                result, reader = self.resolve(asset, build_list([version]), make_source(image))
                self.assertEqual(projection(), {key: result[key] for key in REQUIRED_FIELDS})
                reader.assert_called_once_with(REGION, TEAM, SOURCE_ALIAS)
                self.assertNotEqual(UPLOAD_EVENT, EVENT)

    def test_authoritative_disk_preserves_each_declared_native_disk_format(self):
        for declared in ("qcow2", "raw", "img", "vmdk", "vdi", "vhd", "vhdx"):
            with self.subTest(declared=declared):
                result, _ = self.resolve(make_asset(declared), build_list([make_version("disk")]), make_source())
                self.assertEqual(projection("disk", declared, declared), {key: result[key] for key in REQUIRED_FIELDS})

    def test_authoritative_disk_overrides_declared_iso_with_generic_img(self):
        result, _ = self.resolve(make_asset("iso"), build_list([make_version("disk")]), make_source())
        self.assertEqual(projection("disk", "iso", "img"), {key: result[key] for key in REQUIRED_FIELDS})

    def test_missing_blank_or_invalid_region_enum_stays_legacy_unknown(self):
        for media in (None, "", "ISO", "raw", "qcow2", False, [], {}):
            with self.subTest(media=media):
                result, _ = self.resolve(make_asset(), build_list([make_version(media)]), make_source())
                self.assert_unknown(result)
        missing = make_version()
        missing.pop("vm_source_media")
        result, _ = self.resolve(make_asset(), build_list([missing]), make_source())
        self.assert_unknown(result)

    def test_duplicate_active_version_rows_cannot_choose_a_media_result(self):
        for other_event in (EVENT, "4" * 32):
            with self.subTest(other_event=other_event):
                rows = [make_version(), make_version("disk", event_id=other_event)]
                result, _ = self.resolve(make_asset(), build_list(rows), make_source())
                self.assert_unknown(result)

    def test_active_version_requires_success_own_identity_and_exact_artifact_fields(self):
        cases = (
            {
                "service_id": "5" * 32
            },
            {
                "kind": "build_from_image"
            },
            {
                "event_id": ""
            },
            {
                "event_id": "not-a-build-event"
            },
            {
                "final_status": "failure"
            },
            {
                "final_status": ""
            },
            {
                "delivered_type": "slug"
            },
            {
                "delivered_path": ""
            },
            {
                "delivered_path": "goodrain.me/foreign-ns:vm-" + SID
            },
            {
                "image_name": "source-media-ns:vm-" + "6" * 32
            },
            {
                "image_name": ""
            },
        )
        for changed in cases:
            with self.subTest(changed=changed):
                result, _ = self.resolve(make_asset(), build_list([make_version(**changed)]), make_source())
                self.assert_unknown(result)
        for image in (DELIVERED, "harbor.example/team/disk:tag"):
            registry, repository = image.split("/", 1)
            wrong_registry = "foreign.example/" + repository
            mismatches = (
                {
                    "delivered_path": wrong_registry
                },
                {
                    "delivered_path": registry + "/different/" + repository
                },
                {
                    "delivered_path": image.rsplit(":", 1)[0] + ":different-tag"
                },
                {
                    "image_name": wrong_registry
                },
            )
            for changed in mismatches:
                with self.subTest(anchored_image=image, changed=changed):
                    asset = make_asset(image_url=image)
                    version = make_version(**{"image_name": image, "delivered_path": image, **changed})
                    result, _ = self.resolve(asset, build_list([version]), make_source(image))
                    self.assert_unknown(result)

    def test_missing_nonactive_or_failed_current_version_never_falls_back_to_older_success(self):
        older = make_version(build_version="20261202010001", event_id="7" * 32)
        responses = (
            build_list([older]),
            build_list([make_version()], active=""),
            build_list([make_version(final_status="failure"), older]),
            build_list([make_version(final_status=""), older]),
        )
        for response in responses:
            with self.subTest(response=response):
                result, _ = self.resolve(make_asset(), response, make_source())
                self.assert_unknown(result)

    def test_unmapped_or_unavailable_source_never_queries_region_or_grants_media_trust(self):
        for error in (None, RuntimeError("synthetic source lookup unavailable")):
            with self.subTest(error_type=type(error).__name__):
                result, reader = self.resolve(make_asset(), build_list([make_version()]), lookup_error=error)
                self.assert_unknown(result)
                reader.assert_not_called()

    def test_region_exceptions_or_malformed_envelopes_fail_closed(self):
        for response in (None, [], {}, {"bean": None}, {"bean": []}, {"bean": {"deploy_version": VERSION, "list": None}}):
            with self.subTest(response=response):
                result, _ = self.resolve(make_asset(), response, make_source())
                self.assert_unknown(result)
        result, _ = self.resolve(make_asset(), None, make_source(), api_error=RuntimeError("synthetic region unavailable"))
        self.assert_unknown(result)

    def test_client_extra_ready_status_and_declared_names_cannot_certify_actual_media(self):
        extra = {
            "vm_source_media": "iso",
            "vm_source_media_status": "verified",
            "actual_media": "iso",
            "source_service_id": SID,
            "source_build_event": EVENT,
            "source_build_version": VERSION
        }
        for source, response in ((None, build_list([make_version()])), (make_source(), build_list([make_version("")]))):
            with self.subTest(source_mapped=source is not None):
                asset = make_asset(name="client-label.iso",
                                   source_uri="https://example.invalid/client-label.iso",
                                   status="ready",
                                   extra_json=json.dumps(extra),
                                   build_event_id=EVENT)
                result, _ = self.resolve(asset, response, source)
                self.assert_unknown(result)

    def test_asset_serialization_projects_effective_format_and_marker_without_saving(self):
        for media, declared, effective in (("iso", "img", "iso"), ("disk", "iso", "img")):
            with self.subTest(media=media):
                asset = make_asset(declared)
                before = (asset.format, asset.name, asset.source_uri, asset.extra_json)
                with mock.patch.object(vms, "_resolve_vm_source_media",
                                       return_value=projection(media, declared, effective), create=True), \
                        mock.patch.object(vms, "get_vm_asset_references", return_value=[]):
                    result = vms.serialize_vm_image(asset)
                self.assertEqual(effective, result["format"])
                self.assertEqual(declared, result["declared_format"])
                self.assertEqual(media, result["vm_source_media"])
                self.assertEqual("verified", result["vm_source_media_status"])
                self.assertEqual(asset.source_uri, result["source_uri"])
                self.assertEqual(before, (asset.format, asset.name, asset.source_uri, asset.extra_json))
                asset.save.assert_not_called()

    def test_profile_runtime_and_asset_agree_on_verified_effective_iso(self):
        asset, service = make_asset(), make_source()
        runtime = {"asset_id": asset.ID, "boot_source_format": "img", "disk_layout": [], "boot_mode": "bios"}
        with mock.patch.object(vms, "get_vm_runtime_config", side_effect=lambda _: copy.deepcopy(runtime)), \
                mock.patch.object(vms, "get_vm_asset_for_service", return_value=asset), \
                mock.patch.object(vms, "_resolve_vm_source_media", return_value=projection(), create=True), \
                mock.patch.object(vms, "get_vm_asset_references", return_value=[]), \
                mock.patch.object(vms, "get_vm_network_profile", return_value={}):
            result = vms.get_vm_profile(service)
        self.assertEqual("iso", result["asset"]["format"])
        self.assertEqual("iso", result["runtime"]["boot_source_format"])
        self.assertEqual("iso", result["runtime"]["vm_source_media"])
        self.assertEqual("img", asset.format)
        asset.save.assert_not_called()

    def test_disk_projection_uses_verified_iso_with_separate_installer_and_root(self):
        asset, service = make_asset(), make_source()
        runtime = {"asset_id": asset.ID, "boot_source_format": "img", "disk_layout": []}
        volumes = [{
            "ID": 1,
            "volume_name": "disk",
            "volume_path": "/disk",
            "volume_type": "vm-file",
            "volume_capacity": 1,
            "status": "mounted"
        }]
        with mock.patch.object(vms, "get_vm_runtime_config", side_effect=lambda _: copy.deepcopy(runtime)), \
                mock.patch.object(vms, "get_vm_asset_for_service", return_value=asset), \
                mock.patch.object(vms, "_resolve_vm_source_media", return_value=projection(), create=True):
            result = vms.list_vm_disks(service, volumes)
        self.assertEqual(2, len(result))
        self.assertEqual("cdrom", result[0]["device_type"])
        self.assertEqual("installer_media", result[0]["source_kind"])
        self.assertEqual("disk", result[1]["disk_key"])
        self.assertEqual("img", asset.format)
        asset.save.assert_not_called()

    def test_verified_media_does_not_reattach_explicitly_removed_legacy_installer(self):
        asset, service = make_asset("iso"), make_source()
        runtime = {
            "asset_id":
            asset.ID,
            "boot_source_format":
            "iso",
            "disk_layout": [{
                "disk_key": "disk",
                "disk_name": "disk",
                "disk_role": "root",
                "device_type": "disk",
                "source_kind": "volume",
                "order_index": 0,
            }]
        }
        volumes = [{
            "ID": 1,
            "volume_name": "disk",
            "volume_path": "/disk",
            "volume_type": "vm-file",
            "volume_capacity": 1,
            "status": "mounted"
        }]
        with mock.patch.object(vms, "get_vm_runtime_config", side_effect=lambda _: copy.deepcopy(runtime)), \
                mock.patch.object(vms, "get_vm_asset_for_service", return_value=asset), \
                mock.patch.object(vms, "_resolve_vm_source_media",
                                  return_value=projection("iso", "iso", "iso"), create=True):
            result = vms.list_vm_disks(service, volumes)
        self.assertEqual(1, len(result))
        self.assertEqual("disk", result[0]["device_type"])
        asset.save.assert_not_called()
