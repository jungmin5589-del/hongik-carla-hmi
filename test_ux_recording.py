import csv,io,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from research_store import ResearchStore
from ux_recording import capture,clean_event,driving_context


class UXTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=ResearchStore(Path(self.temp.name),start_worker=False)
        self.store.participant('QA-UX')
        self.sc=NS(session='test-ux',elapsed=48.,onset=True,completed=False,gap=4.,desired_gap=1.,collision_count=0,study=NS(action='pass',phase='queued'),log=lambda *a,**kw:None)
        self.bridge=NS(scenario=self.sc,state={'speed_kph':35.,'phase':'live','lane_error_m':.02},profile='night',command={'mode':'auto'},navigation=NS(state_cache={'frame':88,'actors':[dict(kind='vehicle',role='lead',forward_m=8.,right_m=-1.9,world_pose={'x':123.},id=123)]}))
        self.bridge.research=self.store
        self.store.attach(self.sc,'night','B',context_provider=lambda:driving_context(self.bridge));self.store.start(self.sc.session)
    def tearDown(self):self.store.close();self.temp.cleanup()
    def batch(self):return {'session_id':self.sc.session,'events':[dict(event_id='event-0001',kind='interaction',control='play',label='음악',operation='click',client_elapsed_s=47.6,ui_drive={'elapsed_s':47.6,'speed_kph':34.,'actors':[{'kind':'vehicle','forward_m':9.}]},cookie='do-not-store')]}
    def test_retried_click_has_one_record_with_click_and_receipt_driving_context(self):
        value=self.batch();self.assertEqual(capture(self.bridge,value)['count'],1);self.assertEqual(capture(self.bridge,value)['count'],0)
        self.sc.elapsed=49.;self.sc.log('navigation_execution_confirmed',action='pass')
        events=self.store.detail(self.sc.session);self.assertEqual(len(events),2)
        d=json.loads(events[0]['details']);self.assertEqual(d['driving']['speed_kph'],35.);self.assertEqual(d['ux']['ui_drive']['speed_kph'],34.)
        self.assertEqual(d['ux']['client_elapsed_s'],47.6);self.assertEqual(d['driving']['actors'][0]['right_m'],-1.9)
        self.assertNotIn('world_pose',json.dumps(events));self.assertNotIn('do-not-store',json.dumps(events))
        self.assertEqual(json.loads(events[1]['details'])['driving']['request_phase'],'queued')
        row=next(csv.DictReader(io.StringIO(self.store.export_csv('events').decode('utf-8-sig'))));self.assertEqual(row['ux_control'],'play');self.assertEqual(row['speed_kph'],'35.0')
    def test_stale_session_and_invalid_batches_do_not_record_partial_events(self):
        b=self.batch();b['session_id']='old'
        with self.assertRaises(ValueError):capture(self.bridge,b)
        b=self.batch();b['events'].append({'kind':'bad'})
        with self.assertRaises(ValueError):capture(self.bridge,b)
        self.assertEqual(self.store.detail(self.sc.session),[])
    def test_unregistered_test_does_not_pollute_participant_data(self):
        self.sc.research_participant_id=None;self.assertFalse(capture(self.bridge,self.batch())['recording']);self.assertEqual(self.store.detail(self.sc.session),[])
    def test_late_retry_stays_in_its_completed_trial_and_is_deduplicated_on_disk(self):
        body=self.batch();capture(self.bridge,body);self.sc.log('trial_completed')
        self.bridge.scenario=NS(session='new-scene');del self.bridge.ux_receipts
        capture(self.bridge,body)
        self.assertEqual(len([e for e in self.store.detail('test-ux') if e['event']=='ux_interaction']),1)
        body['events'][0]['event_id']='late-0002';capture(self.bridge,body)
        row=self.store.detail('test-ux')[-1];d=json.loads(row['details'])
        self.assertEqual(d['driving']['speed_kph'],34.);self.assertIn('late UX',d['driving']['source'])
        self.assertEqual(row['trial_id'],'test-ux')

    def test_no_raw_text_keys_credentials_or_arbitrary_payloads(self):
        _,e=clean_event(dict(event_id='test-1234',kind='change',control='request-text',operation='text-edited',raw_text='not kept',token='not kept',keys=['a']))
        self.assertNotIn('raw_text',e);self.assertNotIn('keys',e);self.assertNotIn('token',e)


    def test_interrupted_trial_late_records_survive_and_deduplicate(self):
        body=self.batch(); self.bridge.scenario=NS(session='replacement')
        capture(self.bridge,body); capture(self.bridge,body)
        rows=self.store.detail(self.sc.session)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['trial_id'],self.sc.session)
        self.assertEqual(rows[0]['elapsed_s'],47.6)
        self.assertEqual(json.loads(rows[0]['details'])['driving']['speed_kph'],34.)
        with self.store.db() as db:
            self.assertEqual(db.execute('SELECT completed FROM trials WHERE id=?',(self.sc.session,)).fetchone()[0],0)

    def test_late_record_database_wait_does_not_hold_vehicle_lock(self):
        import threading
        from contextlib import contextmanager
        from unittest.mock import patch
        from ux_recording import capture_request
        self.bridge.lock=threading.RLock()
        body=self.batch(); self.bridge.scenario=NS(session='replacement')
        entered,release=threading.Event(),threading.Event(); errors=[]
        original=self.store.db
        @contextmanager
        def slow_db():
            entered.set()
            if not release.wait(2):raise TimeoutError('test did not release database')
            with original() as db:yield db
        def run():
            try:capture_request(self.bridge,body)
            except Exception as exc:errors.append(exc)
        with patch.object(self.store,'db',slow_db):
            worker=threading.Thread(target=run);worker.start()
            try:
                self.assertTrue(entered.wait(2))
                acquired=self.bridge.lock.acquire(timeout=.1)
                self.assertTrue(acquired,'late record save must not block current vehicle')
                if acquired:self.bridge.lock.release()
            finally:release.set();worker.join(3)
        self.assertFalse(worker.is_alive());self.assertEqual(errors,[])
        self.assertEqual(len(self.store.detail(self.sc.session)),1)


    def test_late_records_use_existing_background_writer(self):
        import queue
        from ux_recording import capture_request
        import threading
        self.bridge.lock=threading.RLock()
        body=self.batch();self.bridge.scenario=NS(session='replacement')
        self.store.event_worker=object()
        try:
            capture_request(self.bridge,body)
            self.assertEqual(self.store.detail(self.sc.session),[])
            entry=self.store.event_queue.get_nowait()
            self.store.event(*entry);self.store.event_queue.task_done()
            self.assertEqual(len(self.store.detail(self.sc.session)),1)
        finally:self.store.event_worker=None


if __name__=='__main__':unittest.main()
