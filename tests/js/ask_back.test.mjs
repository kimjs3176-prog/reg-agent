// 모호한 지시 되묻기: 후보 조문·고칠 방법 → 분명한 지시문, 고른 자리만 바꾸기
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const src=fs.readFileSync(new URL('../../assets/reg_agent.js',import.meta.url),'utf8');
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
const BODY='①휴가는 1년 미만이면 1일, 1년 이상이면 15일을 준다. <개정 2020년 1월 1일>\n②기간은 1월 1일부터 센다. 비율은 10분의 3을 넘지 못한다.\n1. 신청서\n2. 증빙서류\n3. 삭제';
function load(q='휴가 확대',body=BODY,appx=[]){
  const c={console,Date,Math,JSON,setTimeout,clearTimeout,localStorage:{getItem:()=>null,setItem(){},removeItem(){}},sessionStorage:{getItem:()=>null,setItem(){}},
    document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],title:''},window:{scrollY:0,scrollTo(){}},
    escHtml:esc,argAttr:s=>String(s),getAiSettings:()=>({}),_toast(){},_copyText(){},openAiModal(){},confirm:()=>true};
  vm.createContext(c); vm.runInContext(src+'\n;globalThis.__RA=()=>RA; globalThis.__org=o=>{RA_ORG=o;}; globalThis.__arts=a=>{_raArts=a;};',c);
  c.__org({reg_word:"내규"}); c.__arts({title:'복무규정',appendix:[],articles:[{no:'17',title:'휴가',body,chapter:'',deleted:false}]});
  const S={q,c:[{slug:'s',reg:'복무규정',no:'17',title:'휴가',body,key:'',appx}],i:0,v:-1,neu:'',del:[],a:'',b:'',k:''};
  c.__RA().agent.ask=S; Object.assign(c.__RA().amend,{title:'복무규정',changes:[],sel:{},appx:[]}); return {c,S}; }
test('값: 개정 이력과 날짜는 빼고, 같은 값도 자리마다 따로 보인다',()=>{ const {c,S}=load();
  assert.equal(c.raAskVals(S.c[0]).map(v=>v.at+' '+v.t).join('|'),'제17조제1항 1년|제17조제1항 1일|제17조제1항 1년|제17조제1항 15일|제17조제2항 10분의 3'); });
test('같은 값이 여러 번 나와도 고른 자리만 바뀐다',()=>{ const {c,S}=load(); const v=c.raAskVals(S.c[0])[2], A=c.__RA().amend;
  const r=c.raAskPut(A,{reg:'복무규정',no:'17',at:v.at,i:v.i,len:v.len,raw:v.t,t:v.t,neu:'2년'});
  assert.equal(r.notes[0],'제17조제1항 1년 → 2년'); assert.match(A.changes[0].body,/^①휴가는 1년 미만이면 1일, 2년 이상이면/);
  assert.equal(c.raAskPut(A,{reg:'복무규정',no:'17',i:0,len:2,raw:'없음',t:'x',neu:'y'}),null,'본문이 달라졌으면 손대지 않는다'); assert.equal(c.raAskPut(A,null),null); });
test('새 값에 맞춰 뒤 조사를 고친다',()=>{ const {c}=load(); assert.equal(c.raPutAt('10분의 3을 넘지',0,6,'10분의 5'),'10분의 5를 넘지'); assert.equal(c.raPutAt('3만원이상',0,3,'5만원'),'5만원이상'); });
test('고른 것을 분명한 지시문으로 만든다',()=>{ const {c,S}=load();
  Object.assign(S,{k:'val',v:3}); assert.equal(c.raAskReq(S),'','새 값이 없으면 실행하지 않는다'); S.neu='15일'; assert.equal(c.raAskReq(S),'','같은 값');
  S.neu='20일'; assert.equal(c.raAskReq(S),'「복무규정」 제17조제1항의 15일을 20일로 바꿔줘');
  Object.assign(S,{k:'del',del:['제17조제2항제2호','제17조제2항제1호']}); assert.equal(c.raAskReq(S),'「복무규정」 제17조제2항제1호 삭제, 제17조제2항제2호 삭제');
  S.del.push('제17조제2항'); assert.equal(c.raAskReq(S),'「복무규정」 제17조제2항 삭제');
  S.del=['all']; assert.equal(c.raAskReq(S),'「복무규정」 제17조 삭제');
  Object.assign(S,{k:'rep',a:'신청서',b:'요청서'}); assert.equal(c.raAskReq(S),'「복무규정」 제17조의 “신청서”를 “요청서”로 바꿔줘'); S.a='없는말'; assert.equal(c.raAskReq(S),''); });
test('말투에 맞는 방법을 먼저 보인다',()=>{ const k=(q,b,x)=>{ const {c,S}=load(q,b,x); return c.raAskKind(S); };
  assert.equal(k('당직수당 폐지'),'del'); assert.equal(k('신청 절차 간소화'),'del'); assert.equal(k('휴가 확대'),'val'); assert.equal(k('휴가 기간 줄여줘'),'val');
  assert.equal(k('용어 정비'),'rep'); assert.equal(k('현행화','글만 있다.'),'own'); assert.equal(k('일비 올려줘','별표 2에 따른다.',['별표 2']),'val'); });
test('카드: 삭제된 호는 빼고, 원문은 태그가 되지 않으며, 되묻는 동안 아래 막대를 숨긴다',()=>{ const {c,S}=load('폐지','①<img src=x> 가\n1. 나\n2. 삭제'); S.k='del';
  const h=c.raAskView(); assert.ok(!h.includes('<img')); assert.ok(h.includes('제1항제1호')&&!h.includes('제1항제2호')); assert.ok(h.includes(' disabled>개정안 만들기'));
  c.__RA().tab='agent'; assert.equal(c.raNextModel(),null); });
