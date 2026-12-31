"""자문: 때를 말하는 낱말(“다음 해로”·“내년으로”)은 찾는 말이 아니고, “이월·넘기다”는 내규 표기 “저축”으로 찾는다."""
import reg_agent as R


def _mains(q):
    S = R.advise_sources(q)
    return S, [(x["reg"], x["no"]) for x in S["sources"] if x["role"] == "main"]


def test_carryover_finds_saving_article_first():
    for q in ("연차휴가를 다음 해로 이월할 수 있나요?", "남은 연차를 내년으로 넘길 수 있나요?"):
        S, mains = _mains(q)
        assert mains[0] == ("복무규정", "29"), (q, mains)
        assert not {"다음", "해로", "내년으로"} & set(S["tokens"])
        assert R._adv_rule_answer(q, S)["conclusion"] == "해당 규정"
