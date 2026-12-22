// 값 바꾸기 — 주기(월·주·연)가 다른 값, 이미 그 값인 지시, “…기한”으로 말한 신고·공고 일수
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const src=fs.readFileSync(new URL('../../assets/reg_agent.js',import.meta.url),'utf8');
function run(q,arts,title='복무규정'){
  const c={console,Date,Math,JSON,setTimeout,clearTimeout,localStorage:{getItem:()=>null,setItem(){},removeItem(){}},sessionStorage:{getItem:()=>null,setItem(){}},
    document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],title:''},window:{scrollY:0,scrollTo(){}},
    escHtml:s=>String(s),argAttr:s=>String(s),getAiSettings:()=>({}),_toast(){},_copyText(){},openAiModal(){},confirm:()=>true};
  vm.createContext(c); vm.runInContext(src+'\n;globalThis.__RA=()=>RA; globalThis.__arts=a=>{_raArts=a;}; raRerender=()=>{}; globalThis.__org=o=>{RA_ORG=o;};',c);
  c.__org(JSON.parse(fs.readFileSync(new URL('../../org_config.json',import.meta.url),'utf8')));
  const M=c.__RA().amend; Object.assign(M,{title,slug:title,changes:[],appx:[],mv:{},sel:{},selx:{},purpose:''});
  c.__arts({title,appendix:[],articles:arts.map(([no,title,body])=>({no,title,body,chapter:'',deleted:false}))});
  const r=c.raRuleApply(M,q); return {r,M,b:no=>(M.changes.find(x=>x.no===no)||{}).body}; }
const O=[['27','신청 및 허가','간주근무시간은 주 12시간 이내의 시간외근무를 포함하여 합의할 수 있다.']];
test('월로 말하면 주 단위 값은 건드리지 않는다',()=>{ const a=run('시간외근무 한도를 월 40시간으로',O); assert.equal(a.r.n||0,0); assert.doesNotMatch(String(a.b('27')||''),/40시간/); });
test('같은 주기면 고친다',()=>{ assert.match(run('시간외근무 한도를 주 10시간으로',O).b('27'),/주 10시간 이내의 시간외근무/); });
test('1주일에 1회 ↔ 주 2회',()=>{ assert.match(run('재택근무는 주 2회까지 가능하게 해줘',[['4','재택근무','재택근무는 1주일에 1회 신청할 수 있다.']]).b('4'),/1주일에 2회 신청/); });
test('주기가 없는 값(1시간까지)은 월 한도가 아니다',()=>{ const a=run('시간외근무 한도를 월 40시간으로',[['6','시간외근무의 인정','프로그램 종료 후 1시간까지의 실적을 시간외근무로 인정한다.']]); assert.equal(a.r.n||0,0); });
test('일수·금액은 주기를 적지 않은 값도 고친다',()=>{ assert.match(run('체력단련비를 연 30만원으로',[['8','체력단련비','체력단련비는 20만원을 지급한다.']]).b('8'),/30만원/); });
test('이미 그 값이면 그렇게 알린다',()=>{ const a=run('직원 정년을 60세로',[['33','정년','직원의 정년은 만 60세로 한다.']],'인사규정'); assert.equal(a.r.n,0); assert.equal(a.r.same,true); assert.match(a.r.delMiss,/“정년” 값은 이미 60세입니다/); });
test('제목이 정년퇴직인 조',()=>{ assert.match(run('직원 정년을 65세로 연장해줘',[['40','정년퇴직','직원은 만 60세에 도달한 달의 말일에 정년퇴직한다.']],'인사규정').b('40'),/만 65세에 도달한/); });
test('신고기한 — 며칠 이내에 신고하여야 한다',()=>{ assert.match(run('외부강의 신고기한을 5일로',[['20','외부강의등의 신고','외부강의등을 마친 날부터 10일 이내에 신고하여야 한다.']],'행동강령').b('20'),/5일 이내에 신고/); });
test('공고기간 — 15일 이상 공고하여야 한다',()=>{ assert.match(run('채용 공고기간을 20일로 늘려줘',[['4','채용공고','홈페이지에 15일 이상 공고하여야 한다.']],'인사규정').b('4'),/20일 이상 공고/); });
test('본문이 이미 그 값이면 단서의 예외 값을 고치지 않는다',()=>{ const B=[['59','정년','① 직원의 정년은 60세로 한다. 다만, 고령자 친화 직종에 종사하는 직원의 정년은 65세로 한다.\n② 12월 31일에 퇴직한다.']];
  const a=run('직원 정년을 60세로',B,'인사규정'); assert.equal(a.r.same,true); assert.doesNotMatch(String(a.b('59')||''),/직종에 종사하는 직원의 정년은 60세/); });
test('조 제목으로 찾은 하나뿐인 값도 이미 그 값이면 알린다',()=>{ const a=run('채용 공고기간을 15일로',[['4','채용공고','홈페이지에 15일 이상 공고하여야 한다. 다만, 긴급하면 공고기간을 단축할 수 있다.']],'인사규정'); assert.equal(a.r.same,true); });
test('“1년에 1회”의 1년은 바꿀 값이 아니다',()=>{ const a=run('육아휴직을 3년까지',[['68','육아휴직','② 육아휴직 기간은 자녀 1명에 대하여 3년 이내로 한다.\n④ 육아휴직은 1년에 1회에 한정하여 사용할 수 있다.']],'인사규정'); assert.equal(a.r.same,true); assert.doesNotMatch(String(a.b('68')||''),/3년에 1회/); });
test('“연가 최대 일수”는 연가의 일수다',()=>{ const a=run('연가 최대 일수를 26일로',[['21','특별휴가','생리기간 중 최대 1일의 휴가를 받을 수 있다.'],['18','연가','연가는 25일을 초과할 수 없다. 연가 일수는 25일로 한다.']]); assert.equal(a.b('21'),undefined); assert.match(String(a.b('18')||''),/26일로 한다/); });
test('보조자 수를 평가위원 수로 고치지 않는다',()=>{ const a=run('제안서 평가위원을 7명으로',[['10','제안서의 발표','5인 이내에서 보조자가 배석하여 평가위원의 질의에 답변할 수 있다.']],'평가지침'); assert.equal(a.r.n||0,0); });
test('10년간 보존하도록',()=>{ assert.match(run('회의록은 10년간 보존하도록 해줘',[['7','회의록','간사는 회의록을 작성하여 5년간 보존하여야 한다.']],'위원회 운영지침').b('7'),/10년간 보존하여야/); });
test('명예퇴직 자격 20년 이상 — 자격이 아니라 명예퇴직 조에서 찾는다',()=>{ const a=run('명예퇴직 신청 자격을 20년 이상에서 15년 이상으로 완화해줘',[['38','명예퇴직','근속기간이 20년 이상인 직원은 명예퇴직할 수 있다.'],['55','포상','20년 이상 근속한 직원을 포상한다.']],'인사규정'); assert.match(a.b('38'),/15년 이상인 직원/); assert.ok(!/15년/.test(a.b('55')||'')); });
