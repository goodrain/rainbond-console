"""Install only reviewed libacl/tar/cp bytes; preserve the actual package state."""
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

from elf_identity import identity, require

HERE = Path(__file__).resolve().parent
POLICY_SHA = '7ab7eaa9775fe64b822c50c2ac78c526cb799b6fcb57bf05c5f626e228b1ccf3'
PAYLOAD_PATH = '/opt/rainbond-acl-fixed'
RECEIPT_PATH = '/usr/local/share/rainbond-acl/actual-code-provenance.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, 'Duplicate provenance JSON field')
            result[key] = value
        return result
    return json.loads(path.read_text(), object_pairs_hook=unique)


def run(argv):
    return subprocess.check_output(argv, text=True)


def state(path):
    require(path.is_file() and not path.is_symlink(), 'Expected actual regular runtime file')
    info = path.stat()
    return {'sha256': sha(path), 'size': info.st_size, 'mode': info.st_mode & 0o7777,
            'uid': info.st_uid, 'gid': info.st_gid}


def attributes(path):
    names = os.listxattr(path, follow_symlinks=False)
    require(set(names) <= {'security.selinux'}, 'Unreviewed original executable attributes')
    return {name: hashlib.sha256(os.getxattr(path, name, follow_symlinks=False)).hexdigest() for name in names}


def metadata(policy, arch):
    rows, lists = {}, {}
    for package, expected in policy['packages'].items():
        text = run(['dpkg-query', '-W', '-f=${Package}\t${Version}\t${Architecture}\t${source:Package}\t${source:Version}', package])
        fields = text.strip().split('\t')
        require(fields == [package, expected['version'], arch, expected['source'], expected['source_version']],
                'Unreviewed installed package/source version: ' + package)
        names = run(['dpkg-query', '-L', package]).splitlines()
        require(names and all(name.startswith('/') and '..' not in Path(name).parts for name in names),
                'Missing or malformed original dpkg file list')
        rows[package], lists[package] = fields, names
    return {'package_source_rows': rows, 'file_lists': lists, 'status_sha256': sha(Path('/var/lib/dpkg/status'))}


def check_source(payload, lock, policy):
    require(sha(HERE / 'source-lock.json') == policy['source_lock_sha256'], 'Unreviewed source lock')
    source = read_json(payload / 'source-provenance.json')
    keys = {'schema', 'source_files', 'lock_sha256', 'lock', 'ACL_current_signature_verified',
            'tar_base_chain', 'candidate_built_or_executed', 'scope', 'compatibility'}
    require(set(source) == keys and source['schema'] == 1 and source['lock'] == lock and
            source['lock_sha256'] == policy['source_lock_sha256'] and source['ACL_current_signature_verified'] is True and
            source['candidate_built_or_executed'] is False, 'Unreviewed compiled source provenance')
    require(len(source['source_files']) == policy['prepared_source_file_count'] and
            canonical(source['source_files']) == policy['prepared_source_files_sha256'], 'Prepared source inventory changed')
    status = (payload / 'acl-source-signature.log').read_text()
    rows = [line.split() for line in status.splitlines() if line.startswith('[GNUPG:] ')]
    bad = {'EXPKEYSIG', 'REVKEYSIG', 'BADSIG', 'ERRSIG', 'KEYEXPIRED', 'SIGEXPIRED', 'KEYREVOKED', 'NO_PUBKEY'}
    fp = lock['acl_signing_fingerprint']
    require(any(len(row) > 1 and row[1] == 'GOODSIG' for row in rows) and
            any(len(row) > 3 and row[1] == 'VALIDSIG' and row[2] == fp and row[-1] == fp for row in rows) and
            not any(len(row) > 1 and row[1] in bad for row in rows), 'Unreviewed source signature status')
    return source


def check_payload(payload, lock, policy, arch):
    require(str(payload.resolve()) == PAYLOAD_PATH and not payload.is_symlink(), 'Unexpected source artifact location')
    record = read_json(payload / 'static-build-record.json')
    keys = {'schema', 'architecture', 'files', 'actual_libacl_files', 'compiler', 'scope',
            'candidate_main_or_library_executed_by_recorder', 'native_functional_validation_pending',
            'runtime_installation_pending_full_physical_scope', 'dpkg_versions_rewritten'}
    require(set(record) == keys and record['schema'] == 1 and record['architecture'] == arch and
            record['candidate_main_or_library_executed_by_recorder'] is False and
            record['native_functional_validation_pending'] is True and
            record['runtime_installation_pending_full_physical_scope'] is True and
            record['dpkg_versions_rewritten'] is False, 'Wrong or unreviewed static build record')
    expected_names = {'libacl/libacl.so.1.2.2400', 'libacl/libacl.so.1', 'libacl/libacl.so', 'tar', 'cp',
                      'acl-dpkg-buildflags.txt', 'tar-dpkg-buildflags.txt', 'cp-dpkg-buildflags.txt',
                      'acl-config.h', 'tar-config.h', 'cp-config.h', 'source-provenance.json', 'acl-source-signature.log'}
    require(set(record['files']) == expected_names, 'Incomplete or unreviewed build output schema')
    actual_names = {str(path.relative_to(payload)) for path in payload.rglob('*') if path.is_file() or path.is_symlink()}
    require(actual_names == set(record['files']) | {'static-build-record.json'}, 'Incomplete or unexpected source payload')
    for name, expected in record['files'].items():
        require(not Path(name).is_absolute() and '..' not in Path(name).parts, 'Invalid artifact relative path')
        path = payload / name
        if 'link' in expected:
            require(set(expected) == {'link'} and path.is_symlink() and os.readlink(path) == expected['link'] and
                    path.resolve().is_relative_to((payload / 'libacl').resolve()), 'Artifact library alias changed')
        else:
            require(path.is_file() and not path.is_symlink() and sha(path) == expected['sha256'] and
                    path.stat().st_size == expected['size'] and path.stat().st_mode & 0o7777 == expected['mode'],
                    'Source artifact hash/size/mode changed')
    require(record['actual_libacl_files'] == ['libacl/libacl.so.1.2.2400'], 'Unexpected installed-form ACL library')
    for name in ['libacl/libacl.so.1', 'libacl/libacl.so']:
        require((payload / name).resolve() == (payload / 'libacl/libacl.so.1.2.2400').resolve(),
                'Installed-form library alias does not select the recorded library')
    source = check_source(payload, lock, policy)
    names = {'libacl': payload / record['actual_libacl_files'][0], 'tar': payload / 'tar', 'cp': payload / 'cp'}
    infos = {}
    for name, path in names.items():
        require(path.stat().st_mode & 0o7777 == 0o755 and path.stat().st_uid == 0 and path.stat().st_gid == 0,
                'Unexpected native artifact owner/mode')
        info = identity(path.read_bytes(), symbols=True)
        require(info['machine'] == policy['architectures'][arch]['machine'] and not info['search_path'], 'Wrong native ELF or loader path: ' + name)
        for version in info['undefined'].values():
            require(version != 'GLIBC_PRIVATE', 'Unreviewed private libc ABI')
            found = re.fullmatch(r'GLIBC_(\d+)\.(\d+)(?:\.\d+)?', version)
            if found:
                require(tuple(map(int, found.groups())) <= (2, 41), 'Newer libc ABI required')
        row = record['files'][str(path.relative_to(payload))]
        require(info['needed'] == row['needed'], 'Actual artifact dependency metadata changed')
        infos[name] = info
    library = infos['libacl']
    require(library['soname'] == 'libacl.so.1' and 'libattr.so.1' not in library['needed'], 'ACL SONAME/dependencies changed')
    for name, version in lock['baseline_acl_export_versions'].items():
        require(library['default_exports'].get(name) == version, 'Original versioned ACL export missing')
    for name in ['acl_get_file_at', 'acl_set_file_at', 'acl_extended_file_at', 'acl_delete_def_file_at']:
        require(library['default_exports'].get(name) == 'ACL_1.3', 'Fixed ACL interface missing')
    for name in ['acl_get_file_at', 'acl_set_file_at', 'acl_delete_def_file_at']:
        require(infos['tar']['undefined'].get(name) == 'ACL_1.3', 'GNUtar does not use reviewed fixed interfaces')
    require(infos['cp']['needed'] == policy['architectures'][arch]['cp_needed'], 'cp runtime dependency set changed')
    for config, required in [('tar-config.h', ['HAVE_POSIX_ACLS', 'USE_ACL', 'HAVE_ACL_LIBACL_H']),
                             ('cp-config.h', ['USE_ACL', 'USE_XATTR', 'HAVE_ACL_SET_FD'])]:
        text = (payload / config).read_text()
        for name in required:
            pattern = r'^#define ' + name + (r'(?:[ \t]+1|[ \t]+/\*\*/|[ \t]*)[ \t]*$' if name == 'HAVE_POSIX_ACLS' else r' 1$')
            require(re.search(pattern, text, re.M), 'Native ACL feature configuration missing')
    require(all('libacl.so.1' in infos[name]['needed'] for name in ['tar', 'cp']), 'Lost CLI ACL linkage')
    return record, source, names, infos


def acl_api_name(name):
    return name.startswith('acl_') or name in {'perm_copy_fd', 'perm_copy_file'}


def runtime_elf(data):
    info = identity(data)
    markers = [b'acl_', b'perm_copy_fd', b'perm_copy_file']
    info['acl_exports'], info['acl_imports'] = [], []
    if acl_library_name(Path(info['soname'] or '').name) or any(marker in data for marker in markers):
        detailed = identity(data, symbols=True)
        info['acl_exports'] = sorted(name for name in detailed['default_exports'] if acl_api_name(name))
        info['acl_imports'] = sorted(name for name in detailed['undefined'] if acl_api_name(name))
    return info


def scan_runtime(payload):
    files, links, link_dirs, link_metadata = {}, {}, [], {}
    skip = {Path('/proc'), Path('/sys'), Path('/dev'), Path('/run'), payload.resolve()}
    for directory, directories, names in os.walk('/', topdown=True, followlinks=False, onerror=lambda error: (_ for _ in ()).throw(error)):
        parent = Path(directory)
        keep = []
        for name in directories:
            path = parent / name
            if path in skip:
                continue
            if path.is_symlink():
                links[str(path)] = os.readlink(path)
                link_dirs.append(path)
            else:
                keep.append(name)
        directories[:] = keep
        for name in names:
            path = parent / name
            if path.is_symlink():
                links[str(path)] = os.readlink(path)
                continue
            if not path.is_file():
                continue
            with path.open('rb') as stream:
                magic = stream.read(4)
            if magic == b'\x7fELF':
                files[str(path.resolve())] = runtime_elf(path.read_bytes())
    for name, target in links.items():
        info = Path(name).lstat()
        link_metadata[name] = {'target': target, 'mode': info.st_mode & 0o7777, 'uid': info.st_uid, 'gid': info.st_gid}
    aliases = {name: str(Path(name).resolve()) for name in links}
    for alias in link_dirs:
        actual = alias.resolve()
        for real in files:
            target = Path(real)
            if target.is_relative_to(actual):
                candidate = alias / target.relative_to(actual)
                if candidate.is_file():
                    aliases[str(candidate)] = str(candidate.resolve())
    return {'ELF': files, 'aliases': aliases, 'link_targets': links, 'link_metadata': link_metadata}


def acl_library_name(name):
    # A missing SONAME does not make an additional libacl filename safe.
    return name == 'libacl.so' or name.startswith('libacl.so.')


def acl_dependency(dependency, consumer, scan, provider, providers, bindings):
    origin = str(Path(consumer).parent)
    expanded = re.sub(r'\$\{ORIGIN\}|\$ORIGIN(?=/|$)', lambda match: origin, dependency)
    basename = Path(expanded).name
    candidates = set()
    if expanded.startswith('/') and '$' not in expanded:
        target = scan['aliases'].get(expanded)
        if target is None:
            target = str(Path(expanded).resolve())
        if target in scan['ELF']:
            candidates.add(target)
    elif '/' not in expanded and '$' not in expanded:
        candidates = set(bindings.get(expanded, set()))
    else:
        # Relative slash paths depend on the caller's cwd. Do not guess a
        # safe binding if the rootfs name can designate an ACL provider.
        possible = set(bindings.get(basename, set())) & providers
        require(not possible and not acl_library_name(basename), 'Unresolved relative/tokenized ACL dependency')
    is_acl = acl_library_name(basename) or bool(candidates & providers)
    if is_acl:
        require(candidates == {provider}, 'ACL dependency does not bind only the reviewed actual provider')
    return is_acl


def check_runtime(scan, rules):
    files, aliases = scan['ELF'], scan['aliases']
    require(rules['library_path'] in files and files[rules['library_path']]['soname'] == 'libacl.so.1',
            'Reviewed actual libacl provider missing/changed')
    providers = {name for name, info in files.items()
                 if acl_library_name(Path(info['soname'] or '').name) or
                 acl_library_name(Path(name).name) or info.get('acl_exports')}
    for alias, target in aliases.items():
        if acl_library_name(Path(alias).name):
            require(target in files, 'Unresolved physical libacl alias')
            providers.add(target)
    require(providers == {rules['library_path']}, 'Unknown or missing physical libacl library')
    bindings = {}
    for name in files:
        bindings.setdefault(Path(name).name, set()).add(name)
    for alias, target in aliases.items():
        if target in files:
            bindings.setdefault(Path(alias).name, set()).add(target)
    consumers = []
    for name, info in files.items():
        bound = [acl_dependency(dependency, name, scan, rules['library_path'], providers, bindings)
                 for dependency in info['needed']]
        if any(bound) or info.get('acl_imports'):
            consumers.append(name)
    require(sorted(consumers) == rules['consumer_paths'], 'Unknown or missing physical libacl consumer')
    aliases = {name: target for name, target in scan['aliases'].items() if target in rules['files']}
    for name, target in rules['expected_reference_aliases'].items():
        require(aliases.get(name) == target and Path(name).is_file(), 'Reviewed runtime alias missing/changed')
    return aliases


def alias_metadata(scan, aliases):
    return {name: value for name, value in scan['link_metadata'].items()
            if name in aliases or any(alias.startswith(name.rstrip('/') + '/') for alias in aliases)}


def install(payload):
    require(sha(HERE / 'runtime-policy.json') == POLICY_SHA, 'Runtime review policy changed')
    policy = read_json(HERE / 'runtime-policy.json')
    lock = read_json(HERE / 'source-lock.json')
    arch = run(['dpkg', '--print-architecture']).strip()
    require(arch in policy['architectures'], 'Unsupported native ACL architecture')
    rules = policy['architectures'][arch]
    receipt = Path(RECEIPT_PATH)
    require(not receipt.exists(), 'Refusing stale ACL success provenance')
    record, source, inputs, infos = check_payload(payload, lock, policy, arch)
    before_metadata = metadata(policy, arch)
    before = {}
    before_attributes = {}
    for name, expected in rules['files'].items():
        path = Path(name)
        require(str(path.resolve()) == name, 'Reviewed actual file target changed')
        current = state(path)
        require(current == {key: expected[key] for key in current}, 'Original code/size/mode/uid/gid changed: ' + name)
        listed = [Path(item).resolve() for item in before_metadata['file_lists'][expected['package']] if Path(item).is_file()]
        require(path in listed, 'Actual reviewed file is not in its original package list')
        before[name] = current
        before_attributes[name] = attributes(path)
    before_scan = scan_runtime(payload)
    before_aliases = check_runtime(before_scan, rules)
    before_link_metadata = alias_metadata(before_scan, before_aliases)
    require(all(before_scan['ELF'][name]['machine'] == rules['machine'] for name in rules['files']), 'Wrong original native architecture')
    # All provenance, old-state, consumer and alias checks finish before the first write.
    for component in ['libacl', 'tar', 'cp']:
        target = Path(rules['replacement_paths'][component])
        shutil.copyfile(inputs[component], target)
    after = {name: state(Path(name)) for name in rules['files']}
    require({name: attributes(Path(name)) for name in rules['files']} == before_attributes,
            'Original executable attributes changed')
    changed = set(rules['replacement_paths'].values())
    for name, previous in before.items():
        current = after[name]
        require(all(current[key] == previous[key] for key in ['mode', 'uid', 'gid']), 'Original permissions/owner changed: ' + name)
        if name not in changed:
            require(current == previous, 'Retained reviewed CLI changed: ' + name)
    for component, path in rules['replacement_paths'].items():
        require(after[path]['sha256'] == sha(inputs[component]) and after[path]['size'] == inputs[component].stat().st_size,
                'Installed actual bytes do not match fixed payload')
    after_scan = scan_runtime(payload)
    require(check_runtime(after_scan, rules) == before_aliases and after_scan['link_targets'] == before_scan['link_targets'],
            'Reviewed runtime aliases changed')
    require(alias_metadata(after_scan, before_aliases) == before_link_metadata, 'Runtime alias owner/mode changed')
    require(metadata(policy, arch) == before_metadata, 'Original dpkg metadata changed')
    result = {'schema': 1, 'architecture': arch, 'source_lock_sha256': policy['source_lock_sha256'],
              'source': source, 'static_build_record_sha256': sha(payload / 'static-build-record.json'),
              'runtime_policy_sha256': POLICY_SHA, 'before_files': before, 'after_files': after,
              'aliases': before_aliases, 'alias_link_metadata': before_link_metadata,
              'original_attributes_unchanged': before_attributes,
              'package_metadata_unchanged': before_metadata,
              'actual_consumer_paths': rules['consumer_paths'], 'replaced_paths': rules['replacement_paths'],
              'static_installation_verified': True, 'normal_functionality_pending': True,
              'final_image_CVE_or_absence_disposition': False, 'kernel_old_profile_validation_pending': True}
    receipt.parent.mkdir(parents=True, exist_ok=True)
    temporary = receipt.with_suffix('.tmp')
    temporary.write_text(json.dumps(result, indent=2) + '\n')
    temporary.replace(receipt)


if __name__ == '__main__':
    install(Path(sys.argv[1]))
