"""규정명에 분류 번호를 붙이는 기관 — 사람은 번호 없이 부른다."""
import pytest

import naegyu_server as N


@pytest.fixture
def titles(monkeypatch):
    def put(*t):
        monkeypatch.setattr(N, "_load_reg_manifest", lambda: [{"title": x} for x in t])
    return put


@pytest.mark.parametrize("q,want", [("인사규정", "인사규정(3100)"), ("인사규정(3100)", "인사규정(3100)"), ("인사규정시행세칙", "인사규정시행세칙(3110)"),
                                    ("급여규정", "606. 급여규정"), ("「인사규정」 제5조", "인사규정(3100)")])
def test_name_without_number(titles, q, want):
    titles("인사규정(3100)", "인사규정시행세칙(3110)", "606. 급여규정", "여비규정")
    r = N._resolve_reg(q)
    assert r["reg"] and r["reg"]["title"] == want, r


def test_same_name_twice_is_ambiguous(titles):
    titles("보수규정(3100)", "보수규정(3200)")
    assert N._resolve_reg("보수규정")["how"] == "ambiguous"


def test_mcp_argument_aliases():
    import inspect
    import naegyu_mcp
    src = inspect.getsource(naegyu_mcp.register)
    assert '"number": ("annex", "form"' in src and "args = _alias_args(name, args)" in src
