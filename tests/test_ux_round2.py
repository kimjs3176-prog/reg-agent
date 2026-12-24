# 화면 2차 개선: 자문 회신의 별표 값, 용어 사전 이어 받기, 휴대폰 하단 탭
import os
import re

import pytest

import reg_agent as ra


@pytest.fixture(scope="module")
def client():
    import api_server
    return api_server.app.test_client()


def _ask(client, q):
    return client.post("/api/regagent/advise", json={"question": q}).get_json()


def test_advise_shows_appendix_values(client):
    d = _ask(client, "서울 출장 숙박비 상한액은 얼마인가요?")
    v = d["amounts"][0]
    assert (v["reg"], v["appx"], v["unit"]) == ("여비규정", "별표 2", "원") and len(d["amounts"]) == 1   # 서울이 나오는 별표만
    row = dict(v["cols"][0]["rows"])["제2호"]
    assert "서울특별시 100,000" in row and "70,000" in row
    assert any("서울특별시 100,000" in b["point"] for b in d["basis"])        # 복사·저장한 회신에도 남는다


def test_advise_pairs_lines_in_one_cell(client):
    v = next(x for x in _ask(client, "일비는 얼마인가요?")["amounts"] if x["appx"] == "별표 4")
    assert v["cols"][0]["col"] == "일비"                                     # 원문은 “일 비”
    rows = dict(v["cols"][0]["rows"])
    assert rows["별표1의 제1호 가목 가"] == "50" and rows["별표1의 제2호 라"] == "30"


def test_appx_values_are_verbatim():
    """뽑은 값은 모두 그 별표 원문에 그대로 있다."""
    n = 0
    for r in ra.all_regs():
        for b in ra.split_appendix(r.get("appendix") or ""):
            body = re.sub(r"\s+", "", b["body"])
            for c in ra.appx_amounts(r["slug"], r["appendix"], b["id"], ["일비", "숙박비", "금액", "일수", "단가", "한도"]).get("cols", []):
                for _, val in c["rows"]:
                    n += 1
                    assert re.sub(r"\s+", "", val) in body or all(re.sub(r"\s+", "", w) in body for w in val.split()), (r["title"], b["id"], val)
    assert n > 10


def test_terms_paging(client):
    a = client.post("/api/regagent/terms", json={}).get_json()
    b = client.post("/api/regagent/terms", json={"offset": len(a["items"])}).get_json()
    names = [x["term"] for x in a["items"] + b["items"]]
    assert a["count"] > 400 and len(names) == a["count"] == len(set(names))


def test_mobile_tabs_and_amend_button():
    with open(os.path.join(os.path.dirname(__file__), "..", "index.html"), encoding="utf-8") as f:
        h = f.read()
    nav = h[h.index('id="mobileNav"'):h.index("</nav>", h.index('id="mobileNav"'))]
    assert re.findall(r'data-mode="(\w+)"', nav) == ["internal", "agent", "law"] and "toggleFavTab()" in nav
    assert not re.search(r"\.art-amend\{[^}]*opacity:0", h)
    assert 'id="smUpd"' in h and 'id="smDark"' in h                           # 상단에서 뺀 기능은 더보기 안에
