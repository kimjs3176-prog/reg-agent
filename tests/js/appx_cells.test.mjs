// 별표의 표(“칸 | 칸”)에서 지시문의 수치 고치기 — 열 제목·행 이름·칸 안의 앞말로 칸을 정하고, 못 정하면 그대로 둔다
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const src=fs.readFileSync(new URL('../../assets/reg_agent.js',import.meta.url),'utf8');
function load(){
  const ctx={console,Date,Math,JSON,setTimeout,clearTimeout,localStorage:{getItem:()=>null,setItem(){},removeItem(){}},sessionStorage:{getItem:()=>null,setItem(){}},
    document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[],title:''},window:{scrollY:0,scrollTo(){}},
    escHtml:s=>String(s),argAttr:s=>String(s),getAiSettings:()=>({}),_toast(){},_copyText(){},openAiModal(){},confirm:()=>true};
  vm.createContext(ctx);
  vm.runInContext(src+'\n;globalThis.__RA=()=>RA; globalThis.__arts=a=>{_raArts=a;}; raRerender=()=>{}; globalThis.__org=o=>{RA_ORG=o;};',ctx);
  ctx.__org(JSON.parse(fs.readFileSync(new URL('../../org_config.json',import.meta.url),'utf8')));
  return ctx;
}
const c1=(n=1,cs=1,rs=1)=>({n,cs,rs});
const X=()=>[
  {id:'별표 1',head:'[별표 1] <개정 2023.4.24.>',body:['국내여행 여비 지급표(제11조 관련)','(단위 : 원)','구분 | 운임 | 일비 (1일당) | 숙박비 (1박당) | 식비 (1일당)','항공임 | 철도임',
    '임원 | 실제비용 | 실제비용 | 25,000 | 실제비용 | 25,000','직원 | 실제비용 | 실제비용 | 25,000 | 실제비용 (상한액 : 서울특별시 100,000, 광역시 80,000) | 25,000','비고) 1. 일비는 20,000원까지 더할 수 있다.'].join('\n'),
   layout:[{lines:2},{row:1,table:[[c1(1,1,2),c1(1,2),c1(2,1,2),c1(2,1,2),c1(2,1,2)],[c1(),c1()],Array(6).fill(c1()),Array(6).fill(c1())]},{lines:1}]},
  {id:'별표 2',head:'[별표 2]',body:'경력인정기준표\n구 분 | 경력인정비율\n1. 동종직무 경험기간 | 100%\n2. 유사직무 경험기간 | 80%\n3. 상이직무 경험기간 | 60%'},
  {id:'별표 제3호',head:'<별표 제3호>',body:'기본연봉표\n(단위 : 천원)\n경력년수 | 기본연봉\n1년 | 37,452\n2년 | 38,242'}];
const run=q=>{ const c=load(), M=c.__RA().amend; Object.assign(M,{title:'여비규정',slug:'여비규정',changes:[],appx:[],mv:{},sel:{},selx:{},purpose:''});
  c.__arts({title:'여비규정',articles:[{no:'11',title:'여비',body:'여비는 별표 1과 같다.',chapter:'',deleted:false}],appendix:X()}); const r=c.raRuleApply(M,q); return {c,M,r,b:M.appx[0]&&M.appx[0].body.split('\n')}; };

test('열 이름과 현행 값이 맞는 칸만 바꾼다',()=>{
  const {r,b,M}=run('여비규정 별표 1 식비 25,000원을 30,000원으로');
  assert.equal(r.n,2); assert.equal(b[4],'임원 | 실제비용 | 실제비용 | 25,000 | 실제비용 | 30,000'); assert.match(b[5],/^직원 \| 실제비용 \| 실제비용 \| 25,000 .*\| 30,000$/);
  assert.match(M.purpose,/식비를 25,000원에서 30,000원으로/);
});
test('행 이름을 적으면 그 행만',()=>{ const {r,b}=run('여비규정 별표 1의 직원 일비 25,000원을 30,000원으로'); assert.equal(r.n,1); assert.match(b[4],/25,000 \| 실제비용 \| 25,000$/); assert.match(b[5],/^직원 \| 실제비용 \| 실제비용 \| 30,000 \|/); });
test('칸 안의 앞말(서울특별시)로 값을 고른다',()=>{ const {r,b}=run('별표 1 숙박비 상한액 서울특별시 100,000원을 120,000원으로'); assert.equal(r.n,1); assert.match(b[5],/서울특별시 120,000, 광역시 80,000/); });
test('별표 번호를 적지 않아도 조문에 없으면 표에서 찾는다',()=>{ const {r,M}=run('식비를 3만원으로 올려줘'); assert.equal(r.n,2); assert.equal(M.appx[0].id,'별표 1'); });
test('비율과 천원 단위 표',()=>{
  assert.match(run('별표 2 유사직무 경력인정비율 80%를 90%로').b[3],/\| 90%$/);
  assert.match(run('별표 3 기본연봉 38,242천원을 40,000천원으로').b[4],/\| 40,000$/);
});
test('단위 없이 적은 값',()=>{ const {r,b}=run('별표 3의 기본연봉 37,452를 38,000으로'); assert.equal(r.n,1); assert.equal(b[3],'1년 | 38,000'); });
test('어느 칸인지 정할 수 없으면 바꾸지 않고 후보를 알린다',()=>{ const {r,M,c}=run('별표 2 경력인정비율을 90%로'); assert.equal(r.n,0); assert.equal(r.ambiguous.length,3); assert.equal(c.raEffAppx().length,0); assert.match(M.valNote,/정하지 않았습니다/); });
test('별표 삭제는 별표를 통째로 지울 때만',()=>{
  const {r,M}=run('여비규정 별표 2 삭제'); assert.ok(r.xdel); assert.equal(M.appx[0].type,'delete');
  assert.ok(!(run('여비규정 별표 2에서 상이직무 행을 삭제').r||{}).xdel);
});
test('개정문 별지에 표 모양이 살아 있다',()=>{ const {c,M}=run('별표 1 식비 25,000원을 30,000원으로'); const T=c.raXTable(M.appx[0]); assert.equal(T[1].table[0][1].cs,2); assert.equal(T[1].table[2][5].t,'30,000'); });
test('칸마다 한 줄로 풀린 본문도 표 모양(layout)이 있으면 칸을 찾는다',()=>{
  const c=load(), M=c.__RA().amend; Object.assign(M,{title:'복무규정',slug:'복무규정',changes:[],appx:[],mv:{},sel:{},selx:{},purpose:''});
  c.__arts({title:'복무규정',articles:[],appendix:[{id:'별표 2',head:'[별표 2]',body:'경조사 휴가\n구분\n대상\n일수\n결혼\n본인\n5일\n자녀\n1일\n사망\n배우자\n(부모 포함)\n5일',
    layout:[{lines:1},{table:[[c1(),c1(),c1()],[c1(1,1,2),c1(),c1()],[c1(),c1()],[c1(),c1(2),c1()]]}]}]});
  const r=c.raRuleApply(M,'복무규정 별표 2 자녀 결혼 1일을 3일로'); assert.equal(r.n,1); assert.equal(M.appx[0].body.split('\n')[8],'3일');
  M.appx=[]; const u=c.raRuleApply(M,'복무규정 별표 2 배우자 사망 5일을 7일로'); assert.equal(u.n,1); assert.equal(M.appx[0].body.split('\n')[12],'7일');
});
