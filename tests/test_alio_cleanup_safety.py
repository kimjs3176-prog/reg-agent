"""원문 다듬기가 본문을 지우지 않는다(코드 점검): 목차 떼기·쪽 꼬리말·쪽머리·엇갈린 글 고치기."""
import time

import alio as A


def test_pdf_drop_toc_keeps_body_with_lenticular_brackets():
    t = ("인사규정\n제1조【목적】 이 규정은 인사를 정한다.\n제2조【정의】 이 규정에서 쓰는 말은 다음과 같다.\n"
         "제3조【적용】 이 규정은 직원에게 적용한다.\n부칙\n제1조(시행일) 이 규정은 공포한 날부터 시행한다.")
    assert A.pdf_drop_toc(t) == t


def test_running_foot_keeps_amendment_numbers():
    t = "부칙 <제2023-15호, 2023.3.1.>\n이 규정은 시행한다.\n부칙 <제2023-27호, 2023.7.1.>\n이 규정은 시행한다."
    assert A.pdf_drop_running_foot(t) == t


def test_toc_block_stops_at_body_heading():
    t = ("인사규정\n목 차\n제1조(목적)\n제2조(정의)\n제3조(적용)\n제1조(목적)\n이 규정은 인사를 정한다.\n"
         "제2조(정의)\n이 규정에서 쓰는 말은 다음과 같다.")
    assert A.drop_toc_block(t) == ("인사규정\n제1조(목적)\n이 규정은 인사를 정한다.\n제2조(정의)\n"
                                   "이 규정에서 쓰는 말은 다음과 같다.")
    h = ("<p>인사규정</p><p>목 차</p><p>제1조(목적)</p><p>제2조(정의)</p><p>제3조(적용)</p>"
         "<p>제1조(목적)</p><p>이 규정은 정한다.</p>")
    assert A.html_drop_toc(h) == "<p>인사규정</p><p>제1조(목적)</p><p>이 규정은 정한다.</p>"


def test_two_digit_title_number_keeps_references():
    t = "별표 10-1에 따른다. 제10-2호 서식\n10-3\n다음"
    assert A.pdf_drop_running_heads(t, "10. 인사규정") == "별표 10-1에 따른다. 제10-2호 서식\n다음"
    assert A.pdf_drop_running_heads("지여비규정611-7급한다", "611. 여비규정") == "지급한다"


def test_unscramble_long_spaces_is_fast():
    t0 = time.time()
    A.pdf_unscramble("가" + " " * 100000 + "나")
    assert time.time() - t0 < 2
