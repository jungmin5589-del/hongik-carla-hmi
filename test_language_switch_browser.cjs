/* language.js with ko-typeset: switching KO, EN, ZH, KO, EN, ZH in place keeps every line in the chosen
 * language. Covers a plain line (ko-typeset glues English with no-break spaces) and a two-line subtitle
 * (.ko-subtitle, rebuilt by ko-typeset from the translated text). Real catalogs, synthetic page, no CARLA. */
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const req=require('node:module').createRequire(path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'));
const {chromium}=req('playwright');
const python=process.env.HONGIK_TEST_PYTHON||'python';
const packs=JSON.parse(execFileSync(python,['-I','-B','-X','utf8','-c',
 'import sys,json;sys.path.insert(0,sys.argv[1]);from english_locale import catalog as en;from chinese_locale import catalog as zh;print(json.dumps(dict(en=en(),zh=zh())))',__dirname],{encoding:'utf8'}));
const LINE='실험 진행',SUBTITLE='가능한 액션을 여기에서 고를 수 있어요';
for(const lang of ['en','zh'])for(const ko of [LINE,SUBTITLE])assert.ok(packs[lang].strings[ko],lang+' catalog lacks '+ko);
const expected=(lang,ko)=>lang==='ko'?ko:packs[lang].strings[ko];
const norm=s=>s.replace(/\s+/g,' ').trim();
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{
 const page=await browser.newPage({viewport:{width:900,height:700}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.route('https://switch.test/**',route=>{const p=new URL(route.request().url()).pathname;
  if(p==='/page')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><body style="font:20px sans-serif">'+
   '<h1 id="line">'+LINE+'</h1><p id="subtitle" class="ko-subtitle" style="width:260px">'+SUBTITLE+'</p>'+
   '<script src="/vendor/ko-typeset.js"></script><script src="/language.js"></script></body>'});
  if(p.startsWith('/api/language/'))return route.fulfill({json:packs[p.split('/').pop()]});
  if(p==='/language.js')return route.fulfill({path:path.join(__dirname,'language.js')});
  if(p.startsWith('/vendor/'))return route.fulfill({path:path.join(__dirname,'course_ui',p)});
  return route.fulfill({status:204});
 });
 // Start in Korean (the subtitle is already split into Korean lines) and in English (split from the translation).
 for(const [start,order] of [['ko',['en','zh','ko','en','zh']],['en',['zh','ko','en']]]){
 await page.goto('https://switch.test/page?lang='+start);await page.evaluate(()=>window.HongikLocale.ready);await page.waitForTimeout(300);
 for(const lang of order){
  await page.evaluate(lang=>window.HongikLocale.setLanguage(lang),lang);
  await page.waitForFunction(lang=>document.documentElement.lang===lang,lang);await page.waitForTimeout(300);
  const shown=await page.evaluate(()=>({line:document.getElementById('line').textContent,subtitle:document.getElementById('subtitle').textContent,
   lines:document.querySelectorAll('#subtitle br').length+1}));
  assert.equal(norm(shown.line),norm(expected(lang,LINE)),start+'>'+lang+' line');
  assert.equal(norm(shown.subtitle).replace(/(?<=[\u4e00-\u9fff，。]) (?=[\u4e00-\u9fff])/g,''),norm(expected(lang,SUBTITLE)),start+'>'+lang+' subtitle');
 }
 }
 assert.deepEqual(errors,[]);console.log('PASS KO/EN/ZH in-place switching keeps plain and subtitle lines in the chosen language');
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
