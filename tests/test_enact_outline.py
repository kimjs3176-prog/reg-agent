"""제정 초안: 다른 기관 규정의 조 구성(목차)·고른 조문을 표준 골격과 AI 요청에 반영하고 조별 출처를 남긴다."""
import json

OUT = [{"org": "가공사", "reg": "드론 운영지침", "toc": ["제1조(목적)", "제2조(정의)", "제3조(운영책임자)", "제4조(비행 승인)", "제5조(보험 가입)", "제6조(사고 보고)", "제7조(세부사항)"]},
       {"org": "나공단", "reg": "무인비행장치 관리규정", "toc": ["제1조(목적)", "제2조(적용범위)", "제3조(운영책임자)", "제4조(비행승인)", "제5조(안전점검)", "제6조(사고보고)", "제7조(교육)"]},
       {"org": "다재단", "reg": "드론 관리지침", "toc": ["제1조(목적)", "제2조(운영책임자 등)", "제3조(보험가입)", "제4조(사고 보고)"]}]


def test_outline_common_sections(ra):
    secs = ra.outline_sections(OUT)
    assert [g["title"] for g in secs] == ["운영책임자", "비행 승인", "보험 가입", "사고 보고"]   # 2곳 이상 공통만, 원래 순서
    assert len(secs[0]["orgs"]) == 3 and "다재단 「드론 관리지침」 제2조" in secs[0]["refs"]
    one = ra.outline_sections(OUT[:1])                     # 한 곳뿐이면 그 기관의 조(표준 조 제외)
    assert [g["title"] for g in one] == ["운영책임자", "비행 승인", "보험 가입", "사고 보고"]
    assert ra.outline_sections([{"org": "x", "toc": ["잘못된 줄"]}]) == []


def test_template_uses_outline_and_refs(ra):
    d = ra.template_enact({"title": "업무용 드론 운영지침", "purpose": "업무용 드론의 안전한 운영",
                           "contents": "운영책임자: 부서별 드론 운영책임자를 지정", "outline": OUT,
                           "refs": [{"org": "나공단", "reg": "무인비행장치 관리규정", "no": "5", "title": "안전점검", "body": "…", "src": "alio"}]})
    titles = [a["title"] for a in d["articles"]]
    assert titles == ["목적", "정의", "적용범위", "운영책임자", "비행 승인", "보험 가입", "사고 보고", "안전점검", "세부사항"]
    by = {a["title"]: a for a in d["articles"]}
    assert by["운영책임자"]["src"].startswith("다른 기관 3곳 공통")          # 주요 내용에 있던 조에는 출처만
    assert "나공단 「무인비행장치 관리규정」 제5조" in by["안전점검"]["src"]    # 직접 고른 조문은 한 곳이어도 조로
    assert "○○" in by["비행 승인"]["body"] and "가공사" not in by["비행 승인"]["body"]   # 본문을 옮겨 쓰지 않는다
    assert [s["title"] for s in d["sources"]] == ["운영책임자", "비행 승인", "보험 가입", "사고 보고", "안전점검"]
    plain = ra.template_enact({"title": "업무용 드론 운영지침", "purpose": "x"})
    assert plain["sources"] == [] and not any(a.get("src") for a in plain["articles"])   # 표준 조에는 다른 기관 출처가 없다


def test_ai_enact_gets_outline_and_drops_invented_sources(ra, monkeypatch):
    seen = {}

    def gen(provider, key, mdl, system, user, **kw):
        seen["user"] = user
        return json.dumps({"title": "업무용 드론 운영지침", "articles": [
            {"no": "1", "title": "목적", "body": "가.", "src": ""},
            {"no": "2", "title": "비행 승인", "body": "나.", "src": "가공사 「드론 운영지침」 제4조"},
            {"no": "3", "title": "보험", "body": "다.", "src": "없는공사 「규정」 제9조"}],
            "addenda": ["이 지침은 발령한 날부터 시행한다."], "reason": {"purpose": "p", "main": []}, "notes": []}, ensure_ascii=False), ""
    monkeypatch.setitem(ra._CTX, "ai_generate", gen)
    monkeypatch.setitem(ra._CTX, "default_model_for", lambda p, k: "m")
    d, err = ra.ai_enact({"title": "업무용 드론 운영지침", "purpose": "x", "provider": "gemini", "api_key": "k", "outline": OUT})
    assert "[다른 기관 같은 종류 규정의 조 구성]" in seen["user"] and "가공사 「드론 운영지침」: 제1조(목적)" in seen["user"]
    srcs = {s["title"]: s["src"] for s in d["sources"]}
    assert srcs == {"비행 승인": "가공사 「드론 운영지침」 제4조"}     # 받은 자료에 없는 기관은 지운다


def test_template_scope_uses_purpose(ra):
    d = ra.template_enact({"title": "업무용 드론 운영지침", "purpose": "업무용 드론의 안전한 운영"})
    scope = next(a for a in d["articles"] if a["title"] == "적용범위")
    assert scope["body"].startswith("업무용 드론의 안전한 운영에 관하여") and "○○" not in scope["body"]
    d2 = ra.template_enact({"title": "○○ 운영규칙"})                      # 내규명에서도 뽑을 수 없으면 자리표시
    assert next(a for a in d2["articles"] if a["title"] == "적용범위")["body"].startswith("○○에 관하여")


def test_template_purpose_from_title(ra):
    """제정 목적을 비우면 내규명에서 뽑아 목적·적용범위·세부사항·제정 이유의 ○○을 채운다(수동 입력 줄이기)"""
    assert ra._purpose_of("업무용 드론 운영지침") == "업무용 드론 운영"
    assert ra._purpose_of("개인정보 보호규정") == "개인정보 보호"
    assert ra._purpose_of("보안업무 시행세칙") == "보안업무"
    assert ra._purpose_of("기록물 관리에 관한 규정") == "기록물 관리"
    assert ra._purpose_of("규정") == "○○" and ra._purpose_of("○○ 운영규칙") == "○○"
    d = ra.template_enact({"title": "업무용 드론 운영지침"})
    txt = "\n".join(a["body"] for a in d["articles"] if a["title"] in ("목적", "적용범위", "세부사항"))
    assert "○○" not in txt and "업무용 드론 운영에 필요한 사항" in txt
    assert d["reason"]["purpose"].startswith("업무용 드론 운영에 필요한")
    assert ra.template_enact({"title": "업무용 드론 운영지침", "purpose": "드론 안전"})["articles"][0]["body"].count("드론 안전") == 1   # 적은 목적이 우선


def test_bulk_sentence_same_article_no_double_space(ra):
    """앞 문장과 같은 조의 본문 전체를 고칠 때 “같은 조  중”처럼 빈칸이 두 번 들어가지 않는다"""
    s = ra._bulk_sentence([("제7조제2항", ("기획운영본부", "경영지원실")), ("제13조의 제목", ("기획운영본부", "경영지원실")),
                           ("제13조", ("기획운영본부는", "경영지원실은"))], "기획운영본부", "경영지원실")
    assert "  " not in s and "같은 조 중 “기획운영본부는”을 “경영지원실은”으로 한다." in s, s


def test_addenda_date_check(ra):
    """제·개정안 부칙: 달력에 없는 시행일은 오류, 이미 지난 시행일은 소급인지 확인(경과조치 날짜는 보지 않음)"""
    import datetime as dt
    t = dt.date(2026, 11, 3)
    f = lambda a: [(i["level"], i["code"]) for i in ra._addenda_date_issues(a, t)]
    assert f("이 규정은 2026년 1월 1일부터 시행한다.") == [("warn", "addate")]
    assert f("이 규정은 2026년 2월 30일부터 시행한다.") == [("error", "addate")]
    assert f("이 규정은 2027. 1. 1.부터 시행한다.") == [] and f("이 규정은 발령한 날부터 시행한다.") == []
    assert f("제1조(시행일) 이 규정은 발령한 날부터 시행한다.\n제2조(경과조치) 2024년 3월 31일까지 존치한다.") == []


def test_lint_text_mode_reports_past_effective(client):
    r = client.post("/api/regagent/lint", json={"text": "제1조(목적) 이 규정은 목적을 정한다.", "addenda": "이 규정은 2020년 1월 1일부터 시행한다.", "title": "시험규정"}).get_json()
    assert any(i["code"] == "addate" and i["level"] == "warn" for i in r["issues"])


def test_plan_marks_explicit_articles(client):
    """조를 적은 요청은 계획에 explicit 표시 — 에이전트가 다른 기관 조사를 건너뛰고 그 조만 고친다"""
    p = client.post("/api/regagent/plan", json={"request": "여비규정 제15조의 일비를 3만원으로 올려줘"}).get_json()["plan"]
    assert p.get("explicit") is True and [a["no"] for a in p["articles"]] == ["15"]
    q = client.post("/api/regagent/plan", json={"request": "여비규정에서 여비를 출장비로 바꿔줘"}).get_json()["plan"]
    assert not q.get("explicit")


def test_plan_enact_splits_purpose_clause(ra):
    """“…하기 위해 ○○지침을 새로 만들어줘” — 목적 구절은 목적(명사구)으로, 내규명은 나머지에서"""
    p = ra.heuristic_plan("업무용 드론을 안전하게 운영하기 위해 드론 운영지침을 새로 만들어줘")
    assert (p["title"], p["purpose"], p["background"]) == ("드론 운영지침", "업무용 드론의 안전한 운영", "업무용 드론을 안전하게 운영하기")
    assert ra.heuristic_plan("개인정보 유출을 막기 위해 개인정보 처리지침을 새로 만들어줘")["purpose"] == "개인정보 유출 방지"
    assert ra.heuristic_plan("재택근무를 제도화하려고 재택근무 운영규정을 새로 만들어줘")["purpose"] == "재택근무의 제도화"
    q = ra.heuristic_plan("업무용 드론 운영지침 제정해줘")
    assert q["title"] == "업무용 드론 운영지침" and "background" not in q
