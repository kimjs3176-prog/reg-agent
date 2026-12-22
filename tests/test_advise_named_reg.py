"""자문: 질의에 내규명을 통째로 적으면 그 내규의 조문을 먼저 — 이름이 비슷한 다른 내규가 앞서지 않게."""
import reg_agent as R

REGS = [{"slug": t, "title": t, "category": "지침", "revision": "", "appendix": "", "articles": [
    {"no": n, "title": a, "body": b, "deleted": False} for n, a, b in arts]} for t, arts in (
    ("고충처리 운영요령(3130-2)", [("2", "고충의 범위", "고충은 근무 여건에 관한 것으로 한다."), ("4", "고충 상담", "상담원은 신청을 받은 날부터 7일 이내에 면담한다.")]),
    ("민원담당자 보호위원회 운영요령(5731)", [("2", "설치", "고충 상담과 고충 처리를 위하여 위원회를 둔다. 고충 상담은 위원회가 한다."), ("4", "고충 상담 지원", "고충 상담 고충 상담 고충 상담을 지원한다.")]))]


def test_named_regulation_first(monkeypatch):
    monkeypatch.setattr(R, "all_regs", lambda: REGS)
    monkeypatch.setattr(R, "_corpus_text", lambda: "".join(a["title"] + a["body"] for r in REGS for a in r["articles"]).replace(" ", ""))
    monkeypatch.setattr(R, "similar_search", lambda *a, **k: {"semantic": False, "regs": [
        {"slug": REGS[1]["slug"], "title": REGS[1]["title"], "articles": [{"no": "4", "title": "고충 상담 지원", "score": 9.0}, {"no": "2", "title": "설치", "score": 8.0}]}]})
    s = R.advise_sources("고충처리 운영요령에서 고충 상담은 며칠 안에 하나요?")["sources"]
    assert (s[0]["reg"], s[0]["no"]) == (REGS[0]["title"], "4"), s
    s = R.advise_sources("고충 상담은 어디서 지원하나요?")["sources"]
    assert s[0]["reg"] == REGS[1]["title"]


def test_said_reg_picks_the_longest_and_skips_pairs():
    regs = [{"title": t} for t in ("복무규정(3200)", "임원 복무규정(3400)", "여비규정")]
    assert R._said_reg("임원복무규정 휴가", regs)["title"] == "임원 복무규정(3400)"
    assert R._said_reg("복무규정의 휴가", regs)["title"] == "복무규정(3200)"
    assert R._said_reg("복무규정과 여비규정의 차이", regs) is None and R._said_reg("휴가 며칠", regs) is None
