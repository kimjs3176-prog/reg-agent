"""규정 제·개정 에이전트 — 내규 제정·개정 실무 지원 API.

기능
  · 내규 조문 구조 조회(장·조·항, 개정 이력 주석 제거)
  · 유사 규정·조문 검색(키워드 가중 + 의미 검색 결합)
  · 개정 조문 인용 영향 분석(같은 내규 내부 인용·다른 내규 인용·별표/별지 관련 조문)
  · 상위법 개정 영향 분석(상위법을 인용하는 내규 조문 탐지 → 개정 후보)
  · 조문 점검(조 번호·항/호 순서·인용 대상·구 명칭·내규명·어문 표기)과 전체 내규 일괄 점검
  · AI 초안 작성(제정: 조문 체계·표준 조문 / 개정: 조문 수정안·개정 이유)
    — AI 키가 없으면 표준 조문 골격(제정)을 템플릿으로 만들어 준다
  · 제·개정 문서 세트 한글(.hwpx) 저장

api_server.register 시 공통 헬퍼(AI 호출·의미 검색·HWPX 베이스)를 넘겨받는다.
작성 기준·절차·기관 명칭은 기관 프로필(org_config.json, ORG_CONFIG)에서 읽는다.
"""
from __future__ import annotations

import base64
import contextvars
import difflib
import functools
import hashlib
import io
import itertools
import json
import os
import re
import threading
import time
import zipfile

from flask import Blueprint, Response, has_request_context, jsonify, request

import alio
import notation
import reg_talk
import reg_chunks
import reg_lines

bp = Blueprint("reg_agent", __name__)
_CTX: dict = {}

# ── 요청 본문 정리: 잘못된 형식(배열·숫자 본문, 필드 타입 오류)은 기본값으로 바꿔 500 대신 400/정상 처리 ──
_STR_KEYS = {"text", "title", "reg", "slug", "query", "exclude", "law", "old", "new", "mode", "purpose", "intent",
             "effective", "contents", "filename", "request", "category", "dept", "provider", "api_key", "model",
             "q", "kw", "idx", "question"}
_STRLIST_KEYS = {"nos", "arts", "slugs", "names", "main", "focus", "orgs"}
_DICTLIST_KEYS = {"delegations", "targets", "refs", "blocks", "alio_refs", "history", "outline"}
_DICT_KEYS = {"moves", "ans", "law_info", "texts", "kinds"}
_MAX_LIST = 2000


_SURR = re.compile(r"[\ud800-\udfff]")


def _clean(v, depth=0):
    """짝 잃은 UTF-16 대리 문자(잘린 이모지 등)는 지운다 — 그대로 두면 UTF-8 로 쓸 때 500."""
    if isinstance(v, str):
        return _SURR.sub("", v)
    if depth > 8:
        return v
    if isinstance(v, list):
        return [_clean(x, depth + 1) for x in v]
    if isinstance(v, dict):
        return {(_clean(k) if isinstance(k, str) else k): _clean(x, depth + 1) for k, x in v.items()}
    return v


def _body() -> dict:
    b = request.get_json(silent=True)
    if not isinstance(b, dict):
        return {}
    b = _clean(b)
    out = dict(b)
    for k, v in b.items():
        if k in _STR_KEYS and not isinstance(v, str):
            out[k] = str(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else ""
        elif k in _STRLIST_KEYS:
            out[k] = [str(x) for x in v if isinstance(x, (str, int)) and not isinstance(x, bool)][:_MAX_LIST] \
                if isinstance(v, list) else []
        elif k in _DICTLIST_KEYS:
            out[k] = [x for x in v if isinstance(x, dict)][:_MAX_LIST] if isinstance(v, list) else []
        elif k in _DICT_KEYS:
            out[k] = {str(a): (c if isinstance(c, (str, dict, bool)) else str(c)) for a, c in v.items()} \
                if isinstance(v, dict) else {}
    if "addenda" in out and not isinstance(out["addenda"], (str, list)):
        out["addenda"] = ""
    return out


@bp.errorhandler(Exception)
def _api_error(e):
    """처리 중 예외는 HTML 대신 JSON 으로 돌려준다(HTTP 오류는 그 코드를 유지)."""
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        msg = {413: "보낸 내용이 너무 큽니다. 조문이나 표를 나눠서 다시 시도하세요.",
               400: "요청 형식이 올바르지 않습니다.", 404: "요청한 기능을 찾지 못했습니다.",
               405: "허용되지 않는 요청 방식입니다.", 429: "요청이 너무 잦습니다. 잠시 후 다시 시도하세요."}.get(e.code)
        return jsonify({"success": False, "error": msg or e.description or e.name}), e.code
    if isinstance(e, ValueError) and "integer string conversion" in str(e):   # 수천 자리 조 번호 같은 꾸민 입력 — 서버 오류가 아니다
        return jsonify({"success": False, "error": "조·항 번호가 너무 깁니다. 입력 형식을 확인하세요."}), 400
    import traceback
    traceback.print_exc()
    return jsonify({"success": False, "error": "요청을 처리하지 못했습니다. 입력 형식을 확인하세요."}), 500


def register(app, **ctx):
    """api_server 에서 호출. ctx: ai_generate, default_model_for, semantic_search,
    user_gemini_key, vec_ready, hwpx_base_bytes, hwpx_full_border."""
    _CTX.update(ctx)
    gen = _CTX.get("ai_generate")
    if gen and not getattr(gen, "_capped", False):
        def capped(provider, key, mdl, system, user, *a, **kw):
            # 화면에서 받은 글(목적·의도·요청 등)이 길이 상한 없이 프롬프트에 들어간다 — 한 번에 보낼 글을 자른다(서버 키 비용·제한 시간)
            if isinstance(user, str) and len(user) > _AI_USER_MAX:
                user = user[:_AI_USER_MAX] + "\n…(길어서 잘랐습니다)"
            return gen(provider, key, mdl, system, user, *a, **kw)
        capped._capped = True
        _CTX["ai_generate"] = capped
    app.register_blueprint(bp)


_AI_USER_MAX = 60000


@bp.before_request
def _ctx_in():
    c = parse_ctx(request.headers.get("X-RA-Ctx", ""))
    request.environ["ra.ctx_token"] = _REQ_CTX.set(c)


@bp.teardown_request
def _ctx_out(_exc=None):
    tok = request.environ.pop("ra.ctx_token", None)
    if tok is not None:
        try:
            _REQ_CTX.reset(tok)
        except ValueError:                                # 다른 컨텍스트에서 끝나면(드묾) 값만 지운다
            _REQ_CTX.set(None)


# ══════════════════════════════════════════════════════════════════════════
# 0. 기관 프로필(org_config.json) — 기관명·기관장·내규관리 규칙·절차·심의기준
# ══════════════════════════════════════════════════════════════════════════
_ORG_DEFAULT = {
    "org_name": "○○기관", "org_short": "기관", "head": "기관장", "deputy": "부기관장",
    "reg_word": "내규", "rules_name": "내규관리규칙", "email_domain": "example.or.kr",
    "notice_days": 20, "staff_days": 7, "stale_terms": [], "stale_words": [],
    "drafting_rules": [], "rules_summary": [], "review_criteria": [],
    "procedure": {"questions": [], "steps": []},
    "doc_refs": {},                     # 문서 문장에 붙이는 근거 조항(입안·심의·사전예고·의견수렴 등) — 비면 근거 문구를 뺀다
}


# 범용 MCP 전용 배포(MCP_ONLY=1): 이 저장소의 기관 프로필·내규(한국농업기술진흥원)를 싣지 않고, 다른 기관 사규를
# 원문·알리오로 받아 다루는 도구만 연다(mcp_server/core.py GENERIC_TOOLS). ORG_CONFIG 를 따로 주면 그 프로필을 쓴다.
MCP_ONLY = (os.environ.get("MCP_ONLY") or "").strip().lower() in ("1", "true", "yes", "on")


def load_org() -> dict:
    if MCP_ONLY and not os.environ.get("ORG_CONFIG"):
        return _check_org(dict(_ORG_DEFAULT))
    path = os.environ.get("ORG_CONFIG") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "org_config.json")
    org = dict(_ORG_DEFAULT)
    try:
        with open(path, encoding="utf-8") as f:
            org.update({k: v for k, v in json.load(f).items() if not k.startswith("_")})
    except FileNotFoundError:
        print(f"[reg-agent] 기관 프로필 없음({path}) — 기본값 사용")
    except Exception as e:
        print(f"[reg-agent] 기관 프로필 읽기 실패({path}): {e} — 기본값 사용")
    return _check_org(org)


def _check_org(org: dict) -> dict:
    """프로필 형식 검증 — 잘못된 항목은 버리고 경고만 남긴다(점검·검토 API 가 500 나지 않도록)."""
    def warn(msg):
        print(f"[reg-agent] 기관 프로필 경고: {msg}")
    for k in ("org_name", "org_short", "head", "deputy", "reg_word", "rules_name", "email_domain"):
        if not isinstance(org.get(k), str) or not org.get(k):
            warn(f"{k} 가 문자열이 아니어서 기본값을 씁니다.")
            org[k] = _ORG_DEFAULT[k]
    for k in ("notice_days", "staff_days"):
        try:
            org[k] = max(0, int(org.get(k)))
        except (TypeError, ValueError):
            warn(f"{k} 가 숫자가 아니어서 기본값을 씁니다.")
            org[k] = _ORG_DEFAULT[k]
    for k in ("stale_terms", "stale_words"):
        v = org.get(k) if isinstance(org.get(k), list) else []
        good = [x for x in v if isinstance(x, (list, tuple)) and len(x) == 2 and all(isinstance(y, str) and y for y in x)]
        if len(good) != len(v):
            warn(f"{k} 에서 [옛 명칭, 새 명칭] 형식이 아닌 항목 {len(v) - len(good)}개를 뺐습니다.")
        org[k] = good
    for k in ("drafting_rules", "rules_summary"):
        if not isinstance(org.get(k), list):
            org[k] = []
    org["rules_summary"] = [x for x in org["rules_summary"] if isinstance(x, (list, tuple)) and len(x) == 2]
    dr = org.get("doc_refs") if isinstance(org.get("doc_refs"), dict) else {}
    org["doc_refs"] = {str(k): v.strip() for k, v in dr.items() if isinstance(v, str) and v.strip()}
    if len(org["doc_refs"]) != len(dr):
        warn("doc_refs 에서 문자열이 아닌 값을 뺐습니다.")
    rc = org.get("review_criteria") if isinstance(org.get("review_criteria"), list) else []
    org["review_criteria"] = [c for c in rc if isinstance(c, dict) and c.get("id") and c.get("t")]
    if len(org["review_criteria"]) != len(rc):
        warn("review_criteria 에서 id·t 가 없는 항목을 뺐습니다.")
    pr = org.get("procedure") if isinstance(org.get("procedure"), dict) else {}
    pr["questions"] = [q for q in (pr.get("questions") or []) if isinstance(q, dict) and q.get("k") and q.get("q")]
    pr["steps"] = [st for st in (pr.get("steps") or []) if isinstance(st, dict) and st.get("id") and st.get("t")]
    org["procedure"] = pr
    return org


# ── 요청별 기관 프로필(범용 MCP) ────────────────────────────────────────────
# MCP 도구가 등록 내규가 아닌 다른 기관의 규정(붙여 넣은 원문·알리오 공시본)을 다룰 때, 엔진은 서버를 부를 때마다
# X-RA-Ctx 머리(base64url JSON: {"external":true, "org":{org_name,…}})를 붙인다. 그 요청에서만
#  · ORG 의 이름 항목(기관명·약칭·기관장·부기관장·내규 이름·내규관리 규정)은 넘겨받은 값으로,
#  · 우리 기관에만 맞는 항목(구 명칭·심의기준·작성 기준·절차·근거 조항·알리오 설정)은 비워 일반 기준으로,
#  · 등록 내규 목록(all_regs)은 빈 목록으로 본다 — 다른 기관 규정을 우리 내규와 대조해 엉뚱한 경고를 내지 않게.
# contextvars 라 동시에 들어온 다른 요청에는 번지지 않는다.
_REQ_CTX: contextvars.ContextVar = contextvars.ContextVar("ra_req_ctx", default=None)
_CTX_NAME_KEYS = ("org_name", "org_short", "head", "deputy", "reg_word", "rules_name")
_CTX_GENERIC_KEYS = ("stale_terms", "stale_words", "review_criteria", "drafting_rules", "rules_summary", "procedure", "lint_refs",
                     "doc_refs", "synonyms", "alio", "email_domain")


def parse_ctx(raw: str):
    """X-RA-Ctx 머리 → {"external": bool, "org": {이름 항목}} (잘못됐으면 None)."""
    raw = str(raw or "").strip()
    if not raw or len(raw) > 4000:
        return None
    try:
        d = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode("utf-8"))
    except Exception:
        return None
    if not isinstance(d, dict):
        return None
    org = {}
    for k in _CTX_NAME_KEYS:
        v = (d.get("org") or {}).get(k) if isinstance(d.get("org"), dict) else None
        if isinstance(v, str) and v.strip():
            org[k] = re.sub(r"[\r\n\t<>]", " ", v.strip())[:60]
    return {"external": bool(d.get("external")), "org": org}


def make_ctx(external: bool = False, org: dict | None = None) -> str:
    """parse_ctx 의 반대 — MCP 엔진이 붙일 머리 값."""
    body = {"external": bool(external), "org": {k: v for k, v in (org or {}).items() if k in _CTX_NAME_KEYS and isinstance(v, str) and v.strip()}}
    return base64.urlsafe_b64encode(json.dumps(body, ensure_ascii=False).encode("utf-8")).decode().rstrip("=")


def req_external() -> bool:
    c = _REQ_CTX.get()
    return bool(c and c.get("external"))


class _OrgView(dict):
    """기관 프로필 — 요청에 X-RA-Ctx 가 있으면 그 요청에서만 이름 항목을 바꾸고, 다른 기관이면 우리 기관 전용 항목을 비운다."""

    def _ovr(self, k):
        c = _REQ_CTX.get()
        if not c:
            return False, None
        if k in c["org"]:
            return True, c["org"][k]
        if c["external"] and k in _CTX_GENERIC_KEYS:
            return True, _ORG_DEFAULT.get(k)
        if c["external"] and k == "org_short" and "org_name" in c["org"]:
            return True, c["org"]["org_name"]
        return False, None

    def __getitem__(self, k):
        hit, v = self._ovr(k)
        return v if hit else dict.__getitem__(self, k)

    def get(self, k, default=None):
        hit, v = self._ovr(k)
        return v if hit else dict.get(self, k, default)

    def items(self):                                   # 화면 엔진에 주는 프로필(/api/regagent/config)도 같은 값을
        return [(k, self[k]) for k in dict.keys(self)]

    def values(self):
        return [self[k] for k in dict.keys(self)]


ORG = _OrgView(load_org())


def ofmt(s: str) -> str:
    """문구 속 {org}·{short}·{head}·{deputy}·{rules}·{notice_days}·{staff_days} 치환."""
    rep = {"org": ORG["org_name"], "short": ORG["org_short"], "head": ORG["head"],
           "deputy": ORG["deputy"], "rules": ORG["rules_name"], "reg": ORG["reg_word"],
           "notice_days": str(ORG["notice_days"]), "staff_days": str(ORG["staff_days"])}
    return re.sub(r"\{(\w+)\}", lambda m: rep.get(m.group(1), m.group(0)), str(s or ""))


# ══════════════════════════════════════════════════════════════════════════
# 1. 내규 본문 → 조문 구조
# ══════════════════════════════════════════════════════════════════════════
# 개정 이력 주석: <개정 2020.03.20., 2022.02.24.> · <2020.03.20.> · ＜신설 2013.6.27.＞
_ANNOT_ANGLE = re.compile(
    r"\s*[<＜〈]\s*(?:[가-힣][가-힣\s]{0,10}[:：]?\s*)?(?:(?:\d{4}|[’‘'`´]\s*\d{2,4})\s*[.\-]\s*\d{1,2}|\d{2}\.\s*\d{1,2}\.\s*\d{1,2})[^<>＜＞〈〉\n]{0,120}[>＞〉]")
# [본조신설 2020.03.20.] · [전문개정 …] · [본조제목변경 …]
_ANNOT_SQ = re.compile(
    r"\s*\[\s*(?:본조신설|전문개정|본조제목변경|제목개정|본조개정|본조이동|종전)[^\]\n]{0,80}\]"
    r"|\s*[〔\[](?=[^\]〕\n]{0,140}(?:\d{4}|제\s*\d+\s*조)|\s*[가-힣]{0,4}\s*(?:이동|종전|신설|개정)\s*[〕\]])"     # 날짜·조 번호가 있거나 그 말뿐일 때만 — ‘[규정 개정 신청서]’는 본문이다
    r"[^\]〕\n]{0,80}(?:이동|종전|신설|개정)[^\]〕\n]{0,60}[〕\]]")   # 짝이 안 맞는 “[제24조에서 이동 …〕”도
_CHAP_LINE = re.compile(r"^제\s*(\d+)\s*(장|절|관|편)\s*(.{0,40})$")
_ART_LINE = re.compile(
    r"^제\s*(\d+)\s*조(?:\s*의\s*(\d+))?\s*(?:[(（]\s*((?:[^()（）\n]|[(（][^()（）\n]{0,30}[)）]){0,60}?)\s*[)）]|(?=\s*(?:[<＜][^<>＜＞\n]{1,60}[>＞]\s*)*(?:[<＜〔\[【［]\s*)?(?:삭\s*제|종전))|(?=\s*①(?!\s*항))|\s*$)")
_ANNOT_ONLY = re.compile(r"[<＜〈〔\[【［(（][^\n]{0,60}?[>＞〉〕\]】］)）]|\d{4}\s*\.\s*\d{1,2}\s*\.\s*\d{1,2}\s*\.?")   # “제3조(삭제) <2020. 1. 1.>”의 개정 표기
_ADDENDA_LINE = re.compile(r"^[<＜【〔\[［]?\s*부\s*칙(?![가-힣])"
                           r"(?!\s*제\s*\d+\s*조(?:\s*의\s*\d+)?(?:\s*제\s*\d+\s*[항호])*\s*(?:에|의|를|을|와|과|및|에서|부터)(?![가-힣]{2}))")   # '부칙 제2조에 따른 위원'(줄로 갈린 본문)은 부칙 머리가 아니다          # 부칙 · 부 칙2023. 3. 15. · <부칙> · 【부칙】
_APPX_LINE = re.compile(r"^[\[［〔【<＜]\s*(별표|별지)")
# “[별표 1]을 참조한다”처럼 닫는 괄호 뒤에 조사가 붙으면 별표 머리가 아니라 본문 속 인용이다
_APPX_CITE = re.compile(r"^[\[［〔【<＜]\s*(?:별표|별지)[^\]］〕】>＞\n]{0,30}[\]］〕】>＞]\s*"
                        r"(?:을|를|에서|에|과|와|의|은|는|이|가|및|으로|로|에\s*따른|에\s*따라)(?![가-힣])")


def _appx_head(ln: str) -> bool:
    return bool(_APPX_LINE.match(ln)) and not _APPX_CITE.match(ln)


# 둥근 괄호·괄호 없는 머리 — “(별지 제1호 서식) <개정 …>”·“별지 제3호 서식 <신설>”. 본문 속 “(별표 1)”과 겹쳐서 본문·부칙이 끝난 자리에서만 머리로 본다
_APPX_SOFT = re.compile(r"^(?:[(（]\s*(?:별표|별지)\s*(?:제?\s*\d+(?:\s*[-–]\s*\d+)?\s*호?(?:\s*의\s*\d+)?)?\s*(?:서식)?\s*\d*\s*[)）]"
                        r"|(?:별표|별지)\s*제?\s*\d+\s*호?(?:\s*의\s*\d+)?\s*(?:서식)?(?=\s*[<＜〈]))\s*(?:$|[<＜〈\[［(（]|삭\s*제)")
_APPX_GAP = re.compile(r"^([\[［〔【<＜(（]?\s*)별\s+([표지])(?=\s*(?:제?\s*\d|[\]］〕】>＞)）]))")   # “[별 표 1]”
_APPX_OPEN = re.compile(r"^[\[［〔【(（]\s*별\s*[표지]\s*(?:제?\s*\d*)?$")


def _join_appx_heads(lines: list) -> list:
    """별표 머리의 낱말 사이 띄어쓰기를 없애고(“[별 표 1]”), 줄로 갈린 머리(“[별표”↵“1]”)를 잇는다."""
    out, i = [], 0
    while i < len(lines):
        ln = lines[i]
        if ln[:3].find("별") >= 0:
            if _APPX_OPEN.match(ln):
                for k in (1, 2, 3):
                    j = " ".join(lines[i:i + k + 1])
                    if i + k < len(lines) and len(j) <= 40 and re.fullmatch(r"[\[［〔【(（]\s*별\s*[표지]\s*제?\s*\d*\s*호?(?:\s*의\s*\d+)?\s*(?:서식)?\s*[\]］〕】)）]", j):
                        ln, i = j, i + k
                        break
            ln = _APPX_GAP.sub(r"\1별\2", ln)
        out.append(ln)
        i += 1
    return out


# “(별표 1) 공무직근로자 정원표” — 둥근 괄호 뒤에 표 이름이 이어진 머리. 조사로 이어지거나 “…한다.”로 끝나면 문장이다
_APPX_SOFT_T = re.compile(r"^[(（]\s*(?:별표|별지)\s*(?:제?\s*\d+(?:\s*[-–]\s*\d+)?\s*호?(?:\s*의\s*\d+)?)?\s*(?:서식)?\s*\d*\s*[)）]\s*"
                          r"(?!(?:을|를|에서|에|과|와|의|은|는|이|가|및|으로|로|중|또는)(?![가-힣]))[^.。]{1,50}$")


def _appx_soft(lines: list, i: int, no: str = "") -> bool:
    """본문에서는 뒤에 더 큰 번호의 조도 부칙도 없을 때만, 부칙에서는 뒤에 다른 부칙이 없을 때만 머리로 본다."""
    ln = lines[i]
    if not (_APPX_SOFT.match(ln) or (_APPX_SOFT_T.match(ln) and not ln.endswith(("다", ",", "·")))):
        return False
    return not (no and _later_main_art(lines, i, no)) and not any(_ADDENDA_LINE.match(x) for x in lines[i + 1:])
_HANG_CH = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
_MOK_CH = "가나다라마바사아자차카타파하"

# 내규 명칭 접미어(상위법과 구분하는 데 쓴다)
_REG_SUFFIX = ("정관", "규정", "규칙", "세칙", "지침", "요령", "기준", "매뉴얼",
               "강령", "헌장", "수칙", "예규", "조례", "훈령", "고시")       # 지자체 자치법규·중앙부처 행정규칙도 같은 틀로 다룬다
# 기관명·직위 변경 전 구 명칭(기관 프로필 stale_terms·stale_words)
def _stale_terms() -> list:
    return [tuple(x) for x in ORG.get("stale_terms") or []]


def _stale_words() -> list:                                          # 단어 경계로만 찾는 짧은 말
    return [tuple(x) for x in ORG.get("stale_words") or []]
# 이름이 내규처럼 보이지만 국가 법령·정부 규정인 것(인용 관계·명칭 점검에서 외부 규범으로 본다)
_EXTERNAL_REGS = {re.sub(r"\s+", "", str(x)) for x in ORG.get("external_regs") or [] if str(x).strip()}
# 알기 쉬운 표기(법제처 「알기 쉬운 법령 정비기준」 중 내규에 자주 나오는 것)
_B = r"(?<![가-힣])"      # 앞이 한글이 아님(“공동조사”의 “동조”, “비상기구”의 “상기” 제외)
_STYLE_RULES = [
    (r"각호", "각 호"), (r"각항", "각 항"), (_B + r"동조(?=\s|제|의|에|를|$)", "같은 조"), (_B + r"동항(?=\s|제|의|에|$)", "같은 항"),
    (_B + r"동호(?=\s|의|에|$)", "같은 호"), (_B + r"동법(?![가-힣])", "같은 법"), (r"당해", "해당"), (r"익일", "다음 날"),
    (r"익월", "다음 달"), (r"금번", "이번"), (r"기타\s", "그 밖의 "), (_B + r"상기(?=\s|의|한|와|$)", "위"),
    (r"제반", "여러"), (r"감안하여", "고려하여"), (r"을 요하는", "이 필요한"),
    (r"를 요하는", "가 필요한"),
]


_DINGBAT_HANG = {0x2780 + i: 0x2460 + i for i in range(10)}     # ➀➁…➉ → ①②…⑩


# 정규식은 미리 한 번만 만든다(건강검진은 내규 전체의 줄·조문마다 부르므로 re.sub(문자열) 의 캐시 조회도 쌓인다).
# 줄 단위 판(_TIDY_*)과 글 전체를 한 번에 다루는 판(_TIDY_*_T: 줄바꿈을 넘지 않는 공백만)은 줄마다 결과가 같다.
_TIDY_OPEN = re.compile(r"([「『“‘(\[［〔])\s+")
_TIDY_CLOSE = re.compile(r"\s+([」』”)\]］〕]|’(?!\s?\d))")          # “<개정 ’15. 2. 13.>”의 ’는 닫는 따옴표가 아니라 줄인 연도
_TIDY_DOT = re.compile(r"\s*·\s*")
_TIDY_OPEN_T = re.compile(r"([「『“‘(\[［〔])[^\S\n]+")
# 빈칸 묶음의 첫 자리에서만 맞춰 본다(?<!…) — 긴 빈칸 줄에서 자리마다 다시 훑어 오래 걸리지 않게
_TIDY_CLOSE_T = re.compile(r"(?<![^\S\n])[^\S\n]+([」』”)\]］〕]|’(?![^\S\n]?\d))")
_TIDY_DOT_T = re.compile(r"(?<![^\S\n])[^\S\n]*·[^\S\n]*")
_TIDY_SP = re.compile(r"[^\S\n]+")          # 빈칸 묶음(전각 빈칸 U+3000·NBSP 포함)을 한 칸으로 — 남겨 두면 뒤 정규식들이 긴 빈칸에서 느려진다


_CORNER = str.maketrans("｢｣⸢⸥⸀⌜⌟", "「」「」「「」")        # 모양만 다른 낫표


def _tidy_chars(s: str) -> str:
    return (s.replace("․", "·").replace("ㆍ", "·").replace("\u00a0", " ")
            .replace("ⓛ", "①").replace("･", "·").replace("‧", "·")).translate(_CORNER).translate(_DINGBAT_HANG)


def _tidy(s: str) -> str:
    """hwp 변환 잔재(괄호·따옴표 안쪽 공백, 가운뎃점 변형) 정리."""
    s = _tidy_chars(s)
    s = _TIDY_OPEN.sub(r"\1", s)
    s = _TIDY_CLOSE.sub(r"\1", s)
    s = _TIDY_DOT.sub("·", s)
    s = _TIDY_SP.sub(" ", s)
    return s.strip()


def _tidy_lines(text: str) -> list:
    """[_tidy(줄) for 줄 in text 의 줄] 에서 빈 줄을 뺀 것 — 글 전체에 정규식을 한 번씩만 돌린다(줄마다 부르는 것보다 훨씬 빠르다)."""
    s = _tidy_chars((text or "").replace("\r", ""))
    s = _TIDY_OPEN_T.sub(r"\1", s)
    s = _TIDY_CLOSE_T.sub(r"\1", s)
    s = _TIDY_DOT_T.sub("·", s)
    s = _TIDY_SP.sub(" ", s)
    return [x for x in (ln.strip() for ln in s.split("\n")) if x]


# 괄호 속 개정 표기 — ‘(2015.3.27. 본항개정)’, ‘(2015.12.30, 2019.9.24. 본항개정)’, ‘(2022.12.30. 본호삭제)’
_REV_PAREN = re.compile(r"[(（]\s*\d{4}\s*\.[^()（）\n]{0,80}?(?:개정|신설|삭제|이동)\s*[)）]")


def strip_annot(s: str) -> str:
    s = _ANNOT_ANGLE.sub("", s)
    s = _ANNOT_SQ.sub("", s)
    return s.strip()


_ART_KEY = re.compile(r"(\d+)(?:의(\d+))?")


def art_key(no: str):
    m = _ART_KEY.match(str(no or ""))
    return (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)


def art_label(no: str) -> str:
    a, b = art_key(no)
    return f"제{a}조" + (f"의{b}" if b else "")


def _later_main_art(lines: list, i: int, no: str) -> bool:
    """lines[i] 뒤(부칙 머리 전)에 번호가 더 큰 본문 조가 이어지는가 — 본문 속 ‘제2조(시행일)’를 부칙으로 잘못 보지 않게."""
    for ln in lines[i + 1:]:
        if _ADDENDA_LINE.match(ln) or _appx_head(ln):
            return False
        ma = _ART_LINE.match(ln)
        if ma:
            nx = ma.group(1) + (("의" + ma.group(2)) if ma.group(2) else "")
            return art_key(nx) > art_key(no)
    return False


_CITE_PREV = re.compile(r"(?:」|』|[가-힣](?:(?<![방불편문용])법|(?<![명수발지요])령|규칙)|같은\s*법|이하\s*[^)]{0,20}\))\s*$")
_CITE_TAIL = re.compile(r"\s*(?:제\s*\d+\s*[항호]|에\s*따|에\s*의|에서|의\s|및|또는|부터|까지|각\s*호|단서|본문)")
# parse_text 가 줄마다 쓰는 정규식
_PT_SPLIT_HEAD = re.compile(r"(?:^|\s)(제\s*\d+\s*조(?:\s*의\s*\d+)?)$")
_PT_DEL_AT = re.compile(r"(?<=[.。])\s*(?=제\s*\d+\s*조(?:의\s*\d+)?\s*삭\s*제(?![가-힣]))"
                        # 제목 없이 개정 표기만 남은 조가 앞 조 끝에 붙은 것 — “… 성립한다.(96.3.11.개정) 제 179 조 ① (93.5.18.개정)(96.3.11.삭제)”
                        r"|(?<=[)）가-힣.])\s*(?=제\s*\d+\s*조(?:\s*의\s*\d+)?\s*①\s*(?:및\s*②\s*)?[(（][\d.,\s’'‘]+(?:신설|개정|삭\s*제)[)）])")
_PT_END_DOT = re.compile(r"[.。]$")
_PT_WS = re.compile(r"\s+")
# 한 글자 조사는 뒤에 한글이 붙지 않을 때만 — “제9조의2(명령휴가) 은행은 …”·“과장은 …”으로 시작하는 본문을 인용으로 보지 않는다
_PT_CITE_HEAD = re.compile(r"\s*(?:에\s*따라|에\s*따른|에\s*의하여|에\s*의한|의\s*규정|에서|에도|에\s*(?:정한|해당)|(?:의|에|부터|까지|으로)(?=\s|$)|(?:을|를|은|는|와|과|및)(?![가-힣])"
                           r"|제\s*\d+\s*[항호])")   # “제5조(연차휴가)제2항에 따른 …”은 인용이다
_PT_DEL_HEAD = re.compile(r"\s*(?:[<＜][^<>＜＞\n]{1,60}[>＞]\s*)*[<＜〔\[【［]?\s*(?:삭\s*제|종전)")
_PT_DEL_RAW = re.compile(r"^[<＜〈〔\[(（]?\s*삭\s*제")
_PT_DEL_TITLE = re.compile(r"\s*삭\s*제\s*")
# 조 제목 자리에 개정 표기만 남은 삭제 조 — ‘제7조의5(2019.9.24. 본조삭제)’, ‘제3조(2020. 1. 1. 삭제)’
_PT_DEL_TITLE_NOTE = re.compile(r"\s*[’‘']?(?:\d{2}(?:\d{2})?\s*\.\s*\d{1,2}\s*\.\s*\d{1,2}\s*\.?\s*,?\s*)+(?:본\s*조\s*)?삭\s*제\s*|\s*본\s*조\s*삭\s*제\s*")
_PT_DEL_BODY = re.compile(r"^[<＜〈〔\[【［]?\s*(?:삭\s*제|종전)\s*[〕\]】］〉>＞]?\s*(?:[<＜〈〔\[(（][^\n]{0,40}[>＞〉〕\])）]|\d{4}\s*\.\s*\d{1,2}\s*\.\s*\d{1,2}\s*\.?)?\s*$")


_PT_DEL_NOTES = re.compile(r"\s*[’‘']?\d{2,4}\s*\.\s*\d{1,2}\s*\.\s*\d{1,2}\s*\.?\s*(?:전문\s*|본\s*조\s*)?(?:개정|신설)\s*")   # “(81.3.5.개정)(86.1.1.삭제)”
_PT_DEL_LAST = re.compile(r"\s*(?:[(（][^()（）\n]{0,60}[)）]\s*)*[(（]\s*[’‘']?\d{2,4}\s*\.\s*\d{1,2}\s*\.\s*\d{1,2}\s*\.?\s*삭\s*제\s*[)）]\s*$")
# 한 줄에 묶어 지운 조 — “제 14 조 및 제 15 조 (95.3.25.삭제)”, “제269조 내지 제270조 삭제 <2020.1.1.>”
_PT_DEL_RANGE = re.compile(
    r"제\s*(\d{1,4})\s*조\s*(내지|부터|및|[~∼～․ㆍ·,-])\s*제\s*(\d{1,4})\s*조(?:\s*까지)?\s*"
    r"(?:[(（<＜〔\[]\s*[’‘']?(?:\d{2,4}\s*\.\s*\d{1,2}\s*\.\s*\d{1,2}\s*\.?\s*)?삭\s*제[^()（）<>＜＞〔〕\[\]]{0,30}[)）>＞〕\]]"
    r"|삭\s*제\s*(?:[(（<＜〔\[][^()（）<>＜＞〔〕\[\]]{0,40}[)）>＞〕\]])?)\s*$")


def _split_del_range(ln: str) -> list:
    """묶어 지운 조를 조마다 한 줄(“제14조 삭제”)로 편다. 아니면 그대로."""
    m = _PT_DEL_RANGE.search(ln)
    if not m or m.start() and not re.search(r"[)）>＞〕\].。]\s*$|삭\s*제\s*$", ln[:m.start()]):
        return [ln]
    a, b = int(m.group(1)), int(m.group(3))
    if not a < b <= a + 60 or m.group(2) in ("및", ",", "·", "ㆍ", "․") and b != a + 1:
        return [ln]
    head = ln[:m.start()].strip()
    return ([head] if head else []) + [f"제{n}조 삭제" for n in range(a, b + 1)]


def _cite_continues(lines: list, i: int, rest: str) -> bool:
    """제목 없는 “제N조” 줄(lines[i])이 조 머리가 아니라 앞 줄에서 이어지는 인용인가 —
    앞 줄이 법령명(「…」·…법·…령)으로 끝나거나, 뒤에 항·호·조사(“제1항”·“에 따라”)가 이어진다."""
    tail = rest.strip() or (lines[i + 1] if i + 1 < len(lines) else "")
    prev = lines[i - 1] if i > 0 else ""
    if _CITE_PREV.search(prev):
        return True
    return bool(_CITE_TAIL.match(tail))


# 목차 — 본문 앞에 조 제목만 늘어놓은 줄(“제 1 조 목 적 5”·“제1조목 적·····3”·“제1조 명칭”)과 장 제목·“부 칙 17”.
#  그대로 두면 목차의 ‘부 칙’ 줄에서 부칙이 시작된 것으로 읽어 본문 조문을 모두 놓친다
_TOC_ART = re.compile(r"^제\s*(\d+)\s*조(?:\s*의\s*\d+)?(?!\s*[(（])\s*(.{0,50}?)\s*(?:[·.…∙ㆍ_\-]{2,}\s*)?\d{0,3}$")
_TOC_DOTS = re.compile(r"[·.…∙ㆍ]{5,}")                    # 점선 목차(“제1조목 적·········3”)
_TOC_HEAD = re.compile(r"^(?:목\s*차|차\s*례)$")
_TOC_MISC = re.compile(r"^(?:[<＜【〔\[［]?\s*부\s*칙\s*[>＞】〕\]］]?|[<＜【〔\[［]?\s*(?:별표|별지)[^.。]{0,40}?)\s*(?:[·.…∙ㆍ_\-]{2,}\s*)?\d{0,3}$")


def _toc_line(ln: str):
    """목차 줄이면 'art'(조 제목)·'other'(장·부칙·별표·‘목차’), 아니면 None."""
    if len(ln) > 70 or re.search(r"다[.。]?\s*$", ln):
        return None
    if _TOC_ART.match(ln):
        return "art"
    if _TOC_HEAD.match(ln) or _TOC_MISC.match(ln) or (_CHAP_LINE.match(ln) and len(ln) <= 44):
        return "other"
    return None


def _drop_toc(lines: list) -> list:
    """첫 조문 앞의 목차 덩어리를 뺀다 — 조 제목만 있는 줄이 셋 이상 이어지고, 그 첫 조가 뒤에 본문 조문으로 다시 나올 때만."""
    first_art = next((k for k, x in enumerate(lines) if _ART_LINE.match(x) and re.match(r"^제\s*\d+\s*조(?:\s*의\s*\d+)?\s*[(（]", x)), None)
    if first_art:                                          # 첫 본문 조문 앞의 점선 목차 줄(한 줄로 붙은 목차·“부 칙·····”)
        lines = [x for k, x in enumerate(lines) if k >= first_art or not _TOC_DOTS.search(x)]
    last_head = {}                                           # 조 번호 → 그 조 머리(“제N조(”)가 마지막으로 나온 줄 — 줄마다 다시 훑지 않는다
    for k, x in enumerate(lines):
        mh = re.match(r"^제\s*(\d+)\s*조\s*[(（]", x)
        if mh:
            last_head[mh.group(1)] = k
    i = 0
    while i < len(lines):
        if _ART_LINE.match(lines[i]) and not _TOC_ART.match(lines[i]):
            return lines                                     # 목차보다 본문 조문이 먼저 나왔다
        if _toc_line(lines[i]) is None:
            i += 1
            continue
        j, arts, first = i, 0, None
        # 목차 속 오타 줄(“게49조 자본적 지출 15”)은 앞뒤가 목차면 함께 뺀다
        gap = lambda k: (k + 1 < len(lines) and len(lines[k]) <= 50 and re.search(r"\s\d{1,3}$", lines[k])
                         and _toc_line(lines[k + 1]))
        while j < len(lines) and (_toc_line(lines[j]) or gap(j)):
            if _toc_line(lines[j]) == "art" and _TOC_ART.match(lines[j]):
                arts += 1
                if first is None:
                    first = re.sub(r"\s+", "", _TOC_ART.match(lines[j]).group(0))[:6]
                    first = re.match(r"제\d+조", first).group(0) if re.match(r"제\d+조", first) else None
            j += 1
        if arts >= 3 and first and last_head.get(first[1:-1], -1) >= j:
            return lines[:i] + lines[j:]
        i = j if j > i else i + 1
    return lines


_UNT_HEAD = re.compile(r"^제\s*(\d+)\s*조(?:\s*의\s*(\d+))?()\s+(?=[가-힣「“])")     # 셋째 묶음(제목)은 빈 글 — _ART_LINE 과 자리를 맞춘다


def _untitled_head(lines: list, i: int, cur_no: str):
    """제목 괄호 없이 본문이 바로 이어지는 조(“제28조 본 규정에서 정하지 아니한 …”·“제22조의2 비공개 대상”)의 머리.
    앞 문장이 끝난 줄 다음이고, 번호가 바로 다음이며, 뒤에 그다음 조가 나올 때만 — 줄로 갈린 인용(“↵제28조 및 …”)과 가른다."""
    m = _UNT_HEAD.match(lines[i])
    if not m or i == 0 or _PT_CITE_HEAD.match(lines[i][m.end(1):]) or _cite_continues(lines, i, lines[i][m.end():]):
        return None
    if not (re.search(r"[.。>＞\])]\s*$", lines[i - 1]) or _CHAP_LINE.match(lines[i - 1])):
        return None
    n, sub = int(m.group(1)), int(m.group(2) or 0)
    c = art_key(cur_no)
    if (n, sub) not in ((c[0] + 1, 0), (c[0], c[1] + 1 if c[1] else 2)):
        return None
    for x in lines[i + 1:i + 60]:
        a = _ART_LINE.match(x)
        if a:
            k = (int(a.group(1)), int(a.group(2) or 0))
            return m if k in ((n + 1, 0), (n, sub + 1 if sub else 2)) else None
    return None


def _addenda_head_later(lines: list, i: int) -> bool:
    """i 줄 뒤에 '부칙' 머리 줄이 따로 있는가 — 있으면 '제N조(적용례)'처럼 부칙 같은 제목의 마지막 조도 본문이다."""
    return any(_ADDENDA_LINE.match(x) for x in lines[i + 1:])


def parse_text(text: str, clean: bool = True) -> dict:
    """평문(규정 본문 또는 사용자가 쓴 초안) → 조문 구조.

    반환: {articles:[{no,title,body,chapter,deleted}], chapters:[...],
           addenda:str, appendix:str, preamble:str}
    clean=True 면 개정 이력 주석을 제거한다.
    """
    lines = _tidy_lines(text)
    # 한 줄 안에 여러 조문이 이어진 경우(평문 붙여넣기)를 위해 조문 시작 앞에서 줄을 나눈다
    # "…한다. 제9조" / "(성과급)…" 처럼 조 번호와 제목이 줄로 갈린 경우 다음 줄로 붙인다
    for i in range(len(lines) - 1):
        mt = _PT_SPLIT_HEAD.search(lines[i])
        if mt and lines[i + 1].startswith(("(", "（")):
            lines[i] = lines[i][:mt.start(1)].rstrip()
            lines[i + 1] = mt.group(1) + lines[i + 1]
    split_lines = []
    for ln in lines:
        if not ln:
            continue
        pos = [m.start() for m in reg_chunks._ART_AT.finditer(ln)
               if m.start() > 0 and reg_chunks._valid_start(ln, m.start())]
        pos += [m.start() for m in _PT_DEL_AT.finditer(ln)]
        cut = 0
        for p in sorted(set(pos)):
            if ln[cut:p].strip():
                split_lines.append(ln[cut:p].strip())
            cut = p
        split_lines.append(ln[cut:].strip())
    split_lines = [x for ln in split_lines for x in (_split_del_range(ln) if "삭" in ln else [ln])]

    split_lines = _drop_toc(_join_appx_heads(split_lines))
    arts, chapters = [], []
    pre, add, appx = [], [], []
    zone = "pre"            # pre → body → addenda → appendix
    cur = None
    chapter = ""
    for li, ln in enumerate(split_lines):
        if zone in ("pre", "body"):
            if _ADDENDA_LINE.match(ln):
                zone = "addenda"
                add.append(ln)
                continue
            if arts and (_appx_head(ln) or _appx_soft(split_lines, li, arts[-1]["no"])):
                zone = "appendix"
                appx.append(ln)
                continue
            mc = _CHAP_LINE.match(ln)
            if mc and len(ln) <= 44 and not _PT_END_DOT.search(ln):
                chapter = _PT_WS.sub(" ", ln).strip()
                chapters.append(chapter)
                continue
            ma = _ART_LINE.match(ln)
            if ma and _PT_CITE_HEAD.match(ln[ma.end():]):
                ma = None                 # 줄 머리에 온 인용(“제2조(…)에 따라 …”)
            if ma and re.search(r"(?<![가-힣])제\s+조", ma.group(3) or ""):
                ma = None                 # 숫자가 빠진 “제 조”가 든 제목 — 뒤섞인 PDF 본문에서 줄 머리로 밀려온 인용(“제5조(공가 제 조 특별휴가 …”). “내부통제 조직”은 낱말이다
            if ma and ma.group(3) is None and not _PT_DEL_HEAD.match(ln[ma.end():]) \
                    and _cite_continues(split_lines, li, ln[ma.end():]):
                ma = None                 # 줄로 갈린 법령 인용(“「국가계약법 시행령」↵제85조의2↵제1항에 따라”)
            if not ma and cur is not None:
                ma = _untitled_head(split_lines, li, cur["no"])
            if ma:
                no = ma.group(1) + (("의" + ma.group(2)) if ma.group(2) else "")
                # 번호가 제1조로 되돌아가거나 '시행일' 조가 나오면 부칙(조 형식)으로 본다
                ttl = (ma.group(3) or "").strip()
                if arts and art_key(no) == (1, 0) and ttl and all(not a["title"] for a in arts):
                    # 앞에 잡힌 조가 모두 제목(괄호) 없는 줄 — 괄호 없이 적은 목차(“제9조 삭제”·“제10조 여비의선지급”)였다.
                    # 본문 제1조(목적)를 부칙으로 버리지 않고 목차를 앞글로 돌린다(한국마사회 여비규정 PDF)
                    for a in arts:
                        pre.extend([f"{art_label(a['no'])} " + " ".join(a["lines"])] if a["lines"] else [art_label(a["no"])])
                    arts, cur = [], None
                if arts and (art_key(no) == (1, 0) and art_key(arts[-1]["no"]) >= (2, 0)
                             or ttl in ("시행일", "경과조치", "다른 내규의 개정", "적용례")
                             and (art_key(no) <= art_key(arts[-1]["no"])
                                  or not _later_main_art(split_lines, li, no) and not _addenda_head_later(split_lines, li))):
                    zone = "addenda"
                    add.append(ln)
                    continue
                zone = "body"
                rest = ln[ma.end():].strip()
                cur = {"no": no, "title": (ma.group(3) or "").strip(), "lines": [],
                       "chapter": chapter}
                if rest:
                    cur["lines"].append(rest)
                arts.append(cur)
                continue
            if zone == "pre":
                pre.append(ln)
            elif cur is not None:
                cur["lines"].append(ln)
        elif zone == "addenda":
            if _appx_head(ln) or _appx_soft(split_lines, li):
                zone = "appendix"
                appx.append(ln)
            else:
                add.append(ln)
        else:
            appx.append(ln)

    out = []
    for a in arts:
        body = "\n".join(a["lines"]).strip()
        raw = body
        if clean:
            body = "\n".join(x for x in (strip_annot(l) for l in body.split("\n")) if x)
        deleted = (not body and (not a["title"] or bool(_PT_DEL_RAW.match(raw)))) \
            or bool((_PT_DEL_TITLE.fullmatch(a["title"]) or _PT_DEL_TITLE_NOTE.fullmatch(a["title"]))
                    and not _ANNOT_ONLY.sub("", body).strip()) \
            or bool(_PT_DEL_BODY.match(body)) \
            or bool(_PT_DEL_NOTES.fullmatch(a["title"]) and _PT_DEL_LAST.match(raw))
        out.append({"no": a["no"], "title": a["title"], "body": body,
                    "chapter": a["chapter"], "deleted": deleted})
    return {"articles": out, "chapters": chapters, "addenda": "\n".join(add),
            "appendix": "\n".join(appx), "preamble": "\n".join(pre)}


# ── 번들 내규 전체 캐시 ────────────────────────────────────────────────────
_REG_CACHE = {"key": None, "regs": None, "cur": None}      # cur: (regs, 세대) — 다시 읽을 때마다 세대가 오른다
_REG_LOCK = threading.Lock()


def _regs_key(regs):
    """파생 캐시의 열쇠: 번들 내규 목록이면 (세대, 개수), 그 밖의 목록(외부 요청의 []·임시 목록)이면 None — 공유 캐시를 쓰지 않는다.
    목록의 id 는 목록이 버려진 뒤 다른 목록에 다시 쓰일 수 있어 열쇠로 쓰지 않는다."""
    c = _REQ_CTX.get()
    if c and c.get("org"):                    # 이 요청만 기관 이름(기관장·약칭 등)을 바꿔 쓴다 — 그 이름으로 만든 결과를 공유 캐시에 넣지 않는다
        return None
    cur = _REG_CACHE.get("cur")
    return (cur[1], len(regs)) if cur and cur[0] is regs else None


def _cache_get(cache: dict, k, field: str = "v", keyf: str = "key"):
    """(맞음, 값) — 캐시를 한 번에 떠서 읽는다(확인과 읽기 사이에 다른 요청이 바꿔도 다른 세대 값을 돌려주지 않게)."""
    snap = dict(cache)
    if k is not None and snap.get(keyf) == k:
        return True, snap.get(field)
    return False, None


def _cache_put(cache: dict, k, keyf: str = "key", **vals):
    if k is not None:
        cache.update({keyf: k, **vals})


def _manifest():
    return reg_chunks.load_manifest()


def _reg_raw_text(slug: str) -> str:
    base = os.path.join(reg_chunks.REG_DIR, slug)
    p = os.path.join(base, "text.txt")
    if os.path.exists(p):
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read()
    p = os.path.join(base, "index.html")
    if os.path.exists(p):
        with open(p, encoding="utf-8", errors="replace") as f:
            return reg_chunks.html_to_text(f.read())
    return ""


def all_regs() -> list:
    """[{slug,title,category,revision,articles,addenda,appendix,body}] — 매니페스트 변경 시 재구성.
    다른 기관 규정을 다루는 요청(X-RA-Ctx external)에서는 빈 목록 — 우리 내규와 대조하지 않는다."""
    if MCP_ONLY or req_external():
        return []
    try:
        key = os.path.getmtime(reg_chunks.MANIFEST)
    except OSError:
        key = 0
    with _REG_LOCK:
        if _REG_CACHE["regs"] is not None and _REG_CACHE["key"] == key:
            return _REG_CACHE["regs"]
        regs = []
        for m in _manifest():
            slug = m.get("slug")
            if not slug:
                continue
            raw = _reg_raw_text(slug)
            if not raw:
                continue
            p = parse_text(raw)
            regs.append({"slug": slug, "title": m.get("title") or slug.replace("_", " "),
                         "category": m.get("category", ""), "revision": m.get("revision", ""),
                         "articles": p["articles"], "chapters": p["chapters"],
                         "addenda": p["addenda"], "appendix": p["appendix"],
                         # 헌장·선언문처럼 처음부터 조(제N조) 체계가 아닌 문서 — “읽지 못함”과 구별한다
                         "noart": not p["articles"] and not re.search(r"^\s*제\s*\d*\s*조", raw, re.M)})
        gen = (_REG_CACHE["cur"] or (None, 0))[1] + 1
        _REG_CACHE.update({"key": key, "regs": regs, "cur": (regs, gen)})
        return regs


_NK_RE = re.compile(r"[\s·ㆍ․‧･_]")


_NK_NO = re.compile(r"^\s*\d{1,4}(?:-\d{1,3})?\.\s*(?=[가-힣])")   # 이름 앞 분류 번호(“302. 직제규정시행세칙”) — 본문은 번호 없이 인용한다
_NK_NO_END = re.compile(r"\s*[(（]\s*\d{3,5}(?:-\d{1,3})?\s*[)）]\s*$")   # 이름 뒤 규정 번호(“인사규정(3100)”·“휴직자 복무관리 지침(3230-2)”)


def _plain_title(t: str) -> str:
    """분류 번호를 뗀 규정 이름(“여비규정(4200)” → “여비규정”) — 이름 끝이 규정·세칙인지 볼 때 쓴다."""
    return _NK_NO_END.sub("", _NK_NO.sub("", str(t or ""))).strip()


def _nk(s: str) -> str:
    return _NK_RE.sub("", _NK_NO_END.sub("", _NK_NO.sub("", s or ""))).lower()


def _nk_own(k: str) -> str:
    """정규화한 내규명에서 앞에 붙은 우리 기관 이름을 뗀다(「○○원 정보보안지침」 = 「정보보안지침」)."""
    for t in (ORG["org_name"], ORG["org_short"]):
        n = _nk(t or "")
        if n and k.startswith(n) and len(k) - len(n) >= 3:
            return k[len(n):]
    return k


def _reg_key(nm: str, names: dict) -> str:
    """「nm」 이 가리키는 우리 내규의 정규화 이름(없으면 nm 그대로의 키) — 기관 이름을 붙이거나 뺀 표기도 같은 내규로 본다."""
    k = _nk(nm)
    if k in names:
        return k
    s = _nk_own(k)
    if s in names:
        return s
    return next((n + s for n in (_nk(ORG["org_name"] or ""), _nk(ORG["org_short"] or "")) if n and n + s in names), k)


def find_reg(slug: str = "", title: str = ""):
    regs = all_regs()
    for r in regs:
        if slug and r["slug"] == slug:
            return r
    t = _nk(title)
    if t:
        for r in regs:
            if _nk(r["title"]) == t:
                return r
        for r in regs:
            if t in _nk(r["title"]):
                return r
    return None


def resolve_reg(b: dict):
    """요청의 대상 내규: 등록된 내규(slug·reg) 또는 붙여넣은 원문(text). 없으면 None."""
    if (b.get("text") or "").strip() and not b.get("slug"):
        p = parse_text(b["text"])
        if not p["articles"]:
            return None
        return {"slug": "", "title": (b.get("reg") or "붙여넣은 내규").strip(), "category": "",
                "revision": "", "articles": p["articles"], "chapters": p["chapters"],
                "addenda": p["addenda"], "appendix": p["appendix"], "pasted": True}
    return find_reg(b.get("slug", ""), b.get("reg", ""))


def _reg_arts(title: str) -> dict:
    """내규명 → {조 번호 키: 조문}. 다른 내규 조문 인용을 확인할 때 쓴다."""
    regs = all_regs()
    arts = _names_cache(regs)["arts"]
    if title not in arts:
        r = next((x for x in regs if x["title"] == title), None)
        arts[title] = {art_key(a["no"]): a for a in r["articles"]} if r and r["articles"] else {}
    return arts[title]


_DELEG_RE = re.compile(r"(시행세칙|세칙)(?:으로|로|에서)\s*(?:따로\s*)?정한다")


def delegation_check(title: str, arts: list) -> list:
    """「X」에서 “…은 시행세칙으로 정한다”고 맡긴 조문 → 「X 시행세칙」이 그 조를 받았는지.
    받았다고 보는 경우: 시행세칙이 「X」·규정 제N조를 인용하거나, 시행세칙 조 제목에 위임 조 제목의 낱말이 있음.
    “이 규정 시행에 필요한 사항” 같은 일반 위임(조 제목 ‘시행세칙’ 등)은 보지 않는다."""
    if not title:
        return []
    child = next((r for r in all_regs() if _nk(r["title"]) == _nk(title + " 시행세칙")), None)
    if not child:
        return []
    live = [a for a in child["articles"] if not a["deleted"]]
    cbody = "\n".join(a["body"] for a in live)
    ctitles = " ".join(a["title"] for a in live)
    tp = r"\s*".join(map(re.escape, re.sub(r"\s+", "", title)))
    out = []
    for a in arts:
        if a.get("deleted"):
            continue
        m = _DELEG_RE.search(a.get("body", ""))
        if not m or re.search(r"시행세칙|위임|시행", a.get("title", "")) or re.search(r"이\s*(?:규정|규칙)\s*(?:의\s*)?시행에\s*필요한", a["body"]):
            continue
        n, _, g = a["no"].partition("의")          # 가지조(제32조의2)는 “제32조의2”로 인용해야 받은 것
        tail = r"\s*조\s*의\s*" + g + r"(?!\d)" if g else r"\s*조(?!\s*의)"
        cited = re.search(r"(?:「\s*" + tp + r"\s*」|규정|규칙|정관)\s*제\s*" + n + tail, cbody)
        sent = re.split(r"[.。]\s*|\n", a["body"][:m.start()])[-1]          # 위임 문장 앞부분(“장표의 기록 등에 관하여 …”)
        stop = {"관한", "관하여", "사항", "구체적인", "필요한", "세부사항", "세부", "구체적", "기준", "방법", "절차", "그밖에", "밖에"}
        stop |= {"대한", "관련", "등의", "여부"}
        tw = {_JOSA_TAIL.sub("", w) for w in re.findall(r"[가-힣]{2,}", a.get("title", ""))} - stop
        sw = {_JOSA_TAIL.sub("", w) for w in re.findall(r"[가-힣]{2,}", sent)} - stop
        cts = [a2["title"] for a2 in live]
        # 받은 것으로 보는 조 제목: 위임 조 제목 낱말 둘 이상, 세 글자 이상 낱말, 또는 두 글자 낱말이 여러 조 제목에 걸침(“장표”)
        # — “점검” 한 낱말이 엉뚱한 조 하나에 걸린 것만으로는 받았다고 보지 않는다
        tw = {w for w in tw if len(w) >= 2}
        topical = any(sum(w in ct for w in tw) >= 2 for ct in cts) or any(
            (len(w) >= 3 and any(w in ct for ct in cts)) or sum(w in ct for ct in cts) >= 2
            for w in tw | sw if len(w) >= 2)                   # 조사를 떼고 남은 한 글자(“관”)는 보지 않는다
        out.append({"no": a["no"], "title": a.get("title", ""), "child": child["title"], "phrase": m.group(0),
                    "covered": bool(cited or topical)})
    return out


_NAMES_C = {"regs": None, "names": None, "arts": None}     # 같은 내규 목록(객체)이면 다시 만들지 않는다 — 목록을 붙잡아 두므로 id 재사용 걱정이 없다


def _names_cache(regs) -> dict:
    c = _NAMES_C
    if c["regs"] is not regs:
        c = {"regs": regs, "names": None, "arts": {}}
        _NAMES_C.update(c)
    return c


def _reg_names() -> dict:
    """정규화 내규명 → 정식 명칭."""
    regs = all_regs()
    c = _names_cache(regs)
    v = c["names"]
    if v is None:
        v = c["names"] = {_nk(r["title"]): r["title"] for r in regs}
    return v


# ══════════════════════════════════════════════════════════════════════════
# 2. 인용 탐지
# ══════════════════════════════════════════════════════════════════════════
_REF = re.compile(
    r"제\s*(\d+)\s*조(?:\s*의\s*(\d+))?(?:\s*제\s*(\d+)\s*항)?(?:\s*제\s*(\d+)\s*호)?"
    r"(?:\s*(부터|내지|및|또는|ㆍ|·|･|‧|,|와|과)\s*제\s*(\d+)\s*조(?:\s*의\s*(\d+))?(?:\s*(까지)?)"
    r"(?!\d|\s*(?:의\s*\d+)?\s*(?:부터|내지)))?")            # “제3조 및 제5조부터 제8조까지”의 제5조는 뒤 범위의 시작이다
_QUOTED_NAME = re.compile(r"「\s*([^「」]{2,60}?)\s*」")
_EXT_BEFORE = re.compile(
    r"(?:「[^「」]{1,90}」(?:\s*[(（][^()（）]{1,20}[)）])?(?:\s*부\s*칙)?|(?:규정|규칙|세칙|법률?|시행령)\s*[(（](?=\s*$)|법률?」|법률|(?:같은|동|이|해당)\s*법(?:\s*시행령|\s*시행규칙)?|"
    r"\(\s*이하[^)]{0,30}\)[”\"’']?|"          # “… 규칙(이하 “규칙”이라 한다)” 제44조
    r"(?:(?<![방불편문용])법|(?<![명수발지])령|시행령|시행규칙|(?<![운경반수])영|규칙|규정|정관|지침|세칙|요령|기준|매뉴얼|훈령|고시|예규|조례|협약)[”\"’']?\s*)\s*$")
# ↑ “방법·운영·명령” 같은 일반 낱말 뒤의 “제N조”는 외부 인용으로 보지 않는다
# 외부 인용 나열 사이 — 항·호·목(“제60조제1항 및 제2항, 제61조”)과 범위(“부터 … 까지”)도 같은 법 인용으로 이어 본다
# 한 토막씩 겹치지 않게 늘어놓는다(빈칸은 한 글자씩) — 겹치는 반복이면 긴 나열에서 되짚기가 폭발한다
_EXT_GAP_TOK = (r"(?:[\s,및또는ㆍ·･‧와과]|제\s*\d+\s*[항호](?:\s*[가-하]\s*목)?|(?:부터|까지|내지|같은\s*조)(?![가-힣]))*")
_EXT_GAP_RE = re.compile(r"(?:\s*[(（][^)）]{0,24}[)）])?(?:의\s*[가-힣]{1,12})?" + _EXT_GAP_TOK)
_EXT_GAP_RE2 = re.compile(r"(?:\s*[(（][^)）]{0,24}[)）])?(?:\s*의\s*[가-힣]{1,12}?\s*(?:,|및|또는|ㆍ|·|와|과))?" + _EXT_GAP_TOK)
_SELF_BEFORE = re.compile(                   # “직원이 규정 제24조”의 ‘이’는 조사다 — 앞에 한글이 붙지 않은 “이 규정”만
    r"(?<![가-힣])(?:이|본)\s*(?:규정|규칙|지침|정관|요령|기준|세칙|매뉴얼|강령)\s*$")


_ADD_BEFORE = re.compile(r"부\s*칙\s*(?:[<＜(（][^>＞)）\n]{0,40}[>＞)）])?\s*$")


_CHAIN_SENT = re.compile(r"다[.。]\s|\n")
_CHAIN_JOIN = re.compile(r"(?:및|또는|,|·|ㆍ|와|과|에서|부터)\s*$")
_CHAIN_NAME = re.compile(r"」\s*(?:에|시행령|시행규칙|의)?\s*」?\s*$")


def _drop_tail_paren(t: str) -> str:
    """끝에 붙은 괄호(안에 괄호·낫표·마침표가 있어도)를 떼어 낸다 — “「…기준」(「…예규」를 말한다. 이하 같다)” → “「…기준」”."""
    t = t.rstrip()
    if t[-1:] not in (")", "）"):
        return t
    d = 0
    for k in range(len(t) - 1, max(-1, len(t) - 160), -1):
        d += (t[k] in ")）") - (t[k] in "(（")
        if d == 0:
            return t[:k].rstrip()
    return t


def _ext_chain(text: str, pos: int) -> bool:
    """이 내규에 없는 조를 가리키는 인용이 실은 앞에 적은 법령·다른 내규의 조인지 — “「복무규정」 제16조에 의한 … 및 제16조의3에 의한”,
    “「…집행기준」(「…예규」를 말한다) 제70조의4”. 같은 문장에서 이어진 것만 본다."""
    lo = max(0, pos - 260)
    cuts = [m.end() for m in _CHAIN_SENT.finditer(text, lo, pos)]
    b = text[max(lo, cuts[-1] if cuts else lo):pos]
    if _SELF_BEFORE.search(b):
        return False
    if _CHAIN_NAME.search(_drop_tail_paren(text[lo:pos])):
        return True
    if not _CHAIN_JOIN.search(b):
        return False
    refs = [m for m in _REF.finditer(b)]
    return any(_ref_is_external(b, m.start()) for m in refs) and not any(_SELF_BEFORE.search(b[:m.start()]) for m in refs)


def _ref_is_external(text: str, pos: int) -> bool:
    """pos 위치의 '제N조'가 다른 법령·내규 인용인지(바로 앞 문맥 기준)."""
    before = text[max(0, pos - 100):pos]      # 긴 법령명(「국가를 당사자로 하는 … 시행령(이하 “…”)」)도 낫표째 본다
    if _SELF_BEFORE.search(before):
        return False
    return bool(_EXT_BEFORE.search(before) or _ADD_BEFORE.search(before))   # “부칙 제3조”는 본칙 제3조가 아니다


def internal_refs(text: str):
    """본문 속 같은 내규 내부 인용 → [(조 번호 문자열, 원문 표기, 위치)].

    「개인정보 보호법」 제15조, 제17조 및 제22조처럼 외부 인용에 이어진 나열은 외부로 본다."""
    out = []
    prev_ext_end = -1
    for m in _REF.finditer(text or ""):
        ext = _ref_is_external(text, m.start())
        if not ext and prev_ext_end >= 0 and _EXT_GAP_RE.fullmatch(text[prev_ext_end:m.start()]):
            ext = True
        if ext:
            prev_ext_end = m.end()
            continue
        prev_ext_end = -1
        a = m.group(1) + (("의" + m.group(2)) if m.group(2) else "")
        if m.group(1).strip("0") == "":
            continue                      # “제00조” 같은 자리표시
        out.append((a, m.group(0), m.start()))
        if m.group(6):
            b = int(m.group(6))
            if m.group(5) in ("부터", "내지") and not m.group(7):
                for k in range(int(m.group(1)) + 1, min(b, int(m.group(1)) + 60) + 1):
                    out.append((str(k), m.group(0), m.start()))
            else:
                out.append((m.group(6) + (("의" + m.group(7)) if m.group(7) else ""),
                            m.group(0), m.start()))
    return out


def retarget_refs(text: str, moves: dict):
    """같은 내규 내부 인용의 조 번호를 이동표(moves: {"7": "8", "7의2": "8"})대로 바꾼다.

    다른 법령·내규 인용(「…」 제N조, 같은 법 제N조 등)은 건드리지 않는다. 반환: (새 본문, 바꾼 수)"""
    if not moves or not text:
        return text, 0
    reps = []
    prev_ext_end = -1
    for m in _REF.finditer(text):
        ext = _ref_is_external(text, m.start())
        if not ext and prev_ext_end >= 0 and _EXT_GAP_RE2.fullmatch(text[prev_ext_end:m.start()]):
            ext = True
        if ext:
            prev_ext_end = m.end()
            continue
        prev_ext_end = -1
        for gm, gs in ((1, 2), (6, 7)):
            if not m.group(gm):
                continue
            no = m.group(gm) + (("의" + m.group(gs)) if m.group(gs) else "")
            if no not in moves:
                continue
            new = moves[no]
            k = art_key(new)
            jo = text.index("조", m.end(gm))
            end = m.end(gs) if m.group(gs) else jo + 1
            reps.append((m.start(gm), end, f"{k[0]}조" + (f"의{k[1]}" if k[1] else "")))
    out = text
    for a, e, t in sorted(reps, reverse=True):
        out = out[:a] + t + out[e:]
    return out, len(reps)


def _snip(text: str, pos: int, span: int = 60) -> str:
    s = max(0, pos - span)
    e = min(len(text), pos + span)
    return ("…" if s else "") + text[s:e].replace("\n", " ") + ("…" if e < len(text) else "")


_GOV_PREFIX = re.compile(r"(?:공기업|준정부기관|공공기관|기관|공무원|국가|정부|행정|지방|자치)\s*[·ㆍ]?\s*$")   # 정부 규범명 앞말
_ENUM_FIRST = re.compile(r"\s*(?:\(\s*이하[^)]{0,30}\)\s*)?제\s*(\d+)\s*조(?:\s*의\s*(\d+))?")
_ENUM_NEXT = re.compile(r"(?:\s*제\s*\d+\s*(?:항|호)(?:\s*[가-하]\s*목)?)*\s*(,|및|또는|ㆍ|·|와|과|부터)\s*제\s*(\d+)\s*조(?:\s*의\s*(\d+))?(\s*까지)?")


def _enum_refs(text: str, pos: int) -> list:
    """pos 뒤에 이어지는 조 인용을 나열·범위까지 읽는다 — “제3조, 제4조, 제6조”·“제3조부터 제6조까지” → [(조 번호, 끝 위치)]"""
    m = _ENUM_FIRST.match(text or "", pos)
    if not m or m.start() != pos:
        return []
    no = lambda a, b: a + (("의" + b) if b else "")
    out = [(no(m.group(1), m.group(2)), m.end())]
    i = m.end()
    while len(out) < 40:
        n = _ENUM_NEXT.match(text, i)
        if not n:
            break
        if n.group(1) == "부터" and n.group(4) and not m.group(2) and not n.group(3):
            a, b = int(out[-1][0].split("의")[0]), int(n.group(2))
            out += [(str(k), n.end()) for k in range(a + 1, min(b, a + 60) + 1)]
        else:
            out.append((no(n.group(2), n.group(3)), n.end()))
        i = n.end()
    return out


def external_reg_refs(text: str, title: str):
    """본문에서 「title」 제N조 / title 제N조 인용 → [(조 번호, 표기, 위치)]. 조 번호가 없으면 ''.
    “「직제규정」 제3조, 제4조, 제6조”처럼 나열·범위로 이어진 조도 함께 읽는다. 「인사규정 시행세칙」 안의 ‘인사규정’은 「인사규정」 인용이 아니다."""
    out = []
    # 분류 번호(“여비규정(4200)”)는 본문에 적지 않고, 띄어쓰기는 규정마다 다르다(“임직원행동강령” = “임직원 행동강령”)
    t = r"\s*".join(re.escape(ch) for ch in _plain_title(title) if not ch.isspace())
    if not t:
        return []
    pat = re.compile(r"「\s*" + t + r"\s*(?:\([^)]{0,40}\))?\s*」|(?<![가-힣])" + t + r"(?![가-힣」])(?!\s*(?:시행세칙|시행규칙|운영세칙|세칙))")
    for m in pat.finditer(text or ""):
        refs = _enum_refs(text, m.end())
        if not refs:
            out.append(("", text[m.start():m.end()], m.start()))
        for no, end in refs:
            out.append((no, text[m.start():end], m.start()))
    return out


def _reg_aliases(title: str, bodies) -> dict:
    """하위 내규가 상위 내규를 줄여 부르는 말 → 상위 내규명. “「감사규정」(이하 “규정”이라 한다)” 정의와
    이름 규칙(「인사규정 시행세칙」 → ‘규정’ = 「인사규정」)으로 찾는다. 등록 내규만."""
    names = _reg_names()
    out = {}
    txt = "\n".join(bodies or [])
    for m in re.finditer(r"「\s*([^「」]{2,40}?)\s*(?:」\s*)?\(\s*이하\s*[“\"‘']\s*([가-힣]{1,8})\s*[”\"’']", txt):
        k = _nk(m.group(1))
        if k in names and k != _nk(title):
            out[m.group(2)] = names[k]
    for m in re.finditer(r"(?<![가-힣「])([가-힣·]{2,30}?(?:규정|규칙|지침))\s*\(\s*이하\s*[“\"‘']\s*([가-힣]{1,8})\s*[”\"’']", txt):
        if _GOV_PREFIX.search(txt[max(0, m.start() - 14):m.start()]):
            continue
        k = _nk(m.group(1))
        if k in names and k != _nk(title) and m.group(2) not in out:
            out[m.group(2)] = names[k]
    nm = re.match(r"^(.*?)\s*(?:시행세칙|시행규칙|운영세칙|세칙)$", _plain_title(title))
    if nm and _nk(nm.group(1)) in names:
        base = names[_nk(nm.group(1))]
        word = next((w for w in ("규정", "규칙", "지침") if _plain_title(base).endswith(w)), "")
        if word and word not in out:
            out[word] = base
    return out


def alias_refs(text: str, aliases: dict) -> list:
    """별칭 인용(“규정 제32조”) → [(상위 내규명, 조 번호, 표기, 위치)]. “이 규정 제N조”·“같은 규정”은 자기 내규다."""
    out = []
    for w, parent in (aliases or {}).items():
        for m in re.finditer(r"(?<![가-힣「」])" + re.escape(w) + r"(?=\s*제\s*\d)", text or ""):
            if re.search(r"(?<![가-힣])(?:이|본|같은|동)\s*$", text[max(0, m.start() - 5):m.start()]):
                continue
            for no, end in _enum_refs(text, m.end()):
                out.append((parent, no, text[m.start():end], m.start()))
    return out


# ══════════════════════════════════════════════════════════════════════════
# 3. 점검(lint)
# ══════════════════════════════════════════════════════════════════════════
def _bat(word: str) -> int:
    """끝 글자 받침: 0 없음, 1 있음, 2 ㄹ(‘로’를 씀). 숫자·영문·한자는 읽는 소리로(JS raBat 과 같다)."""
    t = re.sub(r"[”\"’'\]」』>〕］】]+$", "", (word or "").strip())
    while t.endswith(")") and t.rfind("(") > 0:
        t = t[:t.rfind("(")].rstrip()                 # “원장(부원장을 포함한다)” → “원장”
    c = t[-1:] or " "
    if "\u4e00" <= c <= "\u9fff":
        return 1
    if "가" <= c <= "힣":
        j = (ord(c) - 0xAC00) % 28
        return 0 if not j else 2 if j == 8 else 1
    if c.isdigit():
        return {"0": 1, "1": 2, "3": 1, "6": 1, "7": 2, "8": 2}.get(c, 0)   # 영·일·삼·육·칠·팔
    if c.lower() in "lr":
        return 2 if c.lower() == "l" else 0
    return 1 if c.lower() in "mn" else 0


def _josa(word: str, pair=("은", "는")) -> str:
    if not (word or "").strip():
        return pair[0]
    b = _bat(word)
    return pair[0] if b and not (b == 2 and pair[0] == "으로") else pair[1]      # ㄹ 받침 뒤는 ‘로’


def _kind_of(title: str) -> str:
    """규정명 → '규정'·'규칙'·'지침' 등 자기 지칭어."""
    t = (title or "").strip()
    for suf in ("시행세칙", "시행규칙", "정관", "조례", "훈령", "예규", "고시", "규정", "규칙", "세칙", "지침", "요령", "기준", "매뉴얼", "강령"):
        if t.endswith(suf):
            return "규칙" if suf == "시행규칙" else suf
    return "규정"


def _lref(key: str) -> str:
    """점검 메시지의 근거 조항 — 기관 프로필 lint_refs 에 있을 때만 “(「내규관리규칙」 제N조)”로 붙인다."""
    ref = (ORG.get("lint_refs") or {}).get(key) if isinstance(ORG.get("lint_refs"), dict) else ""
    return f"(「{ORG['rules_name']}」 {ref})" if ref else ""


# 용어 정의 — 정의 조항의 “X”란 …, 본문의 (이하 “X”라 한다)
_DEF_LINE = re.compile(r"(?:^|\n)\s*(?:[①-⑳]\s*)?(?:\d{1,2}\.\s*)?[“\"‘']([^”\"’'\n(]{1,30})[”\"’']\s*(?:\([^)]{0,30}\)\s*)?(?:(?:이)?란|(?:이)?라\s*함은)(?:\s|(?=[「『“\"‘']))")
_ABBR_DEF = re.compile(r"\(\s*이하\s*(?:이\s*조에서\s*|이\s*장에서\s*)?[“\"‘']([^”\"’']{1,20})[”\"’']\s*(?:이)?라\s*한다\s*\)")
_TERM_GENERIC = {"위원회", "위원장", "심의회", "협의회", "위원", "기관", "규정", "규칙", "지침", "세칙", "요령", "기준", "법", "영"}


def _term_uses(text: str, term: str) -> int:
    t = re.sub(r"\s+", "", term)
    if len(t) >= 3:
        return re.sub(r"\s+", "", text).count(t)
    return len(re.findall(r"(?<![가-힣])" + re.escape(t), re.sub(r"\s+", " ", text)))


def term_check(arts: list, cap: int = 8) -> list:
    """정의한 용어·약칭의 쓰임 점검 → [(level, no, msg)].
    중복 정의, 정의만 하고 쓰지 않는 용어, 약칭을 정의하기 전에 먼저 쓰는 경우."""
    live = [a for a in arts if not a.get("deleted")]
    defs = {}
    for i, a in enumerate(live):
        body = a.get("body", "")
        for m in _DEF_LINE.finditer(body):
            t = re.sub(r"\s+", " ", m.group(1)).strip()
            if m.group(0).rstrip().endswith("함은"):          # 원문 오기 “발간등록번호라” 라 함은 → 발간등록번호
                t = re.sub(r"(?<=[가-힣]{2})(?:이|라)$", "", t)
            defs.setdefault(t, []).append((i, "def", m))
        for m in _ABBR_DEF.finditer(body):
            defs.setdefault(re.sub(r"\s+", " ", m.group(1)).strip(), []).append((i, "abbr", m))
    out = []
    for term, occ in itertools.islice(defs.items(), 300):    # 정의가 수천 개인 붙여넣기 글로 요청을 붙잡지 않게(결과는 어차피 cap 건)
        if len(out) >= cap:
            break
        if not term or re.search(r"[○△□◇]", term):
            continue
        i, kind, m = occ[0]
        no = live[i]["no"]
        if len(occ) > 1:
            where = [art_label(n_) for n_ in sorted({live[o[0]]["no"] for o in occ}, key=art_key)]
            out.append(("warn", live[occ[1][0]]["no"],
                        f"“{term}”{_josa(term, ('을', '를'))} 두 번 정의합니다({', '.join(where)}). 한 곳에서만 정의하세요."))
        body = live[i].get("body", "")
        if kind == "def":                 # 정의 줄(“X”란 … 말한다) 자체는 쓰임으로 세지 않는다
            end = body.find("\n", m.end())
            rest = body[:m.start()] + body[(len(body) if end < 0 else end):]
            others = "\n".join(x.get("body", "") for j, x in enumerate(live) if j != i)
        else:
            rest = body[m.end():]
            others = "\n".join(x.get("body", "") for x in live[i + 1:])
        if (len(re.sub(r"\s+", "", term)) >= 2 and term not in (ORG["org_short"], ORG["org_name"])
                and _term_uses(rest + "\n" + others, term) == 0):
            what = "정의한 용어" if kind == "def" else "약칭으로 정한"
            out.append(("info", no, f"{art_label(no)}에서 {what} “{term}”{_josa(term, ('이', '가'))} 다른 곳에서 쓰이지 않습니다. 빼거나 본문에서 그 용어로 쓰세요."))
        if kind == "abbr" and len(re.sub(r"\s+", "", term)) >= 3 and term not in _TERM_GENERIC:
            tb = r"\s*".join(map(re.escape, re.sub(r"\s+", "", term)))
            fp = re.search(r"([가-힣A-Za-z]+)\s*" + tb + r"\s*$", body[:m.start()])   # 정식 명칭 “치유농업사 자격시험”의 앞말
            fp = fp.group(1) if fp else ""

            def used(t):                               # 정식 명칭 안의 낱말(“치유농업사 자격시험을”)은 약칭 쓰임이 아니다
                return any(not (fp and t[:u.start()].rstrip().endswith(fp))
                           for u in re.finditer(r"(?<![가-힣])" + tb, t))
            pre = [x for x in live[:i]                 # 더 긴 낱말의 일부(“실증단지위탁자”의 “위탁자”)는 쓰임이 아니다
                   if used(x.get("body", ""))]
            if pre:
                out.append(("info", pre[0]["no"],
                            f"약칭 “{term}”{_josa(term, ('을', '를'))} 정의한 {art_label(no)}보다 앞선 {art_label(pre[0]['no'])}에서 먼저 씁니다. "
                            "처음 나오는 곳에서 정의하세요."))
    return out[:cap]


# lint_articles 가 조문마다 쓰는 정규식
_L_BRANCH0 = re.compile(r"\d+의0+")
# 항 기호 앞에 낀 개정 표기 “(개정 2016.10.31.) ① …”·“<신설 …>” — 표기는 건너뛰고 센다
_L_REVNOTE = r"[(（<＜〈\[](?:전문\s*|일부\s*)?(?:개정|신설|제정|시행|삭제|본조\s*신설|본조\s*개정)[^()（）<>＜＞〈〉\[\]\n]{0,120}[)）>＞〉\]]\s*"
_L_HANG = re.compile(r"(?:^|\n|[.。]\s+|" + _L_REVNOTE + r")\s*([" + _HANG_CH + "])")
_L_HANG_SPLIT = re.compile(r"(?:^|\n)\s*[" + _HANG_CH + "]")
_L_HO = re.compile(r"(?:^|\n)\s*(\d{1,2})\.(?!\d)")
_L_HO2 = re.compile(r"(?:^|\n|[.:：다]\s+|\s/\s|\s)(\d{1,2})\.(?!\d)\s*(?=\S)")
_L_HO_SPLIT = re.compile(r"(?:^|\n)\s*\d{1,2}(?:의\s?\d{1,2})?\.(?!\d)")      # “1의2.”(가지 호)에서도 목은 “가”부터 다시
_L_MOK = re.compile(r"(?:^|\n)\s*([가-하])\.(?!\d)")      # “가.“기준연봉”이란”처럼 붙여 쓴 목도 센다
_L_XREF_HEAD = re.compile(r"\s*(?:\(\s*이하[^)]{0,30}\)\s*)?제\s*(\d+)\s*조(?:\s*의\s*(\d+))?")
_L_LAW_TITLE_CITE = re.compile(r"(?:법|령|규칙)\s*」?\s*(?:부\s*칙\s*(?:<[^>]{0,40}>)?\s*)?제\s*\d+\s*조(?:\s*의\s*\d+)?\s*\([^)]{0,60}\)")
_L_APPX_SKIP = re.compile(r"부\s*칙|다른\s*내규의\s*개정|해당\s*조항\s*중|종전의|시행\s*당시")
_L_APPX_QUOTE = re.compile(r"[“‘\"'][^“”‘’\"']{1,30}[“”‘’\"']|\(\s*구\s*[.．:]?\s*[^)]{0,30}\)")
_L_SPACE_NO = re.compile(r"제\s+\d+\s+조")
_L_ABBR = re.compile(r"([가-힣A-Za-z]{2,30})\s*\(\s*이하\s*[“\"']([^”\"']{1,20})[”\"']\s*(?:이)?라\s*한다\s*\)")
_L_QUOTED_ANY = re.compile(r"「[^」]*」")
_L_PRE_EXT = re.compile(r"」|법\s*$|법\s+|시행령|시행규칙|훈령|고시|예규")
_L_ADD_RUN = re.compile(r"시행")
_L_PH = re.compile(r"[○△□]{2}")
_L_WS = re.compile(r"\s+")


@functools.lru_cache(maxsize=256)
def _stale_word_re(old: str, appendix: bool = False):
    """구 명칭(낱말)을 단어 경계로 찾는 정규식 — 조문(appendix=False)과 별표(‘에게’까지 조사로 본다)."""
    tail = r"(?:은|는|이|가|의|에|에서|과|와|을|를|에게)?" if appendix else r"(?:은|는|이|가|의|에|에서|과|와|을|를)?"
    return re.compile(r"(?<![가-힣])" + re.escape(old) + tail + r"(?![가-힣])")


@functools.lru_cache(maxsize=64)
def _own_prefix_re(ownp: tuple):
    return re.compile(r"^(?:" + "|".join(map(re.escape, ownp)) + r")\s*")


def lint_articles(arts: list, addenda: str = "", appendix: str = "", title: str = "",
                  full: bool = True, draft_base=None) -> list:
    """draft_base: 초안 점검일 때 — None 이 아니면 자리표시(○○) 점검을 하고, 원 내규 조문({조 번호: 본문})과 같은 조는 뺀다"""
    """조문 목록 점검 → [{level, code, no, msg, fix?}]. level: error|warn|info"""
    issues = []
    regnames = _reg_names()

    def add(level, code, no, msg, fix="", **ex):
        issues.append({"level": level, "code": code, "no": no, "msg": msg, "fix": fix, **ex})

    names = {}
    for a in arts:
        if not a.get("deleted"):          # “제7조 <삭제>” 줄이 새 제7조 곁에 남은 것은 번호 중복이 아니다
            names.setdefault(art_key(a["no"]), []).append(a)
    # (1) 조 번호: 중복·순서·결번
    prev = None
    for a in arts:
        k = art_key(a["no"])
        if a.get("deleted") and k in names:
            continue
        if len(names.get(k, [])) > 1 and names[k][0] is a:
            add("error", "dup", a["no"], f"{art_label(a['no'])}가 {len(names[k])}번 나옵니다.")
        if _L_BRANCH0.fullmatch(str(a["no"] or "")):          # “제1조의0”은 제1조로 읽히지 않게 따로 알린다
            add("error", "branch0", a["no"], f"제{k[0]}조의0은 없는 가지 번호입니다. 가지 조는 ‘의2’부터 붙입니다.")
        if prev and k <= prev and len(names.get(k, [])) < 2:      # 같은 번호가 둘이면 '중복'으로만 알린다
            add("error", "order", a["no"], f"{art_label(a['no'])}가 앞 조문보다 번호가 작거나 같습니다(순서 확인).")
        if prev and k[1] == 0 and k[0] > prev[0] + 1:
            miss = f"제{prev[0] + 1}조" + (f"~제{k[0] - 1}조" if k[0] - 1 > prev[0] + 1 else "")
            add("warn", "gap", a["no"],
                f"{miss}가 없습니다. 삭제한 조는 번호를 남기고 '삭제'로 표시합니다{_lref('deleted')}.")
        prev = k
    if arts and art_key(arts[0]["no"]) != (1, 0):
        add("warn", "first", arts[0]["no"], "첫 조문이 제1조가 아닙니다.")
    aliases = _reg_aliases(title, [x.get("body") or "" for x in arts]) if title else {}   # 하위 내규가 상위 내규를 줄여 부르는 말
    have = {art_key(a["no"]) for a in arts}
    gone = {art_key(a["no"]) for a in arts if a.get("deleted")}

    for a in arts:
        no, body = a["no"], a.get("body", "")
        lbl = art_label(no)
        if a.get("deleted"):
            continue
        # (2) 조 제목
        if not a.get("title"):
            add("warn", "title", no, f"{lbl}에 조문 제목이 없습니다. 각 조에는 내용을 요약한 제목을 붙입니다{_lref('title')}.")
        if not body.strip():
            add("error", "empty", no, f"{lbl}의 본문이 비어 있습니다.")
            continue
        # (3) 항·호·목 순서
        # 줄 머리 또는 문장 끝(“… 한다. ②”) 뒤의 항 기호 — 한 줄로 붙여 넣은 조문도 센다
        hangs = [c for c in _L_HANG.findall(body)]
        if hangs:
            exp = _HANG_CH[:len(hangs)]
            if len(hangs) >= 1 and "".join(hangs) == _HANG_CH[1:len(hangs) + 1]:
                add("warn", "hang", no, f"{lbl}의 첫 항에 ①이 없습니다({' '.join(hangs)}부터 시작).")
            elif "".join(hangs) != exp:
                add("error", "hang", no, f"{lbl}의 항 번호 순서가 맞지 않습니다({' '.join(hangs)}).")
            if len(hangs) == 1:
                add("info", "hang1", no, f"{lbl}에 항이 ①만 있습니다. 항이 하나면 번호를 붙이지 않습니다.")
        for seg in _L_HANG_SPLIT.split(body):
            hos = [int(x) for x in _L_HO.findall(seg)]   # “1.「병역법」”처럼 붙여 쓴 호도 센다
            if hos and hos != list(range(1, len(hos) + 1)):
                # 한 줄에 이어 쓴 호(“…같다. 1. 사업개요 2. …”)까지 세면 차례가 맞으면 오류로 보지 않는다
                hos2 = [int(x) for x in _L_HO2.findall(seg)]
                if hos2 == list(range(1, len(hos2) + 1)):
                    hos = []
            if hos and hos != list(range(1, len(hos) + 1)):
                add("warn", "ho", no, f"{lbl}의 호 번호가 1부터 차례대로가 아닙니다({', '.join(map(str, hos))}).")
            for hseg in _L_HO_SPLIT.split(seg):          # 목은 호마다 “가”부터 다시
                moks = [x for x in _L_MOK.findall(hseg) if x in _MOK_CH]   # “대출 서↵류. 다만”처럼 줄이 끊긴 낱말은 목이 아니다
                if moks:
                    expm = "".join(_MOK_CH[:len(moks)])
                    if "".join(moks) != expm and len(moks) <= len(_MOK_CH):
                        add("warn", "mok", no, f"{lbl}의 목 기호 순서가 맞지 않습니다({' '.join(moks)}).")
                        break
        # (4) 내부 인용 대상
        seen = set()
        for rno, raw, pos in internal_refs(body):
            ends = re.findall(r"제\s*(\d+)\s*조", raw)
            if re.search(r"부터|내지", raw) and (art_key(rno) in gone or art_key(rno)[0] not in map(int, ends)):
                continue                      # “제17조부터 제26조까지” 사이에 삭제된 조가 끼어도 틀린 인용이 아니다
            if art_key(rno) not in have and _ext_chain(body, pos):
                continue                      # 앞에 적은 법령·다른 내규의 조에 이어진 인용
            if art_key(rno) not in have and rno not in seen:
                seen.add(rno)
                add("error", "ref", no, f"{lbl}에서 인용한 {art_label(rno)}가 이 내규에 없습니다: “{raw.strip()}”", term=raw.strip())
            elif art_key(rno) in gone and rno not in seen:
                seen.add(rno)
                add("error", "ref", no, f"{lbl}에서 삭제된 {art_label(rno)}를 인용합니다: “{raw.strip()}”", term=raw.strip())
        # (5-2) 하위 내규의 별칭 인용(“규정 제32조” = 「인사규정」 제32조) — 상위 내규에 그 조가 있는지·삭제됐는지
        for parent, rno, raw, pos in alias_refs(body, aliases):
            tgt = _reg_arts(parent)
            a2 = tgt.get(art_key(rno)) if tgt else None
            if tgt and a2 is None:
                add("error", "xref", no, f"{lbl}에서 인용한 {raw.split('제')[0].strip()} {art_label(rno)}(「{parent}」)가 그 {ORG['reg_word']}에 없습니다: “{raw.strip()}”",
                    term=raw.strip(), reg=parent)
            elif a2 is not None and a2["deleted"]:
                add("error", "xref", no, f"{lbl}에서 인용한 「{parent}」 {art_label(rno)}는 삭제된 조문입니다: “{raw.strip()}”",
                    term=raw.strip(), reg=parent)
        # (5) 「내규명」 확인
        for m in _QUOTED_NAME.finditer(body):
            nm = m.group(1).strip()
            key = _reg_key(nm, regnames)
            ours = key in regnames                # 「임직원 행동강령」·「소송 및 법률자문 규칙」도 우리 내규면 조문 인용을 본다
            if not ours and ("법" in nm or nm.endswith(("령", "조례"))):
                continue
            if not ours and not nm.endswith(_REG_SUFFIX):
                continue
            if ours and key != _nk(title):
                # (5-1) 다른 내규의 조문 인용: 「여비규정」 제30조 → 그 내규에 제30조가 있는지·삭제됐는지
                mr = _L_XREF_HEAD.match(body[m.end():m.end() + 40])
                if mr:
                    rno = mr.group(1) + (("의" + mr.group(2)) if mr.group(2) else "")
                    tgt = _reg_arts(regnames[key])
                    a2 = tgt.get(art_key(rno)) if tgt else None
                    raw = body[m.start():m.end() + mr.end()].strip()
                    if tgt and a2 is None:
                        add("error", "xref", no, f"{lbl}에서 인용한 「{nm}」 {art_label(rno)}가 그 {ORG['reg_word']}에 없습니다: “{raw}”",
                            term=raw, reg=regnames[key])
                    elif a2 is not None and a2["deleted"]:
                        add("error", "xref", no, f"{lbl}에서 인용한 「{nm}」 {art_label(rno)}는 삭제된 조문입니다: “{raw}”",
                            term=raw, reg=regnames[key])
                continue
            if ours or key == _nk(title) or nm == "정관" or _L_WS.sub("", nm) in _EXTERNAL_REGS:
                continue
            ownp = [t for t in [ORG["org_short"], ORG["org_name"]] + [o for o, _ in _stale_terms() + _stale_words()] if t]
            if _own_prefix_re(tuple(ownp)).sub("", nm) == "정관":
                continue                  # 「농진원 정관」 등 우리 기관 정관(인용 관계와 같은 기준)
            near = [regnames[k] for k in difflib.get_close_matches(_nk(nm), list(regnames), n=3, cutoff=0.8)
                    if k != _nk(title)][:2]               # 자기 자신을 “유사 내규”로 권하지 않는다
            own = any(t and t in nm for t in [ORG["org_short"], ORG["org_name"]] + [o for o, _ in _stale_terms() + _stale_words()])
            if not near and not own:
                continue                  # 정부 규정·지침 등 외부 규범으로 본다
            add("warn", "regname", no,
                f"{lbl}의 「{nm}」{_josa(nm)} 현행 내규 목록에 없습니다. 명칭 변경·폐지 여부를 확인하세요."
                + (f" (유사: {', '.join('「'+x+'」' for x in near)})" if near else ""),
                term=nm, **({"new": near[0]} if len(near) == 1 else {"cands": near}))
        # (6) 구 명칭
        # 법령 조문 제목 인용(“농촌진흥법 부칙<…> 제2조(실용화재단 직원의 임용등에 관한 특례)”)은 법령의 글이라 고칠 수 없다
        sbody = _L_LAW_TITLE_CITE.sub(" ", body)
        for old, new in _stale_terms():
            if old in sbody:
                add("warn", "stale", no, f"{lbl}에 구 명칭 “{old}”{_josa(old, ('이', '가'))} 있습니다.", f"“{old}” → “{new}”", term=old, new=new)
        for old, new in _stale_words():
            if old in sbody and _stale_word_re(old).search(sbody):
                add("warn", "stale", no, f"{lbl}에 구 명칭 “{old}”{_josa(old, ('이', '가'))} 있습니다.", f"“{old}” → “{new}”", term=old, new=new, word=True)
        # (7) 알기 쉬운 표기
        if full:
            for pat, rep in _STYLE_RULES:
                mm = re.search(pat, body)
                if mm:
                    add("info", "style", no, f"{lbl}: “{mm.group(0).strip()}” → “{rep.strip()}” 표기를 권장합니다.",
                        f"“{mm.group(0).strip()}” → “{rep.strip()}”")
            if _L_SPACE_NO.search(body):
                add("info", "space", no, f"{lbl}: “제 N 조”는 붙여 “제N조”로 씁니다.")
            # (7-1) 법령 약칭·잘못 쓴 이름 — 낫표 안에는 정식 명칭을 쓴다(「청탁금지법」 → 「부정청탁 및 금품등 수수의 금지에 관한 법률」)
            for nm in dict.fromkeys(re.sub(r"\s+", " ", m_.group(1)).strip() for m_ in _QUOTED_NAME.finditer(body)):
                full_ = law_official(nm) if _LAW_NAME_OK.search(nm) else nm
                if _nk(full_) != _nk(nm):
                    add("info", "lawname", no, f"{lbl}: 「{nm}」{_josa(nm)} 법령의 정식 명칭이 아닙니다. 「{full_}」{_ro(full_)} 씁니다.",
                        f"「{nm}」 → 「{full_}」", term=nm, new=full_)
            # (7-2) 공문서 표기(행정업무운영편람): 날짜·기간·시각·금액·쌍점·낫표 등 — 조문에서는 표기 제안(info)으로, 규칙당 1건
            seen_rule = set()
            # 개정 표기(‘<개정 2020. 1. 1.>’, ‘(2015.3.27. 본항개정)’)는 공시본 그대로의 이력이라 표기 제안에서 뺀다
            for fnd in notation.check("\n".join(strip_annot(_REV_PAREN.sub("", ln_)) for ln_ in body.split("\n")), "law"):
                if fnd["rule"] in seen_rule or len(seen_rule) >= 3:
                    continue
                seen_rule.add(fnd["rule"])
                fix = "" if fnd["suggest"].startswith(("예)", "…")) else f"“{fnd['match']}” → “{fnd['suggest']}”"
                add("info", "notation", no, f"{lbl}: {fnd['label']}, “{fnd['match']}”. {fnd['message']}", fix)

    # (6-1) 별표·서식의 구 명칭 — 결재란·제출처(“이사장 귀하”)에 옛 직위·기관명이 남기 쉽다.
    # 별표 자리에 섞여 들어온 부칙(“해당조항 중 “이사장”을 “원장”으로 한다”)과 옛 이름임을 밝힌 표기(“구. ○○재단”)는 뺀다
    appx_lines = None                                     # 별표 줄 정리는 한 번만(구 명칭마다 되풀이하지 않는다)
    for old, new, word in [(o, n, False) for o, n in _stale_terms()] + [(o, n, True) for o, n in _stale_words()]:
        if appx_lines is None:
            appx_lines = [_L_APPX_QUOTE.sub(" ", ln) for ln in (appendix or "").split("\n") if not _L_APPX_SKIP.search(ln)]
        for s in appx_lines:
            if old not in s:                              # 정규식은 구 명칭 글자를 그대로 찾으므로, 없으면 볼 것도 없다
                continue
            m = _stale_word_re(old, True).search(s) if word else re.search(re.escape(old), s)
            if m:
                add("warn", "stale", "", f"별표·서식에 구 명칭 “{old}”{_josa(old, ('이', '가'))} 있습니다.", f"“{old}” → “{new}”",
                    term=old, new=new, word=word, snip=_snip(s, m.start()))
                break
    ph = [a["no"] for a in arts if draft_base is not None and not a.get("deleted")
          and _L_PH.search((a.get("title") or "") + (a.get("body") or ""))
          and draft_base.get(a["no"]) != a.get("body")]   # 등록된 내규의 예시(“○○ 연구소”)는 그대로 둔다
    if ph or (draft_base == {} and _L_PH.search(addenda or "")):         # 초안 골격의 자리표시(○○)가 남아 있으면 확정 전에 채워야 한다
        where = ", ".join(art_label(n_) for n_ in ph[:6]) + (" 등" if len(ph) > 6 else "") or "부칙"
        add("warn", "ph", ph[0] if ph else "", f"채우지 않은 자리표시(○○·△△)가 남아 있습니다: {where}. 실제 내용으로 바꾸세요.")
    if full:
        # (8) 약칭 정의 후 정식 명칭 재사용
        joined = "\n".join(a.get("body", "") for a in arts)
        for m in itertools.islice(_L_ABBR.finditer(joined), 200):
            full_nm, abbr = m.group(1), m.group(2)
            pc, pc1 = joined[:m.start(1)].rstrip()[-1:], joined[max(0, m.start(1) - 1):m.start(1)]
            if pc1 in ("”", "\"", "’") or pc in ("·", ",", "，", "ㆍ"):
                continue                  # 이름 일부만 잡힘(“정”보관책임자, 단체표준·…·국제표준, …, 가감점평정)
            if len(full_nm) < 4 or full_nm in abbr or abbr in full_nm and len(abbr) >= len(full_nm):
                continue                  # 앞 낱말 하나만 잡힌 경우(“위원(이하 ‘외부위원’)”)·조각은 판단하지 않는다
            later = _L_QUOTED_ANY.sub(" ", joined[m.end():]).replace(abbr, " ")
            if full_nm != abbr and re.search(r"(?<![가-힣])" + re.escape(full_nm), later):
                add("info", "abbr", "", f"“{full_nm}”{_josa(full_nm, ('을', '를'))} “{abbr}”{_ro(abbr)} 줄여 정의한 뒤에도 정식 명칭을 다시 씁니다. 약칭으로 통일을 검토하세요.")
        # (8-2) 용어 정의 — 중복 정의·쓰지 않는 용어·정의 전 사용
        for lv, tno, msg in term_check(arts):
            add(lv, "term", tno, msg)
        # (8-2-1) 정의 불일치 — 다른 내규가 같은 용어를 다른 뜻으로 정의했으면 알린다(용어 사전)
        for dno, t, others in def_conflicts(arts, title)[:5]:
            add("info", "defconf", dno, f"{art_label(dno)}의 “{t}” 정의가 다른 {ORG['reg_word']} {len(others)}곳"
                f"({', '.join('「' + x + '」' for x in others[:2])}{' 등' if len(others) > 2 else ''})과 다릅니다. "
                f"같은 뜻이면 표현을 맞추고, 다르면 이 {ORG['reg_word']}에서의 범위를 분명히 하세요.", term=t)
        # (8-3) 시행세칙 위임 — 이 내규가 “시행세칙으로 정한다”고 맡긴 사항을 시행세칙이 받았는지
        for dg in delegation_check(title, arts):
            if not dg["covered"]:
                add("info", "deleg", dg["no"],
                    f"{art_label(dg['no'])}({dg['title']})에서 시행세칙으로 위임했지만 「{dg['child']}」에서 이 조를 받은 조문이 보이지 않습니다. 위임 사항이 정해졌는지 확인하세요.",
                    term=dg["phrase"], reg=dg["child"])
        # (9) 부칙·시행일
        if not (addenda or "").strip():
            add("warn", "addenda", "", f"부칙이 없습니다. 시행일을 정하는 부칙을 두세요{_lref('addenda')}.")
        elif not _L_ADD_RUN.search(addenda):
            add("warn", "addenda", "", "부칙에 시행일 규정이 보이지 않습니다.")
        # (10) 별표·별지 인용 ↔ 존재
        body_all = joined
        def own_cites(kind_re):
            """본문의 별표·별지 인용 가운데 다른 법령·내규의 것(「…」·법·시행령 뒤)은 뺀다."""
            out = set()
            for mm in re.finditer(kind_re, body_all):
                pre = body_all[max(0, mm.start() - 18):mm.start()]
                if _L_PRE_EXT.search(pre):
                    continue
                out.add(mm.group(1))
            return out
        _OPEN = r"[\[［〔❲【<〈＜(（]\s*"                  # “(별지 제1호 서식)”도 서식 머리로 본다
        cited = own_cites(r"별표\s*(\d+)")
        exist = set(re.findall(_OPEN + r"별표\s*(\d+)", appendix or ""))
        for c in sorted((c for c in cited - exist if int(c)), key=int):
            if appendix or exist:
                add("warn", "appx", "", f"본문에서 별표 {c}{_josa(c, ('을', '를'))} 인용하지만 별표가 없습니다.")
        cited_f = own_cites(r"별지\s*제?\s*(\d+)\s*호")
        exist_f = set(re.findall(_OPEN + r"별지\s*(?:서식)?\s*제?\s*(\d+)", appendix or ""))     # “(별지 3)”·“(별지서식1)”·“(별지 제8-1호 서식)”도
        for c in sorted(cited_f - exist_f, key=int):
            if appendix or exist_f:
                add("warn", "appx", "", f"본문에서 별지 제{c}호 서식을 인용하지만 서식이 없습니다.")
    order = {"error": 0, "warn": 1, "info": 2}
    issues.sort(key=lambda x: (order.get(x["level"], 3), art_key(x["no"])))
    return issues


# ══════════════════════════════════════════════════════════════════════════
# 4. 유사 규정 검색
# ══════════════════════════════════════════════════════════════════════════
_JOSA_TAIL = re.compile(
    r"(으로서|으로써|에서는|에게서|으로|에서|에게|까지|부터|이나|이며|이고|하는|하고|하여|한다|"
    r"에|의|을|를|은|는|이|가|와|과|도|만|로|및|등)$")
_STOP = {"관한", "대한", "위한", "따른", "있는", "없는", "경우", "사항", "필요한", "규정", "규칙",
         "지침", "내규", "제정", "개정", "만들", "새로", "운영", "관련", "정함", "목적", "기관",
         ORG["org_short"], ORG["org_name"], "그리고", "또는", "하기", "위해", "통해",
         "정하는", "정한", "하는", "있도록", "지침을", "규정을", "만들어야", "만들기"}


# 일상어 → 내규 용어(검색 보강). 원문에 있는 말만 더한다. 기관 프로필 "synonyms": {"일상어": ["내규 용어", …]}로 더하거나 바꾼다
_SYN_BASE = {
    "출장비": ["여비"], "월급": ["보수"], "급여": ["보수"], "급료": ["보수"], "임금": ["보수"],
    "야근": ["시간외근무"], "초과근무": ["시간외근무"], "잔업": ["시간외근무"], "특근": ["휴일근무"], "주말근무": ["휴일근무"],
    "연차": ["연차유급휴가"], "연차휴가": ["연차유급휴가"], "연가": ["연차유급휴가"], "반차": ["반일"],
    "갑질": ["괴롭힘"], "해외출장": ["국외출장"], "숙직": ["당직"], "업추비": ["업무추진비"], "법카": ["법인카드"],
    "보너스": ["성과급"], "인센티브": ["성과급"], "성과상여금": ["성과급"], "식대": ["식비"], "교통비": ["운임"],
    "기간제": ["계약직원"], "비정규직": ["계약직원"], "퇴직금": ["퇴직급여"], "겸업": ["겸직"], "부업": ["겸직"],
    "외부강연": ["외부강의"], "강의료": ["외부강의"], "복지포인트": ["선택적복지"], "인사이동": ["전보"], "육휴": ["육아휴직"],
    "경조사비": ["경조금", "경조사"], "축의금": ["경조금", "경조사"], "조의금": ["경조금", "경조사"], "재택": ["재택근무"],
}
# 자문 질의에만 쓰는 구어 → 내규 표기(“계산해” → 산정, “70만원 넘는” → 초과, “보관 기간” → 보유). 개정 대상 고르기(유사 검색)에는 넣지 않는다
_ADV_SYN = {"병가": ["인병휴가", "질병휴가"], "질병휴직": ["인병휴직"], "보관": ["보유", "보존"], "이의신청": ["재심의", "재심"], "이월": ["저축"], "넘길": ["저축", "이월"], "넘겨": ["저축", "이월"], "넘기": ["저축", "이월"], "정족수": ["출석", "과반수"], "경조휴가": ["특별휴가", "청원휴가"], "경조사휴가": ["특별휴가", "청원휴가"], "깎여": ["감액"], "깎이": ["감액"], "깎아": ["감액"], "선물": ["금품등", "금품"], "영상": ["영상정보", "화상정보"]}
_ADV_COVER = {"계산": ["산정"], "넘는": ["초과"], "넘으면": ["초과"]}   # 검색어는 늘리지 않고 ‘함께 다룬 조문’ 판정에만 쓰는 구어
_SYN = dict(_SYN_BASE)
_SYN.update({str(k): [str(x) for x in v if str(x).strip()] for k, v in
             (ORG["synonyms"].items() if isinstance(ORG.get("synonyms"), dict) else []) if isinstance(v, list)})


def _syn(word: str) -> list:
    """일상어의 내규 용어(원문에 나오는 것만). “출장비” → [“여비”]"""
    if word not in _SYN:
        return []
    corpus = _corpus_text()
    return [s for s in _SYN[word] if s != word and re.sub(r"\s+", "", s) in corpus]


def _strip_josa(w: str) -> str:
    """끝 조사를 뗀다. 다만 “연차휴가”·“성과평가”처럼 끝 글자가 조사꼴인 낱말은 원문에 그 꼴로 나오면 그대로 둔다."""
    w2 = _JOSA_TAIL.sub("", w) if len(w) > 2 else w
    if w2 != w and w in _onto_words():              # “경조휴가”의 ‘가’는 조사가 아니다
        return w
    if w2 != w and re.fullmatch(r"[가-힣]+", w):
        corpus = _corpus_text()
        n_full, n_stem = corpus.count(w), corpus.count(w2)
        if n_full and n_full * 2 >= n_stem:
            return w
    return w2


def _tokens(q: str) -> list:
    out = []
    for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", q or ""):
        w2 = _strip_josa(w)
        w2 = w2 if len(w2) >= 2 else w
        if w2 in _STOP or w in _STOP:
            continue
        if w2 not in out:
            out.append(w2)
    return out[:14]


# 고칠 내규를 고를 때 대상을 가리키지 않는 말 — 고치는 동작(“확대·늘려줘”)과 값(“3년·12만원”)은 빼고, 어디에나 있는 말(“기간·한도”)은 가볍게 본다
_TGT_ACT = re.compile(r"(?:확대|축소|인상|인하|연장|단축|조정|추가|삭제|신설|완화|강화|상향|하향|변경|수정|개정|개선|정비|반영)(?:해|하|시|되)?[가-힣]{0,4}"
                      r"|(?:늘려|늘리|줄여|줄이|바꿔|바꾸|바꿀|올려|올리|내려|내리|낮춰|낮추|높여|높이|고쳐|고치|넣어|없애|빼줘|만들)[가-힣]{0,4}")
_TGT_VAL = re.compile(r"\d[\d.,]*[가-힣%]{0,4}")
_TGT_WEAK = {"업종", "항목", "내용", "조항", "기간", "기한", "일수", "횟수", "금액", "한도", "비율", "기준", "대상", "범위", "절차", "방법", "직원", "상한", "하한", "제한", "지급", "사용", "신청"}


def _tgt_weight(t: str) -> float:
    return 0.0 if _TGT_ACT.fullmatch(t) or _TGT_VAL.fullmatch(t) else 0.35 if t in _TGT_WEAK else 1.0


def _tgt_text(txt: str) -> str:
    """“기간제(근로자)”는 ‘기간’이 아니다 — “육아휴직 기간”이 「기간제근로자 관리세칙」을 끌어오지 않게."""
    return txt.replace("기간제", "계약제")


_ONTO_SYN: dict = {}


def _onto_words() -> dict:
    """용어 사전(ontology.json): 낱말 → 같은 뜻의 말."""
    if not _ONTO_SYN:
        _ONTO_SYN[""] = []
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ontology.json"), encoding="utf-8") as f:
                for c in json.load(f)["concepts"]:
                    ts = [c["label"]] + list(c.get("synonyms") or [])
                    out = [t for t in ts if t not in (c.get("input_only") or [])]
                    for t in ts:
                        _ONTO_SYN.setdefault(t, [x for x in out if x != t and t not in x])
        except Exception as e:                       # 사전이 없어도 낱말 검색은 한다
            print(f"[reg-agent] 용어 사전 읽기 실패: {e}")
    return _ONTO_SYN


def _onto_syn(word: str) -> list:
    """같은 뜻의 말 가운데 이 기관 내규에 나오는 것."""
    corpus = _corpus_text()
    return [t for t in _onto_words().get(word, []) if re.sub(r"\s+", "", t) in corpus]


def similar_search(query: str, exclude: str = "", limit: int = 8, target: bool = False) -> dict:
    """target: 고칠 내규를 고르는 검색(위 규칙을 쓴다)."""
    toks = _tokens(query)
    if target and "기간제" in (query or ""):
        target = False                              # 기간제 내규를 말한 요청이면 그대로 찾는다
    if target:
        toks = [t for t in toks if _tgt_weight(t)] or toks
        corpus = _corpus_text()
        toks = [x for t in toks for x in ([t[:2], t[2:]] if re.fullmatch(r"[가-힣]{4}", t) and t not in corpus and t not in _onto_words()
                                          and t[:2] in corpus and t[2:] in corpus else [t])]     # 붙여 쓴 말(“징계시효” ↔ 징계사유의 시효)
        for t in list(toks):                        # 규정 용어로도(용어 사전) — “경조휴가” → 특별휴가·청원휴가
            if _tgt_weight(t) == 1.0:
                toks += [s for s in _onto_syn(t) if s not in toks]
    heavy = [t.lower() for t in toks if _tgt_weight(t) == 1.0] if target else []
    whole = re.sub(r"[^가-힣]", "", "".join(toks)) if target else ""
    toks += [s for t in list(toks) for s in _syn(t) if s not in toks]     # “출장비” → 여비
    regs = all_regs()
    docs = []
    for r in regs:
        if exclude and (r["slug"] == exclude or _nk(r["title"]) == _nk(exclude)):
            continue
        for a in r["articles"]:
            if a["deleted"] or reg_chunks.is_boilerplate(a["title"], a["body"]):
                continue
            txt = (a["title"] + " " + a["body"]).lower()
            docs.append((r, a, _tgt_text(txt) if target else txt))
    n = max(1, len(docs))
    import math
    df = {t: sum(1 for d in docs if t.lower() in d[2]) for t in toks}
    idf = {t: math.log(1 + n / (1 + df[t])) * (_tgt_weight(t) or 1.0 if target else 1.0) for t in toks}
    scored = {}
    top = max(idf.values(), default=0.0)
    for r, a, txt in docs:
        if heavy and not any(t in txt or t in r["title"].lower() for t in heavy):
            continue                                # “일수·한도”만 맞는 조문은 후보가 아니다
        s = 0.0
        rt = _tgt_text(r["title"].lower()) if target else r["title"].lower()
        for t in toks:
            tl = t.lower()
            if tl in txt:
                s += idf[t] * (1 + min(txt.count(tl), 4) * 0.25)
                if tl in a["title"].lower():
                    s += idf[t] * 1.2
            if tl in rt:
                s += idf[t] * 0.9
        at = re.sub(r"[^가-힣]", "", re.sub(r"\(.*?\)", "", a["title"])) if target else ""
        if len(at) >= 4 and at in whole:            # “육아휴직 기간” ↔ 제30조(휴직기간), “징계 시효” ↔ 제99조(징계시효)
            s += top * 3
        if s > 0:
            scored[(r["slug"], a["no"])] = [s, r, a, "kw"]
    # 의미 검색 결합(키·색인이 있을 때)
    sem_used = False
    try:
        key = _CTX["user_gemini_key"]() if _CTX.get("user_gemini_key") else ""
        if key and has_request_context() and not (request.headers.get("X-Gemini-Key") or "").strip() and _server_ai_limited("embed"):
            key = ""                                     # 서버 키 임베딩도 다른 서버 키 AI 호출과 같은 IP별 분당 상한(넘으면 낱말 검색만)
        if key and _CTX.get("vec_ready") and _CTX["vec_ready"]():
            sem = _CTX["semantic_search"](query, key, top_k=40)
            sem_used = True
            mx = max([s for s, *_ in scored.values()] or [1.0])
            bys = {r["slug"]: r for r in regs}
            for h in sem:
                if h.get("score", 0) < 0.5:
                    continue
                r = bys.get(h["slug"])
                if not r or (exclude and r["slug"] == exclude):
                    continue
                a = next((x for x in r["articles"] if x["no"] == str(h["no"])), None)
                if not a:
                    continue
                bonus = (h["score"] - 0.45) * 2.2 * mx
                k = (r["slug"], a["no"])
                if k in scored:
                    scored[k][0] += bonus
                    scored[k][3] = "kw+sem"
                else:
                    scored[k] = [bonus, r, a, "sem"]
    except Exception as e:
        print(f"[reg-agent] 의미 검색 생략: {e}")
    flat = sorted(scored.values(), key=lambda x: -x[0])
    groups = {}
    for s, r, a, src in flat:
        g = groups.setdefault(r["slug"], {"slug": r["slug"], "title": r["title"],
                                          "category": r["category"], "revision": r["revision"],
                                          "score": 0.0, "articles": [],
                                          "n_articles": len(r["articles"]),
                                          "chapters": r["chapters"][:12]})
        if len(g["articles"]) < 4:
            g["articles"].append({"no": a["no"], "title": a["title"], "body": a["body"][:900],
                                  "score": round(s, 3), "src": src})
        g["score"] += s if len(g["articles"]) <= 1 else s * 0.35
    out = sorted(groups.values(), key=lambda g: -g["score"])[:limit]
    for g in out:
        g["score"] = round(g["score"], 2)
        # 목차(조 제목) — 체계 참고용
        r = next(x for x in regs if x["slug"] == g["slug"])
        g["toc"] = [f"{art_label(a['no'])}({a['title']})" if a["title"] else f"{art_label(a['no'])} 삭제"
                    for a in r["articles"]][:60]
    return {"tokens": toks, "semantic": sem_used, "regs": out}


# ══════════════════════════════════════════════════════════════════════════
# 5. AI 프롬프트
# ══════════════════════════════════════════════════════════════════════════
# 공문서 표기법 — 행정안전부 「행정업무운영편람」 기준. 제·개정 이유·주요 내용·검토의견에 적용
_GONGMUN_RULES = [
    "날짜는 “2026. 10. 6.”처럼 온점 뒤 한 칸, 월·일의 0은 쓰지 않고 끝에도 온점. 기간은 물결표를 붙여 “10. 6.∼10. 26.”",
    "법령·내규명은 낫표 「」로 쓰고, 쌍점은 앞말에 붙이고 뒤에 한 칸(“시행일: …”)",
    "제·개정 이유와 주요 내용은 개조식 명사형(“…하려는 것임”, “…을 정함”)으로 씀(조문 본문은 종전대로 “…한다” 체)",
    "줄표(— – ―)·작은따옴표 강조·선언형 문장은 쓰지 않고, 외래어는 행정용어로(파일럿→시범, 리스크→위험 요인, 벤치마크→준용)",
    "금액은 숫자와 한글을 함께(“금30,000원(금삼만원)”), 시각은 24시각제(“09:00”)",
]


def _rules() -> str:
    lines = [ofmt(x) for x in ORG.get("drafting_rules") or []]
    return (f"[{ORG['org_short']} 내규 작성 기준 — 「{ORG['rules_name']}」]\n" + "\n".join("- " + x for x in lines)
            + "\n[공문서 표기법 — 행정업무운영편람]\n" + "\n".join("- " + x for x in _GONGMUN_RULES))


def _json_from(text: str) -> dict:
    """AI 응답 → JSON 객체. 코드 울타리·앞뒤 설명을 걷어 내고 첫 객체만 읽는다. 객체가 아니면 ValueError."""
    clean = re.sub(r"```(?:json)?|```", "", text or "").strip()
    try:
        d = json.loads(clean)
    except Exception:
        k = clean.find("{")
        if k < 0:
            raise ValueError("JSON 객체가 없습니다")
        d, _ = json.JSONDecoder().raw_decode(clean[k:])     # 객체 뒤 덧붙인 설명은 버린다
    if not isinstance(d, dict):
        raise ValueError("JSON 객체가 아닙니다")
    return d


def _art_no(v) -> str:
    """AI 가 준 조 번호 → '15' · '15의2'. “제5조 제1항”·“15-2” 같은 표기도 받는다. 못 읽으면 ''."""
    m = re.match(r"\s*제?\s*(\d+)\s*조?\s*(?:(?:의|-|_)\s*(\d+))?", str(v or ""))
    return (m.group(1) + (f"의{m.group(2)}" if m.group(2) else "")) if m else ""


def _strs(v, limit=40) -> list:
    """문자열 목록으로(문자열 하나면 한 줄짜리 목록)."""
    if isinstance(v, str):
        v = [v] if v.strip() else []
    if not isinstance(v, list):
        return []
    return [str(x).strip() for x in v if isinstance(x, (str, int, float)) and str(x).strip()][:limit]


def _norm_reason(r) -> dict:
    if isinstance(r, str):
        return {"purpose": r.strip(), "main": []}
    r = r if isinstance(r, dict) else {}
    return {"purpose": str(r.get("purpose") or "").strip() if isinstance(r.get("purpose"), (str, int)) else "",
            "main": _strs(r.get("main"))}


def _ai_conf(body: dict):
    provider = (body.get("provider") or os.environ.get("SCENARIO_AI_PROVIDER", "gemini")).lower()
    api_key = (body.get("api_key") or os.environ.get(f"{provider.upper()}_API_KEY", "")
               or (os.environ.get("OPENAI_API_KEY", "") if provider in ("gpt", "openai") else "")
               or (os.environ.get("OPENAI_COMPAT_API_KEY", "") if provider == "compat" else "")).strip()
    model = (body.get("model") or os.environ.get("SCENARIO_AI_MODEL", "")).strip()
    if provider == "openai":
        provider = "gpt"
    return provider, api_key, model


def _ai_on(provider: str, key: str) -> bool:
    """AI 를 부를 수 있는가: 키가 있거나, 키 없이 쓰는 사내 모델(Ollama, 서버에 주소가 설정된 사내·공통기반 모델)."""
    if key or provider == "ollama":
        return True
    return provider == "compat" and bool(_CTX.get("compat_ready") and _CTX["compat_ready"]())


# ── 서버 키 AI 호출 상한(/api/regagent/*) ─────────────────────────────────────
# _ai_conf 는 본문 api_key 가 없으면 서버 환경 키(GEMINI_API_KEY 등)로 폴백한다 — 본문 키를 넣지 않은
# 누구나 서버 키로 AI 초안·검토·계획·자문을 부를 수 있는 구멍이었다. 그래서 서버 키로 부르는 AI 호출에만
# IP별 분당 상한을 둔다. 값은 내규똑똑 /api/internal/ask 의 기관 키 상한과 같은 SERVER_AI_PER_MIN(기본 6).
# · 본문 api_key(사용자 키)로 부르는 호출은 사용자 부담이라 세지 않는다 — 정상적인 웹 UI 사용은 막히지 않는다.
# · AI 를 안 부르는 호출(ai:false·키 없음·규칙만)도 세지 않는다.
# · 인스턴스 메모리에만 센다(서버리스는 인스턴스마다 따로 세므로 대략의 상한 — MCP 의 _RATE 와 같은 방식).
#   내규똑똑 앱의 _stats_rate 와는 표를 공유하지 않으므로, /api/internal/ask 와는 따로 센다.
_SERVER_AI_RATE: dict = {}
_SERVER_AI_RATE_LOCK = threading.Lock()
_SERVER_AI_RATE_MAX = 5000                         # 표에 두는 (주소, 분) 수 상한 — 꾸민 주소로 메모리를 늘리지 못하게


def _server_ai_per_min() -> int:
    try:
        return max(1, int(os.environ.get("SERVER_AI_PER_MIN") or 6))
    except ValueError:
        return 6


def _server_ai_client_ip() -> str:
    """호출 상한용 접속 주소 — 내규똑똑 _client_ip 와 같은 규칙. Vercel 은 앞단에서 X-Forwarded-For 를
    실제 접속 주소로 채우므로 맨 앞 값을 쓰고, 그 밖에서는 요청자가 머리글을 꾸밀 수 있어 remote_addr 를 쓴다."""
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


def _server_key_used(b: dict, key: str) -> bool:
    """해석된 키가 서버 환경 키 폴백인가 — 본문에 api_key 를 넣지 않았는데 키가 있으면 서버 키다.
    Ollama·사내 모델처럼 키 없이 부르는 경우는 서버 키가 아니므로 False."""
    return bool(key) and not (b.get("api_key") or "").strip()


def _server_ai_limited(kind: str = "ai") -> bool:
    """이번 1분 동안 이 주소의 서버 키 AI 호출이 상한을 넘었는가(세면서 판단). kind 마다 따로 센다(임베딩은 'embed')."""
    now = int(time.time() // 60)
    k = (_server_ai_client_ip(), now) if kind == "ai" else (_server_ai_client_ip(), now, kind)
    with _SERVER_AI_RATE_LOCK:
        n = _SERVER_AI_RATE.get(k, 0) + 1
        _SERVER_AI_RATE[k] = n
        if len(_SERVER_AI_RATE) > _SERVER_AI_RATE_MAX:
            for kk in [x for x in _SERVER_AI_RATE if x[1] != now]:
                _SERVER_AI_RATE.pop(kk, None)
            while len(_SERVER_AI_RATE) > _SERVER_AI_RATE_MAX:
                kk = next(iter(_SERVER_AI_RATE))
                v = _SERVER_AI_RATE.pop(kk)
                if kk == k:                                # 이번 요청의 칸은 남긴다(끝으로 옮김)
                    _SERVER_AI_RATE[k] = v
    return n > _server_ai_per_min()


def _server_ai_retry_after() -> str:
    return str(max(1, 60 - int(time.time()) % 60))


def _server_ai_too_many():
    """서버 키 AI 상한 초과 — MCP 와 같은 429 + Retry-After."""
    r = jsonify({"success": False, "error": "요청이 너무 많습니다. 잠시 후 다시 시도해 주세요."})
    r.status_code = 429
    r.headers["Retry-After"] = _server_ai_retry_after()
    return r


def _server_ai_gate(b: dict, provider: str, key: str):
    """서버 키로 AI 를 부르기 전 상한 검사 — 넘으면 429 응답, 아니면 None(그대로 진행).
    AI 를 안 부르거나 본문 키(사용자 키)로 부르면 None."""
    if not _ai_on(provider, key):
        return None
    if not _server_key_used(b, key):
        return None
    if _server_ai_limited():
        return _server_ai_too_many()
    return None


def _ref_block(refs: list, cap: int = 7000) -> str:
    out, n = [], 0
    for r in refs or []:
        org = f"[다른 기관: {r['org']}] " if r.get("org") else ""     # 알리오에서 고른 다른 기관 사규(참고만, 그대로 옮기지 않음)
        t = f"- {org}「{r.get('reg', '')}」 {art_label(r.get('no', ''))}({r.get('title', '')}) {r.get('body', '')}"
        t = t[:1400]
        if n + len(t) > cap:
            break
        out.append(t)
        n += len(t)
    return "\n".join(out)


def _deleg_block(dels: list, cap: int = 6000) -> str:
    out, n = [], 0
    for d in dels or []:
        t = f"- 「{d.get('law', '')}」 {d.get('art', '')} {d.get('text', '')}".strip()
        t = t[:2000]
        if n + len(t) > cap:
            break
        out.append(t)
        n += len(t)
    return "\n".join(out)


def _clean_addenda(v) -> list:
    """AI 부칙 → 줄 목록. 머리말 “부칙”은 문서에서 따로 붙이므로 뗀다."""
    items = v if isinstance(v, list) else [v] if isinstance(v, str) else []
    out = []
    for x in items:
        t = re.sub(r"^\s*부\s*칙\s*(?:[<＜〈(（][^>＞〉)）]{0,30}[>＞〉)）])?\s*", "", str(x or "")).strip()
        if t:
            out.append(t)
    return out


def _del_ref(d: dict) -> str:
    """위임 조항 표기: 「법령」 제N조(제목은 뺀다)."""
    art = re.sub(r"\s*\([^)]*\)\s*$", "", str(d.get("art") or "")).strip()
    return f"「{d.get('law', '')}」 {art}".strip()


# “직원은 1주 전까지 신청”처럼 끝이 이 말(…하다)이면 “…하여야 한다.”로 맺는다. “… 받은 경우”처럼 다른 말로 끝나면 맺지 않는다
_ACT_NOUNS = {"신청", "승인", "제출", "보고", "기록", "통보", "통지", "결정", "지정", "관리", "운영", "작성", "보관", "심사", "검토",
              "허가", "지급", "처리", "실시", "시행", "평가", "점검", "확인", "공개", "공고", "협의", "의결", "등록", "신고", "교육",
              "감독", "조사", "요청", "위촉", "임명", "선정", "수립", "이행", "준수", "유지", "정산", "반납", "납부", "환수", "게시",
              "설치", "구성", "개최", "소집", "집행", "부담", "지원", "추진", "보완", "제공", "배정", "배치", "회신", "결재"}


_OUTLINE_GENERIC = re.compile(r"^(목적|정의|용어의정의|적용범위|적용대상|시행일|시행세칙|세부사항|세부운영사항|기타|준용|위임|다른규정과의관계|"
                              r"다른규정과의관계등|경과조치|재검토기한|삭제)$")
_TOC_RE = re.compile(r"^\s*제\s*(\d+)\s*조(?:\s*의\s*(\d+))?\s*\(([^)]*)\)")


def _outline_norm(t: str) -> str:
    t = re.sub(r"\s+", "", str(t or ""))
    return re.sub(r"(등|에관한사항|의운영|운영)$", "", t) or t


def outline_sections(outline, cap: int = 10) -> list:
    """다른 기관 규정들의 조 구성(목차)에서 새 내규에 둘 만한 조를 고른다.

    outline: [{"org", "reg", "toc": ["제1조(목적)", …]}]. 목적·정의·적용범위·세부사항처럼 표준 골격에 이미 있는 조는 뺀다.
    기관이 2곳 이상이면 2곳 이상에 공통으로 있는 조만, 1곳이면 그 기관의 조를 쓴다. 순서는 각 규정 안 상대 위치의 평균.
    반환: [{"title", "orgs": [기관], "refs": ["○○공사 「…」 제5조"], "pos"}]
    """
    seen_org, agg = set(), {}
    for o in outline or []:
        if not isinstance(o, dict):
            continue
        org = str(o.get("org") or "").strip()[:40]
        reg = str(o.get("reg") or "").strip()[:60]
        if not org or org in seen_org:
            continue
        toc = []
        for x in (o.get("toc") if isinstance(o.get("toc"), list) else [])[:80]:
            m = _TOC_RE.match(str(x))
            if m and m.group(3).strip() and m.group(3).strip() != "삭제":
                toc.append((m.group(1) + (f"의{m.group(2)}" if m.group(2) else ""), m.group(3).strip()[:30]))
        if not toc:
            continue
        seen_org.add(org)
        for i, (no, t) in enumerate(toc):
            k = _outline_norm(t)
            if _OUTLINE_GENERIC.match(k):
                continue
            g = agg.setdefault(k, {"title": t, "orgs": [], "refs": [], "pos": []})
            if org in g["orgs"]:
                continue
            g["orgs"].append(org)
            g["refs"].append(f"{org} 「{reg}」 {art_label(no)}")
            g["pos"].append(i / max(1, len(toc) - 1))
    need = 2 if len(seen_org) >= 2 else 1
    out = [dict(g, pos=sum(g["pos"]) / len(g["pos"])) for g in agg.values() if len(g["orgs"]) >= need]
    out.sort(key=lambda g: (g["pos"], -len(g["orgs"])))
    if len(out) > cap:                                          # 많으면 여러 기관이 함께 둔 조를 남기고 원래 순서로
        keep = {id(g) for g in sorted(out, key=lambda g: -len(g["orgs"]))[:cap]}
        out = [g for g in out if id(g) in keep]
    return out


def _outline_block(outline) -> str:
    lines = []
    for o in (outline or [])[:5]:
        if isinstance(o, dict) and isinstance(o.get("toc"), list) and o["toc"]:
            lines.append(f"- {str(o.get('org', ''))[:40]} 「{str(o.get('reg', ''))[:60]}」: " + ", ".join(str(x)[:40] for x in o["toc"][:40]))
    return "\n".join(lines)


def _purpose_of(title: str) -> str:
    """제정 목적을 비웠을 때 내규명에서 무엇을 정하는지 뽑는다 — 종류 이름(규정·지침 등)만 떼어 낸다.
    “업무용 드론 운영지침” → “업무용 드론 운영”, “개인정보 보호규정” → “개인정보 보호”. 남는 말이 없거나 자리표시면 “○○”."""
    t = re.sub(r"\s*\(.*?\)\s*$", "", (title or "").strip())
    for suf in ("시행세칙", "시행규칙", *sorted(_REG_SUFFIX, key=len, reverse=True)):
        if t.endswith(suf):
            t = t[: -len(suf)].strip()
            break
    t = re.sub(r"\s*(?:에\s*관한|운영에\s*관한)$", "", t).strip()
    return t if len(t) >= 2 and not re.search(r"[○△□]", t) else "○○"


def _thing_obj(subj: str) -> str:
    """“공용 전기자전거 관리” → “공용 전기자전거를”."""
    t = re.sub(r"\s*(?:및\s*)?(?:관리|운영|운용|이용|사용|활용|대여)(?:\s*(?:및|·)\s*(?:관리|운영|운용|이용|사용|활용|대여))*$", "", subj).strip() or subj
    return t + _josa(t, ("을", "를"))


def _std_articles(title: str, purpose: str, kind: str, head_ga: str) -> list:
    """담을 내용을 적지 않은 제정안의 표준 조 [(제목, 본문)] — 위원회·물건 관리·신청 절차에 따라 고른다. 정할 값은 ○○으로 비워 둔다."""
    s = title + " " + purpose
    subj = _purpose_of(title)
    if re.search(r"(?:위원회|협의회|심의회)", title):
        w = re.search(r"([가-힣·]*(?:위원회|협의회|심의회))", title).group(1)
        c = re.search(r"(?:위원회|협의회|심의회)$", w).group(0)
        return [("설치 및 기능", f"{w}(이하 “{c}”라 한다)는 다음 각 호의 사항을 심의한다.\n1. ○○에 관한 사항\n2. ○○에 관한 사항\n3. 그 밖에 위원장이 필요하다고 인정하는 사항"),
                ("구성", f"① {c}는 위원장 1명을 포함한 ○명 이내의 위원으로 구성한다.\n② 위원장은 ○○이 되고, 위원은 {head_ga} 지명하거나 위촉한다.\n③ {c}의 사무를 처리하기 위하여 간사 1명을 두며, 간사는 ○○부서의 장이 된다."),
                ("임기", "위촉한 위원의 임기는 ○년으로 하며, ○차례만 연임할 수 있다."),
                ("회의", f"① 위원장은 {c}의 회의를 소집하고 그 의장이 된다.\n② 회의를 소집하려면 회의 개최 ○일 전까지 일시·장소와 안건을 위원에게 알려야 한다.\n③ 회의는 재적위원 과반수의 출석으로 개의하고, 출석위원 과반수의 찬성으로 의결한다."),
                ("위원의 제척·기피·회피", f"① 위원이 안건과 직접 이해관계가 있으면 그 안건의 심의·의결에서 제척된다.\n② 당사자는 위원에게 공정한 심의를 기대하기 어려운 사정이 있으면 {c}에 기피를 신청할 수 있다.\n③ 위원이 제1항의 사유에 해당하면 스스로 그 안건의 심의·의결에서 회피하여야 한다."),
                ("회의록", "간사는 회의 일시·장소, 출석위원, 심의 내용과 의결 결과를 적은 회의록을 작성하여 보관하여야 한다."),
                ("수당", "회의에 출석한 외부 위원에게는 예산의 범위에서 수당과 여비를 지급할 수 있다.")]
    thing = re.search(r"차량|자전거|킥보드|드론|장비|기기|물품|비품|시설|회의실|숙소|관사|사택|노트북|도서|열쇠|카드", s)
    apply = thing or re.search(r"신청|승인|허가|지원|대여|이용|사용|활용|동반|근무|휴가|파견|연수", s)
    core = re.sub(r"\s*(?:운영|관리)$", "", subj) or subj
    out = [("담당부서", f"① {subj}에 관한 업무는 ○○부서가 담당한다.\n② ○○부서의 장은 {subj}의 현황을 파악하고 필요한 조치를 하여야 한다.")]
    if apply:
        who = (f"{_thing_obj(subj)} 사용하려는" if thing else f"{core}{_josa(core, ('을', '를'))} 하려는")
        out += [("신청", f"{who} 직원은 ○일 전까지 다음 각 호의 사항을 적어 ○○부서의 장에게 신청하여야 한다.\n1. 신청인의 소속과 성명\n2. {'사용 ' if thing else ''}목적과 기간\n3. 그 밖에 필요한 사항"),
                ("승인", "① ○○부서의 장은 제5조에 따른 신청을 받으면 ○일 이내에 승인 여부를 정하여 신청인에게 알려야 한다.\n② ○○부서의 장은 신청한 내용이 사실과 다르거나 승인한 목적과 다르게 쓰인 때에는 승인을 취소할 수 있다.")]
    if not thing and re.search(r"(?:포상|표창)$", subj):
        return out[:1] + [
            ("포상 대상", f"{subj}의 대상은 다음 각 호의 어느 하나에 해당하는 사람으로 한다.\n1. ○○\n2. ○○"),
            ("포상의 종류", "① 포상의 종류는 다음 각 호와 같다.\n1. ○○: 상장과 ○○원 이내의 포상금\n2. ○○\n② 포상금은 예산의 범위에서 지급한다."),
            ("추천", "부서의 장은 제5조에 해당하는 사람이 있으면 ○월 ○일까지 공적조서를 붙여 ○○부서의 장에게 추천하여야 한다."),
            ("심사 및 결정", f"① ○○부서의 장은 제7조에 따라 추천된 사람의 공적을 확인하여 ○○위원회의 심사를 거쳐야 한다.\n② 포상 대상자는 제1항에 따른 심사 결과에 따라 {head_ga} 결정한다."),
            ("포상의 제한", "다음 각 호의 어느 하나에 해당하는 사람은 포상 대상에서 제외한다.\n1. 징계 절차가 진행 중인 사람\n2. ○○"),
            ("포상의 취소", f"{ORG['head']}{_josa(ORG['head'], ('은', '는'))} 거짓 공적으로 포상을 받은 사실을 확인하면 포상을 취소하고 상장과 포상금을 회수하여야 한다."),
            ("기록", "○○부서의 장은 포상 내용을 포상대장과 인사기록에 적어야 한다.")]
    if not thing and re.search(r"(?:지원|장려|보조)$", subj):      # 돈·물품을 주는 내규 — 대상·내용·신청·선정·정산·환수
        noun = core if core.endswith(("지원", "장려", "보조")) else core + " 지원"
        return out[:1] + [
            ("지원 대상", f"{noun}{_josa(noun, ('은', '는'))} 다음 각 호의 요건을 모두 갖춘 경우에 한다.\n1. ○○\n2. ○○"),
            ("지원 내용", "① 지원하는 내용은 다음 각 호와 같다.\n1. ○○: ○○원 이내\n2. ○○\n② 제1항에 따른 지원은 예산의 범위에서 한다."),
            ("신청", "지원을 받으려는 사람은 ○월 ○일까지 신청서에 다음 각 호의 서류를 붙여 ○○부서의 장에게 제출하여야 한다.\n1. ○○ 계획서\n2. 그 밖에 ○○부서의 장이 필요하다고 인정하는 서류"),
            ("선정", "① ○○부서의 장은 제7조에 따른 신청 내용을 검토하여 지원 여부와 금액을 정한다.\n② ○○부서의 장은 제1항에 따라 정한 결과를 신청한 날부터 ○일 이내에 신청인에게 알려야 한다."),
            ("정산", "지원을 받은 사람은 사용을 마친 날부터 ○일 이내에 사용 내역과 증명 서류를 ○○부서의 장에게 제출하여야 한다."),
            ("지원 중지 및 환수", "○○부서의 장은 다음 각 호의 어느 하나에 해당하면 지원을 중지하거나 이미 지급한 금액의 전부 또는 일부를 환수할 수 있다.\n1. 거짓이나 그 밖의 부정한 방법으로 지원을 받은 경우\n2. 지원 목적과 다르게 사용한 경우\n3. 정당한 사유 없이 제9조에 따른 정산을 하지 않은 경우")]
    if not thing and re.search(r"교육|연수|훈련", subj):
        ed = core
        return out[:1] + [
            ("교육계획", f"① ○○부서의 장은 매년 ○월까지 다음 연도의 {ed} 계획을 수립하여야 한다.\n② 제1항에 따른 계획에는 다음 각 호의 사항이 포함되어야 한다.\n1. 목표와 기본 방향\n2. 과정별 대상·기간과 내용\n3. 소요 예산"),
            ("대상 및 시간", f"{ed}의 대상은 ○○으로 하고, 연간 ○시간 이상으로 한다."),
            ("교육 방법", "교육은 집합교육, 온라인교육 또는 외부기관 위탁의 방법으로 할 수 있다."),
            ("이수 관리", "① 교육을 마친 사람은 ○일 이내에 이수를 증명하는 자료를 ○○부서의 장에게 제출하여야 한다.\n② ○○부서의 장은 교육 이수 현황을 기록하고 ○년간 보관하여야 한다."),
            ("평가", "○○부서의 장은 교육 결과를 연 ○회 이상 평가하고, 그 결과를 다음 연도 계획에 반영하여야 한다.")]
    out.append(("준수사항", "직원은 다음 각 호의 사항을 지켜야 한다.\n1. ○○\n2. ○○\n3. ○○"))
    if thing:
        out += [("기록 관리", "○○부서의 장은 사용 현황을 관리대장에 기록하고 ○년간 보관하여야 한다."),
                ("분실·훼손", "① 사용 중 분실하거나 훼손한 직원은 지체 없이 ○○부서의 장에게 알려야 한다.\n② 고의 또는 중대한 과실로 분실하거나 훼손한 경우에는 변상하게 할 수 있다.")]
    else:
        out.append(("점검", f"○○부서의 장은 {core} 상황을 연 ○회 이상 점검하고, 그 결과에 따라 필요한 조치를 하여야 한다."))
    return out


def template_enact(b: dict) -> dict:
    """AI 없이 쓰는 표준 조문 골격."""
    title = (b.get("title") or "○○ 운영규칙").strip()
    kind = _kind_of(title)
    if kind == "시행세칙":
        kind = "세칙"                                         # “이 세칙은 …” 이 표준 자기 지칭
    eun = _josa(kind)
    purpose = (b.get("purpose") or "").strip().rstrip(".") or _purpose_of(title)   # 비우면 내규명에서(“업무용 드론 운영지침” → 업무용 드론 운영)
    # “안전관리에 관한 사항을 정함” → “안전관리” (뒤에 “에 필요한 사항”을 붙이므로 겹치지 않게)
    purpose = re.sub(r"\s*(?:을|를)?\s*(?:정|규정|마련)(?:함|한다|하기\s*위함|하기\s*위하여|하기\s*위해|하려는\s*것임|하고자\s*함|하려\s*함)(?:을\s*목적으로\s*(?:함|한다))?$", "", purpose)
    purpose = re.sub(r"\s*(?:에\s*관한|에\s*필요한)\s*사항$", "", purpose).strip() or "○○"
    if _purpose_of(title) != purpose and _nk(_purpose_of(title)).startswith(_nk(purpose)):
        purpose = _purpose_of(title)                          # “업무용 노트북” → “업무용 노트북 관리”(“업무용 노트북에 필요한 사항”은 어색하다)
    term = re.sub(r"\s*(?:운영|관리|이용|사용|활용|지원|보조|장려|포상|운용)$", "", _purpose_of(title)) or "○○"
    term = "○○" if re.search(r"(?:위원회|협의회|심의회)$", term) else term      # 위원회는 제4조가 설치를 정한다
    dels = b.get("delegations") or []
    basis = ""
    if dels:
        d0 = dels[0]
        basis = _del_ref(d0) + "에 따라 "
    head_ga = f"{ORG['head']}{_josa(ORG['head'], ('이', '가'))}"
    parent = re.sub(r"\s*시행세칙$", "", title) if title.endswith("시행세칙") else ""
    if parent and parent != title:                            # 시행세칙: 모 규정 위임 사항을 정하는 표준 문형
        names = _reg_names()                                  # “보안업무 시행세칙” → 실제 모 규정명(「보안업무규정」)
        parent = next((names[_nk(x)] for x in (parent, parent + "규정", parent + " 규정", parent + "규칙", parent + " 규칙")
                       if _nk(x) in names), parent if parent.endswith(_REG_SUFFIX) else "○○규정")
        purpose_body = f"이 세칙은 「{parent}」에서 위임된 사항과 그 시행에 필요한 사항을 규정함을 목적으로 한다."
    elif basis:                                               # 상위법 위임: “…에서 위임된 사항과 그 시행에 필요한 사항”
        purpose_body = f"이 {kind}{eun} {basis[:-len('에 따라 ')]}에서 위임된 사항과 그 시행에 필요한 사항을 정함을 목적으로 한다."
    else:                                                     # 약칭은 조문에서 쓰지 않으므로 “(이하 …)” 정의를 두지 않는다
        purpose_body = f"이 {kind}{eun} {ORG['org_name']}의 {purpose}에 필요한 사항을 정함을 목적으로 한다."
    arts = [
        {"no": "1", "title": "목적", "body": purpose_body},
        {"no": "2", "title": "정의",
         "body": f"이 {kind}에서 사용하는 용어의 뜻은 다음과 같다.\n1. “{term}”{'이란' if term == '○○' else _josa(term, ('이란', '란'))} ○○을 말한다.\n2. “△△”이란 △△을 말한다."},
        {"no": "3", "title": "적용범위",
         "body": f"{purpose if purpose != '○○' else '○○'}에 관하여 다른 내규에 특별한 규정이 있는 경우를 제외하고는 이 {kind}에서 정하는 바에 따른다."},
    ]
    n = 4
    for line in [x.strip(" -·•\t") for x in (b.get("contents") or "").split("\n") if x.strip()]:
        head = re.split(r"[:：]", line, maxsplit=1)
        t = head[0].strip()[:20] if len(head) > 1 else (line if len(line) <= 20 else re.sub(r"\s.*$", "", line)[:14])
        desc = (head[1].strip() if len(head) > 1 else line).rstrip(".")
        if re.search(r"(다|한다|된다|있다|없다)$", desc):          # 이미 완결된 문장
            body = desc + "."
        elif re.match(r"^[가-힣]{2,}(?:은|는|이|가)\s+\S", desc) and desc.rsplit(None, 1)[-1] in _ACT_NOUNS:
            body = f"{desc}하여야 한다."                          # “직원은 1주 전까지 신청” → “… 신청하여야 한다.”
        else:                                                 # “출장 신청” 같은 명사구 → 서술어를 갖춘 조문
            desc = re.sub(r"(?<=[가-힣])(?:을|를)\s+([가-힣]{2,6})$", r"의 \1", desc)   # “운영책임자를 지정” → “운영책임자의 지정”
            body = (f"{desc}{_josa(desc, ('은', '는'))} 다음 각 호의 기준에 따라 {head_ga} 정한다."
                    f"\n1. ○○\n2. ○○")
        arts.append({"no": str(n), "title": t or "○○", "body": body})
        n += 1
    if n == 4 and not parent and not dels and not outline_sections(b.get("outline")) and not any(isinstance(r, dict) and r.get("org") for r in b.get("refs") or []):   # 담을 내용을 적지 않았으면 내규 성격에 맞는 표준 조로 채운다
        for t, body in _std_articles(title, purpose, kind, head_ga):
            arts.append({"no": str(n), "title": t, "body": body})
            n += 1
    # 다른 기관 규정의 조 구성: 주요 내용에 없는 조를 같은 문형으로 더하고 출처를 남긴다(본문은 ○○ — 옮겨 쓰지 않는다)
    def same(a, k):
        h = _outline_norm(a["title"])
        return h == k or (len(h) >= 2 and len(k) >= 2 and (k in h or h in k))

    def new_art(t, src):
        nonlocal n
        tn = re.sub(r"(?<=[가-힣])(?:을|를)\s+([가-힣]{2,6})$", r"의 \1", t)
        arts.append({"no": str(n), "title": t,
                     "body": f"{tn}{_josa(tn, ('은', '는'))} 다음 각 호의 기준에 따라 {head_ga} 정한다.\n1. ○○\n2. ○○", "src": src})
        n += 1
    for g in outline_sections(b.get("outline")):
        k = _outline_norm(g["title"])
        src = (f"다른 기관 {len(g['orgs'])}곳 공통 — " if len(g["orgs"]) > 1 else "다른 기관 — ") + ", ".join(g["refs"][:4])
        hit = next((a for a in arts[3:] if same(a, k)), None)
        if hit:                                                 # 주요 내용에 이미 있는 조 — 출처만 붙인다
            hit["src"] = src
        elif not any(same(a, k) for a in arts[:3]):
            new_art(g["title"], src)
    for r in b.get("refs") or []:                               # 직접 고른 다른 기관 조문은 한 곳뿐이어도 조로 둔다
        if not (isinstance(r, dict) and r.get("org") and r.get("title")):
            continue
        k = _outline_norm(r["title"])
        if len(k) < 2 or _OUTLINE_GENERIC.match(k) or any(same(a, k) for a in arts):
            continue
        new_art(str(r["title"]).strip()[:30], f"다른 기관 — {r['org']} 「{r.get('reg', '')}」 {art_label(r.get('no', ''))}")
    arts.append({"no": str(n), "title": "세부사항",
                 "body": f"이 {kind}에서 정한 사항 외에 {purpose}에 필요한 세부사항은 {head_ga} 따로 정한다."})
    eff = (b.get("effective") or "").strip() or ("공포한 날" if kind in ("조례", "고시") or ORG["reg_word"] == "자치법규" else "발령한 날")   # 자치법규는 공포, 내규는 발령
    addenda = f"이 {kind}{eun} {eff}부터 시행한다."
    _ref_sources(arts, b.get("refs"))
    return {"title": title, "articles": arts, "addenda": [addenda], "sources": _sources_of(arts),
            "reason": {"purpose": f"{purpose}에 필요한 사항을 정하기 위하여 「{title}」{_josa(title, ('을', '를'))} 제정하려는 것임.",
                       "main": [f"{a['title']}에 관한 사항을 정함(안 {art_label(a['no'])})" for a in arts[3:-1]]
                       or [f"{purpose}에 필요한 사항을 정함"]},
            "template": True}


def _ref_sources(arts: list, refs) -> None:
    """고른 다른 기관 조문을 제목이 같은(비슷한) 초안 조에 출처로 붙인다."""
    for r in refs or []:
        if not isinstance(r, dict) or not r.get("org"):
            continue
        k = _outline_norm(r.get("title", ""))
        if len(k) < 2:
            continue
        line = f"{r['org']} 「{r.get('reg', '')}」 {art_label(r.get('no', ''))}"
        for a in arts:
            h = _outline_norm(a.get("title", ""))
            if h and (h == k or (len(h) >= 2 and (h in k or k in h))):
                if line not in (a.get("src") or ""):
                    a["src"] = (a["src"] + ", " if a.get("src") else "") + line
                break


def _sources_of(arts: list) -> list:
    return [{"no": a["no"], "title": a.get("title", ""), "src": a["src"]} for a in arts if a.get("src")]


def ai_enact(b: dict):
    provider, key, model = _ai_conf(b)
    if not _ai_on(provider, key):
        return template_enact(b), "AI 키가 없어 표준 조문 골격으로 작성했습니다. [✦ AI 설정]에서 키를 넣으면 AI 초안을 만들 수 있습니다."
    mdl = model or _CTX["default_model_for"](provider, key)
    title = (b.get("title") or "").strip()
    system = f"""당신은 {ORG['org_name']}({ORG['org_short']}) {ORG['reg_word']} 입안 전문가입니다.
주어진 제정 목적·주요 내용·상위법 위임 조항·유사 내규를 바탕으로 새 내규의 조문 체계와 표준 조문 초안을 작성하세요.
{_rules()}

반드시 아래 JSON만 반환(설명·코드블록 금지):
{{
  "title": "내규명",
  "articles": [{{"chapter": "제1장 총칙(장을 두지 않으면 빈 문자열)", "no": "1", "title": "목적", "body": "조문 본문(항은 줄바꿈 후 ①, 호는 줄바꿈 후 1.)", "src": "이 조를 쓸 때 참고한 다른 기관 조문(예: ○○공사 「여비규정」 제5조). 없으면 빈 문자열"}}],
  "addenda": ["제1조(시행일) 이 규칙은 … 시행한다.", "제2조(경과조치) …(필요할 때만. 시행일만 있으면 “이 규칙은 발령한 날부터 시행한다.” 한 문장)"],
  "reason": {{"purpose": "제정 이유(2~3문장, ~하려는 것임 체)", "main": ["주요내용 1(안 제N조)", "주요내용 2(안 제N조)"]}},
  "notes": ["입안 시 확인할 점(상위법 저촉 여부, 다른 내규와 중복, 위임 근거 등)"]
}}
- 목적 → 정의 → 적용범위 → 본칙(절차·기준·위원회·의무 등) → 위임·세부사항 순으로.
- 상위법 위임 조항이 있으면 제1조(목적)에 근거를 밝히고 위임 범위를 넘지 않게 작성.
- 정해지지 않은 숫자·기간·금액은 “○○” 자리표시로 남긴다. 사실을 지어내지 말 것.
- 다른 기관 규정의 조 구성이 주어지면 여러 기관이 공통으로 둔 조를 빠뜨리지 말고, 참고한 조는 src 에 그 기관·규정·조를 적는다(목록에 없는 출처를 지어내지 말 것)."""
    ob = _outline_block(b.get("outline"))
    user = (f"내규명: {title or '(제안해 주세요)'}\n종류: {b.get('category', '')}\n"
            f"소관부서: {b.get('dept', '')}\n시행일: {b.get('effective', '') or '공포(발령)한 날'}\n"
            f"제정 목적: {b.get('purpose', '')}\n주요 내용:\n{b.get('contents', '')}\n\n"
            f"[상위법 위임 조항]\n{_deleg_block(b.get('delegations')) or '(없음)'}\n\n"
            f"[참고할 유사 내규 조문(“다른 기관”은 알리오 공시 사규 — 구조·표현만 참고하고 기관명·직위는 우리 기관에 맞게)]\n{_ref_block(b.get('refs')) or '(없음)'}"
            + (f"\n\n[다른 기관 같은 종류 규정의 조 구성]\n{ob}" if ob else ""))
    text, err = _CTX["ai_generate"](provider, key, mdl, system, user,
                                    max_tokens=6000, temperature=0.2, json_mode=True)

    def fallback(why):                    # AI 가 실패해도 빈손으로 돌려보내지 않고 표준 골격을 준다
        return template_enact(b), f"{why} 표준 조문 골격으로 작성했습니다. 다시 시도하면 AI 초안을 받을 수 있습니다."
    if err:
        return fallback(f"AI 오류({err})로")
    try:
        d = _json_from(text)
    except Exception:
        return fallback("AI 응답을 해석하지 못해")
    arts, seen, dup = [], set(), []
    for a in d.get("articles") if isinstance(d.get("articles"), list) else []:
        if not isinstance(a, dict):
            continue
        no = _art_no(a.get("no")) or str(len(arts) + 1)
        if no in seen:
            dup.append(art_label(no))
        seen.add(no)
        arts.append({"chapter": str(a.get("chapter") or "").strip(), "no": no,
                     "title": str(a.get("title") or "").strip(),
                     "body": str(a.get("body") or "").strip(),
                     "src": str(a.get("src") or "").strip()[:200]})
    if not arts:
        return fallback("AI가 조문을 만들지 못해")
    known = {r.get("org") for r in (b.get("refs") or []) if isinstance(r, dict)} | {o.get("org") for o in (b.get("outline") or []) if isinstance(o, dict)}
    for a in arts:                                     # 받은 자료에 없는 기관을 출처로 적었으면 지운다(지어낸 출처 방지)
        if a["src"] and not any(k and k in a["src"] for k in known):
            a["src"] = ""
    _ref_sources(arts, b.get("refs"))
    d["articles"] = arts
    d["sources"] = _sources_of(arts)
    d["addenda"] = _clean_addenda(d.get("addenda"))
    d["title"] = d.get("title") if isinstance(d.get("title"), str) and d.get("title").strip() else title
    d["reason"] = _norm_reason(d.get("reason"))
    d["notes"] = _strs(d.get("notes"))
    d["model"] = f"{provider}:{mdl}"
    return d, (f"AI 초안에 같은 조 번호가 겹칩니다({', '.join(dict.fromkeys(dup))}). 조 번호를 확인하세요." if dup else "")


def ai_amend(b: dict):
    provider, key, model = _ai_conf(b)
    if not _ai_on(provider, key):
        return None, "AI 키가 없습니다. [✦ AI 설정]에서 키를 넣거나, 개정안을 직접 입력하세요."
    mdl = model or _CTX["default_model_for"](provider, key)
    reg = resolve_reg(b)
    reg_title = reg["title"] if reg else (b.get("reg") or "")
    toc = ""
    if reg:
        toc = "\n".join(f"{art_label(a['no'])}({a['title'] or '삭제'})" for a in reg["articles"])[:3500]
    targets = b.get("targets") or []
    tgt = "\n\n".join(f"{art_label(t.get('no', ''))}({t.get('title', '')})\n{t.get('body', '')}" for t in targets)[:9000]
    system = f"""당신은 {ORG['org_name']}({ORG['org_short']}) {ORG['reg_word']} 개정 전문가입니다.
개정 의도에 맞춰 대상 조문의 수정안을 작성하세요. 필요하면 조문 신설·삭제도 제안하세요.
{_rules()}

반드시 아래 JSON만 반환(설명·코드블록 금지):
{{
  "changes": [{{"type": "modify|insert|delete", "no": "5 또는 5의2", "title": "조 제목", "body": "개정 후 조문 본문 전체(삭제는 빈 문자열)", "why": "이 조문을 바꾸는 이유(1문장)"}}],
  "reason": {{"purpose": "개정 이유(2~3문장, ~하려는 것임 체)", "main": ["주요내용(안 제N조)"]}},
  "addenda": ["제1조(시행일) 이 규정은 … 시행한다.", "제2조(경과조치) …(필요할 때만. 시행일만 있으면 한 문장)"],
  "notes": ["함께 고쳐야 할 수 있는 다른 조문·별표·서식, 상위법 저촉 여부 등"]
}}
- modify 는 기존 조문 번호 그대로, 본문은 개정 후 전체 문장으로.
- 기존 문구는 의도와 무관하면 그대로 둔다(불필요한 표현 수정 금지).
- 새 조는 바로 앞 조 번호에 '의2' 형태로(예: 제7조 다음 → 7의2). 기존 번호를 당기거나 밀지 않는다.
- 정해지지 않은 숫자·기간·금액은 “○○”로 남긴다."""
    user = (f"대상 내규: 「{reg_title}」\n개정 의도: {b.get('intent', '')}\n"
            f"시행일: {b.get('effective', '') or '발령한 날'}\n\n"
            f"[현행 조문 목차]\n{toc or '(없음)'}\n\n[개정 대상 현행 조문]\n{tgt or '(지정 없음 — 목차를 보고 필요한 조문을 고르세요)'}\n\n"
            f"[상위법·참고 자료]\n{_deleg_block(b.get('delegations')) or ''}\n{_ref_block(b.get('refs')) or ''}")
    text, err = _CTX["ai_generate"](provider, key, mdl, system, user,
                                    max_tokens=5000, temperature=0.2, json_mode=True)
    if err:
        return None, f"AI 오류: {err}"
    try:
        d = _json_from(text)
    except Exception:
        return None, "AI 응답을 해석하지 못했습니다. 다시 시도해 주세요."
    ch, idx, dropped, dup = [], {}, 0, []
    for c in d.get("changes") if isinstance(d.get("changes"), list) else []:
        if not isinstance(c, dict):
            dropped += 1
            continue
        t = str(c.get("type") or "modify").lower()
        if t not in ("modify", "insert", "delete"):
            t = "modify"
        no = _art_no(c.get("no"))
        if not no:
            dropped += 1                    # 조 번호 없는 제안(부칙 등)은 뺀다 — 아래 notice 로 알린다
            continue
        if no in idx:                       # 같은 조를 두 번 고치면 뒤의 제안으로 하나만 남긴다
            dup.append(art_label(no))
            ch.pop(idx[no])
            idx = {x["no"]: i for i, x in enumerate(ch)}
        old = None
        if reg and reg.get("articles"):
            old = next((a for a in reg["articles"] if a["no"] == no), None)
        ch.append({"type": t, "no": no, "title": str(c.get("title") or (old or {}).get("title", "")).strip(),
                   "body": str(c.get("body") or "").strip(), "why": str(c.get("why") or "").strip(),
                   "old_title": (old or {}).get("title", ""), "old_body": (old or {}).get("body", "")})
        idx[no] = len(ch) - 1
    if not ch:
        return None, "AI 응답에 조문 수정안이 없습니다. 다른 모델로 바꾸거나 다시 시도하세요 — 지시문의 수치·낱말·조 삭제는 규칙으로 계속 반영합니다."
    d["changes"] = ch
    d["addenda"] = _clean_addenda(d.get("addenda"))
    d["reason"] = _norm_reason(d.get("reason"))
    d["notes"] = _strs(d.get("notes"))
    d["model"] = f"{provider}:{mdl}"
    notice = []
    if dropped:
        notice.append(f"조 번호를 알 수 없는 제안 {dropped}건은 뺐습니다")
    if dup:
        notice.append(f"같은 조를 두 번 고친 제안({', '.join(dict.fromkeys(dup))})은 마지막 것만 남겼습니다")
    return d, ("AI 수정안 확인: " + ", ".join(notice) + ".") if notice else ""


# ══════════════════════════════════════════════════════════════════════════
# 6. 라우트
# ══════════════════════════════════════════════════════════════════════════
@bp.route("/api/regagent/catalog")
def ra_catalog():
    regs = all_regs()
    cp = {x["slug"]: x["grade"] for x in compat_report()["rows"]}
    return jsonify({"success": True, "count": len(regs),
                    "regs": [{"slug": r["slug"], "title": r["title"], "category": r["category"],
                              "revision": r["revision"], "n": len(r["articles"]),
                              "live": sum(1 for a in r["articles"] if not a["deleted"]),
                              "rev_date": rev_date(r.get("revision", "")), "compat": cp.get(r["slug"], "high")} for r in regs]})


_CP = {"key": None, "v": None}


def compat_report() -> dict:
    """등록된 내규 전부(본문을 못 읽어 목록에서 빠진 것 포함)의 원본 형식 호환성. {rows:[{slug,title,category,…assess}], counts}"""
    if MCP_ONLY or req_external():
        return {"rows": [], "counts": {"high": 0, "mid": 0, "low": 0}}
    try:
        key = os.path.getmtime(reg_chunks.MANIFEST)
    except OSError:
        key = 0
    hit, v = _cache_get(_CP, key)
    if hit:
        return v
    import reg_compat
    rows = []
    for m in _manifest():
        slug = m.get("slug")
        if not slug:
            continue
        a = reg_compat.assess(reg_compat.entry_ext(m), _reg_raw_text(slug), source="alio" if m.get("source") == "ALIO" else "")
        rows.append({"slug": slug, "title": m.get("title") or slug.replace("_", " "), "category": m.get("category", ""), **a})
    order = {"low": 0, "mid": 1, "high": 2}
    rows.sort(key=lambda r: (order[r["grade"]], r["title"]))
    v = {"rows": rows, "counts": reg_compat.summarize(rows)}
    _cache_put(_CP, key, v=v)
    return v


@bp.route("/api/regagent/compat")
def ra_compat():
    """원본 형식 호환성 — 낮음·보통인 내규와 그 이유·조치 방법(높음은 개수만)."""
    v = compat_report()
    return jsonify({"success": True, "counts": v["counts"], "rows": [r for r in v["rows"] if r["grade"] != "high"]})


@bp.route("/api/regagent/regs/search")
def ra_regs_search():
    """내규 목록 검색: 조 제목·본문에 낱말이 나오는 내규 → [{slug, hits, first:{no,title,snip}}] (많이 나온 순)."""
    q = re.sub(r"\s+", " ", (request.args.get("q") or "")).strip()[:40]
    if len(q.replace(" ", "")) < 2:
        return jsonify({"success": True, "q": q, "regs": []})
    pat = re.compile(r"\s*".join(map(re.escape, q.replace(" ", ""))))      # 띄어쓰기는 무시
    out = []
    for r in all_regs():
        hits, arts = 0, []
        for a in r["articles"]:
            if a["deleted"]:
                continue
            n = len(pat.findall(a["title"])) + len(pat.findall(a["body"]))
            if n:
                hits += n
                m = pat.search(a["body"])
                arts.append({"no": a["no"], "title": a["title"], "n": n,
                             "snip": _snip(a["body"], m.start(), 40) if m else a["title"]})
        if hits:
            arts.sort(key=lambda x: -x["n"])
            out.append({"slug": r["slug"], "hits": hits, "first": arts[0], "arts": arts[:5], "n_arts": len(arts)})
    out.sort(key=lambda x: -x["hits"])
    return jsonify({"success": True, "q": q, "regs": out[:200]})


_APPX_HEAD = re.compile(r"^\s*[\[［〔【<＜(（]\s*(별표|별지)\s*([^\]］〕】>＞)）]{0,30}?)\s*[\]］〕】>＞)）](.*)$")


def split_appendix(text: str) -> list:
    """별표·서식 묶음 → 블록 목록 [{id, head, body}]. id 는 “별표 2”·“별지 제1호 서식”처럼 머리 괄호 안을 정리한 이름(개정문·대비표에서 그대로 쓴다).
    첫 머리 앞의 글은 버린다(부칙 꼬리 등)."""
    out, cur = [], None
    for ln in (text or "").replace("\r", "").split("\n"):
        m = _APPX_HEAD.match(ln)
        if m:
            cur = {"id": re.sub(r"\s+", " ", f"{m.group(1)} {m.group(2)}").strip(), "head": ln.strip(), "lines": []}
            out.append(cur)
        elif cur is not None and ln.strip():
            cur["lines"].append(ln.rstrip())
    return [{"id": b["id"], "head": b["head"], "body": "\n".join(b["lines"])} for b in out]


# ── 별표의 표 모양 ─────────────────────────────────────────────────────────────
# 내규 원문 글(text.txt·html_to_text)은 표를 칸마다 한 줄로 풀어 둔다. 개정문 별지·대비표에서 표로 다시 그리려고
# 원본 HTML 의 표에서 칸마다 몇 줄인지(n)와 병합(cs·rs)만 뽑아 둔다. 글은 늘 원문 글의 줄을 그대로 쓰므로,
# 뽑은 모양을 펼친 줄이 그 별표의 원문 줄과 하나하나 같을 때만 쓴다(다르면 모양 없음 → 지금처럼 글로).
_TBL_MARK = re.compile(r"@@RA_TBL(\d+)@@")


def _leaf_tables(h: str) -> list:
    """안에 다른 표가 없는 표의 (시작, 끝) 위치."""
    out, stack = [], []
    for m in re.finditer(r"<\s*(/?)\s*table\b[^>]*>", h, re.I):
        if not m.group(1):
            stack.append([m.start(), False])
        elif stack:
            s0, nested = stack.pop()
            if not nested:
                out.append((s0, m.end()))
            if stack:
                stack[-1][1] = True
    return out


def _cell_lines(fragment: str) -> list:
    return [ln.strip() for ln in reg_chunks.html_to_text(fragment).split("\n") if ln.strip()]


def _table_cells(t: str) -> list:
    """표 HTML → 행 목록 [[{n: 줄 수, cs, rs, lines}]]."""
    rows = []
    for tr in re.findall(r"<\s*tr\b.*?(?=<\s*tr\b|<\s*/\s*table)", t, re.I | re.S):
        cells = []
        for m in re.finditer(r"<\s*(?:td|th)\b([^>]*)>(.*?)(?=<\s*/\s*(?:td|th)\s*>|<\s*(?:td|th)\b|<\s*/\s*tr)", tr, re.I | re.S):
            a = m.group(1)
            cs = re.search(r'colspan\s*=\s*["\']?(\d+)', a, re.I)
            rs = re.search(r'rowspan\s*=\s*["\']?(\d+)', a, re.I)
            ln = _cell_lines(m.group(2))
            cells.append({"n": len(ln), "cs": max(1, min(20, int(cs.group(1)) if cs else 1)),
                          "rs": max(1, min(200, int(rs.group(1)) if rs else 1)), "lines": ln})
        if cells:
            rows.append(cells)
    return rows


def table_grid(rows: list):
    """병합을 반영해 칸의 열 위치를 매긴다 → (열 위치 [[col]], 열 수) · 행마다 열 수가 다르면 (None, 0).
    표 아래로 넘치는 병합·너무 넓은 표는 바로 (None, 0) — 큰 병합을 많이 넣은 요청이 오래 걸리지 않게."""
    n = len(rows)
    occ, cols, right = set(), [], {}                      # right[행] = 그 행에서 칸이 차지한 가장 오른쪽 열 + 1
    for r, row in enumerate(rows):
        c, rc = 0, []
        for cell in row:
            while (r, c) in occ:
                c += 1
            rs, cs = int(cell.get("rs") or 1), int(cell.get("cs") or 1)
            if r + rs > n or c + cs > _GRID_MAX_COLS:
                return None, 0
            rc.append(c)
            for dr in range(rs):
                for dc in range(cs):
                    occ.add((r + dr, c + dc))
                right[r + dr] = max(right.get(r + dr, 0), c + cs)
            c += cs
        cols.append(rc)
    width = {right.get(r, 0) for r in range(n)}
    if not rows or len(width) != 1:
        return None, 0
    return cols, width.pop()


_GRID_MAX_COLS = 60


def _norm_line(s: str) -> str:
    return re.sub(r"[·ㆍ․・‧∙]", "·", re.sub(r"\s+", "", s or ""))


_LAYOUT_CACHE: dict = {}


def appendix_layouts(slug: str) -> dict:
    """{별표 id: [{"lines": n} | {"table": [[{n, cs, rs}]], row: 본문이 한 줄에 한 행이면 1}]} — 원문 줄과 맞는 별표만. 원본 HTML 이 없거나 못 읽으면 {}."""
    path = os.path.join(reg_chunks.REG_DIR, slug, "index.html")
    try:
        key = (path, os.path.getmtime(path))
    except OSError:
        return {}
    if key in _LAYOUT_CACHE:
        return _LAYOUT_CACHE[key]
    out = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            h = f.read()
        tabs, parts, last = {}, [], 0
        for k, (s0, e0) in enumerate(_leaf_tables(h)):
            rows = _table_cells(h[s0:e0])
            _, ncol = table_grid(rows)
            # 맨 위·맨 아래의 한 칸짜리 행(별표 머리·표 제목·단위·비고)은 표가 아니라 글 줄로 둔다
            one = lambda r: len(r) == 1 and (ncol <= 1 or r[0]["cs"] >= ncol) and r[0]["rs"] == 1
            i, j = 0, len(rows)
            while i < j and one(rows[i]):
                i += 1
            while j > i and one(rows[j - 1]):
                j -= 1
            pre = [ln for r in rows[:i] for ln in r[0]["lines"]]
            post = [ln for r in rows[j:] for ln in r[0]["lines"]]
            body = rows[i:j]
            esc = lambda L: "".join(f"<p>{_html_esc(x)}</p>" for x in L)
            parts.append(h[last:s0])
            if body and ncol > 1:
                tabs[k] = body
                parts.append(esc(pre) + f"<p>@@RA_TBL{k}@@</p>" + esc(post))
            else:
                parts.append(h[s0:e0])
            last = e0
        parts.append(h[last:])
        p = parse_text(reg_chunks.html_to_text("".join(parts)))
        actual = {b["id"]: b for b in split_appendix(_reg_appendix(slug))}
        for b in split_appendix(p["appendix"]):
            segs, ok = [], True
            for ln in b["body"].split("\n"):
                m = _TBL_MARK.fullmatch(ln.strip())
                if m:
                    segs.append({"table": tabs[int(m.group(1))]})
                elif _TBL_MARK.search(ln):
                    ok = False
                    break
                elif segs and "lines" in segs[-1]:
                    segs[-1]["lines"].append(ln)
                else:
                    segs.append({"lines": [ln]})
            a = actual.get(b["id"])
            if not ok or not a or not any("table" in x for x in segs):
                continue
            act = [x for x in (_norm_line(y) for y in a["body"].split("\n")) if x]
            exp = [_norm_line(x) for sg in segs for x in (sg["lines"] if "lines" in sg else
                   [ln for r in sg["table"] for c in r for ln in c["lines"]])]
            row = False
            if [x for x in exp if x] != act:
                # 표를 '칸 | 칸'(한 줄에 한 행)으로 적은 본문(HWPX·HWP 변환본)
                exp = [_norm_line(x) for sg in segs for x in (sg["lines"] if "lines" in sg else
                       ["|".join(" ".join(c["lines"]) for c in r) for r in sg["table"]])]
                row = True
                if [x for x in exp if x] != act or any(not "".join(ln for c in r for ln in c["lines"]) and len(r) == 1
                                                       for sg in segs if "table" in sg for r in sg["table"]):
                    continue
            if any(table_grid(sg["table"])[0] is None for sg in segs if "table" in sg):
                continue
            out[b["id"]] = [{"lines": len([x for x in sg["lines"] if _norm_line(x)])} if "lines" in sg else
                            {"table": [[{"n": c["n"], "cs": c["cs"], "rs": c["rs"]} for c in r] for r in sg["table"]], **({"row": 1} if row else {})}
                            for sg in segs]
    except Exception as e:                                       # 모양을 못 뽑으면 글로 둔다(개정·문서는 그대로 됨)
        print(f"[layout] {slug}: {e}")
        out = {}
    if len(_LAYOUT_CACHE) > 400:
        _LAYOUT_CACHE.clear()
    _LAYOUT_CACHE[key] = out
    return out


def _reg_appendix(slug: str) -> str:
    r = next((x for x in all_regs() if x["slug"] == slug), None)
    return (r or {}).get("appendix") or parse_text(_reg_raw_text(slug))["appendix"]


def _html_esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


@bp.route("/api/regagent/articles")
def ra_articles():
    r = find_reg(request.args.get("slug", ""), request.args.get("title", ""))
    if not r:
        return jsonify({"success": False, "error": "내규를 찾을 수 없습니다."}), 404
    return jsonify({"success": True, "slug": r["slug"], "title": r["title"],
                    "category": r["category"], "revision": r["revision"],
                    "chapters": r["chapters"], "articles": r["articles"],
                    "addenda_tail": r["addenda"][-1500:], "has_appendix": bool(r["appendix"]),
                    "appendix": _with_layouts(r)})


def _with_layouts(r: dict) -> list:
    """별표 블록에 표 모양(layout)을 붙인다 — 원문 줄과 맞는 것만(붙여 넣은 원문·HTML 없는 내규는 없음)."""
    blocks = split_appendix(r["appendix"])
    if r.get("pasted") or not r.get("slug"):
        return blocks
    lay = appendix_layouts(r["slug"])
    for b in blocks:
        if b["id"] in lay:
            b["layout"] = lay[b["id"]]
    return blocks


# 어느 내규에나 나와 주제가 되지 못하는 말
_TOPIC_GENERIC = _TGT_WEAK | {"운영", "관리", "지원", "업무", "이용", "활용", "처리", "시행", "설치", "임직원", "부서", "사항", "규정", "규칙", "지침", "세칙", "요령",
                              "내규", "제도", "계획", "추진", "실시", "근무", "교육", "사업", "시설", "정보", "구성", "출근", "동반", "사내", "우리", "기관", "평가", "포상"}


def _topic_words(title: str) -> list:
    """내규명에서 주제를 가리키는 말 — “직원 동호회 지원 지침” → [동호회]. 남는 말이 없으면 빈 목록(가리지 않는다)."""
    return [t for t in _tokens(_purpose_of(title)) if t not in _TOPIC_GENERIC and t != "○○" and len(t) >= 2]


@bp.route("/api/regagent/similar", methods=["POST"])
def ra_similar():
    b = _body()
    q = (b.get("query") or "").strip()
    if len(q) < 2:
        return jsonify({"success": False, "error": "검색할 내용을 입력하세요."}), 400
    lim = _clamp_int(b.get("limit"), 1, 15, 8)
    res = similar_search(q[:600], b.get("exclude") or "", lim)
    if b.get("topic"):                                       # 제정: 주제 말(“동호회”)이 없는 조문은 비슷한 규정이 아니다
        ts = _topic_words(str(b.get("title") or q))
        res["regs"] = [g for g in res["regs"] if (g.update(articles=[a for a in g["articles"] if any(t in re.sub(r"\s+", "", a["title"] + a["body"]) for t in ts)]) or g["articles"])] if ts else res["regs"]
    return jsonify({"success": True, **res})


_ART_NO = re.compile(r"[1-9]\d{0,3}(?:의[1-9]\d?)?")


@bp.route("/api/regagent/impact", methods=["POST"])
def ra_impact():
    """개정 조문 → 영향 범위. body: {slug, nos:[...], moves:{"5":"6"}, rename:"새 내규명"}"""
    b = _body()
    r = resolve_reg(b)
    if not r:
        return jsonify({"success": False, "error": "내규를 찾을 수 없습니다."}), 404
    nos = [re.sub(r"[^0-9의]", "", str(x)) for x in (b.get("nos") or [])]
    nos = [x for x in nos if _ART_NO.fullmatch(x)]
    moves = {}
    for k, v in (b.get("moves") or {}).items():          # 조 번호 형식이 아닌 이동표 항목은 버린다(“제0조” 제안 방지)
        k2, v2 = re.sub(r"[^0-9의]", "", str(k)), re.sub(r"[^0-9의]", "", str(v))
        if _ART_NO.fullmatch(k2) and _ART_NO.fullmatch(v2) and k2 != v2:
            moves[k2] = v2
    targets = set(art_key(x) for x in nos) | set(art_key(x) for x in moves)
    # (a) 같은 내규 내부 인용
    inner, seen_pos = [], set()
    for a in r["articles"]:
        if a["deleted"]:
            continue
        for rno, raw, pos in internal_refs(a["body"]):
            if art_key(rno) in targets and art_key(rno) != art_key(a["no"]):
                if (a["no"], pos) in seen_pos:
                    continue          # “제9조 및 제15조”처럼 한 표기에 대상이 여럿이면 한 번만
                seen_pos.add((a["no"], pos))
                sug = ""
                if rno in moves:
                    sug = f"{art_label(rno)} → {art_label(moves[rno])}"
                inner.append({"no": a["no"], "title": a["title"], "cites": rno,
                              "text": raw.strip(), "snippet": _snip(a["body"], pos), "suggest": sug})
    # (b) 별표·별지 관련 조문 표기
    appx = []
    # 별표 머리의 괄호는 [ ］〔 【 ( 등 제각각이고, “제10조부터 제13조까지 관련”처럼 범위로도 적는다
    for m in re.finditer(r"[\[［〔【(（]\s*(별표|별지)[^\]］〕】)）]{0,20}[\]］〕】)）][^\n]{0,80}", r["appendix"] or ""):
        seg = m.group(0)
        cites = []
        for mm in re.finditer(r"제\s*(\d+)\s*조(?:\s*의\s*(\d+))?(\s*부터\s*제\s*(\d+)\s*조\s*까지)?", seg):
            if mm.group(3) and not mm.group(2):
                a_, b_ = int(mm.group(1)), int(mm.group(4))
                cites += [str(k) for k in range(a_, min(b_, a_ + 60) + 1)]   # 다른 인용 풀이와 같이 60조까지만(꾸민 큰 범위로 멈추지 않게)
            else:
                cites.append(mm.group(1) + (("의" + mm.group(2)) if mm.group(2) else ""))
        for no in dict.fromkeys(cites):
            if art_key(no) in targets:
                appx.append({"form": re.sub(r"\s+", " ", seg)[:80], "cites": no})
    # (c) 다른 내규에서 이 내규 인용
    outer, name_only = [], []
    for o in all_regs():
        if o["slug"] == r["slug"]:
            continue
        hits_art, hits_name = [], []
        al = {w: p for w, p in _reg_aliases(o["title"], [a["body"] for a in o["articles"]]).items() if p == r["title"]}
        for a in o["articles"]:
            if a["deleted"]:
                continue
            refs = external_reg_refs(a["body"], r["title"]) + [(no, raw, pos) for _, no, raw, pos in alias_refs(a["body"], al)]
            seen_ref = set()
            for no, raw, pos in refs:
                if (a["no"], no) in seen_ref:
                    continue                      # 한 조가 같은 조를 여러 번 인용해도 한 번만
                seen_ref.add((a["no"], no))
                rec = {"no": a["no"], "title": a["title"], "cites": no, "text": raw.strip(),
                       "snippet": _snip(a["body"], pos)}
                if no and art_key(no) in targets:
                    if no in moves:
                        rec["suggest"] = f"「{r['title']}」 {art_label(no)} → {art_label(moves[no])}"
                    hits_art.append(rec)
                else:
                    hits_name.append(rec)
        if hits_art:
            outer.append({"slug": o["slug"], "reg": o["title"], "hits": hits_art})
        if hits_name:
            name_only.append({"slug": o["slug"], "reg": o["title"], "hits": hits_name[:6],
                              "count": len(hits_name)})
    # 하위 내규(시행세칙 등)
    base = re.sub(r"\s*시행세칙$", "", r["title"])
    children = [o["title"] for o in all_regs()
                if o["slug"] != r["slug"] and _nk(o["title"]).startswith(_nk(base)) and o["title"] != r["title"]]
    # (d) 조 번호 이동 시 같은 내규 인용 정정안(수정안에 바로 반영할 수 있는 본문)
    fixes = []
    if moves:
        for a in r["articles"]:
            if a["deleted"]:
                continue
            nb, n = retarget_refs(a["body"], moves)
            if n:
                fixes.append({"no": a["no"], "title": a["title"], "old_body": a["body"],
                              "new_body": nb, "count": n})
    return jsonify({"success": True, "reg": r["title"], "targets": nos, "inner": inner, "fixes": fixes,
                    "appendix": appx, "outer": outer, "mentions": name_only,
                    "children": children,
                    "summary": {"inner": len(inner), "appendix": len(appx),
                                "outer": sum(len(x["hits"]) for x in outer),
                                "mention_regs": len(name_only)}})


_LAW_ALIAS = [   # 마지막이 정식 명칭. 내규에 흔한 잘못 쓴 이름(“공공기관 운영에 관한 법률”)도 같은 묶음에 둔다
    ("청탁금지법", "김영란법", "부정청탁 및 금품등 수수의 금지에 관한 법률"),
    ("공운법", "공공기관운영법", "공공기관 운영에 관한 법률", "공공기관의 운영에 관한 법률"),
    ("부패방지권익위법", "부패방지법", "부패방지 및 국민권익위원회 설치와 운영에 관한 법률",
     "부패방지 및 국민권익위원회의 설치와 운영에 관한 법률"),
    ("남녀고용평등법", "남녀고용평등과 일·가정 양립 지원에 관한 법률"),
    ("퇴직급여법", "근로자퇴직급여보장법", "근로자퇴직급여 보장법"),
    ("산안법", "산업안전보건법"),
    ("중대재해처벌법", "중대재해 처벌 등에 관한 법률"),
    ("국가계약법", "국가를 당사자로 하는 계약에 관한 법률"),
    ("이해충돌방지법", "공직자의 이해충돌 방지법"),
    ("정보공개법", "공공기관의 정보공개에 관한 법률"),
    ("개인정보법", "개인정보 보호법"),
    ("공익신고자법", "공익신고자 보호법"),
    ("근기법", "근로기준법"),
]


def law_official(name: str) -> str:
    """법령 약칭·잘못 쓴 이름 → 정식 명칭(시행령·시행규칙 꼬리는 살린다). “청탁금지법 시행령” → “부정청탁 … 법률 시행령”"""
    nm = re.sub(r"\s+", " ", name or "").strip()
    m = re.match(r"^(.*?)\s*(시행령|시행규칙)$", nm)
    base, tail = (m.group(1), " " + m.group(2)) if m and m.group(1) else (nm, "")
    return _law_aliases(base)[-1] + tail


def _law_aliases(name: str) -> list:
    """법령 약칭·정식 명칭을 함께 찾는다(띄어쓰기 무시)."""
    k = _nk(name)
    for grp in _LAW_ALIAS:
        if any(_nk(x) == k for x in grp):
            return list(grp)
    return [name]


def _removed_terms(old_t: str, new_t: str) -> list:
    """개정 전 문구에만 있는 용어(조사 뗀 낱말). 개정 후 글에 그대로 남아 있으면 뺀다."""
    nk = re.sub(r"\s+", "", new_t)
    out = []
    for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", old_t):
        w2 = _JOSA_TAIL.sub("", w)
        if len(w2) < 2 or w2 in _STOP or w2 in out or w2 in nk or re.fullmatch(r"제?\d+[조항호]?", w2):
            continue
        out.append(w2)
    return out[:12]


# 조 제목·주제어에서 주제 낱말을 고를 때 빼는 일반적인 말(“연차휴가의 사용 촉진” → “연차휴가”)
_SUBJ_GENERIC = {"사용", "보상", "관리", "운영", "지급", "기준", "절차", "방법", "신청", "처리", "특례", "적용", "범위", "정의",
                 "목적", "촉진", "제한", "의무", "미사용", "시행", "준용", "규정", "규칙", "사항", "등의", "관한", "대한",
                 "위한", "따른", "기간", "계산", "예외", "효력", "위임", "설치", "구성", "기능", "업무", "직원", "근로자", "사용자"}


def _subject_tokens(*texts) -> list:
    """주제 낱말(조사 뗀 2글자 이상, 일반적인 말 제외). “연차 유급휴가” → [연차, 유급휴가]"""
    out = []
    for t in texts:
        for w in re.findall(r"[가-힣]{2,}", t or ""):
            w2 = _JOSA_TAIL.sub("", w)
            if len(w2) >= 2 and w2 not in _SUBJ_GENERIC and w2 not in _STOP and w2 not in out:
                out.append(w2)
    return out[:8]


@bp.route("/api/regagent/upper", methods=["POST"])
def ra_upper():
    """상위법 개정 → 영향받는 내규 조문. body: {law, arts:[...], old, new}"""
    b = _body()
    law = re.sub(r"[「」]", "", (b.get("law") or "")).strip()
    if len(law) < 2:
        return jsonify({"success": False, "error": "상위법 명칭을 입력하세요."}), 400
    if len(law) > 100:
        return jsonify({"success": False, "error": "상위법 명칭이 너무 깁니다(100자 이내)."}), 400
    arts = [re.sub(r"[^0-9의]", "", str(x)) for x in (b.get("arts") or [])]
    arts = [x for x in arts if x]
    tset = {art_key(x) for x in arts}
    old_t, new_t = (b.get("old") or "")[:20000], (b.get("new") or "")[:20000]
    removed = _removed_terms(old_t, new_t) if old_t else []
    # 개정된 조문의 주제: 사용자가 준 주제어 · 개정 전후 조문의 제목(“제60조(연차 유급휴가)”)
    subj_given = _subject_tokens(str(b.get("subject") or "")[:200],
                                 *[m.group(1) for m in re.finditer(r"제\s*\d+\s*조(?:\s*의\s*\d+)?\s*[(（]([^()（）\n]{1,40})[)）]",
                                                                  old_t[:2000] + "\n" + new_t[:2000])])
    base = re.sub(r"\s*(시행령|시행규칙)$", "", law)
    names = _law_aliases(base)
    lp = "|".join(r"\s*".join(map(re.escape, re.sub(r"\s+", "", n))) for n in names)   # 띄어쓰기는 어디든 무시
    pat = re.compile(r"「\s*((?:" + lp + r")(?:\s*시행령|\s*시행규칙)?)\s*」|(?<![가-힣])(" + lp + r")(?![가-힣])")
    law_keys = {_nk(n) for n in names} | {_nk(n + law[len(base):]) for n in names}
    cands = []
    jun_keys = {(x["slug"], x["no"]): x["arts"] for x in law_users(law)["jun"]}
    law_regs = set()                                       # 이 법을 인용하는 내규(주제 낱말은 이 안에서만 본다)
    for o in all_regs():
        cites_law = any(pat.search(a["body"]) for a in o["articles"] if not a["deleted"])
        if cites_law:
            law_regs.add(o["slug"])
        for a in o["articles"]:
            if a["deleted"]:
                continue
            body = a["body"]
            ms = list(pat.finditer(body))
            term_hits = [w for w in removed if w in body] if cites_law else []   # 이 법을 인용하는 내규에서만 용어를 본다
            if not ms and not term_hits:
                continue
            spec, cites, snip = [], [], ""
            for m in ms:
                nm = (m.group(1) or m.group(2) or "").strip()
                tail = body[m.end():m.end() + 40]
                mr = re.match(r"\s*제\s*(\d+)\s*조(?:\s*의\s*(\d+))?(?:\s*제\s*(\d+)\s*항)?", tail)
                lbl = nm
                if mr:
                    no = mr.group(1) + (("의" + mr.group(2)) if mr.group(2) else "")
                    lbl = f"{nm} {art_label(no)}" + (f"제{mr.group(3)}항" if mr.group(3) else "")
                    exact_law = (_nk(nm) in law_keys) or (not re.search(r"시행(령|규칙)$", law) and not re.search(r"시행(령|규칙)", nm))
                    if tset and art_key(no) in tset and exact_law:
                        spec.append(lbl)
                if lbl not in cites:
                    cites.append(lbl)
                if not snip:
                    snip = _snip(body, m.start())
            # "같은 법 제N조" — 직전에 이 법을 인용한 경우
            if ms and tset:
                for m in re.finditer(r"같은\s*법\s*제\s*(\d+)\s*조(?:\s*의\s*(\d+))?", body):
                    no = m.group(1) + (("의" + m.group(2)) if m.group(2) else "")
                    if art_key(no) in tset and m.start() > ms[0].start():
                        spec.append(f"같은 법 {art_label(no)}")
            jn = jun_keys.get((o["slug"], a["no"]))
            jn_hit = jn is not None and (not tset or not jn or any(   # 준용 조문이 개정 조문에 걸릴 때만
                art_key(x + ("의" + y if y else "")) in tset for x, y in re.findall(r"제(\d+)조(?:의(\d+))?", "".join(jn))))
            jun = []
            if jn_hit and tset and not jn:         # 법 전체 준용(“정하지 아니한 사항은 「근로기준법」을 준용한다”) — 특정 조 개정이면 우선 검토는 아니다
                jun = ["법 전체 준용"]
            elif jn_hit:                           # 이 법(의 개정 조문)을 준용하는 조문은 법 개정이 그대로 옮겨 온다
                spec.append("준용" + (f" {', '.join(jn)}" if jn else ""))
            score = len(spec) * 10 + len(term_hits) * 4 + (2 if ms else 0)
            if tset and not spec and not term_hits:
                score = 3 if jun else 1
            if not snip and term_hits:
                p = body.find(term_hits[0])
                snip = _snip(body, p)
            cands.append({"slug": o["slug"], "reg": o["title"], "no": a["no"], "title": a["title"],
                          "body": body[:1200], "cites": cites[:6], "specific": spec[:4],
                          "terms": term_hits, "snippet": snip, "score": score, "jun": jun, "subject": []})
    have = {(c["slug"], c["no"]): c for c in cands}
    for x in law_links()["rows"]:                     # “법 제21조”(약칭)·낫표 없는 법령명 인용도 조문 지도로 잡는다
        if _nk(x["law"]) not in law_keys:
            continue
        hit = bool(tset) and art_key(x["art"]) in tset
        c = have.get((x["slug"], x["no"]))
        lbl = f"{x['law']} {art_label(x['art'])}"
        if c:
            if hit and lbl not in c["specific"] and not any(art_label(x["art"]) in s_ for s_ in c["specific"]):
                c["specific"].append(lbl)
                c["score"] += 10
            continue
        o = next(r for r in all_regs() if r["slug"] == x["slug"])
        a = next(a for a in o["articles"] if a["no"] == x["no"])
        c = {"slug": o["slug"], "reg": o["title"], "no": a["no"], "title": a["title"], "body": a["body"][:1200], "cites": [lbl],
             "specific": [lbl] if hit else [], "terms": [], "snippet": x["snip"], "score": 10 if hit else (1 if tset else 2),
             "jun": [], "subject": []}
        have[(x["slug"], x["no"])] = c
        cands.append(c)
        law_regs.add(x["slug"])
    # 주제: 준 주제어가 없으면 개정 조문을 직접 인용한 조의 제목에서 안다(「근로기준법」 제60조를 인용한 “미사용 연차의 보상” → 연차)
    subj = subj_given or (_subject_tokens(*[c["title"] for c in cands if any(not s_.startswith(("준용", "같은 법")) for s_ in c["specific"])])
                          if tset else [])
    if subj:
        for o in all_regs():
            if o["slug"] not in law_regs:
                continue
            for a in o["articles"]:
                if a["deleted"]:
                    continue
                t_hit = [w for w in subj if w in _nk(a["title"])]
                b_hit = [w for w in subj if w in _nk(a["body"])] if subj_given else []     # 본문은 준 주제어로만(제목에서 짐작한 말은 넓다)
                hits = list(dict.fromkeys(t_hit + b_hit))
                if not hits:
                    continue
                c = have.get((o["slug"], a["no"]))
                if c is None:
                    c = {"slug": o["slug"], "reg": o["title"], "no": a["no"], "title": a["title"], "body": a["body"][:1200], "cites": [],
                         "specific": [], "terms": [], "snippet": _snip(a["body"], max(0, a["body"].find(hits[0]))) if hits[0] in a["body"] else a["body"][:120],
                         "score": 0, "jun": [], "subject": []}
                    have[(o["slug"], a["no"])] = c
                    cands.append(c)
                c["subject"] = hits[:4]
                c["score"] += min(8, (6 if t_hit else 0) + (3 if b_hit else 0))
    cands.sort(key=lambda x: (-x["score"], x["reg"], art_key(x["no"])))
    regs = {}
    for c in cands:
        regs.setdefault(c["reg"], 0)
        regs[c["reg"]] += 1
    return jsonify({"success": True, "law": law, "arts": arts, "removed_terms": removed,
                    "count": len(cands), "reg_count": len(regs),
                    "high": sum(1 for c in cands if c["specific"] or c["terms"] or c["subject"]), "subject": subj,
                    "candidates": cands[:120], "truncated": len(cands) > 120})


_ADD_DATE = re.compile(r"(\d{4})\s*(?:년\s*|\.\s*|-)(\d{1,2})\s*(?:월\s*|\.\s*|-)(\d{1,2})\s*(?:일|\.)?\s*(?:부터|에)\s*시행")   # 2027. 3. 1. · 2027-03-01


def _addenda_date_issues(addenda: str, today=None, past: bool = True) -> list:
    """제·개정안 부칙의 시행일 점검(사람이 자주 틀리는 곳): 달력에 없는 날짜는 오류, 이미 지난 날짜는 소급 적용인지 확인.
    경과조치의 “…까지 존치” 같은 날짜는 보지 않는다 — “…부터 시행” 앞의 날짜만."""
    import datetime as _dt
    today = today or _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=9))).date()     # 한국 시간
    out = []
    for m in _ADD_DATE.finditer(addenda or ""):
        y, mo, d = (int(x) for x in m.groups())
        shown = f"{y}년 {mo}월 {d}일"
        try:
            day = _dt.date(y, mo, d)
        except ValueError:
            out.append({"level": "error", "code": "addate", "no": "", "msg": f"부칙의 시행일 “{shown}”은 달력에 없는 날짜입니다.",
                        "fix": "날짜를 확인하세요."})
            continue
        if past and day < today:
            out.append({"level": "warn", "code": "addate", "no": "",
                        "msg": f"부칙의 시행일 “{shown}”이 이미 지났습니다. 소급 적용하려는 것이 아니면 앞으로의 날짜나 “발령한 날”로 고치세요.",
                        "fix": "시행일을 앞으로의 날짜로"})
    return out


@bp.route("/api/regagent/lint", methods=["POST"])
def ra_lint():
    """조문 점검. body: {text, title} | {slug} | {all:true}"""
    b = _body()
    if b.get("all"):
        t0 = time.time()
        rows, tot = [], {"error": 0, "warn": 0, "info": 0}
        for r in all_regs():
            iss = [i for i in lint_articles(r["articles"], r["addenda"], r["appendix"], r["title"], full=False)
                   if i["code"] in ("ref", "xref", "regname", "stale", "dup", "order")]
            if not iss:
                continue
            for i in iss:
                tot[i["level"]] = tot.get(i["level"], 0) + 1
            rows.append({"slug": r["slug"], "reg": r["title"], "count": len(iss),
                         "errors": sum(1 for i in iss if i["level"] == "error"),
                         "issues": iss[:40]})
        rows.sort(key=lambda x: (-x["errors"], -x["count"]))
        return jsonify({"success": True, "mode": "all", "regs": rows, "total": tot,
                        "checked": len(all_regs()), "elapsed": round(time.time() - t0, 2)})
    if (b.get("slug") or b.get("reg")) and not b.get("text"):
        r = find_reg(b.get("slug", ""), b.get("reg", ""))
        if not r:
            return jsonify({"success": False, "error": "내규를 찾을 수 없습니다."}), 404
        iss = lint_articles(r["articles"], r["addenda"], r["appendix"], r["title"])
        return jsonify({"success": True, "mode": "reg", "reg": r["title"], "slug": r["slug"], "issues": iss})
    text = b.get("text") or ""
    if not text.strip():
        return jsonify({"success": False, "error": "점검할 조문이 없습니다."}), 400
    p = parse_text(text, clean=False)
    add = b.get("addenda")
    new_add = isinstance(add, str)            # 화면·엔진이 넘긴 새 부칙(제·개정안) — 본문에 딸린 옛 부칙은 지난 날짜가 당연하다
    add = add if new_add else p["addenda"]
    base = find_reg(b.get("base_slug", ""), "") if b.get("base_slug") else None
    # 개정안 본문에는 별표·서식이 따라오지 않으므로 비교할 때는 원 내규의 것을 쓴다(“해결됨” 오표시 방지)
    iss = lint_articles(p["articles"], add, p["appendix"] or (base["appendix"] if base else ""), b.get("title", ""),
                        draft_base={a["no"]: a["body"] for a in base["articles"]} if base else {})
    # 없는 날짜는 언제나 오류, 이미 지난 시행일은 새로 쓰는 부칙만(본문에 딸린 옛 부칙은 지난 날짜가 당연하다)
    iss = _addenda_date_issues(add, past=new_add) + iss
    if not p["articles"]:
        iss.insert(0, {"level": "error", "code": "noart", "no": "",
                       "msg": "“제1조(목적)” 형식의 조문을 찾지 못했습니다.", "fix": ""})
    out = {"success": True, "mode": "text", "issues": iss, "articles": len(p["articles"])}
    if base:                              # 개정 전후 비교: 이번 개정으로 새로 생긴 문제·해결된 문제
        key = lambda i: (i["code"], re.sub(r"\s+", "", i["msg"]))
        old = lint_articles(base["articles"], base["addenda"], base["appendix"], base["title"])
        ok = {key(i) for i in old}
        nk_ = {key(i) for i in iss}
        for i in iss:
            i["is_new"] = key(i) not in ok     # (“new”는 구 명칭 문제의 바꿀 말)
        out["fixed"] = [i for i in old if key(i) not in nk_ and i["level"] != "info"][:40]
        out["base"] = base["title"]
    return jsonify(out)


@bp.route("/api/regagent/parse", methods=["POST"])
def ra_parse():
    b = _body()
    text = str(b.get("text") or "")
    if b.get("clean"):                                  # 붙여 넣은 원문 — 한 줄로 이어 쓴 글이면 조·항·호마다 나눈 글도 돌려준다
        text = reg_lines.split_text(text)
    p = parse_text(text, clean=bool(b.get("clean")))
    return jsonify({"success": True, **p, **({"text": text} if b.get("clean") else {})})


@bp.route("/api/regagent/draft", methods=["POST"])
def ra_draft():
    b = _body()
    mode = (b.get("mode") or "enact").lower()
    if mode == "amend":
        if not (b.get("intent") or "").strip():
            return jsonify({"success": False, "error": "개정 의도를 입력하세요."}), 400
    elif not ((b.get("purpose") or "").strip() or (b.get("title") or "").strip()):
        return jsonify({"success": False, "error": "내규명이나 제정 목적을 입력하세요."}), 400
    provider, key, _ = _ai_conf(b)
    gated = _server_ai_gate(b, provider, key)          # 서버 키 AI 호출이면 분당 상한 — 넘으면 429
    if gated is not None:
        return gated
    try:
        if mode == "amend":
            d, err = ai_amend(b)
        else:
            d, err = ai_enact(b)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": f"초안을 만들지 못했습니다({type(e).__name__}). 입력을 확인하고 다시 시도하세요."}), 500
    if d is None:
        need = bool(re.search(r"키", err or ""))
        return jsonify({"success": False, "error": err, "need_key": need}), 400 if need else 502
    return jsonify({"success": True, "mode": mode, "draft": d, "notice": err})


# ── 한글(.hwpx) 문서 세트 ─────────────────────────────────────────────────
_XML_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def _xesc(s):
    return (_XML_BAD.sub("", str(s or "")).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))



# 이전 호환: 서식 이름 → 번호(시험·다른 모듈이 읽을 수 있게 마지막 문서의 값을 남긴다)
_HS = {"char": {"": "0"}, "para": {"": "0"}}


def _seg_lines(c: dict) -> list:
    """셀 → 줄 목록. 줄은 [(글, 서식)]. 서식: ""·"d"(삭제 밑줄)·"i"(추가 밑줄)·"b"(굵게)."""
    segs = c.get("r") or [{"s": c.get("t", ""), "u": ""}]
    base = "b" if c.get("hd") else ""
    lines = [[]]
    for sg in segs:
        parts = str(sg.get("s", "")).split("\n")
        for k, part in enumerate(parts):
            if k:
                lines.append([])
            if part:
                lines[-1].append((part, sg.get("u") or base))
    return lines


# ── 공공기관 문서 서식(한글) ───────────────────────────────────────────────
# 본문 휴먼명조 14pt·줄 간격 160%, 제목 HY헤드라인M 18pt, 표 안 11pt·130%(우리 기관 내규 원문과 같은 표 글자 크기).
# 쪽: A4, 위 20mm·아래 15mm·좌우 20mm, 머리말·꼬리말 10mm, 아래 가운데 쪽 번호 “- 1 -”.
# 표는 글자처럼 취급하지 않고(그래야 쪽 경계에서 나뉜다) 쪽이 바뀌면 제목 행을 되풀이한다.
# 줄 배치(linesegarray)는 넣지 않는다 — 한글이 열 때 글꼴에 맞춰 새로 배치한다(어림값을 넣으면 줄이 겹쳐 보인다).
_HX = {"body": 1400, "title": 1800, "cell": 1100, "gap": 700,
       "body_ls": 160, "cell_ls": 130, "text_w": 48190,
       "face": "휴먼명조", "title_face": "HY헤드라인M",
       "margin": {"left": 5669, "right": 5669, "top": 5669, "bottom": 4252, "header": 2835, "footer": 2835}}
_LANGS = [("hangul", "HANGUL"), ("latin", "LATIN"), ("hanja", "HANJA"), ("japanese", "JAPANESE"),
          ("other", "OTHER"), ("symbol", "SYMBOL"), ("user", "USER")]
# 줄머리 표지(내어쓰기 기준): 1. 가. 1) 가) (1) (가) ① □ ○ ㅇ - · ※ ▪
_HX_MARK = re.compile(r"^(?:붙임\s+(?:\d+\.\s+)?|\d{1,2}\.\s+|[가-하]\.\s+|\d{1,2}\)\s+|[가-하]\)\s+|\(\d{1,2}\)\s+|\([가-하]\)\s+"
                      r"|[①-⑳➀-➉]\s*|[□■○◦ㅇ\-·※▪•]\s+)")


def _tw(s: str, em: int) -> int:
    """글 폭 어림(HWPUNIT): 한글·한자·전각 기호 1em, 영문·숫자 0.55em, 빈칸 0.5em, 문장부호 0.33em."""
    w = 0.0
    for ch in s:
        if ch == " ":
            w += 0.5
        elif ch in ".,:;()[]'\"":
            w += 0.33
        elif ord(ch) < 128:
            w += 0.55
        else:
            w += 1.0
    return int(w * em)


class _HxStyle:
    """header.xml 에 글자 모양(charPr)·문단 모양(paraPr)을 필요할 때 덧붙이고 번호를 돌려준다."""

    def __init__(self, header: str):
        self.h = header
        self.c0 = re.search(r'<hh:charPr id="0".*?</hh:charPr>', header, re.S).group(0)
        self.p0 = re.search(r'<hh:paraPr id="0".*?</hh:paraPr>', header, re.S).group(0)
        self.cn = int(re.search(r'<hh:charProperties itemCnt="(\d+)">', header).group(1))
        self.pn = int(re.search(r'<hh:paraProperties itemCnt="(\d+)">', header).group(1))
        self.cadd, self.padd, self.cmap, self.pmap = [], [], {}, {}
        self.fonts = {"body": self._font(_HX["face"]), "title": self._font(_HX["title_face"], fallback=_HX["face"])}

    def _font(self, face: str, fallback: str = "") -> dict:
        """언어별 글꼴 번호. 그 언어 목록에 없으면 한글 목록의 같은 글꼴을 복사해 넣는다."""
        ids = {}
        han = re.search(r'<hh:fontface lang="HANGUL"[^>]*>(.*?)</hh:fontface>', self.h, re.S)
        src = None
        for nm in (face, fallback):
            if nm and han:
                src = re.search(r'<hh:font id="\d+" face="' + re.escape(nm) + r'"[^>]*>.*?</hh:font>|<hh:font id="\d+" face="'
                                + re.escape(nm) + r'"[^>]*/>', han.group(1), re.S)
                if src:
                    face = nm
                    break
        for key, lang in _LANGS:
            m = re.search(r'(<hh:fontface lang="' + lang + r'" fontCnt=")(\d+)(">)(.*?)(</hh:fontface>)', self.h, re.S)
            if not m:
                continue
            f = re.search(r'<hh:font id="(\d+)" face="' + re.escape(face) + r'"', m.group(4))
            if f:
                ids[key] = f.group(1)
            elif src:
                n = int(m.group(2))
                el = re.sub(r'id="\d+"', f'id="{n}"', src.group(0), count=1)
                self.h = self.h[:m.start()] + m.group(1) + str(n + 1) + m.group(3) + m.group(4) + el + m.group(5) + self.h[m.end():]
                ids[key] = str(n)
        return ids

    def char(self, role="body", size=None, bold=False, color="#000000", ul=None) -> str:
        size = size or _HX["body"]
        k = (role, size, bold, color, ul)
        if k in self.cmap:
            return self.cmap[k]
        cid = str(self.cn + len(self.cadd))
        x = re.sub(r'id="0"', f'id="{cid}"', self.c0, count=1)
        x = re.sub(r'height="\d+"', f'height="{size}"', x, count=1)
        x = re.sub(r'textColor="[^"]*"', f'textColor="{color}"', x, count=1)
        fid = self.fonts["title" if role == "title" else "body"]
        if fid:
            def _font_ref(m):     # f-string 안에 \ 를 두지 않는다(Python 3.11 — 내규똑똑 CI)
                def val(key):
                    return fid[key] if key in fid else re.search(key + r"=.(\d+)", m.group(0)).group(1)
                return "<hh:fontRef " + " ".join(f'{key}="{val(key)}"' for key, _ in _LANGS) + "/>"
            x = re.sub(r'<hh:fontRef [^>]*/>', _font_ref, x, count=1)
        x = re.sub(r"<hh:(?:bold|italic)/>|<hh:underline\b[^>]*/>", "", x)
        x = x.replace("<hh:strikeout", ("<hh:bold/>" if bold else "")
                      + (f'<hh:underline type="BOTTOM" shape="SOLID" color="{ul}"/>' if ul else "") + "<hh:strikeout", 1)
        self.cadd.append(x)
        self.cmap[k] = cid
        return cid

    def para(self, align="JUSTIFY", left=0, intent=0, ls=None, prev=0, nxt=0, keep=False) -> str:
        ls = ls or _HX["body_ls"]
        k = (align, left, intent, ls, prev, nxt, keep)
        if k in self.pmap:
            return self.pmap[k]
        pid = str(self.pn + len(self.padd))
        x = re.sub(r'id="0"', f'id="{pid}"', self.p0, count=1)
        x = re.sub(r'(<hh:align horizontal=")[A-Z_]+', r"\g<1>" + align, x, count=1)
        for tag, v in (("intent", intent), ("left", left), ("prev", prev), ("next", nxt)):
            x = re.sub(r'(<hc:' + tag + r' value=")-?\d+', r"\g<1>" + str(v), x, count=1)
        x = re.sub(r'(<hh:lineSpacing type=")[A-Z_]+(" value=")\d+', r"\g<1>PERCENT\g<2>" + str(ls), x, count=1)
        x = re.sub(r'widowOrphan="\d"', 'widowOrphan="1"', x, count=1)
        x = re.sub(r'keepWithNext="\d"', f'keepWithNext="{1 if keep else 0}"', x, count=1)
        x = re.sub(r'breakNonLatinWord="[A-Z_]+"', 'breakNonLatinWord="KEEP_WORD"', x, count=1)
        self.padd.append(x)
        self.pmap[k] = pid
        return pid

    def header(self) -> str:
        h = self.h
        if self.cadd:
            end = h.find("</hh:charProperties>")
            h = h[:end] + "".join(self.cadd) + h[end:]
            h = re.sub(r'<hh:charProperties itemCnt="\d+">', f'<hh:charProperties itemCnt="{self.cn + len(self.cadd)}">', h, count=1)
        if self.padd:
            end = h.find("</hh:paraProperties>")
            h = h[:end] + "".join(self.padd) + h[end:]
            h = re.sub(r'<hh:paraProperties itemCnt="\d+">', f'<hh:paraProperties itemCnt="{self.pn + len(self.padd)}">', h, count=1)
        return h


def _hx_p(pid, runs, page_break=False) -> str:
    body = "".join(f'<hp:run charPrIDRef="{cid}"><hp:t>{_xesc(t)}</hp:t></hp:run>' for cid, t in runs) \
        or f'<hp:run charPrIDRef="{runs and runs[0][0] or 0}"><hp:t></hp:t></hp:run>'
    return (f'<hp:p id="0" paraPrIDRef="{pid}" styleIDRef="0" pageBreak="{1 if page_break else 0}" '
            f'columnBreak="0" merged="0">{body}</hp:p>')


def _hx_line(st: _HxStyle, ln: str, title=False, page_break=False, after_title=False) -> str:
    """문단 한 줄 → 공문서 문단. 앞 빈칸은 왼쪽 여백으로, 줄머리 표지(1. 가. ① 붙임 …)는 내어쓰기로 바꿔
    둘째 줄부터 글머리 뒤에 맞춘다. 제목은 가운데·HY헤드라인M, ‘1. 의결주문’ 같은 큰 제목은 굵게."""
    em = _HX["body"]
    if title:
        return _hx_p(st.para("CENTER", nxt=1200, keep=True, ls=130), [(st.char("title", _HX["title"], bold=True), ln.strip())], page_break)
    if not ln.strip():
        return _hx_p(st.para(ls=100), [(st.char(size=_HX["gap"]), "")], page_break)
    lead = len(ln) - len(ln.lstrip(" 　"))
    text = ln.strip()
    left = _tw(ln[:lead].replace("　", "  "), em)
    if not lead and re.match(r"[①-⑳]", text):                       # 조문의 항(①)은 한 칸 들여 쓴다(법령 조문 배치)
        left = _tw(" ", em)
    if re.fullmatch(r"부\s*칙(?:\s*<[^>]*>)?", text):                  # 부칙 머리: 가운데 굵게
        return _hx_p(st.para("CENTER", prev=600, keep=True), [(st.char(bold=True), text)], page_break)
    m = _HX_MARK.match(text)
    hang = _tw(m.group(0), em) if m else 0
    head = bool(not lead and re.match(r"\d{1,2}\.\s+\S", text) and len(text) <= 40)
    pid = st.para("JUSTIFY", left=left, intent=-hang, prev=(300 if head else 0), keep=head)   # 한글: 첫 줄은 왼쪽 여백, 둘째 줄부터 +내어쓰기
    return _hx_p(pid, [(st.char(bold=head), text)], page_break)


def _cell(st, c, col, row, cspan, width, bf, hdr=False, vcenter=False, law=False, rspan=1):
    lines = _seg_lines(c)
    em = _HX["cell"]
    pid = st.para("CENTER" if c.get("hd") else "JUSTIFY", ls=_HX["cell_ls"])
    style = {"": dict(), "b": dict(bold=True), "d": dict(color="#C00000", ul="#C00000"), "i": dict(bold=True, color="#1F3FBF", ul="#1F3FBF")}
    paras = []
    for ln in lines:
        runs = [(st.char("body", em, **style.get(u or "", {})), t) for t, u in ln]
        if not runs:
            runs = [(st.char("body", em), "")]
        # 대비표 칸의 조문(① 1. 가.)도 내어쓰기
        first = "".join(t for _, t in runs)
        m = _HX_MARK.match(first.lstrip()) if not c.get("hd") else None
        if m:
            lead = _tw(first[:len(first) - len(first.lstrip())], em)
            if law and lead == 0:              # 대비표: 항 ① 한 칸, 호 1. 두 칸, 목 가. 세 칸 들여 쓰기(법령 조문 배치)
                mk = m.group(0)
                lead = _tw(" " * (1 if re.match(r"[①-⑳➀-➉]", mk) else 2 if re.match(r"\d", mk) else 3 if re.match(r"[가-하]", mk) else 0), em)
            hang = _tw(m.group(0), em)
            pp = st.para("JUSTIFY", left=lead, intent=-hang, ls=_HX["cell_ls"])
            runs[0] = (runs[0][0], runs[0][1].lstrip())
        else:
            pp = pid
        paras.append(_hx_p(pp, runs))
    # 높이 어림(최소 높이 — 한글이 열 때 내용에 맞춰 늘린다). 크게 잡으면 빈 칸이 생기므로 넉넉하지 않게
    per = max(1, int((width - 1020) / (em * 0.82)))
    nl = sum(max(1, -(-len("".join(t for t, _ in ln)) // per)) for ln in lines)
    h = max(1700, int(nl * em * _HX["cell_ls"] / 100) + 600)
    va = "CENTER" if (c.get("hd") or vcenter) else "TOP"
    return (f'<hp:tc name="" header="{1 if hdr else 0}" hasMargin="1" protect="0" editable="0" dirty="0" borderFillIDRef="{bf}">'
            f'<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="{va}" '
            f'linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" hasTextRef="0" hasNumRef="0">'
            f'{"".join(paras)}</hp:subList><hp:cellAddr colAddr="{col}" rowAddr="{row}"/>'
            f'<hp:cellSpan colSpan="{cspan}" rowSpan="{rspan}"/><hp:cellSz width="{width}" height="{h}"/>'
            f'<hp:cellMargin left="510" right="510" top="283" bottom="283"/></hp:tc>'), h


def _table(st, rows, col_w, bf, bfh=None, page_break=False):
    total = sum(col_w)
    if total > _HX["text_w"]:                  # 본문 폭을 넘으면 비율대로 줄인다(표가 오른쪽 여백 밖으로 나가지 않게)
        col_w = [int(w * _HX["text_w"] / total) for w in col_w]
        total = sum(col_w)
    trs, heights = [], []
    nhdr = 0                                   # 쪽이 바뀔 때 되풀이할 제목 행: 맨 위에서 이어지는, 모든 칸이 제목인 행만
    while nhdr < len(rows) and all(c.get("hd") for c in rows[nhdr]):
        nhdr += 1
    vcenter = nhdr == 0                        # 제목 행이 없는 항목표(심의안건 앞면 등)는 칸 가운데
    law = bool(nhdr) and any(re.sub(r"\s", "", c.get("t", "")).startswith("현행") for c in rows[0])   # 신구조문대비표
    # 행마다 칸을 그린다. 칸의 열 위치(col)는 병합(cs·rs)을 반영해 _norm_blocks 가 매겼다.
    # 높이: 한 행짜리 칸으로 행 높이를 정하고(여러 행 칸은 높이를 행 수로 나눠 보탬), 여러 행 칸의 높이는 걸친 행 높이의 합
    drawn = []
    for r, cells in enumerate(rows):
        col0, tcs, rh = 0, [], 0
        for c in cells:
            cs, rs = int(c.get("cs") or 1), int(c.get("rs") or 1)
            col = int(c["col"]) if c.get("col") is not None else col0
            w = sum(col_w[col:col + cs])
            x, h = _cell(st, c, col, r, cs, w, (bfh or bf) if c.get("hd") else bf, hdr=r < nhdr, vcenter=vcenter, law=law, rspan=rs)
            tcs.append([x, rs])
            rh = max(rh, h if rs == 1 else -(-h // rs))
            col0 = col + cs
        heights.append(rh)
        drawn.append(tcs)
    for r, tcs in enumerate(drawn):
        tcs = [re.sub(r'(<hp:cellSz width="\d+" height=")\d+', r"\g<1>" + str(sum(heights[r:r + rs])), t) for t, rs in tcs]
        trs.append("<hp:tr>" + "".join(tcs) + "</hp:tr>")
    # pageBreak="TABLE": 쪽 경계에서 행 가운데라도 나눈다(긴 조문 한 행이 한 쪽보다 길어도 다음 쪽으로 이어짐)
    tbl = (f'<hp:tbl id="{1000 + len(trs)}" zOrder="0" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" '
           f'lock="0" dropcapstyle="None" pageBreak="TABLE" repeatHeader="{1 if nhdr else 0}" rowCnt="{len(rows)}" colCnt="{len(col_w)}" '
           f'cellSpacing="0" borderFillIDRef="{bf}" noAdjust="0">'
           f'<hp:sz width="{total}" widthRelTo="ABSOLUTE" height="{sum(heights)}" heightRelTo="ABSOLUTE" protect="0"/>'
           f'<hp:pos treatAsChar="0" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" '
           f'vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="CENTER" vertOffset="0" horzOffset="0"/>'
           f'<hp:outMargin left="0" right="0" top="0" bottom="567"/>'
           f'<hp:inMargin left="510" right="510" top="283" bottom="283"/>' + "".join(trs) + '</hp:tbl>')
    return (f'<hp:p id="0" paraPrIDRef="{st.para(ls=100)}" styleIDRef="0" pageBreak="{1 if page_break else 0}" columnBreak="0" merged="0">'
            f'<hp:run charPrIDRef="{st.char(size=_HX["gap"])}">{tbl}<hp:t></hp:t></hp:run></hp:p>')


def _clamp_int(v, lo, hi, default):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError, OverflowError):
        return default


def _norm_runs(v) -> list:
    """셀 서식 구간 [{s, u}] 검증(u: d=삭제·i=추가 밑줄, b=굵게). 잘못된 값이면 빈 목록(평문 t 사용)."""
    if not isinstance(v, list):
        return []
    out = []
    for x in v[:4000]:
        if isinstance(x, dict) and isinstance(x.get("s"), str):
            out.append({"s": x["s"][:20000], "u": x.get("u") if x.get("u") in ("d", "i", "b") else ""})
    return out


def _norm_blocks(blocks) -> list:
    """문서 블록 정리 — 표의 열 병합(cs)·열 수·행 수를 제한하고 colWidths 를 검증한다(메모리 폭주·0 나누기 방지)."""
    out = []
    for blk in (blocks if isinstance(blocks, list) else [])[:400]:
        if not isinstance(blk, dict):
            continue
        if blk.get("t") != "table":
            out.append(blk)
            continue
        rows = []
        for r in (blk.get("rows") if isinstance(blk.get("rows"), list) else [])[:2000]:
            if not isinstance(r, list):
                continue
            cells = [{"t": "" if c.get("t") is None else str(c["t"]), "hd": bool(c.get("hd")), "cs": _clamp_int(c.get("cs") or 1, 1, _GRID_MAX_COLS, 1),
                      "rs": _clamp_int(c.get("rs") or 1, 1, 200, 1), "r": _norm_runs(c.get("r"))}
                     for c in r[:_GRID_MAX_COLS] if isinstance(c, dict)]
            if cells:
                rows.append(cells)
        if not rows:
            continue
        cols, ncol = table_grid(rows)
        if cols is None:                        # 병합이 맞지 않는 표: 행 병합을 풀고 열 병합만 둔다(칸이 밀리지 않게)
            for r in rows:
                for c in r:
                    c["rs"] = 1
            cols, ncol = table_grid(rows)
        ragged = cols is None
        if ragged:
            cols = []
            for r in rows:
                acc, rc = 0, []
                for c in r:
                    rc.append(acc)
                    acc += c["cs"]
                cols.append(rc)
            ncol = max(sum(c["cs"] for c in r) for r in rows)
        for r, rc in zip(rows, cols):
            for c, col in zip(r, rc):
                c["col"] = col
        ncol = min(_GRID_MAX_COLS, ncol)
        for i, r in enumerate(rows):            # 열 상한(60) 밖의 칸은 버리고 걸친 칸은 상한까지 줄인다(폭 0·colCnt 불일치 방지)
            r[:] = [c for c in r if c["col"] < ncol]
            for c in r:
                c["cs"] = min(c["cs"], ncol - c["col"])
            end = r[-1]["col"] + r[-1]["cs"] if r else 0
            if ragged and end < ncol:           # 열 수가 모자란 행은 빈 칸으로 채운다(한글 표는 행마다 열 수가 같아야 한다)
                r.append({"t": "", "hd": False, "cs": ncol - end, "rs": 1, "r": [], "col": end})
        cw = blk.get("colWidths")
        ok = isinstance(cw, list) and len(cw) == ncol and all(isinstance(x, (int, float)) and 1 <= x < 1e6 for x in cw)
        out.append({"t": "table", "rows": rows, "ncol": ncol, "colWidths": [int(x) for x in cw] if ok else None})
    return out


def build_hwpx(blocks: list) -> bytes:
    base = _CTX["hwpx_base_bytes"]()
    if not base:
        raise RuntimeError("HWPX 기본 서식을 찾을 수 없습니다.")
    zin = zipfile.ZipFile(io.BytesIO(base), "r")
    header = zin.read("Contents/header.xml").decode("utf-8", "ignore")
    sec = zin.read("Contents/section0.xml").decode("utf-8", "ignore")
    bf = _CTX["hwpx_full_border"](header)
    header, bfh = _hwpx_shaded(header, bf)
    with _HWPX_LOCK:
        return _build_hwpx(zin, header, sec, bf, blocks, bfh)


def _hwpx_shaded(header: str, bf: str):
    """표 제목 칸 음영(#EAF2FE) borderFill 을 테두리 서식에서 복제해 추가 → (header, 새 id). Word 출력과 같은 색."""
    m = re.search(r'<hh:borderFill id="' + re.escape(str(bf)) + r'"[^>]*>.*?</hh:borderFill>', header, re.S)
    ids = [int(x) for x in re.findall(r'<hh:borderFill id="(\d+)"', header)]
    if not m or not ids:
        return header, None
    nid = str(max(ids) + 1)
    blk = re.sub(r'<hc:fillBrush>.*?</hc:fillBrush>', '', m.group(0), flags=re.S)
    blk = blk.replace(f'id="{bf}"', f'id="{nid}"', 1).replace(
        '</hh:borderFill>', '<hc:fillBrush><hc:winBrush faceColor="#EAF2FE" hatchColor="#999999" alpha="0"/></hc:fillBrush></hh:borderFill>')
    header = header.replace('</hh:borderFills>', blk + '</hh:borderFills>', 1)
    header = re.sub(r'(<hh:borderFills itemCnt=")(\d+)', lambda x: x.group(1) + str(int(x.group(2)) + 1), header, count=1)
    return header, nid


_HWPX_LOCK = threading.Lock()


def _hx_first(first: str, st: _HxStyle) -> str:
    """구역 첫 문단(쪽 설정): 여백을 공문서 기준으로, 아래 가운데 쪽 번호(- 1 -)를 넣는다."""
    M = _HX["margin"]
    first = re.sub(r'<hp:margin [^>]*/>', f'<hp:margin header="{M["header"]}" footer="{M["footer"]}" gutter="0" left="{M["left"]}" '
                   f'right="{M["right"]}" top="{M["top"]}" bottom="{M["bottom"]}"/>', first, count=1)
    first = re.sub(r'<hp:linesegarray>.*?</hp:linesegarray>', '', first, flags=re.S)
    first = re.sub(r'paraPrIDRef="\d+"', f'paraPrIDRef="{st.para(ls=100)}"', first, count=1)
    first = re.sub(r'charPrIDRef="\d+"', f'charPrIDRef="{st.char(size=_HX["gap"])}"', first)
    pn = '<hp:ctrl><hp:pageNum pos="BOTTOM_CENTER" formatType="DIGIT" sideChar="-"/></hp:ctrl>'
    return first.replace("</hp:ctrl></hp:run>", "</hp:ctrl>" + pn + "</hp:run>", 1) if "<hp:pageNum" not in first else first


def _build_hwpx(zin, header, sec, bf, blocks, bfh=None) -> bytes:
    st = _HxStyle(header)
    m = re.search(r'<hs:sec\b[^>]*>', sec)
    prefix, body = sec[:m.end()], sec[m.end():]
    pi = body.find('<hp:p')
    pj = body.find('</hp:p>', pi) + len('</hp:p>')
    first = _hx_first(re.sub(r'<hp:t>.*?</hp:t>', '<hp:t></hp:t>', body[pi:pj], flags=re.S), st)
    parts, pb = [], False                      # 쪽 나눔은 빈 문단 대신 다음 문단(표)에 건다
    nb = _norm_blocks(blocks)
    for blk in nb:
        t = blk.get("t")
        if t == "table":
            ncol = blk["ncol"]
            parts.append(_table(st, blk["rows"], blk["colWidths"] or [int(_HX["text_w"] / ncol)] * ncol, bf, bfh, page_break=pb))
            pb = False
        elif t == "break":
            pb = True
        else:
            txt = str(blk.get("text") or "")
            ttl = bool(blk.get("titleBold"))
            for j, ln in enumerate(txt.split("\n")):
                parts.append(_hx_line(st, ln, title=ttl and j == 0, page_break=(pb or bool(blk.get("pageBreak"))) and j == 0))
            pb = False
    _HS["char"] = {"": "0", "b": st.char(size=_HX["cell"], bold=True), "d": st.char(size=_HX["cell"], color="#C00000", ul="#C00000"),
                   "i": st.char(size=_HX["cell"], bold=True, color="#1F3FBF", ul="#1F3FBF"), "title": st.char("title", _HX["title"], bold=True)}
    _HS["para"] = {"": "0", "center": st.para("CENTER")}
    new_sec = prefix + first + "".join(parts) + "</hs:sec>"
    header = st.header()
    plain = "\n".join(str(b_.get("text") or "") for b_ in nb if b_.get("t") not in ("table", "break"))
    out = io.BytesIO()
    zout = zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED)
    zout.writestr(zipfile.ZipInfo("mimetype"), "application/hwp+zip", compress_type=zipfile.ZIP_STORED)
    for n in zin.namelist():
        if n in ("mimetype", "Preview/PrvImage.png"):
            continue
        if n == "Contents/section0.xml":
            data = new_sec.encode("utf-8")
        elif n == "Contents/header.xml":
            data = header.encode("utf-8")
        elif n == "Preview/PrvText.txt":            # 미리보기 글: 기본 서식의 옛 내용 대신 이 문서의 앞부분
            data = plain[:1000].encode("utf-8")
        else:
            data = zin.read(n)
        zout.writestr(n, data)
    zout.close()
    zin.close()
    return out.getvalue()


@bp.route("/api/regagent/hwpx", methods=["POST"])
def ra_hwpx():
    b = _body()
    blocks = b.get("blocks") or []
    if not _norm_blocks(blocks):
        return jsonify({"success": False, "error": "문서 내용이 없습니다."}), 400
    if len(json.dumps(blocks, ensure_ascii=False)) > 1_500_000:
        return jsonify({"success": False, "error": "문서가 너무 큽니다."}), 413
    try:
        data = build_hwpx(blocks)
    except Exception as e:
        print(f"[hwpx] 생성 실패: {e}")
        return jsonify({"success": False, "error": "HWPX 파일을 만들지 못했습니다."}), 500
    from urllib.parse import quote as _q
    fname = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", (b.get("filename") or "내규안"))[:80] + ".hwpx"
    return Response(data, mimetype="application/hwp+zip",
                    headers={"Content-Disposition": "attachment; filename*=UTF-8''" + _q(fname)})


# ══════════════════════════════════════════════════════════════════════════
# 7. 기관 프로필 조회
# ══════════════════════════════════════════════════════════════════════════
def _deep_fmt(o):
    if isinstance(o, str):
        return ofmt(o)
    if isinstance(o, list):
        return [_deep_fmt(x) for x in o]
    if isinstance(o, dict):
        return {k: _deep_fmt(v) for k, v in o.items()}
    return o


LAW_OC_MISSING = "법제처 Open API 아이디(LAW_OC)가 설정되지 않아 상위법·행정규칙 조회를 쓸 수 없습니다. 관리자가 서버 환경변수 LAW_OC를 지정하세요."


def law_ready() -> bool:
    """법제처 조회를 쓸 수 있는가(서버 환경변수 LAW_OC). 알 수 없으면(단독 실행 등) 쓸 수 있다고 본다."""
    f = _CTX.get("law_ready")
    return bool(f()) if f else True


# ── 에이전트 예시 문장 — 화면에서 고른 기관(ALIO)은 그 기관 내규에서 뽑는다(저장소 내규 기관은 화면의 손본 예시 그대로) ──
_EX_STALE = [("행정자치부", "행정안전부"), ("안전행정부", "행정안전부"), ("미래창조과학부", "과학기술정보통신부"),
             ("지식경제부", "산업통상자원부"), ("농림수산식품부", "농림축산식품부"), ("국토해양부", "국토교통부"),
             ("교육과학기술부", "교육부"), ("노동부", "고용노동부"), ("보건복지가족부", "보건복지부")]
# 재정경제부·기획예산처는 2026. 1. 정부조직 개편으로 다시 현행 부처가 되어 옛 이름 예시에서 뺀다
_EX_GENERIC = re.compile(r"^(?:일수|금액|기간|한도|횟수|시간|비율|기준|이상|이하|미만|초과|이내|매월|매년|연간|현행|다음|해당|각|그|이|위|동|본|"
                         r"경우|때|날|후|전|부터|까지|최대|최소|연|월|기한|제출|통보|공고|시행)$")
# 값 뒤에 다른 수가 이어지면(“근무시간은 1일 7시간”) 그 값은 단위 기간이라 예시로 쓰지 않는다
_EX_VAL = re.compile(r"(?<![가-힣])([가-힣]{2,8})(?:은|는|을|를|의)\s+(?:연\s*|월\s*|매년\s*|최대\s*)?(\d{1,3})\s*(일|개월|년|시간|회)(?![가-힣]?\s*\d)")
_EX_LAW = re.compile(r"「([^」]{2,40}법)」\s*제\s*(\d+)\s*조(?!의)")
_ex_cache: dict = {}


def _euro(w: str) -> str:
    """‘으로/로’ — 받침이 없거나 ㄹ 받침이면 ‘로’(“15일로”·“3년으로”)."""
    c = (w or " ")[-1]
    if "가" <= c <= "힣":
        jong = (ord(c) - 0xAC00) % 28
        return "으로" if jong and jong != 8 else "로"
    return "로"


def _ex_word(w: str, pair=("을", "를")) -> str:
    return w + _josa(w, pair)


def org_examples(regs: list) -> list:
    """[(종류, 예시 문장)] — 그 기관 내규에 실제로 있는 내규명·조문·값·인용 법령으로 만든다. 찾지 못한 종류는 뺀다."""
    key = (ORG.get("org_name"), len(regs), regs[0]["slug"] if regs else "")
    if key in _ex_cache:
        return _ex_cache[key]
    out, live = [], [r for r in regs if r.get("articles")]
    cands = []
    for r in live:
        for a in r["articles"]:
            if a.get("deleted") in (True, "True"):
                continue
            body = a.get("body") or ""
            for m in _EX_VAL.finditer(body):
                k, n, u = m.group(1), int(m.group(2)), m.group(3)
                t = re.sub(r"\s+", "", a.get("title") or "")
                if (_EX_GENERIC.match(k) or re.search(r"(하|되|있|없|지|기|한|된|함|됨|등)$", k) or body.count(k) != 1
                        or not 1 <= n <= 365 or k not in t):      # 조 제목에 있는 낱말(“연차휴가” 조의 “연차휴가는 15일”)만
                    continue
                score = (0 if re.search(r"(복무|여비|보수|인사|휴가|취업|근무|급여)", r["title"]) else 1,
                         0 if u in ("일", "회") else 1, r["title"], art_key(a["no"]))
                cands.append((score, (r, a, k, n, u)))
    val = min(cands, key=lambda x: x[0])[1] if cands else None
    if val:
        r, a, k, n, u = val
        new = n + max(1, n // 2)
        out.append(["개정", f"{r['title']} {art_label(a['no'])}의 {_ex_word(k)} {new}{u}{_euro(u)} 늘려줘"])
    pick = val[0] if val else (max(live, key=lambda x: len(x["articles"])) if live else None)
    if pick:
        tit = next((a["title"] for a in pick["articles"] if a.get("title") and a.get("deleted") not in (True, "True")
                    and not re.search(r"(목적|정의|적용\s*범위)$", a["title"])), "")
        if tit:
            out.append(["개정", f"{pick['title']}의 {tit} 조항을 현실에 맞게 고치고 싶어"])
    titles = " ".join(r["title"] for r in regs)
    cand = next((t for t in ("업무용 드론 운영지침을 새로 만들어줘", "재택근무 운영지침을 새로 만들어줘",
                             "생성형 AI 활용지침을 새로 만들어줘") if t.split()[1 if t.startswith("업무용") else 0][:2] not in titles), None)
    if cand:                                               # 셋 다 이미 있는 기관이면 제정 예시는 뺀다
        out.append(["제정", cand])
    text = "\n".join(a.get("body") or "" for r in live for a in r["articles"])
    old = next(((o, n) for o, n in _EX_STALE if o != n and re.search(r"(?<![가-힣])" + o, text)), None)
    if old:
        out.append(["일괄 정비", f"{_ex_word(old[0])} {old[1]}{_euro(old[1])} 모든 {ORG['reg_word']}에서 바꿔줘"])
    cites: dict = {}
    for m in _EX_LAW.finditer(text):
        cites[(m.group(1), m.group(2))] = cites.get((m.group(1), m.group(2)), 0) + 1
    if cites:
        (law, no), _ = max(cites.items(), key=lambda x: x[1])
        out.append(["상위법", f"「{law}」 제{no}조가 개정됐어"])
    out.append(["다른 기관", "다른 기관은 재택근무를 어떻게 규정했어?"])
    if val:
        out.append(["자문", f"{val[0]['title']}에서 {val[2]}{_josa(val[2], ('은', '는'))} 어떻게 정해져 있나요?"])
    _ex_cache.clear()
    _ex_cache[key] = out
    return out


@bp.route("/api/regagent/config")
def ra_config():
    regs = all_regs()
    return jsonify({"success": True, "org": _deep_fmt(ORG), "reg_count": len(regs), "mcp_only": MCP_ONLY,
                    "examples": org_examples(regs) if ORG.get("auto_examples") else [],
                    "semantic": bool(_CTX.get("vec_ready") and _CTX["vec_ready"]()), "ledger": ledger_enabled(),
                    "law": law_ready(),
                    "compat": {"ready": bool(_CTX.get("compat_ready") and _CTX["compat_ready"]()),
                               "label": _CTX["compat_label"]() if _CTX.get("compat_label") else "사내·공통기반 모델"}})


# ══════════════════════════════════════════════════════════════════════════
# 8. 용어·명칭 일괄 정비 — 모든 내규에서 찾아 바꾸고 조사까지 맞춘다
# ══════════════════════════════════════════════════════════════════════════
_PARTICLES = [("으로", "로"), ("은", "는"), ("이", "가"), ("을", "를"), ("과", "와"), ("이나", "나"), ("이라", "라")]


def _has_batchim(w: str) -> bool:
    return _bat(w) > 0


def _rjosa(word: str, part: str) -> str:
    """조사 하나를 새 단어 받침에 맞게."""
    has, ends_rieul = _bat(word) > 0, _bat(word) == 2
    for a, b in _PARTICLES:
        if part in (a, b):
            if a == "으로":
                return "로" if (not has or ends_rieul) else "으로"
            return a if has else b
    return part


# 받침과 상관없는 조사 — 짧은 용어 뒤에 붙어도 다른 낱말이 아니다(“이사장의”·“이사장에게”·“재단도”)
_NEUTRAL_JOSA = re.compile(r"(?:의|에게|에서|에|도|만|께서|께|부터|까지|보다|마다|처럼)(?:는|도|만|의|서)?(?![가-힣])")


def replace_term(text: str, old: str, new: str, whole: bool = True):
    """old→new 치환 + 뒤따르는 조사 교정. 반환: (새 본문, [(위치, 원래 표기, 바뀐 표기)])."""
    if not old:
        return text, []
    pat = re.compile((r"(?<![가-힣A-Za-z0-9])" if whole else "") + re.escape(old)
                     + r"(으로|이나|이라|은|는|이|가|을|를|과|와|로|나|라)?(?=[^가-힣]|$)?")
    hits, out, last = [], [], 0
    for m in pat.finditer(text):
        part = m.group(1) or ""
        after = text[m.end():m.end() + 1]
        # 낱말 단위(whole)일 때 짧은 용어(3자 이하)는 뒤에 한글이 바로 붙으면 다른 낱말로 본다(“이사”→“이사장”·“이사회” 제외).
        # 긴 명칭(“기획운영본부장”의 “기획운영본부”)은 파생어까지 바꾼다.
        if (whole and len(old) <= 3 and not part and after and "가" <= after <= "힣"
                and not _NEUTRAL_JOSA.match(text, m.end()) and not re.match(r"인(?![가-힣])", text[m.end():])):   # 이사인 경우·원장인 때
            continue
        if part and after and "가" <= after <= "힣":
            # “와의·과는·로부터·으로서”처럼 조사가 겹친 경우만 조사로 보고 고친다(“이사이며”의 “이”는 그대로)
            tail = text[m.end():m.end() + 2]
            stacked = part in ("과", "와", "로", "으로") and re.match(r"(의|는|도|만|부터|서|써)", tail)
            # 짧은 용어는 조사처럼 보이는 글자 뒤에 한글이 더 붙으면 다른 낱말이다(“부서이동”·“이사가족”).
            # 겹친 조사와 서술격 조사(“이사이며”·“부서이고”)만 받는다.
            rest = text[m.end():]
            # 서술격 조사 “이다”의 활용: 이사이며·이사이고 / 이사이라는·이사라는·이사이란·이사이거나·이사이라도
            # 이사이자·이사이면서·이사이던·이사이니·이사이지 아니한·이사이기·이사이었던(“었” 뒤는 어미가 무엇이든)
            cop_i = part == "이" and re.match(r"(?:(?:며|고|다|면서|면|나|므로|지만|어야|어서|란|라(?:는|도|면|고|서|야)?|거나|든지|든가|어도"
                                             r"|자|던|니|지|기)(?![가-힣])|었)", rest)
            cop_ra = part in ("이라", "라") and re.match(r"(?:는|도|면|고|서|야|며|든지|든가)(?![가-힣])", rest)
            if whole and len(old) <= 3 and not stacked and not cop_i and not cop_ra:
                continue
            if stacked or cop_ra:
                part_fixed = _rjosa(new, part)                    # 원장이라는 / 부서라는
            elif cop_i and rest[:1] in ("란", "라"):
                part_fixed = "이" if _rjosa(new, "이라") == "이라" else ""   # 원장이란 / 부서란
            else:
                part_fixed = part
        else:
            part_fixed = _rjosa(new, part) if part else ""
        out.append(text[last:m.start()] + new + part_fixed)
        last = m.end()
        hits.append((m.start(), m.group(0), new + part_fixed))
    out.append(text[last:])
    return "".join(out), hits


def _loc_label(art: dict, pos: int) -> str:
    """본문 위치 → “제5조제2항” 같은 개정문용 위치. 호가 딸린 항(조)의 머리글이면 “각 호 외의 부분”,
    단서가 있는 항·호면 “본문”·“단서”를 붙인다."""
    lbl = art_label(art["no"])
    body = art["body"]
    before = body[:pos]
    hs = list(re.finditer(r"(?:^|\n)\s*([" + _HANG_CH + "])", before))
    if hs:
        lbl += f"제{_HANG_CH.index(hs[-1].group(1)) + 1}항"
        u0 = hs[-1].start(1)
    else:
        u0 = 0
    nxt = re.search(r"\n\s*[" + _HANG_CH + "]", body[pos:])
    u1 = pos + nxt.start() if nxt else len(body)                    # 이 항(또는 조 본문)의 끝
    seg = body[u0:pos]
    ho = list(re.finditer(r"(?:^|\n)\s*(\d{1,2})(?:\s*의\s*(\d{1,2}))?\.(?!\d)", seg))
    if ho:
        lbl += f"제{ho[-1].group(1)}호" + (f"의{ho[-1].group(2)}" if ho[-1].group(2) else "")        # “7의2.” → 제7호의2
        h0 = u0 + ho[-1].start(1)
        nh = re.search(r"\n\s*\d{1,2}(?:\s*의\s*\d{1,2})?\.(?!\d)", body[pos:u1])
        unit = body[h0:pos + nh.start() if nh else u1]
        upos = pos - h0
    else:
        has_ho = re.search(r"(?:^|\n)\s*\d{1,2}\.(?!\d)", body[u0:u1])
        if has_ho:
            lbl += " 각 호 외의 부분"
            unit = body[u0:u0 + has_ho.start()]
        else:
            unit = body[u0:u1]
        upos = pos - u0
    d = re.search(r"(?:^|\s)다만[,，]", unit)
    if d:
        lbl += " 단서" if upos >= d.start() else " 본문"
    return lbl


_BULK_MAX_ARTS = 400


def _ro(w: str) -> str:
    return "으로" if _bat(w) == 1 else "로"


def _split_loc(lb: str):
    """“제16조제2항제4호 본문” → (조, 항, 나머지)"""
    m = re.match(r"(제\d+조(?:의\d+)?)(제\d+항)?(.*)$", lb.replace(" 제목", "\x00제목"))
    if not m:
        return lb, "", ""
    return m.group(1), m.group(2) or "", (m.group(3) or "").replace("\x00", " ").strip()


def _join_locs(locs: list) -> str:
    """개정문 위치 나열: 같은 조는 조를 빼고(“제7조제1항 및 제4항”), 같은 항은 “같은 항 제4호”,
    조 제목과 함께면 “제13조의 제목 및 같은 조 제1항”."""
    out, prev = [], (None, None)
    bare = {lb for lb in locs if re.fullmatch(r"제\d+조(?:의\d+)?", lb)}
    locs = [(f"{lb}(제목을 포함한다)" if lb in bare and f"{lb} 제목" in locs else lb)
            for lb in locs if not (lb.endswith(" 제목") and lb[:-3] in bare)]   # 제목과 본문을 함께 고치면 “제24조(제목을 포함한다)”
    for u in [lb[:-3] for lb in locs if lb.endswith(" 본문") and lb[:-3] + " 단서" in locs]:
        i = locs.index(u + " 본문")                # 한 단위의 본문과 단서를 모두 고치면 그 단위째(“제3조제1항”)
        locs = [x for x in locs if x not in (u + " 본문", u + " 단서")]
        locs.insert(i, u)
    prest = ""
    for lb in locs:
        art, hang, rest = _split_loc(lb)
        if rest == "제목":
            txt = f"{art}의 제목"
            hang = "제목"
        elif art == prev[0] and prev[1] == "제목":
            tail = (hang + (rest if rest.startswith("제") else (" " + rest if rest else ""))).strip()   # “제1항 각 호 외의 부분”
            txt = "같은 조" + (" " + tail if tail else "")
        elif art == prev[0] and hang and hang == prev[1]:
            txt = "같은 항 " + rest.lstrip()
        elif (art == prev[0] and prest and prev[1] != "제목"
              and not (hang == prev[1] and re.match(r"제\d+호", rest) and re.match(r"제\d+호", prest))):   # 호·“각 호 외의 부분” 다음에 다른 항·호로 가면 “같은 조”
            txt = "같은 조 " + (hang + (rest if rest.startswith("제") else (" " + rest if rest else ""))).strip()
        elif art == prev[0]:
            txt = (hang + (rest if rest.startswith("제") else (" " + rest if rest else ""))) or "같은 조"
        else:
            txt = lb
        out.append(txt.strip())
        prev, prest = (art, hang), ("" if rest == "제목" else rest)
    return out[0] if len(out) < 2 else ", ".join(out[:-1]) + " 및 " + out[-1]


def _bulk_sentence(pairs: list, old: str, new: str) -> str:
    """[(위치, (원래 표기, 바뀐 표기))] → 개정문 한 문장.
    조사만 바뀌는 곳(“부원장은”→“총괄이사는”)은 그 표기째 쓴다. 같은 바꿈은 “각각”으로 묶고 “…하고,”로 잇는다."""
    groups, cnt = {}, {}
    for lb, (o_, n_) in pairs:
        key = (old, new) if (o_[len(old):] == n_[len(new):]) else (o_, n_)
        locs = groups.setdefault(key, [])
        cnt[key] = cnt.get(key, 0) + 1
        if lb not in locs:
            locs.append(lb)
    def lkey(lb):                                  # 조·항·호 순서(제목은 그 조 맨 앞)
        art, hang, rest = _split_loc(lb)
        ho = re.search(r"제(\d+)호(?:의(\d+))?", rest)
        return (art_key(art.replace("제", "").replace("조", "")), -1 if rest == "제목" else int(re.sub(r"\D", "", hang) or 0),
                int(ho.group(1)) if ho else 0, int(ho.group(2) or 0) if ho else 0)
    for k in groups:
        groups[k].sort(key=lkey)
    parts, last = [], None
    # 조사째 바꾸는 묶음(“부원장은”→“총괄이사는”)이 일반 묶음과 같은 자리에 있으면 조사 묶음을 먼저 쓴다
    # (일반 바꿈이 먼저 나오면 뒤 구절은 고칠 글귀가 이미 없다)
    gen = set(groups.get((old, new), []))
    clash = any(set(l) & gen for k, l in groups.items() if k != (old, new))
    for (o_, n_), locs in sorted(groups.items(), key=lambda kv: ((kv[0] == (old, new)) if clash else False, lkey(kv[1][0]))):
        each = "각각 " if cnt[(o_, n_)] > 1 else ""          # 한 조 안에 두 번 나와도 “각각”
        where = _join_locs(locs)
        art = _split_loc(locs[0])[0]
        if last and art == last:                   # 앞 문장과 같은 조에서 이어지면 “같은 조”
            where = re.sub(r"^" + re.escape(art) + r"(?=제|의|\s|$)", "같은 조 ", where).replace("같은 조 의", "같은 조의").replace("  ", " ").strip()   # 조 전체(“제13조”)면 “같은 조 중”
        parts.append(f"{where} 중 “{o_}”{_josa(o_, ('을', '를'))} {each}“{n_}”{_ro(n_)} ")
        last = _split_loc(locs[-1])[0]
    return "하고, ".join(parts) + "한다."


_BULK_SKIP_LINE = re.compile(r"다른\s*내규의\s*개정|해당\s*조항\s*중|종전의|시행\s*당시|일부를\s*다음과\s*같이\s*개정한다|"
                             r"중\s*[“\"‘'][^”\"’']{1,60}[”\"’']\s*(?:을|를)\s*[“\"‘'][^”\"’']{0,60}[”\"’']\s*(?:으로|로)\s*한다|→|->")
_BULK_SKIP_HEAD = re.compile(r"삭\s*제|생\s*략|(?:으로|로)\s*한다")


def _bulk_appx_sentence(x: dict, old: str, new: str) -> str:
    """별표 한 블록의 개정문 — 조사만 바뀌는 곳(“부원장은”→“총괄이사는”)은 그 표기째 따로 쓴다(조문 _bulk_sentence 와 같은 규칙)."""
    groups: dict = {}
    for o_, n_ in x.get("forms") or [(old, new)] * max(1, x.get("count", 1)):
        key = (old, new) if o_[len(old):] == n_[len(new):] else (o_, n_)
        groups[key] = groups.get(key, 0) + 1
    order = sorted(groups.items(), key=lambda kv: kv[0] == (old, new))   # 조사째 바꾸는 표기를 먼저(뒤의 일반 바꿈이 그 표기를 먼저 먹지 않게)
    parts = [f"“{o_}”{_josa(o_, ('을', '를'))} {'각각 ' if c > 1 else ''}“{n_}”{_ro(n_)} " for (o_, n_), c in order]
    return f"{x['id']} 중 " + "하고, ".join(parts) + "한다."


def _bulk_appx(r: dict, old: str, new: str, whole: bool) -> list:
    """별표·서식에서도 명칭을 바꾼다(정원표·분장업무·회계책임자 표·결재란). 별표 자리에 섞인 부칙 줄과 “(구 ○○)” 표기는 그대로 둔다."""
    out = []
    blocks = split_appendix(r.get("appendix") or "")
    # 같은 이름의 블록 가운데 그 말이 든 것이 둘 이상이면 개정문(“별표 3 중 …”)이 어느 것을 가리키는지 알 수 없다 — 뺀다
    dup = {b["id"] for b in blocks if sum(1 for c in blocks if c["id"] == b["id"] and (old in c["body"] or old in c["head"])) > 1}
    for x in blocks:
        if old not in x["body"] and old not in x["head"]:
            continue
        if x["id"] in dup or _BULK_SKIP_HEAD.search(x["head"]):
            continue                           # 부칙이 별표로 잘못 나뉜 조각·삭제된 서식 — 개정문이 엉뚱한 별표를 가리키게 된다
        pairs, n, in_addenda, forms = [], 0, False, []
        for ln in x["body"].split("\n"):
            if re.match(r"\s*부\s*칙", ln):
                in_addenda = True              # 별표 자리에 섞인 부칙 — 그 뒤 줄은 모두 옛 개정 지시문
            if in_addenda or _BULK_SKIP_LINE.search(ln) or re.search(r"\(\s*구\s*[.．:]?\s*" + re.escape(old), ln):
                continue
            nl, hits = replace_term(ln, old, new, whole)
            if hits:
                pairs.append([ln, nl])
                n += len(hits)
                forms += [(h[1], h[2]) for h in hits]
        nh, hh = replace_term(x["head"], old, new, whole)
        n += len(hh)
        forms += [(h[1], h[2]) for h in hh]
        if n:                                  # 바뀐 줄만 보낸다(큰 서식 전체를 화면·대비표·저장본에 싣지 않게)
            out.append({"id": x["id"], "head": x["head"], "new_head": nh, "lines": pairs, "count": n, "forms": forms})
    return out


@bp.route("/api/regagent/bulk", methods=["POST"])
def ra_bulk():
    """용어·명칭 일괄 정비. body: {old, new, whole:true, slugs:[...](선택)}"""
    b = _body()
    old, new = (b.get("old") or "").strip(), (b.get("new") or "").strip()
    if len(old) < 2 or not new or old == new:
        return jsonify({"success": False, "error": "바꿀 용어(2자 이상)와 새 용어를 입력하세요."}), 400
    only = set(b.get("slugs") or [])
    whole = b.get("whole", True) is not False
    regs_out, total = [], 0
    for r in all_regs():
        if only and r["slug"] not in only:
            continue
        arts = []
        for a in r["articles"]:
            if a["deleted"] or old not in a["body"] and old not in a["title"]:
                continue
            nb, hits = replace_term(a["body"], old, new, whole)
            nt, thits = replace_term(a["title"], old, new, whole)
            if not hits and not thits:
                continue
            locs, pairs = [], []
            for pos, o_, n_ in hits:
                lb = _loc_label(a, pos)
                if lb not in locs:
                    locs.append(lb)
                pairs.append((lb, (o_, n_)))
            if thits:
                locs.insert(0, f"{art_label(a['no'])} 제목")
                pairs[:0] = [(f"{art_label(a['no'])} 제목", (o_, n_)) for _, o_, n_ in thits[:1]]
            arts.append({"no": a["no"], "title": a["title"], "new_title": nt, "old_body": a["body"],
                         "new_body": nb, "count": len(hits) + len(thits), "locs": locs, "pairs": pairs})
            total += len(hits) + len(thits)
        appx = _bulk_appx(r, old, new, whole)
        total += sum(x["count"] for x in appx)
        if arts or appx:
            regs_out.append({"slug": r["slug"], "reg": r["title"], "articles": arts, "appx": appx,
                             "count": sum(x["count"] for x in arts) + sum(x["count"] for x in appx)})
    regs_out.sort(key=lambda x: -x["count"])
    n_arts = sum(len(g["articles"]) for g in regs_out)
    # “한다”·“따라”처럼 흔한 말은 명칭 정비 대상이 아니다(응답도 수 MB 로 커짐). 기관장·부기관장·옛 명칭처럼
    # 기관이 명칭으로 등록한 말은 직제 개편 때 실제로 모든 내규를 고쳐야 하므로 상한을 넓힌다
    named = old in {ORG["head"], ORG["deputy"], ORG["org_name"], ORG["org_short"]} | {o_ for o_, _ in _stale_terms() + _stale_words()}
    if n_arts > (_BULK_MAX_ARTS * 4 if named else _BULK_MAX_ARTS):
        return jsonify({"success": False, "error": f"“{old}”{_josa(old, ('이', '가'))} {len(regs_out)}개 내규 {n_arts}개 조문에 있어 일괄 정비 범위를 넘습니다. "
                                                   f"더 구체적인 명칭(예: 부서명·직위명 전체)으로 찾으세요."}), 400
    for g in regs_out:
        sen = [_bulk_sentence([pr for a in g["articles"] for pr in a.pop("pairs")], old, new)] if g["articles"] else []
        sen += [_bulk_appx_sentence(x, old, new) for x in g["appx"]]                    # 별표·서식: “별표 9 중 “기획조정실”을 각각 “경영기획실”로 한다.”
        g["amend_text"] = f"{_plain_title(g['reg'])} 일부를 다음과 같이 개정한다.\n" + "\n".join(sen)
    return jsonify({"success": True, "old": old, "new": new, "total": total,
                    "reg_count": len(regs_out), "regs": regs_out})


# ══════════════════════════════════════════════════════════════════════════
# 9. 심의 사전검토 — 기관 심의기준(review_criteria)별 점검 + AI 검토의견
# ══════════════════════════════════════════════════════════════════════════
def review_draft(b: dict) -> dict:
    title = (b.get("title") or "").strip()
    p = parse_text(b.get("text") or "", clean=False)
    arts = p["articles"]
    addenda = b.get("addenda") if isinstance(b.get("addenda"), str) else p["addenda"]
    lint = lint_articles(arts, addenda or "", p["appendix"], title)
    focus = {re.sub(r"[^0-9의]", "", str(x)) for x in (b.get("focus") or []) if str(x).strip()}
    if focus:                                          # 개정: 고친 조문(과 조문 없는 전체 지적)만
        lint = [i for i in lint if not i.get("no") or i["no"] in focus]
    purpose = (b.get("purpose") or "").strip()
    main = [x for x in (b.get("main") or []) if str(x).strip()]
    dels = b.get("delegations") or []
    ans = b.get("ans") or {}
    mode = b.get("mode") or "enact"
    F = {}

    def f(cid, status, msg):
        F.setdefault(cid, []).append({"status": status, "msg": msg})

    # 필요성
    if len(purpose) < 20:
        f("need", "warn", "제·개정 이유가 비어 있거나 짧습니다. 필요성·기대효과·시행상 문제점을 적으세요.")
    else:
        f("need", "ok", "제·개정 이유가 적혀 있습니다.")
    if not main:
        f("need", "warn", "주요 내용이 정리되지 않았습니다.")
    al = [r for r in (b.get("alio_refs") or []) if isinstance(r, dict) and r.get("org")][:12]
    if al:
        orgs = sorted({str(r["org"]) for r in al})
        f("need", "ok", f"다른 공공기관 운영 사례 {len(orgs)}곳(알리오): " + "; ".join(
            f"{r['org']} 「{r.get('reg', '')}」 {art_label(str(r.get('no', '')))}({r.get('title', '')})" for r in al[:4])
          + (f" 외 {len(al) - 4}건" if len(al) > 4 else ""))
    # 적합성
    if mode == "enact" and _kind_of(title) in ("시행세칙", "세칙") and not dels:
        f("fit", "warn", "시행세칙인데 위임 근거(상위 규정 조항)가 없습니다.")
    if dels:
        f("fit", "ok", "상위 근거: " + ", ".join(_del_ref(d) for d in dels[:4]))
    laws = sorted({m.group(1) for a in arts for m in _QUOTED_NAME.finditer(a.get("body", ""))
                   if re.search(r"법|령$", m.group(1))})
    if laws:
        f("fit", "check", "인용 법령의 현행 여부·조문 번호를 확인하세요: " + ", ".join(f"「{x}」" for x in laws[:8]))
    for i in lint:
        if i["code"] in ("regname", "stale"):
            f("fit", "warn", i["msg"])
    # 통일성·조화성
    if mode == "enact" and title and _nk(title) in _reg_names():
        f("unity", "warn", f"같은 이름의 {ORG['reg_word']}{_josa(ORG['reg_word'], ('이', '가'))} 이미 있습니다: 「{title}」")
    q = " ".join([title, purpose] + [str(x) for x in main])[:600]
    if len(q) >= 4:
        sim = similar_search(q, b.get("slug") or "", 4)
        top = [g for g in sim["regs"] if g["score"] >= 6][:3]
        if top:
            f("unity", "check", "비슷한 내용이 있는 내규와 중복·상충 여부를 확인하세요: "
              + "; ".join(f"「{g['title']}」 " + ", ".join(f"{art_label(a['no'])}({a['title']})" for a in g["articles"][:2]) for g in top))
        else:
            f("unity", "ok", "내용이 크게 겹치는 내규를 찾지 못했습니다.")
    # 명료성
    style = [i for i in lint if i["code"] in ("style", "space", "abbr", "term", "notation")]
    if style:
        f("clear", "check", f"알기 쉬운 표기 제안 {len(style)}건: " + "; ".join(i["fix"] or i["msg"] for i in style[:5]))
    longs = [a for a in arts for s_ in re.split(r"(?<=[.다])\s", a.get("body", "")) if len(s_) > 180]
    if longs:
        f("clear", "check", "한 문장이 180자를 넘는 조문: " + ", ".join(sorted({art_label(a["no"]) for a in longs}, key=lambda x: art_key(re.sub(r"[제조]", "", x)))[:6]) + ". 나누어 쓰는 것을 검토하세요.")
    if not style and not longs:
        f("clear", "ok", "표기·문장 길이에서 특이사항이 없습니다.")
    # 체제·효력
    st = [i for i in lint if i["code"] in ("dup", "order", "gap", "first", "title", "empty", "hang", "ho", "mok", "ref", "xref", "deleg", "addenda", "appx", "noart")]
    for i in st[:8]:
        f("form", "warn" if i["level"] != "info" else "check", i["msg"])
    if not arts:
        f("form", "warn", "“제1조(목적)” 형식의 조문을 찾지 못했습니다.")
    if re.search(r"(발령|공포|결재)한\s*날부터", addenda or ""):
        f("form", "check", "시행일이 즉시 시행입니다. 시행 공문이 모든 부서에 도달하는 기간을 고려했는지 확인하세요.")
    if not st and arts:
        f("form", "ok", "조 번호·항호 순서·인용·부칙 형식에 문제가 없습니다.")
    # 공개·협의
    if not ans:
        f("open", "check", "절차 안내 탭에서 해당 여부(국민 권리·의무 관련, 부서 협의 등)를 답하면 필요한 절차를 확인합니다.")
    else:
        if ans.get("public") == "y":
            f("open", "check", f"국민 권리·의무 관련: 대국민 사전예고({ORG['notice_days']}일 이상) 대상입니다.")
        if ans.get("multi") == "y":
            f("open", "check", "2개 이상 부서 소관: 사전 합의·협의 결과를 첨부하세요.")
        if ans.get("impact") == "y":
            f("open", "check", "국민 생활·기업 영향: 부패영향평가 요청 대상입니다.")
        if ans.get("burden") == "y":
            f("open", "check", "유사 행정규제: 자체 규제심사서를 함께 제출하세요.")
        if not F.get("open"):
            f("open", "ok", "추가 협의·예고 대상이 아닌 것으로 답했습니다.")
    rows = []
    for c in ORG.get("review_criteria") or []:
        items = F.get(c["id"], [])
        stv = "warn" if any(x["status"] == "warn" for x in items) else \
              "check" if any(x["status"] == "check" for x in items) or not items else "ok"
        rows.append({"id": c["id"], "t": ofmt(c["t"]), "ref": ofmt(c.get("ref", "")), "d": ofmt(c.get("d", "")),
                     "status": stv, "items": items, "ai": ""})
    return {"rows": rows, "lint_count": len(lint)}


@bp.route("/api/regagent/review", methods=["POST"])
def ra_review():
    b = _body()
    if not (b.get("text") or "").strip():
        return jsonify({"success": False, "error": "검토할 조문이 없습니다."}), 400
    try:
        res = review_draft(b)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": f"검토하지 못했습니다({type(e).__name__}). 입력을 확인하고 다시 시도하세요."}), 500
    notice = ""
    if b.get("ai"):
        provider, key, model = _ai_conf(b)
        if _ai_on(provider, key):
            gated = _server_ai_gate(b, provider, key)  # 서버 키 AI 호출이면 분당 상한 — 넘으면 429
            if gated is not None:
                return gated
            mdl = model or _CTX["default_model_for"](provider, key)
            crit = "\n".join(f"- {r['id']}: {r['t']} — {r['d']}" for r in res["rows"])
            system = f"""당신은 {ORG['org_name']} {ORG['reg_word']}심의위원회 간사입니다. 「{ORG['rules_name']}」의 심의기준으로 {ORG['reg_word']}안을 검토해 의견을 쓰세요.
심의기준:
{crit}
반드시 JSON만 반환: {{"opinions": {{"기준id": "2~3문장 검토의견(보완 필요 사항은 구체적으로)"}}, "delegation": "상위 법령 위임 범위를 넘거나 저촉 우려가 있는 조문(없으면 빈 문자열)", "overall": "종합의견 2문장"}}
사실을 지어내지 말고, 확인이 필요한 사항은 '확인 필요'로 쓰세요."""
            user = (f"{ORG['reg_word']}명: {b.get('title', '')}\n구분: {'제정' if b.get('mode') != 'amend' else '개정'}\n"
                    f"이유: {b.get('purpose', '')}\n상위 근거:\n{_deleg_block(b.get('delegations')) or '(없음)'}\n\n"
                    f"[{ORG['reg_word']}안]\n{(b.get('text') or '')[:12000]}\n\n[부칙]\n{b.get('addenda') or ''}")
            text, err = _CTX["ai_generate"](provider, key, mdl, system, user, max_tokens=2500, temperature=0.2, json_mode=True)
            if err:
                notice = f"AI 검토의견을 받지 못했습니다: {err}"
            else:
                try:
                    d = _json_from(text)
                    ops = d.get("opinions") or {}
                    for r in res["rows"]:
                        r["ai"] = str(ops.get(r["id"]) or "").strip()
                    res["delegation"] = str(d.get("delegation") or "").strip()
                    res["overall"] = str(d.get("overall") or "").strip()
                    res["model"] = f"{provider}:{mdl}"
                except Exception:
                    notice = "AI 검토의견을 해석하지 못했습니다."
        else:
            notice = "AI 키가 없어 자동 점검 결과만 보여 줍니다."
    return jsonify({"success": True, **res, "notice": notice})


# ══════════════════════════════════════════════════════════════════════════
# 10. Word(.docx) 저장 — 한글이 없는 기관용
# ══════════════════════════════════════════════════════════════════════════
def _w_run(t, u=""):
    rpr = {"b": "<w:b/>", "d": '<w:color w:val="C00000"/><w:u w:val="single"/>',
           "i": '<w:b/><w:color w:val="1F3FBF"/><w:u w:val="single"/>'}.get(u, "")
    return f'<w:r>{"<w:rPr>" + rpr + "</w:rPr>" if rpr else ""}<w:t xml:space="preserve">{_xesc(t)}</w:t></w:r>'


def _w_para(t, bold=False, center=False, page_break=False):
    ppr = ""
    if center or page_break:
        ppr = "<w:pPr>" + ("<w:pageBreakBefore/>" if page_break else "") + ('<w:jc w:val="center"/>' if center else "") + "</w:pPr>"
    r = f'<w:r>{"<w:rPr><w:b/></w:rPr>" if bold else ""}<w:t xml:space="preserve">{_xesc(t)}</w:t></w:r>'
    return f"<w:p>{ppr}{r}</w:p>"


def build_docx(blocks: list) -> bytes:
    body = []
    pb = False
    for blk in _norm_blocks(blocks):
        t = blk.get("t")
        if t == "break":
            pb = True
            continue
        if t == "table":
            rows, ncol = blk["rows"], blk["ncol"]
            cw = blk["colWidths"] or [1] * ncol             # 화면에서 준 열 너비 비율을 본문 폭(9000)에 맞춘다
            ws = [max(300, int(9000 * w / sum(cw))) for w in cw]
            grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in ws)
            trs = []
            cont = {}                                        # (행, 열) → 위 칸에서 이어지는 행 병합 칸의 열 수
            for i, r in enumerate(rows):
                for c in r:
                    for dr in range(1, c.get("rs") or 1):
                        cont[(i + dr, c["col"])] = c["cs"]
            for i, r in enumerate(rows):
                items = [(c["col"], c) for c in r] + [(col, cs) for (ri, col), cs in cont.items() if ri == i]
                tcs = []
                for col, c in sorted(items, key=lambda x: x[0]):
                    if not isinstance(c, dict):                # 위에서 내려온 병합 칸(내용 없음)
                        tcs.append(f'<w:tc><w:tcPr><w:tcW w:w="{sum(ws[col:col + c])}" w:type="dxa"/>'
                                   + (f'<w:gridSpan w:val="{c}"/>' if c > 1 else "") + '<w:vMerge/></w:tcPr><w:p/></w:tc>')
                        continue
                    cs = c["cs"]
                    jc = '<w:pPr><w:jc w:val="center"/></w:pPr>' if c.get("hd") else ""
                    paras = "".join(f"<w:p>{jc}" + "".join(_w_run(t, u) for t, u in ln) + "</w:p>" for ln in _seg_lines(c))
                    tcs.append(f'<w:tc><w:tcPr><w:tcW w:w="{sum(ws[col:col + cs])}" w:type="dxa"/>'
                               + (f'<w:gridSpan w:val="{cs}"/>' if cs > 1 else "")
                               + ('<w:vMerge w:val="restart"/>' if (c.get("rs") or 1) > 1 else "")
                               + (('<w:shd w:val="clear" w:color="auto" w:fill="EAF2FE"/>') if c.get("hd") else "")
                               + f'</w:tcPr>{paras}</w:tc>')
                trs.append("<w:tr>" + ('<w:trPr><w:tblHeader/></w:trPr>' if i == 0 and all(c.get("hd") for c in r) else "") + "".join(tcs) + "</w:tr>")
            bd = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="444444"/>'
                         for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
            if pb:
                body.append(_w_para("", page_break=True))
                pb = False
            body.append(f'<w:tbl><w:tblPr><w:tblW w:w="9000" w:type="dxa"/><w:tblBorders>{bd}</w:tblBorders>'
                        f'<w:tblCellMar><w:left w:w="100" w:type="dxa"/><w:right w:w="100" w:type="dxa"/></w:tblCellMar>'
                        f'</w:tblPr><w:tblGrid>{grid}</w:tblGrid>{"".join(trs)}</w:tbl>')
            continue
        for j, ln in enumerate(str(blk.get("text") or "").split("\n")):
            ttl = j == 0 and bool(blk.get("titleBold"))
            body.append(_w_para(ln, bold=ttl, center=ttl, page_break=(pb and j == 0)))
        pb = False
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
           + "".join(body) +
           '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1300" w:bottom="1440" w:left="1300" w:header="851" w:footer="992" w:gutter="0"/></w:sectPr>'
           '</w:body></w:document>')
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults>'
              '<w:rPrDefault><w:rPr><w:rFonts w:ascii="Malgun Gothic" w:hAnsi="Malgun Gothic" w:eastAsia="맑은 고딕"/>'
              '<w:sz w:val="21"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="60" w:line="300" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
              '</w:docDefaults></w:styles>')
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
          '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')
    drels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
             '</Relationships>')
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)
        z.writestr("word/styles.xml", styles)
        z.writestr("word/_rels/document.xml.rels", drels)
    return out.getvalue()


@bp.route("/api/regagent/docx", methods=["POST"])
def ra_docx():
    b = _body()
    blocks = b.get("blocks") or []
    if not _norm_blocks(blocks):
        return jsonify({"success": False, "error": "문서 내용이 없습니다."}), 400
    if len(json.dumps(blocks, ensure_ascii=False)) > 1_500_000:
        return jsonify({"success": False, "error": "문서가 너무 큽니다."}), 413
    from urllib.parse import quote as _q
    fname = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", (b.get("filename") or "내규안"))[:80] + ".docx"
    return Response(build_docx(blocks),
                    mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": "attachment; filename*=UTF-8''" + _q(fname)})


# ══════════════════════════════════════════════════════════════════════════
# 11. 규정 건강검진 — 내규별 건강 점수·정비 우선순위
# ══════════════════════════════════════════════════════════════════════════
_REV_DATE = re.compile(r"((?:19|20)\d\d)\s*년(?:도)?(?:\s*(\d{1,2})\s*월)?(?:\s*(\d{1,2})\s*일)?")
_LAW_NAME_OK = re.compile(r"(법|법률|시행령|시행규칙)$")


def _kst_today() -> str:
    """서버(Vercel 은 UTC)와 무관하게 한국 날짜."""
    import datetime as _dt
    return (_dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(hours=9)).strftime("%Y%m%d")


def rev_date(rev: str) -> str:
    """'2023년도 7월 일부개정' → '20230701'. 모르면 ''."""
    m = _REV_DATE.search(rev or "")
    if not m:
        return ""
    import datetime as _dt
    try:                                     # “2023년 13월”·“2월 30일”처럼 달력에 없는 날은 모르는 것으로
        _dt.date(int(m.group(1)), int(m.group(2) or 1), int(m.group(3) or 1))
    except ValueError:
        return ""
    return f"{m.group(1)}{int(m.group(2) or 1):02d}{int(m.group(3) or 1):02d}"


_LAW_SPELL = {"key": None, "v": {}}


def _law_unbreak(nm: str) -> str:
    """PDF 에서 낱말 가운데가 끊긴 법령명을 잇는다: “국유재 산법”·“민 사소송 등 인지법”·“초·중등교 육법”·“책 임에 관한”.
    한 글자짜리 토막(등·및·그·밖 같은 낱말은 제외)이나 “○법”으로 끝나는 두 글자 토막 앞의 빈칸만 지운다."""
    stop = ("등", "및", "그", "밖", "중", "외", "의", "날", "수", "자", "물")        # 법령명에 홀로 쓰는 한 글자 낱말(“근로자의 날 제정에…”)
    toks, out, carry = nm.split(" "), [], ""
    for tk in toks:
        prev = out[-1] if out else ""
        if carry:                                            # 앞의 한 글자 토막(“민”·“책”·“관”)은 뒤 낱말에 붙인다
            tk, carry = carry + tk, ""
        back = (prev and re.fullmatch(r"[가-힣·]*[가-힣]", prev) and re.fullmatch(r"(?:법|령|률|[가-힣](?:법|령))", tk)
                and tk not in ("법률", "법령"))               # “○법”·“법”으로 끝나는 토막은 앞 낱말에 붙인다(“국유재 산법”·“저작권 법”)
        if back:
            out[-1] = prev + tk
        elif re.fullmatch(r"[가-힣]", tk) and tk not in stop:
            carry = tk
        else:
            out.append(tk)
    if carry:
        out.append(carry)
    return " ".join(out)


def law_spelling() -> dict:
    """같은 법령의 여러 표기 → 정식에 가까운 하나. 전체 내규에서 가장 많이 쓴 표기(같으면 빈칸이 적은 것)를 고른다."""
    regs = all_regs()
    rk = _regs_key(regs)
    hit, v = _cache_get(_LAW_SPELL, rk)
    if hit:
        return v
    cnt = {}
    for r in regs:
        for a in r["articles"]:
            if a["deleted"]:
                continue
            for m in _QUOTED_NAME.finditer(a["body"]):
                nm = re.sub(r"\s+", " ", m.group(1)).strip()
                if _LAW_NAME_OK.search(nm) and len(nm) <= 80:
                    cnt.setdefault(_nk(nm), {}).setdefault(nm, 0)
                    cnt[_nk(nm)][nm] += 1
    v = {k: max(c, key=lambda t: (c[t], -t.count(" "))) for k, c in cnt.items()}
    _cache_put(_LAW_SPELL, rk, v=v)
    return v


def cited_laws(reg: dict, official: bool = False) -> list:
    """내규 본문(부칙 제외)이 인용하는 국가 법령명(「…법」·시행령·시행규칙).
    official=True 면 약칭(「청탁금지법」)을 정식 명칭으로, 끊긴 띄어쓰기(「국유재 산법」)는 다른 내규의 표기나 낱말 잇기로 고쳐 한 번만 센다(법제처 조회용)."""
    names = []
    spell = law_spelling() if official else {}
    own = _reg_names()
    for a in reg["articles"]:
        if a["deleted"]:
            continue
        for m in _QUOTED_NAME.finditer(a["body"]):
            nm = re.sub(r"\s+", " ", m.group(1)).strip()
            if official and _LAW_NAME_OK.search(nm):
                nm = law_official(nm)
                nm = _law_unbreak(spell.get(_nk(nm), nm))
            if _LAW_NAME_OK.search(nm) and nm not in names and len(nm) <= 40 + 40 * official and not _not_law(nm, own):
                names.append(nm)
    return names


_RULE_NAME_OK = re.compile(r"(규정|규칙|지침|기준|고시|훈령|예규|요강|요령|세칙)$")


def cited_rules(reg: dict) -> list:
    """내규 본문(부칙 제외)이 인용하는 외부 규범 중 법률이 아닌 것 — 대통령령 「…규정」, 정부 훈령·예규·고시·지침.
    우리 내규(등록된 이름·우리 기관명이 붙은 이름·등록된 내규와 이름이 거의 같은 것)와 기관 설정의 외부 규정 목록 밖의 이름은 뺀다.
    「기타공공기관 계약사무 운영규정(기획재정부훈령)」처럼 끝에 붙은 괄호는 떼고 센다(법제처 조회용)."""
    regnames = _reg_names()
    own = [t for t in [ORG["org_short"], ORG["org_name"]] + [o for o, _ in _stale_terms() + _stale_words()] if t]
    names, seen = [], {_nk(reg["title"])}
    for a in reg["articles"]:
        if a["deleted"]:
            continue
        for m in _QUOTED_NAME.finditer(a["body"]):
            nm = re.sub(r"\s*\([^()]*\)\s*$", "", re.sub(r"\s+", " ", m.group(1)).strip())
            k = _nk(nm)
            if (k in seen or len(nm) > 60 or _LAW_NAME_OK.search(nm) or not _RULE_NAME_OK.search(nm)
                    or k in regnames or any(t in nm for t in own)
                    or difflib.get_close_matches(k, list(regnames), n=1, cutoff=0.8)):
                continue
            seen.add(k)
            names.append(nm)
    return names


# 감점(건당, 상한). 점수 기준은 화면에도 그대로 안내한다
_H_W = {"ref": (10, 30), "xref": (8, 24), "dup": (8, 16), "order": (8, 16), "regname": (6, 18), "stale": (5, 15), "dupreg": (10, 10), "conflict": (6, 12)}
_H_GRADE = [("A", 95), ("B", 85), ("C", 75), ("D", 60), ("E", 0)]
_DUPREG = {"key": None, "v": {}}


def dup_regs() -> dict:
    """본문이 거의 같은 내규 — 파일명 오타 등으로 같은 내규가 두 번 등록된 경우(“직업창업규칙” ↔ 「직원창업규칙」).
    → {slug: [{"slug","title","revision","ratio"}]}"""
    regs = all_regs()
    rk = _regs_key(regs)
    hit, v = _cache_get(_DUPREG, rk)
    if hit:
        return v
    sig = []
    for r in regs:
        live = [a for a in r["articles"] if not a["deleted"]]
        sig.append((r, len(live), {re.sub(r"\s+", "", a["title"]) for a in live if a["title"]},
                    [re.sub(r"[\s「」“”\"]+", "", a["title"] + a["body"]) for a in live]))
    out = {}
    for i, (ra_, na, ta, xa) in enumerate(sig):
        for rb, nb, tb, xb in sig[i + 1:]:
            if not na or not nb or min(na, nb) / max(na, nb) < 0.8 or len(ta & tb) / max(1, len(ta | tb)) < 0.7:
                continue
            # 조문 단위로 견준다(글자 단위 비교는 느리다): 개정분이 있어도 조문 대부분이 그대로면 같은 내규
            ratio = difflib.SequenceMatcher(None, xa, xb, autojunk=False).ratio()
            if ratio >= 0.6 and difflib.SequenceMatcher(None, "".join(xa)[:3000], "".join(xb)[:3000]).quick_ratio() >= 0.95:
                for x, y in ((ra_, rb), (rb, ra_)):
                    out.setdefault(x["slug"], []).append({"slug": y["slug"], "title": y["title"],
                                                          "revision": y.get("revision", ""), "ratio": round(ratio, 3)})
    _cache_put(_DUPREG, rk, v=out)
    return out


# ── 같은 문장, 다른 수치 — 내규 사이·본문과 별표 사이에서 문장은 같은데 숫자만 다른 곳 ─────────────
# 단위 뒤에 조사가 와도 수치로 본다(2만원으로·10일 이내). 단위 글자로 시작하는 다른 낱말(일비·원장·회의·명칭 등)만 뺀다
_CF_Q = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(만\s*원(?![장칙본래격])|천\s*원(?![장칙본래격])|원(?![장칙본래격])|일(?![반비부자정괄련요])|개월|월(?![급])|년(?![도])|시간|분(?![의할기])"
                   r"|주일|주(?![요차관체민택식소무제])|퍼센트|%|회(?![의사계])|배(?![상])|명(?![칭단예령의]))|(\d+)\s*분의\s*(\d+)"
                   r"|(\d+)\s*만\s*(\d)\s*천\s*원(?![장칙본래격])")          # 2만5천원·1만 5천 원
_CF_DATE = re.compile(r"\d{2,4}\s*년\s*\d{1,2}\s*월(?:\s*\d{1,2}\s*일)?|\d{1,2}\s*월\s*\d{1,2}\s*일")
_CF_SKIP = re.compile(r"시행일|부\s*칙|경과조치|시행한다")
_CF = {"key": None, "v": None, "ikey": None, "idx": None}


def _cf_val(m) -> str:
    """수치 하나를 비교용 정규형으로: 2만원=20000원, 2만5천원=25000원, 20퍼센트=20%, 10분의 3=3/10."""
    if m.group(5):
        return f"{int(m.group(5)) * 10000 + int(m.group(6)) * 1000}원"
    if m.group(3):
        return f"{m.group(4)}/{m.group(3)}"
    n, u = m.group(1).replace(",", ""), re.sub(r"\s", "", m.group(2))
    try:
        f = float(n)
    except ValueError:
        return n + u
    if u in ("만원", "천원"):
        f, u = f * (10000 if u == "만원" else 1000), "원"
    u = "%" if u == "퍼센트" else "주" if u == "주일" else u
    return f"{f:g}{u}"


def _cf_clauses(r: dict) -> list:
    """수치가 든 문장(항·호 단위) → {no, art, text, tpl, vals}. 날짜·부칙·시행일 문장은 뺀다."""
    out = []
    srcs = [(a["no"], a["title"], a["body"]) for a in r["articles"] if not a["deleted"]]
    if r.get("appendix"):
        srcs.append(("별표", "", r["appendix"]))
    for no, tt, body in srcs:
        for cl in re.split(r"(?<=[다\.])\s+|\n|(?=[①-⑳])|(?=\s\d{1,2}\.\s)", body):
            cl = cl.strip()
            if not (12 <= len(cl) <= 240) or _CF_SKIP.search(cl) or (no == "별표" and " | " in cl):    # 표의 줄은 줄마다 수치가 다른 것이 당연하다
                continue
            dates = [m.span() for m in _CF_DATE.finditer(cl)]
            ms = [m for m in _CF_Q.finditer(cl) if not any(a <= m.start() < b for a, b in dates)]
            if not ms:
                continue
            parts, last = [], 0
            for m in ms:
                parts += [cl[last:m.start()], "#" + ("%" if (m.group(2) or "").strip() in ("%", "퍼센트") else "원" if m.group(5) else re.sub(r"\s|만|천|(?<=주)일", "", m.group(2) or "분의"))]
                last = m.end()
            parts.append(cl[last:])
            tpl = re.sub(r"^[①-⑳\d]+\.?|[\s「」『』“”\"'·ㆍ･,()（）※\-]", "", "".join(parts))
            if len(re.sub(r"#\S{0,2}", "", tpl)) < 16:
                continue
            out.append({"no": no, "art": tt, "text": cl, "tpl": tpl, "vals": [_cf_val(m) for m in ms]})
    return out


def _cf_grams(tpl: str) -> set:
    return {tpl[k:k + 6] for k in range(max(1, len(tpl) - 5))}


def _cf_same(t1: str, t2: str) -> float:
    """두 문장 틀이 숫자 자리만 빼고 같으면 유사도, 아니면 0(다른 부분에 숫자가 끼면 다른 문장)."""
    sm = difflib.SequenceMatcher(None, t1, t2, autojunk=False)
    r = sm.ratio()
    if r < 0.9 or any(re.search(r"[\d#]", t1[a1:a2] + t2[b1:b2]) for op, a1, a2, b1, b2 in sm.get_opcodes() if op != "equal"):
        return 0.0
    return r


def _cf_index():
    """전체 내규의 수치 문장 색인(내규 목록이 바뀌면 다시 만든다)."""
    regs = all_regs()
    rk = _regs_key(regs)
    hit, idx = _cache_get(_CF, rk, "idx", "ikey")
    if hit:
        return idx
    items = []
    for r in regs:
        for c in _cf_clauses(r):
            items.append({**c, "slug": r["slug"], "title": r["title"]})
    grams, inv = [], {}
    for i, it in enumerate(items):
        g = _cf_grams(it["tpl"])
        grams.append(g)
        for x in g:
            inv.setdefault(x, []).append(i)
    _cache_put(_CF, rk, "ikey", idx=(items, grams, inv))
    return items, grams, inv


def _cf_find(tpl: str, g: set, skip=None, idx=None) -> list:
    """틀이 같은(숫자만 다를 수 있는) 문장들의 색인 번호. idx: 이미 만든 색인(공유 캐시를 못 쓰는 요청에서 되풀이해 만들지 않게)."""
    items, grams, inv = idx or _cf_index()
    cnt = {}
    for x in g:
        lst = inv.get(x, ())
        if len(lst) > 60:
            continue
        for j in lst:
            cnt[j] = cnt.get(j, 0) + 1
    return [j for j, c in cnt.items() if c >= 0.6 * min(len(g), len(grams[j])) and (skip is None or not skip(items[j]))
            and _cf_same(tpl, items[j]["tpl"])]


def _cf_rel() -> set:
    """서로 관련된 내규 쌍: 인용 관계, 규정과 그 시행세칙·운영지침."""
    regs = all_regs()
    G = citation_graph()
    sl = [n["slug"] for n in G["nodes"]]
    rel = set()
    for e in G["edges"]:
        rel |= {(sl[e["s"]], sl[e["t"]]), (sl[e["t"]], sl[e["s"]])}
    nk = {r["slug"]: _nk(r["title"]) for r in regs}
    for a in regs:
        for b in regs:
            if a is not b and nk[b["slug"]].startswith(nk[a["slug"]]) and re.search(r"(시행세칙|시행규칙|세칙|운영지침)$", nk[b["slug"]]):
                rel |= {(a["slug"], b["slug"]), (b["slug"], a["slug"])}
    return rel


_CF_BOARD = re.compile(r"위원(?:회|장)[^.。]{0,50}\d+\s*(?:명|인)(?![가-힣]*\s*(?:찬성|출석))|위원(?:회|장)?[^.。]{0,60}(?:위원|명|인)\S{0,4}\s*구성|위원(?:장|들)?의\s*임기|임기는")


def _cf_boards(a: dict, b: dict, rel: set) -> bool:
    """서로 다른 위원회의 위원 수·임기 — 위원회마다 정하는 값이라 견주지 않는다(규정과 그 세칙·인용한 내규 사이는 견준다)."""
    return ((a["slug"], b["slug"]) not in rel and bool(_CF_BOARD.search(a["text"]) and _CF_BOARD.search(b["text"])))


def _cf_side(x: dict) -> dict:
    return {"slug": x["slug"], "title": x["title"], "no": x["no"], "art": x["art"], "text": x["text"][:240], "vals": x["vals"]}


def conflicts() -> dict:
    """같은 문장인데 수치만 다른 곳.
    · mismatch: 같은 내규 안(다른 조·본문과 별표), 규정과 그 시행세칙, 서로 인용하는 내규 사이 — 한쪽을 고치고 다른 쪽을 빠뜨린 것으로 의심
    · differ: 관계없는 내규 사이 — 오류는 아닐 수 있으나 기관 안 기준이 다른 곳(통일 검토)
    대응 쪽 같은 자리에 같은 수치의 문장이 따로 있으면(본문 두 경우를 별표가 둘 다 적은 경우 등) 불일치로 보지 않는다."""
    regs = all_regs()
    rk = _regs_key(regs)
    hit, v = _cache_get(_CF, rk)
    if hit:
        return v
    idx = _cf_index()
    items, grams, _ = idx
    dup = {k: {d["slug"] for d in v} for k, v in dup_regs().items()}
    # 한 자리(같은 조·별표)에 같은 문장이 수치만 달리 여러 번 — 등급·직급마다 다른 기준을 적은 표라 견줄 짝을 정할 수 없다
    tv = {}
    for it in items:
        tv.setdefault((it["slug"], it["no"], it["tpl"]), set()).add(tuple(it["vals"]))
    lots = {k[2] for k, v in tv.items() if len(v) > 1}
    graded = {i for i, it in enumerate(items) if it["tpl"] in lots}
    rel = _cf_rel()
    cand = {}
    for i, it in enumerate(items):
        if i in graded:
            continue
        skip = lambda x, it=it: ((x["slug"] == it["slug"] and x["no"] == it["no"]) or x["slug"] in dup.get(it["slug"], ())
                                 or ("별표" in (x["no"], it["no"]) and x["tpl"] != it["tpl"]))     # 별표는 낱말 하나만 달라도 다른 줄이다(기사·산업기사)
        for j in _cf_find(it["tpl"], grams[i], skip, idx):
            cand.setdefault((i, items[j]["slug"], items[j]["no"]), []).append(j)
    seen, mism, diff = set(), [], []
    for (i, slug, no), js in cand.items():
        it = items[i]
        if any(items[j]["vals"] == it["vals"] for j in js):
            continue                              # 대응 쪽에 같은 수치 문장이 따로 있다
        jt = items[js[0]]
        if _cf_boards(it, jt, rel):
            continue
        key = tuple(sorted([(it["slug"], it["no"], it["text"]), (jt["slug"], jt["no"], jt["text"])]))
        if key in seen:
            continue
        seen.add(key)
        row = {"a": _cf_side(it), "b": _cf_side(jt), "same_reg": it["slug"] == jt["slug"], "related": (it["slug"], jt["slug"]) in rel}
        (mism if row["same_reg"] or row["related"] else diff).append(row)
    v = {"mismatch": mism, "differ": diff}
    _cache_put(_CF, rk, v=v)
    return v


def conflict_check(slug: str, changes: list) -> list:
    """개정안이 수치를 바꾸는 문장이 다른 곳(같은 내규의 다른 조·별표, 시행세칙, 다른 내규)에도 그대로 있으면 '함께 고칠 곳'.
    changes: [{no, old, body}] → [{no, old_vals, new_vals, text, places:[side + related]}]"""
    reg = find_reg(slug, "") if slug else None
    rel = _cf_rel() if reg else set()
    out = []
    for ch in changes[:40]:
        no = str(ch.get("no") or "")
        old_c = _cf_clauses({"articles": [{"no": no, "title": "", "body": str(ch.get("old") or "")[:8000], "deleted": False}], "appendix": ""})
        new_c = _cf_clauses({"articles": [{"no": no, "title": "", "body": str(ch.get("body") or "")[:8000], "deleted": False}], "appendix": ""})
        for oc in old_c:
            nc = next((c for c in new_c if _cf_same(oc["tpl"], c["tpl"])), None)
            if not nc or nc["vals"] == oc["vals"]:
                continue                          # 이 문장의 수치를 바꾸지 않았다
            skip = lambda x: reg is not None and x["slug"] == reg["slug"] and x["no"] == no
            js = _cf_find(oc["tpl"], _cf_grams(oc["tpl"]), skip)
            items = _cf_index()[0]
            places = [{**_cf_side(items[j]), "same_reg": bool(reg) and items[j]["slug"] == reg["slug"],
                       "related": bool(reg) and (reg["slug"], items[j]["slug"]) in rel,
                       "same_as_old": items[j]["vals"] == oc["vals"]} for j in js
                      if not (reg and _cf_boards({"slug": reg["slug"], "text": oc["text"]}, items[j], rel))]
            places = [p for p in places if p["vals"] != nc["vals"]]
            if places:
                places.sort(key=lambda p: (not p["same_reg"], not p["related"], not p["same_as_old"]))
                out.append({"no": no, "old_vals": oc["vals"], "new_vals": nc["vals"], "text": nc["text"][:240], "places": places[:12]})
    return out


@bp.route("/api/regagent/conflicts", methods=["GET"])
def ra_conflicts():
    """같은 문장, 다른 수치 — 불일치 의심(같은·관련 내규)과 기준 차이(관계없는 내규)."""
    v = conflicts()
    return jsonify({"success": True, **v, "counts": {"mismatch": len(v["mismatch"]), "differ": len(v["differ"])}})


@bp.route("/api/regagent/conflicts/check", methods=["POST"])
def ra_conflicts_check():
    """개정안이 바꾸는 수치 문장이 다른 곳에도 있는지. body: {slug, changes:[{no, old, body}]}"""
    b = _body()
    ch = b.get("changes") if isinstance(b.get("changes"), list) else []
    ch = [c for c in ch if isinstance(c, dict)]
    return jsonify({"success": True, "items": conflict_check(str(b.get("slug") or ""), ch)})


# ── 건강검진 계산 나누기·캐시 ────────────────────────────────────────────────
#  · 기본 결과(_health_base): 조문 점검·같은 문장 다른 수치·중복 등록·인용 법령 — 상위법 시행일(law_info)·오늘 날짜와 무관
#  · 마무리(_health_finish): 개정 경과·상위법 최신성·점수 — 기본 결과에서 금방 만든다
#  · 기본 결과는 내규 목록 세대(번들) 또는 내규 파일 지문(기관 모드)마다 한 번만 만들고, 기관 모드는 기관 폴더와 KV 에도
#    남겨 새 인스턴스가 다시 계산하지 않는다. 내규 하나만 바뀌면 다른 내규의 조문 점검은 다시 하지 않는다(_H_LINT).
_H_LABELS = {"ref": "없는 조문 인용", "xref": "다른 내규의 없는·삭제된 조문 인용", "dup": "조 번호 중복", "order": "조 번호 순서 오류",
             "regname": "현행 목록에 없는 내규명 인용", "stale": "옛 기관명·직위", "dupreg": "중복 등록 의심",
             "conflict": "같은 문장 다른 수치"}
_H_BASE = {"key": None, "fp": None, "v": None}      # 기본 결과(내규 목록 세대 또는 파일 지문별)
_H_RESP = {"key": None, "v": None}                  # 마지막 응답(기본 결과 · law_info · 오늘)
_H_LINT: dict = {}                                  # (slug, 내규 지문, 내규 목록 지문, 기관 지문) → 조문 점검 결과
_H_FP = {"stat": None, "fp": None}                  # 파일 상태(수정 시각·크기) → 내용 지문(같은 인스턴스에서 다시 읽지 않게)
_HEALTH_STORE = None                                # 기관 모드: {"load": fn(지문) → 기본 결과|None, "save": fn(지문, 기본 결과)}
_H_CODE: list = []


def _sha(obj) -> str:
    return hashlib.sha1(json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _h_code_sig() -> str:
    """점검 규칙(코드)이 바뀌면 남겨 둔 결과를 쓰지 않는다 — 배포가 바뀌어도 KV 의 옛 결과가 맞지 않게."""
    if not _H_CODE:
        h = hashlib.sha1()
        for m in (__file__, reg_chunks.__file__, notation.__file__):
            try:
                with open(m, "rb") as f:
                    h.update(f.read())
            except OSError:
                h.update(str(m).encode())
        _H_CODE.append(h.hexdigest())
    return _H_CODE[0]


def _h_org_sig() -> str:
    """기관 프로필(이 요청에서 보이는 값)과 외부 규정 목록 — 이름·구 명칭이 점검 결과를 바꾼다."""
    return _sha([[(k, v) for k, v in ORG.items()], sorted(_EXTERNAL_REGS)])


def _h_ctx_ok() -> bool:
    """공유 캐시를 써도 되는 요청인가 — 다른 기관 원문(external)·이 요청만의 기관 이름(org)·MCP 전용 배포는 아니다."""
    c = _REQ_CTX.get()
    return not MCP_ONLY and not (c and (c.get("external") or c.get("org")))


def _health_lint(r: dict) -> list:
    return [i for i in lint_articles(r["articles"], r["addenda"], r["appendix"], r["title"], full=False)
            if i["code"] in _H_W]


def _health_base(r: dict, lint=None, mism=None, dups=None) -> dict:
    """내규 하나의 기본 결과(상위법 시행일·오늘 날짜와 무관한 부분). JSON 으로 저장해도 같은 값.
    mism·dups: 내규 전체에서 한 번 구한 conflicts()["mismatch"]·dup_regs() — 공유 캐시를 못 쓰는 요청에서 내규마다 다시 구하지 않게."""
    iss = list(_health_lint(r) if lint is None else lint)
    n_lint = len(iss)
    for c in (conflicts()["mismatch"] if mism is None else mism):                        # 같은 문장인데 수치가 다른 곳(다른 쪽을 고치다 빠뜨린 것으로 의심)
        for me, other in ((c["a"], c["b"]), (c["b"], c["a"])):
            if me["slug"] != r["slug"]:
                continue
            where = "같은 " + ORG["reg_word"] + "의 " + (art_label(other["no"]) if other["no"] != "별표" else "별표") if c["same_reg"] else f"「{other['title']}」 " + (art_label(other["no"]) if other["no"] != "별표" else "별표")
            iss.append({"level": "warn", "code": "conflict", "no": me["no"] if me["no"] != "별표" else "", "term": "",
                        "other": other["slug"], "msg": f"{where}와 문장은 같은데 수치가 다릅니다({', '.join(me['vals'])} ↔ {', '.join(other['vals'])}). 한쪽만 고쳐졌는지 확인하세요.",
                        "this_text": me["text"], "other_text": other["text"], "other_title": other["title"], "other_no": other["no"]})
            break
    for o in (dup_regs() if dups is None else dups).get(r["slug"], []):                  # 화면 고른 상태가 순번으로 저장되므로 기존 문제 뒤에 붙인다
        iss.append({"level": "warn", "code": "dupreg", "no": "", "term": "", "other": o["slug"],
                    "msg": f"「{o['title']}」({o['revision'] or '개정 정보 없음'})과 조문 {round(o['ratio'] * 100)}%가 같습니다. "
                           f"파일명 오타 등으로 같은 {ORG['reg_word']}가 두 번 등록됐는지 확인하고, 맞으면 한쪽을 정리하세요."})
    cnt = {}
    for i in iss:
        cnt[i["code"]] = cnt.get(i["code"], 0) + 1
    pen, reasons = 0, []
    for code, n in cnt.items():
        w, cap = _H_W[code]
        pen += min(n * w, cap)
        reasons.append(f"{_H_LABELS[code]} {n}건")
    laws = cited_laws(r, official=True)
    rules = cited_rules(r)
    mode = ""
    if r.get("noart"):
        # 조 체계가 아닌 문서(헌장·선언문 등) — 점검 대상이 아니므로 점수 없이 목록 끝에 두고 정비 우선순위에서 뺀다
        mode = "noart"
        iss = [{"level": "info", "code": "noart", "no": "", "term": "",
                "msg": "조(제N조) 체계가 아닌 문서(헌장·매뉴얼 등)라 조문 점검에서 뺐습니다."}]
        cnt = {"noart": 1}
    elif not any(not a["deleted"] for a in r["articles"]):
        # 원문에서 조문을 하나도 읽지 못했다 — 점검할 수 없는 내규를 “100점 A”로 보이지 않게 점수를 비우고 따로 알린다
        mode = "noparse"
        iss.append({"level": "warn", "code": "noparse", "no": "", "term": "",
                    "msg": f"원문에서 “제1조(목적)” 형식의 조문을 읽지 못해 점검하지 못했습니다. 원문 파일(표·그림만 있는 문서, 스캔 PDF 등)을 확인하세요."})
        cnt["noparse"] = 1
    by_no = {a["no"]: a for a in r["articles"]}
    detail = []
    for i in iss[:min(n_lint, 30)] + iss[n_lint:]:   # 화면에서 바로 확인하도록 조 제목과 문제 부분 앞뒤 글을 붙인다(중복 등록 안내는 항상 포함)
        a = by_no.get(i["no"]) or {}
        body = a.get("body", "")
        k = body.find(i["term"]) if i.get("term") else -1
        snip = i.get("snip") or (_snip(body, k) if k >= 0 else body[:90] + ("…" if len(body) > 90 else ""))
        detail.append({**i, "art_title": a.get("title", ""), "snip": snip})
    return {"slug": r["slug"], "title": r["title"], "category": r["category"], "revision": r.get("revision", ""),
            "pen": pen, "reasons": reasons, "mode": mode, "counts": cnt, "issues": detail, "laws": laws, "rules": rules,
            "n_articles": len(r["articles"])}


def _health_finish(b: dict, law_info: dict, today: str) -> dict:
    """기본 결과 + 상위법 시행일(law_info)·오늘 날짜 → 화면에 주는 행(점수·등급·사유)."""
    pen, reasons = b["pen"], list(b["reasons"])
    rd = rev_date(b["revision"])
    age = None
    if rd:
        y, mth = int(rd[:4]), int(rd[4:6])
        ty, tm = int(today[:4]), int(today[4:6])
        age = round(((ty - y) * 12 + (tm - mth)) / 12, 1)
        ap = 15 if age >= 5 else 8 if age >= 3 else 4 if age >= 2 else 0
        if ap:
            pen += ap
            reasons.append(f"개정 후 {age:g}년 경과")
    laws, rules = b["laws"], b["rules"]
    stale_laws, unfound = [], []
    lk = {_nk(k): v for k, v in law_info.items()}            # PDF 에서 띄어쓰기가 깨진 이름(「공공기 관의 …」)도 같은 규범으로
    for nm in laws + rules:
        info = law_info.get(nm) or lk.get(_nk(nm))
        info = info if isinstance(info, dict) else {}
        ef = re.sub(r"\D", "", str(info.get("ef") or ""))[:8]
        if info.get("found") is False:
            unfound.append(nm)                               # 법제처에 없는 이름 — 최신성을 못 봤다고 화면에 알린다(조용히 넘기지 않음)
            continue
        if rd and len(ef) == 8 and rd < ef <= today:
            # 「…규정」이라도 법제처에서 법령(대통령령 등)으로 찾았으면 상위법, 훈령·예규·고시 등이면 행정규칙
            stale_laws.append({"law": nm, "ef": ef, "kind": "law" if nm in laws or info.get("kind") == "law" else "rule"})
    upcoming = []                                            # 공포됐지만 아직 시행 전(180일 안) — 미리 개정 준비
    lim = _days_after(today, 180)
    for nm in laws + rules:
        info = law_info.get(nm) or lk.get(_nk(nm))
        nx = info.get("next") if isinstance(info, dict) and isinstance(info.get("next"), dict) else None
        ef = re.sub(r"\D", "", str((nx or {}).get("ef") or ""))[:8]
        if nx and len(ef) == 8 and today < ef <= lim and not (isinstance(info, dict) and info.get("found") is False):
            upcoming.append({"law": nm, "ef": ef, "anc": re.sub(r"\D", "", str(nx.get("anc") or ""))[:8],
                             "type": str(nx.get("type") or "")[:20], "kind": "law" if nm in laws or info.get("kind") == "law" else "rule"})
    upcoming.sort(key=lambda x: x["ef"])
    if stale_laws:
        pen += min(len(stale_laws) * 8, 32)
        nr = sum(1 for x in stale_laws if x["kind"] == "rule")
        reasons.append(f"내규 개정 뒤 시행된 상위법 {len(stale_laws) - nr}건" if not nr else
                       f"내규 개정 뒤 시행된 상위법·행정규칙 {len(stale_laws)}건")
    score = max(0, 100 - pen)
    grade = next(g for g, cut in _H_GRADE if score >= cut)
    if b["mode"] == "noart":
        score, grade, reasons = None, "-", []
    elif b["mode"] == "noparse":
        score, grade = None, "?"
        reasons.insert(0, "조문을 읽지 못함")
    return {"slug": b["slug"], "title": b["title"], "category": b["category"], "revision": b["revision"],
            "rev_date": rd, "age": age, "score": score, "grade": grade, "counts": b["counts"],
            "issues": b["issues"], "laws": laws, "rules": rules, "stale_laws": stale_laws, "unfound": unfound, "upcoming": upcoming, "reasons": reasons,
            "n_articles": b["n_articles"]}


def health_row(r: dict, law_info: dict, today: str) -> dict:
    return _health_finish(_health_base(r), law_info, today)


def _health_compute(regs: list, osig: str) -> list:
    """내규 전체의 기본 결과. 조문 점검은 내규 내용·내규 목록(이름·조 번호)·기관 프로필이 그대로인 내규는 지난 결과를 쓴다."""
    corpus = _sha([[r["title"], [(a["no"], a["deleted"]) for a in r["articles"]]] for r in regs])
    old, new, out = dict(_H_LINT), {}, []
    mism, dups = conflicts()["mismatch"], dup_regs()
    for r in regs:
        k = (r["slug"], _sha([r["title"], r["articles"], r["addenda"], r["appendix"], bool(r.get("noart"))]), corpus, osig)
        lint = old.get(k)
        if lint is None:
            lint = _health_lint(r)
        new[k] = lint
        out.append(_health_base(r, lint, mism, dups))
    _H_LINT.clear()
    _H_LINT.update(new)                                      # 지금 목록의 것만 남긴다
    return out


def _health_bases_once(regs: list) -> list:
    """공유 캐시 없이(이 요청만) — 내규 전체에 걸친 계산(같은 문장 다른 수치·중복 등록)은 한 번만."""
    mism, dups = conflicts()["mismatch"], dup_regs()
    return [_health_base(r, None, mism, dups) for r in regs]


def _health_fp(osig: str):
    """기관 모드에서 남겨 둔 결과를 찾는 열쇠 — 코드·기관 프로필·매니페스트·내규 원문 내용의 지문.
    같은 인스턴스에서는 파일 상태(수정 시각·크기)가 그대로면 다시 읽지 않는다. 매니페스트가 없으면 None."""
    man_p = reg_chunks.MANIFEST
    try:
        with open(man_p, "rb") as f:
            man_b = f.read()
        man = json.loads(man_b.decode("utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(man, list):
        return None
    paths = []
    for m in man:
        slug = m.get("slug") if isinstance(m, dict) else None
        if not slug:
            continue
        base = os.path.join(reg_chunks.REG_DIR, slug)
        p = os.path.join(base, "text.txt")
        paths.append(p if os.path.exists(p) else os.path.join(base, "index.html"))
    stat = [man_p, len(man_b), hashlib.sha1(man_b).hexdigest(), osig]
    for p in paths:
        try:
            s = os.stat(p)
            stat.append((p, s.st_mtime_ns, s.st_size))
        except OSError:
            stat.append((p, None))
    memo = dict(_H_FP)
    if memo.get("stat") == stat:
        return memo["fp"]
    h = hashlib.sha1()
    for part in (_h_code_sig(), osig, man_b):
        h.update(part if isinstance(part, bytes) else part.encode("utf-8"))
        h.update(b"\0")
    for p in paths:
        try:
            with open(p, "rb") as f:
                h.update(f.read())
        except OSError:
            h.update(b"-")
        h.update(b"\0")
    fp = h.hexdigest()
    _H_FP.update({"stat": stat, "fp": fp})
    return fp


def _health_bases():
    """(열쇠, 내규별 기본 결과). 열쇠가 None 이면 공유 캐시를 쓰지 않은 것(이 요청만의 결과)."""
    if not _h_ctx_ok():
        return None, _health_bases_once(all_regs())
    osig = _h_org_sig()
    store = _HEALTH_STORE
    if store:                                                # 기관 모드 — 파일 지문으로 찾고, 없으면 기관 폴더·KV 에 남긴 것
        fp = _health_fp(osig)
        if fp:
            snap = dict(_H_BASE)
            if snap.get("fp") == fp and snap.get("v") is not None:
                return ("fp", fp), snap["v"]
            try:
                rows = store["load"](fp)
            except Exception as e:                           # noqa: BLE001 — 저장소를 못 읽으면 새로 계산
                print(f"[health] 저장된 결과 읽기 실패: {type(e).__name__}")
                rows = None
            if not isinstance(rows, list):
                rows = _health_compute(all_regs(), osig)    # 지문을 먼저 떴으므로 계산 결과는 그 지문의 파일보다 옛것이 아니다
                try:
                    store["save"](fp, rows)
                except Exception as e:                       # noqa: BLE001
                    print(f"[health] 결과 저장 실패: {type(e).__name__}")
            _H_BASE.update({"key": None, "fp": fp, "v": rows})
            return ("fp", fp), rows
    regs = all_regs()
    rk = _regs_key(regs)
    if rk is None:
        return None, _health_bases_once(regs)
    key = (rk, osig)
    hit, v = _cache_get(_H_BASE, key)
    if hit and v is not None:
        return key, v
    v = _health_compute(regs, osig)
    _H_BASE.update({"key": key, "fp": None, "v": v})
    return key, v


def health_precompute() -> bool:
    """기관 내규 준비가 끝났을 때(naegyu_orgs.prepare) — 기본 결과를 만들어 기관 폴더·KV 에 남긴다(이미 있으면 읽기만)."""
    if not _HEALTH_STORE:
        return False
    return _health_bases()[0] is not None


def health_report(law_info: dict, today: str) -> dict:
    """전체 내규 건강검진 응답(같은 내규·같은 law_info·같은 날이면 지난 응답을 그대로)."""
    bkey, bases = _health_bases()
    rkey = (bkey, _sha(law_info), today) if bkey is not None else None
    hit, v = _cache_get(_H_RESP, rkey)
    if hit and v is not None:
        return v
    rows = [_health_finish(b, law_info, today) for b in bases]
    rows.sort(key=lambda x: (1000 if x["grade"] == "-" else -1 if x["score"] is None else x["score"], -(x["age"] or 0)))   # 읽지 못한 내규는 맨 앞, 조 체계가 아닌 문서는 맨 끝
    scored = [x for x in rows if x["score"] is not None]
    grades = {g: sum(1 for x in rows if x["grade"] == g) for g in "ABCDE"}
    grades["-"] = sum(1 for x in rows if x["grade"] == "-")
    grades["?"] = len(rows) - len(scored) - grades["-"]
    all_laws = sorted({nm for x in rows for nm in x["laws"]})
    spell = {}                                               # 같은 규범의 여러 표기 중 가장 많이 쓴(같으면 띄어쓰기가 덜 깨진) 것 하나로 조회
    for x in rows:
        for nm in x["rules"]:
            spell.setdefault(_nk(nm), {}).setdefault(nm, 0)
            spell[_nk(nm)][nm] += 1
    all_rules = sorted(max(v, key=lambda t: (v[t], -t.count(" "))) for v in spell.values())
    n = len(scored) or 1
    v = {"success": True, "today": today, "count": len(rows), "unread": grades["?"], "noart": grades["-"],
                    "scoring_rules": {"weights": _H_W, "grades": _H_GRADE,
                              "age": "2년 -4 · 3년 -8 · 5년 이상 -15", "law": "상위법·행정규칙 건당 -8(최대 -32)"},
                    "avg": round(sum(x["score"] for x in scored) / n, 1), "grades": grades,
                    "unfound": sorted({nm for x in rows for nm in x["unfound"]}),
                    "with_errors": sum(1 for x in rows if x["counts"].get("ref") or x["counts"].get("xref") or x["counts"].get("dup") or x["counts"].get("order")),
                    "with_issues": sum(1 for x in rows if x["reasons"]),
                    "issue_total": sum(sum(x["counts"].values()) for x in rows),
                    "stale_regs": sum(1 for x in rows if x["stale_laws"]),
                    "old_regs": sum(1 for x in rows if (x["age"] or 0) >= 3),
                    "laws": all_laws, "rules": all_rules, "law_checked": len(law_info), "upcoming": upcoming_laws(rows), "rows": rows}
    _cache_put(_H_RESP, rkey, v=v)
    return v


@bp.route("/api/regagent/health", methods=["GET", "POST"])
def ra_health():
    """전체 내규 건강검진. POST {law_info:{법령명:{ef:YYYYMMDD}}} 를 주면 상위법 최신성까지 반영."""
    b = _body()
    law_info = b.get("law_info") if isinstance(b.get("law_info"), dict) else {}
    return jsonify(health_report(law_info, _kst_today()))


def _days_after(ymd: str, n: int) -> str:
    import datetime as _dt
    return (_dt.datetime.strptime(ymd, "%Y%m%d") + _dt.timedelta(days=n)).strftime("%Y%m%d")


def upcoming_laws(rows: list) -> list:
    """곧 시행되는 상위법·행정규칙 → 인용하는 내규 목록. 시행일이 가까운 순."""
    by = {}
    for r in rows:
        for u in r.get("upcoming") or []:
            x = by.setdefault(u["law"], {**u, "regs": []})
            x["regs"].append({"slug": r["slug"], "title": r["title"], "revision": r.get("revision", "")})
    return sorted(by.values(), key=lambda x: (x["ef"], x["law"]))


_LAW_FRESH: dict = {}


def _redact_oc(e) -> str:
    """오류 문구의 요청 주소(…?OC=아이디&…)에서 법제처 아이디(LAW_OC)를 지운다."""
    s = re.sub(r"(?i)\bOC=[^&\s'\"]*", "OC=***", str(e))
    oc = os.environ.get("LAW_OC", "").strip()
    return s.replace(oc, "***") if oc else s


def law_fresh_one(nm: str, look_law, look_rule) -> dict:
    """규범 하나의 현행 시행일·다음 판(공포됐지만 시행 전) — 건강검진과 상위법 감시가 함께 쓴다."""
    try:
        is_law = bool(_LAW_NAME_OK.search(nm))
        v = (look_law if is_law else (look_rule or look_law))(nm) or {}
        if v.get("error"):
            return {"error": _redact_oc(v["error"])[:120]}
        nx = v.get("next") if isinstance(v.get("next"), dict) else None
        return {"ef": v.get("ef", ""), "status": v.get("status", ""), "name": v.get("name", ""),
                "kind": "law" if is_law or v.get("kind") == "law" else "admrul",
                "found": bool(v.get("mst") or v.get("id")) and v.get("rank", 99) <= 1,
                **({"next": {k: str(nx.get(k) or "")[:40] for k in ("ef", "anc", "type")}} if nx else {})}
    except Exception as e:
        return {"error": _redact_oc(e)[:120]}


# ── 상위법 개정 감시: 지난번 확인과 견줘 “새로 공포된 개정”·“새로 시행된 개정”을 찾고 인용 내규를 붙인다 ──
def law_cite_index() -> dict:
    """인용하는 상위 규범명 → 그 규범을 인용하는 내규 [{slug, title}] (건강검진과 같은 이름 기준)."""
    idx: dict = {}
    for r in all_regs():
        for nm in cited_laws(r, official=True) + cited_rules(r):
            lst = idx.setdefault(nm, [])
            if not any(x["slug"] == r["slug"] for x in lst):
                lst.append({"slug": r["slug"], "title": r["title"]})
    return idx


def _watch_ent(v) -> dict:
    nx = v.get("next") if isinstance(v.get("next"), dict) else None
    return {"ef": str(v.get("ef") or "")[:8], "next": ({k: str(nx.get(k) or "")[:40] for k in ("ef", "anc", "type")} if nx and nx.get("ef") else None)}


def law_watch_diff(prev, cur: dict, idx: dict = None) -> dict:
    """prev·cur: {규범명: {ef, next:{ef,anc,type}|None}}. 처음(prev 없음)은 기준만 남기고 알림은 없다.
    → {first, changes:[{law, kind:'promulgated'|'enforced', ef, anc, type, prev_ef, regs}], snapshot}"""
    cur = {str(k)[:120]: _watch_ent(v) for k, v in (cur or {}).items() if isinstance(v, dict) and not v.get("error") and v.get("ef")}
    prev = {str(k): _watch_ent(v) for k, v in prev.items() if isinstance(v, dict)} if isinstance(prev, dict) else {}
    snap = dict(prev)
    snap.update(cur)                                  # 이번에 못 본 규범은 지난 기준을 그대로 둔다(다음에 “새 개정”으로 오인하지 않게)
    if not prev:
        return {"first": True, "changes": [], "snapshot": snap}
    changes = []
    for nm, c in cur.items():
        p = prev.get(nm)
        if not p:                                     # 새로 인용하기 시작한 규범 — 기준만 잡는다
            continue
        nx, pnx = c["next"], p["next"]
        if nx and (not pnx or (pnx["ef"], pnx["anc"]) != (nx["ef"], nx["anc"])):
            changes.append({"law": nm, "kind": "promulgated", "ef": nx["ef"], "anc": nx["anc"], "type": nx["type"], "prev_ef": c["ef"]})
        if p["ef"] and c["ef"] > p["ef"]:           # 새 개정 공포와 앞 개정 시행이 한꺼번에 와도 둘 다 알린다
            changes.append({"law": nm, "kind": "enforced", "ef": c["ef"], "anc": (pnx or {}).get("anc", ""), "type": (pnx or {}).get("type", ""), "prev_ef": p["ef"]})
    if changes:
        idx = law_cite_index() if idx is None else idx
        lk = {_nk(k): v for k, v in idx.items()}
        for ch in changes:
            ch["regs"] = idx.get(ch["law"]) or lk.get(_nk(ch["law"])) or []
    changes.sort(key=lambda x: (x["kind"] != "promulgated", x["ef"], x["law"]))
    return {"first": False, "changes": changes, "snapshot": snap}


@bp.route("/api/regagent/watch/diff", methods=["POST"])
def ra_watch_diff():
    """상위법 감시 — body {prev, cur}(화면이 건강검진에서 확인한 시행일) → 지난 확인 이후 바뀐 것과 새 기준."""
    b = _body()
    cur = b.get("cur") if isinstance(b.get("cur"), dict) else {}
    if len(cur) > 1000:
        return jsonify({"success": False, "error": "규범이 너무 많습니다(1000건 이내)."}), 400
    prev = b.get("prev") if isinstance(b.get("prev"), dict) else None
    if prev is not None and len(prev) > 2000:
        prev = None
    return jsonify({"success": True, **law_watch_diff(prev, cur)})


@bp.route("/api/regagent/health/laws", methods=["POST"])
def ra_health_laws():
    """상위법 최신 시행일 조회(법제처). body {names:[...]} — 서버리스 시간 제한에 맞춰 한 번에 최대 12건.
    법률·시행령·시행규칙은 법령에서, 그 밖의 「…규정」·「…지침」·「…고시」는 법령(대통령령 등) → 행정규칙 순으로 찾는다."""
    b = _body()
    names = [str(x).strip() for x in (b.get("names") or []) if str(x).strip()][:12]
    look_law = _CTX.get("law_info")
    if not look_law:
        return jsonify({"success": False, "error": "법령 조회를 사용할 수 없습니다."}), 503
    fb = _CTX.get("law_fallback")
    if not law_ready() and not (fb and fb()):                # 아이디가 없어도 법제처 공식 MCP 로 법령은 찾는다
        return jsonify({"success": False, "error": LAW_OC_MISSING, "law_oc_missing": True}), 503
    look_rule = _CTX.get("rule_info") or look_law
    out = {}
    todo = []
    for nm in names:
        c = _LAW_FRESH.get(nm)
        if c and time.time() - c["at"] < 6 * 3600:
            out[nm] = c["v"]
        else:
            todo.append(nm)
    if todo:
        import concurrent.futures as cf

        def one(nm):
            return nm, law_fresh_one(nm, look_law, look_rule)
        # 서버리스 시간 제한 안에서 끝내도록 전체 대기 시간을 제한한다(늦은 건은 실패로 돌려 다시 시도하게 함)
        ex = cf.ThreadPoolExecutor(max_workers=6)
        futs = {ex.submit(one, nm): nm for nm in todo}
        done, pending = cf.wait(futs, timeout=float(os.environ.get("LAW_LOOKUP_BUDGET", "15")))
        for f in done:
            nm, v = f.result()
            out[nm] = v
            if "error" not in v:
                _LAW_FRESH[nm] = {"at": time.time(), "v": v}
        for f in pending:
            out[futs[f]] = {"error": "법제처 응답 지연"}
        ex.shutdown(wait=False, cancel_futures=True)
    return jsonify({"success": True, "laws": out,
                    "failed": sum(1 for v in out.values() if v.get("error"))})


# ══════════════════════════════════════════════════════════════════════════
# 11-1. 공문서 표기 점검(행정업무운영편람) — 이유서·사전예고문·공고·의견서 등 문서 글
# ══════════════════════════════════════════════════════════════════════════
@bp.route("/api/regagent/notation", methods=["POST"])
def ra_notation():
    """body: {texts:{문서키: 글}, kind:"doc"|"law", kinds:{문서키: "law"}} → {results:{문서키: [발견]}}
    kind: doc(이유서·공고처럼 붙임·끝이 있는 문서, 기본) · law(조문 — 붙임·끝 규칙 제외)"""
    b = _body()
    texts = b.get("texts") if isinstance(b.get("texts"), dict) else {}
    kinds = b.get("kinds") if isinstance(b.get("kinds"), dict) else {}
    dflt = "law" if b.get("kind") == "law" else "doc"
    if not texts:
        return jsonify({"success": False, "error": "점검할 글이 없습니다."}), 400
    results = {}
    for k, v in list(texts.items())[:12]:
        if isinstance(v, str):
            kind = "law" if kinds.get(k) == "law" else ("doc" if kinds.get(k) == "doc" else dflt)
            results[str(k)[:40]] = notation.check(v[:300_000], kind)
    return jsonify({"success": True, "results": results})


# ══════════════════════════════════════════════════════════════════════════
# 11-2. 인용 관계망 — 어떤 내규가 어떤 내규를 「내규명」으로 인용하는지(개정·폐지 영향 범위)
# ══════════════════════════════════════════════════════════════════════════
_GRAPH_CACHE = {"key": None, "v": None}


def _reg_text(r: dict) -> str:
    """본칙 조문만(부칙은 당시 명칭을 그대로 둬야 하는 연혁이라 제외)."""
    return "\n".join(a.get("body", "") for a in r["articles"] if not a.get("deleted"))


# ── 준용 관계: “…은 「상법」 제391조를 준용한다” → 이 내규가 다른 법령·내규(또는 자기 조문)를 준용 ──
_JUN_SENT = re.compile(r"[^.。\n]*준용한다")
_ART_AFTER = re.compile(r"\s*(?:\([^)]{0,30}\)\s*)?(제\s*\d+\s*조(?:\s*의\s*\d+)?(?:\s*제\s*\d+\s*항)?(?:\s*(?:부터|및|·|,)\s*제\s*\d+\s*조(?:\s*의\s*\d+)?(?:\s*까지)?)*)")
_JUN_CACHE = {"key": None, "v": None}


def jun_relations(r: dict, regnames: dict = None) -> list:
    """한 내규의 준용 조문 → [{no, title, text, targets:[{name, kind:law|reg|self|other, arts}]}]"""
    regnames = regnames if regnames is not None else _reg_names()
    out = []
    for a in r["articles"]:
        if a["deleted"] or "준용" not in a["body"]:
            continue
        for sm in _JUN_SENT.finditer(a["body"]):
            sent = sm.group(0).strip()
            seg = sent[:sent.rfind("준용")]
            cut = list(re.finditer(r"(?:따라|따른|따르며|따르고|의하여|의한)(?=[\s,])", seg))
            if cut:                                   # “「민원처리법」 제19조에 따라 …, 「X」를 준용” → 준용 대상은 마지막 절에만
                seg = seg[cut[-1].end():]
            if re.search(r"이\s*(?:규칙|규정|지침|세칙|요령|기준|정관)\s*(?:을|를)?\s*(?:각각\s*)?$", seg):
                continue                              # “… 사항은 이 규칙을 준용한다” — 다른 법령을 준용하는 게 아니다
            tg, last = [], None

            def push(name, kind, arts):
                arts = re.sub(r"\s+", "", arts or "")
                for t in tg:
                    if t["name"] == name:
                        if arts and arts not in t["arts"]:
                            t["arts"].append(arts)
                        return
                tg.append({"name": name, "kind": kind, "arts": [arts] if arts else []})
            spans = []
            for m in _QUOTED_NAME.finditer(seg):
                nm = re.sub(r"법\s+률$", "법률", re.sub(r"\s+", " ", m.group(1)).strip())
                ma = _ART_AFTER.match(seg[m.end():m.end() + 80])
                k = _nk(nm)
                kind = "reg" if k in regnames else "law" if _LAW_NAME_OK.search(nm) else "other"
                if kind == "law":
                    nm = _law_aliases(nm)[-1]         # 약칭(공운법)은 정식 명칭으로
                push(regnames.get(k, nm), kind, ma.group(1) if ma else "")
                last = (regnames.get(k, nm), kind)
                spans.append((m.start(), m.end() + (ma.end() if ma else 0)))
            for m in re.finditer(r"(?:동법|같은\s*법)\s*(제\s*\d+\s*조(?:\s*의\s*\d+)?)", seg):
                if last:
                    push(last[0], last[1], m.group(1))
                spans.append((m.start(), m.end()))
            bare = re.sub(r"「[^」]*」", " ", seg)           # 낫표 안 이름은 위에서 처리했다
            for k, t in regnames.items():          # 낫표 없이 쓴 우리 내규명(“임원추천위원회 운영규정을 준용”)
                if len(k) < 4 or any(x["name"] == t for x in tg) or _nk(t) == _nk(r["title"]):
                    continue
                if re.search(r"(?<![가-힣])" + r"\s*".join(map(re.escape, k)) + r"(?![가-힣]*(?:시행세칙|세칙))(?=\s*(?:제|을|를|의|과|와|및|·|,|\s|$))", bare):
                    push(t, "reg", "")
            if re.search(r"(?<![가-힣」])정관\s*제\s*\d+", seg):
                own = next((t for k, t in regnames.items() if t.endswith("정관")), "정관")
                for m in re.finditer(r"(?<![가-힣」])정관\s*(제\s*\d+\s*조(?:\s*의\s*\d+)?)", seg):
                    push(own, "reg", m.group(1))
                    spans.append((m.start(), m.end()))
            rest = seg
            for s0, e0 in sorted(spans, reverse=True):
                rest = rest[:s0] + " " * (e0 - s0) + rest[e0:]
            for m in re.finditer(r"(?<![가-힣」\d])(제\s*\d+\s*조(?:\s*의\s*\d+)?(?:\s*제\s*\d+\s*항)?)", rest):
                pre = rest[max(0, m.start() - 6):m.start()]
                if re.match(r"\s*\d*\s*\(", rest[m.end():m.end() + 4]) and m.start() < 3:
                    continue                          # 본문 앞에 붙은 조 머리(“제4조2(…)”)
                if (re.search(r"이\s*(?:규칙|규정|지침|세칙|요령|기준)\s*$", pre)
                        or not re.search(r"[가-힣]법\s*$|령\s*$|칙\s*$|(?:규정|지침|요령|기준)\s*$", pre)):
                    push(r["title"], "self", m.group(1))
            if not tg:
                m = re.search(r"([가-힣A-Za-z·]{2,30}(?:법|법령|법률|기준|규정))\s*(?:등\s*)?(?:을|를)\s*(?:각각\s*)?준용", sent[:sent.rfind("준용") + 2])
                if m and m.start(1) >= len(sent[:sent.rfind("준용")]) - len(seg) and not re.match(r"(?:관련|관계|해당|위|이|그)", m.group(1)):
                    nm, w = m.group(1), re.search(r"([가-힣]{2,10})\s+$", sent[:m.start(1)])
                    if w and w.group(1)[-1] not in "은는이가을를에의도와과로서며고면":
                        nm = w.group(1) + " " + nm           # “강사수당 지급기준” — 앞 낱말까지 이름으로
                    push(nm, "other", "")
            if tg:
                out.append({"no": a["no"], "title": a["title"], "text": sent[-220:], "targets": tg})
    return out


def jun_index() -> dict:
    """전체 내규 준용 관계 캐시: {slug: [준용 조문…]}, 피준용 {대상 이름: [(slug, title, no, arts)]}"""
    regs = all_regs()
    rk = _regs_key(regs)
    hit, v = _cache_get(_JUN_CACHE, rk)
    if hit:
        return v
    names = _reg_names()
    by, inv = {}, {}
    for r in regs:
        rel = jun_relations(r, names)
        by[r["slug"]] = rel
        for j in rel:
            for t in j["targets"]:
                if t["kind"] == "self":
                    continue
                inv.setdefault(_nk(t["name"]), []).append({"slug": r["slug"], "reg": r["title"], "no": j["no"],
                                                          "title": j["title"], "arts": t["arts"], "text": j["text"]})
    v = {"by": by, "inv": inv}
    _cache_put(_JUN_CACHE, rk, v=v)
    return v


def law_users(law: str) -> dict:
    """이 법령을 준용·인용하는 우리 내규. {jun:[...], cite:[{slug, reg, n}]}"""
    names = _law_aliases(re.sub(r"\s*(시행령|시행규칙)$", "", law.strip()))
    suffix = re.search(r"\s*(시행령|시행규칙)$", law.strip())
    keys = {_nk(n + (suffix.group(0) if suffix else "")) for n in names}
    ji = jun_index()
    jun = [x for k in keys for x in ji["inv"].get(k, [])]
    cite = []
    for r in all_regs():
        n = sum(1 for nm in cited_laws(r) if _nk(nm) in keys)
        if n:
            cite.append({"slug": r["slug"], "reg": r["title"], "category": r["category"]})
    return {"jun": jun, "cite": cite}


@bp.route("/api/regagent/law-users")
def ra_law_users():
    law = re.sub(r"[「」]", "", request.args.get("law", "")).strip()
    if len(law) < 2:
        return jsonify({"success": False, "error": "법령명을 입력하세요."}), 400
    return jsonify({"success": True, "law": law, **law_users(law)})


@bp.route("/api/regagent/relations")
def ra_relations():
    """한 내규의 관계: 인용하는/인용받는 내규, 인용 법령, 준용하는 법령·내규, 이 내규를 준용하는 내규."""
    r = find_reg(request.args.get("slug", ""), request.args.get("reg", ""))
    if not r:
        return jsonify({"success": False, "error": "내규를 찾을 수 없습니다."}), 404
    g = citation_graph()
    idx = {n["slug"]: i for i, n in enumerate(g["nodes"])}
    me = idx.get(r["slug"])
    node = lambda i: {"slug": g["nodes"][i]["slug"], "title": g["nodes"][i]["title"], "category": g["nodes"][i]["category"]}
    cites = [dict(node(e["t"]), n=e["n"]) for e in g["edges"] if e["s"] == me]
    cited_by = [dict(node(e["s"]), n=e["n"]) for e in g["edges"] if e["t"] == me]
    ji = jun_index()
    laws = {}
    for nm in cited_laws(r):
        cnt = sum(len(re.findall(r"「\s*" + r"\s*".join(map(re.escape, nm.replace(" ", ""))) + r"\s*」", a["body"]))
                  for a in r["articles"] if not a["deleted"])
        full = _law_aliases(nm)[-1]                    # 약칭(공운법)과 정식 명칭은 한 줄로
        x = laws.setdefault(full, {"name": full, "count": 0,
                                   "jun": any(t["name"] == full for j in ji["by"].get(r["slug"], []) for t in j["targets"])})
        x["count"] += cnt
    laws = list(laws.values())
    laws.sort(key=lambda x: (-x["jun"], -x["count"]))
    return jsonify({"success": True, "slug": r["slug"], "title": r["title"],
                    "cites": sorted(cites, key=lambda x: -x["n"]), "cited_by": sorted(cited_by, key=lambda x: -x["n"]),
                    "laws": laws, "jun": ji["by"].get(r["slug"], []), "jun_by": ji["inv"].get(_nk(r["title"]), []),
                    "broken": [b for b in g["broken"] if b["from"] == r["slug"]]})


def citation_graph() -> dict:
    """노드=내규, 간선=A가 B를 「B」로 인용(인용 횟수). 현행 목록에 없는 내규명 인용은 broken."""
    regs = all_regs()
    key = _regs_key(regs)
    hit, v = _cache_get(_GRAPH_CACHE, key)
    if hit:
        return v
    idx = {_nk(r["title"]): i for i, r in enumerate(regs)}
    names = list(idx)
    own = [t for t in [ORG["org_short"], ORG["org_name"]] if t] + [o for o, _ in _stale_terms() + _stale_words()]
    edges, broken, memo = {}, {}, {}
    alts = sorted({r["title"] for r in regs if len(_nk(r["title"])) >= 3}, key=lambda x: -len(x))
    title_re = re.compile(r"(?<![가-힣「])(?:" + "|".join(re.escape(x).replace(r"\ ", r"\s*") for x in alts) + r")"
                          r"(?![가-힣」])(?!\s*(?:시행세칙|시행규칙|운영세칙|세칙))(?=\s*제\s*\d+\s*조)") if alts else re.compile(r"(?!x)x")

    def resolve(nm):
        """「nm」 → (내규 번호|None, 옛 명칭 여부, 비슷한 현행 내규명)"""
        if nm in memo:
            return memo[nm]
        k = _nk(nm)
        ko = _reg_key(nm, idx)
        ko = ko if ko in idx else None
        if k in idx:
            res = (idx[k], False, "")
        elif ko:                               # 「한국임업진흥원 일상감사 실시지침」처럼 기관명을 앞에 붙인 우리 내규
            res = (idx[ko], False, "")
        else:
            cur = nm
            for old, new in _stale_terms():
                cur = cur.replace(old, new)
            kc = _nk(cur)
            if kc != k and kc in idx:
                res = (idx[kc], True, regs[idx[kc]]["title"])
            elif ("법" in nm or nm.endswith(("령", "조례")) or not nm.endswith(_REG_SUFFIX)
                  or re.sub(r"^(?:" + "|".join(re.escape(t) for t in own[:2]) + r")\s*", "", nm) == "정관"):
                res = (None, False, None)
            else:
                near = difflib.get_close_matches(k, names, n=1, cutoff=0.8)
                ext = not near and not any(t in nm for t in own)       # 정부 규정 등 외부 규범
                res = (None, False, None if ext else (regs[idx[near[0]]]["title"] if near else ""))
        memo[nm] = res
        return res

    for i, r in enumerate(regs):
        txt = _reg_text(r)
        for m in _QUOTED_NAME.finditer(txt):
            nm = re.sub(r"\s*\n\s*", "", m.group(1)).strip()     # PDF 줄바꿈으로 갈린 이름(“일상감\n사”)
            nm = re.sub(r"\s+", " ", nm)
            # 「보안업무규정」(대통령령)·「…규정」(이하 “영”이라 한다)처럼 국가 법령으로 밝힌 인용은 외부 규범
            # — 다만 우리 내규(「감사규정」(이하 “규정”이라 한다))는 인용으로 센다
            if re.match(r"\s*\(\s*(?:대통령령|총리령|[가-힣]+부령|이하\s*[“\"‘']?(?:영|시행령|규정)[”\"’']?)", txt[m.end():m.end() + 24]) \
                    and _nk(nm) not in idx:
                continue
            if re.sub(r"\s+", "", nm) in _EXTERNAL_REGS:
                continue
            j, stale, near = resolve(nm)
            if near and _nk(near) == _nk(r["title"]):
                near = None                    # 자기 자신과 비슷한 이름은 상위 법령을 인용한 것으로 본다
            if j is not None and j != i:
                edges[(i, j)] = edges.get((i, j), 0) + 1
            if (j is None and near is not None) or stale:
                b = broken.setdefault((i, nm), {"from": r["slug"], "from_title": r["title"], "name": nm, "count": 0,
                                                "near": near or "", "kind": "stale" if stale else "missing"})
                b["count"] += 1
        # 낫표 없이 쓴 내규명 + 제N조(“감사규정 제23조”)와 하위 내규의 별칭 인용(“규정 제32조” = 「인사규정」) — 파급 범위에서 빠지지 않게
        for m in title_re.finditer(txt):
            if _GOV_PREFIX.search(txt[max(0, m.start() - 14):m.start()]):
                continue                       # 「공기업·준정부기관 계약사무규칙」 같은 정부 규범의 꼬리
            j = idx.get(_nk(m.group(0)))
            if j is not None and j != i:
                edges[(i, j)] = edges.get((i, j), 0) + 1
        for parent, _no, _raw, _pos in alias_refs(txt, _reg_aliases(r["title"], [a["body"] for a in r["articles"]])):
            j = idx.get(_nk(parent))
            if j is not None and j != i:
                edges[(i, j)] = edges.get((i, j), 0) + 1
    indeg, outdeg = [0] * len(regs), [0] * len(regs)
    for (a, b), n in edges.items():
        outdeg[a] += 1
        indeg[b] += 1
    nodes = [{"slug": r["slug"], "title": r["title"], "category": r.get("category", ""), "revision": r.get("revision", ""),
              "in": indeg[i], "out": outdeg[i]} for i, r in enumerate(regs)]
    v = {"nodes": nodes, "edges": [{"s": a, "t": b, "n": n} for (a, b), n in sorted(edges.items())],
         "broken": sorted(broken.values(), key=lambda x: (-x["count"], x["from_title"])),
         "stats": {"regs": len(regs), "edges": len(edges), "linked": sum(1 for i in range(len(regs)) if indeg[i] or outdeg[i]),
                   "isolated": sum(1 for i in range(len(regs)) if not indeg[i] and not outdeg[i]),
                   "broken": len(broken)}}
    _cache_put(_GRAPH_CACHE, key, v=v)
    return v


# ══════════════════════════════════════════════════════════════════════════
# 조문 연혁 — 업로드로 바뀐 판(되돌리기 보관본·git 이력·GitHub 커밋)을 모아 조문별 변경을 보여 준다
# ══════════════════════════════════════════════════════════════════════════
_HIST_CACHE: dict = {}
_HIST_TTL = 600


def _hist_backups(slug: str) -> list:
    """업로드 화면이 개정본으로 덮기 전에 남긴 보관본(regulations/.backup/<slug>__YYYYmmdd-HHMMSS-…)."""
    base = os.path.join(reg_chunks.REG_DIR, ".backup")
    out = []
    if not os.path.isdir(base):
        return out
    for name in sorted(os.listdir(base), reverse=True):
        m = re.fullmatch(re.escape(slug) + r"__(\d{8})-(\d{6})(?:-\d+)?", name)
        p = os.path.join(base, name, "text.txt")
        if m and os.path.exists(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                d = m.group(1)
                out.append({"date": f"{d[:4]}-{d[4:6]}-{d[6:]}", "label": "개정 전 보관본", "text": f.read(), "src": "backup"})
    return out[:20]


def _hist_git(slug: str) -> list:
    """로컬 저장소 git 이력(개발·자체 서버). 얕은 복제면 있는 만큼만."""
    import shutil
    import subprocess
    root = os.path.dirname(os.path.abspath(__file__))
    if not os.path.isdir(os.path.join(root, ".git")) or not shutil.which("git"):
        return []
    path = os.path.relpath(os.path.join(reg_chunks.REG_DIR, slug, "text.txt"), root)
    if path.startswith(".."):                                  # 기관 모드 폴더는 저장소 밖 — 저장소 이력이 섞이면 안 된다
        return []
    try:
        log = subprocess.run(["git", "log", "-n", "20", "--format=%H%x09%cs%x09%s", "--", path], cwd=root,
                             capture_output=True, text=True, timeout=5).stdout
        out = []
        for line in log.splitlines():
            sha, date, subj = (line.split("\t") + ["", ""])[:3]
            t = subprocess.run(["git", "show", f"{sha}:{path}"], cwd=root, capture_output=True, text=True, timeout=5)
            if t.returncode == 0:
                out.append({"date": date, "label": subj[:80], "text": t.stdout, "src": "git"})
        return out
    except Exception as e:                                     # git 이 없거나 느리면 다른 출처만 쓴다
        print(f"[hist] git 이력 실패({slug}): {e}")
        return []


def _gh_mod():
    """GitHub 설정(GITHUB_TOKEN·GITHUB_REPO)이 있으면 그 도우미를 가진 내규똑똑 서버 모듈을, 없으면 None.
    이미 올라온 모듈만 쓴다 — 에이전트만 돌릴 때 웹 앱 전체를 불러오지 않는다."""
    import sys
    m = sys.modules.get("naegyu_server")
    try:
        return m if m is not None and callable(getattr(m, "_gh", None)) and m._gh_enabled() else None
    except Exception:
        return None


def _org_scope() -> str:
    """기관 선택 모드면 그 기관 코드, 저장소(번들) 기관이면 ""."""
    import sys
    m = sys.modules.get("naegyu_server")
    bundled = _HEALTH_STORE is None and (m is None or not callable(getattr(m, "_is_bundled", None)) or m._is_bundled())
    if bundled:
        return ""
    oid = os.path.basename(os.path.dirname(os.path.abspath(reg_chunks.REG_DIR)))
    return oid if re.fullmatch(r"[A-Za-z0-9_-]{1,40}", oid or "") else "org"


def _hist_github(slug: str) -> list:
    """읽기 전용 배포(Vercel): GITHUB_TOKEN·GITHUB_REPO 가 있으면 GitHub 커밋 이력에서 판을 받는다.
    저장소에 든 내규(번들 기관)만 — 기관 선택 모드의 같은 이름 내규에 저장소 이력이 섞이지 않게 한다.
    text.txt 이력이 없으면 index.html 이력을 평문으로 바꿔 쓴다."""
    if _org_scope():
        return []
    gh = _gh_mod()
    if not gh:
        return []
    try:
        for name, conv in (("text.txt", None), ("index.html", reg_chunks.html_to_text)):
            path = f"regulations/{slug}/{name}"
            cs = gh._gh("GET", "/commits", params={"path": path, "sha": gh.GITHUB_BRANCH, "per_page": 12})
            cs = [c for c in cs if isinstance(c, dict)] if isinstance(cs, list) else []
            if not cs:
                continue
            out = []
            for c in cs:
                raw = gh._gh_file(path, c.get("sha", ""))
                if raw is None:
                    continue
                txt = raw.decode("utf-8", "replace")
                cm = c.get("commit") or {}
                out.append({"date": str(((cm.get("committer") or {}).get("date") or ""))[:10],
                            "label": str(cm.get("message") or "").split("\n")[0][:80],
                            "text": conv(txt) if conv else txt, "src": "github"})
            return out
        return []
    except Exception as e:
        print(f"[hist] GitHub 이력 실패({slug}): {e}")
        return []


def reg_versions(slug: str) -> list:
    """현행을 뺀 과거 판 [{date, label, text, src}] — 최근 판부터. 같은 본문은 한 번만."""
    cur = re.sub(r"\s+", "", _reg_raw_text(slug))
    c = _HIST_CACHE.get(slug)
    if c and c.get("cur") == hash(cur) and time.time() - c["at"] < _HIST_TTL:      # 그사이 개정됐으면 다시 읽는다
        return c["v"]
    seen, out = {cur}, []
    for v in sorted(_hist_backups(slug) + _hist_git(slug) + _hist_github(slug), key=lambda x: x["date"], reverse=True):
        k = re.sub(r"\s+", "", v["text"])
        if not k or k in seen:
            continue
        seen.add(k)
        out.append(v)
    _HIST_CACHE[slug] = {"at": time.time(), "cur": hash(cur), "v": out[:20]}
    return out[:20]


def _hist_art(arts: list, no: str):
    k = art_key(no)
    return next((a for a in arts if art_key(a["no"]) == k), None)


@bp.route("/api/regagent/history")
def ra_history():
    """조문 연혁. ?slug=…&no=15 → 판마다 그 조문 [{date, label, title, body, deleted, exists, changed}] (현행부터).
    no 가 없으면 판마다 바뀐 조 번호 목록."""
    slug = (request.args.get("slug") or "").strip()
    no = (request.args.get("no") or "").strip()
    r = find_reg(slug, "") if slug else None
    if not r:
        return jsonify({"success": False, "error": "내규를 찾을 수 없습니다."}), 404
    vers = reg_versions(r["slug"])
    norm = lambda a: re.sub(r"\s+", "", (a["title"] + a["body"]) if a and not a["deleted"] else "")
    seq = [{"date": "", "label": "현행 " + (r.get("revision") or ""), "arts": r["articles"], "src": "current"}] + \
          [{"date": v["date"], "label": v["label"], "arts": parse_text(v["text"])["articles"], "src": v["src"]} for v in vers]
    if not no:
        out = []
        for i in range(len(seq) - 1):
            new, old = seq[i]["arts"], seq[i + 1]["arts"]
            nk = {art_key(a["no"]): a for a in new}
            ok_ = {art_key(a["no"]): a for a in old}
            changed = [a["no"] for k, a in nk.items() if k in ok_ and norm(a) != norm(ok_[k])]
            added = [a["no"] for k, a in nk.items() if k not in ok_ and not a["deleted"]]
            removed = [a["no"] for k, a in ok_.items() if (k not in nk or nk[k]["deleted"]) and not a["deleted"]]
            out.append({"date": seq[i]["date"], "label": seq[i]["label"], "changed": changed, "added": added, "removed": removed})
        return jsonify({"success": True, "slug": r["slug"], "title": r["title"], "versions": out, "count": len(vers)})
    rows = []
    for v in seq:
        a = _hist_art(v["arts"], no)
        rows.append({"date": v["date"], "label": v["label"], "src": v["src"], "exists": a is not None,
                     "title": (a or {}).get("title", ""), "body": (a or {}).get("body", "")[:6000], "deleted": bool(a and a["deleted"])})
    for i, x in enumerate(rows):                       # 바로 앞 판(더 옛것)과 견줘 바뀌었는지
        nxt = rows[i + 1] if i + 1 < len(rows) else None
        x["changed"] = bool(nxt) and re.sub(r"\s+", "", x["title"] + x["body"]) != re.sub(r"\s+", "", nxt["title"] + nxt["body"])
    return jsonify({"success": True, "slug": r["slug"], "title": r["title"], "no": no, "rows": rows, "count": len(vers)})


# ══════════════════════════════════════════════════════════════════════════
# 다른 기관 사규(알리오) — 기관 목록·규정 검색·본문(조문) 참고
# ══════════════════════════════════════════════════════════════════════════
def _alio_err(e):
    kind = getattr(e, "kind", "")
    hint = {"SCHEMA": " 알리오 사이트가 바뀌었을 수 있습니다.", "NETWORK": " 잠시 뒤 다시 시도하세요."}.get(kind, "")
    if hint.strip() and (hint.strip() in str(e) or "다시 시도" in str(e)):
        hint = ""                                  # 알리오 오류 문구에 이미 다시 시도 안내가 있으면 되풀이하지 않는다
    return jsonify({"success": False, "error": f"{e}{hint}", "kind": kind}), 502 if kind in ("NETWORK", "SCHEMA", "HTTP") else 400


@bp.route("/api/regagent/alio/orgs")
def ra_alio_orgs():
    """알리오 기관 목록 + 우리 기관·유관 기관(org_config.json alio.peer_depts·peers)."""
    try:
        if not alio.have_orgs():
            alio.ensure_reachable()                # 닿지 않으면 바로 알린다(재시도하며 기다리지 않음)
        orgs = alio.list_orgs()
    except alio.AlioError as e:
        return _alio_err(e)
    cfg = ORG.get("alio") or {}
    me = cfg.get("apba_id") or next((o["id"] for o in orgs if _nk(o["name"]) == _nk(ORG["org_name"])), "")
    depts = set(cfg.get("peer_depts") or [])
    if not depts and me:
        depts = {o["dept"] for o in orgs if o["id"] == me}
    peers = [o["id"] for o in orgs if o["id"] != me and (o["dept"] in depts or o["id"] in set(cfg.get("peers") or []))]
    return jsonify({"success": True, "orgs": orgs, "self": me, "peers": peers, "categories": alio.CATEGORIES,
                    "batch": alio.MAX_ORGS_PER_CALL})


@bp.route("/api/regagent/alio/search", methods=["POST"])
def ra_alio_search():
    """알리오 규정명 검색. body: {q, orgs:[기관ID ≤12], category}. 화면이 기관을 나눠 여러 번 부른다."""
    b = _body()
    q = (b.get("q") or "").strip()[:40]
    ids = [str(x) for x in (b.get("orgs") or []) if re.fullmatch(r"[A-Za-z0-9]{2,12}", str(x))]
    cat = b.get("category") if b.get("category") in alio.CATEGORIES else ""
    if not ids:
        return jsonify({"success": False, "error": "조회할 기관을 고르세요."}), 400
    if not q and not cat and not b.get("all"):
        return jsonify({"success": False, "error": "규정명 검색어(예: 여비, 드론)를 넣으세요."}), 400
    try:
        alio.ensure_reachable()
        r = alio.search(q, ids[:alio.MAX_ORGS_PER_CALL], cat)
    except alio.AlioError as e:
        return _alio_err(e)
    return jsonify({"success": True, **r})


_RANK_STOP = {"정하기", "위함", "위하여", "필요한", "사항", "관한", "대한", "지급", "기준", "규정", "운영", "관리", "업무", "경우", "따른"}


def _alio_rank(arts: list, q: str, kw: str = "", cap: int = 1500) -> list:
    """조문을 검색어 일치도로 정렬. 핵심 검색어(kw)는 3배, 이 규정 안에서 드문 낱말일수록 높게(idf),
    조 제목 일치에 가중. 점수가 맨 위의 40% 이상이면 rel(관련)로 표시한다."""
    import math
    live = [a for a in arts if not a["deleted"]]
    kws = [t for t in _tokens(kw)]
    toks = kws + [t for t in _tokens(q) if t not in kws and t not in _RANK_STOP]
    n = len(live) or 1
    idf = {t: math.log((n + 1) / (sum(1 for a in live if t in a["title"] or t in a["body"]) + 0.5)) for t in toks}
    out = []
    for a in live:
        sc = 0.0
        for t in toks:
            hit = 3 * a["title"].count(t) + min(a["body"].count(t), 4)
            if hit:
                sc += hit * max(idf[t], 0.1) * (3 if t in kws else 1)
        out.append({"no": a["no"], "title": a["title"], "body": a["body"][:cap], "score": round(sc, 2)})
    top = max((x["score"] for x in out), default=0)
    for x in out:
        x["rel"] = bool(top) and x["score"] >= max(0.5, top * 0.4)
    if toks:
        out.sort(key=lambda x: (-x["score"], art_key(x["no"])))
    return out


# ── 유관기관 수치 비교 — 다른 기관 사규에서 같은 항목(일비·경조휴가 일수 등)의 수치를 뽑는다 ─────────────
_BENCH_UNITS = {"원", "일", "개월", "년", "시간", "%", "회", "명", "배", "분"}


def bench_extract(text: str, item: str, unit: str, cap: int = 4) -> list:
    """사규 본문에서 항목 낱말과 그 단위의 수치가 함께 나오는 문장 → [{no, title, text, vals:[수], first}].
    수치는 항목 낱말 뒤에 처음 나오는 같은 단위 값을 대표값(first)으로 한다(앞에만 있으면 가장 가까운 앞 값)."""
    key = re.sub(r"\s", "", item or "")
    if len(key) < 2 or unit not in _BENCH_UNITS:
        return []
    p = parse_text(text or "", clean=True)
    srcs = [(a["no"], a["title"], a["body"]) for a in p["articles"] if not a["deleted"]]
    if p.get("appendix"):
        srcs.append(("별표", "", p["appendix"]))
    if not srcs:
        srcs = [("", "", text or "")]
    out = []
    for no, tt, body in srcs:
        for cl in re.split(r"(?<=[다\.])\s+|\n|(?=[①-⑳])", body):
            cl = cl.strip()
            flat = re.sub(r"\s", "", cl)
            if len(cl) < 6 or key not in flat or _CF_SKIP.search(cl):
                continue
            dates = [m.span() for m in _CF_DATE.finditer(cl)]
            qs = []
            for m in _CF_Q.finditer(cl):
                if any(a <= m.start() < b for a, b in dates):
                    continue
                v = _cf_val(m)
                mu = re.match(r"([\d.]+)(.*)", v)
                if mu and mu.group(2) == unit:
                    qs.append((m.start(), float(mu.group(1))))
            if not qs:
                continue
            mi = re.search(r"\s*".join(map(re.escape, key)), cl)       # “국내 일비”·“국내일비” — 띄어쓰기가 달라도 그 항목 자리
            pos = mi.start() if mi else -1
            after = [q for q in qs if q[0] > pos] if pos >= 0 else qs
            first = (after or sorted(qs, key=lambda q: abs(q[0] - pos)))[0][1]
            out.append({"no": no, "title": tt, "text": cl[:260], "vals": [q[1] for q in qs][:8], "first": first})
            if len(out) >= cap:
                return out
    return out


@bp.route("/api/regagent/bench/rule", methods=["POST"])
def ra_bench_rule():
    """유관기관 사규 하나에서 항목 수치 뽑기. body: {orgId, idx, category, table, idxName, mod, item, unit}"""
    b = _body()
    rule = {"orgId": str(b.get("orgId") or ""), "idx": str(b.get("idx") or ""), "category": str(b.get("category") or ""),
            "table": str(b.get("table") or "COMM_RULE"), "idxName": str(b.get("idxName") or "RULE_NO"), "mod": str(b.get("mod") or "")}
    item = re.sub(r"\s+", " ", str(b.get("item") or "")).strip()[:20]
    unit = str(b.get("unit") or "")
    if not re.fullmatch(r"[A-Za-z0-9]{2,12}", rule["orgId"]) or not re.fullmatch(r"\d{1,12}", rule["idx"]) \
            or not re.fullmatch(r"[A-Z_]{1,30}", rule["table"]) or not re.fullmatch(r"[A-Z_]{1,30}", rule["idxName"]) \
            or (rule["category"] and rule["category"] not in alio.CATEGORIES):
        return jsonify({"success": False, "error": "규정 정보가 올바르지 않습니다."}), 400
    if len(re.sub(r"\s", "", item)) < 2 or unit not in _BENCH_UNITS:
        return jsonify({"success": False, "error": "비교할 항목(두 글자 이상)과 단위를 정하세요."}), 400
    try:
        r = alio.rule_text(rule)
    except alio.AlioError as e:
        return _alio_err(e)
    return jsonify({"success": True, "matches": bench_extract(r["text"], item, unit), "url": alio.BASE + alio.detail_url(rule),
                    "file": r["file"]})


@bp.route("/api/regagent/alio/rule", methods=["POST"])
def ra_alio_rule():
    """알리오 규정 현행본 → 조문. body: {orgId, idx, category, table, idxName, mod, q, kw, nos?:[조 번호 — 그 조만 전문], limit?:관련 순 조문 수(기본 12, 최대 80)}"""
    b = _body()
    rule = {"orgId": str(b.get("orgId") or ""), "idx": str(b.get("idx") or ""), "category": str(b.get("category") or ""),
            "table": str(b.get("table") or "COMM_RULE"), "idxName": str(b.get("idxName") or "RULE_NO"), "mod": str(b.get("mod") or "")}
    if not re.fullmatch(r"[A-Za-z0-9]{2,12}", rule["orgId"]) or not re.fullmatch(r"\d{1,12}", rule["idx"]) \
            or not re.fullmatch(r"[A-Z_]{1,30}", rule["table"]) or not re.fullmatch(r"[A-Z_]{1,30}", rule["idxName"]) \
            or (rule["category"] and rule["category"] not in alio.CATEGORIES):
        return jsonify({"success": False, "error": "규정 정보가 올바르지 않습니다."}), 400
    try:
        r = alio.rule_text(rule)
    except alio.AlioError as e:
        return _alio_err(e)
    p = parse_text(r["text"], clean=True)
    want = [n for n in (str(x).replace("제", "").replace("조", "", 1).replace(" ", "") for x in (b.get("nos") or [])[:40]) if _ART_NO.fullmatch(n)]
    ranked = _alio_rank(p["articles"], b.get("q") or "", str(b.get("kw") or "")[:40], cap=8000 if want else 1500)
    if want:                                                  # 고른 조만, 본문 전체로(조 번호 순)
        ranked = sorted([a for a in ranked if a["no"] in set(want)], key=lambda a: art_key(a["no"]))
    lim = max(_clamp_int(b.get("limit"), 1, 80, 12), len(want))   # 고른 조는 limit 와 상관없이 모두
    warn = "" if p["articles"] else "“제N조” 형식의 조문을 찾지 못했습니다. 원문 링크로 확인하세요."
    return jsonify({"success": True, "file": r["file"], "versions": len(r["files"]), "count": len(p["articles"]),
                    "toc": [f"{art_label(a['no'])}({a['title']})" for a in p["articles"] if not a["deleted"]][:80],
                    "articles": ranked[:lim], "url": alio.BASE + alio.detail_url(rule), "warning": warn,
                    "missing": [n for n in want if n not in {a["no"] for a in ranked}],
                    "excerpt": "" if p["articles"] else r["text"][:3000],
                    "appendix": (p["appendix"] or "")[:30000] if b.get("appendix") else "",   # 별표·별지(금액표·기준표) 글
                    **({"text": r["text"]} if b.get("full") else {})})


@bp.route("/api/regagent/graph")
def ra_graph():
    return jsonify({"success": True, **citation_graph()})


# ══════════════════════════════════════════════════════════════════════════
# 12. 에이전트 모드 — 한 문장 지시 → 작업 계획(종류·대상 내규·조문·의도)
# ══════════════════════════════════════════════════════════════════════════
_ENACT_RE = re.compile(r"(제정|새로\s*만들|새\s*(?:내규|규정|규칙|지침)|만들어\s*(?:줘|주세요|야)|만들고\s*싶|신규\s*(?:내규|규정|지침))")
# 만들라는 말은 없지만 새 내규가 있어야 한다는 말 — 이미 있는 내규·조문을 가리키면 개정으로 본다(_soft_enact)
_ENACT_SOFT = re.compile(r"(?:(?:내규|규정|규칙|지침|세칙|기준|요령|매뉴얼|가이드라인)(?:을|를)?\s*새로\s*(?:정하|정해|마련|세우|쓰|작성)|(?:에\s*(?:대한|관한)|관련)\s*(?:내규|규정|규칙|지침|세칙|매뉴얼|가이드라인)(?:이|가)\s*(?:없어|필요))")
_BULK_RE = re.compile(r"[“\"'「]?([가-힣A-Za-z0-9·()\s]{2,24}?)[”\"'」]?\s*(?:을|를|에서)\s*[“\"'「]?([가-힣A-Za-z0-9·()\s]{2,24}?)[”\"'」]?\s*(?:으로|로)\s*[가-힣\s]{0,14}?(?:바꾸|바꿔|바뀌|변경|정비|교체|통일|고치|고쳐)")
# “명칭을 경영지원팀에서 경영관리팀으로” 는 A→B 명칭 정비, “위원장을 부원장에서 외부위원으로” 는 그 자리를 맡는 사람을 바꾸는 말이다(“위원장”이란 낱말을 바꾸라는 뜻이 아니다)
_FROM_WHO = re.compile(r"([가-힣A-Za-z·]{2,16})(?:을|를)\s+[“\"'「]?([가-힣A-Za-z0-9·]{2,20}?)[”\"'」]?에서\s+[“\"'「]?([가-힣A-Za-z0-9·]{2,20}?)[”\"'」]?(?:으로|로)\s*[가-힣\s]{0,14}?(?:바꾸|바꿔|바뀌|변경|정비|교체|고치|고쳐)")
_NAME_WORD = re.compile(r"(?:명칭|이름|용어|표현|표기|부서명|조직명|기관명|직위명|직위|직책|직명)$")
# 앞이 숫자·쉼표면 잡지 않는다(“25,000원→30,000원”의 “000원”을 낱말로 읽지 않게)
_ARROW_RE = re.compile(r"(?:(?<![\d,.，가-힣A-Za-z0-9·()])|(?<=[.,，)）])(?!\d))(?!\d+[.)）])[“\"'「‘]?([가-힣A-Za-z0-9·()]{2,24})[”\"'」’]?\s*(?:→|->|=>)\s*[“\"'「‘]?([가-힣A-Za-z0-9·()]{2,24})[”\"'」]?")
# 요청문 속 조 번호 — “제8조의 14일”·“제17조의 2만원”·“제8조의 2항”의 ‘의’는 소유격이지 가지번호가 아니다
_REQ_ART = (r"제\s*\d+\s*조(?:\s*의\s*\d+(?![\d,.]|\s*(?:만\s*원|천\s*원|원|일|개월|년|시간|%|퍼센트|회|항|호|배|명|분|세)"
            r"(?:을|를|은|는|이|가|에|에서|으로|로|까지|부터|도|만|과|와|씩|간|이내|이상|이하|미만|초과)?(?![가-힣])))?")
_LAW_IN_RE = re.compile(r"「([^」]{2,40}(?:법|법률|시행령|시행규칙))」|([가-힣·\s]{2,30}?(?:법|법률)(?:\s*시행령|\s*시행규칙)?)(?=\s|이|가|의|을|를|에|$)")


_COMPARE_RE = re.compile(r"(다른\s*(?:공공)?기관|타\s*기관|타\s*공공기관|공공기관들?|알리오|ALIO|벤치마킹|사례(?!금|비|품))", re.I)
_COMPARE_STOP = {"다른", "기관", "기관은", "기관들", "공공기관", "타기관", "알리오", "어떻게", "규정했", "규정했는지", "정했는지",
                 "정했어", "알려줘", "알려", "찾아줘", "찾아", "보여줘", "비교", "비교해줘", "사례", "있는지", "있어", "궁금해",
                 "벤치마킹", "참고", "하는지", "운영하는지", "운영", "관리", "규정", "규칙", "지침", "내규", "사규", "기준"}


def compare_keyword(t: str) -> str:
    """“다른 기관은 재택근무를 어떻게 규정했어?” → “재택근무” (규정명 검색어)."""
    q = re.search(r"[「“\"']([^」”\"']{2,20})[」”\"']", t or "")
    if q:
        return re.sub(r"\s*(규정|규칙|지침|요령|기준|세칙)$", "", q.group(1)).strip()
    # “직장 내 괴롭힘 규정” → 규정·지침 바로 앞 낱말(앞의 꾸밈말 1~2개 포함)
    m = re.search(r"([가-힣]{2,10})\s*(?:관련\s*)?(?:규정|지침|규칙|요령|기준)(?![가-힣])", t or "")
    if m and not re.match(r"(벤치마킹|다른|공공기관|알리오|어떤|무슨|관련|기관|내부)", m.group(1)):
        return m.group(1)[:20]                          # 규정명 검색은 글자 그대로 맞추므로 바로 앞 한 낱말
    best = ""
    for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", t or ""):
        w2 = _JOSA_TAIL.sub("", w) if len(w) > 2 else w
        w2 = re.sub(r"(규정|규칙|지침|요령|기준|세칙)$", "", w2) or w2
        if (len(w2) < 2 or w in _COMPARE_STOP or w2 in _COMPARE_STOP or w2 in _STOP
                or re.search(r"기관\S*$|^기관", w2) or re.match(r"(규정|정했|정하|어떻|알려|찾아|보여|궁금|있는|하는|되어|됐|했|벤치마킹|참고|만들|새로|공시|수정|운영법)", w2)
                or re.fullmatch(r"제?\d+(조|년|월|일|항|호)?(의\d+)?", w2)):
            continue
        if len(w2) > len(best):
            best = w2
    return best[:20]


_ASK_RE = re.compile(r"(\?|？|나요|인가요|있나요|되나요|까요|습니까|ㄴ가요|는지|궁금|어떻게\s*(?:되|하)|얼마|누가|누구|언제|어디|무엇|뭐야|뭔가요|맞나요|해도\s*되"
                     r"|알려\s*(?:줘|주세요|줄래|주실|달라)|며칠|몇\s*(?:일|시간|명|회|번|개월|년)|이야\s*$|가능해|한도|기준은)")
# 고치라는 요청 — “개정된·신설된·삭제된·반영되” 같은 수식어는 고치라는 뜻이 아니다
_EDIT_RE = re.compile(r"(개정(?![된되])|고쳐|고치|바꿔|바꾸|신설(?![된되])|삭제(?![된되])|만들어|제정(?![된되])|정비(?![된되])|반영(?![된되])|올려|내려|늘려|줄여|추가해|빼\s*줘|작성해|변경(?![된되]))")
# “숙박비 한도를 2만원에서 3만원으로” — 값을 바꾸라는 말(‘한도’가 들었다고 질의로 보지 않는다)
_FROM_TO = re.compile(r"\d\s*(?:[가-힣%]{1,4})?\s*(?:이내|이하)?\s*(?:에서|을|를|→|->)\s*\d[\d,.]*\s*(?:분의\s*\d[\d,.]*|[가-힣%]{1,4}?)\s*(?:이내|이하)?(?:으로|로)?\s*(?:해\s*(?:줘|주세요))?[.!]?\s*$")
_ASK_FIRST = re.compile(r"(어떻게\s*(?:개정|제정|고치|바꾸|만드|신설|삭제|정비)[가-힣]{0,4}?(?:나요|까요?|지요?|죠|는지|나|냐)|(?:개정|제정)\s*(?:절차|방법|순서)[가-힣]{0,2}\s*(?:\?|$|뭐|무엇|어떻|어떤|궁금|알려)|(?<=[가-힣])도\s*되나|해야\s*하나|해야\s*되나|하면\s*되나|할\s*수\s*있나)")   # “올려도 되나요?”는 묻는 말


def _noun_purpose(why: str) -> str:
    """요청의 목적 구절을 조문에 넣기 좋은 명사구로: “A를 B하게 C하기” → “A의 B한 C”, “A를 C하기” → “A의 C”."""
    w = re.sub(r"\s*(?:하기|하는\s*것|하고자|하려고|기)$", "", (why or "").strip())
    m = re.match(r"^(.+?)(?:을|를)\s+([가-힣]+?)하게\s+([가-힣]+)$", w)
    if m:
        return f"{m.group(1)}의 {m.group(2)}한 {m.group(3)}"
    m = re.match(r"^(.+?)(?:을|를)\s+([가-힣]+)$", w)
    if m:
        verb = _VERB_NOUN.get(m.group(2))                # “막(기)” → 방지: 고유어 동사는 한자어 명사로
        return f"{m.group(1)} {verb}" if verb else f"{m.group(1)}의 {m.group(2)}"
    return w


_VERB_NOUN = {"막": "방지", "줄이": "감소", "낮추": "인하", "높이": "향상", "올리": "인상", "늘리": "확대", "지키": "보호", "만들": "마련",
              "없애": "해소", "돕": "지원", "알리": "안내", "바로잡": "정비", "살리": "활성화", "아끼": "절감", "세우": "수립"}


_LAW_GENERIC = {"상위법", "법령", "법률", "관계법", "관련법", "관계 법령", "관련 법령", "해당 법", "같은 법", "동법", "이 법", "방법", "불법", "편법", "위법", "적법", "합법", "입법"}
_LAW_ART_CHG = re.compile(r"((?:[가-힣·]{1,20}\s){0,6}?[가-힣·]{0,30}(?:법률|법)(?:\s*시행령|\s*시행규칙)?)\s*(?:「|」)?\s*(제\s*\d+\s*조(?:\s*의\s*\d+)?)"
                          r"(?:\s*제\s*\d+\s*항)?\s*(?:이|가|은|는|을|를|의)?\s*(?:개정|바뀌|변경|신설|삭제|시행)")


_LAW_NOUN_TAIL = re.compile(r"(?:방법|기법|용법|화법|요법|문법|수법|어법|공법|비법|해법|작법|필법|타법|편법|불법|위법|적법|합법|입법|사법|가법|감법)$")


def _law_art_change(t: str) -> tuple:
    """요청문에서 “○○법 제N조 … 개정” 꼴의 법령명을 찾는다. 앞 낱말이 붙어 잡히면(“그런데 근로기준법”) 알려진 약칭·내규가 인용한 법령명이 될 때까지 앞에서부터 뗀다.
    ‘지급방법’·‘평가기법’처럼 ‘-법’으로 끝나는 일반 명사는 법령명이 아니다. (법령명, 조) 를 돌려준다 — 조는 법령명을 못 정해도 남긴다.
    (전역에 두면 동시에 들어온 요청끼리 덮어쓴다)"""
    m = _LAW_ART_CHG.search((t or "")[:400])
    if not m:
        return "", ""
    art = re.sub(r"\s+", "", m.group(2))
    full = re.sub(r"\s+", " ", m.group(1)).strip()
    tm = re.match(r"^(.*?)\s*(시행령|시행규칙)$", full)
    base, tail = (tm.group(1), " " + tm.group(2)) if tm and tm.group(1) else (full, "")
    words = base.split()
    cited = _CORPUS_LAWS()
    for i in range(len(words)):
        nm = " ".join(words[i:])
        if nm in _LAW_GENERIC or len(_nk(nm)) < 3:
            continue
        if any(_nk(x) == _nk(nm) for grp in _LAW_ALIAS for x in grp) or _nk(nm) in cited or _nk(nm + tail) in cited:
            return nm + tail, art
    last = words[-1] if words else ""
    ok = len(last) >= 3 and last not in _LAW_GENERIC and re.search(r"(?:법|법률)$", last) and not _LAW_NOUN_TAIL.search(last)
    return (last + tail if ok else ""), art


_CORPUS_LAWS_C = {"key": None, "set": frozenset()}


def _CORPUS_LAWS():
    """내규가 「」로 인용한 법령명(띄어쓰기 없앤 꼴) 모음."""
    regs = all_regs()
    rk = _regs_key(regs)
    hit, v = _cache_get(_CORPUS_LAWS_C, rk, "set")
    if hit:
        return v
    ws = set()
    for r in regs:
        for a in r["articles"]:
            for mm in re.finditer(r"「([^」]{2,60}(?:법|법률|시행령|시행규칙))」", a["body"]):
                ws.add(_nk(mm.group(1)))
    v = frozenset(ws)
    _cache_put(_CORPUS_LAWS_C, rk, set=v)
    return v


# “인사규정 점검해줘”·“복무규정에 문제점 찾아줘” — 내규명 바로 뒤에 점검·검토를 시키는 말(고치라는 말이 없을 때)
_CHECK_RE = re.compile(r"(?:규정|규칙|지침|세칙|요령|정관|기준|매뉴얼|강령)」?\s*(?:에서|에|의|을|를|좀)?\s*(?:조문|내용|형식|전체|전반)?(?:에서|에|의|을|를)?\s*"
                       r"(?:(?:점검|검진|검토|진단)\s*(?:을|를)?\s*(?:좀\s*)?(?:해|하[자고]|부탁|[.!]?\s*$)"
                       r"|(?:문제점?|문제\s*있는\s*(?:곳|데|조문)|오류|오타|잘못된\s*(?:곳|점|데|조문))\s*(?:을|를|이|가)?\s*(?:좀\s*)?(?:찾|있는지|알려|확인|봐))")


def _check_target(t: str):
    """점검만 시키는 요청이면 그 내규, 아니면 None(고치라는 말·조 번호가 있거나 등록되지 않은 내규)."""
    if not _CHECK_RE.search(t) or _EDIT_RE.search(t) or re.search(r"제\s*\d+\s*조", t):
        return None
    regs = all_regs()
    hit = next((r for r in sorted(regs, key=lambda r: -len(_nk(r["title"]))) if _nk(r["title"]) and _nk(r["title"]) in _nk(t)), None)
    return hit or next((r for r in (_named_match(n, regs) for n in _named_regs(t)) if r), None)


def _repeal_req(t: str) -> bool:
    """“여비규정 폐지해줘” — 등록된 내규 이름을 대고 그 내규를 없애라는 요청인지(“여비규정 제5조 폐지”·“임금피크제 폐지”는 아니다)."""
    m = re.match(r"\s*[「“\"']?(.{2,60}?)[」”\"']?\s*(?:전부|전체|자체)?\s*(?:을|를)?\s*폐지(?:안|하|해|할|시|$|\s|[.!])", t)
    if not m or re.search(r"제\s*\d+\s*(?:조|장|항)|별표|별지|서식|조항", t):
        return False
    k = _nk(re.sub(r"(?:을|를)$", "", m.group(1).strip()))
    return bool(k) and any(_nk(r["title"]) == k for r in all_regs())


def _soft_enact(t: str) -> bool:
    """“생성형 AI 사용에 대한 내규가 필요해” — 그 주제를 다루는 내규가 없을 때만 새 내규로 본다."""
    m = _ENACT_SOFT.search(t)
    if not m or re.search(r"(?:규정|규칙|지침|세칙|요령)(?:에|의|에서|\s+제\s*\d+\s*조)?\s+\S.*(?:내규|규정|규칙|지침|세칙|기준|요령|매뉴얼|가이드라인)", t[:m.end()]):
        return False
    head = re.split(r"\s*(?:에\s*(?:대한|관한)|관련)?\s*(?:내규|규정|규칙|지침|세칙|기준|요령|매뉴얼|가이드라인)", t[:m.end()])[0]
    words = [w for w in (_nk(x) for x in head.split()) if len(w) >= 2 and w not in _TOPIC_GENERIC and w not in ("새로", "신규", "관련")]
    known = _nk(" ".join(r["title"] + " " + " ".join(a["title"] for a in r["articles"]) for r in all_regs()))
    return bool(words) and not all(w in known for w in words)


def _new_reg_req(t: str) -> bool:
    """“드론 안전관리 규정 신설해줘” — 이름을 대고 신설·도입·마련하라는 요청이 새 내규를 뜻하는지.
    ‘휴가 규정 신설’처럼 기존 내규가 다루는 말이면 조항을 넣으라는 뜻일 때가 많아 개정으로 둔다."""
    m = re.search(r"(?:^|[\s,.])([가-힣A-Za-z0-9·\s]{2,30}?)\s*(규정|규칙|지침|요령|세칙|가이드라인|매뉴얼)\s*(?:을|를)?\s*(?:신설|도입|마련)", t)
    if not m or re.search(r"(?:에|에서|제\s*\d+\s*조\S*)\s", m.group(1) + " "):
        return False
    words = [w for w in (_nk(x) for x in m.group(1).split()) if len(w) >= 2 and w not in ("새로", "신규", "관련", "운영", "관리")]
    regs = all_regs()
    if not words or any(all(w in _nk(r["title"]) for w in words) for r in regs):
        return False
    known = lambda w: any(w in _nk(a["title"] + a["body"]) for r in regs for a in r["articles"])
    return m.group(2) != "규정" or not all(known(w) for w in words)


# “법인카드 한도를 50만원으로” — 새 값으로 끝나는 말은 동사가 없어도 고치라는 지시다
_VAL_END = re.compile(r"(?:을|를|은|는)\s+(?:매월\s*|연간\s*|최대\s*|월\s*|연\s*)?\d[\d,.]*\s*(?:만|천|백|억)?\s*(?:원|일|개월|월|년|주|시간|분|명|인|회|퍼센트|%|배|세|급|점|건)"
                      r"\s*(?:이내|이상|이하|까지)?(?:으로|로)\s*[.!]*\s*$")


_GIVEN = re.compile(r"^([^:：\n]{4,200}?(?:바꿔|바꾸|변경|개정|수정|고쳐|고치|교체|한다|신설|추가|넣어|삽입|만들어|해\s*줘)[^:：\n]{0,12})\s*[:：\n]\s*\S[\s\S]{5,}$")


def _given_head(req):
    """고칠 글을 적어 준 지시에서 지시 부분만 — “인사규정 제5조를 다음과 같이 바꿔줘: 직원은 …” → 앞부분. 조를 짚었거나 조항 신설일 때만"""
    m = _GIVEN.match(req or "")
    return m.group(1).strip() if m and re.search(r"제?\s*\d+\s*조|조항|조문", m.group(1)) else req


def heuristic_plan(req: str) -> dict:
    t = (req or "").strip()[:2000]                      # 한 문장 지시 — 긴 글을 넣어 정규식이 오래 돌지 않게
    plan = {"mode": "amend", "intent": t, "reasoning": []}
    ck = _check_target(t)
    if ck:
        plan.update(mode="check", title=ck["title"], reg={"slug": ck["slug"], "title": ck["title"]})
        plan["reasoning"].append(f"「{ck['title']}」{_josa(ck['title'], ('을', '를'))} 고치지 않고 점검만 하는 요청으로 판단")
        return plan
    impact = re.search(r"(?:법|시행령|시행규칙)」?\s*(?:제\s*\d+\s*조\S{0,6}\s*)?(?:이|가|은|는|을|를)?\s*(?:개정|바뀌|변경)[^?？]{0,20}영향", t)   # “근로기준법 개정되면 영향받는 내규 알려줘”
    if not impact and not _VAL_END.search(t) and ((_ASK_RE.search(t) and not _EDIT_RE.search(t) and not _FROM_TO.search(t)) or _ASK_FIRST.search(t)) and not _COMPARE_RE.search(t):
        plan.update(mode="advise", question=t)
        plan["reasoning"].append("내규 해석·적용을 묻는 질의로 판단 — 근거 조문을 찾아 회신")
        return plan
    if _repeal_req(t):
        plan["repeal"] = True
        plan["reasoning"].append(f"{ORG['reg_word']} 전체를 폐지하는 요청으로 판단 — 조문을 고치지 않고 폐지안을 만듭니다")
        return plan
    if (_COMPARE_RE.search(t) and not _ENACT_RE.search(t) and not re.search(r"(개정|고쳐|고치|바꿔|바꾸|정비|수정|신설|삭제|반영)", t)
            and not re.search(r"제\s*\d+\s*조", t)):
        kw = compare_keyword(t)
        if kw:
            plan.update(mode="compare", keyword=kw)
            plan["reasoning"].append(f"다른 공공기관 사례를 묻는 요청으로 판단 — 알리오에서 “{kw}” 규정 조회")
            return plan
    who = _FROM_WHO.search(t)
    if who and _NAME_WORD.search(who.group(1)):             # “부서명을 A에서 B로” → “A를 B로”
        t = t[:who.start()] + f"{who.group(2)}{_josa(who.group(2), ('을', '를'))} {who.group(3)}{_euro(who.group(3))} 명칭 변경" + t[who.end():]
        who = None
    elif who and not re.search(r"(?:모든|전체|전|각)\s*(?:내규|규정|규칙)", t[:who.start()]) and any(who.group(1).split()[-1] in a["body"] for r in all_regs() for a in r["articles"]):
        plan["reasoning"].append(f"“{who.group(1)}”{_josa(who.group(1), ('을', '를'))} 맡는 사람·값을 “{who.group(2)}”에서 “{who.group(3)}”{_euro(who.group(3))} 바꾸는 요청으로 판단 — 낱말 “{who.group(1)}”{_josa(who.group(1), ('은', '는'))} 바꾸지 않습니다")
        return plan
    bulk_kw = re.search(r"(모든|전체|일괄|모두|전\s*내규|(?<![가-힣])(?:전|각)\s+(?:규정|규칙|내규)(?=\s*(?:에서|의|을|를|에|\s|$))|"
                        r"(?<![가-힣])(?:규정|내규)\s*전반|명칭|부서명|직위|기관명|이름이\s*바뀌|(?:으로|로)\s*통일)", t)
    if not bulk_kw and not re.search(r"(규정|규칙|지침|세칙|요령|정관|기준|매뉴얼|제\s*\d+\s*조)", t):
        mb = _BULK_RE.search(t)                # “경영지원팀을 경영관리팀으로 바꿔줘” — 특정 내규 없이 조직·직위명만 바꾸면 일괄 정비
        if mb and re.search(r"(팀|부|실|처|본부|단|센터|과|원장|사장|이사|위원회|위원장|관|국)$", mb.group(1).strip()):
            bulk_kw = mb
    # “모든 내규에서 A를 B로” — 범위를 말하는 머리말이 바뀌기 전 용어로 잡히지 않게 떼고 찾는다
    tb = re.sub(r"(?:모든|전체|전|일체의?)\s*(?:내규|규정|규칙|" + re.escape(ORG["reg_word"]) + r")\s*(?:에서|의|에|를|을)?\s*", "", t)
    tb = re.sub(r"(?<![가-힣])(?:현행\s*)?(?:규정|내규)\s*전반\s*(?:에\s*걸쳐|에서|의|에|를|을)?\s*", "", tb)
    tb = re.sub(r"(?<![가-힣])각\s+(?:규정|규칙|내규)\s*(?:에서|의|에)?\s*", "", tb)
    # “복무규정에서 원장을 이사장으로 일괄 변경” — 내규 하나를 짚었으면 그 내규의 개정이다(모든 내규가 아니다)
    one = next((r for r in sorted(all_regs(), key=lambda r: -len(_nk(r["title"]))) if _nk(r["title"]) and _nk(r["title"]) in _nk(t)), None) \
        or next((r for r in (_named_match(n, all_regs()) for n in _named_regs(t)) if r), None)
    if one and bulk_kw and re.search(r"(?:에서|의|에|중)\s*.{1,24}(?:을|를)\s*.{1,24}(?:으로|로)", t) \
            and not re.search(r"(?:모든|전체|전|각|다른)\s*(?:내규|규정|규칙)|명칭|부서명|직위|기관명|이름", t):
        plan["reasoning"].append(f"「{one['title']}」 하나를 짚은 요청이라 그 {ORG['reg_word']} 안에서만 바꿉니다")
        return plan
    am = _ARROW_RE.search(t)
    m = am or (_BULK_RE.search(tb) if bulk_kw else None)
    # 화살표만으로는 일괄 정비로 보지 않는다 — 내규명·조 번호를 적었거나 숫자를 바꾸는 요청(“14일 → 30일”)은 그 내규의 개정이다
    _named_reg = bool(re.search(r"제\s*\d+\s*조", t)) or any(_nk(r["title"]) and _nk(r["title"]) in _nk(t) for r in all_regs())
    _org_word = bool(am) and bool(re.search(r"(팀|부|실|처|본부|단|센터|과|원장|사장|이사|위원회|위원장|관|국)$", am.group(1)))
    _title_named = any(_nk(r["title"]) and _nk(r["title"]) in _nk(t) for r in all_regs())
    _wide = _org_word and (not re.search(r"제\s*\d+\s*조", t) or not _title_named) \
        and sum(1 for r in all_regs() if any(am.group(1) in a["body"] for a in r["articles"])) >= 2
    _arrow_bulk = bool(am) and not bulk_kw and not re.search(r"\d", am.group(1) + am.group(2)) and (not _named_reg or _wide)
    if am and not bulk_kw and not _arrow_bulk and not re.search(r"\d", am.group(1) + am.group(2)):
        pre = t[:am.start()].rstrip(" “\"'「‘").rstrip()
        nw = re.sub(r"(?:으로|로)$", "", am.group(2)) if re.match(r"\s*(?:바꾸|바꿔|변경|수정|고쳐|고치)", t[am.end():]) else am.group(2)   # “여비로 바꿔”
        plan["intent"] = (pre + " " if pre else "") + f"“{am.group(1)}”{_josa(am.group(1), ('을', '를'))} “{nw}”{_josa(nw, ('으로', '로'))} 바꿔"   # 규칙 반영(낱말 바꾸기)이 알아듣는 꼴로
    def _in_regs(w):
        return any(w in a["body"] or w in a["title"] for r in all_regs() for a in r["articles"])

    def _clean(w):
        w = re.sub(r"\s*(?:명칭|이름|용어|표현|표기|단어|문구)$", "", w.strip()).strip()
        if " " in w and not _in_regs(w) and _in_regs(w.split()[-1]):      # “현행 걸쳐 경영지원팀” → 경영지원팀
            w = w.split()[-1]
        return w
    if m and (bulk_kw or _arrow_bulk) and not re.search(r"\d", m.group(2)):   # 날짜·숫자로 바꾸는 것은 명칭 정비가 아니다
        plan.update(mode="bulk", old=_clean(m.group(1)), new=_clean(m.group(2)))
        plan["reasoning"].append(f"“{plan['old']}” → “{plan['new']}” 용어 변경이므로 모든 내규 일괄 정비로 판단")
        return plan
    lm = None
    if re.search(r"(개정|바뀌|변경|시행|신설|삭제)", t):
        for mm in _LAW_IN_RE.finditer(t):
            nm = (mm.group(1) or mm.group(2) or "").strip()
            if nm in _LAW_GENERIC:                     # “상위법 근로기준법 …”의 ‘상위법’은 법령명이 아니다
                continue
            if nm and not nm.endswith(("규정", "규칙")) or (nm and "법" in nm):
                lm = nm
                break
    short_law = re.search(r"([가-힣]{2,30}법)\s*(?:이|가|은|는|을|를)?\s*(?:개정|바뀌|변경|시행)", t)   # “청탁금지법이 바뀌었어”
    if short_law and short_law.group(1) in _LAW_GENERIC:
        short_law = None
    if not lm and short_law:
        lm = short_law.group(1)
    # “청탁금지법 제10조가 개정됐어”·“근로기준법 제60조 개정에 따라 …” — 법령명 + 제N조 + 개정·바뀜. 등록 내규명을 함께 적지 않았으면 상위법 영향이다
    law_art, law_art_no = _law_art_change(t)
    other_arts = [x for x in (re.sub(r"\s+", "", y) for y in re.findall(_REQ_ART, t)) if x != law_art_no]
    edit_words = re.search(r"(고쳐|고치어|바꿔|바꾸어|수정해|수정하여|늘려|줄여|올려|내려|정비해|개정해\s*줘|개정하여\s*줘)", t) or \
        re.search(r"\d\s*(?:만\s*원|천\s*원|원|일|개월|년|시간|%|회)\s*(?:에서|을|를|→)", t)
    if law_art and not other_arts and not edit_words and not any(_nk(r["title"]) and _nk(r["title"]) in _nk(t) for r in all_regs()):
        lm, short_law = law_art, True
    if lm and lm in _LAW_GENERIC:
        lm = None
    own_edit = re.search(r"(내규|규정|규칙|지침)을\s*(?:고치|개정)", t) or \
        re.search(r"(?<!시행)(?:규정|규칙|지침|세칙|요령|기준|정관)\s*제\s*\d+\s*조(?:\s*의\s*\d+)?\s*(?:을|를)?\s*(?:고치|고쳐|개정|수정|바꾸|바꿔)", t)   # “복무규정 제14조를 고쳐줘”(‘시행규칙 제N조’는 법령)
    if lm and (re.search(r"(상위법|법령|법률|시행령|시행규칙|「)", t) or short_law) and not own_edit:
        plan.update(mode="upper", law=re.sub(r"\s+", " ", lm),
                    arts=[law_art_no] if (law_art and lm == law_art and law_art_no) else [re.sub(r"\s+", "", x) for x in re.findall(_REQ_ART, t)])
        plan["reasoning"].append(f"상위 법령 「{plan['law']}」 개정에 따른 영향 분석으로 판단")
        return plan
    if (_ENACT_RE.search(t) or _new_reg_req(t) or _soft_enact(t)) and not re.search(r"개정", t):
        # “업무용 드론을 안전하게 운영하기 위해 드론 운영지침을 새로 만들어줘” — 목적 구절은 떼어 목적으로, 내규명은 나머지에서
        why, t_name = "", t
        pm = re.match(r"\s*(.{4,80}?)\s*(?:을|를)?\s*위(?:해서|해|하여|한)\s+(.+)$", t) or re.match(r"\s*(.{4,80}?)\s*(?:하려고|하고자)\s+(.+)$", t)
        if not pm:
            pm = re.match(r"\s*(.{4,80}?도록)\s+(.+)$", t)                  # “직원들이 드론을 안전하게 쓰도록 규정 만들어줘”
        if pm and not re.search(r"(?:제정|신설|마련|도입)$", pm.group(1)):      # “규정을 제정하려고 해”의 앞말은 목적이 아니라 내규명이다
            why, t_name = pm.group(1).strip(), pm.group(2)
        tm = re.search(r"([가-힣A-Za-z0-9·\s]{2,30}?(?:규정|규칙|지침|요령|기준|세칙|강령|헌장|수칙|예규|관리계획|가이드라인|매뉴얼)(?:\s*(?:시행\s*)?(?:세칙|규칙)(?![가-힣]*\s*제\s*\d))?)", t_name)   # “여비규정 시행세칙”까지
        title = re.sub(r"^(새로운?|신규|새)\s*", "", tm.group(1).strip()) if tm else ""
        bare = re.match(r"\s*(?:새로운?\s*)?(규정|규칙|지침|매뉴얼|가이드라인|내규)", t_name) if why and not title else None
        if bare:                                       # 이름 없이 “규정”뿐 — 앞말의 대상에서 이름을 짓는다(“드론을 … 쓰도록 규정” → 드론 운영규정)
            ob = re.search(r"([가-힣A-Za-z0-9]{2,12}?)(?:을|를)\s", why + " ")
            sfx = "지침" if bare.group(1) == "내규" else bare.group(1)
            title = f"{ob.group(1)} 운영{sfx}" if ob else ""
        nm = re.search(r"(?:^|[,.]\s*)([가-힣A-Za-z0-9·\s]{2,30}?)\s*(?:에\s*(?:대한|관한)|관련)\s*내규", t_name) if not title else None
        if nm:                                         # “생성형 AI 사용에 대한 내규” → 생성형 AI 사용 지침
            title = nm.group(1).strip() + (" 지침" if re.search(r"(?:사용|이용|활용|운영|관리|지원|처리)$", nm.group(1).strip()) else " 운영지침")
        title = re.sub(r"(?:에\s*대한|관련)\s*(규정|규칙|지침|세칙|매뉴얼|가이드라인)$", r"\1", title)
        if not title and not bare:                     # “드론 관련 내규를 새로 만들어줘” → “드론 운영지침”
            kw = compare_keyword(re.sub(r"(?<![가-힣])(?:하나|한\s*개|좀|하나만)(?![가-힣])", " ", t))
            title = f"{kw} 운영지침" if kw else ""
        core = re.sub(r"\s*(?:시행세칙|시행규칙)$", "", title)
        core = re.sub(r"\s*(시행세칙|운영지침|운영규정|운영규칙|관리규정|관리규칙|관리지침|규정|규칙|세칙|지침|요령|기준|강령|헌장|수칙|예규|가이드라인|매뉴얼)$", "", core).strip()
        core = re.sub(r"\s*에\s*관한$", "", core)
        if re.search(r"도록$", why):                    # “…쓰도록”은 조문에 넣을 명사구가 되지 않는다 — 배경에만 남긴다
            plan["background"], why = why, ""
        purpose = _noun_purpose(why) if why else ""                         # “업무용 드론을 안전하게 운영하기” → “업무용 드론의 안전한 운영”
        plan.update(mode="enact", title=title, purpose=purpose or (f"{core}에 관한 사항" if core else ""), contents="")
        if why:
            plan["background"] = why
        plan["reasoning"].append("새 내규를 만드는 요청으로 판단" + (f" — 내규명 「{title}」" if title else ""))
        return plan
    plan["reasoning"].append("기존 내규 조문을 고치는 요청으로 판단")
    return plan


_REG_NAME_SUFFIX = r"(?:규정|규칙|지침|세칙|요령|정관|강령)"
_REG_NAME_GENERIC = {"관련", "해당", "상위", "하위", "내부", "기관", "우리", "모든", "다른", "각종", "이", "그", "위", "동", "본",
                     "시행", "운영", "관리", "현행", "기존", "새", "신규", "내규", "사규", "법령", "법률"}


def _named_regs(req: str) -> list:
    """요청에 적힌 내규명 — 「…」 안의 이름, 또는 띄어 쓰지 않은 ‘○○규정·규칙·지침·세칙·요령·정관’ 낱말(일반어 앞말은 뺀다)."""
    out = [x.strip() for x in re.findall(r"「([^」]{2,40})」", req) if re.search(_REG_NAME_SUFFIX + r"$", x.strip())]
    rest = re.sub(r"「[^」]*」", " ", req)
    for m in re.finditer(r"(?<![가-힣A-Za-z0-9·])([가-힣A-Za-z0-9·]{1,30}?" + _REG_NAME_SUFFIX + r"(?:시행세칙|시행규칙|운영지침|세칙)?)", rest):
        name = m.group(1)
        pre = re.sub(_REG_NAME_SUFFIX + r"(?:시행세칙|시행규칙|운영지침|세칙)?$", "", name)
        if len(pre) >= 2 and pre not in _REG_NAME_GENERIC and not re.search(r"(법|령)$", pre):
            out.append(name)
    return list(dict.fromkeys(out))


def _named_match(name: str, regs: list):
    """내규명과 맞는 내규 — 이름이 같거나, 그 이름을 품은 내규가 하나뿐일 때(줄인 이름)."""
    k = _nk(name)
    same = [r for r in regs if _nk(r["title"]) == k]
    if same:
        return same[0]
    part = [r for r in regs if k and k in _nk(r["title"])]
    return part[0] if len(part) == 1 else None


_EDIT_NEW = re.compile(r"(?:매월|매년|주|월|연|최대|최소)?\s*(?:[\d,.]+\s*(?:만|천|백|억)?\s*(?:원|일|개월|월|년|주|시간|분|명|인|회|퍼센트|%|배|세|급|점|건)?)\s*(?:이내|이상|이하|까지)?\s*(?:으로|로|까지)(?![가-힣])")
_EDIT_TAIL = re.compile(r"\s*(?:(?:허용|인정|가능|포함|제외|추가|삭제|신설|조정|변경|수정|개정|개선|완화|강화|확대|축소|연장|단축|상향|하향|인상|인하|폐지|간소화|간략화|단순화|현실화|현행화|정비|보완)(?:하도록|되도록|하게|하고|해서|하여|해)?|없애(?:고|서)?|없앤다|바꾸고|바꿔서?|바꾸어|고쳐서?|고치어|늘려서?|줄여서?|올려서?|낮춰서?|높여서?|내려서?|정비해|수\s*있게|수\s*있도록|하게)?"
                        r"\s*(?:해\s*)?(?:주세요|주십시오|줘요?|주라|줄래|달라|바랍니다|부탁\S*|싶\S*|하자|할래|해|하기|요청)?\s*[.!~]*\s*$")


def _edit_core(req: str) -> str:
    """고칠 곳을 찾을 말만 — 새 값(“7일로”)과 고치라는 말(“늘려줘”)을 뗀다. “결혼 휴가를 7일로 변경해줘” → “결혼 휴가를”."""
    t = str(req or "")
    m = _LIST_ADD.search(t)
    if m:                                           # “직위해제 사유에 성비위를 추가” — 새로 넣을 말은 아직 내규에 없으니 찾는 말에서 뺀다
        t = t[:m.start(3)].rstrip()
    x = re.sub(r"(?<![가-힣])별표\s*(?:제\s*)?\d+\s*(?:호|번)?\s*(?:의|에서|중|에)?\s+(?=[가-힣]{2,})", " ", t)      # “별표 1의 일비를” — 별표 번호는 내규마다 있어 찾는 데 방해만 된다
    if re.search(r"[가-힣]{2,}(?:을|를)", x):
        t = x
    t = _EDIT_NEW.sub(" ", t)
    for _ in range(3):
        n = _EDIT_TAIL.sub("", t).strip()
        if n == t:
            break
        t = n
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(re.sub(r"[^가-힣A-Za-z]", "", t)) >= 2 else str(req or "")


_LIST_ADD = re.compile(r"(?:^|(?:규정|규칙|지침|세칙|요령|강령|정관)(?:\s*\([^)]*\))?(?:에서|의|에|상)?\s+)([가-힣·]{1,14}(?:\s[가-힣·]{1,10}){0,2}?)\s*"
                       r"(사유|요건|자격|대상|범위|기준|행위|항목|의무)에\s*(?:새로\s*)?([가-힣A-Za-z0-9·][가-힣A-Za-z0-9·\s]{0,28}?)(?:을|를|도)\s*(?:새로\s*|함께\s*)?(?:추가|포함|넣어|신설)")


def _list_home(req, regs):
    """“직위해제 사유에 ○○를 추가” — 조 제목이 그 말이고 호를 늘어놓은 조. 화면의 raListAddReq 와 같은 이름 순서로 찾는다."""
    m = _LIST_ADD.search(req or "")
    if not m:
        return None
    x, k = _nk(m.group(1)), m.group(2)
    last = _nk(m.group(1).split()[-1])
    for n in dict.fromkeys([x + k, x + "의" + k, last + k, last + "의" + k, x, last]):
        if len(n) < 2:
            continue
        loose = " " in m.group(1) and n in (last + k, last + "의" + k, last)      # 앞말(채용)을 떼고 찾은 이름 — 그 앞말을 다루는 내규라야 한다(옴부즈만 결격사유가 아니다)
        q0 = m.group(1).split()[0]
        L = [(r, a, len(re.findall(r"(?m)^\s*\d{1,2}\.(?!\d)", a["body"]))) for r in regs if not _ADV_SUBGROUP.search(r["title"])
             for a in r["articles"] if not a.get("deleted") and _nk(a["title"]) in (n, n + "등")]
        L = [z for z in L if z[2] > 1 and (k != "사유" or re.search(r"(?:각\s*호|다음|아래)[^\n]{0,60}(?:해당|사유|경우|때)", z[1]["body"]))
             and (not loose or q0 in z[0]["title"] + z[1]["title"] + z[1]["body"] or (q0 == "채용" and "임용" in z[1]["body"]))]
        if L:
            r, a, _ = max(L, key=lambda z: z[2])
            return r, a
    return None


_QUORUM_REQ = re.compile(r"정족수|(?:과반수|\d+\s*분의\s*\d+(?:\s*이상)?)(?:의)?\s*(?:출석|찬성)")
# 회의체마다 있는 사항 — (지시에 든 말, 그 조문에 있어야 할 말)
_COMMITTEE_ITEM = ((re.compile(r"연임"), re.compile(r"위원(?!회)[^\n]{0,80}연임")),
                   (re.compile(r"임기"), re.compile(r"위원(?!회)[^.\n]{0,40}임기|임기[^.\n]{0,20}위원(?!회)")),
                   (re.compile(r"위원(?:회)?[^.]{0,16}(?:\d+\s*(?:명|인)|구성)"), re.compile(r"위원[^.]{0,80}(?:\d+\s*(?:명|인)|구성)")))
_QUORUM_TXT = re.compile(r"(?:과반수|\d+\s*분의\s*\d+(?:\s*이상)?)(?:의|이|가)?\s*(?:출석|찬성)")
_COMMITTEE = re.compile(r"[가-힣]{1,20}(?:위원회|이사회|심의회|협의회)|이사회")


_VAL_KEY = re.compile(r"([가-힣]{2,12}?)(?:은|는|을|를|의|이|가)?\s*(?:(?:최대|최소|총|매월|매년|월|연|주|지급|보존|보관|신고|신청|제출|보고|통보|처리|정산|공고|유효|사용)?\s*(?:일수|금액|기간|기한|한도|횟수|비율|상한액?|액|자격|요건|조건|대상|사유|기준)?(?:은|는|을|를)?\s*)?(?:(?:최대|매월|매년|월|연|주)\s*)?\d")


def _value_home(req, unit, src, regs):
    """값을 바꾸라는 지시 — 1위 조문에 그 말의 값이 없는데 다른 곳에 있으면 그 조문. “회의록은 10년간 보존” → 회의록 보존 연수를 정한 내규"""
    m = _VAL_KEY.search(re.sub(r"(?<![가-힣])(?:별표|별지|서식)\s*(?:제\s*)?\d+\s*(?:호|번)?\s*(?:의|에서|중|에)?", " ", req))      # “별표 1의 일비” — 값의 이름은 별표가 아니라 일비
    key = m.group(1) if m else ""
    if len(key) < 2 or re.fullmatch(r"(?:일수|금액|기간|기한|한도|횟수|최대|최소|직원|임직원|임원|위원|현행|신청|신고|제출|보고|통보|처리|지급|시효|자격|요건|조건|대상|사유|기준)", key):
        return None
    u = "[인명]" if unit == "명" else re.escape(unit)
    pat = re.compile(re.escape(key) + r"[^.\n]{0,40}?\d[\d,]*\s*(?:만|천|백|억)?\s*" + u + r"(?!\s*(?:에|마다|당|이상|초과|미만)\s)")
    if re.search(r"\d\s*(?:만|천|백|억)?\s*" + u, str(src[0].get("body") or "")):         # 1위 조문에 같은 단위의 값이 있으면 표현만 다른 것일 수 있다(“징계사유의 시효는 3년”)
        return None
    hit = next((s for s in src[1:] if pat.search(str(s.get("body") or ""))), None)
    if hit:
        src.remove(hit)
        return hit
    if key in str(src[0].get("title") or "") and "별표" in str(src[0].get("body") or ""):   # 그 말이 제목인 조 — 값이 별표에 있을 수 있다
        return None
    al = [(x, a) for x in regs if not _ADV_SUBGROUP.search(x["title"]) for a in x["articles"] if not a.get("deleted") and pat.search(a["body"])]
    if al and len({x["slug"] for x, _ in al}) == 1:
        x, a = al[0]
        return {"slug": x["slug"], "no": a["no"], "title": a["title"], "body": a["body"], "role": "main"}
    return None


def _committee_target(req: str, regs: list):
    """“인사위원회 의결정족수를 3분의 2로”·“인사위원회 위원 임기를 3년으로” — 그 회의체의 그 사항을 정한 (내규, 조).
    회의체 이름이 없거나 못 찾으면 None(내용이 비슷한 다른 위원회를 고르기 쉬워 이름을 먼저 본다)."""
    want = _QUORUM_TXT if _QUORUM_REQ.search(req) else next((b for a, b in _COMMITTEE_ITEM if a.search(req)), None)
    m = _COMMITTEE.search(req) if want else None
    if not m:
        return None
    k, best, home = m.group(0), None, None
    for r in regs:
        t = _nk(r["title"])
        for a in r["articles"]:
            if a["deleted"]:
                continue
            head = _nk((a.get("chapter") or "") + a["title"])
            s = 4 if t.startswith(k) or t.startswith(_nk(str(ORG.get("name") or "")) + k) else 3 if k in t else 0
            s += 3 if k in head else 1 if k in _nk(a["body"]) else 0
            s += 0.5 if re.search(r"의결|회의|정족수" if want is _QUORUM_TXT else r"임기|구성|설치", a["title"]) else 0
            s -= 1 if _ADV_SUBGROUP.search(t) and not _ADV_SUBGROUP.search(req) else 0
            if s >= 1 and want.search(a["body"]) and (best is None or s > best[0]):
                best = (s, r, a)
            if s >= 3 and (home is None or s > home[0]):
                home = (s, r, a)
    best = best or home                             # 그 사항을 정한 조가 없으면 그 회의체를 둔 내규로 — 다른 위원회의 값을 고치지 않는다
    return best[1:] if best else None


_NO_TOPIC = re.compile(r"(?:별표|별지|서식|부칙|시행일|경과\s*조치|단서|각\s*호|조항|조문|규정|내규|규칙|지침|내용|문장|문구|표현|용어|제목|본문|목적|정의|적용\s*범위|순서|번호|전체|전부|일부|부분|모두|다음|아래|위|이|그|해당|현행|최신|관련|상위|법령|개정안?|취지|"
                       r"부터|까지|각각|알기|쉽게|맞게|맞춰|간결하게|명확하게|자연스럽게|같이|새로|신설|추가|삭제|폐지|개정|수정|변경|정비|정리|보완|반영|삽입|시행|적용|"
                       r"바꾸\S*|바꿔\S*|고치\S*|고쳐\S*|다듬\S*|없애\S*|지우\S*|지워\S*|빼\S*|넣\S*|늘려\S*|늘리\S*|줄여\S*|줄이\S*|올려\S*|올리\S*|내려\S*|만들\S*|정하\S*|정해\S*|"
                       r"해\s*줘\S*|해주\S*|하고|하여|해서|하는|하도록|하세요|합니다|한다|할|주세요|줘요?|좀|이상|이하|이내|미만|초과)")


def _topicless(req: str) -> bool:
    """무엇에 관한 내규인지 알 말이 하나도 없는 지시 — “제5조부터 제7조까지 삭제해줘”·“시행일을 2027년 1월 1일로”. 비슷한 내규를 골라 고치면 엉뚱한 조를 지운다."""
    t = re.sub(_REQ_ART, " ", str(req or ""))
    t = re.sub(r"제?\s*\d+\s*(?:조|항|호|목|장|절)", " ", t)
    t = re.sub(r"\d[\d,.]*\s*(?:만|천|백|억)?\s*(?:원|개월|년|월|일|시간|주|명|인|회|세|%|퍼센트|점|배|건|부)?", " ", t)
    left = [_NO_TOPIC.sub("", w) for w in re.findall(r"[가-힣A-Za-z]+", t)]
    return not any(len(w) >= 2 and not re.fullmatch(r"(?:으로|에서|에는|에도|에|을|를|은|는|이|가|의|로|도|과|와|만)+", w) for w in left)


def _resolve_targets(plan: dict, req: str):
    """개정: 대상 내규·조문을 고른다(명시된 내규명 우선, 없으면 유사 검색).
    요청에 적은 내규명이 등록된 내규에 없으면 비슷한 내규로 조용히 바꾸지 않고 reg_missing 으로 알린다(화면은 ‘확인 필요’)."""
    regs = all_regs()
    named = _named_regs(req)
    hits = [(n, _named_match(n, regs)) for n in named]
    reg = next((r for _, r in hits if r), None)
    oth = [r["title"] for n, r in hits if r and r is not reg]
    if oth and re.search(_REG_NAME_SUFFIX + r"」?\s*(?:과|와|및|이랑|,|·)\s*「?[가-힣A-Za-z0-9·]{2,30}" + _REG_NAME_SUFFIX, req):   # “직제규정과 인사규정에서 …”
        oth = list(dict.fromkeys(oth))
        plan["others"] = oth
        plan["reasoning"].append(f"한 번에 {ORG['reg_word']} 하나씩 고칩니다. 이번에는 「{reg['title']}」만 고치니, "
                                 + ", ".join(f"「{x}」" for x in oth) + f"{_josa(oth[-1], ('은', '는'))} 이어서 따로 요청하세요(확인 필요)")
    if reg and _nk(reg["title"]) not in _nk(req):
        n = next(n for n, r in hits if r is reg)
        plan["reasoning"].append(f"요청의 「{n}」{_josa(n, ('을', '를'))} 「{reg['title']}」{_josa(reg['title'], ('으로', '로'))} 찾았습니다")
        m = _ADV_SUBGROUP.search(reg["title"])
        if m and m.group(0) not in req:             # “보수규정” → 하나뿐인 「임원보수규정」 — 적용 대상이 다를 수 있으니 결과에도 알린다
            plan["reg_alias"] = n
    if not reg:
        for r in sorted(regs, key=lambda x: -len(x["title"])):
            if _nk(r["title"]) and _nk(r["title"]) in _nk(req):
                reg = r
                break
    lost = [n for n, r in hits if not r] if not any(r for _, r in hits) else []
    if reg and lost and any(_nk(reg["title"]) in _nk(n) for n in lost):
        reg = None                                  # “여비규정시행세칙”이 없는데 그 안의 “여비규정”을 고른 경우 — 이름이 다르다
    if not reg and plan.get("reg_hint") and not lost:
        reg = find_reg("", plan["reg_hint"])
    if not reg and not lost and _topicless(req):
        plan["reg_need"] = True
        plan["reasoning"].append(f"어느 {ORG['reg_word']}인지 알 수 있는 말이 없어 대상을 고르지 않았습니다(확인 필요)")
        return
    q = " ".join(x for x in [plan.get("intent") or req, req] if x)[:600]
    if lost:                                        # 없는 이름은 주제로 — “여비규정” → 여비를 다룬 내규를 찾는다
        q += " " + " ".join(re.sub(_REG_NAME_SUFFIX + r"$", "", n) for n in lost)
    sim = similar_search(q, "", 15, target=True)
    if lost and not reg and not plan.get("repeal"):  # “복무규정”이 없고 「복무관리규정」이 있으면 — 내용 검색보다 같은 말로 시작하고 같은 갈래로 끝나는 이름을 먼저
        mm = re.search(_REG_NAME_SUFFIX + r"$", lost[0].strip())
        st = _nk(lost[0][:mm.start()]) if mm else ""
        near = [x for x in regs if len(st) >= 2 and _nk(x["title"]).startswith(st) and _nk(x["title"]).endswith(_nk(mm.group(0)))]
        near = near or [x for x in regs if len(st) >= 2 and re.fullmatch(re.escape(st) + _REG_NAME_SUFFIX, _nk(x["title"]))]      # “감사규칙” → 「감사규정」(시행세칙보다 먼저)
        if len(near) == 1:
            sim = {**sim, "regs": [next((g for g in sim["regs"] if g["slug"] == near[0]["slug"]), {"slug": near[0]["slug"], "articles": []})]
                   + [g for g in sim["regs"] if g["slug"] != near[0]["slug"]]}
    first = None                                    # 내규명을 적지 않은 지시 — 자문과 같은 찾기로 고른다(조 제목·일상어를 더 잘 맞춘다)
    qt = _committee_target(req, regs) if not reg and not lost and not plan.get("repeal") else None
    lh = _list_home(req, regs) if not reg and not qt and not lost and not plan.get("repeal") else None
    if lh:
        reg, first = lh[0], {"no": lh[1]["no"], "title": lh[1]["title"]}
        plan["reasoning"].append(f"그 목록을 정한 「{reg['title']}」 {art_label(first['no'])}({first['title']}){_josa(')', ('을', '를'))} 대상으로 선택".replace(")을 ", ")를 "))
    if qt:
        reg, first = qt[0], {"no": qt[1]["no"], "title": qt[1]["title"]}
        plan["reasoning"].append(f"「{_COMMITTEE.search(req).group(0)}」{_josa(_COMMITTEE.search(req).group(0), ('을', '를'))} 정한 「{reg['title']}」 {art_label(first['no'])}{'(' + first['title'] + ')' if first['title'] else ''}를 대상으로 선택")
    if not reg and not lost and not plan.get("repeal") and not re.search(_REQ_ART, req):   # 조 번호를 적었으면 내규명도 일부 적은 것 — 이름 맞춤을 보는 유사 검색으로
        src = [s for s in advise_sources(_edit_core(req), cap=6)["sources"] if s.get("role") == "main"]
        um = re.search(r"\d\s*(?:만|천|백|억)?\s*(원|일|개월|년|시간|명|세|회|%)\S{0,4}(?:으로|로)", req)
        if len(src) > 1 and um and not re.search(r"\d\s*(?:만|천|백|억)?\s*" + um.group(1), str(src[0].get("body") or "")) and re.search(r"」\S{0,2}(?:으로|에서|에)?\s*(?:정한|정하는|따른|의한)다?", str(src[0].get("body") or "")):
            src.sort(key=lambda s: not re.search(r"\d\s*(?:만|천|백|억)?\s*" + um.group(1), str(s.get("body") or "")))   # “정년은 「인사규정」으로 정한다” — 값이 없는 위임 조보다 그 값을 정한 조를
        elif src and um:
            vh = _value_home(req, um.group(1), src, regs)
            if vh:
                src.insert(0, vh)
        if src and find_reg(src[0]["slug"]):
            first = src[0]
            reg = find_reg(first["slug"])
            plan["reasoning"].append(f"내용이 가장 가까운 「{reg['title']}」 {art_label(first['no'])}{'(' + first['title'] + ')' if first.get('title') else ''}{_josa('조', ('을', '를'))} 대상으로 선택(관련도 1위)")
    if first:
        pass
    elif not reg and sim["regs"]:
        reg = find_reg(sim["regs"][0]["slug"])
        if lost:
            plan["reg_missing"] = lost[0]
            plan["reasoning"].append(f"요청한 「{lost[0]}」{_josa(lost[0], ('은', '는'))} 등록된 {ORG['reg_word']}에 없습니다 — 내용이 가까운 "
                                     f"「{reg['title']}」{_josa(reg['title'], ('을', '를'))} 골랐으니 대상이 맞는지 확인하세요(확인 필요)")
        else:
            plan["reasoning"].append(f"유사 검색으로 「{reg['title']}」{_josa(reg['title'], ('을', '를'))} 대상으로 선택(관련도 1위)")
    elif reg:
        plan["reasoning"].append(f"요청에 내규명 「{reg['title']}」{_josa(reg['title'], ('이', '가'))} 있어 대상으로 선택")
    elif lost:
        plan["reg_missing"] = lost[0]
        plan["reasoning"].append(f"요청한 「{lost[0]}」{_josa(lost[0], ('은', '는'))} 등록된 {ORG['reg_word']}에 없습니다(확인 필요)")
    if not reg:
        return
    if first and re.search(r"위원(?!회)", req) and not _COMMITTEE.search(req):      # “위원 임기를 3년으로” — 위원회마다 있는 조라 어느 것인지 알 수 없다
        k = next((w for w in ("임기", "연임", "해촉", "위촉", "수당", "구성") if w in req), "")
        same = [r["title"] for r in regs if k and any(not a["deleted"] and k in a["title"] + a["body"] and "위원" in a["title"] for a in r["articles"])]
        if len(same) > 1:
            plan["reg_vague"] = len(same)
            plan["reasoning"].append(f"위원의 {k}{_josa(k, ('을', '를'))} 정한 {ORG['reg_word']}가 {len(same)}개라 어느 위원회인지 확인하세요(확인 필요)")
    plan["reg"] = {"slug": reg["slug"], "title": reg["title"], "category": reg["category"]}
    if plan.get("repeal"):
        plan["articles"] = []
        return
    nos = [re.sub(r"\s+", "", x).replace("제", "").replace("조", "") for x in re.findall(_REQ_ART, req)]
    if nos and plan.get("reg_missing"):             # 없는 내규의 조 번호를 다른 내규에 갖다 대지 않는다(여비규정 제9조 → 예산지침 제9조(예산의 이월))
        plan["reasoning"].append(f"요청한 {', '.join(art_label(n) for n in nos)}는 「{plan['reg_missing']}」의 조 번호라 쓰지 않고 내용이 맞는 조문을 찾았습니다(확인 필요)")
        nos = []
    asked = nos
    nos = [n for n in nos if any(a["no"] == n and not a["deleted"] for a in reg["articles"])]
    missing = [n for n in asked if n not in nos]
    if missing:
        plan["reasoning"].append(f"요청한 {', '.join(art_label(n) for n in missing)}는 「{reg['title']}」에 없거나 삭제된 조라 "
                                 + ("나머지 조문만 대상으로 합니다" if nos else "내용 일치도로 조문을 골랐습니다"))
        plan["missing"] = missing
    if not nos:
        g = next((g for g in sim["regs"] if g["slug"] == reg["slug"]), None)
        if not g:
            g = (similar_search(q + " " + reg["title"], "", 15, target=True)["regs"] or [{}])
            g = next((x for x in g if x.get("slug") == reg["slug"]), None)
        if g:
            top = g["articles"][0]["score"] if g["articles"] else 0
            nos = [a["no"] for a in g["articles"] if a["score"] >= top * 0.55][:3]
        if first and first["no"] not in nos:
            nos = [first["no"], *nos[:2]]
        if g or nos:
            if nos:
                plan["reasoning"].append("관련 조문: " + ", ".join(art_label(n) for n in nos) + " (내용 일치도 기준)")
    else:
        plan["reasoning"].append("요청에 적힌 조문: " + ", ".join(art_label(n) for n in nos))
        plan["explicit"] = True                     # 사용자가 조를 짚었다 — 그 조만 빠르게 고친다
    plan["articles"] = [{"no": a["no"], "title": a["title"]} for a in reg["articles"] if a["no"] in nos]


def ask_candidates(req: str, slug: str = "", nos=(), cap: int = 5) -> list:
    """무엇을 고칠지 분명하지 않은 지시 → 사람에게 고르게 할 조문 후보.
    계획이 고른 조문을 먼저, 이어서 자문과 같은 찾기로 다른 내규의 조문까지. 내규 이름을 적은 지시면 그 내규 안에서만 찾는다."""
    core = _edit_core(req) or req
    regs = {r["slug"]: r for r in all_regs()}
    own = regs.get(slug)
    named = bool(own) and any(_named_match(n, list(regs.values())) is own for n in _named_regs(req))
    pick = [(slug, str(n)) for n in nos] if own else []
    if own and not (named and re.search(_REQ_ART, req)):          # 내규와 조를 모두 짚었으면 그 조만
        src = advise_sources(core, slug if named else "", cap=8)["sources"]
        pick += [(s["slug"], s["no"]) for s in src if s.get("role") == "main" and s.get("no")]
    elif not own:
        pick += [(s["slug"], s["no"]) for s in advise_sources(core, "", cap=8)["sources"] if s.get("role") == "main" and s.get("no")]
    pick = list(dict.fromkeys(pick))
    val = re.compile(r"\d\s*(?:만|천|백|억)?\s*(?:원|일|개월|년|시간|명|회|%|배)|별표\s*\d")
    if re.search(r"올려|올리|인상|상향|내려|인하|하향|깎|늘려|늘리|확대|축소|줄여|줄이|현실화", req):       # 값을 바꾸려는 지시 — 값이나 별표가 있는 조문을 먼저
        if not re.search(_REQ_ART, req):
            for sl in list(dict.fromkeys(s for s, _ in pick))[:2]:             # “출장비 올려줘” → 여비규정의 지급 기준 조문도 후보로
                if sl in regs and re.search(r"여비|보수|급여|수당|연봉|경비", regs[sl]["title"]):
                    more = [x for x in regs[sl]["articles"] if not x["deleted"] and re.search(r"지급|기준|한도|수당|일비|숙박", x["title"]) and re.search(r"별표\s*\d", x["body"])]
                    more.sort(key=lambda x: -len(re.findall(r"일비|숙박|식비|수당|기본급", x["title"])))
                    pick = [(sl, x["no"]) for x in more[:2]] + pick
            pick = list(dict.fromkeys(pick))
        bodies = {(sl, x["no"]): x["body"] for sl in {s for s, _ in pick} if sl in regs for x in regs[sl]["articles"]}
        pick.sort(key=lambda p: not val.search(bodies.get(p, "")))
    names = {(sl, x["no"]): x["title"] for sl in {s for s, _ in pick} if sl in regs for x in regs[sl]["articles"]}
    if not re.search(_REQ_ART, req):
        pick.sort(key=lambda p: bool(_ADV_WEAK_TITLE.match(str(names.get(p, "")).strip())))                 # 목적·정의 조는 뒤로
    toks, out = _tokens(core), []
    for sl, no in pick:
        r = regs.get(sl)
        a = next((x for x in r["articles"] if x["no"] == no), None) if r else None
        if not a or a["deleted"] or not a["body"].strip() or len(out) >= cap:
            continue
        ids = [f"별표 {n}" for n in dict.fromkeys(re.findall(r"(?<!」 )(?<!」)별표\s*(\d+)", a["body"]))][:3]
        have = set(re.findall(r"^[\[［〔【<＜(（]?별표제?(\d+)", re.sub(r"[^\S\n]+", "", r.get("appendix") or ""), re.M))
        out.append({"slug": sl, "reg": r["title"], "no": no, "title": a["title"], "body": a["body"][:6000],
                    "key": (_key_sents(a["body"], toks, 1) or [a["body"].strip().split("\n")[0][:160]])[0][:160],
                    "appx": [i for i in ids if i.split()[1] in have]})
    return out


@bp.route("/api/regagent/ask", methods=["POST"])
def ra_ask():
    """모호한 지시 되묻기 — 고칠 조문 후보. body: {request, slug, nos}"""
    b = _body()
    req = str(b.get("request") or "").strip()[:600]
    if len(req) < 2:
        return jsonify({"success": False, "error": "무엇을 하고 싶은지 적어 주세요."}), 400
    nos = [re.sub(r"[^0-9의]", "", str(x)) for x in (b.get("nos") if isinstance(b.get("nos"), list) else [])][:5]
    return jsonify({"success": True, "cands": ask_candidates(req, str(b.get("slug") or ""), [n for n in nos if _ART_NO.fullmatch(n)])})


@bp.route("/api/regagent/plan", methods=["POST"])
def ra_plan():
    b = _body()
    req = (b.get("request") or "").strip()
    if len(req) < 4:
        return jsonify({"success": False, "error": "무엇을 하고 싶은지 한 문장으로 적어 주세요."}), 400
    said = _given_head(req)                            # “제5조를 다음과 같이 바꿔줘: …” — 적어 준 글은 대상·모드를 고르는 데 쓰지 않는다
    plan = heuristic_plan(said)
    if said != req and plan["mode"] == "amend":
        plan["intent"] = req[:2000]
    provider, key, model = _ai_conf(b)
    plan["ai"] = False
    if plan["mode"] != "check" and not plan.get("repeal") and _ai_on(provider, key):   # 점검은 규칙으로 하므로 AI 계획이 필요 없다
        gated = _server_ai_gate(b, provider, key)      # 서버 키 AI 호출이면 분당 상한 — 넘으면 429
        if gated is not None:
            return gated
        mdl = model or _CTX["default_model_for"](provider, key)
        system = f"""당신은 {ORG['org_name']} {ORG['reg_word']} 제·개정 에이전트의 작업 계획 담당입니다.
사용자의 한 문장 요청을 분석해 JSON만 반환하세요.
{{"mode": "enact|amend|bulk|upper|compare|advise",
  "intent": "개정·제정 의도를 실무 문장으로 1~2문장",
  "reg_hint": "개정 대상 내규명(알 수 있으면, 없으면 빈 문자열)",
  "title": "제정 시 내규명(없으면 제안)", "purpose": "제정 목적", "contents": "제정 시 주요 내용(줄바꿈 구분, '제목: 내용')",
  "old": "일괄 정비 시 바뀌기 전 용어", "new": "바뀐 뒤 용어",
  "law": "상위법 영향 분석 시 법령명", "arts": ["제N조"],
  "keyword": "compare 일 때 알리오에서 찾을 규정명 핵심어(예: 여비, 재택근무)",
  "why": "이렇게 판단한 이유 1문장"}}
- enact: 새 내규를 만듦 / amend: 특정 내규 조문을 고침 / bulk: 기관명·부서명·직위·내규명 등 용어를 모든 내규에서 바꿈 / upper: 상위 법령이 바뀌어 영향받는 내규를 찾음 / compare: 다른 공공기관(알리오)은 어떻게 정했는지 사례를 찾음 / advise: 내규를 고치지 않고 해석·적용(가능 여부, 금액, 절차 등)을 물음"""
        text, err = _CTX["ai_generate"](provider, key, mdl, system, f"요청: {req}", max_tokens=1200, temperature=0.1, json_mode=True)
        if not err:
            try:
                d = _json_from(text)
                if d.get("mode") in ("enact", "amend", "bulk", "upper", "compare", "advise"):
                    keep = plan.get("reasoning", [])
                    plan = {"mode": d["mode"]}
                    for k in ("intent", "reg_hint", "title", "purpose", "contents", "old", "new", "law", "keyword"):
                        v = d.get(k)
                        if isinstance(v, list):          # 목록으로 와도 문장으로 잇는다
                            v = "\n".join(_strs(v)) if k == "contents" else " ".join(_strs(v))
                        if isinstance(v, (str, int, float)) and not isinstance(v, bool) and str(v).strip():
                            plan[k] = str(v).strip()[:2000]
                    plan["arts"] = [a for a in (_art_no(x) for x in _strs(d.get("arts"))) if a]
                    plan["reasoning"] = [f"AI 판단: {d.get('why') or plan['mode']}"] + [x for x in keep if x.startswith("“")]
                    plan["ai"] = True
                    plan["model"] = f"{provider}:{mdl}"
            except Exception:
                plan["reasoning"].append("AI 계획을 해석하지 못해 규칙 기반 판단을 사용")
        else:
            plan["reasoning"].append(f"AI 호출 실패로 규칙 기반 판단 사용({err[:60]})")
    if plan["mode"] == "advise":
        plan["question"] = req
    if plan["mode"] == "amend":
        plan.setdefault("intent", req)
        _resolve_targets(plan, said)
        if not plan.get("reg"):
            err = (f"어느 {ORG['reg_word']}인지 적지 않아 고치지 않았습니다. “인사규정 {req.strip()[:30]}”처럼 이름을 앞에 적어 다시 요청하세요." if plan.get("reg_need")
                   else "개정할 내규를 찾지 못했습니다. 내규명을 함께 적어 주세요.")
            return jsonify({"success": False, "error": err, "plan": plan}), 404
    if plan["mode"] == "enact":
        plan.setdefault("purpose", "")
        plan["title"] = plan.get("title") or ""
    if plan["mode"] == "compare":
        plan["keyword"] = str(plan.get("keyword") or compare_keyword(req))[:20]
        if not plan["keyword"]:
            return jsonify({"success": False, "error": "무엇에 관한 규정을 찾을지 적어 주세요. 예) 다른 기관은 재택근무를 어떻게 정했어?", "plan": plan}), 400
    if plan["mode"] == "bulk" and not (plan.get("old") and plan.get("new")):
        plan["mode"] = "amend"
        _resolve_targets(plan, said)
    plan["request"] = req
    return jsonify({"success": True, "plan": plan})


# ══════════════════════════════════════════════════════════════════════════
# 내규 자문 — 질의에 근거 조문을 찾아 답한다(AI 가 있으면 근거 번호를 단 회신, 없으면 관련 문장 안내)
# ══════════════════════════════════════════════════════════════════════════
_ADV_CONCL = ("가능", "불가", "조건부 가능", "해당 규정", "규정 없음", "확인 필요")


def _key_sents(body: str, toks: list, n: int = 2) -> list:
    """조문에서 질의 낱말이 가장 많이 나오는 문장(항·호 단위) — 낱말이 있는 문장에 숫자·금액·기간이 있으면 가산.
    PDF 에서 온 글의 끊긴 띄어쓰기(“숙박비 상 한액”)는 빈칸을 빼고 견준다."""
    units = [u.strip() for u in re.split(r"\n|(?<=다\.)\s+", body or "") if len(u.strip()) >= 6]
    tk = [re.sub(r"\s+", "", t) for t in toks if t]
    scored = []
    for i, u in enumerate(units):
        us = re.sub(r"\s+", "", u)
        hit = sum(2 for t in tk if t in us)
        if hit:
            scored.append((hit + (1 if re.search(r"\d+\s*(?:원|일|개월|년|시간|%|명|회|배|호봉|점)", u) else 0), i, u))
    pick = sorted(sorted(scored, key=lambda x: (-x[0], x[1]))[:n], key=lambda x: x[1])
    return [u[:260] for _, _, u in pick]


# 자문 질의에서 검색어가 되면 안 되는 말: 묻는 말·어미(“얼마인가요”, “받을”, “누구”)
_ADV_QSTOP = {"얼마", "얼마나", "얼마까지", "얼마씩", "언제까지", "몇일", "살이", "얼만큼", "어떻게", "누가", "누구", "언제", "어디", "무엇", "무슨", "며칠", "몇", "어느", "어떤", "왜", "하나요", "되나요",
              "있나요", "없나요", "받을", "받나요", "받아야", "하면", "되면", "되는", "하는", "다른", "해야", "해도", "되어", "인가요",
              "알려", "알려줘", "알려주세요", "궁금", "궁금합니다", "나오", "나와", "주나", "줘야", "되요", "돼요", "경우에", "때", "가능", "가능한가요", "필요", "필요한가요", "내규",
              "규정상", "규정에", "따르면", "기준", "연간", "서면", "이야", "뭐야", "뭔가요", "있어", "돼", "되나",
              "최대", "최소", "최장", "최고", "상한은", "그럼", "그러면", "그리고", "그런데", "그래서", "그건", "쓰면", "써도", "쓸", "되는지", "하는지",
              "다음", "해로", "다음해", "다음해로", "내년", "내년으로", "올해", "이번", "이번에", "작년"}   # “다음 해로 이월” — 때를 말하는 낱말은 찾는 말이 아니다
_ADV_TAIL = re.compile(r"(?:(?<=[가-힣]{2})이라면|(?<=[가-힣]{2})이면|인가요|이에요|예요|인지요|인지|나요|ㄴ가요|습니까|ㅂ니까|까요|으려면|려면|으면|면서|해야|이야|야|이죠|죠|은지|는지)$")
_ADV_HA = re.compile(r"(?:하려면|하면|했는데|하는데|해서)$")          # “야근하면” → 야근(“겸하려면”은 두 글자가 안 남아 위 규칙으로)
# 구어 용언 어미 — “가능해·계산해·포함되·결재하·임신한” → 가능·계산·포함·결재·임신(어간이 원문에 있을 때만 뗀다)
_ADV_VERB = re.compile(r"(?:되는지|하는지|해야|하여|하고|하는|되는|하나|되나|해요|돼요|되요|된다|한다|해|한|할|되|된|될|돼|하)$")
_EOJ = {"key": None, "set": frozenset()}


def _verbal_stem(st: str) -> bool:
    """“포함”·“계산”·“결재”처럼 원문에 “포함하/포함되…”로 시작하는 낱말이 있는 어간인지(권·기·제한 같은 명사 조각은 아니다)."""
    regs = all_regs()
    rk = _regs_key(regs)
    hit, ws = _cache_get(_EOJ, rk, "set")
    if not hit:
        ws = set()
        for r in regs:
            for a in r["articles"]:
                if not a["deleted"]:
                    ws.update(re.findall(r"[가-힣]{2,}", a["title"] + " " + a["body"]))
        ws = frozenset(ws)
        _cache_put(_EOJ, rk, set=ws)
    return any(w.startswith((st + "하", st + "되")) for w in ws)
_ADV_AMT = re.compile(r"\d[\d,]*(?:\.\d+)?(?:만|천)?(?:원|일|개월|년|시간|회|명|퍼센트)?")
_CORPUS = {"key": None, "txt": ""}


def _corpus_text() -> str:
    regs = all_regs()
    rk = _regs_key(regs)
    hit, txt = _cache_get(_CORPUS, rk, "txt")
    if not hit:
        txt = "\n".join(re.sub(r"\s+", "", a["title"] + a["body"]) for r in regs for a in r["articles"] if not a["deleted"])
        _cache_put(_CORPUS, rk, txt=txt)
    return txt


# 질의에 흔히 붙는 말 — 이 말이 들어간 조문이 없다고 “함께 다룬 조문 없음”으로 보지는 않는다
_ADV_GENERIC = {"기간", "절차", "방법", "대상", "지급", "사용", "신청", "범위", "요건", "금액", "한도", "상한", "상한액", "시간",
                "횟수", "일수", "서류", "내용", "처리", "적용", "제출", "승인", "허가", "직원", "임직원", "근무", "조건", "기한",
                "얼마나", "며칠", "가능", "여부", "규정", "경우", "최대", "최소", "이상", "이하", "이내", "수준",
                "포함", "해당", "인정"}


_DUR_Q = re.compile(r"몇\s*(?:년|개월|달|일)|며칠|최대|얼마나|얼마\s*동안|기간|언제까지")


def _leave_term(w: str, q: str) -> list:
    """“육아휴직은 몇 년” — 휴직기간 조는 “제53조제2항제4호에 따른 휴직기간은 …”이라고만 적어 ‘육아휴직’이라는 말이 없다."""
    return ["휴직기간"] if re.fullmatch(r"[가-힣]{1,6}휴직", w or "") and _DUR_Q.search(q or "") else []


def _adv_fix(q: str):
    """잘못 친 말·붙여 쓴 말을 이 기관 내규의 낱말로 — (고친 질의, [(적은 말, 찾은 말)])."""
    regs = all_regs()
    rk = _regs_key(regs)
    hit, v = _cache_get(_WORD_FREQ, rk)
    if not hit:
        v = (reg_talk.word_freq([r["title"] for r in regs] + [x for r in regs for a in r["articles"] if not a["deleted"] for x in (a["title"], a["body"])]),
             re.sub(r"\s+", "", "\n".join(r["title"] for r in regs)))
        _cache_put(_WORD_FREQ, rk, v=v)
    freq, names = v
    corpus = _corpus_text()
    return reg_talk.fix_words(q, freq, lambda w: w not in corpus and w not in names and not _syn(w) and w not in _ADV_SYN
                              and w not in _ADV_QSTOP and w not in _STOP)


_WORD_FREQ = {"key": None, "v": None}


def _adv_phrase(q: str):
    """풀어 말한 표현을 내규 용어로 바꾼 질의와 같은 말 표 — “부모님 돌아가시면 휴가 며칠” → “경조사 휴가 며칠”."""
    corpus = _corpus_text()
    q, said = reg_talk.to_terms(q, lambda t: re.sub(r"\s+", "", t) in corpus)
    return q, {ts[0]: ts[1:] for ts in said}


def _adv_query(q: str, user_syn=None):
    """질의 → (검색 문장, 검색어, 어디에도 없는 검색어, 낱말 묶음). 묻는 말을 빼고, 본문에 없는 4자 이상 복합어는 두 글자씩 나눠 본다
    (“연차휴가” → 연차·휴가: 원문은 “연차유급휴가”). 일상어는 내규 용어를 더한다(“출장비” → 여비).
    낱말 묶음 [{w, alts, generic, syn}]은 근거 조문이 질의의 핵심 낱말을 함께 다루는지 볼 때 쓴다."""
    corpus = _corpus_text()
    usyn = dict(_user_syn(user_syn))
    q, said = _adv_phrase(q)
    for k, v in said.items():
        usyn[k] = list(dict.fromkeys(v + list(usyn.get(k, []))))
    words, miss = [], []
    for w in re.findall(r"[가-힣A-Za-z0-9]+", q or ""):
        w2 = _ADV_HA.sub("", w) if len(w) > 3 and len(_ADV_HA.sub("", w)) >= 2 else w
        w2 = _ADV_TAIL.sub("", w2) if len(w2) > 2 else w2
        w2 = _strip_josa(w2) if len(w2) > 2 else w2
        if len(w2) >= 3:
            st = _ADV_VERB.sub("", w2)
            # 두 글자 이상 어미(되나·하는지)와 “하·되” 어미는 어간이 원문에 있으면 뗀다. “한·해·할·된·될”은 명사 끝(권한·기한·재해)과 헷갈려
            # “어간+하/되”로 시작하는 낱말이 원문에 있을 때만 뗀다
            if len(st) >= 2 and st != w2 and st in corpus and (len(w2) - len(st) >= 2 or w2[len(st):] in ("하", "되", "돼") or _verbal_stem(st)):
                w2 = st
        if _ADV_AMT.fullmatch(w2):
            continue                                          # “70만원”·“3일” — 금액·일수는 원문 표기가 달라(700,000원) 낱말로 찾지 않는다
        if re.fullmatch(r"중(?:인데|이면|이에요|입니다|일때|인|에|에는|에도)", w):
            continue                                          # “임신 중인데 …”
        if not w2 or w2 in _ADV_QSTOP or w in _ADV_QSTOP or w2 in _STOP or len(w2) < 2:
            continue
        if w2 not in words:
            words.append(w2)
    extra, groups = [], []
    for w in words:
        parts = [w[i:i + 2] for i in range(0, len(w) - 1, 2)] if re.fullmatch(r"[가-힣]{4,}", w) else []
        parts = [p for p in parts if p in corpus and p not in _ADV_QSTOP]
        syn = _syn(w) + [x for x in usyn.get(w, []) + _ADV_SYN.get(w, []) + _leave_term(w, q) if re.sub(r"\s+", "", x) in corpus and x not in _syn(w)]   # 화면에서 더한 동의어·자문용 구어
        if w not in corpus and not syn:
            miss.append(w)                                    # 원문에 그대로는 없는 말(“가족수당”) — 쪼갠 말로 찾아도 단정하지 않는다
        use = parts if parts and (w not in corpus or len(w) >= 4) else []
        extra += syn + use                                    # “연차휴가” → 연차·휴가(원문 “연차유급휴가”), “출장비” → 여비
        groups.append({"w": w, "alts": [w] + syn + use + [x for x in _ADV_COVER.get(w, []) if x in corpus], "syn": syn,
                       "generic": w in _ADV_GENERIC or (w not in corpus and not syn and not use)})
    toks = words + [p for p in dict.fromkeys(extra) if p not in words]
    return " ".join(toks), toks, miss, groups


def _adv_cover(text: str, groups: list) -> int:
    """조문이 다루는 핵심 낱말 묶음 수(낱말·쪼갠 말·내규 용어 중 하나라도 나오면 그 묶음을 다룬 것으로 본다)."""
    t = re.sub(r"\s+", "", text or "")
    return sum(1 for g in groups if not g["generic"] and any(re.sub(r"\s+", "", a) in t for a in g["alts"]))


_ADV_WEAK_TITLE = re.compile(r"^(?:목적|정의|용어의\s*정의|기타|적용\s*범위)$")


_ADV_SUBGROUP = re.compile(r"공무정규직|공무직|무기계약|기간제|계약직|비정규직|촉탁|파견|휴직자|임원|전문위원|민간전문가|해외사무소|연구소|인턴")


def _said_reg(q: str, regs):
    """질의에 이름을 통째로 적은 내규(분류번호·띄어쓰기 무시) — 여럿이면 가장 긴 이름. 두 내규를 함께 물으면 None."""
    k = _nk(q or "")
    hit = sorted((r for r in regs if len(_nk(r["title"])) >= 4 and _nk(r["title"]) in k), key=lambda r: -len(_nk(r["title"])))
    if not hit:
        return None
    left = k.replace(_nk(hit[0]["title"]), " ")
    return None if any(_nk(r["title"]) in left for r in hit[1:]) else hit[0]


def _said_rest(q: str, title: str) -> str:
    """질의에서 그 내규명을 뺀 나머지."""
    pat = r"[\s·ㆍ]*".join(map(re.escape, _nk(title)))
    return re.sub(r"[「」]", " ", re.sub(pat, " ", q or "", count=1)).strip()


def advise_sources(q: str, slug: str = "", cap: int = 10, syn=None) -> dict:
    """질의 → 근거 후보 조문(주 조문 + 그 조문이 인용·준용하는 조문 + 시행세칙의 관련 조문 + 인용한 별표
    + 질의에 든 용어의 정의 조문)."""
    q, fixed = _adv_fix(q)
    query, toks, miss, groups = _adv_query(q, syn)
    core = sum(1 for g in groups if not g["generic"])
    regs = {r["slug"]: r for r in all_regs()}
    names = _reg_names()
    flat = []
    # “여비규정 제15조”처럼 조문을 짚어 물으면 그 조를 먼저
    for mm in re.finditer(r"([가-힣A-Za-z·\s]{2,40}?(?:규정|규칙|지침|세칙|요령|기준|정관|매뉴얼))\s*제\s*(\d+)\s*조(?:\s*의\s*(\d+))?", q or ""):
        r = next((x for x in regs.values() if _nk(x["title"]) == _nk(mm.group(1).strip())), None)
        if r and (not slug or r["slug"] == slug):
            flat.append((1e6, r["slug"], mm.group(2) + (("의" + mm.group(3)) if mm.group(3) else "")))
    res = similar_search(query or q, "", 40 if slug else 10) if toks else {"regs": [], "semantic": False}
    for g in res["regs"]:
        if slug and g["slug"] != slug:
            continue
        tboost = 1.5 if any(len(t) >= 3 and t in re.sub(r"\s+", "", g["title"]) for t in toks) else 1.0   # 질의 낱말이 내규명이면 그 내규 조문을 먼저
        for a in g["articles"][:3]:
            w = 0.4 if _ADV_WEAK_TITLE.match(str(a.get("title") or "").strip()) else 1.0                       # 목적·정의·기타 조는 뒤로
            flat.append((a["score"] * w * tboost, g["slug"], a["no"]))
    lv = [w["w"] for w in groups if _leave_term(w["w"], q)]
    if lv and not any(re.sub(r"\s+", "", a["title"]) in lv for r in regs.values() for a in r["articles"]):   # “육아휴직은 몇 년” → 제30조(휴직기간)을 맨 앞에(제68조(육아휴직)처럼 따로 정한 조가 없을 때)
        best = max([x[0] for x in flat if x[0] < 1e6] or [1.0])
        for r in regs.values():
            if (not slug or r["slug"] == slug) and not _ADV_SUBGROUP.search(r["title"]):
                flat += [(best * 1.2, r["slug"], a["no"]) for a in r["articles"] if not a["deleted"] and re.sub(r"\s+", "", a["title"]) == "휴직기간"]
    # 질의 낱말이 내규명이면(“공무국외출장 …”) 그 내규 안에서 나머지 낱말(쪼갠 말 포함)이 나오는 조문을 앞에
    top0 = max([x[0] for x in flat if x[0] < 1e6] or [1.0])
    for r in regs.values():
        rt = re.sub(r"\s+", "", r["title"])
        hit_t = [t for t in toks if len(t) >= 3 and t in rt]
        if not hit_t or (slug and r["slug"] != slug):
            continue
        rest = [t for t in toks if t not in hit_t and not (t in rt)]
        sc_a = []
        for a in r["articles"]:
            if a["deleted"] or _ADV_WEAK_TITLE.match(str(a.get("title") or "").strip()):
                continue
            tx = re.sub(r"\s+", "", a["title"] + a["body"])
            k = sum(2 if t in a["title"] else 1 for t in rest if t in tx)
            if k:
                sc_a.append((k, a["no"]))
        for k, no in sorted(sc_a, key=lambda x: -x[0])[:2]:
            flat.append((top0 * (1.1 + 0.1 * k), r["slug"], no))
    named = _said_reg(q, regs.values()) if not slug else None  # “고충처리 운영요령에서 고충 상담은” — 내규명을 통째로 적었으면 그 내규의 조문을 먼저
    if named:
        rest = _said_rest(q, named["title"])
        rq = re.sub(r"\s+", "", rest)
        rg = [g for g in _adv_query(rest, syn)[3] if not g["generic"]] if len(rq) >= 2 else []
        sc_a = []
        for a in named["articles"]:
            tt, bt = re.sub(r"[\s·ㆍ,]+", "", a["title"]), re.sub(r"\s+", "", a["body"])
            if a["deleted"]:
                continue
            k = 6 if len(tt) >= 2 and tt in re.sub(r"[·ㆍ,]+", "", rq) else 0
            k += sum(2 if any(re.sub(r"\s+", "", x) in tt for x in g["alts"]) else 1 if any(re.sub(r"\s+", "", x) in bt for x in g["alts"]) else 0 for g in rg)
            if k:
                sc_a.append((k, a["no"]))
        flat += [(top0 * (3 + 0.2 * k), named["slug"], no) for k, no in sorted(sc_a, key=lambda x: -x[0])[:3]]
    if slug and not flat and slug in regs:                    # 범위를 정했는데 검색어가 안 맞으면 낱말이 나오는 조문이라도
        for a in regs[slug]["articles"]:
            if not a["deleted"] and any(t in re.sub(r"\s+", "", a["title"] + a["body"]) for t in toks):
                flat.append((0.1, slug, a["no"]))
    best = {}
    for sc, sl, no in flat:
        if sc > best.get((sl, no), -1):
            best[(sl, no)] = sc
    # “정년은 몇 살?” — 일부 직군·조직에만 쓰는 내규(공무직 지침·해외사무소 요령)는 질의가 그 대상을 말하지 않았으면 전 직원 내규보다 뒤로
    qn = re.sub(r"\s+", "", q or "")
    for (sl, no), sc in best.items():
        m = _ADV_SUBGROUP.search(re.sub(r"\s+", "", regs[sl]["title"])) if sl in regs and sc < 1e6 and not slug else None
        if m and m.group(0) not in qn and not (named and sl == named["slug"]):
            best[(sl, no)] = sc * 0.7
    if core >= 2:                                             # 질의의 핵심 낱말을 함께 다룬 조문을 앞으로(“연차휴가 이월” — 예산 이월 조문은 뒤로)
        for (sl, no), sc in best.items():
            a = next((x for x in regs[sl]["articles"] if x["no"] == no), None) if sl in regs else None
            if a and sc < 1e6:
                best[(sl, no)] = sc * (0.6 + 0.4 * _adv_cover(a["title"] + a["body"], groups) / core) \
                    * (1.3 if _adv_cover(a["title"], groups) >= core else 1.0)   # 조 제목이 핵심 낱말을 모두 담으면(“연차의 저축”) 그 조를 앞으로
    flat = sorted([(sc, sl, no) for (sl, no), sc in best.items()], key=lambda x: -x[0])
    out, seen = [], set()

    def add(sl, no, role, why=""):
        r = regs.get(sl)
        a = next((x for x in r["articles"] if x["no"] == str(no)), None) if r else None
        if not a or a["deleted"] or (sl, a["no"]) in seen or len(out) >= cap:
            return None
        seen.add((sl, a["no"]))
        src = {"id": len(out) + 1, "slug": sl, "reg": r["title"], "no": a["no"], "title": a["title"],
               "body": a["body"][:1500], "role": role, "why": why, "revision": r.get("revision", ""),
               "rev_date": rev_date(r.get("revision", "")), "keys": _key_sents(a["body"], toks),
               "appendix": bool(re.search(r"별표|별지", a["body"]) and r.get("appendix"))}
        out.append(src)
        return src

    def add_appx(m):                                          # 금액·기준표가 별표에 있으면 그 별표도 근거로(“〔별표 2〕에서 정하는 바에 따라”)
        ap = regs[m["slug"]].get("appendix") or ""
        own = [x.group(1) for x in re.finditer(r"별표\s*(\d+)", m["body"])      # 「복무규정」〔별표2〕처럼 다른 내규의 별표는 빼고
               if not re.search(r"」\s*[\[［〔【<＜(]?\s*$", m["body"][max(0, x.start() - 4):x.start()])]
        for bn in (list(dict.fromkeys(own))[:2] if ap else []):
            hs = [(mm.start(), mm.group(1)) for mm in re.finditer(r"^[\[［〔【<＜]\s*별표\s*(\d+)", ap, re.M)]
            for i, (st, num) in enumerate(hs):
                if num == bn and len(out) < cap and (m["slug"], "별표" + bn) not in seen:
                    seen.add((m["slug"], "별표" + bn))
                    blk = ap[st:hs[i + 1][0] if i + 1 < len(hs) else len(ap)].strip()
                    head = blk.split("\n", 2)
                    out.append({"id": len(out) + 1, "slug": m["slug"], "reg": m["reg"], "no": "", "appx": f"별표 {bn}",
                                "title": head[1].strip()[:40] if len(head) > 1 else "", "body": blk[:1800], "role": "appx",
                                "why": f"{art_label(m['no'])}에서 인용", "revision": m["revision"], "rev_date": m["rev_date"],
                                "keys": _key_sents(blk, toks), "appendix": False})
    top = flat[0][0] if flat else 0
    picked = [(sc, add(sl, no, "main")) for sc, sl, no in flat[:5]]
    strong = [m for sc, m in picked if m and (sc >= top * 0.5 or m["id"] <= 2)]   # 약한 주 조문까지 넓히면 잡음만 는다
    for m in strong:
        add_appx(m)
    for m in strong:
        r = regs[m["slug"]]
        for rno, raw, _ in internal_refs(m["body"])[:3]:          # 같은 내규에서 인용한 조문(“제12조에 따른 …”)
            add(m["slug"], rno, "ref", f"{art_label(m['no'])}에서 인용")
        for j in [j for j in jun_relations(r, names) if j["no"] == m["no"]]:   # 준용하는 다른 내규 조문
            for t in j["targets"]:
                if t["kind"] == "reg":
                    tr = next((x for x in regs.values() if x["title"] == t["name"]), None)
                    for an in t["arts"][:2]:
                        mm = re.match(r"제(\d+)조(?:의(\d+))?", an)
                        if tr and mm:
                            add(tr["slug"], mm.group(1) + (("의" + mm.group(2)) if mm.group(2) else ""), "jun",
                                f"「{m['reg']}」 {art_label(m['no'])}에서 준용")
        child = next((x for x in regs.values() if _nk(x["title"]) == _nk(r["title"] + " 시행세칙")), None)
        if child:                                                 # 시행세칙이 이 조를 받아 정한 세부 기준(모 규정을 가리킨 인용만)
            tp = r"\s*".join(map(re.escape, re.sub(r"\s+", "", r["title"])))
            head = r"(?:「\s*" + tp + r"\s*」|(?<![가-힣」])(?:규정|규칙|정관))\s*"
            n0, _, g0 = m["no"].partition("의")
            pat = re.compile(head + r"제\s*" + n0 + (r"\s*조\s*의\s*" + g0 + r"(?!\d)" if g0 else r"\s*조(?!\s*의)"))
            for ca in child["articles"]:
                if not ca["deleted"] and pat.search(ca["body"]):
                    add(child["slug"], ca["no"], "child", f"「{r['title']}」 {art_label(m['no'])}의 세부 기준")
                    break
    laws = {}
    for sc in out:                                                # 근거가 되는 조문(질의 낱말이 나온 주 조문·별표)이 인용한 법령만
        if sc["role"] not in ("main", "appx") or not sc["keys"]:
            continue
        for mm in _QUOTED_NAME.finditer(sc["body"]):
            nm = re.sub(r"\s+", " ", mm.group(1)).strip()
            if _LAW_NAME_OK.search(nm) and _nk(nm) not in names:
                nm = _law_aliases(nm)[-1]
                ma = _ART_AFTER.match(sc["body"][mm.end():mm.end() + 60])
                art = (re.match(r"제\d+조(?:의\d+)?", re.sub(r"\s+", "", ma.group(1))) or [""])[0] if ma else ""
                x = laws.setdefault(nm, {"name": nm, "art": art, "from": sc["id"]})
                if not x["art"] and art:
                    x["art"] = art
    # 핵심 낱말이 둘 이상인데 그 낱말을 모두 다룬 주 조문(별표 포함)이 없으면 — 단정하지 않고 빠진 낱말을 알린다
    gap = []
    if core >= 2:
        cov = [(_adv_cover(x["title"] + x["body"], groups), x) for x in out if x["role"] in ("main", "appx")]
        if cov and max(c for c, _ in cov) < core:
            bx = max(cov, key=lambda c: c[0])[1]
            t = re.sub(r"\s+", "", bx["title"] + bx["body"])
            gap = [g["w"] for g in groups if not g["generic"] and not any(re.sub(r"\s+", "", a) in t for a in g["alts"])]
            gap = gap or [g["w"] for g in groups if not g["generic"]]
    # 예·아니요를 묻는 질의(“임직원에 계약직도 포함되나요?”) — 핵심 낱말이 한 문장 안에 함께 나오는 조문이 있어야 단정한다
    yn = [g for g in groups if g["w"] not in ("포함", "해당", "인정", "적용", "가능", "여부", "경우", "대상", "속하")]
    if not gap and len(yn) >= 2 and re.search(r"(?:포함|해당|인정|적용|속하)(?:되|돼|하|는지|나)", q or ""):
        need = min(len(yn), 3)                                    # 일반어(임직원)도 여기서는 묻는 대상이다
        hit = lambda sen: sum(1 for g in yn if any(re.sub(r"\s+", "", a) in re.sub(r"\s+", "", sen) for a in g["alts"]))
        best, bsen = 0, ""
        for x in out:
            if x["role"] not in ("main", "appx"):
                continue
            for sen in re.split(r"[.\n。]", x["title"] + "\n" + x["body"]):
                c = hit(sen)
                if c > best:
                    best, bsen = c, sen
        if best < need:
            t = re.sub(r"\s+", "", bsen)
            gap = [g["w"] for g in yn if not any(re.sub(r"\s+", "", a) in t for a in g["alts"])] or [g["w"] for g in yn]
    # 질의에 든 용어를 내규에서 정의했으면 그 정의 조문도 근거로 — 내규마다 뜻이 다르면 알린다(“임직원에 계약직도 포함되나요?”)
    terms = []
    gl = glossary()["terms"]
    qn = re.sub(r"\s+", "", q or "")
    cap += 4                                                  # 정의 조문은 주 조문이 자리를 다 채워도 넣는다
    for t, e in sorted(gl.items(), key=lambda x: -len(x[0])):
        tn = re.sub(r"\s+", "", t)
        if len(tn) < 2 or t in _GLOSS_GENERIC or tn not in qn or any(tn in re.sub(r"\s+", "", x) for x in terms):
            continue
        dd = [d for d in e["defs"] if d["kind"] == "def" and (not slug or d["slug"] == slug)]
        if not dd:
            continue
        terms.append(t)
        for d in dd[:4]:
            src = add(d["slug"], d["no"], "def", f"“{t}”의 정의")
            if src:
                src["keys"] = [f"“{t}”{_josa(t, ('이란', '란'))} {d['text'].split(chr(10))[0][:200]}"]
        if len(terms) >= 2:
            break
    conf = [t for t in terms if gl[t]["conflict"] and not slug]
    return {"tokens": toks, "unmatched": miss, "semantic": res.get("semantic", False), "sources": out,
            "laws": list(laws.values())[:6], "scoped": bool(slug), "core": [g["w"] for g in groups if not g["generic"]],
            "alts": [list(dict.fromkeys([g["w"], *g["alts"]])) for g in groups if not g["generic"]],
            "gap": gap, "mapped": {g["w"]: g["syn"] for g in groups if g["syn"]}, "terms": terms, "term_conflicts": conf, "fixed": fixed,
            "delegations": match_delegations(q, toks) if not slug or "전결" in regs.get(slug, {}).get("title", "") else []}


def _adv_rule_answer(q: str, S: dict) -> dict:
    src = S["sources"]
    miss = S.get("unmatched") or []
    if not src:
        return {"conclusion": "규정 없음",
                "answer": ("지정한 내규에는 질의와 관련된 조문이 없습니다. 대상을 비우고 모든 내규에서 다시 물어보세요." if S.get("scoped")
                           else "질의와 관련된 조문을 찾지 못했습니다. 낱말을 바꾸거나(예: 출장비 → 여비) 대상 내규를 지정해 다시 물어보세요."),
                "basis": [], "conditions": [], "caveats": ["내규에 정함이 없으면 상위 법령이나 소관 부서의 해석을 확인하세요."], "followups": []}
    mains = [x for x in src if x["role"] == "main"][:3]
    ap = [x for x in src if x["role"] == "appx"]
    lst = ", ".join(f"「{x['reg']}」 {art_label(x['no'])}" + (f"({x['title']})" if x["title"] else "") for x in mains)
    basis = [{"src": x["id"], "point": " / ".join(x["keys"]) or (x["body"][:160] + "…"), "verified": True} for x in mains]   # 조문에서 그대로 뽑은 문장
    extra = [x for x in src if x["role"] not in ("main", "appx")]
    amt = _adv_amounts(S)
    vals = {v["src"]: " / ".join(f"{c['col']} — " + ", ".join(f"{a} {b}".strip() for a, b in c["rows"]) for c in v["cols"])
            + (f" (단위: {v['unit']})" if v["unit"] else "") for v in amt}       # 복사·저장한 회신에도 값이 남게 근거에 적는다
    ap = [x for x in ap if x["id"] in vals] or ap
    basis += [{"src": x["id"], "point": vals.get(x["id"]) or " / ".join(x["keys"]) or f"{x['appx']} {x['title']}", "verified": True} for x in ap[:2]]
    gap, core = S.get("gap") or [], S.get("core") or []
    weak = bool(miss) or bool(gap) or not any(x["keys"] for x in mains)
    if weak:                                                      # 질의의 핵심 낱말이 어느 조문에도 없으면 단정하지 않는다
        if miss:
            why = f"“{'”, “'.join(miss[:3])}”{_josa(miss[:3][-1], ('이', '가'))} 나오는 조문은 찾지 못했습니다. "
        elif gap:                                                 # 낱말마다 조문은 있지만 함께 다룬 조문이 없다(“연차휴가” + “이월”)
            why = f"“{'”·“'.join(core[:4])}”{_josa(core[:4][-1], ('을', '를'))} 함께 다룬 조문은 찾지 못했습니다(“{'”, “'.join(gap[:3])}” 빠짐). "
        else:
            why = "질의 낱말이 직접 나오는 조문은 찾지 못했습니다. "
        ans = why + f"가까운 조문은 {lst}입니다. 해당 여부를 소관 부서에 확인하세요."
        if amt:
            ans += f" 별표의 값은 {', '.join('「' + v['reg'] + '」 ' + v['appx'] for v in amt)}에서 옮겼습니다."
    else:
        ans = f"질의와 관련된 조문은 {lst}입니다. 아래 근거 조문의 해당 문장을 확인하세요."
        if ap:
            ans += f" 금액·기준은 {', '.join('「' + x['reg'] + '」 ' + x['appx'] for x in ap[:2])}에 있습니다."
        if extra:
            ans += f" 이 조문이 인용·준용하는 조문과 세부 기준 {len(extra)}건도 함께 보세요."
    cav = [f"“{t}”의 뜻이 {ORG['reg_word']}마다 다르게 정의되어 있습니다(근거의 ‘정의’ 조문 참조). 어느 {ORG['reg_word']}가 적용되는지 확인하세요."
           for t in S.get("term_conflicts") or []]
    dl = S.get("delegations") or []
    if dl:
        cav.append(f"결재(전결)권자는 「{dl[0]['reg']}」 별표 기준으로 " + "; ".join(_dlg_line(x) for x in dl[:4]) + "입니다.")
    return {"conclusion": "확인 필요" if weak else "해당 규정", "answer": ans, "basis": basis, "conditions": [], "caveats": cav, "followups": [], "amounts": amt}


_AMT_LABEL = re.compile(r"구\s*분|등\s*급|직\s*급|직\s*위|지\s*역|대\s*상|항\s*목|구\s*역|종\s*류")   # 표에서 행 이름이 되는 열의 머리


def _appx_grid(lines: list, layout: list):
    """별표 본문 줄 + 표 모양(appendix_layouts) → 표마다 (행별 칸 [{r, c, rs, cs, lines}], 앞의 글 줄). 줄 수가 안 맞으면 빈 목록."""
    out, i, pre = [], 0, []
    for sg in layout:
        if "lines" in sg:
            pre, i = lines[i:i + sg["lines"]], i + sg["lines"]
            continue
        cols, _ = table_grid(sg["table"])
        if cols is None:
            return []
        cells = []
        for r, row in enumerate(sg["table"]):
            if sg.get("row"):
                parts = [x.strip() for x in lines[i].split("|")] if i < len(lines) else []
                i += 1
                if len(parts) != len(row):
                    return []
            for k, c in enumerate(row):
                if sg.get("row"):
                    ls = [parts[k]] if parts[k] else []
                else:
                    ls, i = lines[i:i + c["n"]], i + c["n"]
                cells.append({"r": r, "c": cols[r][k], "rs": c["rs"], "cs": c["cs"], "lines": [x.strip() for x in ls]})
        out.append((cells, pre))
    return out if i <= len(lines) else []


def appx_amounts(slug: str, appendix: str, appx: str, words: list) -> dict:
    """별표의 표에서 질의 낱말이 머리에 있는 열(“숙박비”)의 값을 행 이름과 함께 원문 그대로 뽑는다.
    → {unit, cols: [{col, rows: [[행 이름, 값]]}]} · 표 모양을 모르거나 맞는 열이 없으면 {}."""
    b = next((x for x in split_appendix(appendix) if x["id"] == appx), None)
    lay = appendix_layouts(slug).get(appx) if b else None
    ws = [w for w in (re.sub(r"\s+", "", x) for x in words) if len(w) >= 2]
    if not lay or not ws:
        return {}
    sq = lambda ls: re.sub(r"\s+", "", "".join(ls))
    nm = lambda ls: re.sub(r"(?<![가-힣\d])([가-힣]) (?=[가-힣](?![가-힣]))", r"\1", " ".join(ls))   # 표 머리의 벌려 쓴 글자(“일 비”·“결 혼”)는 붙인다
    for cells, pre in _appx_grid([x for x in b["body"].split("\n") if _norm_line(x)], lay):
        heads = [c for c in cells if c["r"] == 0]
        top = max([c["r"] + c["rs"] for c in heads] or [0])
        heads = [c for c in cells if c["r"] < top]                    # 머리가 두 줄로 병합된 표도
        hit = [c for c in heads if c["cs"] == 1 and any(w in sq(c["lines"]) for w in ws)]
        labels = [c["c"] for c in heads if c["cs"] == 1 and c not in hit and _AMT_LABEL.search("".join(c["lines"]))]
        if not hit or not labels or min(labels) != 0:
            continue
        body = [c for c in cells if c["r"] >= top]
        at = lambda r, col: next((c for c in body if c["c"] <= col < c["c"] + c["cs"] and c["r"] <= r < c["r"] + c["rs"]), None)
        cols = []
        for h in hit:
            rows, seen = [], set()
            for r in range(top, max([c["r"] for c in body] or [-1]) + 1):
                v = at(r, h["c"])
                if not v or not v["lines"] or id(v) in seen or v["cs"] > 1:
                    continue
                seen.add(id(v))
                lb = [x for x in (at(r, k) for k in labels) if x and x["lines"]]
                n = len(v["lines"])
                each = [x for x in lb if len(x["lines"]) == n and n > 1]
                if each and all(re.search(r"\d", x) for x in v["lines"]):   # 한 칸에 “가·나·다·라”와 값 넷을 적은 표 — 줄끼리 짝짓는다
                    rows += [[" ".join(x["lines"][k] if x in each else nm(x["lines"]) for x in lb), v["lines"][k]] for k in range(n)]
                else:
                    rows.append([" ".join(nm(x["lines"]) for x in lb), " ".join(v["lines"])])
            if any(re.search(r"\d", x[1]) for x in rows):
                cols.append({"col": nm(h["lines"]), "rows": rows})
        if cols:
            u = re.search(r"\(\s*단위\s*[:：]?\s*(.+)\)\s*$", "\n".join(pre), re.M)
            return {"unit": u.group(1).strip() if u else "", "cols": cols}
    return {}


def _adv_amounts(S: dict) -> list:
    """규칙 기반 회신에 붙일 별표 값. 질의의 다른 핵심 낱말(“서울”)이 값에 나오는 별표가 있으면 그 별표만."""
    out = []
    regs = {r["slug"]: r for r in all_regs()}
    alts = S.get("alts") or []
    for x in S["sources"]:
        if x["role"] != "appx" or x["slug"] not in regs:
            continue
        v = appx_amounts(x["slug"], regs[x["slug"]].get("appendix") or "", x["appx"], [a for g in alts for a in g])
        if v:
            txt = re.sub(r"\s+", "", x["title"] + "".join(a + b for c in v["cols"] for a, b in c["rows"]))
            out.append((sum(1 for g in alts if any(re.sub(r"\s+", "", a) in txt for a in g)),
                        {"src": x["id"], "reg": x["reg"], "slug": x["slug"], "appx": x["appx"], "title": x["title"], **v}))
    best = max([n for n, _ in out] or [0])
    return [v for n, v in out if n == best][:2]


_ADV_CITE_GROUP = re.compile(r"\[\s*([0-9]+(?:\s*[,~\-–]\s*[0-9]+)+)\s*\]")


def _adv_cites(t: str, ids: set) -> str:
    """근거 번호 정리: [1,2]·[1-3] → [1][2][3], 제시하지 않은 번호·숫자 아닌 괄호 번호는 지운다."""
    def grp(m):
        out = []
        for part in re.split(r"\s*,\s*", m.group(1)):
            ab = re.split(r"\s*[~\-–]\s*", part)
            if len(ab) == 2 and ab[0].isdigit() and ab[1].isdigit() and 0 < int(ab[1]) - int(ab[0]) < 10:
                out += list(range(int(ab[0]), int(ab[1]) + 1))
            elif part.isdigit():
                out.append(int(part))
        return "".join(f"[{i}]" for i in out)
    t = _ADV_CITE_GROUP.sub(grp, str(t or ""))
    return re.sub(r"\[\s*([^\]\s]{1,6})\s*\]", lambda m: m.group(0) if re.fullmatch(r"[0-9]+", m.group(1)) and int(m.group(1)) in ids else "", t).strip()


_QUOTE_MIN, _QUOTE_GAP = 6, 80


def _quote_ok(point: str, body: str) -> bool:
    """AI가 “원문 그대로” 인용했다는 말이 조문에 실제로 있는지(빈칸·따옴표·문장부호 무시).
    “…”로 줄인 인용은 조각마다 6자 이상이어야 하고, 원문에 그 차례대로 80자 안쪽 간격으로 나와야 한다.
    짧은 조각(“국외 … 10분의 3을”)은 아무 곳에서나 맞기 쉬워 대조할 수 없다고 본다(False → 사람이 원문 대조)."""
    norm = lambda t: re.sub(r"[\s“”‘’\"'「」『』〔〕\[\]().,·ㆍ:;]+", "", t or "")
    b = norm(body)
    segs = [x for x in (norm(x) for x in re.split(r"…|\.\.\.|/", point or "")) if x]
    if not segs or any(len(x) < _QUOTE_MIN for x in segs):
        return False
    pos = None
    for x in segs:
        k = b.find(x) if pos is None else b.find(x, pos)
        if k < 0 or (pos is not None and k - pos > _QUOTE_GAP):
            return False
        pos = k + len(x)
    return True


def ai_advise(b: dict, S: dict):
    """AI 회신 → (dict, notice). 근거 번호는 실제 제시한 조문 안에서만 남긴다."""
    provider, key, model = _ai_conf(b)
    if not _ai_on(provider, key):
        return None, ""
    if not S["sources"]:
        return None, ""
    mdl = model or _CTX["default_model_for"](provider, key)
    blocks = "\n\n".join(f"[{x['id']}] 「{x['reg']}」 {x.get('appx') or art_label(x['no'])}({x['title']})"
                          + (f" ※{x['why']}" if x["why"] else "") + f"\n{x['body']}" for x in S["sources"])
    _nocite = lambda t: re.sub(r"\[[0-9]+\]", "", str(t or ""))   # 앞 회신의 근거 번호는 이번 조문과 다르므로 뺀다
    hist = "".join(f"이전 질의: {str(h.get('q', ''))[:300]}\n이전 회신 요지: {_nocite(h.get('a'))[:500]}\n"
                   for h in (b.get("history") or [])[-3:] if isinstance(h, dict))
    system = f"""당신은 {ORG['org_name']}({ORG['org_short']}) {ORG['reg_word']} 자문 담당입니다. 직원의 질의에 아래 [근거 조문]만으로 답하세요.
- 조문에 없는 사실·숫자·절차를 지어내지 말 것. 근거가 부족하면 conclusion 을 "규정 없음" 또는 "확인 필요"로 하고 무엇을 확인해야 하는지 쓸 것.
- 답의 문장마다 근거 번호를 [1], [2]처럼 하나씩 붙일 것([1,2]처럼 묶지 말 것). 제시되지 않은 번호는 쓰지 말 것.
- 결론을 먼저, 공문서 문체(“…할 수 있습니다”, “…에 해당합니다”)로 간결하게.
- 해석이 갈릴 수 있는 부분, 상위 법령 확인이 필요한 부분은 caveats 에.
반드시 아래 JSON만 반환(설명·코드블록 금지):
{{"conclusion": "{'|'.join(_ADV_CONCL)} 중 하나",
  "answer": "회신 본문(3~6문장, 근거 번호 포함)",
  "basis": [{{"src": 1, "point": "그 조문에서 답의 근거가 되는 부분(원문 그대로 짧게 인용)"}}],
  "conditions": ["가능하다면 그 조건·절차·서류(조문에 있는 것만)"],
  "caveats": ["유의사항·확인 필요 사항"],
  "followups": ["직원이 이어서 물어볼 만한 질문 2~3개"]}}"""
    gap = S.get("gap") or []
    note = (f"\n※ 검색 참고: 질의의 “{'”, “'.join(gap[:3])}”{_josa(gap[:3][-1], ('을', '를'))} 직접 다룬 조문은 찾지 못했습니다. "
            "근거 조문에 없으면 단정하지 말 것.\n") if gap else ""
    note += "".join(f"\n※ “{t}”는 {ORG['reg_word']}마다 정의가 다르다(근거의 ‘정의’ 조문). 어느 {ORG['reg_word']}의 정의가 적용되는지 구분해 답할 것.\n"
                    for t in S.get("term_conflicts") or [])
    dl = S.get("delegations") or []
    if dl:
        note += f"\n[전결 기준 — 「{dl[0]['reg']}」 별표] 결재권자를 물으면 이 표를 근거로 답할 것:\n" + "\n".join("- " + _dlg_line(x) for x in dl[:8]) + "\n"
    user = f"{hist}질의: {b.get('question', '')}\n{note}\n[근거 조문]\n{blocks}"
    text, err = _CTX["ai_generate"](provider, key, mdl, system, user, max_tokens=2500, temperature=0.1, json_mode=True)
    if err:
        return None, f"AI 오류({err})로 관련 조문 안내만 드립니다."
    try:
        d = _json_from(text)
    except Exception:
        return None, "AI 응답을 해석하지 못해 관련 조문 안내만 드립니다."
    if not isinstance(d, dict) or not isinstance(d.get("answer"), str):
        return None, "AI 회신 형식이 맞지 않아 관련 조문 안내만 드립니다."
    ids = {x["id"] for x in S["sources"]}
    basis = []
    for x in d.get("basis") if isinstance(d.get("basis"), list) else []:
        if not isinstance(x, dict):
            continue
        v = x.get("src")
        if isinstance(v, bool) or not (isinstance(v, int) or (isinstance(v, str) and v.strip().isdigit())):
            continue                                              # 1.9·true 같은 값은 근거 번호로 보지 않는다
        i = int(v)
        if i in ids and str(x.get("point") or "").strip():
            pt = str(x["point"]).strip()[:400]
            src_body = next((y["body"] for y in S["sources"] if y["id"] == i), "")
            short = bool(re.search(r"…|\.\.\.", pt))               # 줄인 인용은 조각이 맞아도 뜻이 바뀔 수 있어 ✔를 주지 않는다
            basis.append({"src": i, "point": pt, "verified": _quote_ok(pt, src_body) and not short, **({"abridged": True} if short else {})})
    concl = str(d.get("conclusion") or "").strip()
    out = {"conclusion": concl if concl in _ADV_CONCL else "확인 필요", "answer": _adv_cites(d["answer"], ids)[:3000],
           "basis": basis[:8], "conditions": [_adv_cites(x, ids)[:300] for x in _strs(d.get("conditions"))][:6],
           "caveats": [_adv_cites(x, ids)[:300] for x in _strs(d.get("caveats"))][:6],
           "followups": [str(x).strip()[:120] for x in _strs(d.get("followups"))][:3],
           "model": f"{provider}:{mdl}"}
    if not out["answer"]:
        return None, "AI 회신이 비어 관련 조문 안내만 드립니다."
    bad = sum(1 for x in out["basis"] if not x["verified"])
    out["cite_check"] = {"n": len(out["basis"]), "ok": len(out["basis"]) - bad}
    if bad:                                                    # 사람이 대조할 곳을 짚어 준다(화면에 ⚠ 표시)
        out["caveats"].insert(0, f"AI가 인용한 문장 {bad}건은 근거 조문에서 그대로 확인하지 못했습니다. 해당 조문 원문과 대조하세요.")
    if bad and bad == len(out["basis"]) and out["conclusion"] in ("가능", "불가", "조건부 가능", "해당 규정"):
        out["conclusion"] = "확인 필요"                            # 확인된 인용이 하나도 없으면 단정하지 않는다
    if gap and out["conclusion"] != "규정 없음":
        out["conclusion"] = "확인 필요"                            # 핵심 낱말을 다룬 조문이 없으면 “가능·불가”로 단정하지 않는다
    if gap and not any(all(w in c for w in gap[:3]) for c in out["caveats"]):
        out["caveats"].append(f"질의의 “{'”, “'.join(gap[:3])}”{_josa(gap[:3][-1], ('을', '를'))} 직접 다룬 조문은 찾지 못했습니다. 소관 부서에 확인하세요.")
    if not out["basis"] and out["conclusion"] not in ("규정 없음", "확인 필요"):
        out["conclusion"] = "확인 필요"                            # 근거 없이 “가능·불가”를 단정하지 않는다
        out["caveats"].insert(0, "AI 회신이 근거 조문을 짚지 못했습니다. 아래 근거 조문을 직접 확인하세요.")
    return out, ""


@bp.route("/api/regagent/advise", methods=["POST"])
def ra_advise():
    """내규 자문. body: {question, slug?(대상 내규), history?:[{q,a}], provider/api_key/model}"""
    b = _body()
    q = (b.get("question") or "").strip()
    if len(re.sub(r"\s+", "", q)) < 4:
        return jsonify({"success": False, "error": "질의 내용을 한 문장 이상 적어 주세요."}), 400
    if len(q) > 1000:
        return jsonify({"success": False, "error": "질의가 너무 깁니다(1,000자 이내)."}), 400
    slug = (b.get("slug") or "").strip()
    if slug and not find_reg(slug, ""):
        return jsonify({"success": False, "error": "지정한 내규를 찾을 수 없습니다."}), 404
    provider, key, _ = _ai_conf(b)
    gated = _server_ai_gate(b, provider, key)          # 서버 키 AI 호출이면 분당 상한 — 넘으면 429
    if gated is not None:
        return gated
    S = advise_sources(q, slug, syn=b.get("synonyms"))
    ans, notice = ai_advise(b, S)
    hint = ""
    if not ans:
        ans = _adv_rule_answer(q, S)
        provider, key, _ = _ai_conf(b)
        if not _ai_on(provider, key):                      # 화면 안내(회신서에는 넣지 않는다)
            hint = "규칙 기반 안내입니다. AI 키를 넣으면 질의에 맞춘 회신(결론·조건·유의사항)을 받을 수 있습니다."
    if S.get("fixed"):
        ans["caveats"] = ["질의의 " + ", ".join(f"‘{a}’{_josa(a, ('은', '는'))} ‘{c}’{_josa(c, ('으로', '로'))}" for a, c in S["fixed"]) + " 읽고 찾았습니다."] + list(ans.get("caveats") or [])
    return jsonify({"success": True, "question": q, "scope": slug, "ai": "model" in ans, "notice": notice or hint,
                    "semantic": S["semantic"], "tokens": S["tokens"], "unmatched": S.get("unmatched", []),
                    "gap": S.get("gap", []), "mapped": S.get("mapped", {}),
                    "sources": S["sources"], "laws": S["laws"], "terms": S.get("terms", []),
                    "term_conflicts": S.get("term_conflicts", []), "delegations": S.get("delegations", []), **ans})


# ══════════════════════════════════════════════════════════════════════════
# 내규 자문 참고 — 법제처 법령해석례(정부 부처·민원인 질의에 대한 법제처의 법령 해석)
# 내규는 상위법·정부 규정을 따라 만든 것이 많아 같은 쟁점의 해석례가 판단에 참고가 된다(내규 자체의 해석은 아니다)
# ══════════════════════════════════════════════════════════════════════════
_EXPC_CACHE: dict = {}
_EXPC_TTL = 6 * 3600


def _expc_date(v: str) -> str:
    d = re.sub(r"\D", "", v or "")[:8]
    return f"{d[:4]}.{d[4:6]}.{d[6:8]}" if len(d) == 8 else (v or "").strip()


def _expc_cut(v: str, n: int) -> str:
    v = re.sub(r"\s+", " ", (v or "").replace("<br/>", " ")).strip()
    return v if len(v) <= n else v[:n].rstrip() + "…"


def expc_search(q: str, laws: list) -> dict:
    """질의 → 관련 법령해석례 최대 5건(위 3건은 질의요지·회답 요약 포함).
    안건명에서 질의 핵심 낱말을 둘씩 묶어(AND) 찾고, 본문 검색(핵심 낱말 + 근거 조문이 인용한 법령명)으로 보탠다.
    안건명에 핵심 낱말이 둘 이상(핵심 낱말이 하나뿐이면 하나) 나오거나 본문에 모두 나온 것만 남겨 엉뚱한 해석례를 줄인다."""
    xml = _CTX.get("law_xml")
    if not xml:
        return {"items": [], "error": "법제처 조회를 사용할 수 없습니다."}
    _, _, _, groups = _adv_query(q)
    core = [g for g in groups if not g["generic"] and len(g["w"]) >= 2][:4]
    if not core:
        return {"items": [], "core": []}
    laws = [re.sub(r"\s+", " ", str(x)).strip() for x in (laws or []) if _LAW_NAME_OK.search(str(x).strip())][:2]
    ck = (tuple(g["w"] for g in core), tuple(laws))
    c = _EXPC_CACHE.get(ck)
    if c and time.time() - c["at"] < _EXPC_TTL:
        return c["v"]
    ws = [g["w"] for g in core]
    queries = [(" ".join(ws[:3] + laws[:1]), "2")]
    queries += [(f"{a} {b}", "1") for i, a in enumerate(ws[:3]) for b in ws[i + 1:3]] or [(ws[0], "1")]
    if len(ws) >= 2:
        queries += [(w, "1") for w in sorted(ws[:3], key=len, reverse=True)[:2]]   # 낱말 하나로만 나온 안건명도 후보로(점수에서 거른다)
    import concurrent.futures as cf
    budget = float(os.environ.get("LAW_LOOKUP_BUDGET", "15")) * 0.6
    t0 = time.time()
    found, failed = {}, 0

    def search(qs):
        qq, sec = qs
        root = xml("lawSearch.do", {"target": "expc", "query": qq, "search": sec, "display": "20"}, timeout=(4, 8))
        return sec, [el for el in root.iter("expc")]
    ex = cf.ThreadPoolExecutor(max_workers=4)
    futs = [ex.submit(search, x) for x in queries]
    done, pending = cf.wait(futs, timeout=budget)
    for f in done:
        try:
            sec, els = f.result()
        except Exception:
            failed += 1
            continue
        for el in els:
            sid = (el.findtext("법령해석례일련번호") or "").strip()
            title = re.sub(r"\s+", " ", el.findtext("안건명") or "").strip()
            if not sid.isdigit() or not title:
                continue
            x = found.setdefault(sid, {"id": sid, "title": title, "no": (el.findtext("안건번호") or "").strip(),
                                       "date": _expc_date(el.findtext("회신일자") or ""),
                                       "org": (el.findtext("질의기관명") or "").strip(),
                                       "by": (el.findtext("회신기관명") or "").strip(), "body": False})
            x["body"] = x["body"] or sec == "2"
    failed += len(pending)
    tk = lambda t: re.sub(r"\s+", "", t)
    need = min(2, len(core))
    cand = []
    for x in found.values():
        t = tk(x["title"])
        # 낱말 자체(또는 동의어)가 있거나, 나눈 조각(육아·휴직)이 모두 있을 때만 — 「계약직원」의 조각 「직원」 하나로 「임직원」에 걸리지 않게
        match = [g["w"] for g in core if any(tk(a) in t for a in [g["w"]] + list(g.get("syn") or []))
                 or (len(g["alts"]) > 2 and all(tk(a) in t for a in g["alts"][1:]))]
        if len(match) < need and not x["body"]:                 # 본문 검색은 핵심 낱말이 모두 나온 해석례만 준다
            continue
        x["score"] = len(match) * 2 + any(tk(nm) in t for nm in laws) + x["body"]
        x["match"] = match
        cand.append(x)
    cand.sort(key=lambda x: (-x["score"], -int(re.sub(r"\D", "", x["date"]) or 0), x["id"]))   # 점수 → 최신 회신
    items, seen_t = [], set()
    for x in cand:
        key = re.sub(r"^[^-]{1,40}-\s*", "", x["title"])    # 같은 안건을 여러 기관이 물어 제목만 다른 해석례는 최신 것 하나만
        if key not in seen_t:
            seen_t.add(key)
            items.append(x)
    items = items[:5]

    def detail(x):
        root = xml("lawService.do", {"target": "expc", "ID": x["id"]}, timeout=(4, 8))
        return x, root
    left = max(1.0, budget - (time.time() - t0))
    dfuts = [ex.submit(detail, x) for x in items[:3]]
    ddone, _ = cf.wait(dfuts, timeout=left)
    for f in ddone:
        try:
            x, root = f.result()
        except Exception:
            continue
        x["question"] = _expc_cut(root.findtext(".//질의요지") or "", 300)
        x["answer"] = _expc_cut(root.findtext(".//회답") or "", 500)
        x["date"] = _expc_date(root.findtext(".//해석일자") or "") or x["date"]
    ex.shutdown(wait=False, cancel_futures=True)
    for x in items:
        x["url"] = f"https://www.law.go.kr/LSW/expcInfoP.do?expcSeq={x['id']}"
        x["title"] = re.sub(r"^[^-]{1,40}-\s*", "", x["title"]) or x["title"]
        x.pop("score", None)
    v = {"items": items, "core": ws, "laws": laws}
    if failed and not items:
        v["error"] = "법제처 응답이 늦거나 실패했습니다. 잠시 뒤 다시 시도하세요."
    elif not failed:
        _EXPC_CACHE[ck] = {"at": time.time(), "v": v}
    return v


@bp.route("/api/regagent/expc", methods=["POST"])
def ra_expc():
    """내규 자문 참고용 법령해석례. body: {question, laws?:[근거 조문이 인용한 법령명]}"""
    b = _body()
    q = str(b.get("question") or "").strip()
    if len(re.sub(r"\s+", "", q)) < 4 or len(q) > 1000:
        return jsonify({"success": False, "error": "질의 내용을 확인하세요."}), 400
    laws = b.get("laws") if isinstance(b.get("laws"), list) else []
    if not law_ready():                                          # 법제처 아이디가 없으면 부르지 않고 이유를 알린다(‘잠시 뒤 다시’가 아니다)
        return jsonify({"success": True, "items": [], "error": LAW_OC_MISSING, "law_oc_missing": True})
    try:
        v = expc_search(q, laws)
    except Exception as e:                                       # 해석례는 참고 자료 — 실패해도 자문 회신은 그대로 쓴다
        v = {"items": [], "error": f"법령해석례 조회 실패: {_redact_oc(e)[:80]}"}
    return jsonify({"success": True, **v})


# ══════════════════════════════════════════════════════════════════════════
# 작업 실적 대장 — 저장한 산출물(회신서·개정안·제출 패키지 …)의 메타데이터만 남긴다(본문·질의·이름은 남기지 않음)
# 쓰기 가능한 서버(로컬·VM)는 LEDGER_DIR(기본 ledger/)에 월별 JSONL 로 모으고, 읽기 전용 배포는 브라우저 대장만 쓴다
# ══════════════════════════════════════════════════════════════════════════
_LEDGER_KINDS = {"advise": "자문 회신", "enact": "제정안 문서", "amend": "개정안 문서", "submit": "심의 제출 패키지",
                 "bulk": "일괄 정비 문서", "plan": "추진계획표"}
_LEDGER_LOCK = threading.Lock()


def ledger_enabled() -> bool:
    """기관 전체 실적 대장은 기본으로 끈다. LEDGER_ENABLED=1 일 때만 서버에 모은다(브라우저 대장은 늘 동작)."""
    return (os.environ.get("LEDGER_ENABLED") or "").strip().lower() in ("1", "true", "yes", "on")


def _ledger_dir() -> str:
    return os.environ.get("LEDGER_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "ledger")


def _ledger_local_dir() -> str:
    sc = _org_scope()
    return os.path.join(_ledger_dir(), sc) if sc else _ledger_dir()


def ledger_record(b: dict) -> dict:
    """화면이 보낸 실적 → 저장할 메타데이터(정해진 칸만, 길이·범위 제한)."""
    import datetime as _dt
    kind = str(b.get("kind") or "")
    if kind not in _LEDGER_KINDS:
        raise ValueError("알 수 없는 산출물 종류입니다.")
    n = lambda k: _clamp_int(b.get(k), 0, 9999, 0)
    now = _dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(hours=9)
    at = now.strftime("%Y-%m-%d %H:%M")
    if b.get("resend"):                                        # 다시 보낸 기록만 처음 저장한 때(ts, 최근 7일 안)로 — 서버 시간대(KST)로 바꿔 적는다
        try:
            t = _dt.datetime.fromtimestamp(float(b.get("ts")) / 1000, _dt.timezone.utc) + _dt.timedelta(hours=9)
            if now - _dt.timedelta(days=7) <= t <= now:
                at = t.strftime("%Y-%m-%d %H:%M")
        except (TypeError, ValueError, OverflowError, OSError):
            pass
    rec = {"at": at, "kind": kind,
           "reg": re.sub(r"\s+", " ", str(b.get("reg") or ""))[:80], "ai": re.sub(r"[^\w:.\-]", "", str(b.get("ai") or ""))[:60],
           "total": n("total"), "edited": n("edited"), "reviewed": bool(b.get("reviewed")),
           "cites": n("cites"), "cites_ok": n("cites_ok"), "fmt": "docx" if b.get("fmt") == "docx" else "hwpx"}
    rec["edited"] = min(rec["edited"], rec["total"])
    rec["cites_ok"] = min(rec["cites_ok"], rec["cites"])
    return rec


_LEDGER_RATE: dict = {}
_LEDGER_PER_HOUR = _clamp_int(os.environ.get("LEDGER_PER_HOUR"), 1, 100000, 600)


def _ledger_gh():
    """내규 등록과 같은 GitHub 설정(GITHUB_TOKEN·GITHUB_REPO)이 있으면 그 모듈을, 없으면 None."""
    return _gh_mod()


def _ledger_prefix() -> str:
    """대장 위치(GitHub 브랜치·로컬 폴더 안). 기관 선택 모드면 기관마다 따로 둔다 — 기관끼리 실적이 섞이지 않게."""
    sc = _org_scope()
    return f"ledger/{sc}" if sc else "ledger"


def _ledger_branch() -> str:
    return (os.environ.get("LEDGER_BRANCH") or "ledger-data").strip() or "ledger-data"


def _ledger_gh_read(gh, path: str, ref: str):
    """(내용 bytes, sha). 1MB 가 넘는 파일은 Contents API 가 content 를 비워 주므로 blob 으로 받는다."""
    import base64
    d = gh._gh("GET", f"/contents/{path}", params={"ref": ref})
    raw = d.get("content") or ""
    if not raw and d.get("sha") and d.get("size", 1):
        raw = (gh._gh("GET", f"/git/blobs/{d['sha']}") or {}).get("content") or ""
    return base64.b64decode(raw), d.get("sha")


def _ledger_gh_append(gh, rec: dict) -> None:
    """읽기 전용 배포: 실적을 별도 브랜치(LEDGER_BRANCH, 기본 ledger-data)의 월별 파일에 덧붙여 커밋한다.
    배포 브랜치가 아니므로 재배포가 일어나지 않는다(vercel.json 에서 이 브랜치 배포를 끈다)."""
    import base64
    br, path = _ledger_branch(), f"{_ledger_prefix()}/{rec['at'][:7]}.jsonl"
    try:
        gh._gh("GET", f"/git/ref/heads/{br}")
    except Exception as e:
        if getattr(e, "status", None) != 404:
            raise
        head = gh._gh("GET", f"/git/ref/heads/{gh.GITHUB_BRANCH}")["object"]["sha"]
        gh._gh("POST", "/git/refs", json={"ref": f"refs/heads/{br}", "sha": head})
    for attempt in range(2):                                   # 동시에 저장하면 sha 가 어긋난다 — 한 번 다시 읽어 붙인다
        old, sha = b"", None
        try:
            old, sha = _ledger_gh_read(gh, path, br)
        except Exception as e:
            if getattr(e, "status", None) != 404:
                raise
        body = {"message": f"실적 대장: {_LEDGER_KINDS[rec['kind']]} {rec['reg']}".strip(), "branch": br,
                "content": base64.b64encode(old + (json.dumps(rec, ensure_ascii=False) + "\n").encode("utf-8")).decode()}
        if sha:
            body["sha"] = sha
        try:
            gh._gh("PUT", f"/contents/{path}", json=body)
            return
        except Exception as e:
            if attempt or getattr(e, "status", None) not in (409, 422):
                raise


@bp.route("/api/regagent/ledger", methods=["POST"])
def ra_ledger_add():
    if not ledger_enabled():
        return jsonify({"success": True, "stored": False, "disabled": True})
    try:
        rec = ledger_record(_body())
    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400
    # 접속 주소는 요청자가 바꿀 수 없는 remote_addr 로 센다(X-Forwarded-For 는 위조 가능). 기관이 한 주소(NAT)로
    # 나가도 막히지 않을 만큼 넉넉히 두고, 넘치면 버리지 않고 화면이 나중에 다시 보내게 한다(retry)
    ip = request.remote_addr or ""
    now = time.time()
    hits = [t for t in _LEDGER_RATE.get(ip, []) if now - t < 3600]
    if len(hits) >= _LEDGER_PER_HOUR:
        return jsonify({"success": True, "stored": False, "retry": True, "record": rec, "why": "잠시 뒤 다시 기록합니다."})
    _LEDGER_RATE[ip] = hits + [now]
    gh = _ledger_gh()
    if gh:
        try:
            _ledger_gh_append(gh, rec)
            _LEDGER_SUM["at"] = 0
            return jsonify({"success": True, "stored": True, "where": "github", "record": rec})
        except Exception as e:
            print(f"[ledger] GitHub 기록 실패: {e}")
            return jsonify({"success": True, "stored": False, "retry": True, "record": rec, "why": "기관 대장에 기록하지 못했습니다."})
    d = _ledger_local_dir()
    try:
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, rec["at"][:7] + ".jsonl")
        if os.path.exists(path) and os.path.getsize(path) > 5 * 1024 * 1024:
            return jsonify({"success": True, "stored": False, "record": rec, "why": "이번 달 대장 파일이 가득 찼습니다."})
        with _LEDGER_LOCK, open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:                                            # 읽기 전용이고 GitHub 설정도 없으면 화면의 브라우저 대장만 남는다
        return jsonify({"success": True, "stored": False, "record": rec})
    _LEDGER_SUM["at"] = 0
    return jsonify({"success": True, "stored": True, "where": "local", "record": rec})


def ledger_summary(recs: list) -> list:
    """월별 집계: 산출물 수·종류별·AI 활용·검토 확인·AI 조문 수정 비율·인용 원문 일치."""
    months = {}
    for r in recs:
        m = months.setdefault(str(r.get("at", ""))[:7], {"month": str(r.get("at", ""))[:7], "count": 0, "kinds": {}, "ai": 0,
                                                         "reviewed": 0, "total": 0, "edited": 0, "cites": 0, "cites_ok": 0})
        m["count"] += 1
        m["kinds"][r.get("kind", "")] = m["kinds"].get(r.get("kind", ""), 0) + 1
        m["ai"] += 1 if r.get("ai") else 0
        m["reviewed"] += 1 if r.get("reviewed") else 0
        for k in (("total", "edited") if r.get("ai") else ()) + ("cites", "cites_ok"):   # AI 조문 수는 AI 산출물에서만 센다
            m[k] += _clamp_int(r.get(k), 0, 9999, 0)
    return sorted(months.values(), key=lambda x: x["month"], reverse=True)


_LEDGER_SUM: dict = {"at": 0, "v": None}


def _ledger_lines() -> tuple:
    """(대장을 읽을 수 있는지, 기록 목록) — GitHub 브랜치 또는 로컬 폴더, 최근 24개월."""
    recs = []

    def take(text):
        for line in (text or "").splitlines():
            try:
                recs.append(json.loads(line))
            except ValueError:
                continue
    gh = _ledger_gh()
    if gh:
        try:
            pre = _ledger_prefix()
            files = gh._gh("GET", f"/contents/{pre}", params={"ref": _ledger_branch()})
        except Exception as e:
            return (getattr(e, "status", None) == 404), []        # 아직 기록이 없으면 빈 대장
        files = files if isinstance(files, list) else []
        for f in sorted([x for x in files if isinstance(x, dict) and x.get("type", "file") == "file"
                         and str(x.get("name", "")).endswith(".jsonl")], key=lambda x: x["name"])[-24:]:
            try:
                take(_ledger_gh_read(gh, f"{pre}/{f['name']}", _ledger_branch())[0].decode("utf-8", "replace"))
            except Exception:
                continue
        return True, recs
    d = _ledger_local_dir()
    try:
        os.makedirs(d, exist_ok=True)                           # 아직 기록이 없어도 쓸 수 있으면 빈 대장
        if not os.access(d, os.W_OK):
            return False, []
        for fn in sorted(x for x in os.listdir(d) if x.endswith(".jsonl"))[-24:]:
            if fn.endswith(".jsonl"):
                with open(os.path.join(d, fn), encoding="utf-8") as f:
                    take(f.read())
    except OSError:
        return False, []
    return True, recs


@bp.route("/api/regagent/ledger", methods=["GET"])
def ra_ledger_sum():
    """기관 전체 실적(월별 집계만 — 개별 기록은 내주지 않는다)."""
    if not ledger_enabled():
        return jsonify({"success": True, "kinds": _LEDGER_KINDS, "available": False, "disabled": True, "months": []})
    sc = _org_scope()
    if _LEDGER_SUM["v"] is None or _LEDGER_SUM.get("scope") != sc or time.time() - _LEDGER_SUM["at"] > 120:
        ok, recs = _ledger_lines()
        _LEDGER_SUM.update(at=time.time(), scope=sc, v={"available": ok, "months": ledger_summary(recs) if ok else []})
    return jsonify({"success": True, "kinds": _LEDGER_KINDS, **_LEDGER_SUM["v"]})


# ══════════════════════════════════════════════════════════════════════════
# 용어 사전(규정 온톨로지 1단계) — 내규에서 정의한 용어·약칭을 개념으로 모으고,
# 동의어(일상어↔내규 용어 _SYN·기관 프로필 synonyms + 약칭↔정식 명칭)와 내규 사이 정의 불일치를 계산한다.
# 내보내기는 SKOS 개념(prefLabel·altLabel·definition) 꼴의 JSON-LD.
# ══════════════════════════════════════════════════════════════════════════
_GLOSS = {"key": None, "v": None}
_GLOSS_GENERIC = _TERM_GENERIC | {"법", "영", "시행령", "규정", "이 규정", "이 규칙", "기관", "본부", "센터", "협의회", "사업", "과제",
                                   "본원", "지침", "세칙", "매뉴얼", "요령", "기준", "계획", "신청인", "신청자"}


def _def_text(body: str, m) -> str:
    """정의 줄 + 그 아래 목(가. 나.) — “…다음 각 목의 어느 하나에 해당하는 자를 말한다.”까지 함께."""
    lines = body[m.end():].split("\n")
    out = [lines[0].strip()]
    for ln in lines[1:]:
        s = ln.strip()
        if not re.match(r"^[가-하]\.\s", s):
            break
        out.append(s)
    return "\n".join(x for x in out if x)[:600]


def _def_key(t: str) -> str:
    """정의 비교용 정규화: 띄어쓰기·괄호·인용·기관명·“…을 말한다” 차이는 같은 뜻으로 본다."""
    t = re.sub(r"\([^)]{0,40}\)|<[^>]{0,40}>|[「」『』“”\"'‘’·,.\s]", "", t or "")
    for w in [ORG.get("org_name"), ORG.get("org_short")]:
        if w:
            t = t.replace(re.sub(r"\s+", "", w), "")
    return re.sub(r"(?:을|를)?말한다$", "", t)


def _user_syn(extra) -> dict:
    """화면에서 더한 동의어 {일상어: [내규 용어…]} 정리(브라우저에 저장된 것을 요청마다 보낸다)."""
    out = {}
    for k, v in (extra.items() if isinstance(extra, dict) else []):
        k = str(k).strip()[:30]
        vs = [str(x).strip()[:30] for x in (v if isinstance(v, list) else [v]) if isinstance(x, (str, int)) and str(x).strip()][:6]
        if k and vs and len(out) < 200:
            out[k] = vs
    return out


_FULL_CUT = re.compile(r"(?:따라|따른|위하여|위해|의거하여|의하여|대하여|밖에|이란|^장을|(?<=[가-힣]{2})(?:은|는|을|를|에|에게|에서|으로|에는))\s+")
_FULL_DESC = re.compile(r"(?:[하되]는|한|된|당한|받은|받아|있는|없는|않는|(?<![위의대거])하여)\s|(?:^|\s)(?:자|등|사항|방법|경우|것|바|때)$|다$|^같은\s|[<＜]|^\S?$")


def _abbr_full(s: str) -> str:
    """“제7조에 의거하여 정보통신산업진흥원(이하 “산업진흥원”…)” → 정보통신산업진흥원. ‘…하는 자’ 같은 설명 구절은 정식 명칭이 아니므로 빈 값."""
    s = re.sub(r"^[①-⑳\s“”\"'‘’]+", "", s or "")
    if _FULL_DESC.search(s):                    # 자르기 전에 본다 — “상담업무를 담당하는 직원”이 ‘직원’이 되지 않게
        return ""
    s = re.sub(r"^제\s*\d+\s*조(?:\s*(?:의\s*\d+|제\s*\d+\s*[항호]))*\s*(?:의|및)\s+", "", _FULL_CUT.split(s)[-1])
    s = re.sub(r"^(?:(?:및|또는|그|이|각|의|등[의과을에]?|내의|호의)\s+)+", "", s).strip()
    return "" if _FULL_DESC.search(s) else s


def glossary() -> dict:
    """{terms: {용어: {term, defs:[{reg, slug, no, title, kind, text, key}], full:[정식 명칭], conflict, groups}}}"""
    regs = all_regs()
    rk = _regs_key(regs)
    hit, v = _cache_get(_GLOSS, rk)
    if hit:
        return v
    terms = {}

    def put(t, d):
        t = re.sub(r"\s+", " ", t).strip()
        if not t or len(t) > 30 or re.search(r"[○△□◇]", t):
            return
        e = terms.setdefault(t, {"term": t, "defs": [], "full": []})
        if not any(x["slug"] == d["slug"] and x["no"] == d["no"] and x["kind"] == d["kind"] for x in e["defs"]):
            e["defs"].append(d)
    for r in regs:
        for a in r["articles"]:
            if a["deleted"]:
                continue
            body = a["body"]
            base = {"reg": r["title"], "slug": r["slug"], "no": a["no"], "title": a["title"]}
            for m in _DEF_LINE.finditer(body):
                t = re.sub(r"\s+", " ", m.group(1)).strip()
                if m.group(0).rstrip().endswith("함은"):
                    t = re.sub(r"(?<=[가-힣]{2})(?:이|라)$", "", t)
                txt = _def_text(body, m)
                put(t, dict(base, kind="def", text=txt, key=_def_key(txt.split("\n")[0])))
            for m in _ABBR_DEF.finditer(body):
                fm = re.search(r"([^\s,.()（）「」]{2,20}(?:\s[^\s,.()（）「」]{1,12}){0,3})\s*$", body[max(0, m.start() - 60):m.start()])
                full = re.sub(r"^(?:및|또는|그|이|각|등|의)\s+", "", fm.group(1)).strip() if fm else ""
                nm = _abbr_full(full)
                put(m.group(1), dict(base, kind="abbr", text=f"{nm or full}(약칭)" if full else "약칭", key="", full=nm or full))
                full = nm
                if full and full != m.group(1):
                    e = terms.get(re.sub(r"\s+", " ", m.group(1)).strip())      # “○○사” 같은 자리표시는 put 이 담지 않는다
                    if e is not None and full not in e["full"]:
                        e["full"].append(full)
    for t, e in terms.items():
        dd = [d for d in e["defs"] if d["kind"] == "def"]
        reps = []                                         # 뜻이 같은 정의끼리 묶는다(표현이 조금 달라도 같은 뜻)
        for d in dd:
            for rp in reps:
                if difflib.SequenceMatcher(None, rp[0]["key"], d["key"]).ratio() >= 0.85:
                    rp.append(d)
                    break
            else:
                reps.append([d])
        e["variants"] = len(reps)
        e["regs"] = sorted({d["reg"] for d in e["defs"]})
        e["conflict"] = len(reps) > 1 and len({d["reg"] for d in dd}) > 1 and t not in _GLOSS_GENERIC
    v = {"terms": terms}
    _cache_put(_GLOSS, rk, v=v)
    return v


def synonyms(word: str, extra=None) -> list:
    """동의어: 일상어↔내규 용어(_SYN·기관 프로필 synonyms·화면에서 더한 것) + 약칭↔정식 명칭
    (약칭의 정식 명칭이 하나뿐일 때만 — 내규마다 다른 약칭은 묶지 않는다)."""
    w = (word or "").strip()
    m = dict(_SYN)
    for k, v in _user_syn(extra).items():
        m[k] = list(dict.fromkeys(list(m.get(k, [])) + v))
    out = list(m.get(w, [])) + [k for k, v in m.items() if w in v]
    e = glossary()["terms"].get(w)
    if e and len(e["full"]) == 1 and len(e["full"][0]) <= 20:
        out.append(e["full"][0])
    for t, e2 in glossary()["terms"].items():
        if len(e2["full"]) == 1 and e2["full"][0] == w and t not in _GLOSS_GENERIC:
            out.append(t)
    return [x for i, x in enumerate(out) if x and x != w and x not in out[:i]][:8]


def def_conflicts(arts: list, title: str = "") -> list:
    """이 조문들에서 정의한 용어가 다른 내규의 정의와 뜻이 다른지 → [(no, term, [다른 내규명])]"""
    g = glossary()["terms"]
    out = []
    for a in arts:
        if a.get("deleted"):
            continue
        for m in _DEF_LINE.finditer(a.get("body", "")):
            t = re.sub(r"\s+", " ", m.group(1)).strip()
            e = g.get(t)
            if not e or t in _GLOSS_GENERIC:
                continue
            k = _def_key(_def_text(a["body"], m).split("\n")[0])
            others = [d for d in e["defs"] if d["kind"] == "def" and _nk(d["reg"]) != _nk(title)]
            if others and not any(difflib.SequenceMatcher(None, k, d["key"]).ratio() >= 0.85 for d in others):
                out.append((a["no"], t, sorted({d["reg"] for d in others})))
    return out


def _gloss_row(e: dict, extra=None, full: bool = False) -> dict:
    row = {"term": e["term"], "regs": e["regs"], "n_defs": len(e["defs"]), "variants": e.get("variants", 0),
           "conflict": e["conflict"], "abbr": all(d["kind"] == "abbr" for d in e["defs"]), "full": e["full"][:3],
           "synonyms": synonyms(e["term"], extra)}
    if full:
        row["defs"] = [{k: d[k] for k in ("reg", "slug", "no", "title", "kind", "text")} for d in e["defs"]]
    return row


@bp.route("/api/regagent/terms", methods=["POST"])
def ra_terms():
    """용어 사전. body: {q?, filter?: all|conflict|abbr|def, term?(한 용어 상세), synonyms?:{일상어: [내규 용어]}}"""
    b = _body()
    extra = _user_syn(b.get("synonyms"))
    g = glossary()["terms"]
    if str(b.get("term") or "").strip():
        e = g.get(str(b["term"]).strip())
        if not e:
            return jsonify({"success": False, "error": "그 용어를 정의한 내규가 없습니다."}), 404
        return jsonify({"success": True, "item": _gloss_row(e, extra, True)})
    q = re.sub(r"\s+", "", (b.get("q") or "").strip())[:30]
    f = str(b.get("filter") or "all").strip()
    rows = []
    for t, e in g.items():
        if q and q not in t.replace(" ", "") and not any(q in s for s in synonyms(t, extra)) \
                and not any(q in re.sub(r"\s+", "", x) for x in e["full"]):
            continue
        if f == "conflict" and not e["conflict"]:
            continue
        if f == "abbr" and not all(d["kind"] == "abbr" for d in e["defs"]):
            continue
        if f == "def" and not any(d["kind"] == "def" for d in e["defs"]):
            continue
        rows.append(_gloss_row(e, extra))
    rows.sort(key=lambda x: (not x["conflict"], -len(x["regs"]), x["term"]))
    allv = list(g.values())
    off = _clamp_int(b.get("offset"), 0, 100000, 0)            # “더 보기” — 400개씩 이어 받는다
    return jsonify({"success": True, "total": len(allv), "count": len(rows), "offset": off, "items": rows[off:off + 400],
                    "stats": {"terms": len(allv), "conflict": sum(1 for e in allv if e["conflict"]),
                              "multi": sum(1 for e in allv if len(e["regs"]) > 1),
                              "synonyms": len(_SYN) + len(extra)}})


def _org_nodes(base: str) -> list:
    """조직도·위원회를 W3C ORG 꼴로(org:OrganizationalUnit·org:subOrganizationOf·org:purpose)."""
    E = entities()
    uid = lambda n: base + "unit/" + re.sub(r"\s+", "_", n)
    out = [{"@id": base + "org", "@type": "org:FormalOrganization", "rdfs:label": ORG["org_name"]}]
    for u in E["units"].values():
        n = {"@id": uid(u["name"]), "@type": "org:OrganizationalUnit", "rdfs:label": u["name"],
             "org:subOrganizationOf": {"@id": uid(u["parent"]) if u["parent"] in E["units"] else base + "org"},
             "dcterms:source": f"{base}reg/{u['src']['slug']}#{u['src']['no']}"}
        if u.get("duty"):
            n["org:purpose"] = u["duty"]
        out.append(n)
    refs = {}
    for x in law_links()["rows"]:
        refs.setdefault(f"{base}reg/{x['slug']}#{x['no']}", []).append(f"{base}law/{x['law'].replace(' ', '_')}#{x['art']}")
    out += [{"@id": k, "dcterms:references": [{"@id": u} for u in dict.fromkeys(v)]} for k, v in refs.items()]
    for c in E["committees"].values():
        n = {"@id": base + "committee/" + re.sub(r"\s+", "_", c["id"]), "@type": "org:OrganizationalUnit",
             "rdfs:label": c["name"], "org:classification": "회의체", "org:subOrganizationOf": {"@id": base + "org"},
             "dcterms:source": f"{base}reg/{c['slug']}#{c['no']}"}
        if c["functions"]:
            n["org:purpose"] = c["functions"]
        if c["chair"]:
            n["rdfs:comment"] = f"위원장: {c['chair']}" + (f", 구성: {c['size']}" if c["size"] else "")
        out.append(n)
    return out


@bp.route("/api/regagent/ontology")
def ra_ontology():
    """용어 사전 내보내기 — SKOS 개념(JSON-LD). 내규·조문은 dcterms:source 로 가리킨다."""
    g = glossary()["terms"]
    base = "urn:koat-reg:"
    concepts = []
    for t, e in sorted(g.items()):
        c = {"@id": base + "term/" + t.replace(" ", "_"), "@type": "skos:Concept", "skos:prefLabel": {"@value": t, "@language": "ko"}}
        alts = synonyms(t) + e["full"]
        if alts:
            c["skos:altLabel"] = [{"@value": x, "@language": "ko"} for x in dict.fromkeys(alts)]
        defs = [d for d in e["defs"] if d["kind"] == "def"]
        if defs:
            c["skos:definition"] = [{"@value": d["text"], "@language": "ko", "dcterms:source": f"{base}reg/{d['slug']}#{d['no']}",
                                     "rdfs:comment": f"「{d['reg']}」 {art_label(d['no'])}"} for d in defs]
        if e["conflict"]:
            c["skos:note"] = f"내규마다 정의가 다름({e['variants']}가지)"
        concepts.append(c)
    doc = {"@context": {"skos": "http://www.w3.org/2004/02/skos/core#", "dcterms": "http://purl.org/dc/terms/",
                        "rdfs": "http://www.w3.org/2000/01/rdf-schema#", "org": "http://www.w3.org/ns/org#"},
           "@id": base + "scheme", "@type": "skos:ConceptScheme", "dcterms:title": f"{ORG['org_name']} {ORG['reg_word']} 용어 사전",
           "skos:hasTopConcept": concepts, "@included": _org_nodes(base)}
    resp = jsonify(doc)
    resp.headers["Content-Disposition"] = "attachment; filename=reg_glossary.jsonld"
    return resp


# ══════════════════════════════════════════════════════════════════════════
# 조직·직위·위원회(규정 온톨로지 2단계) — 직제 조문에서 조직도를, 설치 조문(“…위원회를 둔다”)에서 위원회와
# 구성(인원·위원장·간사)·기능을, 직위·기능 부서(주관부서 등)는 내규에 나온 곳을 모은다.
# ══════════════════════════════════════════════════════════════════════════
_ENT = {"key": None, "v": None}
_BODY_SUF = r"(?:위원회|심의회|협의회|평가단|자문단|이사회)"
_CMT_SET = re.compile(r"((?:[가-힣A-Za-z0-9·]+\s){0,3}[가-힣A-Za-z0-9·]*" + _BODY_SUF + r")\s*(?:\([^)]{0,40}\)\s*)?(?:를|을)\s*(?:둔다|둘\s*수\s*있다|설치|구성)")
_CMT_GENERIC = {"위원회", "심의위원회", "평가위원회", "운영위원회", "심사위원회", "선정위원회", "선정평가위원회", "추진위원회", "조사위원회",
                "실무협의회", "실무소위원회", "실무위원회", "소위원회", "분과위원회", "운영실무위원회", "자문위원회", "심의회", "협의회", "평가단",
                "자문단", "점검위원회", "연장심사위원회", "최종평가위원회"}
_UNIT_KIND = (("본부", "본부장"), ("센터", "센터장"), ("캠퍼스", "캠퍼스장"), ("실", "실장"), ("팀", "팀장"), ("단", "단장"))
_UNIT_RE = r"[가-힣A-Za-z]{1,16}(?:본부|센터|캠퍼스|실|팀|단)"
_ROOMS = {"사무실", "연구실", "기계실", "당직실", "회의실", "상황실", "실험실", "전산실", "자료실", "숙직실", "의무실", "휴게실", "기록관리실", "보안실",
          "통제실", "분석실", "시험실", "검정실", "교육실", "강의실", "화장실", "보존실", "기록실", "문서고실"}
_ROLE_DEF = [("{head}", "기관장", r"(?<![가-힣]){w}(?![가-힣]*(?:실|회|단|팀))"), ("{deputy}", "임원", r"(?<![가-힣]){w}"),
             ("상임이사", "임원", r"(?<!비){w}"), ("비상임이사", "임원", r"{w}"), ("감사", "임원", r"(?<![가-힣]){w}(?=는|가|에게|의\s*직무|를\s*보좌)"),
             ("본부장", "부서장", r"{w}"), ("실장", "부서장", r"(?<!연구){w}"), ("팀장", "부서장", r"{w}"), ("센터장", "부서장", r"{w}"),
             ("부서장", "부서장", r"{w}|부서의\s*장"), ("위원장", "회의체", r"(?<!부){w}"), ("간사", "회의체", r"(?<![가-힣]){w}")]
_DEPT_ROLE = re.compile(r"(?<![가-힣])([가-힣]{1,8}(?:담당부서|주관부서|총괄부서|관리부서|전담부서|소관부서|주무부서|처리부서|운용부서))")


def _cmt_name(raw: str) -> str:
    """설치 문장의 앞부분 → 위원회 이름. “…을 위하여 민 간기술이전심의회”처럼 끊긴 띄어쓰기도 붙인다."""
    toks = raw.split()
    keep = [toks.pop()]
    while toks:
        t = toks.pop()
        if re.search(r"[을를이가은는에의여서고며다한된될할와과로라해시우면게도만]$", t) or t in ("다음", "각", "그", "이", "및", "또는", "본원", ORG.get("org_short") or "", ORG.get("org_name") or "") \
                or len(keep) >= 3:
            break
        keep.insert(0, t)
    nm = re.sub(r"^.*?(?:위해|위하여|따라|관해|관하여|경우|반드시|하기)(?=[가-힣A-Z]{3})", "", "".join(keep))
    for w in [ORG.get("org_short"), ORG.get("org_name")]:
        if w and nm.startswith(re.sub(r"\s+", "", w)) and len(nm) > len(re.sub(r"\s+", "", w)) + 2:
            nm = nm[len(re.sub(r"\s+", "", w)):]
    return nm


def _cmt_detail(r: dict, i: int, name: str) -> dict:
    """설치 조문과 그 뒤 조문(구성·위원장·간사·기능)에서 위원회 정보를 뽑는다."""
    arts = [a for a in r["articles"][i:i + 5] if not a["deleted"]]
    keep = [arts[0]]
    for a in arts[1:]:
        if _CMT_SET.search(a["body"]) and _cmt_name(_CMT_SET.search(a["body"]).group(1)) != name:
            break                                      # 다른 위원회의 설치 조문부터는 그 위원회 것
        if not re.search(r"구성|위원|간사|기능|임무|의결|운영|회의|의장", a["title"] + a["body"][:60]):
            break
        keep.append(a)
    ids = {a["no"] for a in keep}
    for a in r["articles"]:                            # 구성·위원장 조문이 떨어져 있으면(“제7조(위원회의 구성)”) 함께
        if a["deleted"] or a["no"] in ids or not re.search(r"구성|위원장|간사|기능", a["title"]):
            continue
        k = re.sub(r"\s+", "", a["title"] + a["body"][:200])
        if name in k or (len(keep) > 1 and re.sub(r"\s+", "", r["title"]).startswith(name)) or \
                (r["title"].replace(" ", "").startswith(name) and "위원회" in k):
            keep.append(a)
            ids.add(a["no"])
    return dict(_cmt_fields("\n".join(a["body"] for a in keep)), arts=[a["no"] for a in keep])


def _cmt_fields(txt: str) -> dict:
    """위원회 조문 글 → 구성 인원·위원장·간사·기능(심의 사항)."""
    out = {"size": "", "chair": "", "secretary": "", "functions": [], "verb": ""}
    ms = [re.search(r"(?:위원장\s*(?:1\s*[명인]\s*)?(?:을|를)?\s*포함(?:한|하여|하는)\s*)?((?:\d+\s*[명인]\s*이상\s*)?\d+\s*[명인]\s*(?:이상|이하|이내))(?:의\s*(?:내·외부|내부|외부)?\s*위원|으로|의\s*위원)", txt),
          re.search(r"((?:각\s*)?\d+\s*[명인](?:\s*내외)?)\s*(?:의|으로)?\s*위원\s*으로\s*구\s*성", txt)]
    m = min((x for x in ms if x), key=lambda x: x.start(), default=None)   # 앞 조문(구성 조문)의 것
    if m:
        out["size"] = re.sub(r"\s+", " ", m.group(1)).replace("인", "명")
    elif re.search(r"이사\s*전원으로\s*구성", txt):
        out["size"] = "이사 전원"
    m = (re.search(r"(?:위원장|의장)은\s*([^,.。\n]{1,40}?)(?:이|가)\s*(?:되|맡|겸|한다)", txt)
         or re.search(r"위원장은\s*([가-힣]{2,14}?)\s*(?:,|(?:으로|로)\s*(?:하|한))", txt)
         or re.search(r"([가-힣]{2,14})\s*\(\s*위원장\s*\)", txt)
         or re.search(r"([^,.。\n]{1,30}?)(?:은|는)\s*그\s*의장이\s*된다", txt))
    if m:
        out["chair"] = re.sub(r"^(?:위원장은|의장은)\s*", "", m.group(1)).strip()
        for w in [ORG.get("org_short"), ORG.get("org_name")]:
            if w and out["chair"].startswith(w + " "):
                out["chair"] = out["chair"][len(w) + 1:]
    elif re.search(r"위원장은\s*[^.\n]{0,20}호선", txt):
        out["chair"] = "위원 중에서 호선"
    m = (re.search(r"[^.\n]*간사[^.\n]*(?:지명|중에서|맡|된다|둔다|두되|둔다|위촉|으로\s*한다)[^.\n]*", txt)
         or re.search(r"[^.\n]*간사[^.\n]*", txt))
    if m:
        out["secretary"] = re.sub(r"^[①-⑳]\s*", "", m.group(0).strip())[:120]
    m = re.search(r"다음\s*각\s*호의?\s*사항을\s*((?:심의|의결|자문|조정|심사|평가|검토|협의)(?:[·ㆍ･\s및]*(?:심의|의결|자문|조정|심사|평가|검토|협의))*)", txt)
    if m:
        out["verb"] = re.sub(r"\s+", "", m.group(1))
        for ln in txt[m.end():].split("\n")[1:]:
            s = ln.strip()
            mm = re.match(r"^\d+\.\s*(.+)$", s)
            if not mm:
                if out["functions"]:
                    break
                continue
            if not re.match(r"^삭제", mm.group(1)):
                out["functions"].append(mm.group(1)[:80])
            if len(out["functions"]) >= 10:
                break
    return out


def _count_in(regs: list, pat) -> list:
    """이 패턴이 나온 내규별 횟수 → [{reg, slug, n}] (많은 순)."""
    out = []
    for r in regs:
        n = len(pat.findall(_live_text(r)))
        if n:
            out.append({"reg": r["title"], "slug": r["slug"], "n": n})
    return sorted(out, key=lambda x: -x["n"])


_LIVE = {"key": None, "v": ({}, {})}


def _live_text(r: dict) -> str:
    """본칙의 살아 있는 조문을 한 글로(내규 목록이 바뀌면 다시 만든다)."""
    live = _live_maps()[0]
    v = live.get(r["slug"]) if r.get("slug") else None
    if v is None:
        v = "\n".join(a["body"] for a in r["articles"] if not a["deleted"])
        if r.get("slug"):
            live[r["slug"]] = v
    return v


def _live_maps():
    """(살아 있는 조문 글, 빈칸 없앤 글) 슬러그별 모음 — 번들 내규 세대마다 새로. 외부 요청이면 버리는 새 모음."""
    rk = _regs_key(all_regs())
    hit, maps = _cache_get(_LIVE, rk)
    if not hit:
        maps = ({}, {})
        _cache_put(_LIVE, rk, v=maps)
    return maps


def _count_name(regs: list, nm: str) -> list:
    """이름이 나온 내규별 횟수(띄어쓰기 무시 — 원문에 “민 간기술”처럼 끊긴 곳이 있다)."""
    k = re.sub(r"\s+", "", nm)
    out = []
    for r in regs:
        ns = _live_maps()[1]
        t = ns.get(r["slug"]) if r.get("slug") else None
        if t is None:
            t = re.sub(r"\s+", "", _live_text(r))
            if r.get("slug"):
                ns[r["slug"]] = t
        n = t.count(k)
        if n:
            out.append({"reg": r["title"], "slug": r["slug"], "n": n})
    return sorted(out, key=lambda x: -x["n"])


def entities() -> dict:
    """{units:{이름: {name, kind, head, parent, children, src}}, committees:{id: {...}}, roles:[...], depts:[...]}"""
    regs = all_regs()
    rk = _regs_key(regs)
    hit, v = _cache_get(_ENT, rk)
    if hit:
        return v
    head, deputy = ORG.get("head") or "원장", ORG.get("deputy") or "부원장"
    units = {}

    def unit(nm, parent, src):
        nm = re.sub(r"\s+", "", nm)
        if nm in _ROOMS or len(nm) < 3 or not re.fullmatch(_UNIT_RE, nm):
            return
        kind = next((k for k, _ in _UNIT_KIND if nm.endswith(k)), "")
        u = units.setdefault(nm, {"name": nm, "kind": kind, "head": nm + next(h for k, h in _UNIT_KIND if k == kind)[len(kind):],
                                  "parent": "", "children": [], "src": src})
        if parent and not u["parent"] and parent != nm:
            u["parent"] = parent
    # 직제: “원장 밑에 홍보실을 두고 …”, “부원장 밑에 A본부, B본부를 둔다”, “1. 기획운영본부 : 기획조정실, AX전략실”
    for r in regs:
        if "직제" not in r["title"]:
            continue
        for a in r["articles"]:
            if a["deleted"]:
                continue
            src = {"reg": r["title"], "slug": r["slug"], "no": a["no"]}
            for m in re.finditer(r"([가-힣A-Za-z]{2,16})\s*밑에\s*([^.]{2,300}?)(?:을|를)\s*둔다", a["body"]):
                for c in re.split(r"\s*(?:(?:을|를)\s*두고|,|및|·|、)\s*", m.group(2)):
                    mu = re.search(r"(" + _UNIT_RE + r")\s*$", c)
                    if mu:
                        unit(mu.group(1), m.group(1), src)
            for m in re.finditer(r"(" + _UNIT_RE + r")에\s*두는\s*(" + _UNIT_RE + r")", a["body"]):
                unit(m.group(2), m.group(1), src)
            for m in re.finditer(r"(?m)^\s*\d+\.\s*(" + _UNIT_RE + r")\s*[:：]\s*(.+)$", a["body"]):
                par = m.group(1)
                unit(par, "", src)
                for c in re.split(r"\s*,\s*", m.group(2)):
                    unit(re.sub(r"\(.*?\)", "", c), par, src)
            m = re.match(r"^(" + _UNIT_RE + r")$", re.sub(r"\s+", "", a["title"]))
            if m and m.group(1) in units and re.search(r"업무를\s*수행", a["body"]):
                units[m.group(1)]["duty"] = re.sub(r"\s+", " ", a["body"])[:240]
                units[m.group(1)]["duty_src"] = src
    for u in units.values():
        if u["parent"] in units:
            units[u["parent"]]["children"].append(u["name"])
    # 위원회·회의체
    cmts = {}
    for r in regs:
        abbr = {}
        for i, a in enumerate(r["articles"]):
            if a["deleted"]:
                continue
            for m in _CMT_SET.finditer(a["body"]):
                nm = _cmt_name(m.group(1))
                if len(nm) < 3 or nm in ("위원회",):
                    continue
                ma = _ABBR_DEF.search(a["body"][m.start():m.end() + 40])
                generic = nm in _CMT_GENERIC
                cid = f"{nm}@{r['slug']}" if generic else nm
                if cid in cmts:                        # 이름을 딴 운영규칙(「산업안전보건위원회 운영규칙」)이 있으면 그것을 근거로
                    cmts[cid].setdefault("also", []).append({"reg": r["title"], "slug": r["slug"], "no": a["no"]})
                    if not _nk(r["title"]).startswith(_nk(nm)) or _nk(cmts[cid]["reg"]).startswith(_nk(nm)):
                        continue
                    old = cmts.pop(cid)
                    also = [x for x in old.get("also", []) if x["slug"] != r["slug"]] + [{"reg": old["reg"], "slug": old["slug"], "no": old["no"]}]
                    d = _cmt_detail(r, i, nm)
                    cmts[cid] = {"id": cid, "name": nm, "generic": generic, "reg": r["title"], "slug": r["slug"], "no": a["no"],
                                 "title": a["title"], "abbr": ma.group(1) if ma else "", "also": also, **d}
                    continue
                d = _cmt_detail(r, i, nm)
                cmts[cid] = {"id": cid, "name": nm, "generic": generic, "reg": r["title"], "slug": r["slug"], "no": a["no"],
                             "title": a["title"], "abbr": ma.group(1) if ma else "", **d}
                if ma:
                    abbr[ma.group(1)] = cid
    for c in cmts.values():                            # 「○○위원회 운영규칙」이 따로 있으면 구성·기능을 거기서 채운다
        if c["generic"]:
            continue
        r2 = next((r for r in regs if r["slug"] != c["slug"] and _nk(c["name"]) in _nk(r["title"])
                   and re.search(r"운영\s*(?:규칙|규정|지침|세칙)$", _plain_title(r["title"]))), None)
        if not r2:
            continue
        c["rules"] = {"reg": r2["title"], "slug": r2["slug"]}
        f = _cmt_fields("\n".join(a["body"] for a in r2["articles"] if not a["deleted"]
                                  and re.search(r"구성|위원장|간사|기능|설치|목적|심의|임무|의장", a["title"])))
        for k, v in f.items():
            if v and not c.get(k):
                c[k] = v
    for c in cmts.values():
        own = next(r for r in regs if r["slug"] == c["slug"])
        c["mentions"] = _count_name([own] if c["generic"] else regs, c["name"])
    # 직위·기능 부서
    roles = []
    for w, kind, p in _ROLE_DEF:
        w = w.format(head=head, deputy=deputy)
        pat = re.compile(p.format(w=re.escape(w)))
        ms = _count_in(regs, pat)
        if ms:
            roles.append({"name": w, "kind": kind, "mentions": ms, "n": sum(x["n"] for x in ms)})
    for u in units.values():
        ms = _count_name(regs, u["head"])
        if ms:
            roles.append({"name": u["head"], "kind": "부서장", "unit": u["name"], "mentions": ms, "n": sum(x["n"] for x in ms)})
    for u in units.values():
        u["mentions"] = _count_name(regs, u["name"])
    dc = {}
    for r in regs:
        for a in r["articles"]:
            if a["deleted"]:
                continue
            for m in _DEPT_ROLE.finditer(a["body"]):
                nm = re.sub(r"^(?:해당|각|그|이|관련|소속|같은)", "", m.group(1))
                if len(nm) >= 4:
                    x = dc.setdefault(nm, {})
                    x[r["slug"]] = x.get(r["slug"], 0) + 1
    g = glossary()["terms"]
    titles = {r["slug"]: r["title"] for r in regs}
    depts = []
    for nm, by in dc.items():
        e = g.get(nm)
        depts.append({"name": nm, "n": sum(by.values()), "mentions": sorted([{"reg": titles[s], "slug": s, "n": n} for s, n in by.items()], key=lambda x: -x["n"]),
                      "defs": [{k: d[k] for k in ("reg", "slug", "no", "text")} for d in e["defs"] if d["kind"] == "def"][:4] if e else []})
    depts.sort(key=lambda x: -x["n"])
    v = {"units": units, "committees": cmts, "roles": roles, "depts": depts[:60], "head": head, "deputy": deputy}
    _cache_put(_ENT, rk, v=v)
    return v


_UNIT_ODD = re.compile(r"(?<![가-힣])([가-힣A-Z]{2,14}(?:본부|팀))(?=[은는이가을를의에와과로및,\s)·」]|장|$)")
_UNIT_ODD_SKIP = re.compile(r"^(?:소속|해당|담당|주무|관련|각|사업담당|대응|실증|우정사업)")


def unknown_units() -> list:
    """직제에 없는 본부·팀 이름 — 조직 개편 뒤 남은 옛 이름일 수 있다(확인 필요)."""
    E = entities()
    out = {}
    for r in all_regs():
        for m in _UNIT_ODD.finditer(_live_text(r)):
            nm = m.group(1)
            if nm in E["units"] or _UNIT_ODD_SKIP.search(nm) or nm in _ROOMS:
                continue
            x = out.setdefault(nm, {"name": nm, "n": 0, "regs": {}})
            x["n"] += 1
            x["regs"][r["slug"]] = r["title"]
    rows = [{"name": x["name"], "n": x["n"], "regs": [{"slug": s, "reg": t} for s, t in x["regs"].items()]} for x in out.values()]
    return sorted(rows, key=lambda x: -x["n"])


def _ent_mentions(nm: str, regs: list, extra: str = "", cap: int = 80) -> list:
    """이름(띄어쓰기 무시)이 나온 조문 → [{reg, slug, no, title, snip}]"""
    pats = [re.compile(r"\s*".join(map(re.escape, re.sub(r"\s+", "", w)))) for w in [nm, extra] if w]
    out = []
    for r in regs:
        for a in r["articles"]:
            if a["deleted"]:
                continue
            m = next((m for p in pats for m in [p.search(a["body"])] if m), None)
            if m:
                out.append({"reg": r["title"], "slug": r["slug"], "no": a["no"], "title": a["title"], "snip": _snip(a["body"], m.start())})
                if len(out) >= cap:
                    return out
    return out


@bp.route("/api/regagent/org")
def ra_org():
    """조직·직위·위원회 한눈에: 조직도, 위원회(구성·위원장·기능), 직위, 기능 부서, 직제에 없는 조직명."""
    E = entities()
    units = [{k: u.get(k) for k in ("name", "kind", "head", "parent", "children", "src", "duty")} | {"n": sum(x["n"] for x in u["mentions"]),
             "regs": len(u["mentions"])} for u in E["units"].values()]
    cmts = [{k: c.get(k) for k in ("id", "name", "generic", "reg", "slug", "no", "title", "abbr", "size", "chair", "verb", "rules")}
            | {"functions": c["functions"][:6], "n": sum(x["n"] for x in c["mentions"]), "regs": len(c["mentions"])} for c in E["committees"].values()]
    cmts.sort(key=lambda x: (x["generic"], -x["regs"], -x["n"], x["name"]))
    roles = [{k: r.get(k) for k in ("name", "kind", "unit", "n")} | {"regs": len(r["mentions"])} for r in E["roles"]]
    depts = [{"name": d["name"], "n": d["n"], "regs": len(d["mentions"]), "def": bool(d["defs"])} for d in E["depts"]]
    odd = unknown_units()
    return jsonify({"success": True, "head": E["head"], "deputy": E["deputy"], "units": units, "committees": cmts, "roles": roles,
                    "depts": depts, "unknown": odd[:30],
                    "stats": {"units": len(units), "committees": len(cmts), "roles": len(roles), "depts": len(depts), "unknown": len(odd),
                              "duties": len(duties()["rels"]), "delegations": len(delegations())}})


@bp.route("/api/regagent/org/item", methods=["POST"])
def ra_org_item():
    """한 개체의 상세와 나온 조문. body: {kind: unit|committee|role|dept|unknown, id}"""
    b = _body()
    kind, key = str(b.get("kind") or "").strip(), str(b.get("id") or "").strip()[:80]
    E, regs = entities(), all_regs()
    if kind == "committee" and key in E["committees"]:
        c = E["committees"][key]
        scope = [r for r in regs if r["slug"] == c["slug"]] if c["generic"] else regs
        item = {k: c.get(k) for k in ("id", "name", "generic", "reg", "slug", "no", "title", "abbr", "size", "chair", "secretary",
                                      "verb", "functions", "arts", "rules", "also")}
        item["mentions"] = c["mentions"]
        item["articles"] = _ent_mentions(c["name"], scope, c["abbr"] if c["generic"] else "")
        return jsonify({"success": True, "kind": kind, "item": item})
    if kind == "unit" and key in E["units"]:
        u = E["units"][key]
        item = {k: u.get(k) for k in ("name", "kind", "head", "parent", "children", "src", "duty", "duty_src", "mentions")}
        item["articles"] = _ent_mentions(u["name"], regs)
        return jsonify({"success": True, "kind": kind, "item": item})
    if kind == "role":
        r0 = next((r for r in E["roles"] if r["name"] == key), None)
        if r0:
            return jsonify({"success": True, "kind": kind, "item": {**r0, "articles": _ent_mentions(key, regs, cap=60)}})
    if kind == "dept":
        d = next((d for d in E["depts"] if d["name"] == key), None)
        if d:
            return jsonify({"success": True, "kind": kind, "item": {**d, "articles": _ent_mentions(key, regs, cap=60)}})
    if kind == "unknown":
        x = next((x for x in unknown_units() if x["name"] == key), None)
        if x:
            return jsonify({"success": True, "kind": kind, "item": {**x, "articles": _ent_mentions(key, regs, cap=60)}})
    return jsonify({"success": False, "error": "그 항목을 찾지 못했습니다."}), 404


# ══════════════════════════════════════════════════════════════════════════
# 권한·절차 관계(규정 온톨로지 3단계) — 조문 문장에서 “누가(주체) · 무엇을 · 어떻게(승인·보고·심의 …) ·
# 누구에게 · 언제(기한)”를 뽑는다. 주체는 2단계 개체(조직·직위·위원회·기능 부서)와 직원·임직원.
# ══════════════════════════════════════════════════════════════════════════
_DUTY = {"key": None, "v": None}
_ACT_VERBS = ("신고", "승인", "결재", "허가", "심의·의결", "심의", "의결", "보고", "통보", "통지", "제출", "신청", "지정", "임명", "위촉", "해촉",
              "지명", "요청", "공고", "결정", "수립", "위임", "소집", "의뢰", "검토", "협의", "평가", "선정", "작성", "공개", "지급",
              "징계", "조치", "점검", "감사", "관리", "운영", "시행", "처리", "부과", "회수", "환수", "게시", "보관", "교육", "채용", "면직")
_ACT_RE = "|".join(sorted(map(re.escape, _ACT_VERBS), key=len, reverse=True))
_APPROVE = re.compile(r"(승인|결재|허가|동의|심의·의결|심의\s*·\s*의결|심의|의결|재가|협의)\s*(?:을|를)?\s*(?:미리\s*|사전에\s*)?(?:받|얻|득|거쳐|거친|거치|하여야)")
_MODAL = (("금지", r"(?:하여서는|해서는)\s*아니\s*된\s*다|할\s*수\s*없\s*다|못\s*한\s*다"), ("의무", r"하여\s*야\s*한\s*다|해야\s*한\s*다|하여야\s*하며|하여야\s*하고"),
          ("재량", r"할\s*수\s*있\s*다|할\s*수\s*있으며"))
_WHEN = re.compile(r"(\d+\s*(?:일|개월|시간|주)\s*(?:이내|전까지|전|까지|내)|지체\s*없이|즉시|매년|매월|매\s*분기|분기마다|반기마다|매\s*반기|연\s*\d+\s*회(?:\s*이상)?|"
                   r"\d+\s*월\s*\d+\s*일\s*까지|사전에|미리)")


_CLAUSE_END = re.compile(r"(?:하면|이면|으면|되면|때에는|때|경우에는|경우|하고|하며|이며|으며|되며|하여|하여야\s*하며|으나|지만|되어|에도\s*불구하고)[\s,]")
_ADNOMINAL = re.compile(r"\s?(?:이|가)\s+(?:[가-힣]+\s+)?[가-힣]*(?:하는|정하는|한|된|인|닌|있는|없는|받은|던)\s+(?:바|경우|때|자|사항|범위|기간|날|것|[가-힣]+(?:자|인|기관))")
_PERSONS = {"직원", "임직원", "임원", "출장자", "신청인", "신청자"}
_PERSON_ACTS = {"제출", "신청", "보고", "요청", "작성", "통보", "신고", "협의", "의뢰"}


def _duty_actors(r: dict, E: dict) -> tuple:
    """이 내규에서 주체로 볼 이름들(긴 것 먼저)과 약칭→정식 이름."""
    base = getattr(_duty_actors, "_base", None)
    if base is None or base[0] is not E:
        names = set(E["units"]) | {u["head"] for u in E["units"].values()} | {r_["name"] for r_ in E["roles"]} | {d["name"] for d in E["depts"]} \
                | {c["name"] for c in E["committees"].values() if not c["generic"]} | _PERSONS \
                | {w for w in [ORG.get("org_short")] if w}
        base = (E, names)
        _duty_actors._base = base
    local = {c["name"]: c["name"] for c in E["committees"].values() if c["generic"] and c["slug"] == r["slug"]}
    for c in E["committees"].values():
        if c["slug"] == r["slug"] and c["abbr"] and c["abbr"] not in base[1]:
            local[c["abbr"]] = c["name"]
    for x in r.get("_abbr_extra", []):
        local.setdefault(*x)
    names = sorted(base[1] | set(local), key=len, reverse=True)
    return re.compile(r"(?<![가-힣])([가-힣]{0,8}부서\s*의?\s*장|(?:결재|허가|전결|승인)\s*권\s*자|"
                      + "|".join(re.escape(n).replace(r"\ ", r"\s*") for n in names) + ")"), local


def _actor_name(raw: str, local: dict) -> str:
    """주체 이름 정리: 약칭(“위원회”)은 정식 이름으로, 띄어쓰기 차이(“소속부서의 장”·“소속 부서장”)는 하나로."""
    k = re.sub(r"\s+", "", raw)
    if raw in local or k in local:
        return local.get(raw) or local[k]
    m = re.fullmatch(r"([가-힣]{0,8}?)부서의?장", k)
    if m:
        return "부서장" if m.group(1) in ("", "해당", "각", "그", "의뢰한", "관련") else m.group(1) + "부서장"
    return k if re.fullmatch(r"(?:결재|허가|전결|승인)권자", k) else re.sub(r"\s+", " ", raw)


def _sents(body: str) -> list:
    out = []
    for ln in body.split("\n"):
        ln = re.sub(r"^\s*(?:[①-⑳]|\d+\.|[가-하]\.)\s*", "", ln).strip()
        out += [x.strip() for x in re.split(r"(?<=다)\s?\.\s+", ln) if len(x.strip()) > 8]
    return out


def duties() -> dict:
    """{rels: [{actor, act, target, obj, when, modal, kind: do|approve, reg, slug, no, title, sent}], by_actor: {주체: n}}"""
    regs = all_regs()
    rk = _regs_key(regs)
    hit, v = _cache_get(_DUTY, rk)
    if hit:
        return v
    E = entities()
    rels = []
    act_re = re.compile(r"(" + _ACT_RE + r")(?=하여야|해야|하여서는|해서는|할\s*수|한다|하며|하고|하되|하여|할\s*때)")
    for r in regs:
        apat, local = _duty_actors(r, E)
        for a in r["articles"]:
            if a["deleted"]:
                continue
            for s in _sents(a["body"]):
                modal = next((k for k, p in _MODAL if re.search(p, s)), "")
                if not modal and not re.search(r"한\s*다\s*\.?$|된\s*다\s*\.?$", s):
                    continue
                when = [re.sub(r"\s+", " ", m.group(1)) for m in _WHEN.finditer(s)][:2]
                base = {"reg": r["title"], "slug": r["slug"], "no": a["no"], "title": a["title"], "modal": modal or "규정",
                        "when": ", ".join(dict.fromkeys(when)), "sent": s[:240]}
                seen = set()
                # 1) “X의 승인을 받아야” — X가 승인권자
                for m in apat.finditer(s):
                    tail = s[m.end():m.end() + 60]
                    ma = re.match(r"\s*(?:\([^)]{0,40}\)\s*)?(?:의|에게|으로부터|로부터|에서)?\s*(?:사전\s*|미리\s*)?", tail)
                    if not ma:
                        continue
                    mb = _APPROVE.match(tail[ma.end():])
                    if not mb:
                        continue
                    who = _actor_name(m.group(1), local)
                    act = re.sub(r"\s+", "", mb.group(1))
                    obj = re.sub(r"^.*?(?:은|는)\s+", "", s[:m.start()]).strip()[-70:]
                    k = (who, act)
                    if k not in seen:
                        seen.add(k)
                        rels.append(dict(base, actor=who, act=act, target="", obj=obj, kind="approve"))
                # 2) “X는(이) … Y에게 보고하여야 한다” — X가 하는 일
                for mv in act_re.finditer(s):
                    pre = s[:mv.start()]
                    sm = None
                    for m in reversed([m for m in apat.finditer(pre) if re.match(r"\s?(?:은|는|이|가)\s", pre[m.end():m.end() + 3])]):
                        if re.search(r"(?:의|에게|및|과|와)\s*$", pre[:m.start()]):
                            continue                  # “원장의 …”, “원장에게”, “A 및 원장은”
                        topic = re.match(r"\s?(?:은|는)\s", pre[m.end():m.end() + 3])
                        seg = pre[m.end() + 2:]
                        if (not topic and _CLAUSE_END.search(seg)) or _ADNOMINAL.match(pre[m.end():]) \
                                or (topic and re.search(r"(?:하며|하고|이며|으며|되며|하나|,)\s+[가-힣·\s]{1,20}?(?:은|는)\s", seg)):
                            continue                  # “직원이 휴직을 신청하면 이를 허가” — 종속절의 주어
                        sm = m
                        break
                    if not sm:
                        continue
                    who = _actor_name(sm.group(1), local)
                    act = mv.group(1)
                    if (who, act) in seen or (who in _PERSONS and act not in _PERSON_ACTS):
                        continue                      # “… 근무한 직원은 일할 계산하여 지급한다” — 직원은 받는 쪽
                    seen.add((who, act))
                    mid = re.sub(r"^\s?(?:은|는|이|가)\s", "", pre[sm.end():]).strip()
                    target = ""
                    if act in ("보고", "통보", "통지", "제출", "신청", "요청", "의뢰", "협의", "신고"):
                        mt = [(m.end(), _actor_name(m.group(1), local)) for m in apat.finditer(mid) if re.match(r"\s?(?:에게|에)(?:\s|$)", mid[m.end():m.end() + 4])]
                        mt += [(m.end(), m.group(1)) for m in re.finditer(r"([가-힣A-Za-z·]{2,20})\s?(?:에게|에)(?=\s|$)", mid)
                               if re.search(r"(?:청장|회|기관|인|자|청|부처|위원)$", m.group(1)) and not apat.fullmatch(m.group(1))]
                        if mt:
                            target = max(mt)[1]
                    rels.append(dict(base, actor=who, act=act, target=target, obj=mid[-90:], kind="do"))
    by = {}
    for x in rels:
        by[x["actor"]] = by.get(x["actor"], 0) + 1
    v = {"rels": rels, "by_actor": dict(sorted(by.items(), key=lambda kv: -kv[1]))}
    _cache_put(_DUTY, rk, v=v)
    return v


_DLG = {"key": None, "v": None}


def _html_tables(html: str) -> list:
    """HTML 표 → [[(th?, 글, colspan) …] …] (행 목록). 표준 라이브러리 파서로 셀 글만 모은다."""
    from html.parser import HTMLParser

    class P(HTMLParser):
        def __init__(self):
            super().__init__()
            self.tables, self.row, self.cell = [], None, None

        def handle_starttag(self, tag, attrs):
            if tag == "table":
                self.tables.append([])
            elif tag == "tr" and self.tables:
                self.row = []
            elif tag in ("td", "th") and self.row is not None:
                self.cell = [tag == "th", "", max(1, min(_GRID_MAX_COLS, int((re.match(r"\s*(\d{1,4})", dict(attrs).get("colspan") or "") or [0, 1])[1])))]
            elif tag in ("p", "br") and self.cell is not None and self.cell[1]:
                self.cell[1] += " "

        def handle_endtag(self, tag):
            if tag in ("td", "th") and self.cell is not None and self.row is not None:
                self.cell[1] = re.sub(r"\s+", " ", self.cell[1].replace("\xa0", " ")).strip()
                self.row.append(tuple(self.cell))
                self.cell = None
            elif tag == "tr" and self.row is not None and self.tables:
                self.tables[-1].append(self.row)
                self.row = None

        def handle_data(self, d):
            if self.cell is not None:
                self.cell[1] += d
    p = P()
    p.feed(html)
    return p.tables


def delegations() -> list:
    """위임전결 별표(○ 표시) → [{area, group, task, who, note, reg, slug}] — “누가 결재하나”의 근거."""
    regs = all_regs()
    rk = _regs_key(regs)
    hit, v = _cache_get(_DLG, rk)
    if hit:
        return v
    E = entities()
    roles = {E["head"], E["deputy"], "본부장", "부서장", "실장", "팀장", "센터장", "부서의 장", "이사회", "감사"}
    out = []
    for r in regs:
        if "전결" not in r["title"]:
            continue
        try:
            with open(os.path.join(reg_chunks.REG_DIR, r["slug"], "index.html"), encoding="utf-8") as f:
                tables = _html_tables(f.read())
        except OSError:
            continue
        for t in tables:
            heads = [c[1] for row in t for c in row if c[0] and c[2] == 1 and c[1] in roles]
            if len(heads) < 2:
                continue
            area = group = ""
            for row in t:
                if all(c[0] for c in row):
                    continue
                cells = [c[1] for c in row]
                if len(cells) < len(heads) + 1:
                    continue
                marks, text = cells[-len(heads):], cells[-len(heads) - 1]
                for c in cells[:-len(heads) - 1]:
                    if re.match(r"^\d+\.\s", c):
                        area = c
                if re.match(r"^\d+\.\s", text):
                    area, text = text, ""
                if re.match(r"^[가-하]\.\s", text):
                    group, text = text, text
                elif text and not text.startswith("○"):
                    group = text
                task = re.sub(r"^○\s*", "", text)
                for h, m in zip(heads, marks):
                    if "○" in m:
                        note = re.sub(r"[○()\s]", "", m)
                        out.append({"area": area, "group": re.sub(r"^[가-하]\.\s*", "", group),
                                    "task": task if task != group else "", "who": h, "note": note,
                                    "reg": r["title"], "slug": r["slug"]})
    _cache_put(_DLG, rk, v=out)
    return out


_DLG_ASK = re.compile(r"누가|누구|결재|전결|승인권|권한|위임|재가")
_DLG_STOP = {"결재", "전결", "승인", "누가", "누구", "권한", "권자", "승인권자", "결재권자", "전결권자", "위임", "받아야", "하나요", "사항", "업무", "관리"}


def _dlg_line(x: dict) -> str:
    what = " ".join(w for w in [x["group"], x["task"]] if w)
    return f"{what} → {x['who']}" + (f"({x['note']})" if x["note"] else "")


def match_delegations(q: str, toks=None) -> list:
    """질의 → 위임전결 별표의 맞는 행(같은 묶음의 다른 행도 함께 — “국외출장” 직급별 3행)."""
    if not _DLG_ASK.search(q or ""):
        return []
    D = delegations()
    raw = [re.sub(r"(?<=[가-힣]{2})(?:을|를|은|는|이|가|의|에|도|와|과|으로|로|이면|이나)$", "", w) for w in re.findall(r"[가-힣A-Za-z]{2,}", q)]
    words = [w for w in dict.fromkeys(list(toks or []) + raw) if w not in _DLG_STOP and len(w) >= 2]
    scored = []
    for i, x in enumerate(D):
        txt = re.sub(r"\s+", "", x["area"] + x["group"] + x["task"])
        sc = sum(len(w) for w in words if len(w) >= 2 and w in txt)
        if sc >= 2:
            scored.append((sc, i))
    if not scored:
        return []
    best = max(sc for sc, _ in scored)
    keep = sorted({i for sc, i in scored if sc >= max(2, best - 1)})[:6]
    grp = {(D[i]["area"], D[i]["group"]) for i in keep}
    out = [x for x in D if (x["area"], x["group"]) in grp][:10]
    return [{k: x[k] for k in ("area", "group", "task", "who", "note", "reg", "slug")} for x in out]


@bp.route("/api/regagent/duties", methods=["POST"])
def ra_duties():
    """권한·절차 관계. body: {q?(업무·문구), actor?(주체), act?(승인·보고 …), slug?} → 조문 관계 + 위임전결 별표 행"""
    b = _body()
    q = re.sub(r"\s+", " ", (b.get("q") or "").strip())[:40]
    actor, act, slug = str(b.get("actor") or "").strip()[:30], str(b.get("act") or "").strip()[:10], str(b.get("slug") or "").strip()
    D = duties()
    words = [w for w in re.split(r"\s+", q) if w]
    hit = lambda t: all(re.sub(r"\s+", "", w) in re.sub(r"\s+", "", t) for w in words)
    rels = [x for x in D["rels"] if (not actor or x["actor"] == actor or x["target"] == actor) and (not act or x["act"] == act)
            and (not slug or x["slug"] == slug) and (not words or hit(x["sent"] + x["actor"] + x["reg"]))]
    acts = {}
    for x in rels:
        acts[x["act"]] = acts.get(x["act"], 0) + 1
    base = [x for x in D["rels"] if (not slug or x["slug"] == slug) and (not words or hit(x["sent"] + x["actor"] + x["reg"]))]
    actors = {}
    for x in base:
        actors[x["actor"]] = actors.get(x["actor"], 0) + 1
    dl = [x for x in delegations() if (not words or hit(x["area"] + x["group"] + x["task"])) and (not actor or x["who"] == actor)
          and not act and not slug] if (words or actor) else []
    order = {"approve": 0, "do": 1}
    rels.sort(key=lambda x: (order.get(x["kind"], 2), x["reg"], art_key(x["no"])))
    return jsonify({"success": True, "total": len(D["rels"]), "count": len(rels), "rels": rels[:300],
                    "actors": [{"name": k, "n": n} for k, n in sorted(actors.items(), key=lambda kv: -kv[1])][:24],
                    "acts": [{"name": k, "n": n} for k, n in sorted(acts.items(), key=lambda kv: -kv[1])][:20],
                    "delegations": dl[:200], "dlg_total": len(delegations())})


# ══════════════════════════════════════════════════════════════════════════
# 법령 조문 연결(규정 온톨로지 4단계) — 내규 조문이 인용한 법령의 “조” 단위 연결.
# 「○○법」 제N조(의M)·제K항, 약칭 정의(이하 “법”·“영”이라 한다) 뒤의 “법 제N조”·“영 제N조”, “같은 법·동법 제N조”.
# ══════════════════════════════════════════════════════════════════════════
_NOT_LAW_BASE = {"동법", "같은법", "이법", "본법", "법", "동", "같은"}


def _not_law(nm: str, own: dict) -> bool:
    """법령처럼 보이지만 법령이 아닌 이름 — 기관 자체 내규(「인사규정 시행규칙」처럼 ‘시행규칙’으로 끝나는 내규와 그 모규정)나 “동법 시행령”."""
    k = _nk(nm)
    b = _nk(re.sub(r"\s*(시행령|시행규칙)$", "", nm))
    return k in own or (b != k and b in own) or b in _NOT_LAW_BASE


_LL = {"key": None, "v": None}
_ART_ONE = r"제\s*(\d+)\s*조(?:\s*의\s*(\d+))?(?:\s*제\s*(\d+)\s*항)?(?:\s*제\s*(\d+)\s*호)?"
_ART_LIST = re.compile(r"\s*(?:\([^)]{0,30}\)\s*)?(" + _ART_ONE + r"(?:\s*(?:\([^)]{0,30}\)\s*)?(?:,|및|또는|·|ㆍ|와|과|부터|내지|~)\s*(?:"
                       + _ART_ONE + r"|제\s*\d+\s*[항호])(?:\s*까지)?)*)")


def _arts_in(s: str) -> list:
    """“제3조제1항 및 제5조의2” → ["3", "5의2"] (항·호는 조 단위로 묶는다). “제3조부터 제5조까지”는 사이도 넣는다."""
    out = []
    ms = list(re.finditer(_ART_ONE, s))
    for i, m in enumerate(ms):
        no = m.group(1) + (f"의{m.group(2)}" if m.group(2) else "")
        if i and re.match(r"\s*(?:부터|내지|~)", s[ms[i - 1].end():m.start()]) and not m.group(2) and not ms[i - 1].group(2):
            a, b = int(ms[i - 1].group(1)), int(m.group(1))
            out += [str(k) for k in range(a + 1, b) if b - a <= 30]
        out.append(no)
    return list(dict.fromkeys(out))


_SAME_LAW_WORD = re.compile(r"(?:같은|동)\s*(?:법|영|시행령|규칙)")


def law_links() -> dict:
    """{rows: [{law, art, reg, slug, no, title, snip}], laws: {법령명: {arts: {조: [행 번호]}, regs: set}}}"""
    regs = all_regs()
    rk = _regs_key(regs)
    hit, v = _cache_get(_LL, rk)
    if hit:
        return v
    rows = []
    known = {}
    for r in regs:
        for a in r["articles"]:
            for m in _QUOTED_NAME.finditer(a["body"]):
                nm = re.sub(r"\s+", " ", m.group(1)).strip()
                if _LAW_NAME_OK.search(nm) and len(nm) <= 60 and len(_nk(nm)) >= 3:
                    known.setdefault(_nk(nm), nm)
    for grp in _LAW_ALIAS:
        for x in grp:
            known.setdefault(_nk(x), grp[-1])
    for r in regs:
        abbr = {}
        for a in r["articles"]:
            if a["deleted"]:
                continue
            body = a["body"]
            last = None
            events = []
            for m in _QUOTED_NAME.finditer(body):
                nm = re.sub(r"\s+", " ", m.group(1)).strip()
                if not _LAW_NAME_OK.search(nm) or len(nm) > 60:
                    events.append((m.start(), m.end(), None))   # 법령이 아닌 이름(자체 내규) — 뒤의 “같은 규칙”이 앞 법령에 붙지 않게
                    continue
                law = law_official(nm)
                ma = re.match(r"\s*\(\s*이하\s*[“\"‘']([^”\"’']{1,8})[”\"’']\s*(?:이)?라\s*한다\s*\)", body[m.end():m.end() + 30])
                if ma:
                    abbr[ma.group(1)] = law
                events.append((m.start(), m.end(), law))
            for k in abbr:
                if _SAME_LAW_WORD.fullmatch(k):          # 약칭이 “같은 법”·“동법”이면 아래 ‘같은 법’ 처리와 겹친다
                    continue
                for m in re.finditer(r"(?<![가-힣「])" + re.escape(k) + r"(?=\s*제\s*\d+\s*조)", body):
                    if re.search(r"(?:같은|동)\s*$", body[max(0, m.start() - 4):m.start()]):
                        continue                         # “같은 법 제N조”의 ‘법’은 약칭 “법”이 아니다
                    events.append((m.start(), m.end(), abbr[k]))
            for m in re.finditer(r"(?<![가-힣「·])([가-힣·]{2,30}(?:법|법률)(?:\s*시행령|\s*시행규칙)?)(?=\s*제\s*\d+\s*조)", body):
                nm = m.group(1)                       # 낫표 없이 쓴 법령명(“근로기준법 제60조”) — 다른 곳에서 낫표로 인용한 이름만
                if _nk(nm) in known and not any(s0 <= m.start() < e0 for s0, e0, _ in events):
                    events.append((m.start(), m.end(), law_official(known[_nk(nm)])))
            for m in re.finditer(r"(?:같은|동)\s*(법|영|시행령|법\s*시행령|규칙)(?=\s*제\s*\d+\s*조)", body):
                events.append((m.start(), m.end(), ("same", re.sub(r"\s+", "", m.group(1)))))
            events.sort(key=lambda e: (e[0], e[1]))
            for s0, e0, law in events:
                if law is None:
                    last = None
                    continue
                if isinstance(law, tuple):           # “같은 법” — 바로 앞에 인용한 법령(“같은 영”은 그 시행령)
                    if not last:
                        continue
                    base = re.sub(r"\s*(시행령|시행규칙)$", "", last)
                    if law[1] == "규칙" and not last.endswith("시행규칙"):
                        continue                         # “같은 규칙”은 바로 앞이 시행규칙일 때만 법령이다
                    law = base + " 시행령" if law[1] in ("영", "시행령", "법시행령") else base if law[1] == "법" else last
                last = law
                ml = _ART_LIST.match(body[e0:e0 + 160])
                if not ml:
                    continue
                for no in _arts_in(ml.group(1)):
                    rows.append({"law": law, "art": no, "reg": r["title"], "slug": r["slug"], "no": a["no"], "title": a["title"],
                                 "snip": _snip(body, s0, 70)})
    # 표기 흔들림(“초·중등교 육법”·“농업 ･ 농촌”·이름 속 “(이하 …)”)은 가장 많이 쓴 표기로 묶는다
    tidy = lambda n: re.sub(r"(\S)\s(\S법)$", r"\1\2", re.sub(r"\s*([·ㆍ･])\s*", "·", re.sub(r"\s*\([^)]*\)\s*", " ", n)).strip())
    cnt = {}
    for x in rows:
        x["law"] = tidy(x["law"])
        cnt[x["law"]] = cnt.get(x["law"], 0) + 1
    canon = {}
    for n, c in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0])):
        canon.setdefault(_nk(n), n)
    seen, uniq = set(), []
    own = _reg_names()
    for x in rows:
        x["law"] = canon[_nk(x["law"])]
        if _not_law(x["law"], own):                      # 자체 내규(○○규정 시행규칙)·“동법 시행령”은 법령 조문 지도에 넣지 않는다
            continue
        k = (x["law"], x["art"], x["slug"], x["no"])
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    laws = {}
    for i, x in enumerate(uniq):
        L = laws.setdefault(x["law"], {"arts": {}, "regs": set()})
        L["arts"].setdefault(x["art"], []).append(i)
        L["regs"].add(x["slug"])
    v = {"rows": uniq, "laws": laws}
    _cache_put(_LL, rk, v=v)
    return v


_LN = {"key": None, "v": None}
_LN_TIDY = lambda n: re.sub(r"(\S)\s(\S법)$", r"\1\2", re.sub(r"\s*([·ㆍ･])\s*", "·", re.sub(r"\s*\([^)]*\)\s*", " ", n)).strip())


def law_network() -> dict:
    """법령–내규 관계망. 노드=법령(법률·시행령·시행규칙)과 내규, 간선=내규가 그 법령을 인용(횟수·인용한 법령 조·준용 여부).
    {laws:[{name, kind, base, regs, refs}], regs:[{slug, title, category, laws}], edges:[{l, r, n, arts, jun}], family:[[l, l]], stats}"""
    regs = all_regs()
    rk = _regs_key(regs)
    hit, v = _cache_get(_LN, rk)
    if hit:
        return v
    spell = law_spelling()
    L = law_links()
    names = {_nk(n): n for n in L["laws"]}             # 조문 지도와 같은 표기를 쓴다
    own = _reg_names()
    cnt: dict = {}                                     # (법령 키, 내규 번호) → 인용 횟수
    disp: dict = {}                                    # 법령 키 → {표기: 횟수}
    for i, r in enumerate(regs):
        for a in r["articles"]:
            if a["deleted"]:
                continue
            for m in _QUOTED_NAME.finditer(a["body"]):
                nm = re.sub(r"\s+", " ", m.group(1)).strip()
                if not _LAW_NAME_OK.search(nm) or len(nm) > 60:
                    continue
                nm = law_official(nm)
                nm = _LN_TIDY(_law_unbreak(spell.get(_nk(nm), nm)))
                if _not_law(nm, own):
                    continue
                k = _nk(nm)
                cnt[(k, i)] = cnt.get((k, i), 0) + 1
                d = disp.setdefault(k, {})
                d[nm] = d.get(nm, 0) + 1
    slug_i = {r["slug"]: i for i, r in enumerate(regs)}
    arts: dict = {}                                    # (법령 키, 내규 번호) → 인용한 법령 조
    for x in L["rows"]:
        k, i = _nk(x["law"]), slug_i.get(x["slug"])
        if i is None:
            continue
        s = arts.setdefault((k, i), [])
        if x["art"] not in s:
            s.append(x["art"])
    ji = jun_index()
    jun = {(_nk(t["name"]), slug_i[sl]) for sl, rel in ji["by"].items() if sl in slug_i
           for j in rel for t in j["targets"] if t.get("kind") != "self"}
    keys = sorted({k for k, _ in cnt} | {k for k, _ in arts})
    name_of = {k: names.get(k) or max(disp[k].items(), key=lambda kv: (kv[1], kv[0]))[0] for k in keys}
    pairs = sorted(set(cnt) | set(arts))
    per_law: dict = {}
    for k, i in pairs:
        per_law.setdefault(k, []).append(i)
    order = sorted(keys, key=lambda k: (-len(per_law[k]), name_of[k]))
    li = {k: n for n, k in enumerate(order)}
    used = sorted({i for _, i in pairs})
    ri = {i: n for n, i in enumerate(used)}
    kind = lambda n: "시행규칙" if n.endswith("시행규칙") else "시행령" if n.endswith("시행령") else "법률"
    base = lambda n: re.sub(r"\s*(시행령|시행규칙)$", "", n)
    edges = []
    for k, i in pairs:
        al = sorted(arts.get((k, i), []), key=art_key)
        edges.append({"l": li[k], "r": ri[i], "n": max(cnt.get((k, i), 0), len(al)),
                      "arts": [art_label(a) for a in al[:12]], "more": max(0, len(al) - 12), "jun": (k, i) in jun})
    laws = [{"name": name_of[k], "kind": kind(name_of[k]), "base": base(name_of[k]), "regs": len(per_law[k]),
             "refs": sum(e["n"] for e in edges if e["l"] == li[k])} for k in order]
    nlaw: dict = {}
    for e in edges:
        nlaw[e["r"]] = nlaw.get(e["r"], 0) + 1
    rnodes = [{"slug": regs[i]["slug"], "title": regs[i]["title"], "category": regs[i]["category"], "laws": nlaw.get(ri[i], 0)} for i in used]
    by_base: dict = {}
    for n, x in enumerate(laws):
        by_base.setdefault(_nk(x["base"]), []).append(n)
    family = []                                        # 법률–시행령–시행규칙(같은 법령 체계)
    for grp in by_base.values():
        root = next((n for n in grp if laws[n]["kind"] == "법률"), None)
        if root is None:
            root = next((n for n in grp if laws[n]["kind"] == "시행령"), grp[0])
        family += [[root, n] for n in grp if n != root]
    v = {"laws": laws, "regs": rnodes, "edges": edges, "family": family,
         "stats": {"laws": len(laws), "regs": len(rnodes), "all_regs": len(regs), "edges": len(edges),
                   "jun": sum(1 for e in edges if e["jun"]), "solo": sum(1 for x in laws if x["regs"] == 1)}}
    _cache_put(_LN, rk, v=v)
    return v


@bp.route("/api/regagent/lawnet")
def ra_lawnet():
    """법령–내규 관계망(법령·내규 노드와 인용 간선)."""
    return jsonify({"success": True, **law_network()})


@bp.route("/api/regagent/lawlinks", methods=["GET", "POST"])
def ra_lawlinks():
    """법령 조문 지도. GET → 법령별 요약, POST {law} → 그 법령의 조별 인용 조문, POST {slug} → 한 내규가 인용한 법령 조문."""
    L = law_links()
    b = _body() if request.method == "POST" else {}
    law, slug = re.sub(r"[「」]", "", (b.get("law") or "")).strip(), (b.get("slug") or "").strip()
    if law:
        k = _nk(law_official(law))
        name = next((n for n in L["laws"] if _nk(n) == k or _nk(n) == _nk(law)), None)
        if not name:
            return jsonify({"success": False, "error": "그 법령의 조문을 인용한 내규가 없습니다."}), 404
        arts = [{"art": a, "label": art_label(a), "refs": [L["rows"][i] for i in idx]} for a, idx in L["laws"][name]["arts"].items()]
        arts.sort(key=lambda x: art_key(x["art"]))
        return jsonify({"success": True, "law": name, "arts": arts, "regs": len(L["laws"][name]["regs"])})
    if slug:
        rows = [x for x in L["rows"] if x["slug"] == slug]
        return jsonify({"success": True, "slug": slug, "rows": rows})
    laws = [{"law": n, "arts": len(v["arts"]), "regs": len(v["regs"]), "refs": sum(len(i) for i in v["arts"].values())} for n, v in L["laws"].items()]
    laws.sort(key=lambda x: (-x["regs"], -x["refs"], x["law"]))
    return jsonify({"success": True, "laws": laws, "stats": {"laws": len(laws), "arts": sum(x["arts"] for x in laws), "refs": len(L["rows"])}})
