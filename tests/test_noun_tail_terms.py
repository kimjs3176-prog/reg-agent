"""조사처럼 끝나는 명사는 자르지 않고, 일부 직군 내규는 뒤로 둔다."""
import naegyu_server as A


def test_noun_tail_kept():
    for w in ("경조휴가", "가나다휴가", "가나다심의", "가나다한도"):
        assert A._int_terms(w) == [w]


def test_subgroup():
    assert A._ask_subgroup("공무정규직 관리지침", "정년은 몇 살") < 1
    assert A._ask_subgroup("공무직 관리지침", "공무직 정년") == 1
    assert A._ask_subgroup("인사규정", "정년") == 1


def test_days_question():
    assert A._ask_days_boost("연차 며칠", "연차유급휴가", "15일의 연차유급휴가를") > 1
    assert A._ask_days_boost("연차 며칠", "연차수당", "연차수당을 지급") < 1
    assert A._ask_days_boost("연차수당", "연차수당", "연차수당을 지급") == 1
