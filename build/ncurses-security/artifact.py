"""Record/install only the patched infocmp; retain honest ncurses metadata and libraries."""
from pathlib import Path
import hashlib,json,os,platform,re,shutil,subprocess,sys
HERE=Path(__file__).resolve().parent

def require(value,message):
    if not value:raise RuntimeError(message)

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def run(argv):return subprocess.check_output(argv,text=True)

def architecture():
    value=run(['dpkg','--print-architecture']).strip();require(value in('amd64','arm64'),'Unsupported infocmp target');return value

def header(path,arch):
    require(path.is_file()and not path.is_symlink(),'Expected actual infocmp ELF file')
    body=path.read_bytes();require(len(body)>=20 and body[:6]==b'\x7fELF\x02\x01'and int.from_bytes(body[18:20],'little')=={'amd64':62,'arm64':183}[arch],'Wrong infocmp ELF architecture')

def elf(path,arch):
    header(path,arch);dynamic=run(['readelf','-d','--wide',str(path)])
    require(not re.search(r'\((?:RPATH|RUNPATH)\)',dynamic),'Unreviewed infocmp loader search path')
    return {'sha256':sha(path),'size':path.stat().st_size,'architecture':arch,'needed':sorted(re.findall(r'\(NEEDED\).*\[([^]]+)\]',dynamic))}

def metadata(lock):
    version=run(['dpkg-query','-W','-f=${Version}','ncurses-bin']).strip();require(version==lock['source_version'],'Original ncurses-bin version changed')
    names=run(['dpkg-query','-L','ncurses-bin']).splitlines();require('/usr/bin/infocmp'in names,'Original infocmp package path missing')
    return {'version':version,'paths':names,'status_sha256':sha(Path('/var/lib/dpkg/status'))}

def state(path):
    data=path.stat();return {'path':str(path),'resolved_path':str(path.resolve()),'sha256':sha(path),'size':data.st_size,'mode':data.st_mode&0o7777,'uid':data.st_uid,'gid':data.st_gid}

def source_identity(source,lock):
    require(source['lock_sha256']==sha(HERE/'source-lock.json')and source['lock']==lock and source['current_upstream_fix_signature_verified']is True
        and source['signing_fingerprint']==lock['upstream_patch']['fingerprint']and source['only_security_functional_source_change']=='progs/infocmp.c'
        and source['base_version_and_RCS_retained']is True,'Infocmp fixed source provenance changed')

def record(payload,identity):
    lock=json.loads((HERE/'source-lock.json').read_text());source=json.loads(identity.read_text());source_identity(source,lock);arch=architecture();before=Path('/usr/bin/infocmp').resolve();old=state(before)
    require((old['mode'],old['uid'],old['gid'])==(0o755,0,0),'Original infocmp permissions/owner changed')
    packages=metadata(lock);old_elf,new_elf=elf(before,arch),elf(payload/'infocmp',arch)
    require(old_elf['needed']and old_elf['needed']==new_elf['needed'],'Infocmp runtime dependency set changed')
    require(new_elf['sha256']!=old_elf['sha256'],'Fixed infocmp unexpectedly equals unpatched binary')
    value={'schema':1,'CVE':lock['CVE'],'architecture':arch,'source':source,'original':old,'original_ELF':old_elf,'fixed_ELF':new_elf,'original_package':packages,
        'compiler':run(['cc','--version']).splitlines()[0],'dpkg_buildflags':(payload/'dpkg-buildflags.txt').read_text(),'config_sha256':sha(payload/'ncurses_cfg.h'),'infocmp_main_executed':False,'shared_libraries_or_terminfo_replaced':False}
    (payload/'build-record.json').write_text(json.dumps(value,indent=2)+'\n')

def install(payload):
    require(platform.system()=='Linux','Target Linux image only')
    lock=json.loads((HERE/'source-lock.json').read_text());value=json.loads((payload/'build-record.json').read_text());source_identity(value['source'],lock);arch=architecture()
    require(value['schema']==1 and value['CVE']=='CVE-2025-69720'and value['architecture']==arch,'Wrong infocmp build subject')
    before_packages=metadata(lock);primary=Path('/usr/bin/infocmp');target=primary.resolve();old=state(target)
    require(old==value['original']and (old['mode'],old['uid'],old['gid'])==(0o755,0,0),'Original infocmp code/path/mode/owner changed')
    aliases=[]
    for path in [Path(p)for p in before_packages['paths']if Path(p).name=='infocmp']+[Path('/bin/infocmp'),Path('/usr/local/bin/infocmp')]:
        if not path.exists():continue
        require(path.is_file()and path.resolve()==target,'Unregistered/shadowing infocmp copy')
        aliases.append({'path':str(path),'symlink':os.readlink(path)if path.is_symlink()else None})
    require(aliases,'No actual infocmp path')
    fixed=payload/'infocmp';header(fixed,arch);expected=value['fixed_ELF']
    require(sha(fixed)==expected['sha256']and fixed.stat().st_size==expected['size']and fixed.stat().st_mode&0o7777==0o755 and expected['architecture']==arch
        and expected['needed']==value['original_ELF']['needed'],'Fixed infocmp artifact changed')
    # One binary only. Keep all ncurses/tinfo libraries, data, other commands and dpkg records untouched.
    shutil.copyfile(fixed,target);os.chown(target,old['uid'],old['gid']);target.chmod(old['mode'])
    require(sha(target)==expected['sha256']and(state(target)['mode'],state(target)['uid'],state(target)['gid'])==(old['mode'],old['uid'],old['gid']),'Installed infocmp bytes/mode/owner changed')
    for alias in aliases:
        path=Path(alias['path']);require(path.resolve()==target and sha(path)==expected['sha256']and(os.readlink(path)if path.is_symlink()else None)==alias['symlink'],'Infocmp alias changed')
    linkage=run(['ldd','-r',str(target)])
    require('not found'not in linkage and'undefined symbol'not in linkage,'Native infocmp dynamic linkage unresolved')
    require(metadata(lock)==before_packages,'Original ncurses dpkg metadata changed')
    out=Path('/usr/local/share/rainbond-ncurses');out.mkdir(parents=True,exist_ok=True)
    result={'build':value,'repaired_file':{'before':old,'after':state(target)},'package_paths':aliases,'native_ldd_r':linkage,'dpkg_metadata_retained':before_packages,
        'shared_libraries_or_terminfo_replaced':False,'infocmp_main_executed':False,'normal_infocmp_functional_samples_pending':True,'scope':'Exact CVE-2025-69720 infocmp-only official source fix; raw ncurses package findings retained; exact image and normal native functional checks required'}
    temporary=out/'actual-code-provenance.tmp';temporary.write_text(json.dumps(result,indent=2)+'\n');temporary.replace(out/'actual-code-provenance.json')

if __name__=='__main__':
    if sys.argv[1]=='record':record(Path(sys.argv[2]),Path(sys.argv[3]))
    elif sys.argv[1]=='install':install(Path(sys.argv[2]))
    else:raise SystemExit('Expected record/install')
