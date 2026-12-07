"""Optional 6DOF link: data-server-py collector -> MotionHouse UDP + WebSocket telemetry.

Off unless HONGIK_MOTION=1 (set by launch_lab.py --motion / 55_LAB_START_MOTION.bat).
The motion math, UDP packet and WebSocket server stay in data-server-py; this module
finds it, attaches the current ego and ramps the platform to neutral whenever a
scenario is torn down or fails. Not a substitute for the rig's own neutral/e-stop.
"""
import os,sys
from pathlib import Path
from s1_motion_envelope import S1SurgeEnvelope
from s2_flat_road import S2FlatRoad

ROOT=Path(__file__).resolve().parent

def enabled():return os.environ.get('HONGIK_MOTION')=='1'

def data_server():
    # Inside the copied lab bundle first, then next to it (development layout).
    for folder in (os.environ.get('HONGIK_DATA_SERVER'),ROOT.parent/'data-server-py',ROOT/'data-server-py',ROOT.parent.parent/'data-server-py'):
        if folder and (Path(folder)/'collector'/'carla_collector.py').is_file():return Path(folder).resolve()
    raise RuntimeError('data-server-py not found. Copy it into the lab bundle folder or set HONGIK_DATA_SERVER.')

def motion_profile():
    # data-server-py tuning: A (comfort / roundabout) or B (hydroplaning events).
    profile=os.environ.get('HONGIK_MOTION_PROFILE','A').strip().upper() or 'A'
    if profile not in ('A','B'):raise ValueError('HONGIK_MOTION_PROFILE must be A or B')
    return profile

SPIKE_GUARD_PROFILES=('congestion','night')

def spike_guard_enabled(profile):
    # HONGIK_MOTION_SPIKE_GUARD: auto(기본, 정체·야간 시나리오만) | 1(항상 켬) | 0(항상 끔 = 2026-11-25 이전 동작)
    mode=os.environ.get('HONGIK_MOTION_SPIKE_GUARD','auto').strip().lower() or 'auto'
    if mode in ('0','off','false'):return False
    if mode in ('1','on','true'):return True
    return profile in SPIKE_GUARD_PROFILES

# Per-scenario 6DOF input reduction (2026-11-25 rig feedback on s1 = congestion):
#   fore-aft larger than s2 -> surge 0.6 (s2 normal-driving level), crest/camber wobble at 1:08
#   -> roll halved and smoothed, heave 0.7, sway 0.8. S2 flat-heave override is below.
# Downhill cue (2026-11-25 20:40 rig feedback "내리막 느낌이 안 남"): profile A sends pitch 0, so the
# s1 downhill (x 90->405, up to 6% = 3.4 deg) felt flat. The smoothed road slope beyond 0.5 deg
# x 0.025 becomes a nose-down pitch (peak ~-0.07 of the 0.1 limit). Uphill stays 0 (pitch_up).
PROFILE_SCALES={'congestion':dict(surge=.6,sway=.8,heave=.7,roll=.5,roll_tau=.4,
                                  pitch_down=.025,pitch_up=0.,pitch_deadband=.5,pitch_tau=1.5),
                # First-stage S2 vertical rejection. S2FlatRoad below also removes
                # tilt/Heave offset and smooths horizontal bump impulses.
                'night':dict(heave=0.0)}
PITCH_KEYS=('pitch_down','pitch_up','pitch_deadband','pitch_tau')

def off(name,default='1'):return os.environ.get(name,default).strip().lower() in ('0','off','false')

def profile_scales(profile):
    # HONGIK_MOTION_PROFILE_SCALES=0 turns the reduction off (= behaviour before 2026-11-25 20:00).
    # HONGIK_MOTION_DOWNHILL_PITCH=0 removes only the downhill pitch cue (= behaviour before 20:40).
    if off('HONGIK_MOTION_PROFILE_SCALES'):return None
    scales=PROFILE_SCALES.get(profile)
    if scales and off('HONGIK_MOTION_DOWNHILL_PITCH'):
        scales={k:v for k,v in scales.items() if k not in PITCH_KEYS}
    return dict(scales) if scales else None

def websockets_available():
    try:import websockets  # noqa: F401
    except ImportError:return False
    return True

class MotionLink:
    def __init__(self,run_dir):
        folder=data_server()
        # processing/transforms reads SCENARIO once at import; never inherit a stray shell value.
        os.environ['SCENARIO']=motion_profile()
        os.environ.setdefault('SIXDOF_PRINT_EVERY','25')
        os.environ.setdefault('WS_LOG',str(Path(run_dir)/'ws-session.jsonl'))
        if str(folder) not in sys.path:sys.path.append(str(folder))
        from collector import carla_collector
        from sender import udp_sender,websocket_sender
        self.collector,self.udp,self.ws=carla_collector,udp_sender,websocket_sender
        port=int(os.environ.get('HONGIK_MOTION_WS_PORT','8765'))
        ws=websocket_sender.start_ws_server(port=port)
        self.status=dict(enabled=True,attached=False,profile=None,data_server=str(folder),motion_profile=os.environ['SCENARIO'],
                         udp=f'{udp_sender.UDP_IP}:{udp_sender.UDP_PORT}',websocket=f'ws://127.0.0.1:{port}' if ws else None)
        print('6DOF link: '+str(self.status),flush=True)

    def attach(self,world,ego,profile,drive_clock=None,practice=False):
        self.detach()
        import inspect
        # An older data-server-py copy lacks these parameters; only pass what it accepts.
        params=inspect.signature(self.collector.run_collector).parameters
        options={}
        if 'spike_guard' in params:options['spike_guard']=spike_guard_enabled(profile)
        if 'scales' in params:options['scales']=profile_scales(profile)
        self.status['s1_surge_envelope'] = dict(enabled=False)
        self.status['s2_flat_road'] = dict(enabled=False)
        if profile == 'congestion' and not practice and drive_clock is not None:
            if 'sample_transform' not in params:
                raise RuntimeError('S1 motion requires the updated collector sample_transform hook')
            envelope = S1SurgeEnvelope(drive_clock)
            options['sample_transform'] = envelope
            self.status['s1_surge_envelope'] = envelope.status
        if profile == 'night' and not off('HONGIK_MOTION_PROFILE_SCALES'):
            if 'sample_transform' not in params:
                raise RuntimeError('S2 flat-road motion requires the updated collector sample_transform hook')
            flat_road = S2FlatRoad()
            options['sample_transform'] = flat_road
            self.status['s2_flat_road'] = flat_road.status
        self.collector.run_collector(world,ego,background=True,**options)
        self.status.update(attached=True,profile=profile,spike_guard=options.get('spike_guard',False),
                           motion_scales=options.get('scales'))
        self.ws.publish_event('scenario_event',dict(name='scenario_start',profile=profile,ego_id=ego.id,
                                                    motion_profile=self.status['motion_profile']),source='hongik_native')

    def detach(self):
        if not self.status['attached']:return
        self.collector.detach_collector(neutral=True)
        self.ws.publish_event('scenario_event',dict(name='scenario_end',profile=self.status['profile']),source='hongik_native')
        self.status.update(attached=False,send_failures=self.udp.send_fail_count)

    def close(self):
        self.detach();self.collector.stop_collector();self.status['websocket']=None
