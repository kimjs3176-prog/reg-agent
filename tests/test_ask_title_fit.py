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


def test_question_word_is_the_title():
    assert S._ask_title_fit("채용 시 결격사유는", "결격사유", "다음에 해당하면 채용될 수 없다") == 1.4
    assert S._ask_title_fit("출산휴가는 며칠인가요", "출산휴가") == 1.4
    assert S._ask_title_fit("채용 시 결격사유는", "휴직") == 1.0


def test_spaced_and_dotted_words_are_counted():
    assert S._ask_count("산전후휴가", "산전후 휴가와 산전·후 휴가") == 2
    assert S._ask_count("시간외근무", "시간외 근무수당") == 1
    assert S._ask_count("이사", "차이 사이") == 0                 # 짧은 말은 붙여 읽지 않는다


def test_synonym_weighs_less_than_asked_word():
    assert S._ask_syn_weight("출산휴가", "출산 휴가는 며칠") == 1.0
    assert S._ask_syn_weight("청원휴가", "출산휴가는 며칠") == 0.6


def test_particle_is_not_cut_into_dictionary_word():
    assert "출산휴가" in S._int_terms("출산휴가는 며칠인가요")


def test_word_inside_another_word_is_not_counted():
    assert S._ask_count("사직원", "수탁사업 종사직원의 정원") == 0
    assert S._ask_count("사직원", "종사직원이 사직원을 낸다") == 1
