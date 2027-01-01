"""
내규똑똑 — 기관 내규·국가법령 종합 검색 서비스
배포: Vercel / Render / Railway
로컬: python run_local.py
"""

import os, json, re, time, threading, webbrowser, base64
import concurrent.futures as _cf
from collections import OrderedDict
from functools import lru_cache
from hashlib import sha256
import xml.etree.ElementTree as ET
# 신뢰할 수 없는 XML(업로드 파일·외부 법령 XML)의 엔티티 폭탄(billion laughs) 방어.
# defusedxml 이 있으면 그 파서를 쓴다 — 모듈 첫 로드(냉시 시작)에서 70ms 를 차지해 첫 사용 때 불러온다.
_DEFUSED = {"fromstring": None}


def _xml_fromstring(s):
    if _DEFUSED["fromstring"] is None:
        try:
            import defusedxml.ElementTree as _DET
            _DEFUSED["fromstring"] = _DET.fromstring
        except Exception:
            _DEFUSED["fromstring"] = ET.fromstring
    return _DEFUSED["fromstring"](s)
import urllib3
from urllib.parse import quote
from flask import Flask, request, jsonify, redirect, Response
from privacy import mask_pii, log_safe  # 개인정보를 다루지 않기(외부 AI·로그)
from flask_cors import CORS
import requests as req_lib
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


# ── 기관 설정 — 에이전트와 같은 org_config.json(ORG_CONFIG 로 다른 파일)을 읽는다 ──
def _load_org() -> dict:
    """기관 이름·약칭과 내규똑똑 화면 문구(naegyu: brand·home·secretary_url·law_keywords)."""
    path = os.environ.get("ORG_CONFIG") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "org_config.json")
    try:
        with open(path, encoding="utf-8") as f:
            c = json.load(f)
    except Exception:
        c = {}
    n = c.get("naegyu") if isinstance(c.get("naegyu"), dict) else {}
    name = (c.get("org_name") or "우리 기관").strip()
    short = (c.get("org_short") or name).strip()
    stale = [p[0] for p in (c.get("stale_terms") or []) + (c.get("stale_words") or [])
             if isinstance(p, (list, tuple)) and p and isinstance(p[0], str) and len(p[0]) >= 2]
    return {"name": name, "short": short, "brand": (n.get("brand") or short).strip(),
            "home": (n.get("home") or "").strip(), "secretary_url": (n.get("secretary_url") or "").strip(),
            "law_keywords": [str(x) for x in (n.get("law_keywords") or []) if str(x).strip()][:30],
            "email_domain": (c.get("email_domain") or "").strip(), "stale_names": stale}


ORG = _load_org()
import naegyu_orgs as _naegyu_orgs  # noqa: E402  (Flask·alio 만 쓰는 가벼운 모듈 — 등록은 맨 아래)

app = Flask(__name__)
# CORS는 교차 출처(다른 웹사이트) 호출에만 적용된다. 이 앱의 프론트엔드는
# 동일 출처(/api/... 상대경로)라 아래 제한과 무관하게 항상 동작한다.
# 열린 CORS를 두면 임의의 외부 사이트가 브라우저에서 서버의 AI 키를 대신
# 소모할 수 있으므로, 허용 출처를 이 서비스 도메인·로컬 개발로 제한한다.
# 커스텀 도메인 등은 ALLOWED_ORIGINS(쉼표 구분)로 추가할 수 있다.
_origins_env = os.environ.get("ALLOWED_ORIGINS", "").strip()
if _origins_env:
    _cors_origins = [o.strip() for o in _origins_env.split(",") if o.strip()]
else:
    _cors_origins = [
        # 운영 주소와 이 팀(kimjs3176-5164s-projects)의 미리보기 주소만 — 다른 주소는 ALLOWED_ORIGINS 로 더한다
        re.compile(r"^https://reg-agent\.vercel\.app$"),
        re.compile(r"^https://reg-agent-git-[a-z0-9-]+-kimjs3176-5164s-projects\.vercel\.app$"),
        re.compile(r"^http://localhost(:\d+)?$"),
        re.compile(r"^http://127\.0\.0\.1(:\d+)?$"),
    ]
CORS(app, origins=_cors_origins)

# 요청 본문 크기 제한 — 업로드 최대치(REG_UPLOAD_MAX_MB) + 여유. 넘으면 읽기 전에 413.
app.config["MAX_CONTENT_LENGTH"] = (int(os.environ.get("REG_UPLOAD_MAX_MB", "40")) + 5) * 1024 * 1024


@app.errorhandler(413)
def _too_large(_e):
    return jsonify({"error": "요청이 너무 큽니다. 파일 크기를 확인하세요."}), 413


_SECRET_PARAM_RE = re.compile(r"(?i)\b(service_?key|crtfc_?key|api_?key|key|oc|token|access_token)=([^&\s'\")]+)")


def _redact(text: str) -> str:
    """URL 쿼리에 실린 키·토큰 값을 *** 로 가린다(로그·응답 공용)."""
    return _SECRET_PARAM_RE.sub(lambda m: f"{m.group(1)}=***", str(text or ""))


import builtins as _builtins


def print(*args, **kw):  # noqa: A001 — 이 모듈의 모든 로그: 키·토큰(?OC=… 등)을 가려서 남긴다
    """requests 예외 문구에는 요청 URL(?OC=법제처키)이 그대로 들어 있다 — 로그에 키가 새지 않게 가린다."""
    _builtins.print(*(_redact(str(a)) for a in args), **kw)


def _log_exc() -> None:
    """traceback.print_exc() 대신 — 예외 원문(요청 URL 의 키 포함)을 가려서 남긴다."""
    import sys as _s, traceback as _tb
    print(_tb.format_exc(), end="", file=_s.stderr)


def _safe_err(e) -> str:
    """사용자에게 보여 줄 오류 문구. 외부 연결 오류는 원문(요청 URL·서비스키 포함) 대신 고정 문구로,
    그 밖의 오류도 키 값을 가리고 길이를 줄인다. 상세 원문은 서버 로그에만(가려서) 남긴다."""
    if isinstance(e, req_lib.exceptions.Timeout):
        return "외부 서버 응답 시간 초과"
    if isinstance(e, req_lib.exceptions.RequestException) or "ConnectionPool" in str(e) or "Max retries" in str(e):
        return "외부 서버에 연결할 수 없습니다"
    return _redact(str(e))[:200] or type(e).__name__


def _err_status(e, default: int = 500) -> int:
    """외부 API 장애는 서버 버그(500)가 아니라 502/504 로 응답한다."""
    if isinstance(e, req_lib.exceptions.Timeout):
        return 504
    if isinstance(e, (req_lib.exceptions.RequestException, ConnectionError, TimeoutError, OSError)):
        return 502
    return default


def _debug_allowed() -> bool:
    """?debug=1 진단 출력(외부 응답 원문 등)은 관리자만 — 업로드 토큰이 맞거나 DEBUG_ENDPOINTS=1 일 때."""
    if not request.args.get("debug"):
        return False
    if os.environ.get("DEBUG_ENDPOINTS") == "1":
        return True
    tok = (request.headers.get("X-Upload-Token") or "").strip()
    want = os.environ.get("REG_UPLOAD_TOKEN", "").strip()
    if not (tok and want) or _auth_fail_blocked():
        return False
    import hmac
    if hmac.compare_digest(tok.encode(), want.encode()):
        return True
    _auth_fail_note()
    return False


_FANOUT_PER_MIN = max(10, int(os.environ.get("FANOUT_RATE_PER_MIN", "120") or 120))


def _fanout_limited() -> bool:
    """외부 API 를 수십 번 부르는 무거운 검색의 IP별 분당 호출 제한(기관 공용 IP 고려해 넉넉히)."""
    return _stats_limited("fanout", _FANOUT_PER_MIN)


def _too_many():
    return jsonify({"error": "요청이 너무 많습니다. 잠시 후 다시 시도해 주세요."}), 429


def _json_body():
    """JSON 객체 본문만 받는다. 배열·숫자·문자열·깨진 JSON 이면 None(호출부에서 400)."""
    try:
        d = request.get_json(silent=True)
    except RecursionError:                            # 지나치게 깊은 중첩(silent 가 막지 못한다)
        return None
    return d if isinstance(d, dict) else None


def _cur_org_name() -> str:
    """지금 요청이 보는 기관 이름 — 기관 선택 모드면 고른 기관, 아니면 저장소 기관.
    저장해 둔 목록에서만 읽는다: 에이전트 잠금을 잡은 채 알리오를 부르면 그동안 다른 에이전트 요청이 모두 멈춘다."""
    try:
        import naegyu_orgs as _o
        oid = _o.selected()
        if not oid or oid == _o.bundled_id():
            return ORG["name"]
        info = (_o._read_json(os.path.join(_o.org_dir(oid), "list.json")) or {}).get("org") or {}
        return str(info.get("name") or "").strip() or "우리 기관"
    except Exception:
        return ORG["name"]


def _law_versions(laws, name: str) -> tuple:
    """검색 결과에서 같은 이름의 판들을 시행 순서로 → (판 목록, 현행 판의 위치). 공포만 되고 아직 시행 전인 판은 현행 뒤에 온다."""
    same = [l for l in laws if (l.get("법령명한글") or "") == name]
    dig = lambda l, k: re.sub(r"\D", "", str(l.get(k) or ""))[:8]
    same.sort(key=lambda l: (dig(l, "시행일자") or dig(l, "공포일자"), dig(l, "공포일자")))
    today = (datetime.now(timezone.utc) + timedelta(hours=9)).strftime("%Y%m%d")      # 한국 날짜
    cur = next((i for i in range(len(same) - 1, -1, -1) if str(same[i].get("현행연혁코드") or "").strip() == "현행"), None)
    if cur is None:
        cur = next((i for i in range(len(same) - 1, -1, -1) if dig(same[i], "시행일자") <= today), len(same) - 1)
    return same, cur


def _law_all_versions(law_name: str) -> tuple:
    """법령의 모든 판(연혁·현행·시행예정)을 시행 순서로 → (판 목록, 현행 판의 위치).
    target=law 목록은 현행만 주므로 시행일 법령 목록(eflaw)에서 찾고, 거기 없을 때만 law 로 되돌아간다."""
    lid = (_lookup_law(law_name) or {}).get("id") or ""
    for params in ({"target": "eflaw", "query": law_name, "display": "100", "sort": "efdes", **({"LID": lid} if lid else {})},
                   {"target": "law", "query": law_name, "display": "20"}):
        laws = (_law_get_json(params).get("LawSearch") or {}).get("law") or []
        if isinstance(laws, dict):
            laws = [laws]
        by_mst: dict = {}                     # 조문마다 시행일이 다른 판은 같은 일련번호로 여러 줄 온다 → 한 판으로(현행 줄 우선, 다음은 먼저 시행된 줄)
        rank = lambda l: (str(l.get("현행연혁코드") or "").strip() != "현행", str(l.get("시행일자") or ""))
        for i, l in enumerate(laws):
            k = l.get("법령일련번호") or f"#{i}"
            if k not in by_mst or rank(l) < rank(by_mst[k]):
                by_mst[k] = l
        same, cur = _law_versions(list(by_mst.values()), law_name)
        if same:
            return same, cur
    return [], -1


def _bad_body():
    return jsonify({"error": "요청 형식이 올바르지 않습니다(JSON 객체가 필요합니다)."}), 400


def _int_arg(name: str, default: int, lo: int, hi: int) -> int:
    """정수 쿼리 파라미터 — 숫자가 아니면 기본값, 범위를 벗어나면 잘라 낸다."""
    try:
        v = int(str(request.args.get(name, default)).strip())
    except (TypeError, ValueError):
        v = default
    return max(lo, min(hi, v))

OC   = os.environ.get("LAW_OC", "").strip()   # 법제처 OpenAPI OC 키(필수) — 환경변수 LAW_OC 로만 설정
if not OC:
    print("[경고] 환경변수 LAW_OC(법제처 OC 키)가 없습니다 — 국가법령 조회가 동작하지 않습니다.", flush=True)
BASE = "https://www.law.go.kr/DRF"
HEADERS = {
    "User-Agent":      ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/124.0.0.0 Safari/537.36"),
    "Accept":          "application/json, text/html, */*;q=0.9",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate, br",
    "Referer":         "https://www.law.go.kr/",
    "Origin":          "https://www.law.go.kr",
    "Connection":      "keep-alive",
    "Cache-Control":   "no-cache",
}

# ── 재시도 정책이 적용된 requests 세션 ────────────────────────────────────────
def _make_session(verify: bool = True) -> req_lib.Session:
    retry = Retry(
        total=2,                              # 최대 2회 재시도(코드 쪽 재시도와 겹쳐 수십 초로 늘던 것 축소)
        backoff_factor=0.5,                   # 0.5→1.0s
        status_forcelist={429, 500, 502, 503, 504},
        allowed_methods={"GET", "POST"},
        raise_on_status=False,
        # ConnectionReset/ProtocolError 재시도 허용
        respect_retry_after_header=False,
        read=0,                               # 응답 대기 시간 초과는 다시 보내지 않는다 — 함수 제한(60초) 안에 끝나게(연결 실패만 다시)
    )
    adapter = HTTPAdapter(
        max_retries=retry,
        pool_connections=8,
        pool_maxsize=24,
    )
    s = req_lib.Session()
    s.mount("https://", adapter)
    s.mount("http://",  adapter)
    s.headers.update(HEADERS)
    s.verify = verify
    return s

# 기본 세션은 TLS 인증서를 검증한다(GitHub 토큰·Google API 키 전송에 사용).
_SESSION = _make_session()
# 법제처(law.go.kr)는 중간 인증서를 보내지 않는다 — 검증을 끄지 않고 그 중간 인증서를 더한 묶음으로 검증한다(law_tls).
# REQUESTS_CA_BUNDLE 등 환경변수가 세션 값을 덮지 않게 요청마다 verify 를 넘긴다.
from law_tls import law_ca_bundle as _law_ca_bundle  # noqa: E402
_LAW_CA = _law_ca_bundle()
_LAW_SESSION = _make_session(verify=_LAW_CA)

# 최근 검색어·즐겨찾기는 각 사용자 브라우저(localStorage)에만 저장한다.
# (예전 서버 메모리 목록은 모든 사용자가 공유돼 다른 사람의 검색어가 보였으므로 제거)

# ── 공통 HTTP 헬퍼 ────────────────────────────────────────────────────────────
# 타임아웃: (연결 대기, 읽기 대기)
_T_JSON = (5, 12)   # JSON 검색
_T_XML  = (5, 20)   # XML 조문 전문

from contextlib import contextmanager


@contextmanager
def _pool(n: int):
    """ThreadPoolExecutor 대용 — with 블록을 벗어날 때 남은 작업을 기다리지 않는다.
    (with ThreadPoolExecutor 는 shutdown(wait=True) 라 as_completed(timeout=…) 가 끝나도
    느린 작업이 다 끝날 때까지 응답이 묶였다.)"""
    ex = _cf.ThreadPoolExecutor(max_workers=n)
    try:
        yield ex
    finally:
        ex.shutdown(wait=False, cancel_futures=True)


def _decode(raw: bytes) -> str:
    for enc in ("utf-8", "euc-kr"):
        try:
            return raw.decode(enc, errors="strict")
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")

def _read_timed_out(e) -> bool:
    """urllib3 가 응답 대기 초과(ReadTimeoutError)를 ConnectionError 로 감싸 올린 것인가."""
    from urllib3.exceptions import ReadTimeoutError
    inner = e.args[0] if getattr(e, "args", None) else None
    return isinstance(getattr(inner, "reason", None), ReadTimeoutError) or "Read timed out" in str(e)


def _law_get_json(params: dict, timeout=None) -> dict:
    """법제처 목록 조회(lawSearch.do) → {"LawSearch": {"totalCnt": …, "law": [{…}]}} 모양의 dict.
    JSON 응답은 오류 없이 빈 목록을 주는 때가 있어(같은 검색이 XML 로는 나온다) XML 로 받아 같은 모양으로 바꾼다."""
    root = _law_get_xml("lawSearch.do", params, timeout=timeout)
    if not root.tag.endswith("Search"):       # 키 오류·점검 안내 등 — '결과 없음'으로 굳히지 않는다
        raise ValueError("법제처 목록 응답이 아닙니다")
    out: dict = {}
    for el in root:
        if len(el):
            out.setdefault(el.tag, []).append({c.tag: (c.text or "").strip() for c in el})
        else:
            out[el.tag] = (el.text or "").strip()
    return {root.tag: out}

def _law_get_xml(endpoint: str, params: dict, timeout=None) -> ET.Element:
    timeout = timeout or _T_XML
    last_err = None
    for attempt in range(2):                  # 세션 재시도(2회)와 합쳐 최대 6회 시도
        try:
            r = _LAW_SESSION.get(
                f"{BASE}/{endpoint}",
                params={**params, "OC": OC, "type": "XML"},
                timeout=timeout, verify=_LAW_CA,
            )
            r.raise_for_status()
            text = _decode(r.content).strip().lstrip("\ufeff")
            text = re.sub(r"<\?xml[^?]*\?>", "", text, count=1).strip()
            if not text:
                raise ValueError("빈 XML 응답")
            return _xml_fromstring(text)
        except (req_lib.exceptions.ConnectionError,
                req_lib.exceptions.ChunkedEncodingError) as e:
            if _read_timed_out(e):            # 이미 제한 시간만큼 기다렸다 — 또 기다리면 함수 제한(60초)을 넘는다
                raise
            last_err = e
            time.sleep(0.6 * (attempt + 1))
            continue
    raise last_err


def _is_valid_law_xml(root: ET.Element) -> bool:
    """법제처 XML 응답이 유효한 법령 데이터인지 확인."""
    for tag in ("message", "Message", "error", "Error"):
        el = root.find(f".//{tag}")
        if el is not None and el.text:
            txt = el.text.strip()
            if any(w in txt for w in ("없습니다", "없음", "오류", "error", "invalid")):
                return False
    return len({el.tag for el in root.iter()}) > 3


# 번호 태그 목록 (이 태그의 텍스트는 내용에서 제외)
_NO_TAGS = {"항번호","호번호","목번호","조번호","조문번호","항수","호수","목수",
            "조수","장번호","절번호","관번호","편번호"}
# 구조 컨테이너 (직접 텍스트 없이 자식만 가짐)

def _node_text(el) -> str:
    """단일 노드의 직접 텍스트만 반환 (자식 텍스트 제외)"""
    return (el.text or "").strip()

# ── 항/호/목 계층 깊이 ────────────────────────────────────────────────────────
# 법제처 XML은 <목>을 <호>의 자식이 아니라 <항>의 자식(= <호>의 형제)으로 내려준다.
# 따라서 부모를 따라 깊이를 세면 목이 누락되므로, 태그별 고정 깊이를 사용한다.
_ITEM_DEPTH = {"항": 1, "호": 2, "목": 3, "호목": 3}
# 각 계층의 (번호 태그, 내용 태그)
_ITEM_TAGS = {
    "항":   ("항번호", "항내용"),
    "호":   ("호번호", "호내용"),
    "목":   ("목번호", "목내용"),
    "호목": ("목번호", "목내용"),
}
_CONTENT_TAGS = ("조문내용", "항내용", "호내용", "목내용")

# 내용 텍스트 맨 앞의 항·호·목 번호 패턴
#   ① / 1. / 1의2. / 가. / 가의2. / (1) / 1) / 가)
_NUM_PREFIX_RE = re.compile(
    r"^(?:[①-⑮㉑-㉟]"                       # 동그라미 숫자(항)
    r"|\d{1,3}(?:의\d{1,3})?\s*[.)]"        # 1.  1의2.  1)   (연도 '2024.' 오인 방지: 3자리 이내)
    r"|[가-힣](?:의\d{1,3})?\s*[.)]"        # 가.  가의2.  가)
    r"|\(\s*\d{1,3}\s*\)"                   # (1)
    r")"
)
def _split_no(depth: int, no: str, txt: str) -> tuple:
    """
    (번호, 내용) 을 확정한다.
      · 내용이 번호를 이미 품고 있으면 떼어내어 중복 표기를 막는다
        (예: 번호 '1의2.' + 내용 '1의2. 농업기계의 보급…' → ('1의2.', '농업기계의 보급…'))
      · 번호 태그가 비어 있어도 내용 앞의 번호를 인식해 계층 들여쓰기에 쓴다
      · depth 0(조문 본문)은 '제N조(제목)' 형태를 그대로 두어야 하므로 분리하지 않는다
    """
    no, txt = (no or "").strip(), (txt or "").strip()
    if depth <= 0 or not txt:
        return no, txt

    if no and txt.startswith(no):
        return no, txt[len(no):].lstrip()

    # 번호 태그가 없거나 표기가 달라도(1 vs 1.) 본문 앞 번호를 그대로 신뢰한다
    m = _NUM_PREFIX_RE.match(txt)
    if m:
        return m.group().strip(), txt[m.end():].lstrip()

    return no, txt


def _render_jo_struct(u: ET.Element) -> list:
    """
    <조문단위> 하나를 읽어 계층 구조를 가진 항목 리스트로 반환한다.
      [{"depth": 0, "no": "", "text": "제2조(정의) …"},
       {"depth": 2, "no": "1.", "text": "\"농업기계\"란 …"},
       {"depth": 3, "no": "가.", "text": "농림축산물의 생산에 …"}, …]
    depth 0=조문본문, 1=항, 2=호, 3=목.
    프론트엔드는 이 깊이로 매달린 들여쓰기(hanging indent)를 적용한다.
    """
    items = []

    def _emit(depth: int, no: str, txt: str):
        no, txt = _split_no(depth, no, txt)
        if no or txt:
            items.append({"depth": depth, "no": no, "text": txt})

    def _walk(node: ET.Element, depth: int):
        tag = node.tag

        if tag in _NO_TAGS:
            return                              # 번호 태그는 부모에서 처리

        if tag in _ITEM_TAGS:                   # 항 / 호 / 목
            d = _ITEM_DEPTH.get(tag, depth)
            no_tag, con_tag = _ITEM_TAGS[tag]
            _emit(d, _node_text(node.find(no_tag)) if node.find(no_tag) is not None else "",
                     _node_text(node.find(con_tag)) if node.find(con_tag) is not None else "")
            for child in node:                  # 하위 계층(호·목)은 문서 순서대로
                if child.tag in (no_tag, con_tag):
                    continue
                _walk(child, d)
            return

        if tag in _CONTENT_TAGS:                # 조문내용 등 단독 내용 태그
            _emit(depth, "", _node_text(node))
            if node.tail and node.tail.strip():
                _emit(depth, "", node.tail.strip())
            return

        for child in node:                      # 기타 컨테이너: 자식 순회
            _walk(child, depth)

    for child in u:
        if child.tag in ("조번호", "조문번호", "조문가지번호", "조문제목", "조제목"):
            continue                            # 번호·제목은 별도 필드로 추출
        _walk(child, 0)

    return items


def _struct_to_text(items: list) -> str:
    """계층 항목 리스트를 들여쓴 평문으로 변환(기존 조문내용 필드 호환)."""
    lines = []
    for it in items:
        indent = "  " * max(0, it.get("depth", 0) - 1)
        no, txt = it.get("no", ""), it.get("text", "")
        lines.append(f"{indent}{(no + ' ' + txt).strip() if no else txt}")
    return "\n".join(l for l in lines if l.strip())


# ── 법령MST 취득 (XML 검색 → 태그 추출) ──────────────────────────────────────
_MST_TAGS  = ("법령MST", "법령Mst", "행정규칙MST", "행정규칙Mst", "lawMst", "MST", "mst",
              "법령일련번호", "행정규칙일련번호")
_NAME_TAGS = ("법령명한글", "법령명", "행정규칙명")


_LAW_DOTS = "·ㆍ‧･・∙•"


def _law_key(s: str) -> str:
    """법령명 견주기용 — 띄어쓰기와 가운뎃점(·ㆍ‧ 등 글꼴마다 다른 점)을 뺀다(api_server._name_key 와 같은 기준)."""
    return re.sub(f"[\\s{_LAW_DOTS}]+", "", s or "").lower()


def _law_dot_variants(name: str) -> list:
    """가운뎃점이 든 이름의 검색어 — 법제처 법령 표기(ㆍ) 먼저, 행정규칙에 섞여 있는 키보드 표기(·)는 그다음."""
    return list(dict.fromkeys(re.sub(f"\\s*[{_LAW_DOTS}]\\s*", d, name or "").strip() for d in "ㆍ·"))


def _mst_of(item: ET.Element) -> str:
    for tag in _MST_TAGS:
        v = (item.findtext(tag) or "").strip()
        if v:
            return v
    return ""


_LOOKUP_CACHE = None          # _LruDict — 아래 _LruDict 정의 뒤에 만든다
_LOOKUP_TTL = 6 * 3600
_LOOKUP_MISS_TTL = 600        # '그런 이름의 법령 없음'(법제처가 정상 응답)도 10분 기억 — 같은 헛조회 반복 방지


def _lookup_law(law_name: str, target: str = "law") -> dict:
    """법령명 → {"mst","id","name","rank",…}. 메모리 캐시(찾음 6시간·없음 10분) → 법제처 순.
    같은 법령을 검색마다 다시 찾느라 법제처를 부르던 왕복을 줄인다. 연결 오류로 못 찾은 것은 기억하지 않는다."""
    key = f"{target}:{_norm_key(law_name)}"
    hit = _LOOKUP_CACHE.get(key) if _LOOKUP_CACHE is not None else None
    if hit and time.time() - hit[0] < (_LOOKUP_TTL if hit[1].get("mst") else _LOOKUP_MISS_TTL):
        return dict(hit[1])
    out = _lookup_law_live(law_name, target)
    failed = out.pop("_err", False)
    if _LOOKUP_CACHE is not None and (out.get("mst") or not failed):
        _LOOKUP_CACHE[key] = (time.time(), dict(out))
    return out


def _lookup_law_live(law_name: str, target: str = "law") -> dict:
    """
    법령명 → {"mst", "id", "name", "rank"}.
    · 법제처 검색은 질의어를 포함하는 다른 법령을 먼저 주는 경우가 있어
      (예: '특허법' → '특허료 등의 징수규칙') 이름이 정확히 일치하는 항목을 우선한다.
    · 같은 이름이 여러 건(현행·시행예정·연혁)일 때는 '현행'을 우선하고, 그다음
      시행일(오늘 이전) → 공포일이 최신인 항목을 고른다. 첫 항목을 무조건 쓰면
      이전 시행본(MST)에 연결돼 최신 법령과 어긋나던 문제를 막는다.
    · id(법령ID)는 버전과 무관한 법령 식별자라 lawService.do?ID= 로 조회하면
      법제처가 항상 현행 본문을 준다(MST는 특정 시행본의 일련번호).
    """
    out = {"mst": "", "id": "", "name": "", "rank": 99}
    try:
        want = _law_key(law_name)
        root, items = None, []
        for qv in _law_dot_variants(law_name):     # 앞 표기로 같은 이름을 못 찾을 때만 다음 표기로 다시 찾는다
            r = _law_get_xml("lawSearch.do", {"target": target, "query": qv, "display": "30"})
            got = [el for el in r if _mst_of(el)] or \
                  [el for el in r.iter() if el is not r and _mst_of(el)]
            exact = any(_law_key(el.findtext(t) or "") == want for el in got for t in _NAME_TAGS)
            if root is None or exact or (got and not items):
                root, items = r, got
            if exact:
                break
        today = time.strftime("%Y%m%d")

        def _txt(it, *tags):
            for t in tags:
                v = (it.findtext(t) or "").strip()
                if v:
                    return v
            return ""

        best_key = None
        for it in items:
            nm = _txt(it, *_NAME_TAGS)
            n = _law_key(nm)
            rank = (0 if n == want else            # 완전 일치
                    1 if n.startswith(want) else   # '특허법 시행령' 류
                    2 if want in n else 3)         # 부분 포함 → 무관
            status = _txt(it, "현행연혁코드", "현행연혁구분", "현행여부")
            ef = re.sub(r"\D", "", _txt(it, "시행일자"))[:8]
            anc = re.sub(r"\D", "", _txt(it, "공포일자", "발령일자"))[:8]
            cur = 0 if (status == "현행" or (not status and (not ef or ef <= today))) else 1
            # 작은 값이 우선: 일치도 → 현행 → (시행일이 오늘 이전인) 최신 시행일 → 최신 공포일
            key = (rank, cur, 0 if (ef and ef <= today) else 1,
                   -int(ef or 0) if ef and ef <= today else 0, -int(anc or 0))
            if best_key is None or key < best_key:
                best_key = key
                out = {"mst": _mst_of(it),
                       "id": _txt(it, "법령ID", "행정규칙ID"),
                       "name": nm, "rank": rank, "status": status, "ef": ef,
                       "type": _txt(it, "법령구분명", "행정규칙종류명"),
                       "org": _txt(it, "소관부처명"),
                       "anc": _txt(it, "공포일자", "발령일자")}
        if out["mst"]:
            print(f"[MST] '{law_name}'({target}) → MST={out['mst']} ID={out['id']} "
                  f"(선택:'{out['name']}' 일치도={out['rank']} 상태={out.get('status')} 시행={out.get('ef')})")
            return out

        # 항목 단위 추출이 실패하면 문서 전체에서 첫 태그 사용(구버전 동작)
        for tag in _MST_TAGS:
            el = root.find(f".//{tag}")
            if el is not None and el.text and el.text.strip():
                print(f"[MST] '{law_name}'({target}) fallback {tag}={el.text.strip()}")
                out["mst"] = el.text.strip()
                return out
        if root.tag in ("LawSearch", "AdmRulSearch") and (root.findtext("totalCnt") or "").strip() == "0":
            out["not_found"] = True            # 응답에서 확인된 실제 0건
        else:
            out["_err"] = True                 # 예상하지 못한 XML은 0건이라고 단정하지 않는다
        print(f"[MST] '{law_name}'({target}) 실패 — 태그: {sorted({e.tag for e in root.iter()})}")
    except Exception as e:
        print(f"[MST] 오류: {e}")
        out["_err"] = True                     # 연결·응답 오류 — '없음'으로 기억하지 않는다
    return out


def _get_mst(law_name: str, target: str = "law") -> str:
    """법령명 → MST(일련번호). 선택 규칙은 _lookup_law 참고."""
    return _lookup_law(law_name, target).get("mst", "")


def _fetch_law_root(law_name: str, target: str = "law", timeout=None, info: dict = None):
    """
    법령명으로 본문 XML(root)을 가져온다. 국가법령은 법령ID(→ 현행 본문)를 먼저 쓰고,
    실패하면 선택된 시행본의 MST로 조회한다. (MST 값을 ID 파라미터로 넣던 과거 폴백은
    전혀 다른 법령을 가져올 수 있어 쓰지 않는다.)
    """
    ref = info if info is not None else _lookup_law(law_name, target)
    # 행정규칙 본문도 lawService.do(target=admrul)로 받는다 — admRulService.do 는 법제처에 없는 주소라
    # 연결이 끊겨 모든 행정규칙(훈령·예규·고시)이 '조문을 가져오지 못했습니다'로 나왔다
    endpoint = "lawService.do"
    tries = []
    if target == "law" and ref.get("id"):
        tries.append({"target": target, "ID": ref["id"]})
    if target == "admrul":
        if ref.get("mst"):
            tries.append({"target": target, "ID": ref["mst"]})    # 행정규칙은 ID=행정규칙일련번호
        if ref.get("id"):
            tries.append({"target": target, "LID": ref["id"]})    # LID=행정규칙ID(현행본)
    elif ref.get("mst"):
        tries.append({"target": target, "MST": ref["mst"]})
    for params in tries:
        try:
            r = _law_get_xml(endpoint, params, timeout=timeout)
            if _is_valid_law_xml(r):
                print(f"[law] '{law_name}' ← {endpoint} {params}")
                return r
        except Exception as e:
            print(f"[law] '{law_name}' {params} 실패: {e}")
    return None

# 구조 헤더 태그 (장·절·관·편 - 조문이 아님)
_STRUCT_TAGS = {"장", "절", "관", "편", "장번호", "절번호", "관번호", "편번호",
                "장제목", "절제목", "관제목", "편제목"}
_STRUCT_NO_TAGS  = ("장번호","절번호","관번호","편번호")
_STRUCT_TTL_TAGS = ("장제목","절제목","관제목","편제목")
_STRUCT_KIND_MAP = {"장번호":"장","절번호":"절","관번호":"관","편번호":"편"}

# 조문제목·조번호가 장/절/관/편임을 나타내는 패턴
_STRUCT_TITLE_RE = re.compile(r"^제\s*\d+\s*(?:장|절|관|편)")
_STRUCT_NO_RE    = re.compile(r"(?:장|절|관|편)")


def _is_struct_header(u: ET.Element) -> bool:
    """조문단위가 장/절/관/편 구조 헤더인지 판별"""
    child_tags = {c.tag for c in u}

    # ① 자식에 장/절/관/편 전용 태그가 있으면 확실한 헤더
    if child_tags & _STRUCT_TAGS:
        return True

    # ② 조번호 텍스트 자체가 "제N장/절/관/편" 형태인 경우 (법제처 일부 법령)
    jo_no_txt = (u.findtext("조번호") or u.findtext("조문번호") or "").strip()
    if jo_no_txt and _STRUCT_NO_RE.search(jo_no_txt):
        return True

    # ③ 조문제목이 "제N장/절/관/편" 패턴이면 헤더
    title_txt = (u.findtext("조문제목") or u.findtext("조제목") or "").strip()
    if title_txt and _STRUCT_TITLE_RE.match(title_txt):
        return True

    # ④ 조문내용 텍스트가 "제N장/절/관/편 …" 패턴이면 헤더
    #    예: <조번호>제1조</조번호><조문내용>제1장 총칙</조문내용>
    content_el = u.find("조문내용")
    if content_el is not None:
        content_txt = (content_el.text or "").strip()
        has_hang = bool(u.findall(".//항") or u.findall(".//호"))
        if content_txt and _STRUCT_TITLE_RE.match(content_txt) and not has_hang:
            return True

    # ⑤ 조번호가 전혀 없고 실질 내용(항/조문내용/호)도 없으면 헤더
    has_jo_no = bool(jo_no_txt)
    if not has_jo_no:
        has_content = bool(
            u.findall(".//항") or u.findall(".//조문내용") or u.findall(".//호")
        )
        if not has_content:
            return True

    return False


def _struct_label(u: ET.Element) -> tuple:
    """구조 헤더의 (레이블, 제목) 반환  예: ('제1장', '총칙')"""
    # ① 전용 번호 태그 우선
    no_label = ""
    for tag in _STRUCT_NO_TAGS:
        v = (u.findtext(tag) or "").strip()
        if v:
            kind = _STRUCT_KIND_MAP.get(tag, "")
            no_label = v if re.match(r"^제", v) else f"제{v}{kind}"
            break

    # ② 조번호 텍스트가 장/절 형태인 경우
    if not no_label:
        jo_txt = (u.findtext("조번호") or u.findtext("조문번호") or "").strip()
        if jo_txt and _STRUCT_NO_RE.search(jo_txt):
            no_label = jo_txt

    # ③ 전용 제목 태그
    title = ""
    for tag in _STRUCT_TTL_TAGS:
        v = (u.findtext(tag) or "").strip()
        if v:
            title = v; break

    # ④ 조문제목이 "제N장 XXX" 패턴이면 분리
    if not title:
        ttl_txt = (u.findtext("조문제목") or u.findtext("조제목") or "").strip()
        if ttl_txt:
            # "제2장 발명의 진흥" → no_label="제2장", title="발명의 진흥"
            m = re.match(r"^(제\s*\d+\s*(?:장|절|관|편))\s*(.*)", ttl_txt)
            if m:
                if not no_label:
                    no_label = m.group(1).replace(" ", "")
                title = m.group(2).strip()
            else:
                title = ttl_txt

    # ⑤ 조문내용이 "제N장 XXX" 패턴인 경우 (조번호만 있고 조문내용에 장 정보)
    #    예: 조번호="제1조", 조문내용="제1장 총칙"
    if not title:
        content_el = u.find("조문내용")
        if content_el is not None:
            ct = (content_el.text or "").strip()
            m = re.match(r"^(제\s*\d+\s*(?:장|절|관|편))\s*(.*)", ct)
            if m:
                if not no_label:
                    no_label = m.group(1).replace(" ", "")
                title = m.group(2).strip()

    # ⑥ 여전히 제목 없으면 자식 텍스트 fallback
    if not title:
        for c in u:
            if c.tag not in _NO_TAGS and c.tag not in _STRUCT_TAGS:
                txt = (c.text or "").strip()
                if txt and not _STRUCT_TITLE_RE.match(txt):
                    title = txt; break

    return no_label, title


def _art_label(no_d: str, branch: str, no_raw: str = "") -> str:
    """조문 표시번호: 조문번호 + 가지번호 → '제5조의2'."""
    if no_d:
        return f"제{no_d}조" + (f"의{branch}" if branch else "")
    m = re.match(r"^\s*(제\s*\d+\s*조(?:\s*의\s*\d+)?)", no_raw or "")
    return m.group(1).replace(" ", "") if m else ""


def _clean_article_title(title: str, art_no: str) -> str:
    """조문제목에서 앞의 '제N조(의M)' 중복 접두사 제거
    예: '제1조(목적)' → '(목적)' 또는 '목적'
        '제100조의2 등록 신청' → '등록 신청'
    """
    if not title or not art_no:
        return title
    # "제N조" 또는 "제N조의M" 접두사 제거
    cleaned = re.sub(r"^제\s*\d+\s*조(?:의\d+)?\s*", "", title).strip()
    # 남은 괄호만 있으면 제거: "(목적)" → "목적"
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = cleaned[1:-1].strip()
    return cleaned if cleaned else title


# ── 조문 XML 파싱 ─────────────────────────────────────────────────────────────
def _parse_articles(root: ET.Element):
    all_tags = {el.tag for el in root.iter()}
    law_name = ""
    for tag in ("법령명한글", "법령명_한글", "법령명", "행정규칙명"):
        el = root.find(f".//{tag}")
        if el is not None and el.text and el.text.strip():
            law_name = el.text.strip(); break

    # 법령 공포일자 (기준일)
    law_date = ""
    for tag in ("공포일자", "발령일자", "시행일자"):
        el = root.find(f".//{tag}")
        if el is not None and el.text and el.text.strip():
            law_date = el.text.strip(); break

    def _get_amend_info(node: ET.Element) -> dict:
        """조문단위에서 개정·신설·삭제 정보 추출"""
        info = {}
        # 개정일자 태그들
        for tag in ("개정일자", "신설일자", "제정일자", "amendDate", "revisionDate"):
            el = node.find(tag)
            if el is not None and el.text and el.text.strip():
                info["amended_date"] = el.text.strip()
                break
        # 신설/개정/삭제 구분
        for tag in ("개정구분", "조문구분", "신구구분"):
            el = node.find(tag)
            if el is not None and el.text and el.text.strip():
                info["amend_type"] = el.text.strip()
                break
        # 법령 공포일자와 일치하면 최근 개정으로 마킹
        if law_date and not info.get("amended_date"):
            # 조문 자체에 날짜 없으면 법령 공포일을 기준으로 표시하지 않음
            pass
        return info

    articles = []

    # ── 전략 1: <조문단위> ──
    units = root.findall(".//조문단위")
    if units:
        print(f"[파싱] 전략1 조문단위 {len(units)}개")
        for u in units:
            if _is_struct_header(u):
                no_label, title = _struct_label(u)
                if title or no_label:
                    articles.append({
                        "조문번호": "", "조문제목": title,
                        "조문내용": "", "type": "header",
                        "header_no": no_label,
                    })
                continue

            no_raw = (u.findtext("조번호") or u.findtext("조문번호") or "").strip()
            title  = (u.findtext("조문제목") or u.findtext("조제목") or "").strip()
            branch = (u.findtext("조문가지번호") or "").strip()

            # 조번호에서 첫 번째 숫자만 추출 ("제5조의2" → "5")
            m_no  = re.search(r"\d+", no_raw)
            no_d  = m_no.group() if m_no else ""

            # 조문제목에서 앞의 "제N조" 중복 접두사 제거
            title = _clean_article_title(title, no_d)

            struct  = _render_jo_struct(u)
            content = _struct_to_text(struct).strip()
            amend   = _get_amend_info(u)
            if no_d or title or content:
                art = {"조문번호": no_d, "조문가지번호": branch,
                       "조문표시번호": _art_label(no_d, branch, no_raw),
                       "조문제목": title,
                       "조문내용": content, "조문구조": struct, "type": "article"}
                art.update(amend)
                articles.append(art)
        if articles:
            return law_name, law_date, articles

    # ── 전략 2: <조문> ──
    jos = root.findall(".//조문")
    if jos:
        print(f"[파싱] 전략2 조문 {len(jos)}개")
        for jo in jos:
            no_raw = (jo.findtext("조번호") or jo.findtext("번호") or "").strip()
            title  = (jo.findtext("조문제목") or jo.findtext("제목") or "").strip()
            branch = (jo.findtext("조문가지번호") or "").strip()
            m_no   = re.search(r"\d+", no_raw)
            no_d   = m_no.group() if m_no else ""
            title  = _clean_article_title(title, no_d)
            struct  = _render_jo_struct(jo)
            content = _struct_to_text(struct).strip()
            amend   = _get_amend_info(jo)
            if no_d or title or content:
                art = {"조문번호": no_d, "조문가지번호": branch,
                       "조문표시번호": _art_label(no_d, branch, no_raw),
                       "조문제목": title,
                       "조문내용": content, "조문구조": struct, "type": "article"}
                art.update(amend)
                articles.append(art)
        if articles:
            return law_name, law_date, articles

    # ── 전략 3: <조번호> 포함 부모 탐색 ──
    if "조번호" in all_tags:
        print("[파싱] 전략3 조번호 기반")
        seen = set()
        for parent in root.iter():
            no_el = parent.find("조번호")
            if no_el is None: continue
            no_raw = (no_el.text or "").strip()
            # 장/절/관/편 번호는 건너뜀
            if _STRUCT_NO_RE.search(no_raw): continue
            if no_raw in seen: continue
            seen.add(no_raw)
            title   = (parent.findtext("조문제목") or parent.findtext("제목") or "").strip()
            branch  = (parent.findtext("조문가지번호") or "").strip()
            m_no    = re.search(r"\d+", no_raw)
            no_d    = m_no.group() if m_no else ""
            title   = _clean_article_title(title, no_d)
            struct  = _render_jo_struct(parent)
            content = _struct_to_text(struct).strip()
            amend   = _get_amend_info(parent)
            if no_d or title:
                art = {"조문번호": no_d, "조문가지번호": branch,
                       "조문표시번호": _art_label(no_d, branch, no_raw),
                       "조문제목": title,
                       "조문내용": content, "조문구조": struct, "type": "article"}
                art.update(amend)
                articles.append(art)
        if articles:
            return law_name, law_date, articles

    # ── 전략 4: 행정규칙(lawService.do?target=admrul) — 조마다 <조문내용> 글 덩어리 하나, 번호 태그 없음 ──
    #    "제1장 총 칙" / "제1조(목적) 이 규정은 …\n① …" 처럼 글 첫머리에 번호·제목이 들어 있다
    blocks = [(el.text or "").strip() for el in root.iter("조문내용")]
    blocks = [b for b in blocks if b]
    if blocks:
        print(f"[파싱] 전략4 행정규칙 조문내용 {len(blocks)}개")
        for b in blocks:
            mh = _ADM_HEAD_RE.match(b)
            if mh and "\n" not in b:
                articles.append({"조문번호": "", "조문제목": mh.group(2).strip(), "조문내용": "",
                                 "type": "header", "header_no": re.sub(r"\s+", "", mh.group(1))})
                continue
            ma = _ADM_ART_RE.match(b)
            if not ma:
                continue                        # 조 번호로 시작하지 않는 글(전문·부칙 안내 등)은 조문이 아니다
            no_d, branch = ma.group(1), ma.group(2) or ""
            art = {"조문번호": no_d, "조문가지번호": branch,
                   "조문표시번호": _art_label(no_d, branch),
                   "조문제목": _adm_title(b, ma.end()),
                   "조문내용": b, "type": "article"}
            articles.append(art)
        if any(a["type"] == "article" for a in articles):
            return law_name, law_date, articles
        articles = []

    print(f"[파싱] 실패 — 태그: {sorted(all_tags)[:40]}")
    return law_name, law_date, articles


_ADM_HEAD_RE = re.compile(r"^(제\s*\d+\s*(?:장|절|관|편)(?:\s*의\s*\d+)?)\s*(.{0,200})$")
_ADM_ART_RE = re.compile(r"^제\s*(\d{1,4})\s*조(?:\s*의\s*(\d{1,3}))?\s*")


def _adm_title(b: str, i: int) -> str:
    """조 번호 뒤 괄호 제목 — 괄호가 겹쳐도(“위원회의 구성(등)”) 짝이 맞는 닫는 괄호까지. 같은 줄 120자 안에서만."""
    if i >= len(b) or b[i] != "(":
        return ""
    depth = 0
    for j in range(i, min(len(b), i + 122)):
        c = b[j]
        if c == "\n":
            break
        depth += c == "("
        depth -= c == ")"
        if depth == 0:
            return b[i + 1:j].strip()
    return ""


# ── HTML ──────────────────────────────────────────────────────────────────────


# ── Flask 라우트 ──────────────────────────────────────────────────────────────

@app.route("/")
@app.route("/policy")          # 규정조회 전용 화면(같은 index.html, 화면에서 메뉴만 줄임)
@app.route("/policy/")
@app.route("/agent")           # 내규 에이전트 화면(같은 index.html, 화면이 에이전트 모드로 연다)
@app.route("/agent/")
@app.route("/law")             # 법령 조회 화면
@app.route("/law/")
def index():
    return _org_page("index.html")


_NOT_FOUND_HTML = """<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>페이지를 찾을 수 없습니다 · 내규똑똑</title><style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f5f6f8;color:#1b1f24;font:16px/1.7 -apple-system,"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",sans-serif}
main{padding:24px;max-width:420px;text-align:center;word-break:keep-all}h1{font-size:22px;margin:0 0 8px}p{margin:0 0 20px;color:#535b66}
a{display:inline-block;padding:11px 20px;border-radius:10px;background:#1b1f24;color:#fff;text-decoration:none}
@media(prefers-color-scheme:dark){body{background:#0d0f12;color:#e9ecf0}p{color:#a3abb6}a{background:#e9ecf0;color:#1b1f24}}</style></head>
<body><main><h1>페이지를 찾을 수 없습니다</h1><p>주소를 다시 확인하세요. 기관 화면은 /C0394처럼 기관 번호로 열리며, 첫 화면에서 기관 이름으로 찾을 수 있습니다.</p><a href="/">첫 화면으로</a></main></body></html>"""


def _not_found_page():
    """주소를 잘못 연 사람에게는 안내 화면을, 파일·프로그램 요청에는 짧은 글을 준다."""
    if "text/html" in (request.headers.get("Accept") or "") and "." not in request.path:
        return Response(_NOT_FOUND_HTML, status=404, mimetype="text/html")
    return Response("Not Found", status=404, mimetype="text/plain")


@app.route("/<oid>")           # 기관 주소 — /C0046 처럼 기관 번호로 열면 그 기관 화면(공유한 주소로 바로 연다)
@app.route("/<oid>/")
@app.route("/<oid>/<any(policy, agent, law):view>")
@app.route("/<oid>/<any(policy, agent, law):view>/")
def org_index(oid, view=""):
    if not re.match(r"^[A-Za-z]\d{3,6}$", oid or ""):
        return _not_found_page()
    from flask import g
    g._path_org = oid.upper()
    r = _org_page("index.html")
    if _page_org().get("id") == g._path_org:           # 아는 기관이면 쿠키도 그 기관으로(이후 API 요청이 이 기관으로)
        r.set_cookie(_naegyu_orgs.COOKIE, g._path_org, max_age=31536000, path="/", samesite="Lax")
    return r


def _org_val(v) -> str:
    """화면 틀에 넣는 기관 문구 — HTML 속성·JS 문자열 어디에 들어가도 깨지지 않게 위험 글자를 뺀다."""
    return re.sub(r"[<>\"'`\\]", "", str(v or ""))[:200]


def _page_org() -> dict:
    """화면에 쓸 기관 — 고른 기관(쿠키 ng_org)이 있으면 그 기관(ALIO 이름), 아니면 기관 설정(org_config.json)."""
    oid = _naegyu_orgs.selected()
    bid = _naegyu_orgs.bundled_id()
    if oid and oid != bid:
        info = (_naegyu_orgs._read_json(os.path.join(_naegyu_orgs.org_dir(oid), "list.json")) or {}).get("org") \
            or _naegyu_orgs.find_org(oid) or {}
        nm = (info.get("name") or "").strip()
        if nm:
            return {"id": oid, "name": nm, "short": nm, "brand": nm, "home": "", "secretary_url": "", "law_keywords": [],
                    "mode": "org"}
    if _naegyu_orgs.require_pick():
        return {"id": "", "name": "우리 기관", "short": "우리 기관", "brand": "", "home": "", "secretary_url": "",
                "law_keywords": [], "mode": "pick"}
    return {**ORG, "id": bid, "mode": "bundled"}


@lru_cache(maxsize=2)
def _org_page_template(path: str, revision: tuple) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


@lru_cache(maxsize=4)
def _org_page_render(path: str, revision: tuple, vals: tuple, boot: str):
    html = _org_page_template(path, revision)
    for k, v in vals:
        html = html.replace("{{" + k + "}}", v)
    html = html.replace(" · </title>", "</title>", 1)      # 기관을 고르기 전에는 이름이 비어 가운뎃점만 남는다
    body = html.replace("</head>", boot + "\n</head>", 1).encode("utf-8")
    return body, sha256(body).hexdigest()[:20]


def _reg_upload_off() -> bool:
    """내규 등록(파일 올리기)을 쓰지 않는 화면인가 — 범용 배포와 ALIO 기관을 고른 화면은 공시된 내규를 불러와 쓴다."""
    return bool(_naegyu_orgs.require_pick()) or _page_org()["mode"] == "org"


def _org_page(fname: str):
    """기관 설정으로 렌더한 본문과 ETag를 재사용한다."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), fname)
    base = (os.environ.get("PUBLIC_BASE_URL") or request.host_url or "").rstrip("/")
    org = _page_org()
    slug = re.sub(r"[^a-z0-9]+", "-", org["brand"].lower()).strip("-") or "org"
    vals = {"ORG_NAME": org["name"], "ORG_SHORT": org["short"], "ORG_BRAND": org["brand"],
            "ORG_HOME": org["home"] or base, "BASE_URL": base, "MCP_NAME": f"{slug}-regulations",
            "SECRETARY_URL": org["secretary_url"] or "#"}
    pub = {k: org[k] for k in ("name", "short", "brand", "home", "secretary_url", "law_keywords")}
    pub = {k: ([_org_val(x) for x in v] if isinstance(v, list) else _org_val(v)) for k, v in pub.items()}
    pub.update({"id": _org_val(org.get("id", "")), "mode": org.get("mode", "bundled"),
                "require_pick": bool(_naegyu_orgs.require_pick()), "pc_store": bool(_naegyu_orgs.seal_key()),
                "upload": not _reg_upload_off()})
    boot = "<script>window.__ORG__=" + json.dumps(pub, ensure_ascii=False).replace("</", "<\\/") + ";</script>"
    if not pub["upload"]:
        boot += "<script>document.documentElement.classList.add('no-upload');</script>"   # 내규 등록으로 가는 단추를 모두 숨긴다
    try:
        # 배포 파일은 고정. 로컬에서는 템플릿을 고쳐도 서버 재시작 없이 읽는다.
        if os.environ.get("VERCEL"):
            revision = ()
        else:
            st = os.stat(path)
            revision = (st.st_mtime_ns, st.st_ctime_ns, st.st_size)
        body, etag = _org_page_render(path, revision, tuple((k, _org_val(v)) for k, v in vals.items()), boot)
    except FileNotFoundError:
        return Response(f"<h1>{fname} not found</h1>", status=404)
    if request.if_none_match.contains_weak(etag):
        r = Response(status=304)
    else:
        r = Response(body, mimetype="text/html; charset=utf-8")
    r.set_etag(etag)
    r.headers["Cache-Control"] = "no-cache"
    r.headers["Vary"] = "Cookie"
    return r


def _normalize_admrul(item: dict) -> dict:
    """행정규칙 메타데이터를 법령 메타데이터 형식으로 정규화"""
    out = dict(item)
    # 법령명한글 통일
    if not out.get("법령명한글"):
        out["법령명한글"] = out.get("행정규칙명", "")
    # 법령구분명 통일 (훈령/고시/예규/지침/규정 등)
    if not out.get("법령구분명"):
        out["법령구분명"] = out.get("행정규칙종류명", "행정규칙")
    # 공포일자 통일 (행정규칙은 발령일자)
    if not out.get("공포일자"):
        out["공포일자"] = out.get("발령일자", "")
    # 법령일련번호 통일
    if not out.get("법령일련번호"):
        out["법령일련번호"] = out.get("행정규칙일련번호", "")
    # 법령URL 통일
    if not out.get("법령URL"):
        out["법령URL"] = out.get("행정규칙URL", "")
    # 내부 구분 플래그 (프론트엔드에서 URL 구성 등에 활용)
    out["_doc_type"] = "admrul"
    return out


@app.route("/api/search")
def search_laws():
    query   = request.args.get("query", "").strip()
    display = request.args.get("display", "20")
    if not query:
        return jsonify({"error": "검색어를 입력하세요"}), 400
    if len(query) < 2:
        return jsonify({"error": "검색어는 2자 이상 입력하세요"}), 400
    try:
        def _do_law():
            d = _law_get_json({"target": "law", "query": query, "display": display})
            err = d.get("LawSearch", {}).get("message", "")
            items = d.get("LawSearch", {}).get("law", []) or []
            if isinstance(items, dict): items = [items]
            return items, err

        def _do_admrul():
            try:
                d = _law_get_json({"target": "admrul", "query": query, "display": "10"},
                                  timeout=(5, 10))
                ls = d.get("AdmRulSearch") or d.get("LawSearch") or {}      # 행정규칙은 루트가 AdmRulSearch
                items = ls.get("admrul") or ls.get("law") or []
                if isinstance(items, dict): items = [items]
                return [_normalize_admrul(i) for i in items]
            except Exception as e:
                print(f"[search] admrul 오류: {e}")
                return []

        with _cf.ThreadPoolExecutor(max_workers=2) as ex:
            f_law    = ex.submit(_do_law)
            f_admrul = ex.submit(_do_admrul)
            laws, err = f_law.result()
            admrul_items = f_admrul.result()

        if err:
            return jsonify({"error": f"법제처 오류: {err}"}), 502

        # 중복 없이 행정규칙 병합 (법령 우선)
        law_names = {l.get("법령명한글", "") for l in laws}
        for item in admrul_items:
            nm = item.get("법령명한글", "")
            if nm and nm not in law_names:
                laws.append(item)
                law_names.add(nm)

        if laws:
            print(f"[search] {log_safe(query)} law={len(laws)-len(admrul_items)} "
                  f"admrul={len(admrul_items)} 총={len(laws)}")
        return jsonify({"success": True, "count": len(laws), "laws": laws})
    except Exception as e:
        _log_exc()
        return jsonify({"error": _safe_err(e)}), _err_status(e)

_VALID_CACHE: dict = {}                      # 법령명 → (확인 시각, 결과) — 12시간 유지
_VALID_TTL = 12 * 3600


def _law_name_valid(q: str):
    """법령 검색 결과가 있는지. 조회 실패는 None(캐시하지 않음)."""
    hit = _VALID_CACHE.get(q)
    if hit and time.time() - hit[0] < _VALID_TTL:
        return hit[1]
    try:
        data = _law_get_json({"target": "law", "query": q, "display": "1"})
    except Exception:
        return None
    if not isinstance(data, dict) or "LawSearch" not in data:   # 정상 응답이 아니면 '확인 실패'(캐시 안 함)
        return None
    ok = bool((data.get("LawSearch") or {}).get("law"))
    if len(_VALID_CACHE) > 500:
        _VALID_CACHE.clear()
    _VALID_CACHE[q] = (time.time(), ok)
    return ok


@app.route("/api/validate")
def validate_keyword():
    """키워드가 실제 검색 결과를 가지는지 확인.

    ?q=법령명 → {"valid": bool}
    ?qs=법령명1|법령명2|… (최대 40개) → {"valid": [...], "failed": [...]} — 화면의 '자주 찾는 법령'을
    한 번의 요청으로 확인한다(예전에는 법령마다 요청해 첫 화면의 다른 요청이 밀렸다).
    """
    qs = request.args.get("qs", "")
    if qs:
        names = list(dict.fromkeys(x.strip() for x in qs.split("|") if x.strip()))[:40]
        res = {}
        with _pool(4) as ex:
            futs = {ex.submit(_law_name_valid, n): n for n in names}
            try:
                for f in _cf.as_completed(futs, timeout=20):
                    res[futs[f]] = f.result()
            except _cf.TimeoutError:
                pass
        return jsonify({"valid": [n for n in names if res.get(n)],
                        "failed": [n for n in names if res.get(n) is None]})
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify({"valid": False})
    return jsonify({"valid": bool(_law_name_valid(q))})


# ── 법령 조문 인메모리 캐시 (TTL 30분) ──────────────────────────────────────
class _LruDict(OrderedDict):
    """개수 상한이 있는 캐시(가장 오래 안 쓴 항목부터 버림) — 오래 떠 있는 서버의 메모리 증가 방지."""

    def __init__(self, maxsize: int):
        super().__init__()
        self._max = maxsize
        self._lock = threading.Lock()

    def get(self, key, default=None):
        with self._lock:
            if key not in self:
                return default
            self.move_to_end(key)
            return super().__getitem__(key)

    def __setitem__(self, key, value):
        with self._lock:
            super().__setitem__(key, value)
            self.move_to_end(key)
            while len(self) > self._max:
                self.popitem(last=False)


_LAW_ARTICLE_CACHE = _LruDict(300)   # law_name → {"lname": str, "articles": list, "ts": float}
_LOOKUP_CACHE = _LruDict(1000)       # "target:법령명" → (시각, _lookup_law 결과)

_CACHE_LOCK = threading.Lock()
_CACHE_TTL  = 1800              # 30분

def _cache_get(law_name: str):
    with _CACHE_LOCK:
        entry = _LAW_ARTICLE_CACHE.get(law_name)
        if entry and time.time() - entry["ts"] < _CACHE_TTL:
            return entry["lname"], entry["articles"]
    return None, None

def _cache_set(law_name: str, lname: str, articles: list):
    with _CACHE_LOCK:
        _LAW_ARTICLE_CACHE[law_name] = {"lname": lname, "articles": articles, "ts": time.time()}


def _law_article_unavailable(name: str, doc_type: str) -> bool:
    if _cache_get(f"{doc_type}:{name}")[1] is not None:
        return False
    hit = _LOOKUP_CACHE.get(f"{doc_type}:{_norm_key(name)}")
    return not (hit and hit[1].get("not_found") and time.time() - hit[0] < _LOOKUP_MISS_TTL)


# 농업·지식재산 분야 핵심 법령 (조문 검색 대상)
CANDIDATE_LAWS = [
    "특허법", "실용신안법", "디자인보호법", "상표법", "발명진흥법",
    "농촌진흥법", "종자산업법", "농약관리법", "비료관리법", "농지법",
    "식물신품종 보호법", "농업기술실용화 촉진법",
    "기술의 이전 및 사업화 촉진에 관한 법률",
    "부정경쟁방지 및 영업비밀보호에 관한 법률",
    "저작권법", "반도체집적회로의 배치설계에 관한 법률",
    "축산법", "식품안전기본법", "농어업재해보험법",
    "농수산물 유통 및 가격안정에 관한 법률",
]

# 항상 탐색할 핵심 행정규칙(운영규정·훈령·예규) 목록
# ※ 법령명 검색(Stage 1)에 걸리지 않는 운영규정도 내용 탐색 가능하도록 고정 포함
CANDIDATE_ADMRUL = [
    # 농촌진흥청 직무발명·기술이전 관련 훈령
    "농촌진흥청 직무발명의 관리에 관한 규정",
    "농촌진흥청 연구개발사업 운영규정",
    "농촌진흥청 연구성과 기술이전 및 사업화에 관한 규정",
    # 국가연구개발 지식재산 관련
    "국가연구개발사업의 관리 등에 관한 규정",
    # 발명진흥·기술이전 관련
    "공공연구기관 기술이전·사업화 촉진 운영규정",
    "직무발명 보상에 관한 규정",
]

# 키워드로 해당 법령 전체 조문을 불러와 매칭 조문 반환하는 공통 헬퍼
def _law_name_rel(name: str, query: str) -> int:
    """법령명과 질의어의 관계: 0=동일(본법), 1=같은 계열(시행령/규칙 등), 2=부분포함, 3=무관."""
    n = _law_key(name)
    q = _law_key(query)
    if not n or not q:
        return 3
    if n == q:
        return 0
    if n.startswith(q):
        return 1
    if q in n:
        return 2
    return 3


_INFLIGHT: dict = {}                 # "doc_type:법령명" → threading.Event (같은 법령을 동시에 두 번 받지 않게)
_INFLIGHT_LOCK = threading.Lock()


def _law_articles_cached(law_name: str, doc_type: str = "law", info: dict = None):
    """법령 조문 목록(캐시). 실패 시 (None, None).
    같은 법령을 여러 스레드가 동시에 찾으면 한 스레드만 법제처에서 받고 나머지는 그 결과를 기다린다."""
    cache_key = f"{doc_type}:{law_name}"
    lname, articles = _cache_get(cache_key)
    if articles is not None:
        return lname or law_name, articles
    with _INFLIGHT_LOCK:
        ev = _INFLIGHT.get(cache_key)
        mine = ev is None
        if mine:
            ev = _INFLIGHT[cache_key] = threading.Event()
    if not mine:
        ev.wait(timeout=30)
        lname, articles = _cache_get(cache_key)
        if articles is not None:
            return lname or law_name, articles
        return None, None
    try:
        return _law_articles_load(law_name, doc_type, info, cache_key)
    finally:
        with _INFLIGHT_LOCK:
            _INFLIGHT.pop(cache_key, None)
        ev.set()


# 후보 법령 조문 미리 받기(warm)는 요청마다 스레드 풀을 새로 만들지 않고 모듈에 하나 둔 풀에 맡긴다.
# 같은 법령이 이미 대기·진행 중이면 다시 넣지 않는다(동시 검색이 몰려도 법령당 한 번).
_WARM_POOL = _cf.ThreadPoolExecutor(max_workers=12, thread_name_prefix="law-warm")
_WARM_PENDING: set = set()
_WARM_LOCK = threading.Lock()


def _warm_law_articles(law_name: str, doc_type: str = "law") -> None:
    key = f"{doc_type}:{law_name}"
    if _cache_get(key)[1] is not None:
        return
    with _WARM_LOCK:
        if key in _WARM_PENDING:
            return
        _WARM_PENDING.add(key)

    def _run():
        try:
            _law_articles_cached(law_name, doc_type)
        except Exception as e:
            print(f"[warm] {law_name} 오류: {e}")
        finally:
            with _WARM_LOCK:
                _WARM_PENDING.discard(key)
    try:
        _WARM_POOL.submit(_run)
    except RuntimeError:                       # 인터프리터 종료 중
        with _WARM_LOCK:
            _WARM_PENDING.discard(key)


def _law_articles_load(law_name: str, doc_type: str, info: dict, cache_key: str):
    lname, articles = None, None
    if articles is None:
        root = _fetch_law_root(law_name, doc_type, timeout=(5, 18), info=info)
        if root is None:
            return None, None
        lname, _, articles = _parse_articles(root)
        _cache_set(cache_key, lname or law_name, articles)
    return lname or law_name, articles


def _fetch_matching_articles(law_name: str, kw: str, doc_type: str = "law", always: bool = False,
                             info: dict = None):
    lname, articles = _law_articles_cached(law_name, doc_type, info=info)
    if articles is None:
        return None
    kwL = kw.lower()
    matched = [a for a in articles
               if a.get("type") == "article" and
               kwL in " ".join([a.get("조문내용",""), a.get("조문제목","")]).lower()]
    # 여러 단어 검색어("농지 전용 허가"): 붙여 쓴 그대로 없으면 모든 단어를 포함한 조문
    toks = [t for t in kwL.split() if t]
    if not matched and len(toks) > 1:
        matched = [a for a in articles
                   if a.get("type") == "article" and
                   all(t in " ".join([a.get("조문내용",""), a.get("조문제목","")]).lower() for t in toks)]
        if matched:
            def _rel_t(a):
                title = (a.get("조문제목","") or "").lower()
                content = (a.get("조문내용","") or "").lower()
                return sum((500 if t in title else 0) + content.count(t) for t in toks)
            matched.sort(key=lambda a: -_rel_t(a))
            return {"law_name": lname, "keyword": kw, "articles": matched, "token_match": True}
    if matched:
        # 관련도 정렬: 제목 매칭 최우선 → 본문 내 키워드 빈도 → 조문번호
        def _rel(a):
            title = (a.get("조문제목","") or "").lower()
            content = (a.get("조문내용","") or "").lower()
            s = 0
            if kwL in title: s += 1000
            s += content.count(kwL) * 3
            return s
        matched.sort(key=lambda a: (-_rel(a),
                                    int(re.search(r"\d+", a.get("조문번호","") or "0").group()
                                        if re.search(r"\d+", a.get("조문번호","") or "0") else 0)))
        return {"law_name": lname or law_name, "keyword": kw, "articles": matched}
    if always:
        # 법령명이 질의어와 일치하는 경우, 본문에 자기 이름이 없어 매칭이 0이어도
        # 결과에서 빠지지 않도록 앞부분 조문을 제공한다(본법 누락 방지).
        head = [a for a in articles if a.get("type") == "article"][:15]
        if head:
            return {"law_name": lname or law_name, "keyword": kw,
                    "articles": head, "name_only": True}
    return None


# ── 조문 검색: "농지법 제8조", "농지법 8조의2", "농지법 제8조, 제34조", "농지법 전용허가" ──
_LAWISH_RE = re.compile(r"(법|법률|령|규칙|규정|지침|기준|고시|훈령|예규|세칙)$")
# 조문 토큰 사이 구분자를 '필수'로 둔 형태 — 예전 (토큰[구분자]*)+ 는 중첩 수량자라
# "법 1조 1조 … x" 같은 짧은 입력에도 지수 시간 백트래킹(ReDoS)이 났다.
# 빈칸은 '제'·숫자·'조' 같은 정해진 글자 '앞'에서만 받는다(토큰은 빈칸으로 시작하지 않고, 법령명은 빈칸으로 끝나지 않음).
# 예전 형태는 법령명 끝·사이 \s*·토큰 첫 \s* 가 같은 빈칸을 서로 나눠 가질 수 있어
# '법'+빈칸 1500개+'1조x' 에 3제곱 시간(약 16초) 되돌아가기가 났다.
_ART_TOK = r"(?:제\s*)?\d+\s*조(?:\s*의\s*\d+)?(?:\s*(?:제\s*)?\d+\s*항)?"
_ART_REF_RE = re.compile(r"^(?P<law>.*?\S)\s*(?P<arts>" + _ART_TOK + r"(?:[\s,·및와과]+" + _ART_TOK + r")*)[\s,·]*$")
_LAW_QUERY_MAX = 300                               # 법령 조문 검색어 길이 상한(내규 검색 _INT_QUERY_MAX 와 같음)
_ART_ONE_RE = re.compile(r"제?\s*(\d+)\s*조(?:\s*의\s*(\d+))?(?:\s*제?\s*(\d+)\s*항)?")


def _resolve_law_exact(text: str):
    """정확히 같은 이름의 국가법령(→행정규칙) 찾기. (name, doc_type, info) 또는 None."""
    t = (text or "").strip()
    if len(re.sub(r"\s+", "", t)) < 2:
        return None
    info = _lookup_law(t, "law")
    if info.get("rank") == 0 and info.get("mst"):
        return info.get("name") or t, "law", info
    adm = _lookup_law(t, "admrul")
    if adm.get("rank") == 0 and adm.get("mst"):
        return adm.get("name") or t, "admrul", adm
    return None


def _law_entry(name: str, doc_type: str, info: dict, arts: list, total: int = None):
    return {
        "법령명한글": name,
        "법령구분명": (info or {}).get("type") or ("행정규칙" if doc_type == "admrul" else "법률"),
        "소관부처명": (info or {}).get("org", ""),
        "공포일자": (info or {}).get("anc", ""),
        "법령일련번호": (info or {}).get("mst", ""),
        "matched_count": total if total is not None else len(arts),
        "matched_articles": arts,
    }


def _art_brief(a: dict, full: bool = False) -> dict:
    c = a.get("조문내용", "") or ""
    out = {"조문번호": a.get("조문번호", ""), "조문가지번호": a.get("조문가지번호", ""),
           "조문표시번호": a.get("조문표시번호", ""),
           "조문제목": a.get("조문제목", ""),
           "조문내용": c if full else (c[:600] + ("…" if len(c) > 600 else ""))}
    if full and a.get("조문구조"):
        out["조문구조"] = a.get("조문구조")
    return out


def _search_article_ref(query: str):
    """'법령명 제N조[의M][제K항][, 제N조…]' → 해당 조문 바로 반환. 해당 없으면 None."""
    m = _ART_REF_RE.match(query.strip())
    if not m:
        return None
    law_txt = m.group("law").strip()
    if not _LAWISH_RE.search(law_txt):
        return None
    hit = _resolve_law_exact(law_txt)
    if not hit:
        return None
    name, doc_type, info = hit
    lname, arts = _law_articles_cached(name, doc_type, info=info)
    if arts is None:
        return None
    wants = [(n, b or "", h or "") for n, b, h in _ART_ONE_RE.findall(m.group("arts"))]
    picked, missing = [], []
    for no, br, hang in wants:
        found = [a for a in arts if a.get("type") == "article" and str(a.get("조문번호", "")) == no
                 and (str(a.get("조문가지번호") or "").strip() in ("", "0") if not br
                      else str(a.get("조문가지번호") or "").strip() == br)]
        if found:
            for a in found[:1]:
                b = _art_brief(a, full=True)
                if hang:
                    b["_hang"] = hang
                picked.append(b)
        else:
            missing.append(f"제{no}조" + (f"의{br}" if br else ""))
    label = ", ".join(f"제{n}조" + (f"의{b}" if b else "") + (f"제{h}항" if h else "") for n, b, h in wants)
    return {
        "success": True, "mode": "article_ref",
        "article_ref": {"law": lname, "doc_type": doc_type, "label": label, "missing": missing},
        "count": 1 if picked else 0,
        "laws": [_law_entry(lname, doc_type, info, picked)] if picked else [],
        "truncated": False,
    }


def _search_law_name(query: str):
    """검색어 전체가 법령·행정규칙 이름과 정확히 같으면 그 법령을 바로 돌려준다.

    '지식재산성과 관리 및 사용에 관한 업무처리 규정'처럼 긴 이름은 단어가 많아
    문장 검색으로 오인되고, 조문 본문에는 자기 이름이 없어 결과가 0건이 되던 문제를 막는다.
    """
    q = (query or "").strip()
    if not _LAWISH_RE.search(q):
        return None
    # 짧은 이름('농지법')은 지금처럼 관련 조문 검색을 하고, 문장으로 오인되던 긴 이름만 여기서 처리
    if not (_is_sentence_query(q) or len(re.sub(r"\s+", "", q)) >= 12):
        return None
    hit = _resolve_law_exact(q)
    if not hit:
        return None
    name, doc_type, info = hit
    arts = []
    try:
        _, articles = _law_articles_cached(name, doc_type, info=info)
        arts = [_art_brief(a) for a in (articles or []) if a.get("type") == "article"][:3]
    except Exception as e:
        print(f"[law-name] 조문 미리보기 실패: {_redact(str(e))}")
    return {"success": True, "mode": "law_name", "count": 1,
            "laws": [_law_entry(name, doc_type, info, arts, total=len(arts))],
            "law_name": {"name": name, "doc_type": doc_type}}


# 이름이 바뀌었거나 조금 다르게 적힌 법령·행정규칙 — 이름이 비슷한 것을 찾는다
_NAME_SIMILAR_MIN = 0.7            # 두 글자 조각(bigram) 겹침 비율 하한
_NAME_SIMILAR_MAX = 5
_NAME_GENERIC = {"관한", "대한", "따른", "위한", "관리", "처분", "보상", "업무", "운영", "처리", "규정", "규칙", "지침", "기준",
                 "고시", "훈령", "예규", "세칙", "요령", "운영요령", "운영규정", "법률", "시행령", "시행규칙", "사업", "지원"}


def _name_similarity(a: str, b: str) -> float:
    """이름 두 개가 얼마나 같은지(0~1) — 두 글자 조각의 Dice 계수."""
    x, y = ({k[i:i + 2] for i in range(len(k) - 1)} for k in (_law_key(a), _law_key(b)))
    return 2 * len(x & y) / (len(x) + len(y)) if x and y else 0.0


def _search_law_similar(query: str):
    """법령·행정규칙 이름처럼 보이는데 같은 이름이 없으면 비슷한 이름을 찾는다. 해당 없으면 None.

    이름이 개정된 행정규칙(「공무원 직무발명의 …」 → 「국가공무원 등 직무발명의 …」)을 옛 이름으로 찾으면
    문장 검색으로 넘어가, 이름을 인용만 한 다른 법령의 조문이 결과로 나오던 문제를 막는다.
    조회가 실패해 확정할 수 없으면 {"laws": [], "degraded": True} 를 돌려준다."""
    q = (query or "").strip()
    if not _LAWISH_RE.search(q) or not (_is_sentence_query(q) or len(_law_key(q)) >= 12):
        return None
    # 이름의 특징이 되는 낱말(긴 것부터 둘) — 법제처 이름 검색은 검색어가 이름에 들어 있어야 찾는다
    words = [w for w in dict.fromkeys(_sent_tokens(q)) if len(w) >= 3 and w not in _NAME_GENERIC]
    words = sorted(words, key=len, reverse=True)[:2]
    if not words:
        return None

    def _find(job):
        target, word = job
        try:
            root = _law_get_xml("lawSearch.do", {"target": target, "query": word, "display": "100"}, timeout=(4, 10))
        except Exception as e:
            print(f"[law-similar] {target} 조회 실패({log_safe(word)}): {_safe_err(e)}")
            return [], True
        out = []
        for it in root.iter():
            if it is root or not _mst_of(it):
                continue
            nm = next((v for v in ((it.findtext(t) or "").strip() for t in _NAME_TAGS) if v), "")
            sim = _name_similarity(q, nm)
            if sim >= _NAME_SIMILAR_MIN:
                out.append((sim, nm, target))
        return out, False

    best, failed = {}, False
    jobs = [(t, w) for t in ("admrul", "law") for w in words]
    with _cf.ThreadPoolExecutor(max_workers=4) as ex:
        for rows, err in ex.map(_find, jobs):
            failed = failed or err
            for sim, nm, target in rows:
                k = (target, _law_key(nm))
                if k not in best or best[k][0] < sim:
                    best[k] = (sim, nm, target)
    picked = sorted(best.values(), key=lambda x: (-x[0], len(x[1])))[:_NAME_SIMILAR_MAX]

    def _entry(row):
        _, nm, target = row
        info = _lookup_law(nm, target)                 # 현행본 고르기는 이름 조회와 같은 규칙으로
        if info.get("rank") != 0 or not info.get("mst"):
            return None
        arts = []
        try:
            _, articles = _law_articles_cached(info["name"], target, info=info)
            arts = [_art_brief(a) for a in (articles or []) if a.get("type") == "article"][:3]
        except Exception as e:
            print(f"[law-similar] 조문 미리보기 실패: {_redact(str(e))}")
        return {**_law_entry(info["name"], target, info, arts), "_doc_type": target}

    laws = []
    if picked:
        with _cf.ThreadPoolExecutor(max_workers=_NAME_SIMILAR_MAX) as ex:
            for e in ex.map(_entry, picked):
                if e:
                    laws.append(e)
                else:
                    failed = True
    if not laws and not failed:
        return None
    return {"success": True, "mode": "law_similar", "count": len(laws), "laws": laws, "degraded": failed}


_SCOPED_MAX_TOKS = 8
_SCOPED_MAX_TRIES = 4


def _search_law_scoped(query: str):
    """'법령명 키워드' → 그 법령(+시행령·시행규칙) 안에서만 키워드 조문 검색. 해당 없으면 None."""
    toks = query.split()
    if len(toks) < 2:
        return None
    # 법령명 후보는 앞 낱말 _SCOPED_MAX_TOKS 개까지, 조회는 _SCOPED_MAX_TRIES 번까지 — '가법 가법 … 키워드'처럼
    # 낱말이 수백 개인 검색어가 낱말마다 법령·행정규칙 조회(수백 번)를 부르지 않게
    tries = 0
    for cut in range(min(len(toks) - 1, _SCOPED_MAX_TOKS), 0, -1):
        law_txt = " ".join(toks[:cut])
        kw = " ".join(toks[cut:]).strip()
        if not kw or not _LAWISH_RE.search(law_txt):
            continue
        if tries >= _SCOPED_MAX_TRIES:
            break
        tries += 1
        hit = _resolve_law_exact(law_txt)
        if not hit:
            continue
        name, doc_type, info = hit
        targets = [(name, doc_type, info)]
        if doc_type == "law" and not re.search(r"(시행령|시행규칙)$", name):
            for suf in (" 시행령", " 시행규칙"):
                sub = _lookup_law(name + suf, "law")
                if sub.get("rank") == 0 and sub.get("mst"):
                    targets.append((sub.get("name") or name + suf, "law", sub))
        laws = []
        truncated = False
        failed = 0
        with _pool(3) as ex:
            futs = {ex.submit(_fetch_matching_articles, n, kw, dt, False, inf): (n, dt, inf)
                    for n, dt, inf in targets}
            try:
                for f in _cf.as_completed(futs, timeout=25):
                    n, dt, inf = futs[f]
                    try:
                        res = f.result()
                    except Exception:
                        failed += 1
                        continue
                    if res:
                        laws.append(_law_entry(res["law_name"], dt, inf,
                                               [_art_brief(a) for a in res["articles"][:15]],
                                               total=len(res["articles"])))
                    elif _law_article_unavailable(n, dt):
                        failed += 1
            except _cf.TimeoutError:
                truncated = True
        order = {n: i for i, (n, _, _) in enumerate(targets)}
        laws.sort(key=lambda x: order.get(x["법령명한글"], 9))
        return {"success": True, "mode": "law_scoped",
                "scoped": {"law": name, "keyword": kw, "family": [t[0] for t in targets]},
                "count": len(laws), "laws": laws, "truncated": truncated, "degraded": bool(failed or truncated)}
    return None


# ── 문장으로 법령 찾기: 조문 문장을 붙여 넣으면 그 문장이 들어 있는 법령·조문 ──
_SENT_STRIP_RE = re.compile(r"[\s\u00a0\u3000·ㆍ‧∙・,.\(\)（）「」『』《》〈〉<>\[\]{}\"'“”‘’\-–—:;!?~ㆍ①-⑳]")
_JOSA_RE = re.compile(r"(으로써|으로서|에게서|에서는|으로는|에서|에게|으로|부터|까지|하고|이나|이며|이고|라도|은|는|이|가|을|를|에|의|와|과|도|로|만)$")


def _norm_sent(t: str) -> str:
    return _SENT_STRIP_RE.sub("", t or "").lower()


def _sent_tokens(q: str) -> list:
    """비교용 어간 토큰: 2자 이상 단어에서 끝 조사 제거."""
    out = []
    for w in re.findall(r"[가-힣A-Za-z0-9]+", q or ""):
        w2 = _JOSA_RE.sub("", w) if len(w) > 2 else w
        if len(w2) >= 2:
            out.append(w2.lower())
    return out


def _is_sentence_query(q: str) -> bool:
    if _ART_REF_RE.match(q.strip()):
        return False
    return len(_norm_sent(q)) >= 14 and len(q.split()) >= 3


def _sent_score(nq: str, toks: list, a: dict):
    text = _norm_sent((a.get("조문제목", "") or "") + (a.get("조문내용", "") or ""))
    if not text:
        return 0.0
    if nq in text:
        return 1.0
    if not toks:
        return 0.0
    hit = sum(1 for t in toks if t in text)
    return hit / len(toks)


def _search_by_sentence(query: str):
    """문장 → 그 문장을 담은 법령·조문. 법제처 본문검색(search=2)으로 후보를 넓힌 뒤 조문 단위로 대조."""
    nq = _norm_sent(query)
    toks = _sent_tokens(query)
    names = []
    discovery_failed = False

    def _body_search(q):
        nonlocal discovery_failed
        try:
            root = _law_get_xml("lawSearch.do", {"target": "law", "query": q, "search": "2",
                                                 "display": "20"}, timeout=(4, 10))
            for it in [el for el in root if _mst_of(el)]:
                for tag in _NAME_TAGS:
                    nm = (it.findtext(tag) or "").strip()
                    if nm:
                        names.append(nm)
                        break
        except Exception as e:
            discovery_failed = True
            print(f"[sentence] 본문검색 오류({log_safe(q)}): {e}")

    _body_search(query[:120])
    if not names and toks:                          # 문장 그대로 없으면 핵심 단어로 다시
        _body_search(" ".join(sorted(set(toks), key=len, reverse=True)[:3]))
    seen, targets = set(), []
    for nm in names + list(CANDIDATE_LAWS):
        k = _norm_key(nm)
        if k and k not in seen:
            seen.add(k)
            targets.append(nm)
    targets = targets[:30]

    def _scan(nm):
        lname, arts = _law_articles_cached(nm, "law")
        if arts is None:
            return None, _law_article_unavailable(nm, "law")
        if not arts:
            return None, False
        scored = []
        for a in arts:
            if a.get("type") != "article":
                continue
            sc = _sent_score(nq, toks, a)
            if sc >= 0.75:
                scored.append((sc, a))
        if not scored:
            return None, False
        scored.sort(key=lambda x: -x[0])
        return (lname, scored), False

    found = []
    failed = discovery_failed
    truncated = False
    try:
        with _pool(12) as ex:
            futs = [ex.submit(_scan, n) for n in targets]
            for f in _cf.as_completed(futs, timeout=25):
                try:
                    r, unavailable = f.result()
                    failed = failed or unavailable
                except Exception:
                    failed = True
                    continue
                if r:
                    found.append(r)
    except _cf.TimeoutError:
        truncated = True
        print("[sentence] 시간 초과 — 일부 법령만 대조")
    laws = []
    for lname, scored in found:
        arts = []
        for sc, a in scored[:5]:
            b = _art_brief(a)
            b["_match"] = "exact" if sc >= 1.0 else f"{int(round(sc * 100))}%"
            arts.append(b)
        e = _law_entry(lname, "law", _lookup_law(lname, "law"), arts, total=len(scored))
        e["_best"] = scored[0][0]
        laws.append(e)
    laws.sort(key=lambda x: (-x["_best"], len(x["법령명한글"])))
    for e in laws:
        e.pop("_best", None)
    return {"success": True, "mode": "sentence", "count": len(laws), "laws": laws[:10],
            "sentence": {"exact": any(a.get("_match") == "exact" for e in laws for a in e["matched_articles"]),
                         "scanned": len(targets)},
            "truncated": truncated, "degraded": failed or truncated}


@app.route("/api/search/article")
def search_by_article_keyword():
    """
    조문 내용 키워드 검색.
    법제처 API는 조문 내용 검색을 직접 지원하지 않으므로,
    핵심 법령 목록에서 조문을 불러와 서버 측 필터링한다.
    """
    if _fanout_limited():
        return _too_many()
    # 공백은 하나로, 길이는 _LAW_QUERY_MAX 까지(빈칸 수천 개짜리 검색어가 정규식·토큰 조회를 부풀리지 않게)
    query = re.sub(r"\s+", " ", request.args.get("query", "")).strip()[:_LAW_QUERY_MAX].strip()
    if not query:
        return jsonify({"error": "검색어를 입력하세요"}), 400
    if len(query) < 2:
        return jsonify({"error": "검색어는 2자 이상 입력하세요"}), 400

    # ── Stage 0: 조문 검색 — 특정 조문 지정 / 특정 법령 안 키워드 ───────────────
    stage0_incomplete = False
    try:
        ref = _search_article_ref(query)
        if ref is not None:
            return jsonify(ref)
        named = _search_law_name(query)          # 이름 전체가 법령·행정규칙명과 같으면 그 법령
        if named is not None:
            return jsonify(named)
        scoped = _search_law_scoped(query)
        if scoped is not None:
            if scoped.get("laws"):
                return jsonify(scoped)
            stage0_incomplete = bool(scoped.get("degraded") or scoped.get("truncated"))
        similar = _search_law_similar(query)     # 이름이 바뀌었거나 조금 다른 법령·행정규칙
        if similar is not None:
            if similar.get("laws"):
                return jsonify(similar)
            stage0_incomplete = True
        if _is_sentence_query(query):
            # 옛 클라이언트의 scope=priority 는 호환용으로 유지한다.
            if (request.args.get("scope") or "").strip() == "priority":
                return jsonify({"success": True, "mode": "sentence", "count": 0, "laws": [], "pending": True})
            sent = _search_by_sentence(query)
            if stage0_incomplete:
                sent["degraded"] = True
            if sent.get("laws"):
                return jsonify(sent)
            stage0_incomplete = stage0_incomplete or bool(sent.get("degraded") or sent.get("truncated"))
    except Exception as e:
        stage0_incomplete = True
        print(f"[article-search] Stage0 오류: {_safe_err(e)}")

    # ── Stage 1: law + admrul 병렬 검색 ────────────────────────────────────────
    # law_name → {"meta": dict, "doc_type": "law"|"admrul"}
    stage1_meta: dict = {}

    def _discover(target, q):
        try:
            d = _law_get_json({"target": target, "query": q, "display": "10"}, timeout=(5, 10))
            ls = d.get("AdmRulSearch") if target == "admrul" and isinstance(d.get("AdmRulSearch"), dict) else d["LawSearch"]   # 행정규칙은 루트가 AdmRulSearch
            items = (ls.get("admrul") or ls.get("law")) if target == "admrul" else ls.get("law")
            items = [items] if isinstance(items, dict) else (items or [])
            if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
                raise ValueError("invalid law search payload")
            return items, 0
        except Exception as e:
            print(f"[article-search] Stage1({target} q={log_safe(q)}) 오류: {_safe_err(e)}")
            return [], 1

    def _stage1_law():
        items, failures = _discover("law", query)
        return ([{"meta": l, "doc_type": "law", "name": (l.get("법령명한글") or "").strip()}
                 for l in items], failures)

    def _stage1_admrul_multi():
        results, seen, failures = [], set(), 0
        # 같은 토큰을 반복 입력해도 후보 조회는 한 번씩만.
        queries = list(dict.fromkeys([query, *re.findall(r"[가-힣]{2,}", query)]))[:4]
        with _cf.ThreadPoolExecutor(max_workers=4) as ex:
            for items, errors in ex.map(lambda q: _discover("admrul", q), queries):
                failures += errors
                for l in items:
                    nm = (l.get("행정규칙명") or l.get("법령명한글") or "").strip()
                    if nm and nm not in seen:
                        seen.add(nm)
                        results.append({"meta": l, "doc_type": "admrul", "name": nm})
        return results, failures

    # 후보 법령(고정 목록) 조문은 Stage1 결과와 상관없이 필요하므로 지금 받기 시작한다(캐시에 있으면 즉시 끝남)
    _scope0 = (request.args.get("scope") or "").strip()
    _warm_names = [(n, "law") for n in CANDIDATE_LAWS] + [(n, "admrul") for n in CANDIDATE_ADMRUL]
    if _scope0 == "priority":
        _warm_names = [x for x in _warm_names if _law_name_rel(x[0], query) <= 2][:8]
    for _n, _t in _warm_names:
        _warm_law_articles(_n, _t)

    with _cf.ThreadPoolExecutor(max_workers=2) as _ex:
        _f_law    = _ex.submit(_stage1_law)
        _f_admrul = _ex.submit(_stage1_admrul_multi)
        found_laws, law_errors = _f_law.result()
        found_rules, rule_errors = _f_admrul.result()
        source_failures = law_errors + rule_errors
        for entry in found_laws:
            if entry["name"]:
                stage1_meta[entry["name"]] = entry
        for entry in found_rules:
            if entry["name"] and entry["name"] not in stage1_meta:
                stage1_meta[entry["name"]] = entry
    print(f"[article-search] Stage1 law={sum(1 for v in stage1_meta.values() if v['doc_type']=='law')} "
          f"admrul={sum(1 for v in stage1_meta.values() if v['doc_type']=='admrul')}")

    # CANDIDATE_LAWS + CANDIDATE_ADMRUL 전체 항상 탐색 + Stage 1 추가 발견 법령/행정규칙
    _known = set(CANDIDATE_LAWS) | set(CANDIDATE_ADMRUL)
    extra_laws = [l for l in stage1_meta if l not in _known]
    # CANDIDATE_ADMRUL doc_type 등록 (stage1_meta에 없는 항목은 admrul 기본값)
    for nm in CANDIDATE_ADMRUL:
        if nm not in stage1_meta:
            stage1_meta[nm] = {"meta": {}, "doc_type": "admrul", "name": nm}
    all_target = list(CANDIDATE_LAWS) + list(CANDIDATE_ADMRUL) + extra_laws
    # scope=priority: 질의어와 이름이 직접 관련된 법령만 먼저 조회(빠른 1차 응답용).
    # API 호환용. 현재 프런트는 전체 조회를 한 번만 보낸다.
    scope = (request.args.get("scope") or "").strip()
    if scope == "priority":
        prio = [n for n in all_target if _law_name_rel(n, query) <= 2]
        if prio:
            all_target = prio[:8]
    print(f"[article-search] {log_safe(query)} 대상 {len(all_target)}개 scope={scope or 'all'} "
          f"(법령:{len(CANDIDATE_LAWS)} + 행정규칙:{len(CANDIDATE_ADMRUL)} + 추가:{len(extra_laws)})")

    kw = query.lower()
    failed = 0                                     # 조문을 받지 못한 법령 — 정상 0건과 구별

    def fetch_and_filter(law_name: str):
        doc_type = "law"
        try:
            entry = stage1_meta.get(law_name) or {}
            doc_type = entry.get("doc_type", "law")
            meta = entry.get("meta", {})
            # 질의어와 이름이 같거나 같은 계열(시행령·시행규칙)인 법령은
            # 본문 키워드 매칭이 없어도 결과에 포함한다.
            nrel = _law_name_rel(law_name, query)
            res = _fetch_matching_articles(law_name, kw, doc_type=doc_type,
                                           always=(nrel <= 1))
            if not res:
                return None, _law_article_unavailable(law_name, doc_type)
            lname = res["law_name"]
            # admrul은 meta에 행정규칙명 필드가 있을 수 있음
            if not meta:
                meta = stage1_meta.get(lname, {}).get("meta", {})
            # 매칭 조문 상위 15개 (내용 600자 절단) — 관련도순. 가지번호·표시번호(제16조의2)도 함께
            # (빠뜨리면 화면에 '제16조'로 보이고 제16조와 한 조문으로 합쳐졌다)
            top_arts = [_art_brief(a) for a in res["articles"][:15]]
            return {
                "법령명한글":   lname,
                "법령구분명":   meta.get("법령구분명") or meta.get("행정규칙종류명") or ("행정규칙" if doc_type == "admrul" else "법률"),
                "소관부처명":   meta.get("소관부처명", ""),
                "공포일자":     meta.get("공포일자") or meta.get("발령일자", ""),
                "법령일련번호": meta.get("법령일련번호") or meta.get("행정규칙일련번호", ""),
                "matched_count": len(res["articles"]),
                "matched_articles": top_arts,
                "_matched_count": len(res["articles"]),
            }, False
        except Exception as e:
            print(f"[article-search] {law_name} 오류: {_safe_err(e)}")
            return None, True

    results, truncated = [], False
    try:
        with _pool(12) as ex:
            futures = {ex.submit(fetch_and_filter, name): name for name in all_target}
            for future in _cf.as_completed(futures, timeout=25):
                try:
                    res, unavailable = future.result()
                    failed += int(unavailable)
                    if res:
                        results.append(res)
                except Exception as e:
                    failed += 1
                    print(f"[article-search] future 오류: {_safe_err(e)}")
    except _cf.TimeoutError:
        truncated = True
        print(f"[article-search] 타임아웃, {len(results)}/{len(all_target)}건 탐색")

    # 정렬: 본법 우선 → 시행령 → 시행규칙 → 그 외, 같은 순위 안에서 매칭 조문 수 순
    # (조문이 많이 걸렸다는 이유로 시행규칙이 본법보다 앞서던 문제 수정)
    qn = re.sub(r"\s+", "", query)

    def _law_order(x):
        name = re.sub(r"\s+", "", x.get("법령명한글", "") or "")
        kind = x.get("법령구분명", "") or ""
        # 1순위: 법령명과 질의어의 관계 (본법 → 같은 계열 → 부분포함 → 본문에만 언급)
        rel = _law_name_rel(name, qn)
        # 2순위: 같은 관계 안에서의 법령 위계 (법률 → 시행령 → 시행규칙)
        if name.endswith("시행규칙"):
            sub = 2
        elif name.endswith("시행령"):
            sub = 1
        elif kind in ("법률", "헌법"):
            sub = 0
        elif kind in ("대통령령",):
            sub = 1
        elif kind in ("총리령", "부령", "기획재정부령", "농림축산식품부령"):
            sub = 2
        else:
            sub = 3 if kind and kind != "법률" else 0
        return (rel, sub, -int(x.get("_matched_count", 0) or 0), len(name))

    results.sort(key=_law_order)
    for r in results:
        r.pop("_matched_count", None)

    print(f"[article-search] {log_safe(query)} → {len(results)}건 매칭")
    out = {
        "success": True,
        "count": len(results),
        "laws": results,
        "truncated": truncated,
        "searched_total": len(all_target),
    }
    if failed or source_failures or stage0_incomplete or truncated:
        # 한 출처만 실패해도 나머지 결과를 보여 주되, 완전한 조회로 캐시하지 않는다.
        out.update(degraded=True, failed=failed, source_failures=source_failures)
    return jsonify(out)


_LAW_SUGGEST_CACHE = _LruDict(500)
_SUGGEST_TTL = 3600


# ── 법령 조회 응답 CDN 캐시 ────────────────────────────────────────────────────
# 법령 응답은 주소(검색어)만으로 정해지고 사용자마다 다르지 않다. 성공한 응답만 CDN 에 LAW_CDN_TTL 초(기본 15분)
# 두고, 그 뒤 하루 동안은 옛 응답을 바로 주면서 뒤에서 새로 받는다(stale-while-revalidate). 같은 검색을 다른
# 직원이 다시 하면 서버리스 함수가 뜨지도 않고 바로 답한다. 불완전한 응답은 캐시하지 않는다.
_LAW_CDN_PATHS = {"/api/search/article", "/api/law/articles", "/api/law/suggest", "/api/law/family",
                  "/api/law/related", "/api/law/history", "/api/law/amendments", "/api/law/prev_article",
                  "/api/law/art_history"}


@app.after_request
def _law_cdn_cache(resp):
    try:
        if (request.method != "GET" or request.path not in _LAW_CDN_PATHS or resp.status_code != 200
                or resp.headers.get("Cache-Control")):
            return resp
        d = resp.get_json(silent=True)
        if not isinstance(d, dict):
            return resp
        if d.get("degraded") or d.get("truncated") or d.get("complete") is False or d.get("pending"):
            resp.headers["Cache-Control"] = "no-store"
            return resp
        if not OC or d.get("error") or d.get("success") is False:
            return resp
        ttl = int(os.environ.get("LAW_CDN_TTL") or 900)
        resp.headers["Cache-Control"] = "public, max-age=0, must-revalidate"
        resp.headers["CDN-Cache-Control"] = f"public, s-maxage={ttl}, stale-while-revalidate=86400"
        resp.headers["Vercel-CDN-Cache-Control"] = f"public, s-maxage={ttl}, stale-while-revalidate=86400"
    except Exception:
        pass
    return resp

@app.route("/api/law/suggest")
def law_suggest():
    """입력 중인 검색어 → 법령명 후보(현행). 최근 검색 기록에 남기지 않는 가벼운 조회."""
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return jsonify({"success": True, "items": []})
    key = _norm_key(q)
    hit = _LAW_SUGGEST_CACHE.get(key)
    if hit and time.time() - hit["ts"] < _SUGGEST_TTL:
        return jsonify({"success": True, "items": hit["items"]})
    items, seen = [], set()
    try:
        root = _law_get_xml("lawSearch.do", {"target": "law", "query": q, "display": "20"},
                            timeout=(4, 8))
        for it in [el for el in root if _mst_of(el)]:
            nm = ""
            for tag in _NAME_TAGS:
                nm = (it.findtext(tag) or "").strip()
                if nm:
                    break
            k = _norm_key(nm)
            if not nm or k in seen:
                continue
            seen.add(k)
            items.append({"name": nm, "type": (it.findtext("법령구분명") or "").strip()})
    except Exception as e:
        return jsonify({"success": False, "items": [], "error": _safe_err(e)})
    # 입력어로 시작하는 이름 → 짧은 이름 순(본법이 시행령·시행규칙보다 앞)
    items.sort(key=lambda x: (0 if _norm_key(x["name"]).startswith(key) else 1, len(x["name"])))
    items = items[:8]
    _LAW_SUGGEST_CACHE[key] = {"items": items, "ts": time.time()}
    return jsonify({"success": True, "items": items})


# ── 연계 법령(법률 · 시행령 · 시행규칙) ────────────────────────────────────────
_LAW_FAMILY_CACHE = _LruDict(300)
_FAMILY_TTL = 6 * 3600

def _law_family_base(name: str) -> str:
    return re.sub(r"\s*(시행령|시행규칙)$", "", (name or "").strip())

@app.route("/api/law/family")
def law_family():
    """법령명 → 같은 계열의 법률·시행령·시행규칙 중 실제로 존재하는 것(현행)."""
    name = request.args.get("name", "").strip()
    if not name:
        return jsonify({"error": "name 파라미터가 필요합니다"}), 400
    base = _law_family_base(name)
    hit = _LAW_FAMILY_CACHE.get(base)
    if hit and time.time() - hit["ts"] < _FAMILY_TTL:
        return jsonify({"success": True, "base": base, "items": hit["items"]})
    want = {_norm_key(base): "법률", _norm_key(base + "시행령"): "시행령",
            _norm_key(base + "시행규칙"): "시행규칙"}
    found = {}
    try:
        root = _law_get_xml("lawSearch.do", {"target": "law", "query": base, "display": "50"})
        items = [el for el in root if _mst_of(el)] or \
                [el for el in root.iter() if el is not root and _mst_of(el)]
        for it in items:
            nm = ""
            for tag in _NAME_TAGS:
                nm = (it.findtext(tag) or "").strip()
                if nm:
                    break
            kind = want.get(_norm_key(nm))
            if not kind:
                continue
            status = (it.findtext("현행연혁코드") or "").strip()
            ef = re.sub(r"\D", "", it.findtext("시행일자") or "")[:8]
            prev = found.get(kind)
            # 같은 이름이 여러 건이면 현행 우선
            if prev is None or (prev["status"] != "현행" and status == "현행"):
                found[kind] = {"name": nm, "kind": kind, "status": status, "ef": ef,
                               "type": (it.findtext("법령구분명") or "").strip()}
    except Exception as e:
        return jsonify({"success": False, "error": f"조회 실패: {_safe_err(e)}", "base": base, "items": []})
    order = ["법률", "시행령", "시행규칙"]
    out = [found[k] for k in order if k in found]
    _LAW_FAMILY_CACHE[base] = {"items": out, "ts": time.time()}
    return jsonify({"success": True, "base": base, "items": out})


@app.route("/api/law/articles")
def get_law_articles():
    """법령명으로 조문 전체 조회"""
    law_name = request.args.get("name", "").strip()
    if not law_name:
        return jsonify({"error": "name 파라미터가 필요합니다"}), 400
    try:
        # Step 1~3: 법령ID(현행 본문) → 현행 시행본 MST 순으로 조회
        tried = []
        info = _lookup_law(law_name, "law")
        root = None
        doc_type = "law"
        if info.get("rank", 99) > 1:
            # 국가법령 중 이름이 맞는 게 없으면(부분 일치뿐) 행정규칙에 정확히 같은 이름이
            # 있는지 먼저 본다 — 엉뚱한 법령 본문을 여는 것 방지
            adm = _lookup_law(law_name, "admrul")
            if adm.get("rank") == 0:
                doc_type = "admrul"             # 화면이 법제처 링크를 /행정규칙/… 로 건다
                root = _fetch_law_root(law_name, "admrul", timeout=(5, 20), info=adm)
                tried.append("admrul(정확일치):" + ("성공" if root is not None else "실패"))
        if root is None:
            root = _fetch_law_root(law_name, "law", info=info)
            tried.append("law:" + ("성공" if root is not None else "실패"))

        # Step 4: 행정규칙(admrul) 폴백 — 국가법령 본문을 못 받았을 때. 이름이 정확히 같은 행정규칙만 쓴다
        # (부분 일치로 고르면 사내 규정명·오타에 이름 일부만 겹치는 다른 훈령·고시 본문이 열린다)
        if root is None and not any(t.startswith("admrul") for t in tried):
            try:
                adm = _lookup_law(law_name, "admrul")
                if adm.get("rank") == 0:
                    root = _fetch_law_root(law_name, "admrul", timeout=(5, 20), info=adm)
                    tried.append("admrul(정확일치·폴백):" + ("성공" if root is not None else "실패"))
                    if root is not None:
                        doc_type = "admrul"
                else:
                    tried.append("admrul:같은 이름 없음")
            except Exception as e4:
                print(f"[articles] Step4(admrul) 오류: {e4}")

        print(f"[articles] '{law_name}' 시도 내역: {tried}")

        if root is None:
            return jsonify({
                "success": True, "law_name": law_name, "count": 0, "articles": [], "doc_type": doc_type,
                "degraded": True,                        # 받지 못한 것 — CDN·브라우저가 '0건'으로 오래 두지 않게
                "message": "조문 데이터를 가져올 수 없습니다. 법제처에서 직접 확인해주세요."
            })

        lname, law_date, articles = _parse_articles(root)
        return jsonify({"success": True, "law_name": lname or law_name,
                        "law_date": law_date, "doc_type": doc_type,
                        "version": ({"status": info.get("status", ""), "ef": info.get("ef", ""),
                                     "mst": info.get("mst", ""), "id": info.get("id", "")}
                                    if "law:성공" in tried else {}),
                        "count": len(articles), "articles": articles})

    except req_lib.exceptions.ConnectTimeout:
        return jsonify({"error": "법제처 서버 연결 시간 초과 (5초). 잠시 후 다시 시도해주세요."}), 504
    except req_lib.exceptions.ReadTimeout:
        return jsonify({"error": "법제처 서버 응답 시간 초과. 법령 데이터가 클 수 있습니다. 잠시 후 다시 시도해주세요."}), 504
    except req_lib.exceptions.ConnectionError as e:
        return jsonify({"error": f"법제처 서버에 연결할 수 없습니다: {_safe_err(e)}"}), 502
    except req_lib.exceptions.Timeout:
        return jsonify({"error": "법제처 API 응답 시간 초과"}), 504
    except Exception as e:
        _log_exc()
        return jsonify({"error": f"오류: {_safe_err(e)}"}), _err_status(e)


# ── 기관 키(Gemini) 답 생성 — 화면의 내규 질문 답(SERVER_AI_FOR_ALL 이 켜져 있을 때만) ───────────
# 기본 모델은 구글이 현행 Flash 로 연결하는 별칭(GEMINI_MODEL 로 바꿀 수 있음). 안 되면 예비 모델로 바꿔 시도한다.
GEMINI_DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "") or "gemini-flash-latest"
_GEMINI_CACHE_TTL = 6 * 3600          # 6시간
# 텍스트 생성용이 아닌 계열(이미지·음성·로보틱스 등)은 generateContent 를 지원해도 제외한다.
_GEMINI_SKIP = re.compile(
    r"(image|nano-banana|tts|audio|native-audio|live|robotics|computer-use|omni|"
    r"embedding|deep-research|antigravity|gemma|lyria|veo|imagen)")


def _gemini_model_score(name: str):
    """모델명에서 (버전, 등급, 안정성) 점수를 뽑아 최신·상위 모델을 고른다."""
    n = name.lower()
    if _GEMINI_SKIP.search(n):
        return None
    m = re.search(r"gemini-(\d+)(?:\.(\d+))?", n)
    if not m:
        return None
    ver = int(m.group(1)) * 100 + int(m.group(2) or 0)
    # 등급: pro > flash > flash-lite  (본 서비스는 응답속도 중요 → flash 우대)
    if "flash-lite" in n:
        tier = 1
    elif "flash" in n:
        tier = 3
    elif "pro" in n:
        tier = 2
    else:
        tier = 0
    # 실험/프리뷰 버전은 안정 버전보다 후순위
    stable = 0 if re.search(r"(exp|preview|thinking|-\d{3,})", n) else 1
    return (ver, stable, tier)


def _default_model_for(provider: str = "gemini", api_key: str = "") -> str:
    """기관 키(Gemini) 기본 모델."""
    return GEMINI_DEFAULT_MODEL


def _gemini_thinking_cfg(mdl: str, fast: bool = False):
    """모델 세대에 맞는 사고(thinking) 설정.

    Gemini 3.x 는 기본적으로 길게 '생각'하고, 그 토큰이 maxOutputTokens 를 함께 쓴다.
    설정하지 않으면 답변이 나오기도 전에 예산이 소진돼 본문이 잘린다(finishReason=MAX_TOKENS).
    """
    n = (mdl or "").lower()
    if "gemini-2.5" in n:
        return {"thinkingBudget": 0}          # 2.5 계열은 예산(int)만 받는다
    if re.search(r"gemini-(1\.5|2\.0)", n):
        return None                           # 사고 기능 없음
    if fast and "flash" in n:
        return {"thinkingLevel": "minimal"}   # Flash: 조문 근거 답변엔 긴 사고가 필요 없고 응답이 훨씬 빠르다
    return {"thinkingLevel": "low"}           # 3.x·'-latest' 별칭


# Gemini 모델이 과부하(503 'high demand')·한도 초과(429)·미제공(404)이면 차례로 바꿔 시도한다.
# 무료 키는 모델마다 한도가 따로라 다른 모델로 바꾸면 대개 바로 응답한다.
_GEMINI_BACKUP_MODELS = ("gemini-flash-lite-latest", "gemini-2.5-flash", "gemini-2.5-flash-lite")
_GEMINI_BUDGET_S = 55                       # 예비 모델로 바꿔 시도하는 전체 시간 상한(초, 플랫폼 60초 제한 안)
_AI_TLS = threading.local()                 # 직전 호출의 실제 사용 모델·오류 종류(응답 안내용)

def _ai_generate(provider: str, api_key: str, mdl: str, system: str, user: str,
                 max_tokens: int = 1800, temperature: float = 0.2,
                 json_mode: bool = False):
    """기관 키(Gemini) 텍스트 생성. 반환: (text, error_message). 실패 시 text=''.
    과부하·한도 초과면 예비 모델로 바꿔 다시 시도한다(_AI_TLS.model_used 에 실제 모델).
    화면의 'AI 설정'(사용자 키·Claude·GPT·Ollama)은 없앴다 — AI 는 각자 쓰는 AI 에서(MCP)."""
    _AI_TLS.model_used, _AI_TLS.kind = mdl, ""
    if provider != "gemini":
        return "", f"지원하지 않는 AI: {provider}"
    first_err = ""
    _AI_TLS.deadline = deadline = time.time() + _GEMINI_BUDGET_S
    chain = [mdl]
    for i in range(4):
        if i == 1:
            chain = _gemini_chain(api_key, mdl)  # 선택 모델이 안 될 때만 예비 모델을 조회한다
        if i >= len(chain):
            break
        m = chain[i]
        if i and deadline - time.time() < 12:
            break                               # 플랫폼 시간 제한 전에 끝낸다(응답이 잘리면 화면은 '연결 오류')
        # 첫 모델이 시간을 다 쓰면 예비 모델(가벼운 Flash Lite)이 답할 시간이 없다 → 첫 시도는 남은 시간의 70%까지
        _AI_TLS.call_deadline = time.time() + ((deadline - time.time()) * 0.7 if i == 0 else (deadline - time.time()))
        text, err = _ai_generate_once("gemini", api_key, m, system, user, max_tokens, temperature, json_mode,
                                      tries=2 if i == 0 else 1)
        if not err:
            _AI_TLS.model_used, _AI_TLS.kind = m, ""
            _AI_TLS.call_deadline = _AI_TLS.deadline = 0
            if m != mdl:
                print(f"[ai] {mdl} 과부하 → {m} 로 응답")
            return text, ""
        first_err = first_err or err
        if getattr(_AI_TLS, "kind", "") not in ("overload", "missing", "timeout"):
            break                               # 키 오류 등은 모델을 바꿔도 같다
    if getattr(_AI_TLS, "kind", "") in ("missing", "timeout"):
        _AI_TLS.kind = "overload" if ("과부하" in first_err or "혼잡" in first_err) else "error"
    _AI_TLS.call_deadline = _AI_TLS.deadline = 0
    return "", first_err


def _ai_time_left() -> float:
    """지금 Gemini 호출에 쓸 수 있는 시간(초). 예비 모델 전환 루프 밖에서는 기본 45초."""
    dl = getattr(_AI_TLS, "call_deadline", 0) or 0
    return max(5.0, min(45.0, dl - time.time())) if dl else 45.0


def _gemini_chain(api_key: str, mdl: str) -> list:
    """선택 모델 + 예비 모델(이 키로 실제 쓸 수 있는 Flash 계열을 ListModels 로 골라, 최신·안정 순)."""
    names = _gemini_available(api_key)
    backups = []
    if names:
        cands = sorted(((sc, n) for n in names if (sc := _gemini_model_score(n)) and sc[2] in (1, 3)), reverse=True)
        backups = [n for _, n in cands if n != mdl][:3]
        if "gemini-flash-lite-latest" in names and "gemini-flash-lite-latest" != mdl:
            backups.insert(0, "gemini-flash-lite-latest")   # 별칭은 구글이 현행 경량 모델로 연결
    for b in _GEMINI_BACKUP_MODELS:                       # 목록 조회가 안 되면 고정 예비 목록
        if len(backups) >= 3:
            break
        if b != mdl and b not in backups and (not names or b in names):
            backups.append(b)
    return [mdl] + backups[:3]


_GEMINI_AVAIL: dict = {}                      # 키 지문 → (시각, 모델명 set) — 키 자체는 저장하지 않는다


def _gemini_available(api_key: str) -> set:
    import hashlib
    fp = hashlib.sha256(api_key.encode()).hexdigest()[:16]
    hit = _GEMINI_AVAIL.get(fp)
    if hit and time.time() - hit[0] < _GEMINI_CACHE_TTL:
        return hit[1]
    names = set()
    try:
        r = req_lib.get("https://generativelanguage.googleapis.com/v1beta/models",
                        headers={"x-goog-api-key": api_key}, params={"pageSize": 200}, timeout=5)
        if r.status_code == 200:
            names = {(m.get("name") or "").split("/")[-1] for m in (r.json().get("models") or [])
                     if "generateContent" in (m.get("supportedGenerationMethods") or [])}
    except Exception as e:
        print(f"[ai-model] 예비 모델 조회 실패: {_redact(e)}")
    if names:
        if len(_GEMINI_AVAIL) > 200:
            _GEMINI_AVAIL.clear()
        _GEMINI_AVAIL[fp] = (time.time(), names)
    return names


def _ai_generate_once(provider: str, api_key: str, mdl: str, system: str, user: str,
                      max_tokens: int = 1800, temperature: float = 0.2,
                      json_mode: bool = False, tries: int = 3):
    """Gemini 한 모델로 한 번 생성. 실패하면 _AI_TLS.kind 에 오류 종류(overload·auth·missing·error)."""
    system, user = mask_pii(system), mask_pii(user)  # 개인정보 형태는 외부 AI 로 보내지 않는다
    _AI_TLS.kind = ""
    try:
        if provider == "gemini":
            url = (f"https://generativelanguage.googleapis.com/v1beta/models"
                   f"/{mdl}:generateContent")

            def call(limit, think):
                cfg = {"maxOutputTokens": limit, "temperature": temperature}
                if json_mode:
                    cfg["responseMimeType"] = "application/json"
                if think:
                    cfg["thinkingConfig"] = think
                return _ai_post_retry(lambda: req_lib.post(
                    url, timeout=_ai_time_left(), headers={"Content-Type": "application/json",
                                              "x-goog-api-key": api_key},
                    json={"contents": [{"parts": [{"text": f"{system}\n\n{user}"}]}],
                          "generationConfig": cfg}), tries=tries)

            think = _gemini_thinking_cfg(mdl, fast=True)
            # 사고 토큰까지 감안해 넉넉히 잡는다(본문이 잘리는 것보다 낫다)
            limit = max(max_tokens, 3000)
            r = call(limit, think)
            if r.status_code == 400 and think and "thinking" in (r.text or "").lower():
                # 'minimal' 을 모르는 모델은 low 로, 그것도 안 되면 사고 설정 없이
                r = call(limit, {"thinkingLevel": "low"}) if think.get("thinkingLevel") == "minimal" else r
                if r.status_code == 400 and "thinking" in (r.text or "").lower():
                    r = call(limit, None)
            if r.status_code != 200:
                msg, kind = _ai_error(r)
                _AI_TLS.kind = "missing" if r.status_code == 404 else kind
                return "", msg
            data = r.json()
            cands = data.get("candidates") or []
            if not cands:
                return "", "AI 응답이 비어 있습니다."

            def text_of(d):
                cs = d.get("candidates") or [{}]
                ps = cs[0].get("content", {}).get("parts") or []
                return "".join(p.get("text", "") for p in ps)

            txt = text_of(data)
            # 사고에 예산을 다 써서 본문이 잘렸으면 한 번 더 크게 잡아 재시도
            if cands[0].get("finishReason") == "MAX_TOKENS" and _ai_time_left() >= 15:
                r2 = call(min(limit * 3, 12000), think or {"thinkingLevel": "low"})
                if r2.status_code == 200:
                    t2 = text_of(r2.json())
                    if len(t2) > len(txt):
                        txt = t2
            if not txt.strip():
                return "", "AI가 본문을 생성하지 못했습니다(사고 토큰 초과). 잠시 후 다시 시도하세요."
            return txt, ""
    except req_lib.exceptions.Timeout:
        _AI_TLS.kind = "timeout"
        return "", "AI 응답이 너무 늦어 중단했습니다(모델 혼잡). 잠시 뒤 다시 시도하세요."
    except Exception as e:
        print(f"[ai] 호출 오류: {_redact(e)}")
        return "", f"AI 호출 오류: {_safe_err(e)}"
    return "", f"지원하지 않는 프로바이더: {provider}"


def _ai_post_retry(do_post, tries=3):
    """Gemini 호출 — 과부하/일시오류(429/500/502/503/504)는 백오프 재시도."""
    import time as _t
    resp = None
    for i in range(tries):
        resp = do_post()
        if resp.status_code not in (429, 500, 502, 503, 504, 529):
            return resp
        if i < tries - 1:
            _t.sleep(0.8 * (i + 1))
    return resp


def _ai_error(resp):
    """AI 응답 에러를 (사용자 메시지, 분류) 로 정규화."""
    try:
        msg = resp.json().get("error", {})
        msg = msg.get("message", "") if isinstance(msg, dict) else str(msg)
    except Exception:
        msg = (resp.text or "")[:200]
    low = (msg or "").lower()
    code = resp.status_code
    if code in (429, 503, 529) or "overload" in low or "high demand" in low or "unavailable" in low or "quota" in low or "rate" in low:
        kind = "overload"
        user = f"AI 모델이 일시적으로 과부하 상태입니다 (재시도 후에도 실패). 잠시 뒤 다시 시도하세요. (원문: {msg})"
    elif code in (401, 403) or "api key" in low or "permission" in low or "invalid" in low or "unauthenticated" in low:
        kind = "auth"
        user = f"기관 AI 키(GEMINI_API_KEY)가 올바르지 않거나 권한이 없습니다. 관리자에게 알려 주세요. (원문: {msg})"
    else:
        kind = "error"
        user = msg or f"AI API 오류 ({code})"
    return user, kind


@app.route("/api/law/amendments")
def get_law_amendments():
    """
    최근 개정 조문 조회.
    1) 현재 법령 XML → 조문별 개정일 태그 탐색
    2) 개정일 태그 없으면 → 직전 버전 XML과 조문 내용 비교로 변경 감지
    3) 공포일자 기준 법령 자체 최신 개정 날짜와 함께 반환
    """
    law_name = request.args.get("name", "").strip()
    if not law_name:
        return jsonify({"error": "name 파라미터가 필요합니다"}), 400

    try:
        from datetime import datetime, timedelta

        # ── Step 1: 현재 법령 XML 취득 ─────────────────────────────────────────
        root = _fetch_law_root(law_name, "law")

        if root is None:
            return jsonify({"error": "법령 XML을 불러오지 못했습니다."}), 502

        law_name_real, law_date, articles = _parse_articles(root)
        law_date_fmt = re.sub(r"(\d{4})(\d{2})(\d{2})", r"\1.\2.\3", law_date) if law_date else ""

        # ── Step 2: 조문별 개정일 태그가 있는지 확인 ────────────────────────────
        amended_arts = [a for a in articles
                        if a.get("type") == "article" and a.get("amended_date")]

        if amended_arts:
            # 태그에서 개정일 직접 추출 성공
            # 최근 2년 이내 조문만 필터
            cutoff = (datetime.now() - timedelta(days=730)).strftime("%Y%m%d")
            recent = [a for a in amended_arts
                      if re.sub(r"\D", "", a.get("amended_date", "")) >= cutoff]
            recent.sort(key=lambda x: re.sub(r"\D", "", x.get("amended_date", "")), reverse=True)

            return jsonify({
                "success": True,
                "law_name": law_name_real or law_name,
                "law_date": law_date_fmt,
                "method": "tag",
                "amended_articles": [
                    {
                        **_art_ids(a),
                        "조문제목": a["조문제목"],
                        "amended_date": re.sub(r"(\d{4})(\d{2})(\d{2})", r"\1.\2.\3",
                                               re.sub(r"\D", "", a["amended_date"])),
                        "amend_type": a.get("amend_type", "개정"),
                        "조문내용": a["조문내용"][:200] + ("..." if len(a["조문내용"]) > 200 else ""),
                    }
                    for a in recent
                ]
            })

        # ── Step 3: 태그 없으면 이전 버전 XML과 비교 ─────────────────────────
        # 법제처 JSON 검색으로 동일 법령 이전 버전 목록 취득

        # 현재 법령과 이름이 같은 것만 → 현행 바로 앞 판(시행예정 판을 현행으로, 현행을 이전 판으로 보지 않게)
        same_laws, cur_i = _law_all_versions(law_name_real or law_name)

        prev_root = None
        if cur_i >= 1:
            prev_law = same_laws[cur_i - 1]
            prev_no  = prev_law.get("법령일련번호", "")
            if prev_no:
                for param in ("MST",):                # 법령일련번호는 MST 다 — ID 에 넣으면 다른 법령이 올 수 있다
                    try:
                        pr = _law_get_xml("lawService.do", {"target": "law", param: prev_no})
                        if _is_valid_law_xml(pr):
                            prev_root = pr; break
                    except Exception:
                        continue

        changed = []
        if prev_root is not None:
            _, _, prev_articles = _parse_articles(prev_root)
            # 조문번호 + 가지번호 기준(제16조와 제16조의2 는 다른 조문)
            key = lambda a: (a["조문번호"], a.get("조문가지번호") or "")
            prev_map = {key(a): a for a in prev_articles if a.get("type") == "article"}
            curr_map = {key(a): a for a in articles       if a.get("type") == "article"}

            for no, curr in curr_map.items():
                prev = prev_map.get(no)
                if prev is None:
                    # 신설 조문
                    changed.append({
                        **_art_ids(curr), "조문제목": curr["조문제목"],
                        "amended_date": law_date_fmt, "amend_type": "신설",
                        "조문내용": curr["조문내용"][:200] + ("..." if len(curr["조문내용"]) > 200 else ""),
                    })
                elif prev["조문내용"].strip() != curr["조문내용"].strip():
                    # 내용 변경
                    changed.append({
                        **_art_ids(curr), "조문제목": curr["조문제목"],
                        "amended_date": law_date_fmt, "amend_type": "개정",
                        "조문내용": curr["조문내용"][:200] + ("..." if len(curr["조문내용"]) > 200 else ""),
                    })
            for no, prev in prev_map.items():
                if no not in curr_map:
                    changed.append({
                        **_art_ids(prev), "조문제목": prev["조문제목"],
                        "amended_date": law_date_fmt, "amend_type": "삭제",
                        "조문내용": "(삭제된 조문)",
                    })

        return jsonify({
            "success": True,
            "law_name": law_name_real or law_name,
            "law_date": law_date_fmt,
            "method": "diff" if changed else "none",
            "amended_articles": changed,
        })

    except req_lib.exceptions.Timeout:
        return jsonify({"error": "법제처 API 응답 시간 초과"}), 504
    except Exception as e:
        _log_exc()
        return jsonify({"error": _safe_err(e)}), _err_status(e)


@app.route("/api/law/history")
def get_law_history():
    """법령 개정이력 조회"""
    law_name = request.args.get("name", "").strip()
    if not law_name:
        return jsonify({"error": "name 필요"}), 400
    try:
        same, cur_i = _law_all_versions(law_name)
        history = []
        for i, law in enumerate(same):
            if not law.get("공포일자"):
                continue
            typ, pno = law.get("법령구분명", ""), law.get("공포번호", "")
            desc = " ".join(x for x in (typ, f"제{pno}호" if pno else "", law.get("제개정구분명", ""),
                                        "(시행예정)" if i > cur_i else "") if x)
            history.append({"date": _fmt_law_date(law["공포일자"]), "desc": desc})
        history.sort(key=lambda x: x["date"], reverse=True)
        return jsonify({"success": True, "law_name": law_name, "history": history})
    except Exception as e:
        return jsonify({"error": _safe_err(e)}), _err_status(e)


@app.route("/api/law/prev_article")
def get_prev_article():
    """이전 버전 법령에서 특정 조문 내용 조회 (diff용)"""
    law_name = request.args.get("name", "").strip()
    art_no, branch = _parse_art_no(request.args.get("art_no", ""), request.args.get("branch", ""))
    if not law_name:
        return jsonify({"error": "name 필요"}), 400
    try:
        same, cur_i = _law_all_versions(law_name)
        if cur_i < 1:
            return jsonify({"content": "(이전 버전 없음)"})
        prev = same[cur_i - 1]
        prev_no = prev.get("법령일련번호","")
        if not prev_no:
            return jsonify({"content": "(이전 버전 없음)"})
        failed = False
        for param in ("MST",):
            try:
                root = _law_get_xml("lawService.do", {"target":"law", param: prev_no})
                _, _, arts = _parse_articles(root)
                art = next((a for a in arts if _art_is(a, art_no, branch)), None)
                if art:
                    return jsonify({"content": art.get("조문내용",""),
                                    "date": re.sub(r"(\d{4})(\d{2})(\d{2})",r"\1.\2.\3",
                                                   prev.get("공포일자",""))})
            except Exception:
                failed = True
                continue
        if failed:                                   # 조회 실패를 '없음'으로 CDN 에 굳히지 않는다
            return jsonify({"content": "(이전 버전을 불러오지 못했습니다. 잠시 후 다시 시도하세요.)", "degraded": True})
        return jsonify({"content": "(이전 버전 조문 없음)"})
    except Exception as e:
        return jsonify({"error": _safe_err(e)}), _err_status(e)


def _art_ids(a: dict) -> dict:
    """조문을 가리키는 필드 — 화면(artNoLabel)이 '제16조의2'로 보이게 가지번호까지."""
    return {k: a.get(k) or "" for k in ("조문번호", "조문가지번호", "조문표시번호")}


def _parse_art_no(art_no: str, branch: str = "") -> tuple:
    """조문 지정 → (조번호, 가지번호). '16의2'·'제16조의2'·'16'+branch=2 모두 ('16', '2'), '16' 은 ('16', '')."""
    art_no, branch = str(art_no or "").strip(), re.sub(r"\D", "", str(branch or ""))
    m = re.fullmatch(r"제?\s*(\d+)\s*(?:조)?\s*(?:의\s*(\d+))?", art_no)
    if m:
        art_no, branch = m.group(1), (m.group(2) or branch)
    return art_no, ("" if branch == "0" else branch)


def _art_is(a: dict, no: str, branch: str = "") -> bool:
    """이 조문이 제no조(의branch)인지 — 가지번호까지 비교(제16조와 제16조의2를 가린다)."""
    if a.get("type") != "article" or str(a.get("조문번호", "")) != no:
        return False
    ab = str(a.get("조문가지번호") or "").strip()
    return ab in ("", "0") if not branch else ab == branch


_ART_HIST_MAX = 20             # 견줄 판 수(최근 것부터)
_ART_HIST_BUDGET = 20          # 조문 연혁: 옛 판 본문을 한꺼번에 받되 전체 이 초 안에서 끊는다(서버리스 시간 상한)


@app.route("/api/law/art_history")
def get_art_history():
    """조문 단위 개정 히스토리 (버전별 내용 비교). art_no='16의2' 또는 art_no=16&branch=2 로 가지 조문도."""
    if _fanout_limited():
        return _too_many()
    law_name = request.args.get("name", "").strip()
    art_no, branch = _parse_art_no(request.args.get("art_no", ""), request.args.get("branch", ""))
    if not law_name:
        return jsonify({"error": "name 필요"}), 400
    try:
        same, cur_i = _law_all_versions(law_name)
        cut = max(0, len(same) - _ART_HIST_MAX)          # 판이 많은 법령은 최근 판만 견준다
        same, cur_i = same[cut:], cur_i - cut

        def _load(lsi):
            for param in ("MST",):                # 법령일련번호는 MST 다 — ID 에 넣으면 다른 법령이 올 수 있다
                try:
                    r = _law_get_xml("lawService.do", {"target": "law", param: lsi})
                    if _is_valid_law_xml(r):
                        return _parse_articles(r)[2]
                except Exception:
                    continue
            return None

        # 판마다 차례로 받으면(판 20개 × 최대 20초) 서버리스 시간 상한을 넘는다 → 한꺼번에, 전체 시간 안에서
        versions, truncated = {}, False
        deadline = time.time() + _ART_HIST_BUDGET
        with _pool(6) as ex:
            futs = {ex.submit(_load, law.get("법령일련번호", "")): i
                    for i, law in enumerate(same) if law.get("법령일련번호", "")}
            try:
                for f in _cf.as_completed(futs, timeout=max(0.1, deadline - time.time())):
                    try:
                        versions[futs[f]] = f.result()
                    except Exception:
                        pass
            except _cf.TimeoutError:
                truncated = True
                print(f"[art-history] 시간 초과 — {len(versions)}/{len(futs)}개 판만 비교")
        if any(v is None for v in versions.values()) or len(versions) < len(futs):
            truncated = True                             # 못 받은 판이 있으면 '일부만'으로 알린다(CDN 에 굳히지 않음)

        history = []
        prev_content = None
        prev_date    = None

        for i, law in enumerate(same):
            arts = versions.get(i)
            if not arts:
                continue
            try:
                art = next((a for a in arts if _art_is(a, art_no, branch)), None)
                if not art: continue

                content = art.get("조문내용","")
                date_raw = law.get("공포일자","")
                date_fmt = re.sub(r"(\d{4})(\d{2})(\d{2})", r"\1.\2.\3", date_raw)

                if prev_content is None:
                    # 앞 판들을 다 보지 못했으면 이 글이 처음 생긴 때라고 말할 수 없다
                    entry_type = "이전" if cut or any(not versions.get(j) for j in range(i)) else "신설"
                elif content.strip() != prev_content.strip():
                    entry_type = "개정"
                else:
                    prev_content = content
                    prev_date    = date_fmt
                    continue

                history.append({
                    "date": date_fmt,
                    "type": "시행예정" if i > cur_i else entry_type,
                    "_i": i,
                    "content": content,
                    "prev": prev_content,
                    "prev_date": prev_date or "",
                })
                prev_content = content
                prev_date    = date_fmt
            except Exception:
                continue

        now = [h for h in history if h.pop("_i") <= cur_i]
        if now:                                          # 현행 판까지의 마지막 글이 지금 시행 중인 조문이다
            now[-1]["type"] = "현행"
        history.reverse()
        return jsonify({"success": True, "law_name": law_name,
                        "art_no": art_no, "branch": branch, "history": history, "truncated": truncated, "older_cut": cut})
    except Exception as e:
        _log_exc()
        return jsonify({"error": _safe_err(e)}), _err_status(e)


# ── 관련 판례·자치법규(조례) 연계 ────────────────────────────────────────────
def _fmt_law_date(s: str) -> str:
    """YYYYMMDD → YYYY.MM.DD (그 외 형식은 그대로 반환)"""
    d = re.sub(r"\D", "", s or "")
    return re.sub(r"(\d{4})(\d{2})(\d{2})", r"\1.\2.\3", d) if len(d) == 8 else (s or "").strip()


def _abs_law_url(link: str) -> str:
    """법제처 상세링크(상대경로 가능)를 절대 URL로 변환"""
    link = (link or "").strip()
    if not link:
        return ""
    if link.startswith("http"):
        return link
    if link.startswith("/"):
        return "https://www.law.go.kr" + link
    return "https://www.law.go.kr/" + link


def _search_root_items(data: dict, item_keys) -> list:
    """법제처 검색 JSON에서 결과 리스트 추출.
    루트 키(PrecSearch/OrdinSearch/LawSearch 등)와 항목 키가 타깃마다 달라
    최상위 dict 값들을 훑으며 item_keys 중 첫 매칭 리스트를 돌려준다."""
    if not isinstance(data, dict):
        return []
    for root_val in data.values():
        if isinstance(root_val, dict):
            for k in item_keys:
                v = root_val.get(k)
                if v:
                    return v if isinstance(v, list) else [v]
    return []


@app.route("/api/law/related")
def get_law_related():
    """법령명 기준 관련 판례·자치법규(조례) 연계 제안.
    법제처 통합검색 API의 판례(target=prec)·자치법규(target=ordin)를 병렬 조회한다."""
    law_name = request.args.get("name", "").strip()[:120]
    if not law_name:
        return jsonify({"error": "name 파라미터가 필요합니다"}), 400
    if _fanout_limited():                                # 법제처를 두 번 부른다 — 서버 OC 할당량을 지킨다
        return _too_many()
    display = str(_int_arg("display", 12, 1, 50))
    failed = []                                          # 조회 실패를 '0건'으로 CDN 에 굳히지 않는다(degraded 는 캐시하지 않음)

    def _do_prec():
        try:
            d = _law_get_json({"target": "prec", "query": law_name, "display": display},
                              timeout=(5, 12))
            out = []
            for it in _search_root_items(d, ("prec", "law")):
                if not isinstance(it, dict):
                    continue
                seq = (it.get("판례일련번호") or "").strip()
                out.append({
                    "title":     (it.get("사건명") or "").strip(),
                    "case_no":   (it.get("사건번호") or "").strip(),
                    "court":     (it.get("법원명") or "").strip(),
                    "date":      _fmt_law_date(it.get("선고일자")),
                    "case_type": (it.get("사건종류명") or "").strip(),
                    "id":        seq,
                    "url":       (f"https://www.law.go.kr/precInfoP.do?precSeq={seq}" if seq
                                  else _abs_law_url(it.get("판례상세링크"))),
                })
            return [o for o in out if o["title"]]
        except Exception as e:
            print(f"[related] prec 오류: {e}")
            failed.append("prec")
            return []

    def _do_ordin():
        try:
            d = _law_get_json({"target": "ordin", "query": law_name, "display": display},
                              timeout=(5, 12))
            out = []
            for it in _search_root_items(d, ("ordin", "law")):
                if not isinstance(it, dict):
                    continue
                nm = (it.get("자치법규명") or it.get("법령명한글") or "").strip()
                seq = (it.get("자치법규일련번호") or "").strip()
                out.append({
                    "name": nm,
                    "org":  (it.get("지자체기관명") or it.get("소관부처명") or "").strip(),
                    "kind": (it.get("자치법규종류") or "").strip(),
                    "date": _fmt_law_date(it.get("공포일자") or it.get("발령일자")),
                    "id":   seq,
                    "url":  (f"https://www.law.go.kr/ordinInfoP.do?ordinSeq={seq}" if seq
                             else _abs_law_url(it.get("자치법규상세링크"))),
                })
            return [o for o in out if o["name"]]
        except Exception as e:
            print(f"[related] ordin 오류: {e}")
            failed.append("ordin")
            return []

    try:
        with _cf.ThreadPoolExecutor(max_workers=2) as ex:
            f_prec = ex.submit(_do_prec)
            f_ord  = ex.submit(_do_ordin)
            precedents = f_prec.result()
            ordinances = f_ord.result()
        print(f"[related] '{law_name}' 판례={len(precedents)} 자치법규={len(ordinances)}")
        return jsonify({
            **({"degraded": True} if failed else {}),
            "success":     True,
            "law_name":    law_name,
            "precedents":  precedents,
            "ordinances":  ordinances,
            "prec_count":  len(precedents),
            "ordin_count": len(ordinances),
        })
    except Exception as e:
        _log_exc()
        return jsonify({"error": _safe_err(e)}), _err_status(e)


# ── 사규(내규) MCP 연동(선택) ─────────────────────────────────────────────────
# 내규의 정본은 저장소 regulations/ 이다. ALIO 공개 내부규정을 매주 동기화(.github/workflows/
# alio-sync.yml)해 갱신하며, 검색·전문 열람·AI 질문의 내규 근거는 이 본문으로 처리한다.
# 외부 사규 MCP 서버(Streamable HTTP)는 환경변수로 주소를 줄 때만 함께 쓴다(기본 사용 안 함).
# 예전 기본 주소(tech-transfer-platform…/mcp)는 2026-11 내려가 404 — 매 검색마다 실패한 연결로
# 약 0.4초가 더 걸렸다.
SAGYU_MCP_URL = os.environ.get("SAGYU_MCP_URL", "").strip()

# ── 내규 원본 PDF(Supabase Storage 등) ───────────────────────────────────────
# 원본 HWP/HWPX를 PDF로 변환해 올린 스토리지의 공개 URL 접두사.
#   예) https://xxxx.supabase.co/storage/v1/object/public/regulations/pdf
REG_PDF_BASE_URL = os.environ.get("REG_PDF_BASE_URL", "").strip().rstrip("/")
_REG_MANIFEST: list | None = None


def _load_reg_manifest() -> list:
    """규정명 → 원본 PDF 매핑(regulations_manifest.json). 없으면 빈 목록."""
    global _REG_MANIFEST
    if _REG_MANIFEST is not None:
        return _REG_MANIFEST
    try:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "regulations_manifest.json")
        with open(p, encoding="utf-8") as f:
            _REG_MANIFEST = json.load(f)
    except Exception as e:
        print(f"[reg-manifest] 로드 실패: {e}")
        _REG_MANIFEST = []
    return _REG_MANIFEST

# ── 서식(별표·별지) 라이브러리 — reg_attach(원본 HTML 의 별표·별지 머리·제목)로 만든 목록(캐시) ──
_REG_FORMS_CACHE = {"key": None, "items": []}


def _reg_forms_index() -> list:
    """번들 규정의 별표·별지 목록 — 각 항목: {reg, slug, category, kind, no, ref, label, title, basis, html, pdf}.
    ref 는 그 서식을 여는 검색어에 넣는 말(번호, 번호 없는 별표는 표 이름).
    삭제된 별표·별지는 뺀다. 업로드로 규정이 바뀌면(manifest 개정 표기·수) 다시 만든다."""
    man = _load_reg_manifest()
    # 규정마다 (슬러그, 개정 표기, 올린 시각) — 예전 '건수·글자 수 합'은 같은 길이로 다시 올리면 같은 키라 낡은 목록을 줬다
    key = tuple((m.get("slug", ""), m.get("revision", ""), m.get("uploaded_at", "")) for m in man)
    if _REG_FORMS_CACHE["key"] == key:
        return _REG_FORMS_CACHE["items"]
    out = []
    for rec in man:
        slug = (rec.get("slug") or "").strip()
        if not slug:
            continue
        reg = (rec.get("title") or "").strip()
        for kd in ("별표", "별지"):
            for it in _att_live(_att_items(rec, kd)):    # 웹 별표 카드·커넥터와 같은 목록(삭제된 것은 뺀다)
                out.append({"reg": reg, "slug": slug, "category": rec.get("category", ""),
                            "kind": kd, "no": it["no"], "ref": it.get("ref") or it["no"], "label": it["label"], "title": it["title"],
                            "basis": it["basis"], "html": rec.get("html", ""), "pdf": rec.get("pdf", "")})
    _REG_FORMS_CACHE.update(key=key, items=out)
    return out


_FORM_GENERIC = {"서식", "양식", "서류", "별지", "별표", "찾기", "보기"}
# '신청서'·'확인서'·'대장'처럼 서식 이름에 붙는 말 — 이 말이 있으면 서식을 찾는 검색으로 본다
_FORM_SUFFIX = re.compile(r"(서식|양식|[가-힣]*(?:신청|확인|동의|서약|신고|계획|보고|명령|청구|계약|지원|요청|의뢰|추천|증명|명세|통지|결과|복명|사직|승인|협조|위임|이행|각|의견|합의|청렴|보안)서|대장|일지|점검표|평가표|조서|명부)$")


def _match_forms(keyword: str, kinds=("별지", "별표"), all_in_name: bool = False) -> list:
    """서식 이름으로 찾기 — 낱말이 서식 이름(또는 규정명·본문)에 모두 있어야 하고, 이름에 하나 이상 있어야 한다.
    '신청서' 같은 낱말은 끝 글자를 뗀 '신청'으로도 맞춘다('연차저축 동의(신청)서'). 관련도 순 항목 목록."""
    toks = [_norm_key(t) for t in re.split(r"\s+", str(keyword or "")) if t.strip()]
    toks = [t for t in toks if t not in _FORM_GENERIC] or toks
    if not toks:
        return []
    inn = lambda t, name: t in name or (len(t) >= 3 and t[:-1] in name)
    body_of = None
    hits = []
    for it in _reg_forms_index():
        if it["kind"] not in kinds:
            continue
        name = _norm_key(it["title"])
        nh = sum(1 for t in toks if inn(t, name))
        if not nh or (all_in_name and nh < len(toks)):
            continue
        regn = _norm_key(it["reg"])
        if nh < len(toks):
            if body_of is None:
                import reg_attach
                body_of = lambda x: _norm_key(((reg_attach.attachments(x["slug"])[x["kind"]].get(x["no"]) or {}).get("text") or "")[:3000])
            body = body_of(it)
            if not all(inn(t, name) or t in regn or t in body for t in toks):
                continue
        sc = 3 * nh + sum(1 for t in toks if t in regn) + (0.5 if it["kind"] == "별지" else 0) - len(name) / 200
        hits.append((nh, sc, it))
    hits.sort(key=lambda x: (-x[0], -x[1]))
    return [h[2] for h in hits]


def _match_forms_near(keyword: str, kinds=("별지",)) -> tuple:
    """이름으로 못 찾았을 때 — 같은 서식의 다른 이름으로('해외출장 서류' → '국외출장'). (찾은 말, 서식 목록)."""
    import reg_talk
    names = [_norm_key(it["title"]) for it in _reg_forms_index() if it["kind"] in kinds]
    for w in reg_talk.form_names(keyword, lambda t: any(_norm_key(t) in n for n in names)):
        got = _match_forms(w, kinds=kinds)
        if got:
            return w, got
    return "", []


def _form_name_hits(query: str, limit: int = 6) -> list:
    """검색창에 서식 이름을 넣었을 때('휴직신청서', '연차저축 신청서', '출장 서식') 맞는 별지 서식 후보."""
    q = re.sub(r"\s+", " ", str(query or "")).strip()
    if not q or len(q) > 40 or not any(_FORM_SUFFIX.search(t) for t in q.split(" ")):
        return []
    got = _match_forms(q, kinds=("별지",), all_in_name=True)
    if not got:                                    # '휴직신청서' → '휴직'과 '신청서'가 이름에 함께 든 서식('… 육아휴직 신청서')
        m = re.match(r"^([가-힣A-Za-z0-9]{2,})(신청서|신고서|확인서|동의서|보고서|서약서|계획서|요청서|통보서|통지서|명세서|의뢰서)$", _norm_key(q))
        got = [it for it in _reg_forms_index() if it["kind"] == "별지" and m.group(1) in _norm_key(it["title"])
               and m.group(2) in _norm_key(it["title"])] if m else []
    got = got or _match_forms_near(q)[1]
    return [{k: it[k] for k in ("reg", "kind", "no", "ref", "label", "title", "basis", "category")} for it in got[:limit]]


@app.route("/api/internal/forms")
def internal_forms():
    """서식(별표·별지) 라이브러리 — 번들 규정의 별표·별지 목록. q 가 있으면 서식 이름 낱말로 찾는다."""
    try:
        q = (request.args.get("q") or "").strip()[:100]
        forms = _match_forms(q) if q else _reg_forms_index()
        said = ""
        if q and not forms:                        # 이름이 없으면 같은 서식의 다른 이름으로
            said, forms = _match_forms_near(q, ("별지", "별표"))
        return jsonify({"success": True, "count": len(forms), "forms": forms, **({"said": said} if said else {})})
    except Exception as e:
        return jsonify({"success": False, "error": f"서식 목록 조회 실패: {_safe_err(e)}"})


def _norm_key(s: str) -> str:
    return re.sub(r"\s+", "", (s or "")).lower()


def _save_reg_manifest(man: list) -> None:
    """manifest 저장 — 기존 파일과 같은 포맷(indent=1)으로 써서 diff 를 최소화한다."""
    tmp = REG_MANIFEST_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, REG_MANIFEST_PATH)
    _REG_BODY_CACHE.clear()              # 규정 파일이 바뀌었을 수 있다 — 본문 캐시(검색 발췌)를 비운다
    global _ASK_CHUNKS                   # 질의응답 조각·별표·건수 캐시도 옛 판을 붙들지 않게(글자 수가 같은 개정은 키가 안 바뀐다)
    _ASK_CHUNKS = None
    _ASK_DF.clear()
    _ANNEX_CACHE.clear()
    _INT_COMPACT_CNT.clear()
    _QUERY_CORPUS.clear()
    _QUERY_CORPUS["tokens"] = None


_REG_QUOTE_RE = re.compile(r"[「」『』《》〈〉\"'“”‘’`]")
# 가운뎃점 모양 — 한글 입력기·HWP 의 'ㆍ'(U+318D 아래아)·'․'(U+2024)도. NFKC 가 'ㆍ'를 U+119E 로, '․'를 '.'로
# 바꾸므로 NFKC 앞에서 '·'로 맞춘다(내규 원문에 '임․직원'처럼 흔히 쓰임).
_REG_DOT_RE = re.compile(r"[\u318d\u119e\u2024\u2027\u30fb\uff65\u2219\u22c5\u2022]")   # ㆍ ᆞ ․ ‧ ・ ･ ∙ ⋅ •


def _reg_key(s: str) -> str:
    """규정명 비교용 열쇠 — 띄어쓰기·대소문자·전각/반각('R＆D'='R&D')·따옴표(「」)·가운뎃점 모양을 무시한다."""
    import unicodedata as _ud
    s = _ud.normalize("NFKC", _REG_DOT_RE.sub("·", str(s or "")))
    s = _REG_DOT_RE.sub("·", _REG_QUOTE_RE.sub("", s))
    return re.sub(r"\s+", "", s).lower()


def _find_reg_exact(name: str) -> dict | None:
    """규정명 '정확 일치'만 반환(공백·대소문자·전각/반각·「」 무시). 유사명 매칭을 하지 않는다."""
    man = _load_reg_manifest()
    key = _reg_key(name)
    if not man or not key:
        return None
    for m in man:
        if _reg_key(m.get("title", "")) == key:
            return m
    return None


# 규정 종류를 나타내는 끝말 — '복무세칙'(복무 + 세칙), '여비규칙'(여비 + 규칙)처럼 줄여 부를 때 떼어 본다
_REG_KIND_TAIL = re.compile(r"(시행세칙|시행규칙|시행지침|운영규칙|운영지침|운영규정|관리규칙|관리지침|세칙|규칙|규정|지침|요령|기준)$")
# 규정명 뒤에 덧붙인 말이 '다른 규정'을 가리키는지('복무규정 세칙' → 복무규정 시행세칙)
_REG_KIND_LEFT = re.compile(r"(?:시행)?(?:세칙|규칙|지침|요령)|시행")
# 끝말을 바꿔 부를 때 줄기와 끝말 사이에 빠져도 뜻이 같은 말 — '복무세칙' = 복무[규정 시행]세칙,
# '이사회 규정' = 이사회 [운영]규정, '공용차량 규칙' = 공용차량[관리]규칙. 다른 낱말이 끼면 다른 규정이다
# ('감사규칙' ↔ 감사[자문위원회 운영]규칙, '직원규칙' ↔ 직원[창업]규칙).
_REG_KIND_MID = re.compile(r"(?:규정|규칙|시행|운영|운용|관리|(?:등)?에관한)*")
# 규정 이름의 끝말 — 낱말 중간부터 적은 이름('차량관리규칙', '진흥원 정관')이 이름 끝까지 적었는지
_REG_END_WORD = re.compile(r"(?:규정|규칙|세칙|지침|요령|기준|정관|강령)$")
# 덧붙인 말에서 뺄 것 — 조문·별표·별지 번호와 '의'·'및'(조문 지정은 규정 이름이 아니다)
_REG_LEFT_NOISE = re.compile(r"제?\d+조(?:의\d+)?|별[표지](?:제)?\d*(?:[-의]\d+)?호?(?:서식)?|\d+|및|의")


# 기관이 규정명에 붙인 분류 번호 — “302. 직제규정”·“인사규정(3100)”. 사람은 번호 없이 부른다(reg_agent._nk 와 같은 규칙)
_REG_NO_HEAD = re.compile(r"^\s*\d{1,4}(?:-\d{1,3})?\.\s*(?=[가-힣])")
_REG_NO_TAIL = re.compile(r"\s*[(（]\s*\d{3,5}(?:-\d{1,3})?\s*[)）]\s*$")


def _reg_plain(title: str) -> str:
    return _REG_NO_TAIL.sub("", _REG_NO_HEAD.sub("", str(title or ""))).strip()


def _reg_word_start(title: str, key: str) -> bool:
    """key 가 제목의 맨 앞이나 낱말 첫머리에서 시작하는지('청원경찰' ↔ '청원경찰 근무규칙' 예, '출장' ↔ '공무국외출장' 아니오)."""
    words = str(title or "").split()
    return any(_reg_key(" ".join(words[i:])).startswith(key) for i in range(len(words)))


def _reg_similar(name: str, first: list = (), limit: int = 8) -> list:
    """못 찾았을 때 알려 줄 비슷한 이름(제목 목록). first 를 맨 앞에 둔다."""
    man = _load_reg_manifest()
    key = _reg_key(name)
    out = list(first)
    out += [x["title"] for x in _name_match_regs(name, limit)]
    stem = key                                     # 끝말을 떼어 낸 앞부분('여비규칙'·'여비규정 시행세칙' → '여비')
    while (mt := _REG_KIND_TAIL.search(stem)) and len(stem[:mt.start()]) >= 2:
        stem = stem[:mt.start()]
    out += [m["title"] for m in man if m.get("title") and _reg_word_start(m["title"], stem)]
    out += [m["title"] for m in man if m.get("title") and stem in _reg_key(m["title"])]
    toks = [_reg_key(t) for t in re.split(r"\s+", str(name or ""))]     # 낱말 일부라도 맞는 이름('세칙'·'규칙' 같은 끝말만은 빼고)
    toks = [t for t in toks if len(t) >= 2 and not _REG_KIND_TAIL.fullmatch(t) and not _REG_KIND_LEFT.fullmatch(t)]
    out += [m["title"] for m in man if m.get("title")
            and any(t in _reg_key(m["title"]) for t in toks)]
    seen, res = set(), []
    for t in out:
        if t and t not in seen:
            seen.add(t)
            res.append(t)
    return res[:limit]


def _resolve_reg(name: str) -> dict:
    """규정명 → {'reg': 항목|None, 'how': 'exact'|'fixed'|'ambiguous'|'none', 'cands': [제목…], 'others': [제목…]}.

    · exact: 이름이 맞음(띄어쓰기·전각/반각 무시)
    · fixed: 줄이거나 덧붙인 이름이 한 규정으로만 정해져 고쳐 찾음 — '복무규정 세칙'·'복무세칙' → 복무규정 시행세칙,
      '여비' → 여비규정(이름이 '여비'+'규정'인 것이 하나뿐; others 에 이름이 비슷한 다른 내규),
      '차량관리규칙' → 공용차량관리규칙(낱말 중간부터지만 끝말까지 적었고 그 규정에만 있음)
    · ambiguous: 후보가 여럿('안전관리규칙' → 전기안전관리규칙·연구실 안전관리규칙, '시행세칙' → 7개,
      '보안규칙' → 정보보안규칙·보안업무규칙) — cands
    · none: 못 찾음('여비규정 시행세칙'은 없는 규정 — 여비규정으로 바꾸지 않는다, '감사규칙'은 감사자문위원회
      운영규칙으로 가지 않는다, '출장'처럼 끝말 없는 낱말 중간 조각) — cands 는 비슷한 이름
    예전에는 포함 관계로 길이가 가장 비슷한 제목 하나를 골라 '복무규정 세칙'이 복무규정으로, '('가
    쌀(벼) 품종검정요령으로 조용히 연결됐다.
    """
    def out(how, reg=None, cands=(), others=()):
        return {"reg": reg, "how": how, "cands": list(cands), "others": list(others)}

    man = [m for m in _load_reg_manifest() if m.get("title")]
    key = _reg_key(name)
    if not man or not key:
        return out("none")
    tk = {id(m): _reg_key(m["title"]) for m in man}
    for m in man:                                  # 1) 정확 일치
        if tk[id(m)] == key:
            return out("exact", m)
    plain = {id(m): _reg_key(_reg_plain(m["title"])) for m in man}
    if any(plain[k] != tk[k] for k in tk):         # 번호를 붙이는 기관 — 번호를 뗀 이름으로 견준다('인사규정' = 인사규정(3100))
        key = _reg_key(_reg_plain(name)) or key
        same = [m for m in man if plain[id(m)] == key]
        if len(same) == 1:
            return out("exact", same[0])
        if same:
            return out("ambiguous", cands=[m["title"] for m in same])
        tk = {k: v or tk[k] for k, v in plain.items()}
    if len(re.findall(r"[가-힣A-Za-z0-9]", key)) < 2:
        return out("none")                         # '(' 같은 기호만으로는 찾지 않는다
    titles = lambda ms: [m["title"] for m in ms]

    # 2) 입력 안에 규정명이 통째로 들어 있음('복무규정 세칙', '「여비규정」 전문')
    inner = [m for m in man if tk[id(m)] in key]
    if inner:
        best = max(inner, key=lambda m: len(tk[id(m)]))
        bk = tk[id(best)]
        ties = [m for m in inner if m is not best and len(tk[id(m)]) == len(bk)]
        if ties:
            return out("ambiguous", cands=titles([best] + ties))
        left = _REG_LEFT_NOISE.sub("", key.replace(bk, "", 1))
        if left and _REG_KIND_LEFT.fullmatch(left):  # 남은 말이 '세칙·시행·규칙·지침' → 그 말이 들어간 다른 규정
            sib = [m for m in man if m is not best and bk in tk[id(m)] and left in tk[id(m)]]
            if len(sib) == 1:
                return out("fixed", sib[0])
            if sib:
                return out("ambiguous", cands=titles(sib))
            return out("none", cands=_reg_similar(name, [best["title"]]))
        return out("fixed", best)

    def swapped(stem, kind, loose=True):
        """'줄기 + (빠진 말) + 끝말'인 규정 — loose 면 빠진 말이 무엇이든, 아니면 _REG_KIND_MID 만."""
        return [m for m in man if tk[id(m)].startswith(stem) and tk[id(m)].endswith(kind)
                and len(tk[id(m)]) > len(stem) + len(kind)
                and (loose or _REG_KIND_MID.fullmatch(tk[id(m)][len(stem):len(tk[id(m)]) - len(kind)]))]

    # 3) 입력이 규정명의 일부('여비', '안전관리규칙', '청원경찰')
    outer = [m for m in man if key in tk[id(m)]]
    if len(outer) == 1:
        if _reg_word_start(outer[0]["title"], key):
            return out("fixed", outer[0])
        # 낱말 중간부터 적었어도 이름 끝말까지 적었고(줄기 2자 이상) 그 규정에만 들어 있으면 고쳐 찾는다
        # ('차량관리규칙' → 공용차량관리규칙, '농업기술진흥원 정관'). 줄기로 시작하는 다른 규정이 있으면
        # 후보로 둘 다('보안규칙' → 정보보안규칙·보안업무규칙).
        em = _REG_END_WORD.search(key)
        if em and len(re.findall(r"[가-힣A-Za-z0-9]", key[:em.start()])) >= 2:
            alt = [m for m in swapped(key[:em.start()], em.group(0)) if m is not outer[0]]
            return out("ambiguous", cands=titles(outer + alt)) if alt else out("fixed", outer[0])
        return out("none", cands=titles(outer))    # 끝말 없는 낱말 중간 조각('출장' ↔ 공무국외출장) — 추측하지 않고 이름만 알림
    if outer:
        direct = [m for m in outer if tk[id(m)].startswith(key) and _REG_KIND_TAIL.fullmatch(tk[id(m)][len(key):])]
        if len(direct) == 1:                        # '여비' → 여비규정('여비'+'규정'), 여비업무 처리지침은 others
            return out("fixed", direct[0], others=[t for t in titles(outer) if t != direct[0]["title"]])
        outer.sort(key=lambda m: (not _reg_word_start(m["title"], key), len(tk[id(m)])))
        return out("ambiguous", cands=titles(outer))

    # 4) 끝말을 바꿔 부름 — 규정명이 '줄기 + (규정·시행·운영·관리 같은 말) + 끝말'일 때만
    #    ('복무세칙' → 복무[규정 시행]세칙, '이사회 규정' → 이사회 [운영]규정).
    #    다른 낱말이 끼는 규정은 고르지 않고 비슷한 이름으로 알린다 — '감사규칙'은 감사자문위원회 운영규칙이 아니라
    #    '없음 + 비슷한 이름: 감사규정 …'('여비규칙'과 같은 처리), '직원규칙'은 직원창업규칙이 아니다.
    mt = _REG_KIND_TAIL.search(key)
    stem = key[:mt.start()] if mt else ""
    if len(stem) >= 2:
        kind = mt.group(1)
        sib = [m for m in man if tk[id(m)].startswith(stem) and _REG_KIND_TAIL.fullmatch(tk[id(m)][len(stem):])]
        loose = swapped(stem, kind)
        c = [m for m in swapped(stem, kind, loose=False)        # '줄기+다른 끝말' 규정(감사규정)이 있으면 그 규정에서 나온 것만
             if not sib or any(m is s or tk[id(m)].startswith(tk[id(s)]) for s in sib)]
        if len(c) == 1 and len(loose) == 1:
            return out("fixed", c[0])
        if c:
            return out("ambiguous", cands=titles(c + [m for m in loose if m not in c]))
        return out("none", cands=_reg_similar(name, titles(sib + loose)))
    return out("none", cands=_reg_similar(name))


def _find_reg_original(name: str) -> dict | None:
    """규정명으로 원본 항목을 찾는다 — 정확 일치, 또는 줄이거나 덧붙인 이름이 한 규정으로만 정해질 때(_resolve_reg).
    후보가 여럿이거나 없는 규정이면 None(아무 규정이나 고르지 않는다)."""
    return _resolve_reg(name)["reg"]


# ══════════════════════════════════════════════════════════════════════════════
#  개정 내규 업로드 (HWPX·DOCX·HTML·TXT·PDF)
#    · 원본을 regulations/<슬러그>/ 에 보관하고 열람용 HTML 을 생성한다
#    · regulations_manifest.json 에 등록해 기존 내규 조회·전문 화면에서 바로 열린다
#    · 추출 본문(text.txt)은 내규 검색·전문 조회의 로컬 소스로 쓰인다
# ══════════════════════════════════════════════════════════════════════════════
import zipfile, io as _io, unicodedata
from datetime import datetime, timezone, timedelta

REG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "regulations")
REG_MANIFEST_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 "regulations_manifest.json")
def _is_bundled() -> bool:
    """지금 요청이 저장소(번들) 기관 것인가 — 기관 선택(naegyu_orgs)이면 주소 머리가 바뀐다."""
    return REG_URL_PREFIX == "/regulations"


REG_URL_PREFIX = "/regulations"      # 원문 페이지 주소 머리 — 기관 선택(naegyu_orgs)이면 /org-regs/<기관코드>
# 업로드 토큰(설정 시 업로드에 필수) — 공개 배포본에서 무단 업로드 방지
REG_UPLOAD_TOKEN = os.environ.get("REG_UPLOAD_TOKEN", "").strip()
REG_UPLOAD_MAX_MB = int(os.environ.get("REG_UPLOAD_MAX_MB", "40"))
REG_CATEGORIES = ["정관", "규정", "규칙", "세칙", "예규", "매뉴얼", "기타"]
_ALLOWED_EXT = {".hwpx", ".hwp", ".docx", ".pdf", ".html", ".htm", ".txt", ".md"}
_KST = timezone(timedelta(hours=9))

# 규정명 끝말 → 내규 체계상의 구분.
# 기관 내규는 정관 > 규정 > 규칙 > 세칙 > 예규 순이고,
# 지침·요령·기준·수칙·계획 등 하위 문서는 모두 예규로 묶는다.
_REG_CAT_SUFFIX = (
    ("정관", "정관"),
    ("규정", "규정"),
    ("규칙", "규칙"),
    ("세칙", "세칙"),
    ("예규", "예규"),
    ("지침", "예규"), ("요령", "예규"), ("기준", "예규"), ("수칙", "예규"),
    ("준칙", "예규"), ("규준", "예규"), ("요강", "예규"), ("계획", "예규"),
    ("매뉴얼", "매뉴얼"), ("편람", "매뉴얼"), ("가이드", "매뉴얼"),
    ("안내서", "매뉴얼"), ("핸드북", "매뉴얼"),
)


def _guess_reg_category(title: str) -> str:
    """규정명으로 구분을 추정. 판단이 서지 않으면 '기타'.

    정관은 기관당 1건뿐이므로 이름이 '정관'으로 끝날 때만 인정한다.
    (예전에는 업로드 폼의 첫 선택지가 정관이라 '보직관리기준'처럼
     끝말이 목록에 없는 규정이 그대로 정관으로 등록되는 사고가 있었다.)
    """
    t = re.sub(r"\s+", "", (title or ""))
    t = re.sub(r"[(（\[【].*$", "", t)          # 뒤에 붙은 (제정 …)·[별표] 등 제거
    for suf, cat in _REG_CAT_SUFFIX:
        if t.endswith(suf):
            return cat
    return "기타"


def _now_kst() -> str:
    return datetime.now(_KST).strftime("%Y-%m-%d %H:%M")


def _reg_slug(title: str) -> str:
    """규정명 → 디렉터리 슬러그. 기존 manifest 규칙(공백→_)을 따른다."""
    s = unicodedata.normalize("NFC", (title or "").strip())
    s = re.sub(r"[\\/:*?\"<>|]+", "", s)          # 경로·윈도우 금지문자 제거
    s = re.sub(r"\s+", "_", s).strip("._")
    return s[:120]


def _slug_owner(man: list, slug: str, title: str) -> str:
    """이 슬러그(폴더)를 '다른' 규정명이 이미 쓰고 있으면 그 규정명, 아니면 ''.
    '감사 규정'과 '감사_규정'은 폴더가 같아(감사_규정) 나중 것이 앞 것을 덮어쓰고, 되돌리면 폴더째 지워진다."""
    key = _norm_key(title)
    for m in man or []:
        if (m.get("slug") or "") == slug and _norm_key(m.get("title") or "") != key:
            return m.get("title") or slug
    return ""


def _slug_conflict_resp(other: str, title: str):
    return jsonify({"error": f"「{title}」의 저장 폴더 이름이 이미 등록된 「{other}」와 같습니다. "
                             "규정명이 맞는지 확인하고, 다른 규정이면 이름을 조금 바꿔(띄어쓰기·밑줄 말고 글자로) 올려 주세요.",
                    "conflict": other}), 409


class _SlugConflict(Exception):
    def __init__(self, other: str):
        super().__init__(other)
        self.other = other


def _reg_writable() -> bool:
    """regulations/ 에 실제로 쓸 수 있는지(Vercel 등 읽기전용 FS 판별)."""
    try:
        os.makedirs(REG_DIR, exist_ok=True)
        probe = os.path.join(REG_DIR, ".write_probe")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
        return os.access(REG_MANIFEST_PATH, os.W_OK) or not os.path.exists(REG_MANIFEST_PATH)
    except Exception:
        return False


# ── 문서 → 블록(단락·표) 추출 ────────────────────────────────────────────────
def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _xml_blocks(root: ET.Element, para_tag: str, table_tag: str,
                row_tag: str, cell_tag: str, text_tags: set,
                break_tags: set) -> list:
    """
    OWPML(HWPX)·OOXML(DOCX) 공통 블록 추출.
    표는 단락 안에 중첩되어 나타나므로(HWPX: p > run > tbl) 표를 만나면
    앞까지의 텍스트를 단락으로 끊고 표 블록을 따로 만든다 — 표가 줄글로 풀리지 않게.
    """
    blocks = []
    buf = []

    def flush():
        txt = re.sub(r"[ \t]+", " ", "".join(buf)).strip()
        buf.clear()
        if not txt:
            blocks.append({"type": "p", "text": ""})
            return
        for line in txt.split("\n"):
            blocks.append({"type": "p", "text": line.strip()})

    def cell_text(tc: ET.Element) -> str:
        parts = []
        for el in tc.iter():
            t = _local(el.tag)
            if t in text_tags:
                parts.append(el.text or "")
            elif t == para_tag and parts:
                parts.append(" ")
        return re.sub(r"\s+", " ", "".join(parts)).strip()

    def cell_span(tc: ET.Element):
        """셀 병합 정보(colspan, rowspan). HWPX는 hp:cellSpan, DOCX는 gridSpan/vMerge."""
        cs = rs = 1
        for sub in tc.iter():
            n = _local(sub.tag)
            if n == "cellSpan":                      # HWPX
                cs = int(sub.get("colSpan") or 1)
                rs = int(sub.get("rowSpan") or 1)
            elif n == "gridSpan":                    # DOCX
                try:
                    cs = int(list(sub.attrib.values())[0])
                except (ValueError, IndexError):
                    pass
        return max(cs, 1), max(rs, 1)

    def table_block(tbl: ET.Element):
        rows = []
        for tr in tbl.iter():
            if _local(tr.tag) != row_tag:
                continue
            cells = []
            for tc in tr:
                if _local(tc.tag) != cell_tag:
                    continue
                cs, rs = cell_span(tc)
                cells.append({"t": cell_text(tc), "cs": cs, "rs": rs})
            if cells:
                rows.append(cells)
        _merge_char_cells(rows)      # 세로쓰기로 글자마다 쪼개진 셀 복원
        while rows and not any(c["t"] for c in rows[0]):   # 앞뒤 빈 행 제거
            rows.pop(0)
        while rows and not any(c["t"] for c in rows[-1]):
            rows.pop()
        if not rows:
            return None
        # 1열 표는 제목·안내 박스로 쓰인 레이아웃 표 → 표 대신 단락으로
        if max(sum(c["cs"] for c in r) for r in rows) <= 1:
            for r in rows:
                blocks.append({"type": "p", "text": (r[0]["t"] if r else "").strip()})
            return None
        return {"type": "table", "rows": rows}

    def walk(node, in_para: bool):
        for child in list(node):
            tag = _local(child.tag)
            if tag == table_tag:
                flush()                       # 표 앞 텍스트를 단락으로 마무리
                tb = table_block(child)
                if tb:
                    blocks.append(tb)
                continue
            if tag == para_tag and not in_para:
                buf.clear()
                walk(child, True)
                flush()
                continue
            if tag in text_tags:
                buf.append(child.text or "")
                continue
            if tag in break_tags:
                buf.append("\n")
                continue
            walk(child, in_para)

    walk(root, False)
    if buf:
        flush()
    return blocks


# 업로드 zip(HWPX/DOCX) 압축 해제 폭탄(zip bomb) 방어용 상한
_ZIP_ENTRY_MAX = 80 * 1024 * 1024     # 단일 항목 최대 80MB(압축 해제 기준)
_ZIP_TOTAL_MAX = 200 * 1024 * 1024    # 누적 읽기 최대 200MB


class _ZipBudget:
    """zip 항목의 압축 해제 크기를 검사하며 안전하게 읽는 헬퍼."""
    def __init__(self, z):
        self.z = z
        self.total = 0

    def read(self, name: str) -> bytes:
        try:
            size = self.z.getinfo(name).file_size
        except KeyError:
            size = 0
        if size > _ZIP_ENTRY_MAX:
            raise ValueError("압축 해제 크기 제한 초과")
        if self.total + size > _ZIP_TOTAL_MAX:
            raise ValueError("압축 해제 크기 제한 초과")
        data = self.z.read(name)
        self.total += len(data)
        if self.total > _ZIP_TOTAL_MAX:
            raise ValueError("압축 해제 크기 제한 초과")
        return data


def _hwpx_blocks(raw: bytes) -> list:
    """HWPX(한/글 OWPML, zip) 본문 추출."""
    blocks = []
    with zipfile.ZipFile(_io.BytesIO(raw)) as z:
        budget = _ZipBudget(z)
        names = [n for n in z.namelist()
                 if re.match(r"Contents/section\d+\.xml$", n, re.I)]
        names.sort(key=lambda n: int(re.search(r"(\d+)", n).group(1)))
        if not names:
            raise ValueError("HWPX 본문(Contents/section*.xml)을 찾을 수 없습니다.")
        for n in names:
            root = _xml_fromstring(budget.read(n))
            blocks += _xml_blocks(root, "p", "tbl", "tr", "tc",
                                  {"t"}, {"lineBreak"})
    return blocks


def _docx_blocks(raw: bytes) -> list:
    """DOCX(OOXML) 본문 추출."""
    with zipfile.ZipFile(_io.BytesIO(raw)) as z:
        budget = _ZipBudget(z)
        root = _xml_fromstring(budget.read("word/document.xml"))
    return _xml_blocks(root, "p", "tbl", "tr", "tc", {"t"}, {"br", "cr"})


def _text_blocks(text: str) -> list:
    return [{"type": "p", "text": l.rstrip()} for l in text.replace("\r\n", "\n").split("\n")]


_SCRIPT_RE = re.compile(
    r"<\s*(script|iframe|object|embed|applet|style)\b.*?<\s*/\s*\1\s*>",
    re.I | re.S)
_SCRIPT_OPEN_RE = re.compile(
    r"<\s*/?\s*(script|iframe|object|embed|applet|link|meta|base)\b[^>]*>", re.I)
_ON_ATTR_RE = re.compile(r"\son[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I)
# srcdoc/formaction 은 스크립트 실행 경로가 되므로 속성째 제거
_DANGER_ATTR_RE = re.compile(
    r"\s(srcdoc|formaction)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I)
_JS_URL_RE = re.compile(
    r"(href|src)\s*=\s*(\"|')\s*(?:javascript|data|vbscript):[^\"']*(\2)", re.I)


def _sanitize_html(html: str) -> str:
    """업로드된 HTML에서 스크립트·이벤트 핸들러 제거(같은 출처에서 서빙되므로 필수).

    이는 심층 방어(defense-in-depth)일 뿐, 실제 신뢰 경계는 업로드 토큰이다.
    <table>/<tr>/<td>/<span>/<p>/<div>/style="..." 등 규정 서식에 필요한 요소는
    의도적으로 보존한다.
    """
    out = _SCRIPT_RE.sub("", html)
    out = _SCRIPT_OPEN_RE.sub("", out)
    out = _ON_ATTR_RE.sub("", out)
    out = _DANGER_ATTR_RE.sub("", out)
    out = _JS_URL_RE.sub(r"\1=\2#\2", out)
    return out


_ONE_HANGUL = re.compile(r"^[가-힣]$")


def _merge_char_cells(rows: list) -> list:
    """세로쓰기 라벨이 글자마다 별도 셀로 쪼개진 것을 한 셀로 합친다.

    한글 문서에서 '활 용 기' 같은 라벨은 칸을 나눠 글자를 하나씩 넣는 경우가 많다.
    그대로 두면 폭 좁은 빈 칸이 늘어서 표가 어수선해진다.
    합친 셀의 colspan 을 합계로 유지해 열 정렬은 그대로 둔다.
    (숫자·기호는 실제 자료일 수 있으므로 한글 한 글자만 대상으로 한다)
    """
    for r in rows:
        out, i = [], 0
        while i < len(r):
            j = i
            while (j < len(r)
                   and _ONE_HANGUL.match((r[j]["t"] or "").strip())
                   and r[j]["rs"] == r[i]["rs"]):
                j += 1
            if j - i >= 2:
                out.append({"t": "".join((c["t"] or "").strip() for c in r[i:j]),
                            "cs": sum(c["cs"] for c in r[i:j]),
                            "rs": r[i]["rs"]})
                i = j
            else:
                out.append(r[i])
                i += 1
        r[:] = out
    return rows


def _blocks_to_text(blocks: list) -> str:
    lines = []
    for b in blocks:
        if b["type"] == "table":
            for row in b["rows"]:
                lines.append(" | ".join(c["t"] for c in row))
        else:
            lines.append(b.get("text", ""))
    # 3줄 이상 연속 공백 줄은 2줄로 압축
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _esc(s: str) -> str:
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


_ART_HEAD_RE = re.compile(r"^제\s*\d+\s*조(?:\s*의\s*\d+)?\s*(?:\(|$|\s)")
_CHAP_HEAD_RE = re.compile(r"^제\s*\d+\s*(?:편|장|절|관)\b")
_APX_HEAD_RE = re.compile(r"^\[?\s*(?:별표|별지|붙임|서식)")


def _table_html(rows: list) -> str:
    """병합(colspan/rowspan)을 반영해 표를 렌더. 첫 행이 머리글로 보일 때만 thead 사용."""
    def cells(row, tag):
        out = []
        for c in row:
            attr = ""
            if c["cs"] > 1:
                attr += f' colspan="{c["cs"]}"'
            if c["rs"] > 1:
                attr += f' rowspan="{c["rs"]}"'
            out.append(f'<{tag}{attr}>{_esc(c["t"])}</{tag}>')
        return "".join(out)

    if not rows:
        return ""
    # 머리글 판정: 첫 행이 모두 채워져 있고 짧으면 헤더로 본다.
    # (자료 행이 헤더로 올라가 열이 어긋나는 것을 막는다)
    first = rows[0]
    # 날짜·호수·순수 숫자가 있으면 머리글이 아니라 자료 행(예: 연혁 표의 '제정 2010.07.14 …')
    _data_like = re.compile(r"^\s*(?:\d{4}\s*[.\-]|제\s*[\d\-]+\s*호|[\d,]+)\s*\.?\s*$")
    is_head = (len(rows) > 1
               and all(c["t"].strip() for c in first)
               and all(len(c["t"]) <= 20 for c in first)
               and not any(c["rs"] > 1 for c in first)
               and not any(_data_like.match(c["t"]) for c in first))
    head = f"<thead><tr>{cells(first, 'th')}</tr></thead>" if is_head else ""
    body_rows = rows[1:] if is_head else rows
    tb = "".join(f"<tr>{cells(r, 'td')}</tr>" for r in body_rows)
    return f'<div class="tbl-wrap"><table>{head}<tbody>{tb}</tbody></table></div>'


def _blocks_to_view_html(title: str, meta: dict, blocks: list,
                         orig_name: str = "") -> str:
    """열람용 HTML 생성 — 조·장 제목을 구분해 기존 원본 뷰어와 동일하게 읽히도록."""
    body = []
    for b in blocks:
        if b["type"] == "table":
            body.append(_table_html(b["rows"]))
            continue
        t = (b.get("text") or "").strip()
        if not t:
            body.append('<p class="blank"></p>')
        elif _CHAP_HEAD_RE.match(t):
            body.append(f'<h2 class="chap">{_esc(t)}</h2>')
        elif _ART_HEAD_RE.match(t):
            body.append(f'<h3 class="art">{_esc(t)}</h3>')
        elif _APX_HEAD_RE.match(t):
            body.append(f'<h3 class="apx">{_esc(t)}</h3>')
        else:
            body.append(f"<p>{_esc(t)}</p>")

    metarows = "".join(
        f"<tr><th>{_esc(k)}</th><td>{_esc(v)}</td></tr>"
        for k, v in [("규정 구분", meta.get("category")),
                     ("개정 구분", meta.get("revision")),
                     ("시행일자", meta.get("effective_date")),
                     ("담당 부서", meta.get("department")),
                     ("원본 파일", orig_name),
                     ("업로드", meta.get("uploaded_at"))] if v)
    note = meta.get("note") or ""
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(title)}</title>
<style>
 :root{{--tx:#1a1d21;--mu:#5b6472;--bd:#e5e8ec;--g:#1D9E75;--gl:#eafaf3;}}
 body{{font-family:'Malgun Gothic','맑은 고딕',system-ui,sans-serif;color:var(--tx);
   line-height:1.85;max-width:900px;margin:0 auto;padding:28px 26px 60px;font-size:15px;}}
 h1{{font-size:22px;text-align:center;margin:0 0 6px;letter-spacing:2px;}}
 .sub{{text-align:center;color:var(--mu);font-size:13px;margin-bottom:18px;}}
 .meta{{border-collapse:collapse;margin:0 auto 26px;font-size:13px;min-width:60%;}}
 .meta th,.meta td{{border:1px solid var(--bd);padding:5px 12px;text-align:left;}}
 .meta th{{background:var(--gl);color:var(--g);white-space:nowrap;font-weight:700;}}
 .note{{background:#fffbeb;border:1px solid #f5d48a;border-radius:6px;padding:8px 12px;
   font-size:13px;margin-bottom:22px;white-space:pre-wrap;}}
 h2.chap{{font-size:17px;margin:32px 0 12px;padding-bottom:5px;
   border-bottom:1px solid var(--bd);}}
 h3.art{{font-size:15px;margin:22px 0 6px;color:#0f172a;}}
 h3.apx{{font-size:15px;margin:26px 0 8px;color:var(--g);}}
 p{{margin:0 0 4px;white-space:pre-wrap;word-break:keep-all;overflow-wrap:anywhere;}}
 p.blank{{height:8px;margin:0;}}
 .tbl-wrap{{overflow-x:auto;-webkit-overflow-scrolling:touch;margin:10px 0 18px;}}
 table{{border-collapse:collapse;font-size:12.5px;width:100%;table-layout:auto;}}
 th,td{{border:1px solid var(--bd);padding:5px 8px;vertical-align:top;
   word-break:keep-all;overflow-wrap:anywhere;line-height:1.55;}}
 thead th{{background:#f7f8fa;font-weight:700;text-align:center;}}
 /* 좁은 화면: 표를 원래 폭으로 두고 가로 스크롤(줄바꿈으로 뭉개지는 것 방지) */
 @media(max-width:820px){{ table{{width:auto;min-width:100%;}}
   th,td{{white-space:nowrap;}} }}
 @media print{{body{{padding:0;}}}}
</style></head><body>
<h1>{_esc(title)}</h1>
<div class="sub">{_esc(meta.get('revision') or '')}</div>
{f'<table class="meta">{metarows}</table>' if metarows else ''}
{f'<div class="note">{_esc(note)}</div>' if note else ''}
{chr(10).join(body)}
</body></html>"""


def _hwp_upgrade(filename: str, raw: bytes):
    """구형 HWP 면 HWPX 로 바꿔 (파일명, 바이트, 'hwp', 경고) 를, 아니면 그대로 돌려준다.
    변환기(hwp_convert)를 쓸 수 없으면 바꾸지 않는다. 업로드와 ALIO 반영이 함께 쓴다."""
    if os.path.splitext(filename or "")[1].lower() != ".hwp":
        return filename, raw, "", ""
    try:
        import hwp_convert as _hc
    except Exception:
        return filename, raw, "", ""
    if not _hc.available():
        return filename, raw, "", ""
    try:
        return _hc.hwpx_name(filename), _hc.hwp_to_hwpx(raw), "hwp", ""
    except Exception as e:
        print(f"[hwp2hwpx] {filename}: {e}")
        return filename, raw, "", f"HWP→HWPX 변환에 실패해 원본 그대로 등록했습니다({_safe_err(e)})."


def _convert_upload(filename: str, raw: bytes, title: str, meta: dict) -> dict:
    """업로드 파일 → {view_html, text, converted, warning}."""
    ext = os.path.splitext(filename)[1].lower()
    if ext in (".hwpx", ".docx", ".html", ".htm"):
        # 이 세 형식은 reg_import 의 변환기를 쓴다 — 글자 태그 안의 탭·줄바꿈 뒤 글, 표 안의 표, HTML 인코딩·엔티티를
        # 바르게 다룬다(이 파일의 옛 사본은 글이 빠지거나 안쪽 표가 겹쳐 들어갔다). 결과 형식·열람 HTML 은 같다.
        import reg_import
        return reg_import._convert_upload(filename, raw, title, meta)
    if ext in (".txt", ".md"):
        blocks = _text_blocks(_decode(raw))
    elif ext == ".pdf":
        # F08: /regulations/* 의 CSP(object-src/frame-src 'none')는 <embed>/<iframe>
        # 인라인 PDF 표시를 차단한다. 전체 내규의 스크립트 차단을 풀지 않고, 원본 PDF를
        # 새 탭 열기·다운로드 링크로 제공한다(최상위 탐색은 CSP 영향을 받지 않음).
        src = "original.pdf"
        html = (f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">'
                f'<meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<title>{_esc(title)}</title><style>'
                f'body{{margin:0;font-family:system-ui,"Malgun Gothic",sans-serif;background:#f6f7f9;color:#1f2937;}}'
                f'.wrap{{max-width:640px;margin:8vh auto;padding:28px;background:#fff;'
                f'border:1px solid #e5e7eb;border-radius:14px;text-align:center;}}'
                f'.ic{{font-size:44px}}h1{{font-size:18px;margin:10px 0 6px}}'
                f'p{{color:#6b7280;font-size:14px;line-height:1.6}}'
                f'.btns{{margin-top:18px;display:flex;gap:10px;justify-content:center;flex-wrap:wrap}}'
                f'a.btn{{display:inline-block;padding:11px 18px;border-radius:10px;'
                f'font-weight:700;text-decoration:none;font-size:14px}}'
                f'a.p{{background:#256ef4;color:#fff}}'
                f'a.s{{background:#eef2f7;color:#1f2937;border:1px solid #e5e7eb}}'
                f'</style></head><body><div class="wrap"><div class="ic">📄</div>'
                f'<h1>{_esc(title)}</h1>'
                f'<p>이 규정은 PDF 원본으로 등록되어 있습니다.<br>'
                f'아래 버튼으로 원문을 열람하거나 내려받을 수 있습니다.</p>'
                f'<div class="btns"><a class="btn p" href="{src}" target="_blank" rel="noopener">원본 PDF 열기</a>'
                f'<a class="btn s" href="{src}" download>다운로드</a></div>'
                f'<p style="margin-top:16px;font-size:12px">본문 검색이 필요하면 한/글에서 '
                f'HWPX 또는 DOCX로 저장해 다시 올려주세요.</p></div></body></html>')
        return {"view_html": html, "text": "", "converted": False,
                "warning": "PDF는 원본 열기·다운로드로 제공됩니다. 본문 검색이 필요하면 HWPX 또는 DOCX로 올려주세요."}
    elif ext == ".hwp":
        blocks = []
    else:
        raise ValueError(f"지원하지 않는 형식입니다: {ext}")

    if ext == ".hwp":
        html = _blocks_to_view_html(
            title, meta,
            [{"type": "p", "text": "이 규정은 구버전 HWP(바이너리) 형식으로 업로드되어 "
                                   "본문을 자동 변환하지 못했습니다."},
             {"type": "p", "text": "한/글에서 '다른 이름으로 저장 → HWPX'로 저장해 다시 올리면 "
                                   "본문까지 조회·검색됩니다. 원본 파일은 아래 링크로 내려받을 수 있습니다."}],
            orig_name=filename)
        return {"view_html": html, "text": "", "converted": False,
                "warning": "HWP(구버전)는 본문 자동 변환을 지원하지 않습니다. HWPX로 저장해 올리면 본문까지 검색됩니다."}

    text = _blocks_to_text(blocks)
    if not text:
        raise ValueError("본문 텍스트를 추출하지 못했습니다. 파일이 손상되었는지 확인해주세요.")
    return {"view_html": _blocks_to_view_html(title, meta, blocks, orig_name=filename),
            "text": text, "converted": True, "warning": ""}


# ── 업로드된 내규의 로컬 본문 (내규 검색·전문 조회에 사용) ────────────────────
def _local_reg_text(slug: str) -> str:
    try:
        p = os.path.join(REG_DIR, slug, "text.txt")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return f.read()
    except Exception as e:
        print(f"[reg-upload] 로컬 본문 읽기 실패({slug}): {e}")
    return ""


def _uploaded_regs() -> list:
    return [m for m in _load_reg_manifest() if m.get("uploaded_at") or m.get("history")]


def _item_title(it) -> str:
    """구조화 검색 항목에서 규정명 추출(키 이름이 여러 형태)."""
    if isinstance(it, dict):
        return str(it.get("title") or it.get("name")
                   or it.get("제목") or it.get("규정명") or "")
    return ""


def _merge_local_hits(resp: dict, local_hits: list) -> dict:
    """업로드된 내규 검색 결과를 MCP 응답에 병합(업로드분을 앞쪽에 노출)."""
    if not local_hits:
        return resp
    resp["local"] = local_hits
    resp["local_count"] = len(local_hits)
    st = resp.get("structured")
    if isinstance(st, list):
        titles = {_norm_key(h["title"]) for h in local_hits}
        rest = [it for it in st
                if _norm_key(str((it or {}).get("title") or (it or {}).get("name") or "")) not in titles]
        resp["structured"] = local_hits + rest
    elif not st:
        resp["structured"] = local_hits
    return resp


_UPLOAD_HIT_FULL = 60000                 # 이보다 긴 업로드 규정은 검색 결과에 발췌(20,000자)만 싣는다


def _local_reg_search(query: str, limit: int = 20) -> list:
    """업로드된 내규 본문에서 키워드 검색 → MCP 결과와 같은 형식의 항목 반환."""
    q = (query or "").strip()
    if not q:
        return []
    qL = q.lower()
    hits = []
    for m in _uploaded_regs():
        text = _local_reg_text(m.get("slug", ""))
        if not text:
            continue
        in_body = qL in text.lower()
        if in_body or qL in _norm_key(m.get("title", "")):
            # 아주 긴 규정만 발췌로 보낸다(전문 20건이면 응답이 수 MB) — 보통 길이는 화면이 부칙·같은 말 조문까지 고르게 전문
            hits.append({"title": m.get("title", ""), "content": text if len(text) <= _UPLOAD_HIT_FULL else (_best_excerpt(text, qL) if in_body else text[:20000]),
                         "source": "upload", "revision": m.get("revision", ""),
                         "category": m.get("category", "")})
        if len(hits) >= limit:
            break
    return hits


# ── 번들된 규정 HTML 본문 인덱스 ──────────────────────────────────────────────
# regulations/<slug>/index.html 은 123건 전체가 있으나(의미검색 인덱스의 원천),
# 키워드 검색·전문 열람은 그동안 text.txt(업로드분)나 외부 MCP 에만 의존했다.
# 아래 헬퍼로 번들 HTML 본문을 검색·열람에 활용해 MCP 하드의존을 없앤다.
#  slug -> (평문, 평문 소문자)
#  검색 한 번(_catalog_reg_hits)이 규정 123건의 본문을 모두 훑는다 — 본문 읽기와 함께 소문자본을
#  기억해 두지 않으면 요청마다 getmtime 246번과 123건 lower() 를 다시 했다(검색 1회 CPU 의 3/4).
#  본문은 프로세스에 한 번만 읽으면 되고(냉시 시작 첫 검색 0.8초), 규정이 바뀌는 것은
#  업로드·복원 뿐이다 — 그때 manifest(개정 표기·올린 시각)가 바뀌거나 _save_reg_manifest 가 비운다.
_REG_BODY_CACHE: dict = {}
_REG_BODY_SIG: dict = {"key": None}          # 본문을 읽었을 때의 manifest 지문


def _reg_body_sync() -> None:
    """manifest(규정 목록·개정 표기)가 바뀌었으면 본문 캐시를 비운다 — 요청마다 파일을 stat 하지 않는다."""
    key = tuple((m.get("slug", ""), m.get("revision", ""), m.get("uploaded_at", ""))
                for m in _load_reg_manifest())
    if _REG_BODY_SIG.get("key") != key:
        _REG_BODY_CACHE.clear()
        _REG_BODY_SIG["key"] = key


def _reg_body(slug: str) -> tuple:
    """(규정 본문 평문, 그 소문자본). 업로드분 text.txt 우선, 없으면 번들 index.html 에서 추출."""
    if not slug:
        return "", ""
    c = _REG_BODY_CACHE.get(slug)
    if c is not None:
        return c[0], c[1]
    body = ""
    try:
        tp = os.path.join(REG_DIR, slug, "text.txt")                 # 업로드분(text.txt)
        if os.path.exists(tp):
            with open(tp, encoding="utf-8") as f:
                body = f.read()
    except Exception as e:
        print(f"[reg-upload] 로컬 본문 읽기 실패({slug}): {e}")
    if not body:
        path = os.path.join(REG_DIR, slug, "index.html")
        try:
            import naegyu_chunks as reg_chunks                            # stdlib 만 사용(지연 임포트)
            with open(path, encoding="utf-8", errors="replace") as f:
                body = reg_chunks.html_to_text(f.read())
        except FileNotFoundError:
            body = ""
        except Exception as e:
            print(f"[reg] 본문 추출 실패({slug}): {e}")
            body = ""
    low = body.lower()
    _REG_BODY_CACHE[slug] = (body, low)
    return body, low


def _reg_body_text(slug: str) -> str:
    """규정 본문 평문. 업로드분 text.txt 우선, 없으면 번들 index.html 에서 추출."""
    return _reg_body(slug)[0]


# 조문 머리 '제72조(징계의 종류)' — 위치와 제목(괄호 안)
_EXC_ART_HEAD = re.compile(r"(?:^|\n)[ \t\u00a0\u3000]*제\s*\d+\s*조(?:의\s*\d+)?\s*[\(（]([^)）\n]{0,40})")


# 본문 조문이 끝나는 곳: 줄 머리의 첫 부칙 머리('부 칙 <날짜>') 또는 첫 '[별표'·'[별지' 머리.
# 부칙 안에 인용된 다른 내규 개정문의 '제N조(…)', 별지 계약서의 '제5조(임대차보증금)'는 이 규정의 조문이 아니다.
# (본문 중간의 '농촌진흥법 부칙<법률…>' 인용은 줄 머리가 아니라 걸리지 않는다)
_EXC_BODY_END = re.compile(
    r"(?:^|\n)[ \t\u00a0\u3000\ufeff]*(?:[\[【〔]?\s*부\s*칙\s*[\]】〕]?(?=[\s<〈(（＜]|$)|[\[<〔【［]\s*별\s*[표지])")


def _best_excerpt(body: str, qL: str, size: int = 20000) -> str:
    """긴 규정(20,000자 넘음)에서 화면에 보낼 발췌 구간을 고른다.
    기본은 예전과 같이 '첫 일치 4,000자 앞'부터 20,000자. 다만 그 구간에 제목에 검색어가 든 본문 조문
    머리가 하나도 없는데 뒤쪽에 있으면(인사규정 '징계' — 첫 일치는 제6조, 제72조(징계의 종류)~
    징계위원회 조문은 20,000자 밖) 그런 조문 머리를 가장 많이 담는 구간으로 옮긴다
    (점수 = 일치 수 + 제목 일치 조문 ×5, 같으면 앞 구간). 시작은 4,000자 안의 조문 머리로 당기고,
    본문 끝을 넘지 않게(늘 20,000자를 채우게) 맞춘다. 제목 일치 조문은 본문 조문(부칙·별표·별지 앞)만 센다."""
    if len(body) <= size:
        return body
    low = body.lower()
    first = low.find(qL) if qL else -1
    if first < 0:
        return body[:size]
    start = max(0, first - 4000)
    import bisect
    mend = _EXC_BODY_END.search(body)
    body_end = mend.start() if mend else len(body)
    heads = [(m.start(), m.end(), qL in (m.group(1) or "").lower()) for m in _EXC_ART_HEAD.finditer(body)]
    spans = [(a, b) for a, b, t in heads if t and a < body_end]
    titled = [a for a, _ in spans]
    if titled and not any(start <= a and b <= start + size for a, b in spans):
        hpos = [a for a, _, _ in heads]
        last = max(0, len(body) - size)
        pos, i = [], first
        while i >= 0 and len(pos) < 3000:
            pos.append(i)
            i = low.find(qL, i + 1)

        def snap(st: int) -> int:
            k = bisect.bisect_right(hpos, st) - 1
            return hpos[k] if k >= 0 and st - hpos[k] <= 4000 else st

        def score(st: int) -> int:
            en = st + size
            return (bisect.bisect_left(pos, en) - bisect.bisect_left(pos, st)
                    + 5 * (bisect.bisect_left(titled, en) - bisect.bisect_left(titled, st)))

        best = max(((score(st), -st) for st in {min(snap(max(0, h - 4000)), last) for h in titled}))
        start = -best[1]
    return ("…" if start > 0 else "") + body[start:start + size]


def _catalog_reg_hits(query: str, exclude_titles=None, limit: int = 12) -> list:
    """번들 규정 HTML 전체에서 키워드 검색. MCP 가 못 준(또는 없을 때의) 규정을
    보완하기 위한 용도. exclude_titles(정규화된 규정명 set)는 건너뛴다."""
    q = (query or "").strip()
    if not q:
        return []
    qL = q.lower()
    exclude = exclude_titles or set()
    title_hits, body_hits = [], []
    _reg_body_sync()
    for m in _load_reg_manifest():
        slug, title = m.get("slug", ""), m.get("title", "")
        if not slug or _norm_key(title) in exclude:
            continue
        name_match = qL in _norm_key(title) or qL in title.lower()
        if not name_match and len(body_hits) >= limit:
            continue                                # 본문 일치는 이미 충분 — 이름 일치만 더 찾는다
        body, body_low = _reg_body(slug)            # 소문자본까지 함께 캐시(요청마다 123건 lower() 하지 않게)
        if not body:
            continue
        if not name_match and (qL not in body_low or (qL in _ASK_INSIDE and not _ask_count(qL, body_low))):
            continue
        # F07: 본문 매칭이면 검색어가 든 곳을 발췌해 검색어가 반드시 포함되게 한다.
        # (기존 body[:20000]은 매칭이 20,000자 밖일 때 검색어가 빠진 앞부분만 반환)
        content = body[:20000] if name_match else _best_excerpt(body, qL)
        item = {"title": title, "content": content, "source": "local",
                "revision": m.get("revision", ""), "category": m.get("category", "")}
        (title_hits if name_match else body_hits).append(item)
        # 본문 일치만으로 상한을 채워 멈추면 목록 뒤쪽의 이름 일치 규정(예: '인사규정 시행세칙')이
        # 빠진다 → 이름 일치는 끝까지 모으고, 본문 일치는 상한까지만 모은다(본문은 캐시됨).
        if len(title_hits) >= limit:
            break
    return (title_hits + body_hits[:max(0, limit - len(title_hits))])[:limit]


def _local_only_search(query: str, local_hits: list, mcp_error: str = "") -> dict:
    """MCP 미설정/실패 시 번들 규정 본문만으로 검색 응답을 구성한다."""
    cat = _catalog_reg_hits(query, {_norm_key(h["title"]) for h in local_hits})
    resp = {"success": True, "query": query, "tool": "local-html",
            "text": "", "structured": local_hits + cat,
            "local_count": len(local_hits),
            "name_matches": _name_match_regs(query),
            "semantic": _semantic_for_search(query),
            "semantic_available": _semantic_available()}
    if mcp_error:
        resp["mcp_error"] = mcp_error
    return resp


REG_BACKUP_DIR = os.path.join(REG_DIR, ".backup")


def _backup_reg_dir(slug: str) -> str:
    """개정본으로 덮어쓰기 전 기존 규정 폴더를 보관한다(되돌리기용). 보관 경로명 반환."""
    src = os.path.join(REG_DIR, slug)
    if not os.path.isdir(src):
        return ""
    import shutil
    os.makedirs(REG_BACKUP_DIR, exist_ok=True)
    name = f"{slug}__{datetime.now(_KST).strftime('%Y%m%d-%H%M%S')}"
    dst = os.path.join(REG_BACKUP_DIR, name)
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst)
    return name


def _restore_reg_dir(slug: str, backup_name: str) -> bool:
    """보관해 둔 이전 규정 폴더를 되돌린다."""
    if not backup_name:
        return False
    src = os.path.join(REG_BACKUP_DIR, os.path.basename(backup_name))
    dst = os.path.join(REG_DIR, slug)
    if not os.path.isdir(src):
        return False
    import shutil
    shutil.rmtree(dst, ignore_errors=True)
    shutil.move(src, dst)
    return True


def _prev_text_rel(revision: str, replaced_at: str) -> str:
    """이전 판 본문 파일(규정 폴더 기준 상대 경로) — scripts/backfill_prev_text.py·alio_apply.py 와 같은 규칙."""
    r = re.sub(r"[^0-9A-Za-z가-힣]+", "_", str(revision or "")).strip("_")[:60] or "prev"
    d = re.sub(r"\D", "", str(replaced_at or ""))[:8]
    return f"prev/{r}{'-' + d if d else ''}.txt"


def _prev_versions(m: dict) -> list:
    """이전 판 본문이 남아 있는 개정 이력 — 화면의 '이전 판과 비교'용. [{i, revision, replaced_at}]"""
    out = []
    for i, h in enumerate((m or {}).get("history") or []):
        if isinstance(h, dict) and h.get("text") and h.get("revision"):
            out.append({"i": i, "revision": h.get("revision", ""), "replaced_at": h.get("replaced_at", "")})
    if not out and (m or {}).get("source") == "ALIO":
        # 범용 내규똑똑(ALIO 기관): 이전 판은 ALIO 상세 페이지의 예전 판 파일 — 비교는 /api/org/compare 가 받아 온다.
        # 목록(alio_prev)이 없는 예전 준비본은 있을지 모르니 비교를 열어 보게 한다(없으면 그때 알린다)
        av = m.get("alio_prev")
        if av is None:
            return [{"i": 0, "revision": "이전 판(ALIO)", "replaced_at": "", "alio": True}]
        import alio
        out = [{"i": i, "revision": alio.version_label((v or {}).get("fileName", "")) or f"{i + 1}번째 이전 판",
                "replaced_at": "", "alio": True} for i, v in enumerate(av if isinstance(av, list) else [])]
    return out


def _write_reg_files(slug: str, view_html: str, text: str,
                     orig_filename: str, raw: bytes) -> str:
    """regulations/<slug>/ 에 열람 HTML·본문·원본을 쓴다. 저장된 원본 파일명 반환."""
    d = os.path.join(REG_DIR, slug)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
        f.write(view_html)
    tp = os.path.join(d, "text.txt")
    if text:
        with open(tp, "w", encoding="utf-8") as f:
            f.write(text)
    elif os.path.exists(tp):                      # 본문을 못 뽑은 개정본 — 옛 판 본문이 검색·비교에 남지 않게
        os.remove(tp)
    ext = os.path.splitext(orig_filename)[1].lower()
    stored = ("original.pdf" if ext == ".pdf" else f"original{ext}")
    for nm in os.listdir(d):                      # 형식이 바뀐 개정이면 옛 원본을 치운다
        if nm.startswith("original.") and nm != stored:
            try:
                os.remove(os.path.join(d, nm))
            except OSError:
                pass
    with open(os.path.join(d, stored), "wb") as f:
        f.write(raw)
    return stored


def _upsert_manifest(entry: dict, backup_name: str = "", prev_text: str = "") -> dict:
    """
    manifest 에 등록/갱신. 같은 규정명이 있으면 개정판으로 교체하고
    이전 항목 전체를 이력에 남긴다(되돌리기로 복원 가능).
    """
    man = list(_load_reg_manifest())
    key = _norm_key(entry["title"])
    idx = next((i for i, m in enumerate(man)
                if _norm_key(m.get("title", "")) == key), -1)
    if idx >= 0:
        old = dict(man[idx])
        history = list(old.pop("history", None) or [])
        history.insert(0, {"revision": old.get("revision", ""),
                           "src": old.get("src", ""),
                           "replaced_at": entry.get("uploaded_at", ""),
                           "backup": backup_name,
                           "entry": old})
        if prev_text:
            history[0]["text"] = prev_text                    # 이전 판 본문(규정 폴더 기준) — '이전 판과 비교'

        entry = {**old, **entry, "history": history[:20]}
        man[idx] = entry
    else:
        man.append(entry)
    # 정렬하지 않는다 — 기존 항목 순서를 유지해 커밋 diff 를 최소화한다
    _save_reg_manifest(man)
    global _REG_MANIFEST
    _REG_MANIFEST = man
    return entry


def _upload_authorized() -> tuple[bool, str]:
    """업로드 허용 여부와 거부 사유를 반환한다.

    fail-closed 원칙: 업로드가 리포지토리에 그대로 커밋·배포되는 환경
    (_gh_enabled)에서 REG_UPLOAD_TOKEN 이 설정돼 있지 않으면 익명 업로드가
    저장소를 오염시킬 수 있으므로 거부한다. 토큰이 설정된 경우에는 일치해야
    한다. 로컬 쓰기 전용(비-GitHub) 개발 환경에서는 토큰 없이도 허용한다.
    """
    if not REG_UPLOAD_TOKEN:
        if _gh_enabled():
            return (False, "이 서버는 업로드가 리포지토리에 자동 커밋되므로 "
                           "REG_UPLOAD_TOKEN 설정이 필요합니다. 관리자에게 문의하세요.")
        # 토큰이 없으면 내 PC에서 직접 실행한 개발 서버(로컬 접속)일 때만 허용 — 그 밖의 배포는 차단
        local = (request.remote_addr or "") in ("127.0.0.1", "::1") and \
            not request.headers.get("X-Forwarded-For") and not os.environ.get("VERCEL")
        if local:
            return (True, "")
        return (False, "업로드 토큰(REG_UPLOAD_TOKEN)이 설정되지 않아 업로드·삭제를 막았습니다. 관리자에게 문의하세요.")
    import hmac
    # 무차별 대입 방지: 같은 IP 가 1분에 _AUTH_FAIL_PER_MIN 번 틀리면 그 1분 동안은 확인하지 않는다
    if _auth_fail_blocked():
        return (False, "업로드 토큰을 여러 번 틀렸습니다. 1분 뒤 다시 시도하세요.")
    tok = (request.form.get("token") or request.headers.get("X-Upload-Token") or "").strip()
    if tok and hmac.compare_digest(tok.encode(), REG_UPLOAD_TOKEN.encode()):
        return (True, "")
    _auth_fail_note()
    return (False, "업로드 토큰이 올바르지 않습니다.")


def _admin_view() -> bool:
    """진단·이력 API 에서 민감한 칸(올린 사람 이름·저장소 환경변수 이름)을 보여 줄지.

    업로드 토큰(X-Upload-Token 헤더)이 맞는 요청만 — 토큰을 두지 않은 개발 서버는 내 PC 직접 접속만.
    토큰 없이 부른 요청은 틀린 시도로 세지 않고(무차별 대입 상한에 걸리지 않게) 바로 가린다."""
    if REG_UPLOAD_TOKEN and not (request.headers.get("X-Upload-Token") or "").strip():
        return False
    return _upload_authorized()[0]


_SYSTEM_UPLOADERS = ("ALIO 자동 동기화",)          # 사람 이름이 아닌 올린 이(자동 동기화)는 그대로 보여 준다


def _uploader_label(who, admin: bool) -> str:
    who = str(who or "").strip()
    if admin or not who or who in _SYSTEM_UPLOADERS:
        return who
    return "관리자"


def _mask_uploader(m: dict, admin: bool) -> dict:
    """manifest 항목(이전 개정 history 포함)의 올린 사람 이름을 가린 사본."""
    if admin:
        return m
    out = dict(m)
    if "uploader" in out:
        out["uploader"] = _uploader_label(out["uploader"], False)
    if isinstance(out.get("history"), list):
        out["history"] = [dict(h, entry=_mask_uploader(h["entry"], False))
                          if isinstance(h, dict) and isinstance(h.get("entry"), dict) else h for h in out["history"]]
    return out


# ── GitHub 직접 커밋 (읽기전용 배포에서 업로드를 반영하는 경로) ────────────────
# 업로드 → 변환 → 리포지토리에 커밋 → Vercel 자동 배포.
# regulations/ 를 그대로 단일 출처로 유지하고, 개정 이력이 git 히스토리로 남는다.
def _env_clean(name: str, default: str = "") -> str:
    """환경변수 값 정리 — 붙여넣기 과정에서 딸려오는 따옴표·공백·개행을 털어낸다.

    Vercel 대시보드에 토큰을 붙여넣을 때 따옴표가 함께 들어가면 401 이 난다.
    """
    v = (os.environ.get(name, default) or "").strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        v = v[1:-1].strip()
    return v


GITHUB_TOKEN  = _env_clean("GITHUB_TOKEN")
GITHUB_REPO   = _env_clean("GITHUB_REPO").strip("/")               # 예: owner/repo
GITHUB_BRANCH = _env_clean("GITHUB_BRANCH", "main") or "main"
GITHUB_API    = _env_clean("GITHUB_API", "https://api.github.com").rstrip("/")
# GitHub 연결 점검 결과 캐시 — 업로드 화면에서 미리 알려주기 위한 용도
_GH_CHECK: dict = {"ts": 0.0, "ok": False, "error": ""}


def _gh_enabled() -> bool:
    return bool(GITHUB_TOKEN and GITHUB_REPO)


def _gh_headers() -> dict:
    return {"Authorization": f"Bearer {GITHUB_TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"}


def _gh_hint(status: int, detail: str, path: str = "") -> str:
    """GitHub 오류를 담당자가 바로 조치할 수 있는 안내로 바꾼다."""
    d = (detail or "").lower()
    if status == 401:
        return ("GITHUB_TOKEN 이 유효하지 않습니다(만료·폐기되었거나 값이 잘못 입력됨). "
                "GitHub → Settings → Developer settings 에서 토큰을 새로 발급한 뒤 "
                "Vercel 환경변수 GITHUB_TOKEN 을 교체하고 재배포하세요. "
                "값에 따옴표·공백·줄바꿈이 섞이지 않았는지도 확인해주세요.")
    if status == 403:
        if "rate limit" in d:
            return "GitHub API 호출 한도를 초과했습니다. 잠시 후 다시 시도하세요."
        return (f"토큰에 저장소({GITHUB_REPO}) 쓰기 권한이 없습니다. "
                "Fine-grained 토큰이면 해당 저장소를 Repository access 에 포함하고 "
                "Contents 권한을 Read and write 로 설정하세요.")
    if status == 404:
        return (f"저장소나 브랜치를 찾을 수 없습니다(GITHUB_REPO={GITHUB_REPO or '미설정'}, "
                f"GITHUB_BRANCH={GITHUB_BRANCH}). 값이 'owner/repo' 형식인지, "
                "브랜치 이름이 맞는지, 비공개 저장소라면 토큰 권한 범위에 포함됐는지 확인하세요.")
    if status == 409:
        return "다른 커밋과 충돌했습니다. 잠시 후 다시 시도하세요."
    if status == 422:
        return f"GitHub 가 요청을 거부했습니다: {detail}"
    return f"GitHub 오류({status}): {detail}"


def _gh(method: str, path: str, **kw):
    url = f"{GITHUB_API}/repos/{GITHUB_REPO}{path}"
    r = _SESSION.request(method, url, headers=_gh_headers(), timeout=30, **kw)
    if r.status_code >= 400:
        detail = ""
        try:
            detail = (r.json() or {}).get("message", "")
        except Exception:
            detail = (r.text or "")[:160]
        print(f"[gh] {method} {path} → {r.status_code} {detail}")
        err = RuntimeError(_gh_hint(r.status_code, detail, path))
        err.status = r.status_code            # 404(정상 미존재)와 그 외 오류 구분용
        raise err
    return r.json() if r.content else {}


def _gh_check(force: bool = False) -> dict:
    """토큰·저장소·브랜치가 실제로 쓸 수 있는 상태인지 확인(5분 캐시).

    업로드를 끝까지 진행한 뒤에야 401 을 만나는 일이 없도록 화면에서 미리 알린다.
    """
    if not _gh_enabled():
        return {"ok": False, "error": ""}
    if not force and time.time() - _GH_CHECK["ts"] < 300:
        return {"ok": _GH_CHECK["ok"], "error": _GH_CHECK["error"]}
    try:
        _gh("GET", f"/git/ref/heads/{GITHUB_BRANCH}")
        _GH_CHECK.update({"ts": time.time(), "ok": True, "error": ""})
    except Exception as e:
        _GH_CHECK.update({"ts": time.time(), "ok": False, "error": str(e)})
    return {"ok": _GH_CHECK["ok"], "error": _GH_CHECK["error"]}


def _gh_blob(content) -> str:
    if isinstance(content, str):
        content = content.encode("utf-8")
    return _gh("POST", "/git/blobs",
               json={"content": base64.b64encode(content).decode("ascii"),
                     "encoding": "base64"})["sha"]


_GH_COMMIT_TRIES = 3


def _gh_commit_files(files: dict, message: str, deletes=None, manifest_fn=None):
    """여러 파일을 한 커밋으로 반영. files={경로: bytes|str}, deletes=[경로].

    Git Data API(blob→tree→commit→ref)로 원자적으로 커밋한다.
    Contents API를 파일마다 호출하면 커밋이 쪼개지고 중간 실패 시 상태가 깨진다.
    manifest_fn(man) → 새 manifest: 커밋의 부모(head)에 있는 manifest 를 '그 자리에서' 읽어 바꾼다.
    미리 읽어 둔 manifest 로 커밋하면 그 사이 다른 업로드·되돌리기가 넣은 변경을 덮어썼다.
    head 가 그 사이 움직여 ref 갱신이 거절(fast-forward 아님)되면 새 head 에서 다시 적용한다.
    """
    static = []
    for path, content in (files or {}).items():
        static.append({"path": path, "mode": "100644", "type": "blob", "sha": _gh_blob(content)})
    for path in (deletes or []):
        static.append({"path": path, "mode": "100644", "type": "blob", "sha": None})
    if not static and manifest_fn is None:
        raise RuntimeError("커밋할 파일이 없습니다.")

    for attempt in range(_GH_COMMIT_TRIES):
        ref = _gh("GET", f"/git/ref/heads/{GITHUB_BRANCH}")
        head_sha = ref["object"]["sha"]
        base_tree = _gh("GET", f"/git/commits/{head_sha}")["tree"]["sha"]
        tree = list(static)
        if manifest_fn is not None:
            man = manifest_fn(_gh_get_manifest(ref=head_sha))
            tree.append({"path": "regulations_manifest.json", "mode": "100644", "type": "blob",
                         "sha": _gh_blob(json.dumps(man, ensure_ascii=False, indent=1) + "\n")})
        new_tree = _gh("POST", "/git/trees",
                       json={"base_tree": base_tree, "tree": tree})
        commit = _gh("POST", "/git/commits",
                     json={"message": message, "tree": new_tree["sha"],
                           "parents": [head_sha]})
        try:
            _gh("PATCH", f"/git/refs/heads/{GITHUB_BRANCH}",
                json={"sha": commit["sha"], "force": False})
        except Exception as e:
            if getattr(e, "status", None) == 422 and attempt + 1 < _GH_COMMIT_TRIES:
                print(f"[gh] 그 사이 다른 커밋이 들어옴 — 새 head 에서 다시 적용({attempt + 1})")
                continue
            raise
        return commit["sha"]
    raise RuntimeError("저장소가 계속 바뀌어 커밋하지 못했습니다. 잠시 후 다시 시도하세요.")


def _gh_get_manifest(ref: str = ""):
    """리포지토리의 현재 manifest 를 읽어온다(로컬 파일이 낡았을 수 있으므로).

    GitHub 연동이 켜진 상태에서 원격 읽기가 '네트워크/HTTP 오류'로 실패하면,
    낡은 로컬 manifest 로 커밋해 다른 인스턴스가 추가한 항목을 덮어써 유실시킬
    위험이 있다. 따라서 그런 경우엔 폴백하지 않고 예외를 올려 커밋을 중단시킨다.
    저장소에 아직 manifest 가 없는 정상적인 404 는 로컬/빈 목록으로 폴백해도 안전하다.
    """
    if not _gh_enabled():
        return list(_load_reg_manifest())
    try:
        d = _gh("GET", "/contents/regulations_manifest.json",
                params={"ref": ref or GITHUB_BRANCH})
        raw = base64.b64decode(d.get("content", "") or "")
        if not raw and d.get("sha"):                      # 1MB 넘으면 content 가 빈다 → blob 으로
            raw = base64.b64decode(_gh("GET", f"/git/blobs/{d['sha']}").get("content", "") or "")
        return json.loads(raw.decode("utf-8"))
    except Exception as e:
        if getattr(e, "status", None) == 404:
            print("[gh] manifest 없음(404), 로컬 사용")
            return list(_load_reg_manifest())
        print(f"[gh] manifest 조회 실패(안전을 위해 중단): {e}")
        raise RuntimeError("저장소 상태를 읽지 못해 안전을 위해 중단했습니다. "
                           "잠시 후 다시 시도하세요.")


def _gh_dir(path: str, ref: str = ""):
    """저장소 디렉터리 목록. 없으면 []."""
    try:
        d = _gh("GET", f"/contents/{path}", params={"ref": ref or GITHUB_BRANCH})
        return d if isinstance(d, list) else []
    except Exception:
        return []


def _gh_file(path: str, ref: str = ""):
    """저장소 파일 내용(bytes). 없으면 None."""
    try:
        d = _gh("GET", f"/contents/{path}", params={"ref": ref or GITHUB_BRANCH})
        if isinstance(d, dict) and d.get("content"):
            return base64.b64decode(d["content"])
        # 1MB 초과 파일은 content 가 비므로 blob 으로 받는다
        if isinstance(d, dict) and d.get("sha"):
            b = _gh("GET", f"/git/blobs/{d['sha']}")
            return base64.b64decode(b.get("content", "") or "")
    except Exception:
        pass
    return None


def _gh_prev_commit(path: str) -> str:
    """이 경로에 개정본이 올라오기 '직전' 상태의 커밋 sha. 없으면 ''.

    업로드 화면이 만든 커밋('내규 등록/개정: …')을 먼저 찾아 그 부모를 쓴다.
    그 뒤에 다른 수정 커밋이 끼어 있어도 개정 이전 원본을 정확히 되살리기 위함이다.
    """
    try:
        cs = _gh("GET", "/commits", params={"path": path, "sha": GITHUB_BRANCH,
                                            "per_page": 30})
        if not isinstance(cs, list) or not cs:
            return ""
        skip = 0
        for c in cs:
            msg = ((c.get("commit") or {}).get("message") or "")
            if msg.startswith("내규 되돌리기:"):
                skip += 1                         # 이 되돌리기가 그 앞의 올리기 하나를 이미 무른 것이다
            elif msg.startswith("내규 등록:") or msg.startswith("내규 개정:"):
                if skip:
                    skip -= 1
                    continue
                parents = c.get("parents") or []
                if parents:
                    return parents[0].get("sha", "")
                break
        return cs[1].get("sha", "") if len(cs) >= 2 else ""
    except Exception as e:
        print(f"[gh] 이전 커밋 조회 실패({path}): {e}")
    return ""


def _merge_manifest(man: list, entry: dict, prev_text: str = ""):
    """같은 규정명이 있으면 교체(이전 개정은 history 에 누적), 없으면 추가."""
    key = _norm_key(entry.get("title", ""))
    out, replaced, prev = [], False, None
    for m in man:
        if _norm_key(m.get("title", "")) == key:
            prev = {k: v for k, v in m.items() if k != "history"}
            hist = list(m.get("history") or [])
            # 이력 스키마를 _upsert_manifest 와 통일: 이전 개정 라벨 + 교체 시각 기록.
            # entry 는 유지(되돌리기 복원에 사용).
            hist.insert(0, {"revision": prev.get("revision", ""),
                            "replaced_at": entry.get("uploaded_at", ""),
                            "entry": prev})
            if prev_text:
                hist[0]["text"] = prev_text                    # 이전 판 본문(규정 폴더 기준) — '이전 판과 비교'

            entry = dict(entry)
            entry["history"] = hist[:20]
            out.append(entry); replaced = True
        else:
            out.append(m)
    if not replaced:
        out.append(entry)
    return out, replaced


@app.route("/regulations/<path:subpath>")
def serve_regulation_file(subpath):
    """내규 원본 서식·업로드 문서 서빙(로컬 실행용 — Vercel은 vercel.json이 정적 처리)."""
    from flask import send_from_directory
    # 보관용 백업 폴더(.backup)는 노출하지 않는다
    if any(part.startswith(".") for part in subpath.replace("\\", "/").split("/")):
        return Response("<h1>404</h1>", status=404, mimetype="text/html; charset=utf-8")
    try:
        resp = send_from_directory(REG_DIR, subpath)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'none'; object-src 'none'; frame-src 'none'; "
                                                   "style-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'")
        return resp
    except Exception:
        return Response("<h1>404 — 규정 파일을 찾을 수 없습니다</h1>",
                        status=404, mimetype="text/html; charset=utf-8")


@app.route("/assets/<path:subpath>")
def serve_asset_file(subpath):
    """앱 내장 정적 파일(엑셀 라이브러리·증빙 서식·OCR 엔진) 서빙(로컬 실행용 — Vercel은 vercel.json이 정적 처리)."""
    from flask import send_from_directory
    if any(part.startswith(".") for part in subpath.replace("\\", "/").split("/")):
        return Response("<h1>404</h1>", status=404, mimetype="text/html; charset=utf-8")
    try:
        resp = send_from_directory(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets"), subpath)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp
    except Exception:
        return Response("<h1>404</h1>", status=404, mimetype="text/html; charset=utf-8")


@app.route("/upload")
@app.route("/upload.html")
def upload_page():
    """내규 등록 화면. 공시 내규를 쓰는 화면(범용·고른 기관)에는 없으므로 첫 화면으로 보낸다."""
    if _reg_upload_off():
        r = redirect("/", 302)
        r.headers["Cache-Control"] = "no-store"          # 기관을 바꾸면 달라진다
        r.headers["Vary"] = "Cookie"
        return r
    return _org_page("upload.html")


def _upload_max_mb() -> int:
    """올릴 수 있는 파일 크기(MB). Vercel 함수는 요청 본문이 4.5MB 를 넘으면 플랫폼이 먼저 413 으로 막는다."""
    return min(REG_UPLOAD_MAX_MB, 4) if os.environ.get("VERCEL") else REG_UPLOAD_MAX_MB


@app.route("/api/regs/upload/status")
def reg_upload_status():
    """업로드 가능 여부·카테고리·업로드 이력. 올린 사람 이름은 업로드 토큰이 맞는 요청에만(나머지는 '관리자')."""
    ups = _uploaded_regs()
    admin = _admin_view()
    # 강제 재확인은 GitHub API 를 부르므로 관리자(토큰·로컬)만
    chk = _gh_check(force=bool(request.args.get("recheck")) and admin)
    return jsonify({
        "success": True,
        "writable": _reg_writable(),
        "github": _gh_enabled(),
        "github_repo": GITHUB_REPO if _gh_enabled() else "",
        "github_branch": GITHUB_BRANCH if _gh_enabled() else "",
        "github_ok": chk["ok"],
        "github_error": chk["error"],
        "token_required": bool(REG_UPLOAD_TOKEN),
        "max_mb": _upload_max_mb(),
        "categories": REG_CATEGORIES,
        "allowed_ext": sorted(_ALLOWED_EXT),
        "total": len(_load_reg_manifest()),
        "uploaded": [
            {"title": m.get("title"), "revision": m.get("revision"),
             "category": m.get("category"), "slug": m.get("slug"),
             "html": m.get("html"), "src": m.get("src"),
             "uploaded_at": m.get("uploaded_at"),
             "uploader": _uploader_label(m.get("uploader", ""), admin),
             "searchable": bool(_local_reg_text(m.get("slug", ""))),
             "history": _mask_uploader(m, admin).get("history") or []}
            for m in sorted(ups, key=lambda x: x.get("uploaded_at", ""), reverse=True)
        ],
    })


@app.route("/api/regs/names")
def reg_names_for_upload():
    """등록된 규정명 목록 — 업로드 화면의 '기존 규정 개정' 자동완성용."""
    man = _load_reg_manifest()
    return jsonify({"success": True, "names": [
        {"title": m.get("title", ""), "category": m.get("category", ""),
         "revision": m.get("revision", ""), "uploaded_at": m.get("uploaded_at", "")}
        for m in man if m.get("title")]})


@app.route("/api/regs/upload", methods=["POST"])
def reg_upload():
    """개정 내규 업로드 — 변환·저장·manifest 등록."""
    _ok, _why = _upload_authorized()
    if not _ok:
        return jsonify({"error": _why}), 401

    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"error": "파일을 선택해주세요."}), 400
    filename = os.path.basename(f.filename)
    ext = os.path.splitext(filename)[1].lower()
    if ext not in _ALLOWED_EXT:
        return jsonify({"error": f"지원하지 않는 형식입니다({ext}). "
                                f"가능: {', '.join(sorted(_ALLOWED_EXT))}"}), 400

    raw = f.read()
    if not raw:
        return jsonify({"error": "빈 파일입니다."}), 400
    if len(raw) > _upload_max_mb() * 1024 * 1024:
        return jsonify({"error": f"파일이 너무 큽니다(최대 {_upload_max_mb()}MB)."}), 413

    # 규정명: 입력값 우선, 없으면 파일명에서 추출 ("감사규정(2023년도 7월 일부개정).hwpx")
    title = (request.form.get("title") or "").strip()
    stem = os.path.splitext(filename)[0]
    m_par = re.match(r"^(.*?)\s*\(([^)]*)\)\s*$", stem)
    if not title:
        title = (m_par.group(1) if m_par else stem).strip()
    revision = (request.form.get("revision") or "").strip()
    if not revision and m_par:
        revision = m_par.group(2).strip()
    if not title:
        return jsonify({"error": "규정명을 입력해주세요."}), 400

    # 구분 결정: 개정판이면 기존 등록 구분을 잇고, 없으면 규정명으로 추정한다.
    # 사람이 고른 값이라도 이름과 어긋나는 '정관'은 받지 않는다(정관은 기관당 1건).
    category = (request.form.get("category") or "").strip()
    guessed = _guess_reg_category(title)
    prev_cat = ""
    for _m in (_load_reg_manifest() or []):
        if _norm_key(_m.get("title") or "") == _norm_key(title):
            prev_cat = (_m.get("category") or "").strip()
            break
    if category in ("", "자동", "자동 분류"):
        category = prev_cat or guessed
    if category == "정관" and guessed != "정관":
        print(f"[upload] '{title}' 구분 정관 → {prev_cat or guessed} 로 교정")
        category = prev_cat if prev_cat and prev_cat != "정관" else guessed
    if category not in REG_CATEGORIES:
        category = guessed

    meta = {
        "category": category,
        "revision": revision,
        "effective_date": (request.form.get("effective_date") or "").strip(),
        "department": (request.form.get("department") or "").strip(),
        "note": (request.form.get("note") or "").strip(),
        "uploader": (request.form.get("uploader") or "").strip()[:40],
        "uploaded_at": _now_kst(),
    }

    # 구형 HWP 는 변환기가 있으면(자체 서버·GitHub Actions) HWPX 로 바꿔 조문 구조까지 살린다.
    # 변환기가 없으면(Vercel 등) 예전처럼 원본만 보관한다.
    filename, raw, converted_from, hwp_warn = _hwp_upgrade(filename, raw)
    ext = os.path.splitext(filename)[1].lower()
    try:
        conv = _convert_upload(filename, raw, title, meta)
        if hwp_warn and not conv.get("warning"):
            conv["warning"] = hwp_warn
        import reg_compat                                # 형식 호환성(높음·보통·낮음)과 조치 방법 — 결과 화면에 함께 보인다
        conv["compat"] = reg_compat.assess(ext, conv.get("text") or "", failed=bool(conv.get("failed")))
    except zipfile.BadZipFile:
        return jsonify({"error": "파일을 열 수 없습니다. HWPX/DOCX 파일이 손상되었을 수 있습니다."}), 400
    except Exception as e:
        return jsonify({"error": f"변환 실패: {_safe_err(e)}"}), 400

    slug = _reg_slug(title)
    if not slug:
        return jsonify({"error": "규정명에서 저장 폴더명을 만들 수 없습니다."}), 400
    _other = _slug_owner(_load_reg_manifest(), slug, title)
    if _other:
        return _slug_conflict_resp(_other, title)

    stored_ext = ".pdf" if ext == ".pdf" else ext
    entry = {
        "title": title,
        "revision": revision or meta["uploaded_at"][:10] + " 개정",
        "category": category,
        "slug": slug,
        "src": filename,
        # 기존 manifest 형식과 동일하게 인코딩하지 않은 경로로 저장
        "html": f"/regulations/{slug}/index.html",
        "pdf": f"pdf/{slug}.pdf",
        "effective_date": meta["effective_date"],
        "department": meta["department"],
        "note": meta["note"],
        "uploader": meta["uploader"],
        "uploaded_at": meta["uploaded_at"],
        "original": f"/regulations/{slug}/original{stored_ext}",
        "searchable": bool(conv["text"]),
    }
    if converted_from:
        entry["converted_from"] = converted_from        # 원래 구형 HWP — HWPX 로 바꿔 등록

    # ── GitHub 직접 커밋: 읽기전용 배포에서도 업로드를 반영한다 ──
    want_zip = (request.args.get("as") or request.form.get("as") or "") == "zip"
    if not want_zip and _gh_enabled():
        try:
            base = f"regulations/{slug}"
            stored_name = f"original{stored_ext}"
            entry["original"] = f"/{base}/{stored_name}"
            man0 = _gh_get_manifest()
            _other = _slug_owner(man0, slug, title)
            if _other:
                return _slug_conflict_resp(_other, title)
            # 개정이면 이전 판 본문을 prev/ 에 남긴다(‘이전 판과 비교’) — text.txt 가 없던 판은 index.html 에서 뽑는다
            prev_rel, prev_body = "", ""
            _old = next((m for m in man0 if _norm_key(m.get("title", "")) == _norm_key(title)), None)
            if _old:
                try:
                    ob = f"regulations/{_old.get('slug') or slug}"
                    raw_t = _gh_file(f"{ob}/text.txt")
                    if raw_t:
                        prev_body = raw_t.decode("utf-8", "replace")
                    else:
                        raw_h = _gh_file(f"{ob}/index.html")
                        if raw_h:
                            import naegyu_chunks as reg_chunks
                            prev_body = reg_chunks.html_to_text(raw_h.decode("utf-8", "replace"))
                except Exception as e:
                    print(f"[reg-upload] 이전 판 본문을 받지 못함(비교만 빠짐): {_safe_err(e)}")
                if prev_body.strip():
                    prev_rel = _prev_text_rel(_old.get("revision", ""), entry.get("uploaded_at", ""))
            _, replaced = _merge_manifest(man0, entry, prev_rel)

            def _apply_manifest(man):
                # 커밋 직전 head 의 manifest 에 다시 적용 — 그 사이 다른 업로드가 넣은 항목을 덮어쓰지 않게
                other = _slug_owner(man, slug, title)
                if other:
                    raise _SlugConflict(other)
                return _merge_manifest(man, entry, prev_rel)[0]

            files = {
                f"{base}/index.html": conv["view_html"],
                f"{base}/{stored_name}": raw,
            }
            if conv["text"]:
                files[f"{base}/text.txt"] = conv["text"]
            if prev_rel:
                files[f"{base}/{prev_rel}"] = prev_body
            # F03: 변환 불가 파일(PDF/HWP 등)로 교체할 때 이전 추출 본문(text.txt)과
            # 확장자가 바뀐 구 원본을 명시적으로 제거한다. 그대로 두면 최신 개정일이
            # 표시되는데 검색·전문은 구버전 text.txt를 반환하는 불일치가 생긴다.
            deletes = []
            try:
                existing = {f.get("name") for f in _gh_dir(base)
                            if isinstance(f, dict) and f.get("name")}
            except Exception:
                existing = set()
            if replaced and not conv["text"] and "text.txt" in existing:
                deletes.append(f"{base}/text.txt")
            for nm in existing:                      # 확장자가 바뀐 구 원본 정리
                if nm.startswith("original.") and nm != stored_name:
                    deletes.append(f"{base}/{nm}")
            who = meta.get("uploader") or "익명"
            msg = (f"내규 {'개정' if replaced else '등록'}: {title}"
                   + (f" ({revision})" if revision else "")
                   + f"\n\n업로더: {who}"
                   + (f"\n개정사유: {meta['note']}" if meta.get("note") else "")
                   + "\n\n업로드 화면(/upload)에서 자동 커밋됨")
            sha = _gh_commit_files(files, msg, deletes=deletes or None, manifest_fn=_apply_manifest)
            print(f"[reg-upload] GitHub 커밋 완료: {title} → {sha[:7]}"
                  + (f" (삭제 {len(deletes)}건)" if deletes else ""))
            return jsonify({
                "success": True, "entry": entry, "replaced": replaced,
                "searchable": bool(conv["text"]), "warning": conv["warning"], "compat": conv["compat"],
                "committed": True, "commit_sha": sha[:7],
                "commit_url": f"https://github.com/{GITHUB_REPO}/commit/{sha}",
                "message": "리포지토리에 커밋했습니다. 배포 반영까지 1~2분 걸립니다.",
            })
        except _SlugConflict as e:
            return _slug_conflict_resp(e.other, title)
        except Exception as e:
            _log_exc()
            return jsonify({"error": f"GitHub 커밋 실패: {_safe_err(e)}"}), 502

    # ── 읽기 전용 배포에서 GitHub 미설정: 변환 결과를 ZIP 으로 내려준다 ──
    if want_zip or not _reg_writable():
        buf = _io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            base = f"regulations/{slug}"
            z.writestr(f"{base}/index.html", conv["view_html"])
            if conv["text"]:
                z.writestr(f"{base}/text.txt", conv["text"])
            z.writestr(f"{base}/original{stored_ext}", raw)
            z.writestr("manifest_entry.json",
                       json.dumps(entry, ensure_ascii=False, indent=2))
            z.writestr("READ_ME.txt",
                       "이 ZIP 을 리포지토리 루트에 풀고 manifest_entry.json 의 내용을\n"
                       "regulations_manifest.json 배열에 추가(같은 규정명이 있으면 교체)한 뒤\n"
                       "커밋·푸시하면 배포본에 반영됩니다.\n")
        if not want_zip and not _reg_writable():
            print(f"[reg-upload] 읽기 전용 FS — ZIP 응답으로 대체: {title}")
        buf.seek(0)
        return Response(
            buf.read(), mimetype="application/zip",
            headers={"Content-Disposition":
                     f"attachment; filename*=UTF-8''{quote(slug)}.zip",
                     "X-Reg-Readonly": "1" if not _reg_writable() else "0",
                     "X-Reg-Warning": quote(conv["warning"] or "")})

    try:
        # 개정이면 이전 판 본문을 prev/ 에 남긴다(‘이전 판과 비교’) — 새 파일을 쓰기 전에 읽어 둔다
        prev_rel, prev_body = "", ""
        _old = next((m for m in _load_reg_manifest() if _norm_key(m.get("title", "")) == _norm_key(title)), None)
        if _old:
            prev_body = _reg_body_text(_old.get("slug") or slug) or ""
            if prev_body.strip():
                prev_rel = _prev_text_rel(_old.get("revision", ""), entry.get("uploaded_at", ""))
        backup = _backup_reg_dir(slug)      # 기존 규정 폴더 보관(되돌리기용)
        stored = _write_reg_files(slug, conv["view_html"], conv["text"], filename, raw)
        if prev_rel:
            _pp = os.path.join(REG_DIR, slug, prev_rel)
            os.makedirs(os.path.dirname(_pp), exist_ok=True)
            with open(_pp, "w", encoding="utf-8") as f:
                f.write(prev_body)
        entry["original"] = f"/regulations/{slug}/{stored}"
        entry = _upsert_manifest(entry, backup, prev_rel)
    except Exception as e:
        _log_exc()
        return jsonify({"error": f"저장 실패: {_safe_err(e)}"}), _err_status(e)

    print(f"[reg-upload] 등록 완료: {title} ({revision}) → {slug}")
    return jsonify({"success": True, "entry": entry,
                    "warning": conv["warning"], "compat": conv["compat"],
                    "searchable": bool(conv["text"]),
                    "view_url": entry["html"],
                    "replaced": bool(entry.get("history"))})


def _gh_revert(slug: str):
    """GitHub 커밋으로 개정 되돌리기.

    이전 개정이 있으면 그 개정본을 올리기 직전 커밋에서 파일을 되살리고,
    신규 등록이었으면 폴더 파일을 지운다. manifest 와 함께 한 커밋으로 반영한다.
    """
    man = _gh_get_manifest()
    idx = next((i for i, m in enumerate(man) if m.get("slug") == slug), -1)
    if idx < 0:
        return jsonify({"error": "해당 규정을 찾을 수 없습니다."}), 404
    cur = man[idx]
    if not cur.get("uploaded_at") and not cur.get("history"):
        return jsonify({"error": "업로드로 등록된 규정만 되돌릴 수 있습니다."}), 400

    base = f"regulations/{slug}"
    now_files = [f.get("name") for f in _gh_dir(base) if f.get("type") == "file"]
    history = list(cur.get("history") or [])
    files, deletes, warning = {}, [], ""

    if history:                                   # ── 이전 개정본으로 복원 ──
        h = history.pop(0)
        prev = dict(h.get("entry") or {})
        prev.pop("history", None)
        if history:
            prev["history"] = history
        # 이번 개정을 커밋하기 직전 상태(= 이전 개정본)를 git 에서 되살린다
        ref = _gh_prev_commit(f"{base}/index.html")
        old_files = [f.get("name") for f in _gh_dir(base, ref) if f.get("type") == "file"] if ref else []
        missing = []
        for name in old_files:
            data = _gh_file(f"{base}/{name}", ref)
            if data is not None:
                files[f"{base}/{name}"] = data
            else:
                missing.append(name)
        if files and missing:                     # 반쪽 복원(일부만 옛 판)은 커밋하지 않는다
            return jsonify({"error": "이전 개정본 파일 일부를 받지 못했습니다. 잠시 후 다시 시도하세요."}), 502
        if files:                                 # 이전 판을 실제로 읽었을 때만 정리 — 못 읽었는데 지우면 문서가 사라진다
            for name in now_files:                # 이전에 없던 파일(확장자 변경 등)
                if name not in old_files:
                    deletes.append(f"{base}/{name}")
        if not files:
            warning = ("이전 개정본 파일을 저장소 이력에서 찾지 못해 등록 정보만 되돌렸습니다. "
                       "문서 내용은 현재 개정본이 그대로 남아 있습니다.")
            print(f"[gh-revert] 이전 파일 복원 실패: {base} (ref={ref or '없음'})")
        restored_rev = prev.get("revision", "")
    else:                                         # ── 신규 등록 → 등록 해제 ──
        prev = None
        shared = any(m.get("slug") == slug for j, m in enumerate(man) if j != idx)   # 같은 폴더를 쓰는 다른 규정
        deletes = [] if shared else [f"{base}/{n}" for n in now_files]
        restored_rev = ""

    _same = lambda m: {k: v for k, v in m.items() if k != "history"} == {k: v for k, v in cur.items() if k != "history"}

    def _apply_manifest(man2):
        # 커밋 직전 head 의 manifest 에 적용 — 그 사이 다른 규정이 올라온 것은 그대로 두고,
        # 이 규정이 그 사이 다시 바뀌었으면(다른 개정이 먼저 반영) 엉뚱한 판을 되돌리지 않게 멈춘다
        i2 = next((i for i, m in enumerate(man2) if m.get("slug") == slug and _same(m)), -1)
        if i2 < 0:
            raise RuntimeError("그 사이 이 규정이 다시 바뀌었습니다. 화면을 새로 고친 뒤 다시 시도하세요.")
        man2 = list(man2)
        if prev is not None:
            man2[i2] = prev
        else:
            man2.pop(i2)
        return man2

    title = cur.get("title", slug)
    msg = (f"내규 되돌리기: {title}"
           + (f" → {restored_rev}" if restored_rev else " (등록 해제)")
           + "\n\n업로드 화면(/upload)에서 자동 커밋됨")
    sha = _gh_commit_files(files, msg, deletes=deletes, manifest_fn=_apply_manifest)
    print(f"[gh-revert] 완료: {title} → {sha[:7]}")
    return jsonify({
        "success": True, "removed": title,
        "restored": bool(restored_rev), "restored_revision": restored_rev,
        "files_restored": not warning, "warning": warning,
        "committed": True, "commit_sha": sha[:7],
        "commit_url": f"https://github.com/{GITHUB_REPO}/commit/{sha}",
        "message": "리포지토리에 커밋했습니다. 배포 반영까지 1~2분 걸립니다.",
    })


@app.route("/api/regs/upload/delete", methods=["POST"])
def reg_upload_delete():
    """
    업로드한 개정 내규 되돌리기.
      · 이전 개정이 있으면 그 개정본(파일·manifest 항목)으로 복원한다
      · 이전 개정이 없으면(신규 등록) 등록을 해제하고 파일을 삭제한다
    """
    _ok, _why = _upload_authorized()
    if not _ok:
        return jsonify({"error": _why}), 401
    _jb = request.get_json(silent=True) if request.is_json else None
    if request.is_json and not isinstance(_jb, dict):
        return _bad_body()
    slug = request.form.get("slug") or (_jb or {}).get("slug") or ""
    if not isinstance(slug, str):
        return jsonify({"error": "slug 값이 올바르지 않습니다."}), 400
    slug = slug.strip()
    if not slug or "/" in slug or "\\" in slug or slug.startswith("."):
        return jsonify({"error": "slug 값이 올바르지 않습니다."}), 400

    # 읽기 전용 배포(서버리스)에서는 업로드와 같은 경로로 GitHub 에 커밋해 되돌린다.
    if not _reg_writable():
        if not _gh_enabled():
            return jsonify({"error": "읽기 전용 환경이고 GitHub 연동도 없어 되돌릴 수 없습니다. "
                                     "GITHUB_TOKEN·GITHUB_REPO 를 설정하세요."}), 503
        try:
            return _gh_revert(slug)
        except Exception as e:
            _log_exc()
            return jsonify({"error": f"되돌리기 실패: {_safe_err(e)}"}), 502

    man = list(_load_reg_manifest())
    idx = next((i for i, m in enumerate(man) if m.get("slug") == slug), -1)
    if idx < 0:
        return jsonify({"error": "해당 규정을 찾을 수 없습니다."}), 404
    cur = man[idx]
    if not cur.get("uploaded_at") and not cur.get("history"):
        return jsonify({"error": "업로드로 등록된 규정만 되돌릴 수 있습니다."}), 400

    history = list(cur.get("history") or [])
    restored_rev, files_restored = "", True
    if history:                                   # 이전 개정본으로 복원
        h = history.pop(0)
        prev = dict(h.get("entry") or {})
        prev.pop("history", None)
        if history:                               # 남은 이력이 없으면 키를 만들지 않는다
            prev["history"] = history
        files_restored = _restore_reg_dir(slug, h.get("backup", ""))
        man[idx] = prev
        restored_rev = prev.get("revision", "")
    else:                                         # 신규 등록 → 완전 삭제
        man.pop(idx)
        d = os.path.join(REG_DIR, slug)
        shared = any(m.get("slug") == slug for m in man)      # 같은 폴더를 쓰는 다른 규정(예전 업로드)이 있으면 지우지 않는다
        if not shared and os.path.isdir(d) and os.path.abspath(d).startswith(
                os.path.abspath(REG_DIR) + os.sep):
            import shutil
            shutil.rmtree(d, ignore_errors=True)

    _save_reg_manifest(man)
    global _REG_MANIFEST
    _REG_MANIFEST = man

    return jsonify({"success": True, "removed": cur.get("title", ""),
                    "restored": bool(restored_rev),
                    "restored_revision": restored_rev,
                    "files_restored": files_restored,
                    "warning": ("" if files_restored else
                                "이전 개정본 파일 보관분을 찾지 못해 등록 정보만 되돌렸습니다. "
                                "regulations/ 폴더는 git 에서 복원해주세요(git checkout -- regulations/).")})


# ── 의미 검색(임베딩) + 키워드 하이브리드 ─────────────────────────────────────
# 벡터는 리포지토리에 함께 배포되는 int8 파일에서 읽는다(벡터DB 불필요).
_VEC_BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "regulations_vectors.bin")
_VEC_META = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "regulations_vectors.json")
_VEC_CACHE: dict = {"loaded": False, "meta": None, "mat": None, "np": None}
_VEC_LOCK = threading.Lock()
# 코사인 하한. 관련 없는 조문은 대체로 0.5 아래에 몰려 있어 노이즈를 걸러낸다.
_SEM_MIN = float(os.environ.get("SEMANTIC_MIN_SCORE", "0.55"))


def _vec_load():
    """벡터 파일 로드(프로세스당 1회). numpy 가 없으면 의미 검색을 끈다."""
    if _VEC_CACHE["loaded"]:
        return _VEC_CACHE
    with _VEC_LOCK:                            # 동시 첫 요청이 반쯤 채운 캐시를 보지 않도록
        if not _VEC_CACHE["loaded"]:
            _vec_load_locked()
            _VEC_CACHE["loaded"] = True
    return _VEC_CACHE


def _vec_load_locked():
    try:
        import numpy as np
    except ImportError:
        print("[vec] numpy 미설치 — 의미 검색 비활성")
        return _VEC_CACHE
    try:
        with open(_VEC_META, encoding="utf-8") as f:
            meta = json.load(f)
        dim, cnt = meta["dim"], meta["count"]
        raw = np.fromfile(_VEC_BIN, dtype=np.int8)
        if raw.size != dim * cnt:
            print(f"[vec] 크기 불일치 {raw.size} != {dim*cnt} — 비활성")
            return _VEC_CACHE
        mat = raw.reshape(cnt, dim).astype(np.float32)
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        _VEC_CACHE.update({"meta": meta, "mat": mat / norms, "np": np})
        print(f"[vec] 로드 {cnt:,}청크 × {dim}차원")
    except FileNotFoundError:
        pass                                   # 벡터 파일 없음 = 기능 미사용
    except Exception as e:
        print(f"[vec] 로드 실패: {e}")
    return _VEC_CACHE


def _embed_query(text: str, api_key: str, model: str, dim: int = 0):
    """질의 임베딩. 실패 시 None.

    문서 벡터를 MRL 로 축소해 저장했으면 질의도 같은 차원으로 뽑아야 한다.
    """
    text = mask_pii(text)                      # 개인정보 형태는 외부 AI 로 보내지 않는다
    try:
        url = (f"https://generativelanguage.googleapis.com/v1beta/models"
               f"/{model}:embedContent")
        body = {"model": f"models/{model}",
                "content": {"parts": [{"text": text}]},
                "taskType": "RETRIEVAL_QUERY"}
        if dim:
            body["outputDimensionality"] = dim
        r = _SESSION.post(url, timeout=15, json=body, headers={"x-goog-api-key": api_key})
        if r.status_code != 200:
            print(f"[vec] 질의 임베딩 실패({r.status_code})")
            return None
        return r.json()["embedding"]["values"]
    except Exception as e:
        print(f"[vec] 질의 임베딩 오류: {e}")
        return None


def semantic_search(query: str, api_key: str, top_k: int = 20):
    """의미 검색. [{slug,title,no,art_title,preview,score}] 또는 []"""
    c = _vec_load()
    if c["mat"] is None or not api_key:
        return []
    np = c["np"]
    qv = _embed_query(query, api_key,
                      c["meta"].get("model", "gemini-embedding-001"),
                      dim=int(c["meta"].get("dim") or 0))
    if not qv or len(qv) != c["mat"].shape[1]:
        if qv:
            print(f"[vec] 질의 차원 불일치 {len(qv)} != {c['mat'].shape[1]}")
        return []
    q = np.asarray(qv, dtype=np.float32)
    n = float(np.linalg.norm(q)) or 1.0
    sims = c["mat"] @ (q / n)
    k = min(top_k, sims.shape[0])
    idx = np.argpartition(-sims, k - 1)[:k]
    idx = idx[np.argsort(-sims[idx])]
    chunks = c["meta"]["chunks"]
    return [{**chunks[int(i)], "score": float(sims[int(i)])} for i in idx]


# ── 기관 키로 모든 이용자에게 AI 기능 제공(선택, 기본 꺼짐) ─────────────────────
# 기본은 서버 AI 키를 쓰지 않는다(비용·남용 방지 — 사용자가 ✦ AI 설정에 넣은 키로만 동작).
# 관리자가 SERVER_AI_FOR_ALL=1 과 GEMINI_API_KEY 를 함께 설정하면, 키가 없는 이용자도
# 의미 검색·내규 답변·AI 질문을 기관 키(Gemini)로 쓴다. 서버 키를 쓰는 호출에는 IP별 분당 상한을 둔다
#   SERVER_AI_PER_MIN(내규 답변·AI 질문, 기본 6) · SERVER_EMBED_PER_MIN(의미 검색, 기본 30)
def _server_ai_key() -> str:
    """기관 키 — SERVER_AI_FOR_ALL=1 일 때만. 아니면 빈 문자열(서버 키 미사용)."""
    if (os.environ.get("SERVER_AI_FOR_ALL") or "").strip() != "1":
        return ""
    return (os.environ.get("GEMINI_API_KEY") or "").strip()


def _server_ai_limited(kind: str) -> bool:
    """기관 키 호출의 IP별 분당 상한(kind: 'ai' 답변·질문, 'embed' 의미 검색)."""
    env, dflt = ("SERVER_EMBED_PER_MIN", 30) if kind == "embed" else ("SERVER_AI_PER_MIN", 6)
    try:
        lim = max(1, int(os.environ.get(env) or dflt))
    except ValueError:
        lim = dflt
    return _stats_limited(f"server_{kind}", lim)


def _embed_key(count: bool = True) -> str:
    """의미 검색(임베딩) 키 — 기관 키(SERVER_AI_FOR_ALL 이 켜져 있고 상한 안일 때)만. 사용자 키는 받지 않는다."""
    sk = _server_ai_key()
    if sk and (not count or not _server_ai_limited("embed")):
        return sk
    return ""


def _semantic_for_search(query: str, top_k: int = 18):
    """내규 검색 응답에 실을 의미 검색 결과. 인덱스·키가 없으면 빈 목록."""
    try:
        key = _embed_key()
        if not key or _vec_load()["mat"] is None:
            return []
        return [{"title": h["title"], "slug": h["slug"], "no": h["no"],
                 "art_title": h["art_title"], "preview": h["preview"],
                 "score": round(h["score"], 4)}
                for h in semantic_search(query, key, top_k=top_k)
                if h["score"] >= _SEM_MIN]
    except Exception as e:
        print(f"[internal-search] 의미 검색 생략: {e}")
        return []


def _semantic_available() -> bool:
    """의미 검색이 실제로 수행 가능한지(임베딩 키 + 벡터 인덱스 존재). 상한 계산에는 넣지 않는다."""
    key = _embed_key(count=False)
    if not key:
        return False
    try:
        return _vec_load()["mat"] is not None
    except Exception:
        return False


@app.route("/api/internal/semantic")
def internal_semantic():
    """의미 검색 결과(규정 단위로 묶어 반환)."""
    q = (request.args.get("query") or "").strip()
    if len(q) < 2:
        return jsonify({"error": "검색어는 2자 이상 입력하세요"}), 400
    key = _embed_key()
    c = _vec_load()
    if c["mat"] is None:
        return jsonify({"success": True, "available": False, "regs": [],
                        "message": "의미 검색 인덱스가 없습니다(벡터 파일 미배포)."})
    if not key:
        return jsonify({"success": True, "available": False, "regs": [],
                        "message": "Gemini 키가 필요합니다(상단 ✦ AI 설정)."})
    hits = semantic_search(q, key, top_k=_int_arg("top", 24, 1, 60))
    regs: dict = {}
    for h in hits:
        r = regs.setdefault(h["title"], {"name": h["title"], "org": "사내 규정",
                                         "slug": h["slug"], "matched_articles": [],
                                         "score": 0.0})
        r["score"] = max(r["score"], h["score"])
        if len(r["matched_articles"]) < 5:
            r["matched_articles"].append({
                "조문번호": h["no"], "조문제목": h["art_title"],
                "조문내용": h["preview"]})
    out = sorted(regs.values(), key=lambda x: -x["score"])
    for r in out:
        r["matched_count"] = len(r["matched_articles"])
    return jsonify({"success": True, "available": True, "query": q,
                    "count": len(out), "regs": out,
                    "index": {"chunks": c["meta"]["count"],
                              "total_chunks": c["meta"].get("total_chunks"),
                              "complete": c["meta"].get("complete", True),
                              "model": c["meta"].get("model"),
                              "built_at": c["meta"].get("built_at")}})


@app.route("/api/internal/names")
def internal_names():
    """내규 명칭 목록(원본 manifest 기준) — 본문 참조가 내규인지 법령인지 판별용."""
    man = _load_reg_manifest()
    items = []
    for m in man:
        if not m.get("title"):
            continue
        # 개정 이력: 업로드 시 누적된 이전 개정본(최신순)
        hist = []
        for h in (m.get("history") or [])[:20]:
            e = h.get("entry") or h
            rv = (e.get("revision") or h.get("revision") or "").strip()
            if rv:
                hist.append({"revision": rv,
                             "effective_date": e.get("effective_date", ""),
                             "uploaded_at": e.get("uploaded_at", ""),
                             # 이 이전 개정본이 '언제 교체(개정)되었는지'
                             "replaced_at": h.get("replaced_at", "")})
        items.append({"title": m.get("title", ""), "category": m.get("category", ""),
                      "revision": m.get("revision", ""),
                      "effective_date": m.get("effective_date", ""),
                      "uploaded_at": m.get("uploaded_at", ""),
                      "history": hist})
    return jsonify({"success": True, "count": len(items), "names": items})


def _name_match_regs(query: str, limit: int = 30) -> list:
    """규정 '명칭'에 검색어가 포함된 내규 목록(본문 검색과 병행해 완성도를 높임)."""
    man = _load_reg_manifest()
    if not man or not query:
        return []
    q = _norm_key(query)
    hits = []
    for m in man:
        t = m.get("title", "")
        if not t:
            continue
        nt = _norm_key(t)
        if q in nt:
            exact = (nt == q)               # 규정명과 100% 일치
            # 완전일치 최우선 → 앞부분 일치 → 짧은 이름
            score = (10000 if exact else 0) + 200 - nt.index(q) - len(nt) * 0.1
            hits.append((score, {"title": t, "category": m.get("category", ""),
                                 "revision": m.get("revision", ""),
                                 "match": "exact" if exact else "name",
                                 "exact": exact}))
    hits.sort(key=lambda x: -x[0])
    return [h[1] for h in hits[:limit]]


@app.route("/api/internal/original")
def internal_original():
    """내규 원본(PDF) 위치 조회 — 전문 화면의 '원본 보기/다운로드'용."""
    name = request.args.get("name", "").strip()
    if not name:
        return jsonify({"error": "name 파라미터가 필요합니다"}), 400
    m = _find_reg_original(name)
    if not m:
        return jsonify({"success": True, "found": False, "name": name})
    out = {"success": True, "found": True, "name": name,
           "title": m.get("title"), "revision": m.get("revision"),
           "category": m.get("category"), "source_file": m.get("src", "")}
    # 원본 서식 HTML — 리포에 함께 배포되므로 항상 사용 가능
    slug = m.get("slug", "")
    if slug:
        out["html_url"] = m.get("html") or (REG_URL_PREFIX + "/" + quote(slug) + "/index.html")
    # PDF는 별도 스토리지를 설정한 경우에만
    if REG_PDF_BASE_URL and _is_bundled():           # 별도 PDF 저장소도 저장소 기관 것
        fname = os.path.basename(m.get("pdf", "")) or (slug + ".pdf")
        out["pdf_url"] = f"{REG_PDF_BASE_URL}/{quote(fname)}"
    return jsonify(out)
# MCP 도구 목록 캐시 (URL → {tools, ts}) — 워밍된 프로세스에서 tools/list 왕복 절약
_MCP_TOOLS_CACHE: dict = {}
# 내규 검색 키워드 후보(도구/인자 자동 선택용)
_MCP_SEARCH_HINTS = ("search", "검색", "find", "query", "lookup", "조회", "retrieve")
_MCP_RULE_HINTS   = ("rule", "규정", "사규", "내규", "regulation", "정관",
                     "지침", "policy", "bylaw", "문서", "document")


def _mcp_parse_response(resp) -> dict:
    """MCP 응답을 파싱. application/json 또는 text/event-stream(SSE) 모두 지원."""
    ct = (resp.headers.get("Content-Type") or "").lower()
    text = _decode(resp.content).strip()
    if "text/event-stream" in ct or text.startswith("event:") or "\ndata:" in text:
        # SSE: 'data:' 라인들에서 마지막으로 파싱 가능한 JSON을 사용
        for line in reversed(text.splitlines()):
            line = line.strip()
            if line.startswith("data:"):
                chunk = line[5:].strip()
                if not chunk or chunk == "[DONE]":
                    continue
                try:
                    return json.loads(chunk)
                except Exception:
                    continue
        raise ValueError("SSE 응답 파싱 실패")
    return json.loads(text)


class _McpClient:
    """최소 기능 MCP Streamable HTTP 클라이언트 (initialize → tools/list → tools/call)."""
    def __init__(self, url: str):
        self.url = url
        self.sid = None
        self._id = 0
        self._tools = None

    def _post(self, method: str, params=None, notify: bool = False, timeout=(5, 25)):
        self._id += 1
        payload = {"jsonrpc": "2.0", "method": method}
        if not notify:
            payload["id"] = self._id
        if params is not None:
            payload["params"] = params
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.sid:
            headers["Mcp-Session-Id"] = self.sid
        r = req_lib.post(self.url, json=payload, headers=headers, timeout=timeout)
        sid = r.headers.get("Mcp-Session-Id") or r.headers.get("mcp-session-id")
        if sid:
            self.sid = sid
        r.raise_for_status()
        if notify or not (r.content or b"").strip():
            return None
        data = _mcp_parse_response(r)
        if isinstance(data, dict) and data.get("error"):
            raise RuntimeError(data["error"].get("message", "MCP 오류"))
        return data.get("result") if isinstance(data, dict) else data

    def initialize(self):
        res = self._post("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "naegyu", "version": "1.0"},
        })
        try:
            self._post("notifications/initialized", notify=True)
        except Exception:
            pass
        return res

    def list_tools(self):
        if self._tools is None:
            ent = _MCP_TOOLS_CACHE.get(self.url)
            if ent and (time.time() - ent["ts"] < 300):   # 5분 캐시 (워밍된 프로세스에서 왕복 절약)
                self._tools = ent["tools"]
            else:
                res = self._post("tools/list", {}) or {}
                self._tools = res.get("tools", []) or []
                if self._tools:
                    _MCP_TOOLS_CACHE[self.url] = {"tools": self._tools, "ts": time.time()}
        return self._tools

    def call_tool(self, name: str, args: dict):
        return self._post("tools/call", {"name": name, "arguments": args})


def _mcp_pick_search_tool(tools: list):
    """검색 성격의 도구를 휴리스틱으로 선택."""
    def score(t):
        blob = (str(t.get("name", "")) + " " + str(t.get("description", ""))).lower()
        s = 0
        if any(k in blob for k in _MCP_SEARCH_HINTS): s += 3
        if any(k in blob for k in _MCP_RULE_HINTS):   s += 2
        if any(k in blob for k in ("list", "목록")):   s += 1
        return s
    if not tools:
        return None
    ranked = sorted(tools, key=score, reverse=True)
    return ranked[0] if score(ranked[0]) > 0 else tools[0]


# 전문(전체 문서) 조회 성격의 도구 힌트 (검색/목록보다 우선)
_MCP_DOC_HINTS = ("get", "read", "detail", "fetch", "retrieve", "document",
                  "view", "content", "전문", "원문", "본문", "내용", "조회", "상세")

def _mcp_pick_doc_tool(tools: list):
    """전문(전체 문서) 조회 도구를 우선 선택. 없으면 None(→ 검색 도구 폴백)."""
    def score(t):
        blob = (str(t.get("name", "")) + " " + str(t.get("description", ""))).lower()
        s = 0
        if any(k in blob for k in _MCP_DOC_HINTS): s += 4
        if any(k in blob for k in _MCP_RULE_HINTS): s += 2
        # 검색/목록 도구는 전문 조회 목적에는 부적합 → 감점
        if any(k in blob for k in ("search", "검색", "list", "목록")): s -= 3
        return s
    if not tools:
        return None
    ranked = sorted(tools, key=score, reverse=True)
    return ranked[0] if score(ranked[0]) > 0 else None


def _mcp_build_doc_args(tool: dict, name: str, doc_id: str = "") -> dict:
    """전문 조회 도구 인자 구성. id 계열 속성이 있고 doc_id가 있으면 id 우선."""
    schema = tool.get("inputSchema") or tool.get("input_schema") or {}
    props = schema.get("properties") or {}
    if props and doc_id:
        for k in props:
            if any(x in k.lower() for x in ("id", "seq", "no", "번호", "코드", "code")):
                return {k: doc_id}
    if props:
        # 이름/제목 계열 우선
        for k in list(schema.get("required") or []) + list(props):
            if any(x in k.lower() for x in ("name", "title", "규정", "제목", "명")):
                return {k: name}
    return _mcp_build_args(tool, name)


def _mcp_build_args(tool: dict, query: str) -> dict:
    """도구 inputSchema에서 질의 문자열을 담을 속성을 선택해 인자 구성."""
    schema = tool.get("inputSchema") or tool.get("input_schema") or {}
    props = schema.get("properties") or {}
    required = schema.get("required") or []
    if not props:
        return {"query": query}
    def is_str(p):
        t = p.get("type")
        return t == "string" or (isinstance(t, list) and "string" in t)
    order = list(required) + [k for k in props if k not in required]
    chosen = None
    for k in order:
        p = props.get(k, {})
        if is_str(p):
            chosen = chosen or k
            if any(x in k.lower() for x in
                   ("query", "keyword", "term", "search", "text", "q", "name", "title", "검색")):
                chosen = k
                break
    args = {chosen or "query": query}
    return args


def _mcp_extract_text(result) -> str:
    """tools/call 결과의 content 배열에서 텍스트 추출."""
    if isinstance(result, str):
        return result
    if not isinstance(result, dict):
        return ""
    parts = []
    for c in result.get("content", []) or []:
        if not isinstance(c, dict):
            continue
        if c.get("type") == "text" and c.get("text"):
            parts.append(c["text"])
        elif isinstance(c.get("resource"), dict) and c["resource"].get("text"):
            parts.append(c["resource"]["text"])
    return "\n\n".join(parts).strip()


@app.route("/api/internal/status")
def internal_status():
    """사규 MCP 연결 상태 및 사용 가능한 도구 목록 확인."""
    if not SAGYU_MCP_URL:
        return jsonify({"connected": False, "source": "local",
                        "message": "외부 사규 MCP 미사용 — 저장소 내규 본문(ALIO 동기화)으로 검색합니다"})
    try:
        cli = _McpClient(SAGYU_MCP_URL)
        info = cli.initialize()
        tools = cli.list_tools()
        picked = _mcp_pick_search_tool(tools)
        return jsonify({
            "connected": True,
            "server": (info or {}).get("serverInfo", {}),
            "tools": [{"name": t.get("name"), "description": t.get("description", "")} for t in tools],
            "search_tool": picked.get("name") if picked else None,
        })
    except Exception as e:
        return jsonify({"connected": False, "message": _safe_err(e)})


# ── 내규 검색 보강: "규정명 제N조" 직접 지정 · 문장형 질문의 낱말 검색 ─────────────
# '제'는 생략해도 된다('여비규정 5조', '여비규정5조의2'). 생략했을 때는 규정명이 정확히 맞을 때만
# 조문 조회로 본다 — '직원 2조 근무'처럼 조문이 아닌 말을 비슷한 이름의 규정 조문으로 오인하지 않게.
_INT_ART_RE = re.compile(r"^(?P<reg>.+?)\s*(?P<je>제\s*)?(?P<no>\d+)\s*조(?:\s*의\s*(?P<sub>\d+))?(?:\s+(?P<rest>.+))?$")
# 문장형 질문에서 떼어 낼 조사·어미(낱말 끝)와 의미 없는 말
_INT_TAIL_RE = re.compile(r"(으로부터|에서는|에게서|으로는|이라도|까지는|부터는|에서|에게|으로|로서|로써|부터|까지|처럼|보다|이나|이며|이고|이면|하면|하나요|할때|할까요|인가요|인지|에는|에도|은|는|이|가|을|를|에|의|도|만|와|과|로|요)$")
_INT_STOP = {"어떻게", "무엇", "무엇인가", "어디", "언제", "누가", "왜", "경우", "관련", "대한", "대해", "있는", "없는",
             "하는", "되는", "해야", "하려면", "있나요", "되나요", "알려", "주세요", "궁금", "방법", "내규", "규정", "가서",
             "그리고", "그런데", "때문", "때문에", "같은", "다른", "모든", "어떤", "알고", "싶어요", "싶습니다",
             "얼마나", "얼마", "되나", "하나", "가능", "가능한", "가능한지", "있나", "없나", "언제까지", "몇", "몇일",
             "필요", "필요한", "해야하나", "되는지", "하는지", "대하여"}


def _reg_josa(word: str, a: str, b: str) -> str:
    """받침에 맞는 조사('세칙'+을/를 → 을, '시행세칙'+으로/로 → 으로, ㄹ 받침은 '로')."""
    ch = str(word or "").rstrip()[-1:]
    if "가" <= ch <= "힣":
        jong = (ord(ch) - 0xAC00) % 28
        if a == "으로":
            return "로" if jong in (0, 8) else "으로"
        return a if jong else b
    return f"({a[:1]}){a[1:]}" if a == "으로" else f"{a}({b})"


def _int_fixed_note(query: str, reg: dict) -> dict:
    """'규정명 제N조'의 규정명을 고쳐 찾았으면(줄인 이름) {'typed': 입력 이름, 'note': "'…'을 「…」으로 찾았습니다."}.
    이름이 맞으면(띄어쓰기·「」 무시) {} — 웹 상태줄이 커넥터 첫 줄과 같은 말로 알린다."""
    m = _INT_ART_RE.match(query or "")
    typed = re.sub(r"\s+", " ", m.group("reg")).strip() if m else ""
    title = reg.get("title", "")
    if not typed or _reg_key(typed) == _reg_key(title):
        return {}
    return {"typed": typed, "note": f"'{typed}'{_reg_josa(typed, '을', '를')} 「{title}」{_reg_josa(title, '으로', '로')} 찾았습니다."}


def _int_article_ref(query: str):
    """'여비규정 제5조', '여비규정 5조', '여비규정 제5조의2 숙박' → (규정 항목, '5'·'5의2', 나머지 낱말) 또는 None."""
    m = _INT_ART_RE.match((query or "").strip())
    if not m or re.search(r"부\s*칙\s*$", m.group("reg")):    # '여비규정 부칙 제1조'는 본칙 제1조가 아니다
        return None
    reg = _find_reg_exact(m.group("reg"))
    if not reg and m.group("je"):                  # '여비 제5조'처럼 줄인 이름은 '제'가 있을 때만
        reg = _find_reg_original(m.group("reg"))
    if not reg:
        return None
    no = m.group("no") + (f"의{m.group('sub')}" if m.group("sub") else "")
    return reg, no, (m.group("rest") or "").strip()


# '규정명 별표N'·'규정명 별지N' → 그 별표(금액·기준표)·별지 서식을 바로 보여 준다. 이름은 정확히 맞을 때만.
# 번호는 '2', '제5호', '2의2', '4-1', '제6호의2'. 번호를 빼면('여비규정 별표') 그 규정의 별표 목록,
# 번호 없는 별표는 표 이름('재무회계규정 시행세칙 별표 일상경비의 범위')이나 근거 조문으로.
# 규정명은 공백으로 끝나지 않고(\S…\S), 괄호 뒤 공백은 괄호가 있을 때만 — 이름 끝과 '\s*' 두 개가 같은 공백을
# 나눠 가지며 공백 수의 3제곱으로 되돌아가던 것(공백 1000개에 1.6초)을 없앤다.
_INT_ATT_RE = re.compile(r"^(?P<reg>\S(?:.*?\S)?)\s*(?:의\s*)?(?:[\[〔【(（❲]\s*)?(?P<kind>별\s*[표지])(?P<tail>.*)$")
_INT_QUERY_MAX = 300                               # 웹 검색어 길이 상한(커넥터 search_regulations 와 같음)
_SEARCH_PER_MIN = max(30, int(os.environ.get("SEARCH_PER_MIN", "600") or 600))   # 웹 내규 검색 IP별 분당 상한(기관 공용 IP 고려)
_ANNEX_TEXT_MAX = 4000


def _int_att_ref(query: str):
    """'여비규정 별표2' → (규정 항목, '별표', '2'), '기술평가규정 별지 제6호의2 서식' → (…, '별지', '6의2'),
    '여비규정 별표' → (…, '별표', '') — 번호 없이(목록), '…별표 일상경비의 범위' → (…, '별표', '일상경비의 범위'). 아니면 None."""
    import reg_attach
    m = _INT_ATT_RE.match((query or "").strip())
    if not m:
        return None
    reg = _find_reg_exact(m.group("reg"))
    if not reg:
        return None
    kind = "별표" if "표" in m.group("kind") else "별지"
    tail = re.sub(r"^[\s\]〕】)）❳]+|[\s\]〕】)）❳]+$", "", m.group("tail") or "")
    tail = re.sub(r"^서\s*식$", "", tail)                     # '복무규정 별지 서식' → 목록
    if not tail:
        return reg, kind, ""
    return reg, kind, (reg_attach.parse_no(tail) or tail)


def _int_annex_ref(query: str):
    """'여비규정 별표2'·'여비규정 [별표 2]' → (규정 항목, '2') 또는 None(번호·이름을 적은 별표만)."""
    r = _int_att_ref(query)
    return (r[0], r[2]) if r and r[1] == "별표" and r[2] else None


def _int_form_ref(query: str):
    """'계약사무규칙 별지5'·'계약사무규칙 별지 제5호 서식'·'[별지 제5호 서식]' → (규정 항목, '5') 또는 None."""
    r = _int_att_ref(query)
    return (r[0], r[2]) if r and r[1] == "별지" and r[2] else None


def _att_items(reg: dict, kind: str) -> dict:
    """규정의 별표(kind='별표')·별지 서식 {번호: 항목} — 웹·커넥터·내규 답변이 함께 쓰는 하나의 목록.
    원본 HTML(reg_attach: 칸 구성·삭제 표기·부칙 개정문 거르기)을 쓰고, 원본에서 별표를 하나도 못 읽은
    규정만 본문 평문(_reg_annexes)으로 채운다. 항목: kind·no·ref·label·title·basis·revision·deleted·text·tables."""
    try:
        import reg_attach
        try:
            d = _derived_current(build=False)          # 저장 색인이 있으면 HTML 을 다시 파싱하지 않는다
            if d is not None:
                _derived_prime(d, reg.get("slug", ""))
        except Exception as e:                         # noqa: BLE001
            print(f"[derived] 별표 저장본 사용 실패: {type(e).__name__}: {e}")
        items = reg_attach.attachments(reg.get("slug", ""))[kind]
    except Exception as e:
        print(f"[annex] 별표·별지 읽기 실패: {e}")
        items = {}
    if items or kind != "별표":
        return items
    out = {}
    for n, txt in (_reg_annexes(reg.get("title", "")) or {}).items():
        cap = _annex_caption(txt)
        body = txt.replace(" / ", "\n")
        out[n] = {"kind": "별표", "no": n, "ref": n, "label": f"별표 {n}", "title": cap["name"], "basis": cap["basis"],
                  "revision": "", "deleted": False, "deleted_on": "", "text": body, "tables": 0, "chars": len(body)}
    return out


def _att_live(items: dict) -> list:
    """삭제되지 않은 항목을 번호 순(자연 정렬: 2 → 2의2 → 3, 번호 없는 것은 뒤)."""
    return sorted((it for it in items.values() if not it.get("deleted")), key=lambda x: _form_nat(x["no"]))


def _att_brief(it: dict) -> dict:
    """목록·칩에 쓰는 짧은 정보 — ref 는 검색어에 넣는 말(번호, 번호 없는 별표는 표 이름)."""
    return {"no": it["no"], "ref": it.get("ref") or it["no"], "label": it["label"], "name": it["title"], "basis": it["basis"]}


def _att_query(title: str, it: dict) -> str:
    """그 별표·별지를 여는 웹 검색어: '여비규정 별표2', '기술평가규정 별지6의2', '위임전결규칙 별표 전결사항'."""
    ref = it.get("ref") or it["no"]
    return f"{title} {it['kind']}{ref}" if re.match(r"\d", ref) else f"{title} {it['kind']} {ref}"


def _att_plain(it: dict, head: str) -> str:
    """원문(Markdown) → 예전 평문 꼴('머리 / 줄 / 줄') — 표가 없는 별표를 화면이 줄글로 그릴 때."""
    rows = [x.strip() for x in (it.get("text") or "").split("\n") if x.strip() and not x.strip().startswith("|---")]
    return " / ".join([head] + rows)


def _annex_text(title: str, no: str) -> str:
    """규정의 별표 N 원문(삭제·없으면 '') — 내규 답변이 조문이 가리키는 별표를 붙일 때."""
    reg = _find_reg_exact(title)
    if not reg:
        return ""
    import reg_attach
    items = _att_items(reg, "별표")
    it = reg_attach.find(reg.get("slug", ""), "별표", no, loose=False, items=items)
    return "" if not it or it.get("deleted") else (it.get("text") or "")


def _int_att_resp(query: str, reg: dict, kind: str, spec: str):
    """'규정명 별표N'·'규정명 별지N'(번호 없이·이름으로도) 검색 응답. 바로 보여 줄 것이 없으면 None(일반 검색)."""
    import reg_attach
    items = _att_items(reg, kind)
    if not items:
        return None                                # 별표·별지를 하나도 못 읽은 규정 → 본문 검색
    title = reg.get("title", "")
    live = _att_live(items)
    brief = [_att_brief(it) for it in live]
    refs = [b["ref"] for b in brief]
    pre = "annex" if kind == "별표" else "form"
    base = {"success": True, "query": query, "tool": f"{pre}-ref", "text": "", "structured": [],
            "name_matches": [], "semantic": [], "semantic_available": _semantic_available()}
    head = {"title": title, "category": reg.get("category", "")}
    if not spec:                                   # '여비규정 별표' — 하나뿐이면 그것, 여럿이면 목록
        if len(live) != 1:
            return {**base, f"{pre}_list": {**head, "kind": kind, "items": brief}} if live else None
        it = live[0]
    else:
        it = reg_attach.find(reg.get("slug", ""), kind, spec, loose=False, items=items)
        subs = reg_attach.group(reg.get("slug", ""), kind, spec, items=items) if it is None else []
        if len(subs) > 1:                          # '감사규정 시행세칙 별지9' — 그 호가 서식1~5로 나뉨 → 그 호의 서식 목록
            gno = reg_attach.parse_no(spec)
            return {**base, f"{pre}_list": {**head, "kind": kind, "no": gno, "label": reg_attach._label(kind, gno),
                                            "items": [_att_brief(x) for x in subs]}}
        if subs:
            it = subs[0]                           # 나뉜 서식이 하나뿐이면 바로 그것
        if it is None:
            if not reg_attach.parse_no(spec):
                return None                        # 번호가 아닌 말('여비규정 별표 숙박비') → 일반 검색
            return {**base, f"{pre}_missing": {**head, "no": spec, "others": refs, "items": brief}}
        if it.get("deleted"):                      # 삭제된 별표·별지 — '없다'가 아니라 삭제됐다고
            return {**base, f"{pre}_missing": {**head, "no": it["no"], "label": it["label"], "deleted": True,
                                               "deleted_on": it.get("deleted_on", ""), "name": it["title"],
                                               "note": it.get("revision", ""), "others": refs, "items": brief}}
    md_all = it.get("text") or ""
    common = {**head, "no": it["no"], "ref": it.get("ref") or it["no"], "label": it["label"], "name": it["title"],
              "basis": it["basis"], "revision": reg.get("revision", ""), "note": it.get("revision", ""),
              "dups": it.get("dups") or [], "others": [r for r in refs if r != (it.get("ref") or it["no"])], "items": brief}
    if kind == "별표":
        txt = _att_plain(it, f"[{it['label']}]" + (f" <{it['basis']}>" if it["basis"] else ""))
        return {**base, "annex_ref": {**common, "text": txt[:_ANNEX_TEXT_MAX], "truncated": len(txt) > _ANNEX_TEXT_MAX,
                                      "md": md_all[:_ANNEX_TEXT_MAX * 5] if it.get("tables") else ""}}
    return {**base, "form_ref": {**common, "deleted": False, "md": md_all[:_ANNEX_TEXT_MAX * 5],
                                 "truncated": len(md_all) > _ANNEX_TEXT_MAX * 5}}


def _reg_forms(reg: dict) -> dict:
    """규정의 별지 서식 {번호: 항목}(reg_attach — 원본 HTML 에서 칸 구성을 살려 읽은 것)."""
    return _att_items(reg, "별지")


# 삭제된 조문('제32조 삭제 <개정 2023.07.26.>'·'제9조 <삭제 2023.12.14.>') — 조문 나누기에는 없지만
# '없다'가 아니라 '삭제됐다'고 알린다
def _int_deleted_article(reg: dict, no: str) -> dict:
    """본칙(부칙 앞)에서 그 조문이 '삭제' 줄이면 {'note': '<개정 2023.07.26.>'}('<삭제 날짜>' 꼴은
    '<2023.12.14.>'), 아니면 {}."""
    body = _reg_body_text(reg.get("slug", "")) or ""
    cut = re.search(r"\n\s*부\s*칙", body)
    main = body[:cut.start()] if cut else body
    a, _, b = str(no).partition("의")
    if not a.isdigit():
        return {}
    pat = (r"(?:^|\n)[ \t]*제\s*" + a + r"\s*조" + (r"\s*의\s*" + b if b else r"(?!\s*의\s*\d)")
           + r"\s*(?:[(（][^)）\n]{0,40}[)）]\s*)?([<〈＜\[〔(（]?)\s*삭\s*제\s*([^\n]{0,60})")
    m = re.search(pat, main)
    if not m:
        return {}
    note = m.group(2).strip()
    if m.group(1):                                 # '<삭제 2023.12.14.>' → '<2023.12.14.>'(날짜만, 괄호는 그대로)
        note = "" if re.fullmatch(r"[>〉＞\]〕)）]?", note) else m.group(1) + note
    return {"note": note}


# '여비규정 부칙 제1조' — 부칙은 개정할 때마다 따로 있어 '제1조'가 여럿이다. 본칙 제1조로 바꿔 보여 주지 않는다.
_INT_ADDENDA_RE = re.compile(r"^(?P<reg>.+?)\s*부\s*칙\s*(?:제\s*)?\d+\s*조(?:\s*의\s*\d+)?(?:\s.*)?$")


def _int_addenda_ref(query: str):
    """'여비규정 부칙 제1조' → 규정 항목(규정명이 정확할 때), 아니면 None."""
    m = _INT_ADDENDA_RE.match((query or "").strip())
    return _find_reg_exact(m.group("reg")) if m else None


def _form_nat(k: str):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", str(k))]


def _annex_caption(txt: str) -> dict:
    """별표 평문 → {'basis': '제3조 관련', 'name': '여비지급구분표'} (없으면 빈 문자열)."""
    segs = [x.strip() for x in (txt or "").split(" / ")]
    head = segs[0] if segs else ""
    b = re.search(r"[〈<(（＜]\s*([^〉>)）＞]{1,40}?관련)\s*[〉>)）＞]", head)
    name = ""
    tail = re.sub(r"^[〔\[【［]\s*별표\s*\d+\s*[〕\]】］]", "", head)
    tail = re.sub(r"[〈<(（＜][^〉>)）＞]*[〉>)）＞]", "", tail).strip()
    for x in ([tail] if tail else []) + segs[1:4]:
        if len(re.findall(r"[가-힣]", x)) >= 2 and "|" not in x and len(x) <= 40:
            name = x
            break
    return {"basis": re.sub(r"\s+", " ", b.group(1)).strip() if b else "", "name": name}


def _int_article_hit(reg: dict, no: str):
    import naegyu_chunks as _rc
    title = reg.get("title", "")
    try:
        for ch in _rc.iter_chunks([reg.get("slug", "")]):
            # 부칙 머리 뒤의 '제N조(…)'(부칙·다른 내규 개정문·별지 계약서 조항)는 이 규정의 조문이 아니다
            if str(ch.get("no")) == no and not ch.get("addenda"):
                txt = ch.get("text", "")
                if txt.startswith(title):
                    txt = txt[len(title):].strip()
                return {"title": title, "content": txt, "source": "local", "article_ref": no,
                        "revision": reg.get("revision", ""), "category": reg.get("category", "")}
    except Exception:
        pass
    return None


# 끝 글자가 조사와 같은 명사 — 이 기관 내규에 그대로 나오지 않아도('경조휴가') 조사로 보고 떼지 않는다('경조휴')
_INT_NOUN_TAIL = re.compile(r"(?:휴가|병가|공가|연가|평가|허가|인가|원가|단가|대가|물가|정가|시가|전문가|부가|추가|참가|국가|"
                            r"회의|심의|협의|합의|동의|결의|건의|이의|정의|문의|주의|제도|한도|용도|정도|연도|결과|성과|효과|초과|통과|경과|부과|경로|진로|피로)$")


def _int_terms(query: str) -> list:
    """문장형 질문을 검색 낱말로 — 조사·어미를 떼고 의미 없는 말을 뺀다(최대 6개)."""
    out = []
    for w in re.findall(r"[가-힣A-Za-z0-9]+", query or ""):
        if re.search(r"(합니다|습니다|해요|어요|나요|까요|세요|니다)$", w):   # 서술어(궁금합니다 등)
            continue
        # 조사를 뗀 말이 규정에 낱말로 나오면 뗀 말을, 아니면 원래 말이 규정 낱말이면 그대로 쓴다
        # ('숙박비를'→'숙박비', '연차휴가'는 '연차휴'가 규정 낱말이 아니므로 그대로)
        vocab = _query_vocab()
        w2, cand = w, w
        for _ in range(2):
            n = _INT_TAIL_RE.sub("", cand)
            if len(n) < 2 or n == cand:
                break
            cand = n
            if cand.lower() in vocab or _onto_key(cand) in _onto()["by_term"]:   # 규정엔 없어도 사전의 말('출산휴가는'→출산휴가)
                w2 = cand
                break
        if w2 == w and w.lower() not in vocab and cand != w and not _INT_NOUN_TAIL.search(w) and _onto_key(w) not in _onto()["by_term"]:
            w2 = cand
        if len(w2) >= 2 and w2 not in _INT_STOP and w2 not in out:
            out.append(w2)
    return out[:6]


# 조문 머리('제5조(', '제5조의2(')에서 본문을 나눈다 — 낱말이 같은 조문 안에 함께 나오는지 보려고
_INT_ART_SPLIT = re.compile(r"(?=(?:^|\n)\s*제\s*\d+\s*조(?:의\s*\d+)?\s*[\(（])")


def _int_terms_hits(terms: list, limit: int = 12) -> list:
    """낱말들이 많이 함께 나오는 규정 순으로(절반 이상 일치).
    순위: 일치한 낱말 수 → 조 제목이 그 낱말들을 다루는지('징계 종류' → '제46조(징계의 종류)', '이사회 소집' →
    이사회규정 '제7조(소집)') → 그 낱말들이 '같은 조문 안에' 함께 나오는 조문 수 → 전체 출현 수.
    전체 출현 수만 보면 '이월'(예산)이 잔뜩 나오는 재무회계규정 같은 큰 문서가 앞선다."""
    need = max(2, -(-len(terms) * 6 // 10))          # 60% 이상(올림), 최소 2개
    groups = [[v.lower() for v in _int_term_group(t)] for t in terms]   # 낱말마다 같은 뜻의 말 포함
    rows = []
    for m in _load_reg_manifest():
        body = _reg_body_text(m.get("slug", ""))
        if not body:
            continue
        low = body.lower()
        name = re.sub(r"\s+", "", m.get("title", "")).lower()
        hit = [g for g in groups if any(v in low for v in g)]
        if len(hit) >= min(need, len(terms)):
            end = _EXC_BODY_END.search(low)
            end = end.start() if end else len(low)
            co, tt, at, at_t, pos = 0, 0, -1, -1, 0
            for a in _INT_ART_SPLIT.split(low):
                here, pos = pos, pos + len(a)
                both = all(any(v in a for v in g) for g in hit)
                if both and len(hit) > 1:
                    co += 1
                    at = here if at < 0 and here < end else at
                head = _EXC_ART_HEAD.match(a) if here < end else None      # 부칙·별지 속 조 제목은 세지 않는다
                if head:
                    ht = re.sub(r"\s+", "", head.group(1))
                    inh = [any(v in ht for v in g) for g in hit]
                    # 낱말이 하나뿐이면 그 낱말이 든 제목, 여럿이면 규정명까지 합쳐 모두 들어 있을 때
                    if any(inh) and all(x or any(v in name for v in g) for x, g in zip(inh, hit)):
                        tt += 1
                        at_t = here if at_t < 0 else at_t
            rows.append((len(hit), min(tt, 1), co, sum(low.count(v) for g in hit for v in g), m,
                         _terms_excerpt(body, at_t if at_t >= 0 else at)))
    rows.sort(key=lambda r: (-r[0], -r[1], -r[2], -r[3]))
    return [{"title": m.get("title", ""), "content": body, "source": "local",
             "revision": m.get("revision", ""), "category": m.get("category", ""), "matched_terms": n}
            for n, _, _, _, m, body in rows[:limit]]


def _terms_excerpt(body: str, at: int, size: int = 20000) -> str:
    """긴 규정에서 맞는 조문(at)이 든 구간. 앞에서 size 자 안에 있으면 앞부분 그대로, 뒤에 있으면 조문 4,000자 앞부터
    (예전엔 늘 앞 20,000자라 뒤쪽에 있는 정답 조문이 카드에서 빠졌다)."""
    if len(body) <= size or at < size - 4000:
        return body[:size]
    s = min(max(0, at - 4000), len(body) - size)
    nl = body.find("\n", s)
    return body[nl + 1 if 0 <= nl < at else s:][:size]


_INT_THIN = 3                                      # 여러 낱말 검색어인데 결과가 이보다 적으면 낱말로도 찾는다


def _absent_words(q: str) -> list:
    """질문 낱말 가운데 이 기관 내규에 (같은 뜻의 말까지) 한 번도 나오지 않는 것 — 빼고 찾았으면 웹·MCP 모두 밝힌다."""
    return [w for w in _int_terms(q) if re.fullmatch(r"[가-힣]{2,}|[A-Za-z]{3,}", w) and w not in _ASK_STOP and w not in _ASK_FILLER
            and _ASK_VERB_TAIL.sub("", w) == w and not any(_word_in_regs(v.lower()) for v in _int_term_group(w))]


def _int_enrich(resp: dict, query: str) -> dict:
    """검색 결과가 비었거나 적을 때 여러 낱말·문장형 질문을 낱말로 나눠 다시 찾는다.
    · 비었을 때: 낱말 검색 결과로 바꾼다.
    · 여러 낱말인데 결과가 적을 때('채용 절차' → 문구가 그대로 든 사택관리규칙 1건): 낱말 검색 결과를
      앞에 두고, 원래 결과 중 거기 없는 것은 뒤에 붙인다.
    · 규정에 한 번도 나오지 않는 낱말('며칠')은 빼고 찾는다('연차휴가 며칠' → 연차휴가)."""
    if resp.get("error") or resp.get("article_ref"):
        return resp
    resp = _onto_expand(resp, query)
    fh = _form_name_hits(query)
    if fh:
        resp["form_hits"] = fh                     # 서식 이름 검색 → 화면 위쪽에 별지 서식 바로 보기 후보
    st = resp.get("structured")
    empty = not (st or (resp.get("text") or "").strip() or resp.get("name_matches"))
    raw = _int_terms(query)
    thin = (not empty and len(raw) >= 2 and isinstance(st, list) and len(st) < _INT_THIN
            and not (resp.get("text") or "").strip())
    if not (empty or thin):
        return resp
    terms = [t for t in raw if any(_word_in_regs(v.lower()) for v in _int_term_group(t))]
    # 낱말 하나뿐이면 그 낱말이 곧 검색어라 다시 찾을 것이 없다. 다만 '계약 방법'처럼 의미 없는 말('방법')을
    # 빼고 낱말 하나가 남았으면 그 낱말로 찾는다(의미 검색이 없는 범용 기관은 이것이 없으면 0건)
    single = len(terms) < 2 and len(raw) < 2
    if not terms or (single and _norm_key(terms[0]) == _norm_key(query)):
        return resp
    hits = _int_terms_hits(terms)
    if hits:
        if thin:
            have = {_norm_key(h["title"]) for h in hits}
            hits = hits + [it for it in st if _norm_key(_item_title(it)) not in have]
        resp["structured"] = hits
        resp["terms"] = terms                      # 화면은 이 낱말들로 조문을 골라 보여 준다
        resp["fallback"] = "terms"
        gone = _absent_words(query)
        if gone:
            resp["absent"] = gone[:3]
        flat = [v for t in terms for v in _int_term_group(t)]
        if len(flat) > len(terms):
            resp["expand_terms"] = flat            # 같은 뜻의 말까지 강조·조문 고르기에 쓴다
    return resp


# ── 내규 용어 사전(경량 온톨로지) ─────────────────────────────────────────────
# ontology.json: 개념마다 대표어·같은 뜻의 말과 상위(broader)·관련(related) 관계를 둔다.
# 검색어가 개념에 해당하면 같은 뜻의 말(규정 본문에 실제로 나오는 낱말만)로 넓혀 찾고,
# 상위·하위·관련 개념은 화면에서 바로가기로만 보여 준다(검색 결과를 흐리지 않게).
_ONTO_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ontology.json")
_ONTO: dict = {}
_ONTO_MAX_VARIANTS = 4                              # 같은 뜻의 말로 더 찾는 최대 낱말 수
_ONTO_MAX_ADD = 8                                  # 같은 뜻의 말로 덧붙이는 최대 규정 수


def _onto_key(s: str) -> str:
    return re.sub(r"\s+", "", str(s or "")).lower()


def _onto() -> dict:
    """{'by_id': 개념, 'by_term': 낱말→개념 id, 'children': 상위 id→하위 id} — 파일이 바뀌면 다시 읽는다."""
    try:
        mtime = os.path.getmtime(_ONTO_PATH)
    except OSError:
        return {"by_id": {}, "by_term": {}, "children": {}}
    if _ONTO.get("mtime") != mtime:
        try:
            with open(_ONTO_PATH, encoding="utf-8") as f:
                concepts = json.load(f).get("concepts") or []
        except Exception as e:
            print(f"[onto] 용어 사전 읽기 실패: {e}")
            concepts = []
        by_id, by_term, children = {}, {}, {}
        for c in concepts:
            if not isinstance(c, dict) or not c.get("id") or not c.get("label"):
                continue
            by_id[c["id"]] = c
            for t in [c["label"]] + list(c.get("synonyms") or []):
                by_term.setdefault(_onto_key(t), c["id"])
            if c.get("broader"):
                children.setdefault(c["broader"], []).append(c["id"])
        _ONTO.clear()
        _ONTO.update(mtime=mtime, by_id=by_id, by_term=by_term, children=children)
    return _ONTO


def _onto_concept(word: str):
    """낱말(조사 하나는 떼어 봄)에 해당하는 개념, 없으면 None."""
    o = _onto()
    k = _onto_key(word)
    if not (2 <= len(k) <= 20):
        return None
    cid = o["by_term"].get(k)
    if cid is None:
        k2 = _INT_TAIL_RE.sub("", k)
        if len(k2) >= 2 and k2 != k:
            cid = o["by_term"].get(k2)
    return o["by_id"].get(cid) if cid else None


# 규정 본문에 '국외연수에'처럼 조사가 붙은 꼴로만 나오는 낱말도 '규정에 나오는 말'로 본다
_ONTO_PARTICLES = ("에", "의", "을", "를", "은", "는", "이", "가", "으로", "로", "에서", "과", "와", "도", "만")


def _onto_in_regs(k: str, vocab: set) -> bool:
    if k in vocab or any(k + p in vocab for p in _ONTO_PARTICLES):
        return True
    if len(k) < _ASK_LOOSE_MIN:
        return False
    seen = _QUERY_CORPUS.setdefault("loose", {})     # 띄어 쓴 꼴('산전후 휴가')로만 나오는 말 — 기관별 색인과 함께 비워진다
    if k not in seen:
        seen[k] = any(_ask_count(k, text) or _ask_count(k, at) for _, _, at, text in _ask_chunks())
    return seen[k]


def _onto_variants(c: dict, word: str = "") -> list:
    """개념의 같은 뜻 낱말 중 규정에 실제로 나오는 것. 검색어를 품은 말은
    검색어로 이미 찾히므로 뺀다('연차'로 찾으면 '연차휴가'도 나온다).
    input_only 낱말은 규정에서 다른 뜻으로도 쓰이므로 넓혀 찾는 데 쓰지 않는다
    ('반일'로 찾을 때 농업기계 '반차'까지 끌어오지 않게)."""
    vocab = _query_vocab()
    q = _onto_key(word)
    skip = {_onto_key(t) for t in (c.get("input_only") or [])}
    out = []
    for t in [c["label"]] + list(c.get("synonyms") or []):
        k = _onto_key(t)
        if k == q or (q and q in k) or k in skip or not _onto_in_regs(k, vocab) or t in out:
            continue
        out.append(t)
    return out[:_ONTO_MAX_VARIANTS]


def _int_term_group(t: str) -> list:
    """낱말과 그 같은 뜻의 말들."""
    c = _onto_concept(t)
    return [t] + (_onto_variants(c, t) if c else [])


def _onto_info(c: dict, word: str) -> dict:
    """화면에 보여 줄 개념 정보(같은 말·상위·하위·관련)."""
    o = _onto()
    by_id = o["by_id"]
    labels = lambda ids: [by_id[i]["label"] for i in ids if i in by_id]
    q = _onto_key(word)
    return {"label": c["label"],
            "same": [t for t in [c["label"]] + list(c.get("synonyms") or []) if _onto_key(t) != q],
            "broader": labels([c["broader"]] if c.get("broader") else []),
            "narrower": labels(o["children"].get(c["id"], [])),
            "related": labels(c.get("related") or [])}


def _onto_expand(resp: dict, query: str) -> dict:
    """검색어가 사전의 개념이면 개념 정보를 싣고, 같은 뜻의 말로 찾은 규정을 뒤에 덧붙인다
    (기존 결과의 순서는 그대로). 덧붙인 항목에는 via(찾은 낱말)를 단다."""
    c = _onto_concept(query)
    if not c:
        return resp
    resp["concept"] = _onto_info(c, query)
    variants = _onto_variants(c, query)
    if not variants:
        return resp
    resp["expand_terms"] = [query.strip()] + variants
    s = resp.get("structured")
    if s and not isinstance(s, list):
        return resp
    items = list(s or [])
    present = {_norm_key(_item_title(it)) for it in items}
    added, used = [], []
    for v in variants:
        hits = _catalog_reg_hits(v, present, limit=_ONTO_MAX_ADD)
        for h in hits[:_ONTO_MAX_ADD - len(added)]:
            h["via"] = v
            present.add(_norm_key(h["title"]))
            added.append(h)
            if v not in used:
                used.append(v)
        if len(added) >= _ONTO_MAX_ADD:
            break
    if added:
        # 검색어가 input_only(규정에서는 다른 뜻으로 쓰이는 말, 예: '반차')이면 같은 말로 찾은
        # 규정이 사용자가 뜻한 것이므로 앞에 둔다. 그 밖에는 기존 결과 순서를 그대로 둔다.
        lead = _onto_key(query) in {_onto_key(t) for t in (c.get("input_only") or [])}
        resp["structured"] = (added + items) if lead else (items + added)
        resp["expanded"] = used
    return resp


@app.route("/api/internal/annexes")
def internal_annexes():
    """규정의 별표 목록(자동완성 '여비규정 별표' → 별표 번호 제안). 규정명은 정확히 맞을 때만."""
    reg = _find_reg_exact((request.args.get("name") or "").strip()[:120])
    if not reg:
        return jsonify({"success": True, "title": "", "annexes": [], "forms": []})
    title = reg.get("title", "")
    return jsonify({"success": True, "title": title,
                    "annexes": [_att_brief(it) for it in _att_live(_att_items(reg, "별표"))],
                    "forms": [_att_brief(it) for it in _att_live(_att_items(reg, "별지"))]})


@app.route("/api/internal/search")
def internal_search():
    """사규 MCP로 내규 검색. 결과 텍스트/구조화 데이터를 반환하며,
    본문 속 법령 참조는 프론트엔드에서 법령 조문 조회와 연계한다."""
    # 공백은 하나로, 길이는 _INT_QUERY_MAX 까지 — 공백이 수천 개인 검색어 하나가 규정명 정규식의 되돌아가기로
    # 수십 초 동안 일꾼(GIL)을 붙잡던 것. 커넥터(search_regulations)와 같은 상한.
    query = re.sub(r"\s+", " ", request.args.get("query", "")).strip()[:_INT_QUERY_MAX].strip()
    if not query:
        return jsonify({"error": "검색어를 입력하세요"}), 400
    if len(query) < 2:
        return jsonify({"error": "검색어는 2자 이상 입력하세요"}), 400
    if _stats_limited("search", _SEARCH_PER_MIN):
        return _too_many()

    # "규정명 부칙 제N조" → 부칙은 개정마다 따로 있어 하나로 정할 수 없다 — 본칙 조문으로 바꾸지 않고 전문을 안내
    areg = _int_addenda_ref(query)
    if areg:
        return jsonify({"success": True, "query": query, "tool": "article-ref", "text": "", "structured": [],
                        "name_matches": [], "article_missing": {"title": areg.get("title", ""), "no": "", "addenda": True},
                        "semantic": [], "semantic_available": _semantic_available()})

    # "규정명 제N조" → 그 조문을 바로 보여 준다(뒤에 낱말이 있으면 그 낱말로 강조)
    ref = _int_article_ref(query)
    if ref:
        reg, no, rest = ref
        hit = _int_article_hit(reg, no)
        if not hit:                                # 규정은 있는데 그 조문이 없음 → 원인을 알려 준다(삭제된 조문이면 삭제됐다고)
            gone = _int_deleted_article(reg, no)
            return jsonify({"success": True, "query": query, "tool": "article-ref", "text": "",
                            "structured": [], "name_matches": _name_match_regs(reg.get("title", ""))[:1],
                            "article_missing": {"title": reg.get("title", ""), "no": no,
                                                **({"deleted": True, "note": gone["note"]} if gone else {})},
                            "semantic": [], "semantic_available": _semantic_available()})
        if hit:                                    # 줄인 이름을 고쳐 찾았으면 그 사실도(상태줄에 표시)
            return jsonify({"success": True, "query": query, "tool": "article-ref", "text": "",
                            "structured": [hit], "name_matches": [], "terms": [rest] if rest else [],
                            "article_ref": {"title": reg.get("title", ""), "no": no, **_int_fixed_note(query, reg)},
                            "semantic": [], "semantic_available": _semantic_available()})

    # "규정명 별표N"·"규정명 별지N" → 그 별표(표 내용)·별지 서식을 바로 보여 준다. 번호 없이('여비규정 별표')는
    # 그 규정의 별표 목록(하나뿐이면 그것), 없는 번호는 있는 번호를, 삭제된 것은 삭제됐다고 알려 준다.
    try:
        aref = _int_att_ref(query)
        resp = _int_att_resp(query, *aref) if aref else None
    except ValueError as e:                        # 번호 읽기가 뜻밖에 실패해도 500 이 아니라 일반 검색으로
        print(f"[search] 별표·별지 지정 읽기 실패: {e}")
        resp = None
    if resp:
        return jsonify(resp)

    typed, (query, fixed) = query, _ask_fix(query)  # '징게 기준' → '징계 기준', '법인카드사용제한' → '법인카드 사용제한'
    fx = {"fixed": [{"from": a, "to": b} for a, b in fixed]} if fixed else {}
    try:
        q2, said = _ask_talk(query)                # '부모님 돌아가시면 휴가' → 내규 용어('특별휴가')로 바꿔 찾고 화면에 밝힌다
        if said:
            terms = [t for t in said[:3] if not any(t != x and t in x for x in said[:3])] + [t for t in _int_terms(q2) if t not in said and _word_in_regs(t.lower())]
            man = {_norm_key(m["title"]): m for m in _load_reg_manifest() if m.get("title")}
            hits, have = [], set()
            for x in _ask_related(query, 8):           # 답변에 나온 내규부터
                m = man.get(_norm_key(x["reg"]))
                if m and m["title"] not in have:
                    have.add(m["title"])
                    body = _reg_body_text(m.get("slug", ""))
                    at = re.search(r"^\s*제\s*" + r"\s*조\s*의\s*".join(str(x["art"]).split("의")) + (r"(?!\d)" if "의" in str(x["art"]) else r"\s*조"), body, re.M)
                    hits.append({"title": m["title"], "content": _terms_excerpt(body, at.start() if at else -1), "source": "local",
                                 "revision": m.get("revision", ""), "category": m.get("category", ""), "matched_terms": len(terms)})
            hits += [x for x in _int_terms_hits(terms) if x["title"] not in have]
            if hits:
                return jsonify({"success": True, "query": typed, **fx, "tool": "talk", "text": "", "structured": hits, "name_matches": [],
                                "terms": terms, "fallback": "terms", "talk": said[0],
                                "semantic": _semantic_for_search(query), "semantic_available": _semantic_available()})
    except Exception as e:                         # noqa: BLE001 — 덤 기능이라 실패하면 평소 검색으로
        print(f"[search] 풀어 쓴 말 바꾸기 실패: {type(e).__name__}: {e}")
    resp = _int_text_search(query)
    if isinstance(resp, tuple):                     # (오류 응답, 상태 코드)
        return jsonify(resp[0]), resp[1]
    cq = _int_compact_query(query)
    if cq != query:                                 # '복지 포인트' → '복지포인트'로도 찾아 그 결과를 앞에
        rc = _int_text_search(cq)
        if not isinstance(rc, tuple) and (rc.get("structured") or rc.get("name_matches")):
            resp = _int_merge_compact(resp, rc, cq)
    if fixed:
        resp = {**resp, "query": typed, **fx}
        resp.setdefault("compact", query)           # 화면은 compact 를 검색어로 삼아 조문을 고른다
    return jsonify(resp)


def _J(d):
    """_int_text_search 안의 응답 꾸러미(라우트 밖에서 jsonify 하지 않고 dict 로)."""
    return d


def _int_text_search(query: str):
    """본문·규정명 검색(MCP + 번들 본문). dict, 또는 (오류 dict, 상태 코드)."""
    # 업로드된 개정 내규는 로컬 본문에서 먼저 찾는다(MCP 서버에는 아직 없음)
    local_hits = _local_reg_search(query)

    if not SAGYU_MCP_URL or not _is_bundled():   # 사규 MCP 는 저장소 기관 것이다 — 다른 기관 요청에 섞지 않는다
        # MCP 미설정이어도 번들된 규정 본문으로 자체 검색한다(외부 하드의존 제거).
        return _J(_int_enrich(_local_only_search(query, local_hits), query))
    try:
        cli = _McpClient(SAGYU_MCP_URL)
        cli.initialize()
        tools = cli.list_tools()
        tool = _mcp_pick_search_tool(tools)
        if not tool:
            return ({"error": "사규 MCP에서 사용 가능한 도구가 없습니다."}, 502)
        # 결과 완성도: limit류 인자를 크게 채워 더 많은 규정을 받아옴
        args = _mcp_fill_limits(tool, _mcp_build_args(tool, query), big=50)
        result = cli.call_tool(tool.get("name"), args)
        text = _mcp_extract_text(result)
        structured = result.get("structuredContent") if isinstance(result, dict) else None
        is_error = bool(result.get("isError")) if isinstance(result, dict) else False
        if is_error and not local_hits:
            return ({"error": text or "내규 검색 중 오류가 발생했습니다."}, 502)
        resp = {
            "success": True,
            "query": query,
            "tool": tool.get("name"),
            "arguments": args,
            "text": "" if is_error else text,
            "structured": structured,
            # 명칭 검색 결과(본문 검색과 병행) — 규정명에 검색어가 들어간 내규
            "name_matches": _name_match_regs(query),
            # 의미 검색(임베딩) — 어휘가 달라 키워드로 못 찾는 조문을 보완
            "semantic": _semantic_for_search(query),
            "semantic_available": _semantic_available(),
        }
        merged = _merge_local_hits(resp, local_hits)
        # MCP·로컬 결과에 없는 규정을 번들 본문으로 보강(결과 뒤에 덧붙임 —
        # MCP 순위는 유지). MCP 가 놓친 규정의 커버리지만 채운다.
        # 규정명이 맞는 내규(name_matches)도 카드로 넣는다: 명칭 칩에만 두면 '여비'로 찾을 때
        # 여비규정 본문이 결과 카드에서 빠진다(MCP 미연결 경로와도 같은 결과가 되게).
        present = {_norm_key(_item_title(it)) for it in (merged.get("structured") or [])}
        cat = _catalog_reg_hits(query, present)
        if cat:
            merged["structured"] = (merged.get("structured") or []) + cat
        return _J(_int_enrich(merged, query))
    except (req_lib.exceptions.Timeout,
            req_lib.exceptions.ConnectionError) as e:
        # MCP 서버가 죽어도 번들된 규정 본문으로 계속 검색되도록 한다
        return _J(_int_enrich(_local_only_search(
            query, local_hits, f"사규 MCP 서버 연결 실패: {_safe_err(e)}"), query))
    except Exception as e:
        _log_exc()
        return _J(_int_enrich(_local_only_search(query, local_hits, _safe_err(e)), query))


# 띄어 쓴 검색어('복지 포인트'·'시간외 근무'·'여비 규정') — 붙여 쓴 말이 규정명이거나 용어 사전 개념이거나
# 규정에 실제로 나오는 낱말이면 그 말로도 찾아 앞에 둔다. 예전엔 낱말로 나눠 찾는 길로 빠져 정답 규정이 밀렸다.
_INT_COMPACT_MAX_WORDS = 3


def _int_compact_query(query: str) -> str:
    q = re.sub(r"\s+", " ", str(query or "")).strip()
    if " " not in q or len(q.split(" ")) > _INT_COMPACT_MAX_WORDS:
        return q
    c = q.replace(" ", "")
    if not (2 <= len(c) <= 20) or not re.fullmatch(r"[가-힣A-Za-z0-9＆&·]+", c):
        return q
    if _find_reg_exact(c) or _onto_concept(c):
        return c
    if c.lower() in _query_vocab() and _int_compact_regs(c) >= _INT_COMPACT_MIN_REGS:
        return c                                    # 드문 낱말('징계종류' 2곳)은 낱말로 나눠 찾는 편이 낫다
    return q


_INT_COMPACT_MIN_REGS = 3
_INT_COMPACT_CNT: dict = {}


def _int_compact_regs(c: str) -> int:
    """붙여 쓴 말이 본문에 나오는 규정 수(공백 무시)."""
    key = (c, len(_load_reg_manifest()))
    if key not in _INT_COMPACT_CNT:
        n = 0
        for m in _load_reg_manifest():
            if c in re.sub(r"\s+", "", _reg_body_text(m.get("slug", "")) or ""):
                n += 1
        if len(_INT_COMPACT_CNT) > 500:
            _INT_COMPACT_CNT.clear()
        _INT_COMPACT_CNT[key] = n
    return _INT_COMPACT_CNT[key]


def _int_merge_compact(resp: dict, rc: dict, cq: str) -> dict:
    """붙여 쓴 말(cq)의 결과를 앞에, 원래 결과 중 거기 없는 규정을 뒤에. 카드 조문은 cq(와 같은 말)로 고른다."""
    out = dict(rc)
    out["query"] = resp.get("query") or rc.get("query")
    out["compact"] = cq
    have = {_norm_key(_item_title(it)) for it in (rc.get("structured") or [])}
    rest = [it for it in (resp.get("structured") or []) if _norm_key(_item_title(it)) not in have]
    if isinstance(rc.get("structured"), list) or not rc.get("structured"):
        out["structured"] = list(rc.get("structured") or []) + rest
    nm, seen = [], set()
    for x in (rc.get("name_matches") or []) + (resp.get("name_matches") or []):
        k = _norm_key(x.get("title", "") if isinstance(x, dict) else str(x))
        if k not in seen:
            seen.add(k)
            nm.append(x)
    out["name_matches"] = nm
    for k in ("fallback", "terms"):               # 화면은 compact 를 검색어로 삼아 평소처럼 조문을 고르고 정렬한다
        out.pop(k, None)
    if not rc.get("expand_terms"):
        out.pop("expand_terms", None)
    for k in ("form_hits", "semantic"):
        if not out.get(k) and resp.get(k):
            out[k] = resp[k]
    return out


@app.route("/api/internal/compare")
def internal_compare():
    """내규 이전 판과 현행 본문 — 화면의 '이전 판과 비교'(조문 단위 신구 대비는 화면에서). ?name=규정명&i=이력 번호(0=직전 판)"""
    name = (request.args.get("name") or "").strip()[:120]
    if not name:
        return jsonify({"error": "name 파라미터가 필요합니다"}), 400
    m = _find_reg_exact(name) or _find_reg_original(name)
    if not m:
        return jsonify({"error": "해당 규정을 찾을 수 없습니다."}), 404
    vers = _prev_versions(m)
    if not vers:
        return jsonify({"success": True, "title": m.get("title", name), "versions": [],
                        "error": "이전 판 본문이 남아 있지 않습니다."})
    if vers[0].get("alio"):                              # 범용(ALIO 기관) — 화면이 /api/org/compare 로 다시 부른다
        return jsonify({"success": True, "alio": True, "title": m.get("title", name), "versions": vers})
    try:
        i = int(request.args.get("i", vers[0]["i"]))
    except (TypeError, ValueError):
        return jsonify({"error": "i 값이 올바르지 않습니다."}), 400
    h = next((x for x in vers if x["i"] == i), None)
    if not h:
        return jsonify({"error": "그 이력에는 이전 판 본문이 없습니다."}), 404
    slug = m.get("slug", "")
    rel = str(m["history"][i]["text"]).replace("\\", "/")
    if not rel.startswith("prev/") or ".." in rel or not slug:
        return jsonify({"error": "이전 판 경로가 올바르지 않습니다."}), 400
    try:
        with open(os.path.join(REG_DIR, slug, rel), encoding="utf-8", errors="replace") as f:
            old = f.read()
    except OSError:
        return jsonify({"error": "이전 판 본문 파일을 찾지 못했습니다."}), 404
    new = _reg_body_text(slug) or ""
    return jsonify({"success": True, "title": m.get("title", name), "versions": vers,
                    "old": {"i": i, "revision": h["revision"], "replaced_at": h["replaced_at"], "text": old},
                    "new": {"revision": m.get("revision", ""), "text": new}})


def _src_warn(text: str) -> str:
    """원본 파일 문제(스캔본·조 제목만·깨진 글자) 알림 — 고치지 않고 화면에 알리기만."""
    try:
        import alio
        return alio.src_warn(text)
    except Exception:                                    # noqa: BLE001
        return ""


@app.route("/api/internal/doc")
def internal_doc():
    """내규 전문 조회 — 규정명을 질의로 MCP를 호출해 해당 규정의 전문 텍스트 반환."""
    name = request.args.get("name", "").strip()
    doc_id = request.args.get("id", "").strip()
    if not name:
        return jsonify({"error": "name 파라미터가 필요합니다"}), 400

    # 업로드로 등록된 개정 내규는 로컬 본문을 최신본으로 사용(MCP 왕복 없음)
    m_local = _find_reg_original(name)
    local_text = _local_reg_text(m_local.get("slug", "")) if m_local else ""
    if local_text and m_local.get("uploaded_at"):
        return jsonify({"success": True, "name": m_local.get("title", name),
                        "tool": "local-upload", "is_full": True,
                        "text": local_text, "structured": None,
                        "source": "upload", "revision": m_local.get("revision", ""),
                        "uploaded_at": m_local.get("uploaded_at", ""), "prev": _prev_versions(m_local),
                        "refresh": bool(m_local.get("ref"))})

    # 정확한 규정명이 로컬(번들/업로드)에 있으면 그 본문을 MCP보다 우선한다.
    # 외부 MCP의 유사명 검색이 '감사규정' → '감사규정 시행세칙'처럼 접두어가
    # 같은 다른 규정으로 잘못 연결하는 것을 원천 차단한다(업로드 개정본은 위에서 처리).
    m_exact = _find_reg_exact(name)
    if m_exact:
        body = _reg_body_text(m_exact.get("slug", ""))
        if body and len(body) >= 40:
            return jsonify({"success": True, "name": m_exact.get("title", name),
                            "tool": "local-html", "is_full": True,
                            "text": body, "structured": None, "source": "local", "warn": _src_warn(body),
                            "revision": m_exact.get("revision", ""), "prev": _prev_versions(m_exact)})

    # 번들된 규정 HTML 본문으로 전문을 구성(오프라인/무MCP 리더 지원).
    def _local_doc():
        if not m_local:
            return None
        body = _reg_body_text(m_local.get("slug", ""))
        if not body or len(body) < 40:
            return None
        return {"success": True, "name": m_local.get("title", name),
                "tool": "local-html", "is_full": True,
                "text": body, "structured": None, "source": "local", "warn": _src_warn(body),
                "revision": m_local.get("revision", ""), "prev": _prev_versions(m_local)}

    if not SAGYU_MCP_URL or not _is_bundled():
        doc = _local_doc()
        if doc:
            return jsonify(doc)
        if not m_local:                            # 이름이 모호하거나 없는 규정 — 아무 규정이나 열지 않는다
            rr = _resolve_reg(name)
            msg = (f"이름이 비슷한 내규가 여러 개입니다: {', '.join(rr['cands'][:6])}. 정확한 규정명으로 여세요."
                   if rr["how"] == "ambiguous" else f"'{name[:60]}' 내규를 찾지 못했습니다. "
                   + (f"비슷한 이름: {', '.join(rr['cands'][:6])}" if rr["cands"] else "규정명을 확인하세요."))
            return jsonify({"error": msg, "candidates": rr["cands"][:8]}), 404
        return jsonify({"error": "사규 MCP 서버가 설정되지 않았습니다(SAGYU_MCP_URL)."}), 503
    try:
        cli = _McpClient(SAGYU_MCP_URL)
        cli.initialize()
        tools = cli.list_tools()
        # 전문 조회 도구 우선 → 없으면 검색 도구 폴백
        doc_tool = _mcp_pick_doc_tool(tools)
        if doc_tool:
            args = _mcp_build_doc_args(doc_tool, name, doc_id)
            tool = doc_tool
        else:
            tool = _mcp_pick_search_tool(tools)
            if not tool:
                return jsonify({"error": "사규 MCP에서 사용 가능한 도구가 없습니다."}), 502
            args = _mcp_build_args(tool, name)
        result = cli.call_tool(tool.get("name"), args)
        text = _mcp_extract_text(result)
        structured = result.get("structuredContent") if isinstance(result, dict) else None
        if isinstance(result, dict) and result.get("isError"):
            doc = _local_doc()                       # MCP 오류 시 번들 본문으로
            if doc:
                return jsonify(doc)
            return jsonify({"error": text or "내규 전문 조회 중 오류가 발생했습니다."}), 502
        # MCP 가 빈 응답이면 번들 본문으로 보완
        if not (text or "").strip() and not structured:
            doc = _local_doc()
            if doc:
                return jsonify(doc)
        return jsonify({"success": True, "name": name, "tool": tool.get("name"),
                        "is_full": bool(doc_tool), "text": text, "structured": structured})
    except req_lib.exceptions.Timeout:
        doc = _local_doc()
        if doc:
            return jsonify(doc)
        return jsonify({"error": "사규 MCP 서버 응답 시간 초과"}), 504
    except Exception as e:
        doc = _local_doc()
        if doc:
            doc["mcp_error"] = str(e)
            return jsonify(doc)
        return jsonify({"error": f"내규 전문 조회 오류: {_safe_err(e)}"}), _err_status(e)


# ── 내규 전체 목록 (사이드바 트리용) ──────────────────────────────────────
_MCP_LIST_HINTS = ("list", "목록", "all", "전체", "index", "catalog", "browse", "리스트")

def _mcp_pick_list_tool(tools: list):
    """전체 목록 조회 도구 우선 선택(list/목록/index 등). 없으면 None."""
    def score(t):
        blob = (str(t.get("name", "")) + " " + str(t.get("description", ""))).lower()
        s = 0
        if any(k in blob for k in _MCP_LIST_HINTS): s += 4
        if any(k in blob for k in _MCP_RULE_HINTS): s += 2
        if "search" in blob or "검색" in blob or "get" in blob: s -= 1
        return s
    if not tools:
        return None
    ranked = sorted(tools, key=score, reverse=True)
    return ranked[0] if score(ranked[0]) > 0 else None


# 규정명으로 볼 수 있는 접미어 (목록 추출용)
_RULE_NAME_SUFFIX = ("정관", "규정", "규칙", "예규", "지침", "세칙", "기준",
                     "요령", "매뉴얼", "메뉴얼", "지시", "훈령", "방침", "계획")
# 규정명에 있으면 문장·설명 조각으로 판단(제외)
_RULE_NAME_BAD = ("예시", "이하", "한다", "말한다", "된다", "따른다", "이란",
                  "삭제", "추가", "신설", "경우", "다음", "또는", "관리번호",
                  "에 따라", "에 따른", "하는 것",
                  # 본문·부칙에서 딸려오는 설명형 조각(규정명이 아님)
                  "관련", "참고", "제반", "별칙", "시행일", "각종", "상기", "해당")
# 규정명 앞머리에 "수식어 + 공백"으로 오면 조각으로 판단(예: "동 규정", "위 규정").
# 공백을 요구하므로 '위임전결규정'·'위원회운영규정' 등은 영향받지 않음.
_RULE_FRAG_PREFIX_RE = re.compile(r"^(?:해당|상기|동|본|위|기타|다음|각|별첨|별표|별지)\s+\S")
# 선행 불릿/리스트 마커 (반복 제거)
_RULE_MARKER_RE = re.compile(
    r"^\s*(?:\[\d+\]|\d+\s*[.)]|[가-힣]\s*[.)]|[①-⑳㉠-㉭]|"
    r"[-–—*○◯●■□▪▶▷◆◇◦·•※☆★✓❍→▶️])\s*")
# 정관은 기관당 1개 — 옛 명칭/약칭 등 본문 인용에서 딸려오는 정관명은 제외(기관 설정의 옛 명칭·약칭)
_STALE_ORG_TOKENS = tuple(dict.fromkeys([*ORG["stale_names"], ORG["short"]] if ORG["short"] != ORG["name"] else ORG["stale_names"]))

def _norm_rule_name(nm: str) -> str:
    """규정명 후보 정규화 — 주석 괄호/마커/예시 라벨 제거."""
    if not nm:
        return ""
    nm = nm.strip()
    # 선행 불릿/마커 반복 제거(■ □ ○ 가) 1) ① 등)
    for _ in range(4):
        new = _RULE_MARKER_RE.sub("", nm)
        if new == nm:
            break
        nm = new.strip()
    nm = nm.strip("《》「」『』[]•·-*").strip()
    # "… 예시:" / "… 예:" 라벨 앞부분 제거
    nm = re.sub(r"^.*?(?:예시|보기|예)\s*[:：]\s*", "", nm).strip()
    # 첫 괄호/따옴표/마커/콜론 이후 잘라 제목 stem 만 취득
    nm = re.split(r"[(（「『《》」』:：\"'”“]", nm)[0].strip()
    # 접속/조사 꼬리 정리
    nm = re.sub(r"\s*(?:및|또는|와|과|의)\s*$", "", nm).strip()
    return nm

def _is_valid_rule_name(nm: str) -> bool:
    if not nm or not (3 <= len(nm) <= 40):
        return False
    if nm in _RULE_NAME_SUFFIX:            # 맨 접미어(일반명사)
        return False
    if not nm.endswith(_RULE_NAME_SUFFIX):
        return False
    if any(bad in nm for bad in _RULE_NAME_BAD):
        return False
    # 수식어 + 공백으로 시작하는 조각("동 규정", "위 규정" 등) 제외
    if _RULE_FRAG_PREFIX_RE.match(nm):
        return False
    if re.search(r"[.。]", nm):
        return False
    # 정관: 옛 명칭·약칭 인용은 실제 내규가 아님
    if nm.endswith("정관") and any(tok in nm for tok in _STALE_ORG_TOKENS):
        return False
    return True

def _extract_rule_names(text: str, structured) -> list:
    """MCP 응답(구조화/텍스트)에서 서로 다른 규정명 목록을 정규화·검증하여 추출."""
    names = []
    seen = set()
    def add(raw):
        nm = _norm_rule_name(raw)
        if not _is_valid_rule_name(nm):
            return
        key = nm.replace(" ", "")          # 띄어쓰기 차이 중복 제거
        if key in seen:
            return
        seen.add(key); names.append(nm)
    if isinstance(structured, list):
        for it in structured:
            if isinstance(it, dict):
                add(it.get("title") or it.get("name") or it.get("규정명") or it.get("제목"))
            elif isinstance(it, str):
                add(it)
    if text:
        # 1) 《규정명》 / 「규정명」 마커
        for m in re.findall(r"[《「『]\s*([^》」』\n]{2,60})\s*[》」』]", text):
            add(m)
        # 2) 접미어로 끝나는 짧은 라인 (목록 텍스트)
        for line in text.splitlines():
            t = re.sub(r"^\s*(?:\[\d+\]|\d+[.)]|[-*○·•])\s*", "", line).strip()
            if 3 <= len(t) <= 40 and t.endswith(_RULE_NAME_SUFFIX):
                add(t)
    return names


# 내규 목록 캐시 (전체 수집 비용이 크므로 10분 캐시)
_INTERNAL_LIST_CACHE: dict = {"names": None, "ts": 0.0}
# 광역 검색 시드 (규정 접미어 + 행정 도메인 키워드)
_LIST_SEED_TERMS = _RULE_NAME_SUFFIX + (
    "인사", "보수", "복무", "여비", "회계", "재무", "예산", "자금", "계약", "감사",
    "보안", "정보", "개인정보", "연구", "기술", "사업", "조직", "위임전결", "이사회",
    "교육", "출장", "자산", "물품", "복리후생", "윤리", "성과", "용역", "공사", "안전",
    "채용", "급여", "휴가", "징계", "위원회", "직제", "문서", "정관", "특허", "발명",
)

def _mcp_fill_limits(tool, args, big=1000):
    """도구 스키마의 limit/size/count/display류 숫자 인자를 크게 채운다."""
    props = (tool.get("inputSchema") or tool.get("input_schema") or {}).get("properties") or {}
    for k, p in props.items():
        kl = k.lower()
        ty = p.get("type")
        isnum = ty in ("integer", "number") or (isinstance(ty, list) and ("integer" in ty or "number" in ty))
        if isnum and any(x in kl for x in ("limit", "size", "count", "max", "per", "display", "top", "num", "rows")):
            args.setdefault(k, big)
    return args

def _mcp_page_key(tool):
    props = (tool.get("inputSchema") or {}).get("properties") or {}
    for k in props:
        kl = k.lower()
        if any(x in kl for x in ("page", "offset", "cursor", "start", "skip")):
            return k
    return None

def _harvest_internal_names(cli, tools):
    """가능한 많은 규정명을 수집 — 목록도구(페이지네이션) + 광역 검색."""
    names, seen = [], set()
    def add(nm_list):
        for nm in nm_list:
            if nm not in seen:
                seen.add(nm); names.append(nm)
    def call_names(tool, extra):
        args = _mcp_fill_limits(tool, dict(extra))
        res = cli.call_tool(tool.get("name"), args)
        return _extract_rule_names(_mcp_extract_text(res),
                                   res.get("structuredContent") if isinstance(res, dict) else None)

    calls = 0
    MAX_CALLS = 45
    # 1) 목록 도구 (있으면) — 페이지네이션
    list_tool = _mcp_pick_list_tool(tools)
    if list_tool:
        props = (list_tool.get("inputSchema") or {}).get("properties") or {}
        required = (list_tool.get("inputSchema") or {}).get("required") or []
        base = {}
        for k in required:
            if props.get(k, {}).get("type") == "string":
                base[k] = "규정"   # 필수 질의가 있으면 광역어
        pk = _mcp_page_key(list_tool)
        for pg in range(0, 20):
            if calls >= MAX_CALLS: break
            extra = dict(base)
            if pk is not None:
                extra[pk] = (pg + 1) if "page" in pk.lower() else pg * 100
            before = len(seen)
            try:
                add(call_names(list_tool, extra)); calls += 1
            except Exception as e:
                print(f"[list] 목록도구 오류(p={pg}): {e}"); break
            if pk is None or len(seen) == before:
                break   # 페이지 파라미터 없음 또는 더 이상 증가 없음

    # 2) 검색 도구로 광역 수집(부족하거나 목록도구 없을 때)
    stool = _mcp_pick_search_tool(tools)
    if stool and len(names) < 140:
        dry = 0
        for q in _LIST_SEED_TERMS:
            if calls >= MAX_CALLS: break
            before = len(seen)
            try:
                add(call_names(stool, _mcp_build_args(stool, q))); calls += 1
            except Exception:
                pass
            dry = dry + 1 if len(seen) == before else 0
    # 파일명(규정명) 기준 정렬 — 한글 사전순
    names.sort(key=lambda n: (n or "").strip())
    print(f"[internal-list] 수집 {len(names)}건 (calls={calls})")
    return names


# 원본(정관/규정/규칙/세칙/예규/매뉴얼) 분류 표시 순서
_REG_CAT_ORDER = ("정관", "규정", "규칙", "세칙", "예규", "매뉴얼")


# ── 내규 체계도(상하관계) ─────────────────────────────────────────────────
# 상위 내규는 각 규정 제1조(목적)에 적힌 근거 내규로 판단한다
# (예: "이 규칙은 「복무규정」 제N조에 따라…" → 복무규정의 하위). 시행세칙은 이름으로도 연결한다.
# 근거가 적혀 있지 않은 내규는 같은 단계(규정·규칙·예규) 묶음 아래에 둔다.
_REG_TIER = {"정관": 0, "규정": 1, "규칙": 2, "세칙": 2, "예규": 3, "매뉴얼": 3}
_HIER_CACHE: dict = {"sig": None, "data": None}


def _reg_purpose_text(slug: str) -> str:
    import naegyu_chunks as _rc
    try:
        for i, ch in enumerate(_rc.iter_chunks([slug])):
            if str(ch.get("no")) == "1" or i >= 3:
                return ch.get("text", "")[:600]
    except Exception:
        pass
    return ""


def _reg_hierarchy() -> list:
    man = _load_reg_manifest()
    sig = tuple((m.get("slug"), m.get("revision")) for m in man)
    if _HIER_CACHE["sig"] == sig and _HIER_CACHE["data"] is not None:
        return _HIER_CACHE["data"]
    norm = lambda t: re.sub(r"\s+", "", t or "")
    by_title = {m.get("title", ""): m for m in man if m.get("title")}
    # 긴 이름부터 찾아 '보수규정'이 '임원보수규정' 안에서 잘못 잡히지 않게 한다
    names = sorted(by_title, key=len, reverse=True)
    short = {t: norm(t).replace(norm(_cur_org_name()), "") for t in names}
    nodes = []
    for t, m in by_title.items():
        cat = (m.get("category") or "기타").strip()
        tier = _REG_TIER.get(cat, 3)
        head = norm(_reg_purpose_text(m.get("slug", "")))
        head = head.replace(norm(t), "", 1)               # 청크 앞머리의 자기 이름 제거
        found = []                                         # (본문 위치, 이름)
        for x in names:
            sx = short[x]
            if x == t or len(sx) < 3 or sx not in head:
                continue
            found.append((head.index(sx), x))
            head = head.replace(sx, "\0" * len(sx))       # 위치는 유지하고 짧은 이름이 다시 잡히지 않게
        refs = [x for _, x in sorted(found)]
        mt = re.match(r"(.+?)\s*시행세칙$", t)
        if mt and mt.group(1) in by_title and mt.group(1) not in refs:
            refs.insert(0, mt.group(1))
        # 상위: 목적 조문에 먼저 나오는 더 높은 단계의 내규. 같은 단계는 규칙 이하에서만 인정
        # (규정끼리는 서로 근거를 들어도 대등한 관계로 본다 — 예: 인사규정 ↔ 직제규정)
        def _ok(r):
            rt = _REG_TIER.get(by_title[r].get("category", ""), 3)
            return rt < tier or (rt == tier and tier >= 2)
        parent = next((r for r in refs if _ok(r)), "")
        nodes.append({"title": t, "category": cat, "revision": (m.get("revision") or "").strip(),
                      "parent": parent, "related": [r for r in refs if r != parent]})
    # 순환 방지: 조상 사슬에 자신이 다시 나오면 연결을 끊는다
    par = {n["title"]: n["parent"] for n in nodes}
    for n in nodes:
        seen, cur = {n["title"]}, n["parent"]
        while cur:
            if cur in seen:
                n["parent"] = ""
                par[n["title"]] = ""
                break
            seen.add(cur)
            cur = par.get(cur, "")
    _HIER_CACHE.update(sig=sig, data=nodes)
    return nodes


@app.route("/api/internal/hierarchy")
def internal_hierarchy():
    """내규 체계도: [{title, category, revision, parent, related}] — parent 가 비면 단계 묶음 아래."""
    try:
        nodes = _reg_hierarchy()
    except Exception as e:
        print(f"[hier] 실패: {_redact(str(e))}")
        return jsonify({"success": False, "error": "체계도를 만들지 못했습니다.", "nodes": []}), 500
    return jsonify({"success": True, "count": len(nodes), "linked": sum(1 for n in nodes if n["parent"]),
                    "nodes": nodes})


def _reg_data_status(man: list) -> dict:
    """내규 데이터 기준 — 업로드·ALIO 자동 동기화가 남긴 반영 시각 중 가장 늦은 것.
    화면이 '언제 기준 자료인지' 보여 주는 데 쓴다. 올린 사람 이름은 싣지 않는다."""
    last = max((m for m in man if (m.get("uploaded_at") or "").strip()),
               key=lambda m: m["uploaded_at"].strip(), default=None)
    if not last:
        return {"updated_at": "", "updated_title": "", "updated_count": 0}
    day = last["uploaded_at"].strip()[:10]
    same_day = sum(1 for m in man if (m.get("uploaded_at") or "").strip()[:10] == day)
    return {"updated_at": last["uploaded_at"].strip()[:16],
            "updated_title": (last.get("title") or "").strip(),
            "updated_count": same_day}


@app.route("/api/internal/list")
def internal_list():
    """내규 전체 목록 — 업로드 원본(regulations_manifest.json)을 기준으로 제공.

    MCP 검색 텍스트에서 이름을 수집하면 본문에 인용된 정부 지침·법령까지 섞이므로,
    실제 내규 원본 파일 목록을 정본으로 쓴다. 원본이 없을 때만 MCP 수집으로 대체.
    """
    man = _load_reg_manifest()
    if man:
        items, seen = [], set()
        for m in man:
            t = (m.get("title") or "").strip()
            if not t or _norm_key(t) in seen:
                continue
            seen.add(_norm_key(t))
            items.append({"title": t,
                          "category": (m.get("category") or "기타").strip(),
                          "revision": (m.get("revision") or "").strip(),
                          "slug": m.get("slug", "")})
        order = {c: i for i, c in enumerate(_REG_CAT_ORDER)}
        items.sort(key=lambda x: (order.get(x["category"], 99), x["title"]))
        return jsonify({"success": True, "count": len(items),
                        "names": [x["title"] for x in items],
                        "items": items, "source": "originals",
                        "categories": list(_REG_CAT_ORDER),
                        "data_status": _reg_data_status(man)})
    # ── 원본 목록이 없을 때만 MCP 수집(하위 호환) ──
    if not SAGYU_MCP_URL:
        return jsonify({"error": "사규 MCP 서버가 설정되지 않았습니다(SAGYU_MCP_URL)."}), 503
    force = request.args.get("t", "")  # 캐시 무시용 파라미터
    if not force and _INTERNAL_LIST_CACHE["names"] and (time.time() - _INTERNAL_LIST_CACHE["ts"] < 600):
        nm = _INTERNAL_LIST_CACHE["names"]
        return jsonify({"success": True, "count": len(nm), "names": nm, "cached": True,
                        "source": "mcp"})
    try:
        cli = _McpClient(SAGYU_MCP_URL)
        cli.initialize()
        tools = cli.list_tools()
        names = _harvest_internal_names(cli, tools)
        if names:
            _INTERNAL_LIST_CACHE["names"] = names
            _INTERNAL_LIST_CACHE["ts"] = time.time()
        return jsonify({"success": True, "count": len(names), "names": names,
                        "source": "mcp"})
    except req_lib.exceptions.Timeout:
        return jsonify({"error": "사규 MCP 서버 응답 시간 초과"}), 504
    except Exception as e:
        _log_exc()
        return jsonify({"error": f"내규 목록 조회 오류: {_safe_err(e)}"}), _err_status(e)


@app.route("/api/ping")
def ping():
    """서버 생존 확인 - 빠른 응답 (법제처 API 호출 없음)"""
    return jsonify({"server": True, "ok": True})


@app.route("/api/law_check")
def law_check():
    """법제처 API 연결 확인 - 별도 비동기 호출용"""
    if not OC:
        return jsonify({"law_api": False,
                        "message": "법제처 OC 키(환경변수 LAW_OC)가 설정되지 않았습니다."})
    try:
        # 1) JSON 검색 확인 (기본)
        data = _law_get_json(
            {"target": "law", "query": "농지법", "display": "1"},
            timeout=(5, 15),
        )
        message = data.get("LawSearch", {}).get("message", "")
        if message:
            return jsonify({"law_api": False, "message": f"법제처 응답 메시지: {message}"})

        laws = data.get("LawSearch", {}).get("law")
        if laws:
            return jsonify({"law_api": True})

        # 2) JSON 결과가 비어 있으면 XML 조회로 재검증
        root = _law_get_xml(
            "lawSearch.do",
            {"target": "law", "query": "농지법", "display": "1"},
            timeout=(5, 15),
        )
        has_result = bool(root.findall(".//law") or root.findall(".//법령"))
        return jsonify({"law_api": has_result})
    except Exception as e:
        return jsonify({"law_api": False, "message": _safe_err(e)})


@app.route("/api/debug/law")
def debug_law_xml():
    if os.environ.get("DEBUG_ENDPOINTS") != "1":
        return jsonify({"error": "not found"}), 404
    name = request.args.get("name", "").strip()
    mst  = request.args.get("mst", "").strip()
    try:
        if name:
            mst = _get_mst(name)
        if not mst:
            return "mst 또는 name 파라미터 필요", 400
        for param in ("MST", "ID"):
            r = req_lib.get(f"{BASE}/lawService.do",
                            params={"OC": OC, "target": "law", "type": "XML", param: mst},
                            headers=HEADERS, timeout=15, verify=_LAW_CA)
            text = _decode(r.content)
            if "없습니다" not in text:
                return Response(text, mimetype="text/xml; charset=utf-8")
        return Response(text, mimetype="text/xml; charset=utf-8")
    except Exception as e:
        return _safe_err(e), 500                         # 예외 글에 OC 키가 든 주소가 담긴다


# ── 내규 질의응답 — 찾은 조문 안에서만 답하고, 인용이 실제 조문에 있는지 서버가 확인한다 ────────────
# 사용자 AI 설정의 키로만 AI 를 부른다(서버 키 미사용). 키가 없으면 관련 조문만 돌려준다.
_ASK_CHUNKS = None
_ASK_DF = _LruDict(5000)                 # 낱말 → 그 낱말이 든 조문 수(스레드 안전·개수 상한 — 다른 요청이 비워도 KeyError 없음)
_ASK_STOP = {"어떻게", "얼마", "얼마나", "언제", "언제까지", "무엇", "뭔가요", "뭐야", "되나요", "되나", "가능", "가능한가요",
             "있나요", "있어요", "있는지", "없나요", "하나요", "해야", "하는", "알려줘", "알려주세요", "궁금", "궁금해요",
             "경우", "때", "우리", "제가", "저는", "그럼", "그리고", "어디", "누가", "어떤", "무슨", "몇", "인가요"}
_ASK_SYSTEM = (
    "당신은 {org} 직원의 내규 질문에 답하는 도우미입니다. "
    "아래에 [A1]·[A2]… 번호를 붙인 우리 기관 내규 조문만 근거로 씁니다. "
    "조문에 없는 내용은 추측하거나 일반 상식·법령으로 채우지 마세요. 조문으로 답할 수 없으면 found 를 false 로 두고 "
    "answer 에 '제시된 조문에서 답을 찾지 못했다'는 취지와 확인할 곳(담당 부서)을 짧게 씁니다.\n"
    "답할 수 있으면 answer 를 직원이 바로 따라 할 수 있게 다음 순서의 마크다운으로 씁니다(각 부분은 해당할 때만):\n"
    "1) 첫 줄: 질문에 대한 결론 1~2문장(**굵게** 가능).\n"
    "2) '## 자세히': 요건·절차·기한·금액·예외를 '- ' 목록으로. 문장 끝에 근거 조문 번호를 [A1] 처럼 붙입니다.\n"
    "3) '## 이렇게 하세요': 신청·승인·제출 등 실제 할 일이 있으면 '1. ' 번호 목록으로.\n"
    "숫자(일수·금액·횟수·기한)는 조문에 적힌 그대로 옮기고, 조문에 없는 숫자는 쓰지 마세요. 전체 900자 이내로 씁니다.\n"
    "citations 에는 답의 근거가 된 조문 번호(id)와, 그 조문에서 그대로 복사한 핵심 문장(quote, 120자 이내)을 넣습니다. "
    "quote 는 조문 원문과 글자가 같아야 하며 고쳐 쓰지 마세요. 해석이 갈리거나 예외가 있으면 caution 에 한 문장으로 적습니다. "
    'JSON 만 반환하세요: {"found": true|false, "answer": "...", "citations": [{"id": "A1", "quote": "..."}], "caution": "..."}'
)


def _build_ask_chunks(rc) -> list:
    """조문 검색 색인 — (규정명, 조문 번호, 조문 제목, 글) 목록(상용구 조문 제외). rc 는 naegyu_chunks(또는 그 사본)."""
    return [(c["title"], str(c["no"]), c["art_title"] or "", c["text"])
            for c in rc.iter_chunks(max_chars=4000) if not c["boiler"]]


def _ask_chunks() -> list:
    global _ASK_CHUNKS
    if _ASK_CHUNKS is None:
        try:
            d = _derived_current(build=True)         # 저장해 둔 색인(규정 파일 지문이 같을 때만) — 없으면 만들고 저장
            if d is not None and _ASK_CHUNKS is None:
                _ASK_CHUNKS = d["chunks"]
        except Exception as e:                       # noqa: BLE001 — 저장본을 못 쓰면 예전처럼 그 자리에서 만든다
            print(f"[derived] 저장 색인 사용 실패: {type(e).__name__}: {e}")
    if _ASK_CHUNKS is None:
        try:
            import naegyu_chunks as reg_chunks
            _ASK_CHUNKS = _build_ask_chunks(reg_chunks)
        except Exception as e:
            print(f"[ask] 조문 색인 실패: {e}")
            _ASK_CHUNKS = []
    return _ASK_CHUNKS


def _ask_norm(t: str) -> str:
    return re.sub(r"[\s·ㆍ·「」『』\"'“”‘’/]", "", str(t or ""))      # '/'는 별표 칸 구분(붙일 때 넣은 것)


_ASK_LOOSE_MIN = 4                                 # 이보다 짧은 말('이사'·'공가')은 붙여 읽으면 다른 낱말 사이에 걸린다


def _ask_loose(text: str) -> str:
    """띄어쓰기·가운뎃점을 뺀 글 — '산전후 휴가'·'산전·후 휴가'·'시간외 근무'를 붙여 쓴 말로도 찾게."""
    for ch in (" ", "\n", "·", "ㆍ", "‧", "․", "･"):
        text = text.replace(ch, "")
    return text


_ASK_INSIDE = {"사직원": re.compile(r"종\s*사직원")}


def _ask_count(t: str, text: str, loose: str | None = None) -> int:
    """글에 그 말이 나온 횟수. 네 글자 이상이면 띄어 쓴 꼴도 센다(loose: 미리 구한 _ask_loose(text))."""
    n = text.count(t)
    if n and t in _ASK_INSIDE:                       # '종사직원' 속의 '사직원'은 그 말이 아니다
        n -= min(n, len(_ASK_INSIDE[t].findall(text)))
    if n or len(t) < _ASK_LOOSE_MIN:
        return n
    return (_ask_loose(text) if loose is None else loose).count(t)


def _ask_syn_weight(t: str, q: str) -> float:
    """질문에 적은 말은 1, 용어 사전으로 넓힌 말은 0.6 — 그 말을 그대로 쓴 조문이 같은 뜻의 말만 있는 조문보다 앞서게."""
    return 1.0 if t in q or t in _ask_loose(q) else 0.6


# 질문 낱말에서 더 떼어 낼 동사 꼴·끝말('이월할'→이월, '결제해도'→결제, '년까지'→년)
_ASK_VERB_TAIL = re.compile(r"(해야|해도|하면|해서|하고|하려면|할|해|되면|되어|돼|까지|부터)$")
# 묻는 말·서술 끝말 — 드물게 나와 가중치가 커지면 엉뚱한 조문을 끌어온다('있나'·'어디에')
_ASK_FILLER = {"있나", "쓰나", "받나", "내나", "하나", "되나", "무엇이", "무엇을", "어디에", "어디서", "얼마인가요",
               "얼마나", "며칠", "몇일", "몇년", "언제", "어느", "어떤", "누구", "뭔가요", "뭐예요",
               "나와", "나오나", "나오", "받아", "주나", "있어", "없어", "알려", "가능해", "궁금해", "말해", "내야", "써도", "먹어도", "얼마까지", "언제까지", "어떻게"}


_LEAVE_DUR_Q = re.compile(r"몇\s*(?:년|개월|달|일)|며칠|최대|얼마나|기간|언제까지")


def _ask_search_terms(q: str) -> list:
    """찾을 때 쓰는 낱말 — '육아휴직은 몇 년'이면 '휴직기간'도 찾는다. 휴직기간 조는 '제53조제2항제4호에 따른 휴직기간은'이라고만
    적어 '육아휴직'이라는 말이 없다."""
    terms = _ask_terms(q)
    if "휴직기간" not in terms and _LEAVE_DUR_Q.search(q or "") and any(re.fullmatch(r"[가-힣]{1,6}휴직", t) for t in terms):
        terms = terms + ["휴직기간"]
    return terms


def _ask_terms(q: str) -> list:
    """질문 문장 → 검색 낱말. 내규 검색과 같은 기준(_int_terms: 조사·어미 떼기, 의미 없는 말 빼기)에
    동사 꼴·묻는 말을 더 걸러 내고, 용어 사전의 같은 뜻의 말을 더한다. 규정에서 다른 뜻으로도 쓰이는
    말(input_only, 예: '반차' = 농업기계)은 같은 뜻의 말이 있으면 빼고 같은 뜻의 말로 찾는다."""
    base = []
    for w in _int_terms(q):
        t = _ASK_VERB_TAIL.sub("", w) if len(w) > 2 else w
        for x in (t,):
            if len(x) >= 2 and x not in _ASK_STOP and x not in _ASK_FILLER and x not in base:
                base.append(x)
    out = set(base)
    # 띄어 쓴 두 낱말이 붙여 쓰면 용어 사전 개념일 때('경조사 휴가' → 경조휴가·특별휴가) 그 같은 뜻의 말도 찾는다
    for a, b in zip(base, base[1:]):
        if _onto_concept(a + b):
            out.update(v for v in _int_term_group(a + b) if len(v) >= 2)
    # 묻는 동사를 규정 용어로: 돈을 '받나요'→지급·수령(허가를 받는 것과 구분), '내나요·내야'→제출
    money = any(re.search(r"(금|비|수당|급여|보수|상여|포인트|여비|연봉)$", t) for t in base)
    if money and re.search(r"받(나|으|을|아|는|기|게)", q):
        out.update({"지급", "수령"})
    if re.search(r"(내나|내야|내면|낼|제출)", q):
        out.add("제출")
    for t in base:
        try:
            grp = [v for v in _int_term_group(t) if len(v) >= 2]
        except Exception:
            grp = [t]
        out.update(grp)
        c = _onto_concept(t)
        if c and len(grp) > 1 and _onto_key(t) in {_onto_key(x) for x in (c.get("input_only") or [])}:
            out.discard(t)
    return sorted(out)


_ASK_SUBGROUP = re.compile(r"공무정규직|공무직|무기계약|기간제|계약직|비정규직|촉탁|파견|휴직자|임원|전문위원|민간전문가|해외사무소|연구소|인턴"
                           r"|시간선택제|단시간|위촉직|전공의|임금피크제|청원경찰")


def _ask_subgroup(title: str, q: str) -> float:
    """일부 직군·조직에만 쓰는 내규는 질문이 그 대상을 말하지 않았으면 전 직원 내규보다 조금 뒤로('정년' → 인사규정이 공무직 지침보다 먼저)."""
    m = _ASK_SUBGROUP.search(re.sub(r"\s+", "", title or ""))
    return 0.7 if m and m.group(0) not in re.sub(r"\s+", "", q or "") else 1.0


_ASK_DAYS_Q = re.compile(r"며칠|몇\s*일|일수|얼마나\s*쉬")
_ASK_DAYS_A = re.compile(r"\d+\s*일(?:의|간|을|로|이내|\s)")


def _ask_days_boost(q: str, art_title: str, text: str) -> float:
    """일수를 묻는 질문이면 일수를 정한 조문을 위로 — 돈을 묻지 않았으면 수당·보상 조문은 뒤로('연차 며칠' → 연차수당보다 연차유급휴가)."""
    if not _ASK_DAYS_Q.search(q or ""):
        return 1.0
    if re.search(r"수당|보상|급여", art_title or "") and not re.search(r"수당|보상|급여|돈|금액", q):
        return 0.7
    return 1.3 if _ASK_DAYS_A.search(text or "") else 1.0


_ASK_FORM_Q = re.compile(r"서식|양식|별지|신청서|대장|보고서|확인서|서약서|동의서|통지서|명세서|계획서|서류|작성")
_ASK_PENALTY = re.compile(r"감봉|정직|견책|강등|근신|파면|해임")
_ASK_PENALTY_ART = re.compile(r"징계(?:의|처분의)?(?:효력|효과|종류)")


def _ask_title_fit(q: str, art_title: str, text: str = "", reg: str = "") -> float:
    """질문이 조 제목과 그대로 맞으면 그 조문을 위로 — '재택근무'는 제28조(재택근무), '보수 지급일'은 제16조(보수 지급일)부터.
    '감봉 기간'처럼 징계 하나를 물으면 그 내용을 정한 징계의 종류·효력 조문을 위로.
    일부 직군 내규(시간선택제·임원 등)는 질문이 그 직군을 말했을 때만 올린다."""
    if reg and _ask_subgroup(reg, q) < 1:
        return 1.0
    at = _ask_norm(re.sub(r"[(（][^)）]*[)）]", "", art_title or "")).replace("․", "").replace("‧", "")
    if not at:
        return 1.0
    words = [w for w in re.split(r"\s+", str(q or "").strip()) if w and w not in _ASK_FILLER]
    nq = _ask_norm("".join(words)).replace("․", "")
    if len(nq) < 2:
        return 1.0
    loose = lambda s: re.sub(r"의(?=[가-힣]{2})|등$", "", s)
    if loose(at) == loose(nq):
        return 2.0
    if at == "휴직기간" and re.search(r"[가-힣]휴직", nq) and _LEAVE_DUR_Q.search(nq):
        return 2.0
    if _ASK_PENALTY.search(nq) and not re.search(r"해임건의|정직(?:하|성)", nq) and _ASK_PENALTY_ART.search(at) and _ASK_PENALTY.search(nq).group(0) in (text or ""):
        return 1.8
    if len(words) >= 2 and all(_ask_norm(w) in at for w in words):
        return 1.5
    rest = [w for w in words if _ask_norm(w) not in _ask_norm(reg)] if reg else words    # '보수 지급일' → 「보수규정」 제4조(지급일)
    if rest and len(rest) < len(words) and loose(at) == loose(_ask_norm("".join(rest))):
        return 1.8
    # 문장으로 물은 말 가운데 하나가 조 제목 그대로 — '채용 시 결격사유는' → 제16조(결격사유), '출산휴가는 며칠' → 제60조(출산휴가)
    # (나머지 말도 절반은 그 조문에 나와야 한다 — '보수 지급일'에 여비규정의 '지급일'을 올리지 않게)
    bare = {w: _INT_TAIL_RE.sub("", _ask_norm(w)) for w in words}
    if len(at) >= 2 and any(at in (_ask_norm(w), b) for w, b in bare.items()):
        others = [b for w, b in bare.items() if at not in (_ask_norm(w), b) and len(b) >= 2 and b not in _ASK_FILLER and b not in _ASK_STOP]
        if 2 * sum(b in (text or "") or b in reg for b in others) >= len(others):
            return 1.4
    return 1.0


_ASK_OFF_ANCHOR = 0.3                              # 핵심어가 없는 조문의 점수 배수


def _ask_anchors(terms: list, dfs: dict, n_all: int) -> set:
    """핵심어: 질문 낱말 중 가장 드문 말('숙박비'·'육아휴직')과 같은 뜻의 말. 이 말이 없는 조문은 흔한 말
    ('지급'·'신청'·'절차')만 맞은 것이라 크게 낮춘다 — '육아휴직 신청 절차'에 아무 '이의신청 절차' 조문이
    올라오던 문제. 웹 답변(_ask_related)과 MCP 검색이 함께 쓴다. 기준으로 삼을 드문 말이 없으면 빈 집합."""
    anchor = min((t for t in terms if dfs.get(t)), key=lambda t: dfs[t], default="")
    if not anchor or dfs[anchor] > n_all * 0.03:     # 가장 드문 말도 흔하면(3% 넘게) 기준으로 쓰지 않는다
        return set()
    c = _onto_concept(anchor)                        # 용어 사전의 같은 뜻 낱말도 핵심어로 인정(퇴직급여 ↔ 퇴직금)
    return {anchor} | ({c["label"], *c.get("synonyms", [])} if c else set()) | ({"휴직기간"} & set(terms))


def _ask_talk(q: str):
    """풀어 말한 표현을 이 기관 내규의 용어로 — (바꾼 질문, 같은 뜻의 용어들). '부모님 돌아가시면 휴가' → '경조사 휴가'."""
    import reg_talk
    q2, said = reg_talk.to_terms(q, lambda t: any(_ask_count(t, x[3]) or _ask_count(t, x[2]) for x in _ask_chunks()))
    return q2, [t for ts in said for t in ts]


def _ask_fix(q: str):
    """내규에 없는 말 가운데 잘못 친 말·붙여 쓴 말을 바로잡는다 — (고친 질문, [(적은 말, 찾은 말)])."""
    import reg_talk

    def absent(w):
        return not _onto_concept(w) and not any(_word_in_regs(v.lower()) for v in _int_term_group(w)) and _ASK_VERB_TAIL.sub("", w) == w \
            and w not in _ASK_STOP and w not in _ASK_FILLER
    try:
        freq = _QUERY_CORPUS.get("freq")
        if freq is None:
            ch = _ask_chunks()
            freq = _QUERY_CORPUS["freq"] = reg_talk.word_freq([x for c in ch for x in (c[2], c[3])] + sorted({c[0] for c in ch}))
        return reg_talk.fix_words(q, freq, absent)
    except Exception as e:                           # noqa: BLE001 — 덤 기능이라 실패하면 적은 그대로 찾는다
        print(f"[search] 검색어 바로잡기 실패: {type(e).__name__}: {e}")
        return q, []


def _ask_related(q: str, n: int = 8) -> list:
    """질문 → 관련 조문 [{reg, art, art_title, text, src}] (드문 낱말 가중 키워드 + 의미 검색)."""
    import math
    chunks = _ask_chunks()
    q, said = _ask_talk(_ask_fix(q)[0])
    terms = _ask_search_terms(q)
    terms += [t for t in said if t not in terms]
    n_all = max(1, len(chunks))
    idf, dfs = {}, {}                                # dfs: 이 요청에서 쓸 값(공용 캐시는 읽고 채우기만 — 사이에 비워져도 무관)
    for t in terms:
        df = _ASK_DF.get(t)
        if df is None:
            df = sum(1 for _, _, at, text in chunks if _ask_count(t, text) or _ask_count(t, at))
            _ASK_DF[t] = df
        dfs[t] = df
        idf[t] = (math.log((n_all + 1) / (df + 1)) if df else 0.0) * _ask_syn_weight(t, q)
    anchors = _ask_anchors(terms, dfs, n_all)
    anchors |= set(said) if anchors & set(said) else set()
    scored = []
    long_term = any(len(t) >= _ASK_LOOSE_MIN for t in terms)
    for title, no, at, text in chunks:
        head = title + " " + at
        lt = _ask_loose(text) if long_term else ""
        sc, hit = 0.0, 0
        for t in terms:
            w = idf.get(t, 0.0)
            if not w:
                continue
            got = (3 if _ask_count(t, head) else 0) + min(_ask_count(t, text, lt), 4)
            if got:
                sc += w * got
                hit += 1
        if sc:
            sc *= (1 + 0.5 * (hit - 1))                       # 여러 낱말이 함께 맞을수록 위로
            sc *= _ask_subgroup(title, q)
            sc *= _ask_days_boost(q, at, text) * _ask_title_fit(q, at, text, title)
            if anchors and not any(_ask_count(a, text, lt) or _ask_count(a, head) for a in anchors):
                sc *= _ASK_OFF_ANCHOR
            scored.append((sc, title, no, at, text))
    scored.sort(key=lambda x: -x[0])
    kw, seen = [], set()
    cap = max(8, n)                                  # MCP 가 limit 를 20 으로 올리면 조문도 20개까지(예전엔 8개에서 멈춤)
    for sc, title, no, at, text in scored[:max(40, 3 * cap)]:
        if (title, no) not in seen:
            seen.add((title, no))
            kw.append({"reg": title, "art": no, "art_title": at, "text": text, "src": "keyword", "score": sc})
        if len(kw) >= cap:
            break
    index = {(_norm_key(t), no): (t, no, at, text) for t, no, at, text in chunks}
    sem = []
    for h in _semantic_for_search(q, top_k=6):
        c = index.get((_norm_key(h["title"]), str(h["no"])))
        if c and (c[0], c[1]) not in seen:
            seen.add((c[0], c[1]))
            sem.append({"reg": c[0], "art": c[1], "art_title": c[2], "text": c[3], "src": "semantic"})
    picks = kw[:5] + sem[:4] + kw[5:] + sem[4:]      # 키워드·의미 검색을 섞는다
    return picks[:n]


def _ask_cand(x: dict) -> dict:
    body = re.sub(r"^\S+(?:\s\S+)*?\s제\d+조(?:의\d+)?(?:\([^)]*\))?\s*", "", x["text"], count=1)
    # 삭제된 항·호('② <삭제> (2016.10.31.)')는 미리보기에서 뺀다 — 두 줄이 삭제 표시로만 차지 않게
    body = re.sub(r"(?:[①-⑳㉑-㉟]|\b\d{1,2}\.)\s*[<〈＜(\[]?\s*삭\s*제\s*(?:[>〉＞)\]]|(?=[<〈＜(\[]))\s*(?:[<〈＜(\[][\d.\s,]+[>〉＞)\]])?\s*", "", body)
    out = {"reg": x["reg"], "art": x["art"], "art_title": x["art_title"], "preview": body[:200], "src": x["src"]}
    nums = list(dict.fromkeys(re.sub(r"\s+", "", n) for n in re.findall(r"별표\s*(\d+(?:\s*의\s*\d+)?)", x["text"])))[:3]
    if nums:
        have = _reg_annexes(x["reg"])
        apx = [n for n in nums if n in have]
        if apx:
            out["annexes"] = apx                     # 이 조문이 가리키는 별표 번호(본문에 실제 표가 있는 것만)
    return out


@app.route("/api/internal/ask", methods=["POST"])
def internal_ask():
    """내규 질문(자연어) → 관련 조문 + (기관 키가 켜져 있으면) 조문을 인용한 답. 근거 인용이 확인되지 않으면 답을 내지 않는다."""
    if _fanout_limited():
        return _too_many()
    body = _json_body()
    if body is None:
        return _bad_body()
    q = body.get("q")
    if not isinstance(q, str) or len(q.strip()) < 2:
        return jsonify({"success": False, "error": "질문을 입력하세요."}), 400
    q = q.strip()[:300]
    picks = _ask_related(q)
    # 1위의 25%에도 못 미치는 조문은 빼고(최소 3개는 남김), 조문이 가리키는 별표(금액·기준표)를 바로가기로 단다
    top = max((x.get("score", 0) for x in picks), default=0)
    keep = [x for i, x in enumerate(picks) if i < 3 or x.get("src") != "keyword" or not top or x.get("score", 0) >= top * 0.25]
    cands = [_ask_cand(x) for x in keep]
    if not picks:
        return jsonify({"success": True, "mode": "search", "found": False, "answer": "", "citations": [], "candidates": []})
    # AI 답은 기관 키(SERVER_AI_FOR_ALL)가 켜져 있을 때만 — 요청 본문의 키·공급자는 받지 않는다(화면의 AI 설정은 없앰).
    # 꺼져 있으면 관련 조문만(need_key) — 화면은 '각자 쓰는 AI 에서(MCP)' 안내를 함께 보여 준다.
    api_key = _server_ai_key()
    if not api_key:
        return jsonify({"success": True, "mode": "search", "found": False, "answer": "", "citations": [],
                        "candidates": cands, "need_key": True})
    if _server_ai_limited("ai"):                     # 기관 키 호출 — IP별 분당 상한
        return jsonify({"success": True, "mode": "search", "found": False, "answer": "", "citations": [],
                        "candidates": cands, "server_ai": True,
                        "note": "질문이 몰려 잠시 답을 만들지 못했습니다. 1분쯤 뒤 다시 물어보세요. 아래 조문을 먼저 확인하세요."})
    provider, server_ai = "gemini", True
    mdl = _default_model_for()
    ids = [f"A{i + 1}" for i in range(len(picks))]
    ctx, budget = [], 11000                          # 조문+별표 — 길수록 답이 늦다(시간 초과)
    for i, x in zip(ids, picks):
        t = x["text"][:3000]
        budget -= len(t)
        if budget < 0:
            break
        art = re.sub(r"^(\d+)의(\d+)$", r"\1조의\2", x["art"]) if "의" in x["art"] else x["art"] + "조"   # 16의2 → 16조의2
        ctx.append(f"[{i}] 「{x['reg']}」 제{art}{('(' + x['art_title'] + ')') if x['art_title'] else ''}\n{t}")
    ids = ids[:len(ctx)]
    # 조문이 가리키는 별표(금액·기준표)를 붙인다 — '별표 2에서 정하는 바에 따라'만으로는 금액을 답할 수 없다
    seen_apx = set()
    for k, (i, x) in enumerate(zip(ids, picks)):
        x["full"] = x["text"]
        for n in list(dict.fromkeys(re.sub(r"\s+", "", n) for n in re.findall(r"별표\s*(\d+(?:\s*의\s*\d+)?)", x["text"])))[:2]:
            if (x["reg"], n) in seen_apx or budget < 1500:
                continue
            apx = _annex_text(x["reg"], n)               # 웹 별표 카드·커넥터와 같은 원문(원본 HTML 의 표)
            if not apx:
                continue
            seen_apx.add((x["reg"], n))
            apx = apx[:2500]
            budget -= len(apx)
            ctx[k] += f"\n〔별표 {n}〕(「{x['reg']}」 별표 — 위 조문이 가리키는 표)\n{apx}"
            x["full"] += " " + apx
    text, err = _ai_generate(provider, api_key, mdl, _ASK_SYSTEM.replace("{org}", _cur_org_name(), 1), "조문:\n" + "\n\n".join(ctx) + "\n\n질문: " + q,
                             max_tokens=3000, temperature=0.1, json_mode=True)
    if err:
        return jsonify({"success": False, "error": f"AI 오류: {err}", "candidates": cands}), 502
    try:
        clean = re.sub(r"```(?:json)?|```", "", text).strip()
        m = re.search(r"\{.*\}", clean, re.S)
        data = json.loads(m.group(0) if m else clean)
        if not isinstance(data, dict):
            raise ValueError
    except Exception:
        return jsonify({"success": True, "mode": "ai", "found": False, "answer": "", "citations": [], "candidates": cands,
                        "note": "AI 답을 읽지 못했습니다. 아래 조문을 직접 확인하세요."})
    cites, used = [], set()
    for c in data.get("citations") or []:
        if not isinstance(c, dict) or c.get("id") not in ids:
            continue
        x = picks[ids.index(c["id"])]
        quote_ = str(c.get("quote") or "").strip()[:200]
        ok = _ask_quote_ok(quote_, x.get("full") or x["text"])           # 인용문이 실제 조문에 있는지(띄어쓰기·문장부호·조금 다듬은 정도는 허용)
        key = (x["reg"], x["art"])
        if key in used:
            continue
        used.add(key)
        cites.append({"id": c["id"], "reg": x["reg"], "art": x["art"], "art_title": x["art_title"],
                      "quote": quote_ if ok else "", "verified": ok})
    ans = str(data.get("answer") or "").strip()
    # 답에 [A3] 처럼 붙인 근거도 근거 조문에 넣는다(citations 에 빠뜨린 경우)
    for cid in dict.fromkeys(re.findall(r"\[(A\d+)\]", ans)):
        if cid in ids and not any(c["id"] == cid for c in cites):
            x = picks[ids.index(cid)]
            if (x["reg"], x["art"]) not in used:
                used.add((x["reg"], x["art"]))
                cites.append({"id": cid, "reg": x["reg"], "art": x["art"], "art_title": x["art_title"], "quote": "", "verified": False})
    found = bool(data.get("found")) and bool(ans) and bool(cites)
    warn = []
    if found:
        if not any(c["verified"] for c in cites):
            warn.append("인용 문장을 조문 원문에서 그대로 찾지 못했습니다. 근거 조문을 직접 확인하세요.")
        # 답에 나온 숫자(일수·금액·횟수)가 근거 조문에 있는지 본다 — 없으면 숨기지 않고 짚어 준다
        cited = " ".join(picks[ids.index(c["id"])].get("full") or picks[ids.index(c["id"])]["text"] for c in cites)
        body = re.sub(r"\[A\d+\]|제\s*\d+\s*(?:조|항|호|목)(?:\s*의\s*\d+)?|별[표지]\s*(?:제\s*)?\d+(?:\s*호)?(?:\s*의\s*\d+)?|\d+\.\s", " ", ans)      # 근거 표시·조문 번호·목록 번호는 빼고
        nums = {n.replace(",", "") for n in re.findall(r"\d[\d,]*", body)}
        have = {n.replace(",", "") for n in re.findall(r"\d[\d,]*", cited)}
        miss = sorted(nums - have, key=len, reverse=True)[:4]
        if miss:
            warn.append("답의 숫자 " + ", ".join(miss) + " 은(는) 근거 조문에서 확인하지 못했습니다. 원문을 꼭 확인하세요.")
    note = "" if found else ans[:400]               # 비면 화면이 '찾지 못했습니다'로 채운다
    return jsonify({"success": True, "mode": "ai", "found": found, "answer": ans[:3000] if found else "", "note": note,
                    "caution": str(data.get("caution") or "").strip()[:300] if found else "", "warnings": warn,
                    "citations": cites[:6] if found else [], "candidates": cands, "server_ai": server_ai,
                    "model_used": getattr(_AI_TLS, "model_used", mdl)})


_ANNEX_CACHE: dict = {}
# 표 머리: 줄 첫머리의 [별표 N]·〔 별표 N 〕(본문 속 참조는 문장 중간에 있다), 또는 '〈 제N조 관련 〉'이 붙은 것
# 번호는 가지번호까지('[별표2의2]' → '2의2', reg_attach 의 별표 번호와 같은 꼴) — 예전엔 '2'로 읽혀 별표 2에 합쳐졌다
_ANNEX_NO = r"(\d+(?:\s*의\s*\d+)?)"
_ANNEX_HEAD = re.compile(r"(?:(?:^|\n)[ \t\r]*[〔\[【［]\s*별표\s*" + _ANNEX_NO + r"\s*[〕\]】］]"
                         r"|[〔\[【［]\s*별표\s*" + _ANNEX_NO + r"\s*[〕\]】］]\s*[〈<(（＜][^〉>)）＞\n]{0,40}관련)")


try:
    from reg_attach import _AMEND as _ANNEX_AMEND
except Exception:                                      # reg_attach 를 못 읽어도 평문 읽기는 돌게
    _ANNEX_AMEND = re.compile(r"아래와\s*같이|다음과\s*같이|일부를")
_ANNEX_DEF = re.compile(r"[〔\[【［]\s*별표\s*\d+(?:\s*의\s*\d+)?\s*[〕\]】］]\s*[〈<(（＜][^〉>)）＞/]{0,40}관련")


def _reg_annexes(title: str) -> dict:
    """규정 본문 뒤쪽의 별표 → {'2': 표 내용 평문}. 본문 속 '〔별표 2〕에 따라' 같은 참조가 아니라
    '〔 별표 2 〕〈 제10조 관련 〉' 처럼 '…관련'이 붙은 표 머리만 표의 시작으로 본다."""
    m = _find_reg_exact(title)
    slug = (m or {}).get("slug", "")
    if not slug:
        return {}
    body = _reg_body_text(slug)
    key = (slug, len(body))
    if key in _ANNEX_CACHE:
        return _ANNEX_CACHE[key]
    heads = list(_ANNEX_HEAD.finditer(body))
    out, is_def = {}, {}
    for k, h in enumerate(heads):
        end = heads[k + 1].start() if k + 1 < len(heads) else len(body)
        txt = re.sub(r"[ \t]*\r?\n[ \t\r\n]*", " / ", body[h.start():end]).strip(" /")
        n = re.sub(r"\s+", "", h.group(1) or h.group(2))
        cut = re.search(r"\s/\s*[\[〔【［]\s*별지", txt)      # 뒤따르는 별지 서식은 별표가 아니다
        if cut:
            txt = txt[:cut.start()].rstrip(" /")
        head = txt.split(" / ", 1)[0]
        if (re.match(r"[^/]{0,25}별표\s*\d+(?:\s*의\s*\d+)?\s*[〕\]】］]\s*/?\s*삭제", txt)
                or re.search(r"삭제\s*[<＜(]?\s*\d{4}[.\s]", head) or re.search(r"\s삭제\s*$", head)):
            continue                                   # '[별표 3] 삭제', '〔별표2〕 신분증의 규격과 제식 삭제 <2026.03.26.>'
        if _ANNEX_AMEND.search(head[:200]):
            continue                                   # 부칙의 개정문('〔 별표 2 〕 … 주석 일부를 아래와 같이 한다') — 원본 HTML 읽기와 같은 기준
        # 같은 번호가 여러 번이면 '〈제N조 관련〉'이 붙은 표 머리(정의)가 먼저, 그다음 긴 쪽(표 본문).
        # 부칙의 '〔별표 2〕… 일부를 아래와 같이 한다'(개정문)가 길다고 진짜 표를 밀어내지 않게.
        d = bool(_ANNEX_DEF.match(txt))
        if n not in out or (d, len(txt)) > (is_def[n], len(out[n])):
            out[n], is_def[n] = txt, d
    for n in list(out):
        if len(out[n]) < 15:
            del out[n]
    if len(_ANNEX_CACHE) > 300:
        _ANNEX_CACHE.clear()
    _ANNEX_CACHE[key] = out
    return out


def _ask_quote_ok(quote: str, text: str) -> bool:
    """인용문이 조문에 있는가 — 정규화 후 그대로 있거나, 20자 이상(또는 인용문의 70% 이상)이 이어서 같으면 인정."""
    nq, nt = _ask_norm(quote), _ask_norm(text)
    if len(nq) < 8:                                    # 짧은 조각('제'·'출장')은 어디에나 있어 확인이 아니다
        return False
    if nq in nt:
        return True
    import difflib
    m = difflib.SequenceMatcher(None, nq, nt, autojunk=False).find_longest_match(0, len(nq), 0, len(nt))
    return m.size >= min(20, max(8, int(len(nq) * 0.7)))


# ── 실행 ─────────────────────────────────────────────────────────────────────
PORT = int(os.environ.get("PORT", 5100))

# ══════════════════════════════════════════════════════════════════════════
# 이용 통계 — 접속자 수
#  · 저장소: Upstash Redis REST(Vercel → Storage → Upstash for Redis 연결 시 자동 설정되는
#    KV_REST_API_URL/KV_REST_API_TOKEN 또는 UPSTASH_REDIS_REST_URL/UPSTASH_REDIS_REST_TOKEN)
#  · 로컬 실행: 저장소가 없으면 STATS_FILE(기본 .stats.json)에 기록
#  · Vercel 에서 저장소가 없으면 기록하지 않는다(인스턴스마다 값이 달라 오해를 부르므로)
#  · 개인정보: 브라우저가 만든 무작위 방문자 ID만 쓰며 IP·계정은 저장하지 않는다
# ══════════════════════════════════════════════════════════════════════════
def _stats_env():
    """Upstash 연결 정보. Vercel 연동 시 접두어를 바꿨어도(예: STATS_KV_REST_API_URL) 찾는다."""
    for url_k, tok_k in (("KV_REST_API_URL", "KV_REST_API_TOKEN"),
                         ("UPSTASH_REDIS_REST_URL", "UPSTASH_REDIS_REST_TOKEN")):
        if os.environ.get(url_k) and os.environ.get(tok_k):
            return os.environ[url_k], os.environ[tok_k]
    for k, v in sorted(os.environ.items()):
        for suf, tsuf in (("KV_REST_API_URL", "KV_REST_API_TOKEN"), ("REDIS_REST_URL", "REDIS_REST_TOKEN")):
            if k.endswith(suf) and v.startswith("https://"):
                tok = os.environ.get(k[:-len(suf)] + tsuf, "")
                if tok:
                    return v, tok
    # 연결할 때 앞에 붙는 이름(prefix)을 바꿨을 때 — STORAGE_REST_API_URL/TOKEN 처럼 '…_REST_API_URL' 이 Upstash 주소면
    for k, v in sorted(os.environ.items()):
        if k.endswith("_REST_API_URL") and v.startswith("https://") and ".upstash.io" in v:
            tok = os.environ.get(k[:-len("_URL")] + "_TOKEN", "")
            if tok:
                return v, tok
    # redis(s)://default:<토큰>@<host>.upstash.io:6379 형태만 있을 때(KV_URL·REDIS_URL·STORAGE_URL 등)
    # Upstash 는 같은 호스트의 https 로 REST 를 받고, 비밀번호가 곧 REST 토큰이다.
    from urllib.parse import urlparse, unquote as _uq
    for k, v in sorted(os.environ.items()):
        if not k.endswith("_URL") or not v.startswith(("redis://", "rediss://")):
            continue
        try:
            u = urlparse(v)
        except Exception:
            continue
        if u.hostname and u.hostname.endswith(".upstash.io") and u.password:
            return f"https://{u.hostname}", _uq(u.password)
    return "", ""


_STATS_URL, _STATS_TOKEN = _stats_env()
_STATS_URL = _STATS_URL.rstrip("/")
_STATS_FILE = os.environ.get("STATS_FILE") or os.path.join(os.path.dirname(os.path.abspath(__file__)), ".stats.json")
_STATS_ON_VERCEL = bool(os.environ.get("VERCEL"))
_STATS_LOCK = threading.Lock()
_STATS_ONLINE_SEC = 300                     # 최근 5분 안에 신호가 있으면 '현재 접속'
_STATS_DAY_TTL = 400 * 86400                # 일별 키 보관 기간
_VID_RE = re.compile(r"^[a-z0-9]{12,40}$")
_BOT_RE = re.compile(r"bot|crawl|spider|slurp|facebookexternalhit|preview", re.I)
_stats_rate: dict = {}
_STATS_RATE_LOCK = threading.Lock()
_STATS_ONLINE_MEM: dict = {}                # 파일 저장소의 '현재 접속'(방문자 해시 → 마지막 신호 시각) — 메모리에만
_STATS_UV_CAP = 5000                        # 파일 저장소에 남기는 방문자 해시 목록 상한(오늘·누적 각각)
_stats_cache: dict = {}


def _stats_backend() -> str:
    if _STATS_URL and _STATS_TOKEN:
        return "redis"
    return "" if _STATS_ON_VERCEL else "file"


def _stats_day(offset: int = 0) -> str:
    return (datetime.now(_KST) - timedelta(days=offset)).strftime("%Y-%m-%d")


def _redis(cmds: list) -> list:
    """Upstash REST pipeline. 실패하면 예외."""
    r = req_lib.post(f"{_STATS_URL}/pipeline", json=cmds, timeout=4,
                     headers={"Authorization": f"Bearer {_STATS_TOKEN}"})
    r.raise_for_status()
    out = []
    for x in r.json():
        if isinstance(x, dict) and x.get("error"):
            raise RuntimeError(x["error"])
        out.append(x.get("result") if isinstance(x, dict) else x)
    return out


def _stats_file_load() -> dict:
    try:
        with open(_STATS_FILE, encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _stats_file_save(d: dict) -> None:
    tmp = _STATS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, _STATS_FILE)


def _client_ip() -> str:
    """요청한 곳의 IP(호출 상한·토큰 틀림 잠금용).
    · Vercel(환경변수 VERCEL): 플랫폼이 X-Forwarded-For 를 직접 덮어써 맨 앞 값을 믿을 수 있다.
    · 그 밖(자체 서버·run_local): 기본은 remote_addr — 아무나 X-Forwarded-For 를 붙여 상한·잠금을 피하지 못하게.
      앞에 믿을 수 있는 프록시가 N단 있으면 TRUSTED_PROXY_HOPS=N → 오른쪽에서 N번째 값(프록시가 덧붙인 주소)."""
    xff = request.headers.get("X-Forwarded-For") or ""
    if os.environ.get("VERCEL"):
        return (xff or request.remote_addr or "").split(",")[0].strip()
    try:
        hops = int(os.environ.get("TRUSTED_PROXY_HOPS") or 0)
    except ValueError:
        hops = 0
    parts = [p.strip() for p in xff.split(",") if p.strip()]
    if hops > 0 and parts:
        return parts[-hops] if len(parts) >= hops else parts[0]
    return (request.remote_addr or "").strip()


_STATS_RATE_MAX = 5000                         # 호출 상한 표의 칸 수 상한(같은 1분 안이라도 넘으면 오래된 칸부터 버림)


def _stats_limited(kind: str, limit: int) -> bool:
    """간단한 IP별 분당 호출 제한(인스턴스 메모리 — IP 는 저장하지 않고 이 판단에만 쓴다)."""
    ip = _client_ip()
    now = int(time.time() // 60)
    k = (kind, ip, now)
    with _STATS_RATE_LOCK:                    # 동시 요청 중 dict 순회·삭제 충돌 방지
        n = _stats_rate.get(k, 0) + 1
        _stats_rate[k] = n
        if len(_stats_rate) > _STATS_RATE_MAX:
            for kk in [x for x in _stats_rate if x[2] < now]:
                _stats_rate.pop(kk, None)
            # 같은 1분 안에 서로 다른 주소가 수만 개 와도(위조·분산) 메모리가 끝없이 늘지 않게 — 먼저 들어온 칸부터
            while len(_stats_rate) > _STATS_RATE_MAX:
                kk = next(iter(_stats_rate))
                v = _stats_rate.pop(kk)
                if kk == k:                   # 이번 요청의 칸은 남긴다(끝으로 옮김)
                    _stats_rate[k] = v
    return n > limit


_AUTH_FAIL_PER_MIN = max(3, int(os.environ.get("AUTH_FAIL_PER_MIN", "10") or 10))


def _auth_fail_blocked() -> bool:
    """이 IP 가 이번 1분 동안 관리자 토큰(REG_UPLOAD_TOKEN)을 상한만큼 틀렸는지(세기만 하고 늘리지 않음)."""
    k = ("auth_fail", _client_ip(), int(time.time() // 60))
    with _STATS_RATE_LOCK:
        return _stats_rate.get(k, 0) >= _AUTH_FAIL_PER_MIN


def _auth_fail_note() -> None:
    """관리자 토큰 실패 1회 기록."""
    _stats_limited("auth_fail", _AUTH_FAIL_PER_MIN)


def _vid_anon(vid: str) -> str:
    """방문자 ID 는 원문을 저장하지 않는다 — 서버 비밀값·달(月)을 섞은 해시로만(달이 바뀌면 이어 붙일 수 없다)."""
    import hashlib
    salt = os.environ.get("STATS_SALT") or (_stats_env() or ("", ""))[1] or "naegyu"
    return hashlib.sha256(f"{salt}|{time.strftime('%Y%m')}|{vid}".encode()).hexdigest()[:24]


def _stats_record_visit(vid: str, new_session: bool) -> None:
    day, now = _stats_day(), int(time.time())
    be = _stats_backend()
    if be == "redis":
        cmds = [["ZADD", "st:online", str(now), vid],
                ["ZREMRANGEBYSCORE", "st:online", "0", str(now - _STATS_ONLINE_SEC)]]
        if new_session:
            cmds += [["INCR", f"st:pv:{day}"], ["EXPIRE", f"st:pv:{day}", str(_STATS_DAY_TTL)],
                     ["INCR", "st:pv:total"],
                     ["PFADD", f"st:uv:{day}", vid], ["EXPIRE", f"st:uv:{day}", str(_STATS_DAY_TTL)],
                     ["PFADD", "st:uv:all", vid]]
        _redis(cmds)
    elif be == "file":
        import hashlib
        vid = hashlib.sha256(vid.encode()).hexdigest()[:12]   # 로컬 파일에도 방문자 ID 원문은 남기지 않는다
        with _STATS_LOCK:
            # '현재 접속'(5분마다 오는 신호)은 메모리에만 — 신호마다 통계 파일 전체를 다시 쓰지 않는다
            _STATS_ONLINE_MEM[vid] = now
            if len(_STATS_ONLINE_MEM) > _STATS_UV_CAP:
                for k in [k for k, t in _STATS_ONLINE_MEM.items() if t < now - _STATS_ONLINE_SEC]:
                    _STATS_ONLINE_MEM.pop(k, None)
                while len(_STATS_ONLINE_MEM) > _STATS_UV_CAP:
                    _STATS_ONLINE_MEM.pop(next(iter(_STATS_ONLINE_MEM)))
            if not new_session:
                return
            d = _stats_file_load()
            d.pop("online", None)                          # 예전 파일의 접속 목록은 버린다
            days = d.setdefault("days", {})
            for k, v in days.items():                      # 지난 날은 방문자 목록 대신 수만 남긴다
                if k != day and isinstance(v, dict) and "uv" in v:
                    v["uv_n"] = v.get("uv_n", 0) + len(v.pop("uv") or [])
            dd = days.setdefault(day, {"pv": 0, "uv": []})
            dd["pv"] = dd.get("pv", 0) + 1
            seen = dd.setdefault("uv", [])
            if vid not in seen:                            # 오늘 방문자 목록은 상한까지만(넘으면 수만 늘린다)
                if len(seen) < _STATS_UV_CAP:
                    seen.append(vid)
                else:
                    dd["uv_n"] = dd.get("uv_n", 0) + 1
            d["pv_total"] = d.get("pv_total", 0) + 1
            # 누적 방문자: 수(uv_total) + 최근 방문자 해시 _STATS_UV_CAP 개만(예전엔 전원 목록이 끝없이 늘었다)
            allv = d.get("uv_all") or []
            if "uv_total" not in d:
                d["uv_total"] = len(allv)
            if vid in allv:
                allv.remove(vid)
            else:
                d["uv_total"] += 1
            allv.append(vid)
            d["uv_all"] = allv[-_STATS_UV_CAP:]
            _stats_file_save(d)


def _stats_summary(ndays: int = 30) -> dict:
    be = _stats_backend()
    days = [_stats_day(i) for i in range(ndays)][::-1]
    now = int(time.time())
    if be == "redis":
        cmds = [["GET", f"st:pv:{d}"] for d in days] + [["PFCOUNT", f"st:uv:{d}"] for d in days]
        cmds += [["GET", "st:pv:total"], ["PFCOUNT", "st:uv:all"],
                 ["ZCOUNT", "st:online", str(now - _STATS_ONLINE_SEC), "+inf"]]
        r = _redis(cmds)
        pv, uv = r[:ndays], r[ndays:2 * ndays]
        series = [{"d": d, "pv": int(pv[i] or 0), "uv": int(uv[i] or 0)} for i, d in enumerate(days)]
        tot_pv, tot_uv, online = int(r[-3] or 0), int(r[-2] or 0), int(r[-1] or 0)
    else:
        d = _stats_file_load()
        dd = d.get("days", {})
        series = [{"d": x, "pv": dd.get(x, {}).get("pv", 0),
                   "uv": len(dd.get(x, {}).get("uv", [])) + dd.get(x, {}).get("uv_n", 0)} for x in days]
        tot_pv, tot_uv = d.get("pv_total", 0), d.get("uv_total", len(d.get("uv_all", [])))
        with _STATS_LOCK:
            online = sum(1 for t in _STATS_ONLINE_MEM.values() if t >= now - _STATS_ONLINE_SEC)
    return {"today": series[-1], "yesterday": series[-2] if ndays > 1 else None,
            "total": {"pv": tot_pv, "uv": tot_uv}, "online": online, "days": series}


@app.route("/api/stats/status")
def stats_status():
    """통계 저장소 진단(관리자용). 켜짐 여부만 누구에게나 — 저장소 종류·환경변수 '이름'·서버 위치·연결 안내는
    업로드 토큰(X-Upload-Token)이 맞는 요청에만 보여 주고, 값은 절대 내보내지 않는다."""
    be = _stats_backend()
    if not _admin_view():
        return jsonify({"enabled": bool(be)})
    names = sorted(k for k in os.environ if re.search(r"KV|REDIS|UPSTASH", k))
    out = {"enabled": bool(be), "backend": be or "none", "on_vercel": _STATS_ON_VERCEL,
           "env_names": names}
    if be == "redis":
        try:
            out["ping"] = "ok" if _redis([["PING"]])[0] == "PONG" else "unexpected"
        except req_lib.HTTPError as e:
            out["ping"] = f"HTTP {getattr(e.response, 'status_code', '?')}"
        except Exception as e:
            out["ping"] = type(e).__name__
    elif not be:
        out["hint"] = ("Vercel 프로젝트 → Storage 에서 Upstash for Redis 를 이 프로젝트의 Production 환경에 연결한 뒤 "
                       "다시 배포(Redeploy)하세요." if not names else
                       "저장소 변수는 있으나 REST 주소·토큰을 찾지 못했습니다. env_names 를 알려 주세요.")
    return jsonify(out)


_QUERY_CORPUS: dict = {"tokens": None}


def _reg_query_tokens(reg_dir: str, man: list, rc) -> set:
    """내규 제목·본문(text.txt, 없으면 조문 청크)의 낱말 집합 — _query_tokens 의 내규 몫(저장 색인에도 넣는다)."""
    parts = []
    have = set()
    for m in man:
        parts.append(m.get("title", ""))
        slug = m.get("slug", "")
        tp = os.path.join(reg_dir, slug, "text.txt")
        if slug and os.path.exists(tp):
            have.add(slug)
            with open(tp, encoding="utf-8", errors="ignore") as f:
                parts.append(f.read())
    for ch in rc.iter_chunks():                  # text.txt 가 없는 규정은 조문 청크로 보충
        if ch.get("slug") not in have:
            parts.append(ch.get("text", ""))
    return set(re.findall(r"[가-힣A-Za-z0-9]{2,}", " ".join(map(str, parts)).lower()))


def _law_query_tokens() -> set:
    return set(re.findall(r"[가-힣A-Za-z0-9]{2,}", " ".join(map(str, globals().get("CANDIDATE_LAWS") or [])).lower()))


def _query_tokens() -> list:
    """내규 제목·본문 + 법령명의 낱말 목록(정렬) — 검색어 낱말이 규정 낱말의 앞부분인지 확인용."""
    if _QUERY_CORPUS["tokens"] is None:
        reg = None
        try:
            d = _derived_current(build=False)    # 저장해 둔 색인이 있으면 그 낱말 사전(없으면 아래에서 만든다)
            if d is not None:
                reg = set(d["tokens"])
        except Exception as e:                   # noqa: BLE001
            print(f"[derived] 저장 낱말 사전 사용 실패: {type(e).__name__}: {e}")
        if reg is None:
            try:
                import naegyu_chunks as _rc
                reg = _reg_query_tokens(REG_DIR, _load_reg_manifest(), _rc)
            except Exception as e:
                print(f"[stats] 검색어 사전 구성 일부 실패: {e}")
                reg = set()
        _QUERY_CORPUS["tokens"] = sorted(reg | _law_query_tokens())
    return _QUERY_CORPUS["tokens"]


# ── 저장 색인(derived) — 새 서버(콜드 스타트)마다 다시 만들던 검색 구조를 규정 폴더 옆 파일에 둔다 ─────────
# 별표·별지 목록(reg_attach.attachments — HTML 파싱이 첫 검색 시간의 대부분), 조문 검색 색인(_ASK_CHUNKS),
# 검색어 낱말 사전(_query_tokens 의 내규 몫). 파일은 <REG_DIR>.derived.json.gz(저장소 내규면
# regulations.derived.json.gz, 기관이면 <기관 폴더>/regulations.derived.json.gz).
# 지문(fingerprint) = 형식 판 + 파서 소스(naegyu_chunks·reg_attach) + 목록(manifest) + 각 규정 index.html·text.txt 내용 —
# 하나라도 다르면 그 파일은 쓰지 않는다(낡은 색인을 주지 않음). 형식은 gzip JSON(평범한 값만).
DERIVED_V = 1                    # _build_ask_chunks·_reg_query_tokens·저장 모양을 바꾸면 올린다
_DERIVED_LOCK = threading.RLock()
_DERIVED_MEMO: "OrderedDict[str, tuple]" = OrderedDict()   # REG_DIR → (목록 키, 불러온 색인|None) — 서버(프로세스) 안
_DERIVED_MEMO_MAX = 4
_DERIVED_CODE: dict = {}


def derived_path(reg_dir: str) -> str:
    """저장 색인 파일 자리 — 규정 폴더(reg_dir) 바로 옆."""
    reg_dir = os.path.abspath(reg_dir).rstrip(os.sep)
    return os.path.join(os.path.dirname(reg_dir), os.path.basename(reg_dir) + ".derived.json.gz")


def _derived_manifest_path(reg_dir: str) -> str:
    """reg_dir 의 목록 파일 — 기관 폴더면 <기관>/manifest.json, 저장소 내규면 regulations_manifest.json."""
    reg_dir = os.path.abspath(reg_dir).rstrip(os.sep)
    org = os.path.join(os.path.dirname(reg_dir), "manifest.json")
    if os.path.isfile(org):
        return org
    return os.path.join(os.path.dirname(reg_dir), os.path.basename(reg_dir) + "_manifest.json")


def _derived_code_hash() -> str:
    if "h" not in _DERIVED_CODE:
        import hashlib
        import naegyu_chunks
        import reg_attach
        h = hashlib.blake2b(f"v{DERIVED_V}".encode(), digest_size=16)
        for mod in (naegyu_chunks, reg_attach):
            with open(mod.__file__, "rb") as f:
                h.update(f.read())
        _DERIVED_CODE["h"] = h.hexdigest()
    return _DERIVED_CODE["h"]


def _derived_slugs(man: list, chunk_man: list) -> list:
    return sorted({m.get("slug") for m in list(man) + list(chunk_man) if m.get("slug")})


def _derived_fingerprint(reg_dir: str, man: list, manifest_path: str, chunk_man: list) -> tuple:
    """(지문, {slug: [index.html 크기, mtime(초)]}) — 크기·시각은 이 프로세스에서 별표 캐시 키를 맞추는 데만 쓴다."""
    import hashlib
    h = hashlib.blake2b(digest_size=20)
    h.update(_derived_code_hash().encode())
    h.update(json.dumps(man, ensure_ascii=False, sort_keys=True).encode())
    h.update(json.dumps(chunk_man, ensure_ascii=False, sort_keys=True).encode())
    stat = {}
    for slug in _derived_slugs(man, chunk_man):
        h.update(b"\0slug\0" + slug.encode())
        for fn in ("index.html", "text.txt"):
            fp = os.path.join(reg_dir, slug, fn)
            try:
                st = os.stat(fp)
                with open(fp, "rb") as f:
                    data = f.read()
            except OSError:
                h.update(b"\0-" + fn.encode())
                continue
            h.update(b"\0" + fn.encode() + b"\0" + str(len(data)).encode() + b"\0")
            h.update(data)
            if fn == "index.html":
                stat[slug] = [st.st_size, int(st.st_mtime)]
    return h.hexdigest(), stat


def _derived_build(reg_dir: str, man: list, ra, rc) -> dict:
    """색인 만들기 — ra·rc 는 그 reg_dir 을 가리키는 reg_attach·naegyu_chunks(사본일 수 있음)."""
    attach = {}
    for m in man:
        slug = m.get("slug") or ""
        if slug and slug not in attach:
            attach[slug] = ra.attachments(slug)
    return {"attach": attach, "chunks": _build_ask_chunks(rc), "tokens": sorted(_reg_query_tokens(reg_dir, man, rc))}


def _derived_read(path: str, fp: str):
    import gzip
    try:
        with open(path, "rb") as f:
            raw = f.read()
        d = json.loads(gzip.decompress(raw).decode("utf-8"))
    except (OSError, ValueError, EOFError):
        return None
    if not isinstance(d, dict) or d.get("v") != DERIVED_V or d.get("fp") != fp:
        return None                              # 다른 판·낡은 규정 파일로 만든 색인 — 쓰지 않는다
    d["chunks"] = [tuple(c) for c in d.get("chunks") or []]
    return d


def _derived_write(path: str, fp: str, d: dict) -> bool:
    """원자적 쓰기(임시 파일 → os.replace). 읽기 전용 파일 시스템(Vercel 번들 등)이면 조용히 넘어간다."""
    import gzip
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        body = {"v": DERIVED_V, "fp": fp, "at": int(time.time()),
                "attach": d["attach"], "chunks": [list(c) for c in d["chunks"]], "tokens": d["tokens"]}
        raw = gzip.compress(json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 6)
        with open(tmp, "wb") as f:
            f.write(raw)
        os.replace(tmp, path)
        return True
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


def _derived_load_modules(reg_dir: str, manifest_path: str):
    """그 reg_dir 을 가리키는 reg_attach·naegyu_chunks 사본 — 요청이 쓰는 모듈 전역(기관마다 바꿔 끼움)을 건드리지 않는다."""
    import importlib.util
    import naegyu_chunks
    import reg_attach
    out = []
    for mod in (reg_attach, naegyu_chunks):
        spec = importlib.util.spec_from_file_location(f"_derived_{mod.__name__}", mod.__file__)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        out.append(m)
    ra, rc = out
    ra.REG_DIR = reg_dir
    rc.REG_DIR, rc.MANIFEST = reg_dir, manifest_path
    return ra, rc


def build_and_save_derived(reg_dir: str, manifest_path: str | None = None, force: bool = False) -> str | None:
    """reg_dir(규정 폴더)의 저장 색인을 (지문이 같으면 그대로 두고, 아니면) 만들어 그 옆에 쓴다.
    기관 내규 내려받기가 끝난 뒤·KV 에서 불러온(warm) 뒤 naegyu_orgs 가 부른다 — 요청 전역을 바꾸지 않으므로
    아무 스레드에서나 불러도 된다. manifest_path 를 안 주면 <기관>/manifest.json 또는 regulations_manifest.json.
    반환: 파일 경로(썼거나 이미 맞는 것이 있으면), 못 쓰면 None(읽기 전용 등)."""
    reg_dir = os.path.abspath(reg_dir)
    manifest_path = manifest_path or _derived_manifest_path(reg_dir)
    try:
        with open(manifest_path, encoding="utf-8") as f:
            man = json.load(f)
    except (OSError, ValueError):
        man = []
    if not isinstance(man, list):
        man = []
    ra, rc = _derived_load_modules(reg_dir, manifest_path)
    fp, _st = _derived_fingerprint(reg_dir, man, manifest_path, man)
    path = derived_path(reg_dir)
    if not force and _derived_read(path, fp) is not None:
        return path
    d = _derived_build(reg_dir, man, ra, rc)
    return path if _derived_write(path, fp, d) else None


def _derived_mkey(man: list, manifest_path: str) -> tuple:
    try:
        st = os.stat(manifest_path)
        mst = (st.st_size, st.st_mtime_ns)
    except OSError:
        mst = None
    return (id(man), len(man), mst)             # 올리기·기관 새로 고침은 목록 파일을 다시 쓰거나 새 목록을 둔다


def _derived_current(build: bool = False):
    """지금 요청의 규정(REG_DIR — 기관이면 그 기관 것)에 맞는 저장 색인 — {attach, chunks, tokens, _stat} 또는 None.
    파일이 없거나 낡았으면 build=True 일 때만 만들어 저장한다(읽기 전용이면 메모리에만)."""
    import naegyu_chunks
    reg_dir = os.path.abspath(REG_DIR)
    man = _load_reg_manifest()
    mpath = naegyu_chunks.MANIFEST
    mkey = _derived_mkey(man, mpath)
    with _DERIVED_LOCK:
        hit = _DERIVED_MEMO.get(reg_dir)
        if hit and hit[0] == mkey and (hit[1] is not None or not build):
            return hit[1]
        chunk_man = naegyu_chunks.load_manifest()
        fp, stat = _derived_fingerprint(reg_dir, man, mpath, chunk_man)
        path = derived_path(reg_dir)
        d = _derived_read(path, fp)
        if d is None and build:
            import reg_attach
            d = _derived_build(reg_dir, man, reg_attach, naegyu_chunks)    # 지금 모듈(별표 캐시를 함께 채움)
            _derived_write(path, fp, d)
        if d is not None:
            d["_stat"] = stat
            _derived_prime_all(d)
        _DERIVED_MEMO[reg_dir] = (mkey, d)
        _DERIVED_MEMO.move_to_end(reg_dir)
        while len(_DERIVED_MEMO) > _DERIVED_MEMO_MAX:
            _DERIVED_MEMO.popitem(last=False)
        return d


def _derived_prime(d: dict, slug: str) -> None:
    """저장 색인의 별표·별지 목록을 reg_attach 캐시에 넣는다(그 규정 파일 크기·시각이 지문을 잰 때와 같을 때만)."""
    import reg_attach
    it = (d.get("attach") or {}).get(slug)
    st = (d.get("_stat") or {}).get(slug)
    if it is None or not st:
        return
    try:
        cur = os.stat(os.path.join(reg_attach.REG_DIR, slug, "index.html"))
    except OSError:
        return
    if [cur.st_size, int(cur.st_mtime)] != st:
        return
    cache = reg_attach._CACHE
    key = (slug, st[0], st[1])
    if key not in cache and len(cache) < 300:
        cache[key] = it


def _derived_prime_all(d: dict) -> None:
    import reg_attach
    if os.path.abspath(reg_attach.REG_DIR) != os.path.abspath(REG_DIR):
        return
    for slug in (d.get("attach") or {}):
        _derived_prime(d, slug)


def _query_vocab() -> set:
    """규정 낱말 집합(정확 일치 확인용)."""
    v = _QUERY_CORPUS.get("vocab")
    if v is None:
        v = _QUERY_CORPUS["vocab"] = set(_query_tokens())
    return v


def _word_in_regs(w: str) -> bool:
    """w 로 시작하는 낱말이 규정에 있는가(조사가 붙은 '여비를'도 '여비'로 인정)."""
    import bisect
    toks = _query_tokens()
    i = bisect.bisect_left(toks, w)
    return i < len(toks) and toks[i].startswith(w)


@app.route("/api/stats/visit", methods=["POST"])
def stats_visit():
    """방문 기록. new=true 는 세션당 한 번(방문수·방문자수), 이후는 접속 유지 신호(현재 접속자)."""
    be = _stats_backend()
    if not be:
        return jsonify({"ok": False, "enabled": False})
    if _BOT_RE.search(request.headers.get("User-Agent", "")) or _stats_limited("visit", 600):
        return jsonify({"ok": False})
    d = _json_body()
    if d is None:
        return _bad_body()
    vid = str(d.get("vid", ""))
    if not _VID_RE.match(vid):
        return jsonify({"ok": False, "error": "bad vid"}), 400
    vid = _vid_anon(vid)
    try:
        _stats_record_visit(vid, bool(d.get("new")))
        return jsonify({"ok": True})
    except Exception as e:
        print(f"[stats] visit 실패: {e}")
        return jsonify({"ok": False})


@app.route("/api/stats/summary")
def stats_summary():
    """접속자 통계: 오늘·어제·누적 방문수/방문자수, 현재 접속자, 최근 30일 추이"""
    if not _stats_backend():
        return jsonify({"enabled": False})
    hit = _stats_cache.get("summary")
    if hit and time.time() - hit[0] < 30:
        return jsonify(hit[1])
    try:
        out = {"enabled": True, **_stats_summary(30)}
    except Exception as e:
        print(f"[stats] summary 실패: {e}")
        return jsonify({"enabled": True, "error": "통계 저장소에 연결하지 못했습니다."})
    _stats_cache["summary"] = (time.time(), out)
    return jsonify(out)


# ── MCP — 직원이 각자 쓰는 AI 에서 내규를 찾아 쓰게(/mcp) ───────────────────────
import sys as _sys  # noqa: E402
import naegyu_mcp as _mcp_server  # noqa: E402
_mcp_server.register(app, _sys.modules[__name__])

# ── 규정 제·개정 에이전트(이 저장소의 api_server) — /agent/api/…·/mcp 를 같은 배포에서 받는다(naegyu_bridge.py) ──
import naegyu_bridge as _agent_bridge  # noqa: E402
_agent_bridge.install(app)
# ── 법제처 Open API(LAW_OC) 실패·미설정 → 법제처 공식 MCP 로 보완(law_mcp.py) ──
import law_mcp as _law_mcp  # noqa: E402
_law_mcp.install(app, OC, articles_view="get_law_articles", search_view="search_laws", check_view="law_check")
# ── 기관 선택(범용) — ALIO 기관을 고르면 그 기관 공시 내규로(naegyu_orgs.py) ──
_naegyu_orgs.register(app, _sys.modules[__name__])


if __name__ == "__main__":
    url = f"http://localhost:{PORT}"
    print("=" * 50)
    print(f"  📚  내규똑똑 — {ORG['name']} 내규·국가법령 검색")
    print(f"  🔗  {url}")
    print("  종료: Ctrl+C")
    print("=" * 50)
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    app.run(host="0.0.0.0", port=PORT, debug=False)
