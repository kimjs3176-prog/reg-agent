"""2차 회귀 점검(엔진): 서술격 조사 “이다” 활용 치환, 본문에 딸린 부칙의 없는 날짜, 만·천 원 수치 문장 틀,
알리오 PDF 본문(띄어쓰기 사라진 글)의 짧은 인용."""
import pytest

import conftest


@pytest.mark.parametrize("src,want", [
    ("원장 겸 이사이자 위원장", "원장 겸 상임이사이자 위원장"),
    ("이사이면서 위원인 자", "상임이사이면서 위원인 자"),
    ("이사이던 자", "상임이사이던 자"),
    ("이사이니 그러하다", "상임이사이니 그러하다"),
    ("이사이지 아니한 자", "상임이사이지 아니한 자"),
    ("이사이기 때문에", "상임이사이기 때문에"),
    ("이사이었던 자", "상임이사이었던 자"),
    ("이사이었다.", "상임이사이었다."),
    ("이사인 경우", "상임이사인 경우"),
    ("이사이며 위원", "상임이사이며 위원"),
])
def test_replace_term_copula_forms(ra, src, want):
    assert ra.replace_term(src, "이사", "상임이사")[0] == want


def test_replace_term_copula_other_terms_and_compound_guard(ra):
    assert ra.replace_term("부서이자 팀", "부서", "팀")[0] == "팀이자 팀"
    assert ra.replace_term("원장인 때에는", "원장", "기관장")[0] == "기관장인 때에는"
    for s in ("부서이동을 한다", "이사가족 수당", "이사회의 의결"):
        w = "부서" if s.startswith("부서") else "이사"
        assert ra.replace_term(s, w, "팀")[0] == s


def test_lint_text_embedded_addenda_invalid_date(client):
    """본문만 보낸 점검(MCP check_regulation)에서도 딸린 부칙의 없는 날짜는 잡고, 지난 날짜는 경고하지 않는다."""
    text = "제1조(목적) 이 규정은 목적을 정한다.\n부 칙\n이 규정은 2027년 2월 30일부터 시행한다."
    d = client.post("/api/regagent/lint", json={"text": text, "title": "시험규정"}).get_json()
    assert any(i["code"] == "addate" and i["level"] == "error" for i in d["issues"])
    old = "제1조(목적) 이 규정은 목적을 정한다.\n부 칙\n이 규정은 2010년 1월 1일부터 시행한다."
    d = client.post("/api/regagent/lint", json={"text": old, "title": "시험규정"}).get_json()
    assert not any(i["code"] == "addate" for i in d["issues"])


def test_cf_clauses_man_cheon_won_unit(ra):
    tail = "을 지급하되 출장 기간이 길어 숙박이 필요한 경우에는 따로 정한다."
    r = {"articles": [
        {"no": "1", "title": "가", "deleted": False, "body": "직원에게 지급하는 일비는 1일당 2만5천원" + tail},
        {"no": "2", "title": "나", "deleted": False, "body": "직원에게 지급하는 일비는 1일당 3만원" + tail},
        {"no": "3", "title": "다", "deleted": False, "body": "직원에게 지급하는 일비는 1일당 10분의 3" + tail},
    ]}
    cs = {c["no"]: c for c in ra._cf_clauses(r)}
    assert cs["1"]["tpl"] == cs["2"]["tpl"] != cs["3"]["tpl"]
    assert cs["1"]["vals"][-1] == "25000원"


@pytest.mark.skipif(not conftest.engine_ok(), reason="MCP 엔진(quickjs/node) 필요")
def test_amend_pdf_text_exact_short_quote():
    from mcp_server import core
    import reg_agent
    from test_alio_pdf_text import TRAVEL, _clean
    src = _clean(TRAVEL)
    art9 = next(a for a in reg_agent.parse_text(src)["articles"] if a["no"] == "9")
    new = art9["body"].replace("일비의 2분의 1", "일비의 3분의 1")
    r = core.t_amend_regulation(regulation="여비규정", source_text=src, changes=[{"no": "9", "body": new}],
                                org={"org_name": "한국농어촌공사", "head": "사장"}, documents=False)
    assert r["verification"]["ok"], r["verification"]
    assert "제9조제1항 단서 중 “2분의 1”을 “3분의 1”로 한다." in r["amendment_text"], r["amendment_text"]
