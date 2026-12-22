// 붙여 쓴 호·목(“1.경영목표”·“가.주관”), 억원 단위, 목 삭제
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const src=fs.readFileSync(new URL('../../assets/reg_agent.js',import.meta.url),'utf8');
function load(post){
  const store={};
  const ctx={console,Date,Math,JSON,setTimeout,clearTimeout,
    localStorage:{getItem:k=>store[k]??null,setItem:(k,v)=>{store[k]=String(v);},removeItem:k=>{delete store[k];}},
    sessionStorage:{getItem:()=>null,setItem(){}},
    document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],title:''},window:{scrollY:0,scrollTo(){}},
    escHtml:s=>String(s),argAttr:s=>String(s),getAiSettings:()=>({}),_toast(){},_copyText(){},openAiModal(){},confirm:()=>true};
  vm.createContext(ctx);
  vm.runInContext(src+'\n;globalThis.__RA=()=>RA; globalThis.__arts=a=>{_raArts=a;}; globalThis.__post=f=>{raPost=f;}; raRerender=()=>{}; globalThis.__org=o=>{RA_ORG=o;};',ctx);
  ctx.__org(JSON.parse(fs.readFileSync(new URL('../../org_config.json',import.meta.url),'utf8')));
  if(post) ctx.__post(post);
  return ctx;
}
const A=(no,title,body)=>({no,title,body,chapter:'',deleted:false});
const arts=()=>[A('5','심의','원장은 심의한다.'),A('7','지급','① 여비를 지급한다. 다만, 출장비는 제외한다.\n② 일비는 3만원으로 한다.'),A('8','정산','정산한다.'),A('9','환수','환수한다.')];
const setup=(c,list=arts(),changes=[])=>{ const M=c.__RA().amend; Object.assign(M,{title:'여비규정',slug:'여비규정',changes,appx:[],mv:{},sel:{},selx:{}}); c.__arts({title:'여비규정',articles:list,appendix:[]}); return M; };

const LIST=()=>[A('6','의결','① 다음 각 호를 의결한다.\n1.경영목표와예산\n2. 건당 30억원 이상인 부동산의 취득\n3.규정의 제정\n가.직제규정\n나.인사규정\n다.삭제\n② 그 밖의 사항은 따로 정한다.')];
const run=(q)=>{ const c=load(), M=setup(c,LIST()); M.title=M.slug='이사회규정'; const r=c.raRuleApply(M,q); return {c,M,r}; };

test('붙여 쓴 호·목도 단위로 나눈다',()=>{
  const c=load(); const us=c.raUnits(LIST()[0].body);
  assert.equal([...us].map(u=>`${u.lv}${u.h}.${u.ho}${u.mk}`).join(' '),'h1.0 ho1.1 ho1.2 ho1.3 mk1.3가 mk1.3나 mk1.3다 h2.0');
  assert.equal(c.raUBody(us[1]),'경영목표와예산'); assert.equal(c.raUBody(us[4]),'직제규정');
  assert.equal([...c.raUnits('① 요율은 다음과 같다.\n2.5퍼센트로 한다.')].length,1);          // 소수는 호가 아니다
});

test('억원 단위의 수치도 바꾼다',()=>{
  const {M,r}=run('이사회규정 제6조 제1항 제2호 30억원을 50억원으로'); assert.equal(r.n,1); assert.match(M.changes[0].body,/건당 50억원 이상/);
  const c=load(); assert.equal(c.raVqFmt(5e7,'3','억원'),'5,000만원'); assert.equal(c.raVqFmt(1.5e8,'3','억원'),'1.5억원'); assert.equal(c.raVqNum('5','백만원'),5000000);
});

test('목만 지우고, 이미 삭제된 자리는 그렇다고 알린다',()=>{
  const {M,r}=run('이사회규정 제6조 제1항 제3호 나목 삭제'); assert.equal(r.n,1);
  assert.match(M.changes[0].body,/\n가\.직제규정\n나\. 삭제\n다\.삭제\n② /);
  const b=run('이사회규정 제6조 제1항 제3호 다목 삭제'); assert.equal(b.r.n,0); assert.match(b.M.valNote,/제3호다목은 현행에서 이미 삭제된/); assert.equal(b.M.changes.length,0);
  const d=run('이사회규정 제6조 제1항 제3호 라목 삭제'); assert.equal(d.r.n,0); assert.match(d.M.valNote,/찾지 못해/);
  const h=run('이사회규정 제6조 제1항 제3호 삭제'); assert.match(h.M.changes[0].body,/\n3\. 삭제\n② /);              // 호를 지우면 그 목도 함께
});
