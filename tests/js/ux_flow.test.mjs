// 화면 흐름: 여러 낱말로 찾은 뒤 전문 안 찾기, 에이전트 결론(바뀐 내용·확인할 일), 별표만 고친 개정 규모
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
const html = fs.readFileSync(new URL('../../index.html', import.meta.url), 'utf8');
const js = fs.readFileSync(new URL('../../assets/reg_agent.js', import.meta.url), 'utf8');
const fn = (s, n) => { const i = s.indexOf('\nfunction ' + n + '('); assert.ok(i >= 0, n); return s.slice(i, s.indexOf('\n}', i) + 2); };

test('문서 안 찾기: 통째로 없으면 검색처럼 낱말로 나눈다', () => {
  const f = new Function('_rnorm', fn(html, '_wsFindTerms') + '\nreturn _wsFindTerms;')(s => String(s || '').replace(/\s/g, ''));
  const t = '제2조(여비의 종류) 여비는 운임·일비로 한다. 제15조(일비의 지급)';
  assert.deepEqual(f('여비 일비', t, '여비규정'), ['여비', '일비']);
  assert.deepEqual(f('여비의 종류', t, '여비규정'), ['여비의 종류'], '통째로 있으면 그대로');
  assert.deepEqual(f('여비규정 제15조', t + ' 여비규정', '여비규정'), ['제15조'], '규정 이름은 뺀다');
  assert.deepEqual(f('일비는 얼마', t, '여비규정', { q: '일비는 얼마', terms: ['일비'] }), ['일비'], '서버가 나눈 낱말');
  assert.deepEqual(f('없는말임', t, '여비규정'), ['없는말임']);
  assert.deepEqual(f(' ', t, '여비규정'), []);
});

const out = (G) => new Function('RA', `const RA_VR=' | ',RA_MODE_L={amend:'개정'},RA_AG_ST={run:['진행 중','run'],ok:['완료','ok'],warn:['확인 필요','warn'],err:['중단','err'],skip:['건너뜀','skip']};
  const _e=x=>String(x), raIc=()=>'', raLbl=x=>x, raArr=x=>Array.isArray(x)?x:[], raActs=raArr, raStack=()=>'<stack>', raAgDiff=()=>RA.agent.done?'<diff>':'', raSec=(n,t,s,b)=>b;` + fn(js, 'raAgentOut') + '\nreturn raAgentOut();')({ agent: G });
const G = { req: '일비', plan: { mode: 'amend', articles: [] }, chg: ['별표 2 25,000 → 30,000'], done: { title: '준비됐습니다', sub: '', acts: [] },
  steps: [{ t: '수치 반영', st: 'ok', d: '' }, { t: '심의 사전검토', st: 'warn', d: '확인 필요 5' }] };
test('에이전트 결론: 바뀐 내용·확인할 일이 단계 기록보다 앞에 오고 기록은 접힌다', () => {
  const h = out(G);
  assert.ok(h.indexOf('25,000 → 30,000') < h.indexOf('확인할 일 1가지') && h.indexOf('확인할 일 1가지') < h.indexOf('<diff>') && h.indexOf('<diff>') < h.indexOf('<details'));
  assert.doesNotMatch(h, /<details[^>]* open/);
});
test('에이전트 결론: 실행 중이거나 멈춘 단계가 있으면 기록을 펼쳐 보인다', () => {
  assert.doesNotMatch(out({ ...G, done: null, running: true }), /<details|확인할 일/);
  assert.doesNotMatch(out({ ...G, steps: [...G.steps, { t: 'x', st: 'err', d: '' }] }), /<details/);
});
test('심의 사전검토에 확인 필요가 있으면 완료로 표시하지 않는다', () => {
  assert.match(js, /n\('warn'\)\|\|n\('check'\)\?'warn':'ok'/);
});
test('개정 규모: 별표만 고쳐도 0% 로만 보이지 않게 별표 건수를 센다', () => {
  const f = new Function('RA', '_raArts', 'raEffChanges', 'raEffAppx', fn(js, 'raAmendScale') + '\nreturn raAmendScale();');
  const s = f({ amend: {} }, { articles: [{}, {}, {}, {}] }, () => [], () => [{}]);
  assert.deepEqual([s.n, s.nx, s.total, s.full], [0, 1, 4, false]);
});
test('에이전트 메뉴 주소: ?tab= 은 /agent 에서만 읽는다', () => {
  const f = (path, search) => new Function('_locPath', 'location', fn(html, '_agentUrlTab') + '\nreturn _agentUrlTab();')(() => path, { search });
  assert.equal(f('/agent', '?tab=amend'), 'amend');
  assert.equal(f('/', '?tab=amend'), '');
  assert.equal(f('/agent', '?tab=<b>'), '');
});
test('에이전트: 지시 칸이 처음 안내보다 앞에 오고, 안내는 접힌 한 줄이다', () => {
  const v = fn(js, 'raAgentView');
  assert.ok(v.indexOf('id="raAgIn"') < v.indexOf('raIntroView()'));
  assert.match(fn(js, 'raIntroView'), /<details class="ra-det ra-fold ra-intro">/);
});
