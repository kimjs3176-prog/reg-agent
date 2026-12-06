"""법제처 Open API(LAW_OC)가 실패·미설정이면 법제처 공식 MCP(law.go.kr/lawmcp)로 보완한다(law_mcp.py).

MCP 는 흉내 낸다 — 도구 이름·인자에 따라 공식 MCP 가 주는 JSON 모양을 돌려준다.
"""
import pytest

import law_mcp

INFO = {"법령명": "농지법", "법령ID": "001234", "법종구분": "법률", "소관부처": "농림축산식품부",
        "현행_시행본": {"시행일자": "20260101", "공포일자": "20250101", "mst": "270000"},
        "시행예정": [{"시행일자": "20270101", "공포일자": "20261001", "제개정구분": "일부개정"}]}
TOC = {"법령명": "농지법", "시행일자": "20260101", "조문수": 2,
       "조문목록": [{"조문": "제1조", "제목": "목적"}, {"조문": "제2조의2", "제목": "정의"}]}
ART = {"제1조": {"조문번호": "1", "가지번호": "", "제목": "목적", "본문": "제1조(목적) 이 법은 농지를 보전한다.", "항": []},
       "제2조의2": {"조문번호": "2", "가지번호": "2", "제목": "정의", "본문": "제2조의2(정의)",
                  "항": [{"항번호": "①", "내용": "① 이 법에서 쓰는 말은 다음과 같다.",
                          "호": [{"호번호": "1.", "내용": "1. 농지", "목": [{"목번호": "가.", "내용": "가. 논"}]}]}]}}


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.delenv("LAW_MCP_OFF", raising=False)
    calls = []

    def call(tool, args, timeout=None, tries=2):
        calls.append((tool, args))
        if tool == "get_law_info":
            return INFO if args["law_name"] == "농지법" else {"error": "없음"}
        if tool == "get_article_list":
            return TOC
        if tool == "get_article":
            return ART["제%d조" % args["no"] + ("의" + args["branch"] if args.get("branch") else "")]
        if tool == "search_law_name":
            return {"결과": [{"MST": "270000", "법령명": "농지법", "시행일자": "20260101", "법령구분": "법률"}]}
        raise AssertionError(tool)
    monkeypatch.setattr(law_mcp, "call", call)
    return calls


def test_lookup_shape(fake):
    v = law_mcp.lookup("농지법")
    assert v["mst"] == "270000" and v["id"] == "001234" and v["rank"] == 0 and v["ef"] == "20260101"
    assert v["next"]["ef"] == "20270101" and v["next"]["type"] == "일부개정"
    assert law_mcp.lookup("없는법") == {}


def test_articles_shape(fake):
    r = law_mcp.articles("농지법")
    assert r["complete"] and r["law_date"] == "20260101" and [a["조문표시번호"] for a in r["articles"]] == ["제1조", "제2조의2"]
    a = r["articles"][1]
    assert a["조문가지번호"] == "2" and "  ① 이 법에서" in a["조문내용"] and "      가. 논" in a["조문내용"]
    assert [x["depth"] for x in a["조문구조"]] == [0, 1, 2, 3]


def test_or_lookup_prefers_open_api(fake):
    assert law_mcp.or_lookup(lambda n: {"mst": "1", "rank": 0}, "농지법", True) == {"mst": "1", "rank": 0}
    assert not fake
    assert law_mcp.or_lookup(lambda n: {"error": "x"}, "농지법", True)["via"] == "mcp"     # 연결 실패 → MCP
    assert law_mcp.or_lookup(lambda n: 1 / 0, "농지법", False)["mst"] == "270000"          # 아이디 없음 → 바로 MCP


def test_off_switch(monkeypatch):
    monkeypatch.setenv("LAW_MCP_OFF", "1")
    with pytest.raises(law_mcp.LawMcpError):
        law_mcp.call("search_law_name", {"query": "농지법"})


def test_agent_articles_fall_back_without_oc(client, fake, monkeypatch):
    import api_server as A
    monkeypatch.setattr(A, "OC", "")
    d = client.get("/api/law/articles?name=농지법").get_json()
    assert d["success"] and d["via"] == "law-mcp" and d["count"] == 2


def test_agent_articles_keep_open_api_when_it_works(client, fake, monkeypatch):
    import api_server as A
    monkeypatch.setattr(A, "_lookup_law", lambda *a, **k: {"mst": "9", "id": "", "name": "농지법", "rank": 0})
    import xml.etree.ElementTree as ET
    root = ET.fromstring("<법령><기본정보><법령명_한글>농지법</법령명_한글><시행일자>20260101</시행일자></기본정보><조문><조문단위>"
                         "<조문번호>1</조문번호><조문여부>조문</조문여부><조문제목>목적</조문제목><조문내용>제1조(목적) 본문</조문내용>"
                         "</조문단위></조문></법령>")
    monkeypatch.setattr(A, "_fetch_law_root", lambda *a, **k: root)
    d = client.get("/api/law/articles?name=농지법").get_json()
    assert d.get("via") != "law-mcp" and d["count"] >= 1
    assert not any(t == "get_article_list" for t, _ in fake)


@pytest.fixture(scope="module")
def ngc():
    import naegyu_server as N
    N.app.config["TESTING"] = True
    return N, N.app.test_client()


def test_naegyu_search_and_articles_fall_back(ngc, fake, monkeypatch):
    N, c = ngc

    def down(*a, **k):
        raise ConnectionError("down")
    monkeypatch.setattr(N, "_law_get_json", down)
    monkeypatch.setattr(N, "_fetch_law_root", lambda *a, **k: None)
    monkeypatch.setattr(N, "_lookup_law", lambda *a, **k: {"mst": "", "id": "", "name": "", "rank": 99, "error": "down"})
    d = c.get("/api/search?query=농지법").get_json()
    assert d["via"] == "law-mcp" and d["laws"][0]["법령명한글"] == "농지법"
    d = c.get("/api/law/articles?name=농지법").get_json()
    assert d["via"] == "law-mcp" and d["count"] == 2
    d = c.get("/api/law_check").get_json()
    assert d["law_api"] and d["via"] == "law-mcp"


@pytest.mark.parametrize("second_page, count, complete", [
    ("empty", 100, False), ("error", 100, False), ("duplicate", 100, False), ("ok", 101, True),
    ("no_body", 101, False),
])
def test_paginated_mcp_completeness(ngc, fake, monkeypatch, second_page, count, complete):
    N, c = ngc
    monkeypatch.setattr(N, "OC", "test-oc")
    monkeypatch.setattr(N, "_fetch_law_root", lambda *a, **k: None)
    monkeypatch.setattr(N, "_lookup_law", lambda *a, **k: {"mst": "", "id": "", "rank": 99})
    offsets = []

    def call(tool, args, **kw):
        if tool == "get_article_list":
            offset = args["offset"]
            offsets.append(offset)
            if not offset:
                return {"법령명": "가상법", "조문수": 101,
                        "조문목록": [{"조문": f"제{i}조"} for i in range(1, 101)]}
            if second_page == "error":
                raise law_mcp.LawMcpError("가상 응답 장애")
            rows = [] if second_page == "empty" else [{"조문": "제1조" if second_page == "duplicate" else "제101조"}]
            return {"조문목록": rows}
        if second_page == "no_body" and args["no"] == 101:
            return {}
        return {"조문번호": args["no"], "본문": "가상 시험 조문"}

    monkeypatch.setattr(law_mcp, "call", call)
    r = c.get("/api/law/articles", query_string={"name": "가상법"})
    d = r.get_json()
    assert offsets == [0, 100] and d["via"] == "law-mcp"
    assert d["count"] == count and d["expected_count"] == 101 and d["complete"] is complete
    assert d["body_count"] == min(count, 100 if second_page == "no_body" else 101)
    if not complete:
        assert "법제처 원문" in d["message"]
        assert r.headers["Cache-Control"] == "no-store"
        assert not r.headers.get("Vercel-CDN-Cache-Control")
    else:
        assert "message" not in d
        assert "s-maxage=" in r.headers["Vercel-CDN-Cache-Control"]


def test_empty_mcp_page_and_body_are_retried(monkeypatch):
    from collections import Counter

    monkeypatch.delenv("LAW_MCP_OFF", raising=False)
    monkeypatch.setattr(law_mcp, "_cache", {})
    calls = Counter()

    def post(_url, **kw):
        import json
        key = kw["json"]["params"]["name"]
        calls[key] += 1
        data = {} if calls[key] == 1 else {
            "조문목록": [{"조문": "제1조"}], "본문": "가상 조문"
        }
        return type("Response", (), {
            "raise_for_status": lambda self: None,
            "json": lambda self: {"result": {"content": [{"text": json.dumps(data)}]}},
        })()

    monkeypatch.setattr(law_mcp._S, "post", post)
    for tool in ("get_article_list", "get_article"):
        assert law_mcp.call(tool, {"law_name": "가상법"}) == {}
        assert law_mcp.call(tool, {"law_name": "가상법"})
        assert law_mcp.call(tool, {"law_name": "가상법"})
        assert calls[tool] == 2
