"""붙여 쓴 서식 이름('휴직신청서')이 그대로 없으면 줄기와 서식 종류가 함께 든 별지를 찾는다."""
import naegyu_server as S


def test_split_form_name(monkeypatch):
    base = {"reg": "복무요령", "kind": "별지", "ref": "", "label": "", "basis": "", "category": ""}
    idx = [dict(base, no="2", title="출산휴가 및 자동육아휴직 신청서"), dict(base, no="3", title="휴직자 복무상황 신고서"),
           dict(base, no="4", title="휴가 신청서")]
    monkeypatch.setattr(S, "_match_forms", lambda *a, **k: [])
    monkeypatch.setattr(S, "_reg_forms_index", lambda: idx)
    assert [h["no"] for h in S._form_name_hits("휴직신청서")] == ["2"]
    assert S._form_name_hits("신청서") == []
