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
 const progress=new RunProgress(saved);let selecting=false,endArmed=0,latest=null;
 function persist(){sessionStorage.setItem('lab-final-progress',JSON.stringify(progress.json()))}
 function marks(){
  const next=[0,1,2,3,4].find(i=>!progress.done.has(i));
  for(const [i,b] of [...$('rounds').children].entries()){b.classList.toggle('current',i===progress.current);b.classList.toggle('done',progress.done.has(i)&&i!==progress.current);b.classList.toggle('next',i===next&&i!==progress.current);const state=i===progress.current?'진행 중':progress.done.has(i)?'완료':i===next?'다음':'대기';b.dataset.stateLabel=window.HongikLocale?.t(state)||state}
  $('now-round').textContent=progress.current===null?'선택 전':labels[progress.current].replace('\n',', ');
 }
 async function get(path,allowUnavailable=false){const r=await fetch(path),d=await r.json();if(!r.ok||(!allowUnavailable&&d.error))throw Error(d.error||'연결을 확인해 주세요.');return d}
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
   }catch(e){$('status').textContent=e.message}finally{selecting=false}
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
   const v=await get('/api/stt/status',true);$('speech').textContent=v.state==='ready'?'로컬 STT 준비 완료 (한국어, 영어, 중국어)':v.error||'음성 모델 준비 중 또는 대기 중';
  }catch(e){$('status').textContent='실행 서버 연결을 확인해 주세요. '+e.message}
  setTimeout(poll,3000);
 }
 addEventListener('hongik-language-changed',marks);
 marks();poll();
})(globalThis);
