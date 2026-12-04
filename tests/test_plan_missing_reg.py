"""요청에 적은 내규명이 등록된 내규에 없으면 비슷한 내규로 조용히 바꾸지 않고 ‘확인 필요’로 알린다."""
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def plan(client, req):
    d = client.post("/api/regagent/plan", json={"request": req}).get_json()
    assert d["success"]
    return d["plan"]


def test_existing_name_is_not_flagged(client):
    p = plan(client, "여비규정 제15조의 일비를 3만원으로 올려줘")
    assert p["reg"]["title"] == "여비규정" and not p.get("reg_missing")
    p = plan(client, "일비를 3만원으로 올려줘")                    # 내규명을 안 적음 — 유사 검색(예전 그대로)
    assert p.get("reg") and not p.get("reg_missing")


@pytest.mark.parametrize("req,name", [
    ("출장비지급규정 제3조의 일비를 3만원으로 올려줘", "출장비지급규정"),
    ("여비규정시행세칙 제2조를 고쳐줘", "여비규정시행세칙"),               # 없는 이름 안의 “여비규정”을 고르지 않는다
    ("「드론운영지침」 제3조를 수정해줘", "드론운영지침"),
])
def test_missing_name_flagged(client, req, name):
    p = plan(client, req)
    assert p["reg_missing"] == name
    assert any("확인 필요" in r and name in r for r in p["reasoning"])


def test_generic_words_are_not_names():
    import reg_agent
    assert reg_agent._named_regs("관련 규정의 일비를 올려줘") == []
    assert reg_agent._named_regs("공공기관의 운영에 관한 법률 시행규칙이 개정됐어") == []
    assert reg_agent._named_regs("복무규정 제14조를 고쳐줘") == ["복무규정"]


def test_screen_marks_check_needed():
    js = (ROOT / "assets" / "reg_agent.js").read_text(encoding="utf-8")
    assert "P.reg_missing?'warn':'ok'" in js and "raArr(P.missing).length||P.reg_missing?'warn':'ok'" in js
    assert "' — 대상 확인 필요'" in js
