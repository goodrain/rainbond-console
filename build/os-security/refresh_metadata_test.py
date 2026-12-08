"""Pure metadata and signature-status mocks; no signing keys or signatures are generated."""
import datetime
import gzip
import importlib.util
import json
import lzma
from pathlib import Path
import re
import shutil
import tempfile
import unittest

_SPEC = importlib.util.spec_from_file_location('refresh', Path(__file__).with_name('refresh_metadata.py'))
r = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(r)
CONTEXT = Path(__file__).parent
NOW = datetime.datetime(2026, 12, 14, 12, tzinfo=datetime.timezone.utc)


def set_field(record, key, value):
    if value is None:
        record.pop(key, None)
    else:
        record[key] = value


def control(record):
    return '\n'.join(key + ': ' + value.replace('\n', '\n ') for key, value in record.items())


class RefreshTests(unittest.TestCase):
    def setup_data(self, directory, mutate=None):
        base = Path(directory)
        locks = base / 'input'
        shutil.copytree(CONTEXT, locks, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        keyring = base / 'existing-trusted-keyring'
        keyring.write_bytes(b'public-keyring-fixture-not-used-for-crypto')
        data = {}
        for group in ('curl', 'mariadb'):
            lock = json.loads((locks / (group + '-package-lock.json')).read_text())
            repository, suite, _, extension = r.POLICIES[group]
            body = (locks / 'package-locks' / lock['inrelease_file']).read_bytes()
            # Pin a synthetic test clock independently of future reviewed metadata PR dates.
            text = re.sub(r'^Date:.*$', 'Date: Sun, 06 Dec 2026 20:22:09 UTC', body.decode(), flags=re.M)
            if group == 'curl':
                text = re.sub(r'^Valid-Until:.*$', 'Valid-Until: Sun, 13 Dec 2026 20:22:09 UTC', text, flags=re.M)
            (locks / 'package-locks' / lock['inrelease_file']).write_text(text)
            lock['metadata_sha256'] = lock['inrelease_sha256'] = r.vp.digest(text.encode())
            (locks / (group + '-package-lock.json')).write_text(json.dumps(lock))
            text = re.sub(r'^Date:.*$', 'Date: Mon, 14 Dec 2026 10:00:00 UTC', text, flags=re.M)
            if group == 'curl':
                text = re.sub(r'^Valid-Until:.*$', 'Valid-Until: Mon, 21 Dec 2026 10:00:00 UTC', text, flags=re.M)
            for arch in ('amd64', 'arm64'):
                index = lock['indexes'][arch]
                compressed = (locks / 'package-locks' / index['file']).read_bytes()
                plain = lzma.decompress(compressed) if extension == 'xz' else gzip.decompress(compressed)
                records = [r.vp.fields(p) for p in plain.decode().split('\n\n') if p.strip()]
                if mutate:
                    mutate(group, arch, lock, records)
                changed = ('\n\n'.join(control(p) for p in records) + '\n').encode()
                new_compressed = lzma.compress(changed) if extension == 'xz' else gzip.compress(changed, mtime=0)
                # Synthetic data uses a mocked signature verifier, never a valid test signature.
                for name, content in [(index['repository_path'], new_compressed),
                                      (index['repository_path'].rsplit('.', 1)[0], changed)]:
                    replacement = ' ' + r.vp.digest(content) + ' ' + str(len(content)) + ' ' + name
                    text = re.sub(r'^\s+[0-9a-f]{64}\s+\d+\s+' + re.escape(name) + r'$', replacement, text, flags=re.M)
                data[repository + 'dists/' + suite + '/' + index['repository_path']] = new_compressed
                if group == 'curl':
                    by_hash = index['repository_path'].rsplit('/', 1)[0] + '/by-hash/SHA256/' + r.vp.digest(new_compressed)
                    data[repository + 'dists/' + suite + '/' + by_hash] = new_compressed
            data[repository + 'dists/' + suite + '/InRelease'] = text.encode()
        return locks, base / 'candidate', keyring, data

    def execute(self, directory, mutate=None, auth=None, alter=None):
        locks, output, keyring, data = self.setup_data(directory, mutate)
        if alter:
            alter(locks, data)
        before = {str(p.relative_to(locks)): p.read_bytes() for p in locks.rglob('*') if p.is_file()}

        def signature(body, key, workspace):
            if auth:
                return auth(body, key, workspace)
            return {'method': 'MOCK signature state, not real authentication', 'valid_primary_fingerprints': ['fixture']}

        try:
            result = r.refresh(locks,
                               output, ['curl', 'mariadb'],
                               keyring,
                               now=NOW,
                               download=lambda url: data[url],
                               authenticate=signature)
        except Exception:
            self.assertFalse(output.exists())
            self.assertEqual(before, {str(p.relative_to(locks)): p.read_bytes() for p in locks.rglob('*') if p.is_file()})
            raise
        self.assertEqual(before, {str(p.relative_to(locks)): p.read_bytes() for p in locks.rglob('*') if p.is_file()})
        return result, locks, output

    def test_refresh_after_old_expiry_preserves_every_pin_and_role(self):
        with tempfile.TemporaryDirectory() as d:
            result, locks, output = self.execute(d)
            self.assertEqual(result['status'], 'review_candidate_not_approved')
            for group in ('curl', 'mariadb'):
                old = json.loads((locks / (group + '-package-lock.json')).read_text())
                new = json.loads((output / 'build/os-security' / (group + '-package-lock.json')).read_text())
                self.assertEqual(old['packages'], new['packages'])
                self.assertEqual(old['package_sets'], new['package_sets'])
                for key in old.keys() - {'metadata_sha256', 'inrelease_sha256', 'indexes'}:
                    self.assertEqual(old[key], new[key])

    def test_changed_dependency_or_identity_is_blocked(self):
        cases = [('Depends', 'changed-dependency'), ('Pre-Depends', 'changed-predependency'), ('Source', 'different-source'),
                 ('Version', '0'), ('Architecture', 'arm64'), ('SHA256', '0' * 64), ('Size', '1'),
                 ('Filename', 'pool/other.deb'), ('Provides', 'new-interface'), ('Breaks', 'new-break')]
        for field, value in cases:

            def mutate(group, arch, lock, records):
                if group == 'curl' and arch == 'amd64':
                    pin = lock['packages'][arch][0]
                    row = next(p for p in records if p['Package'] == pin['Package'] and p['Version'] == pin['Version'])
                    row[field] = value

            with self.subTest(field=field), tempfile.TemporaryDirectory() as d, self.assertRaises(r.Blocked):
                self.execute(d, mutate)

    def test_missing_locked_package_is_blocked(self):
        def mutate(group, arch, lock, records):
            if group == 'mariadb' and arch == 'arm64':
                pin = lock['packages'][arch][0]
                records[:] = [p for p in records if p['Package'] != pin['Package']]

        with tempfile.TemporaryDirectory() as d, self.assertRaises(r.Blocked):
            self.execute(d, mutate)

    def test_failure_in_second_group_leaves_no_partial_candidate(self):
        def fail(body, key, workspace):
            if b'Origin: MariaDB' in body:
                raise r.Blocked('signature_not_accepted')
            return {'method': 'MOCK'}

        with tempfile.TemporaryDirectory() as d, self.assertRaises(r.Blocked):
            self.execute(d, auth=fail)

    def test_existing_official_uri_cannot_be_replaced(self):
        def alter(locks, data):
            p = locks / 'curl-package-lock.json'
            body = json.loads(p.read_text())
            body['repository_url'] = 'https://other.invalid/'
            p.write_text(json.dumps(body))

        with tempfile.TemporaryDirectory() as d, self.assertRaises(r.Blocked):
            self.execute(d, alter=alter)

    def test_valid_until_cannot_be_removed_shortened_or_expired(self):
        for value in (None, 'Mon, 14 Dec 2026 11:00:00 UTC', 'Tue, 15 Dec 2026 10:00:00 UTC'):

            def alter(locks, data):
                key = r.POLICIES['curl'][0] + 'dists/trixie-backports/InRelease'
                text = data[key].decode()
                text = re.sub(r'^Valid-Until:.*\n', '' if value is None else 'Valid-Until: ' + value + '\n', text, flags=re.M)
                data[key] = text.encode()

            with self.subTest(value=value), tempfile.TemporaryDirectory() as d, self.assertRaises(r.Blocked):
                self.execute(d, alter=alter)

    def test_repository_origin_and_date_rollback_block(self):
        for old, new in [('Origin: Debian Backports', 'Origin: Unknown'),
                         ('Date: Mon, 14 Dec 2026 10:00:00 UTC', 'Date: Fri, 04 Dec 2026 10:00:00 UTC')]:

            def alter(locks, data):
                key = r.POLICIES['curl'][0] + 'dists/trixie-backports/InRelease'
                data[key] = data[key].replace(old.encode(), new.encode())

            with self.subTest(field=old), tempfile.TemporaryDirectory() as d, self.assertRaises(r.Blocked):
                self.execute(d, alter=alter)

    def test_uncovered_index_bytes_block(self):
        def alter(locks, data):
            key = r.POLICIES['curl'][0] + 'dists/trixie-backports/main/binary-amd64/Packages.xz'
            data[key] += b'tampered'
            for address in list(data):
                if '/binary-amd64/by-hash/' in address:
                    data[address] += b'tampered'

        with tempfile.TemporaryDirectory() as d, self.assertRaises(r.Blocked):
            self.execute(d, alter=alter)

    def test_signature_status_fails_even_on_zero_exit(self):
        for bad in sorted(r.BAD_SIGNATURE):
            status = '[GNUPG:] GOODSIG fixture owner\n[GNUPG:] VALIDSIG fixture\n[GNUPG:] ' + bad + ' fixture\n'
            with self.subTest(tag=bad), self.assertRaises(r.Blocked):
                r.signature_status(0, status)
        for code, text in [(1, '[GNUPG:] GOODSIG fixture\n[GNUPG:] VALIDSIG fixture'), (0, '[GNUPG:] GOODSIG fixture'),
                           (0, '[GNUPG:] VALIDSIG fixture')]:
            with self.assertRaises(r.Blocked):
                r.signature_status(code, text)

    def test_valid_signature_status_is_explicit(self):
        self.assertEqual(r.signature_status(0, '[GNUPG:] GOODSIG fixture owner\n[GNUPG:] VALIDSIG fixture'), ['fixture'])

    def test_output_cannot_overwrite_input_or_existing_path(self):
        with tempfile.TemporaryDirectory() as d:
            locks, output, keyring, data = self.setup_data(d)
            with self.assertRaises(r.Blocked):
                r.refresh(locks, locks / 'nested', ['curl'], keyring)
            output.mkdir()
            with self.assertRaises(r.Blocked):
                r.refresh(locks, output, ['curl'], keyring)

    def test_signed_by_hash_avoids_rolling_canonical_index(self):
        def alter(locks, data):
            canonical = r.POLICIES['curl'][0] + 'dists/trixie-backports/main/binary-amd64/Packages.xz'
            data[canonical] = b'a different rolling snapshot'

        with tempfile.TemporaryDirectory() as d:
            result, _, _ = self.execute(d, alter=alter)
            self.assertEqual(result['groups'][0]['index_transport'], 'signed same-repository by-hash')

    def test_current_snapshot_ready_without_fetch_and_expiry_requests_refresh(self):
        with tempfile.TemporaryDirectory() as d:
            locks, _, keyring, _ = self.setup_data(d)

            def auth(body, key, workspace):
                return {'method': 'MOCK signature, not cryptographic proof'}

            current = datetime.datetime(2026, 12, 7, tzinfo=datetime.timezone.utc)
            result = r.check_current(locks, ['curl', 'mariadb'], keyring, now=current, authenticate=auth)
            self.assertEqual(result['status'], 'current_metadata_ready')
            self.assertEqual(result['network_fetches'], 0)
            cases = [(NOW, 'metadata_expired'),
                     (datetime.datetime(2026, 12, 12, tzinfo=datetime.timezone.utc), 'metadata_validity_too_short')]
            for now, reason in cases:
                with self.assertRaises(r.Blocked) as caught:
                    r.check_current(locks, ['curl'], keyring, now=now, authenticate=auth)
                self.assertEqual(caught.exception.report['reason'], reason)

    def test_no_freshness_disable_option(self):
        with tempfile.TemporaryDirectory() as d:
            locks, output, keyring, data = self.setup_data(d)
            with self.assertRaises(r.Blocked):
                r.refresh(locks, output, ['curl'], keyring, minimum_hours=0)


if __name__ == '__main__':
    unittest.main()
