/* Owned CARLA + real WebAudio end event. Anonymous development check only. */
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{createRequire}=require('node:module');
const req=createRequire(path.join(require('node:os').homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'));
const {chromium}=req('playwright');
(async()=>{
 const root=process.env.HONGIK_QA_OUTPUT;if(!root)throw Error('An explicit local evidence folder is required');fs.mkdirSync(root,{recursive:true});
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--use-angle=swiftshader']});
 const context=await browser.newContext({viewport:{width:1194,height:834}}),request=context.request,base='http://127.0.0.1:8774';
 const api=async(url,body)=>{const r=await(body===undefined?request.get(base+url):request.post(base+url,{data:body}));const v=await r.json();if(!r.ok())throw Error(v.error||r.status());return v};
 const until=async(fn,seconds)=>{const end=Date.now()+seconds*1000;while(Date.now()<end){const r=await fn();if(r)return r;await new Promise(r=>setTimeout(r,100))}throw Error('Timed out')};
 try{
  assert.equal((await api('/api/participant/current')).participant,null);
  for(const [index,profile] of [[2,'congestion'],[4,'night']]){
   const initial=await api('/state');assert(!initial.motion?.enabled);assert(!initial.scenario||initial.scenario.completed||initial.scenario.elapsed_s===0,'Leave another unfinished drive untouched');
   await api('/api/select',{experiment_index:index,option_order:0,language:'ko'});
   const ready=await until(async()=>{const s=await api('/state');if(s.error)throw Error(s.error);return s.phase==='live'&&s.departure_ready?s:null},150),sid=ready.scenario.session;
   const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
   await page.addInitScript(()=>{window.qaHorn=[];const original=AudioContext.prototype.createOscillator;AudioContext.prototype.createOscillator=function(...args){const o=original.apply(this,args),start=o.start.bind(o);o.start=(...a)=>{if([350,440].includes(o.frequency.value)){const meter=this.createAnalyser();meter.fftSize=256;o.connect(meter);qaHorn.push({frequency:o.frequency.value,meter,started:performance.now()})}return start(...a)};return o}});
   await page.goto(base+'/navigation?voice=0',{waitUntil:'domcontentloaded'});await page.waitForFunction(()=>Boolean(window.HongikSceneAudio));await page.locator('body').click({position:{x:4,y:4}});
   await until(()=>page.evaluate(()=>window.HongikSceneAudio?.getState().context==='running'),15);
   console.log(profile,'ready, audio context running');await api('/control',{mode:'auto',session_id:sid});
   const before=await until(async()=>{const s=await api('/state');if(s.drive_guard||s.scenario.collision_count)throw Error('Physical drive guard');return s.scenario.onset?s:null},85);
   const command=async(action,details={})=>{const c=await api('/api/command',{session_id:sid,navigation_id:sid+'-weaving',request_id:crypto.randomUUID(),action,client_event:details});const reply=await api('/api/reply?session='+sid+'&id='+c.command_id);assert(reply.accepted,reply.message)};
   await command('study_open',{options_visible:true});await command('study_choice',{choice:'study_horn'});
   const started=performance.now();await command('study_horn');let peak=0;const samples=[];
   const done=await until(async()=>{const audio=await page.evaluate(()=>qaHorn.map(q=>{const a=new Float32Array(256);q.meter.getFloatTimeDomainData(a);return {frequency:q.frequency,rms:Math.sqrt(a.reduce((s,v)=>s+v*v,0)/a.length)}}));peak=Math.max(peak,...audio.map(a=>a.rms));const s=await api('/state');samples.push(s);if(s.drive_guard||s.scenario.collision_count)throw Error('Physical horn-stop guard');return s.scenario.completed?s:null},6);
   const elapsed=(performance.now()-started)/1000;assert.equal(done.scenario.completion_reason,'horn_audio_finished');assert.equal(done.scenario.horn_count,1);assert.equal(done.scenario.outcome.observed_s,0);assert(elapsed<4);assert(peak>.01,'Real oscillator signal was generated');
   assert.equal(done.physical_vehicles,before.physical_vehicles);assert.equal(done.physical_passing_vehicles,before.physical_passing_vehicles);assert.deepEqual(errors,[]);
   await new Promise(r=>setTimeout(r,3500));const stopped=await api('/state');assert.equal(stopped.scenario.collision_count,0);assert(!stopped.drive_guard);assert(stopped.speed_kph<.5);
   const result={profile,seconds_from_execution_to_end:elapsed,horn_count:done.scenario.horn_count,completion_reason:done.scenario.completion_reason,peak_oscillator_rms:peak,vehicles:done.physical_vehicles,passing_vehicles:done.physical_passing_vehicles,collisions:stopped.scenario.collision_count,scope:'Actual CARLA and browser WebAudio signal/end event; no physical speaker listening or participant claim'};
   fs.writeFileSync(path.join(root,profile+'-result.json'),JSON.stringify(result,null,2));fs.writeFileSync(path.join(root,profile+'-samples.json'),JSON.stringify(samples));console.log(JSON.stringify(result));await page.close();
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e.stack);process.exitCode=1});
