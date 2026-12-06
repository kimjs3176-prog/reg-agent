"""PDF 공시본 맨 앞 목차·쪽머리 (운영 점검: 한국마사회 내규 116개 중 111개가 '조문 0개').

· 목차 끝의 '부칙' 줄을 부칙 머리로 잡아 본문 조문이 모두 부칙(상용구)이 되었다
· 목차 줄('제1조 목적제2조 여비의종류 …')이 조문 머리로, 쪽머리('여비규정611-7')가 문장 한가운데 남았다
"""
import alio
import naegyu_chunks
import reg_chunks

TXT = """여비규정
611-1여 비 규 정
제1장 총칙 611-3
제1조 목적제2조 여비의종류제3조 여비의계산 611-4
제9조 삭제
제2장 국내여비
제12조 일비등의지급제13조 동일지역장기체재중여비의감액 611-5
부칙
여비규정611-3제1장총칙
제1조(목적) 이 규정은 임직원의 여비에 관한 사항을 규정함을 목적으로 한다.
제2조(여비의종류) ① 국내여비는 운임․일비로 구분한다.
제12조(일비 등의 지급) 일비는 별표1에 따라 지여비규정611-7급한다.
부칙
이 규정은 2026년 5월 2일부터 시행한다."""


def test_toc_addenda_line_does_not_make_body_addenda():
    arts = [a for a in naegyu_chunks.split_articles(TXT) if not a["boiler"]]
    assert [a["no"] for a in arts] == ["1", "2", "12"]
    assert arts[0]["art_title"] == "목적"
    old = [a["no"] for a in reg_chunks.split_articles(TXT) if not a["boiler"]]   # 옛 청크기(짧은 조는 상용구로 본다)
    assert old and old[0] == "1"


def test_drop_toc_and_running_heads():
    t = alio.pdf_drop_running_heads(alio.pdf_drop_toc(TXT), "611. 여비규정")
    assert "제1조 목적제2조" not in t and "제9조 삭제" not in t and "제2장 국내여비" not in t
    assert t.count("부칙") == 1                                  # 목차의 '부칙'만 빠진다
    assert "611-" not in t and "지급한다" in t                   # 쪽머리를 지워 끊긴 낱말이 이어진다
    assert t.startswith("여비규정\n") and "제1조(목적)" in t


def test_drop_toc_keeps_plain_text():
    plain = "제1장 총칙\n제1조(목적) 이 규정은 …\n제2조(정의) …"
    assert alio.pdf_drop_toc(plain) == plain                     # 목차가 없으면 그대로(장 제목도 남긴다)
    assert alio.pdf_drop_running_heads("전화 02-611-4567", "611. 여비규정") == "전화 02-611-4567"
    assert alio.pdf_drop_running_heads("여비규정611-3", "여비규정") == "여비규정611-3"   # 번호 없는 이름은 손대지 않는다


def test_toc_line_with_running_head_prefix():
    t = "인사고충처리규정\n인사고충처리규정618-1제1조 목적 618-3제2조 적용범위제3조 고충처리청구자\n부칙\n인사고충처리규정618-3\n제1조(목적) 이 규정은 …"
    out = alio.pdf_drop_toc(t)
    assert "제2조 적용범위" not in out and "\n부칙\n" not in out and "제1조(목적)" in out


def test_repair_reconverts_old_pdf_items(monkeypatch):
    import naegyu_orgs as O
    item = {"entry": {"title": "611. 여비규정", "orig_ext": ".pdf"}, "html": "<p>옛</p>", "text": TXT}
    got = O._repair(item)
    assert got is not item and "제1조 목적제2조" not in got["text"]
    assert O._repair(got)["text"] == got["text"]                 # 고친 것은 그대로
    hwpx = {"entry": {"title": "611. 여비규정", "orig_ext": ".hwpx"}, "html": "", "text": TXT}
    assert O._repair(hwpx) is hwpx                               # PDF 가 아니면 손대지 않는다


def test_pdf_with_almost_no_text_is_parse_error(monkeypatch):
    import hwp5
    import pytest
    monkeypatch.setattr(hwp5, "pdf_text", lambda raw: "직제규정\n301-1\nㆍㆍ\n직제규정301-4")
    with pytest.raises(alio.AlioError) as e:
        alio.file_text("a.pdf", b"%PDF-1.4 x")
    assert e.value.kind == "PARSE"
