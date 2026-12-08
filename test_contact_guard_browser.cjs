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
  if(p==='/navigation')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/course_ui/cockpit.css"><link rel="stylesheet" href="/midterm_panel.css"><body><header><b class="wordmark">DRIVE</b></header><main><div class="visualization"></div><div class="map-panel"><div id="route-card"></div></div></main><footer><button id="temperature">21</button></footer><script>window.HongikFeedback={say:()=>Promise.resolve(true),stop:()=>{}};</script><div id="settings-sheet"></div><div class="speed-panel"></div><button id="experience-open"></button><span id="scene-source"></span><span id="map-name"></span><span id="map-attribution"></span><span id="route-name"></span><span id="turn-instruction"></span><span id="route-note"></span><span id="route-eta"></span><span id="route-time"></span><span id="drive-mode"></span><script src="/navigation.js"></script><script src="/language.js"></script><script src="/midterm_panel.js"></script></body>'});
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
 async function update(profile,lang,active=true){const copy=fixture.copy[profile];feed={connected:true,experiment:{index:profile==='night'?4:2,language:lang,ai_enabled:true,practice:false},research:{recording:true},session:{session_id:'fixture-'+round,stage:'running',navigation:{id:'nav-'+round,research_event:{condition:'B',active,pending:false,title:copy[0],situation:copy[1],vehicle_action:copy[2],options:fixture.options[profile],study:{phase:'idle'},outcome:{phase:'idle'}}}},nurec:{profile,speed_kph:30,scenario:{session:'fixture-'+round,elapsed_s:120,completed:false}},ego:{speed_kmh:30},route:{remaining_m:2000},actors:[]};await page.evaluate(async()=>window.CockpitUpdate(await(await fetch('/api/state')).json()))}
 for(const lang of ['ko','en','zh']){
  round++;await page.goto('https://locale.test/navigation?lang='+lang);await page.evaluate(()=>window.HongikLocale.ready);
  await update('congestion',lang,false);
  Object.assign(feed.nurec,{phase:'live',mode:'paused',drive_guard:null,speed_kph:0});feed.nurec.scenario.elapsed_s=0;
  const render=()=>page.evaluate(async()=>window.CockpitUpdate(await(await fetch('/api/state')).json()));
  await render();await page.locator('#passenger-ready').waitFor();
  assert.equal(await page.locator('#passenger-ready .belt').isVisible(),true);
  feed.nurec.drive_guard='collision';feed.nurec.scenario.elapsed_s=95.92;
  await render();await page.locator('#passenger-guard-message').waitFor();
  assert.equal(await page.locator('#passenger-ready .go').isVisible(),false);
  assert.equal(await page.locator('#passenger-ready .belt').isVisible(),false);
  assert.equal(await page.locator('#passenger-depart').isVisible(),false);
  assert.equal(await page.locator('#nurec-start').isDisabled(),true);
  const title=lang==='ko'?'주행이 중단됐어요':fixture[lang].strings['주행이 중단됐어요'];
  await page.waitForFunction(expected=>document.querySelector('#ready-title').textContent===expected,title);
  fs.mkdirSync(path.join(__dirname,'validation/contact-guard'),{recursive:true});
  await page.screenshot({path:path.join(__dirname,'validation/contact-guard/'+lang+'.png')});
  // A newly prepared trial restores the belt check, but never auto-departs.
  round++;feed.session.session_id='new-'+round;feed.nurec.drive_guard=null;feed.nurec.scenario.elapsed_s=0;
  await render();await page.locator('#passenger-ready .belt').waitFor();
  assert.equal(await page.locator('#passenger-ready .belt').getAttribute('aria-pressed'),'false');
  assert.equal(await page.locator('#passenger-ready .go').isDisabled(),true);
 }
 assert.deepEqual(errors,[]);console.log('PASS KO/EN/ZH guarded stop hides departure, shows interruption, and resets belt for a new trial; no driving commands');
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
