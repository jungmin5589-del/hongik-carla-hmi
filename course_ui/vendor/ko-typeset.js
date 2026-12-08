/*! ko-typeset.js — 한국어를 중심으로 한 다국어 줄바꿈 보정 (의존성 없음, 한 파일)
 *
 * seothevault src/lib/ko-typeset(core.js, dom.js, lang/*.js, 2026-12)를 빌드 없이 쓰도록 한 파일로 묶고,
 * 자막 줄바꿈 규칙(ko-subtitle-linebreak, 12-06)에서 빠져 있던 규칙을 더했다.
 *
 * 1) 붙어 다녀야 하는 낱말 사이 공백을 줄바꿈 없는 공백(U+00A0)으로 바꾼다.
 *    한국어: 할 수 / 하고 있다 / 3 개 / 그 사람 / 김 씨 / 11월 25일 / 이겨 냈다
 *    영어 등: 10 kg / Dr. Kim / € 20
 * 2) 문단 마지막 줄에 짧은 낱말 하나만 남지 않게 한다.
 * 3) .ko-subtitle, [data-ko="subtitle"]: 실제 글자 폭을 재서 2줄로 균형 있게 나누고 <br>을 넣는다.
 *    .ko-balance, [data-ko="balance"]: 같은 방식으로 줄 수 제한 없이 나눈다.
 *    중국어, 일본어는 Intl.Segmenter로 구(句)를 나눠 구 사이에서만 줄을 바꾼다.
 * 4) 나중에 추가되는 텍스트도 자동 처리(MutationObserver), 폰트 로딩, 크기 변화 때 다시 계산.
 * 5) 복사할 때 U+00A0을 일반 공백으로 되돌린다.
 *
 * 사용: <script src="ko-typeset.js" defer></script>
 * 설정: 스크립트보다 먼저 window.KoTypeConfig = { auto: false, ... } 를 두면 자동 실행을 끄거나 옵션을 바꾼다.
 * 제외: data-ko="off" 를 붙인 요소와 그 안쪽.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.KoType = factory();
})(typeof globalThis !== 'undefined' ? globalThis : typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var NBSP = '\u00A0';

  // ================= 한국어 규칙 =================
  var HANGUL = /[가-힣]/;

  /** 한글 음절의 받침 인덱스 (0 = 받침 없음, -1 = 한글 아님) */
  function jong(ch) {
    var c = ch ? ch.charCodeAt(0) : 0;
    return c >= 0xac00 && c <= 0xd7a3 ? (c - 0xac00) % 28 : -1;
  }
  function lastCh(w) { return w.charAt(w.length - 1); }

  /** 관형형으로 끝나는가: 받침 ㄴ(4), ㄹ(8) 또는 '던' */
  function isAdnominal(w) {
    if (!w) return false;
    var ch = lastCh(w);
    return ch === '던' || jong(ch) === 4 || jong(ch) === 8;
  }

  // 관형형 뒤 의존명사 (+조사, +하다 활용). 양, 턱, 밖에 등은 자막 규칙에서 더함
  var DEP_RE = new RegExp(
    '^(?:수|것|거|건|걸|게|줄|적|때|때문|뿐|만큼|리|듯|채|지|바|터|턱|법|척|체|양|셈|김|대로|데|만|뻔|즈음|무렵)' +
    '(?:이|가|은|는|을|를|도|만|에|에게|에서|으로|로|과|와|야|이야|예요|이에요|요|죠|이죠|지|다|이다|입니다|이라|라|란|인데|일|이고|처럼|까지|부터' +
    '|밖에|조차|마저|이나|라도|이라도|마다|보다|니까|이니까|라서|이라서|라면|이라면|인지|일지|일까|이지만|였어|였어요|이었어|이었어요|거든|잖아' +
    '|하다|해|해요|했다|했어|했어요|한|할|하는|합니다|했습니다|하게|하지|이었다|였다)?$'
  );

  // 보조용언: 어간 뒤에 어미 글자만 오는 형태로 제한해 '주변', '가방', '대괄호' 같은 명사를 거른다.
  // 으, 시, 신, 셔, 음, 해, 했, 함, 나, 냐는 예전 판이 붙이던 '않으면', '않으신', '싶으셨나요', '못해', '못했음'을 놓치지 않으려고 더함
  var ENDING = '[다고면서니며지게는은을았었어요세셨습니까라야자네든도죠만려운울던겠으시신셔음해했함나냐]*';
  var AUX_STEM = '(?:있|없|않|못|싶|보|봐|봤|본|볼|봅|주|줘|줬|준|줄|줍|달라|달래|버리|버려|버렸|버린|버릴|놓|놔|놨|둬|뒀|두|드리|드려|드렸|드린|드릴|계|말|말았|되|돼|됐|된|될)';
  var AUX_RE = new RegExp('^' + AUX_STEM + ENDING + '$');
  var AUX_PREV = /(?:고|지|어|아|여|워|와|게|해|돼|져|쳐|줘|봐|려|야)$/;
  // 받침 없는 축약형(만나, 가, 써) 뒤에는 보다, 주다, 버리다, 놓다 계열만
  var AUX_STRICT_RE = new RegExp('^(?:보|봐|봤|본|볼|주|줘|줬|준|달라|버리|버려|버렸|놓|놔|놨|둬|뒀|드리|드려|드렸)' + ENDING + '$');
  // '가야 해', '하려 했다', '하게 했다'
  var HA_RE = /^(?:하|해|했|한|할|합)[다고면서니며지게는은을았었어요세셨습니까라야]*$/;
  var HA_PREV = /(?:야|려|게|도록)$/;
  // '살아 왔다', '먹어 가다'
  var GO_RE = /^(?:가|갔|간|갈|오|와|왔|온|올)[다고면서니며지게는은을았었어요세셨습니까라야]*$/;
  var GO_PREV = /(?:어|아|와|워|해|여)$/;
  // '이겨 냈다', '떠들어 댔다' (자막 규칙의 내다, 대다). '그리고 내 친구'를 거르려고 -어/-아 뒤만 본다
  var NAE_RE = new RegExp('^(?:내|냈|낸|낼|대|댔)' + ENDING + '$');
  var NAE_PREV = /(?:어|아|여|워|해|져|쳐|뎌|겨|려)$/;

  var MODIFIERS = toSet('이 그 저 이런 그런 저런 이러한 그러한 한 두 세 네 몇 안 못 더 덜 잘 꼭 너무 아주 매우 가장 제일 좀 다 또 ' +
    '모든 각 새 옛 첫 온 전 본 매 무슨 어떤 어느 웬 약 총 제 내 그냥 막 딱 참 왜 및 또는 혹은 즉 해당 오전 오후 매년 매월 매일');
  var FOLLOWERS_RE = /^(?:씨|님|군|양|등|외|측|께|께서|선생님|대표|교수|박사|회장|사장|의원|장관|기자|작가|감독|팀장|부장|과장|실장|원장)(?:는|은|가|이|의|도|을|를|에게|과|와|만|이다|입니다|님)?$/;
  var NUM_WORDS = toSet('한 두 세 네 다섯 여섯 일곱 여덟 아홉 열 스무 서른 마흔 쉰 일 이 삼 사 오 육 칠 팔 구 십 백 천 만 억 몇 수십 수백 수천');
  var KO_NUMBER = /^[+-]?\d[\d,.]*$/;
  var KO_UNIT = /^(?:개|명|번|살|시|분|초|년|월|일|원|달러|킬로|미터|센티|층|권|잔|병|마리|대|장|회|차|주|배|퍼센트|억|만|천|위|등|점|세|박|곳|가지|시간|개월|주년|호|편|부|건|kg|g|mg|km|m|cm|mm|l|ml|L|mL|%|°C|℃|px|KB|MB|GB|TB)/;
  var DATE_A = /^\d+(?:년|월|일|시|분)$/;
  var DATE_B = /^\d+(?:월|일|시|분|초)/;
  // 연결어미: 끊기 좋은 자리. 는데요, 지만요, 니까요는 자막 규칙에서 더함
  var CLAUSE_END = /(?:는데|은데|니까|지만|면서|도록|려고|다가|거나|든지|더니|자마자|어서|아서|해서|라서|는데요|은데요|지만요|니까요|면|며|고|서)$/;

  /** c1 뒤, c2 앞 공백에서 줄을 바꾸면 안 되는 정도. 0 = 끊어도 됨, 2 = 되도록 붙임, 3 = 반드시 붙임 */
  function koGlue(c1, c2) {
    if (!HANGUL.test(c1 + c2) && !(KO_NUMBER.test(c1) || DATE_A.test(c1))) return 0;
    if (isAdnominal(c1) && DEP_RE.test(c2)) return 3;                            // 할 수, 먹을 것
    if ((KO_NUMBER.test(c1) || NUM_WORDS[c1]) && KO_UNIT.test(c2)) return 3;     // 3 개, 일곱 시, 3.5 kg
    if (FOLLOWERS_RE.test(c2)) return 3;                                         // 김 씨, 김 대표, 사과 등
    if (AUX_PREV.test(c1) && AUX_RE.test(c2)) return 3;                          // 하고 있다, 해 보다
    if (jong(lastCh(c1)) === 0 && AUX_STRICT_RE.test(c2)) return 2;              // 만나 본, 와 달라고
    if (HA_PREV.test(c1) && HA_RE.test(c2)) return 2;                            // 가야 해
    if (GO_PREV.test(c1) && GO_RE.test(c2)) return 2;                            // 살아 왔다
    if (NAE_PREV.test(c1) && NAE_RE.test(c2)) return 2;                          // 이겨 냈다
    if (DEP_RE.test(c1) && /^(?:있|없|같|알|모르|몰)/.test(c2) && c2.length <= 4) return 2; // 수 있다, 것 같아
    if (DATE_A.test(c1) && DATE_B.test(c2)) return 2;                            // 11월 25일, 3시 30분
    if (MODIFIERS[c1]) return 2;                                                 // 그 사람, 너무 좋아, 오후 3시
    return 0;
  }

  /** 줄바꿈 비용 (음수 = 끊기 좋은 자리). w1, w2는 문장부호가 붙은 원래 어절 */
  function koBreakCost(w1, w2, c1, c2) {
    var c = 0;
    if (/[.?!。！？]["'”’)\]」』]*$/.test(w1)) c -= 60;
    else if (/[,，、…~:;]["'”’)\]」』]*$/.test(w1)) c -= 40;
    else if (CLAUSE_END.test(c1) && c1.length >= 2) c -= 15;
    // 수식어와 명사 사이 (새로운 | 방법). 받침이 ㄴ, ㄹ이어도 연결어미(-면)와 목적격 조사 '를'은 관형형이 아니다
    if (isAdnominal(c1) && w1 === c1 && !CLAUSE_END.test(c1) && !/를$/.test(c1)) c += 25;
    if (HANGUL.test(c2) && c2.length === 1) c += 20; // 한 글자 어절이 줄 머리에
    return c;
  }

  // ================= 라틴, 키릴 문자 규칙 =================
  var L_NUMBER = /^[+-]?[\d][\d,.\u202F\u00A0]*$/;
  var L_UNIT = /^(?:%|‰|°[CF]?|℃|kg|g|mg|t|km|m|cm|mm|µm|nm|mi|ft|in|yd|lb|oz|l|L|ml|mL|h|min|s|ms|Hz|kHz|MHz|GHz|kW|W|V|A|px|pt|em|rem|KB|MB|GB|TB|kB|€|\$|£|¥|₩|EUR|USD|KRW|JPY|GBP|x|×)$/;
  var CURRENCY = /^(?:€|\$|£|¥|₩|EUR|USD|KRW|JPY|GBP|CHF)$/;
  var ABBR = /^(?:Mr|Mrs|Ms|Dr|Prof|St|Mt|No|Nr|Fig|Vol|p|pp|ch|Ch|vs|ca|cf|Hr|Fr|Frau|Herr|M|Mme|Mlle|Sr|Sra|Dña|Sig|Ing|Mgr|г|ул|д|стр|т|им)\.$/;
  var DE_ABBR = /^(?:z|d|u|o|s|v)\.$/; // z. B., d. h., u. a.
  // 한 글자 전치사, 접속사: 줄 끝에 홀로 두지 않는다 (체코, 슬로바키아, 폴란드 조판 규칙)
  var SINGLE = {
    cs: toSet('k s v z o u a i K S V Z O U A I'),
    sk: toSet('k s v z o u a i K S V Z O U A I'),
    pl: toSet('w z i a o u W Z I A O U'),
    ru: toSet('в во к ко с со у о об и а но не ни на по за из от до я В К С У О И А Я'),
    uk: toSet('в у з і й та на по за до від В У З І Й'),
    en: toSet('a A I')
  };
  var SHORT_EN = toSet('a an the of to in on at by for');

  function latinGlue(c1, c2, lang) {
    if (L_NUMBER.test(c1) && L_UNIT.test(c2)) return 3;     // 10 kg, 20 %
    if (CURRENCY.test(c1) && L_NUMBER.test(c2)) return 3;   // € 20
    if (ABBR.test(c1)) return 3;                            // Dr. Kim, p. 5
    if (lang === 'de' && DE_ABBR.test(c1) && DE_ABBR.test(c2)) return 3;
    var set = SINGLE[(lang || '').slice(0, 2)];
    if (set && set[c1]) return 2;                           // k doktorovi, в магазин
    return 0;
  }

  function latinBreakCost(w1, w2, c1, c2, lang) {
    var c = 0;
    if (/[.?!]["'”’»)\]]*$/.test(w1)) c -= 60;
    else if (/[,;:—–]["'”’»)\]]*$/.test(w1)) c -= 40;
    if ((lang || 'en').indexOf('en') === 0 && SHORT_EN[c1.toLowerCase()]) c += 20;
    return c;
  }

  /** 프랑스어: 문장부호 앞뒤 공백을 줄바꿈 없는 공백으로 (; ! ? 는 좁은 공백) */
  function frenchSpaces(text) {
    return text.replace(/ ([;!?»])/g, '\u202F$1').replace(/ :/g, '\u00A0:').replace(/« /g, '«\u00A0');
  }

  // ================= 일본어, 중국어 =================
  // 띄어쓰기가 없으므로 Intl.Segmenter로 단어를 나눈 뒤 조사와 문장부호를 앞말에 붙여 구(句)로 묶는다.
  var KANA = /[぀-ヿ]/;
  var HAN = /[一-鿿㐀-䶿]/;
  var JA_ATTACH = toSet('は が を に で と も の へ や か ね よ な わ ぞ さ ば て た だ し から まで より など ので のに けど けれど ' +
    'です でした でしょう ます ました ません たい ない なかった れる られる せる させる ている ています ていた ' +
    'って という ような ように だけ しか ほど くらい ずつ こと もの');
  var ZH_ATTACH = toSet('的 了 着 过 们 吗 呢 吧 啊 呀 地 得 之 么 嘛');
  // 사전 분절이 떼어 놓는 한 글자 접미사: 博物|馆을 博物馆으로
  var ZH_SUFFIX = toSet('馆 院 者 性 化 家 员 长 区 市 省 县 路 街 场 站 部 局 处 会 业 界 式 型 品 率 法 论 史 学');
  var CJK_CLOSE = /^[、。，．,.！？!?：；:;」』）)】〕〉》"'”’ー～…・々ゝゞぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ]+$/;
  var CJK_OPEN = /^[「『（(【〔〈《"'“‘]+$/;
  var segCache = {};
  function segmenter(lang) {
    if (typeof Intl === 'undefined' || !Intl.Segmenter) return null;
    return segCache[lang] || (segCache[lang] = new Intl.Segmenter(lang, { granularity: 'word' }));
  }

  /** 텍스트를 구 단위로 나눈다. 반환: [{text, sep}] sep은 이 구 뒤의 공백(없으면 '') */
  function phrases(text, lang) {
    var seg = segmenter(lang);
    var parts = seg ? Array.from(seg.segment(text), function (s) { return s.segment; }) : Array.from(text);
    var attach = lang === 'ja' ? JA_ATTACH : ZH_ATTACH;
    var out = [], pendingOpen = '';
    parts.forEach(function (p) {
      if (/^\s+$/.test(p)) { if (out.length) out[out.length - 1].sep += p; return; }
      if (CJK_OPEN.test(p)) { pendingOpen += p; return; }
      var prev = out[out.length - 1];
      var glueToPrev = prev && !prev.sep && !pendingOpen && (CJK_CLOSE.test(p) || attach[p] ||
        (lang !== 'ja' && ZH_SUFFIX[p] && /^[一-鿿]{2,}$/.test(prev.text)) ||
        (lang === 'ja' && /^[぀-ゟ]+$/.test(p) && /[぀-ゟ]$/.test(prev.text) === false && p.length <= 2));
      if (glueToPrev) prev.text += p;
      else { out.push({ text: pendingOpen + p, sep: '' }); pendingOpen = ''; }
    });
    if (pendingOpen) out.push({ text: pendingOpen, sep: '' });
    return out;
  }

  function cjkBreakCost(w1) {
    if (/[。．！？!?]$/.test(w1)) return -60;
    if (/[、，,；;：:]$/.test(w1)) return -40;
    return 0;
  }

  // ================= 공통 =================
  var LEAD = /^["'“‘(\[「『《«¿¡]+/;
  var TRAIL = /[.,?!…~:;"'”’)\]」』》»，、。！？]+$/;
  var CYRILLIC = /[Ѐ-ӿ]/;

  function toSet(s) { var o = Object.create(null); s.split(' ').forEach(function (w) { o[w] = 1; }); return o; }
  function stripCore(w) { return w.replace(LEAD, '').replace(TRAIL, ''); }
  // 뒷말은 닫는 따옴표, 괄호 뒤를 잘라낸다: 거야"라고에서 거야만 남긴다
  function coreHead(w) { return w.replace(LEAD, '').replace(/["'”’)\]」』》»].*$/, '').replace(TRAIL, ''); }
  function lastPart(w) { return w.split(NBSP).pop(); }
  function firstPart(w) { return w.split(NBSP)[0]; }

  /** 텍스트와 lang 힌트로 규칙 언어를 정한다. 한글이 있으면 한국어 규칙이 우선한다. */
  function detectLang(text, hint) {
    var h = (hint || '').toLowerCase();
    if (HANGUL.test(text)) return 'ko';
    if (KANA.test(text)) return 'ja';
    if (HAN.test(text)) return h.indexOf('ja') === 0 ? 'ja' : 'zh';
    if (CYRILLIC.test(text)) return h.indexOf('uk') === 0 ? 'uk' : 'ru';
    return h && !/^(ko|ja|zh)/.test(h) ? h : 'en';
  }
  function isCJK(lang) { return lang === 'ja' || (lang || '').indexOf('zh') === 0; }

  /** 두 낱말 사이 공백에서 줄을 바꾸면 안 되는 정도: 0 = 끊어도 됨, 2 = 되도록 붙임, 3 = 반드시 붙임 */
  function mustGlue(a, b, lang) {
    var w1 = lastPart(a), w2 = firstPart(b);
    if (/^[·•/|]$/.test(w2)) return 2; // 사이에 홀로 쓴 구분 기호(목표 30fps · 물리 차량)는 줄 머리에 오지 않게
    var dot = /\.$/.test(w1);
    if (TRAIL.test(w1) && !dot) return 0;
    var c1 = dot ? w1.replace(LEAD, '') : stripCore(w1);
    var c2 = coreHead(w2);
    if (!c1 || !c2) return 0;
    if (dot) return latinGlue(c1, c2, lang); // Dr. Kim, p. 5 같은 약어만
    return Math.max(koGlue(c1, c2), latinGlue(c1, c2, lang));
  }

  function breakCost(a, b, lang) {
    var w1 = lastPart(a), w2 = firstPart(b);
    lang = lang || detectLang(a + ' ' + b);
    if (/^[·•/|]$/.test(w1)) return -40; // 구분 기호 뒤는 쉼표처럼 끊기 좋은 자리
    if (isCJK(lang)) return cjkBreakCost(w1);
    if (lang === 'ko') return koBreakCost(w1, w2, stripCore(w1), coreHead(w2));
    return latinBreakCost(w1, w2, stripCore(w1), coreHead(w2), lang);
  }

  /**
   * 붙어 있어야 할 낱말 사이 공백을 NBSP로 바꾼다.
   * opts: { lang, maxChunk, orphan, orphanMax }
   */
  function glue(text, opts) {
    opts = opts || {};
    var lang = detectLang(text, opts.lang);
    if (isCJK(lang)) return text;
    if (lang.indexOf('fr') === 0) text = frenchSpaces(text);
    var cap = opts.maxChunk || (lang === 'ko' ? 12 : 20);
    var parts = text.split(/( +)/);
    var chunk = 0, prev = -1;
    for (var i = 0; i < parts.length; i++) {
      var p = parts[i];
      if (p === '' || /^ +$/.test(p)) continue;
      if (prev >= 0 && parts[i - 1] === ' ' && chunk + 1 + p.length <= cap && mustGlue(parts[prev], p, lang)) {
        parts[i - 1] = NBSP;
        chunk += 1 + p.length;
      } else chunk = p.length;
      prev = i;
    }
    var out = parts.join('');
    if (opts.orphan !== false) out = glueOrphan(out, lang, cap, opts.orphanMax);
    return out;
  }

  /** 문단 끝 짧은 낱말을 앞말과 묶어 마지막 줄에 한 낱말만 남지 않게 한다 */
  function glueOrphan(text, lang, cap, limit) {
    if (lang && typeof lang === 'object') { cap = lang.maxChunk; limit = lang.orphanMax; lang = lang.lang; } // 예전 호출 glueOrphan(text, opts)
    lang = detectLang(text, lang);
    if (limit === 0 || isCJK(lang)) return text;
    var m = text.match(/^([\s\S]*\S) (\S+)\s*$/);
    if (!m) return text;
    var tail = m[2], prevChunk = m[1].split(/[ \n]/).pop();
    if (limit == null) limit = lang === 'ko' ? 4 : 7;
    if (stripCore(tail).length > limit || prevChunk.length + 1 + tail.length > (cap || 12)) return text;
    return m[1] + NBSP + text.slice(m[1].length + 1);
  }

  /**
   * 줄 나누기 단위. 띄어 쓰는 언어는 낱말과 그 뒤 공백의 묶임 정도(glue), 일본어와 중국어는 구.
   * wrap은 묶임을 비용으로 다뤄서, 줄이 지나치게 들쭉날쭉해질 때만 약한 묶임을 푼다.
   */
  function units(text, opts) {
    opts = opts || {};
    var lang = detectLang(text, opts.lang);
    text = text.replace(/\s+/g, ' ').trim();
    if (isCJK(lang)) {
      return { lang: lang, items: phrases(text, lang).map(function (p) { return { text: p.text, sep: p.sep ? ' ' : '', glue: 0 }; }) };
    }
    if (lang.indexOf('fr') === 0) text = frenchSpaces(text);
    var words = text.split(' ').filter(Boolean);
    return {
      lang: lang,
      items: words.map(function (w, i) {
        var more = i < words.length - 1;
        return { text: w, sep: more ? ' ' : '', glue: more ? mustGlue(w, words[i + 1], lang) : 0 };
      })
    };
  }

  // 묶임 정도별 줄바꿈 비용: 반드시 붙일 자리는 다른 방법이 없을 때만 끊는다.
  // 되도록 붙일 자리(2)는 자막 규칙의 관형사, 짧은 부사 무게(+60)에 맞춤
  var GLUE_COST = [0, 20, 60, 400];

  var WIDE = /[ᄀ-ᅟ⺀-꓏가-힣豈-﫿︰-﹏＀-｠￠-￦]/;
  var measures = {
    /** 글자 수 (자막 기준: 한글 1자 = 1) */
    chars: function (s) { return Array.from(s).length; },
    /** 고정폭 칸 수 (한글 2칸) */
    cols: function (s) { return Array.from(s).reduce(function (n, ch) { return n + (WIDE.test(ch) ? 2 : 1); }, 0); },
    /** 비례폭 근사 (em) */
    em: function (s) {
      return Array.from(s).reduce(function (n, ch) {
        return n + (WIDE.test(ch) ? 1 : /[ \u00A0]/.test(ch) ? 0.28 : /[.,:;'!|il]/.test(ch) ? 0.27
          : /[A-Z]/.test(ch) ? 0.66 : /\d/.test(ch) ? 0.56 : /[a-z]/.test(ch) ? 0.52 : 0.5);
      }, 0);
    }
  };

  // 괄호, 따옴표 안인지: 여는 표시가 닫히지 않은 채 남아 있으면 true
  var OPEN_BR = /[(\[{「『《“«]/g, CLOSE_BR = /[)\]}」』》”»]/g;
  function count(t, re) { return (t.match(re) || []).length; }

  /**
   * 텍스트를 폭에 맞춰 줄로 나눈다.
   * opts: { width, measure: 'chars'|'cols'|'em'|fn, lang, maxLines, balance }
   * 반환: { lines, overflow, lang }
   */
  function wrap(text, opts) {
    opts = opts || {};
    var u = units(text, opts), lang = u.lang, items = u.items;
    var measure = typeof opts.measure === 'function' ? opts.measure : measures[opts.measure || 'chars'];
    var width = opts.width || 40;
    var unit = measure('가') || 1;
    var n = items.length;
    if (!n) return { lines: [], overflow: false, lang: lang };
    var w = items.map(function (x) { return measure(x.text); });
    var sw = items.map(function (x) { return x.sep ? measure(x.sep) : 0; });
    var pre = [0];
    for (var i = 0; i < n; i++) pre.push(pre[i] + w[i] + (i < n - 1 ? sw[i] : 0));
    function lineW(a, b) { return pre[b + 1] - pre[a] - (b < n - 1 ? sw[b] : 0); } // a..b, 뒤 공백 제외
    // 괄호, 따옴표 안에서 끊는지. 작은따옴표 ’는 영어 아포스트로피와 같은 글자라 0 밑으로 내려가지 않게 센다
    var depth = [], d = 0, q = 0, s = 0;
    for (i = 0; i < n; i++) {
      var t = items[i].text;
      d += count(t, OPEN_BR) - count(t, CLOSE_BR);
      q += count(t, /"/g);
      s = Math.max(0, s + count(t, /‘/g) - count(t, /’/g));
      depth.push(d > 0 || q % 2 === 1 || s > 0);
    }
    var pen = items.map(function (x, k) {
      return k < n - 1 ? breakCost(x.text, items[k + 1].text, lang) + (depth[k] ? 80 : 0) + GLUE_COST[x.glue || 0] : 0;
    });
    var total = lineW(0, n - 1);
    var balance = !!opts.balance;
    var maxLines = opts.maxLines || Infinity;

    // 균형 모드는 줄마다 1.2 × 차이²: 2줄이면 두 줄 길이 차이 d에 0.6 × d²로, 자막 규칙(ko_sub_break.py)과 같은 무게
    var BAL = balance ? 1.2 : 0.6;
    function lineCost(a, b, isLast, target) {
      var L = lineW(a, b);
      if (L > width) return a === b ? 1e5 + (L - width) * 100 : 1e9 + (L - width) * 1000;
      var slack = ((balance ? target : width) - L) / unit;
      if (isLast && !balance) return a === b && a > 0 ? 30 : 0;
      return BAL * slack * slack;
    }

    // 줄 수를 정한다: 균형 모드는 넘치지 않는 최소 줄 수, 일반 모드는 제한 없음
    var k = Infinity;
    if (balance || maxLines !== Infinity) {
      var lines = 1, cur = 0;
      for (i = 0; i < n; i++) {
        var add = (i && cur ? sw[i - 1] : 0) + w[i];
        if (cur && cur + add > width) { lines++; cur = w[i]; } else cur += add;
      }
      k = Math.min(lines, maxLines);
    }

    var breaks = [], j, l, from;
    if (k !== Infinity && n <= 400) {
      // 줄 수 고정 DP: dp[l][j] = j개 단위를 l줄로 나눈 최소 비용
      var target = total / k;
      var dp = [];
      from = [];
      for (l = 0; l <= k; l++) { dp.push(new Array(n + 1).fill(Infinity)); from.push(new Array(n + 1).fill(-1)); }
      dp[0][0] = 0;
      for (l = 1; l <= k; l++) {
        for (j = l; j <= n; j++) {
          for (i = l - 1; i < j; i++) {
            if (dp[l - 1][i] === Infinity) continue;
            var isLast = j === n && l === k;
            var c = dp[l - 1][i] + lineCost(i, j - 1, isLast, target) + (j < n ? pen[j - 1] : 0);
            if (balance && l < k && lineW(i, j - 1) > target) c += (lineW(i, j - 1) - target) / unit; // 아래 줄이 조금 긴 쪽 선호 (윗줄이 길면 차이의 0.5배)
            if (c < dp[l][j]) { dp[l][j] = c; from[l][j] = i; }
          }
        }
      }
      j = n;
      for (l = k; l > 0; l--) { i = from[l][j]; breaks.unshift([i, j - 1]); j = i; }
    } else {
      // 일반 문단 DP (줄 수 제한 없음)
      var best = new Array(n + 1).fill(Infinity);
      from = new Array(n + 1).fill(-1);
      best[0] = 0;
      for (j = 1; j <= n; j++) {
        for (i = j - 1; i >= 0; i--) {
          if (lineW(i, j - 1) > width * 2 && i < j - 1) break;
          var cc = best[i] + lineCost(i, j - 1, j === n, width) + (j < n ? pen[j - 1] : 0);
          if (cc < best[j]) { best[j] = cc; from[j] = i; }
        }
      }
      j = n;
      while (j > 0) { i = from[j]; breaks.unshift([i, j - 1]); j = i; }
    }
    var out = breaks.map(function (r) {
      return items.slice(r[0], r[1] + 1).map(function (x, y, arr) { return x.text + (y < arr.length - 1 ? x.sep : ''); }).join('');
    });
    var overflow = breaks.some(function (r) { return lineW(r[0], r[1]) > width; });
    // 반드시 붙일 자리(할 | 수, 3 | 개)를 끊어야만 들어가는 경우. 줄 수를 정한 자막에서는 CSS에 맡기는 편이 낫다
    var forced = breaks.some(function (r) { return r[1] < n - 1 && items[r[1]].glue === 3; });
    return { lines: out, overflow: overflow, forced: forced, lang: lang };
  }

  /** 예전 API: 낱말 폭 배열로 2줄 분할 위치를 고른다. 반환: 윗줄 마지막 낱말 번호, -1 = 한 줄로 충분, -2 = 2줄에 안 들어감 */
  function bestBreak(words, widths, spaceW, avail, em) {
    var map = {};
    words.forEach(function (x, i) { map[x] = widths[i]; });
    var res = wrap(words.join(' '), {
      width: avail, maxLines: 2, balance: true,
      measure: function (s) { return s === ' ' ? spaceW : s === '가' ? (em || 16) : map[s] != null ? map[s] : 0; }
    });
    if (res.overflow) return -2;
    if (res.lines.length < 2) return -1;
    return res.lines[0].split(' ').length - 1;
  }

  // ================= DOM =================
  var DEFAULTS = {
    auto: true,
    // 버튼, 라벨은 넣지 않는다: HMI 코드가 버튼 글자를 그대로 비교하는 곳이 있다(예: 뒤로 가기)
    selector: 'p, li, dd, dt, blockquote, figcaption, caption, th, td, h1, h2, h3, h4, h5, h6, [data-ko]',
    // 균형 맞춰 줄을 나누는 요소 (JS가 <br>을 넣음)
    subtitle: '.ko-subtitle, [data-ko="subtitle"]',
    balance: '.ko-balance, [data-ko="balance"]',
    // 일본어, 중국어를 구 단위로 끊을 요소. HMI는 중국어 화면에서 CSS로 글자 단위 줄바꿈을 쓰므로 표시한 요소만
    phrase: '[data-ko="phrase"]',
    skip: 'pre, code, kbd, samp, textarea, input, select, script, style, svg, math, [contenteditable], [data-ko="off"]',
    maxChunk: 0,    // NBSP로 묶는 덩어리 최대 글자 수 (0 = 한국어 12, 그 밖 20)
    orphanMax: null, // 마지막 낱말이 이 글자 수 이하면 앞말과 묶음 (null = 한국어 4, 그 밖 7, 0 = 끔)
    orphans: true,
    observe: true,
    fixCopy: true
  };

  var cfg = null, mo = null, ro = null;
  var done = typeof WeakMap !== 'undefined' ? new WeakMap() : null;
  var hasAutoPhrase = typeof CSS !== 'undefined' && CSS.supports && CSS.supports('word-break', 'auto-phrase');

  function langOf(node) {
    var el = node.nodeType === 1 ? node : node.parentElement;
    var host = el && el.closest('[lang]');
    return (host && host.getAttribute('lang')) || document.documentElement.lang || '';
  }
  function skipped(node) {
    var el = node.nodeType === 1 ? node : node.parentElement;
    return !el || !!el.closest(cfg.skip);
  }
  function textNodes(el) {
    var walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null);
    var out = [], n;
    while ((n = walker.nextNode())) if (n.data.trim() && !skipped(n)) out.push(n);
    return out;
  }
  function pick(root, sel) {
    var out = root.matches(sel) ? [root] : [];
    out.push.apply(out, root.querySelectorAll(sel));
    return out;
  }
  function glueOpts(lang) { return { lang: lang, orphan: false, maxChunk: cfg.maxChunk || 0 }; }

  /** 띄어 쓰는 언어: 붙어야 할 공백을 NBSP로 */
  function glueBlock(el) {
    var nodes = textNodes(el);
    nodes.forEach(function (t, i) {
      if (done && done.get(t) === t.data) return;
      var lang = detectLang(t.data, langOf(t));
      if (isCJK(lang)) return;
      var v = glue(t.data, glueOpts(lang));
      if (cfg.orphans && i === nodes.length - 1) v = glueOrphan(v, lang, cfg.maxChunk || (lang === 'ko' ? 12 : 20), cfg.orphanMax);
      if (v !== t.data) t.data = v;
      if (done) done.set(t, v);
    });
  }

  /** 일본어, 중국어: 구 사이에만 줄바꿈 기회를 둔다 */
  function phraseBlock(el) {
    if (el.__ktPhrase) return;
    var lang = detectLang(el.textContent, langOf(el));
    if (!isCJK(lang)) return;
    el.__ktPhrase = true;
    if (hasAutoPhrase && lang === 'ja') { el.style.wordBreak = 'auto-phrase'; return; }
    el.classList.add('kt-phrase');
    textNodes(el).forEach(function (t) {
      var ps = units(t.data, { lang: lang }).items;
      if (ps.length < 2) return;
      var frag = document.createDocumentFragment();
      ps.forEach(function (p, i) {
        frag.appendChild(document.createTextNode(p.text + p.sep));
        if (i < ps.length - 1 && !p.sep) frag.appendChild(document.createElement('wbr'));
      });
      t.parentNode.replaceChild(frag, t);
    });
  }

  function contentWidth(el) {
    var cs = getComputedStyle(el);
    return el.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
  }

  /** 실제 글자 폭을 재서 줄을 나누고 <br>을 넣는다 */
  function balanceBlock(el, maxLines) {
    if (skipped(el)) return;
    var src = el.getAttribute('data-ko-src');
    if (src === null) {
      for (var k = 0; k < el.children.length; k++) {
        var tag = el.children[k].tagName;
        if (tag !== 'BR' && tag !== 'WBR') { glueBlock(el); return; } // 마크업이 섞이면 묶기만
      }
      src = el.textContent.replace(/\s+/g, ' ').trim();
      el.setAttribute('data-ko-src', src);
    }
    var avail = contentWidth(el);
    if (!avail) return;
    var probe = document.createElement('span');
    probe.style.cssText = 'position:absolute;visibility:hidden;white-space:pre;left:-9999px;top:0';
    el.appendChild(probe);
    var cache = {};
    var measure = function (s) {
      if (!(s in cache)) { probe.textContent = s; cache[s] = probe.getBoundingClientRect().width; }
      return cache[s];
    };
    var lines = parseInt(el.getAttribute('data-ko-lines'), 10) || maxLines;
    var res = wrap(src, { width: avail, measure: measure, lang: langOf(el), maxLines: lines, balance: true });
    el.removeChild(probe);
    el.textContent = '';
    if (res.overflow || res.forced || res.lines.length < 2) {
      el.textContent = glue(src, { lang: res.lang, maxChunk: cfg.maxChunk || 0 }); // 한 줄이거나, 정한 줄 수에 안 들어가거나, 붙일 자리를 끊어야 하면 CSS에 맡김
    } else {
      // 띄어 쓰는 언어는 줄 끝 공백을 <br> 앞에 남긴다. 화면에서는 보이지 않고,
      // 어떤 CSS가 <br>을 숨겨도 앞뒤 낱말이 붙지 않는다 (상황 카드에서 '가고,왼쪽'처럼 붙던 문제)
      var tail = isCJK(res.lang) ? '' : ' ';
      res.lines.forEach(function (line, i) {
        var last = i === res.lines.length - 1;
        el.appendChild(document.createTextNode(line + (last ? '' : tail)));
        if (!last) el.appendChild(document.createElement('br'));
      });
    }
    el.__koW = avail;
    if (ro && !el.__koObserved) { ro.observe(el); el.__koObserved = true; }
  }

  function balanceAll(root) {
    pick(root, cfg.subtitle).forEach(function (el) { balanceBlock(el, 2); });
    pick(root, cfg.balance).forEach(function (el) { if (!el.matches(cfg.subtitle)) balanceBlock(el, Infinity); });
  }

  function inBalance(el) { return el.closest(cfg.subtitle) || el.closest(cfg.balance); }

  function run(rootEl) {
    rootEl = rootEl || document.body;
    if (!cfg || !rootEl || rootEl.nodeType !== 1) return;
    var blocks = pick(rootEl, cfg.selector);
    if (!blocks.length && rootEl.closest(cfg.selector)) blocks.push(rootEl); // 블록 안에 끼워넣은 조각
    blocks.forEach(function (b) { if (!inBalance(b)) glueBlock(b); });
    if (cfg.phrase) pick(rootEl, cfg.phrase).forEach(function (el) { if (!inBalance(el)) phraseBlock(el); });
    balanceAll(rootEl);
    if (mo) mo.takeRecords(); // 내가 바꾼 것은 다시 처리하지 않음
  }

  function refresh() {
    if (!cfg) return;
    balanceAll(document.body);
    if (mo) mo.takeRecords();
  }

  function init(options) {
    if (typeof document === 'undefined') return;
    cfg = {};
    Object.keys(DEFAULTS).forEach(function (k) { cfg[k] = DEFAULTS[k]; });
    Object.keys(options || {}).forEach(function (k) { cfg[k] = options[k]; });

    if (typeof ResizeObserver !== 'undefined') {
      ro = new ResizeObserver(function (entries) {
        entries.forEach(function (e) {
          var el = e.target;
          if (Math.abs(contentWidth(el) - (el.__koW || 0)) > 1) balanceBlock(el, el.matches(cfg.subtitle) ? 2 : Infinity);
        });
        if (mo) mo.takeRecords();
      });
    }
    if (cfg.observe && typeof MutationObserver !== 'undefined') {
      mo = new MutationObserver(function (records) {
        var targets = [];
        records.forEach(function (r) {
          var el = r.target.nodeType === 1 ? r.target : r.target.parentElement;
          if (!el) return;
          var host = el.closest(cfg.subtitle) || el.closest(cfg.balance);
          if (host) { host.removeAttribute('data-ko-src'); targets.push(host); return; } // 내용이 바뀜 → 다시 계산
          if (r.type === 'characterData') targets.push(el);
          else r.addedNodes.forEach(function (n) { targets.push(n.nodeType === 1 ? n : n.parentElement); });
        });
        targets.forEach(function (t, i) { if (t && t.isConnected && targets.indexOf(t) === i) run(t); });
      });
      mo.observe(document.body, { childList: true, subtree: true, characterData: true });
    }
    run(document.body);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(refresh);

    if (cfg.fixCopy) {
      document.addEventListener('copy', function (e) {
        var sel = window.getSelection();
        if (!sel || !sel.rangeCount || !e.clipboardData) return;
        var text = sel.toString();
        if (!/[\u00A0\u202F]/.test(text)) return;
        var div = document.createElement('div');
        for (var r = 0; r < sel.rangeCount; r++) div.appendChild(sel.getRangeAt(r).cloneContents());
        Array.prototype.forEach.call(div.querySelectorAll('wbr'), function (x) { x.remove(); });
        e.clipboardData.setData('text/plain', text.replace(/[\u00A0\u202F]/g, ' '));
        e.clipboardData.setData('text/html', div.innerHTML.replace(/&nbsp;|\u00A0|\u202F/g, ' '));
        e.preventDefault();
      });
    }
  }

  var api = {
    NBSP: NBSP,
    init: init, run: function (el) { run(el); }, refresh: refresh,
    detectLang: detectLang, glue: glue, glueOrphan: glueOrphan, mustGlue: mustGlue, breakCost: breakCost,
    units: units, wrap: wrap, measures: measures, bestBreak: bestBreak
  };

  if (typeof document !== 'undefined' && typeof window !== 'undefined') {
    var user = window.KoTypeConfig || {};
    if (user.auto !== false) {
      if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', function () { init(user); });
      else init(user);
    }
  }
  return api;
});
