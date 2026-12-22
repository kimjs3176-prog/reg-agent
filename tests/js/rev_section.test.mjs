import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const html=fs.readFileSync(new URL('../../index.html',import.meta.url),'utf8');
const src=html.slice(html.indexOf('const _RECENT_REV_MONTHS'), html.indexOf('async function renderInternalDashboard()'));
const now=new Date(), ym=n=>{ const d=new Date(now.getFullYear(), now.getMonth()-n, 1); return [d.getFullYear(), d.getMonth()+1]; };
const rev=(n,k='개정',day='')=>{ const [y,m]=ym(n); return `${y}년도 ${m}월 ${day}${k}`; };
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;');
const ctx=vm.createContext({escHtml:esc, escAttr:esc, argAttr:esc, console});
vm.runInContext(src, ctx);
const items=[
  {title:'가규정', category:'규정', revision:rev(1,'개정','3일 ')}, {title:'나규정', category:'규정', revision:rev(1,'개정','20일 ')},
  {title:'<b>다규칙', category:'규칙', revision:rev(3,'제정')}, {title:'라세칙', category:'세칙', revision:rev(10)},
  {title:'마지침', category:'지침', revision:'2020년도 개정'}, {title:'바지침', category:'지침', revision:''},
];
const draw=m=>{ ctx.items=items; return vm.runInContext(`_revSecHtml(items, ${m})`, ctx); };

test('기본 6개월: 최근 것만, 같은 달은 늦은 날부터, 제정 표시·이름 이스케이프', ()=>{
  const h=draw(6);
  assert.match(h,/모아보기<span>3건/);
  assert.ok(h.indexOf('나규정')<h.indexOf('가규정') && h.indexOf('가규정')<h.indexOf('다규칙'));
  assert.ok(!h.includes('라세칙') && !h.includes('<b>다규칙'));
  assert.equal((h.match(/ 제정<\/span>/g)||[]).length,1);
  assert.match(h,/data-m="6" aria-pressed="true"/);
});
test('1년·전체: 넓은 기간, 월을 모르면 연도로만 묶고 개정일 없는 것은 알린다', ()=>{
  assert.match(draw(12),/모아보기<span>4건/);
  const h=draw(0);
  assert.match(h,/모아보기<span>5건/);
  assert.match(h,/2020년\(월 미상\)/);
  assert.match(h,/알 수 없는 내규 1건/);
});
test('더보기 단추와 섹션이 첫 화면에 있다', ()=>{
  assert.match(html,/id="haRecentMore" onclick="_revSecOpen\(\)"/);
  assert.match(html,/id="revSection"[^>]*hidden/);
});
