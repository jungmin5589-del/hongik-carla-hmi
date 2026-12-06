/* Cockpit-only interaction trail. No text-field contents, keys or microphone data. */
(()=>{'use strict';
let latest=null,queue=[],sending=null,sequence=0,session=null,lastConnection=null;
const send=window.fetch.bind(window),panels=new Map(),gestures=new Map();
let bufferId='';try{bufferId=sessionStorage.getItem('hongik-ux-buffer')||crypto.randomUUID();sessionStorage.setItem('hongik-ux-buffer',bufferId)}catch{bufferId=crypto.randomUUID()}
const bufferKey=sid=>'hongik-ux-pending-'+bufferId+'-'+sid;
function persist(){if(!session)return;try{if(queue.length)localStorage.setItem(bufferKey(session),JSON.stringify({sid:session,queue,sequence}));else localStorage.removeItem(bufferKey(session))}catch{}}
function restore(){try{const saved=JSON.parse(localStorage.getItem(bufferKey(session))||'null');if(Array.isArray(saved?.queue)){queue=saved.queue;sequence=saved.sequence||0}}catch{}}
function context(){const n=latest?.nurec,s=n?.scenario;return {elapsed_s:s?.elapsed_s,speed_kph:n?.speed_kph,gap_m:s?.gap_m,lane_error_m:n?.lane_error_m,mode:n?.mode,request_phase:s?.study?.phase,action:s?.study?.action,
 actors:(latest?.actors||[]).slice(0,16).map(a=>({kind:a.kind,role:a.role,vehicle_type:a.vehicle_type,forward_m:a.forward_m,right_m:a.right_m,yaw_deg:a.yaw_deg,speed_kmh:a.speed_kmh,length_m:a.length_m,width_m:a.width_m}))}}
function record(kind,details={}){
 if(!session||latest?.research?.recording!==true)return;
 queue.push({event_id:crypto.randomUUID(),sequence:++sequence,kind,client_ms:performance.now(),client_elapsed_s:latest?.nurec?.scenario?.elapsed_s,surface:window.HONGIK_TABLET?'tablet':'pc',language:window.HongikLocale?.lang||document.documentElement.lang||'ko',...details,ui_drive:context()});persist();
}
function pendingBatch(){
 if(queue.length&&session)return {sid:session,rows:queue,key:bufferKey(session)};
 try{for(const key of Object.keys(localStorage)){if(!key.startsWith('hongik-ux-pending-'))continue;const item=JSON.parse(localStorage.getItem(key)||'null');if(item?.sid&&item.queue?.length)return {sid:item.sid,rows:item.queue,key}}}catch{}
 return null;
}
function flush(){
 if(sending)return sending;const pending=pendingBatch();if(!pending)return Promise.resolve();
 const {sid,key}=pending,batch=pending.rows.slice(0,6),controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),3000);
 sending=(async()=>{try{
  const r=await send('/api/ux-events',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({session_id:sid,events:batch}),keepalive:true,signal:controller.signal});
  if(!r.ok)throw Error('UX saving delayed');
  if(session===sid&&key===bufferKey(sid)){const ids=new Set(batch.map(e=>e.event_id));queue=queue.filter(e=>!ids.has(e.event_id));persist()}
  else try{const saved=JSON.parse(localStorage.getItem(key)||'null');if(saved){const ids=new Set(batch.map(e=>e.event_id));saved.queue=saved.queue.filter(e=>!ids.has(e.event_id));if(saved.queue.length)localStorage.setItem(key,JSON.stringify(saved));else localStorage.removeItem(key)}}catch{}
 }catch{if(latest?.research?.recording){const status=document.getElementById('ux-recording-warning');if(status)status.hidden=false}}
 finally{clearTimeout(timeout);sending=null}})();return sending;
}

function control(el){return el?.closest?.('button,a,input,select,textarea,[role="button"],canvas')}
function describe(el){return {control:el.id||el.dataset?.action||el.dataset?.control||el.getAttribute('role')||el.tagName.toLowerCase(),label:el.matches('input,textarea')?'':(el.getAttribute('aria-label')||el.textContent||'').trim().slice(0,100)}}
document.addEventListener('click',e=>{const el=control(e.target);if(el)record('interaction',{...describe(el),operation:'click'})},true);
document.addEventListener('change',e=>{
 const el=control(e.target);if(!el)return;const item={...describe(el),operation:'change'};
 if(el.type==='checkbox'||el.type==='radio')item.value=el.checked;
 else if(el.type==='range')item.value=Number(el.value);
 else if(el.tagName==='SELECT'&&/lang|locale|voice|quality|input|view/i.test(el.id))item.value=el.value.slice(0,40);
 else if(el.tagName==='TEXTAREA'||el.type==='text'||el.type==='search')item.operation='text-edited';
 record('change',item);
},true);
const edits=new WeakMap();document.addEventListener('input',e=>{const el=e.target;if(!el.matches?.('textarea,input[type="text"],input[type="search"],input:not([type])'))return;clearTimeout(edits.get(el));edits.set(el,setTimeout(()=>record('change',{...describe(el),operation:'text-edited',value:el.value.length}),350))},true);
document.addEventListener('pointerdown',e=>{const el=e.target.closest?.('canvas,input[type="range"]');if(el)gestures.set(e.pointerId,{el,x:e.clientX,y:e.clientY,at:performance.now()})},true);
document.addEventListener('pointerup',e=>{const g=gestures.get(e.pointerId);gestures.delete(e.pointerId);if(g&&Math.hypot(e.clientX-g.x,e.clientY-g.y)>6)record('gesture',{...describe(g.el),operation:g.el.tagName==='CANVAS'?'map-drag':'slider-drag',delta_x:e.clientX-g.x,delta_y:e.clientY-g.y,duration_ms:performance.now()-g.at})},true);
let wheelTimer=0,wheelDelta=0;document.addEventListener('wheel',e=>{const el=e.target.closest?.('canvas');if(!el)return;wheelDelta+=e.deltaY;clearTimeout(wheelTimer);wheelTimer=setTimeout(()=>{record('gesture',{...describe(el),operation:'map-wheel',delta_y:wheelDelta});wheelDelta=0},200)},{passive:true,capture:true});
document.addEventListener('visibilitychange',()=>record('visibility',{operation:document.visibilityState}));
for(const type of ['play','pause','ended','error'])document.addEventListener(type,e=>{
 const el=e.target;if(!el?.matches?.('audio,video')||/^recorded-cabin-media-/.test(el.id))return;
 record('media',{control:el.id||'music',operation:type,value:Math.round(el.currentTime||0)});
},true);
const watched=['research-dialog','research-notice','research-ending','post-drive-survey','emergency-confirm','music-sheet','settings-sheet','destination-sheet','hongik-proposal','now-playing'];
function panelState(){for(const id of watched){const el=document.getElementById(id);if(!el)continue;const visible=!el.hidden&&(el.tagName!=='DIALOG'||el.open)&&getComputedStyle(el).display!=='none';
 if(panels.has(id)&&panels.get(id)!==visible)record('panel',{panel:id,operation:visible?'open':'close'});panels.set(id,visible)}}
new MutationObserver(panelState).observe(document.documentElement,{subtree:true,attributes:true,attributeFilter:['hidden','open','class']});
window.fetch=async(input,init)=>{
 const path=typeof input==='string'?input:'';const track=init?.method==='POST'&&['/api/command','/api/experiment/request','/api/emergency/end','/control','/api/survey','/api/route'].includes(path),at=performance.now();
 if(init?.method==='POST'&&path==='/api/select'){await flush();while(queue.length&&!sending){const before=queue.length;await flush();if(queue.length>=before)throw Error('사용 기록 저장을 확인한 뒤 다음 회차를 선택해 주세요.')}}
 let action='';if(track)try{const b=JSON.parse(init.body);action=b.action||b.mode||(path==='/api/survey'?(b.submit?'survey-submit':'survey-draft'):'request')}catch{}
 try{const r=await send(input,init);if(track)record('request',{control:path,operation:action,status:r.status,duration_ms:performance.now()-at});return r}
 catch(e){if(track)record('error',{control:path,operation:action,duration_ms:performance.now()-at});throw e}
};
const warning=document.createElement('p');warning.id='ux-recording-warning';warning.hidden=true;warning.setAttribute('role','status');warning.textContent='사용 기록 저장이 지연되고 있어요. 주행 연결을 확인해 주세요.';warning.style.cssText='position:fixed;top:8px;right:12px;background:#fff4d8;color:#543d0d;padding:10px;border-radius:12px;z-index:3000;font:600 15px Pretendard,sans-serif';document.body.append(warning);
const timer=setInterval(()=>{panelState();if(!queue.length)warning.hidden=true;flush()},500);
const hook=setInterval(()=>{if(!window.CockpitUpdate)return;clearInterval(hook);const prior=window.CockpitUpdate;
 window.CockpitUpdate=data=>{prior?.(data);const sid=data?.session?.session_id;if(sid!==session){flush();persist();session=sid;queue=[];sequence=0;restore();panels.clear()}latest=data;
  if(lastConnection!==data.connected){lastConnection=data.connected;record('connection',{operation:data.connected?'connected':'disconnected'})}};
},50);
addEventListener('pagehide',()=>{clearInterval(timer);clearInterval(hook);if(queue.length&&session)navigator.sendBeacon?.('/api/ux-events',new Blob([JSON.stringify({session_id:session,events:queue.slice(0,6)})],{type:'application/json'}))});
window.HongikUXRecording={record,status:()=>({recording:latest?.research?.recording===true,pending:queue.length})};
})();
