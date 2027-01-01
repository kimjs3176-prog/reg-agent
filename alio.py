"""알리오(ALIO, 공공기관 경영정보 공개시스템) 내부규정 조회 — 다른 기관 사규를 제·개정 참고 자료로.

알리오 사이트 화면이 쓰는 내부 JSON 주소를 그대로 쓴다(공식 문서가 없는 주소라 사이트가 바뀌면 SCHEMA 오류로 알린다).
요청 방식은 MIT 라이선스 오픈소스 alio-mcp(https://github.com/chromehearts79/alio-mcp)를 참고했다.
  ① 기관 목록   POST /item/itemOrganListSusi.json
  ② 규정 검색   POST /item/itemReportListSusi.json  (기관별, 한 쪽 10건)
  ③ 첨부 목록   GET  /item/itemBoard21110.do?…      (상세 HTML 의 rulefiledown 링크)
  ④ 파일 받기   GET  /download/rulefiledown.json?fileNo=…
알리오 서버에 부담을 주지 않도록 한 번에 조회하는 기관 수·동시 요청 수를 제한하고 결과를 캐시한다.
"""
from __future__ import annotations

import concurrent.futures as cf
import contextlib
import contextvars
import html as _html
import io
import os
import re
import threading
import time
import unicodedata
import zipfile

import requests

BASE = "https://www.alio.go.kr"
REPORT_FORM = "21110"                 # 내부규정
CATEGORIES = {"K1100": "인사·복무·징계", "K1200": "보수", "K1300": "직제", "K1400": "기타", "K1500": "정관"}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; RegAgent/1.0; +https://www.alio.go.kr)",
    "Referer": f"{BASE}/item/itemOrganList.do?reportFormRootNo={REPORT_FORM}",
    "Origin": BASE,
}
TIMEOUT = float(os.environ.get("ALIO_TIMEOUT", "5"))
RULE_BUDGET = float(os.environ.get("ALIO_RULE_BUDGET", "20"))   # 규정 파일 받기·해석 한 번의 최대 시간(초)
MAX_ORGS_PER_CALL = 12                # 한 요청에서 조회할 기관 수(화면이 나눠 부른다)
CONCURRENCY = 4
MAX_PAGES = 30
MAX_FILE = 25 * 1024 * 1024           # 규정 파일 하나(묶음 zip 안의 본문 파일 포함)의 최대 크기
# 받는 파일 전체의 최대 크기 — 별표·서식을 함께 묶은 zip 은 본문보다 훨씬 크다(국민건강보험공단 직제규정 시행규칙 묶음 > 25MB).
# 본문만 꺼내 읽으니 묶음 크기는 넉넉히 둔다(서버는 icn1 — 알리오와 가까워 수십 MB 도 몇 초)
MAX_DOWNLOAD = int(float(os.environ.get("ALIO_MAX_DOWNLOAD_MB", "150")) * 1024 * 1024)

_lock = threading.Lock()
# 큰 파일(MAX_FILE 넘음)은 서버 한 대에서 한 번에 하나만 받고 읽는다 — 파일 크기만큼 메모리에 올리므로(150MB 4개면 600MB)
_BIG_GATE = threading.BoundedSemaphore(1)
_tl = threading.local()                 # 이 스레드가 큰 파일 차례를 쥐었는지(big)·big_scope 안인지(scope)


def _big_enter(deadline):
    if getattr(_tl, "big", 0):
        return
    wait = max(0.0, (deadline - time.time() - 1.0) if deadline else RULE_BUDGET)
    if not _BIG_GATE.acquire(timeout=wait):
        raise AlioError("BUSY", "다른 큰 규정 파일을 받는 중이라 이 파일은 잠시 뒤 이어서 받습니다.")
    _tl.big = 1


def _big_leave():
    if getattr(_tl, "big", 0):
        _tl.big = 0
        _BIG_GATE.release()


@contextlib.contextmanager
def big_scope():
    """받은 큰 파일을 읽어 본문을 뽑을 때까지 차례를 쥐고 있게 한다(받기만 하고 놓으면 읽는 동안 다른 큰 파일이 또 올라온다)."""
    outer = getattr(_tl, "scope", 0)
    _tl.scope = outer + 1
    try:
        yield
    finally:
        _tl.scope = outer
        if not outer:
            _big_leave()
TEXT_CACHE_CHARS = 20_000_000          # 본문 캐시 전체 글자 수 상한(서버 메모리 보호)
_cache = {"orgs": None, "orgs_at": 0.0, "search": {}, "files": {}, "text": {}}


_LIMIT = contextvars.ContextVar("alio_limit", default=None)   # 이 요청 전체의 알리오 마감 시각(time.time) — 원격 MCP 가 정한다


@contextlib.contextmanager
def time_limit(seconds):
    """이 안에서 하는 알리오 요청(기관 목록·검색·규정 파일)을 seconds 안에 끝낸다. 겹치면 더 이른 마감을 쓴다.
    원격 MCP(서버리스 함수 제한)가 남은 시간을 넘겨 준다 — 화면(웹)은 쓰지 않아 지금 제한 그대로다."""
    end = time.time() + max(0.0, float(seconds))
    cur = _LIMIT.get()
    tok = _LIMIT.set(end if cur is None else min(cur, end))
    try:
        yield
    finally:
        _LIMIT.reset(tok)


def _cap(deadline=None):
    """주어진 마감(없으면 None)과 time_limit 마감 중 이른 것."""
    lim = _LIMIT.get()
    if lim is None:
        return deadline
    return lim if deadline is None else min(deadline, lim)


class AlioError(Exception):
    """kind: HTTP | NETWORK | SCHEMA(응답 구조가 다름 — 사이트 개편 의심) | NO_FILE | PARSE"""

    def __init__(self, kind: str, msg: str):
        super().__init__(msg)
        self.kind = kind


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update(HEADERS)
    return s


_S = _session()


def _request(method: str, path: str, *, json_body=None, binary=False, retries=2, deadline=None):
    """deadline(time.time() 기준 마감 시각)이 있으면 그 안에서만 기다리고 다시 시도한다."""
    if binary and not getattr(_tl, "scope", 0):          # big_scope 밖에서 받으면 받기가 끝날 때 차례를 놓는다
        with big_scope():
            return _request(method, path, json_body=json_body, binary=binary, retries=retries, deadline=deadline)
    last = None
    deadline = _cap(deadline)
    wait_big = False
    for attempt in range(retries + 2 if binary else retries + 1):   # 큰 파일 차례를 기다린 뒤 다시 묻는 한 번을 더
        if wait_big:                                   # 연결을 닫고 차례를 기다린 뒤 다시 묻는다(연결을 오래 열어 두지 않게)
            wait_big = False
            _big_enter(deadline)
        left = (deadline - time.time()) if deadline else TIMEOUT
        if left < 0.8:
            break
        if attempt:
            pause = 0.5 * 2 ** (attempt - 1)
            if deadline and left < pause + 1.5:
                break
            time.sleep(pause)
            left -= pause
        try:
            r = _S.request(method, BASE + path, json=json_body, timeout=min(TIMEOUT, max(0.8, left)), stream=binary)
        except requests.RequestException as e:
            last = AlioError("NETWORK", "알리오에 연결하지 못했습니다(네트워크 차단 또는 사이트 점검). 잠시 뒤 다시 시도하세요.")
            continue
        try:
            if r.status_code == 429 or r.status_code >= 500:
                last = AlioError("NETWORK", f"알리오 응답 오류(HTTP {r.status_code})")
                continue
            if binary:                             # 크기를 미리 알면 받기 전에 거른다(다시 받아도 같으니 일시 오류가 아님)
                try:
                    size = int(r.headers.get("content-length") or 0)
                except ValueError:
                    size = 0
                if r.status_code == 200 and size > MAX_DOWNLOAD:
                    raise AlioError("BIG", f"규정 파일이 너무 큽니다({size // (1024 * 1024)}MB).")
                if r.status_code == 200 and size > MAX_FILE and not getattr(_tl, "big", 0):
                    if _BIG_GATE.acquire(blocking=False):
                        _tl.big = 1
                    else:
                        wait_big = True
                        continue
            if r.status_code != 200:
                # 404·410 은 다시 받아도 같다(지운 공시·옮긴 파일) — 일시 오류(HTTP)와 따로 둔다
                raise AlioError("GONE" if r.status_code in (404, 410) else "HTTP", f"알리오 응답 오류(HTTP {r.status_code})")
            try:                               # 받는 도중 끊김(ChunkedEncodingError·ReadTimeout 등)도 연결 실패로 다룬다
                if binary:
                    buf = io.BytesIO()
                    for chunk in r.iter_content(65536):
                        buf.write(chunk)
                        if buf.tell() > MAX_FILE:                # 크기를 미리 몰랐던 큰 파일 — 여기서 차례를 기다린다
                            _big_enter(deadline)
                        if buf.tell() > MAX_DOWNLOAD:
                            raise AlioError("BIG", f"규정 파일이 너무 큽니다({MAX_DOWNLOAD // (1024 * 1024)}MB 넘음).")
                        if deadline and time.time() > deadline:
                            raise AlioError("NETWORK", "규정 파일을 받는 데 시간이 너무 오래 걸립니다.")
                    return r, buf.getvalue()
                return r, r.text
            except requests.RequestException:
                last = AlioError("NETWORK", "알리오에서 받는 도중 연결이 끊겼습니다. 잠시 뒤 다시 시도하세요.")
                continue
        finally:
            r.close()
    raise last or AlioError("NETWORK", "알리오 응답 시간이 초과되었습니다. 잠시 뒤 다시 시도하세요.")


_REACH = {"ok": None, "at": 0.0}
PROBE_TIMEOUT = float(os.environ.get("ALIO_PROBE_TIMEOUT", "2.5"))
PROBE_TTL = 600                                         # 10분 동안은 확인 결과를 다시 쓴다
PROBE_FAIL_TTL = 60                                     # 실패는 1분만 기억한다(잠깐 끊겼던 것이 10분 동안 막히지 않게)


def reachable(force: bool = False) -> bool:
    """알리오에 닿는지 짧게(≤2.5초) 확인하고 10분 동안 기억한다.
    사내망·차단 환경에서 기관 목록 조회가 재시도까지 하며 십수 초를 기다리던 것을 막는다."""
    now = time.time()
    if not force and _REACH["ok"] is not None and now - _REACH["at"] < (PROBE_TTL if _REACH["ok"] else PROBE_FAIL_TTL):
        return _REACH["ok"]
    lim = _cap()
    wait = PROBE_TIMEOUT if lim is None else min(PROBE_TIMEOUT, lim - now)
    if wait < 0.3:                                      # 마감이 코앞이면 확인하지 않는다(실패로 기억하지도 않는다)
        return False
    try:
        r = _S.head(BASE, timeout=wait, allow_redirects=True)
        ok = r.status_code < 500
    except Exception:
        ok = False
    if ok or wait >= PROBE_TIMEOUT:                     # 줄인 시간 안에 못 닿은 것은 실패로 기억하지 않는다
        _REACH.update(ok=ok, at=now)
    return ok


def ensure_reachable():
    if not reachable():
        raise AlioError("NETWORK", "알리오에 연결하지 못했습니다(네트워크 차단 또는 사이트 점검). 다른 기관 사례만 빠지고, 우리 기관 내규 작업은 그대로 할 수 있습니다.")


def _json(method: str, path: str, body=None, deadline=None):
    _, txt = _request(method, path, json_body=body, deadline=deadline)
    try:
        import json
        return json.loads(txt)
    except ValueError:
        raise AlioError("SCHEMA", "알리오 응답이 JSON이 아닙니다(차단 페이지 또는 사이트 개편 의심).")


# ── ① 기관 목록 ─────────────────────────────────────────────────────────────
ORGS_TTL = 6 * 3600
ORGS_STORE_TTL = 24 * 3600              # 저장해 둔 목록을 알리오에 다시 묻지 않고 쓰는 시간 — 공시 기관은 드물게 바뀐다
ORGS_STALE_WAIT = 5.0                   # 묵은 목록이라도 있으면 알리오를 이만큼만 기다린다
_org_store = {"load": None, "save": None}


def set_org_store(load, save) -> None:
    """기관 목록을 서버 밖에도 한 벌 둔다: load() → {"at", "orgs"} 또는 None, save({"at", "orgs"}).
    새로 뜬 서버가 알리오를 기다리지 않게 하고, 알리오가 멈춘 동안에도 이미 저장된 기관을 이름으로 찾게 한다."""
    _org_store.update(load=load, save=save)


def _stored_orgs() -> dict | None:
    if not _org_store["load"]:
        return None
    try:
        st = _org_store["load"]()
    except Exception as e:                               # noqa: BLE001 — 저장소가 안 되면 알리오에 묻는다
        print(f"[alio] 기관 목록 저장본 읽기 실패: {type(e).__name__}")
        return None
    ok = isinstance(st, dict) and isinstance(st.get("orgs"), list) and st["orgs"] and all(isinstance(o, dict) and o.get("id") and o.get("name") for o in st["orgs"])
    return st if ok else None


def have_orgs() -> bool:
    """알리오에 닿지 않아도 쓸 기관 목록이 있는지(이 서버의 캐시나 저장본)."""
    return bool(_cache["orgs"] or _stored_orgs())


def list_orgs(deadline=None) -> list:
    now = time.time()
    with _lock:
        if _cache["orgs"] and now - _cache["orgs_at"] < ORGS_TTL:
            return _cache["orgs"]
        old = _cache["orgs"]
    st = _stored_orgs()
    if st and now - float(st.get("at") or 0) < ORGS_STORE_TTL:
        with _lock:
            _cache["orgs"], _cache["orgs_at"] = st["orgs"], now
        return st["orgs"]
    keep = old or (st or {}).get("orgs")                 # 묵은 목록 — 알리오가 안 될 때 쓴다
    if keep:
        deadline = min(deadline or now + ORGS_STALE_WAIT, now + ORGS_STALE_WAIT)
    try:
        orgs = _fetch_orgs(deadline)
    except AlioError as e:
        if not keep:
            raise
        print(f"[alio] 기관 목록을 못 받아 저장본을 씁니다: {e.kind}")
        with _lock:                                      # 10분 뒤에 다시 묻는다
            _cache["orgs"], _cache["orgs_at"] = keep, now - ORGS_TTL + 600
        return keep
    with _lock:
        _cache["orgs"], _cache["orgs_at"] = orgs, time.time()
    if _org_store["save"]:
        try:
            _org_store["save"]({"at": time.time(), "orgs": orgs})
        except Exception as e:                           # noqa: BLE001
            print(f"[alio] 기관 목록 저장 실패: {type(e).__name__}")
    return orgs


def _fetch_orgs(deadline=None) -> list:
    j = _json("POST", "/item/itemOrganListSusi.json",
              {"apbaType": [], "jidtDptm": [], "area": [], "apbaId": "", "reportFormRootNo": REPORT_FORM}, deadline=deadline)
    arr = (j.get("data") or {}).get("organList") if isinstance(j, dict) else None
    if not isinstance(arr, list) or not arr:
        raise AlioError("SCHEMA", "알리오 기관 목록이 비어 있습니다(사이트 개편 의심).")
    orgs = [{"id": o.get("apbaId"), "name": (o.get("apbaNa") or "").strip(), "type": o.get("typeNa") or "",
             "dept": o.get("jidtNa") or "", "apbaType": o.get("apbaType") or ""} for o in arr if o.get("apbaId")]
    return orgs


# ── ② 기관별 규정 검색 ──────────────────────────────────────────────────────
def _search_org(org: dict, keyword: str, category: str, deadline=None) -> list:
    ck = (org["id"], keyword, category)
    with _lock:
        hit = _cache["search"].get(ck)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
    rows, total_page, total = [], 1, None
    page = 1
    while page <= total_page:
        j = _json("POST", "/item/itemReportListSusi.json", {
            "pageNo": page, "apbaId": org["id"], "apbaType": org.get("apbaType", ""),
            "reportFormRootNo": REPORT_FORM, "search_word": keyword, "search_flag": "title",
            "bid_type": category, "enfc_istt": ""}, deadline=deadline)
        data = j.get("data") if isinstance(j, dict) else None
        res, meta = (data or {}).get("result"), (data or {}).get("page")
        if not isinstance(res, list) or not isinstance(meta, dict):
            raise AlioError("SCHEMA", f"{org['name']} 검색 응답 구조가 다릅니다(사이트 개편 의심).")
        if page == 1:
            total_page = min(int(meta.get("totalPage") or 1), MAX_PAGES)
            total = int(meta.get("totalCount") or 0)
        rows += res
        page += 1
    if total and len(rows) < total:            # 쪽 수 상한(MAX_PAGES)으로 잘림 — 화면에 알린다
        with _lock:
            tr = _cache.setdefault("trunc", {})
            tr[ck] = (len(rows), total)
            if len(tr) > 2000:
                tr.clear()
    out = [{"org": org["name"], "orgId": org["id"], "title": (r.get("title") or "").strip(),
            "category": r.get("bidType") or "", "categoryName": CATEGORIES.get(r.get("bidType"), r.get("bidType") or ""),
            "enf": r.get("stDate") or "", "mod": r.get("idate") or "", "idx": str(r.get("idx") or ""),
            "table": r.get("tableName") or "COMM_RULE", "idxName": r.get("idxName") or "RULE_NO"}
           for r in rows if r.get("idx")]
    with _lock:
        _cache["search"][ck] = (time.time(), out)
        if len(_cache["search"]) > 2000:
            _cache["search"].clear()
            _cache.get("trunc", {}).clear()     # 잘림 표시도 검색 결과와 함께 비운다
    return out


def base_title(t: str) -> str:
    """규정명 비교용: 제·개정일 괄호, 앞머리 연도·분류번호를 뗀다."""
    t = re.sub(r"[(（\[]\s*(?:제정|개정|시행|전부개정|일부개정)?\s*[`'’]?[\d.\s년월일~-]{4,}\s*(?:제정|개정|시행)?\s*[)）\]]", "", t or "")
    t = re.sub(r"^\s*(?:19|20)\d{2}\s*년도?\s*", "", t)
    t = re.sub(r"^\s*(?:[가-힣]{1,2}-)?\d+(?:[-.]\d+)*(?:\.?\s+|[-.](?=[가-힣]))", "", t)
    return re.sub(r"\s+", "", t)


def _mark_superseded(hits: list) -> list:
    """같은 기관·같은 이름이 여러 건이면(옛 판을 따로 올린 경우) 시행일이 가장 늦은 것만 현행으로 본다."""
    latest = {}
    for h in hits:
        k = (h["orgId"], base_title(h["title"]))
        cur = latest.get(k)
        if not cur or (h["enf"], int(h["idx"] or 0)) > (cur["enf"], int(cur["idx"] or 0)):
            latest[k] = h
    for h in hits:
        h["superseded"] = latest[(h["orgId"], base_title(h["title"]))] is not h
    return hits


def search(keyword: str, org_ids: list, category: str = "", budget: float = 8.0) -> dict:
    """여러 기관을 동시에 조회. 실패(failed)·시간 초과(timedOut)한 기관도 빠짐없이 알린다."""
    deadline = _cap(time.time() + budget)               # 검색 스레드에는 time_limit 가 이어지지 않아 마감을 직접 넘긴다
    orgs = {o["id"]: o for o in list_orgs(deadline)}
    pick = [orgs[i] for i in org_ids if i in orgs][:MAX_ORGS_PER_CALL]
    hits, failed = [], []
    ex = cf.ThreadPoolExecutor(max_workers=CONCURRENCY)
    futs = {ex.submit(_search_org, o, keyword, category, deadline): o for o in pick}
    done, pending = cf.wait(futs, timeout=max(0.5, deadline - time.time() + 0.3))
    for f in done:
        o = futs[f]
        try:
            hits += f.result()
        except AlioError as e:
            failed.append({"org": o["name"], "orgId": o["id"], "kind": e.kind, "error": str(e)})
        except Exception as e:                               # noqa: BLE001 — 기관 하나의 실패가 전체를 멈추지 않게
            failed.append({"org": o["name"], "orgId": o["id"], "kind": "UNKNOWN", "error": type(e).__name__})
    ex.shutdown(wait=False, cancel_futures=True)
    timed = [{"org": futs[f]["name"], "orgId": futs[f]["id"], "kind": "TIMEOUT", "error": "시간 제한"} for f in pending]
    order = {o["id"]: i for i, o in enumerate(pick)}
    hits.sort(key=lambda h: (order.get(h["orgId"], 0), h["title"]))
    with _lock:
        tr = _cache.get("trunc", {})
        truncated = [{"org": o["name"], "orgId": o["id"], "shown": tr[k][0], "total": tr[k][1]}
                     for o in pick for k in [(o["id"], keyword, category)] if k in tr]
    return {"hits": _mark_superseded(hits), "failed": failed, "timedOut": timed, "searched": len(done), "truncated": truncated}


# ── ③ 첨부 목록 ─────────────────────────────────────────────────────────────
def parse_rule_files(page: str) -> list:
    files, seen = [], set()

    def add(no, name):
        if no not in seen:
            seen.add(no)
            files.append({"fileNo": no, "fileName": _html.unescape(name.strip())})

    for m in re.finditer(r'<a\b[^>]*href="[^"]*rulefiledown\.json\?fileNo=(\d+)"[^>]*>([^<]*)</a>', page, re.I):
        add(m.group(1), m.group(2))
    for m in re.finditer(r"previewAjax\(\s*'(\d+)'\s*,\s*'([^']*)'", page):
        add(m.group(1), m.group(2))
    if not files and re.search(r"fileNo=\d+|downRuleFile\(", page):
        raise AlioError("SCHEMA", "상세 페이지의 첨부 목록을 해석하지 못했습니다(사이트 개편 의심).")
    return files


def detail_url(rule: dict) -> str:
    from urllib.parse import urlencode
    qs = urlencode({"disclosureNo": "null", "apbaId": rule["orgId"], "nowcode": REPORT_FORM, "reportFormNo": REPORT_FORM,
                    "table_name": rule.get("table") or "COMM_RULE", "idx_name": rule.get("idxName") or "RULE_NO",
                    "idx": rule["idx"], "reportGbn": "N", "bid_type": rule.get("category") or ""})
    return f"/item/itemBoard{REPORT_FORM}.do?{qs}"


def rule_files(rule: dict, deadline=None) -> list:
    ck = (rule["orgId"], rule["idx"], rule.get("mod", ""))
    with _lock:
        hit = _cache["files"].get(ck)
    if hit is not None:
        return hit
    _, page = _request("GET", detail_url(rule), deadline=deadline)
    files = parse_rule_files(page)
    if not files:                      # 점검·오류 안내 화면(HTTP 200)을 '첨부 없음'으로 굳히지 않는다 — 빈 목록은 기억하지도 않는다
        if len(page) < 300 or re.search(r"시스템\s*점검|서비스\s*(?:점검|중단)|점검\s*중|일시적(?:인|으로)|잠시\s*후", page):
            raise AlioError("SCHEMA", "알리오가 상세 페이지 대신 안내 화면을 돌려주었습니다. 잠시 후 다시 시도하세요.")
        return files
    with _lock:
        _cache["files"][ck] = files
        if len(_cache["files"]) > 2000:
            _cache["files"].clear()
    return files


_AUX_NAME = re.compile(r"신구|대비표|개정문|개정\s*이유|제정\s*이유|별표|별지|서식|붙임|첨부|양식")
_DOC_EXT = (".hwp", ".hwpx", ".pdf", ".docx", ".zip", ".txt")


def pick_latest(files: list):
    """현행본 = 가장 나중에 올린 규정 본문 파일(fileNo 최댓값). 파일명의 연도 표기는 제각각이라 쓰지 않는다.
    신구대비표·별표·서식 같은 부속 파일이나 문서가 아닌 파일(그림·엑셀)은 본문 파일이 있으면 고르지 않는다."""
    if not files:
        return None
    main = [f for f in files if not _AUX_NAME.search(f.get("fileName", ""))]
    docs = [f for f in (main or files) if f.get("fileName", "").lower().endswith(_DOC_EXT)]
    return max(docs or main or files, key=lambda f: int(f["fileNo"]))


def older_files(files: list, pick=None) -> list:
    """현행본(pick) 말고 같은 상세 페이지에 올라온 규정 본문 파일 — 기관이 개정할 때마다 새 판을 덧붙여 올리므로
    이전 판으로 본다(나중에 올린 것부터). 신구대비표·별표·서식 같은 부속 파일과 문서가 아닌 파일은 뺀다."""
    pick = pick or pick_latest(files)
    if not pick:
        return []
    out = [f for f in files if str(f.get("fileNo")) != str(pick.get("fileNo"))
           and not _AUX_NAME.search(f.get("fileName", "")) and f.get("fileName", "").lower().endswith(_DOC_EXT)]
    return sorted(out, key=lambda f: int(f["fileNo"]), reverse=True)


def _ymd_label(t: str) -> str:
    """숫자만 적힌 날짜(230627·20230627) → “2023. 6. 27.”(달·날이 맞지 않으면 그대로)."""
    d = re.sub(r"\D", "", t)
    if t.strip() != d or len(d) not in (6, 8):
        return t
    y, m, dd = (("20" + d[:2]) if len(d) == 6 else d[:4]), int(d[-4:-2]), int(d[-2:])
    return f"{y}. {m}. {dd}." if 1 <= m <= 12 and 1 <= dd <= 31 else t


def version_label(name: str) -> str:
    """파일 이름에서 판 표시 — “계약사무처리규정(2025년도 12월 23일 개정).hwp” → “2025년도 12월 23일 개정”.
    날짜로 읽히지 않으면(“(11-01)”처럼 기관 규정 번호) 빈 글 — 부르는 쪽이 “N번째 이전 판”으로 적는다."""
    t = _ymd_label(_version_label(name))
    t = re.sub(r"(?<!\d)((?:19|20)\d{6})(?!\d)", lambda m: _ymd_label(m.group(1)), t)   # “개정 20200623” → “개정 2020. 6. 23.”
    return t if re.search(r"(?:19|20)\d{2}|\d\s*년|\d\s*월", t) else ""


def _version_label(name: str) -> str:
    stem = os.path.splitext(name or "")[0].strip()
    for m in reversed(re.findall(r"[(（\[]([^()（）\[\]]*\d[^()（）\[\]]*)[)）\]]", stem)):
        if re.search(r"\d{2}", m):
            return m.strip()[:40]
    m = re.search(r"(?:19|20)\d{2}[.\-년]?\s*\d{0,2}[^가-힣]*(?:월)?(?:\s*\d{1,2}\s*일)?(?:\s*(?:개정|제정|시행))?", stem)
    return (m.group(0).strip() if m else stem)[:40] or "이전 판"


# ── ④ 파일 → 본문 ───────────────────────────────────────────────────────────
def _kind(name: str, raw: bytes) -> str:
    """파일 종류 — 확장자보다 내용(머리 바이트)을 믿는다(알리오 첨부는 확장자와 실제 형식이 다른 경우가 있다)."""
    if raw[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                names = z.namelist()
        except zipfile.BadZipFile:
            return "bad"
        if any(n.lower().startswith("contents/section") for n in names):
            return "hwpx"
        if "word/document.xml" in names:
            return "docx"
        return "zip"
    if raw[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" or raw[:17] == b"HWP Document File":
        return "hwp"
    if raw[:5] == b"%PDF-":
        return "pdf"
    return os.path.splitext(name or "")[1].lower().lstrip(".")


_PAGE_NO = re.compile(r"^[-–—]?\s*\d{1,4}\s*[-–—]?$")
# 분류 번호가 붙은 쪽 꼬리말(“인사0100 - 11”, “일반관리0200 - 4”, “노무0300-2”) — 줄째 남으면 본문 문장 한가운데 이어 붙는다
_RUN_FOOT = re.compile(r"^([가-힣A-Za-z]{1,8}\s?\d{2,6})\s*[-–]\s*(\d{1,3})$")


def _running_footers(lines: list) -> set:
    """쪽 꼬리말 줄의 분류 번호 — 같은 번호가 두 번 이상 나오거나, ‘한글+숫자 4자리 - 쪽’ 꼴(본문에 그대로 오지 않는 꼴)이면."""
    seen: dict = {}
    for ln in lines:
        m = _RUN_FOOT.match(ln)
        if m:
            seen.setdefault(re.sub(r"\s+", "", m.group(1)), set()).add(int(m.group(2)))
    return {c for c, pages in seen.items() if len(pages) >= 2 or re.fullmatch(r"[가-힣]{1,8}\d{4}", c)}


_CODE_PAGE = re.compile(r"^(\d{2,5})[ \t]*[-–][ \t]*(\d{1,3})$")


def _drop_split_running_heads(lines: list) -> list:
    """제목 다음 독립된 '605-5' 쪽머리를 문장 재결합 전에 제거한다.
    첫 제목과 같은 줄 뒤에 같은 분류 번호가 여러 쪽에서 확인될 때만 쪽머리로 본다.
    붙이고 나면 '605-510월'에서 쪽과 날짜를 안전하게 구분할 수 없다."""
    first = next((i for i, ln in enumerate(lines) if ln), None)
    if first is None:
        return lines
    title = re.sub(r"\s+", "", lines[first])
    if not re.fullmatch(r"[가-힣A-Za-z0-9·ㆍ()（）]{2,48}", title):
        return lines
    pairs, pages = {}, {}
    for i in range(first, len(lines) - 1):
        if re.sub(r"\s+", "", lines[i]) != title:
            continue
        m = _CODE_PAGE.fullmatch(lines[i + 1])
        if m:
            code, page = m.groups()
            pairs[i] = code
            pages.setdefault(code, set()).add(page)
    skip = set()
    for i, code in pairs.items():
        if len(pages[code]) >= 2 and pairs.get(first) == code:
            if i != first:
                skip.add(i)
            skip.add(i + 1)
    return [line for i, line in enumerate(lines) if i not in skip]


JOIN_MARK = "\u2063"      # 줄을 이어 붙인 자리 표시(보이지 않는 구분자) — 띄어쓰기 기준이 있으면 낱말 사이인지 보고 지운다


def pdf_reflow(text: str, mark: str = "") -> str:
    """PDF 에서 뽑은 글은 낱말 중간에서 줄이 끊긴다(“제1↵조(↵목적)”, “2017.↵7.↵1.”). 토막 난 번호·괄호·따옴표만 다시 잇고,
    쪽 번호 줄(“- 1 -”)은 뺀다. 다른 줄바꿈은 그대로 둔다 — 조문 머리(제N조(…))를 다시 찾을 수 있게."""
    lines = [ln.strip() for ln in (text or "").split("\n")]
    lines = _drop_split_running_heads(lines)                        # 날짜·표의 숫자와 붙기 전에 제목+분류 페이지 줄 제거
    foot = _running_footers(lines)
    if foot:                                                         # 쪽 꼬리말 줄은 지운다 — 쪽을 넘어간 문장은 앞뒤 줄이 그대로 이어진다
        lines = [ln for ln in lines if not ((m := _RUN_FOOT.match(ln)) and re.sub(r"\s+", "", m.group(1)) in foot)]
    keep = []
    for i, ln in enumerate(lines):                                   # 쪽 번호: “-”·“1”·“-” 로 나뉜 것까지
        if ln in ("-", "–", "—") or (_PAGE_NO.match(ln) and (i == 0 or lines[i - 1] in ("-", "–", "—", "")) and
                                       (i + 1 >= len(lines) or lines[i + 1] in ("-", "–", "—", ""))):
            continue
        keep.append(ln)
    out, item = [], 0                                                # item: 지금 읽는 호 번호(“2. …”)
    for ln in keep:
        n = re.match(r"^(\d{1,2})\.(?!\d)", ln)
        # 바로 다음 호면(“…별표 1↵2. 보수규정”) 앞 줄 끝 숫자와 붙이지 않는다. 날짜 토막(“2017.↵7.↵1.”)은 앞이 호가 아니거나 뒤에 글이 없다
        nxt = bool(n and item and int(n.group(1)) == item + 1 and re.match(r"^\d{1,2}\.\s*[가-힣「『(\[]", ln)
                   and (not out or not re.search(r"\d\.$", out[-1][-40:]) or re.search(r"\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.$", out[-1][-40:])))
        if _UNIT_START.match(ln) and not n:
            item = item if re.match(r"^[가-하]\.|^※", ln) else 0
        if not out or not ln or not out[-1] or nxt:
            out.append(ln)
            item = int(n.group(1)) if n else item
            continue
        prev = out[-1]
        tail = prev[-40:]       # 끝을 보는 검사는 꼬리만(긴 줄에서 제곱으로 느려지지 않게)
        glue = (re.search(r"(?:제\s*\d+|\d)$", tail) and re.match(r"^(?:조|항|호|목|차|장|절|관|편|\d|[.,)\]」』”’\"'])", ln)) \
            or re.search(r"[(\[「『“‘]$", tail) or re.match(r"^[)\]」』”’,.]", ln) \
            or (re.search(r"\d\.$", tail) and re.match(r"^\d", ln)) \
            or re.search(r"조\($", tail)
        if glue or prev in ("\"", "'", "“", "‘") or (prev.endswith("\"") and prev.count("\"") % 2 == 1):
            out[-1] = prev + ln
        elif re.fullmatch(r"\d{1,2}\.", prev):                       # 호 번호만 남은 줄(“1.”) → 다음 줄과 한 줄로
            out[-1] = prev + " " + ln
        else:
            out.append(ln)
            item = int(n.group(1)) if n else item
    # 조 제목이 여러 줄로 갈린 것(“제9조(일비,↵식비,↵숙박비의지급)”) — 괄호가 닫힐 때까지(최대 4줄) 잇는다
    merged, i = [], 0
    while i < len(out):
        ln = out[i]
        if re.match(r"^제\s*\d+\s*조(?:\s*의\s*\d+)?\s*\(", ln):
            k = 0
            while ln.count("(") > ln.count(")") and i + 1 < len(out) and out[i + 1] and k < 4:
                i += 1
                k += 1
                ln = ln + (" " if ln.endswith(",") else "") + out[i]
        merged.append(ln)
        i += 1
    return re.sub(r"\n{3,}", "\n\n", "\n".join(pdf_join_lines(merged, mark))).strip()


# 줄 머리에 오면 새 구조 단위(조·항·호·목·부칙·별표·장절)다 — 이런 줄은 앞 줄에 잇지 않는다
_UNIT_START = re.compile(
    r"^(?:제\s*\d+\s*조(?:\s*의\s*\d+)?\s*(?:[(（]|[<＜\[［〔(（]?\s*삭\s*제|$)"     # 제N조(제목) · 제N조 삭 제 · 제N조
    r"|[①-⑳]|\d{1,2}\.(?!\d)|[가-하]\.(?:\s|$)"                                     # 항 · 호 · 목
    r"|[<＜【〔\[［]?\s*부\s*칙|[\[［〔【<＜]\s*별\s*[표지]|제\s*\d+\s*[장절관편](?:\s|$)"
    r"|※)")
# 앞 줄이 이렇게 끝나면 글(문장·개정 표기)이 끝난 것이다 — 다음 줄을 잇지 않는다
_LINE_END = re.compile(r"(?:[.。:：;]|삭\s*제|[>＞〉]|\d\.?\s*[)）\]］】〕])$")
# 닫는 괄호 바로 뒤에 붙는 조사(“…라한다)↵의업무로” → “…라한다)의업무로”)
_JOSA_HEAD = re.compile(r"^(?:이(?=[가-힣])|의|을|를|가|은|는|에|과|와|로|으로|라|란|까지|부터|보다)")
_APPX_HEAD = re.compile(r"^[\[［〔【<＜]\s*별\s*[표지]")
_APPX_CITE = re.compile(r"^[\[［〔【<＜]\s*별\s*[표지][^\]］〕】>＞\n]{0,30}[\]］〕】>＞]\s*(?:을|를|에서|에|과|와|의|은|는|이|가|및|으로|로)(?![가-힣])")


# 글머리 기호·작은 제목으로 시작하는 줄 — 앞 문장에 잇지 않는다(“…지급률↵◈ (임원) …”, “…기간제근로자 등↵2 지급률 및 차등기준”)
_BULLET = re.compile(r"^(?:[○◯●◎◇◆◈□■▣▢▪▫▶▷►☞❍❏\uf000-\uf0ff]|\*{1,2}\s*[(（]|【|<\s[가-힣]|\d{1,2}\s+(?!(?:개|명|년|월|일|회|배|급|점|인|호|항|조|차|원|만|천|분|시|건|종|부|매|권|장|절)(?![가-힣]))[가-힣]{2}[^.。]{0,28}$)")


def pdf_join_lines(lines: list, mark: str = "") -> list:
    """PDF 줄 폭에서 끊긴 글을 잇는다(pdf_reflow 의 마지막 단계, 다시 돌려도 그대로).
    앞 줄이 문장·개정 표기로 끝나지 않았고 다음 줄이 새 구조 단위(조·항·호·목·부칙·별표·장절)로 시작하지 않으면 잇는다.
    쉼표나 닫는 괄호 뒤에서 끊겼으면 한 칸 띄우고, 그 밖에는 낱말 중간에서 끊긴 것으로 보고 붙인다
    (PDF 에서 사라진 낱말 사이 띄어쓰기는 되살리지 않는다). 별표·별지부터는 표가 많아 손대지 않는다.
    쪽 머리(“취업규칙↵401-↵2”)는 뺀다."""
    lines = [ln.strip() for ln in lines]
    title = next((ln for ln in lines if ln), "")
    # 쪽 머리: 문서 제목 줄 + “401-” + 쪽 번호(다음 글에 붙어 나오기도 한다: “63. 제2호” = 6쪽 + “3. 제2호”)
    if title and len(title) <= 40 and not _UNIT_START.match(title):
        out, page, i, first = [], 1, 0, True
        while i < len(lines):
            ln = lines[i]
            if ln == title and not first and i + 1 < len(lines) and re.fullmatch(r"\d{1,5}\s*[-–]", lines[i + 1]):
                page += 1
                i += 2
                if i < len(lines) and lines[i].startswith(str(page)):
                    rest = lines[i][len(str(page)):].strip()
                    if rest:
                        lines[i] = rest
                    else:
                        i += 1
                continue
            if ln == title:
                first = False
            out.append(ln)
            i += 1
        lines = out
    lines = [re.sub(r"(?<![가-힣])삭\s+제(?![가-힣])", "삭제", ln) for ln in lines]            # “② 삭 제” → “② 삭제”
    # 날짜 둘이 붙은 개정 표기(“2008.12.29.2012.12.10”) → 쉼표로 가른다
    lines = [re.sub(r"(?<!\d)((?:19|20)\d{2}\.\d{1,2}\.\d{1,2}\.?)(?=(?:19|20)\d{2}\.\d{1,2}\.\d{1,2})", r"\1, ", ln) for ln in lines]
    out, last_ho, appx = [], 0, False
    for k, ln in enumerate(lines):
        nxt = lines[k + 1] if k + 1 < len(lines) else ""
        if re.match(r"^(?:제\s*\d+\s*조|[①-⑳])", ln):
            last_ho = 0
        m = re.fullmatch(r"(\d{1,2})\.(\d{1,3})", ln)
        if m and int(m.group(1)) in (1, last_ho + 1) and re.match(r"[가-힣]", nxt):
            ln = f"{m.group(1)}. {m.group(2)}"                    # 호 번호 + 끊긴 수(“2.2↵명이상” = “2. 2명이상”)
        mh = re.match(r"^(\d{1,2})\.(?!\d)", ln)
        if mh:
            last_ho = int(mh.group(1))
        if not appx and _APPX_HEAD.match(ln) and not _APPX_CITE.match(ln) and out:
            appx = True
        prev = out[-1] if out else ""
        tail = prev[-40:]       # 끝을 보는 검사는 꼬리만 — 이어 붙인 줄이 길어지면(표가 많은 PDF) 줄마다 전체를 훑어 제곱으로 느려졌다
        if (appx or not prev or not ln or len(out) == 1 and prev == title or _UNIT_START.match(ln)
                or _BULLET.match(ln) and not re.search(r"(?:제|제\s*\d+|\d\.?|[(（])$", tail) or re.search(r"(?:】|[가-힣)]\s>)$", tail)
                or _LINE_END.search(tail) and not re.fullmatch(r"(?:\d{1,2}|[가-하])\.", prev)
                or re.match(r"^(?:[<＜【〔\[［]?\s*부\s*칙|제\s*\d+\s*[장절관편](?:\s|$))", prev)):
            out.append(ln)
            continue
        if re.fullmatch(r"(?:\d{1,2}|[가-하])\.", prev) or re.search(r"[,，]$", tail) \
                or re.search(r"(?:개정|신설|삭제)$", tail) and re.match(r"\d", ln) \
                or re.search(r"[)）」』\]］]$", tail) and not _JOSA_HEAD.match(ln):
            out[-1] = prev + " " + ln
        else:
            out[-1] = prev + mark + ln       # mark: 낱말 사이였는지 나중에 본다(hwp5.pdf_resolve_joins)
    return out


_CIRC = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
_SC_ART = re.compile(r"^제 조(의)? ([^()]+?)\s?(\d+)(?:\s+(\d+))?\s*\(\s*([·ㆍ,]?\s*(?:[·ㆍ][^()]{1,15})?)\s*\)\s*(.*)$")
_SC_ART2 = re.compile(r"^제 조\s?(\d+)(?:\s*의\s*(\d+))?\s*\(([^()]+)\)\s*(.*)$")          # “제 조4 (인증심사 신청 접수)”
_SC_ART3 = re.compile(r"^제(\d+)조(?:의(\d+))? ([^()\s]+(?: [^()\s]+)*?)\s*\(\s*([^()]*?)\s*\)\s*(.*)$")  # “제6조 인증( 심사팀 구성)”
_SC_CH = re.compile(r"^제 장 (.+?)\s*(\d+)$")


_SC_MID_ART = re.compile(r"(?<![ \t])[ \t]*(제 조(?:의)? [^()\n「」｢｣]{1,25}?\d+(?:\s+\d+)?\s*\(\s*[·ㆍ,]?\s*(?:[·ㆍ][^()\n]{1,15})?\s*\))")
_SC_MID_CH = re.compile(r"(?<=\S)[ \t]*(?=제 장 \S[^\n]{0,30}?\d+(?:\n|제 조))")


def _sc_split(text: str) -> str:
    """줄 가운데 끼인 흐트러진 장·조 머리(“…한다 .②제 장 감사부서3제 조 감사부서 등11 ( ) 관장은”)를 제 줄로 뗀다."""
    t = _SC_MID_CH.sub("\n", text or "")
    return _SC_MID_ART.sub(lambda m: "\n" + m.group(1), t)


def pdf_scrambled(text: str) -> bool:
    """한/글에서 인쇄한 PDF 는 번호·괄호 글꼴이 줄 끝으로 밀려 “제 조 목적1 ( )”처럼 뽑힌다(제1조(목적)).
    일부 조만 흐트러진 글도 있다(국립농업박물관 「감사규정」: 제1조·제4조·제6조… 만 — 제1조가 사라졌다)."""
    t = _sc_split(text)
    bad = len(re.findall(r"^제 조(?:의)? [^()]+?\d+(?:\s+\d+)?\s*\(\s*[·ㆍ,]?\s*(?:[·ㆍ][^()]{1,15})?\s*\)", t, re.M))
    good = len(re.findall(r"^제\s*\d+\s*조(?:\s*의\s*\d+)?\s*\(", t, re.M))
    return bad >= 3 or (bad >= 2 and bad > good)


def pdf_unscramble(text: str) -> str:
    """pdf_scrambled 인 글의 조·장 머리와 줄 끝으로 밀린 항(①)·호(1.) 번호를 제자리로. 그 밖의 글은 그대로."""
    if not pdf_scrambled(text):
        return text
    out = []
    for ln in _sc_split(text).split("\n"):
        lead = ""
        m = re.search(r"\s*([" + _CIRC + r"])$", ln)              # 줄 끝의 항 번호 → 줄 머리
        if m and not ln.lstrip().startswith(m.group(1)):
            lead, ln = m.group(1), ln[:m.start()].rstrip()
        a = _SC_ART.match(ln)
        if a:
            br = f"의{a.group(4)}" if a.group(1) and a.group(4) else ""
            rest = a.group(6).strip()
            tail = re.sub(r"\s+", "", a.group(5) or "")      # “통보25 ( ㆍ조치)” → 통보ㆍ조치
            ln = f"제{a.group(3)}조{br}({a.group(2).strip()}{tail if len(tail) > 1 else ''})" + (" " + lead if lead else "") + (" " + rest if rest else "")
            out.append(ln)
            continue
        a = _SC_ART2.match(ln) or _SC_ART3.match(ln)
        if a:
            if a.re is _SC_ART2:
                no, br, title, rest = a.group(1), a.group(2), a.group(3).strip(), a.group(4).strip()
            else:
                no, br, title, rest = a.group(1), a.group(2), f"{a.group(3)} {a.group(4)}".strip(), a.group(5).strip()
            ln = f"제{no}조" + (f"의{br}" if br else "") + f"({title})" + (" " + lead if lead else "") + (" " + rest if rest else "")
            out.append(ln)
            continue
        c = _SC_CH.match(ln)
        if c:
            t = c.group(1).strip()
            if all(len(w) == 1 for w in t.split()):           # 글자마다 띄운 장 제목(“총 칙”) → 붙여 쓴다
                t = t.replace(" ", "")
            out.append(f"제{c.group(2)}장 {t}")
            continue
        h = re.match(r"^(.*\S)\s+(\d{1,2})\.$", ln)          # 줄 끝의 호 번호(“인력 현황 1.”) → 줄 머리
        if h and not lead and not re.search(r"\d\.\s*\d", ln[-6:]):
            ln = f"{h.group(2)}. {h.group(1)}"
        out.append((lead + " " + ln) if lead else ln)
    return "\n".join(out)


_TOC_ART = re.compile(r"^\s*(?:[^\n제]{0,60}?\d{2,5}-\d{1,3}\s*)?제\s*\d+\s*조(?:\s*의\s*\d+)?(?!\s*[(（])\s*\S")   # 괄호 없는 조 머리(목차 줄 — 앞에 쪽머리 '인사고충처리규정618-1'·'618-4'가 붙기도)
_TOC_HEAD = re.compile(r"^\s*(?:제\s*\d+\s*[장절관편](?:\s*의\s*\d+)?|부\s*칙\s*$)")


_TOC_IN = re.compile(r"제\s*\d+\s*조(?:\s*의\s*\d+)?(?!\s*[(（제에의를을와과및])")


def pdf_join_spaced_title(text: str) -> str:
    """제목을 글자마다 띄워 찍은 PDF(“차 량 관 리 규 정”)는 본문의 같은 낱말까지 갈라져 뽑힌다(“차 량 관 리 담당”) — 붙여 쓴다."""
    first = next((ln.strip() for ln in (text or "").split("\n") if ln.strip()), "")
    if not re.fullmatch(r"[가-힣](?: [가-힣]){3,29}", first):
        return text
    t = first.replace(" ", "")
    for n in range(len(t), 2, -1):
        for i in range(len(t) - n + 1):
            text = text.replace(" ".join(t[i:i + n]), t[i:i + n])
    return text


def pdf_drop_toc(text: str) -> str:
    """PDF 공시본 맨 앞의 목차를 뗀다 — '제1조 목적제2조 여비의종류 …', '제9조 삭제', '제2장 국내여비', '부칙'.
    본문 첫 조문(줄 머리 '제1조(')보다 앞에 괄호 없는 조 머리 줄이 둘 이상일 때만 목차로 본다.
    목차를 남기면 변환기가 목차 줄을 조문으로, 목차 끝의 '부칙'을 부칙 머리로 잡아 본문 전체가 부칙이 된다."""
    m = re.search(r"(?m)^[ \t]*제\s*1\s*조\s*[(（【〔\[]", text or "")   # 본문 제1조 — '제1조【목적】'도(부칙 '제1조(시행일)'을 본문 첫 조로 잡지 않게)
    if not m:
        return text
    head = text[:m.start()].split("\n")
    glued = [list(_TOC_IN.finditer(ln)) for ln in head]              # 제목 뒤에 목차가 통째로 붙은 줄(“이사회규정제1 조 목적 제2 조 적용범위…”)
    if any(len(x) >= 3 for x in glued):
        keep = []
        for ln, hits in zip(head[:-1], glued):
            ln = ln[:hits[0].start()].strip() if len(hits) >= 3 or hits and keep and len(ln) < 80 else ln
            flat = re.sub(r"\s+", "", ln)
            if hits and (not flat or any(flat == re.sub(r"\s+", "", x) for x in keep)) or _TOC_ART.match(ln) or _TOC_HEAD.match(ln):
                continue
            keep.append(ln)
        return "\n".join(keep + [head[-1]]) + text[m.start():]
    if sum(len(re.findall(r"제\s*\d+\s*조", ln)) for ln in head if _TOC_ART.match(ln)) < 2:   # 목차 조 머리가 둘 이상(한 줄에 몰려 있어도)
        return text
    keep = [ln for ln in head[:-1] if not (_TOC_ART.match(ln) or _TOC_HEAD.match(ln))]
    return "\n".join(keep + [head[-1]]) + text[m.start():]


_TOC_MARK = re.compile(r"^\s*목\s*차\s*$")
_TOC_LINE = re.compile(r"^\s*(?:$|제\s*\d+\s*[장절관편](?:\s*의\s*\d+)?(?:\s+\S[^\n]{0,40})?\s*$"
                       r"|제\s*\d+\s*조?(?:\s*의\s*\d+|\d+)?\s*(?:[(（][^)）\n]{0,60}[)）]|삭\s*제\s*(?:[(（<〈][^\n]{0,30})?)\s*$|부\s*칙\s*$|주무\s*부서\s*[:：].*$|☞.*$)")
_TOC_ART_ONLY = re.compile(r"^\s*제\s*\d+\s*조")


def _toc_art_no(ln: str) -> str:
    m = re.match(r"^\s*제\s*(\d+)\s*조(?:\s*의\s*(\d+))?", ln or "")
    return f"{m.group(1)}-{m.group(2) or ''}" if m else ""


def drop_toc_block(text: str) -> str:
    """맨 앞 '목 차' 아래 조 머리만 늘어선 목차('제1조(목적)', '제1장 총칙', '부칙', '주무부서 : …', '☞목록으로')를 뗀다.
    한/글 공시본(운영: 우체국시설관리단 「여비지급 세칙」)은 목차 조 머리를 조문으로 잡아 화면이 목차만 보인다.
    조 머리가 셋 이상 이어질 때만 목차로 본다."""
    lines = (text or "").split("\n")
    for i, ln in enumerate(lines[:60]):
        if _TOC_MARK.match(ln):
            break
    else:
        return text
    j, arts, seen, rep = i + 1, 0, set(), False
    while j < len(lines) and _TOC_LINE.match(lines[j]):
        no = _toc_art_no(lines[j])
        if no and no in seen:                            # 같은 조 번호가 다시 나오면 본문이 시작된 것
            rep = True
            break
        if no:
            seen.add(no)
        arts += bool(no)
        j += 1
    if not rep and j < len(lines) and j > i + 1 and lines[j].strip() and _TOC_ART_ONLY.match(lines[j - 1]):
        j -= 1                                           # 다음 줄에 본문 글이 이어지는 조 머리 — 본문 첫 조다
    while j > i + 1 and re.match(r"^\s*(?:$|제\s*\d+\s*[장절관편])", lines[j - 1]):   # 본문 첫 장 머리는 남긴다
        j -= 1
    if arts < 3:
        return text
    return "\n".join(lines[:i] + lines[j:])


def html_drop_toc(html: str) -> str:
    """drop_toc_block 의 화면(html) 판 — '<p>목 차</p>' 뒤 조 머리만 있는 제목 줄들을 뗀다."""
    m = re.search(r"<p>\s*목\s*차\s*</p>\s*", html or "")
    if not m:
        return html
    blk = re.compile(r"(?:<p class=\"blank\"></p>|<h[234][^>]*>([^<]*)</h[234]>|<p>([^<]*)</p>)\s*")
    j, arts, last_chap, seen, last_art = m.end(), 0, None, set(), None
    while True:
        b = blk.match(html, j)
        if not b:
            break
        inner = b.group(1) if b.group(1) is not None else (b.group(2) or "")
        inner = re.sub(r"&[a-z]+;|&#\d+;", " ", inner)
        if not _TOC_LINE.match(inner):
            if last_art is not None and inner.strip():   # 다음 줄에 본문 글이 이어지는 조 머리 — 본문 첫 조다
                j = last_art
            break
        no = _toc_art_no(inner)
        if no and no in seen:                            # 같은 조 번호가 다시 나오면 본문이 시작된 것
            break
        if no:
            seen.add(no)
        last_art = j if no else None
        arts += bool(no)
        if re.match(r"^\s*제\s*\d+\s*[장절관편]", inner):
            last_chap = last_chap if last_chap is not None else j
        else:
            last_chap = None
        j = b.end()
    if last_chap is not None:                            # 본문 첫 장 머리는 남긴다
        j = last_chap
    if arts < 3:
        return html
    return html[:m.start()] + html[j:]


_HEAD_ONLY = re.compile(r"^\s*(?:제\s*\d+\s*조(?:\s*의\s*\d+)?\s*[(（][^)）\n]{0,60}[)）]|제\s*\d+\s*[장절관편].{0,40}|부\s*칙.{0,20})\s*$")


def toc_only(text: str) -> bool:
    """조 제목('제1조(목적)')만 늘어서고 본문 줄이 거의 없으면 True — 제목 다음 줄에 본문이 오는 형식은 본문이 있다."""
    lines = [ln for ln in (text or "").split("\n") if ln.strip()]
    heads = sum(1 for ln in lines if re.match(r"^\s*제\s*\d+\s*조", ln) and _HEAD_ONLY.match(ln))
    body = sum(1 for ln in lines if not _HEAD_ONLY.match(ln) and len(re.findall(r"[가-힣]", ln)) >= 12)
    return heads >= 5 and body < heads * 0.3


def src_warn(text: str) -> str:
    """원본 파일 자체 문제로 본문이 제대로 안 보일 때 화면에 띄울 알림 → '' 이면 문제 없음.
    (원본 문제는 고치려 들지 않고 알리기만 한다 — 스캔본·조 제목만 있는 파일·깨진 글자)"""
    t = (text or "").strip()
    if not t:
        return "원본 파일에서 본문을 읽지 못했습니다(스캔본 등). 원본 파일로 확인하세요."
    if toc_only(t):
        return "원본 파일에 조문 제목만 있어 본문이 보이지 않습니다. 원본 파일로 확인하세요."
    body = re.sub(r"\s+", "", t)
    if len(body) >= 300 and len(re.findall(r"[가-힣]", body)) < len(body) * 0.2:
        return "원본 파일의 글자가 깨져 일부가 제대로 보이지 않을 수 있습니다. 원본 파일로 확인하세요."
    if not re.search(r"제\s*\d+\s*조", t) and (len(re.findall(r"(?m)^[ \t]*[ㆍ·・][ㆍ·・ \t]*$", t)) >= 3
                                               or len(re.findall(r"제 [조장호](?=\s|$)", t)) >= 2):
        return "원본 PDF에서 조문 글자를 읽지 못해 표·서식 일부만 보입니다. 원본 파일로 확인하세요."
    nless = len(_NUMLESS_REF.findall(t))
    if nless >= 3 and nless * 1000 >= len(t) * 0.5:
        return "원본 PDF의 조·항 번호와 숫자가 제자리에서 빠져 일부 문장이 뒤섞여 보입니다. 원본 파일로 확인하세요."
    return ""


_NUMLESS_REF = re.compile(r"제 조(?:의\s*\d*)?\s")      # 번호가 빠진 “제 조” — 숫자를 줄 끝으로 따로 뽑는 PDF(한국산업은행 인사세칙)


def pdf_has_joined_running_head(text: str, title: str) -> bool:
    """과거 추출 글에 반복된 '제목605-쪽' 흔적이 있는지 확인한다. 숫자는 추정하여 제거하지 않는다."""
    name = re.sub(r"^\s*\d{2,5}\s*\.\s*", "", title or "")
    name = re.sub(r"\s+", "", name)
    if len(name) < 3 or not text:
        return False
    pat = r"[ \t]*".join(map(re.escape, name)) + r"[ \t]*(\d{2,5})[ \t]*[-–][ \t]*\d"
    codes = set()
    for m in re.finditer(pat, text):
        if m.group(1) in codes:
            return True
        codes.add(m.group(1))
    return False


def pdf_drop_running_heads(text: str, title: str) -> str:
    """'611. 여비규정' 같은 번호 붙은 규정의 PDF 쪽머리·쪽번호('여비규정611-4', '611-7')를 지운다.
    쪽머리가 문장 한가운데 끼어 '지여비규정611-7급한다'처럼 본문을 끊는다."""
    m = re.match(r"^\s*(\d{2,5})\s*\.\s*(\S.*)$", title or "")
    if not m or not text:
        return text
    num, name = m.group(1), re.sub(r"\s+", "", m.group(2))
    t = re.sub(r"[ \t]*".join(map(re.escape, name)) + r"[ \t]*" + num + r"[ \t]*-[ \t]*\d{1,3}(?!\d)", "", text)
    if len(num) < 3:                                     # '10. 인사규정' — '별표 10-1'·'제10-2호'를 지우지 않게 줄 하나를 다 차지한 쪽번호만
        return re.sub(r"(?m)^[ \t]*" + num + r"[ \t]*-[ \t]*\d{1,3}[ \t]*$\n?", "", t)
    return re.sub(r"(?<![\d\-.])" + num + r"-\d{1,3}(?![\d\-])", "", t)


# '제2023-15호'(개정 번호)는 꼬리말이 아니다 — 앞이 '제'거나 뒤가 '…호'면 빼고 본다
_FOOT_ANY = re.compile(r"([가-힣]{1,8})(?<!제)(\d{4})[ \t]*[-–][ \t]*(?=\d)(?!\d{1,4}\s*호)")


_RT_DATE = r"[’‘']?\d{2,4}\s?\.\s?\d{1,2}\s?\.\s?(?:3[01]|[12]\d|0?[1-9])\s?\.?"
_RT_FIRST = re.compile(r"제\s?정\s?" + _RT_DATE + r"\s*$")
_RT_ROW = re.compile(r"^\s*(?:[(（][^()（）\n]{1,14}[)）]\s?)?(?:제\s?\d{1,3}\s?차\s?)?(?:전부|일부|전문)?\s?개\s?정\s?" + _RT_DATE)


def pdf_lift_revtable(text: str, title: str = "") -> str:
    """첫 쪽 옆 단의 개정 연혁표(“제 정 1972.11. 1.↵제8차개정 1993. 4.10.↵…”)가 조문 한가운데 끼어 뽑힌 것을
    본문 앞으로 옮기고, 갈라진 앞뒤 글을 잇는다. 연혁 줄이 둘 이상 이어질 때만."""
    m1 = re.search(r"(?m)^[ \t]*제\s*1\s*조\s*[(（]", text or "")
    if not m1:
        return text
    head, lines = text[:m1.start()], text[m1.start():].split("\n")
    name = re.sub(r"[^가-힣A-Za-z0-9]", "", re.sub(r"^\s*\d{1,4}\s*\.\s*", "", title or ""))
    for i, ln in enumerate(lines[:400]):
        if re.match(r"^\s*[\[［<〔]?\s*부\s*칙", ln):
            break
        m = _RT_FIRST.search(ln)
        if not m:
            continue
        j = i + 1
        while j < len(lines) and (d := _RT_ROW.match(lines[j])):
            j += 1
            if lines[j - 1][d.end():].strip():
                break
        if j - i < 3:
            continue
        before = ln[:m.start()].rstrip()
        if name:                                                     # 연혁표 위의 규정 이름(“…규정｣이사회 규정”)도 표의 것이다
            before = re.sub(r"[^가-힣A-Za-z0-9\n]?\s*".join(map(re.escape, name)) + r"\s*$", "", before).rstrip()
        before = re.sub(r"[(（]\s*(?:타\s*규정|전부|일부)\s*개정\s*[)）]\s*$", "", before).rstrip()
        last = lines[j - 1]
        tail = last[_RT_ROW.match(last).end():].strip()
        rows = [ln[m.start():].strip()] + [x.strip() for x in lines[i + 1:j - 1]] + [last[:_RT_ROW.match(last).end()].strip()]
        rest = ([tail] if tail else []) + lines[j:]
        k = next((x for x, t in enumerate(rest) if t.strip()), None)
        cutdate = k is not None and re.search(r"\d\.$", before) and re.match(r"\d{1,2}\.?\s?[>＞)）,]", rest[k].strip())     # “<개정 2023.7.” + “25.>”
        if before and k is not None and (cutdate or not _LINE_END.search(before[-40:]) and not _UNIT_START.match(rest[k].strip())):
            import hwp5
            before, rest = before + (" " if hwp5._WORD_END.search(before[-12:]) else "") + rest[k].strip(), rest[k + 1:]
        return head.rstrip("\n") + "\n" + "\n".join(rows) + "\n" + "\n".join(lines[:i] + ([before] if before else []) + rest)
    return text


def pdf_tidy(text: str, title: str = "") -> str:
    """PDF 에서 뽑은 본문 다듬기 — 변환할 때와 예전에 변환해 둔 것을 불러올 때 같은 길로(다시 돌려도 그대로)."""
    text = pdf_drop_running_heads(pdf_drop_toc(pdf_join_spaced_title(text)), title)
    text = pdf_join_spaced_title(pdf_drop_roman_foot(pdf_drop_running_foot(text), title))     # 쪽마다 찍힌 “(회계규정)”을 떼면 제목 줄이 맨 앞에 온다
    text = pdf_drop_inline_name(text, title)
    return pdf_fix_lines(pdf_lift_revtable(text, title))


def pdf_drop_inline_name(text: str, title: str = "") -> str:
    """쪽 끝의 규정 이름이 문장 속에 이어 붙은 것(“청원휴가를 줄(복무규정) 수 있다”)을 지운다.
    이름 뒤가 바로 조사이면(“이 규정(복무규정)을”) 본문이 적은 말이라 둔다."""
    t = re.sub(r"\s+", "", re.sub(r"^\s*\d+\s*\.\s*", "", title or ""))
    if len(t) < 3 or not text:
        return text
    pat = re.compile(r"(?<=\S)[ \t]*[(（][ \t]*" + r"[ \t]*".join(map(re.escape, t)) + r"[ \t]*[)）](?:[ \t]+-[ \t]*\d{1,3}[ \t]*-[ \t]*(?:(?=\n|$)|(?P<n2>\S))|[ \t]+(?P<nx>\S))")
    if not pat.search(text):
        return text
    import hwp5

    def join(m):
        nx, before = m.group("nx") or m.group("n2"), text[max(0, m.start() - 12):m.start()]
        if not nx:
            return ""
        glue = re.search(r"[가-힣]$", before) and re.match(r"[가-힣]", nx) and not hwp5._WORD_END.search(before) and not re.match(r"수\s*(?:있|없)", text[m.end() - 1:m.end() + 4])
        return ("" if glue else " ") + nx
    return pat.sub(join, text)


def pdf_drop_running_foot(text: str) -> str:
    """분류 번호 쪽 꼬리말(“인사0100 - 11”)이 이어 붙은 본문에서 꼬리말을 지운다(예전에 변환해 둔 글도).
    “…시행시인사0300-2인사담당부서장이” → “…시행시인사담당부서장이”, “인사0100 - 81. 제1항” → “1. 제1항”(8쪽).
    같은 분류 번호가 두 번 이상 나오거나 한 줄을 다 차지할 때만 꼬리말로 본다. 쪽 번호는 앞 쪽 번호 다음 수로 가른다."""
    if not text or not _FOOT_ANY.search(text):
        return text
    groups: dict = {}
    for m in _FOOT_ANY.finditer(text):
        groups.setdefault(m.group(2), []).append(m.group(1))
    codes = []
    for num, ks in groups.items():
        suf = ks[0]
        for k in ks[1:]:                                             # 앞 글자가 붙어 들어온 것(“1인인사0100”)까지 — 공통 꼬리
            n = 0
            while n < min(len(suf), len(k)) and suf[-1 - n] == k[-1 - n]:
                n += 1
            suf = suf[len(suf) - n:]
        if not suf:
            continue
        code = suf + num
        solo = re.search(r"(?m)^[ \t]*" + re.escape(code) + r"[ \t]*[-–][ \t]*\d{1,3}[ \t]*$", text)
        if re.fullmatch(r"(?:19|20)\d{2}", num) and not solo:      # “개정2019-12-31”·“계획2024-2028”은 쪽 꼬리말이 아니다
            continue
        if len(ks) >= 2 or solo:
            codes.append(code)
    for code in codes:
        text = re.sub(r"(?m)^[ \t]*" + re.escape(code) + r"[ \t]*[-–][ \t]*\d{1,3}[ \t]*(?:\n|$)", "", text)   # 한 줄짜리는 줄째
        last = [0]

        def cut(m, last=last):
            d = m.group(1)
            ks = range(1, min(3, len(d)) + 1)
            k = next((k for k in ks if last[0] < int(d[:k]) <= last[0] + 3), None)   # 앞 쪽 다음(3쪽 건너뜀까지)
            if k is None:
                k = next((k for k in ks if int(d[:k]) > last[0]), min(3, len(d)))      # 아니면 앞 쪽보다 큰 가장 짧은 수
            last[0] = int(d[:k])
            return d[k:]
        text = re.sub(re.escape(code) + r"[ \t]*[-–][ \t]*(\d+)", cut, text)
    return re.sub(r"[ \t]+\n", "\n", re.sub(r"\n{3,}", "\n\n", text))


# ── 줄 폭에서 끊긴 문장 끝·풀린 원문자·붙은 호목 ─────────────────────────────────
_DA_STRONG = "없있였았었했않됐겠렸졌겼왔갔섰봤났니"          # 이 글자 뒤의 줄바꿈 “다.”는 언제나 문장 끝이다(“…할 수 없↵다.”)
_DA_VERB = _DA_STRONG + "한된는같른진친킨린난든인운은단준둔간온쓴높크하본눈"   # 앞에 ‘나.’ 목이 없을 때만 문장 끝으로 본다(“나. 권한↵다. 책임”과 가른다)
_MOK_SEQ = "가나다라마바사아자차카타파하"
_NOT_ITEM = re.compile(r"(?:제|표|호|지|항|조|서식|법률|규칙|고시|훈령|예규)$")


_ROMAN_FOOT = re.compile(r"([Ⅰ-Ⅻ]+[ \t]?-[ \t]?\d{1,3})[ \t]?-[ \t]?\d{1,3}[ \t]?-")      # “Ⅸ-3 - 2 -”(편-번호-쪽)


def pdf_drop_roman_foot(text: str, title: str = "") -> str:
    """내규집 쪽 꼬리말(“임직원행동강령Ⅸ-3 - 2 -”)을 지운다 — 문장 한가운데 끼어들어 호·목을 가르던 것.
    같은 편 번호가 두 번 이상 나올 때만 꼬리말로 본다. 줄째 지운 자리에서 끊긴 문장은 다시 잇는다(별표부터는 잇지 않는다)."""
    seen: dict = {}
    for m in _ROMAN_FOOT.finditer(text or ""):
        k = re.sub(r"\s", "", m.group(1))
        seen[k] = seen.get(k, 0) + 1
    keys = {k for k, v in seen.items() if v >= 2}
    t = re.sub(r"\s+", "", title or "")
    # “(인사규정)”처럼 쪽마다 줄 끝에 찍힌 규정 이름 — 세 번 이상일 때만
    paren = re.compile(r"[(（]" + r"[ \t]*".join(map(re.escape, t)) + r"[)）][ \t]*$") if len(t) >= 3 else None
    if paren and len(re.findall(paren.pattern, text or "", re.M)) < 3:
        paren = None
    if not keys and not paren:
        return text
    name = (r"(?:" + r"[ \t]*".join(c if re.match(r"[가-힣A-Za-z0-9]", c) else r"[^\w\n]?" for c in t) + r"[ \t]*)?") if t else ""
    pat = re.compile(name + _ROMAN_FOOT.pattern)
    out, cut, appx, body = [], False, False, False
    for ln in text.split("\n"):
        new = pat.sub(lambda m: "" if re.sub(r"\s", "", m.group(1)) in keys else m.group(0), ln) if keys else ln
        tailcut = bool(paren and paren.search(new))
        if tailcut:
            new = paren.sub("", new).rstrip()
        if new != ln and not new.strip():
            cut = True
            continue
        s = new.strip()
        appx = appx or bool(_APPX_HEAD.match(s) and not _APPX_CITE.match(s) and len(out) > 3)
        body = body or bool(re.match(r"제\s*1\s*조", s))              # 앞머리(담당 부서·개정 이력)는 잇지 않는다
        prev = out[-1].rstrip() if out else ""
        if cut and body and not appx and s and prev and len(prev) > 15 and not _LINE_END.search(prev[-40:]) and not _UNIT_START.match(s) \
                and not re.match(r"(?:제\s*\d+\s*조|부\s*칙)", s):
            import hwp5
            out[-1] = prev + (" " if hwp5._WORD_END.search(prev[-12:]) else "") + s
        else:
            out.append(new)
        cut = tailcut
    return "\n".join(out)


def pdf_fix_lines(text: str) -> str:
    """PDF 에서 뽑은 본문의 줄 모양을 고친다(다시 돌려도 그대로, 별표·별지부터는 손대지 않는다).
    · “…전보할 수 없↵다. 다만,” → 한 줄로 — ‘다.’가 다목으로 읽혀 문장이 갈라지던 것
    · “◯1 담당관은” → “① 담당관은”(원 글자와 숫자가 따로 뽑힌 항 번호)
    · “1. …사고2.100만원…↵3. …” → 2호를 제 줄로(앞뒤 번호가 이어질 때만), 목(“…것나.세칙…↵다. …”)도 같다"""
    if not text:
        return text
    lines = re.sub(r"(?m)^([ \t]*)[◯〇][ \t]?(\d{1,2})(?![\d.])[ \t]*(?=[가-힣「“(])",
                   lambda m: m.group(1) + (_CIRC[int(m.group(2)) - 1] + " " if 1 <= int(m.group(2)) <= 20 else m.group(0).strip()), text)
    lines = re.sub(r"◯(\d{1,2})(?![\d.])", lambda m: _CIRC[int(m.group(1)) - 1] if 1 <= int(m.group(1)) <= 20 else m.group(0), lines).split("\n")
    out, mok, ho = [], "", 0
    n = len(lines)
    for i, ln in enumerate(lines):
        s = ln.strip()
        if _APPX_HEAD.match(s) and not _APPX_CITE.match(s) and i > 3:
            out.extend(lines[i:])
            break
        prev = out[-1].rstrip() if out else ""
        if re.match(r"다\.(?!\d)", s) and prev and prev[-1] in _DA_VERB and not re.fullmatch(r"[가-하]\.", prev):
            if prev[-1] in _DA_STRONG or mok != "나" and not re.search(r"나\.", prev):
                out[-1] = prev + s
                continue
        m = re.match(r"([가-하])\.\s", s + " ")
        if m and m.group(1) in _MOK_SEQ:
            mok = m.group(1)
        elif re.match(r"(?:제\s*\d+\s*조|[①-⑳]|\d{1,2}\.)", s):
            mok = ""
        for part in [q for p in _split_items(ln, lines[i + 1].strip() if i + 1 < n else "") for q in _split_mok(p)]:
            m = re.match(r"\s*(\d{1,2})\.(?=(\d{1,5}\s?[가-힣])?)", part)
            if m and m.group(2) and int(m.group(1)) == ho + 1:
                part = part[:m.end()] + " " + part[m.end():]      # “2.100만원 이상” → “2. 100만원 이상”(소수로 읽히지 않게)
            if m and (not m.group(2) or part[m.end():m.end() + 1] == " "):
                ho = int(m.group(1))
            elif re.match(r"\s*(?:제\s*\d+\s*조|[①-⑳])", part):
                ho = 0
            out.append(part)
    return "\n".join(out)


def _split_mok(ln: str) -> list:
    """한 줄에 붙은 목을 가른다 — 줄 머리 목(“가. …단체나.감독…”)에서 이어지는 것, 호 끝에 붙은 “가.”는 “나.”까지 있을 때만.
    “…한다. 다만”의 ‘다.’는 앞 글자로 가려 목으로 보지 않는다."""
    mk, ho = re.match(r"\s*([가-하])\.", ln), re.match(r"\s*\d{1,2}\.", ln)
    if mk and mk.group(1) in _MOK_SEQ:
        k, base = _MOK_SEQ.index(mk.group(1)) + 1, mk.end()
    elif ho:
        k, base = 0, ho.end()
    else:
        return [ln]
    cuts, start = [], k
    while k < len(_MOK_SEQ):
        h = None
        for x in re.finditer(r"(?<=[가-힣)>」｣”])\s?" + _MOK_SEQ[k] + r"\.(?=\s?[가-힣「｢“(\d])", ln[base:]):
            at = base + x.start() + len(x.group(0)) - 2
            if _MOK_SEQ[k] == "다" and (ln[:at].rstrip()[-1:] in _DA_VERB or re.match(r"다\.\s?(?:다만|단,)", ln[at:])):
                continue
            h = at
            break
        if h is None:
            break
        cuts.append(h)
        base, k = h + 2, k + 1
    if not cuts or ho and start == 0 and len(cuts) < 2:
        return [ln]
    pts = [0] + cuts + [len(ln)]
    return [ln[a:b].strip() for a, b in zip(pts, pts[1:])]


def _split_items(ln: str, nxt: str) -> list:
    """한 줄에 붙은 호·목을 가른다 — 줄 머리 번호에서 시작해 차례대로 이어지고, 다음 줄 머리가 그다음 번호일 때만."""
    m = re.match(r"\s*(\d{1,2})\.(?!\d)|\s*(\d{1,2})\.(?=\d{1,4}[가-힣])", ln)
    mk = None if m else re.match(r"\s*([가-하])\.", ln)
    if m:
        cur, tail = int(m.group(1) or m.group(2)), re.match(r"(\d{1,2})\.", nxt)
        end = int(tail.group(1)) if tail else 0
        head = lambda k: re.compile(r"(?<=[가-힣)>」｣”])\s?" + str(k) + r"\.(?=\s?(?:\d{1,5}\s?)?[가-힣「｢“(])")      # noqa: E731
    elif mk and mk.group(1) in _MOK_SEQ:
        cur, tail = _MOK_SEQ.index(mk.group(1)), re.match(r"([가-하])\.", nxt)
        end = _MOK_SEQ.find(tail.group(1)) if tail else 0
        head = lambda k: re.compile(r"(?<=[가-힣)>」｣”])\s?" + _MOK_SEQ[k] + r"\.(?=\s?[가-힣「｢“(])")                 # noqa: E731
    else:
        return [ln]
    if not cur + 1 < end <= cur + 6:                      # 다음 줄이 바로 다음 번호면 빠진 것이 없다
        return [ln]
    out, rest, base = [], ln, m.end() if m else mk.end()
    for k in range(cur + 1, end):
        h = next((x for x in head(k).finditer(rest, base) if not _NOT_ITEM.search(rest[:x.start()])), None)
        if not h:
            return [ln]                                   # 하나라도 못 찾으면 그대로 둔다
        out.append(rest[:h.start()].rstrip())
        rest, base = rest[h.start():].lstrip(), len(str(k)) + 1 if m else 2
    return out + [rest]


def _zip_name(i) -> str:
    """zip 안 파일 이름 — 한국어 이름은 흔히 CP949 로 적혀 있어 UTF-8 표시가 없으면 다시 읽는다."""
    n = i.filename
    if not i.flag_bits & 0x800:
        try:
            n = n.encode("cp437").decode("cp949")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return os.path.basename(n)


# 글꼴 전용 기호(유니코드 사용자 영역) → 일반 기호. 그대로 두면 화면·문서에서 빈 네모로 보인다.
#  · F0xx: Wingdings·Symbol 글머리표  · E03x~E0Fx: 한글 수식 숫자  · F0xxx(15면): 한글 전용 기호 — 실제 공시본의 앞뒤 글로 뜻을 확인한 것만
_SYM = {0xF000: "", 0xF046: "☞", 0xF06D: "❍", 0xF06E: "■", 0xF06F: "□", 0xF070: "□", 0xF071: "❑", 0xF075: "◆", 0xF076: "❖",
        0xF09E: "·", 0xF09F: "•", 0xF0A0: "·", 0xF0A7: "▪", 0xF0A8: "□", 0xF0B7: "•", 0xF0D8: "➢", 0xF0DF: "←", 0xF0E0: "→",
        0xF0E1: "↑", 0xF0E2: "↓", 0xF0E8: "➔", 0xF0F0: "⇨", 0xF0FC: "✔", 0xF0FE: "☑", 0xF85E: "·",
        **{0xF081 + k: chr(0x2460 + k) for k in range(10)}, **{0xF08C + k: chr(0x2776 + k) for k in range(10)},
        **{0xE034 + k: str(k + 1) for k in range(9)}, 0xE03D: "0", 0xE044: "(", 0xE045: ")", 0xE053: ".", 0xE054: "/", 0xE06D: "[",
        0xE0EC: "h", 0xE0F6: "r",
        **{0xF02B1 + k: chr(0x2776 + k) for k in range(10)},      # 네모 숫자 — ①은 항으로 읽히므로 ❶로
        0xF0099: "㊞", 0xF00E1: "㊞", 0xF012B: "㊞", 0xF01C7: "☑", 0xF02EB: "▪", 0xF02ED: "▪", 0xF02EE: "▪", 0xF02FC: "▸",
        0xF03A0: "", 0xF03DA: "▪", 0xF0852: "“", 0xF0853: "”",
        0xF0806: "┌", 0xF0808: "┐", 0xF080C: "└", 0xF080E: "┘", 0xF080F: "─", 0xF0810: "│", 0xF081A: "─", 0xF0832: "─",
        # 모양만 다른 낫표(｢｣·⸢⸥·⌜⌟·⸀⸥) — 「」로 모아야 법령·내규 인용이 끊기지 않는다
        0xFF62: "「", 0xFF63: "」", 0x2E22: "「", 0x2E25: "」", 0x2E00: "「", 0x231C: "「", 0x231F: "」"}
_SYM_RE = re.compile("[" + "".join(map(chr, _SYM)) + "]")


def plain_symbols(s: str) -> str:
    """글꼴 전용 기호를 일반 기호로(본문·화면 HTML 모두). 바꿀 것이 없으면 그대로."""
    return s.translate(_SYM) if s and _SYM_RE.search(s) else s


def _name_ymd(name: str) -> tuple:
    """파일 이름의 날짜(뒤에 적힌 것) → (년, 월, 일), 없으면 ()."""
    n = os.path.splitext(unicodedata.normalize("NFC", name or ""))[0]
    got = re.findall(r"((?:19|20)\d{2})\s*(?:년도?|[.\-_])\s*(\d{1,2})\s*(?:월|[.\-_])\s*(\d{1,2})|(?<!\d)((?:19|20)\d{2})(\d{2})(\d{2})(?!\d)", n)
    for g in reversed(got):
        y, m, d = (int(x) for x in (g[:3] if g[0] else g[3:]))
        if 1 <= m <= 12 and 1 <= d <= 31:
            return y, m, d
    return ()


def _zip_versions(infos: list) -> list:
    """묶음 안의 본문 파일이 한 규정의 여러 판이면 [(날짜, 파일)…] 최근 것부터, 아니면 [].
    이름에서 괄호·날짜를 뺀 나머지가 가장 큰 파일과 같고 날짜가 적힌 파일만 판으로 본다(묶음에 든 다른 규정은 섞지 않는다)."""
    if not infos:
        return []

    def stem(i):
        n = os.path.splitext(unicodedata.normalize("NFC", _zip_name(i)))[0]
        n = re.sub(r"[(（\[][^()（）\[\]]*[)）\]]|(?:19|20)\d{2}\s*(?:년도?|[.\-_])?\s*\d{1,2}\s*(?:월|[.\-_])?\s*\d{1,2}\s*일?|(?:일부|전부|전문)?\s*(?:개정|제정|시행|변경)", "", n)
        return re.sub(r"[\s._\-]+", "", n)
    big = max(infos, key=lambda i: i.file_size)
    if not _name_ymd(_zip_name(big)):
        return []
    got = [(_name_ymd(_zip_name(i)), i) for i in infos if stem(i) == stem(big)]
    got = [g for g in got if g[0]]
    return sorted(got, key=lambda g: (g[0], g[1].file_size), reverse=True) if len(got) > 1 else []


def zip_older(name: str, raw: bytes) -> list:
    """묶음에 함께 든 이전 판 파일 이름(최근 것부터) — 현행본은 뺀다."""
    if _kind(name, raw) != "zip":
        return []
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            v = _zip_versions([i for i in z.infolist() if os.path.splitext(i.filename)[1].lower() in (".hwpx", ".hwp", ".docx", ".pdf")
                               and 0 < i.file_size < MAX_FILE and not _AUX_NAME.search(_zip_name(i))])
    except zipfile.BadZipFile:
        return []
    return [_zip_name(i) for _, i in v[1:]]


def unzip_rule(name: str, raw: bytes, member: str = "") -> tuple:
    """묶음(zip)이면 그 안의 본문 파일(별표·서식·신구대비표가 아닌 한/글·Word·PDF 가운데 가장 큰 것)의 (이름, 바이트), 아니면 그대로."""
    import reg_import
    if _kind(name, raw) != "zip":
        return name, raw
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            inner = [i for i in z.infolist() if os.path.splitext(i.filename)[1].lower() in (".hwpx", ".hwp", ".docx", ".pdf")
                     and 0 < i.file_size < MAX_FILE]
            if not inner:
                raise AlioError("PARSE", "묶음 파일 안에 읽을 수 있는 규정 파일이 없습니다.")
            body = [i for i in inner if not _AUX_NAME.search(_zip_name(i))]
            f = max(body or inner, key=lambda i: i.file_size)
            if member:                               # 묶음에 함께 든 이전 판 하나
                f = next((i for i in inner if _zip_name(i) == member), None)
                if f is None:
                    raise AlioError("PARSE", "묶음 파일에서 그 이전 판을 찾지 못했습니다.")
            else:
                vers = _zip_versions(body)
                f = vers[0][1] if vers else f        # 연혁을 모두 묶어 올린 기관 — 가장 큰 파일이 아니라 가장 나중 판
            return _zip_name(f), reg_import.safe_zip_read(z, f, MAX_FILE)
    except AlioError:
        raise
    except MemoryError:
        raise AlioError("BUSY", "규정 파일을 바꾸는 중 메모리가 모자랐습니다. 잠시 뒤 이어서 받습니다.")
    except (ValueError, zipfile.BadZipFile) as e:
        raise AlioError("PARSE", str(e) or "파일을 읽지 못했습니다.")
    except Exception:                            # 암호가 걸린 묶음·손상 파일
        raise AlioError("PARSE", "규정 파일이 손상되었거나 읽을 수 없는 형식입니다.")


def _pdf_join(raw: bytes, tables: list | None) -> str:
    """PDF → 줄을 이은 본문 글. tables 를 주면 표를 거기에 담고 글에는 자리 표시만 남긴다."""
    import hwp5
    t, keys = hwp5.pdf_text_ref(raw, tables=tables)
    if not t or not tables and len(re.findall(r"[가-힣]", t)) < 150 and not re.search(r"제\s*\d+\s*조", t):
        # 글자가 거의 없고 조문 머리도 없으면 그림·윤곽선 글꼴 PDF — 빈 규정으로 올리지 않는다
        raise AlioError("PARSE", "PDF에서 글자를 뽑지 못했습니다(스캔 이미지 PDF일 수 있습니다).")
    if not keys:
        return pdf_drop_toc(pdf_unscramble(pdf_reflow(t)))
    t = pdf_drop_toc(pdf_unscramble(pdf_reflow(t, JOIN_MARK)))
    return hwp5.pdf_resolve_joins(t, keys, JOIN_MARK).replace(JOIN_MARK, "")


def pdf_blocks(raw: bytes, title: str | None = None) -> list:
    """PDF → 문단·표 블록. title 을 주면 쪽머리·꼬리말도 뗀다(pdf_tidy). 다듬는 동안 표 자리를 잃으면 표 없이 글로만 읽는다."""
    try:
        import pdf_tables
    except ImportError:                          # 이 모듈 없이 엔진만 받아 간 곳(내규똑똑 동기화) — 예전처럼 글로만
        t = _pdf_join(raw, None)
        return [{"type": "p", "text": ln} for ln in (pdf_tidy(t, title) if title is not None else t).split("\n")]
    tables: list = []
    t = _pdf_join(raw, tables)
    t = pdf_tidy(t, title) if title is not None else t
    if not tables or not pdf_tables.complete(t, tables):
        t = _pdf_join(raw, None) if tables else t
        t = pdf_tidy(t, title) if tables and title is not None else t
        tables = []
    return pdf_tables.blocks(t, tables)


def _pdf_plain(raw: bytes) -> str:
    return pdf_blocks_text(pdf_blocks(raw))


def pdf_blocks_text(bs: list) -> str:
    if not any(b["type"] == "table" for b in bs):
        return re.sub(r"\n{3,}", "\n\n", "\n".join(b["text"] for b in bs)).strip()
    import pdf_tables
    return pdf_tables.to_text(bs)


def file_text(name: str, raw: bytes, depth: int = 0) -> str:
    import hwp5
    import reg_import
    k = _kind(name, raw)
    try:
        if k == "zip" and depth == 0:              # 묶음(zip): 안의 한/글·Word·PDF 가운데 본문 파일(별표·서식·신구대비표가 아닌 것) — 그중 가장 큰 것
            return file_text(*unzip_rule(name, raw), depth + 1)
        if k == "hwpx":
            return reg_import._blocks_to_text(reg_import._hwpx_blocks(raw))
        if k == "docx":
            return reg_import._blocks_to_text(reg_import._docx_blocks(raw))
        if k == "hwp":
            return hwp5.hwp_text(raw)
        if k == "pdf":
            return _pdf_plain(raw)
    except AlioError:
        raise
    except (ValueError, zipfile.BadZipFile) as e:
        raise AlioError("PARSE", str(e) or "파일을 읽지 못했습니다.")
    except (MemoryError, RecursionError):        # 큰 파일을 동시에 바꾸다 메모리가 모자란 것 — 다음에 다시 받는다(영구 실패로 두지 않음)
        raise AlioError("BUSY", "규정 파일을 바꾸는 중 메모리가 모자랐습니다. 잠시 뒤 이어서 받습니다.")
    except Exception:                            # XML 파싱 오류 등 손상 파일
        raise AlioError("PARSE", "규정 파일이 손상되었거나 읽을 수 없는 형식입니다.")
    raise AlioError("PARSE", f"읽을 수 없는 형식입니다: {k or '알 수 없음'}")


def rule_text(rule: dict, budget: float | None = None) -> dict:
    """규정 현행본 파일을 받아 본문을 돌려준다 → {text, file, files}. 본문은 fileNo 로 캐시한다.
    budget: 이번 호출에 쓸 최대 시간(초, RULE_BUDGET 이하) — 부르는 쪽 전체 제한 안에 끝내려고 줄여 줄 때."""
    deadline = _cap(time.time() + (min(RULE_BUDGET, max(0.5, float(budget))) if budget else RULE_BUDGET))
    files = rule_files(rule, deadline)
    pick = pick_latest(files)
    if not pick:
        raise AlioError("NO_FILE", "이 규정에는 첨부 파일이 없습니다.")
    with _lock:
        t = _cache["text"].get(pick["fileNo"])
    if t is None:
        with big_scope():
            r, raw = _request("GET", f"/download/rulefiledown.json?fileNo={pick['fileNo']}", binary=True, deadline=deadline)
            ct = r.headers.get("content-type", "")
            if re.search(r"text/html|application/json", ct, re.I):
                raise AlioError("SCHEMA", "알리오가 파일 대신 안내 페이지를 돌려주었습니다.")
            t = plain_symbols(file_text(pick["fileName"], raw))
            del raw
        with _lock:
            _cache["text"][pick["fileNo"]] = t
            while len(_cache["text"]) > 200 or (len(_cache["text"]) > 1 and sum(map(len, _cache["text"].values())) > TEXT_CACHE_CHARS):
                _cache["text"].pop(next(iter(_cache["text"])))
    if _kind(pick.get("fileName") or "", b"") == "pdf" or (pick.get("fileName") or "").lower().endswith(".pdf"):
        t = pdf_drop_running_heads(t, rule.get("title", ""))
    return {"text": t, "file": pick, "files": files}
