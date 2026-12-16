"""큰 묶음(pack)·검색 색인은 R2 객체 하나로 — KV 에는 목차만(KV 용량이 가득 찼던 일, 2026-12-05)."""
import fnmatch
import time

import pytest


@pytest.fixture
def env(tmp_path, monkeypatch):
    import naegyu_server as N
    import naegyu_orgs as O
    import r2_store
    monkeypatch.setattr(O, "ORG_ROOT", str(tmp_path / "orgs"))
    store, objs = {}, {}

    def redis(cmds):
        out = []
        for c in cmds:
            if c[0] == "SET":
                store[c[1]] = c[2]
                out.append("OK")
            elif c[0] == "GET":
                out.append(store.get(c[1]))
            elif c[0] == "DEL":
                out.append(1 if store.pop(c[1], None) is not None else 0)
            elif c[0] == "SCAN":
                out.append(["0", [k for k in store if fnmatch.fnmatch(k, c[3])]])
            else:
                out.append(None)
        return out
    monkeypatch.setattr(N, "_STATS_URL", "https://kv.test")
    monkeypatch.setattr(N, "_redis", redis)
    for k, v in {"R2_ACCOUNT_ID": "0" * 32, "R2_ACCESS_KEY_ID": "a", "R2_SECRET_ACCESS_KEY": "b", "R2_BUCKET": "naegyu"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(r2_store, "put", lambda k, raw: objs.__setitem__(k, (raw, time.time())) or True)
    monkeypatch.setattr(r2_store, "get", lambda k: objs[k][0] if k in objs else None)
    monkeypatch.setattr(r2_store, "delete", lambda k: objs.pop(k, None))
    monkeypatch.setattr(r2_store, "listing", lambda p: [(k, len(v[0]), v[1]) for k, v in objs.items() if k.startswith(p)])
    return N, O, store, objs


def test_big_value_goes_to_r2_and_kv_keeps_only_index(env):
    N, O, store, objs = env
    raw = b"x" * (3 * O.KV_MAX)                              # KV 로는 조각 4개
    meta = O._kv_put_parts(N, "C0185", "pack:abcdefabcdef", raw, O.PACK_MAX_PARTS)
    assert meta["r2"].startswith("ng/C0185/") and meta["parts"] == 0
    assert not any(k.startswith("ng:C0185:pack") for k in store)          # KV 에 조각을 두지 않는다
    assert O._kv_get_parts(N, "C0185", "pack:abcdefabcdef", meta, O.PACK_MAX_PARTS) == raw
    objs[meta["r2"]] = (b"tampered", time.time())
    assert O._kv_get_parts(N, "C0185", "pack:abcdefabcdef", meta, O.PACK_MAX_PARTS) is None   # 지문이 다르면 쓰지 않는다
    assert O._kv_get_parts(N, "C0186", "pack:abcdefabcdef", meta, O.PACK_MAX_PARTS) is None   # 남의 기관 객체는 읽지 않는다


def test_r2_failure_falls_back_to_kv_parts(env, monkeypatch):
    N, O, store, objs = env
    import r2_store

    def boom(k, raw):
        raise RuntimeError("R2 쓰기 실패(HTTP 403)")
    monkeypatch.setattr(r2_store, "put", boom)
    raw = b"y" * 100
    meta = O._kv_put_parts(N, "C0185", "derived", raw, O.DERIVED_MAX_PARTS)
    assert "r2" not in meta and meta["parts"] == 1
    assert O._kv_get_parts(N, "C0185", "derived", meta, O.DERIVED_MAX_PARTS) == raw


def test_without_r2_settings_uses_kv(env, monkeypatch):
    N, O, store, objs = env
    monkeypatch.delenv("R2_BUCKET")
    meta = O._kv_put_parts(N, "C0185", "derived", b"z" * 10, O.DERIVED_MAX_PARTS)
    assert "r2" not in meta and not objs


def _gc_setup(O, N, objs):
    live = O._kv_put_parts(N, "C0185", "pack:aaaaaaaaaaaa", b"live", O.PACK_MAX_PARTS)
    O._kv_put(N, "C0185", O.PACK_KEY, {**live, "v": O.PACK_V, "base": "pack:aaaaaaaaaaaa"})
    objs[live["r2"]] = (b"live", time.time() - 30 * 86400)                            # 오래됐어도 목차가 가리키면 남김
    objs["ng/C0185/pack-bbbbbbbbbbbb-old.gz"] = (b"old", time.time() - 2 * 86400)     # 예전 판
    objs["ng/C0999/pack-cccccccccccc-gone.gz"] = (b"gone", time.time() - 5 * 86400)   # KV 에서 사라진 기관
    objs["ng/C0185/pack-dddddddddddd-hour.gz"] = (b"3h", time.time() - 3 * 3600)      # 하루 안 됨 → 후보지만 남김
    objs["ng/C0185/derived-new.gz"] = (b"new", time.time())                          # 막 올림(목차 쓰기 전)
    return live


def test_r2_gc_deletes_only_old_unreferenced_objects(env, monkeypatch):
    N, O, store, objs = env
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    live = _gc_setup(O, N, objs)
    r = O.kv_gc(N)
    assert r["r2"]["candidates"] == 3 and r["r2"]["deleted"] == 2
    assert set(objs) == {live["r2"], "ng/C0185/pack-dddddddddddd-hour.gz", "ng/C0185/derived-new.gz"}


@pytest.mark.parametrize("env_name,val", [("NAEGYU_R2_GC", "0"), ("VERCEL_ENV", "preview")])
def test_r2_gc_only_counts_when_disabled_or_preview(env, monkeypatch, env_name, val):
    N, O, store, objs = env
    monkeypatch.setenv(env_name, val)
    _gc_setup(O, N, objs)
    r = O.kv_gc(N)
    assert r["r2"]["deleted"] == 0 and r["r2"]["candidates"] == 3 and r["r2"]["skipped"]
    assert len(objs) == 5


def test_r2_gc_keeps_everything_when_index_read_fails(env, monkeypatch):
    N, O, store, objs = env
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    _gc_setup(O, N, objs)
    real = N._redis

    def flaky(cmds):
        if any(c[0] == "GET" for c in cmds):
            raise RuntimeError("timeout")
        return real(cmds)
    monkeypatch.setattr(N, "_redis", flaky)
    r = O.kv_gc(N)
    assert r["r2"]["deleted"] == 0 and "목차" in r["r2"]["skipped"]
    assert len(objs) == 5


def test_r2_gc_keeps_everything_when_kv_is_empty(env, monkeypatch):
    N, O, store, objs = env
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    objs["ng/C0185/pack-old.gz"] = (b"old", time.time() - 9 * 86400)
    r = O._r2_gc(N, __import__("r2_store"), [])
    assert r["deleted"] == 0 and r["skipped"] and objs


def test_r2_gc_rechecks_index_before_deleting(env, monkeypatch):
    """목록을 만든 뒤 지우기 전에 그 객체를 다시 가리키게 됐으면 남긴다."""
    N, O, store, objs = env
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    _gc_setup(O, N, objs)
    real = O._r2_refs_strict
    calls = []

    def refs(n, oids):
        calls.append(list(oids))
        got = real(n, oids)
        if len(calls) > 1 and "C0185" in got:
            got["C0185"].add("ng/C0185/pack-bbbbbbbbbbbb-old.gz")
        return got
    monkeypatch.setattr(O, "_r2_refs_strict", refs)
    O.kv_gc(N)
    assert "ng/C0185/pack-bbbbbbbbbbbb-old.gz" in objs and "ng/C0999/pack-cccccccccccc-gone.gz" not in objs
