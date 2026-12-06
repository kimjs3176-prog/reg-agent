"""하나로 합친 MCP — /mcp 한 주소에 내규 조회 도구(내규똑똑)와 제·개정 도구(에이전트)가 함께 있고,
조회 도구의 agency(기관명·기관코드)로 알리오 공시 기관 누구든 찾는다. 처음 찾는 기관은 MCP 호출 안에서 알리오에서 불러온다."""
from test_naegyu_orgs import OID, fake_alio, ng  # noqa: F401  (픽스처)


def _rpc(c, url, method, params=None, mid=1):
    return c.post(url, json={"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}}).get_json()


def _text(d):
    return "".join(x.get("text", "") for x in d["result"]["content"])


def _call_until_ready(c, url, name, args, tries=6):
    for _ in range(tries):
        d = _rpc(c, url, "tools/call", {"name": name, "arguments": args})
        if not _text(d).startswith("⏳"):
            return d
    return d


def test_one_mcp_has_lookup_and_amend_tools(ng):
    c = ng.app.test_client()
    init = _rpc(c, "/mcp", "initialize", {"protocolVersion": "2025-06-18"})["result"]
    assert init["serverInfo"]["name"] == "reg-agent" and "prompts" in init["capabilities"]
    assert "agency" in init["instructions"] and "amend_regulation" in init["instructions"]
    names = [t["name"] for t in _rpc(c, "/mcp", "tools/list")["result"]["tools"]]
    assert len(names) == len(set(names))                                   # 같은 이름 도구가 두 번 나오지 않는다
    assert {"search_regulations", "get_article", "get_annex", "find_org", "health_check", "amend_regulation",
            "alio_search_regulations"} <= set(names)
    tools = {t["name"]: t for t in _rpc(c, "/mcp", "tools/list")["result"]["tools"]}
    assert "agency" in tools["get_article"]["inputSchema"]["properties"]
    assert "offset" in tools["get_regulation"]["inputSchema"]["properties"]   # 겹치는 이름은 조회 도구 것
    # 옛 주소 /regs/mcp 와 내부 경로는 없다(바깥에서 부르면 404)
    for u in ("/regs/mcp", "/api/regs/mcp", "/regs/mcp/C0046", "/_mcp/regs"):
        assert c.post(u, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).status_code == 404, u
        assert c.get(u).status_code == 404, u
    # 조회·제·개정 도구 모두 한 주소에서 답한다(묶음도)
    r = c.post("/mcp", json=[{"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                              "params": {"name": "get_article", "arguments": {"regulation": "보수규정", "article": "1"}}},
                             {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "check_regulation", "arguments": {
                                 "text": "제1조(목적) 이 규정은 시험에 관한 사항을 정함을 목적으로 한다."}}},
                             {"jsonrpc": "2.0", "id": 3, "method": "ping"}]).get_json()
    assert [x["id"] for x in r] == [1, 2, 3] and "제1조" in _text(r[0]) and not r[1]["result"]["isError"]


def test_agency_loads_other_org_on_demand(ng, fake_alio):
    c = ng.app.test_client()
    d = _rpc(c, "/mcp", "tools/call", {"name": "find_org", "arguments": {"query": "시험"}})
    assert f"시험공단 (기관코드 {OID})" in _text(d)
    # 처음 찾는 기관은 그 자리에서 알리오에서 불러온다(덜 됐으면 '다시 부르세요')
    d = _call_until_ready(c, "/mcp", "get_article", {"regulation": "보수규정", "article": "1", "agency": "시험공단"})
    txt = _text(d)
    assert not d["result"]["isError"] and txt.startswith(f"※ 시험공단({OID}) 내규입니다.") and "제1조" in txt
    assert f"&org={OID}" in txt                                             # 원문 링크도 그 기관 화면으로
    # 기관코드로도 같은 기관
    s = _rpc(c, "/mcp", "tools/call", {"name": "search_regulations", "arguments": {"query": "보수규정 제1조", "agency": OID}})
    assert not s["result"]["isError"] and _text(s).startswith(f"※ 시험공단({OID}) 내규입니다.")


def test_agency_errors_are_tool_results(ng, fake_alio):
    c = ng.app.test_client()
    d = _rpc(c, "/mcp", "tools/call", {"name": "search_regulations", "arguments": {"query": "일비", "agency": "없는기관"}})
    assert d["result"]["isError"] and "find_org" in _text(d)
    d = _rpc(c, "/mcp", "tools/call", {"name": "search_regulations", "arguments": {"query": "일비", "agency": "공"}})
    assert d["result"]["isError"] and "여러 곳" in _text(d) and OID in _text(d)


def test_org_sub_address(ng, fake_alio):
    """우리 기관만: /mcp/기관코드 = /mcp?org=기관코드 — agency 없이도 그 기관 내규."""
    c = ng.app.test_client()
    d = _call_until_ready(c, f"/mcp/{OID}", "get_article", {"regulation": "보수규정", "article": "1"})
    assert not d["result"]["isError"] and "제1조" in _text(d)
    init = _rpc(c, f"/mcp/{OID.lower()}", "initialize", {"protocolVersion": "2025-06-18"})["result"]
    assert "시험공단" in init["instructions"]


def test_generic_deploy_needs_agency_only_for_lookup(ng, monkeypatch):
    monkeypatch.setenv("NAEGYU_REQUIRE_ORG", "1")
    c = ng.app.test_client()
    init = _rpc(c, "/mcp", "initialize", {"protocolVersion": "2025-06-18"})
    assert "result" in init                                                # 연결은 된다
    d = _rpc(c, "/mcp", "tools/call", {"name": "search_regulations", "arguments": {"query": "일비"}})
    assert d["result"]["isError"] and "agency" in _text(d) and "find_org" in _text(d)


def test_odd_tool_names_do_not_crash(ng):
    c = ng.app.test_client()
    for name in (["get_article"], {"a": 1}, None, 3):
        r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": name, "arguments": {}}})
        assert r.status_code == 200 and r.get_json()["error"]["code"] == -32602


def test_annex_original_link_points_to_org_copy(ng, fake_alio, monkeypatch):
    """알리오에서 받은 기관의 별표 '원본' 링크는 그 기관 원문(/org-regs/<기관코드>/…)으로 — 저장소 번들(/regulations/)이 아니다."""
    item = {"kind": "별표", "no": "1", "ref": "1", "label": "별표 1", "title": "지급표", "basis": "", "revision": "",
            "deleted": False, "deleted_on": "", "text": "구분 / 금액", "tables": 0, "chars": 7}
    monkeypatch.setattr(ng, "_att_items", lambda reg, kind: {"1": dict(item)} if kind == "별표" else {})
    c = ng.app.test_client()
    d = _call_until_ready(c, "/mcp", "get_annex", {"regulation": "보수규정", "number": "1", "agency": OID})
    txt = _text(d)
    assert not d["result"]["isError"] and "원본: " in txt, txt[:300]
    orig = txt.split("원본: ", 1)[1].split()[0]
    assert f"/org-regs/{OID}/" in orig and "/regulations/" not in orig
    # 그 주소는 실제로 열린다
    from urllib.parse import unquote, urlsplit
    assert c.get(unquote(urlsplit(orig).path)).status_code == 200
    # 저장소 내규(기관 없이)는 그대로 /regulations/
    d = _rpc(c, "/mcp", "tools/call", {"name": "get_annex", "arguments": {"regulation": "보수규정", "number": "1"}})
    assert "/regulations/" in _text(d).split("원본: ", 1)[1].split()[0]


def test_document_set_request_points_to_amend_download(ng):
    """‘개정안 서류 세트 만들어 줘’ — 직접 문서를 쓰지 말고 amend_regulation 의 기관 서식 문서 세트(download)를 쓰라고 안내한다."""
    c = ng.app.test_client()
    ins = _rpc(c, "/mcp", "initialize", {"protocolVersion": "2025-06-18"})["result"]["instructions"]
    assert "서류" in ins and "download" in ins and "alio_id" in ins
    tools = {t["name"]: t for t in _rpc(c, "/mcp", "tools/list")["result"]["tools"]}
    for n in ("amend_regulation", "enact_regulation"):
        assert "download" in tools[n]["description"] and "기관 서식" in tools[n]["description"], n


def test_retired_tools_are_gone_from_connector(ng):
    """search·fetch(ChatGPT 규격)·run_agent·advise 는 내규똑똑 커넥터에서 뺐다 — 목록·안내 화면에 없고, 부르면 -32602 와 대신 쓸 도구."""
    c = ng.app.test_client()
    names = {t["name"] for t in _rpc(c, "/mcp", "tools/list")["result"]["tools"]}
    assert not names & {"search", "fetch", "run_agent", "advise"}
    assert {"search_regulations", "get_article", "amend_regulation", "check_regulation"} <= names
    for n, hint in (("search", "search_regulations"), ("fetch", "get_article"), ("run_agent", "amend_regulation"), ("advise", "search_regulations")):
        e = _rpc(c, "/mcp", "tools/call", {"name": n, "arguments": {}})["error"]
        assert e["code"] == -32602 and hint in e["message"], n
    # 묶음 안에서도 그것만 오류, 알림(id 없음)은 답하지 않는다
    r = c.post("/mcp", json=[{"jsonrpc": "2.0", "id": 1, "method": "ping"},
                             {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "fetch", "arguments": {}}},
                             {"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "search", "arguments": {}}}]).get_json()
    assert [x["id"] for x in r] == [1, 2] and r[1]["error"]["code"] == -32602
    html = c.get("/mcp", headers={"Accept": "text/html"}).get_data(as_text=True)
    assert "<code>run_agent</code>" not in html and "<code>fetch</code>" not in html and "<code>amend_regulation</code>" in html


def test_web_screen_saves_documents_as_hwpx_only():
    """웹 화면의 문서 저장도 한글(hwpx)로만 — Word(.docx) 단추·안내가 없다(엔진 원본과 화면 판 모두)."""
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    for f in ("assets/reg_agent.js", "assets/agent/reg_agent.js"):
        js = (root / f).read_text(encoding="utf-8")
        assert "Word(.docx)" not in js and "'docx')\"" not in js and "한글·Word" not in js, f
        assert "raExport('${mode}','hwpx')" in js and "raPlanExport('hwpx')" in js, f
