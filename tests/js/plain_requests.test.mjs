// 한 문장 지시의 여러 말투 — 분수, 단위가 바뀌는 기간, 주일, 항 지정, 조 제목, 항 신설, 한 내규 안의 일괄 변경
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

test('분수와 단위가 바뀌는 값',()=>{
  const a=run('복무규정 예비비 한도를 100분의 5에서 100분의 3으로'); assert.match(a.b('24'),/100분의 3 이내/); assert.match(a.M.purpose,/100분의 5를 100분의 3으로/);
  const b=run('복무규정 제20조제2항 병가 180일을 1년으로 변경'); assert.match(b.b('20'),/② .*연 1년의 범위/); assert.match(b.b('20'),/① .*60일/);
});
test('항을 짚으면 그 항만',()=>{ const a=run('복무규정 제8조제2항 2주일을 1주일로'); assert.match(a.b('8'),/① 여비는 2주일/); assert.match(a.b('8'),/② .*1주일 이내/); });
test('기한은 앞말(조 제목)로 찾는다',()=>{
  assert.match(run('복무규정 재심의신청 기한을 30일에서 14일로 바꿔줘').b('26'),/14일 이내/);
  assert.match(run('복무규정 제27조 특정감사 보고기한 20일 이내로').b('27'),/종료 후 20일 이내/);
});
test('조 제목 변경',()=>{ const {M,r}=run("복무규정 제20조 제목을 '병가의 허가'로 변경"); assert.equal(r.n,1); assert.equal(M.changes[0].title,'병가의 허가'); assert.match(M.changes[0].body,/60일/); });
test('항 신설은 맨 뒤에만',()=>{
  assert.match(run('복무규정 제20조제3항 신설: 병가자는 3일 이내에 진단서를 낸다.').b('20'),/\n③ 병가자는 3일 이내에 진단서를 낸다\.$/);
  const one=run('복무규정 제24조에 항을 추가: 예비비는 이사회 의결을 거쳐 쓴다.'); assert.match(one.b('24'),/^① 예산액의[\s\S]*\n② 예비비는/);
  const mid=run('복무규정 제20조제2항 신설: 병가자는 진단서를 낸다.'); assert.equal(mid.M.changes.length,0); assert.match(mid.M.valNote,/이미 있습니다/);
});
test('한 내규 안의 일괄 변경',()=>{ const a=run('복무규정에서 원장을 이사장으로 일괄 변경'); assert.equal(a.r.n,2); assert.match(a.b('20'),/① 이사장은/); });

test('한 문장의 여러 지시를 모두 처리하고, 못 한 부분은 말한다',()=>{
  const a=run('복무규정 제20조제2항 삭제하고 제27조도 삭제해줘'); assert.match(a.b('20'),/② 삭제/); assert.equal(a.M.changes.find(x=>x.no==='27').type,'delete');
  const b=run('복무규정 병가 180일을 200일로 늘리고 경조금 5만원을 7만원으로 올려줘'); assert.match(b.b('20'),/연 200일/); assert.match(b.M.valNote,/경조금 5만원을 7만원으로 올려줘” 부분은 반영하지 못했습니다/);
});
test('단서 추가·삭제와 항 바꾸기',()=>{
  const a=run('복무규정 제20조제1항에 단서 추가: 다만, 감염병은 30일을 더할 수 있다.'); assert.match(a.b('20'),/① .*허가할 수 있다\. 다만, 감염병은 30일을 더할 수 있다\.\n②/);
  assert.match(run('복무규정 제20조제1항 단서 삭제').M.valNote,/단서.*없습니다/);
  assert.match(run('복무규정 제20조에 단서 추가: 다만, 그러하지 아니하다.').M.valNote,/항이 여럿/);
  assert.match(run("복무규정 제20조제2항을 '직무상 질병은 연 200일로 한다.'로 한다").b('20'),/\n② 직무상 질병은 연 200일로 한다\.$/);
  assert.equal(run('복무규정 제27조 폐지').M.changes[0].type,'delete');
});
test('조항을 앞에 적은 신설',()=>{ const a=run('복무규정에 포상금 조항을 제24조 다음에 신설'); assert.equal(a.r.ins,'24의2'); assert.equal(a.r.title,'포상금'); });

test('바꾸기 쌍이 여럿이면 모두, 서로 물려도 두 번 바꾸지 않는다',()=>{
  const a=run("복무규정에서 '원장'을 '이사장'으로, '병가'를 '질병휴가'로 변경"); assert.match(a.b('20'),/① 이사장은 .*질병휴가를 허가/); assert.match(a.b('26'),/^이사장은/);
  const b=run('복무규정에서 원장을 감사로, 감사를 상임감사로 바꿔줘'); assert.match(b.b('26'),/^감사는/); assert.doesNotMatch(b.b('26'),/상임감사/);
});
test('시행일은 부칙에 넣고 나머지를 처리한다',()=>{
  const a=run('복무규정 병가를 60일에서 90일로 늘리고 2027. 3. 1.부터 시행'); assert.equal(a.M.effective,'2027. 3. 1.'); assert.match(a.b('20'),/연 90일/);
  const b=run('복무규정 시행일을 2027년 1월 1일로'); assert.equal(b.M.effective,'2027. 1. 1.'); assert.equal(b.M.changes.length,0); assert.match(b.M.valNote,/시행일을 2027\. 1\. 1\.로/);
});
test('자리를 안 적은 조항 신설',()=>{
  const a=run('복무규정에 육아기 근로시간 단축 조항 신설'); assert.equal(a.r.ins,'28'); assert.equal(a.r.title,'육아기 근로시간 단축'); assert.match(a.M.valNote,/맨 뒤/);
  const b=run('복무규정에 재심의신청 조항을 신설해줘'); assert.equal(b.r.ins,'26의2'); assert.match(b.M.valNote,/비슷한 내용/);
});

test('따옴표로 짚은 흔한 말도 바꾸고, 못 알아들은 지시엔 앞 안내문을 남기지 않는다',()=>{
  const a=run("복무규정 제24조의 '금액'을 '돈'으로 변경"); assert.match(a.b('24'),/이내의 돈을/);
  const c=run('복무규정 제27조 삭제'); assert.ok(c.M.valNote);
});

// 현행 값을 적지 않은 지시 — 여러 기관의 실제 조문 꼴
const SICK=[['20','병가','① 원장은 연 60일의 범위 안에서 병가를 허가할 수 있다. 이 경우 지각·조퇴는 누계 8시간을 병가 1일로 계산한다.\n② 직무상 질병은 연 180일의 범위 안에서 병가를 허가할 수 있다.\n③ 병가일이 연간 6일을 초과할 경우에는 진단서를 첨부한다.'],['18','연차휴가','제출하지 않은 병가 6일은 연차휴가에서 뺀다.']];
test('한도를 고치고, 셈하는 값·조건은 건드리지 않는다',()=>{
  const a=run('병가 일수를 90일로 늘려줘',SICK); assert.match(a.b('20'),/연 90일의/); assert.match(a.b('20'),/병가 1일로 계산/); assert.match(a.b('20'),/연 180일의/); assert.match(a.b('20'),/6일을 초과/);
  const b=run('병가 일수를 90일로',SICK); assert.ok(b.r.ambiguous&&!b.r.n);                       // 방향을 말하지 않으면 60일인지 180일인지 묻는다
  const c=run('병가를 90일로 늘려줘',[['55','병가','병가는 시간 단위로 허가할 수 있으며, 누계 8시간은 병가 1일로 계산한다.']]); assert.ok(!c.r.n);
  const d=run('공가를 5일로',[['20','휴가 중의 휴일','공가 기간이 30일 이상 계속되는 경우에만 휴일을 넣는다.']]); assert.ok(!d.r.n);
});
test('조 제목이 그 말이면 첫 항의 하나뿐인 값',()=>{
  const T=[['63','징계사유의 시효','① 징계사유가 발생한 날부터 3년(금품 수수의 경우에는 5년)이 지나면 요구하지 못한다.\n② 남은 기간이 1개월 미만이면 1개월로 본다.']];
  for(const q of ['징계 시효 5년으로 연장','징계시효를 5년으로']) assert.match(run(q,T).b('63'),/날부터 5년\(금품 수수의 경우에는 5년\)/);
  assert.ok(!run('징계 시효 7년으로',[['77','징계사유의 시효','다음 각 호의 기간이 지나면 요구하지 못한다.\n1. 성폭력: 10년\n2. 그 밖의 사유: 3년']]).r.n);
});
test('말한 곳이 나오지 않는 별표와 열 배 넘게 다른 값은 고치지 않는다',()=>{
  const x=[{id:'별표 6',head:'친지 집 숙박비 기준(제20조 관련)',body:'숙박비 지출자 10,000원(1박기준)'}];
  const r=run('서울 숙박비 상한을 12만원으로 올려줘',[['20','숙박비','숙박비는 별표 6과 같다.']],x); assert.ok(!r.r.n,JSON.stringify(r.r));
});

test('한 칸에 지역마다 값을 적은 별표는 말한 지역의 값만 고친다',()=>{
  const body='국내여비 지급표\n구분 | 일비 | 숙박비 (1박당) | 식비\n직원 | 25,000 | 실제비용 (상한액 : 서울특별시 100,000, 광역시 80,000, 그 외 지역 70,000) | 25,000\n비고) 1. 친지 집에 숙박하면 숙박비 대신 1박당 20,000원을 준다.';
  const f=q=>{ const r=run(q,[['11','지급기준','숙박비는 별표 1에 따라 준다.']],[{id:'별표 1',head:'[별표 1]',body}]); return {n:r.r.n,b:(r.M.appx.find(x=>x.id==='별표 1')||{}).body||''}; };
  assert.match(f('광역시 숙박비를 9만원으로').b,/특별시 100,000, 광역시 90,000, 그 외 지역 70,000/);
  assert.match(f('서울 숙박비를 12만원으로').b,/서울특별시 120,000, 광역시 80,000/);
  assert.match(f('그 외 지역 숙박비를 8만원으로').b,/광역시 80,000, 그 외 지역 80,000/);
  assert.ok(f('광역시 숙박비를 9만원으로').b.includes('1박당 20,000원'));
});
test('식비는 급식비가 아니고, 셈식 속 값은 고치지 않는다',()=>{
  const x=[{id:'별표 1',head:'[별표 1]',body:'급식비는 월 10,000원으로 한다. 식비를 감액(1식=8,330원)하여 정산한다.'}];
  assert.ok(!run('식비를 3만원으로 올려줘',[['11','지급기준','식비는 별표 1에 따른다.']],x).r.n);
});
test('별표 번호만 바뀌면 “별표”까지 짚고, 문서 이름에는 분류번호를 쓰지 않는다',()=>{
  const c={console,setTimeout,clearTimeout,localStorage:{getItem:()=>null,setItem(){}},sessionStorage:{getItem:()=>null,setItem(){}},document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[]},window:{}};
  vm.createContext(c); vm.runInContext(src+'\n;globalThis.__s=raSubst; globalThis.__t=raPlainTitle;',c);
  const s=c.__s('이전비는 별표 4에 따라 지급한다.','이전비는 별표 5에 따라 지급한다.'); assert.equal(s.a+'→'+s.b,'별표 4→별표 5');
  const d=c.__s('2주일 이내에 6개월로 한다.','2주일 이내에 3개월로 한다.'); assert.equal(d.a+'→'+d.b,'6개월→3개월');
  assert.equal(c.__t('여비규정(4200)'),'여비규정'); assert.equal(c.__t('709. 장외발매소의개설등에관한규정'),'장외발매소의개설등에관한규정'); assert.equal(c.__t('인사규정(안)'),'인사규정(안)');
});
test('내규명은 분류번호·띄어쓰기를 빼고 견준다',()=>{
  const c={console,setTimeout,clearTimeout,localStorage:{getItem:()=>null,setItem(){}},sessionStorage:{getItem:()=>null,setItem(){}},document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[]},window:{}};
  vm.createContext(c); vm.runInContext(src+"\n;_raCatalog=[{title:'임원 복무규정(3400)'},{title:'복무규정(3200)'}]; globalThis.__k=raRegKey; globalThis.__p=raParentOf;",c);
  assert.equal(c.__k('복무 규정(3200)'),c.__k('복무규정')); assert.notEqual(c.__k('임원 복무규정(3400)'),c.__k('복무규정'));
  assert.equal(c.__p('복무규정시행세칙(3210)'),'복무규정(3200)');
});
test('조 제목을 통째로 말하면 그 조만 고친다',()=>{
  const T=[['4','등록 신청','보완이 필요하면 공단은 10일 이내의 기간을 정하여 보완을 요청한다. <개정 2020. 1. 1.>'],['6','변경','변경 신청은 30일 이내에 하여야 한다.'],
    ['7','폐업','폐업 신청은 30일 이내에 한다.'],['9','대부의 종류','매년 1회 실시하고 5일 이내에 3일간 연장한다.'],['12','이의신청','통보를 받은 날부터 30일 이내에 불복 사유를 적어 낸다.']];
  const a=run('등록 예규에서 등록 신청 기준을 20일로',T); assert.match(a.b('4'),/공단은 20일 이내/); assert.ok(!/20일/.test(a.b('6')||'')&&!/20일/.test(a.b('7')||'')); assert.match(a.M.valNote,/제4조[^/]*10일/);
  const b=run('대부의 종류 기준을 7일로',T); assert.equal(b.r.n,0); assert.match(b.M.valNote,/5일·3일 값이 있지만/);
  const d=run("복무규정에서 이의신청 기준을 60일로",T); assert.match(d.b("12"),/날부터 60일 이내/); assert.match(d.M.valNote,/하나뿐인 30일을 60일로/);
});
test('폐지안: 문서는 폐지로 쓰고, 조문 폐지와 헷갈리지 않는다',()=>{
  const c={console,setTimeout,clearTimeout,localStorage:{getItem:()=>null,setItem(){}},sessionStorage:{getItem:()=>null,setItem(){}},document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[]},window:{},escHtml:s=>String(s),argAttr:s=>String(s),getAiSettings:()=>({})};
  vm.createContext(c); vm.runInContext(src+"\n;globalThis.__f={said:raRepealSaid,build:()=>raDocsBuild('amend'),names:()=>raDocList('amend').map(x=>x[1]),chk:B=>raSubmitCheck('amend',B),gate:()=>raWizGate('amend',2),rt:()=>raRoundTrip()}; globalThis.__set=(a,o,org)=>{_raArts=a;RA_ORG=org;Object.assign(RA.amend,o);};",c);
  const f=c.__f; assert.ok(f.said('여비규정을 폐지해줘','여비규정(4200)')); assert.ok(f.said('이 규정 폐지','여비규정')); assert.ok(!f.said('여비규정 제5조 폐지','여비규정')); assert.ok(!f.said('임금피크제 폐지','여비규정'));
  c.__set({articles:[{no:'1',title:'목적',body:'여비를 정한다.'},{no:'9',title:'부칙 적용',body:'따로 정한다.'}],appendix:[{id:'별표 1',head:'[별표 1]',body:'표'}]},
    {title:'여비규정(4200)',slug:'여비규정',repeal:true,purpose:'「인사규정」으로 통합하려는 것임.',repealRefs:[{reg:'복무규정(3200)',count:2,arts:['12']}]},JSON.parse(fs.readFileSync(new URL('../../org_config.json',import.meta.url),'utf8')));
  const B=f.build(); assert.match(B.law,/^여비규정 폐지\(안\)\n\n여비규정을 폐지한다\.\n\n부\s+칙\n/); assert.equal(B.cmp.length,1); assert.equal(B.cmp[0][3],'<폐 지>');
  for(const k of ['request','agenda','report','reason']){ assert.match(B[k],/폐지/); assert.ok(!/일부개정|undefined/.test(B[k]),k); }
  assert.match(B.agenda,/「복무규정」 제12조/); assert.ok(f.names().includes('폐지안')&&!f.names().some(x=>/개정/.test(x))); assert.equal(f.gate(),''); assert.equal(f.rt(),null);
  assert.ok(!f.chk(B).some(x=>x.st==='err'));
});
