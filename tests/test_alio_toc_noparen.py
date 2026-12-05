"""괄호 없이 적은 목차(“제9조 삭제”·“제10조 여비의선지급”)가 앞에 붙은 PDF 공시본 — 본문 제1조(목적)를 부칙으로 버리지 않는다.
(한국마사회 「611. 여비규정」 PDF: 목차의 ‘제9조 삭제’를 조로 잡은 뒤 본문 제1조가 나오자 번호가 되돌아갔다며 본문 전체를 부칙으로 보냈다.)"""
import alio
import reg_agent as ra

TXT = """여비규정
611-1여 비 규 정
제1장 총칙 611-3
제1조 목적제2조 여비의종류제3조 여비의계산 611-4
제9조 삭제
제10조 여비의선지급제10조의2 여비의결제와정산
제2장 국내여비
제12조 일비등의지급제13조 동일지역장기체재중여비의감액 611-5
부칙
여비규정611-3제1장총칙
제1조(목적) 이 규정은 임직원이 업무수행을 위하여 여행을 하는 경우에 지급하는 여비에 관한 사항을 규정함을 목적으로 한다.
제2조(여비의종류) ① 국내여비는 운임․일비․숙박비․식비로 구분한다.
제9조삭 제(’93.8.27)
제10조(여비의 선지급) 필요한 경우에는 여비를 미리 지급할 수 있다.
제12조(일비 등의 지급) 일비·숙박비 및 식비는 별표1에 따라 지급한다.
부칙
이 규정은 2026년 5월 2일부터 시행한다.
[별표1]
국내여비표(제12조 관련)
직급 일비 (1일당) 식비 (1일당)
직원 25,000 25,000"""


def test_noparen_toc_does_not_eat_body():
    p = ra.parse_text(TXT, clean=True)
    nos = [a["no"] for a in p["articles"]]
    assert nos[:2] == ["1", "2"] and "12" in nos and "10" in nos
    a12 = next(a for a in p["articles"] if a["no"] == "12")
    assert a12["title"] == "일비 등의 지급" and "별표1" in a12["body"]
    assert "2026년 5월 2일" in p["addenda"] and "25,000" in p["appendix"]


def test_alio_rule_returns_appendix_when_asked(client, monkeypatch):
    monkeypatch.setattr(alio, "rule_text", lambda rule, budget=None: {"text": TXT, "file": {"fileName": "여비규정.pdf"}, "files": [1]})
    body = {"orgId": "C0185", "idx": "28743", "nos": ["12"]}
    d = client.post("/api/regagent/alio/rule", json=body).get_json()
    assert d["success"] and d["count"] >= 5 and d["articles"][0]["no"] == "12" and not d["appendix"]
    d = client.post("/api/regagent/alio/rule", json={**body, "appendix": 1}).get_json()
    assert "국내여비표" in d["appendix"] and "25,000" in d["appendix"]


def test_mcp_alio_get_regulation_appendix(monkeypatch):
    """커넥터: 조문이 별표를 가리키면 appendix=true 로 다시 받으라고 알리고, appendix=true 면 별표 글을 준다(국민연금공단·한국마사회 여비 금액)."""
    from mcp_server import core
    monkeypatch.setattr(alio, "rule_text", lambda rule, budget=None: {"text": TXT, "file": {"fileName": "여비규정.pdf"}, "files": [1]})
    monkeypatch.setattr(core, "_alio_orgs", lambda: {"orgs": [{"id": "C0185", "name": "한국마사회"}]})
    rid = "C0185|28743|K1400|COMM_RULE|RULE_NO|2026.05.07"
    r = core.t_alio_get_regulation(rid, articles=["제12조"])
    assert r["articles"][0]["article"] == "제12조" and "appendix=true" in r.get("next", "") and "appendix" not in r
    r = core.t_alio_get_regulation(rid, articles=["제12조"], appendix=True)
    assert "25,000" in r["appendix"] and "next" not in r
