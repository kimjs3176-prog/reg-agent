// 화면 정리: 검색 제목 맞춤 · 개정이력 건수 · 장 제목 띄어쓰기 · 빈 조직도 건너뛰기
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const html = readFileSync(new URL('../../index.html', import.meta.url), 'utf8');
const js = readFileSync(new URL('../../assets/reg_agent.js', import.meta.url), 'utf8');
const fn = (src, name) => { const i = src.indexOf('function ' + name + '('); assert.ok(i >= 0, name); const e = src.indexOf('\n}', i); return src.slice(i, e + 2); };

test('붙여 쓴 검색어 사이에 낱말이 낀 제목을 찾는다', () => {
  const g = new Function(fn(html, '_gapHit') + '\nreturn _gapHit;')();
  assert.equal(g('연차유급휴가', '연차휴가'), true);
  assert.equal(g('연차휴가', '연차휴가'), false);
  assert.equal(g('연차수당', '연차휴가'), false);
  assert.equal(g('연차에관한사항과그밖의휴가', '연차휴가'), false);
  assert.equal(g('휴가의종류', '휴가'), false);
});
test('개정이력은 원문 머리의 제·개정 줄을 센다(본문 표기는 세지 않는다)', () => {
  const re = html.match(/^const _REVH_RE=.*$/m)[0];
  const h = new Function(re + fn(html, '_revHistRows') + fn(html, '_headRevs') + '\nreturn _headRevs;')();
  const head = '복무요령\n\n제정 2024.12.23.\n개정 2025. 4. 8.\n개정 2026.11.24.\n\n제 1 장 총 칙\n제1조(목적) 이 요령은\n개정 2020. 1. 1.';
  assert.deepEqual(h(head).map(x => x.date), ['2024.12.23.', '2025.4.8.', '2026.11.24.']);
  assert.deepEqual(h('조문이 없는 글\n개정 2020. 1. 1.'), []);
  assert.equal((html.match(/<span class="reg-rev-item reg-hist-toggle"/g) || []).length, 0);
});
test('조직도가 비면 내용이 있는 첫 보기를 연다', () => {
  const run = (st, v = 'units', q = '') => { const RA = { org: { v, q } }; new Function('RA', 'd', fn(js, 'raOrgFirst') + '\nraOrgFirst(d);')(RA, { success: true, stats: st }); return RA.org.v; };
  assert.equal(run({ units: 0, committees: 36, duties: 571 }), 'cmts');
  assert.equal(run({ units: 0, committees: 0, duties: 5 }), 'duty');
  assert.equal(run({ units: 3, committees: 36 }), 'units');
  assert.equal(run({ units: 0 }), 'units');
});
test('결과를 참조 문서·함께 찾은 용어보다 먼저 보인다', () => {
  assert.match(html, /insertAdjacentHTML\('beforeend', _ontoBarHtml/);
  assert.match(html, /\.res-split:not\(\.two\):not\(\.references-only\) #internalResults\{order:-1;\}/);
});
test('클릭만 되던 상자를 키보드로 — 배경막·전파 막이는 뺀다', () => {
  const k = new Function(fn(html, '_keyClickable') + '\nreturn _keyClickable;')();
  const el = (js, cls = '', id = '') => ({ getAttribute: () => js, closest: () => null, className: cls, id });
  assert.equal(k(el('toggleCard(0)', 'card-head')), true);
  assert.equal(k(el('event.stopPropagation();')), false);
  assert.equal(k(el('if(event.target===this)closeX()', 'x')), false);
  assert.equal(k(el('closePanel()', 'overlay', 'overlay')), false);
  assert.equal(k(el('closeOriginalPdf()', 'origpdf-dim', 'origPdfDim')), false);
});
test('건강검진이 실패하면 막대가 진단 중으로 남지 않는다', () => {
  assert.match(js, /_raHealthFail&&!_raBusy\.health\) return \{crumb:\[lbl,'진단 실패'\]/);
});
test('꺾쇠로 묶은 별표·별지 인용도 링크한다', () => {
  const f = new Function('argAttr', fn(html, '_apxRefKey') + fn(html, '_apxLinkHtml') + '\nreturn _apxLinkHtml;')(x => x);
  const map = { 별표1: { id: 'a' }, 별지5: { id: 'b' } };
  const n = s => (f(s, map).match(/apx-ref/g) || []).length;
  assert.equal(n('기준은 &lt;별표 1&gt;과 같다'), 1);
  assert.equal(n('&lt;별지서식 제5호&gt;를 작성'), 1);
  assert.equal(n('＜별표 제1호＞에 따른다'), 1);
  assert.equal(n('[별지 제5호 서식]'), 1);
  assert.equal(n('「다른 규정」 &lt;별표 1&gt;'), 0);
  assert.equal(n('&lt;별표 9&gt;'), 0);
  assert.equal(n('&lt;별표 1] 짝이 다름'), 0);
});
test('표의 칸 이름으로만 있는 값은 어느 별표인지 찾아 준다', () => {
  const arts = { appendix: [
    { id: '별표 제2호', head: '', body: '교육훈련 여비\n일 비 지급은 2만원' },
    { id: '별표 제1호', head: '', body: '국내여비표\n(단위 : 원)\n구분 | 일비 (1일당) | 식비\n원장 | 25,000 | 25,000' },
    { id: '별지 제6호', head: '', body: '정산서\n일비 | 1' }, { id: '별표 제3호', head: '', body: '위임전결 1' }] };
  const f = new Function('_raArts', 'raArr', fn(js, 'raAppxHas') + '\nreturn raAppxHas;')(arts, x => x || []);
  assert.deepEqual(f('일비').map(x => [x.id, x.name]), [['별표 제1호', '국내여비표'], ['별표 제2호', '교육훈련 여비']]);
  assert.deepEqual(f('없는말'), []);
});
test('“제N조 뒤에 ○○ 신설” 요청을 읽는다', () => {
  const f = new Function(fn(js, 'raInsReq') + fn(js, 'raInsNo') + '\nreturn {raInsReq,raInsNo};')();
  const q = s => { const x = f.raInsReq(s); return x && [x.base, x.sub, x.title]; };
  assert.deepEqual(q('인사규정 제5조 뒤에 재택근무 조항을 신설해줘'), [5, 0, '재택근무']);
  assert.deepEqual(q('제7조의2 다음에 유연근무제에 관한 조문을 추가해 주세요'), [7, 2, '유연근무제']);
  assert.deepEqual(q('제5조 뒤에 새 조항을 신설'), [5, 0, '']);
  assert.equal(q('제5조의 15일을 20일로 바꿔줘'), null);
  assert.equal(q('제5조 제2항 뒤에 단서를 추가'), null);
  assert.equal(q('재택근무 지침을 새로 만들어줘'), null);
  assert.equal(f.raInsNo(5, 0, new Set(['5', '5의2'])), '5의3');
});
test('별표 표: 옆으로 합친 머리 칸은 한 칸으로 그린다', () => {
  const f = new Function('escHtml', fn(html, '_annexMdHtml') + '\nreturn _annexMdHtml;')(x => x);
  const h = f('| 구분 | 운임 |  |  | 일비 |\n|---|---|---|---|---|\n| 원장 | 실비 |  | 1등 | 25,000 |', '');
  assert.match(h, /<th colspan="3">운임<\/th><th>일비<\/th>/);
  assert.equal((h.match(/<td[ >]/g) || []).length, 5);
});
// 숫자·날짜 표시 — 금액은 통째로 밑줄, 해가 바뀐 날짜는 연도까지
{ const pick=n=>js.match(new RegExp(`function ${n}\\([^\\n]*\\n`))[0];
  test('천 단위 쉼표가 든 금액은 한 낱말로 견준다',()=>{ const tok=new Function(pick('raTok')+'return raTok;')();
    assert.deepEqual(tok('일비 25,000원, 식비'),['일비',' ','25,000원',',',' ','식비']);
    assert.deepEqual(tok('1,234,500'),['1,234,500']); assert.deepEqual(tok('제1호,제2호'),['제1호',',','제2호']); assert.deepEqual(tok('1,2호'),['1',',','2호']); });
  test('올해가 아닌 날짜에는 연도를 붙인다',()=>{ const md=new Function('raDt',pick('raMd')+'return raMd;')(x=>new Date(x+'T00:00:00')), y=new Date().getFullYear();
    assert.match(md(`${y}-02-03`),/^2\.3\(/); assert.match(md(`${y+1}-02-03`),new RegExp(`^${y+1}\\.2\\.3\\(`)); }); }
