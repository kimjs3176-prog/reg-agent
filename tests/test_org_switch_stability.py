"""기관을 바꿀 때의 안정성 — 다른 탭·동시 요청·통계·개정 알림이 다른 기관 데이터와 섞이지 않는다.

  1. 화면이 보내는 X-Org(그 화면의 기관)가 쿠키보다 먼저 — 다른 탭에서 기관을 바꿔도 이 화면은 자기 기관으로
  2. 요청 도중 그 기관 목록이 바뀌어 캐시를 버렸으면, 끝난 요청이 옛 캐시를 되돌려 놓지 않는다
  3. 기관 데이터로 바꿔 끼우다 실패해도 잠금이 풀리고, 기본 데이터가 그 기관 캐시로 남지 않는다
  4. 화면: 기관을 고르면 앞 기관의 준비 작업이 멈추고, 개정 알림은 기관마다 따로 담는다
"""
import pathlib

import pytest

from test_naegyu_orgs import OID, _prep, fake_alio, ng  # noqa: F401 — 같은 흉내 ALIO·임시 저장소를 쓴다

ROOT = pathlib.Path(__file__).resolve().parents[1]


@pytest.fixture
def ready_org(ng, fake_alio):  # noqa: F811
    c = ng.app.test_client()
    c.set_cookie(key="ng_org", value=OID)
    assert _prep(c)["done"]
    return c


def test_page_org_header_beats_shared_cookie(ng, ready_org):  # noqa: F811
    c = ng.app.test_client()
    c.set_cookie(key="ng_org", value=OID)                   # 다른 탭이 기관을 바꿔 쿠키가 OID 가 됨
    # 저장소 내규 화면('-')은 쿠키와 상관없이 저장소 내규로
    assert c.get("/api/internal/list", headers={"X-Org": "-"}).get_json().get("count", 0) > 100
    # 기관 화면은 쿠키가 없어도(또는 다른 기관이어도) 자기 기관으로
    c2 = ng.app.test_client()
    c2.set_cookie(key="ng_org", value="C0001")
    assert c2.get("/api/internal/list", headers={"X-Org": OID}).get_json().get("count") == 2
    # 머리글이 없으면 예전처럼 쿠키
    assert c.get("/api/internal/list").get_json().get("count") == 2


def test_agent_org_reads_header():
    import naegyu_orgs as o
    assert o.agent_org({"HTTP_COOKIE": "ng_org=C0001", "HTTP_X_ORG": "-"}) == ""
    assert o.agent_org({"HTTP_COOKIE": "ng_org=C0001", "HTTP_X_ORG": "C0002"}) == "C0002"
    assert o.agent_org({"HTTP_COOKIE": "ng_org=C0001"}) == "C0001"


def test_dropped_cache_not_restored_by_inflight_request(ng, ready_org):  # noqa: F811
    import naegyu_orgs as o
    with ng.app.test_request_context("/api/internal/list", headers={"X-Org": OID}):
        assert o._before() is None                          # 기관 데이터로 바꿔 끼움(잠금을 잡음)
        o._drop_ctx(OID)                                    # 그 사이 준비가 끝나 목록이 바뀜
        o._teardown()
    assert OID not in o._ctx                                # 옛 캐시를 되돌려 놓지 않음 — 다음 요청이 새 목록으로
    assert o._swap_lock.acquire(blocking=False)
    o._swap_lock.release()
    assert ng.REG_URL_PREFIX == "/regulations"


def test_swap_failure_releases_lock_and_keeps_default(ng, ready_org, monkeypatch):  # noqa: F811
    import naegyu_orgs as o
    o._drop_ctx(OID)

    def boom(oid):
        raise RuntimeError("x")
    monkeypatch.setattr(o, "_fresh", boom)
    with ng.app.test_request_context("/api/internal/list", headers={"X-Org": OID}):
        with pytest.raises(RuntimeError):
            o._before()
        o._teardown()
    assert OID not in o._ctx
    assert o._swap_lock.acquire(blocking=False)
    o._swap_lock.release()
    assert ng.REG_URL_PREFIX == "/regulations" and len(ng._load_reg_manifest()) > 100


def test_page_switch_and_watch_scoped():
    html = (ROOT / "index.html").read_text(encoding="utf-8-sig")
    head = html[:html.index("</script>")]
    assert "X-Org" in head and "o.mode==='bundled'?'-'" in head      # 맨 앞 스크립트에서 모든 요청에 붙인다
    # 앞 기관을 뒤에서 채우던 중에 다른 기관을 골라도 멈추지 않고 새 기관으로
    assert "_orgGen++; _orgPrepping=false;" in html
    assert html.count("if(gen!==_orgGen) return;") >= 4 and "if(gen===_orgGen) _orgPrepping=false;" in html
    # 개정 알림: 내규는 기관마다 따로
    assert "'internal|'+_revOrg()+'|'+_rnorm(name)" in html and "_revOtherOrg(it)" in html


def test_agent_profile_of_picked_org_has_no_invented_rules(ng, ready_org):  # noqa: F811
    """ALIO 로 고른 기관에 내규 관리 규정이 없으면 에이전트가 「내규관리규칙」을 지어내지 않게 알린다."""
    org = ready_org.get("/agent/api/regagent/config").get_json()["org"]
    assert org["org_name"] == "시험공단" and org["rules_known"] is False
    # 저장소 내규 기관은 예전 그대로(이 표시가 없으면 규정명을 쓴다)
    org0 = ng.app.test_client().get("/agent/api/regagent/config", headers={"X-Org": "-"}).get_json()["org"]
    assert org0.get("rules_known") is not False


def test_agent_engine_org_switch_guards():
    js = (ROOT / "assets" / "reg_agent.js").read_text(encoding="utf-8")
    # 작업 저장 칸은 고른 기관마다
    assert "const RA_KEY='koat_regagent_v1'+" in js and "o.mode==='org'&&o.id?':'+o.id:''" in js
    # 「내규관리규칙」을 조건 없이 쓰는 곳이 없다(raRules() 가 빈 문자열일 수 있음)
    import re
    bare = [m.start() for m in re.finditer(r"「\$\{_e\(raRules\(\)\)\}」", js)]
    assert bare
    for i in bare:
        assert "raRules()?" in js[max(0, i - 80):i], js[i - 80:i + 30]
    assert "return raRules()&&r&&typeof r[k]" in js and "검토 기준: ${raRulesQ()?" in js
    # 절차가 없는 기관: '0단계 절차'·이사회 의결로 단정하지 않는다
    assert "if(!st.length||!raHasProc())" in js and "if(!raHasProc()&&lv==='reg')" in js
    html = (ROOT / "index.html").read_text(encoding="utf-8-sig")
    assert "if(_pcOn()) setTimeout(()=>_pcSave(o.id, d.ready), 3000);" in html


def test_agent_examples_from_picked_org(ng, ready_org):  # noqa: F811
    """예시 문장: 고른 기관은 그 기관 내규로 만들고(다른 기관 내규명을 쓰지 않음), 저장소 내규 기관은 화면의 손본 예시를 쓴다."""
    ex = ready_org.get("/agent/api/regagent/config").get_json()["examples"]
    titles = {"보수규정", "재무회계규정"}
    amend = [t for k, t in ex if k == "개정"]
    assert amend and all(any(t.startswith(r) for r in titles) for t in amend)
    assert not any("여비규정" in t or "기획운영본부" in t for _, t in ex)
    assert ng.app.test_client().get("/agent/api/regagent/config", headers={"X-Org": "-"}).get_json()["examples"] == []


def test_org_examples_value_and_josa():
    import reg_agent as ra
    assert ra._euro("15일") == "로" and ra._euro("3년") == "으로" and ra._euro("2회") == "로" and ra._euro("행정안전부") == "로"
    regs = [{"slug": "x", "title": "복무규정", "articles": [
        {"no": "1", "title": "목적", "body": "이 규정은 복무에 관한 사항을 정한다.", "deleted": False},
        {"no": "12", "title": "연차휴가", "body": "연차휴가는 연 15일로 한다. 행정자치부 지침을 따른다.", "deleted": False}]}]
    ra._ex_cache.clear()
    ex = dict((k, t) for k, t in reversed(ra.org_examples(regs)))
    assert ex["개정"] == "복무규정 제12조의 연차휴가를 22일로 늘려줘"
    assert ex["일괄 정비"] == "행정자치부를 행정안전부로 모든 내규에서 바꿔줘"
    assert ex["자문"] == "복무규정에서 연차휴가는 어떻게 정해져 있나요?"
    ra._ex_cache.clear()


def test_org_examples_skip_unit_periods_and_current_ministries():
    """‘근무시간은 1일 7시간’의 1일은 값이 아니다 / 재정경제부(2026. 1. 개편 뒤 현행)를 옛 이름으로 바꾸라 하지 않는다."""
    import reg_agent as ra
    regs = [{"slug": "y", "title": "취업규칙", "articles": [
        {"no": "13", "title": "연소자의 근무시간", "body": "18세 미만인 직원의 근무시간은 1일 7시간, 1주 35시간으로 한다.", "deleted": False},
        {"no": "20", "title": "연차휴가", "body": "연차휴가는 15일로 한다. 재정경제부 지침과 기획예산처 지침을 따른다.", "deleted": False}]}]
    ra._ex_cache.clear()
    ex = dict((k, t) for k, t in reversed(ra.org_examples(regs)))
    assert ex["개정"] == "취업규칙 제20조의 연차휴가를 22일로 늘려줘"
    assert "일괄 정비" not in ex
    ra._ex_cache.clear()


def test_agent_screen_uses_org_examples():
    js = (ROOT / "assets" / "reg_agent.js").read_text(encoding="utf-8")
    assert "raAgEx().forEach(" in js and "RA_AG_EX.forEach(" not in js
    assert "예) ${_a(raAgEx1())}" in js and "raAgentEx('${_a(raAgEx1())}')" in js
    assert "여비규정 제15조의 일비를 3만원으로 올려줘'),80)" not in js
