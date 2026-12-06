const assert=require('node:assert/strict');
const mod={exports:{}};new Function('module',require('node:fs').readFileSync(__dirname+'/recorded_cabin.js','utf8'))(mod);const {gain,dynamics,Player}=mod.exports;
assert.equal(gain(0),0);assert.equal(gain(-5),0);assert.equal(gain(NaN),0);
assert(gain(30)>gain(5));assert(gain(30,true)<gain(30)*.3);assert.equal(gain(30,false,0),0);
let timer,cleared=0,oscillators=0;const media=[];
global.setInterval=f=>(timer=f,1);global.clearInterval=()=>cleared++;
global.Audio=class{
 constructor(url){this.url=url;this.duration=240.88;this.currentTime=0;this.playbackRate=1;this.paused=true;this.events={};media.push(this)}
 addEventListener(k,f){this.events[k]=f}play(){this.paused=false;return Promise.resolve()}
 pause(){this.paused=true}removeAttribute(){}load(){}
};
const node=()=>({gain:{value:0,setTargetAtTime(v){this.value=v}},connect(){return this},disconnect(){this.disconnected=true}});
const ctx={currentTime:0,destination:{},createGain:node,createMediaElementSource:node,createBiquadFilter:()=>({...node(),frequency:{value:0,setTargetAtTime(v){this.value=v}}}),createOscillator(){oscillators++;throw Error('No synthetic sources')}};
const p=new Player(ctx,{url:'/api/cabin-audio/drive.mp3'});
assert(media.every(a=>a.paused));p.update(0,[],false,.65);assert(media.every(a=>a.paused));
p.update(30,[],false,.65);assert(!media[0].paused);assert(media[1].paused);assert(p.master.gain.value>0);
media[0].currentTime=239;timer();assert(!media[1].paused);assert(p.crossing);
media[1].currentTime=1.5;timer();assert(Math.abs(p.rows[0].node.gain.value-Math.SQRT1_2)<1e-6);
media[1].currentTime=3;timer();assert(media[0].paused);assert.equal(p.active,1);
p.update(0,[],false,.65);assert.equal(p.master.gain.value,0);assert(media.every(a=>a.playbackRate===1));assert.equal(oscillators,0);
assert(dynamics(80).high>dynamics(30).high);assert(dynamics(35,2).bass>dynamics(35,-2).bass);
p.dispose();p.dispose();assert.equal(cleared,1);assert(media.every(a=>a.paused));
assert.throws(()=>new Player(ctx,{url:'https://example.com/audio.mp3'}));
console.log('PASS recorded cabin: actual media only, natural pitch, stationary mute, voice ducking, equal-power long-loop overlap, cleanup');

const layers=new Player(ctx,{url:'/api/cabin-audio/drive.mp3',highway:{url:'/api/cabin-audio/highway.mp3'}});
layers.update(30,[],false,.65);assert.equal(layers.highDeck,null);
layers.update(80,[],false,.65);assert(layers.highDeck);assert.equal(layers.blend,1);assert(layers.highDeck.master.gain.value>0);
layers.update(0,[],false,.65);assert.equal(layers.master.gain.value,0);assert.equal(layers.highDeck.master.gain.value,0);layers.dispose();
assert(media.every(a=>a.playbackRate===1));console.log('PASS real low/high road layers, load EQ, no pitch change and stationary fade');

const excerpt=new Player(ctx,{url:'/api/cabin-audio/drive.mp3',loop:{start_s:100,end_s:120}});
excerpt.update(30,[],false,.65);assert.equal(excerpt.rows[0].audio.currentTime,100);
excerpt.rows[0].audio.currentTime=118;excerpt.mix();
assert(excerpt.crossing);assert.equal(excerpt.rows[1].audio.currentTime,100);
excerpt.rows[1].audio.currentTime=101.5;excerpt.mix();assert(Math.abs(excerpt.rows[0].node.gain.value-Math.SQRT1_2)<1e-6);
excerpt.rows[1].audio.currentTime=103;excerpt.mix();assert.equal(excerpt.active,1);assert.equal(excerpt.rows[0].audio.currentTime,100);
assert(excerpt.rows.every(r=>r.audio.playbackRate===1));excerpt.dispose();
assert.throws(()=>new Player(ctx,{url:'/api/cabin-audio/drive.mp3',loop:{start_s:100,end_s:105}}));
console.log('PASS steady recorded excerpts seek and overlap within their bounds without playing the original indicator sections');
