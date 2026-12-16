"""Regression coverage for storage safety. No live services."""
import hashlib
from unittest.mock import Mock
import naegyu_orgs as ng

def test_r2_failure_does_not_write_kv(monkeypatch):
    r2 = Mock()
    r2.put.side_effect = TimeoutError("offline")
    monkeypatch.setattr(ng, "_r2", lambda: r2)
    n = Mock()
    assert ng._kv_put_parts(n, "A123", "pack:abc", b"payload", 10) is None
    n._redis.assert_not_called()

def test_unacknowledged_kv_writes_are_not_reported_as_success(monkeypatch):
    monkeypatch.setattr(ng, "_r2", lambda: None)
    n = Mock(_STATS_URL="https://kv.test")
    n._redis.return_value = [None]
    assert not ng._kv_put(n, "A123", "pack", {"sha": "a"})
    assert ng._kv_put_parts(n, "A123", "pack:abc", b"payload", 10) is None

def test_failed_pointer_preserves_old_object(monkeypatch):
    r2 = Mock()
    monkeypatch.setattr(ng, "_r2", lambda: r2)
    monkeypatch.setattr(ng, "_kv_on", lambda n: True)
    monkeypatch.setattr(ng, "ready", lambda oid: True)
    monkeypatch.setattr(ng, "_pack_raw", lambda oid: (b"new", 1))
    monkeypatch.setattr(ng, "_kv_put_parts", lambda *a: {"r2": "ng/A123/new", "sha": hashlib.sha256(b"new").hexdigest()})
    monkeypatch.setattr(ng, "_kv_put", lambda *a: False)
    assert not ng.pack_save(Mock(), "A123", prev={"r2": "ng/A123/old"})
    r2.delete.assert_not_called()

def test_r2_gc_deletes_nothing_without_kv_orgs(monkeypatch):
    """KV 에 기관 키가 하나도 없으면(장애·초기화 의심) R2 는 세기만 한다."""
    r2 = Mock()
    r2.listing.return_value = [("ng/A123/old", 100, 1)]
    result = ng._r2_gc(Mock(), r2, [])
    assert result["deleted"] == 0
    assert result["candidates"] == 1
    r2.delete.assert_not_called()
