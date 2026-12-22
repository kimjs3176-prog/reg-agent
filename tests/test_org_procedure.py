"""기관 주소(/mcp?org=)의 get_procedure — 그 기관의 내규 관리 규정 조문을 읽어 단계별 절차로 정리한다."""
import json
import os
import shutil

from test_naegyu_orgs import OID, ROOT, _prep, fake_alio, ng  # noqa: F401  (픽스처)

import naegyu_chunks as C
import naegyu_procedure as P


def _rpc(c, url, method, params=None):
    return c.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).get_json()


def _bundled_articles():
    return [{"reg": "내규관리규칙", "label": C.art_label(a["no"]), "art_title": a["art_title"], "body": P.body_of(a["text"])}
            for a in C.iter_chunks(["내규관리규칙"], max_chars=4000) if a["no"] and not a["addenda"] and not a["boiler"]]


def test_extract_phases_from_rules_regulation():
    res = P.extract(_bundled_articles())
    lab = {k: [x["label"] for x in v] for k, v in res.items() if k != "mentions"}
    assert "제34조" in [x["label"] for x in res["mentions"]["audit"]]
    assert "제14조" in lab["draft"]
    assert {"제15조의3", "제15조의4"} <= set(lab["opinion"])
    assert "제16조" in lab["deliberate"] and "제18조" in lab["confirm"] and "제19조" in lab["enforce"]
    assert "제16조의2" in lab["special"]
    # 형식·조직 조문은 단계에 넣지 않는다
    every = {x for v in lab.values() for x in v}
    assert not {"제1조", "제2조", "제5조", "제9조", "제13조"} & every
    by = {x["label"]: x for k, v in res.items() if k != "mentions" for x in v}
    assert "7일 전까지" in by["제14조"]["days"] and "20일 이상" in by["제15조의3"]["days"]
    assert by["제14조"]["who"][:2] == ["주무부서의 장", "내규관리부서의 장"]
    assert "[별지 제3호 서식]에 따라" in by["제14조"]["gist"]      # 개정 표기만 지우고 서식 표기는 남긴다


def test_render_marks_missing_and_minor():
    txt = P.render("농진원", ["내규관리규칙"], P.extract(_bundled_articles()), minor=True)
    assert txt.index("### 1. 입안") < txt.index("의견수렴·사전예고") < txt.index("심의·의결") < txt.index("공포·시행")
    assert "일상감사 (따로 정한 조문은 없고 다른 조문 본문에 나옵니다)" in txt and "### 경미한 변경일 때" in txt and "get_article" in txt
    assert "찾지 못한 단계" not in txt


def test_org_get_procedure_reads_that_orgs_rules(ng, fake_alio):
    c = ng.app.test_client()
    _prep(c)
    import naegyu_orgs
    d = naegyu_orgs.org_dir(OID)
    shutil.copytree(ROOT / "regulations/내규관리규칙", os.path.join(d, "regulations", "사규관리규정"), dirs_exist_ok=True)
    mp = os.path.join(d, "manifest.json")
    man = json.load(open(mp, encoding="utf-8"))
    man.append({"title": "사규관리규정", "slug": "사규관리규정", "category": "규정", "revision": "2026년도 1월 개정"})
    man.append({"title": "감사 운영규정 시행세칙", "slug": "감사_운영규정_시행세칙", "category": "세칙"})   # 일상감사 안내용(이름만)
    json.dump(man, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
    naegyu_orgs._ctx.pop(OID, None)
    try:
        url = f"/mcp?org={OID}"
        r = _rpc(c, url, "tools/call", {"name": "get_procedure", "arguments": {"regulation": "보수규정"}})
        txt = r["result"]["content"][0]["text"]
        assert "## 시험공단 내규 제·개정 절차 — 「사규관리규정」 조문에서 정리" in txt
        assert "「사규관리규정」 제14조(입안)" in txt and "7일 전까지" in txt and "고치려는 내규: 「보수규정」" in txt
        assert "「감사 운영규정 시행세칙」 에서 search_regulations" in txt   # 일상감사 조문이 없으면 감사 규정을 가리킨다
        assert f"org={OID}" in txt                         # 원문 링크도 그 기관 화면으로
        # 기본 기관은 여전히 고정 절차표
        base = _rpc(ng.app.test_client(), "/mcp", "tools/call", {"name": "get_procedure", "arguments": {}})
        assert "사규관리규정" not in base["result"]["content"][0]["text"]
    finally:
        man[:] = [m for m in man if m["title"] not in ("사규관리규정", "감사 운영규정 시행세칙")]
        json.dump(man, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
        shutil.rmtree(os.path.join(d, "regulations", "사규관리규정"), ignore_errors=True)
        naegyu_orgs._ctx.pop(OID, None)


# 실서버 기관(국민연금공단·한국농어촌공사·한국관광공사·창업진흥원·한국임업진흥원·한국공공조직은행) 내규 관리 규정의
# 실제 조문 제목으로 점검한 분류
TITLES = [
    ("입안", "draft"), ("사규안의 입안", "draft"), ("사규안의 제출", "draft"),
    ("입안예고", "opinion"), ("입안예고 방법", "opinion"), ("사규 제ㆍ개정 예고", "opinion"), ("제정 및 개폐 사전예고", "opinion"),
    ("임직원 의견수렴 및 일상감사", "opinion"),
    ("원안의 심사", "review"), ("사규관리부서의 심사", "review"), ("관련부서장과의 협의", "review"), ("부패영향평가", "review"),
    ("소집", "deliberate"), ("구성 및 개최", "deliberate"), ("재심의", "deliberate"), ("제안설명", "deliberate"),
    ("제정권자", "confirm"), ("확정 등", "confirm"), ("규정안의 확정", "confirm"),
    ("효력발생", "enforce"), ("효력의 발생", "enforce"), ("등록", "enforce"), ("사규의 공개", "enforce"), ("등록 및 시행", "enforce"),
    ("심의위원회의 생략", "special"), ("예고의 단축ㆍ생략 요청", "special"),
    ("규정의 등록", "enforce"), ("규정의 확정", "confirm"),
    ("효력의 순위", None), ("구성", None), ("규정교육", None), ("규정집의 배부", None), ("규제입증위원회의 설치", None),
    ("입증위원회 심의", None), ("용어의 정의", None),
]


def test_phase_of_real_titles():
    bad = [(t, want, P.phase_of(t, "본문")) for t, want in TITLES if P.phase_of(t, "본문") != want]
    assert not bad, bad


def test_tail_clause_and_multi_paragraph_gist():
    arts = [{"reg": "제규정관리규정", "label": "제38조", "art_title": "규정시행",
             "body": "이 규정에 정하지 아니한 사항과 이 규정의 시행에 필요한 사항은 원장이 별도로 정하는 바에 따른다."},
            {"reg": "제규정관리규정", "label": "제13조", "art_title": "확정 등",
             "body": "① 규정은 이사회의 의결을 받음으로써 확정된다. ② 규칙 및 예규는 이사장의 결재를 받음으로써 확정된다."}]
    res = P.extract(arts)
    assert [x["label"] for x in res["enforce"]] == []                # 맺음 조문은 시행 단계가 아니다
    g = res["confirm"][0]["gist"]
    assert "① 규정은 이사회의 의결" in g and "② 규칙 및 예규는 이사장의 결재" in g   # 뒤 항의 갈래도 보인다


def test_audit_mention_in_rules_regulation_draft_article():
    # '규정의 입안'의 '정의'를 정의 조문으로 보면 ② 일상감사 요청 문구를 놓친다(창업진흥원 「제규정관리규정」 제9조)
    arts = [{"reg": "제규정관리규정", "label": "제9조", "art_title": "규정의 입안",
             "body": "① 규정의 제정 및 개정 또는 폐지할 경우에는 해당 업무 담당부서장이 작성한다. ② 규정의 제정 및 개정의 경우에는 감사부서에 일상감사를 요청하여야 한다."}]
    res = P.extract(arts)
    assert [x["label"] for x in res["mentions"]["audit"]] == ["제9조"]
    assert "### 2. 일상감사 (따로 정한 조문은 없고" in P.render("창업진흥원", ["제규정관리규정"], res)


def test_partial_extraction_is_flagged():
    arts = [{"reg": "사규관리규정", "label": "제5조", "art_title": "입안", "body": "주무부서의 장이 사규안을 작성한다."}]
    txt = P.render("어느공사", ["사규관리규정"], P.extract(arts))
    assert "⚠ 절차 일부만 정리됨 — 이 규정에서 찾은 단계는 입안뿐입니다" in txt
    full = P.render("농진원", ["내규관리규칙"], P.extract(_bundled_articles()))
    assert "절차 일부만 정리됨" not in full


def test_org_rules_regulation_without_procedure_articles(ng, fake_alio, monkeypatch):
    # 관리 규정은 있으나 절차 조문이 하나도 없으면 '절차 자동 정리 불가 — 절차 조문을 찾지 못함'
    c = ng.app.test_client()
    _prep(c)
    import naegyu_orgs
    d = naegyu_orgs.org_dir(OID)
    slug = os.path.join(d, "regulations", "사규관리규정")
    os.makedirs(slug, exist_ok=True)
    with open(os.path.join(slug, "index.html"), "w", encoding="utf-8") as f:
        f.write("<html><body><p>사규관리규정</p><p>제1조(목적) 이 규정은 사규의 관리에 필요한 사항을 정한다.</p>"
                "<p>제2조(정의) 이 규정에서 쓰는 말의 뜻은 다음과 같다.</p></body></html>")
    mp = os.path.join(d, "manifest.json")
    man = json.load(open(mp, encoding="utf-8"))
    man.append({"title": "사규관리규정", "slug": "사규관리규정", "category": "규정"})
    json.dump(man, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
    naegyu_orgs._ctx.pop(OID, None)
    try:
        r = _rpc(c, f"/mcp?org={OID}", "tools/call", {"name": "get_procedure", "arguments": {}})
        txt = r["result"]["content"][0]["text"]
        assert txt.startswith("⚠ 절차 자동 정리 불가 — 시험공단")
        assert "「사규관리규정」에서 입안·심의·확정·시행 같은 절차 조문을 찾지 못했습니다" in txt
        assert "다른 기관(기본 기관)의 절차를 대신 안내하지 마세요" in txt
    finally:
        man[:] = [m for m in man if m["title"] != "사규관리규정"]
        json.dump(man, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
        shutil.rmtree(slug, ignore_errors=True)
        naegyu_orgs._ctx.pop(OID, None)


def test_numbered_rules_regulation_title_is_found(ng, fake_alio):
    """'203. 제규정관리규정'처럼 앞에 번호가 붙은 이름도 내규 관리 규정으로 찾는다(운영 점검: 한국마사회)."""
    c = ng.app.test_client()
    _prep(c)
    import naegyu_orgs
    d = naegyu_orgs.org_dir(OID)
    shutil.copytree(ROOT / "regulations/내규관리규칙", os.path.join(d, "regulations", "203_제규정관리규정"), dirs_exist_ok=True)
    mp = os.path.join(d, "manifest.json")
    man = json.load(open(mp, encoding="utf-8"))
    man.append({"title": "203. 제규정관리규정", "slug": "203_제규정관리규정", "category": "규정"})
    man.append({"title": "304. 경영관리규정", "slug": "x", "category": "규정"})
    json.dump(man, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
    naegyu_orgs._ctx.pop(OID, None)
    try:
        r = _rpc(c, f"/mcp?org={OID}", "tools/call", {"name": "get_procedure", "arguments": {}})
        txt = r["result"]["content"][0]["text"]
        assert "「203. 제규정관리규정」 조문에서 정리" in txt and "경영관리규정" not in txt
    finally:
        man[:] = [m for m in man if m["slug"] not in ("203_제규정관리규정", "x")]
        json.dump(man, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
        shutil.rmtree(os.path.join(d, "regulations", "203_제규정관리규정"), ignore_errors=True)
        naegyu_orgs._ctx.pop(OID, None)


def test_scanned_rules_regulation_is_reported(ng, fake_alio, monkeypatch):
    """내규 관리 규정이 스캔본이라 불러오지 못했으면 '찾지 못함' 대신 읽지 못한 그 규정과 원본 링크를 알린다(운영 점검: 한국산업은행 내규관리세칙)."""
    c = ng.app.test_client()
    _prep(c)
    import naegyu_orgs
    real = naegyu_orgs.status

    def fake_status(oid):
        st = real(oid)
        st["failed"] = [{"title": "내규관리세칙", "error": "PDF에서 글자를 뽑지 못했습니다(스캔 이미지 PDF일 수 있습니다).",
                         "url": "https://www.alio.go.kr/x", "kind": "perm"},
                        {"title": "직제규정", "error": "스캔", "url": "", "kind": "perm"}]
        return st
    monkeypatch.setattr(naegyu_orgs, "status", fake_status)
    r = _rpc(c, f"/mcp?org={OID}", "tools/call", {"name": "get_procedure", "arguments": {}})
    txt = r["result"]["content"][0]["text"]
    assert "원문 조문을 읽지 못했습니다" in txt and "「내규관리세칙」 https://www.alio.go.kr/x" in txt
    assert "직제규정" not in txt


def test_wongyu_rules_regulation_is_recognised(tmp_path):
    """규정을 '원규'라고 부르는 기관(원규관리규정)도 내규 관리 규정을 찾는다."""
    import naegyu_orgs as O
    assert O._RULES_T.search("원규관리규정") and not O._RULES_T.search("직원규칙")
    src = (ROOT / "naegyu_mcp.py").read_text(encoding="utf-8")
    import re
    rx = re.compile(re.search(r'rx = re\.compile\(r"(\^\(\?:원규[^"]+)"\)', src).group(1))
    assert rx.match("원규관리규정") and rx.match("제규정관리규정")
    m = rx.match("연구원규제심의위원회운영규정")
    assert not m
