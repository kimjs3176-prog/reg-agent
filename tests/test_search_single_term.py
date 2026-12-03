"""'계약 방법'처럼 의미 없는 말('방법')을 빼면 낱말 하나만 남는 검색어 — 문구가 그대로 든 규정이 없고
의미 검색도 없는 범용 기관(ALIO)에서 0건이 되지 않게, 남은 낱말로 다시 찾는다."""
import naegyu_server as N


def _setup(monkeypatch, calls):
    monkeypatch.setattr(N, "_onto_expand", lambda resp, q: resp)
    monkeypatch.setattr(N, "_form_name_hits", lambda q: [])
    monkeypatch.setattr(N, "_word_in_regs", lambda w: True)
    monkeypatch.setattr(N, "_query_vocab", lambda: {"계약", "징계", "종류"})

    def hits(terms, limit=12):
        calls.append(list(terms))
        return [{"title": "재산관리규정", "content": "제1조(계약) 계약은 …"}]
    monkeypatch.setattr(N, "_int_terms_hits", hits)


def _empty(q):
    return {"success": True, "query": q, "text": "", "structured": [], "name_matches": []}


def test_stopword_leaves_one_term_still_searched(monkeypatch):
    calls = []
    _setup(monkeypatch, calls)
    r = N._int_enrich(_empty("계약 방법"), "계약 방법")
    assert calls == [["계약"]]
    assert r["terms"] == ["계약"] and r["fallback"] == "terms" and r["structured"][0]["title"] == "재산관리규정"


def test_single_word_query_not_searched_again(monkeypatch):
    calls = []
    _setup(monkeypatch, calls)
    r = N._int_enrich(_empty("계약"), "계약")
    assert calls == [] and "terms" not in r


def test_multi_term_unchanged(monkeypatch):
    calls = []
    _setup(monkeypatch, calls)
    r = N._int_enrich(_empty("징계 종류"), "징계 종류")
    assert calls == [["징계", "종류"]] and r["terms"] == ["징계", "종류"]
