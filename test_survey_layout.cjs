/* Layout checks use actual translated questionnaire text and passenger CSS. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {chromium}=require('node:module').createRequire(path.join(require('node:os').homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'))('playwright');
const python=process.env.HONGIK_TEST_PYTHON||'python';
const spec=JSON.parse(execFileSync(python,['-I','-B','-X','utf8','-c','import sys,json;sys.path.insert(0,sys.argv[1]);from questionnaire_spec import SURVEY;print(json.dumps(SURVEY))',__dirname],{encoding:'utf8'}));
async function main(){
 const browser=await chromium.launch({channel:'msedge',headless:true});let checked=0;
 fs.mkdirSync(path.join(__dirname,'validation/survey-layout'),{recursive:true});
 try{for(const lang of (process.env.HONGIK_TEST_LANGUAGE?[process.env.HONGIK_TEST_LANGUAGE]:['en','zh','ko']))for(const [width,height] of [[1920,1080],[1024,768],[768,1024],[390,844],[844,390]]){
  const locale=lang==='ko'?{strings:{}}:JSON.parse(execFileSync(python,['-I','-B','-X','utf8','-c','import sys,json;sys.path.insert(0,sys.argv[1]);from english_locale import catalog as en;from chinese_locale import catalog as zh;print(json.dumps(en() if sys.argv[2]=="en" else zh()))',__dirname,lang],{encoding:'utf8'}));
  const page=await browser.newPage({viewport:{width,height}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
  let scope='round',record=null;
  await page.route('https://layout.test/**',route=>{const u=new URL(route.request().url());
   if(u.pathname==='/')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/cockpit.css"><link rel="stylesheet" href="/research-events.css"><link rel="stylesheet" href="/vendor/ko-typeset.css"><script defer src="/vendor/ko-typeset.js"></script><link rel="stylesheet" href="/midterm_panel.css"><style>:root{--u:1px;--fu:1px;--px:1px;--hdr:64px}body{margin:0}</style><body class="passenger-mode docked"><script src="/language.js"></script><script src="/survey_ui.js"></script></body>'});
   if(['/midterm_panel.css','/language.js','/survey_ui.js'].includes(u.pathname))return route.fulfill({path:path.join(__dirname,u.pathname.slice(1))});
   if(['/cockpit.css','/research-events.css','/vendor/ko-typeset.css','/vendor/ko-typeset.js','/vendor/PretendardVariable.woff2'].includes(u.pathname))return route.fulfill({path:path.join(__dirname,'course_ui',u.pathname.slice(1))});
   if(u.pathname.startsWith('/api/language/'))return route.fulfill({json:locale});
   if(u.pathname==='/api/experiment/interview-question')return route.fulfill({json:{question:null}});
   if(u.pathname!=='/api/survey')return route.fulfill({status:404});
   const final=u.searchParams.get('scope')==='final';if(final&&scope!=='final')return route.fulfill({json:{required:false}});
   const body=route.request().postDataJSON();if(body)record={answers:body.answers,submitted_utc:body.submit?'done':null};
   return route.fulfill({json:{scope:final?'final':'round',session_id:final?'final':'round',required:true,recording:true,record,schema:final?spec.final:{...spec.on,questions:spec.on.questions.filter(q=>q.audience==='tablet')},condition:'AI_ON'}});
  });
  await page.goto('https://layout.test/?lang='+lang);await page.evaluate(()=>window.HongikLocale.ready);await page.evaluate(()=>document.fonts.ready);
  await page.evaluate(()=>window.CockpitUpdate({connected:true,session:{session_id:'round'},experiment:{index:2},nurec:{scenario:{completed:true}}}));
  async function questions(list){for(const q of list){const field=page.locator('fieldset[data-id="'+q.id+'"]');await field.waitFor();
    const bad=await field.evaluate(el=>{const out=[];for(const n of el.querySelectorAll('legend,label,.scale-ends>span')){
     const r=n.getBoundingClientRect();if(!r.width||!r.height)continue;
     if(el.classList.contains('survey-described-scale')&&n.tagName==='LABEL'&&r.width<el.clientWidth*.9)out.push('descriptive choice too narrow');
     if(n.scrollWidth>n.clientWidth+2)out.push(n.tagName+' horizontal overflow '+n.scrollWidth+'/'+n.clientWidth);
     const range=document.createRange();range.selectNodeContents(n);for(const t of range.getClientRects())if(t.width&&t.height&&(t.left<r.left-2||t.right>r.right+2||t.bottom>r.bottom+2||t.top<r.top-2))out.push(n.tagName+' text outside box');
    }return out});
    if(q.scale_labels)await page.screenshot({path:path.join(__dirname,'validation/survey-layout',lang+'-'+width+'x'+height+'.png')});
    assert.deepEqual(bad,[],lang+' '+width+'x'+height+' '+q.id);
    await field.locator('label').first().click();checked++;
   }
   const button=page.locator('#survey-submit');await button.waitFor();const r=await button.boundingBox();assert(r.x>=0&&r.y>=0&&r.x+r.width<=width+1&&r.y+r.height<=height+1,'submit stays on screen');await button.click();await page.locator('#survey-thanks').waitFor();
  }
  await questions(spec.on.questions.filter(q=>q.audience==='tablet'));scope='final';record=null;await questions(spec.final.questions);assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS '+checked+' translated questions, text/card bounds and submission at five viewport sizes');
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1});
