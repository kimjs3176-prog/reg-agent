"""한 문장 요청에서 고칠 내규·조문 고르기."""
import pytest

import reg_agent as R


def _reg(title, *arts):
    return {"slug": title, "title": title, "category": "규정", "revision": "", "chapters": [],
            "articles": [{"no": n, "title": t, "body": b, "deleted": False} for n, t, b in arts]}


REGS = [
    _reg("기간제근로자 관리세칙", ("6", "사전심사제 운영", "기간제근로자의 사용 기간과 기간제 채용 기간을 심사한다. 육아휴직 대체인력을 포함한다."),
         ("10", "고용기간", "기간제근로자의 고용기간은 2년으로 한다. 육아휴직 대체는 그 기간으로 한다.")),
    _reg("인사규정", ("30", "휴직기간", "육아휴직의 기간은 자녀 1명당 1년 이내로 한다."), ("51", "징계사유의 시효", "징계의결의 요구는 징계사유가 발생한 날부터 3년이 지나면 하지 못한다.")),
    _reg("복무규정", ("21", "특별휴가", "직원이 결혼하거나 사망한 가족이 있으면 특별휴가를 준다."), ("22", "휴가 일수", "휴가 일수의 계산은 달력에 따른다.")),
    _reg("예산지침", ("9", "예산의 이월", "예산은 이월할 수 있다."), ("66", "숙박비의 지급", "국내 여비 가운데 숙박비는 10만원으로 한다.")),
]


@pytest.fixture(autouse=True)
def regs(monkeypatch):
    monkeypatch.setattr(R, "all_regs", lambda: REGS)
    monkeypatch.setattr(R, "_corpus_text", lambda: "".join(r["title"] + a["title"] + a["body"] for r in REGS for a in r["articles"]).replace(" ", ""))
    monkeypatch.setattr(R, "find_reg", lambda slug="", title="": next((r for r in REGS if r["slug"] == slug or r["title"] == title), None))


def _pick(req):
    plan = R.heuristic_plan(req)
    plan.setdefault("intent", req)
    R._resolve_targets(plan, req)
    return plan


@pytest.mark.parametrize("req,reg,no", [
    ("육아휴직 기간을 3년으로 확대", "인사규정", "30"),          # ‘기간’이 ‘기간제’를 끌어오지 않는다
    ("징계 시효를 5년으로 연장", "인사규정", "51"),
    ("경조휴가 일수를 늘려줘", "복무규정", "21"),                 # 용어 사전: 경조휴가 → 특별휴가, ‘일수’만 맞는 조문은 아니다
    ("기간제근로자 고용기간을 1년으로", "기간제근로자 관리세칙", "10"),
])
def test_target(req, reg, no):
    p = _pick(req)
    assert p["reg"]["title"] == reg, p
    assert no in [a["no"] for a in p["articles"]], p


def test_missing_reg_number_is_not_borrowed():
    p = _pick("여비규정 제9조의 숙박비를 12만원으로")
    assert p["reg_missing"] == "여비규정" and not p.get("explicit")
    assert [a["no"] for a in p["articles"]] == ["66"], p
    assert any("조 번호라 쓰지 않고" in x for x in p["reasoning"])


def test_only_generic_words_match_nothing():
    assert not R.similar_search("콘도 이용 일수", target=True)["regs"]
