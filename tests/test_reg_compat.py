"""원본 형식 호환성 판정(reg_compat): 형식·본문 상태 → 높음·보통·낮음, 이유와 조치. 업로드·에이전트가 같은 판정을 쓴다."""
import pathlib

import pytest

import reg_compat as C

ROOT = pathlib.Path(__file__).resolve().parent.parent
BODY = "제1조(목적) 이 규정은 여비 지급에 필요한 사항을 정한다.\n제2조(정의) 이 규정에서 쓰는 말의 뜻은 다음과 같다.\n"


@pytest.mark.parametrize("ext,text,grade,amend,search", [
    (".hwpx", BODY, "high", True, True),
    (".docx", BODY, "high", True, True),
    (".hwp", BODY, "mid", True, True),            # 본문 글자만 뽑음 — 쓸 수 있지만 대조 필요
    (".pdf", BODY, "mid", True, True),
    (".txt", BODY, "mid", True, True),
    (".html", BODY, "mid", True, True),
    (".pdf", "", "low", False, False),            # 스캔본
    (".hwp", "", "low", False, False),            # 암호·배포용
    (".hwpx", "윤리헌장\n우리는 청렴을 실천한다.", "mid", False, True),   # 조 체계가 아닌 문서(형식 문제는 아님)
    (".txt", "1조 목적\n2조 정의", "low", False, True),                  # 조문을 못 나눔
])
def test_grades(ext, text, grade, amend, search):
    a = C.assess(ext, text)
    assert a["grade"] == grade and a["label"] == C.LABEL[grade]
    assert a["can"] == {"view": True, "search": search, "amend": amend}
    assert (a["grade"] == "high") == (not a["why"] and not a["fix"])      # 높음이 아니면 이유와 조치를 반드시 준다
    if grade != "high":
        assert a["fix"] and all(isinstance(x, str) and x for x in a["why"] + a["fix"])


def test_failed_and_source_problems_are_low():
    assert C.assess(".hwp", "", failed=True)["grade"] == "low"
    scan = C.assess(".pdf", "")
    assert any("글자 인식(OCR)" in f for f in scan["fix"]) and any("HWPX" in f for f in scan["fix"])
    garbled = C.assess(".pdf", "제1조(목적) " + "ÃÂ¤Â¥Ã¦Ã§" * 200)      # 깨진 글자
    assert garbled["grade"] == "low" and not garbled["can"]["amend"]
    toc = C.assess(".pdf", "\n".join(f"제{i}조(제목{i})" for i in range(1, 30)))   # 조 제목만
    assert toc["grade"] == "low"


def test_entry_ext():
    assert C.entry_ext({"orig_ext": ".PDF"}) == ".pdf"
    assert C.entry_ext({"original": "/regulations/x/original.hwp"}) == ".hwp"
    assert C.entry_ext({"src": "정관(2025년 개정).hwp"}) == ".hwpx"       # 기본 탑재분은 변환기로 구조까지 살린 것
    assert C.entry_ext({"src": "a.docx"}) == ".docx" and C.entry_ext({}) == "" and C.entry_ext(None) == ""
    assert C.assess("", BODY)["grade"] == "mid"                            # 형식을 모르면 높음으로 치지 않는다


def test_report_api_and_catalog():
    import api_server
    import reg_agent as R
    c = api_server.app.test_client()
    v = R.compat_report()
    assert sum(v["counts"].values()) == len(v["rows"]) == len(R._manifest())
    assert v["counts"]["high"] > 100                                       # 기본 탑재 내규는 대부분 높음
    d = c.get("/api/regagent/compat").get_json()
    assert d["success"] and d["counts"] == v["counts"] and all(r["grade"] != "high" and r["fix"] for r in d["rows"])
    cat = c.get("/api/regagent/catalog").get_json()["regs"]
    assert all(r["compat"] in C.LABEL for r in cat)
    low = {r["slug"] for r in d["rows"]}
    assert {r["slug"] for r in cat if r["compat"] != "high"} <= low


def test_upload_and_screens_are_wired():
    srv = (ROOT / "naegyu_server.py").read_text(encoding="utf-8")
    assert 'conv["compat"] = reg_compat.assess(' in srv and srv.count('"compat": conv["compat"]') == 2   # 두 응답 모두
    up = (ROOT / "upload.html").read_text(encoding="utf-8")
    assert "q.compat=data.compat" in up and "cpSummary()" in up and "cp-guide" in up
    for f in ("assets/reg_agent.js", "assets/agent/reg_agent.js"):
        js = (ROOT / f).read_text(encoding="utf-8")
        assert "/api/regagent/compat" in js and "function raCompatBox()" in js and 'id="raAmendCompat"' in js


def test_alio_source_gets_no_reupload_advice():
    """알리오 공시본은 사용자가 다시 올릴 수 없다 — 원본 확인 안내만 준다."""
    import reg_compat
    a = reg_compat.assess(".hwp", "제1조(목적) 이 규정은 …\n제2조(정의) …", source="alio")
    assert a["grade"] == "mid" and a["fix"] == [reg_compat.FIX_ALIO]
    b = reg_compat.assess(".hwp", "제1조(목적) 이 규정은 …\n제2조(정의) …")
    assert b["fix"] and reg_compat.FIX_ALIO not in b["fix"]


def test_zip_is_named_and_mid():
    import reg_compat
    a = reg_compat.assess(".zip", "제1조(목적) 이 규정은 …\n제2조(정의) …")
    assert a["format"] == "압축 파일(ZIP)" and a["grade"] == "mid"
