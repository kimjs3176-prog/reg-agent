"""별표·별지 이름 — 이름이 머리 아랫줄에 있거나, 개정 표기가 길게 이어지거나, 옮긴 내력이 먼저 나오는 공시본."""
import os

import pytest

import reg_attach as att


@pytest.fixture
def read(tmp_path, monkeypatch):
    monkeypatch.setattr(att, "REG_DIR", str(tmp_path))

    def go(*lines):
        d = tmp_path / f"r{len(os.listdir(tmp_path))}"
        d.mkdir()
        (d / "index.html").write_text("".join(f"<p>{x}</p>\n" for x in lines), encoding="utf-8")
        return att.attachments(d.name)
    return go


def test_title_and_basis_on_next_line(read):
    x = read("[별표 1] &lt;개정 2018.11.26.&gt;", "경력인정기준표(제15조제1항 관련)", "구 분", "경력인정비율")["별표"]["1"]
    assert (x["title"], x["basis"]) == ("경력인정기준표", "제15조제1항 관련")
    x = read("[별표 2]", "국외여비 지급표", "(제16조제1항관련)", "구 분 일비")["별표"]["2"]
    assert (x["title"], x["basis"]) == ("국외여비 지급표", "제16조제1항관련")


def test_revision_dates_over_many_lines(read):
    x = read("[별표 1] &lt;개정 2010.12.28. 2011.7.26,", "2017.12.26., 2018.2.8.,", "2025.6.30., 2026.1.2.&gt;",
             "공단의 기구(제6조와 관련)", "1. 본사")["별표"]["1"]
    assert x["title"] == "공단의 기구" and x["revision"].endswith("2026.1.2.>") and not x["text"].startswith("2017")
    x = read("[별표 1] (’95.7.13.,", "09.7.8., 23.1.5. 개정) 여비지급구분표(제2조의2 관련)", "1호 원장")["별표"]["1"]
    assert x["title"] == "여비지급구분표"
    x = read("[별표 3] &lt;개정 2020.1.1.,", "10 20 30", "표 내용")["별표"]["3"]           # 닫히지 않으면 표의 숫자를 삼키지 않는다
    assert "10 20 30" in x["text"]


def test_moved_note_and_table_labels_are_not_titles(read):
    x = read("[별지 제11호서식]", "[별지제5호서식에서이동,종전 별지제11호서식은 별지제17호서식으로 이동&lt;2018.7.20.&gt;]",
             "외부강의등신고서", "접수번호 접수일자")["별지"]["11"]
    assert x["title"] == "외부강의등신고서"
    x = read("[별지 제2호서식]", "접수번호 : 0000-00", "괴롭힘 접수 신청서")["별지"]["2"]
    assert x["title"] == "괴롭힘 접수 신청서"
    assert read("[별지 제3호서식]", "접수증", "제 호")["별지"]["3"]["title"] == "접수증"


def test_two_digit_year_deletion(read):
    for s in ("[별표1] 삭제(’09.9.20)", "[별표1]삭제(‘09.9.20)"):
        x = read(s, "다른 글")["별표"]["1"]
        assert x["deleted"] and x["deleted_on"] == "2009.9.20", s
    assert not read("[별지 제1호 서식] 개인정보 삭제 요청서", "성명")["별지"]["1"]["deleted"]
