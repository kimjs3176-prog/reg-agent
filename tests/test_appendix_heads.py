"""별표·별지 머리의 여러 꼴 — 둥근 괄호·띄어 쓴 “별 표”·줄로 갈린 머리를 놓치면 에이전트가 별표를 하나도 모른다."""
import pytest

import reg_agent as R

BODY = "제1조(목적) 이 규정은 여비를 정함을 목적으로 한다.\n제2조(지급) 국내여비는 별표 1에 따라 지급한다.\n"
ADD = "부 칙 <2020. 1. 1.>\n이 규정은 2020년 1월 1일부터 시행한다.\n"


@pytest.mark.parametrize("head,ids", [
    ("(별표 1) <개정 ’15. 2. 13.>\n국내여비지급표\n일비 | 25,000\n(별지 제1호 서식) 삭제 <’20. 1. 1.>\n(별지 제2호서식)\n신청서", ["별표 1", "별지 제1호 서식", "별지 제2호서식"]),
    ("[별 표 1](88.11.10., 95.7.13.)\n국내여비지급표\n[별 표 2]\n운임표", ["별표 1", "별표 2"]),
    ("[별표\n1]\n국내여비지급표\n[별표\n2]\n운임표", ["별표 1", "별표 2"]),
    ("별지 제1호 서식 <신설> <개정 : ’20.1.1.>\n신청서", None),
    ("(별표 1) 공무직근로자 정원표\n합계 | 3\n(별표 2) 직종 및 직위", ["별표 1", "별표 2"]),
    ("(별지 제1호서식)------판돌림\n신청서", ["별지 제1호서식"]),
    ("[별표 1] <개정 2020. 1. 1.>\n국내여비지급표", ["별표 1"]),
])
@pytest.mark.parametrize("add", ["", ADD])
def test_heads(head, ids, add):
    p = R.parse_text(BODY + add + head)
    assert [a["no"] for a in p["articles"]] == ["1", "2"]
    assert p["articles"][1]["body"] == "국내여비는 별표 1에 따라 지급한다."
    assert p["appendix"]
    if ids:
        assert [b["id"] for b in R.split_appendix(p["appendix"])] == ids


def test_parenthesised_citation_in_body_is_not_a_head():
    """본문 줄 머리의 “(별표 1)”은 뒤에 조나 부칙이 이어지면 별표가 아니다."""
    p = R.parse_text(BODY + "지급표는 다음과 같다\n(별표 1)\n제3조(정산) 여비는 1주일 이내에 정산한다.\n(별지 제1호 서식)\n" + ADD)
    assert [a["no"] for a in p["articles"]] == ["1", "2", "3"] and not p["appendix"] and "2020년 1월 1일" in p["addenda"]
