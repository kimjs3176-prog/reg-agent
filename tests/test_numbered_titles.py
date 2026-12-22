"""규정명에 분류 번호를 붙이는 기관 — 사람은 번호 없이 부른다."""
import pytest

import naegyu_server as N
import reg_agent as R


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


def test_refs_ignore_reg_number_and_spacing():
    for title in ("여비규정(4200)", "703. 여비규정", "여비 규정", "여비규정"):
        got = R.external_reg_refs("「여비규정」 제3조 및 제5조에 따른다. 국외여비규정 제1조는 다르다.", title)
        assert [x[0] for x in got] == ["3", "5"], title
    assert R.external_reg_refs("「임직원행동강령」 제2조", "임직원 행동강령")[0][0] == "2"
    assert R.external_reg_refs("「여비규정 시행세칙」 제3조", "여비규정(4200)") == []
    assert R.external_reg_refs("제3조", "") == []


def test_child_rule_alias_with_numbers(monkeypatch):
    names = {R._nk(t): t for t in ("감사규정 (7100)", "감사규정시행세칙(7110)")}
    monkeypatch.setattr(R, "_reg_names", lambda: names)
    assert R._reg_aliases("감사규정시행세칙(7110)", [])["규정"] == "감사규정 (7100)"


def test_mcp_amend_finds_same_names_as_lookup(monkeypatch):
    from mcp_server import core
    cat = [{"slug": t, "title": t} for t in ("복무규정(3200)", "임원 복무규정(3400)", "709. 장외발매소 규정", "보수규정(1)", "계약·구매규정")]
    monkeypatch.setattr(core, "_catalog", lambda: cat)
    assert core._find("복무규정")[0]["title"] == "복무규정(3200)"
    assert core._find("「복무규정(3200)」")[0]["title"] == "복무규정(3200)"
    assert core._find("장외발매소규정")[0]["title"] == "709. 장외발매소 규정"
    assert core._find("계약ㆍ구매규정")[0]["title"] == "계약·구매규정"
    assert core._find("규정")[0] is None
