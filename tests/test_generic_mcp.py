"""범용 MCP — 기관을 고르지 않은 범용 화면은 /mcp 를 안내하고, 기관 없이 부른 /regs/mcp 는 이유를 JSON-RPC 오류로 답한다."""
import pathlib

from test_naegyu_orgs import ng  # noqa: F401  (픽스처)

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_regs_mcp_without_org_gives_jsonrpc_reason(ng, monkeypatch):
    monkeypatch.setenv("NAEGYU_REQUIRE_ORG", "1")
    c = ng.app.test_client()
    r = c.post("/regs/mcp", json={"jsonrpc": "2.0", "id": 7, "method": "initialize", "params": {}})
    d = r.get_json()
    assert r.status_code == 200 and d["id"] == 7 and d["error"]["code"] == -32002
    assert "?org=" in d["error"]["message"] and "/mcp" in d["error"]["message"]
    assert c.get("/api/internal/list").status_code == 409             # 화면 API 는 그대로(고르기 창)


def test_regs_mcp_unknown_org_gives_jsonrpc_reason(ng, monkeypatch):
    import naegyu_orgs as O
    monkeypatch.setattr(O, "ready", lambda oid: False)
    monkeypatch.setattr(O, "warm", lambda oid: False)
    d = ng.app.test_client().post("/regs/mcp?org=C7777", json={"jsonrpc": "2.0", "id": 3, "method": "tools/list"}).get_json()
    assert d["id"] == 3 and "C7777" in d["error"]["message"]


def test_generic_mcp_works_without_org(ng, monkeypatch):
    monkeypatch.setenv("NAEGYU_REQUIRE_ORG", "1")
    c = ng.app.test_client()
    init = c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}})
    assert init.status_code == 200 and init.get_json()["result"]["serverInfo"]["name"]
    tools = {t["name"] for t in c.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}).get_json()["result"]["tools"]}
    assert {"amend_regulation", "enact_regulation", "check_regulation", "alio_search_regulations"} <= tools
    r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "check_regulation", "arguments": {
        "text": "제1조(목적) 이 규정은 시험에 관한 사항을 정함을 목적으로 한다.", "org": {"org_name": "시험공단"}}}}).get_json()
    assert not r["result"].get("isError")


def test_guide_shows_generic_url_before_pick():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "function _mcpNoOrg(){ const o=(window.__ORG__||{}); return !!o.require_pick && !(o.mode==='org'&&o.id); }" in html
    assert "if(_mcpNoOrg()) return base+'/mcp';" in html and "${orgNote}${tokenNote}" in html
