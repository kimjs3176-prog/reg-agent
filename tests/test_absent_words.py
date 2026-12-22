"""규정에 없는 낱말을 빼고 찾았으면 그 사실을 밝힌다 · 일상말 ↔ 규정 용어."""
import json
import pathlib

import pytest

import naegyu_server as N

C = json.loads((pathlib.Path(__file__).parents[1] / "ontology.json").read_text(encoding="utf-8"))["concepts"]


def test_absent_words(monkeypatch):
    monkeypatch.setattr(N, "_int_terms", lambda q: q.split())
    monkeypatch.setattr(N, "_int_term_group", lambda w: [w] + (["원격근무"] if w == "재택근무" else []))
    monkeypatch.setattr(N, "_word_in_regs", lambda w: w in ("신청", "원격근무"))
    assert N._absent_words("재택근무 신청") == []
    assert N._absent_words("콘도 신청") == ["콘도"]
    assert N._absent_words("CCTV 신청") == ["CCTV"]


@pytest.mark.parametrize("word,label", [("지체상금률", "지체상금"), ("내부고발자", "공익신고"), ("CCTV", "영상정보처리기기"), ("신원조회", "신원조사"),
                                        ("사원증", "신분증"), ("선급금", "선금"), ("건강진단", "건강검진"), ("콘도", "휴양시설")])
def test_everyday_words(word, label):
    c = N._onto_concept(word)
    assert c and c["label"] == label


def test_ontology_links_exist():
    ids = {c["id"] for c in C}
    assert len(ids) == len(C)
    for c in C:
        assert not c.get("broader") or c["broader"] in ids, c["id"]
        assert set(c.get("related") or []) <= ids, c["id"]
