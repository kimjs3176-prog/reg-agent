"""예전 방식으로 바꿔 둔 내규를 새로 바꾸는 동안 목록에서 빠지지 않는다(운영 사고: 국민건강보험공단 82건 → 44건)."""
import pytest

from test_org_prepare_stability import OID, Fake, ng, o  # noqa: F401


@pytest.fixture
def old(o, ng, monkeypatch):  # noqa: F811
    """PDF 3건이 예전 변환본인 기관."""
    f = Fake(monkeypatch, o, n=5)
    conv, new = f.convert, {"on": False}

    def convert(N, oid, r, deadline):
        it = conv(N, oid, r, deadline)
        if int(r["idx"]) <= 3:
            it["entry"]["orig_ext"] = ".pdf"
            it["text"] += "\n1 | 58,477,000" if new["on"] else "\n(단위: 원)\n1 58,477,0002 59,876,000"
            if new["on"]:
                it["entry"]["pt"] = o.PT_V
        return it
    monkeypatch.setattr(o, "_convert", convert)
    st = o.prepare(ng, OID)
    assert st["done"] and st["ready"] == 5 and st["refs"] == 3
    new["on"] = True
    return f


def _text(o, ng, title):  # noqa: F811
    import os
    m = next(m for m in o._read_json(os.path.join(o.org_dir(OID), "manifest.json")) if m["title"] == title)
    with open(os.path.join(o.org_dir(OID), "regulations", m["slug"], "text.txt"), encoding="utf-8") as fh:
        return fh.read(), m


def test_old_conversions_stay_listed_until_replaced(o, ng, old):  # noqa: F811
    slug = _text(o, ng, "규정01")[1]["slug"]
    assert o.refresh(ng, OID, "규정01") == {"updated": 1, "refs": 2}
    t, m = _text(o, ng, "규정01")
    assert "1 | 58,477,000" in t and m["slug"] == slug and "ref" not in m
    st = o.status(OID)
    assert st["done"] and st["ready"] == 5 and st["refs"] == 2
    assert o.refresh(ng, OID)["refs"] == 0 and o.status(OID)["ready"] == 5


def test_failed_refresh_keeps_old_text(o, ng, old, monkeypatch):  # noqa: F811
    import alio
    o._REF_FAIL.clear()

    def boom(*a):
        raise alio.AlioError("NETWORK", "끊김")
    monkeypatch.setattr(o, "_convert", boom)
    for _ in range(o.TEMP_TRIES):
        st = o.refresh(ng, OID)
    assert st == {"updated": 0, "refs": 0} and o.status(OID)["ready"] == 5      # 그만 시도하고 있던 것을 쓴다
    assert "58,477,0002" in _text(o, ng, "규정01")[0]
    o._REF_FAIL.clear()


def test_warm_server_lists_old_conversions(o, ng, old, monkeypatch):  # noqa: F811
    """새 서버가 저장소(KV)에서 채울 때도 예전 변환본을 빼지 않고, 새로 바꿔 둔 것이 있으면 그것을 쓴다."""
    e = {"alio_idx": "1", "alio_mod": "m", "title": "보수규정", "orig_ext": ".zip"}
    item = {"entry": e, "text": "제1조", "html": "<p>제1조</p>"}
    assert not o._stale(OID, item) and o._store(OID, "x1", item)["ref"] == 1
    assert "ref" not in o._store(OID, "x1", {**item, "entry": {**e, "pt": o.PT_V, "ref": 1}})
