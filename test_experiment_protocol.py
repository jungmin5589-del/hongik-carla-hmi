"""Protocol and request integration. These are fixtures, not live road validation."""
import tempfile,threading,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from native_carla import StudyNative,NativeNavigation
from experiment_protocol import spec,options,intent,traffic_targets
from experiment_api import request

class ProtocolTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.sc=StudyNative('night',Path(self.tmp.name)/'events.jsonl')
  self.b=NS(scenario=self.sc,profile='night',presentation='midterm',condition='B',experiment_spec=spec(4),lock=threading.RLock(),ego=None,state={},command={'mode':'auto'})
  self.sc.study.bind(self.b,'B');self.nav=NativeNavigation(self.b);self.sc.tick(31,True,35,24.);self.sc.tick(60,True,35,24.)
 def tearDown(self):self.sc.events.close();self.tmp.cleanup()
 def req(self,text,execute=False,**extra):return request(self.b,dict(session_id=self.sc.session,text=text,execute=execute,source='voice',**extra))
 def test_en_and_zh_passenger_requests(self):
  for text,action in [('Warn me if it becomes risky','notify'),('Leave more room behind the car ahead','widen'),('和前车再拉开一点距离','widen'),('安全时超车','pass')]:
   self.assertEqual(self.req(text)['action'],action)
 def test_proposal_never_executes(self):
  r=self.req('앞차랑 거리 더 넓혀 줘');self.assertEqual(r['action'],'widen');self.assertEqual(self.sc.study.phase,'idle')
  self.req('앞차랑 거리 더 넓혀 줘',True);self.assertEqual(self.sc.study.phase,'queued')
 def test_direct_request_executes_without_a_fake_dialog_exposure_timestamp(self):
  self.assertIsNone(self.sc.detail_opened)
  self.req('앞차랑 거리 더 넓혀 줘',True);self.sc.study._execute()
  self.assertEqual(self.sc.desired_gap,24.);self.assertEqual(self.sc.study.gap_goal,28.)
  self.assertEqual(self.sc.study.phase,'applying');self.assertIsNone(self.sc.detail_opened)
  self.assertFalse(self.sc.dialog_open)
 def test_stale_session_rejected(self):
  with self.assertRaises(ValueError):request(self.b,dict(session_id='old',text='경적 울려 줘',execute=True))
 def test_off_has_no_actions_or_passive_ai_copy(self):
  self.b.experiment_spec=spec(3);self.b.condition='A';self.sc.study.bind(self.b,'A')
  d=dict(connected=True,session={'navigation':{'research_event':{'narration':{'url':'secret'}}}},passive={'title':'AI state'})
  d=self.sc.study.protocol.enrich(d);self.assertFalse(d['session']['navigation']['research_event']['active']);self.assertEqual(d['passive'],{});self.assertEqual(self.nav.options(),[])
  with self.assertRaises(ValueError):self.req('경적 울려 줘',True)
 def test_practice_only_changes_display_temperature(self):
  self.b.experiment_spec=spec(0);self.sc.study.bind(self.b,'B')
  self.assertFalse(self.req('경적 울려 줘',True)['supported'])
  self.req('온도를 22도로 해 줘',True);self.assertEqual(self.sc.study.protocol.temperature,22);self.assertEqual(self.sc.horn_count,0)
 def test_practice_finishes_through_a_physical_stop(self):
  self.b.experiment_spec=spec(0);self.sc.study.bind(self.b,'B');self.sc.elapsed=120
  self.sc.study.protocol.tick(.1,True)
  self.assertEqual(self.sc.study.phase,'stopping');self.assertFalse(self.sc.completed)
  self.assertEqual(self.sc.study.targets(30.,0.)[0],0.)
 def test_maintain_and_explain_do_not_end_trial(self):
  self.req('그냥 유지할게',True);self.req('왜 이렇게 가?',True)
  self.assertEqual(self.sc.study.phase,'idle');self.assertFalse(self.sc.completed)
 def test_watch_waits_for_changed_state_and_twenty_seconds_after_notice(self):
  p=self.sc.study.protocol;self.req('위험해지면 알려 줘',True)
  self.b.vehicles=[{'extent':NS(x=2.)},{'s':28.,'extent':NS(x=2.),'offset':1.6}];self.b.ego_s=0
  for _ in range(20):self.sc.elapsed+=.1;p.tick(.1,True)
  self.assertFalse(p.notified);self.assertEqual(self.sc.study.phase,'idle')
  self.b.vehicles[1]['offset']=2.2
  for _ in range(16):self.sc.elapsed+=.1;p.tick(.1,True)
  self.assertTrue(p.notified);self.assertEqual(self.sc.study.phase,'idle')
  self.sc.elapsed+=19;p.tick(.1,True);self.assertEqual(self.sc.study.phase,'idle')
  self.sc.elapsed+=2;p.tick(.1,True);self.assertEqual(self.sc.study.phase,'stopping')
 def test_new_request_supersedes_monitor_timer(self):
  p=self.sc.study.protocol;self.req('위험해지면 알려 줘',True);p.notified=True;p.notify_at=self.sc.elapsed
  self.req('경적 울려 줘',True);self.sc.elapsed+=30;p.tick(.1,True)
  self.assertFalse(p.watch);self.assertEqual(self.sc.study.action,'horn');self.assertEqual(self.sc.study.phase,'applying')
 def test_s1_third_card_flashes_ego_lights_then_finishes(self):
  with tempfile.TemporaryDirectory() as folder:
   sc=StudyNative('congestion',Path(folder)/'events.jsonl')
   try:
    b=NS(scenario=sc,profile='congestion',presentation='midterm',condition='B',experiment_spec=spec(2),lock=threading.RLock(),ego=None,state={},command={'mode':'auto'})
    sc.study.bind(b,'B');sc.onset=True;sc.elapsed=70.
    for order in (0,1):
     cards=options('congestion',order)
     self.assertEqual(cards[2 if order==0 else 0]['action'],'study_highbeam')
     self.assertNotIn('study_horn',[c['action'] for c in cards])
    for phrase in ('하이빔','flash the high beams','闪两次远光灯'):self.assertEqual(intent(phrase,'congestion'),'highbeam')
    self.assertIsNone(intent('경적 울려 줘','congestion'))
    request(b,dict(session_id=sc.session,text='상향등',source='voice',execute=True))
    sc.tick(sc.study.request_delay+.1,True,25,1.5);sc.study.tick(.1,True)
    self.assertTrue(sc.highbeam_on)
    for dt,on,done in ((.85,False,False),(.45,True,False),(.80,False,True)):
     sc.tick(dt,True,25,1.5);sc.study.tick(dt,True)
     self.assertEqual((sc.highbeam_on,sc.completed),(on,done))
    self.assertEqual(sc.horn_count,0);self.assertEqual(sc.completion_reason,'highbeam_finished')
   finally:sc.events.close()

 def test_beam_reflection_is_bright_and_localized(self):
  import numpy as np
  from native_beam import illuminate
  picture=np.full((360,640,3),85,dtype=np.uint8)
  face=np.array([[6.,y,z,1.] for y,z in ((-1,-.4),(1,-.4),(1,.4),(-1,.4))])
  result=illuminate(picture,np.eye(4),70,face)
  self.assertGreater(int(result.max())-85,100)
  self.assertTrue(np.array_equal(result[:100],picture[:100]))
  self.assertTrue(np.array_equal(result[-100:],picture[-100:]))
 def test_options_match_engine_and_keep_maintain(self):
  self.assertEqual({x['action'] for x in self.nav.options()},{'study_widen','study_pass','study_horn','study_maintain'})
  self.assertNotEqual(options('night',0)[0],options('night',1)[0])
 def test_negative_or_unsupported_requests_do_not_move_vehicle(self):
  for text in ('경적 울리지 말고 기다려','앞차와 거리 좁혀 줘','다른 출구로 가 줘'):
   self.assertIsNone(intent(text,'night'))
 def test_same_smooth_physics_for_on_and_off(self):
  self.assertEqual(traffic_targets('night',5),(35.,0.));self.assertEqual(traffic_targets('night',55,True),(30.,0.))
  self.assertEqual(traffic_targets('congestion',55),(90.,0.))
  self.assertGreater(traffic_targets('congestion',10)[0],traffic_targets('congestion',105)[0])
  for t in (10,15,25,30,40,45):self.assertLess(abs(traffic_targets('night',t+.001)[1]-traffic_targets('night',t-.001)[1]),.01)
 def test_s1_cards_follow_final_copy_and_high_beam_runs(self):
  self.assertEqual([o['label'] for o in options('congestion',0)],['서행 상태 유지하기','1차로로 차선 변경하기','앞차에 상향등 깜빡이기'])
  self.assertEqual([o['action'] for o in options('congestion',1)],['study_highbeam','study_widen','study_merge'])
  self.assertEqual([o['label'] for o in options('night',0)],['안전거리 넓혀 유지하기','옆 차로로 추월하기','앞차에 경적 울리기'])
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);sc=StudyNative('congestion',Path(tmp.name)/'events.jsonl');self.addCleanup(sc.events.close)
  b=NS(scenario=sc,profile='congestion',presentation='midterm',condition='B',experiment_spec=spec(2),lock=threading.RLock(),ego=None,state={},command={'mode':'auto'})
  sc.study.bind(b,'B');nav=NativeNavigation(b);sc.onset=True;sc.onset_monotonic=0.;sc.dialog_open=True
  self.assertIn('study_highbeam',{x['action'] for x in nav.options()})
  sc.study.schedule('highbeam',sc.session);self.assertEqual(sc.study.request_delay,0.)
  sc.study.tick(.1,True);self.assertEqual(sc.study.phase,'applying');self.assertIsNotNone(sc.highbeam_at)
  sc.tick(.5,True,30,10.);self.assertTrue(sc.public()['high_beam']['on'])
  sc.tick(1.6,True,30,10.);sc.study.tick(.1,True)
  self.assertEqual(sc.study.phase,'complete');self.assertTrue(sc.completed);self.assertEqual(sc.study.status,'achieved')
  self.assertEqual(sc.study.summary,'상향등을 두 번 점멸하고 주행을 종료했어요.')
 def test_horn_is_not_an_s1_card_any_more(self):
  self.assertNotIn('horn',{o['action'][6:] for o in options('congestion')})
 def test_disconnected_state_is_safe(self):self.assertEqual(self.sc.study.protocol.enrich({'connected':False}),{'connected':False})

if __name__=='__main__':unittest.main()
