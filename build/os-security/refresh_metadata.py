"""Prepare a reviewable metadata-only refresh without changing locked package bytes.

Run during release preparation, never from Docker RUN. A candidate must enter the
normal Console PR/source-ref flow before the release build consumes it.
"""
import argparse
import base64
import copy
import datetime
import email.utils
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request

_SPEC = importlib.util.spec_from_file_location('os_package_verifier', Path(__file__).with_name('verify_packages.py'))
vp = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(vp)

POLICIES = {
    'curl': ('https://deb.debian.org/debian/', 'trixie-backports', 'Debian Backports', 'xz'),
    'mariadb': ('https://dlm.mariadb.com/repo/mariadb-server/11.8/repo/debian/', 'trixie', 'MariaDB', 'gz'),
}
IDENTITY = ('Package', 'Version', 'Architecture', 'Filename', 'SHA256', 'Size')
RELATIONSHIPS = (
    'Depends',
    'Pre-Depends',
    'Recommends',
    'Suggests',
    'Enhances',
    'Breaks',
    'Conflicts',
    'Provides',
    'Replaces',
    'Built-Using',
    'Static-Built-Using',
    'Multi-Arch',
    'Essential',
    'Protected',
)
BAD_SIGNATURE = {'BADSIG', 'ERRSIG', 'EXPSIG', 'EXPKEYSIG', 'REVKEYSIG', 'NO_PUBKEY', 'KEYEXPIRED', 'SIGEXPIRED', 'KEYREVOKED'}


class Blocked(RuntimeError):
    def __init__(self, code, **details):
        super().__init__(code)
        self.report = {'status': 'blocked', 'reason': code, **details}


def ensure(condition, code, **details):
    if not condition:
        raise Blocked(code, **details)


def signature_status(returncode, output):
    rows = [line.split() for line in output.splitlines() if line.startswith('[GNUPG:] ')]
    tags = [row[1] for row in rows if len(row) >= 2]
    fingerprints = [row[-1] for row in rows if len(row) >= 3 and row[1] == 'VALIDSIG']
    ensure(returncode == 0 and 'GOODSIG' in tags and fingerprints and not BAD_SIGNATURE.intersection(tags),
           'signature_not_accepted',
           returncode=returncode,
           status_tags=tags)
    return sorted(set(fingerprints))


def verify_signature(body, key_file, workspace):
    material = key_file.read_bytes()
    if material.startswith(b'-----BEGIN PGP PUBLIC KEY BLOCK-----'):
        armor = material.decode().split('\n\n', 1)[1].split('-----END PGP PUBLIC KEY BLOCK-----', 1)[0]
        material = base64.b64decode(''.join(line for line in armor.splitlines() if line and not line.startswith('=')),
                                    validate=True)
    keyring = workspace / 'trusted-keyring.gpg'
    keyring.write_bytes(material)
    source = workspace / 'InRelease'
    source.write_bytes(body)
    home = workspace / 'gpgv-home'
    home.mkdir(mode=0o700)
    result = subprocess.run(
        ['gpgv', '--homedir', str(home), '--status-fd', '1', '--keyring',
         str(keyring), str(source)],
        capture_output=True,
        check=False)
    status = (result.stdout + result.stderr).decode(errors='replace')
    fingerprints = signature_status(result.returncode, status)
    return {
        'method': 'gpgv with explicit existing trusted keyring; no key download',
        'key_file_sha256': vp.digest(key_file.read_bytes()),
        'valid_primary_fingerprints': fingerprints,
        'verification_log_sha256': vp.digest(status.encode()),
        'verification_log': status
    }


def fetch(url):
    try:
        with urllib.request.urlopen(url, timeout=90) as response:
            ensure(response.geturl().startswith('https://'), 'insecure_metadata_redirect')
            return response.read()
    except Blocked:
        raise
    except Exception as error:
        # Public fixed URLs only; do not print proxy credentials/environment details.
        raise Blocked('metadata_fetch_failed', artifact=url.rsplit('/', 1)[-1], error_type=type(error).__name__) from error


def release_entries(release):
    rows = {}
    for line in release.get('SHA256', '').splitlines():
        parts = line.split()
        if not parts:
            continue
        ensure(len(parts) == 3 and parts[2] not in rows, 'ambiguous_release_index')
        rows[parts[2]] = (parts[0], int(parts[1]))
    return rows


def check_pins(lock, architecture, plain):
    records = [vp.fields(part) for part in plain.decode().split('\n\n') if part.strip()]
    pins = lock['packages'][architecture]
    ensure(pins and len({pin['Package'] for pin in pins}) == len(pins), 'invalid_existing_pin_set')
    changes = []
    for pin in pins:
        choices = [row for row in records if row.get('Package') == pin['Package'] and row.get('Version') == pin['Version']]
        ensure(len(choices) == 1,
               'locked_package_missing_or_ambiguous',
               architecture=architecture,
               package=pin['Package'],
               version=pin['Version'],
               available_versions=sorted({row.get('Version', '')
                                          for row in records if row.get('Package') == pin['Package']}))
        row = choices[0]
        differences = [field for field in IDENTITY if row.get(field) != pin.get(field)]
        if vp.source_identity(row) != vp.source_identity(pin):
            differences.append('Source')
        differences += [field for field in RELATIONSHIPS if row.get(field) != pin.get(field)]
        ensure(not differences,
               'locked_package_or_dependency_changed',
               architecture=architecture,
               package=pin['Package'],
               version=pin['Version'],
               fields=sorted(set(differences)))
        ensure(row['Architecture'] in (architecture, 'all'), 'wrong_package_architecture', package=pin['Package'])
        other = sorted(field for field in set(row) | set(pin)
                       if field not in IDENTITY + RELATIONSHIPS + ('Source', ) and row.get(field) != pin.get(field))
        if other:
            changes.append({'package': pin['Package'], 'non_policy_index_fields': other})
    for role, names in lock['package_sets'].items():
        ensure(names and len(names) == len(set(names)) and set(names) <= {p['Package']
                                                                          for p in pins},
               'invalid_existing_role_set',
               role=role)
    return changes


def refresh_group(lock_dir, destination, group, debian_keyring, now, minimum, download=fetch, authenticate=verify_signature):
    old = json.loads((lock_dir / (group + '-package-lock.json')).read_text())
    repository, suite, origin, extension = POLICIES[group]
    policy = {'schema': 2, 'group': group, 'repository_url': repository, 'suite': suite}
    policy_matches = all(old.get(name) == value for name, value in policy.items())
    ensure(policy_matches and set(old['indexes']) == {'amd64', 'arm64'}, 'existing_policy_changed', group=group)
    ensure(old['inrelease_file'] == group + '-InRelease', 'unexpected_existing_metadata_path', group=group)
    previous = (lock_dir / 'package-locks' / old['inrelease_file']).read_bytes()
    ensure(vp.digest(previous) == old['inrelease_sha256'] == old['metadata_sha256'], 'existing_snapshot_hash_changed')
    previous_release = vp.fields(vp.release_payload(previous))
    # The committed old lock is a reviewed pin policy, not a currently accepted repository.
    # Its old expiry is deliberately not bypassed or passed to build verification.
    body = download(repository + 'dists/' + suite + '/InRelease')
    workspace = destination.parent / ('.signature-' + group)
    workspace.mkdir()
    key = debian_keyring if group == 'curl' else lock_dir / 'mariadb-server-signing-key.asc'
    ensure(key.is_file(), 'existing_trusted_key_missing', group=group)
    if group == 'mariadb':
        ensure(vp.digest(key.read_bytes()) == old['key_sha256'], 'existing_trusted_key_changed', group=group)
    auth = authenticate(body, key, workspace)
    release = vp.fields(vp.release_payload(body))
    ensure(release.get('Codename') == suite and release.get('Origin') == origin, 'repository_identity_changed', group=group)
    date = email.utils.parsedate_to_datetime(release['Date'])
    previous_date = email.utils.parsedate_to_datetime(previous_release['Date'])
    ensure(previous_date <= date <= now + datetime.timedelta(hours=24), 'repository_date_rollback_or_future', group=group)
    old_until = previous_release.get('Valid-Until')
    until = release.get('Valid-Until')
    ensure(not old_until or until, 'valid_until_removed', group=group)
    ensure(group != 'curl' or until, 'backports_valid_until_missing')
    if until:
        deadline = email.utils.parsedate_to_datetime(until)
        ensure(deadline >= now + minimum, 'metadata_validity_too_short', group=group, valid_until=until)
        ensure(not old_until or deadline >= email.utils.parsedate_to_datetime(old_until), 'valid_until_regressed', group=group)
    entries = release_entries(release)
    candidate = copy.deepcopy(old)
    candidate['metadata_sha256'] = candidate['inrelease_sha256'] = vp.digest(body)
    frozen = destination / 'package-locks'
    frozen.mkdir(parents=True, exist_ok=True)
    (frozen / old['inrelease_file']).write_bytes(body)
    non_policy = {}
    for architecture in ('amd64', 'arm64'):
        current = candidate['indexes'][architecture]
        expected_path = 'main/binary-' + architecture + '/Packages.' + extension
        expected_file = group + '-' + architecture + '-Packages.' + extension
        ensure(current['repository_path'] == expected_path and current['file'] == expected_file,
               'existing_index_policy_changed',
               group=group,
               architecture=architecture)
        ensure(expected_path in entries, 'required_architecture_index_missing', architecture=architecture)
        expected_sha, expected_size = entries[expected_path]
        download_path = expected_path
        if release.get('Acquire-By-Hash', '').lower() == 'yes':
            download_path = expected_path.rsplit('/', 1)[0] + '/by-hash/SHA256/' + expected_sha
        content = download(repository + 'dists/' + suite + '/' + download_path)
        ensure(vp.digest(content) == expected_sha and len(content) == expected_size,
               'signed_index_hash_or_size_mismatch',
               architecture=architecture,
               expected_sha256=expected_sha,
               actual_sha256=vp.digest(content),
               expected_size=expected_size,
               actual_size=len(content),
               download_path=download_path)
        current['sha256'], current['size'] = expected_sha, expected_size
        (frozen / current['file']).write_bytes(content)
        # Existing runtime checks retain their current expiry and signed compressed/plain hash rules.
        _, _, plain = vp.locked_inputs(candidate, frozen, architecture, now)
        non_policy[architecture] = check_pins(old, architecture, plain)
    ensure(candidate['packages'] == old['packages'] and candidate['package_sets'] == old['package_sets'], 'pin_mutation')
    allowed = {'metadata_sha256', 'inrelease_sha256', 'indexes'}
    ensure(all(candidate[k] == value for k, value in old.items() if k not in allowed), 'non_metadata_lock_mutation')
    (destination / (group + '-package-lock.json')).write_text(json.dumps(candidate, indent=2) + '\n')
    return {
        'group': group,
        'old_inrelease_sha256': old['inrelease_sha256'],
        'new_inrelease_sha256': vp.digest(body),
        'old_date': previous_release['Date'],
        'new_date': release['Date'],
        'old_valid_until': old_until,
        'new_valid_until': until,
        'package_identity_and_dependency_changes': [],
        'pins_preserved': True,
        'index_transport':
        'signed same-repository by-hash' if release.get('Acquire-By-Hash', '').lower() == 'yes' else 'signed canonical path',
        'non_policy_index_differences': non_policy,
        'signature': auth
    }


def refresh(lock_dir,
            output,
            groups,
            debian_keyring,
            minimum_hours=48,
            now=None,
            download=fetch,
            authenticate=verify_signature):
    lock_dir, output = lock_dir.resolve(), output.resolve()
    ensure(not output.exists() and not output.is_relative_to(lock_dir), 'output_must_be_new_and_outside_input')
    ensure(groups and len(groups) == len(set(groups)) and set(groups) <= set(POLICIES), 'invalid_group_set')
    ensure(minimum_hours >= 24, 'minimum_validity_must_be_at_least_24_hours')
    now = now or datetime.datetime.now(datetime.timezone.utc)
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='.os-metadata-refresh-', dir=output.parent))
    try:
        destination = stage / 'build/os-security'
        destination.mkdir(parents=True)
        reports = [
            refresh_group(lock_dir, destination, group, debian_keyring, now, datetime.timedelta(hours=minimum_hours), download,
                          authenticate) for group in groups
        ]
        changes = []
        for path in destination.rglob('*'):
            if path.is_file():
                relative = path.relative_to(destination)
                old = lock_dir / relative
                if not old.exists() or old.read_bytes() != path.read_bytes():
                    changes.append({
                        'path': 'build/os-security/' + str(relative),
                        'before_sha256': vp.digest(old.read_bytes()) if old.exists() else None,
                        'after_sha256': vp.digest(path.read_bytes())
                    })
        report = {
            'status': 'review_candidate_not_approved',
            'prepared_at_utc': now.isoformat(),
            'minimum_validity_hours': minimum_hours,
            'groups': reports,
            'changed_files': changes,
            'package_pins_changed': False,
            'input_files_modified': False,
            'next_step': 'Normal Console metadata PR and reviewed source ref before the normal F release preparation/build.'
        }
        (stage / 'REFRESH_REPORT.json').write_text(json.dumps(report, indent=2) + '\n')
        # Signature work files are diagnostics, outside the proposed source overlay.
        stage.replace(output)
        return report
    except Exception:
        shutil.rmtree(stage)
        raise


def check_current(lock_dir, groups, debian_keyring, minimum_hours=48, now=None, authenticate=verify_signature):
    """No-network prepare guard: keep a sufficiently fresh reviewed source ref."""
    ensure(groups and len(groups) == len(set(groups)) and set(groups) <= set(POLICIES), 'invalid_group_set')
    ensure(minimum_hours >= 24, 'minimum_validity_must_be_at_least_24_hours')
    now = now or datetime.datetime.now(datetime.timezone.utc)
    receipts = []
    with tempfile.TemporaryDirectory(prefix='os-metadata-check-') as directory:
        for group in groups:
            lock = json.loads((lock_dir / (group + '-package-lock.json')).read_text())
            repository, suite, origin, _ = POLICIES[group]
            policy = {'schema': 2, 'group': group, 'repository_url': repository, 'suite': suite}
            ensure(all(lock.get(name) == value for name, value in policy.items()), 'existing_policy_changed', group=group)
            ensure(set(lock['indexes']) == {'amd64', 'arm64'} and lock['inrelease_file'] == group + '-InRelease',
                   'existing_index_policy_changed',
                   group=group)
            body = (lock_dir / 'package-locks' / lock['inrelease_file']).read_bytes()
            ensure(vp.digest(body) == lock['metadata_sha256'] == lock['inrelease_sha256'], 'existing_snapshot_hash_changed')
            key = debian_keyring if group == 'curl' else lock_dir / 'mariadb-server-signing-key.asc'
            ensure(key.is_file(), 'existing_trusted_key_missing', group=group)
            if group == 'mariadb':
                ensure(vp.digest(key.read_bytes()) == lock['key_sha256'], 'existing_trusted_key_changed', group=group)
            workspace = Path(directory) / group
            workspace.mkdir()
            auth = authenticate(body, key, workspace)
            release = vp.fields(vp.release_payload(body))
            ensure(release.get('Codename') == suite and release.get('Origin') == origin,
                   'repository_identity_changed',
                   group=group)
            until = release.get('Valid-Until')
            ensure(group != 'curl' or until, 'backports_valid_until_missing')
            if until:
                deadline = email.utils.parsedate_to_datetime(until)
                ensure(deadline >= now, 'metadata_expired', group=group, valid_until=until)
                ensure(deadline >= now + datetime.timedelta(hours=minimum_hours),
                       'metadata_validity_too_short',
                       group=group,
                       valid_until=until)
            for architecture in ('amd64', 'arm64'):
                _, _, plain = vp.locked_inputs(lock, lock_dir / 'package-locks', architecture, now)
                check_pins(lock, architecture, plain)
            receipts.append({
                'group': group,
                'inrelease_sha256': lock['inrelease_sha256'],
                'valid_until': until,
                'signature': auth
            })
    return {
        'status': 'current_metadata_ready',
        'network_fetches': 0,
        'minimum_validity_hours': minimum_hours,
        'package_pins_changed': False,
        'groups': receipts
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lock-dir', type=Path, default=Path(__file__).parent)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--check-current', action='store_true', help='No-network normal-prepare guard')
    parser.add_argument('--groups', nargs='+', choices=sorted(POLICIES), default=['curl', 'mariadb'])
    parser.add_argument('--debian-keyring', type=Path, default=Path('/usr/share/keyrings/debian-archive-keyring.gpg'))
    parser.add_argument('--minimum-validity-hours', type=int, default=48)
    args = parser.parse_args()
    try:
        if args.check_current:
            ensure(args.output is None, 'check_current_has_no_output_tree')
            report = check_current(args.lock_dir, args.groups, args.debian_keyring, args.minimum_validity_hours)
        else:
            ensure(args.output is not None, 'output_required_for_refresh')
            report = refresh(args.lock_dir, args.output, args.groups, args.debian_keyring, args.minimum_validity_hours)
    except Blocked as error:
        if args.check_current and error.report['reason'] in {'metadata_expired', 'metadata_validity_too_short'}:
            error.report['status'] = 'needs_metadata_refresh'
            print(json.dumps(error.report, sort_keys=True))
            raise SystemExit(3)
        print(json.dumps(error.report, sort_keys=True))
        raise SystemExit(2)
    except Exception as error:
        print(json.dumps({'status': 'blocked', 'reason': 'preparation_failed', 'error_type': type(error).__name__}))
        raise SystemExit(2)
    if args.check_current:
        print(
            json.dumps(
                {
                    'status': report['status'],
                    'network_fetches': 0,
                    'package_pins_changed': False,
                    'minimum_validity_hours': args.minimum_validity_hours
                },
                sort_keys=True))
    else:
        print(
            json.dumps(
                {
                    'status': report['status'],
                    'changed_file_count': len(report['changed_files']),
                    'output': str(args.output),
                    'package_pins_changed': False
                },
                sort_keys=True))


if __name__ == '__main__':
    main()
