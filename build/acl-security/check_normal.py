"""Native ordinary scratch-file checks only; never run this during local source review."""
from pathlib import Path
import ctypes
import hashlib
import json
import os
import stat
import subprocess
import tempfile
import sys

RECEIPT = Path('/usr/local/share/rainbond-acl/actual-code-provenance.json')


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(output=None):
    output = Path(output) if output else RECEIPT.parent / 'normal-functional-checks.json'
    require(not output.exists() and output.parent.is_dir(), 'Refusing stale or invalid native receipt target')
    receipt = json.loads(RECEIPT.read_text())
    require(receipt['static_installation_verified'] is True and receipt['normal_functionality_pending'] is True,
            'Missing exact static installation receipt')
    paths = receipt['replaced_paths']
    for path in paths.values():
        require(digest(Path(path)) == receipt['after_files'][path]['sha256'], 'Installed code changed before native checks')
    api = ctypes.CDLL(paths['libacl'], use_errno=True)
    definitions = {
        'acl_from_text': ([ctypes.c_char_p], ctypes.c_void_p),
        'acl_from_mode': ([ctypes.c_uint], ctypes.c_void_p),
        'acl_get_fd': ([ctypes.c_int], ctypes.c_void_p),
        'acl_set_fd': ([ctypes.c_int, ctypes.c_void_p], ctypes.c_int),
        'acl_get_file_at': ([ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_int], ctypes.c_void_p),
        'acl_set_file_at': ([ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p], ctypes.c_int),
        'acl_cmp': ([ctypes.c_void_p, ctypes.c_void_p], ctypes.c_int),
        'acl_equiv_mode': ([ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)], ctypes.c_int),
        'acl_free': ([ctypes.c_void_p], ctypes.c_int),
    }
    for name, (args, result) in definitions.items():
        getattr(api, name).argtypes, getattr(api, name).restype = args, result
    err_fn = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p)
    quote_fn = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    free_fn = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p)

    class ErrorContext(ctypes.Structure):
        _fields_ = [('error', err_fn), ('quote', quote_fn), ('quote_free', free_fn)]

    errors = []
    on_error = err_fn(lambda context, fmt: errors.append('library permission-copy error'))
    on_quote = quote_fn(lambda context, text: text)
    on_free = free_fn(lambda context, text: None)
    context = ErrorContext(on_error, on_quote, on_free)
    api.perm_copy_fd.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(ErrorContext)]
    api.perm_copy_fd.restype = ctypes.c_int
    checks = []

    def command(argv):
        environment = os.environ.copy()
        environment.pop('TAR_OPTIONS', None)
        environment['LC_ALL'] = 'C'
        subprocess.run(argv, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment)
        checks.append({'command': Path(argv[0]).name, 'arguments_are_fixed_scratch_fixtures': True})

    def opened(path):
        return os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK)

    def set_acl(path, text, default=False):
        acl = api.acl_from_text(text.encode())
        require(bool(acl), 'Normal ACL text could not be parsed')
        fd = opened(path)
        try:
            result = api.acl_set_file_at(fd, b'', 0x1000, 0x4000, acl) if default else api.acl_set_fd(fd, acl)
            require(result == 0, 'Normal scratch ACL creation failed')
        finally:
            os.close(fd)
            api.acl_free(acl)

    def read_acl(path, default=False):
        fd = opened(path)
        try:
            acl = api.acl_get_file_at(fd, b'', 0x1000, 0x4000) if default else api.acl_get_fd(fd)
            require(bool(acl), 'Normal scratch ACL read failed')
            return acl
        finally:
            os.close(fd)

    def same_acl(left, right, default=False):
        a, b = read_acl(left, default), read_acl(right, default)
        try:
            require(api.acl_cmp(a, b) == 0, 'Ordinary ACL preservation failed')
        finally:
            api.acl_free(a)
            api.acl_free(b)

    def permission_copy(left, right):
        a, b = opened(left), opened(right)
        try:
            require(api.perm_copy_fd(os.fsencode(left), a, os.fsencode(right), b, ctypes.byref(context)) == 0,
                    'Shadow ordinary-FD permission-copy interface failed')
            require(not errors, 'Library reported a permission-copy error')
        finally:
            os.close(a)
            os.close(b)

    file_acl = 'u::rw-,u:65534:r--,g::r--,m::r--,o::---'
    dir_acl = 'u::rwx,u:65534:r-x,g::r-x,m::r-x,o::---'
    with tempfile.TemporaryDirectory(prefix='rainbond-acl-normal-', dir='/tmp') as folder:
        root = Path(folder)
        source = root / 'source'
        source.mkdir()
        item = source / 'ordinary.txt'
        item.write_text('alpha\n')
        set_acl(item, file_acl)
        set_acl(source, dir_acl)
        set_acl(source, dir_acl, default=True)
        archive, restored = root / 'ordinary.tar', root / 'restored'
        restored.mkdir()
        command(['/usr/bin/tar', '--acls', '-cf', str(archive), '-C', str(root), 'source'])
        command(['/usr/bin/tar', '--acls', '-xf', str(archive), '-C', str(restored)])
        require((restored / 'source/ordinary.txt').read_text() == 'alpha\n', 'Ordinary tar data round-trip failed')
        same_acl(item, restored / 'source/ordinary.txt')
        same_acl(source, restored / 'source', default=True)
        copied = root / 'copied'
        command(['/usr/bin/cp', '-a', str(source), str(copied)])
        same_acl(item, copied / 'ordinary.txt')
        same_acl(source, copied, default=True)
        existing = root / 'existing'
        existing.mkdir()
        # Native-only ordinary ownership-preservation fixture, entirely inside
        # the private scratch directory. This forces the reviewed no-FD owner
        # update; it changes no account database or external/system path.
        os.chown(existing, os.geteuid(), os.getegid() + 1)
        command(['/usr/bin/cp', '-a', str(source) + '/.', str(existing)])
        require(existing.stat().st_uid == source.stat().st_uid and existing.stat().st_gid == source.stat().st_gid,
                'cp existing-directory ownership preservation failed')
        same_acl(item, existing / 'ordinary.txt')
        same_acl(source, existing, default=True)
        no_preserve = root / 'no-preserve'
        command(['/usr/bin/cp', '-R', '--no-preserve=mode', str(source), str(no_preserve)])
        a = read_acl(no_preserve)
        try:
            require(api.acl_equiv_mode(a, ctypes.byref(ctypes.c_uint())) == 0, 'cp no-preserve access mode is nontrivial')
        finally:
            api.acl_free(a)
        edited = copied / 'ordinary.txt'
        command(['/usr/bin/sed', '-i.bak', 's/alpha/beta/', str(edited)])
        require(edited.read_text() == 'beta\n', 'Ordinary sed edit failed')
        same_acl(item, edited)
        installed = root / 'installed'
        command(['/usr/bin/install', '-m', '0640', str(item), str(installed)])
        require(stat.S_IMODE(installed.stat().st_mode) == 0o640, 'Ordinary install mode failed')
        moved = root / 'moved'
        command(['/usr/bin/mv', str(installed), str(moved)])
        require(moved.read_text() == 'alpha\n', 'Ordinary mv failed')
        shared = Path('/dev/shm')
        require(shared.is_dir() and shared.stat().st_dev != root.stat().st_dev,
                'EXDEV ordinary fixture needs an already-mounted writable scratch filesystem')
        with tempfile.TemporaryDirectory(prefix='rainbond-acl-normal-', dir=shared) as other:
            target = Path(other) / 'moved-directory'
            command(['/usr/bin/mv', str(copied), str(target)])
            same_acl(source, target, default=True)
            same_acl(item, target / 'ordinary.txt.bak')
        ordinary_destination = root / 'fd-copy.txt'
        ordinary_destination.write_text('normal destination\n')
        permission_copy(item, ordinary_destination)
        same_acl(item, ordinary_destination)
        directory_destination = root / 'fd-copy-directory'
        directory_destination.mkdir()
        permission_copy(source, directory_destination)
        same_acl(source, directory_destination, default=True)
        fifo_a, fifo_b = root / 'ordinary-fifo-source', root / 'ordinary-fifo-destination'
        os.mkfifo(fifo_a, 0o640)
        os.mkfifo(fifo_b, 0o600)
        permission_copy(fifo_a, fifo_b)
        require(stat.S_IMODE(fifo_a.stat().st_mode) == stat.S_IMODE(fifo_b.stat().st_mode), 'Ordinary FIFO mode-copy failed')
    mapped = set()
    for line in Path('/proc/self/maps').read_text().splitlines():
        fields = line.split()
        if len(fields) >= 6 and 'libacl.so' in fields[-1]:
            mapped.add(str(Path(fields[-1]).resolve()))
    require(mapped == {paths['libacl']} and digest(Path(paths['libacl'])) == receipt['after_files'][paths['libacl']]['sha256'],
            'Fresh Python did not load the fixed actual library bytes')
    result = {'schema': 1, 'installation_receipt_sha256': digest(RECEIPT),
              'loaded_library_path': paths['libacl'], 'loaded_library_sha256': digest(Path(paths['libacl'])),
              'checks': checks, 'cp_existing_directory_owner_update_fixture_checked': True,
              'shadow_normal_file_directory_and_FIFO_FD_interfaces': True,
              'ordinary_native_functionality_checked': True, 'kernel': os.uname().release,
              'old_target_profile_acceptance_is_separate': True, 'whole_image_CVE_or_absence_disposition': False}
    temporary = output.with_suffix('.tmp')
    temporary.write_text(json.dumps(result, indent=2) + '\n')
    temporary.replace(output)


if __name__ == '__main__':
    check(sys.argv[1] if len(sys.argv) > 1 else None)
