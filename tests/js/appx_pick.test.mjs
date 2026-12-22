// 값 없이 별표만 짚은 지시, 띄어 쓴 구절로 바꾸는 지시
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const src=fs.readFileSync(new URL('../../assets/reg_agent.js',import.meta.url),'utf8');
function run(q,arts=[['5','여비','여비는 별표 1과 같다. 배우자를 포함한다.']],appx=[['별표 1','여비 지급표\n구분 | 일비\n직원 | 20,000원'],['별표 2','정원표\n구분 | 정원\n직원 | 5명']],title='여비규정'){
  const c={console,Date,Math,JSON,setTimeout,clearTimeout,localStorage:{getItem:()=>null,setItem(){},removeItem(){}},sessionStorage:{getItem:()=>null,setItem(){}},
    document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],title:''},window:{scrollY:0,scrollTo(){}},
    escHtml:s=>String(s),argAttr:s=>String(s),getAiSettings:()=>({}),_toast(){},_copyText(){},openAiModal(){},confirm:()=>true};
  vm.createContext(c); vm.runInContext(src+'\n;globalThis.__RA=()=>RA; globalThis.__arts=a=>{_raArts=a;}; raRerender=()=>{}; globalThis.__org=o=>{RA_ORG=o;};',c);
  c.__org(JSON.parse(fs.readFileSync(new URL('../../org_config.json',import.meta.url),'utf8')));
  const M=c.__RA().amend; Object.assign(M,{title,slug:title,changes:[],appx:[],mv:{},sel:{},selx:{},purpose:''});
  c.__arts({title,appendix:appx.map(([id,body])=>({id,head:id,body})),articles:arts.map(([no,title,body])=>({no,title,body,chapter:'',deleted:false}))});
  return {r:c.raRuleApply(M,q),M}; }
test('짚은 별표를 담는다',()=>{ const a=run('여비규정 별표 1 개정해줘'); assert.deepEqual([...a.M.appx].map(x=>x.id),['별표 1']); assert.equal(a.r.xpick,'별표 1'); assert.match(a.r.delMiss,/별표 1\(여비 지급표\)/); });
test('없는 별표는 있는 별표를 알려 준다',()=>{ const a=run('여비규정 별표 9 개정해줘'); assert.equal(a.M.appx.length,0); assert.match(a.r.delMiss,/별표 9는 현행 「여비규정」에 없습니다.*별표 1\(여비 지급표\), 별표 2\(정원표\)/); });
test('별표를 전부 삭제 — 번호가 없으면 지우지 않는다',()=>{ const a=run('여비규정 별표를 삭제해줘'); assert.ok(!a.M.appx.some(x=>x.type==='delete')); assert.match(a.r.delMiss,/번호가 없어 지우지 않았습니다/); });
test('별표가 없는 내규',()=>{ assert.match(run('별표 1 개정해줘',undefined,[]).r.delMiss,/별표가 없습니다/); });
test('띄어 쓴 구절로 바꾼다',()=>{ const a=run('여비규정에서 배우자를 배우자 및 직계존비속으로 바꿔줘'); assert.match(a.M.changes.find(x=>x.no==='5').body,/배우자 및 직계존비속을 포함한다/); });
test('방향을 말한 지시는 낱말 바꾸기가 아니다',()=>{ const a=run('배우자를 직원과 같은 기준으로 바꿔줘'); assert.ok(!a.M.changes.some(x=>/같은 기준을/.test(x.body))); });
test('번호 없는 별표 하나뿐이면 별표 1로 불러도, 삭제하라 해도 그 별표다',()=>{ const X=[['별표','휴가 일수표\n구분 | 일수\n결혼 | 5일']]; assert.equal(run('별표 1 개정해줘',undefined,X).r.xpick,'별표'); assert.equal(run('여비규정 별표를 전부 삭제해줘',undefined,X).M.appx[0].type,'delete'); });
