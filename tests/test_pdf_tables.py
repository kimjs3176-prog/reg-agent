"""PDF 별표의 표를 표로 읽기(pdf_tables)와, 연혁을 한 묶음(zip)에 모두 넣어 올린 기관의 현행본·이전 판 고르기."""
import io
import zipfile

import alio
import naegyu_orgs as O


def _pdf(cells, lines, size=(300, 300)):
    """글 [(x, y, 글)]과 선 [(x0, y0, x1, y1)]만 있는 한 쪽짜리 PDF."""
    ops = [f"{a} {b} m {c} {d} l S" for a, b, c, d in lines] + [f"BT /F1 10 Tf 1 0 0 1 {x} {y} Tm ({t}) Tj ET" for x, y, t in cells]
    body = "\n".join(ops).encode("latin-1")
    objs = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 %d %d]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>" % size,
            b"<</Length %d>>stream\n%s\nendstream" % (len(body), body), b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, off = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        off.append(len(out))
        out += b"%d 0 obj%s endobj\n" % (i, o)
    x = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in off)
    return out + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % x


def _page(raw):
    from pypdf import PdfReader
    import pdf_tables
    t: list = []
    return pdf_tables.page_text(PdfReader(io.BytesIO(raw)).pages[0], t), t


GRID = [(50, y, 250, y) for y in (200, 180, 160, 140)] + [(150, 140, 150, 200)]       # 양옆 선이 없는 표(관공서 서식)
CELLS = [(60, 185, "step"), (160, 185, "won"), (60, 165, "1"), (160, 165, "58,477,000"), (60, 145, "2"), (160, 145, "59,876,000")]


def test_table_cells_keep_amount_and_next_number_apart():
    text, t = _page(_pdf([(50, 230, "before")] + CELLS + [(50, 100, "after")], GRID))
    assert [[c["t"] for c in r] for r in t[0]] == [["step", "won"], ["1", "58,477,000"], ["2", "59,876,000"]]
    assert text.index("before") < text.index("[[표#0]]") < text.index("after") and "58,477" not in text


def test_merged_cell_and_clip_paths():
    lines = [(50, 200, 250, 200), (150, 180, 250, 180), (50, 160, 250, 160), (150, 160, 150, 200), (50, 140, 250, 140), (150, 140, 150, 160)]
    _, t = _page(_pdf([(60, 175, "A"), (160, 185, "b"), (160, 165, "c"), (60, 145, "D"), (160, 145, "e")], lines))
    assert [[(c["t"], c["rs"]) for c in r] for r in t[0]] == [[("A", 2), ("b", 1)], [("c", 1)], [("D", 1), ("e", 1)]]


def test_row_texts_keep_columns_aligned():
    import pdf_tables
    c = lambda t, cs=1, rs=1: {"t": t, "cs": cs, "rs": rs}
    rows = [[c("구 분", 2), c("S"), c("E")], [c("경영평가", rs=2), c("지급률"), c("53.6"), c("0", rs=2)], [c("차등폭"), c("13.6")]]
    assert pdf_tables.row_texts(rows) == ["구 분 |  | S | E", "경영평가 | 지급률 | 53.6 | 0", "경영평가 | 차등폭 | 13.6 | 0"]


def test_dotted_row_line_and_table_inside_frame():
    frame = [(20, 280, 280, 280), (20, 260, 280, 260), (20, 20, 280, 20), (20, 20, 20, 280), (280, 20, 280, 280)]     # 제목 칸 + 본문 칸
    dots = [(50 + i * 2, 160, 50.6 + i * 2, 160) for i in range(100)]
    lines = [ln for ln in GRID if ln[1] != 160] + dots + frame
    text, t = _page(_pdf([(30, 265, "title"), (50, 230, "before")] + CELLS, lines))
    assert [[c["t"] for c in r] for r in t[0]] == [["step", "won"], ["1", "58,477,000"], ["2", "59,876,000"]]
    assert "title" in text and "before" in text


def test_box_or_plain_text_is_not_a_table():
    for lines in ([], [(50, 200, 250, 200), (50, 100, 250, 100), (50, 100, 50, 200), (250, 100, 250, 200)]):
        text, t = _page(_pdf(CELLS, lines))
        assert not t and "58,477,000" in text


def test_blocks_survive_line_joining():
    import pdf_tables
    b = pdf_tables.blocks("(단위: 원) [[표#0]] ※ 1급의 경우", [[[{"t": "1", "cs": 1, "rs": 1}]]])
    assert [x["type"] for x in b] == ["p", "table", "p"] and b[0]["text"] == "(단위: 원)" and b[2]["text"] == "※ 1급의 경우"
    assert not pdf_tables.complete("표가 사라짐", [[]])


def _zip(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, d in files:
            z.writestr(n, d)
    return b.getvalue()


def test_zip_with_all_versions_picks_latest_not_largest():
    raw = _zip([("연봉제 운영규칙(2020년 2월 27일 일부개정).pdf", b"x" * 900), ("연봉제 운영규칙(2026년 12월 24일 일부개정).pdf", b"new"),
                ("연봉제 운영규칙(2024.12.30. 일부개정).pdf", b"y" * 50), ("연봉제 운영규칙 신구대비표(2026년 12월 24일).pdf", b"z" * 2000)])
    assert alio.unzip_rule("a.zip", raw)[1] == b"new"
    assert alio.zip_older("a.zip", raw) == ["연봉제 운영규칙(2024.12.30. 일부개정).pdf", "연봉제 운영규칙(2020년 2월 27일 일부개정).pdf"]
    assert alio.unzip_rule("a.zip", raw, alio.zip_older("a.zip", raw)[1])[1] == b"x" * 900


def test_zip_of_different_rules_keeps_largest():
    raw = _zip([("인사규정(2020년 1월 1일 개정).hwp", b"x" * 900), ("보수규정(2026년 1월 1일 개정).hwp", b"y")])
    assert alio.unzip_rule("a.zip", raw)[1] == b"x" * 900 and alio.zip_older("a.zip", raw) == []


def test_prev_list_names_zip_members():
    v = O._prev_list(alio, [{"fileNo": "7", "fileName": "a.zip"}], {"fileNo": "7", "fileName": "a.zip"}, ["연봉제(2024년 12월 30일 일부개정).pdf"])
    assert v == [{"fileNo": "7", "fileName": "연봉제(2024년 12월 30일 일부개정).pdf", "label": "2024년 12월 30일 일부개정", "member": "연봉제(2024년 12월 30일 일부개정).pdf"}]


def test_old_conversions_are_refreshed_once():
    it = lambda ext, text, **e: {"entry": {"orig_ext": ext, **e}, "text": text}
    assert O._stale_ptable(it(".pdf", "제1조\n[별표 1] 급여표\n1 2")) and O._stale_ptable(it(".zip", "제1조"))
    assert O._stale_ptable(it(".pdf", "지급률 > 구분 S등급 A등급 B등급")) and not O._stale_ptable(it(".pdf", "제3조(구분) 직원은 다음과 같이 구분한다."))
    assert not O._stale_ptable(it(".pdf", "제1조 별표 1에 따른다")) and not O._stale_ptable(it(".zip", "x", pt=O.PT_V)) and not O._stale_ptable(it(".hwp", "[별표 1]"))


def test_short_cells_beat_body_wrap_rule():
    """본문 규칙(.rulefmt * {text-wrap:pretty})이 짧은 칸의 한 줄 지정을 덮으면 '지급률(%)'이 글자마다 쪼개진다."""
    import pathlib
    html = (pathlib.Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
    assert ".rf-table td.sc{white-space:nowrap!important;text-wrap-mode:nowrap!important;}" in html
