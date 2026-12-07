"""Install verified SQLite bytes without changing honest distro version metadata."""
from pathlib import Path
import ctypes
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys

VERSION = '3.54.1'
SOURCE_ID = '2026-10-16 14:45:20 555e07ef33f69a0957d24d8e555b702464a131d6f1607f4c3c1e4551e8e6ca76'
SOURCE_SHA256 = '387e7f6cad4797b17848c07d453dc6606917bb356a6cfe5a3abafd38c240c71b'
REQUIRED = {'ENABLE_FTS3', 'ENABLE_FTS4', 'ENABLE_FTS5', 'ENABLE_SESSION',
            'ENABLE_PREUPDATE_HOOK', 'ENABLE_COLUMN_METADATA', 'ENABLE_UPDATE_DELETE_LIMIT',
            'ENABLE_LOAD_EXTENSION', 'MAX_VARIABLE_NUMBER=250000'}
if platform.system() != 'Linux':
    raise SystemExit('Linux image installation only; never modifies the host during local probes')
payload = Path(sys.argv[1])
record_path = 'share/rainbond-sqlite/source-identity.json'
record = json.loads((payload / record_path).read_text())
build = record['build']
if (record['version'] != VERSION or record['source_id'] != SOURCE_ID or
        record['source_archive_sha256'] != SOURCE_SHA256 or
        build['actual_version'] != VERSION or build['actual_source_id'] != SOURCE_ID or
        build['os'] != 'Linux' or build['architecture'] != platform.machine()):
    raise SystemExit('Unexpected fixed-source/build identity or target architecture')
if not REQUIRED <= set(build['actual_compile_options']):
    raise SystemExit('Build record lacks required SQLite features')

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def inventory(root):
    entries = {}
    for path in sorted(root.rglob('*')):
        rel = str(path.relative_to(root))
        if rel == record_path:
            continue
        if path.is_symlink():
            if not path.resolve().is_relative_to(root.resolve()):
                raise SystemExit('Payload symlink escapes prefix')
            entries[rel] = {'symlink': os.readlink(path)}
        elif path.is_file():
            entries[rel] = {'sha256': sha(path), 'size': path.stat().st_size,
                            'mode': path.stat().st_mode & 0o777}
    return entries

if not build.get('payload_files') or inventory(payload) != build['payload_files']:
    raise SystemExit('Payload file bytes/size/mode/symlinks differ from build record')
libs = [p for p in (payload / 'lib').glob('libsqlite3.so*')
        if p.is_file() and not p.is_symlink()]
if len(libs) != 1 or libs[0].name != build['library_filename']:
    raise SystemExit('Expected one recorded fixed SQLite ELF library')
newlib, newcli = libs[0], payload / 'bin/sqlite3'
for path, key in ((newlib, 'shared_library'), (newcli, 'cli')):
    body = path.read_bytes()
    expected_machine = {'x86_64': 62, 'aarch64': 183}.get(platform.machine())
    if (len(body) < 20 or body[:6] != b'\x7fELF\x02\x01' or expected_machine is None or
            int.from_bytes(body[18:20], 'little') != expected_machine or
            sha(path) != build[key + '_sha256'] or len(body) != build[key + '_size']):
        raise SystemExit('SQLite ELF architecture/bytes/size differ from build record')
api = ctypes.CDLL(str(newlib))
for name in ('sqlite3_libversion', 'sqlite3_sourceid', 'sqlite3_compileoption_get'):
    getattr(api, name).restype = ctypes.c_char_p
options = []
for index in range(1000):
    value = api.sqlite3_compileoption_get(index)
    if value is None:
        break
    options.append(value.decode())
if (api.sqlite3_libversion().decode() != VERSION or api.sqlite3_sourceid().decode() != SOURCE_ID or
        set(options) != set(build['actual_compile_options'])):
    raise SystemExit('Payload actual SQLite identity/features differ from build record')

def cli_identity(path, environment=None):
    value = subprocess.check_output([str(path), '--version'], env=environment, text=True).strip()
    if value.split()[:4] != (VERSION + ' ' + SOURCE_ID).split():
        raise SystemExit('CLI is not the expected fixed SQLite code')
    return value

cli_identity(newcli, dict(os.environ, LD_LIBRARY_PATH=str(payload / 'lib')))
# Check complete ownership/version inventories before modifying any installed file.
inventories = {}
for package in ('libsqlite3-0', 'sqlite3'):
    result = subprocess.run(['dpkg-query', '-L', package], capture_output=True, text=True)
    if result.returncode != 0 or not result.stdout.strip():
        raise SystemExit('Package file inventory failed: ' + package)
    inventories[package] = result.stdout.splitlines()

def package_versions():
    result = subprocess.run(['dpkg-query', '-W', '-f=${Package}=${Version}\n',
                             'libsqlite3-0', 'sqlite3'], capture_output=True, text=True)
    if result.returncode != 0 or not all(any(line.startswith(pkg + '=')
            for line in result.stdout.splitlines()) for pkg in inventories):
        raise SystemExit('Package version inventory failed')
    return result.stdout

versions_before = package_versions()
record['repaired_distro_files'] = []
for directory in ('lib', 'include', 'share/rainbond-sqlite'):
    src = payload / directory
    if src.exists():
        shutil.copytree(src, Path('/usr/local') / directory, dirs_exist_ok=True, symlinks=True)
shutil.copy2(newcli, Path('/usr/local/bin/sqlite3'))
seen = set()
for package, names in inventories.items():
    for name in names:
        path = Path(name)
        if not path.is_file():
            continue
        real = path.resolve()
        if real in seen:
            continue
        if package == 'libsqlite3-0' and path.name.startswith('libsqlite3.so'):
            replacement = newlib
        elif package == 'sqlite3' and str(path) == '/usr/bin/sqlite3':
            replacement = newcli
        else:
            continue
        if not real.read_bytes().startswith(b'\x7fELF'):
            raise SystemExit('Unexpected package-owned SQLite payload')
        old, mode = sha(real), real.stat().st_mode & 0o777
        shutil.copyfile(replacement, real)
        real.chmod(mode)
        seen.add(real)
        record['repaired_distro_files'].append({'package_owner': package, 'path': str(real),
            'before_sha256': old, 'after_sha256': sha(real), 'mode': mode,
            'dpkg_version_metadata_changed': False})
if {row['package_owner'] for row in record['repaired_distro_files']} != set(inventories):
    raise SystemExit('Both package-owned SQLite library and CLI must be repaired')
subprocess.run(['ldconfig'], check=True)
probe = '''import hashlib,json,pathlib,sqlite3,_sqlite3
c=sqlite3.connect(":memory:")
paths=sorted({line.split(None,5)[-1].strip() for line in pathlib.Path("/proc/self/maps").read_text().splitlines() if "libsqlite3.so" in line})
print(json.dumps({"version":sqlite3.sqlite_version,"source_id":c.execute("select sqlite_source_id()").fetchone()[0],"compile_options":[r[0] for r in c.execute("pragma compile_options")],"extension_path":_sqlite3.__file__,"loaded_libraries":[{"path":p,"sha256":hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()} for p in paths]}))'''
actual = json.loads(subprocess.check_output([sys.executable, '-c', probe], text=True))
if (actual['version'] != VERSION or actual['source_id'] != SOURCE_ID or
        set(actual['compile_options']) != set(options) or not actual.get('loaded_libraries') or
        any(row['sha256'] != build['shared_library_sha256'] for row in actual['loaded_libraries'])):
    raise SystemExit('Python is not bound to the exact fixed SQLite library/features')
record['actual_python_binding'] = actual
record['actual_cli_version'] = cli_identity(Path('/usr/local/bin/sqlite3'))
record['distro_cli_version'] = cli_identity(Path('/usr/bin/sqlite3'))
record['new_shared_library_sha256'], record['new_cli_sha256'] = sha(newlib), sha(newcli)
record['dpkg_versions_retained'] = package_versions()
if record['dpkg_versions_retained'] != versions_before:
    raise SystemExit('Package version metadata changed during source maintenance')
record['scope'] = 'Actual fixed code/source; Debian scanner metadata may still report open. Immutable final image native verification and review required.'
out = Path('/usr/local/share/rainbond-sqlite')
out.mkdir(parents=True, exist_ok=True)
(out / 'actual-code-provenance.json').write_text(json.dumps(record, indent=2) + '\n')
