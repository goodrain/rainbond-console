"""Prepare only authenticated public ACL/GNUtar source; does not compile or run it."""
from pathlib import Path
import base64,hashlib,io,json,os,re,stat,subprocess,sys,tarfile
HERE=Path(__file__).resolve().parent

def require(ok,message):
 if not ok:raise RuntimeError(message)
def sha(body):return hashlib.sha256(body).hexdigest()
def strict(code,text,fp):
 rows=[line.split()for line in text.splitlines()if line.startswith('[GNUPG:] ')]
 bad={'EXPKEYSIG','REVKEYSIG','BADSIG','ERRSIG','KEYEXPIRED','SIGEXPIRED','KEYREVOKED','NO_PUBKEY'}
 require(code==0 and any(r[1]=='GOODSIG'for r in rows if len(r)>1)and any(len(r)>3 and r[1]=='VALIDSIG'and r[2]==fp and r[-1]==fp for r in rows)and not any(r[1]in bad for r in rows if len(r)>1),'Official ACL current signature failed')
def extract(body,out):
 with tarfile.open(fileobj=io.BytesIO(body),mode='r:*')as arc:
  require(all(not Path(m.name).is_absolute()and'..'not in Path(m.name).parts for m in arc),'Unsafe source archive path')
  arc.extractall(out,filter='data')
def source_inventory(out,lock):
 rows={}
 for rootname in [lock['acl_directory'],lock['tar_directory'],lock['coreutils_directory']]:
  root=out/rootname
  for path in sorted(root.rglob('*')):
   key=str(path.relative_to(out));mode=path.lstat().st_mode
   if stat.S_ISLNK(mode):
    require(path.resolve().is_relative_to(root.resolve()),'Source link escapes root');rows[key]={'kind':'symlink','target':os.readlink(path),'mode':stat.S_IMODE(mode)}
   elif stat.S_ISREG(mode):rows[key]={'kind':'file','sha256':sha(path.read_bytes()),'mode':stat.S_IMODE(mode)}
   else:require(stat.S_ISDIR(mode),'Unexpected source file type')
 return rows
def verify_prepared(out):
 lock=json.loads((HERE/'source-lock.json').read_text());value=json.loads((out/'source-provenance.json').read_text())
 require(value['lock']==lock and value['lock_sha256']==sha((HERE/'source-lock.json').read_bytes())and value['ACL_current_signature_verified']is True,'Prepared source identity changed')
 require(value['source_files']==source_inventory(out,lock),'Prepared source files changed')
def patch_bytes(name):
 return base64.b64decode((HERE/(name+'.b64')).read_text().strip(),validate=True)
def prepare(cache,out):
 lock=json.loads((HERE/'source-lock.json').read_text());require(not out.exists(),'Use a fresh source workspace')
 data={}
 for entry in lock['inputs']:
  body=(cache/entry['name']).read_bytes();require(len(body)==entry['size']and sha(body)==entry['sha256'],'Public source input changed: '+entry['name']);data[entry['name']]=body
 key=(HERE/'acl-upstream-signing-key.asc').read_bytes();require(sha(key)==lock['acl_key_sha256'],'Maintainer public key changed')
 patch=patch_bytes('tar135-acl-pinned-fd-conditional.patch');require(sha(patch)==lock['tar_patch_sha256'],'Reviewed tar patch changed')
 out.mkdir(parents=True);home=out/'gpgv-home';home.mkdir(mode=0o700)
 patch_directory=out/'reviewed-patches';patch_directory.mkdir()
 for name in ['tar135-acl-pinned-fd-conditional.patch','acl240-existing-procfd-compat.patch','acl240-normal-fd-fchmod-compat.patch','coreutils97-cp-pinned-acl.patch']:
  (patch_directory/name).write_bytes(patch_bytes(name))
 packets=[]
 for armor in re.findall(r'-----BEGIN PGP PUBLIC KEY BLOCK-----.*?-----END PGP PUBLIC KEY BLOCK-----',key.decode(),re.S):
  value=armor.split('\n\n',1)[1].split('-----END PGP PUBLIC KEY BLOCK-----',1)[0];packets.append(base64.b64decode(''.join(x.strip()for x in value.splitlines()if x.strip()and not x.startswith('=')),validate=True))
 require(packets,'Missing public key');(out/'keyring.gpg').write_bytes(b''.join(packets))
 tarname=lock['acl_archive'];signame=lock['acl_signature'];(out/tarname).write_bytes(data[tarname]);(out/signame).write_bytes(data[signame])
 result=subprocess.run(['gpgv','--homedir',str(home),'--status-fd','1','--keyring',str(out/'keyring.gpg'),str(out/signame),str(out/tarname)],capture_output=True,text=True)
 status=result.stdout+result.stderr;(out/'acl-signature.log').write_text(status);strict(result.returncode,status,lock['acl_signing_fingerprint'])
 extract(data[tarname],out);extract(data[lock['tar_archive']],out);tar=out/lock['tar_directory'];extract(data[lock['tar_debian_archive']],tar)
 series=[s.strip()for s in(tar/'debian/patches/series').read_text().splitlines()if s.strip()and not s.startswith('#')]
 require(series==lock['tar_debian_patches'],'Baseline Debian tar patch set changed')
 for name in series:subprocess.run(['patch','--batch','--forward','--fuzz=0','-p1','-i',str(tar/'debian/patches'/name)],cwd=tar,check=True,capture_output=True)
 for name,row in lock['tar_files'].items():require(sha((tar/name).read_bytes())==row['before_sha256'],'Tar baseline source mismatch: '+name)
 subprocess.run(['patch','--batch','--forward','--fuzz=0','-p1','-i',str(patch_directory/'tar135-acl-pinned-fd-conditional.patch')],cwd=tar,check=True,capture_output=True)
 for name,row in lock['tar_files'].items():require(sha((tar/name).read_bytes())==row['after_sha256'],'Tar fixed source mismatch: '+name)
 acl=out/lock['acl_directory']
 for name,value in lock['acl_compatibility_files'].items():require(sha((acl/name).read_bytes())==value,'Official ACL compatibility source changed: '+name)
 compatibility_patch=patch_directory/'acl240-existing-procfd-compat.patch';require(sha(compatibility_patch.read_bytes())==lock['acl_fd_compat_patch_sha256'],'ACL old-kernel compatibility policy changed')
 subprocess.run(['patch','--batch','--forward','--fuzz=0','-p1','-i',str(compatibility_patch)],cwd=acl,check=True,capture_output=True)
 for name,row in lock['acl_fd_compat_files'].items():require(sha((acl/name).read_bytes())==row['after_sha256'],'ACL compatibility source output changed: '+name)
 extra_patch=patch_directory/'acl240-normal-fd-fchmod-compat.patch';require(sha(extra_patch.read_bytes())==lock['acl_normal_fd_fchmod_patch_sha256'],'ACL normal-FD policy changed')
 for name,row in lock['acl_normal_fd_fchmod_files'].items():require(sha((acl/name).read_bytes())==row['before_sha256'],'ACL normal-FD source baseline changed')
 subprocess.run(['patch','--batch','--forward','--fuzz=0','-p1','-i',str(extra_patch)],cwd=acl,check=True,capture_output=True)
 for name,row in lock['acl_normal_fd_fchmod_files'].items():require(sha((acl/name).read_bytes())==row['after_sha256'],'ACL normal-FD source output changed')
 extract(data[lock['coreutils_archive']],out);coreutils=out/lock['coreutils_directory'];extract(data[lock['coreutils_debian_archive']],coreutils)
 series=[s.strip()for s in(coreutils/'debian/patches/series').read_text().splitlines()if s.strip()and not s.startswith('#')]
 require(series==lock['coreutils_debian_patches'],'Baseline Debian coreutils patch set changed')
 for name in series:subprocess.run(['patch','--batch','--forward','--fuzz=0','-p1','-i',str(coreutils/'debian/patches'/name)],cwd=coreutils,check=True,capture_output=True)
 cp_patch=patch_directory/'coreutils97-cp-pinned-acl.patch';require(sha(cp_patch.read_bytes())==lock['coreutils_cp_patch_sha256'],'Reviewed cp patch changed')
 for name,row in lock['coreutils_cp_files'].items():require(sha((coreutils/name).read_bytes())==row['before_sha256'],'Original cp source changed')
 subprocess.run(['patch','--batch','--forward','--fuzz=0','-p1','-i',str(cp_patch)],cwd=coreutils,check=True,capture_output=True)
 for name,row in lock['coreutils_cp_files'].items():require(sha((coreutils/name).read_bytes())==row['after_sha256'],'Fixed cp source changed')
 value={'schema':1,'source_files':source_inventory(out,lock),'lock_sha256':sha((HERE/'source-lock.json').read_bytes()),'lock':lock,'ACL_current_signature_verified':True,'tar_base_chain':'Exact archive hashes authenticated previously by retained signed Trixie Sources; original Debian patch series retained','candidate_built_or_executed':False,'scope':'Reviewed GNUtar/cp ACL paths and library normal-FD compatibility; other consumers require separate source binding','compatibility':'No-FD symlink component paths fail explicitly; existing opened FD paths retained; normal FD empty-path chmod uses fchmod without newer syscall probes'}
 (out/'source-provenance.json').write_text(json.dumps(value,indent=2)+'\n')
if __name__=='__main__':
 if sys.argv[1]=='verify':verify_prepared(Path(sys.argv[2]).resolve())
 else:prepare(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
