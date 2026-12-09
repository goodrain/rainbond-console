# capability_id: console.vm-jobs.supervised-runtime
import errno
import os
from pathlib import Path
import signal
import tempfile
from unittest import TestCase, mock
from console.services import vm_job_health
from console.services.vm_snapshot_admission import snapshot_write_capability, require_snapshot_writer


class VMJobHealthTests(TestCase):
    def test_default_heartbeat_directory_is_ephemeral_and_can_be_overridden(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(vm_job_health.runtime_path(), Path('/tmp/rainbond-vm-jobs'))
            with mock.patch.dict(os.environ, {'VM_JOB_RUNTIME_DIR': '/custom/vm-jobs'}):
                self.assertEqual(vm_job_health.runtime_path(), Path('/custom/vm-jobs'))

    def test_old_instance_stale_heartbeat_and_symlink_are_not_readiness(self):
        with tempfile.TemporaryDirectory() as root, mock.patch.dict(os.environ, {
                'VM_JOB_RUNTIME_DIR': root,
                'VM_JOB_INSTANCE_ID': 'current-instance'
        }):
            self.assertFalse(vm_job_health.ready(now=100))
            vm_job_health.publish('ready', now=100)
            self.assertTrue(vm_job_health.ready(now=101))
            self.assertFalse(vm_job_health.ready(now=111))
            with mock.patch.dict(os.environ, {'VM_JOB_INSTANCE_ID': 'new-instance'}):
                self.assertFalse(vm_job_health.ready(now=101))
            vm_job_health.publish('database_unavailable', now=100)
            self.assertFalse(vm_job_health.ready(now=101))
            path = Path(root) / 'worker.json'
            path.unlink()
            path.symlink_to(Path(root) / 'absent')
            self.assertFalse(vm_job_health.ready(now=101))

    def test_snapshot_admission_reports_current_worker_readiness(self):
        with mock.patch.object(vm_job_health, 'ready', return_value=True):
            self.assertEqual(snapshot_write_capability(), {'available': True, 'reason': 'ready'})
            require_snapshot_writer()
        with mock.patch.object(vm_job_health, 'ready', return_value=False):
            self.assertEqual(snapshot_write_capability(), {'available': False, 'reason': 'worker_unavailable'})
            with self.assertRaises(Exception) as captured:
                require_snapshot_writer()
            self.assertEqual(captured.exception.status_code, 503)


class VMJobWorkerHealthTests(TestCase):
    def test_heartbeat_io_failure_does_not_stop_scanning_or_report_a_database_error(self):
        self.run_with_failed_heartbeat()

    def test_scan_and_heartbeat_failures_are_retried_independently(self):
        from django.db import OperationalError
        self.run_with_failed_heartbeat(OperationalError('database unavailable'))

    def test_heartbeat_recovers_readiness_after_storage_recovers(self):
        self.run_with_failed_heartbeat(recover=True)

    def run_with_failed_heartbeat(self, scan_error=None, recover=False):
        from console.services import vm_restore_worker
        handlers = {}
        scans = []
        replace = vm_job_health.os.replace

        def replace_heartbeat(source, destination):
            if not recover or len(scans) == 1:
                raise OSError(errno.EIO, 'Input/output error')
            return replace(source, destination)

        def install(signum, handler):
            previous = handlers.get(signum)
            handlers[signum] = handler
            return previous

        def scan():
            scans.append(True)
            if len(scans) == 2:
                handlers[signal.SIGTERM](signal.SIGTERM, None)
            elif scan_error is not None:
                raise scan_error

        with tempfile.TemporaryDirectory() as root, mock.patch.dict(os.environ, {
                'VM_JOB_RUNTIME_DIR': root, 'VM_JOB_INSTANCE_ID': 'current-instance'
        }), mock.patch.object(vm_restore_worker.signal, 'signal', side_effect=install), \
                mock.patch.object(vm_restore_worker, 'VMJobRunner') as factory, \
                mock.patch.object(vm_restore_worker, 'close_old_connections'), \
                mock.patch.object(vm_job_health.os, 'replace', side_effect=replace_heartbeat), \
                mock.patch.object(vm_job_health, 'publish', wraps=vm_job_health.publish) as publish, \
                self.assertLogs('default', level='WARNING') as logs:
            factory.return_value.run_once.side_effect = scan
            vm_restore_worker.run_worker(interval=0)
            self.assertEqual(len(scans), 2)
            self.assertEqual(publish.call_args_list, [
                mock.call('database_unavailable' if scan_error else 'ready'), mock.call('ready')
            ])
            self.assertEqual(vm_job_health.ready(), recover)
            self.assertEqual(list(Path(root).glob('.heartbeat-*')), [])
            self.assertTrue(any('vm_job_heartbeat_unavailable' in entry for entry in logs.output))
            self.assertEqual(any('vm_job_scan_unavailable' in entry for entry in logs.output), scan_error is not None)
