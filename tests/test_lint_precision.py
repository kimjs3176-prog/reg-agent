"""건강검진·조문 나누기 — 여러 기관 공시본에서 되풀이된 오탐과 누락."""
import naegyu_chunks
import reg_chunks


def _nos(ra, t):
    return [(a["no"], a["deleted"]) for a in ra.parse_text(t)["articles"]]


def test_title_containing_je_jo_is_an_article(ra):
    t = "제4조(정의) 뜻은 다음과 같다.\n제5조(내부통제 조직) 조직은 원장과 위원회로 한다.\n제6조(소비자문제 조사) ① 조사한다."
    assert [n for n, _ in _nos(ra, t)] == ["4", "5", "6"]
    for m in (reg_chunks, naegyu_chunks):
        assert [a["no"] for a in m.split_articles(t)] == ["4", "5", "6"]


def test_deleted_article_with_history_notes(ra):
    t = ("제4조(발행인) 원장이 된다. <개정 ’88.12.28> <개정 ’07.3.28>\n제5조 <개정 ’02.3.28> <개정 ’07.3.28> <삭제 ’20.7.31>\n"
         "제6조 ① 삭제 <’22.6.30.>\n② 삭제 <’22.6.30.>\n제7조(저작권) 귀속된다.")
    assert _nos(ra, t)[:2] == [("4", False), ("5", True)] and [n for n, _ in _nos(ra, t)] == ["4", "5", "6", "7"]
    assert ra.parse_text(t)["articles"][0]["body"] == "원장이 된다."          # 두 자리 연도 연혁 표기도 본문이 아니다


def test_untitled_article_only_when_in_sequence(ra):
    assert [n for n, _ in _nos(ra, "제27조(환불) 한다.\n제28조 본 규정에서 정하지 아니한 사항은 관례에 따른다.\n제29조(교육) 한다.")] == ["27", "28", "29"]
    assert [n for n, _ in _nos(ra, "제27조(환불) 이 경우에는\n제28조 규정된 바에 따른다.\n제29조(교육) 한다.")] == ["27", "29"]


def test_other_rules_articles_are_external(ra):
    for s in ("직원이 규정 제24조 각 호에 해당", "공공기관의 운영에 관한 법률 제34조(결격사유)에 해당", "복무규정(제32조)에 의한 인계",
              "「감사사무 처리규칙」(감사원규칙) 제36조 제2항에 따라", "설치와 운영에 관한 법률」 제46조"):
        assert ra.internal_refs(s) == [], s
    assert [r[0] for r in ra.internal_refs("이 규정 제24조와 제3조에 따라")] == ["24", "3"]


def test_range_over_deleted_article_is_fine(ra):
    arts = ra.parse_text("제1조(목적) 정한다.\n제2조(가) 한다.\n제3조 삭제\n제4조(나) 제2조부터 제3조까지를 준용한다.\n제5조(다) 제3조에 따른다.")["articles"]
    bad = [i["no"] for i in ra.lint_articles(arts, title="시험규정") if i["code"] == "ref"]
    assert bad == ["5"]


def test_reg_name_key(ra):
    names = {ra._nk(x): x for x in ("인사규정(3100)", "휴직자 복무관리 지침(3230-2)", "성희롱·성폭력 예방 지침", ra.ORG["org_name"] + " 보안지침")}
    for q in ("인사규정", "휴직자 복무관리지침", "성희롱‧성폭력 예방 지침", ra.ORG["org_name"] + " 인사규정", "보안지침"):
        assert ra._reg_key(q, names) in names, q
    assert ra._reg_key("회계규정", names) not in names


def test_graded_rows_are_not_conflicts(ra, monkeypatch):
    def reg(slug, yrs):
        return {"slug": slug, "title": slug, "articles": [], "addenda": "", "revision": "", "category": "",
                "appendix": "\n".join(f"채용예정 직무분야와 관련된 학사학위 취득 후 {y}년 이상 경력이 있는 자" for y in yrs)}
    regs = [reg("인사규정", (15, 10, 7)), reg("인사규정 시행세칙", (14,))]
    monkeypatch.setattr(ra, "all_regs", lambda: regs)
    monkeypatch.setattr(ra, "_CF", {"key": None, "v": None, "ikey": None, "idx": None})
    v = ra.conflicts()
    assert not v["mismatch"] and not v["differ"]
