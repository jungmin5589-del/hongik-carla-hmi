/* Exercise the real survey form with a synthetic microphone and delayed STT replies. */
const assert=require('node:assert/strict'),path=require('node:path');
const req=require('node:module').createRequire(path.join(require('node:os').homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'));
const {chromium}=req('playwright');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try{
  const page=await browser.newPage();let session='first',job=0,polls=0,answer='';
  const questions=[{id:'why',kind:'text',label:'Why?',required:false},{id:'fit',kind:'seven',label:'Fit?',required:true}];
  await page.route('https://survey.test/**',async route=>{
   const u=new URL(route.request().url()).pathname;
   if(u==='/')return route.fulfill({contentType:'text/html; charset=utf-8',body:'<meta charset="utf-8"><body class="passenger-mode"><script src="/experiment_ui.js"></script><script src="/survey_ui.js"></script></body>'});
   if(u.endsWith('.js'))return route.fulfill({contentType:'application/javascript; charset=utf-8',path:path.join(__dirname,u.slice(1))});
   if(u==='/api/stt/status')return route.fulfill({json:{state:'ready'}});
   if(u==='/api/stt/transcribe'){
    const b=route.request().postDataJSON();assert.equal(b.purpose,'survey');assert.equal(b.language,'zh');
    const wav=Buffer.from(b.audio,'base64');assert.equal(wav.readUInt32LE(24),16000);assert.ok(wav.length>44);
    return route.fulfill({json:{job:String(++job)}});
   }
   if(u.startsWith('/api/stt/jobs/')){polls++;return route.fulfill({json:{state:answer?'done':'running',text:answer}})}
   if(u==='/api/survey')return route.fulfill({json:{session_id:session,required:true,schema:{questions},recording:false,record:null}});
   return route.fulfill({status:204});
  });
  await page.addInitScript(()=>{
   window.HongikLocale={lang:'zh'};
   navigator.mediaDevices.getUserMedia=async()=>{
    const ctx=new AudioContext(),osc=ctx.createOscillator(),destination=ctx.createMediaStreamDestination();
    osc.connect(destination);osc.start();await ctx.resume();return destination.stream;
   };
  });
  await page.goto('https://survey.test/');
  const end=s=>page.evaluate(s=>CockpitUpdate({connected:true,session:{session_id:s},nurec:{scenario:{completed:true}}}),s);
  await end(session);const dialog=page.locator('#post-drive-survey');await dialog.waitFor();
  const first=dialog.locator('fieldset').first(),ratings=dialog.locator('fieldset').nth(1);
  assert.equal(await ratings.locator('input[type=radio]').count(),7);assert.equal(await ratings.locator('button').count(),0);
  const record=async()=>{await first.locator('button').click();await first.locator('meter').waitFor();await page.waitForFunction(()=>document.querySelector('meter').value>0);await first.locator('button').click()};
  await record();for(let n=0;n<100&&!polls;n++)await page.waitForTimeout(20);assert.ok(polls,await first.locator('small').innerText());
  session='second';await end(session);await dialog.waitFor();answer='上一轮的回答';await page.waitForTimeout(500);
  assert.equal(await first.locator('textarea').inputValue(),'');
  answer='我有点担心';await record();await page.waitForFunction(()=>document.querySelector('textarea[name=why]').value==='我有点担心');
  await dialog.locator('#survey-forward').click();await ratings.waitFor();assert.equal(await ratings.locator('input').first().inputValue(),'1');
  assert.equal(await ratings.locator('input').last().inputValue(),'7');
  for(const lang of ['en','zh']){
   const payload=JSON.parse(require('node:child_process').execFileSync(process.env.HONGIK_TEST_PYTHON||'python',['-I','-B','-X','utf8','-c',
    'import sys;sys.path.insert(0,sys.argv[2]);import json,english_locale,chinese_locale,survey_store; loc=english_locale if sys.argv[1]=="en" else chinese_locale; print(json.dumps([loc.catalog(),survey_store.schema(True)]))',lang,__dirname],{cwd:__dirname,encoding:'utf8'}));
   await page.route('https://survey.test/api/language/'+lang,r=>r.fulfill({json:payload[0]}));
   await page.route('https://survey.test/api/survey',r=>r.fulfill({json:{session_id:session,required:true,recording:false,schema:payload[1],record:{answers:{situation:'원문 보존'}}}}));
   await page.goto('https://survey.test/?lang='+lang);
   await page.addScriptTag({url:'https://survey.test/language.js'});await page.evaluate(()=>HongikLocale.ready);
   await end(session);await dialog.waitFor();
   await page.waitForFunction(()=>!/[가-힣]/.test(document.querySelector('#post-survey-title').textContent));
   for(const label of await dialog.locator('legend').allTextContents())assert.doesNotMatch(label,/[가-힣]/);
   assert.equal(await dialog.locator('[name=situation]').inputValue(),'원문 보존');
   assert.equal(await dialog.locator('input[type=radio]').count(),42);
   assert.equal(await dialog.locator('textarea').count(),6);
  }
  console.log('PASS English and Simplified Chinese questionnaire, original participant text preserved');
  console.log('PASS synthetic microphone -> PCM -> transcript, late session isolation, typed/open vs seven-point controls');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
