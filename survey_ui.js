/* Completed-drive questionnaire and explicit passenger emergency confirmation. */
(()=>{'use strict';
let data=null,session=null,pack=null,loading=false,submitted=false,shown=false,timer=null,saving=false,again=false,draft={};
const dialog=document.createElement('dialog');dialog.id='post-drive-survey';dialog.setAttribute('aria-labelledby','post-survey-title');
dialog.innerHTML='<header><h2 id="post-survey-title">주행 후 설문</h2><button type="button" id="survey-close" aria-label="설문 닫기">×</button></header><form id="survey-form"><div id="survey-body"><p id="survey-context"></p><p id="survey-recording"></p><div id="survey-questions"></div></div><div id="survey-actions"><p id="survey-save" role="status" aria-live="polite"></p><button type="submit" id="survey-submit">설문 제출</button><button type="button" id="survey-next" hidden>다음 회차 선택</button></div></form>';
const reopen=document.createElement('button');reopen.id='survey-reopen';reopen.textContent='주행 후 설문 작성';reopen.hidden=true;document.body.append(dialog,reopen);
const style=document.createElement('style');style.textContent='#post-drive-survey,#emergency-confirm{width:min(760px,94vw);max-height:88vh;overflow:auto;border:0;border-radius:20px;padding:28px;font-family:Pretendard,Arial,sans-serif;font-size:17px;font-weight:600;line-height:1.65;color:#171a20}#post-drive-survey::backdrop,#emergency-confirm::backdrop{background:#12223888}#post-drive-survey header{display:flex;justify-content:space-between;align-items:center}#post-drive-survey fieldset{border:1px solid #dbe3ef;border-radius:12px;margin:20px 0;padding:16px}#post-drive-survey textarea{display:block;width:96%;min-height:78px;font:inherit;border:1px solid #b8c7db;border-radius:8px;margin-top:10px;padding:8px}#post-drive-survey label{display:inline-flex;gap:5px;margin:8px}#post-drive-survey button,#emergency-confirm button,#survey-reopen{font:inherit;padding:12px 18px;border:0;border-radius:10px;background:#3e6ae1;color:white;cursor:pointer;margin:6px}#survey-reopen{position:fixed;right:20px;bottom:22px;z-index:1900}#post-drive-survey h2,#emergency-confirm h2{font-size:28px;font-weight:800;letter-spacing:-.035em}#post-drive-survey legend{font-size:18px;font-weight:750;letter-spacing:-.02em}#post-drive-survey label{font-weight:650}#post-drive-survey textarea{font-weight:550}#survey-recording,#survey-save,#post-drive-survey small{font-weight:500}#post-drive-survey button,#emergency-confirm button,#survey-reopen{font-family:Pretendard,Arial,sans-serif;font-weight:700}#post-drive-survey small{display:block;color:#65748a}#survey-save{min-height:24px}#survey-progress{display:flex;align-items:center;gap:16px;margin:8px 0 4px;color:#65748a;font-size:16px}#survey-progress i{flex:1;height:8px;border-radius:4px;background:#e6ebf2;overflow:hidden}#survey-progress b{display:block;height:100%;background:#3e6ae1;transition:width .25s}#survey-pager{display:flex;justify-content:space-between;gap:16px;margin-top:8px}#survey-pager button{background:white!important;color:#3e6ae1!important;border:1px solid #c9d6ef!important}#survey-pager button:disabled{opacity:.4}#post-drive-survey.paged fieldset{min-height:220px}#post-drive-survey .interview-only{display:none!important}#emergency-confirm p{font-size:20px;line-height:1.6}#emergency-confirm .emergency-actions{display:flex;gap:16px;margin-top:24px}#emergency-confirm .emergency-actions button{flex:1;min-height:76px;margin:0;font-size:20px}#emergency-no{background:white!important;color:#26354c!important;border:1px solid #c9d3e3!important}#emergency-yes{background:#d93a3a!important}#emergency-toast{position:fixed;left:50%;bottom:160px;transform:translateX(-50%);z-index:2000;margin:0;padding:18px 28px;border-radius:14px;background:#2b1515;color:white;font:700 20px Pretendard,Arial,sans-serif}#emergency-toast[hidden]{display:none}#post-drive-survey [hidden],#survey-reopen[hidden]{display:none!important}';style.textContent+='#post-drive-survey[open]{display:flex;flex-direction:column;box-sizing:border-box;height:min(88vh,900px);height:min(88dvh,900px);max-height:calc(100dvh - 24px);overflow:hidden;padding:16px 22px}#post-drive-survey header{flex:none}#post-drive-survey header h2{margin:0}#survey-form{display:flex;flex-direction:column;flex:1;min-height:0}#survey-body{flex:1;min-height:0;overflow:auto;overscroll-behavior:contain;padding:0 4px}#survey-actions{flex:none;background:white;border-top:1px solid #dbe3ef;padding-top:6px}#survey-actions #survey-save{margin:4px 0;min-height:0}#survey-actions #survey-pager{margin-top:0}#survey-actions button{min-height:44px}#survey-progress{flex:none}@media(max-height:500px){#post-drive-survey[open]{height:calc(100dvh - 16px);max-height:calc(100dvh - 16px);padding:8px 12px}#post-drive-survey header h2{font-size:22px}#survey-actions button{margin:2px;padding:8px 12px}#survey-actions #survey-save{font-size:13px}}';document.head.append(style);
const $=id=>document.getElementById(id);
async function request(path,body){const r=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{cache:'no-store'});const d=await r.json();if(!r.ok||d.error)throw Error(d.error||'저장하지 못했어요.');return d}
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
function collect(){const a={};for(const q of pack.schema.questions){const input=dialog.querySelector('[name="'+q.id+'"]');if(q.kind==='text')a[q.id]=input.value;else{const checked=dialog.querySelector('[name="'+q.id+'"]:checked');if(checked)a[q.id]=checked.value}}return a}
function render(){const root=$('survey-questions');root.replaceChildren();draft=pack.record?.answers||{};submitted=Boolean(pack.record?.submitted_utc);for(const q of pack.schema.questions){const field=document.createElement('fieldset'),legend=document.createElement('legend');legend.textContent=q.label+(q.required?' *':' (선택)');field.append(legend);if(q.kind==='text'){const input=document.createElement('textarea');input.name=q.id;input.maxLength=1000;input.value=draft[q.id]||'';input.disabled=submitted;input.setAttribute('aria-label',q.label);field.append(input);if(!submitted){window.HongikTouchKeyboard?.attach(input);addMicrophone(field,input)}}else{const vals=q.kind==='notice'?[['yes','예'],['no','아니요'],['unsure','잘 모르겠어요']]:Array.from({length:q.kind==='seven'?7:5},(_,i)=>[String(i+1),String(i+1)]);if(q.kind==='five')vals.push(['na','해당 없음']);for(const [value,label] of vals){const row=document.createElement('label'),input=document.createElement('input');input.type='radio';input.name=q.id;input.value=value;input.checked=String(draft[q.id])===value;input.disabled=submitted;input.required=q.required;row.append(input,document.createTextNode(label));field.append(row)}if(q.kind!=='notice'){const note=document.createElement('small');note.textContent='1: 전혀 그렇지 않음, '+(q.kind==='seven'?'7':'5')+': 매우 그러함';field.append(note)}}field.dataset.required=String(Boolean(q.required));root.append(field)}$('survey-recording').textContent=pack.recording?'응답은 이 주행의 선택·실행·차량 신호와 함께 PC에 저장되고, 설정된 비공개 Drive 폴더에 동기화됩니다.':'참가자 없는 테스트입니다. 응답은 실험 데이터베이스에 저장되지 않습니다.';$('survey-context').textContent=(data?.session?.navigation?.research_event?.title||pack.profile)+' · '+pack.condition;$('survey-submit').hidden=submitted;$('survey-next').hidden=!submitted;$('survey-save').textContent=submitted?(pack.recording?'제출 완료 · 주행 기록과 연결해 저장했어요.':'테스트 제출 완료 · 실험 데이터베이스 저장 제외'):'필수 척도를 선택해 주세요. 작성 중인 답변은 자동 임시 저장됩니다.';reopen.textContent=submitted?'제출한 설문 보기':'주행 후 설문 작성';pager(0)}
let step=0;const nav=document.createElement('div');nav.id='survey-pager';nav.innerHTML='<button type="button" id="survey-prev">이전</button><button type="button" id="survey-forward">다음</button>';const progress=document.createElement('div');progress.id='survey-progress';progress.innerHTML='<span></span><i><b></b></i>';
function steps(){return [...$('survey-questions').children].filter(f=>!f.classList.contains('interview-only'))}
function answered(f){return f.dataset.required!=='true'||Boolean(f.querySelector('input:checked'))||Boolean(f.querySelector('textarea')?.value.trim())}
function pager(to){cancelMicrophone();$('survey-body').scrollTop=0;const list=steps(),paged=document.body.classList.contains('passenger-mode')&&!submitted&&list.length>1;dialog.classList.toggle('paged',paged);if(!nav.isConnected){$('survey-form').prepend(progress);$('survey-save').before(nav)}nav.hidden=progress.hidden=!paged;if(!paged){for(const f of list)f.hidden=false;return}step=Math.max(0,Math.min(list.length-1,to));list.forEach((f,i)=>f.hidden=i!==step);progress.querySelector('span').textContent=(step+1)+' / '+list.length;progress.querySelector('b').style.width=((step+1)/list.length*100)+'%';$('survey-prev').disabled=step===0;const last=step===list.length-1;$('survey-forward').hidden=last;$('survey-submit').hidden=submitted||!last}
nav.onclick=e=>{const b=e.target.closest('button');if(!b)return;if(activeMic){$('survey-save').textContent='녹음과 인식이 끝나면 다음 문항으로 이동해 주세요.';return}const list=steps();if(b.id==='survey-prev')pager(step-1);else if(answered(list[step]))pager(step+1);else $('survey-save').textContent='답을 하나 골라 주세요.'};
async function load(open=false){if(loading||!session)return;loading=true;const sid=session;try{const p=await request('/api/survey');if(sid!==session||p.session_id!==sid)return;pack=p;if(!p.required){submitted=true;return}render();reopen.hidden=false;if(open&&!dialog.open){window.HongikFeedback?.stop();window.HongikStudyVoice?.stop();dialog.showModal();shown=true}}catch(e){if(sid===session){$('survey-save').textContent=e.message;reopen.hidden=false;shown=false}}finally{if(sid===session)loading=false}}
let saveTail=Promise.resolve();
function persist(final=false){
 if(!pack||submitted)return Promise.resolve(true);
 clearTimeout(timer);
 const sid=session,answers=collect();
 const task=saveTail.then(async()=>{
  if(session!==sid||submitted)return false;
  $('survey-save').textContent=final?'제출 중…':'임시 저장 중…';
  try{
   const result=await request('/api/survey',{session_id:sid,answers,submit:final});
   if(session!==sid)return false;
   if(final){pack=result;render()}else $('survey-save').textContent=result.recording?'임시 저장 완료':'테스트 임시 저장 · 데이터베이스 제외';
   return true;
  }catch(e){if(session===sid)$('survey-save').textContent=e.message;return false}
 });
 saveTail=task.catch(()=>false);return task;
}
$('survey-form').oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>persist(false),900)};$('survey-form').onsubmit=async e=>{e.preventDefault();if(dialog.classList.contains('paged')){const miss=steps().findIndex(f=>!answered(f));if(miss>=0){pager(miss);$('survey-save').textContent='답하지 않은 문항이 있어요.';return}}if(activeMic||!e.target.reportValidity())return;await persist(true)};$('survey-close').onclick=()=>{if(pack&&!submitted)persist(false);dialog.close()};reopen.onclick=()=>load(true);
$('survey-next').onclick=()=>{if(submitted)location.assign(window.HONGIK_TABLET?'/navigation':data?.experiment?'/experiment':'/')};
window.HongikSurvey={require:(options={})=>{if(options.testingReplay&&pack?.recording===false)return false;if(!data?.nurec?.scenario?.completed||data?.experiment?.practice||submitted)return false;load(true);return true}};
const old=window.CockpitUpdate;window.CockpitUpdate=d=>{old?.(d);data=d;const sid=d.session?.session_id;if(d.nurec?.scenario?.emergency_pending){const depart=document.getElementById('passenger-depart');if(depart)depart.hidden=true}if(sid!==session){cancelMicrophone();holdEnd();if(emergency.open)emergency.close();toast.hidden=true;session=sid;pack=null;submitted=false;shown=false;loading=false;clearTimeout(timer);if(dialog.open)dialog.close();reopen.hidden=true}if(d.connected&&d.nurec?.scenario?.completed&&!d.experiment?.practice&&!shown&&!loading){shown=true;load(true)}};
const emergency=document.createElement('dialog');emergency.id='emergency-confirm';emergency.innerHTML='<h2>비상 정지할까요?</h2><p>차가 바로 감속해 멈추고 이번 회차가 끝나요. 다음에는 버튼을 1초 누르고 있으면 바로 멈춰요.</p><div class="emergency-actions"><button id="emergency-no" type="button">계속 주행</button><button id="emergency-yes" type="button">비상 정지</button></div><p id="emergency-message" role="status"></p>';document.body.append(emergency);let emergencySession=null;
let holdTimer=0,held=false;const toast=document.createElement('p');toast.id='emergency-toast';toast.setAttribute('role','status');toast.hidden=true;document.body.append(toast);
function holdEnd(){clearTimeout(holdTimer);document.getElementById('emergency-stop')?.classList.remove('holding')}
document.addEventListener('pointerdown',e=>{const b=e.target.closest?.('#emergency-stop');if(!b||b.disabled||!data?.session)return;held=false;b.classList.add('holding');const sid=data.session.session_id;holdTimer=setTimeout(async()=>{held=true;holdEnd();toast.hidden=false;toast.textContent='비상 정지 중이에요. 차가 감속해 멈춰요.';try{await request('/api/emergency/end',{session_id:sid})}catch(err){toast.textContent=err.message}setTimeout(()=>toast.hidden=true,4000)},1000)},true);
for(const t of ['pointerup','pointerleave','pointercancel'])document.addEventListener(t,e=>{if(e.target.closest?.('#emergency-stop'))holdEnd()},true);
document.addEventListener('click',e=>{if(!e.target.closest?.('#emergency-stop'))return;e.preventDefault();e.stopImmediatePropagation();if(held){held=false;return}if(!data?.session)return;emergencySession=data.session.session_id;$('emergency-message').textContent='';if(!emergency.open)emergency.showModal();$('emergency-no').focus()},true);
$('emergency-no').onclick=()=>emergency.close();$('emergency-yes').onclick=async()=>{$('emergency-yes').disabled=true;try{await request('/api/emergency/end',{session_id:emergencySession});emergency.close()}catch(e){$('emergency-message').textContent=e.message}finally{$('emergency-yes').disabled=false}};
})();
