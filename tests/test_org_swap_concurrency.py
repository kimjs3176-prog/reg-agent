"""한 서버가 요청을 동시에 받을 때 — 기관 데이터로 바꿔 끼운 동안 저장소 내규 요청이 그 기관 글을 읽지 않고,
아직 준비되지 않은 기관의 MCP 제·개정 도구가 저장소 내규로 대신 답하지 않는다(코드 점검)."""
import threading

from test_naegyu_orgs import OID, ROOT, _prep, fake_alio, ng  # noqa: F401  (픽스처)


def test_bundled_request_waits_for_org_swap(ng, fake_alio):
    c = ng.app.test_client()
    c.set_cookie(key="ng_org", value=OID)
    _prep(c)
    import naegyu_orgs
    alone = ng.app.test_client().get("/agent/api/regagent/catalog").get_json()["count"]
    go, done, got = threading.Event(), threading.Event(), {}

    def slow():
        go.set()
        done.wait(5)
        return []
    t = threading.Thread(target=lambda: naegyu_orgs.agent_call(OID, slow))
    t.start()
    go.wait()
    u = threading.Thread(target=lambda: got.update(r=ng.app.test_client().get("/agent/api/regagent/catalog").get_json()))
    u.start()
    u.join(0.5)
    assert u.is_alive()                                  # 기관 요청이 끝날 때까지 기다린다
    done.set()
    t.join()
    u.join(5)
    assert got["r"]["count"] == alone


def test_mcp_agent_tool_on_unready_org_is_not_answered_with_bundled(ng, monkeypatch):
    import naegyu_orgs
    monkeypatch.setattr(naegyu_orgs, "ready", lambda oid: False)
    monkeypatch.setattr(naegyu_orgs, "warm", lambda oid, *a, **k: False)
    rpc = {"jsonrpc": "2.0", "id": 7, "method": "tools/call",
           "params": {"name": "check_regulation", "arguments": {"regulation": "여비규정"}}}
    r = ng.app.test_client().post("/mcp/C0001", json=rpc).get_json()
    assert r["id"] == 7 and r["result"]["isError"]
    assert "아직 준비되지 않았습니다" in r["result"]["content"][0]["text"]
