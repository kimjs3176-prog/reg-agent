// 낱말 바꾸기로 잘못 읽어 내규 전체를 고치면 안 되는 지시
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
const A0=[['3','포상','포상은 심의를 거친다. 기간은 3개월로 한다.'],['4','승진','직원의 승진은 심의한다. 기간은 3개월로 한다.'],['5','삭제조','삭제']];
const same=(a,no)=>!a.c(no).no||a.c(no).body===A0.find(x=>x[0]===no)[2];
test('“서면으로 대체할 수 있게”는 낱말 바꾸기가 아니다',()=>{ const a=run('포상 심의를 서면으로 대체할 수 있게 해줘'); assert.ok(same(a,'3')&&same(a,'4')); });
test('“서면심의로 대체해줘”는 그대로 바꾼다',()=>{ const a=run('심의를 서면심의로 대체해줘'); assert.match(a.c('3').body,/서면심의를/); });
test('짚은 조가 삭제된 조면 다른 조를 바꾸지 않는다',()=>{ const a=run('인사규정 제5조의 직원을 임직원으로 바꿔줘'); assert.ok(same(a,'4')); assert.match(a.r.delMiss,/제5조는 현행/); });
test('내규 이름은 값의 이름이 아니다',()=>{ const a=run('인사규정에서 3개월을 6개월로 바꿔줘'); assert.ok(same(a,'3')&&same(a,'4')); assert.ok(!/“인사규정/.test(a.M.valNote)); assert.match(a.M.valNote,/3개월이 2곳/); });
