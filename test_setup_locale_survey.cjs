const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const req=require('node:module').createRequire(path.join(require('node:os').homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'));
const {chromium}=req('playwright');
(async()=>{
 const python=process.env.HONGIK_TEST_PYTHON||'python';
 const payload=JSON.parse(execFileSync(python,['-I','-B','-X','utf8','-c','import sys,json;sys.path.insert(0,sys.argv[1]);import english_locale,chinese_locale,survey_store;print(json.dumps(dict(en=english_locale.catalog(),zh=chinese_locale.catalog(),schema=survey_store.schema(True))))',__dirname],{encoding:'utf8'}));
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:720}});
  let navigations=0,chosen=null;
  await page.route('**/*',async route=>{
   const url=new URL(route.request().url()),p=url.pathname;
   if(url.port==='8776')return route.fulfill({status:503,json:{}});
   if(p==='/experiment'){navigations++;return route.fulfill({path:path.join(__dirname,'experiment.html')})}
   if(p.startsWith('/api/language/'))return route.fulfill({json:payload[p.split('/').pop()]});
   if(p==='/api/experiment/status')return route.fulfill({json:{phase:'live',ready:true,revision:'test',recording:false,elapsed_s:0}});
   if(p==='/api/stt/status')return route.fulfill({json:{state:'ready'}});
   if(p==='/api/participant/current')return route.fulfill({json:{participant:null}});
   if(p==='/api/select'){chosen=route.request().postDataJSON();return route.fulfill({json:{accepted:true}})}
   const map={'/language.js':'language.js','/experiment-setup.js':'experiment_setup.js','/connection-pairing.js':'connection_pairing.js'};
   const file=map[p]?path.join(__dirname,map[p]):path.join(__dirname,'course_ui',p);
   if(fs.existsSync(file)&&fs.statSync(file).isFile())return route.fulfill({path:file});
   return route.fulfill({status:204});
  });
  await page.goto('http://127.0.0.1:8774/experiment?lang=ko');
  await page.locator('#name').fill('원문 ID');await page.locator('#test').check();
  await page.locator('#order').selectOption({value:'1'});await page.locator('#voice-output').selectOption('tablet');
  for(const lang of ['en','zh','ko','zh']){
   await page.locator('#passenger-language').selectOption(lang);
   await page.waitForFunction(lang=>document.documentElement.lang===lang,lang);
   assert.equal((await page.locator('h1').textContent()).replace(/\s+/g,' '),{en:'Experiment setup',zh:'实验设置',ko:'실험 진행'}[lang]);
   assert.equal(await page.locator('#name').inputValue(),'원문 ID');
   assert(await page.locator('#test').isChecked());
   assert.equal(await page.locator('#order').inputValue(),'1');
   assert.equal(await page.locator('#voice-output').inputValue(),'tablet');
   if(lang!=='ko'){
    const residual=await page.evaluate(()=>{
     const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT),out=[];
     while(walker.nextNode()){const n=walker.currentNode;if(!n.parentElement.closest('script,style,[data-no-translate]')&&/[가-힣]/.test(n.data))out.push(n.data)}
     return out;
    });
    assert.deepEqual(residual,[]);
    assert.doesNotMatch(await page.locator('#rounds button').first().evaluate(n=>getComputedStyle(n,'::before').content),/[가-힣]/);
   }
  }
  assert.equal(navigations,1);
  const selected=page.waitForRequest(r=>new URL(r.url()).pathname==='/api/select');
  await page.locator('#rounds button').nth(2).click();
  chosen=(await selected).postDataJSON();
  await page.waitForFunction(()=>document.querySelector('#status').textContent.length>0);
  assert.equal(chosen.language,'zh');assert.equal(chosen.voice_output,'tablet');
  await page.close();
  for(const [lang,width,height] of [['en',1024,600],['zh',390,560],['ko',844,390]]){
   const page=await browser.newPage({viewport:{width,height}});let final=null;
   const record={session_id:'fixture',required:true,recording:false,profile:'night',condition:'AI_ON',schema:payload.schema,record:null};
   await page.route('https://survey.test/**',async route=>{
    const p=new URL(route.request().url()).pathname;
    if(p==='/')return route.fulfill({contentType:'text/html; charset=utf-8',body:'<meta name="viewport" content="width=device-width,initial-scale=1"><body class="passenger-mode"><script src="/language.js"></script><script src="/survey_ui.js"></script></body>'});
    if(p.startsWith('/api/language/'))return route.fulfill({json:payload[p.split('/').pop()]});
    if(p==='/api/survey'){
     if(route.request().method()==='POST'){const body=route.request().postDataJSON();if(body.submit)final=body;return route.fulfill({json:{...record,record:{answers:body.answers,submitted_utc:body.submit?'2026-12-07':null}}})}
     return route.fulfill({json:record});
    }
    if(p.endsWith('.js'))return route.fulfill({path:path.join(__dirname,p.slice(1))});
    return route.fulfill({status:204});
   });
   await page.goto('https://survey.test/?lang='+lang);
   await page.evaluate(()=>HongikLocale.ready);
   await page.evaluate(()=>CockpitUpdate({connected:true,session:{session_id:'fixture'},nurec:{scenario:{completed:true}}}));
   const dialog=page.locator('#post-drive-survey');await dialog.waitFor();
   for(let i=0;i<payload.schema.questions.length;i++){
    const visible=dialog.locator('fieldset:visible');
    if(await visible.locator('input[type=radio]').count())await visible.locator('input[type=radio]').first().check();
    else await visible.locator('textarea').fill('Original answer');
    if(i+1<payload.schema.questions.length)await page.locator('#survey-forward').click();
   }
   const submit=page.locator('#survey-submit'),box=await submit.boundingBox();
   assert(box&&box.y>=0&&box.y+box.height<=height);
   assert(await submit.evaluate(n=>{const r=n.getBoundingClientRect();return n.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))}));
   await page.screenshot({path:path.join(require('node:os').tmpdir(),'hji-survey-'+lang+'.png')});
   await submit.click();
   await page.locator('#survey-next').waitFor();
   assert(final?.submit);assert.equal(final.session_id,'fixture');
   assert.equal(Object.keys(final.answers).length,payload.schema.questions.length);
   await page.close();
  }
  console.log('PASS immediate EN/ZH/KO setup switching without losing inputs; correct selected language');
  console.log('PASS final survey submit visible and clickable on laptop, portrait and landscape screens');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
