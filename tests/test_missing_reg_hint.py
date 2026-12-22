"""없는 규정 이름을 물으면 같은 일을 정한 조문을 알려 준다."""
import pytest

import naegyu_server as A


def _call(monkeypatch, name, rows):
    monkeypatch.setattr(A, "_resolve_reg", lambda n: {"reg": None, "how": "", "cands": [], "others": []})
    monkeypatch.setattr(A, "_ask_related", lambda q, n=8: rows)
    with A.app.test_request_context("/mcp"), pytest.raises(Exception) as e:
        A.app.extensions["koat_mcp_tools"]["get_article"](regulation=name, article="5")
    return str(e.value)


def _x(reg, art, at):
    return {"reg": reg, "art": art, "art_title": at, "text": "", "src": "keyword"}


def test_topic_hint(monkeypatch):
    t = _call(monkeypatch, "여비규정", [_x("해외사무소 운영요령", "37", "여비"), _x("복무요령", "46", "여비의 정의"), _x("복무요령", "60의2", "국내여비")])
    assert "「복무요령」 제46조(여비의 정의), 「복무요령」 제60조의2(국내여비), 「해외사무소" in t


def test_no_topic(monkeypatch):
    assert "list_regulations" in _call(monkeypatch, "엉뚱한규정", [_x("복무요령", "1", "목적")])
