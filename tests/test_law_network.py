"""법령–내규 관계망: 법령·내규 노드, 인용 간선(횟수·인용 조·준용), 법령 체계(법률–시행령–시행규칙)."""
import pathlib
import re

import pytest

import reg_agent as R

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture()
def client():
    import api_server
    api_server.app.config["TESTING"] = True
    return api_server.app.test_client()


def test_network_shape_and_consistency():
    v = R.law_network()
    laws, regs, edges = v["laws"], v["regs"], v["edges"]
    assert len(laws) > 100 and len(regs) > 50 and len(edges) >= len(laws)
    assert [x["regs"] for x in laws] == sorted((x["regs"] for x in laws), reverse=True)      # 많이 인용된 법령부터
    assert all(0 <= e["l"] < len(laws) and 0 <= e["r"] < len(regs) and e["n"] >= 1 for e in edges)
    assert len({(e["l"], e["r"]) for e in edges}) == len(edges)                              # 한 쌍에 간선 하나
    for i, x in enumerate(laws):                                                             # 노드 집계 = 간선 집계
        mine = [e for e in edges if e["l"] == i]
        assert x["regs"] == len(mine) and x["refs"] == sum(e["n"] for e in mine)
    for i, r in enumerate(regs):
        assert r["laws"] == sum(1 for e in edges if e["r"] == i) >= 1
    st = v["stats"]
    assert st == {"laws": len(laws), "regs": len(regs), "all_regs": len(R.all_regs()), "edges": len(edges),
                  "jun": sum(e["jun"] for e in edges), "solo": sum(x["regs"] == 1 for x in laws)}


def test_names_kinds_and_family():
    v = R.law_network()
    by = {x["name"]: i for i, x in enumerate(v["laws"])}
    assert "공공기관의 운영에 관한 법률" in by and "공운법" not in by                           # 약칭은 정식 명칭으로 한 노드
    assert "초·중등교 육법" not in by                                                         # 끊긴 표기는 묶는다
    assert set(by) >= set(R.law_links()["laws"])                                             # 조문 지도의 법령은 모두 나온다
    assert {x["kind"] for x in v["laws"]} == {"법률", "시행령", "시행규칙"}
    assert all(x["name"].endswith(x["kind"]) or x["kind"] == "법률" for x in v["laws"])
    fam = {tuple(f) for f in v["family"]}
    a, b = by["근로기준법"], by["근로기준법 시행령"]
    assert (a, b) in fam                                                                     # 법률이 뿌리(번호 0 인 법률도)
    assert all(v["laws"][x]["kind"] == "법률" for x, _ in fam)
    assert all(v["laws"][x]["base"] == v["laws"][y]["base"] and x != y for x, y in fam)


def test_edge_articles_and_jun():
    v = R.law_network()
    li = next(i for i, x in enumerate(v["laws"]) if x["name"] == "공공기관의 운영에 관한 법률")
    es = [e for e in v["edges"] if e["l"] == li]
    assert any("제11조" in e["arts"] for e in es)                                             # 인용한 법령 조
    assert any(e["jun"] for e in v["edges"])                                                 # 준용 관계 표시
    assert all(len(e["arts"]) <= 12 and e["more"] >= 0 for e in v["edges"])


def test_api_and_cache(client):
    d = client.get("/api/regagent/lawnet").get_json()
    assert d["success"] and d["stats"]["edges"] == len(d["edges"])
    assert R.law_network() is R.law_network()                                                # 같은 목록이면 다시 만들지 않는다


def test_screen_is_wired():
    src = (ROOT / "assets/reg_agent.js").read_text(encoding="utf-8")
    dst = (ROOT / "assets/agent/reg_agent.js").read_text(encoding="utf-8")
    for s in (src, dst):
        assert "/api/regagent/lawnet" in s and "function raLawNetView()" in s and "raGraphMode('law')" in s
    css = (ROOT / "assets/agent/reg_agent.css").read_text(encoding="utf-8")
    assert ".ln-svg" in css and ".ln-n.k2 .ln-m" in css
    # 색만으로 구분하지 않는다: 범례 + 내규는 네모(모양), 표식마다 읽어 주는 이름
    assert "ln-leg" in src and re.search(r'<rect class="ln-m"', src) and src.count('aria-label="${_e(x.kind)}') == 1


def test_own_regs_and_dongbeop_are_not_laws():
    """기관 내규 ‘○○규정 시행규칙’과 ‘동법 시행령’은 법령이 아니다."""
    import reg_agent
    own = {reg_agent._nk("인사규정"): 1, reg_agent._nk("인사규정 시행규칙"): 1}
    assert reg_agent._not_law("인사규정 시행규칙", own)
    assert reg_agent._not_law("동법 시행령", {})
    assert reg_agent._not_law("같은 법 시행규칙", {})
    assert not reg_agent._not_law("근로기준법 시행령", own)


def _fake_regs(monkeypatch, bodies):
    base = dict(R.all_regs()[0])
    regs = []
    for i, body in enumerate(bodies):
        r = dict(base, title=f"시험규정{i}", slug=f"시험규정{i}")
        r["articles"] = [dict(base["articles"][0], no="1", title="시험", body=body, deleted=False)]
        regs.append(r)
    monkeypatch.setattr(R, "all_regs", lambda: regs)
    return regs


def test_same_law_abbrev_does_not_crash_or_double_link(monkeypatch):
    """약칭이 “같은 법”이어도 죽지 않고, 약칭 “법”이 있어도 ‘같은 법 제N조’는 바로 앞 법령에만 붙는다."""
    _fake_regs(monkeypatch, [
        "「근로기준법」(이하 “같은 법”이라 한다) 제60조에 따르고 같은 법 제61조를 준용한다.",
        "「공공기관의 운영에 관한 법률」(이하 “법”이라 한다) 제4조에 따른다. 「근로기준법」 제60조 및 같은 법 제61조에 따른다.",
        "「근로기준법」 제60조에 따르되, 「인사규칙」 제3조 및 같은 규칙 제7조에 따른다.",
    ])
    rows = {(x["slug"], x["law"], x["art"]) for x in R.law_links()["rows"]}
    assert ("시험규정0", "근로기준법", "61") in rows
    assert ("시험규정1", "근로기준법", "61") in rows
    assert ("시험규정1", "공공기관의 운영에 관한 법률", "61") not in rows
    assert ("시험규정2", "근로기준법", "7") not in rows and ("시험규정2", "근로기준법", "60") in rows


def test_two_letter_laws_and_own_rules(monkeypatch):
    """「민법」처럼 두 글자 법령도 관계망에 들고, 자체 내규 「○○규정 시행규칙」은 법제처 조회 대상(cited_laws)에서 빠진다."""
    regs = _fake_regs(monkeypatch, ["「민법」에 따른다. 「시험규정1 시행규칙」 및 「동법 시행령」에 따른다.", "「민법」과 「상법」에 따른다."])
    regs[1]["title"] = regs[1]["slug"] = "시험규정1 시행규칙"
    names = {x["name"]: x["regs"] for x in R.law_network()["laws"]}
    assert names.get("민법") == 2 and names.get("상법") == 1
    assert R.cited_laws(regs[0], official=True) == ["민법"]


def test_family_root_at_index_zero(monkeypatch):
    """가장 많이 인용된(번호 0) 법률도 시행령의 뿌리가 된다."""
    _fake_regs(monkeypatch, ["「가나다법」과 「가나다법 시행령」에 따른다.", "「가나다법」에 따른다."])
    v = R.law_network()
    assert v["laws"][0]["name"] == "가나다법" and [0, 1] in [list(f) for f in v["family"]]
