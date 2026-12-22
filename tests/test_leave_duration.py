"""“육아휴직은 몇 년” — 휴직기간 조에는 ‘육아휴직’이라는 말이 없다(“제53조제2항제4호에 따른 휴직기간은 …”)."""
import pytest

import naegyu_server as N
import reg_agent as R


@pytest.mark.parametrize("q,yes", [("육아휴직은 최대 몇 년까지 쓸 수 있나요?", True), ("육아휴직 기간", True), ("육아휴직 급여는 누가 주나요", False)])
def test_terms(q, yes):
    assert bool(R._leave_term("육아휴직", q)) is yes
    assert ("휴직기간" in N._ask_search_terms(q)) is yes
    assert not R._leave_term("병가", q)


def test_title_fit():
    assert N._ask_title_fit("육아휴직 기간", "휴직기간") == 2.0
    assert N._ask_title_fit("육아휴직 급여", "휴직기간") == 1.0


def _reg(title, *arts):
    return {"slug": title, "title": title, "category": "규정", "revision": "", "rev_date": "", "chapters": [], "appendix": [],
            "articles": [{"no": n, "title": t, "body": b, "deleted": False, "chapter": ""} for n, t, b in arts]}


@pytest.mark.parametrize("own,first", [(False, "30"), (True, "68")])
def test_advise_puts_period_article_first(monkeypatch, own, first):
    arts = [("12", "승진", "육아휴직 기간은 승진소요 연수에 넣는다. 육아휴직 기간 가운데 1년을 넘는 부분은 뺀다."),
            ("30", "휴직기간", "휴직기간은 다음 각 호와 같다.\n1. 제29조제2항제4호에 따른 휴직기간은 자녀 1명당 3년 이내로 한다.")]
    if own:
        arts.append(("68", "육아휴직", "육아휴직 기간은 자녀 1명당 3년 이내로 하고 나누어 쓸 수 있다."))
    regs = [_reg("인사규정", *arts)]
    monkeypatch.setattr(R, "all_regs", lambda: regs)
    s = [x for x in R.advise_sources("육아휴직은 최대 몇 년까지 쓸 수 있나요?")["sources"] if x["role"] == "main"]
    assert s[0]["no"] == first, [(x["no"], x["title"]) for x in s]
