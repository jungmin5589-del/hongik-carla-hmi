/* Isolated progress UI states; no simulator commands or participant records. */
const fs=require('fs'),path=require('path'),os=require('os'),assert=require('assert/strict'),{createRequire}=require('module');
const req=createRequire(path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'));
const {chromium}=req('playwright');
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true,args:['--use-angle=swiftshader']});try{
 const page=await browser.newPage({viewport:{width:1194,height:834}}),errors=[],requests=[];page.on('pageerror',e=>errors.push(e.message));
 const folder=process.env.HONGIK_QA_OUTPUT||path.join(os.tmpdir(),'hongik-maneuver-'+Date.now());fs.mkdirSync(folder,{recursive:true});
 await page.route('https://maneuver.test/**',async route=>{const u=new URL(route.request().url());
  if(u.pathname==='/')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/course_ui/cockpit.css"><link rel="stylesheet" href="/midterm_panel.css"><style>html,body{width:100%;height:100%;margin:0}main{height:calc(100vh - 128px);display:flex}.visualization{position:relative;width:40%;height:100%}.map-panel{position:relative;width:60%;height:100%}</style><body><header><b class="wordmark">DRIVE</b></header><main><div class="visualization"></div><div class="map-panel"><div id="route-card"></div></div></main><footer><button id="temperature">21</button></footer><script>window.HongikFeedback={say:()=>Promise.resolve(true),stop:()=>{}};</script><script src="/midterm_panel.js"></script></body>'});
  if(u.pathname==='/api/command'){requests.push(JSON.parse(route.request().postData()));return route.fulfill({json:{accepted:true,session_id:'fixture',command_id:'queued'}});}
  if(u.pathname==='/api/reply')return route.fulfill({json:{accepted:true}});
  if(u.pathname==='/api/research-voice')return route.fulfill({json:{voices:{}}});
  const f=path.join(__dirname,u.pathname.startsWith('/vendor/')?'course_ui'+u.pathname:u.pathname.slice(1));return fs.existsSync(f)?route.fulfill({path:f}):route.fulfill({status:204});
 });await page.goto('https://maneuver.test/');
 const update=(phase='idle',moving=false,speed=0,status='achieved',action='pass',active=phase==='idle',condition='B',completed=false)=>page.evaluate(({phase,moving,speed,status,action,active,condition,completed})=>{document.body.classList.toggle('experiment-off',condition==='A');const e={condition,active,pending:phase!=='idle',title:'앞차가 느리게 가고 있어요',situation:'왼쪽 차량이 지나가요',vehicle_action:'간격을 유지해요',options:[{action:'study_widen',label:'거리 넓히기',detail:'거리 확보'}],feedback:'안전한 틈을 기다리고 있어요',study:{phase,action:phase==='idle'?null:action,lane_started:moving,countdown_s:3},outcome:{phase,status,summary:phase==='observing'?'차로를 변경했어요':'',observe_s:20,observed_s:0}};window.testFeed={connected:true,session:{session_id:'fixture',stage:'running',navigation:{id:'fixture-nav',research_event:e}},nurec:{profile:'congestion',speed_kph:speed,scenario:{elapsed_s:55,completed}},ego:{speed_kmh:speed},route:{remaining_m:2000},actors:[]};window.CockpitUpdate(window.testFeed)},{phase,moving,speed,status,action,active,condition,completed});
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
 await page.reload();
 await page.evaluate(()=>setInterval(()=>{if(window.testFeed)window.CockpitUpdate(window.testFeed)},100));
 await update('idle',false,30,'achieved','pass',false);
 const help=page.locator('#footer-help'), stop=page.locator('#footer-stop');
 await stop.click();await page.locator('#fixed-action-countdown').waitFor();
 await page.locator('#fixed-action-cancel').click();
 await page.waitForFunction(()=>document.getElementById('fixed-action-countdown').hidden);
 await help.click();await page.locator('#fixed-action-countdown').waitFor();
 assert.equal(requests.filter(r=>r.action==='study_fixed_help_record').length,0);
 await page.locator('#prog-title').waitFor();
 assert.equal(await page.locator('#prog-request').textContent(),'실험 중에는 실제로 연결되지 않아요');
 assert.equal(await page.locator('#prog-situation').isVisible(),false);
 await page.locator('#research-dialog').waitFor({state:'hidden',timeout:8500});
 assert(requests.some(r=>r.action==='study_help_receipt_return'&&r.client_event.to==='home'));
 await update();
 await help.click();await page.locator('#prog-title').waitFor();
 assert.equal(await page.locator('#prog-situation').isVisible(),true);
 const option=page.locator('#research-options [data-action=study_widen]');
 await page.waitForFunction(()=>{const b=document.querySelector('#research-options [data-action=study_widen]');return b&&!b.disabled&&!b.closest('[hidden]')},null,{timeout:8500});
 assert(requests.some(r=>r.action==='study_open'&&r.client_event.auto===true));
 await option.click();await page.locator('#research-options [data-action=study_widen][data-counting]').waitFor();
 await Promise.all([page.waitForRequest(request=>request.url().endsWith('/api/command')&&request.postDataJSON()?.action==='study_cancel'),
  option.click()]);
 assert.equal(requests.filter(r=>r.action==='study_fixed_help_record').length,2);
 assert.equal(requests.filter(r=>r.action==='study_fixed_stop').length,0);
 assert(requests.some(r=>r.action==='study_cancel'&&r.client_event.reason==='countdown_undo'));
 await update('queued',false,30,'achieved','safe_stop');
 await page.locator('#research-countdown').waitFor();
 assert.equal(await page.locator('#research-progress').isVisible(),false,'A stop from outside the footer retains its wait');
 await update();
 await page.locator('#research-close').click();
 for(const condition of ['B','A']){
  await update('idle',false,30,'achieved','safe_stop',false,condition);
  const sent=page.waitForRequest(request=>request.url().endsWith('/api/command')&&request.postDataJSON()?.action==='study_fixed_stop');
  await stop.click();await page.locator('#fixed-action-countdown').waitFor();
  await sent;
  await update('queued',false,30,'achieved','safe_stop',false,condition);
  await page.locator('#research-progress').waitFor();
  assert.equal(await page.locator('#research-countdown').isVisible(),false);
  assert.equal(await page.locator('#prog-request').textContent(),'길가에 정차');
  await update('applying',false,30,'achieved','safe_stop',false,condition);
  assert.equal(await page.locator('#research-countdown').isVisible(),false);
  await page.locator('#research-close').click();
 }
 await page.emulateMedia({reducedMotion:'no-preference'});
 await page.evaluate(()=>{window.HongikSurvey={state:()=>({ready:true,open:false})}});
 await update('complete',false,0,'achieved','safe_stop',false,'B',true);
 await page.locator('#survey-gate').waitFor();
 const timings=await page.evaluate(()=>{
  const gate=getComputedStyle(document.getElementById('survey-gate')),button=getComputedStyle(document.getElementById('survey-gate-go'));
  return [gate.animationDuration,button.animationDelay,button.animationDuration];
 });
 assert.deepEqual(timings,['0.5s','0.35s','0.25s']);
 await page.emulateMedia({reducedMotion:'reduce'});
 assert.equal(await page.locator('#survey-gate').evaluate(e=>getComputedStyle(e).animationName),'none');
 assert.deepEqual(errors,[]);console.log('PASS progress, fixed countdown, cancellation automatic help return, immediate fixed stop and survey fade; fixtures only:',folder);
}finally{await browser.close()}})().catch(e=>{console.error(e.stack);process.exitCode=1});
