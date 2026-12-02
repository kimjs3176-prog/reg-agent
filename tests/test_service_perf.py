"""서비스 최적화: 화면 틀 ETag(다시 받지 않기), 글꼴 부분 집합, 기관 내규가 필요 없는 요청은 새 서버 채우기를 기다리지 않기."""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _app():
    import naegyu_server as N
    return N, N.app.test_client()


def test_index_etag_304():
    N, c = _app()
    r = c.get("/")
    assert r.status_code == 200 and r.headers.get("ETag") and r.headers.get("Cache-Control") == "no-cache"
    r2 = c.get("/", headers={"If-None-Match": r.headers["ETag"]})
    assert r2.status_code == 304 and not r2.data
    assert c.get("/", headers={"If-None-Match": '"other"'}).status_code == 200


def test_font_uses_pinned_dynamic_subset():
    for f in ("index.html", "upload.html"):
        page = (ROOT / f).read_text(encoding="utf-8")
        assert "pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css" in page
        assert "pretendardvariable.min.css" not in page                 # 2MB 통글꼴을 받지 않는다


def test_ping_and_guide_do_not_wait_for_org_warm(monkeypatch):
    import naegyu_orgs as O
    N, c = _app()
    called = []
    monkeypatch.setattr(O, "ready", lambda oid: False)
    monkeypatch.setattr(O, "warm", lambda oid, budget=20.0: called.append(oid) or False)
    c.set_cookie("ng_org", "C0046")
    assert c.get("/agent/api/ping").status_code == 200
    c.get("/mcp", headers={"Accept": "text/html"})
    assert called == []                                                   # 채우기를 부르지 않음
    r = c.post("/agent/api/regagent/health", json={})                       # 기관 내규가 필요한 요청은 그대로
    assert called == ["C0046"] and r.status_code == 409


def test_regs_mcp_get_does_not_wait_for_org_warm(monkeypatch):
    import naegyu_orgs as O
    N, c = _app()
    called = []
    monkeypatch.setattr(O, "ready", lambda oid: False)
    monkeypatch.setattr(O, "warm", lambda oid, budget=20.0: called.append(oid) or False)
    r = c.get("/regs/mcp?org=C0046", headers={"Accept": "text/html"})
    assert called == [] and r.status_code != 409
