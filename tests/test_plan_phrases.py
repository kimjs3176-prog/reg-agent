"""한 문장 지시의 갈래 — 값을 바꾸라는 말은 자문이 아니라 개정, 내규 하나를 짚은 ‘일괄 변경’은 그 내규의 개정."""
import pytest


@pytest.mark.parametrize("q", ["여비규정 일비 한도 25일을 30일로", "여비규정 예비비 한도를 100분의 5에서 100분의 3으로", "여비규정에서 원장을 이사장으로 일괄 변경",
                               "여비규정 외부강의 사례금 상한을 40만원에서 30만원으로"])
def test_amend(ra, q):
    assert ra.heuristic_plan(q)["mode"] == "amend"


@pytest.mark.parametrize("q,mode", [("여비규정 일비 한도는 얼마인가요?", "advise"), ("모든 내규에서 경영지원팀을 경영관리팀으로 일괄 변경", "bulk")])
def test_others_stay(ra, q, mode):
    assert ra.heuristic_plan(q)["mode"] == mode
