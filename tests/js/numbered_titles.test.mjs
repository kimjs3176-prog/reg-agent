// 규정명에 분류 번호를 붙이는 기관 — “606. 급여규정”·“인사규정(3100)”. 본문은 번호 없이 인용한다
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const html=fs.readFileSync(new URL('../../index.html',import.meta.url),'utf8');
const fn=n=>{ const i=html.search(new RegExp(`\\n(?:async )?function ${n}\\(`)); assert.ok(i>0,n); return html.slice(i,html.indexOf('\n}\n',i)+3); };
const line=re=>{ const m=html.match(re); assert.ok(m,String(re)); return m[0]; };
async function load(titles){
  const c={Map,Set,fetch:async()=>({ok:true,json:async()=>({names:titles.map(title=>({title}))})})}; vm.createContext(c);
  vm.runInContext(['let _regNames=null,_regNameOrig=new Map(),_regMeta=new Map(),_regNameAlt=null,_regNamesP=null;',line(/const _rnorm=.*;\n/),line(/const _rplain=.*;\n/),
    ...['_buildRegNameAlt','loadRegNames','matchInternalRule','_isUnlistedRule'].map(fn),'globalThis.alt=()=>_regNameAlt;'].join('\n'),c);
  await c.loadRegNames(); return c; }

test('번호를 뗀 이름으로 우리 내규를 찾는다',async()=>{
  const c=await load(['인사규정(3100)','인사규정시행세칙(3110)','606. 급여규정','여비규정']);
  assert.equal(c.matchInternalRule('인사규정'),'인사규정(3100)'); assert.equal(c.matchInternalRule('인사규정 시행세칙'),'인사규정시행세칙(3110)');
  assert.equal(c.matchInternalRule('급여규정'),'606. 급여규정'); assert.equal(c.matchInternalRule('여비규정'),'여비규정'); assert.equal(c.matchInternalRule('근로기준법'),null);
  assert.equal([...'인사규정 제5조와 급여규정 제2조'.match(c.alt())].join(),'인사규정,급여규정');
});
test('번호만 다른 같은 이름은 정하지 않는다',async()=>{ const c=await load(['보수규정(3100)','보수규정(3200)']); assert.equal(c.matchInternalRule('보수규정'),null); });
test('공시 목록에 없는 하위 내규',async()=>{
  const c=await load(['606. 급여규정','인사규정(3100)','인사규정시행세칙(3110)']);
  assert.equal(c._isUnlistedRule('급여규정 시행세칙'),true); assert.equal(c._isUnlistedRule('인사규정 시행세칙'),false);
  assert.equal(c._isUnlistedRule('급여규정'),false); assert.equal(c._isUnlistedRule('공무원 여비 규정 시행규칙'),false); assert.equal(c._isUnlistedRule('근로기준법 시행규칙'),false);
});
