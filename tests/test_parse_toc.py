"""본문 앞 목차가 있는 내규 — 목차의 ‘부 칙 17’ 줄을 부칙으로 읽어 본문 조문을 모두 놓치던 것(ALIO 기관 원문에서 확인)."""
import reg_agent as R

BODY = """제1조(목적) 이 규정은 여비 지급에 필요한 사항을 정한다.
제2조(여비의 계산) 여비는 일반적인 경로에 따라 계산한다.
제3조(신분(출입)증) 신분증은 원장이 발급한다.
부 칙
이 규정은 2020년 1월 1일부터 시행한다."""


def nos(text):
    return [a["no"] for a in R.parse_text(text)["articles"]]


def test_toc_with_header_and_page_numbers():
    t = "여 비 규 정\n제정 2012. 07. 01\n목 차\n제 1 장 총 칙\n제 1 조 목 적 5\n제 2 조 여비의 계산 5\n제 3 조 신분(출입)증 6\n" \
        "게4조 오타 줄 7\n제 5 조 기 타 8\n부 칙 17\n\n여 비 규 정\n제 1 장 총 칙\n" + BODY
    p = R.parse_text(t)
    assert nos(t) == ["1", "2", "3"] and "2020년 1월 1일" in p["addenda"]
    assert p["chapters"] == ["제 1 장 총 칙"]


def test_toc_without_header():
    t = "판공비류집행기준\n제정 2014.01.01.\n제 1 조 목 적 3\n제 2 조 적용범위 3\n제 3 조 지출한도 3\n부 칙 5\n판공비류집행기준\n" + BODY
    assert nos(t) == ["1", "2", "3"]


def test_dotted_toc_on_one_line():
    t = "승 진 요 령\n제정2014.01.01.\n목 차제1조목 적··························3제2조적용범위·······················3\n" \
        "부 칙·································4\n" + BODY
    assert nos(t) == ["1", "2", "3"]


def test_plain_heading_style_is_not_toc():
    # 조 제목만 줄에 두고 본문을 다음 줄에 쓰는 규정은 그대로(목차로 보지 않는다)
    t = "제1조(목적)\n이 규정은 목적을 정한다.\n제2조(정의)\n이 규정에서 쓰는 말의 뜻은 다음과 같다.\n제3조(적용)\n이 규정은 모두에게 적용한다."
    assert nos(t) == ["1", "2", "3"]
