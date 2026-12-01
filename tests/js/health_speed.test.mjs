// 규정 건강검진 화면 — 오래 걸릴 때 안내·기다림 한도·다시 시도 (node --test tests/js)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const cfg = JSON.parse(fs.readFileSync(path.join(root, 'org_config.json'), 'utf8'));

function load(fetchImpl, box) {
  const ctx = {
    console, Date, Math, JSON, setTimeout, clearTimeout, setInterval, clearInterval, Promise, AbortController,
    fetch: fetchImpl,
    localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    sessionStorage: { getItem: () => null, setItem() {} },
    document: { getElementById: id => (id === 'raHealth' ? box : null), querySelector: () => null, querySelectorAll: () => [], title: '' },
    window: { scrollY: 0, scrollTo() {} },
    escHtml: s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;'),
    argAttr: s => String(s),
    getAiSettings: () => ({}), _toast() {}, _copyText() {}, openAiModal() {},
  };
  vm.createContext(ctx);
  const src = fs.readFileSync(path.join(root, 'assets/reg_agent.js'), 'utf8');
  vm.runInContext(src + '\n;globalThis.__setOrg=o=>{RA_ORG=o;};', ctx);
  ctx.__setOrg({ ...cfg, _count: 126 });
  return ctx;
}

test('5초가 지나면 걸린 시간과 “조금 더 걸립니다” 안내', () => {
  const c = load(() => new Promise(() => {}), null);
  const w = cfg.reg_word;
  assert.equal(c.raHealthWaitMsg(0, 126), `${w} 126건을 진단하는 중…`);
  assert.equal(c.raHealthWaitMsg(4, 126), `${w} 126건을 진단하는 중…`);
  const m = c.raHealthWaitMsg(7, 126);
  assert.ok(m.includes('7초') && m.includes('조금 더 걸립니다'), m);
});

test('서버가 답하지 않으면 한도에서 멈추고 실패로 돌려준다(끝없이 돌지 않음)', async () => {
  // 한도(40ms)보다 늦게 답하는 서버 — 화면은 기다리지 않고 실패로 돌려준다
  const slow = () => new Promise(res => setTimeout(() => res({ ok: true, status: 200, json: async () => ({ success: true }) }), 300));
  const c = load(slow, null);
  const t0 = Date.now();
  const d = await c.raHealthFetch({ law_info: {} }, 40);
  assert.equal(d.success, false);
  assert.equal(d.timeout, true);
  assert.ok(Date.now() - t0 < 2000);
});

test('진단이 실패하면 오류와 함께 다시 시도 버튼', async () => {
  const box = { innerHTML: '' };
  const c = load(() => Promise.reject(new Error('net')), box);
  await c.raHealthLoad();
  assert.ok(box.innerHTML.includes('ra-err'), box.innerHTML);
  assert.ok(box.innerHTML.includes('onclick="raHealthLoad()"') && box.innerHTML.includes('다시 시도'), box.innerHTML);
});

test('진단 기다림 한도는 서버 한도(60초)보다 길고 2분보다 짧다', () => {
  const c = load(() => new Promise(() => {}), null);
  const ms = vm.runInContext('RA_HEALTH_MS', c);
  assert.ok(ms > 60000 && ms < 120000, String(ms));
});
