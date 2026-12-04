"""화면에 싣는 에이전트(assets/agent/reg_agent.js)는 엔진(assets/reg_agent.js)에서 scripts/sync_agent.py 로만 만든다.

손으로 고친 화면 판이 엔진과 어긋나 개정문·신구대비표 수정(“15일” 속 “5일”, ㉑ 이후 항 번호, “삭 제”, 비운 조 삭제 등)이
화면에 닿지 않던 일을 막는다."""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_served_agent_matches_engine():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/sync_agent.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_served_agent_calls_go_through_bridge():
    js = (ROOT / "assets/agent/reg_agent.js").read_text(encoding="utf-8")
    assert "fetch(raApi(url)" in js and "fetch(raApi('/api/regagent/ledger')" in js
    assert "raPortal().appendChild(bg)" in js and "raPortal().appendChild(ov)" in js
