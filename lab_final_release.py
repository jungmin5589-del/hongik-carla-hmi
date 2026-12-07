"""Build/apply a pinned lab update. Unknown lab code blocks all replacement."""
import argparse,hashlib,json,shutil,socket,subprocess,sys,uuid,zipfile
from pathlib import Path,PurePosixPath
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))  # The portable interpreter excludes script directories.
NAME='Hongik-Lab-Final-20261206-v18'
BRANCH='codex/lab-final-20261205'
TOP={'00_START_EXPERIMENT.bat','01_CHECK_SETUP.bat','02_OPEN_RECORDS.bat','03_LAB_GUIDE.html'}
DAILY_MOTION={'live/motion_link.py','live/data-server-py/collector/carla_collector.py','data-server-py/collector/carla_collector.py'}
PROTECTED={'data-server-py','motion_link.py','62_START_MOTION_PROFILE.bat','START_MOTION_PROFILE.bat','settings','lab.local.json'}

def digest(data):return hashlib.sha256(data).hexdigest()
def hashes(data):return {digest(data),digest(data.replace(b'\r\n',b'\n'))}
def permitted(name,include_motion=False):
    if include_motion and name in DAILY_MOTION:return True
    from apply_team_update import approved
    p=PurePosixPath(name)
    return bool(name and '\\' not in name and ':' not in name and not p.is_absolute() and '..' not in p.parts
                and not PROTECTED.intersection(p.parts) and (name in TOP or (len(p.parts)>1 and approved(name))))

def plan(package,target):
    package,target=Path(package).resolve(),Path(target).resolve()
    if package==target or package in target.parents or target in package.parents:raise ValueError('Extract the update outside the installed app')
    if not (target/'live/native_carla.py').is_file() or not (target/'python/python.exe').is_file():raise ValueError('Select the complete existing CARLA bundle, not its live folder')
    manifest=json.loads((package/'manifest.json').read_text('utf-8'))
    if manifest.get('schema') not in ('hongik-lab-final-v1','hongik-lab-daily-v1'):raise ValueError('Unknown final release manifest')
    daily=manifest['schema']=='hongik-lab-daily-v1'
    payload=(package/'files').resolve();seen=set();pending=[];conflicts=[]
    for item in manifest['files']:
        name=item['path'];key=name.casefold()
        if key in seen or not permitted(name,include_motion=daily):raise ValueError('Unapproved/duplicate path: '+name)
        seen.add(key);source=(payload/name).resolve();dest=(target/name).resolve()
        if not source.is_relative_to(payload) or not dest.is_relative_to(target):raise ValueError('Escaped package/target path')
        data=source.read_bytes()
        if digest(data)!=item['sha256']:raise ValueError('Package checksum mismatch: '+name)
        if dest.exists() and not dest.is_file():raise ValueError('Destination is not a file: '+name)
        old=dest.read_bytes() if dest.is_file() else None
        if old is not None and digest(old)==item['sha256']:continue
        # Source files can replace only known delivered versions. A locally
        # modified controller is a conflict, even when its filename is familiar.
        if old is not None and (name.startswith('live/') or name in DAILY_MOTION) and not (hashes(old)&set(item.get('accepted_previous',[]))):conflicts.append(name)
        pending.append((source,dest,name))
    return manifest,pending,conflicts

def apply(package,target,check=False):
    target=Path(target).resolve();manifest,pending,conflicts=plan(package,target)
    result=dict(checked=True,applied=False,revision=manifest['revision'],source_commit=manifest['source_commit'],
                files=len(manifest['files']),changed=len(pending),conflicts=conflicts,
                preserved=['lab.local.json','all settings/','data-server-py/','motion/DLL helpers','participants/records','certificates/pairing','music/models'])
    if manifest['schema']=='hongik-lab-daily-v1':
        result['preserved']=['lab.local.json','all settings/','motion engine/DLL and MH settings','participants/records','certificates/pairing','music/models']
        result['reviewed_motion_files']=sorted(DAILY_MOTION)
    if check or conflicts:return result
    for port in (2016,2026,8774,8765,8766):
        with socket.socket() as probe:
            probe.settimeout(.2)
            if probe.connect_ex(('127.0.0.1',port))==0:raise RuntimeError('Close the driving app normally before updating (port '+str(port)+')')
    backup=target/'update-backups'/('lab-final-'+uuid.uuid4().hex)
    for source,dest,name in pending:
        if dest.is_file():
            saved=backup/name;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dest,saved)
    installed=[]
    try:
        for source,dest,name in pending:
            dest.parent.mkdir(parents=True,exist_ok=True);tmp=dest.with_name(dest.name+'.'+uuid.uuid4().hex+'.installing')
            shutil.copy2(source,tmp);tmp.replace(dest);installed.append((dest,name))
        if any(digest((target/item['path']).read_bytes())!=item['sha256'] for item in manifest['files']):raise RuntimeError('Installed checksum mismatch')
    except Exception:
        for dest,name in reversed(installed):
            old=backup/name
            if old.is_file():shutil.copy2(old,dest)
            else:dest.unlink(missing_ok=True)  # Only files newly created by this transaction.
        raise
    result.update(applied=True,backup=str(backup));backup.mkdir(parents=True,exist_ok=True)
    (backup/'installation.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    (target/'LAB-FINAL-INSTALLED.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result

def history_hashes(root,include_motion=False):
    """Read historical source blobs in one batch; never check out old code."""
    rows=subprocess.check_output(['git','rev-list','--all','--objects'],cwd=root,text=True).splitlines()
    lookup={}
    for row in rows:
        sha,sep,name=row.partition(' ')
        if sep and permitted('live/'+name,include_motion=include_motion):lookup.setdefault(sha,set()).add('live/'+name)
    proc=subprocess.Popen(['git','cat-file','--batch'],cwd=root,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    accepted={}
    try:
        for sha,names in lookup.items():
            proc.stdin.write((sha+'\n').encode());proc.stdin.flush()
            header=proc.stdout.readline().decode().split()
            if len(header)!=3:raise RuntimeError('Unexpected Git blob header')
            data=proc.stdout.read(int(header[2]));proc.stdout.read(1)
            if header[1]=='blob':
                for name in names:accepted.setdefault(name,set()).update(hashes(data))
    finally:
        proc.stdin.close();proc.stdout.close();proc.wait()
    return accepted

def build(output,bundle):
    from repo_safety import allowed,check_content
    from apply_team_update import AUDIO
    from runtime_version import REVISION
    if subprocess.check_output(['git','status','--porcelain'],cwd=ROOT).strip():raise RuntimeError('Commit reviewed source first')
    output,bundle=Path(output).resolve(),Path(bundle).resolve()
    if output==ROOT or ROOT in output.parents:raise ValueError('Release output must be outside the source checkout')
    release=output/NAME;release.mkdir(parents=True,exist_ok=False);payload=release/'files';accepted=history_hashes(ROOT)
    original=bundle/'SOURCE-MANIFEST.json'
    if original.is_file():
        for item in json.loads(original.read_text('utf-8-sig')):
            if permitted(item.get('path','')):accepted.setdefault(item['path'],set()).add(item['sha256'])
    items=[]
    def put(name,data):
        if not permitted(name):raise ValueError('Unapproved final payload: '+name)
        path=payload/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        previous=set(accepted.get(name,set()));previous.update(hashes(data))
        if name.startswith('live/'):
            local=bundle/name
            # Only already-public exact source is trusted; unknown installed lab
            # edits must not become "known" just because this PC has them.
            if local.is_file() and hashes(local.read_bytes())&previous:previous.update(hashes(local.read_bytes()))
        items.append(dict(path=name,size=len(data),sha256=digest(data),accepted_previous=sorted(previous)))
    for name in subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0'):
        if not name or not permitted('live/'+name):continue
        if not allowed(name):raise ValueError('Unapproved Git source')
        data=(ROOT/name).read_bytes();check_content(name,data);put('live/'+name,data)
    for folder in sorted(AUDIO):
        for path in sorted((bundle/'cache'/folder).glob('*')):
            if not path.is_file() or any(s in path.name.lower() for s in ('backup','before','previous','.part')):continue
            name='cache/'+folder+'/'+path.name
            if permitted(name):put(name,path.read_bytes())
    # Non-public static UI files may be redistributed, but no phone credentials.
    for folder in ('mobile','ui_assets'):
        for path in sorted((bundle/'live'/folder).glob('*')):
            name='live/'+folder+'/'+path.name
            if path.is_file() and permitted(name) and not (ROOT/folder/path.name).is_file():put(name,path.read_bytes())
    wrappers={
        '00_START_EXPERIMENT.bat':'@echo off\r\ncall "%~dp0live\\64_START_EXPERIMENT.bat"\r\n',
        '01_CHECK_SETUP.bat':'@echo off\r\ncd /d "%~dp0live"\r\n"..\\python\\python.exe" -X utf8 lab_preflight.py\r\npause\r\n',
        '02_OPEN_RECORDS.bat':'@echo off\r\nstart "" "http://127.0.0.1:8774/admin"\r\n'}
    for name,text in wrappers.items():put(name,text.encode('ascii'))
    put('03_LAB_GUIDE.html',(ROOT/'LAB_FINAL_GUIDE.html').read_bytes())
    for name in ('lab_final_release.py','apply_team_update.py','repo_safety.py'):shutil.copy2(ROOT/name,release/name)
    shutil.copy2(ROOT/'LAB_FINAL_GUIDE.html',release/'00_READ_FIRST.html')
    for filename,flag in [('01_CHECK_UPDATE.bat','--check'),('02_APPLY_UPDATE.bat','')]:
        bat=r'''@echo off
set "HONGIK_FINAL_TARGET=%~1"
if not defined HONGIK_FINAL_TARGET set /p "HONGIK_FINAL_TARGET=Existing complete CARLA folder: "
set "HONGIK_FINAL_TARGET=%HONGIK_FINAL_TARGET:"=%"
if not exist "%HONGIK_FINAL_TARGET%\python\python.exe" (
 echo Select the complete installed CARLA bundle, not the live subfolder.
 pause
 exit /b 1
)
"%HONGIK_FINAL_TARGET%\python\python.exe" -X utf8 "%~dp0lab_final_release.py" --target-bundle "%HONGIK_FINAL_TARGET%" '''+flag+'''
if errorlevel 1 echo STOPPED: preserve lab changes and check the conflict/error list.
pause
'''
        (release/filename).write_bytes(bat.replace('\n','\r\n').encode('ascii'))
    manifest=dict(schema='hongik-lab-final-v1',revision=REVISION,branch=BRANCH,date='2026-12-06',
                  source_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  requires_existing_bundle=True,motion_default=False,files=sorted(items,key=lambda i:i['path']))
    (release/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    check=apply(release,bundle,check=True)
    archive=output/(NAME+'.zip')
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(release.rglob('*')):
            if p.is_file():z.write(p,NAME+'/'+p.relative_to(release).as_posix())
    with zipfile.ZipFile(archive) as z:
        if z.testzip():raise RuntimeError('ZIP integrity check failed')
    result=dict(file=str(archive),bytes=archive.stat().st_size,sha256=digest(archive.read_bytes()),source_commit=manifest['source_commit'],revision=REVISION,files=len(items),local_check=check)
    (output/'RELEASE-CHECKSUMS.json').write_text(json.dumps(result,indent=2),encoding='utf-8');return result

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path);parser.add_argument('--bundle',type=Path)
    parser.add_argument('--target-bundle',type=Path);parser.add_argument('--check',action='store_true');args=parser.parse_args()
    if args.output and args.bundle:result=build(args.output,args.bundle)
    elif args.target_bundle:result=apply(ROOT,args.target_bundle,args.check)
    else:parser.error('Use --output/--bundle to build or --target-bundle [--check] to install')
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if result.get('conflicts'):raise SystemExit(2)
