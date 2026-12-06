"""한/글 공시본 맨 앞 '목 차'(조 머리만 늘어선 목차)를 떼어 화면이 목차만 보이지 않게(운영: 우체국시설관리단)."""
import alio

TEXT = "\n".join([
    "여비지급 세칙", "(F-2-02)", "목 차", "", "제1장 총칙", "제1조(목적)", "제2조(여비의 종류)", "제3조2(제척)",
    "제4조 삭제", "제35(위규자 처리)", "제2장 운임", "제5조(운임)", "부 칙", "주무부서 : 경영지원실", "☞목록으로",
    "여비지급 세칙", "제 정 2000. 12. 28.", "제1장 총칙", "제1조(목적) 이 세칙은 여비를 정한다.",
])


def test_text_toc_dropped_body_kept():
    t = alio.drop_toc_block(TEXT)
    assert "목 차" not in t and "제2조(여비의 종류)" not in t and "주무부서" not in t
    assert "제 정 2000. 12. 28." in t and "제1장 총칙\n제1조(목적) 이 세칙은" in t and t.startswith("여비지급 세칙\n(F-2-02)")


def test_short_or_missing_toc_untouched():
    assert alio.drop_toc_block("목 차\n제1조(목적)\n본문") == "목 차\n제1조(목적)\n본문"
    assert alio.drop_toc_block("제1조(목적) 이 규정은") == "제1조(목적) 이 규정은"


def test_html_toc_dropped():
    h = ("<p>세칙</p><p>목 차</p>\n<p class=\"blank\"></p>\n<h2 class=\"chap\">제1장 총칙</h2>\n"
         + "".join(f"<h3 class=\"art\">제{i}조(제목{i})</h3>\n" for i in range(1, 5))
         + "<p>부칙</p>\n<p>☞목록으로</p>\n<p>세칙</p>\n<h2 class=\"chap\">제1장 총칙</h2>\n"
         "<h3 class=\"art\">제1조(목적) 이 세칙은</h3>")
    out = alio.html_drop_toc(h)
    assert "목 차" not in out and "제2조(제목2)" not in out and "☞" not in out
    assert out.startswith("<p>세칙</p><p>세칙</p>") and "제1조(목적) 이 세칙은" in out
