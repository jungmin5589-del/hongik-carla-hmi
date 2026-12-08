"""Standalone CARLA-rendered passenger trials. Never loads NuRec/WSL models."""
from event_writer import open_events
import argparse
import json
import math
import os
from pathlib import Path
import queue
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import carla
import s1_lead_arrival
import s1_cruise_control
import numpy as np
from PIL import Image
from io import BytesIO

from action_outcome import ActionOutcome
from navigation_adapter import NavigationAdapter, navigation_html, static_asset
from native_carla_route import HighwayRoute, steering, fog_density, curve_speed_limit, map_for_profile, build_profile_route
from native_traffic_view import visible_vehicle_snapshot,navigation_actor_id
from native_alignment import route_atlas, route_index, start_alignment, steering_geometry, tracking_alignment, ego_lane, route_gap
from scenario2 import Scenario2
from voice_bank import narration, audio_path
from pedestrian_yield import CrossingRoute, YieldScenario, YieldActor, OPTIONS as YIELD_OPTIONS, navigation_state as yield_navigation_state
from pedestrian_voice import audio_path as pedestrian_audio_path
from city_voice import audio_path as city_audio_path
from city_scenarios import ContextScenario, ExteriorActor, OPTIONS as CONTEXT_OPTIONS, navigation_state as context_navigation_state, find_shoulder
from midterm_study import StudyMixin, OPTIONS as MIDTERM_OPTIONS, option as study_option, enrich_navigation
from passenger_music import library as music_library, stream as stream_music
from fallen_cargo import CargoScenario, CargoActor, OPTIONS as CARGO_OPTIONS, navigation_state as cargo_navigation_state, left_lane_clear, following_speed
from lab_settings import sun_altitude
from research_store import ResearchStore
from runtime_version import REVISION
from scene_audio_config import horn_duration
from traffic_intro import AMBIENT_TRAFFIC,ONSET_SECONDS,INTRO_GAP,NOVICE_GAP,DROWSY_GAP,blend,following_gap,truck_formation,lead_targets,intro_seconds,intro_gap,cruise_speed
from traffic_intro import fast_positions,passing_speed,limited_offset,large_vehicle_positions,large_vehicle_speed,convoy_speed,FAST_FRONT,FAST_REAR,FAST_HEADWAYS
from passing_traffic import recycle_destination,PassingRelease,paced_speed
from congestion_arrival import arrival_plan,traffic_readiness
from traffic_entry import entry_slot_clear
from ego_traffic_signals import EgoTrafficSignals, cap_command
from s2_lead_flow import configure_signal_behavior, LeadRegroup
from s2_signal_timing import RouteGreenWindow
from traffic_intro import NOVICE_ONSET_GAP, DROWSY_ALERT_DELAY_SECONDS
from s1_natural_traffic import configure as configure_s1_traffic, varied_speed, update_merges, reset_return, configure_releases
from drowsy_driver import clear_lateral_target
from ux_recording import driving_context
from vehicle_following import following_speed as safe_following_speed,imminent_contact,longitudinal,driving_step,close_trial_following,trial_stop_due
import vehicle_following
from vehicle_following import convoy_limits

ROOT = Path(__file__).resolve().parent
PORT, RPC = 8774, 2026
PROFILES = {'congestion': '4차로 정체', 'night': '야간 졸음운전 차량', 'fog': '짙은 안개', 'yield': '보행자와 서로 양보',
            'carpool':'카풀 대기 중 외부인 접근','rattle':'주행 중 반복되는 이상음','cargo':'도로 위 낙하물'}
SIZES = {'smooth': (640, 360), 'balanced': (960, 540), 'high': (1280, 720), 'fullhd': (1920, 1080)}


class NativeScenario(Scenario2):
    def __init__(self, profile, event_path):
        self.profile = profile
        self.TYPE_ID = 'congestion_long' if profile == 'congestion' else 'dense_fog' if profile == 'fog' else 'drowsy_night'
        if profile == 'congestion':self.FAST_SPEED=25.
        self.BASE_GAP = 8. if profile == 'fog' else DROWSY_GAP if profile == 'night' else NOVICE_GAP if profile == 'congestion' else 9.
        self.WIDE_GAP = 36. if profile == 'fog' else 28.
        self.ONSET_SECONDS = intro_seconds(profile) if profile in ('congestion','night') else 10.
        self.lock = threading.RLock()
        self.events = open_events(event_path)
        self.enabled = True
        self.reset()

    def reset(self, enabled=None):
        super().reset(enabled)
        self.gap = self.BASE_GAP
        if self.profile in ('congestion','night'):self.gap=self.desired_gap=intro_gap(self.profile)
        self.highbeam_at = None
        self.highbeam_on = False
        self.actual_elapsed = 0.
        self.close_following_s = 0.
        self.traffic_started_at = None
        self.traffic_readiness = None
        self.collision_count = 0
        self.background_collision_count = 0
        self.collision_reports = {}

    def tick(self, dt, driving, speed, gap):
        with self.lock:
            self.gap = gap
            if driving and not self.completed:
                self.elapsed += dt
                if self.traffic_started_at is None and self.elapsed >= self.ONSET_SECONDS:
                    self.traffic_started_at=self.elapsed
                    self.log('traffic_stimulus_started',renderer='CARLA RGB',profile=self.profile)
                ready=self.elapsed>=self.ONSET_SECONDS
                if self.profile=='night':
                    ready=self.traffic_started_at is not None and self.elapsed-self.traffic_started_at>=DROWSY_ALERT_DELAY_SECONDS
                if self.profile=='congestion':
                    ready=ready and (self.traffic_readiness is None or self.traffic_readiness['ready'])
                    self.close_following_s=self.close_following_s+max(0.,dt) if ready and 0.<gap<=(NOVICE_ONSET_GAP if self.profile=='congestion' else 2.2) else 0.
                    ready=ready and self.close_following_s>=1.5
                if not self.onset and ready:
                    self.onset = True
                    self.onset_elapsed = self.elapsed
                    self.onset_monotonic = time.monotonic()
                    self.log('scenario_onset', renderer='CARLA RGB', profile=self.profile,gap_m=gap,close_following_s=self.close_following_s)
            if self.highbeam_at is not None:
                since = self.elapsed-self.highbeam_at
                self.highbeam_on = driving and not self.completed and ((0 <= since < .8) or (1.25 <= since < 2.05))
                if since >= 2.05:
                    self.highbeam_at = None
                    self.action_complete = True
            if self.last_action in ('widen', 'stop_request') and gap >= self.desired_gap-.5:
                self.action_complete = True
            self.outcome.tick(dt, driving, speed, self)
            if self.outcome.phase == 'complete' and not self.completed:
                self.completed, self.completion_reason = True, 'action_outcome'
                self.feedback = self.outcome.summary
            if self.elapsed >= 300 and not self.outcome.active and trial_stop_due(self.elapsed,self.outcome.phase,getattr(getattr(self,'study',None),'phase','idle')) and speed < .5 and not self.completed:
                self.completed, self.completion_reason = True, 'duration_end'
                self.log('trial_completed',reason='duration_end',speed_kph=speed)

    def interaction(self, action, session):
        if action not in ('highbeam', 'inspect', 'stop_request'):
            return super().interaction(action, session)
        with self.lock:
            if session != self.session or not self.onset or not self.dialog_open:
                raise ValueError('현재 상황 설명을 연 뒤 실행해 주세요.')
            self.require_action_available()
            self.last_action = action
            self.action_complete = action == 'inspect'
            if action == 'highbeam':
                self.highbeam_at = self.elapsed
                self.highbeam_on = True
                self.feedback = '상향등을 두 번 점멸하고 주변 흐름을 확인합니다.'
            elif action == 'stop_request':
                self.desired_gap = self.WIDE_GAP
                self.feedback = '정차 가능한 갓길을 확인하지 못해 우선 감속하고 간격을 확보합니다.'
            else:
                self.feedback = '현재 속도·차간 거리와 감속 상태를 확인했습니다.'
            self.outcome.begin(action)
            self.log('action_applied', action=action, target_gap_m=self.desired_gap)
            return self.public()

    def public(self):
        with self.lock:
            result = dict(id=self.TYPE_ID, session=self.session, enabled=True, onset=self.onset,
                          elapsed_s=round(self.elapsed, 2), onset_elapsed_s=round(self.onset_elapsed,2) if getattr(self,'onset_elapsed',None) is not None else None, duration_s=300, remaining_s=max(0,300-self.elapsed),
                          gap_m=round(self.gap, 2) if getattr(self,'lead_present',True) else None, lead_present=getattr(self,'lead_present',True), target_gap_m=self.desired_gap, horn_count=self.horn_count,
                          horn_duration_s=horn_duration(self.profile),
                          collision_count=self.collision_count,
                          background_collision_count=getattr(self,"background_collision_count",0),
                          action=self.last_action, action_complete=self.action_complete, feedback=self.feedback,
                          completed=self.completed, completion_reason=self.completion_reason,
                          outcome=self.outcome.public(), dialog_open=self.dialog_open,
                          high_beam=dict(on=self.highbeam_on),
                          state_source='CARLA actor state and scripted stimulus; not perception inference')
            if self.profile == 'congestion':
                result['layout'] = 'four_lane_blockade'
                result['alert_readiness']=dict(close_following_s=round(self.close_following_s,2),gap_threshold_m=NOVICE_ONSET_GAP,hold_s=1.5,traffic_started_s=self.traffic_started_at)
                result['surrounding_traffic']=self.traffic_readiness
            elif self.profile == 'night':
                result['layout'] = 'two_lane_boundary_weaving'
            else:
                density = fog_density(self.elapsed)
                result['fog'] = dict(density=density, stage='clear' if density==0 else 'dense' if density>95 else 'thick')
            return result


class StudyNative(StudyMixin, NativeScenario):pass
class StudyContext(StudyMixin, ContextScenario):pass
class StudyCargo(StudyMixin, CargoScenario):pass
class StudyYield(StudyMixin, YieldScenario):
    def tick_yield(self,*args,**kwargs):
        super().tick_yield(*args,**kwargs)
        if self.study.phase not in ('idle','complete') and self.completed:
            self.completed=False;self.completion_reason=None;self.outcome.phase='managed'
            self.phase='finishing'


class NativeNavigation(NavigationAdapter):
    def __init__(self,bridge):
        super().__init__(bridge)
        self.state_cache_lock=threading.Lock();self.state_cache=None;self.state_cached_at=0.;self.state_cache_key=None

    def state(self):
        b=self.bridge
        with b.lock,self.state_cache_lock:
            key=(getattr(b.scenario,'session',None),b.state.get('phase'),b.command.get('mode'))
            if self.state_cache is not None and key==self.state_cache_key and time.monotonic()-self.state_cached_at<.1:return self.state_cache
            value=self.uncached_state();value['research']=dict(recording=bool(getattr(b.scenario,'research_participant_id',None)),ux_schema='cockpit-ux-v1');self.state_cache=value;self.state_cached_at=time.monotonic();self.state_cache_key=key
            return value

    def options(self):
        from navigation_adapter import BLOCKADE_OPTIONS, OPTIONS, FOG_OPTIONS
        if getattr(self.bridge,'presentation',None)=='midterm' and getattr(self.bridge.scenario,'study',None):
            if self.bridge.condition=='A':return []
            protocol=getattr(self.bridge.scenario.study,'protocol',None)
            if protocol:
                if protocol.setting['practice']:return []
                from experiment_protocol import options
                return [*options(self.bridge.profile,protocol.setting['option_order']),study_option('maintain','그냥 둘게요','현재 주행을 유지해요.')]
            return [*MIDTERM_OPTIONS[self.bridge.profile],study_option('maintain','그냥 둘게요','현재 차량의 대응을 유지해요.')]
        if self.bridge.profile == 'cargo':return CARGO_OPTIONS
        if self.bridge.profile == 'yield':return YIELD_OPTIONS
        if self.bridge.profile in CONTEXT_OPTIONS:return CONTEXT_OPTIONS[self.bridge.profile]
        return BLOCKADE_OPTIONS if self.bridge.profile == 'congestion' else FOG_OPTIONS if self.bridge.profile == 'fog' else OPTIONS

    def atlas(self):
        r=self.bridge.route
        if r is None:return dict(map='CARLA',roads=[],destinations=[],buildings=[])
        if self.atlas_cache is None:
            name='CARLA '+map_for_profile(self.bridge.profile)
            self.atlas_cache=route_atlas(r,name)
        return self.atlas_cache

    def uncached_state(self):
        data=self.raw_state()
        if data.get('connected'):
            index,count=ego_lane(data.get('road',{}).get('lanes',[]))
            data['ego'].update(lane_index=index,lane_count=count)
            wp=self.bridge.road_map.get_waypoint(self.bridge.ego.get_location(),project_to_road=False,lane_type=carla.LaneType.Any)
            if wp:data['ego']['lane_type']=str(wp.lane_type)
        data=enrich_navigation(data,self.bridge)
        if data.get('nurec',{}).get('scenario') is not None:
            data['nurec']['scenario']['emergency_pending']=bool(getattr(self.bridge.scenario,'emergency_requested',False))
        protocol=getattr(getattr(self.bridge.scenario,'study',None),'protocol',None)
        if protocol: data=protocol.enrich(data)
        guard=self.bridge.state.get('drive_guard')
        if guard and data.get('session'):
            event=data['session']['navigation']['research_event']
            event.update(active=False,pending=False,title='주행을 중단했어요',situation=guard,description=guard,vehicle_action='차량을 멈추고 있어요. 다시 출발하기 전에 시나리오를 다시 준비해 주세요.',options=[])
            data['session']['navigation'].update(title=event['title'],body=guard)
            data['passive']=dict(title=event['title'],body=guard)
        return data

    def raw_state(self):
        b = self.bridge
        if b.ego is None or b.scenario is None:
            return dict(connected=False, reason=b.state.get('error') or 'CARLA 도로와 차량을 준비하고 있어요.')
        if b.profile=='cargo':return cargo_navigation_state(b,self.options())
        if b.profile=='yield':return yield_navigation_state(b,self.options())
        if b.profile in CONTEXT_OPTIONS:return context_navigation_state(b,self.options())
        snapshot=b.world.get_snapshot()
        ego_snapshot=snapshot.find(b.ego.id)
        if ego_snapshot is None:return dict(connected=False,reason='ego snapshot unavailable')
        tr, sc = ego_snapshot.get_transform(), b.scenario.public()
        snapshot_s,_=b.route.project([tr.location.x,tr.location.y],b.ego_s)
        yaw = math.radians(tr.rotation.yaw)
        def local(x,y,angle=0):
            dx,dy=x-tr.location.x,y-tr.location.y
            return dict(forward_m=dx*math.cos(yaw)+dy*math.sin(yaw),
                        right_m=-dx*math.sin(yaw)+dy*math.cos(yaw),up_m=-.4,
                        yaw_deg=(angle-tr.rotation.yaw+180)%360-180)
        lanes=[]
        for i,lane_offset in enumerate(b.route.lane_offsets):
            samples=[]
            for d in range(-25,141,4):
                p,a=b.route.sample(snapshot_s+d,lane_offset)
                samples.append(dict(**local(p[0],p[1],math.degrees(a)),width_m=b.route.width))
            lanes.append(dict(id=i+1,points=samples))
        actors=[]
        for item in b.vehicles[1:]:
            actor_snapshot=visible_vehicle_snapshot(item,snapshot,tr.location.z)
            if actor_snapshot is None:continue
            at=actor_snapshot.get_transform();p=local(at.location.x,at.location.y,at.rotation.yaw)
            if not -45<p['forward_m']<180 or abs(p['right_m'])>25:continue
            extent=item['extent']
            actors.append(dict(id=navigation_actor_id(item),actor_id=item['actor'].id,kind='vehicle',label='앞차' if item['role']=='lead' else '주변 차량',
                               role='lead' if item['role']=='lead' else 'context',vehicle_type='large' if extent.x>3 else 'car',
                               length_m=extent.x*2,width_m=extent.y*2,height_m=extent.z*2,
                               speed_kmh=item.get('render_speed',0.) if item.get('guided_flow') else actor_snapshot.get_velocity().length()*3.6,
                               motion_source='scripted mapped-lane flow' if item.get('guided_flow') else 'physical CARLA dynamics',
                               world_pose=dict(x=at.location.x,y=at.location.y,yaw=at.rotation.yaw),**p))
        profile=b.profile;outcome=sc['outcome'];active=sc['onset'] and not sc['completed']
        title={'congestion':'앞과 오른쪽은 느리고 왼쪽은 빠르게 흐르고 있습니다',
               'night':'앞차가 차선 경계 주변에서 좌우로 흔들리고 있습니다',
               'fog':'전방에 안개가 짙어지고 있습니다'}[profile] if active else '주행 상황을 살피고 있습니다'
        voice=narration('blockade' if profile=='congestion' else profile,active,sc['completed'])
        if sc['completed'] and sc['completion_reason']=='duration_end':
            title='차량이 정차했습니다'
            voice=dict(text='차량이 안전하게 정차했습니다. 주변 상황을 확인하고 있습니다.',
                       speaker='Sohee',url=None,cached=False)
        if outcome['phase']!='idle':
            title='차량이 정차했습니다' if sc['completed'] else '요청한 대응을 진행하고 있어요'
            voice=dict(text=outcome['message'] or sc['feedback'],speaker='Sohee',url=None,cached=False)
        detail=f"현재 속도 {b.state['speed_kph']:.0f} km/h"
        if sc.get('gap_m') is not None:detail+=f" · 앞차 간격 약 {sc['gap_m']:.1f} m"
        event=dict(active=active,pending=outcome['phase']!='idle',outcome=outcome,feedback=sc['feedback'],
                   title=title,description=voice['text'],narration=voice,options=self.options(),
                   live_detail=detail)
        route_points=b.route.points[::3,:2].tolist()
        remain=max(0,round(300-sc['elapsed_s']))
        return dict(connected=b.state['phase']=='live',schema=2,map='CARLA '+map_for_profile(b.profile),
                    source='CARLA RGB actors; physical ego and scripted traffic stimulus',frame=snapshot.frame,timestamp=time.time(),
                    ego=dict(id=b.ego.id,role='native_carla_ego',forward_m=0,right_m=0,up_m=-.4,yaw_deg=0,
                             speed_kmh=b.state['speed_kph'],lane_index=2,lane_count=len(b.route.lane_offsets),lane_id=-2),
                    road=dict(id=4,lanes=lanes),lane_width_m=b.route.width,actors=actors,destinations=[],
                    world_pose=dict(x=tr.location.x,y=tr.location.y,yaw=tr.rotation.yaw),
                    route=dict(destination=dict(id='trial_end',name='목적지',point=route_points[-1],
                                                distance_m=round(b.route.length),detail='경로 안내'),
                               points=route_points,index=route_index(b.route,snapshot_s),remaining_m=round(remain*30/3.6),
                               arrived=sc['completed'] and sc['completion_reason']=='duration_end',off_route=False),
                    session=dict(session_id=sc['session'],stage='running' if sc['elapsed_s']>0 or b.command['mode']=='auto' else 'ready',
                                 scenario={'congestion':1,'night':2,'fog':3}[profile],
                                 navigation=dict(id=sc['session']+'-weaving',status='monitoring',map_label=PROFILES[profile],
                                                 title=title,body=voice['text'],research_event=event)),
                    nurec=dict(b.state,scenario=sc,rig_speaker=time.monotonic()-getattr(b,'rig_speaker_seen',float('-inf'))<2.),renderer='CARLA RGB')


class NativeBridge:
    def __init__(self, quality='high'):
        self.stop=threading.Event();self.lock=threading.RLock();self.frame_event=threading.Condition()
        self.jpeg=None;self.frame_id=0;self.images=queue.Queue(maxsize=1);self.fleet_sensors=[]
        from lab_settings import enabled
        self.state=dict(kind='hongik-native-carla',phase='choose',renderer_backend='carla',error=None,lab_rig=enabled(),
                        balanced_cameras=os.environ.get('HONGIK_LAB_BALANCED_CAMERAS')=='1',
                        mode='paused',quality=quality,width=SIZES[quality][0],height=SIZES[quality][1],
                        speed_kph=0,frames=0,frame=0,target_fps=30,measured_fps=0)
        self.state['runtime_revision']=REVISION
        self.presentation='midterm';self.condition='B'
        self.language='ko';self.research=ResearchStore()
        self.command={'mode':'paused'};self.profile=None;self.scenario=None;self.ego=None
        self.beam_panels=();self.vehicles=[];self.lead_driver=None;self.pedestrian=None;self.cargo=None;self.camera=None;self.rig=None;self.collision=None;self.world=None;self.route=None;self.ego_s=100.
        self.pending=queue.Queue();self.navigation=NativeNavigation(self);self.camera_generation=0
        self.run_dir=ROOT/'native-runs'/time.strftime('%Y%m%d-%H%M%S')
        self.run_dir.mkdir(parents=True,exist_ok=True)
        self.trace=open_events(self.run_dir/'telemetry.jsonl')
        # Optional 6DOF (HONGIK_MOTION=1): data-server-py collector follows each scenario's ego.
        from motion_link import enabled as motion_enabled,MotionLink
        self.motion=None;self.state['motion']=dict(enabled=False)
        if motion_enabled():
            try:self.motion=MotionLink(self.run_dir);self.state['motion']=self.motion.status
            except Exception as exc:
                print('6DOF link unavailable: '+str(exc),flush=True);self.state['motion']=dict(enabled=False,error=str(exc))
        threading.Thread(target=self.encode,daemon=True).start()
        self.runner=threading.Thread(target=self.run,daemon=True);self.runner.start()

    def camera_rgb(self,img,fov):
        arr=np.frombuffer(img.raw_data,dtype=np.uint8).reshape(img.height,img.width,4)
        rgb=arr[:,:,:3][:,:,::-1]
        for frame,panel in reversed(self.beam_panels):
            if frame<=img.frame:
                if panel is not None and img.frame-frame<=4:
                    from native_beam import illuminate
                    return illuminate(rgb,img.transform.get_inverse_matrix(),fov,panel)
                break
        return rgb

    def encode(self):
        times=[]
        while not self.stop.is_set():
            try:g,img=self.images.get(timeout=.5)
            except queue.Empty:continue
            if g!=self.camera_generation:continue
            rgb=self.camera_rgb(img,self.rig.config['fov'] if self.rig else 85.)
            output=BytesIO();Image.fromarray(rgb).save(output,format='JPEG',quality=88)
            data=output.getvalue();now=time.monotonic();times=[t for t in times if now-t<3.];times.append(now)
            with self.frame_event:
                if g!=self.camera_generation:continue
                self.jpeg=data;self.frame_id+=1
                self.state.update(frames=self.frame_id,width=img.width,height=img.height,
                                  measured_fps=round((len(times)-1)/max(.01,now-times[0]),1))
                self.frame_event.notify_all()
                rig=self.rig
                if rig:
                    rig.frames.publish('center',img.frame,data)
                    self.state['rig_stream']=rig.frames.stats()

    def connect(self,profile=None):
        from launch_native_carla import OWNED, CARLA, process_command
        owned=json.loads(OWNED.read_text(encoding='utf-8-sig')) if OWNED.is_file() else {}
        command=process_command(owned.get('carla'))
        if str(CARLA/'CarlaUE4.exe').lower() not in command.lower() or '-carla-rpc-port=2026' not in command:
            raise RuntimeError('이 앱이 시작한 CARLA를 확인하지 못했습니다. 50번 실행 파일을 사용해 주세요.')
        client=carla.Client('127.0.0.1',RPC);client.set_timeout(90.)
        if client.get_client_version().split('-')[0]!=client.get_server_version().split('-')[0]:
            raise RuntimeError('CARLA Python client and server versions must match; use the lab environment for 0.9.15.')
        world=client.get_world()
        target=map_for_profile(profile)
        if not world.get_map().name.endswith('/'+target):
            world=client.load_world(target)
        settings=world.get_settings()
        if settings.synchronous_mode:
            raise RuntimeError('The native CARLA world is owned by a synchronous client.')
        if settings.no_rendering_mode:
            settings.no_rendering_mode=False;world.apply_settings(settings)
        self.client=client;self.world=world
        self.road_map=world.get_map()
        self.route=build_profile_route(self.road_map,profile)

    def clear_actors(self):
        # Preserve the existing neutral ramp before destroying the followed ego.
        if self.motion:self.motion.detach()
        timing=getattr(self,'signal_timing',None)
        timing_failed=timing.restore() if timing else []
        if not timing_failed:self.signal_timing=None
        self.camera_generation+=1
        if self.rig:self.rig.close();self.rig=None;self.camera=None
        if getattr(self,'lead_driver',None):self.lead_driver.destroy();self.lead_driver=None
        if self.cargo:self.cargo.destroy();self.cargo=None
        if self.pedestrian:self.pedestrian.destroy();self.pedestrian=None
        owned=[self.camera,self.collision,*self.fleet_sensors,*[v['actor'] for v in self.vehicles]]
        self.fleet_sensors=[]
        known_ids={actor.id for actor in owned if actor is not None}
        for actor in owned:
            if actor is not None:
                try:
                    if isinstance(actor,carla.Sensor):actor.stop()
                    actor.destroy()
                except RuntimeError:pass
        self.camera=self.collision=self.ego=None;self.vehicles=[]
        if self.world:
            for actor in self.world.get_actors().filter('sensor.camera.rgb'):
                parent=actor.parent
                if actor.attributes.get('role_name','').startswith('hongik_native_') or parent and parent.attributes.get('role_name','').startswith('hongik_native_'):
                    actor.stop();actor.destroy()
            for actor in self.world.get_actors().filter('vehicle.*'):
                if actor.id not in known_ids and actor.attributes.get('role_name','').startswith('hongik_native_'):
                    actor.destroy()
            for actor in self.world.get_actors().filter('walker.*'):
                if actor.attributes.get('role_name','').startswith('hongik_native_'):actor.destroy()
        if self.scenario:self.scenario.events.close()
        self.scenario=None
        if timing_failed:
            raise RuntimeError('Signal timing restoration failed; stop before another scenario: '+str(timing_failed))

    def spawn(self, blueprint, s, offset, role, speed=30, color=None):
        bp=self.world.get_blueprint_library().find(blueprint)
        bp.set_attribute('role_name','hongik_native_'+role)
        if color and bp.has_attribute('color'):bp.set_attribute('color',color)
        xyz,yaw=self.route.sample(s,offset)
        actor=self.world.try_spawn_actor(bp,carla.Transform(carla.Location(x=float(xyz[0]),y=float(xyz[1]),z=float(xyz[2]+.45)),
                                                           carla.Rotation(yaw=math.degrees(yaw))))
        if actor is None:raise RuntimeError('Vehicle spawn blocked: '+role)
        # Bounding-box access is a synchronous RPC (~one engine tick). Vehicle
        # dimensions do not change during a run; avoid dozens of RPCs per frame.
        box=actor.bounding_box
        item=dict(actor=actor,box=box,extent=box.extent,s=s,offset=offset,role=role,speed=speed,steer=0.,acc=0.)
        self.vehicles.append(item)
        actor.set_light_state(carla.VehicleLightState(carla.VehicleLightState.Position|carla.VehicleLightState.LowBeam))
        return item

    def setup(self, profile):
        with self.lock:
            self.state.update(phase='preparing',error=None,mode='paused',drive_guard=None,departure_ready=False);self.command['mode']='paused'
            self.ready_since=None;self.beam_panels=()
            self.clear_actors()
            target=map_for_profile(profile)
            if self.world is None or not self.world.get_map().name.endswith('/'+target):self.connect(profile)
            self.clear_actors()  # Also recover tagged actors after an app-only restart.
            self.profile=profile;self.ego_s=100.;self.last_lights=None
            self.dense_arrival_started=False
            with self.frame_event:
                self.jpeg=None;self.frame_id=0;self.state['frames']=0
            event_path=self.run_dir/(uuid.uuid4().hex[:8]+'-events.jsonl')
            self.ego_s=max(2.,self.route.cross_s-36.) if profile=='yield' else 5. if profile=='carpool' else s1_lead_arrival.EGO_START if profile=='congestion' else 100.
            offset=3.5 if profile=='carpool' else 0.
            modern=self.presentation=='midterm'
            native_cls,context_cls,yield_cls,cargo_cls=(StudyNative,StudyContext,StudyYield,StudyCargo) if modern else (NativeScenario,ContextScenario,YieldScenario,CargoScenario)
            self.scenario=cargo_cls(event_path) if profile=='cargo' else yield_cls(event_path,self.route) if profile=='yield' else context_cls(profile,event_path,self.ego_s,offset) if profile in CONTEXT_OPTIONS else native_cls(profile,event_path)
            setting=getattr(self,'experiment_spec',None)
            record_condition=('PRACTICE' if setting['practice'] else 'AI_ON' if setting['ai_enabled'] else 'AI_OFF') if setting else self.condition
            self.research.attach(self.scenario,profile,record_condition,self.language,experiment=setting,context_provider=lambda:driving_context(self))
            if setting and not self.scenario.research_participant_id:
                from questionnaire_flow import attach_test
                attach_test(self,self.scenario,profile,record_condition,setting)
            if modern:
                self.scenario.study.bind(self,self.condition)
                # Verify/cache acknowledgement durations before any car moves.
                from research_voice import INTENT_ACTIONS,intent_delay
                self.scenario.study.ack_delays={(language,action):intent_delay(action,language) for language in ('ko','en','zh') for action in INTENT_ACTIONS}
            self.state.update(presentation=self.presentation,condition=self.condition)
            if profile=='carpool':
                p,_=self.route.sample(self.ego_s,offset)
                wp=self.world.get_map().get_waypoint(carla.Location(x=float(p[0]),y=float(p[1]),z=float(p[2])),project_to_road=False,lane_type=carla.LaneType.Any)
                if not wp or wp.lane_type!=carla.LaneType.Parking:raise RuntimeError('The waiting location is not a mapped parking area.')
            self.spawn('vehicle.tesla.model3',self.ego_s,offset,'ego',color='35,85,190')
            self.ego=self.vehicles[0]['actor']
            if profile=='yield':
                self.pedestrian=YieldActor(self.world,self.route)
                # This owned experiment uses an unsignalized crossing.
                for light in self.world.get_actors().filter('traffic.traffic_light*'):
                    light.set_state(carla.TrafficLightState.Off);light.freeze(True)
            elif profile=='carpool':self.pedestrian=ExteriorActor(self.world,self.route,self.ego_s)
            elif profile=='cargo':
                self.spawn('vehicle.carlamotors.european_hgv',self.ego_s+22.,0.,'cargo_truck',25.)
                self.cargo=CargoActor(self.world,self.route)
                self.cargo.prepare(self.vehicles[1]['actor'],self.vehicles[1]['s'])
                self.scenario.actor_id=self.cargo.actor.id
                self.scenario.log('cargo_loaded',actor_id=self.cargo.actor.id)
            elif profile=='rattle':self.scenario.shoulder_offset=find_shoulder(self.route,self.world.get_map(),self.ego_s+35.)
            else:self.spawn('vehicle.nissan.micra',self.ego_s+self.scenario.desired_gap+4.2,0.,'lead',color='220,223,226')
            if profile in ('congestion','night'):
                from lead_driver import LeadDriver
                try:
                    self.lead_driver=LeadDriver(self.world,self.vehicles[1]['actor'],profile)
                    self.scenario.log('lead_driver_ready',model=self.lead_driver.model)
                except (RuntimeError,ValueError,KeyError,AttributeError) as error:
                    # A decorative asset must never interfere with the vehicle guard.
                    self.scenario.log('lead_driver_unavailable',reason=type(error).__name__)
            if profile=='congestion':
                # Two dense passing columns. Keep enough off-camera vehicles for
                # a continuous wall without adding actors during the drive.
                self.truck_releases={}
                for lane in (1,2):
                    for index,relative_s in enumerate(large_vehicle_positions(lane)):
                        models=('vehicle.carlamotors.european_hgv','vehicle.carlamotors.firetruck')
                        # Keep each column's acceleration/braking alike; mixing
                        # these two chassis within one column opens large gaps.
                        blueprint=models[lane-1]
                        color=('225,227,230','49,70,96','148,67,49')[(index+lane)%3]
                        truck=self.spawn(blueprint,self.ego_s+relative_s,lane*self.route.width,'truck',35,color=color)
                        truck['formation_s']=relative_s;truck['formation_lane']=lane;truck['flow_index']=index
                    last=min((v for v in self.vehicles if v['role']=='truck' and v['formation_lane']==lane),key=lambda v:v['s'])
                    self.truck_releases[lane]=PassingRelease(last['actor'].id,front=95.,rear=45.,batch=0,headways=(14.,14.5,14.),slot_clearance=14.)
                # Enough cars to fill the off-camera recycling corridor without
                # introducing a long empty gap between successive platoons.
                fleet=('vehicle.tesla.model3','vehicle.audi.a2','vehicle.lincoln.mkz_2020','vehicle.nissan.patrol','vehicle.mercedes.coupe','vehicle.dodge.charger_2020')
                available={bp.id for bp in self.world.get_blueprint_library().filter('vehicle.*')}
                fleet=[bp for bp in fleet if bp in available]
                for i,relative in enumerate(fast_positions()):
                    item=self.spawn(fleet[i%len(fleet)],self.ego_s+relative,-self.route.width,'fast',55,
                               color=['185,189,193','45,49,55','214,216,219','110,39,35','40,62,91'][i%5])
                    item['flow_index']=i
                last=min((v for v in self.vehicles if v['role']=='fast'),key=lambda v:v['s'])
                self.passing_release=PassingRelease(last['actor'].id,front=FAST_FRONT,rear=FAST_REAR,batch=0,headways=FAST_HEADWAYS,slot_clearance=17.)
                # Ordinary traffic alone is visible during the first minute.
                for index,(relative,lane,speed) in enumerate(AMBIENT_TRAFFIC):
                    model=('vehicle.audi.a2','vehicle.tesla.model3')[index%2]
                    color=('148,153,160','212,215,220','62,70,81')[index%3]
                    self.spawn(model,self.ego_s+relative,lane*self.route.width,'ambient',speed,color=color)
            elif profile=='night' and not (setting and setting['practice']):
                for i,(relative,lane) in enumerate(((32.,-1),(-35.,-1),(120.,-1),(-135.,-1))):
                    item=self.spawn('vehicle.audi.a2' if i%2 else 'vehicle.tesla.model3',self.ego_s+relative,lane*self.route.width,'background',51.+i%3*4.,color=('158,163,171','62,70,81')[i%2])
                    item['passing_flow']=True;item['flow_index']=i
            weather=carla.WeatherParameters(cloudiness=15,precipitation=0,sun_altitude_angle=sun_altitude(profile),
                                           fog_density=0,fog_distance=0,fog_falloff=.1,wetness=0)
            self.world.set_weather(weather)
            # Let every suspension settle before showing the ready state.
            for v in self.vehicles:v['actor'].apply_control(carla.VehicleControl(brake=1,hand_brake=True))
            for _ in range(16):self.world.wait_for_tick(2.)
            settled=0;deadline=time.monotonic()+6.
            while time.monotonic()<deadline:
                alignment=start_alignment(self.route,self.vehicles,self.world.get_snapshot())
                settled=settled+1 if alignment['ready'] else 0
                if settled>=4:break
                self.world.wait_for_tick(2.)
            self.state['departure_alignment']=alignment
            if settled<4:
                raise RuntimeError('출발 위치·방향 정렬을 확인하지 못했습니다. 다시 준비해 주세요.')
            for item in self.vehicles:
                item['geometry']=steering_geometry(item['actor'])
                item['rest_z']=item['actor'].get_location().z-self.route.sample(item['s'],item['offset'])[0][2]
                if profile=='congestion' and item['role']=='fast':
                    # Use ordinary vehicle physics between rare off-screen resets.
                    item['passing_flow']=True
            if profile=='congestion':
                traffic_seed=int(self.scenario.session[:8],16)
                configure_s1_traffic(self.vehicles,traffic_seed)
                configure_releases(self.vehicles,self.passing_release,self.truck_releases)
                self.scenario.log('traffic_randomization',seed=traffic_seed,bumper_gap_range_m=[5.,15.],intro_s=intro_seconds(profile),novice_target_gap_m=NOVICE_GAP)
                stage=[]
                for index,item in enumerate(self.vehicles):
                    delayed_lead=item['role']=='lead' and not (setting and setting['practice'])
                    if item['role'] not in ('fast','truck') and not delayed_lead:continue
                    if delayed_lead:item['staged_lead']=True
                    item['staged_intro']=True
                    stage.extend([carla.command.SetSimulatePhysics(item['actor'].id,False),
                                  carla.command.ApplyTransform(item['actor'].id,carla.Transform(carla.Location(z=-1000.-index*12.)))])
                self.client.apply_batch(stage)
            self.ego_signals=None
            if profile in ('congestion','night'):
                self.ego_signals=EgoTrafficSignals(self.route,self.world.get_actors().filter('traffic.traffic_light*'),self.scenario.log)
            self.lead_signals=None;self.lead_regroup=None
            if profile=='night':
                self.signal_timing=RouteGreenWindow(self.ego_signals.stops,self.scenario.log)
                self.signal_timing.apply()
                lead_log=lambda event,**data:self.scenario.log(event.replace('ego_','lead_',1),**data)
                self.lead_signals=self.ego_signals.independent_copy(lead_log)
                self.lead_regroup=LeadRegroup(self.route,self.scenario.log)
                configure_signal_behavior(self.lead_signals,int(self.scenario.session[:8],16),self.scenario.log,self.lead_regroup)
            self.state.update(ego_traffic_signal=None,lead_traffic_signal=None,lead_regroup=None)
            self.make_camera(self.state['quality'])
            sensor=self.world.get_blueprint_library().find('sensor.other.collision')
            self.collision=self.world.spawn_actor(sensor,carla.Transform(),attach_to=self.ego)
            sensor_scenario = self.scenario
            self.collision.listen(lambda event, sc=sensor_scenario: self.on_collision(event, scenario=sc))
            for item in self.vehicles[1:]:
                fleet_sensor=self.world.spawn_actor(sensor,carla.Transform(),attach_to=item['actor'])
                fleet_sensor.listen(lambda event,actor_id=item['actor'].id,sc=sensor_scenario:self.on_collision(event,actor_id,sc))
                self.fleet_sensors.append(fleet_sensor)
            if self.motion:
                scenario = self.scenario
                drive_clock = lambda: (scenario.elapsed,
                    self.command.get('mode') == 'auto' and not scenario.completed)
                spec = getattr(self, 'experiment_spec', None) or {}
                self.motion.attach(self.world, self.ego, profile,
                    drive_clock=drive_clock, practice=bool(spec.get('practice')))
            self.state.update(phase='live',profile=profile,scene_id='native-'+target.lower(),route_length_m=round(self.route.length),
                              lane_count=len(self.route.lane_offsets),
                              physical_pedestrians=1 if profile in ('yield','carpool') else 0,error=None,mode='paused',speed_kph=0)
            self.navigation=NativeNavigation(self)
            from launch_native_carla import ensure_native_display
            ensure_native_display()

    def activate_delayed_lead(self,snapshot,speed):
        item=self.vehicles[1]
        s=s1_lead_arrival.arrival_slot(self.route,self.vehicles,self.ego_s,speed)
        if s is None:return
        xyz,yaw=self.route.sample(s,item['offset'])
        target,_=s1_lead_arrival.target(self.scenario.elapsed)
        v=curve_speed_limit(self.route,s,item['offset'],target)/3.6
        pose=carla.Transform(carla.Location(x=float(xyz[0]),y=float(xyz[1]),z=float(xyz[2]+item['rest_z'])),carla.Rotation(yaw=math.degrees(yaw)))
        actor_id=item['actor'].id
        self.client.apply_batch([carla.command.ApplyTransform(actor_id,pose),
            carla.command.ApplyVehicleControl(actor_id,carla.VehicleControl()),
            carla.command.SetSimulatePhysics(actor_id,True),
            carla.command.ApplyTargetAngularVelocity(actor_id,carla.Vector3D()),
            carla.command.ApplyTargetVelocity(actor_id,carla.Vector3D(x=math.cos(yaw)*v,y=math.sin(yaw)*v))])
        item.update(s=s,staged_intro=False,staged_lead=False,steer=0.,acc=0.,entry_speed=v,command_speed=v,recycle_until_frame=snapshot.frame+3,late_entry=True)
        self.scenario.log('s1_lead_arrived',elapsed_s=self.scenario.elapsed,
            gap_m=s-self.ego_s-item['extent'].x-self.vehicles[0]['extent'].x,entry_speed_kph=v*3.6)

    def activate_dense_arrival(self,snapshot,speed):
        commands=[];activated=[]
        for placement in arrival_plan(self.vehicles,self.ego_s,speed):
            item=placement['item'];s=placement['s'];xyz,yaw=self.route.sample(s,item['offset'])
            v=curve_speed_limit(self.route,s,item['offset'],placement['speed_kph'])/3.6
            pose=carla.Transform(carla.Location(x=float(xyz[0]),y=float(xyz[1]),z=float(xyz[2]+item['rest_z'])),carla.Rotation(yaw=math.degrees(yaw)))
            actor_id=item['actor'].id
            commands.extend([carla.command.ApplyTransform(actor_id,pose),
                             carla.command.ApplyVehicleControl(actor_id,carla.VehicleControl()),
                             carla.command.SetSimulatePhysics(actor_id,True),
                             carla.command.ApplyTargetAngularVelocity(actor_id,carla.Vector3D()),
                             carla.command.ApplyTargetVelocity(actor_id,carla.Vector3D(x=math.cos(yaw)*v,y=math.sin(yaw)*v))])
            item.update(s=s,staged_intro=False,staged_fast=False,steer=0.,acc=0.,entry_speed=v,command_speed=v,recycle_until_frame=snapshot.frame+3)
            activated.append(item)
        self.client.apply_batch(commands)
        self.passing_release.last_id=min((v for v in activated if v['role']=='fast'),key=lambda v:v['s'])['actor'].id
        for lane in (1,2):
            self.truck_releases[lane].last_id=min((v for v in activated if v['role']=='truck' and v['formation_lane']==lane),key=lambda v:v['s'])['actor'].id
        self.dense_arrival_started=True
        self.scenario.log('dense_traffic_arrival_started',elapsed_s=self.scenario.elapsed,vehicles=len(activated),entry='rear mapped lanes outside the camera corridor')

    def on_collision(self,event,source_id=None,scenario=None):
        sc = self.scenario
        if scenario is not None and scenario is not sc:
            return  # A queued sensor callback belongs to the previous world/trial.
        if sc and self.state.get('phase')=='live':
            ego_id = getattr(getattr(self,'ego',None),'id',None)
            source = ego_id if source_id is None else source_id
            other = event.other_actor.id
            fleet = {v['actor'].id: v for v in getattr(self,'vehicles',[])}
            # Approved 2026-12-08: only two identified non-ego fleet vehicles
            # are excluded. Ego, static objects and unknown sources still guard.
            background = (ego_id is not None and source_id is not None and
                          source in fleet and other in fleet and
                          source != ego_id and other != ego_id and
                          event.other_actor.type_id.startswith('vehicle.'))
            counter = 'background_collision_count' if background else 'collision_count'
            setattr(sc,counter,getattr(sc,counter,0)+1)
            impulse=event.normal_impulse.length()
            if not background:
                self.command['mode']='paused'
                self.state['departure_ready']=False
                self.state['drive_guard']='접촉이 감지되어 주행을 중단했어요. 시나리오를 다시 준비해 주세요.'
            if self.profile=='cargo' and self.cargo and self.cargo.actor and event.other_actor.id==self.cargo.actor.id:
                self.scenario.impact_count+=1;self.scenario.impact_impulse=max(self.scenario.impact_impulse,impulse)
            reports = getattr(sc,'collision_reports',None)
            if reports is None:
                sc.collision_reports = reports = {}
            pair = tuple(sorted((source or -1,other)))
            report = reports.setdefault(pair,dict(at=-math.inf,count=0,peak=0.))
            report['count']+=1;report['peak']=max(report['peak'],impulse)
            now=time.monotonic()
            # Persist the first contact immediately; report cumulative callback
            # counts once/second thereafter so resting contacts cannot flood I/O.
            if now-report['at']>=1.:
                report['at']=now
                sc.log('collision',source_actor_id=source,other_type=event.other_actor.type_id,
                       other_id=other,source_role=fleet.get(source,{}).get('role','ego' if source==ego_id else 'unknown'),
                       other_role=fleet.get(other,{}).get('role','unknown'),frame=event.frame,
                       impulse_ns=impulse,peak_impulse_ns=report['peak'],contact_callbacks=report['count'],
                       collision_scope='background' if background else 'guarded',guarded=not background)

    def make_camera(self,quality):
        if quality not in SIZES:raise ValueError('Invalid camera quality')
        self.camera_generation+=1
        if self.rig:self.rig.close();self.rig=None;self.camera=None
        if self.camera:
            self.camera.stop();self.camera.destroy()
        generation=self.camera_generation
        def receive(img):
            if generation!=self.camera_generation:return
            try:self.images.get_nowait()
            except queue.Empty:pass
            try:self.images.put_nowait((generation,img))
            except queue.Full:pass
        from lab_settings import enabled,settings
        if enabled():
            from lab_capture import LabCapture
            cfg=settings();cfg['render']=list(SIZES[quality]);cfg['coherent_capture']=self.profile in ('congestion','night')
            if self.profile=='carpool':cfg['eye']=cfg['carpool_eye']
            self.rig=LabCapture(self.world,self.ego,cfg,receive,self.camera_rgb);self.rig.start();self.camera=self.rig.cameras['center']
            self.state.update(quality=quality,width=cfg['render'][0],height=cfg['render'][1],rig=dict(enabled=True,fov=cfg['fov'],yaw=cfg['yaw'],eye=cfg['eye'],render=cfg['render'],display=cfg['display'],sensor_count=3))
            return
        w,h=SIZES[quality];bp=self.world.get_blueprint_library().find('sensor.camera.rgb')
        if bp.has_attribute('role_name'):bp.set_attribute('role_name','hongik_native_single')
        for key,value in {'image_size_x':w,'image_size_y':h,'fov':55 if self.profile=='cargo' and self.scenario.zoom_requested else 100 if self.profile=='carpool' else 85,'sensor_tick':1/30,'motion_blur_intensity':0.}.items():
            if bp.has_attribute(key):bp.set_attribute(key,str(value))
        eye=carla.Location(x=.9,z=1.6)
        self.camera=self.world.spawn_actor(bp,carla.Transform(eye,carla.Rotation(pitch=-2,yaw=35 if self.profile=='carpool' else 0)),attach_to=self.ego)
        self.camera.listen(receive)
        self.state.update(quality=quality,width=w,height=h,camera=dict(eye=[.9,0.,1.6],yaw=35 if self.profile=='carpool' else 0,fov=100 if self.profile=='carpool' else 85))

    def control(self,body):
        with self.lock:
            if body.get('session_id') and (not self.scenario or body['session_id']!=self.scenario.session):
                raise ValueError('이전 주행 화면에서 온 요청입니다. 현재 내비를 새로 열어 주세요.')
            if body.get('reset'):
                if not self.profile:raise ValueError('시나리오를 먼저 선택해 주세요.')
                self.pending.put(('profile',self.profile))
            if 'mode' in body:
                if body['mode']=='auto' and getattr(self.scenario,'emergency_requested',False):raise ValueError('비상 정지 중에는 다시 출발할 수 없어요.')
                if body['mode']=='auto' and self.state.get('drive_guard'):
                    raise ValueError('주행 이상이 기록됐어요. 시나리오를 다시 준비한 뒤 출발해 주세요.')
                if body['mode'] not in ('auto','paused'):raise ValueError('Invalid mode')
                if self.state['phase']!='live' or not self.scenario or self.scenario.completed:raise ValueError('시나리오를 먼저 준비해 주세요.')
                if body['mode']=='auto' and self.scenario.elapsed==0:
                    if getattr(self,'experiment_spec',None) and not self.state.get('departure_ready'):
                        raise ValueError('카메라와 주행 제어를 준비하고 있어요. 잠시 후 출발해 주세요.')
                    participant=self.research.current_participant()
                    if getattr(self.scenario,'research_participant_id',None)!=(participant['id'] if participant else None):
                        raise ValueError('참가자가 바뀌었어요. 시나리오를 다시 선택해 주세요.')
                    alignment=start_alignment(self.route,self.vehicles,self.world.get_snapshot())
                    self.state['departure_alignment']=alignment
                    if not alignment['ready']:raise ValueError('차량의 출발 위치·방향이 달라졌습니다. 출발 위치로 다시 준비해 주세요.')
                self.command['mode']=body['mode']
                if body['mode']=='auto':self.research.start(self.scenario.session)
            if 'quality' in body:
                if body['quality'] not in SIZES:raise ValueError('Invalid quality')
                if self.ego is None:self.state['quality']=body['quality']
                else:self.pending.put(('quality',body['quality']))
        return {'accepted':True}

    def run(self):
        previous=None;was_driving=False;last_trace=0.;last_weather=-1
        while not self.stop.is_set():
            try:
                try:
                    op,value=self.pending.get(timeout=.03 if self.world is None else .001)
                    if op=='profile':self.setup(value);previous=None;last_weather=-1
                    elif op=='quality':self.make_camera(value)
                except queue.Empty:pass
                if self.scenario is None:continue
                cycle_started=time.perf_counter()
                snapshot=self.world.wait_for_tick(2.)
                snapshot_at=time.perf_counter()
                stamp=snapshot.timestamp.elapsed_seconds
                if previous is not None and stamp-previous<1/30:continue
                sim_dt=0 if previous is None else max(0,stamp-previous)
                dt=sim_dt
                with self.lock:
                    lock_at=time.perf_counter()
                    if self.state['phase']!='live':continue
                    sc=self.scenario;driving=self.command['mode']=='auto' and not sc.completed
                    if lock_at-snapshot_at>.05:
                        snapshot=self.world.get_snapshot();stamp=snapshot.timestamp.elapsed_seconds
                    sim_dt=driving_step(previous,stamp,was_driving,driving);dt=sim_dt
                    previous=stamp;was_driving=driving
                    self.state['mode']='auto' if driving else 'paused'
                    ego=self.vehicles[0];ego_snapshot=snapshot.find(ego['actor'].id)
                    if ego_snapshot is None:raise RuntimeError('Scenario ego is no longer present')
                    et=ego_snapshot.get_transform()
                    ego['s'],_=self.route.project([et.location.x,et.location.y],ego['s']);self.ego_s=ego['s']
                    error=tracking_alignment(self.route,ego,et)['position_error_m']
                    if self.research.error or getattr(self.scenario.events,'error',None) or getattr(self.trace,'error',None):
                        self.state['drive_guard']='주행 기록 저장 오류로 중단했어요. 저장 위치를 확인해 주세요.'
                    if driving and sim_dt>.5:
                        self.state['drive_guard']='제어 갱신이 지연되어 주행을 중단했어요. 다시 준비해 주세요.'
                    if self.state.get('drive_guard'):
                        driving=False;self.command['mode']='paused';self.state['mode']='paused'
                        self.client.apply_batch([carla.command.ApplyVehicleControl(v['actor'].id,carla.VehicleControl(throttle=0.,brake=1.,hand_brake=False)) for v in self.vehicles])
                    finish_emergency(self,ego_snapshot.get_velocity().length())
                    if driving and getattr(sc,'research_participant_id',None) and sc.elapsed-getattr(sc,'last_signal_at',-1.)>=1.:
                        sc.last_signal_at=sc.elapsed
                        sc.log('vehicle_signal_sample',speed_kph=round(ego_snapshot.get_velocity().length()*3.6,3),gap_m=getattr(sc,'gap',None),lane_error_m=round(error,4),lane_offset_m=getattr(getattr(sc,'study',None),'offset',None),steering_command=ego.get('steer'),collisions=getattr(sc,'collision_count',0),request_phase=getattr(getattr(sc,'study',None),'phase','idle'))
                    if self.profile=='cargo':
                        self.update_cargo(dt,driving,snapshot,error)
                        continue
                    if self.profile=='yield':
                        self.update_yield(dt,driving,snapshot,error)
                        continue
                    if self.profile in CONTEXT_OPTIONS:
                        self.update_context(dt,driving,snapshot,error)
                        continue
                    projection_started=time.perf_counter();project_timings=[]
                    for item in self.vehicles[1:]:
                        if item.get('staged_fast') or item.get('staged_intro') or snapshot.frame<=item.get('recycle_until_frame',-1):continue
                        before_lookup=time.perf_counter()
                        tr=snapshot.find(item['actor'].id).get_transform()
                        before_project=time.perf_counter()
                        item['s'],_=self.route.project([tr.location.x,tr.location.y],item['s'])
                        project_timings.append([item['role'],round((before_project-before_lookup)*1000,2),round((time.perf_counter()-before_project)*1000,2)])
                    projected_at=time.perf_counter()
                    if driving and (error>1.5 or getattr(sc,'collision_count',0)>0):
                        self.command['mode']='paused';driving=False;self.state['mode']='paused'
                        self.state['drive_guard']='차로 이탈 또는 접촉으로 주행을 중단했어요. 다시 준비해 주세요.'
                    lead=self.vehicles[1];speed=ego_snapshot.get_velocity().length()*3.6
                    if self.profile=='congestion' and s1_lead_arrival.due(lead,sc.elapsed,driving):self.activate_delayed_lead(snapshot,speed)
                    lead_present=s1_lead_arrival.present(lead,snapshot.frame)
                    sc.lead_present=lead_present
                    gap=max(0,lead['s']-ego['s']-lead['extent'].x-ego['extent'].x) if lead_present else 1000.
                    if self.profile=='congestion':sc.traffic_readiness=traffic_readiness(self.vehicles,ego['s'],sc.elapsed,snapshot.frame)
                    sc.tick(dt,driving,speed,gap)
                    if getattr(sc,'study',None):sc.study.tick(dt,driving)
                    elapsed=sc.elapsed
                    fog=self.profile=='fog'
                    if fog and abs(fog_density(elapsed)-last_weather)>1:
                        weather=self.world.get_weather();weather.fog_density=fog_density(elapsed)
                        weather.fog_distance=0.;weather.fog_falloff=.1;self.world.set_weather(weather);last_weather=weather.fog_density
                    target=30.+(3.*math.sin(elapsed/5.5) if self.profile=='congestion' else 0.)
                    if fog:target=30.-15.*fog_density(elapsed)/99.
                    lead['speed']=target
                    experiment=getattr(self,'experiment_spec',None)
                    practice=bool(experiment and experiment['practice'])
                    close_parameters=close_trial_following(self.profile,practice)
                    s1_ego=self.profile=='congestion' and not practice
                    damping=dict(closing_gain=vehicle_following.EGO_CLOSING_GAIN,
                                 closing_deadband=vehicle_following.EGO_CLOSING_DEADBAND) if s1_ego else {}
                    if self.profile in ('congestion','night'):
                        lead['speed'],requested_offset=lead_targets(self.profile,elapsed,practice,elapsed<sc.settle_until)
                        if self.profile=='congestion' and lead.get('late_entry'):lead['speed'],requested_offset=s1_lead_arrival.target(elapsed)
                        if self.profile=='night':
                            requested_offset*=self.route.sustained_weave_factor(lead['s'])
                            if self.lead_regroup and self.lead_regroup.waiting:requested_offset=0.
                            lp,ly=self.route.sample(lead['s']);lt=snapshot.find(lead['actor'].id).get_transform()
                            actual_offset=(lt.location.x-lp[0])*-math.sin(ly)+(lt.location.y-lp[1])*math.cos(ly)
                            neighbors=[]
                            for other in self.vehicles:
                                if other is lead or other.get('staged_fast') or other.get('staged_intro'):continue
                                body=snapshot.find(other['actor'].id)
                                if body is None:continue
                                p,y=self.route.sample(other['s']);tr=body.get_transform()
                                off=(tr.location.x-p[0])*-math.sin(y)+(tr.location.y-p[1])*math.cos(y)
                                neighbors.append((route_gap(self.route,other['s'],lead['s']),off,other['extent'].x+lead['extent'].x,other['extent'].y))
                            requested_offset=clear_lateral_target(actual_offset,requested_offset,lead['extent'].y,neighbors)
                        lead['offset']=limited_offset(lead['offset'],requested_offset,dt if driving else 0.,rate=.85 if self.profile=='night' else .5)
                        target=lead['speed']
                        if not practice and getattr(getattr(sc,'study',None),'phase','idle')=='idle' and not getattr(getattr(sc,'study',None),'action',None):
                            sc.desired_gap=following_gap(self.profile,elapsed)
                    lead_speed=snapshot.find(lead['actor'].id).get_velocity().length()*3.6
                    ego['speed']=safe_following_speed(speed/3.6,lead_speed/3.6,gap,sc.desired_gap,cruise_speed(self.profile,practice)/3.6,**close_parameters,**damping)*3.6 if lead_present else cruise_speed(self.profile,practice)
                    if trial_stop_due(elapsed,sc.outcome.phase,getattr(getattr(sc,'study',None),'phase','idle')):ego['speed']=0.
                    ego['offset']=0.
                    if getattr(sc,'study',None):ego['speed'],ego['offset']=sc.study.targets(ego['speed'],ego['offset'])
                    if self.profile=='congestion' and driving and not practice and not self.dense_arrival_started and elapsed>=sc.ONSET_SECONDS:
                        self.activate_dense_arrival(snapshot,speed)
                    controls=[];traffic_alignment=[]
                    planned_at=time.perf_counter()
                    # Leave the visible corridor before waiting for a rear slot.
                    # Otherwise outbound cars brake for a distant bend and send
                    # that braking wave back through the visible fast column.
                    if driving and self.profile=='congestion':
                        for item in self.vehicles:
                            if item['role']=='fast' and not item.get('staged_intro') and not item.get('staged_fast') and item['s']-ego['s']>FAST_FRONT:
                                item['actor'].set_simulate_physics(False)
                                item['actor'].set_transform(carla.Transform(carla.Location(z=-1000.)))
                                item['staged_fast']=True;item['waiting_since']=elapsed
                                reset_return(item)
                    passing_count=sum(bool(v.get('passing_flow')) for v in self.vehicles)
                    passing_positions={v['actor'].id:v['s'] for v in self.vehicles if v.get('passing_flow') and not v.get('staged_fast') and not v.get('staged_intro') and (self.profile!='congestion' or v.get('merge_progress',0.)<.25)}
                    current={}
                    for v in self.vehicles:
                        if v.get('staged_intro') or v.get('staged_fast') or snapshot.frame<=v.get('recycle_until_frame',-1):
                            current[v['actor'].id]=(v.get('entry_speed',0.),v['offset']);continue
                        av=snapshot.find(v['actor'].id);at=av.get_transform();cp,cy=self.route.sample(v['s'])
                        current[v['actor'].id]=(av.get_velocity().length(),(at.location.x-cp[0])*-math.sin(cy)+(at.location.y-cp[1])*math.cos(cy))
                    if self.profile=='congestion':
                        waiting=[v for v in self.vehicles if v.get('staged_fast')]
                        release_candidate=min(waiting,key=lambda v:v['waiting_since'])['actor'].id if waiting else None
                        entry_speed=curve_speed_limit(self.route,ego['s']-self.passing_release.rear,-self.route.width,92.)/3.6
                        release_closing=max(entry_speed,current[self.passing_release.last_id][0])-current[ego['actor'].id][0]
                    if self.profile=='congestion':
                        study=getattr(sc,'study',None)
                        allow_merge=lead_present and elapsed>=sc.ONSET_SECONDS and getattr(study,'phase','idle')=='idle' and not getattr(study,'action',None)
                        update_merges(self.route,self.vehicles,current,lead,dt,driving,allow_merge,sc.log)
                    truck_positions={lane:{v['actor'].id:v['s'] for v in self.vehicles if v['role']=='truck' and v['formation_lane']==lane and not v.get('staged_intro')} for lane in (1,2)} if self.profile=='congestion' else {}
                    truck_candidates={lane:self.truck_releases[lane].candidate(positions,ego['s']) for lane,positions in truck_positions.items()}
                    # A dense column anticipates its leading vehicles' bends
                    # together, rather than propagating a late braking wave.
                    truck_curve_caps={lane:min((curve_speed_limit(self.route,s,lane*self.route.width,52.) for s in positions.values()),default=52.) for lane,positions in truck_positions.items()}
                    truck_members={lane:[(v['s'],current[v['actor'].id][0],v['extent'].x) for v in self.vehicles if v['actor'].id in positions and snapshot.frame>v.get('recycle_until_frame',-1)] for lane,positions in truck_positions.items()}
                    for j,item in enumerate(self.vehicles):
                        if item.get('staged_intro') or snapshot.frame<=item.get('recycle_until_frame',-1):continue
                        if item.get('passing_flow') or item['role']=='truck':
                            if snapshot.frame<=item.get('recycle_until_frame',-1):continue
                            if item.get('staged_fast') and item['actor'].id!=release_candidate:continue
                            large=item['role']=='truck'
                            lane=item.get('formation_lane')
                            kph=large_vehicle_speed(lane,item['flow_index'],elapsed) if large else passing_speed(item.get('flow_index',0),elapsed,self.profile)
                            kph=varied_speed(item,kph,elapsed) if self.profile=='congestion' else kph
                            if large:kph=min(kph,truck_curve_caps[lane])
                            positions=truck_positions[lane] if large else passing_positions
                            item['speed']=kph
                            if driving:
                                others=[s for actor,s in positions.items() if actor!=item['actor'].id]
                                destination=None
                                if elapsed>=sc.ONSET_SECONDS or (not large and self.profile=='congestion'):
                                    if large and item['actor'].id==truck_candidates[lane]:
                                        flow=self.truck_releases[lane]
                                        destination=flow.destination(item['s'],ego['s'],others,positions.get(flow.last_id),0.)
                                    elif not large and self.profile=='congestion' and item['actor'].id==release_candidate:
                                        destination=self.passing_release.destination(ego['s']+FAST_FRONT+1.,ego['s'],others,passing_positions.get(self.passing_release.last_id),release_closing)
                                    elif self.profile!='congestion':destination=recycle_destination(item['s'],ego['s'],passing_count,others,spacing=100. if self.profile=='night' else 70.,rear=120.)
                                if destination is not None:
                                    xyz,a=self.route.sample(destination,item['offset'])
                                    pose=carla.Transform(carla.Location(x=float(xyz[0]),y=float(xyz[1]),z=float(xyz[2]+item['rest_z'])),carla.Rotation(yaw=math.degrees(a)))
                                    # Reset velocity/control together outside the view.
                                    # A previous handbrake/turn must not survive a recycle.
                                    nearby=[other for other in self.vehicles if other is not item and other['actor'].id in positions and 0<other['s']-destination<45.]
                                    insertion_speed=curve_speed_limit(self.route,destination,item['offset'],kph)/3.6 if self.profile=='congestion' else min(kph/3.6,current[item['actor'].id][0])
                                    if nearby:insertion_speed=min(insertion_speed,current[min(nearby,key=lambda other:other['s'])['actor'].id][0])
                                    if entry_slot_clear(self.route,item,destination,item['offset'],insertion_speed,self.vehicles,current):
                                        item['actor'].apply_control(carla.VehicleControl(throttle=0.,brake=0.,steer=0.,hand_brake=False))
                                        item['actor'].set_transform(pose)
                                        if item.get('staged_fast'):
                                            item['actor'].set_simulate_physics(True);item['staged_fast']=False
                                        item['actor'].set_target_angular_velocity(carla.Vector3D())
                                        item['actor'].set_target_velocity(carla.Vector3D(x=math.cos(a)*insertion_speed,y=math.sin(a)*insertion_speed))
                                        item['s']=destination;item['steer']=0.;item['acc']=0.;item['command_speed']=insertion_speed
                                        positions[item['actor'].id]=destination
                                        if large:self.truck_releases[lane].released(item['actor'].id)
                                        elif self.profile=='congestion':self.passing_release.released(item['actor'].id)
                                        item['recycle_count']=item.get('recycle_count',0)+1
                                        item['recycle_until_frame']=snapshot.frame+3
                                        continue
                            if item.get('staged_fast'):continue
                        if self.profile=='congestion' and item['role']=='ambient':
                            item['speed']=varied_speed(item,item['free_speed_kph'],elapsed)
                        item['speed']=curve_speed_limit(self.route,item['s'],item['offset'],item['speed'])
                        actor=item['actor'];actor_snapshot=snapshot.find(actor.id)
                        tr=actor_snapshot.get_transform();v=actor_snapshot.get_velocity().length()
                        traffic_alignment.append(dict(tracking_alignment(self.route,item,tr),s_m=round(item['s'],2),speed_kph=round(v*3.6,2),recycles=item.get('recycle_count',0)))
                        preview=(lambda ahead:sc.study.steering_offset(ahead,item['offset'])) if j==0 and getattr(sc,'study',None) else None
                        steer=steering(self.route,item['s'],item['offset'],tr,v,item['geometry'],offset_profile=preview)
                        item['steer']+=max(-dt*1.5,min(dt*1.5,steer-item['steer']))
                        target_mps=item['speed']/3.6;emergency=False;bumper_gap=None;column_brake=False
                        # Every vehicle, including background traffic, follows a
                        # slower/standing leader rather than driving through it.
                        my_offset=current[actor.id][1]
                        candidates=[other for other in self.vehicles if other is not item and not other.get('staged_fast') and not other.get('staged_intro') and 0<route_gap(self.route,other['s'],item['s'])<110. and abs(current[other['actor'].id][1]-my_offset)<item['extent'].y+other['extent'].y+.25]
                        if candidates:
                            ahead=min(candidates,key=lambda other:route_gap(self.route,other['s'],item['s']))
                            bumper_gap=route_gap(self.route,ahead['s'],item['s'])-ahead['extent'].x-item['extent'].x
                            front_speed=current[ahead['actor'].id][0]
                            near_lead=j==0 and ahead['role']=='lead' and bool(close_parameters)
                            convoy=item['role']=='truck' and ahead['role']=='truck' and item['formation_lane']==ahead['formation_lane']
                            follow_parameters=close_parameters if near_lead else dict(reaction=.2,minimum_gap=2.5) if convoy else {}
                            target_mps=safe_following_speed(v,front_speed,bumper_gap,sc.desired_gap if j==0 else item.get('traffic_gap_m',5. if item['role']=='truck' else 6.),target_mps,**follow_parameters,**(damping if j==0 else {}))
                            emergency=imminent_contact(v,front_speed,bumper_gap,minimum_gap=.4,horizon=.4) if near_lead else imminent_contact(v,front_speed,bumper_gap)
                        if not item.get('natural_flow') and (item['role']=='truck' or (item['role']=='fast' and not (getattr(getattr(sc,'study',None),'action',None) in ('merge','pass') and getattr(getattr(sc,'study',None),'phase','idle') in ('applying','observing')))):
                            rear=[other for other in self.vehicles if other is not item and other['actor'].id in positions and 0<item['s']-other['s']<70.]
                            if rear:
                                follower=max(rear,key=lambda other:other['s'])
                                target_mps=convoy_speed(target_mps,current[follower['actor'].id][0],item['s']-follower['s'],elapsed) if item['role']=='truck' else paced_speed(target_mps,current[follower['actor'].id][0],item['s']-follower['s'])
                        if item['role']=='truck' and self.profile=='congestion':
                            ceiling,column_brake=convoy_limits(truck_members[item['formation_lane']],item['s'])
                            target_mps=min(target_mps,ceiling)
                            emergency=emergency or column_brake
                        signal_decision=None;regroup_decision=None
                        if j==0 and self.ego_signals:
                            front_extent=max(0.,item['box'].location.x+item['extent'].x)
                            signal_decision=self.ego_signals.update(item['s'],my_offset,item['offset'],v,front_extent,driving)
                            target_mps,emergency=cap_command(target_mps,emergency,signal_decision)
                            self.state['ego_traffic_signal']=signal_decision
                        elif j==1 and self.profile=='night' and self.lead_signals:
                            front_extent=max(0.,item['box'].location.x+item['extent'].x)
                            signal_decision=self.lead_signals.update(item['s'],my_offset,item['offset'],v,front_extent,driving)
                            target_mps,emergency=cap_command(target_mps,emergency,signal_decision)
                            self.state['lead_traffic_signal']=signal_decision
                            study=getattr(sc,'study',None)
                            allow_regroup=getattr(study,'phase','idle')=='idle' and not getattr(study,'action',None)
                            regroup_decision=self.lead_regroup.update(item['s'],ego['s'],v,speed/3.6,
                                item['extent'].x+ego['extent'].x,sc.desired_gap,
                                self.state.get('ego_traffic_signal'),driving,allow_regroup)
                            target_mps,emergency=cap_command(target_mps,emergency,regroup_decision)
                            self.state['lead_regroup']=regroup_decision
                        if j==0 and s1_ego and not lead_present and target_mps>=89.9/3.6:
                            throttle,brake,item['command_speed'],item['cruise_integral']=s1_cruise_control.control(v,target_mps,item.get('command_speed',v),dt,item.get('pedals',(0.,0.)),item.get('cruise_integral',0.),emergency,driving)
                            item['pedals']=(throttle,brake)
                        elif j==0 and s1_ego and vehicle_following.EGO_PEDAL_SMOOTHING:
                            item['cruise_integral']=0.
                            throttle,brake,item['command_speed']=vehicle_following.smooth_longitudinal(
                                v,target_mps,item.get('command_speed',v),dt,item.get('pedals',(0.,0.)),emergency,driving)
                            item['pedals']=(throttle,brake)
                        else:
                            throttle,brake,item['command_speed']=longitudinal(v,target_mps,item.get('command_speed',v),dt,emergency,driving)
                        if (signal_decision and signal_decision['hold']) or (regroup_decision and regroup_decision['hold']):
                            throttle,brake,item['command_speed']=0.,1.,0.
                        traffic_alignment[-1].update(control_target_kph=round(target_mps*3.6,2),following_gap_m=round(bumper_gap,3) if bumper_gap is not None else None,brake=round(brake,3),throttle=round(throttle,3),ramped_target_kph=round(item['command_speed']*3.6,2),column_brake=column_brake)
                        if item['role']=='truck' and brake==0.:throttle=min(.9,throttle*1.3)
                        controls.append(carla.command.ApplyVehicleControl(actor.id,carla.VehicleControl(
                            throttle=throttle,brake=brake,steer=item['steer'],hand_brake=not driving and v<.2)))
                        lights=carla.VehicleLightState.Position|carla.VehicleLightState.LowBeam
                        if brake>.05:lights|=carla.VehicleLightState.Brake
                        if item.get('natural_flow') and 0.<item.get('merge_progress',0.)<1.:lights|=carla.VehicleLightState.RightBlinker
                        if j==0 and sc.highbeam_on:lights|=carla.VehicleLightState.HighBeam
                        if j==0 and driving and getattr(sc,'study',None) and sc.study.turn_signal()=='left':lights|=carla.VehicleLightState.LeftBlinker
                        if item.get('light_state')!=int(lights):
                            controls.append(carla.command.SetVehicleLightState(actor.id,carla.VehicleLightState(lights)))
                            item['light_state']=int(lights)
                    self.client.apply_batch(controls)
                    if self.profile=='congestion' and (sc.highbeam_on or self.beam_panels and self.beam_panels[-1][1] is not None):
                        from native_beam import rear_panel
                        lead_snapshot=snapshot.find(lead['actor'].id)
                        panel=rear_panel(lead_snapshot.get_transform(),lead['box']) if sc.highbeam_on and lead_snapshot else None
                        self.beam_panels=(*self.beam_panels[-12:],(snapshot.frame+1,panel))
                    self.state.update(frame=snapshot.frame,speed_kph=round(speed,2),lane_error_m=round(error,3),
                                      profile=self.profile,physical_vehicles=len(self.vehicles),
                                      guided_background_vehicles=0,
                                      physical_passing_vehicles=sum(bool(v.get('passing_flow')) for v in self.vehicles),
                                      traffic_alignment=traffic_alignment,
                                      control_cycle_ms=round((time.perf_counter()-cycle_started)*1000,1),
                                      projection_ms=round((projected_at-cycle_started)*1000,1),
                                      tick_wait_ms=round((snapshot_at-cycle_started)*1000,1),
                                      lock_wait_ms=round((lock_at-snapshot_at)*1000,1),
                                      actor_projection_ms=round((projected_at-projection_started)*1000,1),
                                      project_timings=project_timings,
                                      planning_ms=round((planned_at-projected_at)*1000,1))
                    if elapsed-last_trace>=.5:
                        self.trace.write(json.dumps(dict(self.state,scenario=sc.public()),ensure_ascii=False)+'\n');last_trace=elapsed
                    if elapsed<last_trace:last_trace=elapsed
                    if not driving and sc.elapsed==0:
                        stable=self.state['control_cycle_ms']<250 and self.state.get('frames',0)>=10
                        if not stable:self.ready_since=None
                        elif self.ready_since is None:self.ready_since=time.monotonic()
                        self.state['departure_ready']=bool(self.ready_since is not None and time.monotonic()-self.ready_since>=3.)
            except Exception as exc:
                import traceback
                traceback.print_exc()
                self.state.update(phase='error',error=str(exc),mode='paused');self.command['mode']='paused'
                if self.motion:
                    try:self.motion.detach()
                    except Exception:traceback.print_exc()
                # Keep native actors braked on a controller error.
                for v in self.vehicles:
                    try:v['actor'].apply_control(carla.VehicleControl(brake=1,hand_brake=True))
                    except RuntimeError:pass
                if self.pedestrian:
                    try:self.pedestrian.actor.apply_control(carla.WalkerControl(speed=0.))
                    except RuntimeError:pass
                time.sleep(.5)
        self.clear_actors();self.trace.close()
        if self.motion:self.motion.close()

    def update_cargo(self,dt,driving,snapshot,error):
        sc=self.scenario;ego=self.vehicles[0];truck=self.vehicles[1]
        tr=self.ego.get_transform();velocity=self.ego.get_velocity().length()
        tt=truck['actor'].get_transform()
        truck['s'],_=self.route.project([tt.location.x,tt.location.y],truck['s'])
        centre,yaw=self.route.sample(self.ego_s)
        offset=(tr.location.x-centre[0])*-math.sin(yaw)+(tr.location.y-centre[1])*math.cos(yaw)
        self.cargo.stage(truck['actor'],sc.elapsed)
        sc.truck_gap=truck['s']-self.ego_s-truck['extent'].x-ego['extent'].x
        if driving and not sc.onset and sc.elapsed>=sc.ONSET_SECONDS:
            self.cargo.release(truck['actor'],truck['s'],sc)
        distance,right,height=self.cargo.observation(self.ego_s)
        clear=left_lane_clear(self)
        sc.tick_cargo(dt,driving,velocity*3.6,distance,offset,clear,right,height)
        if getattr(sc,'study',None):sc.study.tick(dt,driving)
        if sc.zoom_requested and not sc.zoom_applied and velocity<.14:
            if not self.rig:self.make_camera(self.state['quality'])
            sc.zoom_applied=True
            sc.log('cargo_camera_zoom_applied',fov_deg=self.rig.config['fov'] if self.rig else 55,
                   inspection_fov_deg=55,mode='digital_inspection' if self.rig else 'camera_fov')
        target,lateral=sc.target()
        if getattr(sc,'study',None):target,lateral=sc.study.targets(target,lateral)
        if not sc.onset:target=following_speed(truck['actor'].get_velocity().length()*3.6,sc.truck_gap)
        controls=[]
        for item,kph,off in ((ego,target,lateral),(truck,25.,0.)):
            actor=item['actor'];at=actor.get_transform();v=actor.get_velocity().length()
            steer=steering(self.route,item['s'],off,at,v,item['geometry'])
            item['steer']+=max(-dt*1.2,min(dt*1.2,steer-item['steer']))
            difference=kph/3.6-v
            throttle=max(0.,min(.5,.18+.3*difference)) if difference>0 else 0.
            brake=max(0.,min(1.,-difference*.55)) if difference<0 else 0.
            if kph<.1 or not driving:throttle,brake=0.,1.
            controls.append(carla.command.ApplyVehicleControl(actor.id,carla.VehicleControl(
                throttle=throttle,brake=brake,steer=item['steer'],hand_brake=v<.12 and (not driving or kph<.1))))
        self.client.apply_batch(controls)
        if self.cargo.actor:
            # Physics pauses too; elapsed/event clocks never advance while paused.
            self.cargo.set_running(driving)
        self.state.update(frame=snapshot.frame,speed_kph=round(velocity*3.6,2),lane_error_m=round(error,3),
                          profile='cargo',physical_vehicles=2,physical_props=len(self.cargo.supports)+(1 if self.cargo.actor else 0),
                          physical_pedestrians=0,lateral_offset_m=round(offset,3),vehicle_target_kph=target)
        if snapshot.frame%15==0:self.trace.write(json.dumps(dict(self.state,scenario=sc.public()),ensure_ascii=False)+'\n')

    def update_yield(self,dt,driving,snapshot,error):
        sc=self.scenario;item=self.vehicles[0];actor=self.ego
        velocity=actor.get_velocity().length();speed=velocity*3.6
        sc.tick_yield(dt,driving,speed,self.ego_s,self.pedestrian.offset())
        if getattr(sc,'study',None):sc.study.tick(dt,driving)
        self.pedestrian.update(sc,driving)
        # Actual actor position gates release, independently of animation time.
        safe=self.pedestrian.cleared()
        target=sc.target_speed();lateral=0.
        if getattr(sc,'study',None):target,lateral=sc.study.targets(target,lateral)
        if sc.phase in ('resume','finishing','complete') and not safe:target=0.
        preview=(lambda ahead:sc.study.steering_offset(ahead,lateral)) if getattr(sc,'study',None) else None
        steer=steering(self.route,self.ego_s,lateral,actor.get_transform(),velocity,item['geometry'],offset_profile=preview)
        item['steer']+=max(-dt*1.5,min(dt*1.5,steer-item['steer']))
        difference=target/3.6-velocity
        throttle=max(0,min(.45,.2+.28*difference)) if difference>0 else 0.
        brake=max(0,min(.8,-difference*.5)) if difference<0 else 0.
        if target<.1 or not driving:throttle,brake=0.,1.
        actor.apply_control(carla.VehicleControl(throttle=throttle,brake=brake,steer=item['steer'],hand_brake=velocity<.15 and (not driving or target<.1)))
        lights=carla.VehicleLightState.Position|carla.VehicleLightState.LowBeam
        if sc.public()['high_beam']['on']:lights|=carla.VehicleLightState.HighBeam
        actor.set_light_state(carla.VehicleLightState(lights))
        self.state.update(frame=snapshot.frame,speed_kph=round(speed,2),lane_error_m=round(error,3),
                          profile='yield',physical_vehicles=1,physical_pedestrians=1,
                          pedestrian_clear=safe,vehicle_target_kph=target)
        if snapshot.frame%15==0:self.trace.write(json.dumps(dict(self.state,scenario=sc.public()),ensure_ascii=False)+'\n')

    def update_context(self,dt,driving,snapshot,error):
        sc=self.scenario;item=self.vehicles[0];tr=self.ego.get_transform();velocity=self.ego.get_velocity().length()
        centre,yaw=self.route.sample(self.ego_s)
        offset=(tr.location.x-centre[0])*-math.sin(yaw)+(tr.location.y-centre[1])*math.cos(yaw)
        wp=self.road_map.get_waypoint(tr.location,project_to_road=False,lane_type=carla.LaneType.Any)
        safe=bool(wp and wp.lane_type in (carla.LaneType.Shoulder,carla.LaneType.Parking))
        clear=self.pedestrian.cleared(self.ego) if self.pedestrian else False
        sc.tick_context(dt,driving,velocity*3.6,self.ego_s,offset,clear,safe)
        if getattr(sc,'study',None):sc.study.tick(dt,driving)
        if self.pedestrian:self.pedestrian.update(sc,driving)
        target,lateral=sc.target()
        if getattr(sc,'study',None):target,lateral=sc.study.targets(target,lateral)
        preview=(lambda ahead:sc.study.steering_offset(ahead,lateral)) if getattr(sc,'study',None) else None
        steer=steering(self.route,self.ego_s,lateral,tr,velocity,item['geometry'],offset_profile=preview)
        item['steer']+=max(-dt*1.2,min(dt*1.2,steer-item['steer']))
        difference=target/3.6-velocity
        throttle=max(0,min(.45,.2+.28*difference)) if difference>0 else 0.
        brake=max(0,min(.8,-difference*.45)) if difference<0 else 0.
        if target<.1 or not driving:throttle,brake=0.,1.
        self.ego.apply_control(carla.VehicleControl(throttle=throttle,brake=brake,steer=item['steer'],hand_brake=velocity<.15 and (not driving or target<.1)))
        self.state.update(frame=snapshot.frame,speed_kph=round(velocity*3.6,2),lane_error_m=round(error,3),
                          profile=self.profile,physical_vehicles=1,physical_pedestrians=1 if self.pedestrian else 0,
                          lateral_offset_m=round(offset,3),vehicle_target_kph=target)
        if snapshot.frame%15==0:self.trace.write(json.dumps(dict(self.state,scenario=sc.public()),ensure_ascii=False)+'\n')


def nav_js():
    js=(ROOT/'navigation.js').read_text(encoding='utf-8')
    js=js.replace("location.assign('http://127.0.0.1:8775/')","location.assign('/')")
    return js.encode('utf-8')


def native_navigation_html(midterm=False):
    html=navigation_html().decode('utf-8')
    # The small low-poly HMI need not compete with the CARLA road camera at 60Hz.
    html=html.replace('Math.min(devicePixelRatio,2)','Math.min(devicePixelRatio,1)')
    html=html.replace('function animate(now){requestAnimationFrame(animate);',
                      'function animate(now){requestAnimationFrame(animate);if(now-last<1000/24)return;')
    html=html.replace("item.kind==='pedestrian'?personMesh():carMesh", "item.kind==='obstacle'?new THREE.Mesh(new THREE.BoxGeometry(item.width_m,.45,item.length_m),new THREE.MeshStandardMaterial({color:0xa98450,roughness:1})):item.kind==='pedestrian'?personMesh():carMesh")
    if midterm:
        html=html.replace('src="/research-events.js','src="/midterm-panel.js')
        html=html.replace('</head>','<script defer src="/exterior-sound.js"></script><script defer src="/underbody-sound.js"></script><script defer src="/scene-audio.js"></script><script defer src="/midterm-audio.js"></script><link rel="stylesheet" href="/midterm-panel.css"></head>')
        html=html.replace('</head>','<script defer src="/feedback-voice.js"></script><script defer src="/touch-hangul.js"></script><script defer src="/touch-pinyin.js"></script><script defer src="/touch-keyboard.js"></script><script defer src="/experiment-ui.js"></script><script defer src="/survey-ui.js"></script></head>')
    else:html=html.replace('</head>','<script defer src="/exterior-sound.js"></script><script defer src="/underbody-sound.js"></script><script defer src="/scene-audio.js"></script><script defer src="/city-study.js"></script><link rel="stylesheet" href="/city-study.css"></head>')
    return html.encode('utf-8')


def native_home_html():
    return (ROOT/'native_home.html').read_bytes().replace(b'<main>',b'<script src="/language.js"></script><script defer src="/participant-setup.js"></script><main>',1)


def finish_emergency(bridge,speed):
    sc=bridge.scenario
    if getattr(sc,'emergency_requested',False) and speed<.14:
        sc.emergency_requested=False;sc.completed=True;sc.completion_reason='emergency_stop'
        sc.outcome.phase='complete';sc.outcome.status='cancelled';sc.outcome.summary='비상 정지 요청으로 실험을 종료했어요.'
        if getattr(sc,'study',None):
            sc.study.phase='complete';sc.study.status='cancelled';sc.study.summary=sc.study.feedback=sc.outcome.summary
        sc.log('trial_completed',reason='emergency_stop',status='cancelled')

def handler(bridge):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def send(self,data,kind='application/json; charset=utf-8',code=200,headers=()):
            if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode('utf-8')
            self.send_response(code);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(data)))
            for name,value in headers:
                self.send_header(name,value)
            self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
        def do_GET(self):
            path=urlparse(self.path).path
            try:
                if path=='/':self.send(native_home_html(),'text/html; charset=utf-8')
                elif path=='/lab':self.send((ROOT/'lab_start.html').read_bytes(),'text/html; charset=utf-8')
                elif path=='/experiment':self.send((ROOT/'experiment.html').read_bytes(),'text/html; charset=utf-8')
                elif path=='/select':self.send((ROOT/'scenario_select.html').read_bytes(),'text/html; charset=utf-8')
                elif path in ('/touch-hangul.js','/touch-pinyin.js','/touch-keyboard.js'):
                    self.send((ROOT/path[1:].replace('-','_')).read_bytes(),'application/javascript; charset=utf-8')
                elif path=='/survey-ui.js':self.send((ROOT/'survey_ui.js').read_bytes(),'application/javascript; charset=utf-8')
                elif path=='/api/survey':
                    from survey_store import current
                    from questionnaire_flow import final_survey
                    from questionnaire_flow import read_questionnaire
                    reader=final_survey if parse_qs(urlparse(self.path).query).get('scope')==['final'] else current
                    self.send(read_questionnaire(bridge,reader))
                elif path=='/api/experiment/questionnaires':
                    from questionnaire_flow import questionnaires
                    from questionnaire_flow import read_questionnaire
                    self.send(read_questionnaire(bridge,questionnaires))
                elif path=='/api/experiment/interview-question':
                    from questionnaire_flow import interview_question
                    session_id=parse_qs(urlparse(self.path).query).get('session_id',[None])[0]
                    from questionnaire_flow import read_questionnaire
                    self.send(read_questionnaire(bridge,interview_question,session_id=session_id))
                elif path=='/admin/api/survey':
                    from survey_store import read,schema,VERSION
                    trial=parse_qs(urlparse(self.path).query).get('trial',[''])[0]
                    with bridge.research.db() as db:row=db.execute('SELECT condition FROM trials WHERE id=?',(trial,)).fetchone()
                    from questionnaire_flow import round_definition, read_round
                    record=read(bridge.research,trial)
                    if row and row['condition'] in ('AI_ON','AI_OFF'):
                        definition=round_definition(bridge.research,trial,record)
                    else:
                        definition=schema(not row or row['condition']!='A',(record or {}).get('schema_version',VERSION))
                    self.send(dict(record=record,schema=definition,interview=read_round(bridge.research,trial)))
                elif path=='/experiment-ui.js':self.send((ROOT/'experiment_ui.js').read_bytes(),'application/javascript')
                elif path.startswith('/api/stt'):
                    from stt_proxy import proxy_get
                    self.send(proxy_get(path))
                elif path=='/connection-pairing.js':self.send((ROOT/'connection_pairing.js').read_bytes(),'application/javascript; charset=utf-8')
                elif path=='/experiment-setup.js':self.send((ROOT/'experiment_setup.js').read_bytes(),'application/javascript; charset=utf-8')
                elif path=='/api/experiment/status':
                    sc=bridge.scenario
                    self.send(dict(revision=REVISION,phase=bridge.state['phase'],ready=bridge.state.get('departure_ready',False),
                        active=bool(sc and sc.elapsed>0 and not sc.completed and not bridge.state.get('drive_guard')),
                        completed=bool(sc and sc.completed),session=sc.session if sc else None,elapsed_s=sc.elapsed if sc else 0.,
                        experiment_index=(getattr(bridge,'experiment_spec',None) or {}).get('index'),
                        recording=bool(sc and getattr(sc,'research_participant_id',None)),participant=bridge.research.current_participant(),
                        sync=bridge.research.sync_status(),motion_enabled=bool((bridge.state.get('motion') or {}).get('enabled')),
                        error=bridge.state.get('error'),guard=bridge.state.get('drive_guard')))
                elif path=='/admin':self.send((ROOT/'research_admin.html').read_bytes(),'text/html; charset=utf-8')
                elif path=='/admin/api/trials':self.send(bridge.research.list(parse_qs(urlparse(self.path).query).get('q',[''])[0]))
                elif path=='/admin/api/events':self.send(bridge.research.detail(parse_qs(urlparse(self.path).query).get('trial',[''])[0]))
                elif path=='/admin/export':self.send(bridge.research.export_csv(parse_qs(urlparse(self.path).query).get('kind',['trials'])[0]),'text/csv; charset=utf-8')
                elif path=='/api/participant/current':self.send(dict(participant=bridge.research.current_participant()))
                elif path=='/participant-setup.js':self.send((ROOT/'participant_setup.js').read_bytes(),'application/javascript')
                elif path=='/feedback-voice.js':self.send((ROOT/'feedback_voice.js').read_bytes(),'application/javascript')
                elif path=='/api/research-voice':
                    from research_voice import catalog
                    self.send(catalog(parse_qs(urlparse(self.path).query).get('lang',['ko'])[0]))
                elif path.startswith('/api/research-audio/'):
                    from research_voice import audio_path as response_audio
                    self.send(response_audio(path.removeprefix('/api/research-audio/').removesuffix('.wav')).read_bytes(),'audio/wav')
                elif path=='/api/language/zh':
                    from chinese_locale import catalog
                    self.send(catalog())
                elif path.startswith('/api/chinese-audio/'):
                    from research_voice import audio_path as chinese_audio,ALIASES
                    key=path.removeprefix('/api/chinese-audio/').removesuffix('.wav')
                    self.send(chinese_audio('zh_scene_'+ALIASES.get(key,key)).read_bytes(),'audio/wav')
                elif path=='/navigation':self.send(native_navigation_html(bridge.presentation=='midterm'),'text/html; charset=utf-8')
                elif path=='/navigation/classic':self.send(native_navigation_html(),'text/html; charset=utf-8')
                elif path in ('/midterm-panel.js','/midterm-panel.css'):
                    self.send((ROOT/('midterm_panel.js' if path.endswith('.js') else 'midterm_panel.css')).read_bytes(),'application/javascript; charset=utf-8' if path.endswith('.js') else 'text/css; charset=utf-8')
                elif path=='/midterm-audio.js':self.send((ROOT/'midterm_audio.js').read_bytes(),'application/javascript; charset=utf-8')
                elif path.startswith('/ui-assets/') and path.endswith('.svg'):
                    name=path.removeprefix('/ui-assets/')
                    if Path(name).name!=name:raise ValueError('Invalid asset')
                    self.send((ROOT/'ui_assets'/name).read_bytes(),'image/svg+xml')
                elif path=='/state':self.send(dict(bridge.state,scenario=bridge.scenario.public() if bridge.scenario else None))
                elif path=='/api/state':self.send(bridge.navigation.state())
                elif path=='/api/atlas':self.send(bridge.navigation.atlas())
                elif path=='/api/library':self.send({'tracks':music_library()})
                elif path=='/api/cabin-audio':
                    from cabin_recording import catalog
                    self.send(catalog())
                elif path in ('/api/cabin-audio/drive.mp3','/api/cabin-audio/highway.mp3'):
                    from cabin_recording import stream
                    stream(self,highway=urlparse(self.path).path.endswith('/highway.mp3'))
                elif path.startswith('/media/'):stream_music(self,path.removeprefix('/media/'))
                elif path=='/api/reply':
                    q=parse_qs(urlparse(self.path).query);self.send(bridge.navigation.reply(q.get('session',[''])[0],q.get('id',[''])[0]))
                elif path.startswith('/api/narration/audio/'):
                    key=path.removeprefix('/api/narration/audio/').removesuffix('.wav')
                    self.send((city_audio_path(key) if key.startswith('city_') else pedestrian_audio_path(key) if key in ('yield','yield_notice') else audio_path(key)).read_bytes(),'audio/wav')
                elif path=='/nurec-nav.js':self.send(nav_js(),'application/javascript; charset=utf-8')
                elif path=='/pedestrian-ui.js':self.send((ROOT/'pedestrian_ui.js').read_bytes(),'application/javascript; charset=utf-8')
                elif path=='/city-study.css':self.send((ROOT/'city_study.css').read_bytes(),'text/css; charset=utf-8')
                elif path=='/city-study.js':self.send((ROOT/'city_study.js').read_bytes(),'application/javascript; charset=utf-8')
                elif path=='/exterior-sound.js':self.send((ROOT/'exterior_sound.js').read_bytes(),'application/javascript; charset=utf-8')
                elif path=='/underbody-sound.js':self.send((ROOT/'underbody_sound.js').read_bytes(),'application/javascript; charset=utf-8')
                elif path=='/research-events.js':
                    self.send((ROOT/'hongik_panel.js').read_bytes().replace(b'http://127.0.0.1:8775/',b'/').replace(b'|normal|complete)',b'|normal|complete|yield|city_yield|city_carpool|city_rattle)'),'application/javascript; charset=utf-8')
                elif path=='/drive':
                    self.send((ROOT/'drive.html').read_bytes().replace('NuRec'.encode(),b'CARLA RGB'),'text/html; charset=utf-8')
                elif path=='/frame.jpg':
                    if bridge.jpeg:
                        data=bridge.jpeg
                        if getattr(bridge,'rig',None) and bridge.profile=='cargo' and bridge.scenario.zoom_applied:
                            from lab_capture import inspection_jpeg
                            data=inspection_jpeg(data,bridge.rig.config['fov'])
                        self.send(data,'image/jpeg')
                    else:self.send_error(503)
                elif path=='/rig/bundle':
                    if not bridge.rig:self.send_error(409);return
                    params=parse_qs(urlparse(self.path).query);rig=bridge.rig
                    after=int(params.get('after',['-1'])[0]) if params.get('token',[''])[0]==rig.frames.token else -1
                    frame,data=rig.frames.after(after)
                    from rig_indicator import pass_requested
                    scenario=bridge.scenario
                    study=getattr(scenario,'study',None)
                    signal=pass_requested(bridge.state.get('mode'),scenario,study)
                    if params.get('speaker')==['1'] and self.client_address[0]=='127.0.0.1':
                        bridge.rig_speaker_seen=time.monotonic()
                    headers=(('X-Pass-Indicator','1' if signal else '0'),)
                    self.send(data or b'','application/zip',200 if data else 204,headers)
                elif path=='/stream':
                    self.send_response(200);self.send_header('Content-Type','multipart/x-mixed-replace; boundary=frame')
                    self.send_header('Cache-Control','no-store');self.end_headers();last=-1
                    while not bridge.stop.is_set():
                        with bridge.frame_event:
                            bridge.frame_event.wait_for(lambda:bridge.frame_id!=last or bridge.stop.is_set(),3.)
                            data,last=bridge.jpeg,bridge.frame_id
                        if data:
                            self.wfile.write(b'--frame\r\nContent-Type: image/jpeg\r\nContent-Length: '+str(len(data)).encode()+b'\r\n\r\n'+data+b'\r\n');self.wfile.flush()
                else:
                    asset=static_asset(path)
                    if asset:self.send(asset[0],asset[1])
                    else:self.send_error(404)
            except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
            except Exception as exc:self.send({'error':str(exc)},code=503)
        def do_POST(self):
            if self.headers.get('Origin') not in (None,f'http://127.0.0.1:{PORT}',f'http://localhost:{PORT}'):
                self.send_error(403);return
            try:
                parsed=urlparse(self.path);path=parsed.path
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=(3000000 if path=='/api/stt/transcribe' else 65536 if path in ('/api/survey','/api/ux-events','/api/experiment/questionnaires') else 4096):raise ValueError('Invalid request size')
                body=json.loads(self.rfile.read(size))
                if not isinstance(body,dict):raise ValueError('Invalid request')
                if self.path.startswith('/api/stt/'):
                    from stt_proxy import proxy_post
                    self.send(proxy_post(self.path,body,bridge))
                elif self.path=='/api/ux-events':
                    from ux_recording import capture_request
                    self.send(capture_request(bridge,body))
                elif path=='/api/survey':
                    from survey_store import current
                    from questionnaire_flow import final_survey
                    with bridge.lock:
                        self.send(final_survey(bridge,body) if parse_qs(parsed.query).get('scope')==['final'] else current(bridge,body))
                elif path=='/api/experiment/questionnaires':
                    from questionnaire_flow import questionnaires
                    with bridge.lock:self.send(questionnaires(bridge,body))
                elif path=='/api/experiment/interview-question':
                    from questionnaire_flow import interview_question
                    with bridge.lock:self.send(interview_question(bridge,body))
                elif self.path=='/api/emergency/end':
                    with bridge.lock:
                        sc=bridge.scenario
                        if not sc or body.get('session_id')!=sc.session:raise ValueError('현재 주행에서 다시 요청해 주세요.')
                        bridge.command['mode']='paused'
                        if not sc.completed:
                            sc.emergency_requested=True
                            if getattr(sc,'study',None) and getattr(sc.study,'protocol',None):sc.study.protocol.stop_watch()
                            sc.log('emergency_stop_confirmed')
                            finish_emergency(bridge,bridge.ego.get_velocity().length())
                    self.send({'accepted':True})
                elif self.path=='/api/experiment/request':
                    from experiment_api import request
                    self.send(request(bridge,body))
                elif self.path=='/api/experiment/end':
                    with bridge.lock:
                        study=getattr(bridge.scenario,'study',None)
                        if not study or not getattr(study,'protocol',None):raise ValueError('실험 회차를 먼저 준비해 주세요.')
                        if body.get('session_id')!=bridge.scenario.session:raise ValueError('현재 회차에서 다시 요청해 주세요.')
                        if bridge.command.get('mode')!='auto' and bridge.ego.get_velocity().length()>=.14:raise ValueError('차량이 완전히 정차한 뒤 다시 중단해 주세요.')
                        study.protocol.stop_watch();study.action='moderator_end';study.phase='stopping';study.status='cancelled'
                        study.summary=study.feedback='진행자가 회차를 중단해 차량을 정차하고 있어요.'
                        bridge.scenario.log('experiment_moderator_end')
                        if bridge.command.get('mode')!='auto':
                            study.phase='complete';bridge.scenario.completed=True;bridge.scenario.completion_reason='moderator_end'
                            bridge.scenario.log('trial_completed',reason='moderator_end',status='cancelled')
                    self.send({'accepted':True})
                elif self.path in ('/api/participant','/api/participant/clear'):
                    with bridge.lock:
                        if bridge.scenario and bridge.scenario.elapsed>0 and not bridge.scenario.completed:raise ValueError('현재 주행이 끝난 뒤 참가자를 변경해 주세요.')
                        from questionnaire_flow import reset_test
                        reset_test(bridge)
                        if self.path.endswith('/clear'):
                            bridge.research.clear_participant();participant=None
                        else:participant=bridge.research.participant(body.get('name'))
                    self.send(dict(participant=participant))
                elif self.path=='/admin/api/sync':bridge.research.changed();self.send(dict(accepted=True))
                elif self.path=='/admin/api/reset':
                    with bridge.lock:
                        if bridge.scenario and bridge.scenario.elapsed>0 and not bridge.scenario.completed:raise ValueError('현재 실험이 끝난 뒤 초기화해 주세요.')
                        self.send(bridge.research.reset(body.get('confirmation'),body.get('expected_counts')))
                elif self.path=='/admin/api/github':
                    from research_github import start
                    self.send(start(bridge.research,body.get('confirmation')))
                elif self.path=='/api/select':
                    setting=None
                    if 'experiment_index' in body:
                        from experiment_protocol import spec
                        setting=spec(body['experiment_index'],body.get('option_order',0))
                        setting['language']=body.get('language','ko')
                        setting['voice_output']=body.get('voice_output','pc')
                        if setting['language'] not in ('ko','en','zh') or setting['voice_output'] not in ('pc','tablet'):raise ValueError('Invalid participant language or audio output')
                        body.update(profile=setting['profile'],condition='B' if setting['ai_enabled'] else 'A',presentation='midterm')
                    profile=body.get('profile')
                    if profile not in PROFILES:raise ValueError('시나리오를 선택해 주세요.')
                    condition=body.get('condition','B');presentation=body.get('presentation','midterm')
                    if condition not in ('A','B') or presentation not in ('midterm','classic'):raise ValueError('Invalid presentation condition')
                    with bridge.lock:
                        if bridge.state['phase']=='preparing':raise ValueError('시나리오를 준비하고 있어요.')
                        if setting and bridge.scenario and bridge.scenario.elapsed>0 and not bridge.scenario.completed and not bridge.state.get('drive_guard'):
                            raise ValueError('현재 회차가 끝난 뒤 다음 회차를 준비해 주세요.')
                        from survey_store import pending
                        if pending(bridge):raise ValueError('주행 후 설문을 제출한 뒤 다음 회차를 선택해 주세요.')
                        bridge.experiment_spec=setting
                        bridge.condition=condition;bridge.presentation=presentation
                        bridge.language=body.get('language','ko') if body.get('language','ko') in ('ko','en','zh') else 'ko'
                        bridge.command['mode']='paused';bridge.state['phase']='preparing'
                        bridge.pending.put(('profile',profile))
                    self.send({'accepted':True})
                    if body.get('open_navigation') is True:
                        threading.Thread(target=webbrowser.open,args=('http://127.0.0.1:8774/navigation?voice=1&lang='+bridge.language,),daemon=True).start()
                elif self.path=='/api/command':self.send(bridge.navigation.command(body))
                elif self.path=='/api/shutdown':
                    if body.get('confirm')!='stop-owned-app':raise ValueError('Invalid shutdown request')
                    bridge.command['mode']='paused';self.send({'accepted':True});bridge.stop.set()
                    threading.Thread(target=self.server.shutdown,daemon=True).start()
                elif self.path=='/control':self.send(bridge.control(body))
                else:self.send_error(404)
            except (ValueError,TypeError,KeyError) as exc:self.send({'error':str(exc)},code=400)
        def do_HEAD(self):
            path=urlparse(self.path).path
            if path.startswith('/media/'):stream_music(self,path.removeprefix('/media/'),head=True)
            elif path in ('/api/cabin-audio/drive.mp3','/api/cabin-audio/highway.mp3'):
                from cabin_recording import stream
                stream(self,head=True,highway=urlparse(self.path).path.endswith('/highway.mp3'))
            else:self.send_error(404)
    return Handler


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--no-browser',action='store_true');args=parser.parse_args()
    class NativeHTTPServer(ThreadingHTTPServer):
        request_queue_size=64
    from lab_settings import enabled,settings
    quality=next(k for k,v in SIZES.items() if list(v)==settings()['render']) if enabled() else 'high'
    os.environ['HONGIK_ASYNC_RECORDS']='1'
    bridge=NativeBridge(quality);server=NativeHTTPServer(('127.0.0.1',PORT),handler(bridge))
    server.daemon_threads=True
    if not args.no_browser:webbrowser.open(f'http://127.0.0.1:{PORT}/')
    print(f'CARLA native scenario app: http://127.0.0.1:{PORT}/',flush=True)
    try:server.serve_forever()
    finally:
        bridge.stop.set();bridge.runner.join(8);bridge.research.close();server.server_close()
        from questionnaire_flow import reset_test
        reset_test(bridge)


if __name__=='__main__':main()
