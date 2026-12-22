"""제정 지시에서 내규명을 읽고, AI 없이 쓰는 표준 조문을 성격에 맞게 고른다."""
import pytest

import reg_agent as R

REGS = [{"slug": "a", "title": "여비규정", "articles": [{"no": "5", "title": "출장 여비", "body": "출장 여비는 별표와 같다.", "deleted": False}]},
        {"slug": "b", "title": "복무규정", "articles": [{"no": "9", "title": "휴가", "body": "휴가는 다음과 같다.", "deleted": False}]}]


@pytest.fixture(autouse=True)
def _regs(monkeypatch):
    monkeypatch.setattr(R, "all_regs", lambda: REGS)


@pytest.mark.parametrize("req,title", [
    ("여비규정 시행세칙을 새로 만들어줘", "여비규정 시행세칙"),
    ("기록물 관리 규정 시행세칙 제정", "기록물 관리 규정 시행세칙"),
    ("임직원 행동강령 제정", "임직원 행동강령"),
    ("드론 운영지침 신설", "드론 운영지침"),
    ("직원들이 드론을 안전하게 쓰도록 규정 만들어줘", "드론 운영규정"),
    ("생성형 AI 사용에 대한 내규가 필요해", "생성형 AI 사용 지침"),
    ("사무실 냉난방 기준을 새로 정하고 싶어", "사무실 냉난방 기준"),
])
def test_new_regulation_names(req, title):
    p = R.heuristic_plan(req)
    assert (p["mode"], p["title"]) == ("enact", title)
    assert "에 관한에" not in p["purpose"]


@pytest.mark.parametrize("req", ["휴가 기준을 새로 정해줘", "출장 관련 규정이 없어서 불편해", "복무규정에 재택근무 관련 규정이 필요해", "여비규정 숙박비 기준을 새로 정해줘"])
def test_existing_subjects_stay_amendments(req):
    assert R.heuristic_plan(req)["mode"] == "amend"


def _titles(name, **b):
    d = R.template_enact({"title": name, **b})
    for a in d["articles"]:                                  # 조문이 가리키는 조가 실제로 있고 앞에 있다
        for n in R.re.findall(r"제(\d+)조에", a["body"]):
            assert int(n) < int(a["no"]), (name, a["no"], n)
    return [a["title"] for a in d["articles"]], d


def test_standard_articles_by_kind():
    assert {"지원 대상", "정산", "지원 중지 및 환수"} <= set(_titles("직원 동호회 지원 지침")[0])
    assert {"포상 대상", "추천", "포상의 취소"} <= set(_titles("사내 제안 포상 규정")[0])
    assert {"교육계획", "이수 관리"} <= set(_titles("신입직원 교육훈련 지침")[0])
    t, d = _titles("업무용 노트북 관리지침", purpose="업무용 노트북에 관한 사항")
    assert "분실·훼손" in t and "업무용 노트북 관리에 필요한" in d["articles"][0]["body"] and "“업무용 노트북”이란" in d["articles"][1]["body"]


def test_own_similar_articles_do_not_empty_the_draft():
    """우리 기관 조문을 참고로 골랐을 뿐이면 표준 조를 그대로 채운다."""
    assert len(_titles("반려동물 동반 출근 규정", refs=[{"reg": "시설 운영 규정", "no": "15", "title": "동반시설", "body": "…"}])[0]) >= 8


def test_topic_words():
    assert R._topic_words("직원 동호회 지원 지침") == ["동호회"]
