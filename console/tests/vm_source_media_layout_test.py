"""Source binding and explicit ISO eject intent use existing server-owned data."""
# capability_id: rainbond-console.vm-source.trusted-media
import copy
from types import SimpleNamespace
from unittest import mock
from django.test import SimpleTestCase
from console.tests.vm_source_media_test import make_asset, make_source, projection, SID, TENANT, REGION
from console.tests.virtual_machine_service_test import vms


class VMSourceMediaLayoutTests(SimpleTestCase):
    def test_default_root_only_layout_projects_installer_after_verified_iso(self):
        asset, service = make_asset(), make_source()
        runtime = {"asset_id": asset.ID, "boot_source_format": "img", "disk_layout": vms.build_initial_vm_disk_layout("img")}
        volumes = [{"ID": 1, "volume_name": "disk", "volume_path": "/disk", "volume_type": "nfs-storage", "pvc_count": 0}]
        with mock.patch.object(vms, "get_vm_runtime_config", return_value=copy.deepcopy(runtime)), \
                mock.patch.object(vms, "get_vm_asset_for_service", return_value=asset), \
                mock.patch.object(vms, "_resolve_vm_source_media", return_value=projection()):
            result = vms.list_vm_disks(service, volumes)
        self.assertEqual(["installer_media", "volume"], [v["source_kind"] for v in result])
        self.assertEqual("img", asset.format)

    def test_explicit_eject_persists_effective_iso_before_existing_layout_attribute(self):
        asset, service = make_asset(), make_source()
        runtime = {"asset_id": asset.ID, "boot_source_format": "img"}
        root_only = vms.build_initial_vm_disk_layout("img")
        with mock.patch("console.services.virtual_machine.TenantServiceInfo.objects.filter") as query, \
                mock.patch.object(vms, "get_vm_runtime_config", return_value=runtime), \
                mock.patch.object(vms, "get_vm_asset_for_service", return_value=asset), \
                mock.patch.object(vms, "_resolve_vm_source_media", return_value=projection()), \
                mock.patch.object(vms, "_persist_managed_k8s_attribute") as persist:
            query.return_value.first.return_value = service
            vms.save_vm_disk_layout(TENANT, SID, root_only, sync_context={"region_name": REGION})
        self.assertEqual(["vm_boot_source_format", "vm_disk_layout"], [call.args[2] for call in persist.call_args_list])
        self.assertEqual("iso", persist.call_args_list[0].args[4])
        self.assertEqual("img", asset.format)
        asset.save.assert_not_called()

    def test_source_service_lookup_requires_unique_same_asset_binding_and_original_uri(self):
        asset, source = make_asset(image_url="source-media-ns:named-source"), make_source()
        source.image, source.git_url = asset.image_url, asset.source_uri
        with mock.patch("console.services.virtual_machine.ComponentK8sAttributes.objects.filter") as attrs, \
                mock.patch("console.services.virtual_machine.TenantServiceInfo.objects.filter") as services:
            attrs.return_value.values_list.return_value = [SID]
            services.return_value.filter.return_value.only.return_value = [source]
            actual = vms._get_vm_source_media_service(asset, REGION)
            self.assertIs(source, actual)
            self.assertEqual(TENANT, attrs.call_args.kwargs["tenant_id"])
            self.assertEqual(str(asset.ID), attrs.call_args.kwargs["attribute_value"])
            self.assertEqual(TENANT, services.call_args.kwargs["tenant_id"])
            services.return_value.filter.assert_called_once_with(service_region=REGION)
            wrong_input = copy.copy(source)
            wrong_input.git_url = "https://example.invalid/unrelated.img"
            services.return_value.filter.return_value.only.return_value = [wrong_input]
            self.assertIsNone(vms._get_vm_source_media_service(asset, REGION))

    def test_installer_alias_source_lookup_is_not_assumed_to_have_vm_sid_tag(self):
        asset, source = make_asset(image_url="source-media-ns:named-installer"), make_source()
        source.image, source.git_url = asset.image_url, asset.source_uri
        with mock.patch("console.services.virtual_machine.ComponentK8sAttributes.objects.filter") as attrs, \
                mock.patch("console.services.virtual_machine.TenantServiceInfo.objects.filter") as services:
            attrs.return_value.values_list.return_value = [SID]
            services.return_value.filter.return_value.only.return_value = [source]
            self.assertIs(source, vms._get_vm_source_media_service(asset, REGION))
            services.return_value.filter.return_value.only.return_value = [source, copy.copy(source)]
            self.assertIsNone(vms._get_vm_source_media_service(asset, REGION))

    def test_foreign_parent_asset_cannot_change_tenant_lookup_scope(self):
        asset = make_asset(source_asset_id=99)
        parent = make_asset(ID=99, tenant_id="foreign")
        with mock.patch("console.services.virtual_machine.ComponentK8sAttributes.objects.filter") as attrs, \
                mock.patch("console.services.virtual_machine.TenantServiceInfo.objects.filter") as services, \
                mock.patch("console.services.virtual_machine.vm_repo.get_vm_image_instance_by_id", return_value=parent):
            attrs.return_value.values_list.return_value = []
            services.return_value.filter.return_value.only.return_value = []
            self.assertIsNone(vms._get_vm_source_media_service(asset, REGION))
            self.assertEqual(1, services.call_count)

    def test_vm_tag_owner_wins_over_existing_clone_but_unique_clone_can_survive_owner_deletion(self):
        asset, owner = make_asset(), make_source()
        owner.git_url = asset.source_uri
        clone = copy.copy(owner)
        clone.service_id, clone.service_alias, clone.git_url = "4" * 32, "grclone", ""
        with mock.patch("console.services.virtual_machine.ComponentK8sAttributes.objects.filter") as attrs, \
                mock.patch("console.services.virtual_machine.TenantServiceInfo.objects.filter") as services:
            attrs.return_value.values_list.return_value = [SID, clone.service_id]
            candidates = services.return_value.filter.return_value.only
            candidates.return_value = [clone, owner]
            self.assertIs(owner, vms._get_vm_source_media_service(asset, REGION))
            candidates.return_value = [clone]
            self.assertIs(clone, vms._get_vm_source_media_service(asset, REGION))
            other = copy.copy(clone)
            other.service_id = "5" * 32
            candidates.return_value = [clone, other]
            self.assertIsNone(vms._get_vm_source_media_service(asset, REGION))

    def test_asset_response_projects_same_artifact_root_descriptors_without_rewriting_extra(self):
        import json
        asset = make_asset(extra_json=json.dumps({
            "source_format":
            "img",
            "disks": [{
                "disk_role": "root",
                "source_type": "registry",
                "image_url": make_asset().image_url,
                "format": "img"
            }]
        }))
        before = asset.extra_json
        with mock.patch.object(vms, "_resolve_vm_source_media", return_value=projection()), \
                mock.patch.object(vms, "get_vm_asset_references", return_value=[]):
            result = vms.serialize_vm_image(asset)
        self.assertEqual("iso", result["disks"][0]["format"])
        self.assertEqual("img", result["disks"][0]["declared_format"])
        self.assertEqual(result["disks"], result["extra"]["disks"])
        self.assertEqual(before, asset.extra_json)
        asset.save.assert_not_called()

    def test_existing_bound_root_does_not_gain_a_projected_installer(self):
        asset, service = make_asset(), make_source()
        runtime = {"asset_id": asset.ID, "boot_source_format": "img", "disk_layout": vms.build_initial_vm_disk_layout("img")}
        volume = {
            "ID": 1,
            "volume_name": "disk",
            "volume_path": "/disk",
            "volume_type": "nfs-storage",
            "pvc_count": 1,
            "status": "mounted"
        }
        with mock.patch.object(vms, "get_vm_runtime_config", return_value=copy.deepcopy(runtime)), \
                mock.patch.object(vms, "get_vm_asset_for_service", return_value=asset), \
                mock.patch.object(vms, "_resolve_vm_source_media", return_value=projection()):
            result = vms.list_vm_disks(service, [volume])
        self.assertEqual(["volume"], [v["source_kind"] for v in result])
        self.assertEqual("img", asset.format)

    def test_normal_version_update_does_not_send_builder_owned_media_field(self):
        import json
        from console.services.virtual_machine import region_api
        request = {"plan": "release candidate", "vm_source_media": "iso"}
        with mock.patch.object(region_api, "_RegionInvokeApi__get_region_access_info",
                               return_value=("http://region.invalid", "")), \
                mock.patch.object(region_api, "_RegionInvokeApi__get_tenant_region_info",
                                  return_value=SimpleNamespace(region_tenant_name="target")), \
                mock.patch.object(region_api, "_set_headers"), \
                mock.patch.object(region_api, "_put", return_value=(None, {})) as sender:
            region_api.update_service_build_version_by_id(REGION, "team", "grsource", "20261203010001", request)
        self.assertEqual({"plan": "release candidate"}, json.loads(sender.call_args.kwargs["body"]))
        self.assertEqual("iso", request["vm_source_media"])

    def test_native_installer_selection_distinguishes_fresh_iso_from_old_bound_disk(self):
        asset, service = make_asset(), make_source()
        initial = {"asset_id": asset.ID, "boot_source_format": "img", "disk_layout": vms.build_initial_vm_disk_layout("img")}
        for native, count, expected in [(True, 1, 2), (False, 0, 1), (False, 1, 1), (None, 0, 2), (None, 1, 1)]:
            with self.subTest(native=native, pvc_count=count):
                volume = {
                    "ID": 1,
                    "volume_name": "disk",
                    "volume_path": "/disk",
                    "volume_type": "nfs-storage",
                    "pvc_count": count
                }
                with mock.patch.object(vms, "get_vm_runtime_config", return_value=copy.deepcopy(initial)), \
                        mock.patch.object(vms, "get_vm_asset_for_service", return_value=asset), \
                        mock.patch.object(vms, "_resolve_vm_source_media", return_value=projection()), \
                        mock.patch.object(vms, "_get_vm_native_installer_media_selected", return_value=native, create=True):
                    disks = vms.list_vm_disks(service, [volume])
                self.assertEqual(expected, len(disks))

    def test_native_selection_reads_nullable_normal_status_of_this_component(self):
        from console.services.virtual_machine import region_api
        service = make_source()
        for value in [True, False, None, "false", 0]:
            with self.subTest(value=value), \
                    mock.patch("console.services.virtual_machine.Tenants.objects.only") as tenants, \
                    mock.patch.object(region_api, "check_service_status",
                                      return_value={"bean": {"service_id": SID, "vm_installer_media_selected": value}}) as read:
                tenants.return_value.get.return_value = SimpleNamespace(tenant_name="team", enterprise_id="enterprise")
                observed = vms._get_vm_native_installer_media_selected(service)
                self.assertIs(value if type(value) is bool else None, observed)
                read.assert_called_once_with(REGION, "team", service.service_alias, "enterprise", polling=True)

    def test_native_selection_without_enterprise_context_remains_unknown(self):
        from console.services.virtual_machine import region_api
        with mock.patch("console.services.virtual_machine.Tenants.objects.only") as tenants, \
                mock.patch.object(region_api, "check_service_status") as read:
            tenants.return_value.get.return_value = SimpleNamespace(tenant_name="team", enterprise_id=None)
            self.assertIsNone(vms._get_vm_native_installer_media_selected(make_source()))
        read.assert_not_called()

    def test_normal_console_status_preserves_false_and_does_not_add_it_for_non_vm(self):
        from console.services.app import app_service
        tenant = SimpleNamespace(tenant_name="team", enterprise_id="enterprise")
        for value in [True, False, None]:
            with self.subTest(value=value), \
                    mock.patch("console.services.app.region_api.check_service_status", return_value={"bean": {
                        "cur_status": "closed", "start_time": "", "vm_installer_media_selected": value}}):
                vm = make_source()
                observed = app_service.get_service_status(tenant, vm)
                if value is None:
                    self.assertNotIn("vm_installer_media_selected", observed)
                else:
                    self.assertIs(value, observed["vm_installer_media_selected"])
                container = copy.copy(vm)
                container.extend_method = "stateless"
                self.assertNotIn("vm_installer_media_selected", app_service.get_service_status(tenant, container))

    def test_existing_creation_helpers_use_trusted_media_for_layout_and_root_import(self):
        import json
        for declared, media, effective, count in [("img", "iso", "iso", 0), ("iso", "disk", "img", 1)]:
            with self.subTest(media=media):
                asset = make_asset(declared,
                                   extra_json=json.dumps({
                                       "disks": [{
                                           "disk_role": "root",
                                           "source_type": "registry",
                                           "image_url": make_asset().image_url,
                                           "format": declared
                                       }]
                                   }))
                trusted = projection(media, declared, effective)
                trusted["source_delivered_path"] = "goodrain.me/" + asset.image_url
                with mock.patch.object(vms, "_resolve_vm_source_media", return_value=trusted):
                    selected = vms.infer_vm_boot_source_format(asset=asset)
                    layout = vms.build_initial_vm_disk_layout(selected, asset)
                    imports = vms.build_vm_create_disk_imports(asset=asset, boot_source_format=selected)
                self.assertEqual(effective, selected)
                self.assertEqual(count, len(imports))
                if media == "iso":
                    self.assertEqual("installer_media", layout[0]["source_kind"])
                else:
                    self.assertEqual("img", imports[0]["format"])
                    self.assertEqual(trusted["source_delivered_path"], imports[0]["image_url"])
                self.assertEqual(declared, asset.format)
                asset.save.assert_not_called()

    def test_unknown_native_without_a_real_zero_pvc_observation_keeps_root_only(self):
        asset, service = make_asset(), make_source()
        for value in [None, False, "0", "bad"]:
            with self.subTest(pvc_count=value):
                runtime = {
                    "asset_id": asset.ID,
                    "boot_source_format": "img",
                    "disk_layout": vms.build_initial_vm_disk_layout("img")
                }
                volume = {"ID": 1, "volume_name": "disk", "volume_path": "/disk", "pvc_count": value}
                with mock.patch.object(vms, "get_vm_runtime_config", return_value=runtime), \
                        mock.patch.object(vms, "get_vm_asset_for_service", return_value=asset), \
                        mock.patch.object(vms, "_resolve_vm_source_media", return_value=projection()), \
                        mock.patch.object(vms, "_get_vm_native_installer_media_selected", return_value=None):
                    disks = vms.list_vm_disks(service, [volume])
                self.assertEqual(["volume"], [v["source_kind"] for v in disks])

    # capability_id: rainbond-console.vm-disks.native-selected-iso-layout
    def test_normal_root_volume_round_trip_keeps_native_selected_verified_iso_visible(self):
        import json
        from console.tests.vm_source_media_test import make_version, build_list
        from console.services.virtual_machine import region_api
        asset, service = make_asset(), make_source()
        runtime = {"asset_id": asset.ID, "boot_source_format": "img", "disk_layout": vms.build_initial_vm_disk_layout("img")}
        volume = {"ID": 494, "volume_name": "disk", "volume_path": "/disk", "volume_type": "nfs-storage", "pvc_count": 1}
        rows = []

        def persist(_tenant, _service, name, _kind, value, **_kwargs):
            if name == "vm_disk_layout":
                runtime["disk_layout"] = json.loads(value)

        with mock.patch.object(vms, "get_vm_runtime_config", side_effect=lambda _: copy.deepcopy(runtime)), \
                mock.patch.object(vms, "get_vm_asset_for_service", return_value=asset), \
                mock.patch.object(vms, "_get_vm_source_media_service", return_value=service), \
                mock.patch("console.services.virtual_machine.Tenants.objects.only") as tenants, \
                mock.patch("console.services.virtual_machine.TenantServiceInfo.objects.filter") as services, \
                mock.patch.object(region_api, "get_service_build_versions", side_effect=lambda *_: build_list(rows)), \
                mock.patch.object(region_api, "check_service_status", return_value={"bean": {
                    "service_id": SID, "vm_installer_media_selected": True}}) as native, \
                mock.patch.object(vms, "_persist_managed_k8s_attribute", side_effect=persist):
            tenants.return_value.get.return_value = SimpleNamespace(tenant_name="team", enterprise_id="enterprise")
            services.return_value.first.return_value = service
            # The normal add_service_volume caller lists and saves this merged
            # root before Builder has published its trusted media result.
            initial = vms.list_vm_disks(service, [volume])
            vms.save_vm_disk_layout(TENANT, SID, initial, sync_context={"region_name": REGION})
            self.assertEqual("disk", runtime["disk_layout"][0]["disk_name"])
            native.assert_not_called()
            rows.append(make_version())
            observed = vms.list_vm_disks(service, [volume])
        self.assertEqual(["installer_media", "volume"], [d["source_kind"] for d in observed])
        self.assertEqual(["cdrom", "disk"], [d["device_type"] for d in observed])
        self.assertEqual([0, 1], [d["order_index"] for d in observed])
        self.assertEqual([True, False], [d["boot"] for d in observed])
        native.assert_called_once_with(REGION, "team", service.service_alias, "enterprise", polling=True)
        self.assertEqual("img", runtime["boot_source_format"])
        self.assertEqual("img", asset.format)
        asset.save.assert_not_called()

    def test_renamed_initial_root_uses_native_tristate_without_reinserting_ejected_iso(self):
        asset, service = make_asset(), make_source()
        for selected, count, expected in [(True, 1, 2), (False, 0, 1), (False, 1, 1), (None, 0, 2), (None, 1, 1)]:
            with self.subTest(selected=selected, count=count):
                layout = vms.build_initial_vm_disk_layout("img")
                layout[0]["disk_name"] = "disk"
                runtime = {"asset_id": asset.ID, "boot_source_format": "img", "disk_layout": layout}
                volume = {"volume_name": "disk", "volume_path": "/disk", "pvc_count": count}
                with mock.patch.object(vms, "get_vm_runtime_config", return_value=runtime), \
                        mock.patch.object(vms, "get_vm_asset_for_service", return_value=asset), \
                        mock.patch.object(vms, "_resolve_vm_source_media", return_value=projection()), \
                        mock.patch.object(vms, "_get_vm_native_installer_media_selected", return_value=selected):
                    self.assertEqual(expected, len(vms.list_vm_disks(service, [volume])))
        runtime = {"asset_id": asset.ID, "boot_source_format": "iso", "disk_layout": layout}
        with mock.patch.object(vms, "get_vm_runtime_config", return_value=runtime), \
                mock.patch.object(vms, "get_vm_asset_for_service", return_value=asset), \
                mock.patch.object(vms, "_resolve_vm_source_media", return_value=projection()), \
                mock.patch.object(vms, "_get_vm_native_installer_media_selected", return_value=True) as native:
            self.assertEqual(["volume"], [d["source_kind"] for d in vms.list_vm_disks(service, [volume])])
        native.assert_not_called()

    def test_initial_layout_semantics_ignore_only_the_display_name(self):
        initial = vms.build_initial_vm_disk_layout("img")
        renamed = copy.deepcopy(initial)
        renamed[0]["disk_name"] = "disk"
        self.assertTrue(vms._matches_initial_vm_disk_layout(renamed, "img"))
        for field, value in [("device_type", "lun"), ("source_kind", "container_disk"), ("disk_role", "data")]:
            with self.subTest(field=field):
                altered = copy.deepcopy(renamed)
                altered[0][field] = value
                if field == "disk_role":
                    altered[0]["disk_key"] = "data"
                self.assertFalse(vms._matches_initial_vm_disk_layout(altered, "img"))
        extra = copy.deepcopy(renamed)
        extra.append({
            "disk_key": "data",
            "disk_role": "data",
            "source_kind": "volume",
            "device_type": "disk",
            "order_index": 1
        })
        self.assertFalse(vms._matches_initial_vm_disk_layout(extra, "img"))

    def test_client_media_and_unknown_version_cannot_promote_renamed_root_layout(self):
        import json
        from console.tests.vm_source_media_test import make_version, build_list
        from console.services.virtual_machine import region_api
        asset = make_asset(extra_json=json.dumps({"vm_source_media": "iso", "vm_source_media_status": "verified"}))
        service = make_source()
        layout = vms.build_initial_vm_disk_layout("img")
        layout[0]["disk_name"] = "disk"
        runtime = {"asset_id": asset.ID, "boot_source_format": "img", "disk_layout": layout}
        volume = {"volume_name": "disk", "volume_path": "/disk", "pvc_count": 1}
        for row in [make_version(""), make_version(final_status="failure"), make_version(service_id="f" * 32)]:
            with self.subTest(row=row), \
                    mock.patch.object(vms, "get_vm_runtime_config", return_value=copy.deepcopy(runtime)), \
                    mock.patch.object(vms, "get_vm_asset_for_service", return_value=asset), \
                    mock.patch.object(vms, "_get_vm_source_media_service", return_value=service), \
                    mock.patch("console.services.virtual_machine.Tenants.objects.only") as tenants, \
                    mock.patch.object(region_api, "get_service_build_versions", return_value=build_list([row])), \
                    mock.patch.object(vms, "_get_vm_native_installer_media_selected", return_value=True) as native:
                tenants.return_value.get.return_value = SimpleNamespace(tenant_name="team")
                self.assertEqual(["volume"], [d["source_kind"] for d in vms.list_vm_disks(service, [volume])])
                native.assert_not_called()
        asset.save.assert_not_called()
