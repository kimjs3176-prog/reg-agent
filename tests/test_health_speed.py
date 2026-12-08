"""규정 건강검진 속도 — 정규식 미리 만들기·결과 캐시·기관 모드 결과 보관이 결과를 바꾸지 않는지, 다시 부르면 바로 오는지."""
import json
import os
import pathlib
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
OID = "C9998"
TODAY = "20261201"


def _law_info(ra):
    """상위법 분기(최신·못 찾음·공포 예정·개정 뒤 시행)를 고루 타는 law_info."""
    names = sorted({nm for r in ra.all_regs() for nm in ra.cited_laws(r, official=True) + ra.cited_rules(r)})
    kinds = [{"ef": "20250101"}, {"found": False}, {"ef": "20200101", "next": {"ef": "20270301", "anc": "20261101", "type": "일부개정"}},
             {"ef": "20261115", "kind": "law"}]
    return {nm: kinds[i % 4] for i, nm in enumerate(names)}


def test_tidy_lines_same_as_per_line(ra):
    text = ("제1조( 목적 )\t이  규정은 「 공공기관의 운영에 관한 법률 」에 따라 정한다.\n\n"
            "  ② 가 ㆍ 나 ․ 다　　라 \x0b마 \r\n( \n) 「\n」   ➀ 항  \n\t\n제2조(정의)  ｢용어｣ 는 ･ 다음과 같다.")
    want = [x for x in (ra._tidy(x) for x in text.replace("\r", "").split("\n")) if x]
    assert ra._tidy_lines(text) == want
    assert ra._tidy_lines("") == [] and ra._tidy_lines(None) == []


def test_cached_report_equals_uncached_rows(client, ra):
    """캐시(기본 결과·조문 점검 재사용·응답 기억)를 거친 결과가 내규마다 처음부터 계산한 health_row 와 같다."""
    li = _law_info(ra)
    with client.application.test_request_context():
        rep = ra.health_report(li, TODAY)
        again = ra.health_report(li, TODAY)
        regs = ra.all_regs()
        direct = {r["slug"]: ra.health_row(r, li, TODAY) for r in regs}
    assert again is rep                                        # 같은 내규·law_info·날짜면 지난 응답
    assert rep["count"] == len(regs) == len(direct)
    for row in rep["rows"]:
        assert json.dumps(row, ensure_ascii=False, sort_keys=True) == json.dumps(direct[row["slug"]], ensure_ascii=False, sort_keys=True)
    # 기관 모드는 기본 결과를 JSON 으로 남겼다가 읽는다 — 읽은 것으로 만든 행도 같아야 한다
    with client.application.test_request_context():
        bases = ra._health_bases()[1]
        rt = [ra._health_finish(b, li, TODAY) for b in json.loads(json.dumps(bases, ensure_ascii=False))]
    assert json.dumps(rt, ensure_ascii=False, sort_keys=True) == \
        json.dumps([ra._health_finish(b, li, TODAY) for b in bases], ensure_ascii=False, sort_keys=True)


def test_report_invariants_and_repeat_is_fast(client):
    t = time.time()
    a = client.post("/api/regagent/health", json={"law_info": {}}).get_json()
    first = time.time() - t
    t = time.time()
    b = client.post("/api/regagent/health", json={"law_info": {}}).get_json()
    second = time.time() - t
    assert a == b                                              # 결정적
    assert a["count"] == len(a["rows"]) and a["count"] > 100
    assert a["grades"]["?"] == a["unread"] and sum(a["grades"].values()) == a["count"]
    assert all(r["score"] is None or 0 <= r["score"] <= 100 for r in a["rows"])
    assert second < 0.5, (first, second)                       # 다시 부르면 바로(계산하지 않는다)


def test_one_changed_reg_relints_only_that_reg(client, ra, monkeypatch):
    with client.application.test_request_context():
        regs = ra.all_regs()
        osig = ra._h_org_sig()
        monkeypatch.setattr(ra, "_H_LINT", {})
        ra._health_compute(regs, osig)
        calls = []
        real = ra._health_lint
        monkeypatch.setattr(ra, "_health_lint", lambda r: calls.append(r["slug"]) or real(r))
        ra._health_compute(regs, osig)
        assert calls == []                                     # 그대로인 내규는 다시 점검하지 않는다
        i = next(k for k, r in enumerate(regs) if any(not a["deleted"] and a["body"] for a in r["articles"]))
        a0 = next(a for a in regs[i]["articles"] if not a["deleted"] and a["body"])
        changed = dict(regs[i], articles=[dict(a, body=a["body"] + " 고친 글") if a is a0 else a for a in regs[i]["articles"]])
        ra._health_compute(regs[:i] + [changed] + regs[i + 1:], osig)
        assert calls == [regs[i]["slug"]]


def test_external_and_org_override_do_not_share_cache(client, ra):
    full = client.post("/api/regagent/health", json={"law_info": {}}).get_json()
    ext = client.post("/api/regagent/health", json={"law_info": {}}, headers={"X-RA-Ctx": ra.make_ctx(external=True)}).get_json()
    assert ext["count"] == 0
    ovr = client.post("/api/regagent/health", json={"law_info": {}},
                      headers={"X-RA-Ctx": ra.make_ctx(org={"reg_word": "사규"})}).get_json()
    assert ovr["count"] == full["count"]
    assert client.post("/api/regagent/health", json={"law_info": {}}).get_json() == full   # 섞이지 않는다


# ── 기관 모드: 준비가 끝나면 미리 계산해 기관 폴더·KV 에 두고, 새 인스턴스는 그것을 읽는다 ──
@pytest.fixture
def org_env(tmp_path, monkeypatch):
    import alio
    import naegyu_orgs
    import naegyu_server as N
    monkeypatch.setattr(naegyu_orgs, "ORG_ROOT", str(tmp_path))
    org = {"id": OID, "name": "속도공단", "type": "준정부기관", "dept": "시험부", "apbaType": "A"}
    rows = [{"org": "속도공단", "orgId": OID, "title": t, "category": "K1400", "categoryName": "기타", "enf": enf, "mod": enf,
             "idx": str(i), "table": "COMM_RULE", "idxName": "RULE_NO", "superseded": False}
            for i, (t, enf) in enumerate([("보수규정", "20261023"), ("재무회계규정", "20260818")], 1)]
    files = {"1": (ROOT / "regulations/보수규정/original.hwpx").read_bytes(),
             "2": (ROOT / "regulations/재무회계규정/original.hwpx").read_bytes()}
    monkeypatch.setattr(alio, "list_orgs", lambda deadline=None: [org])
    monkeypatch.setattr(alio, "_search_org", lambda o, kw, cat, deadline=None: [dict(r) for r in rows])
    monkeypatch.setattr(alio, "rule_files", lambda r, deadline=None: [{"fileNo": r["idx"], "fileName": f"{r['title']}.hwpx"}])
    monkeypatch.setattr(alio, "pick_latest", lambda fs: fs[0] if fs else None)

    class _R:
        headers = {"content-type": "application/octet-stream"}
    monkeypatch.setattr(alio, "_request", lambda m, path, **k: (_R(), files[path.rsplit("=", 1)[1]]))
    kv = {}
    monkeypatch.setattr(naegyu_orgs, "_kv_on", lambda N_: True)
    monkeypatch.setattr(naegyu_orgs, "_kv_get", lambda N_, oid, keys: {k: json.loads(kv[f"{oid}:{k}"]) for k in keys if f"{oid}:{k}" in kv})
    monkeypatch.setattr(naegyu_orgs, "_kv_put", lambda N_, oid, k, item, ttl=0: kv.__setitem__(f"{oid}:{k}", json.dumps(item, ensure_ascii=False)))
    yield N, naegyu_orgs, kv
    naegyu_orgs._agent["ctx"].pop(OID, None)
    naegyu_orgs._ctx.pop(OID, None)


def _health(N, oid=OID):
    c = N.app.test_client()
    c.set_cookie(key="ng_org", value=oid)
    r = c.post("/agent/api/regagent/health", json={"law_info": {}})
    assert r.status_code == 200, r.get_data(as_text=True)[:300]
    return r.get_json()


def test_org_prepare_precomputes_and_new_instance_loads_it(org_env, monkeypatch):
    import reg_agent
    N, o, kv = org_env
    c = N.app.test_client()
    c.set_cookie(key="ng_org", value=OID)
    for _ in range(5):
        if c.post("/api/org/prepare", json={"org": OID}).get_json().get("done"):
            break
    path = os.path.join(o.org_dir(OID), o.HEALTH_KEY + ".json")
    saved = json.load(open(path, encoding="utf-8"))
    assert saved["fp"] and len(saved["rows"]) == 2 and f"{OID}:{o.HEALTH_KEY}" in kv      # 기관 폴더와 KV 에 남겼다
    want = _health(N)
    assert want["count"] == 2 and {r["title"] for r in want["rows"]} == {"보수규정", "재무회계규정"}

    # 새 인스턴스 흉내: 에이전트 캐시를 비우고 기관 폴더의 결과도 지운다 → KV 에 남긴 것을 읽고 다시 계산하지 않는다
    o._agent["ctx"].pop(OID, None)
    os.remove(path)
    monkeypatch.setattr(reg_agent, "_health_compute", lambda *a, **k: (_ for _ in ()).throw(AssertionError("다시 계산함")))
    got = _health(N)
    assert got == want and os.path.isfile(path)


def test_org_result_invalidated_when_reg_text_changes(org_env, monkeypatch):
    import reg_agent
    N, o, kv = org_env
    c = N.app.test_client()
    c.set_cookie(key="ng_org", value=OID)
    for _ in range(5):
        if c.post("/api/org/prepare", json={"org": OID}).get_json().get("done"):
            break
    fp0 = json.load(open(os.path.join(o.org_dir(OID), o.HEALTH_KEY + ".json"), encoding="utf-8"))["fp"]
    _health(N)
    man = json.load(open(os.path.join(o.org_dir(OID), "manifest.json"), encoding="utf-8"))
    tp = os.path.join(o.org_dir(OID), "regulations", man[0]["slug"], "text.txt")
    with open(tp, "a", encoding="utf-8") as f:
        f.write("\n제99조(시험) 「없는내규」 제1조에 따른다.\n")
    mp = os.path.join(o.org_dir(OID), "manifest.json")
    o._write_json(mp, man)                                     # 준비가 내규를 바꿀 때처럼 매니페스트도 새로 쓴다
    st = os.stat(mp)
    os.utime(mp, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
    calls = []
    real = reg_agent._health_compute
    monkeypatch.setattr(reg_agent, "_health_compute", lambda *a, **k: calls.append(1) or real(*a, **k))
    _health(N)
    assert calls == [1]                                        # 원문이 바뀌면 지문이 달라져 다시 계산한다
    fp1 = json.load(open(os.path.join(o.org_dir(OID), o.HEALTH_KEY + ".json"), encoding="utf-8"))["fp"]
    assert fp1 != fp0


def test_report_keeps_scoring_guide_separate_from_cited_rules(client, ra):
    with client.application.test_request_context():
        rep = ra.health_report({}, TODAY)
    assert isinstance(rep["rules"], list)
    assert {"weights", "grades", "age", "law"} <= set(rep["scoring_rules"])
