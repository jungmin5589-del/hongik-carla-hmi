/* Exercise the new questionnaire lifecycle without starting CARLA. */
const assert = require('node:assert/strict');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const fs = require('node:fs');
const {chromium} = require('node:module').createRequire(path.join(require('node:os').homedir(),
  '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'))('playwright');

async function main() {
  const python = process.env.HONGIK_TEST_PYTHON || 'python';
  const language=process.env.HONGIK_TEST_LANGUAGE||'ko';
  const locale=language==='ko'?{strings:{}}:JSON.parse(execFileSync(python,['-I','-B','-X','utf8','-c','import sys,json;sys.path.insert(0,sys.argv[1]);from english_locale import catalog as en;from chinese_locale import catalog as zh;print(json.dumps(en() if sys.argv[2]=="en" else zh()))',__dirname,language],{encoding:'utf8'}));
  const spec = JSON.parse(execFileSync(python, ['-I', '-B', '-X', 'utf8', '-c',
    'import sys;sys.path.insert(0,sys.argv[1]);from questionnaire_spec import SURVEY; import json; print(json.dumps(SURVEY))',__dirname], {cwd: __dirname, encoding: 'utf8'}));
  const browser = await chromium.launch({channel: 'msedge', headless: true});
  try {
    const page = await browser.newPage({viewport: {width: 2560, height: 1600}});
    const errors = [];
    let session = 'round-1', display = null, final = false, backlog = true;
    const records = {};
    page.on('pageerror', error => errors.push(error.message));
    await page.route('https://questionnaire.test/**', route => {
      const url = new URL(route.request().url());
      if (url.pathname === '/') return route.fulfill({contentType: 'text/html; charset=utf-8', body:
        '<link rel="stylesheet" href="/midterm_panel.css"><style>:root{--u:1px;--fu:1px;--px:1px;--hdr:64px}body{margin:0}</style><body class="passenger-mode docked"><script src="/touch_hangul.js"></script><script src="/touch_pinyin.js"></script><script src="/touch_keyboard.js"></script><script src="/language.js"></script><script src="/survey_ui.js"></script></body>'});
      if (['/touch_hangul.js','/touch_pinyin.js','/touch_keyboard.js'].includes(url.pathname)) return route.fulfill({path:path.join(__dirname,url.pathname.slice(1))});
      if (url.pathname === '/midterm_panel.css') return route.fulfill({path:path.join(__dirname,'midterm_panel.css')});
      if(url.pathname.startsWith('/api/language/'))return route.fulfill({json:locale});
      if(url.pathname==='/language.js')return route.fulfill({path:path.join(__dirname,'language.js')});
      if (url.pathname === '/survey_ui.js') return route.fulfill({path: path.join(__dirname, 'survey_ui.js')});
      if (url.pathname === '/api/experiment/interview-question') return route.fulfill({json: {question: display}});
      if (url.pathname !== '/api/survey') return route.fulfill({status: 404});
      const closing = url.searchParams.get('scope') === 'final';
      if(!closing&&backlog)return route.fulfill({json:{required:true,session_id:session,pending:true,pending_records:30000}});
      if (closing && !final) return route.fulfill({json: {required: false}});
      const id = closing ? 'final-session' : session;
      if(closing)assert(spec.final.questions.every(q=>q.kind==='seven'));
      const schema = closing ? spec.final : {...spec.on, questions: spec.on.questions.filter(q => q.audience === 'tablet')};
      const body = route.request().postDataJSON();
      if (body) {
        assert.equal(body.session_id, id);
        records[id] = {answers: body.answers, submitted_utc: body.submit ? 'done' : null};
      }
      return route.fulfill({json: {scope: closing ? 'final' : 'round', session_id: id,
        required: true, schema, recording: true, record: records[id] || null, condition: 'AI_ON'}});
    });
    const update = () => page.evaluate(session => window.CockpitUpdate({connected: true,
      session: {session_id: session}, experiment: {index: 2}, nurec: {scenario: {completed: true}}}), session);
    async function answer(expected) {
      const dialog = page.locator('#post-drive-survey');
      await dialog.waitFor();
      for (const id of expected) {
        const question = dialog.locator('fieldset[data-id="' + id + '"]');
        await question.waitFor();
        await question.locator('label').first().click();
      }
      if(language!=='ko'){
        const untranslated=await dialog.evaluate(el=>{const w=document.createTreeWalker(el,NodeFilter.SHOW_TEXT),out=[];while(w.nextNode()){const n=w.currentNode;if(!/[가-힣]/.test(n.data)||n.parentElement.closest('script,style,textarea,[data-no-translate]'))continue;const r=document.createRange();r.selectNode(n);if([...r.getClientRects()].some(x=>x.width&&x.height))out.push(n.data.trim())}return out});
        assert.deepEqual(untranslated,[],language+' survey');
      }
      await dialog.locator('#survey-submit').click();
      await page.locator('#survey-thanks').waitFor();
      assert.equal(await dialog.locator('#survey-next').isVisible(), false);
      assert.equal(await dialog.locator('#survey-form').isVisible(),false,'submitted form must disappear');
      assert.equal(await dialog.locator('#survey-submit').isVisible(),false);
      const bounds=await page.locator('#survey-thanks').boundingBox();
      assert(bounds.y>=64&&bounds.y+bounds.height<=1600,'completion text stays on screen');
      assert.equal(await dialog.evaluate(element => getComputedStyle(element).backgroundColor), 'rgb(255, 255, 255)');
    }
    await page.goto('https://questionnaire.test/?lang='+language);await page.evaluate(()=>window.HongikLocale.ready);
    await update();
    await page.waitForFunction(()=>document.getElementById('survey-save').textContent.length>10);
    assert.equal(await page.locator('#post-drive-survey').isVisible(),true);
    assert.equal(await page.locator('#survey-submit').isVisible(),false);
    backlog=false;await update();
    const roundIds = spec.on.questions.filter(q => q.audience === 'tablet').map(q => q.id);
    await page.locator('#post-drive-survey').waitFor();
    await page.locator('[name=O8_expectation]').first().waitFor({state:'attached'});
    assert.equal(await page.locator('[name=O8_expectation]').count(),7);
    await answer(roundIds);
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#survey-thanks').isVisible(), true);
    display = {id: 'shown', label: '그 대응을 고르신 이유가 무엇인가요?'};
    await page.locator('#survey-verbal').waitFor();
    assert.equal(await page.locator('#survey-verbal-title').textContent(), locale.strings[display.label]||display.label);
    const parent=spec.off.questions.find(q=>q.id==='X3a');
    const followups=spec.off.questions.filter(q=>q.display_parent===parent.id).map(q=>({id:q.id,label:q.label}));
    display={id:'grouped',label:parent.label,followups};
    await page.locator('#survey-verbal-followups').waitFor();
    assert.deepEqual(await page.locator('#survey-verbal-followups li').allTextContents(),followups.map(q=>locale.strings[q.label]||q.label));
    assert.equal(await page.locator('#survey-verbal-title').textContent(),locale.strings[parent.label]||parent.label);
    fs.mkdirSync(path.join(__dirname,'validation/interview-followups'),{recursive:true});
    for(const [width,height] of [[1024,768],[768,1024],[390,844],[844,390]]){
      await page.setViewportSize({width,height});
      const panel=page.locator('#survey-verbal');
      await panel.evaluate(el=>el.scrollTop=0);
      assert.equal(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth+2),true,'no horizontal overflow');
      await page.screenshot({path:path.join(__dirname,'validation/interview-followups',language+'-'+width+'x'+height+'.png')});
      const last=page.locator('#survey-verbal-followups li').last();await last.scrollIntoViewIfNeeded();
      const bounds=await last.boundingBox();assert(bounds.y>=0&&bounds.y+bounds.height<=height+1,'last follow-up remains reachable');
    }
    await page.setViewportSize({width:2560,height:1600});
    display = null;
    await page.locator('#survey-thanks').waitFor();
    session = 'round-2';
    await update();
    await answer(roundIds);
    final = true;
    await page.locator('[name=F1]').first().waitFor();
    assert.equal(await page.locator('#post-drive-survey textarea').count(),0);
    assert.equal(await page.locator('#post-drive-survey .touch-keyboard-open').count(),0);
    assert.equal(await page.locator('#touch-keyboard').isVisible(),false);
    await answer(spec.final.questions.map(q => q.id));
    assert.equal(await page.locator('#touch-keyboard').isVisible(),false);
    assert.equal(Object.keys(records['final-session'].answers).length, 9);
    assert.equal(await page.locator('#survey-thanks-message').textContent(),locale.strings['마지막 설문 제출이 완료되었습니다. 감사합니다.']||'마지막 설문 제출이 완료되었습니다. 감사합니다.');
    fs.mkdirSync(path.join(__dirname,'validation/survey-completion'),{recursive:true});
    await page.screenshot({path:path.join(__dirname,'validation/survey-completion/final.png')});
    await page.reload();await update();await page.locator('#survey-thanks').waitFor();
    assert.equal(await page.locator('#survey-form').isVisible(),false,'saved survey restores completion without resubmission');
    assert.deepEqual(errors, []);
    console.log('PASS backlog recovery, expectation seven labels, waiting screen, oral prompt, next round and F1-F9');
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
