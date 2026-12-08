/* Completed-drive questionnaire and explicit passenger emergency confirmation. */
(()=>{'use strict';
let data=null,session=null,pack=null,loading=false,roundLoaded=false,timer=null,advanceTimer=null;
let saving=Promise.resolve(),finalSubmitting=false,finalSeen=null;
const dialog=document.createElement('dialog');dialog.id='post-drive-survey';dialog.setAttribute('aria-labelledby','post-survey-title');
dialog.innerHTML='<header><h2 id="post-survey-title">주행 후 설문</h2><button type="button" id="survey-close" aria-label="설문 닫기">×</button></header><form id="survey-form"><div id="survey-body"><p id="survey-context"></p><p id="survey-recording"></p><div id="survey-questions"></div></div><div id="survey-actions"><p id="survey-save" role="status" aria-live="polite"></p><button type="submit" id="survey-submit">설문 제출</button><button type="button" id="survey-next" hidden>다음 회차 선택</button></div></form><div id="survey-thanks" data-ko="off" tabindex="-1" hidden><h2 id="survey-thanks-title">감사합니다.</h2><p id="survey-thanks-message">잠시 기다려 주세요.</p></div><div id="survey-verbal" data-ko="off" tabindex="-1" hidden><p>말로 대답해 주세요</p><h2 id="survey-verbal-title"></h2><ul id="survey-verbal-cards" hidden></ul><ul id="survey-verbal-followups" hidden></ul></div>';
const reopen=document.createElement('button');reopen.id='survey-reopen';reopen.textContent='주행 후 설문 작성';reopen.hidden=true;document.body.append(dialog,reopen);
const style=document.createElement('style');style.textContent='#post-drive-survey,#emergency-confirm{width:min(760px,94vw);max-height:88vh;overflow:auto;border:0;border-radius:20px;padding:28px;font-family:Pretendard,Arial,sans-serif;font-size:17px;font-weight:600;line-height:1.65;color:#171a20}#post-drive-survey::backdrop,#emergency-confirm::backdrop{background:#12223888}#post-drive-survey header{display:flex;justify-content:space-between;align-items:center}#post-drive-survey fieldset{border:1px solid #dbe3ef;border-radius:12px;margin:20px 0;padding:16px}#post-drive-survey textarea{display:block;width:96%;min-height:78px;font:inherit;border:1px solid #b8c7db;border-radius:8px;margin-top:10px;padding:8px}#post-drive-survey label{display:inline-flex;gap:5px;margin:8px}#post-drive-survey button,#emergency-confirm button,#survey-reopen{font:inherit;padding:12px 18px;border:0;border-radius:10px;background:#3e6ae1;color:white;cursor:pointer;margin:6px}#survey-reopen{position:fixed;right:20px;bottom:22px;z-index:1900}#post-drive-survey h2,#emergency-confirm h2{font-size:28px;font-weight:800;letter-spacing:-.035em}#post-drive-survey legend{font-size:18px;font-weight:750;letter-spacing:-.02em}#post-drive-survey label{font-weight:650}#post-drive-survey textarea{font-weight:550}#survey-recording,#survey-save,#post-drive-survey small{font-weight:500}#post-drive-survey button,#emergency-confirm button,#survey-reopen{font-family:Pretendard,Arial,sans-serif;font-weight:700}#post-drive-survey small{display:block;color:#65748a}#survey-save{min-height:24px}#survey-progress{display:flex;align-items:center;gap:16px;margin:8px 0 4px;color:#65748a;font-size:16px}#survey-progress i{flex:1;height:8px;border-radius:4px;background:#e6ebf2;overflow:hidden}#survey-progress b{display:block;height:100%;background:#3e6ae1;transition:width .25s}#survey-pager{display:flex;justify-content:space-between;gap:16px;margin-top:8px}#survey-pager button{background:white!important;color:#3e6ae1!important;border:1px solid #c9d6ef!important}#survey-pager button:disabled{opacity:.4}#post-drive-survey.paged fieldset{min-height:220px}#post-drive-survey .interview-only{display:none!important}#emergency-confirm p{font-size:20px;line-height:1.6}#emergency-confirm .emergency-actions{display:flex;gap:16px;margin-top:24px}#emergency-confirm .emergency-actions button{flex:1;min-height:76px;margin:0;font-size:20px}#emergency-no{background:white!important;color:#26354c!important;border:1px solid #c9d3e3!important}#emergency-yes{background:#d93a3a!important}#emergency-toast{position:fixed;left:50%;bottom:160px;transform:translateX(-50%);z-index:2000;margin:0;padding:18px 28px;border-radius:14px;background:#2b1515;color:white;font:700 20px Pretendard,Arial,sans-serif}#emergency-toast[hidden]{display:none}#post-drive-survey [hidden],#survey-reopen[hidden]{display:none!important}#post-drive-survey .scale-ends>span+span::before{content:", "}';style.textContent+='#post-drive-survey[open]:not(.survey-submitted){display:flex;flex-direction:column;box-sizing:border-box;height:min(88vh,900px);height:min(88dvh,900px);max-height:calc(100dvh - 24px);overflow:hidden;padding:16px 22px}#post-drive-survey header{flex:none}#post-drive-survey header h2{margin:0}#survey-form{display:flex;flex-direction:column;flex:1;min-height:0}#survey-body{flex:1;min-height:0;overflow:auto;overscroll-behavior:contain;padding:0 4px}#survey-actions{flex:none;background:white;border-top:1px solid #dbe3ef;padding-top:6px}#survey-actions #survey-save{margin:4px 0;min-height:0}#survey-actions #survey-pager{margin-top:0}#survey-actions button{min-height:44px}#survey-progress{flex:none}@media(max-height:500px){#post-drive-survey[open]:not(.survey-submitted){height:calc(100dvh - 16px);max-height:calc(100dvh - 16px);padding:8px 12px}#post-drive-survey header h2{font-size:22px}#survey-actions button{margin:2px;padding:8px 12px}#survey-actions #survey-save{font-size:13px}}';document.head.append(style);
const $=id=>document.getElementById(id);
async function request(path,body){
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),8000);
 try{const r=await fetch(path,{...(body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{cache:'no-store'}),signal:controller.signal});const d=await r.json();if(!r.ok||d.error)throw Error(d.error||'저장하지 못했어요.');return d}
 finally{clearTimeout(timeout)}
}
const isFinal=()=>pack?.scope==='final';
const submitted=()=>Boolean(pack?.record?.submitted_utc);
const endpoint=final=>'/api/survey'+(final?'?scope=final':'');
const form=$('survey-form');
const nav=document.createElement('div');
nav.id='survey-pager';
nav.innerHTML='<button type="button" id="survey-prev">이전</button><button type="button" id="survey-forward">다음</button>';
const progress=document.createElement('div');
progress.id='survey-progress';
progress.innerHTML='<span></span><i><b></b></i>';
form.prepend(progress);
$('survey-save').before(nav);
form.noValidate=true;
style.textContent+='#post-drive-survey #survey-form[hidden]{display:none!important}#post-drive-survey.survey-submitted[open]{display:flex;flex-direction:column;justify-content:center;min-height:min(65dvh,600px)}#post-drive-survey.survey-submitted #survey-thanks,#post-drive-survey.survey-submitted #survey-verbal{width:100%;box-sizing:border-box;text-align:center;padding:24px 0}';
let step=0;

let activeMic=null;
function cancelMicrophone(){activeMic?.cancel()}
dialog.addEventListener('close',cancelMicrophone);
addEventListener('pagehide',cancelMicrophone);
function addMicrophone(field,input){
 const button=document.createElement('button'),status=document.createElement('small');
 button.type='button';button.className='survey-voice-button';button.textContent='말로 답하기';status.setAttribute('role','status');
 const level=document.createElement('meter');level.min=0;level.max=1;level.hidden=true;level.setAttribute('aria-label','마이크 입력 레벨');field.append(button,level,status);
 if(!navigator.mediaDevices?.getUserMedia){button.disabled=true;status.textContent='마이크는 HTTPS 또는 이 PC의 로컬 주소에서 사용할 수 있어요.';return}
 button.onclick=async()=>{
  if(activeMic?.button===button){activeMic.finish?.();return}
  cancelMicrophone();
  const sid=session,language=window.HongikLocale?.lang||'ko';
  let stream,context,node,source,timer,finished=false;
  const chunks=[];let samples=0,peak=0;
  const live=()=>activeMic===job&&session===sid&&dialog.open&&input.isConnected;
  const release=()=>{
   clearTimeout(timer);level.hidden=true;if(node){node.onaudioprocess=null;node.disconnect();node=null}
   source?.disconnect();source=null;stream?.getTracks().forEach(track=>track.stop());stream=null;
   if(context){context.close().catch(()=>{});context=null}
  };
  const job={button,cancel(){release();if(activeMic===job)activeMic=null;button.disabled=false;button.textContent='말로 답하기';status.textContent=''}};
  activeMic=job;button.disabled=true;
  status.textContent='마이크 연결 중…';
  try{
   const access=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}});
   if(!live()){access.getTracks().forEach(t=>t.stop());return}
   stream=access;context=new AudioContext();await context.resume();if(!live())return;
   source=context.createMediaStreamSource(stream);node=context.createScriptProcessor(4096,1,1);
   const rate=context.sampleRate;level.hidden=false;source.connect(node);node.connect(context.destination);
   node.onaudioprocess=e=>{
    const frame=new Float32Array(e.inputBuffer.getChannelData(0));chunks.push(frame);samples+=frame.length;
    const rms=Math.sqrt(frame.reduce((sum,x)=>sum+x*x,0)/frame.length);
    level.value=Math.min(1,rms*8);peak=Math.max(peak,rms);
    if(samples>=rate*55)job.finish();
   };
   button.disabled=false;button.textContent='녹음 끝내기';status.textContent='녹음 중 · 최대 55초';
   job.finish=async()=>{
    if(finished||!live())return;finished=true;release();button.disabled=true;status.textContent='음성을 글로 바꾸고 있어요.';
    try{
     if(!samples||peak<.0001)throw Error('말소리가 들리지 않았어요. 마이크 입력을 확인해 주세요.');
     const frames=new Float32Array(samples);let index=0;
     for(const chunk of chunks){frames.set(chunk,index);index+=chunk.length}
     const mono=new Float32Array(Math.floor(samples*16000/rate));
     for(let i=0;i<mono.length;i++){
      const start=Math.floor(i*rate/16000),end=Math.min(samples,Math.max(start+1,Math.floor((i+1)*rate/16000)));
      let sum=0;for(let j=start;j<end;j++)sum+=frames[j];mono[i]=sum/(end-start);
     }
     const {job:id}=await request('/api/stt/transcribe',{purpose:'survey',language,audio:window.HongikPCM([mono],mono.length,16000)});
     const end=Date.now()+120000;
     while(live()&&Date.now()<end){
      const result=await request('/api/stt/jobs/'+id);
      if(!live())return;
      if(result.state==='done'){
       if(!result.text)throw Error('말소리가 들리지 않았어요. 마이크 입력을 확인해 주세요.');
       input.value=[input.value.trim(),result.text].filter(Boolean).join(' ').slice(0,input.maxLength);
       input.dispatchEvent(new Event('input',{bubbles:true}));status.textContent='인식한 답변을 확인하고 수정할 수 있어요.';return;
      }
      if(result.state==='missing'||result.state==='error')throw Error('음성을 인식하지 못했어요. 다시 녹음하거나 입력해 주세요.');
      await new Promise(resolve=>setTimeout(resolve,350));
     }
     if(live())throw Error('음성을 인식하지 못했어요. 다시 녹음하거나 입력해 주세요.');
    }catch(e){if(live())status.textContent=e.message}
    finally{if(live()){activeMic=null;button.disabled=false;button.textContent='말로 답하기'}}
   };
   timer=setTimeout(job.finish,55000);
  }catch(e){if(live()){job.cancel();status.textContent='마이크 권한과 입력 장치를 확인하거나 답변을 입력해 주세요.'}}
 };
}

const legacy=()=>!['round','final'].includes(pack?.scope);
function collect(){
 const answers={};
 for(const q of pack.schema.questions){
  const input=dialog.querySelector(q.kind==='text'?'[name="'+q.id+'"]':'[name="'+q.id+'"]:checked');
  if(input)answers[q.id]=input.value;
 }
 return answers;
}
let shownQuestion=null,checkingQuestion=false;
function renderQuestion(question){
 const verbal=$('survey-verbal'),thanks=$('survey-thanks');
 shownQuestion=question?.id||null;
 dialog.classList.toggle('interview-grouped',Boolean(question?.followups?.length));
 verbal.hidden=!question;
 thanks.hidden=Boolean(question);
 dialog.setAttribute('aria-labelledby',question?'survey-verbal-title':'survey-thanks-title');
 if(question){
  dialog.removeAttribute('aria-describedby');
  $('survey-verbal-title').textContent=question.label;
  const followups=$('survey-verbal-followups');
  followups.replaceChildren();
  for(const q of question.followups||[]){
   const item=document.createElement('li');item.dataset.questionId=q.id;item.textContent=q.label;followups.append(item);
  }
  followups.hidden=!followups.children.length;
  const cards=$('survey-verbal-cards');
  cards.replaceChildren();
  for(const label of question.options||[]){
   const card=document.createElement('li');card.textContent=label;cards.append(card);
  }
  cards.hidden=!cards.children.length;
  verbal.focus();
 }else{
  dialog.setAttribute('aria-describedby','survey-thanks-message');
  thanks.focus();
 }
}
async function checkInterview(){
 if(checkingQuestion||!session||!data?.experiment||!submitted()||isFinal())return;
 const sid=session;
 checkingQuestion=true;
 try{
  const params=new URLSearchParams({session_id:sid});
  const {question}=await request('/api/experiment/interview-question?'+params);
  if(sid===session&&submitted()&&!isFinal()&&(question?.id||null)!==shownQuestion)renderQuestion(question);
 }catch{/* Keep the waiting screen or the current question during a connection interruption. */}
 finally{checkingQuestion=false}
}
setInterval(checkInterview,500);
function render(){
 const root=$('survey-questions'),answers=pack.record?.answers||{},done=submitted();
 dialog.dataset.scope=isFinal()?'final':'round';
 dialog.classList.toggle('survey-submitted',done&&!legacy());
 form.hidden=done&&!legacy();
 dialog.setAttribute('aria-labelledby','post-survey-title');
 dialog.removeAttribute('aria-describedby');
 if(done&&!legacy())dialog.setAttribute('closedby','none');
 else dialog.removeAttribute('closedby');
 $('survey-thanks').hidden=true;
 $('survey-verbal').hidden=true;
 shownQuestion=null;
 clearTimeout(advanceTimer);
 root.replaceChildren();
 $('survey-next').hidden=true;
 if(done&&!legacy()){
  dialog.classList.remove('paged');
  const lang=window.HongikLocale?.lang||'ko';
  const labels={ko:['설문 제출 완료','응답이 제출되었습니다. 진행자의 다음 안내를 기다려 주세요.','마지막 설문 제출이 완료되었습니다. 감사합니다.','테스트 응답이 제출되었습니다. 진행자의 다음 안내를 기다려 주세요.'],en:['Survey submitted','Your responses have been submitted. Please wait for the researcher’s next instruction.','Your final survey has been submitted. Thank you.','Test responses have been submitted. Please wait for the researcher’s next instruction.'],zh:['问卷已提交','您的回答已提交。请等待研究人员的下一步指示。','最终问卷已提交。谢谢。','测试回答已提交。请等待研究人员的下一步指示。']}[lang]||['설문 제출 완료','응답이 제출되었습니다. 진행자의 다음 안내를 기다려 주세요.','마지막 설문 제출이 완료되었습니다. 감사합니다.','테스트 응답이 제출되었습니다. 진행자의 다음 안내를 기다려 주세요.'];
  $('post-survey-title').textContent=labels[0];
  $('survey-thanks-message').dataset.noTranslate='';
  $('survey-thanks-message').textContent=labels[isFinal()?2:pack.recording===false?3:1];
  reopen.hidden=true;
  openDialog();
  renderQuestion(null);
  checkInterview();
  return;
 }
 for(const q of pack.schema.questions){
  const field=document.createElement('fieldset'),legend=document.createElement('legend');
  legend.textContent=q.label;
  field.append(legend);
  field.classList.toggle('survey-described-scale',Boolean(q.scale_labels));
  field.dataset.id=q.id;
  field.dataset.required=String(Boolean(q.required));
  if(q.kind==='text'){
   const input=document.createElement('textarea');
   input.name=q.id;input.maxLength=1000;input.value=answers[q.id]||'';
   input.setAttribute('aria-label',q.label);field.append(input);
   input.disabled=done;
   if(!done){window.HongikTouchKeyboard?.attach(input);addMicrophone(field,input)}
  }else{
   let values;
   if(q.kind==='yesno')values=[['yes','예'],['no','아니오']];
   else if(q.kind==='notice')values=[['yes','예'],['no','아니요'],['unsure','잘 모르겠어요']];
   else{
    values=Array.from({length:q.kind==='seven'?7:5},(_,i)=>[String(i+1),String(i+1)]);
    if(q.kind==='five'&&!q.audience)values.push(['na','해당 없음']);
   }
   for(const [value,label] of values){
    const row=document.createElement('label'),input=document.createElement('input');
    input.type='radio';input.name=q.id;input.value=value;
    input.disabled=done;
    input.checked=String(answers[q.id])===value;
    const text=document.createElement('span');text.textContent=q.scale_labels?.[Number(value)-1]||label;
    row.append(input);if(q.scale_labels){const number=document.createElement('span');number.className='survey-choice-number';number.textContent=value;row.append(number)}text.className='survey-choice-text';row.append(text);field.append(row);
   }
   if(q.kind==='five'||q.kind==='seven'){
    const note=document.createElement('small'),lo=document.createElement('span'),hi=document.createElement('span');
    note.className='scale-ends';
    const lowLabel=document.createElement('span'),highLabel=document.createElement('span');
    lowLabel.textContent=q.ends?.[0]||'전혀 그렇지 않음';
    highLabel.textContent=q.ends?.[1]||'매우 그러함';
    lo.append('1 ',lowLabel);
    hi.append(q.kind==='seven'?'7 ':'5 ',highLabel);
    note.append(lo);if(q.mid_label){const mid=document.createElement('span'),text=document.createElement('span');text.textContent=q.mid_label;mid.append('4 ',text);note.append(mid)}note.append(hi);field.append(note);
   }
  }
  root.append(field);
 }
 $('post-survey-title').textContent=isFinal()?'마지막 설문':'주행 후 설문';
 $('survey-context').textContent=isFinal()?'':[
  data?.session?.navigation?.research_event?.title||pack.profile,
  pack.condition==='AI_ON'?'AI O':'AI X'
 ].filter(Boolean).join(', ');
 $('survey-recording').textContent=pack.recording?'':'테스트 응답입니다.';
 $('survey-submit').hidden=done;
 $('survey-next').hidden=!done;
 $('survey-save').textContent='';
 reopen.textContent=isFinal()?'마지막 설문':'주행 후 설문 작성';
 pager(0);
}
function steps(){return [...$('survey-questions').children].filter(f=>!f.classList.contains('interview-only'))}
function answered(field){
 return field.dataset.required!=='true'||Boolean(field.querySelector('input:checked')||field.querySelector('textarea')?.value.trim());
}
function pager(to){
 clearTimeout(advanceTimer);
 cancelMicrophone();
 $('survey-body').scrollTop=0;
 const list=steps(),paged=!submitted()&&list.length>1&&(document.body.classList.contains('passenger-mode')||isFinal());
 dialog.classList.toggle('paged',paged);
 progress.hidden=nav.hidden=!paged;
 if(!paged){for(const field of list)field.hidden=false;return}
 step=Math.max(0,Math.min(list.length-1,to));
 list.forEach((field,index)=>field.hidden=index!==step);
 progress.querySelector('span').textContent=(step+1)+' / '+list.length;
 progress.querySelector('b').style.width=((step+1)/list.length*100)+'%';
 $('survey-prev').disabled=step===0;
 const last=step===list.length-1;
 $('survey-forward').hidden=last;
 $('survey-submit').hidden=submitted()||!last;
}
nav.onclick=e=>{
 const button=e.target.closest('button');
 if(!button||activeMic)return;
 if(button.id==='survey-prev')pager(step-1);
 else if(answered(steps()[step]))pager(step+1);
 else $('survey-save').textContent='답을 하나 골라 주세요.';
};
$('survey-questions').addEventListener('change',e=>{
 const list=steps();
 if(e.target.type!=='radio'||!dialog.classList.contains('paged')||!list[step]?.contains(e.target)||step>=list.length-1)return;
 clearTimeout(advanceTimer);
 advanceTimer=setTimeout(()=>pager(step+1),260);
});
function openDialog(){if(!dialog.open){window.HongikFeedback?.stop();window.HongikStudyVoice?.stop();dialog.showModal()}}
function recordingPending(){
 const lang=window.HongikLocale?.lang||'ko';
 const labels={ko:['주행 후 설문','주행 기록을 저장 중입니다. 완료되면 설문이 자동으로 열립니다.'],en:['Post-drive survey','Saving drive records. The survey will open automatically when ready.'],zh:['驾驶后问卷','正在保存驾驶记录。保存完成后，问卷将自动打开。']}[lang];
 $('post-survey-title').textContent=labels[0];$('survey-save').textContent=labels[1];
 $('survey-questions').replaceChildren();progress.hidden=nav.hidden=true;
 $('survey-submit').hidden=true;$('survey-next').hidden=true;openDialog();
}
async function loadRound(open=false){
 if(loading||!session||isFinal())return;
 loading=true;
 const sid=session;
 try{
  const result=await request(endpoint(false));
  if(sid!==session||result.session_id!==sid||isFinal())return;
  if(result.pending){recordingPending();return}
  pack=result;roundLoaded=true;
  if(!result.required)return;
  render();reopen.hidden=submitted()&&!legacy();
  if(open)openDialog();
 }catch(e){$('survey-save').textContent=e.message}
 finally{loading=false}
}
function persist(submit=false){
 if(!pack||submitted()||finalSubmitting)return;
 clearTimeout(timer);
 const sid=pack.session_id,final=isFinal(),answers=collect();
 if(submit){finalSubmitting=true;$('survey-submit').disabled=true;$('survey-save').textContent='제출 중…'}
 saving=saving.then(async()=>{
  try{
   if(pack?.session_id!==sid||submitted())return;
   const result=await request(endpoint(final),{session_id:sid,answers,submit});
   if(pack?.session_id!==sid)return;
   pack=result;
   if(submit)render();
   else if(!finalSubmitting)$('survey-save').textContent='임시 저장 완료';
  }catch(e){if(pack?.session_id===sid)$('survey-save').textContent='저장되지 않았어요. '+e.message}
  finally{if(submit){finalSubmitting=false;$('survey-submit').disabled=false}}
 });
 return saving;
}
form.oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>persist(),900)};
form.onsubmit=e=>{
 e.preventDefault();
 const missing=steps().findIndex(field=>!answered(field));
 if(activeMic)return;
 if(missing>=0){
  pager(missing);
  $('survey-save').textContent='답하지 않은 문항이 있어요.';
  return;
 }
 persist(true);
};
$('survey-next').onclick=()=>{if(submitted()&&legacy())location.assign(window.HONGIK_TABLET?'/navigation':data?.experiment?'/experiment':'/')};
function closeDialog(){if(submitted()&&!legacy())return;persist();if(dialog.open)dialog.close()}
$('survey-close').onclick=closeDialog;
dialog.addEventListener('cancel',e=>{e.preventDefault();closeDialog()});
dialog.addEventListener('close',()=>{if(submitted()&&!legacy())openDialog()});
reopen.onclick=()=>{if(pack?.required)openDialog();else loadRound(true)};
window.HongikSurvey={
 state:()=>({ready:Boolean(pack?.required)&&!isFinal()&&!submitted(),open:dialog.open}),
 require:(options={})=>{
  if(options.testingReplay&&pack?.recording===false)return false;
  if(!data?.nurec?.scenario?.completed||data?.experiment?.practice||submitted())return false;
  if(pack?.required)openDialog();else loadRound(true);
  return true;
 }
};
async function checkFinal(){
 if(shownQuestion||finalSeen||!data?.experiment||!data.nurec?.scenario?.completed||(!data.experiment.practice&&(!roundLoaded||!submitted())))return;
 const sid=session;
 try{
  const result=await request(endpoint(true));
  if(!result.required||shownQuestion||finalSeen||sid!==session||!data?.nurec?.scenario?.completed)return;
  finalSeen=result.session_id;pack=result;
  render();reopen.hidden=submitted();openDialog();
 }catch{/* The live server may not have the final survey endpoint yet. */}
}
setInterval(checkFinal,1800);
const old=window.CockpitUpdate;
window.CockpitUpdate=d=>{
 old?.(d);data=d;
 const sid=d.session?.session_id;
 if(d.nurec?.scenario?.emergency_pending){
  const depart=document.getElementById('passenger-depart');
  if(depart)depart.hidden=true;
 }
 if(!d.connected||!sid)return;
 if(sid!==session){
  cancelMicrophone();holdEnd();if(emergency.open)emergency.close();toast.hidden=true;
  session=sid;pack=null;roundLoaded=false;finalSeen=null;
  clearTimeout(timer);clearTimeout(advanceTimer);
  if(dialog.open)dialog.close();
  reopen.hidden=true;
 }
 if(d.connected&&d.nurec?.scenario?.completed&&!d.experiment?.practice&&!roundLoaded){
  loadRound(!(document.querySelector('.visualization')&&document.querySelector('.map-panel')));
 }
};
const emergency=document.createElement('dialog');emergency.id='emergency-confirm';emergency.innerHTML='<h2>비상 정지할까요?</h2><p>차가 바로 감속해 멈추고 이번 회차가 끝나요. 다음에는 버튼을 1초 누르고 있으면 바로 멈춰요.</p><div class="emergency-actions"><button id="emergency-no" type="button">계속 주행</button><button id="emergency-yes" type="button">비상 정지</button></div><p id="emergency-message" role="status"></p>';document.body.append(emergency);let emergencySession=null;
let holdTimer=0,held=false;const toast=document.createElement('p');toast.id='emergency-toast';toast.setAttribute('role','status');toast.hidden=true;document.body.append(toast);
function holdEnd(){clearTimeout(holdTimer);document.getElementById('emergency-stop')?.classList.remove('holding')}
document.addEventListener('pointerdown',e=>{const b=e.target.closest?.('#emergency-stop');if(!b||b.disabled||!data?.session)return;held=false;b.classList.add('holding');const sid=data.session.session_id;holdTimer=setTimeout(async()=>{held=true;holdEnd();toast.hidden=false;toast.textContent='비상 정지 중이에요. 차가 감속해 멈춰요.';try{await request('/api/emergency/end',{session_id:sid})}catch(err){toast.textContent=err.message}setTimeout(()=>toast.hidden=true,4000)},1000)},true);
for(const t of ['pointerup','pointerleave','pointercancel'])document.addEventListener(t,e=>{if(e.target.closest?.('#emergency-stop'))holdEnd()},true);
document.addEventListener('click',e=>{if(!e.target.closest?.('#emergency-stop'))return;e.preventDefault();e.stopImmediatePropagation();if(held){held=false;return}if(!data?.session)return;emergencySession=data.session.session_id;$('emergency-message').textContent='';if(!emergency.open)emergency.showModal();$('emergency-no').focus()},true);
$('emergency-no').onclick=()=>emergency.close();$('emergency-yes').onclick=async()=>{$('emergency-yes').disabled=true;try{await request('/api/emergency/end',{session_id:emergencySession});emergency.close()}catch(e){$('emergency-message').textContent=e.message}finally{$('emergency-yes').disabled=false}};
})();
