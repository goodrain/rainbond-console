import collections
import json
import os
from types import ModuleType, SimpleNamespace
from unittest import TestCase as UnitTestCase, mock

for attr in ("Mapping", "MutableMapping", "Sequence", "Iterable", "Iterator"):
    if not hasattr(collections, attr):
        setattr(collections, attr, getattr(collections.abc, attr))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.settings")

import sys  # noqa: E402

sys.modules.setdefault("MySQLdb", ModuleType("MySQLdb"))
if "openapi_client" not in sys.modules:
    openapi_client_module = ModuleType("openapi_client")
    configuration_module = ModuleType("openapi_client.configuration")
    rest_module = ModuleType("openapi_client.rest")

    class _DummyConfiguration(object):
        def __init__(self):
            self.client_side_validation = False
            self.host = ""
            self.api_key = {}

    class _DummyApiException(Exception):
        status = 500
        body = ""

    openapi_client_module.ApiClient = object
    openapi_client_module.MarketOpenapiApi = object
    configuration_module.Configuration = _DummyConfiguration
    rest_module.ApiException = _DummyApiException

    sys.modules["openapi_client"] = openapi_client_module
    sys.modules["openapi_client.configuration"] = configuration_module
    sys.modules["openapi_client.rest"] = rest_module

import django  # noqa: E402

django.setup()

from django.test import TestCase  # noqa: E402
from rest_framework.test import APIRequestFactory  # noqa: E402

from console.models.main import ComponentK8sAttributes  # noqa: E402
from console.repositories.virtual_machine import vm_repo  # noqa: E402
from console.services.app import app_service  # noqa: E402
from console.services.app_config import volume_service  # noqa: E402
from console.services.virtual_machine import vms  # noqa: E402
from console.views.app_config.app_domain import VirtualMachineCapabilityView  # noqa: E402
from www.models.main import (  # noqa: E402
    TenantServiceEnvVar,
    TenantServiceInfo,
    TenantServicesPort,
    VirtualMachineImage,
)


class VirtualMachineServiceTests(TestCase):
    # capability_id: console.virtual-machine.registry-root-disk
    # capability_id: console.vm-run.ssh-public-key-bootstrap
    # capability_id: console.vm-capabilities.persistent-storage-options
    # capability_id: console.vm-capabilities.persistent-storage-options

    # capability_id: console.vm-images.vmdk-source-format
    def test_vmdk_source_inference_uses_url_path_and_preserves_compression(self):
        cases = [
            ("disk.VMDK", "vmdk"),
            ("https://example.invalid/DISK.VMDK?download=1#fragment", "vmdk"),
            ("/grdata/imports/root.vmdk", "vmdk"),
            ("https://example.invalid/root.VMDK.GZ?download=1", "vmdk.gz"),
            ("root.vmdk.xz", "vmdk.xz"),
            ("root.vmdk.tar.gz", "vmdk.tar.gz"),
            ("https://example.invalid/root.QCOW2?download=1", "qcow2"),
            ("root.RAW", "raw"),
            ("root.img", "img"),
            ("root.iso", "iso"),
            ("root.raw.gz", "raw.gz"),
            ("root.qcow2.tar.xz", "tar.xz"),
            ("root.vmdk.exe", ""),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertEqual(expected, vms._infer_asset_format(source))

    # capability_id: console.vm-images.vmdk-source-format
    # capability_id: console.vm-run.source-input-boundary
    def test_vmdk_asset_metadata_is_normalized_and_unknown_format_rejected(self):
        asset = vms.create_vm_image_asset("tenant-vmdk",
                                          "source-vmdk",
                                          "tenant-vmdk:source-vmdk",
                                          source_type="upload",
                                          source_uri="/grdata/package_build/temp/events/vmdk-source-event",
                                          format=" VMDK ")
        self.assertEqual("vmdk", asset.format)
        for bad in ("unsupported-vhdx", "vmdk;invalid", "unknown", "vmdk.gz", "VMDK.XZ", "vmdk.tar.gz", 1, [], {}):
            with self.subTest(kind=type(bad).__name__), self.assertRaises(ValueError):
                vms.create_vm_image_asset("tenant-vmdk", "invalid-vmdk", "tenant-vmdk:invalid", format=bad)
        self.assertEqual(1, VirtualMachineImage.objects.filter(tenant_id="tenant-vmdk").count())
        catalog = vms.list_vm_image("tenant-vmdk")
        self.assertEqual("vmdk", catalog[0]["format"])
        for source in ("https://example.invalid/root.vmdk.gz?download=1", "/grdata/imports/root.vmdk.xz"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                vms.create_vm_image_asset("tenant-vmdk", "compressed-vmdk", "tenant-vmdk:compressed", source_uri=source)
        for source_format in ("raw", "qcow2", "iso", "raw.gz", "qcow2.xz", "tar.gz", "", "disk"):
            self.assertEqual(source_format, vms.normalize_vm_source_format(source_format))
        clone = vms.create_vm_image_asset("tenant-vmdk",
                                          "clone-vmdk",
                                          asset.image_url,
                                          source_type="clone",
                                          source_uri=asset.source_uri,
                                          format=asset.format,
                                          source_asset_id=asset.ID,
                                          clone_mode="reuse")
        cloned = vms.get_vm_asset("tenant-vmdk", str(clone.ID))
        self.assertEqual("vmdk", cloned["format"])
        self.assertEqual({"id": asset.ID, "name": asset.name}, cloned["source_asset"])
        clone.source_uri = asset.image_url
        clone.save(update_fields=["source_uri"])
        self.assertEqual(asset.source_uri, vms.resolve_vm_disk_build_source("tenant-vmdk", clone, "vmdk"))
        with self.assertRaises(ValueError):
            vms.resolve_vm_disk_build_source("another-tenant", clone, "vmdk")
        for unsafe in ("/grdata/tenant/private-image-dir", "/grdata/package_build/temp/events/../outside",
                       "/grdata/package_build/temp/events/safe..unsafe", "/grdata/package_build/temp/events/one/two"):
            asset.source_uri = unsafe
            asset.save(update_fields=["source_uri"])
            with self.subTest(unsafe=unsafe), self.assertRaises(ValueError):
                vms.resolve_vm_disk_build_source("tenant-vmdk", asset, "vmdk")

    # capability_id: console.vm-images.vmdk-runtime-root
    def test_vmdk_root_uses_validated_registry_artifact_and_never_installer_layout(self):
        source = "https://example.invalid/root.VMDK?download=1"
        asset = SimpleNamespace(format="vmdk", source_type="url", image_url="tenant-vmdk:published", source_uri=source)
        with self.assertRaises(ValueError):
            vms.build_vm_create_disk_imports(asset=asset, image_url=asset.image_url)
        imported = vms.build_vm_create_disk_imports(asset=asset,
                                                    image_url=asset.image_url,
                                                    builder_runtime_image=asset.image_url)
        self.assertEqual(1, len(imported))
        self.assertEqual("registry", imported[0]["source_type"])
        self.assertEqual("tenant-vmdk:published", imported[0]["image_url"])
        self.assertEqual(source, imported[0]["source_uri"])
        self.assertEqual("vmdk", imported[0]["format"])
        layout = vms.build_initial_vm_disk_layout(boot_source_format="vmdk", asset=asset)
        self.assertEqual(["root"], [disk["disk_role"] for disk in layout])
        self.assertEqual("disk", layout[0]["device_type"])
        template = {
            "vm": {
                "disk_layout": [{
                    "disk_role": "root",
                    "disk_key": "rootdisk",
                    "disk_name": "rootdisk",
                    "image_url": source,
                    "source_type": "http",
                    "format": "vmdk"
                }]
            }
        }
        imported = vms.build_vm_create_disk_imports(template_payload=template,
                                                    image_url="tenant-vmdk:published",
                                                    builder_runtime_image="tenant-vmdk:published")
        self.assertEqual("registry", imported[0]["source_type"])
        self.assertEqual("tenant-vmdk:published", imported[0]["image_url"])
        self.assertEqual("vmdk", imported[0]["format"])
        root = {
            "disk_role": "root",
            "disk_key": "rootdisk",
            "image": "tenant-vmdk:published",
            "source_uri": source,
            "format": "vmdk",
            "checksum": "source-checksum"
        }
        with self.assertRaises(ValueError):
            vms.build_vm_create_disk_imports(template_payload={"vm": {"disk_layout": [root]}})
        imported = vms.build_vm_create_disk_imports(template_payload={"vm": {
            "disk_layout": [root]
        }},
                                                    image_url="tenant-vmdk:published",
                                                    builder_runtime_image="tenant-vmdk:published")
        self.assertEqual("registry", imported[0]["source_type"])
        self.assertEqual("", imported[0]["checksum"])
        declared = {
            "vm": {
                "boot_source_format": "vmdk",
                "disk_layout": [{
                    **root, "format": "",
                    "source_uri": "https://example.invalid/download"
                }]
            }
        }
        self.assertEqual("vmdk", vms.infer_vm_boot_source_format(template_payload=declared))
        self.assertEqual(
            "registry",
            vms.build_vm_create_disk_imports(template_payload=declared,
                                             image_url="tenant-vmdk:published",
                                             builder_runtime_image="tenant-vmdk:published")[0]["source_type"])
        for transport in ("https://example.invalid/data.vmdk", "tenant-vmdk:unverified-data"):
            with self.subTest(transport=transport), self.assertRaises(ValueError):
                vms.build_vm_create_disk_imports(
                    image_url="tenant-vmdk:root",
                    boot_source_format="qcow2",
                    template_payload={"data_disks": [{
                        "disk_key": "data-vmdk",
                        "image_url": transport,
                        "format": "vmdk"
                    }]})
        for disguised in ("qcow2", "raw", "img"):
            with self.subTest(disguised=disguised), self.assertRaises(ValueError):
                vms.build_vm_create_disk_imports(image_url="tenant-vmdk:root",
                                                 boot_source_format="qcow2",
                                                 template_payload={
                                                     "data_disks": [{
                                                         "disk_key": "data-vmdk",
                                                         "image_url": "https://example.invalid/DATA.VMDK?download=1",
                                                         "format": disguised
                                                     }]
                                                 })
        converted_data = {
            "data_disks": [{
                "disk_key": "converted-data",
                "image_url": "tenant-vmdk:data-qcow2",
                "source_uri": "https://example.invalid/original.vmdk",
                "source_type": "registry",
                "format": "qcow2"
            }]
        }
        imported = vms.build_vm_create_disk_imports(template_payload=converted_data,
                                                    image_url="tenant-vmdk:root",
                                                    boot_source_format="qcow2")
        self.assertEqual("qcow2", imported[1]["format"])
        self.assertEqual("tenant-vmdk:data-qcow2", imported[1]["image_url"])
        with self.assertRaises(ValueError):
            vms.build_vm_create_disk_imports(image_url=source, boot_source_format="vmdk")
        with self.assertRaises(ValueError):
            vms.build_vm_create_disk_imports(image_url="tenant-vmdk:published",
                                             boot_source_format="vmdk",
                                             builder_runtime_image="tenant-vmdk:other-service")
        declared_data = {
            "data_disks": [{
                "disk_key": "same-build",
                "image_url": "tenant-vmdk:published",
                "source_type": "registry",
                "format": "vmdk",
                "checksum": "source-checksum"
            }]
        }
        imported = vms.build_vm_create_disk_imports(template_payload=declared_data,
                                                    image_url="tenant-vmdk:published",
                                                    boot_source_format="vmdk",
                                                    builder_runtime_image="tenant-vmdk:published")
        self.assertEqual("vmdk", imported[1]["format"])
        self.assertEqual("", imported[1]["checksum"])

    # capability_id: console.vm-images.single-conversion-import
    def test_builder_runtime_asset_preserves_plain_disk_source_formats(self):
        for source_format in ("qcow2", "raw", "img", "vmdk", "vdi", "vhd", "vhdx"):
            artifact_format = source_format
            with self.subTest(source_format=source_format):
                source = "https://example.invalid/root." + source_format
                asset = SimpleNamespace(format=source_format,
                                        image_url="tenant-ns:input",
                                        extra_json=json.dumps({"existing_metadata": "preserved"}),
                                        status="pending",
                                        save=mock.Mock())
                vms.bind_vm_builder_runtime_asset(asset, "tenant-ns:vm-owned", source_format, source)
                self.assertEqual(artifact_format, asset.format)
                self.assertEqual("tenant-ns:vm-owned", asset.image_url)
                self.assertEqual("pending", asset.status)
                metadata = json.loads(asset.extra_json)
                self.assertEqual(source_format, metadata["source_format"])
                self.assertEqual(source, metadata["source_uri"])
                self.assertEqual("preserved", metadata["existing_metadata"])
                self.assertEqual(artifact_format, metadata["disks"][0]["format"])
                self.assertEqual("registry", metadata["disks"][0]["source_type"])
                self.assertEqual("", metadata["disks"][0]["checksum"])
                imported = vms.build_vm_create_disk_imports(image_url=asset.image_url,
                                                            source_uri=source,
                                                            boot_source_format=source_format,
                                                            builder_runtime_image=asset.image_url)
                self.assertEqual(artifact_format, imported[0]["format"])
                self.assertEqual("", imported[0]["checksum"])
                asset.save.assert_called_once_with(update_fields=["image_url", "format", "extra_json"])

    # capability_id: console.vm-images.single-conversion-import
    def test_plain_disk_formats_are_inferred_and_single_file_wrappers_rejected(self):
        for disk_format in ("qcow2", "raw", "img", "vmdk", "vdi", "vhd", "vhdx", "iso"):
            with self.subTest(disk_format=disk_format):
                source = "https://example.invalid/ROOT.{}?download=1#fragment".format(disk_format.upper())
                self.assertEqual(disk_format, vms._infer_asset_format(source))
                encoded = "https://example.invalid/ROOT%2e{}?download=disk.iso".format(disk_format.upper())
                self.assertEqual(disk_format, vms._infer_asset_format(encoded))
                self.assertEqual(disk_format, vms.normalize_vm_source_format(" " + disk_format.upper() + " ", source))
                layout = vms.build_initial_vm_disk_layout(boot_source_format=disk_format)
                expected = ["installer", "root"] if disk_format == "iso" else ["root"]
                self.assertEqual(expected, [disk["disk_role"] for disk in layout])
        for disk_format in ("vmdk", "vdi", "vhd", "vhdx"):
            for wrapper in ("gz", "xz", "tar", "tar.gz", "tar.xz"):
                wrapped = disk_format + "." + wrapper
                with self.subTest(wrapped=wrapped):
                    source = "https://example.invalid/root." + wrapped + "?download=1"
                    self.assertEqual(wrapped, vms._infer_asset_format(source))
                    with self.assertRaises(ValueError):
                        vms.normalize_vm_source_format(wrapped)
                    with self.assertRaises(ValueError):
                        vms.normalize_vm_source_format(disk_format, source)

    # capability_id: console.vm-images.single-conversion-import
    def test_single_file_data_disk_requires_owned_publication_and_keeps_source_format(self):
        for disk_format in ("qcow2", "raw", "img", "vmdk", "vdi", "vhd", "vhdx"):
            image = "tenant-ns:vm-" + disk_format
            source = "https://example.invalid/root." + disk_format
            disk = {
                "disk_key": "data",
                "source_type": "registry",
                "image_url": image,
                "format": disk_format,
                "source_uri": source,
                "checksum": "source-checksum"
            }
            with self.subTest(disk_format=disk_format):
                imports = vms.build_vm_create_disk_imports(image_url=image,
                                                           boot_source_format=disk_format,
                                                           builder_runtime_image=image,
                                                           template_payload={"data_disks": [disk]})
                self.assertEqual(disk_format, imports[0]["format"])
                self.assertEqual(disk_format, imports[1]["format"])
                self.assertEqual("", imports[1]["checksum"])
                self.assertEqual(source, imports[1]["source_uri"])
                if disk_format in ("qcow2", "raw", "img"):
                    continue
                with self.assertRaises(ValueError):
                    vms.build_vm_create_disk_imports(image_url=image,
                                                     boot_source_format="qcow2",
                                                     template_payload={"data_disks": [disk]})
                for disguise in ("qcow2", "raw", "img"):
                    with self.subTest(disguise=disguise), self.assertRaises(ValueError):
                        vms.build_vm_create_disk_imports(image_url=image,
                                                         boot_source_format="qcow2",
                                                         template_payload={
                                                             "data_disks": [{
                                                                 **disk, "source_type": "http",
                                                                 "image_url": source,
                                                                 "format": disguise
                                                             }]
                                                         })

    # capability_id: console.vm-images.vmdk-runtime-root
    def test_legacy_converted_vmdk_root_keeps_qcow2_without_new_build(self):
        image = "tenant-ns:legacy-qcow2"
        source = "https://example.invalid/original.vmdk"
        asset = SimpleNamespace(format="qcow2",
                                image_url=image,
                                source_uri=source,
                                extra_json=json.dumps({
                                    "source_format":
                                    "vmdk",
                                    "disks": [{
                                        "disk_role": "root",
                                        "disk_key": "rootdisk",
                                        "image_url": image,
                                        "source_uri": source,
                                        "source_type": "registry",
                                        "format": "qcow2"
                                    }]
                                }))
        imported = vms.build_vm_create_disk_imports(asset=asset, image_url=image)
        self.assertEqual("registry", imported[0]["source_type"])
        self.assertEqual(image, imported[0]["image_url"])
        self.assertEqual("qcow2", imported[0]["format"])
        self.assertEqual(source, imported[0]["source_uri"])

    def _create_vm_service(self, tenant_id, service_id, image, extend_method="vm", create_status="complete"):
        return TenantServiceInfo.objects.create(
            service_id=service_id,
            tenant_id=tenant_id,
            service_key=service_id,
            service_alias=service_id,
            service_cname=service_id,
            service_region="demo-region",
            category="application",
            version="v1",
            image=image,
            extend_method=extend_method,
            create_status=create_status,
            k8s_component_name="{}-k8s".format(service_id)
        )

    def test_build_vm_runtime_attrs_maps_ssh_inputs_and_preserves_uefi_firmware_mode(self):
        attrs = vms._build_vm_runtime_attrs({
            "os_name": "Ubuntu 24.04",
            "ssh_username": "ubuntu",
            "ssh_public_key": "ssh-ed25519 AAAA",
            "boot_mode": "uefi",
            "boot_source_format": "qcow2",
        })

        self.assertEqual("Ubuntu 24.04", attrs["vm_os_name"])
        self.assertEqual("ubuntu", attrs["vm_ssh_username"])
        self.assertEqual("ssh-ed25519 AAAA", attrs["vm_ssh_authorized_key"])
        self.assertEqual("uefi", attrs["vm_boot_mode"])
        self.assertEqual("qcow2", attrs["vm_boot_source_format"])

    def test_vm_persistent_storage_options_share_service_options_and_filter_unavailable_types(self):
        tenant = SimpleNamespace(tenant_name="demo-team")
        service = SimpleNamespace(service_region="demo-region")
        region_options = [
            {"volume_type": "sharedcfs", "name_show": "Shared CFS", "enable": True, "access_mode": ["RWX"]},
            {"volume_type": "memoryfs", "name_show": "MemoryFS"},
            {"volume_type": "config-file", "name_show": "Config file"},
            {"volume_type": "disabled-store", "name_show": "Disabled", "enable": False},
            {"volume_type": "local-path", "name_show": "Local path"},
        ]

        with mock.patch.dict(os.environ, {"USE_SAAS": ""}), \
                mock.patch("console.services.app_config._volume_service_module.region_api.get_volume_options",
                           return_value=SimpleNamespace(list=region_options)) as get_options:
            component_options = volume_service.get_service_support_volume_options(tenant, service)
            storage_options = volume_service.get_vm_persistent_storage_options(tenant, "demo-region")

        get_options.assert_called_with("demo-region", "demo-team")
        self.assertEqual("memoryfs", component_options[0]["volume_type"])
        self.assertEqual("百度云", component_options[1]["name_show"])
        self.assertIn("disabled-store", [option["volume_type"] for option in component_options])
        self.assertEqual(["sharedcfs", "local-path"], [option["volume_type"] for option in storage_options])
        self.assertEqual("百度云", storage_options[0]["name_show"])

    def test_vm_storage_options_keep_saas_provider_override(self):
        tenant = SimpleNamespace(tenant_name="demo-team")

        with mock.patch.dict(os.environ, {"USE_SAAS": "true", "CLOUD_PROVIDER": "baidu"}), \
                mock.patch("console.services.app_config._volume_service_module.region_api.get_volume_options") as get_options:
            options = volume_service.get_vm_persistent_storage_options(tenant, "demo-region")

        self.assertEqual(len(options), 1)
        self.assertEqual(options[0]["volume_type"], "cephfs-external")
        self.assertEqual(options[0]["name_show"], "百度云存储")
        self.assertNotIn("provisioner", options[0])
        self.assertEqual(options[0]["snapshot_capability"], {
            "supported": False, "status": "unknown", "reason_code": ""
        })
        self.assertEqual(options[0]["managed_snapshot_capability"], options[0]["snapshot_capability"])
        get_options.assert_not_called()

    def test_vm_persistent_storage_options_accept_dict_and_reject_malformed_region_responses(self):
        tenant = SimpleNamespace(tenant_name="demo-team")
        option = {"volume_type": "ceph-block", "name_show": "Ceph block", "enable": True}
        with mock.patch.dict(os.environ, {"USE_SAAS": ""}), \
                mock.patch("console.services.app_config._volume_service_module.region_api.get_volume_options",
                           return_value={"list": [option]}):
            options = volume_service.get_vm_persistent_storage_options(tenant, "demo-region")
            self.assertEqual(len(options), 1)
            self.assertEqual({key: options[0][key] for key in option}, option)
            self.assertEqual(options[0]["snapshot_capability"], {
                "supported": False, "status": "unknown", "reason_code": ""
            })
            self.assertEqual(options[0]["managed_snapshot_capability"], options[0]["snapshot_capability"])

        malformed_responses = (None, {}, {"list": None}, {"list": "not-a-list"}, SimpleNamespace(list=None))
        for response in malformed_responses:
            with self.subTest(response_type=type(response).__name__), \
                    mock.patch.dict(os.environ, {"USE_SAAS": ""}), \
                    mock.patch("console.services.app_config._volume_service_module.region_api.get_volume_options",
                               return_value=response), \
                    self.assertRaises(ValueError):
                volume_service.get_vm_persistent_storage_options(tenant, "demo-region")

    def test_vm_capabilities_include_persistent_storage_options_and_failure_is_not_success(self):
        factory = APIRequestFactory()
        view = VirtualMachineCapabilityView()
        view.tenant = SimpleNamespace(tenant_name="demo-team")
        view.response_region = "demo-region"
        request = view.initialize_request(factory.get("/console/teams/demo-team/vm/capabilities"))
        region_capabilities = {"gpu_supported": True, "usb_supported": False}
        options = [{"volume_type": "ceph-block", "name_show": "Persistent block"}]

        with mock.patch("console.views.app_config.app_domain.vms.get_vm_capabilities",
                        return_value=region_capabilities), \
                mock.patch("console.views.app_config.app_domain.volume_service.get_vm_persistent_storage_options",
                           return_value=options):
            response = view.get(request)

        self.assertEqual(200, response.status_code)
        self.assertEqual(region_capabilities, {
            key: response.data["data"]["bean"][key] for key in region_capabilities
        })
        self.assertEqual(options, response.data["data"]["bean"]["storage_options"])
        self.assertFalse(response.data["data"]["bean"]["storage_options_error"])

        with mock.patch("console.views.app_config.app_domain.vms.get_vm_capabilities",
                        return_value=region_capabilities), \
                mock.patch("console.views.app_config.app_domain.volume_service.get_vm_persistent_storage_options",
                           return_value=[]):
            empty_response = view.get(request)

        self.assertEqual([], empty_response.data["data"]["bean"]["storage_options"])
        self.assertFalse(empty_response.data["data"]["bean"]["storage_options_error"])

        with mock.patch("console.views.app_config.app_domain.vms.get_vm_capabilities",
                        return_value=region_capabilities), \
                mock.patch("console.views.app_config.app_domain.volume_service.get_vm_persistent_storage_options",
                           side_effect=RuntimeError("opaque storage failure")):
            failed_response = view.get(request)

        self.assertEqual(200, failed_response.status_code)
        self.assertEqual(region_capabilities, {
            key: failed_response.data["data"]["bean"][key] for key in region_capabilities
        })
        self.assertEqual([], failed_response.data["data"]["bean"]["storage_options"])
        self.assertTrue(failed_response.data["data"]["bean"]["storage_options_error"])
        self.assertNotIn("opaque storage failure", json.dumps(failed_response.data))

    def test_init_vm_image_app_uses_4cpu_8gb_defaults(self):
        service = app_service._AppService__init_vm_image_app("demo-region")

        self.assertEqual(1024 * 8, service.min_memory)
        self.assertEqual(4000, service.min_cpu)
        self.assertEqual(1024 * 8, service.total_memory)

    def test_create_vm_image_asset_accepts_extra_metadata(self):
        asset = vms.create_vm_image_asset(
            tenant_id="tenant-a",
            name="uploaded-image",
            image_url="tenant-a:uploaded-image",
            source_type="upload",
            source_uri="/tmp/uploaded-image.qcow2",
            extra={
                "created_from": "vm_run"
            }
        )

        self.assertEqual("uploaded-image", asset.name)
        self.assertEqual({"created_from": "vm_run"}, json.loads(asset.extra_json))

    def test_get_vm_capabilities_returns_region_payload(self):
        expected = {
            "chunk_upload_supported": True,
            "gpu_supported": True,
        }

        with mock.patch("console.services.virtual_machine.region_api.get_vm_capabilities",
                        return_value=(None, {"bean": expected})):
            result = vms.get_vm_capabilities("demo-region", "demo-team")

        self.assertEqual(expected, result)

    def test_create_vm_export_calls_region_api(self):
        tenant = SimpleNamespace(tenant_name="demo-team")
        service = SimpleNamespace(service_id="svc-vm", service_alias="demo-vm", service_region="demo-region")

        with mock.patch(
            "console.services.virtual_machine.region_api.create_vm_export",
            return_value=(None, {"bean": {"export_name": "svc-vm"}}),
        ) as create_export:
            bean = vms.create_vm_export(tenant, service, description="publish root disk")

        self.assertEqual({"export_name": "svc-vm"}, bean)
        create_export.assert_called_once_with(
            "demo-region",
            "demo-team",
            "demo-vm",
            {
                "name": "svc-vm",
                "description": "publish root disk",
            },
        )

    def test_get_vm_export_calls_region_api(self):
        tenant = SimpleNamespace(tenant_name="demo-team")
        service = SimpleNamespace(service_alias="demo-vm", service_region="demo-region")

        with mock.patch(
            "console.services.virtual_machine.region_api.get_vm_export",
            return_value=(None, {"bean": {"export_name": "osdisk-export", "phase": "Ready"}}),
        ) as get_export:
            bean = vms.get_vm_export(tenant, service, "osdisk-export")

        self.assertEqual({"export_name": "osdisk-export", "phase": "Ready"}, bean)
        get_export.assert_called_once_with("demo-region", "demo-team", "demo-vm", "osdisk-export")

    def test_set_vm_fixed_pod_ip_calls_region_api(self):
        tenant = SimpleNamespace(tenant_name="demo-team")
        service = SimpleNamespace(
            service_alias="demo-vm",
            service_region="demo-region",
            service_id="service-vm",
            tenant_id="tenant-a",
        )

        with mock.patch(
            "console.services.virtual_machine.region_api.set_vm_fixed_pod_ip",
            return_value=(None, {"bean": {
                "fixed_ip_enabled": True,
                "fixed_ip": "10.42.0.15",
                "restarted": True,
            }}),
        ) as set_fixed_ip:
            bean = vms.set_vm_fixed_pod_ip(tenant, service, True)

        self.assertEqual("10.42.0.15", bean["fixed_ip"])
        self.assertTrue(bean["fixed_ip_enabled"])
        self.assertTrue(bean["restarted"])
        fixed_attrs = {
            item.name: item.attribute_value
            for item in ComponentK8sAttributes.objects.filter(component_id="service-vm")
        }
        self.assertEqual("true", fixed_attrs["vm_fixed_ip_enabled"])
        self.assertEqual("10.42.0.15", fixed_attrs["vm_fixed_ip"])
        set_fixed_ip.assert_called_once_with(
            "demo-region",
            "demo-team",
            "demo-vm",
            {"enabled": True},
        )

    def test_set_vm_fixed_pod_ip_disables_console_state(self):
        tenant = SimpleNamespace(tenant_name="demo-team")
        service = SimpleNamespace(
            service_alias="demo-vm",
            service_region="demo-region",
            service_id="service-vm",
            tenant_id="tenant-a",
        )
        ComponentK8sAttributes.objects.create(
            tenant_id="tenant-a",
            component_id="service-vm",
            name="vm_fixed_ip_enabled",
            save_type="string",
            attribute_value="true",
        )
        ComponentK8sAttributes.objects.create(
            tenant_id="tenant-a",
            component_id="service-vm",
            name="vm_fixed_ip",
            save_type="string",
            attribute_value="10.42.0.15",
        )

        with mock.patch(
            "console.services.virtual_machine.region_api.set_vm_fixed_pod_ip",
            return_value=(None, {"bean": {
                "fixed_ip_enabled": False,
                "fixed_ip": "",
                "restarted": True,
            }}),
        ):
            bean = vms.set_vm_fixed_pod_ip(tenant, service, False)

        self.assertFalse(bean["fixed_ip_enabled"])
        fixed_attrs = {
            item.name: item.attribute_value
            for item in ComponentK8sAttributes.objects.filter(component_id="service-vm")
        }
        self.assertEqual("false", fixed_attrs["vm_fixed_ip_enabled"])
        self.assertNotIn("vm_fixed_ip", fixed_attrs)

    def test_get_vm_capabilities_defaults_to_empty_payload(self):
        with mock.patch("console.services.virtual_machine.region_api.get_vm_capabilities",
                        return_value=(None, {})):
            result = vms.get_vm_capabilities("demo-region", "demo-team")

        self.assertEqual({}, result)

    def test_delete_vm_image_by_image_url_preserves_shared_image_records(self):
        VirtualMachineImage.objects.create(
            tenant_id="tenant-a",
            name="image-a",
            image_url="demo/shared-image"
        )
        VirtualMachineImage.objects.create(
            tenant_id="tenant-a",
            name="image-b",
            image_url="demo/shared-image"
        )

        deleted = vm_repo.delete_vm_image_by_image_url("tenant-a", "demo/shared-image")

        self.assertEqual((0, {}), deleted)
        self.assertEqual(2, VirtualMachineImage.objects.filter(tenant_id="tenant-a").count())

    # capability_id: console.vm-asset.delete-active-reference-guard
    def test_delete_vm_image_ignores_orphan_vm_asset_attrs(self):
        asset = VirtualMachineImage.objects.create(
            tenant_id="tenant-a",
            name="orphan-asset",
            image_url="demo/orphan-asset"
        )
        ComponentK8sAttributes.objects.create(
            tenant_id="tenant-a",
            component_id="deleted-service",
            name="vm_asset_id",
            save_type="string",
            attribute_value=str(asset.ID)
        )

        deleted, _ = vms.delete_vm_image("tenant-a", asset.ID)

        self.assertEqual(1, deleted)
        self.assertFalse(VirtualMachineImage.objects.filter(tenant_id="tenant-a", ID=asset.ID).exists())

    # capability_id: console.vm-asset.delete-active-reference-guard
    def test_delete_vm_image_blocks_active_vm_asset_reference(self):
        asset = VirtualMachineImage.objects.create(
            tenant_id="tenant-a",
            name="used-asset",
            image_url="demo/used-asset"
        )
        service = self._create_vm_service("tenant-a", "service-a", asset.image_url)
        ComponentK8sAttributes.objects.create(
            tenant_id="tenant-a",
            component_id=service.service_id,
            name="vm_asset_id",
            save_type="string",
            attribute_value=str(asset.ID)
        )

        with self.assertRaises(ValueError):
            vms.delete_vm_image("tenant-a", asset.ID)

    # capability_id: console.vm-asset.delete-active-reference-guard
    def test_delete_vm_image_ignores_incomplete_vm_service_reference(self):
        asset = VirtualMachineImage.objects.create(
            tenant_id="tenant-a",
            name="creating-asset",
            image_url="demo/creating-asset"
        )
        service = self._create_vm_service("tenant-a", "service-creating", asset.image_url)
        service.create_status = "creating"
        service.save(update_fields=["create_status"])
        ComponentK8sAttributes.objects.create(
            tenant_id="tenant-a",
            component_id=service.service_id,
            name="vm_asset_id",
            save_type="string",
            attribute_value=str(asset.ID)
        )

        serialized = vms.get_vm_asset("tenant-a", asset.ID)

        self.assertEqual(0, serialized["reference_count"])
        deleted, _ = vms.delete_vm_image("tenant-a", asset.ID)
        self.assertEqual(1, deleted)

    # capability_id: console.vm-asset.reference-components
    def test_get_vm_asset_includes_explicit_reference_components(self):
        asset = VirtualMachineImage.objects.create(
            tenant_id="tenant-a",
            name="used-asset",
            image_url="demo/used-asset"
        )
        service = self._create_vm_service("tenant-a", "service-a", asset.image_url)
        service.service_alias = "vm-a"
        service.service_cname = "生产虚拟机"
        service.tenant_service_group_id = 17
        service.save(update_fields=["service_alias", "service_cname", "tenant_service_group_id"])
        ComponentK8sAttributes.objects.create(
            tenant_id="tenant-a",
            component_id=service.service_id,
            name="vm_asset_id",
            save_type="string",
            attribute_value=str(asset.ID)
        )

        serialized = vms.get_vm_asset("tenant-a", asset.ID)

        self.assertEqual(1, serialized["reference_count"])
        self.assertEqual([
            {
                "service_id": "service-a",
                "component_id": "service-a",
                "service_alias": "vm-a",
                "service_cname": "生产虚拟机",
                "display_name": "生产虚拟机",
                "group_id": 17,
                "app_id": 17,
                "region_name": "demo-region",
            }
        ], serialized["references"])

    # capability_id: console.vm-asset.reference-components
    def test_get_vm_asset_includes_legacy_image_reference_components(self):
        asset = VirtualMachineImage.objects.create(
            tenant_id="tenant-a",
            name="legacy-asset",
            image_url="demo/legacy-asset"
        )
        service = self._create_vm_service("tenant-a", "service-legacy", asset.image_url)
        service.service_cname = ""
        service.tenant_service_group_id = 23
        service.save(update_fields=["service_cname", "tenant_service_group_id"])

        serialized = vms.get_vm_asset("tenant-a", asset.ID)

        self.assertEqual(1, serialized["reference_count"])
        self.assertEqual([
            {
                "service_id": "service-legacy",
                "component_id": "service-legacy",
                "service_alias": "service-legacy",
                "service_cname": "",
                "display_name": "service-legacy",
                "group_id": 23,
                "app_id": 23,
                "region_name": "demo-region",
            }
        ], serialized["references"])

    # capability_id: console.vm-asset.delete-internal-registry-manifest
    def test_delete_vm_image_deletes_unique_internal_registry_manifest(self):
        asset = VirtualMachineImage.objects.create(
            tenant_id="tenant-a",
            name="uploaded-asset",
            image_url="tenant-a:uploaded-asset",
            source_type="upload",
            source_uri="/grdata/package_build/temp/events/event-a"
        )

        with mock.patch(
            "console.services.virtual_machine.region_api.delete_registry_image_manifest",
            return_value=(None, {"bean": {"deleted": True}}),
            create=True,
        ) as delete_manifest:
            deleted, _ = vms.delete_vm_image("tenant-a", asset.ID, "demo-region", "demo-team")

        self.assertEqual(1, deleted)
        self.assertFalse(VirtualMachineImage.objects.filter(tenant_id="tenant-a", ID=asset.ID).exists())
        delete_manifest.assert_called_once_with("demo-region", "demo-team", "tenant-a:uploaded-asset")

    # capability_id: console.vm-asset.delete-internal-registry-manifest
    def test_delete_vm_image_skips_registry_manifest_when_image_url_is_shared(self):
        asset = VirtualMachineImage.objects.create(
            tenant_id="tenant-a",
            name="shared-a",
            image_url="tenant-a:shared-image",
            source_type="upload"
        )
        VirtualMachineImage.objects.create(
            tenant_id="tenant-a",
            name="shared-b",
            image_url="tenant-a:shared-image",
            source_type="upload"
        )

        with mock.patch(
            "console.services.virtual_machine.region_api.delete_registry_image_manifest",
            return_value=(None, {"bean": {"deleted": True}}),
            create=True,
        ) as delete_manifest:
            deleted, _ = vms.delete_vm_image("tenant-a", asset.ID, "demo-region", "demo-team")

        self.assertEqual(1, deleted)
        delete_manifest.assert_not_called()

    # capability_id: console.vm-asset.delete-internal-registry-manifest
    def test_delete_vm_image_skips_registry_manifest_for_external_registry_asset(self):
        asset = VirtualMachineImage.objects.create(
            tenant_id="tenant-a",
            name="external-asset",
            image_url="registry.example.com/team-a/vm-image:latest",
            source_type="registry"
        )

        with mock.patch(
            "console.services.virtual_machine.region_api.delete_registry_image_manifest",
            return_value=(None, {"bean": {"deleted": True}}),
            create=True,
        ) as delete_manifest:
            deleted, _ = vms.delete_vm_image("tenant-a", asset.ID, "demo-region", "demo-team")

        self.assertEqual(1, deleted)
        delete_manifest.assert_not_called()

    def test_list_vm_image_returns_asset_catalog_metadata(self):
        source = VirtualMachineImage.objects.create(
            tenant_id="tenant-a",
            name="source-image",
            image_url="demo/source-image",
            source_type="upload",
            source_uri="/tmp/source-image.qcow2",
            arch="amd64",
            os_name="Ubuntu 24.04",
            format="qcow2",
            size_bytes=1024,
            checksum="sha256:demo",
            status="ready",
            labels_json=json.dumps({"family": "ubuntu"}),
            extra_json=json.dumps({"note": "base-image"})
        )
        VirtualMachineImage.objects.create(
            tenant_id="tenant-a",
            name="target-image",
            image_url="demo/source-image",
            source_type="clone",
            source_uri="demo/source-image",
            arch="amd64",
            os_name="Ubuntu 24.04",
            format="qcow2",
            size_bytes=1024,
            checksum="sha256:demo",
            status="ready",
            source_asset_id=source.ID,
            clone_mode="reuse",
            labels_json=json.dumps({"family": "ubuntu"}),
            extra_json=json.dumps({"clone_source_name": "source-image"})
        )

        result = vms.list_vm_image("tenant-a")

        self.assertEqual(2, len(result))
        cloned = next(item for item in result if item["name"] == "target-image")
        self.assertEqual("clone", cloned["source_type"])
        self.assertEqual("qcow2", cloned["format"])
        self.assertEqual(1024, cloned["size_bytes"])
        self.assertEqual("ready", cloned["status"])
        self.assertEqual({"family": "ubuntu"}, cloned["labels"])
        self.assertEqual({"clone_source_name": "source-image"}, cloned["extra"])
        self.assertEqual({
            "id": source.ID,
            "name": source.name
        }, cloned["source_asset"])

    def test_create_region_service_includes_component_k8s_attributes(self):
        service = TenantServiceInfo.objects.create(
            service_id="service-region-a",
            tenant_id="tenant-a",
            service_key="service-region-a",
            service_alias="service-region-a",
            service_cname="service-region-a",
            service_region="demo-region",
            category="application",
            version="v1",
            image="demo/image",
            extend_method="vm",
            min_cpu=1000,
            min_memory=1024,
            min_node=1,
            create_status="creating",
            service_source="vm_run",
            code_from="image_manual",
            namespace="default",
            service_type="application",
            k8s_component_name="service-region-a-k8s"
        )
        ComponentK8sAttributes.objects.create(
            tenant_id="tenant-a",
            component_id=service.service_id,
            name="vm_os_name",
            save_type="string",
            attribute_value="Windows Server 2022"
        )

        tenant = SimpleNamespace(
            tenant_id="tenant-a",
            tenant_name="tenant-a",
            enterprise_id="enterprise-a"
        )

        with mock.patch("console.services.app.service_group_relation_repo.get_group_id_by_service", return_value=1), \
                mock.patch("console.services.app.region_app_repo.get_region_app_id", return_value="region-app-1"), \
                mock.patch("console.services.app.region_api.create_service") as create_service_mock, \
                mock.patch("console.services.app.region_api.create_component_k8s_attribute", create=True) as create_attr, \
                mock.patch("console.services.app.arch_service.update_affinity_by_arch"):
            app_service.create_region_service(tenant, service, "tester")

        create_payload = create_service_mock.call_args[0][2]
        self.assertIn("component_k8s_attributes", create_payload)
        self.assertEqual(
            {
                ("vm_os_name", "Windows Server 2022"),
            },
            {
                (item["name"], item["attribute_value"])
                for item in create_payload["component_k8s_attributes"]
            }
        )
        create_attr.assert_not_called()

    def test_create_region_service_includes_ssh_attrs_and_internal_port_without_exposing_key_in_profile(self):
        service = TenantServiceInfo.objects.create(
            service_id="service-region-ssh",
            tenant_id="tenant-a",
            service_key="service-region-ssh",
            service_alias="service-region-ssh",
            service_cname="service-region-ssh",
            service_region="demo-region",
            category="application",
            version="v1",
            image="tenant-a:ubuntu",
            extend_method="vm",
            min_cpu=1000,
            min_memory=1024,
            min_node=1,
            create_status="creating",
            service_source="vm_run",
            code_from="image_manual",
            namespace="default",
            service_type="application",
            k8s_component_name="service-region-ssh-k8s"
        )
        public_key = "ssh-ed25519 AAAA-public-key"
        for name, value in (
                ("vm_os_name", "Ubuntu 24.04"),
                ("vm_ssh_username", "ubuntu"),
                ("vm_ssh_authorized_key", public_key),
                ("vm_boot_mode", "uefi"),
                ("vm_boot_source_format", "qcow2")):
            ComponentK8sAttributes.objects.create(
                tenant_id="tenant-a",
                component_id=service.service_id,
                name=name,
                save_type="string",
                attribute_value=value
            )
        TenantServicesPort.objects.create(
            tenant_id="tenant-a",
            service_id=service.service_id,
            container_port=22,
            mapping_port=22,
            protocol="tcp",
            port_alias="SERVICE_REGION_SSH22",
            is_inner_service=True,
            is_outer_service=False,
            k8s_service_name=service.service_alias
        )
        TenantServiceEnvVar.objects.create(
            tenant_id="tenant-a", service_id=service.service_id, container_port=22,
            name="连接地址", attr_name="SERVICE_REGION_SSH22_HOST", attr_value=service.service_alias,
            is_change=False, scope="outer")
        TenantServiceEnvVar.objects.create(
            tenant_id="tenant-a", service_id=service.service_id, container_port=22,
            name="端口", attr_name="SERVICE_REGION_SSH22_PORT", attr_value="22",
            is_change=False, scope="outer")

        tenant = SimpleNamespace(tenant_id="tenant-a", tenant_name="tenant-a", enterprise_id="enterprise-a")
        with mock.patch("console.services.app.service_group_relation_repo.get_group_id_by_service", return_value=1), \
                mock.patch("console.services.app.region_app_repo.get_region_app_id", return_value="region-app-1"), \
                mock.patch("console.services.app.region_api.create_service") as create_service_mock, \
                mock.patch("console.services.app.region_api.create_component_k8s_attribute", create=True) as create_attr, \
                mock.patch("console.services.app.arch_service.update_affinity_by_arch"):
            app_service.create_region_service(tenant, service, "tester")

        payload = create_service_mock.call_args[0][2]
        attrs = {item["name"]: item["attribute_value"] for item in payload["component_k8s_attributes"]}
        self.assertEqual("Ubuntu 24.04", attrs["vm_os_name"])
        self.assertEqual("ubuntu", attrs["vm_ssh_username"])
        self.assertEqual(public_key, attrs["vm_ssh_authorized_key"])
        self.assertEqual("uefi", attrs["vm_boot_mode"])
        self.assertEqual("qcow2", attrs["vm_boot_source_format"])
        self.assertEqual([{
            "container_port": 22,
            "mapping_port": 22,
            "protocol": "tcp",
            "port_alias": "SERVICE_REGION_SSH22",
            "is_inner_service": True,
            "is_outer_service": False,
            "k8s_service_name": service.service_alias,
        }], payload["ports_info"])
        self.assertEqual(
            {"SERVICE_REGION_SSH22_HOST", "SERVICE_REGION_SSH22_PORT"},
            {item["attr_name"] for item in payload["envs_info"] if item["container_port"] == 22})
        runtime_profile = vms.get_vm_runtime_config(service.service_id)
        self.assertNotIn("ssh_username", runtime_profile)
        self.assertNotIn("ssh_public_key", runtime_profile)
        self.assertNotIn(public_key, json.dumps(runtime_profile))
        create_attr.assert_not_called()

    def test_save_vm_runtime_config_preserves_non_vm_attrs_and_refreshes_vm_extension_keys(self):
        ComponentK8sAttributes.objects.create(
            tenant_id="tenant-a",
            component_id="service-a",
            name="labels",
            save_type="json",
            attribute_value=json.dumps({"app": "demo"})
        )
        ComponentK8sAttributes.objects.create(
            tenant_id="tenant-a",
            component_id="service-a",
            name="vm_gpu_enabled",
            save_type="string",
            attribute_value="stale"
        )
        ComponentK8sAttributes.objects.create(
            tenant_id="tenant-a",
            component_id="service-a",
            name="vm_network_name",
            save_type="string",
            attribute_value="stale-network"
        )

        vms.save_vm_runtime_config(
            "tenant-a",
            "service-a",
            {
                "gpu_enabled": True,
                "gpu_resources": ["gpu.example.com/A10"],
                "usb_enabled": True,
                "usb_resources": ["kubevirt.io/usb-a"],
                "asset_id": 18,
                "boot_mode": "uefi"
            }
        )

        attrs = {
            item.name: item.attribute_value
            for item in ComponentK8sAttributes.objects.filter(component_id="service-a")
        }

        self.assertEqual(json.dumps({"app": "demo"}), attrs["labels"])
        # Deprecated network keys are owned by the region-payload filter
        # (console/services/app.py) and left untouched by runtime-config saves.
        self.assertEqual("stale-network", attrs["vm_network_name"])
        self.assertEqual("true", attrs["vm_gpu_enabled"])
        self.assertEqual(json.dumps(["gpu.example.com/A10"]), attrs["vm_gpu_resources"])
        self.assertEqual("true", attrs["vm_usb_enabled"])
        self.assertEqual(json.dumps(["kubevirt.io/usb-a"]), attrs["vm_usb_resources"])
        self.assertEqual("18", attrs["vm_asset_id"])
        self.assertEqual("uefi", attrs["vm_boot_mode"])

    def test_save_vm_runtime_config_removes_disabled_vm_extension_keys(self):
        ComponentK8sAttributes.objects.create(
            tenant_id="tenant-a",
            component_id="service-a",
            name="labels",
            save_type="json",
            attribute_value=json.dumps({"app": "demo"})
        )
        for name, value in (
            ("vm_network_mode", "fixed"),
            ("vm_network_name", "default/bridge-net"),
            ("vm_fixed_ip", "10.250.250.10/24"),
            ("vm_gpu_enabled", "true"),
            ("vm_gpu_resources", json.dumps(["gpu.example.com/A10"])),
            ("vm_asset_id", "18"),
        ):
            ComponentK8sAttributes.objects.create(
                tenant_id="tenant-a",
                component_id="service-a",
                name=name,
                save_type="string",
                attribute_value=value
            )

        ComponentK8sAttributes.objects.create(
            tenant_id="tenant-a",
            component_id="service-a",
            name="vm_usb_enabled",
            save_type="string",
            attribute_value="true"
        )

        vms.save_vm_runtime_config(
            "tenant-a",
            "service-a",
            {
                "gpu_enabled": False,
                "gpu_resources": [],
                "usb_enabled": False,
                "usb_resources": [],
            }
        )

        attrs = {
            item.name: item.attribute_value
            for item in ComponentK8sAttributes.objects.filter(component_id="service-a")
        }

        self.assertEqual(json.dumps({"app": "demo"}), attrs["labels"])
        # Disabled runtime keys are cleared; deprecated network keys are owned by
        # the region-payload filter (console/services/app.py) and left untouched.
        managed_keys = {
            "vm_os_name", "vm_gpu_enabled", "vm_gpu_resources", "vm_gpu_count",
            "vm_usb_enabled", "vm_usb_resources", "vm_asset_id",
            "vm_asset_clone_source", "vm_boot_mode", "vm_boot_source_format",
            "vm_disk_layout",
        }
        self.assertEqual(set(), set(attrs.keys()) & managed_keys)

    def test_save_vm_runtime_config_syncs_region_when_service_is_complete(self):
        TenantServiceInfo.objects.create(
            service_id="service-a",
            tenant_id="tenant-a",
            service_key="service-a",
            service_alias="service-a",
            service_region="demo-region",
            category="application",
            version="v1",
            image="demo/image",
            extend_method="vm",
            create_status="complete",
            k8s_component_name="service-a-k8s"
        )
        ComponentK8sAttributes.objects.create(
            tenant_id="tenant-a",
            component_id="service-a",
            name="vm_network_name",
            save_type="string",
            attribute_value="stale-network"
        )

        with mock.patch(
                "console.services.virtual_machine.region_api.create_component_k8s_attribute",
                create=True) as create_attr, \
                mock.patch(
                    "console.services.virtual_machine.region_api.update_component_k8s_attribute",
                    create=True) as update_attr, \
                mock.patch(
                    "console.services.virtual_machine.region_api.delete_component_k8s_attribute",
                    create=True) as delete_attr:
            vms.save_vm_runtime_config(
                "tenant-a",
                "service-a",
                {
                    "os_name": "Windows Server 2022",
                    "gpu_enabled": False,
                    "gpu_resources": [],
                    "usb_enabled": False,
                    "usb_resources": [],
                }
            )

        create_attr.assert_called_once_with(
            "tenant-a",
            "demo-region",
            "service-a",
            {
                "name": "vm_os_name",
                "save_type": "string",
                "attribute_value": "Windows Server 2022"
            },
        )
        update_attr.assert_not_called()
        delete_attr.assert_not_called()

    def test_save_vm_runtime_config_uses_explicit_sync_context_during_create(self):
        TenantServiceInfo.objects.create(
            service_id="service-b",
            tenant_id="tenant-a",
            service_key="service-b",
            service_alias="service-b",
            service_region="demo-region",
            category="application",
            version="v1",
            image="demo/image",
            extend_method="vm",
            create_status="creating",
            k8s_component_name="service-b-k8s"
        )

        with mock.patch(
                "console.services.virtual_machine.region_api.create_component_k8s_attribute",
                create=True) as create_attr, \
                mock.patch(
                    "console.services.virtual_machine.region_api.update_component_k8s_attribute",
                    create=True) as update_attr, \
                mock.patch(
                    "console.services.virtual_machine.region_api.delete_component_k8s_attribute",
                    create=True) as delete_attr:
            vms.save_vm_runtime_config(
                "tenant-a",
                "service-b",
                {
                    "network_mode": "fixed",
                    "os_name": "Windows Server 2022",
                    "gpu_enabled": False,
                    "gpu_resources": [],
                    "usb_enabled": False,
                    "usb_resources": [],
                },
                sync_context={
                    "tenant_name": "tenant-a",
                    "region_name": "demo-region",
                    "service_alias": "service-b",
                }
            )

        create_attr.assert_has_calls([
            mock.call("tenant-a", "demo-region", "service-b", {
                "name": "vm_os_name",
                "save_type": "string",
                "attribute_value": "Windows Server 2022",
            }),
        ], any_order=True)
        update_attr.assert_not_called()
        delete_attr.assert_not_called()

    def test_save_vm_disk_imports_persists_json_payload(self):
        imports = vms.save_vm_disk_imports(
            "tenant-a",
            "service-a",
            [
                {
                    "disk_key": "data-1",
                    "disk_name": "data-1",
                    "image_url": "https://download/data-1.qcow2",
                    "source_uri": "evt-1-data-1",
                    "format": "qcow2",
                    "checksum": "sha256:data-1",
                },
                {
                    "disk_name": "missing-key",
                    "image_url": "",
                }
            ]
        )

        attr = ComponentK8sAttributes.objects.get(component_id="service-a", name="vm_disk_imports")
        self.assertEqual("json", attr.save_type)
        self.assertEqual(imports, json.loads(attr.attribute_value))
        self.assertEqual(
            {
                "data-1": {
                    "volume_name": "data-1",
                    "disk_key": "data-1",
                    "disk_name": "data-1",
                    "image_url": "https://download/data-1.qcow2",
                    "source_uri": "evt-1-data-1",
                    "format": "qcow2",
                    "checksum": "sha256:data-1",
                    "source_type": "http",
                }
            },
            imports,
        )

    def test_save_vm_disk_imports_marks_registry_sources(self):
        imports = vms.save_vm_disk_imports(
            "tenant-a",
            "service-a",
            [
                {
                    "disk_key": "disk",
                    "disk_name": "system-disk",
                    "image_url": "docker://registry.example.com/team/windows-root:v1",
                    "source_uri": "registry.example.com/team/windows-root:v1",
                    "format": "qcow2",
                    "checksum": "sha256:root",
                }
            ]
        )

        self.assertEqual(
            {
                "disk": {
                    "volume_name": "disk",
                    "disk_key": "disk",
                    "disk_name": "system-disk",
                    "image_url": "docker://registry.example.com/team/windows-root:v1",
                    "source_uri": "registry.example.com/team/windows-root:v1",
                    "format": "qcow2",
                    "checksum": "sha256:root",
                    "source_type": "registry",
                }
            },
            imports,
        )

    def test_build_vm_root_disk_import_uses_internal_upload_image_as_registry_source(self):
        asset = SimpleNamespace(
            image_url="tenant-ns:uploaded-root",
            source_uri="/grdata/package_build/temp/events/uploaded-root.qcow2",
            format="qcow2",
            extra_json="",
        )

        root_import = vms._build_vm_root_disk_import(asset=asset, image_name="uploaded-root")

        self.assertEqual("disk", root_import["volume_name"])
        self.assertEqual("registry", root_import["source_type"])
        self.assertEqual("tenant-ns:uploaded-root", root_import["image_url"])
        self.assertEqual("/grdata/package_build/temp/events/uploaded-root.qcow2", root_import["source_uri"])
        self.assertEqual("qcow2", root_import["format"])

    def test_get_vm_profile_returns_asset_runtime_and_connections(self):
        asset = VirtualMachineImage.objects.create(
            tenant_id="tenant-a",
            name="ubuntu-24.04-base",
            image_url="demo/ubuntu-24.04-base",
            source_type="upload",
            source_uri="/tmp/ubuntu-24.04-base.qcow2",
            arch="amd64",
            os_name="Ubuntu 24.04",
            format="qcow2",
            size_bytes=2048,
            checksum="sha256:demo",
            status="ready"
        )
        for name, value in (
            ("vm_asset_id", str(asset.ID)),
            ("vm_gpu_enabled", "true"),
            ("vm_gpu_resources", json.dumps(["gpu.example.com/A10"])),
            ("vm_usb_enabled", "true"),
            ("vm_usb_resources", json.dumps(["kubevirt.io/usb-a"])),
            ("vm_fixed_ip_enabled", "true"),
            ("vm_fixed_ip", "10.42.0.15"),
        ):
            ComponentK8sAttributes.objects.create(
                tenant_id="tenant-a",
                component_id="service-a",
                name=name,
                save_type="string",
                attribute_value=value
            )

        profile = vms.get_vm_profile(
            SimpleNamespace(
                tenant_id="tenant-a",
                service_id="service-a",
                image=asset.image_url,
                extend_method="vm"
            ),
            current_pod_ip="10.42.0.15",
            connections={
                "vnc_url": "http://example.com/vnc",
                "console_url": ""
            }
        )

        self.assertEqual(asset.ID, profile["asset"]["id"])
        self.assertEqual(asset.name, profile["asset"]["name"])
        self.assertNotIn("network_mode", profile["runtime"])
        self.assertNotIn("network_name", profile["runtime"])
        self.assertNotIn("fixed_ip", profile["runtime"])
        self.assertEqual("pod", profile["network"]["mode"])
        self.assertTrue(profile["network"]["fixed_ip_enabled"])
        self.assertEqual("10.42.0.15", profile["network"]["fixed_ip"])
        self.assertEqual("10.42.0.15", profile["network"]["current_pod_ip"])
        self.assertFalse(profile["network"]["hot_update_supported"])
        self.assertFalse(profile["network"]["live_migration_supported"])
        self.assertTrue(profile["runtime"]["gpu_enabled"])
        self.assertEqual(["gpu.example.com/A10"], profile["runtime"]["gpu_resources"])
        self.assertTrue(profile["runtime"]["usb_enabled"])
        self.assertEqual(["kubevirt.io/usb-a"], profile["runtime"]["usb_resources"])
        self.assertEqual("10.42.0.15", profile["current_pod_ip"])
        self.assertEqual("http://example.com/vnc", profile["connections"]["vnc_url"])

    # capability_id: console.vm-profile.template-root-disk-fallback
    def test_get_vm_profile_falls_back_to_template_root_disk_metadata_when_asset_missing(self):
        ComponentK8sAttributes.objects.create(
            tenant_id="tenant-a",
            component_id="service-template-vm",
            name="vm_boot_source_format",
            save_type="string",
            attribute_value="qcow2"
        )
        ComponentK8sAttributes.objects.create(
            tenant_id="tenant-a",
            component_id="service-template-vm",
            name="vm_disk_layout",
            save_type="json",
            attribute_value=json.dumps([{
                "disk_key": "disk",
                "disk_name": "system-disk",
                "disk_role": "root",
                "image": "registry.example.com/team/windows-root:v1",
                "source_type": "registry",
                "source_uri": "https://virt-export.example.com/volumes/manual22/disk.img.gz",
                "format": "qcow2",
            }])
        )

        profile = vms.get_vm_profile(
            SimpleNamespace(
                tenant_id="tenant-a",
                service_id="service-template-vm",
                service_cname="windows-template-vm",
                image="registry.example.com/team/windows-root:v1",
                arch="amd64",
                extend_method="vm"
            ),
            current_pod_ip="10.42.0.16",
            connections={
                "vnc_url": "http://example.com/vnc-template",
                "console_url": ""
            }
        )

        self.assertEqual("windows-root:v1", profile["asset"]["name"])
        self.assertEqual("existing", profile["asset"]["source_type"])
        self.assertEqual("amd64", profile["asset"]["arch"])
        self.assertEqual("qcow2", profile["asset"]["format"])
        self.assertEqual(
            "https://virt-export.example.com/volumes/manual22/disk.img.gz",
            profile["asset"]["source_uri"]
        )
        self.assertEqual("http://example.com/vnc-template", profile["connections"]["vnc_url"])

    def test_get_vm_current_pod_ip_prefers_running_new_pod(self):
        tenant = SimpleNamespace(
            tenant_name="demo-team",
            enterprise_id="eid-demo"
        )
        service = SimpleNamespace(
            service_region="demo-region",
            service_alias="service-a",
            extend_method="vm"
        )

        with mock.patch(
            "console.services.virtual_machine.region_api.get_service_pods",
            return_value={
                "bean": {
                    "new_pods": [
                        {
                            "pod_name": "service-a-1",
                            "pod_ip": "10.42.0.15",
                            "pod_status": "Pending"
                        },
                        {
                            "pod_name": "service-a-2",
                            "pod_ip": "10.42.0.16",
                            "pod_status": "Running"
                        }
                    ],
                    "old_pods": [
                        {
                            "pod_name": "service-a-old",
                            "pod_ip": "10.42.0.14",
                            "pod_status": "Running"
                        }
                    ]
                }
            }
        ):
            self.assertEqual("10.42.0.16", vms.get_vm_current_pod_ip(tenant, service))

    def test_get_vm_current_pod_ip_ignores_non_running_stopped_pods(self):
        tenant = SimpleNamespace(
            tenant_name="demo-team",
            enterprise_id="eid-demo"
        )
        service = SimpleNamespace(
            service_region="demo-region",
            service_alias="service-a",
            extend_method="vm"
        )

        with mock.patch(
            "console.services.virtual_machine.region_api.get_service_pods",
            return_value={
                "bean": {
                    "new_pods": [
                        {
                            "pod_name": "virt-launcher-demo-1",
                            "pod_ip": "10.42.0.20",
                            "pod_status": "Succeeded"
                        },
                        {
                            "pod_name": "virt-launcher-demo-2",
                            "pod_ip": "10.42.0.21",
                            "pod_status": "Failed"
                        }
                    ],
                    "old_pods": [
                        {
                            "pod_name": "virt-launcher-demo-old",
                            "pod_ip": "10.42.0.19",
                            "pod_status": "Pending"
                        }
                    ]
                }
            }
        ):
            self.assertEqual("", vms.get_vm_current_pod_ip(tenant, service))

    def test_validate_vm_runtime_config_ignores_removed_network_fields(self):
        vms.validate_vm_runtime_config({
            "network_mode": "fixed",
            "network_name": "",
            "fixed_ip": "10.250.250.10/24"
        })

    def test_validate_vm_runtime_config_requires_gpu_resources_when_enabled(self):
        with self.assertRaises(ValueError):
            vms.validate_vm_runtime_config({
                "gpu_enabled": True,
                "gpu_resources": []
            })

    def test_validate_vm_runtime_config_requires_usb_resources_when_enabled(self):
        with self.assertRaises(ValueError):
            vms.validate_vm_runtime_config({
                "usb_enabled": True,
                "usb_resources": []
            })


# capability_id: console.vm-source.raw-format-inference
class VMImageFormatInferenceTests(UnitTestCase):
    def test_native_raw_and_compressed_media_formats_match_ui_hints(self):
        for candidate, expected in (
                ("disk.raw", "raw"), ("DISK.RAW", "raw"),
                ("disk.raw.gz", "raw.gz"), ("disk.RAW.XZ", "raw"),
                ("https://example.invalid/disk.%52%41%57", "raw"),
                ("https://example.invalid/%E7%A3%81%E7%9B%98%2ERAW?download=/other.iso#other.qcow2", "raw"),
                ("disk.qcow2.gz", "qcow2"), ("disk.img.xz", "img"),
                ("disk.IMG.GZ", "img.gz"),
                ("installer.iso.gz", "iso"), ("installer.ISO.XZ", "iso")):
            with self.subTest(candidate=candidate):
                self.assertEqual(vms._infer_asset_format(candidate), expected)

    def test_existing_media_and_archives_remain_supported(self):
        for suffix in ("qcow2", "img", "iso", "tar.gz", "tar.xz", "gz", "xz", "tar"):
            with self.subTest(suffix=suffix):
                self.assertEqual(vms._infer_asset_format("disk." + suffix), suffix)
        self.assertEqual(vms._infer_asset_format("unknown", "disk.raw"), "raw")
        self.assertEqual(vms._infer_asset_format(None, "disk.vmdk"), "vmdk")

    def test_builder_formats_and_whitespace_remain_supported(self):
        for disk_format in ("vmdk", "vdi", "vhd", "vhdx"):
            for wrapper in ("", ".gz", ".xz", ".tar", ".tar.gz", ".tar.xz"):
                expected = disk_format + wrapper
                with self.subTest(expected=expected):
                    self.assertEqual(vms._infer_asset_format("  disk." + expected + "  "), expected)
        self.assertEqual(vms._infer_asset_format("  disk.RAW.GZ  "), "raw.gz")
        self.assertEqual(vms._infer_asset_format("disk.raw?download=other.iso#other.qcow2"), "raw")
        self.assertEqual(vms._infer_asset_format("http://[invalid", "disk.raw"), "raw")
