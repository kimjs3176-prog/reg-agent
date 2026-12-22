// 정족수 지시 — 개의(출석)와 의결(찬성)을 가려 고치고, 분명하지 않으면 고치지 않고 까닭을 알린다
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const src=fs.readFileSync(new URL('../../assets/reg_agent.js',import.meta.url),'utf8');
function run(q,arts,title='이사회 운영규정'){
  const c={console,Date,Math,JSON,setTimeout,clearTimeout,localStorage:{getItem:()=>null,setItem(){},removeItem(){}},sessionStorage:{getItem:()=>null,setItem(){}},
    document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],title:''},window:{scrollY:0,scrollTo(){}},
    escHtml:s=>String(s),argAttr:s=>String(s),getAiSettings:()=>({}),_toast(){},_copyText(){},openAiModal(){},confirm:()=>true};
  vm.createContext(c); vm.runInContext(src+'\n;globalThis.__RA=()=>RA; globalThis.__arts=a=>{_raArts=a;}; raRerender=()=>{}; globalThis.__org=o=>{RA_ORG=o;};',c);
  c.__org(JSON.parse(fs.readFileSync(new URL('../../org_config.json',import.meta.url),'utf8')));
  const M=c.__RA().amend; Object.assign(M,{title,slug:title,changes:[],appx:[],mv:{},sel:{},selx:{},purpose:''});
  c.__arts({title,appendix:[],articles:arts.map(([no,title,body])=>({no,title,body,chapter:'',deleted:false}))});
  const r=c.raRuleApply(M,q); return {r,M,b:no=>(M.changes.find(x=>x.no===no)||{}).body}; }
const B=[['5','구성','이사회는 15명 이내로 구성한다.'],['9','의결방법','① 이사회는 재적이사 과반수의 출석으로 개의하고, 출석이사 과반수의 찬성으로 의결한다.\n② 의장은 표결에 참가한다.']];
test('의결정족수만',()=>{ const a=run('이사회 의결정족수를 3분의 2로 바꿔줘',B); assert.match(a.b('9'),/재적이사 과반수의 출석으로 개의하고, 출석이사 3분의 2 이상의 찬성으로 의결/); assert.match(a.M.purpose,/‘과반수’에서 ‘3분의 2 이상’으로 조정하려는 것임/); });
test('개의정족수만',()=>{ assert.match(run('이사회 과반수 출석을 3분의 2 이상 출석으로 바꿔줘',B).b('9'),/재적이사 3분의 2 이상의 출석으로 개의하고, 출석이사 과반수의 찬성/); });
test('둘 다',()=>{ assert.match(run('이사회 정족수를 재적이사 3분의 2 이상의 출석과 출석이사 4분의 3 이상의 찬성으로 변경해줘',B).b('9'),/3분의 2 이상의 출석으로 개의하고, 출석이사 4분의 3 이상의 찬성으로/); });
test('어느 쪽인지 없으면 묻는다',()=>{ const a=run('이사회 정족수를 3분의 2로 바꿔줘',B); assert.equal(a.M.changes.length,0); assert.match(a.r.delMiss,/제9조제1항 개의\(출석\) 과반수 \/ 제9조제1항 의결\(찬성\) 과반수/); });
test('이미 그 값·없는 값',()=>{ assert.match(run('이사회 의결정족수를 과반수로 해줘',B).r.delMiss,/이미 ‘과반수’입니다/); assert.match(run('의결정족수를 3분의 2에서 4분의 3 이상으로 변경',B).r.delMiss,/현행이 ‘3분의 2 이상’인/); });
test('여러 위원회가 있으면 이름이 든 조',()=>{ const a=run('인사위원회 의결정족수를 3분의 2로 바꿔줘',[['10','인사위원회의 회의','재적위원 과반수의 출석과 출석위원 과반수의 찬성으로 의결한다.'],['40','포상위원회의 회의','재적위원 과반수의 출석과 출석위원 과반수의 찬성으로 의결한다.']],'인사규정');
  assert.match(a.b('10'),/출석위원 3분의 2 이상의 찬성/); assert.equal(a.b('40'),undefined); });
test('정족수가 아닌 분수·출석은 건드리지 않는다',()=>{ const a=run('예비비를 100분의 5에서 100분의 3으로',[['24','예비비','예산액의 100분의 5 이내의 금액을 예비비로 계상한다.']],'예산규정'); assert.match(a.b('24'),/100분의 3 이내/); });
test('기준 인원이 다르면 그것도',()=>{ const a=run('이사회 의결정족수를 출석이사 3분의 2 이상으로 변경해줘',[['9','의결','재적이사 과반수의 출석으로 개의하고, 재적이사 과반수의 찬성으로 의결한다.']]); assert.match(a.b('9'),/재적이사 과반수의 출석으로 개의하고, 출석이사 3분의 2 이상의 찬성/); assert.match(a.M.valNote,/기준 인원도 ‘재적’에서 ‘출석’/); });
test('그 회의체가 없으면 다른 위원회를 고치지 않는다',()=>{ const a=run('징계위원회 의결정족수를 3분의 2로',[['10','회의','재적위원 과반수의 출석과 출석위원 과반수의 찬성으로 의결한다.']],'협의회 운영지침'); assert.equal(a.M.changes.length,0); assert.match(a.r.delMiss,/징계위원회의 정족수를 정한 문장을 찾지 못했습니다/); });
test('구성 비율은 정족수가 아니다',()=>{ const a=run('이사회 위원을 외부위원 과반수로 구성하도록 해줘',B); assert.equal(a.M.changes.length,0); assert.doesNotMatch(String(a.M.valNote),/정족수/); });
const T=[['6','위원의 임기','위원의 임기는 2년으로 하며, 한 차례에 한하여 1년간 연임할 수 있다.'],['7','간사','간사를 둔다.']];
test('연임 횟수 — 원문이 쓰는 꼴로',()=>{ assert.match(run('위원 연임은 2회로 바꿔줘',T,'심의위원회 운영지침').b('6'),/두 차례에 한하여 1년간 연임할 수 있다/); });
test('횟수가 없던 연임에는 횟수를 넣는다',()=>{ assert.match(run('연임은 1회로 제한해줘. 연임은 1회로',[['6','임기','위원의 임기는 2년으로 하며, 연임할 수 있다.']],'심의위원회 운영지침').b('6'),/2년으로 하며, 1회에 한하여 연임할 수 있다/); });
test('임기와 연임을 함께, 이미 같은 값은 빠졌다고 하지 않는다',()=>{ const a=run('위원 임기를 2년에서 3년으로, 연임은 1회로',T,'심의위원회 운영지침'); assert.match(a.b('6'),/3년으로 하며, 한 차례에/); assert.equal(a.r.miss,undefined); });
test('다른 위원회의 연임은 고치지 않는다',()=>{ const a=run('인사위원회 위원 연임을 두 차례까지로 바꿔줘',T,'규제입증위원회 운영지침'); assert.equal(a.M.changes.length,0); assert.match(a.r.delMiss,/인사위원회의 연임을 정한 문장을 찾지 못했습니다/); });
const D=[['8','근무시간','유연근무를 할 수 있다.'],['21','특별휴가','경조사휴가를 준다.'],['22','공가','공가를 준다.']];
test('조 번호 없이 조항 삭제',()=>{ const a=run('복무규정에서 특별휴가 조항 삭제해줘',D,'복무규정'); assert.deepEqual(a.M.changes.map(c=>[c.no,c.type]),[['21','delete']]);
  const b=run('복무규정에서 유연근무 조항 삭제해줘',D,'복무규정'); assert.equal(b.M.changes.length,0); assert.match(b.r.delMiss,/본문에 그 말이 나오는 조: 제8조\(근무시간\)/); });
test('조 옮기기는 까닭을 알린다',()=>{ assert.match(run('복무규정 제22조를 제8조 다음으로 옮겨줘',D,'복무규정').r.delMiss,/자동으로 하지 않습니다/); });
