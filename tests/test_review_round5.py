"""전체 점검(5차)에서 고친 서버·엔진·변환 결함의 회귀 테스트."""
import io
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

import alio
import api_server
import naegyu_orgs
import naegyu_server as N
import reg_agent as R
import reg_import
from mcp_server import core

ROOT = Path(__file__).resolve().parents[1]


# ── 문서 변환 ────────────────────────────────────────────────────────────
def _hwpx(body):
    x = f'<s xmlns:hp="u">{body}</s>'
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("Contents/section0.xml", x)
    return reg_import._blocks_to_text(reg_import._hwpx_blocks(b.getvalue()))


def _docx(body):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="u"><w:body>{body}</w:body></w:document>')
    return reg_import._docx_blocks(b.getvalue())


def test_hwpx_skips_deleted_text_memo_and_hidden_comment():
    t = _hwpx('<hp:p><hp:run><hp:t>일비는 <hp:deleteBegin/>2만원<hp:deleteEnd/><hp:insertBegin/>3만원<hp:insertEnd/>으로 한다.</hp:t></hp:run></hp:p>')
    assert "일비는 3만원으로 한다." in t and "2만원" not in t
    t = _hwpx('<hp:p><hp:run><hp:ctrl><hp:fieldBegin type="MEMO"><hp:subList><hp:p><hp:run><hp:t>김과장 확인</hp:t></hp:run></hp:p></hp:subList></hp:fieldBegin></hp:ctrl>'
              '<hp:ctrl><hp:hiddenComment><hp:subList><hp:p><hp:run><hp:t>숨은 설명</hp:t></hp:run></hp:p></hp:subList></hp:hiddenComment></hp:ctrl>'
              '<hp:t>별표 1<hp:hyphen/>1을 따른다.</hp:t></hp:run></hp:p>')
    assert t.strip() == "별표 1-1을 따른다."


def test_hwpx_unpaired_delete_mark_keeps_body():
    t = _hwpx('<hp:p><hp:run><hp:t>앞 <hp:deleteBegin/>뒤 본문</hp:t></hp:run></hp:p><hp:p><hp:run><hp:t>다음 단락</hp:t></hp:run></hp:p>')
    assert "뒤 본문" in t and "다음 단락" in t


def test_docx_cell_breaks_hyphen_sdt_and_moves():
    r = lambda t: f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>"
    tb = _docx('<w:tbl><w:tr><w:tc><w:p><w:r><w:t>50,000</w:t><w:br/><w:t>30,000</w:t></w:r></w:p></w:tc>'
               f'<w:sdt><w:sdtContent><w:tc>{r("20,000원")}</w:tc></w:sdtContent></w:sdt></w:tr></w:tbl>')
    assert [c["t"] for c in next(b for b in tb if b["type"] == "table")["rows"][0]] == ["50,000 30,000", "20,000원"]
    p = _docx('<w:p><w:r><w:t>제1</w:t><w:noBreakHyphen/><w:t>1호</w:t></w:r><w:moveFrom><w:r><w:t>옮긴 문장</w:t></w:r></w:moveFrom></w:p>')
    assert "".join(b["text"] for b in p) == "제1-1호"
    box = _docx(f'<w:tbl><w:tr><w:tc>{r("제1조(목적) 정한다.")}{r("제2조(적용) 적용한다.")}</w:tc></w:tr></w:tbl>')
    assert [b["text"] for b in box if b["text"]] == ["제1조(목적) 정한다.", "제2조(적용) 적용한다."]


def test_pdf_reflow_keeps_next_item_on_its_own_line():
    assert alio.pdf_reflow("1. 인사규정 별표 1\n2. 보수규정 별표 2\n3. 여비규정").split("\n") == ["1. 인사규정 별표 1", "2. 보수규정 별표 2", "3. 여비규정"]
    assert "50,000\n2. 교통비" in alio.pdf_reflow("1. 통신비 월 50,000\n2. 교통비")
    assert "2017.7.1." in alio.pdf_reflow("이 규정은 2017.\n7.\n1.\n부터 시행한다.")      # 날짜 토막은 그대로 잇는다


def test_alio_notice_page_is_not_remembered_as_no_file(monkeypatch):
    pages = ["<html>시스템 점검 중입니다</html>", '<a href="/download/rulefiledown.json?fileNo=77">여비규정.hwp</a>' + " " * 400]
    monkeypatch.setattr(alio, "_request", lambda *a, **k: (None, pages.pop(0)))
    rule = {"orgId": "C9998", "idx": "r5", "mod": "x"}
    with pytest.raises(alio.AlioError) as e:
        alio.rule_files(rule)
    assert naegyu_orgs._transient(e.value)
    assert alio.rule_files(rule)[0]["fileNo"] == "77"


# ── MCP ─────────────────────────────────────────────────────────────────
def test_norm_changes_nested_title_and_self_citation():
    one = lambda art, body: core._norm_changes([{"article": art, "body": body}])[0][0]
    a = one("제5조", "제5조(위원회의 구성(등)) ① 7명으로 한다.")
    assert a["title"] == "위원회의 구성(등)" and a["body"] == "① 7명으로 한다."
    assert one("5", "제5조제1항에 따른 위원은 정한다.")["body"].startswith("제5조제1항에")
    assert one("5", "제5조 제1항에 따른 위원은 정한다.")["body"].startswith("제5조 제1항에")
    assert one("5", "제5조 ① 위원은 정한다.")["body"].startswith("① ")
    assert one("제5조(위원회의 구성(등))", "① 가.")["article"] == "5"


def test_citation_impact_reads_paragraph_and_rejects_unknown_article():
    a, b = (core.t_citation_impact("여비규정", [x]) for x in ("제15조", "제15조제1항"))
    assert a["summary"] == b["summary"] and a["same_regulation"]
    assert core.t_citation_impact("여비규정", ["제999조"])["success"] is False


def test_get_article_does_not_read_annex_number_as_article():
    c = N.app.test_client()

    def call(art):
        d = c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                 "params": {"name": "get_article", "arguments": {"regulation": "여비규정", "article": art}}}).get_json()
        return d["result"]
    for bad in ("별표 2", "별지 제1호", "제2항"):
        assert call(bad)["isError"], bad
    for ok in ("제15조", "15", "제2장 제5조"):
        assert not call(ok).get("isError"), ok


def test_mcp_token_guessing_by_get_is_counted(monkeypatch):
    from mcp_server import remote
    monkeypatch.setenv("MCP_TOKEN", "secret")
    seen = []
    monkeypatch.setattr(remote, "rate_limited", lambda cost=1: seen.append(cost) or len(seen) > 3)
    c = api_server.app.test_client()
    codes = [c.get("/mcp?token=bad").status_code for _ in range(5)]
    assert codes == [401, 401, 401, 429, 429]


def test_stdio_server_survives_deep_json():
    p = subprocess.run([sys.executable, "-m", "mcp_server.server"], cwd=ROOT, capture_output=True, timeout=60,
                       input=b"[" * 200000 + b'\n{"jsonrpc":"2.0","id":7,"method":"ping"}\n')
    out = [json.loads(x) for x in p.stdout.decode().splitlines() if x.startswith("{")]
    assert out[0]["error"]["code"] == -32700 and out[-1]["id"] == 7


def test_partial_name_does_not_open_other_law(monkeypatch):
    monkeypatch.setattr(api_server, "OC", "x")
    opened = []
    monkeypatch.setattr(api_server, "_fetch_law_root", lambda *a, **k: opened.append(a) and None)
    info = {"mst": "1", "id": "1", "name": "경찰공무원 여비규정 특례", "rank": 2}
    monkeypatch.setattr(api_server, "_lookup_law", lambda n, t="law", timeout=None: dict(info) if t == "law" else {"rank": 99})
    c = api_server.app.test_client()
    c.get("/api/law/articles?name=여비규정")
    assert not opened
    info.update(name="국가를 당사자로 하는 계약에 관한 법률", rank=3)      # 약칭 조회는 그대로 연다
    c.get("/api/law/articles?name=국가계약법")
    assert opened


# ── 조회 서버 ────────────────────────────────────────────────────────────
VERS = [{"법령명한글": "시험법", "법령일련번호": n, "공포일자": a, "시행일자": e, "현행연혁코드": s}
        for n, a, e, s in (("3", "20261101", "20990501", "시행예정"), ("2", "20250601", "20250601", "현행"), ("1", "20240101", "20240101", "연혁"))]


def _law(rows):
    x = "".join(f"<조문단위><조문번호>{n}</조문번호>{f'<조문가지번호>{b}</조문가지번호>' if b else ''}<조문여부>조문</조문여부><조문제목>{t}</조문제목>"
                f"<조문내용>제{n}조{f'의{b}' if b else ''}({t}) {c}</조문내용></조문단위>" for n, b, t, c in rows)
    return ET.fromstring(f"<법령><기본정보><법령명_한글>시험법</법령명_한글><공포일자>20250601</공포일자></기본정보><조문>{x}</조문></법령>")


def _stub_law(monkeypatch, docs):
    monkeypatch.setattr(N, "_law_get_json", lambda *a, **k: {"LawSearch": {"law": [dict(v) for v in VERS]}})
    monkeypatch.setattr(N, "_law_get_xml", lambda path, params, **k: docs[params["MST"]])
    monkeypatch.setattr(N, "_fetch_law_root", lambda *a, **k: docs["2"])
    monkeypatch.setattr(N, "_fanout_limited", lambda: False)
    return N.app.test_client()


def test_history_marks_pending_version_and_current(monkeypatch):
    c = _stub_law(monkeypatch, {k: _law([("16", "", "신고", v)]) for k, v in (("3", "60일"), ("2", "30일"), ("1", "14일"))})
    h = c.get("/api/law/art_history?name=시험법&art_no=16").get_json()["history"]
    assert [(x["type"], x["content"][-3:]) for x in h] == [("시행예정", "60일"), ("현행", "30일"), ("신설", "14일")]
    assert "14일" in c.get("/api/law/prev_article?name=시험법&art_no=16").get_json()["content"]


def test_amendments_tell_branch_articles_apart(monkeypatch):
    new = _law([("16", "", "신고", "30일"), ("16", "2", "과태료", "같다"), ("16", "3", "특례", "새로")])
    c = _stub_law(monkeypatch, {"3": new, "2": new, "1": _law([("16", "", "신고", "14일"), ("16", "2", "과태료", "같다")])})
    a = c.get("/api/law/amendments?name=시험법").get_json()["amended_articles"]
    assert [(x["조문번호"], x["조문가지번호"], x["amend_type"]) for x in a] == [("16", "", "개정"), ("16", "3", "신설")]


def test_malformed_bodies_and_paths_are_4xx():
    c = N.app.test_client()
    deep = "[" * 50000
    for u in ("/api/internal/ask", "/api/org/prepare", "/api/stats/visit"):
        assert 400 <= c.post(u, data=deep, content_type="application/json").status_code < 500, u
    assert c.get("/org-regs/C0046/%00").status_code == 404


def test_prev_versions_cache_overflow(monkeypatch):
    monkeypatch.setattr(naegyu_orgs, "_prev_files_cache", {i: [] for i in range(2000)})
    monkeypatch.setattr(naegyu_orgs, "_alio_rule", lambda *a: {})
    monkeypatch.setattr(naegyu_orgs, "_prev_list", lambda *a: ["v"])
    monkeypatch.setattr(alio, "rule_files", lambda *a, **k: [])
    assert naegyu_orgs.prev_versions("C9999", {"alio_idx": "1"}, 0) == ["v"]


def test_ask_prompt_names_selected_org(monkeypatch):
    monkeypatch.setattr(naegyu_orgs, "selected", lambda: "C9999")
    monkeypatch.setattr(naegyu_orgs, "_read_json", lambda p: {"org": {"name": "시험공단"}})
    assert N._cur_org_name() == "시험공단"
    assert N._ASK_SYSTEM.count("{org}") == 1 and N.ORG["name"] not in N._ASK_SYSTEM


# ── 제·개정 엔진 ─────────────────────────────────────────────────────────
def test_glossary_placeholder_abbreviation(monkeypatch):
    art = {"no": "2", "title": "협약", "body": "협약기관 ○○기업(이하 “○○사”라 한다)은 성실히 이행한다.", "deleted": False}
    regs = [dict(R.all_regs()[0], articles=[art])]
    monkeypatch.setattr(R, "all_regs", lambda *a, **k: regs)
    assert "○○사" not in R.glossary()


def test_terms_accepts_non_string():
    assert api_server.app.test_client().post("/api/regagent/terms", json={"term": 123}).status_code < 500


def test_loc_label_branch_item_and_each():
    a = {"no": "25", "title": "사업", "body": "다음 각 호와 같다.\n7. 가\n7의2. 온실가스\n8. 나"}
    assert R._loc_label(a, a["body"].index("온실")) == "제25조제7호의2"
    s = R._bulk_sentence([("제2조", ("부원장실", "총괄이사실"))] * 2, "부원장실", "총괄이사실")
    assert s == "제2조 중 “부원장실”을 각각 “총괄이사실”로 한다."
    assert "각각" not in R._bulk_sentence([("제2조", ("부원장실", "총괄이사실"))], "부원장실", "총괄이사실")


def test_norm_blocks_keeps_wide_rows():
    t = R._norm_blocks([{"t": "table", "rows": [[{"t": str(i)} for i in range(30)], [{"t": None, "cs": 30}]]}])[0]
    assert t["ncol"] == 30 and [c["t"] for c in t["rows"][0]] == [str(i) for i in range(30)] and t["rows"][1][0]["t"] == ""


def test_law_watch_reports_enforced_and_promulgated_together():
    d = R.law_watch_diff({"시험법": {"ef": "20260101", "next": {"ef": "20260701"}}},
                         {"시험법": {"ef": "20260701", "next": {"ef": "20270101", "anc": "20260620"}}}, {})
    assert sorted(x["kind"] for x in d["changes"]) == ["enforced", "promulgated"]


def test_wrapped_citation_is_not_an_article_head():
    p = R.parse_text("제5조(연차휴가) 휴가를 준다.\n제6조(특례) ① 다음에 따른다.\n제5조(연차휴가)의 휴가일수는 따로 센다.\n② 끝까지 쓴다.")
    assert [a["no"] for a in p["articles"]] == ["5", "6"] and "② 끝까지" in p["articles"][1]["body"]


def test_refs_range_after_connector():
    f = lambda s: [n for n, *_ in R.internal_refs(s)]
    assert f("제3조 및 제5조부터 제8조까지") == ["3", "5", "6", "7", "8"]
    assert f("제3조 및 제5조의12부터 제7조까지")[0] == "3" and "5의1" not in f("제3조 및 제5조의12부터 제7조까지")
    assert f("제3조 및 제15조에 따라") == ["3", "15"]


def test_bracketed_name_is_body_text():
    body = lambda s: R.parse_text(f"제1조(신청) {s}", clean=True)["articles"][0]["body"]
    assert "[규정 개정 신청서]" in body("신청인은 [규정 개정 신청서]를 낸다.")
    assert body("신청한다. [본조신설 2020.03.20.]") == "신청한다."
    assert body("신청한다. [제24조에서 이동 <2020.1.1.>]").startswith("신청한다.") and "이동" not in body("신청한다. [제24조에서 이동, 종전 제3조는 삭제]")


def test_history_cache_follows_text_change(monkeypatch):
    txt = {"v": "새 본문"}
    monkeypatch.setattr(R, "_reg_raw_text", lambda s: txt["v"])
    old = [{"date": "2026-01-01", "label": "", "text": "옛 본문", "src": "git"}]
    monkeypatch.setattr(R, "_hist_backups", lambda s: list(old))
    monkeypatch.setattr(R, "_hist_git", lambda s: [])
    monkeypatch.setattr(R, "_hist_github", lambda s: [])
    assert len(R.reg_versions("r5-시험")) == 1
    old.insert(0, {"date": "2026-02-01", "label": "", "text": "새 본문", "src": "git"})
    txt["v"] = "더 새 본문"
    assert len(R.reg_versions("r5-시험")) == 2
