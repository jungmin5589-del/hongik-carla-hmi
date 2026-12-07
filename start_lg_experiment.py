"""Open the current experiment UI on the independent lab monitor, motion OFF."""
import json,os,time,urllib.request,urllib.error

def running_state():
    try:
        with urllib.request.urlopen('http://127.0.0.1:8774/state',timeout=8) as response:
            return json.load(response)
    except urllib.error.URLError as exc:
        if isinstance(exc.reason,ConnectionRefusedError) or getattr(exc.reason,'winerror',None)==10061:return None
        raise RuntimeError('실험 앱 상태를 확인하지 못했습니다. 기존 앱을 정상 종료해 주세요.') from exc

def validate_existing(state):
    if state is None:return
    if state.get('kind')!='hongik-native-carla' or (state.get('motion') or {}).get('enabled') is not False:
        raise RuntimeError('기존 모션 연결 앱을 사용자가 정상 종료한 뒤 LG 테스트를 실행해 주세요.')
    if state.get('mode')=='auto' and not (state.get('scenario') or {}).get('completed'):
        raise RuntimeError('진행 중인 회차를 먼저 마쳐 주세요.')

def main():
    from lab_viewer import monitors,preview_layout
    os.environ['HONGIK_LG_PREVIEW']='1'
    position,size,_=preview_layout(monitors())
    state=running_state();validate_existing(state)
    if state is not None:
        from launch_native_carla import stop_native
        # Only an explicitly identified motion-OFF idle app may be restarted.
        stop_native()
        deadline=time.monotonic()+15
        while running_state() is not None:
            if time.monotonic()>deadline:raise RuntimeError('기존 앱 종료를 기다린 뒤 다시 실행해 주세요.')
            time.sleep(.3)
    os.environ['HONGIK_MOTION']='0'
    print('LG preview, physical motion OFF:',position,size,flush=True)
    from start_experiment import main as start
    start(preview=True)

if __name__=='__main__':main()
