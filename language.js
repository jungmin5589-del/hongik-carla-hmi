/* Add a language layer to the existing cockpit. No simulation state is changed. */
(()=>{'use strict';
 const setupSelect=document.getElementById('passenger-language');
 const query=new URLSearchParams(location.search),originalFetch=window.fetch.bind(window);
 let stored='ko';try{stored=localStorage.getItem('hongik-language')||'ko'}catch{}
 let lang=['ko','en','zh'].includes(query.get('lang'))?query.get('lang'):['en','zh'].includes(stored)?stored:'ko';
 try{if(['ko','en','zh'].includes(query.get('lang')))localStorage.setItem('hongik-language',lang)}catch{}
 let pack={strings:{},voices:{}},pieces=[];
 const mobile=location.pathname.startsWith('/m'),hasKorean=s=>/[가-힣]/.test(s);
 function t(input){
  if(lang==='ko'||typeof input!=='string'||!hasKorean(input))return input;
  if(pack.strings[input])return pack.strings[input];
  const normalized=input.replace(/\s+/g,' ').trim();if(pack.strings[normalized])return pack.strings[normalized];
  const trimmed=input.trim();if(pack.strings[trimmed])return input.replace(trimmed,pack.strings[trimmed]);
  // Run the number patterns on the collapsed text too (a no-break space in 약&nbsp;5분).
  if(normalized!==input){const out=t(normalized);if(out!==normalized)return input.match(/^\s*/)[0]+out+input.match(/\s*$/)[0]}
  let m;
  if((m=input.match(/^카드 (\d+)장의 순위를 모두 정해 주세요\.$/)))return lang==='zh'?`请为全部${m[1]}张卡片排序。`:`Rank all ${m[1]} cards.`;
  if((m=input.match(/^(\d+)위$/)))return lang==='zh'?`第${m[1]}位`:`Rank ${m[1]}`;
  if((m=input.match(/^주행 (\d+)$/)))return lang==='zh'?`第${m[1]}轮行驶`:`Drive ${m[1]}`;

  if((m=input.match(/^연습[\s,]*(\d+)분(?: (준비 중))?$/)))return lang==='zh'?'练习 · '+m[1]+'分钟'+(m[2]?' · 准备中':''):'Practice · '+m[1]+' min'+(m[2]?' · Preparing':'');
  if((m=input.match(/^주행 중 (\d+)분 (\d+)초$/)))return lang==='zh'?'行驶中 '+m[1]+'分 '+m[2]+'秒':'Driving '+m[1]+'m '+m[2]+'s';
  if((m=input.match(/^코드 유효 시간 (\d+)초(?: ·|,) 만료 시 자동 갱신$/)))return lang==='zh'?'连接码剩余 '+m[1]+' 秒 · 到期自动更新':'Code expires in '+m[1]+' s · renews automatically';

  if((m=input.match(/^현재 시각 (\d{1,2}:\d{2})$/)))return (lang==='zh'?'当前时间 ':'Time ')+m[1];
  if((m=input.match(/^도착 예정 시각 (\d{1,2}:\d{2})$/)))return (lang==='zh'?'预计到达 ':'Arrival ')+m[1];
  if((m=input.match(/^(\d+)초 뒤에 실행해요$/)))return lang==='zh'?m[1]+' 秒后执行':'Starts in '+m[1]+' s';
  if((m=input.match(/^예상: (.+)$/))){const rest=t(m[1]);if(!hasKorean(rest))return (lang==='zh'?'预计：':'Expected: ')+rest}
  if((m=input.match(/^현재 속도 ([\d.]+) km\/h · 왼쪽 차로 주행$/)))return lang==='zh'?`当前速度 ${m[1]} km/h · 在左侧车道行驶`:`Speed ${m[1]} km/h · in the left lane`;
  if((m=input.match(/^약 (\d+)분$/)))return lang==='zh'?`约 ${m[1]} 分钟`:`About ${m[1]} min`;
  if((m=input.match(/^남은 시간 약 (\d+)분$/)))return lang==='zh'?`剩余约 ${m[1]} 分钟`:`About ${m[1]} min remaining`;
  if((m=input.match(/^(\d{2}:\d{2}) 도착$/)))return lang==='zh'?`预计 ${m[1]} 到达`:`Arrival at ${m[1]}`;
  if((m=input.match(/^(.+) 실행, 주변 반응 확인 중 (\d+)초$/)))return lang==='zh'?`${t(m[1])}已执行，观察周围反应中，剩余 ${m[2]} 秒`:`${t(m[1])} executed; observing nearby traffic for ${m[2]} s`;

  if((m=input.match(/^실내 온도를 (\d+)도로 설정(할까요\?|했어요\.)$/))){
   const ask=m[2].endsWith('?');
   return lang==='zh'?(ask?`将车内温度设为 ${m[1]}° 吗？`:`车内温度已设为 ${m[1]}°。`):(ask?`Set the cabin to ${m[1]}°?`:`Cabin temperature set to ${m[1]}°.`);
  }
  if(lang==='zh'){
   if((m=input.match(/^현재 속도 ([\d.]+) km\/h(?: · 앞차 간격 약 ([\d.]+) m)?$/)))return `当前速度 ${m[1]} km/h`+(m[2]?` · 前车距离约 ${m[2]} 米`:'');
   if((m=input.match(/^감속해 앞차와 약 ([\d.]+)m 간격을 확보했어요\.$/)))return `已减速，与前车保持约 ${m[1]} 米距离。`;
   if((m=input.match(/^(.+) 요청을 실행할까요\? (.*)$/)))return `确定执行“${t(m[1])}”吗？${t(m[2])}`;
   if((m=input.match(/^(.+)을 실행할까요\? (.*)$/)))return `确定执行“${t(m[1])}”吗？${t(m[2])}`;
   if((m=input.match(/^(.+) 요청을 실행할까요\?$/)))return `确定执行“${t(m[1])}”吗？`;
   if((m=input.match(/^([\d.]+)초 뒤 실행 · 요청 취소$/)))return `${m[1]} 秒后执行 · 取消请求`;
   if((m=input.match(/^앞차 간격 약 ([\d.]+) m$/)))return `前车距离约 ${m[1]} 米`;
   if((m=input.match(/^\s*\/\s*(\d+) 차로 · 왼쪽부터$/)))return ` / ${m[1]} 条车道 · 从左起`;
   if((m=input.match(/^(\d+)\s*대 \/ 명$/)))return `${m[1]} 辆车 / 人`;
   if((m=input.match(/^(\d+)\s*분$/)))return `${m[1]} 分钟`;
   if(/\d+곡/.test(input))return t(input.replace(/(\d+)곡/g,'$1 首'));
  }
  if((m=input.match(/^현재 속도 ([\d.]+) km\/h(?: · 앞차 간격 약 ([\d.]+) m)?$/)))return `Speed ${m[1]} km/h`+(m[2]?` · Gap approximately ${m[2]} m`:'');
  if((m=input.match(/^감속해 앞차와 약 ([\d.]+)m 간격을 확보했어요\.$/)))return `We slowed down and established a gap of approximately ${m[1]} m.`;
  if((m=input.match(/^(.+) 요청을 실행할까요\? (.*)$/)))return `Confirm “${t(m[1])}”? ${t(m[2])}`;
  if((m=input.match(/^(.+)을 실행할까요\? (.*)$/)))return `Confirm “${t(m[1])}”? ${t(m[2])}`;
  if((m=input.match(/^(.+) 요청을 실행할까요\?$/)))return `Confirm “${t(m[1])}”?`;
  if((m=input.match(/^([\d.]+)초 뒤 실행 · 요청 취소$/)))return `${m[1]} seconds to execution · Cancel`;
  if((m=input.match(/^앞차 간격 약 ([\d.]+) m$/)))return `Gap approximately ${m[1]} m`;
  if((m=input.match(/^\s*\/\s*(\d+) 차로 · 왼쪽부터$/)))return ` / ${m[1]} lanes · from the left`;
  if((m=input.match(/^(\d+)\s*대 \/ 명$/)))return `${m[1]} vehicles / people`;
  if((m=input.match(/^(\d+)\s*분$/)))return `${m[1]} min`;
  if(/\d+곡/.test(input))return t(input.replace(/(\d+)곡/g,'$1 tracks'));
  if(/약 [\d.]+ ?(?:km|m)\b/.test(input)){const out=input.replace(/약 ([\d.]+) ?(km|m)\b/g,(_,n,u)=>lang==='zh'?`约 ${n} ${u==='km'?'公里':'米'}`:`about ${n} ${u}`);return hasKorean(out)?t(out):out}
  // A line joined from known parts ("내 요청 · 대기") translates part by part.
  if(input.includes(' · ')){const parts=input.split(' · ').map(part=>t(part));if(!parts.some(hasKorean))return parts.join(' · ')}
  // Swap known phrases inside a longer sentence only when that clears every
  // Korean word; a half-translated line reads worse than the original.
  let out=input;for(const [ko,en] of pieces)if(out.includes(ko))out=out.split(ko).join(en);
  return hasKorean(out)?input:out;
 }
 function audioURL(key,koreanURL){
  if(lang==='zh')return (mobile?'/m/chinese-audio/':'/api/chinese-audio/')+encodeURIComponent(key)+'.wav';
  if(lang==='en')return (mobile?'/m/english-audio/':'/api/english-audio/')+encodeURIComponent(key)+'.wav';
  return koreanURL||'/api/narration/audio/'+key+'.wav';
 }
 let languageRequest=0,observedSession=null;
 let ready=lang!=='ko'?originalFetch((mobile?'/m/language/':'/api/language/')+lang,{cache:'no-store',signal:AbortSignal.timeout(8000)}).then(r=>{if(!r.ok)throw Error('Language pack unavailable');return r.json()}).then(p=>{if(languageRequest)return p;pack=p;pieces=Object.entries(pack.strings).filter(([ko])=>ko.length>1).sort((a,b)=>b[0].length-a[0].length);return p}):Promise.resolve(pack);
 window.HongikLocale={get lang(){return lang},get ready(){return ready},t,audioURL,setLanguage:changeSetupLanguage};
 addEventListener('storage',event=>{if(event.key==='hongik-language'&&event.newValue!==lang&&['ko','en','zh'].includes(event.newValue))changeSetupLanguage(event.newValue)});
 function localize(value){
  if(Array.isArray(value))return value.map(localize);
  if(value&&typeof value==='object'){
   const out={};for(const [key,item] of Object.entries(value))out[key]=key==='answers'?item:localize(item);
   // Only replace a prepared narration. A missing Korean URL never turns a
   // progress/result message into an unrelated arrival or scenario announcement.
   if(value.narration?.url){const key=value.narration.url.split('/').pop().replace(/\.wav$/,'');const voice=pack.voices[key];if(voice)out.narration={...voice,url:voice.cached?audioURL(key):null,language:lang};}
   return out;
  }
  return typeof value==='string'?t(value):value;
 }
 window.fetch=async(input,init)=>{
  const url=new URL(typeof input==='string'||input instanceof URL?input:input.url,location.href);
  if(mobile&&url.origin===location.origin&&url.pathname==='/m/api/state'){url.searchParams.set('lang',lang);input=url;}
  const response=await originalFetch(input,init);if(setupSelect)return response;
  if(url.pathname.includes('/stt/jobs/'))return response;
  if(url.origin!==location.origin||!/^\/(?:m\/api|api|state|control)(?:\/|$)/.test(url.pathname)||url.pathname.startsWith('/api/language/')||url.pathname.startsWith('/api/participant')||!response.headers.get('content-type')?.includes('application/json'))return response;
  const raw=await response.json(),sid=raw.session?.session_id,selectedLanguage=raw.experiment?.language;
  if(sid&&sid!==observedSession){observedSession=sid;if(['ko','en','zh'].includes(selectedLanguage)&&selectedLanguage!==lang)await changeSetupLanguage(selectedLanguage)}
  await ready;const translated=localize(raw),headers=new Headers(response.headers);headers.delete('content-length');headers.delete('content-encoding');
  return new Response(JSON.stringify(translated),{status:response.status,statusText:response.statusText,headers});
 };
 async function changeSetupLanguage(value){
  if(!['ko','en','zh'].includes(value))return;
  const request=++languageRequest;
  const next=value==='ko'?Promise.resolve({strings:{},voices:{}}):originalFetch((mobile?'/m/language/':'/api/language/')+value,{cache:'no-store',signal:AbortSignal.timeout(8000)}).then(r=>{if(!r.ok)throw Error('Language unavailable');return r.json()});
  const previous=ready;
  ready=next.then(p=>{
   if(request!==languageRequest)return;
   pack=p;pieces=Object.entries(pack.strings).filter(([ko])=>ko.length>1).sort((a,b)=>b[0].length-a[0].length);
   lang=value;document.documentElement.lang=lang;if(setupSelect)setupSelect.value=lang;const picker=document.getElementById('hongik-language');if(picker)picker.value=lang;const caption=document.getElementById('hongik-language-caption');if(caption)caption.textContent=lang==='zh'?'语言':lang==='en'?'Language':'언어';
   try{localStorage.setItem('hongik-language',lang)}catch{}
   const url=new URL(location.href);url.searchParams.set('lang',lang);history.replaceState(null,'',url);
   restoreBalanced(document.body);element(document.body);dispatchEvent(new Event('hongik-language-changed'));
   document.title=setupSelect?(lang==='zh'?'弘益 DRIVE · 实验设置':lang==='en'?'Hongik DRIVE · Experiment setup':'홍익 DRIVE, 실험 진행'):(lang==='zh'?'弘益 DRIVE · 导航':lang==='en'?'Hongik DRIVE · Navigation':'홍익 DRIVE · 내비게이션');
   return p;
  }).catch(error=>{if(request===languageRequest){ready=previous;if(setupSelect)setupSelect.value=lang;const status=document.getElementById('status');if(status)status.textContent=lang==='zh'?'无法加载语言，请重试。':lang==='en'?'Language could not load. Please retry.':'언어를 불러오지 못했습니다. 다시 선택해 주세요.'}return previous});
  return ready;
 }
 const originalTexts=new WeakMap(),originalAttributes=new WeakMap();
 const attributes=['aria-label','title','alt','placeholder'];
 function textNode(node){
  if(node.nodeType!==3||node.parentElement?.closest('script,style,code,textarea,#tracks,[data-no-translate]'))return;
  // ko-typeset swaps spaces for no-break spaces in translated lines too. Compare without them, and leave a
  // line it already glued alone, or the two observers would keep rewriting each other.
  const nb=text=>text.replace(/\u00a0/g,' ');
  const old=originalTexts.get(node),source=old&&nb(old.output)===nb(node.data)?old.source:node.data;
  if(!hasKorean(source))return;
  const next=t(source);
  if(nb(next)===nb(node.data)){originalTexts.set(node,{source,output:node.data});sources.set(key(next),source);return}
  originalTexts.set(node,{source,output:next});node.data=next;sources.set(key(next),source);
 }
 // ko-typeset splits a balanced subtitle (data-ko-src) into one text node per line, so a line is no longer a
 // whole sentence to translate. On a language change the subtitle is put back as one node first: the Korean
 // in data-ko-src, or, when it was built from a translation, the Korean that translation came from.
 const sources=new Map(),key=text=>text.replace(/\s+/g,' ').trim();
 function restoreBalanced(root){
  for(const el of root.querySelectorAll('[data-ko-src]')){
   const src=el.getAttribute('data-ko-src'),ko=hasKorean(src)?src:sources.get(key(el.textContent));
   if(ko)el.textContent=ko;
  }
 }
 function translateAttribute(node,name){
  if(node.closest('[data-no-translate]'))return;
  const value=node.getAttribute(name);if(value===null)return;
  let stored=originalAttributes.get(node);if(!stored){stored={};originalAttributes.set(node,stored)}
  const old=stored[name],source=old&&old.output===value?old.source:value;
  if(!hasKorean(source))return;
  const next=t(source);stored[name]={source,output:next};if(next!==value)node.setAttribute(name,next);
 }
 function element(node){
  if(node.nodeType===3){textNode(node);return}if(node.nodeType!==1)return;
  for(const name of attributes)translateAttribute(node,name);
  const walker=document.createTreeWalker(node,NodeFilter.SHOW_TEXT);while(walker.nextNode())textNode(walker.currentNode);
  for(const child of node.querySelectorAll('[aria-label],[title],[alt],[placeholder]'))for(const name of attributes)translateAttribute(child,name);
 }
 function init(){
  document.documentElement.lang=lang;
  if(setupSelect){
   setupSelect.value=lang;setupSelect.onchange=()=>changeSetupLanguage(setupSelect.value);
   ready.then(()=>{
    restoreBalanced(document.body);element(document.body);document.title=t('홍익 DRIVE, 실험 진행');dispatchEvent(new Event('hongik-language-changed'));
    new MutationObserver(records=>{for(const record of records){if(record.type==='characterData')textNode(record.target);else if(record.type==='attributes')translateAttribute(record.target,record.attributeName);else for(const node of record.addedNodes)element(node)}}).observe(document.body,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:attributes});
   });
   return;
  }
  const compact=matchMedia('(max-width:700px)');
  const target=()=>(compact.matches&&document.querySelector('#settings-sheet'))||document.querySelector('.top-right')||document.querySelector('.shell>header')||document.querySelector('main')||document.body;
  const host=target();
  const label=document.createElement('label');label.className='hongik-language-picker';label.style.cssText='display:inline-flex;align-items:center;gap:7px;font:500 12px inherit;margin:6px 10px;vertical-align:middle';
  const caption=document.createElement('span');caption.id='hongik-language-caption';caption.textContent=lang==='zh'?'语言':lang==='en'?'Language':'언어';const select=document.createElement('select');select.id='hongik-language';select.setAttribute('aria-label','Language');select.style.cssText='font:inherit;border:1px solid #dce3ed;border-radius:8px;background:white;color:#34435a;padding:6px 8px';select.innerHTML='<option value="ko">한국어</option><option value="en">English</option><option value="zh">中文（简体）</option>';select.value=lang;select.onchange=()=>window.HongikLocale.setLanguage(select.value);label.append(caption,select);if(host.tagName==='MAIN')host.prepend(label);else host.append(label);
  compact.addEventListener('change',()=>{const destination=target();if(destination.tagName==='MAIN')destination.prepend(label);else destination.append(label)});
  ready.then(()=>{document.title=lang==='zh'?'弘益 DRIVE · 导航':lang==='en'?'Hongik DRIVE · Navigation':'홍익 DRIVE · 내비게이션';restoreBalanced(document.body);element(document.body);new MutationObserver(records=>{for(const r of records){if(r.type==='characterData')textNode(r.target);else if(r.type==='attributes'){translateAttribute(r.target,r.attributeName);}else for(const n of r.addedNodes)element(n)}}).observe(document.body,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:attributes});}).catch(()=>{const note=document.createElement('p');note.textContent='English language pack could not load. Please reconnect or choose Korean.';host.append(note)});
 }
 if(document.readyState==='loading')addEventListener('DOMContentLoaded',init);else init();
})();
