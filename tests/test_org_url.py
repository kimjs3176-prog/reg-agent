"""기관 주소 — /C0046 처럼 기관 번호가 붙은 주소로 열면 그 기관 화면이 바로 나온다(공유용)."""
import json
import pathlib
import re
import subprocess

from test_naegyu_orgs import OID, fake_alio, ng  # noqa: F401  (픽스처)

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _boot(html: str) -> dict:
    return json.loads(re.search(r"window\.__ORG__=(\{.*?\});</script>", html).group(1))


def test_org_path_opens_that_org_and_sets_cookie(ng, fake_alio):
    c = ng.app.test_client()
    for path in (f"/{OID}", f"/{OID}/", f"/{OID.lower()}/agent", f"/{OID}/law/", f"/{OID}/policy"):
        r = c.get(path)
        assert r.status_code == 200, path
        o = _boot(r.get_data(as_text=True))
        assert o["id"] == OID and o["mode"] == "org" and o["name"] == "시험공단", path
        assert f"ng_org={OID}" in r.headers.get("Set-Cookie", ""), path


def test_org_path_wins_over_cookie(ng, fake_alio):
    c = ng.app.test_client()
    c.set_cookie("ng_org", "C0001")
    o = _boot(c.get(f"/{OID}").get_data(as_text=True))
    assert o["id"] == OID                                 # 공유받은 주소의 기관이 먼저


def test_non_org_paths_unaffected(ng, fake_alio):
    c = ng.app.test_client()
    assert c.get("/upload").status_code == 200
    assert c.get("/agent").status_code == 200
    for bad in ("/favicon.ico", "/robots.txt", "/C12", "/C0046/xyz", "/hello"):
        assert c.get(bad).status_code == 404, bad
    r = c.get("/C8888")                                    # 모르는 기관 번호 — 보통 화면, 쿠키는 그대로
    assert r.status_code == 200 and "ng_org=" not in r.headers.get("Set-Cookie", "")


def _run_js(path: str, body: str) -> str:
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    head = re.search(r"<script>/\* 기관 주소:.*?</script>", html, re.S).group(0)[len("<script>"):-len("</script>")]
    js = f"""
const calls=[]; global.location={{pathname:{json.dumps(path)}, search:'', hash:''}};
global.document={{documentElement:{{classList:{{add(c){{calls.push('class:'+c)}}}}}}}};
global.history={{state:null, pushState(s,t,u){{calls.push(u)}}, replaceState(s,t,u){{calls.push(u)}}}};
global.window=global;
{head}
{body}
console.log(JSON.stringify(calls));"""
    return subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout


def test_prefix_kept_on_in_app_navigation():
    out = json.loads(_run_js("/C0046/policy", "calls.push(_locPath()); history.pushState({},'','/agent'); "
                                              "history.pushState({},'','/?tool=x'); history.replaceState({},'','/C0046/law');"))
    assert out == ["class:policy-only", "/policy", "/C0046/agent", "/C0046/?tool=x", "/C0046/law"]
    out = json.loads(_run_js("/agent", "calls.push(_locPath()); history.pushState({},'','/law');"))
    assert out == ["/agent", "/law"]                       # 번호 없는 주소는 그대로


def test_pick_moves_to_org_url():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "function _orgSetUrl(id)" in html
    assert re.search(r"async function _orgPick\(id, name\)\{\s*_orgCookie\(id\);\s*_orgSetUrl\(id\);", html)
    assert "if(o0.mode==='org' && o0.id && (window.__ORG_PREFIX__||'')!=='/'+o0.id){ _orgSetUrl(o0.id); }" in html


def test_picker_has_share_link_copy():
    """기관 고르기 창에도 지금 기관의 공유 링크(/기관번호) 복사 버튼."""
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "const link=(o.mode==='org'&&o.id)?location.origin+'/'+o.id:'';" in html
    assert 'onclick="_orgCopyLink(this)"' in html and "function _orgCopyLink(btn)" in html
    assert "_copyText(location.origin+'/'+o.id," in html


def test_switching_org_keeps_one_prefix():
    """A 기관을 쓰다 B 기관으로 바꾸면 주소가 /C0035/C0075?q=… 로 겹쳤다 — 기관 번호는 늘 하나."""
    out = json.loads(_run_js("/C0035", "window.__ORG_PREFIX__='/C0075'; history.replaceState(null,'','/C0075?q=x'); "
                                       "history.replaceState(null,'','/C0035/C0075/agent'); calls.push(_orgStrip('/C0035/C0075/law?q=1')); "
                                       "window.__ORG_PREFIX__=''; history.replaceState(null,'','/C0035/C0075?q=x'); history.replaceState(null,'','/C0075');"))
    assert out == ["/C0075?q=x", "/C0075/agent", "/law?q=1", "/?q=x", "/"]


def test_org_render_cache_reuses_body_on_304_and_keeps_orgs_separate(ng, fake_alio, monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    ng._org_page_render.cache_clear()
    c = ng.app.test_client()
    r = c.get("/")
    tag = r.headers["ETag"]
    headers = {"If-None-Match": "W/" + tag}
    reused = c.get("/", headers=headers)
    assert reused.status_code == 304 and not reused.data
    assert reused.headers["Vary"] == "Cookie" and reused.headers["Cache-Control"] == "no-cache"
    assert ng._org_page_render.cache_info().hits == 1
    other = c.get(f"/{OID}", headers=headers)
    assert other.status_code == 200 and other.headers["ETag"] != tag
    assert _boot(other.get_data(as_text=True))["id"] == OID
    assert c.get("/", headers={"If-None-Match": other.headers["ETag"]},
                 base_url="https://another.example").status_code == 200


def test_org_render_cache_uses_a_new_local_template_revision(ng, monkeypatch, tmp_path):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setattr(ng, "__file__", str(tmp_path / "naegyu_server.py"))
    template = tmp_path / "index.html"
    template.write_text("<head></head>first", encoding="utf-8")
    c = ng.app.test_client()
    first = c.get("/")
    template.write_text("<head></head>second!", encoding="utf-8")
    second = c.get("/", headers={"If-None-Match": first.headers["ETag"]})
    assert second.status_code == 200 and b"second!" in second.data
