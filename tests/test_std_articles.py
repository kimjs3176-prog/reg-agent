"""AI 키 없이 만드는 제정안: 담을 내용을 적지 않아도 내규 성격에 맞는 표준 조로 채우고, 목적 문장이 겹치지 않는다."""
import reg_agent as R


def _d(title, purpose="", **kw):
    d = R.template_enact({"title": title, "purpose": purpose, **kw})
    arts = [{**a, "deleted": False} for a in d["articles"]]
    assert [a["no"] for a in arts] == [str(i + 1) for i in range(len(arts))]
    assert not [i for i in R.lint_articles(arts, "\n".join(d["addenda"]), "", title) if i.get("level") in ("err", "error")]
    return d, [a["title"] for a in arts], "\n".join(a["body"] for a in arts)


def test_board():
    _, t, body = _d("인공지능윤리위원회 운영지침")
    assert t[3:7] == ["설치 및 기능", "구성", "임기", "회의"] and "재적위원 과반수의 출석" in body


def test_thing_and_procedure():
    _, t, body = _d("공용 전기자전거 관리지침", "공용 전기자전거의 대여와 반납 기준")
    assert "분실·훼손" in t and "공용 전기자전거를 사용하려는 직원은" in body
    _, t, body = _d("재택근무 운영지침")
    assert "신청" in t and "재택근무를 하려는 직원은" in body and "분실·훼손" not in t


def test_purpose_tail_is_not_repeated():
    for p in ("동반 출근의 절차를 정함", "동반 출근의 절차를 마련하기 위함", "동반 출근의 절차에 관한 사항을 정함", "동반 출근의 절차"):
        d, _, _ = _d("반려동물 동반 출근 지침", p)
        assert "동반 출근의 절차에 필요한 사항을 정함을 목적으로" in d["articles"][0]["body"], p


def test_given_contents_are_kept_as_is():
    _, t, _ = _d("재택근무 운영지침", contents="대상자\n보안 서약")
    assert t[3:] == ["대상자", "보안 서약", "세부사항"]
