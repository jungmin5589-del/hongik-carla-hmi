const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const req=require('node:module').createRequire(path.join(require('node:os').homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'));
const {chromium}=req('playwright');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:900,height:720},hasTouch:true}),errors=[],sent=[],surveys=[];
  page.on('pageerror',e=>errors.push(e.message));
  let submitted=false,answer={};
  const scripts=['touch_hangul.js','touch_pinyin.js','touch_keyboard.js','experiment_ui.js','survey_ui.js'];
  await page.route('https://touch.test/**',async r=>{
   const p=new URL(r.request().url()).pathname;
   if(p==='/')return r.fulfill({contentType:'text/html; charset=utf-8',body:'<meta charset="utf-8"><body class="passenger-mode"><div id="research-dialog"><div class="midterm-choices"></div></div><script>window.HongikLocale={lang:"ko"}</script>'+scripts.map(n=>'<script src="/'+n+'"></script>').join('')+'</body>'});
   if(scripts.includes(p.slice(1)))return r.fulfill({path:path.join(__dirname,p.slice(1)),contentType:'application/javascript; charset=utf-8'});
   if(p==='/api/stt/status')return r.fulfill({json:{state:'missing'}});
   if(p==='/api/experiment/request'){const b=r.request().postDataJSON();sent.push(b);return r.fulfill({json:{supported:true,action:'typed_request',confirmation_token:'fixture',message:b.execute?'Recorded':'proposal'}})}
   if(p==='/api/survey'){
    if(r.request().method()==='POST'){const b=r.request().postDataJSON();surveys.push(b);answer=b.answers;submitted=!!b.submit}
    return r.fulfill({json:{session_id:'one',required:true,recording:true,profile:'night',condition:'AI_ON',schema:{questions:[{id:'situation',kind:'text',label:'상황',required:false},{id:'fit',kind:'seven',label:'척도',required:true}]},record:{answers:answer,submitted_utc:submitted?'test':null}}});
   }
   return r.fulfill({status:204});
  });
  await page.goto('https://touch.test/');
  const update=complete=>page.evaluate(complete=>CockpitUpdate({connected:true,experiment:{ai_enabled:true,practice:false},session:{session_id:'one',navigation:{id:'one',research_event:{study:{phase:'idle'},outcome:{phase:'idle'}}}},nurec:{scenario:{completed:complete,elapsed_s:100}}}),complete);
  await update(false);await page.locator('#experiment-type').click();
  const kb=page.locator('#touch-keyboard');await kb.waitFor();fs.mkdirSync(path.join(__dirname,'validation/touch-input'),{recursive:true});
  const key=k=>kb.locator('[data-key="'+k+'"]').click();
  for(const c of 'ㅎㅏㄴㄱㅡㄹ')await key(c);
  assert.equal(await page.locator('#touch-keyboard-editor').inputValue(),'한글');
  await key('back');assert.equal(await page.locator('#touch-keyboard-editor').inputValue(),'한그');
  await key('ㄹ');await key('space');await key('en');for(const c of 'hello')await key(c);
  await key('space');await key('zh');for(const c of 'nihao')await key(c);
  await page.screenshot({path:path.join(__dirname,'validation/touch-input/chinese-keyboard.png')});await kb.locator('#touch-keyboard-candidates button').filter({hasText:/^你$/}).click();
  await kb.locator('#touch-keyboard-candidates button').filter({hasText:/^好$/}).click();
  assert.equal(await page.locator('#touch-keyboard-editor').inputValue(),'한글 hello 你好');
  await page.locator('#touch-keyboard-done').click();await kb.waitFor({state:'hidden'});
  const raw='  한국어 English 中文 <script>bad()</script> \n원문  ';
  await page.locator('#experiment-text').click();await page.locator('#touch-keyboard-editor').fill(raw);
  await page.locator('#touch-keyboard-done').click();
  assert.equal(await page.locator('#experiment-text').inputValue(),raw);
  const propose=async()=>{await page.locator('#experiment-request form button.research-primary').click();await page.locator('#experiment-confirm').waitFor({state:'visible'})};
  await propose();await page.locator('#experiment-confirm').waitFor();
  assert.equal(await page.locator('#experiment-message').textContent(),'‘'+raw+'’를 실행할까요?');
  assert.equal(sent.length,1);assert.equal(sent[0].text,raw);assert.equal(await page.locator('#experiment-message script').count(),0);
  await page.locator('#experiment-cancel').click();assert.equal(await page.locator('#experiment-confirm').isVisible(),false);
  for(const lang of ['en','zh','ko']){
   await page.evaluate(lang=>window.HongikLocale.lang=lang,lang);await propose();
   const message=await page.locator('#experiment-message').textContent();assert(message.includes(raw));
   assert(message.includes(lang==='en'?'Execute':lang==='zh'?'执行':'실행'));
   await page.locator('#experiment-cancel').click();
  }
  await propose();await page.locator('#experiment-text').evaluate(el=>{el.value+='changed';el.dispatchEvent(new Event('input',{bubbles:true}))});
  assert.equal(await page.locator('#experiment-confirm').isVisible(),false);
  await page.locator('#experiment-text').evaluate((el,raw)=>{el.value=raw;el.dispatchEvent(new Event('input',{bubbles:true}))},raw);
  await propose();await page.locator('#experiment-confirm').click();
  assert.equal(sent.at(-1).execute,true);assert.equal(sent.at(-1).text,raw);assert.equal(sent.at(-1).confirmation_token,'fixture');
  await update(true);await page.locator('#post-drive-survey').waitFor();
  await page.setViewportSize({width:390,height:650});await page.locator('textarea[name=situation]').click();await kb.waitFor();await page.screenshot({path:path.join(__dirname,'validation/touch-input/mobile-keyboard.png')});
  await page.locator('#touch-keyboard-editor').fill(raw);await page.locator('#touch-keyboard-done').click();
  assert.equal(await page.locator('textarea[name=situation]').inputValue(),raw);
  await page.locator('#survey-forward').click();await page.locator('input[name=fit][value="5"]').check();
  await page.setViewportSize({width:390,height:650});await page.locator('#survey-submit').click();
  await page.waitForFunction(()=>document.querySelector('#survey-next')&&!document.querySelector('#survey-next').hidden);
  assert.equal(surveys.at(-1).answers.situation,raw);assert.equal(surveys.at(-1).submit,true);
  fs.mkdirSync(path.join(__dirname,'validation/touch-input'),{recursive:true});
  await page.screenshot({path:path.join(__dirname,'validation/touch-input/submitted-mobile.png')});
  assert.deepEqual(errors,[]);
  console.log('PASS Korean composition/backspace, English, Chinese Pinyin, verbatim confirm/cancel/execute, nested survey keyboard and mobile submit');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});