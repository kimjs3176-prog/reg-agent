"""새로 고침 때 기관 내규 불러오기 창이 다시 뜨지 않게 — 새 서버 인스턴스가 비어 있어도 KV 에서 먼저 채우고,
화면은 이 브라우저에서 끝까지 받은 적이 있는 기관이면 창 없이 뒤에서 채운다."""
import os
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
OID = "C9997"


@pytest.fixture(scope="module")
def ng(tmp_path_factory):
    os.environ.setdefault("NAEGYU_ORG_DIR", str(tmp_path_factory.mktemp("orgs")))
    import naegyu_server as N
    return N


def test_status_warms_from_kv_on_fresh_instance(ng, monkeypatch, tmp_path):
    import naegyu_orgs as O
    monkeypatch.setattr(O, "ORG_ROOT", str(tmp_path))
    called = []

    def fake_warm(oid, budget=20.0):
        called.append(oid)                                   # KV 에서 채웠다고 치고 목록·manifest 를 만든다
        d = O.org_dir(oid)
        os.makedirs(d, exist_ok=True)
        O._write_json(os.path.join(d, "list.json"), {"org": {"id": oid, "name": "시험공단"}, "regs": [], "at": 0})
        O._write_json(os.path.join(d, "manifest.json"), [])
        return True
    monkeypatch.setattr(O, "warm", fake_warm)
    st = ng.app.test_client().get(f"/api/org/status?org={OID}").get_json()
    assert called == [OID]                                   # 비어 있던 서버가 상태를 답하기 전에 KV 에서 채움
    assert st["mode"] == "org"


def test_status_survives_warm_failure(ng, monkeypatch, tmp_path):
    import naegyu_orgs as O
    monkeypatch.setattr(O, "ORG_ROOT", str(tmp_path))

    def boom(oid, budget=20.0):
        raise RuntimeError("kv down")
    monkeypatch.setattr(O, "warm", boom)
    r = ng.app.test_client().get(f"/api/org/status?org={OID}")
    assert r.status_code == 200 and r.get_json()["ready"] == 0


def test_page_does_not_reopen_loader_for_previously_loaded_org():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "_orgWasDone(" in page and "_orgMarkDone(" in page
    start = page[page.index("const start=()=>"):]
    start = start[:start.index("}).catch(")]
    # 서버가 비어도 전에 다 받은 기관이면 창(_orgPrepare)이 아니라 뒤에서(_orgPrepareQuiet) 채운다
    assert "_orgWasDone(o.id)" in start and start.index("_orgWasDone(o.id)") < start.index("_orgPrepare(o.id,o.name)")
    # 409(org_not_ready) 가로채기도 같은 규칙
    hook = page[page.index("d.org_not_ready && o.id"):][:400]
    assert "_orgWasDone(o.id)" in hook and "_orgPrepareQuiet(o.id)" in hook
    # 다 채운 뒤 새로 그리기는 1분에 한 번만(되풀이 방지)
    assert "_orgReloadOnce" in page and "sessionStorage" in page[page.index("function _orgReloadOnce"):][:400]
