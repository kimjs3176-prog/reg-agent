"""새 서버 인스턴스의 첫 기관 요청(warm) — KV 왕복을 줄여 몇 초 안에 채운다.

· KV 묶음(pack): 준비가 끝난 기관 변환본을 큰 압축 조각 몇 개로 두고, 새 인스턴스는 조각을 동시에 받아 채운다
· 묶음이 깨졌거나 없으면 규정별 키로(예전 길) — 그리고 묶음을 새로 둔다
· 검색 색인은 KV 것이 맞으면 받기만(다시 만들지 않는다)
· 목록(list)이 LIST_TTL 보다 오래됐어도 변환본이 다 있으면 409 대신 채우고 목록은 뒤에서 새로 받는다
"""
import json
import os
import pathlib
import shutil
import threading
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
OID = "C9995"
LAT = 0.15                                                  # KV 왕복 한 번(초) — 운영 Upstash 와 비슷하게


@pytest.fixture
def kv(tmp_path, monkeypatch):
    os.environ.setdefault("NAEGYU_ORG_DIR", str(tmp_path / "orgs0"))
    import naegyu_server as N
    import naegyu_orgs as O
    monkeypatch.setattr(O, "ORG_ROOT", str(tmp_path / "orgs"))
    store, log, lock = {}, [], threading.Lock()

    def redis(cmds):
        time.sleep(LAT)
        out = []
        with lock:
            for c in cmds:
                log.append((c[0], c[1]))
                if c[0] == "SET":
                    store[c[1]] = c[2]
                    out.append("OK")
                elif c[0] == "GET":
                    out.append(store.get(c[1]))
                elif c[0] == "DEL":
                    out.append(1 if store.pop(c[1], None) is not None else 0)
                else:
                    out.append(None)
        return out
    monkeypatch.setattr(N, "_STATS_URL", "https://kv.test")
    monkeypatch.setattr(N, "_redis", redis)
    monkeypatch.setattr(O, "KV_MAX", 64 * 1024)              # 묶음이 여러 조각으로 나뉘는 길을 시험
    refreshed = []
    monkeypatch.setattr(O, "_refresh_list_bg", lambda oid: refreshed.append(oid))
    O._warm_fail.clear()

    man = json.load(open(ROOT / "regulations_manifest.json", encoding="utf-8"))[:8]
    regs = []
    for i, m in enumerate(man, 1):
        d = ROOT / "regulations" / m["slug"]
        html = (d / "index.html").read_text(encoding="utf-8")
        text = (d / "text.txt").read_text(encoding="utf-8") if (d / "text.txt").exists() else ""
        r = {"idx": str(i), "mod": "20260101", "title": m["title"], "enf": "20260101"}
        regs.append(r)
        e = {"title": m["title"], "category": "", "revision": "2026년도 1월 시행", "effective_date": "20260101",
             "searchable": bool(text), "source": "ALIO", "alio_idx": r["idx"], "alio_mod": r["mod"], "alio_title": m["title"],
             "uploader": "ALIO", "uploaded_at": "2026-01-01 00:00", "orig_ext": ".hwpx"}
        O._kv_put(N, OID, O._key(r), {"entry": e, "html": html, "text": text})

    def put_list(age=0.0):
        O._kv_put(N, OID, "list", {"org": {"id": OID, "name": "시험공단"}, "at": time.time() - age, "regs": regs})
    put_list()

    def fresh():                                             # 새 인스턴스: 임시 저장소·캐시 비움
        shutil.rmtree(O.org_dir(OID), ignore_errors=True)
        O._ctx.pop(OID, None)
        O._agent["ctx"].pop(OID, None)
        O._warm_fail.clear()
        log.clear()

    return {"N": N, "O": O, "store": store, "log": log, "regs": regs, "fresh": fresh, "put_list": put_list,
            "refreshed": refreshed}


def _tree(O):
    d = O.org_dir(OID)
    out = {"manifest": O._read_json(os.path.join(d, "manifest.json"))}
    for m in out["manifest"]:
        for fn in ("index.html", "text.txt"):
            p = os.path.join(d, "regulations", m["slug"], fn)
            out[f"{m['slug']}/{fn}"] = open(p, encoding="utf-8").read() if os.path.exists(p) else None
    return out


def test_kv_get_batches_run_concurrently(kv):
    N, O = kv["N"], kv["O"]
    keys = [O._key(r) for r in kv["regs"]] * 13              # 104 키 → 6 묶음
    t = time.time()
    got = O._kv_get(N, OID, keys)
    assert len(got) == len(kv["regs"])
    assert time.time() - t < 3 * LAT                         # 차례로면 6 × LAT


def test_pack_round_trip_and_fast_warm(kv, monkeypatch):
    N, O, log, store = kv["N"], kv["O"], kv["log"], kv["store"]
    kv["fresh"]()
    assert O.warm(OID)                                       # 첫 인스턴스: 묶음이 없어 규정별 키 → 묶음·색인을 KV 에 남긴다
    first = _tree(O)
    meta = O._kv_get(N, OID, [O.PACK_KEY])[O.PACK_KEY]
    assert meta["n"] == len(kv["regs"]) and meta["parts"] > 1
    assert O.DERIVED_KEY in O._kv_get(N, OID, [O.DERIVED_KEY])

    kv["fresh"]()
    monkeypatch.setattr(O, "derived_precompute", lambda oid: pytest.fail("KV 색인이 맞는데 다시 만듦"))
    monkeypatch.setattr(O, "prepare", lambda *a, **k: pytest.fail("묶음으로 다 채울 수 있는데 준비를 부름"))
    t = time.time()
    assert O.warm(OID)
    took = time.time() - t
    n_cmds = len([1 for op, _ in log if op == "GET"])    # 보관 기간 늘리기(EXPIRE)는 따로 센다
    assert any(op == "EVAL" and "ARGV[2]" in k for op, k in log)   # 쓰는 기관은 보관 기간을 늘린다
    assert _tree(O) == first                                 # 묶음으로 채운 것이 규정별로 채운 것과 같다
    item_keys = {f"ng:{OID}:{O._key(r)}" for r in kv["regs"]}
    assert not any(k in item_keys for _, k in log)           # 규정별 키는 읽지 않는다
    assert item_keys <= set(store)                          # 손상 복구용 규정별 키는 기존 TTL까지 유지한다
    assert not any(op == "SET" for op, _ in log)             # 다시 쓰지도 않는다
    # 왕복: 머리(목록·목차) 1번 + 조각들(동시에) — 차례로 부르면 조각 수만큼 걸린다
    parts = meta["parts"] + O._kv_get(N, OID, [O.DERIVED_KEY])[O.DERIVED_KEY]["parts"]
    assert n_cmds <= 5 + parts                               # 목록·목차 5개 + 조각마다 GET 하나
    assert took < 3 * LAT + 0.3, took                         # 왕복 두 번(머리 + 조각 동시) — 차례로면 5 × LAT 넘음
    st = O.status(OID)
    assert st["done"] and st["ready"] == len(kv["regs"]) and not st["stale"]


def test_corrupt_pack_falls_back_to_items(kv):
    N, O, store = kv["N"], kv["O"], kv["store"]
    kv["fresh"]()
    assert O.warm(OID)
    first = _tree(O)
    meta = O._kv_get(N, OID, [O.PACK_KEY])[O.PACK_KEY]
    k0 = f"ng:{OID}:{meta['base']}:0"
    store[k0] = store[k0][:-8] + "AAAAAAAA"                  # 조각 하나가 깨짐
    kv["fresh"]()
    called = []
    import naegyu_orgs
    orig = naegyu_orgs.prepare
    naegyu_orgs.prepare = lambda *a, **k: called.append(a[1])
    try:
        O.warm(OID)
    finally:
        naegyu_orgs.prepare = orig
    assert any(k == f"ng:{OID}:{O._key(kv['regs'][0])}" for _, k in kv["log"])   # 규정별 키를 찾아봤고
    assert called == []                                      # 남은 규정별 키로 복구하고 ALIO 재변환은 없다
    assert _tree(O) == first


def test_pack_missing_item_is_filled_from_item_keys(kv):
    """목록에 새 규정이 생겼는데 묶음에 없으면 그것만 규정별 키에서 받는다."""
    N, O = kv["N"], kv["O"]
    kv["fresh"]()
    assert O.warm(OID)
    regs = kv["regs"]
    extra = {"idx": "99", "mod": "20260202", "title": "새규정", "enf": "20260202"}
    O._kv_put(N, OID, O._key(extra), {"entry": {"title": "새규정", "alio_idx": "99", "alio_mod": "20260202"},
                                      "html": "<p>제1조(목적) 새</p>", "text": "제1조(목적) 새"})
    regs.append(extra)
    kv["put_list"]()
    kv["fresh"]()
    assert O.warm(OID)
    st = O.status(OID)
    assert st["done"] and st["ready"] == len(regs)
    got = [k for op, k in kv["log"] if op == "GET" and k.startswith(f"ng:{OID}:") and ":pack" not in k and ":derived" not in k and k.count(":") == 3]
    assert got == [f"ng:{OID}:99:20260202"]                  # 빠진 하나만


def test_stale_list_warms_instead_of_409(kv):
    N, O = kv["N"], kv["O"]
    kv["put_list"](age=O.LIST_TTL + 3600)                    # 하루가 지난 목록(변환본은 30일 TTL 로 남아 있음)
    kv["fresh"]()
    import alio
    orig = alio.list_orgs
    alio.list_orgs = lambda *a, **k: pytest.fail("warm 이 ALIO 를 부름")
    try:
        assert O.warm(OID)
    finally:
        alio.list_orgs = orig
    st = O.status(OID)
    assert st["done"] and st["stale"] and st["ready"] == len(kv["regs"])
    assert kv["refreshed"] == [OID]                           # 목록은 뒤에서 새로 받는다
    c = N.app.test_client()
    c.set_cookie(key="ng_org", value=OID)
    assert c.get("/api/internal/list").status_code == 200


def test_stale_list_with_missing_items_is_not_marked_ready(kv):
    N, O, store = kv["N"], kv["O"], kv["store"]
    kv["put_list"](age=O.LIST_TTL + 3600)
    store.pop(f"ng:{OID}:{O._key(kv['regs'][0])}")           # 변환본 하나가 KV 에 없다(묶음도 없음)
    kv["fresh"]()
    assert not O.warm(OID)
    assert not O.ready(OID)                                  # 빠진 채로 '준비됨'이 되지 않는다(화면이 준비를 이어 받는다)
    assert kv["refreshed"] == []


def test_list_kept_in_kv_longer_than_refresh_period(monkeypatch, tmp_path):
    # 목록을 하루(LIST_TTL)만 KV 에 두면 하루 뒤 새 서버가 채울 목록이 없어 409 — 변환본만큼 두고 새것인지는 저장 시각으로 본다
    import alio
    import naegyu_orgs as O
    import naegyu_server as N
    monkeypatch.setattr(O, "ORG_ROOT", str(tmp_path))
    sets = []
    monkeypatch.setattr(N, "_STATS_URL", "https://kv.example")
    monkeypatch.setattr(N, "_redis", lambda cmds: [sets.append(c) or "OK" for c in cmds])
    org = {"id": "C9995", "name": "시험공단", "type": "", "dept": "", "apbaType": ""}
    monkeypatch.setattr(alio, "list_orgs", lambda deadline=None: [org])
    monkeypatch.setattr(alio, "_search_org", lambda o, kw, cat, deadline=None: [])
    monkeypatch.setattr(alio, "_mark_superseded", lambda rows: rows)
    monkeypatch.setitem(O._mods, "server", N)
    O.reg_list("C9995", force=True)
    ex = [int(c[c.index("EX") + 1]) for c in sets if c[0] == "SET" and c[1] == "ng:C9995:list"]
    assert ex and ex[0] >= 2 * 86400 and O.LIST_KEEP > O.LIST_TTL   # KV 는 중계(며칠) — 그래도 목록 갱신 주기(하루)보다는 길게


def test_prepare_on_partial_instance_fills_from_pack(kv, monkeypatch):
    """일부만 받아 둔 서버(로컬 manifest 가 모자람) — 다른 서버가 묶음을 두며 규정별 키를 지웠어도
    prepare 가 ALIO 에서 다시 받지 않고 묶음에서 채운다(운영: 한국마사회 38개를 하루 두 번 다시 받음)."""
    N, O = kv["N"], kv["O"]
    kv["fresh"]()
    assert O.warm(OID)                                       # 묶음을 독립적으로 복원할 수 있게 저장
    first = _tree(O)
    for r in kv["regs"]:
        kv["store"].pop(f"ng:{OID}:{O._key(r)}", None)         # TTL 만료를 재현
    d = O.org_dir(OID)                                       # 이 서버는 앞의 넷만 가진 채로 남았다
    man = O._read_json(os.path.join(d, "manifest.json"))
    keep = {O._key(r) for r in kv["regs"][:4]}
    for m in man:
        if f"{m['alio_idx']}:{m['alio_mod']}" not in keep:
            shutil.rmtree(os.path.join(d, "regulations", m["slug"]), ignore_errors=True)
    O._write_json(os.path.join(d, "manifest.json"), [m for m in man if f"{m['alio_idx']}:{m['alio_mod']}" in keep])
    O._ctx.pop(OID, None)
    monkeypatch.setattr(O, "_convert", lambda *a, **k: pytest.fail("묶음에 있는데 ALIO 에서 다시 받음"))
    st = O.prepare(N, OID, budget=10)
    assert st["done"] and st["ready"] == len(kv["regs"])
    assert {m["title"] for m in _tree(O)["manifest"]} == {m["title"] for m in first["manifest"]}
