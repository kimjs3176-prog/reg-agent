"""“어떻게 개정하나요?”는 개정 지시가 아니라 묻는 말이다."""
import pytest
import reg_agent as ra


@pytest.mark.parametrize("q", ["여비 규정 어떻게 개정하나요", "내규 개정 절차 알려줘", "규정은 어떻게 고치나요?", "내규 제정 방법이 궁금해"])
def test_howto_is_question(q):
    assert ra.heuristic_plan(q)["mode"] == "advise"


@pytest.mark.parametrize("q", ["여비규정 제5조 개정해줘", "개정 절차에 맞게 여비규정 제5조를 고쳐줘",
                               "복무요령에서 숙박비 한도를 2만원에서 3만원으로", "숙박비 한도 2만원 → 3만원"])
def test_edit_stays(q):
    assert ra.heuristic_plan(q)["mode"] == "amend"


@pytest.mark.parametrize("q", ["숙박비 한도가 2만원에서 3만원으로 올랐나요?", "휴가 한도가 얼마야"])
def test_question_stays(q):
    assert ra.heuristic_plan(q)["mode"] == "advise"
