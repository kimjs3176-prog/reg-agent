// 내규 전문의 표 — 본문·별표·별지에서 칸이 나뉘어 온 줄은 표로 그린다(글자 '칸 | 칸'이 그대로 보이지 않게)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const html=fs.readFileSync(new URL('../../index.html',import.meta.url),'utf8');
const a=html.indexOf('function formatRuleText(raw){'), b=html.indexOf('\n}\n',a)+3;
assert.ok(a>0 && b>a);
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const ctx=vm.createContext({escHtml:esc,argAttr:esc,_dedupeLines:s=>s,_splitBullets:s=>s,applyTermTooltip:s=>s,applyXref:s=>s,
  _intLawAbbrevMap:{},_intAbbrevMap:{},_intDocName:'',_attLabel:(k,n)=>k+' '+n,_apxName:()=>'',
  _apxHead:s=>{ const m=/^\[(별[표지])\s*(\d+)\]/.exec(s); return m?{kind:m[1],no:m[2],rest:s.slice(m[0].length),basis:''}:null; }});
vm.runInContext('var _apxSeq=0;\n'+html.slice(a,b)+'\nthis.f=formatRuleText;',ctx);
const tables=h=>(h.match(/<table/g)||[]).length;

test('별표의 표는 칸을 나눈 표로, 짧으면 펼쳐서',()=>{
  const h=ctx.f('[별표 1]\n기록관의 시설 기준\n구 분 |  | 종이 | 전자\n면적 | 고정식 | 99m | 실소요공간\n면적 | 이동식 | 40% | \n※ 비고 글');
  assert.equal(tables(h),1);
  assert.ok(!/ \| /.test(h));
  assert.match(h,/rf-apx-fallback" open/);
  assert.match(h,/<th[^>]*colspan="2"[^>]*>구 분/);
  assert.match(h,/rowspan="2"[^>]*>면적/);
});

test('긴 별표와 별지 서식은 접어 둔다',()=>{
  const long='[별표 1]\n'+'구분 | 금액\n'+Array.from({length:80},(_,i)=>`가${i} | ${i}`).join('\n');
  assert.ok(!/fallback" open/.test(ctx.f(long)));
  const form=ctx.f('[별지 1]\n성명 | 홍길동\n소속 | 총무부');
  assert.equal(tables(form),1);
  assert.ok(!/fallback" open/.test(form));
});

test('"붙임 2025년도 …"는 붙임 번호가 아니다 — 뒤의 표를 접지 않는다',()=>{
  const h=ctx.f('붙임 2025년도 평가 결과 요약\n구분 | 우수 | 보통\n평가 | 60 | 36\n상임이사 지급률\n구분 | S등급 | A등급\n평가 | 60 | 48');
  assert.equal(tables(h),2);
  assert.ok(!/rf-appendix/.test(h));
  assert.match(ctx.f('붙임 1 평가표\n구분 | 점수\n가 | 3'),/rf-form-h">붙임 1 평가표<[\s\S]*<table/);     // 번호 붙은 붙임은 제목으로
});

test('한 줄짜리 표도 표로, 막대 하나가 든 문장은 글로',()=>{
  assert.equal(tables(ctx.f('접수번호 | 접수일 | 처리일')),1);
  assert.equal(tables(ctx.f('가 | 나 가운데 하나를 고른다.')),0);
});

test('두 줄 머리글은 아래위 같은 칸을 한 칸으로',()=>{
  const h=ctx.f('구분 | 평가기준 |  | 비고\n구분 | 우수 | 양호 | 비고\n성적 | 90 | 80 | 점');
  assert.equal((h.match(/>구분</g)||[]).length,1);
  assert.equal((h.match(/>비고</g)||[]).length,1);
  assert.match(h,/rowspan="2">구분</);
  assert.match(h,/colspan="2">평가기준<\/th><th[^>]*rowspan="2">비고<\/th><\/tr><tr><th[^>]*>우수<\/th><th[^>]*>양호<\/th><\/tr>/);
  const form=ctx.f('구분 | 성명 | 한글\n구분 | 성명 | 한자\n구분 | 주소 | 서울');       // 첫 칸이 셋째 줄까지 이어지면 머리글이 아니다
  assert.ok(!/<th[^>]*rowspan="2">성명/.test(form));
});
