"""요청에 적은 이름과 적용 대상이 다른 내규를 골랐으면 알린다(보수규정 → 임원보수규정)."""
import reg_agent as RA


def _plan(monkeypatch, titles, req):
    regs = [{"slug": t, "title": t, "category": "규정", "revision": "", "appendix": "",
             "articles": [{"no": "5", "title": "보수의 지급", "body": "보수는 매월 지급한다.", "deleted": False, "chapter": ""}]} for t in titles]
    monkeypatch.setattr(RA, "all_regs", lambda: regs)
    monkeypatch.setattr(RA, "similar_search", lambda *a, **k: {"regs": []})
    plan = {"intent": req, "reasoning": []}
    RA._resolve_targets(plan, req)
    return plan


def test_alias_flagged_only_when_audience_differs(monkeypatch):
    p = _plan(monkeypatch, ["임원보수규정"], "보수규정 제5조를 고쳐줘")
    assert p["reg"]["title"] == "임원보수규정" and p["reg_alias"] == "보수규정"
    assert "reg_alias" not in _plan(monkeypatch, ["보수규정(4300)"], "보수규정 제5조를 고쳐줘")
    assert "reg_alias" not in _plan(monkeypatch, ["임원보수규정"], "임원보수규정 제5조를 고쳐줘")
