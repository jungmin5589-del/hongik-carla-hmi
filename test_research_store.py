import json,sqlite3,tempfile,unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from research_store import ResearchStore,MARKER

class ResearchTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.store=ResearchStore(self.root/'local',start_worker=False)
 def tearDown(self):self.store.close();self.temp.cleanup()
 def trial(self,name='P001'):
  self.store.participant(name);sc=SimpleNamespace(session='session1',elapsed=0,log=lambda *a,**k:None)
  self.store.attach(sc,'night','B','zh');self.store.start(sc.session);return sc
 def test_collision_identity_and_guard_scope_are_retained(self):
  sc=self.trial();sc.log('collision',source_actor_id=20,other_id=30,other_type='vehicle.truck',source_role='lead',other_role='truck',frame=400,impulse_ns=10.,peak_impulse_ns=12.,contact_callbacks=50,collision_scope='background',guarded=False,secret='must-not-export')
  detail=json.loads(self.store.detail(sc.session)[-1]['details'])
  self.assertEqual(detail['source_actor_id'],20);self.assertEqual(detail['other_id'],30)
  self.assertEqual(detail['collision_scope'],'background');self.assertFalse(detail['guarded'])
  self.assertEqual(detail['contact_callbacks'],50);self.assertNotIn('secret',detail)
 def test_choice_times_are_relative_to_start_and_onset_and_cancellations_remain(self):
  sc=self.trial();sc.elapsed=10;sc.log('scenario_onset');sc.elapsed=17.25;sc.log('navigation_study_choice',client_event={'choice':'study_horn','device':'must-not-export'})
  sc.elapsed=18;sc.log('navigation_study_cancel');sc.elapsed=20;sc.log('navigation_study_choice',client_event={'choice':'study_widen'})
  sc.elapsed=21;sc.log('navigation_execution_confirmed',action='study_widen');sc.elapsed=36;sc.log('request_completed',action='widen',status='achieved')
  data=self.store.list();row=data['trials'][0]
  self.assertEqual(row['participant_name'],'P001');self.assertEqual(row['selected_s'],17.25);self.assertEqual(row['selected_after_onset_s'],7.25)
  self.assertEqual(row['selection_count'],2);self.assertEqual(row['executed_s'],21);self.assertEqual(row['result'],'achieved');self.assertEqual(row['language'],'zh')
  events=self.store.detail(sc.session);self.assertIn('navigation_study_cancel',[e['event'] for e in events]);self.assertNotIn('must-not-export',json.dumps(events))
 def test_reset_exports_after_releasing_record_lock(self):
  from unittest.mock import patch
  self.trial();counts=self.store.list()['counts']
  def unlocked_export():self.assertFalse(self.store.lock._is_owned())
  with patch.object(self.store,'export',side_effect=unlocked_export):
   result=self.store.reset('초기화',counts)
  self.assertTrue(result['reset']);self.assertEqual(self.store.list()['counts']['trials'],0)
 def test_anonymous_mode_keeps_existing_records_but_does_not_add_test_trials(self):
  self.trial();before=self.store.list()['counts'].copy();self.store.clear_participant()
  self.assertIsNone(self.store.current_participant())
  self.store.attach(SimpleNamespace(session='anonymous-test'),'night','B')
  self.assertEqual(self.store.list()['counts'],before)
 def test_unregistered_development_sessions_are_not_participant_records(self):
  self.store.attach(SimpleNamespace(session='dev'),'night','B');self.assertEqual(self.store.list()['counts']['trials'],0)
 def test_unicode_names_survive_restart_and_csv_is_excel_safe(self):
  self.trial('=测试姓名');text=self.store.export_csv().decode('utf-8-sig');self.assertIn("'=测试姓名",text)
  again=ResearchStore(self.store.root,start_worker=False)
  try:self.assertEqual(again.list()['trials'][0]['participant_name'],'=测试姓名');self.assertIsNone(again.current_participant())
  finally:again.close()
 def test_drive_target_requires_exact_private_folder_marker(self):
  target=self.root/'drive';target.mkdir();config={'folder_id':'folder','marker':'correct','directory':str(target)}
  self.store.config_path.write_text(json.dumps(config));(target/MARKER).write_text(json.dumps({'folder_id':'different','marker':'correct'}))
  self.trial();self.store.export();self.assertFalse((target/'research.sqlite3').exists());self.assertEqual(self.store.sync_status()['state'],'waiting-for-drive-desktop')
  (target/MARKER).write_text(json.dumps({'folder_id':'folder','marker':'correct'}));self.store.export()
  target=self.store.device_folder(target)
  self.assertTrue((target/'trials.csv').is_file())
  with closing(sqlite3.connect(target/'research.sqlite3')) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM participants').fetchone()[0],1)
  self.store.participant('P002');self.store.export()
  with closing(sqlite3.connect(target/'research.sqlite3')) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM participants').fetchone()[0],2)
 def test_names_cannot_be_empty_or_control_text(self):
  for name in ('','   ','a\nb','x'*81):
   with self.assertRaises(ValueError):self.store.participant(name)

class AutoMirrorTests(unittest.TestCase):
 def test_registered_choice_automatically_reaches_verified_drive_folder(self):
  import time
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder);target=root/'drive';target.mkdir()
   config={'folder_id':'verified-folder','marker':'verified-marker','directory':str(target)}
   (target/MARKER).write_text(json.dumps(config))
   store=ResearchStore(root/'records')
   try:
    store.config_path.write_text(json.dumps(config));store.participant('QA-mirror')
    sc=SimpleNamespace(session='auto-mirror',elapsed=0.,log=lambda *a,**k:None)
    store.attach(sc,'night','B');store.start(sc.session)
    sc.elapsed=12.5;sc.log('navigation_study_choice',client_event={'choice':'study_horn'})
    deadline=time.monotonic()+5.;found=False
    while time.monotonic()<deadline:
     file=store.device_folder(target)/'events.csv'
     if file.exists() and 'navigation_study_choice' in file.read_text('utf-8-sig'):
      found=True;break
     time.sleep(.05)
    self.assertTrue(found,'registered choices must mirror without a manual sync click')
   finally:store.close()

class DeviceMirrorTests(unittest.TestCase):
 def test_two_pcs_do_not_overwrite_each_other_or_legacy_snapshots(self):
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder);target=root/'drive';target.mkdir()
   config={'folder_id':'shared','marker':'checked','directory':str(target)}
   (target/MARKER).write_text(json.dumps(config));(target/'trials.csv').write_text('legacy preserved')
   stores=[ResearchStore(root/name,start_worker=False) for name in ('pc-a','pc-b')]
   try:
    for i,store in enumerate(stores):
     store.config_path.write_text(json.dumps(config));store.participant('P'+str(i));store.export()
    a,b=[store.device_folder(target) for store in stores]
    self.assertNotEqual(a,b)
    for i,path in enumerate((a,b)):
     with closing(sqlite3.connect(path/'research.sqlite3')) as db:
      self.assertEqual(db.execute('SELECT name FROM participants').fetchone()[0],'P'+str(i))
    self.assertEqual((target/'trials.csv').read_text(),'legacy preserved')
    self.assertEqual(stores[0].device_folder(target),a)
   finally:
    for store in stores:store.close()

class AsyncResearchTests(unittest.TestCase):
 def test_recording_queue_does_not_wait_for_export_lock_and_keeps_event_time(self):
  import threading,time
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as folder:
   store=ResearchStore(Path(folder))
   try:
    store.participant('QA');sc=SimpleNamespace(session='async1',elapsed=0.,log=lambda *args,**kwargs:None)
    store.attach(sc,'night','B');store.start(sc.session);store.heartbeat[sc.session]=100.
    store.lock.acquire()
    returned=threading.Event()
    def emit():
     with patch('research_store.time.monotonic',return_value=111.):
      sc.elapsed=10.;sc.log('scenario_onset')
     returned.set()
    thread=threading.Thread(target=emit);thread.start()
    try:self.assertTrue(returned.wait(.5),'controller event emission must not wait on DB/export lock')
    finally:store.lock.release()
    thread.join();store.flush_events();row=store.detail(sc.session)[0]
    self.assertEqual(row['elapsed_s'],10.);self.assertEqual(row['wall_since_start_s'],11.)
   finally:store.close()

class BatchedResearchTests(unittest.TestCase):
 def test_large_backlog_keeps_order_timestamps_and_completion_with_few_commits(self):
  import threading,time
  from contextlib import contextmanager
  with tempfile.TemporaryDirectory() as folder:
   store=ResearchStore(folder,start_worker=False)
   store.participant('QA');sc=SimpleNamespace(session='batch',elapsed=0,log=lambda *a,**k:None)
   store.attach(sc,'congestion','AI_ON')
   for i in range(2048):store.event_queue.put((sc.session,'vehicle_signal_sample',i/25,{'speed_kph':i},None,('2026-12-08T00:00:00+00:00',float(i))))
   store.event_queue.put((sc.session,'trial_completed',82.,{'reason':'complete'}))
   connections=[];original=store.db
   @contextmanager
   def counted():
    connections.append(1)
    with original() as db:yield db
   store.db=counted
   store.event_worker=threading.Thread(target=store._events_loop,daemon=True);store.event_worker.start()
   try:
    self.assertTrue(store.flush_events(timeout=5))
    self.assertLessEqual(len(connections),18)
    rows=store.detail(sc.session);self.assertEqual(len(rows),2049)
    self.assertEqual([r['elapsed_s'] for r in rows[:-1]],[i/25 for i in range(2048)])
    self.assertEqual(rows[0]['utc'],'2026-12-08T00:00:00+00:00')
    self.assertTrue(store.list()['trials'][0]['completed'])
   finally:store.close()
 def test_barrier_finishes_before_later_blocked_records(self):
  import threading
  with tempfile.TemporaryDirectory() as folder:
   store=ResearchStore(folder,start_worker=False);barrier=threading.Event();release=threading.Event();entered=threading.Event()
   store.event_queue.put(barrier);store.event_queue.put(('later','event',0,{}))
   def block(*args):entered.set();release.wait(2)
   store._write_event=block
   store.event_worker=threading.Thread(target=store._events_loop,daemon=True);store.event_worker.start()
   try:
    self.assertTrue(entered.wait(1));self.assertTrue(barrier.is_set())
    self.assertFalse(store.flush_events(timeout=.02))
   finally:release.set();store.close()
 def test_transient_database_failure_retries_without_losing_batch(self):
  import threading
  with tempfile.TemporaryDirectory() as folder:
   store=ResearchStore(folder,start_worker=False);store.participant('QA')
   sc=SimpleNamespace(session='retry',elapsed=0,log=lambda *a,**k:None);store.attach(sc,'night','AI_ON')
   original=store._write_event;calls=[]
   def fail_once(*args):
    calls.append(1)
    if len(calls)==1:raise sqlite3.OperationalError('temporary lock')
    return original(*args)
   store._write_event=fail_once
   store.event_queue.put((sc.session,'trial_completed',2,{}))
   store.event_worker=threading.Thread(target=store._events_loop,daemon=True);store.event_worker.start()
   try:
    self.assertTrue(store.flush_events(timeout=2));self.assertEqual(len(store.detail(sc.session)),1);self.assertEqual(store.error,'')
   finally:store.close()

if __name__=='__main__':unittest.main()
