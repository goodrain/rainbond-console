"""Fetch checksum-bound Debian base bytes and strictly authenticate the official fix."""
from pathlib import Path
import base64,hashlib,json,io,re,subprocess,sys,tarfile,urllib.request
HERE=Path(__file__).resolve().parent

def require(value,message):
    if not value:raise RuntimeError(message)

def digest(body):return hashlib.sha256(body).hexdigest()

def download(url,maximum):
    with urllib.request.urlopen(url,timeout=120)as response:body=response.read(maximum+1)
    require(len(body)<=maximum,'Source download bound exceeded');return body

def strict_status(code,text,fingerprint):
    rows=[line.split()for line in text.splitlines()if line.startswith('[GNUPG:] ')]
    bad={'EXPKEYSIG','REVKEYSIG','BADSIG','ERRSIG','KEYEXPIRED','SIGEXPIRED','KEYREVOKED','NO_PUBKEY'}
    require(code==0 and any(len(r)>1 and r[1]=='GOODSIG'for r in rows)and any(len(r)>3 and r[1]=='VALIDSIG'and r[2]==fingerprint and r[-1]==fingerprint for r in rows)
            and not any(len(r)>1 and r[1]in bad for r in rows),'Current same-fingerprint upstream fix signature failed')

def extract(body,destination):
    with tarfile.open(fileobj=io.BytesIO(body),mode='r:*')as archive:
        require(all(not Path(m.name).is_absolute()and'..'not in Path(m.name).parts for m in archive),'Unsafe source archive path')
        archive.extractall(destination,filter='data')

def main(out):
    lock=json.loads((HERE/'source-lock.json').read_text());require(not out.exists(),'Source workspace must be fresh');out.mkdir(parents=True)
    for entry in lock['archives']:
        body=download(entry['url'],entry['size'])
        require(len(body)==entry['size']and digest(body)==entry['sha256'],'Base source differs from authenticated Debian Sources input')
        extract(body,out if entry['name'].endswith('.orig.tar.gz')else out/lock['source_directory'])
    spec=lock['upstream_patch'];patch=download(spec['url'],1024**2);signature=download(spec['signature_url'],32768)
    require(digest(patch)==spec['sha256']and digest(signature)==spec['signature_sha256'],'Upstream patch/signature bytes changed')
    key=(HERE/'upstream-signing-key.asc').read_bytes();require(digest(key)==spec['key_sha256'],'Current maintainer public key changed')
    packets=[]
    for armor in re.findall(r'-----BEGIN PGP PUBLIC KEY BLOCK-----.*?-----END PGP PUBLIC KEY BLOCK-----',key.decode(),re.S):
        body=armor.split('\n\n',1)[1].split('-----END PGP PUBLIC KEY BLOCK-----',1)[0]
        packets.append(base64.b64decode(''.join(line.strip()for line in body.splitlines()if line.strip()and not line.startswith('=')),validate=True))
    require(packets,'Maintainer public key missing');(out/'keyring.gpg').write_bytes(b''.join(packets));(out/'upstream.patch.gz').write_bytes(patch);(out/'upstream.patch.gz.asc').write_bytes(signature)
    home=out/'gpgv-home';home.mkdir(mode=0o700)
    done=subprocess.run(['gpgv','--homedir',str(home),'--status-fd','1','--keyring',str(out/'keyring.gpg'),str(out/'upstream.patch.gz.asc'),str(out/'upstream.patch.gz')],capture_output=True,text=True)
    status=done.stdout+done.stderr;(out/'upstream-signature.log').write_text(status);strict_status(done.returncode,status,spec['fingerprint'])
    source=out/lock['source_directory'];series=[line.strip()for line in(source/'debian/patches/series').read_text().splitlines()if line.strip()and not line.startswith('#')]
    require(series==lock['expected_debian_patches'],'Debian base patch set differs')
    for name in series:subprocess.run(['patch','--batch','--forward','--fuzz=0','-p1','-i',str(source/'debian/patches'/name)],cwd=source,check=True,capture_output=True)
    target=source/'progs/infocmp.c';require(not target.is_symlink()and digest(target.read_bytes())==lock['infocmp_c_before_sha256'],'Original infocmp source differs')
    minimal=out/'infocmp-functional.patch'
    minimal.write_bytes(base64.b64decode((HERE/'infocmp-functional.patch.b64').read_text().strip(),validate=True))
    require(digest(minimal.read_bytes())==lock['functional_patch_sha256'],'Minimal official functional hunk changed')
    subprocess.run(['patch','--batch','--forward','--fuzz=0','-p1','-i',str(minimal)],cwd=source,check=True,capture_output=True)
    require(digest(target.read_bytes())==lock['infocmp_c_after_sha256'],'Fixed infocmp source differs')
    record={'lock_sha256':digest((HERE/'source-lock.json').read_bytes()),'lock':lock,'current_upstream_fix_signature_verified':True,'signing_fingerprint':spec['fingerprint'],'signature_status_sha256':digest(status.encode()),'only_security_functional_source_change':'progs/infocmp.c','base_version_and_RCS_retained':True,'infocmp_was_executed':False}
    (out/'source-provenance.json').write_text(json.dumps(record,indent=2)+'\n')

if __name__=='__main__':main(Path(sys.argv[1]).resolve())
