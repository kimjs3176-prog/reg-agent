"""조회 장애와 정상 0건을 구별해 일부 결과가 CDN에 남지 않도록 한다."""
import time
import xml.etree.ElementTree as ET

import pytest
import requests


@pytest.fixture
def setup_search(monkeypatch):
    import naegyu_server as n
    monkeypatch.setattr(n, "OC", "test-oc")
    monkeypatch.setattr(n, "_fanout_limited", lambda: False)
    monkeypatch.setattr(n, "_search_article_ref", lambda *_: None)
    monkeypatch.setattr(n, "_search_law_name", lambda *_: None)
    monkeypatch.setattr(n, "_search_law_scoped", lambda *_: None)
    monkeypatch.setattr(n, "_warm_law_articles", lambda *a: None)
    monkeypatch.setattr(n, "CANDIDATE_LAWS", ["가상지원법", "가상보호법"])
    monkeypatch.setattr(n, "CANDIDATE_ADMRUL", [])
    monkeypatch.setattr(n, "_LOOKUP_CACHE", n._LruDict(10))
    monkeypatch.setattr(n, "_LAW_ARTICLE_CACHE", n._LruDict(10))
    return n, n.app.test_client()


@pytest.mark.parametrize("failure", ["search", "document", "none", "verified_absence"])
def test_result_and_cache_policy(setup_search, monkeypatch, failure):
    n, c = setup_search

    def discover(params, **kw):
        if failure == "search" and params["target"] == "admrul":
            raise requests.exceptions.Timeout("가상 검색 장애")
        if params["target"] == "admrul":                       # 법제처 행정규칙 검색은 루트가 AdmRulSearch
            return {"AdmRulSearch": {"totalCnt": "0"}}
        return {"LawSearch": {"totalCnt": "0"}}

    def match(name, *a, **kw):
        if name == "가상보호법":
            if failure == "verified_absence":
                n._LOOKUP_CACHE[f"law:{n._norm_key(name)}"] = (time.time(), {"not_found": True})
            elif failure != "document":
                n._cache_set(f"law:{name}", name, [])
            return None
        return {"law_name": name, "articles": [{"조문번호": "1", "조문내용": "가상 시험"}]}

    monkeypatch.setattr(n, "_law_get_json", discover)
    monkeypatch.setattr(n, "_fetch_matching_articles", match)
    r = c.get("/api/search/article", query_string={"query": "가상지원"})
    d = r.get_json()
    assert d["success"] and d["count"] == 1
    if failure in ("search", "document"):
        assert d["degraded"]
        assert d["source_failures"] == int(failure == "search")
        assert d["failed"] == int(failure == "document")
        assert r.headers["Cache-Control"] == "no-store"
        assert not r.headers.get("CDN-Cache-Control") and not r.headers.get("Vercel-CDN-Cache-Control")
    else:
        assert not d.get("degraded")
        assert "s-maxage=" in r.headers["Vercel-CDN-Cache-Control"]


@pytest.mark.parametrize("xml, confirmed", [
    ("<LawSearch><totalCnt>0</totalCnt></LawSearch>", True),
    ("<AdmRulSearch><totalCnt>0</totalCnt></AdmRulSearch>", True),
    ("<error><message>unavailable</message></error>", False),
])
def test_only_explicit_zero_is_confirmed(setup_search, monkeypatch, xml, confirmed):
    n, _ = setup_search
    monkeypatch.setattr(n, "_law_get_xml", lambda *a, **kw: ET.fromstring(xml))
    assert bool(n._lookup_law("가상보호법").get("not_found")) is confirmed
    assert n._law_article_unavailable("가상보호법", "law") is not confirmed


def test_true_zero_and_unavailable_zero_have_different_cache_policy(setup_search, monkeypatch):
    n, c = setup_search
    monkeypatch.setattr(n, "CANDIDATE_LAWS", [])
    monkeypatch.setattr(n, "_law_get_json", lambda *a, **k: {"LawSearch": {"totalCnt": "0"}})
    ok = c.get("/api/search/article", query_string={"query": "가상지원"})
    assert ok.get_json()["count"] == 0 and not ok.get_json().get("degraded")
    assert "s-maxage=" in ok.headers["CDN-Cache-Control"]

    monkeypatch.setattr(n, "_law_get_json", lambda *a, **k: {"error": "가상 장애"})
    partial = c.get("/api/search/article", query_string={"query": "가상지원"})
    assert partial.get_json()["count"] == 0 and partial.get_json()["degraded"]
    assert partial.headers["Cache-Control"] == "no-store"
