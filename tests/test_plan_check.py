"""“인사규정 점검해줘”는 개정이 아니라 점검이다."""
import pytest
import reg_agent as ra

REGS = [{"title": t, "slug": t, "category": "규정", "articles": [{"no": "1", "title": "목적", "body": "목적"}]} for t in ("인사규정", "복무요령", "안전점검 규정")]


@pytest.fixture(autouse=True)
def _regs(monkeypatch):
    monkeypatch.setattr(ra, "all_regs", lambda *a, **k: REGS)


@pytest.mark.parametrize("q,t", [("인사규정 점검해줘", "인사규정"), ("인사규정 문제점 찾아줘", "인사규정"), ("「복무요령」을 전체 검토해 주세요", "복무요령"),
                                 ("복무요령에 오류가 있는지 확인해줘", "복무요령"), ("안전점검 규정 점검", "안전점검 규정")])
def test_check(q, t):
    p = ra.heuristic_plan(q)
    assert (p["mode"], p["title"]) == ("check", t)


@pytest.mark.parametrize("q", ["인사규정 점검해서 고쳐줘", "인사규정 제20조 검토해줘", "안전점검 규정 제3조 개정해줘", "인사규정 위반하면 문제 있어?",
                               "인사규정 정년을 61세로 올려줘", "보수규정 점검해줘", "복무요령에서 점검 주기를 1년으로 바꿔줘"])
def test_not_check(q):
    assert ra.heuristic_plan(q)["mode"] != "check"
