"""법령명 찾기 — 가운뎃점(·ㆍ‧･)·띄어쓰기·인용 문구 차이와 짧은 이름(「상법」)도 같은 법령으로 찾는다(상위법 감시가 빠뜨리지 않게)."""
import xml.etree.ElementTree as ET


def _law(nm, mst, ef="20250101"):
    return f"<law><법령명한글>{nm}</법령명한글><법령일련번호>{mst}</법령일련번호><법령ID>{mst}</법령ID><시행일자>{ef}</시행일자><현행연혁코드>현행</현행연혁코드></law>"


def _clear(A):
    c = getattr(A, "_LOOKUP_CACHE", None)
    if c is not None and hasattr(c, "clear"):
        c.clear()


def test_middle_dot_and_spacing(monkeypatch):
    import api_server as A
    _clear(A)
    seen = []

    def fake(ep, params, *a, **k):
        seen.append(params["query"])
        return ET.fromstring("<LawSearch>" + _law("농업ㆍ농촌 및 식품산업 기본법", 1) + _law("농업ㆍ농촌 및 식품산업 기본법 시행령", 2) + "</LawSearch>")
    monkeypatch.setattr(A, "_law_get_xml", fake)
    r = A._lookup_law("농업 ･ 농촌 및 식품산업 기본법")
    assert r["mst"] == "1" and r["rank"] == 0
    assert seen[-1] == "농업ㆍ농촌 및 식품산업 기본법"             # 법제처 표기로 검색


def test_citation_suffix_removed(monkeypatch):
    import api_server as A
    _clear(A)
    seen = []

    def fake(ep, params, *a, **k):
        seen.append(params["query"])
        return ET.fromstring("<LawSearch>" + _law("국가를 당사자로 하는 계약에 관한 법률 시행령", 7) + "</LawSearch>")
    monkeypatch.setattr(A, "_law_get_xml", fake)
    r = A._lookup_law("국가를 당사자로 하는 계약에 관한 법률(이하 “국가계약법”이라 한다) 시행령")
    assert r["mst"] == "7" and r["rank"] == 0
    assert "이하" not in seen[-1]


def test_short_name_beyond_first_page(monkeypatch):
    import api_server as A
    _clear(A)
    calls = []
    others = "".join(_law(f"가상{i}보상법", 100 + i) for i in range(30))

    def fake(ep, params, *a, **k):
        calls.append(params["display"])
        body = others + (_law("상법", 9) + _law("상법 시행령", 10) if params["display"] == "100" else "")
        return ET.fromstring(f"<LawSearch>{body}</LawSearch>")
    monkeypatch.setattr(A, "_law_get_xml", fake)
    r = A._lookup_law("상법")
    assert r["mst"] == "9" and r["rank"] == 0
    assert calls == ["30", "100"]


def test_no_retry_when_found(monkeypatch):
    import api_server as A
    _clear(A)
    calls = []

    def fake(ep, params, *a, **k):
        calls.append(params["display"])
        return ET.fromstring("<LawSearch>" + _law("민법", 1) + "".join(_law(f"민법{i}특례", 10 + i) for i in range(30)) + "</LawSearch>")
    monkeypatch.setattr(A, "_law_get_xml", fake)
    assert A._lookup_law("민법")["mst"] == "1" and calls == ["30"]
