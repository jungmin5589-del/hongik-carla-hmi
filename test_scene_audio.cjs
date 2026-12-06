const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
function load(name){const m={exports:{}};vm.runInNewContext(fs.readFileSync(path.join(__dirname,name),'utf8'),{module:m,Date,globalThis});return m.exports}
const {AudioLease}=load('scene_audio.js'),{SpeechGate}=load('exterior_sound.js');
const {shouldPlayIndicator}=load('scene_audio.js');
const requested={action:'pass',phase:'queued',turn_signal:'left',turn_signal_requested:true};
for(const study of [null,{}, {...requested,turn_signal_requested:false},{...requested,action:'widen'},{...requested,phase:'idle'},{...requested,phase:'observing'}])assert.equal(shouldPlayIndicator({study}),false);
assert.equal(shouldPlayIndicator({study:requested}),true);
assert.equal(shouldPlayIndicator({study:{...requested,action:'merge',phase:'applying'}}),false);
assert.equal(shouldPlayIndicator({completed:true,study:requested}),false);
assert.equal(shouldPlayIndicator({study:{...requested,phase:'applying',turn_signal:null}}),true);
assert.equal(shouldPlayIndicator({study:{...requested,action:'merge',phase:'applying',turn_signal:null}}),false);
console.log('PASS indicators require an executed lane-change request, never a hazard or unrelated action');
let value=null,now=100;const store={getItem:()=>value,setItem:(k,v)=>value=v,removeItem:()=>value=null};
const a=new AudioLease('a',()=>{},{store,now:()=>now}),b=new AudioLease('b',()=>{},{store,now:()=>now});
a.claim();assert(a.owns());assert(!b.owns());b.claim();assert(!a.owns());assert(b.owns());
a.release();assert(b.owns(),'Old tab cannot release the active tab');now+=7000;assert(a.owns(),'A crashed tab lease expires');assert(!b.owns());
const gate=new SpeechGate(),cue={index:1,key:'call',expires_s:12};gate.offer(cue,5);assert.equal(gate.take(5,false),'call');gate.retry(cue,6);assert.equal(gate.take(6,false),'call','Rejected browser playback is retryable');
gate.retry(cue,13);assert.equal(gate.take(13,false),null,'Expired speech is never replayed');
console.log('PASS single audio owner, explicit takeover, expiry and rejected-play retry');
// A real WebAudio render verifies that the relay click has signal energy.
async function checkIndicator(){
 const {createRequire}=require('node:module'),path=require('node:path');
 const req=createRequire(path.join(require('node:os').homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'));
 const browser=await req('playwright').chromium.launch({channel:'msedge',headless:true});
 try{
  const page=await browser.newPage();await page.addScriptTag({path:path.join(__dirname,'scene_audio.js')});
  const result=await page.evaluate(async()=>{
   const ctx=new OfflineAudioContext(1,48000,48000),signal=new HongikSceneSound.TurnSignal(ctx);
   signal.update(true,0);const once=signal.count;signal.update(true,.1);const duplicate=signal.count;
   const buffer=await ctx.startRendering(),data=buffer.getChannelData(0);
   const energy=data.reduce((s,x)=>s+x*x,0);signal.update(false,.2);
   return {energy,once,duplicate,pending:signal.active.size};
  });assert(result.once>=3);assert.equal(result.once,result.duplicate);assert(result.energy>.001);assert.equal(result.pending,0);
  console.log('PASS actual decoded indicator audio, duplicate-update suppression and stop');
 }finally{await browser.close()}
}
checkIndicator().catch(e=>{console.error(e);process.exitCode=1});
