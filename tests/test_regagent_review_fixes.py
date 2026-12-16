"""코드 점검(에이전트 엔진): 오래 걸리는 입력·외부 법령 인용·부칙 머리·삭제 표기·별표 일괄 개정문."""
import time

import notation
import reg_agent as R


def _fast(fn, limit=2.0):
    t0 = time.time()
    out = fn()
    assert time.time() - t0 < limit
    return out


def test_table_grid_rejects_huge_spans_quickly():
    rows = [[{"cs": 20, "rs": 200} for _ in range(20)] for _ in range(100)]
    assert _fast(lambda: R.table_grid(rows)) == (None, 0)
    assert R.table_grid([[{"cs": 1}, {"cs": 2}], [{"cs": 3}]]) == ([[0, 1], [0]], 3)
    assert R.table_grid([[{"rs": 2}, {"cs": 1}], [{"cs": 1}]]) == ([[0, 1], [1]], 2)


def test_long_whitespace_runs_are_fast():
    _fast(lambda: R.parse_text("제1조(목적) 가" + " " * 200000 + "나."))
    _fast(lambda: R.parse_text("제1조(목적) 가" + "　" * 100000 + "나."))
    _fast(lambda: notation.check("가" + " " * 100000 + "나 1~2"))
    assert R._tidy_lines("가 ( 나 ) 다 · 라 」") == ["가 (나) 다·라」"]


def test_external_law_citation_chain_is_not_internal():
    for t in ("「근로기준법」 제60조제1항 및 제2항, 제61조",
              "「공공기관의 운영에 관한 법률」 제2조, 제4조부터 제6조까지 및 제48조",
              "「국가공무원법」 부칙 제9조"):
        assert R.internal_refs(t) == []
    assert [a for a, _, _ in R.internal_refs("「근로기준법」 제60조에 따르고 제5조에 따른다")] == ["5"]
    assert R.retarget_refs("「근로기준법」 제60조제1항 및 제2항, 제6조", {"6": "7"})[1] == 0
    _fast(lambda: R._EXT_GAP_RE.fullmatch(" 제1항" * 200 + " 가"))


def test_wrapped_body_line_starting_with_addenda_word():
    r = R.parse_text("제1조(목적) 목적.\n제2조(위원) 위원은 다음 각 호와 같다.\n1. 위원장\n부칙 제2조에 따른 위원\n제3조(기타) 기타.")
    assert [a["no"] for a in r["articles"]] == ["1", "2", "3"]
    r = R.parse_text("제1조(목적) 가.\n부칙 <제5호, 2020.1.1.>\n이 규정은 시행한다.")
    assert r["addenda"].startswith("부칙")


def test_last_article_titled_like_addenda_stays_when_header_follows():
    r = R.parse_text("제1조(목적) 가.\n제2조(적용례) 이 규정은 직원에게 적용한다.\n부칙\n이 규정은 시행한다.")
    assert [a["no"] for a in r["articles"]] == ["1", "2"]


def test_angle_bracket_deletion():
    r = R.parse_text("제1조(목적) 가.\n제2조(정의) 〈삭제 2020.1.1.〉\n제3조(기타) 나.")
    assert [(a["no"], a["deleted"]) for a in r["articles"]] == [("1", False), ("2", True), ("3", False)]


def test_bulk_appendix_sentence_keeps_particles():
    xs = R._bulk_appx({"appendix": "[별표 1] 결재\n부원장은 결재한다\n부원장 서명"}, "부원장", "총괄이사", True)
    assert R._bulk_appx_sentence(xs[0], "부원장", "총괄이사") == "별표 1 중 “부원장은”을 “총괄이사는”으로 하고, “부원장”을 “총괄이사”로 한다."


def test_impact_range_and_huge_numbers(client):
    t = "제1조(목적) 가.\n[별표 1] 수당표(제1조부터 제999999999조까지 관련)"
    r = _fast(lambda: client.post("/api/regagent/impact", json={"text": t, "moves": {"1": "2"}}), 5)
    assert r.status_code in (200, 400)
    r = client.post("/api/regagent/parse", json={"text": "제1조(목적) 가.\n제" + "1" * 5000 + "조(가) 나."})
    assert r.status_code == 400
