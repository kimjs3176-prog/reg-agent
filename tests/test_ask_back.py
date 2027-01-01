"""모호한 지시 되묻기 — 고칠 조문 후보(/api/regagent/ask)."""
import pytest


def _reg(slug, title, arts, appendix=""):
    return {"slug": slug, "title": title, "category": "규정", "revision": "", "addenda": "", "appendix": appendix, "body": "",
            "articles": [{"no": n, "title": t, "body": b, "chapter": "", "deleted": b == "삭제"} for n, t, b in arts]}


REGS = [
    _reg("yb", "여비규정", [("1", "목적", "이 규정은 여비를 정한다."), ("8", "여비의 정산", "여비는 2주일 이내에 정산한다."),
                         ("15", "일비·숙박비의 지급", "일비와 숙박비는 별표 2에 따라 지급한다. 별표 9는 없다."), ("16", "여비 특례", "삭제")],
         "(별표 2) <개정 2020. 1. 1.>\n일비 | 25,000"),
    _reg("dj", "당직규정", [("5", "당직수당", "당직수당은 3만원을 지급한다."), ("6", "당직의 편성", "당직은 1명으로 편성한다.")]),
]


@pytest.fixture()
def cands(ra, monkeypatch):
    def run(req, slug, nos, src):
        monkeypatch.setattr(ra, "all_regs", lambda: REGS)
        monkeypatch.setattr(ra, "advise_sources", lambda q, s="", cap=8: {"sources": [{"slug": a, "no": n, "role": "main"} for a, n in src if not s or a == s]})
        return ra.ask_candidates(req, slug, nos)
    return run


def _ids(c):
    return [(x["slug"], x["no"]) for x in c]


def test_plan_articles_first_then_other_regs(cands):
    c = cands("당직수당 폐지", "dj", ["5"], [("dj", "5"), ("yb", "8")])
    assert _ids(c) == [("dj", "5"), ("yb", "8")]
    assert "3만원" in c[0]["key"]


def test_named_reg_stays_inside(cands):
    assert {s for s, _ in _ids(cands("여비규정 정비해줘", "yb", ["1", "8"], [("dj", "5"), ("yb", "15")]))} == {"yb"}


def test_purpose_last_and_deleted_dropped(cands):
    assert _ids(cands("여비규정 정비해줘", "yb", ["1", "16", "8"], [])) == [("yb", "8"), ("yb", "1")]


def test_raise_brings_amount_articles_first(cands):
    c = cands("출장비 올려줘", "yb", ["1"], [("yb", "8")])
    assert _ids(c)[0] == ("yb", "15") and c[0]["appx"] == ["별표 2"]


def test_exact_article_only(cands):
    assert _ids(cands("여비규정 제8조 정비", "yb", ["8"], [("dj", "5")])) == [("yb", "8")]


def test_route_rejects_bad_input(client):
    assert client.post("/api/regagent/ask", json={"request": ""}).status_code == 400
    assert client.post("/api/regagent/ask", json={"request": "당직수당 폐지", "nos": "x", "slug": 3}).status_code == 200


@pytest.mark.parametrize("req,core", [
    ("당직수당 폐지", "당직수당"), ("당직수당 없애줘", "당직수당"), ("신청 절차 간소화", "신청 절차"), ("숙박비 현실화해줘", "숙박비"),
    ("명예퇴직 제도 폐지해줘", "명예퇴직 제도"), ("출장비 올려줘", "출장비"), ("폐지", "폐지")])
def test_action_words_are_not_searched(ra, req, core):
    """“폐지”로 찾으면 「원규관리규정」의 ‘개정·폐지’ 조문이 당직 조문보다 앞에 온다."""
    assert ra._edit_core(req) == core
