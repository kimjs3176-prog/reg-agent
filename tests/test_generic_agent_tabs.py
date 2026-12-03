"""범용 내규똑똑(기관 고르기) 에이전트는 기능은 그대로 두고 기관별 제·개정 절차 안내만 뺀다."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_host_drops_only_procedure():
    s = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "const _RA_GENERIC_OFF=['proc','upper'];" in s
    assert "window.raHostTabOk=function(k){ return !_raGeneric() || !_RA_GENERIC_OFF.includes(k); };" in s
    assert "&& window.raHostTabOk(k);" in s  # 메뉴에서 절차 탭만 빠진다
    assert "_RA_GENERIC_TABS" not in s and "_APP_AGENT_GENERIC" not in s


def test_engines_guard_procedure_ui():
    for p in ("assets/reg_agent.js", "assets/agent/reg_agent.js"):
        s = (ROOT / p).read_text(encoding="utf-8")
        assert "function raProcOn(){ return raTabOk('proc'); }" in s, p
        assert "const side=m=>raProcOn()&&RA.ui&&RA.ui.side?raProcSide(m):'';" in s, p
        assert "(raProcOn()?`<button class=\"ra-wiz-side" in s, p
        assert "if(!n.answered){ if(raProcOn()) add('warn'" in s, p
        assert "n=n0&&raTabOk(n0[0])?n0:null" in s, p


def test_engines_hide_links_to_hidden_tabs():
    import re
    for p in ("assets/reg_agent.js", "assets/agent/reg_agent.js"):
        s = (ROOT / p).read_text(encoding="utf-8")
        assert "function raActOk(js)" in s and "raActs(G.done.acts).map(" in s and "const acts=raActs((G.done||{}).acts);" in s, p
        assert "function raHealthUpper(law){ if(!raTabOk('upper')) return;" in s, p
        btn = re.findall(r'(.{0,30})<button[^>]*onclick="raHealthUpper\(', s)
        assert btn and all(b.endswith("${raTabOk('upper')?`") for b in btn), p
