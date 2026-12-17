// 전체 점검(4차)에서 고친 조회 화면 결함의 회귀 테스트
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const html=fs.readFileSync(new URL('../../index.html',import.meta.url),'utf8');
const take=(from,to)=>{ const a=html.indexOf(from),b=html.indexOf(to,a); assert.ok(a>=0&&b>a,from); return html.slice(a,b); };

test('highlightKwsSafe: 뒤 낱말이 앞서 넣은 mark 태그나 엔티티 속을 감싸지 않는다',()=>{
  const ctx=vm.createContext({});
  vm.runInContext(take('function escHtml(s){','\n}')+'\n}\n'+take('function escRegex(s)','\n')+'\n'+take('function highlightKwsSafe(','\n}\n')+'\n}',ctx);
  const out=ctx.highlightKwsSafe('출장 여비는 2급 A&amp;B 기준',['여비','2','amp']);
  assert.equal(out.replace(/<mark[^>]*>|<\/mark>/g,''),'출장 여비는 2급 A&amp;B 기준');
  assert.equal((out.match(/<mark /g)||[]).length,2);
});

test('applyXref: 다른 법령 인용 뒤 문장이 이어지면 이 규정의 조문으로 잇는다',()=>{
  const ctx=vm.createContext({console,_regNameAlt:null,_regNames:null,_regNameOrig:new Map(),_regMeta:new Map(),_rnorm:s=>String(s||'').replace(/\s+/g,'')});
  vm.runInContext(take('function _implicitLawAbbrevs(','function _isScrollBox(')+'\n'+take('function escHtml(s){','\n}')+'\n}',ctx);
  const refs=s=>[...ctx.applyXref(s,'취업규칙').matchAll(/<span class="art-xref"([^>]*)>/g)].map(m=>[(m[1].match(/data-artno="([^"]*)"/)||[])[1],(m[1].match(/data-reflaw="([^"]*)"/)||[])[1]||'']);
  assert.deepEqual(refs('「근로기준법」 제60조에도 불구하고 제15조에 따른 휴가는 따로 정한다.'),[['60','근로기준법'],['15','']]);
  assert.deepEqual(refs('「근로기준법」 제60조 및 제61조에 따른다.'),[['60','근로기준법'],['61','근로기준법']]);
  assert.deepEqual(refs('「근로기준법」 제60조부터 제62조까지, 제74조에 따르되 제9조는 그러하지 아니하다.').map(x=>x[1]),['근로기준법','근로기준법','근로기준법','']);
});
