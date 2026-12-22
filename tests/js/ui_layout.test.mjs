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
