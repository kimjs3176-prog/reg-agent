"""내규명 없이 적은 개정 지시 — 새 값·고치라는 말을 떼고 고칠 곳을 찾는다"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import reg_agent as R  # noqa: E402


def test_edit_core_drops_new_value_and_verb():
    for q, want in (("결혼 휴가를 7일로 변경", "결혼 휴가를"), ("부모님 돌아가셨을 때 휴가를 7일로 늘려줘", "부모님 돌아가셨을 때 휴가를"),
                    ("숙박비 상한을 10만원으로 올려줘", "숙박비 상한을"), ("재택근무를 주 3일까지 허용하도록 개정", "재택근무를"),
                    ("정년을 65세로 연장", "정년을"), ("이사비 지급 기준을 바꿔줘", "이사비 지급 기준을")):
        assert R._edit_core(q) == want, q
    assert R._edit_core("늘려줘") == "늘려줘"            # 남는 말이 없으면 그대로


def test_unnamed_request_picks_regulation(monkeypatch):
    regs = [{"slug": t, "title": t, "category": "규정", "appendix": "", "addenda": "", "revision": "", "chapters": [],
             "articles": [{"no": no, "title": n, "body": b, "deleted": False, "chapter": ""}]} for t, no, n, b in (
        ("복무규정", "18", "특별휴가", "직원이 결혼하면 별표 1에 따른 경조사휴가를 준다."), ("임직원 행동강령", "22", "경조사 문화", "경조사를 간소하게 한다."))]
    asked = []

    def advise(q, *a, **k):
        asked.append(q)
        return {"sources": [{"slug": "복무규정", "no": "18", "title": "특별휴가", "role": "main", "appendix": True}]}   # 별표를 언급한 조도 대상이다
    monkeypatch.setattr(R, "all_regs", lambda: regs)
    monkeypatch.setattr(R, "similar_search", lambda *a, **k: {"semantic": False, "regs": [
        {"slug": "임직원 행동강령", "articles": [{"no": "22", "score": 1.0}]}]})
    monkeypatch.setattr(R, "advise_sources", advise)
    p = R.heuristic_plan("결혼 휴가를 7일로 변경")
    R._resolve_targets(p, "결혼 휴가를 7일로 변경")
    assert asked == ["결혼 휴가를"] and p["reg"]["title"] == "복무규정" and p["articles"] == [{"no": "18", "title": "특별휴가"}]
    p = R.heuristic_plan("제22조의 경조사를 7일로 변경")               # 조 번호를 적으면 종전 찾기
    R._resolve_targets(p, "제22조의 경조사를 7일로 변경")
    assert len(asked) == 1 and p["reg"]["title"] == "임직원 행동강령"
    p = R.heuristic_plan("제22조를 7일로 변경")                       # 조 번호뿐이면 고르지 않고 내규 이름을 묻는다
    R._resolve_targets(p, "제22조를 7일로 변경")
    assert p.get("reg_need") and not p.get("reg")
