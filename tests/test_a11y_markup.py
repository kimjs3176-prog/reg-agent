"""키보드·화면 낭독기로도 쓰는 마크업 — 누르는 것 안에 누르는 것을 넣지 않는다."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
HTML = (ROOT / "index.html").read_text(encoding="utf-8")


def test_article_card_is_not_a_button_around_links():
    card = re.search(r'<div class="reg-art art-click"[^`]{0,400}', HTML).group(0)
    assert 'role="button"' not in card and "onkeydown" not in card      # 카드 안의 인용 링크에서 Enter 를 눌러도 카드가 가로채지 않는다
    assert re.search(r'<button type="button" class="art-go" aria-label=', HTML)


def test_go_button_stays_reachable_on_narrow_screens():
    assert not re.search(r"\.art-go\{[^}]*display:none", HTML)


def test_results_have_a_page_heading():
    assert '<h1 class="sr-only" id="resultsH">' in HTML


def test_clickable_bars_are_a_group_not_an_image():
    js = (ROOT / "assets/reg_agent.js").read_text(encoding="utf-8")
    assert "rows.some(r=>r.go)?'group':'img'" in js
