"""서버 키로 /api/regagent/* AI를 부를 때만 IP별 분당 상한(SERVER_AI_PER_MIN, 기본 6)이 걸리는지.

· 서버 키(본문 api_key 없음 + 환경 키) 호출은 상한을 넘으면 429 + Retry-After.
· 본문 api_key(사용자 키) 호출은 세지 않는다.
· AI를 안 부르는 호출(ai:false·키 없음·규칙만)은 세지 않는다.
"""
import json
import time

import pytest

import reg_agent as ra

PLAN_REQ = "여비규정 제15조의 일비를 3만원으로 올려줘"
DRAFT_BODY = {"title": "업무용 드론 운영지침", "purpose": "업무용 드론의 안전한 운영"}
REVIEW_BODY = {"text": "제1조(목적) 이 규정은 업무용 드론의 안전한 운영에 관하여 필요한 사항을 정한다.",
               "title": "업무용 드론 운영지침", "ai": True}
ADVISE_BODY = {"question": "여비규정 제15조의 일비는 얼마인가요?"}


@pytest.fixture(autouse=True)
def _reset_rate(monkeypatch):
    """상한 표는 모듈 전역 — 시험마다 비운다. 상한은 2회로 낮추고 서버 키를 둔다."""
    ra._SERVER_AI_RATE.clear()
    monkeypatch.setenv("SERVER_AI_PER_MIN", "2")
    monkeypatch.setenv("GEMINI_API_KEY", "server-key")
    monkeypatch.delenv("VERCEL", raising=False)
    now = time.time() // 60 * 60 + 5                         # 상한은 ‘분’ 칸으로 센다 — 시험 도중 분이 바뀌어 새로 세지 않게 시계를 멈춘다

    class _Clock:
        def __getattr__(self, k):
            return getattr(time, k)

        def time(self):
            return now
    monkeypatch.setattr(ra, "time", _Clock())
    yield
    ra._SERVER_AI_RATE.clear()


@pytest.fixture()
def _fake_ai(monkeypatch):
    calls = []

    def gen(provider, key, mdl, system, user, **kw):
        calls.append((provider, key))
        if "작업 계획 담당" in system:
            return json.dumps({"mode": "advise", "why": "test"}, ensure_ascii=False), ""
        if "자문 담당" in system:
            return json.dumps({"conclusion": "가능", "answer": "가능합니다 [1].",
                               "basis": [{"src": 1, "point": "일비"}], "conditions": [],
                               "caveats": [], "followups": []}, ensure_ascii=False), ""
        if "심의위원회 간사" in system:
            return json.dumps({"opinions": {}, "delegation": "", "overall": "ok"}, ensure_ascii=False), ""
        return json.dumps({"title": "업무용 드론 운영지침",
                           "articles": [{"no": "1", "title": "목적", "body": "가.", "src": ""}],
                           "addenda": ["이 지침은 발령한 날부터 시행한다."],
                           "reason": {"purpose": "p", "main": []}, "notes": []}, ensure_ascii=False), ""
    monkeypatch.setitem(ra._CTX, "ai_generate", gen)
    monkeypatch.setitem(ra._CTX, "default_model_for", lambda p, k: "m")
    return calls


def test_plan_server_key_limited_to_429(client, _fake_ai):
    r1 = client.post("/api/regagent/plan", json={"request": PLAN_REQ})
    r2 = client.post("/api/regagent/plan", json={"request": PLAN_REQ})
    assert r1.status_code == 200 and r2.status_code == 200
    assert len(_fake_ai) == 2                                # 상한 2회까지만 AI를 부른다
    r3 = client.post("/api/regagent/plan", json={"request": PLAN_REQ})
    assert r3.status_code == 429
    assert r3.get_json()["success"] is False
    assert 1 <= int(r3.headers["Retry-After"]) <= 60
    assert len(_fake_ai) == 2                                # 3번째는 AI를 부르기 전에 막힌다


def test_user_key_not_limited(client, _fake_ai):
    body = {"request": PLAN_REQ, "provider": "gemini", "api_key": "user-key"}
    for _ in range(4):
        r = client.post("/api/regagent/plan", json=body)
        assert r.status_code == 200
    assert len(_fake_ai) == 4                                # 사용자 키는 세지 않는다
    assert all(k == "user-key" for _, k in _fake_ai)


def test_plan_without_any_key_not_limited(client, monkeypatch, _fake_ai):
    monkeypatch.delenv("GEMINI_API_KEY")
    for _ in range(3):
        r = client.post("/api/regagent/plan", json={"request": PLAN_REQ})
        assert r.status_code == 200
    assert _fake_ai == []                                    # 키가 없으면 AI를 안 부른다(규칙 기반 계획)


def test_review_ai_false_not_limited(client, _fake_ai):
    body = dict(REVIEW_BODY, ai=False)
    for _ in range(3):
        r = client.post("/api/regagent/review", json=body)
        assert r.status_code == 200
    assert _fake_ai == []                                    # ai:false면 규칙 점검만 한다


def test_review_server_key_limited(client, _fake_ai):
    assert client.post("/api/regagent/review", json=REVIEW_BODY).status_code == 200
    assert client.post("/api/regagent/review", json=REVIEW_BODY).status_code == 200
    r = client.post("/api/regagent/review", json=REVIEW_BODY)
    assert r.status_code == 429 and r.headers.get("Retry-After")
    assert len(_fake_ai) == 2


def test_draft_server_key_limited(client, _fake_ai):
    assert client.post("/api/regagent/draft", json=DRAFT_BODY).status_code == 200
    assert client.post("/api/regagent/draft", json=DRAFT_BODY).status_code == 200
    r = client.post("/api/regagent/draft", json=DRAFT_BODY)
    assert r.status_code == 429 and r.headers.get("Retry-After")
    assert len(_fake_ai) == 2


def test_draft_without_any_key_falls_back_to_template(client, monkeypatch, _fake_ai):
    monkeypatch.delenv("GEMINI_API_KEY")
    r = client.post("/api/regagent/draft", json=DRAFT_BODY)
    assert r.status_code == 200 and r.get_json()["success"] is True
    assert _fake_ai == []                                    # 키가 없으면 표준 골격 — 상한과 무관


def test_advise_server_key_limited(client, _fake_ai):
    assert client.post("/api/regagent/advise", json=ADVISE_BODY).status_code == 200
    assert _fake_ai, "자문 근거 조문을 찾지 못해 AI를 부르지 않았다 — 시험 전제 확인 필요"
    assert client.post("/api/regagent/advise", json=ADVISE_BODY).status_code == 200
    r = client.post("/api/regagent/advise", json=ADVISE_BODY)
    assert r.status_code == 429 and r.headers.get("Retry-After")


def test_limit_is_per_ip(client, _fake_ai):
    for _ in range(2):
        assert client.post("/api/regagent/plan", json={"request": PLAN_REQ}).status_code == 200
    assert client.post("/api/regagent/plan", json={"request": PLAN_REQ}).status_code == 429
    # 다른 주소는 따로 센다
    r = client.post("/api/regagent/plan", json={"request": PLAN_REQ},
                    environ_base={"REMOTE_ADDR": "203.0.113.9"})
    assert r.status_code == 200


def test_server_key_used_helper():
    assert ra._server_key_used({}, "server-key") is True
    assert ra._server_key_used({"api_key": "user-key"}, "user-key") is False
    assert ra._server_key_used({}, "") is False               # Ollama·사내 모델 — 서버 키 아님
    assert ra._server_key_used({"api_key": "  "}, "server-key") is True
