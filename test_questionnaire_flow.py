"""Questionnaire integration without the CARLA runtime."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, main

from questionnaire_flow import final_survey, interview_question, questionnaires, read_scoped
from research_store import ResearchStore, utc
from survey_store import current, pending, read


class QuestionnaireTests(TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = ResearchStore(Path(self.directory.name), start_worker=False)
        self.addCleanup(self.store.close)
        self.owner = self.store.participant('Survey QA')['id']
        self.bridge = SimpleNamespace(research=self.store, condition='B', scenario=None, profile='night')

    def round(self, index, condition, profile):
        trial = f'trial-{index}'
        now = utc()
        with self.store.db() as db:
            db.execute('INSERT INTO trials(id,participant_id,profile,condition,created_utc) VALUES(?,?,?,?,?)',
                       (trial, self.owner, profile, condition, now))
        self.bridge.scenario = SimpleNamespace(session=trial, completed=True, research_participant_id=self.owner)
        self.bridge.experiment_spec = dict(index=index, ai_enabled=condition == 'AI_ON', practice=False)
        self.bridge.profile = profile
        self.store.event(trial, 'experiment_trial_assigned', 0, {'index': index})
        self.store.event(trial, 'trial_completed', 60, {})
        return trial

    def event(self, trial, name, seconds=10, **details):
        self.store.event(trial, name, seconds, {'client_event': details})

    def post(self, action, **fields):
        return questionnaires(self.bridge, dict(action=action, owner=self.owner, **fields))

    def submit(self):
        pack = current(self.bridge)
        answers = {q['id']: 'yes' if q['kind'] == 'yesno' else 7 for q in pack['schema']['questions']}
        self.assertTrue(pending(self.bridge))
        result = current(self.bridge, dict(session_id=pack['session_id'], answers=answers, submit=True))
        self.assertFalse(pending(self.bridge))
        return result

    def test_panel_events_gate_interviews_and_o4b(self):
        trial = self.round(2, 'AI_ON', 'congestion')
        self.event(trial, 'navigation_study_open', source='hongik_tablet')
        self.event(trial, 'navigation_study_choice', source='text', input_source='text', choice='study_widen')
        self.assertNotIn('O4b', [q['id'] for q in current(self.bridge)['schema']['questions']])
        self.assertIn('O3', [q['id'] for q in questionnaires(self.bridge)['trials'][0]['schema']['questions']])
        self.event(trial, 'navigation_study_choice', source='hongik_tablet', choice='study_widen')
        self.event(trial, 'navigation_study_cancel', source='hongik_tablet', choice='study_widen', reason='countdown_undo')
        self.assertNotIn('O4b', [q['id'] for q in current(self.bridge)['schema']['questions']])
        self.event(trial, 'navigation_study_choice', source='hongik_tablet', choice='study_widen')
        record = self.submit()['record']
        self.assertEqual(record['schema_version'], '2026-12-07b')
        self.assertEqual(record['answers']['O4b'], 7)
        with self.assertRaises(ValueError):
            interview_question(self.bridge, dict(action='show', owner=self.owner, trial_id=trial, question_id='O3'))
        shown = interview_question(self.bridge, dict(action='show', owner=self.owner, trial_id=trial, question_id='O4a'))
        self.assertEqual(interview_question(self.bridge, session_id=trial)['question']['id'], shown['presentation_id'])
        interview_question(self.bridge, dict(action='clear', owner=self.owner, **shown))
        self.assertIsNone(interview_question(self.bridge, session_id=trial)['question'])
        self.post('save-round', trial_id=trial, answers={'O4a': 'Recorded orally'})
        self.assertIn('Recorded orally', self.store.export_csv('interviews').decode('utf-8-sig'))

    def test_closing_final_and_legacy_data(self):
        first = self.round(1, 'AI_OFF', 'congestion')
        self.submit()
        with self.store.db() as db:
            db.execute("UPDATE surveys SET schema_version='post-drive-v2',answers=? WHERE trial_id=?",
                       ('{"anxiety":3,"intervene_urge":4,"what_happened":"legacy"}', first))
        self.assertIn('what_happened', [q['id'] for q in current(self.bridge)['schema']['questions']])
        for index, condition, profile in ((2,'AI_ON','congestion'), (3,'AI_OFF','night'), (4,'AI_ON','night')):
            self.round(index, condition, profile)
            self.submit()
        operator = questionnaires(self.bridge)
        self.assertTrue(operator['closing']['ready'])
        rank = next(q for q in operator['closing']['questions'] if q['id'] == 'I2')
        self.assertEqual(len(rank['options']), 2)
        self.assertNotIn('I3', {q['id'] for q in operator['closing']['questions']})
        self.post('save-closing', answers={'I2': rank['options']})
        self.post('start-final')
        pack = final_survey(self.bridge)
        answers = {q['id']: 7 for q in pack['schema']['questions']}
        self.assertEqual(list(answers), [f'F{n}' for n in range(1, 10)])
        submitted = final_survey(self.bridge, dict(session_id=pack['session_id'], answers=answers, submit=True))
        self.assertIsNotNone(submitted['record']['submitted_utc'])
        self.assertTrue(questionnaires(self.bridge)['final']['submitted'])
        self.assertEqual(read_scoped(self.store, self.owner, 'final')['answers'], answers)
        self.assertEqual(read(self.store, first)['answers']['what_happened'], 'legacy')
        backup = self.store.reset('초기화', self.store.list()['counts'])['backup']
        self.assertIn('F9', (Path(backup)/'interviews.csv').read_text(encoding='utf-8-sig'))
        self.assertEqual(self.store.list()['counts']['trials'], 0)


    def test_slow_database_read_does_not_hold_vehicle_lock_and_freezes_scene(self):
        import threading
        from questionnaire_flow import read_questionnaire, active_store
        self.round(1, 'AI_OFF', 'night')
        self.bridge.lock = threading.RLock()
        entered, release, finished = threading.Event(), threading.Event(), threading.Event()
        result = []; errors = []
        owner = self.owner
        def reader(view):
            entered.set()
            if not release.wait(2): raise TimeoutError('test did not release read')
            return (view.scenario.session, view.scenario.completed, active_store(view)[1])
        def run():
            try: result.append(read_questionnaire(self.bridge, reader))
            except Exception as exc: errors.append(exc)
            finally: finished.set()
        worker = threading.Thread(target=run)
        worker.start()
        try:
            self.assertTrue(entered.wait(2))
            acquired = self.bridge.lock.acquire(timeout=.1)
            self.assertTrue(acquired, 'questionnaire I/O must not block vehicle control')
            if acquired:
                try:
                    self.bridge.scenario.session = 'next-scene'
                    self.bridge.scenario.completed = False
                    self.store.clear_participant()
                finally: self.bridge.lock.release()
        finally:
            release.set(); worker.join(3)
        self.assertTrue(finished.is_set()); self.assertEqual(errors, [])
        self.assertEqual(result, [('trial-1', True, owner)])


    def test_polling_http_routes_release_control_lock_before_queries_and_response(self):
        import threading
        from unittest.mock import patch
        from native_carla import handler
        self.bridge.lock=threading.RLock()
        self.round(1,'AI_OFF','night')
        for path, target in [('/api/experiment/questionnaires','questionnaire_flow.questionnaires'),
                             ('/api/experiment/interview-question?session_id=trial-1','questionnaire_flow.interview_question'),
                             ('/api/survey','survey_store.current'),
                             ('/api/survey?scope=final','questionnaire_flow.final_survey')]:
            def query(view,*args,**kwargs):
                self.assertFalse(self.bridge.lock._is_owned())
                self.assertIsNot(view.scenario,self.bridge.scenario)
                return {'ok':True}
            response=[]
            def send(data,*args,**kwargs):
                self.assertFalse(self.bridge.lock._is_owned())
                response.append(data)
            request=object.__new__(handler(self.bridge));request.path=path;request.send=send
            with patch(target,query):request.do_GET()
            self.assertEqual(response,[{'ok':True}],path)


    def test_recording_on_round_selection_waits_for_survey_then_advances(self):
        import io,json,queue,threading
        from native_carla import handler
        from ux_recording import capture_late
        self.bridge.lock=threading.RLock();self.bridge.command={'mode':'paused'}
        self.bridge.pending=queue.Queue()
        for index in (1,2,3):
            trial=self.round(index,'AI_ON' if index==2 else 'AI_OFF','night' if index==3 else 'congestion')
            self.bridge.scenario.elapsed=60
            self.bridge.state={'phase':'live'}
            def select():
                body=json.dumps({'experiment_index':index+1,'language':'en','open_navigation':False}).encode()
                request=object.__new__(handler(self.bridge))
                request.path='/api/select';request.headers={'Content-Length':str(len(body))};request.rfile=io.BytesIO(body)
                response=[];request.send=lambda data,**kw:response.append((data,kw.get('code',200)))
                request.do_POST();return response[0]
            self.assertEqual(select()[1],400)
            self.assertTrue(self.bridge.pending.empty())
            self.submit()
            data,status=select();self.assertEqual(status,200);self.assertTrue(data['accepted'])
            self.assertEqual(self.bridge.experiment_spec['index'],index+1)
            self.assertEqual(self.bridge.experiment_spec['language'],'en')
            self.assertEqual(self.store.current_participant()['id'],self.owner)
            self.assertEqual(self.bridge.pending.get_nowait()[0],'profile')
            capture_late(self.store,{'session_id':trial,'events':[{'event_id':f'late-round-{index}','kind':'interaction','client_elapsed_s':59}]})
            self.assertEqual(self.store.detail(trial)[-1]['trial_id'],trial)
        with self.store.db() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM surveys WHERE submitted_utc IS NOT NULL').fetchone()[0],3)
            self.assertEqual(db.execute('SELECT COUNT(DISTINCT participant_id) FROM trials').fetchone()[0],1)


if __name__ == '__main__':
    main()
