const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const req = require('node:module').createRequire(path.join(require('node:os').homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/package.json'));
const {chromium} = req('playwright');
(async () => {
    const root = __dirname;
    const panel = fs.readFileSync(path.join(root, 'midterm_panel.js'), 'utf8');
    const ready = panel.match(/ready\.innerHTML=\x60([\s\S]*?)\x60;/)[1];
    const python = process.env.HONGIK_TEST_PYTHON || 'python';
    const browser = await chromium.launch({channel: 'msedge', headless: true});
    try {
        for (const lang of ['en', 'zh']) {
            const pack = JSON.parse(execFileSync(python, ['-I', '-B', '-X', 'utf8', '-c',
                'import sys,json;sys.path.insert(0,sys.argv[1]);import english_locale,chinese_locale;print(json.dumps((english_locale if sys.argv[2]=="en" else chinese_locale).catalog()))', root, lang], {encoding:'utf8'}));
            const page = await browser.newPage();
            const errors = [];
            page.on('pageerror', error => errors.push(error.message));
            await page.route('https://passenger.test/**', route => {
                const pathname = new URL(route.request().url()).pathname;
                if (pathname === '/') return route.fulfill({contentType:'text/html; charset=utf-8',
                    body:'<main><section id="ready">'+ready+'</section><div id="status"></div></main><script src="/language.js"></script>'});
                if (pathname === '/language.js') return route.fulfill({path:path.join(root,'language.js')});
                if (pathname === '/api/language/'+lang) return route.fulfill({json:pack});
                return route.fulfill({status:404});
            });
            await page.goto('https://passenger.test/?lang='+lang);
            await page.evaluate(() => HongikLocale.ready);
            await page.waitForFunction(() => !/[가-힣]/.test(document.querySelector('#ready').textContent));
            assert.equal(await page.locator('.belt').textContent(),lang === 'en' ? 'My seat belt is fastened' : '我已系好安全带');
            for (const text of ['약 3분','남은 시간 약 3분','12:30 도착','추월 시도 중 · 안전한 틈 확인 중','요청 실행, 주변 반응 확인 중 20초']) {
                await page.locator('#status').evaluate((node,value) => {node.textContent=value;}, text);
                await page.waitForFunction(() => !/[가-힣]/.test(document.querySelector('#status').textContent));
            }
            assert.deepEqual(errors, []);
            await page.close();
        }
        console.log('PASS real departure markup and dynamic arrival/request status in English and Chinese');
    } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode=1; });
