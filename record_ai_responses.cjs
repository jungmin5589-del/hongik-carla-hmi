/* Actual, anonymous CARLA + passenger-navigation recordings. No mocked state. */
const fs=require('node:fs'),path=require('node:path'),http=require('node:http'),crypto=require('node:crypto');
const {spawnSync,execFileSync}=require('node:child_process'),{createRequire}=require('node:module');
const req=createRequire(path.join(require('node:os').homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'));
const {chromium}=req('playwright');
const root=process.env.HONGIK_RECORD_ROOT,ffmpeg=process.env.HONGIK_FFMPEG,python=process.env.HONGIK_QA_PYTHON;
if(!root||!ffmpeg||!python)throw Error('Set HONGIK_RECORD_ROOT, HONGIK_FFMPEG and HONGIK_QA_PYTHON explicitly.');
const base='http://127.0.0.1:8774',sleep=ms=>new Promise(r=>setTimeout(r,ms));
const cases=(process.env.HONGIK_RECORD_CASES||'congestion:horn,congestion:widen,congestion:merge,congestion:notify,congestion:maintain,night:horn,night:widen,night:pass,night:notify,night:maintain').split(',').map(x=>x.split(':'));
async function api(url,body){const r=await fetch(base+url,{method:body===undefined?'GET':'POST',headers:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body),signal:AbortSignal.timeout(20000)});const d=await r.json();if(!r.ok)throw Error(d.error||r.status);return d;}
async function until(fn,seconds,label){const end=performance.now()+seconds*1000;while(performance.now()<end){const d=await fn();if(d)return d;await sleep(150)}throw Error('Timed out: '+label);}
function memory(){const n=Number(execFileSync(python,['-c','from launch_live import memory_state;print(memory_state())'],{cwd:__dirname,windowsHide:true,encoding:'utf8'}).trim());if(!(n>=2))throw Error('Recording requires the existing 2 GiB commit headroom');return n;}
function audioInstrumentation(){
 const Native=window.AudioContext||window.webkitAudioContext,contexts=new Set(),mediaSources=new WeakMap(),buses=new WeakMap();
 const master=new Native(),media=new Native(),mix=master.createGain(),meter=master.createAnalyser(),output=master.createMediaStreamDestination();contexts.add(media);meter.fftSize=1024;mix.connect(meter).connect(output);
 const silent=master.createConstantSource();silent.offset.value=0;silent.connect(mix);silent.start();
 const connect=AudioNode.prototype.connect,createMedia=Native.prototype.createMediaElementSource;
 function bus(ctx){if(!buses.has(ctx)){const b=ctx.createMediaStreamDestination(),s=master.createMediaStreamSource(b.stream);s.connect(mix);buses.set(ctx,b)}return buses.get(ctx);}
 AudioNode.prototype.connect=function(target,...args){const result=connect.call(this,target,...args);if(target instanceof AudioDestinationNode&&this.context!==master)connect.call(this,bus(this.context));return result;};
 Native.prototype.createMediaElementSource=function(el){const s=createMedia.call(this,el);mediaSources.set(el,s);return s;};
 const ProxyContext=new Proxy(Native,{construct(Target,args){const c=new Target(...args);contexts.add(c);return c;}});window.AudioContext=ProxyContext;if(window.webkitAudioContext)window.webkitAudioContext=ProxyContext;
 const play=HTMLMediaElement.prototype.play;HTMLMediaElement.prototype.play=function(...args){if(!mediaSources.has(this)){try{media.createMediaElementSource(this).connect(media.destination)}catch{}}return play.apply(this,args);};
 let recorder,pending=Promise.resolve(),chunks=0;
 window.recordingAudio={
  async start(){await master.resume();await Promise.all([...contexts].map(c=>c.resume()));recorder=new MediaRecorder(output.stream,{mimeType:'audio/webm;codecs=opus',audioBitsPerSecond:128000});recorder.ondataavailable=e=>{if(e.data.size)pending=pending.then(async()=>{const a=new Uint8Array(await e.data.arrayBuffer());let b='';for(let i=0;i<a.length;i+=8192)b+=String.fromCharCode(...a.subarray(i,i+8192));await window.saveRecordingAudio(btoa(b));chunks++})};recorder.start(500);return master.state;},
  rms(){const a=new Float32Array(1024);meter.getFloatTimeDomainData(a);return Math.sqrt(a.reduce((s,v)=>s+v*v,0)/a.length);},
  async stop(){await new Promise(resolve=>{recorder.onstop=resolve;recorder.stop()});await pending;return {chunks,state:master.state};}
 };
}
class Capture{
 constructor(folder,page){this.folder=folder;this.page=page;this.nav=[];this.road=[];this.pending=Buffer.alloc(0);this.errors=[];this.lastRoad=null;this.lastNav=-1;this.t0=performance.now();for(const n of ['nav-frames','road-frames','stills'])fs.mkdirSync(path.join(folder,n));}
 at(){return (performance.now()-this.t0)/1000;}
 async start(){
  await this.page.exposeBinding('saveRecordingAudio',(_s,b64)=>fs.appendFileSync(path.join(this.folder,'navigation-audio.webm'),Buffer.from(b64,'base64')));
  const before=this.at();await this.page.evaluate(()=>recordingAudio.start());this.audioStart=(before+this.at())/2;
  this.cdp=await this.page.context().newCDPSession(this.page);
  this.cdp.on('Page.screencastFrame',e=>{this.cdp.send('Page.screencastFrameAck',{sessionId:e.sessionId}).catch(()=>{});const t=this.at();if(t-this.lastNav<.095)return;this.lastNav=t;const file='nav-frames/'+String(this.nav.length).padStart(6,'0')+'.jpg';fs.writeFileSync(path.join(this.folder,file),Buffer.from(e.data,'base64'));this.nav.push({file,time_s:t});});
  await this.cdp.send('Page.startScreencast',{format:'jpeg',quality:78,maxWidth:1280,maxHeight:800,everyNthFrame:4});
  this.stream=http.get(base+'/stream',r=>{this.response=r;r.on('data',data=>{this.pending=Buffer.concat([this.pending,data]);this.parse()});r.on('error',e=>{if(!this.finished)this.errors.push(e.message)});});this.stream.on('error',e=>{if(!this.finished)this.errors.push(e.message)});
  await until(()=>this.nav.length&&this.road.length,20,'first real navigation and road frames');
 }
 parse(){while(true){const start=this.pending.indexOf('--frame');if(start<0)return;if(start)this.pending=this.pending.subarray(start);const h=this.pending.indexOf('\r\n\r\n');if(h<0)return;const m=/content-length:\s*(\d+)/i.exec(this.pending.subarray(0,h).toString('ascii'));if(!m)throw Error('Unexpected MJPEG headers');const size=Number(m[1]),end=h+4+size;if(this.pending.length<end)return;const jpg=this.pending.subarray(h+4,end);this.pending=this.pending.subarray(end);const t=this.at();if(this.road.length&&t-this.road.at(-1).time_s<.095)continue;const hash=crypto.createHash('sha256').update(jpg).digest('hex');if(hash===this.lastRoad)continue;this.lastRoad=hash;const file='road-frames/'+String(this.road.length).padStart(6,'0')+'.jpg';fs.writeFileSync(path.join(this.folder,file),jpg);this.road.push({file,time_s:t});}}
 async shot(name){await this.page.screenshot({path:path.join(this.folder,'stills',name+'-navigation.png')});if(this.road.length)fs.copyFileSync(path.join(this.folder,this.road.at(-1).file),path.join(this.folder,'stills',name+'-road.jpg'));}
 async stop(){this.duration=this.at();this.audio=await this.page.evaluate(()=>recordingAudio.stop());this.finished=true;this.response?.destroy();this.stream?.destroy();await this.cdp.send('Page.stopScreencast');await this.cdp.detach();fs.writeFileSync(path.join(this.folder,'capture.json'),JSON.stringify({nav:this.nav,road:this.road,duration:this.duration,audioStart:this.audioStart,audio:this.audio,errors:this.errors},null,2));if(this.errors.length||this.nav.length<3||this.road.length<3)throw Error('Incomplete recording: '+this.errors.join(','));}
 encode(){
  const run=(args,name)=>{const r=spawnSync(ffmpeg,['-hide_banner','-loglevel','warning','-n',...args],{cwd:this.folder,windowsHide:true,encoding:'utf8',maxBuffer:10*1024**2});fs.writeFileSync(path.join(this.folder,name+'.log'),r.stderr||'');if(r.status!==0)throw Error('Encoding/verification failed: '+name);};
  for(const [name,frames] of [['navigation',this.nav],['road',this.road]]){const lines=['ffconcat version 1.0'];for(let i=0;i<frames.length;i++){const start=i===0?0:frames[i].time_s,end=frames[i+1]?.time_s||this.duration;lines.push("file '"+frames[i].file+"'",'option framerate 1000','duration '+Math.max(.001,end-start));}lines.push("file '"+frames.at(-1).file+"'",'option framerate 1000');fs.writeFileSync(path.join(this.folder,name+'.ffconcat'),lines.join('\n')+'\n');run(['-f','concat','-safe','0','-i',name+'.ffconcat','-an','-c:v','libx264','-threads','2','-filter_threads','1','-preset','veryfast','-crf','20','-vf','fps=30','-pix_fmt','yuv420p','-t',String(this.duration),'-movflags','+faststart',name+'-picture.mp4'],name+'-encode');}
  run(['-i','navigation-picture.mp4','-itsoffset',String(this.audioStart),'-i','navigation-audio.webm','-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','160k','-af','apad','-t',String(this.duration),'-movflags','+faststart','navigation.mp4'],'mux');
  fs.renameSync(path.join(this.folder,'road-picture.mp4'),path.join(this.folder,'road.mp4'));
  for(const file of ['navigation.mp4','road.mp4'])run(['-v','error','-xerror','-i',file,'-threads','2','-f','null','-'],file+'-decode');
 }
}
async function record(browser,profile,action){
 memory();const prior=await api('/state');assertOwned(prior);if(prior.scenario&&!prior.scenario.completed&&prior.scenario.elapsed_s>0)throw Error('Existing unfinished drive left untouched');
 await api('/api/select',{experiment_index:profile==='congestion'?2:4,option_order:0,language:'ko'});
 const ready=await until(async()=>{const s=await api('/state');if(s.error)throw Error(s.error);return s.phase==='live'&&s.departure_ready?s:null},200,'scene readiness'),sid=ready.scenario.session;
 const name=profile+'-'+action+'-'+crypto.randomUUID().slice(0,8),folder=path.join(root,name);fs.mkdirSync(folder);
 const context=await browser.newContext({viewport:{width:1280,height:800},deviceScaleFactor:1}),page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.addInitScript(audioInstrumentation);
 let capture,complete=false;const events=[],mark=(kind,detail={})=>{const e={kind,at_s:capture?.at()||0,...detail};events.push(e);console.log(profile,action,kind,JSON.stringify(detail));};
 try{
  await page.goto(base+'/navigation?voice=1',{waitUntil:'domcontentloaded'});await page.waitForFunction(()=>Boolean(window.HongikSceneAudio));await page.evaluate(()=>{const original=window.CockpitUpdate;window.CockpitUpdate=d=>{window.recordingState=d;return original?.(d)}});
  await page.locator('#passenger-ready .belt').waitFor({state:'visible'});await page.locator('body').click({position:{x:3,y:3}});capture=new Capture(folder,page);await capture.start();mark('ready');await capture.shot('01-ready');await sleep(1200);await page.locator('#passenger-ready .belt').click();await sleep(400);await page.locator('#passenger-ready .go').click();mark('departure');
  let chosen=false,signature='',nextMemory=0,nextProgress=0,peak=0,lastState=null;const deadline=performance.now()+420000;
  while(performance.now()<deadline){
   const d=await page.evaluate(()=>({state:window.recordingState,rms:window.recordingAudio.rms()}));const nav=d.state;if(!nav?.nurec){await sleep(200);continue;}const s=nav.nurec,sc=s.scenario,st=sc?.study||{},ex=nav.experiment||{};peak=Math.max(peak,d.rms);lastState=s;
   if(sc?.session!==sid)throw Error('Unexpected scenario replacement');if(s.drive_guard||s.error||sc.collision_count)throw Error('Actual driving failure: '+(s.drive_guard||s.error||'collision'));if(capture.errors.length)throw Error(capture.errors.join(','));
   fs.appendFileSync(path.join(folder,'timeline.jsonl'),JSON.stringify({at_s:capture.at(),state:s,event:nav.session?.navigation?.research_event,experiment:ex,audio_rms:d.rms})+'\n');
   const sig=JSON.stringify([st.phase,st.lane_started,st.action,ex.watching,ex.notified,sc.completed]);if(sig!==signature){signature=sig;mark('state',{driving_s:sc.elapsed_s,phase:st.phase,action:st.action,lane_started:st.lane_started,notified:ex.notified,completed:sc.completed});if(chosen)await capture.shot('stage-'+events.length);}
   if(capture.at()>nextMemory){memory();nextMemory=capture.at()+20;}if(sc.elapsed_s>=nextProgress){console.log('PROGRESS',profile,action,sc.elapsed_s,st.phase);nextProgress=sc.elapsed_s+30;}
   if(sc.onset&&!chosen){
    mark('situation',{driving_s:sc.elapsed_s,gap_m:sc.gap_m});await capture.shot('02-alert');await sleep(1300);
    const entry=page.locator('#sc-open');if(await entry.isVisible())await entry.click();else if(await page.locator('#pane-open').isVisible())await page.locator('#pane-open').click();else await page.locator('#research-launch').click();
    await page.locator('#research-options').waitFor({state:'visible'});await capture.shot('03-options');mark('explanation_opened');
    await until(()=>page.evaluate(()=>{const a=document.getElementById('research-sohee-audio');return !a||a.paused||a.ended}),25,'situation narration');await sleep(600);
    const button=action==='maintain'?page.locator('#research-maintain'):page.locator('#research-options button[data-action="study_'+action+'"]');const label=await button.innerText();mark('choice_clicked',{action,label,driving_s:(await api('/state')).scenario.elapsed_s});await button.click();chosen=true;await capture.shot('04-chosen');
   }
   if(sc.completed){mark('completed',{reason:sc.completion_reason,outcome:sc.outcome});complete=true;await sleep(4500);const stopped=await api('/state');if(stopped.drive_guard||stopped.scenario.collision_count)throw Error('Post-completion collision/guard');await capture.shot('05-ended');break;}
   await sleep(400);
  }
  if(!complete)throw Error('Drive did not reach its actual completion');
  await capture.stop();await context.close();if(errors.length)throw Error('Navigation JS: '+errors.join(';'));if(peak<.0001)throw Error('App audio was silent');capture.encode();
  const result={profile,action,folder:name,runtime_revision:ready.runtime_revision,complete:true,participant:false,motion:false,duration_s:capture.duration,events,final:lastState.scenario,peak_audio_rms:peak,source_frames:{navigation:capture.nav.length,road:capture.road.length},video:'Actual rendered navigation and existing CARLA camera feed, arrival timestamps, repeated frames in 30fps container, no interpolation',audio:'Digital capture of the app playback graph, including cached AI speech and scene sounds; not a microphone or physical speaker recording',errors};
  fs.writeFileSync(path.join(folder,'result.json'),JSON.stringify(result,null,2));console.log('SAVED',folder);return result;
 }catch(e){if(capture&&!capture.finished)try{await capture.stop()}catch{};fs.writeFileSync(path.join(folder,'failure.json'),JSON.stringify({profile,action,session:sid,error:e.stack,events},null,2));try{const s=await api('/state');if(s.scenario?.session===sid&&!s.scenario.completed)await api('/control',{session_id:sid,mode:'paused'})}catch{};await context.close();throw e;}
}
function assertOwned(s){if(s.kind!=='hongik-native-carla'||s.motion?.enabled)throw Error('Owned native CARLA with motion OFF is required');}
(async()=>{fs.mkdirSync(root,{recursive:true});if((await api('/api/participant/current')).participant)throw Error('Participant experiment left untouched');const browser=await chromium.launch({channel:'msedge',headless:true});const results=[];try{for(const [p,a] of cases){if(!['congestion','night'].includes(p)||!['horn','widen','merge','pass','notify','maintain'].includes(a))throw Error('Unsupported recording case');results.push(await record(browser,p,a));}}finally{await browser.close();const manifest='batch-'+Date.now()+'.json';fs.writeFileSync(path.join(root,manifest),JSON.stringify(results,null,2));}})().catch(e=>{console.error(e.stack);process.exitCode=1});
