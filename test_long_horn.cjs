const assert=require('node:assert/strict'),path=require('node:path'),{createRequire}=require('node:module');
const req=createRequire(path.join(require('node:os').homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'));
(async()=>{
 const browser=await req('playwright').chromium.launch({channel:'msedge',headless:true});
 try{
  const page=await browser.newPage();await page.addScriptTag({path:path.join(__dirname,'scene_audio.js')});
  const result=await page.evaluate(async()=>{
   async function render(cancel){
    const ctx=new OfflineAudioContext(1,48000*4,48000),sound=Object.create(HongikSceneSound.SceneAudio.prototype);
    Object.assign(sound,{ctx,session:'test',hits:new Set(),nodes:[],lease:{release(){}}});let ended=0;
    const listen=()=>ended++;addEventListener('hongik-horn-ended',listen);
    sound.horn(3);if(cancel)sound.stop();
    const buf=await ctx.startRendering(),a=buf.getChannelData(0);
    const rms=(from,to)=>Math.sqrt(a.slice(from*48000,to*48000).reduce((sum,x)=>sum+x*x,0)/((to-from)*48000));
    const result={peak:a.reduce((v,x)=>Math.max(v,Math.abs(x)),0),early:rms(.2,1),late:rms(2.5,2.9),after:rms(3.1,3.9),ended};
    removeEventListener('hongik-horn-ended',listen);return result;
   }
   return {played:await render(false),cancelled:await render(true)};
  });
  assert(result.played.early>.15);assert(result.played.late>.15);assert(result.played.peak<.95);
  assert.equal(result.played.after,0);assert.equal(result.played.ended,1);
  assert.equal(result.cancelled.peak,0);assert.equal(result.cancelled.ended,0);
  console.log('PASS 3-second rendered horn, sustained energy, no clipping, single completion and session-stop silence',JSON.stringify(result));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});

