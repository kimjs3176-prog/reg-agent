// “직위해제 사유에 성비위를 추가해줘” — 사유를 늘어놓은 조의 끝에 호를 더하고, 문장은 짓지 않는다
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
const A0=[['3','인사위원회','위원회는 다음 각 호의 사항을 심의한다.\n1. 채용에 관한 사항\n2. 승진에 관한 사항'],
  ['32','직위해제','① 원장은 다음 각 호의 어느 하나에 해당하는 직원의 직위를 해제할 수 있다.\n1. 직무수행능력이 부족한 자\n2. 형사사건으로 기소된 자\n② 사유가 소멸되면 직위를 부여한다.']];
test('목록 끝에 호 자리를 만든다',()=>{ const a=run('인사규정 직위해제 사유에 성비위를 추가해줘'), b=a.c('32').body.split('\n'); assert.match(b[3],/^3\. ○○\(성비위에 관한/); assert.match(b[4],/^② 사유가/); assert.equal(a.r.insLb,'제32조제1항제3호'); });
test('낱말만 늘어놓은 목록이면 적은 말을 그대로',()=>{ const a=run('복리후생 항목에 건강검진을 추가해줘',[['5','복리후생','복리후생 항목은 다음 각 호와 같다.\n1. 학자금\n2. 체육시설\n3. 삭제']]); assert.match(a.c('5').body,/\n4\. 건강검진$/); assert.equal(a.r.ins,undefined); });
test('이미 있는 말',()=>{ const a=run('직위해제 사유에 형사사건을 추가해줘'); assert.equal(a.M.changes.length,0); assert.match(a.r.delMiss,/제2호에 이미 “형사사건”/); });
test('심의사항 목록에는 사유를 넣지 않는다',()=>{ const a=run('인사위원회 사유에 갑질을 추가해줘'); assert.ok(!a.M.changes.some(x=>/갑질/.test(x.body))); });
test('앞말이 다른 결격사유는 고르지 않는다',()=>{ const a=run('채용 결격사유에 스토킹범죄를 추가해줘',[['8','결격사유','다음 각 호의 어느 하나에 해당하는 사람은 옴부즈만이 될 수 없다.\n1. 의원\n2. 정당인']],'옴부즈만 운영지침'); assert.equal(a.M.changes.length,0); });
