"""범용 내규똑똑 — 화면에서 ALIO 기관을 고르면 그 기관 공시 내규로 조회한다(naegyu_orgs.py).

ALIO 는 흉내 낸다: 기관 하나(시험공단)에 내규 셋 — HWPX 둘(저장소의 보수규정·재무회계규정 원본), 본문을 읽을 수 없는 파일 하나.
"""
import json
import os
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
OID = "C9999"


@pytest.fixture(scope="module")
def ng(tmp_path_factory):
    os.environ["NAEGYU_ORG_DIR"] = str(tmp_path_factory.mktemp("orgs"))
    import naegyu_orgs
    naegyu_orgs.ORG_ROOT = os.environ["NAEGYU_ORG_DIR"]
    import naegyu_server as N
    return N


@pytest.fixture
def fake_alio(monkeypatch):
    import alio
    org = {"id": OID, "name": "시험공단", "type": "준정부기관", "dept": "시험부", "apbaType": "A"}
    rows = [{"org": "시험공단", "orgId": OID, "title": t, "category": "K1400", "categoryName": "기타", "enf": enf, "mod": enf,
             "idx": str(i), "table": "COMM_RULE", "idxName": "RULE_NO", "superseded": False}
            for i, (t, enf) in enumerate([("보수규정", "20261023"), ("재무회계규정", "20260818"), ("깨진규정", "20260101")], 1)]
    files = {"1": (ROOT / "regulations/보수규정/original.hwpx").read_bytes(),
             "2": (ROOT / "regulations/재무회계규정/original.hwpx").read_bytes(), "3": b"\x00\x01 not a document"}
    monkeypatch.setattr(alio, "list_orgs", lambda deadline=None: [org, {"id": "C0001", "name": "다른공사", "type": "", "dept": "", "apbaType": ""}])
    monkeypatch.setattr(alio, "_search_org", lambda o, kw, cat, deadline=None: [dict(r) for r in rows])
    monkeypatch.setattr(alio, "rule_files", lambda r, deadline=None: [{"fileNo": r["idx"], "fileName": f"{r['title']}.hwpx" if r["idx"] != "3" else "깨진규정.bin"}])
    monkeypatch.setattr(alio, "pick_latest", lambda fs: fs[0] if fs else None)

    class _R:
        headers = {"content-type": "application/octet-stream"}
    monkeypatch.setattr(alio, "_request", lambda m, path, **k: (_R(), files[path.rsplit("=", 1)[1]]))
    return rows


def _prep(c):
    for _ in range(5):
        d = c.post("/api/org/prepare", json={"org": OID}).get_json()
        if d.get("done"):
            return d
    return d


def test_search_and_prepare_and_swap(ng, fake_alio):
    c = ng.app.test_client()
    d = c.get("/api/org/search", query_string={"q": "시험"}).get_json()
    assert d["success"] and d["orgs"][0]["id"] == OID and d["orgs"][0]["name"] == "시험공단"
    assert c.get("/api/org/search", query_string={"q": ""}).get_json()["orgs"] == []

    c.set_cookie(key="ng_org", value=OID)
    # 준비 전: 데이터 요청은 409(org_not_ready) — 화면이 준비를 돌린다
    r = c.get("/api/internal/list")
    assert r.status_code == 409 and r.get_json()["org_not_ready"]
    d = _prep(c)
    assert d["done"] and d["total"] == 3 and d["ready"] == 2 and d["failed"][0]["title"] == "깨진규정"

    # 그 기관 내규로 답한다(저장소 번들 내규는 안 보인다)
    lst = c.get("/api/internal/list").get_json()
    assert lst.get("count") == 2, lst
    doc = c.get("/api/internal/doc", query_string={"name": "보수규정"}).get_json()
    assert doc["success"] and "제1조" in doc["text"] and doc.get("revision") == "2026년도 10월 시행"
    assert c.get("/api/internal/doc", query_string={"name": "여비규정"}).get_json().get("success") is not True
    s = c.get("/api/internal/search", query_string={"query": "보수규정 제1조"}).get_json()
    assert (s.get("structured") or [{}])[0].get("title") == "보수규정"

    # 원문 페이지는 /org-regs/<기관>/… (번들 /regulations/ 와 섞이지 않게), 경로 벗어나기는 막는다
    orig = c.get("/api/internal/original", query_string={"name": "보수규정"}).get_json()
    url = orig.get("html_url", "")
    assert url.startswith(f"/org-regs/{OID}/"), orig
    r = c.get(url)
    assert r.status_code == 200 and "script-src 'none'" in r.headers["Content-Security-Policy"]
    assert c.get(f"/org-regs/{OID}/../list.json").status_code == 404

    # 요청이 끝나면 기본(저장소 번들) 데이터로 돌아온다
    c2 = ng.app.test_client()
    assert c2.get("/api/internal/list").get_json().get("count", 0) > 100
    assert ng.REG_URL_PREFIX == "/regulations" and len(ng._load_reg_manifest()) > 100

    # 첫 화면은 고른 기관 이름으로
    page = c.get("/").get_data(as_text=True)
    assert "시험공단" in page and '"mode": "org"' in page

    # 업로드·삭제는 막는다
    assert c.post("/api/regs/upload", data={}).status_code == 403


def test_require_pick(ng, monkeypatch):
    monkeypatch.setenv("NAEGYU_REQUIRE_ORG", "1")
    c = ng.app.test_client()
    r = c.get("/api/internal/list")
    assert r.status_code == 409 and r.get_json()["need_org"]
    st = c.get("/api/org/status").get_json()
    assert st["require_pick"] and st["mode"] == "pick" and not st["done"]
    page = c.get("/").get_data(as_text=True)
    assert '"require_pick": true' in page and "한국농업기술진흥원" not in page.split("window.__ORG__", 1)[1][:400]


def test_bad_org_ids(ng):
    c = ng.app.test_client()
    c.set_cookie(key="ng_org", value="../../etc")
    assert c.get("/api/internal/list").status_code == 200          # 잘못된 코드는 무시(기본 데이터)
    assert c.post("/api/org/prepare", json={"org": "x/../y"}).status_code == 400
    assert c.get("/org-regs/zz/../../etc/passwd").status_code == 404


def test_surrogates_from_hwp_text_are_dropped():
    import naegyu_orgs
    assert naegyu_orgs._nosur("제1조\ud800(목적)\udfff") == "제1조(목적)"


def test_old_failures_are_retried(ng, fake_alio, tmp_path, monkeypatch):
    """변환기를 고친 뒤(FAIL_V 가 바뀌면) 예전 판에서 실패한 규정을 다시 시도한다."""
    import naegyu_orgs
    monkeypatch.setattr(naegyu_orgs, "ORG_ROOT", str(tmp_path))
    d = naegyu_orgs.org_dir(OID)
    os.makedirs(d, exist_ok=True)
    naegyu_orgs._write_json(os.path.join(d, "failed.json"), {"1:20261023": {"title": "보수규정", "error": "예전 오류", "v": 1}})
    st = naegyu_orgs.status(OID)
    assert st["failed"] == []
    for _ in range(5):
        st = naegyu_orgs.prepare(ng, OID)
        if st["done"]:
            break
    assert st["ready"] == 2 and [f["title"] for f in st["failed"]] == ["깨진규정"]


def test_agent_uses_selected_org(ng, fake_alio, monkeypatch):
    """에이전트 탭(/agent/api)·에이전트 MCP(/mcp?org=)도 고른 기관 내규로 — 범용 배포(MCP_ONLY)에서도."""
    import reg_agent
    c = ng.app.test_client()
    c.set_cookie(key="ng_org", value=OID)
    _prep(c)
    n_bundled = ng.app.test_client().get("/agent/api/regagent/catalog").get_json()["count"]
    d = c.get("/agent/api/regagent/catalog").get_json()
    assert sorted(x["title"] for x in d["regs"]) == ["보수규정", "재무회계규정"] and n_bundled > 100
    assert ng.app.test_client().get("/agent/api/regagent/catalog").get_json()["count"] == n_bundled   # 되돌림
    cfg = c.get("/agent/api/regagent/config").get_json()
    assert (cfg.get("org") or {}).get("org_name") == "시험공단"

    # 범용 배포: 저장소 내규는 비고(MCP_ONLY), 고른 기관이면 그 기관 내규
    monkeypatch.setenv("MCP_ONLY", "1")
    monkeypatch.setattr(reg_agent, "MCP_ONLY", True)
    import naegyu_orgs
    naegyu_orgs._agent["ctx"].clear()
    assert ng.app.test_client().get("/agent/api/regagent/catalog").get_json()["count"] == 0
    assert c.get("/agent/api/regagent/catalog").get_json()["count"] == 2
    rpc = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    t0 = {t["name"] for t in ng.app.test_client().post("/mcp", json=rpc).get_json()["result"]["tools"]}
    t1 = {t["name"] for t in ng.app.test_client().post(f"/mcp?org={OID}", json=rpc).get_json()["result"]["tools"]}
    assert "health_check" not in t0 and "health_check" in t1                  # 기관을 주면 등록 내규 제·개정 도구까지
    assert {"search_regulations", "find_org"} <= t0                          # 조회 도구는 늘(agency 로 기관을 정한다)

    # 준비 안 된 기관이면 화면이 준비를 돌리게 409
    c2 = ng.app.test_client()
    c2.set_cookie(key="ng_org", value="C0001")
    r = c2.get("/agent/api/regagent/catalog")
    assert r.status_code == 409 and r.get_json()["org_not_ready"]


def test_agent_empty_cache_shapes_match_agent():
    """에이전트에 캐시가 새로 생기거나 모양이 바뀌면 기관 전환 목록(_AG_RA·_agent_empty)도 맞춰야 한다."""
    import re
    import reg_agent
    import naegyu_orgs as o
    e = o._agent_empty()["ra"]
    for k, v in e.items():
        cur = getattr(reg_agent, k)
        assert type(cur) is type(v) and (not isinstance(v, dict) or not v or set(v) == set(cur)), k
    src = open(reg_agent.__file__, encoding="utf-8").read()
    used = set(re.findall(r"_cache_(?:get|put)\((_[A-Z_]+)", src))
    assert used <= set(o._AG_RA), f"기관 전환에서 빠진 에이전트 캐시: {used - set(o._AG_RA)}"


def test_regs_mcp_links_carry_org(ng, fake_alio):
    import json as _j
    c = ng.app.test_client()
    c.set_cookie(key="ng_org", value=OID)
    _prep(c)
    r = ng.app.test_client().post(f"/mcp?org={OID}", data=_j.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                  "params": {"name": "get_article", "arguments": {"regulation": "보수규정", "article": "1"}}}),
                                  content_type="application/json", headers={"Accept": "application/json, text/event-stream"})
    txt = "".join(x.get("text", "") for x in r.get_json()["result"]["content"])
    assert f"&org={OID}" in txt
    html = open(os.path.join(str(ROOT), "index.html"), encoding="utf-8").read()
    assert "u.searchParams.get('org')" in html            # 화면은 ?org= 를 쿠키로 받아 그 기관으로 연다


def test_prepare_dialog_shows_eta():
    """불러오기 창에 예상 시간 — 처음엔 건수×0.6초(운영 측정), 8건 넘게 받으면 실제 속도로, 그 사이 1초마다 줄어듦."""
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "const PER=0.6;" in html and "남은 시간 약 " in html and "(보통 1~2분)" in html
    assert "setInterval(()=>{ const st=document.getElementById('opStat')" in html and "clearInterval(tick)" in html


def test_reopen_continues_quietly():
    """다시 연 화면의 서버에 그 기관 내규가 일부 있으면 진행률 창 없이 뒤에서 이어 받는다(창이 계속 떠 있던 문제)."""
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "async function _orgPrepareQuiet(id)" in html and "if(d.ready>0) _orgPrepareQuiet(o.id);" in html


def test_upstash_env_any_prefix(ng, monkeypatch):
    """Vercel 에서 Upstash 를 연결할 때 앞 이름(prefix)을 바꿔도(STORAGE_…) 저장소를 찾는다."""
    import os as _os
    for k in [k for k in _os.environ if "KV" in k or "REDIS" in k or "STORAGE" in k]:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("STORAGE_REST_API_URL", "https://abc-1.upstash.io")
    monkeypatch.setenv("STORAGE_REST_API_TOKEN", "t0k")
    assert ng._stats_env() == ("https://abc-1.upstash.io", "t0k")
    monkeypatch.delenv("STORAGE_REST_API_URL")
    monkeypatch.delenv("STORAGE_REST_API_TOKEN")
    monkeypatch.setenv("STORAGE_URL", "rediss://default:p%40ss@abc-1.upstash.io:6379")
    assert ng._stats_env() == ("https://abc-1.upstash.io", "p@ss")


def test_evict_idle_and_too_many(ng, tmp_path, monkeypatch):
    """서버 부담 줄이기: 오래 안 쓴 기관·기관 수 상한을 넘는 가장 오래된 기관은 임시 저장소에서 지운다."""
    import time as _t
    import naegyu_orgs as o
    monkeypatch.setattr(o, "ORG_ROOT", str(tmp_path))
    monkeypatch.setattr(o, "MAX_ORGS", 3)
    monkeypatch.setattr(o, "ORG_IDLE", 3600)
    now = _t.time()
    for i, age in enumerate([10, 20, 30, 40, 7200]):           # C0001(최근) … C0005(2시간 전)
        oid = f"C000{i + 1}"
        os.makedirs(o.org_dir(oid))
        open(os.path.join(o.org_dir(oid), ".used"), "w").close()
        os.utime(os.path.join(o.org_dir(oid), ".used"), (now - age, now - age))
    gone = o.evict(keep="C0001")
    assert set(gone) == {"C0005", "C0004"} and sorted(os.listdir(tmp_path)) == ["C0001", "C0002", "C0003"]   # 상한 3개


def test_prepare_busy_when_too_many_at_once(ng, fake_alio, monkeypatch):
    """한 서버에서 동시에 준비하는 기관 수를 넘으면 기다리라고(busy) 답한다 — 화면은 잠시 뒤 다시 부른다."""
    import threading
    import naegyu_orgs as o
    monkeypatch.setattr(o, "_prep_sem", threading.BoundedSemaphore(1))
    o._prep_sem.acquire()
    try:
        d = ng.app.test_client().post("/api/org/prepare", json={"org": OID}).get_json()
        assert d["success"] and d["busy"]
    finally:
        o._prep_sem.release()
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "if(d.busy){" in html and "if(d.busy) await" in html


def test_org_list_shared_through_kv(ng, fake_alio, tmp_path, monkeypatch):
    """기관 규정 목록은 KV 에 두어 다른 서버가 ALIO 를 다시 부르지 않는다."""
    import naegyu_orgs as o
    monkeypatch.setattr(o, "ORG_ROOT", str(tmp_path))
    store = {}
    monkeypatch.setattr(ng, "_STATS_URL", "https://kv.test")

    def fake_redis(cmds):
        out = []
        for c in cmds:
            if c[0] == "SET":
                store[c[1]] = c[2]; out.append("OK")
            else:
                out.append(store.get(c[1]))
        return out
    monkeypatch.setattr(ng, "_redis", fake_redis)
    a = o.reg_list(OID)
    assert f"ng:{OID}:list" in store
    import alio
    monkeypatch.setattr(alio, "_search_org", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ALIO 를 다시 부름")))
    import shutil
    shutil.rmtree(o.org_dir(OID))                       # 다른 서버(임시 저장소 없음)인 셈
    assert [r["title"] for r in o.reg_list(OID)["regs"]] == [r["title"] for r in a["regs"]]


def test_browser_bundle_seed_roundtrip(ng, fake_alio, tmp_path, monkeypatch):
    """사용자 PC(브라우저) 보관: 서명한 묶음을 받아 두었다가, 빈 서버에 올리면 ALIO 없이 채운다. 위조·다른 기관은 받지 않는다."""
    import gzip as _gz
    import json as _j
    import shutil
    import naegyu_orgs as o
    monkeypatch.setattr(o, "ORG_ROOT", str(tmp_path))
    monkeypatch.setenv("NAEGYU_SEAL_KEY", "test-seal-key")
    c = ng.app.test_client()
    c.set_cookie(key="ng_org", value=OID)
    _prep(c)
    b = c.get(f"/api/org/bundle?org={OID}&part=0").get_json()
    assert b["success"] and b["parts"] >= 1 and len(b["items"]) == 2 and all(x["s"] for x in b["items"])
    items = b["items"]

    # 새 서버(임시 저장소 비어 있음) — ALIO 파일 받기는 막는다(목록만 받음)
    shutil.rmtree(o.org_dir(OID))
    import alio
    monkeypatch.setattr(alio, "_request", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ALIO 파일을 다시 받음")))
    assert c.get("/api/internal/list").status_code == 409
    forged = dict(items[1], d=items[1]["d"].replace("제1조", "제9조"))
    body = _gz.compress(_j.dumps({"items": [items[0], forged]}).encode())
    d = c.post(f"/api/org/seed?org={OID}", data=body, content_type="application/octet-stream").get_json()
    assert d["success"] and d["accepted"] == 1 and d["rejected"] == 1
    d = c.post(f"/api/org/seed?org={OID}", json={"items": items}).get_json()
    assert d["accepted"] == 1 and d["skipped"] == 1 and d["ready"] == 2           # 이미 있는 것은 건너뜀
    assert c.get("/api/internal/list").get_json()["count"] == 2

    # 다른 기관 코드로 올려도 받지 않는다
    other = c.post("/api/org/seed?org=C0001", json={"items": items}).get_json()
    assert other.get("accepted", 0) == 0

    # 비밀값이 없으면 브라우저 보관을 쓰지 않는다
    monkeypatch.delenv("NAEGYU_SEAL_KEY")
    assert c.get(f"/api/org/bundle?org={OID}").get_json()["disabled"]
    assert c.post(f"/api/org/seed?org={OID}", json={"items": items}).status_code == 404


def test_pc_storage_in_page():
    """화면: 다 불러오면 이 PC(IndexedDB)에 저장, 서버가 비어 있으면 먼저 이 PC 보관본으로 채운다."""
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "indexedDB.open(_PC_DB,1)" in html and "async function _pcSeed(id, onStat)" in html and "_pcSave(id, d.ready, name).catch(()=>false)" in html
    assert "const seeded=await _pcSeed(id," in html and "CompressionStream('gzip')" in html


def test_pc_storage_notice(ng, monkeypatch):
    """브라우저 저장 안내 — 켜져 있을 때(NAEGYU_SEAL_KEY)만 안내하고, 저장된 기관을 보여 주고 지울 수 있다."""
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "이 브라우저에도 저장</b>됩니다" in html and "async function _pcListView()" in html and "모두 지우기" in html
    monkeypatch.setenv("NAEGYU_SEAL_KEY", "k")
    assert '"pc_store": true' in ng.app.test_client().get("/").get_data(as_text=True)
    monkeypatch.delenv("NAEGYU_SEAL_KEY")
    assert '"pc_store": false' in ng.app.test_client().get("/").get_data(as_text=True)


def test_bundle_parts_fit_response_limit(ng, fake_alio, tmp_path, monkeypatch):
    """묶음 조각은 Vercel 응답 상한(4.5MB) 안 — 한글을 풀지 않고 UTF-8 로, 조각은 100만 글자 이하."""
    import naegyu_orgs as o
    monkeypatch.setattr(o, "ORG_ROOT", str(tmp_path))
    monkeypatch.setenv("NAEGYU_SEAL_KEY", "k")
    c = ng.app.test_client()
    c.set_cookie(key="ng_org", value=OID)
    _prep(c)
    r = c.get(f"/api/org/bundle?org={OID}&part=0")
    assert r.status_code == 200 and len(r.data) < 4_000_000 and b"\\uc81c" not in r.data
    assert o.BUNDLE_PART <= 1_000_000


def test_cold_server_warms_from_kv(ng, fake_alio, tmp_path, monkeypatch):
    """새 서버 인스턴스: 다른 서버가 KV 에 남긴 기관 데이터가 있으면 409 없이 그 자리에서 불러와 답한다."""
    import naegyu_orgs as o
    monkeypatch.setattr(o, "ORG_ROOT", str(tmp_path))
    store = {}
    monkeypatch.setattr(ng, "_STATS_URL", "https://kv.test")

    def fake_redis(cmds):
        out = []
        for c in cmds:
            if c[0] == "SET":
                store[c[1]] = c[2]; out.append("OK")
            else:
                out.append(store.get(c[1]))
        return out
    monkeypatch.setattr(ng, "_redis", fake_redis)
    o.prepare(ng, OID, budget=60)                       # 첫 서버가 준비(KV 에 남김)
    import shutil
    shutil.rmtree(o.org_dir(OID))                       # 새 서버(임시 저장소 비어 있음)
    o._ctx.pop(OID, None); o._agent["ctx"].pop(OID, None); o._warm_fail.clear()
    import alio
    monkeypatch.setattr(alio, "_request", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ALIO 를 다시 부름")))
    c = ng.app.test_client()
    c.set_cookie(key="ng_org", value=OID)
    r = c.get("/agent/api/regagent/catalog")
    assert r.status_code == 200 and r.get_json()["count"] == 2
    # KV 에도 없는 기관은 예전처럼 409(화면의 준비 창이 맡는다)
    c2 = ng.app.test_client()
    c2.set_cookie(key="ng_org", value="C0001")
    assert c2.get("/agent/api/regagent/catalog").status_code == 409


def test_infer_org_from_texts(tmp_path):
    """기관장 직위·내규 관리 근거 규정을 그 기관 내규 글에서 짐작한다."""
    import naegyu_orgs as o
    man = []
    for i, (title, body) in enumerate([("내규관리규정", "제1조(목적) 원장은 내규를 관리한다. " * 6),
                                       ("인사규정", "제1조(목적) 원장이 임명한다. 부원장은 보좌한다. 이사장의 승인 " * 3),
                                       ("문서관리규정", "제1조(목적) 원장은 문서를 관리한다.")]):
        d = tmp_path / "regulations" / f"r{i}"
        d.mkdir(parents=True)
        (d / "text.txt").write_text(body, encoding="utf-8")
        man.append({"slug": f"r{i}", "title": title})
    (tmp_path / "manifest.json").write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")
    assert o.infer_org(str(tmp_path), "시험원") == {"head": "원장", "deputy": "부원장", "rules_name": "내규관리규정"}
    (tmp_path / "manifest.json").write_text("[]", encoding="utf-8")
    assert o.infer_org(str(tmp_path), "시험원") == {}


def test_graph_org_prefixed_and_wrapped_citations(ra, monkeypatch):
    """「한국임업진흥원 일상감사 실시지침」(기관명을 붙인 우리 내규)·PDF 줄바꿈으로 갈린 이름도 같은 내규로 잇는다."""
    regs = [{"slug": "감사규정", "title": "감사규정", "category": "", "revision": "", "articles": [], "addenda": "", "appendix": ""},
            {"slug": "일상감사_실시지침", "title": "일상감사 실시지침", "category": "", "revision": "", "articles": [], "addenda": "", "appendix": ""}]
    monkeypatch.setattr(ra, "all_regs", lambda: regs)
    monkeypatch.setattr(ra, "_reg_text", lambda r: "「시험원 일상감\n사 실시지침」에 따른다." if r["slug"] == "감사규정" else "")
    monkeypatch.setattr(ra, "ORG", {**dict(ra.ORG), "org_name": "시험원", "org_short": "시험원"})
    monkeypatch.setattr(ra, "_GRAPH_CACHE", {"key": None, "v": None})
    g = ra.citation_graph()
    assert not g["broken"] and g["edges"]


def test_bundle_on_empty_instance_warms_first(ng, fake_alio, tmp_path, monkeypatch):
    """묶음 요청이 그 기관 데이터가 없는 서버로 가면 404 대신 KV 에서 채운 뒤 준다(브라우저 보관 실패 방지)."""
    import naegyu_orgs as o
    monkeypatch.setattr(o, "ORG_ROOT", str(tmp_path))
    monkeypatch.setenv("NAEGYU_SEAL_KEY", "test-seal-key")
    c = ng.app.test_client()
    calls = []
    monkeypatch.setattr(o, "warm", lambda oid, budget=20.0: calls.append(oid) or False)
    r = c.get(f"/api/org/bundle?org={OID}&part=0")
    assert r.status_code == 404 and calls == [OID] and r.get_json()["transient"]
    _prep(c)
    calls.clear()
    assert c.get(f"/api/org/bundle?org={OID}&part=0").get_json()["success"] and calls == []


def test_pc_save_has_version_and_retry_validation():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "seen.has(x.k)) return false;" in html and "for(let t=0;t<3;t++)" in html
