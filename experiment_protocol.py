"""Participant study orchestration; does not replace the physical controller."""
import re
TRIALS=[('practice','night',True),('s1_off','congestion',False),('s1_on','congestion',True),('s2_off','night',False),('s2_on','night',True)]
def spec(index,order=0):
 if type(index) is not int or not 0<=index<len(TRIALS):raise ValueError('Invalid trial index')
 key,profile,ai=TRIALS[index]
 return dict(index=index,trial_key=key,profile=profile,ai_enabled=ai,practice=key=='practice',option_order=int(order)%2)
# Card names and details follow the final passenger design. Action IDs stay the same for the records.
FINAL_OPTIONS={
 'congestion':[('widen','서행 상태 유지하기','차량의 현재 판단에 따른 주행 상태를 유지해요'),
               ('merge','1차로로 차선 변경하기','안전한 공간이 확보되면 1차로로 이동해요'),
               ('highbeam','앞차에 상향등 깜빡이기','상향등을 한 번 깜빡여 전방 차량에 가속 신호를 보내요')],
 'night':[('widen','안전거리 넓혀 유지하기','차량의 현재 판단에 따른 주행 상태를 유지해요'),
          ('pass','옆 차로로 추월하기','안전한 공간이 확보되면 옆 차로로 이동해 이상 주행 차량을 지나가요'),
          ('horn','앞차에 경적 울리기','경적을 한 번 울려 앞차에게 주의 알림을 보내요')]}
def options(profile,order=0):
 from midterm_study import option
 rows=[option(*row) for row in FINAL_OPTIONS['congestion' if profile=='congestion' else 'night']]
 return rows if not order else rows[2:]+rows[:2]
def intent(text,profile):
 t=re.sub(r'\s+','',str(text)).lower()
 if len(t)>1000:raise ValueError('요청은 1000자 이내로 입력해 주세요.')
 # Preserve unsupported route requests, rather than disguising them as a merge.
 if any(w in t for w in ('출구','다른길','돌아가','경로','exit','reroute')):return None
 if any(w in t for w in ('하지마','하지말','지말','지마','말고','취소','좁혀','가까이','donot',"don't",'不要','closer','缩短')):return None
 if any(w in t for w in ('왜','무슨상황','어떤상황','설명','why','explain','为什么','说明')):return 'explain'
 if any(w in t for w in ('알려','알림','notify','letmeknow','tellme','warnme','通知','提醒')):return 'notify'
 if any(w in t for w in ('거리','간격','떨어','distance','gap','room','space','车距','距离')) and any(w in t for w in ('넓','더','벌','확보','떨어','increase','more','拉大','拉开','扩大','加大')):return 'widen'
 if any(w in t for w in ('상향등','하이빔','highbeam','flashyourlights','远光灯','闪大灯')):return 'highbeam' if profile=='congestion' else None
 if profile!='congestion' and any(w in t for w in ('경적','클락','클랙','빵','horn','鸣笛','喇叭')):return 'horn'
 passing=any(w in t for w in ('추월','앞질','overtake','超车')) or ('pass' in t and 'passenger' not in t)
 lane=any(w in t for w in ('1차로','일차로','왼쪽','leftlane','左侧车道','左车道')) and any(w in t for w in ('가줘','가줘요','가 줘','진입','이동','가자','가도','go','move','change','驶入'))
 if passing or lane:return 'merge' if profile=='congestion' else 'pass'
 if any(w in t for w in ('그냥','유지','기다릴','maintain','keepgoing','keepdriving','保持','等待')):return 'maintain'
 return None
class Protocol:
 def __init__(self,study,setting):
  self.study=study;self.setting=dict(setting);self.watch=False;self.notified=False;self.clear_s=0.;self.watch_at=None
  self.feedback='';self.last_request=None;self.temperature=21.;self.notice_id=0;self.request_serial=0;self.level=0
  self.sc.log('experiment_trial_assigned',**self.setting)
 def request(self,action):
  if action=='explain':
   from midterm_study import COPY
   title,situation,behavior=COPY[self.sc.profile]
   self.feedback=situation+' '+behavior;self.last_request='explain';self.request_serial+=1
   self.sc.log('experiment_explanation_only');return self.feedback
  if action=='maintain':
   self.stop_watch();self.last_request='maintain';self.feedback='현재 주행을 유지해요.';self.request_serial+=1
   self.sc.log('experiment_maintain');return self.feedback
  if action=='notify':
   self.watch=True;self.watch_at=self.sc.elapsed;self.notified=False;self.clear_s=0.
   self.watch_gap=self.sc.gap
   self.last_request='notify';self.feedback='상황 변화를 확인하고 알려드릴게요.';self.request_serial+=1
   self.sc.log('experiment_watch_started');return self.feedback
  return None
 def stop_watch(self):
  self.watch=False;self.notified=False;self.clear_s=0.
 @property
 def sc(self):return self.study.sc
 def tick(self,dt,driving):
  if not driving:return
  b=self.study.bridge
  if self.setting['practice']:
   if self.sc.elapsed>=120 and self.study.phase=='idle':
    self.study.action='practice_end';self.study.phase='stopping';self.study.status='achieved'
    self.study.summary=self.study.feedback='연습을 마치고 차량을 정차하고 있어요.'
    self.sc.log('experiment_practice_finishing')
   return
  if self.watch and not self.notified:
   from midterm_study import rear_approach_clear
   from fallen_cargo import left_lane_clear
   if self.sc.profile=='congestion':ready=left_lane_clear(b) and rear_approach_clear(b)
   else:
    lead=b.vehicles[1];gap=max(0.,lead['s']-b.ego_s-lead['extent'].x-b.vehicles[0]['extent'].x)
    ready=gap<max(3.,self.watch_gap-2.) or abs(lead['offset'])>2.
   self.clear_s=self.clear_s+dt if ready else 0.
   if self.clear_s>=1.5:
    self.notified=True;self.notify_at=self.sc.elapsed;self.notice_id+=1
    self.notice='왼쪽 차로에 진입할 여유가 확인됐어요. 이동하려면 대응을 선택해 주세요.' if self.sc.profile=='congestion' else '앞차의 움직임과 차간 거리에 주의가 필요해요. 대응을 선택할 수 있어요.'
    self.feedback=self.notice;self.sc.log('experiment_watch_notified',summary=self.notice)
  if self.watch and self.notified and self.sc.elapsed-self.notify_at>=20:
   self.watch=False;self.study.action='notify';self.study.status='achieved';self.study.summary=self.notice;self.study.feedback=self.notice;self.study.phase='stopping'
   self.study.observed=20.
 def enrich(self,data):
  if not data.get('connected'):return data
  data['experiment']=dict(self.setting,watching=self.watch,notified=self.notified,notice=getattr(self,'notice',''),notice_id=self.notice_id,
                          feedback=self.feedback,last_request=self.last_request,temperature=self.temperature,request_serial=self.request_serial)
  event=data['session']['navigation']['research_event']
  if not self.setting['ai_enabled'] or self.setting['practice']:
   event.update(active=False,options=[],description='',situation='',vehicle_action='',title='경로를 따라 주행',narration={},live_detail='',feedback='');event.pop('headline',None)
   data['session']['navigation'].update(title='경로를 따라 주행',body='')
   data['passive']={}
  else:
   from midterm_study import option
   event['options']=[*options(self.sc.profile,self.setting['option_order']),option('maintain','그냥 둘게요','현재 주행을 유지해요.')];event['experiment']=data['experiment']
   if self.notified:event.update(feedback=self.notice)
   elif self.feedback and self.study.phase=='idle':event['feedback']=self.feedback
  return data

def traffic_targets(profile,elapsed,practice=False,settled=False):
 from traffic_intro import lead_targets
 return lead_targets(profile,elapsed,practice,settled)
