/* ko-typeset rules (course_ui/vendor/ko-typeset.js), ported from the passenger design repo.
 * Runs with plain node: node test_ko_typeset.cjs. The HMI copy below comes from passenger_translations.py ROWS. */
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');

// The browser UMD file is read as is (no build step).
const mod={exports:{}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'course_ui','vendor','ko-typeset.js'),'utf8'),{module:mod,Intl});
const K=mod.exports;
// Arrays made inside vm have another prototype, so copy them before deepEqual.
const plain=v=>JSON.parse(JSON.stringify(v));

const NB = / /g;
const G = (s, o) => K.glue(s, {orphan: false, ...o}).replace(NB, '⍽').replace(/ /g, '‿');

test('한국어: 붙여야 하는 자리', () => {
  const cases = {
    '할 수 있을 것 같아': '할⍽수⍽있을⍽것⍽같아',
    '해결할 수 있을 것 같아': '해결할⍽수⍽있을⍽것 같아', // 12자 상한
    '하고 있다': '하고⍽있다',
    '만나 본 적이 없다': '만나⍽본⍽적이⍽없다',
    '꼭 와 달라고 했다': '꼭⍽와⍽달라고 했다',
    '가야 해': '가야⍽해',
    '살아 왔다': '살아⍽왔다',
    '사과 3 개': '사과 3⍽개',
    '일곱 시까지': '일곱⍽시까지',
    '3.5 kg': '3.5⍽kg',
    '11월 25일': '11월⍽25일',
    '오후 3시 30분': '오후⍽3시⍽30분',
    '그 사람': '그⍽사람',
    '김 씨는': '김⍽씨는',
    '김 대표가': '김⍽대표가',
    '돌아올 거야"라고': '돌아올⍽거야"라고',
  };
  for (const [a, b] of Object.entries(cases)) assert.equal(G(a), b, a);
});

test('한국어: 붙이면 안 되는 자리 (오탐)', () => {
  for (const s of ['친구와 가방을', '우리 주변을', '그리고 [대괄호]', '나는 학교에', '좋아요, 그래서', '했다. 그런데']) {
    assert.equal(G(s), s, s);
  }
});

test('자막 규칙에서 더한 것: 의존명사 양, 턱, 밖에 / 보조용언 내다, 대다', () => {
  assert.equal(G('할 수밖에 없다'), '할⍽수밖에⍽없다');
  assert.equal(G('그럴 턱이 없다'), '그럴⍽턱이⍽없다');
  assert.equal(G('모르는 양 했다'), '모르는⍽양 했다');
  assert.equal(G('끝까지 이겨 냈다'), '끝까지 이겨⍽냈다');
  assert.equal(G('하루 종일 떠들어 댔다'), '하루 종일 떠들어⍽댔다');
  assert.equal(G('그리고 내일'), '그리고 내일'); // 내일은 보조용언이 아니다
});

test('자막 규칙에서 더한 것: 끊기 좋은 자리', () => {
  assert.ok(K.breakCost('그랬는데요', '다음', 'ko') < 0, '는데요');
  assert.ok(K.breakCost('그래서，', '다음', 'ko') <= -40, '전각 쉼표');
  // 작은따옴표 안에서는 끊지 않는다
  const r = K.wrap('화면 아래 ‘홍익이 요청 버튼’을 눌러 원하는 주행을 말해 주세요', {width: 16, maxLines: 2, balance: true});
  assert.ok(!/‘[^’]*$/.test(r.lines[0]), r.lines.join(' | '));
  // 영어 아포스트로피는 따옴표로 세지 않는다
  const e = K.wrap('Please don’t worry, ‘Hongik’ keeps a safe gap from the truck', {width: 18, maxLines: 2, balance: true, measure: 'em'});
  assert.equal(e.lines[0].replace(NB, ' '), 'Please don’t worry, ‘Hongik’');
  // 홀로 쓴 구분 기호는 줄 머리에 오지 않는다
  const d = K.wrap('기본 1280×720 · 목표 30fps · 물리 차량 / 비동기 주행', {width: 16, maxLines: 2, balance: true, measure: 'em'});
  assert.ok(!/^[·/]/.test(d.lines[1]), d.lines.join(' | '));
  assert.equal(K.wrap('주행 중단 · 다시 준비해 주세요', {width: 12, maxLines: 2, balance: true, measure: 'em'}).lines[0], '주행 중단 ·');
});

test('덩어리 길이 상한', () => {
  const out = G('이 이 이 이 이 이 이 이 이 이 이 이');
  assert.ok(out.split(' ').every(c => c.length <= 12), out);
});

test('URL, 여러 공백은 그대로', () => {
  assert.equal(G('https://example.com/a b'), 'https://example.com/a b');
  assert.equal(G('앞   뒤'), '앞   뒤');
});

test('라틴, 키릴 문자 규칙', () => {
  assert.equal(G('Dr. Kim paid € 20 for 10 kg', {lang: 'en'}), 'Dr.⍽Kim paid €⍽20 for 10⍽kg');
  assert.equal(G('Tu viens ? « Oui »', {lang: 'fr'}), 'Tu viens‿? «⍽Oui‿»');
  assert.equal(G('Šel k doktorovi a s ním', {lang: 'cs'}), 'Šel k⍽doktorovi a⍽s⍽ním');
  assert.equal(G('Я пошёл в магазин'), 'Я⍽пошёл в⍽магазин');
});

test('언어 판별', () => {
  assert.equal(K.detectLang('안녕 hello'), 'ko');
  assert.equal(K.detectLang('こんにちは'), 'ja');
  assert.equal(K.detectLang('东京', 'ja'), 'ja');
  assert.equal(K.detectLang('我们'), 'zh');
  assert.equal(K.detectLang('Bonjour', 'fr-FR'), 'fr-fr');
  assert.equal(K.detectLang('Speed 32 km/h', 'ko'), 'en'); // 페이지 lang이 아직 ko여도 영어 문장은 영어 규칙
});

test('일본어, 중국어 구 묶기', () => {
  assert.deepEqual(plain(K.units('私は東京に行きたいです。').items.map(x => x.text)), ['私は', '東京に', '行きたいです。']);
  assert.deepEqual(plain(K.units('我们去北京的博物馆参观了。').items.map(x => x.text)), ['我们', '去', '北京的', '博物馆', '参观了。']);
  assert.equal(K.glue('前方车辆拥堵，正在缓慢行驶'), '前方车辆拥堵，正在缓慢行驶'); // 중국어 글자는 건드리지 않는다
});

test('붙일 자리를 끊어야만 2줄에 들어가면 forced로 알린다 (DOM은 CSS에 맡김)', () => {
  const s = '할 수 있었다면 차에게 뭐라고 했을 것 같나요? (참가자 말 그대로 적기)';
  assert.equal(K.wrap(s, {width: 16, maxLines: 2, balance: true, measure: 'em'}).forced, true);
  assert.equal(K.wrap(s, {width: 22, maxLines: 2, balance: true, measure: 'em'}).forced, false);
});

test('자막 2줄 균형', () => {
  assert.deepEqual(plain(K.wrap('나는 그 사실을 전혀 알 수 없었어요', {width: 16, maxLines: 2, balance: true}).lines.map(l => l.replace(NB, ' '))),
    ['나는 그 사실을 전혀', '알 수 없었어요']);
  const r = K.wrap('솔직히 말하면 처음부터 이 프로젝트는 무리라고 생각했지만 끝까지 해보고 싶었어', {width: 16, maxLines: 2, balance: true});
  assert.equal(r.overflow, true);
});

test('줄 폭을 넘지 않는다 (한 낱말이 폭보다 긴 경우 제외)', () => {
  const text = '이번 프로젝트에서는 새로운 방법을 찾아보기로 했습니다. 처음에는 혼자서 해결할 수 있을 것 같았지만 쉽지 않았다.';
  for (const width of [16, 20, 30, 50]) {
    const r = K.wrap(text, {width, measure: 'cols'});
    assert.equal(r.overflow, false, `width ${width}`);
    assert.ok(!r.lines.some(l => /할$/.test(l)), r.lines.join(' | ')); // '할 / 수'는 끊지 않는다
    assert.equal(r.lines.join(' ').replace(NB, ' '), text);
  }
});

test('예전 API(bestBreak, glueOrphan(text, opts))도 그대로 동작', () => {
  const words = '나는 그 사실을 전혀 알 수 없었어요'.split(' ');
  assert.equal(K.bestBreak(words, words.map(w => w.length), 1, 16, 1), 3);
  assert.equal(K.glueOrphan('밥을 먹었다 정말', {orphanMax: 4, maxChunk: 12}), '밥을 먹었다 정말');
  assert.equal(typeof K.refresh, 'function');
  assert.equal(typeof K.init, 'function');
});

// ---------- HMI copy (passenger_translations.py ROWS: Korean|English|Chinese) ----------
const rows=fs.readFileSync(path.join(__dirname,'passenger_translations.py'),'utf8').split(/\r?\n/)
  .map(line=>line.replace(/^ROWS \+?= (?:'\n' \+ )?'''/,'').replace(/'''$/,'').split('|'))
  .filter(parts=>parts.length===3&&/[가-힣]/.test(parts[0]));
const ko=rows.map(r=>r[0]).filter(s=>/\s/.test(s.trim()));
const en=rows.map(r=>r[1]).filter(s=>/\s/.test(s.trim())&&!/[가-힣]/.test(s));
const zh=rows.map(r=>r[2]).filter(s=>s.length>6&&!/[가-힣]/.test(s));

const LEAD_BAD = /^[,.;:!?，。、；：！？)\]」』》”’]/;

function checkWrap(text, width, label) {
  const r = K.wrap(text, {width, maxLines: 2, balance: true, measure: 'em'});
  const cjk = r.lang === 'zh' || r.lang === 'ja';
  // 줄을 다시 이으면 원문과 같다: 빠진 글자나 공백이 없다
  const norm = t => (cjk ? t.replace(/\s+/g, '') : t.replace(/\s+/g, ' ').trim());
  assert.equal(norm(r.lines.join(' ')), norm(text), `${label}: 다시 이은 글이 다름`);
  for (let i = 1; i < r.lines.length; i++) {
    assert.ok(!LEAD_BAD.test(r.lines[i]), `${label}: 줄 머리 문장부호 "${r.lines[i]}"`);
    if (!r.overflow && !r.forced && !cjk) {
      const a = r.lines[i - 1].split(/[  ]/).pop(), b = r.lines[i].split(/[  ]/)[0];
      assert.ok(K.mustGlue(a, b, r.lang) < 3, `${label}: 반드시 붙일 자리에서 끊음 "${a} | ${b}"`);
    }
  }
  return r;
}

test('HMI 한국어 문구: 붙이기 후 글자가 그대로', () => {
  assert.ok(ko.length > 100, `문구 ${ko.length}개`);
  for (const s of ko) {
    const g = K.glue(s);
    assert.equal(g.replace(NB, ' '), s, s);
    assert.ok(g.split(/ +/).every(c => c.length <= 12 || !c.includes(' ') || c.split(' ').some(p => p.length > 12)), `덩어리 상한: ${g}`);
  }
});

test('HMI 한국어 문구: 2줄 나누기 (카드 폭 12~22em)', () => {
  for (const s of ko) for (const w of [12, 16, 22]) checkWrap(s, w, s);
});

test('HMI 영어 문구: 공백 유지, 줄 머리 문장부호 없음', () => {
  assert.ok(en.length > 100);
  for (const s of en) {
    assert.equal(K.glue(s, {lang: 'en'}).replace(NB, ' ').replace(/ /g, ' '), s, s);
    assert.ok(!/[가-힣]/.test(K.glue(s, {lang: 'en'})));
    for (const w of [14, 20, 28]) checkWrap(s, w, s);
  }
});

test('HMI 중국어 문구: 글자는 그대로, 쉼표가 줄 머리에 오지 않음', () => {
  assert.ok(zh.length > 100);
  for (const s of zh) {
    assert.equal(K.glue(s, {lang: 'zh'}), s);
    for (const w of [8, 12, 18]) checkWrap(s, w, s);
  }
});
