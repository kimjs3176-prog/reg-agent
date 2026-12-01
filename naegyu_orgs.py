"""기관 선택 — 화면에서 ALIO 기관을 고르면 그 기관이 공시한 내규로 내규똑똑을 쓴다(범용 내규똑똑).

흐름
  1) 화면이 기관을 찾는다          GET  /api/org/search?q=농업          (ALIO 기관 목록)
  2) 고른 기관을 쿠키 ng_org 에 둔다(브라우저) — 화면 주소·새 창(원문 보기)까지 같은 기관으로
  3) 준비 상태를 본다              GET  /api/org/status
  4) 준비한다(여러 번 나눠 부름)   POST /api/org/prepare  → ALIO 에서 현행 내규 파일을 받아 내규똑똑 변환기로
                                     열람 HTML·본문(text.txt)을 만들고 기관 목록(manifest)을 쓴다
  5) 그 뒤 모든 내규 조회 요청은 그 기관 데이터로 답한다 — 요청 동안 naegyu_server·naegyu_chunks·reg_attach 의
     데이터 경로와 캐시를 그 기관 것으로 바꿔 끼우고(context swap), 요청이 끝나면 되돌린다.

저장
  · 서버 임시 폴더(NAEGYU_ORG_DIR, 기본 <tmp>/naegyu-orgs/<기관코드>/) — 서버 인스턴스가 바뀌면 사라진다
  · Upstash(KV)가 연결돼 있으면 변환 결과를 거기에도 둬서 새 인스턴스는 ALIO 를 다시 받지 않고 채운다
  · 화면은 준비가 안 된 서버(409 org_not_ready)를 만나면 4)를 다시 돌린다

원문 페이지는 /org-regs/<기관코드>/<규정 폴더>/index.html (저장소 번들 /regulations/ 와 섞이지 않게)
"""
from __future__ import annotations

import base64
import io
import gzip
import hashlib
import hmac
import concurrent.futures as cf
import copy
import json
import os
import re
import tempfile
import threading
import time
import zlib

from flask import Response, g, jsonify, request

ORG_ROOT = os.environ.get("NAEGYU_ORG_DIR") or os.path.join(tempfile.gettempdir(), "naegyu-orgs")
COOKIE = "ng_org"
_ID_RE = re.compile(r"^[A-Z]\d{3,6}$")
LIST_TTL = 24 * 3600                    # 기관 규정 목록(ALIO)을 다시 받는 주기 — KV 에 두어 서버끼리 같이 쓴다
MAX_PREP_ORGS = int(os.environ.get("NAEGYU_MAX_PREP_ORGS", "2"))   # 한 서버에서 동시에 준비하는 기관 수(ALIO·서버 부담)
MAX_ORGS = int(os.environ.get("NAEGYU_MAX_ORGS", "8"))             # 한 서버 임시 저장소에 두는 기관 수
ORG_IDLE = float(os.environ.get("NAEGYU_ORG_IDLE_H", "6")) * 3600  # 이 시간 동안 안 쓴 기관은 임시 저장소에서 지운다
PREPARE_BUDGET = float(os.environ.get("NAEGYU_PREPARE_BUDGET", "36"))   # 준비 한 번에 새 파일을 시작하는 시간(초) — +GRACE·저장까지 Vercel 60초 안
CONCURRENCY = 4
MAX_ORIG = 8 * 1024 * 1024              # 원본 파일은 이 크기까지만 보관(내려받기용)
KV_MAX = 900 * 1024                     # KV 값 하나의 상한(Upstash 요청 1MB)
BUNDLE_V = 1                            # 브라우저 보관 묶음 형식 — 변환 결과 모양이 바뀌면 올린다(예전 묶음은 받지 않음)
BUNDLE_PART = 1_000_000                 # 묶음 한 조각 크기(글자) — 한글 3바이트라 응답 약 3MB, Vercel 응답 상한(4.5MB) 안에
SEED_MAX = 40 * 1024 * 1024             # 브라우저가 올리는 묶음 한 번의 최대 크기(압축 푼 뒤)
FAIL_V = 2                              # 변환기를 고치면 올린다 — 예전 판에서 실패한 규정을 다시 시도

# 요청 동안 기관 것으로 바꿔 끼우는 전역(모듈, 이름)
_SERVER_KEYS = ("REG_DIR", "REG_MANIFEST_PATH", "REG_URL_PREFIX", "_REG_MANIFEST", "_REG_FORMS_CACHE", "_REG_BODY_CACHE",
                "_VEC_CACHE", "_VEC_BIN", "_VEC_META", "_INT_COMPACT_CNT", "_INTERNAL_LIST_CACHE", "_HIER_CACHE",
                "_ASK_CHUNKS", "_ASK_DF", "_ANNEX_CACHE", "_QUERY_CORPUS")
_CHUNK_KEYS = ("REG_DIR", "MANIFEST")
_ATTACH_KEYS = ("REG_DIR", "_CACHE")

_prep_sem = threading.BoundedSemaphore(max(1, MAX_PREP_ORGS))
_swap_lock = threading.RLock()          # 데이터 요청은 한 번에 하나씩(전역을 바꿔 끼우므로)
_org_locks: dict = {}
_ctx: dict = {}                         # 기관코드 → {모듈 이름: {전역 이름: 값}}
_pristine: dict = {}                    # 처음(아무 데이터도 읽기 전) 캐시 모양 — 새 기관 캐시를 만들 때 복사
_mods: dict = {}


def _olock(oid: str) -> threading.Lock:
    with _swap_lock:
        return _org_locks.setdefault(oid, threading.Lock())


def valid_id(oid) -> str:
    oid = str(oid or "").strip().upper()
    return oid if _ID_RE.match(oid) else ""


def org_dir(oid: str) -> str:
    return os.path.join(ORG_ROOT, oid)


def _read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


# ── ALIO ─────────────────────────────────────────────────────────────────────
def _alio():
    import alio                       # 에이전트의 ALIO 모듈(기관 목록·규정 목록·파일 받기·HWP/PDF 본문 추출)
    return alio


def find_org(oid: str) -> dict | None:
    try:
        return next((o for o in _alio().list_orgs() if o["id"] == oid), None)
    except Exception:
        return None


def search_orgs(q: str, limit: int = 20) -> list:
    key = re.sub(r"\s+", "", q or "")
    orgs = _alio().list_orgs()
    if not key:
        return []
    hit = [o for o in orgs if key in re.sub(r"\s+", "", o["name"])]
    hit.sort(key=lambda o: (not re.sub(r"\s+", "", o["name"]).startswith(key), len(o["name"]), o["name"]))
    return [{k: o.get(k, "") for k in ("id", "name", "type", "dept")} for o in hit[:limit]]


def _revision(enf: str) -> str:
    d = re.sub(r"\D", "", enf or "")
    return f"{d[:4]}년도 {int(d[4:6])}월 시행" if len(d) >= 6 else "ALIO 공시본"


def reg_list(oid: str, force: bool = False) -> dict:
    """기관의 현행 내규 목록(ALIO) — {org, at, regs:[{idx,title,enf,mod,…}]}. 옛 판(같은 이름의 이전 시행본)은 뺀다."""
    p = os.path.join(org_dir(oid), "list.json")
    cur = _read_json(p)
    if cur and not force and time.time() - cur.get("at", 0) < LIST_TTL:
        return cur
    N = _mods.get("server")
    if N is not None and not force:                      # 다른 서버가 받아 둔 목록(KV)
        kv = _kv_get(N, oid, ["list"]).get("list")
        if kv and time.time() - kv.get("at", 0) < LIST_TTL and kv.get("regs") is not None:
            _write_json(p, kv)
            return kv
    A = _alio()
    org = next((o for o in A.list_orgs() if o["id"] == oid), None)   # 연결 오류는 그대로 올린다(일시 오류 — '없는 기관'과 구별)
    if not org:
        raise ValueError("ALIO 에서 그 기관을 찾지 못했습니다.")
    rows = A._mark_superseded(A._search_org(org, "", "", deadline=time.time() + 25))
    regs = [r for r in rows if not r.get("superseded")]
    out = {"org": {k: org.get(k, "") for k in ("id", "name", "type", "dept", "apbaType")}, "at": time.time(), "regs": regs}
    _write_json(p, out)
    if N is not None:
        _kv_put(N, oid, "list", out, ttl=LIST_TTL)
    return out


# ── 임시 저장소 정리 — 오래 안 쓴 기관·너무 많은 기관은 지운다(KV 가 있으면 다시 쓸 때 금방 채운다) ──
def touch(oid: str) -> None:
    try:
        os.makedirs(org_dir(oid), exist_ok=True)
        with open(os.path.join(org_dir(oid), ".used"), "w") as f:
            f.write(str(time.time()))
    except OSError:
        pass


def _last_used(oid: str) -> float:
    for n in (".used", "list.json"):
        try:
            return os.path.getmtime(os.path.join(org_dir(oid), n))
        except OSError:
            continue
    return 0.0


def evict(keep: str = "") -> list:
    """오래(ORG_IDLE) 안 쓴 기관과, MAX_ORGS 를 넘는 가장 오래된 기관을 지운다. 준비 중인 기관은 건드리지 않는다."""
    import shutil
    try:
        ids = [d for d in os.listdir(ORG_ROOT) if valid_id(d) and d != keep]
    except OSError:
        return []
    now = time.time()
    ids.sort(key=_last_used)
    over = max(0, len(ids) + (1 if keep else 0) - MAX_ORGS)
    gone = []
    for i, oid in enumerate(ids):
        if not (i < over or now - _last_used(oid) > ORG_IDLE):
            continue
        lk = _olock(oid)
        if not lk.acquire(blocking=False):
            continue
        try:
            with _swap_lock:
                shutil.rmtree(org_dir(oid), ignore_errors=True)
                _ctx.pop(oid, None)
                _agent["ctx"].pop(oid, None)
            gone.append(oid)
        finally:
            lk.release()
    return gone


# ── 변환·저장 ────────────────────────────────────────────────────────────────
_SUR = re.compile(r"[\ud800-\udfff]")


def _nosur(t: str) -> str:
    """HWP 본문 추출에서 섞이는 짝 없는 서로게이트(\\ud800 등) — 파일·응답에 쓸 수 없어 뺀다."""
    return _SUR.sub("", t or "")

def _key(r: dict) -> str:
    return f"{r['idx']}:{r.get('mod', '')}"


def _kv_on(N) -> bool:
    return bool(getattr(N, "_STATS_URL", ""))


def _kv_get(N, oid: str, keys: list) -> dict:
    if not keys or not _kv_on(N):
        return {}
    out = {}
    try:
        for i in range(0, len(keys), 20):
            part = keys[i:i + 20]
            res = N._redis([["GET", f"ng:{oid}:{k}"] for k in part])
            for k, v in zip(part, res):
                if v:
                    try:
                        out[k] = json.loads(zlib.decompress(base64.b64decode(v)).decode("utf-8"))
                    except Exception:
                        pass
    except Exception as e:
        print(f"[org] KV 읽기 실패: {type(e).__name__}")
    return out


def _kv_put(N, oid: str, k: str, item: dict, ttl: float = 30 * 86400) -> None:
    if not _kv_on(N):
        return
    try:
        v = base64.b64encode(zlib.compress(json.dumps(item, ensure_ascii=False).encode("utf-8"), 6)).decode()
        if len(v) <= KV_MAX:
            N._redis([["SET", f"ng:{oid}:{k}", v, "EX", str(int(ttl))]])
    except Exception as e:
        print(f"[org] KV 쓰기 실패: {type(e).__name__}")


def _convert(N, oid: str, r: dict, deadline: float) -> dict:
    """ALIO 현행본 파일 하나 → {entry, html, text, orig_name, orig}(내규똑똑 업로드와 같은 변환기)."""
    A = _alio()
    title = r["title"].strip()
    files = A.rule_files(r, deadline)
    pick = A.pick_latest(files)
    if not pick:
        raise ValueError("첨부 파일 없음")
    _, raw = A._request("GET", f"/download/rulefiledown.json?fileNo={pick['fileNo']}", binary=True, deadline=deadline)
    fname = pick.get("fileName") or f"{title}.bin"
    ext = os.path.splitext(fname)[1].lower() or ".bin"
    category = N._guess_reg_category(title)
    meta = {"category": category, "revision": _revision(r.get("enf", "")), "effective_date": r.get("enf", ""),
            "department": "", "note": f"ALIO 공시본(시행 {r.get('enf', '')})", "uploader": "ALIO", "uploaded_at": N._now_kst()}
    conv = None
    if ext in (".hwpx", ".docx"):
        try:
            conv = N._convert_upload(fname, raw, title, meta)
        except Exception:
            conv = None
    if not conv or not conv.get("text"):
        text = _nosur(A.file_text(fname, raw))            # 구형 HWP·PDF·압축 파일도 본문을 뽑는다
        conv = N._convert_upload(f"{title}.txt", (text or "").encode("utf-8"), title, meta) if (text or "").strip() else \
            {"view_html": f"<!doctype html><meta charset=utf-8><title>{title}</title><p>본문을 읽지 못했습니다. 원본 파일을 내려받아 보세요.</p>",
             "text": ""}
    entry = {"title": title, "category": category, "revision": meta["revision"], "effective_date": r.get("enf", ""),
             "searchable": bool(conv.get("text")), "source": "ALIO", "alio_idx": r["idx"], "alio_mod": r.get("mod", ""),
             "alio_title": title, "uploader": "ALIO", "uploaded_at": meta["uploaded_at"], "orig_ext": ext}
    return {"entry": entry, "html": _nosur(conv.get("view_html", "")), "text": _nosur(conv.get("text", "")),
            "orig": raw if len(raw) <= MAX_ORIG else b""}


def _repair(item: dict) -> dict:
    """한/글에서 인쇄한 PDF 처럼 조 머리가 “제 조 목적1 ( )”로 뽑힌 글을 제1조(목적)으로 고친다.
    예전에 변환해 둔 것(KV·브라우저 묶음)도 불러올 때 고쳐지도록 저장 직전에 한 번 더 본다(이미 고친 글은 그대로)."""
    A = _alio()
    t = item.get("text") or ""
    if not A.pdf_scrambled(t):
        return item
    fixed = A.pdf_unscramble(t)
    html = item.get("html") or ""
    N, e = _mods.get("server"), item.get("entry") or {}
    if N is not None:
        try:
            meta = {k: e.get(k, "") for k in ("category", "revision", "effective_date", "uploader", "uploaded_at")}
            meta.update({"department": "", "note": f"ALIO 공시본(시행 {e.get('effective_date', '')})"})
            html = N._convert_upload(f"{e.get('title') or '규정'}.txt", fixed.encode("utf-8"), e.get("title") or "규정", meta).get("view_html") or html
        except Exception:                                # noqa: BLE001 — 화면 글은 못 고쳐도 조문 글은 고친다
            pass
    return {**item, "text": _nosur(fixed), "html": _nosur(html)}


def _store(oid: str, slug: str, item: dict) -> dict:
    item = _repair(item)
    d = os.path.join(org_dir(oid), "regulations", slug)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
        f.write(item["html"])
    if item.get("text"):
        with open(os.path.join(d, "text.txt"), "w", encoding="utf-8") as f:
            f.write(item["text"])
    e = dict(item["entry"])
    base = f"/org-regs/{oid}/{slug}"
    e.update({"slug": slug, "html": f"{base}/index.html", "pdf": ""})
    if item.get("orig"):
        with open(os.path.join(d, "original" + e.get("orig_ext", ".bin")), "wb") as f:
            f.write(item["orig"])
        e["original"] = f"{base}/original{e.get('orig_ext', '.bin')}"
    return e


# ── 실패 분류 — 일시 오류(연결·시간 초과·5xx)는 다음 준비 때 다시, 파일 자체 문제(첨부 없음·읽을 수 없는 형식)는 바로 실패 ──
TEMP_TRIES = int(os.environ.get("NAEGYU_TEMP_TRIES", "3"))   # 일시 오류를 이만큼 겪은 파일은 '읽지 못한 파일'로 보인다(다시 시도로 풀림)
START_MIN = 8.0                         # 남은 시간이 이보다 적으면 새 파일을 시작하지 않는다(받다가 끊기면 헛일)
GRACE = 5.0                             # 마감 뒤 이미 받는 중인 파일을 이만큼 더 기다린다(운영 측정: 마감 뒤 저장·KV 에 수 초 — 36+5+여유 < 60)
_PERM_KINDS = ("NO_FILE", "PARSE", "GONE")


def _transient(e: BaseException) -> bool:
    kind = getattr(e, "kind", "")
    if kind in _PERM_KINDS:
        return False
    if kind in ("NETWORK", "HTTP", "TIMEOUT", "SCHEMA") or isinstance(e, (TimeoutError, ConnectionError, OSError, cf.TimeoutError)):
        return True
    return "시간" in str(e) or "연결" in str(e)


def _final(v: dict) -> bool:
    """더 이상 저절로 다시 받지 않는 실패(화면에 '읽지 못한 파일'로 보임)."""
    return v.get("kind") != "temp" or int(v.get("tries", 0)) >= TEMP_TRIES


def _load_failed(fp: str) -> dict:
    return {k: v for k, v in (_read_json(fp, {}) or {}).items() if isinstance(v, dict) and v.get("v") == FAIL_V}


def status(oid: str) -> dict:
    man = _read_json(os.path.join(org_dir(oid), "manifest.json"), []) or []
    lst = _read_json(os.path.join(org_dir(oid), "list.json"))
    failed = _load_failed(os.path.join(org_dir(oid), "failed.json"))
    have = {f"{m.get('alio_idx')}:{m.get('alio_mod', '')}" for m in man}
    regs = (lst or {}).get("regs") or []
    cur = {_key(r) for r in regs}
    final = {k: v for k, v in failed.items() if _final(v) and k in cur and k not in have}
    retrying = sum(1 for k, v in failed.items() if not _final(v) and k in cur and k not in have)
    total = len(regs)
    ready_n = len([m for m in man if f"{m.get('alio_idx')}:{m.get('alio_mod', '')}" in cur]) if lst else len(man)
    done = bool(lst) and ready_n + len(final) >= total
    return {"org": (lst or {}).get("org") or {"id": oid}, "total": total, "ready": ready_n,
            "failed": [{"title": v.get("title", ""), "error": v.get("error", ""),
                        "kind": "temp" if v.get("kind") == "temp" else "perm"} for v in final.values()],
            "retrying": retrying, "pending": max(0, total - ready_n - len(final)),
            "done": done, "complete": done and not final}


def prepare(N, oid: str, budget: float | None = None, retry_failed: bool = False, lock_wait: float = 3.0) -> dict:
    """준비를 이어서 한다(시간 안에 되는 만큼). 이미 된 것·더 받지 않을 실패는 건너뛴다.
    · 같은 기관을 다른 요청이 준비하는 중이면 기다리지 않고 busy 로 답한다(화면이 잠시 뒤 다시 부른다)
    · 일시 오류 파일은 이번에 시간이 남으면 한 번 더, 아니면 다음 준비 때 다시(TEMP_TRIES 번까지)
    · retry_failed: '읽지 못한 파일'을 지우고 다시 받는다(화면의 다시 시도)"""
    budget = budget or PREPARE_BUDGET
    t_start = time.time()
    deadline = t_start + budget
    touch(oid)
    evict(keep=oid)
    lk = _olock(oid)
    if not lk.acquire(timeout=max(0.0, lock_wait)):
        return {**status(oid), "busy": True, "same_org": True}
    try:
        lst = reg_list(oid)
        mp = os.path.join(org_dir(oid), "manifest.json")
        fp = os.path.join(org_dir(oid), "failed.json")
        man = _read_json(mp, []) or []
        if not os.path.isfile(fp):                       # 새 인스턴스 — 다른 서버가 남긴 실패 기록(KV)을 이어 쓴다
            kvf = _kv_get(N, oid, ["failed"]).get("failed")
            failed = {k: v for k, v in (kvf or {}).items() if isinstance(v, dict) and v.get("v") == FAIL_V}
        else:
            failed = _load_failed(fp)
        failed0 = json.dumps(failed, sort_keys=True)
        if retry_failed:
            failed = {}
        have = {f"{m.get('alio_idx')}:{m.get('alio_mod', '')}" for m in man}
        todo = [r for r in lst["regs"] if _key(r) not in have and not (_key(r) in failed and _final(failed[_key(r)]))]
        todo.sort(key=lambda r: _key(r) in failed)       # 처음 받는 것 먼저, 일시 오류였던 것은 뒤에
        used = {m["slug"] for m in man}

        def slug_for(title):
            s = N._reg_slug(title) or "reg"
            base, n = s, 2
            while s in used:
                s, n = f"{base}_{n}", n + 1
            used.add(s)
            return s

        added = []

        def keep(r, item, put_kv):
            try:
                e = _store(oid, slug_for(item["entry"]["title"]), item)
            except Exception as ex:                      # noqa: BLE001 — 디스크 오류 등: 매니페스트에 넣지 않고 다음 때 다시
                print(f"[org] 저장 실패({oid} {_key(r)}): {type(ex).__name__}")
                return
            added.append(e)
            failed.pop(_key(r), None)
            if put_kv:
                _kv_put(N, oid, _key(r), {k: item[k] for k in ("entry", "html", "text")})

        byk = {_key(r): r for r in todo}
        for k, item in _kv_get(N, oid, list(byk)).items():   # 다른 인스턴스가 만든 것
            if isinstance(item, dict) and item.get("entry"):
                keep(byk[k], {**item, "orig": b""}, False)
        got = {f"{e['alio_idx']}:{e.get('alio_mod', '')}" for e in added}
        queue = [r for r in todo if _key(r) not in got]
        requeued: set = set()
        started: dict = {}                               # 파일별로 시작할 때 남아 있던 시간

        def temp_fail(r, msg):
            """일시 오류 — 이번 준비의 마감에 잘렸는데 시간을 넉넉히 받지 못한 파일은 횟수를 세지 않는다(다음에 처음부터)."""
            k = _key(r)
            prev = failed.get(k) or {}
            n = int(prev.get("tries", 0)) if prev.get("kind") == "temp" else 0
            cut = time.time() >= deadline - 1.0
            if not cut or started.get(k, 0) >= budget / 2:
                n += 1
            failed[k] = {"title": r["title"], "error": msg[:120], "v": FAIL_V, "kind": "temp", "tries": n, "at": time.time()}
            return n

        ex = cf.ThreadPoolExecutor(max_workers=CONCURRENCY)
        futs: dict = {}
        try:
            while queue or futs:
                while queue and len(futs) < CONCURRENCY and deadline - time.time() > START_MIN:   # 시간이 넉넉할 때만 새 파일
                    r = queue.pop(0)
                    futs[ex.submit(_convert, N, oid, r, deadline)] = r
                    started[_key(r)] = deadline - time.time()
                hard = deadline + GRACE                  # 이미 받는 중인 파일은 마감 뒤 조금 더 기다린다
                if not futs or time.time() >= hard:
                    break
                done, _ = cf.wait(futs, timeout=max(0.05, min(hard - time.time(), 2.0)), return_when=cf.FIRST_COMPLETED)
                for f in done:
                    r = futs.pop(f)
                    try:
                        item = f.result()
                    except Exception as e:               # noqa: BLE001 — 한 규정 실패가 전체를 멈추지 않게
                        k = _key(r)
                        if _transient(e):
                            tries = temp_fail(r, str(e) or type(e).__name__)
                            if k not in requeued and tries < TEMP_TRIES and deadline - time.time() > 2 * START_MIN:
                                requeued.add(k)          # 시간이 넉넉하면 이번에 한 번 더(잠깐 끊긴 것)
                                queue.append(r)
                        else:
                            failed[k] = {"title": r["title"], "error": str(e)[:120] or type(e).__name__, "v": FAIL_V,
                                         "kind": "perm", "tries": 1, "at": time.time()}
                        continue
                    keep(r, item, True)
            for r in futs.values():                      # 마감까지 못 끝낸 파일 — 결과를 버리고 다음 준비 때 처음부터
                temp_fail(r, "시간 안에 받거나 바꾸지 못했습니다.")
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
        if added:
            cur_keys = {f"{x['idx']}:{x.get('mod', '')}" for x in lst["regs"]}
            man = [m for m in man if f"{m.get('alio_idx')}:{m.get('alio_mod', '')}" in cur_keys] + added
            man.sort(key=lambda m: m["title"])
            _write_json(mp, man)
            _ctx.pop(oid, None)                          # 목록이 바뀌었으니 그 기관 캐시를 새로
            _agent["ctx"].pop(oid, None)
        _write_json(fp, failed)
        if json.dumps(failed, sort_keys=True) != failed0:
            _kv_put(N, oid, "failed", failed, ttl=LIST_TTL)
        st = status(oid)
        if st["done"] and not os.path.isfile(mp) and st["total"]:
            _write_json(mp, [])                          # 모두 실패한 기관도 '준비됨'으로(화면이 같은 409 를 되풀이하지 않게)
        if st["done"] and (added or not os.path.isfile(os.path.join(org_dir(oid), HEALTH_KEY + ".json"))) \
                and time.time() - t_start < budget + GRACE + 4:
            health_precompute(oid)                       # 첫 건강검진이 수 초 걸리지 않게(새 인스턴스는 KV 에 남긴 것을 읽는다)
            if time.time() - t_start < budget + GRACE + 8:
                derived_precompute(oid)                  # 첫 검색도(새 인스턴스는 KV 에 남긴 색인을 받는다)
        return {**st, "took": round(time.time() - t_start, 1)}
    finally:
        lk.release()


# ── 브라우저 보관(사용자 PC) — 불러온 기관 내규를 서명한 묶음으로 브라우저에 두고, 서버가 비면 그것으로 채운다 ──
#  · 서버 부담: 새 서버 인스턴스가 ALIO 에서 다시 받고 바꾸는 대신 브라우저가 가진 묶음을 올려 몇 초 만에 채운다
#  · 위조 방지: 항목마다 서버 비밀값(NAEGYU_SEAL_KEY)으로 HMAC 서명 — 서명이 맞고 현행 목록(ALIO)에 있는 것만 받는다
def seal_key() -> bytes:
    return (os.environ.get("NAEGYU_SEAL_KEY") or "").strip().encode("utf-8")


def _sign(d: str) -> str:
    return hmac.new(seal_key(), d.encode("utf-8"), hashlib.sha256).hexdigest()


def bundle_items(oid: str) -> list:
    """그 기관의 준비된 내규 → [{k, d(JSON 글), s(서명)}]. 원본 파일은 싣지 않는다(크기)."""
    d = org_dir(oid)
    out = []
    for m in _read_json(os.path.join(d, "manifest.json"), []) or []:
        base = os.path.join(d, "regulations", m.get("slug", ""))
        try:
            with open(os.path.join(base, "index.html"), encoding="utf-8") as f:
                html = f.read()
        except OSError:
            continue
        try:
            with open(os.path.join(base, "text.txt"), encoding="utf-8") as f:
                text = f.read()
        except OSError:
            text = ""
        key = f"{m.get('alio_idx')}:{m.get('alio_mod', '')}"
        entry = {k: v for k, v in m.items() if k not in ("slug", "html", "pdf", "original")}
        body = json.dumps({"v": BUNDLE_V, "oid": oid, "key": key, "entry": entry, "html": html, "text": text},
                          ensure_ascii=False, separators=(",", ":"))
        out.append({"k": key, "d": body, "s": _sign(body)})
    return out


def bundle_parts(items: list) -> list:
    parts, cur, size = [], [], 0
    for it in items:
        n = len(it["d"]) + 100
        if cur and size + n > BUNDLE_PART:
            parts.append(cur)
            cur, size = [], 0
        cur.append(it)
        size += n
    if cur:
        parts.append(cur)
    return parts


def seed(N, oid: str, items: list) -> dict:
    """브라우저가 올린 묶음으로 채운다 → {accepted, rejected, skipped, ...status}. 서명이 틀리면 rejected."""
    key = seal_key()
    if not key:
        raise PermissionError("브라우저 보관을 쓰지 않는 서버입니다(NAEGYU_SEAL_KEY 없음).")
    touch(oid)
    evict(keep=oid)
    acc = rej = skip = 0
    with _olock(oid):
        lst = reg_list(oid)
        cur_keys = {_key(r) for r in lst["regs"]}
        mp = os.path.join(org_dir(oid), "manifest.json")
        man = _read_json(mp, []) or []
        have = {f"{m.get('alio_idx')}:{m.get('alio_mod', '')}" for m in man}
        used = {m["slug"] for m in man}
        added = []
        for it in items[:400]:
            d, sig = (it or {}).get("d"), (it or {}).get("s")
            if not isinstance(d, str) or not isinstance(sig, str) or not hmac.compare_digest(_sign(d), sig):
                rej += 1
                continue
            try:
                o = json.loads(d)
            except ValueError:
                rej += 1
                continue
            k = o.get("key")
            if o.get("v") != BUNDLE_V or o.get("oid") != oid or k not in cur_keys or k in have:
                skip += 1                                # 예전 형식·다른 기관·개정돼 바뀐 규정·이미 있는 것
                continue
            title = str((o.get("entry") or {}).get("title") or "")
            s = N._reg_slug(title) or "reg"
            base, n = s, 2
            while s in used:
                s, n = f"{base}_{n}", n + 1
            used.add(s)
            have.add(k)
            added.append(_store(oid, s, {"entry": o.get("entry") or {}, "html": _nosur(o.get("html") or ""),
                                         "text": _nosur(o.get("text") or ""), "orig": b""}))
            acc += 1
        if added:
            man = man + added
            man.sort(key=lambda m: m["title"])
            _write_json(mp, man)
            _ctx.pop(oid, None)
            _agent["ctx"].pop(oid, None)
            if status(oid)["done"]:
                health_precompute(oid)                   # 브라우저 묶음으로 채운 서버도 첫 건강검진을 바로
                derived_restore(oid) or derived_precompute(oid)
    return {"accepted": acc, "rejected": rej, "skipped": skip, **status(oid)}


# ── 요청 동안 데이터 바꿔 끼우기 ──────────────────────────────────────────────
def _clone(v):
    """처음 캐시 모양을 새로 하나 — 상한 캐시(_LruDict)는 같은 상한의 빈 것으로."""
    if hasattr(v, "_max") and hasattr(v, "_lock"):
        return type(v)(v._max)
    return copy.deepcopy(v)


def _clone_all(d: dict) -> dict:
    return {k: _clone(v) for k, v in d.items()}


def _snap(mod, keys):
    return {k: getattr(mod, k) for k in keys}


def _fresh(oid: str) -> dict:
    d = org_dir(oid)
    man = _read_json(os.path.join(d, "manifest.json"), []) or []
    s = _clone_all(_pristine["server"])
    s.update({"REG_DIR": os.path.join(d, "regulations"), "REG_MANIFEST_PATH": os.path.join(d, "manifest.json"),
              "REG_URL_PREFIX": f"/org-regs/{oid}", "_REG_MANIFEST": man,
              "_VEC_BIN": os.path.join(d, "no_vectors.bin"), "_VEC_META": os.path.join(d, "no_vectors.json")})
    c = {"REG_DIR": os.path.join(d, "regulations"), "MANIFEST": os.path.join(d, "manifest.json")}
    a = _clone_all(_pristine["attach"])
    a["REG_DIR"] = os.path.join(d, "regulations")
    return {"server": s, "chunks": c, "attach": a}


def _apply(vals: dict):
    for name, mod in _mods.items():
        for k, v in vals[name].items():
            setattr(mod, k, v)


def _current() -> dict:
    return {"server": _snap(_mods["server"], _SERVER_KEYS), "chunks": _snap(_mods["chunks"], _CHUNK_KEYS),
            "attach": _snap(_mods["attach"], _ATTACH_KEYS)}


def selected() -> str:
    """고른 기관 — 쿠키(화면), X-Org 머리글, ?org=(MCP 주소 등)."""
    try:
        return valid_id(request.cookies.get(COOKIE) or request.headers.get("X-Org") or request.args.get("org") or "")
    except RuntimeError:                                 # 요청 밖
        return ""


def ready(oid: str) -> bool:
    return os.path.isfile(os.path.join(org_dir(oid), "manifest.json"))


_warm_fail: dict = {}


def warm(oid: str, budget: float = 20.0) -> bool:
    """이 서버에 기관 데이터가 없을 때 — 다른 서버가 KV 에 남긴 목록·변환본이 있으면 그 자리에서 불러온다.
    ALIO 에서 새로 받아야 하는 기관(처음 고른 기관)은 여기서 하지 않는다(화면의 준비 창이 맡는다)."""
    if ready(oid):
        return True
    N = _mods.get("server")
    if N is None or not _kv_on(N) or time.time() - _warm_fail.get(oid, 0) < 60:
        return False
    try:
        kv = _kv_get(N, oid, ["list"]).get("list")
        if not kv or kv.get("regs") is None or time.time() - kv.get("at", 0) >= LIST_TTL:
            _warm_fail[oid] = time.time()
            return False
        if not _prep_sem.acquire(timeout=budget):        # 이 서버가 이미 다른 기관을 준비하느라 바쁘면 기다리다 그만둔다
            return False
        try:
            _write_json(os.path.join(org_dir(oid), "list.json"), kv)
            prepare(N, oid, budget=budget)
        finally:
            _prep_sem.release()
    except Exception as e:                               # noqa: BLE001 — 못 하면 예전처럼 409(화면이 준비 창을 연다)
        print(f"[org] 자동 불러오기 실패({oid}): {type(e).__name__}")
    if not ready(oid):
        _warm_fail[oid] = time.time()
    else:
        derived_restore(oid)                             # KV 에서 채운 서버는 검색 색인도 받아 둔다(첫 검색을 빠르게)
    return ready(oid)


def bundled_id() -> str:
    """저장소에 실린 내규(org_config.json 의 alio.apba_id)를 그대로 쓸 수 있는 기관(범용 MCP 전용 배포에서는 없음)."""
    if require_pick():
        return ""
    try:
        import reg_agent
        return valid_id(((reg_agent.ORG or {}).get("alio") or {}).get("apba_id", ""))
    except Exception:
        return ""


def require_pick() -> bool:
    """범용 배포(MCP_ONLY 또는 NAEGYU_REQUIRE_ORG)면 기관을 골라야 내규를 본다 — 저장소 내규(특정 기관)는 싣지 않는다."""
    on = lambda k: (os.environ.get(k) or "").strip().lower() in ("1", "true", "yes", "on")
    return on("MCP_ONLY") or on("NAEGYU_REQUIRE_ORG")


# ── 규정 제·개정 에이전트도 고른 기관 데이터로(naegyu_bridge 가 /agent/api·/mcp 요청을 이 안에서 부른다) ──
_AG_RA = ("MCP_ONLY", "ORG", "_EXTERNAL_REGS", "_REG_CACHE", "_LAYOUT_CACHE", "_LAW_SPELL", "_DUPREG", "_CF",
          "_GRAPH_CACHE", "_JUN_CACHE", "_HIST_CACHE", "_CORPUS_LAWS_C", "_EOJ", "_CORPUS", "_GLOSS", "_ENT",
          "_LIVE", "_DUTY", "_DLG", "_LL", "_H_BASE", "_H_RESP", "_H_LINT", "_H_FP", "_HEALTH_STORE")
_AG_RC = ("REG_DIR", "MANIFEST")
_AG_API = ("REG_DIR", "_VEC_BIN", "_VEC_META", "_VEC_CACHE")
_agent: dict = {"mods": None, "ctx": {}}


def agent_install() -> None:
    """에이전트를 불러온 직후(데이터를 읽기 전) 한 번 — 처음 캐시 모양을 남겨 둔다."""
    import api_server as agent_api
    import reg_agent
    import reg_chunks
    _agent["mods"] = {"ra": (reg_agent, _AG_RA), "rc": (reg_chunks, _AG_RC), "api": (agent_api, _AG_API)}


def _agent_empty() -> dict:
    """에이전트 캐시의 빈 모양(이미 저장소 내규로 채워졌어도 기관 캐시는 빈 것에서 시작)."""
    kv = lambda **x: {"key": None, **x}
    return {"ra": {"_REG_CACHE": {"key": None, "regs": None, "cur": None}, "_LAYOUT_CACHE": {}, "_HIST_CACHE": {},
                   "_LAW_SPELL": kv(v={}), "_DUPREG": kv(v={}), "_CF": kv(v=None, ikey=None, idx=None), "_GRAPH_CACHE": kv(v=None),
                   "_JUN_CACHE": kv(v=None), "_CORPUS_LAWS_C": kv(set=frozenset()), "_EOJ": kv(set=frozenset()),
                   "_CORPUS": kv(txt=""), "_GLOSS": kv(v=None), "_ENT": kv(v=None), "_LIVE": kv(v=({}, {})),
                   "_DUTY": kv(v=None), "_DLG": kv(v=None), "_LL": kv(v=None),
                   "_H_BASE": kv(fp=None, v=None), "_H_RESP": kv(v=None), "_H_LINT": {}, "_H_FP": {"stat": None, "fp": None},
                   "_HEALTH_STORE": None},
            "rc": {}, "api": {"_VEC_CACHE": {"loaded": False, "meta": None, "mat": None, "np": None}}}


_HEADS = ("이사장", "사장", "원장", "총장", "회장", "청장")
_RULES_T = re.compile(r"^(?:내규|사규|제규정|규정|규칙)\s*(?:의\s*)?(?:관리|제정|운영)")


def infer_org(d: str, name: str) -> dict:
    """기관 내규 글에서 기관장 직위·부기관장·내규 관리 근거 규정 이름을 짐작한다(모르면 기본값 그대로)."""
    out = {}
    man = _read_json(os.path.join(d, "manifest.json"), []) or []
    cnt: dict = {}
    for m in man:
        try:
            with open(os.path.join(d, "regulations", m.get("slug", ""), "text.txt"), encoding="utf-8") as f:
                t = f.read()
        except OSError:
            continue
        for w in re.findall(r"(?<![가-힣])(부?(?:" + "|".join(_HEADS) + r"))(?=[은는이가을를의에께과와으및·,\s)])", t):
            cnt[w] = cnt.get(w, 0) + 1
    heads = sorted(((cnt.get(h, 0), h) for h in _HEADS), reverse=True)
    if heads[0][0] >= 10 and heads[0][0] >= 2 * heads[1][0]:          # 한 직위가 뚜렷이 많을 때만
        out["head"] = heads[0][1]
        if cnt.get("부" + heads[0][1], 0) >= 3:
            out["deputy"] = "부" + heads[0][1]
    rules = [m.get("title", "") for m in man if _RULES_T.search(re.sub(r"\s+", "", m.get("title", "")))]
    if rules:
        out["rules_name"] = min(rules, key=len)
    return out


def _agent_fresh(oid: str) -> dict:
    import reg_agent
    d = org_dir(oid)
    name = ((_read_json(os.path.join(d, "list.json")) or {}).get("org") or {}).get("name") or oid
    v = _agent_empty()
    v["ra"].update({"MCP_ONLY": False, "_EXTERNAL_REGS": set(), "_HEALTH_STORE": health_store(oid),
                    "ORG": reg_agent._OrgView(reg_agent._check_org({**copy.deepcopy(reg_agent._ORG_DEFAULT),
                                                                    "org_name": name, "org_short": name, **infer_org(d, name)}))})
    v["rc"].update({"REG_DIR": os.path.join(d, "regulations"), "MANIFEST": os.path.join(d, "manifest.json")})
    v["api"].update({"REG_DIR": os.path.join(d, "regulations"), "_VEC_BIN": os.path.join(d, "no_vectors.bin"),
                     "_VEC_META": os.path.join(d, "no_vectors.json")})
    return v


# ── 규정 건강검진 결과 보관 — 기관 내규 준비가 끝나면 한 번 계산해 기관 폴더와 KV 에 두고, 새 인스턴스는 그것을 읽는다 ──
#  열쇠(지문)는 에이전트가 정한다(코드·기관 프로필·매니페스트·내규 원문 내용). 내규가 바뀌면 지문이 달라져 다시 계산한다.
HEALTH_KEY = "ra_health"


def health_store(oid: str) -> dict:
    path = os.path.join(org_dir(oid), HEALTH_KEY + ".json")

    def ok(d, fp):
        return isinstance(d, dict) and d.get("fp") == fp and isinstance(d.get("rows"), list)

    def load(fp):
        d = _read_json(path)
        if ok(d, fp):
            return d["rows"]
        N = _mods.get("server")
        if N is not None and _kv_on(N):
            kv = _kv_get(N, oid, [HEALTH_KEY]).get(HEALTH_KEY)
            if ok(kv, fp):
                try:
                    _write_json(path, kv)
                except OSError:
                    pass
                return kv["rows"]
        return None

    def save(fp, rows):
        d = {"fp": fp, "rows": rows, "at": time.time()}
        try:
            _write_json(path, d)
        except OSError as e:
            print(f"[org] 건강검진 결과 저장 실패({oid}): {type(e).__name__}")
        N = _mods.get("server")
        if N is not None:
            _kv_put(N, oid, HEALTH_KEY, d)

    return {"load": load, "save": save}


# ── 검색 색인 보관 — 내규똑똑 검색(조문 청크·별표/서식 목록·낱말표)을 기관 내규 준비가 끝나면 한 번 만들어
#  기관 폴더(<org>/regulations.derived.json.gz)와 KV 에 둔다. 새 인스턴스는 KV 에서 받아 쓰므로 첫 검색이 수 초 걸리지 않는다.
#  파일은 이미 gzip 이라 KV 값 상한(KV_MAX)을 넘으면 조각으로 나눠 둔다. 내용이 맞는지는 서버 쪽 지문이 다시 확인한다.
DERIVED_KEY = "derived"


def derived_precompute(oid: str) -> bool:
    N = _mods.get("server")
    if N is None or not hasattr(N, "build_and_save_derived") or not ready(oid):
        return False
    try:
        reg_dir = os.path.join(org_dir(oid), "regulations")
        path = N.build_and_save_derived(reg_dir, os.path.join(org_dir(oid), "manifest.json"))
        if not path or not os.path.isfile(path) or not _kv_on(N):
            return bool(path)
        with open(path, "rb") as fh:
            raw = fh.read()
        b64 = base64.b64encode(raw).decode()
        parts = [b64[i:i + KV_MAX] for i in range(0, len(b64), KV_MAX)] or [""]
        if len(parts) > 8:                               # 너무 큰 기관은 KV 에 두지 않는다(파일만)
            return True
        meta = {"parts": len(parts), "sha": hashlib.sha256(raw).hexdigest(), "at": time.time()}
        ttl = str(int(30 * 86400))
        N._redis([["SET", f"ng:{oid}:{DERIVED_KEY}:{i}", v, "EX", ttl] for i, v in enumerate(parts)])
        _kv_put(N, oid, DERIVED_KEY, meta)                # 조각을 다 쓴 뒤에 목차를 쓴다(반쯤 쓴 것을 읽지 않게)
        return True
    except Exception as e:                               # noqa: BLE001 — 못 해도 검색은 첫 요청 때 만든다
        print(f"[org] 검색 색인 미리 만들기 실패({oid}): {type(e).__name__}")
        return False


def derived_restore(oid: str) -> bool:
    """이 서버에 기관 검색 색인 파일이 없으면 KV 에 둔 것을 받아 둔다(맞지 않으면 서버가 다시 만든다)."""
    N = _mods.get("server")
    if N is None or not hasattr(N, "derived_path") or not _kv_on(N):
        return False
    try:
        path = N.derived_path(os.path.join(org_dir(oid), "regulations"))
        if os.path.isfile(path):
            return True
        meta = _kv_get(N, oid, [DERIVED_KEY]).get(DERIVED_KEY)
        if not isinstance(meta, dict) or not 0 < int(meta.get("parts") or 0) <= 8:
            return False
        res = N._redis([["GET", f"ng:{oid}:{DERIVED_KEY}:{i}"] for i in range(int(meta["parts"]))])
        if any(not v for v in res):
            return False
        raw = base64.b64decode("".join(res))
        if hashlib.sha256(raw).hexdigest() != meta.get("sha"):
            return False
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "wb") as fh:
            fh.write(raw)
        os.replace(tmp, path)
        return True
    except Exception as e:                               # noqa: BLE001
        print(f"[org] 검색 색인 받기 실패({oid}): {type(e).__name__}")
        return False


def health_precompute(oid: str) -> bool:
    """준비가 끝난 기관의 건강검진 기본 결과를 미리 만든다(이미 남겨 둔 것이 맞으면 읽기만). 실패해도 준비는 그대로."""
    if not _agent["mods"] or not ready(oid):
        return False
    try:
        import reg_agent
        return bool(agent_call(oid, reg_agent.health_precompute))
    except Exception as e:                               # noqa: BLE001
        print(f"[org] 건강검진 미리 계산 실패({oid}): {type(e).__name__}")
        return False


def _agent_apply(v: dict):
    for k, (m, _keys) in _agent["mods"].items():
        for name, val in v[k].items():
            setattr(m, name, val)


def _agent_cur() -> dict:
    return {k: _snap(m, keys) for k, (m, keys) in _agent["mods"].items()}


def agent_org(environ) -> str:
    """에이전트 요청의 고른 기관(쿠키 ng_org 또는 ?org=) — 저장소 내규 기관이면 ''."""
    from http.cookies import SimpleCookie
    from urllib.parse import parse_qs
    oid = ""
    try:
        ck = SimpleCookie(environ.get("HTTP_COOKIE") or "")
        oid = ck[COOKIE].value if COOKIE in ck else ""
    except Exception:
        oid = ""
    oid = valid_id(oid or (parse_qs(environ.get("QUERY_STRING") or "").get("org") or [""])[0])
    return "" if not oid or oid == bundled_id() else oid


def agent_call(oid: str, fn):
    """고른 기관 데이터로 바꿔 끼운 채 fn() 을 부른다(응답 본문까지 만든 뒤 되돌린다)."""
    if not _agent["mods"]:
        return fn()
    with _swap_lock:
        default = _agent_cur()
        if oid not in _agent["ctx"]:
            _agent["ctx"][oid] = _agent_fresh(oid)
        _agent_apply(_agent["ctx"][oid])
        try:
            return fn()
        finally:
            _agent["ctx"][oid] = _agent_cur()
            _agent_apply(default)


_DATA_PATHS = re.compile(r"^/(?:api/(?:internal|regs|mcp/info)|api/regs/|regs/mcp|api/regs/mcp)")


def _before():
    p = request.path or ""
    if p.startswith("/api/org/") or p.startswith("/org-regs/") or not (_DATA_PATHS.match(p) or p.startswith("/regulations/")):
        return None
    oid = selected()
    if oid and oid == bundled_id():
        oid = ""                                         # 저장소 내규 그대로(의미 검색 색인까지 있는 판)
    if not oid:
        if require_pick():
            return jsonify({"success": False, "need_org": True, "error": "먼저 기관을 고르세요."}), 409
        return None
    if not ready(oid) and not warm(oid):
        return jsonify({"success": False, "org_not_ready": True, "org": oid,
                        "error": "기관 내규를 준비하는 중입니다. 잠시 뒤 다시 시도하세요."}), 409
    if request.method != "GET" and p.startswith("/api/regs/"):
        return jsonify({"success": False, "error": "ALIO 에서 불러온 기관 내규는 여기서 올리거나 지울 수 없습니다."}), 403
    if time.time() - _last_used(oid) > 60:
        touch(oid)
    _swap_lock.acquire()
    g._ng_org = (oid, _current())
    if oid not in _ctx:
        _ctx[oid] = _fresh(oid)
    _apply(_ctx[oid])
    return None


def _teardown(_exc=None):
    st = getattr(g, "_ng_org", None)
    if not st:
        return
    g._ng_org = None
    oid, default = st
    try:
        _ctx[oid] = _current()                           # 이 요청이 만든 기관 캐시를 남긴다
        _apply(default)
    finally:
        _swap_lock.release()


def register(app, N) -> None:
    """내규똑똑 앱(app, 모듈 N)에 기관 선택 주소를 붙인다."""
    import naegyu_chunks
    import reg_attach
    _mods.update({"server": N, "chunks": naegyu_chunks, "attach": reg_attach})
    _pristine.update({"server": _clone_all(_snap(N, _SERVER_KEYS)), "attach": _clone_all(_snap(reg_attach, _ATTACH_KEYS))})
    app.before_request(_before)
    app.teardown_request(_teardown)

    @app.route("/api/org/search")
    def org_search():
        q = (request.args.get("q") or "").strip()[:40]
        try:
            return jsonify({"success": True, "orgs": search_orgs(q)})
        except Exception as e:                           # noqa: BLE001
            return jsonify({"success": False, "error": f"ALIO 기관 목록을 받지 못했습니다({type(e).__name__})."}), 502

    @app.route("/api/org/status")
    def org_status():
        oid = valid_id(request.args.get("org")) or selected()
        base = {"success": True, "require_pick": require_pick(), "bundled": bundled_id(), "selected": oid}
        if not oid or oid == bundled_id():
            return jsonify({**base, "mode": "bundled" if not require_pick() else "pick", "done": not require_pick()})
        # 새로 뜬 서버(새로 고침마다 다른 인스턴스)에 아직 없더라도 다른 서버가 KV 에 남긴 내규가 있으면 먼저 채운다 —
        # 그러지 않으면 화면이 ‘처음 고른 기관’으로 알고 불러오기 창을 다시 띄운다
        if not ready(oid):
            try:
                warm(oid)
            except Exception:                            # noqa: BLE001 — 못 채우면 아래 상태대로(화면이 준비 창으로 이어 받음)
                pass
        return jsonify({**base, "mode": "org", **status(oid)})

    @app.route("/api/org/prepare", methods=["POST"])
    def org_prepare():
        b = request.get_json(silent=True) if request.is_json else None
        oid = valid_id((b or {}).get("org") if isinstance(b, dict) else "") or selected()
        if not oid:
            return jsonify({"success": False, "error": "기관 코드가 필요합니다."}), 400
        if N._stats_limited("org-prepare", 30):
            return jsonify({"success": False, "transient": True, "retry_after": 20,
                            "error": "요청이 너무 많습니다. 잠시 후 다시 시도하세요."}), 429
        retry = bool((b or {}).get("retry")) if isinstance(b, dict) else False
        if not _prep_sem.acquire(blocking=False):         # 다른 기관을 준비하는 중 — 화면은 잠시 뒤 다시 부른다
            return jsonify({"success": True, "busy": True, "retry_after": 5, **status(oid)})
        try:
            d = prepare(N, oid, retry_failed=retry)
            if d.get("busy"):                            # 같은 기관을 다른 창·요청이 준비하는 중
                d["retry_after"] = 3
            return jsonify({"success": True, **d})
        except ValueError as e:
            return jsonify({"success": False, "error": str(e)}), 404
        except Exception as e:                           # noqa: BLE001 — ALIO 연결·응답 오류: 화면이 잠시 뒤 이어서 부른다
            print(f"[org] 준비 실패({oid}): {type(e).__name__}: {str(e)[:120]}")
            return jsonify({"success": False, "transient": True, "retry_after": 10, **status(oid),
                            "error": "ALIO 응답이 늦거나 끊겼습니다. 받은 내규는 그대로 두고 잠시 뒤 이어서 받습니다."}), 503
        finally:
            _prep_sem.release()

    @app.route("/api/org/bundle")
    def org_bundle():
        """준비된 기관 내규를 서명한 묶음 조각으로 — 화면이 브라우저(IndexedDB)에 보관한다. ?org=&part="""
        oid = valid_id(request.args.get("org")) or selected()
        if not seal_key():
            return jsonify({"success": False, "disabled": True, "error": "브라우저 보관을 쓰지 않는 서버입니다."}), 404
        if not oid or not ready(oid):
            return jsonify({"success": False, "error": "준비된 기관이 아닙니다."}), 404
        try:
            part = max(0, int(request.args.get("part", "0")))
        except ValueError:
            part = 0
        if N._stats_limited("org-bundle", 120):
            return jsonify({"success": False, "error": "요청이 너무 많습니다. 잠시 후 다시 시도하세요."}), 429
        parts = bundle_parts(bundle_items(oid))
        if part >= len(parts):
            return jsonify({"success": True, "org": oid, "v": BUNDLE_V, "part": part, "parts": len(parts), "items": []})
        # 한글을 \\uXXXX 로 풀면 3배로 커진다 — 그대로(UTF-8) 보낸다
        r = Response(json.dumps({"success": True, "org": oid, "v": BUNDLE_V, "part": part, "parts": len(parts), "items": parts[part]},
                                ensure_ascii=False, separators=(",", ":")), mimetype="application/json")
        r.headers["Cache-Control"] = "no-store"
        return r

    @app.route("/api/org/seed", methods=["POST"])
    def org_seed():
        """브라우저가 보관한 묶음으로 서버를 채운다(본문: {items:[{d,s}]} — gzip 으로 줄여 보내도 된다). ?org="""
        oid = valid_id(request.args.get("org")) or selected()
        if not oid:
            return jsonify({"success": False, "error": "기관 코드가 필요합니다."}), 400
        if N._stats_limited("org-seed", 60):
            return jsonify({"success": False, "error": "요청이 너무 많습니다. 잠시 후 다시 시도하세요."}), 429
        raw = request.get_data(cache=False) or b""
        try:
            if raw[:2] == b"\x1f\x8b":
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as gz:
                    raw = gz.read(SEED_MAX + 1)
            if len(raw) > SEED_MAX:
                return jsonify({"success": False, "error": "묶음이 너무 큽니다."}), 413
            body = json.loads(raw.decode("utf-8"))
            items = body.get("items") if isinstance(body, dict) else None
            if not isinstance(items, list):
                raise ValueError
        except (ValueError, OSError, EOFError):
            return jsonify({"success": False, "error": "묶음을 읽지 못했습니다."}), 400
        try:
            return jsonify({"success": True, **seed(N, oid, items)})
        except PermissionError as e:
            return jsonify({"success": False, "disabled": True, "error": str(e)}), 404
        except ValueError as e:
            return jsonify({"success": False, "error": str(e)}), 404
        except Exception as e:                           # noqa: BLE001
            return jsonify({"success": False, "error": f"채우지 못했습니다({type(e).__name__})."}), 502

    @app.route("/org-regs/<oid>/<path:subpath>")
    def org_reg_file(oid, subpath):
        oid = valid_id(oid)
        root = os.path.realpath(os.path.join(org_dir(oid), "regulations")) if oid else ""
        p = os.path.realpath(os.path.join(root, subpath)) if root else ""
        if not root or not p.startswith(root + os.sep) or not os.path.isfile(p):
            return Response("없는 파일입니다.", status=404, mimetype="text/plain; charset=utf-8")
        from flask import send_file
        r = send_file(p)
        r.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'none'; object-src 'none'; frame-src 'none'; "
                                                "style-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'")
        r.headers["X-Content-Type-Options"] = "nosniff"
        return r
