"""한글 PDF(Hancom) 양쪽 정렬 본문 — 공백 문자 없이 글자 위치만 띄운 것을 layout 추출의 낱말 사이로 되살린다.
(운영: 한국마사회 경마시행규정 '제재에관한사항을심의.의결하기위하여상벌위원회를설치한다')"""
import hwp5


TEXT = ("제154조(상벌위원회) ① 경주마 관계자의 제재\n"
        "에관한사항을심의․의결하기위하여상벌위\n"
        "원회를설치한다.\n"
        "② 제1항에 따른 상벌위원회의 조직과 운영에\n"
        "관한사항은회장이따로정한다.")
# layout 추출: 띄어쓰기는 맞지만 왼쪽 단과 한 줄에 섞인다(넓은 빈칸이 단 사이)
REF = (" 매소의  고객안내, 서비스        제154조(상벌위원회)  ①  경주마 관계자의   제재\n"
       " 리, 민원처리  및 장내질서유지에    관한 업무를       에 관한  사항을 심의․의결하기    위하여  상벌위\n"
       " 대신 처리한다.                    원회를  설치한다.\n"
       " 제145조(전산위원)  전산위원은        ② 제1항에  따른  상벌위원회의   조직과  운영에\n"
       " 다른 줄                           관한  사항은  회장이  따로 정한다.")


def test_respace_restores_word_gaps_without_mixing_columns():
    out = hwp5.pdf_respace(TEXT, REF)
    assert out.split("\n") == [
        "제154조(상벌위원회) ① 경주마 관계자의 제재",
        "에 관한 사항을 심의․의결하기 위하여 상벌위",
        "원회를 설치한다.",
        "② 제1항에 따른 상벌위원회의 조직과 운영에",
        "관한 사항은 회장이 따로 정한다.",
    ]


def test_space_starved_only_when_spaces_are_rare():
    assert hwp5._space_starved("에관한사항을심의의결하기위하여상벌위원회를설치한다" * 3)
    assert not hwp5._space_starved("제1항에 따른 상벌위원회의 조직과 운영에 관한 사항은 회장이 따로 정한다. " * 3)
    assert not hwp5._space_starved("짧은글")


def test_respace_leaves_text_alone_without_reference():
    assert hwp5.pdf_respace(TEXT, "") == TEXT


def test_old_pdf_items_are_reconverted_once():
    import naegyu_orgs as O
    starved = {"entry": {"orig_ext": ".pdf"}, "text": "에관한사항을심의의결하기위하여상벌위원회를설치한다" * 3}
    assert O._stale_pdf(starved)
    assert not O._stale_pdf({**starved, "entry": {"orig_ext": ".pdf", "sp": 1}})     # 새 추출기로 뽑은 것
    assert not O._stale_pdf({**starved, "entry": {"orig_ext": ".hwp"}})
    assert not O._stale_pdf({"entry": {"orig_ext": ".pdf"}, "text": "제1항에 따른 상벌위원회의 조직과 운영에 " * 5})


def test_line_joins_use_word_gaps():
    """줄 폭에서 끊긴 자리 — 다른 곳에서 낱말 사이였거나 조사·어미로 끝나면 띄우고, 낱말 중간이면 붙인다."""
    import alio
    keys = hwp5.pdf_gap_keys("조직과 운영에 관한 사항")
    m = alio.JOIN_MARK
    t = alio.pdf_reflow("경마시행규정\n② 상벌위원회의 조직과 운영에\n관한 사항은 회장이 따로 정한다.\n③ 면허시험을\n합격한 사람은 상벌위\n원회에 알린다.", m)
    assert hwp5.pdf_resolve_joins(t, keys, m).replace(m, "").split("\n")[1:] == [
        "② 상벌위원회의 조직과 운영에 관한 사항은 회장이 따로 정한다.",
        "③ 면허시험을 합격한 사람은 상벌위원회에 알린다.",
    ]
    assert alio.pdf_reflow("제목\n운영에\n관한") == "제목\n운영에관한"             # 표시 없이 부르면 예전 그대로


def test_partly_scrambled_heads_mid_line():
    """한/글 인쇄 PDF 에서 일부 조 머리만 흐트러지고 줄 가운데 끼인 글(국립농업박물관 「감사규정」 — 제1조가 사라졌다)."""
    import alio
    t = "\n".join([
        "감사규정", "제 장 총 칙 1제 조 목적1 ( ) 이 규정은 감사업무를 정한다.",
        "제2조(적용범위) 이 규정에 따른다.", "제3조(감사의 대상) 감사의 대상은 다음과 같다. 사항 5. ( “ ” ) 제 조 감사의 종류4 ( ) 감사는 구분한다.",
        "제5조(감사방법) 감사는 실시한다 .", "제 장 직무기준2제 조 독립의 원칙6 ( ) 감사는 독립성을 유지한다.",
        "제 조 감사결과 통보7 ( ㆍ조치) ① 감사는 요구할 수 있다.",
    ])
    u = alio.pdf_unscramble(t)
    for h in ("제1장 총칙", "제1조(목적) 이 규정은", "제4조(감사의 종류) 감사는", "제2장 직무기준", "제6조(독립의 원칙)", "제7조(감사결과 통보ㆍ조치)"):
        assert h in u, h
    assert "제2조(적용범위) 이 규정에 따른다." in u
