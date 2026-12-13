# capability_id: console.vm-jobs.supervised-runtime
import threading
import time
from types import SimpleNamespace
from unittest import TestCase, mock

from console.services import vm_job_activation
from console.models.main import RegionConfig
from www.apiclient import regionapi


class VMJobActivationTests(TestCase):
    def plugin_state(self, plugins, response=None):
        region = SimpleNamespace(enterprise_id='enterprise-a', region_name='region-a')
        with mock.patch.object(RegionConfig.objects, 'filter', return_value=[region]) as regions, \
                mock.patch.object(regionapi, 'RegionInvokeApi') as client, \
                mock.patch('django.db.connections.close_all') as close:
            client.return_value.list_plugins.return_value = (response or {'status': 200}, {'list': plugins})
            result = vm_job_activation.vm_plugin_installed()
            regions.assert_called_once_with(status='1')
            client.return_value.list_plugins.assert_called_once_with(
                'enterprise-a', 'region-a', False, connect_timeout=2, timeout=3, retries=0)
            self.assertEqual(len(client.return_value.mock_calls), 1)
            close.assert_called_once_with()
            return result

    def test_absent_vm_plugin_does_not_enable_worker(self):
        self.assertFalse(self.plugin_state([]))
        self.assertFalse(self.plugin_state([{'name': 'rainbond-agent', 'status': 'RUNNING'}]))

    def test_installed_vm_plugin_supports_architecture_variants(self):
        for name in ('rainbond-vm', 'rainbond-vm-AMD64', 'rainbond-vm-ARM64'):
            with self.subTest(name=name):
                self.assertTrue(self.plugin_state([{'name': name, 'enable_status': 'true'}]))

    def test_disabled_plugin_and_invalid_registry_responses_do_not_enable_worker(self):
        for enabled in (False, 'false'):
            with self.subTest(enabled=enabled):
                self.assertFalse(self.plugin_state([{'name': 'rainbond-vm', 'enable_status': enabled}]))
        self.assertFalse(self.plugin_state([{'name': 'rainbond-vm'}], {'status': 503}))
        self.assertFalse(self.plugin_state(None))
        self.assertFalse(self.plugin_state('invalid'))

    def test_unreachable_region_does_not_hide_plugin_in_another_region(self):
        regions = [SimpleNamespace(enterprise_id='enterprise-a', region_name=name) for name in ('offline', 'installed')]
        with mock.patch.object(RegionConfig.objects, 'filter', return_value=regions), \
                mock.patch.object(regionapi, 'RegionInvokeApi') as client:
            client.return_value.list_plugins.side_effect = [
                OSError('region unavailable'), ({'status': 200}, {'list': [{'name': 'rainbond-vm'}]})
            ]
            self.assertTrue(vm_job_activation.vm_plugin_installed())

    def wait_state(self, activation, expected):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if activation() is expected:
                return
            time.sleep(.01)
        self.fail('activation did not become {}'.format(expected))

    def test_slow_registry_lookup_does_not_block_web_supervisor(self):
        started, release = threading.Event(), threading.Event()

        def check():
            started.set()
            release.wait(timeout=2)
            return True

        activation = vm_job_activation.VMJobActivation(check=check)
        self.addCleanup(release.set)
        self.assertFalse(activation())
        self.assertTrue(started.wait(timeout=1))
        self.assertFalse(activation())
        release.set()
        self.wait_state(activation, True)

    def test_install_and_uninstall_are_detected_without_console_restart(self):
        installed = [False]
        activation = vm_job_activation.VMJobActivation(check=lambda: installed[0], interval=.05)
        self.assertFalse(activation())
        installed[0] = True
        self.wait_state(activation, True)
        installed[0] = False
        self.wait_state(activation, False)

    def test_registry_lookup_failure_leaves_worker_disabled(self):
        checked = threading.Event()

        def check():
            checked.set()
            raise OSError('registry unavailable')

        activation = vm_job_activation.VMJobActivation(check=check)
        self.assertFalse(activation())
        self.assertTrue(checked.wait(timeout=1))
        self.assertFalse(activation())

    def test_transient_region_error_returns_unknown_instead_of_false(self):
        self.assertIsNone(self.plugin_state([{'name': 'rainbond-vm'}], {'status': 503}))
        self.assertIsNone(self.plugin_state(None))
        self.assertIs(self.plugin_state([]), False)

    def test_transient_blip_retains_enabled_state_until_authoritative_uninstall(self):
        responses = iter([True, None, OSError('timeout'), False])
        calls = []

        def check():
            value = next(responses, False)
            calls.append(value)
            if isinstance(value, Exception):
                raise value
            return value

        activation = vm_job_activation.VMJobActivation(check=check, interval=.02)
        self.wait_state(activation, True)
        # Wait through both the None and OSError transient checks; worker must stay enabled.
        deadline = time.monotonic() + 2
        while len(calls) < 3 and time.monotonic() < deadline:
            activation()
            time.sleep(.01)
        self.assertGreaterEqual(len(calls), 3)
        self.assertTrue(activation())
        # Authoritative False finally disables the worker.
        self.wait_state(activation, False)
