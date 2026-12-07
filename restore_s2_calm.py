"""Restore the verified calm snapshot; no launch, process termination or UDP."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
import urllib.error
import urllib.request

FILES=('motion_link.py','s2_flat_road.py','runtime_version.py')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def restore_snapshot(backup,live,apply=False):
    backup,live=Path(backup).resolve(),Path(live).resolve()
    manifest=json.loads((backup/'restore_manifest.json').read_text(encoding='utf-8'))
    if set(manifest)!=set(FILES):raise ValueError('Unexpected restore file list')
    # Validate EVERY file before the first copy; never overwrite a future update.
    for name in FILES:
        item=manifest[name];source=backup/'runtime'/name;target=live/name
        if source.is_symlink() or target.is_symlink():raise ValueError('Symlink not allowed')
        if digest(source)!=item['backup_sha256']:raise ValueError('Backup changed: '+name)
        if digest(target) not in item['allowed_live_sha256']:raise ValueError('Newer/different live file: '+name)
    if apply:
        for name in FILES:
            shutil.copy2(backup/'runtime'/name,live/name)
        for name in FILES:
            if digest(live/name)!=manifest[name]['backup_sha256']:raise RuntimeError('Copy verification failed: '+name)
    return list(FILES)

def ensure_app_closed():
    try:
        with urllib.request.urlopen('http://127.0.0.1:8774/state',timeout=2):pass
    except urllib.error.URLError as exc:
        reason=exc.reason
        if isinstance(reason,ConnectionRefusedError) or getattr(reason,'winerror',None)==10061:return
        raise RuntimeError('앱 종료 여부를 확인하지 못했습니다. 실험 앱을 닫고 다시 실행하세요.') from exc
    raise RuntimeError('실험 앱이 아직 켜져 있습니다. 회차를 마치고 실험 앱 창을 닫은 뒤 다시 눌러 주세요. MHServicer는 그대로 두셔도 됩니다.')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--backup',type=Path,required=True)
    parser.add_argument('--live',type=Path,required=True);parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    try:
        if not args.check:ensure_app_closed()
        names=restore_snapshot(args.backup,args.live,apply=not args.check)
        print(('검증 완료: ' if args.check else '잔잔한 anxiety7 버전 복원 완료: ')+', '.join(names))
        if not args.check:print('기존 실험 실행 버튼으로 다시 시작하세요. 실제 플랫폼은 사용자가 직접 확인합니다.')
    except Exception as exc:
        print('복원 중단: '+str(exc));return 1
    return 0

if __name__=='__main__':raise SystemExit(main())
