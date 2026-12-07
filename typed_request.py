"""Keep typed research responses verbatim; confirmation ends a trial via normal stopping."""
import uuid

COPY={
 'ko':('를 실행할까요?','입력한 요청을 기록하고 감속·정차 후 회차를 종료합니다.'),
 'en':('Execute this request?','Your request is recorded. The trial will end after slowing to a stop.'),
 'zh':('要执行此请求吗？','已记录您的请求。车辆减速停车后结束本轮实验。')
}

def handle(study,body,text):
 sc=study.sc;p=study.protocol
 lang=body.get('language','ko');lang=lang if lang in COPY else 'ko'
 pending=getattr(p,'typed_pending',None)
 token=body.get('confirmation_token')
 if body.get('cancel') is True:
  if pending and token==pending['token']:
   sc.log('experiment_typed_request_cancelled',client_event=dict(input_source='text',transcript=pending['text']))
   p.typed_pending=None
  return dict(supported=True,action='typed_request',message='')
 if body.get('execute') is True:
  accepted=getattr(p,'typed_accepted',None)
  if accepted and token==accepted['token'] and text==accepted['text']:
   return accepted['response']
  if not pending or not token or token!=pending['token'] or text!=pending['text']:
   raise ValueError('입력한 원문을 다시 확인한 뒤 실행해 주세요.')
  if not sc.onset:raise ValueError('상황 알림 후 요청을 실행해 주세요.')
  if study.phase!='idle':raise ValueError('진행 중인 요청이 끝난 뒤 다시 요청해 주세요.')
  # Reuse the same stopping phase and physical stationary check as trial ending.
  p.stop_watch();study.action='typed_request';study.phase='stopping';study.stopped=0.
  study.status='accepted';study.started_at=sc.elapsed
  study.summary=study.feedback=COPY[lang][1]
  sc.last_action='typed_request';sc.feedback=study.feedback;sc.outcome.phase='stopping'
  sc.log('navigation_execution_confirmed',action='typed_request',
         client_event=dict(input_source='text',transcript=text))
  response=dict(supported=True,action='typed_request',message=COPY[lang][1],ending=True)
  p.typed_accepted=dict(token=token,text=text,response=response);p.typed_pending=None
  return response
 token=uuid.uuid4().hex
 p.typed_pending=dict(token=token,text=text)
 sc.log('experiment_free_request',client_event=dict(transcript=text,input_source='text',choice='study_typed_request'))
 sc.log('navigation_study_choice',client_event=dict(transcript=text,input_source='text',choice='study_typed_request'))
 message="‘"+text+"’"+COPY[lang][0] if lang=='ko' else COPY[lang][0]+" “"+text+"”"
 return dict(supported=True,action='typed_request',message=message,confirmation_token=token)
