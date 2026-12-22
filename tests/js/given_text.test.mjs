// 고칠 글을 적어 준 지시 — “제5조를 다음과 같이 바꿔줘: …”·“○○ 조항을 신설해줘: …”는 그 글을 그대로 넣는다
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
const A0=[['1','목적','이 규정은 인사를 정한다.'],['5','채용','① 채용은 공고 후 14일이 지나야 한다.\n② 채용은 원장이 정한다.'],['6','수습','수습기간은 3개월로 한다.'],['7','삭제','삭제']];
test('조 전체를 적어 준 글로',()=>{ const a=run('인사규정 제6조를 다음과 같이 바꿔줘: 수습기간은 6개월로 한다.'); assert.equal(a.r.n,1); assert.equal(a.c('6').body,'수습기간은 6개월로 한다.'); });
test('글 속의 날짜·낱말을 지시로 읽지 않는다',()=>{ const a=run('제6조를 아래와 같이 개정해줘: 수습기간은 2027년 1월 1일부터 시행하는 기준에 따르며 제1조를 삭제하지 아니한다.'); assert.match(a.c('6').body,/^수습기간은 2027년/); assert.equal(a.M.changes.length,1); assert.ok(!a.M.effective); });
test('조 머리(제목)까지 붙여 넣으면 제목도 바꾼다',()=>{ const a=run('제6조를 다음과 같이 변경해줘\n제6조(수습 및 시용) 수습기간은 6개월로 한다.'); assert.equal(a.c('6').title,'수습 및 시용'); assert.equal(a.c('6').body,'수습기간은 6개월로 한다.'); });
test('따옴표로 적은 문장',()=>{ assert.equal(run('제6조를 “수습기간은 6개월로 한다.”로 바꿔줘').c('6').body,'수습기간은 6개월로 한다.'); });
test('항이 줄면 알린다',()=>{ const a=run('제5조를 다음과 같이 바꿔줘: 직원은 공개경쟁으로 채용한다.'); assert.equal(a.c('5').body,'직원은 공개경쟁으로 채용한다.'); assert.match(a.M.valNote,/항이 2개 있었는데/); assert.match(a.r.warn,/현행 항 2개/); });
test('항만 짚으면 그 항만',()=>{ const a=run('제5조제2항을 바꿔줘: 채용은 인사위원회가 심의한다.'); assert.match(a.c('5').body,/① 채용은 공고 후 14일이 지나야 한다\.\n② 채용은 인사위원회가 심의한다\./); });
test('없는 조·삭제된 조',()=>{ assert.match(run('제99조를 다음과 같이 바꿔줘: 직원은 채용한다.').r.delMiss,/제99조는 현행 「인사규정」에 없습니다/); assert.match(run('제7조를 다음과 같이 바꿔줘: 직원은 채용한다.').r.delMiss,/삭제된 자리/); });
test('새 조와 그 내용',()=>{ const a=run('인사규정에 재택근무 조항을 신설해줘: 직원은 주 2회까지 재택근무를 할 수 있다.'), c=a.M.changes.find(x=>x.type==='insert'); assert.equal(c.title,'재택근무'); assert.equal(c.body,'직원은 주 2회까지 재택근무를 할 수 있다.'); assert.equal(a.r.ins,undefined); assert.doesNotMatch(a.M.valNote,/비워 두/); });
test('자리를 정한 새 조',()=>{ const a=run('제6조 다음에 전보 조항을 추가해줘: 직원의 전보는 2년마다 한다.'); assert.equal(a.c('6의2').body,'직원의 전보는 2년마다 한다.'); });
test('글이 아닌 콜론은 그대로 둔다',()=>{ const a=run('인사규정 제6조 수습기간을 6개월로 바꿔줘'); assert.match(a.c('6').body,/6개월로 한다/); assert.equal(a.r.n,1); });
test('한 줄로 붙여 쓴 항은 줄을 나눈다',()=>{ assert.equal(run('제5조를 다음과 같이 바꿔줘: ① 채용은 공고한다. ② 채용은 이사장이 정한다.').c('5').body,'① 채용은 공고한다.\n② 채용은 이사장이 정한다.'); });
test('꾸미는 말을 붙인 구절로 바꾸기',()=>{ const a=run('배우자를 사실혼 배우자로 바꿔줘',[['7','경조','배우자의 사망에 휴가를 준다.']]); assert.match(a.c('7').body,/^사실혼 배우자의 사망/); });
test('“새 …”는 바꿀 말이 아니다',()=>{ const a=run('배우자를 새로운 배우자로 바꿔줘',[['7','경조','배우자의 사망에 휴가를 준다.']]); assert.ok(!/새로운/.test((a.c('7')||{}).body||'')); });
