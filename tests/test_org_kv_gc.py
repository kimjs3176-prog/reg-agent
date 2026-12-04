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
    assert O.KV_TTL <= 14 * 86400 and O.PREV_TTL <= 7 * 86400 and O.LIST_KEEP == O.KV_TTL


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
