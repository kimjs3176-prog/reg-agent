"""개정 표기 “(개정 2016.10.31.) ① …” 뒤의 ①을 세지 못해 ‘항 번호 순서’ 오류로 잡던 것."""
import reg_agent as ra


def _hang(body):
    return [i["code"] for i in ra.lint_articles([{"no": "33", "title": "징계절차", "body": body}]) if i["code"] == "hang"]


def test_note_before_first_paragraph():
    assert not _hang("(개정 2016.10.31.) ① 가를 한다. (신설 2016.10.31.)\n② 나를 한다.\n③ 다를 한다.")
    assert not _hang("① 가를 한다. (신설 2016.10.31.) ② 나를 한다. <개정 2018.1.1., 2020.1.1.> ③ 다를 한다.")


def test_real_errors_stay():
    assert _hang("① 가를 한다.\n③ 다를 한다.") and _hang("(개정 2016.10.31.) ② 가를 한다.")
