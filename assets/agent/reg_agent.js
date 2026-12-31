// 내규똑똑에 실린 판(scripts/sync_agent.py 가 만든다 — 손으로 고치지 말 것)
// 에이전트의 /api/… 호출은 내규똑똑 서버의 /agent/api/… 로 간다(agent_bridge.py).
function raApi(u){ u=String(u||''); return /^\/api\//.test(u)?(window.RA_API_BASE||'/agent')+u:u; }
function raPortal(){ let p=document.getElementById('raPortal'); if(!p){ p=document.createElement('div'); p.id='raPortal'; p.className='ra-scope ra-portal'; document.body.appendChild(p); } return p; }
// ══════════════════════════════════════════════════════════════════════════
// 규정 제·개정 에이전트 — 제정·개정 초안, 신구조문대비표, 영향 분석, 점검, 절차 안내
// 서버: reg_agent.py (/api/regagent/*). index.html 공용 헬퍼(escHtml·argAttr·_toast·
// _copyText·getAiSettings·openAiModal·_assistCloseBtn·closeAssist)를 사용한다.
// 작업 내용은 이 브라우저(localStorage)에만 저장한다.
// ══════════════════════════════════════════════════════════════════════════
// 작업 저장 칸 — 화면에서 고른 기관(ALIO)마다 따로(다른 기관으로 바꾸면 앞 기관의 작업이 섞여 나오지 않게). 저장소 내규 기관은 예전 칸 그대로
const RA_KEY='koat_regagent_v1'+(()=>{ try{ const o=typeof window!=='undefined'&&window.__ORG__; return o&&o.mode==='org'&&o.id?':'+o.id:''; }catch(e){ return ''; } })();
const RA_HANG='①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳㉑㉒㉓㉔㉕㉖㉗㉘㉙㉚㉛㉜㉝㉞㉟㊱㊲㊳㊴㊵㊶㊷㊸㊹㊺㊻㊼㊽㊾㊿';
// 하위 항목 기호: 가~하 다음은 거·너·더…(공문서 항목 기호 관례)
const RA_GANA=i=>'가나다라마바사아자차카타파하거너더러머버서어저처커터퍼허'[i]||String(i+1);
// 선 아이콘(24×24, stroke) — 이모지 대신 OS와 무관하게 같은 모양
const RA_IC={
  enact:'<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M12 11v6M9 14h6"/>',
  amend:'<path d="M13 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h4"/><path d="M13 3v5h5"/><path d="M18.5 12.5a2.1 2.1 0 0 1 3 3L16 21l-3.5 1 1-3.5z"/>',
  bulk:'<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/>',
  upper:'<path d="M3 21h18M5 21v-9M9.5 21v-9M14.5 21v-9M19 21v-9M2 10l10-6 10 6z"/>',
  check:'<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/><path d="m9 12 2 2 4-4"/>',
  proc:'<path d="M3 6l1.5 1.5L7 5M3 12l1.5 1.5L7 11M3 18l1.5 1.5L7 17"/><path d="M11 6h10M11 12h10M11 18h10"/>',
  agent:'<path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8zM5 3l.6 1.4L7 5l-1.4.6L5 7l-.6-1.4L3 5l1.4-.6z"/>',
  health:'<path d="M3 12h4l2-5 4 10 2-5h6"/>',
  graph:'<circle cx="5" cy="6" r="2.5"/><circle cx="19" cy="6" r="2.5"/><circle cx="12" cy="18" r="2.5"/><path d="M7.5 6h9M6.3 8.2l4.4 7.6M17.7 8.2l-4.4 7.6"/>',
  spark:'<path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/>',
  search:'<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  regs:'<path d="M4 5h2M4 12h2M4 19h2"/><path d="M9 5h11M9 12h11M9 19h11"/>',
  org:'<rect x="9" y="3" width="6" height="5" rx="1"/><rect x="3" y="16" width="6" height="5" rx="1"/><rect x="15" y="16" width="6" height="5" rx="1"/><path d="M12 8v4M6 16v-4h12v4"/>',
  terms:'<path d="M4 4h11a3 3 0 0 1 3 3v13H7a3 3 0 0 1-3-3z"/><path d="M4 17a3 3 0 0 1 3-3h11M8 8h6M8 11h4"/>',
  advise:'<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.4A8 8 0 1 1 21 12z"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.3 2.4c-.5.2-.8.6-.8 1.1V14M12 17h.01"/>',
  doc:'<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
  info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  alert:'<path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17h.01"/>',
  bad:'<circle cx="12" cy="12" r="9"/><path d="M15 9l-6 6M9 9l6 6"/>',
  arrow:'<path d="M5 12h14M13 6l6 6-6 6"/>',
  lock:'<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  ledger:'<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V3h6v1M9 10h6M9 14h6M9 18h3"/>',
  tick:'<path d="m5 12.5 4.5 4.5L19 7"/>',
  x:'<path d="M6 6l12 12M18 6 6 18"/>',
  tip:'<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
};
const RA_VR='<i class="ra-vr" aria-hidden="true"></i>';   // 메타 항목 사이의 얇은 세로 괘선(가운뎃점 대신)
function raIc(k,cls){ return `<svg class="ic${cls?' '+cls:''}" viewBox="0 0 24 24" aria-hidden="true">${RA_IC[k]||''}</svg>`; }
const RA_TABS=[
  ['agent','에이전트','한 문장으로 지시하면 끝까지 수행'],
  ['health','건강검진','기관 내규 진단·정비 우선순위'],
  ['regs','내규 목록','등록된 내규 찾아보기·바로 작업'],
  ['advise','내규 자문','질의에 근거 조문으로 답변'],
  ['terms','용어 사전','정의·동의어·내규 간 정의 불일치'],
  ['org','조직·권한','조직도·위원회·권한과 절차(누가·무엇을·언제)'],
  ['enact','제정','새 내규 초안 · 심의 사전검토 · 문서 세트'],
  ['amend','개정','수정안 · 신구조문대비표 · 인용 정정'],
  ['bulk','일괄 정비','바뀐 용어·명칭을 모든 내규에 반영'],
  ['upper','상위법 영향','상위법 개정 → 개정 후보 조문'],
  ['graph','인용 관계','내규 사이·법령과 내규의 인용 관계망'],
  ['proc','절차 안내','기관 제·개정 절차와 할 일'],
  ['ledger','작업 실적','저장한 산출물 · AI 활용 · 사람 검토'],
];
// 페이지 머리: 제목 + 작업 흐름(아이콘 칩). 설명 문장 대신 흐름으로 보여 준다
// 메뉴 묶음 — 처음 보는 사람은 ‘작업’ 넷만 보면 된다. 나머지는 접어 두고 쓰는 사람이 편다
const RA_NAV=[
  {id:'work',t:'작업',tabs:['agent','health','amend','enact']},
  {id:'more',t:'더 보기',fold:true,tabs:['regs','advise','terms','org','bulk','upper','graph','proc','ledger'],
   parts:[['찾아보기',['regs','advise','terms','org']],['정비 도구',['bulk','upper','graph']],['관리',['proc','ledger']]]},
];
// 이 화면을 싣는 호스트(예: 내규똑똑)가 메뉴를 나눠 보일 때: window.raHostNav(RA_NAV) 가 이번에 보일 묶음을 돌려준다.
// 없거나 잘못된 값이면 RA_NAV 그대로. 메뉴에서 뺀 화면도 raTab 으로는 그대로 열린다(어느 화면에 둘지는 호스트가 정한다)
// 호스트가 어떤 화면을 싣는지(예: 범용 내규똑똑은 기관별 절차 안내를 뺀다) — window.raHostTabOk(k). 없으면 모두
function raTabOk(k){ const f=typeof window!=='undefined'&&window.raHostTabOk; if(typeof f==='function'){ try{ return f(k)!==false; }catch(e){} } return true; }
// 제·개정 절차 안내(절차 탭·제정/개정 옆 절차 패널·절차 질문 안내)를 싣는가 — 기관마다 절차가 다른 범용 화면은 싣지 않는다
function raProcOn(){ return raTabOk('proc'); }
// 다음 동작(js)이 호스트가 싣지 않은 화면을 여는가 — “raTab('upper')” 처럼 화면을 여는 동작만 본다
function raActOk(js){ const m=/^raTab\('(\w+)'\)/.exec(String(js||'')); return !m||raTabOk(m[1]); }
function raActs(a){ return raArr(a).filter(x=>x&&raActOk(x[1])); }
function raNavGroups(){ const f=typeof window!=='undefined'&&window.raHostNav; if(typeof f==='function'){ try{ const g=f(RA_NAV); if(Array.isArray(g)) return g; }catch(e){} } return RA_NAV; }
// 처음 보는 사람이 메뉴 이름만으로 고르기 어려운 ‘작업’ 넷은 한 줄 설명을 늘 보여 준다
const RA_NAV_SUB={agent:'한 문장으로 맡기기',health:'우리 내규 상태 보기',amend:'있는 내규 고치기',enact:'새 내규 만들기'};
function raNavTab(k){ const t=RA_TABS.find(x=>x[0]===k); if(!t) return ''; const [,l,h]=t; return `<button class="ra-tab${RA.tab===k?' on':''}" data-k="${k}" ${RA.tab===k?'aria-current="page"':''} title="${_e(h)}" onclick="raTab('${k}')">${raIc(k)}<span class="ra-tab-t"><b>${l}${k==='health'&&raWatchNew().length?` <span class="ra-badge" aria-label="상위법 변경 ${raWatchNew().length}건">${raWatchNew().length}</span>`:''}</b>${RA_NAV_SUB[k]?`<small class="on">${_e(RA_NAV_SUB[k])}</small>`:`<small>${_e(h)}</small>`}</span></button>`; }
// 좁은 화면에서는 메뉴가 가로 한 줄이다 — 현재 메뉴가 화면 밖이면 메뉴 줄만 옆으로 넘겨 보이게 한다(페이지는 움직이지 않게)
function raNavShowOn(nav){ if(!nav||innerWidth>=1024) return; const on=nav.querySelector('.ra-tab.on'); if(!on) return;
  const l=on.offsetLeft-nav.offsetLeft, r=l+on.offsetWidth; if(l<nav.scrollLeft||r>nav.scrollLeft+nav.clientWidth) nav.scrollLeft=Math.max(0,l-(nav.clientWidth-on.offsetWidth)/2); }
function raNavHtml(grouped){
  if(!grouped) return RA_TABS.filter(t=>raTabOk(t[0])).map(t=>raNavTab(t[0])).join('');
  const open=(RA.ui&&RA.ui.nav)||{};
  return raNavGroups().map(g=>{ const on=!g.fold||open[g.id]||g.tabs.includes(RA.tab);     // 지금 보는 화면이 든 묶음은 펼친다
    // 항상 펼친 첫 묶음은 머리말을 두지 않는다(사이드바의 ‘작업’ 표시와 겹친다)
    return `<div class="ra-nav-g${on?'':' fold'}${g.small?' small':''}">`+(g.fold?`<button class="ra-nav-gh" onclick="raNavToggle('${g.id}')" aria-expanded="${on}">${_e(g.t)}<span class="ra-nav-chev" aria-hidden="true">${on?'▾':'▸'}</span></button>`:'')+
      `<div class="ra-nav-gb">${g.parts?g.parts.map(([t,ks])=>`<div class="ra-nav-sub">${_e(t)}</div>`+ks.map(raNavTab).join('')).join(''):g.tabs.map(raNavTab).join('')}</div></div>`; }).join('');
}
function raNavToggle(id){ RA.ui=RA.ui||{}; RA.ui.nav=RA.ui.nav||{}; const g=raNavGroups().find(x=>x.id===id); const on=RA.ui.nav[id]||(g&&g.tabs.includes(RA.tab)); RA.ui.nav[id]=!on; _raSave(); const nav=document.getElementById('raNav'); if(nav) nav.innerHTML=raNavHtml(true); }
const RA_PAGE={
  agent:['에이전트에게 맡기기',[['spark','한 문장 지시'],['search','대상 찾기'],['amend','초안'],['bulk','인용 영향'],['check','점검·심의'],['doc','문서 세트']]],
  regs:['내규 목록',[['search','찾기'],['doc','원문·조문'],['amend','개정'],['check','점검']]],
  advise:['내규 자문',[['advise','질의'],['search','근거 조문'],['doc','회신'],['amend','개정 연계']]],
  terms:['용어 사전',[['terms','정의 모음'],['search','동의어'],['alert','정의 불일치'],['amend','정비 착수']]],
  org:['조직·권한',[['org','조직도'],['advise','위원회 구성'],['proc','권한·절차'],['ledger','전결권자'],['bulk','옛 이름 정비']]],
  health:['규정 건강검진',[['search','전체 진단'],['health','점수·등급'],['upper','상위법·행정규칙 최신성'],['check','오류 목록·내규 하나 점검'],['amend','정비 착수']]],
  enact:['새 내규 제정',[['info','기본 정보'],['upper','위임 조항'],['search','유사 규정'],['spark','조문 초안'],['check','점검·심의'],['doc','문서 세트']]],
  amend:['내규 개정',[['search','조문 선택'],['spark','수정안'],['doc','대비표'],['bulk','인용 영향'],['check','점검·심의'],['doc','문서 세트']]],
  bulk:['용어·명칭 일괄 정비',[['search','용어 검색'],['bulk','조사까지 교정'],['doc','개정문·부칙']]],
  upper:['상위법 개정 영향 분석',[['upper','법령 개정'],['search','인용 조문'],['alert','개정 후보'],['amend','개정 착수'],['graph','법령 조문 지도']]],
  check:['내규 점검',[['search','없는 조문 인용'],['doc','내규명'],['alert','옛 명칭·직위'],['check','조 번호']]],
  graph:['내규 인용 관계',[['graph','영향 범위'],['bulk','간접 영향'],['upper','법령 관계망'],['alert','옛 명칭 인용'],['amend','정비 착수']]],
  proc:['제·개정 절차 안내',[['proc','해당 여부'],['check','단계 체크'],['doc','문서 준비']]],
  ledger:['작업 실적',[['spark','AI 결과'],['check','사람 검토'],['doc','업무 문서'],['ledger','실적 대장']]],
};
// 기관 프로필(org_config.json) — 기관명·기관장·내규관리 규칙·절차·심의기준. 서버 /api/regagent/config
let RA_ORG=null;
async function raLoadOrg(){
  try{ const d=await raGet('/api/regagent/config'); if(d&&d.org){ RA_ORG=d.org; RA_ORG._count=d.reg_count; RA_ORG._ledger=!!d.ledger; RA_ORG._law=d.law!==false; RA_ORG._compat=!!(d.compat&&d.compat.ready); RA_ORG._generic=!!d.mcp_only&&!d.reg_count; RA_ORG._ex=Array.isArray(d.examples)?d.examples.filter(x=>Array.isArray(x)&&x.length===2):[]; } }catch(e){}
  if(!RA_ORG||RA_ORG._fallback){ RA_ORG={_fallback:true,org_name:'○○기관',org_short:'기관',head:'기관장',deputy:'부기관장',reg_word:'내규',rules_name:'내규관리규칙',email_domain:'example.or.kr',notice_days:20,staff_days:7,rules_summary:[],review_criteria:[],procedure:{questions:[],steps:[]}};
    if((raLoadOrg._n=(raLoadOrg._n||0)+1)<=3) setTimeout(()=>raLoadOrg().then(()=>{ if(!RA_ORG._fallback&&document.getElementById('raBody')) raRender(); }),6000*raLoadOrg._n); }   // 한 번 못 받았다고 자리표시 기관으로 굳히지 않는다
  const sub=document.getElementById('orgSub'); if(sub){ sub.textContent=RA_ORG._generic?'기관 지정 없음':RA_ORG.org_name; sub.title=`${RA_ORG.org_name} ${RA_ORG.reg_word} 제정·개정 실무 지원`; }
  document.title=`규정 제·개정 에이전트 · ${RA_ORG.org_short}`;
}
// Gemini API 키 발급 페이지(Google AI Studio) — 키가 없을 때 화면 곳곳에서 바로 연다
const RA_KEY_URL='https://aistudio.google.com/apikey';
function raAiKeyNote(what){ return raHasAi()?'':`<div class="ra-note ra-keynote">${raIc('spark')}<span>${_e(what||'AI 키가 없으면 규칙 기반으로 처리합니다.')}</span><button class="svc-btn sm" onclick="openAiModal()">AI 설정</button></div>`; }   // 키 발급 링크는 AI 설정 창 안에
function raRules(){ return (RA_ORG&&RA_ORG.rules_known===false)?'':(RA_ORG&&RA_ORG.rules_name)||'내규관리규칙'; }
// 「내규 관리 규정」 — 기관에 그런 규정이 없으면 빈 문자열(앞에 붙일 말 pre 와 함께)
function raRulesQ(pre){ const r=raRules(); return r?(pre||'')+`「${r}」`:''; }
// 기관 프로필에 제·개정 절차(질문·단계)가 있는가 — ALIO 로 고른 기관은 없다
function raHasProc(){ const p=(RA_ORG||{}).procedure||{}; return !!((p.questions||[]).length||(p.steps||[]).length); }
// 문서 문장에 붙이는 근거 조항 — 기관 프로필 doc_refs 에서만 읽는다(다른 기관 문서에 농진원 조 번호가 박히지 않게). 비면 근거 문구를 통째로 뺀다
function raRef(k){ const r=RA_ORG&&RA_ORG.doc_refs; return raRules()&&r&&typeof r[k]==='string'?r[k].trim().replace(/\{reg\}/g,RA_ORG.reg_word||'내규'):''; }
function raRefP(k){ const r=raRef(k); return r?`(「${raRules()}」 ${r})`:''; }                    // “(「내규관리규칙」 제15조의3)”
function raRefBy(k){ const r=raRef(k); return r?`「${raRules()}」 ${r}에 따라 `:''; }             // “「내규관리규칙」 제15조의4에 따라 ”
function _raBlank(){
  return {tab:'agent',
    agent:{req:'',steps:[],plan:null,done:null,running:false},
    health:{law:{},f:{q:'',g:''}},
    enact:{review:null,title:'',category:'규칙',dept:'',effective:'',purpose:'',contents:'',dels:[],sim:null,refs:{},alioPre:null,draft:null,lint:null,docTab:'law',lawQ:'',lawArts:null,lawName:''},
    bulk:{old:'',neu:'',whole:true,res:null,sel:{},reason:''},
    amend:{src:'reg',pasteText:'',pasted:false,moves:'',review:null,slug:'',title:'',sel:{},selx:{},intent:'',effective:'',refText:'',changes:[],appx:[],mv:{},purpose:'',main:[],addenda:'',notes:[],impact:null,lint:null,docTab:'cmp',filter:'',abbr:true,lawStyle:'fine',fullRev:false,repeal:false,repealRefs:[]},
    upper:{law:'',arts:'',old:'',neu:'',res:null,map:{q:'',open:''}},
    check:{res:null,reg:'',one:null},
    regs:{q:'',cat:'',sort:'name',open:'',view:'arts',art:''},
    advise:{q:'',scope:'',res:null,hist:[],thread:[]},
    terms:{q:'',f:'all',open:'',syn:{}},
    org:{v:'units',q:'',open:'',actor:'',act:''},
    graph:{sel:''},
    proc:{ans:{},chk:{},plan:{}},
    me:{name:''},
    ledger:{items:[],srv:null},
    ui:{side:false,nav:{}}};
}
function raArr(x){ return Array.isArray(x)?x:[]; }
// 저장본·백업을 빈 상태 틀에 맞춘다 — 구역은 깊게 합치고, 틀과 자료형이 다른 값(손상·옛 형식)은 기본값으로
function _raNormalize(o){
  const B=_raBlank(); if(!o||typeof o!=='object'||Array.isArray(o)) return B;
  const isObj=x=>!!x&&typeof x==='object'&&!Array.isArray(x);
  const fit=(d,v)=>v===undefined?d:Array.isArray(d)?(Array.isArray(v)?v:d):d===null?(v===null||typeof v==='object'?v:null):isObj(d)?(isObj(v)?Object.assign({},d,v):d):typeof d===typeof v?v:d;
  const out=Object.assign({},o);
  Object.keys(B).forEach(k=>{ const d=B[k], v=o[k];
    if(isObj(d)){ const sec=isObj(v)?Object.assign({},v):{}; Object.keys(d).forEach(f=>{ sec[f]=fit(d[f],sec[f]); }); out[k]=sec; }
    else out[k]=fit(d,v); });
  const P=out.agent.plan;                                       // 옛 저장본의 잘못된 계획(목록 자리에 문자열 등)은 버린다
  if(P&&(typeof P!=='object'||['arts','articles','missing','reasoning'].some(k=>P[k]!=null&&!Array.isArray(P[k])))) out.agent.plan=null;
  return out;
}
function _raLoad(){
  try{ const o=JSON.parse(localStorage.getItem(RA_KEY)||'null'); if(o&&typeof o==='object') return _raNormalize(o); }catch(e){}
  return _raBlank();
}
function _raBoot(RA){ if(RA.tab==='check'){ RA.tab='health'; RA.health=Object.assign({},RA.health,{v:'errors'}); }   // 옛 ‘전체 점검’ 탭 저장본
RA.agent=Object.assign({req:'',steps:[],plan:null,done:null},RA.agent||{},{running:false}); (RA.agent.steps||[]).forEach(s=>{ if(s.st==='run') s.st='err'; }); RA.health=Object.assign({law:{},f:{q:'',g:''}},RA.health||{}); RA.advise=Object.assign({q:'',scope:'',res:null,hist:[],thread:[]},RA.advise||{}); RA.terms=Object.assign({q:'',f:'all',open:'',syn:{}},RA.terms||{}); RA.org=Object.assign({v:'units',q:'',open:'',actor:'',act:''},RA.org||{}); RA.ledger.srv=null;   // 기관 대장 집계는 열 때마다 새로 받는다
  return RA; }
let RA=_raBoot(_raLoad());
// 같은 기관을 다른 탭에서 고쳤으면, 보이지 않는 이 탭은 그 내용을 따라간다(옛 상태로 덮어쓰지 않게)
if(typeof addEventListener==='function') addEventListener('storage',e=>{ if(e.key!==RA_KEY||!e.newValue||!document.hidden||RA.agent.running) return;
  try{ const o=JSON.parse(e.newValue); if(!o||typeof o!=='object') return; clearTimeout(_raSaveT); _raSaveT=null; RA=_raBoot(_raNormalize(o)); if(document.getElementById('raBody')) raRender(); }catch(err){} });
setTimeout(()=>{ if(raArr((RA.ledger||{}).items).some(x=>x.pending)) raLedgerFlush(true); },3000);   // 지난번에 못 보낸 실적
let _raArtsErr='', _raArts=null, _raCatalog=null, _raSaveT=null, _raBusy={};
function _raSave(){ clearTimeout(_raSaveT); _raSaveT=setTimeout(()=>{ _raSaveT=null; try{ localStorage.setItem(RA_KEY, raStateJson()); }catch(e){ if(typeof _toast==='function') _toast('작업 내용을 저장하지 못했습니다(브라우저 저장 공간 부족).'); } },300); }
if(typeof addEventListener==='function') addEventListener('pagehide',()=>{ if(_raSaveT){ clearTimeout(_raSaveT); _raSaveT=null; try{ localStorage.setItem(RA_KEY, raStateJson()); }catch(e){} } });   // 입력 직후 닫아도 마지막 입력을 남긴다
// 저장본: 일괄 정비 결과가 크면(수백 KB) 빼고 저장한다 — 입력·선택은 남기고, 새로고침 뒤에는 다시 찾게 한다
let _raBulkJ={res:null,n:0};
function raStateJson(){
  const R=RA.bulk&&RA.bulk.res; if(R!==_raBulkJ.res) _raBulkJ={res:R, n:R?JSON.stringify(R).length:0};
  if(_raBulkJ.n<=200000) return JSON.stringify(RA);
  return JSON.stringify(Object.assign({},RA,{bulk:Object.assign({},RA.bulk,{res:null,resBig:true})}));   // 큰 결과는 저장하지 않고 표시만 남긴다
}
function raSet(path, val){ const ks=path.split('.'); let o=RA; for(let i=0;i<ks.length-1;i++) o=o[ks[i]]; o[ks[ks.length-1]]=val; _raSave();
  if(/^enact\.draft\.(text|addenda|purpose|main)$/.test(path)) raDirty('enact');
  if(/^enact\.(title|purpose|contents)$/.test(path)){ raDirty('enact'); raWizSync('enact');
    if(path==='enact.title'){ const c=raCatOf(val); if(c&&c!==RA.enact.category&&['규정','규칙','시행세칙','지침','요령','기준','예규'].includes(c)){ RA.enact.category=c; const el=document.querySelector('select[onchange*="enact.category"]'); if(el) el.value=c; } } }
  else if(path==='amend.intent') raWizSync('amend');
  else if(/^amend\.(addenda|purpose)$/.test(path)) raDirty('amend');
  else if(path==='bulk.old'||path==='bulk.neu') RA.bulk.only=null;
  else if(/^upper\./.test(path)) raUpperStaleSync(); }
// 조문을 고치면 이전 점검·심의 사전검토·표기 점검(구조가 바뀌면 영향 분석도) 결과를 버리고 다시 실행하라고 알린다
const _raEdit={};      // 고친 횟수 — 점검을 기다리는 동안 내용이 바뀌면 늦게 온 옛 결과를 버린다
const RA_STALE=()=>`<div class="ra-stale">${typeof raIc==='function'?raIc('info'):''}내용이 바뀌었습니다. 다시 실행하세요.</div>`;
function raHash(s){ s=String(s||''); let h=5381; for(let i=0;i<s.length;i++) h=(h*33^s.charCodeAt(i))>>>0; return s.length+'.'+h.toString(36); }
function raDirty(mode, structural){
  const S=RA[mode]; if(!S) return;
  _raEdit[mode]=(_raEdit[mode]||0)+1;
  if(S.rt){ S.rt=null; _raSave(); const b=document.getElementById('raRt'); if(b) b.innerHTML=raRtView(); raChkSumRefresh(); }   // ‘개정문 일치’가 고치기 전 글의 결과로 남지 않게
  const keys=['lint','review','nota'].concat(structural&&mode==='amend'?['impact']:[]);
  const had=keys.filter(k=>S[k]); if(!had.length) return;
  keys.forEach(k=>{ S[k]=null; }); _raSave();
  const note=RA_STALE();
  const ids={lint:'raLint',review:'raReview',impact:'raImpact'};
  had.forEach(k=>{ if(k==='nota'){ const b=document.getElementById('raNota'); if(b) b.innerHTML=raNotaView(mode); return; } const b=document.getElementById(ids[k]); if(b) b.innerHTML=note; });
}
const _e=s=>escHtml(String(s==null?'':s));
const _a=s=>argAttr(String(s==null?'':s));

// ── 공용 유틸 ───────────────────────────────────────────────────────────────
function raKey(no){ const m=String(no||'').match(/(\d+)(?:의(\d+))?/); return m?[+m[1],+(m[2]||0)]:[0,0]; }
function raCmp(a,b){ const x=raKey(a), y=raKey(b); return x[0]-y[0]||x[1]-y[1]; }
function raLbl(no){ const k=raKey(no); return `제${k[0]}조`+(k[1]?`의${k[1]}`:''); }
function raNormNo(s){   // “제7조의2제1항” → “7의2” (항·호 번호는 버린다)
  const t=String(s||'').replace(/\s+/g,'');
  const m=t.match(/(\d+)조(?:의(\d+))?/)||t.match(/^(?:제)?(\d+)(?:의(\d+))?/);
  return m?m[1]+(m[2]?'의'+m[2]:''):'';
}
function raJosa(w,p){ p=p||['은','는']; const c=String(w||'').trim().slice(-1); if(c==='%') return p[1]; if(p[0]==='으로'&&((c>='가'&&c<='힣'&&(c.charCodeAt(0)-0xAC00)%28===8)||/[178]/.test(c))) return p[1];   /* ㄹ 받침 뒤는 ‘로’(60일로) */ if(c>='가'&&c<='힣') return ((c.charCodeAt(0)-0xAC00)%28)?p[0]:p[1]; if(c>='0'&&c<='9') return '013678'.includes(c)?p[0]:p[1];   /* 숫자 끝(별표 2·제4조): 영일삼육칠팔은 받침 있음 */ return p[0]; }
// 끝 괄호는 떼고 본다: “… 규칙(구 직무발명 보상규칙)” → 규칙
function raKind(title){ const t=String(title||'').trim().replace(/\s*\([^()]*\)$/,''); for(const s of ['시행세칙','시행규칙','정관','조례','훈령','예규','고시','규정','규칙','세칙','지침','요령','기준','매뉴얼','강령']) if(t.endsWith(s)) return s==='시행규칙'?'규칙':s; return '규정'; }
// 시행일 기본 문구: 조례·규칙(자치법규)·고시는 “공포한 날”, 기관 내규는 “발령한 날”
function raEffDefault(kind){ return ['조례','고시'].includes(kind)||RA_ORG.reg_word==='자치법규'?'공포한 날':'발령한 날'; }
function raToday(add){ const d=new Date(); d.setDate(d.getDate()+(add||0)); return `${d.getFullYear()}. ${d.getMonth()+1}. ${d.getDate()}.`; }
function raAi(){ const s=getAiSettings(); const p=s.provider||''; return p?{provider:p, api_key:s['key_'+p]||'', model:s['model_'+p]||''}:{}; }
function raHasAi(){ const s=getAiSettings(); const p=s.provider||''; return !!(p&&(s['key_'+p]||p==='ollama'||(p==='compat'&&RA_ORG._compat!==false))); }   // 사내·공통기반 모델은 서버에 주소가 있으면 키 없이
const RA_FETCH_MS=120000;          // AI 초안(최대 약 1분)보다 넉넉하게
async function raPost(url, body){
  const s=getAiSettings(); const h={'Content-Type':'application/json'};
  if(s.key_gemini) h['X-Gemini-Key']=s.key_gemini;     // 유사 규정 의미 검색(헤더로만 전달)
  const ac=typeof AbortController!=='undefined'?new AbortController():null, to=ac?setTimeout(()=>ac.abort(),RA_FETCH_MS):0;   // 서버가 끝내 답하지 않으면 끊는다
  let r; try{ r=await fetch(raApi(url),{method:'POST',headers:h,body:JSON.stringify(body||{}),signal:ac?ac.signal:undefined}); }
  catch(e){ return {success:false,error:e&&e.name==='AbortError'?'서버 응답이 너무 늦어 멈췄습니다. 잠시 뒤 다시 시도하세요.':'서버에 연결하지 못했습니다. 네트워크를 확인하세요.'}; }
  finally{ clearTimeout(to); }
  let d={}; try{ d=await r.json(); }catch(e){ d={success:false,error:`서버 응답 오류(${r.status})`}; }
  if(!r.ok && d.success!==false) d.success=false;
  return d;
}
async function raGet(url){
  let r; try{ r=await fetch(raApi(url)); }catch(e){ return {success:false,error:'서버에 연결하지 못했습니다. 네트워크를 확인하세요.'}; }
  try{ return await r.json(); }catch(e){ return {success:false,error:`서버 응답 오류(${r.status})`}; }
}
// 같은 작업의 중복 실행(더블클릭 등)을 막는다. 실행 중이면 false
async function raOnce(key, fn){
  if(_raBusy['once:'+key]){ _toast('이미 처리 중입니다. 잠시 기다려 주세요.'); return false; }
  _raBusy['once:'+key]=true;
  try{ await fn(); } finally{ _raBusy['once:'+key]=false; }
  return true;
}
// 작업 세대: 대상 내규를 바꾸거나 새로 시작하면 올라가고, 그 전에 보낸 요청의 응답은 버린다
const _raGen={enact:0, amend:0};
function raGenBump(mode){ _raGen[mode]=(_raGen[mode]||0)+1; }
function raSpin(t){ return `<div class="assist-loading" role="status"><div class="spinner"></div><span>${_e(t)}</span></div>`; }
function raErr(msg, needKey){ return `<div class="ra-err" role="alert">${raIc('alert')}<span>${_e(msg)}</span>${needKey?` <button class="svc-btn sm" onclick="openAiModal()">${raIc('spark')}AI 설정</button>`:''}</div>`; }
// ── 인포그래픽 부품 — 숫자·비율은 그림으로, 설명은 ⓘ 툴팁으로 ─────────────────
// 색조(tone): ok 양호 · warn 주의 · serious 경고 · bad 위험 · acc 강조(파랑) · n 중립 — 색만으로 뜻을 전하지 않도록 항상 글자와 함께 쓴다
function raTip(t){ return `<span class="ra-tip" tabindex="0" role="note" aria-label="${_e(t)}" data-tip="${_e(t)}" onkeydown="if(event.key==='Escape'){event.stopPropagation();this.blur();}">${raIc('info')}</span>`; }
function raFlow(f){ return f.length?`<ol class="ra-flow" aria-label="이 화면의 순서"><li class="ra-flow-h" aria-hidden="true">이 화면의 순서</li>`+f.map(([ic,l])=>`<li>${_e(l)}</li>`).join('')+`</ol>`:''; }
function raStats(items){
  return `<div class="ra-stats">`+items.map(x=>`<div class="ra-stat t-${x.tone||'n'}"${x.tip?` title="${_e(x.tip)}"`:''}><b>${x.v}</b><span>${_e(x.l)}</span></div>`).join('')+`</div>`;
}
function raStack(segs, label){
  const tot=segs.reduce((s,x)=>s+(x.n||0),0);
  return `<div class="ra-stack" role="img" aria-label="${_e((label||'')+' '+segs.map(s=>s.l+' '+s.n).join(', '))}">`+
    `<div class="ra-stack-b">${tot?segs.filter(s=>s.n).map(s=>`<i class="t-${s.tone}" style="flex:${s.n}" title="${_e(s.l)} ${s.n}"></i>`).join(''):'<i class="t-n" style="flex:1"></i>'}</div>`+
    `<div class="ra-stack-l">${segs.map(s=>`<span class="t-${s.tone}"><i></i>${_e(s.l)} <b>${s.n}</b></span>`).join('')}</div></div>`;
}
// 가로 막대: rows=[{l, n, tone} | {l, parts:[{n,tone,l}]}] — 막대 길이는 최댓값 기준
function raBars(rows, unit, label){
  const tot=r=>r.parts?r.parts.reduce((s,p)=>s+p.n,0):r.n;
  const mx=Math.max(1,...rows.map(tot));
  return `<div class="ra-bars" role="${rows.some(r=>r.go)?'group':'img'}" aria-label="${_e(label||'')}">`+rows.map(r=>{
    const parts=r.parts||[{n:r.n,tone:r.tone||'acc'}];
    return `<div class="ra-bar"${r.go?` role="button" tabindex="0" onclick="${r.go}" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();this.click()}"`:''}><span class="ra-bar-l" title="${_e(r.l)}">${_e(r.l)}</span>`+
      `<span class="ra-bar-t">${parts.filter(p=>p.n).map(p=>`<i class="t-${p.tone}" style="width:${p.n/mx*100}%"${p.l?` title="${_e(p.l)} ${p.n}"`:''}></i>`).join('')}</span><span class="ra-bar-n">${tot(r)}${unit||''}</span></div>`; }).join('')+`</div>`;
}
// 원형 게이지(점수·진행률)
function raRing(v, max, tone, center, sub){
  const r=34, c=2*Math.PI*r, p=Math.max(0,Math.min(1,(+v||0)/(max||1)));
  return `<svg class="ra-ring" viewBox="0 0 84 84" role="img" aria-label="${_e(sub||'')} ${v}/${max}"><circle cx="42" cy="42" r="${r}" class="ra-ring-bg"/>`+
    `<circle cx="42" cy="42" r="${r}" class="ra-ring-fg t-${tone}" stroke-dasharray="${(c*p).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 42 42)"/>`+
    `<text x="42" y="${sub?44:48}" text-anchor="middle" class="ra-ring-v">${center}</text>${sub?`<text x="42" y="60" text-anchor="middle" class="ra-ring-s">${_e(sub)}</text>`:''}</svg>`;
}
// 받지 못했으면(기관 준비 중 409·서버 오류·연결 끊김) 빈 목록을 캐시하지 않는다 — 다음 호출이 다시 받는다. 동시 호출은 한 요청을 함께 기다린다
async function raCatalog(){ if(_raCatalog) return _raCatalog;
  if(!raCatalog._p) raCatalog._p=raGet('/api/regagent/catalog').then(d=>{ if(d&&d.success!==false&&Array.isArray(d.regs)) _raCatalog=d.regs; return d; }).finally(()=>{ raCatalog._p=null; });
  const d=await raCatalog._p; return _raCatalog||((d&&d.regs)||[]); }
// 다른 탭(내규 등록)에서 돌아오면 목록이 바뀌었는지 조용히 확인하고, 바뀌었으면 목록·관계·조문 캐시를 새로 받는다
if(typeof document!=='undefined'&&document.addEventListener) document.addEventListener('visibilitychange',async()=>{
  if(document.visibilityState!=='visible'||!_raCatalog||raCatalog._chk) return; raCatalog._chk=1;
  try{ const d=await raGet('/api/regagent/catalog'); const regs=(d&&d.regs)||null;
    const sig=x=>x.map(r=>r.slug+'|'+(r.rev_date||'')+'|'+r.live).join(',');
    if(regs&&_raCatalog&&sig(regs)!==sig(_raCatalog)){ _raCatalog=regs; _raCompat=null; _raRel={}; _raRegArts={}; _raRegHits=null; _raHealth=null; _raGraph=null; _raLawNet=null; _raLnLay={}; _raLawMap=null; _raTerms=null; _raCfAll=null; raRegsView._h=0;
      if(RA.tab==='regs') raRerender('regs'); _toast(`${RA_ORG.reg_word} 목록이 바뀌어 새로 불러왔습니다.`); }
  } finally{ raCatalog._chk=0; }
});
// 고른 기관이면 그 기관 원문 주소로 — 쿠키(다른 탭에서 바뀜)에 기대지 않게
function raOrgId(){ try{ const o=typeof window!=='undefined'&&window.__ORG__; return o&&o.mode==='org'&&o.id?String(o.id):''; }catch(e){ return ''; } }
function raRegUrl(slug){ const o=raOrgId(); return (o?'/org-regs/'+encodeURIComponent(o)+'/':'/regulations/')+encodeURIComponent(slug)+'/index.html'; }

// 조문 객체 ↔ 텍스트
function raArtText(a){
  if(a.raw) return String(a.text||'');                          // 별표·서식 블록(머리 줄+내용)은 조 표기 없이 그대로
  if(a.deleted||a.type==='delete') return `${raLbl(a.no)} 삭제`;
  const lines=String(a.body||'').split('\n');
  return `${raLbl(a.no)}${a.title?`(${a.title})`:''} ${lines[0]||''}`.trimEnd()+(lines.length>1?'\n'+lines.slice(1).join('\n'):'');
}
function raParse(text){
  const out=[], chapters=[]; let cur=null, chap='', zone='body'; const add=[], apx=[];
  String(text||'').replace(/\r/g,'').split('\n').forEach(raw=>{
    const ln=raw.trim(); if(!ln) return;
    if(zone==='apx'){ apx.push(ln); return; }
    if(/^[\[［〔【<＜]\s*(?:별표|별지)/.test(ln) && (out.length||zone==='add')){ zone='apx'; apx.push(ln); return; }   // [별표 1] 이후는 별표·서식
    if(zone==='add'){ add.push(ln); return; }
    if(/^[<＜【〔\[［]?\s*부\s*칙\s*(?:$|[>＞】〕\]］<〈(（＜［\[]|\d{4}\s*[.\-년])/.test(ln)){ zone='add'; add.push(ln); return; }
    const mc=ln.match(/^제\s*\d+\s*(장|절|관|편)\s*\S.{0,38}$/);
    if(mc && !/[.。]$/.test(ln) && !/^제\s*\d+\s*조/.test(ln)){ chap=ln; chapters.push(ln); return; }
    const m=ln.match(/^제\s*(\d+)\s*조(?:\s*의\s*(\d+))?\s*(?:[(（]((?:[^()（）]|[(（][^()（）]{0,40}[)）]){0,60}|[^)）]{0,60})[)）])?\s*(.*)$/);   // 제목 안의 괄호 한 겹(‘구성(등)’)까지
    if(m && (m[3]!=null || /^[<＜〔\[]?\s*삭\s*제/.test(m[4]||'')) && !(m[3]!=null && /^(?:에|의|을|를|과|와|로|으로|및|또는|에서|에도|에는)(?=\s|$|[,.])/.test(m[4]||''))){   // “제3조(정의)에 따른…”은 본문
      cur={no:m[1]+(m[2]?'의'+m[2]:''), title:(m[3]||'').trim(), body:(m[4]||'').trim(), chapter:chap, deleted:/^[<＜〔\[]?\s*삭\s*제\s*(?:[<＜〔\[(（][^)）>＞〕\]]{0,40}[)）>＞〕\]]|\d{4}\s*\.\s*\d{1,2}\s*\.\s*\d{1,2}\s*\.?)?\s*$/.test(m[4]||'')};
      if(cur.deleted) cur.body='';
      out.push(cur); return;
    }
    if(cur) cur.body+=(cur.body?'\n':'')+ln;
  });
  return {articles:out, chapters, addenda:add.join('\n'), appendix:apx.join('\n')};
}
function raDraftText(arts){
  let chap='', out=[];
  arts.forEach(a=>{ if(a.chapter && a.chapter!==chap){ chap=a.chapter; out.push('', a.chapter); } out.push(raArtText(a)); });
  return out.join('\n').trim();
}

// ── 비교(신구조문대비표) ────────────────────────────────────────────────────
function raLcs(A,B,eq){
  const n=A.length, m=B.length;
  if(n*m>250000) return null;
  const dp=Array.from({length:n+1},()=>new Uint16Array(m+1));
  for(let i=n-1;i>=0;i--) for(let j=m-1;j>=0;j--) dp[i][j]=eq(A[i],B[j])?dp[i+1][j+1]+1:Math.max(dp[i+1][j],dp[i][j+1]);
  const ops=[]; let i=0,j=0;
  while(i<n&&j<m){ if(eq(A[i],B[j])){ ops.push(['=',A[i],B[j]]); i++; j++; } else if(dp[i+1][j]>=dp[i][j+1]) ops.push(['-',A[i++],null]); else ops.push(['+',null,B[j++]]); }
  while(i<n) ops.push(['-',A[i++],null]); while(j<m) ops.push(['+',null,B[j++]]);
  return ops;
}
// 천 단위 쉼표는 나누지 않는다 — “25,000 → 30,000”에서 앞 두 자리만 밑줄이 그어지지 않게
function raTok(s){ return String(s||'').split(/(\s+|(?<!\d),|,(?!\d{3}(?!\d))|[.·()「」“”"'<>])/).filter(x=>x!==''); }
function raWordDiff(a,b){
  const ops=raLcs(raTok(a),raTok(b),(x,y)=>x===y);
  if(!ops) return [`<u class="ra-d">${_e(a)}</u>`,`<u class="ra-i">${_e(b)}</u>`];
  let L='',R='';
  ops.forEach(([o,x,y])=>{ if(o==='='){ L+=_e(x); R+=_e(y); } else if(o==='-') L+=/^\s+$/.test(x)?_e(x):`<u class="ra-d">${_e(x)}</u>`; else R+=/^\s+$/.test(y)?_e(y):`<u class="ra-i">${_e(y)}</u>`; });
  return [L.replace(/<\/u>(\s*)<u class="ra-d">/g,'$1').replace(/<\/u>(\s*)<u class="ra-i">/g,'$1'), R.replace(/<\/u>(\s*)<u class="ra-i">/g,'$1').replace(/<\/u>(\s*)<u class="ra-d">/g,'$1')];
}
function raPrefix(line){ const m=String(line).match(/^(제\s*\d+\s*조(?:의\s*\d+)?\s*(?:\([^)]*\))?\s*)?([①-⑳㉑-㉟㊱-㊿]\s*)?(\d{1,2}\.\s*|[가-하]\.\s*)?/); return (m&&m[0])||''; }
// 바뀐 줄 묶음에서 현행 줄과 개정 줄을 짝짓는다. 줄 수가 같으면 차례대로,
// 다르면(항 신설·삭제로 번호가 밀린 경우) 항·호 기호를 뺀 낱말이 가장 많이 겹치는 줄끼리 순서를 지켜 짝짓는다
function raPairLines(dels, ins){
  if(dels.length===ins.length) return dels.map((d,i)=>[d,ins[i]]);
  const words=x=>new Set(raTok(String(x).slice(raPrefix(x).length)).filter(t=>t.trim()));
  const sim=(a,b)=>{ const A=words(a), B=words(b); if(!A.size||!B.size) return 0; let n=0; A.forEach(t=>{ if(B.has(t)) n++; }); return n/Math.max(A.size,B.size); };
  const out=[]; let j=0;
  dels.forEach(d=>{ let best=-1, bs=0.34;
    for(let k=j;k<ins.length;k++){ const v=sim(d,ins[k]); if(v>bs){ bs=v; best=k; } }
    if(best<0){ out.push([d,null]); return; }
    for(;j<best;j++) out.push([null,ins[j]]);
    out.push([d,ins[best]]); j=best+1; });
  for(;j<ins.length;j++) out.push([null,ins[j]]);
  return out;
}
// 한 조문의 현행/개정 → [oldHtml, newHtml, oldPlain, newPlain]
function raCmpCell(oldA, newA, abbr){
  if(!oldA){ const t=raArtText(newA); return ['&lt;신 설&gt;', `<u class="ra-i">${_e(t).replace(/\n/g,'<br>')}</u>`, '<신 설>', t]; }
  const ot=raArtText(oldA);
  if(!newA || newA.type==='delete'){ const lb=oldA.raw?oldA.id:raLbl(oldA.no); return [`<u class="ra-d">${_e(ot).replace(/\n/g,'<br>')}</u>`, `${_e(lb)} &lt;삭 제&gt;`, ot, `${lb} <삭 제>`]; }
  const nt=raArtText(newA);
  const OL=ot.split('\n'), NL=nt.split('\n');
  const ops=raLcs(OL,NL,(x,y)=>x.trim()===y.trim())||[...OL.map(x=>['-',x,null]),...NL.map(y=>['+',null,y])];
  const L=[],R=[],LP=[],RP=[];
  for(let k=0;k<ops.length;){
    const op=ops[k];
    if(op[0]==='='){
      const keep=abbr?(raPrefix(op[1])+'(생 략)').trim():op[1];       // 줄여 쓰기: 현행은 “(생 략)”, 개정안은 “(현행과 같음)”
      L.push(_e(keep)); LP.push(keep);
      const same=abbr?(raPrefix(op[2])+'(현행과 같음)').trim():op[2];
      R.push(_e(same)); RP.push(same); k++; continue;
    }
    const dels=[], ins=[];
    while(k<ops.length&&ops[k][0]!=='='){ if(ops[k][0]==='-') dels.push(ops[k][1]); else ins.push(ops[k][2]); k++; }
    raPairLines(dels, ins).forEach(([d,s])=>{
      const HD=/^제\s*\d+\s*조(?:의\s*\d+)?\s*(?:\([^)]*\))?\s*/, hd=d!=null&&s!=null?[(d.match(HD)||[''])[0],(s.match(HD)||[''])[0]]:null;
      const pre=t=>raPrefix(t).replace(HD,'').trim();
      if(hd&&abbr&&hd[0]&&d.slice(hd[0].length).trim()&&d.slice(hd[0].length).trim()===s.slice(hd[1].length).trim()){   // 조 제목만 바뀜
        const [x,y]=raWordDiff(hd[0].trim(),hd[1].trim()), m=pre(d.slice(hd[0].length)), sp=m?' '+m+' ':' ';
        L.push(x+_e(sp)+'(생 략)'); R.push(y+_e(sp)+'(현행과 같음)'); LP.push(hd[0].trim()+sp+'(생 략)'); RP.push(hd[1].trim()+sp+'(현행과 같음)'); }
      else if(d!=null&&s!=null&&/^[<＜〔\[]?\s*삭\s*제\s*[>＞〕\]]?\s*$/.test(s.slice(raPrefix(s).length))){   // 입안자가 “삭제”로 고친 항·호 → “③ <삭 제>”
        const pf=raPrefix(s).trim(); L.push(`<u class="ra-d">${_e(d)}</u>`); LP.push(d); R.push(`${pf?_e(pf)+' ':''}&lt;삭 제&gt;`); RP.push(`${pf?pf+' ':''}<삭 제>`); }
      else if(abbr&&d!=null&&s!=null&&raPrefix(d)!==raPrefix(s)&&d.slice(raPrefix(d).length).trim()===s.slice(raPrefix(s).length).trim()){   // 번호만 밀린 항·호
        // 조 머리(‘제10조(제목) ①’)는 떼고 항·호·목 번호로 가리킨다 — 항이 하나뿐이던 조에 ①이 붙으면 ‘(현행 제10조와 같음)’
        const pd=raPrefix(d).trim(), ps=raPrefix(s).trim(), pn=pd.replace(HD,'').trim(), an=(pd.match(/^제\s*\d+\s*조(?:의\s*\d+)?/)||[''])[0].replace(/\s+/g,''),
          hi=RA_HANG.indexOf(pn[0]), ref=!pn?`${an}와`:hi>=0?`제${hi+1}항과`:(/^\d+/.test(pn)?`제${parseInt(pn)}호와`:`${pn.replace('.','')}목과`);
        L.push(_e(`${pd} (생 략)`)); LP.push(`${pd} (생 략)`); R.push(`<u class="ra-i">${_e(ps)}</u> (현행 ${_e(ref)} 같음)`); RP.push(`${ps} (현행 ${ref} 같음)`); }
      else if(d!=null&&s!=null){ const [x,y]=raWordDiff(d,s); L.push(x); R.push(y); LP.push(d); RP.push(s); }
      else if(d!=null){ const pf=raPrefix(d).replace(/^제\s*\d+\s*조(?:의\s*\d+)?\s*(?:\([^)]*\))?\s*/,'').trim();   // 항·호 번호는 남긴다(“3. <삭 제>”)
        L.push(`<u class="ra-d">${_e(d)}</u>`); LP.push(d); R.push(`${pf?_e(pf)+' ':''}&lt;삭 제&gt;`); RP.push(`${pf?pf+' ':''}<삭 제>`); }
      else { L.push('&lt;신 설&gt;'); LP.push('<신 설>'); R.push(`<u class="ra-i">${_e(s)}</u>`); RP.push(s); }
    });
  }
  return [L.join('<br>'), R.join('<br>'), LP.join('\n'), RP.join('\n')];
}

// ══════════════════════════════════════════════════════════════════════════
// 진입·틀
// ══════════════════════════════════════════════════════════════════════════
function openRegAgent(tab){
  if(!RA_ORG){ const p0=document.getElementById('assistantPanel'); if(p0) p0.innerHTML=raSpin('기관 설정을 불러오는 중…'); raLoadOrg().then(()=>openRegAgent(tab)); return; }
  if(typeof wsBackToList==='function') wsBackToList();
  document.querySelector('.main-content').classList.add('assist-on');
  document.querySelectorAll('.sm-item.active').forEach(el=>el.classList.remove('active'));
  const t=document.getElementById('smRegAgent'); if(t) t.classList.add('active');
  _assistMode='regagent';
  if(tab) RA.tab=tab;
  if(!RA_PAGE[RA.tab]) RA.tab='agent';                             // 없어졌거나 모르는 탭 이름이면 빈 화면 대신 첫 화면
  const p=document.getElementById('assistantPanel');
  const nav=document.getElementById('raNav');
  const tabs=raNavHtml(!!nav);
  if(nav){ nav.innerHTML=tabs; raNavShowOn(nav); }
  let [pt,pf]=RA_PAGE[RA.tab]||['',[]]; if(RA.tab==='enact'||RA.tab==='amend') pf=[];
  const ph=(RA_TABS.find(x=>x[0]===RA.tab)||[])[2]||'';
  const ai=raHasAi()?`<button class="ra-pill ok ra-ai-pill" onclick="openAiModal()" title="AI 모델·키를 바꾸려면 누르세요">${raIc('spark')}AI 연결됨</button>`:`<button class="ra-pill ra-ai-pill" onclick="openAiModal()" title="AI 키를 넣으면 초안·수정안·검토의견을 AI가 씁니다">${raIc('spark')}AI 미설정</button>`;   // 키 발급 링크는 AI 설정 창 안에
  p.innerHTML=(nav?'':`<nav class="ra-tabs" aria-label="에이전트 기능">${tabs}</nav>`)+
    `<header class="ra-page"><div class="ra-page-t"><h1 title="${_e(ph)}">${_e(pt)}</h1></div><div class="ra-page-a"><button class="ra-pill ra-help-btn" onclick="raHelpOpen()" aria-haspopup="dialog">${raIc('info')}도움말</button>${ai}</div></header>`+
    `<div id="raBody" class="ra-body"></div><div id="raNext" class="ra-next-wrap"></div>`;
  raOrgCard();
  raRender();
  raNextWatch();
}
// ── 다음 할 일 안내(화면 아래에 붙어 따라오는 막대) ──────────────────────────
// 어디까지 왔는지(메뉴 › 단계 n/N), 다음에 무엇을 하는지, 왜 아직 못 넘어가는지를 늘 보여 주고 이전·다음 단추를 둔다.
// 제정·개정은 단계(RA_WIZ), 에이전트는 실행 결과의 다음 동작(RA.agent.done.acts), 건강검진은 가장 먼저 볼 내규,
// 그 밖의 메뉴는 이어서 할 만한 작업을 안내한다. 막대가 가리키는 단추·입력칸이 이미 화면에 보이면 겹치지 않게 숨긴다.
const RA_NEXT_TAB={regs:['amend','개정하기'],advise:['amend','개정으로 이어 가기'],terms:['bulk','일괄 정비로 바꾸기'],org:['proc','절차 안내 보기'],
  bulk:['ledger','작업 실적 보기'],upper:['amend','개정 후보 고치기'],graph:['amend','개정하기'],proc:['amend','개정 시작하기'],ledger:['agent','새 작업 맡기기']};
function raNextModel(){
  const t=RA.tab, lbl=(RA_TABS.find(x=>x[0]===t)||[])[1]||'';
  if(t==='amend'||t==='enact'){
    const W=raWizSteps(t), i=raWizStep(t), nx=W[i+1], gate=nx?raWizGate(t,i+1):'';
    return {dock:'.ra-wiz-nav', crumb:[lbl,`${i+1}/${W.length} ${W[i].t}`], dots:W.map((w,k)=>({t:w.t,on:k===i,done:raWizDone(t,k)})),
      hint:nx?(gate?gate:`다음은 “${nx.t}” — ${nx.d}`):`마지막 단계입니다. ${W[i].d}`, lock:!!gate,
      prev:i>0?{l:'이전',js:`raWizGo('${t}',${i-1})`,title:`이전: ${W[i-1].t}`}:null,
      next:nx?{l:`다음: ${nx.t}`,js:`raWizGo('${t}',${i+1})`,off:!!gate}:null};
  }
  if(t==='agent'){
    const G=RA.agent||{};
    if(G.running) return {crumb:[lbl,'실행 중'], hint:'에이전트가 단계를 차례로 진행하고 있습니다. 끝나면 다음 할 일을 여기에 알려 드립니다.', busy:true};
    if(G.ask) return null;                                         // 되묻는 카드를 가리지 않게
    const acts=raActs((G.done||{}).acts);
    if(acts.length){ const p=acts.find(a=>a[2])||acts[0], q=acts.find(a=>a!==p);
      return {dock:'.ra-ag-done', crumb:[lbl,'결과 확인'], hint:(G.done.title||'')+(q?' — 결과를 열어 바뀐 곳을 확인하세요.':''), alt:q?{l:q[0],js:q[1]}:null, next:{l:p[0],js:p[1]}}; }
    return {dock:'.ra-ag-box', crumb:[lbl,'지시하기'], hint:'고칠 내용을 한 문장으로 적고 “에이전트 실행”을 누르세요. 대상 찾기부터 수정안·점검·문서까지 이어서 합니다.',
      next:{l:'지시 적으러 가기',js:"raNextFocus('raAgIn')"}};
  }
  if(t==='health'){
    if(!_raHealth&&_raHealthFail&&!_raBusy.health) return {crumb:[lbl,'진단 실패'], hint:'진단하지 못했습니다. 다시 시도하세요.', next:{l:'다시 시도',js:'raHealthLoad()'}};
    if(!_raHealth) return {crumb:[lbl,'진단 중'], hint:`${RA_ORG.reg_word} 전체를 진단하고 있습니다.`, busy:true};
    if((RA.health||{}).v&&RA.health.v!=='diag') return {crumb:[lbl,'세부 보기'], hint:'진단 요약으로 돌아가 정비 우선순위를 확인하세요.', next:{l:'진단 요약 보기',js:"raNextHealthDiag()"}};
    const top=raArr(_raHealth.rows).find(r=>raHealthScored(r)&&raArr(r.reasons).length);
    if(top) return {crumb:[lbl,'우선순위 확인'], hint:`가장 먼저 볼 ${RA_ORG.reg_word}: 「${top.title}」 ${top.grade}등급 — 문제를 열어 고칠 곳을 고르면 개정으로 이어집니다.`,
      next:{l:'1순위 문제 보기',js:`raNextHealth('${_a(top.slug)}')`}, alt:{l:'개정 열기',js:"raTab('amend')"}};
    if(_raHealth.unread) return {crumb:[lbl,'원문 확인 필요'], hint:'조문을 읽지 못한 문서가 있습니다. 점수를 매기기 전에 원문을 확인하세요.', next:{l:'원문 확인 목록',js:"raHealthJump('unread')"}};
    return {crumb:[lbl,'진단 요약'], hint:'채점한 문서에 정비 후보가 없습니다. 점검 제외 문서는 따로 확인할 수 있습니다.', next:{l:'전체 진단표',js:"raHealthJump('')"}};
  }
  if(t==='advise'&&!RA.advise.res) return null;                       // 묻기 전에는 이어 갈 것이 없다 — 입력칸·단추를 가리지 않게
  const n0=RA_NEXT_TAB[t], n=n0&&raTabOk(n0[0])?n0:null, d=(RA_TABS.find(x=>x[0]===t)||[])[2]||'';
  return {crumb:[lbl], hint:d, plain:true, next:n?{l:n[1],js:`raTab('${n[0]}')`}:null};   // plain: 안내 없이 탭 설명만 — 휴대폰에선 한 줄로
}
function raNextHealthDiag(){ RA.health.v='diag'; _raSave(); raRerender('health'); window.scrollTo({top:0}); }
function raNextFocus(id){ const el=document.getElementById(id); if(!el) return; el.scrollIntoView({behavior:'smooth',block:'center'}); el.focus({preventScroll:true}); }
function raNextHealth(slug){ if(!((RA.health||{}).open||{})[slug]) raHealthOpen(slug,'all'); const el=document.getElementById('raHp-'+slug); if(el) el.scrollIntoView({behavior:'smooth',block:'start'}); }
function raNextBtn(b, cls){ return b?`<button class="svc-btn ${cls}" ${b.off?'disabled aria-disabled="true"':''} ${b.title?`title="${_e(b.title)}"`:''} onclick="${_e(b.js)}">${_e(b.l)}</button>`:''; }
function raNextHtml(){
  const m=raNextModel(); if(!m||(!m.next&&!m.prev&&(!m.hint||m.plain))) return '';   // 누를 것이 없는 탭 설명은 자리를 차지하지 않는다
  const crumb=m.crumb.filter(Boolean).map((c,k,a)=>k===a.length-1?`<b>${_e(c)}</b>`:`<span>${_e(c)}</span>`).join('<i aria-hidden="true">›</i>');
  const dots=m.dots?`<span class="ra-next-dots" aria-hidden="true">`+m.dots.map(d=>`<i class="${d.on?'on':d.done?'done':''}" title="${_e(d.t)}"></i>`).join('')+`</span>`:'';
  return `<div class="ra-next${m.lock?' lock':''}${m.busy?' busy':''}${m.plain?' plain':''}" role="region" aria-label="다음 할 일">`+
    `<div class="ra-next-where"><span class="ra-next-crumb">${crumb}</span>${dots}</div>`+
    `<p class="ra-next-hint" aria-live="polite">${m.lock?raIc('info'):''}${_e(m.hint||'')}</p>`+
    `<div class="ra-next-acts">${raNextBtn(m.prev,'ghost')}${raNextBtn(m.alt,'')}${raNextBtn(m.next,m.next&&!m.next.off?'yes':'')}</div></div>`;
}
let _raNextT=0, _raNextIO=null, _raNextMO=null;
function raNextSync(){
  clearTimeout(_raNextT);
  _raNextT=setTimeout(()=>{
    const w=document.getElementById('raNext'); if(!w) return;
    const h=raNextHtml(); if(w.dataset.h!==h){ w.innerHTML=h; w.dataset.h=h; }
    // 막대가 가리키는 것(단계 카드의 이전·다음 단추, 지시 입력칸, 실행 결과 카드)이 화면에 보이면 잠시 숨긴다(같은 단추가 두 번 보이지 않게)
    if(_raNextIO) _raNextIO.disconnect();
    const m=raNextModel()||{}, inl=m.dock&&document.querySelector(m.dock); w.classList.remove('dock');
    if(inl&&'IntersectionObserver' in window){ _raNextIO=new IntersectionObserver(es=>es.forEach(e=>w.classList.toggle('dock',e.isIntersecting)),{threshold:0.6}); _raNextIO.observe(inl); }
  },60);
}
// 에이전트 실행 단계·건강검진 결과처럼 화면이 스스로 바뀌는 때도 막대를 맞춘다
function raNextWatch(){
  const b=document.getElementById('raBody'); if(!b||!('MutationObserver' in window)) return;
  if(_raNextMO) _raNextMO.disconnect();
  _raNextMO=new MutationObserver(()=>raNextSync()); _raNextMO.observe(b,{childList:true,subtree:true});
}
function raTab(k){ if(k==='check'){ RA.health=RA.health||{}; RA.health.v=RA.check&&RA.check.reg?'one':'errors'; k='health'; }   // 전체 점검은 건강검진 안의 보기
  const kb=!!(document.activeElement&&document.activeElement.classList&&document.activeElement.classList.contains('ra-tab'));
  RA.tab=k; _raSave(); openRegAgent(); window.scrollTo({top:0}); const on=document.querySelector('.ra-nav .ra-tab.on'); if(on&&on.scrollIntoView) on.scrollIntoView({block:'nearest',inline:'center'});
  if(kb&&on) on.focus({preventScroll:true}); }            // 키보드로 탭을 바꿨으면 초점을 새 탭에 둔다(목록을 다시 그려 초점이 사라지지 않게)
// 좌측 기관 카드: 기관명·등록 내규 수·서버/AI 상태
function raOrgCard(){
  const c=document.getElementById('orgCard'); if(!c||!RA_ORG) return;
  const srv=(typeof _srvOk==='undefined'||_srvOk===null)?'<span class="badge">서버 확인 중</span>':_srvOk?'<span class="badge ok">서버 연결됨</span>':'<span class="badge no">서버 연결 실패</span>';
  c.innerHTML=(RA_ORG._generic   // 등록 내규 없는 범용 배포 — 자리표시 이름('○○기관')·'등록 0건'을 보이지 않는다
      ?`<div class="oc-n">기관 지정 없음</div><div class="oc-m">어느 기관이든 알리오 공시 규정이나 붙여 넣은 원문으로 개정·점검합니다</div>`
      :`<div class="oc-n">${_e(RA_ORG.org_name)}</div><div class="oc-m">등록 ${_e(RA_ORG.reg_word)} ${RA_ORG._count!=null?RA_ORG._count+'건':'—'}${raRules()?`<br>근거 「${_e(raRules())}」`:''}</div>`)+
    (_srvOk===false||typeof _srvOk==='undefined'||_srvOk===null?`<div class="oc-row">${srv}</div>`:'');   // 정상일 때는 상태를 보이지 않는다(문제가 있을 때만)
}
// 작업 내용은 이 브라우저(localStorage)에만 있으므로 파일로 백업·복원할 수 있게 한다
function raBackup(){
  clearTimeout(_raSaveT); try{ localStorage.setItem(RA_KEY, raStateJson()); }catch(e){}
  const data={app:'koat-regagent', version:1, saved:new Date().toISOString(), org:(RA_ORG||{}).org_name||'', state:RA};
  const a=document.createElement('a'); a.href=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'}));
  a.download=`규정에이전트_작업백업_${raYmd(new Date())}.json`; document.body.appendChild(a); a.click(); setTimeout(()=>{ URL.revokeObjectURL(a.href); a.remove(); },500);
  _toast('작업 내용을 백업 파일로 저장했습니다.');
}
function raRestore(){
  const inp=document.createElement('input'); inp.type='file'; inp.accept='.json,application/json';
  inp.onchange=()=>{ const f=inp.files&&inp.files[0]; if(!f) return;
    if(f.size>20*1024*1024){ _toast('파일이 너무 큽니다.'); return; }
    const rd=new FileReader();
    rd.onload=()=>{ let d; try{ d=JSON.parse(rd.result); }catch(e){ _toast('백업 파일을 읽지 못했습니다.'); return; }
      const st=d&&d.app==='koat-regagent'&&d.state;
      const ok=x=>!!x&&typeof x==='object'&&!Array.isArray(x);
      if(!ok(st)||!ok(st.enact)||!ok(st.amend)){ _toast('이 도구의 백업 파일이 아니거나 손상된 백업입니다.'); return; }
      const cur=(RA_ORG||{}).org_name||'', other=d.org&&cur&&String(d.org)!==cur;   // 다른 기관에서 만든 백업 — 내규 이름·조문이 이 기관과 다르다
      if(!confirm((other?`이 백업은 「${String(d.org)}」에서 만든 작업입니다. 지금 기관(${cur})의 내규와 맞지 않을 수 있습니다.\n`:'')+
        `${d.saved?String(d.saved).slice(0,10)+'에 ':''}백업한 작업으로 지금 작업 내용을 바꿀까요?`)) return;
      if(ok(st.agent)){ st.agent.steps=[]; st.agent.done=null; st.agent.chg=[]; }   // 실행 기록은 HTML·동작 코드라 파일에서 받지 않는다
      try{ localStorage.setItem(RA_KEY, JSON.stringify(_raNormalize(st))); }catch(e){ _toast('브라우저 저장 공간이 부족합니다.'); return; }
      location.reload(); };
    rd.readAsText(f); };
  inp.click();
}
function raRender(){
  if(!_raCatalog) raCatalog().then(()=>{ if(RA.tab==='enact') raRerender('enact'); });
  const b=document.getElementById('raBody'); if(!b) return;
  const t=RA.tab;
  const side=m=>raProcOn()&&RA.ui&&RA.ui.side?raProcSide(m):'';
  if(t==='enact') b.innerHTML=raLayout(raEnactView(), side('enact'));
  else if(t==='amend'){ b.innerHTML=raLayout(raAmendView(), side('amend')); if(RA.amend.slug && !_raArts && !_raBusy.arts) raLoadArts(RA.amend.slug, true); }
  else if(t==='bulk') b.innerHTML=raBulkView();
  else if(t==='agent') b.innerHTML=raAgentView();
  else if(t==='health') b.innerHTML=raHealthView();
  else if(t==='regs') b.innerHTML=raRegsView();
  else if(t==='advise') b.innerHTML=raAdviseView();
  else if(t==='terms') b.innerHTML=raTermsView();
  else if(t==='org') b.innerHTML=raOrgView();
  else if(t==='upper') b.innerHTML=raUpperView();
  else if(t==='check') b.innerHTML=raCheckView();
  else if(t==='graph') b.innerHTML=raGraphView();
  else if(t==='ledger') b.innerHTML=raLedgerView();
  else b.innerHTML=raProcView();
  if(t==='amend'||t==='upper'||t==='check'||t==='enact'||t==='advise'||(t==='health'&&RA.health.v==='one')) raFillCatalog();
  if(t==='enact'||t==='amend') setTimeout(()=>raWizAuto(t),0);
  raNextSync();
}
// ── 단계에 들어서면 그 단계의 일을 먼저 해 둔다(사용자는 결과를 확인하고 고친다) ──
// 같은 입력으로는 한 번만(실패해도 되풀이하지 않는다). 다시 하려면 화면의 단추를 누른다.
const _raAuto={};
function raWizAutoOnce(key){ if(_raAuto[key]) return false; _raAuto[key]=1; return true; }
function raAmendSig(){ const A=RA.amend; return JSON.stringify([A.slug,raEffChanges().map(c=>[c.no,c.type,raHash(c.body),c.title]),raEffAppx().map(x=>[x.id,raHash(x.body)]),raMoves()]); }
async function raWizAuto(mode){
  if(RA.tab!==mode||_raBusy.runAll||_raBusy.enFast) return;            // 한 번에 진행 중이면 그쪽이 맡는다
  const i=raWizStep(mode);
  if(mode==='enact'){ const E=RA.enact;
    if(i===2&&!E.draft&&String(E.title||E.purpose||'').trim()&&raWizAutoOnce('enDraft|'+raBasis('enact'))){
      if(!E.alioPre) raEnactAlioPre();                                  // 단계 막대로 바로 왔으면 여기서 찾기 시작(아래에서 끝나기를 기다린다)
      if(E.alioPre&&E.alioPre.st==='run') await new Promise(r=>{ const t=setInterval(()=>{ if(!E.alioPre||E.alioPre.st!=='run'){ clearInterval(t); r(); } },300); setTimeout(()=>{ clearInterval(t); r(); },20000); });
      await raEnactDraft(); }
    else if(i===3&&E.draft&&!(E.lint&&E.review)&&raWizAutoOnce('enChk|'+raHash(E.draft.text))) raRunChecks('enact');
    return; }
  const A=RA.amend;
  if(i===1&&_raArts&&!A.changes.length&&!raArr(A.appx).length&&raSelCount()&&!A.pendingSubs&&raWizAutoOnce('amFix|'+A.slug+'|'+Object.keys(A.sel).sort().join(',')+'|'+Object.keys(A.selx||{}).join(','))){
    if(raHasAi()&&String(A.intent||'').trim()&&Object.keys(A.sel).length){ await raAmendDraft(); if(RA.amend===A&&!A.changes.length){ raAmendManual(); const vr=raRuleApply(A, A.intent); if(vr&&vr.n){ _raSave(); raRerender('amend'); }
      _toast(vr&&vr.n?'AI 수정안을 받지 못해 지시문의 수치·낱말만 규칙으로 바꿨습니다. 나머지는 직접 고치세요.':'AI 수정안을 받지 못해 고른 조문을 직접 고칠 칸으로 담았습니다.',6000); } }
    else { raAmendManual(); const vr=raRuleApply(RA.amend, RA.amend.intent); if(vr&&vr.n){ raDirty('amend'); _raSave(); raRerender('amend'); } } }
  else if(i===2&&!A.repeal&&!(A.impact&&A.lint&&A.review&&A.rt)&&(raEffChanges().length||raEffAppx().length||Object.keys(raMoves()).length)&&raWizAutoOnce('amChk|'+raAmendSig())) raRunChecks('amend');
}
// 짧은 섹션 두 개를 나란히(좁은 화면에서는 위아래)
function raPair(a,b){ return `<div class="ra-pair">${a}${b}</div>`; }
function raLayout(main, side){ return side?`<div class="ra-layout"><div class="ra-main">${main}</div><aside class="ra-side">${side}</aside></div>`:`<div class="ra-layout one"><div class="ra-main">${main}</div></div>`; }
async function raFillCatalog(){
  const dl=document.getElementById('raRegList'); if(!dl || dl.dataset.ok) return;
  const regs=await raCatalog(); dl.innerHTML=regs.map(r=>`<option value="${_e(r.title)}">${_e(r.category||'')} · ${_e(r.revision||'')}</option>`).join(''); dl.dataset.ok='1';
}
function raSec(n, title, sub, body, id){
  const inl=sub&&/^<span class="ra-(tip|leg)"/.test(sub);   // ⓘ·범례는 제목 옆에
  return `<section class="ra-sec"${id?` id="${id}"`:''}><div class="ra-sec-h"><div class="ra-sec-t"><h2>${title}${inl?' '+sub:''}</h2>${sub&&!inl?`<span class="ra-sub">${sub}</span>`:''}</div></div><div class="ra-sec-b">${body}</div></section>`;
}
function raIn(path, val, ph, extra){ return `<input class="ra-in" value="${_e(val)}" placeholder="${_e(ph||'')}" oninput="raSet('${path}',this.value)" ${extra||''}>`; }
function raTa(path, val, ph, rows, extra){ return `<textarea class="ra-ta" rows="${rows||3}" placeholder="${_e(ph||'')}" oninput="raSet('${path}',this.value)" ${extra||''}>${_e(val)}</textarea>`; }

// ══════════════════════════════════════════════════════════════════════════
// 제정
// ══════════════════════════════════════════════════════════════════════════
function raEnactView(){
  const E=RA.enact;
  const cats=['규정','규칙','시행세칙','지침','요령','기준','예규'];
  const s1=`<div class="ra-grid">`+
    `<label class="ra-f"><span>내규명</span>${raIn('enact.title',E.title,'예) 업무용 드론 운영지침')}</label>`+
    `<label class="ra-f"><span>종류</span><select class="ra-in" onchange="raSet('enact.category',this.value)">${cats.map(c=>`<option${E.category===c?' selected':''}>${c}</option>`).join('')}</select></label>`+
    `<label class="ra-f"><span>소관부서</span>${raIn('enact.dept',E.dept,'예) 경영지원팀')}</label>`+
    `<label class="ra-f"><span>시행일</span>${raIn('enact.effective',E.effective,'비우면 “발령한 날”')}</label></div>`+
    `<div class="ra-grid2"><label class="ra-f"><span>제정 목적</span>${raTa('enact.purpose',E.purpose,'왜 이 내규가 필요한지 — 예) 업무용 드론의 안전한 운영과 사고 예방',4)}</label>`+
    `<label class="ra-f"><span>주요 내용 ${raTip('한 줄에 하나씩 — “제목: 내용” 형식이면 조 제목으로 씁니다')}</span>${raTa('enact.contents',E.contents,'운영책임자: 부서별 드론 운영책임자를 지정\n비행승인: 비행 3일 전까지 운영책임자 승인\n보험: 배상책임보험 가입 의무',4)}</label></div>`;
  const s2=raDelegView();
  const s1pre=`<div id="raEnactPre" aria-live="polite">${raEnactPreView()}</div>`;
  const refTab=E.refTab||(E.simSrc==='alio'?'alio':'law');
  const nRef=Object.values(E.refs||{}), nAl=nRef.filter(r=>r.src==='alio').length;
  const refSeg=`<div class="ra-seg ra-wiz-seg" role="tablist">`+[['law','상위법·상위 내규 근거',(E.dels||[]).length],['own','우리 기관 비슷한 규정',nRef.length-nAl],['alio','다른 기관(알리오)',nAl]]
    .map(([k,l,n])=>`<button role="tab" class="${refTab===k?'on':''}" onclick="raSet('enact.refTab','${k}');raSet('enact.simSrc','${k==='alio'?'alio':'own'}');raRerender('enact')">${l}${n?` <b class="ra-cnt">${n}</b>`:''}</button>`).join('')+`</div>`;
  const s4=`<div class="ra-row"><button class="svc-btn yes" onclick="raEnactDraft()">${raIc('spark')}조문 초안 작성</button>`+
    `${raTip(`${raHasAi()?'AI가 위 내용·위임 조항·참고 조문으로 조문 체계와 표준 조문을 씁니다.':'AI 키가 없으면 표준 조문 골격(목적·정의·적용범위·본칙·세부사항·부칙)을 만들어 드립니다.'}`)}</div><div id="raDraft">${raEnactDraftView()}</div>`;
  const s3own=`<div class="ra-row"><button class="svc-btn" onclick="raFindSimilar()">${raIc('search')}비슷한 규정 찾기</button>${raTip(`목적·주요 내용으로 기관 ${RA_ORG.reg_word}${_raCatalog?' '+_raCatalog.length+'건':''}에서 비슷한 조문을 찾습니다. 체크한 조문은 초안 작성 때 참고합니다.`)}</div><div id="raSim">${raSimView()}</div>`;
  const refHelp={law:'이 내규를 만들 근거가 되는 법령 조문이나 우리 기관 상위 내규(예: 「인사규정」)의 위임 조항을 고르면 제1조(목적)에 반영됩니다.',own:'우리 기관 내규에서 비슷한 조문을 찾아 문체·구성을 맞춥니다.',alio:'다른 공공기관이 같은 주제를 어떻게 정했는지 찾아 참고합니다.'}[refTab];
  const body=[
    ()=>s1+s1pre,
    ()=>refSeg+`<p class="ra-wiz-hint">${raIc('info')}${refHelp}</p>`+(refTab==='law'?s2:refTab==='alio'?raAlioView('enact'):s3own)+
      (nRef.length&&refTab!=='own'?`<div class="ra-meta">참고로 고른 조문 <b id="raRefCnt">${nRef.length}</b>개${nAl?` (다른 기관 ${nAl}개)`:''} <button class="ra-link" onclick="RA.enact.refs={};_raSave();raRerender('enact')">모두 빼기</button></div>`:''),
    ()=>raStaleNote('enact')+`<div id="raSecDraft">${s4}</div>`,
    ()=>raRunBar('enact')+raSub('형식 점검',`<div class="ra-row"><button class="svc-btn" onclick="raLint('enact')">${raIc('check')}점검 실행</button>${raTip('조 번호·항호 순서·인용·용어 정의·부칙·표기를 점검합니다.')}</div><div id="raLint">${raLintView(E.lint)}</div>`)+
      raSub('심의 사전검토',raReviewSec('enact')),
    ()=>`<div id="raSecDocs">${raDocsView('enact')}</div>`,
  ];
  return raWiz('enact', body);
}
// ── 단계별 화면(제정·개정 공통) — 한 번에 한 단계만 보이고, 위의 단계 표시로 어디까지 왔는지 알 수 있다 ──
const RA_WIZ={
  enact:[
    {t:'기본 정보', d:'만들 내규의 이름과 목적, 담을 내용을 적습니다.'},
    {t:'참고 자료', d:'상위법 근거·비슷한 규정을 고르면 초안이 더 정확해집니다. 건너뛰어도 됩니다.', opt:1},
    {t:'조문 초안', d:'버튼 하나로 조문 초안을 만들고 바로 고쳐 씁니다.'},
    {t:'점검·검토', d:'형식 오류와 심의기준을 미리 점검합니다.'},
    {t:'문서 받기', d:'규정안·이유서·공고문을 한글(hwpx)로 저장합니다.'},
  ],
  amend:[
    {t:'대상 고르기', d:'개정할 내규를 불러와 고칠 조문이나 별표·서식을 체크합니다.'},
    {t:'고치기', d:'개정 의도를 적고 수정안을 만들거나 직접 고칩니다.'},
    {t:'확인·검토', d:'“모두 점검하기” 한 번으로 대비표·인용 영향·점검·같은 문장·개정문 검증·사전검토를 확인합니다.'},
    {t:'문서 받기', d:'개정문·대비표·이유서·공고문을 한글(hwpx)로 저장합니다.'},
  ],
};
// 폐지안이면 단계 설명만 바꾼다
function raWizSteps(mode){ return mode==='amend'&&RA.amend.repeal?[RA_WIZ.amend[0],{t:'폐지 이유',d:'폐지하는 이유와 시행일을 적습니다.'},{t:'확인·검토',d:'대비표와 함께 고칠 다른 내규를 확인합니다.'},{t:'문서 받기',d:'폐지안·대비표·이유서를 한글(hwpx)로 저장합니다.'}]:RA_WIZ[mode]; }
// 단계마다 들어갈 수 있는지(빈 문자열이면 가능, 아니면 그 이유)·끝났는지
function raWizGate(mode, i){
  if(mode==='enact'){ const E=RA.enact;
    if(i>=3&&!(E.draft&&String(E.draft.text||'').trim())) return '먼저 “조문 초안” 단계에서 초안을 만드세요.';
    return ''; }
  const A=RA.amend;
  if(i>=1&&!_raArts&&!A.slug&&!A.pasted) return `먼저 개정할 ${RA_ORG.reg_word}를 불러오세요.`;
  if(i>=2&&!A.repeal&&!raEffChanges().length&&!raEffAppx().length&&!Object.keys(raMoves()).length) return '먼저 “고치기” 단계에서 수정안을 만드세요.';   // 별표·서식만 고친 개정도 넘어간다
  return '';
}
function raWizDone(mode, i){
  if(mode==='enact'){ const E=RA.enact;
    return [!!(E.title&&String(E.purpose||'').trim()), !!((E.dels||[]).length||Object.keys(E.refs||{}).length), !raWizGate('enact',3)&&!raStale('enact'), !!(E.lint&&E.review), false][i]; }
  const A=RA.amend;
  return [!!_raArts&&(raSelCount()>0||A.changes.length>0||raArr(A.appx).length>0||A.repeal), A.repeal||raEffChanges().length>0||raEffAppx().length>0||Object.keys(raMoves()).length>0, A.repeal||!!(A.lint&&A.review), false][i];
}
// 초안(수정안)을 만든 뒤 그 바탕이 된 입력(기본 정보·참고 자료 / 개정 의도·고른 조문)이 바뀌었는지
function raBasis(mode){
  if(mode==='enact'){ const E=RA.enact; return [E.title,E.purpose,E.contents,(E.dels||[]).map(raDelArt).join(','),Object.keys(E.refs||{}).sort().join(',')].join('|'); }
  const A=RA.amend; return [A.intent,Object.keys(A.sel||{}).sort().join(','),Object.keys(A.alioRefs||{}).sort().join(',')].join('|');
}
function raStale(mode){ const S=RA[mode], b=mode==='enact'?(S.draft||{}).basis:S.basis; return !!b&&b!==raBasis(mode); }
function raStaleNote(mode){
  if(!raStale(mode)) return '';
  return `<div class="ra-stale">${raIc('info')}${mode==='enact'?'초안을 만든 뒤 기본 정보나 참고 자료가 바뀌었습니다. 초안을 다시 만들거나 조문이 맞는지 확인하세요.':'수정안을 만든 뒤 개정 의도나 고른 조문이 바뀌었습니다. 수정안을 다시 만들거나 확인하세요.'}`+
    ` <button class="ra-link" onclick="raBasisOk('${mode}')">이대로 쓰기</button></div>`;
}
function raBasisOk(mode){ if(mode==='enact'){ if(RA.enact.draft) RA.enact.draft.basis=raBasis('enact'); } else RA.amend.basis=raBasis('amend'); _raSave(); raRerender(mode); }
function raWizStep(mode){ const S=RA[mode], n=raWizSteps(mode).length; let i=+S.step||0; if(i<0||i>=n) i=0; while(i>0&&raWizGate(mode,i)) i--; return i; }
function raWizGo(mode, i){
  const why=raWizGate(mode,i); if(why){ _toast(why); return; }
  if(mode==='enact'&&i===1) raEnactAlioPre();          // 규정명만 적고 바로 넘어와도 다른 기관 사례를 찾아 둔다
  RA[mode].step=i; _raSave(); raRerender(mode); raWizTop();
}
function raWizTop(){
  const card=document.querySelector('.ra-wiz-card'); if(!card) return;
  const bar=document.getElementById('raWiz'), bh=bar&&getComputedStyle(bar).position==='sticky'?bar.offsetHeight:0;
  const top=card.getBoundingClientRect().top;
  if(top<bh+8) window.scrollTo({top:window.scrollY+top-bh-8, behavior:'smooth'});
  const h=card.querySelector('.ra-wiz-head h2'); if(h&&h.focus) h.focus({preventScroll:true});
}
// 점검·검토 단계: 인용 영향(개정)·형식 점검·심의 사전검토를 한 번에
function raRunBar(mode){
  const S=RA[mode], n=[mode==='amend'?!!S.impact:null, mode==='amend'?!!(S.cf&&S.cf.sig===raCfSig()):null, !!S.lint, mode==='amend'?!!S.rt:null, !!S.review].filter(x=>x!==null), done=n.filter(Boolean).length;
  return `<div class="ra-runbar"><button class="svc-btn yes" onclick="raRunChecks('${mode}')" ${_raBusy.runAll?'disabled':''}>${raIc('check')}${_raBusy.runAll?'점검 중…':done===n.length?'모두 다시 점검':'모두 점검하기'}</button>`+
    `<span class="ra-sub">${mode==='amend'?'인용 영향'+RA_VR+'같은 문장'+RA_VR+'':''}형식 점검${RA_VR}${mode==='amend'?'개정문 검증'+RA_VR:''}심의 사전검토를 차례로 실행합니다 (${done}/${n.length} 완료)</span></div>`;
}
async function raRunChecks(mode){
  if(_raBusy.runAll) return; _raBusy.runAll=true; raRerender(mode);
  try{ if(mode==='amend'){ await raImpact(); await raCfCheck(); } await raLint(mode); if(mode==='amend') raRtRun(); await raReview(mode); }
  finally{ _raBusy.runAll=false;
    const card=document.querySelector('.ra-wiz-card'); if(card) card.classList.remove('running');
    const rb=document.querySelector('.ra-runbar'); if(rb) rb.outerHTML=raRunBar(mode); if(mode==='amend'){ raChkSumRefresh(); raRerender(mode); } raWizSync(mode); }
}
// 접어 둔 선택 도구(사용자가 연 상태는 기억)
function raFoldPlain(id, title, body){ const A=RA.amend, o=!!((A.fold||{})[id]);
  return `<details class="ra-det ra-fold"${o?' open':''}><summary onclick="RA.amend.fold=RA.amend.fold||{};RA.amend.fold['${id}']=!this.parentElement.open;_raSave()"><h3>${title}</h3><span class="ra-sub">선택</span></summary><div class="ra-fold-b">${body}</div></details>`; }
function raSub(title, body){ return `<section class="ra-sub-sec"><h3>${title}</h3>${body}</section>`; }
// 접는 구역(확인·검토) — 결과가 나오기 전에는 펼쳐 두고, 결과가 있으면 요약 칩만 보이고 접는다. 사용자가 연 상태는 기억한다
function raFold(id, title, body){
  const A=RA.amend, st=(A.fold||{})[id], chip=raChkChip(id), open=st!=null?st:!chip.done;
  // 사용자가 직접 여닫은 것만 기억한다(details 의 toggle 은 처음 그릴 때도 울려서 쓰지 않는다)
  return `<details class="ra-det ra-fold" ${open?'open':''}><summary onclick="RA.amend.fold=RA.amend.fold||{};RA.amend.fold['${id}']=!this.parentElement.open;_raSave()"><h3>${title}</h3>${chip.html}</summary><div class="ra-fold-b">${body}</div></details>`;
}
// 확인·검토 결과를 칩 하나로: {done, html}
function raChkChip(id){
  const A=RA.amend, c=(tone,txt)=>({done:true, html:`<span class="ra-chip ${tone}">${_e(txt)}</span>`}), none={done:false, html:`<span class="ra-chip subtle">아직 안 함</span>`};
  if(id==='cmp'){ const n=raCmpRows().length; return c(n?'':'warn', `${n}행`); }
  if(id==='impact'){ const m=A.impact&&A.impact.summary; if(!m) return none; const n=(m.inner||0)+(m.outer||0)+(m.appendix||0); return c(n?'warn':'ok', n?`인용 ${n}곳`:'영향 없음'); }
  if(id==='lint'){ if(!A.lint) return none; const nos=new Set(A.changes.map(x=>x.no)); const iss=A.lint.filter(i=>!i.no||nos.has(i.no)); const e=iss.filter(i=>i.level==='error').length, w=iss.filter(i=>i.level==='warn').length; return c(e?'hi':w?'warn':'ok', e?`오류 ${e}`:w?`주의 ${w}`:'오류 없음'); }
  if(id==='cf'){ if(!(A.cf&&A.cf.sig===raCfSig())) return none; const n=A.cf.items.length; return c(n?'warn':'ok', n?`함께 고칠 곳 ${n}`:'없음'); }
  if(id==='rt'){ if(!A.rt) return none; return c(A.rt.ok?'ok':'hi', A.rt.ok?'개정문 일치':`불일치 ${A.rt.diffs.length}`); }
  if(id==='review'){ if(!A.review) return none; const w=A.review.rows.filter(r=>r.status==='warn').length, k=A.review.rows.filter(r=>r.status==='check').length; return c(w?'warn':'ok', w?`보완 ${w}`:k?`확인 ${k}`:'적합'); }
  return none;
}
function raCheckSummary(){
  const items=[['cmp','대비표'],['impact','인용 영향'],['lint','형식 점검'],['cf','같은 문장'],['rt','개정문 검증'],['review','사전검토']];
  return `<div class="ra-chksum" aria-label="확인·검토 요약">`+items.map(([id,l])=>`<span class="ra-chksum-i"><span class="ra-chksum-l">${l}</span>${raChkChip(id).html}</span>`).join('')+`</div>`;
}
function raChkSumRefresh(){ const b=document.getElementById('raChkSum'); if(b) b.innerHTML=raCheckSummary(); }
function raWizBar(mode, i){
  const W=raWizSteps(mode);
  return `<nav class="ra-wiz" id="raWiz" aria-label="진행 단계"><ol>`+W.map((w,k)=>{ const g=raWizGate(mode,k), done=raWizDone(mode,k);
      const sr=k===i?'현재 단계':done?'완료':g?`잠김: ${g}`:'';
      return `<li class="${k===i?'on':''}${done?' done':''}${g?' lock':''}"><button onclick="raWizGo('${mode}',${k})" ${k===i?'aria-current="step"':''}${g?' aria-disabled="true"':''} title="${_e(g||w.d)}">`+
        `<span class="ra-wiz-n" aria-hidden="true">${done&&k!==i?raIc('check'):k+1}</span><span class="ra-wiz-t"><span class="ra-wiz-l">${w.t}</span>${w.opt?'<small>선택</small>':''}</span><span class="ra-sr">${k+1}단계${sr?', '+_e(sr):''}</span></button></li>`; }).join('')+`</ol>`+
    (raProcOn()?`<button class="ra-wiz-side${RA.ui&&RA.ui.side?' on':''}" onclick="raSideToggle()" title="절차 진행 보기" aria-pressed="${!!(RA.ui&&RA.ui.side)}">${raIc('proc')}<span>절차</span></button>`:'')+`</nav>`;
}
function raWizNav(mode, i){
  const W=raWizSteps(mode), cur=W[i], nx=W[i+1], gate=nx?raWizGate(mode,i+1):'';
  const fast=mode==='enact'&&i===0?`<button class="svc-btn yes" onclick="raEnactFast()" title="다른 기관 사례를 찾아 담고 조문 초안까지 만든 뒤 초안 화면에서 보여 줍니다">${raIc('spark')}초안까지 한 번에</button>`:'';
  return `<div class="ra-wiz-nav">${i>0?`<button class="svc-btn ghost" onclick="raWizGo('${mode}',${i-1})">이전: ${W[i-1].t}</button>`:'<span></span>'}`+
    (nx?`<span class="ra-wiz-why">${gate?_e(gate):''}</span>${fast}<button class="svc-btn ${gate||fast?'':'yes'}" ${gate?'disabled':''} onclick="raWizGo('${mode}',${i+1})">${cur.opt&&!raWizDone(mode,i)?'건너뛰고 ':''}다음: ${nx.t}</button>`
       :`<button class="svc-btn ghost sm" onclick="raReset('${mode}')">↺ ${mode==='enact'?'제정':'개정'} 작업 새로 시작</button>`)+`</div>`;
}
// 입력·체크로 조건이 바뀌면 단계 표시와 아래 이동 버튼만 고쳐 그린다(입력 중인 칸은 그대로)
function raWizSync(mode){
  if(RA.tab!==mode) return; const i=raWizStep(mode); setTimeout(raNextSync,0);
  const b=document.getElementById('raWiz'); if(b) b.outerHTML=raWizBar(mode,i);
  const n=document.querySelector('.ra-wiz-nav'); if(n) n.outerHTML=raWizNav(mode,i);
  const h=document.getElementById('raSelHint'); if(h) h.innerHTML=raSelHint();
}
function raWiz(mode, body){
  const W=raWizSteps(mode), i=raWizStep(mode), cur=W[i];
  return raWizBar(mode,i)+`<section class="ra-sec ra-wiz-card${_raBusy.runAll?' running':''}"><div class="ra-wiz-head"><div><h2 tabindex="-1">${cur.t}${cur.opt?' <span class="ra-chip">선택</span>':''}</h2><p>${cur.d}</p></div></div>`+
    `<div class="ra-sec-b">${body[i]()}</div>${raWizNav(mode,i)}</section>`;
}
function raSideToggle(){ RA.ui=RA.ui||{}; RA.ui.side=!RA.ui.side; _raSave(); raRender();
  if(RA.ui.side&&window.innerWidth<900){ const sd=document.querySelector('.ra-side'); if(sd) sd.scrollIntoView({behavior:'smooth',block:'start'}); } }
function raDelegView(){
  const E=RA.enact;
  const list=(E.dels||[]).map((d,i)=>`<div class="ra-del"><div class="ra-del-h"><b>「${_e(d.law)}」 ${_e(raDelArt(d))}</b>${d.title?`<span class="ra-sub">${_e(d.title)}</span>`:''}<button class="ra-x" title="빼기" onclick="raDelRemove(${i})" aria-label="빼기">${raIc('x')}</button></div><div class="ra-del-t">${_e(d.text).slice(0,600)}</div></div>`).join('');
  let pick='';
  if(_raBusy.law) pick=raSpin('법령 조문 불러오는 중…');
  else if(E.lawErr&&!E.lawArts&&!E.manOpen) pick=`<div class="ra-chip warn" style="margin-top:6px" title="${_e(E.lawErr)}">${raIc('alert')}「${_e(E.lawName||'')}」 조문을 불러오지 못했습니다${RA_ORG._law===false?'(법제처 아이디 미설정)':''}. 법령명을 고쳐 다시 불러오거나, <button class="ra-link" onclick="raDelManual()">직접 입력</button>으로 위임 조항을 적어 넣으세요.</div>`;
  else if(E.lawArts){
    const q=(E.lawQ||'').replace(/\s+/g,'');
    const arts=E.lawArts.filter(a=>!q||(a.label+a.title+a.text).replace(/\s+/g,'').includes(q)).slice(0,80);
    pick=`<div class="ra-pick"><div class="ra-pick-h">「${_e(E.lawName)}」 ${E.lawArts.length}개 조문 <input class="ra-in sm" placeholder="조문 검색(예: 위임, 정한다)" value="${_e(E.lawQ||'')}" oninput="RA.enact.lawQ=this.value;raRenderPick()">`+
      raAllNone('raDelAll(true)','raDelAll(false)',E.dels.filter(d=>d.law===E.lawName).length,!!q)+`</div><div id="raPickList" class="ra-pick-l">`+
      arts.map(a=>`<label class="ra-pick-i"><input type="checkbox" ${E.dels.some(d=>d.law===E.lawName&&raDelArt(d)===a.label)?'checked':''} onchange="raDelToggle('${_a(a.label)}',this.checked)"><span>${a.deleg?'<span class="ra-chip warn">위임</span> ':''}<b>${_e(a.label)}</b>${a.title?`(${_e(a.title)})`:''} <em>${_e(a.deleg?raDelegSnip(a.text):a.text.slice(0,140))}</em></span></label>`).join('')+
      `</div></div>`;
  }
  return `<div class="ra-row"><input id="raLawName" class="ra-in" style="max-width:280px" list="raRegList" aria-label="법령명 또는 우리 기관 내규명" placeholder="법령명 또는 상위 내규명 (예: 농촌진흥법, 인사규정)" value="${_e(E.lawName||'')}" onkeydown="if(event.key==='Enter')raLawLoad()"><datalist id="raRegList"></datalist><button class="svc-btn" onclick="raLawLoad()">조문 불러오기</button>${raParentOf(E.title)&&E.lawName!==raParentOf(E.title)?`<button class="ra-chip btn" onclick="raOwnLoad('${_a(raParentOf(E.title))}').then(ok=>{ if(!ok) _toast('「${_a(raParentOf(E.title))}」${raEul(raParentOf(E.title))} 내규 목록에서 찾지 못했습니다.'); })">${raIc('regs')}「${_e(raParentOf(E.title))}」 위임 조항 불러오기</button>`:''}<button class="svc-btn ghost" onclick="raDelManual()" aria-expanded="${E.manOpen?'true':'false'}">직접 입력</button></div>${E.manOpen?raDelManualForm():''}`+
    `<div id="raPick">${pick}</div><div class="ra-dels">${list||`<div class="ra-empty sm">${raIc('upper')}선택한 위임 조항 없음 ${raTip('상위법 근거를 고르면 제1조(목적)에 반영됩니다.')}</div>`}</div>`;
}
function raDelegSnip(t){ const m=String(t).match(RA_DELEG_RE); if(!m) return String(t).slice(0,140); const k=Math.max(0,m.index-90); return (k?'…':'')+String(t).slice(k,m.index+m[0].length); }
function raRenderPick(){
  const E=RA.enact, box=document.getElementById('raPickList'); if(!box||!E.lawArts) return;
  const q=(E.lawQ||'').replace(/\s+/g,'');
  box.innerHTML=E.lawArts.filter(a=>!q||(a.label+a.title+a.text).replace(/\s+/g,'').includes(q)).slice(0,80)
    .map(a=>`<label class="ra-pick-i"><input type="checkbox" ${E.dels.some(d=>d.law===E.lawName&&raDelArt(d)===a.label)?'checked':''} onchange="raDelToggle('${_a(a.label)}',this.checked)"><span>${a.deleg?'<span class="ra-chip warn">위임</span> ':''}<b>${_e(a.label)}</b>${a.title?`(${_e(a.title)})`:''} <em>${_e(a.deleg?raDelegSnip(a.text):a.text.slice(0,140))}</em></span></label>`).join('');
}
// 우리 기관 상위 내규(「인사규정」 등)의 위임 조항도 근거로 고를 수 있게 한다 — 위임 문구가 있는 조문을 앞에
const RA_DELEG_RE=/(?:시행세칙|세칙|지침|요령|규칙|예규|기준)(?:으로|로|에서)\s*(?:따로\s*)?정한다|따로\s*정한다|별도로\s*정한다/;
// “보안업무 시행세칙” → 등록된 모 규정명(「보안업무규정」)이 있으면 그것, 없으면 떼어 낸 이름
function raParentOf(title){ const t=raPlainTitle(title); const m=t.match(/^(.+?)\s*(?:시행세칙|세칙)$/); if(!m) return ''; const p=m[1].trim(), k=x=>raPlainTitle(x).replace(/\s+/g,'');
  const hit=(_raCatalog||[]).find(r=>[p,p+'규정',p+'규칙'].some(x=>k(x)===k(r.title))); return hit?hit.title:p; }
async function raOwnLoad(title){
  const regs=await raCatalog(); const r=regs.find(x=>raRegKey(x.title)===raRegKey(title)); if(!r) return false;
  const E=RA.enact; E.lawErr=''; _raBusy.law=true; E.lawName=r.title; raRerender('enact');
  const d=await raGet('/api/regagent/articles?slug='+encodeURIComponent(r.slug));
  _raBusy.law=false;
  if(!d.success){ E.lawArts=null; _toast(d.error||'조문을 불러오지 못했습니다.'); raRerender('enact'); return true; }
  const arts=d.articles.filter(a=>!a.deleted).map(a=>({label:raLbl(a.no), title:a.title||'', text:String(a.body||'').trim(), deleg:RA_DELEG_RE.test(a.body||'')}));
  E.lawArts=[...arts.filter(a=>a.deleg),...arts.filter(a=>!a.deleg)]; E.lawOwn=true; E.lawQ='';
  const n=arts.filter(a=>a.deleg).length;
  _toast(n?`「${r.title}」에서 하위 내규에 맡긴 위임 조항 ${n}개를 맨 위에 두었습니다.`:`「${r.title}」에는 “…으로 정한다” 같은 위임 문구가 없습니다. 근거가 되는 조문을 직접 고르세요.`,5000);
  raRerender('enact'); return true;
}
async function raLawLoad(){
  const nm=(document.getElementById('raLawName')||{}).value||''; if(!nm.trim()){ _toast('법령명을 입력하세요.'); return; }
  if(await raOwnLoad(nm.trim())) return;                         // 우리 기관 내규명이면 법제처 대신 그 내규에서
  const E=RA.enact; E.lawOwn=false; E.lawErr=''; _raBusy.law=true; E.lawName=nm.trim(); raRerender('enact');
  try{
    const d=await raGet('/api/law/articles?name='+encodeURIComponent(nm.trim()));
    if(d.error||!d.articles||!d.articles.length){ E.lawArts=null; E.lawErr=d.error||d.message||'조문을 불러오지 못했습니다.'; _toast(E.lawErr); }
    else{ E.lawName=d.law_name||nm.trim();
      // 장·절 머리(type:header)는 조문이 아니고, “삭제” 조문은 위임 근거가 될 수 없으므로 고를 수 없게 뺀다
      E.lawArts=d.articles.filter(a=>a.type!=='header'&&(a['조문번호']||a['조문표시번호'])).map(a=>({label:a['조문표시번호']||('제'+a['조문번호']+'조'), title:a['조문제목']||'', text:String(a['조문내용']||'').trim()}))
        .filter(a=>!/^(?:제\s*\d+\s*조(?:의\s*\d+)?\s*)?삭제\s*(?:[<＜(（][^>＞)）]*[>＞)）])?\s*$/.test(a.text));
      if(nm.trim().replace(/\s+/g,'')!==E.lawName.replace(/\s+/g,'')) _toast(`「${nm.trim()}」${raEul(nm.trim())} 찾지 못해 이름이 가장 가까운 「${E.lawName}」${raEul(E.lawName)} 불러왔습니다.`,5000); }
  }catch(e){ E.lawArts=null; E.lawErr='법제처 연결에 실패했습니다.'; _toast(E.lawErr); }
  _raBusy.law=false; E.lawQ=''; raRerender('enact');
}
function raDelAll(on){
  const E=RA.enact; if(!E.lawArts) return; const q=(E.lawQ||'').replace(/\s+/g,'');
  E.dels=E.dels.filter(d=>d.law!==E.lawName);
  if(on) E.lawArts.filter(a=>!q||(a.label+a.title+a.text).replace(/\s+/g,'').includes(q)).slice(0,80)
    .forEach(a=>E.dels.push({law:E.lawName, art:a.label, title:a.title||'', text:a.text.slice(0,1500)}));
  raDirty('enact'); _raSave(); raRerender('enact');
}
function raDelToggle(label, on){
  const E=RA.enact; const a=(E.lawArts||[]).find(x=>x.label===label); if(!a) return;
  E.dels=E.dels.filter(d=>!(d.law===E.lawName&&raDelArt(d)===label));
  if(on) E.dels.push({law:E.lawName, art:label, title:a.title||'', text:a.text.slice(0,1500)});
  raDirty('enact');
  _raSave(); const box=document.querySelector('.ra-dels'); if(box) raRerender('enact');
}
// 위임 조항 표시: 조 번호만(예전에 저장한 “제33조(기술지원)”도 제목을 뗀다)
function raDelArt(d){ return String(d.art||'').replace(/\s*\([^)]*\)\s*$/,'').trim(); }
// 위임 조항 직접 입력 — 법제처에 닿지 않는 업무망에서는 이 길이 주 경로다. 대화상자 세 번 대신 화면 입력칸(법령명·조항·내용)
function raDelManual(){
  const E=RA.enact, l=document.getElementById('raLawName'), typed=l?String(l.value||'').replace(/[「」]/g,'').trim():'';   // 다시 그리기 전에 읽는다(그리면 지워진다)
  E.manOpen=!E.manOpen; _raSave(); raRerender('enact');
  if(E.manOpen) setTimeout(()=>{ const n=document.getElementById('raManLaw'), l2=document.getElementById('raLawName');
    if(l2&&typed&&!l2.value) l2.value=typed;
    if(n){ if(!n.value&&typed) n.value=typed; (n.value?document.getElementById('raManArt'):n).focus(); } },30);   // 위에 적어 둔 법령명은 이어 쓴다
}
function raDelManualAdd(){
  const g=id=>String((document.getElementById(id)||{}).value||'').trim();
  const law=g('raManLaw').replace(/[「」]/g,'').trim(), art=g('raManArt'), text=g('raManText');
  if(!law){ _toast('상위 법령명을 적으세요.'); const n=document.getElementById('raManLaw'); if(n) n.focus(); return; }
  RA.enact.dels.push({law, art, text}); RA.enact.manOpen=false; raDirty('enact'); _raSave(); raRerender('enact');
  _toast(`「${law}」${art?' '+art:''} 위임 조항을 담았습니다.`);
}
function raDelManualForm(){
  const key="onkeydown=\"if(event.key==='Enter'&&!event.isComposing){event.preventDefault();raDelManualAdd();}\"";
  return `<div class="ra-man" role="group" aria-label="위임 조항 직접 입력"><div class="ra-row">`+
    `<input id="raManLaw" class="ra-in" style="max-width:260px" aria-label="상위 법령명" placeholder="상위 법령명 (예: 농촌진흥법)" ${key}>`+
    `<input id="raManArt" class="ra-in" style="max-width:200px" aria-label="조항" placeholder="조항 (예: 제33조제2항)" ${key}></div>`+
    `<textarea id="raManText" class="ra-in" rows="2" aria-label="조문 내용(요지)" placeholder="조문 내용(요지) — 비워도 됩니다"></textarea>`+
    `<div class="ra-row"><button class="svc-btn yes" onclick="raDelManualAdd()">추가</button><button class="svc-btn ghost" onclick="raDelManual()">취소</button></div></div>`;
}
function raDelRemove(i){ RA.enact.dels.splice(i,1); raDirty('enact'); _raSave(); raRerender('enact'); }
function raRerender(tab){ if(RA.tab!==tab) return; const y=window.scrollY; raRender(); window.scrollTo(0,y); }

// 유사 규정
async function raFindSimilar(){
  const E=RA.enact; const q=[E.title,E.purpose,E.contents].join(' ').trim();
  if(q.length<2){ _toast('내규명·목적·주요 내용 중 하나를 입력하세요.'); return; }
  const box=document.getElementById('raSim'); if(box) box.innerHTML=raSpin('기관 내규에서 비슷한 조문을 찾는 중…');
  const d=await raPost('/api/regagent/similar',{query:q.slice(0,600), limit:8});
  if(!d.success){ if(box) box.innerHTML=raErr(d.error||'검색 실패'); return; }
  E.sim={regs:d.regs, semantic:d.semantic, tokens:d.tokens}; _raSave();
  if(box) box.innerHTML=raSimView();
}
function raSimView(){
  const E=RA.enact, S=E.sim; if(!S) return '';
  if(!S.regs.length) return '<div class="ra-empty">비슷한 조문을 찾지 못했습니다. 주요 내용을 더 구체적으로 적어 보세요.</div>';
  const nref=Object.keys(E.refs||{}).length;
  return `<div class="ra-meta">검색어: ${S.tokens.map(t=>`<span class="ra-chip">${_e(t)}</span>`).join('')}${S.semantic?' <span class="ra-chip sem">의미 검색 포함</span>':''}${RA_VR}참고로 고른 조문 <b id="raRefCnt">${nref}</b>개</div>`+
    S.regs.map((g,gi)=>`<div class="ra-simc"><div class="ra-simc-h"><b>${_e(g.title)}</b><span class="ra-sub">${_e(g.category)}${RA_VR}${_e(g.revision)}${RA_VR}${g.n_articles}개 조</span>`+
      `<a class="ra-link" href="${raRegUrl(g.slug)}" target="_blank" rel="noopener">원문</a><button class="ra-link" onclick="this.closest('.ra-simc').classList.toggle('toc')">조문 체계</button>`+
      (g.articles.length>1?raAllNone(`raRefAll(${gi},true)`,`raRefAll(${gi},false)`,g.articles.filter(a=>E.refs[g.slug+'|'+a.no]).length):'')+`</div>`+
      `<div class="ra-toc">${g.toc.map(t=>_e(t)).join(''+RA_VR+'')}</div>`+
      g.articles.map(a=>{ const k=g.slug+'|'+a.no; return `<label class="ra-sima"><input type="checkbox" ${E.refs[k]?'checked':''} onchange="raRefToggle('${_a(g.slug)}','${_a(a.no)}',${gi},this.checked)">`+
        `<span><b>${_e(raLbl(a.no))}(${_e(a.title)})</b>${a.src.includes('sem')?' <span class="ra-chip sem">의미</span>':''}<br><em>${_e(a.body.slice(0,260))}${a.body.length>260?'…':''}</em></span></label>`; }).join('')+`</div>`).join('');
}
function raRefAll(gi, on){
  const E=RA.enact, g=E.sim&&E.sim.regs[gi]; if(!g) return;
  g.articles.forEach(a=>{ const k=g.slug+'|'+a.no; if(on) E.refs[k]={reg:g.title, no:a.no, title:a.title, body:a.body}; else delete E.refs[k]; });
  _raSave(); raRerender('enact');
}
function raRefToggle(slug, no, gi, on){
  const E=RA.enact, g=E.sim.regs[gi], a=g.articles.find(x=>x.no===no); const k=slug+'|'+no;
  if(on) E.refs[k]={reg:g.title, no, title:a.title, body:a.body}; else delete E.refs[k];
  _raSave(); const c=document.getElementById('raRefCnt'); if(c) c.textContent=Object.keys(E.refs).length;
}

// 초안
function raEnactDraft(){ return raOnce('enactDraft', _raEnactDraft); }
async function _raEnactDraft(){
  const E=RA.enact;
  if(!(E.title||E.purpose).trim()){ _toast('내규명이나 제정 목적을 입력하세요.'); return; }
  const box=document.getElementById('raDraft'); if(box) box.innerHTML=raSpin(raHasAi()?'AI가 조문 체계와 초안을 작성하는 중... (20~40초)':'표준 조문 골격을 만드는 중…');
  const gen=_raGen.enact;
  const d=await raPost('/api/regagent/draft',{mode:'enact', title:E.title, category:E.category, dept:E.dept, effective:E.effective,
    purpose:E.purpose, contents:E.contents, delegations:E.dels, refs:Object.values(E.refs||{}), outline:raEnactOutline(), ...raAi()});
  if(gen!==_raGen.enact||E!==RA.enact) return;          // 그사이 새로 시작함
  if(!d.success){ if(box) box.innerHTML=raErr(d.error||'초안 작성 실패', d.need_key); return; }
  const r=d.draft;
  if(E.draft&&String(E.draft.text||'').trim()&&!confirm('지금 조문 초안을 새 초안으로 바꿀까요? (직접 고친 내용은 사라집니다)')){ raRerender('enact'); return; }
  if(r.title && !E.title) E.title=r.title;
  E.draft={text:raDraftText(r.articles), addenda:(r.addenda||[]).join('\n'), purpose:(r.reason||{}).purpose||'', main:((r.reason||{}).main||[]).join('\n'),
    notes:r.notes||[], model:r.model||'', template:!!r.template, notice:d.notice||'', basis:raBasis('enact'), ai:r.model&&!r.template?raDraftText(r.articles):'', orig:raDraftText(r.articles), sources:raArr(r.sources)};
  raSub_('enact').aiOk=false;
  E.lint=null; E.review=null; E.nota=null; _raSave(); raRerender('enact');
  setTimeout(()=>{ const s=document.getElementById('raSecDraft'); if(s) s.scrollIntoView({behavior:'smooth',block:'start'}); },60);
  raLint('enact', true);
}
function raEnactDraftView(){
  const D=RA.enact.draft; if(!D) return '';
  return (D.notice?`<div class="ra-note ra-note-i">${raIc('info')}<span>${_e(D.notice)}</span></div>`:'')+(D.model?`<div class="ra-meta"><span class="ra-chip sem">${raIc('spark')}${_e(D.model)}</span>${raTip('AI 초안은 반드시 검토 후 사용하세요.')}${raAiProvLine('enact')}</div>`:'')+
    raDraftMap(D.text)+`<div class="ra-f"><span>조문 ${raTip('“제N조(제목) 본문” 형식 유지 · 항은 줄을 바꿔 ①②, 호는 1. 2.')}</span><div class="ra-phbar" id="raPhBar">${raPhBar(D)}</div>`+
    `<div class="ra-hl"><div class="ra-hl-b" id="raHlE" aria-hidden="true">${raEnHl(D)}</div><textarea class="ra-ta mono ra-hl-t" id="raEnTa" aria-label="조문 초안" rows="${Math.min(20,Math.max(6,String(D.text||'').split('\n').length+1))}" oninput="raSet('enact.draft.text',this.value);raHlNowE()" onscroll="this.previousElementSibling.scrollTop=this.scrollTop">${_e(D.text)}</textarea></div></div>`+
    `<div class="ra-row">${raClausePick('enact')}${raTip('위원회·비밀 유지·세부사항 위임 등 자주 쓰는 조문을 끝에 덧붙입니다. ○○ 자리를 채우세요.')}</div>`+
    `<label class="ra-f"><span>부칙</span><textarea class="ra-ta mono" rows="${Math.min(8,Math.max(2,String(D.addenda||'').split('\n').length))}" oninput="raSet('enact.draft.addenda',this.value)">${_e(D.addenda)}</textarea></label>`+raAbView('enact')+
    `<div class="ra-grid2"><label class="ra-f"><span>제정 이유</span><textarea class="ra-ta" rows="3" oninput="raSet('enact.draft.purpose',this.value)">${_e(D.purpose)}</textarea></label>`+
    `<label class="ra-f"><span>주요 내용 ${raTip('한 줄에 하나')}</span><textarea class="ra-ta" rows="3" oninput="raSet('enact.draft.main',this.value)">${_e(D.main)}</textarea></label></div>`+
    (D.notes&&D.notes.length?`<div class="ra-note"><b>입안 시 확인할 점</b><ul>${D.notes.map(n=>`<li>${_e(n)}</li>`).join('')}</ul></div>`:'')+
    raEnactSrcView(D);
}
// 제정 초안의 색 표시 — 만든 초안에서 고친 말(파란 바탕)과 아직 채울 자리표시 ○○·△△(노란 바탕)
const RA_PH=/[○△□]{2,}/g;
function raEnBase(D){ return D&&D.orig!=null?D.orig:(D&&D.ai?D.ai:null); }
function raEnHl(D){ const t=String(D.text||''), b=raEnBase(D);
  const h=b!=null&&b!==t?raBodyDiff(b,t)[1]:_e(t);
  return h.replace(RA_PH,'<mark class="ra-ph">$&</mark>')+'\n'; }
function raPhCount(t){ return (String(t||'').match(RA_PH)||[]).length; }
function raPhBar(D){ const n=raPhCount(D.text), b=raEnBase(D), ed=b!=null&&b!==String(D.text||'');
  return `<span class="ra-leg2"><i class="sw ed"></i>초안에서 고친 곳${ed?'':' (아직 없음)'}</span><span class="ra-leg2"><i class="sw ph"></i>채울 곳(○○) <b>${n}</b>곳</span>`+
    (n?`<button class="svc-btn sm" onclick="raPhNext()">${raIc('search')}다음 채울 곳</button>`:`<span class="ra-ok-t">${raIc('check')}채울 곳 없음</span>`); }
function raHlNowE(){ const D=RA.enact.draft, ta=document.getElementById('raEnTa'); if(!D||!ta) return;
  const b=document.getElementById('raHlE'); if(b){ b.innerHTML=raEnHl(D); b.scrollTop=ta.scrollTop; }
  const p=document.getElementById('raPhBar'); if(p) p.innerHTML=raPhBar(D); }
// 커서 뒤의 다음 ○○을 골라 둔다 — 바로 입력하면 그 자리가 바뀐다
function raPhNext(){ const ta=document.getElementById('raEnTa'); if(!ta) return; const t=ta.value;
  const all=[...t.matchAll(RA_PH)]; if(!all.length){ _toast('채울 곳이 없습니다.'); return; }
  const from=ta.selectionEnd||0; let k=all.findIndex(m=>m.index>=from&&!(m.index===ta.selectionStart&&ta.selectionEnd===m.index+m[0].length)); if(k<0) k=0;
  const m=all[k]; ta.focus({preventScroll:true}); ta.setSelectionRange(m.index, m.index+m[0].length);
  const mk=document.querySelectorAll('#raHlE mark.ra-ph')[k]; if(mk) mk.scrollIntoView({block:'center',behavior:'smooth'}); }
// 초안의 조마다 참고한 다른 기관 조문 — 심의 때 “다른 기관도 이렇게 둔다”는 근거로 쓴다
function raEnactSrcView(D){
  const S=raArr(D&&D.sources); if(!S.length) return '';
  return `<details class="ra-det ra-fold" open><summary>${raIc('bulk')}조문별 참고 출처 <span class="ra-chip">${S.length}개 조</span> ${raTip('초안을 만들 때의 조 번호 기준입니다. 다른 기관 조문의 구성만 참고했고 본문은 옮겨 쓰지 않았으니 우리 기관에 맞게 채우세요.')}</summary>`+
    `<ul class="ra-src">`+S.map(x=>`<li><b>${_e(raLbl(x.no))}(${_e(x.title)})</b> <span>${_e(x.src)}</span></li>`).join('')+`</ul>`+
    `<button class="ra-link" onclick="raEnactSrcNote()">입안 시 확인할 점에 넣기</button></details>`;
}
function raEnactSrcNote(){
  const D=RA.enact.draft; if(!D) return; const S=raArr(D.sources); if(!S.length) return;
  const line='다른 기관 참고: '+S.map(x=>`${raLbl(x.no)}(${x.title}) ← ${x.src}`).join('; ');
  D.notes=raArr(D.notes).filter(n=>!String(n).startsWith('다른 기관 참고:')).concat([line]); _raSave(); raRerender('enact'); _toast('입안 시 확인할 점에 넣었습니다. 사전검토 의견서에도 실립니다.');
}

// 조문 구성도 — 장별로 조 번호·제목을 타일로 보여 준다(마우스를 올리면 조문 미리보기)
function raDraftMap(text){
  const p=raParse(text); if(!p.articles.length) return '';
  const groups=[]; p.articles.forEach(a=>{ const c=a.chapter||''; let g=groups[groups.length-1]; if(!g||g.c!==c){ g={c,arts:[]}; groups.push(g); } g.arts.push(a); });
  const nh=p.articles.reduce((s,a)=>s+((String(a.body).match(/[①-⑳㉑-㉟㊱-㊿]/g)||[]).length||1),0);
  return `<div class="ra-map"><div class="ra-map-s"><span><b>${p.articles.length}</b>개 조</span>${p.chapters.length?`<span><b>${p.chapters.length}</b>개 장</span>`:''}<span><b>${nh}</b>개 항</span></div>`+
    groups.map(g=>`<div class="ra-map-g">${g.c?`<div class="ra-map-c">${_e(g.c)}</div>`:''}<div class="ra-map-a">`+
      g.arts.map(a=>`<span class="ra-map-i${a.deleted?' del':''}" title="${_e(raArtText(a).slice(0,240))}"><b>${_e(raLbl(a.no).replace(/^제|조/g,''))}</b>${_e(a.title||'삭제')}</span>`).join('')+`</div></div>`).join('')+`</div>`;
}

// ── 점검 ────────────────────────────────────────────────────────────────────
async function raLint(mode, silent){
  const box=document.getElementById('raLint');
  let body;
  if(mode==='enact'){ const D=RA.enact.draft; if(!D) return; body={text:D.text, addenda:raDocCtx('enact').addenda, title:RA.enact.title}; }
  else { const t=raAmendFullText(); if(!t){ _toast('먼저 내규를 불러오세요.'); return; } body={text:t.text, addenda:raDocCtx('amend').addenda, title:RA.amend.title, base_slug:RA.amend.src==='reg'?RA.amend.slug:''}; }
  if(box && !silent) box.innerHTML=raSpin('점검 중…');
  const gen=_raGen[mode], S=RA[mode], ed=_raEdit[mode];
  const d=await raPost('/api/regagent/lint', body);
  if(gen!==_raGen[mode]||S!==RA[mode]) return;
  if(ed!==_raEdit[mode]){ if(box) box.innerHTML=RA_STALE(); return; }
  S.lint=d.success?d.issues:null; S.lintFixed=d.success&&d.fixed?d.fixed:null; _raSave();
  if(box) box.innerHTML=d.success?raLintView(d.issues,mode==='amend'?raLintOnlySet():null,false,S.lintFixed):raErr(d.error||'점검 실패');   // “고친 조문 관련만 보기”를 따른다
  if(mode==='amend') raChkSumRefresh();
}
function raLintView(iss, onlyNos, compact, fixed){
  if(!iss) return '';
  let list=iss; if(onlyNos) list=iss.filter(i=>!i.no||onlyNos.has(i.no));
  const cmp=list.some(i=>'is_new' in i)||raArr(fixed).length;     // 개정 전후 비교 결과가 있으면
  const nNew=list.filter(i=>i.is_new&&i.level!=='info').length, nOld=list.filter(i=>i.is_new===false&&i.level!=='info').length;
  const fx=raArr(fixed);
  const head=cmp&&!compact?`<div class="ra-lcmp"><span class="${nNew?'bad':'ok'}">${raIc(nNew?'alert':'check')}이번 개정으로 새로 생긴 문제 <b>${nNew}</b>건</span>`+
    `<span class="ok">${raIc('check')}해결된 문제 <b>${fx.length}</b>건</span><span>${raIc('info')}원래 있던 문제 <b>${nOld}</b>건</span></div>`:'';
  const fixedList=fx.length&&!compact?`<details class="ra-det"><summary>해결된 문제 ${fx.length}건 보기</summary><ul class="ra-lint">`+fx.map(i=>`<li class="lv-ok"><span>${raIc('check')}</span><span><s>${_e(i.msg)}</s></span></li>`).join('')+`</ul></details>`:'';
  if(!list.length) return head+`<div class="ra-ok">${raIc('check')}발견된 문제 없음</div>`+fixedList;
  const cnt=l=>list.filter(i=>i.level===l).length;
  const ic={error:raIc('bad'),warn:raIc('alert'),info:raIc('tip')};
  const sorted=cmp?list.slice().sort((a,b)=>(b.is_new?1:0)-(a.is_new?1:0)):list;   // 새로 생긴 문제를 먼저
  return head+(compact?'':raStack([{n:cnt('error'),l:'오류',tone:'bad'},{n:cnt('warn'),l:'주의',tone:'warn'},{n:cnt('info'),l:'표기 제안',tone:'acc'}],'점검 결과'))+`<ul class="ra-lint">`+
    sorted.map(i=>`<li class="lv-${i.level}"><span>${ic[i.level]||''}</span><span>${i.is_new&&i.level!=='info'?'<span class="ra-chip hi">이번 개정</span> ':''}${_e(i.msg)}${i.fix?` <em class="ra-fix">${_e(i.fix)}</em>`:''}</span></li>`).join('')+`</ul>`+fixedList;
}

// ══════════════════════════════════════════════════════════════════════════
// 개정
// ══════════════════════════════════════════════════════════════════════════
function raAmendView(){
  const A=RA.amend;
  const src=`<div class="ra-seg" style="margin-bottom:10px"><button class="${A.src!=='paste'?'on':''}" onclick="raAmendSrc('reg')">등록된 ${_e(RA_ORG.reg_word)}에서 고르기</button><button class="${A.src==='paste'?'on':''}" onclick="raAmendSrc('paste')">원문 붙여넣기</button></div>`;
  const s1=src+(A.src==='paste'
    ?`<label class="ra-f"><span>${_e(RA_ORG.reg_word)}명</span><input class="ra-in" id="raPasteTitle" value="${_e(A.title)}" placeholder="예) ○○ 운영규칙" oninput="RA.amend.titleIn=true;raSet('amend.title',this.value)"></label>`+
      `<label class="ra-f"><span>현행 원문 ${raTip(`“제1조(목적) …” 형식 그대로 붙여 넣으세요. 등록되지 않은 ${RA_ORG.reg_word}나 다른 기관 규정도 됩니다.`)}</span><textarea class="ra-ta mono" id="raPasteText" rows="8" oninput="raSet('amend.pasteText',this.value)">${_e(A.pasteText)}</textarea></label>`+
      `<div class="ra-row"><button class="svc-btn" onclick="raPasteLoad()">조문 읽기</button></div><div id="raArts">${A.pasted?raArtsView():''}</div>`
    :`<div class="ra-row"><input id="raRegIn" class="ra-in" list="raRegList" aria-label="개정할 ${_e(RA_ORG.reg_word)}명" style="max-width:340px" placeholder="${_e(RA_ORG.reg_word)}명 (예: ${_e(raExReg())})" value="${_e(A.title)}" onkeydown="if(event.key==='Enter')raPickReg()"><datalist id="raRegList"></datalist>`+
      `<button class="svc-btn" onclick="raPickReg()">불러오기</button>${A.slug?`<a class="ra-link" href="${raRegUrl(A.slug)}" target="_blank" rel="noopener">원문</a>`:''}</div><div id="raAmendCompat">${raAmendCompat()}</div><div id="raArts">${raArtsView()}</div>`);
  const vn=A.valNote?`<div class="ra-note ra-note-i">${raIc('check')}<span>${_e(A.valNote)}</span><button class="ra-x" aria-label="닫기" onclick="RA.amend.valNote='';_raSave();raRerender('amend')">${raIc('x')}</button></div>`:'';
  const has=A.changes.length||raArr(A.appx).length, fold=has&&!A.toolsOpen;
  const sideF=`<label class="ra-f"><span>시행일</span>${raIn('amend.effective',A.effective,'비우면 “발령한 날”')}</label>`+
    `<label class="ra-f"><span>참고 자료 ${raTip('상위법 개정 내용 등(선택)')}</span>${raTa('amend.refText',A.refText,'예) 「공무원 여비 규정」 별표 개정(2026.1.1.)',2)}</label>`;
  const ita=rows=>`<label class="ra-f"><span>개정 의도</span>${raTa('amend.intent',A.intent,'예) 숙박비 상한을 실비 기준으로 바꾸고, 출장 신청을 전자결재로 하도록 정비',rows,`onchange="raIntentGo()" onkeydown="if((event.ctrlKey||event.metaKey)&&event.key==='Enter'){event.preventDefault();raIntentGo(true)}"`)}</label>`;
  const go=`<div class="ra-row ra-intent-go"><button class="svc-btn yes" onclick="raIntentGo(true)">${raIc('spark')}${raHasAi()?(A.changes.some(c=>c.ai!=null)?'수정안 다시 만들기':'수정안 만들기'):'의도대로 고치기'}</button>`+
    `<span class="ra-sub">${raHasAi()?'개정 의도를 다 적고 칸 밖을 누르면(또는 Ctrl+Enter) 바로 만듭니다. 체크한 조문이 없으면 AI가 목차를 보고 고릅니다.':'AI 키가 없어도 “일비를 3만원으로”(수치)·“여비를 출장비로 바꿔”(낱말)·“제7조 삭제”는 바로 고칩니다. 고를 조문이 없으면 내규에서 찾아 담습니다.'}</span></div>`;
  const s2=A.repeal?raRepealCard():vn+(has?ita(2)+go
      +`<details class="ra-det ra-fold"${fold?'':' open'}><summary onclick="RA.amend.toolsOpen=!this.parentElement.open;_raSave()"><h3>세부 설정·도구</h3><span class="ra-sub">시행일 ${_e(A.effective||raEffDefault(raKind(A.title)))}${RA_VR}참고 자료${RA_VR}직접 고치기·조문 신설${RA_VR}조 번호 도구${RA_VR}다른 기관 사규</span></summary><div class="ra-fold-b"><div class="ra-grid2">${sideF}</div>`
    :`<div class="ra-grid2"><div>${ita(5)}${go}</div><div>${sideF}</div></div>`)+
    `<div class="ra-row"><button class="svc-btn" onclick="raAmendManual()">선택 조문·별표 직접 고치기</button><button class="svc-btn ghost" onclick="raAddInsert()">＋ 조문 신설</button><button class="svc-btn ghost" onclick="raAddAppx()">＋ 별표·서식 신설</button>${_raArts?`<button class="svc-btn ghost" onclick="raRepealOn(true)">이 ${_e(RA_ORG.reg_word)} 폐지</button>`:''}${raClausePick('amend')}</div>`+
    raMvPanel()+`<details class="ra-det"${A.alioOpen?' open':''} ontoggle="RA.amend.alioOpen=this.open;_raSave();if(this.open&&!document.getElementById('raAlio'))this.querySelector('.ra-det-b').innerHTML=raAlioView('amend')"><summary>${raIc('bulk')}다른 기관 사규 참고(알리오)${RA_VR}고른 조문 <b id="raAlioCnt">${Object.keys(A.alioRefs||{}).length}</b>개 ${raTip('같은 종류 규정을 다른 공공기관은 어떻게 정했는지 보고, 고른 조문을 AI 수정안 작성 때 참고합니다.')}</summary><div class="ra-det-b">${A.alioOpen?raAlioView('amend'):''}</div></details>`+(has?`</div></details>`:'');
  const s3=A.repeal?'':`<div id="raChanges">${raChangesView()}</div>`;
  const nSel=Object.keys(A.sel||{}).length;
  const body=[
    ()=>s1+(_raArts?`<p class="ra-wiz-hint" id="raSelHint">${raSelHint()}</p>`:''),
    ()=>s2+raStaleNote('amend')+`<div id="raSecChg">${s3}</div>`+
      (A.repeal?'':A.changes.length||raArr(A.appx).length?raFoldPlain('valcmp',`다른 기관은 얼마로 정했나 ${raTip('유관 기관(알리오 공시 사규)에서 같은 항목의 금액·일수 등을 찾아 견줍니다. 기관마다 표기가 달라 잘못 뽑힐 수 있으니 문장을 보고 포함 여부를 고르세요. 표로만 적힌 수치(별표 표)는 찾지 못할 수 있습니다.')}`,`<div id="raValBox">${raValView()}</div>`):raSub(`다른 기관은 얼마로 정했나 ${raTip('유관 기관(알리오 공시 사규)에서 같은 항목의 금액·일수 등을 찾아 견줍니다. 기관마다 표기가 달라 잘못 뽑힐 수 있으니 문장을 보고 포함 여부를 고르세요. 표로만 적힌 수치(별표 표)는 찾지 못할 수 있습니다.')}`,`<div id="raValBox">${raValView()}</div>`)),
    ()=>A.repeal?raSub('신구조문대비표',`<div id="raCmp">${raCmpView()}</div>`)+raSub(`함께 고칠 다른 ${_e(RA_ORG.reg_word)}`,raRepealRefs()):raRunBar('amend')+`<div id="raChkSum">${raCheckSummary()}</div>`+raSub(`신구조문대비표 <span class="ra-leg"><u class="ra-d">삭제</u><u class="ra-i">추가</u></span>`,`<label class="ra-chk"><input type="checkbox" ${A.abbr?'checked':''} onchange="raSet('amend.abbr',this.checked);raRefreshCmp()"> 바뀌지 않은 항·호는 “(현행과 같음)”으로 줄이기</label><div id="raCmp">${raCmpView()}</div>`)+
      raPair(raFold('impact','인용 영향',`<div class="ra-row"><button class="svc-btn" onclick="raImpact()">${raIc('search')}영향 범위 찾기</button>${raTip(`고친 조문을 인용하는 곳을 같은 내규·다른 내규·별표에서 찾습니다. 조 번호 도구로 조를 옮겼으면 다른 내규가 옛 번호로 인용한 곳도 보여 줍니다(같은 내규 안의 인용은 자동 정정).`)}${Object.keys(raMoves()).length?`<span class="ra-chip">이동표 ${Object.keys(raMoves()).length}건 적용</span>`:''}</div><div id="raImpact">${raImpactView()}</div>`),
        raFold('lint','형식 점검',`<div class="ra-row"><button class="svc-btn" onclick="raLint('amend')">${raIc('check')}점검 실행</button><label class="ra-chk"><input type="checkbox" id="raLintOnly" checked onchange="raLintRedraw()"> 고친 조문 관련만 보기</label></div><div id="raLint">${raLintView(A.lint, raLintOnlySet(), false, A.lintFixed)}</div>`))+
      raFold('cf',`같은 문장이 있는 다른 곳 ${raTip('고친 조문에서 수치를 바꾼 문장이 같은 내규의 다른 조·별표, 시행세칙, 다른 내규에도 그대로 있으면 함께 고칠지 확인합니다. 한쪽만 고치면 내규끼리 수치가 어긋납니다.')}`,
        `<div class="ra-row"><button class="svc-btn" onclick="raCfCheck()">${raIc('search')}같은 문장 찾기</button></div><div id="raCf">${raCfView()}</div>`)+
      raFold('rt',`개정문 검증 ${raTip('만든 개정문을 현행 조문에 다시 적용해 수정안과 같은지 확인합니다. 개정문 문형이 수정안을 빠짐없이 담았는지 스스로 검증하는 단계입니다.')}`,`<div class="ra-row"><button class="svc-btn" onclick="raRtRun()">${raIc('check')}개정문 되돌려 적용</button></div><div id="raRt">${raRtView()}</div>`)+
      raFold('review','심의 사전검토',raReviewSec('amend')),
    ()=>`<div id="raSecDocs">${raDocsView('amend')}</div>`,
  ];
  return raWiz('amend', body);
}
function raLintOnlySet(){ const el=document.getElementById('raLintOnly'); if(el&&!el.checked) return null; return new Set(RA.amend.changes.map(c=>c.no)); }
function raLintRedraw(){ const b=document.getElementById('raLint'); if(b) b.innerHTML=raLintView(RA.amend.lint, raLintOnlySet(), false, RA.amend.lintFixed); }
function raAmendWorkMsg(){ const A=RA.amend, n=raEffChanges().length+raEffAppx().length; return n||String(A.intent||'').trim()?`지금 개정 작업(${n?`수정안 ${n}건`:'개정 의도'})을 지우고 다른 ${RA_ORG.reg_word}로 새로 시작할까요?`:''; }
// 탭의 작업 내용 서명: 에이전트가 만든 그대로(사람이 손대지 않음)면 다시 실행해도 같은 결과를 얻으므로 덮어쓰기 전에 묻지 않는다
function raWorkSig(mode){
  const n=x=>String(x||'').replace(/\s+/g,' ').trim();
  if(mode==='amend'){ const A=RA.amend; return JSON.stringify([n(A.intent), raEffChanges().map(c=>[c.type,c.no,n(c.title),n(c.body)]), raEffAppx().map(x=>[x.type,x.id,n(x.head),n(x.body)])]); }
  if(mode==='bulk'){ const U=RA.bulk; return JSON.stringify([n(U.old), n(U.neu), n(U.reason), Object.keys(U.sel||{}).filter(k=>U.sel[k]).sort()]); }
  if(mode==='enact'){ const E=RA.enact; return JSON.stringify([n(E.title), n(E.contents), E.draft?n(typeof E.draft==='string'?E.draft:JSON.stringify(E.draft)):'']); }
  return '';
}
function raAgWorkMsg(mode){
  const W=RA.agent&&RA.agent.sig; if(W&&W[mode]&&W[mode]===raWorkSig(mode)) return '';
  if(mode==='amend'){ const A=RA.amend, n=raEffChanges().length+raEffAppx().length; return n||String(A.intent||'').trim()?`개정 탭의 진행 중인 작업(${n?`수정안 ${n}건`:'개정 의도'})을 지우고 에이전트 결과로 바꿀까요?`:''; }
  if(mode==='enact'){ const E=RA.enact; return E.draft||String(E.contents||'').trim()?`제정 탭의 진행 중인 작업(${E.draft?'조문 초안':'기본 정보'})을 지우고 에이전트 결과로 바꿀까요?`:''; }
  if(mode==='bulk'){ const U=RA.bulk; return U.res&&String(U.reason||'').trim()?'일괄 정비 탭의 결과와 정비 사유를 지우고 새로 찾을까요?':''; }
  if(mode==='advise'){ const V=RA.advise; return V&&raArr(V.thread).length>1?`내규 자문 탭의 이어서 묻던 질의(${V.thread.length}건)를 새 질의로 바꿀까요?`:''; }
  return '';
}
// ── 경과조치 제안: 금액·기간·비율·횟수가 바뀐 조문이 있으면 부칙에 경과조치를 둘지 묻는다 ──
// “1만5천원”·“3억 2천만원”처럼 단위가 겹친 금액은 한 덩어리로
const RA_QTY=/\d+\s*분의\s*\d+|(?:\d[\d,.]*\s*[억만천]+\s*)+(?:\d[\d,.]*\s*)?(?:원|명|회)|\d[\d,.]*\s*(?:원|일|개월|월|년|시간|분(?!\s*의)|%|퍼센트|명|회|배|호봉|점)/g;
function raQtyDiff(o,n){
  // 천 단위 쉼표는 같은 값으로(1,000원=1000원), “2024년” 같은 연도는 날짜라 금액·기간으로 보지 않는다
  const bag=t=>(String(t||'').match(RA_QTY)||[]).map(x=>x.replace(/[\s,]+/g,'')).filter(x=>!/^(?:19|20)\d\d년$/.test(x));
  const a=bag(o), b=bag(n), rm=a.slice(), ad=[];
  b.forEach(x=>{ const k=rm.indexOf(x); if(k>=0) rm.splice(k,1); else ad.push(x); });
  return rm.length||ad.length?{from:rm,to:ad}:null;
}
function raTransItems(){
  return raEffChanges().filter(c=>c.type!=='insert').map(c=>{ const o=raOld(c.no); if(!o) return null;
    if(c.type==='delete'||raEmptied(o,c)) return {no:c.no, txt:'조문 삭제'};   // 본문을 비운 조도 삭제(개정문과 같게)
    // 현행에 있던 항·호만 견준다(새로 덧붙인 항은 ‘종전 규정’이 없으므로 경과조치 대상이 아니다)
    const O=raUnits(o.body), N=new Map(raUnits(c.body).map(u=>[raUKey(u),u])), from=[], to=[];
    O.forEach(u=>{ const v=N.get(raUKey(u)); const d=raQtyDiff(raUBody(u), v?raUBody(v):''); if(d){ from.push(...d.from); to.push(...d.to); } });
    return from.length||to.length?{no:c.no, txt:`${from.join(', ')||'—'} → ${to.join(', ')||'—'}`}:null; }).filter(Boolean);
}
function raTransHint(){
  const A=RA.amend, it=raTransItems(); if(!it.length||/경과\s*조치/.test(A.addenda||'')) return '';
  return `<div class="ra-note ra-trans"><div class="ra-note-i">${raIc('info')}<div><b>경과조치를 둘지 검토하세요</b> — 금액·기간·비율 등이 바뀌거나 삭제된 조문이 있습니다. 시행 전에 이미 진행 중인 일에 어느 규정을 적용할지 부칙에 정해 두면 다툼을 막을 수 있습니다.`+
    `<ul>${it.slice(0,6).map(x=>`<li>${_e(raLbl(x.no))}: ${_e(x.txt)}</li>`).join('')}</ul>`+
    `<button class="svc-btn sm" onclick="raTransAdd()">${raIc('amend')}부칙에 경과조치 넣기</button></div></div></div>`;
}
function raTransAdd(){
  const A=RA.amend, it=raTransItems(); if(!it.length) return;
  const kind=raKind(A.title), j=raJosa(kind);
  const nos=[...new Set(it.map(x=>x.no))].sort(raCmp), lb=nos.map(raLbl);
  const lbls=lb.length<2?lb[0]:lb.slice(0,-1).join('·')+' 및 '+lb[lb.length-1];
  const tr=`(경과조치) 이 ${kind} 시행 당시 종전의 ${lbls}에 따라 진행 중인 사항에 대해서는 종전의 규정에 따른다.`;
  let cur=String(A.addenda||'').trim();
  if(!cur) cur=`제1조(시행일) 이 ${kind}${j} ${raLawDate(A.effective)||raEffDefault(kind)}부터 시행한다.`;
  else if(!/^제\s*\d+\s*조\s*\(/m.test(cur)){                     // 한 문장·①② 부칙을 조 형식으로
    const body=cur.replace(/^\s*부\s*칙\s*/,''), items=body.split(/(?=^\s*[①-⑳㉑-㉟㊱-㊿])/m).map(x=>x.trim()).filter(Boolean);
    cur=items.length>1&&/^[①-⑳㉑-㉟㊱-㊿]/.test(items[0])
      ?items.map((x,i)=>{ x=x.replace(/^[①-⑳㉑-㉟㊱-㊿]\s*/,''); return `제${i+1}조${/^\(/.test(x)?'':i?' ':'(시행일) '}${x}`; }).join('\n')
      :`제1조(시행일) ${body.replace(/^[①]\s*(?:\(시행일\)\s*)?/,'')}`;
  }
  // 조 머리(“제N조(”)만 세고 가장 큰 번호 다음으로 — “제5조는 …”처럼 줄 첫머리 인용은 세지 않는다
  const n=Math.max(0,...[...cur.matchAll(/^제\s*(\d+)\s*조\s*\(/gm)].map(m=>+m[1]))+1;
  A.addenda=cur+`\n제${n}조${tr}`; raDirty('amend'); _raSave(); raRerender('amend');
  _toast('부칙에 경과조치를 넣었습니다. 문구를 사안에 맞게 다듬으세요.',4500);
}
function raAmendSrc(v){ const A=RA.amend; if(A.src===v) return; const m=raAmendWorkMsg(); if(m&&!confirm(m)){ raRerender('amend'); return; } raGenBump('amend'); raAmendFresh({src:v, pasteText:A.pasteText}); _raArts=null; _raSave(); raRerender('amend'); }
// 다른 내규·원문으로 바꿀 때 개정 작업을 통째로 새로 만든다 — 앞 내규의 개정 의도·시행일·참고 자료·점검 결과가 새 내규에 남아 저절로 적용되지 않게
function raAmendFresh(extra){ const A=RA.amend; RA.amend=Object.assign(_raBlank().amend, {abbr:A.abbr, lawStyle:A.lawStyle}, extra||{}); return RA.amend; }
async function raPasteLoad(restore){
  const A=RA.amend; let t=restore?A.pasteText:((document.getElementById('raPasteText')||{}).value||A.pasteText);
  if(!t.trim()){ _toast('원문을 붙여 넣으세요.'); return; }
  if(restore){ if(_raBusy.paste) return; _raBusy.paste=true; }
  let d; try{ d=await raPost('/api/regagent/parse',{text:t, clean:true}); } finally{ _raBusy.paste=false; }
  if(!d.success||!(d.articles||[]).length){ _toast('“제1조(목적)” 형식의 조문을 찾지 못했습니다.'); return; }
  if(restore){                                            // 새로고침 후 복원: 작업 내용은 그대로 둔다
    if(!A.pasted||(A.pasteLoaded||A.pasteText)!==t) return;
    if(d.text) A.pasteText=A.pasteLoaded=d.text;
    _raArts={title:A.title, revision:'붙여넣은 원문', articles:d.articles, pasted:true}; raRerender('amend'); return;
  }
  if(d.text) t=d.text;                                    // 한 줄로 이어진 원문은 서버가 조·항·호마다 나눈 글을 쓴다
  const same=A.pasted&&A.pasteLoaded===t;
  A.pasteText=t; A.pasteLoaded=t;
  const ttl=((document.getElementById('raPasteTitle')||{}).value||'').trim();
  if(!same) A.title=ttl&&(A.titleIn||ttl!==A.title)?ttl:((d.preamble||'').split('\n')[0].trim().slice(0,40)||ttl||'붙여넣은 규정');
  _raArts={title:A.title, revision:'붙여넣은 원문', articles:d.articles, pasted:true};
  if(!same){ raGenBump('amend'); raAmendFresh(Object.assign({src:'paste', pasted:true, slug:'', title:A.title, pasteText:t, pasteLoaded:t},
    A.pasted?{intent:A.intent||'', effective:A.effective||'', refText:A.refText||''}:{})); }   // 같은 붙여넣기 작업의 원문 고침이면 적어 둔 의도·시행일·참고 자료는 그대로
  _raSave(); raRerender('amend');
}
function raRegPayload(){ const A=RA.amend; return A.pasted?{text:A.pasteLoaded||A.pasteText, reg:A.title}:{slug:A.slug, reg:A.title}; }
async function raPickReg(){
  const v=((document.getElementById('raRegIn')||{}).value||'').trim(); if(!v){ _toast('내규명을 입력하세요.'); return; }
  const regs=await raCatalog(); const nk=raRegKey, k=nk(v);
  const r=regs.find(x=>x.title===v)||regs.find(x=>nk(x.title)===k)||(k?regs.find(x=>nk(x.title).startsWith(k))||regs.find(x=>nk(x.title).includes(k)):null);
  if(!r){ _toast('내규를 찾지 못했습니다. 목록에서 골라 주세요.'); return; }
  if(RA.amend.slug!==r.slug){ const m=raAmendWorkMsg(); if(m&&!confirm(m)) return; raGenBump('amend'); raAmendFresh({step:0, src:'reg', pasted:false, slug:r.slug, title:r.title}); }
  _raArts=null; _raSave(); raLoadArts(r.slug);
}
async function raLoadArts(slug, quiet){
  const box=document.getElementById('raArts'); if(box && !quiet) box.innerHTML=raSpin('조문 불러오는 중…');
  _raBusy.arts=true; let d;
  try{ d=await raGet('/api/regagent/articles?slug='+encodeURIComponent(slug)); } finally{ _raBusy.arts=false; }
  if(RA.amend.slug!==slug) return;                        // 그사이 다른 내규를 고름
  if(!d.success){ _raArtsErr=d.error||'불러오기 실패'; if(box) box.innerHTML=raErr(_raArtsErr); const c=document.getElementById('raChanges'); if(c) c.innerHTML=raChangesView(); return; }
  _raArtsErr=''; _raArts=d; RA.amend.title=d.title; raApplySubs(); _raSave(); raRerender('amend');
}
// 건강검진 등에서 넘겨받은 명칭 바꿈(“옛 이름”→“새 이름”)을 해당 조문의 수정안으로 미리 넣는다
function raApplySubs(){
  const A=RA.amend, subs=raArr(A.pendingSubs); if(!subs.length||!_raArts) return;
  A.pendingSubs=[]; let n=0;
  const byNo={}; subs.forEach(x=>{ (byNo[x.no]=byNo[x.no]||[]).push(x); });
  Object.entries(byNo).forEach(([no,list])=>{
    const o=raOld(no); if(!o) return;
    const ex=A.changes.find(c=>c.no===o.no&&c.type==='modify');
    let body=ex?ex.body:o.body; const why=[];
    list.forEach(x=>{ const r=raSwapTerm(body,x.old,x.new,x.word); if(r.n){ body=r.text; n+=r.n; why.push(`“${x.old}”→“${x.new}”`); } });
    if(!why.length) return;
    if(ex){ ex.body=body; ex.why=[ex.why,...why].filter(Boolean).join(', '); }
    else A.changes.push({type:'modify',no:o.no,title:o.title,body,why:'명칭 정비: '+why.join(', ')});
    A.sel[o.no]=true;
  });
  if(n){ A.changes.sort((x,y)=>raCmp(x.no,y.no)); A.step=1; raDirty('amend'); _toast(`건강검진에서 찾은 명칭 ${n}곳을 바꿔 수정안에 넣었습니다. 내용을 확인하세요.`,5000); }
}
// 낱말 바꾸기 + 뒤따르는 조사 맞추기(“재단은”→“농진원은”, “위원회를”→“심의회를”)
function raSwapTerm(text, old, neu, word){
  if(!old||old===neu) return {text, n:0};
  const J=[['은','는'],['이','가'],['을','를'],['과','와'],['으로','로'],['으로서','로서'],['으로써','로써'],['이라','라'],['이라는','라는'],['이라고','라고'],['이라도','라도'],['이라면','라면'],['이란','란'],['이므로','므로'],['이면','면'],['이지만','지만'],['이다','다'],['이었','였'],['이나','나'],['이며','며'],['이고','고']];
  const esc=old.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
  // 앞 경계: 낱말 단위(word)면 늘, 아니어도 두 글자 이하 짧은 말(“원장”)은 앞에 한글이 붙으면 다른 낱말(“부원장”)로 본다.
  // 긴 명칭(기관 설정 stale_terms “이사장”·“실용화재단”)은 지금처럼 파생어까지 바꾼다(“부이사장”→“부원장”)
  const lb=word||old.length<=2?'(?<![가-힣])':'';
  // 조사는 낱말이 끝날 때만(“이었·였”은 어미가 이어진다: “부이사장이었다”)
  const re=new RegExp(lb+esc+'(?:(이었|였)|(으로서|으로써|이라는|이라고|이라도|이라면|이므로|이지만|으로|이라|이란|이나|이며|이고|이다|이면|에서|에게|까지|부터|로서|로써|라는|라고|라도|라면|므로|지만|은|는|이|가|을|를|과|와|로|라|란|나|며|고|다|면|의|에|도|만)(?![가-힣]))?'+(word?'(?![가-힣])':''),'g');
  let n=0; const b=raBat(neu);
  const out=text.replace(re,(m,j1,j2)=>{ n++; const j=j1||j2; if(!j) return neu;
    const pair=J.find(p=>p.includes(j)); if(!pair) return neu+j;
    const pick=pair[0].startsWith('으로')?(b===1?pair[0]:pair[1]):(b?pair[0]:pair[1]); return neu+pick; });
  return {text:out, n};
}
function raArtsView(){
  const A=RA.amend;
  if(!A.slug && !A.pasted) return `<div class="ra-empty sm">${raIc('search')}개정할 내규를 고르세요 ${raTip('「상위법 영향」·「건강검진」·「전체 점검」 결과에서 바로 넘어올 수도 있습니다.')}</div>`;
  if(!_raArts){ if(A.pasted && A.pasteText) setTimeout(()=>raPasteLoad(true),0); return raSpin('조문 불러오는 중…'); }
  const q=(A.filter||'').replace(/\s+/g,'');
  let chap='', html='';
  _raArts.articles.forEach(a=>{
    if(q && !(a.no+a.title+a.body).replace(/\s+/g,'').includes(q)) return;
    if(a.chapter&&a.chapter!==chap){ chap=a.chapter; html+=`<div class="ra-chap">${_e(chap)}</div>`; }
    html+=`<label class="ra-art${a.deleted?' del':''}"><input type="checkbox" ${A.sel[a.no]?'checked':''} ${a.deleted?'disabled':''} onchange="raSel('${_a(a.no)}',this.checked)">`+
      `<span class="ra-art-n">${_e(raLbl(a.no))}</span><span class="ra-art-t">${a.deleted?'삭제':_e(a.title)}</span><span class="ra-art-b">${_e(a.body.replace(/\n/g,' ').slice(0,90))}</span></label>`;
  });
  // 별표·서식 — 금액표·일수표·결재 서식은 조문이 아니라 여기 있다(“일비 3만원”은 별표 2). 조문처럼 골라 고친다
  const X=raArr(_raArts.appendix);
  if(X.length){ html+=`<div class="ra-chap">별표·서식 ${X.length}개</div>`;
    X.forEach(x=>{ if(q && !(x.id+x.head+x.body).replace(/\s+/g,'').includes(q)) return;
      html+=`<label class="ra-art"><input type="checkbox" ${(A.selx||{})[x.id]?'checked':''} onchange="raSelX('${_a(x.id)}',this.checked)">`+
        `<span class="ra-art-n">${_e(x.id)}</span><span class="ra-art-t">${_e(raAppxTitle(x))}</span><span class="ra-art-b">${_e(x.body.replace(/\n/g,' ').slice(0,90))}</span></label>`; }); }
  const nsel=Object.values(A.sel).filter(Boolean).length+Object.values(A.selx||{}).filter(Boolean).length;
  return `<div class="ra-meta">「${_e(_raArts.title)}」 ${_e(_raArts.revision||'')}${RA_VR}${_raArts.articles.length}개 조${X.length?`${RA_VR}별표·서식 ${X.length}개`:''}${RA_VR}선택 <b id="raSelCnt">${nsel}</b>개 <input class="ra-in sm" type="search" aria-label="조문·별표 검색" style="max-width:200px" placeholder="조문·별표 검색" value="${_e(A.filter||'')}" oninput="RA.amend.filter=this.value;document.getElementById('raArtList').innerHTML=raArtsList();raSelAllLabel()">`+
    `<span class="ra-row ra-selall"><button class="svc-btn sm" id="raSelAllBtn" onclick="raSelAll(true)">${raIc('check')}${q?'찾은 것 모두 선택':'전부 선택'}</button><button class="svc-btn sm ghost" onclick="raSelAll(false)" ${nsel?'':'disabled'} id="raSelNoneBtn">선택 취소</button></span></div><div class="ra-arts" id="raArtList">${html}</div>`;
}
function raArtsList(){ const t=document.createElement('div'); t.innerHTML=raArtsView(); const l=t.querySelector('#raArtList'); return l?l.innerHTML:''; }
function raSelCount(){ const A=RA.amend; return Object.keys(A.sel||{}).length+Object.keys(A.selx||{}).length; }
function raSel(no,on){ if(on) RA.amend.sel[no]=true; else delete RA.amend.sel[no]; _raSave(); const c=document.getElementById('raSelCnt'); if(c) c.textContent=raSelCount(); const nb=document.getElementById('raSelNoneBtn'); if(nb) nb.disabled=!raSelCount(); raWizSync('amend'); }
function raSelX(id,on){ const A=RA.amend; A.selx=A.selx||{}; if(on) A.selx[id]=true; else delete A.selx[id]; _raSave(); const c=document.getElementById('raSelCnt'); if(c) c.textContent=raSelCount(); const nb=document.getElementById('raSelNoneBtn'); if(nb) nb.disabled=!raSelCount(); raWizSync('amend'); }
// 여러 개를 고르는 목록에 붙이는 단추 한 쌍. filtered면 “찾은 것 모두 선택”, 고른 것이 없으면 “선택 취소”는 흐리게
function raAllNone(onAll, onNone, n, filtered, id){
  return `<span class="ra-selall"${id?` id="${id}"`:''}><button class="svc-btn sm" onclick="${onAll}">${raIc('check')}${filtered?'찾은 것 모두 선택':'전부 선택'}</button>`+
    `<button class="svc-btn sm ghost" onclick="${onNone}" ${n?'':'disabled'}>선택 취소</button></span>`; }
// 전부 선택(검색 중이면 찾은 것만, 삭제된 조는 빼고) · 선택 취소(조문·별표 모두)
function raSelAll(on){
  const A=RA.amend; if(!_raArts) return; A.selx=A.selx||{};
  if(!on){ A.sel={}; A.selx={}; }
  else { const q=(A.filter||'').replace(/\s+/g,'');
    _raArts.articles.forEach(a=>{ if(!a.deleted&&(!q||(a.no+a.title+a.body).replace(/\s+/g,'').includes(q))) A.sel[a.no]=true; });
    raArr(_raArts.appendix).forEach(x=>{ if(!q||(x.id+x.head+x.body).replace(/\s+/g,'').includes(q)) A.selx[x.id]=true; }); }
  _raSave();
  const l=document.getElementById('raArtList'); if(l) l.innerHTML=raArtsList();
  const c=document.getElementById('raSelCnt'); if(c) c.textContent=raSelCount();
  const nb=document.getElementById('raSelNoneBtn'); if(nb) nb.disabled=!raSelCount();
  raWizSync('amend');
}
function raSelAllLabel(){ const b=document.getElementById('raSelAllBtn'); if(b) b.lastChild.textContent=(RA.amend.filter||'').trim()?'찾은 것 모두 선택':'전부 선택'; }
function raSelHint(){ const n=raSelCount();
  // “제N조” 조문이 하나도 없는 문서(매뉴얼·안내서 형식) — 빈 목록 앞에서 막히지 않게 이유와 다음 할 일을 알린다
  if(_raArts&&!raArr(_raArts.articles).length&&!raArr(_raArts.appendix).length)
    return `${raIc('alert')}「${_e(_raArts.title||'')}」에는 “제N조” 형식의 조문이 없습니다(매뉴얼·안내서 형식). 그래서 조문 단위로 고를 수 없습니다. 고칠 부분을 조문 형식으로 “원문 붙여넣기”에 넣거나, 새로 조문 체계로 만들려면 제정을 쓰세요.`;
  return `${raIc('info')}${n?`조문·별표 <b>${n}</b>개를 골랐습니다. “다음”을 눌러 고치세요.`:'고칠 조문이나 별표·서식을 체크하세요. 신설만 하거나 AI에게 맡기려면 체크하지 않아도 됩니다.'}`; }
function raOld(no){ return _raArts?_raArts.articles.find(a=>a.no===no):null; }
// ── 별표·서식 블록 ─────────────────────────────────────────────────────────
function raOldX(id){ return _raArts?raArr(_raArts.appendix).find(x=>x.id===id):null; }
// 머리 줄의 제목: “〔별표 2〕〈 제10조부터 … 관련 〉 <개정 …>” 다음 줄이 표 이름(“국내여비지급표”)이면 그것, 아니면 괄호 안의 관련 조문
function raAppxTitle(x){ const first=String(x.body||'').split('\n')[0]||''; if(first&&first.length<=30&&!/^[\d(（〈<]/.test(first)) return first; const m=String(x.head||'').match(/[〈<(（]\s*([^〉>)）]{2,40})\s*[〉>)）]/); return m?m[1].trim():''; }
// 머리 줄이 관련 조문으로 적은 조 번호(“제10조부터 제13조까지 및 제15조제1항 관련” → 10,11,12,13,15)
function raAppxCites(head){
  const out=[]; const re=/제\s*(\d+)\s*조(?:\s*의\s*(\d+))?(\s*부터\s*제\s*(\d+)\s*조\s*까지)?/g; let m;
  while((m=re.exec(String(head||'')))){ if(m[3]&&!m[2]){ for(let k=+m[1];k<=+m[4];k++) out.push(String(k)); } else out.push(m[1]+(m[2]?'의'+m[2]:'')); }
  return [...new Set(out)];
}
function raXText(x){ return [x.head, x.body].filter(s=>String(s||'').trim()).join('\n'); }
// 개정문 별지의 머리 줄: 괄호 속 이름이 id 와 같아야 역적용이 짝을 찾는다 — 괄호가 없거나(“별표 1 수당표”) 번호가 다르면 id 로 다시 쓴다
function raXHead(x){
  const h=String(x.head||'').trim(), m=h.match(/^[\[［〔【<＜(（]\s*(별표|별지)\s*([^\]］〕】>＞)）]{0,30}?)\s*[\]］〕】>＞)）]/);
  if(m&&(m[1]+' '+m[2]).replace(/\s+/g,' ').trim()===x.id) return h;
  const rest=m?h.slice(m[0].length).trim():h.replace(/^(?:별표|별지)\s*(?:제?\s*[\d\-]+\s*호(?:의\s*\d+)?\s*서식|\d+(?:\s*의\s*\d+)?)?/,'').trim();
  return `〔${x.id}〕`+(rest?(/^[〈<(（]/.test(rest)?'':' ')+rest:'');
}
// 별표의 표 모양: 서버가 원본 HTML 표에서 뽑은 칸별 줄 수·병합(layout, /api/regagent/articles)을 써서 줄글 본문을 표로 되돌린다.
// 본문 줄 수가 모양과 맞을 때만(값만 바꾼 개정) 표로, 줄을 넣거나 뺐으면 null → 지금처럼 글로 둔다
function raXLayout(x){ const o=x&&(x.layout?x:raOldX(x.id)); return o&&Array.isArray(o.layout)?o.layout:null; }
function raXTable(x){
  const lay=raXLayout(x); if(!lay) return null;
  const L=String(x.body||'').split('\n').filter(l=>l.trim());
  const need=lay.reduce((n,s)=>n+(s.row?s.table.length:s.table?s.table.reduce((m,r)=>m+r.reduce((k,c)=>k+(+c.n||0),0),0):(+s.lines||0)),0);
  if(need!==L.length) return null;
  let i=0; const take=n=>L.slice(i,i+=n);
  if(lay.some(s=>s.row)){                                         // 한 줄에 한 행(“칸 | 칸”)인 본문
    const T=lay.map(s=>s.table?{table:take(s.table.length).map((l,k)=>{ const c=raXCells(l), r=s.table[k]; return c.length===r.length?r.map((x,j)=>({t:c[j].t, cs:+x.cs||1, rs:+x.rs||1})):null; })}:{lines:take(+s.lines||0)});
    return T.some(s=>s.table&&s.table.includes(null))?null:T; }
  return lay.map(s=>s.table?{table:s.table.map(r=>r.map(c=>({t:take(+c.n||0).join('\n'), cs:+c.cs||1, rs:+c.rs||1})))}:{lines:take(+s.lines||0)});
}
// “칸 | 칸” 한 줄 → [{t: 칸 글, i: 줄 안 위치}] (빈 칸은 '')
function raXCells(line){ const s=String(line||''), out=[]; let a=0; for(let i=0;i<=s.length;i++) if(i===s.length||s[i]==='|'){ const c=s.slice(a,i), t=c.trim(); out.push({t, i:a+(t?c.indexOf(t):0)}); a=i+1; } return out; }
// 대비표용: 표의 한 행을 한 줄로(칸은 “ │ ”로 잇는다) — 칸마다 한 줄이던 것을 행 단위로 견준다. 첫 행(열 제목)은 늘 남긴다
function raXRowLines(x){
  const T=raXTable(x); if(!T) return null;
  const out=[], hdr=new Set();
  T.forEach(s=>{ if(s.lines) out.push(...s.lines); else s.table.forEach((r,k)=>{ const l=r.map(c=>c.t.replace(/\s*\n\s*/g,' ').trim()).join(' │ '); if(!k) hdr.add(l); out.push(l); }); });
  return {lines:out, hdr};
}
function raXChanged(x){ if(x.type!=='modify') return true; const o=raOldX(x.id); if(!o) return true; const n=s=>String(s||'').replace(/\s+/g,' ').trim(); return n(o.body)!==n(x.body)||n(o.head)!==n(x.head); }
function raEffAppx(){ return raArr(RA.amend.appx).filter(raXChanged); }
// 개정문 문형 — 별표는 조문처럼 글자를 짚지 않고 통째로 바꾼다: “별표 2를 별지와 같이 한다.” 내용은 부칙 뒤에 붙는다
function raAppxSentence(x){
  const id=x.id, eul=raEul(id);
  if(x.type==='delete') return `${id}${eul} 삭제한다.`;
  if(x.type==='insert'||!raOldX(id)) return `${id}${eul} 별지와 같이 신설한다.`;
  return `${id}${eul} 별지와 같이 한다.`;
}
// 개정 반영 별표·서식 전체(고친 것은 고친 대로, 지운 것은 빼고, 신설은 뒤에) — 전부개정안·점검용
function raAppxAll(){
  const A=RA.amend, X=raArr(_raArts&&_raArts.appendix), ch=raArr(A.appx), out=[];
  const seen=new Set();                                          // 같은 이름의 별표가 둘 이상이면 수정안은 첫 것에만(raOldX·개정문 적용과 같게)
  X.forEach(o=>{ const first=!seen.has(o.id); seen.add(o.id); const c=first&&ch.find(x=>x.id===o.id); if(c&&c.type==='delete') return; out.push(c&&c.type==='modify'?{id:c.id,head:c.head||o.head,body:c.body}:o); });
  ch.filter(c=>c.type==='insert'||(c.type==='modify'&&!raOldX(c.id))).forEach(c=>out.push({id:c.id,head:c.head,body:c.body}));
  return out;
}
function raAddAppx(){
  const A=RA.amend; if(!_raArts){ _toast('먼저 내규를 불러오세요.'); return; }
  const X=raArr(_raArts.appendix), nums=X.map(x=>+(String(x.id).match(/별표\s*(\d+)/)||[])[1]).filter(Boolean);
  const dflt=`별표 ${Math.max(0,...nums)+1}`;
  const name=prompt('신설할 별표·서식 이름을 적으세요 (예: 별표 8, 별지 제3호 서식)', dflt); if(!name) return;
  const id=String(name).replace(/[\[［〔【\]］〕】]/g,'').replace(/\s+/g,' ').trim(); if(!id) return;
  if(raOldX(id)||raArr(A.appx).some(x=>x.id===id)){ _toast(`${id}${raJosa(id,['은','는'])} 이미 있습니다.`); return; }
  A.appx=raArr(A.appx); A.appx.push({type:'insert',id,head:`〔${id}〕〈 제○조 관련 〉`,body:'',why:''}); raDirty('amend', true); _raSave(); raRerender('amend');
}
// 다른 곳이 바뀌었는데 이 카드는 그대로면 한 줄로 접어 둔다(펼쳐서 고칠 수 있다)
function raAnyEff(){ return raEffChanges().length+raEffAppx().length>0; }
function raIdleWrap(idle, label, card){
  return idle?`<details class="ra-chg-idle"><summary>${raIc('doc')}<b>${_e(label)}</b><span class="ra-sub">변경 없음 — 펼쳐서 고치기</span></summary>${card}</details>`:card; }
function raAppxCards(){
  const A=RA.amend, X=raArr(A.appx); if(!X.length) return '';
  const tl={modify:'개정',insert:'신설',delete:'삭제'};
  return `<div class="ra-chap" style="margin-top:12px">별표·서식 수정안 ${X.length}건 ${raTip('표는 줄마다 한 칸씩 적힌 글로 보입니다. 숫자만 바꾸면 되는 경우가 대부분이라 그 줄만 고치세요. 개정문은 “별표 N을 별지와 같이 한다.”로 쓰고 바뀐 별표 전체를 부칙 뒤에 붙입니다.')}</div>`+X.map((x,i)=>{
    const o=raOldX(x.id);
    return raIdleWrap(!raXChanged(x)&&raAnyEff(), `${x.id}${o?' '+raAppxTitle(o):''}`, `<div class="ra-chg t-${x.type} t-appx"><div class="ra-chg-h"><select class="ra-in sm" aria-label="${_e(x.id)} 개정 유형" onchange="raChgX(${i},'type',this.value)">${Object.entries(tl).map(([k,v])=>`<option value="${k}"${x.type===k?' selected':''}>${v}</option>`).join('')}</select>`+
      `<b>${_e(x.id)}</b>${o?`<span class="ra-sub">${_e(raAppxTitle(o))}</span>`:''}${x.why?`<span class="ra-sub">${_e(x.why)}</span>`:''}<span class="ra-chip warn" id="raNcX${i}"${raXChanged(x)?' hidden':''}>변경 없음</span>`+
      `<button class="ra-x" title="이 수정안 빼기" onclick="raChgXDel(${i})" aria-label="빼기">${raIc('x')}</button></div>`+
      `<div id="raSenX${i}">${raSenPreviewX(x)}</div>`+
      `<div class="ra-chg-b"><div class="ra-old"><div class="ra-lab">현행</div><div id="raOdX${i}">${raChgOldHtmlX(x,o)}</div></div>`+
      `<div class="ra-new"><div class="ra-lab">개정안</div>${x.type==='delete'?`<span class="ra-mu">이 ${_e(x.id.startsWith('별지')?'서식':'별표')}을 삭제합니다.</span>`:
        `<input class="ra-in sm mono" style="margin-bottom:6px" aria-label="${_e(x.id)} 머리 줄" placeholder="머리 줄 (예: 〔별표 2〕〈 제15조 관련 〉)" value="${_e(x.head||'')}" oninput="raChgX(${i},'head',this.value,1)">`+
        `<div class="ra-hl"><div class="ra-hl-b" id="raHlX${i}" aria-hidden="true">${raBodyHl(o?o.body:'',x.body)}</div><textarea class="ra-ta mono ra-hl-t" aria-label="${_e(x.id)} 개정안" rows="${Math.min(18,Math.max(4,(x.body||'').split('\n').length+1))}" oninput="raChgX(${i},'body',this.value,1);raHlNowX(${i},this)" onscroll="this.previousElementSibling.scrollTop=this.scrollTop">${_e(x.body||'')}</textarea></div>`}</div></div></div>`);
  }).join('');
}
function raChgX(i,k,v,soft){ const A=RA.amend, x=raArr(A.appx)[i]; if(!x) return;
  if(k==='type'){ const o=raOldX(x.id);
    if(v==='insert'&&o){ _toast(`${x.id}${raJosa(x.id,['은','는'])} 이미 있는 별표입니다. 신설은 “＋ 별표·서식 신설”로 새 이름을 쓰세요.`); raRerender('amend'); return; }
    if(v!=='insert'&&!o){ _toast(`${x.id}${raJosa(x.id,['은','는'])} 현행에 없어 신설로 둡니다.`); raRerender('amend'); return; }
    if(v!=='delete'&&x.type==='delete'&&!x.body&&o){ x.head=o.head; x.body=o.body; } }
  x[k]=v; raDirty('amend', k==='type'); _raSave();
  if(!soft) raRerender('amend'); else { raRefreshCmp(); const e=document.getElementById('raSenX'+i); if(e) e.innerHTML=raSenPreviewX(x); const n=document.getElementById('raNcX'+i); if(n) n.hidden=raXChanged(x); const od=document.getElementById('raOdX'+i); if(od) od.innerHTML=raChgOldHtmlX(x,raOldX(x.id)); } }
function raChgXDel(i){ const x=raArr(RA.amend.appx)[i]; if(x&&raXChanged(x)&&!confirm(`${x.id} 수정안을 빼면 고친 내용이 사라집니다. 뺄까요?`)) return; RA.amend.appx.splice(i,1); raDirty('amend', true); _raSave(); raRerender('amend'); }
function raSenPreviewX(x){ return raXChanged(x)?`<div class="ra-sen">${raIc('doc')}<span>${_e(raAppxSentence(x))}</span></div>`:''; }
// 고친 조문과 관련된 별표(머리 줄에 그 조를 적은 것)를 수정안 칸에 담는다 — 에이전트·직접 고치기에서 함께 쓴다
// ── 지시문의 수치(“일비를 3만원으로”)를 조문·별표에 바로 반영한다. 표는 머리 줄과 행의 칸 수가 맞아 열을 확정할 수 있을 때만 바꾸고,
//    조문은 그 낱말 바로 뒤(30자 안)의 같은 단위 숫자만 바꾼다. 확정할 수 없으면 손대지 않는다(사용자가 확인·수정). ──
const RA_VQ_UNIT='억\\s*원|천\\s*만\\s*원|백\\s*만\\s*원|만\\s*원|천\\s*원|원|일|개월|년|시간|주일|주(?![가-힣])|퍼센트|%|회|명|인|세|배|점';
// “일수·금액·기간·한도”처럼 그 자체로는 무엇인지 모르는 말은 앞 낱말(“연차휴가 일수” → 연차휴가)을 열쇠로 쓴다
const RA_VQ_GENERIC=/^(?:일수|금액|기간|기한|(?:보고|제출|신청|처리|정산)\s*기한|한도|횟수|시간|비율|요율|액수|상한액?|하한액?|기준액?|단가|수당액|지급액|지급률|일|액|수|이상|이하|미만|초과|이내|매월|매년|매주|연간|주|월|연|현행|최대|최소|최장|최단|총|최대\s*일수|기간은)$/;
// 금액·기간 한 덩어리 — “2만5천원”·“25,000원”·“3만 원”·“14일”. 앞이 숫자·쉼표면(“25,000”의 “000”) 잡지 않는다
const RA_VQ_AMT=`(?<![\\d,.])(?:\\d[\\d,]*(?:\\.\\d+)?\\s*만\\s*\\d[\\d,]*\\s*천\\s*원|\\d[\\d,]*(?:\\.\\d+)?\\s*(?:${RA_VQ_UNIT}))`;
function raVqAmt(s){ const t=String(s||'').replace(/\s/g,'');
  const m=t.match(/^(\d[\d,]*(?:\.\d+)?)만(\d[\d,]*)천원$/); if(m) return parseFloat(m[1].replace(/,/g,''))*10000+parseFloat(m[2].replace(/,/g,''))*1000;
  const k=t.match(/^(\d[\d,]*(?:\.\d+)?)(.*)$/); return k?raVqNum(k[1],k[2]):NaN; }
function raVqUnitOf(s){ const u=String(s||'').replace(/[\d,.\s]/g,''); return /원$/.test(u)?'원':u==='퍼센트'?'%':u==='인'?'명':u==='주'?'주일':u; }
function raVqFmtAmt(v, src){                      // 원래 덩어리(“2만5천원”·“25,000원”)의 표기를 따라 새 값을 쓴다
  const s=String(src||'').replace(/\s/g,'');
  if(/만\d[\d,]*천원$/.test(s)) return v%10000===0?`${v/10000}만원`:v%1000===0&&v>10000?`${Math.floor(v/10000)}만${(v%10000)/1000}천원`:v.toLocaleString('en-US')+'원';
  const k=String(src).match(/^(\d[\d,]*(?:\.\d+)?)\s*(.*)$/); return k?raVqFmt(v,k[1],k[2]):String(v);
}
// 열쇠말 끝 조사 떼기 — 을·를·은·는·의는 떼고, 이·가는 원문에 그대로 있으면 둔다(“연차휴가”·“병가”가 “연차휴”·“병”이 되지 않게)
function raVqKeyWord(w){ w=String(w||''); if(/(?:을|를|은|는|의)$/.test(w)) return w.slice(0,-1);
  if(/(?:이|가)$/.test(w)&&w.length>2){ const all=_raArts?raArr(_raArts.articles).map(a=>String(a.title||'')+String(a.body||'')).join('').replace(/\s+/g,''):'';
    if(all&&!all.includes(w)&&all.includes(w.slice(0,-1))) return w.slice(0,-1); }
  return w; }
// 요청문의 다른 낱말(“4시간 미만”·“출산”) — 한 조 안에 같은 현행 값이 여럿일 때 어느 것인지 가리는 데 쓴다
function raVqCtxWords(t, a, b){
  return String(t||'').replace(a,' ').replace(b,' ').replace(/제\s*\d+\s*조(?:\s*의\s*\d+)?/g,' ')
    .split(/[^가-힣A-Za-z0-9]+/).map(w=>/(?:회의|강의|협의|심의|결의|동의|합의|건의|논의|문의)$/.test(w)?w:w.replace(/(?:에서|으로|을|를|은|는|이|가|의|에|로|도)$/,''))
    .filter(w=>w.length>=2&&!/(?:규정|규칙|지침|세칙|요령|기준)$/.test(w)&&!RA_VQ_GENERIC.test(w)&&!/(?:줘|해|요|(?<!배우|근로|퇴직|담당|책임|후보|대상|계약|신청|환|감독|사용|종사)자|고|게|서)$/.test(w)&&!/^(?:올려|내려|바꿔|늘려|줄여|변경|조정|인상|인하|현행|현재|지금)/.test(w)); }
// 값의 모양을 풀지 않고 적힌 그대로 찾아 바꾸는 지시 — 분수(100분의 5)와 단위가 달라지는 기간(180일 → 1년)
const RA_VQ_LITV=`(?<![\\d,.])(?:\\d[\\d,]*\\s*분의\\s*\\d[\\d,]*(?:\\.\\d+)?|\\d[\\d,]*(?:\\.\\d+)?\\s*(?:${RA_VQ_UNIT}|분(?!의)))`;
function raVqLit(t){
  const m=String(t||'').match(new RegExp(`(?:([가-힣A-Za-z·]{2,14})\\s*(?:을|를|은|는|이|가|의)?\\s+)?(?:현행\\s*)?(${RA_VQ_LITV})\\s*(?:이내|이하|이상)?\\s*(?:(?:에서|을|를|인\\s*것을)\\s*(${RA_VQ_LITV})\\s*(?:이내|이하|이상)?\\s*(?:으로|로)|(?:→|->|⇒|➔)\\s*(${RA_VQ_LITV}))`));
  if(!m) return null;
  const a=m[2].trim(), b=(m[3]||m[4]).trim(), sq=s=>s.replace(/\s+/g,''); if(sq(a)===sq(b)) return null;
  let key=raVqKeyWord(m[1]); if(key.length<2||RA_VQ_GENERIC.test(key)||/(?:규정|규칙|지침|세칙|요령|정관|강령)(?:에서|의|상|에)?$/.test(key)||/^(?:제\d+조|조문|내규|규정|현행)$/.test(key)) key='';
  const body=sq(a).split('').map(c=>c.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('\\s*');
  return {key:key||sq(a), val:b, unit:'', old:sq(a), oldStr:a.replace(/\s+/g,' '), keyless:!key, ctx:raVqCtxWords(t,m[2],m[3]||m[4]), lit:`(?<![\\d,.])${body}(?!\\d)`};
}
// 그 자리가 든 항의 번호(항이 없으면 0)
function raHangAt(body, i){ let h=0; const re=/(?:^|\n|[.。]\s)\s*(?:[(（<＜][^()（）<>＜＞\n]{0,60}[)）>＞]\s*)*([①-⑳㉑-㉟㊱-㊿])/g; let m; while((m=re.exec(String(body||'')))&&m.index+m[0].length<=i) h=RA_HANG.indexOf(m[1])+1; return h; }
// “월급날을 20일로” — 내규는 ‘지급일’이라고 적는다. 내규에 그 말이 그대로 있으면 두고, 없을 때만 바꿔 찾는다
function raVqPlain(t){ return String(t||'').replace(/월급날|급여일|(?:월급|급여|보수)\s*(?:주는|나오는|받는)\s*날/g,w=>_raArts&&raArr(_raArts.articles).some(a=>(String(a.title||'')+String(a.body||'')).includes(w))?w:'지급일')
  .replace(/돌아가(?:셨|시|신)\S*(?:\s*(?:때|경우|날))?(?:의|에)?/g,'사망').replace(/부모님/g,'부모')
  .replace(/([가-힣]{2,12})(?:은|는|을|를)\s*(\d+\s*(?:년|개월|일))\s*(?:간|동안)?\s*(보존|보관)(?:하도록|하게|하는\s*것으로|한다|해)(?:\s*(?:해\s*)?(?:줘|주세요))?/g,'$1 $3기간을 $2로'); }
function raVqReq(t){
  t=raVqPlain(t);
  // ① 현행 값을 함께 적은 꼴 — “여비 2만원을 3만원으로”·“14일에서 30일로”·“2만5천원 → 3만원”: 그 값과 같은 곳만 바꾼다(다른 숫자를 건드리지 않게)
  const mo=t.match(new RegExp(`(?:([가-힣A-Za-z·]{2,14})\\s*(?:을|를|은|는|이|가|의)?\\s+)?(?:현행\\s*)?(${RA_VQ_AMT})\\s*(?:이내|이상|이하|미만|초과|전|후)?\\s*(?:(?:에서|을|를|이던\\s*것을|인\\s*것을)\\s*(${RA_VQ_AMT})\\s*(?:이내|이상|이하|미만|초과|전|후)?\\s*(?:으로|로)|(?:→|->|⇒|➔)\\s*(${RA_VQ_AMT}))`));
  if(mo){ const nw=mo[3]||mo[4], ou=raVqUnitOf(mo[2]), nu=raVqUnitOf(nw), old=raVqAmt(mo[2]), val=raVqAmt(nw);
    if(ou===nu&&isFinite(old)&&isFinite(val)&&old!==val){
      let key=raVqKeyWord(mo[1]);
      if(key.length<2||RA_VQ_GENERIC.test(key)||/(?:규정|규칙|지침|세칙|요령|정관|강령)(?:에서|의|상|에)?$/.test(key)||/^(?:제\d+조|조문|내규|규정|현행|지급액|금액|(?:신청\s*)?(?:자격|요건|조건|대상|사유))$/.test(key)) key='';
      return {key:key||mo[2].replace(/\s/g,''), val, unit:nu, old, oldStr:mo[2].replace(/\s+/g,''), keyless:!key, ctx:raVqCtxWords(t, mo[2], nw)}; } }
  const li=raVqLit(t); if(li) return li;                             // 분수·단위가 바뀌는 값(“100분의 5를 100분의 3으로”·“180일을 1년으로”)
  const m=t.match(new RegExp(`(?:([가-힣A-Za-z·]{2,14})\\s+)?([가-힣A-Za-z·]{1,14})\\s*(\\d[\\d,]*(?:\\.\\d+)?)\\s*(${RA_VQ_UNIT})\\s*(?:이내|이하|이상|한도|범위|전|후)?\\s*(?:으로|로|까지)`));
  if(!m) return null;
  const strip=w=>String(w||'').replace(/(을|를|은|는|이|가|의)$/,'');
  let key=strip(m[2]);
  if(new RegExp(`^(?:${RA_VQ_UNIT})(?:에서|이내|을|를)$`).test(key.replace(/\s/g,''))) return null;   // “일에서”·“원에서” — 단위 낱말은 찾을 말이 아니다
  if(RA_VQ_GENERIC.test(key)){ const pv=String(m[1]||'').replace(/(?:을|를|은|는|의)$/,''); if(!pv||pv.length<2||/^(?:제\d+조|조문|내규|규정)$/.test(pv)) return null; key=pv;
    if(/^(?:최대|최소|최장|최단|총)$/.test(pv)||(/^(?:주|월|연|매월|매년|매주|연간|최대|최소|최장|최단|총)$/.test(strip(m[2]))&&RA_VQ_GENERIC.test(pv))){ const b=t.slice(0,m.index).match(/([가-힣A-Za-z·]{2,14})\s*$/), w=b?b[1].replace(/(?:의|은|는|을|를)$/,''):''; if(w.length<2||RA_VQ_GENERIC.test(w)) return null; key=w; } }   // “교육 시간을 연 40시간으로” → 교육
  if(/^(?:본인|자녀|배우자|부모|조부모|형제자매|직원|임원|임직원)$/.test(key)){ const pv=String(m[1]||'').replace(/(?:을|를|은|는|의)$/,''); if(pv.length<2||/^(?:제\d+조|조문|내규|규정|직원|임원|본인)$/.test(pv)||RA_VQ_GENERIC.test(pv)) return null; key=pv; }   // “결혼 휴가 본인 7일로” — 누구인지를 뒤에 적은 꼴
  if(key.length<2) return null;
  let n=parseFloat(m[3].replace(/,/g,'')), u=m[4].replace(/\s/g,'');
  if(u==='억원'||u==='천만원'||u==='백만원'){ n=raVqNum(n,u); u='원'; } else if(u==='만원'){ n*=10000; u='원'; } else if(u==='천원'){ n*=1000; u='원'; } else if(u==='퍼센트') u='%'; else if(u==='인') u='명';
  const st=key.match(/^(통지|통보|제출|신고|신청|보고|청구|공고|보존|보관|정산)(?:기한|기간)$/), has=w=>raArr(_raArts&&_raArts.articles).some(a=>String(a.title+a.body).replace(/\s+/g,'').includes(w));
  if(st&&_raArts&&!has(key)) key=st[1];                             // “신고기한을 5일로” — 원문은 “…10일 이내에 신고하여야 한다”
  const pm=t.slice(0,m.index+m[0].length).match(new RegExp('(?<![가-힣\\d])'+RA_VQ_PERQ+'\\d[\\d,.]*\\s*\\S*$')), per=pm?raVqPerOf(pm[1]):'';
  return Object.assign({key, val:n, unit:u}, per?{per}:{});
}
function raVqNum(num, unit){ const n=parseFloat(String(num).replace(/,/g,'')); const u=String(unit||'').replace(/\s/g,''); return u==='억원'?n*1e8:u==='천만원'?n*1e7:u==='백만원'?n*1e6:u==='만원'?n*10000:u==='천원'?n*1000:n; }
function raVqFmt(v, num, unit){                 // 원래 표기(2만원·25,000·25000)를 따라 새 값을 쓴다
  const u=String(unit||'').replace(/\s/g,'');
  const big={억원:1e8,천만원:1e7,백만원:1e6}[u];
  if(big){ const x=v/big; return x>=1&&Number.isInteger(x*10)?String(x)+unit:v>=1e8&&Number.isInteger(v/1e7)?String(v/1e8)+'억원':(v/10000).toLocaleString('en-US')+'만원'; }
  if(u==='만원'){ const x=v/10000; return (Number.isInteger(x)?String(x):String(+x.toFixed(2)))+String(unit).replace(/^만/,'만'); }
  if(u==='천원'){ const x=v/1000; return (Number.isInteger(x)?String(x):String(+x.toFixed(2)))+unit; }
  return (/,/.test(num)||(v>=10000&&/,/.test(String(num))))?v.toLocaleString('en-US')+(unit||''):String(v)+(unit||'');
}
const raVqKeyRe=k=>k.split('').map(ch=>ch.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('\\s*');
// “5인 이상의 출석과 …”은 위원 수가 아니라 의사정족수다 — 출석·의결을 말하지 않은 인원 지시로는 바꾸지 않는다
const RA_VQ_QUO=/^\s*(?:이상|초과)?\s*(?:의|이|가)?\s*(?:재적)?\s*(?:위원|이사)?\s*(?:의|이|가)?\s*(?:출석|참석|찬성)/;
function raVqInText(body, q){
  if(q.old!=null){                                                // 현행 값을 적었으면 그 값과 같은 곳만(단위가 같은 것만) 바꾼다
    const src=String(body), hits=[]; let m; const re=new RegExp(RA_VQ_AMT,'g');
    while((m=re.exec(src))){ if(raVqUnitOf(m[0])===q.unit&&raVqAmt(m[0])===q.old) hits.push({i:m.index, s:m[0]}); }
    let pick=hits;
    if(hits.length>1){                                            // 같은 조 안에 여럿(“4시간 미만 … 1만원”·“차량 이용 … 1만원을 감하여”) — 앞 구절이 요청문 낱말과 맞는 것만
      const ctx=raArr(q.ctx), sc=hits.map(h=>{ const pre=src.slice(Math.max(0,h.i-40),h.i), cut=Math.max(pre.lastIndexOf(','),pre.lastIndexOf('.'),pre.lastIndexOf('\n'),pre.lastIndexOf('，'));
        const seg=(cut>=0?pre.slice(cut+1):pre).replace(/\s+/g,''); return ctx.filter(w=>seg.includes(w.replace(/\s+/g,''))).length; });
      const best=Math.max(...sc); pick=best>0?hits.filter((h,k)=>sc[k]===best):[];
      if(!pick.length||pick.length===hits.length) return {body:src, n:0, olds:[], multi:hits.length}; }
    let out=src; [...pick].reverse().forEach(h=>{ out=out.slice(0,h.i)+raVqFmtAmt(q.val,h.s)+out.slice(h.i+h.s.length); });
    return {body:out, n:pick.length, olds:pick.map(h=>h.s.replace(/\s+/g,''))};
  }
  const ure=q.unit==='원'?'(?:만\\s*원|천\\s*원|원)':q.unit==='%'?'(?:%|퍼센트)':q.unit==='명'?'(?:명|인)':q.unit;
  const re=new RegExp(`(${raVqKeyRe(q.key)}[^\\n.。]{0,30}?)(\\d[\\d,]*(?:\\.\\d+)?)\\s*(${ure})`,'g');
  let n=0; const olds=[];
  let out=String(body).replace(re,(all,pre,num,unit,at,src)=>{ if(q.noQuo&&RA_VQ_QUO.test(src.slice(at+all.length))) return all; const old=raVqNum(num,unit); if(old===q.val) return all; n++; olds.push(num+unit); return pre+raVqFmt(q.val,num,unit); });
  // 낱말 뒤에서 못 찾으면 숫자가 앞에 오는 꼴(“15일의 연차휴가”·“3년간의 수습기간”)을 본다 — 숫자 바로 뒤에 그 낱말이 붙은 곳만
  if(!n&&!re.test(String(body))){
    const re2=new RegExp(`(\\d[\\d,]*(?:\\.\\d+)?)\\s*(${ure})((?:\\s*간)?(?:\\s*의)?\\s*(?:[가-힣]{1,4}\\s+)?${raVqKeyRe(q.key)})`,'g');
    out=out.replace(re2,(all,num,unit,post)=>{ const old=raVqNum(num,unit); if(old===q.val) return all; n++; olds.push(num+unit); return raVqFmt(q.val,num,unit)+post; });
  }
  return {body:out, n, olds};
}
// 줄로 풀린 표(“구 분 / 머리… / 제1호 / 칸… / 제2호 …”)에서 열을 찾아 그 열의 숫자만 바꾼다
function raVqInTable(body, q){
  const lines=String(body).split('\n'), idx=lines.map((x,i)=>i).filter(i=>lines[i].trim());
  const T=i=>lines[i].trim();
  const h=idx.findIndex(i=>/^구\s*분$/.test(T(i))); if(h<0) return null;
  const isRow=x=>/^제\s*\d+\s*호(?:\s*[가-힣]\s*목)?$/.test(x);
  const r0=idx.findIndex((i,k)=>k>h&&isRow(T(i))); if(r0<0) return null;
  if(q.keyless) return null;                                      // 열 이름 없이 값만 적었으면 표의 열을 정할 수 없다
  const merge=ks=>{ const out=[]; ks.forEach(i=>{ const x=T(i), pv=out[out.length-1];
    const open=pv&&((pv.t.match(/[(（]/g)||[]).length>(pv.t.match(/[)）]/g)||[]).length);
    if(pv&&(/^[(（]/.test(x)||open)){ pv.t+=' '+x; pv.ix.push(i); } else out.push({t:x, ix:[i]}); }); return out; };
  const hdr=merge(idx.slice(h+1,r0).filter(i=>!/^[(（]?\s*단\s*위/.test(T(i))));
  const rows=[]; for(let k=r0;k<idx.length;k++){ const i=idx[k], x=T(i); if(/^비\s*고/.test(x)) break; if(isRow(x)) rows.push({label:x, ks:[]}); else if(rows.length) rows[rows.length-1].ks.push(i); }
  rows.forEach(r=>{ r.cells=merge(r.ks); });
  const k=rows.length?rows[0].cells.length:0; if(!k||rows.some(r=>r.cells.length!==k)) return null;
  const strip=x=>x.replace(/[(（][^)）]*[)）]/g,'').replace(/\s+/g,'');
  while(hdr.length>k){ const j=hdr.findIndex((x,m)=>m>0&&strip(x.t).length<=2&&!/^[(（]/.test(x.t)); if(j<1) break; hdr[j-1].t+=' '+hdr[j].t; hdr[j-1].ix.push(...hdr[j].ix); hdr.splice(j,1); }
  if(hdr.length!==k) return null;
  const nk=strip(q.key), cols=hdr.map((x,c)=>({c,t:strip(x.t)})).filter(x=>x.t&&(x.t===nk||(nk.length>=2&&(x.t.includes(nk)||nk.includes(x.t)))));
  if(cols.length!==1) return null;
  const c=cols[0].c; if(q.unit==='원'&&!/단\s*위\s*[:：]?\s*원/.test(body)&&!rows.some(r=>/원/.test(r.cells[c].t))) return null;
  let n=0; const olds=[], where=[];
  rows.forEach(r=>{ const cell=r.cells[c], li=cell.ix[0], m=T(li).match(/^(\d[\d,]*(?:\.\d+)?)\s*(원)?$/); if(!m) return;
    const old=raVqNum(m[1],m[2]||''); if(old===q.val||(q.old!=null&&old!==q.old)) return;      // 현행 값을 적었으면 그 값인 칸만
    lines[li]=lines[li].replace(m[1], raVqFmt(q.val,m[1],'')); n++; olds.push(m[1]); where.push(r.label); });
  return {body:lines.join('\n'), n, olds, where, col:hdr[c].t};
}
// 개정 작업(A)의 수정안·별표에 지시문의 수치를 넣는다 → {q, n, notes[]} (바꾼 곳이 없으면 n=0)
// ── 현행 값을 적은 수치 지시(“여비 2만원을 3만원으로”·“정산 14일에서 30일로”) — 바꿀 곳을 하나로 정할 수 있을 때만 바꾼다 ──
//  ① 범위: 요청문에 조를 적었으면 그 조(와 그 조의 별표), 아니면 내규 전체(에이전트가 유사 검색으로 고른 조에 매이지 않는다)
//  ② 후보: 현행 값과 같은 금액·일수. 조를 적지 않았으면 적은 말(“여비”)이 그 문장이나 조 제목에 있는 곳만. 표는 열 이름이 맞는 열 하나를 한 후보로
//  ③ 후보가 여럿이면 요청문의 다른 낱말(“국내”·“4시간 미만”)이 앞 구절·조 제목에 가장 많은 한 곳만. 가릴 수 없으면 바꾸지 않고 후보를 알린다
function raVqOcc(body, q){ const src=String(body||''), out=[]; let m; const re=new RegExp(q.lit||RA_VQ_AMT,'g');
  if(q.lit){ while((m=re.exec(src))) out.push({i:m.index, s:m[0]}); return out; }
  while((m=re.exec(src))){ if(raVqUnitOf(m[0])===q.unit&&raVqAmt(m[0])===q.old) out.push({i:m.index, s:m[0]}); } return out; }
function raVqSentence(body, i){ const s=String(body||''); let a=i; while(a>0&&!/[.\n。]/.test(s[a-1])) a--; let b=i; while(b<s.length&&!/[.\n。]/.test(s[b])) b++; return s.slice(a,b); }
// 값의 앞 구절과 뒤 구절(쉼표·마침표까지) — “이의신청을 받은 날부터 7일 이내에 결정”처럼 뜻을 정하는 말이 값 뒤에 오기도 한다
function raVqPre(body, i, len){ const src=String(body||''), pre=src.slice(Math.max(0,i-60),i), cut=Math.max(pre.lastIndexOf(','),pre.lastIndexOf('.'),pre.lastIndexOf('\n'),pre.lastIndexOf('，'));
  const post=src.slice(i+(len||0), i+(len||0)+24), pc=post.search(/[,.\n，]/); return (cut>=0?pre.slice(cut+1):pre)+' '+(pc>=0?post.slice(0,pc):post); }
// 그 말이 있는지 — 띄어쓰기를 무시하고, 네 글자 이상이면 사이에 네 글자까지 끼어도(“연차휴가” ↔ “연차유급휴가”) 인정
function raVqKeyNear(text, key){ const t=String(text||'').replace(/\s+/g,''), k=String(key||'').replace(/\s+/g,''); if(!k) return false; if(t.includes(k)) return true;
  if(k.length<4) return false; const e=x=>x.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'); return new RegExp(e(k.slice(0,2))+'[가-힣]{1,4}'+e(k.slice(2))).test(t); }
function raVqOldApply(A, text, q){
  A.vqLog=null; if(!_raArts) return {q, n:0, notes:[]};
  const named=raNamedArts(text), regT=String(_raArts.title||A.title||'').replace(/\s+/g,''), key=String(q.key||'').replace(/\s+/g,'');
  const keyless=q.keyless||(!!key&&regT.includes(key));            // 열쇠말이 내규명(“감사규정 60일을 …”)이면 무엇인지 적지 않은 것
  const need=!named.length&&!keyless, cands=[], all=[], hm=named.length===1?String(text).match(/조(?:\s*의\s*\d+)?\s*제?\s*(\d+)\s*항/):null, hang=hm?+hm[1]:0;   // “제8조제2항 …” — 그 항 안에서만
  raArr(_raArts.articles).forEach(a=>{ if(a.deleted||(named.length&&!named.includes(a.no))) return; const c=A.changes.find(x=>x.no===a.no); if(c&&c.type==='delete') return;
    const body=c?c.body:a.body;
    raVqOcc(body,q).forEach(h=>{ if(hang&&raHangAt(body,h.i)!==hang) return; all.push(raLbl(a.no)+(q.noQuo&&RA_VQ_QUO.test(body.slice(h.i+h.s.length))?'(출석 정족수)':'')); if(/\)$/.test(all[all.length-1])) return; if(need&&!raVqKeyNear(a.title,q.key)&&!raVqKeyNear(raVqSentence(body,h.i),q.key)) return;
      cands.push({isX:0, o:a, body, h, pre:raVqPre(body,h.i,h.s.length), title:a.title, lbl:raLbl(a.no), byTitle:need&&!raVqKeyNear(raVqSentence(body,h.i),q.key)}); }); });
  raArr(_raArts.appendix).forEach(x=>{ if(named.length&&!raAppxCites(x.head).some(n=>named.includes(n))) return; const c=raArr(A.appx).find(y=>y.id===x.id); if(c&&c.type==='delete') return;
    const body=c?c.body:x.body, t=!keyless&&!q.lit?raVqInTable(body,q):null;
    if(t&&t.n){ all.push(x.id); cands.push({isX:1, o:x, body, tab:t, pre:t.col, title:x.head, lbl:`${x.id} “${t.col}” 열`}); return; }
    raVqOcc(body,q).forEach(h=>{ all.push(x.id); if(need&&!raVqKeyNear(x.head,q.key)&&!raVqKeyNear(raVqSentence(body,h.i),q.key)) return;
      cands.push({isX:1, o:x, body, h, pre:raVqPre(body,h.i,h.s.length), title:x.head, lbl:x.id, byTitle:need&&!raVqKeyNear(raVqSentence(body,h.i),q.key)}); }); });
  const oj=raJosa(q.oldStr,['이','가']);
  if(!cands.length){
    const where=[...new Set(all)];
    A.valNote=where.length?`“${q.key}”${raJosa(q.key,['과','와'])} 현행 ${q.oldStr}${oj} 함께 있는 곳을 찾지 못해 바꾸지 않았습니다(현행 ${q.oldStr}${raJosa(q.oldStr,['은','는'])} ${raWhere(where)}에 있습니다). 조 번호를 적어 다시 요청하거나 직접 고치세요.`
      :`${named.length?named.map(raLbl).join(', ')+'에':'이 '+RA_ORG.reg_word+'에'} 현행 ${q.oldStr}${oj} 없어 바꾸지 않았습니다. 현행 값을 확인해 다시 요청하세요.`;
    return {q, n:0, notes:[], keyMiss:!!where.length}; }
  let pick=cands;
  // 무엇인지 적지 않고(“기간 2년을 …”) 조도 적지 않았으면 한 곳뿐이어도 요청문의 다른 말이 그 구절에 있어야 바꾼다
  if(cands.length>1||(keyless&&!named.length)){
    const ctx=raArr(q.ctx).map(w=>w.replace(/\s+/g,'')).filter(Boolean);
    const sc=cands.map(c=>{ const seg=(String(c.pre)+' '+String(c.title||'')).replace(/\s+/g,''); return ctx.filter(w=>seg.includes(w)).length; });
    const best=Math.max(...sc); pick=best>0?cands.filter((c,k)=>sc[k]===best):[];
    if(pick.length!==1&&cands.length===1){
      A.valNote=`현행 ${q.oldStr}${oj} ${cands[0].lbl}에 있지만 요청문의 말과 맞는지 알 수 없어 바꾸지 않았습니다. 조 번호나 항목 이름을 함께 적어 다시 요청하거나 직접 고치세요.`;
      return {q, n:0, notes:[], ambiguous:[`${cands[0].lbl} ${q.oldStr}`]}; }
    if(pick.length!==1){
      const lst=[...new Set(cands.map(c=>{ const h=c.isX||!c.h?0:raHangAt(c.body,c.h.i); return c.lbl+(h?`제${h}항`:''); }))], ex=String((cands.find(c=>c.h)||{}).pre||'').replace(/\s+/g,' ').trim().split(' ').slice(-2).join(' ');
      A.valNote=`현행 ${q.oldStr}${oj} ${cands.length}곳(${raWhere(lst)})에 있어 어느 것인지 정하지 않았습니다. 바꿀 곳의 앞뒤 말${ex?`(예: “${ex} ${q.oldStr}”)`:''}이나 조 번호를 함께 적어 다시 요청하거나 아래 칸에서 직접 고치세요.`;
      return {q, n:0, notes:[], ambiguous:lst.map(l=>`${l} ${q.oldStr}`)}; } }
  const c=pick[0], u=q.unit==='원'?'원':q.unit;
  let olds, neu, body, note, info;
  if(c.tab){ body=c.tab.body; olds=c.tab.olds.map(o=>o+u); neu=raVqFmt(q.val,c.tab.olds[0],'')+u;
    note=`${c.o.id} 표 “${c.tab.col}” 열 ${c.tab.where.join('·')} ${[...new Set(c.tab.olds)].join('·')} → ${raVqFmt(q.val,c.tab.olds[0],'')}`; info={col:c.tab.col,where:c.tab.where.join('·'),old:[...new Set(olds)].join('·'),neu}; }
  else { neu=q.lit?q.val:raVqFmtAmt(q.val,c.h.s); body=raPutAt(c.body,c.h.i,c.h.s.length,neu); olds=[q.lit?c.h.s:c.h.s.replace(/\s+/g,'')];
    note=`${c.lbl} ${olds[0]} → ${neu}`; info={col:'',where:'',old:olds[0],neu}; }
  let card;
  if(c.isX){ A.appx=raArr(A.appx); A.selx=A.selx||{}; card=A.appx.find(y=>y.id===c.o.id);
    if(!card){ card={type:'modify',id:c.o.id,head:c.o.head,body:c.o.body,why:''}; A.appx.push(card); A.selx[c.o.id]=true; }
    card.why=`지시문의 현행 ${q.oldStr} 반영 — 확인하세요`; }
  else { card=A.changes.find(y=>y.no===c.o.no);
    if(!card){ card={type:'modify',no:c.o.no,title:c.o.title,body:c.o.body,why:`현행 ${q.oldStr}${oj} 있는 곳`}; A.changes.push(card); A.sel[c.o.no]=true; A.changes.sort((x,y)=>raCmp(x.no,y.no)); } }
  card.body=body;
  A.vqLog=[Object.assign({id:c.isX?c.o.id:c.o.no,isX:!!c.isX,key:q.key},info)];
  A.valNote=`지시문대로 ${q.keyless?'':`“${q.key}” `}현행 ${q.oldStr}${raJosa(q.oldStr,['을','를'])} 바꿨습니다: ${note}${c.byTitle?`(조 제목 “${c.title}”에서 “${q.key}”${raJosa(q.key,['을','를'])} 찾아 고름)`:''}. 맞는지 확인하세요(다른 곳은 바꾸지 않았습니다${cands.length>1?` — 같은 값이 있는 다른 ${cands.length-1}곳은 요청문과 덜 맞아 그대로 둠`:''}).`;
  const vs=q.lit?q.val:!c.tab?neu:q.unit==='원'?q.val.toLocaleString('en-US')+'원':q.val+q.unit, lc=vs.charCodeAt(vs.length-1)-0xAC00, jong=lc>=0&&lc<11172?lc%28:0;
  if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose))
    A.purpose=`${q.keyless?(c.isX?c.o.id:c.lbl+(c.title?`(${c.title})`:''))+'의 ':q.key+' '}${q.oldStr}${raJosa(q.oldStr,['을','를'])} ${vs}${q.lit||/\d$/.test(vs)?raJosa(vs,['으로','로']):jong===0||jong===8?'로':'으로'} 조정하려는 것임.`;
  return {q, n:olds.length, notes:[note]};
}
// ── 별표의 표(“칸 | 칸”)에서 수치 고치기 — 열 제목·행 이름·칸 안의 앞말로 어느 칸인지 정한다. 정할 수 없으면 바꾸지 않고 후보를 알린다 ──
function raAppxKey(id){ const s=String(id||'').replace(/\s+/g,''), k=/^별지|서식/.test(s)?'별지':'별표'; return k+(s.match(/\d+/g)||[]).join('의'); }
// 지시문에 적은 별표(“별표 1의 식비”·“별표2의2”) → 현행 별표 id 목록
function raNamedAppx(t){ if(!_raArts) return []; const X=raArr(_raArts.appendix), out=[];
  String(t||'').replace(new RegExp('(별\\s*표|별\\s*지)\\s*(?:제\\s*)?(\\d+)(?:\\s*호)?'+RA_REQ_GA+'(?:\\s*서식)?','g'),(all,k,a,b)=>{
    const key=k.replace(/\s/g,'')+a+(b?'의'+b:''), x=X.find(y=>raAppxKey(y.id)===key); if(x&&!out.includes(x.id)) out.push(x.id); return all; });
  if(!out.length&&/별\s*표(?!\s*(?:제\s*)?\d)/.test(String(t||''))){ const T=X.filter(x=>/^별\s*표/.test(x.id)); if(T.length===1) out.push(T[0].id); }
  if(!out.length&&/별\s*표\s*(?:제\s*)?1(?![\d의])/.test(String(t||''))){ const T=X.filter(x=>/^별\s*표/.test(x.id)); if(T.length===1&&!/\d/.test(T[0].id)) out.push(T[0].id); }   // 번호 없이 ‘별표’ 하나뿐인 내규의 “별표 1”
  return out; }
// 별표를 짚은 지시는 단위 없이 숫자만 적기도 한다(“별표 8의 팀원 1,100을 1,300으로”)
function raXvBare(t){
  const s=String(t||'').replace(/별\s*[표지]\s*(?:제\s*)?\d+(?:\s*호)?(?:\s*의\s*\d+(?!\d*,))?(?:\s*서식)?/g,' '), N='(?<![\\d,.])(\\d[\\d,]*(?:\\.\\d+)?)', num=x=>parseFloat(x.replace(/,/g,''));
  const W='(?:([가-힣A-Za-z·]{2,14}?)(?:을|를|은|는|이|가|의)?\\s+)?', ok=(k,q)=>{ const key=k&&!RA_VQ_GENERIC.test(k)?k:''; return {...q, unit:'', key:key||q.oldStr||'', keyless:!key}; };
  let m=s.match(new RegExp(W+N+'\\s*(?:에서|을|를|→|->|⇒)\\s*'+N+'\\s*(?:으로|로|$)')); if(m&&num(m[2])!==num(m[3])) return ok(m[1],{old:num(m[2]), oldStr:m[2], val:num(m[3]), ctx:raVqCtxWords(s,m[2],m[3])});
  m=s.match(new RegExp(W+N+'\\s*(?:으로|로)(?![가-힣])')); if(m&&m[1]&&!RA_VQ_GENERIC.test(m[1])) return ok(m[1],{val:num(m[2]), ctx:raVqCtxWords(s,m[2],m[2])});
  return null;
}
// 별표 본문 → 표마다 칸 목록 [{t, line, i, r, c, cs, rs}] — 병합은 layout(서버가 원본 표에서 뽑은 것)으로, 없으면 칸 수가 모두 같은 표만
function raXGrids(x){
  const L=String(x.body||'').split('\n'), lay=raXLayout(x), out=[];
  const put=(rows,span)=>{ const occ=new Set(), cells=[];            // rows: 행마다 줄 번호 하나(“칸 | 칸”) 또는 칸마다의 줄 번호 목록
    for(let r=0;r<rows.length;r++){ let c=0; const flat=Array.isArray(rows[r]), cs=flat?rows[r].map(ls=>({parts:ls.map(n=>({line:n,i:L[n].length-L[n].trimStart().length,t:L[n].trim()}))})):raXCells(L[rows[r]]).map(k=>({parts:[{line:rows[r],i:k.i,t:k.t}]}));
      if(span&&cs.length!==span[r].length) return;
      cs.forEach((k,j)=>{ while(occ.has(r+','+c)) c++; const w=span?+span[r][j].cs||1:1, h=span?+span[r][j].rs||1:1;
        for(let a=0;a<h;a++) for(let b=0;b<w;b++) occ.add((r+a)+','+(c+b)); cells.push({t:k.parts.map(z=>z.t).join(' '),parts:k.parts,r,c,cs:w,rs:h}); c+=w; }); }
    out.push(cells); };
  if(lay&&!lay.some(s=>s.row)){                                    // 칸마다 한 줄로 풀린 본문 — 칸별 줄 수(n)로 되돌린다
    if(!raXTable(x)) return out; const ix=L.map((l,i)=>i).filter(i=>L[i].trim()); let p=0; const take=n=>ix.slice(p,p+=n);
    lay.forEach(s=>{ if(s.table) put(s.table.map(r=>r.map(c=>take(+c.n||0))),s.table); else take(+s.lines||0); }); return out; }
  if(lay){ const ix=L.map((l,i)=>i).filter(i=>L[i].trim()); let p=0;
    if(lay.reduce((n,s)=>n+(s.table?s.table.length:+s.lines||0),0)===ix.length){ lay.forEach(s=>{ const n=s.table?s.table.length:+s.lines||0; if(s.table) put(ix.slice(p,p+n),s.table); p+=n; }); return out; } }
  for(let i=0;i<L.length;i++){ if(!L[i].includes('|')) continue; const g=[]; while(i<L.length&&L[i].includes('|')) g.push(i++);
    if(g.length<2) continue; const N=g.map(k=>raXCells(L[k]).length), n=N[0];
    if(new Set(N).size===1){ put(g,null); continue; }
    // 위 칸과 합쳐진 앞 칸이 빠진 줄(“결혼 | 본인 | 5” 다음 줄이 “자녀 | 1”) — 제목 줄보다 모자란 만큼 앞 칸을 위 줄에서 이어받는다. 끝 칸이 수일 때만(가운데 칸이 빠진 표를 잘못 맞추지 않게)
    if(n<3||N.some(k=>k>n||k<2)||g.some((k,r)=>r&&N[r]<n&&!/^[\d,.~∼()（）\s]*\d[\d,.~∼()（）\s]*(?:원|만원|천원|%|일|개월|년|시간|명|회)?$/.test(raXCells(L[k])[N[r]-1].t))) continue;
    const cur=[], cells=[]; g.forEach((ln,r)=>{ const d=n-N[r]; for(let c=0;c<d;c++) if(cur[c]) cur[c].rs++;
      raXCells(L[ln]).forEach((k,j)=>{ const z={t:k.t,parts:[{line:ln,i:k.i,t:k.t}],r,c:d+j,cs:1,rs:1}; cur[d+j]=z; cells.push(z); }); }); out.push(cells); }
  return out;
}
const RA_XV_NUM=new RegExp(`(?<![\\d,.]|제\\s*)(\\d[\\d,]*(?:\\.\\d+)?)(\\s*(?:${RA_VQ_UNIT}))?(?![\\d.]*\\s*(?:조|항|호|목|급|등급|번)(?![가-힣]))`,'g');
function raXvCands(x, q, words){
  const sq=s=>String(s||'').replace(/\s+/g,''), out=[], tu=String(x.body||'').match(/단\s*위\s*[:：]?\s*((?:[억천백만]\s*)*원|%|퍼센트|일|시간|명|회)/), head=sq(x.head)+sq(String(x.body||'').split('\n').find(l=>l.trim()&&!l.includes('|')));
  raXGrids(x).forEach((G,gi)=>{
    const pure=c=>/^[\s\d,.~∼\-–()（）]*\d[\s\d,.~∼\-–()（）]*(?:원|만원|천원|%|일|개월|년|시간|명|회|점)?$/.test(c.t), first=Math.min(...G.filter(pure).map(c=>c.r), 99);
    const hr=Math.max(1,Math.min(first===99?1:first,3));             // 열 제목은 첫 숫자 칸보다 위(많아야 세 줄)
    G.forEach(c=>{ if(c.r<hr&&!(first===0)) return;
      const H=G.filter(h=>h.r<hr&&h.t&&h.c<c.c+c.cs&&h.c+h.cs>c.c), R=G.filter(h=>h!==c&&h.r>=hr&&h.t&&!pure(h)&&h.c<c.c&&h.r<c.r+c.rs&&h.r+h.rs>c.r&&(h.c+h.cs<=c.c)).sort((a,b)=>a.c-b.c);
      c.parts.forEach((pt,pi)=>{ let m; RA_XV_NUM.lastIndex=0; const bf=c.parts.slice(0,pi).map(z=>z.t).join(' ');
      while((m=RA_XV_NUM.exec(pt.t))){
        const raw=m[1].replace(/[,.]+$/,''), us=sq(m[2]), hu=(H.map(h=>h.t).join(' ').match(/[(（]\s*(%|일|원|천원|만원|명|시간|회)\s*[)）]/)||[])[1], hd=H.length?sq(H[H.length-1].t):'', un=us||hu||(tu?sq(tu[1]):'')||(/일수$/.test(hd)?'일':/횟수$/.test(hd)?'회':/인원수?$/.test(hd)?'명':''), base=raVqUnitOf('0'+un);
        const v=raVqNum(raw,un==='퍼센트'?'%':un), only=sq(c.t)===sq(raw+us)||(m.index===0&&pi===0&&/^[\d,.]+(?:일|원|%|명|회|시간|개월|년)?[(（][\d,.]+(?:일|원|%|명|회|시간|개월|년)?[)）]$/.test(sq(c.t)));   // “20(25)” — 괄호 앞의 값이 그 칸의 값
       
        if(q.old==null&&((sq(us)==='일'&&/\d\s*월\s*$/.test(pt.t.slice(0,m.index)))||(!only&&pt.t.length>120))) continue;   // 날짜(“9월 2일”)·표 안의 긴 설명글은 고칠 값이 아니다
        if(q.unit&&base!==q.unit&&!(!un&&q.unit==='원'&&/,/.test(raw))) continue;
        const val=q.unit?v:raVqNum(raw,'');
        if(q.old!=null?val!==q.old:val===q.val) continue;
        const pre=(bf?bf+' ':'')+pt.t.slice(0,m.index), P=sq(only?'':pre.replace(/^.*(?:,(?!\d)|[，(（:：])/,'')+pt.t.slice(m.index+m[0].length).replace(/(?:,(?!\d)|[，)）]).*$/,''));
        if(q.old==null&&!only&&!words.some(w=>P.includes(w))) continue;
        const hs=H.map(h=>sq(h.t)), rs=R.map(h=>sq(h.t)); let s=0, col=false, row=false;
        words.forEach(w=>{ const inH=hs.some(t=>t.includes(w)), inR=rs.some(t=>t.includes(w)), ex=hs.includes(w)||rs.includes(w)||P===w; if(inH) col=true; if(inR||P.includes(w)) row=true;
          if(inH||inR||P.includes(w)) s+=ex?1.5:1; else if(head.includes(w)) s+=.5; });
        out.push({x, line:pt.line, at:pt.i+m.index, raw, us:m[2]||'', val, scale:q.unit&&un?raVqNum('1',un==='퍼센트'?'%':un):1, s, col, row, g:gi, c:c.c,
          H:[...new Set(H.map(h=>h.t))].join(' '), rows:rs.join(' '),
          R:[...new Set(R.filter((h,k)=>!k||(k===1&&G.some(y=>y!==R[0]&&y.c===R[0].c&&y.r!==R[0].r&&sq(y.t)===sq(R[0].t)))||R[k-1].rs>1&&R.slice(0,k).every(y=>y.rs>1)).map(h=>h.t))].join(' '), P:only?'':pre.replace(/^.*(?:,(?!\d)|[，(（:：])/,'').trim(), k:c, u:un}); } }); }); });
  return out;
}
function raXvApply(A, text, ids){
  if(!_raArts) return null; const q=raVqReq(text)||(ids?raXvBare(text):null); if(!q||q.lit) return null;
  const sq=s=>String(s||'').replace(/\s+/g,''), named=raNamedArts(text), ti=sq(_raArts.title||A.title), kw=q.keyless?'':sq(q.key);
  const ctx=q.ctx||raVqCtxWords(raVqPlain(text),'',''), words=[...new Set([kw,...ctx.map(sq)])].filter(w=>w.length>=2&&!/^별[표지]/.test(w)&&!ti.includes(w)&&!/^[\d,.]+/.test(w));
  const cw=RA_VQ_COMMON.test(q.key)&&q.old==null?ctx.map(sq).filter(w=>w!==kw&&!/\d/.test(w)&&!RA_VQ_WHO.test(w)&&!RA_VQ_UP.test(w)&&!RA_VQ_DN.test(w)&&!ti.includes(w)).concat(/[가-힣]{2,}휴가$/.test(kw)&&!/^경조/.test(kw)?kw.replace(/(?:전후)?휴가$/,''):[]):[];   // “배우자 출산휴가” — 출산 행의 배우자 칸
  const X=raArr(_raArts.appendix).filter(x=>(ids?ids.includes(x.id):q.old==null&&/^별\s*지/.test(x.id)?false:!named.length||raAppxCites(x.head).some(n=>named.includes(n)))), bodyOf=x=>{ const c=raArr(A.appx).find(y=>y.id===x.id); return c?c.type==='delete'?null:c.body:x.body; };
  let C=[]; X.forEach(x=>{ const b=bodyOf(x); if(b!=null) C.push(...raXvCands({...x,body:b},q,words)); });
  if(q.old==null) C=C.filter(c=>c.col||c.row);
  if(cw.length) C=C.filter(c=>{ const s=sq([c.H,c.rows,c.P].join(' ')); return cw.every(w=>raVqWord(s,w)); });   // “결혼 휴가” — 결혼 행의 값만
  if(!C.length) return {q, n:0, notes:[]};
  const best=Math.max(...C.map(c=>c.s)); let pick=C.filter(c=>c.s===best);
  if(!(best>=1||(ids&&C.length===1))) pick=[];
  const lbl=c=>`${c.x.id} ${[c.R,c.H].filter(Boolean).map(s=>`“${s.length>24?s.slice(0,24)+'…':s}”`).join('·')}${c.P?` ${c.P}`:''} ${c.raw}${c.us.trim()}`;
  const one=pick.length===1||(pick.length>1&&pick.every(c=>c.col&&c.x===pick[0].x&&c.g===pick[0].g&&c.c===pick[0].c&&c.val===pick[0].val)&&new Set(pick.map(c=>c.k)).size===pick.length);   // 열 이름을 적었으면 그 열의 같은 값은 함께
  const card=x=>{ A.appx=raArr(A.appx); A.selx=A.selx||{}; let c=A.appx.find(y=>y.id===x.id); if(!c){ c={type:'modify',id:x.id,head:x.head,body:x.body,why:''}; A.appx.push(c); } A.selx[x.id]=true; return c; };
  if(!one){ const L=pick.length?pick:C; [...new Set(L.map(c=>c.x.id))].slice(0,3).forEach(id=>{ const c=card(_raArts.appendix.find(y=>y.id===id)); if(!c.why) c.why='바꿀 칸을 고르세요'; });
    A.valNote=`${q.old!=null?`현행 ${q.oldStr}${raJosa(q.oldStr,['이','가'])}`:`“${q.key}” 값이`} 표의 ${L.length}칸(${raWhere(L.slice(0,4).map(lbl))}${L.length>4?' 외':''})에 있어 어느 것인지 정하지 않았습니다. 행 이름과 열 이름을 함께 적어 다시 요청하거나 아래 칸에서 직접 고치세요.`;
    return {q, n:0, notes:[], ambiguous:L.map(lbl)}; }
  const x=pick[0].x, c=card(_raArts.appendix.find(y=>y.id===x.id)), L=String(c.body).split('\n'), neu=p=>raVqFmt(q.val/p.scale,p.raw,''),
    vs=pick[0].scale>1?neu(pick[0])+pick[0].u:q.unit==='원'?q.val.toLocaleString('en-US')+'원':q.unit?q.val+q.unit:q.val.toLocaleString('en-US');
  [...pick].sort((a,b)=>b.line-a.line||b.at-a.at).forEach(p=>{ L[p.line]=L[p.line].slice(0,p.at)+neu(p)+L[p.line].slice(p.at+p.raw.length); });
  c.body=L.join('\n'); c.why='지시문의 값 반영 — 확인하세요';
  const p=pick[0], where=[...new Set(pick.map(k=>[k.R,k.P].filter(Boolean).join(' ')))].filter(Boolean).join('·'), note=`${x.id} 표 ${where?`“${where}” 행 `:''}${p.H?`“${p.H}” 열 `:''}${p.raw}${p.us.trim()} → ${neu(p)}${p.us.trim()}`;
  A.vqLog=[{id:x.id,isX:true,key:q.keyless?(p.H||p.R):q.key,col:p.H,where,old:p.raw+(p.us.trim()||(q.unit&&p.scale===1?q.unit:'')),neu:q.unit==='원'&&p.scale===1?vs:neu(p)+(p.us.trim()||(q.unit&&p.scale===1?q.unit:''))}];
  A.valNote=`지시문대로 바꿨습니다: ${note}. 맞는지 확인하세요(다른 칸은 바꾸지 않았습니다${pick.length>1?` — 같은 열의 같은 값 ${pick.length}칸을 함께 바꿈`:''}).`;
  if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose)){       // “결혼 본인 휴가 기간을 5일에서 7일로 …” — 표의 글머리표와 벌려 쓴 제목(“기 간”)은 문장에 맞게 다듬는다
    const cl=raTidyLabel;
    const hh=cl(p.H.replace(/\s*[(（][^)）]*[)）]/g,'')), wh=cl(where.replace(/\s*[(（][^)）]*[)）]/g,'')), k=q.keyless||!q.key||sq(wh+hh).includes(sq(q.key).replace(/휴가$/,''))&&!/^휴가$/.test(q.key)?'':q.key;
    const w=(q.keyless||(hh&&!sq(p.H).includes(sq(q.key)))?[wh.length<=40?wh:'',k,hh].filter(Boolean).join(' '):q.key)||x.id, u0=p.us.trim()||(q.unit&&p.scale===1?q.unit:''), od=q.old!=null?q.oldStr:pick.every(z=>z.raw===p.raw)&&u0?p.raw+u0:'';
    A.purpose=`${w}${raJosa(w,['을','를'])} ${od?`${od}에서 `:''}${vs}${raRo(vs)} 조정하려는 것임.`; }
  return {q, n:pick.length, notes:[note]};
}
// “별표 2 삭제”·“별지 제3호 서식을 삭제”
function raDelAppx(A, t, ids){
  if(!ids.length||!/(?:별\s*[표지])[^.\n]{0,24}?\d*(?:\s*호)?(?:\s*서식)?\s*(?:을|를|은|는)?\s*(?:모두|전부|전체를?)?\s*삭제(?!\s*(?:하지|되지|하면|되면|된))/.test(t)) return null;
  const rest=String(t).replace(new RegExp('별\\s*[표지]\\s*(?:제\\s*)?\\d+(?:\\s*호)?(?:\\s*의\\s*\\d+)?(?:\\s*서식)?'+(ids.length===1?'|별\\s*표(?!\\s*(?:제\\s*)?\\d)':''),'g'),'\u0001'), m=rest.match(/\u0001((?:(?!\u0001)[\s\S])*?)삭제/g); if(!m) return null;
  if(!/^\u0001\s*(?:[(（][^)）]*[)）])?\s*(?:을|를|은|는|도)?\s*(?:모두|전부|전체를?)?\s*삭제$/.test(m[m.length-1])) return null;   // “별표 2에서 ‘임원’ 행을 삭제”는 별표를 통째로 지우는 말이 아니다
  A.appx=raArr(A.appx); A.selx=A.selx||{};
  ids.forEach(id=>{ const o=raArr(_raArts.appendix).find(y=>y.id===id); let c=A.appx.find(y=>y.id===id); if(!c){ c={type:'modify',id,head:o.head,body:o.body,why:''}; A.appx.push(c); } c.type='delete'; c.why='지시문대로 삭제'; A.selx[id]=true; });
  const all=ids.join(', '), ul=raEul(ids[ids.length-1]);
  A.valNote=`지시문대로 ${all}${ul} 삭제로 담았습니다. 이 별표를 인용하는 조문(“${ids[0]}${raJosa(ids[0],['과','와'])} 같다” 등)이 있으면 함께 고치세요.`;
  if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose)) A.purpose=`${all}${ul} 삭제하려는 것임.`;
  return {n:ids.length, xdel:true, notes:[`${all} 삭제`]};
}
// ── 현행 값을 적지 않은 수치 지시(“병가 일수를 90일로 늘려줘”) — 조문에서 고칠 값을 고른다 ──
const RA_VQ_UP=/늘려|늘리|확대|연장|상향|올려|올리|인상|높여|높이/, RA_VQ_DN=/줄여|줄이|축소|단축|하향|내려|내리|인하|낮춰|낮추/;
// 그 낱말에 붙은 값들. 셈하는 값(“누계 8시간은 병가 1일로 계산한다”)은 고칠 값이 아니다. lim: 한도를 정한 값(“연 60일의 범위 안에서 병가를”)
// “월 40시간으로” — 지시가 주기(월·주·연·1일)를 적었으면 같은 주기의 값만. 횟수·시간은 주기가 적힌 값이라야 하고(“종료 후 1시간까지”가 아니다), 일수·금액은 다른 주기라고 적힌 값만 뺀다
const RA_VQ_PER=[['월',/(?:매월|월간|(?<![가-힣\d])월|1개?월|한\s*달|매달)/],['주',/(?:매주|주간|(?<![가-힣])주|1주일?|일주일)/],['연',/(?:매년|연간|(?<![가-힣])연|1년|(?<![가-힣\d])년)/],['일',/(?:1일|하루|일일|매일)/]];
const RA_VQ_PERQ='(매월|월간?|한\\s*달|매달|1개?월|매주|주간?|1주일?|일주일|매년|연간?|1년|1일|하루|매일)(?:에|당)?\\s*(?:최대\\s*|총\\s*)?';
function raVqPerOf(w){ const p=RA_VQ_PER.find(x=>new RegExp('^'+x[1].source+'$').test(String(w||'').trim())); return p?p[0]:''; }
function raVqPerOk(s, i, q){ if(!q.per) return true;
  const near=String(s).slice(0,i).match(new RegExp('(?<![가-힣\\d])'+RA_VQ_PERQ+'$')), p=near?raVqPerOf(near[1]):''; if(p) return p===q.per; if(!/^(?:시간|회)$/.test(q.unit)) return true;
  const pre=String(s).slice(0,i).split(/[\n.。]/).pop(); return RA_VQ_PER.find(x=>x[0]===q.per)[1].test(pre)&&!RA_VQ_PER.some(x=>x[0]!==q.per&&x[1].test(pre.slice(-14))); }
function raVqSpots(body, q){
  const s=String(body||''), K=(q.unit==='원'&&q.key.length===2?'(?<![가-힣])':'')+(q.key==='위원'&&!q.wq?'(?<!(?:외부|내부|민간|출석|참석|당연직|위촉직?|근로자|사용자|상임|비상임|전문)\\s*)':'')+raVqKeyRe(q.key)+(/^위원$/.test(q.key)?'(?!\\s*[장회])':''), U=q.unit==='원'?'(?:만\\s*원|천\\s*원|원)':q.unit==='%'?'(?:%|퍼센트)':q.unit==='명'?'(?:명|인)':q.unit, N=`(?<![\\d,.])\\d[\\d,]*(?:\\.\\d+)?\\s*${U}`, out=[];
  const sames=[]; const put=(i,x)=>{ if(!raVqPerOk(s,i,q)||out.some(o=>o.i===i)||/[=＝×]\s*$/.test(s.slice(0,i))) return; const post=s.slice(i+x.length), pr=s.slice(0,i);   // “(1식=8,330원)”은 셈식
    if(q.unit==='명'&&(/(?:중에서|가운데|중)\s*(?:호선(?:하여|한다)?\s*)?$/.test(pr)||(!/장$|간사/.test(q.key)&&/(?:위원장|의장|간사|단장|서기)\s*(?:은|는|을|를)?\s*(?:각\s*)?$/.test(pr)))) return;   // “위원장 1명을 포함하여 7명 이내의 위원” — 1명은 위원장 수다
    if(/^\s*(?:에|당|마다)\s*(?:최대\s*|총\s*)?(?:\d|한\s*(?:번|차례)|1인|회)/.test(post)||/(?:최초|첫|최근|직전|과거)\s*$/.test(pr)) return;   // “1년에 1회”·“최초 1년 중” — 세는 주기이지 바꿀 값이 아니다
    if(q.unit==='일'&&(/\d\s*월\s*$/.test(pr)||(/휴가$/.test(q.key)&&/(?:날|일)\s*(?:로?부터)\s*$/.test(pr)))) return;   // “1월 31일”은 날짜, “결혼한 날부터 30일 이내”는 쓰는 기간이지 휴가 일수가 아니다
    if(/^\s*(?:은|는|을|를)?\s*\d+\s*(?:시간|분|일)/.test(post)||/^\s*(?:으로|로)\s*(?:계산|환산|본다|보아|보며|간주|산정|친다)/.test(post)||(q.noQuo&&RA_VQ_QUO.test(post))||(!q.thr&&!/^(?:공고|보존|보관)$/.test(q.key)&&/^\s*(?:[(（][^)）]*[)）])?\s*(?:을|를)?\s*(?:이상|초과|미만|넘)/.test(post))) return;   // “30일 이상 계속되는 경우”·“6일을 초과하면”은 조건이다
    const v=raVqAmt(x); if(v===q.val){ q.same=x.replace(/\s+/g,''); sames.push(i); } if(!isFinite(v)||v===q.val||(q.dir>0&&v>q.val)||(q.dir<0&&v<q.val)) return;
    out.push({i, s:x, v, lim:/^\s*(?:의\s*)?(?:범위|한도|이내)/.test(post)}); };
  let m; const a=new RegExp(`${K}[^\\n.。]{0,30}?(${N})`,'g'); while((m=a.exec(s))) put(m.index+m[0].length-m[1].length, m[1]);
  const b=new RegExp(`(${N})\\s*(?:의\\s*)?(?:범위|한도|이내)[^\\n.。,]{0,14}?${K}`,'g'); while((m=b.exec(s))){ if(q.unit==='명'&&/에서|[가-힣]{2,}(?:이|가|은|는)\s/.test(m[0].slice(m[1].length))) continue; put(m.index, m[1]); }   // “5인 이내에서 보조자가 배석하여 평가위원의 …”은 보조자 수다
  if(/^(?:통지|통보|제출|신고|신청|보고|청구|요구|공고|보존|보관|정산)$/.test(q.key)){ const d=new RegExp(`(${N})\\s*(?:[(（][^)）\\n]{0,20}[)）])?\\s*(?:이내|이전|이상|전|까지|간|동안)(?:까지)?(?:에)?[^\\n.。]{0,40}?${K}`,'g'); while((m=d.exec(s))) put(m.index, m[1]); }   // “회의 개최 7일 전까지 일시·장소를 정하여 … 통지하여야 한다”
  if(!out.length){ const c=new RegExp(`(${N})(?:\\s*간)?(?:\\s*의)?\\s*(?:[가-힣]{1,4}\\s+)?${K}`,'g'); while((m=c.exec(s))) put(m.index, m[1]); }
  // “정년은 60세로 한다. 다만, … 65세로 한다” — 본문이 이미 그 값이면 단서의 다른 값은 예외이지 바꿀 값이 아니다
  if(sames.length&&!/다만|단서|예외/.test(q.said||'')&&out.length&&out.every(o=>{ const b=s.slice(Math.min(...sames),o.i); return o.i>Math.min(...sames)&&!/[\n②-⑳]/.test(b)&&/(?:다만|단)\s*[,，]/.test(b); })) return [];
  return out.sort((x,y)=>x.i-y.i); }
// 조 제목이 그 말일 때(“징계 시효” ↔ 제51조(징계사유의 시효)) — 첫 항의 본문(괄호·단서 밖)에 같은 단위의 값이 하나뿐이면 그 값
// “광역시 숙박비를 9만원으로” — 표의 한 칸에 지역마다 값을 적은 꼴(“실비(상한액: 특별시 100,000, 광역시 80,000, 그 외 지역 70,000)”)
const RA_VQ_PLACE=[[/서울|(?<![가-힣])특별시/,'(?:서울(?:특별시)?|(?<![가-힣])특별시)','서울'],[/광역시/,'광역시','광역시'],[/제주/,'제주(?:특별자치도|도)?','제주'],[/(?:그\s*[외밖]|기타|나머지)(?:의|에)?\s*지역/,'(?:그\\s*[외밖]|기타|나머지)(?:의|에)?\\s*지역','그 밖의 지역']];
function raVqPlace(text){ const L=RA_VQ_PLACE.filter(p=>p[0].test(String(text))); return L.length===1?L[0][1]:''; }
function raVqPlaceSpots(body, q, P){
  const s=String(body||''), out=[]; if(!new RegExp(raVqKeyRe(q.key)).test(s)) return out;
  const re=new RegExp(`${P}[^\\d|]{0,18}?(\\d{1,3}(?:,\\d{3})+)(?:\\s*원)?`,'g'); let m;
  while((m=re.exec(s))){ const x=m[1], i=m.index+m[0].indexOf(x), v=raVqAmt(x+'원'); if(v===q.val||(q.dir>0&&v>q.val)||(q.dir<0&&v<q.val)) continue; out.push({i,s:x,v}); }
  return out; }
function raVqSwap(body, L, val){ let b=String(body||''); [...L].reverse().forEach(o=>{ b=b.slice(0,o.i)+raVqFmtAmt(val,o.s)+b.slice(o.i+o.s.length); }); return {n:L.length, body:b, olds:L.map(o=>o.s.replace(/\s+/g,''))}; }
function raVqByTitle(c, q){
  const T=String(c.title||'').replace(/\s+/g,''); const kw=raArr(q.fullW).length?q.fullW:[q.key]; if(!kw.every(w=>raVqKeyNear(T,w))&&!(q.unit==='세'&&T.startsWith(q.key))) return [];   // “정년” ↔ 제40조(정년퇴직)
  const s=String(c.body||''), h0=s.match(/^\s*제\s*\d+\s*조(?:\s*의\s*\d+)?\s*[(（][^)）]*[)）]/), st=h0?h0[0].length:0;
  let en=s.search(/②/); if(en<0) en=s.length; const d=s.slice(st,en).search(/(?:다만|단)\s*[,，]/); if(d>=0) en=Math.min(en,st+d);
  const out=[]; let m; const re=new RegExp(RA_VQ_AMT,'g'); re.lastIndex=st;
  while((m=re.exec(s))&&m.index<en){ const pre=s.slice(st,m.index), dep=(pre.match(/[(（<＜]/g)||[]).length-(pre.match(/[)）>＞]/g)||[]).length; if(dep>0||raVqUnitOf(m[0])!==q.unit||/\d\s*월\s*$/.test(pre)||!raVqPerOk(s,m.index,q)) continue; out.push({i:m.index,s:m[0],v:raVqAmt(m[0])}); }
  if(new Set(out.map(o=>o.v)).size!==1) return []; const v=out[0].v; if(v===q.val) q.same=out[0].s.replace(/\s+/g,''); return v===q.val||(q.dir>0&&v>q.val)||(q.dir<0&&v<q.val)?[]:out; }
// 지시문이 조 제목을 통째로 말했으면 그 조 — “연봉 감액 기준을 2일로”를 끝말(“감액”)만으로 찾아 다른 조를 고치지 않게
function raSaidTitle(t, one){
  if(!_raArts) return ''; const sq=s=>String(s||'').replace(/[\s·ㆍ․‧･]/g,''); let q=sq(t); [_raArts.title,raPlainTitle(_raArts.title)].forEach(x=>{ if(x) q=q.split(sq(x)).join('|'); });
  const L=raArr(_raArts.articles).filter(a=>!a.deleted&&(one||/\s/.test(String(a.title||'').trim()))&&sq(a.title).length>=4&&q.includes(sq(a.title))).sort((a,b)=>sq(b.title).length-sq(a.title).length);
  return L.length&&L.filter(a=>sq(a.title)===sq(L[0].title)).length===1?L[0].no:''; }
// 말한 조에 그 단위의 값이 딱 한 곳이면 그 값을 고친다(날짜·정족수·개정 표기 속 숫자는 값이 아니다)
function raSaidOne(A, no, q){
  const o=raOld(no), s=String(o&&o.body||''), re=new RegExp(RA_VQ_AMT,'g'), L=[]; let m;
  while((m=re.exec(s))){ if(raVqUnitOf(m[0])!==q.unit||!raVqPerOk(s,m.index,q)) continue; const pre=s.slice(0,m.index), dep=(pre.match(/[<＜]/g)||[]).length-(pre.match(/[>＞]/g)||[]).length;
    if(dep>0||/(?:\d\s*월|\d\s*\.)\s*$/.test(pre)||(q.unit==='명'&&(RA_VQ_QUO.test(s.slice(m.index+m[0].length))||(/위원$/.test(q.key)&&!/외부|내부|민간/.test(q.key)&&/(?:위원장|의장|간사|(?:외부|내부|민간|당연직|위촉직?)\s*위원)\s*(?:은|는|을|를)?\s*(?:각\s*)?$/.test(pre))))) continue; L.push({i:m.index,s:m[0],v:raVqAmt(m[0])}); }
  if(L.length===1&&L[0].v===q.val){ A.valNote=`${raLbl(no)}(${o.title})의 값은 이미 ${L[0].s.replace(/\s+/g,'')}입니다.`; return {n:0, notes:[], delMiss:A.valNote, same:true}; }
  if(L.length!==1||!(L[0].v>0)||q.val/L[0].v>10||L[0].v/q.val>10) return null;
  const c=A.changes.find(x=>x.no===no)||(A.sel[no]=true,A.changes.push({type:'modify',no,title:o.title,body:o.body,why:''}),A.changes[A.changes.length-1]); if(c.type==='delete'||c.body!==o.body) return null;
  const neu=raVqFmtAmt(q.val,L[0].s), old=L[0].s.replace(/\s+/g,''); c.body=s.slice(0,L[0].i)+neu+s.slice(L[0].i+L[0].s.length);
  A.changes.sort((x,y)=>raCmp(x.no,y.no)); A.vqLog=[{id:no,isX:false,key:o.title,col:'',where:'',old,neu}];
  A.valNote=`${raLbl(no)}(${o.title})에 하나뿐인 ${old}${raJosa(old,['을','를'])} ${neu}${raJosa(neu,['으로','로'])} 바꿨습니다. 맞는지 확인하세요(다른 곳은 바꾸지 않았습니다).`;
  if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose)) A.purpose=`${o.title}에 관한 기준 ${old}${raJosa(old,['을','를'])} ${neu}${raJosa(neu,['으로','로'])} 조정하려는 것임.`;
  return {q, n:1, notes:[`${raLbl(no)} ${old} → ${neu}`]}; }
// “결혼 휴가를 7일로” — 휴가·신고처럼 여러 제도에 두루 쓰는 말은, 앞에 적은 말(결혼)이 그 값 둘레(문장·항의 첫 줄·조 제목)에 있을 때만 그 값이다.
// 없으면 다른 제도의 값(포상휴가 10일)일 수 있으므로 바꾸지 않는다
const RA_VQ_COMMON=/^(?:휴가|출산휴가|출산전후휴가|경조사?휴가|휴직|신고|신청|제출|보고|통보|통지|승인|허가|지급|수당|위원|임기|처리|보존|계약|교육|근무|수수료|출장|심의|회의|공고|보관|정산|청구)$/, RA_VQ_WHO=/^(?:직원|임직원|임원|우리|기관|회사|때|경우|관련|대상|최대|최소|이제|앞으로|모든|전체|내규)$/;
function raVqWord(s, w){ return w==='부모'?/(?<!조)부모/.test(s):s.includes(w); }   // “조부모”는 부모가 아니다
// “본인이 결혼하는 경우: 5일” — 휴가 일수를 경우마다 호로 적은 조. 말한 낱말이 모두 든 호의 첫 값(괄호 밖)
function raVqCases(live, q, W){
  const ws=[...new Set(W.concat(q.key.replace(/(?:전후)?휴가$/,'').replace(/^경조사?$/,'')))].filter(w=>w.length>=2), out=[]; if(!/휴가$/.test(q.key)||!ws.length) return out; const sq=s=>String(s||'').replace(/\s+/g,'');
  live.forEach(c=>{ const s=String(c.body||''); if(!/휴가/.test(String(c.title||'')+s)) return; const L=[]; let at=0;
    s.split('\n').forEach(ln=>{ const i0=at; at+=ln.length+1; const m=ln.match(/^\s*(?:\d{1,2}|[가-하])\s*\.(?!\d)([^:：\n]{2,60})[:：]\s*/); if(!m||!ws.every(w=>raVqWord(sq(m[1]),w))) return;
      const v=ln.slice(m[0].length).match(new RegExp('^[^(（\\d]{0,12}?('+RA_VQ_AMT+')')); if(!v) return; const x=v[1], n=raVqAmt(x), u=raVqUnitOf(x)===q.unit; if(!u&&!/일|주|개월|월/.test(raVqUnitOf(x))) return; if(u&&(n===q.val||(q.dir>0&&n>q.val)||(q.dir<0&&n<q.val))) return;                                   // 단위가 달라도(“본인의 결혼: 1주일”) 후보로 세어, 남은 자녀 결혼 1일을 그 값으로 잘못 고르지 않게
      L.push({u, i:i0+m[0].length+v[0].length-x.length, s:x, v:n, lbl:`${raLbl(c.no)} “${m[1].trim()}” ${x}`}); });
    if(L.length) out.push({c,L}); });
  return out; }
function raVqNarrow(sp, q, tx){
  if(!RA_VQ_COMMON.test(q.key)) return sp; const sq=s=>String(s||'').replace(/[\s·ㆍ․‧･]+/g,''), ti=sq(_raArts&&_raArts.title);
  const W=[...new Set(raVqCtxWords(raVqPlain(tx),'','').map(sq))].filter(w=>w!==q.key&&!/\d/.test(w)&&!RA_VQ_WHO.test(w)&&!RA_VQ_UP.test(w)&&!RA_VQ_DN.test(w)&&!ti.includes(w)); if(!W.length) return sp; q.ctxW=W;
  const cs=raVqCases(sp.map(x=>x.c),q,W), all=cs.flatMap(x=>x.L); if(all.length===1&&all[0].u) return sp.map(x=>cs.find(y=>y.c===x.c)||{c:x.c,L:[]});
  if(all.length){ q.cases=all.map(o=>o.lbl); return sp.map(x=>({c:x.c,L:[]})); }
  if(!sp.some(x=>x.L.length)) return sp;
  const lv1=/휴가$/.test(q.key), has=s=>W[lv1?'every':'some'](w=>raVqWord(sq(s),w)), full=sp.filter(x=>[...W,q.key].every(w=>sq(x.c.title).includes(w)));   // 말한 낱말이 모두 제목에 든 조가 있으면 그 조의 값만
  const out=(full.length?sp.filter(x=>full.includes(x)):sp).map(x=>{ const lv=x.L.map(o=>{ const s=String(x.c.body||''), pre=s.slice(0,o.i), k=Math.max(...[...pre].map((ch,i)=>/[①-⑳]/.test(ch)?i:-1),0);
      return has(raVqSentence(s,o.i))?2:has(s.slice(k).split('\n')[0])||has(x.c.title)?1:0; }); return {c:x.c, L:x.L, lv}; });
  const top=Math.max(0,...out.flatMap(x=>x.lv)); if(!top){ q.unsure=W;
    q.unsureAt=sp.filter(x=>x.L.length).map(x=>`${raLbl(x.c.no)} ${[...new Set(x.L.map(o=>o.s.replace(/\s+/g,'')))].join('·')}`); return sp.map(x=>({c:x.c,L:[]})); }
  return sp.map(x=>{ const y=out.find(z=>z.c===x.c); return {c:x.c, L:y?y.L.filter((o,i)=>y.lv[i]===top):[]}; }); }
function raVqApply(A, text, only){
  const q=raVqReq(text); if(!q) return null;
  q.noQuo=q.unit==='명'&&!/출석|참석|찬성|정족수|의결|개의/.test(String(text));
  if(q.old!=null) return raVqOldApply(A, text, q);
  const tx=String(text); q.said=tx; q.dir=RA_VQ_UP.test(tx)&&!RA_VQ_DN.test(tx)?1:RA_VQ_DN.test(tx)&&!RA_VQ_UP.test(tx)?-1:0;
  q.thr=/이상|초과|미만|넘/.test(tx); q.wq=/(?:외부|내부|민간|출석|참석|당연직|위촉직?|근로자|사용자|상임|전문)\s*위원/.test(tx);   // “외부위원 1인”은 위원 수가 아니다 — 지시문이 그렇게 말했을 때만 본다
  const fm=tx.match(new RegExp(`([가-힣]{2,10})\\s+${raVqKeyRe(q.key)}`)); q.full=fm&&!RA_VQ_WHO.test(fm[1])&&!/(?:규정|규칙|지침|세칙|요령|의)$/.test(fm[1])?fm[1]+q.key:q.key; q.fullW=q.full!==q.key?[fm[1],q.key]:/^[가-힣]{2,}시효$/.test(q.key)?[q.key.slice(0,-2),'시효']:[q.key];
  const plan=[];                                                  // [대상, 새 본문, 바꿀 현행 값들, 설명, 별표 여부, 보고서용 기록]
  A.vqLog=null;
  const neuOf=o=>raVqFmt(q.val,o.replace(/[^\d,.]/g,''),o.replace(/[\d,.\s]/g,''));
  const live=A.changes.filter(c=>c.type!=='delete'&&(!only||c.no===only)); let sp=live.map(c=>({c, L:raVqSpots(c.body,q)}));
  if(!only&&!raNamedArts(tx).length) sp=raVqNarrow(sp,q,tx);
  if(q.cases){ A.valNote=`“${q.ctxW.join(' ')}”에 맞는 값이 ${q.cases.length}곳(${q.cases.slice(0,4).join(' / ')})이라 어느 것인지 정하지 않았습니다. 누구의 경우인지 함께 적어 다시 요청하거나(예: “본인 결혼 휴가를 7일로”) 아래 칸에서 직접 고치세요.`; return {q, n:0, notes:[], ambiguous:q.cases}; }
  if(sp.some(x=>x.L.some(o=>o.lim))&&new Set(sp.flatMap(x=>x.L.map(o=>o.v))).size>1) sp=sp.map(x=>({c:x.c, L:x.L.filter(o=>o.lim)}));   // 값이 여럿이면 한도를 정한 값만
  if(!sp.some(x=>x.L.length)&&!q.unsure&&!q.ctxW) sp=live.map(c=>({c, L:raVqByTitle(c,q)}));
  sp.forEach(({c,L})=>{ const r=raVqSwap(c.body,L,q.val); if(r.n){ const neu=neuOf(r.olds[0]); plan.push([c,r.body,r.olds,`${raLbl(c.no)} ${r.olds.join('·')} → ${neu}`,0,{col:'',where:'',old:[...new Set(r.olds)].join('·'),neu}]); } });
  const place=q.unit==='원'?raVqPlace(tx):'', many=[];
  raArr(A.appx).forEach(x=>{ if(x.type==='delete'||q.ctxW||/^별\s*지/.test(x.id)||(only&&!raAppxCites(x.head).includes(only))) return; const t=place?null:raVqInTable(x.body,q);
    if(place){ const L=raVqPlaceSpots(x.body,q,place); if(!L.length) return; const olds=L.map(o=>o.s), neu=q.val.toLocaleString('en-US'); let b=String(x.body); [...L].reverse().forEach(o=>{ b=b.slice(0,o.i)+neu+b.slice(o.i+o.s.length); });
      plan.push([x,b,olds.map(o=>o+'원'),`${x.id} ${olds.join('·')} → ${neu}`,1,{col:'',where:'',old:[...new Set(olds)].join('·')+'원',neu:neu+'원'}]); return; }
    if(!(t&&t.n)&&q.unit==='원'){                                    // 지역마다(특별시 100,000·광역시 80,000), 한 칸에 경우마다(배우자 4만원·첫째 5만원) 값이 다른 표 — 어느 것인지 묻는다
      const rg=RA_VQ_PLACE.map(p=>[p[2],raVqPlaceSpots(x.body,{key:q.key,val:-1,dir:0},p[1])]).filter(z=>z[1].length);
      if(/숙박/.test(q.key)&&rg.length>1){ many.push(...rg.map(z=>`${x.id} ${z[0]} ${z[1][0].s}원`)); return; }
      const sp1=raVqSpots(x.body,q), b=String(x.body), vs=new Set(sp1.length===1?(b.slice(Math.max(b.lastIndexOf('|',sp1[0].i),b.lastIndexOf('\n',sp1[0].i))+1).split(/[|\n]/)[0].match(new RegExp(RA_VQ_AMT,'g'))||[]).filter(v=>raVqUnitOf(v)==='원').map(raVqAmt):[]);
      if(vs.size>1){ many.push(...[...vs].map(v=>`${x.id} “${q.key}” 칸 ${v.toLocaleString('en-US')}원`)); return; } }
    const r=t&&t.n?t:raVqSwap(x.body,raVqSpots(x.body,q),q.val);
    if(r.n){ const tb=t&&t.n, u=q.unit==='원'?'원':q.unit, neu=tb?raVqFmt(q.val,t.olds[0],'')+u:neuOf(r.olds[0]);
      plan.push([x,r.body,tb?t.olds.map(o=>o+u):r.olds,tb?`${x.id} 표 “${t.col}” 열 ${t.where.join('·')} ${[...new Set(t.olds)].join('·')} → ${raVqFmt(q.val,t.olds[0],'')}`:`${x.id} ${r.olds.join('·')} → ${neu}`,1,
        tb?{col:t.col,where:t.where.join('·'),old:[...new Set(t.olds)].map(o=>o+u).join('·'),neu}:{col:'',where:'',old:[...new Set(r.olds)].join('·'),neu}]); } });
  // “서울 숙박비”인데 서울이 나오지 않는 별표(친지 집 숙박 기준)의 값, 열 배 넘게 달라지는 값(1일 → 90일)은 그 값이 아닐 가능성이 크다 — 손대지 않는다
  const ctx=raVqCtxWords(tx,q.key,'').filter(w=>!/\d/.test(w)&&!String(q.full).includes(w)&&!RA_VQ_UP.test(w)&&!RA_VQ_DN.test(w));
  for(let i=plan.length-1;i>=0;i--){ const p=plan[i], src=(String(p[0].head||p[0].title||'')+String(p[0].body||'')).replace(/\s+/g,''), v0=raVqAmt(p[2][0]);
    if((p[4]&&!place&&ctx.length&&!ctx.some(w=>src.includes(w)))||(v0>0&&(q.val/v0>10||v0/q.val>10))) plan.splice(i,1); }
  if(many.length&&plan.every(p=>p[4])){ many.push(...plan.map(p=>p[3].replace(/ → .*$/,''))); q.many=true; A.valNote=`“${q.key}” 값이 지역이나 경우마다 달라(${many.slice(0,5).join(' / ')}${many.length>5?' 외':''}) 자동으로 바꾸지 않았습니다. 지역이나 대상을 함께 적어 다시 요청하거나(예: “광역시 숙박비를 9만원으로”) 아래 칸에서 직접 고치세요.`; return {q, n:0, notes:[], ambiguous:many}; }
  if(!plan.length&&q.same&&!q.unsure&&!only) return {q, n:0, notes:[], same:q.same};
  if(!plan.length) return {q, n:0, notes:[]};
  const vals=new Set(plan.flatMap(p=>p[2]).map(o=>raVqNum(String(o).replace(/[^\d,.]/g,''),String(o).replace(/[\d,.\s]/g,''))));
  if(vals.size>1){                                                // “일수를 20일로” — 1일·5일·30일이 다 걸리면 어느 것인지 사람도 헷갈린다. 추측하지 않는다
    A.valNote=`“${q.key}” 값이 서로 다른 곳에 있어(${plan.map(p=>p[3].replace(/ → .*$/,'')).slice(0,5).join(' / ')}${plan.length>5?' 외':''}) 자동으로 바꾸지 않았습니다. 바꿀 조문을 지정해 다시 적거나(예: “제15조의 일비를 3만원으로”) 아래 칸에서 직접 고치세요.`;
    return {q, n:0, notes:[], ambiguous:plan.map(p=>p[3])}; }
  let n=0; const notes=[];
  plan.forEach(([o,body,olds,note,isX])=>{ o.body=body; n+=olds.length; notes.push(note); if(isX) o.why=o.why&&!/수치가 여기 있으면/.test(o.why)?o.why:`지시문의 “${q.key}” 값 반영 — 확인하세요`; });
  A.vqLog=plan.map(([o,,,,isX,info])=>Object.assign({id:isX?o.id:o.no,isX:!!isX,key:q.key},info));       // 검토 보고서 “현황”에 현행 값과 바꿀 값을 적는다
  A.valNote=`지시문대로 “${q.key}”${raJosa(q.key,['을','를'])} 바꿨습니다: ${notes.join(' / ')}. 맞는지 확인하세요(다른 곳은 바꾸지 않았습니다).`;
  const vs=q.unit==='원'?q.val.toLocaleString('en-US')+'원':q.val+q.unit, lc=vs.charCodeAt(vs.length-1)-0xAC00, jong=lc>=0&&lc<11172?lc%28:0;
  if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose))       // 일반 문구 대신 무엇을 얼마로 바꾸는지
  { const pl=place?RA_VQ_PLACE.find(z=>z[1]===place)[2]+' ':'', o0=String(plan[0][2][0]).replace(/\s+/g,'');
    const fw=raArr(q.fullW), kw=(raArr(q.ctxW).length?[...q.ctxW.slice(0,3),q.key]:fw.length===2&&fw[1]===q.key&&/^[가-힣]{2,8}$/.test(fw[0])&&!/(?:에서|으로|까지|을|를|은|는)$/.test(fw[0])&&!pl&&!(fw[0].length>2&&String(A.title||'').includes(fw[0]))?fw:[q.key]).join(' ')+(/^(?:통지|통보|제출|신고|신청|보고|청구)$/.test(q.key)&&/^(?:일|주일|개월|월)$/.test(q.unit)?' 기한':'');
    A.purpose=`${pl}${kw}${raJosa(kw,['을','를'])} ${/[가-힣%]$/.test(o0)?`${o0}에서 `:''}${vs}${jong===0||jong===8?'로':'으로'} 조정하려는 것임.`; }
  return {q, n, notes};
}
function raAppxForArts(nos){
  const A=RA.amend, X=raArr(_raArts&&_raArts.appendix), set=new Set((nos||[]).map(raNormNo)), added=[];
  A.appx=raArr(A.appx);
  X.forEach(x=>{ const cites=raAppxCites(x.head).filter(n=>set.has(n)); if(!cites.length||A.appx.some(c=>c.id===x.id)) return;
    A.appx.push({type:'modify',id:x.id,head:x.head,body:x.body,why:`${cites.map(raLbl).join('·')} 관련 별표 — 수치가 여기 있으면 함께 고치세요`}); added.push(x.id); });
  return added;
}
// 실제로 바뀐 수정안인지(체크만 하고 고치지 않은 조문은 개정문·대비표·이유서·규모에서 뺀다)
// ── AI 없이 지시문을 반영하는 규칙(수동 입력 줄이기) ──
// “여비를 출장여비로 바꿔”·“‘기획운영본부’를 ‘경영기획본부’로 변경” → {a, b}
const RA_REP_VERB='(?:(?:일괄|모두|전부|전체)\\s*)?(?:바꾸|바꿔|바꾼|변경|고치|고쳐|수정|대체|개정|정비|통일|한다|하고|하도록|해\\s*줘|해)';
function raRepReq(t){
  t=String(t||'');
  let m=t.match(/[“"‘']([^”"’']{1,30})[”"’']\s*(?:을|를|은|는)?\s*[“"‘']([^”"’']{1,30})[”"’']\s*(?:으로|로)/);
  const quoted=!!m;                                                  // 따옴표로 짚은 말은 “금액”처럼 흔한 말이라도 그 낱말을 바꾸라는 뜻이다
  if(!m) m=t.match(new RegExp(`([가-힣A-Za-z0-9·]{2,20}?)(?:을|를)\\s+([가-힣A-Za-z0-9·]{1,20}?)(?:으로|로)\\s*${RA_REP_VERB}`));
  if(!m&&_raArts){                                                   // “배우자를 배우자 및 직계존비속으로 바꿔줘” — 바꿀 말이 띄어 쓴 구절일 때는 앞말이 실제로 원문에 있어야 한다
    m=t.match(new RegExp(`(?:^|\\s)([가-힣A-Za-z0-9·]{2,20}?)(?:을|를)\\s+([가-힣A-Za-z·]+(?:\\s+[가-힣A-Za-z·]+){1,4}?)(?:으로|로)\\s*${RA_REP_VERB}`));
    if(m&&((!/\s(?:및|또는|이나|와|과|그\s*밖의)\s|^[가-힣·]+(?:와|과|의)\s/.test(m[2])&&!(m[2].endsWith(' '+m[1])&&!/^(?:새|새로운|다른|해당|각|모든)\s/.test(m[2])))||/(?:을|를|은|는|에서|하게|하도록|해서|다음|아래|같이)(?:\s|$)|기준|방향|수준|정도/.test(m[2])||!raArr(_raArts.articles).some(x=>String(x.body||'').includes(m[1])))) m=null; if(m) m[2]=m[2].replace(/으$/,''); }
  if(!m) return null;
  if(!quoted&&/^\s*(?:으로|로)?\s*\S{0,6}(?:할|될|갈음할)\s*수\s*(?:있|없)/.test(t.slice(t.indexOf(m[2],m.index+m[1].length)+m[2].length))) return null;   // “심의를 서면으로 대체할 수 있게” — 규칙을 새로 정하라는 말이지 낱말 바꾸기가 아니다
  const a=m[1].trim(), b=m[2].trim();
  if(!quoted&&/^(?:제목|명칭|이름|내용|문구|표현|용어|본문|문장|조항|조문|항목|규정|순서|번호|부분|전체)$/.test(a)) return null;      // “제2장의 제목을 총칙으로” — ‘제목’은 짚는 말이지 바꿀 낱말이 아니다
  if(!quoted&&/^제\s*\d+\s*[항호]$/.test(a)&&/^제\s*\d+\s*[항호]$/.test(b)) return null;   // “제3항을 제2항으로”는 번호 당기기다 — 다른 조의 인용까지 바꾸지 않는다(raRenumApply)
  if(!a||!b||a===b||/^제\s*\d+\s*조/.test(a)||/^\d/.test(b)||(!quoted&&RA_VQ_GENERIC.test(a)&&!(/^(?:매월|매년|연간|이상|이하|미만|초과|이내)$/.test(a)&&/제\s*\d+\s*조/.test(t)))) return null;
  return {a, b};
}
// 낱말을 바꾸고 바로 뒤 조사를 새 낱말에 맞춘다(“여비를” → “출장비를”, “본부는” → “본부는”). 앞이 한글이면(합성어 안쪽) 건드리지 않는다
// 낱말 뒤에 붙는 조사(긴 것부터) — 받침에 따라 모양이 바뀌는 것과 그대로인 것
// 그 자리의 글을 새 값으로 바꾸고 바로 뒤 조사를 맞춘다(“10분의 3을” → “10분의 5를”)
function raPutAt(s, i, len, neu){
  const P=[['으로','로'],['을','를'],['은','는'],['이','가'],['과','와']], tail=String(s).slice(i+len), m=tail.match(/^(으로|로|을|를|은|는|이|가|과|와)(?=[\s,.)]|$)/), p=m&&P.find(x=>x.includes(m[1]));
  return String(s).slice(0,i)+neu+(p?raJosa(neu,p)+tail.slice(m[1].length):tail); }
const RA_JOSA_ALT='에서는|에서도|에서|에게는|에게|에는|에도|까지|부터|보다|마다|처럼|만큼|조차|으로|이나|이며|이란|이라|의|에|도|만|은|는|이|가|을|를|과|와|로|나|며|란|라';
function raRepJosa(text, a, b){
  const src=String(text||''); if(!a||!src.includes(a)) return {s:src, n:0};
  const P={'은':['은','는'],'는':['은','는'],'이':['이','가'],'가':['이','가'],'을':['을','를'],'를':['을','를'],'과':['과','와'],'와':['과','와'],'으로':['으로','로'],'로':['으로','로'],
    '이나':['이나','나'],'나':['이나','나'],'이며':['이며','며'],'며':['이며','며'],'이란':['이란','란'],'란':['이란','란'],'이라':['이라','라'],'라':['이라','라']};
  const esc=a.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
  let n=0;
  // 수로 시작하면 앞이 수·소수점이 아니어야(“15일”·“2.5시간” 속의 “5일”·“5시간”), 수로 끝나면 뒤가 수가 아니어야 한다
  const pre0=/^\d/.test(a)?'[^가-힣0-9.]':'[^가-힣]', post0=/\d$/.test(a)?'(?!\\d)':'';
  const out=src.replace(new RegExp(`(^|${pre0})${esc}${post0}(${RA_JOSA_ALT})?(?=[^가-힣]|$)`,'g'),(all,pre,j)=>{ n++;
    if(!j) return pre+b;
    if(!P[j]) return pre+b+j;                                         // 의·에·에서·도·까지… 받침과 상관없는 조사
    if(j==='으로'||j==='로') return pre+b+raRo(b);                     // 숫자·괄호 끝도 개정 문장과 같은 받침 규칙(30000으로·5로)
    return pre+b+raJosa(b,P[j]); });
  return {s:out, n};
}
// 지시한 낱말이 담긴 조문·별표를 내규 전체에서 찾아 수정안 칸에 담는다(최대 30곳). 담은 것을 돌려줘 아무것도 못 바꾸면 되돌린다
function raRuleEnsure(A, term, label){                            // term: 찾을 낱말, 또는 본문을 받아 참·거짓을 돌려주는 함수(label: 카드에 보일 말)
  const add={arts:[], xs:[]}; if(!_raArts||!term) return add; const lb=label||(typeof term==='string'?term:'지시한 값');
  const has=typeof term==='function'?(x)=>!!x&&term(String(x)):(x)=>String(x||'').includes(term);
  raArr(_raArts.articles).forEach(o=>{ if(add.arts.length+add.xs.length>=30||o.deleted||A.changes.some(c=>c.no===o.no)) return;
    if(has(o.body)||has(o.title)){ const was=!!A.sel[o.no]; A.sel[o.no]=true; A.changes.push({type:'modify',no:o.no,title:o.title,body:o.body,why:`“${lb}”${raJosa(lb,['이','가'])} 들어 있어 함께 담음`}); add.arts.push([o.no,was]); } });
  A.appx=raArr(A.appx); A.selx=A.selx||{};
  raArr(_raArts.appendix).forEach(o=>{ if(add.arts.length+add.xs.length>=30||A.appx.some(x=>x.id===o.id)) return;
    if(has(o.body)||has(o.head)){ const was=!!A.selx[o.id]; A.selx[o.id]=true; A.appx.push({type:'modify',id:o.id,head:o.head,body:o.body,why:`“${lb}”${raJosa(lb,['이','가'])} 들어 있어 함께 담음`}); add.xs.push([o.id,was]); } });
  A.changes.sort((x,y)=>raCmp(x.no,y.no)); return add;
}
function raRuleUndo(A, add){
  add.arts.forEach(([no,was])=>{ A.changes=A.changes.filter(c=>c.no!==no); if(!was) delete A.sel[no]; });
  add.xs.forEach(([id,was])=>{ A.appx=raArr(A.appx).filter(x=>x.id!==id); if(!was) delete A.selx[id]; });
}
// 같은 내규에서 제N조를 인용하는 다른 조(“제20조에 따른”, “제9조 및 제20조”). 다른 법령·내규의 조(“「…법」 제2조”, “법 제5조”)는 뺀다
function raCiteHits(body, no){
  const m=String(no).match(/^(\d+)(?:의(\d+))?$/); if(!m) return [];
  const re=new RegExp(`제\\s*${m[1]}\\s*조${m[2]?`\\s*의\\s*${m[2]}`:'(?!\\s*의\\s*\\d)'}(?:\\s*제\\s*\\d+\\s*[항호])*`,'g'), t=String(body||''), out=[];
  // 다른 법령의 조에 “및·또는”으로 이어진 조도 다른 법령의 조다(“「감염병예방법」 제24조 및 제25조”) — 이어짐을 보려고 모든 조 표기를 함께 훑는다
  const all=/제\s*(\d+)\s*조(?:\s*의\s*\d+)?/g, ext=[]; let e=-1, g;
  while((g=all.exec(t))){ const pv=t.slice(Math.max(0,g.index-24),g.index);
    if(!RA_SELF_PRE.test(pv)&&(/」\s*$|(?:법|령|규칙|규정|정관|지침|세칙|요령|조례|협약|같은\s*법|동법)\s*$/.test(pv)||(e>=0&&RA_EXT_CONT.test(t.slice(e,g.index))))){ ext.push(g.index); e=g.index+g[0].length; } else e=-1; }
  let h; while((h=re.exec(t))){ const pre=t.slice(Math.max(0,h.index-14),h.index).replace(/\s+$/,'');
    if((!RA_SELF_PRE.test(pre)&&/[」』]$|(?:법|령|규칙|규정|정관|세칙|지침|요령|조례|협약|같은|동)$/.test(pre))||ext.includes(h.index)) continue;    // 다른 법령·내규의 조
    if(/[0-9가-힣]$/.test(t.slice(Math.max(0,h.index-1),h.index))) continue;                   // “부칙제2조” 같은 붙은 말
    out.push({i:h.index, s:h[0]}); }
  return out;
}
function raCiting(no){
  if(!_raArts) return [];
  return raArr(_raArts.articles).filter(a=>!a.deleted&&a.no!==no).map(a=>{ const h=raCiteHits(a.body,no)[0]; if(!h) return null;
    const ctx=String(a.body).slice(Math.max(0,h.i-6), h.i+h.s.length+8).replace(/\s+/g,' ').trim(); return {no:a.no,title:a.title,body:a.body,hit:ctx}; }).filter(Boolean);
}
// 찾는 말이 내규에 없을 때 앞 두 글자가 같은 낱말을 보여 준다(“연차휴가” → “연차유급휴가”) — 다시 시도할 말을 바로 알게
function raNear(key){
  if(!_raArts||!key||key.length<2) return []; const head=key.slice(0,2).replace(/[.*+?^${}()|[\]\\]/g,'\\$&'), cnt={};
  raArr(_raArts.articles).forEach(o=>{ (String(o.title||'')+' '+String(o.body||'')).replace(new RegExp(`${head}[가-힣]{0,6}`,'g'),w=>{ w=w.replace(/(으로|에서|에게|을|를|의|에|과|와|은|는)$/,''); if(w!==key&&w.length>=2) cnt[w]=(cnt[w]||0)+1; return w; }); });
  return Object.entries(cnt).sort((x,y)=>y[1]-x[1]).slice(0,3).map(x=>x[0]);
}
// 내규 전체에서 다른 말에 붙어 있어(“국내여비”) 바꾸지 않은 곳 — 사람이 마저 판단하도록 보여 준다
function raRepLeft(a){
  if(!_raArts) return []; const esc=a.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'), re=new RegExp(`[가-힣]${esc}|${esc}(?=[가-힣])(?!(?:${RA_JOSA_ALT})(?:[^가-힣]|$))`,'g'), out=new Set();
  raArr(_raArts.articles).forEach(o=>{ if(!o.deleted&&re.test(String(o.title||'')+' '+String(o.body||''))) out.add(raLbl(o.no)); re.lastIndex=0; });
  raArr(_raArts.appendix).forEach(o=>{ if(re.test(String(o.head||'')+' '+String(o.body||''))) out.add(o.id); re.lastIndex=0; });
  return [...out];
}
// 찾는 말이 표의 칸 이름으로만 있는 별표(“일비 | 25,000”) — 어느 칸인지 규칙으로 못 정해도 어디를 고치면 되는지는 알려 준다
function raAppxHas(key){ if(/^(?:위원|임기|연임)$/.test(key)) return [];   // 위원회 구성·임기는 조문에 있다(별표 평가표의 ‘위원’이 아니다)
 
  const k=String(key||'').replace(/\s+/g,''); if(!_raArts||k.length<2) return [];
  return raArr(_raArts.appendix).filter(x=>/^별\s*표/.test(x.id)&&/\d/.test(String(x.body||''))&&(String(x.head||'')+String(x.body||'')).replace(/[ \t]+/g,'').includes(k))
    .map(x=>({id:x.id, name:String(x.body||'').split('\n').map(s=>s.trim()).find(s=>s&&!/[|]/.test(s)&&s.length<=40)||'', cell:String(x.body||'').split('\n').some(l=>/[|]/.test(l)&&l.split('|').some(c=>c.replace(/[(（][^)）]*[)）]|\s+/g,'')===k))}))
    .sort((a,b)=>(b.cell-a.cell)).slice(0,3);
}
function raWhere(w){ return w.length>8?w.slice(0,8).join(', ')+` 외 ${w.length-8}곳`:w.join(', '); }   // 긴 위치 목록은 앞 여덟 곳만
function raRepNamed(A, rp, named){
  named.forEach(no=>{ if(!A.changes.some(c=>c.no===no)){ const o=raOld(no); A.sel[no]=true; A.changes.push({type:'modify',no,title:o.title,body:o.body,why:''}); } });
  A.changes.sort((x,y)=>raCmp(x.no,y.no));
  let n=0; const where=[];
  A.changes.forEach(c=>{ if(c.type==='delete'||!named.includes(c.no)) return; const x=raRepJosa(c.body,rp.a,rp.b), y=raRepJosa(c.title,rp.a,rp.b); if(x.n+y.n){ c.body=x.s; c.title=y.s; n+=x.n+y.n; where.push(raLbl(c.no)); } });
  const ro=raJosa(rp.b,['으로','로']);
  if(!n){ A.valNote=`${named.map(raLbl).join(', ')}에는 “${rp.a}”${raJosa(rp.a,['이','가'])} 따로 쓰인 곳이 없습니다. 조 번호를 확인하거나, 내규 전체에서 바꾸려면 조 번호 없이 요청하세요.`; return {n:0, notes:[], rep:rp, scoped:true, missing:true}; }
  const others=raArr(_raArts.articles).filter(o=>!o.deleted&&!named.includes(o.no)&&raRepJosa(o.body,rp.a,rp.b).n).map(o=>raLbl(o.no));
  A.valNote=`지시문대로 ${where.join(', ')}에서 “${rp.a}”${raJosa(rp.a,['을','를'])} “${rp.b}”${ro} 바꿨습니다(${n}곳). `+
    (others.length?`다른 조 ${others.length}곳(${raWhere(others)})에도 “${rp.a}”${raJosa(rp.a,['이','가'])} 있지만 적은 조만 바꿨습니다. 모두 바꾸려면 조 번호 없이 요청하세요.`:'이 내규의 다른 조에는 같은 말이 없습니다.');
  if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose)) A.purpose=`“${rp.a}”${raJosa(rp.a,['을','를'])} “${rp.b}”${ro} 변경하려는 것임.`;
  return {n, notes:[`${where.join(', ')}: “${rp.a}” → “${rp.b}” ${n}곳`+(others.length?` · 다른 조 ${others.length}곳은 그대로(적은 조만)`:'')], rep:rp, scoped:true};
}
function raRepApply(A, r){
  let n=0; const where=[];
  A.changes.forEach(c=>{ if(c.type==='delete') return; const x=raRepJosa(c.body,r.a,r.b), y=raRepJosa(c.title,r.a,r.b); if(x.n+y.n){ c.body=x.s; c.title=y.s; n+=x.n+y.n; where.push(raLbl(c.no)); } });
  raArr(A.appx).forEach(c=>{ if(c.type==='delete') return; const x=raRepJosa(c.body,r.a,r.b), y=raRepJosa(c.head,r.a,r.b); if(x.n+y.n){ c.body=x.s; c.head=y.s; n+=x.n+y.n; where.push(c.id); } });
  return {n, where};
}
// 지시문 하나를 규칙으로 반영: ① “○○를 3만원으로”(수치) ② “A를 B로 바꿔”(낱말 — 내규 안 모든 곳) ③ “제N조 삭제”.
// 사람이 놓치기 쉬운 곳(고르지 않은 조문·별표)까지 찾아 바꾸고, 애매하면(값이 여러 개) 바꾸지 않고 알린다
// 지시문에 적은 조(“제15조의 …”) — 있으면 그 조(와 그 조의 별표)만 고친다
// 요청문 속 조 번호 — “제8조의 14일”·“제17조의 2만원”·“제8조의 2항”의 ‘의’는 소유격이지 가지번호(제8조의14)가 아니다
const RA_REQ_GA='(?:\\s*의\\s*(\\d+)(?![\\d,.]|\\s*(?:만\\s*원|천\\s*원|원|일|개월|년|시간|%|퍼센트|회|항|호|배|명|분|세)(?:을|를|은|는|이|가|에|에서|으로|로|까지|부터|도|만|과|와|씩|간|이내|이상|이하|미만|초과)?(?![가-힣])))?', RA_REQ_ART='제\\s*(\\d+)\\s*조'+RA_REQ_GA;
function raNamedArts(t){ if(!_raArts) return []; const out=[];
  String(t||'').replace(new RegExp(RA_REQ_ART+'(?!\\s*[^가-힣\\s]{0,3}\\s*삭제)','g'),(x,a,b)=>{ const no=b?`${a}의${b}`:a; if(raOld(no)&&!out.includes(no)) out.push(no); return x; });
  return out; }
// 조를 통째로 지우라는 지시의 조 번호들 — “제7조와 제9조를 삭제”·“제7조부터 제9조까지 삭제”.
// 조와 ‘삭제’ 사이에 항·호·단서·낱말이 끼면(“제7조제2항을 삭제”·“제5조에서 ‘원장’을 삭제”) 조 전체를 지우는 말이 아니므로 빈 목록 → 사람이 고친다
// “제20조 정년 삭제” — 조 번호 뒤에 괄호 없이 적은 그 조의 제목은 건너뛰고 읽는다
function raSkipTitle(s, no){
  const o=raOld(no), k=String((o&&o.title)||'').replace(/\s+/g,''); if(k.length<2) return s;
  let i=0, j=0; while(i<s.length&&j<k.length){ if(/\s/.test(s[i])) i++; else if(s[i]===k[j]){ i++; j++; } else return s; }
  return j===k.length?s.slice(i):s;
}
function raDelArts(text){
  const t=String(text||''), out=[], live=((_raArts&&_raArts.articles)||[]).filter(a=>!a.deleted).map(a=>a.no);
  const ms=[...t.matchAll(new RegExp(RA_REQ_ART+'(?:\\s*[(（][^)）\\n]{0,60}[)）])?','g'))].map(m=>({no:m[2]?`${m[1]}의${m[2]}`:m[1], s:m.index, e:m.index+m[0].length}));
  let g=[];
  ms.forEach((m,i)=>{ g.push(m); const nx=ms[i+1], gap=nx?t.slice(m.e,nx.s):'';
    m.to=/^\s*(?:부터|에서|~|∼|～|-)\s*$/.test(gap);                                       // 범위의 시작
    if(nx&&(m.to||/^\s*(?:[,，·ㆍ]|및|와|과|하고|이랑|그리고)\s*(?:및\s*)?$/.test(gap))) return;
    const tail=raSkipTitle(t.slice(m.e),m.no).match(/^\s*(까지)?\s*(?:의\s*)?(?:조항|조문|규정)?\s*(?:을|를|은|는|도)?\s*(?:(?:이제|더\s*이상)\s*)?(?:필요\s*없(?:으니|어서|으므로)\s*,?\s*)?(?:모두|전부|전체를?|완전히|통째로|각각)?\s*(?:삭제|폐지)(?!\s*(?:하지|되지|하면|되면|된))/);
    if(tail&&!g.some(x=>x.to&&/에서/.test(t.slice(x.e,x.e+4))&&!tail[1])) g.forEach((x,k)=>{ if(!out.includes(x.no)) out.push(x.no);
      if(x.to&&g[k+1]) live.forEach(no=>{ if(raCmp(no,x.no)>0&&raCmp(no,g[k+1].no)<0&&!out.includes(no)) out.push(no); }); });
    g=[]; });
  return out;
}
// “제26조 제2항 삭제”·“제7조제1항제3호를 삭제” — 그 항·호만 “② 삭제”로 바꾼다(번호는 당기지 않는다). 그 단위를 찾지 못하면 손대지 않는다
function raDelUnits(text){
  const out=[], re=new RegExp(RA_REQ_ART+'(?:\\s*[(（][^)）\\n]{0,60}[)）])?\\s*(?:의\\s*)?(?:제?\\s*(\\d{1,2})\\s*항)?\\s*(?:의\\s*)?(?:제?\\s*(\\d{1,2})\\s*호)?\\s*(?:의\\s*)?(?:([가나다라마바사아자차카타파하])\\s*목)?\\s*(?:을|를|은|는|도)?\\s*삭제(?!\\s*(?:하지|되지|하면|되면|된))','g');
  String(text||'').replace(re,(x,a,b,h,ho,mk)=>{ if((h||ho)&&(!mk||ho)) out.push({no:b?`${a}의${b}`:a, h:+(h||0), ho:+(ho||0), mk:mk||''}); return x; });
  return out;
}
function raDelUnitsApply(A, us){
  const done=[], miss=[], gone=[];
  us.forEach(u=>{ const o=raOld(u.no), lb=`${raLbl(u.no)}${u.h?`제${u.h}항`:''}${u.ho?`제${u.ho}호`:''}${u.mk?`${u.mk}목`:''}`; if(!o||o.deleted){ miss.push(lb); return; }
    const had=A.changes.find(x=>x.no===u.no), all=raUnits(had?had.body:o.body);
    const hit=all.filter(x=>x.h===u.h&&(!u.ho||x.ho===u.ho)&&(!u.mk||x.mk===u.mk));   // 항을 지우면 그 항의 호·목도 함께
    if(!hit.length||(had&&had.type==='delete')||hit[0].lv!==(u.mk?'mk':u.ho?'ho':'h')){ miss.push(lb); return; }
    if(/^삭\s*제(?![가-힣])/.test(raUBody(hit[0]).trim())){ gone.push(lb); return; }
    const mk=(u.mk?[u.mk+'.']:u.ho?hit[0].text.match(/^\d{1,2}\./):hit[0].text.match(/[①-⑳㉑-㉟㊱-㊿]/))[0], nb=all.filter(x=>x===hit[0]||!hit.includes(x)).map(x=>x===hit[0]?`${mk} 삭제`:x.text).join('\n');
    if(had) had.body=nb; else { A.sel[u.no]=true; A.changes.push({type:'modify',no:u.no,title:o.title,body:nb,why:`지시문대로 ${lb} 삭제`}); }
    done.push(lb); });
  if(!done.length&&!miss.length){ A.valNote=`${gone.join(', ')}${raJosa(gone[gone.length-1],['은','는'])} 현행에서 이미 삭제된 자리입니다. 번호를 확인하세요.`; return {n:0, notes:[], delMiss:A.valNote}; }
  if(!done.length){ A.valNote=`${miss.join(', ')}${raJosa(miss[miss.length-1],['을','를'])} 이 ${RA_ORG.reg_word}에서 찾지 못해 지우지 않았습니다. 조·항·호 번호를 확인하세요.`; return {n:0, notes:[], delMiss:A.valNote}; }
  A.changes.sort((x,y)=>raCmp(x.no,y.no));
  const all=done.join(', '), ul=raEul(done[done.length-1]);
  A.valNote=`지시문대로 ${all}${ul} “삭제”로 바꿨습니다. 뒤 항·호의 번호는 당기지 않았습니다. 이 항·호를 인용하는 곳이 있는지 확인하세요.`+(miss.length?` ${miss.join(', ')}${raJosa(miss[miss.length-1],['은','는'])} 찾지 못했습니다.`:'');
  if(!String(A.purpose||'').trim()) A.purpose=`${all}${ul} 삭제하려는 것임.`;
  return {n:done.length, del:`${all}${ul}`, notes:[`${all} 삭제`]};
}
// 한 문장에 여러 지시(“제12조제2항제1호 삭제하고 제13조도 삭제”·“A를 10일로 하고 B를 200일로”) — 하나씩 나눠 반영하고, 못 한 부분을 말한다
// “‘원장’을 ‘이사장’으로, ‘직원’을 ‘임직원’으로” — 바꾸기 쌍을 모두 뽑는다. 새 말이 다른 쌍의 옛말이면 그 쌍을 먼저 바꿔 두 번 바뀌지 않게 한다
function raRepPairs(t){
  const Q='[“"‘\'「]', E='[”"’\'」]', re=new RegExp(`(?:${Q}([^”"’'」\\n]{1,30})${E}\\s*(?:을|를)?\\s*${Q}([^”"’'」\\n]{1,30})${E}|(?<![가-힣A-Za-z0-9·])([가-힣A-Za-z0-9·]{2,20}?)(?:을|를)\\s+([가-힣A-Za-z·][가-힣A-Za-z0-9·]{1,20}?))\\s*(?:으로|로)(?=\\s*(?:[,，]|및|그리고|하고|바꾸|바꿔|변경|수정|고치|고쳐|일괄|모두|전부|각각|$))`,'g');
  let ms=[...t.matchAll(re)].map(m=>({a:(m[1]||m[3]).trim(),b:(m[2]||m[4]).trim(),i:m.index})); if(ms.length<2||ms.some(m=>/\d/.test(m.b)||/^제\s*\d+\s*조/.test(m.a)||m.a===m.b)) return null;
  const head=t.slice(0,ms[0].i), out=[]; let left=ms.slice();
  while(left.length){ const k=left.findIndex(x=>!left.some(y=>y!==x&&y.a===x.b)); if(k<0) return null; out.push(left.splice(k,1)[0]); }
  return out.map(x=>`${head}“${x.a}”${raJosa(x.a,['을','를'])} “${x.b}”${raJosa(x.b,['으로','로'])} 변경`);
}
function raSplitReq(t){
  t=String(t||''); const rp=raRepPairs(t); if(rp) return rp; if(/[:：“”"'‘’「\n]/.test(t.replace(/「[^」]*」/g,''))) return [t];
  const p=t.split(/(?<=\d\s*[가-힣%]{1,3}(?:으로|로)),\s+|\s*(?:(?<=삭제|신설|폐지|변경|조정|인상|인하|상향|하향|완화|강화|확대|축소|(?:으로|로)\s*)하고|(?<=바꾸|고치|늘리|줄이|올리|내리|낮추|높이)고|그리고)\s*,?\s+/).map(x=>x.trim()).filter(x=>x.length>=4);
  return p.length>1&&p.length<=6&&p.every(x=>/\d|삭제|폐지|신설/.test(x))?p:[t];
}
// “2027년 1월 1일부터 시행”·“시행일은 2027. 1. 1.로” — 부칙의 시행일로 넣고 나머지 지시만 돌려준다
function raEffReq(t){
  const D='(20\\d{2})\\s*(?:년|[.\\-/])\\s*(\\d{1,2})\\s*(?:월|[.\\-/])\\s*(\\d{1,2})\\s*(?:일|\\.)?', m=String(t||'').match(new RegExp(`[,，]?\\s*(?:부칙\\s*(?:의\\s*)?)?시행일\\s*(?:자)?\\s*(?:을|를|은|는)?\\s*${D}\\s*(?:으로|로|부터)?\\s*(?:한다|하고|해\\s*줘|변경|지정|설정|정해\\s*줘)?|[,，]?\\s*${D}\\s*(?:부터|에|자로|자)\\s*시행(?:한다|하고|하도록|되게|해\\s*줘|함)?`));
  if(!m) return null; const y=+(m[1]||m[4]), mo=+(m[2]||m[5]), d=+(m[3]||m[6]), dt=new Date(y,mo-1,d); if(dt.getMonth()!==mo-1||dt.getDate()!==d) return null;
  return {eff:`${y}. ${mo}. ${d}.`, rest:(t.slice(0,m.index)+' '+t.slice(m.index+m[0].length)).replace(/\s+/g,' ').replace(/(?:하고|,)\s*$/,'').trim()};
}
// “제5조를 다음과 같이 바꿔줘: …”·“재택근무 조항을 신설해줘: …” — 사람이 적어 준 글을 그대로 조문에 넣는다(지어내지 않는다)
function raGivenApply(A, text){
  const s=String(text||'').trim(), AN='제?\\s*(\\d+)\\s*조(?:\\s*의\\s*(\\d+))?(?:\\s*[(（][^)）\\n]*[)）])?', V='(?:바꿔|바꾸|변경|개정|수정|고쳐|고치|교체|정비|한다|해\\s*줘)';
  const m=s.match(/^([^:：\n]{4,200}?)\s*[:：\n]\s*([\s\S]{6,})$/), q=m?null:s.match(new RegExp(`^([\\s\\S]*?${AN}(?:의\\s*(?:내용|본문|조문))?\\s*(?:을|를))\\s*[“"‘']([\\s\\S]{8,}?(?:다|음|함)\\.?)[”"’']\\s*(?:으로|로)\\s*${V}`)); if(!m&&!q) return null;
  const head=m?m[1]:q[1]+' 다음과 같이 한다', t=(m?m[2]:q[4]).trim().replace(/^[“"‘']([\s\S]+)[”"’']\s*(?:으로|로)?[^가-힣]*$/,'$1').replace(/([.。])[ \t]+(?=[②-⑳]\s)/g,'$1\n').trim(); if(!/(?:다|음|함|것|임)\s*[.]?\s*$/.test(t)&&!/[①②]|\n\s*1\./.test(t)) return null;
  const strip=(x,no)=>{ const h=x.match(/^제\s*(\d+)\s*조(?:\s*의\s*(\d+))?\s*(?:[(（]([^)）\n]{1,40})[)）])?\s*/); return h&&(h[1]+(h[2]?'의'+h[2]:''))===no&&h[0].trim()?{t:(h[3]||'').trim(),b:x.slice(h[0].length).trim()}:{t:'',b:x}; };
  const put=(purpose)=>{ if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose)) A.purpose=purpose; };
  if(m&&/(?:신설|추가|넣어|삽입|만들어)/.test(head)){
    if(!/조항|조문|제?\s*\d+\s*조/.test(head)||/(?:(?<!조)항|호|목|단서|별표|서식)(?:을|를)?\s*(?:새로\s*|하나\s*)?(?:신설|추가|넣어|삽입|만들어)/.test(head)) return null;
    const r=raRuleApplyN(A,head), c=r&&r.n&&r.ins?A.changes.find(x=>x.type==='insert'&&x.no===r.ins&&!String(x.body||'').trim()):null; if(!c) return r&&r.n?r:null;
    const x=strip(t,c.no); c.body=x.b; if(x.t) c.title=x.t; A.valNote=String(A.valNote||'').replace(/\s*조문 내용은 지어내지 않고[^.]*\./,' 적어 준 글을 그대로 넣었습니다.');
    return {n:1, notes:[`${raLbl(c.no)}${c.title?`(${c.title})`:''} 신설`]}; }
  const u=head.match(new RegExp(`(${AN}\\s*제?\\s*\\d+\\s*항(?:\\s*제?\\s*\\d+\\s*호)?)\\s*(?:을|를)?\\s*(?:(?:다음|아래)(?:과|와)?\\s*같이\\s*|이렇게\\s*)?${V}`));
  if(u) return raUnitSetApply(A,`${u[1].replace(/\s*[(（][^)）\n]*[)）]/,'')}을 다음과 같이 한다: ${t}`);
  const a=head.match(new RegExp(`${AN}(?:의\\s*(?:내용|본문|조문))?\\s*(?:을|를)?\\s*(?:(?:다음|아래)(?:과|와)?\\s*같이\\s*|이렇게\\s*)?(?:전부\\s*)?${V}`)); if(!a) return null;
  const no=a[1]+(a[2]?'의'+a[2]:''), o=raOld(no), lb=raLbl(no); if(!o||o.deleted){ A.valNote=`${lb}${raJosa(lb,['은','는'])} 현행 「${A.title}」에 ${o?'삭제된 자리로만 남아 있습니다':'없습니다'}. 조 번호를 확인하거나, 새 조로 만들려면 “○○ 조항을 신설해줘: 내용”으로 적어 주세요.`; return {n:0,notes:[],delMiss:A.valNote}; }
  const x=strip(t,no); let c=A.changes.find(y=>y.no===no); if(!c){ c={type:'modify',no,title:o.title,body:o.body,why:''}; A.changes.push(c); A.changes.sort((y,z)=>raCmp(y.no,z.no)); } A.sel[no]=true;
  A.changes=A.changes.filter(y=>y===c||y.type!=='modify'||raChanged(y)); const was=raUnits(o.body).filter(y=>y.lv==='h').length, now=raUnits(x.b).filter(y=>y.lv==='h').length;
  c.type='modify'; c.body=x.b; if(x.t) c.title=x.t; c.why='지시문에 적어 준 글로 바꿈';
  A.valNote=`지시문대로 ${lb}(${o.title}) 전체를 적어 준 글로 바꿨습니다.`+(was>now?` 현행에는 항이 ${was}개 있었는데 ${now?now+'개로 줄었으니':'적어 준 글에는 없으니'}, 한 항만 고치려던 것이면 “${lb}제1항을 다음과 같이 …”로 다시 요청하세요.`:''); put(`${lb}(${c.title})의 내용을 고치려는 것임.`);
  return {n:1, notes:[`${lb} 전체 개정`+(was>now?` · 현행 ${was}개 항이 ${now||1}개로 바뀜(확인 필요)`:'')], warn:was>now?`${lb}의 현행 항 ${was}개가 적어 준 글로 모두 바뀌었습니다. 한 항만 고치려던 것이면 항 번호를 적어 다시 요청하세요. `:''};
}
function raRuleApply(A, text){
  A.valNote='';                                                      // 못 알아들은 지시 뒤에 앞 지시의 안내문이 남지 않게
  const gv=_raArts?raGivenApply(A,text):null; if(gv) return gv;        // 고칠 글을 통째로 적어 준 지시 — 그 글 속의 낱말·날짜를 지시로 읽지 않는다
  const ef=_raArts?raEffReq(text):null; if(!ef) return raRuleApplyN(A,text);
  A.effective=ef.eff; A.valNote=''; const r=ef.rest?raRuleApplyN(A,ef.rest):null, msg=`부칙의 시행일을 ${ef.eff}로 정했습니다.`;
  if(r&&(r.n||r.ambiguous)){ A.valNote=`${String(A.valNote||'').trim()} ${msg}`.trim(); if(r.n) r.notes=raArr(r.notes).concat(`시행일 ${ef.eff}`); return r; }
  A.valNote=`${msg} ${String(A.valNote||'').trim()||'함께 고칠 조문 내용은 지시문에서 찾지 못했으니 아래 칸에서 고치세요.'}`; return Object.assign({n:0,notes:[]},r||{},{delMiss:A.valNote});
}
function raRuleApplyN(A, text){
  const qr=_raArts?raQuorumReq(text):null; if(qr&&qr.items.length>1){ const r=raQuorumApply(A,text); if(r) return r; }   // “재적 3분의 2 출석과 출석 3분의 2 찬성으로”를 ‘과’에서 나누지 않는다
  const ps=_raArts?raSplitReq(text):[text]; if(ps.length<2) return raRuleApply1(A,text);
  const p0=String(A.purpose||''), gen=!p0.trim()||/의 내용을 정비하려는 것임\.$/.test(p0), notes=[], says=[], pps=[], miss=[], logs=[]; let n=0, amb=null, cites=[];
  ps.forEach(p=>{ if(gen) A.purpose=''; A.valNote=''; A.vqLog=null; const q=/삭제|폐지|신설|(?:으로|로)$/.test(p)?p:/(?:으로|로)\s*\S+$/.test(p)?p:p+' 변경', r=raRuleApply1(A,q);
    if(r&&r.n){ n+=r.n; notes.push(...raArr(r.notes)); says.push(A.valNote); if(gen&&A.purpose) pps.push(A.purpose); logs.push(...raArr(A.vqLog)); cites.push(...raArr(r.cites)); }
    else { if(!(r&&r.same)) miss.push(p); if(A.valNote) says.push(A.valNote); if(r&&r.ambiguous) amb=(amb||[]).concat(r.ambiguous); } });
  if(!n&&!amb){ A.purpose=p0; A.valNote=''; return raRuleApply1(A,text); }
  A.purpose=gen?(pps.length?pps.map((x,i)=>i<pps.length-1?x.replace(/하려는 것임\.$/,'하고'):x).join(', '):p0):p0;
  A.vqLog=logs.length?logs:null;
  if(says.some(s=>/씩 당겼습니다/.test(s||''))) says.forEach((s,i)=>{ says[i]=String(s||'').replace(/ 뒤 항·호의 번호는 당기지 않았습니다\.(?: 이 항·호를 인용하는 곳이 있는지 확인하세요\.)?/,''); });
  A.valNote=says.filter(Boolean).join(' ')+(miss.length?` 다만 ${miss.map(x=>`“${x}”`).join(', ')} 부분은 반영하지 못했습니다. 그 부분만 따로 요청하거나 직접 고치세요.`:'');
  return Object.assign({n, notes}, amb?{ambiguous:amb}:{}, cites.length?{cites}:{}, miss.length?{miss}:{});
}
function raRuleApply1(A, text){
  const t=String(text||''), named=/삭제/.test(t)?[]:raNamedArts(t), nx=_raArts?raNamedAppx(t):[];
  if(nx.length){ const r=raDelAppx(A,t,nx)||raXvApply(A,t,nx); if(r&&(r.n||r.ambiguous)) return r; }   // 별표를 짚은 지시 — 그 별표의 표에서 칸을 찾는다
  const qm=raQuorumApply(A,t)||raRenewApply(A,t)||raTopicDelApply(A,t); if(qm) return qm;
  const du=_raArts&&!raVqReq(t)&&!raRepReq(t)&&!raDelArts(t).length?raDelUnits(t):[]; if(du.length) return raDelUnitsApply(A,du);
  if(_raArts){ const r=raTitleApply(A,t)||raUnitInsApply(A,t)||raProvisoApply(A,t)||raUnitSetApply(A,t)||raListAddApply(A,t)||raWhoApply(A,t); if(r) return r; }
  if(_raArts){ const r=raRenumApply(A,t); if(r) return r; }
  const ch=t.match(/제\s*(\d+)\s*(장|절|관)(?:의|에)?\s*(?:장\s*)?(?:제목|명칭|이름)?(?:을|를)\s*[“"'‘]?([가-힣A-Za-z0-9·\s]{1,30}?)[”"'’]?(?:으로|로)\s*(?:바꾸|바꿔|변경|고치|고쳐|수정|하)/);
  if(ch&&!/제\s*\d+\s*조/.test(t)){ const cur=[...new Set(raArr(_raArts&&_raArts.articles).map(a=>a.chapter||''))].find(x=>new RegExp(`^\\s*제\\s*${ch[1]}\\s*${ch[2]}`).test(x)); A.valNote=`${ch[2]} 제목은 조문이 아니라서 자동으로 바꾸지 않았습니다.${cur?` 현행은 “${cur.trim()}”입니다.`:''} 개정문에 “제${ch[1]}${ch[2]}의 제목을 “${ch[3].trim()}”${raJosa(ch[3].trim(),['으로','로'])} 한다.”를 직접 넣으세요.`; return {n:0,notes:[],delMiss:A.valNote}; }
  const ins=_raArts?raInsReq(t):null; if(ins){ const r=raInsApply(A,ins); if(r) return r; }
  if(_raArts){ const r=raNewArtApply(A,t); if(r) return r; }
  const said=raVqReq(t)&&!named.length&&!nx.length&&raVqReq(t).old==null?raSaidTitle(t):'';
  if(said){ const o=raOld(said), had=A.changes.some(c=>c.no===said), x0=raArr(A.appx).length, q0=raVqReq(t);
    if(!had){ A.sel[said]=true; A.changes.push({type:'modify',no:said,title:o.title,body:o.body,why:''}); } raAppxForArts([said]);
    const r=raVqApply(A,t,said)||{}; if(r.n) return r; const r1=raSaidOne(A,said,q0); if(r1) return r1; if(r.ambiguous) return r;
    const vals=(String(o.body||'').match(new RegExp(RA_VQ_AMT,'g'))||[]).filter(v=>raVqUnitOf(v)===q0.unit&&raVqAmt(v)!==q0.val);
    if(vals.length){ A.valNote=`${raLbl(said)}(${o.title})에 ${[...new Set(vals.map(v=>v.replace(/\s+/g,'')))].slice(0,4).join('·')} 값이 있지만 어느 것을 바꿀지 분명하지 않아 그대로 두었습니다. 현행 값을 함께 적어 다시 요청하거나(예: “${raLbl(said)} ${vals[0].replace(/\s+/g,'')}${raJosa(vals[0].replace(/\s+/g,''),['을','를'])} ${q0.val.toLocaleString('en-US')}${q0.unit}로”) 아래 칸에서 직접 고치세요.`; return {q:q0,n:0,notes:[],ambiguous:[`${raLbl(said)} ${vals[0]}`]}; }
    if(!had) A.changes=A.changes.filter(c=>c.no!==said), delete A.sel[said]; A.appx=raArr(A.appx).slice(0,x0); }
  if(raVqReq(t)){ let r=raVqApply(A,t);
    if(r&&!r.n&&!r.ambiguous&&r.q.old==null){                      // 현행 값을 적은 지시는 raVqOldApply가 범위·후보를 이미 다 정했다
      if(named.length){ named.forEach(no=>{ if(!A.changes.some(c=>c.no===no)){ const o=raOld(no); A.sel[no]=true; A.changes.push({type:'modify',no,title:o.title,body:o.body,why:''}); } }); raAppxForArts(named); r=raVqApply(A,t); }   // 지정한 조와 그 조의 별표 안에서만
      else { const w=raArr(r.q.fullW), add=raRuleEnsure(A,/^[가-힣]{2,}휴가$/.test(r.q.key)&&RA_VQ_COMMON.test(r.q.key)?x=>x.includes(r.q.key)||/경조|청원\s*휴가|특별\s*휴가/.test(x):w.length>1?x=>x.includes(r.q.key)||(x.length<60&&w.every(y=>raVqKeyNear(x,y))):r.q.key,r.q.key); r=raVqApply(A,t); if(!(r&&r.n)) raRuleUndo(A,add); } }
    if(r&&(r.n||r.ambiguous)) return r;
    const xr=nx.length?null:raXvApply(A,t,null); if(xr&&(xr.n||xr.ambiguous)) return xr;   // 조문에 없으면 별표의 표에서
    const s1=named.length||nx.length||raVqReq(t).old!=null?'':raSaidTitle(t,1), r1=s1?raSaidOne(A,s1,raVqReq(t)):null; if(r1) return r1;   // “이의신청 기준을 60일로” — 조 제목이 그 말이고 값이 하나뿐
    if(r&&r.same){ A.valNote=`「${A.title}」의 “${r.q.key}” 값은 이미 ${r.same}입니다. 다른 곳을 고치려면 조 번호를 함께 적어 다시 요청하세요.`; return {n:0, notes:[], delMiss:A.valNote, same:true}; }
    if(!/삭제/.test(t)) return r; }                                    // 수치 지시는 낱말 바꾸기로 넘기지 않는다(“일수”를 “20일”로 바꾸는 일이 없게)
  const rp=raRepReq(t);
  const lostNo=rp&&_raArts?[...t.matchAll(new RegExp(RA_REQ_ART,'g'))].map(x=>x[2]?`${x[1]}의${x[2]}`:x[1]).filter(no=>{ const o=raOld(no); return !o||o.deleted; }):[];
  if(rp&&lostNo.length&&!named.some(no=>!lostNo.includes(no))){ A.changes=A.changes.filter(c=>!(lostNo.includes(c.no)&&!raChanged(c))); const L=[...new Set(lostNo)].map(raLbl).join(', '); A.valNote=`${L}${raJosa(L,['은','는'])} 현행 「${A.title}」에 없거나 삭제된 조라 바꾸지 않았습니다. 내규 전체에서 바꾸려면 조 번호 없이 요청하세요.`; return {n:0,notes:[],delMiss:A.valNote}; }   // 짚은 조가 없다고 내규 전체를 바꾸지 않는다
  if(rp&&named.length) return raRepNamed(A, rp, named);           // “제15조의 여비를 출장비로” — 적은 조만
  if(rp){ const add=raRuleEnsure(A,rp.a), r=raRepApply(A,rp);
    if(!r.n){ raRuleUndo(A,add); A.valNote=`「${A.title||_raArts&&_raArts.title||''}」에는 “${rp.a}”${raJosa(rp.a,['이','가'])} 따로 쓰인 곳이 없습니다. 여러 내규에 걸친 명칭이면 “더 보기 → 일괄 정비”로 모든 내규에서 찾으세요.`; return {n:0, notes:[], rep:rp, missing:true}; }
    raRuleUndo(A,{arts:add.arts.filter(([no])=>!r.where.includes(raLbl(no))), xs:add.xs.filter(([id])=>!r.where.includes(id))});   // 담았지만 바꾼 곳이 없는 카드는 뺀다
    const ro=raJosa(rp.b,['으로','로']), extra=add.arts.filter(([no])=>r.where.includes(raLbl(no))).length+add.xs.filter(([id])=>r.where.includes(id)).length, left=raRepLeft(rp.a);
    A.valNote=`지시문대로 “${rp.a}”${raJosa(rp.a,['을','를'])} “${rp.b}”${ro} 바꿨습니다(${r.where.length}개 조·별표 ${r.n}곳: ${raWhere(r.where)}). `+
      (extra?`고르지 않았어도 그 말이 든 조문·별표 ${extra}곳을 함께 찾아 담았습니다. `:'')+
      (left.length?`다른 말에 붙은 “${rp.a}”(${left.slice(0,6).join(', ')}${left.length>6?' 외':''})${raJosa(rp.a,['은','는'])} 뜻이 다를 수 있어 그대로 두었습니다. `:'')+'뒤 조사도 맞췄으니 문장이 자연스러운지 확인하세요.';
    if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose)) A.purpose=`“${rp.a}”${raJosa(rp.a,['을','를'])} “${rp.b}”${ro} 변경하려는 것임.`;
    return {n:r.n, notes:[`“${rp.a}” → “${rp.b}” ${r.where.length}개 조·별표 ${r.n}곳(${raWhere(r.where)})`+(left.length?` · 다른 말에 붙은 곳 ${left.length}곳은 그대로`:'')], rep:rp}; }
  const dels=_raArts?raDelArts(t).filter(no=>{ const o=raOld(no); return o&&!o.deleted; }):[];
  if(dels.length){
      dels.forEach(no=>{ const o=raOld(no); let c=A.changes.find(x=>x.no===no); if(!c){ A.sel[no]=true; c={type:'modify',no,title:o.title,body:o.body,why:''}; A.changes.push(c); }
        c.type='delete'; c.why='지시문대로 삭제'; });
      // 지운 조를 인용하는 같은 내규의 조 — 사람이 가장 자주 놓치는 곳이라 바로 수정안 칸에 담고 인용 부분을 짚어 준다
      const cites=[];
      dels.forEach(no=>raCiting(no).forEach(x=>{ if(dels.includes(x.no)) return; if(!cites.some(y=>y.no===x.no)) cites.push(x);
        if(A.changes.some(y=>y.no===x.no)) return; A.sel[x.no]=true; A.changes.push({type:'modify',no:x.no,title:x.title,body:x.body,cite:no,why:`삭제한 ${raLbl(no)}를 인용 — “${x.hit}” 부분을 고치세요`}); }));
      A.changes.sort((x,y)=>raCmp(x.no,y.no));
      A.valNote=`지시문대로 ${dels.map(no=>`${raLbl(no)}(${raOld(no).title})`).join(', ')}를 삭제로 바꿨습니다. `+(cites.length?`이 조를 인용하는 ${cites.map(x=>raLbl(x.no)).join(', ')}${raJosa(raLbl(cites[cites.length-1].no),['을','를'])} 수정안 칸에 함께 담았으니 인용 부분(“${cites[0].hit}” 등)을 고치세요.`:'같은 내규 안에 이 조를 인용하는 곳은 없습니다. 다른 내규의 인용은 확인·검토 단계의 인용 영향에서 확인하세요.');
      if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose)) A.purpose=`${dels.map((no,i)=>`${raLbl(no)}(${raOld(no).title})`).join(', ')}${raJosa(dels.length>1||!raOld(dels[0]).title?'조':raLbl(dels[0]),['을','를'])} 삭제하려는 것임.`;
      return {n:1, notes:[`${dels.map(raLbl).join(', ')} 삭제`+(cites.length?` · 인용하는 ${cites.map(x=>raLbl(x.no)).join(', ')} 함께 담음`:'')], cites:cites.map(x=>x.no)}; }
  const dn=_raArts?raDelArts(t):[];                                 // 이미 삭제되었거나 없는 조를 지우라는 지시
  if(dn.length){ const g=dn.filter(no=>raOld(no)), x=g.length?g:dn, l=raLbl(x[x.length-1]);
    A.valNote=`${x.map(raLbl).join(', ')}${raJosa(l,['은','는'])} 현행 「${A.title}」에 ${g.length?'이미 삭제되어 있습니다':'없습니다'}. 조 번호를 확인하세요.`; return {n:0,notes:[],delMiss:A.valNote}; }
  if(_raArts){ const L=[...t.matchAll(new RegExp(RA_REQ_ART,'g'))].map(m=>m[2]?`${m[1]}의${m[2]}`:m[1]), g=[...new Set(L)];   // 짚은 조가 모두 없거나 삭제된 조
    if(g.length&&g.every(no=>{ const o=raOld(no); return !o||o.deleted; })){ const o=raOld(g[g.length-1]), l=raLbl(g[g.length-1]); A.valNote=`${g.map(raLbl).join(', ')}${raJosa(l,['은','는'])} 현행 「${A.title}」에서 ${o?'삭제된 조':'찾을 수 없는 조'}입니다. 조 번호를 확인하세요.`; return {n:0,notes:[],delMiss:A.valNote}; } }
  if(_raArts&&!raVqReq(t)&&!rp){ const r=raAppxPick(A,t,nx); if(r) return r; }
  return raVqReq(t)?{q:raVqReq(t), n:0, notes:[]}:null;
}
// “별표 1 개정해줘”·“별표 2의 숙박비를 고쳐줘” — 무엇을 얼마로 바꿀지는 없지만 짚은 별표는 고치기 단계에 담는다. 없는 번호면 있는 별표를 알려 준다
function raAppxPick(A, t, ids){
  const m=String(t).match(/별\s*([표지])(?:\s*(?:제\s*)?(\d+)(?:\s*호)?(?:\s*의\s*(\d+))?)?/); if(!m) return null;
  const X=raArr(_raArts.appendix), nm=x=>{ const s=String(x.body||'').split('\n').map(y=>y.trim()).find(y=>y&&!/[|]|^[<＜[(（]?\s*(?:개정|신설|전문개정)/.test(y)&&y.length<=40); return x.id+(s?`(${s})`:''); }, kind=X.filter(x=>new RegExp('^별\\s*'+m[1]).test(x.id));
  if(!ids.length){ const lb=m[2]?`별${m[1]} ${m[2]}${m[3]?'의'+m[3]:''}`:''; if(!kind.length) A.valNote=`현행 「${A.title}」에는 별${m[1]}가 없습니다${m[1]==='표'?'(원문 파일에 표가 따로 붙어 있으면 여기서는 보이지 않을 수 있습니다)':''}.`;
    else A.valNote=(lb?`${lb}${raJosa(lb,['은','는'])} 현행 「${A.title}」에 없습니다. `:/삭제|폐지/.test(t)?'어느 별표를 지울지 번호가 없어 지우지 않았습니다. ':`어느 별${m[1]}인지 번호가 없어 고르지 않았습니다. `)+`이 ${RA_ORG.reg_word}의 별${m[1]}: ${kind.slice(0,6).map(nm).join(', ')}${kind.length>6?` 외 ${kind.length-6}개`:''}. 번호를 적어 다시 요청하세요.`;
    return {n:0,notes:[],delMiss:A.valNote}; }
  A.appx=raArr(A.appx); A.selx=A.selx||{};
  const L=ids.map(id=>X.find(x=>x.id===id)).filter(Boolean); L.forEach(o=>{ A.selx[o.id]=true; if(!A.appx.some(c=>c.id===o.id)) A.appx.push({type:'modify',id:o.id,head:o.head,body:o.body,why:'지시문에서 짚은 별표 — 바꿀 칸을 고치세요'}); });
  A.valNote=`${L.map(nm).join(', ')}${raJosa(L[L.length-1].id,['을','를'])} 고치기 단계에 담았습니다. 무엇을 얼마로 바꿀지 적지 않아 값은 그대로입니다. 표에서 직접 고치거나 “${L[0].id}의 ○○을 3만원으로”처럼 다시 요청하세요.`;
  return {n:0,notes:[],delMiss:A.valNote,xpick:L.map(x=>x.id).join(', ')};
}
function raChanged(c){
  if(c.type!=='modify') return true;
  const o=raOld(c.no); if(!o||o.deleted) return true;
  const n=x=>String(x||'').replace(/\s+/g,' ').trim();
  return n(o.title)!==n(c.title)||n(o.body)!==n(c.body);
}
function raEffChanges(){ return RA.amend.changes.filter(raChanged); }
// 대상 조문이 많으면 한 번에 보내지 않고 4개씩 나눠(동시 2건) 수정안을 받는다 — 한 호출이 길어져 “응답이 늦습니다”로 끝나는 것을 막는다
const RA_DRAFT_CHUNK=4;
async function raDraftBatched(base, targets, onProg){
  const T=raArr(targets); if(T.length<=RA_DRAFT_CHUNK) return raPost('/api/regagent/draft',Object.assign({},base,{targets:T}));
  const parts=[]; for(let i=0;i<T.length;i+=RA_DRAFT_CHUNK) parts.push(T.slice(i,i+RA_DRAFT_CHUNK));
  const res=new Array(parts.length); let next=0, done=0;
  const worker=async()=>{ while(next<parts.length){ const k=next++;
    res[k]=await raPost('/api/regagent/draft',Object.assign({},base,{targets:parts[k],intent:`${base.intent}\n(대상 조문이 많아 나눠 요청합니다: ${k+1}/${parts.length}번째 묶음 — 이 묶음의 조문만 고치세요)`}));
    done++; if(onProg) onProg(done,parts.length); } };
  await Promise.all([worker(),worker()]);
  const ok=res.filter(r=>r&&r.success), bad=res.map((r,k)=>r&&r.success?null:{k,e:(r&&r.error)||'실패'}).filter(Boolean);
  if(!ok.length) return res[0]||{success:false,error:'수정안 작성 실패'};
  const seen=new Set(), changes=[];
  ok.forEach(r=>raArr(r.draft.changes).forEach(c=>{ if(seen.has(c.no)) return; seen.add(c.no); changes.push(c); }));
  const f=ok[0].draft, notes=[...new Set(ok.flatMap(r=>raArr(r.draft.notes)))], main=[...new Set(ok.flatMap(r=>raArr((r.draft.reason||{}).main)))];
  const miss=bad.flatMap(b=>parts[b.k].map(a=>raLbl(a.no)));
  return {success:true, draft:Object.assign({},f,{changes,notes,reason:Object.assign({},f.reason||{},{main})}),
    notice:miss.length?`${miss.join(', ')}는 AI가 답하지 않아(${bad[0].e.replace(/^AI 오류:\s*/,'').slice(0,60)}) 수정안에서 빠졌습니다. 그 조문만 골라 다시 요청하거나 직접 고치세요.`:'', partial:miss};
}
function raAmendDraft(){ return raOnce('amendDraft', _raAmendDraft); }
async function _raAmendDraft(){
  const A=RA.amend; if(!_raArts){ _toast('먼저 내규를 불러오세요.'); return; }
  if(!A.intent.trim()){ _toast('개정 의도를 입력하세요.'); return; }
  if(!raHasAi()){ _toast('AI 키가 없습니다. [AI 설정]에서 키를 넣거나 “선택 조문 직접 고치기”를 쓰세요.'); return; }
  const box=document.getElementById('raChanges');
  const targets=Object.keys(A.sel).sort(raCmp).map(no=>raOld(no)).filter(Boolean).map(a=>({no:a.no,title:a.title,body:a.body}));
  const nb=Math.ceil(targets.length/RA_DRAFT_CHUNK);
  if(box) box.innerHTML=raSpin(nb>1?`AI가 수정안을 작성하는 중... 조문 ${targets.length}개를 ${nb}묶음으로 나눠 요청합니다`:'AI가 수정안을 작성하는 중... (20~40초)');
  const dels=A.refText.trim()?[{law:'참고',art:'',text:A.refText}]:[];
  const gen=_raGen.amend;
  const d=await raDraftBatched({mode:'amend', ...raRegPayload(), intent:A.intent, effective:A.effective, delegations:dels, refs:Object.values(A.alioRefs||{}), ...raAi()}, targets,
    (k,n)=>{ const b=document.getElementById('raChanges'); if(b&&gen===_raGen.amend) b.innerHTML=raSpin(`AI가 수정안을 작성하는 중... ${k}/${n}묶음 완료`); });
  if(gen!==_raGen.amend||A!==RA.amend) return;            // 그사이 다른 내규로 바꿈
  if(!d.success){ if(box) box.innerHTML=raErr(d.error||'수정안 작성 실패', d.need_key); return; }
  const r=d.draft;
  if(A.changes.some(raHumanEdited)&&!confirm('지금 수정안을 AI 수정안으로 바꿀까요? (직접 고친 내용은 사라집니다)')){ raRerender('amend'); return; }
  A.changes=r.changes.map(c=>{ const o=raOld(c.no), live=o&&!o.deleted;     // AI가 고른 유형을 현행과 맞춘다
    const type=c.type==='insert'&&live?'modify':c.type!=='insert'&&!live?'insert':c.type;
    return {type,no:c.no,title:c.title,body:c.body,why:c.why,ai:c.body,aiTitle:c.title}; }).filter(c=>!(c.type==='delete'&&!raOld(c.no)));   // ai: AI 원문(사람이 고쳤는지 견준다)
  A.purpose=(r.reason||{}).purpose||''; A.main=(r.reason||{}).main||[]; A.addenda=(r.addenda||[]).join('\n'); A.notes=r.notes||[]; A.model=r.model||''; raSub_('amend').aiOk=false;
  A.basis=raBasis('amend'); A.impact=null; A.lint=null; A.review=null; A.nota=null; _raSave(); raRerender('amend');
  setTimeout(()=>{ const s=document.getElementById('raSecChg'); if(s) s.scrollIntoView({behavior:'smooth',block:'start'}); },60);
  if(d.notice) _toast(d.notice, 7000);
  raLint('amend', true);
}
// 사람이 손댄 수정안인가 — AI 수정안은 AI 원문과, 나머지는 현행과 견준다(손대지 않은 것은 말없이 새 수정안으로 바꿔도 된다)
function raHumanEdited(c){ const n=x=>String(x||'').replace(/\s+/g,' ').trim();
  return c.ai!=null?n(c.body)!==n(c.ai)||n(c.title)!==n(c.aiTitle):raChanged(c); }
// 개정 의도를 다 적으면(칸을 벗어나거나 Ctrl+Enter·버튼) 수정안을 바로 만든다. 사람이 고친 수정안이 있으면 자동으로는 덮어쓰지 않는다
async function raIntentGo(force){
  const A=RA.amend, t=String(A.intent||'').trim();
  if(!t){ if(force) _toast('개정 의도를 입력하세요.'); return; }
  if(!_raArts){ if(force) _toast('먼저 내규를 불러오세요.'); return; }
  if(raRepealSaid(t,A.title)){ if(!A.changes.length&&!raArr(A.appx).length) raRepealOn(true); else if(force) _toast('고친 조문이 있습니다. 폐지하려면 “이 '+RA_ORG.reg_word+' 폐지”를 누르세요.',6000); return; }
  if(!force&&!raWizAutoOnce('amIntent|'+A.slug+'|'+t+'|'+Object.keys(A.sel||{}).sort().join(','))) return;
  if(raHasAi()){
    if(!force&&A.changes.some(raHumanEdited)){ _toast('직접 고친 수정안이 있어 자동으로 바꾸지 않았습니다. 새로 만들려면 “수정안 다시 만들기”를 누르세요.',6000); return; }
    return raAmendDraft(); }
  if(!A.changes.length&&!raArr(A.appx).length&&raSelCount()) raAmendManual();
  const vr=raRuleApply(A, t);
  if(vr&&vr.n){ raDirty('amend'); _raSave(); raRerender('amend'); }
  else if(force) _toast('AI 키 없이 반영할 수 있는 지시를 찾지 못했습니다. “일비를 3만원으로”, “여비를 출장비로 바꿔”, “제7조 삭제”처럼 적거나 아래 개정안 칸에서 직접 고치세요. AI 키를 넣으면 어떤 의도든 수정안을 만듭니다.',7000);
}
function raAmendManual(){
  const A=RA.amend; if(!_raArts){ _toast('먼저 내규를 불러오세요.'); return; }
  const nos=Object.keys(A.sel).sort(raCmp), xs=Object.keys(A.selx||{}); if(!nos.length&&!xs.length){ _toast('고칠 조문이나 별표·서식을 체크하세요.'); return; }
  nos.forEach(no=>{ if(A.changes.some(c=>c.no===no)) return; const o=raOld(no); if(!o){ delete A.sel[no]; return; } A.changes.push({type:'modify',no,title:o.title,body:o.body,why:''}); });
  A.appx=raArr(A.appx);
  xs.forEach(id=>{ if(A.appx.some(x=>x.id===id)) return; const o=raOldX(id); if(!o){ delete A.selx[id]; return; } A.appx.push({type:'modify',id,head:o.head,body:o.body,why:''}); });
  const rel=raAppxForArts(nos); if(rel.length) _toast(`고른 조문과 관련된 ${rel.join(', ')}${raJosa(rel[rel.length-1],['을','를'])} 함께 담았습니다. 수치가 거기 있으면 고치세요.`,5000);
  A.changes.sort((x,y)=>raCmp(x.no,y.no)); _raSave(); raRerender('amend');
}
// “제5조 뒤에 재택근무 조항을 신설해줘” → 제5조의2(재택근무) 칸. 본문은 지어내지 않고 비워 둔다
// “제25조 제목을 ‘승진 임용’으로 변경” — 조 제목만 바꾼다
function raTitleApply(A, t){
  const m=String(t||'').match(/제?\s*(\d+)\s*조(?:\s*의\s*(\d+))?\s*(?:의\s*)?(?:조\s*)?제목\s*(?:을|은|를)?\s*(?:([“"‘'「(])\s*([^”"’'」)\n]{1,40}?)\s*[”"’'」)]|([가-힣A-Za-z0-9·][가-힣A-Za-z0-9·, ]{0,38}?))\s*(?:으로|로)\s*(?:바꾸|바꿔|변경|고치|고쳐|수정|정정|개정|해)/);
  if(!m) return null; const no=m[1]+(m[2]?`의${m[2]}`:''), o=raOld(no), ttl=String(m[4]||m[5]||'').trim(); if(!o||o.deleted||!ttl||ttl===o.title) return null;
  let c=A.changes.find(x=>x.no===no); if(c&&c.type==='delete') return null;
  if(!c){ A.sel[no]=true; c={type:'modify',no,title:o.title,body:o.body,why:''}; A.changes.push(c); A.changes.sort((x,y)=>raCmp(x.no,y.no)); }
  c.title=ttl; c.why=c.why||'지시문대로 조 제목 변경';
  A.valNote=`지시문대로 ${raLbl(no)}의 제목을 “${o.title||'(없음)'}”에서 “${ttl}”${raJosa(ttl,['으로','로'])} 바꿨습니다. 본문은 그대로입니다.`;
  if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose)) A.purpose=`${raLbl(no)}의 제목을 “${ttl}”${raJosa(ttl,['으로','로'])} 변경하려는 것임.`;
  return {n:1, notes:[`${raLbl(no)} 제목 “${o.title}” → “${ttl}”`]};
}
// “제20조제3항 신설: …”·“제20조에 항을 추가: …” — 내용을 적어 준 항을 맨 뒤에 붙인다. 가운데 끼우면 뒤 항 번호와 인용이 바뀌므로 안내만 한다
// 요청에 적은 이름과 다른 내규를 골랐을 때 결과 맨 앞에 붙이는 알림
function raTargetNote(P, title){
  const w=RA_ORG.reg_word;
  if(P.reg_missing) return `요청한 「${P.reg_missing}」${raJosa(P.reg_missing,['은','는'])} 등록된 ${w}에 없어 「${title}」${raJosa(title,['을','를'])} 대신 골랐습니다. 대상이 맞는지 먼저 확인하세요. `;
  if(P.reg_vague) return `어느 위원회인지 적지 않아 여러 ${w} 가운데 「${title}」${raJosa(title,['을','를'])} 골랐습니다. 다른 위원회라면 ${w} 이름을 적어 다시 요청하세요. `;
  if(P.reg_alias) return `「${P.reg_alias}」${raJosa(P.reg_alias,['이라는','라는'])} 이름의 ${w}${raJosa(w,['이','가'])} 따로 없어 「${title}」${raJosa(title,['을','를'])} 골랐습니다. 적용 대상이 맞는지 먼저 확인하세요. `;
  return '';
}
// 연임 횟수 — “연임은 1회로”·“연임을 두 차례까지로”. 현행이 쓰는 꼴(숫자·한글)에 맞춰 횟수만 바꾼다
const RA_NUMK={'한':1,'두':2,'세':3,'네':4};
function raRenewApply(A, t){
  const s=String(t||''), m=s.match(/연임(?:\s*(?:횟수|제한|가능\s*횟수))?(?:은|는|을|를)?\s*(?:최대\s*)?(\d{1,2}|한|두|세|네)\s*(?:회|차례|번)(?:까지|만)?\s*(?:으로|로|만|까지|가능)/); if(!m||!_raArts) return null;
  const n=RA_NUMK[m[1]]||+m[1], named=raNamedArts(s), nk=x=>String(x||'').replace(/\s+/g,''), org=(s.match(/[가-힣]+(?:위원회|이사회|심의회|협의회)/)||[''])[0], hits=[], open=[];
  raArr(_raArts.articles).filter(a=>!a.deleted&&(!named.length||named.includes(a.no))).forEach(a=>{ const c=A.changes.find(x=>x.no===a.no); if(c&&c.type==='delete') return; const b=c?c.body:a.body;
    const own=(c&&raChanged(c)?4:0)+(org&&nk((a.chapter||'')+a.title).includes(nk(org))?2:org&&nk(b).includes(nk(org))?1:0), f0=hits.length;
    [...String(b).matchAll(/(\d{1,2}|한|두|세|네)(\s*(?:회|차례|번|차)(?:에|만|까지)?[가-힣\d\s]{0,14}?연임)|(연임은?\s*)(\d{1,2}|한|두|세|네)(\s*(?:회|차례|번))/g)].forEach(x=>{ const w=x[1]||x[4]; hits.push({a,own,at:x.index+(x[1]?0:x[3].length),w,v:RA_NUMK[w]||+w}); });
    if(hits.length===f0) [...String(b).matchAll(/연임할\s*수\s*있다/g)].forEach(x=>open.push({a,own,at:x.index,w:'',v:0})); });
  const best=L=>{ const w=Math.max(0,...L.map(x=>x.own)); return L.filter(x=>x.own===w); }, fail=x=>{ A.valNote=x; return {n:0,notes:[],delMiss:x}; };
  let L=best(hits), O=best(open); if(O.length&&(!L.length||O[0].own>L[0].own)) L=O;
  const oth=org&&!/^(?:위원회|심의회|협의회)$/.test(org)&&!named.length&&!nk(A.title).includes(nk(org))&&!L.some(x=>x.own%4);
  if(oth) L=[];
  if(!L.length) return fail(`「${A.title}」에서 ${oth?org+'의 ':''}연임을 정한 문장을 찾지 못했습니다. 조 번호를 적어 다시 요청하세요.`);
  if(L.length>1) return fail(`연임을 정한 곳이 여럿이라(${L.slice(0,5).map(x=>`${raLbl(x.a.no)}(${x.a.title})`).join(', ')}) 고치지 않았습니다. 조 번호를 함께 적어 다시 요청하세요.`);
  const x=L[0]; if(x.v===n) return Object.assign(fail(`${raLbl(x.a.no)}의 연임 횟수는 이미 ${n}회입니다.`),{same:true});
  let c=A.changes.find(y=>y.no===x.a.no); if(!c){ A.sel[x.a.no]=true; c={type:'modify',no:x.a.no,title:x.a.title,body:x.a.body,why:''}; A.changes.push(c); A.changes.sort((p,q)=>raCmp(p.no,q.no)); }
  const nw=/^\d/.test(x.w)?String(n):Object.keys(RA_NUMK).find(k=>RA_NUMK[k]===n)||String(n);
  c.body=c.body.slice(0,x.at)+(x.w?nw+c.body.slice(x.at+x.w.length):`${n}회에 한하여 `+c.body.slice(x.at)); c.why=c.why||'지시문대로 연임 횟수 변경';
  const say=x.w?`연임 횟수를 ${x.v}회에서 ${n}회로`:`횟수 제한이 없던 연임을 ${n}회로`;
  A.valNote=`지시문대로 ${raLbl(x.a.no)}의 ${say} ${x.w?'바꿨습니다':'제한했습니다'}.`; if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose)) A.purpose=`${say} ${x.w?'조정':'제한'}하려는 것임.`;
  return {n:1,notes:[`${raLbl(x.a.no)} 연임 ${x.w?x.v+'회 → ':''}${n}회`]};
}
// “유연근무 조항 삭제” — 조 제목이 그 말인 조가 하나뿐이면 그 조를 지운다. 조 순서를 옮기라는 지시는 까닭을 알린다
function raTopicDelApply(A, t){
  const s=String(t||''), fail=x=>{ A.valNote=x; return {n:0,notes:[],delMiss:x}; }; if(!_raArts) return null;
  if(/제?\s*\d+\s*조\S*\s+제?\s*\d+\s*조\S*\s*(?:다음|뒤|앞)(?:으로|에|로)?\s*(?:옮|이동)/.test(s)) return fail('조를 옮기면 뒤따르는 조 번호와 이를 인용하는 곳이 모두 바뀌므로 자동으로 하지 않습니다. 옮길 자리에 새 조를 신설하고 원래 조를 삭제하는 방법으로 다시 요청하세요.');
  const m=s.match(/(?:^|\s|」)([가-힣A-Za-z0-9·]{2,14}(?:\s[가-힣A-Za-z0-9·]{2,14})?)\s*(?:에\s*(?:관한|대한)|관련)?\s*(?:조항|조문)(?:을|를|은|는)?\s*(?:모두\s*|전부\s*)?(?:삭제|폐지|없애|빼)/); if(!m||/제?\s*\d+\s*조/.test(s)) return null;
  const w=m[1].split(/\s+/).filter(x=>!/(?:규정|규칙|지침|세칙|요령|정관|강령)(?:에서|의|에)?$/.test(x)).join(' '), nk=x=>String(x||'').replace(/[\s·ㆍ]+/g,''); if(nk(w).length<2) return null;
  const live=raArr(_raArts.articles).filter(a=>!a.deleted), T=live.filter(a=>nk(a.title).includes(nk(w))), ex=T.filter(a=>nk(a.title)===nk(w)), H=ex.length===1?ex:T, nm=L=>L.slice(0,6).map(a=>`${raLbl(a.no)}(${a.title})`).join(', ');
  if(H.length===1) return raRuleApply1(A,`${raLbl(H[0].no)} 삭제`);
  if(H.length) return fail(`제목에 “${w}”${raJosa(w,['이','가'])} 든 조가 여럿입니다: ${nm(H)}. 지울 조 번호를 적어 다시 요청하세요.`);
  const B=live.filter(a=>nk(a.body).includes(nk(w)));
  return fail(`「${A.title}」에 “${w}”${raJosa(w,['을','를'])} 제목으로 한 조가 없습니다.`+(B.length?` 본문에 그 말이 나오는 조: ${nm(B)}. 지울 조·항 번호를 적어 다시 요청하세요.`:' 다른 이름으로 정했을 수 있으니 조 번호를 확인하세요.'));
}
// 정족수 지시 — “의결정족수를 3분의 2 이상으로”·“과반수 출석을 3분의 2 출석으로”. 개의(출석)와 의결(찬성)을 가려 읽는다.
const RA_QV='과반수|전원|\\d+\\s*분의\\s*\\d+(?:\\s*이상)?';
function raQuorumReq(t){
  const s=String(t||''); if(!/정족수|과반수|출석|찬성/.test(s)||(/구성/.test(s)&&!/정족수|출석|찬성/.test(s))) return null;   // “외부위원 과반수로 구성”은 정족수가 아니다
  const fr=s.match(new RegExp(`(${RA_QV})(?:의)?\\s*(출석|찬성)?\\s*(?:을|를|에서|인\\s*것을)\\s`)), rest=fr?s.slice(fr.index+fr[0].length):s;
  const it=[...rest.matchAll(new RegExp(`(${RA_QV})(?:의)?\\s*(출석|찬성)?`,'g'))], z=it[it.length-1]; if(!z||it.length>2) return null;
  if(!/^\s*(?:으로|로)(?![가-힣])/.test(rest.slice(z.index+z[0].length))) return null;
  const kd=/의결|찬성|가결|출석\s*(?:위원|이사|인원)/.test(s)?'찬성':/개의|개회|의사\s*정족수|성립|출석/.test(s)?'출석':'';
  const nv=v=>/분의/.test(v)?v.replace(/\s*분의\s*/,'분의 ').replace(/\s*이상$/,'')+' 이상':v;
  if(it.length===2&&(!it[0][2]||!it[1][2]||it[0][2]===it[1][2])) return null;
  return {old:fr?nv(fr[1]):'', items:it.map(m=>({v:nv(m[1]), kind:m[2]||(fr&&fr[2])||kd, base:(rest.slice(0,m.index).match(/(재적|출석)\s*(?:위원|이사|인원)(?:의)?\s*$/)||[])[1]||''})), org:(s.match(/[가-힣]*(?:위원회|이사회|심의회|협의회)/)||[''])[0]};
}
function raQuorumApply(A, t){
  const q=raQuorumReq(t); if(!q||!_raArts) return null; const named=raNamedArts(t), KN={'출석':'개의(출석)','찬성':'의결(찬성)'};
  const nk=x=>String(x||'').replace(/\s+/g,''), inReg=q.org&&nk(A.title).includes(nk(q.org)), hits=[];
  raArr(_raArts.articles).filter(a=>!a.deleted&&(!named.length||named.includes(a.no))).forEach(a=>{ const c=A.changes.find(x=>x.no===a.no); if(c&&c.type==='delete') return;
    raUnits(c?c.body:a.body).forEach((u,k)=>{ const re=/(과반수|전원|\d+\s*분의\s*\d+(?:\s*이상)?)((?:의|이|가)?\s*)(출석|찬성)/g; let m;
      while((m=re.exec(u.text))) hits.push({a,k,at:m.index,len:m[1].length,cur:m[1].replace(/\s*분의\s*/,'분의 ').replace(/\s*이상$/,' 이상'),kind:m[3],lb:`${raLbl(a.no)}${u.h?`제${u.h}항`:''}`,base:u.text.slice(0,m.index).match(/(재적|출석)(\s*(?:위원|이사|인원)(?:의)?\s*)$/), own:!q.org?0:nk((a.chapter||'')+a.title).includes(nk(q.org))?2:nk(a.body).includes(nk(q.org))?1:0}); }); });
  const fail=x=>{ A.valNote=x; return {n:0,notes:[],delMiss:x}; }, show=xs=>[...new Set(xs.map(x=>`${x.lb} ${KN[x.kind]} ${x.cur}`))].slice(0,6).join(' / ');
  if(!hits.length) return /정족수/.test(t)?fail(`${named.length?named.map(raLbl).join('·'):`「${A.title}」`}에서 정족수(과반수·○분의 ○의 출석·찬성)를 정한 문장을 찾지 못했습니다. 정족수를 정한 ${RA_ORG.reg_word}나 조 번호를 적어 다시 요청하세요.`):null;
  const top=Math.max(0,...hits.map(x=>x.own)), gen=/^(?:위원회|심의회|협의회)$/.test(q.org);
  if(q.org&&!gen&&!inReg&&!named.length&&!top) return fail(`「${A.title}」에서 ${q.org}의 정족수를 정한 문장을 찾지 못했습니다. ${q.org}${raJosa(q.org,['을','를'])} 둔 ${RA_ORG.reg_word}나 조 번호를 적어 다시 요청하세요.`);
  const pick=[];
  for(const it of q.items){ let xs=hits.filter(x=>(!it.kind||x.kind===it.kind)&&(!q.old||x.cur===q.old));
    if(!inReg&&xs.length){ const w=Math.max(...xs.map(x=>x.own)); xs=xs.filter(x=>x.own===w); }   // 회의체 이름이 조 제목에 든 조를 먼저
    if(!xs.length) return fail(`${q.old?`현행이 ‘${q.old}’인 `:''}${it.kind?KN[it.kind]+' ':''}정족수를 찾지 못했습니다. 현행: ${show(hits)}. 바꿀 값을 확인해 다시 요청하세요.`);
    if(xs.length>1) return fail(`정족수가 여러 곳에 있어 어느 것인지 추측하지 않았습니다. 현행: ${show(xs)}. ${it.kind?'조·항 번호':'“의결정족수”나 “개의정족수”, 조 번호'}를 함께 적어 다시 요청하세요.`);
    const rb=it.base&&xs[0].base&&xs[0].base[1]!==it.base?it.base:'';
    if(xs[0].cur===it.v&&!rb) return fail(`${xs[0].lb}의 ${KN[xs[0].kind]} 정족수는 이미 ‘${it.v}’입니다.`);
    pick.push({x:xs[0],v:it.v,rb}); }
  pick.sort((a,b)=>b.x.at-a.x.at).forEach(({x,v,rb})=>{ let c=A.changes.find(y=>y.no===x.a.no);
    if(!c){ A.sel[x.a.no]=true; c={type:'modify',no:x.a.no,title:x.a.title,body:x.a.body,why:''}; A.changes.push(c); A.changes.sort((p,q)=>raCmp(p.no,q.no)); }
    const us=raUnits(c.body), u=us[x.k]; u.text=(rb?u.text.slice(0,x.at-x.base[0].length)+rb+x.base[2]:u.text.slice(0,x.at))+v+u.text.slice(x.at+x.len); c.body=us.map(y=>y.text).join('\n'); c.why=c.why||'지시문대로 정족수 변경'; });
  const say=pick.reverse().map(({x,v})=>`${x.lb}의 ${KN[x.kind]} 정족수를 ‘${x.cur}’에서 ‘${v}’${raJosa(v,['으로','로'])}`).join(', ');
  const rbs=pick.filter(y=>y.rb).map(({x,rb})=>`${KN[x.kind]}의 기준 인원도 ‘${x.base[1]}’에서 ‘${rb}’으로 바꿨습니다. `).join('');
  A.valNote=`지시문대로 ${say} 바꿨습니다. ${rbs}정관이나 상위 법령이 정한 정족수가 있으면 그보다 느슨해지지 않는지 확인하세요.`;
  if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose)) A.purpose=`${say} 조정하려는 것임.`;
  return {n:pick.length, notes:pick.map(({x,v})=>`${x.lb} ${KN[x.kind]} 정족수 ${x.cur} → ${v}`)};
}
// “직위해제 사유에 성비위를 추가해줘” — 그 사유를 호로 늘어놓은 조를 찾아 끝에 호를 하나 더한다. 문장은 짓지 않고, 낱말만 늘어놓은 목록이면 적은 말을 그대로 쓴다
function raListAddReq(t){
  const m=String(t||'').match(/(?:^|(?:규정|규칙|지침|세칙|요령|강령|정관)(?:\s*\([^)]*\))?(?:에서|의|에|상)?\s+)([가-힣·]{1,14}(?:\s[가-힣·]{1,10}){0,2}?)\s*(사유|요건|자격|대상|범위|기준|행위|항목|의무)에\s*(?:새로\s*)?([가-힣A-Za-z0-9·][가-힣A-Za-z0-9·\s]{0,28}?)(?:을|를|도)\s*(?:새로\s*|함께\s*)?(?:추가|포함|넣어|신설)/);
  if(!m||/\d+\s*조/.test(m[1])) return null; const x=m[1].trim(), k=m[2], sq=s=>s.replace(/[\s·]/g,''), last=x.split(/\s+/).pop();
  return {x, k, y:m[3].trim(), qual:x.includes(' ')?sq(x.split(/\s+/)[0]):'', loose:[sq(last)+k,sq(last)+'의'+k,sq(last)], names:[...new Set([sq(x)+k, sq(x)+'의'+k, sq(last)+k, sq(last)+'의'+k, sq(x), sq(last)])].filter(s=>s.length>=2)};
}
// 그 호 목록의 머리글이 사유·자격을 늘어놓는 글인가 — “다음 각 호의 어느 하나에 해당하는 …”(위원회 심의사항 같은 목록에 사유를 넣지 않게)
function raListHead(us, u, k){ const i=us.indexOf(u), hd=[...us.slice(0,i)].reverse().find(x=>x.lv==='h'||x.lv==='b'), s=hd?hd.text:''; if(!/각\s*호|다음|아래/.test(s)||/심의|의결\s*사항|기능|직무는|업무는/.test(s)&&!/해당|사유/.test(s)) return false; return k!=='사유'||/해당|사유|경우|때에는/.test(s); }
function raListAddApply(A, t){
  const q=raListAddReq(t); if(!q||!_raArts) return null; const sq=s=>String(s||'').replace(/[\s·]/g,'');
  const live=raArr(_raArts.articles).filter(a=>{ const U=a.deleted?[]:raUnits(a.body); return U.filter(u=>u.lv==='ho').length>1&&U.some(u=>u.lv==='ho'&&raListHead(U,u,q.k)); }); let o=null; for(const n of q.names){ const L=live.filter(a=>[n,n+'등'].includes(sq(a.title))&&(!q.qual||!q.loose.includes(n)||sq(_raArts.title+a.title+a.body).includes(q.qual)||(q.qual==='채용'&&/임용/.test(a.body)))); if(L.length===1){ o=L[0]; break; } if(L.length) return null; } if(!o) return null;
  const c0=A.changes.find(x=>x.no===o.no); if(c0&&c0.type==='delete') return null; const body=String(c0?c0.body:o.body), us=raUnits(body), f=us.find(u=>u.lv==='ho'&&raListHead(us,u,q.k)); if(!f) return null; const G=us.filter(u=>u.h===f.h&&u.lv==='ho'), z=G[G.length-1], no=o.no;
  if(G.some(u=>sq(u.text).includes(sq(q.y)))){ const u=G.find(v=>sq(v.text).includes(sq(q.y))); A.valNote=`${raLbl(no)}(${o.title}) 제${u.ho}호에 이미 “${q.y}”${raJosa(q.y,['이','가'])} 있습니다: “${u.text.split('\n')[0].slice(0,60)}”. 고칠 내용이 있으면 그 호를 짚어 다시 요청하세요.`; return {n:0,notes:[],delMiss:A.valNote,same:true}; }
  const lines=body.split('\n'), first=s=>s.split('\n')[0].trim(); let at=lines.findIndex(l=>l.trim()===first(z.text)); if(at<0) return null;
  const mark=l=>/^(?:[(（<＜〈\[][^()（）<>＜＞]{0,120}[)）>＞〉\]]\s*)*[①-⑳]/.test(l.trim()); let e=at+1; while(e<lines.length&&!mark(lines[e])&&!/^\s*\d{1,2}\.(?!\d)/.test(lines[e])) e++;
  const live0=G.filter(u=>!/^\d+\.\s*(?:삭제|$)/.test(first(u.text))), noun=live0.length>0&&live0.filter(u=>!/(?:사람|자|경우|때|것|직원|다)\s*[.]?\s*(?:[<＜(（][^>＞)）]*[>＞)）]\s*)?$/.test(u.text.trim())&&first(u.text).length<=24).length>=live0.length*0.7, etc=/^\s*\d+\.\s*(?:그\s*[밖외]|기타)/.test(z.text), k=z.ho+1, lb=`${raLbl(no)}${f.h?`제${f.h}항`:''}제${k}호`;
  lines.splice(e,0,`${k}. ${noun?q.y:`○○(${q.y}에 관한 내용을 앞의 호와 같은 꼴로 쓰세요)`}`);
  let c=c0; if(!c){ A.sel[no]=true; c={type:'modify',no,title:o.title,body:o.body,why:''}; A.changes.push(c); } c.body=lines.join('\n'); c.why=`지시문대로 ${lb} 신설`;
  A.changes=A.changes.filter(x=>x===c||x.type!=='modify'||raChanged(x)).sort((x,y)=>raCmp(x.no,y.no));
  A.valNote=`${raLbl(no)}(${o.title})의 목록 끝에 제${k}호${noun?`(${q.y})를 넣었습니다.`:`(${q.y}) 자리를 만들었습니다. 문장은 지어내지 않고 ○○으로 비워 두었으니 앞의 호와 같은 꼴로 쓰세요.`}`+(etc?` 제${z.ho}호가 “그 밖의 …” 조항이라 순서를 바꾸려면 두 호의 자리를 맞바꾸고 인용하는 곳을 확인하세요.`:'');
  A.purpose=`${raLbl(no)}(${o.title})에 ${q.y}${raJosa(q.y,['을','를'])} 추가하려는 것임.`;
  return noun?{n:1,notes:[`${lb} 신설`]}:{n:1,ins:no,insLb:lb,title:q.y,notes:[`${lb} 신설 칸`]};
}
// “제3항을 제2항으로” — 앞 항을 지운 뒤 번호를 당긴다. 그 조 안에서만 바꾸고 다른 조의 인용은 건드리지 않는다
function raRenumApply(A, t){
  const m=String(t||'').match(/(?<![“"'‘])제\s*(\d+)\s*(항|호)(?:을|를|은|는)\s*(?:각각\s*)?제\s*(\d+)\s*\2(?:으로|로)/); if(!m) return null;
  const a=+m[1], k=m[2], b=+m[3], no0=(raNamedArts(t)[0]||''), gone=k==='항'?new RegExp(`^${RA_HANG[b-1]}\\s*삭제`,'m'):new RegExp(`^\\s*${b}\\.\\s*삭제`,'m'), D=A.changes.filter(c=>c.type==='modify'&&gone.test(c.body)), no=no0||(D.length===1?D[0].no:''), stop=s=>{ A.valNote=s; return {n:0,notes:[],delMiss:s}; };
  if(!no) return stop(`어느 조의 제${a}${k}인지 정하지 못해 번호를 바꾸지 않았습니다. “제○조제${a}${k}을 제${b}${k}으로”처럼 조 번호를 함께 적으세요.`.replace(/항을/g,'항을').replace(/호을/g,'호를').replace(/호으로/g,'호로'));
  const o=raOld(no), lb=raLbl(no); let c=A.changes.find(x=>x.no===no); if(!o||o.deleted||(c&&c.type==='delete')) return stop(`${lb}${raJosa(lb,['은','는'])} 현행 내규에 없거나 삭제된 조라 번호를 바꾸지 않았습니다.`);
  const mk=k==='항'?l=>{ const x=l.match(/^(\s*)([①-⑳])/); return x?RA_HANG.indexOf(x[2])+1:0; }:l=>{ const x=l.match(/^\s*(\d{1,2})\.(?!\d)/); return x?+x[1]:0; };
  let L=String(c?c.body:o.body).split('\n'); const nums=L.map(mk), ai=nums.indexOf(a), bi=nums.indexOf(b);
  if(k==='호'&&nums.filter(x=>x===1).length>1) return stop(`${lb}에는 호 목록이 여러 개라 번호를 자동으로 바꾸지 않았습니다. 아래 칸에서 직접 고치세요.`);
  if(ai<0) return stop(`${lb}에는 제${a}${k}${k==='항'?'이':'가'} 없어 번호를 바꾸지 않았습니다.`);
  if(a<b||(bi>=0&&!/^\s*(?:[①-⑳]|\d{1,2}\.)\s*(?:<?\s*)?삭제/.test(L[bi]))||nums.some(x=>x>b&&x<a)) return stop(`${lb}의 제${b}${k} 자리가 비어 있지 않아 번호를 바꾸지 않았습니다. 앞 ${k}을 먼저 지우거나 아래 칸에서 직접 고치세요.`.replace('호을','호를'));
  const d=a-b; L=L.map((l,i)=>{ const x=nums[i]; return x<a||i<ai?l:k==='항'?l.replace(/[①-⑳]/,RA_HANG[x-d-1]):l.replace(/\d{1,2}/,String(x-d)); }); if(bi>=0) L.splice(bi,1);
  if(!c){ A.sel[no]=true; c={type:'modify',no,title:o.title,body:o.body,why:''}; A.changes.push(c); A.changes.sort((x,y)=>raCmp(x.no,y.no)); } c.body=L.join('\n'); c.why=c.why||`지시문대로 제${a}${k} 번호 정리`;
  const more=nums.filter(x=>x>a).length; A.valNote=`${lb}의 제${a}${k}${more?'부터 뒤의 번호를':'의 번호를'} ${d===1?'하나':d+'개'}씩 당겼습니다. 이 ${k}${k==='항'?'들을':'들을'} 인용하는 다른 조·별표는 바꾸지 않았으니 확인하세요.`;
  return {n:1,notes:[`${lb} 제${a}${k} → 제${b}${k}`]};
}
// “위원장을 부원장에서 외부위원으로 바꿔줘” — 위원장을 정한 문장의 “부원장”만 바꾼다(“위원장”이라는 낱말은 그대로)
function raWhoReq(t){
  const m=String(t||'').match(/([가-힣A-Za-z·]{2,16})(?:을|를)\s+[“"'「]?([가-힣A-Za-z·]{2,20}?)[”"'」]?에서\s+[“"'「]?([가-힣A-Za-z·]{2,20}?)[”"'」]?(?:으로|로)\s*[가-힣\s]{0,14}?(?:바꾸|바꿔|변경|교체|고치|고쳐|조정|상향|하향)/);
  const w=m&&String(t).slice(0,m.index).match(/([가-힣]{2,12}(?:위원회|심의회|협의회|이사회|조정단|평가단))(?:의)?\s*$/);
  return m&&m[2]!==m[3]&&!/(?:명칭|이름|용어|표현|표기|부서명|조직명|기관명|직위명|직위|직책|직명)$/.test(m[1])?{x:m[1],a:m[2],b:m[3],of:w?w[1]:''}:null;
}
function raWhoApply(A, t){
  const q=raWhoReq(t); if(!q||!_raArts) return null; const esc=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'), jo=s=>raJosa(s,['은','는']);
  const re=new RegExp(`(?<![가-힣])${esc(q.x)}(?:은|는|을|를|이|가|의|에|에게)?(?![가-힣])[^.\\n]{0,40}?(?<![가-힣])(${esc(q.a)})(?=${RA_JOSA_ALT}|이\\s*되|[\\s,.)]|$)`), H=[];
  raArr(_raArts.articles).filter(a=>!a.deleted).forEach(a=>{ const c=A.changes.find(x=>x.no===a.no); if(c&&c.type==='delete') return; const body=String(c?c.body:a.body), m=body.match(re); if(m) H.push({a,c,body,at:m.index+m[0].length-q.a.length}); });
  if(!H.length){ const any=raArr(_raArts.articles).filter(a=>!a.deleted&&String(a.body).includes(q.x)); A.valNote=`「${A.title}」에 “${q.x}”${raJosa(q.x,['을','를'])} “${q.a}”${raJosa(q.a,['으로','로'])} 정한 문장이 없어 바꾸지 않았습니다.${any.length?` “${q.x}”${jo(q.x)} ${any.slice(0,4).map(a=>`${raLbl(a.no)}(${a.title})`).join(', ')}${any.length>4?' 등':''}에 있습니다.`:''} 내규 이름이나 조 번호를 함께 적어 다시 요청하세요.`; return {n:0,notes:[],delMiss:A.valNote}; }
  const S=H.filter(h=>new RegExp(`제?\\s*${h.a.no.replace('의','\\s*조\\s*의\\s*')}${h.a.no.includes('의')?'':'\\s*조(?!\\s*의\\s*\\d)'}`).test(t)); let L=S.length?S:H;
  if(L.length>1&&q.of){ const sq=s=>String(s||'').replace(/\s+/g,''), T=sq(q.of), own=L.filter(h=>sq(h.a.title).includes(T)||new RegExp(`${T}(?:\\([^)]*\\))?(?:\\([^)]*\\))?(?:을|를)[^.\\n]{0,12}(?:둔|설치|구성|운영)`).test(sq(h.a.body))||new RegExp(`${T}(?:은|는|의)[^.]{0,12}위원장`).test(sq(h.a.body)));   // “징계위원회 위원장” — 그 위원회를 두는 조
    if(own.length) L=own; else return {n:0,notes:[],delMiss:(A.valNote=`「${A.title}」에서 “${q.of}”${raJosa(q.of,['을','를'])} 구성하는 조를 가리지 못했습니다. “${q.x}”${raJosa(q.x,['을','를'])} “${q.a}”${raJosa(q.a,['으로','로'])} 정한 곳은 ${L.slice(0,5).map(h=>`${raLbl(h.a.no)}(${h.a.title})`).join(', ')}입니다. 조 번호를 적어 다시 요청하세요.`)}; }
  if(L.length>1){ A.valNote=`“${q.x}”${raJosa(q.x,['을','를'])} “${q.a}”${raJosa(q.a,['으로','로'])} 정한 곳이 ${L.slice(0,5).map(h=>`${raLbl(h.a.no)}(${h.a.title})`).join(', ')}${L.length>5?` 등 ${L.length}곳`:''}입니다. 어느 조인지 적어 다시 요청하세요.`; return {n:0,notes:[],delMiss:A.valNote}; }
  const h=L[0], o=h.a; let c=h.c; const tail=raRepJosa(h.body.slice(h.at,h.at+q.a.length+4),q.a,q.b); if(!tail.n) return null;
  const nb=h.body.slice(0,h.at)+tail.s+h.body.slice(h.at+q.a.length+4);
  if(!c){ A.sel[o.no]=true; c={type:'modify',no:o.no,title:o.title,body:o.body,why:''}; A.changes.push(c); } c.body=nb; c.why=`지시문대로 ${q.x}: ${q.a} → ${q.b}`; A.changes.sort((x,y)=>raCmp(x.no,y.no));
  A.valNote=`${raLbl(o.no)}(${o.title})에서 ${q.x}${raJosa(q.x,['을','를'])} 정한 “${q.a}”만 “${q.b}”${raJosa(q.b,['으로','로'])} 바꿨습니다.${(o.body.split(q.a).length>2)?` 같은 조의 다른 “${q.a}”${jo(q.a)} 그대로 두었으니 함께 바꿀지 확인하세요.`:''}`;
  A.purpose=`${q.x}${raJosa(q.x,['을','를'])} ${q.a}에서 ${q.b}${raJosa(q.b,['으로','로'])} 바꾸려는 것임.`;
  return {n:1,notes:[`${raLbl(o.no)} ${q.x} ${q.a} → ${q.b}`]};
}
// 내용을 적지 않은 항 신설 — 맨 뒤에 ○○으로 빈 자리만 만든다
function raUnitInsBlank(A, no, what){
  const o=raOld(no); if(!o||o.deleted) return null; const n=Math.max(1,...raUnits(o.body).map(u=>u.h))+1; if(n>20) return null;
  const r=raUnitInsApply(A,`${raLbl(no)}제${n}항 신설: ○○(${what?what+'에 관한 ':''}내용을 쓰세요)`); if(!r||!r.n) return r;
  A.valNote=`${raLbl(no)}에 제${n}항${what?`(${what})`:''} 자리를 만들었습니다. 내용은 지어내지 않고 ○○으로 비워 두었으니 개정안 칸에 쓰세요.`; A.purpose=`${raLbl(no)}(${o.title})에 ${what?what+'에 관한 항':`제${n}항`}을 신설하려는 것임.`;
  return Object.assign(r,{ins:no,insLb:`${raLbl(no)}제${n}항`,title:what});
}
function raUnitInsApply(A, t){
  const ga=String(t||'').match(/제?\s*(\d+)\s*조(?:\s*의\s*(\d+))?\s*(?:에|의)?\s[^:：\n]*?항(?:을|를)?\s*(?:새로\s*|하나\s*)?(?:신설|추가|넣어|만들어)/), gn=ga?ga[1]+(ga[2]?`의${ga[2]}`:''):'', go=ga?raOld(gn):null;
  if(ga&&(!go||go.deleted)){ A.valNote=`${raLbl(gn)}${raJosa(raLbl(gn),['은','는'])} 현행 「${A.title}」에 ${go?'삭제된 자리로만 남아 있어':'없는 조라'} 항을 넣지 않았습니다. 조 번호를 확인하거나, 새 조로 만들려면 “○○ 조항을 신설해줘”로 다시 요청하세요.`; return {n:0,notes:[],delMiss:A.valNote}; }
  const bl=String(t||'').match(/제?\s*(\d+)\s*조(?:\s*의\s*(\d+))?\s*에\s*(?:새\s*|새로운\s*)?항(?:을|를)?\s*(?:새로\s*|하나\s*)?(?:신설|추가|만들어)\s*(?:해)?\s*(?:줘요?|주세요|주십시오|한다)?\s*[.!]*\s*$/);
  if(bl) return raUnitInsBlank(A,bl[1]+(bl[2]?`의${bl[2]}`:''),'');         // “제5조에 항을 추가해줘” — 무엇을 넣을지도 적지 않은 지시
  const e=String(t||'').match(/제?\s*(\d+)\s*조(?:\s*의\s*(\d+))?\s*(?:에|의)\s+([가-힣A-Za-z0-9·][가-힣A-Za-z0-9·\s]{1,24}?)\s*(?:에\s*(?:관한|대한)|관련)?\s*항(?:을|를)?\s*(?:새로\s*|하나\s*)?(?:신설|추가|넣어|만들어)[^:：\n]*$/);
  if(e&&!/^(?:새|새로운|다음|제\s*\d+)$/.test(e[3].trim())){                 // “제17조에 연차 저축 항을 추가해줘” — 내용은 쓰지 않고 자리만 만든다
    return raUnitInsBlank(A,e[1]+(e[2]?`의${e[2]}`:''),e[3].trim()); }
  const m=String(t||'').match(/제?\s*(\d+)\s*조(?:\s*의\s*(\d+))?\s*(?:에|의)?\s*(?:제\s*(\d+)\s*항|(?:다음\s*)?(?:새\s*|새로운\s*)?항)\s*(?:을|를)?\s*(?:새로\s*|하나\s*)?(?:신설|추가)(?:하고|하여|해\s*줘|해\s*주세요|한다)?\s*(?:[:：,.\n]|\s-)\s*([\s\S]{6,})$/);
  if(!m) return null; const no=m[1]+(m[2]?`의${m[2]}`:''), o=raOld(no); if(!o||o.deleted) return null;
  let c=A.changes.find(x=>x.no===no); if(c&&c.type==='delete') return null; const body=c?c.body:o.body, txt=m[4].trim().replace(/^[①-⑳]\s*/,'').replace(/^[“"]([\s\S]*)[”"]$/,'$1').trim();
  const us=raUnits(body), last=Math.max(0,...us.map(u=>u.h)), want=+(m[3]||0)||(last||1)+1; if(want>20) return null;
  if(want!==(last||1)+1){ const lb=`${raLbl(no)}제${want}항`;
    A.valNote=want<=last?`${lb}은 이미 있습니다. 사이에 끼우면 뒤 항의 번호와 이를 인용하는 곳이 함께 바뀌므로 자동으로 넣지 않았습니다. 맨 뒤(제${last+1}항)로 신설하거나 아래 칸에서 직접 넣으세요.`:`${raLbl(no)}에는 항이 ${last||1}개라 ${lb}을 만들 수 없습니다. 제${(last||1)+1}항으로 다시 요청하세요.`;
    return {n:0, notes:[], delMiss:A.valNote}; }
  if(!c){ A.sel[no]=true; c={type:'modify',no,title:o.title,body:o.body,why:''}; A.changes.push(c); A.changes.sort((x,y)=>raCmp(x.no,y.no)); }
  c.body=(last?body:`${RA_HANG[0]} ${body.trim()}`).replace(/\s+$/,'')+`\n${RA_HANG[want-1]} ${txt}`; c.why=c.why||`지시문대로 제${want}항 신설`;
  A.valNote=`지시문대로 ${raLbl(no)}에 제${want}항을 신설했습니다.`+(last?'':' 항이 없던 조라 현행 본문은 제1항이 됩니다. 이 조를 인용하는 곳을 확인하세요.');
  if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose)) A.purpose=`${raLbl(no)}(${o.title})에 제${want}항을 신설하려는 것임.`;
  return {n:1, notes:[`${raLbl(no)} 제${want}항 신설`]};
}
// 지시문이 짚은 자리(조·항·호)의 단위 → {no,o,c(카드 또는 없음),us(단위 목록),k(그 단위의 순번),lb}
function raSpot(A, a, b, h, ho){
  const no=b?`${a}의${b}`:a, o=raOld(no); if(!o||o.deleted) return null; const c=A.changes.find(x=>x.no===no); if(c&&c.type==='delete') return null;
  const us=raUnits(c?c.body:o.body), hn=+(h||0), hon=+(ho||0), hs=[...new Set(us.map(u=>u.h))];
  const lb=`${raLbl(no)}${hn?`제${hn}항`:''}${hon?`제${hon}호`:''}`;
  let k=hon?us.findIndex(u=>u.ho===hon&&u.lv==='ho'&&(hn?u.h===hn:hs.filter(Boolean).length<2)):hn?us.findIndex(u=>u.h===hn&&u.lv==='h'):hs.length===1?0:-1;
  return {no,o,c,us,k,lb,many:!hn&&hs.length>1};
}
function raSpotPut(A, s, why){ const nb=s.us.map(u=>u.text).join('\n'); let c=s.c;
  if(!c){ A.sel[s.no]=true; c={type:'modify',no:s.no,title:s.o.title,body:s.o.body,why:''}; A.changes.push(c); A.changes.sort((x,y)=>raCmp(x.no,y.no)); }
  c.body=nb; c.why=c.why||why; }
const RA_SPOT='제?\\s*(\\d+)\\s*조(?:\\s*의\\s*(\\d+))?\\s*(?:의\\s*)?(?:제?\\s*(\\d{1,2})\\s*항)?\\s*(?:의\\s*)?(?:제?\\s*(\\d{1,2})\\s*호)?';
// “제8조제1항 단서 삭제”·“제22조제1항에 단서 추가: 다만, …”
function raProvisoApply(A, t){
  const s0=String(t||''), md=s0.match(new RegExp(RA_SPOT+'\\s*(?:의\\s*)?단서\\s*(?:조항|규정|부분)?\\s*(?:을|를|은|는)?\\s*(?:삭제|폐지)')), ma=md?null:s0.match(new RegExp(RA_SPOT+'\\s*(?:에|의)?\\s*(?:다음\\s*)?단서\\s*(?:조항)?\\s*(?:을|를)?\\s*(?:신설|추가)[^:：\\n]{0,12}[:：]\\s*([\\s\\S]{6,})$'));
  const m=md||ma; if(!m) return null; const s=raSpot(A,m[1],m[2],m[3],m[4]); if(!s) return null;
  if(s.k<0){ A.valNote=s.many?`${s.lb}에는 항이 여럿이라 어느 항의 단서인지 정하지 않았습니다. 항 번호를 함께 적어 다시 요청하세요(예: “${s.lb}제1항 단서 …”).`:`${s.lb}${raJosa(s.lb,['을','를'])} 찾지 못했습니다. 항·호 번호를 확인하세요.`; return {n:0,notes:[],delMiss:A.valNote}; }
  const u=s.us[s.k], has=u.text.match(/(\s|^)(?:다만|단),?\s[^\n]*?(?:다|함|음|것)\s*\.(?=\s|$|[<＜(（\[])/);
  if(md){ if(!has){ A.valNote=`${s.lb}에는 단서(“다만, …”)가 없습니다. 항 번호를 확인하세요.`; return {n:0,notes:[],delMiss:A.valNote}; }
    u.text=(u.text.slice(0,has.index)+u.text.slice(has.index+has[0].length)).replace(/[ \t]+$/,''); raSpotPut(A,s,`지시문대로 ${s.lb} 단서 삭제`); }
  else { if(has){ A.valNote=`${s.lb}에는 이미 단서가 있습니다(“${has[0].trim().slice(0,40)}…”). 두 단서를 어떻게 합칠지 정해 아래 칸에서 고치세요.`; return {n:0,notes:[],delMiss:A.valNote}; }
    const x=m[5].trim().replace(/^[“"]([\s\S]*)[”"]$/,'$1').trim(), L=u.text.split('\n'); L[0]=L[0].replace(/\s+$/,'')+' '+(/^(?:다만|단)[, ]/.test(x)?x:'다만, '+x); u.text=L.join('\n'); raSpotPut(A,s,`지시문대로 ${s.lb} 단서 신설`); }
  const w=md?'삭제':'신설'; A.valNote=`지시문대로 ${s.lb}의 단서를 ${w}했습니다. 맞는지 확인하세요.`;
  if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose)) A.purpose=`${s.lb}의 단서를 ${w}하려는 것임.`;
  return {n:1, notes:[`${s.lb} 단서 ${w}`]};
}
// “제27조제1항제2호를 ‘징계처분 기간 중에 있는 자’로 한다”·“제5조제2항을 다음과 같이 한다: …” — 적어 준 글로 그 항·호를 바꾼다
function raUnitSetApply(A, t){
  const s0=String(t||''), m=s0.match(new RegExp(RA_SPOT+'\\s*(?:을|를)\\s*(?:[“"‘\'「]([^\\n]{4,}?)[”"’\'」]\\s*(?:으로|로)\\s*(?:한다|하|바꾸|바꿔|변경|고치|고쳐|수정|개정)|다음과\\s*같이\\s*(?:한다|하|바꾸|바꿔|변경|고치|고쳐|수정|개정)[^:：\\n]{0,8}[:：]?\\s*([\\s\\S]{4,})$)'));
  if(!m||(!m[3]&&!m[4])) return null; const s=raSpot(A,m[1],m[2],m[3],m[4]); if(!s) return null;
  if(s.k<0){ A.valNote=`${s.lb}${raJosa(s.lb,['을','를'])} 찾지 못했습니다. 항·호 번호를 확인하세요.`; return {n:0,notes:[],delMiss:A.valNote}; }
  const u=s.us[s.k], mk=(u.text.match(u.lv==='ho'?/^\d{1,2}\./:/[①-⑳㉑-㉟㊱-㊿]/)||[''])[0], x=(m[5]||m[6]).trim().replace(/^(?:[①-⑳㉑-㉟㊱-㊿]|\d{1,2}\.)\s*/,'');
  const kids=u.lv==='h'?s.us.filter(y=>y!==u&&y.h===u.h).length:s.us.filter(y=>y!==u&&y.lv==='mk'&&y.h===u.h&&y.ho===u.ho).length;
  u.text=`${mk} ${x}`.trim(); raSpotPut(A,s,`지시문대로 ${s.lb} 개정`);
  A.valNote=`지시문대로 ${s.lb}${raJosa(s.lb,['을','를'])} 적어 준 글로 바꿨습니다.`+(kids?` 딸린 호·목 ${kids}개는 그대로 두었으니 문장과 이어지는지 확인하세요.`:'');
  if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose)) A.purpose=`${s.lb}의 내용을 고치려는 것임.`;
  return {n:1, notes:[`${s.lb} 개정`]};
}
function raInsReq(t){
  const rv=String(t||'').match(/(?:에|에서|규정|규칙|지침|세칙|요령)\s+([가-힣A-Za-z0-9·][가-힣A-Za-z0-9· ]{0,24}?)\s*(?:에\s*(?:관한|대한)|관련)?\s*(?:조항|조문)(?:을|를)?\s*제?\s*(\d+)\s*조(?:\s*의\s*(\d+))?\s*(?:의\s*)?(?:바로\s*)?(?:뒤|다음|아래)\s*(?:에|으로|로)?\s*(?:새로\s*)?(?:신설|추가|삽입|넣어|만들어)/);
  if(rv) return {base:+rv[2], sub:+(rv[3]||0), title:rv[1].trim()};
  const m=String(t||'').match(/제?\s*(\d+)\s*조(?:\s*의\s*(\d+))?\s*(?:의\s*)?(?:바로\s*)?(?:뒤|다음|아래)\s*(?:에|으로|로)?\s+(?:[“"‘'「]?)([가-힣A-Za-z0-9·][가-힣A-Za-z0-9· ]{0,24}?)[”"’'」]?\s*(?:에\s*(?:관한|대한)|관련|근거)?\s*(?:조항|조문|규정|조)?(?:을|를)?\s*(?:새로\s*|하나\s*)?(?:신설|추가|삽입|넣어|만들어)/);
  if(!m) return null; const title=m[3].trim(); if(/^(?:새|새로운|신설|조|조항|조문|규정|하나)$/.test(title)) return {base:+m[1],sub:+(m[2]||0),title:''};
  return {base:+m[1], sub:+(m[2]||0), title};
}
function raInsNo(base, sub, used){ let k=Math.max(2,sub+1); while(used.has(`${base}의${k}`)) k++; return `${base}의${k}`; }
function raInsApply(A, q){
  const at=q.sub?`${q.base}의${q.sub}`:String(q.base), o=raOld(at); if(!o) return null;
  const no=raInsNo(q.base, q.sub, new Set([..._raArts.articles.map(a=>a.no),...A.changes.map(c=>c.no)]));
  A.changes.push({type:'insert',no,title:q.title,body:'',why:`${raLbl(at)}(${o.title}) 다음에 신설`}); A.changes.sort((x,y)=>raCmp(x.no,y.no));
  A.valNote=`${raLbl(at)} 다음에 ${raLbl(no)}${q.title?`(${q.title})`:''} 칸을 만들었습니다. 조문 내용은 지어내지 않고 비워 두었으니 개정안 칸에 쓰세요.`;
  if(q.title&&(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose))) A.purpose=`${q.title}에 관한 사항을 신설하려는 것임.`;
  return {n:1, ins:no, title:q.title, notes:[`${raLbl(no)}${q.title?`(${q.title})`:''} 신설 칸`]};
}
// “복무규정에 난임치료휴가를 신설해줘” — ‘조항’이라 하지 않아도 내규에 넣으라는 말. 항·호·별표를 넣는 말과 “징계사유에 …을 추가”(있는 목록에 더하기)는 새 조가 아니다
function raNewArtSaid(t){
  const m=String(t||'').match(/(?:규정|규칙|지침|세칙|요령|정관|강령)(?:\s*\([^)]*\))?\s*(?:에|에다)\s+([가-힣A-Za-z0-9·][가-힣A-Za-z0-9·\s]{1,28}?)(?:을|를)\s*(?:새로\s*)?(?:신설|추가|넣어|도입)/)||String(t||'').match(/^\s*(?:우리\s*(?:기관|회사)에?\s*)?([가-힣A-Za-z0-9·][가-힣A-Za-z0-9·\s]{1,24}?(?:제도|휴가|휴직|근무제|수당))(?:을|를)\s*(?:새로\s*)?(?:신설|도입)/);
  return m&&!/(?:항|호|목|단서|별표|서식|별지|부칙|조)$|에\s|\d/.test(m[1].trim())&&!raVqReq(t)&&!raRepReq(t)?m:null; }
// 새 조를 넣을 자리 — 이름이 비슷한 조 다음, 없으면 끝말(‘휴가’·‘근무’)이 같은 조 다음, 그것도 없으면 맨 뒤(끝의 세부사항·준용 조보다는 앞)
function raNewArtAt(title, live){
  const sq=s=>String(s||'').replace(/\s+/g,''), T=sq(title), ws=title.split(/\s+/).filter(w=>w.length>=3&&!/^(?:직원|임직원)/.test(w));
  let near=live.filter(a=>sq(a.title).includes(T)||ws.some(w=>sq(a.title).includes(w))); if(near.length) return {b:near[near.length-1],near};
  const tail=T.slice(-2); if(T.length>=4&&!/^(?:제도|금지|의무|사용|신청|지급|관리|운영|기준|절차|방법|제한|사항|처리|보호|지원)$/.test(tail)){ near=live.filter(a=>sq(a.title).endsWith(tail)); if(near.length) return {b:near[near.length-1],near,tail}; }
  let i=live.length-1; while(i>0&&/세부|시행세칙|위임|준용|보칙|시행규칙|별도로|운영세칙/.test(sq(live[i].title))) i--;
  return i<live.length-1?{b:live[i],near:[],before:live[i+1]}:{b:null,near:[]};
}
// 위치를 적지 않은 “육아기 근로시간 단축 조항 신설” — 제목이 비슷한 조가 있으면 그 다음, 없으면 맨 뒤에 빈 칸을 만든다
function raNewArtApply(A, t){
  if(/제?\s*\d+\s*조/.test(t)) return null;
  const m=String(t||'').match(/(?:^|(?:규정|규칙|지침|세칙|요령|정관|기준|강령)(?:\s*\([^)]*\))?\s*(?:에|에다|의|에서)?\s+)([가-힣A-Za-z0-9·][가-힣A-Za-z0-9·\s]{1,28}?)\s*(?:에\s*(?:관한|대한)|관련)?\s*(?:조항|조문)(?:을|를)?\s*(?:새로\s*|하나\s*)?(?:신설|추가|만들어|넣어)/)||raNewArtSaid(t); if(!m) return null;
  const title=m[1].replace(/^.*(?:규정|규칙|지침|세칙|요령|정관|기준|강령)\s*(?:에|에다|의|에서)\s+/,'').trim(), sq=s=>String(s||'').replace(/\s+/g,''), live=_raArts.articles.filter(a=>!a.deleted); if(!title||/^(?:새|새로운|신규|관련|해당)$/.test(title)||!live.length) return null;
  const at=raNewArtAt(title,live), near=at.near, used=new Set([..._raArts.articles.map(a=>a.no),...A.changes.map(c=>c.no)]);
  const b=at.b, last=Math.max(..._raArts.articles.map(a=>raKey(a.no)[0])), k=b?raKey(b.no):null; let no=b?raInsNo(k[0],k[1]||0,used):String(last+1); while(used.has(no)) no=String(+no+1);
  const pv=b?live.filter(a=>raCmp(a.no,no)<0).pop()||b:null;                    // 가지 조(제25조의3·의4)가 이미 있으면 그 뒤가 실제 자리다
  A.changes.push({type:'insert',no,title,body:'',why:pv?`${raLbl(pv.no)}(${pv.title}) 다음에 신설`:'맨 뒤에 신설'}); A.changes.sort((x,y)=>raCmp(x.no,y.no));
  A.valNote=(at.before?`넣을 자리를 적지 않아 끝의 ${raLbl(at.before.no)}(${at.before.title}) 앞에 `:b?`${near.slice(-3).map(a=>`${raLbl(a.no)}(${a.title})`).join(', ')}${at.tail?`에 같은 갈래(${at.tail})의 내용이`:'에 비슷한 내용이'} 있어 그 다음에 `:'넣을 자리를 적지 않아 맨 뒤에 ')+`${raLbl(no)}(${title}) 칸을 만들었습니다. 조문 내용은 지어내지 않고 비워 두었습니다. 다른 자리에 넣으려면 “제○조 다음에”를 함께 적어 다시 요청하세요.`;
  if(!String(A.purpose||'').trim()||/의 내용을 정비하려는 것임\.$/.test(A.purpose)) A.purpose=`${title}에 관한 사항을 신설하려는 것임.`;
  return {n:1, ins:no, title, notes:[`${raLbl(no)}(${title}) 신설 칸`]};
}
function raAddInsert(){
  const A=RA.amend; if(!_raArts){ _toast('먼저 내규를 불러오세요.'); return; }
  const after=prompt('어느 조 다음에 신설할까요? (예: 7 → 제7조의2로 신설)'); if(!after) return;
  const base=raKey(raNormNo(after)); if(!base[0]){ _toast('조 번호를 숫자로 입력하세요.'); return; }
  const used=new Set([..._raArts.articles.map(a=>a.no),...A.changes.map(c=>c.no)]);
  const no=raInsNo(base[0], base[1], used);
  A.changes.push({type:'insert',no,title:'',body:'',why:''}); A.changes.sort((x,y)=>raCmp(x.no,y.no)); raDirty('amend', true); _raSave(); raRerender('amend');
}
function raChangesView(){
  const A=RA.amend;
  if((A.changes.length||raArr(A.appx).length)&&!_raArts&&!A.pasted&&_raArtsErr) return raErr(`현행 조문을 불러오지 못해(${_raArtsErr}) 수정안을 현행과 비교할 수 없습니다. 내규를 다시 불러오세요.`);
  if(!A.changes.length&&!raArr(A.appx).length) return Object.keys(raMoves()).length?`<div class="ra-ok">${raIc('check')}조 번호 이동 ${Object.keys(raMoves()).length}건이 수정안으로 반영됩니다(인용 정정 포함). 확인·검토 단계의 대비표에서 보세요.</div>`:`<div class="ra-empty sm">${raIc('amend')}수정안 없음 ${raTip('위에 개정 의도를 적으면 수정안을 만듭니다. 직접 고치려면 “세부 설정·도구 → 선택 조문·별표 직접 고치기”를 누르세요.')}</div>`;
  const tl={modify:'개정',insert:'신설',delete:'삭제'};
  const nt=k=>A.changes.filter(c=>c.type===k).length;
  const sc=raAmendScale();
  return raStack([{n:nt('modify'),l:'개정',tone:'acc'},{n:nt('insert'),l:'신설',tone:'ok'},{n:nt('delete'),l:'삭제',tone:'bad'}],'수정안 구성')+
    `<div class="ra-scale"><span class="ra-scale-m">${raIc('amend')}개정 규모 ${sc.nx?`별표·서식 <b>${sc.nx}</b>건${RA_VR}`:''}조문 <b>${sc.n}</b>/${sc.total}개${sc.n||!sc.nx?` <i class="ra-scale-b"><i style="width:${Math.min(100,Math.round(sc.ratio*100))}%"></i></i> ${Math.round(sc.ratio*100)}%`:''}</span>`+
    `<span class="ra-seg sm"><button class="${A.lawStyle!=='art'?'on':''}" onclick="raSet('amend.lawStyle','fine');raRerender('amend')">바뀐 부분만</button><button class="${A.lawStyle==='art'?'on':''}" onclick="raSet('amend.lawStyle','art');raRerender('amend')">조 단위</button></span>${raTip('개정문 문형. “바뀐 부분만”은 “제5조제2항 중 “A”를 “B”로 한다.”처럼 바뀐 곳만 짚고, 고친 곳이 많은 조는 조 전체를 씁니다.')}`+
    `<label class="ra-chk"><input type="checkbox" ${A.fullRev?'checked':''} onchange="raSet('amend.fullRev',this.checked);raRerender('amend')"> 전부개정으로 쓰기</label>`+
    (sc.full&&!A.fullRev?`<span class="ra-chip warn">${raIc('info')}고친 조가 절반 이상입니다. 전부개정을 검토하세요</span>`:'')+
    (A.fullRev&&_raArts&&_raArts.has_appendix?`<span class="ra-chip">${raIc('info')}별표·서식 ${raAppxAll().length}개를 전부개정안 뒤에 붙입니다(고친 것은 고친 대로)</span>`:'')+`</div>`+
    (A.model?`<div class="ra-meta"><span class="ra-chip sem">${raIc('spark')}${_e(A.model)}</span>${raTip('AI 수정안은 반드시 검토 후 사용하세요.')}${raAiProvLine('amend')}</div>`:'')+A.changes.map((c,i)=>{
    const o=raOld(c.no);
    return raIdleWrap(!raChanged(c)&&raAnyEff()&&!c.cite, `${raLbl(c.no)}(${c.title||(o&&o.title)||''})`, `<div class="ra-chg t-${c.type}"><div class="ra-chg-h"><select class="ra-in sm" aria-label="${_e(raLbl(c.no))} 개정 유형" onchange="raChg(${i},'type',this.value)">${Object.entries(tl).map(([k,v])=>`<option value="${k}"${c.type===k?' selected':''}>${v}</option>`).join('')}</select>`+
      `<b>${_e(raLbl(c.no))}</b><input class="ra-in sm" style="max-width:220px" placeholder="조 제목" aria-label="${_e(raLbl(c.no))} 조 제목" value="${_e(c.title)}" oninput="raChg(${i},'title',this.value,1)" ${c.type==='delete'?'disabled':''}>`+
      (c.why?`<span class="ra-sub">${_e(c.why)}</span>`:'')+`<span class="ra-chip warn" id="raNc${i}"${raChanged(c)?' hidden':''}>변경 없음</span>`+raAiChip(c,i)+`<button class="ra-x" title="이 수정안 빼기" onclick="raChgDel(${i})" aria-label="빼기">${raIc('x')}</button></div>`+`<div id="raSen${i}">${raSenPreview(c)}</div>`+
      `<div class="ra-chg-b"><div class="ra-old"><div class="ra-lab">현행</div><div id="raOd${i}">${raChgOldHtml(c,o)}</div></div>`+
      `<div class="ra-new"><div class="ra-lab">개정안</div>${c.type==='delete'?'<span class="ra-mu">이 조를 삭제합니다(번호는 남기고 “삭제” 표시).</span>':`<div class="ra-hl"><div class="ra-hl-b" id="raHl${i}" aria-hidden="true">${raBodyHl(o&&!o.deleted?o.body:'',c.body)}</div><textarea class="ra-ta mono ra-hl-t" aria-label="${_e(raLbl(c.no))} 개정안" rows="${Math.min(14,Math.max(4,(c.body||'').split('\n').length+1))}" oninput="raChg(${i},'body',this.value,1);raHlNow(${i},this)" onscroll="this.previousElementSibling.scrollTop=this.scrollTop">${_e(c.body)}</textarea></div>`}</div></div></div>`);
  }).join('')+raAppxCards()+
  `<details class="ra-det ra-fold"${A.reasonOpen?' open':''}><summary onclick="RA.amend.reasonOpen=!this.parentElement.open;_raSave()"><h3>개정 이유·주요 내용·부칙</h3><span class="ra-sub">${A.purpose?'작성됨':'비우면 수정안으로 자동 작성'}${RA_VR}부칙 ${String(A.addenda||'').trim()?'작성됨':`“${_e(raEffDefault(raKind(A.title)))}부터 시행”`}</span></summary><div class="ra-fold-b">`+
  `<div class="ra-grid2"><label class="ra-f"><span>개정 이유</span><textarea class="ra-ta" rows="3" oninput="raSet('amend.purpose',this.value)">${_e(A.purpose)}</textarea></label>`+
  `<label class="ra-f"><span>주요 내용 ${raTip('한 줄에 하나')}</span><textarea class="ra-ta" rows="3" oninput="RA.amend.main=this.value.split('\\n');_raSave()">${_e((A.main||[]).join('\n'))}</textarea></label></div>`+
  `<label class="ra-f"><span>부칙</span><textarea class="ra-ta mono" rows="${Math.min(8,Math.max(2,String(A.addenda||'').split('\n').length))}" placeholder="비우면 “이 ${_e(raKind(A.title))}${raJosa(raKind(A.title))} 발령한 날부터 시행한다.”" oninput="raSet('amend.addenda',this.value)">${_e(A.addenda)}</textarea></label>`+raAbView('amend')+`</div></details>`+raTransHint()+
  (A.notes&&A.notes.length?`<div class="ra-note"><b>함께 확인할 점</b><ul>${A.notes.map(n=>`<li>${_e(n)}</li>`).join('')}</ul></div>`:'')+
  `<div class="ra-row"><button class="svc-btn" onclick="raRerender('amend')">대비표·문서 새로고침</button></div>`;
}
// 고치기 카드의 색 표시 — 현행 칸은 지운 말(빨강 밑줄), 개정안 칸은 새로 넣은 말에 글자 뒤 바탕색을 깐다(입력칸은 그대로 고칠 수 있게)
function raChgOldHtml(c,o){
  if(!o||o.deleted) return '<span class="ra-mu">&lt;신 설&gt;</span>';
  if(c.type==='delete') return `<u class="ra-d">${_e(raArtText(o)).replace(/\n/g,'<br>')}</u>`;
  if(!raChanged(c)){ let h=_e(raArtText(o)).replace(/\n/g,'<br>');
    if(c.cite){ const t=raArtText(o), hs=raCiteHits(t,c.cite); let k=0, out='';                    // 지운 조를 가리키는 인용
      hs.forEach(x=>{ out+=_e(t.slice(k,x.i))+`<mark class="ra-cite">${_e(x.s)}</mark>`; k=x.i+x.s.length; }); h=(out+_e(t.slice(k))).replace(/\n/g,'<br>'); }
    return h; }
  return raCmpCell(o,{no:c.no,title:c.title,body:c.body},false)[0];
}
// 줄 단위로 짝지은 뒤 줄 안은 낱말 단위로 견준다 → [현행 쪽(지운 말 표시), 개정 쪽(넣은 말 표시)] — 줄은 \n으로 잇는다
function raBodyDiff(ob, nb){
  ob=String(ob||''); nb=String(nb||'');
  if(!ob.trim()) return [_e(ob), nb.trim()?`<u class="ra-i">${_e(nb)}</u>`:_e(nb)];
  const OL=ob.split('\n'), NL=nb.split('\n'), ops=raLcs(OL,NL,(x,y)=>x.trim()===y.trim());
  if(!ops) return [`<u class="ra-d">${_e(ob)}</u>`, `<u class="ra-i">${_e(nb)}</u>`];
  const L=[], R=[];
  for(let k=0;k<ops.length;){
    if(ops[k][0]==='='){ L.push(_e(ops[k][1])); R.push(_e(ops[k][2])); k++; continue; }
    const dels=[], ins=[]; while(k<ops.length&&ops[k][0]!=='='){ if(ops[k][0]==='-') dels.push(ops[k][1]); else ins.push(ops[k][2]); k++; }
    raPairLines(dels,ins).forEach(([d,t])=>{
      if(d!=null&&t!=null){ const [x,y]=raWordDiff(d,t); L.push(x); R.push(y); }
      else if(d!=null) L.push(d.trim()?`<u class="ra-d">${_e(d)}</u>`:_e(d));
      else R.push(t.trim()?`<u class="ra-i">${_e(t)}</u>`:_e(t)); });
  }
  return [L.join('\n'), R.join('\n')];
}
function raBodyHl(ob, nb){ return raBodyDiff(ob,nb)[1]+'\n'; }   // 끝 줄바꿈 — 입력칸 마지막 빈 줄과 높이를 맞춘다
function raChgOldHtmlX(x,o){
  if(!o) return '<span class="ra-mu">&lt;신 설&gt;</span>';
  if(x.type==='delete') return `<u class="ra-d">${_e(raXText(o)).replace(/\n/g,'<br>')}</u>`;
  const hd=String(o.head||'').trim()?_e(o.head)+'<br>':'';
  return hd+(raXChanged(x)?raBodyDiff(o.body,x.body)[0]:_e(o.body||'')).replace(/\n/g,'<br>');
}
function raHlNowX(i, ta){ const x=raArr(RA.amend.appx)[i]; if(!x) return; const o=raOldX(x.id);
  const b=document.getElementById('raHlX'+i); if(b){ b.innerHTML=raBodyHl(o?o.body:'',ta.value); b.scrollTop=ta.scrollTop; }
  const d=document.getElementById('raOdX'+i); if(d) d.innerHTML=raChgOldHtmlX(x,o); }
function raHlNow(i, ta){ const c=RA.amend.changes[i]; if(!c) return; const o=raOld(c.no);
  const b=document.getElementById('raHl'+i); if(b){ b.innerHTML=raBodyHl(o&&!o.deleted?o.body:'',ta.value); b.scrollTop=ta.scrollTop; }
  const d=document.getElementById('raOd'+i); if(d) d.innerHTML=raChgOldHtml(c,o); }
function raChg(i,k,v,soft){ const c=RA.amend.changes[i]; if(!c) return;
  if(k==='type'){ const o=raOld(c.no);
    if(v==='insert'&&o&&!o.deleted){ _toast(`${raLbl(c.no)}${raJosa(raLbl(c.no),['은','는'])} 이미 있는 조입니다. 신설은 “＋ 조문 신설”로 새 번호(제N조의2)를 쓰세요.`); raRerender('amend'); return; }
    if(v!=='insert'&&(!o||o.deleted)&&_raArts){ _toast(`${raLbl(c.no)}${raJosa(raLbl(c.no),['은','는'])} 현행에 없는 조라 신설로 둡니다.`); raRerender('amend'); return; }
    if(v!=='delete'&&c.type==='delete'&&!c.body&&o){ c.title=o.title; c.body=o.body; }
  }
  c[k]=v; raDirty('amend', k==='type'); _raSave(); if(!soft) raRerender('amend'); else { raRefreshCmp(); const ac=document.getElementById('raAi'+i); if(ac) ac.outerHTML=raAiChip(c,i); } }
function raChgDel(i){ const c=RA.amend.changes[i]; if(c&&raHumanEdited(c)&&!confirm(`${raLbl(c.no)} 수정안을 빼면 고친 내용이 사라집니다. 뺄까요?`)) return; RA.amend.changes.splice(i,1); raDirty('amend', true); _raSave(); raRerender('amend'); }
let _raCmpT=null;
function raRefreshCmp(){ clearTimeout(_raCmpT); _raCmpT=setTimeout(()=>{ const b=document.getElementById('raCmp'); if(b) b.innerHTML=raCmpView();
  RA.amend.changes.forEach((c,i)=>{ const e=document.getElementById('raSen'+i); if(e) e.innerHTML=raSenPreview(c); const n=document.getElementById('raNc'+i); if(n) n.hidden=raChanged(c); const od=document.getElementById('raOd'+i); if(od) od.innerHTML=raChgOldHtml(c,raOld(c.no)); }); raWizSync('amend'); },250); }
function raCmpRows(){
  const A=RA.amend;
  if(A.repeal){ const t=raPlainTitle(A.title), o=`「${t}」 ${raRepealSpan()}`; return [[`<u class="ra-d">${_e(o)}</u>`,'&lt;폐 지&gt;',o,'<폐 지>']]; }
  const rows=raEffAll().map(c=>{
    const o=c.type==='insert'?null:raOld(c.no);
    const n=c.type==='delete'||raEmptied(o,c)?{type:'delete',no:c.no}:{no:c.nno||c.no,title:c.title,body:c.body};   // 본문을 비운 조는 개정문처럼 삭제로
    return raCmpCell(o, n, A.abbr);
  });
  raEffAppx().forEach(x=>rows.push(raCmpCellX(raOldX(x.id), x, A.abbr)));
  return rows;
}
// 별표·서식의 대비표 칸 — 표는 줄마다 한 칸이라 조문처럼 줄마다 “(생 략)”을 쓰면 수십 줄이 된다.
// 머리 줄·“구 분”·“제N호” 같은 길잡이 줄은 남기고, 바뀌지 않은 줄 묶음은 “(생 략)” 하나로 접는다
function raCmpCellX(o, x, abbr){
  if(!o){ const t=raXText(x); return ['&lt;신 설&gt;', `<u class="ra-i">${_e(t).replace(/\n/g,'<br>')}</u>`, '<신 설>', t]; }
  const ot=raXText(o);
  if(!x||x.type==='delete') return [`<u class="ra-d">${_e(ot).replace(/\n/g,'<br>')}</u>`, `${_e(o.id)} &lt;삭 제&gt;`, ot, `${o.id} <삭 제>`];
  const nt=raXText(x);
  if(!abbr) return raCmpCell({raw:true,id:o.id,text:ot},{raw:true,id:x.id,text:nt},false);
  const OR=raXRowLines(o), NR=OR&&raXRowLines({...x, layout:o.layout});      // 둘 다 표로 되돌릴 수 있으면 행 단위로 견준다
  const OL=OR&&NR?[o.head,...OR.lines]:ot.split('\n'), NL=OR&&NR?[x.head,...NR.lines]:nt.split('\n');
  const ops=raLcs(OL,NL,(a,b)=>a.trim()===b.trim())||[...OL.map(l=>['-',l,null]),...NL.map(l=>['+',null,l])];
  const keep=l=>/^(?:제\s*\d+\s*호|구\s*분|[\[［〔【<＜(（]\s*(?:별표|별지))/.test(String(l).trim())||!!(OR&&OR.hdr.has(l));
  const L=[],R=[],LP=[],RP=[]; let gap=false;
  for(let k=0;k<ops.length;){
    if(ops[k][0]==='='){ const l=ops[k][1];
      if(k===0||keep(l)){ L.push(_e(l)); R.push(_e(l)); LP.push(l); RP.push(l); gap=false; }
      else if(!gap){ L.push('(생 략)'); R.push('(현행과 같음)'); LP.push('(생 략)'); RP.push('(현행과 같음)'); gap=true; }
      k++; continue; }
    gap=false; const dels=[], ins=[];
    while(k<ops.length&&ops[k][0]!=='='){ if(ops[k][0]==='-') dels.push(ops[k][1]); else ins.push(ops[k][2]); k++; }
    raPairLines(dels,ins).forEach(([d,s])=>{
      if(d!=null&&s!=null){ const [a,b]=raWordDiff(d,s); L.push(a); R.push(b); LP.push(d); RP.push(s); }
      else if(d!=null){ L.push(`<u class="ra-d">${_e(d)}</u>`); LP.push(d); R.push('&lt;삭 제&gt;'); RP.push('<삭 제>'); }
      else { L.push('&lt;신 설&gt;'); LP.push('<신 설>'); R.push(`<u class="ra-i">${_e(s)}</u>`); RP.push(s); } });
  }
  return [L.join('<br>'), R.join('<br>'), LP.join('\n'), RP.join('\n')];
}
function raCmpView(){
  const rows=raCmpRows();
  if(!rows.length) return '';
  return `<table class="ra-cmp"><thead><tr><th>현 행</th><th>${RA.amend.repeal?'폐 지 안':'개 정 안'}</th></tr></thead><tbody>`+rows.map(r=>`<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join('')+`</tbody></table>`;
}
// 개정 반영 전체 조문(점검용)
// 전부개정: 삭제한 조는 빼고 조 번호를 1부터 차례로 다시 매기며, 이 내규 안의 조 인용도 새 번호로 고친다
function raFullRenumber(F){
  if(!F) return null;
  const live=F.arts.filter(a=>!a.deleted), map={};
  live.forEach((a,i)=>{ map[raNormNo(a.no)]=String(i+1); });
  return {arts:live.map(a=>({...a, no:map[raNormNo(a.no)], body:raRetargetRefs(a.body,map)})), map};
}
// 같은 내규 안의 조 인용을 이동표대로 고친다(다른 법령·내규의 조는 그대로). “제9조” → “제8조”, “제7조의2” → “제8조”
// 외부 인용(「…법」 제24조, 같은 법 제24조)에 “및·또는·,”로 이어진 조(“… 제24조 및 제25조”)도 그 법령의 조다 — 서버 retarget_refs·internal_refs와 같은 규칙
const RA_EXT_CONT=/^(?:\s*제\s*\d+\s*(?:항|호)(?:\s*[가-하]\s*목)?)*(?:\s*[(（][^)）]{0,24}[)）])?(?:\s*의\s*[가-힣]{1,12}?\s*(?:,|및|또는|ㆍ|·|와|과))?[\s,및또는ㆍ·와과]*$/;
const RA_SELF_PRE=/(?:^|[^가-힣])(?:이|본)\s+(?:규정|규칙|지침|정관|요령|기준|세칙|매뉴얼|강령)\s*$|(?:^|[^가-힣])본(?:규정|규칙|지침)\s*$/;   // “직원이 규정 제35조”의 ‘이’는 조사     // “이 지침 제6조” — 같은 내규(서버 _SELF_BEFORE)
function raRetargetRefs(text, map){
  let extEnd=-1;
  return String(text||'').replace(/제\s*(\d+)\s*조(?:\s*의\s*(\d+))?/g,(m,n,k,off,all)=>{
    const pre=all.slice(Math.max(0,off-24),off);
    if(!RA_SELF_PRE.test(pre)&&(/」\s*$|(?:법|령|규칙|규정|정관|지침|세칙|같은\s*법|동법)\s*$/.test(pre)||(extEnd>=0&&RA_EXT_CONT.test(all.slice(extEnd,off))))){ extEnd=off+m.length; return m; }
    extEnd=-1;
    const to=map[n+(k?'의'+k:'')]; if(!to) return m;
    return (k||/의/.test(to))?raLbl(to):m.replace(n,to); });   // 원문 띄어쓰기(“제15 조”)는 그대로 두고 숫자만 바꾼다
}
// ── 조 번호 도구: 이동·맞교환·빈 번호 메우기 ─────────────────────────────────
// 이동표 A.mv {옛 번호: 새 번호}. 개정문은 “제9조를 제8조로 한다.”, 같은 내규 안의 인용은 자동으로 정정해 수정안·대비표·점검에 반영한다
function raMoves(){ const m={}; Object.entries((RA.amend.mv)||{}).forEach(([k,v])=>{ const a=raNormNo(k), b=raNormNo(v); if(a&&b&&a!==b) m[a]=b; }); return m; }
function raMvValid(){
  const m=raMoves(), live=new Set(_raArts?_raArts.articles.filter(a=>!a.deleted).map(a=>a.no):[]), errs=[];
  const vacated=new Set(Object.keys(m)), targets=Object.values(m);
  Object.entries(m).forEach(([a,b])=>{ if(!live.has(a)) errs.push(`${raLbl(a)}${raJosa(raLbl(a),['은','는'])} 현행에 없습니다`);
    if(live.has(b)&&!vacated.has(b)&&!RA.amend.changes.some(c=>c.no===b&&c.type==='delete')) errs.push(`${raLbl(b)} 자리가 비어 있지 않습니다 — 그 조도 옮기거나 삭제하세요`); });
  if(new Set(targets).size!==targets.length) errs.push('두 조가 같은 번호로 옮겨집니다');
  return {ok:!errs.length, errs};
}
function raMvReset(){ const A=RA.amend; raDirty('amend', true); A.impact=null; A.rt=null; _raSave(); raRerender('amend'); }
function raMvSet(a,b){ const A=RA.amend; A.mv=A.mv||{}; a=raNormNo(a); b=raNormNo(b); if(!a||!b) return; if(a===b) delete A.mv[a]; else A.mv[a]=b; raMvReset(); }
function raMvDel(a){ const A=RA.amend; if(A.mv) delete A.mv[a]; raMvReset(); }
function raMvAddUI(){ const a=(document.getElementById('raMvFrom')||{}).value, b=raNormNo((document.getElementById('raMvTo')||{}).value||''); if(!a||!b){ _toast('옮길 조와 새 번호를 고르세요(예: 8 또는 7의2).'); return; } raMvSet(a,b); }
function raMvSwapUI(){ const a=(document.getElementById('raMvA')||{}).value, b=(document.getElementById('raMvB')||{}).value; if(!a||!b||a===b){ _toast('맞바꿀 두 조를 고르세요.'); return; } const A=RA.amend; A.mv=A.mv||{}; A.mv[a]=b; A.mv[b]=a; raMvReset(); }
// 빈 번호 메우기: 삭제된 조(현행 삭제·이번 삭제)와 ‘의N’ 가지를 걷어 1부터 차례로. 일부개정에서는 번호를 남기는 것이 관행이라 안내와 함께 둔다
function raMvFill(){
  const A=RA.amend; if(!_raArts) return; const del=new Set(A.changes.filter(c=>c.type==='delete').map(c=>c.no));
  const live=_raArts.articles.filter(a=>!a.deleted&&!del.has(a.no)).sort((x,y)=>raCmp(x.no,y.no));
  A.mv={}; live.forEach((a,i)=>{ const to=String(i+1); if(raNormNo(a.no)!==to) A.mv[a.no]=to; });
  if(!Object.keys(A.mv).length) _toast('빈 번호가 없습니다.'); raMvReset();
}
function raMvPanel(){
  const A=RA.amend, m=raMoves(), live=_raArts?_raArts.articles.filter(a=>!a.deleted):[];
  if(!live.length) return '';
  const opt=(id,sel)=>`<select class="ra-in sm" id="${id}" aria-label="${({raMvFrom:'옮길 조',raMvA:'맞바꿀 조',raMvB:'맞바꿀 다른 조'})[id]||'조'}">`+live.map(a=>`<option value="${_e(a.no)}"${sel===a.no?' selected':''}>${_e(raLbl(a.no))}${a.title?`(${_e(a.title.slice(0,12))})`:''}</option>`).join('')+`</select>`;
  const v=raMvValid();
  const list=Object.entries(m).sort((x,y)=>raCmp(x[0],y[0])).map(([a,b])=>`<span class="ra-chip${m[b]===a?' sem':''}">${_e(raLbl(a))} → ${_e(raLbl(b))}${m[b]===a?' (맞교환)':''}<button class="ra-x" title="빼기" onclick="raMvDel('${_a(a)}')" aria-label="빼기">${raIc('x')}</button></span>`).join(' ');
  return `<details class="ra-det ra-mv"${A.mvOpen||Object.keys(m).length?' open':''}><summary onclick="RA.amend.mvOpen=!this.parentElement.open;_raSave()">${raIc('bulk')}조 번호 도구 — 이동·맞교환·빈 번호 메우기${Object.keys(m).length?` <span class="ra-chip">${Object.keys(m).length}건</span>`:''} ${raTip('조 번호를 옮기면 개정문에 “제9조를 제8조로 한다.”를 쓰고, 같은 내규 안에서 그 조를 인용한 곳(“제9조에 따라”)은 자동으로 새 번호로 고쳐 수정안·대비표·점검에 넣습니다. 다른 내규가 인용한 곳은 “인용 영향”에서 보여 줍니다.')}</summary><div class="ra-mv-b">`+
    `<div class="ra-row"><span class="ra-lab">이동</span>${opt('raMvFrom')}<span>→</span><input class="ra-in sm" id="raMvTo" aria-label="새 조 번호" style="max-width:110px" placeholder="새 번호 (8, 7의2)" onkeydown="if(event.key==='Enter')raMvAddUI()"><button class="svc-btn sm" onclick="raMvAddUI()">추가</button></div>`+
    `<div class="ra-row"><span class="ra-lab">맞교환</span>${opt('raMvA')}<span>↔</span>${opt('raMvB', live[1]&&live[1].no)}<button class="svc-btn sm" onclick="raMvSwapUI()">맞바꾸기</button></div>`+
    `<div class="ra-row"><span class="ra-lab">정리</span><button class="svc-btn sm ghost" onclick="raMvFill()">빈 번호 메우기</button>${raTip('삭제된 조와 “의N” 가지를 걷어 1부터 차례로 번호를 매깁니다. 일부개정에서는 삭제한 조의 번호를 남기는 것이 관행이니, 전부개정에 가깝게 정리할 때 쓰세요.')}${Object.keys(m).length?`<button class="ra-link" onclick="RA.amend.mv={};raMvReset()">이동표 비우기</button>`:''}</div>`+
    (list?`<div class="ra-mv-list">${list}</div>`:`<div class="ra-meta">아직 옮긴 조가 없습니다.</div>`)+
    (v.errs.length?`<div class="ra-err" style="margin-top:6px">${raIc('alert')}${v.errs.map(_e).join(' · ')}</div>`:'')+`</div></details>`;
}
// 수정안 + 조 이동에 따른 인용 정정 + 번호만 바뀌는 조를 합친 목록(개정문·대비표·점검용). nno 는 이동 뒤 번호
function raEffAll(){
  const m=raMoves(), has=Object.keys(m).length;
  const out=raEffChanges().map(c=>({...c, nno:m[c.no]||c.no}));
  if(!has||!_raArts) return out;
  const byNo=new Map(out.map(c=>[c.no,c])), live=new Set(_raArts.articles.filter(a=>!a.deleted).map(a=>a.no));
  out.forEach(c=>{ if(c.type!=='delete'&&!live.has(c.no)) c.body=raRetargetRefs(c.body,m); });      // 새로 넣은 조의 인용도 — 전문(raMvApply)과 같게
  _raArts.articles.forEach(a=>{ if(a.deleted) return; const c=byNo.get(a.no); if(c&&c.type==='delete') return;
    const base=c?c.body:a.body, nb=raRetargetRefs(base,m); if(nb===base) return;
    if(c) c.body=nb; else { const x={type:'modify',no:a.no,nno:m[a.no]||a.no,title:a.title,body:nb,why:'조 번호 이동에 따른 인용 정정',mvfix:true}; out.push(x); byNo.set(a.no,x); } });
  Object.keys(m).forEach(o=>{ if(!byNo.has(o)){ const a=raOld(o); if(a&&!a.deleted) out.push({type:'modify',no:o,nno:m[o],title:a.title,body:a.body,why:'조 번호 이동',mvonly:true}); } });
  out.sort((x,y)=>raCmp(x.no,y.no));
  return out;
}
// 이동 문장: “제9조를 제8조로 한다.” / 맞교환·여러 건은 한 문장에 “제8조를 제9조로, 제9조를 제8조로 한다.”
// 낮은 번호로 내리면 낮은 것부터, 높은 번호로 올리면 높은 것부터(옮겨 가는 자리가 먼저 비도록)
function raMvSentence(m){
  m=m||raMoves(); const ents=Object.entries(m); if(!ents.length) return '';
  const down=ents.every(([a,b])=>raCmp(b,a)<0);
  ents.sort((x,y)=>down?raCmp(x[0],y[0]):raCmp(y[0],x[0]));
  return ents.map(([a,b])=>`${raLbl(a)}${raEul(raLbl(a))} ${raLbl(b)}${raRo(raLbl(b))}`).join(', ')+' 한다.';
}
// 이동표를 조문 목록에 적용: 번호를 바꾸고(동시에), 그 자리에 있던 삭제 표시 조는 걷어 낸다
function raMvApply(arts, m, retarget){
  m=m||raMoves(); if(!Object.keys(m).length) return arts;
  const targets=new Set(Object.values(m));
  return arts.filter(a=>!(a.deleted&&targets.has(a.no)&&!m[a.no])).map(a=>({...a, no:m[a.no]||a.no, body:(retarget===false||a.deleted)?a.body:raRetargetRefs(a.body,m)})).sort((x,y)=>raCmp(x.no,y.no));
}
function raAmendFullText(){
  if(!_raArts) return null; const A=RA.amend;
  // 번호가 겹치는 조(서식 속 협약서 조문 등)도 빠뜨리지 않는다 — 수정안은 그 번호의 첫 조에, 정렬은 같은 번호끼리 원래 순서 유지
  const list=_raArts.articles.map(a=>({...a}));
  A.changes.forEach(c=>{ const i=list.findIndex(a=>a.no===c.no), ch=i>=0?(list[i].chapter||''):'';
    const v=c.type==='delete'||(i>=0&&raEmptied(_raArts.articles.find(a=>a.no===c.no),c))?{no:c.no,title:'',body:'',deleted:true,chapter:ch}:{no:c.no,title:c.title,body:c.body,chapter:ch};
    if(i>=0) list[i]=v; else list.push(v); });
  const arts=raMvApply(list.sort((x,y)=>raCmp(x.no,y.no)));   // 조 이동·인용 정정까지 반영한 최종 모습
  const appx=raAppxAll().map(raXText).join('\n');            // 별표·서식도 붙여 점검(본문의 [별표 N] 인용 ↔ 별표 존재)
  return {text:arts.map(raArtText).join('\n')+(appx?'\n'+appx:''), addenda:A.addenda||'시행한다', arts};
}

// 영향 분석
async function raImpact(){
  const A=RA.amend; if(!A.changes.length&&!Object.keys(raMoves()).length) return;
  const moves=raMoves();                                                   // 조 번호 도구의 이동표
  const nos=[...new Set(A.changes.filter(c=>c.type!=='insert').map(c=>c.no).concat(Object.keys(moves)))];
  const box=document.getElementById('raImpact'); if(box) box.innerHTML=raSpin('인용 조문을 찾는 중…');
  const gen=_raGen.amend;
  const d=await raPost('/api/regagent/impact',{...raRegPayload(), nos, moves});
  if(gen!==_raGen.amend||A!==RA.amend) return;
  if(!d.success){ if(box) box.innerHTML=raErr(d.error||'분석 실패'); return; }
  A.impact=d; _raSave(); if(box) box.innerHTML=raImpactView(); raChkSumRefresh();
}
// 같은 문장이 있는 다른 곳 — 개정안이 바꾸는 수치 문장이 다른 조·별표·시행세칙·다른 내규에도 있으면 함께 고칠 곳
function raCfChanges(){ const arts=(typeof _raArts!=='undefined'&&_raArts&&_raArts.articles)||[];
  return raEffChanges().filter(c=>c.type==='modify').map(c=>({no:c.no, old:(arts.find(a=>a.no===c.no)||{}).body||'', body:c.body||''}))
    .concat(raEffAppx().filter(x=>x.type==='modify'&&raOldX(x.id)).map(x=>({no:'별표', old:raOldX(x.id).body||'', body:x.body||''}))); }
function raCfSig(){ let h=5381; const t=JSON.stringify(raCfChanges().map(c=>[c.no,c.body])); for(let i=0;i<t.length;i++) h=((h<<5)+h+t.charCodeAt(i))|0; return String(h); }
async function raCfCheck(){
  const A=RA.amend, ch=raCfChanges(), sig=raCfSig(), box=document.getElementById('raCf');
  if(!ch.length){ A.cf={items:[], sig}; _raSave(); if(box) box.innerHTML=raCfView(); return; }
  if(box) box.innerHTML=raSpin('같은 문장을 찾는 중…');
  const gen=_raGen.amend;
  const d=await raPost('/api/regagent/conflicts/check',{slug:A.slug||'', changes:ch});
  if(gen!==_raGen.amend||A!==RA.amend) return;
  if(!d.success){ if(box) box.innerHTML=raErr(d.error||'확인 실패'); return; }
  A.cf={items:raArr(d.items), sig}; _raSave(); if(box) box.innerHTML=raCfView(); raChkSumRefresh();
}
function raCfVals(v){ return raArr(v).map(x=>`<span class="ra-val">${_e(x)}</span>`).join(' '); }
function raCfPlace(p){ return `<a class="ra-link" href="${raRegUrl(p.slug)}" target="_blank" rel="noopener">「${_e(p.title)}」 ${p.no==='별표'?'별표':_e(raLbl(p.no))}</a>${p.art?`(${_e(p.art)})`:''}`; }
function raCfView(){
  const C=RA.amend.cf;
  if(!C) return `<div class="ra-hint">고친 조문에서 수치를 바꾼 문장이 다른 곳에도 있는지 찾습니다.</div>`;
  const stale=C.sig!==raCfSig()?`<div class="ra-stale">${raIc('info')}수정안을 바꿨습니다. 다시 찾으세요.</div>`:'';
  if(!raArr(C.items).length) return stale+`<div class="ra-ok">${raIc('tick')}바꾼 수치와 같은 문장을 가진 다른 곳이 없습니다.</div>`;
  return stale+C.items.map(x=>`<div class="ra-cf"><div class="ra-cf-h"><b>${_e(raLbl(x.no))}</b> ${raCfVals(x.old_vals)} → ${raCfVals(x.new_vals)}</div><ul class="ra-cf-l">`+
    x.places.map(p=>`<li><div><span class="ra-chip ${p.same_reg||p.related?'warn':''}">${p.same_reg?'같은 '+_e(RA_ORG.reg_word):p.related?'관련 '+_e(RA_ORG.reg_word):'다른 '+_e(RA_ORG.reg_word)}</span> ${raCfPlace(p)} <span class="ra-sub">지금 ${raCfVals(p.vals)}</span></div><div class="ra-cf-t">${_e(p.text)}</div></li>`).join('')+`</ul></div>`).join('')+
    `<div class="ra-hint">같은 ${_e(RA_ORG.reg_word)}·관련 ${_e(RA_ORG.reg_word)}(시행세칙, 서로 인용)는 함께 고쳐야 할 가능성이 큽니다. 다른 ${_e(RA_ORG.reg_word)}는 기준이 원래 다를 수 있으니 확인만 하세요.</div>`;
}
function raImpactView(){
  const I=RA.amend.impact; if(!I) return '';
  const s=I.summary;
  const hit=(h)=>`<li><b>${_e(raLbl(h.no))}${h.title?`(${_e(h.title)})`:''}</b> — “${_e(h.text)}”${h.suggest?` <em class="ra-fix">${_e(h.suggest)}</em>`:''}<div class="ra-snip">${_e(h.snippet)}</div></li>`;
  const tn=n=>n?'warn':'ok';
  let html=raStats([{v:s.inner,l:'같은 내규 안 인용',ic:'doc',tone:tn(s.inner)},{v:s.appendix,l:'별표·서식',ic:'doc',tone:tn(s.appendix)},
    {v:s.outer,l:'다른 내규의 조문 인용',ic:'bulk',tone:tn(s.outer)},{v:s.mention_regs,l:'내규명 인용(개 내규)',ic:'search',tone:s.mention_regs?'acc':'ok',tip:'명칭을 바꾸거나 폐지할 때 확인'}]);
  if(!s.inner&&!s.appendix&&!s.outer) html+=`<div class="ra-ok">${raIc('check')}고친 조문을 직접 인용하는 곳 없음</div>`;
  if(I.inner.length) html+=`<div class="ra-ih">「${_e(I.reg)}」 안에서 인용</div><ul class="ra-hits">${I.inner.map(hit).join('')}</ul>`;
  if(I.appendix.length) html+=`<div class="ra-ih">별표·서식의 관련 조문 표기</div><ul class="ra-hits">${I.appendix.map(x=>`<li>${_e(x.form)} — ${_e(raLbl(x.cites))} 관련</li>`).join('')}</ul>`;
  I.outer.forEach(o=>{ html+=`<div class="ra-ih">「${_e(o.reg)}」 <a class="ra-link" href="${raRegUrl(o.slug)}" target="_blank" rel="noopener">원문</a></div><ul class="ra-hits">${o.hits.map(hit).join('')}</ul>`; });
  if(I.mentions.length) html+=`<details class="ra-det"><summary>내규명을 인용하는 다른 내규 ${I.mentions.length}개 (명칭을 바꾸거나 폐지할 때 확인)</summary><ul class="ra-hits">${I.mentions.map(m=>`<li><b>「${_e(m.reg)}」</b> ${m.count}곳 — ${m.hits.slice(0,3).map(h=>_e(raLbl(h.no))).join(', ')}</li>`).join('')}</ul></details>`;
  if(I.children&&I.children.length) html+=`<div class="ra-note">하위 내규도 함께 검토하세요: ${I.children.map(c=>'「'+_e(c)+'」').join(', ')}</div>`;
  if(I.fixes&&I.fixes.length) html+=`<div class="ra-fixbox"><div class="ra-ih">인용 정정안 ${I.fixes.length}개 조문 — 이동표대로 같은 ${_e(RA_ORG.reg_word)} 안의 조 번호 인용을 고쳤습니다(다른 법령·내규 인용은 그대로)</div>`+
    I.fixes.map(f=>{ const [o,n]=raWordDiff(f.old_body,f.new_body); return `<div class="ra-fixrow"><b>${_e(raLbl(f.no))}(${_e(f.title)})</b> ${f.count}곳<div class="ra-fixd"><div>${o.replace(/\n/g,'<br>')}</div><div>${n.replace(/\n/g,'<br>')}</div></div></div>`; }).join('')+
    `<div class="ra-meta">같은 ${_e(RA_ORG.reg_word)} 안의 인용은 조 번호 도구의 이동표대로 수정안·대비표·개정문에 이미 자동 반영됩니다.</div></div>`;
  return html;
}

function raApplyFixes(){
  const A=RA.amend, I=A.impact; if(!I||!I.fixes) return;
  let add=0, skip=[];
  I.fixes.forEach(f=>{ const c=A.changes.find(x=>x.no===f.no);
    if(!c){ A.changes.push({type:'modify',no:f.no,title:f.title,body:f.new_body,why:'조 번호 이동에 따른 인용 정정'}); add++; }
    else if(c.type==='modify' && c.body===f.old_body){ c.body=f.new_body; add++; }
    else skip.push(raLbl(f.no)); });
  A.changes.sort((x,y)=>raCmp(x.no,y.no)); raDirty('amend'); _raSave(); raRerender('amend');
  _toast(`인용 정정 ${add}개 조문을 수정안에 넣었습니다.`+(skip.length?` 이미 고친 ${skip.join(', ')}는 직접 확인하세요.`:''), 5000);
}

// ══════════════════════════════════════════════════════════════════════════
// 심의 사전검토 — 기관 심의기준(org_config.json review_criteria)
// ══════════════════════════════════════════════════════════════════════════
function raReviewPayload(mode){
  if(mode==='enact'){ const E=RA.enact, D=E.draft||{};
    return {mode, alio_refs:raAlioRefList('enact'), title:E.title, text:D.text||'', addenda:raDocCtx('enact').addenda, purpose:D.purpose||E.purpose, main:String(D.main||'').split('\n'), delegations:E.dels};
  }
  const A=RA.amend, t=raAmendFullText()||{};
  const cx=raDocCtx('amend');
  return {mode, focus:raEffChanges().map(c=>c.no), alio_refs:raAlioRefList('amend'), title:A.title, slug:A.slug, text:t.text||'', addenda:cx.addenda, purpose:A.purpose||A.intent,
    main:raMainItems(cx), delegations:A.refText?[{law:'참고',art:'',text:A.refText}]:[]};   // 주요 내용을 비워 두면 수정안에서 만든 것(이유서와 같은 줄)으로 검토한다
}
function raReview(mode){ return raOnce('review:'+mode, ()=>_raReview(mode)); }
async function _raReview(mode){
  const body={...raReviewPayload(mode), ans:RA.proc.ans||{}, ai:raHasAi(), ...raAi()};
  if(!body.text.trim()){ _toast('검토할 조문이 없습니다.'); return; }
  const box=document.getElementById('raReview'); if(box) box.innerHTML=raSpin(raHasAi()?'심의기준별로 점검하고 AI 검토의견을 받는 중... (20~40초)':'심의기준별로 점검하는 중…');
  const gen=_raGen[mode], S=RA[mode], ed=_raEdit[mode];
  const d=await raPost('/api/regagent/review', body);
  if(gen!==_raGen[mode]||S!==RA[mode]) return;
  if(ed!==_raEdit[mode]){ if(box) box.innerHTML=RA_STALE(); return; }
  if(!d.success){ if(box) box.innerHTML=raErr(d.error||'검토 실패'); return; }
  RA[mode].review=d; _raSave(); if(box) box.innerHTML=raReviewView(d); if(mode==='amend') raChkSumRefresh();
}
const RA_ST={ok:['적합','ok'],check:['확인 필요','check'],warn:['보완 필요','warn']};
const RA_ST_IC={ok:'check',check:'info',warn:'alert'};
const RA_ST_TONE={ok:'ok',check:'warn',warn:'bad'};
function raReviewView(d){
  if(!d) return '';
  const cnt=k=>d.rows.filter(r=>r.status===k).length;
  return raStack([{n:cnt('warn'),l:'보완 필요',tone:'bad'},{n:cnt('check'),l:'확인 필요',tone:'warn'},{n:cnt('ok'),l:'적합',tone:'ok'}],'심의기준 판정')+
    (d.model?`<div class="ra-meta"><span class="ra-chip sem">${raIc('spark')}AI 의견${RA_VR}${_e(d.model)}</span></div>`:'')+
    (d.notice?`<div class="ra-note ra-note-i">${raIc('info')}<span>${_e(d.notice)}</span></div>`:'')+
    `<div class="ra-revg">`+d.rows.map(r=>`<div class="ra-revc s-${r.status}"><div class="ra-revc-h"><span class="ra-revc-ic t-${RA_ST_TONE[r.status]}">${raIc(RA_ST_IC[r.status])}</span><div><b>${_e(r.t)}</b> ${raTip(r.d||'')}${r.ref?`<div class="ra-ref">${_e(r.ref)}</div>`:''}</div>`+
      `<span class="ra-st st-${RA_ST[r.status][1]}">${RA_ST[r.status][0]}</span></div>`+
      (r.items.length?`<ul class="ra-revc-l">${r.items.map(i=>`<li>${_e(i.msg)}</li>`).join('')}</ul>`:'')+
      (r.ai?`<div class="ra-aiop">${raIc('spark')}${_e(r.ai)}</div>`:'')+`</div>`).join('')+`</div>`+
    (d.delegation?`<div class="ra-note"><b>위임 범위·상위법 저촉 검토</b><br>${_e(d.delegation)}</div>`:'')+
    (d.overall?`<div class="ra-note"><b>종합의견</b><br>${_e(d.overall)}</div>`:'');
}
function raReviewSec(mode){
  return `<div class="ra-row"><button class="svc-btn" onclick="raReview('${mode}')">${raIc('check')}심의 사전검토</button>${raTip(`필요성·적합성·통일성·명료성·체제·공개 등 ${_e(RA_ORG.reg_word)}심의 기준으로 미리 점검합니다${raHasAi()?'(AI 검토의견·위임 범위 검토 포함)':''}. 결과는 「사전검토 의견서」로 저장됩니다.`)}</div><div id="raReview">${raReviewView(RA[mode].review)}</div>`;
}
function raDocReview(c, mode){
  const o=raOutReview(c, mode);
  return o?raOutText(o):'심의 사전검토를 먼저 실행하세요(위의 「심의 사전검토」).';
}

// ══════════════════════════════════════════════════════════════════════════
// 문서 세트
// ══════════════════════════════════════════════════════════════════════════
const RA_DOCS={
  enact:[['report','검토 보고서'],['request','심의 요청 공문'],['agenda','심의안건서'],['law','내규안'],['reason','제정 이유서'],['cmp','신구조문대비표'],['notice','대국민 사전예고문'],['staff','직원 의견수렴 공고'],['opinion','의견수렴 결과'],['regul','자체 규제심사서'],['corrupt','부패영향평가 기초자료'],['review','사전검토 의견서']],
  amend:[['report','검토 보고서'],['request','심의 요청 공문'],['agenda','심의안건서'],['law','개정문'],['reason','개정 이유서'],['cmp','신구조문대비표'],['notice','대국민 사전예고문'],['staff','직원 의견수렴 공고'],['opinion','의견수렴 결과'],['regul','자체 규제심사서'],['corrupt','부패영향평가 기초자료'],['review','사전검토 의견서']],
};
// 폐지안이면 같은 문서의 이름만 바꾼다(개정문 → 폐지안, 개정 이유서 → 폐지 이유서)
function raDocList(mode){ return mode==='amend'&&RA.amend.repeal?RA_DOCS.amend.map(([k,l])=>[k,k==='law'?'폐지안':String(l).replace('개정','폐지')]):RA_DOCS[mode]; }
const RA_DOC_IC={report:'search',request:'info',law:'doc',reason:'tip',cmp:'amend',notice:'info',staff:'proc',review:'check',amend:'doc',addenda:'bulk',agenda:'doc',opinion:'proc',regul:'check',corrupt:'alert'};
// 문서에 적는 규정 이름 — 기관이 목록용으로 붙인 분류번호(“여비규정(4200)”·“709. 장외발매소…규정”)는 규정 이름이 아니다
// 이름 견주기 — 분류 번호·띄어쓰기·가운뎃점을 뺀다(“복무규정” = “복무규정(3200)”)
function raRegKey(t){ return raPlainTitle(t).replace(/[\s·ㆍ․‧･_]/g,''); }
function raPlainTitle(t){ return String(t||'').replace(/^\s*\d{1,4}(?:-\d{1,3})?\.\s*(?=[가-힣])/,'').replace(/\s*[(（]\s*\d{3,5}(?:-\d{1,3})?\s*[)）]\s*$/,'').trim(); }
function raDocCtx(mode){
  if(mode==='enact'){
    const E=RA.enact, D=E.draft||{}; const p=raParse(D.text||'');
    const title=E.title||'○○규칙'; const kind=raKind(title);
    const pAdd=p.addenda.replace(/^[<＜【〔\[［]?\s*부\s*칙\s*[>＞】〕\]］]?\s*/,'').trim();   // 조문 칸에 직접 쓴 부칙
    return {mode, title, kind, word:'제정', dept:raSub_(mode).dept||E.dept||'○○팀', purpose:D.purpose||'', main:String(D.main||'').split('\n').map(s=>s.trim()).filter(Boolean),
      addenda:(D.addenda||'').trim()||pAdd||`이 ${kind}${raJosa(kind)} ${raLawDate(E.effective)||raEffDefault(kind)}부터 시행한다.`, appendix:p.appendix, arts:p.articles, dels:E.dels||[]};
  }
  const A=RA.amend; const title=raPlainTitle(A.title)||'○○규정'; const kind=raKind(title);
  if(A.repeal){ const c={mode, title, kind, word:'폐지', repeal:true, dept:raSub_(mode).dept||'○○팀', purpose:A.purpose||'', addenda:(A.addenda||'').trim()||`이 ${kind}${raJosa(kind)} ${raLawDate(A.effective)||raEffDefault(kind)}부터 시행한다.`,
      changes:[], moves:{}, dels:[], fine:true, full:false, appx:[], appendix:''}; c.main=raArr(A.main).map(s=>String(s).trim()).filter(Boolean); if(!c.main.length) c.main=raRepealMain(c); return c; }
  return {mode, title, kind, word:'개정', dept:raSub_(mode).dept||'○○팀', purpose:A.purpose||'', main:(A.main||[]).map(s=>String(s).trim()).filter(Boolean),
    addenda:(A.addenda||'').trim()||`이 ${kind}${raJosa(kind)} ${raLawDate(A.effective)||raEffDefault(kind)}부터 시행한다.`, changes:raEffAll(), moves:raMoves(), dels:[], fine:A.lawStyle!=='art', full:!!A.fullRev&&!!_raArts,
    // 별표·서식: 일부개정은 고친·신설한 것만 부칙 뒤에 “별지”로, 전부개정은 전체를 붙인다
    appx:raEffAppx(), appendix:(A.fullRev&&_raArts?raAppxAll():raEffAppx().filter(x=>x.type!=='delete')).map(x=>raXText({...x, head:raXHead(x)})).join('\n\n')};
}
// 법령문(부칙) 날짜 표기: “2027. 1. 1.”·“2027-01-01” → “2027년 1월 1일”
function raLawDate(v){ return String(v||'').trim().replace(/(\d{4})\s*[.\-]\s*(\d{1,2})\s*[.\-]\s*(\d{1,2})\.?/g,(x,y,m,d)=>`${y}년 ${+m}월 ${+d}일`); }
function raAddendaLines(t){ const s=String(t||'').trim(); return s.split('\n').map(x=>x.trim()).filter(Boolean); }
// 개정문 문서 블록: 별지로 붙는 별표 가운데 표 모양을 되살릴 수 있는 것은 표로(나머지·조문은 지금처럼 글). 되살릴 것이 없으면 null
function raLawBlocks(c){
  if(c.mode!=='amend'||c.repeal) return null;
  const A=RA.amend, X=(A.fullRev&&_raArts?raAppxAll():raEffAppx().filter(x=>x.type!=='delete'));
  const T=X.map(x=>raXTable(x));
  if(!T.some(Boolean)) return null;
  const out=[{t:'p', text:raDocLaw({...c, appendix:''}), titleBold:1}];
  let buf=[];
  const flush=()=>{ if(buf.length){ out.push({t:'p', text:buf.join('\n')}); buf=[]; } };
  X.forEach((x,i)=>{
    buf.push('');
    if(!T[i]){ buf.push(...raXText({...x, head:raXHead(x)}).split('\n')); return; }
    buf.push(raXHead(x));
    T[i].forEach(s=>{ if(s.lines) buf.push(...s.lines); else { flush(); out.push({t:'table', rows:s.table}); } });
  });
  flush();
  return out;
}
function raDocLaw(c){
  const L=[];
  if(c.mode==='enact'){
    L.push(`${c.title}(안)`,'');
    let chap='';
    c.arts.forEach(a=>{ if(a.chapter&&a.chapter!==chap){ chap=a.chapter; L.push('',chap); } L.push(...raArtText(a).split('\n')); });
  }else if(c.repeal){
    L.push(c.kind==='조례'?`${c.title} 폐지조례안`:`${c.title} 폐지(안)`,'',`${c.title}${raEul(c.title)} 폐지한다.`);
  }else if(c.full){
    // 전부개정: 개정 반영 전체 조문을 새로 쓴다(삭제한 조는 빼고, 조 번호 정리는 입안자가 확인)
    L.push(c.kind==='조례'?`${c.title} 전부개정조례안`:`${c.title} 전부개정(안)`,'',`${c.title} 전부를 다음과 같이 개정한다.`,'');
    const F=raFullRenumber(raAmendFullText()); let chap='';
    ((F&&F.arts)||[]).forEach(a=>{ if(a.chapter&&a.chapter!==chap){ chap=a.chapter; L.push('',chap); } L.push(...raArtText(a).split('\n')); });
  }else{
    L.push(c.kind==='조례'?`${c.title} 일부개정조례안`:`${c.title} 일부개정(안)`,'',`${c.title} 일부를 다음과 같이 개정한다.`,'');
    // 여러 조에서 똑같은 글자 하나만 바꾸면 한 문장으로: “제5조·제6조 및 제8조제1항 중 “원장”을 각각 “부원장”으로 한다.”
    const SUB1=/^(제\d+조(?:의\d+)?[^“]*?) 중 “([^“”]+)”(?:을|를) “([^“”]*)”(?:으로|로) 한다\.$/;
    const fineR=c.fine?c.changes.map(ch=>ch.mvonly?null:raAmendSentences(ch.type==='insert'?null:raOld(ch.no), ch)):[];
    const grp=new Map(); fineR.forEach((r,i)=>{ const m=r&&!r.lines.length&&r.head.match(SUB1); if(!m||/ 및 |·/.test(m[1])) return; const k=m[2]+'\u0000'+m[3]; if(!grp.has(k)) grp.set(k,[]); grp.get(k).push({i,lbl:m[1],a:m[2],b:m[3]}); });
    const skip=new Set(), merged={};
    grp.forEach(xs=>{ if(xs.length<2) return; const ls=xs.map(x=>x.lbl), nm=ls.slice(0,-1).join('·')+' 및 '+ls[ls.length-1];
      merged[xs[0].i]=`${nm} 중 “${xs[0].a}”${raEul(xs[0].a)} 각각 “${xs[0].b}”${raRo(xs[0].b)} 한다.`; xs.slice(1).forEach(x=>skip.add(x.i)); });
    c.changes.forEach((ch,i)=>{
      if(ch.mvonly) return;                                           // 번호만 옮기는 조는 아래 이동 문장이 맡는다
      if(c.fine){ if(skip.has(i)) return; const r=fineR[i]; if(merged[i]) L.push(merged[i],''); else if(r.head) L.push(r.head, ...r.lines, ''); return; }
      if(ch.type==='delete'||raEmptied(raOld(ch.no), ch)) L.push(`${raLbl(ch.no)}${raEul(raLbl(ch.no))} 삭제한다.`,'');
      else L.push(`${raLbl(ch.no)}${raEul(raLbl(ch.no))} 다음과 같이 ${ch.type==='insert'?'신설한다':'한다'}.`, ...raArtText(ch).split('\n'), '');
    });
    raArr(c.appx).forEach(x=>L.push(raAppxSentence(x),''));
    const mvs=raMvSentence(c.moves||{}); if(mvs) L.push(mvs,'');
  }
  L.push('','부    칙',...raAddendaLines(c.addenda));
  if(c.appendix) L.push('',...raAddendaLines(c.appendix));      // 별표·서식은 부칙 뒤에
  return L.join('\n').replace(/\n{3,}/g,'\n\n');
}
// ── 정밀 개정문 — 법제 실무의 일부개정 문형 ───────────────────────────────────
// 바뀐 곳만 “제5조제2항 중 “A”를 “B”로 한다.”처럼 짚고, 항·호를 끝에 덧붙이면 “같은 조에 제4항을 다음과 같이 신설한다.”,
// 구조가 크게 바뀌었거나 고친 곳이 많으면 조 전체를 “다음과 같이 한다.”로 쓴다. 한 조의 문장은 “…하고,”로 잇는다.
function raBat(w){   // 끝 글자 받침: 0 없음, 1 있음, 2 ㄹ(‘로’를 씀)
  let t=String(w||'').trim().replace(/[”"’'\]」』>〕］】]+$/,'');
  while(/\)$/.test(t)){ const k=t.lastIndexOf('('); if(k<0) break; if(k===0){ t=t.slice(1,-1).trim(); break; } t=t.slice(0,k).trimEnd(); }   // “원장(부원장을 포함한다)” → “원장”, 통째 괄호 “(운영기관)” → “운영기관”
  const c=t.slice(-1);
  if(c>='\u4e00'&&c<='\u9fff') return 1;                       // 한자는 받침이 있는 것으로 본다
  if(c>='가'&&c<='힣'){ const j=(c.charCodeAt(0)-0xAC00)%28; return !j?0:j===8?2:1; }
  if(/[0-9]/.test(c)) return {'0':1,'1':2,'3':1,'6':1,'7':2,'8':2}[c]||0;   // 영·일·삼·육·칠·팔
  return 0;
}
function raEul(w){ return raBat(w)?'을':'를'; }
function raRo(w){ return raBat(w)===1?'으로':'로'; }
// 조 본문 → 항·호·목 단위 [{lv:'b'|'h'|'ho'|'mk', h, ho, mk, text}]
function raUnits(body){
  const out=[]; let h=0, ho=0;
  String(body||'').replace(/\r/g,'').replace(/ⓛ/g,'①').replace(/[\u2780-\u2789]/g,c=>String.fromCharCode(c.charCodeAt(0)-0x2780+0x2460)).split('\n').forEach(raw=>{
    const ln=raw.trim(); if(!ln) return;
    const mh=ln.match(/^(?:[(（<＜〈\[](?:전문\s*|일부\s*|본조\s*)?(?:개정|신설|제정|시행)[^()（）<>＜＞〈〉\[\]]{0,120}[)）>＞〉\]]\s*)*([①-⑳㉑-㉟㊱-㊿])/);   // “(개정 2016.10.31.) ① …” 도 제1항
    if(mh){ h=RA_HANG.indexOf(mh[1])+1; ho=0; out.push({lv:'h',h,ho:0,mk:'',text:ln}); return; }
    const m1=ln.match(/^(\d{1,2})\.(?!\d)/); if(m1){ ho=+m1[1]; out.push({lv:'ho',h,ho,mk:'',text:ln}); return; }
    const m2=ln.match(/^([가나다라마바사아자차카타파하])\.(?!\d)/); if(m2&&ho){ out.push({lv:'mk',h,ho,mk:m2[1],text:ln}); return; }
    if(!out.length){ out.push({lv:'b',h:0,ho:0,mk:'',text:ln}); return; }
    out[out.length-1].text+='\n'+ln;            // 단서·이어지는 줄
  });
  return out;
}
function raUKey(u){ return u.lv+'|'+u.h+'|'+u.ho+'|'+u.mk; }
function raUBody(u){ return u.text.replace(/^(?:[①-⑳㉑-㉟㊱-㊿]\s*|\d{1,2}\.(?!\d)\s*|[가나다라마바사아자차카타파하]\.(?!\d)\s*)/,''); }
// 단위 이름: 제5조제2항제3호가목, 아래에 호가 있는 항(또는 조 본문)은 “각 호 외의 부분”
function raULbl(no, u, all){
  let s=raLbl(no);
  if(u.h) s+=`제${u.h}항`;
  if(u.ho) s+=`제${u.ho}호`;
  if(u.mk) s+=`${u.mk}목`;
  if((u.lv==='b'||u.lv==='h') && all.some(x=>x.lv==='ho'&&x.h===u.h)) s+=' 각 호 외의 부분';
  else if(u.lv==='ho' && all.some(x=>x.lv==='mk'&&x.h===u.h&&x.ho===u.ho)) s+=' 각 목 외의 부분';
  return s;
}
// 한 단위 안에서 바뀐 한 구간 → {a, b} (어절 단위로 넓히고, 현행에서 한 번만 나오게). 못 짚으면 null
function raSubst(o, n){
  if(o===n) return null;
  let p=0; while(p<o.length&&p<n.length&&o[p]===n[p]) p++;
  let s=0; while(s<o.length-p&&s<n.length-p&&o[o.length-1-s]===n[n.length-1-s]) s++;
  let l=p, rO=o.length-s, rN=n.length-s;
  const sp=c=>/\s/.test(c||' ');
  const stop=(t,i)=>/[,.]/.test(t[i])&&!(/\d/.test(t[i-1]||'')&&/\d/.test(t[i+1]||''));   // 쉼표·마침표에서 끊되, 숫자 사이(20,000·1.5)는 수의 일부
  while(l>0&&!sp(o[l-1])) l--;                                   // 어절 머리까지
  if(!(rO>l&&sp(o[rO-1]))) while(rO<o.length&&!sp(o[rO])&&!stop(o,rO)&&!/[(（]/.test(o[rO])){ rO++; rN++; }   // 괄호 앞에서도 멈춘다(“원장(부원장을 포함한다)” → “원장”)   // 어절 끝까지(쉼표·마침표 앞) — 이미 어절 경계면 그대로(“예산의 범위에서 ”를 삭제)
  // “2분의 1”처럼 ‘의’ 뒤에 수가 오면 그 수까지
  if(/의$/.test(o.slice(l,rO))&&/^\s\d/.test(o.slice(rO))){ let e=rO+1; while(e<o.length&&!sp(o[e])&&!stop(o,e)) e++; rN+=e-rO; rO=e; }
  // 띄어쓰기가 사라진 글(PDF “2분의 1을지급하며숙소이용”)에서 바뀐 것이 수면 수와 단위까지만(“2분의 1”·“3만원”)
  if(/^\d/.test(o[l]||'')){
    const NU=/^\d[\d,]*(?:\.\d+)?(?:\s?분의\s?\d+(?:\.\d+)?|\s?(?:만\s?\d*\s?천?\s?원|천\s?원|원|개월|시간|퍼센트|호봉|일|월|년|분|%|배|명|회|주|세|개|건|급|점))?/;
    const bk=o.slice(0,l).match(/\d[\d,]*(?:\.\d+)?\s?분의\s$/), l2=bk?l-bk[0].length:l;   // “10분의 6”의 6이 바뀌면 분모부터
    const mo=o.slice(l2).match(NU), mn=n.slice(l2).match(NU);
    if(mo&&mn){ const eO=l2+mo[0].length, eN=l2+mn[0].length;
      if(rO-eO>=3&&/[^\d,.\s]/.test(mo[0])&&/[가-힣]/.test(o[eO]||'')&&eO>=o.length-s&&eN>=n.length-s&&o.slice(eO)===n.slice(eN)&&o.indexOf(mo[0])===l2){ l=l2; rO=eO; rN=eN; } }
  }
  // “별표 4”의 번호만 바뀌면 “별표”까지(“4에”를 “5에”로 → “별표 4”를 “별표 5”로)
  const bp=/^\d/.test(o[l]||'')&&o.slice(0,l).match(/별[표지]\s+(?:제\s*)?$/); if(bp) l-=bp[0].length;
  // 공통 조사는 따옴표 밖으로 뺀다: “3만원”을 → “5만원”으로
  const JS=/(으로|에서|에게|까지|부터|이나|이며|이고|과|와|을|를|이|가|은|는|에|로|도|만)$/;   // ‘의’는 빼지 않는다(“2분의 1”)
  // 받침에 따라 모양이 바뀌는 조사(이↔가·을↔를)는 모양이 같을 때만 따옴표 밖으로 뺀다 — 다르면 “입주기업이”를 “신규위원회가”로 처럼 조사까지 쓴다
  const jo=(o.slice(l,rO).match(JS)||[])[1], jn=(n.slice(l,rN).match(JS)||[])[1];
  // 남는 말이 용언 어간(“지급하”·“있”)이거나 한 글자(“공가”의 “공”)면 조사가 아니라 낱말의 일부다
  const stem=jo?o.slice(l,rO-jo.length).split(/\s/).pop():'', stemN=jn?n.slice(l,rN-jn.length).split(/\s/).pop():'';
  const verbish=t=>/(하|되|있|없|않|같|이|한|된|할|될|싶|지)$/.test(t);
  if(jo&&jn&&jo===jn && rO-jo.length>l && rO-jo.length>=p && rN-jn.length>=p && (bp||(stem.length>=2 && stemN.length>=2)) && !verbish(stem) && !verbish(stemN)){ rO-=jo.length; rN-=jn.length; }
  const cnt=t=>t?o.split(t).length-1:0;
  // 다른 낱말 속(“부원장”의 “원장”)에만 또 나오고 첫 자리가 바꿀 자리면 한 번 나오는 것으로 본다(역적용은 첫 자리를 바꾼다)
  const one=t=>{ if(cnt(t)===1) return true; if(o.indexOf(t)!==l||/^[가-힣]/.test(t)===false) return false; let k=-1, w=0; while((k=o.indexOf(t,k+1))>=0) if(!/[가-힣]/.test(o[k-1]||'')) w++; return w===1; };
  for(let k=0;k<3&&(rO-l<2||!one(o.slice(l,rO)));k++){        // 짧거나 여러 번 나오면 앞 어절을 붙인다
    if(l===0) break;
    l--; while(l>0&&sp(o[l-1])) l--; while(l>0&&!sp(o[l-1])) l--;
  }
  // 낫표(「…」) 안에서 끊기면 낫표 전체로 넓힌다(“법률」” → “「공공기관의 운영에 관한 법률」”)
  const nq=(t,c)=>t.split(c).length-1;
  for(const [op,cl] of [['「','」'],['〔','〕'],['[',']'],['［','］'],['【','】']]){   // 〔별표 2〕 같은 괄호 안에서 끊기면 괄호째로
    if(nq(o.slice(l,rO),cl)>nq(o.slice(l,rO),op)){ const k=o.lastIndexOf(op,l); if(k>=0) l=k; }
    if(nq(o.slice(l,rO),op)>nq(o.slice(l,rO),cl)){ const e=o.indexOf(cl,rO); if(e>=0&&nq(n.slice(l,rN+e+1-rO),op)===nq(n.slice(l,rN+e+1-rO),cl)){ rN+=e+1-rO; rO=e+1; } }
  }
  let a=o.slice(l,rO), b=n.slice(l,rN);
  if(!a.trim()||!one(a)) return null;
  if(!b.trim()&&!/\s$/.test(a)){ if(sp(o[rO])&&o[rO]!=='\n') a+=' '; else if(l>0&&sp(o[l-1])) a=' '+a; }   // 지울 때는 띄어쓰기 한 칸도 함께
  if(a.length>60||a.includes('\n')||b.includes('\n')) return null;
  if(a.trim()===o.trim()||(o.length>=12&&!/^[「〔\[［【].*[」〕\]］】]$/.test(a.trim())&&a.trim().length>=o.trim().length*0.7)) return null;   // 거의 다 바뀌면 단위째 고쳐 쓴다
  return {a, b:b.trim()};
}
// 한 단위 안에서 같은 낱말이 여러 곳 똑같이 바뀌고 다른 데는 그대로 → {a, b, k} (“2만원”을 각각 “3만원”으로). 아니면 null
function raSubstAll(o, n){
  if(o===n) return null;
  let p=0; while(p<o.length&&p<n.length&&o[p]===n[p]) p++;
  const sp=c=>/\s/.test(c||' ');
  const stop=(t,i)=>/[,.]/.test(t[i])&&!(/\d/.test(t[i-1]||'')&&/\d/.test(t[i+1]||''));
  let l=p; while(l>0&&!sp(o[l-1])) l--;                              // 어절 머리부터 끝까지(쉼표·마침표·괄호 앞)
  const end=(t)=>{ let e=l; while(e<t.length&&!sp(t[e])&&!stop(t,e)&&!/[(（]/.test(t[e])) e++; return e; };
  let a=o.slice(l,end(o)), b=n.slice(l,end(n));
  const JS=/(으로|에서|에게|까지|부터|이나|이며|이고|과|와|을|를|이|가|은|는|에|로|도|만)$/;
  const ja=(a.match(JS)||[])[1], jb=(b.match(JS)||[])[1];
  if(ja&&ja===jb&&a.length-ja.length>=2&&b.length-jb.length>=1&&!/(하|되|있|없|않|같|한|된|할|될)$/.test(a.slice(0,-ja.length))){ a=a.slice(0,-ja.length); b=b.slice(0,-jb.length); }
  if(a.length<2||!b||a===b||/[“”‘’]/.test(a+b)) return null;
  const k=o.split(a).length-1; if(k<2) return null;
  // 다른 낱말·수 속(“부원장”의 “원장”, “15일”의 “5일”, “BA등급”의 “A등급”)에도 나오면 짚지 않는다
  let i=-1; while((i=o.indexOf(a,i+1))>=0) if(/[가-힣0-9A-Za-z.]/.test(o[i-1]||'')||(/\d$/.test(a)&&/\d/.test(o[i+a.length]||''))) return null;
  return o.split(a).join(b)===n?{a, b, k}:null;
}
// 항·호를 중간에 끼워 넣어 뒤 번호가 밀린 경우(다른 내용은 그대로) → 법제 문형
// “제5조제4항을 제5항으로, 제3항을 제4항으로 하고, 같은 조에 제3항을 다음과 같이 신설한다.” 못 다루면 null
function raShiftInsert(L, O, N){
  const strip=t=>t.replace(/^(?:[①-⑳㉑-㉟㊱-㊿]\s*|\d{1,2}\.(?!\d)\s*)/,'');
  const blocks=(us,lv,h)=>{ const out=[], rest=[]; let cur=null;      // 같은 부모의 lv 단위 묶음(아래 단위 포함)과 그 밖의 줄
    us.forEach(u=>{ if(u.lv===lv&&(lv==='h'||u.h===h)){ cur={n:lv==='h'?u.h:u.ho, us:[u]}; out.push(cur); }
      else if(cur&&(lv==='h'?u.lv!=='b':(u.lv==='mk'&&u.h===h&&u.ho===cur.n))) cur.us.push(u);
      else { cur=null; rest.push(u.text); } });
    out.forEach(b=>{ b.txt=[strip(b.us[0].text),...b.us.slice(1).map(u=>u.text)].join('\n'); b.text=b.us.map(u=>u.text).join('\n'); });
    return {out, rest:rest.join('\n')}; };
  const tries=[['h',0],...[...new Set(N.filter(u=>u.lv==='ho').map(u=>u.h))].map(h=>['ho',h])];
  for(const [lv,h] of tries){
    const a=blocks(O,lv,h), b=blocks(N,lv,h);
    if(a.rest!==b.rest||b.out.length<=a.out.length||!a.out.length) continue;
    const map=[], ins=[]; let j=0;
    b.out.forEach(x=>{ if(j<a.out.length&&x.txt===a.out[j].txt){ map.push([a.out[j].n,x.n]); j++; } else ins.push(x); });
    if(j<a.out.length||!map.some(([o,n])=>o!==n)) continue;
    const own=n=>lv==='h'?`제${n}항`:`제${n}호`, par=lv==='h'||!h?L:`${L}제${h}항`, same=lv==='h'||!h?'같은 조':'같은 항';
    const sh=map.filter(([o,n])=>o!==n).sort((x,y)=>y[0]-x[0]).map(([o,n],i)=>`${i?'':par}${own(o)}${raEul(own(o))} ${own(n)}${raRo(own(n))}`);
    const nm=ins.map(x=>own(x.n)), nms=nm.length<2?nm[0]:nm.slice(0,-1).join('·')+' 및 '+nm[nm.length-1];
    // 번호가 밀린 항·호를 같은 조(항)가 옛 번호로 인용하면 알린다(“제2항에 따른” — 제2항은 이제 제3항)
    const moved=new Map(map.filter(([o,n])=>o!==n)), warns=[], re=lv==='h'?/(제\s*\d+\s*조(?:\s*의\s*\d+)?\s*)?제\s*(\d+)\s*항/g:/(제\s*\d+\s*조(?:\s*의\s*\d+)?\s*)?(?:제\s*(\d+)\s*항\s*)?제\s*(\d+)\s*호/g;
    N.forEach(u=>{ if(lv==='ho'&&u.h!==h) return; for(const m of u.text.matchAll(re)){ const k=+(lv==='h'?m[2]:m[3]);
      if(m[1]&&m[1].replace(/\s+/g,'')!==L) continue;                                     // 다른 조 인용은 빼고(같은 조를 “제5조제2항”으로 적은 것은 넣는다)
      if(lv==='ho'&&m[2]!=null&&+m[2]!==h) continue;                                       // “제1항제2호”는 같은 항일 때만
      if(!moved.has(k)) continue;
      const w=`${par}: ${own(k)}${raJosa(own(k),['이','가'])} ${own(moved.get(k))}${raRo(own(moved.get(k)))} 밀렸는데 “${m[0]}” 인용이 그대로입니다. 새 번호로 고칠지 확인하세요.`; if(!warns.includes(w)) warns.push(w); } });
    return {head:`${sh.join(', ')} 하고, ${same}에 ${nms}${raEul(nms)} ${ins.length>1?'각각 ':''}다음과 같이 신설한다.`, lines:ins.flatMap(x=>x.text.split('\n')), warns};
  }
  return null;
}
// 현행 본문이 있는 조를 수정안에서 비웠으면 삭제로 본다(개정문·왕복 검증·전부개정 같게)
function raEmptied(oldA, ch){ return !!oldA&&!oldA.deleted&&ch.type==='modify'&&!String(ch.body||'').trim()&&!!String(oldA.body||'').trim(); }
// 한 조의 개정 → {head:문장, lines:뒤에 붙일 조문 줄}
function raAmendSentences(oldA, ch){
  const L=raLbl(ch.no), LE=L+raEul(L), full=t=>({head:`${LE} 다음과 같이 ${t}.`, lines:raArtText(ch).split('\n')});
  if(ch.type==='delete') return {head:`${LE} 삭제한다.`, lines:[]};
  if(!oldA||ch.type==='insert'||oldA.deleted) return full('신설한다');
  if(raEmptied(oldA, ch)) return {head:`${LE} 삭제한다.`, lines:[]};   // 본문을 비우면 조 삭제(“제3조(근무)”만 남기지 않는다)
  const O=raUnits(oldA.body), N=raUnits(ch.body);
  const whole=()=>full('한다');
  // 항·호 번호가 겹치는 조(“② … ② …” 같은 원문 오류)는 단위를 짝지을 수 없으니 조 전체를 쓴다(형식 점검이 번호 오류를 따로 알린다)
  if(new Set(O.map(raUKey)).size!==O.length||new Set(N.map(raUKey)).size!==N.length) return whole();
  const S=[], add=(s,lines,ord)=>S.push({s, lines:lines||[], ord:ord==null?-1:ord});   // ord: 조문 안 순서(문장을 위에서 아래 순으로 잇는다)
  const ot=String(oldA.title||'').trim(), nt=String(ch.title||'').trim();
  if(ot!==nt){ if(!nt||!ot) return whole();   // 제목을 새로 달거나 없애면 “제목 “”를 …” 대신 조 전체를 쓴다
    const qt=t=>t.replace(/“/g,'‘').replace(/”/g,'’');                // 인용 안의 큰따옴표는 작은따옴표로(글자 바꾸기와 같게)
    add(`${L}의 제목 “${qt(ot)}”${raEul(ot)} “${qt(nt)}”${raRo(nt)} 한다.`,null,-1); }
  const ok=new Map(O.map(u=>[raUKey(u),u])), nk=new Map(N.map(u=>[raUKey(u),u]));
  // 현행 단위가 개정안에 그대로 있어야 한다(끝에서 지우거나 끝에 덧붙인 단위만 허용 — 함께 지우거나 덧붙인 형제는 셈하지 않는다)
  const removed=O.filter(u=>!nk.has(raUKey(u))), added=N.filter(u=>!ok.has(raUKey(u)));
  const rmSet=new Set(removed), adSet=new Set(added);
  const tailOf=(arr,u,sib,skip)=>!arr.some(x=>sib(x,u)&&arr.indexOf(x)>arr.indexOf(u)&&!skip.has(x));
  const sibOf=(x,u)=>x.lv===u.lv&&(u.lv==='h'||x.h===u.h)&&(u.lv!=='mk'||x.ho===u.ho);
  if(removed.some(u=>u.lv==='b'||!tailOf(O,u,sibOf,rmSet))) return whole();
  if(added.some(u=>u.lv==='b'||!tailOf(N,u,sibOf,adSet))) return whole();
  if(O.length===1&&O[0].lv==='b'&&N.length>1&&N[0].lv==='h') return whole();
  if(added.some(u=>O.some(o=>raUBody(o)===raUBody(u)))){              // 중간에 끼워 넣어 번호가 밀림(현행 내용이 새 번호로 옮겨 감)
    const r=raShiftInsert(L,O,N); if(r&&!S.length) return r; if(r){ const t=r.head.replace(new RegExp('^'+L),'같은 조 '); return {head:S[0].s.replace(/한다\.$/,'하며, ')+t, lines:[...S[0].lines,...r.lines], warns:r.warns}; }
    return whole(); }
  const DEL=/^[<＜〔\[]?\s*삭\s*제\s*(?:[<＜(（][^>＞)）]{0,30}[>＞)）])?\s*[>＞〕\]]?\s*$/;
  const subs=[], delU=[]; let bodyWhole=false;         // [{lbl, a, b, ord}] 같은 a→b는 “각각”으로 묶는다
  const ws=t=>t.replace(/\s+/g,' ').trim();                         // 띄어쓰기만 다른 단위는 고치지 않은 것으로 본다(raChanged 와 같게)
  const isDel=u=>!!u&&u.lv!=='b'&&RA_DELMARK.test(u.text.trim());   // 이미 “② 삭제 <2020. 1. 1.>”인 항·호
  const stale=u=>{ const v=nk.get(raUKey(u)); return isDel(u)&&(!v||isDel(v)); };   // 그 줄을 지우거나 표기만 바꾼 것 — 다시 “삭제한다”고 쓰지 않는다
  O.forEach((u,i)=>{ const v=nk.get(raUKey(u)); if(!v||ws(v.text)===ws(u.text)||stale(u)) return;
    const lbl=raULbl(ch.no,u,O), ob=raUBody(u), nb=raUBody(v);
    if(u.lv!=='b'&&DEL.test(nb.trim())){ const l2=lbl.replace(/ 각 [호목] 외의 부분$/,''); add(`${l2}${raEul(l2)} 삭제한다.`,null,i); delU.push(u); return; }   // 항·호를 “삭제”로 바꿈
    const d=ob.search(/(^|\s)다만[,，]/), dn=nb.search(/(^|\s)다만[,，]/);
    if(d>=0&&dn<0&&nb.trim()===ob.slice(0,d).trim()){ add(`${lbl} 단서를 삭제한다.`,null,i); return; }               // 단서만 지움
    if(d<0&&dn>=0&&nb.slice(0,dn).trim()===ob.trim()){ add(`${lbl}에 단서를 다음과 같이 신설한다.`,[nb.slice(dn).trim()],i); return; }   // 단서를 덧붙임
    const ra=raSubstAll(ob, nb); if(ra){ subs.push({lbl, ord:i, a:ra.a, b:ra.b, all:true}); return; }   // 같은 바꿈 여러 곳 — “각각”(단서·본문에 걸쳐도)
    const r=raSubst(ob, nb);
    if(r){ const at=ob.indexOf(r.a), end=at+r.a.length;
      if(d>=0&&r.a.trim()&&at<d&&end>d+1){ if(u.lv==='b'){ bodyWhole=true; return; } add(`${lbl}${raEul(lbl)} 다음과 같이 한다.`, v.text.split('\n'), i); return; }   // 본문·단서에 걸친 바꿈은 단위째(항 없는 조는 조 전체)
      subs.push({lbl: d<0||!r.a.trim()?lbl:lbl+(at>=d?' 단서':' 본문'), ord:i, ...r}); }
    else if(u.lv==='b') bodyWhole=true;                              // 항 없는 조의 본문 통째 — “제4조의 규정에…”로 시작하면 조 머리로 읽히므로 조 전체를 쓴다
    else add(`${lbl}${raEul(lbl)} 다음과 같이 한다.`, v.text.split('\n'), i); });
  if(bodyWhole) return whole();
  const groups=[];
  subs.forEach(x=>{ const g=!x.all&&groups.find(g=>!g.all&&g.a===x.a&&g.b===x.b); if(g) g.lbls.push(x.lbl); else groups.push({a:x.a,b:x.b,lbls:[x.lbl],ord:x.ord,all:!!x.all}); });   // 한 단위 안 “각각”은 묶지 않는다(역적용: 단위 하나 + 각각 = 모두 바꿈)
  const join=ls=>{ const r=ls.map((x,i)=>i&&x.startsWith(L+'제')?x.slice(L.length):x); return r.length<2?r[0]:r.slice(0,-1).join('·')+' 및 '+r[r.length-1]; };
  const q1=t=>String(t).replace(/“/g,'‘').replace(/”/g,'’');      // 인용 안의 큰따옴표는 작은따옴표로
  groups.forEach(g=>{ const each=g.lbls.length>1||g.all?'각각 ':'', A=q1(g.a), B=q1(g.b);
    add(g.b?`${join(g.lbls)} 중 “${A.trim()}”${raEul(A)} ${each}“${B}”${raRo(B)} 한다.`:`${join(g.lbls)} 중 “${A.trimStart()}”${raEul(A)} 삭제한다.`, null, g.ord); });
  const under=(u,p)=>p!==u&&((p.lv==='h'&&u.lv!=='h'&&u.h===p.h)||(p.lv==='ho'&&u.lv==='mk'&&u.h===p.h&&u.ho===p.ho));
  const sub=u=>removed.some(p=>under(u,p))||delU.some(p=>under(u,p));   // 지우거나 “삭제”로 바꾼 항·호 아래 단위는 함께 지워진 것이라 따로 쓰지도 세지도 않는다
  removed.filter(u=>!sub(u)&&!stale(u))
    .forEach(u=>{ const lbl=raULbl(ch.no,u,O).replace(/ 각 [호목] 외의 부분$/,''); add(`${lbl}${raEul(lbl)} 삭제한다.`,null,O.indexOf(u)); });
  // 덧붙인 단위: 부모별로 묶어 “같은 조에 제4항 및 제5항을 각각 다음과 같이 신설한다.”
  const par=u=>u.lv==='h'?L:u.lv==='ho'?(L+(u.h?`제${u.h}항`:'')):(L+(u.h?`제${u.h}항`:'')+`제${u.ho}호`);
  const own=u=>u.lv==='h'?`제${u.h}항`:u.lv==='ho'?`제${u.ho}호`:`${u.mk}목`;
  const ag=[]; added.forEach(u=>{ const p=par(u); const g=ag.find(x=>x.p===p); if(g) g.us.push(u); else ag.push({p,us:[u]}); });
  ag.forEach(g=>{ const names=g.us.map(own); const nm=names.length<2?names[0]:names.slice(0,-1).join('·')+' 및 '+names[names.length-1];
    add(`${g.p}에 ${nm}${raEul(nm)} ${g.us.length>1?'각각 ':''}다음과 같이 신설한다.`, g.us.flatMap(u=>u.text.split('\n')), O.length+N.indexOf(g.us[0])); });
  S.sort((x,y)=>x.ord-y.ord);
  if(!S.length) return {head:'', lines:[]};
  const touched=O.filter(u=>{ const v=nk.get(raUKey(u)); return (!v||ws(v.text)!==ws(u.text))&&!stale(u)&&!(!v&&delU.some(p=>under(u,p))); }).length;   // 고치거나 지운 현행 단위(“삭제”로 바꾼 항의 호는 빼고)
  if(S.length>4 || (O.length>2 && S.length>1 && touched>=Math.ceil(O.length*0.6))) return whole();
  // 한 문장으로 잇기: “…하고, 같은 조 제3항 중 …”
  const hangOf=t=>(t.match(new RegExp('^'+L+'(제\\d+항)'))||[])[1]||'';
  // “같은 항”은 앞 문장에서 마지막으로 짚은 항을 가리킨다(“제2항 각 호 외의 부분 및 제3항 중 …하고, 같은 항 제3호” → 제3항제3호). 첫 항과 견주면 엉뚱한 항을 고친다
  const lastHang=t=>{ const lp=(String(t).match(/^(.*?)(?: 중 |의 제목|에 |(?:을|를) )/)||[,''])[1]; const all=lp.match(/제\d+항/g); return all?all[all.length-1]:''; };
  const head=S.map((x,i)=>{ let t=x.s; const h=i&&hangOf(t);
    if(h&&h===lastHang(S[i-1].s)&&/^(제|에)/.test(t.slice(L.length+h.length))){ const r=t.slice(L.length+h.length); t='같은 항'+(r[0]==='제'?' ':'')+r; }   // “같은 항 제2호”·“같은 항에 제4호를”
    else if(i) t=t.replace(new RegExp('^'+L+'(?=제|에|의| )'),m=>'같은 조').replace(/^같은 조(?=제)/,'같은 조 ');
    return i<S.length-1?t.replace(/한다\.$/,'하고,'):t; }).join(' ');
  return {head, lines:S.flatMap(x=>x.lines)};
}
// ══════════════════════════════════════════════════════════════════════════
// 개정문 역적용 — 만든 개정문을 현행에 다시 적용해 수정안과 같은지 스스로 검증한다(왕복 검증)
// raAmendSentences·raDocLaw 가 쓰는 문형만 읽는다. 못 읽는 문장은 errors 에 남긴다
// ══════════════════════════════════════════════════════════════════════════
const RA_UMARK=/^(?:[①-⑳㉑-㉟㊱-㊿]|\d{1,2}\.(?!\d)|[가나다라마바사아자차카타파하]\.(?!\d))/;
const RA_DELMARK=/^(?:[①-⑳㉑-㉟㊱-㊿]|\d{1,2}\.|[가-하]\.)\s*삭\s*제(?:\s*[<＜(（〔\[][^>＞)）〕\]]{0,30}[>＞)）〕\]])?$/;   // “3. 삭제”·“② 삭 제”·“③ 삭제 <2026. 1. 1.>”
// 머리 문장을 낱 문장으로: “…하고, 같은 조 …” / “…하며, …” — 따옴표 안은 자르지 않는다
function raRtSplit(head){
  const out=[]; let dq=0, buf='';
  const s=String(head||'');
  for(let i=0;i<s.length;i++){ const c=s[i]; buf+=c; if(c==='“') dq++; else if(c==='”') dq=Math.max(0,dq-1);
    if(!dq){ const m=buf.match(/(한다\.|하고,|하며,)$/); if(m){ out.push((buf.slice(0,-m[1].length)+'한다').trim()); buf=''; while(s[i+1]===' ') i++; } } }   // 낱 문장은 모두 “…한다”로 끝맺는다
  if(buf.trim()) out.push(buf.trim().replace(/\.$/,''));
  return out.filter(Boolean);
}
// “제15조제2항제3호가목 각 호 외의 부분 단서” → {no, h, ho, mk, part:'단서'|'본문'|''}
function raRtLabel(t){
  const m=String(t||'').trim().match(/^제\s*(\d+)\s*조(?:\s*의\s*(\d+))?(?:\s*제\s*(\d+)\s*항)?(?:\s*제\s*(\d+)\s*호)?(?:\s*([가-하])\s*목)?(?:\s*각\s*[호목]\s*외의\s*부분)?(?:\s*(단서|본문))?$/);
  if(!m) return null;
  return {no:m[1]+(m[2]?'의'+m[2]:''), h:+(m[3]||0), ho:+(m[4]||0), mk:m[5]||'', part:m[6]||''};
}
function raRtFind(units, lb){
  if(lb.mk) return units.findIndex(u=>u.lv==='mk'&&u.h===lb.h&&u.ho===lb.ho&&u.mk===lb.mk);
  if(lb.ho) return units.findIndex(u=>u.lv==='ho'&&u.h===lb.h&&u.ho===lb.ho);
  if(lb.h) return units.findIndex(u=>u.lv==='h'&&u.h===lb.h);
  return units.findIndex(u=>u.lv==='b');
}
function raRtMark(u, n){                                           // 단위의 번호 표기를 바꾼다(항 ①→②, 호 3.→4.)
  if(u.lv==='h') return u.text.replace(/[①-⑳㉑-㉟㊱-㊿]/, RA_HANG[n-1]||'①');
  if(u.lv==='ho') return u.text.replace(/^\d{1,2}\./, n+'.');
  return u.text;
}
// 같은 부모 아래 형제(그 아래 단위 포함)의 범위 [start, end)
function raRtRange(units, lv, h, ho){
  if(lv==='h') return [0, units.length];
  if(lv==='ho'){ const s=h?units.findIndex(u=>u.lv==='h'&&u.h===h):0; if(s<0) return null; let e=s+1; while(e<units.length&&units[e].lv!=='h') e++; return [h?s+1:s, e]; }
  const s=units.findIndex(u=>u.lv==='ho'&&u.h===h&&u.ho===ho); if(s<0) return null; let e=s+1; while(e<units.length&&units[e].lv==='mk') e++; return [s+1, e];
}
function raRtInsertUnit(units, lv, h, ho, n, text){               // 번호 순서를 지켜 새 단위를 끼운다
  const r=raRtRange(units, lv, h, ho); if(!r) return false;
  let at=r[1];
  for(let i=r[0];i<r[1];i++){ const u=units[i]; const num=lv==='h'?u.h:lv==='ho'?u.ho:'가나다라마바사아자차카타파하'.indexOf(u.mk)+1;
    if(u.lv===lv&&num>n){ at=i; break; } }
  const nu={lv,h:lv==='h'?n:h,ho:lv==='ho'?n:ho,mk:lv==='mk'?'가나다라마바사아자차카타파하'[n-1]:'',text};
  units.splice(at,0,nu); return true;
}
function raRtTake(lines, i, mode, danseo){                         // 블록의 줄을 문장에 배분: 머리 줄 하나 + 표기 없는 이어지는 줄
  const out=[]; if(mode!=='tail'){ if(i>=lines.length) return [out,i]; out.push(lines[i++]); }
  // 뒤에 “단서를 신설한다” 문장이 남아 있으면 “다만,”으로 시작하는 줄은 그 문장 몫이다
  while(i<lines.length&&!RA_UMARK.test(lines[i])&&!(danseo>0&&/^다만[,，]/.test(lines[i].trim()))) out.push(lines[i++]);
  return [out,i];
}
function raApplyAmend(arts, text, appendix){
  const A=arts.map(a=>({no:a.no,title:a.title,body:a.body,chapter:a.chapter||'',deleted:!!a.deleted}));
  const X=raArr(appendix).map(x=>({...x})); const errors=[];
  const lines=String(text||'').replace(/\r/g,'').split('\n');
  const fullAt=lines.findIndex(l=>/전부를 다음과 같이 개정한다\.$/.test(l.trim()));
  if(fullAt>=0){ const p=raParse(lines.slice(fullAt+1).join('\n')); return {arts:p.articles.map(a=>({...a,deleted:!!a.deleted})), appx:X, full:true, errors}; }
  const start=lines.findIndex(l=>/일부를 다음과 같이 개정한다\.$/.test(l.trim()));
  const endAt=lines.findIndex((l,i)=>i>start&&/^부\s*칙$/.test(l.trim()));
  const body=lines.slice(start+1, endAt<0?lines.length:endAt);
  // 부칙 뒤 별표 블록(별지)
  const appxBlocks=[]; if(endAt>=0){ let cur=null; lines.slice(endAt+1).forEach(ln=>{ const m=ln.match(/^\s*[\[［〔【<＜(（]\s*(별표|별지)\s*([^\]］〕】>＞)）]{0,30}?)\s*[\]］〕】>＞)）]/); if(m){ cur={id:(m[1]+' '+m[2]).replace(/\s+/g,' ').trim(),head:ln.trim(),ls:[]}; appxBlocks.push(cur); } else if(cur&&ln.trim()) cur.ls.push(ln); }); }
  const findA=no=>A.find(a=>raNormNo(a.no)===raNormNo(no));
  const dq=t=>t.replace(/‘/g,'“').replace(/’/g,'”');
  const subst=(txt,a,b)=>{ for(const [x,y] of [[a,b],[dq(a),dq(b)]]){ const k=txt.indexOf(x); if(k<0) continue;
      const h0=Math.max(0,k-1), t1=Math.min(txt.length,k+x.length+1);                       // 바꾼 자리 앞뒤 한 글자까지만 띄어쓰기를 정리한다(원문의 다른 표기는 그대로)
      const mid=(txt.slice(h0,k)+y+txt.slice(k+x.length,t1)).replace(/[ \t]{2,}/g,' ').replace(/\s+([,.])/g,'$1');
      return txt.slice(0,h0)+mid+txt.slice(t1); } return null; };
  // 블록 나누기(빈 줄 기준)
  const blocks=[]; let cur=[]; body.forEach(l=>{ if(!l.trim()){ if(cur.length) blocks.push(cur); cur=[]; } else cur.push(l); }); if(cur.length) blocks.push(cur);
  const mvs={};                                                             // 조 이동은 모아 두었다가 끝에 한꺼번에(맞교환도 맞게)
  blocks.forEach(blk=>{
    const head=blk[0], ls=blk.slice(1); let li=0;
    // 별표 문장
    let m=head.match(/^(별표(?:\s*\d+(?:\s*의\s*\d+)?)?|별지\s*제?\s*[\d\-]+\s*호(?:의\s*\d+)?\s*서식\S*?|별지(?:\s*제?\s*\d+(?:\s*의\s*\d+|\s*-\s*\d+)?(?:\s*호)?)?)(?:을|를)\s+(별지와 같이 한다|별지와 같이 신설한다|삭제한다)\.$/);   // 번호 없는 “별표를 …”, ‘호 서식’ 없이 적은 “별지 1을 …”도 읽는다
    if(m){ const id=m[1].replace(/\s+/g,' ').trim(); const k=X.findIndex(x=>x.id===id);
      if(m[2]==='삭제한다'){ if(k>=0) X.splice(k,1); else errors.push(head); return; }
      const b=appxBlocks.find(x=>x.id===id); if(!b){ errors.push('별지 없음: '+head); return; }
      const nx={id,head:b.head,body:b.ls.join('\n')}; if(k>=0) X[k]=nx; else X.push(nx); return; }
    let L='', lastH=0; const sens=raRtSplit(head); let danseo=sens.filter(x=>/에 단서를 다음과 같이 신설한다$/.test(x)).length;
    sens.forEach(sen=>{
      // 0) 조 이동: “제9조를 제8조로, 제10조를 제9조로 한다”
      if(/^제\s*\d+\s*조(?:의\d+)?(?:을|를) 제\s*\d+\s*조(?:의\d+)?(?:으로|로)(?:, 제\s*\d+\s*조(?:의\d+)?(?:을|를) 제\s*\d+\s*조(?:의\d+)?(?:으로|로))*(?: 한다)?$/.test(sen)){
        [...sen.matchAll(/(제\s*\d+\s*조(?:의\d+)?)(?:을|를) (제\s*\d+\s*조(?:의\d+)?)(?:으로|로)/g)].forEach(x=>{ mvs[raNormNo(x[1])]=raNormNo(x[2]); }); return; }
      let s=sen.replace(/^같은 항(?=\s|제|에)/, ()=>L+(lastH?`제${lastH}항`:'')).replace(/^같은 조(?=\s|제|에|의)/, L).replace(/^(제\s*\d+\s*조(?:의\d+)?)\s+(?=제\d+[항호])/,'$1');
      const mNo=s.match(/^제\s*(\d+)\s*조(?:\s*의\s*(\d+))?/); if(mNo){ L=`제${mNo[1]}조`+(mNo[2]?`의${mNo[2]}`:''); }
      let mm;
      // 1) 제목
      if((mm=s.match(/^(제\S*?조(?:의\d+)?)의 제목 “(.*?)”(?:을|를) “(.*?)”(?:으로|로) 한다$/))){ const a=findA(mm[1]); if(!a){ errors.push(s); return; }
        a.title=String(a.title||'').trim()===mm[2]?mm[3]:dq(mm[3]); return; }   // 현행 제목이 작은따옴표 그대로면 작은따옴표로(큰따옴표를 바꿔 적은 것일 때만 되돌린다 — subst 와 같게)
      // 2) 번호 밀기: “제5조제4항을 제5항으로, 제3항을 제4항으로”
      if((mm=s.match(/^(제\S*?조(?:의\d+)?(?:제\d+항)?)(제\d+[항호])(?:을|를) (제\d+[항호])(?:으로|로)((?:, 제\d+[항호](?:을|를) 제\d+[항호](?:으로|로))*)(?: 한다)?$/))){
        const base=raRtLabel(mm[1]); const a=base&&findA(base.no); if(!a){ errors.push(s); return; }
        const pairs=[[mm[2],mm[3]],...[...mm[4].matchAll(/(제\d+[항호])(?:을|를) (제\d+[항호])(?:으로|로)/g)].map(x=>[x[1],x[2]])];
        let units=raUnits(a.body);
        pairs.forEach(([o,n])=>{ const lv=/항$/.test(o)?'h':'ho', on=+o.match(/\d+/)[0], nn=+n.match(/\d+/)[0];
          const i=units.findIndex(u=>u.lv===lv&&(lv==='h'?u.h===on:(u.h===base.h&&u.ho===on))); if(i<0){ errors.push(s); return; }
          units[i].text=raRtMark(units[i],nn); if(lv==='h') units[i].h=nn; else units[i].ho=nn; });
        a.body=units.map(u=>u.text).join('\n'); lastH=base.h||lastH; return; }
      // 4) 단서 삭제·신설
      if((mm=s.match(/^(.+?) 단서를 삭제한다$/))){ const lb=raRtLabel(mm[1]); const a=lb&&findA(lb.no); if(!a){ errors.push(s); return; }
        const units=raUnits(a.body), i=raRtFind(units,lb); if(i<0){ errors.push(s); return; }
        const d=units[i].text.search(/(^|\s)다만[,，]/); if(d<0){ errors.push(s); return; } units[i].text=units[i].text.slice(0,d).trim(); a.body=units.map(u=>u.text).join('\n'); lastH=lb.h||lastH; return; }
      if((mm=s.match(/^(.+?)에 단서를 다음과 같이 신설한다$/))){ const lb=raRtLabel(mm[1]); const a=lb&&findA(lb.no); if(!a){ errors.push(s); return; }
        const units=raUnits(a.body), i=raRtFind(units,lb); if(i<0){ errors.push(s); return; }
        danseo--; let got; [got,li]=raRtTake(ls,li,'',danseo); units[i].text=units[i].text.trimEnd()+' '+got.join('\n'); a.body=units.map(u=>u.text).join('\n'); lastH=lb.h||lastH; return; }
      // 3) 단위·조 삭제 — “… 중 “A”를 삭제한다”(글귀 삭제)는 6)에서 읽는다
      if((mm=s.match(/^([^“]+?)(?:을|를) 삭제한다$/))){ const lb=raRtLabel(mm[1]); const a=lb&&findA(lb.no); if(!a){ errors.push(s); return; }
        if(!lb.h&&!lb.ho&&!lb.mk){ a.deleted=true; a.body=''; a.title=''; return; }
        const units=raUnits(a.body), i=raRtFind(units,lb); if(i<0){ if(units.some(u=>u.lv==='h'&&u.h===lb.h&&RA_DELMARK.test(u.text))) return; errors.push(s); return; }
        const mk=units[i].lv==='h'?RA_HANG[units[i].h-1]||'':(units[i].text.match(RA_UMARK)||[''])[0]; if(!RA_DELMARK.test(units[i].text)) units[i].text=mk.trim()+' 삭제';   // 번호는 남기고 “삭제”(이미 “② 삭제 <2024. 1. 1.>”면 날짜 표기째 그대로)
        let e=i+1; while(e<units.length&&(lb.mk?false:lb.ho?units[e].lv==='mk':units[e].lv!=='h'&&units[e].lv!=='b')) e++;   // 아래 단위도 함께
        units.splice(i+1,e-i-1); a.body=units.map(u=>u.text).join('\n'); lastH=lb.h||lastH; return; }
      // 5) 신설: “제15조에 제7항을 다음과 같이 신설한다” / “제15조제1항에 제4호 및 제5호를 각각 …” / “제7조의2를 다음과 같이 신설한다”
      if((mm=s.match(/^(.+?)에 ((?:제\d+[항호]|[가-하]목)(?:[·] ?(?:제\d+[항호]|[가-하]목))*(?: 및 (?:제\d+[항호]|[가-하]목))?)(?:을|를) (?:각각 )?다음과 같이 신설한다$/))){
        const lb=raRtLabel(mm[1]); const a=lb&&findA(lb.no); if(!a){ errors.push(s); return; }
        const names=mm[2].split(/·| 및 /).map(x=>x.trim()); let units=raUnits(a.body);
        for(const nm of names){ let got; [got,li]=raRtTake(ls,li,'',danseo); if(!got.length){ errors.push(s); break; }
          const lv=/항$/.test(nm)?'h':/호$/.test(nm)?'ho':'mk', n=lv==='mk'?'가나다라마바사아자차카타파하'.indexOf(nm[0])+1:+nm.match(/\d+/)[0];
          if(!raRtInsertUnit(units, lv, lv==='h'?0:lb.h, lv==='mk'?lb.ho:0, n, got.join('\n'))){ errors.push(s); break; } }
        a.body=units.map(u=>u.text).join('\n'); lastH=lb.h||lastH; return; }
      if((mm=s.match(/^(.+?)(?:을|를) 다음과 같이 (신설한다|한다)$/))){ const lb=raRtLabel(mm[1]); if(!lb){ errors.push(s); return; }
        const artLevel=!lb.h&&!lb.ho&&!lb.mk&&ls[li]&&/^제\s*\d+\s*조/.test(ls[li]);
        if(artLevel||mm[2]==='신설한다'&&!lb.h&&!lb.ho&&!lb.mk){ const rest=ls.slice(li); li=ls.length;
          const hm=(rest[0]||'').match(/^제\s*\d+\s*조(?:\s*의\s*\d+)?\s*(?:\(((?:[^()]|\([^()]*\))*)\))?\s*(.*)$/); if(!hm){ errors.push(s); return; }
          const na={title:(hm[1]||'').trim(), body:[hm[2]||'',...rest.slice(1)].filter(x=>x.trim()).join('\n')};
          const a=findA(lb.no); if(a){ a.title=na.title; a.body=na.body; a.deleted=false; } else { A.push({no:lb.no,title:na.title,body:na.body,chapter:'',deleted:false}); A.sort((x,y)=>raCmp(x.no,y.no)); } return; }
        const a=findA(lb.no); if(!a){ errors.push(s); return; }
        const units=raUnits(a.body), i=raRtFind(units,lb); let got; [got,li]=raRtTake(ls,li,'',danseo); if(!got.length){ errors.push(s); return; }
        if(i<0){ if(lb.h) raRtInsertUnit(units,'h',0,0,lb.h,got.join('\n')); else { errors.push(s); return; } } else units[i].text=got.join('\n');
        a.body=units.map(u=>u.text).join('\n'); lastH=lb.h||lastH; return; }
      // 6) 글자 바꾸기: “제15조제2항·제3항 및 제4항 중 “A”를 각각 “B”로 한다” / “… 중 “A”를 삭제한다”
      if((mm=s.match(/^(.+?) 중 “(.*?)”(?:을|를) (각각 )?(?:“(.*?)”(?:으로|로) 한다|삭제한다)$/))){
        const labels=mm[1].split(/·| 및 /).map(x=>x.trim()).map(x=>/^제\d+조/.test(x)?x:L+x);
        const every=!!mm[3]&&labels.length===1; mm.splice(3,1);          // 단위 하나에 “각각” — 그 단위 안의 모든 자리(raSubstAll)
        for(const lt of labels){ const lb=raRtLabel(lt); const a=lb&&findA(lb.no); if(!a){ errors.push(s); return; }
          const units=raUnits(a.body), i=raRtFind(units,lb); if(i<0){ errors.push(s); return; }
          let t=units[i].text; const d=t.search(/(^|\s)다만[,，]/);
          const applyTo=(seg)=>{ if(!every) return subst(seg, mm[2], mm[3]==null?'':mm[3]); for(const [x,y] of [[mm[2],mm[3]||''],[dq(mm[2]),dq(mm[3]||'')]]) if(seg.includes(x)) return seg.split(x).join(y); return null; };
          if(lb.part==='단서'&&d>=0){ const r=applyTo(t.slice(d)); if(r==null){ errors.push(s); return; } t=t.slice(0,d)+r; }
          else if(lb.part==='본문'&&d>=0){ const r=applyTo(t.slice(0,d)); if(r==null){ errors.push(s); return; } t=r+t.slice(d); }
          else { const r=applyTo(t); if(r==null){ errors.push(s); return; } t=r; }
          units[i].text=t; a.body=units.map(u=>u.text).join('\n'); lastH=lb.h||lastH; }
        return; }
      errors.push(s);
    });
    if(li<ls.length) errors.push('남은 줄: '+ls.slice(li).join(' / ').slice(0,80));
  });
  return {arts:raMvApply(A, mvs, false), appx:X, full:false, errors};   // 인용 정정은 개정문 문장이 이미 했으니 번호만 바꾼다
}
// 왕복 비교용 정규화 — 띄어쓰기와 따옴표 모양 차이, 끝 항을 지운 것과 “삭제”로 남긴 것은 같은 개정으로 본다
function raRtNorm(a){
  if(!a||a.deleted) return 'X';
  const n=t=>String(t||'').replace(/[“”‘’']/g,'"').replace(/\s+/g,' ').replace(/ \./g,'.').trim();   // 개정문은 인용 속 “ ”를 ‘ ’로 바꿔 쓰므로 따옴표 종류는 같게 본다
  const us=raUnits(a.body).map(u=>({lv:u.lv, t:n(u.text)}));
  const D=RA_DELMARK;
  for(let i=us.length-1;i>=0;i--){ const u=us[i], nx=us[i+1];       // 조 끝의 항, 각 항 끝의 호(다음 항이 이어져도)
    if(us.length>1&&D.test(u.t)&&(u.lv==='ho'?!nx||(nx.lv!=='ho'&&nx.lv!=='mk'):!nx)) us.splice(i,1); }
  us.forEach(u=>{ if(D.test(u.t)) u.t=u.t.replace(/\s*[<＜(（〔\[][^>＞)）〕\]]{0,30}[>＞)）〕\]]$/,'').replace(/\s*삭\s*제$/,' 삭제'); });   // 가운데 “② 삭제 <2024. 1. 1.>”의 날짜 표기는 개정문이 쓰지 않는 편집 표기 — “② 삭제”와 같게 본다
  return n(a.title)+'|'+us.map(u=>u.t).join('\n');
}
// 지금 수정안으로 만든 개정문을 현행에 적용해 수정안과 견준다 → {ok, n, nx, diffs:[{no, exp, got}], errors}
function raRoundTrip(){
  if(!_raArts||RA.amend.repeal) return null;
  const law=raDocLaw(raDocCtx('amend')); const res=raApplyAmend(_raArts.articles, law, raArr(_raArts.appendix));
  const exp=raAmendFullText(), grp=xs=>{ const m=new Map(); xs.forEach(a=>{ const k=raNormNo(a.no); if(!m.has(k)) m.set(k,[]); m.get(k).push(a); }); return m; };
  const want=grp(exp?exp.arts:[]), got=grp(res.arts);                 // 조 번호가 겹치는 내규(서식 속 협약서 조문 등)는 같은 번호 안의 순서로 짝짓는다
  const diffs=[]; const nos=new Set([...want.keys(),...got.keys()]);
  nos.forEach(no=>{ const ws=(want.get(no)||[]).slice(), gs=(got.get(no)||[]).slice();
    if(ws.length>1||gs.length>1){ for(let k=ws.length-1;k>=0;k--){ const j=gs.findIndex(g=>raRtNorm(g)===raRtNorm(ws[k])); if(j>=0){ ws.splice(k,1); gs.splice(j,1); } } }   // 번호가 겹치면 순서가 아니라 내용으로 짝짓는다
    for(let k=0;k<Math.max(ws.length,gs.length);k++){ const w=ws[k], g=gs[k]; if(raRtNorm(w)!==raRtNorm(g)) diffs.push({no, exp:w?raArtText(w):'(없음)', got:g?raArtText(g):'(없음)'}); } });
  const wx=raAppxAll(), nx=s=>String(s||'').replace(/\s+/g,' ').trim();
  // 같은 이름의 별표가 둘 이상 실린 내규(옛 별표·부칙 속 별표)가 있어 이름이 아니라 같은 이름 안의 순서로 짝짓는다
  const ax={}; res.appx.forEach(x=>{ (ax[x.id]=ax[x.id]||[]).push(x); }); const used={};
  wx.forEach(x=>{ const k=used[x.id]=(used[x.id]||0)+1, g=(ax[x.id]||[])[k-1]; if(!g||nx(g.body)!==nx(x.body)) diffs.push({no:x.id, exp:raXText(x), got:g?raXText(g):'(없음)'}); });
  Object.entries(ax).forEach(([id,gs])=>gs.slice(used[id]||0).forEach(x=>diffs.push({no:x.id, exp:'(없음)', got:raXText(x)})));
  const warns=RA.amend.lawStyle==='art'||res.full?[]:raEffAll().filter(ch=>!ch.mvonly&&ch.type==='modify').flatMap(ch=>raAmendSentences(raOld(ch.no),ch).warns||[]);   // 통과를 막지 않는 주의(밀린 번호의 옛 인용)
  return {ok:!diffs.length&&!res.errors.length, n:raEffChanges().length, nx:raEffAppx().length, diffs, errors:res.errors, full:res.full, warns};
}
function raRtView(){
  const A=RA.amend; if(!A.rt) return `<div class="ra-meta">개정문을 현행에 다시 적용해 수정안과 같은지 확인합니다. 개정문의 문형이 수정안을 빠짐없이 담았는지 보여 줍니다.</div>`;
  const r=A.rt, wn=raArr(r.warns).length?`<div class="ra-note">${raIc('alert')}<span>${raArr(r.warns).slice(0,4).map(_e).join('<br>')}</span></div>`:'';
  if(r.ok) return `<div class="ra-ok">${raIc('check')}개정문을 현행에 적용한 결과가 수정안과 일치합니다(조 ${r.n}개${r.nx?`·별표 ${r.nx}개`:''}${r.full?', 전부개정':''}).</div>`+wn;
  return `<div class="ra-err">${raIc('alert')}개정문을 적용한 결과가 수정안과 ${r.diffs.length}곳 다릅니다${r.errors.length?` · 읽지 못한 문장 ${r.errors.length}개`:''}. “조 단위” 문형으로 바꾸거나 수정안을 확인하세요.</div>`+
    r.diffs.slice(0,6).map(d=>`<div class="ra-chg-b" style="margin-top:6px"><div class="ra-old"><div class="ra-lab">수정안 ${_e(/^별/.test(d.no)?d.no:raLbl(d.no))}</div>${_e(d.exp).replace(/\n/g,'<br>')}</div><div class="ra-new"><div class="ra-lab">개정문 적용 결과</div>${_e(d.got).replace(/\n/g,'<br>')}</div></div>`).join('')+
    (r.errors.length?`<div class="ra-meta">읽지 못한 문장: ${r.errors.slice(0,4).map(_e).join(' / ')}</div>`:'')+wn;
}
function raRtRun(){ const A=RA.amend; A.rt=raRoundTrip(); _raSave(); const b=document.getElementById('raRt'); if(b) b.innerHTML=raRtView(); raChkSumRefresh(); return A.rt; }
// 개정 규모 → 일부개정/전부개정 권고(고친 조가 전체의 절반 이상이면 전부개정을 검토)
// ── 규정 폐지 ── 조문을 고치지 않고 규정 전체를 없앤다: 폐지안·폐지 이유서·심의안건서를 만들고, 이 규정을 인용하는 다른 내규를 알려 준다
function raRepealSaid(t,title){ const m=String(t||'').match(/^\s*[「“"']?(.{1,60}?)[」”"']?\s*(?:전부|전체|자체)?\s*(?:을|를)?\s*폐지(?:안|하|해|할|시|$|\s|[.!])/); if(!m||/제\s*\d+\s*(?:조|장|항)|별표|별지|서식|조항/.test(t)) return false;
  const k=raRegKey(m[1].replace(/[을를]$/,'')); return k===raRegKey(title)||/^(?:이|본)?(?:내규|규정|규칙|지침|세칙|요령)(?:을|를)?$/.test(k); }
function raRepealOn(on){ if(on&&(raEffChanges().length+raEffAppx().length)&&!confirm('지금까지 고친 조문은 폐지안에 쓰이지 않습니다. 폐지안으로 바꿀까요?')) return; const A=RA.amend; A.repeal=!!on; if(on&&!A.purpose) A.purpose=`「${raPlainTitle(A.title)}」${raEul(raPlainTitle(A.title))} 폐지하려는 것임.`; A.lint=null; A.review=null; A.rt=null; if(!on) A.repealRefs=[]; raDirty('amend'); _raSave(); raRerender('amend');
  if(on) raRepealFind().then(()=>{ _raSave(); raRerender('amend'); }); }
async function raRepealFind(){ const A=RA.amend; if(!_raArts||A.pasted){ A.repealRefs=[]; return []; }
  const nos=raArr(_raArts.articles).filter(a=>!a.deleted).map(a=>a.no), d=await raPost('/api/regagent/impact',{slug:A.slug,nos,moves:{}});
  if(RA.amend!==A) return []; A.repealRefs=d&&d.success?raArr(d.mentions).map(m=>({reg:m.reg,slug:m.slug,count:m.count,arts:[...new Set(raArr(m.hits).map(h=>h.no))].slice(0,8)})):[]; return A.repealRefs; }
function raRepealRefLine(r){ return `「${raPlainTitle(r.reg)}」 ${r.arts.map(raLbl).join('·')}${r.count>r.arts.length?' 등':''}`; }
function raRepealSpan(){ const L=raArr(_raArts&&_raArts.articles).filter(a=>!a.deleted), x=raArr(_raArts&&_raArts.appendix).length; return `전문(${L.length?`${raLbl(L[0].no)}부터 ${raLbl(L[L.length-1].no)}까지`:'조문'}${x?`, 별표·서식 ${x}개`:''})`; }
function raRepealMain(c){ const A=RA.amend, R=raArr(A.repealRefs);
  return [`「${c.title}」 ${raRepealSpan()}을 폐지함`].concat(R.length?[`이 ${c.kind}${raJosa(c.kind,['을','를'])} 인용하는 다른 ${RA_ORG.reg_word} ${R.length}개의 해당 조문을 함께 정비할 필요가 있음: ${R.slice(0,6).map(raRepealRefLine).join(', ')}${R.length>6?' 외':''}`]:[]); }
function raRepealRefs(){ const A=RA.amend, R=raArr(A.repealRefs), W=_e(RA_ORG.reg_word);
  return R.length?`<p class="ra-hint">이 ${W}${raJosa(RA_ORG.reg_word,['을','를'])} 인용하는 다른 ${W} ${R.length}개가 있습니다. 폐지하면 인용할 곳이 없어지니 함께 고치세요.</p><ul class="ra-terms-defs">${R.slice(0,30).map(r=>`<li>${_e(raRepealRefLine(r))} <span class="ra-hint">${r.count}곳</span></li>`).join('')}</ul>`
    :`<p class="ra-hint">${A.pasted?`붙여 넣은 원문이라 이 규정을 인용하는 다른 ${W}는 찾지 못합니다.`:`이 ${W}${raJosa(RA_ORG.reg_word,['을','를'])} 조 번호로 인용하는 다른 ${W}는 찾지 못했습니다.`}</p>`; }
function raRepealCard(){ const A=RA.amend;
  return `<div class="ra-ok">${raIc('check')}이 ${_e(RA_ORG.reg_word)} 전체를 폐지하는 안을 만듭니다. 조문은 고치지 않습니다.</div>`+
    `<div class="ra-grid2"><label class="ra-f"><span>폐지 이유</span><textarea class="ra-ta" rows="3" placeholder="예) 「인사규정」으로 통합하기 위하여 폐지하려는 것임." oninput="raSet('amend.purpose',this.value)">${_e(A.purpose)}</textarea></label>`+
    `<label class="ra-f"><span>시행일</span>${raIn('amend.effective',A.effective,'비우면 “발령한 날”')}</label></div>`+
    `<label class="ra-f"><span>부칙 ${raTip('비우면 시행일만 적습니다. 폐지 당시 진행 중인 업무가 있으면 경과조치를 적으세요.')}</span><textarea class="ra-ta" rows="2" oninput="raSet('amend.addenda',this.value)">${_e(A.addenda)}</textarea></label>`+
    raRepealRefs()+`<div class="ra-row"><button class="svc-btn ghost" onclick="raRepealOn(false)">폐지하지 않고 개정으로 돌아가기</button></div>`; }
function raAmendScale(){
  const A=RA.amend; const total=_raArts?_raArts.articles.filter(a=>!a.deleted).length:0;
  const n=raEffChanges().length, nx=raEffAppx().length; const ratio=total?n/total:0;
  return {total, n, nx, ratio, full:total>=4&&ratio>=2/3};            // 「내규관리규칙」 제6조: 3분의 2 이상이면 전부개정
}
// 개정문 미리보기(수정안 카드 아래 한 줄)
function raSenPreview(c){
  if(RA.amend.lawStyle==='art') return '';
  const r=raAmendSentences(c.type==='insert'?null:raOld(c.no), c);
  return r.head?`<div class="ra-sen">${raIc('doc')}<span>${_e(r.head)}</span></div>`:'';
}

// ── 부칙 도우미 — 시행일·적용례·경과조치·다른 내규의 개정 ─────────────────────────
function raAb(mode){ const S=RA[mode]; if(!S.ab) S.ab={eff:'issue',date:'',months:'3',apply:false,applyWhat:'',trans:false,other:false}; return S.ab; }
function raAbSet(mode,k,v){ raAb(mode)[k]=v; _raSave(); const b=document.getElementById('raAbPrev'); if(b) b.textContent=raAbBuild(mode); }
// 영향 분석에서 나온 다른 내규의 조 인용 정정 → [{reg, lines:[“…”를 “…”로 한다.]}]
function raAbOther(){
  const I=RA.amend.impact; if(!I||!I.outer) return [];
  return I.outer.map(o=>{
    const lines=[];
    o.hits.forEach(h=>{ if(!h.suggest) return; const to=raNormNo((h.suggest.split('→')[1]||'')); if(!to) return;
      const k=raKey(h.cites); const re=new RegExp('제\\s*'+k[0]+'\\s*조'+(k[1]?'\\s*의\\s*'+k[1]:'(?!\\s*의\\s*\\d)'));
      const nt=h.text.replace(re, raLbl(to)); if(nt===h.text) return;
      const s=`${raLbl(h.no)} 중 “${h.text}”${raEul(h.text)} “${nt}”${raRo(nt)} 한다.`; if(!lines.includes(s)) lines.push(s); });
    return {reg:o.reg, lines};
  }).filter(x=>x.lines.length);
}
function raAbBuild(mode){
  const S=RA[mode], B=raAb(mode);
  const title=S.title||(mode==='enact'?'○○규칙':'○○규정'); const kind=raKind(title), jo=raJosa(kind);
  const when=B.eff==='date'&&String(B.date).trim()?`${String(B.date).trim()}부터`:B.eff==='after'?`발령 후 ${Math.max(1,+B.months||3)}개월이 경과한 날부터`:'발령한 날부터';
  const items=[['시행일',[`이 ${kind}${jo} ${when} 시행한다.`]]];
  if(B.apply){
    const first=mode==='amend'?(raEffAll().find(c=>c.type!=='delete'&&!c.mvfix&&!c.mvonly)||{}).nno:'';     // 실제로 바뀐 첫 조(옮겼으면 새 번호)
    const subj=first?`${raLbl(first)}의 개정규정은`:`이 ${kind}${jo}`;
    items.push(['적용례',[`${subj} 이 ${kind} 시행 이후 최초로 ${String(B.applyWhat||'').trim()||'○○하는 경우'}부터 적용한다.`]]);
  }
  if(B.trans) items.push(['경과조치',[mode==='enact'
    ?`이 ${kind} 시행 전에 종전의 지침·관행에 따라 한 행위는 이 ${kind}에 따라 한 것으로 본다.`
    :`이 ${kind} 시행 당시 종전의 규정에 따라 한 처분·절차, 그 밖의 행위는 이 ${kind}의 개정규정에 따라 한 것으로 본다.`]]);
  if(B.other&&mode==='amend'){
    const O=raAbOther();
    if(O.length) items.push([`다른 ${RA_ORG.reg_word||'내규'}의 개정`, O.flatMap((o,i)=>[`${O.length>1?RA_HANG[i]+' ':''}${raPlainTitle(o.reg)} 일부를 다음과 같이 개정한다.`, ...o.lines])]);
  }
  if(items.length===1) return items[0][1][0];
  return items.map(([t,ls],i)=>`제${i+1}조(${t}) ${ls[0]}`+(ls.length>1?'\n'+ls.slice(1).join('\n'):'')).join('\n');
}
function raAbView(mode){
  const B=raAb(mode), nOther=mode==='amend'?raAbOther().length:0;
  const r=(v,l)=>`<label class="ra-chk"><input type="radio" name="raAbEff${mode}" ${B.eff===v?'checked':''} onchange="raAbSet('${mode}','eff','${v}')"> ${l}</label>`;
  const c=(k,l,dis)=>`<label class="ra-chk${dis?' dis':''}"><input type="checkbox" ${B[k]&&!dis?'checked':''} ${dis?'disabled':''} onchange="raAbSet('${mode}','${k}',this.checked)"> ${l}</label>`;
  return `<details class="ra-det ra-ab"${B.open?' open':''} ontoggle="raAb('${mode}').open=this.open;_raSave()"><summary>${raIc('bulk')}부칙 도우미 ${raTip('시행일·적용례·경과조치·다른 내규의 개정을 표준 문형으로 만듭니다. 항목이 둘 이상이면 “제1조(시행일)”처럼 조로 나눕니다.')}</summary>`+
    `<div class="ra-ab-g"><div><div class="ra-lab">시행일</div>${r('issue','발령한 날')}${r('date','날짜 지정')}<input class="ra-in sm" style="max-width:140px" aria-label="시행일 날짜" placeholder="2027년 1월 1일" value="${_e(B.date)}" oninput="raAbSet('${mode}','date',this.value)">`+
    `${r('after','발령 후')}<input class="ra-in sm" style="max-width:56px" type="number" inputmode="numeric" aria-label="발령 후 몇 개월" min="1" max="24" value="${_e(B.months)}" oninput="raAbSet('${mode}','months',this.value)"> 개월</div>`+
    `<div><div class="ra-lab">덧붙일 조항</div>${c('apply','적용례')}<input class="ra-in sm" style="max-width:200px" aria-label="적용례 대상" placeholder="예) 출장을 명하는 경우" value="${_e(B.applyWhat)}" oninput="raAbSet('${mode}','applyWhat',this.value)">`+
    `${c('trans','경과조치')}${mode==='amend'?c('other',`다른 ${_e(RA_ORG.reg_word||'내규')}의 개정${nOther?` (${nOther}개)`:''}`,!nOther)+(nOther?'':raTip('영향 분석에서 이동표로 다른 내규의 조 인용 정정이 나오면 쓸 수 있습니다.')):''}</div></div>`+
    `<pre class="ra-ab-p" id="raAbPrev">${_e(raAbBuild(mode))}</pre><div class="ra-row"><button class="svc-btn sm yes" onclick="raAbApply('${mode}')">부칙에 넣기</button></div></details>`;
}
function raAbApply(mode){
  const t=raAbBuild(mode);
  if(mode==='enact'){ const D=RA.enact.draft; if(!D) return; if(D.addenda.trim()&&D.addenda.trim()!==t&&!confirm('지금 부칙을 도우미 내용으로 바꿀까요?')) return; D.addenda=t; }
  else{ const A=RA.amend; if(String(A.addenda||'').trim()&&A.addenda.trim()!==t&&!confirm('지금 부칙을 도우미 내용으로 바꿀까요?')) return; A.addenda=t; }
  raDirty(mode); _raSave(); raRerender(mode); _toast('부칙을 넣었습니다.');
}

// ── 표준 조문 — 위원회·비밀 유지·세부사항 위임 등 자주 쓰는 조문 문형(org_config.json clauses로 바꿀 수 있음) ──
const RA_CLAUSES=[
  {t:'위원회의 설치', b:'① ○○에 관한 사항을 심의하기 위하여 {org} 소속으로 ○○위원회(이하 “위원회”라 한다)를 둔다.\n② 위원회는 다음 각 호의 사항을 심의한다.\n1. ○○에 관한 사항\n2. 그 밖에 위원장이 필요하다고 인정하는 사항'},
  {t:'위원회의 구성', b:'① 위원회는 위원장 1명을 포함하여 ○명 이내의 위원으로 구성한다.\n② 위원장은 {deputy:이} 되고, 위원은 ○○ 중에서 {head:이} 지명하는 사람이 된다.\n③ 위원회의 사무를 처리하기 위하여 간사 1명을 두며, 간사는 소관부서의 장이 된다.'},
  {t:'위원회의 운영', b:'① 위원장은 위원회의 회의를 소집하고 그 의장이 된다.\n② 위원회의 회의는 재적위원 과반수의 출석으로 개의하고, 출석위원 과반수의 찬성으로 의결한다.\n③ 위원장은 긴급하거나 부득이한 사유가 있으면 서면으로 심의·의결할 수 있다.'},
  {t:'위원의 제척·기피·회피', b:'① 위원은 다음 각 호의 어느 하나에 해당하는 경우에는 해당 안건의 심의·의결에서 제척된다.\n1. 위원이 해당 안건의 당사자이거나 당사자와 친족 관계에 있는 경우\n2. 위원이 해당 안건에 관하여 자문·용역 등을 한 경우\n② 당사자는 위원에게 공정한 심의를 기대하기 어려운 사정이 있으면 기피 신청을 할 수 있다.\n③ 위원은 제1항 각 호에 해당하면 스스로 해당 안건의 심의·의결에서 회피하여야 한다.'},
  {t:'비밀 유지', b:'이 {kind}에 따른 업무에 종사하거나 종사하였던 사람은 업무상 알게 된 비밀을 누설하거나 목적 외의 용도로 사용해서는 아니 된다.'},
  {t:'서식', b:'이 {kind}의 시행에 필요한 서식은 별지와 같다.'},
  {t:'세부사항', b:'이 {kind}에서 정한 사항 외에 ○○에 필요한 세부사항은 {head:이} 따로 정한다.'},
  {t:'재검토기한', b:'{head:은} 이 {kind}에 대하여 ○○○○년 ○월 ○일을 기준으로 매 3년이 되는 시점마다 그 타당성을 검토하여 개선 등의 조치를 하여야 한다.'},
];
function raClauses(){ return Array.isArray(RA_ORG.clauses)&&RA_ORG.clauses.length?RA_ORG.clauses.filter(x=>x&&x.t&&x.b):RA_CLAUSES; }
function raClauseFmt(b, kind){
  const P={'이':['이','가'],'은':['은','는'],'을':['을','를']};
  const V={org:RA_ORG.org_name||'○○', head:RA_ORG.head||'기관장', deputy:RA_ORG.deputy||'부기관장', kind};
  return String(b).replace(/\{(org|head|deputy|kind)(?::(이|은|을))?\}/g,(m,k,p)=>V[k]+(p?raJosa(V[k],P[p]):''));
}
function raClausePick(mode){
  return `<select class="ra-in sm" aria-label="표준 조문 넣기" style="max-width:190px" onchange="if(this.value!=='')raClauseIns('${mode}',+this.value);this.value=''"><option value="">＋ 표준 조문 넣기</option>${raClauses().map((c,i)=>`<option value="${i}">${_e(c.t)}</option>`).join('')}</select>`;
}
function raClauseIns(mode, i){
  const c=raClauses()[i]; if(!c) return;
  if(mode==='enact'){
    const E=RA.enact, D=E.draft; if(!D) return;
    const body=raClauseFmt(c.b, raKind(E.title)); const p=raParse(D.text);
    if(p.articles.some(a=>a.title===c.t)&&!confirm(`“${c.t}” 조가 이미 있습니다. 하나 더 넣을까요?`)) return;
    // 맨 끝의 세부사항·재검토기한 조는 그대로 맨 끝에 두고 그 앞에 넣는다(뒤 조는 번호를 하나씩 미룬다, 붙인 조는 인용이 없어 안전)
    const tailRe=/^(세부사항|재검토기한|위임)$/; let k=p.articles.length;
    while(k>0&&tailRe.test(p.articles[k-1].title)&&!tailRe.test(c.t)) k--;
    const pos=k<p.articles.length&&p.articles.slice(k).every(a=>!raKey(a.no)[1]);
    const n=pos?raKey(p.articles[k].no)[0]:p.articles.reduce((m,a)=>Math.max(m,raKey(a.no)[0]),0)+1;
    const arts=p.articles.map(a=>({...a}));
    if(pos) arts.slice(k).forEach(a=>{ a.no=String(raKey(a.no)[0]+1); });
    arts.splice(pos?k:arts.length,0,{no:String(n), title:c.t, body, chapter:(arts[(pos?k:arts.length)-1]||{}).chapter||''});
    D.text=[raDraftText(arts),p.addenda,p.appendix].filter(Boolean).join('\n\n'); raDirty('enact');      // 조문 칸에 함께 적은 부칙·별표를 잃지 않게
    _raSave(); raRerender('enact'); _toast(`제${n}조(${c.t})를 넣었습니다. ○○ 자리를 채우세요.`);
  }else{
    const A=RA.amend; if(!_raArts){ _toast('먼저 내규를 불러오세요.'); return; }
    const body=raClauseFmt(c.b, raKind(A.title));
    const n=[..._raArts.articles.map(a=>a.no),...A.changes.map(x=>x.no)].reduce((m,no)=>Math.max(m,raKey(no)[0]),0)+1;
    A.changes.push({type:'insert', no:String(n), title:c.t, body, why:'표준 조문'}); A.changes.sort((x,y)=>raCmp(x.no,y.no));
    raDirty('amend', true); _raSave(); raRerender('amend'); _toast(`제${n}조(${c.t})를 신설안으로 넣었습니다. 위치를 옮기려면 조 번호를 바꾸세요.`);
  }
}
// ── 공문서 문서(이유서·사전예고문·의견수렴 공고·사전검토 의견서) ─────────────────────────
// 내용은 하나의 개요(outline)로 만들고 화면·복사·문서 파일용 글을 그 개요에서 만든다.
// 표기는 행정업무운영편람 기준: 날짜 “2026. 10. 6.”, 기간 “∼” 붙여 씀, “붙임  … 1부.  끝.”(쌍점 없음, 두 칸)
function raOutText(o){
  const L=[o.title,''];
  if(o.lead) L.push(o.lead,'');
  o.items.forEach((it,i)=>{ L.push(`${i+1}. ${it.t}`); (it.s||[]).forEach((x,j)=>L.push(`  ${RA_GANA(j)}. ${x}`)); L.push(''); });
  L.push(o.tail||'끝.');
  return L.join('\n');
}
const RA_BUNIM='붙임  신구조문대비표 1부.  끝.';
function raBunim(c){ return c.mode==='enact'?'붙임  제정안 1부.  끝.':RA_BUNIM; }
function raOutReason(c){
  const main=raMainItems(c);
  return {title:`「${c.title}」 ${c.word} 이유서`, items:[
    {t:`${c.word} 이유`, s:[c.purpose||`○○에 필요한 사항을 정하기 위하여 「${c.title}」${raEul(c.title)} ${c.word}하려는 것임.`]},
    {t:'주요 내용', s:main.length?main:['○○']},
    {t:'관련 근거', s:[...(raRef('basis')?[`「${raRules()}」 ${raRef('basis')}`]:[]),...raBasisList(c,c.mode)]},
    ...(raAlioRefList(c.mode).length?[{t:'다른 공공기관 사례(알리오 공시 내부규정)', s:raAlioRefList(c.mode).slice(0,6).map(raAlioRefLine)}]:[]),
    {t:'행정사항', s:raAgendaEtc(c,c.mode).filter(x=>!/^관련 근거:/.test(x))},   // 심의안건서 “관련근거 및 기타사항”과 같은 내용
  ], tail:raBunim(c)};
}
// 주요 내용: 입력한 것이 없으면 조문·수정안에서 만든다(이유서·예고문·공고가 같은 목록을 쓴다)
function raMainItems(c){ return c.main.length?c.main:(c.mode==='enact'?c.arts.filter(a=>!/^(목적|정의|용어의 정의|적용\s*범위)$/.test(String(a.title||'').trim())).map(a=>`${a.title}에 관한 사항을 정함(안 ${raLbl(a.no)})`):c.changes.map(ch=>{ const nn=c.full?((raFullRenumber(raAmendFullText())||{map:{}}).map[raNormNo(ch.no)]):(ch.nno||ch.no);   // 전부개정은 새 조 번호로
      if(ch.mvonly) return `${raLbl(ch.no)}${raEul(raLbl(ch.no))} ${raLbl(ch.nno)}${raRo(raLbl(ch.nno))} 이동`;
      if(ch.mvfix) return `${ch.title||raLbl(ch.no)} 조 인용 정정(안 ${raLbl(nn||ch.no)})`;
      if(ch.type==='delete'){ const ot=(ch.title||(raOld(ch.no)||{}).title||'').trim(); return `${ot?ot+' 조항':raLbl(ch.no)} 삭제(현행 ${raLbl(ch.no)})`; }   // “파견근무 조항 삭제(현행 제11조)”
      const o=ch.type==='insert'?null:raOld(ch.no), q=o?raQtyDiff(o.body,ch.body):null;     // 금액·기간·비율이 바뀌면 “(3만원 → 5만원)”
      const qd=q&&q.from.length&&q.to.length&&q.from.length<=3?`(${q.from.join('·')} → ${q.to.join('·')})`:'';
      return `${ch.title||raLbl(ch.no)} ${ch.type==='insert'?'신설':qd?'조정'+qd:'정비'}(안 ${raLbl(nn||ch.no)})`; }).concat(raArr(c.appx).map(raAppxMain))); }
// 별표·서식 수정의 주요 내용 한 줄: “별표 2(국내여비지급표) 조정(25,000원 → 30,000원)”. 표의 숫자는 단위 없이 적히므로 “(단위 : 원)”을 찾아 붙인다
// 표에서 뽑은 이름을 문장에 맞게 — 글머리표를 떼고, 벌려 쓴 제목(“특 별 휴 가”)을 붙인다
function raTidyLabel(s){ return String(s||'').replace(/[◦○●▪▫■□◇◆※▶▷•]/g,' ').replace(/(?<![가-힣])[가-힣](?:\s[가-힣])+(?![가-힣])/g,w=>w.replace(/\s/g,'')).replace(/\s+/g,' ').trim(); }
function raAppxMain(x){
  const o=raOldX(x.id), nm=o?raTidyLabel(raAppxTitle(o)).replace(/\s*[(（][^()（）]*관련[^()（）]*[)）]\s*$/,''):'', lb=x.id+(nm&&nm!==x.id?`(${nm})`:'');
  if(x.type==='delete') return `${lb} 삭제`;
  if(!o) return `${lb} 신설`;
  const unit=((o.body+'\n'+x.body).match(/단위\s*[:：]\s*([^)）\s]{1,6})/)||[])[1]||'';
  const num=l=>/^[\d,.]+$/.test(String(l).trim()), bag=t=>String(t||'').split(/[\n|]/).map(l=>l.trim()).filter(num);
  const a=bag(o.body), b=bag(x.body), rm=a.slice(), ad=[];
  b.forEach(v=>{ const k=rm.indexOf(v); if(k>=0) rm.splice(k,1); else ad.push(v); });
  const from=[...new Set(rm)], to=[...new Set(ad)];
  const q=raQtyDiff(o.body,x.body);
  const qd=from.length&&to.length&&from.length<=3?`(${from.join('·')}${unit} → ${to.join('·')}${unit})`:q&&q.from.length&&q.to.length&&q.from.length<=3?`(${q.from.join('·')} → ${q.to.join('·')})`:'';
  const vq=qd&&(unit||!from.length||/[^\d,.]/.test(from[0]))?null:raArr(RA.amend.vqLog).find(v=>v.isX&&v.id===x.id&&v.old&&v.neu&&String(x.body).includes(String(v.neu).replace(/[^\d,.]/g,'')));   // 지시문대로 바꾼 칸(단위 없이 글 속에 적힌 금액)
  if(vq) return `${lb} ${vq.key?vq.key+' ':''}조정(${vq.old} → ${vq.neu})`;
  return `${lb} ${qd?'조정'+qd:'정비'}`;
}
function raOutNotice(c, staff){
  const days=staff?(+RA_ORG.staff_days||7):(+RA_ORG.notice_days||20);
  return {title:staff?`「${c.title}」 ${c.word}(안) 직원 의견수렴 공고`:`「${c.title}」 ${c.word}(안) 사전예고`,
    lead:staff?`「${c.title}」${raEul(c.title)} ${c.word}하기에 앞서 임직원의 의견을 듣고자 ${raRefBy('staff')}다음과 같이 알립니다.`
              :`${RA_ORG.org_name}${raJosa(RA_ORG.org_name)} 「${c.title}」${raEul(c.title)} ${c.word}하기에 앞서 국민·기관·단체의 의견을 듣고자 ${raRefBy('notice')}다음과 같이 예고합니다.`,
    items:[
      {t:`${RA_ORG.reg_word}명: ${c.title}`},
      {t:`${c.word} 이유`, s:[c.purpose||'○○']},
      {t:'주요 내용', s:raMainItems(c).length?raMainItems(c):['○○']},
      {t:'의견 제출', s:[`기간: ${raToday(0)}∼${raToday(days)}(${days}일 이상)`,
        `제출처: ${c.dept}(전화 ○○○-○○○○-○○○○, 전자우편 ○○○@${RA_ORG.email_domain||'example.or.kr'})`,
        `제출 방법: 의견서에 ${staff?'소속·':''}성명, 전화번호, 전자우편 주소를 적어 전자우편 또는 ${staff?'내부포털로':'서면으로'} 제출하시기 바랍니다.`]},
    ], tail:raBunim(c)};
}
function raOutReview(c, mode){
  const d=RA[mode].review; if(!d) return null;
  const ai=d.model?'(AI) ':'';                               // AI가 쓴 의견은 자동 점검 결과와 구분해 적는다
  const items=d.rows.map(r=>({t:`${r.t}${r.ref?`(${r.ref})`:''}: ${RA_ST[r.status][0]}`, s:[...r.items.map(x=>x.msg), ...(r.ai?[`${ai}검토의견: ${r.ai}`]:[])]}));
  if(d.delegation) items.push({t:`${ai}위임 범위·상위법 저촉 검토`, s:[d.delegation]});
  if(d.overall) items.push({t:`${ai}종합의견`, s:[d.overall]});
  return {title:`「${c.title}」 ${c.word}(안) 심의 사전검토 의견서`, lead:`검토 기준: ${raRulesQ()?raRulesQ()+' 심의사항':`${RA_ORG.reg_word||'내규'} 심의기준`}, 검토일: ${raToday(0)}`+(d.model?` · (AI) 표시는 AI 검토의견(${d.model})`:''), items, tail:'끝.'};
}
function raDocReason(c){ return raOutText(raOutReason(c)); }
function raDocNotice(c, staff){ return raOutText(raOutNotice(c, staff)); }
function raDocCmpRows(c){
  if(c.mode==='enact') return c.arts.map(a=>{ const t=raArtText(a); return ['&lt;신 설&gt;', `<u class="ra-i">${_e(t).replace(/\n/g,'<br>')}</u>`, '<신 설>', t]; });
  return raCmpRows();
}
function raDocsBuild(mode){
  const c=raDocCtx(mode);
  const cmp=raDocCmpRows(c);
  const B={c, law:raDocLaw(c), lawBlk:raLawBlocks(c), reason:raDocReason(c), notice:raDocNotice(c,false), staff:raDocNotice(c,true), review:raDocReview(c,mode), cmp, blk:{}};
 B.blk.report=raReportBlocks(c,mode); B.blk.request=raRequestBlocks(c,mode); B.blk.agenda=raAgendaBlocks(c,mode); B.blk.opinion=raOpinionBlocks(c,mode); B.blk.regul=raRegulBlocks(c,mode); B.blk.corrupt=raCorruptBlocks(c,mode);
  Object.keys(B.blk).forEach(k=>{ B[k]=raBlocksText(B.blk[k]); });     // 복사·표기 점검용 글
  return B;
}
function raPicks(mode){ const S=RA[mode]; if(!Array.isArray(S.picks)||!S.picksV2){ S.picks=raSubmitDefaults(mode); S.picksV2=1; } return S.picks; }
function raPickAll(mode,on){ const S=RA[mode]; S.picks=on?raDocList(mode).map(x=>x[0]).filter(k=>!(k==='review'&&!S.review)):[]; _raSave(); raRerender(mode); }
function raPickSet(mode,k,on){ const P=raPicks(mode).filter(x=>x!==k); if(on) P.push(k); RA[mode].picks=raDocList(mode).map(x=>x[0]).filter(x=>P.includes(x)); _raSave(); }
function raDocsView(mode){
  const S=RA[mode]; const tab=S.docTab||'law';
  const B=raDocsBuild(mode);
  const tabs=raDocList(mode).map(([k,l])=>`<button class="ra-dtab${tab===k?' on':''}" onclick="raSet('${mode}.docTab','${k}');raRerender('${mode}')">${raIc(RA_DOC_IC[k]||'doc')}${l}</button>`).join('');
  let body;
  if(tab==='cmp') body=`<div class="ra-doc-t">「${_e(B.c.title)}」 ${B.c.word}안 신구조문대비표</div><table class="ra-cmp"><thead><tr><th>현 행</th><th>${B.c.word} 안</th></tr></thead><tbody>${B.cmp.map(r=>`<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join('')||'<tr><td colspan="2">조문이 없습니다.</td></tr>'}</tbody></table>`;
  else if(tab==='law'&&B.lawBlk) body=raBlocksHtml(B.lawBlk);
  else if(B.blk[tab]) body=raBlocksHtml(B.blk[tab])+raSubEditor(mode,tab);
  else body=`<pre class="ra-doc">${_e(B[tab])}</pre>`;
  const picks=raPicks(mode);
  const pickable=raDocList(mode).map(x=>x[0]).filter(k=>!(k==='review'&&!S.review));
  const all=raAllNone(`raPickAll('${mode}',true)`,`raPickAll('${mode}',false)`,picks.filter(k=>pickable.includes(k)).length)+`<span class="ra-picks" title="저장할 문서">`+raDocList(mode).map(([k,l])=>{ const off=k==='review'&&!S.review;
    return `<label class="ra-pk-c${off?' dis':''}"${off?' title="심의 사전검토를 실행하면 넣을 수 있습니다"':''}><input type="checkbox" class="ra-docpick" value="${k}" ${picks.includes(k)&&!off?'checked':''} ${off?'disabled':''} onchange="raPickSet('${mode}','${k}',this.checked)"><span>${raIc(RA_DOC_IC[k]||'doc')}${l}</span></label>`; }).join('')+`</span>`;
  return `<div class="ra-dtabs">${tabs}</div><div class="ra-docbox">${body}</div>`+
    `<div id="raNota">${raNotaView(mode)}</div>`+
    `<div class="ra-save">${all}<div class="ra-row"><button class="svc-btn ghost" onclick="raCopyDoc('${mode}')">복사</button><button class="svc-btn ghost" onclick="raPrintDoc('${mode}')">인쇄</button>`+
    `<span class="ra-sep"></span><button class="svc-btn yes" onclick="raExport('${mode}','hwpx')">한글(.hwpx)</button></div></div>`+
    raSubmitPanel(mode,B)+                                              // 문서·저장 단추를 먼저 보이고, 제출 정보 입력은 그 아래(접힘)
    `<div class="ra-meta"><span class="ra-days">사전예고 ${RA_ORG.notice_days}일↑</span><span class="ra-days">직원 의견수렴 ${RA_ORG.staff_days}일↑</span>${raTip(`사전예고는 국민 권리·의무 관련 ${RA_ORG.reg_word}${raRefP('notice_public')}일 때, 직원 의견수렴은 ${raRef('staff')?`「${raRules()}」 ${raRef('staff')}에 따라`:'기관 절차에 따라'} — 절차 안내를 확인하세요.`)}</div>`;
}
// ── 공문서 표기 점검(행정업무운영편람) — 서버 notation.py 규칙: 날짜·기간·시각·금액·쌍점·붙임·끝·낫표·줄표·외래어 ──
const RA_NOTA_DOCS=['request','agenda','law','reason','notice','staff','opinion','review'];
async function raNotaLint(mode){
  const B=raDocsBuild(mode), texts={}, kinds={};
  RA_NOTA_DOCS.forEach(k=>{ if(k==='review'&&!RA[mode].review) return; texts[k]=B[k]; if(k==='law') kinds[k]='law'; });
  const box=document.getElementById('raNota'); if(box) box.innerHTML=raSpin('공문서 표기를 점검하는 중…');
  const d=await raPost('/api/regagent/notation',{texts, kinds});
  if(!d.success){ if(box) box.innerHTML=raErr(d.error||'점검 실패'); return; }
  RA[mode].nota={at:raToday(0), res:d.results}; _raSave(); if(box) box.innerHTML=raNotaView(mode);
}
function raNotaView(mode){
  const L=RA[mode].nota, names=Object.fromEntries(raDocList(mode)), tab=RA[mode].docTab||'law';
  const btn=`<button class="svc-btn sm" onclick="raNotaLint('${mode}')">${raIc('check')}공문서 표기 점검</button>`;
  const tip=raTip('행정업무운영편람 기준으로 날짜(2026. 10. 6.)·기간(∼)·시각(09:00)·금액(금30,000원(금삼만원))·쌍점·“붙임  … 1부.  끝.”·법령명 낫표, 줄표와 외래어를 점검합니다. 문서를 고친 뒤에는 다시 점검하세요.');
  if(!L||!L.res) return `<div class="ra-row ra-nota">${btn}${tip}</div>`;
  const chips=Object.entries(L.res).map(([k,f])=>{ const e=f.filter(x=>x.level==='error').length, w=f.filter(x=>x.level==='warn').length;
    return `<button class="ra-chip btn ${e?'hi':w?'warn':''}" onclick="raSet('${mode}.docTab','${k}');raRerender('${mode}')">${_e(names[k]||k)} ${f.length?f.length+'건':'이상 없음'}</button>`; }).join('');
  const cur=L.res[tab], ic={error:'bad',warn:'alert',info:'tip'};
  const list=cur&&cur.length?`<ul class="ra-lint">`+cur.map(f=>`<li class="lv-${f.level}"><span>${raIc(ic[f.level]||'tip')}</span><span><b>${_e(f.label)}</b> ${f.line?`${f.line}행 `:''}“${_e(f.match)}”: ${_e(f.message)}${f.suggest?` <em class="ra-fix">${_e(f.suggest)}</em>`:''}</span></li>`).join('')+`</ul>`
    :cur?`<div class="ra-ok">${raIc('check')}${_e(names[tab]||'')} 표기 문제 없음</div>`:'';
  return `<div class="ra-row ra-nota">${btn}${tip}<span class="ra-sub">${_e(L.at)} 점검</span>${chips}</div>${list}`;
}
function raCopyDoc(mode){
  const B=raDocsBuild(mode), tab=RA[mode].docTab||'law';
  const t=tab==='cmp'?B.cmp.map(r=>`[현행]\n${r[2]}\n[${B.c.word}안]\n${r[3]}`).join('\n\n'):B[tab];
  _copyText(t, ()=>_toast('복사했습니다.'));
}
function raPrintDoc(mode){
  const B=raDocsBuild(mode), tab=RA[mode].docTab||'law';
  const inner=tab==='cmp'?`<h3>「${_e(B.c.title)}」 ${B.c.word}안 신구조문대비표</h3><table><tr><th>현 행</th><th>${B.c.word} 안</th></tr>${B.cmp.map(r=>`<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join('')}</table>`:B.blk[tab]?raBlocksHtml(B.blk[tab]):`<pre>${_e(B[tab])}</pre>`;
  const w=window.open('','_blank'); if(!w){ _toast('팝업이 차단되었습니다.'); return; }
  w.document.write(`<!DOCTYPE html><html><head><meta charset="utf-8"><title>${_e(B.c.title)}</title><style>body{font-family:'Malgun Gothic',sans-serif;font-size:13px;line-height:1.7;padding:24px;}pre{white-space:pre-wrap;font-family:inherit;}table{width:100%;border-collapse:collapse;}td,th{border:1px solid #444;padding:8px;vertical-align:top;width:50%;}th{background:#eee;}u.ra-d{text-decoration:underline;color:#b91c1c;}u.ra-i{text-decoration:underline;color:#1d4ed8;font-weight:600;}</style></head><body>${inner}</body></html>`);
  w.document.close(); w.focus(); setTimeout(()=>w.print(),300);
}
// 대비표 셀 HTML(<u class="ra-d|ra-i">·<br>) → 문서 서식 구간 [{s, u}] — 한글 파일에도 밑줄을 살린다
function raHtmlRuns(html){
  const un=x=>String(x).replace(/<br\s*\/?>/g,'\n').replace(/<[^>]+>/g,'').replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"').replace(/&#39;/g,"'").replace(/&amp;/g,'&');
  const out=[], re=/<u class="ra-([di])">([\s\S]*?)<\/u>/g; let last=0, m;
  while((m=re.exec(String(html||'')))){ if(m.index>last) out.push({s:un(html.slice(last,m.index)),u:''}); out.push({s:un(m[2]),u:m[1]}); last=re.lastIndex; }
  if(last<String(html||'').length) out.push({s:un(String(html).slice(last)),u:''});
  return out.filter(x=>x.s);
}
function raDocBlocks(B, picks){
  const blocks=[];
  picks.forEach((k,i)=>{
    if(i) blocks.push({t:'break'});
    if(k==='cmp'){
      blocks.push({t:'p',text:`「${B.c.title}」 ${B.c.word}안 신구조문대비표`,titleBold:1},{t:'p',text:''});
      blocks.push({t:'table',colWidths:[23814,23814],rows:[[{t:'현 행',hd:1},{t:`${B.c.word} 안`,hd:1}],...B.cmp.map(r=>[{t:r[2],r:raHtmlRuns(r[0])},{t:r[3],r:raHtmlRuns(r[1])}])]});
    } else if(k==='law'&&B.lawBlk) blocks.push(...B.lawBlk);
    else if(B.blk&&B.blk[k]) blocks.push(...B.blk[k]);
    else blocks.push({t:'p',text:B[k],titleBold:1});
  });
  return blocks;
}
async function raSaveFile(fmt, name, blocks, label, meta){
  _toast(fmt==='docx'?'Word 파일을 만드는 중…':'한글 파일을 만드는 중…');
  try{
    const r=await fetch(raApi('/api/regagent/'+fmt),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({filename:name, blocks})});
    if(!r.ok){ let m='저장 실패'; try{ m=(await r.json()).error||m; }catch(e){} _toast(m); return; }
    const blob=await r.blob(); const a=document.createElement('a'); a.href=URL.createObjectURL(blob); a.download=`${name}.${fmt}`;
    document.body.appendChild(a); a.click(); setTimeout(()=>{ URL.revokeObjectURL(a.href); a.remove(); },500);
    if(/[○△]{2}/.test(JSON.stringify(blocks))) setTimeout(()=>_toast('저장했습니다. 문서에 채우지 않은 ○○ 자리표시가 남아 있으니 확정 전에 채우세요.',6000),900);
    _toast(`${label||name}${raEul(label||name)} ${fmt==='docx'?'Word':'한글'} 파일로 저장했습니다.`);
    if(meta) raLedgerAdd(Object.assign({fmt},meta));
  }catch(e){ _toast('서버 연결에 실패했습니다.'); }
}
function raExport(mode, fmt){
  const picks=raPicks(mode).filter(k=>k!=='review'||RA[mode].review);
  if(!picks.length){ _toast('저장할 문서를 고르세요.'); return; }
  const B=raDocsBuild(mode), names=Object.fromEntries(raDocList(mode));
  raSaveFile(fmt, `${B.c.title}_${B.c.word}안`, raDocBlocks(B,picks).concat(raAiMarkBlocks(mode,picks)), picks.map(k=>names[k]).join('·'), raLedgerMeta(mode,mode,picks));
}

// ══════════════════════════════════════════════════════════════════════════
// 심의 제출 — 「내규관리규칙」 서식: [별지 제3호] 심의안건서, [별지 제5호] 자체 규제심사서,
// [별지 제8호] 부패영향평가 기초자료, 의견수렴 결과서 + 제출 전 점검표 + 한 번에 받는 제출 패키지
// ══════════════════════════════════════════════════════════════════════════
function raSub_(mode){ const S=RA[mode]; S.sub=Object.assign({dept:'',proposer:'',meet:'',agree:'',contact:'',noticeDone:'',staffDone:'',opinions:[],regul:{content:'',basis:'',marks:{},opinion:''},corrupt:'',basis:'',open:'공개',openWhy:'',budget:''},S.sub||{}); return S.sub; }
function raSubSet(mode,k,v){ raSub_(mode)[k]=v; _raSave(); raSubRedraw(mode); }
function raSubRedraw(mode){ clearTimeout(raSubRedraw._t); raSubRedraw._t=setTimeout(()=>{ const B=raDocsBuild(mode), tab=RA[mode].docTab||'law';
  const ck=document.getElementById('raSubCk'); if(ck) ck.innerHTML=raSubmitCheckView(mode,B);
  const bx=document.querySelector('.ra-docbox .ra-fblk'); if(bx&&B.blk[tab]) bx.outerHTML=raBlocksHtml(B.blk[tab]); },250); }
// 절차 답(절차 안내 탭)으로 이번 안건에 필요한 서식을 정한다. 제정은 “경미한 변경”이 될 수 없다
function raSubNeeds(mode){ const a=(RA.proc&&RA.proc.ans)||{}; const y=k=>a[k]==='y'; const minor=y('minor')&&mode!=='enact';
  return {answered:['minor','public','multi','impact','burden'].some(k=>a[k]), minor, notice:y('public')&&!minor, staff:!minor, agree:y('multi'), corrupt:y('impact'), regul:y('burden'), level:a.level||''}; }
function raSubmitDefaults(mode){ const n=raSubNeeds(mode); return ['request','agenda','law',...(mode==='enact'?[]:['cmp']),'reason','opinion',...(n.regul?['regul']:[]),...(n.corrupt?['corrupt']:[]),'review'].filter(k=>raDocList(mode).some(x=>x[0]===k)); }
// 부칙 첫 문장에서 시행일만 — 공문서 본문 표기(“2027. 1. 1.”)로
function raEffOf(c){ const t=(raAddendaLines(c.addenda)[0]||'').replace(/^(?:제\d+조\([^)]*\)|[①-⑳㉑-㉟㊱-㊿]\s*(?:\([^)]*\))?)\s*/,''); const m=t.match(/(?:은|는)\s+(.+?)부터\s*시행/);
  return (m?m[1].trim():(t||'발령한 날')).replace(/(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일/g,(x,y,mo,d)=>`${y}. ${+mo}. ${+d}.`); }
const RA_WD='일월화수목금토';
function raYmdP(v){ const m=String(v||'').match(/(\d{4})-(\d{2})-(\d{2})/); return m?new Date(+m[1],+m[2]-1,+m[3]):null; }
function raDateFmt(t,wd){ return t?`${t.getFullYear()}. ${t.getMonth()+1}. ${t.getDate()}.${wd?`(${RA_WD[t.getDay()]})`:''}`:''; }
function raDateStr(v){ return raDateFmt(raYmdP(v)); }
function raDateAdd(v,d){ const t=raYmdP(v); if(!t) return ''; t.setDate(t.getDate()+d); return raDateFmt(t); }
// 제출 기한: 위원회 개최 7일 전(주말이면 앞의 금요일로)
function raDueDate(v){ const t=raYmdP(v); if(!t) return null; t.setDate(t.getDate()-7); while(t.getDay()===0||t.getDay()===6) t.setDate(t.getDate()-1); return t; }
// 블록(문단·표) → 화면 HTML / 평문
function raBlocksHtml(bl){ return `<div class="ra-fblk">`+bl.map(b=>b.t==='table'?`<table class="ra-form">${b.rows.map(r=>`<tr>${r.map(c=>`<${c.hd?'th':'td'}${c.cs>1?` colspan="${c.cs}"`:''}${c.rs>1?` rowspan="${c.rs}"`:''}>${_e(c.t).replace(/\n/g,'<br>')}</${c.hd?'th':'td'}>`).join('')}</tr>`).join('')}</table>`
  :b.t==='break'?'<hr class="ra-pgbr">':`<pre class="ra-doc${b.titleBold?' tb':''}">${_e(b.text)}</pre>`).join('')+`</div>`; }
function raBlocksText(bl){ return bl.map(b=>b.t==='table'?b.rows.map(r=>r.map(c=>c.t).join(' | ')).join('\n'):b.t==='break'?'':b.text).filter(x=>x!=='').join('\n\n'); }
const RA_CELL=(t,o)=>Object.assign({t:String(t==null?'':t)},o||{});
// 관련 법령·위임 근거: 제정의 위임 조항 + 입력한 근거(개정은 입력값)
function raBasisList(c, mode){ const S=raSub_(mode); return [...(c.dels||[]).map(d=>`「${d.law}」 ${raDelArt(d)}`.trim()), ...String(S.basis||'').split(/[,\n]/).map(x=>x.trim()).filter(Boolean)].filter((x,i,a)=>a.indexOf(x)===i); }
function raOpCount(S){ const o=raArr(S.opinions), n=v=>o.filter(x=>(x.res||'검토 중')===v).length; return {all:o.length, acc:n('반영'), part:n('일부 반영'), rej:n('미반영'), open:n('검토 중')}; }
// 다른 내규의 인용 정정(인용 영향 분석 결과)
function raRelRegs(mode){ if(mode!=='amend') return []; const I=RA.amend.impact; return I&&raArr(I.outer).length?I.outer:[]; }
// 안건서·이유서가 같이 쓰는 “관련근거 및 기타사항” — 절차 답이 없으면 단정하지 않고 확인 자리표시로
function raAgendaEtc(c, mode){
  const S=raSub_(mode), n=raSubNeeds(mode), q=x=>n.answered?x:'○○(해당 여부 확인)', oc=raOpCount(S), law=raBasisList(c,mode), rel=raRelRegs(mode);
  const opTxt=oc.all?`제출 의견 ${oc.all}건(반영 ${oc.acc}건, 일부 반영 ${oc.part}건, 미반영 ${oc.rej}건${oc.open?`, 검토 중 ${oc.open}건`:''})`:'제출된 의견 없음';
  const qd=c.mode==='amend'?raArr(c.changes).map(ch=>{ const o=ch.type==='insert'?null:raOld(ch.no); const d=o?raQtyDiff(o.body,ch.body):null; return d&&[...d.from,...d.to].some(x=>/원$/.test(x)); }).some(Boolean):false;
  return [
    `관련 근거: `+([raRef('basis')?`「${raRules()}」 ${raRef('basis')}`:'',...law].filter(Boolean).join(', ')||'(기관 규칙의 근거 조항을 적으세요)'),
    `관련 부서 협의: ${S.agree||q(n.agree?'○○팀 협의(완료/예정)':'해당 없음')}`,
    `대국민 사전예고: ${S.noticeDone||q(n.notice?`${RA_ORG.notice_days}일 이상 실시(기간: ○○. ○. ○.∼○○. ○. ○.)`:n.minor?`경미한 변경으로 생략${raRefP('notice_minor')}`:'해당 없음(국민 권리·의무와 직접 관련 없음)')}`,
    `직원 의견수렴: ${S.staffDone||q(n.staff?`${RA_ORG.staff_days}일 이상 실시(기간: ○○. ○. ○.∼○○. ○. ○.)`:`경미한 변경으로 생략${raRefP('staff_minor')}`)}`+(S.staffDone||S.noticeDone||oc.all||(n.answered&&n.staff)?`, ${opTxt}`:''),
    `부패영향평가: ${S.corrupt||q(n.corrupt?'평가 요청(결과: ○○)':'해당 없음')}`,
    `자체 규제심사: ${n.regul?'실시(붙임 자체 규제심사서)':raRegulAuto(c,mode).length?`검토 필요(의무·허가·신고 등 규제성 조문 ${raRegulAuto(c,mode).length}건, 유사 행정규제 해당 여부 확인)`:q('해당 없음(신설·강화되는 규제 없음)')}`,
    ...(rel.length?[`관계 ${RA_ORG.reg_word} 정비: ${rel.slice(0,4).map(o=>`「${o.reg}」`).join(', ')}${rel.length>4?` 등 ${rel.length}건`:''}의 인용 조문을 부칙(다른 ${RA_ORG.reg_word}의 개정)으로 함께 정비`]:[]),
    ...(qd||S.budget?[`재정 소요: ${S.budget||'연간 ○○원(산출 근거 ○○)'}`]:[]),
    `공개 여부: ${S.open==='비공개'?`비공개(${S.openWhy||'사유 ○○'})`:'공개'}`,
    `시행일: ${raEffOf(c)}`];
}
const RA_ATT_NAME={cmp:'신구조문대비표',reason:'이유서',notice:'대국민 사전예고문',staff:'직원 의견수렴 공고',opinion:'의견수렴 결과',regul:'자체 규제심사서',corrupt:'부패영향평가 기초자료',review:'사전검토 의견서'};
// 붙임 목록(공문서 표기): 한 건이면 번호 없이 “붙임  제정안 1부.  끝.”
function raAttach(c, picks){ const a=(picks||[]).filter(k=>k!=='agenda'&&k!=='request').map(k=>k==='law'?(c.mode==='enact'?'제정안':c.repeal?'폐지안':c.full?'전부개정안':'개정안'):k==='reason'?`${c.word} 이유서`:RA_ATT_NAME[k]).filter(Boolean);
  if(!a.length) return '끝.';
  if(a.length===1) return `붙임  ${a[0]} 1부.  끝.`;
  return a.map((x,i)=>`${i?'      ':'붙임  '}${i+1}. ${x} 1부.${i===a.length-1?'  끝.':''}`).join('\n'); }
// [별지 제3호 서식] 심의안건서: 앞면(표) + 다음 면(의결주문·제안이유·주요골자·관련근거 및 기타사항)
function raAgendaBlocks(c, mode, picks){
  const S=raSub_(mode), main=raMainItems(c), H=RA_CELL, P=picks||RA_SUBMIT_ORDER.filter(k=>raPicks(mode).includes(k));
  const what=`「${c.title}」 ${c.mode==='enact'?'제정':c.repeal?'폐지':c.full?'전부개정':'일부개정'}(안)`;
  const cover={t:'table',colWidths:[11907,35721],rows:[
    [H('심 의 번 호',{hd:1}),H('제        호')],
    [H('심 의 년 월 일',{hd:1}),H(`${raDateStr(S.meet)||'20    .    .    .'}  (제    차)`)],
    [H('안        건',{hd:1}),H(what)],
    [H('제  안  자',{hd:1}),H(`${RA_ORG.org_name} ${S.dept||c.dept}${S.proposer?' '+S.proposer:' ○○○'}`)],
    [H('제 안 년 월 일',{hd:1}),H(raToday(0))]]};
  const hasLaw=P.some(k=>k!=='agenda');
  const body=[`1. 의결주문`,`  ${what}을 ${hasLaw?'붙임과':'별지와'} 같이 의결한다.`,'',`2. 제안이유`,`  ${c.purpose||`○○에 필요한 사항을 정하기 위하여 「${c.title}」${raEul(c.title)} ${c.word}하려는 것임.`}`,'',
    `3. 주요골자`,...(main.length?main:['○○']).map((x,i)=>`  ${RA_GANA(i)}. ${x}`),'',`4. 관련근거 및 기타사항`,...raAgendaEtc(c,mode).map((x,i)=>`  ${RA_GANA(i)}. ${x}`),'',
    raAttach(c,P)].join('\n');
  return [{t:'p',text:`${RA_ORG.reg_word}심의 안건`,titleBold:1},cover,{t:'break'},{t:'p',text:`${what}\n\n${body}`,titleBold:1}];
}
// 심의 방식 — 기관 프로필의 내규 단계·특례(상급위원회 / 전문 위원회 대신)로 정한다
function raReviewWay(title, mode){
  const sp=raPCfg().special||{}, key=String(title||'').replace(/\s+/g,''), has=a=>raArr(a).some(x=>String(x).replace(/\s+/g,'')===key);
  const lv=raSubNeeds(mode).level, W=RA_ORG.reg_word||'내규', R=raRules();
  const up=sp.upper, dl=sp.delegate;
  // 절차가 등록되지 않은 기관(ALIO 로 고른 기관): 의결 기구를 지어내지 않는다
  if(!raHasProc()&&lv==='reg') return {k:'rule', what:`${W}심의(의결 기구는 기관 규정 확인)`, ask:`${W}심의·의결을 받을 수 있도록 처리하여 주시기`, ref:''};
  if(up&&raArr(up.groups).some(g=>has(g.regs))||lv==='reg')
    return {k:'upper', what:`${up&&up.t||'상급위원회 심의'}(이사회 의결)`, ask:'이사회에 부의하여 주시기', ref:up&&up.ref?`「${R}」 ${up.ref}`:''};
  const row=dl&&raArr(dl.rows).find(r=>has(r[1]));
  if(row) return {k:'delegate', what:`${row[0]} 심의(${W}심의 갈음)`, ask:`${row[0]} 심의로 ${W}심의를 갈음할 수 있도록 처리하여 주시기`, ref:dl.ref?`「${R}」 ${dl.ref}`:''};
  if(lv==='ye') return {k:'ye', what:`${RA_ORG.head} 결재`, ask:`${RA_ORG.head} 결재를 받을 수 있도록 처리하여 주시기`, ref:raRef('level_ye')?`「${R}」 ${raRef('level_ye')}`:''};
  return {k:'rule', what:`${W}심의위원회 심의`, ask:`${W}심의위원회에 상정하여 주시기`, ref:raRef('basis')?`「${R}」 ${raRef('basis')}`:''};
}
// 심의 요청 공문(주무부서 → 내규관리부서): 수신·제목·관련·요청 본문(이유·주요 내용·의견수렴·시행일·희망 심의일)·붙임·발신
function raRequestBlocks(c, mode, picks){
  const S=raSub_(mode), W=RA_ORG.reg_word||'내규', way=raReviewWay(c.title, mode), main=raMainItems(c);
  const what=`「${c.title}」 ${c.mode==='enact'?'제정':c.repeal?'폐지':c.full?'전부개정':'일부개정'}(안)`;
  const P=(picks||RA_SUBMIT_ORDER.filter(k=>raPicks(mode).includes(k))).filter(k=>k!=='request'&&(k!=='review'||RA[mode].review));   // 실행하지 않은 사전검토는 붙임에서 뺀다
  const etc=raAgendaEtc(c,mode), pick=re=>etc.filter(x=>re.test(x));
  const due=raDueDate(S.meet);
  const rel=[way.ref, ...raBasisList(c,mode)].filter(Boolean).filter((x,i,a)=>a.indexOf(x)===i);
  const body=[
    `수신  ${W}관리부서장`,'(경유)',`제목  ${what} ${way.what} 요청`,'',
    rel.length>1?'1. 관련':`1. 관련: ${rel[0]||'○○'}`,...(rel.length>1?rel.map((x,i)=>`  ${RA_GANA(i)}. ${x}`):[]),'',
    `2. ${what}${raEul(what)} 붙임과 같이 마련하였으니 ${way.ask} 바랍니다.`,
    `  가. ${c.word} 이유: ${c.purpose||`○○에 필요한 사항을 정하기 위함`}`,
    `  나. 주요 내용`,...(main.length?main:['○○']).map((x,i)=>`    ${i+1}) ${x}`),
    `  다. 의견수렴 등`,...pick(/^(대국민 사전예고|직원 의견수렴|관련 부서 협의|부패영향평가|자체 규제심사):/).map(x=>`    - ${x}`),
    `  라. 시행 예정일: ${raEffOf(c)}`,
    ...(way.k==='ye'?[]:[`  마. 심의 희망일: ${raDateStr(S.meet)||'○○. ○. ○.'}${due?`(제출 기한 ${raDateFmt(due,true)}${raRef('submit_due')?`, 「${raRules()}」 ${raRef('submit_due')}`:''})`:''}`]),'',
    raAttach(c,P),'','',
    `${RA_ORG.org_name} ${S.dept||c.dept}`,
    `기안자 ${S.proposer||'○○○'}${S.contact?`  전화 ${S.contact}`:''}`].join('\n');
  return [{t:'p',text:body,titleBold:0}];
}
// ══ 자료 조사 → 정리 → 검토 보고서 ══ 제·개정 목적(지시문)만으로 근거 자료를 모아 내부 검토 보고서 초안까지 만든다
// 모으는 것: ① 우리 기관 관련 내규·조문 ② 그 내규들이 인용한 법령 ③ 다른 기관 사례(알리오, 닿으면) ④ (개정) 인용 영향
async function raResearch(mode){
  const S=RA[mode], isA=mode==='amend';
  const purpose=isA?String(S.intent||''):[S.purpose,S.contents].filter(Boolean).join(' ');
  const R={at:raToday(0), purpose, own:[], laws:[], alio:[], alioNote:''};
  const keys=raKeyWords([S.title,purpose].join(' '), isA?S.title:'');
  R.keys=keys;
  const sm=keys.length?await raPost('/api/regagent/similar',{query:keys.join(' '),limit:8}).catch(()=>null):null;
  const c0=isA?[]:raKeyWords(S.title), c1=c0.filter(k=>!/^(?:지원|이용|활용|처리|시행|설치|구성|제도|계획|추진|실시|근무|교육|사업|시설|정보|출근|동반|사내|평가|포상|신청|사용|지급|부서|임직원)$/.test(k)), core=c1.length?c1:c0, must=core.length?core:keys;   // 제정은 내규명의 핵심 낱말(“드론”)이 있어야 관련 내규로 본다
  const hit=t=>must.some(k=>String(t||'').includes(k));                 // “운영지침”처럼 흔한 말로만 걸린 내규는 뺀다 — 핵심 낱말이 실제로 있는 것만
  if(sm&&sm.success) R.own=raArr(sm.regs).filter(g=>(!isA||g.slug!==S.slug)&&(hit(g.title)||raArr(g.articles).some(a=>hit(a.title)||hit(a.body))))
    .slice(0,4).map(g=>({reg:g.title,slug:g.slug,arts:raArr(g.articles).filter(a=>hit(a.title)||hit(a.body)).concat(raArr(g.articles)).filter((a,i,ar)=>ar.findIndex(x=>x.no===a.no)===i).slice(0,2).map(a=>({no:a.no,title:a.title}))}));
  if(isA&&S.title){                                                // 개정: 이름이 같은 계열인 내규(「여비규정」 → 「여비업무 처리지침」·「여비규정 시행세칙」)도 관련 내규로 — 매뉴얼형처럼 조문으로는 안 걸리는 것까지
    const fam=raKeyWords(S.title)[0]; const cat=fam&&fam.length>=2?await raGet('/api/regagent/catalog').catch(()=>null):null;
    raArr(cat&&cat.regs).filter(g=>g.slug!==S.slug&&String(g.title).replace(/\s/g,'').includes(fam)&&!R.own.some(x=>x.slug===g.slug)).slice(0,3).forEach(g=>R.own.push({reg:g.title,slug:g.slug,arts:[],fam:true}));
    R.own=R.own.slice(0,5); }
  const texts=[];                                                  // 법령은 대상 내규(개정) 또는 관련 내규(제정)가 인용한 것
  if(isA&&_raArts) _raArts.articles.forEach(a=>texts.push(a.body||''));
  else for(const g of R.own.slice(0,3)){ const d=await raGet('/api/regagent/articles?slug='+encodeURIComponent(g.slug)).catch(()=>null); if(d&&d.success) d.articles.filter(a=>hit(g.reg)||hit(a.title)||hit(a.body)).forEach(a=>texts.push(a.body||'')); }   // 이름에 주제가 없는 내규는 그 주제를 다룬 조문이 인용한 법령만
  const cnt={}, shown={};                                          // 띄어쓰기만 다른 같은 법령(「개인정보보호법」·「개인정보 보호법」)은 하나로 — 띄어 쓴 이름을 보인다
  texts.join('\n').replace(/「([^」「]{2,40}?(?:법률|법|시행령|시행규칙))」/g,(x,n)=>{ n=n.replace(/\s+/g,' ').trim(); const k=n.replace(/\s/g,''); cnt[k]=(cnt[k]||0)+1; if(!shown[k]||n.split(' ').length>shown[k].split(' ').length) shown[k]=n; return x; });
  R.laws=Object.entries(cnt).sort((a,b)=>b[1]-a[1]).slice(0,6).map(([k,n])=>({name:shown[k],n}));
  const refs=isA?Object.values(S.alioRefs||{}):Object.values(S.refs||{}).filter(r=>r.org);
  R.alio=refs.slice(0,6).map(r=>({org:r.org||'',reg:r.reg||'',no:r.no||'',title:r.title||''}));
  if(!R.alio.length) R.alioNote=_raAlioDown?'알리오에 연결되지 않아 조회하지 못함(연결되는 곳에서 “다른 기관(알리오)”로 보완)':'조회한 사례 없음(필요하면 “다른 기관(알리오)”에서 찾아 보완)';
  S.research=R; _raSave(); return R;
}
// 요청에서 자료를 찾을 핵심 낱말 — 내규 종류·흔한 동사·내규명 자체는 뺀다(“드론 운영지침을 새로 만들어줘” → 드론)
const RA_KEY_STOP=/^(?:운영|관리|업무|지침|규정|규칙|세칙|요령|기준|사항|관련|새로|신규|제정|개정|만들|만들어|바꿔|올려|내려|해줘|위해|위하여|필요|대한|관한|경우|기관|직원|내규|안전|정도|내용|조문|제도화|현실화|처리|지원|시행|사무|방지|개선|강화|마련)$/;
function raKeyWords(t, skip){
  const out=[]; String(t||'').replace(/「[^」]*」/g,' ').replace(/제\s*\d+\s*조(?:의\s*\d+)?/g,' ').split(/[^가-힣A-Za-z0-9]+/).forEach(w=>{
    w=w.replace(/(?:으로|에서|에게|하기|하는|하게|하여|해서|하려고|이란|이며|이고|을|를|은|는|이|가|의|에|와|과|로|도|만)$/,'');
    w=w.replace(/(?:운영지침|운영규정|운영규칙|관리규정|관리규칙|관리지침|시행세칙|규정|규칙|지침|세칙|요령|기준)$/,'');
    if(w.length>=2&&!RA_KEY_STOP.test(w)&&!/^\d/.test(w)&&!(skip&&String(skip).includes(w))&&!out.includes(w)) out.push(w); });
  return out.slice(0,6); }
// 요청의 목적 구절(“출장비 현실화를 위해 …” → 출장비 현실화)
function raWhyOf(t){ const m=String(t||'').match(/^\s*(.{2,60}?)\s*(?:을|를)?\s*위(?:해서|해|하여|한)\s/); return m?m[1].trim():''; }
function raResearchLine(R){ return `관련 내규 ${R.own.length}건${R.own.length?`(${R.own.slice(0,3).map(g=>`「${_e(g.reg)}」`).join(', ')})`:''}${RA_VR}관련 법령 ${R.laws.length}건${R.laws.length?`(${R.laws.slice(0,3).map(l=>`「${_e(l.name)}」`).join(', ')})`:''}${RA_VR}다른 기관 사례 ${R.alio.length}건`; }
function raReportBlocks(c, mode){
  const S=RA[mode], R=S.research||{own:[],laws:[],alio:[]}, H=RA_CELL, isA=mode==='amend', sub=raSub_(mode), n=raSubNeeds(mode), W=RA_ORG.reg_word;
  const what=`「${c.title}」 ${c.mode==='enact'?'제정':c.repeal?'폐지':c.full?'전부개정':'일부개정'}`;
  const cover={t:'table',colWidths:[11907,35721],rows:[[H('보 고 일 자',{hd:1}),H(raToday(0))],[H('담 당 부 서',{hd:1}),H(sub.dept||c.dept)],[H('보  고  자',{hd:1}),H(sub.proposer||'○○○')]]};
  const A=[], req=isA?String(S.intent||'').trim():'', bg=isA?raWhyOf(req):(S.background||'');
  A.push('1. 추진 배경 및 목적');
  if(bg) A.push(`  ○ 추진 배경: ${bg}${/기$/.test(bg)?'':raJosa(bg,['을','를'])} 위함`);   // “출장비 현실화를 위함”·“…운영하기 위함"
  A.push(`  ○ 목적: ${c.purpose||`${c.title}에 필요한 사항을 정하려는 것임.`}`);
  // 담당자가 에이전트에 넣은 요청 문장은 보고서에 그대로 옮기지 않는다(목적·추진 배경으로 다듬은 문장만 쓴다)
  A.push('','2. 현황 및 문제점');
  if(isA&&S.repeal){ A.push(`  ○ 현행 「${c.title}」: ${raRepealSpan()}`,...raArr(S.repealRefs).slice(0,8).map(r=>`  ○ 이 ${c.kind}${raJosa(c.kind,['을','를'])} 인용하는 ${W}: ${raRepealRefLine(r)}`)); }
  else if(isA){ const ch=raEffChanges(), xs=raEffAppx();
    const vq=(id,isX,body)=>raArr(S.vqLog).find(v=>v.id===id&&v.isX===isX&&String(body||'').replace(/\s/g,'').includes(String(v.neu).replace(/[^\d,.]/g,'')));   // 지금 수정안에 그 값이 그대로 있을 때만
    const vqLine=v=>`${v.col?`“${v.col.replace(/\s+/g,'')}” `:`“${v.key}” `}${v.where?v.where+' ':''}${v.old} → ${v.neu}${raJosa(v.neu,['으로','로'])} 조정 필요`;
    ch.slice(0,4).forEach(x=>{ const o=raOld(x.no); if(!o){ A.push(`  ○ ${raLbl(x.no)} 신설 필요`); return; } const v=vq(x.no,false,x.body); if(v){ A.push(`  ○ 현행 ${raLbl(x.no)}(${o.title}): ${vqLine(v)}`); return; } const b=String(o.body||'').replace(/\s+/g,' '); A.push(`  ○ 현행 ${raLbl(x.no)}(${o.title}): ${b.slice(0,80)}${b.length>80?'…':''}`); });
    if(ch.length>4) A.push(`  ○ 그 밖에 ${ch.length-4}개 조`);
    xs.slice(0,3).forEach(x=>{ const o=raOldX(x.id), v=vq(x.id,true,x.body); A.push(`  ○ 현행 ${x.id}${o?`(${raAppxTitle(o)})`:''}${v?': '+vqLine(v):''}`); });
    if(!ch.length&&!xs.length) A.push('  ○ ○○'); }
  else A.push(R.own.length?`  ○ ${c.title}에 해당하는 ${W}가 없고, 관련 사항이 ${R.own.slice(0,3).map(g=>`「${raPlainTitle(g.reg)}」`).join('·')} 등에 흩어져 있어 기준이 분명하지 않음`:`  ○ ${c.title}에 관한 ${W}가 없어 업무 기준이 분명하지 않음`);
  A.push('','3. 자료조사 결과',`  가. 우리 기관 관련 ${W}`,...(R.own.length?R.own.map(g=>`    - 「${raPlainTitle(g.reg)}」 ${g.arts.length?g.arts.map(a=>`${raLbl(a.no)}(${a.title})`).join(', '):g.fam?'(같은 업무의 '+W+' — 함께 고칠 곳이 있는지 확인)':''}`.trimEnd()):['    - 관련 '+W+' 없음']),
    '  나. 관련 법령',...(R.laws.length?R.laws.map(l=>`    - 「${l.name}」(${isA?'현행 '+W:'관련 '+W}에서 ${l.n}회 인용)`):['    - 인용된 법령 없음(근거 법령 확인 필요)']),
    '  다. 다른 기관 사례',...(R.alio.length?R.alio.map(r=>`    - ${raAlioRefLine(r)}`):[`    - ${R.alioNote||'조회한 사례 없음'}`]));
  if(isA&&S.impact&&S.impact.summary){ const m=S.impact.summary; A.push('  라. 인용 영향',`    - 같은 ${W} 안 인용 ${m.inner}건, 다른 ${W}의 조문 인용 ${m.outer}건, ${W}명 인용 ${m.mention_regs}개`); }
  const main=raMainItems(c);
  A.push('',`4. ${c.word} 주요 내용`,...(main.length?main:['○○']).map((x,i)=>`  ${RA_GANA(i)}. ${x}`));
  const out=[{t:'p',text:`${what} 검토 보고`,titleBold:1},cover,{t:'p',text:A.join('\n')}];
  if(isA&&!S.repeal){ const rows=raDocCmpRows(c).slice(0,Math.min(5,raEffAll().length)), cut=t=>{ t=String(t||''); return t.length>220?t.slice(0,220)+'…':t; };   // 조문만(별표 바뀐 값은 주요 내용에 적혀 있다)
    if(rows.length) out.push({t:'table',colWidths:[23814,23814],rows:[[H('현    행',{hd:1}),H('개 정 안',{hd:1})],...rows.map(r=>[H(cut(r[2])),H(cut(r[3]))])]}); }
  const B=[], lint=raArr(S.lint), rv=S.review, cntL=l=>lint.filter(i=>i.level===l).length;
  if(S.repeal) B.push('5. 검토 의견','  가. 폐지 뒤 적용할 기준: ○○','  나. 폐지 당시 진행 중인 업무의 처리(경과조치 필요 여부): ○○',`  다. 함께 정비할 ${W}: ${raArr(S.repealRefs).length?raArr(S.repealRefs).length+'개':'조 번호로 인용하는 곳 없음'}`);
  else B.push('5. 검토 의견',`  가. 형식 점검: ${S.lint?`오류 ${cntL('error')}건, 주의 ${cntL('warn')}건`:'미실시(확인·검토 단계에서 실행)'}`,
    `  나. 심의 사전검토: ${rv&&rv.rows?`적합 ${rv.rows.filter(r=>r.status==='ok').length}, 확인 필요 ${rv.rows.filter(r=>r.status==='check').length}, 보완 필요 ${rv.rows.filter(r=>r.status==='warn').length}`:'미실시'}`);
  if(isA&&!S.repeal) B.push(`  다. 개정문 검증: ${S.rt?(S.rt.ok?'개정문을 현행에 적용한 결과가 개정안과 일치':'불일치 — 확인 필요'):'미실시'}`);
  const todo=S.repeal?[]:lint.filter(i=>i.level==='error'||i.level==='warn').slice(0,3).map(i=>`    - ${i.msg}`);
  if(todo.length) B.push(`  ${isA?'라':'다'}. 보완할 사항`,...todo);
  B.push('','6. 향후 추진 일정',
    ...[[`관련 부서 협의`,n.agree||!n.answered],[`대국민 사전예고(${RA_ORG.notice_days}일 이상)`,n.notice],[`직원 의견수렴(${RA_ORG.staff_days}일 이상)`,n.staff],[`${W}심의`,true],['발령·공포 및 '+W+'관리대장 등록',true]]
      .filter(x=>x[1]).map((x,i)=>`  ${i+1}) ${x[0]}`),
    '',`붙임  1. ${c.mode==='enact'?'제정안':'신구조문대비표'} 1부.`,`      2. ${c.mode==='enact'?'제정 이유서':c.repeal?'폐지안':'개정문'} 1부.  끝.`);
  out.push({t:'p',text:B.join('\n')});
  return out;
}
// 의견수렴 결과(사전예고·직원 의견수렴): 제출 의견과 반영 여부·사유
function raOpinionBlocks(c, mode){
  const S=raSub_(mode), ops=raArr(S.opinions), n=raSubNeeds(mode), H=RA_CELL, q=x=>n.answered?x:'○○(해당 여부 확인)';
  const lead=[`「${c.title}」 ${c.word}(안) 의견수렴 결과`,'',
    `1. 의견수렴 개요`,`  가. 대국민 사전예고: ${S.noticeDone||q(n.notice?`${RA_ORG.notice_days}일 이상(기간: ○○. ○. ○.∼○○. ○. ○.)`:'해당 없음')}`,
    `  나. 직원 의견수렴: ${S.staffDone||q(n.staff?`${RA_ORG.staff_days}일 이상(기간: ○○. ○. ○.∼○○. ○. ○.)`:'생략(경미한 변경)')}`,'',
    `2. 제출 의견 및 반영 여부`+(ops.length?'':`\n  제출된 의견 없음`)].join('\n');
  const out=[{t:'p',text:lead,titleBold:1}];
  if(ops.length) out.push({t:'table',colWidths:[3500,8000,18128,7000,11000],rows:[[H('연번',{hd:1}),H('제출자',{hd:1}),H('의견 요지',{hd:1}),H('반영 여부',{hd:1}),H('사유',{hd:1})],
    ...ops.map((o,i)=>[H(i+1),H(o.who||''),H(o.what||''),H(o.res||'검토 중'),H(o.why||'')])]});
  out.push({t:'p',text:(n.notice||S.noticeDone)?`※ 사전예고에 제출된 의견의 반영 여부는 의견 제출자에게 통지함${raRefP('notice')}.  끝.`
    :`※ 제출 의견을 검토하여 ${RA_ORG.reg_word}안에 반영함${raRefP('staff')}.  끝.`});
  return out;
}
// 규제성 조문 후보: 의무·허가·제출·제한·금지 표현 — 기관(농진원·원장·부서·위원회) 자신의 의무는 규제가 아니다
const RA_REGUL_RE=/(하여야\s*한다|제출하여야|받아야\s*한다|허가|승인|신고|등록하여야|제한|금지|할\s*수\s*없다|아니\s*된다|의무|부담|수수료|과태료|제재|불이익)/;
function raRegulSelf(x){ const own=[RA_ORG.org_short,RA_ORG.org_name,RA_ORG.head,RA_ORG.deputy,'기관','주무부서','부서장','부서의 장','내규관리부서','위원회','위원장','간사','감사'].filter(Boolean).map(t=>t.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'));
  return new RegExp('^\\s*(?:[①-⑳㉑-㉟㊱-㊿]|\\d{1,2}\\.)?\\s*(?:'+own.join('|')+')(?:은|는|이|가)\\s').test(x); }
function raRegulAuto(c){
  // 개정은 새로 쓰거나 바뀐 항·호만 본다(그대로 둔 의무 조항은 신설·강화된 규제가 아니다)
  const parts=c.mode==='enact'?c.arts.map(a=>({a, t:a.body||''})):raArr(c.changes).filter(x=>x.type!=='delete').map(ch=>{
    const o=ch.type==='insert'?null:raOld(ch.no), old=new Set(o?raUnits(o.body).map(u=>u.text.trim()):[]);
    return {a:ch, t:raUnits(ch.body).filter(u=>!old.has(u.text.trim())).map(u=>u.text).join('\n')}; });
  const out=[];
  parts.forEach(({a,t})=>{ const m=t.split(/\n|(?<=다\.)\s+/).find(x=>RA_REGUL_RE.test(x)&&!raRegulSelf(x)); if(m) out.push(`${raLbl(a.no)}(${a.title||''}): ${m.trim().slice(0,90)}`); });
  return out.slice(0,8);
}
const RA_REGUL_ITEMS=[['need','규제의 필요성·정당성','규제를 하지 않아 심각한 문제가 생기는지, 자율·다른 방법(규제 대안)은 없는지'],
  ['scope','상위 법령·규정의 위임 범위 준수','상위 법령·규정의 위임 범위를 벗어나지 않는지'],['blanket','포괄 위임 여부','하위 규정·요령 등에 포괄적으로 위임하지 않는지'],
  ['target','규제 대상 선정 기준의 명확성','규제 대상과 기준을 구체적으로 정했는지'],['proc','절차의 투명성','규제 절차가 투명한지'],
  ['dup','중복 규제','이미 시행 중인 규제와 겹치지 않는지(겹치면 완화 방안)'],['comply','규제 순응의 실효성','회피 수단·과도한 제출 서류가 없는지, 이행을 확인할 수 있는지'],
  ['sunset','규제 존속 필요성(일몰)','일정 기간 뒤 재검토(일몰) 필요성']];
const RA_MARKS=[['○','적절'],['△','미흡'],['×','근거 없음'],['∨','확인필요'],['-','해당없음']];
// 규제가 없으면 판단 기본값은 “-(해당없음)”, 있으면 “∨(확인필요)”
function raRegulMark(c, mode, k){ const R=raSub_(mode).regul; return (R.marks||{})[k]||((R.content||raRegulAuto(c).length)?'∨':'-'); }
function raRegulBlocks(c, mode){
  const S=raSub_(mode), R=S.regul, H=RA_CELL, auto=raRegulAuto(c), law=raBasisList(c,mode);
  return [{t:'p',text:'자체 규제심사서',titleBold:1},{t:'table',colWidths:[10000,15000,9000,13628],rows:[
    [H('심사일자',{hd:1}),H(raToday(0)),H('심사자',{hd:1}),H(`${S.dept||c.dept} ${S.proposer||'○○○'}`)],
    [H('심사 내규명',{hd:1}),H(`「${c.title}」 ${c.word}(안)`,{cs:3})],
    [H('규제 내용',{hd:1}),H(R.content||(auto.length?auto.join('\n'):'신설·강화되는 규제 없음'),{cs:3})],
    [H('근거 및 관련 법령\n(법규 포함)',{hd:1}),H(R.basis||law.join(', ')||((R.content||auto.length)?'○○(규제의 근거가 되는 법령·상위 내규)':'해당 없음'),{cs:3})],
    [H('규제심사 사항 (○ 적절, △ 미흡, × 근거 없음, ∨ 확인필요, - 해당없음)',{hd:1,cs:4})],
    ...RA_REGUL_ITEMS.map(([k,t,d])=>[H(`${t}\n  ${d}`,{cs:3}),H(raRegulMark(c,mode,k))]),
    [H('검토(심사) 의견',{hd:1}),H(R.opinion||((R.content||auto.length)?'○○':'신설·강화되는 규제가 없어 해당 없음'),{cs:3})]]}];
}
// [별지 제8호 서식] 부패영향평가 기초자료
function raCorruptForm(kind){ return /정관/.test(kind)?'정관':/규정|규칙/.test(kind)?'규정/규칙':/세칙/.test(kind)?'시행세칙':'예규(지침 등)'; }
function raCorruptBlocks(c, mode){
  const S=raSub_(mode), n=raSubNeeds(mode), H=RA_CELL;
  const law=raBasisList(c,mode).map(x=>(x.match(/「[^」]+」/)||[x])[0]).filter((x,i,a)=>a.indexOf(x)===i).join(', ');
  const fm=raCorruptForm(c.kind), form=['정관','규정/규칙','시행세칙','예규(지침 등)'].map(f=>`${f===fm?'■':'□'} ${f}`).join('  ');
  return [{t:'p',text:'부패영향평가 기초자료',titleBold:1},{t:'table',colWidths:[10000,12000,12000,13628],rows:[
    [H('법령 등',{hd:1}),H(law||'해당 없음',{cs:3})],
    [H('구 분',{hd:1}),H(`${c.mode==='enact'?'■':'□'} 제정   ${c.mode==='enact'?'□':'■'} 개정   □ 현행`,{cs:3})],
    [H('형 식',{hd:1}),H(form,{cs:3})],
    [H('내규명',{hd:1}),H(c.title,{cs:3})],
    [H('입안부서\n(주무부서)',{hd:1}),H(S.dept||c.dept,{cs:3})],
    [H('제·개정 일정\n(예정)',{hd:1}),H(`심의 ${raDateStr(S.meet)||'○○. ○. ○.'}, 시행 ${raEffOf(c)}`,{cs:3})],
    [H('관련부서 협의',{hd:1}),H(S.agree?`${S.agree}`:n.agree?'대상부서: ○○팀 / 협의기간: ○○. ○. ○.∼○○. ○. ○. / 완료예정일: ○○. ○. ○.':'해당 없음',{cs:3})],
    [H('의견수렴 절차',{hd:1}),H(`대국민 사전예고: ${S.noticeDone||(n.notice?`${RA_ORG.notice_days}일 이상(기간 ○○)`:n.minor?'생략(경미한 변경)':'해당 없음')}\n직원 의견수렴: ${S.staffDone||(n.staff?`${RA_ORG.staff_days}일 이상(기간 ○○)`:'생략(경미한 변경)')}`,{cs:3})],
    [H('별도\n붙임자료',{hd:1}),H('1. 제·개정(안)(신·구 조문 비교표 포함)\n2. 필요 시 부패유발 문제점에 대한 검토의견 및 관련자료',{cs:3})],
    [H('작성자',{hd:1}),H(`부서명: ${S.dept||c.dept}`),H(`직급·성명: ${S.proposer||'○○○'}`),H(`전화: ${S.contact||'○○○-○○○○'}`)]]}];
}
// 서식 편집(의견수렴 결과·자체 규제심사서) — 미리보기 아래
function raSubEditor(mode, tab){
  const S=raSub_(mode);
  if(tab==='opinion'){
    const rows=raArr(S.opinions).map((o,i)=>`<tr><td><input class="ra-in sm" value="${_e(o.who||'')}" placeholder="제출자" aria-label="${i+1}번 제출자" oninput="raOpSet('${mode}',${i},'who',this.value)"></td>`+
      `<td><textarea class="ra-ta" rows="2" placeholder="의견 요지" aria-label="${i+1}번 의견 요지" oninput="raOpSet('${mode}',${i},'what',this.value)">${_e(o.what||'')}</textarea></td>`+
      `<td><select class="ra-in sm" aria-label="${i+1}번 반영 여부" onchange="raOpSet('${mode}',${i},'res',this.value)">${['검토 중','반영','일부 반영','미반영'].map(v=>`<option ${o.res===v?'selected':''}>${v}</option>`).join('')}</select></td>`+
      `<td><textarea class="ra-ta" rows="2" placeholder="반영·미반영 사유" aria-label="${i+1}번 사유" oninput="raOpSet('${mode}',${i},'why',this.value)">${_e(o.why||'')}</textarea></td>`+
      `<td><button class="ra-link" onclick="raOpDel('${mode}',${i})" aria-label="${i+1}번 의견 삭제">삭제</button></td></tr>`).join('');
    return `<div class="ra-subed"><b>제출 의견 입력</b><table class="ra-form ed"><thead><tr><th>제출자</th><th>의견 요지</th><th>반영 여부</th><th>사유</th><th></th></tr></thead><tbody>${rows||'<tr><td colspan="5" class="ra-hint">아직 입력한 의견이 없습니다.</td></tr>'}</tbody></table>`+
      `<button class="svc-btn sm" onclick="raOpAdd('${mode}')">＋ 의견 추가</button></div>`;
  }
  if(tab==='regul'){
    const R=S.regul, c=raDocCtx(mode), auto=raRegulAuto(c);
    return `<div class="ra-subed"><b>자체 규제심사 입력</b> ${raTip('규제 내용은 새·바뀐 조문 가운데 국민·신청인·임직원에게 의무·허가·제출·제한을 지우는 문장에서 자동으로 뽑습니다(기관 자신의 의무는 제외). 고쳐 쓰면 그 내용을 씁니다.')}`+
      `<label class="ra-f"><span>규제 내용</span><textarea class="ra-ta" rows="3" placeholder="${_e(auto.join(' / ')||'신설·강화되는 규제 없음')}" oninput="raRgSet('${mode}','content',this.value)">${_e(R.content)}</textarea></label>`+
      `<label class="ra-f"><span>근거 및 관련 법령</span><input class="ra-in" value="${_e(R.basis)}" placeholder="비우면 ‘관련 법령·위임 근거’ 입력값을 씁니다" oninput="raRgSet('${mode}','basis',this.value)"></label>`+
      `<table class="ra-form ed"><tbody>${RA_REGUL_ITEMS.map(([k,t,d])=>`<tr><td><b>${_e(t)}</b><div class="ra-hint">${_e(d)}</div></td><td><select class="ra-in sm" aria-label="${_e(t)} 판단" onchange="raRgMark('${mode}','${k}',this.value)">${RA_MARKS.map(([m,l])=>`<option value="${m}" ${raRegulMark(c,mode,k)===m?'selected':''}>${m} ${l}</option>`).join('')}</select></td></tr>`).join('')}</tbody></table>`+
      `<label class="ra-f"><span>검토(심사) 의견</span><textarea class="ra-ta" rows="3" oninput="raRgSet('${mode}','opinion',this.value)">${_e(R.opinion)}</textarea></label></div>`;
  }
  return '';
}
function raOpAdd(mode){ raSub_(mode).opinions.push({who:'',what:'',res:'검토 중',why:''}); _raSave(); raRerender(mode); }
function raOpDel(mode,i){ raSub_(mode).opinions.splice(i,1); _raSave(); raRerender(mode); }
function raOpSet(mode,i,k,v){ const o=raSub_(mode).opinions[i]; if(!o) return; o[k]=v; _raSave(); raSubRedraw(mode); }
function raRgSet(mode,k,v){ raSub_(mode).regul[k]=v; _raSave(); raSubRedraw(mode); }
function raRgMark(mode,k,v){ raSub_(mode).regul.marks[k]=v; _raSave(); raSubRedraw(mode); }
// 제출 전 점검표: 막는 문제(err)·보완 권장(warn)·확인(ok)
function raSubmitCheck(mode, B){
  const S=RA[mode], sub=raSub_(mode), n=raSubNeeds(mode), out=[], add=(st,t,act)=>out.push({st,t,act}), picks=raPicks(mode), names=Object.fromEntries(raDocList(mode));
  if(n.level==='ye') add('warn',`예규는 ${RA_ORG.head} 결재로 정합니다 — ${RA_ORG.reg_word}심의 안건 대신 결재 문서로 올리세요${raRefP('level_ye')}.`);
  if(n.level==='reg') add('ok',`규정(이사회 의결 대상): 상급위원회 ${RA_ORG.reg_word}심의${raRefP('upper_review')} 뒤 이사회에 부의합니다.`);
  if(n.minor) add('ok',`경미한 변경: ${RA_ORG.reg_word}심의를 생략하고 ${RA_ORG.reg_word}관리부서장 심사로 대신할 수 있습니다${raRefP('minor_skip')}.`);
  const lint=raArr(S.lint), le=lint.filter(i=>i.level==='error').length;
  if(S.repeal){ const R=raArr(S.repealRefs); if(R.length) add('warn',`이 ${RA_ORG.reg_word}${raJosa(RA_ORG.reg_word,['을','를'])} 인용하는 다른 ${RA_ORG.reg_word} ${R.length}개를 함께 고쳐야 합니다.`); add('warn','폐지 당시 진행 중인 업무가 있으면 부칙에 경과조치를 넣으세요.'); }
  else if(!S.lint) add('warn','조문 형식 점검을 아직 하지 않았습니다.',`raLint('${mode}')`);
  else add(le?'err':'ok',le?`조문 형식 점검 오류 ${le}건이 남아 있습니다.`:'조문 형식 점검 — 오류 없음');
  const ph=picks.filter(k=>k!=='cmp'&&/[○△]{2}/.test(B[k]||''));
  add(ph.length?'warn':'ok',ph.length?`채우지 않은 ○○ 자리표시: ${ph.map(k=>names[k]).join(', ')}`:'자리표시(○○) 없음');
  const rv=S.review; if(S.repeal){} else if(!rv) add('warn','심의기준 사전검토를 아직 하지 않았습니다.');
  else { const bad=raArr(rv.rows).filter(r=>r.status==='warn').length; add(bad?'err':'ok',bad?`사전검토 ‘보완 필요’ ${bad}개 항목이 남아 있습니다.`:'심의기준 사전검토 — 보완 필요 없음'); }
  const nt=S.nota&&S.nota.res; const ne=nt?Object.values(nt).reduce((m,f)=>m+f.filter(x=>x.level==='error').length,0):0;
  add(!nt?'warn':ne?'warn':'ok',!nt?'공문서 표기 점검을 아직 하지 않았습니다.':ne?`공문서 표기 오류 ${ne}건`:'공문서 표기 — 오류 없음');
  add(String(B.c.addenda||'').trim()?'ok':'err',String(B.c.addenda||'').trim()?'부칙(시행일) 있음':'부칙(시행일)이 없습니다.');
  if(mode==='amend'&&!RA.amend.repeal&&!raEffChanges().length&&!raEffAppx().length&&!Object.keys(raMoves()).length) add('err','개정 내용(수정안)이 없습니다.');
  if(mode==='amend'&&!raMvValid().ok) add('err','조 번호 이동표에 문제가 있습니다: '+raMvValid().errs.join(' · '));
  if(mode==='amend'&&!S.repeal&&(raEffChanges().length||raEffAppx().length||Object.keys(raMoves()).length)){ const rt=raRoundTrip(); if(rt&&!rt.ok) add('err',`개정문을 현행에 적용한 결과가 수정안과 ${rt.diffs.length}곳 다릅니다(확인 단계 “개정문 검증”).`); else if(rt) add('ok','개정문 검증 — 현행에 적용하면 수정안과 일치'); }
  const pv=raAiProv(mode);                                   // AI가 쓴 조문은 사람이 대조·확인한 뒤 낸다
  const aok=raAiOk(mode), stale=sub.aiOk&&!aok;
  if(pv) add(aok&&raMe()?'ok':'err',aok&&raMe()?`AI 작성분 검토 확인 — ${raMe()}(${raAiParts(pv)})`
    :stale?`검토 확인 뒤 조문·이유·사전검토가 바뀌었습니다 — 바뀐 내용을 다시 검토하고 “AI 작성분 검토 확인”에 다시 체크하세요.`
    :`AI 작성분(${raAiParts(pv)}) — 현행·근거와 대조해 검토한 뒤 “AI 작성분 검토 확인”에 체크하세요.`);
  if(mode==='amend'&&!S.repeal){ const sc=raAmendScale(); if(sc.full&&!RA.amend.fullRev) add('warn',`조문의 ${Math.round(sc.ratio*100)}%를 고칩니다 — 3분의 2 이상이면 전부개정 방식입니다${raRefP('full_rev')}.`); }
  const rel=raRelRegs(mode); if(rel.length&&!/다른\s*\S*\s*개정/.test(B.c.addenda||'')) add('warn',`다른 ${RA_ORG.reg_word} ${rel.length}건이 바뀌는 조문을 인용합니다 — 부칙에 “다른 ${RA_ORG.reg_word}의 개정”을 넣으세요.`);
  add(sub.dept&&sub.proposer?'ok':'warn',sub.dept&&sub.proposer?`제안: ${sub.dept} ${sub.proposer}`:'제안 부서·제안자(직위·성명)를 입력하세요.');
  if(sub.open==='비공개'&&!String(sub.openWhy||'').trim()) add('warn','비공개 사유를 입력하세요(공개 여부는 심의사항입니다).');
  if(!n.answered){ if(raProcOn()) add('warn','절차 안내의 질문(경미한 변경·국민 권리·여러 부서·영향·규제)에 답하면 필요한 서식이 정해집니다.',"raTab('proc')"); }
  else {
    if(n.notice) add(sub.noticeDone?'ok':'warn',sub.noticeDone?`대국민 사전예고: ${sub.noticeDone}`:`대국민 사전예고(${RA_ORG.notice_days}일 이상) 실시 기간을 입력하세요.`);
    if(n.staff) add(sub.staffDone?'ok':'warn',sub.staffDone?`직원 의견수렴: ${sub.staffDone}`:`직원 의견수렴(${RA_ORG.staff_days}일 이상) 실시 기간을 입력하세요.`);
    if(n.agree) add(sub.agree?'ok':'warn',sub.agree?`관련 부서 협의: ${sub.agree}`:'여러 부서 소관 — 관련 부서 협의 결과를 입력하세요.');
    if(n.regul){ const R=sub.regul, full=RA_REGUL_ITEMS.every(([k])=>(R.marks||{})[k]), op=String(R.opinion||'').trim();
      add(!picks.includes('regul')?'warn':full&&op?'ok':'warn',!picks.includes('regul')?'유사 행정규제 — 자체 규제심사서[별지 제5호 서식]를 패키지에 넣으세요.':full&&op?'자체 규제심사서 — 판단·의견 입력 완료':'자체 규제심사서의 항목별 판단과 검토 의견을 입력하세요.'); }
    if(n.corrupt) add(!picks.includes('corrupt')?'warn':sub.corrupt?'ok':'warn',!picks.includes('corrupt')?'국민 생활 영향 — 부패영향평가 기초자료[별지 제8호 서식]를 패키지에 넣으세요.':sub.corrupt?`부패영향평가 결과: ${sub.corrupt}`:`부패영향평가 결과(원안 동의 또는 개선의견 반영)를 입력하세요${raRefP('corrupt')}.`);
  }
  const rg=raRegulAuto(B.c); if(rg.length&&!n.regul) add('warn',`국민·임직원에게 의무·허가·신고를 지우는 조문 ${rg.length}건 — 유사 행정규제면 자체 규제심사서[별지 제5호 서식]가 필요합니다${raRefP('regul')}.`,"raTab('proc')");
  const oc=raOpCount(sub); if(oc.open) add('err',`반영 여부를 정하지 않은 의견 ${oc.open}건`);
  if(sub.meet){ const due=raDueDate(sub.meet), now=new Date(); now.setHours(0,0,0,0);
    add(now>due?'warn':'ok',`제출 기한: ${raDateFmt(due,1)}(위원회 ${raDateFmt(raYmdP(sub.meet),1)} 개최 7일 전${raRef('submit_due')?`, 「${raRules()}」 ${raRef('submit_due')}`:''}) · 위원 통보는 개최 3일 전까지`+(now>due?' — 기한이 지났습니다. 긴급한 사유를 적어 제출하세요.':''));
    const em=String(raEffOf(B.c)).match(/(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\./); if(em&&new Date(+em[1],+em[2]-1,+em[3])<=raYmdP(sub.meet)) add('warn',`시행일(${raEffOf(B.c)})이 심의 예정일보다 빠르거나 같습니다.`); }
  else add('warn','심의(위원회) 예정일을 입력하면 제출 기한(7일 전)을 알려 드립니다.');
  return out;
}
function raSubmitCheckView(mode, B){
  const ord={err:0,warn:1,ok:2}, L=raSubmitCheck(mode,B).slice().sort((x,y)=>ord[x.st]-ord[y.st]), e=L.filter(x=>x.st==='err').length, w=L.filter(x=>x.st==='warn').length;   // 고칠 것부터
  const ic={ok:'check',warn:'alert',err:'bad'};
  return `<div class="ra-subck-h ${e?'err':w?'warn':'ok'}">${raIc(e?'bad':w?'alert':'check')}<b>${e?`제출 전에 고칠 문제 ${e}건`:w?`보완 권장 ${w}건 — 제출은 가능합니다`:'제출 준비 완료'}</b></div>`+
    `<ul class="ra-subck">${L.map(x=>`<li class="st-${x.st}">${raIc(ic[x.st])}<span>${_e(x.t)}</span>${x.act?` <button class="ra-link" onclick="${x.act}">바로 하기</button>`:''}</li>`).join('')}</ul>`;
}
function raSubmitPanel(mode, B){
  const S=raSub_(mode), n=raSubNeeds(mode);
  const f=(k,l,ph,type)=>`<label class="ra-f"><span>${l}</span><input class="ra-in" ${type?`type="${type}"`:''} value="${_e(S[k]||'')}" placeholder="${_e(ph||'')}" oninput="raSubSet('${mode}','${k}',this.value)"></label>`;
  const openSel=`<label class="ra-f"><span>공개 여부</span><select class="ra-in" onchange="raSubSet('${mode}','open',this.value);raRerender('${mode}')">${['공개','비공개'].map(v=>`<option ${S.open===v?'selected':''}>${v}</option>`).join('')}</select></label>`;
  const form=`<div class="ra-grid2">${f('dept','제안(주무) 부서','예) 경영기획팀')}${f('proposer','제안자 직위·성명','예) 팀장 홍길동')}</div>`+
    `<div class="ra-grid2">${f('meet','심의(위원회) 예정일','', 'date')}${f('contact','작성자 전화번호','예) 063-919-0000')}</div>`+
    `<div class="ra-grid2">${f('noticeDone','대국민 사전예고 실시',n.notice?`예) ${RA_ORG.notice_days}일간(○. ○.∼○. ○.) 홈페이지 게시, 의견 0건`:'해당 시 입력')}${f('staffDone','직원 의견수렴 실시',`예) ${RA_ORG.staff_days}일간(○. ○.∼○. ○.) 내부포털 게시`)}</div>`+
    `<div class="ra-grid2">${f('agree','관련 부서 협의',n.agree?'예) 인사팀 협의 완료(○. ○.)':'해당 시 입력')}${f('corrupt','부패영향평가 결과',n.corrupt?'예) 원안 동의(○. ○.)':'해당 시 입력')}</div>`+
    `<div class="ra-grid2">${f('basis','관련 법령·위임 근거','예) 「공공기관의 운영에 관한 법률」 제50조')}${f('budget','재정 소요(해당 시)','예) 연간 1,200만원(출장 30회 × 40만원)')}</div>`+
    `<div class="ra-grid2">${openSel}${S.open==='비공개'?f('openWhy','비공개 사유','예) 「공공기관의 정보공개에 관한 법률」 제9조제1항제○호'):'<div></div>'}</div>`;
  const need=n.answered?`<div class="ra-hint">절차 답변 기준 필요 서식: 심의안건서·${B.c.mode==='enact'?'내규안':'개정문·신구조문대비표'}·이유서·의견수렴 결과${n.regul?'·자체 규제심사서':''}${n.corrupt?'·부패영향평가 기초자료':''} <button class="ra-link" onclick="raSubPickReq('${mode}')">패키지에 필요한 서식만 담기</button></div>`:'';
  const pv=raAiProv(mode);
  const aiBox=`<div class="ra-aichk">${pv?`<label class="ra-chk"><input type="checkbox" ${raAiOk(mode)?'checked':''} onchange="raAiConfirm('${mode}',this.checked)"> AI 작성분 검토 확인 <span class="ra-sub">${raAiParts(pv)}</span></label>`:''}`+
    `<label class="ra-f ra-me"><span>검토자(직위·성명)</span><input class="ra-in" value="${_e(raMe())}" placeholder="예) 주임 홍길동" oninput="raMeSet(this.value);raSubRedraw('${mode}')"></label>`+
    `<label class="ra-chk"><input type="checkbox" ${RA[mode].aiMark!==false?'checked':''} onchange="raSet('${mode}.aiMark',this.checked)"> 문서 끝에 작성 지원·검토 표기 ${raTip('저장하는 문서 끝에 “작성 지원: AI 초안 활용(모델), 조문 N개 중 M개 담당자 수정 · 검토: 검토자(날짜)”를 붙입니다. AI를 쓰지 않았으면 규칙 기반 작성 지원으로 적습니다.')}</label></div>`;
  const ck=raSubmitCheck(mode,B), ce=ck.filter(x=>x.st==='err').length, cw=ck.filter(x=>x.st==='warn').length;
  return `<details class="ra-det ra-subp"${RA[mode].subOpen||ce?' open':''} ontoggle="RA['${mode}'].subOpen=this.open;_raSave()"><summary><b>${raIc('doc')}심의 제출 준비</b> <span class="ra-chip ${ce?'bad':cw?'warn':'ok'}">${ce?`고칠 문제 ${ce}건`:cw?`보완 권장 ${cw}건`:'제출 준비 완료'}</span> <span class="ra-sub">제안 부서·심의일 등 입력${raRules()?` · 「${_e(raRules())}」 [별지 제3호 서식] 기준`:''}</span></summary>`+
    form+aiBox+need+`<div id="raSubCk">${raSubmitCheckView(mode,B)}</div>`+
    `<div class="ra-row"><button class="svc-btn yes" onclick="raSubmitExport('${mode}','hwpx')">${raIc('doc')}심의 제출 패키지 한글(.hwpx)</button>${raTip('아래에서 체크한 문서를 심의안건서 → 내규안 → 신구조문대비표 → 이유서 → 의견수렴 결과 → (자체 규제심사서·부패영향평가 기초자료) → 사전검토 의견서 순서로 한 파일에 담습니다. 심의안건서의 붙임 목록도 담은 문서에 맞춥니다.')}</div></details>`;
}
function raSubPickReq(mode){ RA[mode].picks=raSubmitDefaults(mode); _raSave(); raRerender(mode); _toast('필요한 서식만 담았습니다.'); }
const RA_SUBMIT_ORDER=['request','agenda','law','cmp','reason','notice','staff','opinion','regul','corrupt','review'];
// ══════════════════════════════════════════════════════════════════════════
// AI 산출물의 사람 검토 — AI 원문 대비 수정 여부 · 검토 확인 · 문서 표기 · 작업 실적 대장
// ══════════════════════════════════════════════════════════════════════════
const raNormT=t=>String(t||'').replace(/\s+/g,'');
function raMe(){ return String((RA.me||{}).name||'').trim(); }
function raMeSet(v){ RA.me=Object.assign({},RA.me,{name:String(v||'').slice(0,40)}); _raSave(); }
function raAiSame(c){ return raNormT((c.title||'')+(c.body||''))===raNormT((c.aiTitle||'')+(c.ai||'')); }
function raAiChip(c,i){ if(typeof c.ai!=='string') return ''; const same=raAiSame(c);
  return `<span class="ra-chip ${same?'warn':'ok'}" id="raAi${i}" title="${same?'AI가 쓴 문장 그대로입니다. 현행·근거와 대조해 검토하세요.':'담당자가 AI 원문을 고쳤습니다.'}">${same?'AI 원문 그대로':'사람이 고침'}</span>`; }
function raProvSum(model, items){ const same=items.filter(x=>x.same).length; return {model:model||'AI', total:items.length, same, edited:items.length-same, items}; }
// AI가 쓴 조문이 지금 얼마나 그대로인지(제정: 초안 원문과 조별로, 개정: 수정안 카드별로)
function raAiProv(mode){
  const rv=RA[mode]&&RA[mode].review, rvAi=rv&&rv.model?rv.model:'';     // AI 사전검토 의견도 사람이 확인할 AI 산출물이다
  let pv=null;
  if(mode==='enact'){ const D=RA.enact.draft;
    if(D&&D.ai){ const cur=Object.fromEntries(raParse(D.text||'').articles.map(a=>[a.no,raNormT(a.title+a.body)]));
      const items=raParse(D.ai).articles.map(a=>({no:a.no, same:cur[a.no]===raNormT(a.title+a.body)}));
      if(items.length) pv=raProvSum(D.model,items); } }
  else if(mode==='amend'){ const items=raArr(RA.amend.changes).filter(c=>typeof c.ai==='string').map(c=>({no:c.no, same:raAiSame(c)}));
    if(items.length) pv=raProvSum(RA.amend.model,items); }
  else return null;
  if(!pv&&!rvAi) return null;
  return Object.assign(pv||{model:rvAi,total:0,same:0,edited:0,items:[]},{review:rvAi});
}
// 확인할 AI 산출물을 한 줄로: “AI가 쓴 조문 2개(원문 그대로 1 · 고침 1)·AI 사전검토 의견”
function raAiParts(pv){ return [pv.total?`AI가 쓴 조문 ${pv.total}개(원문 그대로 ${pv.same} · 고침 ${pv.edited})`:'',pv.review?'AI 사전검토 의견':''].filter(Boolean).join('·'); }
// 검토 확인은 확인한 그 조문에만 유효하다 — 확인 뒤 조문(본문·부칙·이유)이 바뀌면 다시 확인해야 한다
function raAiSig(mode){ const D=RA.enact.draft||{}, A=RA.amend, rv=RA[mode].review||{};
  const ai=[raArr(rv.rows).map(r=>r.ai||''), rv.delegation||'', rv.overall||''];      // 사전검토를 다시 하면 AI 의견도 다시 확인
  const t=mode==='enact'?JSON.stringify([D.text,D.addenda,D.purpose,D.main,ai])
    :JSON.stringify([raArr(A.changes).map(c=>[c.type,c.no,c.title,c.body]),A.addenda,A.purpose,A.main,ai]);
  let h=5381; const x=raNormT(t); for(let i=0;i<x.length;i++) h=((h<<5)+h+x.charCodeAt(i))|0; return (h>>>0).toString(36)+':'+x.length; }
function raAiOk(mode){ const S=raSub_(mode); return !!(S.aiOk&&S.aiSig===raAiSig(mode)); }
function raAiConfirm(mode, on){ const S=raSub_(mode); S.aiOk=!!on; S.aiSig=on?raAiSig(mode):''; _raSave(); raSubRedraw(mode); }
function raAiProvLine(mode){ const pv=raAiProv(mode); return pv?`<span class="ra-sub">AI가 쓴 조문 ${pv.total}개 — 원문 그대로 ${pv.same}${RA_VR}사람이 고침 ${pv.edited}</span>`:''; }
// picks: 저장하는 문서 — 사전검토 의견서를 넣을 때만 AI 검토의견을 표기한다
function raAiUsed(mode, picks){ const pv=raAiProv(mode); if(!pv) return null;
  const rv=pv.review&&(!picks||picks.includes('review'))?pv.review:'';
  return pv.total||rv?Object.assign({},pv,{review:rv,model:pv.total?pv.model:rv}):null; }
function raAiMarkText(mode, picks){
  const pv=raAiUsed(mode,picks), who=raMe(), ok=raAiOk(mode);
  const head=pv?`※ 작성 지원: 규정 제·개정 에이전트 — `+[pv.total?`AI 초안 활용(${pv.model}), AI가 쓴 조문 ${pv.total}개 중 ${pv.edited}개 담당자 수정`:'',pv.review?`AI 사전검토 의견 활용(${pv.review})`:''].filter(Boolean).join(', '):'※ 작성 지원: 규정 제·개정 에이전트(규칙 기반 점검·문서 작성)';
  return `${head} · 검토: ${who||'          '}${pv&&!ok?'(검토 확인 전)':''} (${raToday(0)})`;
}
function raAiMarkBlocks(mode, picks){ return RA[mode].aiMark===false?[]:[{t:'p',text:''},{t:'p',text:raAiMarkText(mode,picks)}]; }
function raLedgerMeta(mode, kind, picks){ const pv=raAiUsed(mode,picks);
  return {kind, reg:raDocCtx(mode).title, ai:pv?pv.model:'', total:pv?pv.total:0, edited:pv?pv.edited:0, reviewed:!!(raMe()&&(!raAiProv(mode)||raAiOk(mode)))}; }
function raNowStr(){ const d=new Date(), z=n=>String(n).padStart(2,'0'); return `${d.getFullYear()}-${z(d.getMonth()+1)}-${z(d.getDate())} ${z(d.getHours())}:${z(d.getMinutes())}`; }
// 저장한 산출물 기록: 이 브라우저 대장에 남기고, 기관 대장(서버)에는 메타데이터만 보낸다(본문·질의·이름 제외)
async function raLedgerAdd(meta){
  const L=RA.ledger=Object.assign({items:[],srv:null},RA.ledger||{});
  const rec=Object.assign({at:raNowStr(), ts:Date.now(), who:raMe(), pending:!!(RA_ORG&&RA_ORG._ledger)},meta); L.items=[rec,...raArr(L.items)].slice(0,500); _raSave();   // 기관 대장이 꺼져 있으면 서버로 보내지 않는다
  await raLedgerFlush();
}
// 기관 대장에 아직 못 보낸 기록(서버 혼잡·GitHub 오류·네트워크)을 다시 보낸다 — 실적이 조용히 빠지지 않게
let _raLedgerBusy=false, _raLedgerLast=0;
async function raLedgerFlush(auto){
  if(_raLedgerBusy||!(RA_ORG&&RA_ORG._ledger)) return;
  if(auto&&Date.now()-_raLedgerLast<60000) return;             // 화면이 저절로 다시 보낼 때는 1분에 한 번만(서버를 두드리지 않게)
  _raLedgerBusy=true; _raLedgerLast=Date.now();
  try{ const L=RA.ledger||{}; let n=0, sent=0;
    for(const rec of raArr(L.items).filter(x=>x.pending).reverse()){
      if(n++>=20) break;
      try{ const {who,pending,stored,tries,...send}=rec; send.resend=!!tries; rec.tries=(tries||0)+1;     // 다시 보내는 기록은 처음 저장한 때(ts)로 남긴다
        const r=await fetch(raApi('/api/regagent/ledger'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(send)});
        const d=await r.json(); rec.stored=!!(d&&d.stored); rec.pending=!rec.stored&&!!(d&&d.retry); if(rec.stored) sent++;   // 기관 대장이 없는 배포(retry 없음)는 다시 보내지 않는다
        if(rec.pending) break; }
      catch(e){ break; }                                      // 연결이 안 되면 다음 기회에
    }
    if(sent){ L.srv=null; _raSave(); if(RA.tab==='ledger') raRerender('ledger'); }
  } finally{ _raLedgerBusy=false; }
}
const RA_LEDGER_K={advise:'자문 회신',enact:'제정안 문서',amend:'개정안 문서',submit:'심의 제출 패키지',bulk:'일괄 정비 문서',plan:'추진계획표'};
function raPct(a,b){ return b?Math.round(a/b*100)+'%':'—'; }
function raLedgerView(){
  const L=RA.ledger=Object.assign({items:[],srv:null},RA.ledger||{}), items=raArr(L.items), ym=raNowStr().slice(0,7), cur=items.filter(x=>String(x.at).startsWith(ym));
  const ai=cur.filter(x=>x.ai), sum=(a,k)=>a.reduce((m,x)=>m+(+x[k]||0),0);
  const tot=sum(ai,'total'), ed=sum(ai,'edited'), cit=sum(cur,'cites'), cok=sum(cur,'cites_ok');
  const kpi=(l,v,s)=>`<div class="ra-kpi"><div class="ra-kpi-l">${l}</div><div class="ra-kpi-v">${v}</div><div class="ra-kpi-s">${s}</div></div>`;
  const tiles=`<div class="ra-kpis">`+kpi('이번 달 산출물',`${cur.length}<small>건</small>`,`누적 ${items.length}건`)+kpi('AI 활용',`${ai.length}<small>건</small>`,`산출물의 ${raPct(ai.length,cur.length)}`)+
    kpi('사람 검토 확인',raPct(cur.filter(x=>x.reviewed).length,cur.length),`${cur.filter(x=>x.reviewed).length}/${cur.length}건`)+
    kpi('AI 작성분 담당자 수정',raPct(ed,tot),`${ed}/${tot}건(조문·회신)`)+kpi('회신 인용 원문 일치',raPct(cok,cit),`${cok}/${cit}건`)+`</div>`;
  const rows=items.slice(0,200).map(x=>`<tr><td>${_e(x.at)}</td><td>${_e(RA_LEDGER_K[x.kind]||x.kind)}</td><td>${_e(x.reg||'')}</td><td>${x.ai?`<span class="ra-chip sem">${_e(x.ai)}</span>`:'규칙 기반'}</td>`+
    `<td>${x.total?`${x.edited}/${x.total}`:'—'}</td><td>${x.cites?`${x.cites_ok}/${x.cites}`:'—'}</td><td>${x.reviewed?`확인 ${_e(x.who||'')}`:'<span class="ra-chip warn">미확인</span>'}</td><td>${x.stored?'저장됨':x.pending?'<span class="ra-chip warn" title="기관 대장에 아직 못 보냈습니다. 다음에 자동으로 다시 보냅니다.">대기</span>':'—'}</td></tr>`).join('');
  const table=items.length?`<div class="ra-tbl-w"><table class="ra-tbl"><thead><tr><th>일시</th><th>산출물</th><th>대상</th><th>AI</th><th>AI 작성분 수정/전체</th><th>인용 원문 일치</th><th>검토</th><th>기관 대장</th></tr></thead><tbody>${rows}</tbody></table></div>`
    :`<div class="ra-empty sm">${raIc('doc')}아직 저장한 산출물이 없습니다. 자문 회신·제정·개정 문서를 한글(hwpx)로 저장하면 여기에 쌓입니다.</div>`;
  const acts=items.length?`<div class="ra-row"><button class="svc-btn" onclick="raLedgerCsv()">${raIc('doc')}엑셀로 저장</button><button class="svc-btn ghost" onclick="raLedgerClear()">이 브라우저 대장 비우기</button></div>`:'';
  const S=L.srv;
  if(!S) setTimeout(raLedgerSrv,0);
  if(items.some(x=>x.pending)) setTimeout(()=>raLedgerFlush(true),0);
  const srv=!S?raSpin('기관 대장을 불러오는 중…'):S.disabled?`<div class="ra-note">${raIc('info')}<span>기관 전체 실적 대장은 꺼져 있습니다(기본). 이 브라우저 대장만 남고 서버로는 아무것도 보내지 않습니다. 기관 실적을 모으려면 이 서비스 관리자에게 “실적 대장 켜기(LEDGER_ENABLED)”를 요청하세요.</span></div>`:!S.available?`<div class="ra-note">${raIc('info')}<span>기관 전체 대장이 설정되지 않았습니다. 지금은 이 브라우저 대장만 남습니다. 모든 사용자의 실적을 월별로 모으려면 이 서비스 관리자에게 “서버 저장 설정(GITHUB_TOKEN·GITHUB_REPO)”을 요청하세요.</span></div>`
    :raArr(S.months).length?`<div class="ra-tbl-w"><table class="ra-tbl"><thead><tr><th>월</th><th>산출물</th><th>종류</th><th>AI 활용</th><th>검토 확인</th><th>AI 작성분 수정</th><th>인용 원문 일치</th></tr></thead><tbody>`+
      S.months.map(m=>`<tr><td>${_e(m.month)}</td><td>${m.count}</td><td>${Object.entries(m.kinds||{}).map(([k,n])=>`${_e(RA_LEDGER_K[k]||k)} ${n}`).join(''+RA_VR+'')}</td><td>${m.ai}</td><td>${raPct(m.reviewed,m.count)}</td><td>${raPct(m.edited,m.total)}</td><td>${raPct(m.cites_ok,m.cites)}</td></tr>`).join('')+`</tbody></table></div>`
    :`<div class="ra-empty sm">기관 대장에 아직 기록이 없습니다.</div>`;
  return `<div class="ra-wide">${raSec(1,'내 작업 실적',raTip('AI가 만든 결과(초안·회신·검토의견)를 사람이 확인해 실제 업무 문서로 저장한 기록입니다. 문서를 한글(hwpx)로 저장할 때 자동으로 남습니다.'),
      tiles+`<div class="ra-row"><label class="ra-f ra-me"><span>검토자(직위·성명)</span><input class="ra-in" value="${_e(raMe())}" placeholder="예) 주임 홍길동" oninput="raMeSet(this.value)"></label></div>`+table+acts)}`+
    `${raSec(2,'기관 전체 실적(월별)',raTip('켜 두면 서버에 저장 시각·산출물 종류·형식·대상 내규명·AI 모델·작성분과 수정 수·인용 일치 수·검토 확인 여부만 모입니다. 문서 본문·질의 내용·검토자 이름은 보내지 않습니다.'),srv)}</div>`;
}
async function raLedgerSrv(){ const L=RA.ledger; try{ const d=await raGet('/api/regagent/ledger'); L.srv=d&&d.success?{available:!!d.available,disabled:!!d.disabled,months:raArr(d.months)}:{available:false,months:[]}; }catch(e){ L.srv={available:false,months:[]}; } if(RA.tab==='ledger') raRerender('ledger'); }
function raLedgerCsv(){
  const q=v=>`"${String(v==null?'':v).replace(/"/g,'""')}"`;
  const lines=[['일시','산출물','대상','AI','AI 작성분 전체','AI 작성분 수정','인용','인용 원문 일치','검토 확인','검토자','형식','기관 대장'].map(q).join(',')]
    .concat(raArr(RA.ledger.items).map(x=>[x.at,RA_LEDGER_K[x.kind]||x.kind,x.reg,x.ai||'규칙 기반',x.total||0,x.edited||0,x.cites||0,x.cites_ok||0,x.reviewed?'예':'아니오',x.who||'',x.fmt||'',x.stored?'예':x.pending?'대기':'아니오'].map(q).join(',')));
  const a=document.createElement('a'); a.href=URL.createObjectURL(new Blob(['﻿'+lines.join('\r\n')],{type:'text/csv'})); a.download=`작업실적_${raNowStr().slice(0,10)}.csv`;
  document.body.appendChild(a); a.click(); setTimeout(()=>{ URL.revokeObjectURL(a.href); a.remove(); },500);
}
function raLedgerClear(){ if(!confirm('이 브라우저에 남긴 작업 실적을 모두 지울까요? (기관 대장은 그대로입니다)')) return; RA.ledger.items=[]; _raSave(); raRerender('ledger'); }

function raSubmitExport(mode, fmt){
  const B=raDocsBuild(mode), L=raSubmitCheck(mode,B), e=L.filter(x=>x.st==='err');
  if(e.length&&!confirm(`제출 전에 고칠 문제가 ${e.length}건 있습니다:\n- ${e.map(x=>x.t).join('\n- ')}\n\n그래도 패키지를 만들까요?`)) return;
  const picks=RA_SUBMIT_ORDER.filter(k=>raPicks(mode).includes(k)&&(k!=='review'||RA[mode].review));
  if(!picks.includes('agenda')) picks.unshift('agenda');
  B.blk.agenda=raAgendaBlocks(B.c,mode,picks);          // 붙임 목록을 실제로 담는 문서에 맞춘다
  if(picks.includes('request')) B.blk.request=raRequestBlocks(B.c,mode,picks);
  const names=Object.fromEntries(raDocList(mode));
  raSaveFile(fmt, `${B.c.title}_${B.c.word}안_심의제출`, raDocBlocks(B,picks).concat(raAiMarkBlocks(mode,picks)), `심의 제출 패키지(${picks.map(k=>names[k]).join('·')})`, raLedgerMeta(mode,'submit',picks));
}

// ══════════════════════════════════════════════════════════════════════════
// 에이전트 모드 — 한 문장 지시 → 계획 → 단계별 자동 수행(진행 과정을 그대로 보여 줌)
// 서버는 계획만 세우고(/api/regagent/plan), 각 단계는 기존 API를 차례로 호출한다.
// ══════════════════════════════════════════════════════════════════════════
const RA_AG_EX=[
  ['개정','여비규정 제15조의 일비를 3만원으로 올려줘'],
  ['개정','여비규정의 국내 출장 숙박비 상한을 실비 기준으로 바꾸고 싶어'],      // 내규명을 넣어 둔다 — 없으면 유사 검색 1위(공무국외출장 관리규칙)로 간다
  ['제정','업무용 드론 운영지침을 새로 만들어줘'],
  ['일괄 정비','기획운영본부를 경영기획본부로 모든 내규에서 바꿔줘'],
  ['상위법','「공공기관의 운영에 관한 법률」 제31조가 개정됐어'],
  ['다른 기관','다른 기관은 재택근무를 어떻게 규정했어?'],
  ['자문','국내 출장 숙박비 상한액은 얼마인가요?'],
];
// 예시 — 화면에서 고른 기관은 서버가 그 기관 내규로 만든 예시(/api/regagent/config examples), 없으면 위 손본 예시
function raAgEx(){ return RA_ORG&&raArr(RA_ORG._ex).length?RA_ORG._ex:RA_AG_EX; }
function raExReg(){ const m=raAgEx1().match(/^(.+?)(?:\s+제\s*\d|의\s)/); return m?m[1].trim():'여비규정'; }   // 예시에 쓴 내규명
function raAgEx1(){ const e=raAgEx(); return (e.find(x=>x[0]==='개정')||e[0]||['',''])[1]; }
const RA_MODE_L={amend:'개정',enact:'제정',bulk:'일괄 정비',upper:'상위법 영향',compare:'다른 기관 사례',advise:'내규 자문',check:'조문 점검'};
function raAgentView(){
  const G=RA.agent;
  const mic={'개정':'amend','제정':'enact','일괄 정비':'bulk','상위법':'upper','다른 기관':'search','자문':'advise'};
  const exb=([k,t])=>`<button class="ra-ag-ex" onclick="raAgentEx('${_a(t)}')"><span class="ra-ag-ex-k">${raIc(mic[k]||'spark')}${_e(k)}</span><span class="ra-ag-ex-t">${_e(t)}</span></button>`;
  const seen=new Set(), main=[], rest=[]; raAgEx().forEach(x=>{ (seen.has(x[0])||main.length>=4?rest:main).push(x); seen.add(x[0]); });   // 종류마다 하나씩 넷만
  const ex=main.map(exb).join('')+(rest.length?(RA.ui&&RA.ui.exMore?rest.map(exb).join(''):`<button class="ra-ag-ex ra-ag-more" onclick="RA.ui=RA.ui||{};RA.ui.exMore=true;_raSave();raRerender('agent')"><span class="ra-ag-ex-k">${raIc('spark')}더 보기</span><span class="ra-ag-ex-t">예시 ${rest.length}개 더 보기</span></button>`):'');
  const tip=`요청을 제정·개정·일괄 정비·상위법 영향 중 하나로 판단하고, 대상 ${RA_ORG.reg_word}와 조문을 찾아 초안 → 인용 영향 → 점검 → 심의 사전검토 → 절차 판단 → 문서 세트까지 이어서 수행합니다. `+(raHasAi()?'AI가 계획과 초안을 씁니다.':'AI 키가 없으면 규칙 기반으로 계획하고, 조문 문장은 결과 화면에서 직접 고칩니다.')+' (Ctrl+Enter로 실행)';
  return `<div class="ra-wide">`+
    `<section class="ra-ag-hero"><div class="ra-ag-label"><label for="raAgIn">${_e(RA_ORG.reg_word)} 작업을 한 문장으로 지시하세요</label>${raTip(tip)}</div>`+
    `<div class="ra-ag-box"><textarea id="raAgIn" class="ra-ag-in" rows="2" placeholder="예) ${_a(raAgEx1())}" oninput="raSet('agent.req',this.value)" onkeydown="if(event.key==='Enter'&&(event.ctrlKey||event.metaKey)){event.preventDefault();raAgentRun();}">${_e(G.req)}</textarea>`+
    `<button class="svc-btn yes ra-ag-go" onclick="raAgentRun()" ${G.running?'disabled':''}>${raIc('spark')}${G.running?'진행 중…':'에이전트 실행'}</button></div>`+
    `<div class="ra-ag-exs">${ex}</div>${raAiKeyNote('AI 키가 없으면 규칙 기반으로 계획하고 조문 문장은 직접 고칩니다. 키를 넣으면 AI가 계획·초안·검토의견을 씁니다.')}</section>`+
    `<div id="raAgOut" aria-live="polite">${raAgentOut()}</div>${raIntroView()}</div>`;
}
// ── 처음 쓰는 사람 안내: 시작 카드·도움말·둘러보기·용어 풀이 ──
function raIntroCards(inDialog){
  const go=js=>inDialog?`raHelpClose();${js}`:js;
  const card=(n,ic,t,d,acts)=>`<div class="ra-intro-c"><div class="ra-intro-h"><span class="ra-intro-n" aria-hidden="true">${n}</span>${raIc(ic)}<b>${t}</b></div><p>${d}</p><div class="ra-row">${acts}</div></div>`;
  return `<div class="ra-intro-g">`+
    card(1,'spark','한 문장으로 맡기기',`하고 싶은 일을 적으면 대상 ${_e(RA_ORG.reg_word)} 찾기부터 수정안·점검·문서까지 이어서 합니다. 끝나면 결과를 확인하고 고치기만 하면 됩니다.`,
      `<button class="svc-btn sm yes" onclick="${go(`raTab('agent');setTimeout(()=>raAgentEx('${_a(raAgEx1())}'),80)`)}">예시로 해 보기</button>`)+
    card(2,'health','우리 내규 상태 보기',`기관 ${_e(RA_ORG.reg_word)} 전체에서 없는 조문 인용·옛 명칭·오래된 개정을 찾아 점수로 보여 주고, 고칠 곳에서 바로 개정을 시작합니다.`,
      `<button class="svc-btn sm" onclick="${go("raTab('health')")}">건강검진 열기</button>`)+
    card(3,'amend','단계별로 직접 하기','개정은 대상 고르기 → 고치기 → 확인·검토 → 문서 받기, 제정은 기본 정보 → 참고 자료 → 조문 초안 순서로 화면이 안내합니다.',
      `<button class="svc-btn sm" onclick="${go("raTab('amend')")}">개정 열기</button><button class="svc-btn sm" onclick="${go("raTab('enact')")}">제정 열기</button>`)+
  `</div>`;
}
function raIntroView(){
  if((RA.ui||{}).introDone||raArr(RA.agent.steps).length) return '';
  // 입력 칸 아래 한 줄 — 누르면 시작 카드가 펼쳐진다
  return `<details class="ra-det ra-fold ra-intro"><summary><h2 id="raIntroT">처음 오셨나요?</h2><span class="ra-sub">시작하는 방법 세 가지와 둘러보기</span></summary><div class="ra-fold-b">`+raIntroCards(false)+
    `<div class="ra-row ra-intro-foot"><button class="svc-btn sm ghost" onclick="raTourStart()">${raIc('info')}30초 둘러보기</button>`+
    `<span class="ra-hint">AI 키가 없어도 쓸 수 있습니다. 이 안내와 용어 풀이는 오른쪽 위 “도움말”에 있습니다.</span><button class="ra-link" onclick="raIntroDone()">다시 보지 않기</button></div></div></details>`;
}
function raIntroDone(){ RA.ui=RA.ui||{}; RA.ui.introDone=true; _raSave(); raRerender('agent'); }
const RA_GLOSS=[
  ['조·항·호·목','조문의 단위입니다. “제5조(조) ①(항) 1.(호) 가.(목)” 순서로 잘게 나뉩니다.'],
  ['개정문','현행 내규를 어떻게 바꾸는지 정해진 문형으로 적은 글입니다. 예) “제15조제2항 중 ‘1주일’을 ‘10일’로 한다.”'],
  ['신구조문대비표','현행(왼쪽)과 개정안(오른쪽)을 나란히 놓고 바뀐 곳에 밑줄을 친 표입니다. 심의 자료의 중심입니다.'],
  ['부칙','시행일과 경과조치를 정하는 끝부분입니다. 비워 두면 “발령한 날부터 시행한다”로 씁니다.'],
  ['별표·별지 서식','별표는 금액표·기준표처럼 본문 밖에 둔 표, 별지 서식은 신청서 같은 양식입니다. 금액은 대개 별표에 있습니다.'],
  ['인용 영향','고친 조문을 같은 내규나 다른 내규가 “제○조에 따라”처럼 인용하는지 찾은 결과입니다. 번호나 내용이 바뀌면 함께 고칩니다.'],
  ['위임 조항','상위 법령·규정이 “…은 내규로 정한다”고 맡긴 조항입니다. 새 내규의 제1조(목적)에 근거로 씁니다.'],
  ['심의 사전검토','심의에 올리기 전에 심의기준(형식·상위법 저촉·규제 신설 등)에 맞는지 미리 보는 것입니다.'],
  ['건강검진 점수','없는 조문 인용, 옛 명칭, 조 번호 오류, 오래된 개정 등을 감점해 100점 기준으로 낸 점수와 A~E 등급입니다.'],
  ['일괄 정비','부서명·직위명 같은 명칭이 바뀌었을 때 모든 내규에서 한 번에 고치고, 내규마다 개정문을 만드는 기능입니다.'],
  ['알리오','공공기관 경영정보 공개시스템입니다. 다른 기관이 공시한 내부규정을 찾아 참고합니다.'],
];
function raHelpOpen(sec){
  let bg=document.getElementById('raHelpBg');
  if(!bg){ bg=document.createElement('div'); bg.id='raHelpBg'; bg.className='modal-bg'; bg.addEventListener('click',e=>{ if(e.target===bg) raHelpClose(); }); raPortal().appendChild(bg); }
  const menu=raNavGroups().flatMap(g=>g.parts?g.parts.map(([t,ks])=>({t:`${g.t} › ${t}`,tabs:ks})):[g]).map(g=>`<dt>${_e(g.t)}</dt>`+g.tabs.map(k=>{ const t=RA_TABS.find(x=>x[0]===k); return t?`<dd><button class="ra-link" onclick="raHelpClose();raTab('${k}')">${_e(t[1])}</button> ${_e(RA_NAV_SUB[k]||t[2])}</dd>`:''; }).join('')).join('');
  bg.innerHTML=`<div class="modal ra-help" role="dialog" aria-modal="true" aria-labelledby="raHelpT"><div class="ra-intro-top"><h2 id="raHelpT" tabindex="-1">도움말</h2><button class="ra-x" aria-label="닫기" onclick="raHelpClose()">${raIc('x')}</button></div>`+
    `<h3>어떻게 시작하나요?</h3>`+raIntroCards(true)+
    `<div class="ra-row"><button class="svc-btn sm" onclick="raTourStart()">${raIc('info')}30초 둘러보기</button><span class="ra-hint">화면의 주요 부분을 차례로 짚어 드립니다.</span></div>`+
    `<h3>메뉴 안내</h3><dl class="ra-help-menu">${menu}</dl>`+
    `<h3 id="raHelpTerms" tabindex="-1">용어 풀이</h3><dl class="ra-gloss">`+RA_GLOSS.map(([t,d])=>`<dt>${_e(t)}</dt><dd>${_e(d)}</dd>`).join('')+`</dl>`+
    `<h3>설정·보관</h3><div class="ra-row"><button class="svc-btn sm" onclick="raHelpClose();openAiModal()">${raIc('spark')}AI 설정</button><a class="svc-btn sm ghost" href="${RA_KEY_URL}" target="_blank" rel="noopener">AI 키 발급(Google)</a>`+
    `<button class="svc-btn sm ghost" onclick="raBackup()" title="제정·개정·절차 작업 내용을 파일로 저장(이 브라우저에만 저장되어 있음)">작업 백업</button><button class="svc-btn sm ghost" onclick="raRestore()">복원</button></div>`+
    (raRules()?`<p class="ra-hint">절차·심의기준의 근거: 「${_e(raRules())}」</p>`:'')+`</div>`;
  bg.classList.add('show'); document.addEventListener('keydown',raHelpKey);
  if(typeof _modalFocusIn==='function') _modalFocusIn('raHelpBg');   // Tab 이 뒤 화면으로 새지 않게, 닫으면 원래 자리로
  setTimeout(()=>{ const t=document.getElementById(sec==='terms'?'raHelpTerms':'raHelpT'); if(t){ t.focus(); if(sec==='terms') t.scrollIntoView({block:'start'}); } },30);
}
function raHelpClose(){ const bg=document.getElementById('raHelpBg'); if(bg) bg.classList.remove('show'); document.removeEventListener('keydown',raHelpKey);
  if(typeof _modalFocusOut==='function') _modalFocusOut('raHelpBg'); }
function raHelpKey(e){ if(e.key==='Escape') raHelpClose(); }
// 둘러보기: 화면의 주요 부분을 차례로 밝혀 짚는다(없는 부분은 건너뜀). ←·→·Esc
const RA_TOUR=[
  ['#raNav','왼쪽 메뉴','자주 쓰는 “작업” 넷(에이전트·건강검진·개정·제정)만 펼쳐 있습니다. 내규 목록·자문·일괄 정비 같은 나머지는 “더 보기”를 눌러 엽니다.'],
  ['#raAgIn','한 문장으로 지시','하고 싶은 일을 적고 “에이전트 실행”을 누르면 대상 찾기부터 수정안·점검·문서까지 이어서 합니다.'],
  ['.ra-ag-exs','예시','예시를 누르면 입력 칸에 채워집니다. 그대로 실행해 보세요.'],
  ['.ra-page-a .ra-ai-pill','AI 설정','AI 키가 없어도 규칙 기반으로 됩니다. 키를 넣으면 수정안·초안·검토의견을 AI가 씁니다.'],
  ['.ra-tab[data-k="health"]','건강검진','우리 내규 전체의 오류와 오래된 곳을 먼저 보고, 고칠 곳에서 바로 개정을 시작할 수 있습니다.'],
  ['.ra-tab[data-k="amend"]','개정·제정','직접 할 때는 화면 위의 단계(대상 고르기 → 고치기 → 확인·검토 → 문서 받기)를 따라가면 됩니다.'],
  ['.ra-help-btn','도움말','이 둘러보기와 메뉴 안내, 용어 풀이, AI 설정·작업 백업은 언제든 여기서 다시 볼 수 있습니다.'],
];
let _raTourI=-1;
function raTourStart(){ raHelpClose(); if(RA.tab!=='agent') raTab('agent'); _raTourI=0; setTimeout(raTourShow,120); }
function raTourShow(){
  if(_raTourI<0) return;
  let ov=document.getElementById('raTour');
  if(!ov){ ov=document.createElement('div'); ov.id='raTour'; ov.className='ra-tour'; ov.setAttribute('role','dialog'); ov.setAttribute('aria-modal','true'); ov.setAttribute('aria-labelledby','raTourT'); raPortal().appendChild(ov);
    document.addEventListener('keydown',raTourKey); window.addEventListener('resize',raTourShow); }
  while(_raTourI<RA_TOUR.length){ const el=document.querySelector(RA_TOUR[_raTourI][0]); if(el&&el.getClientRects().length) break; _raTourI++; }
  if(_raTourI>=RA_TOUR.length){ raTourEnd(); return; }
  const n=RA_TOUR.length, [sel,t0,d]=RA_TOUR[_raTourI], el=document.querySelector(sel);
  const narrow=sel==='#raNav'&&innerWidth<1024, t=narrow?'위쪽 메뉴':t0;                 // 좁은 화면에서는 메뉴가 위에 한 줄로 있다
  const dd=narrow?'메뉴 13개가 위에 한 줄로 있습니다. 왼쪽 넷(에이전트·건강검진·개정·제정)이 자주 쓰는 작업이고, 옆으로 밀면 내규 목록·자문·일괄 정비 같은 나머지가 나옵니다.':d;
  el.scrollIntoView({block:'center',inline:'nearest'});
  let r=el.getBoundingClientRect(); const pad=6;
  ov.innerHTML=`<div class="ra-tour-hole" style="left:${r.left-pad}px;top:${r.top-pad}px;width:${r.width+pad*2}px;height:${r.height+pad*2}px"></div>`+
    `<div class="ra-tour-pop" id="raTourPop"><div class="ra-tour-k">${_raTourI+1} / ${n}</div><h3 id="raTourT">${_e(t)}</h3><p>${_e(dd)}</p><div class="ra-row">`+
    (_raTourI>0?`<button class="svc-btn sm ghost" onclick="raTourGo(-1)">이전</button>`:'')+`<button class="svc-btn sm yes" onclick="raTourGo(1)">${_raTourI<n-1?'다음':'끝'}</button><button class="ra-link" onclick="raTourEnd()">그만 보기</button></div></div>`;
  const pop=document.getElementById('raTourPop'), pw=Math.min(340,innerWidth-24); pop.style.width=pw+'px'; const ph=pop.offsetHeight;
  let left=Math.min(Math.max(12,r.left),innerWidth-pw-12), top=r.bottom+12;
  if(r.height>innerHeight*0.45&&r.right+pw+28<innerWidth){ left=r.right+16; top=Math.min(Math.max(12,r.top),innerHeight-ph-12); }   // 키 큰 것(메뉴)은 오른쪽에
  else if(top+ph>innerHeight-12){
    if(r.top-ph-12>=12) top=r.top-ph-12;                                   // 위에 자리가 있으면 위에
    else {                                                                 // 위아래 모두 모자라면(휴대폰의 긴 목록) 대상을 말풍선 아래로 내린다
      window.scrollBy(0, r.top-(ph+28)); r=el.getBoundingClientRect(); top=12;
      const hole=ov.querySelector('.ra-tour-hole'); hole.style.left=(r.left-pad)+'px'; hole.style.top=(r.top-pad)+'px'; hole.style.width=(r.width+pad*2)+'px'; hole.style.height=(r.height+pad*2)+'px';
    } }
  pop.style.left=left+'px'; pop.style.top=top+'px';
  const nb=pop.querySelector('.svc-btn.yes'); if(nb) nb.focus();
}
function raTourGo(d){ _raTourI=Math.max(0,_raTourI+d); raTourShow(); }
function raTourEnd(){ _raTourI=-1; const ov=document.getElementById('raTour'); if(ov) ov.remove(); document.removeEventListener('keydown',raTourKey); window.removeEventListener('resize',raTourShow); RA.ui=RA.ui||{}; RA.ui.toured=true; _raSave(); }
function raTourKey(e){ if(e.key==='Escape') raTourEnd(); else if(e.key==='ArrowRight') raTourGo(1); else if(e.key==='ArrowLeft') raTourGo(-1); }
function raAgentEx(t){ RA.agent.req=t; _raSave(); const el=document.getElementById('raAgIn'); if(el){ el.value=t; el.focus(); } }
const RA_AG_ST={run:['진행 중','run'],ok:['완료','ok'],warn:['확인 필요','warn'],err:['중단','err'],skip:['건너뜀','skip']};
// 결론 아래 ‘현행·개정안 비교’ — 고친 조문을 현행·개정안으로 나란히(셋까지). 고치기 단계를 열지 않고도 맞게 고쳤는지 본다
const RA_AG_DIFF=3;
function raAgDiff(){
  const G=RA.agent, A=RA.amend, P=G.plan;
  if(!G.done||G.running||!P||P.mode!=='amend'||!P.reg||A.slug!==P.reg.slug||!_raArts) return '';
  const L=raEffChanges(), X=raEffAppx(); if(A.repeal||!(L.length+X.length)) return '';
  const keep=h=>h.split('<br>').filter(x=>!/\((?:생 략|현행과 같음)\)\s*$/.test(x)||/<u /.test(x)).join('<br>');
  const row=x=>{ let hd,a,b;
    if(x.id){ hd=x.id; [a,b]=raCmpCellX(raOldX(x.id),x,true); }                       // 별표·서식
    else { const o=x.type==='insert'?null:raOld(x.no); if(x.type!=='insert'&&!o) return '';
      const t=x.title||(o||{}).title; hd=raLbl(x.nno||x.no)+(t?`(${t})`:'');
      [a,b]=raCmpCell(o, x.type==='delete'||raEmptied(o,x)?{type:'delete',no:x.no}:{no:x.nno||x.no,title:x.title,body:x.body}, true); }
    const H=/^제[\d\s]+조(?:의\s*\d+)?\s*\([^()<]*\)\s*/, m=a.match(H), n=b.match(H); if(m&&n&&m[0]===n[0]&&a.length>m[0].length){ a=a.slice(m[0].length); b=b.slice(m[0].length); }   // 제목은 위에 있으니 되풀이하지 않는다
    return `<div class="ra-agd-i"><b class="ra-agd-h">${_e(hd)}</b><div class="ra-agd-c"><div><span class="ra-agd-k">현행</span><p>${keep(a)||'—'}</p></div><div><span class="ra-agd-k">개정안</span><p>${keep(b)||'—'}</p></div></div></div>`; };
  const all=[...L,...X], more=all.length-RA_AG_DIFF;
  return `<div class="ra-agd" role="group" aria-label="현행·개정안 비교"><div class="ra-agd-t">현행·개정안 비교 <span>${[L.length?`조문 ${L.length}개`:'',X.length?`별표·서식 ${X.length}개`:''].filter(Boolean).join(' · ')}</span></div>${all.slice(0,RA_AG_DIFF).map(row).join('')}`+
    (more>0?`<button class="ra-link" onclick="RA.amend.step=1;raTab('amend')">나머지 ${more}개까지 모두 보기</button>`:'')+`</div>`;
}
// 결론 줄에 올릴 ‘바뀐 내용’: 규칙으로 고쳤으면 고친 자리와 값(25,000 → 30,000), AI 수정안이면 바뀐 조·별표
function raAgChg(vr){
  if(vr&&vr.n&&raArr(vr.notes).length) return vr.notes.map(String);
  const t=x=>({insert:'신설',delete:'삭제'})[x.type]||'개정';
  return raEffChanges().map(c=>`${raLbl(c.no)}${c.title?`(${c.title})`:''} ${t(c)}`).concat(raEffAppx().map(x=>`${x.id} ${t(x)}`));
}
function raAgentOut(){
  const G=RA.agent; if(!G.steps.length) return '';
  const P=G.plan;
  const head=P?`<div class="ra-ag-plan"><span class="ra-pill ok">${raIc(P.mode==='amend'?'amend':P.mode==='enact'?'enact':P.mode==='bulk'?'bulk':P.mode==='compare'?'search':P.mode==='advise'?'advise':P.mode==='check'?'check':'upper')}${_e(RA_MODE_L[P.mode]||P.mode)}</span>`+
    (P.reg?`<span class="ra-pill">「${_e(P.reg.title)}」${raArr(P.articles).length?' '+P.articles.map(a=>raLbl(a.no)).join('·'):''}</span>`:'')+
    (P.mode==='bulk'?`<span class="ra-pill">“${_e(P.old)}” → “${_e(P.new)}”</span>`:'')+(P.mode==='upper'?`<span class="ra-pill">「${_e(P.law)}」 ${_e(raArr(P.arts).join(', '))}</span>`:'')+
    (P.mode==='enact'&&P.title?`<span class="ra-pill">「${_e(P.title)}」</span>`:'')+(P.mode==='compare'?`<span class="ra-pill">알리오 “${_e(P.keyword||'')}”</span>`:'')+`<span class="ra-pill subtle">${P.ai?'AI 계획':'규칙 기반 계획'}</span></div>`:'';
  const steps=`<ol class="ra-ag-steps">`+G.steps.map((s,i)=>`<li class="st-${RA_AG_ST[s.st][1]}"><span class="ra-ag-dot">${s.st==='run'?'<span class="spinner"></span>':s.st==='ok'?raIc('tick'):s.st==='err'?'!':s.st==='warn'?'!':'–'}</span>`+
    `<div class="ra-ag-b"><div class="ra-ag-t"><b>${i+1}. ${_e(s.t)}</b><span class="ra-ag-s">${RA_AG_ST[s.st][0]}</span></div>${s.d?`<div class="ra-ag-d">${s.d}</div>`:''}</div></li>`).join('')+`</ol>`;
  const done=G.done?`<div class="ra-ag-done"><div><b>${_e(G.done.title)}</b><div class="ra-hint">${_e(G.done.sub)}</div></div><div class="ra-row" style="margin:0">`+
    raActs(G.done.acts).map(([l,f,yes])=>`<button class="svc-btn${yes?' yes':''}" onclick="${f}">${_e(l)}</button>`).join('')+`</div></div>`:'';
  const nst=k=>G.steps.filter(x=>x.st===k).length;
  const li=(a,f)=>a.slice(0,6).map(f).join('')+(a.length>6?`<li>외 ${a.length-6}건</li>`:'');
  const chg=G.done?raArr(G.chg):[], todo=G.done?G.steps.filter(x=>x.st==='warn'&&!(G.ask&&x.t==='조문 고치기')):[];
  const brief=(chg.length?`<div class="ra-ag-brief"><h3>바뀐 내용</h3><ul>${li(chg,x=>`<li><b>${_e(x)}</b></li>`)}</ul></div>`:'')+
    (todo.length?`<div class="ra-ag-brief warn"><h3>확인할 일 ${todo.length}가지</h3><ul>${todo.map(x=>`<li><b>${_e(x.t)}</b>${x.d?`<div>${x.d}</div>`:''}</li>`).join('')}</ul></div>`:'');
  const sum=raStack([{n:nst('ok'),l:'완료',tone:'ok'},{n:nst('warn'),l:'확인 필요',tone:'warn'},{n:nst('err'),l:'중단',tone:'bad'},{n:nst('run')+nst('skip'),l:G.running?'진행 중':'건너뜀',tone:'n'}],'단계 상태');
  // 잘 끝났으면 단계 기록은 접어 둔다. 실행 중이거나 멈춘 단계가 있으면 펼쳐 보인다
  const log=!G.done||nst('err')?sum+steps:`<details class="ra-det ra-fold ra-ag-log"${G.log?' open':''}><summary onclick="RA.agent.log=!this.parentElement.open;_raSave()"><h3>작업 단계 ${G.steps.length}개</h3><span class="ra-sub">완료 ${nst('ok')}${RA_VR}확인 필요 ${nst('warn')}${RA_VR}건너뜀 ${nst('skip')}</span></summary><div class="ra-fold-b">${sum+steps}</div></details>`;
  return raSec(0,'에이전트 작업 내역',_e(G.req),head+done+(G.ask&&!G.running?raAskView():'')+brief+raAgDiff()+log,'raAgSec');      // 결론(결과·다음 할 일)을 맨 위에, 단계 기록은 그 아래
}
function raAgentDraw(){ const o=document.getElementById('raAgOut'); if(o) o.innerHTML=raAgentOut(); }
// 내규명 끝말 → 종류(제정 화면의 종류 목록과 같은 이름)
function raCatOf(title){ const t=String(title||'').trim(); for(const c of ['시행세칙','세칙','정관','규정','규칙','지침','요령','기준','예규','매뉴얼']) if(t.endsWith(c)) return c; return ''; }
function raAgProc(category){
  // 에이전트 작업마다 새 절차로 본다: 단계(level)를 이번 내규 종류로 정하고 이전 작업의 완료 표시는 지운다
  const prev=RA.proc.ans||{};
  const level=(category==='규정'||category==='정관')?'reg':['예규','매뉴얼','지침','요령','기준'].includes(category)?'ye':'rule';
  if(prev.level!==level){ RA.proc.ans={level}; RA.proc.chk={}; }
  const a=RA.proc.ans;
  const st=raProcSteps();
  if(!st.length||!raHasProc()) return `${_e(RA_ORG.reg_word)} 단계 <b>${a.level==='reg'?'규정':a.level==='ye'?'예규':'규칙·시행세칙'}</b>${a.level==='reg'?'으로':'로'} 보았습니다. 이 기관의 제·개정 절차(의결 기구·의견수렴 기간)는 등록돼 있지 않아 절차 단계는 만들지 않았습니다 — 기관 규정에서 확인하세요.`;
  return `${_e(RA_ORG.reg_word)} 단계 <b>${a.level==='reg'?'규정(이사회 의결)':a.level==='ye'?'예규':'규칙·시행세칙(내규심의)'}</b>로 보고 ${st.length}단계 절차를 구성: `+st.map(s=>_e(s.t)).join(' → ');
}
async function raAgentRun(pick){
  const G=RA.agent; const el=document.getElementById('raAgIn'); if(el) G.req=el.value.trim();
  if(!G.req||G.req.length<4){ _toast('무엇을 하고 싶은지 한 문장으로 적어 주세요.'); return; }
  if(G.running) return;
  Object.assign(G,{steps:[],plan:null,done:null,ask:null,pick:pick&&pick.t?pick:null,chg:[],log:false,running:true}); _raSave(); raRerender('agent');
  const step=t=>{ const s={t,st:'run',d:''}; G.steps.push(s); raAgentDraw(); return s; };
  const fin=(s,d,st)=>{ s.st=st||'ok'; s.d=d||''; raAgentDraw(); };
  const stop=(s,msg)=>{ fin(s,_e(msg),'err'); throw 'stop'; };
  try{
    let s=step('요청 분석·작업 계획');
    const d=await raPost('/api/regagent/plan',{request:G.req,...raAi()});
    if(!d.success) stop(s,d.error||'계획을 세우지 못했습니다.');
    const P=G.plan=d.plan;
    fin(s,raArr(P.reasoning).map(_e).join('<br>'),P.reg_missing||P.reg_alias||P.reg_vague||P.others?'warn':'ok');   // 요청한 내규명이 없어 비슷한 내규로 골랐으면 ‘확인 필요’
    const wm=raAgWorkMsg(P.mode);                                // 진행 중인 작업을 덮어쓰기 전에 묻는다
    if(wm&&!confirm(wm)) stop(step('작업 시작'),'진행 중인 작업을 지키려고 멈췄습니다. 해당 탭에서 작업을 마치거나 백업한 뒤 다시 실행하세요.');
    if(P.mode==='amend') await raAgAmend(P,step,fin,stop);
    else if(P.mode==='enact') await raAgEnact(P,step,fin,stop);
    else if(P.mode==='bulk') await raAgBulk(P,step,fin,stop);
    else if(P.mode==='compare') await raAgCompare(P,step,fin,stop);
    else if(P.mode==='advise') await raAgAdvise(P,step,fin,stop);
    else if(P.mode==='check') await raAgLint(P,step,fin,stop);
    else await raAgUpper(P,step,fin,stop);
    if(P.mode==='amend'||P.mode==='enact'||P.mode==='bulk') G.sig={...(G.sig||{}),[P.mode]:raWorkSig(P.mode)};   // 에이전트가 만든 상태를 기억
  }catch(e){ if(e!=='stop'){ console.error(e); const last=G.steps[G.steps.length-1]; if(last&&last.st==='run') fin(last,'처리 중 오류가 났습니다.','err'); } }
  if(!G.done){                                                   // 멈췄어도 다음에 할 일은 남긴다
    const bad=G.steps.filter(x=>x.st==='err').pop(), m=G.plan&&G.plan.mode;
    const go={amend:['개정 화면에서 이어 하기',"raTab('amend')"],enact:['제정 화면에서 이어 하기',"raTab('enact')"],bulk:['일괄 정비 화면 열기',"raTab('bulk')"],
      upper:['상위법 영향 화면 열기',"raTab('upper')"],advise:['자문 화면 열기',"raTab('advise')"],check:['점검 화면 열기',"raTab('check')"],compare:[`우리 ${RA_ORG.reg_word}에서 비슷한 규정 찾기`,`RA.regs.q='${_a(String((G.plan||{}).keyword||'').slice(0,20))}';raTab('regs')`]}[m];
    G.done={title:'끝까지 하지 못했습니다',sub:bad?String(bad.d||'').replace(/<[^>]+>/g,' ').replace(/\s+/g,' ').trim().slice(0,160):'',acts:[['다시 시도','raAgentRun()',1]].concat(go?[go]:[])};
  }
  G.running=false; _raSave(); raRerender('agent');
  setTimeout(()=>{ const x=document.getElementById('raAgSec'); if(x) x.scrollIntoView({behavior:'smooth',block:'start'}); },60);
}
// 자문: 근거 조문을 찾아 회신하고 자문 탭에 결과를 둔다
async function raAgAdvise(P, step, fin, stop){
  let s=step('근거 조문 찾기·회신 작성');
  const d=await raPost('/api/regagent/advise',{question:P.question||P.request, synonyms:(RA.terms||{}).syn||{}, ...raAi()});
  if(!d.success) stop(s,d.error||'자문 실패');
  const V=RA.advise; Object.assign(V,{q:d.question, scope:'', res:d, thread:[{q:d.question,a:String(d.answer||'').slice(0,500)}]});
  V.hist=[{q:d.question, scope:'', c:d.conclusion, res:d}, ...V.hist.filter(h=>!(h.q===d.question&&!h.scope))].slice(0,6);
  const src=raArr(d.sources);
  fin(s,`<b>[${_e(d.conclusion)}]</b> ${_e(String(d.answer||'').replace(/\s*\[\d+\]/g,'').slice(0,220))}`+(src.length?`<br>근거: ${src.slice(0,4).map(x=>_e(raAdvLbl(x))).join(', ')}${src.length>4?` 외 ${src.length-4}건`:''}`:''), src.length?'ok':'warn');
  RA.agent.done={title:'자문 회신이 준비됐습니다', sub:`${d.ai?'AI 회신':'규칙 기반 안내'}, 근거 조문 ${src.length}건`, acts:[['회신 열기',"raTab('advise')",1]]};
}
// 점검: 등록된 내규 하나를 규칙으로 점검하고 결과를 ‘내규 하나 점검’ 화면에 둔다(고치지 않는다)
async function raAgLint(P, step, fin, stop){
  const s=step(`「${P.title}」 조문 점검`);
  const d=await raPost('/api/regagent/lint',{reg:P.title});
  if(!d.success) stop(s,d.error||'점검 실패');
  RA.check.reg=d.reg||P.title; RA.check.one=d;
  const iss=raArr(d.issues), n=l=>iss.filter(i=>i.level===l).length, e=n('error'), w=n('warn'), top=iss.filter(i=>i.level!=='info').slice(0,3);
  fin(s,`오류 ${e} 주의 ${w} 표기 제안 ${n('info')}`+(top.length?'<br>'+top.map(i=>{ const lb=i.no?raLbl(raNormNo(i.no)):'', m=String(i.msg||''); return _e((lb&&!m.includes(lb)?lb+': ':'')+m.slice(0,120)); }).join('<br>'):''),e?'warn':'ok');
  RA.agent.done={title:e+w?`「${d.reg}」에서 살펴볼 곳 ${e+w}건을 찾았습니다`:`「${d.reg}」에 오류나 주의할 곳이 없습니다`, sub:'조문 형식·인용·부칙을 규칙으로 점검했습니다. 내용이 타당한지는 담당자가 판단하세요.',
    acts:[['점검 결과 열기',"raTab('check')",1]].concat(e+w?[['지적된 조문 고치기',`raCheckToAmend('${_a(d.slug||'')}','${_a(d.reg||'')}')`]]:[])};
}
async function raAgCheck(mode, step, fin){
  let s=step('조문 점검');
  let body;
  if(mode==='enact'){ const D=RA.enact.draft; body={text:D.text,addenda:raDocCtx('enact').addenda,title:RA.enact.title}; }   // 문서에 실리는 부칙(시행일 칸 반영)으로 점검
  else { const t=raAmendFullText(); body={text:t.text,addenda:raDocCtx('amend').addenda,title:RA.amend.title,base_slug:RA.amend.slug}; }
  const li=await raPost('/api/regagent/lint',body);
  if(li.success){
    let iss=li.issues; if(mode==='amend'){ const nos=new Set(RA.amend.changes.map(c=>c.no)); iss=iss.filter(i=>!i.no||nos.has(i.no)); }
    RA[mode].lint=li.issues;
    const c=l=>iss.filter(i=>i.level===l).length;
    fin(s,`오류 ${c('error')}${RA_VR}주의 ${c('warn')}${RA_VR}표기 제안 ${c('info')}`+(iss.length?'<br>'+iss.slice(0,3).map(i=>_e(i.msg)).join('<br>'):''), c('error')||c('warn')?'warn':'ok');
  } else fin(s,_e(li.error||'점검 실패'),'warn');
  s=step('심의 사전검토');
  const rv=await raPost('/api/regagent/review',{...raReviewPayload(mode),ans:RA.proc.ans||{},ai:raHasAi(),...raAi()});
  if(rv.success){ RA[mode].review=rv; const n=k=>rv.rows.filter(r=>r.status===k).length;
    fin(s,`적합 ${n('ok')}${RA_VR}확인 필요 ${n('check')}${RA_VR}보완 필요 ${n('warn')}`+(n('check')+n('warn')?'<br>살펴볼 기준: '+rv.rows.filter(r=>r.status!=='ok').map(r=>_e(r.t)).join(', '):'')+(rv.overall?'<br>'+_e(rv.overall):''), n('warn')||n('check')?'warn':'ok'); }
  else fin(s,_e(rv.error||'검토 실패'),'warn');
}
async function raAgAmend(P, step, fin, stop){
  raGenBump('amend');
  if(!P.reg||!P.reg.slug) stop(step('대상 내규 찾기'),P.reg_missing?`요청한 「${P.reg_missing}」${raJosa(P.reg_missing,['은','는'])} 등록된 ${RA_ORG.reg_word}에 없습니다. 내규명을 확인해 다시 시도하세요.`:'개정할 내규를 찾지 못했습니다. 요청에 내규명을 넣어 다시 시도하세요(예: “여비규정 제15조…”).');
  let s=step(`「${P.reg.title}」 조문 불러오기`);
  const d=await raGet('/api/regagent/articles?slug='+encodeURIComponent(P.reg.slug));
  if(!d.success) stop(s,d.error||'불러오기 실패');
  _raArts=d;
  const A=raAmendFresh({src:'reg',pasted:false,slug:d.slug,title:d.title,intent:P.intent||RA.agent.req});      // 앞 작업의 시행일·부칙 설정·왕복 검증이 남지 않게 통째로 새로
  if(P.repeal){                                                  // “여비규정 폐지” — 조문을 고치지 않고 폐지안을 만든다
    fin(s,`${d.articles.length}개 조, 별표·서식 ${raArr(d.appendix).length}개. 이 ${_e(RA_ORG.reg_word)} 전체를 폐지하는 안을 만듭니다.`);
    A.repeal=true; A.step=2; s=step(`이 ${RA_ORG.reg_word}를 인용하는 다른 ${RA_ORG.reg_word} 찾기`); const R=await raRepealFind();
    fin(s,R.length?`${R.length}개 ${_e(RA_ORG.reg_word)}가 인용합니다. 폐지하면 인용할 곳이 없어지니 함께 고치세요.<br>${R.slice(0,8).map(x=>_e(raRepealRefLine(x))).join('<br>')}${R.length>8?'<br>외 '+(R.length-8)+'개':''}`:'조 번호를 들어 인용하는 곳이 없습니다.',R.length?'warn':'ok');
    A.purpose=`「${raPlainTitle(A.title)}」${raEul(raPlainTitle(A.title))} 폐지하려는 것임.`; await raResearch('amend'); _raSave();
    RA.agent.done={title:`「${A.title}」 폐지안을 만들었습니다`,sub:`폐지안·폐지 이유서·심의안건서를 볼 수 있습니다. 폐지하는 까닭은 지어내지 않았으니 이유 칸에 적으세요.`+(R.length?` 함께 고칠 ${RA_ORG.reg_word}가 ${R.length}개 있습니다.`:''),
      acts:[['문서 보기',"raGoDoc('amend','law')",1],['폐지 이유 쓰기',"RA.amend.step=1;raTab('amend')"]]}; return; }
  const tg=raArr(P.articles).map(a=>raOld(a.no)).filter(Boolean);
  tg.forEach(a=>A.sel[a.no]=true);
  fin(s,`${d.articles.length}개 조 중 ${tg.length?tg.map(a=>`${raLbl(a.no)}(${_e(a.title)})`).join(', '):'대상 조문 없음 — AI가 목차를 보고 고릅니다'}`+(raArr(P.missing).length?`<br>요청한 ${P.missing.map(raLbl).join(', ')}는 이 ${_e(RA_ORG.reg_word)}에 없어 내용이 가까운 조문을 골랐습니다.`:'')
    +(P.reg_missing?`<br>요청한 「${_e(P.reg_missing)}」${raJosa(P.reg_missing,['은','는'])} 등록된 ${_e(RA_ORG.reg_word)}에 없어 내용이 가까운 이 ${_e(RA_ORG.reg_word)}${raJosa(RA_ORG.reg_word,['을','를'])} 골랐습니다 — 대상이 맞는지 확인하세요.`:''), raArr(P.missing).length||P.reg_missing?'warn':'ok');
  A.alioRefs=await raAgAlioStep('amend', raAlioGuess('amend'), [A.intent,...tg.map(a=>a.title)].join(' '), step, fin,   // 조를 짚은 요청·AI 없는 규칙 개정은 다른 기관 자료를 쓰지 않으니 기다리지 않는다
    P.explicit?`${tg.map(a=>raLbl(a.no)).join('·')}${raJosa(raLbl(tg[tg.length-1]?tg[tg.length-1].no:'1'),['을','를'])} 짚은 요청이라 다른 기관 조사는 건너뛰고 바로 고칩니다.`:!raHasAi()?'AI 키 없이 규칙으로 고치는 요청이라 다른 기관 조사는 건너뜁니다(AI 수정안을 쓸 때만 참고합니다).':'');
  s=step('자료 조사·정리'); { const R=await raResearch('amend'); fin(s, raResearchLine(R)+'<br>검토 보고서의 “자료조사 결과”에 정리합니다.'); }
  s=step('수정안 작성');
  let ok=false;
  if(raHasAi()){
    const r=await raDraftBatched({mode:'amend',slug:A.slug,reg:A.title,intent:A.intent,delegations:[],refs:Object.values(A.alioRefs||{}),...raAi()}, tg.map(a=>({no:a.no,title:a.title,body:a.body})),
      (k,n)=>{ s.d=`조문 ${tg.length}개를 ${n}묶음으로 나눠 작성 중 — ${k}/${n} 완료`; raAgentDraw(); });
    if(r.success){ const x=r.draft; A.changes=x.changes.map(c=>({type:c.type,no:c.no,title:c.title,body:c.body,why:c.why,ai:c.body,aiTitle:c.title})); raSub_('amend').aiOk=false;
      A.purpose=(x.reason||{}).purpose||''; A.main=(x.reason||{}).main||[]; A.addenda=(x.addenda||[]).join('\n'); A.notes=x.notes||[]; A.model=x.model||''; ok=true;
      fin(s,`${A.changes.length}개 조문 수정안: `+A.changes.map(c=>`${raLbl(c.no)} ${({modify:'개정',insert:'신설',delete:'삭제'})[c.type]}`).join(', ')+(A.purpose?'<br>'+_e(A.purpose):'')+(r.notice?'<br>'+_e(r.notice):''), r.notice?'warn':'ok');
      raArr(r.partial).length&&tg.filter(a=>r.partial.includes(raLbl(a.no))).forEach(a=>{ if(!A.changes.some(c=>c.no===a.no)) A.changes.push({type:'modify',no:a.no,title:a.title,body:a.body,why:'AI가 답하지 않은 조문 — 직접 고치세요'}); }); }
    else fin(s,_e(r.error||'AI 오류')+' — 대상 조문을 수정안 칸에 담았습니다.','warn');
  }
  if(!ok){
    A.changes=tg.map(a=>({type:'modify',no:a.no,title:a.title,body:a.body,why:'에이전트가 고른 대상 조문 — 내용을 고쳐 쓰세요'}));
    A.purpose=tg.length?`「${A.title}」 ${tg.map(a=>`${raLbl(a.no)}(${a.title})`).join('·')}의 내용을 정비하려는 것임.`:''; A.main=[];   // 주요 내용은 실제 수정안에서 만든다
    if(!raHasAi()) fin(s,'AI 키가 없어 AI 수정안은 건너뜁니다. 지시문의 수치·낱말·조 삭제는 다음 단계에서 규칙으로 고치고, 나머지는 결과 화면에서 고쳐 쓰면 대비표·문서가 바로 바뀝니다.','skip');
  }
  // 대상 조문이 “별표에서 정한다”고 넘긴 금액·일수(여비규정 제15조 → 별표 2·4)는 별표에 있으므로 관련 별표를 함께 담는다
  const relX=raAppxForArts(tg.map(a=>a.no));
  if(relX.length){ s=step('관련 별표·서식'); fin(s,`${relX.map(_e).join(', ')} — 고친 조문의 머리 줄에 적힌 관련 별표를 수정안 칸에 담았습니다. 금액·일수가 표에 있으면 여기서 고치세요.`); }
  let vr=null;
  if(!ok||RA.agent.pick){ vr=raAskPut(A, RA.agent.pick)||raRuleApply(A, A.intent||RA.agent.req);                // “일비를 3만원으로”(표의 열을 맞춰)·“A를 B로 바꿔”·“제N조 삭제”를 바로 반영
    if(vr&&vr.n){ s=step(vr.rep?'낱말 바꾸기':vr.q?'수치 반영':vr.ins?'조문 신설 칸':vr.del?'항·호 삭제':vr.xdel?'별표 삭제':A.changes.some(c=>c.type==='delete')?'조문 삭제':'지시 반영'); fin(s,_e(raArr(vr.notes).join(' / '))+'<br>결과 화면에서 맞는지 확인하세요.'); } }
  if(vr&&vr.ins){                                                   // 신설 칸은 내용을 사람이 써야 점검·문서가 의미 있다
    A.changes=A.changes.filter(c=>c.type!=='modify'||raChanged(c)); A.step=1; _raSave();
    RA.agent.done={title:`${vr.insLb||raLbl(vr.ins)}${vr.title?`(${vr.title})`:''} 신설 칸을 만들었습니다`,sub:raTargetNote(P,A.title)+'조문 내용은 지어내지 않고 비워 두었습니다. 고치기 단계에서 내용을 쓰면 대비표·개정문·문서가 바로 만들어집니다.',
      acts:[['내용 쓰러 가기',"RA.amend.step=1;raTab('amend')",1]]}; return; }
  if(!raEffChanges().length&&!raEffAppx().length){                // 아직 고친 곳이 없으면 점검·문서는 의미가 없다
    s=step('조문 고치기');
    if(vr&&vr.missing&&vr.scoped){ fin(s,_e(A.valNote),'warn'); A.step=1;
      RA.agent.done={title:`적은 조에 “${vr.rep.a}”${raJosa(vr.rep.a,['이','가'])} 없습니다`,sub:'조 번호를 확인하거나, 내규 전체에서 바꾸려면 조 번호 없이 다시 요청하세요.',acts:[['고치기 단계 열기',"RA.amend.step=1;raTab('amend')",1]]}; return; }
    if(vr&&vr.missing){                                             // 이 내규엔 그 말이 없다 — 다른 내규에 걸친 명칭일 수 있다
      fin(s,`「${_e(A.title)}」에는 “${_e(vr.rep.a)}”${raJosa(vr.rep.a,['이','가'])} 따로 쓰인 곳이 없습니다. 여러 ${_e(RA_ORG.reg_word)}에 걸친 명칭이면 모든 ${_e(RA_ORG.reg_word)}에서 찾아 한 번에 정비할 수 있습니다.`,'warn');
      _raBulkGo=vr.rep;
      RA.agent.done={title:`「${A.title}」에 “${vr.rep.a}”${raJosa(vr.rep.a,['이','가'])} 없습니다`,sub:`모든 ${RA_ORG.reg_word}에서 찾아 바꾸려면 일괄 정비를 쓰세요.`,
        acts:[[`모든 ${RA_ORG.reg_word}에서 찾기(일괄 정비)`,"raAgentGoBulk()",1],['개정 화면 열기',"RA.amend.step=1;raTab('amend')"]]};
      return; }
    const inX0=vr&&vr.q&&!vr.ambiguous&&!vr.q.unsure&&vr.q.old==null?raAppxHas(vr.q.key):[];
    fin(s,'대상 조문'+(relX.length||inX0.length?'과 관련 별표를':'을')+' 수정안 칸에 담았습니다. '+(inX0.length?`“${_e(vr.q.key)}”${raJosa(vr.q.key,['은','는'])} ${_e(inX0.map(x=>x.id).join(', '))}에 있지만 어느 칸인지 분명하지 않아 바꾸지 않았습니다. 표에서 바꿀 칸을 고치세요. `:vr&&vr.delMiss?_e(vr.delMiss)+' ':vr&&vr.ambiguous?`${vr.q.old!=null?`현행 “${_e(vr.q.oldStr)}”${raJosa(vr.q.oldStr,['이','가'])} 여러 곳에 있어`:`“${_e(vr.q.key)}” 값이 여러 곳에 서로 다르게 있어`}(${vr.ambiguous.slice(0,4).map(x=>_e(x.replace(/ → .*$/,''))).join(' / ')}) 어느 것인지 추측하지 않고 그대로 두었습니다. ${vr.q.many?'지역이나 대상을 함께 적어':'조 번호를 넣어'} 다시 요청하거나 직접 고치세요. `:vr&&vr.q?`${vr.q.old!=null?`현행 “${_e(vr.q.oldStr)}”${vr.q.keyless?'':`(${_e(vr.q.key)})`}이 들어 있는 곳`:`“${_e(vr.q.key)}” 값이 들어 있는 곳`}을 찾지 못해 바꾸지 않았습니다${vr.q.unsure?` — ${_e(vr.q.unsureAt.slice(0,3).join(', '))}이 있지만 “${_e(vr.q.unsure[0])}”에 관한 값인지 분명하지 않습니다`:vr.q.old==null&&raNear(vr.q.key).length?` — 이 ${_e(RA_ORG.reg_word)}에 있는 비슷한 말: ${raNear(vr.q.key).map(w=>'“'+_e(w)+'”').join(', ')}`:'(조 번호·용어를 확인하세요)'}. `:'')+'문장을 고친 뒤 확인·검토 단계로 넘어가세요.','warn');
    A.step=1;
    // 수치 지시를 못 바꾼 이유를 결론 줄에 올린다 — 단계 안내까지 내려 읽지 않아도 다음 행동을 알 수 있게(비슷한 말로 바로 다시 요청)
    const vq=vr&&vr.q, near=vq&&!vr.ambiguous&&!vr.q.unsure&&vr.q.old==null?raNear(vr.q.key).filter(w=>/^[가-힣]+$/.test(w)&&!/(?:하여야?|해야|한다|한|할|하고|하는|된다|된|되는|될|시|까지|중|이|은)$/.test(w)).slice(0,2):[];
    _raRetryKey=vq?vr.q.key:null;
    const inX=vq&&!vr.ambiguous&&!vr.q.unsure&&vr.q.old==null?raAppxHas(vr.q.key):[];
    if(inX.length){                                                 // 표에 있는 값 — 별표를 고치기 단계에 담아 바로 고치게 한다
      A.appx=raArr(A.appx); A.selx=A.selx||{};
      inX.forEach(x=>{ if(A.appx.some(c=>c.id===x.id)) return; const o=raArr(_raArts.appendix).find(y=>y.id===x.id); A.selx[x.id]=true; A.appx.push({type:'modify',id:o.id,head:o.head,body:o.body,why:`“${vr.q.key}” 값이 이 표에 있습니다 — 바꿀 칸을 고치세요`}); });
      const nm=x=>x.id+(x.name?`(${x.name})`:'');
      RA.agent.done={title:`“${vr.q.key}”${raJosa(vr.q.key,['은','는'])} ${nm(inX[0])}에 있습니다`,
        sub:`직급·지역마다 값이 달라 어느 칸인지 추측하지 않았습니다. 고치기 단계에 별표를 담아 두었으니 표에서 해당 칸을 고치세요.${inX.length>1?` 함께 볼 곳: ${inX.slice(1).map(nm).join(', ')}`:''}`,
        acts:[['별표 고치러 가기',"RA.amend.step=1;raTab('amend')",1]]};
      _raSave(); return; }
    if(!ok&&!(vr&&vr.xpick)) RA.agent.ask=await raAskLoad(P);         // 무엇을 어떻게 고칠지 되묻는다
    RA.agent.done=vq&&vr.ambiguous?{title:vr.q.old!=null?`현행 ${vr.q.oldStr}${raJosa(vr.q.oldStr,['이','가'])} 여러 곳에 있어 그대로 두었습니다`:`“${vr.q.key}” 값이 여러 곳에 서로 달라 그대로 두었습니다`,sub:`${vr.ambiguous.slice(0,4).map(x=>x.replace(/ → .*$/,'')).join(' / ')}${vr.ambiguous.length>4?' 외':''} — 어느 값인지 추측하지 않았습니다. 고치기 단계에서 해당 값을 직접 고치세요.`,
        acts:[['고치기 단계 열기',"RA.amend.step=1;raTab('amend')",1]]}
      :vq?{title:vr.q.old!=null&&/현행 \S+(?:은|는) (?:제|별)/.test(A.valNote||'')?`어느 ${vr.q.oldStr}인지 정하지 못해 그대로 두었습니다`:vr.q.old!=null?`「${A.title}」에서 현행 ${vr.q.oldStr}${raJosa(vr.q.oldStr,['을','를'])} 찾지 못했습니다`:vr.q.unsure?`“${vr.q.unsure[0]}”에 관한 ${vr.q.key} 값을 찾지 못해 그대로 두었습니다`:`「${A.title}」에서 “${vr.q.key}” 값을 찾지 못했습니다`,sub:vr.q.old!=null&&A.valNote?A.valNote.replace(/^이 내규에 현행 \S+ 없어 바꾸지 않았습니다\.\s*/,''):vr.q.unsure?`${vr.q.unsureAt.slice(0,3).join(', ')} 값은 다른 경우의 ${vr.q.key}일 수 있습니다. 맞으면 조 번호를 넣어 다시 요청하세요.`:near.length?`이 ${RA_ORG.reg_word}에는 ${near.map(w=>'“'+w+'”').join(', ')}${raJosa(near[near.length-1],['이','가'])} 있습니다. 그 말로 다시 요청하거나 고치기 단계에서 직접 고치세요.`:'조 번호·용어를 확인해 다시 요청하거나 고치기 단계에서 직접 고치세요.',
        acts:near.map((w,i)=>[`“${w}”${raJosa(w,['으로','로'])} 다시 요청`,`raAgentRetryKey('${w}')`,i?0:1]).concat([['고치기 단계 열기',"RA.amend.step=1;raTab('amend')",near.length?0:1]])}
      :vr&&vr.delMiss?{title:/^부칙의 시행일을/.test(vr.delMiss)?`「${A.title}」 시행일을 정하고 대상 조문을 준비했습니다`:vr.xpick?`${vr.xpick}${raJosa(vr.xpick,['을','를'])} 고치기 단계에 담았습니다`:vr.same?'이미 그 값이라 바꾸지 않았습니다':'지시대로 고치지 못했습니다',sub:raTargetNote(P,A.title)+vr.delMiss,   // 못 고친 까닭을 결론 줄에
        acts:[['고치기 단계 열기',"RA.amend.step=1;raTab('amend')",1]]}
      :!ok&&RA.agent.ask?{title:'무엇을 어떻게 고칠지 골라 주세요',sub:raTargetNote(P,A.title)+'바꿀 값이나 지울 곳이 지시에 적혀 있지 않아 추측하지 않았습니다. 아래에서 고르면 바로 개정안을 만듭니다.',acts:[]}
      :{title:`「${A.title}」 개정 대상 조문을 준비했습니다`,sub:raTargetNote(P,A.title)+(ok?'':'값·낱말 바꾸기나 조·항의 신설·삭제가 아닌 지시라 문장은 고치지 않고 관련 조문만 담았습니다. ')+'결과 화면의 “고치기” 단계에서 조문 문장을 고치면 대비표·개정문·문서가 바로 만들어집니다.',
        acts:[['고치기 단계 열기',"RA.amend.step=1;raTab('amend')",1]]};
    return;
  }
  s=step('인용 영향 분석');
  const nos=A.changes.filter(c=>c.type!=='insert').map(c=>c.no);
  const im=await raPost('/api/regagent/impact',{slug:A.slug,nos,moves:{}});
  if(im.success){ A.impact=im; const m=im.summary;
    fin(s,`같은 ${_e(RA_ORG.reg_word)} 안 인용 ${m.inner}건${RA_VR}다른 ${_e(RA_ORG.reg_word)}의 조문 인용 ${m.outer}건${RA_VR}${_e(RA_ORG.reg_word)}명 인용 ${m.mention_regs}개`+
      (im.inner.length?'<br>'+[...new Set(im.inner.map(h=>`${raLbl(h.no)}에서 ${h.text} 인용`))].slice(0,3).map(_e).join(', '):''), (m.inner||m.outer)?'warn':'ok'); }
  else fin(s,_e(im.error||'분석 실패'),'warn');
  await raAgCheck('amend',step,fin);
  s=step('개정문 검증'); { const rt=raRtRun(); fin(s, rt&&rt.ok?`개정문을 현행에 되돌려 적용한 결과가 수정안과 일치합니다(조 ${rt.n}개${rt.nx?`·별표 ${rt.nx}개`:''})`:`개정문 적용 결과가 수정안과 ${rt?rt.diffs.length:'?'}곳 다릅니다 — 확인 단계의 “개정문 검증”을 보세요`, rt&&rt.ok?'ok':'warn'); }
  s=step('절차 판단'); fin(s,raAgProc(P.reg.category));
  s=step('검토 보고서 초안'); fin(s,'추진 배경·목적'+RA_VR+'현황 및 문제점'+RA_VR+'자료조사 결과'+RA_VR+'주요 내용(신구 대비)'+RA_VR+'검토 의견'+RA_VR+'향후 추진 일정');
  s=step('문서 세트 준비'); fin(s,'검토 보고서'+RA_VR+'개정문'+RA_VR+'개정 이유서'+RA_VR+'신구조문대비표'+RA_VR+'대국민 사전예고문'+RA_VR+'직원 의견수렴 공고'+RA_VR+'사전검토 의견서');
  A.docTab='report'; RA.agent.chg=raAgChg(vr);
  RA.agent.done={title:`「${A.title}」 자료조사·개정안·검토 보고서가 준비됐습니다`+(P.reg_missing||P.reg_alias||P.reg_vague?' — 대상 확인 필요':vr&&vr.warn?' — 바뀐 범위 확인 필요':vr&&raArr(vr.miss).length?' — 일부는 반영하지 못했습니다':''),sub:raTargetNote(P,A.title)+(vr&&vr.warn||'')+(vr&&raArr(vr.miss).length?`${vr.miss.map(x=>`“${x}”`).join(', ')} 부분은 반영하지 못했으니 따로 요청하거나 직접 고치세요. `:'')+(vr&&vr.n?`${vr.rep?(vr.scoped?'적은 조에서 지시한 낱말을 바꾸고':'지시한 낱말을 내규 안 모든 곳에서 바꾸고'):vr.q?'지시한 수치를 반영하고':vr.del?`지시대로 ${vr.del} 삭제하고`:vr.xdel?'지시대로 별표를 삭제하고':A.changes.some(c=>c.type==='delete')?'지시대로 조를 삭제하고':'지시한 내용을 반영하고'} 점검까지 마쳤습니다. 결과 화면에서 바뀐 곳(색 표시)을 확인하고 한글(hwpx)로 저장하세요.`:'결과 화면에서 문장을 다듬고 한글(hwpx)로 저장하세요.'),
    acts:[['개정 결과 열기',"RA.amend.step=1;raTab('amend')",1],['검토 보고서 열기',"raTab('amend');setTimeout(()=>raGoDoc('amend','report'),80)"]]};
}
async function raAgEnact(P, step, fin, stop){
  const E=RA.enact; raGenBump('enact');
  Object.assign(E,{step:2,title:P.title||'',purpose:P.purpose||'',background:P.background||'',contents:P.contents||'',effective:'',alioPre:null,dels:[],sim:null,refs:{},draft:null,lint:null,review:null,nota:null,ab:null,picks:null});
  E.category=raCatOf(E.title)||E.category||'규칙';
  let s=step('유사 규정 조사');
  const sm=await raPost('/api/regagent/similar',{topic:true,title:E.title,query:[E.title,E.purpose,E.contents].join(' ').slice(0,600),limit:6});
  if(sm.success&&sm.regs.length){ E.sim={regs:sm.regs,semantic:sm.semantic,tokens:sm.tokens};
    sm.regs.slice(0,2).forEach(g=>g.articles.slice(0,2).forEach(a=>{ E.refs[g.slug+'|'+a.no]={reg:g.title,no:a.no,title:a.title,body:a.body}; }));
    fin(s,'참고 조문: '+Object.values(E.refs).map(r=>`「${_e(r.reg)}」 ${raLbl(r.no)}(${_e(r.title)})`).join(', ')); }
  else fin(s,'비슷한 조문을 찾지 못했습니다.','skip');
  Object.assign(E.refs, await raAgAlioStep('enact', raAlioGuess('enact')||E.title, [E.purpose,E.contents].join(' '), step, fin));
  s=step('자료 조사·정리'); { const R=await raResearch('enact'); fin(s, raResearchLine(R)+'<br>검토 보고서의 “자료조사 결과”에 정리합니다.'); }
  s=step(raHasAi()?'조문 체계·초안 작성':'표준 조문 골격 작성');
  const d=await raPost('/api/regagent/draft',{mode:'enact',title:E.title,category:E.category,purpose:E.purpose,contents:E.contents,delegations:[],refs:Object.values(E.refs),outline:raEnactOutline(),...raAi()});
  if(!d.success) stop(s,d.error||'초안 작성 실패');
  const r=d.draft; if(r.title&&!E.title) E.title=r.title;
  E.draft={text:raDraftText(r.articles),addenda:(r.addenda||[]).join('\n'),purpose:(r.reason||{}).purpose||'',main:((r.reason||{}).main||[]).join('\n'),notes:r.notes||[],model:r.model||'',template:!!r.template,notice:d.notice||'',ai:r.model&&!r.template?raDraftText(r.articles):'',orig:raDraftText(r.articles),sources:raArr(r.sources)};
  raSub_('enact').aiOk=false;
  fin(s,`「${_e(E.title||'새 내규')}」 ${r.articles.length}개 조: `+r.articles.slice(0,8).map(a=>_e(a.title)).join(''+RA_VR+'')+(r.template?'<br>AI 키가 없어 표준 골격으로 작성했습니다.':''), r.template?'warn':'ok');
  await raAgCheck('enact',step,fin);
  s=step('절차 판단'); fin(s,raAgProc(E.category==='규정'?'규정':E.category));
  s=step('검토 보고서 초안'); fin(s,'추진 배경·목적'+RA_VR+'현황 및 문제점'+RA_VR+'자료조사 결과'+RA_VR+'주요 내용'+RA_VR+'검토 의견'+RA_VR+'향후 추진 일정');
  s=step('문서 세트 준비'); fin(s,'검토 보고서'+RA_VR+'내규안'+RA_VR+'제정 이유서'+RA_VR+'신구조문대비표'+RA_VR+'대국민 사전예고문'+RA_VR+'직원 의견수렴 공고'+RA_VR+'사전검토 의견서');
  E.docTab='report';
  RA.agent.done={title:`「${E.title||'새 내규'}」 자료조사·제정안·검토 보고서가 준비됐습니다`,sub:'검토 보고서를 확인하고, 조문을 다듬은 뒤 한글(hwpx)로 저장하세요.',
    acts:[['제정 결과 열기',"RA.enact.step=2;raTab('enact')",1],['검토 보고서 열기',"raTab('enact');setTimeout(()=>raGoDoc('enact','report'),80)"]]};
}
// 개정 요청의 낱말이 그 내규에 없을 때 — 같은 요청을 모든 내규 일괄 정비로 이어서 실행
let _raBulkGo=null;
// 수치 지시에서 못 찾은 낱말을 그 내규에 있는 비슷한 말로 바꿔 다시 실행(“연차휴가” → “연차유급휴가”)
let _raRetryKey=null;
function raAgentRetryKey(w){ const k=_raRetryKey; if(!k||!w||RA.agent.running) return; _raRetryKey=null;
  RA.agent.req=String(RA.agent.req||'').split(k).join(w); const el=document.getElementById('raAgIn'); if(el) el.value=RA.agent.req; raAgentRun(); }
function raAgentGoBulk(){ const r=_raBulkGo; if(!r) return; _raBulkGo=null;
  RA.agent.req=`모든 ${RA_ORG.reg_word}에서 “${r.a}”${raJosa(r.a,['을','를'])} “${r.b}”${raJosa(r.b,['으로','로'])} 바꿔줘`; const el=document.getElementById('raAgIn'); if(el) el.value=RA.agent.req; raAgentRun(); }
// ── 모호한 지시 되묻기 ── “당직수당 폐지”·“신청 절차 간소화”처럼 고칠 자리나 값이 빠진 지시에, 후보 조문과 고칠 방법을 고르게 한다.
// 고른 것은 분명한 지시문(“「여비규정」 제15조제3항 삭제”)으로 바꿔 에이전트를 다시 돌린다 — 값과 문장은 지어내지 않는다.
const RA_ASK_K=[['val','값 바꾸기'],['del','지우기'],['rep','낱말 바꾸기'],['own','직접 쓰기']];
async function raAskLoad(P){
  try{
    const q=String(RA.agent.req||''), d=await raPost('/api/regagent/ask',{request:q, slug:(P.reg||{}).slug||'', nos:raArr(P.articles).map(a=>a.no)});
    const c=raArr(d&&d.cands); if(!d||!d.success||!c.length) return null;
    const S={q,c,i:0,v:-1,neu:'',del:[],a:'',b:'',k:''};
    { const m=[...q.matchAll(new RegExp(`(\\d+\\s*분의\\s*\\d+|${RA_VQ_AMT})\\s*(?:으로|로)(?![가-힣])`,'g'))]; if(m.length) S.neu=m[m.length-1][1].trim(); }   // “한도를 50만원으로”의 새 값은 다시 묻지 않는다
    const n=c.findIndex(x=>raAskVals(x).some(v=>!S.neu||raVqUnitOf(v.t)===raVqUnitOf(S.neu))); if(S.neu&&n>0) S.i=n;
    S.k=raAskKind(S); return S;
  }catch(e){ return null; }
}
// 지시의 말투로 먼저 보여 줄 방법을 고른다
function raAskKind(S){ const c=S.c[S.i], v=raAskVals(c).length;
  if(!S.neu&&/폐지|삭제|없애|없앤|빼\s*(?:줘|주|고)|간소화|간략|단순화|줄여\s*(?:줘|주)?\s*$/.test(S.q)&&!/(?:금액|한도|기간|일수|액)\S*\s*(?:을|를)?\s*줄/.test(S.q)) return 'del';
  if(/용어|명칭|이름|표현/.test(S.q)) return 'rep';
  return v||raArr(c.appx).length?'val':'own'; }
const raAskAt=(c,u)=>`${raLbl(c.no)}${u&&u.h?`제${u.h}항`:''}${u&&u.ho?`제${u.ho}호`:''}`;
function raAskUnits(c){ return raUnits(c.body).filter(u=>u.lv!=='mk'&&!/^\s*삭\s*제(?![가-힣])/.test(raUBody(u))); }
// 조문 속 값(금액·기간·횟수·비율)과 그 앞뒤 문장. 개정 이력 괄호와 “1월 1일” 같은 날짜는 뺀다
function raAskVals(c){
  const src=String(c.body||''), out=[], re=new RegExp(`\\d+\\s*분의\\s*\\d+|${RA_VQ_AMT}`,'g'), us=raAskUnits(c),
    tx=src.replace(/[<＜〈(（\[][^<>＜＞〈〉()（）\[\]]{0,120}(?:개정|신설|시행|삭제)[^<>＜＞〈〉()（）\[\]]{0,120}[>＞〉)）\]]/g,x=>' '.repeat(x.length));
  for(const m of tx.matchAll(re)){ const t=m[0].trim(), end=m.index+m[0].length;
    if(/일$/.test(t)&&/월\s*$/.test(tx.slice(0,m.index))||/년$/.test(t)&&/^\s*\d+\s*월/.test(tx.slice(end))) continue;
    const u=raUnits(src.slice(0,end)).pop(); if(!us.length&&!u) continue;
    out.push({at:raAskAt(c,u), t, i:m.index, len:m[0].length, pre:tx.slice(Math.max(0,m.index-26),m.index).split('\n').pop().replace(/\s+/g,' '), post:tx.slice(end,end+24).split('\n')[0].replace(/\s+/g,' ')}); }
  return out.slice(0,14); }
// 고른 자리의 값만 바꾼다 — 같은 항에 같은 값이 여러 번 나와도 그 자리다
function raAskPut(A, p){
  const o=p&&A.title===p.reg?raOld(p.no):null; if(!o||String(o.body).substr(p.i,p.len)!==p.raw) return null;
  let c=A.changes.find(x=>x.no===p.no); if(!c){ A.sel[p.no]=true; c={type:'modify',no:p.no,title:o.title,body:o.body,why:''}; A.changes.push(c); }
  c.type='modify'; c.body=raPutAt(o.body,p.i,p.len,p.neu); c.why=`고른 자리의 ${p.t}${raEul(p.t)} ${p.neu}${raJosa(p.neu,['으로','로'])} 바꿈`;
  const note=`${p.at} ${p.t} → ${p.neu}`;
  A.vqLog=[{id:p.no,isX:false,key:o.title,col:'',where:'',old:p.t,neu:p.neu}]; A.valNote=`고른 자리만 바꿨습니다: ${note}. 같은 조문의 다른 값은 그대로입니다.`;
  A.purpose=`${p.at}${o.title?`(${o.title})`:''}의 ${p.t}${raEul(p.t)} ${p.neu}${raJosa(p.neu,['으로','로'])} 조정하려는 것임.`;
  return {q:{key:o.title}, n:1, notes:[note]}; }
// 고른 것 → 분명한 지시문(덜 골랐으면 '')
function raAskReq(S){
  const c=S.c[S.i]; if(!c) return ''; const nm=`「${c.reg}」 `, cl=x=>String(x||'').replace(/[“”"「」\n]/g,'').trim();
  if(S.k==='val'){ const v=raAskVals(c)[S.v], n=cl(S.neu); return v&&/\d/.test(n)&&n!==v.t?`${nm}${v.at}의 ${v.t}${raEul(v.t)} ${n}${raJosa(n,['으로','로'])} 바꿔줘`:''; }
  if(S.k==='del'){ if(!S.del.length) return ''; if(S.del.includes('all')) return `${nm}${raLbl(c.no)} 삭제`;
    const L=raAskUnits(c).map(u=>raAskAt(c,u)).filter((x,i,a)=>S.del.includes(x)&&a.indexOf(x)===i&&!(/호$/.test(x)&&S.del.includes(x.replace(/제\d+호$/,''))));   // 항을 지우면 딸린 호는 따로 적지 않는다
    return L.length?nm+L.map(x=>x+' 삭제').join(', '):''; }
  if(S.k==='rep'){ const a=cl(S.a), b=cl(S.b); return a&&b&&a!==b&&c.body.replace(/\s+/g,'').includes(a.replace(/\s+/g,''))?`${nm}${raLbl(c.no)}의 “${a}”${raEul(a)} “${b}”${raJosa(b,['으로','로'])} 바꿔줘`:''; }
  return ''; }
function raAskNeed(S){ const c=S.c[S.i];
  return S.k==='val'?(S.v<0?'바꿀 값을 고르세요.':/\d/.test(S.neu)?'새 값이 지금 값과 같습니다.':'새 값을 적으세요.'):S.k==='del'?'지울 곳을 고르세요.':S.a&&!c.body.replace(/\s+/g,'').includes(S.a.replace(/\s+/g,''))?`${raLbl(c.no)}에 “${S.a}”${raJosa(S.a,['이','가'])} 없습니다.`:'지금 낱말과 새 낱말을 적으세요.'; }
function raAskFoot(S){
  if(S.k==='val'&&!raAskVals(S.c[S.i]).length) return `<p>${raArr(S.c[S.i].appx).length?'위의 별표를 열어 표에서 값을 고치세요.':'다른 방법이나 다른 조문을 고르세요.'}</p>`;
  if(S.k==='own') return `<p>${_e(raLbl(S.c[S.i].no))} 전문을 열어 문장을 직접 고칩니다. 대비표와 개정문은 고친 대로 만들어집니다.</p><button class="svc-btn yes" onclick="raAskOwn()">고치기 단계에서 쓰기</button>`;
  const r=raAskReq(S), ov=S.k==='val'&&r?raAskVals(S.c[S.i])[S.v].t:'', odd=ov&&raVqUnitOf(ov)!==raVqUnitOf(S.neu)&&!/분의/.test(ov+S.neu)?` 단위가 달라졌으니(${_e(ov)} → ${_e(S.neu)}) 맞는지 확인하세요.`:'';
  return `<p>${r?`이렇게 고칩니다: <b>${_e(r)}</b>${odd}`:_e(raAskNeed(S))}</p><button class="svc-btn yes" onclick="raAskGo()"${r?'':' disabled'}>개정안 만들기</button>`; }
function raAskView(){
  const S=RA.agent.ask, c=S.c[S.i]; if(!c) return ''; const vals=raAskVals(c), us=raAskUnits(c).filter(u=>u.lv!=='b');
  const row=(type,name,on,js,main,sub)=>`<label class="ra-ask-i"><input type="${type}" name="${name}"${on?' checked':''} onchange="${js}"><span>${main}${sub?`<small>${sub}</small>`:''}</span></label>`;
  const body=S.k==='val'?(vals.length?`<div class="ra-ask-l" role="radiogroup" aria-label="바꿀 값">${vals.map((v,i)=>row('radio','raAskV',S.v===i,`raAskSet('v',${i})`,`${v.at!==raLbl(c.no)?`<em>${_e(v.at.slice(raLbl(c.no).length))}</em> `:''}${_e(v.pre)}<b>${_e(v.t)}</b>${_e(v.post)}`)).join('')}</div>`+
      `<label class="ra-ask-f"><span>새 값</span><input class="ra-in" value="${_e(S.neu)}" placeholder="${_e(S.v>=0&&vals[S.v]?`예) 지금은 ${vals[S.v].t}`:'예) 5만원, 7일, 10분의 5')}" oninput="raAskType('neu',this.value)"></label>`:`<p class="ra-ask-n">이 조문에는 금액·기간 같은 값이 없습니다.</p>`)
    :S.k==='del'?`<div class="ra-ask-l" role="group" aria-label="지울 곳">${row('checkbox','raAskD',S.del.includes('all'),"raAskDel('all')",`<b>${_e(raLbl(c.no))} 전체</b>`)}${S.del.includes('all')?'':us.map(u=>{ const at=raAskAt(c,u); return row('checkbox','raAskD',S.del.includes(at),`raAskDel('${at}')`,`<em>${_e(at.slice(raLbl(c.no).length))}</em> ${_e(raUBody(u).replace(/\s+/g,' ').slice(0,90))}`); }).join('')}</div>`
    :S.k==='rep'?`<div class="ra-ask-w"><label class="ra-ask-f"><span>지금 낱말</span><input class="ra-in" value="${_e(S.a)}" oninput="raAskType('a',this.value)"></label><label class="ra-ask-f"><span>새 낱말</span><input class="ra-in" value="${_e(S.b)}" oninput="raAskType('b',this.value)"></label></div>`:'';
  return `<div class="ra-ag-brief ra-ask" id="raAsk"><h3>1. 어느 조문을 고칠까요?</h3><div class="ra-ask-l" role="radiogroup" aria-label="고칠 조문">${S.c.map((x,i)=>row('radio','raAskC',S.i===i,`raAskSet('i',${i})`,`<b>「${_e(x.reg)}」 ${_e(raLbl(x.no))}${x.title?`(${_e(x.title)})`:''}</b>`,_e(x.key||''))).join('')}</div>`+
    `<div class="ra-ask-o"><label for="raAskReg">찾는 조문이 없으면</label><input id="raAskReg" class="ra-in" placeholder="${_e(RA_ORG.reg_word)} 이름이나 조 번호" onkeydown="if(event.key==='Enter'){event.preventDefault();raAskFind();}"><button class="svc-btn" onclick="raAskFind()">다시 찾기</button></div>`+
    `<h3>2. 어떻게 고칠까요?</h3><div class="ra-seg" role="group" aria-label="고치는 방법">${RA_ASK_K.map(([k,l])=>`<button type="button" class="${S.k===k?'on':''}" aria-pressed="${S.k===k}" onclick="raAskSet('k','${k}')">${l}</button>`).join('')}</div>${body}`+
    (raArr(c.appx).length&&S.k==='val'?`<div class="ra-ask-x">금액·기준을 별표에서 정한 조문입니다. ${c.appx.map(x=>`<button class="ra-link" onclick="raAskAppx('${_a(x)}')">${_e(x)} 고치기</button>`).join(' ')}</div>`:'')+
    `<div class="ra-ask-go" id="raAskFoot" aria-live="polite">${raAskFoot(S)}</div></div>`; }
function raAskDraw(sel){ const b=document.getElementById('raAsk'); if(b){ b.outerHTML=raAskView(); const f=sel&&document.querySelector('#raAsk '+sel); if(f) f.focus({preventScroll:true}); } _raSave(); }
function raAskSet(k,v){ const S=RA.agent.ask; if(!S) return; S[k]=v; if(k==='i'){ S.v=-1; S.del=[]; S.k=raAskKind(S); }
  raAskDraw(k==='i'?'[name=raAskC]:checked':k==='v'?'[name=raAskV]:checked':'.ra-seg .on'); }
function raAskDel(at){ const S=RA.agent.ask; if(!S) return; S.del=S.del.includes(at)?S.del.filter(x=>x!==at):at==='all'?['all']:[...S.del,at];
  if(at==='all') raAskDraw('[name=raAskD]'); else { const f=document.getElementById('raAskFoot'); if(f) f.innerHTML=raAskFoot(S); _raSave(); } }
function raAskType(k,v){ const S=RA.agent.ask; if(!S) return; S[k]=String(v).slice(0,80); const f=document.getElementById('raAskFoot'); if(f) f.innerHTML=raAskFoot(S); _raSave(); }
function raAskRun(req, pick){ if(!req||RA.agent.running) return; RA.agent.req=req; const el=document.getElementById('raAgIn'); if(el) el.value=req; return raAgentRun(pick); }
function raAskGo(){ const S=RA.agent.ask, r=S&&raAskReq(S); if(!r) return; const c=S.c[S.i], v=S.k==='val'?raAskVals(c)[S.v]:null;
  return raAskRun(r, v&&{reg:c.reg,no:c.no,at:v.at,i:v.i,len:v.len,raw:c.body.substr(v.i,v.len),t:v.t,neu:S.neu.replace(/[“”"「」\n]/g,'').trim()}); }
function raAskAppx(id){ const S=RA.agent.ask; return S&&raAskRun(`「${S.c[S.i].reg}」 ${id} 개정해줘`); }
function raAskFind(){ const S=RA.agent.ask, el=document.getElementById('raAskReg'), t=el?el.value.trim().slice(0,60):''; if(!S) return; if(!t){ _toast('내규 이름이나 조 번호를 적으세요.'); if(el) el.focus(); return; }
  const c=S.c[S.i]; return raAskRun(`${/^제?\s*\d+\s*조/.test(t)?`「${c.reg}」 `:''}${t} ${S.q}`); }
function raAskOwn(){ const S=RA.agent.ask; if(!S) return; const c=S.c[S.i]; raAmendStart(c.slug, c.reg, {sel:[c.no], intent:S.q, force:!raAgWorkMsg('amend')}); }
async function raAgBulk(P, step, fin, stop){
  const U=RA.bulk; Object.assign(U,{old:P.old,neu:P.new,whole:true,res:null,sel:{},reason:'',only:null});
  let s=step(`모든 ${RA_ORG.reg_word}에서 “${P.old}” 찾기`);
  const d=await raPost('/api/regagent/bulk',{old:P.old,new:P.new,whole:true});
  if(!d.success) stop(s,d.error||'검색 실패');
  U.res=d; d.regs.forEach(g=>U.sel[g.slug]=true);
  if(!String(U.reason||'').trim()) U.reason=`“${P.old}”${raJosa(P.old,['이','가'])} “${P.new}”(으)로 바뀜에 따라 이를 쓰는 ${RA_ORG.reg_word}의 해당 명칭을 일괄 정비하려는 것임.`;   // 사용자는 고치기만
  if(!d.regs.length){ fin(s,`“${_e(P.old)}”${raEul(P.old)} 쓰는 ${_e(RA_ORG.reg_word)}가 없습니다.`,'skip'); RA.agent.done={title:'정비할 곳이 없습니다',sub:'다른 표현으로 다시 시도해 보세요.',acts:[]}; return; }
  fin(s,`${d.reg_count}개 ${_e(RA_ORG.reg_word)}${RA_VR}${d.total}곳: `+d.regs.slice(0,5).map(g=>`「${_e(g.reg)}」 ${g.count}`).join(', ')+(d.regs.length>5?' 외':''));
  s=step('조사 교정·개정문 작성'); fin(s,_e(d.regs[0].amend_text).replace(/\n/g,'<br>')+(d.regs.length>1?`<br>… 외 ${d.regs.length-1}개 ${_e(RA_ORG.reg_word)}`:''));
  s=step('문서 세트 준비'); fin(s,'내규별 개정문'+RA_VR+'“다른 내규의 개정” 부칙'+RA_VR+'통합 신구조문대비표'+RA_VR+'정비 이유서');
  RA.agent.done={title:`“${P.old}” → “${P.new}” 일괄 정비안이 준비됐습니다`,sub:`${d.reg_count}개 ${RA_ORG.reg_word}, ${d.total}곳`,acts:[['일괄 정비 결과 열기',"raTab('bulk')",1]]};
}
async function raAgUpper(P, step, fin, stop){
  const U=RA.upper; Object.assign(U,{law:P.law||'',arts:raArr(P.arts).join(', '),old:'',neu:'',res:null});
  let s=step(`「${P.law}」${raEul(P.law)} 인용하는 ${RA_ORG.reg_word} 찾기`);
  const d=await raPost('/api/regagent/upper',{law:U.law,arts:raArr(P.arts).map(raNormNo).filter(Boolean)});
  if(!d.success) stop(s,d.error||'분석 실패');
  U.res=d;
  if(!d.count){ fin(s,'인용하는 조문이 없습니다.','skip'); RA.agent.done={title:'영향받는 내규가 없습니다',sub:'',acts:[]}; return; }
  fin(s,`${d.reg_count}개 ${_e(RA_ORG.reg_word)}${RA_VR}${d.count}개 조문${RA_VR}우선 검토 ${d.high}건`);
  const top=d.candidates.slice(0,3);
  s=step('개정 후보 선정');
  if(!d.high&&raArr(P.arts).length){                       // 개정된 조문을 직접 인용한 곳이 없으면 1순위를 정하지 않는다
    fin(s,`개정 조문(${_e(raArr(P.arts).join(', '))})을 직접 인용한 곳은 없고, 법령명만 인용한 조문입니다.<br>`+top.map(c=>`「${_e(c.reg)}」 ${raLbl(c.no)}(${_e(c.title)})`).join('<br>'),'warn');
    RA.agent.done={title:`법령명을 인용한 ${d.count}개 조문을 찾았습니다`,sub:'개정된 조문을 직접 인용한 곳은 없습니다. 후보를 보고 반영할 곳을 고르세요.',acts:[['후보 전체 보기',"raTab('upper')",1]]};
    return;
  }
  fin(s,top.map(c=>`「${_e(c.reg)}」 ${raLbl(c.no)}(${_e(c.title)})${c.specific.length?' — '+_e(c.specific.join(', ')):''}`).join('<br>'), d.high?'warn':'ok');
  const topAll=raArr(d.candidates).filter(c=>c.slug===top[0].slug).map(c=>c.no);          // 1순위 내규의 후보 조문 전부
  RA.agent.done={title:`개정 후보 ${d.count}개 조문을 찾았습니다`,sub:topAll.length>1?`1순위 「${top[0].reg}」의 후보 ${topAll.length}개 조문을 한 번에 개정 작업으로 가져갈 수 있습니다.`:'1순위 후보로 바로 개정 작업을 시작할 수 있습니다.',
    acts:[['후보 전체 보기',"raTab('upper')",1],[`1순위 「${top[0].reg}」 ${raLbl(top[0].no)} 개정하기`,`raUpperToAmend('${_a(top[0].slug)}','${_a(top[0].no)}')`]]
      .concat(topAll.length>1?[[`「${top[0].reg}」 ${topAll.length}개 조문 모두 개정하기`,`raUpperToAmend('${_a(top[0].slug)}','${_a(topAll.join('|'))}')`]]:[])};
}

// ══════════════════════════════════════════════════════════════════════════
// 규정 건강검진 — 내규별 점수·등급·정비 우선순위, 상위법 최신성(법제처) 확인
// ══════════════════════════════════════════════════════════════════════════
const RA_GRADE={A:['양호','good'],B:['관심','good'],C:['주의','warning'],D:['경고','serious'],E:['위험','critical'],'?':['읽지 못함','n'],'-':['점검 제외','n']};
// 점수 표시 — 조문을 읽지 못한 내규(score null)는 숫자 대신 “—”
function raScoreTxt(r){ return r.score==null?'—':String(r.score); }
async function raHealthLoad(){
  if(_raBusy.health) return; _raBusy.health=true;
  try{ await _raHealthLoad(); } finally{ _raBusy.health=false; raNextSync(); }
}
// 진단 기다리기 — 서버 한도(60초)보다 조금 길게 기다리고, 넘으면 끝없이 돌지 않고 다시 시도 버튼을 보인다
const RA_HEALTH_MS=65000, RA_HEALTH_SLOW=5;
// 대기 문구: 5초가 지나면 걸린 시간과 “조금 더 걸립니다” 안내(처음 진단만 오래 걸리고 다음부터는 바로 열린다)
function raHealthWaitMsg(sec, n){
  const base=`${RA_ORG.reg_word} ${n||''}건을 진단하는 중…`;
  return sec<RA_HEALTH_SLOW?base:`${base} ${sec}초 — 처음 진단은 조금 더 걸립니다. 다음부터는 바로 열립니다.`;
}
function raHealthFetch(body, ms){
  let to=0; const late=new Promise(res=>{ to=setTimeout(()=>res({success:false,timeout:true,
    error:'진단이 너무 오래 걸려 기다리기를 멈췄습니다. 서버가 바쁠 수 있으니 잠시 뒤 다시 시도하세요.'}), ms||RA_HEALTH_MS); });
  return Promise.race([raPost('/api/regagent/health',body), late]).finally(()=>clearTimeout(to));
}
function raHealthErr(msg){ return raErr(msg)+`<div class="ra-row"><button class="svc-btn sm" onclick="raHealthLoad()">${raIc('check')}다시 시도</button></div>`; }
async function _raHealthLoad(){
  const H=RA.health, n=RA_ORG._count||'', t0=Date.now();
  let box=document.getElementById('raHealth'); if(box) box.innerHTML=raSpin(raHealthWaitMsg(0,n)); raNextSync();
  const tick=setInterval(()=>{ const el=document.querySelector('#raHealth .assist-loading span'); if(el) el.textContent=raHealthWaitMsg(Math.floor((Date.now()-t0)/1000),n); },1000);
  let d; try{ d=await raHealthFetch({law_info:H.law||{}}); } finally{ clearInterval(tick); }
  box=document.getElementById('raHealth');
  _raHealthFail=!d.success;
  if(!d.success){ if(box) box.innerHTML=raHealthErr(d.error||'진단 실패'); raNextSync(); return; }
  _raHealth=d; _raHealthAt=Date.now(); H.pick={}; _raSave(); raRerender('health');
}
let _raHealth=null, _raHealthAt=0, _raHealthFail=false;
// 다시 진단하기 — 내규를 새로 올렸거나 고친 뒤 점수를 새로 매긴다(상위법 확인 결과는 그대로 둔다)
function raHealthReload(){ if(_raBusy.health) return; _raHealth=null; raRerender('health'); }
function raHealthLaws(){ return raOnce('healthLaws', _raHealthLaws); }
async function _raHealthLaws(opt){
  const H=RA.health; if(!_raHealth) return; const quiet=!!(opt&&opt.quiet);
  if(RA_ORG._law===false){ if(!quiet) _toast('법제처 Open API 아이디(LAW_OC)가 서버에 설정되지 않아 상위법·행정규칙을 조회할 수 없습니다.',5000); return; }
  H.law=H.law||{}; const old=Date.now()-((opt&&opt.maxAge)||7*864e5);
  const all=raHealthNorms(_raHealth);
  let names=all.filter(n=>!H.law[n]||!(H.law[n].at>old));
  if(!names.length){ if(quiet) return; names=all.slice(); }   // 모두 최근에 확인했어도 누르면 다시 확인한다(자동 확인은 건너뜀)
  const bar=document.getElementById('raLawProg'); let done=0, fail=0, stopped='';
  raHealthLaws.stop=false;
  for(let i=0;i<names.length;i+=6){
    if(raHealthLaws.stop){ stopped='중지했습니다'; break; }
    const chunk=names.slice(i,i+6);
    if(bar) bar.innerHTML=`<div class="ra-prog"><i style="width:${Math.round((i)/names.length*100)}%"></i></div><div class="ra-row"><span class="ra-meta">법제처에서 상위법·행정규칙 시행일 확인 중 ${i}/${names.length}</span><button class="svc-btn ghost sm" onclick="raHealthLaws.stop=true;this.disabled=true;this.textContent='중지하는 중…'">중지</button></div>`;
    const d=await raPost('/api/regagent/health/laws',{names:chunk});
    if(!d.success){ stopped=d.error||'법령 조회 실패'; break; }
    let ok=0; Object.entries(d.laws).forEach(([k,v])=>{ if(v.error) fail++; else { H.law[k]={ef:v.ef,found:v.found,status:v.status,kind:v.kind,next:v.next||null,at:Date.now()}; done++; ok++; } });
    _raSave();                                                // 확인한 만큼은 남긴다
    if(!ok){ stopped='법제처가 응답하지 않아 멈췄습니다. 잠시 뒤 다시 시도하세요'; break; }   // 한 묶음이 모두 실패하면 나머지도 실패할 가능성이 높다
  }
  H.lawErr=(fail||stopped)?{n:fail, msg:stopped||'', at:Date.now()}:null;              // 못 본 것은 화면에 남겨 “확인했다”로 오해하지 않게 한다
  H.lawAt=Date.now(); if(done) await raWatchUpdate();
  _raSave(); if(!quiet) _toast(`상위법·행정규칙 ${done}건 확인`+(fail?`, ${fail}건 실패`:'')+(stopped?` — ${stopped}`:''),5000);
  else if(raWatchNew().length) _toast(`상위법 변경 ${raWatchNew().length}건을 찾았습니다 — 건강검진에서 확인하세요.`,7000);
  if(RA.tab==='health'||!quiet) raHealthLoad(); else raNavRefresh();
}
// ── 상위법 개정 감시: 지난 확인과 견줘 새로 공포·시행된 개정을 알림으로 남긴다(확인함을 누를 때까지 메뉴에 숫자) ──
async function raWatchUpdate(){
  const H=RA.health, cur={}; Object.entries(H.law||{}).forEach(([k,v])=>{ if(v&&v.ef) cur[k]={ef:v.ef,next:v.next||null}; });
  if(!Object.keys(cur).length) return;
  const d=await raPost('/api/regagent/watch/diff',{prev:H.watchBase||null,cur}); if(!d||!d.success) return;
  const W=H.watch||{}, key=c=>c.law+'|'+c.kind+'|'+c.ef, seen=new Set();
  const list=raArr(d.changes).map(c=>Object.assign({},c,{found:Date.now()})).concat(raArr(W.changes)).filter(c=>{ const k=key(c); if(seen.has(k)) return false; seen.add(k); return true; });
  H.watch={changes:list.slice(0,100), at:Date.now(), since:W.at||H.watchBaseAt||null, first:!!d.first&&!list.length};
  H.watchBase=d.snapshot; H.watchBaseAt=Date.now(); _raSave(); raNavRefresh();
}
function raWatchNew(){ return raArr((RA.health.watch||{}).changes).filter(c=>!c.seen); }
function raWatchSeen(k){ const W=RA.health.watch; if(!W) return; raArr(W.changes).forEach(c=>{ if(k==='*'||c.law+'|'+c.kind+'|'+c.ef===k) c.seen=Date.now(); }); _raSave(); raRerender('health'); raNavRefresh(); }
function raNavRefresh(){ const nav=document.getElementById('raNav'); if(nav) nav.innerHTML=raNavHtml(true); }
// 열 때 하루 한 번 조용히 확인(한 번이라도 직접 확인한 뒤부터, 끄기 가능) — 법제처가 막힌 망이면 조용히 멈춘다
async function raWatchAuto(){
  if(!RA_ORG||RA_ORG._fallback){ if((raWatchAuto._n=(raWatchAuto._n||0)+1)<=5) setTimeout(raWatchAuto,5000); return; }
  const H=RA.health; if(H.watchAuto===false||RA_ORG._law===false||!Object.keys(H.law||{}).length) return;   // 법제처 아이디가 없으면 자동 확인도 하지 않는다
  if(H.lawAt&&Date.now()-H.lawAt<864e5) return;
  if(_raBusy['once:healthLaws']) return; _raBusy['once:healthLaws']=true;
  try{ if(!_raHealth){ const d=await raPost('/api/regagent/health',{law_info:H.law||{}}); if(!d.success) return; _raHealth=d; }
    await _raHealthLaws({quiet:true, maxAge:864e5}); }
  catch(e){} finally{ _raBusy['once:healthLaws']=false; }
}
setTimeout(()=>{ raWatchAuto(); },6000);
function raWatchView(d){
  if(RA_ORG&&RA_ORG._law===false) return `<div class="ra-hint">${raIc('info')}법제처 Open API 아이디(LAW_OC)가 서버에 설정되지 않아 이 기능은 꺼져 있습니다. 관리자가 서버 환경변수 LAW_OC를 넣으면 켜집니다.</div>`;
  const H=RA.health, W=H.watch, nw=raWatchNew(), auto=H.watchAuto!==false;
  const tog=`<label class="ra-chk ra-watch-auto"><input type="checkbox" ${auto?'checked':''} onchange="RA.health.watchAuto=this.checked;_raSave()"> 화면을 열 때 하루 한 번 자동 확인</label>`;
  if(!W) return `<div class="ra-hint">${raIc('info')}“상위법·행정규칙 최신성 확인”을 한 번 하면 그 결과를 기준으로 저장하고, 이후 확인 때마다 <b>새로 공포·시행된 개정</b>을 찾아 여기와 메뉴에 알립니다.</div>${tog}`;
  const when=`<span class="ra-meta">마지막 확인 ${_e(new Date(W.at).toLocaleString('ko-KR',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}))}</span>`;
  if(!nw.length) return `<div class="ra-ok">${raIc('tick')}${W.first?'기준을 저장했습니다. 다음 확인부터 새로 공포·시행된 상위법·행정규칙을 알려 드립니다.':'지난 확인 이후 새로 공포·시행된 상위법·행정규칙이 없습니다.'}</div><div class="ra-row">${when}${tog}</div>`;
  return `<ul class="ra-watch">`+nw.map(c=>{ const k=c.law+'|'+c.kind+'|'+c.ef, rs=raArr(c.regs), n=c.kind==='promulgated'?raDday(c.ef,d.today):null;
      return `<li><div class="ra-watch-h"><span class="ra-chip ${c.kind==='promulgated'?'warn':''}">${c.kind==='promulgated'?'새 개정 공포':'개정 시행'}</span> ${raLawLink(c.law)}`+
        `<span class="ra-sub">${c.kind==='promulgated'?`${c.anc?raYmdDot(c.anc)+' 공포 · ':''}${raYmdDot(c.ef)} 시행 예정${n!==null&&n>=0?` (D-${n})`:''}`:`${raYmdDot(c.prev_ef)} → ${raYmdDot(c.ef)} 시행`}${c.type?' · '+_e(c.type):''}</span></div>`+
        `<div class="ra-sub">인용하는 ${_e(RA_ORG.reg_word)} ${rs.length}개: ${rs.slice(0,5).map(r=>`<a class="ra-link" href="${raRegUrl(r.slug)}" target="_blank" rel="noopener">${_e(r.title)}</a>`).join(', ')}${rs.length>5?` 외 ${rs.length-5}개`:''}</div>`+
        `<div class="ra-row" style="margin:6px 0 0">${raTabOk('upper')?`<button class="svc-btn yes sm" onclick="raHealthUpper('${_a(c.law)}')">${raIc('search')}영향 조문 찾기</button>`:''}<button class="svc-btn ghost sm" onclick="raWatchSeen('${_a(k)}')">확인함</button></div></li>`; }).join('')+
    `</ul><div class="ra-row">${when}${nw.length>1?`<button class="ra-link" onclick="raWatchSeen('*')">모두 확인함</button>`:''}${tog}</div>`;
}
// 시행일을 확인할 상위 규범: 법률·시행령·시행규칙 + 정부 규정·훈령·예규·고시·지침(내규 제외)
function raHealthNorms(d){ return raArr(d&&d.laws).concat(raArr(d&&d.rules)); }
// 상태는 겹칠 수 있다. 읽지 못한 문서와 점검 제외 자료에는 등급·조문 오류를 매기지 않는다.
const RA_HEALTH_FILTERS=[
  ['', '전체'], ['issues', '조문·등록 문제'], ['law', '상위법 반영 검토'],
  ['age', '3년 이상 개정 없음'], ['unread', '원문 확인 필요'], ['excluded', '점검 제외'],
];
const raHealthScored=r=>Number.isFinite(r.score);
function raHealthMatches(r,k){
  if(k==='unread') return r.grade==='?';
  if(k==='excluded') return r.grade==='-';
  if(k==='issues') return raHealthScored(r)&&Object.entries(r.counts||{}).some(([c,n])=>!['noparse','noart'].includes(c)&&n>0);
  if(k==='law') return raHealthScored(r)&&raArr(r.stale_laws).length>0;
  if(k==='age') return raHealthScored(r)&&r.age>=3;
  return true;
}
function raHealthLawCoverage(d, lookup){
  const key=n=>String(n).normalize('NFKC').replace(/\s+/g,'');
  const norms=[...new Set(raHealthNorms(d).map(key).filter(Boolean))];
  const found=new Set(Object.entries(lookup||{}).filter(([,x])=>x&&x.found!==false&&/^\d{4}[-.]?\d{2}[-.]?\d{2}$/.test(String(x.ef||''))).map(([n])=>key(n)));
  return {known:norms.filter(n=>found.has(n)).length,total:norms.length};
}
function raHealthView(){
  if(!_raHealth){ setTimeout(raHealthLoad,0); return `<div class="ra-wide" id="raHealth">${raSpin('진단 준비 중…')}</div>`; }
  const d=_raHealth, H=RA.health, f=H.f||{q:'',g:''};
  const seg=raHealthSeg(H.v||'diag');
  if(H.v==='errors') return `<div class="ra-wide" id="raHealth">${seg}`+raHealthErrorsView()+`</div>`;
  if(H.v==='one') return `<div class="ra-wide" id="raHealth">${seg}`+raHealthOneView()+`</div>`;
  const gradeOf=s=>s>=95?'A':s>=85?'B':s>=75?'C':s>=60?'D':'E';
  const scored=d.rows.filter(raHealthScored), hasScore=scored.length>0, ag=hasScore?gradeOf(d.avg):'-';
  const {known:lawN,total:nTot}=raHealthLawCoverage(d,H.law), nr=raArr(d.rules).length;
  const lawLabel=nTot?`시행일 확인 ${lawN}/${nTot}개 · 미확인 ${nTot-lawN}개`:'확인할 인용 법령 없음';
  const issueRows=scored.filter(r=>raHealthMatches(r,'issues'));
  const flagged=scored.filter(r=>raArr(r.reasons).length).length;
  const oldN=scored.filter(r=>raHealthMatches(r,'age')).length;
  const staleN=scored.filter(r=>raHealthMatches(r,'law')).length;
  const issueTotal=issueRows.reduce((a,r)=>a+Object.values(r.counts).reduce((b,n)=>b+n,0),0);
  const pct=n=>hasScore?Math.round(n/scored.length*100):0;
  const tiles=`<div class="ra-kpis">`+
    `<div class="ra-kpi hero"><div class="ra-kpi-l">평균 건강 점수</div><div class="ra-kpi-v">${hasScore?`${_e(d.avg)}<small>/ 100</small>`:'—'}</div><div class="ra-kpi-s">${hasScore?`<span class="ra-gr g-${RA_GRADE[ag][1]}">${ag}</span>${RA_GRADE[ag][0]} · 채점 ${scored.length}/${d.rows.length}건`:`채점 가능한 문서 없음 · 전체 ${d.rows.length}건`}</div></div>`+
    `<div class="ra-kpi"><div class="ra-kpi-l">검토 대상</div><div class="ra-kpi-v">${flagged}<small>건</small></div>${raMeter(pct(flagged)/100,'serious')}<div class="ra-kpi-s">${hasScore?`채점 문서의 ${pct(flagged)}%`:'채점 문서 없음'}</div></div>`+
    `<div class="ra-kpi"><div class="ra-kpi-l">조문·등록 문제</div><div class="ra-kpi-v">${issueTotal}<small>곳</small></div><div class="ra-kpi-s">채점 문서 ${issueRows.length}건에서 발견</div></div>`+
    `<div class="ra-kpi"><div class="ra-kpi-l">3년 이상 개정 없음</div><div class="ra-kpi-v">${oldN}<small>건</small></div>${raMeter(pct(oldN)/100,'warning')}<div class="ra-kpi-s">${hasScore?`채점 문서의 ${pct(oldN)}%`:'채점 문서 없음'}</div></div>`+
    `<div class="ra-kpi"><div class="ra-kpi-l">상위법 반영 검토</div><div class="ra-kpi-v">${lawN?staleN:'—'}<small>${lawN?'건':''}</small></div>${raMeter(nTot?lawN/nTot:0,'acc')}<div class="ra-kpi-s">${lawLabel}</div></div></div>`+
    (d.unread?`<button class="ra-chip btn warn" type="button" onclick="raHealthJump('unread')">${raIc('info')}원문 확인 필요 ${d.unread}건 보기</button>`:'')+
    (d.noart?`<button class="ra-chip btn" type="button" onclick="raHealthJump('excluded')">${raIc('info')}점검 제외 ${d.noart}건 보기</button>`:'');
  const mx=Math.max(1,...Object.values(d.grades));
  const dist=`<div class="ra-dist" role="group" aria-label="등급 분포">`+'ABCDE'.split('').map(g=>{ const n=d.grades[g]||0;
    return `<button class="ra-dist-r${f.g===g?' on':''}" onclick="raHealthF('g','${g}')" aria-pressed="${f.g===g}" title="${g}등급(${RA_GRADE[g][0]}) ${n}건 — 눌러서 목록 거르기"><span class="ra-dist-k"><span class="ra-gr g-${RA_GRADE[g][1]}">${g}</span>${RA_GRADE[g][0]}</span>`+
      `<span class="ra-dist-t"><i class="g-${RA_GRADE[g][1]}" style="width:${n?Math.max(2,n/mx*100):0}%"></i></span><span class="ra-dist-n">${n}</span></button>`; }).join('')+`</div>`;
  const top=scored.filter(r=>raArr(r.reasons).length).slice(0,10);
  const prio=top.length?`<ol class="ra-prio">`+top.map((r,i)=>`<li id="raHp-${_a(r.slug)}"><span class="ra-prio-n">${i+1}</span><div class="ra-prio-b"><div class="ra-prio-t"><b>「${_e(r.title)}」</b><span class="ra-gr g-${RA_GRADE[r.grade][1]}">${r.grade}</span>${raMini(r.score||0,RA_GRADE[r.grade][1])}<span class="ra-prio-s">${r.score==null?'점수 없음':r.score+'점'}</span><span class="ra-sub">${_e(r.revision)}</span></div>`+
    `<div class="ra-prio-r">${raHealthChips(r)}</div>`+
    `</div><div class="ra-prio-a"><button class="svc-btn sm" onclick="raHealthOpen('${_a(r.slug)}','all')">${raIc('search')}문제 보기</button><a class="ra-link" href="${raRegUrl(r.slug)}" target="_blank" rel="noopener">원문</a></div>`+
    `<div class="ra-hdet" id="raHd-${_a(r.slug)}">${(H.open||{})[r.slug]?raHealthDetail(r):''}</div></li>`).join('')+`</ol>`:hasScore?'<div class="ra-hint">채점한 문서에서 정비 후보가 발견되지 않았습니다.</div>':'<div class="ra-hint">채점한 문서가 없어 정비 우선순위를 매기지 않았습니다.</div>';
  const rows=raHealthRows(d,f);
  const filters=`<div class="ra-row" role="group" aria-label="진단 유형">${RA_HEALTH_FILTERS.map(([k,l])=>
    `<button class="ra-chip btn${(f.k||'')===k?' on':''}" type="button" aria-pressed="${(f.k||'')===k}" data-hfilter="${k}" onclick="raHealthF('k','${k}')">${l} <b>${d.rows.filter(r=>raHealthMatches(r,k)).length}</b></button>`).join('')}</div>`;
  const table=filters+`<p class="ra-meta">유형은 서로 겹칠 수 있습니다. 개정이 오래됐거나 상위법 시행일이 더 최근이라는 사실만으로 오류가 확정되지는 않습니다.</p><div class="ra-row"><input class="ra-in sm" style="max-width:220px" aria-label="${_e(RA_ORG.reg_word)}명으로 진단표 거르기" placeholder="${_e(RA_ORG.reg_word)}명 검색" value="${_e(f.q||'')}" oninput="raHealthF('q',this.value)">`+
    (f.g?`<button class="ra-chip btn" onclick="raHealthF('g','')">${f.g}등급만 보는 중 ${raIc('x')}<span class="ra-sr">거르기 풀기</span></button>`:'')+`<span class="ra-hint" id="raHealthN" aria-live="polite">${rows.length} / ${d.rows.length}건</span></div>`+
    `<div class="ra-tbl-w"><table class="ra-tbl"><thead><tr><th>${_e(RA_ORG.reg_word)}</th><th>등급</th><th>점수</th><th>최종 개정</th><th>진단</th></tr></thead><tbody id="raHealthTb">${raHealthTbody(rows)}</tbody></table></div>`;
  const rule=d.scoring_rules?`<details class="ra-det"><summary>점수 기준</summary><div class="ra-hint">100점에서 감점: 없는 조문 인용 건당 -10(최대 -30) · 다른 내규의 없는·삭제된 조문 인용 -8 · 조 번호 중복·순서 오류 -8 · 현행 목록에 없는 내규명 인용 -6 · 옛 기관명·직위 -5 · 중복 등록 의심 -10 · 개정 경과 ${_e(d.scoring_rules.age)} · ${_e(d.scoring_rules.law)}<br>등급: A 95점 이상(양호) · B 85(관심) · C 75(주의) · D 60(경고) · E 60점 미만(위험)</div></details>`:'';
  const lawSec=`<div class="ra-row"><button class="svc-btn" onclick="raHealthLaws()" ${RA_ORG._law===false?`disabled title="법제처 아이디(LAW_OC)가 설정되지 않았습니다"`:''}>${raIc('upper')}상위법·행정규칙 최신성 확인</button>${raTip(`${_e(RA_ORG.reg_word)}가 인용한 법령 ${d.laws.length}개와 정부 규정·훈령·고시·지침 등 ${nr}개의 현행 시행일을 법제처(법령·행정규칙)에서 조회해, ${_e(RA_ORG.reg_word)} 개정일보다 나중에 시행된 것을 찾습니다. 법제처에 없는 이름(기관 자체 기준 등)은 건너뜁니다.${lawN?` (확인 ${lawN}개)`:''}`)}</div>${RA_ORG._law===false?`<div class="ra-note">${raIc('info')}<span>법제처 Open API 아이디(LAW_OC)가 서버에 설정되지 않아 상위법·행정규칙 조회를 쓸 수 없습니다. 관리자가 서버 환경변수 <code>LAW_OC</code>를 지정하면 됩니다. 나머지 진단은 그대로 됩니다.</span></div>`:''}<div id="raLawProg"></div>`+
    raStats([{v:d.laws.length,l:'인용 법령',ic:'upper',tone:'acc'},{v:nr,l:'인용 행정규칙 등',ic:'doc',tone:'acc'},{v:lawN,l:'시행일 확인',ic:'check',tone:lawN?'ok':'n'},{v:lawN?d.stale_regs:'—',l:'미반영 의심 내규',ic:'alert',tone:lawN&&d.stale_regs?'warn':'n'}])+
    raMeter(nTot?lawN/nTot:0,'acc')+`<div class="ra-meta" style="margin-top:6px">${lawLabel}</div>`+
    (H.lawErr&&RA_ORG._law===false?'':H.lawErr?`<div class="ra-chip warn" style="margin-top:6px">${raIc('alert')}법제처에 연결하지 못한 법령·규칙 ${H.lawErr.n}건${H.lawErr.msg?` — ${_e(H.lawErr.msg)}`:''} · 이 법령들의 최신성은 확인하지 못했습니다(망 차단이면 관리자가 law.go.kr 허용). <button class="ra-link" onclick="raHealthLaws()">다시 확인</button></div>`:'')+
    (raArr(d.unfound).length&&lawN?`<div class="ra-meta" style="margin-top:4px">법제처에서 못 찾은 이름 ${d.unfound.length}건: ${d.unfound.slice(0,6).map(x=>'「'+_e(x)+'」').join(', ')}${d.unfound.length>6?' 외':''} — 약칭·옛 이름·끊긴 띄어쓰기면 조문의 법령명을 정식 명칭으로 고치세요.</div>`:'');
  return `<div class="ra-wide" id="raHealth">${seg}${tiles}`+
    raSec(1,'정비 우선순위 Top 10','채점한 문서 중 점수 낮은 순',prio)+
    raSec(2,`전체 ${_e(RA_ORG.reg_word)} 진단표`,'',`<div id="raHealthResults">${table}</div>`)+
    `<div class="ra-grid2 ra-h2">${raSec(3,'등급 분포',raTip('막대를 누르면 아래 목록을 거릅니다'),dist+rule)}${raSec(4,'상위법·행정규칙 최신성','법제처 현행 법령·행정규칙 기준',lawSec)}</div>`+
    raSec(5,`상위법 변경 알림${raWatchNew().length?` <span class="ra-badge">${raWatchNew().length}</span>`:''}`,raTip('지난번 법제처 확인과 견줘 새로 공포됐거나 시행된 상위법·행정규칙입니다. “영향 조문 찾기”로 고칠 조문을 바로 엽니다. 사내 서버에서는 scripts/watch_laws.py를 매일 돌려 메신저로 받을 수도 있습니다.'),raWatchView(d))+
    raSec(6,'곧 시행되는 상위법·행정규칙',raTip('공포됐지만 아직 시행 전인 상위법·행정규칙입니다(180일 안). 시행 전에 인용한 '+RA_ORG.reg_word+'를 미리 정비할 수 있습니다. “상위법·행정규칙 최신성 확인”을 누르면 함께 찾습니다.'),raUpcomingView(d,lawN)+(lawN&&lawN<nTot?`<p class="ra-meta">시행일을 확인한 ${lawN}개 기준입니다. 미확인 ${nTot-lawN}개는 ‘예정 없음’으로 판단하지 않습니다.</p>`:''))+
    raSec(7,'유관 기관 규정 체계 비교',raTip('알리오에 공시된 유관 기관(같은 주무부처 등)의 내부규정 목록과 우리 기관 내규를 견줍니다. 여러 기관이 두고 있는데 우리에게 없는 규정은 제정을 검토할 만합니다.'),`<div id="raBench">${raBenchView()}</div>`)+
    `</div>`;
}
// 건강검진 보기 전환 — 점수 요약 / 조문 오류 전체 목록(옛 ‘전체 점검’) / 내규 하나 자세히. 오류 목록은 처음 열 때 전체 점검을 바로 돌린다(단추 한 번 덜 누르기)
function raHealthSeg(v){
  const items=[['diag','진단 요약','점수·등급·우선순위·상위법 최신성'],['errors','오류 목록','없는 조문 인용·내규명·옛 명칭·조 번호와 같은 문장 다른 수치를 내규별로'],['one','내규 하나 점검','항·호 순서, 표기, 부칙, 별표 인용까지 자세히']];
  const tabs=`<div class="ra-seg ra-hseg" role="tablist">`+items.map(([k,l,h])=>`<button role="tab" aria-selected="${v===k}" class="${v===k?'on':''}" title="${_e(h)}" onclick="RA.health.v='${k}';_raSave();raRerender('health')${k==='errors'?";if(!RA.check.res)raCheckAll()":''}">${_e(l)}</button>`).join('')+`</div>`;
  if(v!=='diag'||!_raHealth) return tabs;                     // 오류 목록은 자기 ‘전체 점검’ 단추가 있다
  const at=_raHealthAt?new Date(_raHealthAt).toLocaleString('ko-KR',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}):'';
  return `<div class="ra-hseg-row">${tabs}<div class="ra-hseg-a">${at?`<span class="ra-meta">진단 ${_e(at)}</span>`:''}`+
    `<button class="svc-btn sm" onclick="raHealthReload()" title="내규를 새로 올렸거나 고친 뒤 점수를 새로 매깁니다">${raIc('check')}다시 진단하기</button></div></div>`;
}
function raHealthErrorsView(){
  const all=`<div class="ra-row"><button class="svc-btn yes" onclick="raCheckAll()">${raIc('check')}기관 ${_e(RA_ORG.reg_word)} 전체 점검</button>${raTip(`모든 내규에서 없는 조문 인용·현행 목록에 없는 내규명·구 명칭(재단·이사장 등)·조 번호 중복을 찾아 내규별로 보여 줍니다. 진단 요약의 점수는 같은 결과로 매깁니다.`)}</div><div id="raChkAll">${raCheckAllView()}</div>`;
  return raSec(1,'조문 오류 목록','',all)+
    raSec(2,'같은 문장, 다른 수치',raTip('문장은 같은데 숫자(금액·일수·기간·비율)만 다른 곳입니다. 같은 내규 안·규정과 시행세칙·서로 인용하는 내규 사이는 한쪽만 고친 것으로 의심되고, 관계없는 내규 사이는 기관 안 기준이 다른 곳입니다.'),`<div id="raCfAll">${raCfAllView()}</div>`);
}
function raHealthOneView(){
  const C=RA.check;
  return raSec(1,`${_e(RA_ORG.reg_word)} 하나 자세히 점검`,raTip('항·호 순서, 표기, 부칙, 별표 인용까지'),
    `<div class="ra-row"><input id="raChkReg" class="ra-in" list="raRegList" aria-label="점검할 ${_e(RA_ORG.reg_word)}명" style="max-width:320px" placeholder="내규명 (예: 인사규정)" value="${_e(C.reg||'')}" onkeydown="if(event.key==='Enter')raCheckOne()"><datalist id="raRegList"></datalist><button class="svc-btn" onclick="raCheckOne()">이 ${_e(RA_ORG.reg_word)} 점검</button></div><div id="raChkOne">${C.one?raCheckOneView(C.one):''}</div>`);
}
function raMeter(p, tone){ return `<div class="ra-meter"><i class="t-${tone}" style="width:${Math.round(Math.max(0,Math.min(1,p||0))*100)}%"></i></div>`; }
function raMini(v, tone){ return `<span class="ra-mini" aria-hidden="true"><i class="t-${tone}" style="width:${Math.max(0,Math.min(100,v))}%"></i></span>`; }
function raHealthRows(d,f){ const q=(f.q||'').replace(/\s+/g,''); return d.rows.filter(r=>raHealthMatches(r,f.k)&&(!f.g||r.grade===f.g)&&(!q||r.title.replace(/\s+/g,'').includes(q))); }
function raHealthTbody(rows){
  if(!rows.length) return '<tr><td colspan="5"><div class="ra-hint">조건에 맞는 문서가 없습니다. 검색어 또는 진단 유형을 바꿔 보세요.</div></td></tr>';
  return rows.map(r=>`<tr><td><a class="ra-link" href="${raRegUrl(r.slug)}" target="_blank" rel="noopener">${_e(r.title)}</a><div class="ra-sub">${_e(r.category)}${RA_VR}${r.n_articles}개 조${RA_VR}인용 법령 ${r.laws.length}${raArr(r.rules).length?`${RA_VR}행정규칙 등 ${r.rules.length}`:''}</div></td>`+
    `<td><span class="ra-gr g-${RA_GRADE[r.grade][1]}">${r.grade}</span></td><td class="num"><span class="ra-sc">${raMini(r.score||0,RA_GRADE[r.grade][1])}${raScoreTxt(r)}</span></td><td>${_e(r.revision)}</td><td>${raHealthChips(r)||'<span class="ra-mu">점검 항목에서 문제 없음</span>'}</td></tr>`+
    ((RA.health.open||{})[r.slug]?`<tr class="ra-hdet-tr"><td colspan="5"><div class="ra-hdet">${raHealthDetail(r)}</div></td></tr>`:'')).join('');
}

// ══════════════════════════════════════════════════════════════════════════
// 내규 목록 — 등록된 내규를 구분별로 찾아보고 원문·조문 보기·개정·점검으로 바로 간다
// ══════════════════════════════════════════════════════════════════════════
let _raRegHits=null, _raRegArts={};
// 원본 형식 호환성(서버 reg_compat) — 낮음·보통인 내규와 이유·조치. 목록 위에 접어 두고, 개정 화면에서는 고른 내규만 알린다
let _raCompat=null;
function raCompatLoad(){ if(_raCompat||_raBusy.compat||Date.now()-(raCompatLoad._fail||0)<60000) return; _raBusy.compat=true;   // 실패는 캐시하지 않고 1분 뒤 다시 받는다
  raGet('/api/regagent/compat').then(d=>{ if(d&&d.success) _raCompat=d; else raCompatLoad._fail=Date.now(); }).catch(()=>{ raCompatLoad._fail=Date.now(); })
    .finally(()=>{ _raBusy.compat=false; if(RA.tab==='regs') raRegsRedraw(); const el=document.getElementById('raAmendCompat'); if(el) el.innerHTML=raAmendCompat(); }); }
function raCompatChip(g){ return g==='low'?`<span class="ra-chip hi">호환 낮음</span>`:g==='mid'?`<span class="ra-chip warn">호환 보통</span>`:''; }
function raCompatBox(){
  if(!_raCompat){ raCompatLoad(); return ''; }
  const rows=raArr(_raCompat.rows), c=_raCompat.counts||{}; if(!rows.length) return '';
  const open=(RA.regs||{}).cp?' open':'';
  // 같은 등급·형식·이유끼리 묶는다(알리오 공시본은 구버전 HWP가 대부분이라 한 줄씩 늘어놓지 않는다)
  const G=new Map(); rows.forEach(r=>{ const k=r.grade+'|'+(r.format||'')+'|'+raArr(r.why).join('|')+'|'+raArr(r.fix).join('|'); if(!G.has(k)) G.set(k,{r,list:[]}); G.get(k).list.push(r); });
  const link=r=>`<a class="ra-link" href="${raRegUrl(r.slug)}" target="_blank" rel="noopener">${_e(r.title)}</a>`;
  const body=[...G.values()].map(g=>{ const r=g.r, n=g.list.length;
    return `<li><div class="ra-cp-h">${raCompatChip(r.grade)}<b>${_e(r.format||'')}</b><span class="ra-sub">${n}건</span></div>`+
      `<ul>${raArr(r.why).map(w=>`<li>${_e(w)}</li>`).join('')}${raArr(r.fix).map(w=>`<li class="ra-cp-fix"><b>조치</b> ${_e(w)}</li>`).join('')}</ul>`+
      (n<=6?`<div class="ra-cp-n">${g.list.map(link).join(RA_VR)}</div>`:`<details class="ra-det"><summary>해당 ${_e(RA_ORG.reg_word)} ${n}건 보기</summary><div class="ra-cp-n">${g.list.map(link).join(RA_VR)}</div></details>`)+`</li>`; }).join('');
  return `<details class="ra-det ra-cp"${open} ontoggle="RA.regs.cp=this.open;_raSave()"><summary>${raIc('info')}원본 형식 확인 <b>${rows.length}</b>건 <span class="ra-sub">${c.low?`호환 낮음 ${c.low}`:''}${c.low&&c.mid?RA_VR:''}${c.mid?`호환 보통 ${c.mid}`:''}${RA_VR}이유와 조치 방법 보기</span></summary>`+
    `<p class="ra-sub">원본 파일 형식에 따라 본문을 읽어 들이는 정확도가 다릅니다. ‘낮음’은 검색·개정에 쓰이지 못하고, ‘보통’은 쓸 수 있지만 개정문·대비표를 원본과 대조해야 합니다.</p>`+
    `<ul class="ra-cp-l">${body}</ul>`+
    (raOrgId()?'':`<div class="ra-row"><a class="svc-btn ghost sm" href="/upload" target="_blank" rel="noopener">${raIc('enact')}다시 올리기</a></div>`)+`</details>`;
}
// 개정 화면: 고른 내규가 ‘보통·낮음’이면 결과를 원본과 대조하라고 알린다
function raAmendCompat(){ const A=RA.amend; if(!A||A.src==='paste'||!A.slug) return '';
  const c=(_raCatalog||[]).find(r=>r.slug===A.slug); if(!c||!c.compat||c.compat==='high') return '';
  if(!_raCompat){ raCompatLoad(); }
  const r=_raCompat&&raArr(_raCompat.rows).find(x=>x.slug===A.slug);
  return `<div class="ra-note ra-note-i" role="note">${raIc('info')}<span>${raCompatChip(c.compat)} ${_e(r&&r.why&&r.why[0]?r.why[0]:'이 내규는 원본 형식 때문에 본문이 원본과 다를 수 있습니다.')} ${r&&r.can&&!r.can.amend?'조문을 고르는 개정은 되지 않습니다 — ‘원문 붙여넣기’로 현행 조문을 넣어 개정하세요.':'개정문·신구조문대비표를 원본과 대조하세요.'}${r&&r.fix&&r.fix[0]?` <span class="ra-sub">${_e(r.fix[0])}</span>`:''}</span></div>`; }
function raRegsView(){
  if(!_raCatalog){ raCatalog().then(()=>{ if(RA.tab==='regs') raRerender('regs'); }); return `<div class="ra-wide">${raSpin(`${RA_ORG.reg_word} 목록을 불러오는 중…`)}</div>`; }
  const S=RA.regs=Object.assign({q:'',cat:'',sort:'name',open:'',view:'arts',art:''},RA.regs||{});
  if(!_raHealth&&!_raBusy.health&&!raRegsView._h){ raRegsView._h=1;            // 건강 등급은 뒤에서 조용히 불러와 덧붙인다
    raPost('/api/regagent/health',{law_info:(RA.health||{}).law||{}}).then(d=>{ if(d&&d.success&&!_raHealth){ _raHealth=d; if(RA.tab==='regs') raRegsRedraw(); } }); }
  const cats={}; _raCatalog.forEach(r=>{ const c=RA_CAT_ORDER.includes(r.category)?r.category:'기타'; cats[c]=(cats[c]||0)+1; });
  const catBtn=(c,n)=>`<button class="ra-chip btn${S.cat===c?' on':''}" aria-pressed="${S.cat===c}" onclick="raRegsSet('cat','${_a(c)}')">${_e(c||'전체')} <b>${n}</b></button>`;
  const bar=`<div class="ra-regs-bar"><input class="ra-in" id="raRegsQ" type="search" aria-label="${_e(RA_ORG.reg_word)} 찾기" placeholder="${_e(RA_ORG.reg_word)}명 또는 조문 낱말 (예: 출장비, 겸직)" value="${_e(S.q)}" oninput="raRegsQ(this.value)">`+
    `<select class="ra-in sm" aria-label="정렬" onchange="raRegsSet('sort',this.value)">${[['name','이름순'],['new','최근 개정순'],['old','오래된 개정순'],['size','조문 많은 순']].map(([v,l])=>`<option value="${v}" ${S.sort===v?'selected':''}>${l}</option>`).join('')}</select>`+
    `<a class="svc-btn ghost sm" href="/upload" target="_blank" rel="noopener">${raIc('enact')}${_e(RA_ORG.reg_word)} 등록</a></div>`+
    `<div class="ra-regs-cats">${catBtn('',_raCatalog.length)}${[...RA_CAT_ORDER,'기타'].filter(c=>cats[c]).map(c=>catBtn(c,cats[c])).join('')}</div>`;
  return `<div class="ra-wide">${raSec(1,`등록된 ${_e(RA_ORG.reg_word)}`,raTip('이름으로 바로 거르고, 두 글자 이상이면 조 제목·본문에 그 낱말이 나오는 내규도 함께 찾습니다.'),bar+`<div id="raRegsCp">${raCompatBox()}</div><div id="raRegsList">${raRegsListView()}</div>`)}</div>`;
}
function raRegsListView(){
  const S=RA.regs, q=S.q.replace(/\s+/g,''); const H=_raHealth&&_raHealth.rows?Object.fromEntries(_raHealth.rows.map(r=>[r.slug,r])):{};
  const hits=_raRegHits&&_raRegHits.q===S.q?Object.fromEntries(_raRegHits.regs.map(x=>[x.slug,x])):{};
  let list=_raCatalog.filter(r=>(!S.cat||(RA_CAT_ORDER.includes(r.category)?r.category:'기타')===S.cat)&&(!q||r.title.replace(/\s+/g,'').includes(q)||hits[r.slug]));
  const by={name:(a,b)=>a.title.localeCompare(b.title,'ko'),new:(a,b)=>(b.rev_date||'').localeCompare(a.rev_date||''),old:(a,b)=>(a.rev_date||'9').localeCompare(b.rev_date||'9'),size:(a,b)=>b.live-a.live}[S.sort]||null;
  list=list.slice().sort((a,b)=>{ const ta=q&&a.title.replace(/\s+/g,'').includes(q)?0:1, tb=q&&b.title.replace(/\s+/g,'').includes(q)?0:1; return ta-tb||(by?by(a,b):0); });   // 이름이 맞는 것 먼저
  const pend=q.length>=2&&!(_raRegHits&&_raRegHits.q===S.q)?`<span class="ra-hint">조문 내용 찾는 중…</span>`:'';
  if(pend) setTimeout(raRegsFetch,0);
  if(!list.length) return `<div class="ra-empty sm">${raIc('search')}${q?(pend?`“${_e(S.q)}”${raEul(S.q)} 조문 내용에서 찾는 중…`:`“${_e(S.q)}”${raEul(S.q)} 찾지 못했습니다.`):`등록된 ${_e(RA_ORG.reg_word)}가 없습니다.`}</div>`;
  return `<div class="ra-meta" aria-live="polite">${list.length}건${pend}</div><ul class="ra-regs">`+list.map(r=>{ const h=H[r.slug], x=hits[r.slug], open=S.open===r.slug;
    return `<li class="${open?'on':''}"><div class="ra-regs-r"><span class="ra-regs-cat">${_e(r.category||'기타')}</span>`+
      `<div class="ra-regs-t"><a class="ra-link" href="${raRegUrl(r.slug)}" target="_blank" rel="noopener"><b>${_e(r.title)}</b></a>`+
      `<div class="ra-sub">${_e(r.revision||'')}${RA_VR}<span class="ra-nw">${r.live}개 조${h?`${RA_VR}<span class="ra-gr g-${RA_GRADE[h.grade][1]}" title="건강 점수 ${raScoreTxt(h)}점">${h.grade}</span>`:''}</span>${r.compat==='low'?' '+raCompatChip(r.compat):''}</div>`+
      (x&&x.first?`<ul class="ra-regs-hits">${raArr(x.arts||[x.first]).slice(0,3).map(t=>`<li><button class="ra-link" onclick="raRegsShowArt('${_a(r.slug)}','${_a(t.no)}')">${_e(raLbl(t.no))}${t.title?`(${_e(t.title)})`:''}</button> ${raMark(t.snip,S.q)}</li>`).join('')}</ul><div class="ra-hint">${x.hits}곳${(x.n_arts||0)>3?`${RA_VR}맞는 조문 ${x.n_arts}개 중 3개`:''}</div>`:'')+`</div>`+
      `<div class="ra-regs-a"><button class="ra-link" aria-expanded="${open&&S.view!=='rel'}" onclick="raRegsOpen('${_a(r.slug)}','arts')">조문 ${open&&S.view!=='rel'?'접기':'보기'}</button>`+
      `<button class="ra-link" aria-expanded="${open&&S.view==='rel'}" onclick="raRegsOpen('${_a(r.slug)}','rel')">관계·법령</button>`+
      `<button class="svc-btn sm" onclick="raRegsAmendArt('${_a(r.slug)}','${_a(r.title)}','')">${raIc('amend')}개정</button>`+
      `<button class="ra-link" onclick="raHealthCheckOne('${_a(r.title)}')">점검</button>`+
      `<button class="ra-link" onclick="raRegsGraph('${_a(r.slug)}')">인용 관계</button></div></div>`+
      (open?`<div class="ra-regs-arts" id="raRegArts">${S.view==='rel'?raRegRelView(r):raRegArtsView(r)}</div>`:'')+`</li>`; }).join('')+`</ul>`;
}
function raMark(t,q){ const s=_e(t||''); const k=_e(String(q||'').trim()); return k.length>=2?s.split(k).join(`<mark>${k}</mark>`):s; }
function raRegArtsView(r){
  const d=_raRegArts[r.slug]; if(!d){ raRegLoadArts(r.slug); return raSpin('조문 불러오는 중…'); }
  if(!d.success) return raErr(d.error||'조문을 불러오지 못했습니다.');
  let chap=''; const out=[];
  d.articles.forEach(a=>{ if(a.chapter&&a.chapter!==chap){ chap=a.chapter; out.push(`<li class="ra-regs-ch">${_e(chap)}</li>`); }
    const on=RA.regs.art===a.no;
    out.push(`<li class="${a.deleted?'del':''}${on?' on':''}"><button class="ra-link" ${a.deleted?'disabled':''} aria-expanded="${on}" onclick="raRegsShowArt('${_a(r.slug)}','${_a(a.no)}')">${_e(raLbl(a.no))}</button> ${_e(a.deleted?'삭제':a.title||'')}</li>`); });
  const cur=RA.regs.art&&d.articles.find(a=>a.no===RA.regs.art);
  return (cur?raRegArtBody(r,cur):'')+`<ul class="ra-regs-al">${out.join('')}</ul>`+(d.has_appendix?`<div class="ra-meta">별표·서식이 있습니다 — 원문에서 확인하세요.</div>`:'')+
    `<div class="ra-hint">조 번호를 누르면 조문 내용을 바로 봅니다.</div>`;
}
async function raRegLoadArts(slug){
  if(_raRegArts[slug]===0) return; _raRegArts[slug]=0;
  const d=await raGet('/api/regagent/articles?slug='+encodeURIComponent(slug)); _raRegArts[slug]=d;
  const el=document.getElementById('raRegArts'); const r=(_raCatalog||[]).find(x=>x.slug===slug); if(el&&r&&RA.regs.open===slug) el.innerHTML=raRegArtsView(r);
}
function raRegsSet(k,v){ RA.regs[k]=(k==='cat'&&RA.regs.cat===v)?'':v; _raSave(); raRegsRedraw(); }
// 다시 그린 뒤에도 키보드 위치를 잃지 않게: 누른 버튼(onclick이 같은 것)에 초점을 되돌린다
function raKeepFocus(draw, fallback){
  const a=document.activeElement, k=a&&a!==document.body&&a.getAttribute&&a.getAttribute('onclick');
  draw();
  if(!k||document.activeElement&&document.activeElement!==document.body) return;
  const b=[...document.querySelectorAll('[onclick]')].find(x=>x.getAttribute('onclick')===k)||(fallback&&document.querySelector(fallback));
  if(b) b.focus({preventScroll:true});
}
function raRegsRedraw(){ const el=document.getElementById('raRegsList'), cp=document.getElementById('raRegsCp'); if(cp&&!cp.firstChild) cp.innerHTML=raCompatBox(); raKeepFocus(()=>{ if(el) el.innerHTML=raRegsListView(); else raRerender('regs'); });
  document.querySelectorAll('.ra-regs-cats .ra-chip').forEach(b=>{ const c=(b.getAttribute('onclick')||'').match(/'([^']*)'\)$/); const on=!!c&&c[1]===RA.regs.cat; b.classList.toggle('on',on); b.setAttribute('aria-pressed',on); }); }
function raRegsQ(v){
  RA.regs.q=v; _raSave(); raRegsFetch(); raRegsRedraw();           // 이름 거르기는 바로(입력란은 그대로 둔다)
}
// 조문 내용 찾기(뒤에서). 새로 고침·관계 칩으로 검색어가 바뀐 경우에도 목록을 그릴 때 불러 “찾는 중…”에 멈추지 않게 한다
function raRegsFetch(){
  const q=String(RA.regs.q||'').trim(); if(q.replace(/\s+/g,'').length<2){ clearTimeout(raRegsFetch._t); raRegsFetch._q=''; _raRegHits=null; return; }
  if(raRegsFetch._q===q||(_raRegHits&&_raRegHits.q===RA.regs.q)) return;
  clearTimeout(raRegsFetch._t); raRegsFetch._q=q;
  raRegsFetch._t=setTimeout(async()=>{ const d=await raGet('/api/regagent/regs/search?q='+encodeURIComponent(q));
    if(raRegsFetch._q===q) raRegsFetch._q=''; if(RA.regs.q.trim()!==q) return;
    _raRegHits={q:RA.regs.q,regs:d&&d.success?d.regs:[]}; raRegsRedraw(); },300);
}
function raRegsOpen(slug, view){ const S=RA.regs; view=view||'arts'; if(S.open===slug&&(S.view||'arts')===view) S.open=''; else { S.open=slug; S.view=view; } S.art=''; _raSave(); raRegsRedraw(); }
function raRegsShowArt(slug, no){ const S=RA.regs; if(S.open!==slug||S.view==='rel'){ S.open=slug; S.view='arts'; } S.art=S.art===no?'':no; _raSave(); raRegsRedraw();
  const el=document.getElementById('raRegArtBody'); if(el) el.scrollIntoView({block:'nearest',behavior:'smooth'}); }
function raRegArtBody(r, a){
  const body=_e(a.body||'').replace(/\n/g,'<br>').replace(/([①-⑳㉑-㉟㊱-㊿])/g,'<br>$1').replace(/^<br>/,'');
  const q=String(RA.regs.q||'').trim();
  return `<div class="ra-regs-ab" id="raRegArtBody"><div class="ra-regs-abh"><b>${_e(raLbl(a.no))}${a.title?`(${_e(a.title)})`:''}</b>`+
    `<button class="svc-btn sm" onclick="raRegsAmendArt('${_a(r.slug)}','${_a(r.title)}','${_a(a.no)}')">${raIc('amend')}이 조문 개정</button>`+
    `<button class="svc-btn sm${RA.regs.hist===r.slug+'|'+a.no?' yes':''}" onclick="raHistToggle('${_a(r.slug)}','${_a(a.no)}')">${raIc('ledger')}조문 연혁</button>`+
    `<button class="ra-link" onclick="raRegsShowArt('${_a(r.slug)}','${_a(a.no)}')">닫기</button></div><div class="ra-regs-abb">${q.length>=2?body.split(_e(q)).join(`<mark>${_e(q)}</mark>`):body}</div>`+
    (RA.regs.hist===r.slug+'|'+a.no?`<div class="ra-hist" id="raHist">${raHistView(r.slug,a.no)}</div>`:'')+`</div>`;
}
// 조문 연혁: 업로드로 바뀐 판마다 이 조문(현행부터). 판은 내규 등록 화면으로 개정본을 올릴 때 쌓인다
let _raHist={};
function raHistToggle(slug, no){ const k=slug+'|'+no; RA.regs.hist=RA.regs.hist===k?'':k; _raSave(); raRegsRedraw(); }
function raHistView(slug, no){
  const k=slug+'|'+no, d=_raHist[k];
  if(!d){ if(d!==0){ _raHist[k]=0; raGet('/api/regagent/history?slug='+encodeURIComponent(slug)+'&no='+encodeURIComponent(no)).then(x=>{ _raHist[k]=x&&x.success?x:{error:(x&&x.error)||'연혁을 불러오지 못했습니다'}; const el=document.getElementById('raHist'); if(el&&RA.regs.hist===k) el.innerHTML=raHistView(slug,no); }); } return raSpin('이전 판을 찾는 중…'); }
  if(d.error) return raErr(d.error);
  const rows=raArr(d.rows);
  if(rows.length<2) return `<div class="ra-hint">이 ${_e(RA_ORG.reg_word)}의 이전 판이 없습니다.${raOrgId()?'':' 내규 등록 화면으로 개정본을 올리면 판마다 쌓여 조문별로 비교할 수 있습니다.'}</div>`;
  const art=x=>({no, title:x.title, body:x.body});
  return `<ol class="ra-hist-l">`+rows.map((x,i)=>{ const prev=rows[i+1];
    const tag=!x.exists?'<span class="ra-chip">없음</span>':x.deleted?'<span class="ra-chip hi">삭제</span>':prev&&!prev.exists?'<span class="ra-chip warn">신설</span>':x.changed?'<span class="ra-chip warn">바뀜</span>':prev?'<span class="ra-chip">같음</span>':'<span class="ra-chip">가장 옛 판</span>';
    let diff='';
    if(prev&&x.exists&&prev.exists&&x.changed&&!x.deleted){ const c=raCmpCell(art(prev),art(x),true); diff=`<div class="ra-hist-d"><div><div class="ra-lab">이전 판</div>${c[0]}</div><div><div class="ra-lab">이 판</div>${c[1]}</div></div>`; }
    return `<li><div class="ra-hist-h"><b>${_e(x.label||'')}</b>${x.date?`<span class="ra-sub">${_e(x.date)}</span>`:''}${tag}</div>${diff}</li>`; }).join('')+`</ol>`;
}
// ── 관계·법령: 인용하는/인용받는 내규, 인용 법령(법제처 바로가기·관련 법령), 준용·피준용 ──
let _raRel={}, _raLawRel={};
// 법령 바로가기는 서버(/api/law/go)를 거친다 — 행정규칙(훈령·예규·고시)은 법제처 주소가 /행정규칙/… 이라 서버가 종류를 확인해 보낸다
function raLawUrl(name, art){ const a=String(art||'').replace(/\s+/g,'').match(/^제\d+조(?:의\d+)?/);
  const u='/api/law/go?name='+encodeURIComponent(String(name).trim())+(a?'&art='+encodeURIComponent(a[0]):'');
  return typeof raApi==='function'?raApi(u):u; }
function raLawLink(name, art){ return `<a class="ra-link" href="${raLawUrl(name,art)}" target="_blank" rel="noopener" title="국가법령정보센터에서 보기">「${_e(name)}」${art?' '+_e(art):''}</a>`; }
function raRegRelView(r){
  const d=_raRel[r.slug]; if(!d){ if(d!==0){ _raRel[r.slug]=0; raGet('/api/regagent/relations?slug='+encodeURIComponent(r.slug)).then(x=>{ _raRel[r.slug]=x; if(RA.regs.open===r.slug) raRegsRedraw(); }); } return raSpin('관계를 찾는 중…'); }
  if(!d.success) return raErr(d.error||'관계를 찾지 못했습니다.');
  const regChip=x=>`<button class="ra-chip btn" onclick="raRegsGo('${_a(x.slug||'')}','${_a(x.title||x.reg)}')">「${_e(x.title||x.reg)}」${x.n>1?` ${x.n}곳`:''}</button>`;
  const sec=(t,h,tip)=>`<div class="ra-rel-s"><div class="ra-rel-h">${t}${tip?' '+raTip(tip):''}</div>${h}</div>`;
  const none=t=>`<span class="ra-mu">${t}</span>`;
  const jun=raArr(d.jun).map(j=>`<li><b>${_e(raLbl(j.no))}${j.title?`(${_e(j.title)})`:''}</b> → ${j.targets.map(t=>t.kind==='law'||t.kind==='other'?raLawLink(t.name,(t.arts||[])[0])+(t.arts.length>1?` 외 ${t.arts.length-1}`:''):t.kind==='self'?`이 ${_e(RA_ORG.reg_word)} ${_e((t.arts||[]).join(', '))}`:`<button class="ra-link" onclick="raRegsGo('','${_a(t.name)}')">「${_e(t.name)}」</button> ${_e((t.arts||[]).join(', '))}`).join(', ')}<div class="ra-snip">${_e(j.text)}</div></li>`).join('');
  const junBy=raArr(d.jun_by).map(x=>`<li><button class="ra-link" onclick="raRegsGo('${_a(x.slug)}','${_a(x.reg)}')">「${_e(x.reg)}」 ${_e(raLbl(x.no))}</button>${x.arts.length?` (${_e(x.arts.join(', '))})`:''}<div class="ra-snip">${_e(x.text)}</div></li>`).join('');
  const laws=raArr(d.laws).map(l=>`<li>${raLawLink(l.name)} ${l.jun?'<span class="ra-chip warn">준용</span>':''}<span class="ra-hint">${l.count}곳</span>`+
    `<button class="ra-link" onclick="raLawRelOpen('${_a(l.name)}')">관련 법령</button>${raTabOk('upper')?`<button class="ra-link" onclick="raHealthUpper('${_a(l.name)}')">개정 영향</button>`:''}<div class="ra-lawrel" data-law="${_e(l.name)}">${_raLawRel[l.name]?raLawRelView(l.name):''}</div></li>`).join('');
  return `<div class="ra-rel">`+
    sec(`이 ${_e(RA_ORG.reg_word)}가 인용하는 ${_e(RA_ORG.reg_word)}`,d.cites.length?d.cites.map(regChip).join(''):none('없음'))+
    sec(`이 ${_e(RA_ORG.reg_word)}를 인용하는 ${_e(RA_ORG.reg_word)}`,d.cited_by.length?d.cited_by.map(regChip).join(''):none('없음'),'이 내규를 고치거나 이름을 바꾸면 함께 정비해야 할 수 있습니다.')+
    sec('인용 법령',laws?`<ul class="ra-rel-l">${laws}</ul>`:none('없음'),'법령명을 누르면 국가법령정보센터에서 열립니다. “관련 법령”은 상·하위법과 준용·피준용 관계를 법제처에서 가져옵니다.')+
    sec('준용하는 법령·내규',jun?`<ul class="ra-rel-l">${jun}</ul>`:none('없음'),'“…을 준용한다”로 다른 법령·내규를 끌어다 쓰는 조문 — 그 법령이 바뀌면 이 내규도 영향을 받습니다.')+
    sec(`이 ${_e(RA_ORG.reg_word)}를 준용하는 ${_e(RA_ORG.reg_word)}(피준용)`,junBy?`<ul class="ra-rel-l">${junBy}</ul>`:none('없음'),'이 내규를 고치면 준용하는 내규에도 그대로 적용됩니다.')+
    (raArr(d.broken).length?sec('현행 목록에 없는 내규명 인용',d.broken.map(b=>`<span class="ra-chip warn">「${_e(b.name)}」${b.near?` → 「${_e(b.near)}」?`:''}</span>`).join('')):'')+`</div>`;
}
function raRegsGo(slug, title){
  const r=(_raCatalog||[]).find(x=>(slug&&x.slug===slug)||x.title===title); if(!r){ _toast(`「${title}」${raEul(title)} 내규 목록에서 찾지 못했습니다.`); return; }
  Object.assign(RA.regs,{q:r.title,cat:'',open:r.slug,view:'arts',art:''}); _raRegHits=null; _raSave(); raRerender('regs');
}
async function raLawRelOpen(name){
  if(_raLawRel[name]&&_raLawRel[name]!==0){ delete _raLawRel[name]; raLawRelDraw(name); return; }
  _raLawRel[name]=0; raLawRelDraw(name);
  const [rel,us]=await Promise.all([raGet('/api/law/related?name='+encodeURIComponent(name)), raGet('/api/regagent/law-users?law='+encodeURIComponent(name))]);
  _raLawRel[name]={rel,us}; raLawRelDraw(name);
}
function raLawRelDraw(name){ document.querySelectorAll('.ra-lawrel').forEach(el=>{ if(el.dataset.law===name) el.innerHTML=_raLawRel[name]===undefined?'':raLawRelView(name); }); }
function raLawRelView(name){
  const v=_raLawRel[name]; if(v===0) return raSpin('법제처에서 관련 법령을 찾는 중…'); if(!v) return '';
  const rel=v.rel||{}, us=v.us||{};
  const groups={}; raArr(rel.items).forEach(x=>{ (groups[x.rel]=groups[x.rel]||[]).push(x); });
  const order=['상위법','하위법','하위법(추정)','위임','준용','피준용','인용','관련법령'];
  const g=Object.keys(groups).sort((a,b)=>(order.indexOf(a)+99)%99-(order.indexOf(b)+99)%99);
  const lawRows=rel.success?g.map(k=>`<div class="ra-lr-g"><span class="ra-chip">${_e(k)}</span>${groups[k].slice(0,20).map(x=>`${raLawLink(x.name)}${raTabOk('upper')?`<button class="ra-link" title="이 법령이 바뀌면 영향받는 우리 내규 찾기" onclick="raHealthUpper('${_a(x.name)}')">영향</button>`:''}`).join(' ')}</div>`).join('')+
      (raArr(rel.source).includes('guess')?`<div class="ra-hint">법제처 체계도를 받지 못해 하위법 이름을 추정했습니다.</div>`:'')
    :`<div class="ra-hint">${_e(rel.error||'법제처 관련 법령을 가져오지 못했습니다.')}</div>`;
  const ours=raArr(us.jun).length?`<div class="ra-lr-g"><span class="ra-chip warn">우리 내규가 준용</span>${us.jun.map(x=>`<button class="ra-link" onclick="raRegsGo('${_a(x.slug)}','${_a(x.reg)}')">「${_e(x.reg)}」 ${_e(raLbl(x.no))}</button>`).join(' ')}</div>`:'';
  const cite=raArr(us.cite).length?`<div class="ra-lr-g"><span class="ra-chip">우리 내규가 인용</span>${us.cite.slice(0,12).map(x=>`<button class="ra-link" onclick="raRegsGo('${_a(x.slug)}','${_a(x.reg)}')">「${_e(x.reg)}」</button>`).join(' ')}${us.cite.length>12?` 외 ${us.cite.length-12}개`:''}</div>`:'';
  return `<div class="ra-lr">${lawRows}${ours}${cite}</div>`;
}
function raRegsAmendArt(slug,title,no){
  const m=raAmendWorkMsg(); if(RA.amend.slug!==slug&&m&&!confirm(m)) return;
  raAmendStart(slug,title,no?{sel:[no]}:{});
}
function raRegsGraph(slug){ RA.graph=RA.graph||{}; RA.graph.sel=slug; _raSave(); raTab('graph'); }
// ── 건강검진 문제 펼쳐 보기 → 고른 문제로 개정 작업 ──
const RA_HCODE={ref:'없는 조문 인용',xref:'다른 내규의 없는·삭제된 조문 인용',deleg:'시행세칙 위임 확인',dup:'조 번호 중복',order:'조 번호 순서 오류',regname:'현행 목록에 없는 내규명 인용',stale:'옛 기관명·직위',dupreg:'중복 등록 의심',conflict:'같은 문장 다른 수치',noparse:'조문을 읽지 못함',noart:'조 체계가 아닌 문서'};
function raHealthChips(r){
  const on=(RA.health.open||{})[r.slug];
  const chip=(code,label,tone)=>`<button class="ra-chip btn${tone?' '+tone:''}${on===code?' on':''}" aria-expanded="${on===code}" onclick="raHealthOpen('${_a(r.slug)}','${code}')">${_e(label)}</button>`;
  return Object.entries(r.counts||{}).map(([c,n])=>chip(c,c==='noparse'||c==='noart'?RA_HCODE[c]:`${RA_HCODE[c]||c} ${n}건`,['ref','xref','dup','order','noparse'].includes(c)?'hi':c==='noart'?'':'warn')).join('')+
    (r.age>=2?chip('age',`개정 후 ${r.age}년 경과`,''):'')+
    (raArr(r.stale_laws).length?chip('law',`내규 개정 뒤 시행된 ${r.stale_laws.some(l=>l.kind==='rule')?'상위법·행정규칙':'상위법'} ${r.stale_laws.length}건`,'warn'):'')+
    (raArr(r.unfound).length?chip('unfound',`법제처에서 못 찾은 법령·규칙 ${r.unfound.length}건`,''):'');
}
function raHealthRow(slug){ return ((_raHealth&&_raHealth.rows)||[]).find(x=>x.slug===slug); }
function raHealthOpen(slug, code){
  const H=RA.health; H.open=H.open||{};
  H.open[slug]=(H.open[slug]===code)?'':code;                 // 같은 칩을 다시 누르면 닫는다
  if(!H.open[slug]) delete H.open[slug];
  _raSave(); const y=window.scrollY; raKeepFocus(()=>raRerender('health'), `button.ra-chip.btn[onclick*="raHealthOpen('${slug.replace(/["\\]/g,'')}'"]`); window.scrollTo(0,y);
  const el=document.getElementById('raHd-'+slug); if(el&&H.open[slug]){ const f=el.querySelector('input,button'); if(f) f.focus({preventScroll:true}); }
}
function raHealthPick(slug, i, on){ const H=RA.health; H.pick=H.pick||{}; H.pick[slug]=H.pick[slug]||{}; H.pick[slug][i]=on; _raSave(); const r=raHealthRow(slug); if(!r) return; const code=(H.open||{})[slug]||'all'; const n=raHealthPicked(r).filter(x=>code==='all'||x.code===code).length;
  document.querySelectorAll('[data-hgo]').forEach(b=>{ if(b.dataset.hgo===slug) b.lastChild.textContent=`고른 ${n}건으로 개정 작업`; });
  document.querySelectorAll('.ra-hdet input[type=checkbox]').forEach(c=>{ const m=(c.getAttribute('onchange')||'').match(/raHealthPick\('([^']*)',(\d+)/); if(m&&m[1]===slug&&+m[2]===i) c.checked=on; }); }
function raHealthPickAll(slug, on){
  const r=raHealthRow(slug); if(!r) return; const code=(RA.health.open||{})[slug]||'all';
  raArr(r.issues).forEach((x,i)=>{ if(raHealthCanAmend(r,x)&&(code==='all'||x.code===code)) raHealthPick(slug,i,on); });
  const b=document.querySelector('.ra-hpick-all'); if(b) b.innerHTML=raAllNone(`raHealthPickAll('${_a(slug)}',true)`,`raHealthPickAll('${_a(slug)}',false)`,on?1:0);
}
const raHealthCanAmend=(r,x)=>raHealthScored(r)&&!['dupreg','noparse','noart'].includes(x.code);
function raHealthPicked(r){ const p=((RA.health.pick||{})[r.slug])||{}; return raArr(r.issues).filter((x,i)=>p[i]!==false&&raHealthCanAmend(r,x)); }
function raHealthDetail(r){
  const code=(RA.health.open||{})[r.slug]; if(!code) return '';
  const iss=raArr(r.issues), p=((RA.health.pick||{})[r.slug])||{};
  const mark=(t,term)=>{ const s=_e(t||''); return term?s.split(_e(term)).join(`<mark>${_e(term)}</mark>`):s; };
  const rows=iss.map((x,i)=>({x,i})).filter(({x})=>code==='all'||x.code===code);
  let h='';
  const pickRows=rows.filter(({x})=>raHealthCanAmend(r,x));
  if(pickRows.length>1) h+=`<div class="ra-row ra-hpick-all">`+raAllNone(`raHealthPickAll('${_a(r.slug)}',true)`,`raHealthPickAll('${_a(r.slug)}',false)`,pickRows.filter(({i})=>p[i]!==false).length)+`</div>`;
  if(rows.length) h+=`<ul class="ra-hlist">`+rows.map(({x,i})=>`<li>${!raHealthCanAmend(r,x)?'':`<label class="ra-hpick"><input type="checkbox" ${p[i]!==false?'checked':''} onchange="raHealthPick('${_a(r.slug)}',${i},this.checked)" aria-label="${_e(raLbl(x.no))} 문제를 개정 작업에 넣기"></label>`}<div>`+
      `<div class="ra-hl-h"><span class="ra-chip ${['ref','xref','dup','order'].includes(x.code)?'hi':'warn'}">${_e(RA_HCODE[x.code]||x.code)}</span>${x.no?`<b>${_e(raLbl(x.no))}${x.art_title?`(${_e(x.art_title)})`:''}</b>`:''}</div>`+
      `<div class="ra-hl-m">${_e(String(x.msg||'').replace(/^제\d+조(?:의\d+)?(?:의|에서|에)\s+/,'').replace(x.new?/\s*\(유사: [^)]*\)$/:/$^/,''))}</div>`+
      (x.snip?`<div class="ra-snip">${mark(x.snip,x.term)}</div>`:'')+
      (x.code==='conflict'?`<div class="ra-hl-fix">${raIc('doc')}<a class="ra-link" href="${raRegUrl(x.other)}" target="_blank" rel="noopener">「${_e(x.other_title||'')}」 ${x.other_no==='별표'?'별표':_e(raLbl(x.other_no||''))}</a></div><div class="ra-cf-t">${_e(x.this_text||'')}</div><div class="ra-cf-t">${_e(x.other_text||'')}</div>`:'')+
      (x.code==='dupreg'&&x.other?`<div class="ra-hl-fix"><a class="ra-link" href="${raRegUrl(x.other)}" target="_blank" rel="noopener">겹치는 ${_e(RA_ORG.reg_word)} 원문</a> <a class="ra-link" href="/upload" target="_blank" rel="noopener">내규 등록에서 정리</a></div>`:'')+
      (x.new?`<div class="ra-hl-fix">${raIc('amend')}고칠 말: <s>${_e(x.term)}</s> → <b>${_e(x.new)}</b></div>`:raArr(x.cands).length?`<div class="ra-hl-fix">비슷한 현행 ${_e(RA_ORG.reg_word)}: ${x.cands.map(c=>'「'+_e(c)+'」').join(', ')}</div>`:'')+
      `</div></li>`).join('')+`</ul>`;
  if(code==='all'||code==='age') if(r.age>=2) h+=`<div class="ra-hl-x">${raIc('info')}<span>마지막 개정(${_e(r.revision)}) 뒤 ${r.age}년이 지났습니다. 조직·직위·상위법 변경이 반영됐는지 전체를 점검하세요.</span><button class="ra-link" onclick="raHealthCheckOne('${_a(r.title)}')">이 ${_e(RA_ORG.reg_word)} 전체 점검</button></div>`;
  if(code==='all'||code==='law') raArr(r.stale_laws).forEach(l=>{ h+=`<div class="ra-hl-x">${raIc('upper')}<span>「${_e(l.law)}」${l.kind==='rule'?' <span class="ra-chip">행정규칙</span>':''} ${l.ef.slice(0,4)}. ${+l.ef.slice(4,6)}. ${+l.ef.slice(6)}. 시행 — 이 ${_e(RA_ORG.reg_word)}보다 나중입니다.</span>${raTabOk('upper')?`<button class="ra-link" onclick="raHealthUpper('${_a(l.law)}')">영향 조문 찾기</button>`:''}</div>`; });
  if((code==='all'||code==='unfound')&&raArr(r.unfound).length) h+=`<div class="ra-hl-x">${raIc('info')}<span>법제처에서 찾지 못해 최신성을 확인하지 못한 이름: ${r.unfound.map(n=>'「'+_e(n)+'」').join(', ')}. 약칭·옛 이름·끊긴 띄어쓰기면 조문의 법령명을 정식 명칭으로 고치세요.</span></div>`;
  if(!h) h=`<div class="ra-meta">이 항목은 따로 볼 세부 내용이 없습니다.</div>`;
  const n=raHealthPicked(r).filter(x=>code==='all'||x.code===code).length;
  return h+`<div class="ra-row ra-hgo">`+(pickRows.length?`<button class="svc-btn yes sm" data-hgo="${_a(r.slug)}" onclick="raHealthToAmend('${_a(r.slug)}')">${raIc('amend')}고른 ${n}건으로 개정 작업</button>`+
    (rows.some(({x})=>x.new)?`<span class="ra-hint">고칠 말이 정해진 곳은 수정안에 미리 바꿔 넣습니다.</span>`:''):(!raHealthScored(r)||rows.length||code==='unfound')?'':`<button class="svc-btn sm" onclick="raCheckToAmend('${_a(r.slug)}','${_a(r.title)}')">${raIc('amend')}개정 작업</button>`)+
    `<button class="ra-link" onclick="raHealthOpen('${_a(r.slug)}','${code}')">닫기</button></div>`;
}
function raHealthToAmend(slug){
  const r=raHealthRow(slug); if(!r) return;
  const code=(RA.health.open||{})[slug]||'all';
  const sel=raHealthPicked(r).filter(x=>code==='all'||x.code===code);
  if(!sel.length){ _toast('개정 작업에 넣을 문제를 하나 이상 고르세요.'); return; }
  const m=raAmendWorkMsg(); if(RA.amend.slug!==slug&&m&&!confirm(m)) return;
  const nos=[...new Set(sel.map(x=>raNormNo(x.no)).filter(Boolean))];
  const subs=sel.filter(x=>x.new&&x.term).map(x=>({no:raNormNo(x.no), old:x.term, new:x.new, word:!!x.word}));
  const what=sel.map(x=>x.new?`${raLbl(x.no)} “${x.term}”→“${x.new}”`:`${raLbl(x.no)} ${RA_HCODE[x.code]||x.code}`);
  const kinds=[...new Set(sel.map(x=>RA_HCODE[x.code]||x.code))];
  raAmendStart(slug, r.title, {sel:nos, force:true, fresh:RA.amend.slug!==slug, subs,
    intent:`건강검진 결과 정비: ${kinds.join('·')} (${what.slice(0,4).join(', ')}${what.length>4?` 외 ${what.length-4}건`:''})`,
    refText:'[건강검진에서 찾은 문제]\n'+sel.map(x=>`- ${x.msg}`+(x.snip?`\n  문맥: ${x.snip}`:'')).join('\n').slice(0,3000)});
  if(sel.some(x=>x.code==='dup'||x.code==='order')){                 // 조 번호 중복·순서는 AI 없이 번호 도구로 정리한다
    RA.amend.mvOpen=true; _raSave(); raRerender('amend');
    _toast('조 번호 중복·순서는 AI 없이 “조 번호 도구 → 빈 번호 메우기”나 이동으로 정리할 수 있습니다. 도구를 펼쳐 두었습니다.',7000);
  }
}
function raHealthCheckOne(title){ RA.check.reg=title; _raSave(); raTab('check'); setTimeout(()=>{ if(typeof raCheckOne==='function') raCheckOne(); },80); }
// 곧 시행되는 상위법: 시행일이 가까운 순, D-n, 인용하는 내규, 영향 조문 찾기
function raYmdDot(s){ s=String(s||''); return s.length===8?`${s.slice(0,4)}. ${+s.slice(4,6)}. ${+s.slice(6)}.`:''; }
function raDday(s, today){ const d=x=>Date.UTC(+x.slice(0,4),+x.slice(4,6)-1,+x.slice(6,8)); return Math.round((d(String(s))-d(String(today)))/864e5); }
function raUpcomingView(d, lawN){
  if(RA_ORG&&RA_ORG._law===false) return `<div class="ra-hint">법제처 Open API 아이디(LAW_OC)가 서버에 설정되지 않아 이 기능은 꺼져 있습니다. 관리자가 서버 환경변수 LAW_OC를 넣으면 켜집니다.</div>`;
  const U=raArr(d.upcoming);
  if(!lawN) return `<div class="ra-hint">아직 법제처에서 확인하지 않았습니다. 위 “상위법·행정규칙 최신성 확인”을 누르면 공포됐지만 시행 전인 법령도 함께 찾습니다.</div>`;
  const ats=Object.values(RA.health.law||{}).map(x=>x&&x.at).filter(Boolean), age=ats.length?Math.floor((Date.now()-Math.min(...ats))/864e5):0;
  const old=age>=7?`<div class="ra-stale">${raIc('info')}법제처 확인이 ${age}일 지났습니다. 새로 공포된 법령을 보려면 다시 확인하세요. <button class="ra-link" onclick="raHealthLaws()">다시 확인</button></div>`:'';
  if(!U.length) return old+`<div class="ra-ok">${raIc('tick')}180일 안에 시행되는 상위법·행정규칙 개정이 없습니다.</div>`;
  return old+`<div class="ra-tbl-w"><table class="ra-tbl ra-upc"><thead><tr><th>시행일</th><th>법령·행정규칙</th><th>공포·구분</th><th>인용하는 ${_e(RA_ORG.reg_word)}</th><th></th></tr></thead><tbody>`+
    U.map(u=>{ const n=raDday(u.ef,d.today), rs=raArr(u.regs);
      return `<tr><td class="num"><b class="${n<=30?'sl-warn':''}">D-${n}</b><div class="ra-sub">${raYmdDot(u.ef)}</div></td>`+
        `<td>${u.kind==='rule'?`「${_e(u.law)}」 <span class="ra-chip">행정규칙</span>`:raLawLink(u.law)}</td>`+
        `<td><span class="ra-sub">${u.anc?raYmdDot(u.anc)+' 공포':''}${u.type?`<br>${_e(u.type)}`:''}</span></td>`+
        `<td>${rs.slice(0,4).map(r=>`<a class="ra-link" href="${raRegUrl(r.slug)}" target="_blank" rel="noopener">${_e(r.title)}</a>`).join(', ')}${rs.length>4?` 외 ${rs.length-4}개`:''}</td>`+
        `<td>${raTabOk('upper')?`<button class="svc-btn sm" onclick="raHealthUpper('${_a(u.law)}')">${raIc('search')}영향 조문 찾기</button>`:''}</td></tr>`; }).join('')+`</tbody></table></div>`;
}
function raHealthUpper(law){ if(!raTabOk('upper')) return; Object.assign(RA.upper,{law,arts:'',old:'',neu:'',res:null}); _raSave(); raTab('upper'); setTimeout(()=>{ if(typeof raUpperRun==='function') raUpperRun(); },80); }
function raHealthJump(k){
  RA.health.f={q:'',g:'',k}; _raSave(); raRerender('health');
  const el=document.getElementById('raHealthResults'); if(!el) return;
  el.scrollIntoView({block:'start'}); el.querySelector('[aria-pressed=true]')?.focus({preventScroll:true});
}
function raHealthF(k,v){ const H=RA.health; H.f=H.f||{q:'',g:''}; H.f[k]=(k==='g'&&H.f.g===v)?'':v; _raSave();
  if(k==='q'){ clearTimeout(raHealthF._t); raHealthF._t=setTimeout(()=>{   // 입력란은 그대로 두고 표만 바꾼다(한글 조합 중 다시 그리면 글자가 겹친다)
      const tb=document.getElementById('raHealthTb'), n=document.getElementById('raHealthN'); if(!tb||!_raHealth) return;
      const rows=raHealthRows(_raHealth,H.f); tb.innerHTML=raHealthTbody(rows); if(n) n.textContent=`${rows.length} / ${_raHealth.rows.length}건`; },200); }
  else { const y=window.scrollY, focus=document.activeElement; const selector=focus&&focus.getAttribute('onclick');
    raRerender('health'); window.scrollTo(0,y);
    if(selector) [...document.querySelectorAll('#raHealth button[onclick]')].find(b=>b.getAttribute('onclick')===selector)?.focus({preventScroll:true}); } }

// ══════════════════════════════════════════════════════════════════════════
// 일괄 정비 — 기관명·직위·부서명·내규명이 바뀌면 모든 내규에서 찾아 바꾸고(조사 교정),
// 내규별 개정문·“다른 내규의 개정” 부칙·통합 신구조문대비표를 만든다
// ══════════════════════════════════════════════════════════════════════════
function raBulkView(){
  const U=RA.bulk;
  const form=`<div class="ra-grid2"><label class="ra-f"><span>바뀌기 전 용어</span>${raIn('bulk.old',U.old,'예) 경영지원팀 · 이사장 · 위임전결규정')}</label>`+
    `<label class="ra-f"><span>바뀐 뒤 용어</span>${raIn('bulk.neu',U.neu,'예) 경영관리팀 · 원장 · 위임전결규칙')}</label></div>`+
    `<div class="ra-row"><label class="ra-chk"><input type="checkbox" ${U.whole!==false?'checked':''} onchange="raSet('bulk.whole',this.checked)"> 낱말 단위로만</label>${raTip('다른 낱말의 일부는 제외 — 예: “원장”을 바꿀 때 “부원장”은 그대로')}</div>`+
    `<label class="ra-f" style="margin-top:8px"><span>정비 사유 ${raTip('개정 이유서에 들어갑니다')}</span>${raTa('bulk.reason',U.reason,'예) 「직제규정」 개정(2026. 1. 1.)으로 부서 명칭이 바뀜에 따라 관련 내규를 일괄 정비하려는 것임.',2)}</label>`+
    (U.only&&U.only.length?`<div class="ra-row"><button class="ra-chip btn" onclick="RA.bulk.only=null;_raSave();raRerender('bulk')" title="범위를 풀고 모든 ${_e(RA_ORG.reg_word)}에서 찾습니다">찾는 범위: 인용 관계에서 고른 ${U.only.length}개 ${_e(RA_ORG.reg_word)} ${raIc('x')}</button></div>`:'')+
    `<div class="ra-row"><button class="svc-btn yes" onclick="raBulkRun()">${raIc('search')}영향 내규 찾기</button>${raTip(`직제 개편·기관명 변경·내규명 변경 때 모든 ${_e(RA_ORG.reg_word)}를 한 번에 정비합니다. 뒤따르는 조사(은/는·이/가·을/를·으로/로)도 맞춰 고칩니다.`)}</div>`;
  return `<div class="ra-wide">${raSec(1,'바뀐 용어·명칭','',form)}${raSec(2,'정비 대상',raTip('체크한 내규만 문서에 넣습니다'),`<div id="raBulk">${raBulkResView()}</div>`)}`+
    (U.res&&U.res.regs.length?raSec(3,'문서 세트','',raBulkDocsView(),'raSecDocs'):'')+`</div>`;
}
function raBulkRun(){ return raOnce('bulk', _raBulkRun); }
async function _raBulkRun(){
  const U=RA.bulk; if(!U.old.trim()||!U.neu.trim()){ _toast('바뀌기 전·후 용어를 입력하세요.'); return; }
  const box=document.getElementById('raBulk'); if(box) box.innerHTML=raSpin(`모든 ${RA_ORG.reg_word}에서 찾는 중…`);
  const d=await raPost('/api/regagent/bulk',{old:U.old, new:U.neu, whole:U.whole!==false, ...(U.only&&U.only.length?{slugs:U.only}:{})});
  if(!d.success){ if(box) box.innerHTML=raErr(d.error||'검색 실패'); return; }
  const keep=U.resBig&&U.sel&&Object.keys(U.sel).length?U.sel:null;            // 새로 고침 뒤 다시 찾으면 고른 내규를 그대로
  U.res=d; U.resBig=false; U.sel={}; d.regs.forEach(g=>U.sel[g.slug]=keep&&g.slug in keep?keep[g.slug]:true); U.docTab=U.docTab||'amend'; _raSave(); raRerender('bulk');
}
function raBulkSel(slug,on){ RA.bulk.sel[slug]=on; _raSave(); raBulkDocsRedraw(); }
function raBulkSelAll(on){ const R=RA.bulk.res; (R?R.regs.map(g=>g.slug):Object.keys(RA.bulk.sel)).forEach(k=>RA.bulk.sel[k]=on); _raSave(); document.querySelectorAll('.ra-detg .ra-bulk-i>input[type=checkbox]').forEach(x=>{ x.checked=on; });
  const b=document.getElementById('raBulkAllNone'); if(b) b.innerHTML=raAllNone('raBulkSelAll(true)','raBulkSelAll(false)',on?1:0); raBulkDocsRedraw(); }
function raBulkDocsRedraw(){ const b=document.querySelector('#raSecDocs .ra-sec-b'); if(b) b.innerHTML=raBulkDocsView(); else raRerender('bulk'); }
function raBulkResView(){
  const R=RA.bulk.res; if(!R) return RA.bulk.resBig&&RA.bulk.old?`<div class="ra-empty sm">${raIc('bulk')}지난 결과는 커서 브라우저에 저장하지 않았습니다. <button class="svc-btn sm" onclick="raBulkRun()">다시 찾기</button></div>`:`<div class="ra-empty sm">${raIc('bulk')}용어를 넣고 “영향 내규 찾기”</div>`;
  if(!R.regs.length) return `<div class="ra-ok">“${_e(R.old)}”${raEul(R.old)} 쓰는 ${_e(RA_ORG.reg_word)} 조문이 없습니다.</div>`;
  const sel=RA.bulk.sel||{};
  const nsel=R.regs.filter(g=>sel[g.slug]).length;
  return `<div class="ra-split"><div><div class="ra-swap"><span class="ra-swap-o">${_e(R.old)}</span>${raIc('arrow')}<span class="ra-swap-n">${_e(R.new)}</span></div>`+
    raStats([{v:R.reg_count,l:RA_ORG.reg_word,ic:'doc',tone:'acc'},{v:R.total,l:'곳 수정',ic:'amend',tone:'acc'},{v:nsel,l:'문서에 포함',ic:'check',tone:nsel?'ok':'n'}])+`</div><div>`+
    raBars(R.regs.slice(0,8).map(g=>({l:g.reg,n:g.count})),'곳','내규별 수정 위치 수')+(R.regs.length>8?`<div class="ra-meta">외 ${R.regs.length-8}개 ${_e(RA_ORG.reg_word)}</div>`:'')+`</div></div>`+
    `<div class="ra-row" id="raBulkAllNone">${raAllNone('raBulkSelAll(true)','raBulkSelAll(false)',nsel)}</div>`+
    `<div class="ra-detg">`+R.regs.map(g=>`<div class="ra-bulk-i"><input type="checkbox" aria-label="「${_e(g.reg)}」 문서에 포함" ${sel[g.slug]?'checked':''} onchange="raBulkSel('${_a(g.slug)}',this.checked)">`+
      `<details class="ra-det" ontoggle="raBulkOpen(this,'${_a(g.slug)}')"><summary><b>「${_e(g.reg)}」</b> <span class="ra-chip">${g.count}곳</span> <a class="ra-link" href="${raRegUrl(g.slug)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">원문</a></summary><div class="ra-bulk-b"></div></details></div>`).join('')+`</div>`;
}
// 내규별 수정 내용은 펼칠 때 그린다(내규가 많으면 한꺼번에 그리기 무겁다)
function raBulkOpen(el, slug){
  const b=el.querySelector('.ra-bulk-b'); if(!el.open||!b||b.childElementCount) return;
  const g=((RA.bulk.res||{}).regs||[]).find(x=>x.slug===slug); if(!g) return;
  b.innerHTML=`<div class="ra-note mono">${_e(g.amend_text).replace(/\n/g,'<br>')}</div>`+
    g.articles.map(a=>{ const [o,n]=raWordDiff(a.old_body,a.new_body); return `<div class="ra-fixrow"><b>${_e(raLbl(a.no))}(${_e(a.title)})</b> <span class="ra-sub">${_e(a.locs.join(', '))}</span><div class="ra-fixd"><div>${o.replace(/\n/g,'<br>')}</div><div>${n.replace(/\n/g,'<br>')}</div></div></div>`; }).join('')+
    raArr(g.appx).map(x=>{ const ls=raArr(x.lines).concat(x.new_head!==x.head?[[x.head,x.new_head]]:[]);       // 바뀐 줄만(서버가 보낸 [현행 줄, 바꾼 줄])
      const rows=ls.map(([a,b])=>{ const [o,n]=raWordDiff(a,b); return `<div class="ra-fixd"><div>${o}</div><div>${n}</div></div>`; }).join('');
      return `<div class="ra-fixrow"><b>${_e(x.id)}</b> <span class="ra-sub">별표·서식 ${x.count}곳 · 바뀐 줄만</span>${rows}</div>`; }).join('');
}
const RA_BULK_DOCS=[['amend','내규별 개정문'],['addenda','“다른 내규의 개정” 부칙'],['cmp','통합 신구조문대비표'],['reason','정비 이유서']];
function raBulkDocs(){
  const U=RA.bulk, R=U.res, regs=R.regs.filter(g=>U.sel[g.slug]).map(g=>({...g,reg:raPlainTitle(g.reg)}));   // 문서에는 분류번호를 뺀 이름으로
  // 내규별 개정문은 따로 떼어 써도 완결되게 제목·부칙(시행일)까지 갖춘다
  const amend=regs.map(g=>{ const k=raKind(g.reg).replace('시행세칙','세칙'); return `${g.reg} 일부개정(안)\n\n${g.amend_text}\n\n부    칙\n이 ${k}${raJosa(k)} 발령한 날부터 시행한다.`; }).join('\n\n\n');
  const addenda=`제○조(다른 ${RA_ORG.reg_word}의 개정) `+(regs.length===1?regs[0].amend_text:regs.map((g,i)=>`${RA_HANG[i]||(i+1)+'.'} ${g.amend_text.replace(/\n/g,'\n   ')}`).join('\n'));   // 별표 문장까지 모든 줄을 그 항 안으로
  const reason=[`${RA_ORG.reg_word} 일괄 정비 이유서`,'','1. 정비 이유',`  ${U.reason||`“${R.old}”${raJosa(R.old,['이','가'])} “${R.new}”${raRo(R.new)} 바뀜에 따라 이를 인용하는 ${RA_ORG.reg_word}를 일괄 정비하려는 것임.`}`,'',
    '2. 정비 대상',...regs.map((g,i)=>`  ${RA_GANA(i)}. 「${g.reg}」 ${[...g.articles.map(a=>raLbl(a.no)),...raArr(g.appx).map(x=>x.id)].join(', ')} (${g.count}곳)`),'',
    '3. 정비 방식',`  각 ${RA_ORG.reg_word}의 해당 조문 중 “${R.old}”${raEul(R.old)} “${R.new}”${raRo(R.new)} 고침(조사 포함). 근거 ${RA_ORG.reg_word} 개정 시 부칙 “다른 ${RA_ORG.reg_word}의 개정”으로 함께 개정하거나 각 ${RA_ORG.reg_word}별로 개정함.`,'',
    ...(raRef('minor_skip')?[`4. 관련: 「${raRules()}」 ${raRef('minor_skip').replace(/\s*단서$/,'')}(법령·상위 ${RA_ORG.reg_word} 변경에 따른 개폐는 심의 생략 가능)`]:[])].join('\n');
  const cmp=[]; regs.forEach(g=>{ cmp.push({reg:g.reg}); g.articles.forEach(a=>{ const o={no:a.no,title:a.title,body:a.old_body}, n={no:a.no,title:a.new_title||a.title,body:a.new_body}; cmp.push(raCmpCell(o,n,true)); });
    raArr(g.appx).forEach(x=>cmp.push(raCmpCellX({id:x.id,head:x.head,body:raArr(x.lines).map(l=>l[0]).join('\n')},{type:'modify',id:x.id,head:x.new_head,body:raArr(x.lines).map(l=>l[1]).join('\n')},true))); });   // 별표·서식은 바뀐 줄만 대비표에
  return {regs, amend, addenda, reason, cmp};
}
function raBulkDocsView(){
  const U=RA.bulk, tab=U.docTab||'amend', D=raBulkDocs();
  if(!D.regs.length) return '<div class="ra-empty">정비할 내규를 체크하세요.</div>';
  const tabs=RA_BULK_DOCS.map(([k,l])=>`<button class="ra-dtab${tab===k?' on':''}" onclick="raSet('bulk.docTab','${k}');raRerender('bulk')">${raIc(RA_DOC_IC[k]||'doc')}${l}</button>`).join('');
  const body=tab==='cmp'?`<table class="ra-cmp"><thead><tr><th>현 행</th><th>개 정 안</th></tr></thead><tbody>${D.cmp.map(r=>r.reg?`<tr><td colspan="2" class="ra-cmp-reg">「${_e(r.reg)}」</td></tr>`:`<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join('')}</tbody></table>`:`<pre class="ra-doc">${_e(D[tab])}</pre>`;
  return `<div class="ra-dtabs">${tabs}</div><div class="ra-docbox">${body}</div><div class="ra-row"><button class="svc-btn" onclick="raBulkCopy()">복사</button><span class="ra-sep"></span>`+
    `<button class="svc-btn yes" onclick="raBulkExport('hwpx')">한글(.hwpx)로 저장</button></div>`;
}
function raBulkCopy(){ const D=raBulkDocs(), tab=RA.bulk.docTab||'amend'; _copyText(tab==='cmp'?D.cmp.map(r=>r.reg?`■ 「${r.reg}」`:`[현행]\n${r[2]}\n[개정안]\n${r[3]}`).join('\n\n'):D[tab], ()=>_toast('복사했습니다.')); }
function raBulkExport(fmt){
  const D=raBulkDocs(), R=RA.bulk.res; if(!D.regs.length){ _toast('정비할 내규를 체크하세요.'); return; }
  const rows=[[{t:'현 행',hd:1},{t:'개 정 안',hd:1}]]; D.cmp.forEach(r=>rows.push(r.reg?[{t:`「${r.reg}」`,cs:2,hd:1}]:[{t:r[2],r:raHtmlRuns(r[0])},{t:r[3],r:raHtmlRuns(r[1])}]));
  const blocks=[{t:'p',text:D.reason,titleBold:1},{t:'break'},{t:'p',text:D.amend,titleBold:1},{t:'break'},{t:'p',text:D.addenda,titleBold:1},{t:'break'},{t:'p',text:`“${R.old}” → “${R.new}” 일괄 정비 신구조문대비표`,titleBold:1},{t:'table',colWidths:[23814,23814],rows}];
  raSaveFile(fmt, `일괄정비_${R.old}→${R.new}`.replace(/[\\/:*?"<>|→]/g,'_'), blocks, '일괄 정비 문서', {kind:'bulk', reg:`${R.old} → ${R.new} (${D.regs.length}개 ${RA_ORG.reg_word})`, reviewed:!!raMe()});
}

// ══════════════════════════════════════════════════════════════════════════
// 상위법 영향
// ══════════════════════════════════════════════════════════════════════════
// ══════════════════════════════════════════════════════════════════════════
// 내규 자문 — 질의 → 근거 조문(관련·인용·준용·시행세칙·별표) → 회신
// ══════════════════════════════════════════════════════════════════════════
const RA_ADV_EX=['국내 출장 숙박비 상한액은 얼마인가요?','육아휴직 기간도 승진소요 최저 근무연수에 포함되나요?','직원이 다른 직무를 겸하려면 누구의 허가를 받아야 하나요?','징계 감경 대상이 되는 공적은 무엇인가요?'];
const RA_ADV_ROLE={main:'관련 조문',ref:'인용 조문',jun:'준용',child:'시행세칙',appx:'별표',def:'정의'};
const RA_ADV_TONE={'가능':'ok','불가':'bad','조건부 가능':'warn','해당 규정':'n','규정 없음':'warn','확인 필요':'warn'};
function raAdviseView(){
  const V=RA.advise;
  const ex=RA_ADV_EX.map(t=>`<button class="ra-chip btn" onclick="raAdvEx('${_a(t)}')">${_e(t)}</button>`).join('');
  const form=`<label class="ra-f"><span>질의 내용 ${raTip('상황과 궁금한 점을 한두 문장으로 적으세요. 내규 조문에서 근거를 찾아 답합니다. (Ctrl+Enter로 실행)')}</span>`+
    `<textarea id="raAdvQ" class="ra-ta" rows="3" maxlength="1000" placeholder="예) 출장 중 숙박비가 상한액을 넘으면 얼마까지 더 받을 수 있나요?" oninput="raSet('advise.q',this.value)" onkeydown="if(event.key==='Enter'&&(event.ctrlKey||event.metaKey)){event.preventDefault();raAdvRun();}">${_e(V.q)}</textarea></label>`+
    `<div class="ra-grid2"><label class="ra-f"><span>대상 ${_e(RA_ORG.reg_word)}(선택) ${raTip('비워 두면 모든 '+RA_ORG.reg_word+'에서 찾습니다.')}</span>${raIn('advise.scope',V.scope,'예) '+raExReg(),'list="raRegList"')}<datalist id="raRegList"></datalist></label><div></div></div>`+
    `<div class="ra-row"><button class="svc-btn yes" onclick="raAdvRun()">${raIc('advise')}자문 받기</button>`+
    (V.thread.length?`<button class="svc-btn ghost" onclick="raAdvNew()">새 질의</button><span class="ra-hint">이어서 물으면 앞 질의를 참고합니다(${V.thread.length}건)</span>`:'')+
    `<span class="ra-hint">${raHasAi()?'AI가 근거 조문만으로 회신을 씁니다.':''}</span></div>`+raAiKeyNote('AI 키가 없으면 관련 조문과 해당 문장만 안내합니다. 키를 넣으면 결론·조건·유의사항까지 회신합니다.')+
    `<div class="ra-regs-cats" aria-label="질의 예시">${ex}</div>`;
  const hist=V.hist.length?raSub('최근 질의',`<ul class="ra-adv-hist">${V.hist.map((h,i)=>`<li><button class="ra-link" onclick="raAdvHist(${i})">${_e(h.q)}</button> <span class="ra-chip ${RA_ADV_TONE[h.c]||'n'}">${_e(h.c||'')}</span></li>`).join('')}</ul>`):'';
  return `<div class="ra-wide">${raSec(1,'질의',raTip('직원이 내규 해석을 물을 때 근거 조문을 바로 찾아 회신 초안을 만듭니다. 최종 판단은 소관 부서가 합니다.'),form+hist)}`+
    `${raSec(2,'회신','',`<div id="raAdv" aria-live="polite">${raAdvResView(V.res)}</div>`,'raAdvSec')}</div>`;
}
function raAdvEx(t){ RA.advise.q=t; _raSave(); const el=document.getElementById('raAdvQ'); if(el){ el.value=t; el.focus(); } }
function raAdvNew(){ Object.assign(RA.advise,{q:'',res:null,thread:[]}); _raSave(); raRerender('advise'); const el=document.getElementById('raAdvQ'); if(el) el.focus(); }
function raAdvHist(i){ const h=RA.advise.hist[i]; if(!h) return; Object.assign(RA.advise,{q:h.q,scope:h.scope||'',res:h.res,thread:[],edit:false}); _raSave(); raRerender('advise'); }
function raAdvRun(follow){ return raOnce('advise', ()=>_raAdvRun(follow)); }
async function _raAdvRun(follow){
  const V=RA.advise; const el=document.getElementById('raAdvQ'); if(el&&typeof follow!=='string') V.q=el.value.trim();
  if(typeof follow==='string'){ V.q=follow; if(el) el.value=follow; }
  if(!V.q||V.q.trim().length<4){ _toast('질의 내용을 한 문장 이상 적어 주세요.'); return; }
  let slug='';
  if(V.scope.trim()){ const regs=await raCatalog(), k=x=>x.replace(/\s+/g,''); const r=regs.find(x=>k(x.title)===k(V.scope)); if(!r){ _toast(`「${V.scope}」${raEul(V.scope)} ${RA_ORG.reg_word} 목록에서 찾지 못했습니다.`); return; } slug=r.slug; }
  if(typeof follow!=='string'&&!(V.res&&V.thread.length)) V.thread=[];
  const box=document.getElementById('raAdv'); if(box) box.innerHTML=raSpin('근거 조문을 찾아 회신을 쓰는 중…');
  const d=await raPost('/api/regagent/advise',{question:V.q.trim(), slug, history:V.thread.slice(-3), synonyms:RA.terms.syn||{}, ...raAi()});
  if(!d.success){ if(box) box.innerHTML=raErr(d.error||'자문 실패'); return; }
  V.res=d; V.edit=false; V.thread.push({q:d.question, a:String(d.answer||'').slice(0,500)}); V.thread=V.thread.slice(-5);
  V.hist=[{q:d.question, scope:V.scope, c:d.conclusion, res:d}, ...V.hist.filter(h=>!(h.q===d.question&&(h.scope||'')===(V.scope||'')))].slice(0,6);
  _raSave(); raRerender('advise'); raAdvExpc(d);
  setTimeout(()=>{ const x=document.getElementById('raAdvSec'); if(x) x.scrollIntoView({behavior:'smooth',block:'start'}); },60);
}
function raAdvLbl(x){ return `「${x.reg}」 ${x.appx||raLbl(x.no)}`; }
// 원문을 질의 낱말로 나눈 뒤 조각마다 이스케이프(이스케이프한 글에서 바꾸면 &lt; 같은 표기를 깰 수 있다)
function raMarkAll(t, toks){ const ks=raArr(toks).filter(k=>k&&k.length>=2).sort((a,b)=>b.length-a.length).map(k=>k.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'));
  const src=String(t||''); if(!ks.length) return _e(src); const re=new RegExp('('+ks.join('|')+')','g');
  return src.split(re).map((x,i)=>i%2?`<mark>${_e(x)}</mark>`:_e(x)).join(''); }
function raAdvCite(t, src){ return _e(t).replace(/\[(\d+)\]/g,(m,n)=>{ const x=src.find(y=>y.id===+n); return x?`<a class="ra-cite" href="#raAdvS-${n}" onclick="return raAdvFocus(${n})" title="${_e(raAdvLbl(x))}">[${n}]</a>`:''; }); }
function raAdvFocus(n){ const el=document.getElementById('raAdvS-'+n); if(el){ el.open=true; el.scrollIntoView({behavior:'smooth',block:'center'}); el.classList.add('flash'); setTimeout(()=>el.classList.remove('flash'),1200); const s=el.querySelector('summary'); if(s) s.focus({preventScroll:true}); } return false; }
function raAdvResView(d){
  if(!d) return `<div class="ra-empty sm">${raIc('advise')}질의를 적고 “자문 받기”를 누르세요.</div>`;
  const src=raArr(d.sources);
  const head=`<div class="ra-adv-h"><span class="ra-adv-c ${RA_ADV_TONE[d.conclusion]||'n'}">${_e(d.conclusion)}</span><span class="ra-pill subtle">${d.ai?'AI 회신':'규칙 기반 안내'}</span>${d.scope?`<span class="ra-pill">「${_e((src[0]||{}).reg||d.scope)}」에서</span>`:''}</div>`+
    `<div class="ra-adv-q">${raIc('advise')}${_e(d.question)}</div>`+(d.notice?`<div class="ra-note">${raIc('info')}${_e(d.notice)}</div>`:'')+
    (raArr(d.unmatched).length?`<div class="ra-hint">원문에 그대로 나오지 않는 말: ${d.unmatched.map(w=>`<span class="ra-chip">${_e(w)}</span>`).join('')} — 다른 표현(예: 출장비 → 여비)으로도 물어보세요.</div>`:'')+
    (raArr(d.delegations).length?`<div class="ra-note">${raIc('ledger')}<span><b>전결권자</b>(「${_e(d.delegations[0].reg)}」 별표) `+d.delegations.slice(0,6).map(x=>`${_e([x.group,x.task].filter(Boolean).join(' '))} → <b>${_e(x.who)}</b>${x.note?`(${_e(x.note)})`:''}`).join(' · ')+
      ` <button class="ra-link" onclick="raDutyGo('${_a(d.delegations[0].group)}')">권한·절차에서 보기</button></span></div>`:'')+
    (raArr(d.term_conflicts).length?`<div class="ra-note warn">${raIc('alert')}<span>${d.term_conflicts.map(t=>`“${_e(t)}”`).join(', ')}의 뜻이 ${_e(RA_ORG.reg_word)}마다 다르게 정의되어 있습니다. 근거의 ‘정의’ 조문을 견주어 보세요. <button class="ra-link" onclick="raTermsGo('${_a(d.term_conflicts[0])}')">용어 사전에서 보기</button></span></div>`:'')+
    (Object.keys(d.mapped||{}).length?`<div class="ra-hint">${_e(RA_ORG.reg_word)} 용어로도 찾았습니다: ${Object.entries(d.mapped).map(([w,ws])=>`${_e(w)} → ${raArr(ws).map(x=>`<span class="ra-chip">${_e(x)}</span>`).join('')}`).join(''+RA_VR+'')}</div>`:'');
  const ed=!!RA.advise.edit;                                  // 검토자가 회신을 직접 고친다(근거 번호 [n]은 그대로 쓸 수 있음)
  const ta=(k,v,rows)=>`<textarea class="ra-ta" rows="${rows}" oninput="raAdvSet('${k}',this.value)">${_e(v)}</textarea>`;
  const ans=ed?`<div class="ra-adv-edit"><label class="ra-f"><span>결론</span><select class="ra-in sm" onchange="raAdvSet('conclusion',this.value)">${RA_ADV_CONCL.map(c=>`<option ${c===d.conclusion?'selected':''}>${c}</option>`).join('')}</select></label>`+
      `<label class="ra-f"><span>회신</span>${ta('answer',d.answer,5)}</label><label class="ra-f"><span>조건·절차(한 줄에 하나)</span>${ta('conditions',raArr(d.conditions).join('\n'),3)}</label>`+
      `<label class="ra-f"><span>유의사항(한 줄에 하나)</span>${ta('caveats',raArr(d.caveats).join('\n'),3)}</label></div>`
    :`<p class="ra-adv-a">${raAdvCite(d.answer,src)}</p>`;
  // 별표의 값(규칙 기반 안내) — 질의에 맞는 열만 원문 그대로
  const amt=raArr(d.amounts).map(v=>raArr(v.cols).map(c=>`<div class="ra-adv-l ra-adv-amt"><b>${_e(c.col)}</b> <span class="ra-sub">「${_e(v.reg)}」 ${_e(v.appx)}${v.title?` ${_e(v.title)}`:''}${v.unit?` · 단위: ${_e(v.unit)}`:''} <a class="ra-cite" href="#raAdvS-${v.src}" onclick="return raAdvFocus(${v.src})">[${v.src}]</a></span>`+
    `<dl>${raArr(c.rows).map(([l,x])=>`<div><dt>${_e(l)}</dt><dd>${_e(x)}</dd></div>`).join('')}</dl></div>`).join('')).join('');
  const li=(t,arr)=>!ed&&raArr(arr).length?`<div class="ra-adv-l"><b>${t}</b><ul>${arr.map(x=>`<li>${raAdvCite(x,src)}</li>`).join('')}</ul></div>`:'';
  const basis=raArr(d.basis).length?`<div class="ra-adv-l"><b>근거</b><ul>${d.basis.map((b,bi)=>{ const x=src.find(y=>y.id===b.src); return x?`<li>${ed?`<button class="ra-x" title="이 근거 빼기" onclick="raAdvBasisDel(${bi})" aria-label="빼기">${raIc('x')}</button> `:''}<a class="ra-cite" href="#raAdvS-${x.id}" onclick="return raAdvFocus(${x.id})">[${x.id}]</a> ${_e(raAdvLbl(x))}${x.title?`(${_e(x.title)})`:''} — “${_e(b.point)}”${b.abridged&&!b.verified?' <span class="ra-chip warn" title="“…”로 줄인 인용입니다. 줄인 부분 때문에 뜻이 달라지지 않았는지 원문과 대조하세요.">… 줄인 인용 — 원문 대조</span>':b.verified===false?' <span class="ra-chip warn" title="AI가 인용한 문장을 근거 조문에서 그대로 확인하지 못했습니다(없거나, 줄인 조각이 짧아 대조할 수 없음). 원문과 대조해 고치거나 빼세요.">'+raIc('alert')+'원문 대조 필요</span>':b.verified&&d.ai?' <span class="ra-chip ok" title="근거 조문에 그대로 있는 문장입니다.">'+raIc('tick')+'원문 일치</span>':''}</li>`:''; }).join('')}</ul></div>`:'';
  const fu=raArr(d.followups).length?`<div class="ra-adv-l"><b>이어서 물어보기</b><div class="ra-regs-cats">${d.followups.map(f=>`<button class="ra-chip btn" onclick="raAdvRun('${_a(f)}')">${_e(f)}</button>`).join('')}</div></div>`:'';
  const laws=raArr(d.laws).length?`<div class="ra-adv-l"><b>관련 법령</b><div class="ra-regs-cats">${d.laws.map(l=>raLawLink(l.name,l.art)).join(' ')}</div></div>`:'';
  const cards=src.map(x=>`<details class="ra-det ra-adv-s" id="raAdvS-${x.id}" ${x.role==='main'&&x.id<=3?'open':''}><summary><span class="ra-cite">[${x.id}]</span> <b>${_e(raAdvLbl(x))}</b>${x.title?`(${_e(x.title)})`:''} <span class="ra-chip">${RA_ADV_ROLE[x.role]||x.role}</span>${x.why?` <span class="ra-sub">${_e(x.why)}</span>`:''}${x.rev_date?` <span class="ra-sub">· ${_e(x.rev_date)} 개정</span>`:''}</summary>`+
    `<div class="ra-adv-b">${raMarkAll(x.body,d.tokens).replace(/\n/g,'<br>')}</div>`+(x.appendix?`<div class="ra-hint">별표·서식이 있습니다 — 원문에서 확인하세요.</div>`:'')+
    `<div class="ra-row"><a class="ra-link" href="${raRegUrl(x.slug)}" target="_blank" rel="noopener">원문</a>`+
    (x.no?`<button class="ra-link" onclick="raAdvOpenReg('${_a(x.slug)}','${_a(x.reg)}','${_a(x.no)}')">내규 목록에서 보기</button><button class="ra-link" onclick="raRegsAmendArt('${_a(x.slug)}','${_a(x.reg)}','${_a(x.no)}')">${raIc('amend')}이 조문 개정</button>`:'')+`</div></details>`).join('');
  const cc=d.cite_check||null;
  const chk=`<div class="ra-row ra-aichk"><label class="ra-chk"><input type="checkbox" id="raAdvRv" ${d.reviewed?'checked':''} onchange="raAdvReviewed(this.checked)"> 근거 조문과 대조해 검토했습니다${cc&&cc.n?` <span class="ra-sub">AI 인용 ${cc.n}건 중 ${cc.ok}건 원문 일치</span>`:''}${d.edited?' <span class="ra-chip ok">담당자 수정</span>':''}</label>`+
    `<label class="ra-f ra-me"><span>검토자(직위·성명)</span><input class="ra-in" value="${_e(raMe())}" placeholder="예) 주임 홍길동" oninput="raMeSet(this.value)"></label></div>`;
  const acts=chk+`<div class="ra-row"><button class="svc-btn${ed?' yes':''}" onclick="raAdvEdit(${!ed})">${raIc('amend')}${ed?'고치기 마침':'회신 고치기'}</button><button class="svc-btn" onclick="raAdvCopy()">회신 복사</button><span class="ra-sep"></span><button class="svc-btn yes" onclick="raAdvExport('hwpx')">한글(.hwpx)로 저장</button></div>`;
  if(d.expc&&d.expc.loading&&!_raExpcBusy) setTimeout(()=>raAdvExpc(d),0);   // 찾는 중에 새로 고친 경우 다시 찾는다
  return head+ans+amt+li('조건·절차',d.conditions)+li('유의사항',d.caveats)+basis+fu+laws+raAdvExpcView(d)+
    (src.length?raSub(`근거 조문 ${src.length}건`,cards):'')+acts+
    `<div class="ra-hint">이 회신은 등록된 ${_e(RA_ORG.reg_word)} 조문을 바탕으로 한 참고 의견입니다. 구체적 사안은 소관 부서의 확인을 거치세요.</div>`;
}
// 법제처 법령해석례(참고) — 회신과 따로 불러온다(늦거나 실패해도 회신은 그대로)
let _raExpcBusy=null;
async function raAdvExpc(d){
  if(RA_ORG&&RA_ORG._law===false){ if(d){ d.expc={items:[], error:'법제처 Open API 아이디(LAW_OC)가 서버에 설정되지 않아 이 기능은 꺼져 있습니다. 관리자가 서버 환경변수 LAW_OC를 넣으면 켜집니다.', off:1}; raAdvExpcRedraw(d); } return; }
  if(!d||_raExpcBusy===d) return; _raExpcBusy=d;
  d.expc={loading:1}; raAdvExpcRedraw(d);
  try{
    const r=await raPost('/api/regagent/expc',{question:d.question, laws:raArr(d.laws).map(l=>l.name)});
    d.expc=r.success?{items:raArr(r.items), core:raArr(r.core), error:r.error||'', off:r.law_oc_missing?1:0}:{items:[], error:r.error||'법령해석례 조회 실패'};
  } finally{ if(_raExpcBusy===d) _raExpcBusy=null; }
  if(d.expc.loading) d.expc={items:[], error:'법령해석례 조회 실패'};
  _raSave(); raAdvExpcRedraw(d);
}
function raAdvExpcRedraw(d){ const el=document.getElementById('raAdvExpc'); if(el&&RA.advise.res===d) el.outerHTML=raAdvExpcView(d); }
function raAdvExpcAll(on){ const d=RA.advise.res, E=d&&d.expc; if(!E) return; raArr(E.items).forEach(x=>{ x.pick=!!on; }); _raSave();
  const b=document.getElementById('raAdvExpc'); if(b) b.outerHTML=raAdvExpcView(d); else raRerender('advise'); }
function raAdvExpcPick(i, on){ const d=RA.advise.res, x=d&&d.expc&&raArr(d.expc.items)[i]; if(!x) return; x.pick=!!on; _raSave(); }
function raAdvExpcView(d){
  const E=d&&d.expc; if(!E) return '<div id="raAdvExpc"></div>';
  const tip=raTip('법제처가 정부 부처·민원인의 질의에 회신한 법령 해석입니다. 같은 쟁점을 정한 상위 법령의 해석이라 판단에 참고가 되지만, 우리 '+RA_ORG.reg_word+'의 해석은 아닙니다. 회신서에 넣을 것만 고르세요.');
  let body;
  if(E.loading) body=`<div class="ra-hint">${raIc('search')}법제처 법령해석례를 찾는 중…</div>`;
  else if(!raArr(E.items).length) body=`<div class="ra-hint">${E.error?_e(E.error):'질의와 겹치는 법령해석례를 찾지 못했습니다.'}${E.off?'':` <button class="ra-link" onclick="raAdvExpc(RA.advise.res)">다시 찾기</button>`}</div>`;
  else body=(E.items.length>1?`<div class="ra-row" id="raExpcAll">${raAllNone('raAdvExpcAll(true)','raAdvExpcAll(false)',E.items.filter(x=>x.pick).length)}</div>`:'')+`<ul class="ra-expc">${E.items.map((x,i)=>`<li><div><a class="ra-link" href="${_e(x.url)}" target="_blank" rel="noopener">${_e(x.title)}</a></div>`+
      `<div class="ra-sub">${_e(x.by||'법제처')} ${_e(x.date||'')} 회신${x.org?`${RA_VR}질의 ${_e(x.org)}`:''}${x.no?`${RA_VR}안건번호 ${_e(x.no)}`:''}${raArr(x.match).length?`${RA_VR}겹친 낱말 ${x.match.map(w=>`<span class="ra-chip">${_e(w)}</span>`).join('')}`:x.body?''+RA_VR+'본문에 질의 낱말이 모두 나옴':''}</div>`+
      (x.question||x.answer?`<details class="ra-det"><summary>질의요지·회답 보기</summary>${x.question?`<div class="ra-adv-b"><b>질의요지</b> ${_e(x.question)}</div>`:''}${x.answer?`<div class="ra-adv-b"><b>회답</b> ${_e(x.answer)}</div>`:''}</details>`:'')+
      `<label class="ra-chk"><input type="checkbox" ${x.pick?'checked':''} onchange="raAdvExpcPick(${i},this.checked)"> 회신서에 참고로 넣기</label></li>`).join('')}</ul>`+
    `<div class="ra-hint">정부 법령에 대한 해석이라 ${_e(RA_ORG.reg_word)}에 그대로 적용되지 않을 수 있습니다. 근거로 쓰기 전에 원문을 확인하세요.</div>`;
  return `<div id="raAdvExpc" class="ra-adv-l"><b>관련 법령해석례(법제처·참고) ${tip}</b>${body}</div>`;
}
function raAdvOpenReg(slug, title, no){ Object.assign(RA.regs,{q:title,cat:'',open:slug,view:'arts',art:no}); if(typeof _raRegHits!=='undefined') _raRegHits=null; _raSave(); raTab('regs'); }
// 회신서(문서용): 근거 번호는 조문 이름으로 바꾼다
function raAdvText(d){
  const src=raArr(d.sources), lab=t=>String(t||'').replace(/\s*\[(\d+)\]/g,(m,n)=>{ const x=src.find(y=>y.id===+n); return x?`(${raAdvLbl(x)})`:''; });
  const L=[`${RA_ORG.reg_word} 자문 회신`,'','1. 질의 요지',`  ${d.question}`,'','2. 회신',`  [${d.conclusion}] ${lab(d.answer)}`];
  let n=2;
  if(raArr(d.conditions).length) L.push('',`${++n}. 조건·절차`,...d.conditions.map((x,i)=>`  ${RA_GANA(i)}. ${lab(x)}`));
  L.push('',`${++n}. 근거`,...(raArr(d.basis).length?d.basis:src.filter(x=>x.role==='main').map(x=>({src:x.id,point:''}))).map((b,i)=>{ const x=src.find(y=>y.id===b.src)||{}; return `  ${RA_GANA(i)}. ${raAdvLbl(x)}${x.title?`(${x.title})`:''}${b.point?`: “${b.point}”`:''}${b.verified===false?' (원문 확인 필요)':''}`; }));
  const ref=raArr(d.expc&&d.expc.items).filter(x=>x.pick);
  if(ref.length) L.push('',`${++n}. 참고(법제처 법령해석례 — 정부 법령에 대한 해석으로, ${RA_ORG.reg_word}에 그대로 적용되지 않을 수 있음)`,
    ...ref.map((x,i)=>`  ${RA_GANA(i)}. ${x.title} (${x.by||'법제처'} ${x.date||''} 회신${x.no?`, 안건번호 ${x.no}`:''})`));
  if(raArr(d.caveats).length) L.push('',`${++n}. 유의사항`,...d.caveats.map((x,i)=>`  ${RA_GANA(i)}. ${lab(x)}`));
  L.push('',`※ 이 회신은 등록된 ${RA_ORG.reg_word} 조문을 바탕으로 한 참고 의견이며, 구체적 사안은 소관 부서의 확인을 거치시기 바랍니다.`,'',raToday(0));
  const cc=d.cite_check;
  L.push('',`※ 작성 지원: 규정 제·개정 에이전트 — ${d.ai?`AI 회신(${d.model||'AI'})`:'규칙 기반 안내'}${cc&&cc.n?`, AI 인용 ${cc.n}건 중 ${cc.ok}건 원문 일치`:''}${d.edited?', 담당자 수정':''} · 검토: ${raMe()||'          '}${d.reviewed&&raMe()?'':'(검토 확인 전)'}`);
  return L.join('\n');
}
function raAdvCopy(){ const d=RA.advise.res; if(!d) return; _copyText(raAdvText(d), ()=>_toast('회신을 복사했습니다.')); }
function raAdvReviewed(on){ const d=RA.advise.res; if(!d) return; d.reviewed=!!on; _raSave(); }
const RA_ADV_CONCL=['가능','불가','조건부 가능','해당 규정','규정 없음','확인 필요'];
function raAdvEdit(on){ RA.advise.edit=!!on; _raSave(); raRerender('advise'); }
// 회신을 고치면 “담당자 수정”으로 남기고, 이미 한 검토 확인은 푼다(고친 회신을 다시 확인)
function raAdvTouched(d){ d.edited=true; if(d.reviewed){ d.reviewed=false; const c=document.getElementById('raAdvRv'); if(c) c.checked=false; } _raSave(); }
function raAdvSet(k, v){ const d=RA.advise.res; if(!d) return;
  if(k==='conditions'||k==='caveats') d[k]=String(v).split('\n').map(x=>x.trim()).filter(Boolean); else d[k]=String(v);
  raAdvTouched(d); }
function raAdvBasisDel(i){ const d=RA.advise.res; if(!d||!raArr(d.basis)[i]) return; d.basis.splice(i,1);
  if(d.cite_check){ const ai=d.basis.filter(b=>b.verified!==undefined); d.cite_check={n:ai.length, ok:ai.filter(b=>b.verified).length};
    const bad=d.cite_check.n-d.cite_check.ok, re=/^AI가 인용한 문장 \d+건은 /;       // 서버가 넣은 인용 안내도 남은 근거에 맞춘다
    d.caveats=raArr(d.caveats).map(c=>re.test(c)?(bad?c.replace(/\d+건은/,bad+'건은'):''):c).filter(Boolean); }
  raAdvTouched(d); raRerender('advise'); }
function raAdvExport(fmt){ const d=RA.advise.res; if(!d) return;
  if(d.ai&&!(d.reviewed&&raMe())&&!confirm('AI 회신을 근거 조문과 대조해 검토했다는 확인(검토자 포함)이 없습니다. 그대로 저장할까요?')) return;
  const cc=d.cite_check||{};
  raSaveFile(fmt, `${RA_ORG.reg_word}자문회신_${d.question.slice(0,20)}`.replace(/[\\/:*?"<>|\s]+/g,'_'), [{t:'p',text:raAdvText(d),titleBold:1}], '자문 회신',
    {kind:'advise', reg:((raArr(d.sources)[0])||{}).reg||'', ai:d.ai?(d.model||'AI'):'', total:d.ai?1:0, edited:d.ai&&d.edited?1:0, cites:cc.n||0, cites_ok:cc.ok||0, reviewed:!!(d.reviewed&&raMe())}); }

// ══════════════════════════════════════════════════════════════════════════
// 용어 사전(규정 온톨로지 1단계) — 내규에서 정의한 용어·약칭 모음, 동의어, 내규 간 정의 불일치
// ══════════════════════════════════════════════════════════════════════════
let _raTerms=null, _raTermItem={};
function raTermsView(){
  const T=RA.terms;
  if(!_raTerms||_raTerms.key!==JSON.stringify([T.q,T.f,T.syn])){ raTermsLoad(); return `<div class="ra-wide">${raSpin('용어 사전을 만드는 중…')}</div>`; }
  const d=_raTerms.d; if(!d.success) return `<div class="ra-wide">${raErr(d.error||'용어 사전을 불러오지 못했습니다.')}</div>`;
  const st=d.stats||{};
  const fb=(k,l,n)=>`<button class="ra-chip btn${T.f===k?' on':''}" aria-pressed="${T.f===k}" onclick="raTermsSet('f','${k}')">${l}${n!=null?` <b>${n}</b>`:''}</button>`;
  const bar=`<div class="ra-regs-bar"><input class="ra-in" id="raTermsQ" type="search" aria-label="용어 찾기" placeholder="용어·동의어로 찾기 (예: 임직원, 보수, 출장비)" value="${_e(T.q)}" oninput="raTermsQ(this.value)">`+
    `<a class="svc-btn ghost sm" href="/api/regagent/ontology${raOrgId()?'?org='+encodeURIComponent(raOrgId()):''}" download="reg_glossary.jsonld" title="SKOS 개념(JSON-LD)으로 내보내기">${raIc('doc')}내보내기(JSON-LD)</a></div>`+
    `<div class="ra-regs-cats">${fb('all','전체',st.terms)}${fb('conflict','정의 불일치',st.conflict)}${fb('def','정의 조문')}${fb('abbr','약칭만')}</div>`;
  const list=raArr(d.items).length?`<div class="ra-meta" aria-live="polite">${d.count}개${d.count>raArr(d.items).length?` 중 ${d.items.length}개 표시`:''}</div><ul class="ra-terms">`+d.items.map(x=>{ const open=T.open===x.term;
    return `<li class="${open?'on':''}"><div class="ra-terms-r"><button class="ra-link ra-terms-t" aria-expanded="${open}" onclick="raTermsOpen('${_a(x.term)}')"><b>${_e(x.term)}</b></button>`+
      (x.conflict?`<span class="ra-chip hi" title="같은 용어를 ${_e(RA_ORG.reg_word)}마다 다른 뜻으로 정의">정의 ${x.variants}가지</span>`:'')+(x.abbr?`<span class="ra-chip">약칭</span>`:'')+
      `<span class="ra-sub">${x.regs.length}개 ${_e(RA_ORG.reg_word)}</span>`+
      (raArr(x.synonyms).length?`<span class="ra-sub">· 동의어 ${x.synonyms.slice(0,4).map(w=>`<span class="ra-chip">${_e(w)}</span>`).join('')}</span>`:'')+
      (raArr(x.full).length&&x.abbr?`<span class="ra-sub">· 정식 명칭 ${x.full.slice(0,2).map(_e).join(', ')}</span>`:'')+`</div>`+
      (open?`<div class="ra-terms-b" id="raTermBody">${raTermBodyView(x.term)}</div>`:'')+`</li>`; }).join('')+`</ul>`+
      (d.count>d.items.length?`<div class="ra-row"><button class="svc-btn" id="raTermsMore" onclick="raTermsMore()">용어 ${Math.min(400,d.count-d.items.length)}개 더 보기</button></div>`:'')
    :`<div class="ra-empty sm">${raIc('search')}${T.q?`“${_e(T.q)}”${raEul(T.q)} 정의한 ${_e(RA_ORG.reg_word)}가 없습니다.`:'용어가 없습니다.'}</div>`;
  const syn=Object.entries(T.syn||{});
  const synBox=raSub('동의어 더하기',`<div class="ra-hint">직원이 쓰는 말과 ${_e(RA_ORG.reg_word)} 용어를 이어 두면 내규 자문이 그 용어로도 찾습니다(이 브라우저에 저장). 기본 동의어 ${st.synonyms||0}개는 기관 프로필(<code>org_config.json</code>의 synonyms)에서 고칠 수 있습니다.</div>`+
    `<div class="ra-row"><input class="ra-in sm" id="raSynW" placeholder="직원이 쓰는 말 (예: 출장수당)" aria-label="직원이 쓰는 말" style="max-width:200px"><span>→</span><input class="ra-in sm" id="raSynT" placeholder="${_e(RA_ORG.reg_word)} 용어 (예: 일비)" aria-label="내규 용어" style="max-width:200px"><button class="svc-btn sm" onclick="raSynAdd()">더하기</button></div>`+
    (syn.length?`<div class="ra-regs-cats">${syn.map(([w,ts])=>`<span class="ra-chip">${_e(w)} → ${raArr(ts).map(_e).join('·')} <button class="ra-link" aria-label="${_e(w)} 동의어 지우기" onclick="raSynDel('${_a(w)}')">×</button></span>`).join('')}</div>`:''));
  return `<div class="ra-wide">${raSec(1,'용어 사전',raTip(`${RA_ORG.reg_word}의 정의 조항(“○○”이란 …을 말한다)과 약칭(이하 “○○”이라 한다)을 모았습니다. 같은 용어를 ${RA_ORG.reg_word}마다 다른 뜻으로 정의하면 ‘정의 불일치’로 표시합니다.`),bar+list)}${raSec(2,'동의어','',synBox)}</div>`;
}
let _raTermsT=0;
async function raTermsLoad(){
  const T=RA.terms, key=JSON.stringify([T.q,T.f,T.syn]); if(raTermsLoad._k===key) return; raTermsLoad._k=key;
  const d=await raPost('/api/regagent/terms',{q:T.q, filter:T.f, synonyms:T.syn||{}});
  if(raTermsLoad._k!==key) return;                                    // 더 새 검색이 나갔다
  raTermsLoad._k='';
  if(JSON.stringify([RA.terms.q,RA.terms.f,RA.terms.syn])!==key) return raTermsLoad();      // 기다리는 동안 더 적었다 — 입력 칸을 다시 그리지 않고 새 검색어로
  _raTerms={key, d}; if(RA.tab==='terms') raKeepFocus(()=>raRerender('terms'), '#raTermsQ');
}
async function raTermsMore(){
  const c=_raTerms; if(!c||!c.d.success||c.busy) return; c.busy=true;
  const T=RA.terms, n=c.d.items.length, b=document.getElementById('raTermsMore'); if(b){ b.disabled=true; b.textContent='불러오는 중…'; }
  const d=await raPost('/api/regagent/terms',{q:T.q, filter:T.f, synonyms:T.syn||{}, offset:n});
  c.busy=false; if(_raTerms!==c) return;                               // 그 사이 다른 말로 찾았다
  if(d&&d.success) c.d.items=c.d.items.concat(raArr(d.items)); else _toast('용어를 더 불러오지 못했습니다. 다시 눌러 주세요.');
  if(RA.tab!=='terms') return;
  raRerender('terms');
  const el=document.querySelectorAll('.ra-terms-t')[n]||document.getElementById('raTermsMore'); if(el) el.focus({preventScroll:true});   // 키보드는 새로 나온 첫 용어부터
}
function raTermsSet(k,v){ RA.terms[k]=v; RA.terms.open=''; _raSave(); raRerender('terms'); }
function raTermsQ(v){ RA.terms.q=v; _raSave(); clearTimeout(_raTermsT); _raTermsT=setTimeout(()=>{ raTermsLoad().then(()=>{ const el=document.getElementById('raTermsQ'); if(el&&document.activeElement!==el){ el.focus(); el.setSelectionRange(el.value.length,el.value.length); } }); },300); }
function raTermsGo(t){ Object.assign(RA.terms,{q:t,f:'all',open:t}); _raSave(); raTab('terms'); }
function raTermsOpen(t){ RA.terms.open=RA.terms.open===t?'':t; _raSave(); raKeepFocus(()=>raRerender('terms')); }
function raTermBodyView(t){
  const d=_raTermItem[t]; if(!d){ raTermLoadOne(t); return raSpin('정의를 불러오는 중…'); }
  if(!d.success) return raErr(d.error||'정의를 불러오지 못했습니다.');
  const x=d.item, defs=raArr(x.defs);
  return `<ul class="ra-terms-defs">`+defs.map(f=>`<li><div><b>「${_e(f.reg)}」 ${_e(raLbl(f.no))}</b>${f.title?`(${_e(f.title)})`:''} ${f.kind==='abbr'?'<span class="ra-chip">약칭</span>':''}</div>`+
    `<div class="ra-terms-def">${_e(f.text).replace(/\n/g,'<br>')}</div><div class="ra-row" style="margin:4px 0 0"><a class="ra-link" href="${raRegUrl(f.slug)}" target="_blank" rel="noopener">원문↗</a>`+
    `<button class="ra-link" onclick="raAdvOpenReg('${_a(f.slug)}','${_a(f.reg)}','${_a(f.no)}')">내규 목록에서 보기</button><button class="ra-link" onclick="raRegsAmendArt('${_a(f.slug)}','${_a(f.reg)}','${_a(f.no)}')">${raIc('amend')}이 정의 개정</button></div></li>`).join('')+`</ul>`+
    (x.conflict?`<div class="ra-note">${raIc('tip')}<span>같은 용어를 ${x.variants}가지 뜻으로 씁니다. 같은 대상을 가리키면 정의를 맞추거나 상위 ${_e(RA_ORG.reg_word)}의 정의를 따르게(“…「○○규정」 제○조에 따른 ○○을 말한다”) 정비하고, 범위가 정말 다르면 용어를 구별해 쓰는 것을 검토하세요.</span></div>`:'')+
    `<div class="ra-row"><button class="svc-btn sm" onclick="raAdvAskTerm('${_a(t)}')">${raIc('advise')}이 용어로 자문</button></div>`;
}
async function raTermLoadOne(t){
  if(_raTermItem[t]===0) return; _raTermItem[t]=0;
  const d=await raPost('/api/regagent/terms',{term:t, synonyms:RA.terms.syn||{}}); _raTermItem[t]=d;
  const el=document.getElementById('raTermBody'); if(el&&RA.terms.open===t) el.innerHTML=raTermBodyView(t);
}
function raAdvAskTerm(t){ Object.assign(RA.advise,{q:`${t}의 범위는 어떻게 되나요?`, scope:'', thread:[]}); _raSave(); raTab('advise'); }
function raSynAdd(){ const w=(document.getElementById('raSynW')||{}).value||'', t=(document.getElementById('raSynT')||{}).value||'';
  const a=w.trim(), b=t.trim(); if(a.length<2||b.length<2||a===b){ _toast('두 글자 이상의 서로 다른 말을 넣으세요.'); return; }
  const S=RA.terms.syn=RA.terms.syn||{}; S[a]=[...new Set([...(S[a]||[]),b])].slice(0,6); _raSave(); _raTerms=null; raRerender('terms'); _toast(`“${a}” → “${b}”를 더했습니다. 내규 자문에 바로 쓰입니다.`); }
function raSynDel(w){ delete RA.terms.syn[w]; _raSave(); _raTerms=null; raRerender('terms'); }
// ── 조직·위원회(규정 온톨로지 2단계): 조직도·위원회 구성·직위·기능 부서와 나온 조문 ──
let _raOrg=null, _raOrgItem={};
function raOrgView(){
  const O=RA.org;
  if(!_raOrg){ raOrgLoad(); return `<div class="ra-wide">${raSpin('조직·위원회를 모으는 중…')}</div>`; }
  const d=_raOrg; if(!d.success) return `<div class="ra-wide">${raErr(d.error||'조직 정보를 불러오지 못했습니다.')}</div>`;
  const st=d.stats||{};
  const vb=(k,l,n)=>`<button class="ra-chip btn${O.v===k?' on':''}" aria-pressed="${O.v===k}" onclick="raOrgSet('${k}')">${l}${n!=null?` <b>${n}</b>`:''}</button>`;
  const bar=`<div class="ra-regs-bar"><input class="ra-in" id="raOrgQ" type="search" aria-label="이름 찾기" placeholder="부서·위원회·직위 이름으로 찾기 (예: 인사, 본부장)" value="${_e(O.q||'')}" oninput="raOrgQ(this.value)"></div>`+
    `<div class="ra-regs-cats">${vb('units','조직도',st.units)}${vb('cmts','위원회',st.committees)}${vb('roles','직위',st.roles)}${vb('depts','기능 부서',st.depts)}${vb('duty','권한·절차',st.duties)}${st.unknown?vb('unknown','확인 필요',st.unknown):''}</div>`;
  return `<div class="ra-wide">${raSec(1,'조직·권한',raTip(`직제 조문으로 조직도를, “…위원회를 둔다” 같은 설치 조문으로 위원회의 구성·위원장·심의 사항을 모았습니다. ‘권한·절차’는 조문 문장의 누가·무엇을·누구에게·언제와 위임전결 별표의 전결권자입니다.`),bar+`<div id="raOrgList" aria-live="polite">${raOrgListView(d)}</div>`)}</div>`;
}
// 목록만 다시 그린다(찾기 입력란은 그대로 — 입력 중 초점을 잃지 않게)
function raOrgListView(d){
  const O=RA.org, q=(O.q||'').replace(/\s+/g,''), hit=s=>!q||String(s||'').replace(/\s+/g,'').includes(q);
  const row=(kind,id,head,meta,open)=>`<li class="${open?'on':''}"><div class="ra-terms-r"><button class="ra-link ra-terms-t" aria-expanded="${open}" onclick="raOrgOpen('${kind}','${_a(id)}')">${head}</button>${meta}</div>`+
    (open?`<div class="ra-terms-b" id="raOrgBody">${raOrgBodyView(kind,id)}</div>`:'')+`</li>`;
  const isOpen=(k,id)=>O.open===k+':'+id;
  const cnt=(n,r)=>`<span class="ra-sub">${r}개 ${_e(RA_ORG.reg_word)} · ${n}회</span>`;
  let body='';
  if(O.v==='duty') return raDutyView();
  if(O.v==='units'){
    const U=raArr(d.units), by={}; U.forEach(u=>{ (by[u.parent||'']=by[u.parent||'']||[]).push(u); });
    const node=u=>row('unit',u.name,`<b>${_e(u.name)}</b>`,`<span class="ra-chip">${_e(u.kind||'조직')}</span>${cnt(u.n,u.regs)}`,isOpen('unit',u.name))+
      (raArr(by[u.name]).length?`<li class="ra-org-sub"><ul class="ra-terms">${by[u.name].filter(c=>hit(c.name)||raArr(by[c.name]).some(g=>hit(g.name))).map(node).join('')}</ul></li>`:'');
    const tops=[d.head,d.deputy].map(h=>({h, us:raArr(by[h]).filter(u=>hit(u.name)||raArr(by[u.name]).some(c=>hit(c.name)||raArr(by[c.name]).some(g=>hit(g.name))))}));
    body=U.length?tops.filter(t=>t.us.length).map(t=>`<div class="ra-org-h">${raIc('regs')}<b>${_e(t.h)}</b> 밑</div><ul class="ra-terms ra-org">${t.us.map(node).join('')}</ul>`).join('')||`<div class="ra-empty sm">찾는 이름이 없습니다.</div>`
      :`<div class="ra-empty sm">${raIc('search')}직제 조문(“○○ 밑에 △△을 둔다”, “1. ○○본부 : △△실, □□팀”)을 찾지 못했습니다.</div>`;
  }else if(O.v==='cmts'){
    const C=raArr(d.committees).filter(c=>hit(c.name)||hit(c.reg));
    body=`<ul class="ra-terms">`+C.map(c=>row('committee',c.id,`<b>${_e(c.name)}</b>`+(c.generic?`<small class="ra-sub">「${_e(c.reg)}」</small>`:''),
      (c.size?`<span class="ra-chip">${_e(c.size)}</span>`:'')+(c.chair?`<span class="ra-chip">위원장 ${_e(c.chair)}</span>`:'')+(c.verb?`<span class="ra-chip">${_e(c.verb)}</span>`:'')+
      `<span class="ra-sub">근거 「${_e(c.reg)}」 ${_e(raLbl(c.no))}${c.rules?` · 운영 「${_e(c.rules.reg)}」`:''}</span>`,isOpen('committee',c.id))).join('')+`</ul>`;
    if(!C.length) body=`<div class="ra-empty sm">찾는 위원회가 없습니다.</div>`;
  }else if(O.v==='roles'){
    const R=raArr(d.roles).filter(r=>hit(r.name));
    body=`<ul class="ra-terms">`+R.map(r=>row('role',r.name,`<b>${_e(r.name)}</b>`,`<span class="ra-chip">${_e(r.kind)}</span>${cnt(r.n,r.regs)}`,isOpen('role',r.name))).join('')+`</ul>`;
  }else if(O.v==='depts'){
    const D=raArr(d.depts).filter(x=>hit(x.name));
    body=`<div class="ra-hint">“인사담당부서”처럼 부서 이름 대신 역할로 가리킨 말입니다. 정의가 없으면 어느 부서인지 ${_e(RA_ORG.reg_word)}마다 달리 읽힐 수 있습니다.</div><ul class="ra-terms">`+
      D.map(x=>row('dept',x.name,`<b>${_e(x.name)}</b>`,(x.def?`<span class="ra-chip">정의 있음</span>`:`<span class="ra-chip warn">정의 없음</span>`)+cnt(x.n,x.regs),isOpen('dept',x.name))).join('')+`</ul>`;
  }else{
    const X=raArr(d.unknown).filter(x=>hit(x.name));
    body=`<div class="ra-note">${raIc('tip')}<span>직제(조직도)에 없는 본부·팀 이름입니다. 조직 개편 전의 이름이면 <b>일괄 정비</b>로 현재 이름으로 바꾸고, 사업·시험을 위한 한시 조직이면 그대로 두세요.</span></div><ul class="ra-terms">`+
      X.map(x=>row('unknown',x.name,`<b>${_e(x.name)}</b>`,`<span class="ra-sub">${x.regs.length}개 ${_e(RA_ORG.reg_word)} · ${x.n}회</span>`,isOpen('unknown',x.name))).join('')+`</ul>`;
  }
  return body;
}
async function raOrgLoad(){
  if(raOrgLoad._b) return; raOrgLoad._b=true;
  const d=await raGet('/api/regagent/org'); raOrgLoad._b=false; _raOrg=d; raOrgFirst(d); if(RA.tab==='org') raRerender('org');
}
// 조직도를 못 찾은 기관은 빈 보기 대신 내용이 있는 첫 보기부터 연다
function raOrgFirst(d){
  const st=(d&&d.stats)||{}, V=[['units','units'],['cmts','committees'],['roles','roles'],['depts','depts'],['duty','duties'],['unknown','unknown']];
  if(!d||!d.success||RA.org.v!=='units'||RA.org.q||st.units) return;
  const f=V.find(x=>st[x[1]]); if(f) RA.org.v=f[0];
}
let _raOrgT=0;
function raOrgSet(v){ RA.org.v=v; RA.org.open=''; if(v!=='duty') Object.assign(RA.org,{actor:'',act:''}); _raSave(); raRerender('org'); }
function raOrgQ(v){ RA.org.q=v; _raSave(); clearTimeout(_raOrgT); _raOrgT=setTimeout(()=>{ const el=document.getElementById('raOrgList'); if(el&&_raOrg) el.innerHTML=raOrgListView(_raOrg); else raRerender('org'); },RA.org.v==='duty'?350:200); }
function raOrgOpen(kind,id){ const k=kind+':'+id; RA.org.open=RA.org.open===k?'':k; _raSave(); raKeepFocus(()=>raRerender('org')); }
function raOrgGo(kind,id){ const v={unit:'units',committee:'cmts',role:'roles',dept:'depts',unknown:'unknown'}[kind]||'units'; Object.assign(RA.org,{v,q:'',open:kind+':'+id}); _raSave(); raTab('org'); }
function raOrgArts(arts){
  arts=raArr(arts); if(!arts.length) return '';
  return `<div class="ra-ih">나온 조문 <b>${arts.length}</b>${arts.length>=60?'+':''}</div><ul class="ra-terms-defs">`+arts.map(a=>`<li><div><b>「${_e(a.reg)}」 ${_e(raLbl(a.no))}</b>${a.title?`(${_e(a.title)})`:''} `+
    `<a class="ra-link" href="${raRegUrl(a.slug)}" target="_blank" rel="noopener">원문↗</a> <button class="ra-link" onclick="raAdvOpenReg('${_a(a.slug)}','${_a(a.reg)}','${_a(a.no)}')">내규 목록</button> <button class="ra-link" onclick="raRegsAmendArt('${_a(a.slug)}','${_a(a.reg)}','${_a(a.no)}')">개정</button></div>`+
    `<div class="ra-terms-def">${_e(a.snip)}</div></li>`).join('')+`</ul>`;
}
function raOrgBodyView(kind,id){
  const k=kind+':'+id, d=_raOrgItem[k]; if(!d){ raOrgLoadOne(kind,id); return raSpin('불러오는 중…'); }
  if(!d.success) return raErr(d.error||'불러오지 못했습니다.');
  const x=d.item, src=(s,l)=>s?`<div class="ra-row" style="margin:2px 0"><span class="ra-sub">${l}</span> <b>「${_e(s.reg)}」${s.no?' '+_e(raLbl(s.no)):''}</b> <a class="ra-link" href="${raRegUrl(s.slug)}" target="_blank" rel="noopener">원문↗</a></div>`:'';
  let h='';
  if(kind==='committee'){
    h=`<dl class="ra-org-dl">`+[['구성',x.size],['위원장',x.chair],['간사',x.secretary],[x.verb?x.verb+' 사항':'',raArr(x.functions).length?`<ol>${x.functions.map(f=>`<li>${_e(f)}</li>`).join('')}</ol>`:'']]
      .filter(([l,v])=>l&&v).map(([l,v])=>`<dt>${_e(l)}</dt><dd>${l.endsWith('사항')?v:_e(v)}</dd>`).join('')+`</dl>`+
      src({reg:x.reg,slug:x.slug,no:x.no},'설치 근거')+(x.rules?src(x.rules,'운영 내규'):'')+raArr(x.also).map(a=>src(a,'함께 둔 곳')).join('')+
      (!x.size&&!x.chair?`<div class="ra-hint">구성·위원장을 정한 문장을 찾지 못했습니다. 설치 근거 조문을 확인하세요.</div>`:'');
  }else if(kind==='unit'){
    h=(x.duty?`<div class="ra-terms-def">${_e(x.duty)}</div>`:'')+src(x.duty_src||x.src,x.duty?'분장 근거':'직제 근거')+
      `<div class="ra-row" style="margin:4px 0">${x.parent?`<span class="ra-sub">상위</span> ${raArr(_raOrg&&_raOrg.units).some(u=>u.name===x.parent)?`<button class="ra-link" onclick="raOrgGo('unit','${_a(x.parent)}')">${_e(x.parent)}</button>`:_e(x.parent)}`:''}`+
      (raArr(x.children).length?` <span class="ra-sub">· 하위</span> ${x.children.map(c=>`<button class="ra-link" onclick="raOrgGo('unit','${_a(c)}')">${_e(c)}</button>`).join(' ')}`:'')+` <span class="ra-sub">· 장</span> ${_e(x.head)}</div>`;
  }else if(kind==='dept'){
    h=raArr(x.defs).length?`<ul class="ra-terms-defs">${x.defs.map(f=>`<li><div><b>「${_e(f.reg)}」 ${_e(raLbl(f.no))}</b> 정의</div><div class="ra-terms-def">${_e(f.text)}</div></li>`).join('')}</ul>`
      :`<div class="ra-note">${raIc('tip')}<span>정의 조항이 없습니다. 여러 ${_e(RA_ORG.reg_word)}에서 쓰면 정의 조항에 “○○부서”란 어느 부서인지 밝혀 두면 해석이 갈리지 않습니다.</span></div>`;
  }else if(kind==='unknown'){
    h=`<div class="ra-row"><button class="svc-btn sm" onclick="raOrgBulk('${_a(x.name)}')">${raIc('bulk')}일괄 정비로 바꾸기</button></div>`;
  }
  const who=kind==='committee'?x.name:kind==='unit'?x.head:(kind==='role'||kind==='dept')?x.name:'';
  if(who) h+=`<div class="ra-row" style="margin:6px 0"><button class="svc-btn ghost sm" onclick="raOrgDuty('${_a(who)}')">${raIc('proc')}${_e(who)}의 권한·절차 보기</button></div>`;
  return h+raOrgArts(x.articles);
}
async function raOrgLoadOne(kind,id){
  const k=kind+':'+id; if(_raOrgItem[k]===0) return; _raOrgItem[k]=0;
  const d=await raPost('/api/regagent/org/item',{kind,id}); _raOrgItem[k]=d;
  const el=document.getElementById('raOrgBody'); if(el&&RA.org.open===k) el.innerHTML=raOrgBodyView(kind,id);
}
// ── 권한·절차(규정 온톨로지 3단계): 누가·무엇을·누구에게·언제 + 위임전결 별표 ──
let _raDuty=null;
const RA_MODAL={의무:'ok',재량:'',금지:'bad',규정:''};
function raDutyView(){
  const O=RA.org, key=JSON.stringify([O.q,O.actor,O.act]);
  if(!_raDuty||_raDuty.key!==key){ raDutyLoad(key); return raSpin('권한·절차를 찾는 중…'); }
  const d=_raDuty.d; if(!d.success) return raErr(d.error||'불러오지 못했습니다.');
  const chip=(k,v,n,on)=>`<button class="ra-chip btn${on?' on':''}" aria-pressed="${on}" onclick="raDutySet('${k}','${on?'':_a(v)}')">${_e(v)}${n!=null?` <b>${n}</b>`:''}</button>`;
  const actors=raArr(d.actors), acts=raArr(d.acts);
  let h=`<div class="ra-hint">조문 문장에서 주체(누가)·행위(승인·보고·심의 …)·상대(누구에게)·기한(언제)을 뽑았습니다. 위쪽 찾기 칸에 업무를 넣으면(예: 출장, 업무추진비) 그 업무의 조문과 전결권자를 함께 찾습니다.</div>`+
    `<div class="ra-regs-cats" aria-label="주체">${O.actor&&!actors.some(a=>a.name===O.actor)?chip('actor',O.actor,null,true):''}${actors.slice(0,16).map(a=>chip('actor',a.name,a.n,O.actor===a.name)).join('')}</div>`+
    (acts.length?`<div class="ra-regs-cats" aria-label="행위">${O.act&&!acts.some(a=>a.name===O.act)?chip('act',O.act,null,true):''}${acts.slice(0,14).map(a=>chip('act',a.name,a.n,O.act===a.name)).join('')}</div>`:'');
  const dl=raArr(d.delegations);
  if(dl.length){
    h+=`<div class="ra-ih">${raIc('ledger')}전결권자 <span class="ra-sub">「${_e(dl[0].reg)}」 별표 · ${dl.length}행</span> <a class="ra-link" href="${raRegUrl(dl[0].slug)}" target="_blank" rel="noopener">원문↗</a></div>`+
      `<div class="ra-tbl-wrap"><table class="ra-tbl ra-dlg"><thead><tr><th>업무</th><th>단위 업무</th><th>전결권자</th></tr></thead><tbody>`+
      dl.slice(0,80).map(x=>`<tr><td><small class="ra-sub">${_e(x.area)}</small><br>${_e(x.group)}</td><td>${_e(x.task||'')}</td><td><b>${_e(x.who)}</b>${x.note?` <small>(${_e(x.note)})</small>`:''}</td></tr>`).join('')+`</tbody></table></div>`;
  }
  const R=raArr(d.rels);
  h+=`<div class="ra-ih">${raIc('proc')}조문의 권한·절차 <b>${d.count}</b>${d.count>R.length?` <span class="ra-sub">(${R.length}건 표시)</span>`:''}</div>`;
  h+=R.length?`<ul class="ra-terms ra-duty">`+R.map(x=>`<li><div class="ra-terms-r"><b>${_e(x.actor)}</b>`+
      `<span class="ra-chip ${x.kind==='approve'?'hi':''}">${_e(x.act)}${x.kind==='approve'?'권자':''}</span>`+(x.target?`<span class="ra-sub">→ ${_e(x.target)}</span>`:'')+
      (x.when?`<span class="ra-chip warn">${_e(x.when)}</span>`:'')+(x.modal!=='규정'?`<span class="ra-chip ${RA_MODAL[x.modal]||''}">${_e(x.modal)}</span>`:'')+
      `<span class="ra-sub">「${_e(x.reg)}」 ${_e(raLbl(x.no))}${x.title?`(${_e(x.title)})`:''}</span>`+
      `<a class="ra-link" href="${raRegUrl(x.slug)}" target="_blank" rel="noopener">원문↗</a> <button class="ra-link" onclick="raAdvOpenReg('${_a(x.slug)}','${_a(x.reg)}','${_a(x.no)}')">내규 목록</button></div>`+
      `<div class="ra-terms-def">${_e(x.sent)}</div></li>`).join('')+`</ul>`
    :`<div class="ra-empty sm">${raIc('search')}조건에 맞는 조문이 없습니다.</div>`;
  return h;
}
async function raDutyLoad(key){
  if(raDutyLoad._k===key) return; raDutyLoad._k=key;
  const O=RA.org, d=await raPost('/api/regagent/duties',{q:O.q||'', actor:O.actor||'', act:O.act||''});
  raDutyLoad._k=''; _raDuty={key, d};
  if(RA.tab==='org'&&RA.org.v==='duty'){ const el=document.getElementById('raOrgList'); if(el) el.innerHTML=raOrgListView(_raOrg); }
}
function raDutySet(k,v){ RA.org[k]=v; if(k==='actor') RA.org.act=''; _raSave(); const el=document.getElementById('raOrgList'); raKeepFocus(()=>{ if(el&&_raOrg) el.innerHTML=raOrgListView(_raOrg); else raRerender('org'); }); }
function raDutyGo(q){ Object.assign(RA.org,{v:'duty',actor:'',act:'',q:String(q||'').split(/[\s(]/)[0].slice(0,20),open:''}); _raSave(); raTab('org'); }
function raOrgDuty(actor){ Object.assign(RA.org,{v:'duty',actor,act:'',q:'',open:''}); _raSave(); raTab('org'); }
function raOrgBulk(name){
  const x=raArr(_raOrg&&_raOrg.unknown).find(u=>u.name===name);
  Object.assign(RA.bulk,{old:name,neu:'',whole:true,res:null,sel:{},only:x?x.regs.map(r=>r.slug):null,reason:`직제에 없는 조직명 「${name}」을(를) 현재 조직명으로 바로잡으려는 것임.`});
  _raSave(); raTab('bulk'); _toast('바꿀 새 이름을 넣고 찾기를 누르세요.');
}

function raUpperView(){
  const U=RA.upper;
  const form=`<div class="ra-grid2"><label class="ra-f"><span>상위 법령명</span>${raIn('upper.law',U.law,'예) 공공기관의 운영에 관한 법률')}</label>`+
    `<label class="ra-f"><span>개정된 조문 ${raTip('쉼표로 구분(선택)')}</span>${raIn('upper.arts',U.arts,'예) 제31조, 제32조의2')}</label></div>`+
    `<div class="ra-grid2"><label class="ra-f"><span>개정 전 조문 ${raTip('선택 — 바뀐 용어를 찾아 영향 조문을 넓힙니다')}</span>${raTa('upper.old',U.old,'개정 전 조문을 붙여 넣으세요',4)}</label>`+
    `<label class="ra-f"><span>개정 후 조문</span>${raTa('upper.neu',U.neu,'개정 후 조문을 붙여 넣으세요',4)}</label></div>`+
    `<div class="ra-row"><button class="svc-btn yes" onclick="raUpperRun()">${raIc('search')}영향 조문 찾기</button>${raTip(`기관 내규 전체에서 이 법령(시행령·시행규칙 포함)을 인용하는 조문을 찾아 개정 후보로 보여 줍니다.`)}</div>`;
  return `<div class="ra-wide">${raSec(1,'상위법 개정 내용','',form)}${raSec(2,'개정 후보 조문','',`<div id="raUpper">${raUpperResView()}</div>`)}${raSec(3,'법령 조문 지도','',`<div id="raLawMap">${raLawMapView()}</div>`)}</div>`;
}
// ── 법령 조문 지도(규정 온톨로지 4단계): 법령 → 인용한 조 → 그 조를 인용한 내규 조문, 법제처 현행 조문과 대조 ──
let _raLawMap=null, _raLawMapItem={}, _raLawCur={};
function raLawMapView(){
  if(!_raLawMap){ raLawMapLoad(); return raSpin('법령 조문 지도를 만드는 중…'); }
  const d=_raLawMap; if(!d.success) return raErr(d.error||'불러오지 못했습니다.');
  const M=RA.upper.map=RA.upper.map||{q:'',open:''}, q=(M.q||'').replace(/\s+/g,'');
  const st=d.stats||{}, L=raArr(d.laws).filter(x=>!q||x.law.replace(/\s+/g,'').includes(q));
  return `<div class="ra-hint">${_e(RA_ORG.reg_word)}가 인용한 법령의 <b>조</b> 단위 연결입니다(「○○법」 제N조, 약칭 “법·영 제N조”, “같은 법 제N조”). 법령 ${st.laws}개 · 조 ${st.arts}개 · 인용 ${st.refs}곳.</div>`+
    `<div class="ra-regs-bar"><input class="ra-in" id="raLawMapQ" type="search" aria-label="법령 찾기" placeholder="법령명으로 찾기 (예: 공공기관, 근로기준법)" value="${_e(M.q||'')}" oninput="raLawMapQ(this.value)"></div>`+
    `<div id="raLawMapList">${raLawMapList(L)}</div>`;
}
function raLawMapList(L){
  const M=RA.upper.map;
  return L.length?`<ul class="ra-terms">`+L.slice(0,120).map(x=>{ const open=M.open===x.law;
    return `<li class="${open?'on':''}"><div class="ra-terms-r"><button class="ra-link ra-terms-t" aria-expanded="${open}" onclick="raLawMapOpen('${_a(x.law)}')"><b>${_e(x.law)}</b></button>`+
      `<span class="ra-sub">조 ${x.arts}개 · ${x.regs}개 ${_e(RA_ORG.reg_word)} · ${x.refs}곳</span></div>`+(open?`<div class="ra-terms-b" id="raLawMapBody">${raLawMapBody(x.law)}</div>`:'')+`</li>`; }).join('')+`</ul>`
    :`<div class="ra-empty sm">찾는 법령을 인용한 ${_e(RA_ORG.reg_word)}가 없습니다.</div>`;
}
function raLawMapBody(law){
  const d=_raLawMapItem[law]; if(!d){ raLawMapLoadOne(law); return raSpin('불러오는 중…'); }
  if(!d.success) return raErr(d.error||'불러오지 못했습니다.');
  const cur=_raLawCur[law];
  const st=a=>{ if(!cur||cur===0||!cur.ok) return ''; const c=cur.map[a.art];
    if(!c) return `<span class="ra-chip bad" title="현행 법령에 이 조가 없습니다">현행에 없음</span>`;
    if(c.del) return `<span class="ra-chip bad" title="현행 법령에서 삭제된 조입니다">삭제된 조</span>`;
    return `<span class="ra-chip ok">현행 ${_e(c.title||'있음')}</span>`; };
  const bad=cur&&cur.ok?raArr(d.arts).filter(a=>!cur.map[a.art]||cur.map[a.art].del).length:0;
  return `<div class="ra-row" style="margin:0 0 6px">`+
    (cur===0?raSpin('법제처에서 현행 조문을 불러오는 중…'):cur&&!cur.ok?`<span class="ra-hint">${_e(cur.err)}</span>`:
      cur?`<span class="ra-chip ${bad?'bad':'ok'}">${bad?`인용 조 ${bad}곳 확인 필요`:'인용한 조가 모두 현행에 있습니다'}</span><span class="ra-sub">${_e(cur.name)}${cur.date?` · 시행 ${_e(raDateStr(String(cur.date).replace(/^(\d{4})(\d{2})(\d{2})$/,'$1-$2-$3'))||cur.date)}`:''}</span>`
      :`<button class="svc-btn ghost sm" onclick="raLawCurLoad('${_a(law)}')">${raIc('check')}법제처 현행 조문과 대조</button>`)+
    ` ${raLawLink(law)}</div><ul class="ra-terms-defs">`+raArr(d.arts).map(a=>{ const c=cur&&cur.ok&&cur.map[a.art];
      return `<li><div><b>${_e(a.label)}</b> ${st(a)} <span class="ra-sub">${a.refs.length}곳 인용</span> <button class="ra-link" onclick="raLawMapUpper('${_a(law)}','${_a(a.label)}')">${raIc('upper')}이 조가 바뀌면</button></div>`+
        (c&&c.text?`<details class="ra-lawcur"><summary>현행 조문 보기</summary><div class="ra-terms-def">${_e(c.text.slice(0,900))}</div></details>`:'')+
        `<ul class="ra-lawrefs">${a.refs.map(r=>`<li><b>「${_e(r.reg)}」 ${_e(raLbl(r.no))}</b>${r.title?`(${_e(r.title)})`:''} <a class="ra-link" href="${raRegUrl(r.slug)}" target="_blank" rel="noopener">원문↗</a> <button class="ra-link" onclick="raRegsAmendArt('${_a(r.slug)}','${_a(r.reg)}','${_a(r.no)}')">개정</button><div class="ra-sub">${_e(r.snip)}</div></li>`).join('')}</ul></li>`; }).join('')+`</ul>`;
}
async function raLawMapLoad(){ if(raLawMapLoad._b) return; raLawMapLoad._b=true; const d=await raGet('/api/regagent/lawlinks'); raLawMapLoad._b=false; _raLawMap=d; raLawMapRedraw(); }
function raLawMapRedraw(){ const el=document.getElementById('raLawMap'); if(el&&RA.tab==='upper') raKeepFocus(()=>{ el.innerHTML=raLawMapView(); }); }
let _raLawMapT=0;
function raLawMapQ(v){ RA.upper.map.q=v; _raSave(); clearTimeout(_raLawMapT); _raLawMapT=setTimeout(()=>{ const el=document.getElementById('raLawMapList'); const q=v.replace(/\s+/g,''); if(el&&_raLawMap) el.innerHTML=raLawMapList(raArr(_raLawMap.laws).filter(x=>!q||x.law.replace(/\s+/g,'').includes(q))); },200); }
function raLawMapOpen(law){ const M=RA.upper.map; M.open=M.open===law?'':law; _raSave(); raLawMapRedraw(); }
async function raLawMapLoadOne(law){
  if(_raLawMapItem[law]===0) return; _raLawMapItem[law]=0;
  _raLawMapItem[law]=await raPost('/api/regagent/lawlinks',{law});
  const el=document.getElementById('raLawMapBody'); if(el&&RA.upper.map.open===law) el.innerHTML=raLawMapBody(law);
}
// 법제처 현행 조문과 대조 — 인용한 조가 지금 법령에 있는지, 삭제됐는지
async function raLawCurLoad(law){
  _raLawCur[law]=0; const el=()=>document.getElementById('raLawMapBody'); if(el()) el().innerHTML=raLawMapBody(law);
  let r;
  try{
    const d=await raGet('/api/law/articles?name='+encodeURIComponent(law));
    const arts=raArr(d.articles).filter(a=>a.type!=='header'&&a['조문번호']);
    if(d.error||!arts.length) r={ok:false, err:d.error||d.message||'법제처에서 조문을 받지 못했습니다.'};
    else{
      const map={};
      arts.forEach(a=>{ const lbl=String(a['조문표시번호']||('제'+a['조문번호']+'조')).replace(/\s+/g,''), m=lbl.match(/^제(\d+)조(?:의(\d+))?/); if(!m) return;
        const k=m[1]+(m[2]?'의'+m[2]:''), t=String(a['조문내용']||'').trim();
        if(map[k]&&!map[k].del) return;
        map[k]={title:a['조문제목']||'', text:t, del:/^(?:제\s*\d+\s*조(?:의\s*\d+)?\s*)?삭제\s*(?:[<＜(（][^>＞)）]*[>＞)）])?\s*$/.test(t)}; });
      r={ok:true, map, name:d.law_name||law, date:d.law_date||''};
      if((d.law_name||law).replace(/\s+/g,'')!==law.replace(/\s+/g,'')) r={ok:false, err:`「${law}」${raEul(law)} 찾지 못했습니다(가장 가까운 이름: 「${d.law_name}」). 법령명이 바뀌었는지 확인하세요.`};
    }
  }catch(e){ r={ok:false, err:'법제처 연결에 실패했습니다.'}; }
  _raLawCur[law]=r; if(el()&&RA.upper.map.open===law) el().innerHTML=raLawMapBody(law);
}
function raLawMapUpper(law,label){ Object.assign(RA.upper,{law,arts:label,old:'',neu:''}); _raSave(); raRerender('upper'); window.scrollTo(0,0); setTimeout(raUpperRun,50); }
async function raUpperRun(){
  const U=RA.upper; if(!U.law.trim()){ _toast('상위 법령명을 입력하세요.'); return; }
  const box=document.getElementById('raUpper'); if(box) box.innerHTML=raSpin('내규 전체에서 인용 조문을 찾는 중…');
  const arts=raArtList(U.arts);
  const d=await raPost('/api/regagent/upper',{law:U.law, arts, old:U.old, new:U.neu});
  if(!d.success){ if(box) box.innerHTML=raErr(d.error||'분석 실패'); return; }
  d.q={law:U.law, arts:U.arts, old:U.old, neu:U.neu};             // 결과를 만든 입력(개정 연결·갱신 안내에 쓴다)
  U.res=d; _raSave(); if(box) box.innerHTML=raUpperResView();
}
function raUpperStale(){ const U=RA.upper, q=U.res&&U.res.q; return !!q&&(q.law!==U.law||q.arts!==U.arts||q.old!==U.old||q.neu!==U.neu); }
function raUpperStaleSync(){ const el=document.getElementById('raUpperStale'); if(el) el.hidden=!raUpperStale(); }
function raUpperResView(){
  const R=RA.upper.res; if(!R) return `<div class="ra-empty sm">${raIc('upper')}법령명을 넣고 “영향 조문 찾기”</div>`;
  if(!R.count) return `<div class="ra-ok">「${_e(R.law)}」${raEul(R.law)} 인용하는 내규 조문이 없습니다.</div>`;
  const groups={}; R.candidates.forEach(c=>{ (groups[c.reg]=groups[c.reg]||{slug:c.slug,items:[]}).items.push(c); });
  const gl=Object.entries(groups).map(([reg,g])=>{ const hi=g.items.filter(c=>c.specific.length||c.terms.length).length; return {l:reg,parts:[{n:hi,tone:'bad',l:'우선 검토'},{n:g.items.length-hi,tone:'acc',l:'인용'}]}; });
  const q=R.q||{law:R.law};
  return `<div class="ra-stale" id="raUpperStale" ${raUpperStale()?'':'hidden'}>${raIc('info')}입력을 바꿨습니다. 아래 결과는 「${_e(q.law)}」 기준입니다 — “영향 조문 찾기”를 다시 누르세요.</div>`+
    `<div class="ra-row ra-uplaw">${raLawLink(q.law)}<button class="ra-chip btn" onclick="raLawRelOpen('${_a(q.law)}')">${raIc('upper')}관련 법령(상·하위법·준용·피준용)</button><span class="ra-hint">시행령·시행규칙이나 준용하는 법령도 함께 바뀌었는지 확인하세요.</span></div><div class="ra-lawrel" data-law="${_e(q.law)}">${_raLawRel[q.law]?raLawRelView(q.law):''}</div>`+
    (R.truncated?`<div class="ra-meta">관련도 높은 ${R.candidates.length}개 조문만 표시합니다(전체 ${R.count}개). 법령명과 개정 조문을 더 좁혀 보세요.</div>`:'')+
    `<div class="ra-split"><div>`+raStats([{v:R.count,l:'인용 조문',ic:'doc',tone:'acc'},{v:R.reg_count,l:RA_ORG.reg_word,ic:'bulk',tone:'acc'},{v:R.high,l:'우선 검토',ic:'alert',tone:R.high?'bad':'ok',tip:'개정된 조문을 직접 인용하거나 바뀐 용어를 쓰는 조문'}])+
    raStack([{n:R.high,l:'우선 검토',tone:'bad'},{n:R.count-R.high,l:'법령명만 인용',tone:'acc'}],'후보 구성')+
    `</div><div>`+(gl.length>1?raBars(gl.slice(0,8),'','내규별 개정 후보'):'')+`</div></div>`+
    (R.removed_terms.length?`<div class="ra-meta">바뀐 용어 ${R.removed_terms.map(t=>`<span class="ra-chip warn">${_e(t)}</span>`).join('')}</div>`:'')+
    `<div class="ra-detg">`+Object.entries(groups).map(([reg,g])=>`<div class="ra-simc"><div class="ra-simc-h"><b>「${_e(reg)}」</b><span class="ra-sub">${g.items.length}개 조문</span><a class="ra-link" href="${raRegUrl(g.slug)}" target="_blank" rel="noopener">원문</a>`+
      (g.items.length>1?`<button class="svc-btn yes sm ra-upall" onclick="raUpperToAmend('${_a(g.slug)}','${_a(g.items.map(c=>c.no).join('|'))}')" title="이 ${_e(RA_ORG.reg_word)}의 후보 조문 ${g.items.length}개를 한 번에 고치기 단계로 가져갑니다">${raIc('amend')}${g.items.length}개 조문 모두 개정</button>`:'')+`</div>`+
      g.items.map(c=>`<div class="ra-cand${(c.specific.length||c.terms.length)?' hi':''}"><div><b>${_e(raLbl(c.no))}(${_e(c.title)})</b> `+
        `${c.specific.map(s=>`<span class="ra-chip hi">${_e(s)}</span>`).join('')}${c.terms.map(s=>`<span class="ra-chip warn">용어: ${_e(s)}</span>`).join('')}${!c.specific.length&&!c.terms.length?c.cites.slice(0,2).map(s=>`<span class="ra-chip">${_e(s)}</span>`).join(''):''}`+
        `<button class="svc-btn sm" style="margin:0 0 0 6px" onclick="raUpperToAmend('${_a(c.slug)}','${_a(c.no)}')">${raIc('amend')}${g.items.length>1?'이 조만 개정':'개정'}</button></div><div class="ra-snip">${_e(c.snippet)}</div></div>`).join('')+`</div>`).join('')+`</div>`;
}
function raAmendStart(slug, title, o){
  o=o||{}; const A=RA.amend;
  if(A.slug!==slug||o.fresh){ raGenBump('amend'); const keep={abbr:A.abbr, lawStyle:A.lawStyle};
    RA.amend=Object.assign(_raBlank().amend, keep, {src:'reg', slug, title}); }
  const B=RA.amend;
  (o.sel||[]).forEach(no=>{ if(no) B.sel[no]=true; });
  if(o.intent&&(!B.intent||o.force)) B.intent=o.intent;
  if(o.refText!=null) B.refText=o.refText;
  if(o.subs&&o.subs.length) B.pendingSubs=o.subs;          // 조문을 불러온 뒤 수정안으로 넣는다(raApplySubs)
  if(o.sel||o.intent) B.step=o.intent&&(o.sel||[]).length?1:0;          // 넘겨받은 조문·의도가 보이는 단계로
  _raArts=null; RA.tab='amend'; _raSave(); openRegAgent();
}
// “제31조 제2항, 32조의2” → ['31','32의2'] (항·호 번호는 버린다). 조 표기가 없으면 쉼표로 나눈 숫자만
function raArtList(t){
  const s=String(t||''); const m=s.match(/제?\s*\d+\s*조(?:\s*의\s*\d+)?/g);
  return [...new Set((m||s.split(/[,，\s]+/).filter(x=>/^제?\d+(?:의\d+)?$/.test(x))).map(raNormNo).filter(Boolean))];
}
function raUpperToAmend(slug, nos){
  const R=RA.upper.res, U=R.q||{law:R.law, arts:(R.arts||[]).map(raLbl).join(', ')};   // 결과를 만든 입력 기준(입력란은 그 뒤 바뀌었을 수 있다)
  const reg=(R.candidates.find(c=>c.slug===slug)||{}).reg||'';
  const arts=U.arts?` ${U.arts}`:'';
  const sel=(Array.isArray(nos)?nos:String(nos||'').split('|')).map(x=>String(x).trim()).filter(Boolean);   // 'a|b|c' — 한 내규의 후보 조문 전부
  raAmendStart(slug, reg, {sel, force:true, intent:`상위법 「${U.law}」${arts} 개정 내용을 반영하여 인용 조문과 관련 내용을 정비`,
    refText:[U.old?`[개정 전] ${U.old}`:'', U.neu?`[개정 후] ${U.neu}`:''].filter(Boolean).join('\n').slice(0,3000)});
}

// ══════════════════════════════════════════════════════════════════════════
// 전체 점검
// ══════════════════════════════════════════════════════════════════════════
function raCheckView(){
  const C=RA.check;
  const one=`<div class="ra-row"><input id="raChkReg" class="ra-in" list="raRegList" aria-label="점검할 ${_e(RA_ORG.reg_word)}명" style="max-width:320px" placeholder="내규명 (예: 인사규정)" value="${_e(C.reg||'')}" onkeydown="if(event.key==='Enter')raCheckOne()"><datalist id="raRegList"></datalist><button class="svc-btn" onclick="raCheckOne()">이 내규 점검</button></div><div id="raChkOne">${C.one?raCheckOneView(C.one):''}</div>`;
  const all=`<div class="ra-row"><button class="svc-btn yes" onclick="raCheckAll()">${raIc('check')}기관 내규 전체 점검</button>${raTip(`모든 내규에서 없는 조문 인용·현행 목록에 없는 내규명·구 명칭(재단·이사장 등)·조 번호 중복을 찾습니다.`)}</div>`;
  return `<div class="ra-wide">${raPair(raSec(1,'전체 점검','',all),raSec(2,'내규 하나 자세히 점검',raTip('항·호 순서, 표기, 부칙, 별표 인용까지'),one))}<div id="raChkAll">${raCheckAllView()}</div>`+
    raSec(3,'같은 문장, 다른 수치',raTip('문장은 같은데 숫자(금액·일수·기간·비율)만 다른 곳입니다. 같은 내규 안·규정과 시행세칙·서로 인용하는 내규 사이는 한쪽만 고친 것으로 의심되고, 관계없는 내규 사이는 기관 안 기준이 다른 곳입니다.'),`<div id="raCfAll">${raCfAllView()}</div>`)+`</div>`;
}
let _raCfAll=null;
async function raCfAllLoad(){ const d=await raGet('/api/regagent/conflicts'); _raCfAll=d&&d.success?d:{error:(d&&d.error)||'불러오지 못했습니다'};
  const box=document.getElementById('raCfAll'); if(box) box.innerHTML=raCfAllView(); }
function raCfAllView(){
  if(!_raCfAll){ setTimeout(()=>raOnce('cfAll', raCfAllLoad),0); return raSpin('내규 전체에서 같은 문장을 견주는 중…'); }
  if(_raCfAll.error) return raErr(_raCfAll.error);
  const pair=c=>`<li class="ra-cfp"><div>${raCfPlace(c.a)} <span class="ra-sub">${raCfVals(c.a.vals)}</span><div class="ra-cf-t">${_e(c.a.text)}</div></div>`+
    `<div>${raCfPlace(c.b)} <span class="ra-sub">${raCfVals(c.b.vals)}</span><div class="ra-cf-t">${_e(c.b.text)}</div></div></li>`;
  const M=raArr(_raCfAll.mismatch), D=raArr(_raCfAll.differ);
  return raStats([{v:M.length,l:'불일치 의심',tone:M.length?'bad':'ok'},{v:D.length,l:'기준 차이(다른 내규)',tone:D.length?'warn':'ok'}])+
    (M.length?`<h3 class="ra-ih">불일치 의심: 같은 ${_e(RA_ORG.reg_word)}·관련 ${_e(RA_ORG.reg_word)} 사이</h3><ul class="ra-cf-l">${M.map(pair).join('')}</ul>`:`<div class="ra-ok">${raIc('tick')}같은 ${_e(RA_ORG.reg_word)} 안이나 관련 ${_e(RA_ORG.reg_word)} 사이에 수치가 어긋난 문장이 없습니다.</div>`)+
    (D.length?`<h3 class="ra-ih">기준 차이: 관계없는 ${_e(RA_ORG.reg_word)} 사이</h3><ul class="ra-cf-l">${D.map(pair).join('')}</ul><div class="ra-hint">오류가 아닐 수 있습니다. 같은 사항이면 기준을 맞출지 검토하세요.</div>`:'');
}
function raCheckAll(){ return raOnce('checkAll', _raCheckAll); }
async function _raCheckAll(){
  const box=document.getElementById('raChkAll'); if(box) box.innerHTML=raSpin('기관 내규 전체를 점검하는 중…');
  const d=await raPost('/api/regagent/lint',{all:true});
  if(!d.success){ if(box) box.innerHTML=raErr(d.error||'점검 실패'); return; }
  RA.check.res=d; _raSave(); if(box) box.innerHTML=raCheckAllView();
}
function raCheckAllView(){
  const R=RA.check.res; if(!R) return '';
  const ok=Math.max(0,R.checked-R.regs.length);
  const top=[...R.regs].sort((x,y)=>(y.errors-x.errors)||(y.count-x.count)).slice(0,10);
  return raSec(3,'전체 점검 결과','',raStats([{v:R.checked,l:'점검한 내규',ic:'doc',tone:'acc'},{v:R.regs.length,l:'문제 있는 내규',ic:'alert',tone:R.regs.length?'warn':'ok'},{v:R.total.error||0,l:'오류',ic:'bad',tone:(R.total.error||0)?'bad':'ok'},{v:R.total.warn||0,l:'주의',ic:'alert',tone:(R.total.warn||0)?'warn':'ok'}])+
    `<div class="ra-grid2 ra-chk2"><div><div class="ra-ih">내규 상태</div>${raStack([{n:ok,l:'이상 없음',tone:'ok'},{n:R.regs.filter(r=>!r.errors).length,l:'주의만',tone:'warn'},{n:R.regs.filter(r=>r.errors).length,l:'오류 있음',tone:'bad'}],'내규 상태')}</div>`+
    `<div><div class="ra-ih">문제가 많은 내규 Top ${top.length}</div>${raBars(top.map(r=>({l:r.reg,parts:[{n:r.errors||0,tone:'bad',l:'오류'},{n:Math.max(0,r.count-(r.errors||0)),tone:'warn',l:'주의·제안'}]})),'건','내규별 문제 수')}</div></div>`+
    `<div class="ra-detg">`+R.regs.map(r=>`<details class="ra-det"${r.errors?' open':''}><summary><b>「${_e(r.reg)}」</b> ${r.errors?`<span class="ra-chip hi">오류 ${r.errors}</span>`:''}<span class="ra-chip">${r.count}건</span> <a class="ra-link" href="${raRegUrl(r.slug)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">원문</a> <button class="ra-link" onclick="event.preventDefault();raCheckToAmend('${_a(r.slug)}','${_a(r.reg)}')">개정 작업</button></summary>${raLintView(r.issues,null,true)}</details>`).join('')+`</div>`);
}
async function raCheckOne(){
  const v=((document.getElementById('raChkReg')||{}).value||'').trim(); if(!v){ _toast('내규명을 입력하세요.'); return; }
  RA.check.reg=v; const box=document.getElementById('raChkOne'); if(box) box.innerHTML=raSpin('점검 중…');
  const d=await raPost('/api/regagent/lint',{reg:v});
  if(!d.success){ if(box) box.innerHTML=raErr(d.error||'점검 실패'); return; }
  RA.check.one=d; _raSave(); if(box) box.innerHTML=raCheckOneView(d);
}
function raCheckOneView(d){ return `<div class="ra-ih">「${_e(d.reg)}」</div>`+raLintView(d.issues)+
  ((d.issues||[]).length?`<div class="ra-row"><button class="svc-btn sm" onclick="raCheckToAmend('${_a(d.slug||'')}','${_a(d.reg||'')}')">${raIc('amend')}지적된 조문으로 개정 작업</button></div>`:''); }
// 점검·건강검진·인용 관계 → 개정: 지적된 조문을 미리 체크하고 개정 의도를 채운다
function raCheckToAmend(slug, title){
  const pools=[...((_raHealth&&_raHealth.rows)||[]), ...((RA.check.res&&RA.check.res.regs)||[])];
  let iss=(pools.find(x=>x.slug===slug)||{}).issues||[];
  if(!iss.length&&RA.check.one&&RA.check.one.reg===title) iss=RA.check.one.issues||[];
  iss=iss.filter(i=>i.level!=='info');
  const nos=[...new Set(iss.map(i=>raNormNo(i.no)).filter(Boolean))].slice(0,12);
  const kinds=[...new Set(iss.map(i=>({ref:'없는 조문 인용',xref:'다른 내규 조문 인용',deleg:'시행세칙 위임',dup:'조 번호 중복',order:'조 번호 순서',regname:'내규 명칭',lawname:'법령 명칭',stale:'구 명칭',gap:'결번',title:'조 제목',hang:'항 번호',ho:'호 번호',addenda:'부칙'})[i.code]).filter(Boolean))];
  raAmendStart(slug, title, {sel:nos, intent:kinds.length?`점검 결과 정비: ${kinds.slice(0,4).join('·')}`:''});
}

// ══════════════════════════════════════════════════════════════════════════
// 인용 관계망 — 「내규명」 인용으로 이어진 내규 관계. 많이 인용되는 내규(개정 시 파급 큼)·옛 명칭 인용을 찾는다
// ══════════════════════════════════════════════════════════════════════════
const RA_CAT_ORDER=['정관','규정','규칙','세칙','예규','매뉴얼'];
let _raGraph=null;
async function raGraphLoad(){
  if(_raBusy.graph) return; _raBusy.graph=true;
  try{ await _raGraphLoad(); } finally{ _raBusy.graph=false; }
}
async function _raGraphLoad(){
  const box=document.getElementById('raGraph'); if(box) box.innerHTML=raSpin('내규 사이의 인용 관계를 분석하는 중…');
  const d=await raGet('/api/regagent/graph');
  if(!d||!d.success){ if(box) box.innerHTML=raErr((d&&d.error)||'분석 실패'); return; }
  const order=n=>{ const i=RA_CAT_ORDER.indexOf(n.category); return i<0?RA_CAT_ORDER.length:i; };
  d.nodes.forEach((n,i)=>{ n.i=i; n.cites=[]; n.citedBy=[]; });
  d.edges.forEach(e=>{ d.nodes[e.s].cites.push({j:e.t,n:e.n}); d.nodes[e.t].citedBy.push({j:e.s,n:e.n}); });
  d.ring=[...d.nodes].sort((a,b)=>order(a)-order(b)||a.title.localeCompare(b.title,'ko'));
  _raGraph=d;
  const G=RA.graph=RA.graph||{sel:''};
  if(!d.nodes.some(n=>n.slug===G.sel)){ const hub=[...d.nodes].sort((a,b)=>b.in-a.in)[0]; G.sel=hub?hub.slug:''; }
  raRerender('graph');
}
function raGraphSel(slug){ RA.graph=RA.graph||{}; RA.graph.sel=slug; _raSave(); const y=window.scrollY; raKeepFocus(()=>raRerender('graph')); window.scrollTo(0,y); }
// 영향 범위: 고른 내규를 가운데 두고, 왼쪽에 이를 인용하는 내규(개정 때 함께 검토), 오른쪽에 이 내규가 인용하는 내규
function raGraphPick(v){ const d=_raGraph; if(!d) return; const k=x=>String(x).replace(/\s+/g,'');
  const n=d.nodes.find(x=>k(x.title)===k(v)); if(n) raGraphSel(n.slug); else if(v.trim()) _toast(`「${v}」${raEul(v)} 목록에서 찾지 못했습니다.`); }
function raGraphFocus(d, sel){
  const S=d.nodes.find(n=>n.slug===sel);
  const hubs=[...d.nodes].sort((a,b)=>b.in-a.in).filter(n=>n.in).slice(0,8);
  const pick=`<div class="ra-row ra-gpick"><label class="ra-f" style="margin:0;min-width:260px;flex:1"><span>${_e(RA_ORG.reg_word)} 고르기</span>`+
    `<input class="ra-in" list="raGraphList" placeholder="${_e(RA_ORG.reg_word)}명을 입력하세요" value="${S?_e(S.title):''}" onchange="raGraphPick(this.value)"></label>`+
    `<datalist id="raGraphList">${d.nodes.map(n=>`<option value="${_e(n.title)}">`).join('')}</datalist></div>`+
    `<div class="ra-regs-cats" aria-label="많이 인용되는 ${_e(RA_ORG.reg_word)}">${hubs.map(n=>`<button class="ra-chip btn${S&&n.i===S.i?' on':''}" onclick="raGraphSel('${_a(n.slug)}')">${_e(n.title)} <b>${n.in}</b></button>`).join('')}</div>`;
  if(!S) return pick+`<div class="ra-empty sm">${_e(RA_ORG.reg_word)}를 고르면 개정할 때 함께 볼 ${_e(RA_ORG.reg_word)}를 보여 줍니다.</div>`;
  const dot=()=>'';
  const item=x=>{ const n=d.nodes[x.j]; return `<li><button class="ra-link" onclick="raGraphSel('${_a(n.slug)}')">${dot(n)}${_e(n.title)}</button>${x.n>1?`<span class="ra-chip">${x.n}회</span>`:''}</li>`; };
  const list=(arr,empty)=>arr.length?`<ul class="ra-gf-l">${[...arr].sort((a,b)=>b.n-a.n).map(item).join('')}</ul>`:`<div class="ra-mu ra-gp-0">${empty}</div>`;
  // 간접 영향: 이 내규를 인용하는 내규를 다시 인용하는 내규(한 단계 더)
  const direct=new Set(S.citedBy.map(x=>x.j)); const ind=new Map();
  S.citedBy.forEach(x=>d.nodes[x.j].citedBy.forEach(y=>{ if(y.j!==S.i&&!direct.has(y.j)) ind.set(y.j,(ind.get(y.j)||0)+1); }));
  const indL=[...ind.keys()].map(j=>d.nodes[j]).sort((a,b)=>a.title.localeCompare(b.title,'ko'));
  const brk=d.broken.filter(b=>b.from===S.slug);
  const left=`<div class="ra-gf-c"><div class="ra-ih"><i class="ra-gk in"></i>이 ${_e(RA_ORG.reg_word)}를 인용하는 ${_e(RA_ORG.reg_word)} <b>${S.citedBy.length}</b> ${raTip('이 '+RA_ORG.reg_word+'의 조문·명칭을 바꾸면 함께 고쳐야 할 수 있습니다(개정 영향 분석에서 조문 단위로 확인).')}</div>${list(S.citedBy,'없음 — 개정해도 다른 '+RA_ORG.reg_word+'에 미치는 영향이 없습니다')}`+
    (indL.length?`<details class="ra-det"><summary>간접 영향 ${indL.length}개 ${_e(RA_ORG.reg_word)} <span class="ra-sub">위 ${_e(RA_ORG.reg_word)}를 다시 인용</span></summary><div class="ra-regs-cats">${indL.map(n=>`<button class="ra-chip btn" onclick="raGraphSel('${_a(n.slug)}')">${_e(n.title)}</button>`).join('')}</div></details>`:'')+`</div>`;
  const mid=`<div class="ra-gf-m"><div class="ra-gf-card">${dot(S)}<div><b>「${_e(S.title)}」</b><div class="ra-sub">${_e(S.category)}${RA_VR}${_e(S.revision||'')}</div></div></div>`+
    `<div class="ra-gf-n"><span><b>${S.citedBy.length}</b>인용받음</span><span><b>${S.cites.length}</b>인용함</span><span class="${brk.length?'bad':''}"><b>${brk.length}</b>명칭 확인</span></div>`+
    (brk.length?`<ul class="ra-gp-l">${brk.map(b=>`<li>「${_e(b.name)}」${b.near?` → 「${_e(b.near)}」`:''} <span class="ra-chip ${b.kind==='stale'?'warn':'hi'}">${b.kind==='stale'?'옛 명칭':'목록에 없음'}</span></li>`).join('')}</ul>`:'')+
    `<div class="ra-row" style="justify-content:center;margin-top:8px"><button class="svc-btn sm yes" onclick="raCheckToAmend('${_a(S.slug)}','${_a(S.title)}')">${raIc('amend')}개정 작업</button><a class="ra-link" href="${raRegUrl(S.slug)}" target="_blank" rel="noopener">원문</a></div></div>`;
  const right=`<div class="ra-gf-c"><div class="ra-ih"><i class="ra-gk out"></i>이 ${_e(RA_ORG.reg_word)}가 인용하는 ${_e(RA_ORG.reg_word)} <b>${S.cites.length}</b></div>${list(S.cites,'없음')}</div>`;
  return pick+`<div class="ra-gflow">${left}<div class="ra-gf-a" aria-hidden="true">→</div>${mid}<div class="ra-gf-a" aria-hidden="true">→</div>${right}</div>`;
}
function raGraphBulk(oldName, newName){
  const from=((typeof _raGraph!=='undefined'&&_raGraph&&_raGraph.broken)||[]).filter(b=>b.name===oldName).map(b=>b.from);
  Object.assign(RA.bulk,{old:oldName,neu:newName,whole:true,res:null,sel:{},only:from.length?from:null,reason:`「${oldName}」의 명칭이 「${newName}」${raRo(newName)} 바뀜에 따라 이를 인용하는 ${RA_ORG.reg_word}를 일괄 정비하려는 것임.`});
  RA.tab='bulk'; _raSave(); openRegAgent(); setTimeout(raBulkRun,50);
}
function raGraphSeg(){ const m=(RA.graph||{}).mode==='law';
  return `<div class="ra-row ln-mode"><div class="ra-seg" role="group" aria-label="관계 보기"><button class="${m?'':'on'}" aria-pressed="${!m}" onclick="raGraphMode('')">${_e(RA_ORG.reg_word)} ↔ ${_e(RA_ORG.reg_word)}</button><button class="${m?'on':''}" aria-pressed="${m}" onclick="raGraphMode('law')">법령 ↔ ${_e(RA_ORG.reg_word)}</button></div></div>`; }
function raGraphView(){
  if((RA.graph||{}).mode==='law') return `<div class="ra-wide" id="raGraph">${raGraphSeg()}${raLawNetView()}</div>`;
  if(!_raGraph){ setTimeout(raGraphLoad,0); return `<div class="ra-wide" id="raGraph">${raSpin('인용 관계 준비 중…')}</div>`; }
  const d=_raGraph, G=RA.graph||{sel:''}, st=d.stats;
  const hubs=[...d.nodes].sort((a,b)=>b.in-a.in).filter(n=>n.in).slice(0,10);
  const top=hubs[0];
  // 명칭 오류: 같은 이름끼리 묶어 일괄 정비로 넘긴다
  const grp={}; d.broken.forEach(b=>{ const g=grp[b.name]=grp[b.name]||{name:b.name,near:b.near,kind:b.kind,regs:0,count:0}; g.regs++; g.count+=b.count; });
  const bl=Object.values(grp).sort((a,b)=>b.regs-a.regs||b.count-a.count);
  return `<div class="ra-wide" id="raGraph">`+raGraphSeg()+
    raStats([{v:st.regs,l:RA_ORG.reg_word,ic:'doc',tone:'acc'},{v:st.edges,l:'인용 관계',ic:'graph',tone:'acc'},{v:top?top.in:0,l:top?`최다 인용 「${top.title}」`:'최다 인용',ic:'bulk',tone:'warn',tip:'인용이 많을수록 개정 시 함께 검토할 내규가 많습니다'},{v:st.isolated,l:'다른 내규와 연결 없음',ic:'info',tone:'n'},{v:st.broken,l:'옛 명칭·없는 내규명 인용',ic:'alert',tone:st.broken?'bad':'ok'}])+
    raSec(1,'개정 영향 범위',raTip('고른 '+RA_ORG.reg_word+'를 가운데에 두고, 왼쪽은 이 '+RA_ORG.reg_word+'를 「명칭」으로 인용하는 '+RA_ORG.reg_word+'(개정·폐지·명칭 변경 때 함께 검토), 오른쪽은 이 '+RA_ORG.reg_word+'가 인용하는 '+RA_ORG.reg_word+'입니다.'),raGraphFocus(d,G.sel))+
    raPair(raSec(2,'많이 인용되는 내규 Top 10',raTip('개정·폐지·명칭 변경 때 파급이 큰 내규입니다. 막대를 누르면 위에서 영향 범위를 봅니다.'),
        raBars(hubs.map(n=>({l:n.title,n:n.in,tone:n.in>=20?'warn':'acc',go:`raGraphSel('${_a(n.slug)}')`})),'','많이 인용되는 내규')),
      raSec(3,'명칭 확인이 필요한 인용',raTip('현행 목록에 없는 내규명 또는 옛 명칭으로 인용한 곳입니다. 옛 명칭은 일괄 정비로 한 번에 고칠 수 있습니다.'),
        bl.length?`<ul class="ra-gb">`+bl.slice(0,12).map(g=>`<li><div><b>「${_e(g.name)}」</b>${g.near?` → 「${_e(g.near)}」`:''}<div class="ra-sub">${g.regs}개 ${_e(RA_ORG.reg_word)}${RA_VR}${g.count}곳</div></div>`+
          `<span class="ra-chip ${g.kind==='stale'?'warn':'hi'}">${g.kind==='stale'?'옛 명칭':'목록에 없음'}</span>${g.near?`<button class="svc-btn sm" onclick="raGraphBulk('${_a(g.name)}','${_a(g.near)}')">${raIc('bulk')}일괄 정비 검토</button>`:''}</li>`).join('')+`</ul>`+(bl.length>12?`<div class="ra-meta">외 ${bl.length-12}건</div>`:'')
          :`<div class="ra-ok">${raIc('check')}명칭 오류 인용 없음</div>`))+
    `<div class="ra-foot"><button class="svc-btn ghost sm" onclick="_raGraph=null;raGraphLoad()">다시 분석</button></div></div>`;
}

// ══════════════════════════════════════════════════════════════════════════
// 법령–내규 관계망 — 내규가 인용·준용하는 법령(법률·시행령·시행규칙)을 그물로. 법령이 바뀌면 함께 볼 내규, 한 내규가 기대는 법령을 한눈에
// ══════════════════════════════════════════════════════════════════════════
const RA_LN_W=1000, RA_LN_H=720, RA_LN_KIND=['법률','시행령','시행규칙'];
let _raLawNet=null, _raLnLay={}, _raLnVB=null, _raLnDrag=null;
function raLn(){ const G=RA.graph=RA.graph||{sel:''}; if(!G.ln||typeof G.ln!=='object') G.ln={min:2,t:'',k:''}; return G.ln; }
function raGraphMode(m){ RA.graph=RA.graph||{sel:''}; RA.graph.mode=m==='law'?'law':''; _raSave(); raKeepFocus(()=>raRerender('graph')); }
async function raLawNetLoad(){
  if(_raBusy.lawnet) return; _raBusy.lawnet=true;
  try{ const d=await raGet('/api/regagent/lawnet');
    if(d&&d.success&&Array.isArray(d.laws)){ d.laws.forEach((x,i)=>{ x.i=i; x.e=[]; }); d.regs.forEach((x,i)=>{ x.i=i; x.e=[]; });
      d.edges.forEach(e=>{ d.laws[e.l].e.push(e); d.regs[e.r].e.push(e); }); _raLawNet=d; }
    else _raLawNet={err:(d&&d.error)||'분석 실패'};
    _raLnLay={}; _raLnVB=null;
  } finally{ _raBusy.lawnet=false; }
  raRerender('graph');
}
// 보이는 법령 기준: 내규 min 개 이상이 인용한 법령. 그런 법령이 몇 안 되는 기관은 전체를 보인다
function raLnMin(d){ const m=[1,2,3].includes(raLn().min)?raLn().min:2; return d.laws.filter(x=>x.regs>=m).length<6?1:m; }
function raLnSelObj(d){ const L=raLn(); if(L.t==='l') { const o=d.laws.find(x=>x.name===L.k); return o?{t:'l',o}:null; }
  if(L.t==='r'){ const o=d.regs.find(x=>x.slug===L.k); return o?{t:'r',o}:null; } return null; }
// 힘 배치(결정적): 법령은 안쪽 원, 내규는 인용하는 법령 방향의 바깥 원에서 시작해 서로 밀고 인용선이 당긴다
function raLnLayout(d, min){
  if(_raLnLay[min]) return _raLnLay[min];
  const laws=d.laws.filter(x=>x.regs>=min), ls=new Set(laws.map(x=>x.i));
  const regs=d.regs.filter(r=>r.e.some(e=>ls.has(e.l))), rs=new Set(regs.map(r=>r.i));
  const N=[], id={};
  [...laws].sort((a,b)=>a.base.localeCompare(b.base,'ko')||a.i-b.i).forEach((x,j,arr)=>{ const a=2*Math.PI*j/arr.length; id['l'+x.i]=N.length; N.push({l:1,x:Math.cos(a)*200,y:Math.sin(a)*200}); });
  regs.forEach((r,j)=>{ let sx=0, sy=0; r.e.forEach(e=>{ const n=N[id['l'+e.l]]; if(n){ sx+=n.x; sy+=n.y; } });
    const a=Math.atan2(sy,sx)+(j%7-3)*0.06, R=330+(j%5)*14; id['r'+r.i]=N.length; N.push({l:0,x:Math.cos(a)*R,y:Math.sin(a)*R}); });
  const links=[];
  d.edges.forEach(e=>{ if(ls.has(e.l)&&rs.has(e.r)) links.push([id['l'+e.l],id['r'+e.r],92,0.06]); });
  d.family.forEach(([a,b])=>{ if(ls.has(a)&&ls.has(b)) links.push([id['l'+a],id['l'+b],56,0.1]); });
  const n=N.length, K2=64*64, IT=300, dx=new Float64Array(n), dy=new Float64Array(n);
  for(let it=0;it<IT;it++){ const T=38*(1-it/IT)+0.5; dx.fill(0); dy.fill(0);
    for(let a=0;a<n;a++) for(let b=a+1;b<n;b++){ let x=N[a].x-N[b].x, y=N[a].y-N[b].y, d2=x*x+y*y;
      if(d2<0.01){ x=((a*7+b)%5-2)||1; y=((a+b*3)%5-2)||1; d2=x*x+y*y; }
      const f=K2*(N[a].l&&N[b].l?2.4:1)/d2; dx[a]+=x*f; dy[a]+=y*f; dx[b]-=x*f; dy[b]-=y*f; }
    links.forEach(([a,b,len,s])=>{ const x=N[a].x-N[b].x, y=N[a].y-N[b].y, dd=Math.hypot(x,y)||1, f=(dd-len)*s/dd; dx[a]-=x*f; dy[a]-=y*f; dx[b]+=x*f; dy[b]+=y*f; });
    for(let a=0;a<n;a++){ dx[a]-=N[a].x*0.035; dy[a]-=N[a].y*0.035; const m=Math.hypot(dx[a],dy[a])||1, st=Math.min(m,T); N[a].x+=dx[a]/m*st; N[a].y+=dy[a]/m*st; } }
  let x0=Infinity, x1=-Infinity, y0=Infinity, y1=-Infinity; N.forEach(p=>{ x0=Math.min(x0,p.x); x1=Math.max(x1,p.x); y0=Math.min(y0,p.y); y1=Math.max(y1,p.y); });
  const px=110, py=56, fx=(RA_LN_W-2*px)/((x1-x0)||1), fy=(RA_LN_H-2*py)/((y1-y0)||1);
  const P={}; Object.keys(id).forEach(k=>{ const p=N[id[k]]; P[k]=[+(px+(p.x-x0)*fx).toFixed(1), +(py+(p.y-y0)*fy).toFixed(1)]; });
  return _raLnLay[min]={laws,regs,ls,rs,P};
}
function raLnR(x){ return +(6+3*Math.sqrt(x.regs)).toFixed(1); }
function raLnShort(s,n){ s=String(s||''); return s.length>n?s.slice(0,n-1)+'…':s; }
function raLnSvg(d, min, sel){
  const lay=raLnLayout(d,min), P=lay.P, onL=new Set(), onR=new Set();
  if(sel){ if(sel.t==='l'){ onL.add(sel.o.i); sel.o.e.forEach(e=>onR.add(e.r)); d.family.forEach(([a,b])=>{ if(a===sel.o.i) onL.add(b); if(b===sel.o.i) onL.add(a); }); }
    else{ onR.add(sel.o.i); sel.o.e.forEach(e=>onL.add(e.l)); } }
  const eOn=e=>!!sel&&(sel.t==='l'?e.l===sel.o.i:e.r===sel.o.i);
  const top=new Set([...lay.laws].sort((a,b)=>b.regs-a.regs||a.i-b.i).slice(0,24).map(x=>x.i));
  const isSel=(t,i)=>!!sel&&sel.t===t&&sel.o.i===i;
  // 이름표는 겹치지 않는 것만(고른 것 → 인용 많은 순). 빠진 이름은 마우스를 올리거나 오른쪽 목록에서 본다
  const boxes=[], lab={}, fit=(k,x,y,w)=>{ const b=[x,y-15,x+w,y+4]; if(b[0]<4||b[2]>RA_LN_W-4||boxes.some(c=>b[0]<c[2]&&c[0]<b[2]&&b[1]<c[3]&&c[1]<b[3])) return; boxes.push(b); lab[k]=1; };
  const tw=t=>[...t].reduce((n,c)=>n+(c.charCodeAt(0)>255?15.5:8.5),0);
  if(sel&&sel.t==='r'&&P['r'+sel.o.i]){ const p=P['r'+sel.o.i]; fit('r'+sel.o.i,p[0]+11,p[1]+5,tw(raLnShort(sel.o.title,18))); }
  [...lay.laws].filter(x=>sel?onL.has(x.i):top.has(x.i)).sort((a,b)=>isSel('l',b.i)-isSel('l',a.i)||b.regs-a.regs).forEach(x=>{ const p=P['l'+x.i], t=raLnShort(x.name,20), w=tw(t); fit('l'+x.i,p[0]-w/2,p[1]-raLnR(x)-6,w); });
  if(sel) lay.regs.filter(r=>onR.has(r.i)&&!isSel('r',r.i)).forEach(r=>{ const p=P['r'+r.i], t=raLnShort(r.title,18); fit('r'+r.i,p[0]+11,p[1]+5,tw(t)); });
  const key=`onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();this.dispatchEvent(new MouseEvent('click',{bubbles:true}))}"`;
  const fam=d.family.filter(([a,b])=>lay.ls.has(a)&&lay.ls.has(b)).map(([a,b])=>{ const p=P['l'+a], q=P['l'+b];
    return `<line class="ln-f${sel&&(isSel('l',a)||isSel('l',b))?' on':''}" x1="${p[0]}" y1="${p[1]}" x2="${q[0]}" y2="${q[1]}"/>`; }).join('');
  const es=d.edges.filter(e=>lay.ls.has(e.l)&&lay.rs.has(e.r)).sort((a,b)=>eOn(a)-eOn(b)).map(e=>{ const p=P['l'+e.l], q=P['r'+e.r];
    return `<line class="ln-e${e.jun?' jun':''}${eOn(e)?' on':''}" x1="${p[0]}" y1="${p[1]}" x2="${q[0]}" y2="${q[1]}" stroke-width="${(1+Math.min(e.n,8)*0.35).toFixed(2)}"/>`; }).join('');
  const rn=lay.regs.map(r=>{ const p=P['r'+r.i], on=onR.has(r.i), s=isSel('r',r.i);
    return [on,`<g class="ln-n reg${on?' on':''}${s?' sel':''}" data-t="r" data-i="${r.i}" tabindex="0" role="button" aria-pressed="${s}" aria-label="${_e(RA_ORG.reg_word)} ${_e(r.title)}, 인용 법령 ${r.laws}개" transform="translate(${p[0]} ${p[1]})" onclick="raLnSelI('r',${r.i})" ${key}>`+
      `<circle class="ln-hit" r="14"/><rect class="ln-m" x="-6" y="-6" width="12" height="12" rx="2.5"/>${lab['r'+r.i]?`<text x="11" y="5">${_e(raLnShort(r.title,18))}</text>`:''}</g>`]; });
  const lw=[...lay.laws].sort((a,b)=>b.regs-a.regs).map(x=>{ const p=P['l'+x.i], on=onL.has(x.i), s=isSel('l',x.i), r=raLnR(x), k=Math.max(0,RA_LN_KIND.indexOf(x.kind));
    return [on,`<g class="ln-n law k${k}${on?' on':''}${s?' sel':''}" data-t="l" data-i="${x.i}" tabindex="0" role="button" aria-pressed="${s}" aria-label="${_e(x.kind)} ${_e(x.name)}, 인용 ${_e(RA_ORG.reg_word)} ${x.regs}개" transform="translate(${p[0]} ${p[1]})" onclick="raLnSelI('l',${x.i})" ${key}>`+
      `<circle class="ln-hit" r="${r+7}"/><circle class="ln-m" r="${r}"/>${lab['l'+x.i]?`<text y="${-r-6}" text-anchor="middle">${_e(raLnShort(x.name,20))}</text>`:''}</g>`]; });
  const front=a=>a.sort((x,y)=>x[0]-y[0]).map(x=>x[1]).join('');   // 고른 것과 이웃을 위에 그린다
  const vb=_raLnVB||{x:0,y:0,w:RA_LN_W,h:RA_LN_H};
  return `<svg id="raLnSvg" class="ln-svg${sel?' has-sel':''}" viewBox="${vb.x} ${vb.y} ${vb.w} ${vb.h}" role="group" aria-label="법령과 ${_e(RA_ORG.reg_word)}의 인용 관계망 — 법령 ${lay.laws.length}개, ${_e(RA_ORG.reg_word)} ${lay.regs.length}개"`+
    ` onpointerdown="raLnPan(event)" onpointermove="raLnPan(event)" onpointerup="raLnPan(event)" onpointercancel="raLnPan(event)" onpointerleave="raLnTip(null)">${fam}${es}${front(rn)}${front(lw)}</svg>`;
}
function raLnSelI(t,i){ const d=_raLawNet; if(!d||d.err) return; const o=(t==='l'?d.laws:d.regs)[i]; if(!o) return;
  const L=raLn(), k=t==='l'?o.name:o.slug, same=L.t===t&&L.k===k; L.t=same?'':t; L.k=same?'':k;
  if(!same&&!raLnLayout(d,raLnMin(d))[t==='l'?'ls':'rs'].has(i)) L.min=1;          // 지금 기준에서 안 보이는 것을 골랐으면 전체로
  _raSave(); const y=window.scrollY; raKeepFocus(()=>raRerender('graph')); window.scrollTo(0,y); }
function raLnClear(){ const L=raLn(); L.t=''; L.k=''; _raSave(); raKeepFocus(()=>raRerender('graph')); }
function raLnSetMin(m){ raLn().min=m; _raLnVB=null; _raSave(); raKeepFocus(()=>raRerender('graph')); }
function raLnPick(v){ const d=_raLawNet; if(!d||d.err) return; const k=x=>String(x).replace(/[「」\s]/g,''); if(!k(v)) return;
  const l=d.laws.find(x=>k(x.name)===k(v)); if(l) return raLnSelI('l',l.i);
  const r=d.regs.find(x=>k(x.title)===k(v)); if(r) return raLnSelI('r',r.i);
  _toast(`「${v}」${raEul(v)} 관계망에서 찾지 못했습니다(법령을 인용하지 않는 ${RA_ORG.reg_word}는 나오지 않습니다).`); }
function raLnZoom(f){ const s=document.getElementById('raLnSvg'); if(!s) return; const v=_raLnVB||{x:0,y:0,w:RA_LN_W,h:RA_LN_H};
  if(!f){ _raLnVB=null; s.setAttribute('viewBox',`0 0 ${RA_LN_W} ${RA_LN_H}`); return; }
  const w=Math.max(RA_LN_W/6,Math.min(RA_LN_W*1.5,v.w*f)), h=w*RA_LN_H/RA_LN_W;
  _raLnVB={x:v.x+(v.w-w)/2,y:v.y+(v.h-h)/2,w,h}; s.setAttribute('viewBox',`${_raLnVB.x} ${_raLnVB.y} ${w} ${h}`); }
// 빈 곳을 끌면 화면을 옮기고, 표식 위에서는 이름·개수를 띄운다
function raLnPan(e){ const s=e.currentTarget, v=_raLnVB||{x:0,y:0,w:RA_LN_W,h:RA_LN_H};
  if(e.type==='pointerdown'){ if(e.target.closest&&e.target.closest('.ln-n')) return; _raLnDrag={x:e.clientX,y:e.clientY,v:{...v}}; try{ s.setPointerCapture(e.pointerId); }catch(_){} return; }
  if(e.type==='pointermove'){ if(!_raLnDrag){ raLnTip(e); return; } const k=_raLnDrag.v.w/(s.clientWidth||RA_LN_W);
    _raLnVB={..._raLnDrag.v,x:_raLnDrag.v.x-(e.clientX-_raLnDrag.x)*k,y:_raLnDrag.v.y-(e.clientY-_raLnDrag.y)*k}; s.setAttribute('viewBox',`${_raLnVB.x} ${_raLnVB.y} ${_raLnVB.w} ${_raLnVB.h}`); return; }
  _raLnDrag=null; }
function raLnTip(e){ const tip=document.getElementById('raLnTip'); if(!tip) return; const g=e&&e.target.closest&&e.target.closest('.ln-n'), d=_raLawNet;
  if(!g||!d||d.err){ tip.hidden=true; return; }
  const o=(g.dataset.t==='l'?d.laws:d.regs)[+g.dataset.i]; if(!o){ tip.hidden=true; return; }
  tip.innerHTML=g.dataset.t==='l'?`<b>「${_e(o.name)}」</b><span>${_e(o.kind)} · ${_e(RA_ORG.reg_word)} ${o.regs}개가 인용 · ${o.refs}곳</span>`:`<b>「${_e(o.title)}」</b><span>${_e(o.category||RA_ORG.reg_word)} · 법령 ${o.laws}개 인용</span>`;
  const box=tip.parentElement.getBoundingClientRect(); tip.hidden=false;
  const x=Math.min(e.clientX-box.left+14, box.width-tip.offsetWidth-6), y=e.clientY-box.top+14;
  tip.style.left=Math.max(6,x)+'px'; tip.style.top=(y+tip.offsetHeight>box.height?y-tip.offsetHeight-22:y)+'px'; }
function raLnUpper(law){ Object.assign(RA.upper,{law,arts:'',old:'',neu:''}); _raSave(); raTab('upper'); setTimeout(raUpperRun,50); }
function raLnToMap(law){ RA.upper.map=RA.upper.map||{q:'',open:''}; RA.upper.map.q=''; RA.upper.map.open=law; _raSave(); raTab('upper'); setTimeout(()=>{ const el=document.getElementById('raLawMap'); if(el&&el.scrollIntoView) el.scrollIntoView({block:'start'}); },200); }
function raLnRegGraph(slug){ RA.graph.mode=''; RA.graph.sel=slug; _raSave(); raRerender('graph'); }
function raLnDot(kind){ return `<i class="ln-dot k${Math.max(0,RA_LN_KIND.indexOf(kind))}" aria-hidden="true"></i>`; }
function raLnSide(d, sel){
  const arts=e=>e.arts.length?`<div class="ra-sub">${_e(e.arts.join(', '))}${e.more?` 외 ${e.more}개 조`:''}</div>`:'';
  const chips=e=>(e.n>1?`<span class="ra-chip">${e.n}회</span>`:'')+(e.jun?`<span class="ra-chip warn" title="이 법령의 규정을 준용합니다">준용</span>`:'');
  if(!sel){ const hubs=d.laws.slice(0,8);
    return `<div class="ln-side"><div class="ra-ih">법령이나 ${_e(RA_ORG.reg_word)}를 고르세요</div><p class="ra-sub">그림의 표식을 누르거나 위 입력 칸에서 이름으로 찾습니다. 법령을 고르면 그 법령을 인용하는 ${_e(RA_ORG.reg_word)}가, ${_e(RA_ORG.reg_word)}를 고르면 그 ${_e(RA_ORG.reg_word)}가 기대는 법령이 나옵니다.</p>`+
      `<div class="ra-ih">많이 인용되는 법령</div><ul class="ra-gf-l">${hubs.map(x=>`<li>${raLnDot(x.kind)}<button class="ra-link" onclick="raLnSelI('l',${x.i})">${_e(x.name)}</button><span class="ra-chip">${x.regs}개</span></li>`).join('')}</ul></div>`; }
  if(sel.t==='l'){ const x=sel.o, es=[...x.e].sort((a,b)=>b.jun-a.jun||b.n-a.n);
    const fam=d.family.filter(f=>f.includes(x.i)).map(f=>d.laws[f[0]===x.i?f[1]:f[0]]);
    return `<div class="ln-side"><div class="ln-h">${raLnDot(x.kind)}<b>「${_e(x.name)}」</b></div><div class="ra-sub">${_e(x.kind)}${RA_VR}${_e(RA_ORG.reg_word)} ${x.regs}개가 인용${RA_VR}${x.refs}곳</div>`+
      `<div class="ra-row">${raTabOk('upper')?`<button class="svc-btn sm yes" onclick="raLnUpper('${_a(x.name)}')">${raIc('upper')}이 법령이 바뀌면</button><button class="ra-chip btn" onclick="raLnToMap('${_a(x.name)}')">조문 지도</button>`:''}<a class="ra-link" href="${raLawUrl(x.name)}" target="_blank" rel="noopener">법령 원문↗</a><button class="ra-link" onclick="raLnClear()">선택 해제</button></div>`+
      (fam.length?`<div class="ra-ih">같은 법령 체계</div><div class="ra-regs-cats">${fam.map(f=>`<button class="ra-chip btn" onclick="raLnSelI('l',${f.i})">${raLnDot(f.kind)}${_e(f.kind)} <b>${f.regs}</b></button>`).join('')}</div>`:'')+
      `<div class="ra-ih">이 법령을 인용하는 ${_e(RA_ORG.reg_word)} <b>${es.length}</b></div><ul class="ra-gf-l ln-l">${es.map(e=>{ const r=d.regs[e.r];
        return `<li><div><button class="ra-link" onclick="raLnSelI('r',${r.i})">${_e(r.title)}</button>${arts(e)}</div>${chips(e)}</li>`; }).join('')}</ul></div>`; }
  const r=sel.o, es=[...r.e].sort((a,b)=>b.jun-a.jun||b.n-a.n);
  return `<div class="ln-side"><div class="ln-h"><i class="ln-dot reg" aria-hidden="true"></i><b>「${_e(r.title)}」</b></div><div class="ra-sub">${_e(r.category||RA_ORG.reg_word)}${RA_VR}법령 ${r.laws}개 인용</div>`+
    `<div class="ra-row"><button class="svc-btn sm yes" onclick="raCheckToAmend('${_a(r.slug)}','${_a(r.title)}')">${raIc('amend')}개정 작업</button><button class="ra-chip btn" onclick="raLnRegGraph('${_a(r.slug)}')">${_e(RA_ORG.reg_word)} 사이 인용</button><a class="ra-link" href="${raRegUrl(r.slug)}" target="_blank" rel="noopener">원문↗</a><button class="ra-link" onclick="raLnClear()">선택 해제</button></div>`+
    `<div class="ra-ih">이 ${_e(RA_ORG.reg_word)}가 인용하는 법령 <b>${es.length}</b></div><ul class="ra-gf-l ln-l">${es.map(e=>{ const x=d.laws[e.l];
      return `<li><div>${raLnDot(x.kind)}<button class="ra-link" onclick="raLnSelI('l',${x.i})">${_e(x.name)}</button>${arts(e)}</div>${chips(e)}</li>`; }).join('')}</ul></div>`;
}
function raLawNetView(){
  if(!_raLawNet){ setTimeout(raLawNetLoad,0); return raSpin('법령과 내규의 인용 관계를 분석하는 중…'); }
  const d=_raLawNet, again=`<div class="ra-foot"><button class="svc-btn ghost sm" onclick="_raLawNet=null;raRerender('graph')">다시 분석</button></div>`;
  if(d.err) return raErr(d.err)+again;
  if(!d.laws.length) return `<div class="ra-empty sm">${raIc('info')}법령(「…법」·시행령·시행규칙)을 인용한 ${_e(RA_ORG.reg_word)}가 없습니다.</div>`;
  const L=raLn(), min=raLnMin(d), sel=raLnSelObj(d), st=d.stats, lay=raLnLayout(d,min), hid=d.laws.length-lay.laws.length;
  const seg=[[3,'3개 이상'],[2,'2개 이상'],[1,'전체']].map(([m,l])=>`<button class="${min===m?'on':''}" aria-pressed="${min===m}" onclick="raLnSetMin(${m})">${l}</button>`).join('');
  const ctl=`<div class="ra-row ln-ctl"><label class="ra-f" style="margin:0;min-width:240px;flex:1"><span>법령·${_e(RA_ORG.reg_word)} 찾기</span>`+
    `<input class="ra-in" list="raLnList" placeholder="법령명 또는 ${_e(RA_ORG.reg_word)}명" value="${sel?_e(sel.t==='l'?sel.o.name:sel.o.title):''}" onchange="raLnPick(this.value)"></label>`+
    `<datalist id="raLnList">${d.laws.map(x=>`<option value="${_e(x.name)}">`).join('')}${d.regs.map(x=>`<option value="${_e(x.title)}">`).join('')}</datalist>`+
    `<div class="ra-f" style="margin:0"><span>보이는 법령 — 인용한 ${_e(RA_ORG.reg_word)} 수</span><div class="ra-seg sm" role="group" aria-label="보이는 법령 기준">${seg}</div></div>`+
    `<div class="ra-seg sm ln-zoom" role="group" aria-label="확대·축소"><button onclick="raLnZoom(0.8)" aria-label="확대">＋</button><button onclick="raLnZoom(1.25)" aria-label="축소">－</button><button onclick="raLnZoom(0)">맞춤</button></div></div>`;
  const leg=`<div class="ln-leg" aria-label="범례">${RA_LN_KIND.map(k=>`<span>${raLnDot(k)}${k}</span>`).join('')}<span><i class="ln-dot reg" aria-hidden="true"></i>${_e(RA_ORG.reg_word)}</span>`+
    `<span><i class="ln-line" aria-hidden="true"></i>인용(굵을수록 여러 번)</span><span><i class="ln-line jun" aria-hidden="true"></i>준용</span><span><i class="ln-line fam" aria-hidden="true"></i>같은 법령 체계</span><span class="ra-sub">원이 클수록 인용한 ${_e(RA_ORG.reg_word)}가 많습니다</span></div>`;
  const regsTop=[...d.regs].sort((a,b)=>b.laws-a.laws).slice(0,10);
  return raStats([{v:st.laws,l:'인용된 법령',ic:'upper',tone:'acc'},{v:`${st.regs}<small>/${st.all_regs}</small>`,l:`법령을 인용한 ${RA_ORG.reg_word}`,ic:'doc',tone:'acc'},{v:st.edges,l:'법령–내규 인용 관계',ic:'graph',tone:'acc'},{v:st.jun,l:'준용 관계',ic:'bulk',tone:st.jun?'warn':'n',tip:'법령의 규정을 그대로 따르는(준용) 관계입니다. 그 법령이 바뀌면 영향이 큽니다'},{v:st.solo,l:`${RA_ORG.reg_word} 한 곳만 인용한 법령`,ic:'info',tone:'n'}])+
    raSec(1,'법령–내규 관계망',raTip('둥근 표식은 법령, 네모는 '+RA_ORG.reg_word+'입니다. 선은 '+RA_ORG.reg_word+'가 그 법령을 「명칭」으로 인용한다는 뜻입니다. 표식을 누르면 이어진 것만 또렷해지고 오른쪽에 목록이 나옵니다. 빈 곳을 끌면 화면이 움직입니다.'),
      ctl+`<div class="ln-grid"><div class="ln-wrap">${raLnSvg(d,min,sel)}<div class="ln-tip" id="raLnTip" hidden></div>${leg}`+
      (hid?`<div class="ra-meta">인용한 ${_e(RA_ORG.reg_word)}가 ${min}개 미만인 법령 ${hid}개는 숨겼습니다 — ‘전체’를 누르면 모두 보입니다.</div>`:'')+`</div>${raLnSide(d,sel)}</div>`)+
    raPair(raSec(2,'많이 인용되는 법령 Top 10',raTip('이 법령이 개정되면 여러 '+RA_ORG.reg_word+'를 함께 검토해야 합니다. 막대를 누르면 관계망에서 고릅니다.'),
        raBars(d.laws.slice(0,10).map(x=>({l:x.name,n:x.regs,tone:'acc',go:`raLnSelI('l',${x.i})`})),'개','많이 인용되는 법령')),
      raSec(3,`법령을 많이 인용하는 ${_e(RA_ORG.reg_word)} Top 10`,raTip('여러 법령에 기대는 '+RA_ORG.reg_word+'입니다. 상위법 개정 때 먼저 살펴볼 대상입니다.'),
        raBars(regsTop.map(x=>({l:x.title,n:x.laws,tone:'acc',go:`raLnSelI('r',${x.i})`})),'개','법령을 많이 인용하는 내규')))+again;
}

// ══════════════════════════════════════════════════════════════════════════
// 절차 안내 — 기관 프로필(procedure.questions·steps)로 구성. when=모두 일치, unless=하나라도 일치하면 제외
// ══════════════════════════════════════════════════════════════════════════
function raPQ(){ return ((RA_ORG||{}).procedure||{}).questions||[]; }
function raPCfg(){ return (RA_ORG||{}).procedure||{}; }
function raCondMatch(cond, a){ return Object.entries(cond||{}).map(([k,v])=>Array.isArray(v)?v.includes(a[k]):a[k]===v); }
const _raVm=(v,x)=>Array.isArray(v)?v.includes(x):x===v;
function raQLabel(k){ const q=raPQ().find(x=>x.k===k)||{}; return q.s||String(q.q||k).replace(/[?？].*$/,'').slice(0,18); }
function raALabel(k,v){ const q=raPQ().find(x=>x.k===k)||{}; const o=(q.opts||[['y','예'],['n','아니오']]).find(x=>x[0]===v); return o?o[1]:v; }
// 모든 단계를 해당 여부 답변으로 판정 — in(해당) · tbd(답변이 있어야 결정) · out(해당 없음, 사유 포함)
// when=모두 일치, unless=하나라도 일치하면 제외. 같은 id의 대안 경로는 하나만 남긴다(해당 > 미정 > 해당 없음)
function raProcEval(){
  const a=RA.proc.ans||{}, ph=raPhases().map(p=>p.id);
  const raw=(raPCfg().steps||[]).map((s,i)=>{
    const W=Object.entries(s.when||{}), U=Object.entries(s.unless||{});
    const why=[...W.filter(([k,v])=>a[k]&&!_raVm(v,a[k])),...U.filter(([k,v])=>a[k]&&_raVm(v,a[k]))].map(([k])=>`${raQLabel(k)}: ${raALabel(k,a[k])}`);
    const unkW=W.filter(([k])=>!a[k]).map(([k])=>k);
    const unk=[...new Set([...unkW,...U.filter(([k])=>!a[k]).map(([k])=>k)])];
    return {...s, desc:s.d||s.desc||'', docs:s.docs||[], phase:ph.includes(s.phase)?s.phase:ph[0], st:why.length?'out':unk.length?'tbd':'in', soft:!why.length&&!unkW.length, why, unk, ord:i};
  });
  const by={}; raw.forEach(s=>(by[s.id]=by[s.id]||[]).push(s));
  const out=Object.values(by).map(vs=>{ const p=vs.find(x=>x.st==='in')||vs.find(x=>x.st==='tbd'&&x.soft)||vs.find(x=>x.st==='tbd')||vs[0]; p.alts=vs.filter(x=>x!==p&&x.st!=='out').map(x=>x.t); return p; });
  return out.sort((x,y)=>(ph.indexOf(x.phase)-ph.indexOf(y.phase))||(x.ord-y.ord));
}
// 에이전트·요약용 목록: 확정된 단계 + when 조건은 맞고 unless(제외 조건)만 미답변인 단계
function raProcSteps(){ return raProcEval().filter(s=>s.st==='in'||(s.st==='tbd'&&s.soft)); }
// 진행 상태 — 앞 국면의 필수 단계와 after(선행 단계)가 끝나야 열린다. optional 단계는 막지 않는다
function raProcState(){
  const items=raProcEval(), chk=RA.proc.chk||{}, ph=raPhases().map(p=>p.id);
  const live=items.filter(s=>s.st!=='out'), req=live.filter(s=>!s.optional);   // 미정(tbd) 단계도 답할 때까지 관문을 막는다
  live.forEach((s,i)=>{
    const pi=ph.indexOf(s.phase);
    s.no=i+1; s.done=!!chk[s.id]; s.doneAt=typeof chk[s.id]==='string'?chk[s.id]:'';
    s.block=req.filter(x=>x!==s&&!chk[x.id]&&(ph.indexOf(x.phase)<pi||(s.after||[]).includes(x.id)));
    s.locked=!s.done&&s.block.length>0;
  });
  const flow=live.filter(s=>s.st==='in');
  const next=flow.find(s=>!s.done&&!s.locked&&!s.optional)||flow.find(s=>!s.done&&!s.locked)||null;
  return {items, live, flow, next, out:items.filter(s=>s.st==='out')};
}
function raStepState(s, st){ return s.done?'done':s.st==='tbd'?'tbd':st.next&&st.next.id===s.id?'next':s.locked?'locked':'todo'; }
function raProcAnswer(k,v){ RA.proc.ans[k]=v; _raSave(); raProcRedraw(); }
function raProcCheck(id,on){ RA.proc.chk[id]=on?raYmd(new Date()):false; _raSave(); raProcRedraw(); }
function raProcRedraw(){ const t=RA.tab; if(t==='proc'){ const y=window.scrollY; raRender(); window.scrollTo(0,y); } else { const s=document.querySelector('.ra-side'); if(s) s.innerHTML=raProcSide(t); } }
function raProcQs(){
  const a=RA.proc.ans||{};
  return raPQ().map(q=>{
    const opts=q.opts||[['y','예'],['n','아니오']];
    return `<div class="ra-pq"><div class="ra-pq-q">${_e(q.q)} <span class="ra-ref">${_e(q.ref||'')}</span></div><div class="ra-seg">`+
      opts.map(([v,l])=>`<button class="${a[q.k]===v?'on':''}" onclick="raProcAnswer('${_a(q.k)}','${_a(v)}')">${_e(l)}</button>`).join('')+`</div></div>`;
  }).join('')||'<div class="ra-empty">기관 프로필에 절차 질문이 없습니다.</div>';
}
// 측면 패널(제정·개정 화면)의 간단한 진행 목록
function raProcStepsView(mode, compact){
  const st=raProcState(), steps=st.flow;
  if(!steps.length) return '<div class="ra-empty">기관 프로필(org_config.json)에 절차 단계가 없습니다.</div>';
  const done=steps.filter(s=>s.done).length;
  const names=mode?Object.fromEntries(raDocList(mode)):{};
  const ready=mode&&!raWizGate(mode,raWizSteps(mode).length-1);
  return `<div class="ra-prog"><i style="width:${Math.round(done/steps.length*100)}%"></i></div><div class="ra-meta">${done}/${steps.length} 단계 완료${st.live.length>steps.length?`${RA_VR}미정 ${st.live.length-steps.length}`:''}</div><ol class="ra-steps">`+
    steps.map(s=>{ const isN=st.next&&st.next.id===s.id;
      return `<li class="${s.done?'done':''}${isN?' next':''}${s.locked?' locked':''}"><label${s.locked?` title="먼저: ${_e(s.block.map(x=>x.t).join(', '))}"`:''}><input type="checkbox" ${s.done?'checked':''} ${s.locked?'disabled':''} onchange="raProcCheck('${_a(s.id)}',this.checked)"><span class="ra-st-t">${s.locked?raIc('lock'):''}${_e(s.t)}</span></label>`+
      `<div class="ra-st-m"><span class="ra-ref">${_e(s.ref||'')}</span>${RA_VR}${_e(s.who||'')}</div>`+
      (compact&&!isN?'':`<div class="ra-st-d">${_e(s.desc)}</div>`)+
      (ready&&s.docs.length?`<div class="ra-st-docs">${s.docs.filter(d=>names[d]).map(d=>`<button class="ra-chip btn" onclick="raGoDoc('${mode}','${d}')">${raIc('doc')}${_e(names[d])}</button>`).join('')}</div>`:'')+`</li>`; }).join('')+`</ol>`;
}
function raGoDoc(mode, d){ const last=raWizSteps(mode).length-1, why=raWizGate(mode,last); RA[mode].docTab=d;
  if(why){ _raSave(); _toast(why); return; }
  RA[mode].step=last; _raSave(); raRerender(mode); setTimeout(raWizTop,60); }
function raProcSide(mode){
  const a=RA.proc.ans||{}, Q=raPQ(); const answered=Q.filter(q=>a[q.k]).length;
  return `<div class="ra-side-h">${raIc('proc')}<span>절차 진행</span><button class="ra-link" onclick="raTab('proc')">전체 보기</button></div>`+
    (answered<Q.length?`<details class="ra-q-det"><summary><span class="ra-q-cnt">${answered}/${Q.length}</span><span>해당 여부 답하기</span></summary>${raProcQs()}</details>`:`<div class="ra-q-done">${raIc('check')}해당 여부 완료 <button class="ra-link" onclick="raTab('proc')">고치기</button></div>`)+
    raProcStepsView(mode, true);
}

// ── 기간·일정 ─────────────────────────────────────────────────────────────
const RA_PHASE_FALLBACK=[{id:'prep',t:'입안·점검',d:''},{id:'opinion',t:'의견수렴·평가',d:'',parallel:true},{id:'review',t:'심의·확정',d:''},{id:'enforce',t:'시행·공개',d:''}];
function raPhases(){ const p=raPCfg().phases; return (p&&p.length)?p:RA_PHASE_FALLBACK; }
function raDays(s){ const n=parseInt(s.days,10); return isNaN(n)?0:n; }
function raYmd(d){ return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`; }
function raDt(iso){ const [y,m,d]=String(iso||'').split('-').map(Number); return new Date(y||1970,(m||1)-1,d||1); }
function raAddD(iso,n){ const d=raDt(iso); d.setDate(d.getDate()+n); return raYmd(d); }
function raDiffD(a,b){ return Math.round((raDt(b)-raDt(a))/864e5); }
// 올해가 아니면 연도도 — 연말에 “2.3(수)”만 보이면 어느 해인지 알 수 없다
function raMd(iso){ const d=raDt(iso), y=d.getFullYear(); return `${y!==new Date().getFullYear()?y+'.':''}${d.getMonth()+1}.${d.getDate()}(${'일월화수목금토'[d.getDay()]})`; }
// 국면은 차례로, parallel 국면 안의 단계는 같은 날 시작(가장 긴 기간만큼 소요)
function raSchedule(flow){
  const P=RA.proc.plan||{}; const start=/^\d{4}-\d{2}-\d{2}$/.test(P.start||'')?P.start:raYmd(new Date());
  let t=0; const m={}, brk=[];
  raPhases().forEach(ph=>{ const ps=flow.filter(s=>s.phase===ph.id); if(!ps.length) return;
    if(ph.parallel){ let mx=0; ps.forEach(s=>{ const d=raDays(s); m[s.id]={s:t,e:t+d}; mx=Math.max(mx,d); }); if(mx) brk.push(`${ph.t} ${mx}일${ps.filter(s=>raDays(s)>0).length>1?'(병행)':''}`); t+=mx; }
    else ps.forEach(s=>{ const d=raDays(s); m[s.id]={s:t,e:t+d}; if(d) brk.push(`${s.t.replace(/\s*\d+일.*$/,'')} ${d}일`); t+=d; }); });
  const target=/^\d{4}-\d{2}-\d{2}$/.test(P.target||'')?P.target:'';
  const end=raAddD(start,t);
  return {start, total:t, m, brk, end, target, slack:target?raDiffD(end,target):null, tbd:flow.filter(s=>s.st==='tbd').length};
}
function raPlanSet(k,v){ RA.proc.plan=RA.proc.plan||{}; RA.proc.plan[k]=v; _raSave(); raProcRedraw(); }

// ── 행위 주체(레인)·도구 결과 근거 ─────────────────────────────────────────
const RA_ACTOR_FALLBACK=[{id:'dept',t:'주무부서',m:'주무'},{id:'mgmt',t:'내규관리부서',m:'내규관리'},{id:'audit',t:'감사부서',m:'감사'},{id:'decide',t:'심의·결정',m:'위원회|이사회|기관장'}];
function raActors(){ const a=raPCfg().actors; return (a&&a.length)?a:RA_ACTOR_FALLBACK; }
function raStepLanes(s){
  const A=raActors(), hit=x=>A.filter(a=>{ try{ return x&&new RegExp(a.m||a.t).test(x); }catch(e){ return false; } }).map(a=>a.id);
  const [f,t]=String(s.who||'').split('→');
  let from=s.lanes||hit(f); if(!from.length) from=[A[0].id];
  const to=(s.to||hit(t||'')).filter(x=>!from.includes(x));
  return {from, to};
}
function raProcDocMode(){ return RA.amend.repeal||RA.amend.changes.length||raEffAppx().length?'amend':RA.enact.draft?'enact':null; }
// auto 단계: 이 도구에서 만든 결과로 완료 근거를 보여 준다
function raEvidence(s, mode){
  if(!s.auto||!mode) return null; const S=RA[mode];
  if(s.auto==='draft') return [{ok:mode==='enact'?!!S.draft:S.changes.length>0||raEffAppx().length>0, l:mode==='enact'?'제정안 초안':`수정안 ${S.changes.length}개 조`+(raEffAppx().length?`·별표 ${raEffAppx().length}개`:'')}];
  if(s.auto==='check'){ const rv=S.review, w=rv?rv.rows.filter(r=>r.status==='warn').length:0;
    return [{ok:!!S.lint,l:'조문 점검'},{ok:!!rv&&!w,warn:!!rv&&w>0,l:rv?(w?`사전검토 보완 ${w}`:'심의 사전검토'):'심의 사전검토'}]; }
  return null;
}
function raStepGo(id){ const el=document.getElementById('raStep-'+id); if(!el) return; el.scrollIntoView({behavior:'smooth',block:'center'}); el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash'); }
function raWho(who){
  const w=String(who||'');
  const k=/감사/.test(w)?'audit':(/이사회|원장|기관장/.test(w)||(RA_ORG&&RA_ORG.head&&w.includes(RA_ORG.head)))&&!/주무부서$/.test(w)?'head':/→/.test(w)?'flow':/내규관리부서/.test(w)&&!/주무/.test(w)?'mgmt':/·/.test(w)?'flow':'dept';
  return `<span class="ra-who w-${k}">${_e(w)}</span>`;
}
const RA_SS={done:'완료',next:'지금 할 일',locked:'선행 대기',tbd:'조건 미정',todo:'대기'};

// ── 프로세스 맵: 행위 주체 × 국면. 수행(●)과 이관받는 곳(↘) ─────────────────
function raProcMap(st){
  const A=raActors(), PH=raPhases(), cell={};
  st.live.forEach(s=>{ const L=raStepLanes(s);
    L.from.forEach(id=>(cell[id+'|'+s.phase]=cell[id+'|'+s.phase]||[]).push({s,k:'do'}));
    L.to.forEach(id=>(cell[id+'|'+s.phase]=cell[id+'|'+s.phase]||[]).push({s,k:'recv'})); });
  const rows=A.filter(a=>PH.some(p=>cell[a.id+'|'+p.id]));
  if(!rows.length) return '<div class="ra-empty">표시할 단계가 없습니다.</div>';
  const node=({s,k})=>{ const ss=raStepState(s,st);
    return `<button class="ra-node n-${ss} k-${k}" onclick="raStepGo('${_a(s.id)}')" title="${_e(`${s.no}. ${s.t} — ${RA_SS[ss]}${k==='recv'?' (이관받음)':''} · ${s.who||''}`)}"><span class="ra-node-n">${ss==='done'?raIc('tick'):s.no}</span><span class="ra-node-t">${k==='recv'?raIc('arrow'):''}${_e(s.t)}</span></button>`; };
  return `<div class="ra-map-w"><div class="ra-pmap" style="grid-template-columns:110px repeat(${PH.length},minmax(0,1fr))">`+
    `<div class="ra-pm-h"></div>`+PH.map((p,i)=>`<div class="ra-pm-h"><span>${i+1}</span>${_e(p.t)}${p.parallel?' <em>병행</em>':''}</div>`).join('')+
    rows.map(a=>`<div class="ra-pm-a">${_e(a.t)}</div>`+PH.map(p=>`<div class="ra-pm-c">${(cell[a.id+'|'+p.id]||[]).map(node).join('')}</div>`).join('')).join('')+
    `</div></div><div class="ra-stack-l ra-pm-leg"><span class="t-ok"><i></i>완료</span><span class="t-acc"><i></i>지금 할 일</span><span class="t-n"><i></i>대기</span><span>${raIc('lock')}선행 대기</span><span class="ra-pm-tbd">조건 미정</span><span>${raIc('arrow')}이관받음</span></div>`;
}

// ── 일정표(간트) ─────────────────────────────────────────────────────────
function raGantt(st, sc){
  if(!st.flow.length) return '<div class="ra-empty">해당 단계가 없습니다.</div>';
  const tot=Math.max(sc.total,1), pos=d=>Math.max(0,Math.min(100,d/tot*100));
  const today=raDiffD(sc.start,raYmd(new Date())), tg=sc.target?raDiffD(sc.start,sc.target):null;
  const marks=(today>=0&&today<=tot?`<i class="ra-g-now" style="left:${pos(today)}%"></i>`:'')+(tg!=null&&tg>=0&&tg<=tot?`<i class="ra-g-tg" style="left:${pos(tg)}%"></i>`:'');
  const ticks=[]; for(let d=0; d<=tot; d+=tot>42?14:7) ticks.push(d); if(ticks[ticks.length-1]!==tot) ticks.push(tot);
  return `<div class="ra-gantt"><div class="ra-g-row ra-g-ax"><span class="ra-g-l"></span><span class="ra-g-t">${ticks.map(d=>`<em style="left:${pos(d)}%">${raMd(raAddD(sc.start,d))}</em>`).join('')}</span><span class="ra-g-d"></span></div>`+
    st.flow.map(s=>{ const r=sc.m[s.id], ss=raStepState(s,st), dur=r.e-r.s;
      return `<div class="ra-g-row g-${ss}" role="button" tabindex="0" onclick="raStepGo('${_a(s.id)}')" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();raStepGo('${_a(s.id)}')}"><span class="ra-g-l" title="${_e(s.t)}"><b>${s.no}</b>${_e(s.t)}</span><span class="ra-g-t">${marks}`+
        (dur?`<i class="ra-g-bar" style="left:${pos(r.s)}%;width:${pos(dur)}%"></i>`:`<i class="ra-g-ms" style="left:${pos(r.s)}%"></i>`)+
        `</span><span class="ra-g-d">${dur?`${raMd(raAddD(sc.start,r.s))}–${raMd(raAddD(sc.start,r.e))}`:raMd(raAddD(sc.start,r.s))}</span></div>`; }).join('')+
    `<div class="ra-stack-l"><span class="t-acc"><i></i>기간 단계</span><span><i class="ra-g-ms ra-g-lg"></i>당일 처리</span>${today>=0&&today<=tot?'<span class="ra-g-lnow">오늘</span>':''}${tg!=null?'<span class="ra-g-ltg">목표 시행일</span>':''}</div></div>`;
}

// ── 추진계획표 내보내기(한글) ──────────────────────────────────────────
function raPlanExport(fmt){
  const st=raProcState(), sc=raSchedule(st.live), mode=raProcDocMode();
  const names=Object.fromEntries(raDocList(mode||'enact')), title=(mode&&RA[mode].title)||'○○';
  const a=RA.proc.ans||{};
  const when=s=>{ if(s.st==='tbd') return '조건 확인 필요'; const r=sc.m[s.id]; if(!r) return ''; return r.e>r.s?`${raAddD(sc.start,r.s)} ~ ${raAddD(sc.start,r.e)}`:raAddD(sc.start,r.s); };
  const state=s=>s.done?`완료${s.doneAt?' '+s.doneAt:''}`:s.st==='tbd'?'미정':s.locked?'선행 대기':st.next&&st.next.id===s.id?'진행':'예정';
  const rows=[['순번','단계','담당','근거','예정일','산출 문서','상태'].map(t=>({t,hd:1})),
    ...st.live.map(s=>[{t:String(s.no)},{t:s.t+(s.optional&&!/선택/.test(s.t)?'(선택)':'')},{t:s.who||''},{t:raRefFull(s.ref)},{t:when(s)},{t:s.docs.map(d=>names[d]).filter(Boolean).join(', ')},{t:state(s)}])];
  const head=[`「${title}」 ${mode==='amend'?'개정':mode==='enact'?'제정':'제·개정'} 추진계획표`,'',
    `기준일 ${sc.start} · 예상 시행 가능일 ${sc.end}${sc.tbd?'(잠정)':''} (최소 ${sc.total}일${sc.brk.length?': '+sc.brk.join(' + '):''})`+(sc.target?` · 목표 시행일 ${sc.target} (${sc.slack>=0?`여유 ${sc.slack}일`:`${-sc.slack}일 부족`})`:''),
    `해당 여부: `+raPQ().map(q=>`${raQLabel(q.k)} ${a[q.k]?raALabel(q.k,a[q.k]):'미답변'}`).join(' · '),''].join('\n');
  const outs=st.out.length?['해당 없음 단계',...st.out.map(s=>`  - ${s.t} — ${s.why.join(', ')}`)].join('\n'):'';
  const blocks=[{t:'p',text:head,titleBold:1},{t:'table',colWidths:[2800,11000,7600,7600,7400,7228,4000],rows}];
  if(outs) blocks.push({t:'p',text:''},{t:'p',text:outs});
  raSaveFile(fmt, `${title}_추진계획표`.replace(/[\\/:*?"<>|]/g,'_'), blocks, '추진계획표', {kind:'plan', reg:title, reviewed:!!raMe()});
}

// ── 일정 내보내기(.ics) — Outlook·구글·네이버 캘린더에 단계 일정을 그대로 넣는다 ──────────
// 종일 일정: 기간 단계는 시작일~(다음 국면 시작일, 끝은 포함 안 함), 당일 단계는 그날 하루. 조건 미정 단계는 뺀다.
function _icsEsc(t){ return String(t==null?'':t).replace(/\\/g,'\\\\').replace(/;/g,'\\;').replace(/,/g,'\\,').replace(/\r?\n/g,'\\n'); }
function _icsFold(line){                    // 한 줄 75바이트 — 한글(3바이트)이 잘리지 않게 글자 단위로 끊는다
  const out=[]; let cur='', n=0;
  for(const ch of line){ const cp=ch.codePointAt(0), b=cp<0x80?1:cp<0x800?2:cp<0x10000?3:4;
    if(n+b>(out.length?74:75)){ out.push(cur); cur=''; n=0; }
    cur+=ch; n+=b; }
  out.push(cur); return out.join('\r\n ');
}
function raPlanIcsText(){
  const st=raProcState(), sc=raSchedule(st.live), mode=raProcDocMode();
  const title=(mode&&RA[mode].title)||'', tag=title||RA_ORG.reg_word, kind=mode==='amend'?'개정':mode==='enact'?'제정':'제·개정';
  const d8=iso=>String(iso).replace(/-/g,''), now=new Date().toISOString().replace(/[-:]/g,'').replace(/\.\d+/,'');
  const L=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//reg-agent//procedure//KO','CALSCALE:GREGORIAN','METHOD:PUBLISH',
    `X-WR-CALNAME:${_icsEsc(`${title?`「${title}」`:RA_ORG.reg_word} ${kind} 일정`)}`];
  const uid=(k)=>`${d8(sc.start)}-${String(k).replace(/[^0-9A-Za-z_-]/g,'')}-${Math.abs([...tag].reduce((h,c)=>(h*31+c.charCodeAt(0))|0,7))}@reg-agent`;
  const ev=(k, s, e, sum, desc)=>L.push('BEGIN:VEVENT',`UID:${uid(k)}`,`DTSTAMP:${now}`,`DTSTART;VALUE=DATE:${d8(s)}`,`DTEND;VALUE=DATE:${d8(e)}`,
    `SUMMARY:${_icsEsc(sum)}`,...(desc?[`DESCRIPTION:${_icsEsc(desc)}`]:[]),'TRANSP:TRANSPARENT',
    'BEGIN:VALARM','ACTION:DISPLAY',`DESCRIPTION:${_icsEsc(sum)}`,'TRIGGER:-PT15H','END:VALARM','END:VEVENT');   // 전날 오전 9시 알림
  let n=0;
  st.live.forEach(s=>{ const r=sc.m[s.id]; if(!r||s.st==='tbd') return;
    const a=raAddD(sc.start,r.s), e=raAddD(sc.start,r.e>r.s?r.e:r.s+1);
    ev(s.id, a, e, `[${tag}] ${s.no}. ${s.t}`, [s.who&&`담당: ${s.who}`, s.ref&&`근거: ${raRefFull(s.ref)}`, r.e>r.s&&`최소 ${r.e-r.s}일`, s.done&&`완료${s.doneAt?' '+s.doneAt:''}`].filter(Boolean).join('\n'));
    n++; });
  if(sc.target) { ev('target', sc.target, raAddD(sc.target,1), `[${tag}] 목표 시행일`, sc.slack!=null?(sc.slack>=0?`예상 시행 가능일 ${sc.end} — 여유 ${sc.slack}일`:`예상 시행 가능일 ${sc.end} — ${-sc.slack}일 부족`):''); n++; }
  else { ev('end', sc.end, raAddD(sc.end,1), `[${tag}] 시행 가능일(최소 기간 기준)`, `기준일 ${sc.start}부터 최소 ${sc.total}일`); n++; }
  L.push('END:VCALENDAR');
  return {text:L.map(_icsFold).join('\r\n')+'\r\n', n, tbd:sc.tbd, title:title||`${RA_ORG.reg_word}_${kind}`};
}
function raPlanIcs(){
  const r=raPlanIcsText();
  const a=document.createElement('a'); a.href=URL.createObjectURL(new Blob([r.text],{type:'text/calendar;charset=utf-8'}));
  a.download=`${r.title}_절차일정.ics`.replace(/[\\/:*?"<>|]/g,'_'); document.body.appendChild(a); a.click(); a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),4000);
  _toast(`일정 ${r.n}건을 캘린더 파일로 저장했습니다${r.tbd?` — 조건 미정 ${r.tbd}단계는 빠졌습니다`:''}. Outlook·구글 캘린더에서 가져오기 하세요.`);
}

// ── 절차 안내 대시보드 ────────────────────────────────────────────────────
// 내규심의 특례 — 기관 프로필(procedure.special): 상급위원회 심의 대상 · 전문 위원회 심의로 대신하는 내규 · 유의사항
// 내규 이름은 누르면 연다: 호스트(내규똑똑)가 window.raHostOpenReg 를 주면 그쪽(작업공간 창), 없으면 내규 목록에서
// 근거 표기: 기관 규칙 조항이면 「규칙명」을 붙이고, 이미 「다른 규정」을 적은 근거는 그대로
function raRefFull(ref){ ref=String(ref||'').trim(); return !ref?'':/^「/.test(ref)||!raRules()?ref:`「${raRules()}」 ${ref}`; }
async function raOpenReg(title){
  const f=typeof window!=='undefined'&&window.raHostOpenReg;
  if(typeof f==='function'){ try{ if(f(title)!==false) return; }catch(e){} }
  const key=String(title||'').replace(/\s+/g,'');
  let cat=_raCatalog; if(!cat){ try{ cat=await raCatalog(); }catch(e){ cat=[]; } }   // 목록을 아직 안 받았으면(새로고침 직후) 받아서 찾는다
  const r=(cat||[]).find(x=>String(x.title||'').replace(/\s+/g,'')===key);
  if(!r){ _toast(`「${title}」${raEul(title)} ${RA_ORG.reg_word} 목록에서 찾지 못했습니다.`); return; }
  Object.assign(RA.regs,{q:r.title,cat:'',open:r.slug,view:'arts',art:''}); _raRegHits=null; _raSave(); raTab('regs');
}
function raSpReg(n){ return `<button type="button" class="ra-chip btn ra-sp-reg" title="「${_e(n)}」 원문 열기" onclick="raOpenReg('${_a(n)}')">${_e(n)}</button>`; }
function raProcSpecial(){
  const S=raPCfg().special; if(!S||!(S.upper||S.delegate)) return '';
  const U=S.upper, D=S.delegate;
  const head=(t,ref,d)=>`<div class="ra-sp-h"><b>${_e(t)}</b>${ref?`<span class="ra-ref">${_e(ref)}</span>`:''}</div>${d?`<p class="ra-sp-d">${_e(d)}</p>`:''}`;
  const up=U?`<div class="ra-sp-c">${head(U.t||'상급위원회 심의',U.ref,U.d)}`+raArr(U.groups).map((g,i)=>
      `<div class="ra-sp-g"><div class="ra-sp-gt"><span class="ra-sp-no">${i+1}</span>${_e(g.t)}${g.ref?` <span class="ra-ref">${_e(g.ref)}</span>`:''}</div>`+
      (g.d?`<div class="ra-sp-gd">${_e(g.d)}</div>`:'')+
      (raArr(g.regs).length?`<div class="ra-sp-regs">${g.regs.map(raSpReg).join('')}${g.more?`<span class="ra-sp-more">${_e(g.more)}</span>`:''}</div>`:'')+`</div>`).join('')+`</div>`:'';
  const dl=D?`<div class="ra-sp-c">${head(D.t||'전문 위원회 심의로 대신',D.ref,D.d)}<div class="ra-sp-tbl" role="table" aria-label="${_e(D.t||'전문 위원회 심의로 대신')}">`+
      `<div class="ra-sp-r ra-sp-th" role="row"><span role="columnheader">위원회</span><span role="columnheader">${_e(RA_ORG.reg_word)}</span></div>`+
      raArr(D.rows).map(([c,regs,more])=>`<div class="ra-sp-r" role="row"><span class="ra-sp-k" role="rowheader">${_e(c)}</span><span class="ra-sp-v" role="cell">${raArr(regs).map(raSpReg).join('')}${more?`<span class="ra-sp-more">${_e(more)}</span>`:''}</span></div>`).join('')+`</div></div>`:'';
  const notes=raArr(S.notes).length?`<div class="ra-sp-notes"><div class="ra-sp-nt">${raIc('info')}유의</div><ul>${S.notes.map(n=>`<li>${_e(n.t)}${n.ref?` <span class="ra-ref">${_e(n.ref)}</span>`:''}</li>`).join('')}</ul></div>`:'';
  return `<div class="ra-sp">${up}${dl}</div>${notes}`;
}
function raProcView(){
  const st=raProcState(), sc=raSchedule(st.live), a=RA.proc.ans||{}, Q=raPQ();
  const flow=st.flow, done=flow.filter(s=>s.done).length, pct=flow.length?Math.round(done/flow.length*100):0, next=st.next;
  const answered=Q.filter(q=>a[q.k]).length, tbd=st.live.filter(s=>s.st==='tbd').length;
  const mode=raProcDocMode(), names=Object.fromEntries(raDocList(mode||'enact'));
  const docs=[...new Set(flow.flatMap(s=>s.docs||[]))].filter(d=>names[d]);
  const slackTone=sc.slack==null?'':sc.slack<0?'bad':sc.slack<7?'warn':'ok';
  const kpis=`<div class="ra-kpis ra-pk">`+
    `<div class="ra-kpi"><div class="ra-kpi-l">진행률</div><div class="ra-kpi-v">${pct}<small>%</small></div><div class="ra-meter" role="meter" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="절차 진행률"><i style="width:${pct}%"></i></div><div class="ra-kpi-s">${flow.length}단계 중 ${done} 완료${tbd?`${RA_VR}미정 ${tbd}`:''}</div></div>`+
    `<div class="ra-kpi ra-kpi-next"><div class="ra-kpi-l">다음 할 일</div>`+(next?`<div class="ra-kpi-t"><button class="ra-link ra-kpi-go" onclick="raStepGo('${_a(next.id)}')">${next.no}. ${_e(next.t)}</button></div><div class="ra-kpi-s">${raWho(next.who)}<span class="ra-ref">${_e(next.ref||'')}</span>${sc.m[next.id]?`<span class="ra-days">${raMd(raAddD(sc.start,sc.m[next.id].s))}</span>`:''}</div>`:`<div class="ra-kpi-t">${flow.length?'모든 단계 완료':'해당 여부에 답하세요'}</div>`)+`</div>`+
    `<div class="ra-kpi" title="${_e(sc.brk.join(' + '))}"><div class="ra-kpi-l">예상 시행 가능일</div><div class="ra-kpi-v ra-kpi-date">${raMd(sc.end)}</div><div class="ra-kpi-s">최소 ${sc.total}일${sc.tbd?`${RA_VR}<b class="sl-warn" title="답하지 않은 질문에 따라 달라집니다">미정 ${sc.tbd}단계 포함(잠정)</b>`:''}${sc.slack!=null?`${RA_VR}<b class="sl-${slackTone}">${sc.slack>=0?`목표까지 여유 ${sc.slack}일`:`목표보다 ${-sc.slack}일 늦음`}</b>`:''}</div></div>`+
    `<div class="ra-kpi"><div class="ra-kpi-l">준비할 문서</div><div class="ra-kpi-v">${docs.length}<small>종</small></div><div class="ra-kpi-s" title="${_e(docs.map(d=>names[d]).join(' · '))}">${docs.slice(0,3).map(d=>_e(names[d])).join(' · ')||'—'}${docs.length>3?` 외 ${docs.length-3}종`:''}</div></div>`+
    `<div class="ra-kpi"><div class="ra-kpi-l">해당 여부 답변</div><div class="ra-kpi-v">${answered}<small>/${Q.length}</small></div>${raMeter(answered/Math.max(1,Q.length),'acc')}<div class="ra-kpi-s">${answered<Q.length?`미정 단계 ${tbd}개`:'맞춤 절차 확정'}</div></div></div>`;
  const qs=`<div class="ra-pq-grid">`+Q.map(q=>{ const opts=q.opts||[['y','예'],['n','아니오']];
    return `<div class="ra-pq-c${a[q.k]?' on':''}"><div class="ra-pq-q">${_e(q.q)}</div><div class="ra-pq-f"><div class="ra-seg">`+
      opts.map(([v,l])=>`<button class="${a[q.k]===v?'on':''}" onclick="raProcAnswer('${_a(q.k)}','${_a(v)}')">${_e(l)}</button>`).join('')+`</div><span class="ra-ref">${_e(q.ref||'')}</span></div></div>`; }).join('')+`</div>`;
  // 국면별 체크리스트(관문)
  const card=s=>{ const ss=raStepState(s,st), dd=raDays(s), r=sc.m[s.id], ev=raEvidence(s,mode);
    const sb=s.block.filter(x=>x.phase===s.phase);   // 앞 국면 대기는 국면 관문에서 한 번만 알린다
    const sdocs=(s.docs||[]).filter(d=>names[d]);
    return `<div class="ra-card c-${ss}" id="raStep-${_e(s.id)}"><label class="ra-card-h" title="${_e(s.desc)}"><input type="checkbox" ${s.done?'checked':''} ${s.locked||s.st==='tbd'?'disabled':''} onchange="raProcCheck('${_a(s.id)}',this.checked)"><span><b class="ra-card-no">${s.no}</b>${_e(s.t)}${s.optional&&!/선택/.test(s.t)?' <em class="ra-opt">선택</em>':''}</span></label>`+
      `<div class="ra-card-m">${raWho(s.who)}${dd&&!/\d+일/.test(s.t)?`<span class="ra-days" title="${_e(s.days_note||'')}">${dd}일${s.days_note?'':' 이상'}</span>`:''}<span class="ra-ref">${_e(s.ref||'')}</span></div>`+
      (s.st==='tbd'?`<div class="ra-card-g g-tbd">${raIc('info')}답변 필요: ${s.unk.map(raQLabel).map(_e).join(', ')}${s.alts&&s.alts.length?` ${raTip('가능한 경로: '+[s.t,...s.alts].join(' / '))}`:''}</div>`:'')+
      (s.locked&&sb.length?`<div class="ra-card-g g-lock">${raIc('lock')}먼저: ${sb.slice(0,2).map(x=>`<button class="ra-link" onclick="raStepGo('${_a(x.id)}')">${x.no}. ${_e(x.t)}</button>`).join(', ')}${sb.length>2?` 외 ${sb.length-2}`:''}</div>`:'')+
      (ss==='next'&&s.desc?`<div class="ra-card-d">${_e(s.desc)}</div>`:'')+
      (ev?`<div class="ra-card-ev">${ev.map(e=>`<span class="ra-ev ${e.ok?'ok':e.warn?'warn':''}">${raIc(e.ok?'check':e.warn?'alert':'info')}${_e(e.l)}</span>`).join('')}${!s.done&&!s.locked&&ev.every(e=>e.ok)?`<button class="ra-chip btn" onclick="raProcCheck('${_a(s.id)}',true)">완료 처리</button>`:''}</div>`:'')+
      (sdocs.length?`<div class="ra-card-docs">${sdocs.map(d=>mode?`<button class="ra-chip btn" onclick="raGoDoc('${mode}','${d}')">${raIc('doc')}${_e(names[d])}</button>`:`<span class="ra-chip">${raIc('doc')}${_e(names[d])}</span>`).join('')}</div>`:'')+
      `<div class="ra-card-f">${s.done?`<span class="ra-ev ok">${raIc('check')}완료${s.doneAt?' '+raMd(s.doneAt):''}</span>`:r?`<span class="ra-card-dt">예정 ${r.e>r.s?`${raMd(raAddD(sc.start,r.s))}–${raMd(raAddD(sc.start,r.e))}`:raMd(raAddD(sc.start,r.s))}</span>`:''}</div>`+
      (ss==='next'?'<div class="ra-card-now">지금 할 일</div>':'')+`</div>`; };
  const lanes=`<div class="ra-lanes" style="--ra-lanes:${raPhases().length}">`+raPhases().map((ph,pi)=>{
    const ps=st.live.filter(s=>s.phase===ph.id), req=ps.filter(s=>s.st==='in'&&!s.optional), pd=req.filter(s=>s.done).length;
    const outs=st.out.filter(s=>s.phase===ph.id);
    const lst=!ps.length?'none':req.length&&pd===req.length&&!ps.some(s=>s.st==='tbd')?'done':ps.some(s=>next&&s.id===next.id)?'now':ps.every(s=>s.locked||s.st==='tbd')?'lock':'todo';
    return `<div class="ra-lane l-${lst}"><div class="ra-lane-h"><span class="ra-lane-n">${lst==='done'?raIc('tick'):pi+1}</span><div><b>${_e(ph.t)}</b>${ph.d?' '+raTip(ph.d+(ph.parallel?' · 이 국면의 단계는 같은 기간에 진행할 수 있습니다.':'')):''}</div><span class="ra-lane-c">${pd}/${req.length}</span></div>`+
      `<div class="ra-lane-p"><i style="width:${req.length?Math.round(pd/req.length*100):0}%"></i></div>`+
      (pi>0?(()=>{ const pids=raPhases().slice(0,pi).map(x=>x.id), left=st.live.filter(x=>pids.includes(x.phase)&&!x.optional&&!x.done);
        return `<div class="ra-gate ${left.length?'off':'on'}" title="${_e(left.map(x=>x.no+'. '+x.t).join('\n'))}">${raIc(left.length?'lock':'check')}${left.length?`관문: 앞 단계 ${left.length}개 남음`:'관문 통과'}</div>`; })():'')+
      (ps.length?ps.map(card).join(''):`<div class="ra-lane-empty">해당 단계 없음</div>`)+
      (outs.length?`<details class="ra-outs"><summary>해당 없음 ${outs.length}</summary>${outs.map(s=>`<div class="ra-out"><b>${_e(s.t)}</b><span>${_e(s.why.join(', '))}</span></div>`).join('')}</details>`:'')+`</div>`; }).join('')+`</div>`;
  const P=RA.proc.plan||{};
  const plan=`<div class="ra-plan-f"><label class="ra-f"><span>기준일 ${raTip('입안(내규안 작성)을 마칠 날 또는 오늘. 이 날부터 국면 순서대로 최소 기간을 더합니다.')}</span><input type="date" class="ra-in" value="${_e(sc.start)}" onchange="raPlanSet('start',this.value)"></label>`+
    `<label class="ra-f"><span>목표 시행일 ${raTip('정하면 여유·부족 일수를 계산하고 일정표에 표시합니다.')}</span><input type="date" class="ra-in" value="${_e(P.target||'')}" onchange="raPlanSet('target',this.value)"></label>`+
    `<div class="ra-plan-s">${raStats([{v:`${sc.total}일`,l:'최소 소요',ic:'proc',tone:'acc',tip:sc.brk.join(' + ')},{v:raMd(sc.end),l:'시행 가능일',ic:'check',tone:'acc'},...(sc.slack!=null?[{v:sc.slack>=0?`+${sc.slack}일`:`${sc.slack}일`,l:sc.slack>=0?'목표까지 여유':'목표 대비 부족',ic:sc.slack>=0?'check':'alert',tone:slackTone}]:[])])}</div></div>`+
    raGantt(st,sc)+
    `<div class="ra-save"><div class="ra-row" style="margin:0"><span class="ra-sub">${raIc('doc')} 추진계획표 — 단계·담당·근거·예정일·산출 문서·상태</span><span class="ra-sep"></span><button class="svc-btn yes" onclick="raPlanExport('hwpx')">한글(.hwpx)</button><button class="svc-btn" title="단계별 예정일을 Outlook·구글·네이버 캘린더로 가져올 수 있는 파일(전날 오전 9시 알림)" onclick="raPlanIcs()">캘린더(.ics)</button></div></div>`;
  const sum=(RA_ORG.rules_summary||[]).map(([h,t])=>`<div class="ra-rule"><b>${_e(h)}</b><p>${_e(t)}</p></div>`).join('');
  return `<div class="ra-wide ra-procdash">${kpis}`+
    raSec(1,'해당 여부',raTip('답에 따라 단계·기간·문서가 정해집니다. 답하지 않은 조건에 걸린 단계는 “조건 미정”으로 표시됩니다.'),qs)+
    raSec(2,'프로세스 맵',raTip('행위 주체(행) × 국면(열). 단계를 누르면 아래 체크리스트로 이동합니다.'),raProcMap(st))+
    raSec(3,'단계별 체크리스트',raTip(`앞 국면의 필수 단계와 선행 단계를 마쳐야 다음 단계가 열립니다(관문). 체크하면 완료일이 이 브라우저에 저장됩니다.${mode?' 문서 칩을 누르면 해당 문서로 이동합니다.':''}`),lanes)+
    raSec(4,'일정 계획',raTip('국면 순서대로 최소 기간을 더해 예정일을 계산합니다. 병행 국면은 가장 긴 기간만 셉니다.'),plan)+
    (raProcSpecial()?raSec(5,`${_e(RA_ORG.reg_word)}심의 특례`,raTip(`상급위원회에서 심의하거나 다른 위원회 심의로 ${RA_ORG.reg_word}심의를 대신하는 경우입니다(「${raRules()}」 ${raPCfg().special.ref||''}). ${RA_ORG.reg_word} 이름을 누르면 원문이 열립니다.`),raProcSpecial()):'')+
    `<details class="ra-sec ra-sec-det"><summary class="ra-sec-h"><div class="ra-sec-t"><h2>작성 기준 요약${raRules()?` — 「${_e(raRules())}」`:''}</h2></div>${raTip('절차·심의기준·기관 명칭은 기관 프로필(org_config.json)에서 바꿀 수 있습니다')}</summary><div class="ra-rules">${sum||'<div class="ra-empty">기관 프로필에 작성 기준 요약이 없습니다.</div>'}</div></details>`+
    `<div class="ra-foot"><button class="svc-btn ghost sm" onclick="if(confirm('해당 여부 답변·진행 체크·일정을 모두 지울까요?')){RA.proc={ans:{},chk:{},plan:{}};_raSave();raRender();}">절차 초기화</button></div></div>`;
}

// ══════════════════════════════════════════════════════════════════════════
// 다른 기관 사규(알리오) — 공공기관 경영정보 공개시스템의 내부규정을 찾아 조문을 참고로 쓴다
// 서버(/api/regagent/alio/*)가 알리오에서 기관 목록·규정 검색·현행본 파일을 받아 조문으로 바꾼다.
// 기관이 많으면 화면이 12곳씩 나눠 부르고(진행률·중지), 고른 조문은 제정 초안·개정 수정안 작성 때 참고 자료로 넘긴다.
// ══════════════════════════════════════════════════════════════════════════
let _raAlioOrgs=null, _raAlioRun=0;
// 알리오 검색 상태 — 제정·개정이 따로 갖는다(한쪽 검색이 다른 쪽에 섞이지 않게). 예전 한 덩어리 저장값은 제정 쪽으로 옮긴다
function raAl(mode){
  mode=mode==='amend'?'amend':mode==='enact'?'enact':(RA.tab==='amend'?'amend':'enact');
  if(!RA.alio||RA.alio.q!==undefined) RA.alio={enact:RA.alio&&RA.alio.q!==undefined?RA.alio:null, amend:null};
  if(!RA.alio[mode]) RA.alio[mode]={q:'',cat:'',scope:'peer',picked:[],res:null,open:{},old:false};
  return RA.alio[mode];
}
function raAlioSet(mode, q, R){
  Object.assign(raAl(mode),{q, res:{q, cat:'', total:R.orgs, searched:R.orgs, hits:R.hits, failed:[], timedOut:[], truncated:[]}, open:Object.fromEntries(R.opened.map(x=>[x.h.orgId+'|'+x.h.idx,{data:x.d}])), busy:false});
}
// ── 유관기관 수치 비교: 개정하는 항목의 금액·일수를 다른 기관 사규에서 찾아 분포로 ─────────────
const RA_VAL_UNITS=['원','일','개월','년','시간','%','회'];
function raValNum(m){ const n=parseFloat(String(m[1]).replace(/,/g,'')), u=String(m[2]).replace(/\s/g,''); return u==='억원'?n*1e8:u==='천만원'?n*1e7:u==='백만원'?n*1e6:u==='만원'?n*10000:u==='천원'?n*1000:n; }
function raValUnit(u){ u=String(u).replace(/\s/g,''); return /원$/.test(u)?'원':u==='퍼센트'?'%':u; }
// 개정안에서 수치를 바꾼 첫 문장 → 항목 낱말·단위·현행/개정 값(담당자가 고칠 수 있다)
function raValGuess(){
  const Q=/(\d[\d,]*(?:\.\d+)?)\s*(만\s*원|천\s*원|원|일|개월|년|시간|퍼센트|%|회)(?![장칙본래격반비부자정괄련요급도의사계])/g;   // 조사는 붙어도 되고(2만원으로) 일비·원장·회의 같은 낱말만 뺀다
  const stop=/^(다만|경우|이내|이상|이하|범위|매월|매년|지급|해당|각각|최대|최소|1인당|1박당|1일)$/;
  for(const c of raCfChanges()){
    const ov=[...String(c.old).matchAll(Q)].map(m=>m[0].replace(/\s/g,''));
    for(const m of String(c.body).matchAll(Q)){
      if(ov.includes(m[0].replace(/\s/g,''))) continue;
      const words=String(c.body).slice(0,m.index).split(/[\s,·「」()]+/).filter(Boolean).reverse()
        .map(w=>w.replace(/(은|는|이|가|을|를|의|에|으로|로|과|와|도|별)$/,''));
      const item=words.find(w=>w.length>=2&&/^[가-힣]+$/.test(w)&&!stop.test(w))||'';
      const old=[...String(c.old).matchAll(Q)].find(o=>raValUnit(o[2])===raValUnit(m[2]));
      return {item, unit:raValUnit(m[2]), val:raValNum(m), old:old?raValNum(old):null, no:c.no};
    }
  }
  return {item:'', unit:'원', val:null, old:null};
}
function raValFmt(v,u){ if(v==null||isNaN(v)) return '—'; return (u==='원'?Math.round(v).toLocaleString('ko-KR'):String(+(+v).toFixed(2)))+u; }
function raValStats(vals){ const v=vals.filter(x=>typeof x==='number'&&isFinite(x)).sort((a,b)=>a-b); if(!v.length) return null;
  const mid=v.length%2?v[(v.length-1)/2]:(v[v.length/2-1]+v[v.length/2])/2; return {n:v.length, min:v[0], max:v[v.length-1], med:mid}; }
function raVal(){ const A=RA.amend; if(!A.valcmp){ const g=raValGuess(); A.valcmp={item:g.item, unit:g.unit, q:raAlioGuess('amend'), rows:null}; } return A.valcmp; }
function raValSet(k,v){ raVal()[k]=v; _raSave(); }
function raValRun(){ return raOnce('valcmp', _raBenchRun); }
async function _raBenchRun(){
  const B=raVal(), box=document.getElementById('raValBox'), A=RA.amend;
  if(String(B.item).replace(/\s/g,'').length<2){ _toast('비교할 항목(예: 일비, 경조휴가)을 적으세요.'); return; }
  if(!String(B.q||'').trim()){ _toast('찾을 규정명(예: 여비, 복무)을 적으세요.'); return; }
  const prog=(t)=>{ if(box) box.innerHTML=raValForm(B)+raSpin(t); };
  prog('유관 기관 사규를 찾는 중…');
  let D; try{ D=await raAlioOrgs(); }catch(e){ if(box) box.innerHTML=raValForm(B)+raErr(e.message); return; }
  const ids=raAlioScopeIds(D,'peer'), names=Object.fromEntries(D.orgs.map(o=>[o.id,o.name]));
  if(!ids.length){ if(box) box.innerHTML=raValForm(B)+raErr('유관 기관이 설정되어 있지 않습니다(org_config.json alio.peer_depts).'); return; }
  const hits=[], q=String(B.q).trim(), qk=q.replace(/\s+/g,'');
  for(let i=0;i<ids.length;i+=D.batch||12){
    const d=await raPost('/api/regagent/alio/search',{q, orgs:ids.slice(i,i+(D.batch||12))});
    if(d.success) hits.push(...d.hits.filter(h=>!h.superseded));
  }
  const best={};                                             // 기관마다 규정명이 검색어로 시작하는(가장 최근) 하나
  hits.sort((a,b)=>(alioBase(a.title).replace(/\s+/g,'').startsWith(qk)?0:1)-(alioBase(b.title).replace(/\s+/g,'').startsWith(qk)?0:1)||String(b.enf).localeCompare(String(a.enf)));
  hits.forEach(h=>{ if(!best[h.orgId]) best[h.orgId]=h; });
  const pick=Object.values(best).slice(0,15), rows=[];
  let k=0;
  const one=async h=>{ const d=await raPost('/api/regagent/bench/rule',{...h, item:B.item, unit:B.unit});
    rows.push({org:h.org||names[h.orgId]||h.orgId, title:alioBase(h.title), url:d.url||'', matches:d.success?raArr(d.matches):[], error:d.success?'':(d.error||'조회 실패'), use:true});
    k++; prog(`유관 기관 사규에서 “${B.item}” 수치를 찾는 중 ${k}/${pick.length}`); };
  for(let i=0;i<pick.length;i+=3) await Promise.all(pick.slice(i,i+3).map(one));
  if(A!==RA.amend) return;
  rows.sort((a,b)=>(b.matches.length?1:0)-(a.matches.length?1:0)||a.org.localeCompare(b.org,'ko'));
  Object.assign(B,{rows, orgs:ids.length, at:raToday(0), key:B.item+'|'+B.unit+'|'+q}); _raSave();
  if(box) box.innerHTML=raValView();
}
function raValForm(B){
  return `<div class="ra-grid2"><label class="ra-f"><span>항목</span><input class="ra-in" value="${_e(B.item||'')}" placeholder="예) 일비, 경조휴가, 당직비" oninput="raValSet('item',this.value)"></label>`+
    `<div class="ra-grid2"><label class="ra-f"><span>단위</span><select class="ra-in" onchange="raValSet('unit',this.value)">${RA_VAL_UNITS.map(u=>`<option ${u===B.unit?'selected':''}>${u}</option>`).join('')}</select></label>`+
    `<label class="ra-f"><span>찾을 규정명</span><input class="ra-in" value="${_e(B.q||'')}" placeholder="예) 여비" oninput="raValSet('q',this.value)"></label></div></div>`+
    `<div class="ra-row"><button class="svc-btn" onclick="raValRun()">${raIc('search')}유관 기관 수치 비교</button></div>`;
}
function raValView(){
  const B=raVal(), g=raValGuess();
  let h=raValForm(B);
  if(!B.rows) return h+`<div class="ra-hint">개정하는 항목을 유관 기관 사규와 견줍니다. 개정 이유서의 “다른 기관 사례” 근거로 쓸 수 있습니다.</div>`;
  const found=B.rows.filter(r=>r.matches.length), used=found.filter(r=>r.use), st=raValStats(used.map(r=>r.matches[0].first));
  const mine=g.val!=null&&g.unit===B.unit?`<span class="ra-sub">우리 기관 현행 ${raValFmt(g.old,B.unit)} → 개정안 ${raValFmt(g.val,B.unit)}</span>`:'';
  h+=raStats([{v:B.rows.length,l:'조회한 기관 규정'},{v:found.length,l:`“${B.item}” 수치를 찾은 곳`,tone:found.length?'acc':'n'},
    {v:st?raValFmt(st.med,B.unit):'—',l:'중앙값(포함한 곳)'},{v:st?`${raValFmt(st.min,B.unit)}~${raValFmt(st.max,B.unit)}`:'—',l:'범위'}])+(mine?`<div class="ra-row">${mine}</div>`:'');
  if(found.length>1) h+=`<div class="ra-row">${raAllNone('raValUseAll(true)','raValUseAll(false)',used.length)}</div>`;
  if(found.length) h+=`<div class="ra-tbl-w"><table class="ra-tbl ra-valcmp"><thead><tr><th>포함</th><th>기관</th><th>규정·조문</th><th>수치</th><th>문장</th></tr></thead><tbody>`+
    B.rows.map((r,i)=>r.matches.length?`<tr><td><input type="checkbox" aria-label="${_e(r.org)} 포함" ${r.use?'checked':''} onchange="raValUse(${i},this.checked)"></td><td>${_e(r.org)}</td>`+
      `<td>${r.url?`<a class="ra-link" href="${_e(r.url)}" target="_blank" rel="noopener">${_e(r.title)}</a>`:_e(r.title)}<div class="ra-sub">${r.matches[0].no==='별표'?'별표':_e(raLbl(r.matches[0].no||''))}${r.matches[0].title?`(${_e(r.matches[0].title)})`:''}</div></td>`+
      `<td class="num">${raValFmt(r.matches[0].first,B.unit)}</td><td><div class="ra-cf-t">${_e(r.matches[0].text)}</div></td></tr>`:'').join('')+`</tbody></table></div>`;
  const miss=B.rows.filter(r=>!r.matches.length);
  if(miss.length) h+=`<div class="ra-hint">찾지 못한 곳 ${miss.length}곳: ${miss.map(r=>_e(r.org)+(r.error?`(${_e(r.error)})`:'')).join(', ')}. 표로만 적은 수치는 찾지 못할 수 있습니다.</div>`;
  if(st) h+=`<div class="ra-row"><button class="svc-btn" onclick="raValRef()">${raIc('doc')}참고 자료에 넣기</button><span class="ra-hint">고른 기관 ${st.n}곳의 수치를 개정 이유서 근거로 씁니다.</span></div>`;
  return h;
}
function raValUseAll(on){ const B=raVal(); raArr(B.rows).forEach(r=>{ if(r.matches&&r.matches.length) r.use=!!on; }); _raSave(); const box=document.getElementById('raValBox'); if(box) box.innerHTML=raValView(); }
function raValUse(i,on){ const B=raVal(); if(B.rows&&B.rows[i]){ B.rows[i].use=!!on; _raSave(); const box=document.getElementById('raValBox'); if(box) box.innerHTML=raValView(); } }
function raValText(B){ if(!B||!B.rows) return ''; const used=B.rows.filter(r=>r.use&&r.matches.length), st=raValStats(used.map(r=>r.matches[0].first)); if(!st) return '';
  return `유관 기관 사규(알리오, ${B.at} 조회)의 ${B.item}: ${st.n}곳 중앙값 ${raValFmt(st.med,B.unit)}(${raValFmt(st.min,B.unit)}~${raValFmt(st.max,B.unit)}). `+
    used.map(r=>`${r.org} ${raValFmt(r.matches[0].first,B.unit)}`).join(', ')+'.'; }
function raValRef(){ const t=raValText(raVal()); if(!t) return; const A=RA.amend; A.refText=(A.refText?A.refText.replace(/\s+$/,'')+'\n':'')+t; _raSave(); raRerender('amend'); _toast('참고 자료에 넣었습니다. 이유서에 인용하기 전에 각 기관 원문을 확인하세요.'); }
// 알리오가 안 될 때 화면을 다시 그릴 때마다 묻지 않게 — 저절로 부르는 곳(auto)은 실패를 1분 동안 기억한다.
// 사람이 누른 조회·다시 시도는 언제나 다시 묻는다.
let _raAlioFail=null;
async function raAlioOrgs(auto){
  if(_raAlioOrgs) return _raAlioOrgs;
  if(auto && _raAlioFail && Date.now()-_raAlioFail.at<60000) throw new Error(_raAlioFail.msg);
  const d=await raGet('/api/regagent/alio/orgs');
  if(!d.success){ _raAlioFail={at:Date.now(), msg:d.error||'알리오 기관 목록을 불러오지 못했습니다.'}; throw new Error(_raAlioFail.msg); }
  _raAlioFail=null; _raAlioOrgs=d; return d;
}
// 검색어 추정: 내규명에서 종류 끝말을 뗀 핵심어(“업무용 드론 운영지침” → “드론”, “여비규정” → “여비”)
function raAlioGuess(mode){
  const t=String(mode==='enact'?RA.enact.title:RA.amend.title||'').replace(/\s*(시행세칙|운영지침|운영규정|운영규칙|관리규정|관리규칙|관리지침|규정|규칙|세칙|지침|요령|기준|예규)$/,'').trim();
  // 끝말이 핵심어인 경우가 많다(“임직원 여비” → “여비”). 꾸밈말·흔한 말은 뺀다
  const w=t.split(/\s+/).map(x=>x.replace(/(에관한|에대한|에|의)$/,'')).filter(x=>x.length>=2&&!/^(업무용|관한|대한|운영|관리|및|등|임직원|직원|기관|한국\S*|공공)$/.test(x));
  // 규정명 검색은 글자 그대로 맞추므로 한 낱말로: 흔한 동작어를 빼고 가장 긴(구체적인) 낱말 — “직장 내 괴롭힘 예방 및 처리” → “괴롭힘”
  const head=w.filter(x=>!/^(예방|처리|운영|관리|시행|업무|지급|등)$/.test(x));
  const pick=(head.length?head:w).slice().sort((a,b)=>b.length-a.length)[0];
  return (pick||t).slice(0,20);
}
function raAlioScopeIds(D, scope, picked){
  const me=D.self, all=D.orgs.filter(o=>o.id!==me);
  if(scope==='pick') return (picked||[]).filter(id=>D.orgs.some(o=>o.id===id));
  if(scope==='type'){ const t=(D.orgs.find(o=>o.id===me)||{}).type; return all.filter(o=>!t||o.type===t).map(o=>o.id); }
  if(scope==='all') return all.map(o=>o.id);
  return D.peers.slice();
}
function raAlioView(mode){
  const S=raAl(mode), D=_raAlioOrgs;
  if(!D&&!_raBusy.alioOrgs){ _raBusy.alioOrgs=true; raAlioOrgs(true).then(()=>raAlioRedraw(mode)).catch(()=>{}).finally(()=>{ _raBusy.alioOrgs=false; }); }
  if(!S.q) S.q=raAlioGuess(mode);
  const cats=D?Object.entries(D.categories):[['K1100','인사·복무·징계'],['K1200','보수'],['K1300','직제'],['K1400','기타'],['K1500','정관']];
  const n=k=>D?` ${raAlioScopeIds(D,k,S.picked).length}곳`:'';
  const scopes=[['peer','유관 기관'],['type','같은 유형'],['all','전체(오래 걸림)'],['pick','직접 고르기']];
  const head=`<div class="ra-row ra-al-q"><input class="ra-in" style="max-width:200px" placeholder="규정명 검색어 (예: 여비, 드론)" value="${_e(S.q)}" oninput="raAl('${mode}').q=this.value;_raSave()" onkeydown="if(event.key==='Enter')raAlioSearch('${mode}')">`+
    `<select class="ra-in sm" aria-label="알리오 규정 분류" style="max-width:130px" onchange="raAl('${mode}').cat=this.value;_raSave()"><option value="">모든 분류</option>${cats.map(([k,l])=>`<option value="${k}"${S.cat===k?' selected':''}>${_e(l)}</option>`).join('')}</select>`+
    `<select class="ra-in sm" aria-label="찾을 기관 범위" style="max-width:170px" onchange="raAl('${mode}').scope=this.value;_raSave();raAlioRedraw('${mode}')">${scopes.map(([k,l])=>`<option value="${k}"${S.scope===k?' selected':''}>${l}${n(k)}</option>`).join('')}</select>`+
    (S.busy?`<button class="svc-btn ghost" onclick="raAlioStop('${mode}')">중지</button>`:`<button class="svc-btn" onclick="raAlioSearch('${mode}')">${raIc('search')}알리오에서 찾기</button>`)+
    raTip('공공기관 경영정보 공개시스템(알리오)에 공시된 다른 기관 내부규정을 규정명으로 찾습니다. 조문을 열어 체크하면 초안·수정안 작성 때 참고합니다. 기관명·직위는 우리 기관에 맞게 바꿔 쓰세요.')+`</div>`;
  let pick='';
  if(S.scope==='pick'&&D){ const q=(S.pq||'').replace(/\s+/g,'');
    const list=D.orgs.filter(o=>o.id!==D.self&&(!q||(o.name+o.dept).replace(/\s+/g,'').includes(q))).slice(0,60);
    pick=`<div class="ra-pick"><div class="ra-pick-h">기관 고르기 <b>${S.picked.length}</b>곳 <input class="ra-in sm" placeholder="기관명·주무부처" value="${_e(S.pq||'')}" oninput="raAl('${mode}').pq=this.value;raAlioRedraw('${mode}')">`+
      raAllNone(`raAlioPickAll('${mode}',true)`,`raAlioPickAll('${mode}',false)`,S.picked.length,!!q)+`</div><div class="ra-pick-l">`+
      list.map(o=>`<label class="ra-pick-i"><input type="checkbox" ${S.picked.includes(o.id)?'checked':''} onchange="raAlioPick('${mode}','${_a(o.id)}',this.checked)"><span><b>${_e(o.name)}</b> <em>${_e(o.dept)}${RA_VR}${_e(o.type)}</em></span></label>`).join('')+`</div></div>`; }
  return `<div class="ra-al" id="raAlio">`+head+pick+`<div id="raAlioRes">${raAlioResView(mode)}</div></div>`;
}
function raAlioRedraw(mode){ const b=document.getElementById('raAlio'); if(b) b.outerHTML=raAlioView(mode); }
function raAlioPickAll(mode,on){
  const S=raAl(mode), D=_raAlioOrgs; if(!D) return;
  if(!on) S.picked=[];
  else { const q=(S.pq||'').replace(/\s+/g,''); D.orgs.filter(o=>o.id!==D.self&&(!q||(o.name+o.dept).replace(/\s+/g,'').includes(q))).slice(0,60).forEach(o=>{ if(!S.picked.includes(o.id)) S.picked.push(o.id); }); }
  _raSave(); raAlioRedraw(mode);
}
function raAlioPick(mode,id,on){ const S=raAl(mode); S.picked=S.picked.filter(x=>x!==id); if(on) S.picked.push(id); _raSave(); }
function raAlioStop(mode){ _raAlioRun++; raAl(mode).busy=false; _raSave(); raAlioRedraw(mode); }
async function raAlioSearch(mode){
  const S=raAl(mode); if(!String(S.q).trim()&&!S.cat){ _toast('규정명 검색어를 넣으세요.'); return; }
  const box=document.getElementById('raAlioRes'); if(box) box.innerHTML=raSpin('알리오 기관 목록을 불러오는 중…');
  let D; try{ D=await raAlioOrgs(); }catch(e){ if(box) box.innerHTML=raErr(e.message); return; }
  const ids=raAlioScopeIds(D,S.scope,S.picked); if(!ids.length){ if(box) box.innerHTML=raErr('조회할 기관을 고르세요.'); return; }
  const run=++_raAlioRun, B=D.batch||12;
  S.busy=true; S.res={q:S.q.trim(), cat:S.cat, total:ids.length, searched:0, hits:[], failed:[], timedOut:[]}; S.open={}; raAlioRedraw(mode);
  for(let i=0;i<ids.length;i+=B){
    if(run!==_raAlioRun) return;
    const d=await raPost('/api/regagent/alio/search',{q:S.res.q, category:S.cat, orgs:ids.slice(i,i+B)});
    if(run!==_raAlioRun){ raAlioRedraw(mode); return; }
    if(!d.success){ S.res.error=d.error||'알리오 조회 실패'; break; }
    S.res.hits.push(...d.hits); S.res.failed.push(...d.failed); S.res.timedOut.push(...d.timedOut); S.res.searched+=d.searched; (S.res.truncated=S.res.truncated||[]).push(...(d.truncated||[]));
    const b=document.getElementById('raAlioRes'); if(b) b.innerHTML=raAlioResView(mode);
  }
  if(S.res.timedOut.length&&run===_raAlioRun&&!S.res.error){         // 시간 안에 못 본 기관은 한 번 더(나눠서)
    const again=S.res.timedOut.splice(0).map(t=>t.orgId);
    for(let i=0;i<again.length&&run===_raAlioRun;i+=4){
      const d=await raPost('/api/regagent/alio/search',{q:S.res.q, category:S.cat, orgs:again.slice(i,i+4)});
      if(!d.success){ again.slice(i,i+4).forEach(id=>S.res.timedOut.push({orgId:id,org:id,error:'시간 제한'})); continue; }
      S.res.hits.push(...d.hits); S.res.failed.push(...d.failed); S.res.timedOut.push(...d.timedOut); S.res.searched+=d.searched;
    }
  }
  S.busy=false; _raSave(); raAlioRedraw(mode);
}
function raAlioResView(mode){
  const S=raAl(mode), R=S.res; if(!R) return `<div class="ra-empty sm">${raIc('search')}다른 기관 사규를 찾아보세요 ${raTip('예) 제정 “드론 운영지침” → 검색어 “드론”, 개정 “여비규정” → “여비”')}</div>`;
  const hits=R.hits.filter(h=>S.old||!h.superseded);
  const pct=R.total?Math.round(R.searched/R.total*100):0;
  let html=(S.busy?`<div class="ra-prog"><i style="width:${pct}%"></i></div>`:'')+
    `<div class="ra-meta">${R.searched}/${R.total}곳 조회${RA_VR}규정 <b>${hits.length}</b>건${R.hits.length>hits.length?` <button class="ra-link" onclick="raAl('${mode}').old=true;raAlioRedraw('${mode}')">옛 판 ${R.hits.length-hits.length}건 보기</button>`:''}`+
    (R.failed.length+R.timedOut.length?`${RA_VR}<span class="ra-chip warn" title="${_e([...R.failed,...R.timedOut].map(f=>f.org+': '+f.error).join('\n'))}">조회 못 한 기관 ${R.failed.length+R.timedOut.length}곳</span>`:'')+
    ((R.truncated||[]).length?`${RA_VR}<span class="ra-chip warn" title="${_e(R.truncated.map(t=>`${t.org}: ${t.total}건 중 ${t.shown}건`).join('\n'))}">일부만 표시 ${R.truncated.length}곳 — 검색어를 넣으세요</span>`:'')+`</div>`;
  if(R.error) html+=raErr(R.error);
  if(!hits.length) return html+(S.busy?'':`<div class="ra-empty sm">찾은 규정이 없습니다. 검색어를 줄이거나(예: “여비규정” → “여비”) 조회 범위를 넓혀 보세요.</div>`);
  const sel=raAlioSel(mode);
  html+=`<ul class="ra-al-l">`+hits.slice(0,80).map(h=>{ const k=h.orgId+'|'+h.idx, O=S.open[k];
    const nsel=Object.keys(sel).filter(x=>x.startsWith('alio|'+k+'|')).length;
    return `<li class="${O?'on':''}"><div class="ra-al-h"><button class="ra-link ra-al-t" onclick="raAlioOpen('${mode}','${_a(k)}')">${_e(h.title)}</button>`+
      `<span class="ra-sub">${_e(h.org)}${RA_VR}${_e(h.categoryName)}${RA_VR}시행 ${_e(h.enf||'-')}</span>${h.superseded?'<span class="ra-chip">옛 판</span>':''}${nsel?`<span class="ra-chip sem">참고 ${nsel}</span>`:''}</div>`+
      (O?`<div class="ra-al-b">${raAlioRuleView(mode,k,h,O)}</div>`:'')+`</li>`; }).join('')+`</ul>`+(hits.length>80?`<div class="ra-meta">외 ${hits.length-80}건 — 검색어를 더 구체적으로 넣으세요</div>`:'');
  return html;
}
function raAlioSel(mode){ const S=RA[mode]; if(mode==='enact') return S.refs=S.refs||{}; return S.alioRefs=S.alioRefs||{}; }
async function raAlioOpen(mode, k){
  const S=raAl(mode); if(S.open[k]&&!S.open[k].err){ delete S.open[k]; raAlioResRedraw(mode); return; }
  const h=S.res.hits.find(x=>x.orgId+'|'+x.idx===k); if(!h) return;
  S.open[k]={loading:true}; raAlioResRedraw(mode);
  const ctx=mode==='enact'?[S.res.q,RA.enact.purpose,RA.enact.contents].join(' '):[S.res.q,RA.amend.intent,...Object.keys(RA.amend.sel||{}).map(no=>(raOld(no)||{}).title||'')].join(' ');
  const d=await raPost('/api/regagent/alio/rule',{orgId:h.orgId, idx:h.idx, category:h.category, table:h.table, idxName:h.idxName, mod:h.mod, kw:S.res.q, q:ctx.slice(0,300)});
  if(S.open[k]&&S.open[k].loading) S.open[k]=d.success?{data:d}:{err:d.error||'규정 파일을 읽지 못했습니다.'}; raAlioResRedraw(mode);
}
function raAlioResRedraw(mode){ const b=document.getElementById('raAlioRes'); if(b) b.innerHTML=raAlioResView(mode); }
function raAlioRuleView(mode,k,h,O){
  if(O.loading) return raSpin('알리오에서 현행본 파일을 받아 조문을 읽는 중... (5~15초)');
  if(O.err) return raErr(O.err)+`<button class="ra-link" onclick="raAlioOpen('${mode}','${_a(k)}')">다시 시도</button>`;
  const d=O.data, sel=raAlioSel(mode);
  const rel=x=>x.rel!==undefined?x.rel:x.score>0;
  const arts=(d.articles.some(rel)?d.articles.filter(rel):d.articles).slice(0,8);
  return `<div class="ra-meta">${_e(d.file.fileName)}${RA_VR}${d.count}개 조${d.versions>1?`${RA_VR}제·개정 이력 ${d.versions}건 중 현행본`:''} <a class="ra-link" href="${_e(d.url)}" target="_blank" rel="noopener">알리오 원문</a></div>`+
    (d.warning?`<div class="ra-note ra-note-i">${raIc('info')}<span>${_e(d.warning)}</span></div>`+(d.excerpt?`<pre class="ra-doc" style="max-height:220px">${_e(d.excerpt)}</pre>`:''):'')+
    (arts.length>1?`<div class="ra-row">${raAllNone(`raAlioRefAll('${mode}','${_a(k)}',true)`,`raAlioRefAll('${mode}','${_a(k)}',false)`,arts.filter(a=>sel[`alio|${k}|${a.no}`]).length)}</div>`:'')+
    arts.map(a=>{ const key=`alio|${k}|${a.no}`;
      return `<label class="ra-sima"><input type="checkbox" ${sel[key]?'checked':''} onchange="raAlioRef('${mode}','${_a(key)}',this.checked)"><span><b>${_e(raLbl(a.no))}(${_e(a.title)})</b>${rel(a)?' <span class="ra-chip sem">관련</span>':''}<br><em>${_e(a.body.slice(0,320))}${a.body.length>320?'…':''}</em></span></label>`; }).join('')+
    (d.toc.length?`<details class="ra-det"><summary>조문 체계 ${d.toc.length}개 조</summary><div class="ra-toc" style="display:block">${d.toc.map(_e).join(''+RA_VR+'')}</div></details>`:'');
}
function raAlioRefAll(mode, k, on){
  const S=raAl(mode), O=S.open[k], d=O&&O.data; if(!d) return;
  const rel=x=>x.rel!==undefined?x.rel:x.score>0;
  (d.articles.some(rel)?d.articles.filter(rel):d.articles).slice(0,8).forEach(a=>raAlioRef(mode,`alio|${k}|${a.no}`,on));
  raAlioResRedraw(mode);
}
function raAlioRef(mode, key, on){
  const S=raAl(mode), sel=raAlioSel(mode); const [,org,idx,no]=key.split('|');
  const h=S.res.hits.find(x=>x.orgId===org&&x.idx===idx), O=S.open[org+'|'+idx]; const a=O&&O.data&&O.data.articles.find(x=>x.no===no);
  if(on&&h&&a) sel[key]={reg:alioBase(h.title), org:h.org, no:a.no, title:a.title, body:a.body, src:'alio'}; else delete sel[key];
  _raSave(); const c=document.getElementById('raRefCnt'); if(c) c.textContent=Object.keys(sel).length;
  const t=document.getElementById('raAlioCnt'); if(t) t.textContent=Object.keys(sel).length;
}
function alioBase(t){ return String(t||'').replace(/[(（\[]\s*(?:제정|개정|시행|전부개정|일부개정)?\s*[`'’]?[\d.\s년월일~-]{4,}\s*(?:제정|개정|시행)?\s*[)）\]]/g,'').trim(); }


// 에이전트·검토용: 유관 기관에서 규정을 찾아 현행본 조문 가운데 관련 조문을 골라 온다(알리오)
// → {hits, refs:{key:{reg,org,no,title,body,src}}, opened:[{h,d}], note}. 알리오에 닿지 않으면 note 에 사유를 담고 빈 결과
async function raAlioCollect(q, ctx, o){
  o=Object.assign({maxRules:2, maxArts:2, scope:'peer'},o||{});
  const out={hits:[], refs:{}, opened:[], note:'', orgs:0, failed:[]};
  let D; try{ D=await raAlioOrgs(true); }catch(e){ out.note=e.message; return out; }
  const ids=raAlioScopeIds(D,o.scope);
  out.orgs=ids.length; if(!ids.length){ out.note='유관 기관이 설정되어 있지 않습니다(org_config.json alio.peer_depts).'; return out; }
  const B=D.batch||12;
  for(let i=0;i<ids.length;i+=B){
    const d=await raPost('/api/regagent/alio/search',{q, orgs:ids.slice(i,i+B)});
    if(!d.success){ out.note=d.error||'알리오 조회 실패'; break; }
    out.hits.push(...d.hits.filter(h=>!h.superseded)); out.failed.push(...(d.failed||[]),...(d.timedOut||[]));
  }
  if(!out.hits.length&&out.failed.length&&out.failed.length>=ids.length/2&&!out.note)
    out.note=`유관 기관 ${out.failed.length}곳을 조회하지 못했습니다(${(out.failed[0]||{}).error||'알리오 응답 없음'})`;
  const toks=String(q).replace(/\s+/g,'');
  out.hits.sort((a,b)=>(alioBase(a.title).replace(/\s+/g,'').startsWith(toks)?0:1)-(alioBase(b.title).replace(/\s+/g,'').startsWith(toks)?0:1)||String(b.enf).localeCompare(String(a.enf)));
  const seenOrg=new Set(); let tries=0;
  for(const h of out.hits){
    if(out.opened.length>=o.maxRules||tries>=o.maxRules*2) break;   // 실패해도 시도 수는 정해 둔다
    if(seenOrg.has(h.orgId)) continue;                      // 기관마다 하나씩
    tries++;
    const d=await raPost('/api/regagent/alio/rule',{orgId:h.orgId, idx:h.idx, category:h.category, table:h.table, idxName:h.idxName, mod:h.mod, kw:q, q:String(ctx||'').slice(0,300)});
    if(!d.success){ if(/^(SCHEMA|NETWORK)$/.test(d.kind||'')){ out.note=d.error||out.note; break; } continue; }
    seenOrg.add(h.orgId); out.opened.push({h,d});
    d.articles.filter(a=>a.rel!==undefined?a.rel:a.score>0).slice(0,o.maxArts).forEach(a=>{ out.refs[`alio|${h.orgId}|${h.idx}|${a.no}`]={reg:alioBase(h.title), org:h.org, no:a.no, title:a.title, body:a.body, src:'alio'}; });
  }
  return out;
}
// ── 제정: 규정명을 적으면 다른 기관(알리오)의 같은 종류 규정을 미리 찾아 참고 자료·조 구성으로 담는다 ──
let _raEnPreRun=0;
async function raEnactAlioPre(force){
  const E=RA.enact, q=raAlioGuess('enact');
  if(!String(E.title||'').trim()||!q||q.length<2) return;
  if(!force&&E.alioPre&&E.alioPre.q===q&&E.alioPre.st!=='err') return;      // 같은 검색어로 이미 찾았으면 그대로
  const run=++_raEnPreRun; E.alioPre={q,st:'run'}; raEnactPreDraw();
  let R; try{ R=await raAlioCollect(q,[E.title,E.purpose,E.contents].join(' '),{maxRules:3,maxArts:3}); }
  catch(e){ R={hits:[],refs:{},opened:[],note:(e&&e.message)||'알리오 조회 실패',orgs:0,failed:[]}; }
  if(run!==_raEnPreRun||E!==RA.enact) return;                            // 그사이 규정명을 바꿨거나 새로 시작함
  Object.keys(E.refs||{}).forEach(k=>{ if(E.refs[k]&&E.refs[k].auto) delete E.refs[k]; });   // 전에 자동으로 담은 것은 바꾼다
  if(!R.hits.length){ E.alioPre={q,st:R.note?'err':'none',note:R.note||'',orgs:R.orgs}; _raSave(); raEnactPreDraw(); return; }
  raAlioSet('enact',q,R);
  E.refs=E.refs||{}; let added=0;
  Object.entries(R.refs).forEach(([k,r])=>{ if(!E.refs[k]){ E.refs[k]=Object.assign({},r,{auto:true}); added++; } });
  if(!E.refTab){ E.refTab='alio'; E.simSrc='alio'; }                     // 2단계를 다른 기관 탭으로 연다(사용자가 고른 탭은 그대로)
  const ol=raEnactOutline();
  E.alioPre={q,st:'done',orgs:[...new Set(R.hits.map(h=>h.org))],hits:R.hits.length,refs:added,outline:ol.length,regs:R.opened.map(({h})=>`${h.org} 「${alioBase(h.title)}」`)};
  _raSave(); raEnactPreDraw();
  if(RA.tab==='enact'&&RA.enact.step===1) raRerender('enact');
}
// 1단계에서 바로 초안까지: 다른 기관 사례 찾기 → (우리 기관 비슷한 조문) → 초안 → 초안 화면. 점검은 4단계에 들어서면 자동
async function raEnactFast(){
  const E=RA.enact; if(!String(E.title||E.purpose||'').trim()){ _toast('내규명이나 제정 목적을 입력하세요.'); return; }
  if(_raBusy.enFast) return; _raBusy.enFast=true;
  try{
  RA.enact.step=2; _raSave(); raRerender('enact'); raWizTop();
  const box=document.getElementById('raDraft'); if(box) box.innerHTML=raSpin('다른 기관(알리오) 사례를 찾는 중…');
  await raEnactAlioPre();
  if(RA.enact!==E) return;
  if(!Object.values(E.refs||{}).some(r=>r&&r.src!=='alio')){                 // 우리 기관의 비슷한 조문도 두어 개 담는다
    const sm=await raPost('/api/regagent/similar',{topic:true,title:E.title,query:[E.title,E.purpose,E.contents].join(' ').slice(0,600),limit:4});
    if(sm.success) raArr(sm.regs).slice(0,2).forEach(g=>raArr(g.articles).slice(0,1).forEach(a=>{ E.refs[g.slug+'|'+a.no]={reg:g.title,no:a.no,title:a.title,body:a.body,auto:true}; }));
  }
  _raAuto['enDraft|'+raBasis('enact')]=1;                                  // 고리가 한 번 더 부르지 않게
  await raEnactDraft();
  } finally { _raBusy.enFast=false; }
}
function raEnactPreDraw(){ const b=document.getElementById('raEnactPre'); if(b) b.innerHTML=raEnactPreView(); }
function raEnactPreView(){
  const P=RA.enact.alioPre; if(!P) return String(RA.enact.title||'').trim()?'':`<p class="ra-wiz-hint">${raIc('info')}내규명을 적으면 다른 기관(알리오)의 같은 종류 규정을 찾아 참고 조문과 조 구성을 미리 담아 둡니다.</p>`;
  if(P.st==='run') return `<div class="ra-note ra-note-i">${raIc('search')}<span>다른 기관(알리오)에서 “${_e(P.q)}” 규정을 찾는 중…</span></div>`;
  if(P.st==='err') return `<div class="ra-note ra-note-i">${raIc('info')}<span>다른 기관(알리오) 사례를 찾지 못했습니다 — ${_e(String(P.note||'').replace(/\.$/,''))}. 초안은 그대로 만들 수 있습니다. <button class="ra-link" onclick="raEnactAlioPre(true)">다시 찾기</button></span></div>`;
  if(P.st==='none') return `<div class="ra-note ra-note-i">${raIc('info')}<span>유관 기관에서 “${_e(P.q)}” 규정을 찾지 못했습니다. 2단계 “다른 기관(알리오)”에서 검색어나 범위를 바꿔 볼 수 있습니다.</span></div>`;
  const orgs=raArr(P.orgs);
  return `<div class="ra-runbar">${raIc('bulk')}<span>다른 기관 <b>${orgs.length}</b>곳에 비슷한 규정이 있습니다: ${_e(raArr(P.regs).slice(0,3).join(', ')||orgs.slice(0,3).join(', '))}${raArr(P.regs).length>3?' 외':''}.`+
    ` 관련 조문 <b>${P.refs}</b>개를 참고 자료에 미리 담았고${P.outline?`, ${P.outline}곳의 조 구성을 초안 골격에 씁니다`:''}.</span>`+
    `<button class="svc-btn sm" onclick="RA.enact.refTab='alio';RA.enact.simSrc='alio';raWizGo('enact',1)">${raIc('search')}보고 고르기</button></div>`;
}
// 열어 본 다른 기관 규정의 조 구성(목차) — 초안 골격·AI에 “같은 종류 규정은 이런 조를 둔다”로 넘긴다
function raEnactOutline(){
  const S=raAl('enact'), hits=(S.res&&S.res.hits)||[], out=[];
  Object.entries(S.open||{}).forEach(([k,O])=>{ const d=O&&O.data; if(!d||!raArr(d.toc).length) return;
    const h=hits.find(x=>x.orgId+'|'+x.idx===k); if(!h) return;
    out.push({org:h.org, reg:alioBase(h.title), toc:raArr(d.toc).slice(0,60)}); });
  return out.slice(0,5);
}
function raAlioRefList(mode){ const R=mode==='enact'?RA.enact.refs:RA.amend.alioRefs; return Object.values(R||{}).filter(r=>r&&r.src==='alio'); }
function raAlioRefLine(r){ return `${r.org} 「${r.reg}」 ${raLbl(r.no)}(${r.title})`; }
let _raAlioDown=0;                                                  // 알리오에 연결되지 않았던 때 — 10분 동안은 다시 기다리지 않는다
async function raAgAlioStep(mode, q, ctx, step, fin, why){
  const s=step('다른 기관 사례 조사(알리오)');
  if(why){ fin(s,why,'skip'); return {}; }
  if(_raAlioDown&&Date.now()-_raAlioDown<600000){ fin(s,'방금 알리오에 연결되지 않아 이번에는 건너뜁니다(10분 뒤 다시 시도). 결과 화면의 “다른 기관(알리오)”에서 직접 찾을 수 있습니다.','skip'); return {}; }
  const R=String(q||'').trim()?await raAlioCollect(q, ctx):{hits:[],refs:{},opened:[],note:'',orgs:0,failed:[]};
  if(R.note&&!R.hits.length){ if(/연결|차단|점검|시간/.test(R.note)) _raAlioDown=Date.now(); fin(s,`알리오를 조회하지 못해 건너뜁니다: ${_e(R.note)}`,'skip'); return {}; }
  if(!String(q||'').trim()){ fin(s,'내규명이 정해지지 않아 다른 기관 검색을 건너뜁니다. 결과 화면의 “참고 자료” 단계에서 찾을 수 있습니다.','skip'); return {}; }
  if(!R.hits.length){ fin(s,`유관 기관 ${R.orgs}곳에서 “${_e(q)}” 규정을 찾지 못했습니다.`+(R.failed.length?` (${R.failed.length}곳 조회 못 함)`:''),'skip'); return {}; }
  const n=Object.keys(R.refs).length;
  fin(s,`유관 기관 ${R.orgs}곳에서 ${R.hits.length}건: `+R.hits.slice(0,4).map(h=>`${_e(h.org)} 「${_e(alioBase(h.title))}」`).join(', ')+(R.hits.length>4?' 외':'')+
    (n?`<br>참고 조문 ${n}개: `+Object.values(R.refs).map(r=>_e(raAlioRefLine(r))).join(', '):'<br>관련 조문을 고르지 못했습니다. 결과 화면의 “다른 기관(알리오)”에서 직접 고르세요.'), n?'ok':'warn');
  raAlioSet(mode, q, R);
  return R.refs;
}
async function raAgCompare(P, step, fin, stop){
  const q=P.keyword;
  let s=step(`유관 기관에서 “${q}” 규정 찾기(알리오)`);
  const R=await raAlioCollect(q, RA.agent.req, {maxRules:3, maxArts:3});
  if(R.note&&!R.hits.length) stop(s,`알리오를 조회하지 못했습니다: ${R.note}`);
  if(!R.hits.length){
    fin(s,`유관 기관 ${R.orgs}곳에는 “${_e(q)}” 규정이 없습니다.`+(R.failed.length?` (${R.failed.length}곳은 조회하지 못했습니다)`:''),'warn');
    RA.agent.done={title:'유관 기관에서 찾지 못했습니다',sub:'제정 화면의 “다른 기관(알리오)”에서 범위를 “같은 유형”·“전체”로 넓혀 찾아보세요.',acts:[['다른 기관 검색 열기',"RA.enact.simSrc='alio';RA.enact.refTab='alio';RA.enact.step=1;raAl('enact').q='"+_a(q)+"';raTab('enact')",1]]};
    return;
  }
  const orgs=[...new Set(R.hits.map(h=>h.org))];
  fin(s,`유관 기관 ${R.orgs}곳 중 ${orgs.length}곳에 ${R.hits.length}건: `+R.hits.slice(0,6).map(h=>`${_e(h.org)} 「${_e(alioBase(h.title))}」(시행 ${_e(h.enf||'-')})`).join('<br>'));
  s=step('현행본 조문 비교');
  if(!R.opened.length) fin(s,'규정 파일을 읽지 못했습니다(첨부 없음·암호 문서 등). 알리오 원문에서 확인하세요.','warn');
  else fin(s,R.opened.map(({h,d})=>`<b>${_e(h.org)} 「${_e(alioBase(h.title))}」</b> ${d.count}개 조${RA_VR}`+(d.articles.filter(a=>a.score>0).slice(0,3).map(a=>`${raLbl(a.no)}(${_e(a.title)})`).join(', ')||'관련 조문 없음')).join('<br>'));
  const own=(await raCatalog()).filter(r=>r.title.replace(/\s+/g,'').includes(String(q).replace(/\s+/g,'')));
  s=step(`우리 ${RA_ORG.reg_word}와 견주기`);
  fin(s,own.length?`우리 기관에도 있습니다: ${own.slice(0,3).map(r=>'「'+_e(r.title)+'」').join(', ')} — 개정할 때 다른 기관 조문을 참고하세요.`:`우리 기관에는 “${_e(q)}” ${_e(RA_ORG.reg_word)}가 없습니다 — 제정을 검토할 수 있습니다.`, own.length?'ok':'warn');
  RA.agent.pendingAlio={q, R:{orgs:R.orgs, hits:R.hits, opened:R.opened}};
  RA.agent.pendingRefs=R.refs;
  const acts=[];
  if(own.length) acts.push([`「${own[0].title}」 개정에 참고하기`,`raAgUseRefs('amend','${_a(own[0].slug)}','${_a(own[0].title)}')`,1]);
  acts.push([own.length?'새 내규 제정에 참고하기':`“${q}” ${RA_ORG.reg_word} 제정 시작`,`raAgUseRefs('enact','','${_a(q)}')`,!own.length]);
  RA.agent.done={title:`다른 기관 ${orgs.length}곳의 “${q}” 규정을 찾았습니다`,sub:`참고 조문 ${Object.keys(R.refs).length}개를 골라 두었습니다. 제정·개정 화면으로 가져가 AI 초안에 참고합니다.`,acts};
}
// 에이전트가 고른 다른 기관 조문을 제정·개정 작업으로 가져간다
function raAgUseRefs(mode, slug, title){
  const refs=RA.agent.pendingRefs||{};
  const PA=RA.agent.pendingAlio; if(PA) raAlioSet(mode, PA.q, PA.R);
  if(mode==='amend'){ raAmendStart(slug, title, {}); RA.amend.alioRefs=Object.assign({},refs); RA.amend.alioOpen=true; RA.amend.step=1; _raSave(); raRerender('amend'); return; }
  const want=/(규정|규칙|지침|요령|기준)$/.test(title)?title:`${title} 운영지침`;
  if(RA.enact.title&&RA.enact.title!==want&&(RA.enact.draft||RA.enact.purpose)){
    if(!confirm(`진행 중인 제정 작업(「${RA.enact.title}」)을 지우고 「${want}」 제정을 새로 시작할까요?`)) return;
    raGenBump('enact'); RA.enact=_raBlank().enact; }
  const E=RA.enact; if(!E.title&&title) E.title=want;
  E.category=raCatOf(E.title)||E.category; E.simSrc='alio'; E.refTab='alio'; E.step=1; E.refs=Object.assign(E.refs||{},refs); _raSave(); raTab('enact');
}


// ── 유관 기관 규정 체계 비교(알리오) — 다른 기관은 두고 있는데 우리에게 없는 규정 찾기 ─────────────
// 규정명에서 날짜 괄호·기관명·종류 끝말(규정·규칙·지침…)을 떼어 “주제어”로 견준다(예: “여비 지급규정” → “여비지급”).
function raBenchKey(t, orgNames){
  let k=alioBase(t).replace(/\s+/g,'');
  (orgNames||[]).forEach(n=>{ if(n&&k.startsWith(n)) k=k.slice(n.length); });
  for(let i=0;i<2;i++) k=k.replace(/(시행세칙|운영세칙|세칙|운영규정|운영규칙|운영지침|관리규정|관리규칙|관리지침|업무처리규정|처리규정|규정|규칙|지침|요령|기준|예규|매뉴얼|편람|내규)$/,'');
  return k.replace(/(에관한|에대한|등에관한|및)$/,'').replace(/^(임직원|직원)/,'');
}
// 같은 주제인지: 같거나, 짧은 쪽이 3자 이상이고 긴 쪽의 70% 이상을 덮을 때만(“인사” ⊂ “인사평가”는 다른 규정)
function raBenchSame(a, b){ if(!a||!b) return false; if(a===b) return true; const [s,l]=a.length<b.length?[a,b]:[b,a]; return s.length>=3&&l.includes(s)&&s.length/l.length>=0.7; }
function raBenchHas(keys, k){ return keys.some(x=>raBenchSame(x,k)); }
async function raBenchRun(){
  if(_raBusy.bench) return; _raBusy.bench=true;
  const box=()=>document.getElementById('raBench');
  try{
    let D; try{ D=await raAlioOrgs(); }catch(e){ RA.health.benchErr={msg:e.message, at:Date.now()}; _raSave(); if(box()) box().innerHTML=raBenchView(); return; }
    const ids=D.peers.slice(); if(!ids.length){ if(box()) box().innerHTML=raErr('유관 기관이 없습니다. org_config.json 의 alio.peer_depts 를 설정하세요.'); return; }
    const hits=[], miss=[]; const B=D.batch||12;
    const call=async part=>{ const d=await raPost('/api/regagent/alio/search',{q:'', all:true, orgs:part});
      if(!d.success) throw new Error(d.error||'알리오 조회 실패'); hits.push(...d.hits.filter(h=>!h.superseded)); return [...d.failed,...d.timedOut]; };
    for(let i=0;i<ids.length;i+=B){
      if(box()) box().innerHTML=raSpin(`유관 기관 ${ids.length}곳의 규정 목록을 알리오에서 받는 중... ${Math.min(i+B,ids.length)}/${ids.length}`);
      try{ miss.push(...await call(ids.slice(i,i+B))); }catch(e){ if(box()) box().innerHTML=raErr(e.message); return; }
    }
    for(const m of miss.splice(0)){ try{ miss.push(...await call([m.orgId])); }catch(e){ miss.push(m); } }   // 한 번 더(한 곳씩)
    const names=D.orgs.map(o=>o.name.replace(/\s+/g,'')).concat([RA_ORG.org_name,RA_ORG.org_short].map(x=>String(x||'').replace(/\s+/g,'')));
    const byKey={};
    hits.forEach(h=>{ const k=raBenchKey(h.title,names); if(k.length<2) return; const g=byKey[k]=byKey[k]||{k,orgs:{},titles:[]}; if(!g.orgs[h.orgId]){ g.orgs[h.orgId]=h.org; g.titles.push(h); } });
    const own=(await raCatalog()).map(r=>({k:raBenchKey(r.title,names), r}));
    const ownKeys=own.map(x=>x.k).filter(Boolean);
    const rows=Object.values(byKey).map(g=>({k:g.k, n:Object.keys(g.orgs).length, orgs:Object.values(g.orgs), ex:g.titles.slice(0,4).map(h=>({org:h.org,title:alioBase(h.title),orgId:h.orgId,idx:h.idx,category:h.category,table:h.table,idxName:h.idxName,mod:h.mod})),
      mine:(own.find(x=>raBenchSame(x.k,g.k))||{}).r||null}));
    rows.sort((a,b)=>b.n-a.n||a.k.localeCompare(b.k));
    const okN=ids.length-miss.length;
    if(!hits.length||okN<Math.ceil(ids.length/2)){                // 대부분 조회 실패 — 이전 결과를 지우지 않는다
      if(box()) box().innerHTML=raErr(`유관 기관 ${ids.length}곳 중 ${okN}곳만 조회되어 비교하지 않았습니다. 잠시 뒤 다시 시도하세요.`)+(RA.health.bench?raBenchView():'');
      return;
    }
    RA.health.benchErr=null; RA.health.bench={at:raToday(0), peers:ids.length, ok:okN, failed:miss.map(m=>m.org), total:hits.length, rows:rows.slice(0,300)};
    _raSave(); if(box()) box().innerHTML=raBenchView();
  } finally{ _raBusy.bench=false; }
}
function raBenchView(){
  const B=RA.health.bench;
  const btn=`<button class="svc-btn" onclick="raBenchRun()">${raIc('search')}${B?'다시 비교':'유관 기관과 비교'}</button>`;
  const err=RA.health.benchErr&&!B?`<div class="ra-chip warn" style="margin-top:6px" title="${_e(RA.health.benchErr.msg||'')}">${raIc('alert')}알리오에 연결하지 못해 비교하지 못했습니다(망 차단 또는 사이트 점검). 관리자가 alio.go.kr을 허용한 뒤 다시 시도하세요.</div>`:'';
  if(!B) return `<div class="ra-row">${btn}${raTip('알리오에서 유관 기관의 규정 목록을 받아 견줍니다(1~2분).')}</div>`+err;
  const min=Math.max(2,Math.ceil(B.ok*0.3));
  const gap=B.rows.filter(r=>!r.mine&&r.n>=min).slice(0,15), common=B.rows.filter(r=>r.mine&&r.n>=min);
  const tone=gap.length?'warn':'ok';
  const card=r=>`<li><div class="ra-al-h"><b>${_e(r.ex[0].title)}</b><span class="ra-chip ${r.mine?'':'warn'}">${r.n}곳</span>${r.mine?` <span class="ra-sub">우리: 「${_e(r.mine.title)}」</span>`:''}</div>`+
    `<div class="ra-sub">${r.ex.map(e=>`${_e(e.org)} 「${_e(e.title)}」`).join(''+RA_VR+'')}${r.n>r.ex.length?` 외 ${r.n-r.ex.length}곳`:''}</div>`+
    `<div class="ra-row" style="margin:6px 0 0">${r.mine?`<button class="svc-btn sm" onclick="raBenchUse('amend','${_a(r.k)}')">${raIc('amend')}다른 기관 조문 보며 개정</button>`:`<button class="svc-btn sm yes" onclick="raBenchUse('enact','${_a(r.k)}')">${raIc('enact')}제정 검토 시작</button>`}</div></li>`;
  return `<div class="ra-row">${btn}<span class="ra-meta">${_e(B.at)} 기준${RA_VR}유관 기관 ${B.ok}/${B.peers}곳${RA_VR}규정 ${B.total}건${B.failed.length?`${RA_VR}조회 못 한 기관: ${B.failed.map(_e).join(', ')}`:''}</span></div>`+
    raStats([{v:gap.length,l:`유관 기관 ${min}곳 이상이 두었지만 우리에게 없는 규정`,ic:'alert',tone},{v:common.length,l:'유관 기관과 공통인 규정',ic:'check',tone:'ok'}])+
    (gap.length?`<div class="ra-ih">우리에게 없는 규정 ${raTip('여러 유관 기관이 공통으로 둔 규정입니다. 업무 성격이 맞으면 제정을 검토하세요. 이름이 달라 같은 규정을 놓쳤을 수 있으니 확인하세요.')}</div><ul class="ra-al-l">${gap.map(card).join('')}</ul>`:`<div class="ra-ok">${raIc('check')}유관 기관 다수가 둔 규정은 우리 기관에도 있습니다.</div>`)+
    (common.length?`<details class="ra-det"><summary>공통 규정 ${common.length}개 — 개정할 때 다른 기관 조문을 견줄 수 있습니다</summary><ul class="ra-al-l">${common.slice(0,30).map(card).join('')}</ul></details>`:'');
}
// 비교 결과 → 제정(없는 규정)·개정(공통 규정): 알리오 검색 결과를 미리 채워 다른 기관 조문을 바로 열어 보게 한다
function raBenchUse(mode, k){
  const B=RA.health.bench, r=B&&B.rows.find(x=>x.k===k); if(!r) return;
  const hits=r.ex.map(e=>({org:e.org, orgId:e.orgId, title:e.title, idx:e.idx, category:e.category, table:e.table, idxName:e.idxName, mod:e.mod, enf:'', categoryName:'', superseded:false}));
  const setAl=m=>Object.assign(raAl(m),{q:k, res:{q:k, cat:'', total:B.peers, searched:B.ok, hits, failed:[], timedOut:[]}, open:{}, busy:false});
  if(mode==='enact'){ const E=RA.enact; if(E.draft&&!confirm('진행 중인 제정 작업은 그대로 두고, 이 규정을 “참고 자료” 단계의 다른 기관 검색 결과로 엽니다. 계속할까요?')) return;
    setAl('enact');
    if(!E.draft){ const orgs=(_raAlioOrgs&&_raAlioOrgs.orgs||[]).map(o=>o.name);
      let t=alioBase(r.ex[0].title).trim(); orgs.concat([r.ex[0].org]).forEach(n=>{ if(n&&t.startsWith(n)) t=t.slice(n.length).trim(); });
      E.title=t||r.ex[0].title; E.category=raCatOf(E.title)||E.category; E.purpose=E.purpose||`유관 기관 ${r.n}곳이 운영하는 ${k} 관련 사항을 정하기 위함`; }
    E.simSrc='alio'; E.refTab='alio'; E.step=1; _raSave(); raTab('enact'); return; }
  setAl('amend'); raAmendStart(r.mine.slug, r.mine.title, {}); RA.amend.alioOpen=true; RA.amend.step=1; _raSave(); raRerender('amend');
}

function raReset(mode){
  if(!confirm(mode==='enact'?'제정 작업 내용을 지우고 새로 시작할까요?':'개정 작업 내용을 지우고 새로 시작할까요?')) return;
  raGenBump(mode); RA[mode]=_raBlank()[mode]; if(mode==='amend') _raArts=null; _raSave(); raRender();
}
