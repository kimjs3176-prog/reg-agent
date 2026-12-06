import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const html = readFileSync(new URL('../../index.html', import.meta.url), 'utf8');
const code = html.slice(html.indexOf('async function _pcSave('), html.indexOf('// 이 PC 에 저장된 기관'));
const a = 'a'.repeat(64), b = 'b'.repeat(64);
const item = (key) => ({ k: key, d: 'data-' + key, s: a });
const page = (n, items, generation = a) => ({ success: true, org: 'C0001', v: 1, bundle_sha: generation, part: n, parts: 2, items });

function store(responses, old) {
  const calls = [], writes = [];
  const ctx = vm.createContext({
    _pcGet: async () => old,
    _pcPut: async (id, value) => { writes.push([id, value]); return true; },
    window: {},
    fetch: async (url) => {
      calls.push(url);
      const result = responses.shift();
      if (result instanceof Error) throw result;
      return { json: async () => result };
    },
    setTimeout: (fn) => fn(),
  });
  vm.runInContext(code, ctx);
  return { calls, writes, save: () => ctx._pcSave('C0001', 2, 'Test') };
}

test('a transient missing server is retried and a complete signed generation is stored once', async () => {
  const x = store([new Error('temporary'), page(0, [item('one')]), page(1, [item('two')])]);
  assert.equal(await x.save(), true);
  assert.equal(x.calls.length, 3);
  assert.equal(x.writes.length, 1);
  assert.equal(x.writes[0][1].bundle_sha, a);
  assert.deepEqual(Array.from(x.writes[0][1].items, (row) => row.k), ['one', 'two']);
});

test('a mixed, missing, malformed or duplicate part cannot replace a saved generation', async () => {
  for (const second of [
    page(1, [item('two')], b),
    page(1, []),
    page(1, [null]),
    page(1, [item('one')]),
    { ...page(1, [item('two')]), org: 'C9999' },
  ]) {
    const x = store([page(0, [item('one')]), second], { bundle_sha: b, items: [item('old'), item('older')] });
    assert.equal(await x.save(), false);
    assert.equal(x.writes.length, 0);
  }
});
