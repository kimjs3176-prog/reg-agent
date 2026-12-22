"""질문과 조 제목이 그대로 맞는 조문을 먼저 — 웹 답변과 MCP 검색이 함께 쓰는 점수(_ask_title_fit)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import naegyu_server as S  # noqa: E402

fit = S._ask_title_fit


def test_exact_title_first():
    assert fit("보수 지급일", "보수 지급일", "", "보수규정") > fit("보수 지급일", "정의", "", "보수규정") == 1.0
    assert fit("재택근무", "재택근무", "", "취업규칙") == 2.0
    assert fit("징계 종류", "징계의 종류", "", "인사규정") == 2.0
    assert fit("시간외근무 수당", "시간 외 근무수당(개정 2020.1.1.)", "", "보수규정") == 2.0


def test_regulation_name_carries_part_of_the_question():
    assert fit("보수 지급일", "지급일", "", "보수규정") == 1.8
    assert fit("보수 지급일", "지급일", "", "여비규정") == 1.0


def test_single_penalty_goes_to_penalty_article():
    body = "감봉은 1개월 이상 3개월 이하의 기간 보수의 3분의 1을 줄인다."
    assert fit("감봉 기간", "징계의 효력", body, "인사규정") == 1.8
    assert fit("감봉 기간", "징계의 효력", "견책은 훈계한다.", "인사규정") == 1.0
    assert fit("이사 해임건의", "징계의 종류", "해임", "인사규정") == 1.0


def test_subgroup_regulation_is_not_lifted():
    assert fit("승진 소요연수", "승진소요연수", "", "시간선택제근로자관리규정") == 1.0
    assert fit("시간선택제 승진소요연수", "승진소요연수", "", "시간선택제근로자관리규정") > 1.0


def test_form_words():
    assert S._ASK_FORM_Q.search("겸직 허가 신청서") and not S._ASK_FORM_Q.search("겸직 허가")
