import json
import unittest
from types import SimpleNamespace
from unittest import mock


class VMDeliveryBootMetadataTest(unittest.TestCase):
    # capability_id: rainbond-console.delivery.vm-boot-hardware
    def test_captured_root_uses_observed_controller_and_marks_new_instance(self):
        from console.services.vm_delivery_preparation import captured_component
        component = {'vm': {'disk_layout': [{'disk_key': 'disk', 'disk_role': 'root', 'bus': 'sata'}]}}
        component['service_volume_map_list'] = [{'volume_name': 'disk', 'volume_capacity': 1}, {'volume_name': 'old-data'}]
        captured_component(component, {
            'image_name': 'registry.test/captured:1',
            'disk_bus': 'virtio',
            'request_size': '8Gi',
            'capacity_gib': 8
        })
        root = component['vm']['disk_layout'][0]
        self.assertEqual(root['bus'], 'virtio')
        self.assertTrue(root['captured_system_disk'])
        self.assertEqual(root['request_size'], '8Gi')
        self.assertEqual(component['service_volume_map_list'], [{'volume_name': 'disk', 'volume_capacity': 8}])
        from console.services.market_app.new_components import NewComponents
        installer = NewComponents.__new__(NewComponents)
        attributes = installer._template_to_vm_k8s_attributes(SimpleNamespace(tenant_id='test-team', service_id='restored-vm'),
                                                              component)
        values = {attribute.name: attribute.attribute_value for attribute in attributes}
        installed_root = json.loads(values['vm_disk_layout'])[0]
        self.assertEqual(installed_root['bus'], 'virtio')
        self.assertTrue(installed_root['captured_system_disk'])
        self.assertEqual(json.loads(values['vm_disk_imports'])['disk']['source_type'], 'http-artifact')

    # capability_id: rainbond-console.delivery.vm-boot-hardware
    def test_missing_or_unsupported_controller_cannot_publish_a_bootable_version(self):
        from console.services.delivery_manifest import DeliveryError
        from console.services.vm_delivery_preparation import captured_component
        for bus in (None, '', 'unsupported'):
            with self.subTest(bus=bus), self.assertRaises(DeliveryError):
                captured_component({'vm': {}}, {'image_name': 'registry.test/captured:1', 'disk_bus': bus})

    # capability_id: rainbond-console.delivery.vm-boot-hardware
    def test_captured_controller_survives_disk_layout_normalization(self):
        from console.services.virtual_machine import vms
        for bus in ('virtio', 'sata', 'scsi'):
            with self.subTest(bus=bus):
                layout = vms._normalize_vm_disk_layout_items([{
                    'disk_key': 'disk',
                    'disk_role': 'root',
                    'bus': bus,
                    'captured_system_disk': True
                }])
                self.assertEqual(layout[0]['bus'], bus)
                self.assertTrue(layout[0]['captured_system_disk'])

    # capability_id: rainbond-console.delivery.vm-boot-hardware
    def test_layout_edits_keep_server_captured_hardware_when_client_omits_it(self):
        from console.services import virtual_machine as module
        vms = module.vms
        stored = {'disk_key': 'disk', 'disk_role': 'root', 'bus': 'scsi', 'captured_system_disk': True}
        runtime = {'disk_layout': [stored], 'boot_source_format': 'raw.gz'}
        submitted = [{'disk_key': 'disk', 'disk_role': 'root', 'source_kind': 'volume', 'device_type': 'disk'}]
        service = SimpleNamespace(service_id='cloned-vm', extend_method='vm')
        with mock.patch.object(vms, 'get_vm_runtime_config', return_value=runtime), \
                mock.patch.object(vms, 'list_vm_disks', return_value=submitted):
            validated = vms.validate_vm_disk_layout(service, [], submitted)
        self.assertEqual(validated[0]['bus'], 'scsi')
        self.assertTrue(validated[0]['captured_system_disk'])
        with mock.patch.object(vms, 'get_vm_runtime_config', return_value=runtime), \
                mock.patch.object(module.TenantServiceInfo, 'objects'), \
                mock.patch.object(vms, 'get_vm_asset_for_service', return_value=None), \
                mock.patch.object(vms, '_resolve_vm_source_media', side_effect=RuntimeError('media unavailable')), \
                mock.patch.object(vms, '_persist_managed_k8s_attribute') as persist:
            saved = vms.save_vm_disk_layout('team', 'cloned-vm', submitted, sync_context={'service_id': 'cloned-vm'})
        self.assertEqual(saved[0]['bus'], 'scsi')
        self.assertTrue(saved[0]['captured_system_disk'])
        written = json.loads(persist.call_args.args[4])
        self.assertEqual(written[0]['bus'], 'scsi')
        self.assertTrue(written[0]['captured_system_disk'])

    # capability_id: rainbond-console.delivery.vm-boot-hardware
    def test_invalid_captured_hardware_cannot_be_saved(self):
        from console.services.virtual_machine import vms
        submitted = [{'disk_key': 'disk', 'disk_role': 'root'}]
        for bus in (None, '', 'unsupported'):
            root = {'disk_role': 'root', 'captured_system_disk': True, 'bus': bus}
            with self.subTest(bus=bus), mock.patch.object(vms, 'get_vm_runtime_config', return_value={'disk_layout': [root]}), \
                    mock.patch.object(vms, '_persist_managed_k8s_attribute') as persist:
                with self.assertRaises(ValueError):
                    vms.save_vm_disk_layout('team', 'cloned-vm', submitted, sync_context={'service_id': 'cloned-vm'})
                persist.assert_not_called()
            with self.assertRaises(ValueError):
                vms._normalize_vm_disk_layout_items([root])
