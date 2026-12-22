// “위원장을 부원장에서 외부위원으로” — “위원장”이란 낱말이 아니라 위원장을 정한 문장의 “부원장”만 바꾼다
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
const A0=[['12','승진','위원장은 부원장이 되고, 위원은 부서장으로 한다.'],
  ['39','인사위원회','① 인사위원회를 둔다.\n② 위원장은 부원장으로 하고, 부원장은 회의를 소집한다.'],['50','결재','부원장은 결재한다.']];
test('위원회 이름으로 조를 가린다',()=>{ const a=run('인사규정의 인사위원회 위원장을 부원장에서 외부위원으로 바꿔줘'); assert.equal(a.M.changes.length,1); assert.match(a.c('39').body,/위원장은 외부위원으로 하고, 부원장은 회의를/); });
test('조사를 새 낱말에 맞춘다',()=>{ const a=run('제12조의 위원장을 부원장에서 총괄이사로 바꿔줘'); assert.match(a.c('12').body,/위원장은 총괄이사가 되고/); });
test('여러 곳이면 고르지 않고 알린다',()=>{ const a=run('위원장을 부원장에서 외부위원으로 바꿔줘'); assert.ok(!a.M.changes.some(x=>/외부위원/.test(x.body))); assert.match(a.r.delMiss,/제12조\(승진\), 제39조/); });
test('없는 짝이면 낱말을 바꾸지 않는다',()=>{ const a=run('위원장을 감사에서 외부위원으로 바꿔줘'); assert.ok(!a.M.changes.some(x=>/외부위원/.test(x.body))); assert.match(a.r.delMiss,/정한 문장이 없어/); });
