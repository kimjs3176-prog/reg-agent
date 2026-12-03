"""기관 주소(/regs/mcp?org=)의 get_procedure — 그 기관의 내규 관리 규정 조문을 읽어 단계별 절차로 정리한다."""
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
        url = f"/regs/mcp?org={OID}"
        r = _rpc(c, url, "tools/call", {"name": "get_procedure", "arguments": {"regulation": "보수규정"}})
        txt = r["result"]["content"][0]["text"]
        assert "## 시험공단 내규 제·개정 절차 — 「사규관리규정」 조문에서 정리" in txt
        assert "「사규관리규정」 제14조(입안)" in txt and "7일 전까지" in txt and "고치려는 내규: 「보수규정」" in txt
        assert "「감사 운영규정 시행세칙」 에서 search_regulations" in txt   # 일상감사 조문이 없으면 감사 규정을 가리킨다
        assert f"org={OID}" in txt                         # 원문 링크도 그 기관 화면으로
        # 기본 기관은 여전히 고정 절차표
        base = _rpc(ng.app.test_client(), "/regs/mcp", "tools/call", {"name": "get_procedure", "arguments": {}})
        assert "사규관리규정" not in base["result"]["content"][0]["text"]
    finally:
        man[:] = [m for m in man if m["title"] not in ("사규관리규정", "감사 운영규정 시행세칙")]
        json.dump(man, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
        shutil.rmtree(os.path.join(d, "regulations", "사규관리규정"), ignore_errors=True)
        naegyu_orgs._ctx.pop(OID, None)
