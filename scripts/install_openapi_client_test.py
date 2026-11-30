import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class InstallOpenapiClientTests(unittest.TestCase):
    def run_install(self, available):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            log = root / 'calls.jsonl'
            stub = '''import json, os, pathlib, sys
name = pathlib.Path(sys.argv[0]).name
with open(os.environ['INSTALL_TEST_LOG'], 'a') as stream:
    stream.write(json.dumps([name] + sys.argv[1:]) + '\\n')
if name == 'curl':
    url = next(value for value in sys.argv[1:] if value.startswith('https://'))
    sys.exit(0 if os.environ['INSTALL_TEST_SOURCE'] in ('gitee', 'github') and
             os.environ['INSTALL_TEST_SOURCE'] + '.com' in url else 22)
'''
            for name in ('curl', 'tar', 'python', 'rm', 'mkdir'):
                executable = root / name
                executable.write_text('#!' + sys.executable + '\n' + stub)
                executable.chmod(0o755)
            result = subprocess.run(
                ['bash', str(Path(__file__).with_name('install_openapi_client.sh')), '--no-deps'],
                env={**os.environ, 'PATH': directory + os.pathsep + os.environ['PATH'],
                     'INSTALL_TEST_LOG': str(log), 'INSTALL_TEST_SOURCE': available},
                capture_output=True, text=True, timeout=10)
            return result, [json.loads(line) for line in log.read_text().splitlines()]

    def test_primary_download_installs_without_using_fallback(self):
        result, calls = self.run_install('gitee')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len([call for call in calls if call[0] == 'curl']), 1)
        self.assertIn(['python', '-m', 'pip', 'install', '--no-deps', '/tmp/openapi-client'], calls)

    def test_failed_primary_uses_github_before_installing(self):
        result, calls = self.run_install('github')
        self.assertEqual(result.returncode, 0, result.stderr)
        downloads = [call for call in calls if call[0] == 'curl']
        self.assertEqual(len(downloads), 2)
        self.assertTrue(any('github.com/goodrain/appstore-sdk-python/' in value for value in downloads[1]))
        self.assertTrue(any(call[0] == 'python' for call in calls))

    def test_both_downloads_failing_stops_before_extract_or_install(self):
        result, calls = self.run_install('none')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len([call for call in calls if call[0] == 'curl']), 2)
        self.assertFalse(any(call[0] in ('tar', 'python') for call in calls))
        self.assertEqual(calls[-1][0], 'rm')
