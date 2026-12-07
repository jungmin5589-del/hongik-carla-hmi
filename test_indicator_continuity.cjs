const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const mod={exports:{}},timers=new Set(),starts=[];let stopped=0;
vm.runInNewContext(fs.readFileSync(__dirname+'/scene_audio.js','utf8'),{module:mod,globalThis,Date,Math,setInterval(fn){timers.add(fn);return fn},clearInterval(fn){timers.delete(fn)}});
const {TurnSignal,shouldPlayIndicator,indicatorDeviceEnabled}=mod.exports;
for(const rig_speaker of [true,false]){
 const data={experiment:{voice_output:'tablet'},nurec:{rig_speaker}};
 assert(indicatorDeviceEnabled(data,true));
 assert(!indicatorDeviceEnabled(data,false));
 data.experiment.voice_output='pc';
 assert(!indicatorDeviceEnabled(data,true));
 assert.equal(indicatorDeviceEnabled(data,false),!rig_speaker);
}
const request={action:'pass',phase:'applying',turn_signal_requested:true,turn_signal:null};
assert(shouldPlayIndicator({study:request}),'An aligned lane does not mean the pass is finished');
for(const study of [{...request,turn_signal_requested:false},{...request,phase:'observing'},{...request,phase:'stopping'},{...request,phase:'idle'},{...request,action:'widen'}])assert(!shouldPlayIndicator({study}));
assert(!shouldPlayIndicator({completed:true,study:request}));
assert(shouldPlayIndicator({study:{...request,action:'merge',turn_signal:'left'}}));
const node=()=>({connect(){return this},disconnect(){},gain:{value:0},frequency:{value:0},Q:{value:0}});
const ctx={currentTime:0,sampleRate:48000,destination:{},createBuffer(c,n){const data=new Float32Array(n);return {getChannelData:()=>data}},createBufferSource(){return {...node(),start(at){starts.push(at)},stop(){stopped++}}},createBiquadFilter:node,createGain:node};
const click=new TurnSignal(ctx);click.update(shouldPlayIndicator({study:request}),0);const initial=click.count;
click.update(true,.1);assert.equal(click.count,initial,'Duplicate state updates must not double the rhythm');
for(let second=1;second<=5;second++){
 ctx.currentTime=second;click.update(true,second);for(const fn of timers)fn();
}
assert(starts.length>12);for(let i=1;i<starts.length;i++)assert(Math.abs(starts[i]-starts[i-1]-.4)<1e-6,'One-second state updates retain the 0.4-second audio-clock rhythm');
click.update(false,6);const end=click.count;assert.equal(timers.size,0);assert.equal(click.active.size,0);assert(stopped>0);
ctx.currentTime=8;for(const fn of timers)fn();assert.equal(click.count,end,'No queued clicks after completion');
click.update(true,8);assert.equal(timers.size,1);ctx.currentTime=11.01;for(const fn of [...timers])fn();assert.equal(timers.size,0,'A lost connection cannot leave a permanent blinker sound');
console.log('PASS aligned overtake audio, slow-update continuous clock, duplicate suppression, completion cancellation and stale-state expiry');
