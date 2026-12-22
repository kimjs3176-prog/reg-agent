"""구형 HWP(5.0) 본문의 표를 표로 읽는다 — 칸마다 한 줄로 풀리지 않게."""
import io
import struct
import zipfile

import pytest

import alio
import hwp5
import naegyu_orgs as O
import reg_import

TBL = struct.pack("<H4s8xH", 11, b" lbt", 11)[:16]


def rec(tag, level, data=b""):
    return struct.pack("<I", tag | level << 10 | len(data) << 20) + data


def para(level, text, ctrl=b""):
    raw = b"".join(TBL if c == "\0" else c.encode("utf-16-le") for c in text) + b"\r\0"
    return rec(66, level, b"\0" * 22) + rec(67, level + 1, raw) + ctrl


def cell(level, col, row, lines, cs=1, rs=1, inner=b""):
    return rec(72, level, struct.pack("<HHI4H", len(lines), 0, 0, col, row, cs, rs)) + b"".join(para(level, x) for x in lines) + inner


def table(level, cells, caption=b""):
    return rec(71, level, b" lbt" + b"\0" * 20) + caption + rec(77, level + 1, b"\0" * 20) + b"".join(cells)


@pytest.fixture
def blocks(monkeypatch):
    def run(data):
        monkeypatch.setattr(hwp5, "_sections", lambda raw: [data])
        return hwp5.hwp_blocks(b"")
    return run


def fare():
    c = lambda *a, **k: cell(2, *a, **k)        # noqa: E731
    return table(1, [c(0, 0, ["구분"], rs=2), c(1, 0, ["운임"], cs=2), c(1, 1, ["항공임"]), c(2, 1, ["철도임"]),
                     c(0, 2, ["직원"]), c(1, 2, ["실제비용"]), c(2, 2, ["실제비용", "(KTX 일반실)"])])


def test_table_rows_and_spans(blocks):
    bs = blocks(para(0, "[별표 1]") + para(0, "\0", fare()) + para(0, "비고) 1. 끝"))
    assert [b["type"] for b in bs] == ["p", "table", "p"]
    assert [[(c["t"], c["cs"], c["rs"]) for c in r] for r in bs[1]["rows"]] == [
        [("구분", 1, 2), ("운임", 2, 1)], [("항공임", 1, 1), ("철도임", 1, 1)],
        [("직원", 1, 1), ("실제비용", 1, 1), ("실제비용 (KTX 일반실)", 1, 1)]]
    assert "직원 | 실제비용 | 실제비용 (KTX 일반실)" in hwp5.hwp_text(b"")
    html = reg_import._blocks_to_view_html("여비", {}, bs)
    assert 'rowspan="2"' in html and "실제비용<br>(KTX 일반실)" in html


def test_text_around_table_keeps_order(blocks):
    bs = blocks(para(0, "앞 글\0뒤 글", fare()))
    assert [b.get("text", "표") for b in bs] == ["앞 글", "표", "뒤 글"]


def test_frame_table_becomes_paragraphs(blocks):
    """조문을 통째로 담은 틀(칸 하나)은 표가 아니라 문단으로."""
    box = table(1, [cell(2, 0, 0, ["제1조(목적) 이 규정은 …", "제2조(정의) …"])])
    assert [b["text"] for b in blocks(para(0, "\0", box))] == ["제1조(목적) 이 규정은 …", "제2조(정의) …"]


def test_nested_table_and_caption(blocks):
    inner = para(2, "\0", rec(71, 3, b" lbt" + b"\0" * 20) + rec(77, 4, b"\0" * 20)
                 + cell(4, 0, 0, ["가"]) + cell(4, 1, 0, ["나"]) + cell(4, 0, 1, ["1"]) + cell(4, 1, 1, ["2"]))
    t = table(1, [cell(2, 0, 0, ["왼쪽"]), cell(2, 1, 0, ["오른쪽"], inner=inner)],
              caption=rec(72, 2, b"\0" * 16) + para(2, "표 이름"))
    bs = blocks(para(0, "\0", t))
    assert bs[0]["text"] == "표 이름"
    right = bs[1]["rows"][0][1]
    assert [b["type"] for b in right["blocks"]] == ["p", "table"]
    text = reg_import._blocks_to_text(bs)
    assert "가 | 나" in text and "1 | 2" in text


def test_header_footer_skipped_and_broken_levels(blocks):
    bs = blocks(para(0, "본문") + rec(67, 5, "홀로".encode("utf-16-le")) + para(0, "끝", rec(71, 1, b"daeh") + para(2, "머리말")))
    assert [b["text"] for b in bs] == ["본문", "홀로", "끝"]


# ── 옛 변환본 다시 받기 ─────────────────────────────────────────────────────────────
FLAT = "제1조(목적) 이 규정은 여비를 정한다.\n[별표 1]\n" + "\n".join(["구분", "운임", "일비", "숙박비", "식비", "임원", "실비", "25,000", "직원",
                                                            "실비", "20,000", "실비", "25,000"])


@pytest.mark.parametrize("entry,want", [({"orig_ext": ".hwp"}, True), ({"orig_ext": ".zip"}, True), ({"orig_ext": ".hwp", "tb": 1}, False),
                                        ({"orig_ext": ".hwpx"}, False), ({"orig_ext": ".pdf"}, False)])
def test_stale_table(entry, want):
    assert O._stale_table({"entry": entry, "text": FLAT}) is want


def test_stale_table_ignores_plain_articles():
    t = "\n".join(f"{i}. 짧은 호" for i in range(1, 30)) + "\n" + "\n".join(f"제{i}조(삭제)" for i in range(1, 30))
    assert not O._stale_table({"entry": {"orig_ext": ".hwp"}, "text": t})


def test_stale_is_stashed(tmp_path, monkeypatch):
    monkeypatch.setattr(O, "ORG_ROOT", str(tmp_path))
    it = {"entry": {"orig_ext": ".hwp", "alio_idx": "7", "alio_mod": "2026"}, "html": "<p>x</p>", "text": FLAT}
    assert O._stale("C0001", it)
    assert O._read_json(O._stash_path("C0001", "7:2026"))["text"] == FLAT


# ── 묶음(zip) ──────────────────────────────────────────────────────────────────────
def test_unzip_rule_picks_body():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("인사규정.hwp", b"x" * 50)
        z.writestr("인사규정 신구대비표.hwp", b"y" * 500)
    n, raw = alio.unzip_rule("인사규정.zip", b.getvalue())
    assert (n, raw) == ("인사규정.hwp", b"x" * 50)
    assert alio.unzip_rule("a.pdf", b"%PDF-1.4") == ("a.pdf", b"%PDF-1.4")
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("사진.jpg", b"x")
    with pytest.raises(alio.AlioError):
        alio.unzip_rule("a.zip", b.getvalue())
