/* Real interior recordings, equal-power speed blend and gentle load-dependent EQ. */
(function(root){
 'use strict';
 function gain(speed,speaking=false,volume=.65){
  const s=Math.max(0,Math.min(150,Number(speed)||0));
  const moving=Math.min(1,s/8),v=Math.max(0,Math.min(1,Number(volume)||0));
  return moving*(.55+.15*Math.min(1,s/60))*v*(speaking?.28:1);
 }
 function dynamics(speed,acceleration=0){
  const s=Math.max(0,Math.min(150,Number(speed)||0)),a=Math.max(-3,Math.min(3,Number(acceleration)||0));
  const u=Math.max(0,Math.min(1,(s-40)/35)),high=u*u*(3-2*u);
  return {high,lowGain:Math.cos(high*Math.PI/2),highGain:Math.sin(high*Math.PI/2),
   bass:Math.max(-1,Math.min(4,a*1.3)),air:Math.min(3,s/35),cutoff:1600+Math.min(1,s/90)*4300};
 }
 class Deck{
  constructor(ctx,asset,onerror=()=>{}){
   if(!/^\/api\/cabin-audio\/(?:drive|highway)\.mp3$/.test(asset.url))throw new Error('Invalid cabin recording URL');
   this.ctx=ctx;this.dead=false;this.active=0;this.crossing=false;this.started=false;this.failed=false;this.onerror=onerror;
   const clip=asset.loop;
   if(clip&&(!Number.isFinite(clip.start_s)||!Number.isFinite(clip.end_s)||clip.start_s<0||clip.end_s-clip.start_s<10))throw new Error('Invalid cabin recording excerpt');
   this.start=clip?.start_s||0;this.end=clip?.end_s??null;
   this.master=ctx.createGain();this.master.gain.value=0;
   this.bass=ctx.createBiquadFilter();this.bass.type='lowshelf';this.bass.frequency.value=180;
   this.air=ctx.createBiquadFilter();this.air.type='highshelf';this.air.frequency.value=1500;
   this.cabin=ctx.createBiquadFilter();this.cabin.type='lowpass';this.cabin.frequency.value=3000;
   this.master.connect(this.bass).connect(this.air).connect(this.cabin).connect(ctx.destination);
   this.rows=[0,1].map(index=>{
    const audio=new Audio(asset.url);audio.preload='auto';
    if(typeof document!=='undefined'){
     audio.hidden=true;audio.id='recorded-cabin-media-'+(asset.url.endsWith('/highway.mp3')?'highway-':'')+index;
     audio.setAttribute('aria-label','실제 실내 주행 녹음');document.body.append(audio);
    }
    const source=ctx.createMediaElementSource(audio),node=ctx.createGain();node.gain.value=0;
    source.connect(node).connect(this.master);
    audio.addEventListener('error',()=>{if(!this.dead){this.failed=true;this.master.gain.value=0;onerror()}});
    return {audio,source,node};
   });
   this.timer=setInterval(()=>this.mix(),100);
  }
  play(row){
   if(this.dead)return;
   if(row.audio.currentTime<this.start||(this.end!==null&&row.audio.currentTime>=this.end))row.audio.currentTime=this.start;
   row.audio.play().catch(()=>{if(!this.dead){this.failed=true;this.master.gain.value=0;this.onerror()}});
  }
  mix(){
   if(this.dead||!this.started||this.failed)return;
   const a=this.rows[this.active],b=this.rows[1-this.active],now=this.ctx.currentTime;
   const end=Math.min(this.end??Infinity,a.audio.duration);
   if(!this.crossing&&Number.isFinite(end)&&end-a.audio.currentTime<3){
    b.audio.currentTime=this.start;this.crossing=true;this.play(b);
   }
   if(this.crossing){
    const u=Math.max(0,Math.min(1,(b.audio.currentTime-this.start)/3));
    a.node.gain.setTargetAtTime(Math.cos(u*Math.PI/2),now,.08);
    b.node.gain.setTargetAtTime(Math.sin(u*Math.PI/2),now,.08);
    if(u>=1){a.audio.pause();a.audio.currentTime=this.start;this.active=1-this.active;this.crossing=false}
   }else a.node.gain.setTargetAtTime(Math.max(0,Math.min(1,(a.audio.currentTime-this.start)/1.2)),now,.12);
  }
  update(speed,traffic,speaking,volume=.65,acceleration=0){
   const value=gain(speed,speaking,volume);
   this.master.gain.setTargetAtTime(this.failed?0:value,this.ctx.currentTime,.65);
   const eq=dynamics(speed,acceleration),now=this.ctx.currentTime;
   this.bass.gain.setTargetAtTime(eq.bass,now,.4);this.air.gain.setTargetAtTime(eq.air,now,.65);this.cabin.frequency.setTargetAtTime(eq.cutoff,now,.65);
   // Keep the original recording at natural pitch/rate. Fade out at a standstill.
   if(value>0&&!this.started){this.started=true;this.play(this.rows[this.active])}
   return value;
  }
  dispose(){
   if(this.dead)return;this.dead=true;clearInterval(this.timer);
   for(const r of this.rows){r.audio.pause();r.audio.removeAttribute('src');r.audio.load();r.audio.remove?.();r.source.disconnect();r.node.disconnect()}
   for(const node of [this.master,this.bass,this.air,this.cabin])node.disconnect();
  }
 }
 class Player extends Deck{
  constructor(ctx,asset,onerror=()=>{}){super(ctx,asset,onerror);this.highAsset=asset.highway;this.highDeck=null;this.lastSpeed=null;this.lastTime=ctx.currentTime;this.acceleration=0;this.blend=0}
  update(speed,traffic,speaking,volume=.65){
   const now=this.ctx.currentTime,dt=Math.max(.08,Math.min(1,now-this.lastTime));
   const measured=this.lastSpeed===null?0:(speed-this.lastSpeed)/3.6/dt;
   this.acceleration+=Math.min(1,dt/.5)*(Math.max(-3,Math.min(3,measured))-this.acceleration);
   this.lastSpeed=speed;this.lastTime=now;
   const p=dynamics(speed,this.acceleration),blend=this.highAsset?p.high:0;this.blend=blend;
   if(blend>.001&&!this.highDeck)this.highDeck=new Deck(this.ctx,this.highAsset,()=>{});
   if(this.highDeck?.failed){this.highDeck.dispose();this.highDeck=null;this.highAsset=null;this.blend=0}
   const low=this.blend?Math.cos(this.blend*Math.PI/2):1;
   const result=super.update(speed,traffic,speaking,volume*low,this.acceleration);
   this.highDeck?.update(speed,traffic,speaking,volume*Math.sin(this.blend*Math.PI/2),this.acceleration);
   return result;
  }
  dispose(){this.highDeck?.dispose();this.highDeck=null;super.dispose()}
 }
 const api={gain,dynamics,Player};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.RecordedCabin=api;
})(globalThis);
