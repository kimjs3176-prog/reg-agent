// 2차 회귀 점검(개정문 엔진): “각각”·조사 맞춤이 긴 수·낱말 속을 세지 않기, 띄어쓰기 사라진 PDF 글의 짧은 인용. 불러오기는 reg_agent.test.mjs 와 같다
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const cfg = JSON.parse(fs.readFileSync(path.join(root, 'org_config.json'), 'utf8'));

function load() {
  const store = {};
  const ctx = {
    console, Date, Math, JSON, setTimeout, clearTimeout,
    localStorage: { getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = String(v); }, removeItem: k => { delete store[k]; } },
    sessionStorage: { getItem: () => null, setItem() {} },
    document: { getElementById: () => null, querySelector: () => null, querySelectorAll: () => [], title: '' },
    window: { scrollY: 0, scrollTo() {} },
    escHtml: s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;'),
    argAttr: s => String(s).replace(/\\/g, '\\\\').replace(/'/g, "\\'").replace(/"/g, '&quot;'),
    getAiSettings: () => ({}), _toast() {}, _copyText() {}, openAiModal() {},
  };
  vm.createContext(ctx);
  const src = fs.readFileSync(path.join(root, 'assets/reg_agent.js'), 'utf8');
  vm.runInContext(src + '\n;globalThis.__RA=()=>RA; globalThis.__setOrg=o=>{RA_ORG=o;}; globalThis.__setArts=a=>{_raArts=a;};', ctx);
  const fmt = o => typeof o === 'string' ? o.replace(/\{head\}/g, cfg.head).replace(/\{deputy\}/g, cfg.deputy).replace(/\{notice_days\}/g, cfg.notice_days).replace(/\{staff_days\}/g, cfg.staff_days)
    : Array.isArray(o) ? o.map(fmt) : o && typeof o === 'object' ? Object.fromEntries(Object.entries(o).map(([k, v]) => [k, fmt(v)])) : o;
  ctx.__setOrg(fmt(cfg));
  return ctx;
}

const c = load(); const RA = c.__RA();
const A = (no, title, body) => ({ no, title, body, chapter: '', deleted: false });
// 수정안 → 개정문(머리·부칙 앞까지)과 왕복 검증
function run(arts, changes, opt = {}) {
  c.__setArts({ title: '시험규정', revision: '', articles: arts, appendix: opt.appendix || [] });
  Object.assign(RA.amend, { slug: 't', title: '시험규정', lawStyle: opt.style || 'fine', fullRev: false, abbr: true, addenda: '', purpose: '', main: [], appx: opt.appx || [], selx: {}, mv: {} });
  RA.amend.changes = changes.map(x => ({ type: 'modify', why: '', ...x }));
  const law = c.raDocLaw(c.raDocCtx('amend')); const rt = c.raRoundTrip();
  return { law: law.split('\n').slice(4).join('\n').split('부    칙')[0].trim(), full: law, rt };
}
const okRt = r => assert.ok(r.rt.ok, r.law + '\n' + JSON.stringify(r.rt.diffs) + JSON.stringify(r.rt.errors));


test('raSubstAll: 긴 수·낱말 속은 같은 낱말로 세지 않는다', () => {
  assert.equal(c.raSubstAll('신청은 5일 이내, 이의는 15일 이내', '신청은 7일 이내, 이의는 17일 이내'), null);
  assert.equal(c.raSubstAll('갑은 1만원, 을은 11만원', '갑은 2만원, 을은 12만원'), null);
  assert.equal(c.raSubstAll('A등급과 BA등급', 'C등급과 BC등급'), null);
  assert.equal(c.raSubstAll('갑은 5일, 을은 5일', '갑은 7일, 을은 7일').a, '5일');        // 진짜 여러 번은 그대로 “각각”
  const r = run([A('1', '기한', '신청은 5일 이내, 이의는 15일 이내에 한다.')], [{ no: '1', title: '기한', body: '신청은 7일 이내, 이의는 17일 이내에 한다.' }]);
  assert.ok(!/각각/.test(r.law), r.law); okRt(r);
});

test('raRepJosa: 긴 수 속·소수점 뒤는 바꾸지 않는다', () => {
  assert.equal(c.raRepJosa('5일 이내, 15일 이내', '5일', '7일').s, '7일 이내, 15일 이내');
  assert.equal(c.raRepJosa('2.5시간', '5시간', '6시간').s, '2.5시간');
  assert.equal(c.raRepJosa('5 이상', '5', '50').s, '50 이상');
  assert.equal(c.raRepJosa('여비를 준다', '여비', '출장비').s, '출장비를 준다');
});

test('raSubst: 띄어쓰기 사라진 PDF 글에서 수만 짧게 짚는다', () => {
  const o = '다만, 공용차량을이용하여여행을하는경우에는일비의 2분의 1을지급하며숙소이용이 가능한 교육출장의 경우에는 체제일 일비를 지급하지 아니한다.';
  const s = c.raSubst(o, o.replace('일비의 2분의 1', '일비의 3분의 1'));
  assert.equal(s.a, '2분의 1'); assert.equal(s.b, '3분의 1');
  const t = c.raSubst('숙박비상한액의 10분의 6이내로한다.', '숙박비상한액의 10분의 7이내로한다.');
  assert.equal(t.a, '10분의 6');
  const u = c.raSubst('출장비는 1일 3만원을지급한다.', '출장비는 1일 5만원을지급한다.');
  assert.equal(u.a, '3만원');
  const r = run([A('9', '일비', '① 일비는 지급한다. 다만, 공용차량을이용하는경우에는일비의 2분의 1을지급하며숙소이용이 가능한 경우는 제외한다.')],
    [{ no: '9', title: '일비', body: '① 일비는 지급한다. 다만, 공용차량을이용하는경우에는일비의 3분의 1을지급하며숙소이용이 가능한 경우는 제외한다.' }]);
  assert.match(r.law, /“2분의 1”을 “3분의 1”로 한다\./); okRt(r);
});
