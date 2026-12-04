#!/usr/bin/env python3
"""규정 에이전트 엔진(assets/reg_agent.js)을 내규똑똑 화면에 싣는 판(assets/agent/reg_agent.js)으로 옮긴다.

엔진은 MCP(mcp_server)·시험(tests, scripts/roundtrip_amend.mjs)이 그대로 읽는 원본이다. 화면에 싣는 판은
원본에서 아래만 바꾼 것이어야 한다 — 손으로 고치면 엔진 수정(개정문·신구대비표 정확도)이 화면에 닿지 않는다.

  1. 맨 앞에 안내 주석과 raApi()·raPortal() 정의를 붙인다
  2. 에이전트 API 호출 fetch(url…)·fetch('/api/…'…) → fetch(raApi(…)…)   (내규똑똑 서버의 /agent/api/… 로)
  3. 도움말·둘러보기 창은 document.body 대신 raPortal() 에 붙인다(내규똑똑 화면 스타일 범위 안)

사용:
  python scripts/sync_agent.py          # 화면 판을 새로 쓴다
  python scripts/sync_agent.py --check  # 화면 판이 원본과 맞는지만 본다(다르면 종료 코드 1)
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "reg_agent.js")
DST = os.path.join(ROOT, "assets", "agent", "reg_agent.js")

HEADER = (
    "// 내규똑똑에 실린 판(scripts/sync_agent.py 가 만든다 — 손으로 고치지 말 것)\n"
    "// 에이전트의 /api/… 호출은 내규똑똑 서버의 /agent/api/… 로 간다(agent_bridge.py).\n"
    "function raApi(u){ u=String(u||''); return /^\\/api\\//.test(u)?(window.RA_API_BASE||'/agent')+u:u; }\n"
    "function raPortal(){ let p=document.getElementById('raPortal'); if(!p){ p=document.createElement('div'); "
    "p.id='raPortal'; p.className='ra-scope ra-portal'; document.body.appendChild(p); } return p; }\n"
)

# fetch 의 첫 인자: 변수 url, 또는 '/api/…' 문자열(뒤에 +변수 하나까지)
_FETCH = re.compile(r"\bfetch\((url|'/api/[^']*'(?:\+[A-Za-z_$][\w$]*)?)(?=[,)])")
_PORTAL = re.compile(r"document\.body\.appendChild\((bg|ov)\)")
_COUNTS = {"fetch": 4, "portal": 2}     # 원본에 새 호출이 생기면 여기서 멈춰 사람이 확인하게


def build(src: str) -> str:
    out, nf = _FETCH.subn(r"fetch(raApi(\1)", src)
    out, np_ = _PORTAL.subn(r"raPortal().appendChild(\1)", out)
    if nf != _COUNTS["fetch"] or np_ != _COUNTS["portal"]:
        raise SystemExit(f"바꾼 곳 수가 예상과 다릅니다(fetch {nf}/{_COUNTS['fetch']}, 창 {np_}/{_COUNTS['portal']}) — "
                         "원본의 API 호출·창 만들기를 확인하고 _COUNTS 를 고치세요.")
    left = [m.group(0) for m in re.finditer(r"\bfetch\((?!raApi\()[^,)]*", out)]
    if left:
        raise SystemExit(f"raApi 로 감싸지 않은 fetch 가 있습니다: {left}")
    return HEADER + out


def main() -> int:
    with open(SRC, encoding="utf-8") as f:
        want = build(f.read())
    if "--check" in sys.argv:
        with open(DST, encoding="utf-8") as f:
            have = f.read()
        if have != want:
            print("assets/agent/reg_agent.js 가 엔진(assets/reg_agent.js)과 맞지 않습니다 — python scripts/sync_agent.py 로 다시 만드세요.")
            return 1
        print("화면 판이 엔진과 같습니다.")
        return 0
    with open(DST, "w", encoding="utf-8") as f:
        f.write(want)
    print(f"{os.path.relpath(DST, ROOT)} 를 새로 썼습니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
