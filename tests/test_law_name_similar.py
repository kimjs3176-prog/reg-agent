"""법령 조회: 가운뎃점 표기가 다르거나 이름이 바뀐 행정규칙을 이름으로 찾는다(문장 검색으로 넘어가 엉뚱한 법령이 나오지 않게)."""
import xml.etree.ElementTree as ET

import pytest

OLD = "공무원 직무발명의 처분·관리 및 보상 등에 관한 업무 운영요령"
NEW = "국가공무원 등 직무발명의 처분·관리 및 보상 등에 관한 업무 운영요령"


def _search_xml(target, names):
    if target == "admrul":
        return ET.fromstring("<AdmRulSearch>" + "".join(
            f"<admrul><행정규칙명>{n}</행정규칙명><행정규칙일련번호>{i + 1}</행정규칙일련번호><행정규칙ID>{i + 1}</행정규칙ID>"
            f"<행정규칙종류명>예규</행정규칙종류명></admrul>" for i, n in enumerate(names)) + f"<totalCnt>{len(names)}</totalCnt></AdmRulSearch>")
    return ET.fromstring("<LawSearch>" + "".join(
        f"<law><법령명한글>{n}</법령명한글><법령일련번호>{i + 1}</법령일련번호></law>" for i, n in enumerate(names))
        + f"<totalCnt>{len(names)}</totalCnt></LawSearch>")


@pytest.fixture
def srv(monkeypatch):
    import naegyu_server as n
    monkeypatch.setattr(n, "_fanout_limited", lambda: False)
    monkeypatch.setattr(n, "_LOOKUP_CACHE", n._LruDict(50))
    monkeypatch.setattr(n, "_LAW_ARTICLE_CACHE", n._LruDict(10))
    monkeypatch.setattr(n, "_law_articles_cached", lambda nm, *a, **k: (nm, [
        {"type": "article", "조문번호": "1", "조문제목": "목적", "조문내용": "가상 조문"}]))
    monkeypatch.setattr(n, "_search_by_sentence", lambda q: pytest.fail("문장 검색으로 넘어감"))

    def use(rules, laws=(), fail=False):
        """법제처처럼 검색어가 이름에 그대로(띄어쓰기만 무시) 들어 있어야 찾는다."""
        def fake(ep, params, *a, **k):
            if fail:
                raise n.req_lib.exceptions.Timeout("가상 장애")
            names = rules if params["target"] == "admrul" else laws
            q = params["query"].replace(" ", "")
            return _search_xml(params["target"], [x for x in names if q in x.replace(" ", "")])
        monkeypatch.setattr(n, "_law_get_xml", fake)
        return n.app.test_client()
    return n, use


def _q(c, q):
    return c.get("/api/search/article", query_string={"query": q}).get_json()


@pytest.mark.parametrize("dot", ["ㆍ", "·"])
@pytest.mark.parametrize("typed", ["ㆍ", "·", "･", " · "])
def test_dot_spelling_finds_exact_name(srv, dot, typed):
    _, use = srv
    official = OLD.replace("·", dot)
    d = _q(use([official]), OLD.replace("·", typed))
    assert d["mode"] == "law_name" and [x["법령명한글"] for x in d["laws"]] == [official]


def test_renamed_rule_found_by_old_name(srv):
    _, use = srv
    d = _q(use([NEW, "농업인 직무발명 경진대회 운영지침"], ["국가공무원 등 직무발명의 처분ㆍ관리 및 보상 등에 관한 규정"]), OLD)
    assert d["mode"] == "law_similar" and not d["degraded"]
    assert d["laws"][0]["법령명한글"] == NEW and d["laws"][0]["_doc_type"] == "admrul"
    assert "농업인 직무발명 경진대회 운영지침" not in [x["법령명한글"] for x in d["laws"]]


def test_unrelated_and_failure_are_distinguished(srv):
    n, use = srv
    use(["농업인 직무발명 경진대회 운영지침"])
    assert n._search_law_similar(OLD) is None
    assert n._search_law_similar("직무발명을 한 공무원에게 보상금을 지급한다") is None     # 이름이 아닌 문장
    use([], fail=True)
    r = n._search_law_similar(OLD)
    assert r["laws"] == [] and r["degraded"]


def test_api_search_reads_admrul_root(srv, monkeypatch):
    n, use = srv
    c = use([])
    monkeypatch.setattr(n, "_law_get_json", lambda p, **k: {"AdmRulSearch": {"admrul": {"행정규칙명": NEW}}}
                        if p["target"] == "admrul" else {"LawSearch": {"totalCnt": "0"}})
    assert [x["법령명한글"] for x in c.get("/api/search", query_string={"query": "직무발명"}).get_json()["laws"]] == [NEW]
