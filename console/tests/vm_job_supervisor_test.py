# capability_id: console.vm-jobs.supervised-runtime
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
from unittest import TestCase, mock
from urllib.request import urlopen


class VMJobSupervisorTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='vm-supervisor-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.child = self.root / 'child.py'
        self.child.write_text('''import os,signal,sys,time
from pathlib import Path
Path(sys.argv[1]).write_text(str(os.getpid()))
if 'exit' in sys.argv: sys.exit(0)
if 'exit-once' in sys.argv:
 marker=Path(sys.argv[1]+'.exited')
 if not marker.exists():
  marker.write_text(str(os.getpid()))
  sys.exit(1)
if 'http' in sys.argv:
 from http.server import BaseHTTPRequestHandler,HTTPServer
 class Handler(BaseHTTPRequestHandler):
  def do_GET(self):
   self.send_response(200)
   self.end_headers()
   self.wfile.write(b'web available')
  def log_message(self,*args): pass
 server=HTTPServer(('127.0.0.1',0),Handler)
 Path(sys.argv[1]+'.port').write_text(str(server.server_port))
 server.serve_forever()
if 'ignore' in sys.argv: signal.signal(signal.SIGTERM,signal.SIG_IGN)
while True: time.sleep(.02)
''')

    def wait_file(self, name, process):
        path = self.root / name
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            try:
                return int(path.read_text())
            except (FileNotFoundError, ValueError):
                pass
            if process.poll() is not None:
                break
            time.sleep(.02)
        self.fail('{} missing or empty, supervisor exit {}'.format(name, process.poll()))

    def launch(self, worker_mode='', web_mode='', worker_command=None, activation=None):
        web = [sys.executable, str(self.child), str(self.root / 'web'), web_mode]
        worker = worker_command or [sys.executable, str(self.child), str(self.root / 'worker'), worker_mode]
        gate = '' if activation is None else ', worker_enabled=lambda: Path({}).read_text()=="installed"'.format(
            repr(str(activation)))
        code = ('import sys;from pathlib import Path;from console.vm_job_supervisor import supervise;'
                'sys.exit(supervise({}, {}, grace=.3{}))').format(repr(web), repr(worker), gate)
        environment = dict(os.environ, VM_JOB_RUNTIME_DIR=str(self.root / 'runtime'))
        process = subprocess.Popen([sys.executable, '-c', code], env=environment,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: self.stop(process))
        return process

    @staticmethod
    def stop(process):
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)

    def absent(self, pid):
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_no_plugin_starts_only_web_without_worker_or_heartbeat(self):
        activation = self.root / 'plugin-state'
        activation.write_text('absent')
        command = [sys.executable, '-c',
                   'from console.services.vm_job_health import publish;publish("ready");'
                   'from pathlib import Path;Path({}).write_text("started")'.format(repr(str(self.root / 'worker')))]
        process = self.launch(web_mode='http', worker_command=command, activation=activation)
        port = self.wait_file('web.port', process)
        deadline = time.monotonic() + 1.2
        while time.monotonic() < deadline:
            with urlopen('http://127.0.0.1:{}/'.format(port), timeout=1) as response:
                self.assertEqual(response.status, 200)
            time.sleep(.05)
        self.assertIsNone(process.poll())
        self.assertFalse((self.root / 'worker').exists())
        self.assertFalse((self.root / 'runtime').exists())

    def test_install_starts_worker_and_uninstall_stops_only_worker(self):
        activation = self.root / 'plugin-state'
        activation.write_text('absent')
        process = self.launch(activation=activation)
        web = self.wait_file('web', process)
        self.assertFalse((self.root / 'worker').exists())
        activation.write_text('installed')
        worker = self.wait_file('worker', process)
        activation.write_text('absent')
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            try:
                os.kill(worker, 0)
            except ProcessLookupError:
                break
            time.sleep(.02)
        self.absent(worker)
        self.assertIsNone(process.poll())
        os.kill(web, 0)

    def test_production_entrypoint_uses_plugin_installation_gate(self):
        from console import vm_job_supervisor
        with mock.patch.object(sys, 'argv', ['supervisor', '--', 'gunicorn']), \
                mock.patch.object(vm_job_supervisor, 'VMJobActivation', create=True) as activation, \
                mock.patch.object(vm_job_supervisor, 'supervise', return_value=0) as supervise:
            self.assertEqual(vm_job_supervisor.main(), 0)
            activation.assert_called_once_with()
            self.assertIs(supervise.call_args.kwargs['worker_enabled'], activation.return_value)

    def test_term_reaps_both_owned_children(self):
        process = self.launch()
        web = self.wait_file('web', process)
        worker = self.wait_file('worker', process)
        process.send_signal(signal.SIGTERM)
        self.assertEqual(process.wait(timeout=4), 128 + signal.SIGTERM)
        self.absent(web)
        self.absent(worker)

    def test_unexpected_worker_exit_keeps_web_running_and_restarts_worker(self):
        process = self.launch(worker_mode='exit-once')
        web = self.wait_file('web', process)
        old_worker = self.wait_file('worker.exited', process)
        deadline = time.monotonic() + 4
        worker_path = self.root / 'worker'
        while time.monotonic() < deadline and process.poll() is None:
            if worker_path.exists() and worker_path.read_text() not in ('', str(old_worker)):
                break
            time.sleep(.02)
        self.assertIsNone(process.poll())
        worker = int(worker_path.read_text())
        self.assertNotEqual(worker, old_worker)
        self.absent(old_worker)
        os.kill(web, 0)
        os.kill(worker, 0)
        process.terminate()
        self.assertEqual(process.wait(timeout=4), 128 + signal.SIGTERM)
        self.absent(web)
        self.absent(worker)

    def test_web_serves_requests_while_worker_repeatedly_exits_or_cannot_start(self):
        for worker_command in (None, [str(self.root / 'missing-worker')]):
            with self.subTest(worker_command=worker_command):
                for name in ('web', 'web.port'):
                    (self.root / name).unlink(missing_ok=True)
                process = self.launch(worker_mode='exit', web_mode='http', worker_command=worker_command)
                port = self.wait_file('web.port', process)
                # Exercise requests after several supervisor polls and a restart attempt.
                deadline = time.monotonic() + 1.5
                while time.monotonic() < deadline:
                    with urlopen('http://127.0.0.1:{}/'.format(port), timeout=1) as response:
                        self.assertEqual(response.status, 200)
                        self.assertEqual(response.read(), b'web available')
                    time.sleep(.05)
                self.assertIsNone(process.poll())
                process.terminate()
                self.assertEqual(process.wait(timeout=4), 128 + signal.SIGTERM)

    def test_unexpected_web_exit_stops_worker(self):
        process = self.launch(web_mode='exit')
        self.wait_file('web', process)
        self.assertEqual(process.wait(timeout=4), 1)
        if (self.root / 'worker').exists():
            self.absent(int((self.root / 'worker').read_text()))

    def test_timeout_kills_only_owned_process_groups(self):
        unrelated = subprocess.Popen([sys.executable, str(self.child), str(self.root / 'unrelated'), 'ignore'])
        self.addCleanup(lambda: self.stop(unrelated))
        process = self.launch(worker_mode='ignore', web_mode='ignore')
        web = self.wait_file('web', process)
        worker = self.wait_file('worker', process)
        process.send_signal(signal.SIGTERM)
        self.assertEqual(process.wait(timeout=4), 128 + signal.SIGTERM)
        self.absent(web)
        self.absent(worker)
        self.assertIsNone(unrelated.poll())

    def launch_family(self, leader_exits=False, worker_leader=False):
        leader = self.root / 'leader.py'
        grandchild = [sys.executable, str(self.child), str(self.root / 'grandchild'), 'ignore']
        leader.write_text('import os,subprocess,time\nfrom pathlib import Path\n' +
                          'Path({}).write_text(str(os.getpid()))\n'.format(repr(str(self.root / 'leader'))) +
                          'subprocess.Popen({})\n'.format(repr(grandchild)) +
                          'while not Path({}).exists():time.sleep(.01)\n'.format(repr(str(self.root / 'grandchild'))) +
                          ('' if leader_exits else 'while True:time.sleep(.02)\n'))
        web = [sys.executable, str(leader)]
        worker = [sys.executable, str(self.child), str(self.root / 'worker')]
        if worker_leader:
            web = [sys.executable, str(self.child), str(self.root / 'web')]
            worker = [sys.executable, str(leader)]
        code = 'from console.vm_job_supervisor import supervise;raise SystemExit(supervise({}, {}, grace=.2))'.format(
            repr(web), repr(worker))
        process = subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: self.stop(process))
        grandchild_pid = self.wait_file('grandchild', process)
        group = int((self.root / 'leader').read_text())

        def cleanup():
            try:
                os.killpg(group, signal.SIGKILL)
            except ProcessLookupError:
                pass

        self.addCleanup(cleanup)
        return process, grandchild_pid

    def test_exited_worker_reaps_its_descendants_without_stopping_web(self):
        process, grandchild = self.launch_family(leader_exits=True, worker_leader=True)
        web = self.wait_file('web', process)
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline and process.poll() is None:
            try:
                os.kill(grandchild, 0)
            except ProcessLookupError:
                break
            time.sleep(.02)
        self.assertIsNone(process.poll())
        self.absent(grandchild)
        os.kill(web, 0)
        process.terminate()
        self.assertEqual(process.wait(timeout=4), 128 + signal.SIGTERM)
        self.absent(web)

    def test_exited_leader_still_terminates_its_sigterm_ignoring_grandchild(self):
        unrelated = subprocess.Popen([sys.executable, str(self.child), str(self.root / 'unrelated'), 'ignore'])
        self.addCleanup(lambda: self.stop(unrelated))
        process, grandchild = self.launch_family(leader_exits=True)
        self.assertEqual(process.wait(timeout=4), 1)
        self.absent(grandchild)
        self.assertIsNone(unrelated.poll())
        # A subsequent supervisor starts without the first incarnation's child.
        restarted = self.launch()
        self.wait_file('web', restarted)
        restarted.terminate()
        self.assertEqual(restarted.wait(timeout=4), 143)
        self.absent(grandchild)
        self.assertIsNone(unrelated.poll())

    def test_sigterm_and_sigint_stop_owned_descendants_as_well_as_leaders(self):
        for signum in (signal.SIGTERM, signal.SIGINT):
            with self.subTest(signal=signum):
                for name in ('leader', 'grandchild', 'worker'):
                    (self.root / name).unlink(missing_ok=True)
                process, grandchild = self.launch_family()
                worker = self.wait_file('worker', process)
                process.send_signal(signum)
                self.assertEqual(process.wait(timeout=4), 128 + signum)
                self.absent(grandchild)
                self.absent(worker)

    def test_entrypoint_keeps_schema_order_and_original_web_arguments(self):
        source = Path('entrypoint.sh').read_text()
        self.assertLess(source.index('init_database\n  fi'), source.index('console.vm_job_supervisor'))
        self.assertIn('--timeout=${GUNICORN_TIMEOUT:-3700}', source)
        self.assertIn('geventwebsocket.gunicorn.workers.GeventWebSocketWorker', source)
        self.assertIn('--workers=${WORKERS:-4}', source)
        self.assertIn('exec /bin/bash', source)

    def test_actual_entrypoint_runs_schema_then_both_supervised_commands(self):
        self.run_entrypoint(installed=True)

    def test_actual_entrypoint_without_plugin_runs_only_web_and_writes_no_heartbeat(self):
        self.run_entrypoint(installed=False)

    def run_entrypoint(self, installed):
        import shlex
        binary = self.root / 'bin'
        binary.mkdir()
        events = self.root / 'schema-events'
        supervisor = self.root / 'supervisor.py'
        supervisor.write_text(
            'import sys\nfrom unittest.mock import patch\nfrom console.vm_job_supervisor import main\n'
            'with patch("console.services.vm_job_activation.vm_plugin_installed", return_value={}):\n'
            ' raise SystemExit(main())\n'.format(installed))
        python = binary / 'python'
        python.write_text('''#!/bin/sh
if [ "$1" = "manage.py" ]; then
 if [ "$2" = "run_vm_restore_jobs" ]; then
  exec {python} {child} {worker}
 fi
 echo "$2" >> {events}
 exit 0
fi
if [ "$1" = "-m" ] && [ "$2" = "console.vm_job_supervisor" ]; then
 shift 2
 exec {python} {supervisor} "$@"
fi
exec {python} "$@"
'''.format(python=shlex.quote(sys.executable),
           supervisor=shlex.quote(str(supervisor)),
           child=shlex.quote(str(self.child)),
           worker=shlex.quote(str(self.root / 'worker')),
           events=shlex.quote(str(events))))
        (binary / 'sqlite3').write_text('#!/bin/sh\necho 1\n')
        gunicorn_command = '#!/bin/sh\nexec {} {} {} http\n'.format(
            shlex.quote(sys.executable), shlex.quote(str(self.child)), shlex.quote(str(self.root / 'web')))
        (binary / 'gunicorn').write_text(gunicorn_command)
        for path in binary.iterdir():
            path.chmod(0o755)
        (self.root / 'manage.py'
         ).write_text('import os,sys\nfrom console.services.vm_job_health import publish\n'
                      'assert sys.argv[1]=="run_vm_restore_jobs"\npublish("ready")\nos.execv(sys.executable,' +
                      repr([sys.executable, str(self.child), str(self.root / 'worker')]) + ')\n')
        environment = dict(os.environ,
                           PATH=str(binary) + os.pathsep + os.environ['PATH'],
                           PYTHONPATH=str(Path.cwd()),
                           VM_JOB_RUNTIME_DIR=str(self.root / 'runtime'),
                           DB_TYPE='sqlite3')
        process = subprocess.Popen(['bash', str(Path('entrypoint.sh').resolve())],
                                   cwd=self.root,
                                   env=environment,
                                   stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: self.stop(process))
        web = self.wait_file('web', process)
        worker = self.wait_file('worker', process) if installed else None
        port = self.wait_file('web.port', process)
        with urlopen('http://127.0.0.1:{}/'.format(port), timeout=1) as response:
            self.assertEqual(response.status, 200)
        self.assertEqual((self.root / 'runtime' / 'worker.json').exists(), installed)
        if not installed:
            self.assertFalse((self.root / 'worker').exists())
            self.assertFalse((self.root / 'runtime').exists())
        self.assertEqual(events.read_text().splitlines(), [
            'verify_required_schema', 'makemigrations', 'makemigrations', 'repair_legacy_schema', 'repair_legacy_schema',
            'migrate', 'migrate_oauth_name_scope', 'migrate_oauth_identity_schema',
            'migrate_service_recycle_fields', 'verify_required_schema'
        ])
        process.terminate()
        self.assertEqual(process.wait(timeout=4), 128 + signal.SIGTERM)
        self.absent(web)
        if worker:
            self.absent(worker)
