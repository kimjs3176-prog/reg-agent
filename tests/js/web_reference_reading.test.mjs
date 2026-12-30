import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const html=fs.readFileSync(new URL('../../index.html',import.meta.url),'utf8');
const take=(from,to)=>{
  const a=html.indexOf(from),b=html.indexOf(to,a);
  assert.ok(a>=0 && b>a,from);
  return html.slice(a,b);
};
const base={type:'article',조문번호:'16',조문제목:'기본 조문',조문내용:'기본 본문'};
const branch={...base,조문가지번호:'2',조문제목:'가지 조문',조문내용:'가지 본문'};

function makeUi(){
  const nodes=new Map(), pending=new Map(), scrolled=[], jobs=[], highlighted=[];
  let active=null;
  const init=id=>{
    if(!nodes.has(id)){
      const classes=new Set(), attrs=new Map();
      const el={id, dataset:{}, value:'', style:{}, textContent:'', innerHTML:'',
        classList:{add:x=>classes.add(x),remove:x=>classes.delete(x),contains:x=>classes.has(x)},
        insertAdjacentHTML(_,s){this.innerHTML=s+this.innerHTML;},
        contains(x){return Boolean(x && this.innerHTML.includes(`id="${x.id}"`));},
        focus(){active=el;},
        setAttribute:(k,v)=>attrs.set(k,v),getAttribute:k=>attrs.get(k),
        scrollIntoView(){scrolled.push(id);},querySelectorAll:()=>[],
      };
      nodes.set(id,el);
    }
    return nodes.get(id);
  };
  const doc={getElementById:init,body:init('body'),querySelectorAll:()=>[],
             get activeElement(){return active;}};
  const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;');
  const ctx=vm.createContext({
    document:doc,CSS:{escape:esc},escHtml:esc,escAttr:esc,argAttr:esc,
    formatRuleText:esc,artBodyHtml:a=>esc(a.조문내용),_lawGoUrl:s=>'/'+s,_scrollBehavior:()=> 'auto',
    _scrollInBox:el=>scrolled.push(el.id),_wsFlash(){},highlightHangInEl:(el,h)=>highlighted.push([el.id,h]),
    setTimeout:f=>jobs.push(f),_acArtLabel:a=>String(a),
    fetch:url=>new Promise((resolve,reject)=>pending.set(decodeURIComponent(url.split('name=')[1]),{resolve,reject})),
    _LAW_SUFFIX:'법률|법',
  });
  vm.runInContext('let _refTabs=[], _refActive=-1, refArts=[], fpArts=[];'+
    take('function artNoLabel(', '// 평문 조문 텍스트')+
    take('function _lawDocNotice(d)', '// 조문 검색 응답(mode)별')+
    take('function _setDocArticleOpen(', 'function fpFilterArts(')+
    take('// ── 오른쪽 패널에 문서(내규/법령) 열기', '// 항 번호(1,2,3')+
    take('function wsJumpArt(', '// ── 내규 조문 목차')+
    take('function _artFullNo(', '// DOM 창 요소')+
    take('function fpRightFilterFn(', '// 초기화')+
    ';globalThis.activeTab=()=>_refTabs[_refActive];globalThis.setLeft=(a)=>{fpArts=a;};',
    ctx,
  );
  const send=(name, payload)=>pending.get(name).resolve({ok:true,json:async()=>payload});
  const drain=()=>{while(jobs.length) jobs.shift()();};
  return {ctx,init,send,pending,scrolled,highlighted,drain,doc};
}

test('닫힌 탭의 늦은 내규 응답이 새 법령 탭에 들어가지 않는다',async()=>{
  const h=makeUi();
  const a=h.ctx.openDocRight('가상 A 규정','internal');
  h.ctx.closeRefTab(0);
  const b=h.ctx.openRefLaw('가상 B법');
  h.send('가상 B법',{articles:[base]}); await b;
  h.send('가상 A 규정',{text:'A 규정 본문'}); await a;
  assert.equal(h.ctx.activeTab().name,'가상 B법');
  assert.equal(h.ctx.activeTab().text,undefined);
  assert.match(h.init('fpRightBody').innerHTML,/기본 조문/);
  assert.doesNotMatch(h.init('fpRightBody').innerHTML,/A 규정 본문/);
});

test('앞 탭을 닫아 인덱스가 바뀌어도 살아 있는 탭이 자기 응답만 받는다',async()=>{
  const h=makeUi();
  const a=h.ctx.openRefLaw('가상 A법');
  const b=h.ctx.openRefLaw('가상 B법');
  h.ctx.closeRefTab(0);
  h.send('가상 B법',{articles:[branch]}); await b;
  h.pending.get('가상 A법').reject(new Error('가상 외부 오류')); await a;
  assert.equal(h.init('fpRightTitle').textContent,'가상 B법');
  assert.match(h.init('fpRightBody').innerHTML,/가지 조문/);
  assert.doesNotMatch(h.init('fpRightBody').innerHTML,/불러오지 못했습니다/);
});

test('선택하지 않은 탭의 실패가 현재 탭 화면을 덮지 않는다',async()=>{
  const h=makeUi();
  const a=h.ctx.openRefLaw('가상 A법');
  const b=h.ctx.openDocRight('가상 B 규정','internal');
  h.pending.get('가상 A법').reject(new Error('가상 외부 오류')); await a;
  assert.match(h.init('fpRightBody').innerHTML,/B 규정.*불러오는 중/);
  h.send('가상 B 규정',{text:'B 규정 본문'}); await b;
  assert.match(h.init('fpRightBody').innerHTML,/B 규정 본문/);
  h.ctx.activateRefTab(0);
  assert.match(h.init('fpRightBody').innerHTML,/문서를 불러오지 못했습니다/);
});

test('가지번호를 작업공간·양쪽 전문에서 보존하고 다른 조에 잘못 이동하지 않는다',async()=>{
  const h=makeUi();
  const p=h.ctx.openRefLaw('가상법');
  h.send('가상법',{articles:[base,branch]}); await p;
  assert.match(h.init('fpRightBody').innerHTML,/data-artno="16"/);
  assert.match(h.init('fpRightBody').innerHTML,/data-artno="16의2"/);
  const pane=h.init('pane');
  const target1=h.init('row1'), target2=h.init('row2');
  target1.dataset.artno='16'; target2.dataset.artno='16의2';
  pane.querySelectorAll=()=>[target1,target2];
  h.init('fpRightBody').querySelectorAll=pane.querySelectorAll;
  target2.querySelector=()=>h.init('refbody1');
  const x=h.ctx._artFullNo({textContent:'제16조의2제3항',dataset:{artno:'16'}});
  assert.equal(x,'16의2');
  h.ctx.wsJumpArt(pane,x);
  h.ctx._scrollToRefArt(x,'3');
  h.ctx.setLeft([base,branch]);
  h.ctx.jumpToArt(x);
  assert.deepEqual(h.scrolled,['row2','row2','fpa1']);   // 왼쪽 전문도 그 조문(제16조의2)으로 굴린다
  assert.deepEqual(h.highlighted,[['refbody1','3']]);
  assert.equal(h.init('fpbody1').style.display,'block');
  assert.notEqual(h.init('fpbody0').style.display,'block');
});

test('조문 필터를 적용해도 누락 안내가 유지되고 정확한 가지 조문만 남는다',async()=>{
  const h=makeUi();
  const p=h.ctx.openRefLaw('가상법');
  h.send('가상법',{articles:[base,branch],complete:false,message:'미확인 조문 안내'}); await p;
  for(const q of ['제16조의2','없는 조문','']){
    h.init('fpRightFilter').value=q;
    h.ctx.fpRightFilterFn();
    const body=h.init('fpRightBody').innerHTML;
    assert.match(body,/미확인 조문 안내/);
    if(q==='제16조의2'){assert.match(body,/가지 조문/);assert.doesNotMatch(body,/기본 조문/);}
    if(q==='없는 조문') assert.match(body,/검색 결과가 없습니다/);
  }
});

test('탭 전환·닫기와 조문 펼치기가 버튼이며 다시 렌더해도 포커스와 펼침 상태를 유지한다', async()=>{
  const h=makeUi();
  const p=h.ctx.openRefLaw('가상법');
  h.send('가상법',{articles:[base,branch]}); await p;
  const tabs=h.init('refTabs').innerHTML;
  assert.match(tabs,/<button type="button" id="refSelect1".*aria-pressed="true"/);
  assert.match(tabs,/<button type="button" id="refClose1".*aria-label="가상법 닫기"/);
  assert.match(h.init('fpRightBody').innerHTML,/<button type="button".*id="refhead0" aria-controls="refbody0" aria-expanded="false"/);
  assert.match(html,/<button type="button" class="fp-art-head doc-art-toggle".*aria-expanded="false"/);
  h.init('refSelect1').focus();
  h.ctx.activateRefTab(0);
  assert.equal(h.doc.activeElement.id,'refSelect1');
  h.ctx.toggleRefArt(0);
  assert.equal(h.init('refhead0').getAttribute('aria-expanded'),'true');
  assert.equal(h.init('refbody0').style.display,'block');
  h.ctx.toggleRefArt(0);
  assert.equal(h.init('refhead0').getAttribute('aria-expanded'),'false');
});
