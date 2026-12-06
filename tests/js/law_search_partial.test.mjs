import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const html = fs.readFileSync(new URL('../../index.html', import.meta.url), 'utf8');
const snippet = (first, last) => {
  const start = html.indexOf(first);
  const end = html.indexOf(last, start);
  assert.ok(start >= 0 && end > start);
  return html.slice(start, end);
};

function loadLawUI(payload) {
  const urls = [], statuses = [], renders = [], caches = [], empty = [];
  const els = Object.fromEntries(['results', 'internalResults', 'crossLawSlot'].map(id => [id, {innerHTML: ''}]));
  const ctx = vm.createContext({
    document: { getElementById: id => els[id] }, _searchSeq: 2, mode: 'internal',
    _intWithLaw: () => true, _lawWithInt: () => false, _lawCrossOffHtml: () => '',
    _looksLikeSentence: () => false, _lawSearchKw: (d, q) => q, _lawSearchStatus: () => '',
    _cacheGet: () => null, _cacheSet: (key, value) => caches.push(key),
    _sfetch: async url => { urls.push(url); return { json: async () => payload }; },
    setStatus: text => statuses.push(text), renderRegCards: laws => renders.push(laws),
    renderEmpty: text => empty.push(text), addRecent() {}, updateSplitLayout() {},
    crossLoadingHtml: () => '', buildRegCards: () => '', _artFoldAll() {},
    escHtml: s => String(s).replaceAll('&', '&amp;').replaceAll('<', '&lt;'),
  });
  vm.runInContext(
    snippet('async function doSearchLaw(', 'const _LAW_INT_KEY') +
    snippet('function _fetchLawSearch(', '// 조문 검색 응답(mode)별') +
    snippet('async function _intLoadCrossLaw(', 'async function renderRelatedLaws('),
    ctx,
  );
  return { ctx, els, urls, statuses, renders, caches, empty };
}

test('법령 단독·내규 교차 검색은 각각 한 번만 호출하고 누락을 알린다', async () => {
  const h = loadLawUI({ success: true, laws: [{법령명한글: '가상법'}], degraded: true });
  await h.ctx.doSearchLaw('가상법', 2);
  assert.equal(h.urls.length, 1);
  assert.equal(h.renders.length, 1);
  assert.match(h.statuses.at(-1), /일부 법령을 확인하지 못했습니다/);
  assert.deepEqual(h.caches, []);
  await h.ctx._intLoadCrossLaw('가상법', 2);
  assert.equal(h.urls.length, 2);
  assert.equal(h.urls[0], h.urls[1]);
  assert.doesNotMatch(h.urls[0], /scope/);
  assert.match(h.els.crossLawSlot.innerHTML, /일부 법령을 확인하지 못했습니다/);
});

test('장애로 빈 결과는 정상 0건으로 보이지 않고 완전한 결과만 저장한다', async () => {
  const broken = loadLawUI({ success: true, laws: [], truncated: true });
  await broken.ctx.doSearchLaw('가상법', 2);
  await broken.ctx._intLoadCrossLaw('가상법', 2);
  assert.match(broken.empty[0], /검색을 끝내지 못했습니다/);
  assert.match(broken.els.crossLawSlot.innerHTML, /확인하지 못했습니다/);
  const good = loadLawUI({ success: true, laws: [{법령명한글: '가상법'}] });
  await good.ctx.doSearchLaw('가상법', 2);
  assert.deepEqual(good.caches, ['article:가상법']);
  assert.doesNotMatch(good.statuses.at(-1), /확인하지 못했습니다/);
});

test('불완전한 조문 전문에는 이스케이프한 안내를 표시한다', () => {
  const { ctx } = loadLawUI({});
  assert.match(ctx._lawDocNoticeHtml(ctx._lawDocNotice({ complete: false, message: '<미확인>' })),
    /일부 조문만 표시.*&lt;미확인>/);
  assert.equal(ctx._lawDocNoticeHtml(ctx._lawDocNotice({ complete: true })), '');
});
