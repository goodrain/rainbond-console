"""Static native build output record; never loads the new library or runs tar."""
from pathlib import Path
import hashlib,json,os,re,subprocess,sys

def require(ok,message):
 if not ok:raise RuntimeError(message)
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def run(args):return subprocess.check_output(args,text=True)
def record(out):
 lock=json.loads((Path(__file__).resolve().parent/'source-lock.json').read_text())
 arch=run(['dpkg','--print-architecture']).strip();require(arch in('amd64','arm64'),'Unsupported build architecture')
 rows={};actual=[]
 for path in sorted(out.rglob('*')):
  if path.is_symlink():
   require(path.resolve().is_relative_to((out/'libacl').resolve()),'Library alias escapes payload');rows[str(path.relative_to(out))]={'link':os.readlink(path)};continue
  if not path.is_file():continue
  data=path.read_bytes();row={'sha256':digest(path),'size':len(data),'mode':path.stat().st_mode&0o7777}
  if data.startswith(b'\x7fELF'):
   require(data[:6]==b'\x7fELF\x02\x01'and int.from_bytes(data[18:20],'little')=={'amd64':62,'arm64':183}[arch],'Wrong ELF machine')
   dynamic=run(['readelf','-d','--wide',str(path)]);require(not re.search(r'\((?:RPATH|RUNPATH)\)',dynamic),'Unreviewed ELF search path')
   row['needed']=sorted(re.findall(r'\(NEEDED\).*\[([^]]+)\]',dynamic));row['symbol_versions']=run(['readelf','--version-info','--wide',str(path)])
   require('GLIBC_PRIVATE'not in row['symbol_versions'],'Unexpected private libc ABI')
   for major,minor in re.findall(r'GLIBC_(\d+)\.(\d+)',row['symbol_versions']):require((int(major),int(minor))<=(2,41),'Newer libc ABI requirement')
   if path.parent.name=='libacl':
    require(re.findall(r'\(SONAME\).*\[([^]]+)\]',dynamic)==['libacl.so.1'],'Logical libacl SONAME changed')
    require('libattr.so.1'not in row['needed'],'Unexpected new libattr runtime dependency')
    row['dynamic_symbols']=run(['readelf','--dyn-syms','--wide',str(path)])
    for name in ['acl_get_file_at','acl_set_file_at','acl_extended_file_at','acl_delete_def_file_at']:
     require(name+'@@ACL_1.3'in row['dynamic_symbols'],'Missing fixed additive ACL interface')
    for name,node in lock['baseline_acl_export_versions'].items():require(name+'@@'+node in row['dynamic_symbols'],'Lost original ACL symbol/version: '+name)
    actual.append(str(path.relative_to(out)))
   else:
    require('libacl.so.1'in row['needed'],'GNUtar lost ACL dynamic linkage')
    symbols=run(['readelf','--dyn-syms','--wide',str(path)])
    if path.name=='tar':
     for name in ['acl_get_file_at','acl_set_file_at','acl_delete_def_file_at']:require(name+'@ACL_1.3'in symbols,'GNUtar does not use reviewed new ACL interface')
    elif path.name=='cp':
     require(row['needed']==lock['cp_reference_needed_by_arch'][arch],'cp runtime dependency set differs from pinned donor reference; inspect before adoption')
     for name in ['acl_set_file','acl_set_fd']:require(name+'@ACL_1.0'in symbols,'cp ACL mode update interface unexpectedly absent')
    else:raise RuntimeError('Unexpected ELF output outside libacl/tar/cp scope')
    row['dynamic_symbols']=symbols
  rows[str(path.relative_to(out))]=row
 require(len(actual)==1 and 'tar'in rows and 'cp'in rows,'Incomplete library/CLI output')
 for config, required in [('tar-config.h', ['HAVE_POSIX_ACLS', 'USE_ACL', 'HAVE_ACL_LIBACL_H']), ('cp-config.h', ['USE_ACL', 'USE_XATTR', 'HAVE_ACL_SET_FD'])]:
  config_text=(out/config).read_text()
  for macro in required:
   pattern=r'^#define '+macro+(r'(?:[ \t]+1|[ \t]+/\*\*/|[ \t]*)[ \t]*$' if macro=='HAVE_POSIX_ACLS' else r' 1$')
   require(re.search(pattern,config_text,re.M),'Recorded ACL feature configuration missing: '+macro)
 value={'schema':1,'architecture':arch,'files':rows,'actual_libacl_files':actual,'compiler':run(['cc','--version']).splitlines()[0],'scope':'Conditionally reviewed tar/cp ACL paths and normal-FD library compatibility; final full consumer scope remains required','candidate_main_or_library_executed_by_recorder':False,'native_functional_validation_pending':True,'runtime_installation_pending_full_physical_scope':True,'dpkg_versions_rewritten':False}
 (out/'static-build-record.json').write_text(json.dumps(value,indent=2)+'\n')
if __name__=='__main__':record(Path(sys.argv[1]).resolve())
