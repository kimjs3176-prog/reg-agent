import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const html=readFileSync(new URL('../../index.html',import.meta.url),'utf8');
const start=html.indexOf('function _revHistRows(');
const end=html.indexOf('function _compactRevHist(',start);
assert.ok(start>=0 && end>start);
const parse=new Function(html.slice(start,end)+'\nreturn _revHistRows;')();
test('mixed housing regulation history preserves all dates and labels',()=>{
  const rows=parse('1991. 7.19 규정제413호 개 정 1992. 2. 28. 규정 제149호 1993. 4. 1. 규정 제158호 전문개정 1996. 6. 28. 규정 제194호');
  assert.deepEqual(rows.map(r=>r.date),['1991.7.19.','1992.2.28.','1993.4.1.','1996.6.28.']);
  assert.deepEqual(rows.map(r=>r.kind),['미표기','개정','미표기','전문개정']);
  assert.equal(rows[0].no,'규정제413호');
});
test('table separators and leap dates',()=>{
  assert.equal(parse('제 정 | 2020. 1. 1. | 규정 | 제1호 개 정 2024. 2. 29. 규정 제2호').length,2);
});
test('invalid dates and substantive prose are not compacted',()=>{
  for(const t of ['2024. 2. 30. 규정 제2호','2024. 1. 1.부터 시행한다','제1조 2024. 1. 1. 규정 제1호','2024. 1. 1. 규정 제1호 적용 대상은 직원이다']) assert.equal(parse(t),null);
});
test('비고에 든 시행일은 여러 이력으로 보지 않는다(요약에서 빠지지 않게)',()=>{
  const multi=new Function(html.slice(start,end)+'\nreturn _revHistMulti;')();
  assert.equal(multi('개정 2011. 1. 1. 규정 제2호(시행 2011. 2. 1.)'),false);
  assert.equal(multi('개정 2011. 1. 1. 규정 제2호'),false);
  assert.equal(multi('개정 1992. 2. 28. 규정 제149호 1993. 4. 1. 규정 제158호'),true);
});
test('번호 없이 제정·개정 날짜만 나열된 표도 이력으로 묶는다',()=>{
  const rows=parse('제정 2009. 8.24. 개정 2017.10.24. 개정 2022. 7.20. 개정 2010.12.28.');
  assert.equal(rows.length,4);
  assert.ok(rows.every(r=>r.kind!=='미표기'));
  assert.match(html,/filter\(r=>r\.no\)\.length>=2 \|\| parsed\.every\(r=>r\.kind!=='미표기'\)/);
});
