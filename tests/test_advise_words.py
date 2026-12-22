"""자문 질의 낱말 — 묻는 말(얼마나)·조건 어미(감봉이면)는 검색어가 아니다."""
import reg_agent as ra


def test_asking_words_are_not_terms():
    _, toks, miss, _ = ra._adv_query("육아휴직 기간은 얼마나 되나요")
    assert "얼마나" not in toks + miss
    _, toks, miss, _ = ra._adv_query("감봉이면 급여가 줄어드나요")
    assert "감봉" in toks and "감봉이면" not in toks + miss


def test_subgroup_pattern():
    assert ra._ADV_SUBGROUP.search("공무정규직관리지침")
    assert not ra._ADV_SUBGROUP.search("인사규정")
