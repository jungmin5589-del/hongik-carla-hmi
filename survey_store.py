"""Versioned post-drive questionnaire, joined to the private trial/event database."""
import json
from questionnaire_spec import SURVEY, SURVEY_1207
LEGACY='post-drive-v1'
VERSION='post-drive-v2'
CORE=[('situation','어떤 상황이라고 이해했나요?','text'),('emotion','주행 중 어떤 감정이 들었나요?','text'),('wanted_request','차량에 어떤 대응을 요청하고 싶었나요?','text'),('anxiety','얼마나 불안했나요?','seven'),('frustration','얼마나 답답했나요?','seven'),('control','상황을 조절할 수 있다고 느꼈나요?','seven'),('understanding','차량의 행동을 이해할 수 있었나요?','seven')]
ON=[('notice','AI 알림을 알아챘나요?','notice'),('choice_reason','그 대응을 선택하거나 선택하지 않은 이유는 무엇인가요?','text'),('input_reason','그 입력 방법을 사용한 이유는 무엇인가요?','text'),('expected_result','예상한 결과와 실제 결과는 어떻게 달랐나요?','text'),('fit','요청과 차량의 대응이 잘 맞았나요?','five')]

def schema(ai=True,version=VERSION):
 items=CORE+(ON if ai else [])
 if version==VERSION:
  items=[(key,'AI 알림이 얼마나 눈에 띄었나요?' if key=='notice' else label,'text' if kind=='text' else 'seven') for key,label,kind in items]
 elif version!=LEGACY:raise ValueError('Unknown questionnaire version')
 return dict(version=version,questions=[dict(id=k,label=l,kind=t,required=t!='text') for k,l,t in items])

def init(store):
 with store.db() as db:
  db.executescript('''
  CREATE TABLE IF NOT EXISTS surveys(trial_id TEXT PRIMARY KEY,schema_version TEXT NOT NULL,answers TEXT NOT NULL,saved_utc TEXT NOT NULL,submitted_utc TEXT,FOREIGN KEY(trial_id) REFERENCES trials(id));
  CREATE TABLE IF NOT EXISTS interview_records(
   owner TEXT NOT NULL, scope TEXT NOT NULL, record_id TEXT NOT NULL,
   schema_version TEXT NOT NULL, answers TEXT NOT NULL, saved_utc TEXT NOT NULL, submitted_utc TEXT,
   PRIMARY KEY(owner,scope), FOREIGN KEY(owner) REFERENCES participants(id)
  );
  CREATE TABLE IF NOT EXISTS round_interviews(
   trial_id TEXT PRIMARY KEY, schema_version TEXT NOT NULL, answers TEXT NOT NULL, saved_utc TEXT NOT NULL, submitted_utc TEXT,
   FOREIGN KEY(trial_id) REFERENCES trials(id)
  );
  ''')

def read(store,trial):
 with store.lock,store.db() as db:
  row=db.execute('SELECT * FROM surveys WHERE trial_id=?',(trial,)).fetchone()
 return dict(row,answers=json.loads(row['answers'])) if row else None

def validate(answers,ai,submit,version=VERSION,questions=None):
 if not isinstance(answers,dict):raise ValueError('설문 응답 형식을 확인해 주세요.')
 questions={q['id']:q for q in (schema(ai,version)['questions'] if questions is None else questions)}
 if set(answers)-set(questions):raise ValueError('현재 회차의 설문 항목만 제출해 주세요.')
 clean={}
 for key,value in answers.items():
  kind=questions[key]['kind']
  if kind=='text':
   if not isinstance(value,str) or len(value)>1000:raise ValueError('서술형 답변은 1000자 이내로 입력해 주세요.')
   clean[key]=value
  elif value in ('',None):continue
  elif kind=='yesno':
   if value not in ('yes','no'):raise ValueError('예 또는 아니오를 선택해 주세요.')
   clean[key]=value
  elif kind=='notice':
   if value not in ('yes','no','unsure'):raise ValueError('알림 응답을 선택해 주세요.')
   clean[key]=value
  elif kind=='five' and value=='na' and not questions[key].get('audience'):clean[key]='na'
  else:
   if isinstance(value,bool) or str(value) not in [str(i) for i in range(1,8 if kind=='seven' else 6)]:raise ValueError('척도 범위 내에서 선택해 주세요.')
   clean[key]=int(value)
 if submit and any(q['required'] and q['id'] not in clean for q in questions.values()):raise ValueError('표시된 필수 척도 문항에 답해 주세요.')
 return clean

def save(store,trial,answers,ai,submit=False,definition=None):
 from research_store import utc
 now=utc()
 with store.lock,store.db() as db:
  t=db.execute('SELECT completed FROM trials WHERE id=?',(trial,)).fetchone()
  if not t or not t['completed']:raise ValueError('완료된 주행의 설문만 저장할 수 있어요.')
  previous=db.execute('SELECT submitted_utc,schema_version FROM surveys WHERE trial_id=?',(trial,)).fetchone()
  if previous and previous['submitted_utc']:return read(store,trial)
  version=definition['version'] if definition else previous['schema_version'] if previous else VERSION
  prior=read(store,trial)
  questions=definition['questions'] if definition else None
  clean=validate(answers,ai,submit,version,questions)
  if definition and prior:
   known={q['id'] for q in questions}
   clean={**{k:v for k,v in prior['answers'].items() if k not in known},**clean}
  db.execute('INSERT INTO surveys VALUES(?,?,?,?,?) ON CONFLICT(trial_id) DO UPDATE SET schema_version=excluded.schema_version,answers=excluded.answers,saved_utc=excluded.saved_utc,submitted_utc=excluded.submitted_utc',(trial,version,json.dumps(clean,ensure_ascii=False),now,now if submit else None))
 store.changed();return read(store,trial)

def current(bridge,body=None):
 sc=bridge.scenario
 if not sc or not sc.completed:raise ValueError('주행이 끝나면 설문을 작성할 수 있어요.')
 if body is not None and body.get('session_id')!=sc.session:raise ValueError('주행이 변경됐어요. 현재 회차를 확인해 주세요.')
 setting=getattr(bridge,'experiment_spec',None) or {}
 if setting.get('index',0)>0:
  from questionnaire_flow import active_store, round_definition, scenario_owner
  store,owner,registered=active_store(bridge)
  if not store or owner!=scenario_owner(sc):
   raise ValueError('현재 참가자의 회차를 확인해 주세요.')
  if store:
   if not store.flush_events(timeout=.5):
    if body is not None:raise ValueError('주행 기록을 저장 중입니다. 입력한 답변은 화면에 유지됩니다. 잠시 후 다시 제출해 주세요.')
    return dict(scope='round',session_id=sc.session,required=True,recording=registered,pending_records=store.event_queue.unfinished_tasks,pending=True)
   record=read(store,sc.session)
   definition=round_definition(store,sc.session,record)
   if body is not None:
    record=save(store,sc.session,body.get('answers'),setting['ai_enabled'],body.get('submit') is True,definition)
   if record and not record['submitted_utc'] and record['schema_version']=='2026-12-06':
    record=dict(record,answers={k:v for k,v in record['answers'].items() if k!='O4b'})
   return dict(scope='round',session_id=sc.session,required=True,recording=registered,schema=definition,
    record=record,profile=bridge.profile,condition='AI_ON' if setting['ai_enabled'] else 'AI_OFF')
 ai=setting.get('ai_enabled',bridge.condition!='A');practice=bool(setting.get('practice'))
 registered=bool(getattr(sc,'research_participant_id',None))
 record=read(bridge.research,sc.session) if registered else getattr(sc,'test_survey',None)
 version=(record or {}).get('schema_version',VERSION)
 if body is not None:
  if practice:raise ValueError('연습에는 설문이 없어요.')
  clean=validate(body.get('answers'),ai,body.get('submit') is True,version)
  if registered:
   if not bridge.research.flush_events(timeout=.5):raise ValueError('주행 기록을 저장 중입니다. 잠시 후 다시 제출해 주세요.')
   record=save(bridge.research,sc.session,clean,ai,body.get('submit') is True)
  else:
   from research_store import utc
   if not record or not record.get('submitted_utc'):
    record=dict(schema_version=version,answers=clean,submitted_utc=utc() if body.get('submit') is True else None);sc.test_survey=record
 return dict(session_id=sc.session,required=not practice,recording=registered,schema=schema(ai,version),record=record,profile=bridge.profile,condition='AI_ON' if ai else 'AI_OFF')

def pending(bridge):
 sc=bridge.scenario
 if not sc or not sc.completed or not getattr(sc,'research_participant_id',None):return False
 if (getattr(bridge,'experiment_spec',None) or {}).get('practice'):return False
 record=read(bridge.research,sc.session)
 return not record or not record.get('submitted_utc')

def export_csv(store,date=None):
 import csv,io
 from research_store import safe_csv,experiment_date
 keys=list(dict.fromkeys([k for k,_,_ in CORE+ON]+[q['id'] for key in ('off','on') for section in (SURVEY[key],SURVEY_1207[key],SURVEY['legacy'][key]) for q in section['questions']]+['O5a','O5b']))
 with store.lock,store.db() as db:
  rows=db.execute('SELECT s.*,t.profile,t.condition,t.language,t.started_utc,t.created_utc,p.name FROM surveys s JOIN trials t ON t.id=s.trial_id JOIN participants p ON p.id=t.participant_id ORDER BY s.saved_utc').fetchall()
 out=io.StringIO(newline='');w=csv.writer(out);w.writerow(['experiment_date','participant','trial_id','scenario','condition','language','schema_version','saved_utc','submitted_utc',*keys])
 for r in rows:
  day=experiment_date(r['started_utc'] or r['created_utc'])
  if date and day!=date:continue
  a=json.loads(r['answers']);w.writerow([safe_csv(x) for x in [day,r['name'],r['trial_id'],r['profile'],r['condition'],r['language'],r['schema_version'],r['saved_utc'],r['submitted_utc'],*(a.get(k) for k in keys)]])
 return out.getvalue().encode('utf-8-sig')
