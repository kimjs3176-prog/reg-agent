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


def test_org_loading_early_use_and_background_progress():
    # 먼저 쓰기 + 다시 연 화면이 곧바로 '이어 받는 중'
    assert "function _orgEarly(id, d, tot, n)" in HTML and "받은 내규로 먼저 쓰기" in HTML
    assert "sessionStorage.setItem('ng_org_bg'" in HTML and "function _orgBgRec(id)" in HTML
    # 창을 닫으면 저절로 새로 고치지 않고 구석에서 알림
    assert "if(d.done && d.ready && !open())" in HTML
    # 구석 표시: 닫으면 다 받을 때까지 다시 띄우지 않음, 뼈대 한 번만
    assert "if(el._dismissed) return;" in HTML
    # 진행 중엔 받은 수만, 낭독은 이정표만
    assert "개 받음${d.retrying" in HTML and 'id="opLive" class="sr-only" aria-live="polite"' in HTML
    assert '<div class="op-stat" id="opStat">' in HTML and 'aria-label="내규 받기 진행"' in HTML
