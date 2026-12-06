"""Upstash 용량 — 기관 변환본을 두 벌(규정별 키 + 묶음) 두지 않고, 예전에 남은 중복은 정리한다."""
import fnmatch
import hashlib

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
                if "EX" in c:
                    ttl[c[1]] = int(c[c.index("EX") + 1])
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
            elif op == "EVAL":
                _, script, n, *tail = c
                keys, args = tail[:int(n)], tail[int(n):]
                if "sha1hex" in script:
                    current = store.get(keys[1])
                    ok = (store.get(keys[0]) == args[0] and ttl.get(keys[0], -1) > 900 and current
                          and hashlib.sha1(current.encode()).hexdigest() == args[1] and ttl.get(keys[1], -1) > 900)
                    if ok:
                        ttl[keys[1]] = 900
                    out.append(int(bool(ok)))
                else:
                    ok = store.get(keys[0]) == args[0]
                    if ok:
                        for k in keys:
                            if k in store:
                                ttl[k] = int(args[1])
                    out.append(int(ok))
            elif op == "SCAN":
                out.append(["0", [k for k in store if fnmatch.fnmatch(k, c[3])]])
            else:
                out.append(None)
        return out
    monkeypatch.setattr(N, "_STATS_URL", "https://kv.test")
    monkeypatch.setattr(N, "_redis", redis)
    return N, O, store, ttl


def test_gc_shortens_only_verified_duplicate_and_does_not_delete(kv, monkeypatch):
    N, O, store, ttl = kv
    oid = "C0001"
    item = {"entry": {"title": "규정"}, "html": "current", "text": "keep"}
    O._kv_put(N, oid, "1:20260101", item)
    O._kv_put(N, oid, "2:20260101", {**item, "html": "changed"})
    O._kv_put(N, "C0002", "1:20260101", item)
    pointer = {"v": O.PACK_V, "base": "pack:bbbbbbbbbbbb", "parts": 1, "sha": "b" * 64}
    O._kv_put(N, oid, O.PACK_KEY, pointer)
    store["ng:C0001:pack:aaaaaaaaaaaa:0"] = "old generation"
    store["st:pv:total"] = "5"
    monkeypatch.setattr(O, "_pack_load", lambda *args: {"1:20260101": item, "2:20260101": item})
    before = dict(store)
    r = O.kv_gc(N, usage=True)
    assert r["shortened"] == 1 and r["deleted"] == 0 and r["orgs"] == 2
    assert store == before
    assert ttl["ng:C0001:1:20260101"] == 900
    assert ttl["ng:C0001:2:20260101"] == O.KV_TTL
    assert ttl["ng:C0002:1:20260101"] == O.KV_TTL
    assert r["usage"]["item"]["keys"] == 3


def test_ttls_shorter_and_prev_text_short(kv):
    _, O, _, _ = kv
    assert O.KV_TTL <= 3 * 86400 and O.PREV_TTL <= 2 * 86400 and O.LIST_KEEP == O.KV_TTL   # KV 는 중계 — 오래 두는 곳은 브라우저


@pytest.mark.parametrize("changed", ["pointer", "item"])
def test_duplicate_compare_skips_concurrent_writes(kv, monkeypatch, changed):
    N, O, store, ttl = kv
    oid, suffix = "C0003", "7:20260101"
    item = {"entry": {"title": "규정"}, "html": "old", "text": "old"}
    pointer = {"v": O.PACK_V, "base": "pack:bbbbbbbbbbbb", "parts": 1, "sha": "b" * 64}
    O._kv_put(N, oid, suffix, item)
    assert not O._drop_items(N, oid, pointer, [suffix])  # 아직 게시되지 않은 묶음
    O._kv_put(N, oid, O.PACK_KEY, pointer)
    monkeypatch.setattr(O, "_pack_load", lambda *args: {suffix: item})
    base = N._redis

    def race(cmds):
        if cmds[0][0] == "EVAL":
            if changed == "item":
                store[f"ng:{oid}:{suffix}"] = O._kv_value({**item, "html": "new"})
            else:
                store[f"ng:{oid}:pack"] = O._kv_value({**pointer, "base": "pack:cccccccccccc"})
        return base(cmds)

    monkeypatch.setattr(N, "_redis", race)
    assert O._drop_items(N, oid, pointer, [suffix]) == 0
    assert ttl[f"ng:{oid}:{suffix}"] == O.KV_TTL


def test_full_kv_never_evicts_another_org(kv, monkeypatch):
    N, O, store, _ = kv
    store.update({"ng:C0001:list": "old", "ng:C0004:pack": "current", "st:pv:total": "5"})
    before = dict(store)
    calls = []

    def redis(cmds):
        calls.extend(cmds)
        raise RuntimeError("OOM command not allowed when used memory > maxmemory")

    monkeypatch.setattr(N, "_redis", redis)
    assert not O._kv_put(N, "C0004", "x", {"a": 1})
    assert len(calls) == 1 and calls[0][0] == "SET"
    assert store == before


def test_stale_touch_does_not_renew_new_derived_fallback(kv):
    N, O, store, ttl = kv
    oid = "C0003"
    pointer = {"base": "derived:old", "parts": 1}
    fallback = {"base": "derived:new", "parts": 1, "fallback": True}
    O._kv_put(N, oid, O.DERIVED_KEY, fallback, ttl=870)
    O._kv_touch(N, oid, {O.DERIVED_KEY: pointer})
    assert ttl[f"ng:{oid}:derived"] == 870
    O._kv_touch(N, oid, {O.DERIVED_KEY: fallback})
    assert ttl[f"ng:{oid}:derived"] == 870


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
