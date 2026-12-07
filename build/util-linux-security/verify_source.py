"""Verify the official source with the authenticated maintainer identity; fail closed."""
from pathlib import Path
import base64,hashlib,json,lzma,subprocess,sys,tarfile,io,urllib.request
SOURCE_SHA='e596083744e746be7d2823b62b43f4418dd7bf56303b4dc09e6fe8112fe3d7ed'
KEY_SHA='04538d71df1c7887fe82659baf38120509960060bf3831d93f0bd671bc4a8fda'
FINGERPRINT='B0C64D14301CC6EFAEDF60E4E4B71D5EEC39C284'
URL='https://www.kernel.org/pub/linux/utils/util-linux/v2.41/util-linux-2.41.6.tar.xz'

REVIEWED_SOURCE_PATCH = {'name': 'util-linux2416-openat2-include-fix.patch',
 'sha256': 'eeadb20d0e97bfd2b06c24c1d1a50becaf162115dfc26ff0f8507d98b14a5d59',
 'upstream_commits': ['79c2881c27a0b40889cd5433d9f125689826d1d2', 'ba905a1874959c70fd706aa7d49df61076864e0a'],
 'files': {'libmount/src/hook_idmap.c': {'before_sha256': 'f6fc59c0ffa7e4d1a9adfc2b0811e64e9c146dc7f625297031fa9666523ab374',
                                         'after_sha256': 'e196a9475e087cb03c5fc67348e6bcd4b67ebe5b88ac2f08ca8b031ee62d92cd'},
           'include/fileutils.h': {'before_sha256': '20644b9d5b5b10ba27ed83470f4ad8694e4120b4701dd9a3455c79ae703d8855',
                                   'after_sha256': 'f76cb2a5483a7e3727f817034abb53bd5a575964ed5beb4c87aee5102d2ef7ca'},
           'lib/fileutils.c': {'before_sha256': 'cbb76a907978a60635809645484aa252328dac0f9bfebe2f0a17c476be4c6e66',
                               'after_sha256': '089d04efb3818a54d0484cae66854d61e9d4555b95a437f3ecdea6367898142c'}}}

def validate_status(returncode,output):
    rows=[line.split()for line in output.splitlines()if line.startswith('[GNUPG:] ')]
    if returncode or not any(r[1]=='GOODSIG'for r in rows) or not any(r[1]=='VALIDSIG'and r[2]==FINGERPRINT and r[-1]==FINGERPRINT for r in rows):
        raise RuntimeError('Official util-linux release signature was not authenticated')
    if any(r[1]in {'EXPKEYSIG','REVKEYSIG','BADSIG','ERRSIG','KEYEXPIRED','SIGEXPIRED','KEYREVOKED','NO_PUBKEY'}for r in rows):
        raise RuntimeError('Expired/revoked/invalid util-linux signing identity')


def apply_reviewed_source_patch(source):
    patch=Path(__file__).parent/REVIEWED_SOURCE_PATCH['name']
    if hashlib.sha256(patch.read_bytes()).hexdigest()!=REVIEWED_SOURCE_PATCH['sha256']:
        raise RuntimeError('Reviewed maintenance patch changed')
    for name,expected in REVIEWED_SOURCE_PATCH['files'].items():
        if hashlib.sha256((source/name).read_bytes()).hexdigest()!=expected['before_sha256']:
            raise RuntimeError('Unexpected upstream maintenance baseline: '+name)
    subprocess.run(['patch','--batch','--forward','--fuzz=0','-p1','-i',str(patch.resolve())],cwd=source,check=True,capture_output=True)
    for name,expected in REVIEWED_SOURCE_PATCH['files'].items():
        if hashlib.sha256((source/name).read_bytes()).hexdigest()!=expected['after_sha256']:
            raise RuntimeError('Maintenance source output differs: '+name)


def main(out):
    out.mkdir(parents=True,exist_ok=True)
    key=(Path(__file__).parent/'upstream-signing-key.asc').read_bytes()
    if hashlib.sha256(key).hexdigest()!=KEY_SHA:raise RuntimeError('Verification key changed')
    armor=key.decode().split('\n\n',1)[1].split('-----END PGP PUBLIC KEY BLOCK-----',1)[0]
    packets=base64.b64decode(''.join(line for line in armor.splitlines()if line and not line.startswith('=')),validate=True)
    keyring=out/'verification-keyring.gpg';keyring.write_bytes(packets)
    archive=urllib.request.urlopen(URL,timeout=90).read()
    if hashlib.sha256(archive).hexdigest()!=SOURCE_SHA:raise RuntimeError('Official source checksum mismatch')
    signature=urllib.request.urlopen(URL.removesuffix('.xz')+'.sign',timeout=45).read();sig=out/'upstream.tar.sign';sig.write_bytes(signature)
    data=lzma.decompress(archive);home=out/'gpgv-home';home.mkdir(mode=0o700,exist_ok=True)
    result=subprocess.run(['gpgv','--homedir',str(home),'--status-fd','1','--keyring',str(keyring),str(sig),'-'],input=data,capture_output=True)
    status=(result.stdout+result.stderr).decode();(out/'source-signature-verification.log').write_text(status)
    validate_status(result.returncode,status)
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:')as source:
        for member in source:
            path=Path(member.name)
            if path.is_absolute()or'..'in path.parts:raise RuntimeError('Invalid source archive member')
        source.extractall(out)
    apply_reviewed_source_patch(out/'util-linux-2.41.6')
    (out/'source-identity.json').write_text(json.dumps({'version':'2.41.6','url':URL,'archive_sha256':SOURCE_SHA,'uncompressed_tar_sha256':hashlib.sha256(data).hexdigest(),'verification_key_sha256':KEY_SHA,'authenticated_signing_fingerprint':FINGERPRINT,'signature_log_sha256':hashlib.sha256(status.encode()).hexdigest(),'signature_verification_log':status,'source_was_patched':True,'reviewed_source_patches':[REVIEWED_SOURCE_PATCH]},indent=2)+'\n')

if __name__=='__main__':main(Path(sys.argv[1]))
