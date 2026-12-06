"""범용 MCP — 기관을 고르지 않은 범용 화면은 /mcp 를 안내하고, 기관 없이 부른 /mcp 는 이유를 JSON-RPC 오류로 답한다."""
import pathlib

from test_naegyu_orgs import ng  # noqa: F401  (픽스처)

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_regs_mcp_without_org_gives_reason(ng, monkeypatch):
    """범용 배포에서 기관 없이 부른 조회 도구는 agency 를 넣으라고 도구 결과로 답한다(연결·도구 목록은 된다)."""
    monkeypatch.setenv("NAEGYU_REQUIRE_ORG", "1")
    c = ng.app.test_client()
    r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 7, "method": "initialize", "params": {}})
    assert r.status_code == 200 and r.get_json()["id"] == 7 and "result" in r.get_json()
    ins = r.get_json()["result"]["instructions"]                  # 비우면 찾지 않는데 '비우면 공공기관 내규'라고 안내하지 않는다
    assert "agency 를 비우면 알리오 공시 공공기관 내규입니다" not in ins and "agency 는 꼭 넣으세요" in ins
    tl = c.post("/mcp", json={"jsonrpc": "2.0", "id": 9, "method": "tools/list"}).get_json()["result"]["tools"]
    desc = next(t for t in tl if t["name"] == "search_regulations")["inputSchema"]["properties"]["agency"]["description"]
    assert "비우면 알리오 공시 공공기관 내규" not in desc and "꼭 넣으세요" in desc
    d = c.post("/mcp", json={"jsonrpc": "2.0", "id": 8, "method": "tools/call",
                                  "params": {"name": "list_regulations", "arguments": {}}}).get_json()
    assert d["id"] == 8 and d["result"]["isError"] and "agency" in d["result"]["content"][0]["text"]
    assert c.get("/api/internal/list").status_code == 409             # 화면 API 는 그대로(고르기 창)


def test_regs_mcp_unknown_org_gives_reason(ng, monkeypatch):
    import alio
    import naegyu_orgs as O
    monkeypatch.setattr(O, "ready", lambda oid: False)
    monkeypatch.setattr(O, "warm", lambda oid, budget=20.0: False)
    monkeypatch.setattr(alio, "list_orgs", lambda deadline=None: [{"id": "C0001", "name": "다른공사", "type": "", "dept": "", "apbaType": ""}])
    d = ng.app.test_client().post("/mcp?org=C7777", json={"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                  "params": {"name": "list_regulations", "arguments": {}}}).get_json()
    assert d["id"] == 3 and d["result"]["isError"] and "C7777" in d["result"]["content"][0]["text"]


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
    assert "if(_mcpNoOrg()) return base+'/mcp';" in html and "${orgNote}${orgOnly}${tokenNote}" in html
