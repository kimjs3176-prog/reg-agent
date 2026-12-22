"""기관 목록은 한 벌 저장해 두고 쓴다 — 새로 뜬 서버가 알리오를 기다리지 않고, 알리오가 멈춰도 이름으로 기관을 찾는다."""
import time

import pytest

import alio

A = [{"id": "C0001", "name": "가상공사", "type": "", "dept": "", "apbaType": ""}]
B = A + [{"id": "C0002", "name": "나라공단", "type": "", "dept": "", "apbaType": ""}]


@pytest.fixture
def box(monkeypatch):
    b = {"st": None, "calls": 0, "resp": B, "saved": None}

    def fetch(deadline=None):
        b["calls"] += 1
        b["deadline"] = deadline
        if isinstance(b["resp"], Exception):
            raise b["resp"]
        return b["resp"]
    monkeypatch.setitem(alio._cache, "orgs", None)
    monkeypatch.setitem(alio._cache, "orgs_at", 0.0)
    monkeypatch.setattr(alio, "_org_store", {"load": lambda: b["st"], "save": lambda x: b.update(saved=x)})
    monkeypatch.setattr(alio, "_fetch_orgs", fetch)
    return b


def test_fresh_copy_is_used_without_calling_alio(box):
    box["st"] = {"at": time.time() - 3600, "orgs": A}
    assert alio.list_orgs() == A and box["calls"] == 0


def test_old_copy_is_refreshed_and_saved(box):
    box["st"] = {"at": time.time() - 3 * 86400, "orgs": A}
    assert alio.list_orgs() == B and box["saved"]["orgs"] == B


def test_old_copy_covers_an_alio_outage_quickly(box):
    box["st"] = {"at": time.time() - 30 * 86400, "orgs": A}
    box["resp"] = alio.AlioError("NETWORK", "x")
    assert alio.list_orgs() == A and alio.list_orgs() == A
    assert box["calls"] == 1 and box["deadline"] <= time.time() + alio.ORGS_STALE_WAIT     # 오래 기다리지도, 곧바로 다시 묻지도 않는다
    assert box["saved"] is None                                                            # 묵은 것을 새것처럼 저장하지 않는다


def test_no_copy_keeps_the_error(box):
    box["resp"] = alio.AlioError("NETWORK", "x")
    with pytest.raises(alio.AlioError):
        alio.list_orgs()


@pytest.mark.parametrize("bad", [{"at": 9e12, "orgs": []}, {"at": 9e12, "orgs": ["x"]}, {"at": 9e12}, "x"])
def test_broken_copy_is_ignored(box, bad):
    box["st"] = bad
    assert alio.list_orgs() == B


def test_store_survives_in_kv_and_is_not_an_org(monkeypatch, tmp_path):
    import naegyu_orgs as O

    class N:
        _STATS_URL = "x"
        db = {}

        @classmethod
        def _redis(cls, cmds):
            out = []
            for c in cmds:
                if c[0] == "SET":
                    cls.db[c[1]] = c[2]
                    out.append("OK")
                else:
                    out.append(cls.db.get(c[1]))
            return out
    monkeypatch.setattr(O, "ORG_ROOT", str(tmp_path / "a"))
    monkeypatch.setitem(O._mods, "server", N)
    O._orgs_save({"at": 100.0, "orgs": A})
    assert list(N.db) == ["ng:_orgs:list"] and not O.valid_id("_orgs")
    monkeypatch.setattr(O, "ORG_ROOT", str(tmp_path / "b"))                                # 다른 서버
    assert O._orgs_load()["orgs"] == A
