/* Exercise the new questionnaire lifecycle without starting CARLA. */
const assert = require('node:assert/strict');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {chromium} = require('node:module').createRequire(path.join(require('node:os').homedir(),
  '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'))('playwright');

async function main() {
  const python = process.env.HONGIK_TEST_PYTHON || 'python';
  const spec = JSON.parse(execFileSync(python, ['-I', '-B', '-X', 'utf8', '-c',
    'import sys;sys.path.insert(0,sys.argv[1]);from questionnaire_spec import SURVEY; import json; print(json.dumps(SURVEY))',__dirname], {cwd: __dirname, encoding: 'utf8'}));
  const browser = await chromium.launch({channel: 'msedge', headless: true});
  try {
    const page = await browser.newPage({viewport: {width: 2560, height: 1600}});
    const errors = [];
    let session = 'round-1', display = null, final = false;
    const records = {};
    page.on('pageerror', error => errors.push(error.message));
    await page.route('https://questionnaire.test/**', route => {
      const url = new URL(route.request().url());
      if (url.pathname === '/') return route.fulfill({contentType: 'text/html; charset=utf-8', body:
        '<body class="passenger-mode"><script src="/touch_hangul.js"></script><script src="/touch_pinyin.js"></script><script src="/touch_keyboard.js"></script><script src="/survey_ui.js"></script></body>'});
      if (['/touch_hangul.js','/touch_pinyin.js','/touch_keyboard.js'].includes(url.pathname)) return route.fulfill({path:path.join(__dirname,url.pathname.slice(1))});
      if (url.pathname === '/survey_ui.js') return route.fulfill({path: path.join(__dirname, 'survey_ui.js')});
      if (url.pathname === '/api/experiment/interview-question') return route.fulfill({json: {question: display}});
      if (url.pathname !== '/api/survey') return route.fulfill({status: 404});
      const closing = url.searchParams.get('scope') === 'final';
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
        await question.locator('input').first().check();
      }
      await dialog.locator('#survey-submit').click();
      await page.locator('#survey-thanks').waitFor();
      assert.equal(await dialog.locator('#survey-next').isVisible(), false);
      assert.equal(await dialog.evaluate(element => getComputedStyle(element).backgroundColor), 'rgb(255, 255, 255)');
    }
    await page.goto('https://questionnaire.test/');
    await update();
    const roundIds = spec.on.questions.filter(q => q.audience === 'tablet').map(q => q.id);
    await page.locator('#post-drive-survey').waitFor();
    assert.equal(await page.locator('[name=O4b]').count(), 7);
    await answer(roundIds);
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#survey-thanks').isVisible(), true);
    display = {id: 'shown', label: '그 대응을 고르신 이유가 무엇인가요?'};
    await page.locator('#survey-verbal').waitFor();
    assert.equal(await page.locator('#survey-verbal-title').textContent(), display.label);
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
    assert.deepEqual(errors, []);
    console.log('PASS O4b seven points, waiting screen, oral prompt, next round and F1-F9');
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
