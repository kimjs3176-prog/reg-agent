"""기관 주소(/regs/mcp?org=)의 MCP — 서버 소개·안내·프롬프트가 그 기관 이름이고, 다른 기관에는 기본 기관의 제·개정 절차표를 주지 않는다."""
from test_naegyu_orgs import OID, _prep, fake_alio, ng  # noqa: F401  (픽스처)


def _rpc(c, url, method, params=None, mid=1):
    return c.post(url, json={"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}}).get_json()


def test_org_mcp_introduces_that_org(ng, fake_alio):
    c = ng.app.test_client()
    _prep(c)
    url = f"/regs/mcp?org={OID}"
    init = _rpc(c, url, "initialize", {"protocolVersion": "2025-06-18"})["result"]
    assert "시험공단" in init["serverInfo"]["title"] and "시험공단" in init["instructions"]
    assert "한국농업기술진흥원" not in init["instructions"] and init["serverInfo"]["name"] == f"{OID.lower()}-regulations"
    prompts = _rpc(c, url, "prompts/list")["result"]["prompts"]
    assert "시험공단" in prompts[0]["description"]
    msg = _rpc(c, url, "prompts/get", {"name": "regulation_answer", "arguments": {"question": "출장비?"}})
    assert msg["result"]["messages"][0]["content"]["text"].startswith("시험공단 내규")
    # 기본 기관은 그대로
    base = _rpc(ng.app.test_client(), "/regs/mcp", "initialize")["result"]
    assert "한국농업기술진흥원" in base["instructions"]


def test_org_procedure_is_not_bundled_orgs(ng, fake_alio):
    c = ng.app.test_client()
    _prep(c)
    r = _rpc(c, f"/regs/mcp?org={OID}", "tools/call", {"name": "get_procedure", "arguments": {}})
    txt = r["result"]["content"][0]["text"]
    assert txt.startswith("⚠ 절차 자동 정리 불가 — 시험공단") and "내규관리규칙」 제14조" not in txt
    assert "제·개정 절차를 정한 규정(사규관리규정·내규관리규칙·제규정관리규정 등)을 찾지 못했습니다" in txt   # 사유: 규정 없음
    base = _rpc(ng.app.test_client(), "/regs/mcp", "tools/call", {"name": "get_procedure", "arguments": {}})
    assert "내규관리규칙" in base["result"]["content"][0]["text"]


def test_procedure_points_only_to_rules_regulations(ng, fake_alio, monkeypatch):
    c = ng.app.test_client()
    _prep(c)
    titles = ["사규관리규정", "경영관리규정", "도서관리규정", "기록물관리규정", "사규심의위원회 운영규정", "인사규정 시행세칙",
              "시험공단 규제입증위원회 운영지침", "시험공단 사규관리세칙", "사규규정"]
    import naegyu_server as N
    monkeypatch.setattr(N, "_load_reg_manifest", lambda *a, **k: [{"title": t} for t in titles])
    r = _rpc(c, f"/regs/mcp?org={OID}", "tools/call", {"name": "get_procedure", "arguments": {}})
    txt = r["result"]["content"][0]["text"]
    assert "「사규관리규정」" in txt and "「사규심의위원회 운영규정」" in txt and "「시험공단 사규관리세칙」" in txt
    assert "「사규규정」" in txt
    assert txt.startswith("⚠ 절차 자동 정리 불가") and "원문 조문을 읽지 못했습니다" in txt   # 목록엔 있으나 조문 파일이 없다                                  # 한국관광공사처럼 이름이 '사규규정'인 것도
    assert not any(f"「{t}」" in txt for t in ("경영관리규정", "도서관리규정", "기록물관리규정", "인사규정 시행세칙",
                                                "시험공단 규제입증위원회 운영지침"))
