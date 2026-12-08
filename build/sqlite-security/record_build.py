from pathlib import Path
import ctypes,hashlib,json,os,platform,subprocess,sys
prefix=Path(sys.argv[1]);build=Path(sys.argv[2]);identity=Path(sys.argv[3]);record=json.loads(identity.read_text())
libs=[p for p in (prefix/'lib').glob('libsqlite3*') if p.is_file() and not p.is_symlink() and ('.so' in p.name or p.suffix=='.dylib')]
if len(libs)!=1:raise SystemExit('Ambiguous SQLite shared library')
lib=libs[0];api=ctypes.CDLL(str(lib));api.sqlite3_libversion.restype=ctypes.c_char_p;api.sqlite3_sourceid.restype=ctypes.c_char_p;api.sqlite3_compileoption_get.restype=ctypes.c_char_p
version=api.sqlite3_libversion().decode();source=api.sqlite3_sourceid().decode()
if version!='3.54.1' or source!=record['source_id']:raise SystemExit('Unexpected built SQLite code identity')
options=[]
for i in range(1000):
 value=api.sqlite3_compileoption_get(i)
 if value is None:break
 options.append(value.decode())
cli=prefix/'bin/sqlite3';environment=dict(__import__('os').environ);environment['LD_LIBRARY_PATH']=str(prefix/'lib');environment['DYLD_LIBRARY_PATH']=str(prefix/'lib')
cli_version=subprocess.check_output([str(cli),'--version'],env=environment,text=True).strip()
if not cli_version.startswith('3.54.1 '+record['source_id']):raise SystemExit('CLI and shared library identities differ')
record['build']={'os':platform.system(),'architecture':platform.machine(),'compiler':subprocess.check_output(['cc','--version'],text=True).splitlines()[0],'actual_version':version,'actual_source_id':source,'actual_compile_options':options,'generated_sqlite3_c_sha256':hashlib.sha256((build/'sqlite3.c').read_bytes()).hexdigest(),'library_filename':lib.name,'shared_library_sha256':hashlib.sha256(lib.read_bytes()).hexdigest(),'cli_sha256':hashlib.sha256(cli.read_bytes()).hexdigest(),'cli_version':cli_version,'shared_library_size':lib.stat().st_size,'cli_size':cli.stat().st_size,'source_was_not_patched':True,'parser_generated_with_update_limit':True}
files={}
for path in sorted(prefix.rglob('*')):
 rel=str(path.relative_to(prefix))
 if rel=='share/rainbond-sqlite/source-identity.json':continue
 if path.is_symlink():
  if not path.resolve().is_relative_to(prefix.resolve()):raise SystemExit('Payload symlink escapes prefix')
  files[rel]={'symlink':os.readlink(path)}
 elif path.is_file():files[rel]={'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'size':path.stat().st_size,'mode':path.stat().st_mode&0o777}
record['build']['payload_files']=files
out=prefix/'share/rainbond-sqlite';out.mkdir(parents=True,exist_ok=True);(out/'source-identity.json').write_text(json.dumps(record,indent=2)+'\n')
