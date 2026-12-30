// 에이전트 결과의 ‘현행·개정안 비교’, 검색 결과 첫 항 모양, 업데이트 제목·설명, 기관 고르기 까닭
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const src=fs.readFileSync(new URL('../../assets/reg_agent.js',import.meta.url),'utf8');
const html=fs.readFileSync(new URL('../../index.html',import.meta.url),'utf8');
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
function diff(changes, appx=[]){
  const c={console,Date,Math,JSON,setTimeout,clearTimeout,localStorage:{getItem:()=>null,setItem(){},removeItem(){}},sessionStorage:{getItem:()=>null,setItem(){}},
    document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],title:''},window:{scrollY:0,scrollTo(){}},
    escHtml:esc,argAttr:s=>String(s),getAiSettings:()=>({}),_toast(){},_copyText(){},openAiModal(){},confirm:()=>true};
  vm.createContext(c); vm.runInContext(src+'\n;globalThis.__RA=()=>RA; globalThis.__arts=a=>{_raArts=a;};',c);
  const arts=['1','2','3','4','5'].map(no=>({no,title:'기준'+no,body:`①한도는 ${no}만원으로 한다.\n②그 밖의 사항은 따로 정한다.`,chapter:'',deleted:false}));
  c.__arts({title:'여비규정',articles:arts,appendix:[{id:'별표 1',head:'[별표 1]',body:'식비 | 25,000'}]});
  Object.assign(c.__RA().amend,{title:'여비규정',slug:'s1',changes,appx,mv:{},repeal:false});
  Object.assign(c.__RA().agent,{running:false,done:{title:'x',acts:[]},plan:{mode:'amend',reg:{slug:'s1'}}});
  return {c,h:c.raAgDiff()}; }
const mod=no=>({type:'modify',no,title:'기준'+no,body:`①한도는 ${no}0만원으로 한다.\n②그 밖의 사항은 따로 정한다.`});
test('고친 항만 현행·개정안으로 보이고 그대로인 항은 접는다',()=>{ const {h}=diff([mod('1')]);
  assert.match(h,/제1조\(기준1\)/); assert.match(h,/class="ra-d"/); assert.match(h,/class="ra-i"/);
  assert.ok(!h.includes('현행과 같음')&&!h.includes('그 밖의 사항')); assert.ok(!h.includes('모두 보기')); });
test('셋까지만 보이고 나머지 수를 알린다',()=>{ const {h}=diff(['1','2','3','4','5'].map(mod));
  assert.equal(h.split('ra-agd-i').length-1,3); assert.match(h,/나머지 2개까지 모두 보기/); });
test('별표만 고쳐도, 조를 지워도 보인다',()=>{
  assert.match(diff([],[{type:'modify',id:'별표 1',head:'[별표 1]',body:'식비 | 30,000'}]).h,/별표·서식 1개[\s\S]*30/);
  assert.match(diff([{type:'delete',no:'2'}]).h,/제2조\(기준2\)[\s\S]*삭 제/); });
test('바뀐 것이 없거나 다른 내규를 불러왔으면 비운다',()=>{ assert.equal(diff([]).h,'');
  const {c}=diff([mod('1')]); c.__RA().amend.slug='s2'; assert.equal(c.raAgDiff(),''); });
test('원문의 꺾쇠는 태그가 되지 않는다',()=>{ const {h}=diff([{type:'modify',no:'1',title:'기준1',body:'<img src=x> 한도'}]); assert.ok(!h.includes('<img')); });
const fn=n=>{ const i=html.indexOf('function '+n+'('); const e=html.indexOf('\n}',i), one=html.indexOf('; }\n',i); return html.slice(i,(one>0&&one<e?one+3:e+2)); };
test('업데이트 소식은 제목과 설명으로 나뉜다',()=>{ const c={escHtml:esc}; vm.createContext(c); vm.runInContext(fn('_updText'),c);
  assert.equal(c._updText('제목 — 설명 — 더',false),'<b>제목</b><p>설명 — 더</p>'); assert.equal(c._updText('제목만',false),'<b>제목만</b>'); });
test('기관 고르기 창은 왜 떴는지 알린다',()=>{ const c={escHtml:esc,URLSearchParams,window:{__ORG__:{mode:'pick'}},location:{pathname:'/C9999',search:'?q=<b>숙박비'}}; vm.createContext(c); vm.runInContext(fn('_orgWhy'),c);
  assert.match(c._orgWhy(),/C9999/); assert.match(c._orgWhy(),/&lt;b&gt;숙박비/); c.location={pathname:'/',search:''}; assert.equal(c._orgWhy(),''); c.window.__ORG__={mode:'org',id:'C1055'}; c.location={pathname:'/C1055',search:'?q=a'}; assert.equal(c._orgWhy(),''); });
test('‘별지 1’처럼 짧은 서식 이름도 개정문에서 되읽는다',()=>{ const {c}=diff([]);
  for(const id of ['별지 1','별지','별지 2의2','별지 제1호 서식','별표 1']){ const r=c.raApplyAmend([],`여비규정 일부를 다음과 같이 개정한다.\n\n${id}${c.raEul(id)} 별지와 같이 한다.\n\n부 칙\n\n[${id}]\n숙박료`,[{id,head:`[${id}]`,body:'숙박비'}]);
    assert.equal(r.errors.length,0,id); assert.equal(r.appx[0].body,'숙박료',id); } });
