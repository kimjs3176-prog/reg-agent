// 3차 점검(개정문 엔진): 이미 “삭제”된 항·호, 본문을 비운 조의 대비표·미리보기, 제목의 작은따옴표, ㉑ 이후 항 번호, 호 번호 밀림 인용 경고. 불러오기는 reg_agent.test.mjs 와 같다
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
function setup(arts, changes, opt = {}) {
  c.__setArts({ title: '시험규정', revision: '', articles: arts, appendix: opt.appendix || [] });
  Object.assign(RA.amend, { slug: 't', title: '시험규정', lawStyle: opt.style || 'fine', fullRev: false, abbr: true, addenda: '', purpose: '', main: [], appx: opt.appx || [], selx: {}, mv: {} });
  RA.amend.changes = changes.map(x => ({ type: 'modify', why: '', ...x }));
}
function run(arts, changes, opt = {}) {
  setup(arts, changes, opt);
  const law = c.raDocLaw(c.raDocCtx('amend')); const rt = c.raRoundTrip();
  return { law: law.split('\n').slice(4).join('\n').split('부    칙')[0].trim(), full: law, rt };
}
const okRt = r => assert.ok(r.rt.ok, r.law + '\n' + JSON.stringify(r.rt.diffs) + JSON.stringify(r.rt.errors));
const sen = (oldBody, newBody) => c.raAmendSentences(A('5', '가', oldBody), { type: 'modify', no: '5', title: '가', body: newBody });

test('이미 “삭제”된 항·호는 다시 삭제하지 않는다', () => {
  assert.equal(sen('① 가.\n② 삭제', '① 가.').head, '');                                 // 남은 “② 삭제” 줄을 지워도 문장 없음
  assert.equal(sen('① 가.\n② 삭제', '① 가.\n② 삭제 <2026. 1. 1.>').head, '');          // 날짜 표기만 붙임
  assert.equal(sen('① 가.\n② 삭 제', '① 가.').head, '');                                // 띄어 쓴 “삭 제”
  assert.equal(sen('① 가.\n② 삭제 <2020. 1. 1.>', '① 가.\n②삭제').head, '');            // 띄어쓰기·날짜만 다름
  assert.equal(sen('① 가.\n  1. 나\n  2. 삭제 <2020. 1. 1.>', '① 가.\n  1. 나').head, '');
  // 진짜 고침과 함께여도 이미 삭제된 단위는 문장·셈에 넣지 않는다
  const r = sen('① 가.\n② 나.\n③ 삭제', '① 가.\n② 다.');
  assert.ok(!/제3항/.test(r.head), r.head);
  assert.ok(/제2항/.test(r.head), r.head);
  okRt(run([A('5', '가', '① 가.\n② 나.\n③ 삭제')], [{ no: '5', title: '가', body: '① 가.\n② 다.\n③ 삭제' }]));
});

test('본문을 비운 조: 대비표·미리보기·경과조치도 조 삭제로 본다', () => {
  setup([A('5', '가', '원장은 정한다. 기한은 5일로 한다.')], [{ no: '5', title: '가', body: '' }]);
  const rows = c.raCmpRows();
  assert.ok(/<삭 제>/.test(rows[0][3]), rows[0][3]);
  assert.ok(!/제5조\(가\)$/.test(rows[0][3].trim()), rows[0][3]);
  assert.equal(c.raAmendSentences(RA.amend.changes.length && c.raOld('5'), RA.amend.changes[0]).head, '제5조를 삭제한다.');
  assert.ok(/제5조를 삭제한다/.test(c.raSenPreview(RA.amend.changes[0])));
  const t = c.raTransItems();
  assert.equal(t.length, 1); assert.equal(t[0].txt, '조문 삭제');
});

test('제목의 작은따옴표는 역적용에서 큰따옴표로 바꾸지 않는다', () => {
  okRt(run([A('5', '‘가’ 기준', '정한다.')], [{ no: '5', title: '‘나’ 기준', body: '정한다.' }]));
  okRt(run([A('5', '“가” 기준', '정한다.')], [{ no: '5', title: '“나” 기준', body: '정한다.' }]));
});

test('raPrefix: ㉑ 이후 항 번호도 머리로 본다', () => {
  assert.equal(c.raPrefix('㉑ 가나다'), '㉑ ');
  assert.equal(c.raPrefix('㊿ 가나다'), '㊿ ');
  assert.equal(c.raPrefix('제3조(가) ㉒ 1. 나'), '제3조(가) ㉒ 1. ');
  const hs = Array.from({ length: 22 }, (_, i) => `${'①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳㉑㉒'[i]} 항목${i + 1}은 정한다.`);
  const nb = hs.slice(); nb[20] = '㉑ 항목21은 달리 정한다.';
  const cell = c.raCmpCell(A('5', '가', hs.join('\n')), { no: '5', title: '가', body: nb.join('\n') }, true);
  assert.ok(/^㉑ /m.test(cell[2]) && /^㉑ /m.test(cell[3]), cell[3]);                      // 줄인 대비표에도 ㉑ 머리가 남는다
});

test('호 번호 밀림: 같은 항 안의 “제1항제2호” 옛 인용도 알린다', () => {
  const r = sen('① 다음 각 호와 같다.\n  1. 갑\n  2. 을\n  3. 제1항제2호의 경우', '① 다음 각 호와 같다.\n  1. 갑\n  2. 병\n  3. 을\n  4. 제1항제2호의 경우');
  assert.ok(r.warns && r.warns.some(w => /제1항제2호/.test(w)), JSON.stringify(r));
  const r2 = sen('① 다음 각 호와 같다.\n  1. 갑\n  2. 을\n  3. 제2항제2호의 경우\n② 끝.', '① 다음 각 호와 같다.\n  1. 갑\n  2. 병\n  3. 을\n  4. 제2항제2호의 경우\n② 끝.');
  assert.ok(r2.warns && !r2.warns.some(w => /제2항제2호/.test(w)), JSON.stringify(r2));   // 다른 항의 호는 알리지 않는다
});
