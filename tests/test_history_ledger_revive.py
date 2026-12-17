"""GitHub 조문 연혁·기관 실적 대장 되살리기 — 없는 reg_upload 대신 내규똑똑 서버의 GitHub 도우미를 쓴다."""
import base64
import sys
import types

import reg_agent as ra
import reg_chunks


class _E(RuntimeError):
    def __init__(self, status):
        super().__init__(str(status))
        self.status = status


def _fake_server(monkeypatch, gh, files=None, bundled=True):
    files = files or {}
    m = types.ModuleType("naegyu_server")
    m.GITHUB_BRANCH = "main"
    m._gh_enabled = lambda: True
    m._gh = gh
    m._gh_file = lambda path, ref: files.get((path, ref))
    m._is_bundled = lambda: bundled
    monkeypatch.setitem(sys.modules, "naegyu_server", m)
    return m


def test_gh_mod_none_without_server_or_config(monkeypatch):
    monkeypatch.delitem(sys.modules, "naegyu_server", raising=False)
    assert ra._gh_mod() is None and ra._ledger_gh() is None
    m = _fake_server(monkeypatch, lambda *a, **k: [])
    assert ra._gh_mod() is m
    m._gh_enabled = lambda: False
    assert ra._gh_mod() is None


def test_hist_github_text_then_html(monkeypatch):
    calls = []

    def gh(method, path, **kw):
        calls.append(kw["params"]["path"])
        if kw["params"]["path"].endswith("index.html"):
            return [{"sha": "s1", "commit": {"message": "옛 개정\n본문", "committer": {"date": "2025-03-04T00:00:00Z"}}}]
        return []
    files = {("regulations/x/index.html", "s1"): "<p>제1조(목적) 옛</p><p>본문</p>".encode()}
    monkeypatch.setattr(ra, "_HEALTH_STORE", None)
    _fake_server(monkeypatch, gh, files)
    out = ra._hist_github("x")
    assert calls == ["regulations/x/text.txt", "regulations/x/index.html"]
    assert out and out[0]["date"] == "2025-03-04" and out[0]["label"] == "옛 개정" and out[0]["src"] == "github"
    assert "<p>" not in out[0]["text"] and "제1조(목적) 옛" in out[0]["text"]


def test_hist_github_text_first(monkeypatch):
    def gh(method, path, **kw):
        assert kw["params"]["path"].endswith("text.txt")
        return [{"sha": "a", "commit": {"message": "m", "committer": {"date": "2024-01-02"}}}, {"sha": "b"}]
    files = {("regulations/x/text.txt", "a"): "제1조(목적) 가".encode()}
    monkeypatch.setattr(ra, "_HEALTH_STORE", None)
    _fake_server(monkeypatch, gh, files)
    out = ra._hist_github("x")
    assert [v["text"] for v in out] == ["제1조(목적) 가"]


def test_hist_github_skips_org_mode(monkeypatch):
    def gh(*a, **k):
        raise AssertionError("기관 모드에서 저장소 이력을 읽으면 안 된다")
    _fake_server(monkeypatch, gh, bundled=False)
    monkeypatch.setattr(reg_chunks, "REG_DIR", "/tmp/orgs/C0533/regulations")
    assert ra._org_scope() == "C0533"
    assert ra._hist_github("x") == []
    assert ra._ledger_prefix() == "ledger/C0533"


def test_ledger_org_mode_separate(client, monkeypatch, tmp_path):
    """기관 선택 모드: 기관마다 다른 대장 폴더 — 다른 기관 실적이 섞이지 않는다."""
    monkeypatch.setenv("LEDGER_ENABLED", "1")
    monkeypatch.setenv("LEDGER_DIR", str(tmp_path))
    monkeypatch.setattr(ra, "_ledger_gh", lambda: None)
    monkeypatch.setitem(sys.modules, "naegyu_server", types.ModuleType("naegyu_server"))
    sys.modules["naegyu_server"]._is_bundled = lambda: True
    ra._LEDGER_RATE.clear()
    ra._LEDGER_SUM.update(at=0, v=None)
    assert client.post("/api/regagent/ledger", json={"kind": "advise", "reg": "여비규정"}).get_json()["stored"]
    assert client.get("/api/regagent/ledger").get_json()["months"][0]["count"] == 1
    monkeypatch.setattr(ra, "_HEALTH_STORE", {"load": None, "save": None})
    monkeypatch.setattr(reg_chunks, "REG_DIR", str(tmp_path / "orgs" / "C0001" / "regulations"))
    s = client.get("/api/regagent/ledger").get_json()      # 범위가 바뀌면 캐시를 쓰지 않는다
    assert s["available"] and s["months"] == []
    assert client.post("/api/regagent/ledger", json={"kind": "advise", "reg": "여비규정"}).get_json()["stored"]
    assert (tmp_path / "C0001").is_dir() and len(list((tmp_path / "C0001").glob("*.jsonl"))) == 1


def test_ledger_github_org_path(client, monkeypatch, tmp_path):
    files, refs = {}, {"main": "abc"}

    def gh(method, path, **kw):
        if method == "GET" and path.startswith("/git/ref/heads/"):
            br = path.rsplit("/", 1)[1]
            if br not in refs:
                raise _E(404)
            return {"object": {"sha": refs[br]}}
        if method == "POST" and path == "/git/refs":
            refs[kw["json"]["ref"].rsplit("/", 1)[1]] = kw["json"]["sha"]
            return {}
        if method == "GET" and path == "/contents/ledger/C0002":
            return [{"name": n.rsplit("/", 1)[1], "type": "file"} for n in files if n.startswith("ledger/C0002/")]
        if method == "GET" and path.startswith("/contents/"):
            p = path[len("/contents/"):]
            if p not in files:
                raise _E(404)
            return {"content": base64.b64encode(files[p]).decode(), "sha": "x"}
        if method == "PUT":
            files[path[len("/contents/"):]] = base64.b64decode(kw["json"]["content"])
            return {}
        raise AssertionError((method, path))
    _fake_server(monkeypatch, gh, bundled=False)
    monkeypatch.setenv("LEDGER_ENABLED", "1")
    monkeypatch.delenv("LEDGER_BRANCH", raising=False)
    monkeypatch.setattr(reg_chunks, "REG_DIR", str(tmp_path / "C0002" / "regulations"))
    ra._LEDGER_RATE.clear()
    ra._LEDGER_SUM.update(at=0, v=None)
    d = client.post("/api/regagent/ledger", json={"kind": "advise", "reg": "여비규정"}).get_json()
    assert d["stored"] and d["where"] == "github"
    assert list(files) and all(k.startswith("ledger/C0002/") for k in files)
    s = client.get("/api/regagent/ledger").get_json()
    assert s["available"] and s["months"][0]["count"] == 1
