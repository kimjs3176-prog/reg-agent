// 평소 말로 적은 수치 지시 — 여러 제도에 두루 쓰는 말(휴가·신고·수당)은 말한 경우의 값만 고치고, 다른 제도의 값이면 손대지 않는다
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const src=fs.readFileSync(new URL('../../assets/reg_agent.js',import.meta.url),'utf8');
function run(q,arts,xs){
  const c={console,Date,Math,JSON,setTimeout,clearTimeout,localStorage:{getItem:()=>null,setItem(){},removeItem(){}},sessionStorage:{getItem:()=>null,setItem(){}},
    document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],title:''},window:{scrollY:0,scrollTo(){}},
    escHtml:s=>String(s),argAttr:s=>String(s),getAiSettings:()=>({}),_toast(){},_copyText(){},openAiModal(){},confirm:()=>true};
  vm.createContext(c); vm.runInContext(src+'\n;globalThis.__RA=()=>RA; globalThis.__arts=a=>{_raArts=a;}; raRerender=()=>{}; globalThis.__org=o=>{RA_ORG=o;};',c);
  c.__org(JSON.parse(fs.readFileSync(new URL('../../org_config.json',import.meta.url),'utf8')));
  const M=c.__RA().amend; Object.assign(M,{title:'복무규정',slug:'복무규정',changes:[],appx:[],mv:{},sel:{},selx:{},purpose:''});
  const A=(no,title,body)=>({no,title,body,chapter:'',deleted:false});
  c.__arts({title:'복무규정',appendix:xs||[],articles:arts?arts.map(x=>A(...x)):[A('8','정산','① 여비는 2주일 이내에 정산한다.\n② 증빙은 여행을 마친 날부터 2주일 이내에 제출한다.'),
    A('20','병가','① 원장은 연 60일의 범위에서 병가를 허가할 수 있다.\n② 직무상 질병은 연 180일의 범위에서 병가를 허가할 수 있다.'),
    A('24','예비비','예산액의 100분의 5 이내의 금액을 예비비로 계상한다.'),A('26','재심의신청','원장은 처분요구를 받은 날부터 30일 이내에 재심의를 신청할 수 있다.'),
    A('27','보고','특정감사는 종료 후 30일 이내에 보고한다.')]});
  const r=c.raRuleApply(M,q); return {r,M,b:no=>(M.changes.find(x=>x.no===no)||{}).body}; }


const LV=[['18','특별휴가','① 원장은 직원이 결혼하거나 그 밖의 경조사가 있으면 별표 1에 따른 경조사휴가를 준다.\n③ 원장은 탁월한 공로가 있는 직원에게 10일 이내의 포상휴가를 줄 수 있다.'],
  ['19','청원휴가','① 다음 각 호에 따라 경조사휴가를 준다.\n1. 본인이 결혼하는 경우: 5일\n2. 자녀가 결혼하는 경우: 1일\n3. 배우자가 출산하는 경우: 20일(쌍둥이는 25일)\n4. 배우자, 본인·배우자의 부모가 사망한 경우: 5일\n5. 본인·배우자의 조부모의 사망: 3일\n② 결혼 휴가는 결혼한 날부터 30일 이내에 쓴다.']];
const X=[{id:'별표 1',head:'[별표 1] 경조사별 휴가 일수표(제18조 관련)',body:'구분 | 대상 | 일수\n결혼 | 본인 | 5일\n결혼 | 자녀 | 1일\n출산 | 배우자 | 20일\n사망 | 배우자, 본인 및 배우자의 부모 | 5일\n사망 | 배우자의 형제자매 | 1일'}];
test('다른 제도의 값(포상휴가)은 바꾸지 않는다',()=>{
  const a=run('결혼 휴가를 7일로 변경',[LV[0]]); assert.equal(a.r.n,0); assert.ok(!a.M.changes.some(x=>/7일/.test(x.body))); });
test('경우마다 호로 적은 휴가 일수',()=>{
  assert.match(run('부모님 돌아가셨을 때 휴가를 7일로 늘려줘',[LV[1]]).b('19'),/부모가 사망한 경우: 7일\n5\. 본인·배우자의 조부모의 사망: 3일/);
  assert.match(run('본인 결혼 휴가를 7일로',[LV[1]]).b('19'),/본인이 결혼하는 경우: 7일\n2\. 자녀가 결혼하는 경우: 1일/);
  assert.match(run('배우자 출산휴가를 25일로',[LV[1]]).b('19'),/출산하는 경우: 25일\(쌍둥이는 25일\)/);
  const m=run('결혼 휴가를 7일로',[LV[1]]); assert.equal(m.r.n,0); assert.equal(m.r.ambiguous.length,2); assert.match(m.M.valNote,/본인이 결혼하는 경우.*자녀가 결혼하는 경우/);
});
test('단위가 다른 호도 후보로 센다',()=>{ const m=run('결혼 휴가를 7일로',[['36','경조사휴가','① 경조사휴가를 준다.\n1. 본인의 결혼: 1주일\n2. 자녀의 결혼: 1일']]); assert.equal(m.r.n,0); assert.ok(!m.M.changes.some(x=>/7일/.test(x.body))); });
test('별표의 행과 대상을 함께 맞춘다',()=>{
  const xs=q=>{ const a=run(q,[LV[0]],X); return (a.M.appx.find(x=>x.id==='별표 1')||{}).body||''; };
  assert.match(xs('배우자 출산휴가를 25일로 바꿔줘'),/출산 \| 배우자 \| 25일\n사망 \| 배우자, 본인 및 배우자의 부모 \| 5일/);
  assert.match(xs('본인 결혼 휴가를 7일로'),/결혼 \| 본인 \| 7일\n결혼 \| 자녀 \| 1일/); });
test('월급날은 지급일에서 찾는다',()=>{ assert.match(run('월급날을 매월 20일로 바꿔줘',[['7','보수 지급일','① 보수는 매월 17일에 지급한다.']]).b('7'),/매월 20일에/); });
test('신고 기한은 그 조의 값만, 초과사례금 신고는 그대로',()=>{
  const A=[['20','외부강의 등의 신고','② 임직원은 외부강의 등을 마친 날부터 10일 이내에 서식에 따라 신고하여야 한다.'],['20의3','초과사례금의 신고방법','① 초과사례금을 받은 사실을 안 날부터 2일 이내에 신고하여야 한다.']];
  const a=run('외부강의 신고 기한을 5일로',A); assert.match(a.b('20'),/5일 이내/); assert.ok(!/5일/.test(a.b('20의3')||'')); });
test('날짜와 서식 속 숫자는 값이 아니다',()=>{
  const a=run('보고서 제출 기한을 20일로',[['29','운영결과보고서 제출','① 다음 연도 1월 31일까지 제출하여야 한다.']]); assert.equal(a.r.n,0);
  const b=run('위원 임기를 3년으로',[['1','목적','목적이다.']],[{id:'별지 제1호 서식',head:'[별지 제1호 서식] 기피신청서',body:'구분 | 내용\n위원 임기 | 최근 2년 이내에 연구한 경우'}]); assert.equal(b.r.n,0); });
test('횟수 앞말(주·연)과 “전으로”',()=>{
  assert.match(run('재택근무를 주 3일까지로 바꿔줘',[['40','재택근무','재택근무는 주 1일 이내로 한다.']]).b('40'),/주 3일/);
  assert.match(run('이사회 소집 통지를 10일 전으로',[['5','회의의 소집','② 회의 소집은 개최 7일 전까지 일시와 장소를 정하여 각 이사에게 통지하여야 한다.']]).b('5'),/10일 전까지/); });
test('앞 칸이 합쳐져 빠진 표(“결혼 | 본인 | 5” 다음 줄 “자녀 | 1”)와 단위가 열 제목에만 있는 값',()=>{
  const T=[{id:'별표',head:'[별표] 경조사별 휴가 일수표(제18조 관련)',body:'경조사별 휴가 일수표\n사유 | 대상 | 일수\n결혼 | 본인 | 5\n자녀 | 1\n출산 및 임신검진 | 배우자(둘 이상 출산한 경우) | 20(25)\n배우자(임신검진 동행) | 10\n사망 | 배우자, 본인 및 배우자의 부모 | 5\n본인 및 배우자의 조부모 | 3'}];
  const xs=q=>{ const a=run(q,[LV[0]],T); return {a,b:(a.M.appx.find(x=>x.id==='별표')||{}).body||''}; };
  assert.match(xs('본인 결혼 휴가를 7일로').b,/결혼 \| 본인 \| 7\n자녀 \| 1\n/);
  assert.match(xs('부모님 돌아가셨을 때 휴가를 7일로').b,/배우자의 부모 \| 7\n본인 및 배우자의 조부모 \| 3/);
  const m=xs('배우자 출산휴가를 22일로'); assert.equal(m.a.r.n,0); assert.equal(m.a.r.ambiguous.length,2);   // 출산 20(25)일과 임신검진 동행 10일 — 고르지 않고 알린다
});
test('지역·경우마다 값이 다른 표는 어느 것인지 묻는다',()=>{
  const A=[['12','숙박비','숙박비는 별표 1에 따라 지급한다.']], T=[{id:'별표 1',head:'[별표 1] 국내여비 지급표(제12조 관련)',body:'국내여비 지급표\n직원 실비 25,000 실비 (상한액: 서울특별시 100,000, 광역시 80,000, 그 밖의 지역은 70,000)\n숙박비'},
    {id:'별표 6',head:'[별표 6] 친지 집 숙박(제12조 관련)',body:'친지 집에 묵으면 숙박비 10,000원을 준다.'}];
  const a=run('직원 숙박비를 9만원으로',A,T); assert.equal(a.r.n,0); assert.ok(a.r.ambiguous.some(x=>/서울 100,000원/.test(x))); assert.ok(!a.M.appx.some(x=>/90,000/.test(x.body)));
  const b=run('광역시 숙박비를 9만원으로',A,T); assert.equal(b.r.n,1); assert.match(b.M.appx.find(x=>x.id==='별표 1').body,/광역시 90,000, 그 밖의 지역은 70,000/);
  const c=run('가족수당을 5만원으로',[['36','수당','수당은 별표 8에 따른다.']],[{id:'별표 8',head:'[별표 8] 기타수당(제36조 관련)',body:'구분 | 지급 기준\n가족 수당 | 배우자: 월 40,000원 자녀: 첫째 50,000원, 둘째 80,000원\n야간 수당 | 시간당 10,000원'}]); assert.equal(c.r.n,0);
});
test('위원 수 — 위원장·간사 수와 “위원 중 1명”은 건드리지 않는다',()=>{
  const a=run('위원 수를 9명으로 늘려줘',[['4','구성','① 위원회는 위원장 1명을 포함하여 7명 이내의 위원으로 구성한다.\n② 위원장은 위원 중 1명을 간사로 지명한다.']]);
  assert.match(a.b('4'),/위원장 1명을 포함하여 9명 이내의 위원으로 구성한다\.\n② 위원장은 위원 중 1명을 간사로/);
  const b=run('인사위원회 위원을 9명으로',[['8','인사위원회','④ 인사위원회는 부원장과 각 부서장으로 구성하되 외부위원 1인을 포함하여야 한다.']]); assert.equal(b.r.n,0);
});
test('표를 고친 개정 이유 문장 — 글머리표·벌려 쓴 제목을 다듬고 현행 값도 적는다',()=>{
  const a=run('본인 결혼 휴가를 7일로',[LV[0]],[{id:'별표 1',head:'[별표 1]',body:'경조사별 휴가 일수표(제18조 관련)\n사 유 | 내 용 | 기 간\n결혼 | ◦ 본인 | 5일\n결혼 | ◦ 자녀 | 1일'}]);
  assert.equal(a.M.purpose,'결혼 본인 휴가 기간을 5일에서 7일로 조정하려는 것임.');
  const b=run('광역시 숙박비를 9만원으로',[['12','숙박비','숙박비는 별표 1에 따라 지급한다.']],[{id:'별표 1',head:'[별표 1] (제12조 관련)',body:'국내여비 지급표\n숙박비 실비 (상한액: 서울특별시 100,000, 광역시 80,000)'}]);
  assert.equal(b.M.purpose,'광역시 숙박비를 80,000원에서 90,000원으로 조정하려는 것임.');
});
test('누구인지를 뒤에 적어도 같은 지시로 읽는다',()=>{ assert.match(run('결혼 휴가 본인 7일로',[LV[1]]).b('19'),/본인이 결혼하는 경우: 7일\n[\s\S]*결혼한 날부터 30일 이내/); });
