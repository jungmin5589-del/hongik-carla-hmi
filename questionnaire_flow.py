"""Experiment questionnaires and the current tablet interview prompt."""
import json
import math
import tempfile
from copy import copy
from types import SimpleNamespace
from uuid import uuid4

from questionnaire_spec import SURVEY, definitions
from research_store import ResearchStore, utc
from survey_store import read, schema, validate


def reset_test(bridge):
    temporary = getattr(bridge, 'questionnaire_test_directory', None)
    if temporary:
        scenario = bridge.scenario
        if hasattr(scenario, 'questionnaire_test_log'):
            scenario.log = scenario.questionnaire_test_log
        bridge.questionnaire_test_store.close()
        temporary.cleanup()
        bridge.questionnaire_test_directory = bridge.questionnaire_test_store = None


def attach_test(bridge, scenario, profile, condition, setting):
    # Test rounds get the same event and questionnaire flow in a temporary database.
    if not getattr(bridge, 'questionnaire_test_store', None):
        bridge.questionnaire_test_directory = tempfile.TemporaryDirectory(prefix='hongik-questionnaire-')
        bridge.questionnaire_test_store = ResearchStore(bridge.questionnaire_test_directory.name)
        bridge.questionnaire_test_store.participant('Test')
    store = bridge.questionnaire_test_store
    scenario.questionnaire_test_log = scenario.log
    store.attach(scenario, profile, condition, bridge.language, experiment=setting)
    scenario.questionnaire_test_owner = scenario.research_participant_id
    scenario.research_participant_id = None


def read_questionnaire(bridge, reader, *args, **kwargs):
    # Freeze scene/owner identity briefly; database drains and HTTP writes must
    # never own the vehicle controller lock. A later poll sees a new scene.
    with bridge.lock:
        view = SimpleNamespace(research=bridge.research, scenario=copy(bridge.scenario),
                               profile=bridge.profile, condition=bridge.condition,
                               experiment_spec=dict(getattr(bridge, 'experiment_spec', None) or {}),
                               questionnaire_read_store=active_store(bridge))
    return reader(view, *args, **kwargs)


def active_store(bridge):
    if hasattr(bridge, 'questionnaire_read_store'):
        return bridge.questionnaire_read_store
    participant = bridge.research.current_participant()
    if participant:
        return bridge.research, participant['id'], True
    store = getattr(bridge, 'questionnaire_test_store', None)
    return (store, store.current_participant()['id'], False) if store else (None, None, False)


def scenario_owner(scenario):
    return getattr(scenario, 'research_participant_id', None) or getattr(scenario, 'questionnaire_test_owner', None)


def trials_for(store, owner):
    with store.db() as db:
        return [dict(row) for row in db.execute("""
            SELECT t.*, CAST(json_extract(e.details, '$.index') AS INTEGER) AS round_index
            FROM trials t
            JOIN events e ON e.id=(SELECT MIN(a.id) FROM events a
                                   WHERE a.trial_id=t.id AND a.event='experiment_trial_assigned')
            WHERE t.participant_id=? AND t.completed=1 AND json_extract(e.details, '$.index')>0
            ORDER BY t.created_utc
        """, (owner,))]


def facts(store, trial):
    opened, chose, selected, confirmed, executed = False, False, None, None, False
    decision = None
    notice_s = press_s = None
    with store.db() as db:
        rows = db.execute('''SELECT event,action,elapsed_s,details FROM events WHERE trial_id=? AND event IN
            ('navigation_study_presented','navigation_study_open','navigation_study_choice','navigation_study_cancel',
             'navigation_execution_confirmed','request_cancelled_before_execution','request_execution_started') ORDER BY id''',
            (trial['id'],)).fetchall()
    for row in rows:
        name, action, seconds = row['event'], row['action'], row['elapsed_s']
        details = json.loads(row['details'] or '{}')
        # Older logs used phrase for buttons. Explicit text and voice never qualify.
        source = details.get('source')
        panel = source in ('hongik_click_panel', 'hongik_tablet')
        historical = not source and details.get('input_source') in (None, 'phrase')
        if name == 'navigation_study_presented' and notice_s is None:
            notice_s = seconds
        if name == 'navigation_study_open' and not details.get('auto'):
            opened = True
            if press_s is None:
                press_s = seconds
        if name == 'navigation_study_choice' and (panel or historical):
            chose, selected = True, action
            decision = action
            if press_s is None:
                press_s = seconds
        if name == 'navigation_study_cancel' and (panel or historical) and action in (None, selected):
            selected = None
            decision = None
        if name == 'navigation_execution_confirmed' and (panel or historical) and selected and action == selected:
            confirmed, selected = action, None
        if name == 'request_cancelled_before_execution' and action == confirmed:
            confirmed = None
            decision = None
        if name == 'request_execution_started' and confirmed and action == confirmed:
            executed, confirmed = True, None
    prior = any(
        t['id'] != trial['id'] and t['profile'] == trial['profile'] and t['condition'] == 'AI_OFF'
        and t['finished_utc'] <= trial['created_utc'] for t in trials_for(store, trial['participant_id'])
    )
    return dict(unopened=not opened and not decision, explainedOnly=opened and not decision,
                maintained=bool(decision and decision.removeprefix('study_') == 'maintain'),
                responded=bool(decision and decision.removeprefix('study_') != 'maintain'),
                intervened=bool(executed or confirmed or selected), offFirst=prior,
                notice_s=notice_s, press_s=press_s)


def round_definition(store, trial_id, record=None, audience='tablet'):
    with store.db() as db:
        row = db.execute('SELECT * FROM trials WHERE id=?', (trial_id,)).fetchone()
    if not row:
        raise ValueError('완료한 회차를 선택해 주세요.')
    trial = dict(row)
    ai = trial['condition'] not in ('A', 'AI_OFF')
    key = 'on' if ai else 'off'
    version = (record or {}).get('schema_version')
    old_answers = (record or {}).get('answers', {})
    if audience == 'tablet' and version in ('post-drive-v1', 'post-drive-v2'):
        design_only = set(old_answers) - {q['id'] for q in schema(ai, version)['questions']}
        if version == 'post-drive-v2' and (design_only or old_answers.get('notice') in ('yes','no','unsure') or old_answers.get('fit') == 'na'):
            return SURVEY['legacy'][key]
        return schema(ai, version)
    definition = definitions(record)[key]
    gates = facts(store, trial)
    gates['sawNotice'] = bool((record or {}).get('submitted_utc') and old_answers.get('O1a') == 'yes')
    known = old_answers if audience == 'tablet' else {}
    questions = [q for q in definition['questions'] if q['audience'] == audience
                 and (not q.get('when') or q['when'] == 'wanted' or gates.get(q['when'])
                      or (audience == 'tablet' and q['id'] in known))]
    if audience == 'tablet' and version == '2026-12-06' and record.get('submitted_utc'):
        questions = [dict(q, kind='five') if q['id'] == 'O4b' else q for q in questions]
        return dict(version=version, questions=questions)
    return dict(version=definition['version'], questions=questions)


def get_record(db, sql, params):
    row = db.execute(sql, params).fetchone()
    return dict(row, answers=json.loads(row['answers'])) if row else None


def read_round(store, trial_id):
    with store.db() as db:
        return get_record(db, 'SELECT * FROM round_interviews WHERE trial_id=?', (trial_id,))


def read_scoped(store, owner, scope):
    with store.db() as db:
        return get_record(db, 'SELECT * FROM interview_records WHERE owner=? AND scope=?', (owner, scope))


def write_scoped(store, owner, scope, record_id, version, answers, submit=False):
    now = utc()
    with store.db() as db:
        db.execute('''INSERT INTO interview_records VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(owner,scope) DO UPDATE SET schema_version=excluded.schema_version,
            answers=excluded.answers,saved_utc=excluded.saved_utc,submitted_utc=excluded.submitted_utc''',
            (owner, scope, record_id, version, json.dumps(answers, ensure_ascii=False), now, now if submit else None))
    if scope != 'display':
        store.changed()


def interview_answers(questions, all_questions, answers, previous):
    if not isinstance(answers, dict):
        raise ValueError('인터뷰 응답을 확인해 주세요.')
    ids = {q['id'] for q in all_questions}
    clean = {k: v for k, v in previous.items() if k not in ids}
    for q in questions:
        key, kind, trial_id = q['id'], q['kind'], q.get('trial_id')
        if (q.get('answer_when') and clean.get(q['answer_when']) != 'yes') or (q.get('when') == 'wanted' and clean.get('X3a') != 'yes'):
            continue
        value = answers.get(key)
        if trial_id:
            value = value.get(trial_id) if isinstance(value, dict) else None
        if value in (None, ''):
            continue
        if kind == 'text' and isinstance(value, str) and len(value) <= 1000:
            if not value.strip():
                continue
        elif kind == 'yesno' and value in ('yes', 'no'):
            pass
        elif kind == 'seconds' and type(value) in (int, float) and 0 <= value <= 1e6 and math.isfinite(value):
            pass
        elif kind == 'rank' and isinstance(value, list) and len(value) == len(q['options']) and all(card in value for card in q['options']):
            old = previous.get(key)
            if isinstance(old, list) and len(old) > len(value) and [card for card in old if card in q['options']] == value:
                value = old
        else:
            raise ValueError(f'{key} 응답 형식을 확인해 주세요.')
        if trial_id:
            clean.setdefault(key, {})[trial_id] = value
        else:
            clean[key] = value
    return clean


def retrospective(store, trials, record=None):
    questions = []
    for question in definitions(record)['retrospective']['questions']:
        gate = question.get('when')
        if not gate:
            questions.append(question)
            continue
        for trial in trials:
            if trial['condition'] != 'AI_ON':
                continue
            row = facts(store, trial)
            seconds = row['press_s'] if gate == 'pressed' else row['notice_s']
            if gate == 'pressed' and seconds is None:
                continue
            questions.append(dict(question, trial_id=trial['id'], profile=trial['profile'], elapsed_s=seconds))
    return questions


def questionnaires(bridge, body=None):
    store, owner, _ = active_store(bridge)
    if not store:
        return dict(owner=None, display=None, trials=[], closing=dict(ready=False, questions=[], record=None),
                    final=dict(started=False, submitted=False))
    if not store.flush_events(timeout=.5):raise ValueError('주행 기록을 저장 중입니다. 잠시 후 다시 확인해 주세요.')
    trials = trials_for(store, owner)
    ready = {1, 2, 3, 4} <= {t['round_index'] for t in trials}
    closing_record = read_scoped(store, owner, 'closing')
    closing = retrospective(store, trials, closing_record) if ready else []
    if body is not None:
        if body.get('owner') != owner:
            raise ValueError('참가자가 바뀌었어요.')
        action = body.get('action')
        if action == 'save-round':
            trial = next((t for t in trials if t['id'] == body.get('trial_id')), None)
            if not trial:
                raise ValueError('완료한 회차를 선택해 주세요.')
            trial_id = trial['id']
            definition = round_definition(store, trial_id, read(store, trial_id), 'operator')
            previous = read_round(store, trial_id)
            full = definitions(read(store, trial_id))['on' if trial['condition'] == 'AI_ON' else 'off']['questions']
            answers = interview_answers(definition['questions'], full, body.get('answers'), (previous or {}).get('answers', {}))
            with store.db() as db:
                db.execute('''INSERT INTO round_interviews VALUES(?,?,?,?,NULL)
                    ON CONFLICT(trial_id) DO UPDATE SET schema_version=excluded.schema_version,
                    answers=excluded.answers,saved_utc=excluded.saved_utc''',
                    (trial_id, definition['version'], json.dumps(answers, ensure_ascii=False), utc()))
            store.changed()
        elif action == 'save-closing' and ready:
            definition = definitions(closing_record)['retrospective']
            previous = read_scoped(store, owner, 'closing')
            answers = interview_answers(closing, definition['questions'], body.get('answers'), (previous or {}).get('answers', {}))
            write_scoped(store, owner, 'closing', owner, definition['version'], answers)
        elif action == 'start-final' and ready and read_scoped(store, owner, 'closing'):
            if not read_scoped(store, owner, 'final'):
                write_scoped(store, owner, 'final', uuid4().hex, SURVEY['final']['version'], {})
        else:
            raise ValueError('주행과 인터뷰 상태를 확인해 주세요.')
    final = read_scoped(store, owner, 'final')
    display = read_scoped(store, owner, 'display')
    sc = bridge.scenario
    current_trial = sc.session if sc and sc.completed and scenario_owner(sc) == owner else None
    displayed = (dict(display['answers'], presentation_id=display['record_id'])
                 if display and display['answers']['trial_id'] == current_trial else None)
    return dict(owner=owner, display=displayed, trials=[
        dict(id=t['id'], index=t['round_index'], profile=t['profile'], condition=t['condition'],
             schema=round_definition(store, t['id'], read(store, t['id']), 'operator'), record=read_round(store, t['id']),
             can_display=bool(t['id'] == current_trial and (read(store, t['id']) or {}).get('submitted_utc')))
        for t in trials
    ], closing=dict(ready=ready, questions=closing, record=read_scoped(store, owner, 'closing')),
       final=dict(started=bool(final), submitted=bool(final and final['submitted_utc'])))


def interview_question(bridge, body=None, session_id=None):
    store, owner, _ = active_store(bridge)
    sc = bridge.scenario
    if not store or not sc or scenario_owner(sc) != owner:
        if body is not None:
            raise ValueError('참가자가 바뀌었어요.')
        return dict(question=None)
    active = read_scoped(store, owner, 'display')
    if body is not None:
        if body.get('owner') != owner:
            raise ValueError('참가자가 바뀌었어요.')
        if body.get('action') == 'clear':
            with store.db() as db:
                db.execute("DELETE FROM interview_records WHERE owner=? AND scope='display' AND record_id=?",
                           (owner, body.get('presentation_id')))
            return dict(question=None)
        if body.get('action') != 'show' or body.get('trial_id') != sc.session or not sc.completed:
            raise ValueError('현재 완료한 회차를 선택해 주세요.')
    elif not active or session_id != sc.session or active['answers']['trial_id'] != session_id or not sc.completed:
        return dict(question=None)
    record = read(store, sc.session)
    if not record or not record['submitted_utc']:
        if body:
            raise ValueError('태블릿에서 회차 설문을 먼저 제출해 주세요.')
        return dict(question=None)
    definition = round_definition(store, sc.session, record, 'operator')
    question_id = body.get('question_id') if body else active['answers']['question_id']
    question = next((q for q in definition['questions'] if q['id'] == question_id), None)
    if body:
        if not question or (question.get('when') == 'wanted' and body.get('wanted') != 'yes') or (question.get('answer_when') and body.get('gate_answer') != 'yes'):
            raise ValueError('표시할 수 있는 인터뷰 질문을 선택해 주세요.')
        token = uuid4().hex
        write_scoped(store, owner, 'display', token, definition['version'],
                     dict(trial_id=sc.session, question_id=question_id))
        return dict(presentation_id=token)
    if not question:
        return dict(question=None)
    # A follow-up selected by an older operator tab still displays its parent group.
    parent_id = question.get('display_parent', question['id'])
    parent = next((q for q in definition['questions'] if q['id'] == parent_id), question)
    followups = [dict(id=q['id'], label=q['label']) for q in definition['questions']
                 if q.get('display_parent') == parent['id']]
    return dict(question=dict(id=active['record_id'], label=parent['label'], followups=followups))


def final_survey(bridge, body=None):
    store, owner, registered = active_store(bridge)
    sc = bridge.scenario
    final = read_scoped(store, owner, 'final') if store and sc and scenario_owner(sc) == owner else None
    round_record = read(store, sc.session) if final and sc.completed else None
    if not final or not round_record or not round_record['submitted_utc']:
        if body is not None:
            raise ValueError('현재 참가자가 제출한 회차를 확인해 주세요.')
        return dict(required=False)
    definition = definitions(final)['final']
    if body is not None:
        if body.get('session_id') != final['record_id']:
            raise ValueError('마지막 설문을 다시 열어 주세요.')
        if not final['submitted_utc']:
            submit = body.get('submit') is True
            answers = validate(body.get('answers'), True, submit, questions=definition['questions'])
            write_scoped(store, owner, 'final', final['record_id'], definition['version'], answers, submit)
            final = read_scoped(store, owner, 'final')
    return dict(scope='final', session_id=final['record_id'], required=True, recording=registered,
                schema=definition, record=final)

def export_csv(store, date=None):
    import csv
    from io import StringIO
    from research_store import experiment_date, safe_csv
    with store.lock, store.db() as db:
        rows = db.execute("""
            SELECT 'round' scope,r.trial_id record_id,p.name,r.schema_version,r.answers,r.saved_utc,r.submitted_utc,
                   COALESCE(t.started_utc,t.created_utc) reference_utc
            FROM round_interviews r JOIN trials t ON t.id=r.trial_id JOIN participants p ON p.id=t.participant_id
            UNION ALL
            SELECT r.scope,r.record_id,p.name,r.schema_version,r.answers,r.saved_utc,r.submitted_utc,r.saved_utc reference_utc
            FROM interview_records r JOIN participants p ON p.id=r.owner WHERE r.scope IN ('closing','final')
            ORDER BY saved_utc
        """).fetchall()
    output = StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(['experiment_date','scope','record_id','participant','schema_version','answers','saved_utc','submitted_utc'])
    for row in rows:
        day = experiment_date(row['reference_utc'])
        if date is None or day == date:
            writer.writerow([day, *(safe_csv(value) for value in tuple(row)[:-1])])
    return output.getvalue().encode('utf-8-sig')
