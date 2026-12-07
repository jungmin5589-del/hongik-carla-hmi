import json,tempfile,threading,unittest
from pathlib import Path
from types import SimpleNamespace as N
from native_carla import StudyNative
from experiment_protocol import spec
from experiment_api import request
from research_store import ResearchStore
from survey_store import save,read

class TypedRequestTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.sc=StudyNative('night',Path(self.tmp.name)/'events.jsonl')
  self.b=N(scenario=self.sc,profile='night',condition='B',experiment_spec=spec(4),lock=threading.RLock(),
           ego=None,state={'speed_kph':36.},command={'mode':'auto'})
  self.sc.study.bind(self.b,'B');self.sc.tick(30.,True,35.,8.);self.sc.tick(60.,True,35.,8.)
  self.store=ResearchStore(Path(self.tmp.name)/'db',start_worker=False)
  self.store.participant('fixture');self.store.attach(self.sc,'night','B','ko')
 def tearDown(self):
  self.sc.events.close();self.store.close();self.tmp.cleanup()
 def req(self,text,**kwargs):
  return request(self.b,dict(session_id=self.sc.session,text=text,source='text',**kwargs))
 def test_arbitrary_original_is_shown_and_recorded_without_vehicle_action(self):
  text="  한국어 English 中文 '원문'\n다음 줄  "
  r=self.req(text);self.assertIn(text,r['message'])
  self.assertEqual(self.sc.study.phase,'idle');self.assertFalse(self.sc.completed)
  rows=self.store.detail(self.sc.session)
  self.assertEqual(json.loads(rows[-1]['details'])['transcript'],text)
 def test_confirm_reuses_comfort_stop_then_completes_only_when_stationary(self):
  text='想停一下 <script>test</script>'
  r=self.req(text)
  self.req(text,execute=True,confirmation_token=r['confirmation_token'])
  self.assertEqual(self.sc.study.phase,'stopping');self.assertFalse(self.sc.completed)
  speed=[10.]
  self.b.ego=N(get_location=lambda:N(x=0.,y=0.),get_velocity=lambda:N(length=lambda:speed[0]))
  self.b.route=N(sample=lambda s:((0.,0.,0.),0.));self.b.ego_s=0.
  self.sc.study.tick(.5,True)
  self.assertFalse(self.sc.completed)
  self.assertGreater(self.sc.study.targets(36.,0.)[0],0.)
  speed[0]=0.;self.sc.study.tick(.5,True);self.assertFalse(self.sc.completed)
  self.sc.study.tick(.5,True);self.assertTrue(self.sc.completed)
  self.assertEqual(self.sc.completion_reason,'typed_request')
  rows=self.store.detail(self.sc.session)
  execute=[json.loads(x['details']) for x in rows if x['event']=='navigation_execution_confirmed']
  self.assertEqual([x['transcript'] for x in execute],[text])
  self.assertEqual(self.store.list()['trials'][0]['completed'],1)
  save(self.store,self.sc.session,{'situation':text},True,False)
  self.assertEqual(read(self.store,self.sc.session)['answers']['situation'],text)
 def test_missing_or_changed_confirmation_cannot_stop(self):
  r=self.req('원문')
  for body in ({'execute':True},{'execute':True,'confirmation_token':'wrong'}):
   with self.assertRaises(ValueError):self.req('원문',**body)
  with self.assertRaises(ValueError):self.req('수정됨',execute=True,confirmation_token=r['confirmation_token'])
  self.assertEqual(self.sc.study.phase,'idle')
 def test_cancel_does_not_end_trial(self):
  r=self.req('취소할 내용');self.req('취소할 내용',cancel=True,confirmation_token=r['confirmation_token'])
  with self.assertRaises(ValueError):self.req('취소할 내용',execute=True,confirmation_token=r['confirmation_token'])
  self.assertEqual(self.sc.study.phase,'idle')
 def test_duplicate_execution_is_idempotent(self):
  r=self.req('끝');args=dict(execute=True,confirmation_token=r['confirmation_token'])
  self.req('끝',**args);self.req('끝',**args)
  self.assertEqual(sum(x['event']=='navigation_execution_confirmed' for x in self.store.detail(self.sc.session)),1)
 def test_original_must_be_nonblank_string_and_within_limit(self):
  for text in ('  ',None,{},'x'*1001):
   with self.assertRaises(ValueError):self.req(text)
 def test_old_proposal_and_old_session_are_rejected(self):
  old=self.req('첫 내용');self.req('새 내용')
  with self.assertRaises(ValueError):self.req('첫 내용',execute=True,confirmation_token=old['confirmation_token'])
  with self.assertRaises(ValueError):request(self.b,dict(session_id='old',source='text',text='내용'))
 def test_trial_and_ai_guards_remain(self):
  self.sc.onset=False;r=self.req('내용')
  with self.assertRaises(ValueError):self.req('내용',execute=True,confirmation_token=r['confirmation_token'])
  self.sc.study.protocol.setting['ai_enabled']=False
  with self.assertRaises(ValueError):self.req('내용')

if __name__=='__main__':unittest.main()
