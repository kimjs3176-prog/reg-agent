"""내규 조회 화면 다듬기: 조문 도구 크기·이름, 결과 없음 다음 할 일, 본문 가독성 규칙이 남아 있는지."""
from pathlib import Path

HTML = Path(__file__).resolve().parent.parent.joinpath("index.html").read_text(encoding="utf-8-sig")


def test_article_tools_have_names_and_target_size():
    assert "art+' 즐겨찾기'" in HTML and "art+' 북마크'" in HTML and "art+' 메모'" in HTML
    assert ".rf-art-tools>button{display:inline-flex;align-items:center;justify-content:center;min-width:24px;height:24px" in HTML


def test_empty_result_offers_next_steps():
    assert "function _emptyNext(q)" in HTML
    assert "내규 목록에서 찾기" in HTML and "내규 에이전트에 묻기" in HTML
    assert "#resRail:not(:has(.rr-sec:not([hidden]))){visibility:hidden;}" in HTML


def test_workspace_hides_result_toolbar_and_single_layout_controls():
    assert "body.ws-open #regToolbar{display:none!important;}" in HTML
    assert "classList.toggle('ws-single', _wsPanes.length<=1)" in HTML


def test_result_head_puts_summary_and_sort_on_one_row():
    i = HTML.index('id="resHead"')
    assert HTML.index('id="status"', i) < HTML.index('id="regToolbar"', i) < HTML.index("</div>\n  </div>", i) + 20


def test_body_readability_rules():
    assert ":root body .rulefmt .rf-art>.rf-art-body{order:3;flex:1 1 100%" in HTML
    assert ":root body .rulefmt :is(.rf-p,.rf-hang,.rf-num,.rf-ho,.rf-bul,.rf-dash){font-family:var(--font-law);font-size:16px" in HTML
    assert 'class="rf-revnote"' in HTML and "text-wrap-mode:nowrap!important" in HTML
