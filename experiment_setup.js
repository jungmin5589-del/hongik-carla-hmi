/* Operator-only experiment setup. Participant navigation remains unchanged. */
(function(root){
 'use strict';
 class RunProgress{
  constructor(value={}){this.current=value.current??null;this.session=value.session||null;this.owner=value.owner||null;this.done=new Set(value.done||[])}
  select(index){this.current=index;this.session=null}
  reset(owner=null){this.current=null;this.session=null;this.owner=owner;this.done.clear()}
  observe(state){
   if(state.phase!=='live'||this.current===null||state.experiment_index!==this.current)return;
   if(!this.session&&!state.completed)this.session=state.session;
   if(this.session&&this.session===state.session&&state.completed)this.done.add(this.current);
  }
  json(){return {current:this.current,session:this.session,owner:this.owner,done:[...this.done]}}
 }
 if(typeof module!=='undefined'&&module.exports){module.exports={RunProgress};return}
 const $=id=>document.getElementById(id),labels=['연습\n2분','S1 정체\nAI OFF','S1 정체\nAI ON','S2 졸음운전\nAI OFF','S2 졸음운전\nAI ON'];
 let saved={};try{saved=JSON.parse(sessionStorage.getItem('lab-final-progress')||'{}')}catch{}
 const progress=new RunProgress(saved);let selecting=false,endArmed=0,latest=null,polling=false,pollTimer=null,lastSpeechCheck=0;
 function persist(){sessionStorage.setItem('lab-final-progress',JSON.stringify(progress.json()))}
 function marks(){
  const next=[0,1,2,3,4].find(i=>!progress.done.has(i));
  for(const [i,b] of [...$('rounds').children].entries()){b.classList.toggle('current',i===progress.current);b.classList.toggle('done',progress.done.has(i)&&i!==progress.current);b.classList.toggle('next',i===next&&i!==progress.current);const state=i===progress.current?'진행 중':progress.done.has(i)?'완료':i===next?'다음':'대기';b.dataset.stateLabel=window.HongikLocale?.t(state)||state}
  $('now-round').textContent=progress.current===null?'선택 전':labels[progress.current].replace('\n',', ');
 }
 async function get(path,allowUnavailable=false){const r=await fetch(path,{signal:AbortSignal.timeout(5000)}),d=await r.json();if(!r.ok||(!allowUnavailable&&d.error))throw Error(d.error||'연결을 확인해 주세요.');return d}
 async function post(path,body){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}),d=await r.json();if(!r.ok||d.error)throw Error(d.error||'요청을 처리하지 못했어요.');return d}
 for(let i=0;i<labels.length;i++){
  const b=document.createElement('button');b.textContent=labels[i];
  b.onclick=async()=>{
   if(selecting)return;selecting=true;for(const item of $('rounds').children)item.disabled=true;
   try{
    const name=$('name').value.trim(),test=$('test').checked;if(!test&&!name)throw Error('참가자 ID를 입력하거나 테스트를 선택해 주세요.');
    let {participant}=await get('/api/participant/current');
    if(test&&participant){await post('/api/participant/clear',{});participant=null}
    else if(!test&&participant?.name!==name){const r=await post('/api/participant',{name});participant=r.participant||r}
    const owner=test?'test':participant?.id;
    if(progress.owner!==owner)progress.reset(owner);
    await post('/api/select',{experiment_index:i,option_order:Number($('order').value),open_navigation:true,language:$('passenger-language').value,voice_output:$('voice-output').value});
    progress.select(i);persist();marks();$('status').textContent=labels[i].replace('\n',', ')+' 준비 중';
   }catch(e){$('status').textContent=e.message}finally{selecting=false;poll()}
  };$('rounds').append(b);
 }
 $('new-participant').onclick=async()=>{
  if(latest?.active)return;
  try{await post('/api/participant/clear',{});progress.reset();persist();marks();$('name').value='';$('test').checked=false;$('status').textContent='새 참가자 ID를 입력해 주세요. 기존 실험 기록은 보존됩니다.';$('name').focus()}catch(e){$('status').textContent=e.message}
 };
 $('stt').onclick=async()=>{try{const r=await post('/api/stt/start',{});$('speech').textContent=r.message||r.state}catch(e){$('speech').textContent=e.message}};
 $('end').onclick=async()=>{
  if(!endArmed){$('end').classList.add('armed');$('end').textContent='한 번 더 누르면 회차를 중단해요';endArmed=setTimeout(()=>{endArmed=0;$('end').classList.remove('armed');$('end').textContent='회차 중단, 감속 정차'},3000);return}
  clearTimeout(endArmed);endArmed=0;$('end').classList.remove('armed');$('end').textContent='회차 중단, 감속 정차';
  try{const s=await get('/state');await post('/api/experiment/end',{session_id:s.scenario?.session});$('status').textContent='회차 중단, 감속 정차 중'}catch(e){$('status').textContent=e.message}
 };
 function syncText(s){
  if(s.error)return 'Drive 동기화 오류 · PC 원본은 유지됩니다';
  if(s.state==='written-to-drive-folder')return 'Drive 동기화 폴더에 복사 완료 · 클라우드 업로드는 Drive 앱에서 확인';
  if(s.state==='waiting-for-drive-desktop')return 'PC 저장 중 · 이 PC의 Google Drive 연결 확인 필요';
  return 'PC 저장 중 · Google Drive 연결 미설정';
 }
 async function poll(){
  if(polling)return;clearTimeout(pollTimer);polling=true;
  try{
   const s=await get('/api/experiment/status');latest=s;
   if(s.participant&&progress.owner===s.participant.id&&!$('name').value)$('name').value=s.participant.name;
   progress.observe(s);persist();marks();
   const state=s.guard?'주행 중단':s.completed?'회차 종료, 설문 제출 후 다음 회차':s.active?'주행 중 '+Math.floor(s.elapsed_s/60)+'분 '+Math.floor(s.elapsed_s%60)+'초':s.phase==='live'?(s.ready?'준비 완료, 탑승객 출발 대기':'카메라와 주행 제어 준비 중'):'대기';
   $('now-state').textContent=state;for(const b of $('rounds').children)b.disabled=selecting||s.phase==='preparing'||s.active;
   $('new-participant').disabled=s.active||s.phase==='preparing';
   if(s.guard||s.error)$('status').textContent=s.guard||s.error;
   else if(s.phase==='live')$('status').textContent=s.completed?'회차 종료. 설문과 인터뷰를 마친 뒤 다음 회차를 선택하세요.':s.active?'주행 중 · 내비게이션에서 상황과 대응 확인':s.ready?'준비 완료. 내비게이션에서 출발하세요.':'카메라와 주행 제어 준비 중';
   $('recording-state').textContent=s.recording?'현재 회차: 참가자 기록 저장 중 · 설문과 UX·주행 신호를 같은 회차에 보관':s.phase==='live'?'현재 회차: 참가자 없는 테스트 · 설문은 실험 DB에 저장되지 않음':'참가자 ID를 등록하고 회차를 선택하면 실험 기록이 저장됩니다.';
   $('recording-state').dataset.recording=String(s.recording);$('sync-state').textContent=syncText(s.sync||{});
   $('build-state').textContent='실행 버전 '+s.revision+' · 모션 '+(s.motion_enabled?'ON':'OFF');
   // Speech-model status must not delay trial buttons or recording status.
   if(Date.now()-lastSpeechCheck>10000){lastSpeechCheck=Date.now();get('/api/stt/status',true).then(v=>{
    $('speech').textContent=v.state==='ready'?'로컬 STT 준비 완료 (한국어, 영어, 중국어)':v.error||'음성 모델 준비 중 또는 대기 중';
   }).catch(()=>{$('speech').textContent='음성 모델 준비 중 또는 대기 중'})}

  }catch(e){$('status').textContent='실행 서버 연결을 확인해 주세요. '+e.message}
  polling=false;pollTimer=setTimeout(poll,1000);
 }
 addEventListener('hongik-language-changed',marks);
 marks();poll();
})(globalThis);

(()=>{
'use strict';
const $=id=>document.getElementById(id);
if(typeof document==='undefined'||!document.getElementById('questionnaires'))return;
const path='/api/experiment/questionnaires';
const rounds=$('questionnaire-rounds'),dialog=$('interview-dialog'),fields=$('interview-fields');
const form=$('interview-form'),status=$('interview-status'),closing=$('closing-interview'),startFinal=$('start-final');
let dashboard=null,editing=null,saving=false,loading=false;
const profileName=profile=>profile==='congestion'?'S1 정체':'S2 졸음운전';
const roundName=round=>profileName(round.profile)+', '+(round.condition==='AI_ON'?'AI O':'AI X');

async function request(body,endpoint=path){
 const response=await fetch(endpoint,body?{
  method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)
 }:{cache:'no-store'});
 const data=await response.json();
 if(!response.ok||data.error)throw Error(data.error||'기록 서버 연결을 확인해 주세요.');
 return data;
}
const displayPath='/api/experiment/interview-question';
const displayStatus=$('interview-display-status'),endQuestion=$('end-interview-question');
let activeQuestion=null,changingQuestion=false;
const sameQuestion=(a,b)=>a.id===b.id&&a.trial_id===b.trial_id;

function updateQuestionControls(message=''){
 displayStatus.textContent=message;
 endQuestion.hidden=!editing?.id||!activeQuestion;
 endQuestion.disabled=changingQuestion;
 for(const row of editing?.rows||[]){
  if(!row.show)continue;
  row.show.setAttribute('aria-pressed',String(Boolean(activeQuestion&&sameQuestion(activeQuestion.question,row.question))));
  row.show.disabled=changingQuestion||!editing.canDisplay;
 }
}
function clearQuestion(){
 const current=activeQuestion;
 if(!current)return;
 if(current.clearing)return current.clearing;
 current.clearing=request({owner:current.owner,action:'clear',presentation_id:current.presentationId},displayPath)
  .then(()=>{if(activeQuestion===current){activeQuestion=null;updateQuestionControls()}})
  .finally(()=>{current.clearing=null});
 return current.clearing;
}
async function showQuestion(row){
 if(changingQuestion||row.field.hidden||!editing?.canDisplay)return;
 const editor=editing,{question}=row;
 changingQuestion=true;
 updateQuestionControls();
 let message='';
 try{
  if(activeQuestion?.clearing)await activeQuestion.clearing;
  if(editing!==editor||!dialog.open||!row.field.isConnected||row.field.hidden)return;
  const selected=editor.rows.find(row=>row.question.id==='X3a')?.read();
  const result=await request({owner:editor.owner,action:'show',trial_id:editor.id,question_id:question.id,question_trial_id:question.trial_id,wanted:selected,gate_answer:editor.rows.find(row=>row.question.id===question.answer_when)?.read()},displayPath);
  activeQuestion={owner:editor.owner,question,presentationId:result.presentation_id};
  if(editing!==editor||!dialog.open||row.field.hidden)await clearQuestion();
 }catch(e){message=e.message}
 finally{changingQuestion=false;updateQuestionControls(message)}
}
async function dismissQuestion(){
 try{await clearQuestion()}
 catch(e){updateQuestionControls(e.message)}
}
endQuestion.onclick=dismissQuestion;

function updateDashboard(data){
 const changed=JSON.stringify(dashboard?.trials)!==JSON.stringify(data.trials);
 if(editing&&editing.owner!==data.owner&&dialog.open)endInterview();
 dashboard=data;
 if(editing?.id){
  editing.canDisplay=data.trials.find(t=>t.id===editing.id)?.can_display;
  updateQuestionControls(displayStatus.textContent);
 }
 if(changed){
  rounds.replaceChildren();
  for(const round of [...data.trials].reverse()){
   const button=document.createElement('button');
   button.type='button';button.className='btn-secondary';
   button.textContent=roundName(round)+(round.record?' (저장됨)':'');
   button.onclick=()=>openInterview(round.id);
   rounds.append(button);
  }
 }
 $('questionnaire-status').textContent=data.trials.length?'완료한 회차를 선택해 인터뷰를 기록하세요.':'주행이 끝나면 해당 회차의 인터뷰를 기록할 수 있어요.';
 closing.disabled=!data.closing.ready||saving;
 startFinal.disabled=!data.closing.record||data.final.started||saving;
 $('open-final').hidden=!(window.HMIDemo&&data.final.started&&!data.final.submitted);
 $('final-status').textContent=data.final.submitted?'마지막 설문 제출 완료':data.final.started?'태블릿에서 응답 대기 중':data.closing.ready?'녹화 인터뷰를 저장하면 마지막 설문을 시작할 수 있어요.':'모든 본 주행 후 녹화 인터뷰를 열 수 있어요.';
 if(dialog.open&&editing?.id){
  const questions=data.trials.find(t=>t.id===editing.id)?.schema.questions;
  if(questions&&questions.map(q=>q.id).join()!==editing.rows.map(row=>row.question.id).join()){
   const answers=readAnswers(false);
   renderFields(questions,answers);
  }
 }
}
async function refresh(){
 if(loading||saving)return;
 loading=true;
 try{const data=await request();if(!saving)updateDashboard(data)}
 catch{$('questionnaire-status').textContent='인터뷰 기록을 불러오지 못했어요.'}
 finally{loading=false}
}

function rankControl(question,value){
 const order=Array.isArray(value)?[...new Set(value.filter(card=>question.options.includes(card)))]:[];
 const group=document.createElement('div');
 group.id='interview-cards';
 const buttons=question.options.map(option=>{
  const button=document.createElement('button');
  button.type='button';button.className='btn-secondary';
  const name=document.createElement('span'),rank=document.createElement('strong');
  name.textContent=option;button.append(name,rank);
  button.onclick=()=>{
   const index=order.indexOf(option);
   if(index===-1)order.push(option);else order.splice(index,1);
   update();
  };
  group.append(button);
  return {button,rank,option};
 });
 function update(){
  for(const {button,rank,option} of buttons){
   const position=order.indexOf(option)+1;
   button.setAttribute('aria-pressed',String(position>0));
   rank.textContent=position?position+'위':'';
  }
 }
 update();
 return {element:group,value:()=>[...order]};
}
function renderFields(questions,answers){
 fields.replaceChildren();
 editing.rows=questions.map(question=>{
  const field=document.createElement('fieldset'),legend=document.createElement('legend'),id=document.createElement('span');
  id.className='interview-id';id.textContent=question.id;
  legend.append(id,document.createTextNode(question.label));field.append(legend);
  const value=question.trial_id?answers[question.id]?.[question.trial_id]:answers[question.id];
  if(question.hint||question.trial_id){
   const hint=document.createElement('p');
   hint.className='muted';
   hint.textContent=[question.trial_id?profileName(question.profile):'',question.elapsed_s==null?'':'주행 '+question.elapsed_s+'초',question.hint].filter(Boolean).join(', ');
   field.append(hint);
  }
  let read;
  if(question.kind==='rank'){
   const control=rankControl(question,value);
   field.append(control.element);read=control.value;
  }else if(question.kind==='yesno'){
   for(const [option,label] of [['yes','예'],['no','아니오']]){
    const choice=document.createElement('label'),input=document.createElement('input');
    input.type='radio';input.name=question.id;input.value=option;input.checked=value===option;
    choice.append(input,document.createTextNode(label));field.append(choice);
    input.onchange=updateConditions;
   }
   read=()=>field.querySelector('input:checked')?.value;
  }else if(question.kind==='seconds'){
   const label=document.createElement('label'),input=document.createElement('input');
   input.type='number';input.min='0';input.step='any';input.value=value??'';
   label.append(document.createTextNode('주행 시간(초)'),input);field.append(label);
   read=()=>input.value===''?undefined:input.valueAsNumber;
  }else{
   const input=document.createElement('textarea');
   input.rows=3;input.maxLength=1000;input.value=value??'';
   input.setAttribute('aria-label',question.label);field.append(input);
   read=()=>input.value;
  }
  const row={question,field,read};
  if(editing.id&&!question.display_parent){
   const actions=document.createElement('div'),show=document.createElement('button');
   actions.className='interview-question-actions';
   show.type='button';show.className='btn-secondary';show.textContent='질문 띄우기';
   show.setAttribute('aria-pressed',String(Boolean(activeQuestion&&sameQuestion(activeQuestion.question,question))));
   show.disabled=changingQuestion||!editing.canDisplay;
   show.onclick=()=>showQuestion(row);
   actions.append(show);field.append(actions);
   row.show=show;
  }
  fields.append(field);
  return row;
 });
 for(const row of editing.rows){
  if(!row.question.display_parent)continue;
  const parent=editing.rows.find(p=>p.question.id===row.question.display_parent);
  if(parent){row.field.classList.add('interview-followup');parent.field.append(row.field)}
 }
 updateConditions();
}
function updateConditions(){
 const wants=editing.rows.find(row=>row.question.id==='X3a')?.read()==='yes';
 for(const {question,field} of editing.rows){
  if(question.when!=='wanted'&&!question.answer_when)continue;
  const enabled=question.answer_when?editing.rows.find(row=>row.question.id===question.answer_when)?.read()==='yes':wants;
  field.hidden=field.disabled=!enabled;
  if(!enabled&&activeQuestion&&sameQuestion(activeQuestion.question,question))dismissQuestion();
 }
}
function readAnswers(validate=true){
 const result={};
 for(const {question,field,read} of editing.rows){
  if(field.hidden)continue;
  const value=read();
  if(value===undefined||value===''||(Array.isArray(value)&&!value.length))continue;
  if(validate&&question.kind==='rank'&&value.length!==question.options.length)throw Error('카드 '+question.options.length+'장의 순위를 모두 정해 주세요.');
  if(question.trial_id)(result[question.id]??={})[question.trial_id]=value;
  else result[question.id]=value;
 }
 return result;
}
function openInterview(id=null){
 const round=dashboard.trials.find(t=>t.id===id);
 const source=round?{questions:round.schema.questions,record:round.record}:dashboard.closing;
 editing={owner:dashboard.owner,id,canDisplay:round?.can_display,rows:[]};
 $('interview-title').textContent=round?roundName(round)+' 인터뷰':'녹화 인터뷰';
 status.textContent='';
 const display=dashboard.display;
 if(id&&!activeQuestion&&display?.trial_id===id){
  const question=source.questions.find(q=>q.id===display.question_id&&q.trial_id===display.question_trial_id);
  if(question)activeQuestion={owner:editing.owner,question,presentationId:display.presentation_id};
 }
 renderFields(source.questions,source.record?.answers||{});
 updateQuestionControls();
 dialog.showModal();
}
closing.onclick=()=>openInterview();
function endInterview(){
 editing=null;
 dismissQuestion();
 if(dialog.open)dialog.close();
}
$('close-interview').onclick=endInterview;
dialog.addEventListener('cancel',event=>{event.preventDefault();endInterview()});
dialog.addEventListener('close',()=>{if(editing&&!dialog.open)endInterview()});
form.onsubmit=async event=>{
 event.preventDefault();
 if(!editing||saving)return;
 const current=editing,submit=form.querySelector('button[type=submit]');
 saving=true;submit.disabled=true;
 try{
  const answers=readAnswers();
  const data=await request({
   owner:current.owner,action:current.id?'save-round':'save-closing',trial_id:current.id,answers
  });
  saving=false;updateDashboard(data);
  if(editing===current)status.textContent='저장했어요.';
 }catch(e){if(editing===current)status.textContent=e.message}
 finally{saving=false;submit.disabled=false}
};
startFinal.onclick=async()=>{
 if(!dashboard||saving)return;
 saving=true;startFinal.disabled=true;
 try{
  const data=await request({owner:dashboard.owner,action:'start-final'});
  saving=false;updateDashboard(data);
 }catch(e){
  $('final-status').textContent=e.message;
  startFinal.disabled=false;
 }finally{saving=false}
};
refresh();
setInterval(refresh,3000);
})();
