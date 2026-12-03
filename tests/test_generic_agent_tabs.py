"""범용 내규똑똑(기관 고르기) 에이전트는 건강검진·제정·개정(서식 세트)만 싣고 제·개정 절차 안내는 뺀다."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_host_limits_generic_tabs():
    s = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "const _RA_GENERIC_TABS=['health','enact','amend'];" in s
    assert "window.raHostTabOk=function(k){ return !_raGeneric()" in s
    assert "if(_raGeneric()) return [{id:'work'" in s
    i = s.index("const _APP_AGENT_GENERIC=")
    assert "절차" not in s[i:s.index("};", i)]


def test_engines_guard_procedure_ui():
    for p in ("assets/reg_agent.js", "assets/agent/reg_agent.js"):
        s = (ROOT / p).read_text(encoding="utf-8")
        assert "function raProcOn(){ return raTabOk('proc'); }" in s, p
        assert "const side=m=>raProcOn()&&RA.ui&&RA.ui.side?raProcSide(m):'';" in s, p
        assert "(raProcOn()?`<button class=\"ra-wiz-side" in s, p
        assert "if(!n.answered){ if(raProcOn()) add('warn'" in s, p
        assert "n=n0&&raTabOk(n0[0])?n0:null" in s, p
