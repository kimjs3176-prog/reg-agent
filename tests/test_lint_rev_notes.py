"""다른 기관 공시본 점검: 개정 표기만 남은 삭제 조·괄호 속 개정 표기를 오류·표기 제안으로 잡지 않는다."""
import reg_agent as ra

TEXT = """제1조(목적) 이 세칙은 여비에 관하여 정한다.(2015.3.27. 본조개정)
제2조(지급) ① 여비는 별표에 따라 지급한다.(2015.12.30, 2019.9.24. 본항개정)
② 숙박비는 실비로 지급한다.(2022.12.30. 본항개정)
제3조(2019.9.24. 본조삭제)
제4조(2020. 1. 1. 삭제)
제5조(기준) 2027.1.1.부터 시행한다."""


def _issues(clean):
    d = ra.parse_text(TEXT, clean=clean)
    return d, ra.lint_articles(d["articles"], title="여비세칙")


def test_revision_note_title_is_deleted_article():
    for clean in (True, False):
        d, _ = _issues(clean)
        dele = {a["no"]: a["deleted"] for a in d["articles"]}
        assert dele["3"] and dele["4"], dele
        assert not dele["1"] and not dele["5"]


def test_no_empty_error_and_no_date_hint_for_revision_notes():
    _, res = _issues(False)
    items = res["issues"] if isinstance(res, dict) else res
    msgs = [str(i.get("message") or i.get("msg") or i) for i in items]
    assert not any("비어 있습니다" in m for m in msgs), msgs
    dates = [m for m in msgs if "날짜" in m]
    # 본문 속 진짜 날짜(제5조 2027.1.1.)만 남는다
    assert dates and all("제5조" in m for m in dates), dates
