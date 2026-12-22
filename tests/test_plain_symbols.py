"""글꼴 전용 기호(유니코드 사용자 영역)를 일반 기호로 — 빈 네모로 보이지 않게."""
import alio
import naegyu_orgs as O


def test_symbols_from_real_notices():
    s = alio.plain_symbols
    assert s("\uf081 기본급여, \uf082 수당") == "① 기본급여, ② 수당"
    assert s("신청인 \U000f012b") == "신청인 ㊞"
    assert s("\U000f02b1 검증 대상\n\U000f02b9 예측가능성") == "❶ 검증 대상\n❾ 예측가능성"
    assert s("유해\uf09e위험한 작업") == "유해·위험한 작업"
    assert s("이하 \U000f0852운용사\U000f0853라 한다") == "이하 “운용사”라 한다"
    assert s("\ue06d\ue034\ue03d\ue03d") == "[100"
    assert s("\uf000 대집행결정") == " 대집행결정"


def test_ordinary_text_untouched():
    t = "제1조(목적) ① 이 규정은 …\n○ 가. ㎡ · “인용”"
    assert alio.plain_symbols(t) is t and alio.plain_symbols("") == ""


def test_stored_copy_is_repaired_once():
    it = {"entry": {"title": "가", "orig_ext": ".hwp", "tb": 1}, "text": "제1조(목적) \uf09e", "html": "<p>제1조(목적) \uf09e</p>"}
    r = O._repair(it)
    assert r["text"] == "제1조(목적) ·" and r["html"] == "<p>제1조(목적) ·</p>"
    assert O._repair(r) is r
