"""검색어의 오타·붙여쓰기 바로잡기 — 내규에 없는 말만, 다른 낱말일 수 있으면 그대로 둔다."""
import reg_talk as T

TEXTS = ["징계 양정 기준을 정한다. 수의계약 금액과 재택근무 신청, 퇴직금 계산 방법을 정한다. 휴가 일수를 준다. 이사 회의 소집과 비용 처리 실비 간담회 위임.",
         "법인카드 사용제한 업종과 숙박비 상한액은 별표와 같다. 인사위원회 구성 방법. 이사 선임, 시험 실시 기간, 위원 위촉",
         "필기시험 응시자와 자격증 소지자, 지사장 임명, 교육기관 지정, 전문요원 위촉."] * 900
FREQ = T.word_freq(TEXTS)


def fix(q):
    return T.fix_words(q, FREQ, lambda w: not any(v.startswith(w) for v in FREQ))


def test_typos():
    assert fix("징게 기준")[0] == "징계 기준"
    assert fix("수이계약은 얼마까지")[0] == "수의계약은 얼마까지"
    assert fix("재탱근무 신청")[1] == [("재탱근무", "재택근무")]
    assert fix("퇴직금 게산")[0] == "퇴직금 계산"


def test_joined_words():
    assert fix("법인카드사용제한")[0] == "법인카드 사용제한"
    assert fix("숙박비상한액")[0] == "숙박비 상한액"
    assert fix("인사위원회구성은")[0] == "인사위원회 구성은"


def test_other_words_are_left_alone():
    for q in ("소비자 보호", "이사장 임기", "교육기간", "전문위원", "휴게 시간", "실기시험", "징계 기준", "궁금합니다", "ABC 123", ""):
        assert fix(q) == (q, []), q


def test_agent_reads_fixed_question(monkeypatch):
    import reg_agent as R
    regs = [{"slug": "a", "title": "인사규정", "articles": [{"no": str(i), "title": "징계", "body": t, "deleted": False} for i, t in enumerate(TEXTS)]}]
    monkeypatch.setattr(R, "all_regs", lambda: regs)
    monkeypatch.setattr(R, "_regs_key", lambda r: None)
    assert R._adv_fix("징게 기준은 무엇인가요")[0] == "징계 기준은 무엇인가요"
    assert R._adv_fix("인사규정 징계 기준")[1] == []
