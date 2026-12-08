/* Real language, card and operator scripts; synthetic APIs, no CARLA/MH. */
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const req=require('node:module').createRequire(path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'));
const {chromium}=req('playwright');
const python=process.env.HONGIK_TEST_PYTHON;
const fixture=JSON.parse(execFileSync(python,['-I','-B','-X','utf8','-c',
 'import sys,json;sys.path.insert(0,sys.argv[1]);from english_locale import catalog as en;from chinese_locale import catalog as zh;from experiment_protocol import options;from midterm_study import COPY;print(json.dumps(dict(en=en(),zh=zh(),options={p:options(p) for p in ("congestion","night")},copy=COPY)))',__dirname],{encoding:'utf8'}));
const scan=()=>{const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT),out=[];while(w.nextNode()){const n=w.currentNode;if(!/[가-힣]/.test(n.data)||n.parentElement.closest('script,style,select,textarea,[data-no-translate]'))continue;const r=document.createRange();r.selectNode(n);if([...r.getClientRects()].some(x=>x.width&&x.height)&&getComputedStyle(n.parentElement).visibility!=='hidden')out.push(n.data.trim())}return [...new Set(out)].filter(Boolean)};
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{
 const context=await browser.newContext({viewport:{width:1440,height:1000}}),errors=[];let feed=null,round=1;
 let state={phase:'live',ready:true,completed:true,active:false,recording:true,experiment_index:1,session:'previous',participant:{id:'qa',name:'QA'},sync:{state:'local-only'},revision:'fixture'};
 const posts=[];
 await context.route('https://locale.test/**',async route=>{const u=new URL(route.request().url()),p=u.pathname;
  if(p==='/navigation')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/course_ui/cockpit.css"><link rel="stylesheet" href="/midterm_panel.css"><body><header><b class="wordmark">DRIVE</b></header><main><div class="visualization"></div><div class="map-panel"><div id="route-card"></div></div></main><footer><button id="temperature">21</button></footer><script>window.HongikFeedback={say:()=>Promise.resolve(true),stop:()=>{}};</script><script src="/language.js"></script><script src="/midterm_panel.js"></script></body>'});
  if(p==='/operator')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><body><select id="passenger-language"><option value="ko">KO</option><option value="en">EN</option><option value="zh">ZH</option></select><input id="name" value="QA"><input id="test" type="checkbox"><select id="order"><option value="0">0</option></select><select id="voice-output"><option value="pc">PC</option></select><div id="rounds"></div><button id="new-participant"></button><button id="stt"></button><button id="end"></button>'+['now-round','now-state','status','speech','recording-state','sync-state','build-state'].map(id=>`<p id="${id}"></p>`).join('')+'<script src="/language.js"></script><script src="/experiment_setup.js"></script></body>'});
  if(p.startsWith('/api/language/'))return route.fulfill({json:fixture[p.split('/').pop()]});
  if(p==='/api/state')return route.fulfill({json:feed});
  if(p==='/api/experiment/status')return route.fulfill({json:state});
  if(p==='/api/participant/current')return route.fulfill({json:{participant:state.participant}});
  if(p==='/api/stt/status'){await new Promise(r=>setTimeout(r,6000));try{return await route.fulfill({json:{state:'ready'}})}catch{return}}
  if(p==='/api/select'){posts.push(route.request().postDataJSON());state={...state,completed:false,ready:true,session:'next',experiment_index:posts.at(-1).experiment_index};return route.fulfill({json:{accepted:true}})}
  if(p==='/api/command'){posts.push(route.request().postDataJSON());return route.fulfill({json:{accepted:true,session_id:'fixture',command_id:'queued'}})}
  if(p==='/api/reply')return route.fulfill({json:{accepted:true}});
  if(p==='/api/research-voice')return route.fulfill({json:{voices:{}}});
  const f=path.join(__dirname,p.startsWith('/vendor/')?'course_ui'+p:p.slice(1));return fs.existsSync(f)&&fs.statSync(f).isFile()?route.fulfill({path:f}):route.fulfill({status:204});
 });
 const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));
 async function update(profile,lang,active=true){const copy=fixture.copy[profile];feed={connected:true,experiment:{index:profile==='night'?4:2,language:lang,ai_enabled:true,practice:false},research:{recording:true},session:{session_id:'fixture-'+round,stage:'running',navigation:{id:'nav-'+round,research_event:{condition:'B',active,pending:false,title:copy[0],situation:copy[1],vehicle_action:copy[2],options:fixture.options[profile],study:{phase:'idle'},outcome:{phase:'idle'}}}},nurec:{profile,speed_kph:30,scenario:{elapsed_s:120,completed:false}},ego:{speed_kmh:30},route:{remaining_m:2000},actors:[]};await page.evaluate(async()=>window.CockpitUpdate(await(await fetch('/api/state')).json()))}
 for(const lang of ['en','zh'])for(const profile of ['congestion','night']){
  round++;await page.goto('https://locale.test/navigation?lang='+lang);await page.evaluate(()=>window.HongikLocale.ready);
  await update(profile,lang);await page.locator('#research-launch').evaluate(e=>e.click());await page.locator('#research-dialog').waitFor();
  if(await page.locator('#research-options-open').isVisible())await page.locator('#research-options-open').click();
  await page.waitForTimeout(120);
  for(const option of fixture.options[profile])assert.equal(await page.locator('[data-action="'+option.action+'"] strong').textContent(),fixture[lang].strings[option.label]);
  assert.deepEqual(await page.evaluate(scan),[],lang+' '+profile+' cards');
  await page.locator('[data-action="'+fixture.options[profile][0].action+'"]').click();await page.waitForTimeout(80);
  assert.deepEqual(await page.evaluate(scan),[],lang+' '+profile+' countdown');
  await page.locator('[data-action="'+fixture.options[profile][0].action+'"][data-counting]').waitFor();await page.locator('[data-action="'+fixture.options[profile][0].action+'"]').click();
 }
 // A customer-support countdown or receipt yields to a newly arriving situation.
 for(const lang of ['ko','en','zh'])for(const receipt of [false,true]){
  round++;await page.goto('https://locale.test/navigation?lang='+lang);await page.evaluate(()=>window.HongikLocale.ready);
  await update('night',lang,false);
  await page.locator('#footer-help').click();
  await page.locator('#fixed-action-countdown').waitFor();
  if(receipt)await page.locator('#research-dialog[data-help-receipt]').waitFor();
  const commandsBefore=posts.length;
  await update('night',lang,true);
  await page.waitForFunction(()=>document.querySelector('#fixed-action-countdown').hidden&&document.querySelector('#research-dialog').hidden&&!document.body.classList.contains('help-yield'));
  await page.locator('#situation-card').waitFor();
  if(!receipt)assert(posts.slice(commandsBefore).some(x=>x.choice==='study_fixed_help'||x.action==='study_fixed_help_record'),'support request stays recorded during takeover');
  await page.locator('#research-launch').evaluate(e=>e.click());await page.locator('#research-dialog').waitFor();
  await page.waitForFunction(()=>!document.body.classList.contains('sc-big'));
  assert.equal(await page.locator('#situation-card').isVisible(),false,'no duplicate lower-left card while panel is open');
  if(lang!=='ko')assert.deepEqual(await page.evaluate(scan),[],lang+' takeover panel');
 }
 // Already-open Korean navigation follows a selection on the operator screen.
 await page.goto('https://locale.test/navigation?lang=ko');await update('night','ko');
 const operator=await context.newPage();operator.on('pageerror',e=>errors.push(e.message));await operator.goto('https://locale.test/operator?lang=ko');
 for(const lang of ['en','zh','ko','en']){
  await operator.selectOption('#passenger-language',lang);
  await page.waitForFunction(lang=>window.HongikLocale.lang===lang,lang);
  await operator.waitForFunction(lang=>window.HongikLocale.lang===lang,lang);
  if(lang!=='ko'){assert.deepEqual(await operator.evaluate(scan),[],lang+' operator');assert.deepEqual(await page.evaluate(scan),[],lang+' existing navigation')}
 }
 // Even a six-second STT status request must not hold the next-trial controls.
 const button=operator.locator('#rounds button').nth(2);await button.click();
 await button.waitFor({state:'visible'});await operator.waitForFunction(()=>!document.querySelectorAll('#rounds button')[3].disabled,null,{timeout:2500});
 const selection=posts.find(p=>p.experiment_index===2);assert.equal(selection.language,'en');assert.equal(selection.open_navigation,true);
 assert.deepEqual(errors,[]);console.log('PASS support takeover (countdown/receipt), hidden duplicate card, EN/ZH S1/S2 cards and countdown, KO/EN/ZH live switch, new-round language, recording-on next-trial buttons with slow STT');
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
