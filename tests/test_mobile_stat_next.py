"""휴대폰 화면 다듬기 — 카드형 숫자 칸 왼쪽 여백, '다음 할 일' 막대 한 줄."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
CSS = (ROOT / "assets/agent/reg_agent.css").read_text(encoding="utf-8")


def test_card_stat_keeps_left_padding_on_odd_cells():
    # 앞쪽 구분선형 규칙(:first-child·:nth-child(odd) padding-left:0)보다 뒤에서 카드형 여백을 다시 준다
    card = CSS.index(".ra-scope .ra-stat,.ra-scope .ra-stat:first-child,.ra-scope .ra-stat:nth-child(odd){background:")
    assert card > CSS.index(".ra-scope .ra-stat:nth-child(odd){border-left:none;padding-left:0;}")
    assert card > CSS.index(".ra-scope .ra-stat:first-child{border-left:none;padding-left:0;}")


def test_plain_next_bar_one_row_on_mobile():
    assert ".ra-scope .ra-next.plain .ra-next-hint{display:none;}" in CSS
    for p in ("assets/reg_agent.js", "assets/agent/reg_agent.js"):
        js = (ROOT / p).read_text(encoding="utf-8")
        assert "hint:d, plain:true" in js and "${m.plain?' plain':''}" in js
