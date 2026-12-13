// 이전 판과 비교(신구 대비) 조문 나누기·짝짓기 — 브라우저 없이 node:test 로 확인 (node --test tests/js)
// index.html 의 _regSplitArticles/_regCompareArticles 만 잘라내 vm 에서 실행한다.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const html = fs.readFileSync(new URL('../../index.html', import.meta.url), 'utf8');
const start = html.indexOf('function _regSplitArticles');
const end = html.indexOf('async function openRegCompare');
assert.ok(start >= 0 && end > start);
const ctx = vm.createContext({ console });
vm.runInContext(
  html.slice(start, end) + '\n;globalThis.__split=_regSplitArticles; globalThis.__cmp=_regCompareArticles;',
  ctx,
);
const split = ctx.__split;
const cmp = ctx.__cmp;
// vm 에서 만든 배열은 호스트 배열과 프로토타입이 달라 deepEqual 이 실패하므로, 비교 전에 호스트 배열로 옮긴다.
const plain = arr => Array.from(arr);
const read = rel => fs.readFileSync(new URL(`../../${rel}`, import.meta.url), 'utf8');

test('부칙 안 개정 지시문은 조문으로 나누지 않는다', () => {
  const t = [
    '부 칙 <2023. 07. 04.>',
    '제1조(시행일) 이 세칙은 2023년 7월 6일부터 시행한다.',
    '제2조(다른 내규의 개정) ①「내부성과평가규칙」 일부를 다음과 같이 개정한다.',
    '제1조 중 "공기업·준정부기관의 경영에 관한 지침 제24조에 따라"를 "공공기관 혁신에 관한 지침 제3조제2항에 따른"으로 한다.',
    '제10조제6항 중 "10% 이내로"를 "10% 수준으로"로 한다.',
    '제31조제2항을 다음과 같이 한다.',
    '제36조 다음에 제36조의2를 다음과 같이 신설한다.',
    '제36조의2(징계처분 취소 등의 성과평가) 직위해제 또는 징계 처분으로 인해 …',
    '제19조를 다음과 같이 신설한다.',
    '제5조제2항제1호를 "농진원의 원장"으로 한다.',
  ].join('\n');
  const keys = plain(split(t).map(x => x.key));
  // 지시문으로 만든 가짜 조문(제1조·제36조)이 없어야 한다 — 진짜 제1조(시행일)만 한 번
  assert.deepEqual(keys, [
    '부칙<2023.07.04.>#1',
    '부칙<2023.07.04.>#1 제1조',
    '부칙<2023.07.04.>#1 제2조',
    '부칙<2023.07.04.>#1 제36조의2',
  ]);
  // 지시문 줄은 앞 조문(제2조) 본문에 붙는다
  const art2 = split(t).find(x => x.key.endsWith(' 제2조'));
  assert.match(art2.text, /제1조 중 "공기업/);
  assert.match(art2.text, /제36조 다음에 제36조의2를/);
});

test('진짜 조문 머리는 그대로 나눈다 — 제목·(생략)·삭제 표시·줄 끝', () => {
  const t = [
    '제1조(목적) 이 규칙은 …',
    '제2조 (생략)',
    '제59조 <삭제 2023.10.27.>',
    '제7조의2(초임호봉 획정) …',
    '제8조',
    '이 조는 줄 끝 머리 뒤에 오는 본문이다.',
  ].join('\n');
  const keys = plain(split(t).map(x => x.key));
  assert.deepEqual(keys, ['제1조', '제2조', '제59조', '제7조의2', '제8조']);
  const art8 = split(t).find(x => x.key === '제8조');
  assert.match(art8.text, /이 조는 줄 끝 머리/);
});

test('‘제N조 삭제 <…>’·‘제N조 [제목]’·‘제N조 생략’도 조문 머리로 나눈다', () => {
  const t = [
    '제31조(보고) 보고 본문.',
    '제32조 삭제 <2023.08.29.>',
    '제33조 삭제',
    '제1조 [계약의 목적] 목적 본문.',
    '제2조 생략',
    '제3조 삭제한 조문을 다시 쓴다.',
  ].join('\n');
  const arts = split(t);
  assert.deepEqual(plain(arts.map(x => x.key)), ['제31조', '제32조', '제33조', '제1조', '제2조']);
  assert.equal(arts[3].label, '제1조[계약의 목적]');
  // 삭제된 조문이 앞 조문 본문에 붙지 않는다 — 앞 조문이 바뀐 것으로 잘못 나오지 않게
  assert.equal(arts[0].text, '제31조(보고) 보고 본문.');
  const rows = cmp('제31조(보고) 보고 본문.\n제32조(감사) 감사 본문.', '제31조(보고) 보고 본문.\n제32조 삭제 <2023.08.29.>');
  assert.equal(rows.length, 1);
  assert.equal(rows[0].st, 'chg');
  assert.match(rows[0].label, /제32조/);
});

test('같은 키가 두 번 나와도 발생 순서대로 짝짓는다 — 같은 본문이면 0행', () => {
  // 부칙 머리보다 앞에 나온 시행일: 본문 제1조(목적)와 키가 겹친다(에너지_관리_규칙)
  const oldT = '제1조(목적) 목적 본문.\n제1조(시행일) ① 이 규칙은 2023년 1월 1일부터 시행한다.';
  const newT = '제1조(목적) 목적 본문.\n제1조(시행일) ① 이 규칙은 2023년 1월 1일부터 시행한다.';
  assert.equal(cmp(oldT, newT).length, 0);
});

test('같은 키가 두 번 나올 때 바뀐 쪽만 바뀜 행으로 나온다', () => {
  const oldT = '제1조(목적) 목적 본문.\n제1조(시행일) ① 이 규칙은 2023년 1월 1일부터 시행한다.';
  const newT = '제1조(목적) 목적 본문.\n제1조(시행일) ① 이 규칙은 2026년 8월 28일부터 시행한다.';
  const rows = cmp(oldT, newT);
  assert.equal(rows.length, 1);
  assert.equal(rows[0].st, 'chg');
  assert.match(rows[0].label, /제1조\(시행일\)/);
  assert.match(rows[0].old, /2023년 1월 1일/);
  assert.match(rows[0].new, /2026년 8월 28일/);
  // 목적 본문이 시행일과 엉뚱하게 견줘지지 않는다
  assert.doesNotMatch(rows[0].old, /목적 본문/);
});

test('실제 데이터: 보수규정은 2행(제42조 바뀜·부칙 신설)이 그대로 나온다', () => {
  const rows = cmp(
    read('regulations/보수규정/prev/2025년도_12월_15일_개정-20261101.txt'),
    read('regulations/보수규정/text.txt'),
  );
  assert.equal(rows.length, 2);
  assert.deepEqual(plain(rows.map(r => `${r.st}:${r.label}`)), [
    'chg:제42조(중식보조비)',
    'add:부칙 <2026. 10. 23.>',
  ]);
});

test('실제 데이터: 보수규정_시행세칙에서 지시문 오탐 행이 사라진다', () => {
  const rows = cmp(
    read('regulations/보수규정_시행세칙/prev/2025년도_12월_18일_개정-20261101.txt'),
    read('regulations/보수규정_시행세칙/text.txt'),
  );
  assert.equal(rows.length, 12);
  const falseRow = rows.find(r => r.label.includes('제1조(시행일)') && (r.old || '').startsWith('제1조 중'));
  assert.equal(falseRow, undefined);
});

test('실제 데이터: 에너지_관리_규칙에서 목적 본문이 시행일과 견줘지지 않는다', () => {
  const rows = cmp(
    read('regulations/에너지_관리_규칙/prev/2022년도_12월_제정-20260908.txt'),
    read('regulations/에너지_관리_규칙/text.txt'),
  );
  const wrongPair = rows.find(r => (r.old || '').startsWith('제1조(목적)') && (r.new || '').startsWith('제1조(시행일)'));
  assert.equal(wrongPair, undefined);
  // 부칙 머리 앞에 나온 2023년 시행일은 신설 행으로 나온다
  const add = rows.find(r => r.st === 'add' && r.label === '제1조(시행일)' && (r.new || '').includes('2023년 1월 1일'));
  assert.ok(add);
});

test('실제 데이터: 내용이 같은 판끼리는 0행이다(보직관리기준)', () => {
  const rows = cmp(
    read('regulations/보직관리기준/prev/2026년도_7월_13일_개정-20260820.txt'),
    read('regulations/보직관리기준/text.txt'),
  );
  assert.equal(rows.length, 0);
});

test('ALIO 여비규정: 별표의 조문 인용은 부칙 신설에 따라 삭제·신설되지 않는다', () => {
  // 한국농어촌공사 239323 → 240312의 구조; 부칙 내 별표 개정 지시문은 그대로 유지.
  const body = '제13조의2(당일출장여비의 특례)\n실제 조문이다.\n부 칙\n[별표 5] 지급기준 중 금액 A를 B로 한다.';
  const table = '[별표 5_\n당일출장여비 지급기준]\n제13조의2\n에\n따른\n파견근무\n400,000원';
  const oldT = body + '\n' + table;
  const newT = body + '\n부 칙\n이 규정은 2026년 8월 20일부터 시행한다.\n' + table;
  assert.equal(split(oldT, true).filter(x => x.key.endsWith('제13조의2')).length, 1);
  assert.match(split(oldT, true).find(x => x.label === '별표 5').text, /제13조의2/);
  assert.match(split(oldT, true).find(x => x.label === '부칙').text, /금액 A를 B/);
  const rows = cmp(oldT, newT, true);
  assert.deepEqual(plain(rows.map(r => r.st + ':' + r.label)), ['add:부칙']);
  const changed = cmp(oldT, newT.replace('400,000', '410,000'), true);
  assert.deepEqual(plain(changed.map(r => r.st + ':' + r.label)), ['add:부칙', 'chg:별표 5']);
});

test('ALIO 조문 없는 판 또는 판독 경고는 동일·전부 신설로 표시하지 않는다', () => {
  const old = {text: '제1조(목적) 실제 조문 본문을 확인했다.'};
  assert.match(ctx._alioCompareWarning({old, new: {text: '[별표 3]\n읽힌 일부 표'}}), /원문을 대조/);
  assert.equal(ctx._alioCompareWarning({old, new: old, warning: '원문 확인'}), '원문 확인');
  assert.equal(ctx._alioCompareWarning({old, new: old}), '');
});
