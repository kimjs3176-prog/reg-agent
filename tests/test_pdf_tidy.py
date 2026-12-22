"""PDF 공시본 본문 다듬기(alio.pdf_tidy) — 끊긴 문장·쪽 꼬리말·붙은 호목·한 줄 목차·끼어든 연혁표와, 그 위의 조문 점검."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import alio  # noqa: E402
import hwp5  # noqa: E402
import reg_agent as ra  # noqa: E402


def tidy(t, title="감사규정"):
    out = alio.pdf_tidy(t, title)
    assert alio.pdf_tidy(out, title) == out, "다시 돌려도 그대로여야 한다"
    return out


HEAD = "감사규정\n제1조(목적) 이 규정은 감사에 필요한 사항을 정한다.\n"


def test_sentence_end_cut_before_da():
    out = tidy(HEAD + "제2조(전보) ③ 3년 이내에 타부서로 전보할 수 없\n다. 다만, 그러하지 아니하다.")
    assert "전보할 수 없다. 다만, 그러하지" in out


def test_real_da_item_is_kept():
    t = HEAD + "제2조(구분) 다음과 같다.\n가. 인원\n나. 권한\n다. 책임\n"
    assert "나. 권한\n다. 책임" in tidy(t)


def test_circled_number_split_from_digit():
    out = tidy(HEAD + "제2조(교육)\n◯1 담당관은 교육한다.\n◯2담당관은 기록한다.")
    assert "① 담당관은" in out and "② 담당관은" in out


def test_glued_items_are_split_only_in_sequence():
    out = tidy(HEAD + "제2조(보고) 다음 각 호와 같다.\n1.형사책임에관련된사고2.100만원이상의현금\n3.인명사고\n")
    assert "\n1.형사책임에관련된사고\n2. 100만원이상의현금\n3.인명사고" in out
    out = tidy(HEAD + "제2조(정의)\n가. 규정: 중요한 것나.세칙:위임한 것\n다. 예규: 처리 방법\n")
    assert "중요한 것\n나.세칙:위임한 것\n다. 예규" in out
    # “제2호.”·“별표 2.” 같은 인용이나 다음 번호가 없는 줄은 가르지 않는다
    keep = "1. 별표2.나머지는 따로 정한다\n2. 그 밖의 사항"
    assert keep in tidy(HEAD + "제2조(기타)\n" + keep)


def test_glued_items_in_corner_brackets():
    out = tidy(HEAD + "제2조(규정) 다음 규정이다.\n가.｢이사회규정｣나.｢직제규정｣다.｢인사규정｣라.삭제\n마.｢급여규정｣\n")
    assert "가.｢이사회규정｣\n나.｢직제규정｣\n다.｢인사규정｣\n라.삭제\n마." in out


def test_roman_page_foot_inside_sentence():
    t = HEAD + ("제2조(교육) ① 강사는 분야별 양성과정을 수료하감사규정Ⅸ-1 - 2 -여야 한다.\n감사규정Ⅸ-1 - 3 -\n"
                "② 끝.\n")
    out = tidy(t)
    assert "수료하여야 한다." in out and "Ⅸ" not in out


def test_paren_title_foot():
    t = "(감사규정)\n" + HEAD + "제2조(직종) ① 원장이 따로 정한(감사규정)\n다.\n② 둘째 항이다.(감사규정)\n(감사규정)\n"
    out = tidy(t)
    assert "따로 정한다." in out and "(감사규정)" not in out
    once = HEAD + "제2조(인용) 이를 따른다(감사규정)\n"
    assert "(감사규정)" in tidy(once)


def test_glued_toc_does_not_hide_body():
    t = ("이사회규정\n이사회규정제1 조 목적 제2 조 적용범위제3 조 구성제4 조의2 의장\n부칙\n"
         "제1조(목적) 이 규정은 이사회의 구성을 정한다.\n제2조(적용범위) 이 규정을 따른다.\n부칙\n이 규정은 공포한 날부터 시행한다.")
    p = ra.parse_text(tidy(t, "202. 이사회규정"))
    assert [a["no"] for a in p["articles"]] == ["1", "2"]
    assert "공포한 날" in p["addenda"]


def test_revision_table_lifted_out_of_article():
    t = ("이사회규정\n제1조(목적) 목적이다.\n제2조(의결) 다음 각 호를 의결한다.\n1. 결산\n2. 관계가 악화되는 이사회 규정제 정 1972.11. 1.\n"
         "제8차개정 1993. 4.10.\n(전부개정) 제9차개정 2016.10.28.\n제10차개정 2026.10. 9.경우의 처리\n3. 임원의 보수\n")
    out = tidy(t, "202. 이사회규정")
    body = out[out.index("제1조"):]
    assert "차개정" not in body and "2. 관계가 악화되는 경우의 처리\n3. 임원의 보수" in body
    assert "제10차개정 2026.10. 9." in out[:out.index("제1조")]


def test_letter_spaced_title_does_not_split_words():
    out = tidy("차 량 관 리 규 정\n제1조(목적) 차 량 관 리 담당 부서장이 관장한다.", "차량관리규정")
    assert "차량관리 담당" in out
    assert not hwp5.pdf_gap_keys("차 량 관 리 규 정")


def test_unreadable_articles_warn():
    assert "조문 글자를 읽지 못해" in alio.src_warn("임원추천위원회운영규정\nㆍ\n\nㆍㆍ\n\nㆍ ㆍ\n구분 요건자 격\n")
    assert alio.src_warn("감염관리지침\n손 위생을 철저히 한다.") == ""


def _codes(text, title="시험규정"):
    p = ra.parse_text(text)
    return [(i["code"], i["level"], i["no"], i["msg"]) for i in ra.lint_articles(p["articles"], p["addenda"], p["appendix"], title)
            if i["level"] != "info"]


def test_range_deleted_articles():
    t = ("제1조(목적) 목적이다.\n제2조(08.7.30.삭제) 제 3 조 및 제 4 조 (95.3.25.삭제)\n"
         "제 5 조 (81.3.5.개정)(86.1.1.삭제) 제 6 조 내지 제 8 조 (86.1.1.삭제)\n제9조(기간) 제3조 내지 제5조를 삭제한다.\n부칙\n시행한다.")
    arts = ra.parse_text(t)["articles"]
    assert [a["no"] for a in arts] == [str(n) for n in range(1, 10)]
    assert [a["deleted"] for a in arts] == [False] + [True] * 7 + [False]
    assert not [c for c in _codes(t) if c[0] in ("gap", "empty", "title")]


def test_mok_check_counts_glued_marks_and_still_finds_errors():
    ok = "제1조(정의) 뜻은 다음과 같다.\n1. 연봉\n가.“기준연봉”이란 가다.\n나. 직무급\n1의2. 수당\n가. 갑\n나. 을\n부칙\n시행한다."
    assert not [c for c in _codes(ok) if c[0] == "mok"]
    bad = "제1조(정의) 뜻은 다음과 같다.\n1. 연봉\n가.갑\n다. 병\n부칙\n시행한다."
    assert [c for c in _codes(bad) if c[0] == "mok"]
    wrap = "제1조(가격) 다음과 같다.\n1. 조사하여 공표한 가\n격. 다만, 그러하지 아니하다.\n부칙\n시행한다."
    assert not [c for c in _codes(wrap) if c[0] == "mok"]


def test_missing_first_hang_is_named():
    got = [c for c in _codes("제1조(준칙) 지킨다.\n② 퇴직자는 반납한다.\n부칙\n시행한다.") if c[0] == "hang"]
    assert got and got[0][1] == "warn" and "①이 없습니다" in got[0][3]
    got = [c for c in _codes("제1조(준칙) ① 지킨다.\n③ 퇴직자는 반납한다.\n부칙\n시행한다.") if c[0] == "hang"]
    assert got and got[0][1] == "error"


def test_numbered_title_matches_citation():
    assert ra._nk("302. 직제규정시행세칙") == ra._nk("직제규정 시행세칙")
    assert ra._nk("2026년 운영지침") == "2026년운영지침"


def test_running_name_inside_sentence():
    f = lambda s: alio.pdf_drop_inline_name(s, "복무규정")
    assert f("청원휴가를 줄(복무규정) 수 있다.") == "청원휴가를 줄 수 있다."
    assert f("기존 소(복무규정) 속업체") == "기존 소속업체"
    assert f("(19.3.11.신설)(복무규정) 12. 이 규정은") == "(19.3.11.신설) 12. 이 규정은"
    assert f("준용한다.(복무규정) - 4 -\n제6장") == "준용한다.\n제6장"
    assert f("이 규정(복무규정)을 따른다") == "이 규정(복무규정)을 따른다"       # 본문이 적은 이름은 둔다
