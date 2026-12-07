"""Authenticate frozen official package inputs and attest installed code bytes.

Uses the base image's APT signature verifier against an isolated local repository;
never changes package versions by hand or treats a failed command as success.
"""
from pathlib import Path, PurePosixPath
import argparse
import ctypes
import ctypes.util
import datetime
import email.utils
import gzip
import hashlib
import io
import json
import lzma
import os
import re
import shutil
import subprocess
import tarfile
import urllib.parse
import urllib.request


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(argv):
    result = subprocess.run(argv, check=True, capture_output=True)
    return result.stdout


def fields(text):
    result, key = {}, None
    for line in text.splitlines():
        if line[:1].isspace():
            require(key is not None, 'Invalid control continuation')
            result[key] += '\n' + line[1:]
        elif line:
            require(':' in line, 'Invalid control field')
            key, value = line.split(':', 1)
            value = value.removeprefix(' ')
            require(key not in result, 'Duplicate control field')
            result[key] = value
    return result


def source_identity(record):
    match = re.fullmatch(r'([a-z0-9][a-z0-9+.-]*)(?: \(([^()]+)\))?',
                         record.get('Source', record['Package']))
    require(match is not None, 'Invalid source identity')
    return match[1], match[2] or record['Version']


def release_payload(body):
    text = body.decode()
    require(text.startswith('-----BEGIN PGP SIGNED MESSAGE-----\n'), 'Expected signed InRelease')
    text = text.split('\n\n', 1)[1].split('-----BEGIN PGP SIGNATURE-----', 1)[0]
    return '\n'.join(line[2:] if line.startswith('- ') else line for line in text.splitlines())


def locked_inputs(lock, frozen, architecture, now=None):
    require(lock['schema'] == 2, 'Unsupported package lock schema')
    require(architecture in ('amd64', 'arm64'), 'Unsupported architecture')
    body = (frozen / lock['inrelease_file']).read_bytes()
    require(digest(body) == lock['inrelease_sha256'] == lock['metadata_sha256'], 'Frozen InRelease changed')
    release = fields(release_payload(body))
    require(release['Codename'] == lock['suite'], 'Wrong frozen suite')
    require(release['Origin'] == ('Debian Backports' if lock['group'] == 'curl' else 'MariaDB'), 'Wrong repository origin')
    now = now or datetime.datetime.now(datetime.timezone.utc)
    date = email.utils.parsedate_to_datetime(release['Date'])
    require(date <= now + datetime.timedelta(hours=24), 'Future repository metadata')
    if 'Valid-Until' in release:
        require(now <= email.utils.parsedate_to_datetime(release['Valid-Until']), 'Expired repository metadata')
    index = lock['indexes'][architecture]
    content = (frozen / index['file']).read_bytes()
    require(len(content) == index['size'] and digest(content) == index['sha256'], 'Frozen index changed')
    matches = [line.split() for line in release['SHA256'].splitlines()
               if len(line.split()) == 3 and line.split()[2] == index['repository_path']]
    require(matches == [[index['sha256'], str(index['size']), index['repository_path']]], 'Index not bound to signed Release')
    plain = lzma.decompress(content) if index['file'].endswith('.xz') else gzip.decompress(content)
    plain_path = index['repository_path'].rsplit('.', 1)[0]
    plain_matches = [line.split() for line in release['SHA256'].splitlines()
                     if len(line.split()) == 3 and line.split()[2] == plain_path]
    require(plain_matches == [[digest(plain), str(len(plain)), plain_path]],
            'Decompressed index not bound to signed Release')
    return body, content, plain


def authenticate_snapshot(lock, frozen, architecture, workspace, body, content, plain):
    key = Path(lock['key_file'])
    require(key.is_file(), 'Repository verification key missing')
    if 'key_sha256' in lock:
        require(digest(key.read_bytes()) == lock['key_sha256'], 'Repository verification key changed')
    root = workspace / 'snapshot'
    target = root / 'dists' / lock['suite']
    index = lock['indexes'][architecture]
    (target / index['repository_path']).parent.mkdir(parents=True, exist_ok=True)
    (target / 'InRelease').write_bytes(body)
    (target / index['repository_path']).write_bytes(content)
    (target / index['repository_path'].rsplit('.', 1)[0]).write_bytes(plain)
    lists, cache = workspace / 'apt-lists', workspace / 'apt-cache'
    (lists / 'partial').mkdir(parents=True)
    cache.mkdir()
    # Metadata is public; permit APT's unprivileged acquisition user to read it.
    for directory, _, names in os.walk(workspace):
        Path(directory).chmod(0o755)
        for name in names:
            (Path(directory) / name).chmod(0o644)
    source = workspace / 'snapshot.list'
    source.write_text('deb [arch=' + architecture + ' signed-by=' + str(key) + '] ' +
                      root.as_uri() + ' ' + lock['suite'] + ' main\n')
    # Prefer the one compressed index whose exact signed bytes were staged.
    # A signed Release may advertise other formats absent from this frozen repo.
    compression = 'xz' if index['file'].endswith('.xz') else 'gz'
    argv = ['apt-get', '-o', 'Acquire::CompressionTypes::Order::=' + compression,
            '-o', 'Dir::Etc::sourcelist=' + str(source),
            '-o', 'Dir::Etc::sourceparts=-', '-o', 'Dir::State::lists=' + str(lists),
            '-o', 'Dir::Cache=' + str(cache), '-o', 'Dir::Etc::trusted=/dev/null',
            '-o', 'Dir::Etc::trustedparts=-', '-o', 'Acquire::Languages=none',
            '-o', 'Acquire::By-Hash=false', '-o', 'Acquire::AllowInsecureRepositories=false',
            '-o', 'Acquire::AllowWeakRepositories=false',
            '-o', 'Acquire::AllowDowngradeToInsecureRepositories=false',
            '-o', 'Acquire::Check-Valid-Until=true', '-o', 'Acquire::Check-Date=true',
            '-o', 'APT::Get::AllowUnauthenticated=false',
            '-o', 'Debug::Acquire::gpgv=true', 'update']
    result = subprocess.run(argv, check=True, capture_output=True)
    log = result.stdout + result.stderr
    (workspace / 'signature-verification.log').write_bytes(log)
    require(not any(line.startswith((b'Err:', b'W:', b'E:')) for line in log.splitlines()), 'APT snapshot verification warning/error')
    releases = [p for p in lists.iterdir() if p.is_file() and p.name.endswith('_InRelease')]
    indexes = [p for p in lists.iterdir() if p.is_file() and '_binary-' + architecture + '_Packages' in p.name]
    require(len(releases) == 1 and releases[0].read_bytes() == body, 'APT authenticated another Release or no Release')
    require(len(indexes) == 1, 'APT did not acquire the exact architecture index')
    actual = run(['/usr/lib/apt/apt-helper', 'cat-file', str(indexes[0])])
    require(actual == plain, 'APT authenticated another package index')
    return {'inrelease_sha256': digest(body), 'compressed_index_sha256': digest(content),
            'plain_index_sha256': digest(plain), 'verification_log_sha256': digest(log),
            'signature_verifier': 'base image APT with signed-by; isolated frozen file repository'}


def select_packages(lock, architecture, role, plain):
    wanted = lock['package_sets'][role]
    require(len(wanted) == len(set(wanted)) and wanted, 'Invalid selected package set')
    locked = {p['Package']: p for p in lock['packages'][architecture]}
    index = [fields(paragraph) for paragraph in plain.decode().split('\n\n') if paragraph.strip()]
    selected = []
    for name in wanted:
        expected = locked[name]
        choices = [p for p in index if p.get('Package') == name and p.get('Version') == expected['Version']]
        require(len(choices) == 1, 'Package version missing or ambiguous in frozen index: ' + name)
        actual = choices[0]
        for key in ('Package', 'Version', 'Architecture', 'Filename', 'SHA256', 'Size'):
            require(actual[key] == expected[key], 'Package identity differs from lock: ' + key)
        require(source_identity(actual) == source_identity(expected), 'Package source differs from lock')
        require(actual['Architecture'] in (architecture, 'all'), 'Wrong package architecture')
        path = PurePosixPath(actual['Filename'])
        require(not path.is_absolute() and '..' not in path.parts and
                all(re.fullmatch(r'[A-Za-z0-9_+~.:=-]+', part) for part in path.parts), 'Invalid package URL path')
        selected.append(actual)
    return selected


def verify_deb(path, expected, architecture):
    data = path.read_bytes()
    require(len(data) == int(expected['Size']) and digest(data) == expected['SHA256'], 'Deb bytes/size differ from frozen lock')
    control = fields(run(['dpkg-deb', '--field', str(path)]).decode())
    for key in ('Package', 'Version', 'Architecture'):
        require(control[key] == expected[key], 'Deb control identity differs: ' + key)
    require(source_identity(control) == source_identity(expected), 'Deb source differs from frozen index')
    records = []
    stream = run(['dpkg-deb', '--fsys-tarfile', str(path)])
    with tarfile.open(fileobj=io.BytesIO(stream), mode='r:') as archive:
        for member in archive:
            name = str(PurePosixPath(member.name)).removeprefix('./')
            require(not PurePosixPath(name).is_absolute() and '..' not in PurePosixPath(name).parts, 'Invalid deb payload path')
            if member.isdir():
                continue
            row = {'path': name, 'mode': member.mode, 'package': expected['Package']}
            if member.issym():
                row['symlink'] = member.linkname
            elif member.isfile() or member.islnk():
                body = archive.extractfile(member).read()
                row.update(sha256=digest(body), size=len(body), ELF=body.startswith(b'\x7fELF'))
                if row['ELF']:
                    require(body[:6] == b'\x7fELF\x02\x01' and int.from_bytes(body[18:20], 'little') ==
                            {'amd64': 62, 'arm64': 183}[architecture], 'Wrong deb ELF architecture')
            else:
                continue
            row['verify_installed_code'] = (row.get('ELF', False) or name.startswith(('usr/bin/', 'usr/sbin/', 'usr/include/'))
                    or '/pkgconfig/' in name or re.search(r'\.so(?:\.|$)|\.a$', name) is not None)
            records.append(row)
    return records


def prepare(lock_path, role, workspace):
    require(not workspace.exists(), 'Preparation workspace already exists')
    workspace.mkdir(parents=True, mode=0o755)
    lock = json.loads(lock_path.read_text())
    architecture = run(['dpkg', '--print-architecture']).decode().strip()
    body, content, plain = locked_inputs(lock, lock_path.parent / 'package-locks', architecture)
    authentication = authenticate_snapshot(lock, lock_path.parent / 'package-locks', architecture,
                                             workspace, body, content, plain)
    packages = select_packages(lock, architecture, role, plain)
    (workspace / 'debs').mkdir()
    records = []
    for package in packages:
        path = workspace / 'debs' / (package['Package'] + '.deb')
        response = urllib.request.urlopen(lock['repository_url'] + package['Filename'], timeout=90)
        data = response.read(int(package['Size']) + 1)
        require(len(data) == int(package['Size']), 'Downloaded deb has wrong size')
        path.write_bytes(data)
        records += verify_deb(path, package, architecture)
    manifest = {'group': lock['group'], 'role': role, 'architecture': architecture,
                'lock_sha256': digest(lock_path.read_bytes()), 'authentication': authentication,
                'packages': packages, 'payload': records}
    # This is input preparation, never installed-code success provenance.
    (workspace / 'prepared-inputs.json').write_text(json.dumps(manifest, indent=2) + '\n')


def installed(workspace, output, lock_path, role, root=Path('/')):
    manifest = json.loads((workspace / 'prepared-inputs.json').read_text())
    lock = json.loads(lock_path.read_text())
    architecture = run(['dpkg', '--print-architecture']).decode().strip()
    require(manifest['group'] == lock['group'] and manifest['role'] == role and
            manifest['architecture'] == architecture and manifest['lock_sha256'] == digest(lock_path.read_bytes()),
            'Prepared lock/role/architecture changed')
    body, content, plain = locked_inputs(lock, lock_path.parent / 'package-locks', architecture)
    # Reauthenticate and rederive expected installed bytes from the locked debs,
    # rather than trusting an editable preparation manifest across the install.
    authentication = authenticate_snapshot(lock, lock_path.parent / 'package-locks', architecture,
                                             workspace / 'post-install-auth', body, content, plain)
    packages = select_packages(lock, architecture, role, plain)
    payload = []
    for package in packages:
        payload += verify_deb(workspace / 'debs' / (package['Package'] + '.deb'), package, architecture)
    require(manifest['packages'] == packages and manifest['payload'] == payload,
            'Prepared package manifest differs from reverified debs')
    manifest['authentication'] = authentication
    for package in manifest['packages']:
        actual = run(['dpkg-query', '-W', '-f=${Package}\n${Version}\n${Architecture}\n${source:Package}\n${source:Version}\n', package['Package']]).decode().splitlines()
        require(actual == [package['Package'], package['Version'], package['Architecture'], *source_identity(package)], 'Installed dpkg identity differs from verified deb')
    code = []
    for row in manifest['payload']:
        if not row['verify_installed_code']:
            continue
        path = root / row['path']
        if 'symlink' in row:
            require(path.is_symlink() and os.readlink(path) == row['symlink'], 'Installed link differs from verified deb')
        else:
            require(path.is_file() and digest(path.read_bytes()) == row['sha256'] and
                    path.stat().st_size == row['size'], 'Installed code bytes differ from verified deb: ' + row['path'])
        require(path.lstat().st_mode & 0o7777 == row['mode'], 'Installed code mode differs from verified deb: ' + row['path'])
        code.append(row)
    group = manifest['group']
    cli = '/usr/bin/curl' if group == 'curl' else '/usr/bin/mariadb'
    expected_cli = next(row for row in code if '/' + row['path'] == cli and row.get('ELF'))
    selected_cli = shutil.which('curl' if group == 'curl' else 'mysql')
    require(selected_cli is not None and Path(selected_cli).resolve() == (root / cli.lstrip('/')).resolve(),
            'PATH selects a CLI outside the verified package')
    actual_cli = run([cli, '--version']).decode().strip()
    if group == 'curl':
        require(actual_cli.split()[:2] == ['curl', '8.23.0'], 'Wrong actual curl CLI version')
        library = ctypes.CDLL(ctypes.util.find_library('curl'))
        library.curl_version.restype = ctypes.c_char_p
        version = library.curl_version().decode()
        require(version.startswith('libcurl/8.23.0 '), 'Wrong actual libcurl version')
        prefix = 'libcurl.so.'
    else:
        require('11.8.10-MariaDB' in actual_cli, 'Wrong actual MariaDB CLI version')
        alias = root / 'usr/bin/mysql'
        require(alias.is_symlink() and os.readlink(alias) == 'mariadb' and
                digest(alias.read_bytes()) == expected_cli['sha256'], 'mysql alias is not bound to verified CLI')
        library = ctypes.CDLL(ctypes.util.find_library('mariadb'))
        library.mysql_get_client_info.restype = ctypes.c_char_p
        version = library.mysql_get_client_info().decode()
        require(version == lock['expected_library_version'], 'Wrong actual MariaDB C client library version')
        prefix = 'libmariadb.so.'
    expected_libraries = {str((root / row['path']).resolve()): row['sha256']
                          for row in code if row.get('ELF') and Path(row['path']).name.startswith(prefix)}
    paths = sorted({line.split(None, 5)[-1].strip() for line in Path('/proc/self/maps').read_text().splitlines()
                    if prefix in line})
    require(paths and expected_libraries, 'Actual/expected loaded library missing')
    loaded = []
    for path in paths:
        value = digest(Path(path).read_bytes())
        require(str(Path(path).resolve()) in expected_libraries and
                value == expected_libraries[str(Path(path).resolve())],
                'Python loaded library path/bytes are not the verified deb code')
        loaded.append({'path': path, 'sha256': value})
    result = {'group': group, 'lock_sha256': manifest['lock_sha256'],
              'authenticated_inputs': manifest['authentication'], 'packages': manifest['packages'],
              'actual_code': code, 'CLI': {'path': cli, 'sha256': expected_cli['sha256'], 'version': actual_cli},
              'loaded_libraries': loaded, 'client_library_version': version,
              'raw_or_dpkg_versions_falsified': False}
    output.parent.mkdir(parents=True, exist_ok=True)
    signature_log = output.parent / (group + '-signature-verification.log')
    shutil.copyfile(workspace / 'post-install-auth/signature-verification.log', signature_log)
    result['signature_verification_log'] = {'path': str(signature_log), 'sha256': digest(signature_log.read_bytes())}
    temporary = output.with_suffix('.tmp')
    temporary.write_text(json.dumps(result, indent=2) + '\n')
    temporary.replace(output)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=['prepare', 'installed'])
    parser.add_argument('--lock', type=Path)
    parser.add_argument('--role', choices=['build', 'runtime'])
    parser.add_argument('--workspace', required=True, type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.phase == 'prepare':
        require(args.lock is not None and args.role is not None, 'Lock and role required')
        prepare(args.lock, args.role, args.workspace)
    else:
        require(args.output is not None, 'Installed provenance output required')
        require(args.lock is not None and args.role is not None, 'Lock and role required')
        installed(args.workspace, args.output, args.lock, args.role)


if __name__ == '__main__':
    main()
