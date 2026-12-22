// 전체 점검(5차)에서 고친 제·개정 화면 결함의 회귀 테스트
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

test('조의 일부를 지우라는 말로 조 전체를 삭제하지 않는다',()=>{
  const c=load(); setup(c); const f=q=>[...c.raDelArts(q)].join();
  for(const q of ['제7조제2항을 삭제해줘','제7조제1항 단서를 삭제','제5조에서 ‘원장’을 삭제','제7조의 단서 삭제','제7조의 2항을 삭제','제7조를 삭제하지 말고 고쳐줘','제7조에서 제9조를 삭제']) assert.equal(f(q),'',q);
  assert.equal(f('제7조를 삭제해줘'),'7'); assert.equal(f('제7조(지급)는 전부 삭제'),'7');
  assert.equal(f('제7조와 제9조를 삭제해줘'),'7,9'); assert.equal(f('제7조부터 제9조까지 삭제').split(',').sort().join(),'7,8,9');
  assert.equal(f('제5조를 고치고 제9조를 삭제'),'9');
  const M=setup(c); assert.equal(c.raRuleApply(M,'제7조제2항을 삭제해줘'),null); assert.equal(M.changes.length,0);
  c.raRuleApply(M,'제7조와 제9조를 삭제해줘'); assert.equal(M.changes.filter(x=>x.type==='delete').map(x=>x.no).join(),'7,9');
});

test('고치면 왕복 검증 결과를 버리고, 길이가 같은 고침도 새 내용으로 본다',()=>{
  const c=load(); const M=setup(c,arts(),[{type:'modify',no:'8',title:'정산',body:'5만원 정산'}]);
  const s=c.raAmendSig(); M.rt={ok:true,diffs:[]}; M.changes[0].body='7만원 정산'; c.raDirty('amend');
  assert.equal(M.rt,null); assert.notEqual(c.raAmendSig(),s);
});

test('점검을 기다리는 동안 고치면 늦게 온 결과를 쓰지 않는다',async()=>{
  let done; const c=load(()=>new Promise(r=>{ done=r; })); const M=setup(c,arts(),[{type:'modify',no:'8',title:'정산',body:'가'}]);
  const p=c.raLint('amend'); M.changes[0].body='나'; c.raDirty('amend'); done({success:true,issues:[]}); await p;
  assert.ok(!M.lint);
});

test('표준 조문을 넣어도 부칙·별표가 남는다',()=>{
  const c=load(); const E=c.__RA().enact; E.title='드론 운영지침';
  E.draft={text:'제1조(목적) 정한다.\n\n부    칙\n이 지침은 2027년 3월 1일부터 시행한다.\n\n[별표 1] 드론 종류\n가. 소형',addenda:''};
  c.raClauseIns('enact',0);
  assert.match(E.draft.text,/2027년 3월 1일/); assert.match(E.draft.text,/\[별표 1\] 드론 종류\n가\. 소형/); assert.equal(c.raParse(E.draft.text).articles.length,2);
});

test('새 조가 인용한 조도 옮긴 번호로, 적용례는 실제로 바뀐 조로',()=>{
  const c=load(); let M=setup(c,[A('1','목적','목적'),A('9','나','나를 한다.')],[{type:'insert',no:'4의2',title:'신설',body:'제9조에 따른다.'}]); M.mv={'9':'8'};
  assert.equal(c.raEffAll().find(x=>x.no==='4의2').body,'제8조에 따른다.');
  M=setup(c,[A('2','정의','정의한다.'),A('5','지급','3만원')],[{type:'modify',no:'2',title:'정의',body:'정의한다.'},{type:'modify',no:'5',title:'지급',body:'5만원'}]);
  M.ab=null; c.raAb('amend').apply=true; assert.match(c.raAbBuild('amend'),/제5조의 개정규정은/);
});

test('제목 안의 괄호를 읽고, 제정 규정명으로 구분을 맞춘다',()=>{
  const c=load(); const p=c.raParse('제5조(위원회의 구성(등)) ① 7명');
  assert.equal(p.articles[0].title,'위원회의 구성(등)'); assert.equal(p.articles[0].body,'① 7명');
  c.__RA().enact.category='규칙'; c.raSet('enact.title','드론 운영지침'); assert.equal(c.__RA().enact.category,'지침');
});

test('에이전트로 새 내규를 고칠 때 앞 작업의 시행일이 남지 않는다',async()=>{
  const c=load(); setup(c); Object.assign(c.__RA().amend,{effective:'2030. 1. 1.',rt:{ok:true}});
  const s=src.slice(src.indexOf('async function raAgAmend('),src.indexOf('async function raAgEnact('));
  assert.match(s,/raAmendFresh\(/); c.raAmendFresh({slug:'x'}); assert.equal(c.__RA().amend.effective,''); assert.ok(!c.__RA().amend.rt);
});

test('용어 사전: 기다리는 동안 더 적으면 새 검색어의 결과만 그린다',async()=>{
  const asked=[], c=load(async(u,b)=>{ asked.push(b.q); if(b.q==='여') c.__RA().terms.q='여비'; return {success:true,q:b.q}; });
  c.__RA().tab='terms'; c.__RA().terms.q='여'; await c.raTermsLoad();
  assert.equal(asked.join(),'여,여비'); assert.equal(vm.runInContext('_raTerms.d.q',c),'여비');
});
