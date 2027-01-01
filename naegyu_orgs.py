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
from html import escape as _html_escape
import concurrent.futures as cf
import copy
import json
import urllib.parse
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
# KV 는 '중계'만 — 오래 두는 곳은 사용자 브라우저(IndexedDB, _pcSave)다. 서버끼리 잠깐 나눠 쓰고, 안 쓰면 곧 사라진다.
# 브라우저에 둔 기관은 서버가 비어 있으면 브라우저가 올려 채운다(/api/org/seed) — ALIO 에서 다시 받지 않는다.
KV_TTL = float(os.environ.get("NAEGYU_KV_DAYS", "3")) * 86400    # KV 에 기관 변환본을 두는 기간 — 쓰는 기관은 warm 때마다 늘린다(안 쓰는 기관만 사라짐)
PREV_TTL = 2 * 86400                    # 이전 판 본문(비교용) — 다시 받을 수 있어 짧게
LIST_KEEP = KV_TTL                      # KV 에 목록을 남겨 두는 기간(변환본과 같게) — 하루 지난 목록으로도 새 서버를 채우고 뒤에서 새로 받는다
LIST_TTL = 24 * 3600                    # 기관 규정 목록(ALIO)을 다시 받는 주기 — KV 에 두어 서버끼리 같이 쓴다
MAX_PREP_ORGS = int(os.environ.get("NAEGYU_MAX_PREP_ORGS", "2"))   # 한 서버에서 동시에 준비하는 기관 수(ALIO·서버 부담)
MAX_ORGS = int(os.environ.get("NAEGYU_MAX_ORGS", "8"))             # 한 서버 임시 저장소에 두는 기관 수
ORG_IDLE = float(os.environ.get("NAEGYU_ORG_IDLE_H", "6")) * 3600  # 이 시간 동안 안 쓴 기관은 임시 저장소에서 지운다
PREPARE_BUDGET = float(os.environ.get("NAEGYU_PREPARE_BUDGET", "36"))   # 준비 한 번에 새 파일을 시작하는 시간(초) — +GRACE·저장까지 Vercel 60초 안
CONVERT_SLOTS = int(os.environ.get("NAEGYU_CONVERT_SLOTS", "2"))   # 동시에 '본문으로 바꾸는' 파일 수 — 변환은 CPU 일이라(파이썬 GIL)
                                        # 8개를 함께 돌리면 모두 느려져 마감을 넘기고 버려진다. 받기(네트워크)는 그대로 8개
CONCURRENCY = int(os.environ.get("NAEGYU_ORG_CONCURRENCY", "8"))   # 동시에 받는 파일 수 — 파일 하나는 거의 ALIO 응답 기다림(약 2초)이라 4→8로 약 2배 빠름
MAX_ORIG = 8 * 1024 * 1024              # 원본 파일은 이 크기까지만 보관(내려받기용)
KV_MAX = 900 * 1024                     # KV 값 하나의 상한(Upstash 요청 1MB)
BUNDLE_V = 1                            # 브라우저 보관 묶음 형식 — 변환 결과 모양이 바뀌면 올린다(예전 묶음은 받지 않음)
BUNDLE_PART = 1_000_000                 # 묶음 한 조각 크기(글자) — 한글 3바이트라 응답 약 3MB, Vercel 응답 상한(4.5MB) 안에
SEED_MAX = 40 * 1024 * 1024             # 브라우저가 올리는 묶음 한 번의 최대 크기(압축 푼 뒤)
PT_V = 4                                # PDF 읽기를 고치면 올린다(2: 점선 행·테두리 상자 안의 표·열 맞춤, 3: 쪽머리·쪽번호 떼기, 띄어쓰기, 4: 고르게 벌린 줄의 띄어쓰기)
FAIL_V = 3                              # 변환기를 고치면 올린다 — 예전 판에서 실패한 규정을 다시 시도(3: 큰 묶음 zip 받기)

# 요청 동안 기관 것으로 바꿔 끼우는 전역(모듈, 이름)
_SERVER_KEYS = ("REG_DIR", "REG_MANIFEST_PATH", "REG_URL_PREFIX", "_REG_MANIFEST", "_REG_FORMS_CACHE", "_REG_BODY_CACHE",
                "_REG_BODY_SIG", "_VEC_CACHE", "_VEC_BIN", "_VEC_META", "_INT_COMPACT_CNT", "_INTERNAL_LIST_CACHE",
                "_HIER_CACHE", "_ASK_CHUNKS", "_ASK_DF", "_ANNEX_CACHE", "_QUERY_CORPUS")
_CHUNK_KEYS = ("REG_DIR", "MANIFEST")
_ATTACH_KEYS = ("REG_DIR", "_CACHE")

_prep_sem = threading.BoundedSemaphore(max(1, MAX_PREP_ORGS))
_swap_lock = threading.RLock()          # 데이터 요청은 한 번에 하나씩(전역을 바꿔 끼우므로)
_org_locks: dict = {}
_ctx: dict = {}                         # 기관코드 → {모듈 이름: {전역 이름: 값}}
_pristine: dict = {}                    # 처음(아무 데이터도 읽기 전) 캐시 모양 — 새 기관 캐시를 만들 때 복사
_mods: dict = {}
_ctx_gen: dict = {}                     # 기관코드 → 캐시를 버린 횟수 — 버린 뒤 끝난 요청이 옛 캐시를 되돌려 놓지 않게


def _drop_ctx(oid: str) -> None:
    """그 기관의 요청용 캐시(화면·에이전트)를 버린다 — 목록이 바뀌었거나 지웠을 때.
    준비(prepare)는 _swap_lock 없이 이것을 부르므로, 그때 돌던 요청은 끝나며 캐시를 남기지 않는다(세대 번호로 가림)."""
    _ctx_gen[oid] = _ctx_gen.get(oid, 0) + 1
    _ctx.pop(oid, None)
    _agent["ctx"].pop(oid, None)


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
class _Timer:
    """NAEGYU_TIMING=1 이면 단계별 걸린 시간을 찍는다(새 인스턴스 첫 요청이 어디서 느린지 보기)."""

    def __init__(self, label: str):
        self.label, self.t0 = label, time.perf_counter()
        self.last, self.parts = self.t0, []

    def mark(self, name: str) -> None:
        now = time.perf_counter()
        self.parts.append((name, now - self.last))
        self.last = now

    def done(self, **extra) -> None:
        if os.environ.get("NAEGYU_TIMING") != "1":
            return
        body = " ".join(f"{n}={d * 1000:.0f}ms" for n, d in self.parts)
        more = " ".join(f"{k}={v}" for k, v in extra.items())
        print(f"[timing] {self.label} total={(time.perf_counter() - self.t0) * 1000:.0f}ms {body} {more}".rstrip(), flush=True)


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


def resolve_org(text: str) -> str:
    """MCP 도구의 agency 인자(기관명 또는 ALIO 기관코드) → 기관코드. 못 찾거나 후보가 여럿이면 LookupError(이유·후보)."""
    s = re.sub(r"\s+", " ", str(text or "")).strip()[:60]
    if not s:
        raise LookupError("agency 가 비었습니다. 기관명(예: 한국마사회)이나 ALIO 기관코드(예: C0046)를 넣으세요.")
    oid = valid_id(s)
    if oid:
        return oid
    key = re.sub(r"\s+", "", s)
    try:
        orgs = _alio().list_orgs()
    except Exception as e:                               # noqa: BLE001 — 알리오 연결 오류
        raise LookupError(f"알리오 기관 목록을 받지 못했습니다({type(e).__name__}). 잠시 뒤 다시 시도하세요.") from e
    exact = [o for o in orgs if re.sub(r"\s+", "", o["name"]) == key]
    if len(exact) == 1:
        return exact[0]["id"]
    hits = search_orgs(s, 12)
    if len(hits) == 1:
        return hits[0]["id"]
    if not hits:
        raise LookupError(f"알리오 공시 기관에서 '{s}'{'을' if _jong(s) else '를'} 찾지 못했습니다. "
                          "find_org 로 정확한 기관명을 확인하세요.")
    cand = ", ".join(f"{h['name']}({h['id']})" for h in hits[:10])
    raise LookupError(f"'{s}'{'으로' if _jong(s) else '로'} 찾은 기관이 여러 곳입니다: {cand}. "
                      "agency 에 정확한 기관명이나 기관코드를 넣어 다시 부르세요.")


def _jong(word: str) -> bool:
    ch = str(word or "").rstrip()[-1:]
    return "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 != 0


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
        _kv_put(N, oid, "list", out, ttl=LIST_KEEP)        # 새것인지는 저장 시각(at)으로 본다 — 하루 지난 목록도 남겨 두어야 새 서버가 그것으로 채운다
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
    # 목록(list.json)이 없는 폴더(없는 기관 코드·받다 만 것)를 먼저 지운다 — 새로 생겼다고 실제 기관 변환본을 밀어내지 않게
    ids.sort(key=lambda d: (os.path.isfile(os.path.join(org_dir(d), "list.json")), _last_used(d)))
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
                _drop_ctx(oid)
            gone.append(oid)
        finally:
            lk.release()
    return gone


# ── 변환·저장 ────────────────────────────────────────────────────────────────
_SUR = re.compile(r"[\ud800-\udfff]")


def _nosur(t: str) -> str:
    """HWP 본문 추출에서 섞이는 짝 없는 서로게이트(\\ud800 등) — 파일·응답에 쓸 수 없어 뺀다.
    글꼴 전용 기호(빈 네모로 보이는 것)도 일반 기호로 바꾼다."""
    return _alio().plain_symbols(_SUR.sub("", t or ""))

def _key(r: dict) -> str:
    return f"{r['idx']}:{r.get('mod', '')}"


def _kv_on(N) -> bool:
    return bool(getattr(N, "_STATS_URL", ""))


KV_BATCH = 20                           # 파이프라인 한 번에 읽는 키 수(값 하나 수십 KB — 응답이 1MB 를 넘지 않게)
KV_WORKERS = int(os.environ.get("NAEGYU_KV_WORKERS", "8"))   # KV 를 동시에 부르는 수(새 인스턴스 첫 요청 — 왕복 지연을 겹친다)


def _pool_map(fn, args: list) -> list:
    """fn 을 args 마다 동시에(최대 KV_WORKERS) — 결과 순서는 args 그대로. 하나라도 예외면 그 예외를 올린다."""
    if len(args) <= 1:
        return [fn(a) for a in args]
    with cf.ThreadPoolExecutor(max_workers=max(1, min(KV_WORKERS, len(args)))) as ex:
        return list(ex.map(fn, args))


def _kv_get(N, oid: str, keys: list) -> dict:
    if not keys or not _kv_on(N):
        return {}
    out = {}

    def one(part):
        try:
            return part, N._redis([["GET", f"ng:{oid}:{k}"] for k in part])
        except Exception as e:                           # noqa: BLE001 — 한 묶음을 못 읽어도 나머지는 쓴다(없는 것은 다음에)
            print(f"[org] KV 읽기 실패: {type(e).__name__}")
            return part, []

    for part, res in _pool_map(one, [keys[i:i + KV_BATCH] for i in range(0, len(keys), KV_BATCH)]):
        for k, v in zip(part, res or []):
            if v:
                try:
                    out[k] = json.loads(zlib.decompress(base64.b64decode(v)).decode("utf-8"))
                except Exception:
                    pass
    return out


def _r2():
    try:
        import r2_store
    except ImportError:                                  # requests 가 없는 환경 등
        return None
    return r2_store if r2_store.on() else None


def _r2_key(oid: str, base: str, sha: str) -> str:
    return f"ng/{oid}/{base.replace(':', '-')}-{sha[:16]}.gz"


def _kv_put_parts(N, oid: str, base: str, raw: bytes, max_parts: int, ttl: float = KV_TTL) -> dict | None:
    """큰 값(이미 압축한 바이트)을 둔다 → 목차 {parts, sha(, r2)} | None(너무 큼).
    R2 가 켜져 있으면 R2 객체 하나로(KV 에는 목차만), 아니면 KV_MAX 조각으로 나눠 KV 에(Upstash 요청 1MB), 동시에."""
    sha = hashlib.sha256(raw).hexdigest()
    R2 = _r2()
    if R2 is not None:
        key = _r2_key(oid, base, sha)
        try:
            if R2.put(key, raw):
                return {"parts": 0, "sha": sha, "r2": key, "size": len(raw)}
        except Exception as e:                           # noqa: BLE001 — R2 장애는 아래에서 제한적으로 처리
            print(f"[org] R2 쓰기 실패({oid} {base}): {str(e)[:120]}")
        # Only a tiny search index may fall back; never duplicate a full pack.
        if base != DERIVED_KEY or len(raw) > 32 * 1024:
            return None
        ttl = min(ttl, 900)
    # Immutable generations also prevent concurrent derived-index part overwrite.
    if base == DERIVED_KEY:
        base = f"{base}:{sha[:24]}"
    b64 = base64.b64encode(raw).decode()
    parts = [b64[i:i + KV_MAX] for i in range(0, len(b64), KV_MAX)] or [""]
    if len(parts) > max_parts:
        return None
    t = str(int(ttl))

    results = _pool_map(lambda iv: N._redis([["SET", f"ng:{oid}:{base}:{iv[0]}", iv[1], "EX", t]]),
                        list(enumerate(parts)))
    if any(reply != ["OK"] for reply in results):
        return None
    return {"parts": len(parts), "sha": sha, "base": base}


def _kv_get_parts(N, oid: str, base: str, meta, max_parts: int) -> bytes | None:
    """_kv_put_parts 로 둔 것(R2 객체 또는 KV 조각)을 받는다. 빠지거나 지문(sha)이 다르면 None."""
    if isinstance(meta, dict) and isinstance(meta.get("r2"), str) and meta.get("sha"):
        R2 = _r2()
        if R2 is None or not meta["r2"].startswith(f"ng/{oid}/"):
            return None
        try:
            raw = R2.get(meta["r2"])
        except Exception as e:                           # noqa: BLE001
            print(f"[org] R2 읽기 실패({base}): {str(e)[:120]}")
            return None
        return raw if raw and hashlib.sha256(raw).hexdigest() == meta["sha"] else None
    try:
        n = int((meta or {}).get("parts") or 0)
    except (TypeError, ValueError, AttributeError):
        return None
    if not isinstance(meta, dict) or not 0 < n <= max_parts or not meta.get("sha"):
        return None
    stored_base = meta.get("base", base)
    if not isinstance(meta.get("sha"), str) or not isinstance(stored_base, str):
        return None
    if stored_base != base and not (base == DERIVED_KEY and stored_base == f"{base}:{meta['sha'][:24]}"):
        return None
    base = stored_base
    try:
        res = _pool_map(lambda i: N._redis([["GET", f"ng:{oid}:{base}:{i}"]])[0], list(range(n)))
        if any(not v for v in res):
            return None
        raw = base64.b64decode("".join(res))
    except Exception as e:                               # noqa: BLE001
        print(f"[org] KV 조각 읽기 실패({base}): {type(e).__name__}")
        return None
    return raw if hashlib.sha256(raw).hexdigest() == meta.get("sha") else None


def _kv_value(item: dict) -> str:
    return base64.b64encode(zlib.compress(json.dumps(item, ensure_ascii=False).encode("utf-8"), 6)).decode()


def _kv_put(N, oid: str, k: str, item: dict, ttl: float = KV_TTL) -> bool:
    """값 하나 쓰기 — 썼으면 True(실패·너무 큼은 False, 예외는 내지 않는다)."""
    if not _kv_on(N):
        return False
    try:
        v = _kv_value(item)
        if len(v) <= KV_MAX:
            return N._redis([["SET", f"ng:{oid}:{k}", v, "EX", str(int(ttl))]]) == ["OK"]
    except Exception as e:
        print(f"[org] KV 쓰기 실패: {type(e).__name__}: {str(e)[:120]}")
    return False


# 용량 초과 시 다른 기관을 자동 삭제하지 않는다. 실패한 캐시 쓰기는 조용히 건너뛴다.

_conv_sem = threading.BoundedSemaphore(max(1, CONVERT_SLOTS))
_late_lock = threading.RLock()            # 이미 끝난 Future 에 콜백을 달면 그 자리에서 불린다(같은 스레드가 다시 잡음)
_INFLIGHT: dict = {}                    # (기관, 규정 키) → 아직 도는 변환(Future) — 마감에 잘린 준비가 남긴 것도 끝까지 돈다
_LATE: dict = {}                        # (기관, 규정 키) → (끝난 시각, 결과) — 마감 뒤에 끝난 변환을 버리지 않고 다음 준비가 쓴다
LATE_TTL = 600.0

_STAGE: dict = {}                       # (기관, 규정 키) → 지금 단계 — 시간 안에 못 끝낸 파일이 어디서 막혔는지 실패 기록에 남긴다


def _stage_note(oid: str, r: dict) -> str:
    st = _STAGE.get((oid, _key(r))) or {}
    if not st:
        return ""
    bits = [st.get("stage", "")]
    if st.get("ext"):
        bits.append(st["ext"])
    if st.get("size"):
        bits.append(f"{st['size'] / (1024 * 1024):.1f}MB")
    return " · ".join(b for b in bits if b)


def _convert(N, oid: str, r: dict, deadline: float) -> dict:
    """ALIO 현행본 파일 하나 → {entry, html, text, orig_name, orig}(내규똑똑 업로드와 같은 변환기)."""
    A = _alio()
    title = r["title"].strip()
    sk = (oid, _key(r))
    _STAGE[sk] = {"stage": "첨부 목록 받는 중"}
    files = A.rule_files(r, deadline)
    pick = A.pick_latest(files)
    if not pick:
        raise ValueError("첨부 파일 없음")
    fname = pick.get("fileName") or f"{title}.bin"
    ext = os.path.splitext(fname)[1].lower() or ".bin"
    category = N._guess_reg_category(title)
    meta = {"category": category, "revision": _revision(r.get("enf", "")), "effective_date": r.get("enf", ""),
            "department": "", "note": f"ALIO 공시본(시행 {r.get('enf', '')})", "uploader": "ALIO", "uploaded_at": N._now_kst()}
    _STAGE[sk] = {"stage": "파일 받는 중", "ext": ext}
    with A.big_scope():                                  # 큰 파일은 받고 읽는 동안 이 서버에서 하나만(메모리)
        resp, raw = A._request("GET", f"/download/rulefiledown.json?fileNo={pick['fileNo']}", binary=True, deadline=deadline)
        if re.search(r"text/html|application/json", (getattr(resp, "headers", None) or {}).get("content-type", ""), re.I):
            raise A.AlioError("SCHEMA", "알리오가 파일 대신 안내 페이지를 돌려주었습니다.")   # 일시 오류 — 영구 실패로 굳히지 않는다
        _STAGE[sk] = {"stage": "변환 차례 기다리는 중", "ext": ext, "size": len(raw)}
        # 받은 파일은 마감이 지나도 끝까지 바꾼다(결과는 _LATE 에 남아 다음 준비가 쓴다 — 받은 것을 버리고 다시 받지 않게)
        with _conv_sem:
            _STAGE[sk] = {"stage": "본문으로 바꾸는 중", "ext": ext, "size": len(raw)}
            conv = _file_conv(N, title, fname, raw, meta)
        inzip = A.zip_older(fname, raw)                  # 연혁을 한 묶음(zip)에 모두 넣어 올린 기관 — 그 안의 이전 판
        if len(raw) > MAX_ORIG:
            raw = b""
    _STAGE.pop(sk, None)
    entry = {"title": title, "category": category, "revision": meta["revision"], "effective_date": r.get("enf", ""),
             "searchable": bool(conv.get("text")), "source": "ALIO", "alio_idx": r["idx"], "alio_mod": r.get("mod", ""),
             "alio_title": title, "uploader": "ALIO", "uploaded_at": meta["uploaded_at"], "orig_ext": ext,
             "alio_prev": _prev_list(A, files, pick, inzip)}
    if ext in (".hwp", ".zip"):
        if ext == ".zip":
            entry["pt"] = PT_V                              # 묶음 안의 가장 나중 판을 고르고 이전 판 목록을 적음 — _stale_ptable
        entry["tb"] = 1                                  # 표를 표로 읽는 변환(hwp5.hwp_blocks) — _stale
    if ext == ".pdf":
        entry["pt"] = PT_V                                  # 표를 표로 읽음(pdf_tables) — _stale_ptable
        entry["sp"] = 1                                  # 띄어쓰기를 되살리는 추출기(hwp5.pdf_respace)로 뽑음 — _stale_pdf
    return {"entry": entry, "html": _nosur(conv.get("view_html", "")), "text": _nosur(conv.get("text", "")),
            "orig": raw}


def _submit(ex, N, oid: str, r: dict, deadline: float):
    """변환을 맡기고, 끝나면(마감 뒤라도) 결과를 _LATE 에 남긴다. 같은 파일이 이미 돌고 있으면 그것을 돌려준다."""
    sk = (oid, _key(r))
    with _late_lock:
        f = _INFLIGHT.get(sk)
        if f is not None and not f.done():
            return f
        f = ex.submit(_convert, N, oid, r, deadline)
        _INFLIGHT[sk] = f
        return _watch(f, sk)


def _late_expire(now: float) -> None:
    for sk in [x for x, (t, _) in _LATE.items() if now - t > LATE_TTL]:
        _LATE.pop(sk, None)


def _late_claim(oid: str, k: str, fut) -> None:
    """준비가 제때 받은 결과 — _LATE 에 남지 않게 표시한다(콜백이 결과를 쓰기 전·후 어느 쪽이어도)."""
    with _late_lock:
        fut._ng_taken = True
        _LATE.pop((oid, k), None)


def _watch(f, sk):
    def _done(fut, sk=sk):
        with _late_lock:
            if _INFLIGHT.get(sk) is fut:
                _INFLIGHT.pop(sk, None)
            _late_expire(time.time())
            if not getattr(fut, "_ng_taken", False) and not fut.cancelled() and fut.exception() is None:
                _LATE[sk] = (time.time(), fut.result())
    f.add_done_callback(_done)
    return f


def _late_take(oid: str, k: str):
    """마감 뒤에 끝난 변환 결과 하나를 꺼낸다(없으면 None). 오래된 것은 버린다."""
    with _late_lock:
        _late_expire(time.time())
        got = _LATE.pop((oid, k), None)
    return got[1] if got else None


def _file_conv(N, title: str, fname: str, raw: bytes, meta: dict, member: str = "") -> dict:
    """규정 파일 → 내규똑똑 변환 결과 {view_html, text}(현행본·이전 판이 같은 길로 글을 뽑아야 비교가 맞다)."""
    A = _alio()
    conv = None
    fname, raw = A.unzip_rule(fname, raw, member)                 # 묶음(zip)은 안의 본문 파일로 — 표·쪽머리 처리도 그 형식대로
    ext = os.path.splitext(fname)[1].lower()
    if ext in (".hwpx", ".docx", ".hwp"):
        try:
            if ext == ".hwp":                             # 구형 HWP 도 표를 표로(hwp5.hwp_blocks)
                import reg_import
                conv = reg_import._convert_upload(fname, raw, title, meta)
            else:
                conv = N._convert_upload(fname, raw, title, meta)
        except Exception:
            conv = None
    if ext == ".pdf":                                     # 표 선이 있는 PDF 는 표를 표로(pdf_tables) — 칸이 붙어 금액을 잘못 읽지 않게
        blocks = A.pdf_blocks(raw, title)
        if any(b["type"] == "table" for b in blocks):
            text = _nosur(A.pdf_blocks_text(blocks))
            conv = {"view_html": N._blocks_to_view_html(title, meta, blocks, orig_name=f"{title}.txt"), "text": text}
    if not conv or not conv.get("text"):
        text = _nosur(A.file_text(fname, raw))            # 구형 HWP·PDF·압축 파일도 본문을 뽑는다
        if ext == ".pdf":
            text = A.pdf_tidy(text, title)  # '여비규정611-4' 쪽머리·'인사0100 - 11' 쪽 꼬리말
        conv = N._convert_upload(f"{title}.txt", (text or "").encode("utf-8"), title, meta) if (text or "").strip() else \
            {"view_html": f"<!doctype html><meta charset=utf-8><title>{_html_escape(title)}</title><p>본문을 읽지 못했습니다. 원본 파일을 내려받아 보세요.</p>",
             "text": ""}
    return conv


PREV_MAX = 15                           # 이전 판 목록은 최근 것부터 이만큼


def _prev_list(A, files: list, pick, inzip: list | None = None) -> list:
    """ALIO 상세 페이지의 이전 판 파일 → [{fileNo, fileName, label}] (본문은 비교할 때 받는다)."""
    got = [{"fileNo": str(pick["fileNo"]), "fileName": n, "label": A.version_label(n), "member": n} for n in inzip or []]
    return (got + [{"fileNo": str(f["fileNo"]), "fileName": f.get("fileName", ""), "label": A.version_label(f.get("fileName", ""))}
                   for f in A.older_files(files, pick)])[:PREV_MAX]


# ── 이전 판과 비교 — ALIO 상세 페이지에 함께 올라온 예전 판 파일을 비교할 때 받아 본문을 뽑는다 ──
#  · 준비 때는 파일 목록(manifest 의 alio_prev)만 적어 두고, 본문은 처음 비교할 때 받아 기관 폴더(prev/)와 KV 에 둔다
#  · alio_prev 가 없는 예전 준비본은 비교할 때 상세 페이지를 다시 읽어 목록을 만든다
#  · 기관 데이터 바꿔 끼우기(_swap_lock) 없이 기관 폴더 파일만 읽는다 — ALIO 를 받는 동안 다른 요청을 붙잡지 않게
COMPARE_BUDGET = 25.0
_prev_files_cache: dict = {}


def _find_entry(man: list, name: str):
    k = re.sub(r"\s+", "", name or "")
    return next((m for m in man if re.sub(r"\s+", "", m.get("title", "")) == k), None) \
        or next((m for m in man if re.sub(r"\s+", "", m.get("alio_title", "")) == k), None)


def _alio_rule(oid: str, m: dict) -> dict:
    lst = _read_json(os.path.join(org_dir(oid), "list.json")) or {}
    row = next((r for r in lst.get("regs") or [] if str(r.get("idx")) == str(m.get("alio_idx"))), None) or {}
    return {"orgId": oid, "idx": str(m.get("alio_idx") or ""), "category": row.get("category", ""),
            "table": row.get("table") or "COMM_RULE", "idxName": row.get("idxName") or "RULE_NO",
            "mod": m.get("alio_mod") or row.get("mod", "")}


def prev_versions(oid: str, m: dict, deadline: float) -> list:
    v = m.get("alio_prev")
    if isinstance(v, list):
        return v
    ck = (oid, m.get("alio_idx"), m.get("alio_mod"))
    if ck not in _prev_files_cache:
        A = _alio()
        files = A.rule_files(_alio_rule(oid, m), deadline)
        v = _prev_list(A, files, A.pick_latest(files))
        if len(_prev_files_cache) >= 2000:
            _prev_files_cache.clear()
        _prev_files_cache[ck] = v
        return v
    return _prev_files_cache.get(ck) or []


def prev_text(N, oid: str, m: dict, f: dict, deadline: float) -> str:
    no = re.sub(r"\D", "", str(f.get("fileNo") or ""))
    if not no:
        raise ValueError("이전 판 파일 번호가 올바르지 않습니다.")
    # 이전 PDF 글은 재결합 과정에서 쪽 번호와 이어진 날짜 숫자가 이미 사라졌을 수 있다.
    # 예전 판을 실제 비교할 때만 새 변환본을 한 번 만들고, 기존 자료·다른 형식의 캐시는 건드리지 않는다.
    fn = str(f.get("fileName") or "").lower()
    pdf_version = "-pdf5" if fn.endswith(".pdf") else "-tb" if fn.endswith((".hwp", ".zip")) else ""   # tb: 표를 '칸 | 칸'으로
    member = str(f.get("member") or "")                  # 묶음(zip) 안의 이전 판 — 파일 번호가 현행본과 같아 이름으로 가른다
    if member:
        pdf_version = "-" + hashlib.md5(member.encode("utf-8")).hexdigest()[:10] + pdf_version
    path = os.path.join(org_dir(oid), "regulations", m.get("slug", ""), "prev", f"alio-{no}{pdf_version}.txt")
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        pass
    kk = f"prev:{no}{pdf_version}"
    got = _kv_get(N, oid, [kk]).get(kk) if N is not None else None
    if isinstance(got, dict) and isinstance(got.get("text"), str):
        text = got["text"]
    else:
        A = _alio()
        title = m.get("title") or "규정"
        meta = {"category": m.get("category", ""), "revision": f.get("label", ""), "effective_date": "", "department": "",
                "note": "ALIO 이전 판", "uploader": "ALIO", "uploaded_at": ""}
        with A.big_scope():
            _, raw = A._request("GET", f"/download/rulefiledown.json?fileNo={no}", binary=True, deadline=deadline)
            text = _nosur(_file_conv(N, title, f.get("fileName") or f"{title}.bin", raw, meta, **({"member": member} if member else {})).get("text") or "")
            del raw
        if A.pdf_scrambled(text):
            text = A.pdf_unscramble(text)
        if not text.strip():
            raise ValueError("이전 판 파일에서 본문을 읽지 못했습니다(스캔 문서 등). ALIO 원문으로 확인하세요.")
        if N is not None:
            _kv_put(N, oid, kk, {"text": text}, ttl=PREV_TTL)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    except OSError:
        pass
    return text


def compare(N, oid: str, name: str, i) -> tuple:
    """고른 기관 내규의 이전 판(ALIO)과 현행 본문 → (응답, 상태 코드). 모양은 /api/internal/compare 와 같다."""
    man = _read_json(os.path.join(org_dir(oid), "manifest.json"), []) or []
    m = _find_entry(man, name)
    if not m:
        return {"error": "해당 규정을 찾을 수 없습니다."}, 404
    deadline = time.time() + COMPARE_BUDGET
    vers = prev_versions(oid, m, deadline)
    title = m.get("title", name)
    if not vers:
        return {"success": True, "title": title, "versions": [],
                "error": "ALIO 에 이전 판 파일이 올라와 있지 않습니다(현행본만 공시)."}, 200
    try:
        i = int(i if i not in (None, "") else 0)
    except (TypeError, ValueError):
        return {"error": "i 값이 올바르지 않습니다."}, 400
    if not 0 <= i < len(vers):
        return {"error": "그 이력에는 이전 판 본문이 없습니다."}, 404
    try:
        with open(os.path.join(org_dir(oid), "regulations", m.get("slug", ""), "text.txt"), encoding="utf-8") as fh:
            new = fh.read()
    except OSError:
        new = ""
    if not new.strip():
        return {"error": "현행본 본문을 읽지 못해 비교할 수 없습니다."}, 404
    old = prev_text(N, oid, m, vers[i], deadline)
    A = _alio()
    warning = A.src_warn(old) or A.src_warn(new)
    if str(m.get("orig_ext") or "").lower() == ".pdf" and A.pdf_has_joined_running_head(new, title):
        # 기존 준비본에 실제로 쪽머리 흔적이 있을 때만, 이미 보관 중인 원본에서 읽는다.
        # 비교 요청이 기관 자료를 다시 쓰거나 현행 PDF를 ALIO에서 추가 다운로드하지 않는다.
        try:
            with open(os.path.join(org_dir(oid), "regulations", m.get("slug", ""), "original.pdf"), "rb") as fh:
                raw = fh.read(MAX_ORIG + 1)
            if not raw or len(raw) > MAX_ORIG:
                raise ValueError("비교용 원본을 읽지 못했습니다.")
            new = _file_conv(N, title, f"{title}.pdf", raw, {}).get("text") or ""
            if A.pdf_has_joined_running_head(new, title):
                raise ValueError("쪽머리가 본문에 남아 있습니다.")
            warning = A.src_warn(old) or A.src_warn(new)
        except (OSError, ValueError, A.AlioError):
            warning = "현행 PDF의 쪽머리가 본문에 섞여 안전하게 비교할 수 없습니다. ALIO 원문을 대조하세요."
    out = [{"i": k, "revision": A.version_label(v.get("fileName", "")) or f"{k + 1}번째 이전 판", "replaced_at": ""}
           for k, v in enumerate(vers)]
    return {"success": True, "title": title, "versions": out, "source": "ALIO", "warning": warning,
            "old": {"i": i, "revision": out[i]["revision"], "replaced_at": "", "text": old},
            "new": {"revision": m.get("revision", ""), "text": new}}, 200


def _stale_pdf(item) -> bool:
    """띄어쓰기를 되살리기 전에 뽑은 PDF 본문('경주마관계자의준수의무')이면 True — 원본에서 다시 뽑아야 고쳐진다
    (글만으로는 낱말 사이를 알 수 없다). KV·묶음·브라우저에 둔 것을 쓰지 않고 ALIO 에서 한 번 다시 받는다."""
    if not isinstance(item, dict):
        return False
    e = item.get("entry") or {}
    if str(e.get("orig_ext") or "").lower() != ".pdf" or e.get("sp"):
        return False
    import hwp5
    return hwp5._space_starved(item.get("text") or "")


def _repair(item: dict) -> dict:
    """한/글에서 인쇄한 PDF 처럼 조 머리가 “제 조 목적1 ( )”로 뽑힌 글을 제1조(목적)으로 고치고,
    PDF 공시본 맨 앞의 목차·쪽머리를 뗀다(목차의 '부칙'·'제1조 목적'을 본문으로 잡지 않게).
    예전에 변환해 둔 것(KV·브라우저 묶음)도 불러올 때 고쳐지도록 저장 직전에 한 번 더 본다(이미 고친 글은 그대로)."""
    A = _alio()
    t = item.get("text") or ""
    e = item.get("entry") or {}
    ht = item.get("html") or ""
    if A.plain_symbols(t) != t or A.plain_symbols(ht) != ht:
        t = A.plain_symbols(t)
        item = {**item, "text": t, "html": A.plain_symbols(ht)}
    fixed = A.pdf_unscramble(t) if A.pdf_scrambled(t) else t
    if str(e.get("orig_ext") or "").lower() == ".pdf":   # PDF 공시본 — 맨 앞 목차·쪽머리('여비규정611-4')를 뗀다
        fixed = A.pdf_tidy(fixed, str(e.get("title") or ""))
    fixed = A.drop_toc_block(fixed)                      # '목 차' 아래 조 머리만 늘어선 목차(한/글 공시본도)
    if fixed == t:
        return item
    html = item.get("html") or ""
    if '<div class="tbl-wrap">' in html or str(e.get("orig_ext") or "").lower() in (".hwpx", ".docx") and "<p>목" in html:
        return {**item, "text": _nosur(fixed), "html": _nosur(A.html_drop_toc(html))}   # 표·서식이 있는 화면은 다시 만들지 않고 목차만 뗀다
    N = _mods.get("server")
    if N is not None:
        try:
            meta = {k: e.get(k, "") for k in ("category", "revision", "effective_date", "uploader", "uploaded_at")}
            meta.update({"department": "", "note": f"ALIO 공시본(시행 {e.get('effective_date', '')})"})
            html = N._convert_upload(f"{e.get('title') or '규정'}.txt", fixed.encode("utf-8"), e.get("title") or "규정", meta).get("view_html") or html
        except Exception:                                # noqa: BLE001 — 화면 글은 못 고쳐도 조문 글은 고친다
            pass
    return {**item, "text": _nosur(fixed), "html": _nosur(html)}


def _stale_table(item) -> bool:
    """표를 읽기 전에 바꾼 한/글(HWP)·묶음 본문 가운데 표가 칸마다 한 줄로 풀린 것 — 원본에서 다시 바꿔야 표가 된다."""
    e = item.get("entry") or {} if isinstance(item, dict) else {}
    if e.get("tb") or str(e.get("orig_ext") or "").lower() not in (".hwp", ".zip"):
        return False
    run = 0
    for ln in (item.get("text") or "").split("\n"):
        ln = ln.strip()
        if not ln:
            continue
        run = run + 1 if len(ln) <= 14 and not _UNIT_HEAD.match(ln) else 0
        if run >= 12:
            return True
    return False


_UNIT_HEAD = re.compile(r"제\s*\d+|부\s*칙|[①-⑳]|\d+(?:의\d+)?\s*[.)]|[가-하]\s*[.)]|[\[<(]?\s*(?:별표|별지)")


# 표가 풀린 글의 자취 — 별표 머리, '(단위: 원)', '구분 S등급 …'(“구분한다” 같은 문장은 아님), 숫자만 잇따라 나오는 줄
_TABLE_HINT = re.compile(r"(?m)^\s*[\[<【(〔]?\s*별\s*표|[(（]\s*단위\s*[:：]|(?:^|[\s>】])구\s?분\s+[^\s.,]{1,12}\s+[^\s.,]{1,12}|(?:\s[\d,]+(?:\.\d+)?%?){5}")

# 쪽머리·쪽번호가 글에 섞였거나(“인사규정- 2 -을”, 홀로 선 “- 3 -”) 띄어쓰기가 사라진 글
_RUN_HINT = re.compile(r"(?<![\d-])-\s?\d{1,3}\s?-(?![\d-])|[가-힣]{14}")


def _stale_ptable(item) -> bool:
    """PDF·묶음(zip)을 예전 방식으로 바꾼 것 — 표가 한 줄로 풀려 금액과 다음 칸 번호가 붙었거나,
    묶음에서 가장 큰 파일을 골라 옛 판이 현행으로 들어갔을 수 있다.
    _stale 과 달리 쓰던 것을 그대로 보이고(목록에서 빠지면 안 된다) 새로 바꾼 것이 생기면 갈아 끼운다(refresh)."""
    e = item.get("entry") or {} if isinstance(item, dict) else {}
    ext = str(e.get("orig_ext") or "").lower()
    if int(e.get("pt") or 0) >= PT_V or ext not in (".pdf", ".zip"):
        return False
    text = item.get("text") or ""
    return ext == ".zip" or bool(_TABLE_HINT.search(text) or _RUN_HINT.search(text))


def _stale(oid: str, item) -> bool:
    """옛 변환본이라 ALIO 에서 다시 받을 것. 표가 풀린 것은 곁에 남겨 두었다가 다시 받지 못하면 그대로 쓴다."""
    if _stale_pdf(item):
        return True
    if not _stale_table(item):
        return False
    e = item["entry"]
    try:
        p = _stash_path(oid, f"{e.get('alio_idx')}:{e.get('alio_mod', '')}")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        _write_json(p, {k: item.get(k) or "" for k in ("entry", "html", "text")})
    except OSError:
        return False                                     # 남겨 둘 수 없으면 있는 것을 쓴다
    return True


def _stash_path(oid: str, key: str) -> str:
    return os.path.join(org_dir(oid), "stale", hashlib.md5(key.encode("utf-8")).hexdigest() + ".json")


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
    e.pop("ref", None)
    if _stale_ptable(item):
        e["ref"] = 1                                     # 보이기는 하되 뒤에서 새로 바꿀 것 — refresh()
    e.update({"slug": slug, "html": f"{base}/index.html", "pdf": ""})
    if item.get("orig"):
        with open(os.path.join(d, "original" + e.get("orig_ext", ".bin")), "wb") as f:
            f.write(item["orig"])
        e["original"] = f"{base}/original{e.get('orig_ext', '.bin')}"
    return e


# ── 실패 분류 — 일시 오류(연결·시간 초과·5xx)는 다음 준비 때 다시, 파일 자체 문제(첨부 없음·읽을 수 없는 형식)는 바로 실패 ──
TEMP_TRIES = int(os.environ.get("NAEGYU_TEMP_TRIES", "3"))   # 일시 오류를 이만큼 겪은 파일은 '읽지 못한 파일'로 보인다(다시 시도로 풀림)
START_MIN = 8.0                         # 남은 시간이 이보다 적으면 새 파일을 시작하지 않는다(받다가 끊기면 헛일)
QUICK_BUDGET = float(os.environ.get("NAEGYU_QUICK_BUDGET", "16"))   # 화면이 짧게 나눠 부를 때(quick) 한 번의 시간(초) — 40초 넘게 답이 없으면
                                        # 휴대폰에서 연결이 끊기고, 진행도 0으로 멈춘 것처럼 보인다
PREPARE_WALL = float(os.environ.get("NAEGYU_PREPARE_WALL", "50"))   # 준비 한 번의 전체 상한(초) — 받기·저장·색인·묶음까지(Vercel 60초 안)
GRACE = 5.0                             # 마감 뒤 이미 받는 중인 파일을 이만큼 더 기다린다(운영 측정: 마감 뒤 저장·KV 에 수 초 — 36+5+여유 < 60)
_PERM_KINDS = ("NO_FILE", "PARSE", "GONE", "BIG")   # BIG: 받을 수 있는 크기를 넘는 파일 — 다시 받아도 같다


def _transient(e: BaseException) -> bool:
    kind = getattr(e, "kind", "")
    if kind in _PERM_KINDS:
        return False
    if kind in ("NETWORK", "HTTP", "TIMEOUT", "SCHEMA", "BUSY") or isinstance(e, (TimeoutError, ConnectionError, OSError, cf.TimeoutError)):
        return True
    return "시간" in str(e) or "연결" in str(e)


def _final(v: dict) -> bool:
    """더 이상 저절로 다시 받지 않는 실패(화면에 '읽지 못한 파일'로 보임)."""
    return v.get("kind") != "temp" or int(v.get("tries", 0)) >= TEMP_TRIES


def _load_failed(fp: str) -> dict:
    return {k: v for k, v in (_read_json(fp, {}) or {}).items() if isinstance(v, dict) and v.get("v") == FAIL_V}


def _alio_url(r: dict) -> str:
    try:
        A = _alio()
        return A.BASE + A.detail_url({"orgId": r.get("orgId", ""), "idx": r.get("idx", ""), "table": r.get("table"),
                                      "idxName": r.get("idxName"), "category": r.get("category", "")})
    except Exception:                                    # noqa: BLE001 — 링크는 덤
        return ""


def status(oid: str) -> dict:
    man = _read_json(os.path.join(org_dir(oid), "manifest.json"), []) or []
    lst = _read_json(os.path.join(org_dir(oid), "list.json"))
    failed = _load_failed(os.path.join(org_dir(oid), "failed.json"))
    have = {f"{m.get('alio_idx')}:{m.get('alio_mod', '')}" for m in man}
    regs = (lst or {}).get("regs") or []
    cur = {_key(r) for r in regs}
    byk = {_key(r): r for r in regs}
    final = {k: v for k, v in failed.items() if _final(v) and k in cur and k not in have}
    big = {k: final.pop(k) for k in [k for k, v in final.items() if v.get("kind") == "big"]}   # 용량이 커서 받지 않은 규정
    retrying = sum(1 for k, v in failed.items() if not _final(v) and k in cur and k not in have)
    total = len(regs)
    ready_n = len([m for m in man if f"{m.get('alio_idx')}:{m.get('alio_mod', '')}" in cur]) if lst else len(man)
    done = bool(lst) and ready_n + len(final) + len(big) >= total
    return {"org": (lst or {}).get("org") or {"id": oid}, "total": total, "ready": ready_n,
            "failed": [{"title": v.get("title", ""), "error": v.get("error", ""), "key": k,
                        "url": _alio_url(byk[k]) if k in byk else "",
                        "kind": "temp" if v.get("kind") == "temp" else "perm"} for k, v in final.items()],
            "too_big": [{"title": v.get("title", ""), "error": v.get("error", ""), "url": v.get("url", "")} for v in big.values()],
            "retrying": retrying, "pending": max(0, total - ready_n - len(final) - len(big)),
            "done": done, "complete": done and not final,
            "refs": sum(1 for m in man if m.get("ref")),   # 보이지만 뒤에서 새로 바꿀 것(refresh)
            "stale": bool(lst) and time.time() - float((lst or {}).get("at") or 0) >= LIST_TTL}


def prepare(N, oid: str, budget: float | None = None, retry_failed: bool = False, lock_wait: float = 3.0,
            hard_end: float | None = None, quick: bool = False) -> dict:
    """준비를 이어서 한다(시간 안에 되는 만큼). 이미 된 것·더 받지 않을 실패는 건너뛴다.
    · 같은 기관을 다른 요청이 준비하는 중이면 기다리지 않고 busy 로 답한다(화면이 잠시 뒤 다시 부른다)
    · 일시 오류 파일은 이번에 시간이 남으면 한 번 더, 아니면 다음 준비 때 다시(TEMP_TRIES 번까지)
    · retry_failed: '읽지 못한 파일'을 지우고 다시 받는다(화면의 다시 시도)
    · hard_end: 이 시각(time.time())까지는 반드시 돌려준다 — 저장·색인·묶음은 남은 시간이 넉넉할 때만(60초 초과 방지)
    · quick: 짧게 받고 곧 진행을 돌려준다(QUICK_BUDGET). 시간이 짧아 잘린 파일은 실패 횟수로 세지 않는다"""
    budget = budget or (min(QUICK_BUDGET, PREPARE_BUDGET) if quick else PREPARE_BUDGET)
    t_start = time.time()
    hard_end = min(hard_end or t_start + PREPARE_WALL, t_start + PREPARE_WALL)

    def left() -> float:
        return hard_end - time.time()
    tm = _Timer(f"prepare {oid}")
    deadline = t_start + budget
    touch(oid)
    evict(keep=oid)
    lk = _olock(oid)
    if not lk.acquire(timeout=max(0.0, lock_wait)):
        return {**status(oid), "busy": True, "same_org": True}
    try:
        lst = reg_list(oid)
        tm.mark("list")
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
            if put_kv and left() > 6:                    # 시간이 빠듯하면 KV 는 건너뛴다(이 서버엔 저장됨 — 다음 준비·묶음이 채운다)
                _kv_put(N, oid, _key(r), {k: item[k] for k in ("entry", "html", "text")})

        byk = {_key(r): r for r in todo}
        for k, item in _kv_get(N, oid, list(byk)).items():   # 다른 인스턴스가 만든 것
            if isinstance(item, dict) and item.get("entry") and not _stale(oid, item):
                keep(byk[k], {**item, "orig": b""}, False)
        got = {f"{e['alio_idx']}:{e.get('alio_mod', '')}" for e in added}
        rest = [k for k in byk if k not in got]
        if rest and _kv_on(N):
            # 규정별 키는 묶음(pack)을 둔 뒤 지운다 — 일부만 받아 둔 이 서버는 묶음에서 채워야 ALIO 에서 다시 받지 않는다
            pk = _pack_load(N, oid, _kv_get(N, oid, [PACK_KEY]).get(PACK_KEY))
            for k in rest:
                if k in pk and not _stale(oid, pk[k]):
                    keep(byk[k], {**pk[k], "orig": b""}, False)
            got = {f"{e['alio_idx']}:{e.get('alio_mod', '')}" for e in added}
        for k in [k for k in byk if k not in got]:        # 지난 준비의 마감 뒤에 끝난 변환 — 다시 받지 않고 쓴다
            item = _late_take(oid, k)
            if item:
                keep(byk[k], item, True)
        got = {f"{e['alio_idx']}:{e.get('alio_mod', '')}" for e in added}
        tm.mark("kv_items")
        queue = [r for r in todo if _key(r) not in got]
        requeued: set = set()
        started: dict = {}                               # 파일별로 시작할 때 남아 있던 시간

        def temp_fail(r, msg, busy=False):
            """일시 오류 — 이번 준비의 마감에 잘렸는데 시간을 넉넉히 받지 못한 파일은 횟수를 세지 않는다(다음에 처음부터)."""
            k = _key(r)
            prev = failed.get(k) or {}
            n = int(prev.get("tries", 0)) if prev.get("kind") == "temp" else 0
            cut = time.time() >= deadline - 1.0
            if busy:
                pass                                     # 큰 파일 차례를 기다리다 끝남 — 파일 탓이 아니니 세지 않는다
            elif not cut or started.get(k, 0) >= (PREPARE_BUDGET if quick else budget) / 2:
                n += 1
            failed[k] = {"title": r["title"], "error": msg[:120], "v": FAIL_V, "kind": "temp", "tries": n, "at": time.time()}
            return n

        ex = cf.ThreadPoolExecutor(max_workers=CONCURRENCY)
        futs: dict = {}
        try:
            while queue or futs:
                while queue and len(futs) < CONCURRENCY and deadline - time.time() > START_MIN:   # 시간이 넉넉할 때만 새 파일
                    r = queue.pop(0)
                    futs[_submit(ex, N, oid, r, deadline)] = r
                    started[_key(r)] = deadline - time.time()
                hard = min(deadline + GRACE, hard_end - 8)   # 이미 받는 중인 파일은 마감 뒤 조금 더(저장할 시간은 남긴다)
                if not futs or time.time() >= hard:
                    break
                done, _ = cf.wait(futs, timeout=max(0.05, min(hard - time.time(), 2.0)), return_when=cf.FIRST_COMPLETED)
                for f in done:
                    r = futs.pop(f)
                    _late_claim(oid, _key(r), f)         # 제때 받은 결과 — 마감 뒤 보관(_LATE)에 남기지 않는다
                    try:
                        item = f.result()
                    except Exception as e:               # noqa: BLE001 — 한 규정 실패가 전체를 멈추지 않게
                        k = _key(r)
                        old = _read_json(_stash_path(oid, k))
                        old = old if isinstance(old, dict) and old.get("entry") and getattr(e, "kind", "") != "BUSY" else None
                        if _transient(e):
                            tries = temp_fail(r, str(e) or type(e).__name__, getattr(e, "kind", "") == "BUSY")
                            if k not in requeued and tries < TEMP_TRIES and deadline - time.time() > 2 * START_MIN:
                                requeued.add(k)          # 시간이 넉넉하면 이번에 한 번 더(잠깐 끊긴 것)
                                queue.append(r)
                            elif old:
                                keep(r, {**old, "orig": b""}, False)   # 다시 받지 못함 — 표만 풀린 옛 변환본을 그대로 쓴다
                        elif old:
                            keep(r, {**old, "orig": b""}, False)
                        elif getattr(e, "kind", "") == "BIG":    # 용량이 너무 큰 규정 — 받지 않고 화면에 알린다(실패가 아님)
                            failed[k] = {"title": r["title"], "error": str(e)[:120], "v": FAIL_V, "kind": "big", "tries": 1,
                                         "at": time.time(), "url": _alio_url(r)}
                        else:
                            failed[k] = {"title": r["title"], "error": str(e)[:120] or type(e).__name__, "v": FAIL_V,
                                         "kind": "perm", "tries": 1, "at": time.time()}
                        continue
                    keep(r, item, True)
            for r in futs.values():                      # 마감까지 못 끝낸 파일 — 결과를 버리고 다음 준비 때 처음부터
                note = _stage_note(oid, r)
                temp_fail(r, "시간 안에 받거나 바꾸지 못했습니다." + (f"({note})" if note else ""))
        finally:
            ex.shutdown(wait=False, cancel_futures=True)   # 시작 안 한 것만 취소 — 도는 변환은 끝까지(_LATE)
        tm.mark("convert")
        if added:
            cur_keys = {f"{x['idx']}:{x.get('mod', '')}" for x in lst["regs"]}
            man = [m for m in man if f"{m.get('alio_idx')}:{m.get('alio_mod', '')}" in cur_keys] + added
            man.sort(key=lambda m: m["title"])
            _write_json(mp, man)
            _drop_ctx(oid)                          # 목록이 바뀌었으니 그 기관 캐시를 새로
        _write_json(fp, failed)
        if json.dumps(failed, sort_keys=True) != failed0:
            _kv_put(N, oid, "failed", failed, ttl=LIST_KEEP)     # 목록과 같은 기간 — 먼저 사라지면 영구 실패 파일이 ‘빠진 것’으로 세어진다
        tm.mark("manifest")
        st = status(oid)
        if st["done"] and not os.path.isfile(mp) and st["total"]:
            _write_json(mp, [])                          # 모두 실패한 기관도 '준비됨'으로(화면이 같은 409 를 되풀이하지 않게)
        if st["done"] and (added or not os.path.isfile(os.path.join(org_dir(oid), HEALTH_KEY + ".json"))) \
                and time.time() - t_start < budget + GRACE + 4 and left() > 6:
            health_precompute(oid)                       # 첫 건강검진이 수 초 걸리지 않게(새 인스턴스는 KV 에 남긴 것을 읽는다)
            tm.mark("health")
            if time.time() - t_start < budget + GRACE + 8 and left() > 6:
                derived_precompute(oid)                  # 첫 검색도(새 인스턴스는 KV 에 남긴 색인을 받는다)
                tm.mark("derived")
        if st["done"] and added and time.time() - t_start < budget + GRACE + 10 and left() > 10:
            pack_save(N, oid)                            # 새 인스턴스가 왕복 몇 번에 채우도록 묶음으로도 둔다
            tm.mark("pack_save")
        return {**st, "took": round(time.time() - t_start, 1)}
    finally:
        lk.release()
        tm.done()


def refresh(N, oid: str, name: str = "", budget: float = 20.0) -> dict:
    """예전 방식으로 바꿔 둔 내규(ref)를 ALIO 에서 다시 받아 갈아 끼운다 — 그동안 있던 것은 그대로 보인다.
    name 을 주면 그 내규만, 아니면 시간 안에 되는 만큼. 못 받은 것은 있던 것을 계속 쓴다. → {updated, refs}"""
    end = time.time() + budget
    mp = os.path.join(org_dir(oid), "manifest.json")
    rows = {_key(r): r for r in (_read_json(os.path.join(org_dir(oid), "list.json")) or {}).get("regs") or []}
    mk = lambda m: f"{m.get('alio_idx')}:{m.get('alio_mod', '')}"
    man = _read_json(mp, []) or []
    one = _find_entry(man, name) if name else None
    todo = [mk(m) for m in ([one] if one else [] if name else man) if m.get("ref") and mk(m) in rows]
    todo.sort(key=lambda k: _REF_FAIL.get((oid, k), 0))  # 못 받았던 것은 뒤로
    done = 0

    def put(k, item, kv):
        """새 변환본으로 바꾼다 — 폴더 이름은 그대로 두어 열어 둔 주소가 끊기지 않게."""
        nonlocal done
        with _olock(oid):
            cur = _read_json(mp, []) or []
            i = next((i for i, m in enumerate(cur) if mk(m) == k), None)
            if i is None or not cur[i].get("ref"):
                return
            cur[i] = _store(oid, cur[i]["slug"], item)
            _write_json(mp, cur)
            _drop_ctx(oid)
        done += 1
        if kv:
            _kv_put(N, oid, k, {x: item[x] for x in ("entry", "html", "text")})

    for k, item in _kv_get(N, oid, todo).items():        # 다른 서버가 먼저 바꿔 둔 것
        if isinstance(item, dict) and item.get("entry") and not _stale_ptable(item):
            put(k, {**item, "orig": b""}, False)
            todo.remove(k)
    ex = cf.ThreadPoolExecutor(max_workers=CONCURRENCY)
    futs: dict = {}
    try:
        while todo or futs:
            while todo and len(futs) < CONCURRENCY and (one or end - time.time() > START_MIN):
                k = todo.pop(0)
                futs[_submit(ex, N, oid, rows[k], end)] = k
            if not futs or time.time() >= end + GRACE:
                break
            for f in cf.wait(futs, timeout=1.0, return_when=cf.FIRST_COMPLETED)[0]:
                k = futs.pop(f)
                _late_claim(oid, k, f)
                try:
                    put(k, f.result(), True)
                except Exception as e:                   # noqa: BLE001 — 있던 것을 그대로 쓴다
                    _REF_FAIL[(oid, k)] = _REF_FAIL.get((oid, k), 0) + 1
                    print(f"[org] 새로 바꾸지 못함({oid} {k}): {type(e).__name__}")
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    left = sum(1 for m in _read_json(mp, []) or [] if m.get("ref") and _REF_FAIL.get((oid, mk(m)), 0) < TEMP_TRIES)
    if done and not left and not name:                   # 다 바꿨으면 다음 서버를 위해 색인·묶음도 새로
        health_precompute(oid)
        derived_precompute(oid)
        pack_save(N, oid, force=True)
    return {"updated": done, "refs": left}


_REF_FAIL: dict = {}                    # (기관, 규정 키) → 새로 바꾸기에 실패한 횟수(이 서버) — TEMP_TRIES 번이면 그만 시도한다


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
    lst = _read_json(os.path.join(d, "list.json")) or {}
    cur = {_key(r) for r in lst.get("regs") or []} if isinstance(lst.get("regs"), list) else None
    for m in _read_json(os.path.join(d, "manifest.json"), []) or []:
        if cur is not None and f"{m.get('alio_idx')}:{m.get('alio_mod', '')}" not in cur:
            continue                                     # 현행 목록에서 빠진 옛 판 — status 의 ready 와 건수를 맞춘다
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
                          ensure_ascii=False, sort_keys=True, separators=(",", ":"))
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
            if o.get("v") != BUNDLE_V or o.get("oid") != oid or k not in cur_keys or k in have or _stale(oid, o):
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
            _drop_ctx(oid)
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


def _header_org(h) -> str | None:
    """화면이 보내는 X-Org 머리글 — 그 화면을 연 기관. '-' 는 '기관 없음(저장소 내규)', 없으면 None.
    쿠키는 브라우저 탭끼리 함께 쓰므로, 다른 탭에서 기관을 바꿔도 이 화면은 자기 기관으로 묻게 머리글을 먼저 본다."""
    h = (h or "").strip()
    if not h:
        return None
    return "" if h == "-" else valid_id(h)


def selected() -> str:
    """고른 기관 — 주소(/기관번호), MCP agency 인자, X-Org 머리글(그 화면의 기관), 쿠키(새 창·원문 보기), ?org=(MCP 주소 등)."""
    try:
        if g.get("_path_org"):
            return valid_id(g.get("_path_org"))
        if g.get("_mcp_org") is not None:                # MCP 도구의 agency 인자(기관명·기관코드)
            return g.get("_mcp_org")
        h = _header_org(request.headers.get("X-Org"))
        if h is not None:
            return h
        return valid_id(request.cookies.get(COOKIE) or request.args.get("org") or "")
    except RuntimeError:                                 # 요청 밖
        return ""


def ready(oid: str) -> bool:
    return os.path.isfile(os.path.join(org_dir(oid), "manifest.json"))


_warm_fail: dict = {}

# ── KV 묶음(pack) — 준비가 끝난 기관의 변환본 전체를 큰 압축 조각 몇 개로 KV 에 둔다 ──
#  새 인스턴스의 첫 요청(warm)이 규정마다 키를 읽는 대신 조각 몇 개를 동시에 받아(왕복 1~2번) 채운다.
#  조각 키에 내용 지문을 넣어(ng:<기관>:pack:<sha12>:<i>) 다 쓴 뒤 목차를 바꾸므로 반쯤 쓴 묶음을 읽지 않는다.
#  묶음이 없거나·깨졌거나·현행 목록의 일부가 빠졌으면 빠진 것만 규정별 키에서 받는다(예전 길).
PACK_KEY = "pack"
PACK_V = 1
PACK_MAX_PARTS = 48                     # 900KB × 48 ≈ 43MB(base64) — 이보다 큰 기관은 규정별 키로만


def _man_key(m: dict) -> str:
    return f"{m.get('alio_idx')}:{m.get('alio_mod', '')}"


def _pack_raw(oid: str) -> tuple:
    """기관 폴더의 준비된 내규 → (gzip 바이트, 항목 수). 원본 파일·폴더 이름(slug)은 싣지 않는다(받는 쪽이 정한다)."""
    d = org_dir(oid)
    man = _read_json(os.path.join(d, "manifest.json"), []) or []
    items = []
    for m in sorted(man, key=lambda m: (m.get("title", ""), _man_key(m))):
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
        entry = {k: v for k, v in m.items() if k not in ("slug", "html", "pdf", "original")}
        items.append({"k": _man_key(m), "e": entry, "h": html, "t": text})
    body = json.dumps({"v": PACK_V, "oid": oid, "items": items}, ensure_ascii=False, separators=(",", ":"))
    return gzip.compress(body.encode("utf-8"), 6, mtime=0), len(items)


def pack_save(N, oid: str, prev=None, force: bool = False) -> bool:
    """준비가 끝난 기관을 KV 묶음으로 둔다(같은 내용이 이미 있으면 그대로 — force 면 조각이 깨졌을 수 있어 다시 쓴다).
    실패해도 준비는 그대로."""
    if N is None or not _kv_on(N) or not ready(oid):
        return False
    try:
        raw, n = _pack_raw(oid)
        if not n:
            return False
        sha = hashlib.sha256(raw).hexdigest()
        if prev is None:
            prev = _kv_get(N, oid, [PACK_KEY]).get(PACK_KEY)
        moving = _r2() is not None and isinstance(prev, dict) and not prev.get("r2")   # KV 조각 → R2 로 옮긴다
        if not force and not moving and isinstance(prev, dict) and prev.get("sha") == sha and prev.get("v") == PACK_V:
            return True
        base = f"{PACK_KEY}:{sha[:12]}"
        meta = _kv_put_parts(N, oid, base, raw, PACK_MAX_PARTS)
        if not meta:
            return False
        meta = {**meta, "v": PACK_V, "base": base, "n": n, "at": time.time()}
        if not _kv_put(N, oid, PACK_KEY, meta):
            return False
        # Old generations may still be read by another instance. Retain them.
        return True
    except Exception as e:                               # noqa: BLE001
        print(f"[org] KV 묶음 저장 실패({oid}): {type(e).__name__}")
        return False


def _kv_del(N, keys: list) -> int:
    """KV 키 지우기(파이프라인 50개씩). 지운 수. 저장소가 가득 차도 지우기는 된다."""
    n = 0
    for i in range(0, len(keys), 50):
        n += sum(int(x or 0) for x in N._redis([["DEL", k] for k in keys[i:i + 50]]))
    return n


def _drop_items(N, oid: str, meta: dict, suffixes: list[str]) -> int:
    """현재 읽을 수 있는 묶음을 배경에서 확인해 일치하는 중복만 유예 후 만료시킨다."""
    key = f"ng:{oid}:{PACK_KEY}"
    shortened = 0
    try:
        raw_head = N._redis([["GET", key]])[0]
        if not raw_head:
            return 0
        current = json.loads(zlib.decompress(base64.b64decode(raw_head)).decode("utf-8"))
        if current != meta:
            return 0
        packed = _pack_load(N, oid, current)
        if not packed:
            return 0
        script = (
            "if redis.call('GET',KEYS[1])~=ARGV[1] or redis.call('TTL',KEYS[1])<=900 then return 0 end "
            "local v=redis.call('GET',KEYS[2]); if not v or redis.sha1hex(v)~=ARGV[2] then return 0 end "
            "if redis.call('TTL',KEYS[2])>900 then return redis.call('EXPIRE',KEYS[2],900) end; return 0"
        )
        pending = [k for k in suffixes if _ITEM_SUFFIX.fullmatch(k) and k in packed]
        for start in range(0, len(pending), 8):
            batch = pending[start:start + 8]
            keys = [f"ng:{oid}:{k}" for k in batch]
            cmds = []
            for name, k, old in zip(batch, keys, N._redis([["GET", k] for k in keys])):
                if not old:
                    continue
                try:
                    decoded = json.loads(zlib.decompress(base64.b64decode(old)).decode("utf-8"))
                except Exception:
                    continue
                if not isinstance(decoded, dict) or not all(decoded.get(f) == packed[name].get(f) for f in ("entry", "html", "text")):
                    continue
                digest = hashlib.sha1(old.encode("utf-8"), usedforsecurity=False).hexdigest()
                cmds.append(["EVAL", script, "2", key, k, raw_head, digest])
            if cmds:
                shortened += sum(result == 1 for result in N._redis(cmds))
    except Exception as e:
        print(f"[org] duplicate TTL reduction skipped({oid}): {type(e).__name__}")
    return shortened


def _kv_touch(N, oid: str, head: dict) -> None:
    """쓰는 기관의 KV 보관 기간을 늘린다(목록·묶음·색인·건강검진 — 조각 포함). 안 쓰는 기관만 KV_TTL 뒤에 사라진다."""
    t = str(int(KV_TTL))
    cmds = [["EXPIRE", f"ng:{oid}:{k}", t] for k in ("list", HEALTH_KEY, "failed")]
    # Renew only the observed generation: a concurrent publication can install an outage fallback.
    script = ("if redis.call('GET',KEYS[1])~=ARGV[1] then return 0 end "
              "for i=1,#KEYS do redis.call('EXPIRE',KEYS[i],ARGV[2]) end; return 1")
    for kind, max_parts in ((PACK_KEY, PACK_MAX_PARTS), (DERIVED_KEY, DERIVED_MAX_PARTS)):
        meta = head.get(kind)
        if not isinstance(meta, dict) or meta.get("fallback"):
            continue
        base = meta.get("base", kind)
        if not isinstance(base, str) or not (base == kind or base.startswith(kind + ":")):
            continue
        try:
            n = max(0, min(int(meta.get("parts") or 0), max_parts))
        except (TypeError, ValueError):
            continue
        keys = [f"ng:{oid}:{kind}"] + [f"ng:{oid}:{base}:{i}" for i in range(n)]
        cmds.append(["EVAL", script, str(len(keys)), *keys, _kv_value(meta), t])
    try:
        N._redis(cmds)
    except Exception as e:
        print(f"[org] KV 보관 기간 늘리기 실패({oid}): {type(e).__name__}")


# ── KV 중복 TTL 단축 / R2 후보 집계(삭제 없음) ────────────────────────────────
GC_EVERY = 12 * 3600
_gc_state = {"at": 0.0, "running": False}
_ITEM_SUFFIX = re.compile(r"^\d+:\d*$")                 # 규정별 키 꼬리 '<idx>:<mod>'


def _kv_scan(N, match: str = "ng:*") -> list:
    keys, cur = [], "0"
    for _ in range(10000):
        res = N._redis([["SCAN", cur, "MATCH", match, "COUNT", "1000"]])[0] or ["0", []]
        cur, part = str(res[0]), res[1] or []
        keys += part
        if cur == "0":
            break
    return keys


def forget(N, oid: str, dry: bool = False) -> dict:
    """한 기관이 저장소에 남긴 것(KV ng:<기관>:*, R2 ng/<기관>/…, 이 서버 임시 저장소)을 지운다 — 전 기관 점검 뒤 비우기.
    dry 면 지우지 않고 무엇이 있는지만 센다(점검 전에 이미 쓰던 기관인지 보려고)."""
    keys = _kv_scan(N, f"ng:{oid}:*") if _kv_on(N) else []
    R2 = _r2()
    objs = [k for k, _, _ in R2.listing(f"ng/{oid}/")] if R2 else []
    local = os.path.isdir(org_dir(oid))
    if not dry:
        with _late_lock:                                 # 이 서버에 남은 마감 뒤 변환 결과도
            for sk in [x for x in _LATE if x[0] == oid]:
                _LATE.pop(sk, None)
        _kv_del(N, keys)
        for k in objs:
            R2.delete(k)
        if local:
            import shutil
            shutil.rmtree(org_dir(oid), ignore_errors=True)
    return {"kv_keys": len(keys), "r2_objects": len(objs), "local": local, "deleted": not dry}


def kv_gc(N, usage: bool = False) -> dict:
    """검증된 중복 KV 키의 TTL만 줄이고, 어떤 목차도 가리키지 않는 오래된 R2 객체를 지운다(_r2_gc)."""
    keys = _kv_scan(N)
    by: dict = {}
    for k in keys:
        parts = k.split(":", 2)
        if len(parts) == 3 and valid_id(parts[1]) == parts[1]:
            by.setdefault(parts[1], []).append(parts[2])
    out = {"keys": len(keys), "orgs": len(by), "deleted": 0, "shortened": 0}
    if usage and keys:
        sizes = []
        for i in range(0, len(keys), 200):
            sizes += N._redis([["STRLEN", k] for k in keys[i:i + 200]])
        cat: dict = {}
        for k, n in zip(keys, sizes):
            rest = k.split(":", 2)[2] if k.count(":") >= 2 else k
            c = ("item" if _ITEM_SUFFIX.match(rest) else rest.split(":")[0])
            a = cat.setdefault(c, [0, 0])
            a[0] += 1
            a[1] += int(n or 0)
        out["usage"] = {c: {"keys": a[0], "mb": round(a[1] / 1e6, 2)} for c, a in sorted(cat.items(), key=lambda x: -x[1][1])}
        out["mb"] = round(sum(a[1] for a in cat.values()) / 1e6, 2)
    # Reclaim only verified duplicates, outside the request restoration path.
    for oid, suffixes in by.items():
        if not any(_ITEM_SUFFIX.fullmatch(k) for k in suffixes):
            continue
        meta = _kv_get(N, oid, [PACK_KEY]).get(PACK_KEY)
        if isinstance(meta, dict):
            out["shortened"] += _drop_items(N, oid, meta, suffixes)
    R2 = _r2()
    if R2 is not None:
        try:
            out["r2"] = _r2_gc(N, R2, list(by))
        except Exception as e:                           # noqa: BLE001
            out["r2"] = {"error": str(e)[:120]}
    return out


R2_GC_AGE = 2 * 3600                    # 막 올려 목차를 쓰기 전인 객체는 후보로도 세지 않는다
R2_DEL_AGE = 24 * 3600                  # 실제로 지우는 것은 하루 넘게 아무 목차도 가리키지 않은 객체만(읽던 서버가 옛 목차를 쥐고 있을 틈)
R2_GC_MAX = 2000                        # 한 번에 지우는 개수 상한
R2_GC_BUDGET = 30.0                     # 한 번에 지우는 데 쓰는 시간(초) — 관리자 요청 60초 안에 끝나게


def _r2_refs_strict(N, oids: list) -> dict:
    """기관별로 KV 목차가 가리키는 R2 키 → {기관: set(키)}. 읽기·풀기에 하나라도 실패하면 예외(그때는 아무것도 지우지 않는다)."""
    cmds = [["GET", f"ng:{oid}:{k}"] for oid in oids for k in (PACK_KEY, DERIVED_KEY)]   # R2 를 가리키는 목차는 이 둘뿐
    res = []
    for i in range(0, len(cmds), 200):
        part = N._redis(cmds[i:i + 200])
        if not isinstance(part, list) or len(part) != len(cmds[i:i + 200]):
            raise RuntimeError("KV 목차 응답이 맞지 않습니다")
        res += part
    out: dict = {oid: set() for oid in oids}
    for (_, key), v in zip(cmds, res):
        if not v:
            continue
        meta = json.loads(zlib.decompress(base64.b64decode(v)).decode("utf-8"))   # 못 풀면 예외 → 지우지 않음
        if isinstance(meta, dict) and isinstance(meta.get("r2"), str):
            out[key.split(":", 2)[1]].add(meta["r2"])
    return out


def _r2_oid(key: str) -> str | None:
    parts = key.split("/")
    return parts[1] if len(parts) >= 3 and parts[0] == "ng" and valid_id(parts[1]) == parts[1] else None


def _r2_gc(N, R2, oids: list) -> dict:
    """KV 목차가 가리키지 않는 오래된 R2 객체를 지운다(R2 수명 규칙 없이도 용량이 늘기만 하지 않게).
    안전장치: ① 목차를 하나라도 못 읽으면 지우지 않음 ② KV 에 기관 키가 하나도 없으면(장애·초기화 의심) 지우지 않음
    ③ 하루 넘은 객체만 ④ 지우기 직전 그 기관 목차를 다시 읽어 확인 ⑤ 미리보기 배포·NAEGYU_R2_GC=0 에서는 세기만."""
    now = time.time()
    objs = R2.listing("ng/")
    out = {"objects": len(objs), "mb": round(sum(sz for _, sz, _ in objs) / 1e6, 2), "deleted": 0, "candidates": 0}
    try:
        refs = _r2_refs_strict(N, list(oids)) if oids else {}
    except Exception as e:                               # noqa: BLE001
        out["skipped"] = f"목차 읽기 실패: {type(e).__name__}"
        return out
    live = set().union(*refs.values()) if refs else set()
    old = [(k, t) for k, _, t in objs if k not in live and now - t > R2_GC_AGE and _r2_oid(k)]
    out["candidates"] = len(old)
    why = ("KV 기관 키 없음" if not oids
           else "끔(NAEGYU_R2_GC=0)" if os.environ.get("NAEGYU_R2_GC", "1") == "0"
           else "미리보기 배포" if os.environ.get("VERCEL_ENV", "production") not in ("production", "")
           else None)
    if why:
        out["skipped"] = why
        return out
    by: dict = {}
    for k, t in old:
        if now - t > R2_DEL_AGE:
            by.setdefault(_r2_oid(k), []).append(k)
    start, failed = time.time(), 0
    for oid, keys in by.items():
        if out["deleted"] >= R2_GC_MAX or time.time() - start > R2_GC_BUDGET:
            break
        try:
            again = _r2_refs_strict(N, [oid])[oid]       # 그새 다시 가리키게 됐으면 남긴다
        except Exception:                                # noqa: BLE001
            continue
        for k in keys:
            if k in again or out["deleted"] >= R2_GC_MAX:
                continue
            try:
                R2.delete(k)
                out["deleted"] += 1
            except Exception:                            # noqa: BLE001
                failed += 1
    if failed:
        out["failed"] = failed
    return out


def _gc_maybe(N) -> None:
    """이 서버에서 GC_EVERY 가 지났으면 뒤에서 한 번 정리한다(다른 서버가 방금 했으면 KV 잠금으로 건너뜀)."""
    if not _kv_on(N) or _gc_state["running"] or time.time() - _gc_state["at"] < GC_EVERY \
            or os.environ.get("NAEGYU_KV_GC", "1") == "0":
        return
    _gc_state.update(at=time.time(), running=True)

    def run():
        try:
            try:
                got = N._redis([["SET", "ng:gc:lock", "1", "NX", "EX", str(GC_EVERY)]])[0]
            except Exception:                            # 락을 얻지 못하면 정리를 건너뛴다
                got = None
            if got:
                r = kv_gc(N)
                r2 = r.get("r2") or {}
                print(f"[org] KV 정리: 키 {r['keys']} · 기관 {r['orgs']} · TTL 단축 {r['shortened']}"
                      f" · R2 지움 {r2.get('deleted', 0)}/{r2.get('candidates', 0)}", flush=True)
        except Exception as e:                           # noqa: BLE001
            print(f"[org] KV 정리 실패: {type(e).__name__}")
        finally:
            _gc_state["running"] = False

    threading.Thread(target=run, name="org-kv-gc", daemon=True).start()


def _pack_load(N, oid: str, meta) -> dict:
    """KV 묶음 → {키: {entry, html, text}}. 없거나 깨졌으면 {}."""
    if not isinstance(meta, dict) or meta.get("v") != PACK_V or not isinstance(meta.get("base"), str) \
            or not meta["base"].startswith(PACK_KEY + ":"):
        return {}
    raw = _kv_get_parts(N, oid, meta["base"], meta, PACK_MAX_PARTS)
    if not raw:
        return {}
    try:
        body = json.loads(gzip.decompress(raw).decode("utf-8"))
    except (OSError, ValueError, EOFError):
        return {}
    if not isinstance(body, dict) or body.get("v") != PACK_V or body.get("oid") != oid or not isinstance(body.get("items"), list):
        return {}
    out = {}
    for it in body["items"]:
        if isinstance(it, dict) and isinstance(it.get("k"), str) and isinstance(it.get("e"), dict) \
                and isinstance(it.get("h"), str) and isinstance(it.get("t"), str) and it["e"].get("title"):
            out[it["k"]] = {"entry": it["e"], "html": it["h"], "text": it["t"]}
    return out


_refreshing: set = set()


def _refresh_list_bg(oid: str) -> None:
    """오래된(LIST_TTL 지난) 목록으로 채운 기관 — 뒤에서 ALIO 목록을 다시 받아 둔다(개정·새 규정은 화면의 준비가 이어 받는다).
    못 받으면 list.json 이 그대로 오래된 채라 다음 준비(prepare → reg_list)가 다시 받는다."""
    if os.environ.get("NAEGYU_STALE_REFRESH", "1") == "0" or oid in _refreshing:
        return
    _refreshing.add(oid)

    def run():
        lk = _olock(oid)
        try:
            if lk.acquire(blocking=False):
                try:
                    reg_list(oid, force=True)
                finally:
                    lk.release()
        except Exception as e:                           # noqa: BLE001
            print(f"[org] 목록 새로 받기 실패({oid}): {type(e).__name__}")
        finally:
            _refreshing.discard(oid)

    threading.Thread(target=run, name=f"org-list-{oid}", daemon=True).start()


def _warm_restore(N, oid: str, head: dict, tm) -> str:
    """KV(묶음 → 규정별 키)에서 기관 폴더를 채운다. → "done"(다 채움) | "partial"(빠진 것 있음, 목록·manifest 는 씀)
    | "stale_partial"(오래된 목록인데 빠진 것 있음 — 아무것도 '준비됨'으로 두지 않음). 호출한 쪽이 _olock 을 잡고 있다."""
    kv = head["list"]
    stale = time.time() - float(kv.get("at") or 0) >= LIST_TTL
    regs = kv.get("regs") or []
    cur = {_key(r): r for r in regs}
    failed = {k: v for k, v in (head.get("failed") or {}).items() if isinstance(v, dict) and v.get("v") == FAIL_V}
    final = {k for k, v in failed.items() if _final(v) and k in cur}

    with cf.ThreadPoolExecutor(max_workers=2) as ex:     # 묶음 조각과 검색 색인 조각을 한꺼번에(왕복 한 번)
        f_pack = ex.submit(_pack_load, N, oid, head.get(PACK_KEY))
        f_der = ex.submit(_kv_get_parts, N, oid, DERIVED_KEY, head.get(DERIVED_KEY), DERIVED_MAX_PARTS)
        got = {k: v for k, v in f_pack.result().items() if k in cur and not _stale(oid, v)}
        der_raw = f_der.result()
    tm.mark("kv_pack")
    from_pack = set(got)
    old = [k for k, v in got.items() if _stale_ptable(v)]
    for k, item in _kv_get(N, oid, old).items():         # 묶음을 만든 뒤 새로 바꿔 둔 것(refresh)이 있으면 그것으로
        if isinstance(item, dict) and isinstance(item.get("entry"), dict) and item["entry"].get("title") and not _stale_ptable(item):
            got[k] = item
            from_pack.discard(k)
    miss = [k for k in cur if k not in got and k not in final]
    if miss:                                             # 묶음에 없는 것만 규정별 키에서
        for k, item in _kv_get(N, oid, miss).items():
            if isinstance(item, dict) and isinstance(item.get("entry"), dict) and item["entry"].get("title") \
                    and not _stale(oid, item):
                got[k] = item
        tm.mark("kv_items")
    done = all(k in got or k in final for k in cur)
    if stale and not done:
        return "stale_partial"

    d = org_dir(oid)
    reg_root = os.path.join(d, "regulations")
    os.makedirs(reg_root, exist_ok=True)
    used: set = set()
    man = []
    for k in sorted(got, key=lambda k: (str(got[k]["entry"].get("title", "")), k)):   # 어느 길로 채워도 같은 폴더 이름·목록
        item = got[k]
        s = N._reg_slug(item["entry"]["title"]) or "reg"
        base, n = s, 2
        while s in used:
            s, n = f"{base}_{n}", n + 1
        used.add(s)
        try:
            if k in from_pack and _repair(item) is not item:   # 고치는 규칙이 바뀌어 다시 고칠 것 — 고친 것으로 묶음도 새로
                from_pack.discard(k)                     # (from_pack 이 모자라면 아래에서 묶음을 새로 둔다)
            if k in from_pack:                           # 묶음은 이미 고쳐 저장한 파일에서 만든 것 — 다시 고치지 않는다
                rd = os.path.join(reg_root, s)
                os.makedirs(rd, exist_ok=True)
                with open(os.path.join(rd, "index.html"), "w", encoding="utf-8") as f:
                    f.write(item["html"])
                if item["text"]:
                    with open(os.path.join(rd, "text.txt"), "w", encoding="utf-8") as f:
                        f.write(item["text"])
                e = dict(item["entry"])
                e.pop("ref", None)
                if _stale_ptable(item):
                    e["ref"] = 1
                e.update({"slug": s, "html": f"/org-regs/{oid}/{s}/index.html", "pdf": ""})
            else:
                e = _store(oid, s, {"entry": item["entry"], "html": _nosur(item.get("html") or ""),
                                    "text": _nosur(item.get("text") or ""), "orig": b""})
        except Exception as ex_:                         # noqa: BLE001 — 디스크 오류: 빠진 것으로(다음 준비가 다시)
            print(f"[org] 저장 실패({oid} {k}): {type(ex_).__name__}")
            done = False
            continue
        man.append(e)
    tm.mark("write_files")
    if stale and not done:
        return "stale_partial"
    man.sort(key=lambda m: m["title"])
    _write_json(os.path.join(d, "list.json"), kv)        # 오래된 목록이면 'at' 이 그대로라 다음 준비가 ALIO 에서 새로 받는다
    _write_json(os.path.join(d, "failed.json"), failed)
    hd = head.get(HEALTH_KEY)
    if isinstance(hd, dict) and hd.get("fp") and isinstance(hd.get("rows"), list):
        try:
            _write_json(os.path.join(d, HEALTH_KEY + ".json"), hd)   # 건강검진은 읽기만(지문이 맞으면 첫 요청이 바로 씀)
        except OSError:
            pass
    if der_raw:
        derived_restore(oid, raw=der_raw)                # '준비됨' 전에 — 그 사이 검색이 색인을 따로 만들지 않게
    _write_json(os.path.join(d, "manifest.json"), man)  # 마지막에 — 이것이 생기면 '준비됨'
    _drop_ctx(oid)
    tm.mark("write_meta")
    if not derived_valid(oid):                           # KV 색인이 없거나 이 목록과 안 맞을 때만 새로 만든다(그리고 KV 에 둔다)
        derived_precompute(oid)
        tm.mark("derived_build")
    else:
        tm.mark("derived_restore")
    if done and from_pack != set(cur) - final:           # 묶음이 없거나 모자랐다 — 다음 인스턴스를 위해 새로 둔다
        pack_save(N, oid, prev=head.get(PACK_KEY), force=True)
        tm.mark("pack_save")
    elif from_pack:
        _kv_touch(N, oid, head)                          # 쓰는 기관은 보관 기간을 늘린다
        tm.mark("kv_touch")
    if stale:
        _refresh_list_bg(oid)
    return "done" if done else "partial"


def warm(oid: str, budget: float = 20.0) -> bool:
    """이 서버에 기관 데이터가 없을 때 — 다른 서버가 KV 에 남긴 목록·변환본이 있으면 그 자리에서 불러온다.
    ALIO 에서 새로 받아야 하는 기관(처음 고른 기관)은 여기서 하지 않는다(화면의 준비 창이 맡는다).
    · KV 를 한 번(목록·묶음 목차·색인 목차·건강검진·실패 기록) 읽고, 묶음·색인 조각을 동시에 받아 채운다
    · 목록이 LIST_TTL 보다 오래됐어도 변환본이 다 있으면 그것으로 채우고 목록은 뒤에서(또는 다음 준비가) 새로 받는다"""
    if ready(oid):
        return True
    N = _mods.get("server")
    if N is None or not _kv_on(N) or time.time() - _warm_fail.get(oid, 0) < 60:
        return False
    tm = _Timer(f"warm {oid}")
    res = ""
    t0 = time.time()
    try:
        if not _prep_sem.acquire(timeout=budget):        # 이 서버가 이미 다른 기관을 준비하느라 바쁘면 기다리다 그만둔다
            return False
        try:
            lk = _olock(oid)
            if not lk.acquire(timeout=min(budget, 5.0)):  # 같은 기관을 다른 요청이 채우는 중(warm 은 1초 남짓) — 끝나면 그것을 쓴다
                return ready(oid)
            try:
                if ready(oid):
                    return True
                head = _kv_get(N, oid, ["list", PACK_KEY, DERIVED_KEY, HEALTH_KEY, "failed"])
                tm.mark("kv_head")
                kv = head.get("list")
                if not isinstance(kv, dict) or not isinstance(kv.get("regs"), list):
                    res = "no_list"
                else:
                    touch(oid)
                    evict(keep=oid)
                    res = _warm_restore(N, oid, head, tm)
            finally:
                lk.release()
            if res == "partial":                         # 목록은 새것인데 KV 에 빠진 규정이 있다 — 예전처럼 준비를 이어 간다
                prepare(N, oid, budget=max(5.0, budget - (time.time() - t0)), hard_end=t0 + budget + 10)
                tm.mark("prepare")
        finally:
            _prep_sem.release()
    except Exception as e:                               # noqa: BLE001 — 못 하면 예전처럼 409(화면이 준비 창을 연다)
        res = res or "error"
        print(f"[org] 자동 불러오기 실패({oid}): {type(e).__name__}")
    finally:
        tm.done(result=res or "-")
    if not ready(oid):
        _warm_fail[oid] = time.time()
    return ready(oid)


def bundled_id() -> str:
    """저장소에 실린 내규(org_config.json 의 alio.apba_id)를 그대로 쓸 수 있는 기관(범용 MCP 전용 배포에서는 없음)."""
    if require_pick():
        return ""
    if "bundled" in _agent:
        return _agent["bundled"]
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
          "_GRAPH_CACHE", "_JUN_CACHE", "_HIST_CACHE", "_CORPUS_LAWS_C", "_EOJ", "_CORPUS", "_WORD_FREQ", "_GLOSS", "_ENT",
          "_LIVE", "_DUTY", "_DLG", "_LL", "_LN", "_CP", "_H_BASE", "_H_RESP", "_H_LINT", "_H_FP", "_HEALTH_STORE")
_AG_RC = ("REG_DIR", "MANIFEST")
_AG_API = ("REG_DIR", "_VEC_BIN", "_VEC_META", "_VEC_CACHE")
_agent: dict = {"mods": None, "ctx": {}}


def agent_install() -> None:
    """에이전트를 불러온 직후(데이터를 읽기 전) 한 번 — 처음 캐시 모양을 남겨 둔다."""
    import api_server as agent_api
    import reg_agent
    import reg_chunks
    _agent["mods"] = {"ra": (reg_agent, _AG_RA), "rc": (reg_chunks, _AG_RC), "api": (agent_api, _AG_API)}
    # 저장소 기관 코드는 바꿔 끼우기 전에 적어 둔다 — agent_call 동안 reg_agent.ORG 는 그 기관 것이라 잠금 없이 읽으면 '' 가 된다
    _agent["bundled"] = valid_id(((reg_agent.ORG or {}).get("alio") or {}).get("apba_id", ""))


def _agent_empty() -> dict:
    """에이전트 캐시의 빈 모양(이미 저장소 내규로 채워졌어도 기관 캐시는 빈 것에서 시작)."""
    kv = lambda **x: {"key": None, **x}
    return {"ra": {"_REG_CACHE": {"key": None, "regs": None, "cur": None}, "_LAYOUT_CACHE": {}, "_HIST_CACHE": {},
                   "_LAW_SPELL": kv(v={}), "_DUPREG": kv(v={}), "_CF": kv(v=None, ikey=None, idx=None), "_GRAPH_CACHE": kv(v=None),
                   "_JUN_CACHE": kv(v=None), "_CORPUS_LAWS_C": kv(set=frozenset()), "_EOJ": kv(set=frozenset()),
                   "_CORPUS": kv(txt=""), "_WORD_FREQ": kv(v=None), "_GLOSS": kv(v=None), "_ENT": kv(v=None), "_LIVE": kv(v=({}, {})),
                   "_DUTY": kv(v=None), "_DLG": kv(v=None), "_LL": kv(v=None), "_LN": kv(v=None), "_CP": kv(v=None),
                   "_H_BASE": kv(fp=None, v=None), "_H_RESP": kv(v=None), "_H_LINT": {}, "_H_FP": {"stat": None, "fp": None},
                   "_HEALTH_STORE": None},
            "rc": {}, "api": {"_VEC_CACHE": {"loaded": False, "meta": None, "mat": None, "np": None}}}


_HEADS = ("이사장", "사장", "원장", "총장", "회장", "청장")
_RULES_T = re.compile(r"^(?:내규|사규|원규|제규정|규정|규칙)\s*(?:의\s*)?(?:관리|제정|운영)")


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
    inf = infer_org(d, name)
    v["ra"].update({"MCP_ONLY": False, "_EXTERNAL_REGS": set(), "_HEALTH_STORE": health_store(oid),
                    "ORG": reg_agent._OrgView(reg_agent._check_org({**copy.deepcopy(reg_agent._ORG_DEFAULT),
                                                                    "org_name": name, "org_short": name, **inf,
                                                                    # 내규 관리 규정을 못 찾은 기관 — 화면이 「내규관리규칙」을 지어내지 않게
                                                                    "rules_known": "rules_name" in inf,
                                                                    "auto_examples": True}))})   # 예시 문장도 그 기관 내규로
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
DERIVED_MAX_PARTS = 8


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
        meta = _kv_put_parts(N, oid, DERIVED_KEY, raw, DERIVED_MAX_PARTS)
        if not meta:                                     # 너무 큰 기관은 KV 에 두지 않는다(파일만)
            return True
        meta["at"] = time.time()
        meta["fallback"] = _r2() is not None and not meta.get("r2")
        # A fallback pointer must not outlive its short-lived parts.
        _kv_put(N, oid, DERIVED_KEY, meta, ttl=min(KV_TTL, 870) if meta["fallback"] else KV_TTL)                # 조각을 다 쓴 뒤에 목차를 쓴다(반쯤 쓴 것을 읽지 않게)
        return True
    except Exception as e:                               # noqa: BLE001 — 못 해도 검색은 첫 요청 때 만든다
        print(f"[org] 검색 색인 미리 만들기 실패({oid}): {type(e).__name__}")
        return False


def derived_restore(oid: str, meta=None, raw: bytes | None = None) -> bool:
    """이 서버에 기관 검색 색인 파일이 없으면 KV 에 둔 것을 받아 둔다(맞지 않으면 서버가 다시 만든다).
    warm 은 목차(meta)·조각(raw)을 다른 KV 읽기와 함께 미리 받아 넘긴다(왕복을 줄이려고)."""
    N = _mods.get("server")
    if N is None or not hasattr(N, "derived_path") or not _kv_on(N):
        return False
    try:
        path = N.derived_path(os.path.join(org_dir(oid), "regulations"))
        if os.path.isfile(path):
            return True
        if raw is None:
            if meta is None:
                meta = _kv_get(N, oid, [DERIVED_KEY]).get(DERIVED_KEY)
            raw = _kv_get_parts(N, oid, DERIVED_KEY, meta, DERIVED_MAX_PARTS)
        if not raw:
            return False
        tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
        with open(tmp, "wb") as fh:
            fh.write(raw)
        os.replace(tmp, path)
        return True
    except Exception as e:                               # noqa: BLE001
        print(f"[org] 검색 색인 받기 실패({oid}): {type(e).__name__}")
        return False


def derived_valid(oid: str) -> bool:
    """기관 폴더의 검색 색인 파일이 지금 규정 파일·목록과 맞는가(서버가 쓸 수 있는가) — 다시 만들지 않고 보기만."""
    N = _mods.get("server")
    if N is None or not all(hasattr(N, a) for a in ("derived_path", "_derived_fingerprint", "_derived_read")):
        return False
    try:
        reg_dir = os.path.abspath(os.path.join(org_dir(oid), "regulations"))
        path = N.derived_path(reg_dir)
        if not os.path.isfile(path):
            return False
        mp = os.path.join(org_dir(oid), "manifest.json")
        man = _read_json(mp, [])
        man = man if isinstance(man, list) else []
        fp, _st = N._derived_fingerprint(reg_dir, man, mp, man)
        return N._derived_read(path, fp) is not None
    except Exception:                                    # noqa: BLE001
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
    h = _header_org(environ.get("HTTP_X_ORG"))
    if h is not None:                                    # 그 화면의 기관(다른 탭에서 쿠키를 바꿔도 이 화면 기관으로)
        return "" if not h or h == bundled_id() else h
    # 주소에 적은 기관(?org=, /mcp/기관코드)이 쿠키(다른 탭에서 바꿀 수 있음)보다 앞선다
    oid = valid_id((parse_qs(environ.get("QUERY_STRING") or "").get("org") or [""])[0])
    if not oid:
        try:
            ck = SimpleCookie(environ.get("HTTP_COOKIE") or "")
            oid = valid_id(ck[COOKIE].value if COOKIE in ck else "")
        except Exception:
            oid = ""
    return "" if not oid or oid == bundled_id() else oid


def agent_call_bundled(fn):
    """저장소 내규로 에이전트를 부른다 — 다른 요청이 기관 데이터로 바꿔 끼운 동안 읽지 않게 같은 잠금을 잡는다."""
    if not _agent["mods"]:
        return fn()
    with _swap_lock:
        return fn()


def agent_call(oid: str, fn):
    """고른 기관 데이터로 바꿔 끼운 채 fn() 을 부른다(응답 본문까지 만든 뒤 되돌린다)."""
    if not _agent["mods"]:
        return fn()
    with _swap_lock:
        default = _agent_cur()
        gen = _ctx_gen.get(oid, 0)
        applied = False
        try:
            if oid not in _agent["ctx"]:
                _agent["ctx"][oid] = _agent_fresh(oid)
            _agent_apply(_agent["ctx"][oid])
            applied = True
            return fn()
        finally:
            if applied and _ctx_gen.get(oid, 0) == gen:   # 적용 전에 실패했으면 지금 전역은 저장소 기관 것 — 그 기관 캐시로 남기지 않는다               # 그 사이 캐시를 버렸으면(목록이 바뀜) 옛 것을 남기지 않는다
                _agent["ctx"][oid] = _agent_cur()
            _agent_apply(default)


_DATA_PATHS = re.compile(r"^/(?:api/(?:internal|regs|mcp/info)|api/regs/|_mcp/regs)")


_FETCH_ORG = re.compile(r"^([A-Z]\d{3,6})::")
_NO_DATA_TOOLS = ("find_org",)                          # 기관 내규 데이터가 필요 없는 도구(알리오 기관 찾기)
MCP_PREP_BUDGET = float(os.environ.get("NAEGYU_MCP_PREPARE_BUDGET", "30"))   # MCP 한 번에 처음 쓰는 기관을 받는 시간(초)


def _mcp_body():
    """MCP 요청 본문(JSON-RPC 한 건 또는 묶음) — 1MB 넘거나 깨졌으면 None(MCP 주소가 오류로 답한다)."""
    if (request.content_length or 0) > 1024 * 1024:
        return None
    try:
        return json.loads(request.get_data(cache=True) or b"null")
    except (ValueError, RecursionError):
        return None


def _mcp_calls(body) -> list:
    msgs = body if isinstance(body, list) else [body]
    return [m for m in msgs if isinstance(m, dict) and m.get("method") == "tools/call" and isinstance(m.get("params"), dict)
            and m["params"].get("name") not in _NO_DATA_TOOLS]


def _mcp_agency(calls: list):
    """이 요청의 기관 — 도구 인자 agency(기관명·기관코드), 또는 fetch id 앞의 기관코드('C0046::여비규정#제5조').
    없으면 None, 못 찾거나 기관이 둘 이상이면 LookupError."""
    want = []
    for m in calls:
        a = m["params"].get("arguments") if isinstance(m["params"].get("arguments"), dict) else {}
        v = a.get("agency")
        if v is not None and not isinstance(v, str):     # 숫자·목록을 말없이 기본 기관으로 답하지 않는다
            raise LookupError("agency 는 기관명이나 기관코드를 글로 넣으세요(예: \"한국마사회\", \"C0046\").")
        if isinstance(v, str) and v.strip():
            want.append(v.strip())
        elif m["params"].get("name") == "fetch":
            mm = _FETCH_ORG.match(str(a.get("id") or ""))
            if mm:
                want.append(mm.group(1))
    if not want:
        return None
    ids = {resolve_org(w) for w in dict.fromkeys(want)}
    if len(ids) > 1:
        raise LookupError("한 요청에는 기관을 하나만 정할 수 있습니다. 기관마다 따로 부르세요.")
    return ids.pop()


def _mcp_tool_reply(body, text: str):
    """요청의 도구 호출마다 같은 안내를 도구 결과(isError)로 — AI 가 읽고 사람에게 알리거나 같은 호출을 다시 한다."""
    msgs = body if isinstance(body, list) else [body]
    out = []
    for m in msgs:
        if not isinstance(m, dict) or "id" not in m or "method" not in m:
            continue
        if m.get("method") == "tools/call":
            out.append({"jsonrpc": "2.0", "id": m["id"],
                        "result": {"content": [{"type": "text", "text": text}], "isError": True}})
        else:
            out.append({"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32002, "message": text}})
    if not out:
        return Response(status=202)
    return jsonify(out if isinstance(body, list) else out[0]), 200


def _org_name(oid: str) -> str:
    info = (_read_json(os.path.join(org_dir(oid), "list.json")) or {}).get("org") or find_org(oid) or {}
    return (info.get("name") or "").strip()


def _mcp_prepare(oid: str, t0: float) -> str | None:
    """MCP 로 부른 기관이 아직 이 서버에 없으면 그 자리에서 알리오에서 받아 바꾼다(한 번에 약 30초 — 함수 제한 60초 안).
    다 되면 None, 아직이면 '같은 호출을 다시 부르라'는 안내 글. 받다 만 기관은 다음 호출이 이어서 받는다."""
    if not ready(oid):
        try:
            warm(oid, budget=15.0)                       # 다른 서버가 KV 에 남긴 변환본이 있으면 그것으로(1~2초)
        except Exception:                                # noqa: BLE001
            pass
    before = status(oid)
    if ready(oid) and not (before["total"] and before["pending"]):
        if before.get("stale"):                          # 오래 켜진 서버 — MCP 만 쓰는 기관도 알리오 목록을 뒤에서 다시 받는다(개정본은 다음 호출이 이어 받음)
            _refresh_list_bg(oid)
        return None
    name = _org_name(oid) or oid
    again = "같은 도구를 같은 인자로 다시 부르세요"
    N = _mods.get("server")
    if N is None:
        return f"{name}({oid}) 내규를 불러올 수 없습니다(서버 준비 전). 잠시 뒤 다시 시도하세요."
    if N._stats_limited("org-prepare", 30):
        return f"⏳ 내규를 불러오는 요청이 많습니다. 20초쯤 뒤에 {again}."
    if not _prep_sem.acquire(timeout=5):
        return f"⏳ 이 서버가 다른 기관 내규를 불러오는 중입니다. 10초쯤 뒤에 {again}."
    try:
        d = prepare(N, oid, budget=max(5.0, min(MCP_PREP_BUDGET, 38.0 - (time.time() - t0))), hard_end=t0 + 48)
    except ValueError:
        return f"알리오 공시 기관에서 기관코드 {oid}{'을' if _jong(oid) else '를'} 찾지 못했습니다. find_org 로 기관을 찾아 agency 에 넣으세요."
    except Exception as e:                               # noqa: BLE001 — ALIO 연결·응답 오류: 받은 것은 남기고 다음 호출이 이어 받는다
        print(f"[org] MCP 준비 실패({oid}): {type(e).__name__}: {str(e)[:120]}")
        return f"⏳ 알리오 응답이 늦거나 끊겼습니다. 받은 내규는 그대로 두었으니 10초쯤 뒤에 {again}."
    finally:
        _prep_sem.release()
    if ready(oid) and not d.get("pending"):
        return None
    if ready(oid) and not d.get("busy") and d.get("ready", 0) <= before.get("ready", 0):
        return None                                      # 이번에 더 받은 것이 없다(남은 파일이 계속 늦음) — 받은 것으로 답한다
    name = ((d.get("org") or {}).get("name") or name)
    got = f"{d.get('ready', 0)}/{d.get('total', 0)}건 받음" if d.get("total") else "목록 받는 중"
    return (f"⏳ {name}({oid}) 내규를 알리오에서 처음 불러오는 중입니다 — {got}. {again}"
            "(한 번에 약 30초씩 이어 받고, 보통 2~4번이면 끝납니다). 한 번 불러온 기관은 다음부터 바로 찾습니다.")


def _before():
    p = request.path or ""
    if p.startswith("/api/org/") or p.startswith("/org-regs/") or not (_DATA_PATHS.match(p) or p.startswith("/regulations/")):
        return None
    if request.method in ("GET", "HEAD", "OPTIONS") and re.match(r"^/_mcp/regs/?$", p):
        return None                                      # MCP 연결 안내 화면·CORS 확인 — 기관 내규 채우기를 기다리지 않는다
    t0 = time.time()
    mcp = bool(re.match(r"^/_mcp/regs/?$", p))           # 합친 MCP(/mcp)가 넘긴 조회 도구 호출
    body = None
    if mcp:
        tok = (os.environ.get("MCP_TOKEN") or "").strip()
        if tok:                                          # 토큰을 건 배포 — 인증 안 된 요청으로 기관 내규를 불러오지 않는다(주소가 401 로 답한다)
            got = request.headers.get("Authorization", "")
            got = got[7:].strip() if got.lower().startswith("bearer ") else ""
            got = got or (request.headers.get("X-MCP-Token") or "").strip() or (request.args.get("token") or "").strip()
            if not (got and hmac.compare_digest(got.encode("utf-8"), tok.encode("utf-8"))):
                return None
        body = _mcp_body()
        calls = _mcp_calls(body)
        try:
            a = _mcp_agency(calls)
        except LookupError as e:
            return _mcp_tool_reply(body, str(e))
        if a is not None:
            g._mcp_org = a
            g._mcp_org_arg = True
        if not calls:                                    # 연결·도구 목록·기관 찾기 — 기관 내규 데이터가 필요 없다
            return None
    oid = selected()
    if oid and oid == bundled_id():
        oid = ""                                         # 저장소 내규 그대로(의미 검색 색인까지 있는 판)
    if oid and _mods.get("server") is not None:
        _gc_maybe(_mods["server"])                       # 서버마다 12시간에 한 번 KV 중복 정리(뒤에서)
    if not oid:
        if require_pick():
            if mcp:
                return _mcp_tool_reply(body, "어느 기관 내규를 찾을지 정해야 합니다. 도구의 agency 인자에 기관명(예: 한국마사회)이나 "
                                             "ALIO 기관코드(예: C0046)를 넣으세요. 기관명이 헷갈리면 find_org 로 먼저 찾으세요.")
            return jsonify({"success": False, "need_org": True, "error": "먼저 기관을 고르세요."}), 409
        # 저장소 내규 요청도 잠금을 잡는다 — 다른 요청이 기관 데이터로 바꿔 끼운 동안 그 기관 글을 읽거나
        # 저장소 내규를 그 기관 캐시에 넣지 않게(한 서버가 요청을 동시에 받을 때)
        _swap_lock.acquire()
        g._ng_bundled = True
        return None
    if mcp:
        msg = _mcp_prepare(oid, t0)
        if msg:
            return _mcp_tool_reply(body, msg)
    elif not ready(oid) and not warm(oid):
        return jsonify({"success": False, "org_not_ready": True, "org": oid,
                        "error": "기관 내규를 준비하는 중입니다. 잠시 뒤 다시 시도하세요."}), 409
    if request.method != "GET" and p.startswith("/api/regs/"):
        return jsonify({"success": False, "error": "ALIO 에서 불러온 기관 내규는 여기서 올리거나 지울 수 없습니다."}), 403
    if time.time() - _last_used(oid) > 60:
        touch(oid)
    _swap_lock.acquire()
    default, gen = _current(), _ctx_gen.get(oid, 0)
    try:
        if oid not in _ctx:
            _ctx[oid] = _fresh(oid)
        _apply(_ctx[oid])
    except BaseException:
        # 바꿔 끼우다 멈추면 기본 데이터로 되돌리고 잠금을 푼다 — 기본 데이터가 그 기관 캐시로 남지 않게
        try:
            _apply(default)
        finally:
            _swap_lock.release()
        raise
    g._ng_org = (oid, default, gen)
    return None


def _teardown(_exc=None):
    if getattr(g, "_ng_bundled", False):
        g._ng_bundled = False
        _swap_lock.release()
    st = getattr(g, "_ng_org", None)
    if not st:
        return
    g._ng_org = None
    oid, default, gen = st
    try:
        if _ctx_gen.get(oid, 0) == gen:                  # 이 요청이 만든 기관 캐시를 남긴다(그 사이 목록이 바뀌어 버렸으면 남기지 않음)
            _ctx[oid] = _current()
        _apply(default)
    finally:
        _swap_lock.release()


ORGS_KEEP = 60 * 86400                   # 기관 목록 저장본을 두는 시간(하루가 지나면 새로 받고, 알리오가 안 될 때만 묵은 것을 쓴다)


def _orgs_load() -> dict | None:
    """기관 목록 저장본 — 이 서버 임시 파일과 KV 가운데 새것."""
    p = os.path.join(ORG_ROOT, "_orgs.json")
    cur = _read_json(p)
    if cur and time.time() - float(cur.get("at") or 0) < 86400:
        return cur
    N = _mods.get("server")
    kv = _kv_get(N, "_orgs", ["list"]).get("list") if N is not None else None   # “_orgs”는 기관코드 꼴이 아니라 기관별 정리·세기에 끼지 않는다
    if kv and float(kv.get("at") or 0) > float((cur or {}).get("at") or 0):
        try:
            _write_json(p, kv)
        except OSError:
            pass
        return kv
    return cur


def _orgs_save(item: dict) -> None:
    try:
        _write_json(os.path.join(ORG_ROOT, "_orgs.json"), item)
    except OSError:
        pass
    N = _mods.get("server")
    if N is not None:
        _kv_put(N, "_orgs", "list", item, ttl=ORGS_KEEP)      # 모든 기관이 함께 쓰는 한 벌(압축해 10KB 안팎)


def register(app, N) -> None:
    """내규똑똑 앱(app, 모듈 N)에 기관 선택 주소를 붙인다."""
    import naegyu_chunks
    import reg_attach
    _mods.update({"server": N, "chunks": naegyu_chunks, "attach": reg_attach})
    _pristine.update({"server": _clone_all(_snap(N, _SERVER_KEYS)), "attach": _clone_all(_snap(reg_attach, _ATTACH_KEYS))})
    _alio().set_org_store(_orgs_load, _orgs_save)
    app.before_request(_before)
    app.teardown_request(_teardown)

    @app.route("/api/org/kv-gc", methods=["POST"])
    def org_kv_gc():
        """관리자: 중복 KV TTL과 R2 후보를 점검한다(X-Upload-Token). 기관 단위 자동 삭제는 하지 않는다."""
        ok, msg = N._upload_authorized()
        if not ok:
            return jsonify({"success": False, "error": msg}), 403
        if not _kv_on(N):
            return jsonify({"success": False, "error": "KV(Upstash)가 연결돼 있지 않습니다."}), 400
        try:
            r = kv_gc(N, usage=request.args.get("usage") == "1")
            if request.args.get("room") == "1":
                r["room_freed"] = 0  # legacy response: eviction disabled
        except Exception as e:                           # noqa: BLE001
            return jsonify({"success": False, "error": f"KV 정리 실패: {type(e).__name__}"}), 502
        _gc_state["at"] = time.time()
        return jsonify({"success": True, **r})

    @app.route("/api/org/forget", methods=["POST"])
    def org_forget():
        """관리자: 한 기관 데이터(KV·R2·이 서버 임시 저장소)를 지운다 — 점검으로 불러 본 기관을 저장소에 남기지 않게.
        X-Upload-Token 또는 X-Test-Token(NAEGYU_TEST_TOKEN). ?dry=1 이면 세기만."""
        tt = os.environ.get("NAEGYU_TEST_TOKEN", "").strip()
        given = (request.headers.get("X-Test-Token") or "").strip()
        if given:                                        # 시험 토큰도 관리자 토큰처럼 IP 별로 틀린 횟수를 막는다(대입 방지)
            if N._auth_fail_blocked():
                return jsonify({"success": False, "error": "인증 실패가 너무 많습니다. 잠시 후 다시 시도하세요."}), 429
            ok = bool(tt and hmac.compare_digest(given.encode(), tt.encode()))
            if not ok:
                N._auth_fail_note()
        else:
            ok = N._upload_authorized()[0]
        if not ok:
            return jsonify({"success": False, "error": "권한이 없습니다."}), 403
        oid = valid_id(request.args.get("org"))
        if not oid:
            return jsonify({"success": False, "error": "기관 코드가 필요합니다."}), 400
        try:
            return jsonify({"success": True, "org": oid, **forget(N, oid, dry=request.args.get("dry") == "1")})
        except Exception as e:                           # noqa: BLE001
            return jsonify({"success": False, "error": f"지우기 실패: {type(e).__name__}"}), 502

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
        b = N._json_body() if request.is_json else None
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
            d = prepare(N, oid, retry_failed=retry, quick=(b or {}).get("quick") is True if isinstance(b, dict) else False)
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

    @app.route("/api/org/refresh", methods=["POST"])
    def org_refresh():
        """예전 방식으로 바꿔 둔 내규를 뒤에서 새로 바꾼다 — {org?, name?}. 그동안 있던 내규는 그대로 보인다."""
        b = N._json_body() if request.is_json else None
        b = b if isinstance(b, dict) else {}
        oid = valid_id(b.get("org")) or selected()
        if not oid or oid == bundled_id() or not ready(oid):
            return jsonify({"success": False, "error": "기관 내규가 준비되지 않았습니다."}), 409
        if N._stats_limited("org-refresh", 20):
            return jsonify({"success": False, "error": "요청이 너무 많습니다. 잠시 후 다시 시도하세요."}), 429
        name = str(b.get("name") or "").strip()[:120]
        if not _prep_sem.acquire(blocking=False):
            return jsonify({"success": True, "busy": True, "updated": 0, "refs": status(oid)["refs"]})
        try:
            return jsonify({"success": True, **refresh(N, oid, name, budget=30.0 if name else 20.0)})
        except Exception as e:                           # noqa: BLE001
            print(f"[org] 새로 바꾸기 실패({oid}): {type(e).__name__}: {str(e)[:120]}")
            return jsonify({"success": False, "error": "새로 받지 못했습니다. 있던 내규를 그대로 씁니다."}), 502
        finally:
            _prep_sem.release()

    @app.route("/api/org/compare")
    def org_compare():
        """고른 기관 내규의 이전 판과 비교 — ?name=규정명&i=이전 판 번호(0=직전 판)."""
        oid = selected()
        name = (request.args.get("name") or "").strip()[:120]
        if not oid or oid == bundled_id():
            return jsonify({"error": "기관을 고른 화면에서만 씁니다."}), 400
        if not name:
            return jsonify({"error": "name 파라미터가 필요합니다"}), 400
        if not ready(oid) and not warm(oid):
            return jsonify({"success": False, "org_not_ready": True, "error": "기관 내규를 준비하는 중입니다."}), 409
        if N._stats_limited("org-compare", 20):
            return jsonify({"error": "요청이 너무 많습니다. 잠시 후 다시 시도하세요."}), 429
        try:
            body, code = compare(N, oid, name, request.args.get("i"))
        except ValueError as e:
            return jsonify({"error": str(e)}), 422
        except Exception as e:                           # noqa: BLE001 — ALIO 연결·시간 초과 등
            msg = str(e) if getattr(e, "kind", "") else f"ALIO 에서 이전 판을 받지 못했습니다({type(e).__name__}). 잠시 뒤 다시 시도하세요."
            return jsonify({"error": msg}), 502
        return jsonify(body), code

    @app.route("/api/org/bundle")
    def org_bundle():
        """준비된 기관 내규를 서명한 묶음 조각으로 — 화면이 브라우저(IndexedDB)에 보관한다. ?org=&part="""
        oid = valid_id(request.args.get("org")) or selected()
        if not seal_key():
            return jsonify({"success": False, "disabled": True, "error": "브라우저 보관을 쓰지 않는 서버입니다."}), 404
        if N._stats_limited("org-bundle", 120):
            return jsonify({"success": False, "error": "요청이 너무 많습니다. 잠시 후 다시 시도하세요."}), 429
        if oid and not ready(oid):                        # 다른 서버 인스턴스가 준비한 기관 — KV 에 남긴 변환본으로 채운다(1~2초)
            try:
                warm(oid, budget=15.0)
            except Exception:                            # noqa: BLE001
                pass
        if not oid or not ready(oid):
            return jsonify({"success": False, "transient": True, "retry_after": 3, "error": "준비된 기관이 아닙니다."}), 404
        try:
            part = max(0, int(request.args.get("part", "0")))
        except ValueError:
            part = 0
        items = bundle_items(oid)
        # Stable across instances with identical signed content and ordering.
        items.sort(key=lambda item: item["k"])
        bundle_sha = hashlib.sha256(json.dumps(items, ensure_ascii=False, sort_keys=True,
                                                separators=(",", ":")).encode("utf-8")).hexdigest()
        parts = bundle_parts(items)
        if part >= len(parts):
            return jsonify({"success": True, "org": oid, "v": BUNDLE_V, "bundle_sha": bundle_sha, "part": part, "parts": len(parts), "items": []})
        # 한글을 \\uXXXX 로 풀면 3배로 커진다 — 그대로(UTF-8) 보낸다
        r = Response(json.dumps({"success": True, "org": oid, "v": BUNDLE_V, "bundle_sha": bundle_sha, "part": part, "parts": len(parts), "items": parts[part]},
                                ensure_ascii=False, separators=(",", ":")), mimetype="application/json")
        r.headers["Cache-Control"] = "no-store"
        return r

    @app.route("/api/org/file")
    def org_file():
        """받지 못한 내규의 ALIO 원본 파일을 그대로 내려준다(화면의 '원본 받기'). ?org=&key=idx:mod
        Vercel 응답 한도(4.5MB) 때문에 4MB 를 넘으면 파일 대신 이름·크기만 알려 준다."""
        oid = valid_id(request.args.get("org")) or selected()
        key = str(request.args.get("key") or "")[:80]
        if not oid or not key:
            return jsonify({"success": False, "error": "기관 코드와 규정이 필요합니다."}), 400
        if N._stats_limited("org-file", 10):
            return jsonify({"success": False, "error": "요청이 너무 많습니다. 잠시 후 다시 시도하세요."}), 429
        lst = _read_json(os.path.join(org_dir(oid), "list.json")) or {}
        r = next((x for x in lst.get("regs") or [] if _key(x) == key), None)
        if not r:
            return jsonify({"success": False, "error": "그 규정을 목록에서 찾지 못했습니다."}), 404
        A = _alio()
        deadline = time.time() + 40
        try:
            pick = A.pick_latest(A.rule_files(r, deadline))
            if not pick:
                return jsonify({"success": False, "error": "첨부 파일 없음"}), 404
            t0 = time.time()
            _, raw = A._request("GET", f"/download/rulefiledown.json?fileNo={pick['fileNo']}", binary=True, deadline=deadline)
        except Exception as e:                           # noqa: BLE001
            return jsonify({"success": False, "error": str(e)[:200] or type(e).__name__}), 502
        name = pick.get("fileName") or "file.bin"
        if len(raw) > 4 * 1024 * 1024:
            return jsonify({"success": True, "too_large": True, "name": name, "size": len(raw),
                            "seconds": round(time.time() - t0, 1), "url": _alio_url(r)})
        resp = Response(raw, mimetype="application/octet-stream")
        resp.headers["Content-Disposition"] = "attachment; filename*=UTF-8''" + urllib.parse.quote(name)
        resp.headers["X-Download-Seconds"] = f"{time.time() - t0:.1f}"
        resp.headers["Cache-Control"] = "no-store"
        return resp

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
        except (ValueError, OSError, EOFError, RecursionError):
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
        if "%" in subpath:                               # Vercel 은 한글 경로를 %EC%97… 그대로 넘긴다(운영: 원문 링크가 모두 '없는 파일입니다')
            subpath = urllib.parse.unquote(subpath)
        if "\0" in subpath:
            return Response("없는 파일입니다.", status=404, mimetype="text/plain; charset=utf-8")
        root = os.path.realpath(os.path.join(org_dir(oid), "regulations")) if oid else ""
        p = os.path.realpath(os.path.join(root, subpath)) if root else ""
        if not root or not p.startswith(root + os.sep):
            return Response("없는 파일입니다.", status=404, mimetype="text/plain; charset=utf-8")
        if not os.path.isfile(p) and (not ready(oid) or not status(oid)["done"]):
            # 이 서버(인스턴스)에 그 기관 내규가 없거나 일부만 있다 — 다른 서버가 KV·R2 에 둔 것으로 채워 본다.
            # (화면의 별지·원문 링크가 그 기관을 불러 둔 적 없는 서버나, 일부만 받아 둔 서버로 가면 '없는 파일입니다'가 떴다 —
            #  운영: 우체국시설관리단 「여비지급 세칙」 원문)
            try:
                if not ready(oid):
                    warm(oid)
                if ready(oid) and not os.path.isfile(p):
                    prepare(N, oid, budget=1.0, lock_wait=5.0)   # 저장소에 있는 것만 채운다(ALIO 에서 새로 받지 않을 만큼 짧게)
            except Exception:                            # noqa: BLE001
                pass
            if not os.path.isfile(p) and (not ready(oid) or not status(oid)["done"]):
                return Response(
                    "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
                    "<meta http-equiv=refresh content=6><title>불러오는 중</title>"
                    "<p style='font:15px/1.7 system-ui,sans-serif;padding:20px'>이 기관 내규를 서버에 불러오는 중입니다. "
                    "잠시 뒤 저절로 다시 엽니다.</p>", status=503, mimetype="text/html",
                    headers={"Retry-After": "6", "Cache-Control": "no-store"})
        if not os.path.isfile(p):
            return Response("없는 파일입니다.", status=404, mimetype="text/plain; charset=utf-8")
        from flask import send_file
        r = send_file(p)
        r.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'none'; object-src 'none'; frame-src 'none'; "
                                                "style-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'")
        r.headers["X-Content-Type-Options"] = "nosniff"
        return r
