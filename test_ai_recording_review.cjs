/* Offline recording viewer QA; never calls the CARLA or participant APIs. */
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{pathToFileURL}=require('node:url'),{createRequire}=require('node:module');
const req=createRequire(path.join(require('node:os').homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'));
(async()=>{
 const root=process.env.HONGIK_RECORD_ROOT;if(!root)throw Error('Set the private recording folder explicitly');
 const report=JSON.parse(fs.readFileSync(path.join(root,'recording-overview.json'),'utf8'));if(process.env.HONGIK_EXPECTED_RECORDINGS)assert.equal(report.successful,Number(process.env.HONGIK_EXPECTED_RECORDINGS));
 const qa=path.join(root,'viewer-qa-'+Date.now());fs.mkdirSync(qa);
 const browser=await req('playwright').chromium.launch({channel:'msedge',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(process.env.HONGIK_REVIEW_URL||pathToFileURL(path.join(root,'index.html')).href);assert.equal(await page.locator('.case').count(),report.successful);
  await page.waitForFunction(()=>document.getElementById('navigation').readyState>=1&&document.getElementById('road').readyState>=1);
  await page.locator('#choice').click();await page.locator('#play').click();await page.waitForTimeout(1600);
  const playback=await page.evaluate(()=>{const v=document.getElementById('navigation'),r=document.getElementById('road');return {navTime:v.currentTime,roadTime:r.currentTime,navDuration:v.duration,roadDuration:r.duration,navMuted:v.muted,roadMuted:r.muted,decodedAudioBytes:v.webkitAudioDecodedByteCount}});
  assert(Math.abs(playback.navTime-playback.roadTime)<.6);assert(Math.abs(playback.navDuration-playback.roadDuration)<.2);assert.equal(playback.navMuted,false);assert.equal(playback.roadMuted,true);if(playback.decodedAudioBytes!==undefined)assert(playback.decodedAudioBytes>0);
  await page.locator('#play').click();await page.screenshot({path:path.join(qa,'desktop.png'),fullPage:true});
  await page.locator('.case').last().click();await page.waitForFunction(()=>document.getElementById('navigation').readyState>=1);
  await page.locator('#stills img').evaluateAll(imgs=>imgs.forEach(x=>x.loading='eager'));await page.waitForFunction(()=>[...document.querySelectorAll('#stills img')].every(i=>i.complete&&i.naturalWidth>0));
  await page.setViewportSize({width:900,height:1200});await page.screenshot({path:path.join(qa,'tablet.png'),fullPage:true});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2));assert.deepEqual(errors,[]);
  fs.writeFileSync(path.join(qa,'result.json'),JSON.stringify({recordings:report.successful,playback,errors,scope:'Recorded MP4 playback and offline review UI, not live CARLA or physical audio listening'},null,2));console.log('PASS offline viewer, synchronized playback, decoded audio, stills and tablet layout:',qa,JSON.stringify(playback));
 }finally{await browser.close()}
})().catch(e=>{console.error(e.stack);process.exitCode=1});
