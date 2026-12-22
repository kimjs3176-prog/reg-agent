"""한 문장 지시의 갈래 — 값을 바꾸라는 말은 자문이 아니라 개정, 내규 하나를 짚은 ‘일괄 변경’은 그 내규의 개정."""
import pytest


@pytest.mark.parametrize("q", ["여비규정 일비 한도 25일을 30일로", "여비규정 예비비 한도를 100분의 5에서 100분의 3으로", "여비규정에서 원장을 이사장으로 일괄 변경",
                               "여비규정 외부강의 사례금 상한을 40만원에서 30만원으로"])
def test_amend(ra, q):
    assert ra.heuristic_plan(q)["mode"] == "amend"


@pytest.mark.parametrize("q,mode", [("여비규정 일비 한도는 얼마인가요?", "advise"), ("모든 내규에서 경영지원팀을 경영관리팀으로 일괄 변경", "bulk")])
def test_others_stay(ra, q, mode):
    assert ra.heuristic_plan(q)["mode"] == mode


def test_law_impact_question_goes_to_upper(ra):
    assert ra.heuristic_plan("근로기준법 개정되면 영향받는 내규 알려줘")["mode"] == "upper"


def test_two_regs_named_says_one_at_a_time(ra, monkeypatch):
    regs = ra.all_regs()[:2]
    names = [r["title"] for r in regs]
    fake = [dict(regs[0], title="직제규정"), dict(regs[1], title="인사규정")]
    monkeypatch.setattr(ra, "all_regs", lambda: fake)
    plan = {"mode": "amend", "intent": "", "reasoning": []}
    ra._resolve_targets(plan, "직제규정과 인사규정에서 원장을 이사장으로 바꿔줘")
    assert names and plan["reg"]["title"] == "직제규정" and plan["others"] == ["인사규정"]
    assert any("이어서 따로" in x for x in plan["reasoning"])
