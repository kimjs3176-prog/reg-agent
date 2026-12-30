// index.html 전체 점검에서 고친 조회 화면 결함의 회귀 테스트
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const html=fs.readFileSync(new URL('../../index.html',import.meta.url),'utf8');
const take=(from,to)=>{ const a=html.indexOf(from),b=html.indexOf(to,a); assert.ok(a>=0&&b>a,from); return html.slice(a,b); };
const fn=name=>{ const m=new RegExp('^(?:async )?function '+name+'\\([\\s\\S]*?^}\\n','m').exec(html); assert.ok(m,name); return m[0]; };

function xref(regs=[]){
  const rn=s=>String(s||'').replace(/\s+/g,'');
  const ctx=vm.createContext({console,_rnorm:rn,_regNames:new Set(regs.map(rn)),_regNameOrig:new Map(regs.map(r=>[rn(r),r])),_regMeta:new Map(),
    _regNameAlt:regs.length?new RegExp('('+regs.join('|')+')(?=\\s*제\\s*\\d+\\s*조)','g'):null});
  vm.runInContext([fn('escHtml'),fn('matchInternalRule'),fn('_resolveInternalRegName'),fn('extractInternalAbbrevs'),
    fn('extractLawAbbrevs'),fn('_lawAbbrevsOf'),fn('_implicitLawAbbrevs'),fn('applyXref')].join('\n'),ctx);
  ctx.refs=(s,law='',ab={},ia={},c=null)=>[...ctx.applyXref(s,law,ab,ia,c).matchAll(/<span class="art-xref"([^>]*)>/g)]
    .map(m=>/data-artno="([^"]*)"/.exec(m[1])[1]+'→'+((/data-reflaw="([^"]*)"/.exec(m[1])||[])[1]||'자기'));
  return ctx;
}

test('내규 약칭: 「보수규정」(이하 “규정”이라 한다)처럼 낫표가 닫혀 있어도 읽는다',()=>{
  const c=xref(['보수규정','보수규정 시행세칙']);
  const m=c.extractInternalAbbrevs('이 세칙은 「보수규정」(이하 “규정”이라 한다)에서 위임한 사항','보수규정 시행세칙');
  assert.equal(m['규정'],'보수규정');
  assert.deepEqual(c.refs('규정 제7조에 따른다. 이 세칙 제5조는','',{},m),['7→보수규정','5→자기']);
});

test('법령 약칭: 둥근 따옴표·같은 법 시행령(이하 “영”)을 읽고, 사이에 다른 말이 있으면 약칭으로 보지 않는다',()=>{
  const c=xref();
  const m=c._lawAbbrevsOf('「산업안전보건법」(이하 “법”이라 한다) 및 같은 법 시행령(이하 “영”이라 한다)에 따른다','');
  assert.deepEqual({...m},{법:'산업안전보건법',영:'산업안전보건법 시행령'});
  assert.deepEqual(c.refs('법 제2조, 영 제3조 및 법 시행령 제4조','',m),['2→산업안전보건법','3→산업안전보건법 시행령','4→산업안전보건법 시행령']);
  assert.deepEqual({...c._lawAbbrevsOf('「농지법」에 따른 농지(이하 “법”이라 한다)','')},{});
});

test('같은 법 시행령·동법·「X법」 시행령은 그 법령으로, 앞줄에서 든 법도 잇는다',()=>{
  const c=xref();
  assert.deepEqual(c.refs('「계약법」 제7조 및 같은 법 시행령 제26조'),['7→계약법','26→계약법 시행령']);
  assert.deepEqual(c.refs('「상법」 제391조(이사회의 결의)제2항, 동법 제391조의3'),['391→상법','391의3→상법']);
  assert.deepEqual(c.refs('「주택법」 시행령 제3조와 동법시행령 제4조'),['3→주택법 시행령','4→주택법 시행령']);
  const ctx={law:'',reg:'',self:''};
  c.refs('① 「전자정부법」 제38조','',{},{},ctx);
  assert.deepEqual(c.refs('② 동법 시행령 제5조','',{},{},ctx),['5→전자정부법 시행령']);
  assert.deepEqual(c.refs('노동법 제3조와 활동 제4조'),['3→노동법','4→자기']);
});

test('같은 규칙은 앞에 든 내규를 가리키고 없는 시행규칙을 지어내지 않는다',()=>{
  const c=xref(['취업규칙']);
  assert.deepEqual(c.refs('「취업규칙」 제5조 및 같은 규칙 제6조'),['5→취업규칙','6→취업규칙']);
  assert.deepEqual(c.refs('「감사규정」 제27조 및 같은 규정 시행령 제32조'),['27→감사규정','32→자기']);
});

test('나열: 띄어 쓴 항·조 제목이 끼어도 이어지고, 사전으로 찾은 내규명도 뒤 조문까지 잇는다',()=>{
  const c=xref(['취업규칙']);
  assert.deepEqual(c.refs('「근로기준법」 제60조 제1항 및 제61조'),['60→근로기준법','61→근로기준법']);
  assert.deepEqual(c.refs('「근로기준법」 제7조(강제 근로) 및 제9조'),['7→근로기준법','9→근로기준법']);
  assert.deepEqual(c.refs('취업규칙 제15조 및 제16조에 따르되 제3조는'),['15→취업규칙','16→취업규칙','3→자기']);
  assert.deepEqual(c.refs('취업규칙 제15조','',{},{},{law:'',reg:'',self:'취업규칙'}),['15→자기']);
});

test('용어 풀이는 링크를 만든 뒤에 넣는다(농지법의 「농지」가 법령명을 끊지 않게)',()=>{
  assert.doesNotMatch(html,/applyXref\(applyTermTooltip\(/);
});

test('○ 는 항목 불릿일 때만 새 줄로 나눈다',()=>{
  const ctx=vm.createContext({}); vm.runInContext(fn('_splitBullets'),ctx); const f=ctx._splitBullets;
  for(const s of ['분명하지 아니하면 ○○업무담당과장 등으로','원 장 : ○ ○ ○ (인)','○○도 ○○군 ○○면','□, ○, · 등과 같이','(해당란에 ○표)','20 년 ○ 월 ○ 일','공통 | ○ 추정가 5천만원 | ○ (센터장)'])
    assert.equal(f(s),s,s);
  assert.equal(f('다음과 같다. ○ 서울 ○ 부산'),'다음과 같다.\n○ 서울\n○ 부산');
  assert.equal(f('| ◦ 항공기를 이용하는 경우 ◦ 우회하는 경우 |'),'◦ 항공기를 이용하는 경우\n◦ 우회하는 경우');
});

test('연혁: 내규명 변경도 한 행이다',()=>{
  const ctx=vm.createContext({}); vm.runInContext(take('const _REV_RE=','\n').replace('const','var'),ctx);
  for(const s of ['제정','(타)개정','내규명 변경','(타)내규명 변경','내규명 변경 및 개정','내규명 변경 및 전부개정']) assert.ok(ctx._REV_RE.test(s),s);
  assert.ok(!ctx._REV_RE.test('내규명 변경에 따른 조치'));
});

test('빈 검색 응답은 담아 두지 않는다',()=>{
  const ctx=vm.createContext({}); vm.runInContext(fn('_intHasResult'),ctx);
  assert.equal(ctx._intHasResult({success:true,text:'',structured:[],name_matches:[]}),false);
  assert.equal(ctx._intHasResult({success:true,structured:[{}]}),true);
  assert.equal(ctx._intHasResult({success:true,annex_missing:{no:'3'}}),true);
});

test('자동완성: 목록이 비어 접을 때는 받는 중인 제안을 그만두지 않고, 검색할 때는 그만둔다',()=>{
  assert.match(fn('_acRender'),/if\(!items\.length\)\{ _acClose\(\)/);
  assert.match(html,/function _acHide\(\)\{ clearTimeout\(_acTimer\); _acSeq\+\+; _acClose\(\); \}/);
});

test('창이 열린 뒤 이동: 불러오는 동안 기다리고, 같은 문서에서 나중에 누른 조문이 이긴다',()=>{
  const timers=new Map(); let id=0; const pane={id:1,name:'가법',docType:'law',loading:true}, el={querySelector:()=>null};
  const ctx=vm.createContext({_rnorm:s=>s,_wsPanes:[pane],document:{getElementById:()=>el},
    setInterval:f=>{ timers.set(++id,f); return id; },clearInterval:i=>timers.delete(i)});
  vm.runInContext(take('const _wsJumpTimers','\nfunction _wsWhenReady')+fn('_wsWhenReady'),ctx);
  const tick=()=>[...timers.values()].forEach(f=>f()), got=[];
  ctx._wsWhenReady('가법','law',()=>{ got.push(3); return true; });
  ctx._wsWhenReady('가법','law',()=>{ got.push(28); return true; });
  for(let i=0;i<100;i++) tick();
  assert.deepEqual(got,[]); pane.loading=false; tick(); tick();
  assert.deepEqual(got,[28]); assert.equal(timers.size,0);
});

test('조문 머리는 본문 속 인용보다 줄 머리의 제목을 먼저 고른다',()=>{
  const ctx=vm.createContext({}); vm.runInContext(fn('_extractArtFromText'),ctx);
  const r=ctx._extractArtFromText('제1조(목적) 제5조(지급)에서 정한 것을 말한다.\n제5조(지급) 여비를 준다.\n제6조(기타) 끝','5');
  assert.match(r.content,/^여비를 준다/); assert.doesNotMatch(r.content,/끝/);
});

test('끌기는 터치 취소(pointercancel)에서도 끝난다',()=>{
  const n=(html.match(/document\.addEventListener\('pointerup',up\)/g)||[]).length;
  assert.ok(n>=4);
  assert.equal((html.match(/document\.addEventListener\('pointercancel',up\)/g)||[]).length,n);
  assert.equal((html.match(/document\.removeEventListener\('pointercancel',up\)/g)||[]).length,n);
});
