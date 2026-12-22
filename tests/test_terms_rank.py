"""여러 낱말 검색: 조 제목이 맞는 규정을 앞에, 긴 규정은 맞는 조문이 든 구간을 보낸다."""
import naegyu_server as S


def _run(monkeypatch, regs, terms):
    monkeypatch.setattr(S, "_load_reg_manifest", lambda: [{"slug": k, "title": k} for k in regs])
    monkeypatch.setattr(S, "_reg_body_text", lambda slug: regs[slug])
    monkeypatch.setattr(S, "_int_term_group", lambda t: [t])
    return S._int_terms_hits(terms)


def test_article_title_first(monkeypatch):
    regs = {
        "행동강령": "\n제1조(목적) 징계 종류\n제2조(처분) 징계 종류 징계 종류\n제3조(기타) 징계 종류",
        "인사규정": "\n제1조(목적) 인사\n제46조(징계의 종류) 징계는 다음과 같다.",
        "부칙만": "\n제1조(목적) 징계 종류\n부 칙 <2020. 1. 1.>\n제2조(징계의 종류) 다른 규정 개정",
    }
    got = [h["title"] for h in _run(monkeypatch, regs, ["징계", "종류"])]
    assert got[0] == "인사규정" and set(got) == set(regs)


def test_reg_name_counts_as_title(monkeypatch):
    regs = {"정관": "\n제1조(목적) 이사회 소집\n제2조(회의) 이사회 소집",
            "이사회규정": "\n제1조(목적) 이사회\n제7조(소집) 이사회는 소집한다."}
    assert _run(monkeypatch, regs, ["이사회", "소집"])[0]["title"] == "이사회규정"


def test_long_reg_sends_matching_part(monkeypatch):
    long = "\n제1조(목적) 인사\n" + "\n".join(f"제{i}조(가나) " + "다" * 200 for i in range(2, 150)) \
        + "\n제150조(징계의 종류) 정답 조문\n" + "라" * 3000
    body = _run(monkeypatch, {"인사규정": long}, ["징계", "종류"])[0]["content"]
    assert len(body) <= 20000 and "제150조(징계의 종류) 정답" in body and body.startswith("제")
    assert S._terms_excerpt("가" * 30000, -1) == "가" * 20000


def test_anchor_prefers_rare_word(monkeypatch):
    monkeypatch.setattr(S, "_onto_concept", lambda t: None)
    assert S._ask_anchors(["재택근무", "신청"], {"재택근무": 1, "신청": 90}, 1000) == {"재택근무"}
    assert S._ask_anchors(["신청"], {"신청": 90}, 1000) == set()
    assert S._ask_anchors(["없는말"], {}, 1000) == set()


def test_split_words_read_as_concept(monkeypatch):
    monkeypatch.setattr(S, "_int_terms", lambda q: q.split())
    monkeypatch.setattr(S, "_onto_concept", lambda t: {"label": "특별휴가"} if t == "경조사휴가" else None)
    monkeypatch.setattr(S, "_int_term_group", lambda t: ["경조사휴가", "특별휴가"] if t == "경조사휴가" else [t])
    assert "특별휴가" in S._ask_terms("경조사 휴가")


def test_preview_skips_deleted_items():
    t = "인사규정 제32조(징계의 종류) ① 견책으로 한다. ② <삭제> (2016.10.31.) ③ <삭제> ④ 경징계란 감봉. 2. 삭제 <2020.1.1.> 3. 삭제할 자료"
    p = S._ask_cand({"reg": "인사규정", "art": "32", "art_title": "징계의 종류", "text": t, "src": "k"})["preview"]
    assert "②" not in p and "③" not in p and "④ 경징계란" in p and "2." not in p and "3. 삭제할 자료" in p
