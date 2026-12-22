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


def _regs(*rows):
    return [{"slug": t, "title": t, "category": "규정", "revision": "", "appendix": "",
             "articles": [{"no": n, "title": a, "body": b, "deleted": False, "chapter": ""} for n, a, b in arts]} for t, arts in rows]


def test_committee_item_goes_to_that_committee():
    """이름을 적은 위원회의 임기·정족수는 그 위원회를 둔 내규에서만 — 비슷한 다른 위원회나 직위 임용기간을 고르지 않는다."""
    regs = _regs(("직위공모 지침", [("14", "임용기간", "임용기간은 2년으로 하며, 임기만료 후 인사위원회 심의를 거친다.")]),
                 ("규제입증위원회 운영지침", [("5", "위원의 임기", "위원의 임기는 2년으로 한다.")]),
                 ("인사규정", [("6", "인사위원회의 구성", "인사위원회는 위원 5명으로 구성한다."),
                            ("7", "인사위원회의 회의", "재적위원 과반수의 출석과 출석위원 과반수의 찬성으로 의결한다.")]))
    pick = lambda q: (lambda r: r and (r[0]["title"], r[1]["no"]))(RA._committee_target(q, regs))
    assert pick("인사위원회 위원 임기를 3년으로")[0] == "인사규정"
    assert pick("인사위원회 의결정족수를 3분의 2로") == ("인사규정", "7")
    assert pick("규제입증위원회 위원 임기를 3년으로") == ("규제입증위원회 운영지침", "5")
    assert pick("위원 임기를 3년으로") is None and pick("인사위원회 이름을 바꿔줘") is None


def test_mcp_change_text_alias():
    from mcp_server import core
    ch, warn = core._norm_changes([{"article": "제1조", "text": "제1조(목적) 이 규정은 복무를 정한다."}])
    assert ch[0]["body"] == "이 규정은 복무를 정한다." and ch[0]["title"] == "목적"
