"""기관 내규 준비(ALIO → 내규똑똑) 안정성 — 일시 오류 재시도, 시간 예산, 새 인스턴스 이어 받기, 동시 준비, busy.

ALIO 는 흉내 낸다: 파일 받기·변환(naegyu_orgs._convert)을 바꿔 끼워 규정마다 성공·일시 오류·영구 오류·느림을 정한다.
"""
import os
import pathlib
import shutil
import threading
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
OID = "C9998"


@pytest.fixture(scope="module")
def ng(tmp_path_factory):
    os.environ.setdefault("NAEGYU_ORG_DIR", str(tmp_path_factory.mktemp("orgs")))
    import naegyu_server as N
    return N


@pytest.fixture
def o(ng, tmp_path, monkeypatch):
    import naegyu_orgs
    monkeypatch.setattr(naegyu_orgs, "ORG_ROOT", str(tmp_path))
    monkeypatch.setattr(ng, "_STATS_URL", "")                 # KV 없음(필요한 테스트만 켠다)
    monkeypatch.setattr(ng, "_stats_limited", lambda *a, **k: False)
    naegyu_orgs._ctx.pop(OID, None)
    naegyu_orgs._agent["ctx"].pop(OID, None)
    return naegyu_orgs


class Fake:
    """규정 n 개. plan[idx] = 그 규정을 받을 때마다 차례로 쓸 동작 목록("ok"·"net"·"parse"·("slow", 초))."""

    def __init__(self, monkeypatch, o, n=6, plan=None):
        import alio
        self.calls: dict = {}
        self.plan = plan or {}
        self.lock = threading.Lock()
        org = {"id": OID, "name": "안정공단", "type": "", "dept": "", "apbaType": "A"}
        self.rows = [{"org": "안정공단", "orgId": OID, "title": f"규정{i:02d}", "category": "", "categoryName": "",
                      "enf": "20260101", "mod": "20260101", "idx": str(i), "table": "COMM_RULE", "idxName": "RULE_NO",
                      "superseded": False} for i in range(1, n + 1)]
        monkeypatch.setattr(alio, "list_orgs", lambda deadline=None: [org])
        monkeypatch.setattr(alio, "_search_org", lambda *a, **k: [dict(r) for r in self.rows])
        monkeypatch.setattr(o, "_convert", self.convert)

    def convert(self, N, oid, r, deadline):
        import alio
        with self.lock:
            k = self.calls[r["idx"]] = self.calls.get(r["idx"], 0) + 1
        steps = self.plan.get(r["idx"], ["ok"])
        act = steps[min(k, len(steps)) - 1]
        if isinstance(act, tuple) and act[0] == "cpu":          # ("cpu", 초) — 받은 뒤 변환이 오래 걸림(마감과 상관없이 끝까지)
            time.sleep(act[1])
        elif isinstance(act, tuple):                            # ("slow", 초) — 마감을 넘기면 ALIO 처럼 시간 초과
            end = time.time() + act[1]
            while time.time() < end:
                if time.time() > deadline:
                    raise alio.AlioError("NETWORK", "규정 파일을 받는 데 시간이 너무 오래 걸립니다.")
                time.sleep(0.02)
        elif act == "net":
            raise alio.AlioError("NETWORK", "알리오 응답 오류(HTTP 503)")
        elif act == "busy":
            raise alio.AlioError("BUSY", "다른 큰 규정 파일을 받는 중이라 이 파일은 잠시 뒤 이어서 받습니다.")
        elif act == "big":
            raise alio.AlioError("BIG", "규정 파일이 너무 큽니다(180MB).")
        elif act == "parse":
            raise alio.AlioError("PARSE", "규정 파일이 손상되었거나 읽을 수 없는 형식입니다.")
        t = r["title"]
        return {"entry": {"title": t, "category": "", "revision": "", "effective_date": r["enf"], "searchable": True,
                          "source": "ALIO", "alio_idx": r["idx"], "alio_mod": r["mod"], "alio_title": t,
                          "uploader": "ALIO", "uploaded_at": "", "orig_ext": ".txt"},
                "html": f"<p>{t}</p>", "text": f"{t}\n제1조(목적) 이 규정은 시험이다.", "orig": b""}


def _until_done(o, ng, n=10, **kw):
    st = None
    for _ in range(n):
        st = o.prepare(ng, OID, **kw)
        if st["done"]:
            break
    return st


def test_transient_error_retried_in_same_call(ng, o, monkeypatch):
    f = Fake(monkeypatch, o, plan={"2": ["net", "ok"], "4": ["net", "ok"]})
    st = o.prepare(ng, OID)
    assert st["done"] and st["complete"] and st["ready"] == 6 and st["failed"] == []
    assert f.calls["2"] == 2 and f.calls["4"] == 2


def test_transient_errors_retried_across_calls_then_reported(ng, o, monkeypatch):
    """계속 일시 오류인 파일은 다음 준비 때 다시 — TEMP_TRIES 번 뒤에는 '받지 못한 파일'(done, complete=False)."""
    f = Fake(monkeypatch, o, plan={"3": ["net"]})
    st = o.prepare(ng, OID)
    assert not st["done"] and st["ready"] == 5 and st["retrying"] == 1 and st["failed"] == []
    st = _until_done(o, ng)
    assert st["done"] and not st["complete"] and st["ready"] == 5
    assert [(x["title"], x["kind"]) for x in st["failed"]] == [("규정03", "temp")]
    assert f.calls["3"] == o.TEMP_TRIES
    n = f.calls["3"]
    assert o.prepare(ng, OID)["done"] and f.calls["3"] == n      # 더는 저절로 받지 않는다
    # 화면의 '다시 받기'(retry) — ALIO 가 돌아오면 채워진다
    f.plan["3"] = ["ok"]
    st = o.prepare(ng, OID, retry_failed=True)
    assert st["done"] and st["complete"] and st["ready"] == 6


def test_stale_copy_used_when_refetch_fails(ng, o, monkeypatch):
    """표가 풀린 옛 변환본은 다시 받되, 받지 못하면 그것이라도 쓴다(내규가 사라지지 않는다)."""
    f = Fake(monkeypatch, o, plan={"2": ["net"], "3": ["parse"], "4": ["ok"]})
    flat = "제1조(목적) 이 규정은 옛 변환본이다.\n[별표 1]\n" + "\n".join(["구분", "운임", "일비", "식비"] * 4)
    for i in ("2", "3", "4"):
        e = {"title": f"규정0{i}", "alio_idx": i, "alio_mod": "20260101", "orig_ext": ".hwp"}
        assert o._stale(OID, {"entry": e, "html": "<p>옛</p>", "text": flat})
    st = o.prepare(ng, OID)
    assert st["done"] and st["complete"] and st["ready"] == 6 and st["failed"] == []
    txt = {m["title"]: open(os.path.join(o.org_dir(OID), "regulations", m["slug"], "text.txt"), encoding="utf-8").read()
           for m in o._read_json(os.path.join(o.org_dir(OID), "manifest.json"))}
    assert "옛 변환본" in txt["규정02"] and "옛 변환본" in txt["규정03"] and "시험" in txt["규정04"]
    assert f.calls["2"] == 2


def test_permanent_error_not_retried(ng, o, monkeypatch):
    f = Fake(monkeypatch, o, plan={"5": ["parse", "ok"]})
    st = o.prepare(ng, OID)
    assert st["done"] and not st["complete"] and st["ready"] == 5
    assert st["failed"][0]["kind"] == "perm" and "읽을 수 없는" in st["failed"][0]["error"]
    o.prepare(ng, OID)
    assert f.calls["5"] == 1


def test_budget_stops_new_downloads_and_resumes(ng, o, monkeypatch):
    """시간 예산: 남은 시간이 적으면 새 파일을 시작하지 않고 진행률을 돌려준다 — 다음 준비가 이어서 끝낸다.
    예산에 잘린 파일은(시간을 넉넉히 못 받았으면) 실패 횟수를 세지 않는다."""
    monkeypatch.setattr(o, "CONCURRENCY", 2)
    monkeypatch.setattr(o, "START_MIN", 0.3)
    monkeypatch.setattr(o, "GRACE", 0.2)
    f = Fake(monkeypatch, o, n=8, plan={str(i): [("slow", 0.5)] for i in range(1, 9)})
    t = time.time()
    st = o.prepare(ng, OID, budget=1.2)
    took = time.time() - t
    assert took < 1.2 + 0.2 + 0.6, took                          # 예산 + 여유 안에 돌아온다
    assert 0 < st["ready"] < 8 and not st["done"]
    st = _until_done(o, ng, budget=1.2)
    assert st["done"] and st["complete"] and st["ready"] == 8 and max(f.calls.values()) <= 2


def test_file_that_never_fits_budget_gives_up(ng, o, monkeypatch):
    """늘 예산보다 오래 걸리는 파일 하나 때문에 끝없이 '준비 중'이 되지 않는다."""
    monkeypatch.setattr(o, "START_MIN", 0.2)
    monkeypatch.setattr(o, "GRACE", 0.1)
    f = Fake(monkeypatch, o, n=3, plan={"2": [("slow", 5)]})
    st = _until_done(o, ng, n=8, budget=0.8)
    assert st["done"] and st["ready"] == 2 and [x["title"] for x in st["failed"]] == ["규정02"]
    assert f.calls["2"] == o.TEMP_TRIES


def test_fresh_instance_resumes_from_kv(ng, o, monkeypatch):
    """새 서버 인스턴스(임시 저장소 비어 있음): KV 에 남은 변환본·실패 기록을 이어 쓰고 다시 받지 않는다."""
    store = {}

    def fake_redis(cmds):
        out = []
        for c in cmds:
            if c[0] == "SET":
                store[c[1]] = c[2]
                out.append("OK")
            else:
                out.append(store.get(c[1]))
        return out
    monkeypatch.setattr(ng, "_STATS_URL", "https://kv.test")
    monkeypatch.setattr(ng, "_redis", fake_redis)
    monkeypatch.setattr(o, "CONCURRENCY", 1)
    monkeypatch.setattr(o, "START_MIN", 0.3)
    monkeypatch.setattr(o, "GRACE", 0.1)
    f = Fake(monkeypatch, o, n=6, plan={"1": ["parse"], **{str(i): [("slow", 0.3)] for i in range(2, 7)}})
    st = o.prepare(ng, OID, budget=1.2)
    got = st["ready"]
    assert 0 < got < 5 and not st["done"]
    calls = dict(f.calls)
    shutil.rmtree(o.org_dir(OID))                              # 다른 인스턴스
    st = _until_done(o, ng, budget=5)
    assert st["done"] and st["ready"] == 5 and [x["title"] for x in st["failed"]] == ["규정01"]
    assert f.calls["1"] == 1                                     # 영구 실패는 KV 기록으로 건너뜀
    assert sum(f.calls.values()) - sum(calls.values()) == 5 - got   # 이미 받은 것은 KV 에서


def test_concurrent_prepare_same_org_is_busy(ng, o, monkeypatch):
    Fake(monkeypatch, o)
    lk = o._olock(OID)
    lk.acquire()
    try:
        st = o.prepare(ng, OID, lock_wait=0.05)
        assert st["busy"] and st["same_org"] and not st["done"]
        r = ng.app.test_client().post("/api/org/prepare", json={"org": OID})
        d = r.get_json()
        assert r.status_code == 200 and d["success"] and d["busy"] and d["retry_after"] > 0
    finally:
        lk.release()
    # 동시에 두 번 불러도 같은 파일을 두 번 받지 않는다
    f = Fake(monkeypatch, o, plan={str(i): [("slow", 0.1)] for i in range(1, 7)})
    out = []
    ts = [threading.Thread(target=lambda: out.append(o.prepare(ng, OID, lock_wait=10))) for _ in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert all(x["done"] and x["ready"] == 6 for x in out) and set(f.calls.values()) == {1}


def test_busy_semaphore_response(ng, o, monkeypatch):
    Fake(monkeypatch, o)
    monkeypatch.setattr(o, "_prep_sem", threading.BoundedSemaphore(1))
    o._prep_sem.acquire()
    try:
        d = ng.app.test_client().post("/api/org/prepare", json={"org": OID}).get_json()
        assert d["success"] and d["busy"] and d["retry_after"] >= 1 and not d["done"]
    finally:
        o._prep_sem.release()


def test_alio_down_is_transient_not_not_found(ng, o, monkeypatch):
    """기관 목록을 못 받은 것(연결 오류)은 '없는 기관'(404)이 아니라 잠시 뒤 이어서(503, transient)."""
    import alio
    Fake(monkeypatch, o)

    def down(deadline=None):
        raise alio.AlioError("NETWORK", "알리오에 연결하지 못했습니다")
    monkeypatch.setattr(alio, "list_orgs", down)
    r = ng.app.test_client().post("/api/org/prepare", json={"org": OID})
    d = r.get_json()
    assert r.status_code == 503 and d["transient"] and d["retry_after"] > 0 and "이어서" in d["error"]
    monkeypatch.setattr(alio, "list_orgs", lambda deadline=None: [])
    r = ng.app.test_client().post("/api/org/prepare", json={"org": OID})
    assert r.status_code == 404


def test_all_failed_marks_ready_not_loop(ng, o, monkeypatch):
    """모든 파일이 실패해도 '준비됨'(빈 목록)으로 — 데이터 요청이 409 를 되풀이하며 준비 창을 다시 열지 않게."""
    Fake(monkeypatch, o, n=2, plan={"1": ["parse"], "2": ["parse"]})
    st = o.prepare(ng, OID)
    assert st["done"] and st["ready"] == 0 and len(st["failed"]) == 2 and o.ready(OID)


def test_store_error_not_marked_done(ng, o, monkeypatch):
    """저장 중 오류(디스크 등)가 난 파일은 목록에 넣지 않고 다음 준비 때 다시 — 반쯤 쓴 것을 '됨'으로 두지 않는다."""
    Fake(monkeypatch, o, n=3)
    real = o._store
    bad = {"n": 0}

    def flaky(oid, slug, item):
        if item["entry"]["alio_idx"] == "2" and bad["n"] == 0:
            bad["n"] += 1
            raise OSError("disk full")
        return real(oid, slug, item)
    monkeypatch.setattr(o, "_store", flaky)
    st = o.prepare(ng, OID)
    assert st["ready"] == 2 and not st["done"]
    st = o.prepare(ng, OID)
    assert st["done"] and st["complete"] and st["ready"] == 3


def test_page_polls_with_backoff_and_retry():
    """화면: 준비 요청 시간 제한(75초)·일시 오류 뒤 점점 길게 쉬기·busy 기다리기·받지 못한 파일 보여 주고 다시 받기."""
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "async function _orgPrepCall(id, retry, quick)" in html and "ac.abort(),75000" in html
    assert "const _orgBackoff=" in html and "d.transient && ++errs<=6" in html
    assert "d.same_org?" in html and "받지 못한 내규 다시 받기" in html and "retry?{retry:true}" in html and "quick?{quick:true}" in html
    assert "이대로 쓰기" in html and "이어서 받기" in html



def test_quick_round_returns_early_and_does_not_count_cut_files(o, ng, monkeypatch):
    """quick: 짧게 받고 진행을 돌려준다 — 짧은 시간에 잘린 파일은 실패 횟수로 세지 않고, 긴 요청이 이어서 받는다."""
    monkeypatch.setattr(o, "QUICK_BUDGET", 1.5)
    monkeypatch.setattr(o, "START_MIN", 0.2)
    monkeypatch.setattr(o, "GRACE", 0.2)
    Fake(monkeypatch, o, n=4, plan={"4": [("slow", 3), ("slow", 3), ("slow", 3), ("slow", 3), "ok"]})
    for _ in range(o.TEMP_TRIES + 1):
        t = time.time()
        st = o.prepare(ng, OID, quick=True)
        assert time.time() - t < 3 and st["ready"] == 3 and not st["done"] and not st["failed"]
    st = o.prepare(ng, OID)
    assert st["done"] and st["ready"] == 4


def test_page_shows_progress_early_and_explains_missing_prev():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "const _orgQuick=" in html and "quick=_orgQuick(quick, got, d)" in html
    assert "연결이 잠깐 끊겼습니다" in html and "서버 연결이 끊겼습니다" not in html
    assert "isInt&&p.noPrev?" in html and "pane.noPrev=!pane.prev.length" in html   # 본문을 받기 전·실패했을 때 '이전 판 없음'이라 하지 않는다
    assert "ws-noprev" in html and "function openRegNoPrev(name)" in html


def test_alio_404_is_permanent_not_retried(monkeypatch):
    # 지운 공시·옮긴 파일(HTTP 404·410)은 다시 받아도 같다 — 일시 오류로 세 번 기다리지 않고 바로 실패로
    import alio
    import naegyu_orgs as O

    class R:
        def __init__(self, code):
            self.status_code = code

        def close(self):
            pass
    for code, perm in ((404, True), (410, True), (403, False)):
        monkeypatch.setattr(alio._S, "request", lambda *a, _c=code, **k: R(_c))
        try:
            alio._request("GET", "/x")
            raise AssertionError("오류가 나야 한다")
        except Exception as e:                            # noqa: BLE001
            assert getattr(e, "kind", "") and O._transient(e) is (not perm), (code, getattr(e, "kind", ""))


def test_too_big_file_skipped_with_notice(ng, o, monkeypatch):
    """용량이 너무 큰 규정은 한 번만 확인하고 받지 않는다 — 실패가 아니라 too_big 알림(ALIO 링크), 준비는 끝난 것으로."""
    f = Fake(monkeypatch, o, plan={"2": ["big"]})
    st = o.prepare(ng, OID)
    assert st["done"] and st["ready"] == 5 and st["failed"] == [] and st["pending"] == 0
    assert [(x["title"], "180MB" in x["error"], "alio.go.kr" in x["url"]) for x in st["too_big"]] == [("규정02", True, True)]
    assert o.prepare(ng, OID)["done"] and f.calls["2"] == 1          # 다시 받지 않는다


def test_too_big_notice_on_screen():
    import pathlib
    html = (pathlib.Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8-sig")
    assert "function _orgBigNote(d)" in html and "_orgBigToast(o.id, d)" in html
    assert "n=(d.ready||0)+fl+tb" in html and "if(fl||tb)" in html


def test_waiting_for_big_file_turn_is_not_counted_as_failure(ng, o, monkeypatch):
    """큰 파일 차례를 기다리다 끝난 파일(BUSY)은 일시 오류지만 횟수를 세지 않는다 — 여러 번 겪어도 ‘받지 못한 파일’이 되지 않는다."""
    f = Fake(monkeypatch, o, plan={"2": ["busy"] * 50})
    for _ in range(o.TEMP_TRIES + 2):
        st = o.prepare(ng, OID)
        assert st["failed"] == [] and not st["done"] and st["ready"] == 5 and st["retrying"] == 1
    assert f.calls["2"] > o.TEMP_TRIES                              # 세 번 넘게 겪어도 ‘받지 못한 파일’이 아님
    f.plan["2"] = ["ok"] * 100                                      # 차례가 오면 받는다
    st = _until_done(o, ng)
    assert st["done"] and st["complete"] and st["ready"] == 6


def test_timeout_failure_records_stage():
    """시간 안에 못 끝낸 파일은 어느 단계(받기·바꾸기)에서 막혔는지 실패 기록에 남는다."""
    import naegyu_orgs as o
    r = {"idx": "7", "mod": "20260101", "title": "위임전결규정"}
    o._STAGE[("C1", o._key(r))] = {"stage": "본문으로 바꾸는 중", "ext": ".hwp", "size": 3 * 1024 * 1024}
    try:
        assert o._stage_note("C1", r) == "본문으로 바꾸는 중 · .hwp · 3.0MB"
        assert o._stage_note("C2", r) == ""
    finally:
        o._STAGE.clear()


def test_hard_end_caps_whole_prepare(o, ng, monkeypatch):
    """느린 파일이 있어도 hard_end 안에 돌려주고, 시간이 빠듯하면 색인·묶음 저장은 건너뛴다(Vercel 60초 초과 방지)."""
    Fake(monkeypatch, o, n=3, plan={"2": [("slow", 30)]})
    calls = []
    monkeypatch.setattr(o, "pack_save", lambda *a, **k: calls.append("pack"))
    t0 = time.time()
    st = o.prepare(ng, OID, budget=36, hard_end=t0 + 10)
    took = time.time() - t0
    assert took < 4.5, took                                    # hard_end-8 에서 기다림을 멈춘다
    assert st["ready"] == 2 and st["pending"] == 1
    assert calls == []


def test_late_conversion_is_reused_not_redone(o, ng, monkeypatch):
    """마감에 잘린 변환도 끝까지 돌고, 다음 준비는 그 결과를 쓴다 — 같은 파일을 다시 받거나 다시 바꾸지 않는다."""
    o._LATE.clear(); o._INFLIGHT.clear()
    f = Fake(monkeypatch, o, n=2, plan={"2": [("cpu", 4.0)]})
    st = o.prepare(ng, OID, budget=9.0, hard_end=time.time() + 10)     # 2초에 끊김 — 2번은 아직 바꾸는 중
    assert st["ready"] == 1
    st = o.prepare(ng, OID, budget=9.0, hard_end=time.time() + 10)     # 아직 도는 변환은 새로 맡기지 않는다
    deadline = time.time() + 6
    while time.time() < deadline and not st.get("done"):
        time.sleep(0.5)
        st = o.prepare(ng, OID, budget=9.0, hard_end=time.time() + 10)
    assert st["done"] and st["ready"] == 2
    assert f.calls["2"] == 1                                          # 변환은 한 번만


def test_convert_slots_limit_cpu_work():
    import naegyu_orgs as o
    assert o.CONVERT_SLOTS >= 1 and o.CONVERT_SLOTS < o.CONCURRENCY


def test_on_time_results_leave_no_late_copy(o, ng, monkeypatch):
    """제때 받은 변환은 마감 뒤 보관(_LATE)에 남지 않는다 — 콜백이 늦게 돌아도(원본 바이트가 메모리에 남던 것)."""
    import concurrent.futures as cf
    real = cf.Future._invoke_callbacks

    def slow_callbacks(self):                                  # 기다리는 쪽이 먼저 깨어난 뒤 콜백이 돈다
        time.sleep(0.05)
        real(self)
    monkeypatch.setattr(cf.Future, "_invoke_callbacks", slow_callbacks)
    Fake(monkeypatch, o, n=4, plan={str(i): [("cpu", 0.2)] for i in range(1, 5)})   # 콜백을 단 뒤에 끝나게
    st = o.prepare(ng, OID, budget=20, hard_end=time.time() + 30)
    time.sleep(0.3)
    assert st["ready"] == 4 and not [k for k in o._LATE if k[0] == OID]
