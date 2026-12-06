/* Isolated progress UI states; no simulator commands or participant records. */
const fs=require('fs'),path=require('path'),os=require('os'),assert=require('assert/strict'),{createRequire}=require('module');
const req=createRequire(path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'));
const {chromium}=req('playwright');
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true,args:['--use-angle=swiftshader']});try{
 const page=await browser.newPage({viewport:{width:1194,height:834}}),errors=[],requests=[];page.on('pageerror',e=>errors.push(e.message));
 const folder=process.env.HONGIK_QA_OUTPUT||path.join(os.tmpdir(),'hongik-maneuver-'+Date.now());fs.mkdirSync(folder,{recursive:true});
 await page.route('https://maneuver.test/**',async route=>{const u=new URL(route.request().url());
  if(u.pathname==='/')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/course_ui/cockpit.css"><link rel="stylesheet" href="/midterm_panel.css"><style>html,body{width:100%;height:100%;margin:0}main{height:calc(100vh - 128px);display:flex}.visualization{position:relative;width:40%;height:100%}.map-panel{position:relative;width:60%;height:100%}</style><body><header><b class="wordmark">DRIVE</b></header><main><div class="visualization"></div><div class="map-panel"><div id="route-card"></div></div></main><footer><button id="temperature">21</button></footer><script>window.HongikFeedback={say:()=>Promise.resolve(true),stop:()=>{}};</script><script src="/midterm_panel.js"></script></body>'});
  if(u.pathname==='/api/command'){requests.push(JSON.parse(route.request().postData()));return route.fulfill({json:{accepted:true}});}
  if(u.pathname==='/api/research-voice')return route.fulfill({json:{voices:{}}});
  const f=path.join(__dirname,u.pathname.startsWith('/vendor/')?'course_ui'+u.pathname:u.pathname.slice(1));return fs.existsSync(f)?route.fulfill({path:f}):route.fulfill({status:204});
 });await page.goto('https://maneuver.test/');
 const update=(phase='idle',moving=false,speed=0,status='achieved',action='pass')=>page.evaluate(({phase,moving,speed,status,action})=>{const e={condition:'B',active:phase==='idle',pending:phase!=='idle',title:'앞차가 느리게 가고 있어요',situation:'왼쪽 차량이 지나가요',vehicle_action:'간격을 유지해요',options:[],feedback:'안전한 틈을 기다리고 있어요',study:{phase,action:phase==='idle'?null:action,lane_started:moving,countdown_s:3},outcome:{phase,status,summary:phase==='observing'?'차로를 변경했어요':'',observe_s:20,observed_s:0}};window.CockpitUpdate({connected:true,session:{session_id:'fixture',stage:'running',navigation:{id:'fixture-nav',research_event:e}},nurec:{profile:'congestion',speed_kph:speed,scenario:{elapsed_s:55,completed:false}},ego:{speed_kmh:speed},route:{remaining_m:2000},actors:[]})},{phase,moving,speed,status,action});
 await update();await page.locator('#research-launch').evaluate(e=>e.click());await page.locator('#research-dialog').waitFor({state:'visible'});
 await update('queued');assert.equal(await page.locator('#research-maneuver-progress').isVisible(),true);assert.equal(await page.locator('#maneuver-title').textContent(),'추월 시도 중');
 await update('applying',false,0);assert.equal(await page.locator('#maneuver-title').textContent(),'추월 시도 중');assert.match(await page.locator('#passenger-status').textContent(),/추월 시도 중/);await page.screenshot({path:path.join(folder,'waiting.png')});
 await update('applying',true,30);assert.equal(await page.locator('#maneuver-title').textContent(),'왼쪽 차로 이동 중');await page.screenshot({path:path.join(folder,'moving.png')});
 await update('observing',true,35);assert.equal(await page.locator('#maneuver-title').textContent(),'차로 이동 완료');
 // S1 merge shares the card but reads as a lane change into 1차로, not an overtake.
 await update('queued',false,0,'achieved','merge');assert.equal(await page.locator('#maneuver-title').textContent(),'차선 변경 시도 중');assert.match(await page.locator('#passenger-status').textContent(),/차선 변경 시도 중/);
 await update('applying',true,30,'achieved','merge');assert.equal(await page.locator('#maneuver-title').textContent(),'1차로로 이동 중');
 await page.emulateMedia({reducedMotion:'reduce'});assert.equal(await page.locator('.maneuver-spinner').evaluate(e=>getComputedStyle(e).animationName),'none');
 await update('applying',false,0);await page.locator('#research-close').click();await update('applying',false,0);assert.match(await page.locator('#pane-copy').textContent(),/추월 시도 중/);
 await page.evaluate(()=>{window.CockpitUpdate({connected:true,session:{session_id:'fixture',stage:'running',navigation:{id:'fixture-nav',research_event:{condition:'B',active:true,pending:true,title:'Horn',options:[],study:{phase:'applying',action:'horn',finish_after_horn:true},outcome:{phase:'applying'}}}},nurec:{profile:'congestion',scenario:{session:'fixture',elapsed_s:55,completed:false,horn_count:1}},ego:{speed_kmh:25},route:{remaining_m:2000},actors:[]});dispatchEvent(new CustomEvent('hongik-horn-ended',{detail:{session:'stale'}}))});
 await page.waitForTimeout(80);assert.equal(requests.filter(r=>r.action==='study_horn_finished').length,0);
 await page.evaluate(()=>dispatchEvent(new CustomEvent('hongik-horn-ended',{detail:{session:'fixture'}})));
 for(let i=0;i<30&&!requests.some(r=>r.action==='study_horn_finished');i++)await page.waitForTimeout(30);
 assert.equal(requests.filter(r=>r.action==='study_horn_finished').length,1,'Current scene sound completion reaches the backend');
 assert.deepEqual(errors,[]);console.log('PASS queued, stationary waiting, moving, completed and closed-panel progress; fixtures only:',folder);
}finally{await browser.close()}})().catch(e=>{console.error(e.stack);process.exitCode=1});
