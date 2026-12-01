"""저장 색인(regulations.derived.json.gz) — 새 서버의 첫 검색이 HTML 을 다시 파싱하지 않고 저장본을 쓰는지,
저장본이 새로 만든 것과 같은 검색 결과를 주는지, 낡은 저장본은 쓰지 않는지, 쓰기 실패는 무시하는지."""
import gzip
import json
import os
import shutil
from collections import OrderedDict

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SLUGS = ["여비규정", "감사규정_시행세칙", "복무규정", "계약사무규칙", "여비업무_처리지침"]
H = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
QUERIES = ["출장 여비 지급", "일상감사 대상", "연차휴가 일수"]


@pytest.fixture
def N():
    import naegyu_server
    return naegyu_server


@pytest.fixture
def regs(tmp_path):
    """저장소 내규 몇 개를 담은 임시 규정 폴더(기관 폴더 모양: <d>/regulations + <d>/manifest.json)."""
    with open(os.path.join(ROOT, "regulations_manifest.json"), encoding="utf-8") as f:
        man = [m for m in json.load(f) if m.get("slug") in SLUGS]
    assert len(man) == len(SLUGS)
    d = tmp_path / "C9999"
    for m in man:
        shutil.copytree(os.path.join(ROOT, "regulations", m["slug"]), d / "regulations" / m["slug"])
    (d / "manifest.json").write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")
    return str(d / "regulations")


def _cold(N, monkeypatch, reg_dir):
    """새 서버처럼 — 요청이 쓰는 규정 전역을 reg_dir 로, 캐시는 모두 비운다(naegyu_orgs 가 기관마다 하는 것과 같게)."""
    import naegyu_chunks
    import reg_attach
    mp = os.path.join(os.path.dirname(reg_dir), "manifest.json")
    with open(mp, encoding="utf-8") as f:
        man = json.load(f)
    for k, v in {"REG_DIR": reg_dir, "REG_MANIFEST_PATH": mp, "_REG_MANIFEST": man, "_ASK_CHUNKS": None,
                 "_ASK_DF": N._LruDict(5000), "_QUERY_CORPUS": {"tokens": None}, "_REG_BODY_CACHE": {},
                 "_REG_FORMS_CACHE": {"key": None, "items": []}, "_ANNEX_CACHE": {}, "_INT_COMPACT_CNT": {},
                 "_HIER_CACHE": {"sig": None, "data": None}, "_INTERNAL_LIST_CACHE": {"names": None, "ts": 0.0},
                 "_DERIVED_MEMO": OrderedDict()}.items():
        monkeypatch.setattr(N, k, v)
    monkeypatch.setattr(naegyu_chunks, "REG_DIR", reg_dir)
    monkeypatch.setattr(naegyu_chunks, "MANIFEST", mp)
    monkeypatch.setattr(reg_attach, "REG_DIR", reg_dir)
    monkeypatch.setattr(reg_attach, "_CACHE", {})


def _search(N, q):
    c = N.app.test_client()
    r = c.post("/regs/mcp", headers=H, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                             "params": {"name": "search_regulations", "arguments": {"query": q}}})
    assert r.status_code == 200
    return r.get_json()["result"]["content"][0]["text"]


def _spy(monkeypatch, N):
    """색인을 만들었는지(_derived_build)·별표 HTML 을 파싱했는지(reg_attach._Parser) 센다."""
    import reg_attach
    n = {"build": 0, "parse": 0}
    build, parser = N._derived_build, reg_attach._Parser

    def b(*a, **k):
        n["build"] += 1
        return build(*a, **k)

    class P(parser):
        def __init__(self, *a, **k):
            n["parse"] += 1
            super().__init__(*a, **k)
    monkeypatch.setattr(N, "_derived_build", b)
    monkeypatch.setattr(reg_attach, "_Parser", P)
    return n


def test_loaded_index_gives_identical_results(N, regs, monkeypatch):
    # 저장본 없이(예전 방식) 만든 결과
    with monkeypatch.context() as m:
        m.setattr(N, "_derived_current", lambda build=False: None)
        _cold(N, m, regs)
        legacy = [_search(N, q) for q in QUERIES]
        legacy_tokens = list(N._query_tokens())
    assert not os.path.exists(N.derived_path(regs))
    # 훅으로 저장본을 만든 뒤 새 서버에서 — 저장본을 쓰고(다시 만들거나 파싱하지 않음) 결과가 같다
    path = N.build_and_save_derived(regs)
    assert path == N.derived_path(regs) and os.path.isfile(path)
    assert os.path.dirname(path) == os.path.dirname(regs)          # 규정 폴더 옆(기관 폴더 안)
    _cold(N, monkeypatch, regs)
    n = _spy(monkeypatch, N)
    loaded = [_search(N, q) for q in QUERIES]
    assert loaded == legacy
    assert N._query_tokens() == legacy_tokens
    assert n == {"build": 0, "parse": 0}
    d = N._DERIVED_MEMO[os.path.abspath(regs)][1]
    assert d is not None and N._ASK_CHUNKS is d["chunks"]
    # 저장본 내용이 지금 만든 것과 같다(별표·별지·조문 색인·낱말)
    import naegyu_chunks
    import reg_attach
    with open(path, "rb") as f:
        raw = json.loads(gzip.decompress(f.read()))
    assert raw["v"] == N.DERIVED_V
    monkeypatch.setattr(reg_attach, "_CACHE", {})
    fresh = N._derived_build(regs, N._load_reg_manifest(), reg_attach, naegyu_chunks)
    assert raw["attach"] == fresh["attach"] and raw["tokens"] == fresh["tokens"]
    assert [tuple(c) for c in raw["chunks"]] == fresh["chunks"]
    assert any(v["별표"] for v in raw["attach"].values())


def test_runtime_miss_builds_and_writes_then_next_instance_loads(N, regs, monkeypatch):
    _cold(N, monkeypatch, regs)
    first = _search(N, QUERIES[0])
    assert os.path.isfile(N.derived_path(regs))                 # 첫 검색이 만들어 저장
    _cold(N, monkeypatch, regs)
    n = _spy(monkeypatch, N)
    assert _search(N, QUERIES[0]) == first
    assert n == {"build": 0, "parse": 0}


def test_stale_fingerprint_triggers_rebuild(N, regs, monkeypatch):
    path = N.build_and_save_derived(regs)
    with open(path, "rb") as f:
        old_fp = json.loads(gzip.decompress(f.read()))["fp"]
    p = os.path.join(regs, "여비규정", "index.html")
    with open(p, "a", encoding="utf-8") as f:
        f.write("<p>제99조(시험조문) 저장색인갱신확인 낱말을 둔다.</p>")
    _cold(N, monkeypatch, regs)
    n = _spy(monkeypatch, N)
    N._ask_chunks()
    assert n["build"] == 1 and n["parse"] >= 1                   # 낡은 저장본은 쓰지 않고 다시 만든다
    assert "저장색인갱신확인" in N._query_tokens()                  # 새 내용이 든 색인
    with open(path, "rb") as f:
        assert json.loads(gzip.decompress(f.read()))["fp"] != old_fp
    # 목록(manifest)만 바뀌어도 낡은 것
    fp1 = N._derived_fingerprint(regs, N._load_reg_manifest(), "", [])[0]
    man2 = [dict(m) for m in N._load_reg_manifest()]
    man2[0]["revision"] = "2099년도 1월 개정"
    assert N._derived_fingerprint(regs, man2, "", [])[0] != fp1
    # 판이 다르거나 깨진 파일은 쓰지 않는다
    fp = N._derived_fingerprint(regs, N._load_reg_manifest(), "", N._load_reg_manifest())[0]
    assert N._derived_read(path, fp) is not None
    monkeypatch.setattr(N, "DERIVED_V", N.DERIVED_V + 1)
    assert N._derived_read(path, fp) is None
    monkeypatch.setattr(N, "DERIVED_V", N.DERIVED_V - 1)
    with open(path, "wb") as f:
        f.write(b"not gzip")
    assert N._derived_read(path, fp) is None


def test_read_only_write_failure_is_ignored(N, regs, monkeypatch):
    real = os.replace

    def deny(a, b):
        if str(b).endswith(".derived.json.gz"):
            raise PermissionError(30, "Read-only file system")
        return real(a, b)
    monkeypatch.setattr(os, "replace", deny)
    assert N.build_and_save_derived(regs) is None                # 못 쓰면 None — 예외 없음
    _cold(N, monkeypatch, regs)
    assert _search(N, QUERIES[0])                                # 검색은 그대로(메모리 색인)
    assert N._ASK_CHUNKS
    assert not os.path.exists(N.derived_path(regs))
    assert not [f for f in os.listdir(os.path.dirname(regs)) if f.endswith(".tmp")]   # 임시 파일도 남기지 않음


def test_annex_tool_uses_saved_index_without_parsing(N, regs, monkeypatch):
    N.build_and_save_derived(regs)
    _cold(N, monkeypatch, regs)
    n = _spy(monkeypatch, N)
    items = N._att_items({"slug": "여비규정", "title": "여비규정"}, "별표")
    assert items and n == {"build": 0, "parse": 0}
    # 저장 뒤 원본 파일이 바뀌면(크기·시각이 다르면) 저장본을 넣지 않고 다시 파싱한다
    import reg_attach
    monkeypatch.setattr(reg_attach, "_CACHE", {})
    p = os.path.join(regs, "여비규정", "index.html")
    with open(p, "a", encoding="utf-8") as f:
        f.write("<p>끝</p>")
    os.utime(p, (1, 1))
    N._att_items({"slug": "여비규정", "title": "여비규정"}, "별표")
    assert n["parse"] == 1


def test_bundled_index_is_shipped_and_fresh(N):
    """배포본에 실리는 저장소 내규 저장 색인 — vercel.json includeFiles 에 있고, 있으면 지금 규정과 맞아야 한다
    (규정·naegyu_chunks.py·reg_attach.py 를 바꾸면 python scripts/build_derived.py 로 다시 만든다)."""
    with open(os.path.join(ROOT, "vercel.json"), encoding="utf-8") as f:
        inc = json.load(f)["functions"]["api/index.py"]["includeFiles"]
    rel = os.path.relpath(N.derived_path(os.path.join(ROOT, "regulations")), ROOT)
    assert rel in inc.strip("{}").split(",")
    path = os.path.join(ROOT, rel)
    if not os.path.isfile(path):
        pytest.skip("저장 색인 파일 없음")
    mp = os.path.join(ROOT, "regulations_manifest.json")
    with open(mp, encoding="utf-8") as f:
        man = json.load(f)
    fp = N._derived_fingerprint(os.path.join(ROOT, "regulations"), man, mp, man)[0]
    assert N._derived_read(path, fp) is not None, "python scripts/build_derived.py 로 저장 색인을 다시 만드세요"
