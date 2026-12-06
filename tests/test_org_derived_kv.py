"""기관 검색 색인: 준비가 끝나면 만들어 KV 에 조각으로 두고, 새 인스턴스는 받아 써서 첫 검색이 빠르다."""
import os
import shutil
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
OID = "C9996"


@pytest.fixture
def env(tmp_path, monkeypatch):
    os.environ.setdefault("NAEGYU_ORG_DIR", str(tmp_path / "orgs0"))
    import naegyu_server as N
    import naegyu_orgs as O
    monkeypatch.setattr(O, "ORG_ROOT", str(tmp_path / "orgs"))
    d = O.org_dir(OID)
    os.makedirs(os.path.join(d, "regulations"), exist_ok=True)
    import json
    man = json.load(open(ROOT / "regulations_manifest.json", encoding="utf-8"))[:3]
    for m in man:                                            # 저장소 내규 셋으로 기관 폴더를 흉내
        shutil.copytree(ROOT / "regulations" / m["slug"], os.path.join(d, "regulations", m["slug"]))
    O._write_json(os.path.join(d, "manifest.json"), man)
    O._write_json(os.path.join(d, "list.json"), {"org": {"id": OID, "name": "시험공단"}, "regs": [], "at": 0})
    store = {}

    def redis(cmds):
        out = []
        for c in cmds:
            if c[0] == "SET":
                store[c[1]] = c[2]; out.append("OK")
            elif c[0] == "GET":
                out.append(store.get(c[1]))
        return out
    monkeypatch.setattr(N, "_STATS_URL", "https://kv.example")
    monkeypatch.setattr(N, "_redis", redis)
    monkeypatch.setattr(O, "KV_MAX", 200 * 1024)            # 조각으로 나뉘는 길을 시험
    return N, O, d, store


def test_precompute_writes_file_and_kv_parts(env, monkeypatch):
    N, O, d, store = env
    assert O.derived_precompute(OID)
    path = N.derived_path(os.path.join(d, "regulations"))
    assert os.path.isfile(path)
    import base64
    monkeypatch.setattr(O, "KV_MAX", len(base64.b64encode(open(path, "rb").read())) // 3 + 1)   # 세 조각으로
    store.clear()
    assert O.derived_precompute(OID)
    parts = [k for k in store if k.startswith(f"ng:{OID}:derived:")]
    assert len(parts) == 3 and f"ng:{OID}:derived" in store      # 조각들과 목차


def test_fresh_instance_restores_from_kv(env):
    N, O, d, store = env
    assert O.derived_precompute(OID)
    path = N.derived_path(os.path.join(d, "regulations"))
    raw = open(path, "rb").read()
    os.remove(path)                                          # 새 인스턴스: 파일 없음
    assert O.derived_restore(OID) and open(path, "rb").read() == raw


def test_restore_rejects_corrupt_parts(env):
    N, O, d, store = env
    assert O.derived_precompute(OID)
    path = N.derived_path(os.path.join(d, "regulations"))
    os.remove(path)
    meta = O._kv_get(N, OID, [O.DERIVED_KEY])[O.DERIVED_KEY]
    key = f"ng:{OID}:{meta['base']}:0"
    store[key] = store[key][:-8] + "AAAAAAAA"
    assert not O.derived_restore(OID) and not os.path.exists(path)
