"""상위법 개정 영향 순위: 개정된 조문(근로기준법 제60조)을 직접 인용하거나 그 조문의 주제(연차휴가)를 다루는 조문이
“이 규칙에 정하지 아니한 사항은 「근로기준법」을 준용한다” 같은 법 전체 준용 조항보다 위에 와야 한다."""


def _art(no, title, body):
    return {"no": no, "title": title, "body": body, "chapter": "", "deleted": False}


def _regs(with_cite=True):
    arts = [
        _art("2", "적용범위", "이 규칙에 정하지 아니한 사항은 「근로기준법」을 준용한다."),
        _art("5", "출장", "출장은 사장이 정한다."),
        _art("19", "연차휴가", "① 1년간 80퍼센트 이상 출근한 직원에게 15일의 연차휴가를 준다.\n② 연차휴가는 직원이 청구한 시기에 준다."),
        _art("30", "해고의 예고", "직원을 해고하려면 「근로기준법」 제26조에 따라 30일 전에 예고하여야 한다."),
    ]
    if with_cite:
        arts.append(_art("31", "연차휴가의 사용 촉진", "공사는 「근로기준법」 제61조에 따라 연차휴가 사용을 촉진한다."))
        arts.append(_art("32", "미사용 연차의 보상", "「근로기준법」 제60조제7항에 따라 소멸한 휴가는 보상하지 아니한다."))
    return [{"slug": "work_rules", "title": "취업규칙", "category": "규칙", "revision": "", "articles": arts,
             "chapters": [], "addenda": "", "appendix": "", "noart": False}]


def _rank(client, ra, monkeypatch, regs, **body):
    monkeypatch.setattr(ra, "all_regs", lambda: regs)
    d = client.post("/api/regagent/upper", json={"law": "근로기준법", "arts": ["60"], **body}).get_json()
    assert d["success"]
    return d, [c["no"] for c in d["candidates"]], {c["no"]: c for c in d["candidates"]}


def test_cited_article_and_subject_outrank_generic_jun(client, ra, monkeypatch):
    d, order, by = _rank(client, ra, monkeypatch, _regs())
    assert order[0] == "32"                                   # 제60조를 직접 인용
    assert order.index("19") < order.index("2")               # 연차휴가를 다루는 조(제60조 인용 조의 제목에서 주제를 안다)
    assert order.index("31") < order.index("2")
    assert by["2"]["score"] < by["32"]["score"]
    assert not by["2"]["specific"]                            # 법 전체 준용은 “우선 검토”가 아니다
    assert by["2"]["jun"]                                     # 그래도 준용 조항임은 알린다
    assert by["30"]["score"] <= by["2"]["score"]              # 다른 조(제26조) 인용은 준용 조항보다 높지 않다
    assert "5" not in by                                      # 법도 주제도 없는 조는 후보가 아니다
    assert d["high"] >= 3


def test_subject_param_without_citing_article(client, ra, monkeypatch):
    d, order, by = _rank(client, ra, monkeypatch, _regs(with_cite=False), subject="연차 유급휴가")
    assert order[0] == "19" and by["19"]["subject"]
    assert by["19"]["score"] > by["2"]["score"]


def test_subject_from_old_new_text(client, ra, monkeypatch):
    old = "제60조(연차 유급휴가) ① 사용자는 1년간 80퍼센트 이상 출근한 근로자에게 15일의 유급휴가를 주어야 한다."
    new = old.replace("15일", "16일")
    d, order, by = _rank(client, ra, monkeypatch, _regs(with_cite=False), old=old, new=new)
    assert order[0] == "19"


def test_law_level_change_keeps_jun_specific(client, ra, monkeypatch):
    monkeypatch.setattr(ra, "all_regs", lambda: _regs())
    d = client.post("/api/regagent/upper", json={"law": "근로기준법"}).get_json()
    by = {c["no"]: c for c in d["candidates"]}
    assert any(s.startswith("준용") for s in by["2"]["specific"])    # 조문을 안 짚은 법 개정이면 준용 조항이 그대로 영향받는다
