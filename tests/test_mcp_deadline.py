"""원격 MCP 요청 하나(낱건·묶음·내려받기 링크)의 마감 — 서버리스 함수 제한(60초) 전에 답한다.
알리오 읽기와 엔진이 남은 시간을 나눠 쓰고, 시간이 모자라면 단계를 시작하지 않고 알린다. 로컬(stdio)은 마감이 없다.
시험은 마감을 몇 초로 줄여(상수 바꾸기) 빨리 돈다. 알리오·엔진은 가짜(sleep)로 바꾼다."""
import json
import time

import pytest

H = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
PUB = {"Host": "agro-law-demo.vercel.app", "X-Forwarded-Proto": "https"}
AID = "C0105|21892|K1100|COMM_RULE|RULE_NO|2024-01-01"
TEXT = "인사규정\n제1조(목적) 이 규정은 인사에 관한 사항을 정한다.\n제2조(여비) 일비는 1일 20,000원으로 한다."
CHANGES = [{"article": "제2조", "body": "제2조(여비) 일비는 1일 30,000원으로 한다."}]
BUDGET = 3.0


@pytest.fixture(autouse=True)
def small(monkeypatch):
    from mcp_server import core, remote
    for k in ("MCP_TOKEN", "MCP_ALLOWED_ORIGINS", "MCP_PUBLIC_URL", "MCP_TRUST_PROXY", "VERCEL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MCP_HTTP", "on")
    monkeypatch.setattr(core, "REQUEST_BUDGET", BUDGET)
    monkeypatch.setattr(core, "MIN_ENGINE", 0.8)
    monkeypatch.setattr(core, "MIN_ALIO", 0.4)
    monkeypatch.setattr(core, "MIN_CALL", 0.2)
    monkeypatch.setattr(core, "MIN_NEXT", 1.5)
    remote._RATE.clear()
    yield
    remote._RATE.clear()


class Alio:
    """가짜 알리오: 규정 파일 읽기에 delay 초가 걸린다(마감이 먼저면 마감까지 기다리다 실패). 볼 때의 알리오 마감을 적어 둔다."""

    def __init__(self, delay):
        self.delay, self.calls, self.limits = delay, 0, []

    def rule_text(self, rule, budget=None):
        import alio
        self.calls += 1
        lim = alio._cap()
        self.limits.append(None if lim is None else lim - time.time())
        if lim is not None and lim - time.time() < self.delay:
            time.sleep(max(0.0, lim - time.time()))
            raise alio.AlioError("NETWORK", "알리오 응답 시간이 초과되었습니다.")
        time.sleep(self.delay)
        return {"text": TEXT, "file": {"fileNo": "1", "fileName": "인사규정.hwpx"}, "files": [{"fileNo": "1"}]}


@pytest.fixture()
def fake_alio(monkeypatch):
    import alio

    def make(delay):
        a = Alio(delay)
        monkeypatch.setattr(alio, "rule_text", a.rule_text)
        monkeypatch.setattr(alio, "reachable", lambda force=False: True)
        monkeypatch.setattr(alio, "list_orgs", lambda deadline=None: [{"id": "C0105", "name": "한국가상공사", "type": "", "dept": "", "apbaType": ""}])
        return a
    return make


@pytest.fixture()
def fake_engine(monkeypatch):
    from mcp_server import engine
    seen = []

    def run(op, inp=None, timeout=None, **kw):
        seen.append(timeout)
        time.sleep(min(0.3, timeout or 0.3))
        return {"error": "가짜 엔진"}
    monkeypatch.setattr(engine, "run", run)
    return seen


def call(client, name, args):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
    r = client.post("/mcp", data=json.dumps(body, ensure_ascii=False), headers={**H, **PUB})
    assert r.status_code == 200, r.data
    return r.get_json()["result"]


def _text(res):
    return res["content"][0]["text"]


# 1. 낱건: 알리오 읽기에 쓴 시간만큼 엔진 제한이 준다 — 둘을 합쳐 마감 안
def test_single_alio_then_engine_share_deadline(client, fake_alio, fake_engine):
    a = fake_alio(1.0)
    t0 = time.monotonic()
    call(client, "amend_regulation", {"alio_id": AID, "changes": CHANGES})
    took = time.monotonic() - t0
    assert a.calls == 1 and len(fake_engine) == 1
    assert a.limits[0] is not None and a.limits[0] <= BUDGET - 0.8 + 0.05      # 엔진 몫(MIN_ENGINE)을 남기고 알리오 마감을 정했다
    assert 0.8 <= fake_engine[0] <= BUDGET - 1.0 + 0.05                         # 엔진 제한 = 남은 시간(40초가 아니라)
    assert took < BUDGET


# 2. 알리오가 늦으면 알리오 몫이 끝날 때 멈추고, 엔진은 시작하지 않는다(마감 안에 오류로 답한다)
def test_single_slow_alio_stops_before_deadline(client, fake_alio, fake_engine):
    a = fake_alio(30)
    t0 = time.monotonic()
    res = call(client, "amend_regulation", {"alio_id": AID, "changes": CHANGES})
    took = time.monotonic() - t0
    assert res["isError"] and "알리오" in _text(res)
    assert fake_engine == [] and a.calls == 1
    assert took < BUDGET - 0.5


# 3. 남은 시간이 모자라면 엔진·알리오를 시작하지 않고 “다시 요청하세요”로 알린다
def test_too_little_time_for_engine(fake_engine):
    from mcp_server import core
    msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
           "params": {"name": "amend_regulation", "arguments": {"source_text": TEXT, "changes": CHANGES}}}
    out = core.handle(msg, mode="http", base="https://h", deadline=time.monotonic() + 0.5)
    t = _text(out["result"])
    assert fake_engine == [] and "시간이 모자라" in t and "엔진" in t and "다시 요청하세요" in t


def test_too_little_time_for_alio(fake_alio):
    from mcp_server import core
    a = fake_alio(0.1)
    msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "alio_get_regulation", "arguments": {"id": AID}}}
    out = core.handle(msg, mode="http", base="https://h", deadline=time.monotonic() + 0.3)
    t = _text(out["result"])
    assert a.calls == 0 and "시간이 모자라" in t and "다시 요청하세요" in t


def test_no_tool_starts_after_deadline(monkeypatch):
    from mcp_server import core
    ran = []
    monkeypatch.setitem(core._BY, "list_regulations", (*core._BY["list_regulations"][:2], lambda **kw: ran.append(1) or {"ok": 1},
                                                        *core._BY["list_regulations"][3:]))
    msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "list_regulations", "arguments": {}}}
    out = core.handle(msg, mode="http", deadline=time.monotonic() - 1)
    assert ran == [] and out["result"]["isError"] and "시간이 모자라" in _text(out["result"])


# 4. 알리오 요청 자체(_request)도 마감 안에서만 기다린다(재시도 포함)
def test_alio_request_respects_time_limit(monkeypatch):
    import alio
    import requests

    def slow(method, url, json=None, timeout=None, stream=False):
        time.sleep(timeout)
        raise requests.ReadTimeout()
    monkeypatch.setattr(alio._S, "request", slow)
    t0 = time.monotonic()
    with alio.time_limit(1.2):
        with pytest.raises(alio.AlioError):
            alio._request("GET", "/x", deadline=time.time() + 20)
    assert time.monotonic() - t0 < 1.5
    assert alio._LIMIT.get() is None


# 5. 묶음: 남은 시간이 MIN_NEXT 보다 적으면 다음 요청을 시작하지 않는다
def test_batch_stops_starting_near_deadline(client, monkeypatch):
    from mcp_server import core
    starts = []

    def slow(**kw):
        starts.append(core._remaining())
        time.sleep(0.6)
        return {"ok": True}
    monkeypatch.setitem(core._BY, "list_regulations", (*core._BY["list_regulations"][:2], slow, *core._BY["list_regulations"][3:]))
    body = [{"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": "list_regulations", "arguments": {}}} for i in range(6)]
    t0 = time.monotonic()
    out = client.post("/mcp", data=json.dumps(body), headers={**H, **PUB}).get_json()
    took = time.monotonic() - t0
    assert len(out) == 6 and len(starts) == 3                    # 남은 3.0·2.4·1.8초에 시작, 1.2초 남았을 때는 하지 않는다
    assert all(r is not None and r >= 1.5 for r in starts)
    late = [x for x in out if "error" in x]
    assert len(late) == 3 and all(x["error"]["code"] == -32000 and "따로 다시 보내세요" in x["error"]["message"] for x in late)
    assert took < BUDGET


# 6. 내려받기 링크도 같은 마감: 알리오를 다시 읽은 만큼 엔진 제한이 준다
def test_doc_link_shares_deadline(client, fake_alio, fake_engine):
    from mcp_server import core
    fake_alio(1.0)
    tok = core.make_token("amend", core._compact({"alio_id": AID, "changes": core._norm_changes(CHANGES)[0]}))
    t0 = time.monotonic()
    r = client.get(f"/api/mcp/doc/hwpx/{tok}")
    took = time.monotonic() - t0
    assert r.status_code == 422 and len(fake_engine) == 1
    assert 0.8 <= fake_engine[0] <= BUDGET - 1.0 + 0.05
    assert took < BUDGET


# 7. 로컬(stdio)은 마감이 없다 — 엔진·알리오 제한은 지금처럼 넉넉하다
def test_stdio_has_no_deadline(fake_alio, fake_engine):
    from mcp_server import core
    a = fake_alio(0.05)
    msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
           "params": {"name": "amend_regulation", "arguments": {"alio_id": AID, "changes": CHANGES}}}
    core.handle(msg, mode="stdio", deadline=time.monotonic() + 0.1)    # stdio 는 마감을 받아도 쓰지 않는다
    assert a.calls == 1 and a.limits == [None]
    assert fake_engine == [None]                                        # 엔진 기본 제한(engine.TIMEOUT)
