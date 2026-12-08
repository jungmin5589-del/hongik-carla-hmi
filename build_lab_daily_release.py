"""Package the reviewed Dec 8 sources with existing approved delivery assets."""
import argparse,hashlib,json,shutil,subprocess,zipfile
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from lab_final_release import permitted,history_hashes,hashes,digest,plan,DAILY_MOTION
from repo_safety import allowed,check_content

NAME='Hongik-Lab-v18-Anxiety-20261208'
BRANCH='codex/lab-s1-s2-launch-audio-display'

def build(output,bootstrap,bundle):
    if subprocess.check_output(['git','status','--porcelain'],cwd=ROOT).strip():raise RuntimeError('Commit reviewed source first')
    output=Path(output).resolve();bundle=Path(bundle).resolve()
    if output==ROOT or ROOT in output.parents:raise ValueError('Use output outside source checkout')
    release=output/NAME;release.mkdir(parents=True,exist_ok=False)
    payload={};previous={}
    with zipfile.ZipFile(bootstrap) as z:
        names=z.namelist();mp=next(n for n in names if n.count('/')==1 and n.endswith('/manifest.json'))
        prefix=mp.rsplit('/',1)[0]+'/'
        old=json.loads(z.read(mp))
        for item in old['files']:
            name=item['path']
            if not permitted(name):raise ValueError('Unapproved bootstrap path: '+name)
            data=z.read(prefix+'files/'+name)
            if digest(data)!=item['sha256']:raise ValueError('Bootstrap checksum: '+name)
            payload[name]=data;previous[name]=set(item.get('accepted_previous',[]))|hashes(data)
        for name in ('01_CHECK_UPDATE.bat','02_APPLY_UPDATE.bat'):
            (release/name).write_bytes(z.read(prefix+name))
    history=history_hashes(ROOT,include_motion=True)
    history['data-server-py/collector/carla_collector.py']=history.get('live/data-server-py/collector/carla_collector.py',set())
    for name in subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode('utf-8').split('\0'):
        if not name:continue
        dest='live/'+name
        if not permitted(dest,include_motion=True):continue
        if not allowed(name):raise ValueError('Source not approved: '+name)
        data=(ROOT/name).read_bytes();check_content(name,data);payload[dest]=data
    payload['data-server-py/collector/carla_collector.py']=(ROOT/'data-server-py/collector/carla_collector.py').read_bytes()
    payload['03_LAB_GUIDE.html']=(ROOT/'LAB_DAILY_GUIDE.html').read_bytes()
    for name in ('lab_final_release.py','apply_team_update.py','repo_safety.py','restore_s2_calm.py'):
        shutil.copy2(ROOT/name,release/name)
    shutil.copy2(ROOT/'LAB_DAILY_GUIDE.html',release/'00_READ_FIRST.html')
    shutil.copy2(ROOT/'docs/DAILY-CHANGES-20261208-KO.md',release/'00_오늘변경사항.md')
    items=[]
    for name,data in sorted(payload.items()):
        if not permitted(name,include_motion=True):raise ValueError('Unapproved payload: '+name)
        dest=release/'files'/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
        accepted=previous.get(name,set())|history.get(name,set())|hashes(data)
        items.append(dict(path=name,size=len(data),sha256=digest(data),accepted_previous=sorted(accepted)))
    revision=(ROOT/'runtime_version.py').read_text().split('REVISION=')[1].strip().strip('"')
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    manifest=dict(schema='hongik-lab-daily-v1',revision=revision,branch=BRANCH,date='2026-12-08',
        source_commit=commit,requires_existing_bundle=True,motion_default=False,
        reviewed_motion_paths=sorted(DAILY_MOTION),files=items)
    (release/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    # Portable calm rollback snapshot from the reviewed Git commit, no PC paths.
    calm=release/'calm';(calm/'runtime').mkdir(parents=True)
    restore={}
    for name in ('motion_link.py','s2_flat_road.py','runtime_version.py'):
        data=subprocess.check_output(['git','show','87b6935:'+name],cwd=ROOT)
        (calm/'runtime'/name).write_bytes(data)
        restore[name]=dict(backup_sha256=digest(data),allowed_live_sha256=sorted(hashes(data)|hashes((ROOT/name).read_bytes())))
    (calm/'restore_manifest.json').write_text(json.dumps(restore,indent=2),encoding='utf-8')
    bat='@echo off\r\nset "LAB_TARGET=%~1"\r\nif not defined LAB_TARGET set /p "LAB_TARGET=Existing complete CARLA folder: "\r\nset "LAB_TARGET=%LAB_TARGET:\"=%"\r\n"%LAB_TARGET%\\python\\python.exe" -I -B -X utf8 "%~dp0restore_s2_calm.py" --backup "%~dp0calm" --live "%LAB_TARGET%\\live"\r\npause\r\n'
    (release/'03_RESTORE_CALM.bat').write_bytes(bat.encode('ascii'))
    _,pending,conflicts=plan(release,bundle)
    report=dict(source_commit=commit,revision=revision,files=len(items),local_pending=len(pending),conflicts=conflicts)
    if conflicts:raise RuntimeError('Current bundle conflicts: '+str(conflicts))
    archive=output/(NAME+'.zip')
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(release.rglob('*')):
            if p.is_file():z.write(p,NAME+'/'+p.relative_to(release).as_posix())
    with zipfile.ZipFile(archive) as z:
        if z.testzip():raise RuntimeError('ZIP integrity check failed')
    report.update(file=str(archive),bytes=archive.stat().st_size,sha256=digest(archive.read_bytes()),md5=hashlib.md5(archive.read_bytes()).hexdigest())
    (output/'RELEASE-CHECKSUMS.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--bootstrap',type=Path,required=True);p.add_argument('--bundle',type=Path,required=True)
    a=p.parse_args();print(json.dumps(build(a.output,a.bootstrap,a.bundle),indent=2))
