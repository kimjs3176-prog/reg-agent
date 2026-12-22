// MCP get_annex 가 준 Markdown 표를 고쳐 보낸 별표 → 현행과 같은 꼴
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const rd=p=>fs.readFileSync(new URL('../../'+p,import.meta.url),'utf8');
const c={console,setTimeout,clearTimeout,localStorage:{getItem:()=>null,setItem(){}},sessionStorage:{getItem:()=>null,setItem(){}},document:{getElementById:()=>null,querySelector:()=>null,querySelectorAll:()=>[]},window:{}};
vm.createContext(c);
const e=rd('mcp_server/engine_core.js'), i=e.indexOf('  function mdBody'), fn=e.slice(i,e.indexOf('\n  }\n',i)+4);
vm.runInContext(rd('assets/reg_agent.js')+'\n'+fn+'\n;globalThis.__m=mdBody;',c);
const C=(n,cs=1,rs=1)=>({n,cs,rs});
const table=[[C(1,1,2),C(1,2),C(1,1,2)],[C(1),C(1)],[C(1),C(1),C(2),C(1,1,2)],[C(1),C(1),C(1)]];
const MD=`국내여비지급표
| 구분 | 운임 |  | 식비 |
|---|---|---|---|
| 구분 | 철도 | 항공 | 식비 |
| 임원 | 실비 | 실비<br>(특실) | 25,000 |
| 직원 | 실비 | 정액 | 25,000 |

비고‧1. 할인은 뺀다.`;
const ROW={id:'별표 1',body:'국내여비지급표\n구분 | 운임 | 식비\n철도 | 항공\n임원 | 실비 | 실비 (특실) | 25,000\n직원 | 실비 | 정액\n비고·1. 할인은 뺀다.',layout:[{lines:1},{row:1,table},{lines:1}]};
const CELL={id:'별표 1',body:'국내여비지급표\n구분\n운임\n식비\n철도\n항공\n임원\n실비\n실비\n(특실)\n25,000\n직원\n실비\n정액\n비고·1. 할인은 뺀다.',layout:[{lines:1},{table},{lines:1}]};
test('고치지 않은 표는 현행 글 그대로',()=>{ assert.equal(c.__m(MD,ROW),ROW.body); assert.equal(c.__m(MD,CELL),CELL.body); assert.equal(c.__m('임원 | 실비',ROW),'임원 | 실비'); });
test('고친 칸만 바뀐다(합친 칸은 첫 행에서)',()=>{
  const md=MD.replace(/25,000/g,'30,000').replace('정액','실비'), w=[];
  assert.equal(c.__m(md,ROW,w),ROW.body.replace('25,000','30,000').replace('정액','실비'));
  assert.equal(c.__m(md,CELL,w),CELL.body.replace('25,000','30,000').replace('정액','실비')); assert.equal(w.length,0);
});
test('합친 칸의 아래 행만 고치면 알린다',()=>{ const w=[]; assert.equal(c.__m(MD.replace(/25,000 \|\n\n/,'30,000 |\n\n'),ROW,w),ROW.body); assert.equal(w.length,1); assert.match(w[0],/합친 칸/); });
test('행을 더하거나 지운다',()=>{
  const r=c.__m(MD.replace('| 직원 |','| 자문위원 | 실비 | 실비 | 20,000 |\n| 직원 |'),ROW); assert.match(r,/\n자문위원 \| 실비 \| 실비 \| 20,000\n직원 \| 실비 \| 정액\n/);
  assert.equal(c.__m(MD.replace(/\| 직원 .*\n/,''),ROW).includes('직원'),false);
});
test('조회 결과의 알림 줄은 본문이 아니다',()=>assert.equal(c.__m('※ 표는 원본의 칸 구성을 Markdown 표로 옮긴 것입니다.\n'+MD,ROW),ROW.body));
test('길어서 앞부분만 받은 별표는 뒷부분을 지우지 않는다',()=>{
  const md=MD.slice(0,MD.indexOf('| 직원')+9).replace('특실','일반실')+'\n…(길어서 앞부분만 — 전체는 원본 링크에서)';
  assert.equal(c.__m(md,ROW),ROW.body.replace('특실','일반실'));
});
