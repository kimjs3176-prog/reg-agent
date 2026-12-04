"""기관을 바꿀 때의 안정성 — 다른 탭·동시 요청·통계·개정 알림이 다른 기관 데이터와 섞이지 않는다.

  1. 화면이 보내는 X-Org(그 화면의 기관)가 쿠키보다 먼저 — 다른 탭에서 기관을 바꿔도 이 화면은 자기 기관으로
  2. 요청 도중 그 기관 목록이 바뀌어 캐시를 버렸으면, 끝난 요청이 옛 캐시를 되돌려 놓지 않는다
  3. 기관 데이터로 바꿔 끼우다 실패해도 잠금이 풀리고, 기본 데이터가 그 기관 캐시로 남지 않는다
  4. 내규 랭킹·인기 검색어는 기관마다 따로 센다
  5. 화면: 기관을 고르면 앞 기관의 준비 작업이 멈추고, 개정 알림은 기관마다 따로 담는다
"""
import pathlib

import pytest

from test_naegyu_orgs import OID, _prep, fake_alio, ng  # noqa: F401 — 같은 흉내 ALIO·임시 저장소를 쓴다

ROOT = pathlib.Path(__file__).resolve().parents[1]


@pytest.fixture
def ready_org(ng, fake_alio):  # noqa: F811
    c = ng.app.test_client()
    c.set_cookie(key="ng_org", value=OID)
    assert _prep(c)["done"]
    return c


def test_page_org_header_beats_shared_cookie(ng, ready_org):  # noqa: F811
    c = ng.app.test_client()
    c.set_cookie(key="ng_org", value=OID)                   # 다른 탭이 기관을 바꿔 쿠키가 OID 가 됨
    # 저장소 내규 화면('-')은 쿠키와 상관없이 저장소 내규로
    assert c.get("/api/internal/list", headers={"X-Org": "-"}).get_json().get("count", 0) > 100
    # 기관 화면은 쿠키가 없어도(또는 다른 기관이어도) 자기 기관으로
    c2 = ng.app.test_client()
    c2.set_cookie(key="ng_org", value="C0001")
    assert c2.get("/api/internal/list", headers={"X-Org": OID}).get_json().get("count") == 2
    # 머리글이 없으면 예전처럼 쿠키
    assert c.get("/api/internal/list").get_json().get("count") == 2


def test_agent_org_reads_header():
    import naegyu_orgs as o
    assert o.agent_org({"HTTP_COOKIE": "ng_org=C0001", "HTTP_X_ORG": "-"}) == ""
    assert o.agent_org({"HTTP_COOKIE": "ng_org=C0001", "HTTP_X_ORG": "C0002"}) == "C0002"
    assert o.agent_org({"HTTP_COOKIE": "ng_org=C0001"}) == "C0001"


def test_dropped_cache_not_restored_by_inflight_request(ng, ready_org):  # noqa: F811
    import naegyu_orgs as o
    with ng.app.test_request_context("/api/internal/list", headers={"X-Org": OID}):
        assert o._before() is None                          # 기관 데이터로 바꿔 끼움(잠금을 잡음)
        o._drop_ctx(OID)                                    # 그 사이 준비가 끝나 목록이 바뀜
        o._teardown()
    assert OID not in o._ctx                                # 옛 캐시를 되돌려 놓지 않음 — 다음 요청이 새 목록으로
    assert o._swap_lock.acquire(blocking=False)
    o._swap_lock.release()
    assert ng.REG_URL_PREFIX == "/regulations"


def test_swap_failure_releases_lock_and_keeps_default(ng, ready_org, monkeypatch):  # noqa: F811
    import naegyu_orgs as o
    o._drop_ctx(OID)

    def boom(oid):
        raise RuntimeError("x")
    monkeypatch.setattr(o, "_fresh", boom)
    with ng.app.test_request_context("/api/internal/list", headers={"X-Org": OID}):
        with pytest.raises(RuntimeError):
            o._before()
        o._teardown()
    assert OID not in o._ctx
    assert o._swap_lock.acquire(blocking=False)
    o._swap_lock.release()
    assert ng.REG_URL_PREFIX == "/regulations" and len(ng._load_reg_manifest()) > 100


def test_stats_are_per_org(ng, ready_org, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(ng, "_STATS_FILE", str(tmp_path / "stats.json"))
    monkeypatch.setattr(ng, "_STATS_URL", "")
    monkeypatch.setattr(ng, "_STATS_ON_VERCEL", False)
    ng._stats_cache.clear()
    org = {"X-Org": OID}
    assert ready_org.post("/api/stats/reg", json={"name": "보수규정"}, headers=org).get_json()["ok"]
    rk = ready_org.get("/api/stats/ranking", headers=org).get_json()
    assert [x["title"] for x in rk["items"]] == ["보수규정"]
    # 기본(저장소 내규) 화면의 랭킹에는 섞이지 않는다
    base = ng.app.test_client().get("/api/stats/ranking", headers={"X-Org": "-"}).get_json()
    assert base["items"] == []
    # 그 기관에 없는 내규 이름은 그 기관 랭킹에 오르지 않는다
    assert ready_org.post("/api/stats/reg", json={"name": "여비규정"}, headers=org).status_code == 400
    # 이 서버에 아직 없는 기관이면 채우기를 기다리지 않고 빈 칸으로
    r = ng.app.test_client().get("/api/stats/ranking", headers={"X-Org": "C0001"})
    assert r.status_code == 200 and r.get_json()["items"] == [] and r.get_json()["org_not_ready"]


def test_page_switch_and_watch_scoped():
    html = (ROOT / "index.html").read_text(encoding="utf-8-sig")
    head = html[:html.index("</script>")]
    assert "X-Org" in head and "o.mode==='bundled'?'-'" in head      # 맨 앞 스크립트에서 모든 요청에 붙인다
    # 앞 기관을 뒤에서 채우던 중에 다른 기관을 골라도 멈추지 않고 새 기관으로
    assert "_orgGen++; _orgPrepping=false;" in html
    assert html.count("if(gen!==_orgGen) return;") >= 4 and "if(gen===_orgGen) _orgPrepping=false;" in html
    # 개정 알림: 내규는 기관마다 따로
    assert "'internal|'+_revOrg()+'|'+_rnorm(name)" in html and "_revOtherOrg(it)" in html
