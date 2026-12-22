"""법제처 목록 조회 — XML 로 받아 JSON 과 같은 모양으로, 연혁은 시행일 법령 목록(eflaw)에서."""
import os
import sys
import xml.etree.ElementTree as ET

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("LAW_OC", "x")
import naegyu_server as N  # noqa: E402


def _row(mst, anc, ef, st, name="시험법", kind="일부개정"):
    return (f"<law id='1'><법령일련번호>{mst}</법령일련번호><현행연혁코드>{st}</현행연혁코드><법령명한글><![CDATA[{name}]]></법령명한글>"
            f"<법령ID>77</법령ID><공포일자>{anc}</공포일자><공포번호>{mst}00</공포번호><제개정구분명>{kind}</제개정구분명>"
            f"<법령구분명>법률</법령구분명><시행일자>{ef}</시행일자></law>")


def _list(*rows, root="LawSearch"):
    return ET.fromstring(f"<{root}><target>law</target><totalCnt>{len(rows)}</totalCnt>{''.join(rows)}</{root}>")


CUR = _row("2", "20250601", "20250601", "현행")


@pytest.fixture
def c(monkeypatch):
    monkeypatch.setattr(N, "_fanout_limited", lambda: False)
    monkeypatch.setattr(N, "_lookup_law", lambda *a, **k: {"mst": "2", "id": "77", "name": "시험법", "rank": 0})
    return N.app.test_client()


def test_list_keeps_json_shape(monkeypatch):
    monkeypatch.setattr(N, "_law_get_xml", lambda *a, **k: _list(CUR))
    d = N._law_get_json({"target": "law", "query": "시험법"})["LawSearch"]
    assert d["totalCnt"] == "1" and d["law"][0]["법령명한글"] == "시험법" and d["law"][0]["공포일자"] == "20250601"
    monkeypatch.setattr(N, "_law_get_xml", lambda *a, **k: _list())
    assert "law" not in N._law_get_json({"target": "law", "query": "없는법"})["LawSearch"]


def test_error_page_is_not_an_empty_result(monkeypatch):
    monkeypatch.setattr(N, "_law_get_xml", lambda *a, **k: ET.fromstring("<Response><msg>인증 실패</msg></Response>"))
    with pytest.raises(ValueError):
        N._law_get_json({"target": "law", "query": "시험법"})


def test_history_lists_past_and_pending_versions(c, monkeypatch):
    asked = []

    def xml(path, params, **k):
        asked.append(params)
        if params["target"] == "eflaw":
            return _list(_row("3", "20261101", "20990501", "시행예정"), CUR, _row("2", "20250601", "20260101", "시행예정"),
                         _row("1", "20240101", "20240101", "연혁", kind="제정"), _row("9", "20230101", "20230101", "현행", name="다른 시험법"))
        return _list(CUR)
    monkeypatch.setattr(N, "_law_get_xml", xml)
    h = c.get("/api/law/history?name=시험법").get_json()["history"]
    assert [x["date"] for x in h] == ["2026.11.01", "2025.06.01", "2024.01.01"]        # 같은 판(일련번호 2)은 한 줄, 다른 법은 빠짐
    assert h[0]["desc"].endswith("(시행예정)") and h[2]["desc"] == "법률 제100호 제정"
    assert len(asked) == 1 and asked[0]["LID"] == "77"


def test_history_falls_back_to_current_list(c, monkeypatch):
    monkeypatch.setattr(N, "_law_get_xml", lambda path, p, **k: _list(CUR) if p["target"] == "law" else _list())
    assert len(c.get("/api/law/history?name=시험법").get_json()["history"]) == 1


def test_article_history_of_many_versions_is_capped(c, monkeypatch):
    rows = [_row(str(i), f"{1990 + i}0101", f"{1990 + i}0101", "현행" if i == 30 else "연혁") for i in range(1, 31)]
    got = []

    def xml(path, p, **k):
        if path == "lawSearch.do":
            return _list(*rows)
        got.append(p["MST"])
        return ET.fromstring("<법령><기본정보><법령명_한글>시험법</법령명_한글></기본정보><조문><조문단위><조문번호>1</조문번호><조문여부>조문</조문여부>"
                             f"<조문제목>목적</조문제목><조문내용>제1조(목적) {int(p['MST']) // 10}</조문내용></조문단위></조문></법령>")
    monkeypatch.setattr(N, "_law_get_xml", xml)
    d = c.get("/api/law/art_history?name=시험법&art_no=1").get_json()
    assert len(got) == N._ART_HIST_MAX and d["older_cut"] == 10
    assert [x["type"] for x in d["history"]] == ["현행", "개정", "이전"]                # 앞 판을 다 보지 않아 '신설'이라 하지 않는다
