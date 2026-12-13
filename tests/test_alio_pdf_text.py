"""알리오 PDF 규정(한국농어촌공사 C0046) 본문 정리 — 실제로 뽑힌 글 일부로 시험한다.
PDF 는 줄 폭·글꼴 구간마다 줄을 끊고(“일비의 2↵분의 1↵을지급하며”), 삭제 조(“제26조 삭 제”)를 띄워 쓰고,
법령명을 줄로 가른다(“「↵국가계약법 시행령」↵제85조의2제1항”)."""
import pytest

import alio

# 여비규정 제9조(일부)·제10조 — 서버가 지금 내놓는 글 그대로
TRAVEL = """여비규정
제9조(일비, 식비, 숙박비의지급) ①일비는여행지역내의현지교통비,
통신비등을말하며,
여행일수
에따라지급한다.
다만,
공용차량을이용하여여행을하는경우에는일비의 2
분의 1
을지급하며숙소
이용이 가능한 교육출장의 경우에는 체제일 일비를 지급하지 아니한다.
(개정 2007.5.25,
2008.1.4,
2009.7.10,
2011.8.102012.12.10.,
2013.5.7.,
2020.1.1.)
④ 숙박비는 숙박 목적에 사용된 경비(부대서비스 이용비용은 제외)로 한정하여 지급한다.
이 경우다음 각 호의 범위에서 추가로 지급할 수 있다.(신설 2011.5.3, 개정 2013.5.7.,
2015.7.1.)
1. 업무의 형편 또는 부득이한 사유로 숙박비 상한액을 초과하여 지출한 때에는 숙박비 상한액의
10
분의 3
이내
2.2
명이상이공동으로숙박하여숙박비를지출하지아니한때에는숙박비상한액의 10
분의 6
이내
⑤ 삭 제
제10조 삭 제
제11조(이전비의 지급대상) ① 이전비는 전보, 파견 또는 소속기구 소재지의 이동으로 근무지가 국내
및국외로변경된경우 임·직원에게지급한다.
"""

# 기술심의위원회규정 — 법령명이 줄로 갈린 인용, 낫표 뒤 인용, 삭제 조, 줄로 갈린 개정 표기
TECH = """기술심의위원회규정
제3조(정의) 이 규정에서 사용하는 용어의 뜻은 다음과 같다.
5. “심의요청부서”
란 해당 안건의심의를요청하는 부서를 말한다.
6. 대형공사 관련 용어는 「국가를 당사자로 하는 계약에 관한 법률 시행령
(이하 “국가계약법시행령”)」제79조제1항의규정을준용한다.
7. 삭 제
제25조(설계평가회의 운영) ④ 기술심의위원장은 기술심의위원회를 개최하기 전에 제1항에 관한 사항을
위원에게알려야한다.
<
개정 2016.1.1.,
2019.12.31.>
⑤ 분과 소위원장은 제3항 및 제4항에서 정한 질의·답변 과정 이후 내실있
는 평가를 위하여 충분한 시간을 확보한 후 전문분야별로 심의위원 간 설계
평가토론회를 반드시 실시하여야한다.
제26조 삭 제
제27조(분과 소위원회 심의의결) ① 분과 소위원장은 다음 각 호의 경우에 심의를 생략할 수 있다.
1. 「
국가계약법 시행령」
제85조의2제1항제1호에 따라 일괄입찰에서 최저가
격으로입찰한자를실시설계적격자로 결정하는경우
2. 「
국가계약법 시행령」
제85조의2제2항제1호에 따라 대안입찰에서 최저가
격으로입찰한자를낙찰자로결정하는 경우
② 제1항에 따른 심의는 제25조에 따른다.
제28조(채점) 심의위원은 채점한다.
"""

# 취업규칙 — 쪽 머리(제목·문서번호·쪽 번호)가 글 사이에 끼어 있다
WORK = """취업규칙
제5조(복무) 직원은 다음 각 호를 지켜야 한다.
6. 직무 외의 영리를 목적으로 하는 업무에 종사하지 아니하며,
사장의 허가없이
취업규칙
401-
2
다른직무를겸하지않을 것
7. 재해그 밖에 비상시에공사의 안전을 위하여최선을 다할것
"""


def _clean(t):
    return alio.pdf_unscramble(alio.pdf_reflow(t))


def _parse(t):
    import reg_agent
    return reg_agent.parse_text(_clean(t))


def test_reflow_joins_broken_numbers_and_phrases():
    out = _clean(TRAVEL)
    assert "일비의 2분의 1을지급하며숙소이용이 가능한" in out             # 수·낱말 중간에서 끊긴 줄은 붙인다(띄어쓰기는 지어내지 않는다)
    assert "①일비는여행지역내의현지교통비, 통신비등을말하며, 여행일수에따라지급한다." in out   # 쉼표 뒤는 한 칸
    assert "(개정 2007.5.25, 2008.1.4, 2009.7.10, 2011.8.10, 2012.12.10., 2013.5.7., 2020.1.1.)" in out
    assert "\n2. 2명이상이공동으로숙박하여" in out                          # “2.2↵명이상” = 제2호 “2명이상”
    assert "\n⑤ 삭제\n제10조 삭제\n" in out                                  # 새 단위(항·조) 앞에서는 잇지 않는다
    assert "다만, 공용차량을" in out and "\n다만," in out                    # 문장이 끝난 줄 뒤는 그대로 둔다


def test_reflow_annotation_header_and_idempotent():
    out = _clean(TECH)
    assert "<개정 2016.1.1., 2019.12.31.>" in out
    assert "1. 「국가계약법 시행령」 제85조의2제1항제1호에 따라 일괄입찰에서 최저가격으로입찰한자를" in out
    assert "「국가를 당사자로 하는 계약에 관한 법률 시행령(이하 “국가계약법시행령”)」제79조제1항" in out
    w = _clean(WORK)
    assert "취업규칙\n401-" not in w and "사장의 허가없이다른직무를겸하지않을 것" in w and w.startswith("취업규칙\n")
    for t in (TRAVEL, TECH, WORK):
        once = _clean(t)
        assert _clean(once) == once                                           # 다시 돌려도 그대로


def test_deleted_articles_are_heads_not_body():
    import reg_agent
    arts = {a["no"]: a for a in _parse(TRAVEL)["articles"]}
    assert arts["10"]["deleted"] and "제10조" not in arts["9"]["body"]
    arts = {a["no"]: a for a in _parse(TECH)["articles"]}
    assert arts["26"]["deleted"] and "제26조" not in arts["25"]["body"]
    # 정리 전 글(띄운 “삭 제”, 조와 붙은 “제8조삭 제”)도 파서가 삭제 조로 읽는다
    p = reg_agent.parse_text("제7조(목적) 목적.\n제8조삭 제\n제9조 삭 제\n제10조 (삭 제)\n제11조(보직) 보직한다.\n② 삭 제")
    by = {a["no"]: a for a in p["articles"]}
    assert [a["no"] for a in p["articles"]] == ["7", "8", "9", "10", "11"]
    assert by["8"]["deleted"] and by["9"]["deleted"] and by["10"]["deleted"] and not by["11"]["deleted"]
    p = reg_agent.parse_text("제25조(운영) 실시하여야한다. 제26조 삭 제\n제27조(의결) 의결한다.")
    assert [(a["no"], a["deleted"]) for a in p["articles"]] == [("25", False), ("26", True), ("27", False)]


def test_split_law_citation_is_not_an_article():
    import reg_agent
    nos = [a["no"] for a in _parse(TECH)["articles"]]
    assert nos == ["3", "25", "26", "27", "28"]
    # 서버가 낱줄로 만든 인용(“「국가계약법 시행령」↵제85조의2↵제1항제1호에 따라”)도 조 머리로 보지 않는다
    t = ("제27조(분과 소위원회 심의의결) ① 다음 각 호의 경우\n1. 「국가계약법 시행령」\n제85조의2\n제1항제1호에 따라 결정하는 경우\n"
         "2. 「국가계약법 시행령」\n제85조의2\n제2항제1호에 따라 결정하는 경우\n제28조(채점) 채점한다.")
    assert [a["no"] for a in reg_agent.parse_text(t)["articles"]] == ["27", "28"]


def test_lint_no_false_ref_after_law_name():
    import reg_agent
    p = _parse(TECH)
    iss = reg_agent.lint_articles(p["articles"], p["addenda"], p["appendix"], title="기술심의위원회규정")
    errs = [i for i in iss if i["level"] == "error" and i["code"] in ("ref", "dup", "order")]
    assert not errs, errs                                                    # 제79조·제85조의2 는 시행령 조문, 제26조는 삭제 조(인용 없음)
    body = "대형공사 관련 용어는 「국가를 당사자로 하는 계약에 관한 법률 시행령(이하 “국가계약법시행령”)」제79조제1항을 준용하고, 국가계약법시행령 제80조와 “국가계약법시행령” 제81조에 따른다."
    assert reg_agent.internal_refs(body) == []
    assert [r[0] for r in reg_agent.internal_refs("제2조에 따른 사항과 「국가계약법 시행령」 제85조･제86조")] == ["2"]


def test_lint_counts_on_pdf_regs_keep_real_errors():
    import reg_agent
    # 잘못 뽑힌 글로 생긴 오류는 사라지되 원문 자체의 오류(① 없이 ②만 있는 조)는 남는다
    t = ("취업규칙\n제19조의2(연차유급휴가의 사용촉진) 공사가 연차휴가의 사용을 촉진하기 위하여 다\n음 각 호의 조치를 한다.\n② 삭 제\n"
         "제19조의3(휴가) 휴가를 준다.")
    p = _parse(t)
    iss = reg_agent.lint_articles(p["articles"], p["addenda"], p["appendix"], title="취업규칙")
    assert any(i["code"] == "hang" and i["no"] == "19의2" for i in iss)


@pytest.mark.skipif(not __import__("conftest").engine_ok(), reason="MCP 엔진(quickjs/node) 필요")
def test_amend_fixed_pdf_text_short_quote():
    from mcp_server import core
    src = _clean(TRAVEL)
    import reg_agent
    art9 = next(a for a in reg_agent.parse_text(src)["articles"] if a["no"] == "9")
    assert "제10조" not in art9["body"]
    new = art9["body"].replace("일비의 2분의 1", "일비의 3분의 1")
    r = core.t_amend_regulation(regulation="여비규정", source_text=src, changes=[{"no": "9", "body": new}],
                                org={"org_name": "한국농어촌공사", "head": "사장"}, documents=False)
    txt = r["amendment_text"]
    assert r["verification"]["ok"], r["verification"]
    assert "제9조제1항 단서 중 “2분의 1" in txt and "“3분의 1" in txt
    assert "공용차량" not in txt and "⑤" not in txt and "제10조" not in txt   # 바뀌지 않은 줄·다른 조는 개정문에 없다


def test_js_parser_reads_spaced_delete_marks():
    """화면·MCP 엔진(assets/reg_agent.js raParse)도 “제10조 삭 제”를 삭제 조로 읽어야 개정문 검증이 파이썬 파서와 맞는다."""
    import json
    import os
    import re
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node 없음")
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "reg_agent.js"), encoding="utf-8").read()
    fn = re.search(r"function raParse\(text\)\{.*?\n\}\n", src, re.S).group(0)
    text = "제9조(일비) ① 지급한다.\n⑤ 삭 제\n제10조 삭 제\n제11조 삭제 <2020.1.1>\n제12조(이전비) 지급한다."
    js = fn + f"\nconst p=raParse({json.dumps(text, ensure_ascii=False)});console.log(JSON.stringify(p.articles.map(a=>[a.no,a.deleted])));"
    out = subprocess.run([node, "-e", js], capture_output=True, text=True, timeout=30, encoding="utf-8")
    assert json.loads(out.stdout) == [["9", False], ["10", True], ["11", True], ["12", False]], out.stderr


def test_running_footer_with_class_code_is_dropped():
    """‘인사0100 - 11’ 같은 분류 번호 쪽 꼬리말 — 줄째 오면 지우고(문장은 이어짐), 예전에 이어 붙은 글에서도 뗀다."""
    import alio
    raw = ("① 학력은 채용직무를 수행하는데 있어 반드시 필요하다고\n인사0700 - 3\n인정할 경우에 한하여 요구할 수 있다.\n"
           "② 다음 각 호와 같다.\n인사0700 - 4\n1. 제1항의 사항\n제6조(기준) 근속년수 - 1년이상\n1100 - 2")
    out = alio.pdf_reflow(raw)
    assert "인사0700" not in out and "1. 제1항의 사항" in out and "근속년수 - 1년이상" in out and "1100 - 2" in out
    glued = ("세부범위는 근무평정 시행시인사0300-2인사담당부서장이 정한다.\n다면평가자인사0300-4는 별표 10에 따라\n"
             "인사0100 - 81. 제1항의 사항\n인사0100 - 1915.>\n위원중이사장이지명한1인인사0100 - 29\n"
             "③ 연차휴가는 15일로 한다.\n경영1100 - 2\n④ 보상금을 지급하지 아니한다.\n100분의 50 - 3 이상")
    fixed = alio.pdf_drop_running_foot(glued)
    assert "시행시인사담당부서장이" in fixed and "다면평가자는" in fixed
    assert "\n1. 제1항의 사항\n15.>\n" in fixed and "지명한1인\n" in fixed
    assert "15일로 한다.\n④ 보상금" in fixed and "100분의 50 - 3 이상" in fixed
    assert alio.pdf_drop_running_foot(fixed) == fixed
    assert alio.pdf_drop_running_foot("지급액은 1100 - 2 원이다.") == "지급액은 1100 - 2 원이다."


def test_kra_split_running_head_preserves_month_and_body_numbers():
    """한국마사회 임원보수규정(알리오 230428) — 쪽머리 뒤 '10월'을 잃지 않는다."""
    raw = """임원보수규정
605-1
제1조(목적) 본문이다.
부칙
이 규정은 2001년9월 7일부터 시행하되, 2001년
임원보수규정
605-5
10월 1일부터 적용한다.
제2조(코드) 본문의 분류코드 605-12를 남겨 둔다.
"""
    cleaned = _clean(raw)
    assert "2001년10월 1일부터 적용한다." in cleaned
    assert "605-5" not in cleaned
    assert "605-12" in cleaned
    assert not alio.pdf_has_joined_running_head(cleaned, "605. 임원보수규정")
    assert alio.pdf_has_joined_running_head(
        "임원보수규정605-4본문.\n2001년임원보수규정605-510월", "605. 임원보수규정"
    )
    assert "605-5" in _clean(raw.replace("605-1", "606-1"))
