"""PDF 쪽머리·쪽번호 떼기, 글자 위치로 띄어쓰기 되살리기, 표 칸 안에서 끊긴 낱말 잇기(pdf_tables)."""
import io

import naegyu_orgs as O
import pdf_tables as P


def _pdf(pages):
    """쪽마다 [(x, y, 글)] — 영문·숫자만."""
    n = len(pages)
    objs = [b"<</Type/Catalog/Pages 2 0 R>>",
            b"<</Type/Pages/Kids[%s]/Count %d>>" % (b" ".join(b"%d 0 R" % (4 + 2 * i) for i in range(n)), n),
            b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    for i, cells in enumerate(pages):
        body = "\n".join(f"BT /F1 10 Tf 1 0 0 1 {x} {y} Tm ({t}) Tj ET" for x, y, t in cells).encode()
        objs += [b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 600 840]/Contents %d 0 R/Resources<</Font<</F1 3 0 R>>>>>>" % (5 + 2 * i),
                 b"<</Length %d>>stream\n%s\nendstream" % (len(body), body)]
    out, off = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        off.append(len(out))
        out += b"%d 0 obj%s endobj\n" % (i, o)
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in off)
    return out + b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, x)


def _text(pages):
    import hwp5
    return hwp5.pdf_text_ref(_pdf(pages), tables=[])[0]


def test_running_head_and_page_number_leave_the_sentence_whole():
    pages = [[(70, 790, "Pay Rule"), (280, 44, f"- {i} -"), (80, 740, f"body {i} starts"), (80, 400, "middle"), (80, 90, f"body {i} goes on")] for i in range(1, 5)]
    t = _text(pages)
    assert "Pay Rule" not in t and "- 2 -" not in t
    assert all(f"body {i} starts" in t and f"body {i} goes on" in t for i in range(1, 5))


def test_repeated_body_lines_are_kept():
    """쪽마다 같은 말로 시작해도 본문에 붙어 있으면(표 머리 등) 지우지 않는다. 본문 속 “- 2 -”도 남긴다."""
    pages = [[(80, 780, "Name Amount"), (80, 768, f"kim {i}00"), (80, 400, "- 2 -"), (80, 90, f"end {i}")] for i in range(1, 5)]
    t = _text(pages)
    assert t.count("Name Amount") == 4 and t.count("- 2 -") == 4


def test_single_page_and_numbered_forms_are_kept():
    assert "- 1 -" in _text([[(280, 44, "- 1 -"), (80, 700, "only page")]])
    pages = [[(80, 790, f"Form {i}"), (80, 700, f"text {i}")] for i in range(1, 5)]       # 번호가 다른 서식 머리는 서로 다른 줄이다
    assert all(f"Form {i}" in _text(pages) for i in range(1, 5))


def _chunks(row, y=500.0):
    p = P._Page.__new__(P._Page)
    p.chunks = [(t, x, y) for t, x in row]
    p._spaces()
    return "".join(c[0] for c in p.chunks)


def test_gap_between_words_is_read_from_positions():
    # 글자 폭 12.7: “평가대상기간”은 76.4 를 차지해 바로 붙고, ‘중’ 뒤는 17.6 을 간다(5 벌어짐)
    row = [("평가대상기간", 96.4), ("중", 172.8), ("입사하여", 190.4), ("근무일수가", 246.2), ("적다", 314.9)]
    assert _chunks(row) == "평가대상기간중 입사하여 근무일수가 적다"
    assert _chunks([("가나", 0.0), ("다라", 24.0), ("마바", 48.0)]) == "가나다라마바"              # 벌어진 곳이 없으면 그대로


def test_evenly_spread_line_is_split_into_words():
    # 글자 폭 13.2, 사이 6.3 이 줄 전체에 고르다 — 가장 촘촘한 곳만 기준으로 삼으면 벌어진 줄 모른다
    row = [("공로연수", 112.8), ("파견으로", 171.5), ("발생하는", 230.2), ("결원은", 288.8), ("채용의", 334.4), ("방법으로", 380.2), ("보충할", 439.6), ("수", 485.8), ("없음", 505.6)]
    assert _chunks(row) == "공로연수 파견으로 발생하는 결원은 채용의 방법으로 보충할 수 없음"
    assert _chunks([("국민", 0.0), ("건강보험", 26.4), ("공단", 79.2), ("은", 105.6)]) == "국민건강보험공단은"      # 벌어지지 않은 줄은 그대로


def test_page_number_close_to_paper_size_and_in_changed_margin():
    pages = [[(70, 790, "Pay Rule"), (280, 44, f"- {i} -"), (80, 700, f"body {i}"), (80, 300, "x")] for i in range(1, 5)]
    pages += [[(70, 805, "Pay Rule"), (280, 30, f"- {i} -"), (80, 34, "210mm x 297mm"), (80, 700, f"form {i}")] for i in range(5, 8)]
    t = _text(pages)
    assert not any(f"- {i} -" in t for i in range(1, 8)) and t.count("210mm x 297mm") == 3 and "Pay Rule" not in t


def test_word_broken_inside_a_cell_is_joined_only_with_evidence():
    cell = lambda t: {"t": t, "cs": 1, "rs": 1}
    tables = [[[cell(f"취소 확{P.BR}정되거나"), cell(f"경영평가{P.BR}등급")]]]
    P.join_cells("판결로 확정되거나 취소된 경우", tables)
    assert [c["t"] for c in tables[0][0]] == ["취소 확정되거나", "경영평가 등급"]


def test_old_conversions_with_page_numbers_are_renewed():
    item = lambda text, **e: {"text": text, "entry": {"orig_ext": ".pdf", **e}}
    assert O._stale_ptable(item("직무에 복귀하는 것인사규정- 2 -을 말한다."))
    assert O._stale_ptable(item("지사및소속기관으로일산병원및서울요양원을두며 운영한다."))
    assert not O._stale_ptable(item("제1조(목적) 이 규정은 2026-3-1 보수를 정한다."))
    assert not O._stale_ptable(item("것인사규정- 2 -을 말한다.", pt=O.PT_V))
