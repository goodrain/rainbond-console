"""Record/repair only the fixed libmount, nsenter and unshare code, with honest dpkg metadata."""
from pathlib import Path
import ctypes,hashlib,json,os,platform,re,shutil,struct,subprocess,sys
SOURCE_SHA='e596083744e746be7d2823b62b43f4418dd7bf56303b4dc09e6fe8112fe3d7ed'
FINGERPRINT='B0C64D14301CC6EFAEDF60E4E4B71D5EEC39C284'

REVIEWED_SOURCE_PATCH = {'name': 'util-linux2416-openat2-include-fix.patch',
 'sha256': 'eeadb20d0e97bfd2b06c24c1d1a50becaf162115dfc26ff0f8507d98b14a5d59',
 'upstream_commits': ['79c2881c27a0b40889cd5433d9f125689826d1d2', 'ba905a1874959c70fd706aa7d49df61076864e0a'],
 'files': {'libmount/src/hook_idmap.c': {'before_sha256': 'f6fc59c0ffa7e4d1a9adfc2b0811e64e9c146dc7f625297031fa9666523ab374',
                                         'after_sha256': 'e196a9475e087cb03c5fc67348e6bcd4b67ebe5b88ac2f08ca8b031ee62d92cd'},
           'include/fileutils.h': {'before_sha256': '20644b9d5b5b10ba27ed83470f4ad8694e4120b4701dd9a3455c79ae703d8855',
                                   'after_sha256': 'f76cb2a5483a7e3727f817034abb53bd5a575964ed5beb4c87aee5102d2ef7ca'},
           'lib/fileutils.c': {'before_sha256': 'cbb76a907978a60635809645484aa252328dac0f9bfebe2f0a17c476be4c6e66',
                               'after_sha256': '089d04efb3818a54d0484cae66854d61e9d4555b95a437f3ecdea6367898142c'}}}


def require(condition,message):
    if not condition:raise RuntimeError(message)


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv):return subprocess.check_output(argv,text=True)


def elf(path,architecture):
    body=path.read_bytes();require(body[:6]==b'\x7fELF\x02\x01'and int.from_bytes(body[18:20],'little')=={'amd64':62,'arm64':183}[architecture],'Wrong ELF target')
    dynamic=run(['readelf','-d','--wide',str(path)])
    needed=re.findall(r'\(NEEDED\).*\[([^]]+)\]',dynamic)
    sonames=re.findall(r'\(SONAME\).*\[([^]]+)\]',dynamic)
    require(not re.search(r'\((?:RPATH|RUNPATH)\)',dynamic),'Unexpected runtime search path')
    symbols=[]
    for line in run(['readelf','--dyn-syms','--wide',str(path)]).splitlines():
        parts=line.split()
        if len(parts)>=8 and parts[0].rstrip(':').isdigit()and parts[4]in ('GLOBAL','WEAK'):
            symbols.append({'symbol':parts[7].replace('@@','@'),'defined':parts[6]!='UND','weak':parts[4]=='WEAK'})
    return {'sha256':sha(path),'size':len(body),'architecture':architecture,'needed':needed,'soname':sonames,'symbols':symbols}


def library_metadata(path):
    library=ctypes.CDLL(str(path));version=ctypes.c_char_p()
    library.mnt_get_library_version.argtypes=[ctypes.POINTER(ctypes.c_char_p)]
    library.mnt_get_library_version.restype=ctypes.c_int
    library.mnt_get_library_version(ctypes.byref(version))
    features=ctypes.POINTER(ctypes.c_char_p)()
    library.mnt_get_library_features.argtypes=[ctypes.POINTER(ctypes.POINTER(ctypes.c_char_p))]
    library.mnt_get_library_features.restype=ctypes.c_int
    count=library.mnt_get_library_features(ctypes.byref(features))
    require(0<=count<100,'Invalid libmount feature count')
    return {'version':version.value.decode(),'features':[features[i].decode()for i in range(count)]}


def baseline_rows(baseline,architecture):
    rows=[r for r in baseline['components']if r['architecture']==architecture]
    require(len(rows)==5,'Expected library, namespace tools and unchanged mount tools')
    return {Path(row['path']).name:row for row in rows}


def check_source(identity):
    require(identity['version']=='2.41.6'and identity['archive_sha256']==SOURCE_SHA and identity['authenticated_signing_fingerprint']==FINGERPRINT and identity['source_was_patched']is True and identity.get('reviewed_source_patches')==[REVIEWED_SOURCE_PATCH],'Unexpected fixed source identity')


def record(payload,identity_file,baseline_file):
    architecture=run(['dpkg','--print-architecture']).strip();baseline=json.loads(baseline_file.read_text());rows=baseline_rows(baseline,architecture)
    identity=json.loads(identity_file.read_text());check_source(identity)
    library=payload/'libmount.so.1.1.0';oldlib=Path('/')/rows['libmount.so.1.1.0']['path']
    require(sha(oldlib)==rows['libmount.so.1.1.0']['sha256'],'Build reference libmount differs from authenticated Debian package')
    before,after=elf(oldlib,architecture),elf(library,architecture)
    require(after['soname']==before['soname']==['libmount.so.1'],'libmount SONAME changed')
    oldexports={s['symbol']for s in before['symbols']if s['defined']}
    newexports={s['symbol']for s in after['symbols']if s['defined']}
    require(oldexports<=newexports,'Old versioned libmount exports removed')
    oldfeatures,newfeatures=library_metadata(oldlib),library_metadata(library)
    require(newfeatures['version']=='2.41.6'and set(oldfeatures['features'])<=set(newfeatures['features']),'libmount version/features regressed')
    artifacts={}
    for name in ['libmount.so.1.1.0','nsenter','unshare']:
        path=payload/name;info=elf(path,architecture)
        old=Path('/')/rows[name]['path']
        if old.exists():
            require(sha(old)==rows[name]['sha256'],'Build reference utility differs from authenticated Debian package')
            oldinfo=elf(old,architecture)
            require(set(info['needed'])==set(oldinfo['needed']),'Selected component changed runtime library dependencies')
        require(info['sha256']!=rows[name]['sha256'],'Fixed artifact unexpectedly equals vulnerable baseline')
        artifacts[name]=info
    # Resolve strong undefined symbols against the actual unchanged runtime libraries,
    # using static readelf only; never execute mount/nsenter/unshare or an ELF loader.
    triplet=(payload/'multiarch.txt').read_text().strip();dependencies={};queue=[n for a in artifacts.values()for n in a['needed']]
    while queue:
        name=queue.pop()
        if name in dependencies:continue
        matches=[Path(directory)/name for directory in ['/usr/lib/'+triplet,'/lib/'+triplet,'/usr/lib','/lib']if(Path(directory)/name).is_file()]
        require(matches,'Missing runtime dependency '+name);path=matches[0].resolve();info=elf(path,architecture);dependencies[name]={'path':str(path),**info};queue+=info['needed']
    exports={s['symbol']for d in dependencies.values()for s in d['symbols']if s['defined']}
    for artifact in artifacts.values():
        require(all(s['defined']or s['weak']or s['symbol']in exports for s in artifact['symbols']),'Strong runtime symbol/version is unresolved against unchanged libraries')
    result={'source':identity,'architecture':architecture,'artifacts':artifacts,'unchanged_runtime_dependencies':dependencies,'libmount_before':oldfeatures,'libmount_after':newfeatures,'old_versioned_exports_preserved':len(oldexports),'baseline_sha256':sha(baseline_file),'compiler':run(['cc','--version']).splitlines()[0],'dpkg_buildflags':(payload/'dpkg-buildflags.txt').read_text(),'dpkg_buildflags_sha256':sha(payload/'dpkg-buildflags.txt'),'config_h_sha256':sha(payload/'config.h'),'mount_or_namespace_command_executed':False}
    (payload/'build-record.json').write_text(json.dumps(result,indent=2)+'\n')


def package_inventory():
    data={}
    for package in ['libmount1','util-linux','mount']:
        names=run(['dpkg-query','-L',package]).splitlines();require(names,'Empty package inventory')
        version=run(['dpkg-query','-W','-f=${Version}',package]);require(version=='2.41.5-0+deb13u1','Unexpected original package version')
        data[package]={'version':version,'paths':names}
    return data


def install(payload,baseline_file):
    architecture=run(['dpkg','--print-architecture']).strip();baseline=json.loads(baseline_file.read_text());rows=baseline_rows(baseline,architecture)
    manifest=json.loads((payload/'build-record.json').read_text());check_source(manifest['source'])
    require(manifest['architecture']==architecture and manifest['baseline_sha256']==sha(baseline_file),'Wrong build/baseline identity')
    before_packages=package_inventory();plans=[];unchanged=[]
    expected_library=(Path('/')/rows['libmount.so.1.1.0']['path']).resolve()
    aliases=[]
    for name in before_packages['libmount1']['paths']:
        path=Path(name)
        if not path.name.startswith('libmount.so.'):continue
        require(path.is_file()and path.resolve()==expected_library,'Package library alias resolves to unexpected code')
        aliases.append({'path':str(path),'resolved_path':str(path.resolve()),'symlink':os.readlink(path)if path.is_symlink()else None})
    require(aliases,'No package-owned library path was inventoried')
    for name in ['libmount.so.1.1.0','nsenter','unshare','mount','umount']:
        path=Path('/')/rows[name]['path'];require(path.is_file()and sha(path)==rows[name]['sha256'],'Original component differs from authenticated Debian baseline')
        real=path.resolve();owner='libmount1'if name.startswith('libmount')else('mount'if name in ['mount','umount']else'util-linux')
        require(any(Path(p).resolve()==real for p in before_packages[owner]['paths']),'Component is not in expected package inventory')
        initial=real.stat()
        require(initial.st_mode&0o7777==int(rows[name]['archive_mode'],8)and initial.st_uid==rows[name]['uid']and initial.st_gid==rows[name]['gid'],'Original component mode/owner differs from authenticated Debian baseline: '+name)
        state={'path':str(path),'resolved_path':str(real),'before_sha256':sha(real),'mode':initial.st_mode&0o7777,'uid':initial.st_uid,'gid':initial.st_gid,'package_owner':owner}
        if name in ['mount','umount']:
            unchanged.append(state);continue
        source=payload/name;body=source.read_bytes();info=manifest['artifacts'][name]
        require(info['architecture']==architecture and info['sha256']!=rows[name]['sha256']and sha(source)==info['sha256']and body[:6]==b'\x7fELF\x02\x01'and int.from_bytes(body[18:20],'little')=={'amd64':62,'arm64':183}[architecture],'Payload bytes/architecture differ from real build record')
        require(source.stat().st_size==manifest['artifacts'][name]['size'],'Payload size changed')
        plans.append((source,real,state))
    for source,target,state in plans:
        # Write to the existing real path and preserve its owner and exact mode.
        shutil.copyfile(source,target);os.chown(target,state['uid'],state['gid']);target.chmod(state['mode'])
        require(sha(target)==manifest['artifacts'][source.name]['sha256'],'Installed bytes do not match fixed source artifact')
        require(target.stat().st_mode&0o7777==state['mode']and target.stat().st_uid==state['uid']and target.stat().st_gid==state['gid'],'Installed ownership/mode changed')
        state['after_sha256']=sha(target)
    subprocess.run(['ldconfig'],check=True)
    for alias in aliases:
        path=Path(alias['path']);require(path.is_file()and path.resolve()==expected_library and sha(path)==manifest['artifacts']['libmount.so.1.1.0']['sha256']and (os.readlink(path)if path.is_symlink()else None)==alias['symlink'],'Package library alias/path changed')
    actual=library_metadata(Path('libmount.so.1'))
    require(actual==manifest['libmount_after']and actual['version']=='2.41.6','Actual libmount binding differs from fixed build')
    loaded=sorted({line.split(None,5)[-1].strip()for line in Path('/proc/self/maps').read_text().splitlines()if 'libmount.so.'in line})
    expected=(Path('/')/rows['libmount.so.1.1.0']['path']).resolve()
    require(loaded and all(Path(path).resolve()==expected and sha(Path(path))==manifest['artifacts']['libmount.so.1.1.0']['sha256']for path in loaded),'Actual loaded libmount path/bytes are not fixed code')
    for state in unchanged:
        path=Path(state['resolved_path']);require(sha(path)==state['before_sha256']and path.stat().st_mode&0o7777==state['mode']and path.stat().st_uid==state['uid']and path.stat().st_gid==state['gid'],'Untouched mount/umount code or privileges changed')
    require(before_packages==package_inventory(),'Package metadata/inventory changed during source repair')
    out=Path('/usr/local/share/rainbond-util-linux');out.mkdir(parents=True,exist_ok=True)
    result={'build':manifest,'repaired_files':[state for _,_,state in plans],'unchanged_mount_tools':unchanged,'actual_library':actual,'actual_loaded_library_paths':loaded,'package_library_paths':aliases,'dpkg_inventory_and_versions_retained':before_packages,'mount_or_namespace_command_executed':False,'scope':'Three exact source-fixed components; raw package findings retained; CVE-2026-78409 remains for Root exact-source/image review'}
    temporary=out/'actual-code-provenance.tmp';temporary.write_text(json.dumps(result,indent=2)+'\n');temporary.replace(out/'actual-code-provenance.json')


if __name__=='__main__':
    require(platform.system()=='Linux','Linux target only; never repairs the host during local source review')
    if sys.argv[1]=='record':record(Path(sys.argv[2]),Path(sys.argv[3]),Path(sys.argv[4]))
    elif sys.argv[1]=='install':install(Path(sys.argv[2]),Path(sys.argv[3]))
    else:raise SystemExit('Expected record or install')
