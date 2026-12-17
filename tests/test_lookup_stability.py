"""내규 조회 안정성·첫 화면 — 준비 중(409)·게이트웨이 오류는 몇 번 다시 묻고, 실패한 목록은 기억하지 않으며, 글꼴 CSS 는 그리기를 막지 않는다."""
import json
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
HTML = (ROOT / "index.html").read_text(encoding="utf-8")


def _wrapper() -> str:
    i = HTML.index("// 서버가 '아직 준비 안 됨'")
    j = HTML.index("  try{ const u=new URL(location.href), q=(u.searchParams.get('org')", i)
    return HTML[HTML.index("(function(){", i):j] + "\n})();"   # 시작 처리 앞까지만(기관 준비 창은 흉내 낸 함수로)


def _run(responses: list, url="/api/internal/search?query=x", opt="undefined") -> dict:
    js = f"""
const seq={json.dumps(responses)}; let n=0; const calls=[];
global.window=global; global.__ORG__={{id:'C0046', name:'시험', mode:'org'}};
global.setTimeout=(f)=>{{ f(); return 0; }};
global._orgWasDone=()=>true; global._orgPrepareQuiet=(id)=>calls.push('quiet:'+id); global._orgPrepare=()=>calls.push('prep');
global.openOrgPicker=()=>calls.push('pick'); global.document={{getElementById:()=>null}};
global.fetch=async(u)=>{{ const [st, body]=seq[Math.min(n++, seq.length-1)]; calls.push(st);
  return {{status:st, ok:st<300, clone(){{ return this; }}, json:async()=>body}}; }};
{_wrapper()}
(async()=>{{ const r=await window.fetch({json.dumps(url)}, {opt}); console.log(JSON.stringify({{status:r.status, calls}})); }})();"""
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_org_not_ready_is_retried_then_succeeds():
    r = _run([[409, {"org_not_ready": True}], [409, {"org_not_ready": True}], [200, {"results": []}]])
    assert r["status"] == 200 and r["calls"] == [409, 409, 200]          # 준비 창 없이 조용히 이어짐


def test_org_not_ready_gives_up_and_prepares():
    r = _run([[409, {"org_not_ready": True}]])
    assert r["status"] == 409 and r["calls"] == [409, 409, 409, 409, "quiet:C0046"]


def test_need_org_is_not_retried():
    r = _run([[409, {"need_org": True}]])
    assert r["calls"] == [409, "pick"]


def test_gateway_error_retried_for_reads_only():
    assert _run([[503, {}], [200, {}]])["calls"] == [503, 200]
    assert _run([[503, {}], [200, {}]], opt="{method:'POST'}")["calls"] == [503]
    assert _run([[503, {}], [200, {}]], url="/api/org/status")["calls"] == [503]   # 기관 준비 요청은 자기 방식대로


def test_failed_lists_are_not_cached():
    assert "if(!r.ok || !(d.names||[]).length) return new Set();" in HTML and "if(_regNamesP) return _regNamesP;" in HTML
    assert "if(!d || d.error || !(d.names||[]).length){ if(_intListP===p) _intListP=null; }" in HTML


def test_font_css_does_not_block_render():
    for f in ("index.html", "upload.html"):
        page = (ROOT / f).read_text(encoding="utf-8")
        assert '<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>' in page
        assert re.search(r'pretendardvariable-dynamic-subset\.min\.css" media="print" onload="this\.media=\'all\'">', page)
        assert "<noscript><link rel=\"stylesheet\"" in page
