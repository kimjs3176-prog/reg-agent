"""Upstash 용량 — 기관 변환본을 두 벌(규정별 키 + 묶음) 두지 않고, 예전에 남은 중복은 정리한다."""
import fnmatch

import pytest


@pytest.fixture
def kv(tmp_path, monkeypatch):
    import naegyu_server as N
    import naegyu_orgs as O
    monkeypatch.setattr(O, "ORG_ROOT", str(tmp_path / "orgs"))
    store, ttl = {}, {}

    def redis(cmds):
        out = []
        for c in cmds:
            op = c[0]
            if op == "SET":
                if "NX" in c and c[1] in store:
                    out.append(None)
                    continue
                store[c[1]] = c[2]
                out.append("OK")
            elif op == "GET":
                out.append(store.get(c[1]))
            elif op == "DEL":
                out.append(1 if store.pop(c[1], None) is not None else 0)
            elif op == "STRLEN":
                out.append(len(store.get(c[1]) or ""))
            elif op == "EXPIRE":
                ttl[c[1]] = int(c[2])
                out.append(1 if c[1] in store else 0)
            elif op == "SCAN":
                out.append(["0", [k for k in store if fnmatch.fnmatch(k, c[3])]])
            else:
                out.append(None)
        return out
    monkeypatch.setattr(N, "_STATS_URL", "https://kv.test")
    monkeypatch.setattr(N, "_redis", redis)
    return N, O, store, ttl


def test_gc_drops_item_keys_and_old_pack_parts(kv):
    N, O, store, _ = kv
    for k in ("1:20260101", "2:20260101", "list", "pack:aaaaaaaaaaaa:0", "pack:aaaaaaaaaaaa:1", "pack:bbbbbbbbbbbb:0",
              "derived", "derived:0", "ra_health", "prev:123"):
        store[f"ng:C0001:{k}"] = "x" * 10
    O._kv_put(N, "C0001", O.PACK_KEY, {"v": O.PACK_V, "base": "pack:bbbbbbbbbbbb", "parts": 1, "sha": "b" * 64})
    store["ng:C0002:1:20260101"] = "y"                       # 묶음이 아직 없는 기관(준비 중) — 건드리지 않는다
    store["st:pv:total"] = "5"                               # 이용 통계는 대상 아님
    r = O.kv_gc(N, usage=True)
    assert r["deleted"] == 4 and r["orgs"] == 2
    left = {k for k in store if k.startswith("ng:C0001:")}
    assert left == {f"ng:C0001:{k}" for k in ("list", "pack", "pack:bbbbbbbbbbbb:0", "derived", "derived:0", "ra_health", "prev:123")}
    assert "ng:C0002:1:20260101" in store and "st:pv:total" in store
    assert r["usage"]["item"]["keys"] == 3 and "pack" in r["usage"]
    assert O._kv_get(N, "C0001", [O.PACK_KEY])[O.PACK_KEY]["dropped"]


def test_ttls_shorter_and_prev_text_short(kv):
    _, O, _, _ = kv
    assert O.KV_TTL <= 3 * 86400 and O.PREV_TTL <= 2 * 86400 and O.LIST_KEEP == O.KV_TTL   # KV 는 중계 — 오래 두는 곳은 브라우저


def test_drop_items_only_after_pack_meta_written(kv, monkeypatch):
    N, O, store, _ = kv
    import json
    import os
    d = O.org_dir("C0003")
    os.makedirs(d, exist_ok=True)
    json.dump([{"title": "가", "alio_idx": "7", "alio_mod": "20260101", "slug": "가"}], open(os.path.join(d, "manifest.json"), "w"))
    store["ng:C0003:7:20260101"] = "item"
    O._drop_items(N, "C0003", {"v": O.PACK_V, "base": "pack:cccccccccccc", "parts": 1})
    assert "ng:C0003:7:20260101" not in store and O._kv_get(N, "C0003", [O.PACK_KEY])[O.PACK_KEY]["dropped"]


def test_full_kv_evicts_least_recently_used_orgs(kv, monkeypatch):
    """운영(2026-12-05~): KV 가 가득 차 모든 쓰기가 막혔다 — 오래 안 쓴 기관부터 지우고 쓰기를 다시 한다."""
    N, O, store, ttl = kv
    base = N._redis
    full = {"on": True}

    def redis(cmds):
        if full["on"] and any(c[0] == "SET" for c in cmds):
            if len([k for k in store if k.startswith("ng:")]) > 9:
                raise RuntimeError("OOM command not allowed when used memory > 'maxmemory'.")
        out = []
        for c in cmds:
            out.append(ttl.get(c[1], -1) if c[0] == "TTL" else base([c])[0])
        return out
    monkeypatch.setattr(N, "_redis", redis)
    monkeypatch.setitem(O._room_state, "at", 0.0)
    for i, oid in enumerate(("C0001", "C0002", "C0003", "C0004")):
        for k in ("list", "pack", "pack:aaaaaaaaaaaa:0"):
            store[f"ng:{oid}:{k}"] = "x"
        ttl[f"ng:{oid}:list"] = 1000 * (i + 1)               # C0001 이 가장 오래 안 씀
    store["st:pv:total"] = "5"
    assert O._kv_put(N, "C0004", "x", {"a": 1})               # 가득 참 → C0001 을 비우고 다시 써서 성공
    assert not any(k.startswith("ng:C0001:") for k in store)
    assert "ng:C0002:list" in store and "ng:C0004:x" in store and "st:pv:total" in store
    monkeypatch.setitem(O._room_state, "at", 0.0)              # 공간 문제가 아닌 오류로는 남의 데이터를 지우지 않는다
    assert not O._kv_make_room(N, "C0004", RuntimeError("ERR wrong number of arguments"))
    assert "ng:C0002:list" in store


def test_kv_keeps_at_most_max_orgs(kv, monkeypatch):
    """KV 는 중계만 — 기관 수 상한을 넘으면 가득 차기 전에 오래 안 쓴 기관부터 비운다."""
    N, O, store, ttl = kv
    base = N._redis
    monkeypatch.setattr(N, "_redis", lambda cmds: [ttl.get(c[1], -1) if c[0] == "TTL" else base([c])[0] for c in cmds])
    monkeypatch.setattr(O, "KV_MAX_ORGS", 3)
    for i, oid in enumerate(("C0001", "C0002", "C0003", "C0004")):
        for k in ("list", "pack", "pack:aaaaaaaaaaaa:0"):
            store[f"ng:{oid}:{k}"] = "x"
        ttl[f"ng:{oid}:list"] = 1000 * (i + 1)               # C0001 이 가장 오래 안 씀
    store["st:pv:total"] = "5"
    assert O._kv_cap_orgs(N, "C0005") == 2                   # 4곳 + 새 기관 = 5 → 3곳으로
    assert not any(k.startswith(("ng:C0001:", "ng:C0002:")) for k in store)
    assert "ng:C0003:list" in store and "ng:C0004:pack" in store and "st:pv:total" in store
    assert O._kv_cap_orgs(N, "C0004") == 0                   # 이미 있는 기관은 늘지 않는다


def test_org_file_warms_or_says_loading(kv, monkeypatch):
    """다른 서버에서 불러 둔 기관의 별지·원문 링크 — 이 서버에 없으면 KV 에서 채워 보고, 안 되면 '불러오는 중'(자동 다시 열기)."""
    N, O, _, _ = kv
    calls = []
    monkeypatch.setattr(O, "ready", lambda oid: False)
    monkeypatch.setattr(O, "warm", lambda oid, budget=20.0: calls.append(oid) or False)
    r = N.app.test_client().get("/org-regs/C0028/기금운용본부_운영규정/form_1.html")
    assert calls == ["C0028"] and r.status_code == 503 and "불러오는 중" in r.get_data(as_text=True)
    assert N.app.test_client().get("/org-regs/C0028/../../etc/passwd").status_code == 404


def test_org_file_fills_partial_instance(kv, monkeypatch):
    """일부만 받아 둔 서버(ready 이지만 덜 끝남)에 그 규정 파일이 없으면 저장소에 있는 것으로 채워 본다
    (운영: 우체국시설관리단 「여비지급 세칙」 원문이 '없는 파일입니다')."""
    N, O, _, _ = kv
    calls = []
    monkeypatch.setattr(O, "ready", lambda oid: True)
    monkeypatch.setattr(O, "status", lambda oid: {"done": False})
    monkeypatch.setattr(O, "prepare", lambda N_, oid, budget=0, lock_wait=0: calls.append((oid, budget)))
    r = N.app.test_client().get("/org-regs/C0368/여비지급_세칙/index.html")
    assert calls == [("C0368", 1.0)] and r.status_code == 503


def test_forget_org_clears_kv_only_with_token(kv, monkeypatch):
    """전 기관 점검 뒤 비우기 — 그 기관 KV 키만 지우고, 토큰 없으면 막는다."""
    N, O, store, _ = kv
    store.update({"ng:C0001:list": "x", "ng:C0001:pack": "x", "ng:C0002:list": "y"})
    monkeypatch.setenv("NAEGYU_TEST_TOKEN", "t0k")
    c = N.app.test_client()
    assert c.post("/api/org/forget?org=C0001", headers={"X-Test-Token": "bad"}).status_code == 403
    r = c.post("/api/org/forget?org=C0001&dry=1", headers={"X-Test-Token": "t0k"}).get_json()
    assert r["kv_keys"] == 2 and "ng:C0001:list" in store
    r = c.post("/api/org/forget?org=C0001", headers={"X-Test-Token": "t0k"}).get_json()
    assert r["deleted"] and not any(k.startswith("ng:C0001:") for k in store) and "ng:C0002:list" in store


def test_org_file_percent_encoded_path(kv, monkeypatch, tmp_path):
    """Vercel 이 한글 경로를 퍼센트 인코딩한 채 넘겨도 원문 파일을 찾는다."""
    N, O, _, _ = kv
    monkeypatch.setattr(O, "ORG_ROOT", str(tmp_path))
    d = tmp_path / "C0368" / "regulations" / "여비지급_세칙"
    d.mkdir(parents=True)
    (d / "index.html").write_text("<p>ok", encoding="utf-8")
    monkeypatch.setattr(O, "ready", lambda oid: True)
    monkeypatch.setattr(O, "status", lambda oid: {"done": True})
    r = N.app.test_client().get("/org-regs/C0368/%25EC%2597%25AC%25EB%25B9%2584%25EC%25A7%2580%25EA%25B8%2589_%25EC%2584%25B8%25EC%25B9%2599/index.html")
    assert r.status_code == 200 and b"ok" in r.get_data()
