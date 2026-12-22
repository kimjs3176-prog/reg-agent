// 새 조·새 항 신설 지시 — 알맞은 자리에 빈 칸만 만들고 내용은 지어내지 않는다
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



const BASE=[['9','휴가의 종류','휴가는 다음과 같다.'],['12','시간외 근무','시간외 근무를 명할 수 있다.'],['17','연차유급휴가','① 연차휴가를 준다.\n② 미리 신청한다.'],['21','특별휴가','경조사휴가를 준다.'],['27','휴가의 허가','허가를 받는다.'],['31','세부사항','세부사항은 따로 정한다.']];
const ins=a=>a.M.changes.filter(c=>c.type==='insert').map(c=>[c.no,c.title,c.body]);
test('‘조항’이라 하지 않아도 새 조로, 같은 갈래의 조 다음에',()=>{
  assert.deepEqual(ins(run('복무규정에 난임치료휴가를 신설해줘',BASE)),[['21의2','난임치료휴가','']]);
  assert.deepEqual(ins(run('복무규정에 재택근무 조항을 넣어줘',BASE)),[['12의2','재택근무','']]);
});
test('비슷한 조가 없으면 끝의 세부사항 조 앞에',()=>{ assert.deepEqual(ins(run('복무규정에 갑질 예방 조항을 신설해줘',BASE)),[['27의2','갑질 예방','']]); });
test('내용 없는 항 신설은 자리만',()=>{ const a=run('복무규정 제17조에 연차 저축 항을 추가해줘',BASE); assert.match(a.b('17'),/\n③ ○○\(연차 저축에 관한 내용을 쓰세요\)/); assert.equal(a.r.insLb,'제17조제3항'); });
test('있는 목록에 더하는 말·값·별표는 새 조가 아니다',()=>{
  for(const q of ['복무규정 징계사유에 갑질을 추가해줘','복무규정에 별표 3을 추가해줘','복무규정에 단서를 추가해줘']) assert.deepEqual(ins(run(q,BASE)),[],q); });

test('가지 조가 이미 있으면 바로 앞 조를 적는다',()=>{ const a=run('보수규정에 자격수당을 신설해줘',[['25','수당','가족수당을 준다.'],['25의2','초과근무수당','초과근무수당을 준다.'],['25의3','환수','환수한다.'],['26','지급일','25일에 준다.']]);
  const c=a.M.changes.find(x=>x.type==='insert'); assert.equal(c.no,'25의4'); assert.match(c.why,/^제25조의3\(환수\) 다음에/); });
test('삭제되었거나 없는 조에는 항을 넣지 않고 알린다',()=>{ const a=run('복무규정 제99조에 재채용 제한 항을 추가해줘',BASE); assert.match(a.r.delMiss,/제99조는 .*없는 조라/); assert.equal(a.M.changes.length,0); });
test('무엇인지도 없는 항 신설은 빈 자리만',()=>{ const a=run('복무규정 제17조에 항을 추가해줘',BASE); assert.match(a.b('17'),/\n③ ○○\(내용을 쓰세요\)/); });
test('없는 조를 지우라면 까닭을 알린다',()=>{ const a=run('복무규정 제99조 삭제해줘',BASE); assert.match(a.r.delMiss,/제99조는 현행 「복무규정」에 없습니다/); assert.equal(a.M.changes.length,0); });
