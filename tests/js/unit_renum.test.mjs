// “제3항을 제2항으로” — 그 조 안에서 번호만 당기고 다른 조의 인용은 바꾸지 않는다
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const src=fs.readFileSync(new URL('../../assets/reg_agent.js',import.meta.url),'utf8');
function run(q,arts=A0,title='인사규정'){
  const c={console,Date,Math,JSON,setTimeout,clearTimeout,localStorage:{getItem:()=>null,setItem(){},removeItem(){}},sessionStorage:{getItem:()=>null,setItem(){}},
    document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],title:''},window:{scrollY:0,scrollTo(){}},
    escHtml:s=>String(s),argAttr:s=>String(s),getAiSettings:()=>({}),_toast(){},_copyText(){},openAiModal(){},confirm:()=>true};
  vm.createContext(c); vm.runInContext(src+'\n;globalThis.__RA=()=>RA; globalThis.__arts=a=>{_raArts=a;}; raRerender=()=>{}; globalThis.__org=o=>{RA_ORG=o;};',c);
  c.__org(JSON.parse(fs.readFileSync(new URL('../../org_config.json',import.meta.url),'utf8')));
  const M=c.__RA().amend; Object.assign(M,{title,slug:title,changes:[],appx:[],mv:{},sel:{},selx:{},purpose:''});
  c.__arts({title,appendix:[],articles:arts.map(([no,title,body])=>({no,title,body,chapter:'',deleted:body==='삭제'}))});
  const r=c.raRuleApply(M,q); return {r,M,c:no=>M.changes.find(x=>x.no===no)||{}}; }
const A0=[['3','휴가','① 하나로 한다.\n② 둘로 한다.\n③ 셋으로 한다.\n④ 넷으로 한다.'],['9','준용','제3항을 준용한다.']];
test('지운 항 뒤의 번호를 당긴다',()=>{ const a=run('제3조제2항을 삭제하고 제3항을 제2항으로 바꿔줘'); assert.equal(a.c('3').body,'① 하나로 한다.\n② 셋으로 한다.\n③ 넷으로 한다.'); assert.ok(!a.c('9').no); assert.ok(!/당기지 않았/.test(a.M.valNote)); assert.match(a.M.valNote,/인용하는 다른 조/); });
test('조를 모르면 바꾸지 않는다',()=>{ const a=run('제3항을 제2항으로 바꿔줘'); assert.ok(!a.M.changes.some(x=>x.no==='9'&&!/제3항/.test(x.body))); assert.match(a.r.delMiss,/어느 조/); });
test('앞 항이 살아 있으면 바꾸지 않는다',()=>{ const a=run('제3조제3항을 제2항으로 바꿔줘'); assert.match(a.r.delMiss,/비어 있지 않아/); assert.equal(a.M.changes.length,0); });
test('장 제목은 본문의 “제목”을 바꾸지 않고 안내한다',()=>{ const a=run('제2장의 제목을 총칙으로 바꿔줘',[['5','문서','제목을 적는다.']]); assert.ok(!a.M.changes.some(x=>/총칙/.test(x.body))); assert.match(a.r.delMiss,/제2장의 제목을 “총칙”으로 한다/); });
