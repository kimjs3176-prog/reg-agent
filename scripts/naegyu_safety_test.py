#!/usr/bin/env python3
"""API 안전성 회귀 시험 — 네트워크 없이 Flask test_client 로 점검 항목을 재현·확인한다.

  1. 서버 AI 키 미사용: 서버에 키가 있어도 사용자 키 없는 AI 요청은 거부, 의미 검색도 꺼짐
  2. 업로드 인증: 토큰이 없으면 로컬 개발 서버(직접 접속)만 허용, 그 밖은 401
  3. 잘못된 입력: 배열·숫자·문자열 JSON, limit=abc 등에 500 대신 400/정상 응답
  4. 사용자 간 공유되던 서버 메모리 API(즐겨찾기·최근 검색) 제거
  5. 요청 본문 크기 제한(413)
  6. 인기 검색어: 개인정보 형태·사람 이름 미기록, 2명 이상만 노출, 방문자 ID 미저장
  7. 조문 판별 정규식 과부하 방지, 오류 응답의 서비스키 가림·502, ?debug=1 관리자 전용
  8. 동시 조회 시간 제한, 캐시 상한, 무거운 검색 호출 제한, Ollama 미설정 차단
  9. Gemini 키는 URL 대신 헤더, AI 가 배열 JSON 을 돌려줘도 500 없음, 원본 파일 보안 헤더, 쓰지 않는 API 정리
 10. 방문자 수·내규 랭킹: 운영 저장소(Upstash Redis) 경로를 메모리 흉내로 재현해 집계·저장 내용 확인
 11. 내규 체계도: 시행세칙→모규정 연결, 순환 없음, 규정끼리는 상하로 묶지 않음
 12. 내규 검색 보강: '규정명 제N조' 직접 조회·없는 조문 안내·문장형 질문 낱말 검색, 법령명 확인 묶음 요청
 13. 법령 검색: 긴 행정규칙 이름 전체를 넣으면 그 규정(문장 검색으로 오인하지 않음)
 14. 내규 용어 사전(온톨로지): 같은 뜻의 말로 넓혀 찾기
 15. 내규 질의응답: 근거 인용·숫자를 조문과 대조
 16. 규정명 일치 내규도 결과 카드로(MCP 경로 재현), 내규 데이터 기준(반영 시각) 제공
 17. 조문 바로 보기: '여비규정 5조'처럼 '제'를 빼도 조문으로(규정명 정확 일치일 때만)
 18. 용어 사전 보강: 반차·복지포인트·해외연수·경조금·무기계약직, input_only, 조사 붙은 낱말 인정
 19. 여러 낱말 검색: 결과가 적으면 낱말로도 찾기, 규정에 없는 낱말 빼기, 같은 조문에 함께 나오는 규정 먼저
 20. 외부 사규 MCP 기본 미사용: 검색·AI 질문 근거는 저장소 본문(ALIO 매주 동기화)
 21. 내규 검색의 '관련 법령도 함께 검색' 선택 상자와 법령 조문 API 연동
 22. 기관 키로 모든 이용자에게 AI(SERVER_AI_FOR_ALL, 기본 꺼짐): 의미 검색·내규 답변·AI 질문, IP별 상한
 23. 내규 답변 근거 조문: 묻는 말·조사·다른 뜻의 말을 걸러 제목이 맞는 조문을 위로
 24. 업로드: 구형 HWP → HWPX 변환(변환기가 있을 때만, 없거나 실패하면 원본 그대로)

사용: python scripts/test_api_safety.py   (실패 시 종료 코드 1)
"""
import json
import os
import re
import socket
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
# 서버 키가 '있는' 상황을 만들어 둔다 — 그래도 쓰이지 않아야 한다
os.environ["GEMINI_API_KEY"] = "server-key-should-not-be-used"
os.environ.pop("REG_UPLOAD_TOKEN", None)
os.environ.pop("GITHUB_TOKEN", None)
os.environ["REG_UPLOAD_MAX_MB"] = "1"
# 시험은 X-Forwarded-For 로 접속 주소를 바꿔 가며 상한·잠금을 확인한다 — 앞에 프록시 1단이 있는 배치로 둔다
# (Vercel 밖에서는 이 설정이 없으면 X-Forwarded-For 를 믿지 않고 remote_addr 를 쓴다: 54절에서 확인)
os.environ["TRUSTED_PROXY_HOPS"] = "1"
os.environ["LAW_MCP_OFF"] = "1"          # 법제처 공식 MCP 보완은 밖으로 나간다 — 이 시험에서는 끈다
os.environ.pop("VERCEL", None)
socket.setdefaulttimeout(0.3)

import requests  # noqa: E402
import requests.sessions  # noqa: E402

_calls = []


def _blocked(*a, **k):
    _calls.append(a[2] if len(a) > 2 else k.get("url", ""))
    raise requests.exceptions.ConnectionError("blocked(test)")


requests.sessions.Session.request = _blocked
import naegyu_server as A  # noqa: E402

c = A.app.test_client()
fails = []


def check(cond, msg):
    print(("  ✓ " if cond else "  ✗ ") + msg)
    if not cond:
        fails.append(msg)


print("1) 서버 AI 키 미사용 · 사용자 키 받지 않음(화면의 AI 설정 없앰)")
for _m, _u in (("POST", "/api/scenario"), ("POST", "/api/ai/interpret"), ("GET", "/api/search/basis?scenario=농지"),
               ("GET", "/api/ai/models")):
    _st = c.open(_u, method=_m, json={"query": "농지 전용", "provider": "gemini", "api_key": "user-k"} if _m == "POST" else None).status_code
    check(_st in (404, 405), f"쓰지 않는 AI API 없앰: {_m} {_u.split('?')[0]} → {_st}")
d = c.post("/api/internal/ask", json={"q": "출장 다녀오면 여비 정산은 언제까지 해야 하나요?",
                                      "provider": "gemini", "api_key": "user-k", "model": "x"}).get_json()
check(d.get("need_key") and not d.get("answer") and d.get("candidates"), "내규 질문: 본문에 사용자 키를 넣어도 쓰지 않음(관련 조문만)")
with A.app.test_request_context("/api/internal/search", headers={"X-Gemini-Key": "user-k"}):
    check(A._embed_key() == "", "의미 검색: X-Gemini-Key 헤더 키를 쓰지 않음")
check(not any("generativelanguage" in str(u) for u in _calls), "서버 키로 Gemini 를 호출하지 않음")

print("2) 업로드 인증")
os.environ["VERCEL"] = "1"
r = c.post("/api/regs/upload/delete", json={"slug": "감사규정"})
check(r.status_code == 401, f"배포 환경·토큰 없음 → 삭제 거부 ({r.status_code})")
r = c.post("/api/regs/upload", data={})
check(r.status_code == 401, f"배포 환경·토큰 없음 → 업로드 거부 ({r.status_code})")
os.environ.pop("VERCEL")
r = c.post("/api/regs/upload/delete", json={"slug": "x"}, headers={"X-Forwarded-For": "8.8.8.8"})
check(r.status_code == 401, f"프록시 경유(외부) 접속·토큰 없음 → 거부 ({r.status_code})")
A.REG_UPLOAD_TOKEN = "secret-token"
r = c.post("/api/regs/upload/delete", json={"slug": "x"}, headers={"X-Upload-Token": "wrong"})
check(r.status_code == 401, f"틀린 토큰 거부 ({r.status_code})")
r = c.post("/api/regs/upload/delete", json={"slug": "없는규정"}, headers={"X-Upload-Token": "secret-token"})
check(r.status_code != 401, f"맞는 토큰은 인증 통과 ({r.status_code})")
# 토큰 무차별 대입: 같은 IP 가 1분에 상한만큼 틀리면 그 1분 동안은 맞는 토큰도 받지 않는다(다른 IP 는 영향 없음)
import time as _time  # noqa: E402
for _try in range(2):                                 # 분이 바뀌는 순간에 걸리면 한 번 더
    _m0, _ip = int(_time.time() // 60), f"203.0.113.{10 + _try}"
    _bf = [c.post("/api/regs/upload/delete", json={"slug": "x"},
                  headers={"X-Forwarded-For": _ip, "X-Upload-Token": f"guess-{i}"}).status_code
           for i in range(A._AUTH_FAIL_PER_MIN)]
    _r_ok = c.post("/api/regs/upload/delete", json={"slug": "없는규정"},
                   headers={"X-Forwarded-For": _ip, "X-Upload-Token": "secret-token"})
    with A.app.test_request_context("/?debug=1", headers={"X-Forwarded-For": _ip, "X-Upload-Token": "secret-token"}):
        _dbg_ok = A._debug_allowed()
    if int(_time.time() // 60) == _m0:
        break
check(all(x == 401 for x in _bf) and _r_ok.status_code == 401 and "여러 번" in (_r_ok.get_json() or {}).get("error", "")
      and not _dbg_ok, f"토큰을 연달아 틀린 IP 는 1분 동안 업로드·?debug=1 인증 막힘 ({_bf[-1]}, {_r_ok.status_code})")
r = c.post("/api/regs/upload/delete", json={"slug": "없는규정"},
           headers={"X-Forwarded-For": "203.0.113.99", "X-Upload-Token": "secret-token"})
check(r.status_code != 401, f"다른 IP 의 맞는 토큰은 영향 없음 ({r.status_code})")
A.REG_UPLOAD_TOKEN = ""
_up_html = open(os.path.join(ROOT, "upload.html"), encoding="utf-8").read()
check("function jsArg(" in _up_html and "esc(u.title).replace(" not in _up_html and "esc(u.slug).replace(" not in _up_html
      and "+jsArg(slugEnc)+" in _up_html,
      "업로드 화면: 되돌리기·선택 버튼의 규정명·slug 를 JS 문자열로 안전하게(역슬래시·따옴표로 빠져나가지 못함)")

print("3) 잘못된 입력 → 500 없음")
posts = ["/api/internal/ask", "/regs/mcp", "/api/regs/upload/delete",
         "/api/stats/visit", "/api/stats/reg"]
bad_bodies = ["[1, 2]", "123", '"str"', "{not json",
              json.dumps({"query": 12345, "name": [1], "vid": 5, "slug": ["a"], "rows": "x", "art_content": 5})]
for u in posts:
    worst = max(c.post(u, data=b, content_type="application/json").status_code for b in bad_bodies)
    check(worst < 500, f"POST {u} 최대 상태 {worst}")
for u, qs in [("/api/stats/ranking", "limit=abc"), ("/api/stats/ranking", "limit=-5&period=zzz"),
              ("/api/internal/semantic", "query=여비&top=zz")]:
    st = c.get(f"{u}?{qs}").status_code
    check(st < 500, f"GET {u}?{qs} → {st}")

print("4) 공유 서버 메모리 API 제거")
for u in ["/api/favorites", "/api/favorites/toggle?name=x", "/api/favorites/remove?name=x",
          "/api/recent", "/api/recent/add?q=x"]:
    r = c.get(u)
    ok = r.status_code == 404 or "favorites" not in r.get_data(as_text=True) and "recent" not in r.get_data(as_text=True)
    check(ok, f"{u} 없음 ({r.status_code})")

print("6) 인기 검색어 — 개인정보 보호")
import tempfile
A._STATS_FILE = os.path.join(tempfile.mkdtemp(), "st.json")
for q in ["010-1234-5678", "900101-1234567", "abc@koat.or.kr", "김철수", "홍길동 징계", "최민수 퇴직",
          "https://x.com", "12345678", "어제 팀장이 저한테 화를 내서 너무 힘들어요 어떻게 해요"]:
    check(A._query_safe(q) == "", f"기록 안 함: {q}")
for q in ["여비", "출장 여비", "농지법 전용허가", "감사규정 제15조", "육아휴직 기간"]:
    check(A._query_safe(q) == q, f"기록함: {q}")
c.post("/api/stats/query", json={"vid": "aaaaaaaaaaaa1", "q": "여비"})
c.post("/api/stats/query", json={"vid": "aaaaaaaaaaaa1", "q": "연차휴가"})
c.post("/api/stats/query", json={"vid": "aaaaaaaaaaaa1", "q": "연차휴가"})
c.post("/api/stats/query", json={"vid": "bbbbbbbbbbbb2", "q": "여비"})
A._stats_cache.clear()
got = [x["q"] for x in c.get("/api/stats/queries").get_json()["items"]]
check(got == ["여비"], f"서로 다른 2명 이상이 찾은 말만 노출 {got}")
raw = open(A._STATS_FILE, encoding="utf-8").read()
check("aaaaaaaaaaaa1" not in raw and "bbbbbbbbbbbb2" not in raw, "방문자 ID 원문을 검색어와 함께 저장하지 않음")
check(c.post("/api/stats/query", data="[1]", content_type="application/json").status_code == 400, "잘못된 본문 400")

print("5) 요청 크기 제한")
r = c.post("/api/regs/upload", data={"file": (__import__("io").BytesIO(b"0" * (7 * 1024 * 1024)), "big.hwpx")},
           content_type="multipart/form-data")
check(r.status_code == 413, f"제한(1+5MB) 초과 요청 413 ({r.status_code})")

print("7) 정규식 과부하(ReDoS)·오류 응답 키 노출·디버그 출력")
import time as _t
q = "법 " + "1조 " * 200 + "x"
t0 = _t.time(); A._ART_REF_RE.match(q); dt = _t.time() - t0
check(dt < 0.5, f"'법 1조×200 x' 조문 판별 {dt:.3f}s (예전에는 18회만으로 1초, 25회 이상은 수 분)")
m = A._ART_REF_RE.match("감사규정 제15조 제2항, 제16조")
check(m and m.group("law") == "감사규정", "조문 참조 판별 결과는 그대로")
err = requests.exceptions.ConnectionError(
    "HTTPSConnectionPool(host='apis.data.go.kr'): Max retries exceeded with url: /x?serviceKey=SECRET123&a=1")
check("SECRET123" not in A._safe_err(err) and A._err_status(err) == 502, f"연결 오류 문구에 키 없음·502 ({A._safe_err(err)})")
check("SECRET" not in A._redact("...?ServiceKey=SECRET&crtfc_key=SECRET2&OC=SECRET3"), "로그용 키 가림")
with A.app.test_request_context("/api/internal/search?debug=1"):
    check(A._debug_allowed() is False, "?debug=1 은 토큰 없으면 무시")

print("8) 시간 제한·캐시 상한·호출 제한·Ollama")
import time as _t
_orig = A._fetch_matching_articles if hasattr(A, "_fetch_matching_articles") else None
def _slow_pool_job():
    with A._pool(2) as ex:
        futs = [ex.submit(_t.sleep, 3)]
        try:
            for _ in A._cf.as_completed(futs, timeout=0.3):
                pass
        except A._cf.TimeoutError:
            pass
t0 = _t.time(); _slow_pool_job(); dt = _t.time() - t0
check(dt < 1.0, f"동시 조회 시간 제한이 실제로 걸림(남은 작업을 기다리지 않음) {dt:.2f}s")
lru = A._LruDict(3)
for i in range(10):
    lru[i] = i
check(len(lru) == 3 and lru.get(9) == 9 and lru.get(0) is None, "캐시 개수 상한(LRU)")
check(all(isinstance(x, A._LruDict) for x in (A._LAW_ARTICLE_CACHE, A._LAW_SUGGEST_CACHE, A._LAW_FAMILY_CACHE)),
      "법령 조문·자동완성·연계 캐시는 상한 있음")
A._FANOUT_PER_MIN = 3
codes = [c.get("/api/search/article?query=x", headers={"X-Forwarded-For": "203.0.113.9"}).status_code for _ in range(5)]
check(codes[-1] == 429, f"무거운 검색 IP별 분당 제한 → 429 ({codes})")
A._FANOUT_PER_MIN = 120
txt, err = A._ai_generate("ollama", "k", "", "s", "u")
check(not txt and "지원하지 않는" in err, f"Gemini 밖의 AI(Ollama·Claude·GPT)는 부르지 않음 ({err})")
src = open(os.path.join(ROOT, "api_server.py"), encoding="utf-8").read()

print("9) 키 전달 방식·AI 응답 형식·원본 파일 헤더·정리")
check("?key={api_key}" not in src and "x-goog-api-key" in src, "Gemini 키를 URL 이 아닌 헤더로 보냄")
_orig_gen = A._ai_generate
A._ai_generate = lambda *a, **k: ('["농지법", 3]', "")
os.environ["SERVER_AI_FOR_ALL"] = "1"
r = c.post("/api/internal/ask", json={"q": "출장 여비 정산 기한은?"}, environ_base={"REMOTE_ADDR": "10.9.8.1"})
check(r.status_code < 500 and "읽지 못했" in (r.get_json().get("note") or ""), f"AI 가 배열 JSON 을 돌려줘도 500 없음 ({r.status_code})")
os.environ.pop("SERVER_AI_FOR_ALL", None)
A._ai_generate = _orig_gen
reg = next((d for d in os.listdir(A.REG_DIR) if not d.startswith(".") and os.path.isdir(os.path.join(A.REG_DIR, d))), None)
f = reg and next((x for x in os.listdir(os.path.join(A.REG_DIR, reg)) if not x.startswith(".")), None)
if f:
    r = c.get(f"/regulations/{reg}/{f}")
    check(r.headers.get("X-Content-Type-Options") == "nosniff" and "script-src 'none'" in r.headers.get("Content-Security-Policy", ""),
          f"원본 파일 nosniff·CSP ({r.status_code})")
check(c.get("/api/ai/models").status_code == 404, "쓰지 않던 /api/ai/models 제거")

print("10) 방문자 수·내규 랭킹(Redis 경로)·저장 내용")
c.post("/api/stats/visit", json={"vid": "ffffffffffff9", "new": True})
check("ffffffffffff9" not in open(A._STATS_FILE, encoding="utf-8").read(), "로컬 파일에도 방문자 ID 원문 없음")
DB = {}


def _fake_redis(cmds):
    out = []
    for op, *a in cmds:
        if op == "INCR":
            DB[a[0]] = int(DB.get(a[0], 0)) + 1; out.append(DB[a[0]])
        elif op == "GET":
            out.append(DB.get(a[0]))
        elif op == "EXPIRE":
            out.append(1)
        elif op == "PFADD":
            DB.setdefault(a[0], set()).update(a[1:]); out.append(1)
        elif op == "PFCOUNT":
            out.append(len(set().union(*[DB.get(k, set()) for k in a])))
        elif op == "ZADD":
            DB.setdefault(a[0], {})[a[2]] = float(a[1]); out.append(1)
        elif op == "ZINCRBY":
            z = DB.setdefault(a[0], {}); z[a[2]] = z.get(a[2], 0) + float(a[1]); out.append(z[a[2]])
        elif op == "ZREMRANGEBYSCORE":
            z = DB.get(a[0], {})
            for m in [m for m, v in z.items() if float(a[1]) <= v <= float(a[2])]:
                z.pop(m)
            out.append(0)
        elif op == "ZCOUNT":
            out.append(sum(1 for v in DB.get(a[0], {}).values() if v >= float(a[1])))
        elif op in ("ZRANGE", "ZREVRANGE"):
            z = sorted(DB.get(a[0], {}).items(), key=lambda x: x[1], reverse=op == "ZREVRANGE")
            z = z[int(a[1]):(None if a[2] == "-1" else int(a[2]) + 1)]
            out.append([v for m, sc in z for v in (m, str(sc))])
        else:
            raise RuntimeError(op)
    return out


_orig_redis, _orig_url = A._redis, (A._STATS_URL, A._STATS_TOKEN)
A._redis, A._STATS_URL, A._STATS_TOKEN = _fake_redis, "https://x.upstash.io", "t"
A._stats_cache.clear()
for vid, new in [("aaaaaaaaaaaa1", True), ("aaaaaaaaaaaa1", False), ("aaaaaaaaaaaa1", True), ("bbbbbbbbbbbb2", True)]:
    c.post("/api/stats/visit", json={"vid": vid, "new": new}, headers={"X-Forwarded-For": "203.0.113.7"})
sm = c.get("/api/stats/summary").get_json()
check(sm["today"]["pv"] == 3 and sm["today"]["uv"] == 2 and sm["online"] == 2 and sm["total"] == {"pv": 3, "uv": 2},
      f"방문 3·방문자 2·현재 접속 2 ({sm['today']}, {sm['online']})")
t1, t2 = (m["title"] for m in A._load_reg_manifest()[:2])
for n in (t1, t1, t2, "임의 문자열"):
    c.post("/api/stats/reg", json={"name": n})
rk = c.get("/api/stats/ranking?period=week&limit=5").get_json()["items"]
check(rk[:2] == [{"title": t1, "views": 2}, {"title": t2, "views": 1}] and len(rk) == 2, f"주간 랭킹 {rk}")
check(all(c.get(f"/api/stats/ranking?period={p}").get_json()["items"][0]["views"] == 2 for p in ("month", "all")), "월간·누적 랭킹")
dump = repr(DB)
hv = A._vid_anon("aaaaaaaaaaaa1")
vid_keys = sorted(k for k, v in DB.items() if isinstance(v, (set, dict)) and hv in v)
check("203.0.113.7" not in dump, "IP 저장 안 함")
check("aaaaaaaaaaaa1" not in dump, "방문자 ID 원문은 저장 안 함(서버 비밀값·달을 섞은 해시만)")
check(vid_keys == ["st:online", f"st:uv:{A._stats_day()}", "st:uv:all"], f"방문자 ID 해시는 현재 접속(5분)·방문자 수(HyperLogLog)에만 {vid_keys}")
A._redis, (A._STATS_URL, A._STATS_TOKEN) = _orig_redis, _orig_url
A._stats_cache.clear()

print("11) 내규 체계도")
hd = c.get("/api/internal/hierarchy").get_json()
by = {n["title"]: n for n in hd["nodes"]}
check(hd["success"] and hd["count"] == len(A._load_reg_manifest()), f"전체 {hd['count']}건, 연결 {hd['linked']}건")
check(all(by[t]["parent"] == t.replace(" 시행세칙", "") for t in by if t.endswith("시행세칙") and t.replace(" 시행세칙", "") in by),
      "시행세칙은 모두 해당 규정 아래")
def _cyc(t):
    seen = set()
    while t:
        if t in seen:
            return True
        seen.add(t); t = by.get(t, {}).get("parent", "")
    return False
check(not any(_cyc(t) for t in by), "상하관계 순환 없음")
check(not any(n["category"] == "규정" and by.get(n["parent"], {}).get("category") == "규정" for n in by.values()), "규정끼리는 대등(상하로 묶지 않음)")

print("12) 내규 검색 보강·법령명 확인 묶음")
d = c.get("/api/internal/search", query_string={"query": "여비규정 제5조"}).get_json()
check(d.get("article_ref") == {"title": "여비규정", "no": "5"} and "제5조" in d["structured"][0]["content"][:12],
      "'여비규정 제5조' → 그 조문")
d = c.get("/api/internal/search", query_string={"query": "보수규정 제38조의2"}).get_json()
check((d.get("article_ref") or {}).get("no") == "38의2", "'제38조의2' 가지 조문")
d = c.get("/api/internal/search", query_string={"query": "감사규정 제999조"}).get_json()
check(d.get("article_missing", {}).get("title") == "감사규정" and not d.get("structured"), "없는 조문은 원인 안내")
d = c.get("/api/internal/search", query_string={"query": "출장을 가서 숙박비를 초과로 쓴 경우 어떻게 정산하나요"}).get_json()
check(d.get("fallback") == "terms" and {"출장", "숙박비"} <= set(d.get("terms") or []) and
      "여비규정" in [x["title"] for x in d["structured"][:3]], f"문장형 질문 → 낱말 검색 {d.get('terms')}")
check(A._int_terms("연차휴가 사용 방법")[0] == "연차휴가", "규정 낱말은 조사로 자르지 않음(연차휴가)")
d = c.get("/api/internal/search", query_string={"query": "여비"}).get_json()
check(not d.get("fallback") and d.get("structured"), "일반 검색은 그대로")
v = c.get("/api/validate", query_string={"qs": "농지법|특허법|" + "|".join(f"x{i}" for i in range(60))}).get_json()
check(isinstance(v.get("valid"), list) and len(v["valid"]) + len(v["failed"]) <= 40, "법령명 확인 묶음 요청(최대 40개)")
check("농지법" in v["failed"], "조회 실패는 '없음'으로 단정하지 않음")

print("13) 긴 행정규칙 이름 검색")
import xml.etree.ElementTree as _ET
_NM = "지식재산성과 관리 및 사용에 관한 업무처리 규정"
_orig_xml, _orig_arts = A._law_get_xml, A._law_articles_cached
def _fake_xml(ep, params, *a, **k):
    if params.get("target") == "admrul":
        return _ET.fromstring(f"<AdmRulSearch><admrul><행정규칙명>농림축산검역본부 {_NM}</행정규칙명><행정규칙일련번호>1</행정규칙일련번호></admrul>"
                              f"<admrul><행정규칙명>{_NM}</행정규칙명><행정규칙일련번호>2</행정규칙일련번호><행정규칙종류명>훈령</행정규칙종류명>"
                              f"<소관부처명>농촌진흥청</소관부처명></admrul></AdmRulSearch>")
    return _ET.fromstring("<LawSearch><totalCnt>0</totalCnt></LawSearch>")
A._law_get_xml = _fake_xml
A._law_articles_cached = lambda n, dt, info=None: (n, [{"type": "article", "조문번호": "1", "조문제목": "목적", "조문내용": "제1조(목적) …"}])
A._FANOUT_PER_MIN = 1000
for q in (_NM, _NM.replace(" ", "")):
    d = c.get("/api/search/article", query_string={"query": q}).get_json()
    check(d.get("mode") == "law_name" and d["laws"][0]["법령명한글"] == _NM and d["laws"][0]["법령구분명"] == "훈령",
          f"'{q[:12]}…' → 그 행정규칙(농촌진흥청 훈령), 비슷한 이름(농림축산검역본부)과 혼동 없음")
check(A._search_law_name("농지법") is None, "짧은 법령명은 기존 관련 조문 검색 유지")
A._law_get_xml, A._law_articles_cached = _orig_xml, _orig_arts
A._FANOUT_PER_MIN = 120

print("13-2) 행정규칙 본문 — lawService.do?target=admrul 로 받고 <조문내용> 덩어리를 조문으로 읽음")
_calls = []
def _fake_adm(ep, params, *a, **k):
    _calls.append((ep, dict(params)))
    if ep == "lawSearch.do" and params.get("target") == "admrul":
        return _ET.fromstring(f"<AdmRulSearch><admrul><행정규칙명>{_NM}</행정규칙명><행정규칙일련번호>2100000281576</행정규칙일련번호>"
                              f"<행정규칙ID>23047</행정규칙ID><행정규칙종류명>훈령</행정규칙종류명></admrul></AdmRulSearch>")
    if ep == "lawSearch.do":
        return _ET.fromstring("<LawSearch><totalCnt>0</totalCnt></LawSearch>")
    if ep == "lawService.do" and params.get("target") == "admrul" and params.get("ID") == "2100000281576":
        return _ET.fromstring(f"<AdmRulService><행정규칙기본정보><행정규칙명>{_NM}</행정규칙명><발령일자>20260625</발령일자></행정규칙기본정보>"
                              "<조문내용>제1장 총 칙</조문내용><조문내용>제1조(목적) 이 규정은 …</조문내용>"
                              "<조문내용>제5조의2(위원) ① 위원은 …\n② 간사는 …</조문내용></AdmRulService>")
    raise A.req_lib.exceptions.ConnectionError("없는 주소")
A._law_get_xml = _fake_adm
A._LOOKUP_CACHE.clear()
d = c.get("/api/law/articles", query_string={"name": _NM}, environ_base={"REMOTE_ADDR": "10.9.13.2"}).get_json()
_arts = [x for x in d.get("articles") or [] if x.get("type") == "article"]
check([x["조문표시번호"] for x in _arts] == ["제1조", "제5조의2"] and _arts[0]["조문제목"] == "목적",
      f"행정규칙 조문을 읽음 {[x.get('조문표시번호') for x in _arts]} {d.get('message', '')}")
check(any(x.get("type") == "header" and x.get("header_no") == "제1장" for x in d.get("articles") or []), "장 제목은 머리(header)로")
check(not any(ep == "admRulService.do" for ep, _ in _calls), "없는 주소(admRulService.do)는 부르지 않음")
A._law_get_xml = _orig_xml

print("13-3) 법령 조문 폴백 — 이름 일부만 겹치는 다른 행정규칙 본문은 열지 않음")
_calls3 = []
def _fake_part(ep, params, *a, **k):
    _calls3.append((ep, dict(params)))
    if ep == "lawSearch.do" and params.get("target") == "admrul":
        return _ET.fromstring("<AdmRulSearch><admrul><행정규칙명>농림축산검역본부 여비 지급 규정</행정규칙명>"
                              "<행정규칙일련번호>9</행정규칙일련번호></admrul></AdmRulSearch>")
    if ep == "lawSearch.do":
        return _ET.fromstring("<LawSearch><totalCnt>0</totalCnt></LawSearch>")
    raise AssertionError("본문을 부르면 안 된다")
A._law_get_xml = _fake_part
A._LOOKUP_CACHE.clear()
d = c.get("/api/law/articles", query_string={"name": "여비 지급 규정"}, environ_base={"REMOTE_ADDR": "10.9.13.4"}).get_json()
check(d.get("count") == 0 and not any(ep == "lawService.do" for ep, _ in _calls3), f"부분 일치 행정규칙 본문을 열지 않음 {d.get('law_name')}")
A._law_get_xml = _orig_xml
_h13 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
check("function _lawKindOf(it)" in _h13 and "_lawGoUrl(name, _lawKindOf(it))" in _h13 and "law.go.kr/법령/${encodeURIComponent(name)}`;\n      return [name,org" not in _h13,
      "검색 카드·CSV 의 법제처 링크도 행정규칙이면 /행정규칙/")

print("14) 내규 용어 사전(온톨로지)")
import json as _json
_on = _json.load(open(os.path.join(os.path.dirname(A.__file__), "ontology.json"), encoding="utf-8"))["concepts"]
_ids = {x["id"] for x in _on}
check(all(r in _ids for x in _on for r in [x.get("broader")] + x.get("related", []) if r), "사전의 상위·관련 개념 id 모두 존재")
_terms = [A._onto_key(t) for x in _on for t in [x["label"]] + x["synonyms"]]
check(len(_terms) == len(set(_terms)), "한 낱말이 두 개념에 겹치지 않음")
d = c.get("/api/internal/search", query_string={"query": "출장비"}).get_json()
check((d.get("concept") or {}).get("label") == "여비" and "여비" in (d.get("expanded") or [])
      and any(x.get("via") == "여비" and x["title"] == "여비규정" for x in d["structured"]),
      "'출장비' → 같은 말 '여비'로 여비규정까지 찾음")
_direct = [x for x in d["structured"] if not x.get("via")]
check(_direct and d["structured"][:len(_direct)] == _direct, "기존 결과가 앞, 같은 말로 찾은 규정은 뒤")
d = c.get("/api/internal/search", query_string={"query": "인사고과"}).get_json()
check(d["structured"] and all(x.get("via") for x in d["structured"]),
      f"규정에 없는 말(인사고과)도 대표어로 찾음 {d.get('expanded')}")
d = c.get("/api/internal/search", query_string={"query": "휴가"}).get_json()
check({"연차휴가", "병가"} <= set(d["concept"]["narrower"]) and not d.get("expanded"),
      "상위 개념은 하위 개념을 바로가기로만(검색 결과는 넓히지 않음)")
d = c.get("/api/internal/search", query_string={"query": "연차"}).get_json()
check("연차휴가" not in (d.get("expand_terms") or []), "검색어를 품은 말(연차휴가)은 다시 찾지 않음")
check(A._int_term_group("야근")[0] == "야근" and "시간외근무" in A._int_term_group("야근"), "문장형 낱말도 같은 말 포함")
check(A._onto_concept("농지법") is None and not c.get("/api/internal/search", query_string={"query": "여비규정"}).get_json().get("concept"),
      "사전에 없는 말은 그대로")

print("15) 내규 질의응답(근거 인용·숫자 대조)")
d = c.post("/api/internal/ask", json={"q": "출장 다녀오면 여비 정산은 언제까지 해야 하나요?"}).get_json()
check(d["success"] and d.get("need_key") and any(x["reg"] == "여비규정" for x in d["candidates"]),
      "AI 키 없으면 관련 조문만(여비규정 포함)")
check(c.post("/api/internal/ask", json={"q": 5}).status_code == 400, "질문이 문자열이 아니면 400")
with A.app.test_request_context("/api/internal/ask"):
    _t = A._ask_related("연차휴가는 며칠까지 이월할 수 있나요?")[0]["text"]
_orig_gen2 = A._ai_generate
def _fake(answer, quote, found=True):
    A._ai_generate = lambda *a, **k: (json.dumps({"found": found, "answer": answer,
                                                  "citations": [{"id": "A1", "quote": quote}], "caution": ""}), "")
_real = " ".join(_t.split())[60:110]
os.environ["SERVER_AI_FOR_ALL"], os.environ["SERVER_AI_PER_MIN"] = "1", "50"     # 기관 키로 답(사용자 키는 받지 않음)
_fake("조문에 따릅니다.", _real)
d = c.post("/api/internal/ask", json={"q": "연차휴가는 며칠까지 이월할 수 있나요?"}, environ_base={"REMOTE_ADDR": "10.9.8.2"}).get_json()
check(d["found"] and d["citations"][0]["verified"], f"조문에 있는 인용이면 답을 보여 줌 ({d.get('note')})")
_fake("조문에 따릅니다.", "이 문장은 어느 조문에도 없는 지어낸 인용문입니다")
d = c.post("/api/internal/ask", json={"q": "연차휴가는 며칠까지 이월할 수 있나요?"}, environ_base={"REMOTE_ADDR": "10.9.8.2"}).get_json()
check(d["found"] and not d["citations"][0]["verified"] and not d["citations"][0]["quote"]
      and any("원문에서 그대로 찾지 못했" in w for w in d["warnings"]),
      "지어낸 인용은 버리고, 답은 보여 주되 '원문 확인 못함' 경고")
_fake("최대 987654일까지 이월됩니다.", _real)
d = c.post("/api/internal/ask", json={"q": "연차휴가는 며칠까지 이월할 수 있나요?"}, environ_base={"REMOTE_ADDR": "10.9.8.2"}).get_json()
check(d["found"] and any("987654" in w for w in d["warnings"]), "조문에 없는 숫자는 경고로 짚어 줌")
_fake("제시된 조문에서 답을 찾지 못했습니다.", "", found=False)
d = c.post("/api/internal/ask", json={"q": "연차휴가는 며칠까지 이월할 수 있나요?"}, environ_base={"REMOTE_ADDR": "10.9.8.2"}).get_json()
check(not d["found"] and not d["answer"] and d["candidates"], "AI가 조문에서 답을 못 찾으면 답 없이 조문만")
with A.app.test_request_context("/api/internal/ask"):
    _ap = A._reg_annexes("여비규정")
check("2" in _ap and "100,000" in _ap["2"] and "관련" in _ap["2"][:60], "별표(금액표)를 규정 본문에서 찾음(여비규정 별표 2)")
A._ai_generate = _orig_gen2
os.environ.pop("SERVER_AI_FOR_ALL", None); os.environ.pop("SERVER_AI_PER_MIN", None)

print("16) 규정명 일치 내규도 결과 카드로 · 내규 데이터 기준")
# 운영에서는 사규 MCP 가 본문 텍스트만 주고 구조화 결과(structuredContent)는 주지 않는다.
# 이 경로를 가짜 MCP 로 재현한다(시험 환경은 네트워크가 막혀 평소엔 번들 검색 경로만 탄다).
class _FakeMcp:
    def __init__(self, url): pass
    def initialize(self): return {}
    def list_tools(self):
        return [{"name": "search_regulations", "description": "사규 검색",
                 "inputSchema": {"properties": {"query": {"type": "string"}, "top_k": {"type": "integer"}}}}]
    def call_tool(self, name, args):
        return {"content": [{"type": "text", "text": "[1] 《여비규정》 제2조(여비의 종류) 여비는 운임·일비·숙박비로 구분한다."}]}
_orig_mcp, _orig_url = A._McpClient, A.SAGYU_MCP_URL
A._McpClient, A.SAGYU_MCP_URL = _FakeMcp, "https://mcp.test/mcp"
try:
    for q in ("여비", "인사", "감사"):
        d = c.get("/api/internal/search", query_string={"query": q}).get_json()
        _t = [x["title"] for x in d.get("structured") or []]
        _miss = [n["title"] for n in d.get("name_matches") or [] if n["title"] not in _t]
        check(d.get("tool") == "search_regulations" and d.get("name_matches") and not _miss,
              f"MCP 경로 '{q}': 규정명 일치 내규가 모두 카드에 있음 (빠짐 {_miss})")
finally:
    A._McpClient, A.SAGYU_MCP_URL = _orig_mcp, _orig_url
_h = [x["title"] for x in A._catalog_reg_hits("인사")]
check({"인사규정", "인사규정 시행세칙"} <= set(_h), "본문 일치가 상한을 채워도 이름 일치 규정은 빠지지 않음")
check(len(A._catalog_reg_hits("규정", limit=5)) == 5, "보강 결과 상한은 그대로")
d = c.get("/api/internal/list").get_json()
_ds = d.get("data_status") or {}
_up = [m for m in A._load_reg_manifest() if m.get("uploaded_at")]
check(_ds.get("updated_at") == max(m["uploaded_at"] for m in _up)[:16] and _ds.get("updated_title")
      and _ds.get("updated_count", 0) >= 1, f"내규 데이터 기준: 가장 늦은 반영 시각 {_ds}")
check("uploader" not in _ds and not any(m.get("uploader") and m["uploader"] in str(_ds) for m in _up),
      "데이터 기준에 올린 사람 이름은 싣지 않음")
check(A._reg_data_status([{"title": "x"}]) == {"updated_at": "", "updated_title": "", "updated_count": 0},
      "반영 기록이 없으면 빈 값")
_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
check("d.data_status" in _html and "_dataStatusHtml(items, _intDashStatus)" in _html, "화면이 내규 전체 목록에 데이터 기준을 표시")

print("17) 조문 바로 보기 — '제' 생략")
for q, want in (("여비규정 5조", ("여비규정", "5", "")), ("여비규정5조의2", ("여비규정", "5의2", "")),
                ("여비규정 15조 일비", ("여비규정", "15", "일비")), ("감사규정 시행세칙 2조", ("감사규정 시행세칙", "2", ""))):
    r = A._int_article_ref(q)
    check(r is not None and (r[0]["title"], r[1], r[2]) == want, f"'{q}' → {want[0]} 제{want[1]}조")
check(A._int_article_ref("여비 제5조")[0]["title"] == "여비규정", "'제'가 있으면 줄인 이름도 그대로(여비 제5조)")
for q in ("여비 5조", "직원 2조 근무", "보수 10조원", "5조"):
    check(A._int_article_ref(q) is None, f"'{q}'는 조문 조회로 오인하지 않음(제 없이 줄인 이름·일반 낱말)")
d = c.get("/api/internal/search", query_string={"query": "여비규정 15조 일비"}).get_json()
check(d.get("tool") == "article-ref" and d.get("article_ref") == {"title": "여비규정", "no": "15"}
      and d.get("terms") == ["일비"] and d["structured"], "검색 API: '여비규정 15조 일비' → 그 조문 카드, '일비' 강조")

print("18) 용어 사전 보강 — 일상어로 찾던 0건·엉뚱한 결과")
def _via(q):
    d = c.get("/api/internal/search", query_string={"query": q}).get_json()
    return d, [x["title"] for x in d.get("structured") or [] if x.get("via")]
for q, reg in (("복지포인트", "복리후생규칙"), ("해외연수", "교육훈련규칙"), ("경조금", "복무규정"), ("무기계약직", "인사규정")):
    d, v = _via(q)
    check(reg in v, f"'{q}' → 같은 말({', '.join(d.get('expanded') or [])})로 {reg}")
d = c.get("/api/internal/search", query_string={"query": "반차"}).get_json()
check(d["structured"][0].get("via") and d["structured"][0]["title"] in ("복무규정", "보수규정 시행세칙", "복무규정 시행세칙"),
      f"'반차'(규정에선 다른 뜻) → 반일 연차 규정이 앞 ({d['structured'][0]['title']})")
d, v = _via("반일")
check("반차" not in (d.get("expanded") or []) and not any("농업기계" in t for t in v),
      "'반일'로 찾을 때 input_only '반차'로 넓히지 않음(농업기계 규칙 안 끌어옴)")
check(A._onto_in_regs("국외연수", A._query_vocab()) and not A._onto_in_regs("자녀학비", A._query_vocab()),
      "조사가 붙은 꼴로만 나오는 말(국외연수에)도 규정 낱말로 인정, 없는 말은 아님")
d, v = _via("출장비")
_direct = [x for x in d["structured"] if not x.get("via")]
check(_direct and d["structured"][:len(_direct)] == _direct, "일반 검색어는 기존 결과가 앞(순서 그대로)")

print("19) 여러 낱말 검색 — 결과가 적거나 없는 낱말이 섞여도")
def _top(q, n=3):
    d = c.get("/api/internal/search", query_string={"query": q}).get_json()
    return d, [x["title"] for x in d.get("structured") or []][:n]
d, t = _top("연차휴가 며칠")
check(d.get("terms") == ["연차휴가"] and t and t[0] == "복무규정", f"규정에 없는 낱말(며칠)은 빼고 찾음 → {t}")
d, t = _top("채용 절차", 12)
check(t and t[0] == "직원채용지침" and "사택관리규칙" in t, f"결과가 적으면 낱말로도 찾아 앞에, 원래 결과는 뒤에 → {t[:3]}")
d, t = _top("징계 종류")
check("인사규정" in t, f"'징계 종류' → 인사규정 포함 {t}")
_h = [x["title"] for x in A._int_terms_hits(["출장", "숙박비"])]
check(_h and _h[0] == "여비규정", f"낱말이 같은 조문에 함께 나오는 규정이 먼저 → {_h[:3]}")
d, t = _top("여비")
check(not d.get("fallback") and not d.get("terms"), "한 낱말 검색은 그대로(낱말 나눠 찾기 안 함)")
d, t = _top("며칠")
check(not t, "규정에 없는 말 하나만이면 결과 없음")

print("20) 내규 정본은 저장소 본문(ALIO 동기화) — 외부 사규 MCP 기본 미사용")
check(os.environ.get("SAGYU_MCP_URL") or A.SAGYU_MCP_URL == "", f"환경변수가 없으면 외부 MCP 주소 없음 ({A.SAGYU_MCP_URL!r})")
_n0 = len(_calls)
d = c.get("/api/internal/search", query_string={"query": "여비"}).get_json()
check(d.get("tool") == "local-html" and d.get("structured") and not any("mcp" in str(u) for u in _calls[_n0:]),
      "검색은 저장소 본문으로, 외부 MCP 연결 시도 없음")
d = c.get("/api/internal/status").get_json()
check(d.get("source") == "local" and not d.get("connected"), "상태 API: 저장소 본문 사용 안내")
# (내규똑똑 원본의 ALIO 매주 동기화 워크플로 점검은 이 저장소에 그 워크플로가 없어 뺐다)

print("21) 내규 검색의 '관련 법령도 함께 검색' 선택")
_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
check('id="intWithLaw"' in _html and "_intOptSet(this.checked)" in _html and "koat_int_with_law" in _html,
      "화면: 내규 검색 선택 상자(브라우저에 기억)")
check("/api/search/article?query=${encodeURIComponent(q)}&display=10" in _html and "&scope=priority" in _html,
      "화면: 켜면 같은 검색어로 법령 조문 API(우선 결과 → 전체)를 부름")
r = c.get("/api/search/article", query_string={"query": "여비", "display": "10", "scope": "priority"})
check(r.status_code in (200, 502, 503) and r.is_json, f"법령 조문 API 는 네트워크가 없어도 JSON 으로 응답 ({r.status_code})")

print("22) 기관 키로 모든 이용자에게 AI(선택 — SERVER_AI_FOR_ALL, 기본 꺼짐)")
with A.app.test_request_context("/api/internal/search"):
    check(A._server_ai_key() == "" and A._embed_key() == "", "기본(꺼짐): 서버 키가 있어도 쓰지 않음")
d = c.post("/api/internal/ask", json={"q": "출장 다녀오면 여비 정산은 언제까지 해야 하나요?"}).get_json()
check(d.get("need_key") and not d.get("answer"), "기본(꺼짐): 키 없는 내규 답변은 조문만")
_seen = []
_orig_gen3, _orig_sem = A._ai_generate, A.semantic_search
def _fake_gen(provider, api_key, *a, **k):
    _seen.append((provider, api_key))
    return json.dumps({"found": False, "answer": "", "citations": [], "caution": ""}), ""
A._ai_generate = _fake_gen
A.semantic_search = lambda q, key, top_k=20: (_seen.append(("embed", key)) or [])
os.environ["SERVER_AI_FOR_ALL"] = "1"
os.environ["SERVER_AI_PER_MIN"] = "2"
try:
    with A.app.test_request_context("/api/internal/search"):
        check(A._server_ai_key() == "server-key-should-not-be-used" and A._semantic_available(), "켜면: 키 없는 이용자도 의미 검색 가능")
    _seen.clear()
    c.get("/api/internal/search", query_string={"query": "여비"})
    check(("embed", "server-key-should-not-be-used") in _seen, "켜면: 내규 검색의 의미 검색에 기관 키 사용")
    _seen.clear()
    _q = {"q": "출장 다녀오면 여비 정산은 언제까지 해야 하나요?"}
    d1 = c.post("/api/internal/ask", json=_q, environ_base={"REMOTE_ADDR": "10.9.9.1"}).get_json()
    check(not d1.get("need_key") and d1.get("server_ai") and ("gemini", "server-key-should-not-be-used") in _seen,
          "켜면: 키 없는 내규 답변을 기관 키(Gemini)로")
    d2 = c.post("/api/internal/ask", json=_q, environ_base={"REMOTE_ADDR": "10.9.9.1"}).get_json()
    d3 = c.post("/api/internal/ask", json=_q, environ_base={"REMOTE_ADDR": "10.9.9.1"}).get_json()
    check(not d2.get("note") and "잠시" in (d3.get("note") or "") and d3.get("candidates"),
          "기관 키 호출은 IP별 분당 상한(넘으면 조문만 + 안내)")
    _seen.clear()
    c.post("/api/internal/ask", json={**_q, "provider": "gpt", "api_key": "user-gpt"}, environ_base={"REMOTE_ADDR": "10.9.9.2"})
    check(("gemini", "server-key-should-not-be-used") in _seen and not any(k == "user-gpt" for _, k in _seen),
          "본문에 다른 AI·키를 넣어도 기관 키(Gemini)만 씀")
finally:
    A._ai_generate, A.semantic_search = _orig_gen3, _orig_sem
    os.environ.pop("SERVER_AI_FOR_ALL", None)
    os.environ.pop("SERVER_AI_PER_MIN", None)
d = c.post("/api/internal/ask", json={"q": "출장 다녀오면 여비 정산은 언제까지 해야 하나요?"}, environ_base={"REMOTE_ADDR": "10.9.9.4"}).get_json()
check(d.get("need_key") and not d.get("server_ai"), "끄면 다시 조문만")


print("15) 기관 키 AI 모델 자동 전환(Gemini 혼잡)")
import json as _js
class _R:
    def __init__(self, code, body): self.status_code, self._b, self.text = code, body, _js.dumps(body)
    def json(self): return self._b
_gok = lambda t: _R(200, {"candidates": [{"content": {"parts": [{"text": t}]}, "finishReason": "STOP"}]})
_BUSY = _R(503, {"error": {"message": "This model is currently experiencing high demand.", "status": "UNAVAILABLE"}})
_sent, _orig_post, _orig_retry = [], A.req_lib.post, A._ai_post_retry.__defaults__
A._ai_post_retry.__defaults__ = (1,)
def _use(fn):
    def post(url, **kw):
        _sent.append((url, kw.get("json") or {})); return fn(url)
    A.req_lib.post = post
def _gen(model):
    t, e = A._ai_generate("gemini", "k", model, "s", "u")
    return {"result": t, "error": e, "kind": getattr(A._AI_TLS, "kind", ""), "model_used": getattr(A._AI_TLS, "model_used", "")}
_use(lambda u: _BUSY if "gemini-flash-latest" in u else _gok("ok"))
d = _gen("gemini-flash-latest")
check(d.get("result") == "ok" and d.get("model_used") != "gemini-flash-latest", f"Gemini 혼잡 → 예비 모델({d.get('model_used')})로 응답")
_use(lambda u: _BUSY)
check(_gen("gemini-flash-latest").get("kind") == "overload", "예비 모델까지 혼잡 → 과부하 안내(kind=overload)")
_use(lambda u: _R(400, {"error": {"message": "API key not valid."}})); _sent.clear()
check(_gen("gemini-flash-latest").get("kind") == "auth" and len(_sent) == 1, "키 오류는 모델을 바꿔 보지 않음")
check(A._default_model_for() == "gemini-flash-latest", "기본 모델은 현행 Flash 별칭")
A.req_lib.post, A._ai_post_retry.__defaults__ = _orig_post, _orig_retry
print("23) 내규 답변의 근거 조문 고르기 — 묻는 말·조사·다른 뜻의 말 걸러 내기")
def _picks(q, n=3):
    with A.app.test_request_context("/"):
        return [f"{x['reg']} 제{x['art']}조" for x in A._ask_related(q)[:n]]
check(A._ask_terms("육아휴직은 몇 년까지 쓸 수 있나요?") == ["육아휴직"], "묻는 말(있나·년까지)은 낱말에서 뺌")
check({"종류", "징계"} <= set(A._ask_terms("징계의 종류에는 무엇이 있나요?")), "조사를 뗌(종류에는 → 종류)")
check("반차" not in A._ask_terms("반차는 어떻게 쓰나요?") and "반일" in A._ask_terms("반차는 어떻게 쓰나요?"),
      "규정에서 다른 뜻인 말(반차)은 같은 말(반일)로 찾음")
check(_picks("징계의 종류에는 무엇이 있나요?", 1) == ["인사규정 제72조"], f"'징계의 종류' → 제목이 맞는 조문이 1위 {_picks('징계의 종류에는 무엇이 있나요?', 1)}")
check(not any("내부통제규칙" in x for x in _picks("육아휴직은 몇 년까지 쓸 수 있나요?", 4) + _picks("복지포인트는 어디에 쓸 수 있나요?", 4)),
      "상관없는 조문(내부통제규칙 모니터링)이 끼지 않음")
check(not any("농업기계" in x for x in _picks("반차는 어떻게 쓰나요?", 4)), "반차 질문에 농업기계 규칙이 끼지 않음")
check("보수규정 제36조" in _picks("퇴직금은 언제 받나요?", 2), "돈을 '받나요' → 지급·수령 조문(퇴직금의 수령)")
check(not set(_picks("육아휴직 신청 절차", 3)) & {"특허조사분석 서비스 운영규칙 제5조", "감사규정 시행세칙 제51의2조", "기술평가규정 제16조"},
      f"핵심어(가장 드문 말) 없는 조문은 낮춤 — '육아휴직 신청 절차'에 '이의신청 절차' 조문이 1·2위로 오지 않음 {_picks('육아휴직 신청 절차', 2)}")
check("상품권" not in " ".join(_picks("출장 가서 숙박비는 얼마까지 받을 수 있나요?", 4)), "숙박비 질문에 상품권 지침이 상위에 끼지 않음")
_d = c.post("/api/internal/ask", json={"q": "출장 가서 숙박비는 얼마까지 받을 수 있나요?"}).get_json()
check(_d.get("need_key") is not None and (_d["candidates"][0].get("annexes") or [])[:1] == ["2"],
      "키 없이도: 조문이 가리키는 별표(여비규정 별표 2)를 바로가기로 알려 줌")
check(_picks("겸직 허가는 어떻게 받나요?", 1) == ["복무규정 제9조"], "허가를 '받나요'는 지급·수령으로 넓히지 않음")

print("24) 업로드: 구형 HWP → HWPX(변환기가 있을 때만)")
import tempfile as _tf
import hwp_convert as _hc
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_sample = os.path.join(ROOT, "regulations", "계약직원_운영규칙", "original.hwpx")
_old_cmd, _old_home = os.environ.get("HWP2HWPX_CMD"), os.environ.get("HWP2HWPX_HOME")
os.environ["HWP2HWPX_CMD"], os.environ["HWP2HWPX_HOME"] = "", os.path.join(ROOT, "no-such-dir")
check(not _hc.available() and A._hwp_upgrade("규정.hwp", _OLE) == ("규정.hwp", _OLE, "", ""),
      "변환기가 없으면(Vercel) HWP 를 그대로 둠")
with _tf.TemporaryDirectory() as _d:
    _fake = os.path.join(_d, "fake.py")
    open(_fake, "w", encoding="utf-8").write(f"import shutil,sys\nshutil.copy({_sample!r}, sys.argv[2])\n")
    os.environ["HWP2HWPX_CMD"] = f"{sys.executable} {_fake}"
    _fn, _raw, _from, _warn = A._hwp_upgrade("감사규정(2023년도 7월).hwp", _OLE + b"\0" * 32)
    check(_fn == "감사규정(2023년도 7월).hwpx" and _from == "hwp" and _hc.is_hwpx(_raw) and not _warn,
          "변환기가 있으면 HWPX 로 바꿈(파일명·형식)")
    _conv = A._convert_upload(_fn, _raw, "감사규정", {"category": "규정", "revision": "", "uploaded_at": ""})
    check(_conv.get("converted") and _conv.get("text"), "바꾼 HWPX 는 본문까지 변환")
    _fn2, _raw2, _from2, _warn2 = A._hwp_upgrade("깨진.hwp", b"not an hwp file")
    check(_fn2 == "깨진.hwp" and not _from2 and "원본 그대로" in _warn2, "HWP 가 아니거나 변환 실패 → 원본 그대로 + 안내")
    check(A._hwp_upgrade("규정.hwpx", b"x")[2] == "" and A._hwp_upgrade("규정.pdf", b"x")[2] == "", "HWP 가 아닌 형식은 건드리지 않음")
for _k, _v in (("HWP2HWPX_CMD", _old_cmd), ("HWP2HWPX_HOME", _old_home)):
    if _v is None:
        os.environ.pop(_k, None)
    else:
        os.environ[_k] = _v

print("25) '규정명 별표N' 바로가기 · 같은 번호 별표가 여러 번이면 진짜 표")
def _annex(q):
    return c.get("/api/internal/search", query_string={"query": q}).get_json()
_a = _annex("여비규정 별표2")
_ar = _a.get("annex_ref") or {}
check(_a.get("tool") == "annex-ref" and _ar.get("no") == "2" and _ar.get("name") == "국내여비지급표"
      and "제10조" in _ar.get("basis", "") and "25,000" in _ar.get("text", ""),
      f"'여비규정 별표2' → 국내여비지급표(근거 조문·금액) {_ar.get('name')!r}")
check("2" not in _ar.get("others", []) and {"1", "7"} <= set(_ar.get("others", [])), "같은 규정의 다른 별표 번호를 함께")
check(all((_annex(q).get("annex_ref") or {}).get("no") == "3" for q in ("여비규정 별표 3", "여비규정 [별표 3]", "여비 규정의 별표3")),
      "띄어쓰기·괄호·'의'를 붙여도 같은 별표")
_m = _annex("여비규정 별표9").get("annex_missing") or {}
check(_m.get("no") == "9" and _m.get("others", [])[:1] == ["1"], "없는 별표 번호 → 이 규정에 있는 별표 번호를 알려 줌")
check(_annex("여비 별표1").get("tool") != "annex-ref", "줄인 이름('여비')은 별표 바로가기로 보지 않음(본문 검색)")
_b = (_annex("보수규정 시행세칙 별표2").get("annex_ref") or {})
check(_b.get("name") == "직급별 기본연봉 기준표" and "제7조" in _b.get("basis", ""),
      f"부칙의 '〔별표 2〕… 일부를 아래와 같이 한다'(개정문)가 아니라 진짜 표 {_b.get('name')!r}")
check(A._reg_annexes("청원경찰 보수등에 관한 지침").get("4", "").find("처분취소등의 보수 지급기준") >= 0,
      "내규 답변이 넘기는 별표도 진짜 표(청원경찰 지침 별표4)")
_ax = c.get("/api/internal/annexes", query_string={"name": "여비 규정"}).get_json()
check(_ax.get("title") == "여비규정" and [x["no"] for x in _ax["annexes"]][:3] == ["1", "2", "3"]
      and _ax["annexes"][1].get("name") == "국내여비지급표", "자동완성용 별표 목록(번호·표 이름·근거 조문)")
check(c.get("/api/internal/annexes", query_string={"name": "여비"}).get_json().get("annexes") == [],
      "별표 목록도 규정명이 정확할 때만")
_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
check("d.annex_ref||d.annex_missing" in _html and "function _renderAnnexResult(" in _html
      and "openAnnexOriginal(label, fallbackId, regName)" in _html, "화면: 별표 카드·원본 서식 보기 연결")

print("26) MCP(/mcp) — 각자 쓰는 AI 에서 내규 찾기 · 화면의 AI 설정 제거")
import json as _json
def _mcp(body, headers=None, path="/regs/mcp", qs=None):
    r = c.post(path, data=_json.dumps(body), content_type="application/json", headers=headers or {}, query_string=qs or {})
    return r.status_code, (r.get_json(silent=True) if r.data else None)
def _rpc(method, params=None, mid=1, **kw):
    return _mcp({"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}}, **kw)
def _tool(name, args):
    st, d = _rpc("tools/call", {"name": name, "arguments": args})
    res = (d or {}).get("result") or {}
    return res.get("isError"), ((res.get("content") or [{}])[0]).get("text", "")
_st, _d = _rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
_ri = (_d or {}).get("result") or {}
check(_st == 200 and _ri.get("protocolVersion") == "2025-06-18" and _ri.get("capabilities", {}).get("tools") is not None
      and _ri.get("serverInfo", {}).get("name") == "koat-regulations" and "근거" in _ri.get("instructions", ""),
      "initialize: 요청한 프로토콜 판·서버 정보·사용 안내")
check(_rpc("initialize", {"protocolVersion": "1999-01-01"})[1]["result"]["protocolVersion"] == "2025-11-25", "모르는 판이면 지원하는 가장 새 판")
_r = c.post("/regs/mcp", data=_json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}), content_type="application/json")
check(_r.status_code == 202 and not _r.data, "알림은 202·본문 없음")
_tl = _rpc("tools/list")[1]["result"]["tools"]
_names = {t["name"] for t in _tl}
check({"search_regulations", "get_article", "get_annex", "get_regulation_outline", "get_regulation", "list_regulations",
       "search", "fetch"} <= _names and all(t["annotations"]["readOnlyHint"] and t["inputSchema"]["type"] == "object" for t in _tl),
      "도구 목록 — 모두 읽기 전용")
check("get_procedure" in _names, "도구 목록에 제·개정 절차 안내(get_procedure)")
def _toolP(name, args):                              # 다른 IP 로(분당 상한 셈이 앞뒤 시험과 섞이지 않게)
    r = c.post("/regs/mcp", data=_json.dumps({"jsonrpc": "2.0", "id": 27, "method": "tools/call", "params": {"name": name, "arguments": args}}),
               content_type="application/json", environ_base={"REMOTE_ADDR": "10.27.0.1"})
    res = (r.get_json(silent=True) or {}).get("result") or {}
    return res.get("isError"), ((res.get("content") or [{}])[0]).get("text", "")
_e, _t = _toolP("get_procedure", {"regulation": "인사규정 시행세칙", "minor": False, "public": False})
check(not _e and "인사위원회 심의로 내규심의를 대신" in _t and "일상감사 의뢰·결과 반영" in _t and "대국민 사전예고" not in _t
      and "직원 의견수렴 7일 이상** — 주무부서 [" in _t, "절차: 인사규정 시행세칙 → 인사위원회 심의로 대신, 일상감사, 국민 권리 무관이면 사전예고 없음(기간 중복 표기 없음)")
_e, _t = _toolP("get_procedure", {"regulation": "직제규정"})
check(not _e and "상급위원회 심의" in _t and "제16조의2제1항" in _t, "절차: 직제규정 → 상급위원회 심의(이사회 의결 대상)")
_e, _t = _toolP("get_procedure", {"regulation": "여비업무 처리지침", "minor": True})
check(not _e and "원장 결재" in _t and "일상감사(적용배제 검토)" in _t, "절차: 예규 → 원장 결재, 경미하면 일상감사 적용배제 검토")
_e, _t = _toolP("get_procedure", {})
check(not _e and "다음 중 하나:" in _t and "내규심의 특례" in _t and "규정(이사회 의결)·예규(원장 결재) 외" in _t, "절차: 조건 없이 부르면 갈리는 단계는 '다음 중 하나'로, 특례 목록")
_e, _t = _tool("search_regulations", {"query": "1600만원 용역 일상감사 필요"})
check(not _e and "감사규정 시행세칙」 별표 2" in _t, "별표도 찾음: 일상감사 대상(감사규정 시행세칙 별표2)")
_e, _t = _tool("search_regulations", {"query": "연차 일수"})
check(not _e and "복무규정」 별표 1" in _t and "/?q=" in _t and "mode=internal" in _t, "결과마다 내규똑똑 링크")
check("「여비규정」 제5조(여행일수의 계산)" in _tool("search_regulations", {"query": "여비규정 제5조"})[1], "'규정명 제N조' → 그 조문")
check("국내여비지급표" in _tool("search_regulations", {"query": "여비규정 별표2"})[1], "'규정명 별표N' → 그 별표")
check("지체상금" in _tool("get_article", {"regulation": "계약사무규칙", "article": "제16조"})[1]
      and "3천만원 이하" in _tool("get_article", {"regulation": "계약 사무 규칙", "article": "16"})[1], "조문 원문(번호·이름 표기 무관)")
_e, _t = _tool("get_article", {"regulation": "여비규정", "article": "99"})
check(_e is True and "제1조~제29조" in _t, "없는 조문 → 오류 + 있는 조문 범위")
_e, _t = _tool("get_article", {"regulation": "없는규정이름", "article": "1"})
check(_e is True and "찾지 못했습니다" in _t, "없는 규정 → 오류 + 안내")
check("별표 2 국내여비지급표" in _tool("get_annex", {"regulation": "여비규정"})[1]
      and "70,000" in _tool("get_annex", {"regulation": "여비규정", "number": "2"})[1], "별표 목록·별표 내용(금액)")
check("제12조(용역 심의 제외)" in _tool("get_regulation_outline", {"regulation": "위탁용역관리규칙"})[1], "목차")
_t = _tool("get_regulation", {"regulation": "예산집행심의회 운영규칙", "max_chars": 1000})[1]
check("offset=1000" in _t and "이어서 읽기" in _t, "전문은 나눠 읽기(next offset)")
check("계약사무규칙" in _tool("list_regulations", {"keyword": "계약"})[1], "내규 목록(이름 거르기)")
_sr = _json.loads(_tool("search", {"query": "수의계약 퇴직자 확인"})[1])
check(_sr["results"] and {"id", "title", "url"} <= set(_sr["results"][0]), "ChatGPT 호환 search(JSON)")
_fr = _json.loads(_tool("fetch", {"id": "여비규정#별표2"})[1])
check(_fr["id"] == "여비규정#별표2" and "국내여비지급표" in _fr["text"] and _fr["url"], "ChatGPT 호환 fetch(JSON)")
check(_rpc("tools/call", {"name": "delete_everything", "arguments": {}})[1]["error"]["code"] == -32602, "없는 도구 → -32602")
check(_rpc("foo/bar")[1]["error"]["code"] == -32601, "없는 메서드 → -32601")
_r = c.post("/regs/mcp", data="{깨진", content_type="application/json")
check(_r.status_code == 400 and _r.get_json()["error"]["code"] == -32700, "깨진 JSON → -32700")
_st, _d = _mcp([{"jsonrpc": "2.0", "id": 1, "method": "ping"}, {"jsonrpc": "2.0", "method": "notifications/x"},
               {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}])
check(_st == 200 and isinstance(_d, list) and [x["id"] for x in _d] == [1, 2], "묶음 요청(알림은 답 없음)")
_r = c.get("/regs/mcp")
check(_r.status_code == 405 and "POST" in _r.headers.get("Allow", ""), "GET → 405(SSE 스트림 없음, 무상태)")
_r = c.open("/regs/mcp", method="OPTIONS")
check(_r.status_code == 204 and _r.headers.get("Access-Control-Allow-Origin") == "*", "브라우저형 MCP 도구용 CORS")
check(_rpc("ping", path="/api/regs/mcp")[0] == 200, "/api/regs/mcp 도 같은 서버")
os.environ["MCP_TOKEN"] = "t0ken-123"
check(_rpc("ping")[0] == 401 and c.get("/api/mcp/info").get_json()["token_required"] is True, "MCP_TOKEN 이 있으면 토큰 필요(값은 알려 주지 않음)")
check(_rpc("ping", headers={"Authorization": "Bearer t0ken-123"})[0] == 200 and _rpc("ping", qs={"token": "t0ken-123"})[0] == 200
      and _rpc("ping", qs={"token": "wrong"})[0] == 401, "Bearer 헤더·?token= 둘 다 됨, 틀리면 401")
check(_rpc("ping", qs={"token": "한글토큰"})[0] == 401, "비ASCII 토큰도 500 없이 401")
os.environ.pop("MCP_TOKEN", None)
check(A._reg_annexes("복무규정 시행세칙").get("2") is None
      and "[ 별지" not in A._reg_annexes("보수규정 시행세칙").get("13", "") and "별지" not in A._reg_annexes("여비규정").get("7", "x"),
      "별표 읽기: '…삭제 <날짜>' 별표는 빼고, 뒤따르는 별지 서식은 잘라 냄")
_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
check(all(x not in _html for x in ("aiInterpretByIdx", "doSearchScenario", "stglScen", "X-Gemini-Key")),
      "화면: AI 질문 탭·조문 AI 해석·사용자 키 전송 없음(내규·법령 조회)")
# AI 설정 창은 내규 에이전트 것만 — 키는 /agent/api/… 로만 가고 내규·법령 검색 요청에는 실리지 않는다
_aj = open(os.path.join(ROOT, "assets", "agent", "reg_agent.js"), encoding="utf-8").read()
check(_html.count("aiModalBg") >= 1 and "sessionStorage.setItem('aiKeys'" in _html
      and "X-Gemini-Key" in _aj and "fetch(raApi(url)" in _aj and not re.search(r"fetch\((?!raApi\()", _aj),
      "AI 설정은 에이전트 전용: 에이전트 요청은 모두 raApi(/agent/api)를 거친다")
check("function openMcpGuide(" in _html and 'id="tbMcp"' in _html and 'id="smMcp"' in _html
      and "localStorage.removeItem('aiKeysPersist')" in _html, "화면: 'AI에서 쓰기'(PC·휴대폰) + 예전에 저장한 키 지움")
check("window.raHostOpenReg=function(title)" in _html and "wsOpen(String(title),'internal')" in _html and "noSearch:true, instant:true" in _html,
      "에이전트 화면의 내규 이름(절차 안내의 내규심의 특례) → 내규 조회 작업공간 창으로 열기(raHostOpenReg)")
check(".gnav-pop .sm-group{display:flex;flex-direction:column;gap:0;height:auto;align-items:stretch;width:100%;}" in _html
      and ":root body .gnav-pop{z-index:80;}" in _html and ":root body .gnav-pop{top:94px;" in _html
      and ":root body .mcp-url code{word-break:break-all;overflow-wrap:anywhere;}" in _html,
      "화면: 도구 메뉴 묶음 정렬·휴대폰에서 단추 줄을 덮지 않음·MCP 주소 칸 줄바꿈")
check(re.search(r'<button[^>]*id="mcpBtn"[^>]*onclick="openMcpGuide\(\)"', _html) and "MCP 안내" in _html,
      "상단 바에 'MCP 안내' 단추(도구 메뉴를 열지 않아도 보임)")
print("27) MCP 더 쉽게 — 질문 틀(프롬프트)·브라우저로 열면 안내·검색 결과 전문")
_ri = _rpc("initialize", {"protocolVersion": "2025-06-18"})[1]["result"]
check(_ri["capabilities"].get("prompts") is not None, "initialize: 프롬프트 기능 알림")
_pl = _rpc("prompts/list")[1]["result"]["prompts"]
check({p["name"] for p in _pl} == {"regulation_answer", "procedure_checklist", "regulation_summary"}
      and all(p.get("title") and p.get("arguments") for p in _pl), "질문 틀 3개(내규로 답하기·업무 절차 체크리스트·내규 요약)")
_pg = _rpc("prompts/get", {"name": "procedure_checklist", "arguments": {"task": "한 달 용역 계약", "amount": "1,600만원"}})[1]["result"]
_pt = _pg["messages"][0]["content"]["text"]
check(_pg["messages"][0]["role"] == "user" and "search_regulations" in _pt and "1,600만원" in _pt and "금액 기준" in _pt,
      "업무 절차 체크리스트: 도구 쓰는 법·금액 기준·업무가 들어간 질문")
check(_rpc("prompts/get", {"name": "regulation_answer", "arguments": {}})[1]["error"]["code"] == -32602
      and _rpc("prompts/get", {"name": "없는틀"})[1]["error"]["code"] == -32602, "필수 인자 없음·없는 틀 → -32602")
_r = c.get("/regs/mcp", headers={"Accept": "text/html,application/xhtml+xml"})
check(_r.status_code == 302 and _r.headers["Location"].endswith("/?guide=mcp"), "브라우저로 /mcp 를 열면 연결 안내 화면으로")
check(c.get("/regs/mcp", headers={"Accept": "text/event-stream"}).status_code == 405, "MCP 클라이언트의 GET(SSE)은 그대로 405")
_t = _tool("search_regulations", {"query": "육아휴직 기간", "limit": 5})[1]
check("1~3위는 전문" in _t and "제55조(휴직기간)" in _t, "검색 결과 상위는 전문(도구를 다시 부르는 수 줄임)")
_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
check("vscode.dev/redirect/mcp/install" in _html and "cursor://anysphere.cursor-deeplink/mcp/install" in _html
      and "claude mcp add --transport http" in _html and "get('guide')==='mcp'" in _html and 'id="mcpShare"' in _html,
      "화면: VS Code·Cursor 바로 설치, Claude Code 명령, 동료 안내 문구, ?guide=mcp 로 안내 열기")

print("28) MCP 별표·별지 서식 원문 — 원본 HTML 표 구조를 살려서")
import reg_attach as _RA
_y = _RA.attachments("여비규정")["별표"]["2"]
check(_y["title"] == "국내여비지급표" and "| 구분 | 철도운임 |" in _y["text"] and "| 제2호 |" in _y["text"]
      and "70,000" in _y["text"] and _y["text"].count("\n|") >= 3, "별표 금액표를 Markdown 표로(칸·행 유지)")
_ia = _RA.attachments("인사규정")["별표"]["2"]["text"]
check("| 일반<br>승진 | 책임연구원 |" in _ia, "합친 칸(rowspan)은 아래 줄에 같은 값을 채움")
_cf = _RA.attachments("계약사무규칙")["별지"]
check({"1", "5", "9"} <= set(_cf) and _cf["5"]["title"] == "퇴직자 재직여부 확인서" and _cf["8"]["title"] == "수의계약요청사유서",
      "별지 서식 번호·이름(띄어 쓴 서식 제목은 붙임)")
check("| 신청자 |" in _RA.attachments("복무규정_시행세칙")["별지"]["1"]["text"], "세로쓰기 칸('신/청/자') → 신청자")
check(_RA.attachments("복무규정_시행세칙")["별표"]["2"]["deleted"], "'… 삭제 <날짜>' 별표는 삭제 표시")
check(_RA.find("감사규정_시행세칙", "별지", "제1-1호")["title"] == "감사지시서"
      and _RA.find("재무회계규정_시행세칙", "별표", "제24조 관련")["title"].startswith("선금 및 개산급"),
      "번호 표기 '1-1'·번호 없는 별표는 근거 조문('제24조 관련')으로 찾음")
check(not any(it["basis"] == "" and "아래와 같이" in it["text"][:80] for it in _RA.attachments("보수규정_시행세칙")["별표"].values())
      and _RA.attachments("보수규정_시행세칙")["별표"]["2"]["title"] == "직급별 기본연봉 기준표", "부칙 개정문은 별표로 보지 않음")
_e, _t = _tool("get_form", {"regulation": "계약사무규칙", "number": "별지 제5호 서식"})
check(not _e and "퇴직자 재직여부 확인서" in _t and "/regulations/" in _t and "| 수의계약<br>개 요 | 계 약 명 |" in _t,
      "get_form: 서식 원문(칸 구성)·원본 링크")
_e, _t = _tool("get_annex", {"regulation": "계약사무규칙"})
check(not _e and "별지 서식 9개" in _t and "별지 제7호 서식 수의계약 사전 체크리스트" in _t, "get_annex(번호 없음): 별표·별지 목록")
check("1천분의" in _tool("get_annex", {"regulation": "계약사무규칙", "number": "별지 4"})[1], "get_annex 에 '별지 N'을 넣어도 서식으로")
_e, _t = _tool("get_form", {"regulation": "계약사무규칙", "number": "99"})
check(_e is True and "1, 2, 3" in _t, "없는 별지 → 오류 + 있는 번호")
_t = _tool("find_forms", {"keyword": "수의계약"})[1]
check("수의계약요청사유서" in _t and 'get_form(regulation="계약사무규칙", number="8")' in _t, "find_forms: 이름으로 서식 찾기 + 다음 호출 안내")
check("공무국외출장 관리규칙」 별지" in _tool("find_forms", {"keyword": "출장"})[1]
      and _tool("find_forms", {"keyword": "zzqx없는서식"})[0] is True, "find_forms: 출장 서식 / 없으면 오류")
_t = _tool("search_regulations", {"query": "육아기 단축근무 신청서 서식", "limit": 5})[1]
check("별지 제3호 서식 육아기 단축근무 신청서" in _t, "search_regulations 가 별지 서식도 찾음")
check("계약사무규칙 별지5" in _tool("fetch", {"id": "계약사무규칙#별지5"})[1] or "퇴직자" in _tool("fetch", {"id": "계약사무규칙#별지5"})[1],
      "fetch: '규정#별지N'")
check({"get_form", "find_forms"} <= {t["name"] for t in _rpc("tools/list")[1]["result"]["tools"]}, "도구 목록에 get_form·find_forms")

_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
_g = _html[_html.index("async function openMcpGuide("):]
check("Claude에서 쓰기" in _html and "claude.ai/settings/connectors" in _g and "사용자 지정 커넥터 추가" in _g
      and _g.index("Claude에 커넥터 추가") < _g.index("다른 AI에서 쓰기") < _g.index("VS Code에 바로 설치"),
      "안내: Claude 커넥터 연결이 먼저(3단계), 다른 AI 는 접어 둔 뒤쪽")

check("문장으로 물어보기" not in _html and "이월되나요" not in _html and "여비 정산 기한은?" not in _html
      and "규정명·키워드·조문 번호로 찾기" in _html, "화면 안내 문구: 문장형 질문 예시 없이 규정명·키워드·조문 번호 위주")

print("29) 화면의 별표 카드도 원본 표 구조로(원문 표 md)")
_ar = c.get("/api/internal/search", query_string={"query": "여비규정 별표2"}).get_json().get("annex_ref") or {}
check("| 구분 | 철도운임 |" in _ar.get("md", "") and "70,000" in _ar.get("md", "") and _ar.get("text"),
      "별표 바로가기 응답에 원문 표(md) — 평문(text)도 그대로(원문 표가 없으면 화면이 평문으로)")
_ar = c.get("/api/internal/search", query_string={"query": "감사규정 시행세칙 별표2"}).get_json().get("annex_ref") or {}
check(_ar.get("md", "") == "", "표가 없는 별표(글로 된 목록)는 md 없이 예전처럼")
check("a.md ? _annexMdHtml(a.md, a.name) : _annexBodyHtml(a.text, a.name)" in _html, "화면: 원문 표가 있으면 표로 그림")

print("30) 웹 '규정명 별지N' — 별지 서식 바로 보기")
def _fq(q):
    return c.get("/api/internal/search", query_string={"query": q}).get_json()
_f = _fq("계약사무규칙 별지5")
_fr = _f.get("form_ref") or {}
check(_f.get("tool") == "form-ref" and _fr.get("no") == "5" and _fr.get("name") == "퇴직자 재직여부 확인서"
      and _fr.get("basis") == "제21조 관련" and "| 수의계약<br>개 요 | 계 약 명 |" in _fr.get("md", ""),
      "'계약사무규칙 별지5' → 서식 이름·근거 조문·원문(칸 구성)")
check(all((_fq(q).get("form_ref") or {}).get("no") == "5" for q in ("계약사무규칙 별지 제5호 서식", "계약사무규칙 [별지 제5호 서식]", "계약 사무규칙의 별지5")),
      "'별지 제5호 서식'·'[별지 제5호 서식]'·띄어쓰기·'의'도 같은 서식")
check((_fq("감사규정 시행세칙 별지 1-1").get("form_ref") or {}).get("name") == "감사지시서", "가지 번호('1-1') 서식")
_fm = _fq("계약사무규칙 별지99").get("form_missing") or {}
check(_fm.get("no") == "99" and _fm.get("others", [])[:2] == ["1", "2"], "없는 번호 → 이 규정의 별지 서식 번호")
check(_fq("계약 별지5").get("tool") != "form-ref" and _fq("여비규정 별지1").get("tool") != "form-ref",
      "줄인 이름·별지가 없는 규정은 바로가기 아님(본문 검색)")
check((_fq("계약사무규칙 별지4").get("form_ref") or {}).get("name") == "승낙사항", "서식 제목: '건 명 :' 같은 적는 칸·기관명은 제목으로 보지 않음")
_fl = c.get("/api/internal/annexes", query_string={"name": "계약사무규칙"}).get_json().get("forms") or []
check([x["no"] for x in _fl][:3] == ["1", "2", "3"] and _fl[4]["name"] == "퇴직자 재직여부 확인서", "자동완성용 별지 서식 목록")
check("d.form_ref||d.form_missing" in _html and "_attLabel(kind, a.no)" in _html and "'별지 서식 바로 보기'" in _html,
      "화면: 별지 카드·자동완성 '별지 서식 바로 보기'")

print("31) Claude 커넥터에서 별지 서식 찾기 — 겹친 원문 정리·서식에만 나오는 말도 검색")
_g = _tool("get_form", {"regulation": "계약사무규칙", "number": "5"})[1]
check(_g.count("| 수의계약<br>개 요 | 계 약 명 |") == 1 and _g.count("기관장 또는 계약담당자는") == 1 and "대표자 : (서명 또는 인)" in _g,
      "원문 HTML 이 같은 표·문단을 겹쳐 담아도 서식 원문은 한 번만")
_s = _tool("search_regulations", {"query": "연차저축 신청 서식", "limit": 5})[1]
check("1. 「복무규정 시행세칙」 별지 제6호 서식 연차저축 동의(신청)서" in _s, "서식에만 나오는 말('연차저축') 검색 → 복무규정 시행세칙 별지 제6호 1위")
check("복무규정 시행세칙" in _tool("find_forms", {"keyword": "단축근무 신청서"})[1], "find_forms('단축근무 신청서')")

print("33) 표 겹침 서식 — HWP 변환이 안쪽 표 글을 한 칸에 이어 붙인 '겹친 사본' 빼기")
_h = _tool("get_form", {"regulation": "계약직원 운영규칙", "number": "2"})[1]
check("휴직 (예정)자 성 명 직급" not in _h and "(대상)자녀성명 휴직횟수 기휴직기간" not in _h
      and "| 휴직 (예정)자 | 성 명 |" in _h and "□ 임신중" in _h and _h.count("(붙임1) 휴직신청 서약서") == 1,
      "휴직신청서: 칸 글을 한데 이어 붙인 행·문단은 빼고 칸 구성만")
_h = _tool("get_form", {"regulation": "계약직원 운영규칙", "number": "4"})[1]
check("1. 소 속 2. 직 (종)" not in _h and "| 6. 해외체류 여부 | 해 당 시 |" in _h, "복무상황 신고서도")
_h = _tool("get_form", {"regulation": "직원채용지침", "number": "4"})[1]
check("② 경험사항 : 금전적 보상이 없는 경우" in _h, "위 칸이 내려온(rowspan) 행을 줄 전체 글로 잘못 보던 것 — 칸 글이 사라지지 않음")
_a, _b, _c = "휴직 신청자 성명과 직급", "휴직 신청 기간과 사유", "첨부 서류는 증빙 자료"
check(_RA._is_merged_copy(f"{_a} {_b} {_c}", [_a, _b, _c])
      and not _RA._is_merged_copy(f"{_a} {_b} {_c}", [f"{_a} {_b} {_c}"])
      and not _RA._is_merged_copy(f"{_a} {_b} {_c} 추가", [_a, _b, _c])
      and not _RA._is_merged_copy(f"{_a} {_c}", [_a, _b, _c])
      and not _RA._is_merged_copy("짧은 글", ["짧은", "글"]), "겹친 사본 판정: 뒤 칸 둘 이상을 이어 붙인 것과 똑같을 때만")

print("32) 법제처 OC 키는 환경변수(LAW_OC)로만 — 코드에 값 없음")
import re
_src = open(os.path.join(ROOT, "api_server.py"), encoding="utf-8").read()
check('os.environ.get("LAW_OC", "")' in _src and not re.search(r'os\.environ\.get\("LAW_OC",\s*"[^"]+"\)', _src),
      "LAW_OC 코드 기본값 없음(비움)")
_oc0 = A.OC
A.OC = ""
_lc = c.get("/api/law_check").get_json()
A.OC = _oc0
check(_lc.get("law_api") is False and "LAW_OC" in _lc.get("message", ""), "OC 키가 없으면 연결 확인이 바로 안내")

print("34) 서식 이름으로 찾기 — 검색창·서식 라이브러리·커넥터가 같은 셈법")
def _fh(q):
    return [(x["reg"], x["no"]) for x in (c.get("/api/internal/search", query_string={"query": q}).get_json().get("form_hits") or [])]
check(_fh("연차저축 신청서") == [("복무규정 시행세칙", "6")], "'연차저축 신청서' → 복무규정 시행세칙 별지6(이름 '연차저축 동의(신청)서')")
check(("계약직원 운영규칙", "2") in _fh("휴직신청서") and ("인사규정 시행세칙", "16") in _fh("휴직신청서"), "'휴직신청서' → 두 규정의 휴직신청서")
check(_fh("퇴직자 재직여부 확인서") == [("계약사무규칙", "5")], "'퇴직자 재직여부 확인서'")
check(all(_fh(q) == [] for q in ("여비", "출장비", "직무발명 보상금", "인증", "육아휴직 신청", "여비규정 제5조")),
      "서식을 찾는 말이 없으면 서식 후보를 붙이지 않음(일반 검색 그대로)")
_fl = c.get("/api/internal/forms").get_json()
check(_fl["count"] > 700 and all({"reg", "kind", "no", "label", "title"} <= set(f) for f in _fl["forms"][:50]),
      "서식 라이브러리: 별표·별지 전체(번호·이름·근거)")
_fq = c.get("/api/internal/forms", query_string={"q": "연차저축 신청서"}).get_json()["forms"]
check(_fq and _fq[0]["reg"] == "복무규정 시행세칙" and _fq[0]["no"] == "6", "서식 라이브러리 q: 낱말 나눠 찾기")
check("연차저축 동의(신청)서" in _tool("find_forms", {"keyword": "연차저축 신청서"})[1], "커넥터 find_forms 도 같은 셈법")
check("_formHitsHtml(d.form_hits, q)" in _html and "_formView(" in _html and "서식 보기</button>" in _html,
      "화면: 검색 결과 위 '서식 바로 보기'·라이브러리 '서식 보기' 버튼")

print("35) 검색 카드 매칭 조문 — 인사규정 부칙 오인·앞 8개만 보던 문제, 긴 규정 발췌 구간")
_insa = A._reg_body_text(next(m["slug"] for m in A._load_reg_manifest() if m.get("title") == "인사규정"))
_old_exc = lambda b, q: (lambda p: b[:20000] if p < 0 else ("…" if max(0, p - 4000) > 0 else "") + b[max(0, p - 4000):max(0, p - 4000) + 20000])(b.lower().find(q))
check(len(_insa) > 20000 and "제72조(징계의 종류)" not in _old_exc(_insa, "징계") and "제72조(징계의 종류)" in A._best_excerpt(_insa, "징계"),
      "인사규정 '징계': 발췌가 제72조(징계의 종류)~징계위원회 조문을 담음(예전 발췌는 제6조부터라 빠짐)")
check(A._best_excerpt(_insa, "휴직") == _old_exc(_insa, "휴직") and A._best_excerpt(_insa, "감봉") == _old_exc(_insa, "감봉"),
      "제목 일치 조문이 이미 발췌 안에 있거나 없으면 예전 발췌 그대로('휴직'·'감봉')")
check(A._best_excerpt("짧은 본문 징계", "징계") == "짧은 본문 징계", "20,000자 이하 규정은 본문 전체")
check(all(A._best_excerpt(_insa, q) == _old_exc(_insa, q) for q in ("보수", "의무", "개정")),
      "부칙에 인용된 다른 내규 개정문의 '제N조(…)'는 제목 일치 조문으로 세지 않음('보수'·'의무'·'개정' 예전 발췌)")
_mg = A._reg_body_text(next(m["slug"] for m in A._load_reg_manifest() if m.get("title") == "민간육종연구단지 운영규칙"))
check(all(A._best_excerpt(_mg, q) == _old_exc(_mg, q) for q in ("보증금", "원상복구")) and "제21조 (명도" not in A._best_excerpt(_mg, "원상복구"),
      "별지 계약서의 '제5조(임대차보증금)'·'제21조 (명도 및 원상복구)'로 발췌를 옮기지 않음")
_gs = A._best_excerpt(_insa, "감사")
check(len(_gs) == 20001 and "제89조(감사원" in _gs, "옮긴 발췌도 본문 끝을 넘지 않게 20,000자를 채움(인사규정 '감사' → 제89조 포함)")
_syn = "가" * 100 + "징계" + "나" * 30000 + "\n제99조(징계의 종류) 끝"
check(len(A._best_excerpt(_syn, "징계")) == 20001 and "제99조(징계의 종류)" in A._best_excerpt(_syn, "징계"), "제목 일치 조문이 맨 끝이어도 발췌 20,000자")
_sj = [x for x in c.get("/api/internal/search", query_string={"query": "징계"}).get_json().get("structured", []) if x.get("title") == "인사규정"]
check(_sj and "제72조(징계의 종류)" in _sj[0]["content"], "/api/internal/search '징계' → 인사규정 발췌에 제72조")
_are = next(l for l in _html.split("\n") if l.startswith("const _ADDENDA_RE="))
check("(?!\\s*(?:법률|" in _are and "_artsForKw(content, q, name)" in _html and "extractRuleArticles(content,'',Infinity,name)" in _html
      and "d.article_ref ? _artsByTerms(content, [], name)" in _html and "it._kwNos.has(hno)" in _html and "'전문 확인'" in _html,
      "화면: 법령 부칙 인용은 부칙 머리 아님 · 조문은 규정 전체에서 골라 8개(시험: test_autocomplete 6)")

print("36) 검색 카드 조문 조각 — 부칙 개정문·규정 머리글·서식에서만 찾은 곳(화면 시험: test_autocomplete 7)")
def _sby(q):
    _d = c.get("/api/internal/search", query_string={"query": q}).get_json()
    return _d, {x["title"]: x for x in (_d.get("structured") or [])}
_d36, _b36 = _sby("초과근무")
_bo = _b36.get("보수규정 시행세칙") or {}
_bc = _bo.get("content", "")
_ba = re.search(r"\n\s*부\s*칙\s*<", _bc)
check(_ba and not _bo.get("via") and "시간외근무" in (_d36.get("expand_terms") or [])
      and "초과근무" not in _bc[:_ba.start()] and "초과근무" in _bc[_ba.start():] and "제33조(시간외근무의 한도)" in _bc[:_ba.start()],
      "'초과근무': 보수규정 시행세칙은 부칙 개정문(제5조 다른 내규의 개정)에만 검색어, 본문엔 같은 말(시간외근무) 조문")
check("if(!d.article_ref && !terms && !it.via && !arts.total && expT){ const a=_artsByTerms(content, expT, name); if(a.total) arts=a; }" in _html and "function _addendaArts(" in _html
      and "_add:date?`부칙 <${date}>`:'부칙'" in _html and "const artNo=tag ? '' :" in _html,
      "화면: 같은 말로 넓힌 검색에서 검색어가 본문 조문에 없으면(부칙에만) 같은 말로 본문 조문을 고르고, 부칙 조각은 '부칙' 이름표·본문 조문 번호로 옮기지 않음(행동 시험: test_autocomplete 12)")
_d36, _b36 = _sby("휴일근무")
_jc = (_b36.get("직원채용지침") or {}).get("content", "")
_jf = re.search(r"(?m)^\s*〔별지 제18호 서식〕〈제38조 관련〉", _jc)
check(_jf and _jc.lower().find("휴일근무") > _jf.start(), "'휴일근무': 직원채용지침은 별지 제18호 서식(근로계약서)에만 나옴")
_d36, _b36 = _sby("인사규정")
_ic = (_b36.get("인사규정") or {}).get("content", "")
_i1 = _ic.find("제1조(")
check(_i1 > 0 and "제정" in _ic[:_i1] and "인사규정" not in re.sub(r"\s+", "", _ic[_i1:]),
      "'인사규정': 인사규정 본문 조문엔 검색어가 없고 제목·제정/개정 연혁에만 있음")
check("function _stripRegHead(" in _html and "function _apxArts(" in _html and "_artsLead(content, name)" in _html
      and "filter(a=>!a._sem && !_artExtra(a))" in _html and 'class="art-no art-no-tag"' in _html and "'앞 조문 미리보기'" in _html,
      "화면: 머리글은 조문으로 보지 않고, 서식 조각은 '별지 제N호 서식' 이름표, 규정명 일치 카드는 앞 조문 — 부칙·서식 조각은 조문 수·순위에서 뺌")

print("37) 조문 나누기 — 장·절 제목 뒤 조문, 마지막 조문의 부칙·서식 글, 가지 조문 표기")
import re as _re
import naegyu_chunks as _rc
_gaps, _mixed, _branch_bad, _nregs = [], [], [], 0
_ADD_HEAD = _re.compile(r"부\s*칙\s*[<〈＜(（\[]\s*(?:\d|제\s*정|개\s*정|전부|일부|타)")    # '부 칙 <2009. 09. 11.>'·'부칙〈개정'
for _m in A._load_reg_manifest():
    _p = os.path.join(ROOT, "regulations", _m["slug"], "index.html")
    if not os.path.exists(_p):
        continue
    _nregs += 1
    _txt = _rc.html_to_text(open(_p, encoding="utf-8").read())
    _arts = [a for a in _rc.split_articles(_txt, _m["title"]) if a["no"] and not a["addenda"]]
    _prev, _sub = 0, 0
    for _a in _arts:                                   # 본문 조문 번호가 1..N 으로 이어지는지(삭제·이동 표기 제외)
        _b, _, _s = _a["no"].partition("의")
        _b, _s = int(_b), int(_s or 0)
        if _b == _prev and _s > _sub:
            _sub = _s
            continue
        if _b > _prev:
            _need = list(range(_prev + 1, _b)) + ([_b] if _s else [])
            _gone = [n for n in _need if _re.search(r"(?:^|\n)[ \t\u3000]*제\s*%d\s*조\s*(?:[<〈\[〔(＜]\s*)?(?:삭\s*제|〔|<\s*삭)" % n, _txt)]
            if len(_gone) < len(_need):
                _gaps.append(f"{_m['title']} 제{_prev}조→{_rc.art_label(_a['no'])}")
            _prev, _sub = _b, _s
            continue
        if _b == 1 and _a["art_title"] in _rc._BOILER_TITLE:
            break                                      # 부칙 머리 없이 시작한 부칙(에너지 관리 규칙 '제1조(시행일)')
        _gaps.append(f"{_m['title']} 제{_prev}조 뒤 {_rc.art_label(_a['no'])}({_a['art_title']})")
        _prev, _sub = _b, _s
    _mixed += [f"{_m['title']} 제{a['no']}조" for a in _arts if _ADD_HEAD.search(a["body"])]
for _ch in _rc.iter_chunks():
    if "의" in _ch["no"] and not _ch["text"].startswith(f"{_ch['title']} {_rc.art_label(_ch['no'])}"):
        _branch_bad.append(_ch["text"][:40])
check(_nregs == len(A._load_reg_manifest()) and not _gaps, f"{_nregs}개 규정 본문 조문 번호가 1..N 으로 이어짐(삭제 표기 제외) {_gaps[:5]}")
check(not _mixed, f"본문 조문에 부칙 머리('부 칙 <날짜>')가 섞이지 않음(예전 120개) {_mixed[:5]}")
check(not _branch_bad and _rc.art_label("32의2") == "제32조의2" and _rc.art_label("7") == "제7조",
      f"가지 조문 머리는 '제32조의2'(예전 '제32의2조') {_branch_bad[:3]}")
_miss7 = [("계약사무규칙", "7", "계약의 원칙"), ("윤리경영규정", "12", "윤리헌장과 윤리강령"), ("윤리경영규정", "13", "임직원 행동강령"),
          ("윤리경영규정", "17", "인권경영규칙"), ("안전보건관리규칙", "60", "근골격계질환예방"),
          ("농업연구개발성과 해외진출 사업화 지원 관리규칙", "14", "협약의 체결"), ("농업실용화기술R＆D지원 관리지침", "22", "협약의 체결")]
_bad = []
for _t, _n, _at in _miss7:
    _d = c.get("/api/internal/search", query_string={"query": f"{_t} 제{_n}조"}).get_json()
    _e, _tx = _tool("get_article", {"regulation": _t, "article": _n})
    if not ((_d.get("structured") or [{}])[0].get("content", "").startswith(f"제{_n}조({_at})")
            and not _e and _tx.startswith(f"「{_t}」 제{_n}조({_at})")):
        _bad.append(f"{_t} 제{_n}조")
check(not _bad, f"장·절 제목('…방법'·'…강령'·'…규칙'·'협약') 뒤 조문 7개를 웹·커넥터에서 찾음 {_bad}")
_e, _tx = _tool("get_article", {"regulation": "계약사무규칙", "article": "6의2"})
check(not _e and "제7조(계약의 원칙)" not in _tx and "제2장" not in _tx, "앞 조문(제6조의2)에 다음 장 제목·조문이 붙지 않음")
_ol = _tool("get_regulation_outline", {"regulation": "직제규정"})[1] + _tool("get_regulation_outline", {"regulation": "재무회계규정"})[1]
check("제19조(각 부서)" in _ol and "제11조(거래의 처리)" in _ol and _rc.is_boilerplate("기구", "삭제 <2017.11.09.>"),
      "짧은 한 문장 조문('각 부서의 분장업무는 시행세칙으로 정한다.')도 목차·검색에 남김(삭제 표기만 뺌)")
_insa_ch = [x for x in _rc.iter_chunks([next(m["slug"] for m in A._load_reg_manifest() if m["title"] == "인사규정")]) if not x["addenda"]]
check([x["no"] for x in _insa_ch].count("2") == 1 and "실용화재단 직원의 임용등에 관한 특례" in next(x["text"] for x in _insa_ch if x["no"] == "52"),
      "'농촌진흥법 부칙<법률 제9957호…>제2조(…)' 인용을 조문 시작으로 보지 않음(인사규정 제52조가 잘리지 않음)")
_e, _tx = _tool("get_article", {"regulation": "내규관리규칙", "article": "34"})
_e2, _tx2 = _tool("get_article", {"regulation": "공무국외출장 관리규칙", "article": "15"})
check(not _e and len(_tx) < 1500 and "부 칙" not in _tx and not _e2 and len(_tx2) < 600 and "실시계획서" not in _tx2,
      f"마지막 조문에 부칙·별지 서식 글이 붙지 않음(내규관리규칙 제34조 {len(_tx)}자·공무국외출장 관리규칙 제15조 {len(_tx2)}자, 예전 7,557·4,018자)")
_tl_ch = list(_rc.iter_chunks([next(m["slug"] for m in A._load_reg_manifest() if m["title"] == "공무국외출장 관리규칙")]))
check(any(x["no"] == "" and x["boiler"] and x["art_title"] == "부칙" and "실시계획서" in x["text"] for x in _tl_ch),
      "본문 뒤 부칙·서식 글은 번호 없는 상용구 조각으로 남김(검색 낱말 사전용, 검색·목차에는 안 나옴)")
def _top1(q):
    return next((l for l in _tool("search_regulations", {"query": q})[1].splitlines() if _re.match(r"^1\. 「", l)), "")
_t1 = {q: _top1(q) for q in ("출장 숙박비 한도", "국외 출장 일비", "일상감사 대상", "일상감사를 받아야 하는 계약 금액은?")}
check(all(_t1.values()) and not any(x in v for v in _t1.values() for x in ("관리규칙」 제15조(기타)", "내규관리규칙」 제34조", "위임전결규칙」 제13조")),
      f"마지막 조문이 부칙·서식 글로 검색 1위를 차지하지 않음 {[v[:40] for v in _t1.values()]}")
_d = c.get("/api/internal/search", query_string={"query": "인사규정 제32조의2"}).get_json()
_e, _tx = _tool("get_article", {"regulation": "인사규정", "article": "제32조의2"})
check((_d.get("structured") or [{}])[0].get("content", "").startswith("제32조의2(승진심의대상자")
      and _tx.split("\n\n", 1)[-1].startswith("제32조의2(승진심의대상자"), "가지 조문 본문 머리 '제32조의2(…)' — 웹 조문 카드·커넥터")
check(c.get("/api/internal/search", query_string={"query": "인사규정 제38조의2"}).get_json().get("article_missing", {}).get("no") == "38의2"
      and _tool("get_article", {"regulation": "민간육종연구단지 운영규칙", "article": "5"})[0] is True,
      "부칙 개정문·별지 계약서 안의 '제N조(…)'를 그 규정의 조문으로 보여 주지 않음(인사규정 제38조의2·민간육종연구단지 운영규칙 제5조)")
check("amLabel=escHtml(_acArtLabel(am.no))" in _html and "제${escHtml(String(am.no))}조" not in _html
      and "_wsJumpAfterOpen(reg,'internal',_acArtLabel(art))" in _html,
      "화면: 없는 조문 안내·근거 조문 바로가기도 '제32조의9' 표기(시험: test_autocomplete 8)")

print("38) 별표·별지 번호 읽기 — 하나의 읽기(reg_attach)·가지 번호·번호 없는 별표·삭제 표기")
def _q38(q):
    return c.get("/api/internal/search", query_string={"query": q}).get_json()
def _tool38(name, args):                              # 다른 IP 로(분당 상한 셈이 앞 시험과 섞이지 않게)
    r = c.post("/regs/mcp", data=_json.dumps({"jsonrpc": "2.0", "id": 38, "method": "tools/call", "params": {"name": name, "arguments": args}}),
               content_type="application/json", environ_base={"REMOTE_ADDR": "10.38.0.1"})
    res = (r.get_json(silent=True) or {}).get("result") or {}
    return res.get("isError"), ((res.get("content") or [{}])[0]).get("text", "")
_man38 = A._load_reg_manifest()
_slug38 = {m["title"]: m["slug"] for m in _man38}
# direct-2: '별지 제6호의2 서식'(호 뒤 가지 번호)을 별지 6으로 읽지 않음
_g38 = _RA.attachments(_slug38["기술평가규정"])["별지"]
check(_g38["6"]["title"].startswith("농식품 기술평가 수행기관 선정평가표") and "제33조제1항" in _g38["6"]["basis"]
      and _g38["6의2"]["title"].startswith("농식품 기술평가 수행기관 최종평가표") and _g38["6의2"]["basis"] == "제40조제4항 관련"
      and _g38["6의2"]["label"] == "별지 제6호의2 서식" and "1의2" in _g38, "'별지 제6호의2 서식' → 6의2(최종평가표), 별지 6은 선정평가표 그대로")
check({"5의2", "5의3", "5의4", "8의2"} <= set(_RA.attachments(_slug38["분석시험 의뢰 및 처리규칙"])["별지"])
      and "2의2" in _RA.attachments(_slug38["종자산업진흥센터 시험분석 의뢰 및 처리규칙"])["별지"],
      "같은 표기의 다른 서식도(분석시험 의뢰 5의2~5의4·8의2, 종자산업진흥센터 2의2)")
_bad38 = [(m["title"], kd, k, it["title"]) for m in _man38 for kd, b in _RA.attachments(m["slug"]).items()
          for k, it in b.items() if re.match(r"의\s*\d", it["title"] or "") or re.match(r"[\]〕]", it["title"] or "")]
check(not _bad38, f"어느 규정에도 '의2 서식〕' 같은 머리 조각 제목이 없음 {_bad38[:3]}")
check({x: (_q38(x).get("form_ref") or {}).get("no") for x in ("기술평가규정 별지6", "기술평가규정 별지6의2", "기술평가규정 별지 제6호의2 서식")}
      == {"기술평가규정 별지6": "6", "기술평가규정 별지6의2": "6의2", "기술평가규정 별지 제6호의2 서식": "6의2"}
      and (_q38("기술평가규정 별지6의2").get("form_ref") or {}).get("name", "").startswith("농식품 기술평가 수행기관 최종평가표"),
      "웹: '기술평가규정 별지6의2'·'별지 제6호의2 서식' → 최종평가표, '별지6' → 선정평가표")
check("최종평가표" in _tool38("get_form", {"regulation": "기술평가규정", "number": "제6호의2"})[1]
      and "선정평가표" in _tool38("get_form", {"regulation": "기술평가규정", "number": "6"})[1], "커넥터 get_form 도 '제6호의2'")
_r38 = _RA.attachments(_slug38["감사규정 시행세칙"])["별지"]
check({"9서식1", "9서식5", "17서식1", "17서식3"} <= set(_r38) and _r38["17서식3"]["title"] == "일상감사재검토의견서"
      and _r38["17서식3"]["label"] == "별지 제17호 서식3", "'[별지 제17호 서식1]·서식2·서식3' — 같은 호의 서식 여럿을 하나로 덮어쓰지 않음")
# direct-3·code-1: 웹 별표 바로가기도 reg_attach 하나로 — 가지 번호·번호 없는 별표
_a38 = _q38("복리후생규칙 별표2의2").get("annex_ref") or {}
check(_a38.get("no") == "2의2" and _a38.get("name") == "출산축하금 지급 세부기준" and "2,000,000" in _a38.get("md", ""),
      "'복리후생규칙 별표2의2' → 출산축하금 지급 세부기준(둘째 200만원)")
check((_q38("농업실용화기술R＆D지원 관리지침 별표4-1").get("annex_ref") or {}).get("name") == "인건비 세부 산정기준",
      "'…관리지침 별표4-1' → 인건비 세부 산정기준")
_w38 = _q38("위임전결규칙 별표").get("annex_ref") or {}
check(_w38.get("label") == "별표" and _w38.get("name") == "전결사항" and _w38.get("basis") == "제6조관련" and "전결권자" in _w38.get("md", ""),
      "번호 없는 별표 하나뿐인 규정: '위임전결규칙 별표' → 그 별표(이름은 칸 머리 '구분'이 아니라 제6조 제목)")
_ax38 = c.get("/api/internal/annexes", query_string={"name": "복리후생규칙"}).get_json()["annexes"]
check([x["no"] for x in _ax38] == ["1", "2", "2의2", "3"] and not any(x["name"].startswith("<") for x in _ax38),
      "자동완성 별표 목록: 2의2 포함, 별표 3 이름이 개정 표기('<신설 …>')가 아님")
_ax38 = c.get("/api/internal/annexes", query_string={"name": "재무회계규정 시행세칙"}).get_json()["annexes"]
check(len(_ax38) == 6 and all(x["label"] == "별표" and x["ref"] == x["name"] for x in _ax38), "번호 없는 별표 6개도 제안 — 표 이름으로 연다")
_d38 = [(m["title"], sorted(set(A._reg_annexes(m["title"])) - {k for k, v in _RA.attachments(m["slug"])["별표"].items() if not v["deleted"]}))
        for m in _man38]
_d38 = [x for x in _d38 if x[1]]
check(not _d38, f"본문 평문 읽기가 찾은 별표는 모두 원본 HTML 읽기에도 있음(전 규정) {_d38[:3]}")
check((_q38("한국농업기술진흥원 정관 별표1").get("annex_ref") or {}).get("name") == "기본재산 목록"
      and (_q38("정보화업무처리규칙 별표2").get("annex_ref") or {}).get("name") == "정보화 심의위원회 결과",
      "괄호 머리만 있는 '[별표 1]'도 별표 머리(정관 기본재산 목록·정보화 별표2)")
_fl38 = c.get("/api/internal/forms").get_json()["forms"]
check("재무회계규정 시행세칙" in {f["reg"] for f in _fl38 if f["kind"] == "별지" and f["no"] == "26"},
      "'❲별지 제12호 서식❳' 같은 괄호도 머리(재무회계규정 시행세칙 별지 12~27)")
_miss38 = []
with A.app.test_request_context("/api/internal/search"):
    for f in _fl38:
        q = A._att_query(f["reg"], {"kind": f["kind"], "no": f["no"], "ref": f["ref"]})
        ref = A._int_att_ref(q)
        r = A._int_att_resp(q, *ref) if ref else None
        got = (r or {}).get("annex_ref" if f["kind"] == "별표" else "form_ref") or {}
        if got.get("no") != f["no"]:
            _miss38.append((q, got.get("no")))
check(not _miss38, f"서식 라이브러리의 모든 별표·별지가 그 '서식 보기' 검색어로 바로 열림({len(_fl38)}건) {_miss38[:3]}")
check(A._att_query("여비규정", {"kind": "별표", "no": "2", "ref": "2"}) == "여비규정 별표2"
      and A._att_query("재무회계규정 시행세칙", {"kind": "별표", "no": "무번호5", "ref": "일상경비의 범위"}) == "재무회계규정 시행세칙 별표 일상경비의 범위",
      "검색어 꼴: 번호는 붙여서, 번호 없는 별표는 표 이름(화면 _attQuery 와 같은 꼴 — test_autocomplete 9)")
_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
check("!/^무번호/.test(String(f.no))" not in _html and "argAttr(String(f.ref||f.no))" in _html and "_attQuery(it.name, it.att, it.ref||it.no)" in _html,
      "화면: 라이브러리 '서식 보기'·자동완성이 ref 로 바로 열기(번호 없는 별표도 버튼)")
# direct-4: 삭제 표기·삭제 조문·부칙 개정문
_s38 = _RA.attachments(_slug38["분석시험 등의 수수료 규정"])["별표"]
check(_s38["2"]["deleted"] and _s38["2"]["deleted_on"] == "2025.03.27." and _s38["3"]["deleted"] and _s38["2"]["title"] == "조달물자 전문검사 수수료",
      "'[별표 2] 조달물자 전문검사 수수료<삭제 2025.03.27.>' → 삭제(날짜), 이름에서 삭제 표기는 뺌")
_lc38 = _RA.attachments(_slug38["저탄소 농산물 인증제 세부운영요령"])["별지"]
check(_lc38["12"]["deleted"] and _lc38["14"]["deleted"] and not _lc38["13"]["deleted"], "'<삭제 2026.04.16.>' 별지 12·14 삭제, 13은 그대로")
check(not any(f["reg"] == "저탄소 농산물 인증제 세부운영요령" and f["kind"] == "별지" and f["no"] in ("12", "14") for f in _fl38)
      and not any(f["reg"] == "분석시험 등의 수수료 규정" and f["no"] in ("2", "3") for f in _fl38), "삭제된 별표·별지는 서식 라이브러리에 없음")
check(not _RA._DEL.search("개인정보 삭제 요청서") and _RA._DEL.search("<삭제>") and _RA._DEL.search("<개정 2022.02.24., 삭제 2023.05.09.>"),
      "삭제 판정: 이름 속 '삭제'는 아님, '<삭제>'·'<개정 …, 삭제 날짜>'는 삭제")
_m38 = _q38("분석시험 등의 수수료 규정 별표2").get("annex_missing") or {}
check(_m38.get("deleted") is True and _m38.get("deleted_on") == "2025.03.27." and _m38.get("name") == "조달물자 전문검사 수수료"
      and _m38.get("others") == ["1"], "웹: 삭제된 별표 → '없다'가 아니라 삭제됐다고(날짜·이름)")
check((_q38("저탄소 농산물 인증제 세부운영요령 별지12").get("form_missing") or {}).get("deleted") is True, "웹: 삭제된 별지도 삭제 안내(빈 카드 아님)")
_am38 = _q38("감사규정 제32조").get("article_missing") or {}
check(_am38.get("deleted") is True and _am38.get("note") == "<개정 2023.07.26.>", "'감사규정 제32조'(삭제) → 삭제된 조문이라고 + 개정 표기")
check((_q38("직제규정 제12조의2").get("article_missing") or {}).get("deleted") is True
      and (_q38("경영관리규칙 제33조").get("article_missing") or {}).get("deleted") is True
      and "deleted" not in (_q38("감사규정 제99조").get("article_missing") or {}), "가지 조문 삭제도, 없는 조문은 그냥 '없음'")
check(_q38("청원경찰 근무규칙 별표2").get("tool") != "annex-ref" and "2" not in A._reg_annexes("청원경찰 근무규칙"),
      "부칙 개정문('…주석 일부를 아래와 같이 한다')을 별표 2 카드로 보여 주지 않음(평문 읽기도 같은 기준)")
check(not _RA.attachments(_slug38["직제규정 시행세칙"])["별지"]
      and not any(it["no"].startswith("무번호") for it in _RA.attachments(_slug38["직제규정 시행세칙"])["별표"].values())
      and not _RA.attachments(_slug38["보직관리기준"])["별지"], "부칙의 '[별지1] 생 략'·'…[별지 2]와 같이 한다'는 별표·별지가 아님")
_ia38 = _RA.attachments(_slug38["내규관리규칙"])["별지"]
check(_ia38["10"]["deleted"] and _ia38["10"]["chars"] < 40 and _ia38["7"]["title"] == "내규관리대장",
      "삭제된 별지 뒤의 글(붙임)은 그 서식 내용이 아님 · 머리만 있는 '[별지 제7호 서식]'도 서식")
# code-10·direct-12: 번호 없는 '규정명 별표/별지' Enter → 목록, 표기 변형
_l38 = _q38("여비규정 별표").get("annex_list") or {}
check(len(_l38.get("items", [])) == 7 and _l38["items"][0]["label"] == "별표 1" and _l38["items"][0]["name"] == "여비지급구분표",
      "'여비규정 별표'(번호 없이) → 여비규정 별표 목록 7개(엉뚱한 규정 1위가 아님)")
check(len((_q38("계약사무규칙 별지").get("form_list") or {}).get("items", [])) == 9 and _q38("여비규정 별표 숙박비").get("tool") != "annex-ref",
      "'계약사무규칙 별지' → 서식 목록 9개, '여비규정 별표 숙박비'(번호·이름 아님)는 일반 검색")
check((_q38("감사규정 시행세칙 별지1의1").get("form_ref") or {}).get("name") == "감사지시서"
      and _RA.find(_slug38["복리후생규칙"], "별표", "2-2")["no"] == "2의2", "'1의1'과 '1-1'(가지 번호 표기)을 같은 번호로")
_ad38 = _q38("여비규정 부칙 제1조")
check((_ad38.get("article_missing") or {}).get("addenda") is True and not _ad38.get("structured")
      and A._int_article_ref("여비규정 부칙 제1조") is None, "'여비규정 부칙 제1조' → 본칙 제1조로 바꾸지 않고 부칙 안내")
check("am.addenda" in _html and "am.deleted" in _html and "d.annex_list||d.form_list" in _html and "function _annexListHtml(" in _html,
      "화면: 부칙·삭제 조문 안내, 번호 없는 별표 목록 카드")
# mcp-6: 번호 없는 별표 — 안내하는 값이 실제로 통함
_t38 = _tool38("find_forms", {"keyword": "출장", "kind": "별표"})[1]
check('number="국외출장 심사기준"' in _t38 and "무번호" not in _t38, "find_forms 가 번호 없는 별표에 실제로 통하는 값(표 이름)을 안내")
_ok38 = []
for _r, _n, _k in (("공무국외출장 관리규칙", "국외출장 심사기준", "심사기준"), ("공무국외출장 관리규칙", "무번호1", "심사기준"),
                   ("위임전결규칙", "1", "전결권자"), ("재무회계규정 시행세칙", "분임 지출원인행위", "분임"),
                   ("재무회계규정 시행세칙", "〔별표 1〕관련", "분임"), ("직제규정", "정원표", "정원")):
    _e, _t = _tool38("get_annex", {"regulation": _r, "number": _n})
    _ok38.append(not _e and _k in _t)
check(all(_ok38), f"get_annex: 표 이름·'무번호1'·하나뿐인 별표의 '1'·이름 일부·'〔별표 1〕관련' 모두 열림 {_ok38}")
_e38, _t38 = _tool38("get_annex", {"regulation": "재무회계규정 시행세칙", "number": "9"})
check(_e38 is True and '"일상경비의 범위"(번호 없음)' in _t38 and "무번호" not in _t38, "없는 번호 오류도 넣을 수 있는 값(표 이름)을 알려 줌")
_ids38 = [x["id"] for x in _json.loads(_tool38("search", {"query": "국외출장 전결권자"})[1])["results"]]
_f38 = _tool38("fetch", {"id": _ids38[0]})
check(not any("무번호" in x for x in _ids38) and _f38[0] is not True and "전결" in _f38[1], f"search 1위({_ids38[0]})를 fetch 로 열 수 있음")
check('number="전결사항"' in _tool38("get_annex", {"regulation": "위임전결규칙"})[1], "get_annex 목록: 번호 없는 별표에 넣을 값")

print("39) 휴대폰 화면 — 전문 창 높이·목차 위치·별표 카드 높이·법령 창 연계 바·교차 결과 바로가기(화면 함수: test_autocomplete 10)")
_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
_wsbase = _html[_html.index(".ws-pane{flex:1 1 0;"):]
_wsbase = _wsbase[:_wsbase.index("}") + 1]
check("position:relative" in _wsbase, "reader-1: .ws-pane 이 목차(.ws-toc, absolute)의 기준 — 목차가 페이지 맨 위가 아니라 창 머리 아래에")
_m720 = _html[_html.index("@media (max-width:720px){\n  .ws-grid{flex-direction:column;}"):]
_m720 = _m720[:_m720.index("\n}\n")]
check("flex:0 0 auto!important" in _m720 and "100dvh - var(--sticky-top,0px) - var(--sticky-bottom,0px) - 16px" in _m720
      and "max-height:75vh" not in _html and "position:static!important" not in _m720 and "position:relative!important" in _m720,
      "reader-3·mobile-3·law-8: 휴대폰 창은 한 화면 높이(세로 쌓기의 flex 기준 0 때문에 340px 에 머물던 것), 자유 배치도 목차 기준 유지")
check(".ws-pane-head .ws-move{display:none;}" in _m720, "휴대폰 창 머리 두 줄(◀▶ 숨김)")
check(".ws-pane .law-fam{flex-wrap:nowrap;overflow-x:auto;" in _m720, "law-8: 휴대폰 연계 법령 바는 옆으로 미는 한 줄(세 줄로 본문을 가리던 것)")
_ab = _html[_html.index(".annex-body{"):]
_ab = _ab[:_ab.index("}") + 1]
check("max-height" not in _ab and "overflow" not in _ab and ".annex-tbl :is(th,td):first-child{position:sticky;left:0;" in _html,
      "direct-7: 별표·별지 카드 본문은 안쪽 스크롤 상자 없이 다 펼침(비고가 갇히던 것), 넓은 표는 첫 열 고정")
check("html{scroll-padding-top:calc(var(--sticky-top,0px) + 8px)" in _html and "function _syncStickyVars(" in _html,
      "mobile-1·reader-4: 페이지 스크롤은 화면에 붙은 상단바·하단 탭만큼 비킴")
check('id="crossJump"' in _html and "_crossJumpSync();\n}" in _html and "@media(min-width:1180px){.cross-jump{display:none!important;}}" in _html,
      "law-8: 1열 화면에서 결과 아래 멀리 붙는 교차 결과로 가는 '아래에서 보기' 바로가기")
check(_html.count("_artFoldAll(") >= 6, "search-8: 휴대폰 카드의 긴 조문 접기(검색 결과·펼친 줄·교차 카드)")
_rd = c.get("/").get_data(as_text=True)
check('id="crossJump"' in _rd and "function _wsReveal(" in _rd, "서버가 내주는 첫 화면에도 반영")

print("40) 고장 난 버튼 — 인쇄·최근 개정일순·내규 오류 점검·업로드 관리 토큰·⤢ 크게 보기")
import re as _re40  # noqa: E402
import shutil as _sh40  # noqa: E402
import subprocess as _sp40  # noqa: E402
import tempfile as _tf40  # noqa: E402
_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
_up_html = open(os.path.join(ROOT, "upload.html"), encoding="utf-8").read()
# critic-1: 없는 #expDoc 만 보이게 하던 인쇄 규칙 때문에 어느 화면이든 빈 종이 → 지금 화면 본문만
_prints = _re40.findall(r"@media print\{(.*?)\n\}", _html, _re40.S)
check("#expDoc" not in _html and len(_prints) == 1 and "visibility:hidden" not in _prints[0],
      "인쇄: 본문을 다 숨기던 규칙(#expDoc 만 보이기) 없음 — 인쇄 규칙은 한 곳")
check(all(s in _prints[0] for s in (".ws-pane-body{overflow:visible", "body.fp-open .main{display:none",
                                     "body:not(.fp-open) .fullpanel{display:none", ".card-body{display:block", ".topbar,"))
      and "document.body.classList.toggle('fp-open', isOpen)" in _html and "addEventListener('beforeprint'" in _html,
      "인쇄: 작업공간 창은 높이 제한 없이·전문 창이 열려 있으면 그 문서만·검색 결과는 펼쳐서, 메뉴는 숨김(화면: Playwright 로 확인)")
check('onclick="window.print()">인쇄</button>' in _html and '<button class="fp-tbtn" onclick="fpPrint()"' in _html
      and "_leftDoc.docType==='internal'){ window.print(); return; }" in _html,
      "인쇄 버튼: 작업공간 바에 '인쇄', 전문 창 '인쇄'는 내규에서도(예전엔 법령만)")
# critic-6: '최근 개정일순'이 글자 순이라 10~12월이 아래로
check("_revSortKey(_extractRevInfo(it, it.matched_articles||[]).latest)" in _html and "localeCompare(rv(x))" not in _html
      and "'최근개정','개정일','매칭조문수'" in _html,
      "최근 개정일순: 날짜 수로 정렬, CSV 에 '개정일'(YYYY.MM.DD) 열(동작: test_autocomplete 11)")
# critic-4: 정상 규정 대부분에 '오류' — 실제 내규 123개 본문으로 확인(분석기는 화면 JS 그대로 node 로 실행)
_node = _sh40.which("node")
if not _node:
    print("  (node 가 없어 실제 내규 오류 점검 시험은 건너뜀 — CI 에서는 실행)")
else:
    _bodies = {m["title"]: A._reg_body_text(m["slug"]) for m in A._load_reg_manifest() if m.get("slug")}
    with _tf40.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as _f:
        json.dump(_bodies, _f, ensure_ascii=False)
    _js = r"""
const fs=require('fs'), vm=require('vm');
const html=fs.readFileSync(process.argv[1],'utf8'); const st=html.indexOf('function _ruleCheckAnalyze(');
let i=html.indexOf('{',st), d=0; for(;i<html.length;i++){ if(html[i]==='{') d++; else if(html[i]==='}' && --d===0) break; }
const ctx={}; vm.createContext(ctx); vm.runInContext(html.slice(st,i+1), ctx);
const out={}; for(const [n,t] of Object.entries(JSON.parse(fs.readFileSync(process.argv[2],'utf8')))){ ctx.T=t;
  const f=vm.runInContext('_ruleCheckAnalyze(T)',ctx); out[n]={e:f.filter(x=>x.sev==='error').length,w:f.filter(x=>x.sev==='warn').length}; }
console.log(JSON.stringify(out));"""
    _rc = json.loads(_sp40.run([_node, "-e", _js, os.path.join(ROOT, "index.html"), _f.name],
                               capture_output=True, text=True, timeout=120).stdout or "{}")
    os.unlink(_f.name)
    _err = [n for n, v in _rc.items() if v["e"]]
    _warn = [n for n, v in _rc.items() if v["w"]]
    check(len(_rc) >= 100 and len(_err) <= 5 and len(_warn) <= 20,
          f"내규 오류 점검: 실제 내규 {len(_rc)}개 중 '오류' {len(_err)}개·'주의' {len(_warn)}개(예전 82개·91개 — 부칙 제1조 중복·법령 인용·목록 번호 오탐)")
    check(_rc.get("복무규정", {}).get("e") == 0 and _rc.get("이사회 운영규정", {}).get("e") == 0,
          "복무규정(부칙 제1조 6번)·이사회 운영규정('제4조2' 표기)에 '오류' 없음")
# platform-5: 업로드 관리 탭에서 바로 되돌리면 토큰 칸이 숨어 있어 늘 401
_tab_at = _up_html.find('role="tablist"')
_tok_at = _up_html.find('id="bTokenField"')
_shared = _up_html[_up_html.find('id="sharedFieldsCard"'):_up_html.find('id="queueCard"')]
check(0 < _tok_at < _tab_at and 'id="bToken"' not in _shared and _up_html.count('id="bToken"') == 1,
      "업로드 화면: 토큰 칸은 탭 위 공통 자리(일괄 업로드 탭의 숨은 카드 안이 아님)")
check(_up_html.count("if(_status&&_status.token_required&&!$('bToken').value){showMgmtResult(false,") == 2
      and "(r.status===401?TOKEN_HINT:'')" in _up_html and "sessionStorage" not in _up_html and "localStorage.setItem('tok" not in _up_html,
      "되돌리기·일괄 되돌리기: 토큰이 비면 요청 전에 토큰 칸으로 안내, 401 이면 칸 확인 안내, 토큰은 저장하지 않음")
A.REG_UPLOAD_TOKEN = "secret-token"
_st = c.get("/api/regs/upload/status").get_json() or {}
_r401 = c.post("/api/regs/upload/delete", json={"slug": "없는규정"}, headers={"X-Forwarded-For": "203.0.113.140"})
A.REG_UPLOAD_TOKEN = ""
check(_st.get("token_required") is True and _r401.status_code == 401,
      "운영처럼 토큰을 두면 상태에 token_required(→ 토큰 칸 보임), 토큰 없는 되돌리기는 401")
# reader-6: ⤢ 로 간 전문 패널은 기능이 줄고 ↑↓·Ctrl+F 가 막힘 → 내규는 같은 창 크게 보기, 키는 막지 않음
_kd = _html[_html.find("// Ctrl+F: 조문 필터 포커스"):_html.find("// 패널 열릴 때 커서 초기화")]
check("if(!ff || !ff.offsetParent) return;" in _kd and _kd.find("if(!arts.length) return;") < _kd.find("e.preventDefault();\n      const step"),
      "전문 패널: 찾기 칸이 숨어 있으면 Ctrl+F 를 막지 않고, 옮길 조문이 없으면 ↑↓ 를 막지 않음")
check('Esc 닫기<span class="law-only"> · ↑↓ 조문 이동 · Ctrl+F 조문 검색</span>' in _html
      and "if(_wsPanes.some(p=>p.zoom)){ _wsZoomOff(); return; }" in _html and "AI·메모·비교" not in _html,
      "단축키 안내는 되는 것만(내규 전문은 'Esc 닫기'), Esc 로 크게 보기 해제, ⤢ 툴팁의 없앤 AI 기능 문구 삭제")

print("41) 커넥터 규정명 해석 — 줄인 이름은 한 규정으로 정해질 때만(첫 줄에 알림), 모호하면 후보 · 공개 API 의 올린 사람 이름 가림")
# mcp-2: '복무규정 세칙'이 복무규정으로 조용히 연결되던 것
_e, _t = _tool("get_article", {"regulation": "복무규정 세칙", "article": "13"})
check(not _e and _t.startswith("※ '복무규정 세칙'을 「복무규정 시행세칙」으로 찾았습니다") and "「복무규정 시행세칙」 제13조(특별휴가)" in _t,
      "'복무규정 세칙' → 복무규정 시행세칙 제13조(특별휴가), 첫 줄에 고쳐 찾은 알림(예전: 복무규정 제13조)")
check(all(f"「{_n} 시행세칙」 제13조" in _tool("get_article", {"regulation": f"{_n} 세칙", "article": "13"})[1] for _n in ("인사규정", "보수규정", "감사규정"))
      and all("「복무규정 시행세칙」 제13조" in _tool("get_article", {"regulation": _n, "article": "13"})[1] for _n in ("복무세칙", "복무 세칙", "복무규정 시행")),
      "인사·보수·감사규정 세칙, '복무세칙'·'복무 세칙'·'복무규정 시행'도 그 시행세칙으로")
_e, _t = _tool("get_article", {"regulation": "여비규정 시행세칙", "article": "13"})
check(_e is True and "찾지 못했습니다" in _t and "비슷한 이름: 여비규정" in _t and "제13조(" not in _t,
      "없는 규정('여비규정 시행세칙')은 여비규정으로 바꾸지 않고 오류 + 비슷한 이름")
check("「복무규정 시행세칙」 별표 1" in _tool("get_annex", {"regulation": "복무규정 세칙", "number": "1"})[1], "get_annex 도 같은 해석")
_t = _tool("search_regulations", {"query": "복무규정 세칙 제13조"})[1]
check(_t.startswith("※ '복무규정 세칙'을 「복무규정 시행세칙」으로") and "제13조(특별휴가)" in _t, "search_regulations '복무규정 세칙 제13조'도")
check(_tool("get_article", {"regulation": "여비 규정", "article": "5"})[1].startswith("「여비규정」 제5조")
      and _tool("get_article", {"regulation": "「여비규정」", "article": "5"})[1].startswith("「여비규정」 제5조"),
      "이름이 맞으면(띄어쓰기·「」 무시) 알림 없이 그대로")
# code-6: 모호하거나 일부만 맞는 이름에 아무 규정이나 고르던 것
_e, _t = _tool("get_article", {"regulation": "안전관리규칙", "article": "5"})
check(_e is True and "여러 개" in _t and "전기안전관리규칙" in _t and "연구실 안전관리규칙" in _t, "모호한 이름('안전관리규칙') → 오류 + 후보 둘(예전: 전기안전관리규칙 제5조)")
check(all(_tool("get_regulation_outline", {"regulation": _n})[0] is True for _n in ("규정", "시행세칙", "운영규칙", "청원경찰", "(", "출장")),
      "'규정'·'시행세칙'·'운영규칙'·'청원경찰'·'('·'출장' → 아무 규정이나 고르지 않고 오류")
check("비슷한 이름: 공무국외출장 관리규칙" in _tool("get_regulation_outline", {"regulation": "출장"})[1], "낱말 중간만 맞는 이름('출장')은 후보로만 알림")
_e, _t = _tool("get_article", {"regulation": "여비", "article": "5"})
check(not _e and _t.startswith("※ '여비'를 「여비규정」으로 찾았습니다") and "여비업무 처리지침" in _t.split("\n")[0],
      "'여비' → 여비규정('여비'+'규정'인 이름이 하나뿐) + 이름이 비슷한 다른 내규도 알림")
check([A._find_reg_original(_n) for _n in ("(", "시행세칙", "안전관리규칙", "출장", "규정")] == [None] * 5
      and A._find_reg_original("감사")["title"] == "감사규정" and A._find_reg_original("복무규정 세칙")["title"] == "복무규정 시행세칙",
      "웹도 같은 해석(_find_reg_original)")
_r = c.get("/api/internal/doc", query_string={"name": "("})
check(_r.status_code == 404 and "찾지 못했습니다" in (_r.get_json() or {}).get("error", ""), "웹 전문 '(' → 쌀(벼) 품종검정요령이 아니라 '찾지 못함'")
_r = c.get("/api/internal/doc", query_string={"name": "시행세칙"}).get_json()
check("여러 개" in _r.get("error", "") and len(_r.get("candidates") or []) == 7, "웹 전문 '시행세칙' → 후보 7개 안내")
check((c.get("/api/internal/search", query_string={"query": "복무규정 세칙 제13조"}).get_json().get("article_ref") or {}).get("title") == "복무규정 시행세칙"
      and c.get("/api/internal/search", query_string={"query": "시행세칙 제5조"}).get_json().get("tool") != "article-ref",
      "웹 '복무규정 세칙 제13조' → 복무규정 시행세칙 제13조, '시행세칙 제5조'는 조문 바로가기 아님")
_t = _tool("search_regulations", {"query": "안전관리규칙 제5조"})[1]
check(_t.startswith("※ '안전관리규칙'으로 찾은 내규가 여러 개입니다") and "낱말 검색 결과" in _t.split("\n")[0], "search 의 모호한 규정명 → 첫 줄에 후보 알림 후 낱말 검색")
# mcp-9: 조문·별지 직접 지정
check("제67조의2(" in _tool("get_article", {"regulation": "인사규정 시행세칙", "article": "67-2"})[1]
      and "제67조의2(" in _tool("get_article", {"regulation": "인사규정 시행세칙", "article": "67－2"})[1], "'67-2'·'67－2' → 제67조의2(예전: 제67조)")
check(_tool("search_regulations", {"query": "복무규정 시행세칙 별지3"})[1].startswith("「복무규정 시행세칙」 별지 제3호 서식 육아기 단축근무 신청서"),
      "search '규정명 별지N' → 그 서식(예전: 별지 제2호가 1위)")
_t = _tool("search_regulations", {"query": "여비규정 제99조"})[1].split("\n")[0]
check(_t.startswith("※ 「여비규정」에 제99조가 없습니다") and "제1조~제29조" in _t and "낱말 검색 결과" in _t, "없는 조문 → 첫 줄에 '없음'과 조문 범위, 그다음 낱말 검색")
_t = _tool("search_regulations", {"query": "여비규정 별표99"})[1].split("\n")[0]
check(_t.startswith("※ 「여비규정」에서 별표 '99'") and "낱말 검색 결과" in _t, "없는 별표 번호도")
check(not _tool("get_form", {"regulation": "농업실용화기술R&D지원 관리지침", "number": "6의2"})[0]
      and not _tool("get_annex", {"regulation": "복리후생규칙", "number": "2-2"})[0], "반각 'R&D'·'6의2'(원본 6-2), '2-2'(원본 2의2) — 가지 번호 표기 무관")
check("비슷한 이름: 여비규정" in _tool("get_article", {"regulation": "여비규칙", "article": "5"})[1]
      and "여비규정" in _tool("search_regulations", {"query": "여비규칙"})[1], "끝말이 틀린 이름('여비규칙') → 비슷한 이름")
check(len(_tool("search_regulations", {"query": "여비 " * 3000})[1].split("\n")[0]) < 300, "긴 질문은 머리줄에 100자까지만")
# mcp-10: limit 최대 20
check("관련 조문·별표 20개" in _tool("search_regulations", {"query": "휴가", "limit": 20})[1].split("\n")[0]
      and "관련 조문·별표 8개" in _tool("search_regulations", {"query": "휴가"})[1].split("\n")[0], "limit 20 → 20개(예전: 11개), 기본 8개 그대로")
# mcp-11: name 이 배열·객체
_st, _d = _mcp([{"jsonrpc": "2.0", "id": 1, "method": "ping"}, {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": ["search"]}}])
check(_st == 200 and [x.get("id") for x in _d] == [1, 2] and _d[0].get("result") == {} and _d[1]["error"]["code"] == -32602,
      "묶음 안 이름이 배열인 요청 → 그것만 -32602, ping 응답은 그대로(예전: 500 HTML)")
check(_rpc("prompts/get", {"name": {"a": 1}})[1]["error"]["code"] == -32602 and _rpc("tools/call", {"name": {"a": 1}})[1]["error"]["code"] == -32602,
      "prompts/get·tools/call 의 객체 이름도 -32602")
import naegyu_mcp as _MS  # noqa: E402
_pt, _MS._prompt_text = _MS._prompt_text, (lambda *a: 1 / 0)
_st, _d = _mcp([{"jsonrpc": "2.0", "id": 1, "method": "ping"},
                {"jsonrpc": "2.0", "id": 2, "method": "prompts/get", "params": {"name": "regulation_answer", "arguments": {"question": "x"}}}])
_MS._prompt_text = _pt
check(_st == 200 and _d[0].get("result") == {} and _d[1]["error"]["code"] == -32603, "메시지 하나의 뜻밖의 오류 → 그것만 -32603(JSON), 나머지 응답은 그대로")
# platform-11: 로그인 없이 보는 진단·상태 API 의 올린 사람 이름·환경변수 이름
def _who(d):
    ups = d.get("uploaded") or []
    return ({u.get("uploader") or "" for u in ups}
            | {(h.get("entry") or {}).get("uploader") or "" for u in ups for h in (u.get("history") or []) if isinstance(h, dict)})
_real = ({m.get("uploader") or "" for m in A._uploaded_regs()}
         | {(h.get("entry") or {}).get("uploader") or "" for m in A._uploaded_regs() for h in (m.get("history") or []) if isinstance(h, dict)})
A.REG_UPLOAD_TOKEN = "secret-token"
check(_who(c.get("/api/regs/upload/status").get_json()) <= {"", "관리자", "ALIO 자동 동기화"}
      and _who(c.get("/api/regs/upload/status", headers={"X-Upload-Token": "wrong"}).get_json()) <= {"", "관리자", "ALIO 자동 동기화"},
      "토큰 없는(틀린) 요청 → 올린 사람 이름은 '관리자'(자동 동기화 표시는 그대로), 이전 개정 이력 안의 이름도")
check(_who(c.get("/api/regs/upload/status", headers={"X-Upload-Token": "secret-token"}).get_json()) == _real, "업로드 토큰이 맞으면 실제 이름")
check(set(c.get("/api/stats/status").get_json()) == {"enabled"}
      and {"env_names", "on_vercel"} <= set(c.get("/api/stats/status", headers={"X-Upload-Token": "secret-token"}).get_json()),
      "통계 진단: 누구에게나 켜짐 여부만, 환경변수 이름·서버 위치는 토큰이 맞을 때만")
for _ in range(A._AUTH_FAIL_PER_MIN + 1):
    c.get("/api/regs/upload/status", headers={"X-Forwarded-For": "203.0.113.77"})
_r = c.post("/api/regs/upload/delete", json={"slug": "없는규정"}, headers={"X-Forwarded-For": "203.0.113.77", "X-Upload-Token": "secret-token"})
check(_r.status_code != 401, f"토큰 없이 본 상태 조회는 틀린 토큰 시도로 세지 않음 ({_r.status_code})")
A.REG_UPLOAD_TOKEN = ""
check(_who(c.get("/api/regs/upload/status").get_json()) == _real, "토큰을 두지 않은 개발 서버(내 PC 직접 접속)는 그대로")


print("42) 묶음을 합친 뒤 이음새 — 커넥터 별표·별지·삭제 조문, 크게 보기·인쇄, 업로드 이력 이름")
_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
_up_html = open(os.path.join(ROOT, "upload.html"), encoding="utf-8").read()
_e, _tx = _tool("get_article", {"regulation": "감사규정", "article": "32"})
check(_e is True and "삭제된 조문" in _tx and "2023.07.26" in _tx and "제32조가 없습니다" not in _tx,
      "커넥터 get_article: 삭제된 조문은 '없다'가 아니라 삭제됐다고(웹과 같은 안내)")
_e, _tx = _tool("get_article", {"regulation": "여비규정", "article": "99"})
check(_e is True and "제99조가 없습니다" in _tx and "제1조~제29조" in _tx, "없는 조문은 그대로 '없음'과 조문 범위")
_e, _tx = _tool("search_regulations", {"query": "복무규정 세칙 별지3", "limit": 3})
check(not _e and _tx.startswith("※ '복무규정 세칙'을 「복무규정 시행세칙」으로 찾았습니다") and "별지 제3호 서식" in _tx,
      "search: 줄인 이름 + 별지 번호 → 고쳐 찾은 이름을 밝히고 그 서식(C 의 별표·별지 목록 + FG 의 이름 해석)")
_e, _tx = _tool("search_regulations", {"query": "위임전결규칙 별표", "limit": 3})
check(not _e and 'number="전결사항"' in _tx, "search: '규정명 별표'(번호 없이) → 목록, 번호 없는 별표는 넣을 값과 함께")
_e, _tx = _tool("search_regulations", {"query": "여비규정 별표99", "limit": 3})
check(not _e and _tx.startswith("※ 「여비규정」에서 별표 '99'") and "있는 별표: 1, 2" in _tx, "search: 없는 별표 번호는 첫 줄에 알리고 낱말 검색")
_e, _tx = _tool("get_form", {"regulation": "기술평가규정", "number": "6-2"})
_e2, _tx2 = _tool("get_form", {"regulation": "기술평가규정", "number": "제6호의2"})
check(not _e and not _e2 and _tx.split("\n", 1)[0] == _tx2.split("\n", 1)[0], f"get_form: '6-2'·'제6호의2' 같은 서식 ({_tx[:40]})")
_zoom = next((l for l in _html.split("\n") if l.startswith(".ws-pane.ws-zoom,")), "")
_pr = _re40.findall(r"@media print\{(.*?)\n\}", _html, _re40.S)
check(".ws-grid.ws-free .ws-pane.ws-zoom" in _zoom and "position:fixed!important" in _zoom
      and len(_pr) == 1 and ".ws-grid.ws-free .ws-pane.ws-zoom{position:static!important" in _pr[0].replace(",.ws-grid.ws-free .ws-pane.ws-zoom{", ".ws-grid.ws-free .ws-pane.ws-zoom{"),
      "크게 보기: 휴대폰 자유 배치 규칙보다 앞서고(화면 가득), 인쇄에서는 다시 static")
check(len(_pr) == 1 and ".art-gap,.art-unfold,#crossJump{display:none!important;}" in _pr[0] and "function _jumpRfArt(" not in _html,
      "인쇄 규칙은 한 곳: 휴대폰 카드 접기 표시·교차 결과 바로가기도 인쇄에서 숨김(D 의 따로 둔 인쇄 규칙 없음)")
check("tk?{headers:{'X-Upload-Token':tk}}:undefined" in _up_html and "$('bToken').addEventListener('change'" in _up_html,
      "업로드 화면: 토큰을 넣으면 이력 조회에 함께 보내 올린 사람 이름이 보이게(서버는 토큰이 맞을 때만)")

print("45) 통합 검토 2차 고침(server) — 끝말 바꿔 부른 이름·낱말 중간 줄임·가운뎃점 모양, 긴 공백·긴 번호 검색어")
os.environ["MCP_PER_MIN"] = "100000"               # 이 절의 커넥터 호출이 분당 상한에 걸리지 않게(끝에서 되돌림)
# connector-1: 끝말을 바꿔 부른 일반적인 이름이 엉뚱한 규정으로 가던 것(_resolve_reg 4단계)
_swap = ("감사규칙", "보수지침", "직원규칙", "직원지침", "회계지침", "청렴규칙", "종자규정", "안전요령")
check(all(A._resolve_reg(_n)["how"] == "none" for _n in _swap) and all(A._find_reg_original(_n) is None for _n in _swap),
      "'감사규칙'→감사자문위원회 운영규칙, '직원규칙'→직원창업규칙 등 8개 → 고르지 않음(none)")
_e, _t = _tool("get_regulation_outline", {"regulation": "감사규칙"})
check(_e is True and "찾지 못했습니다. 비슷한 이름: 감사규정," in _t and "감사자문위원회 운영규칙으로" not in _t,
      "MCP '감사규칙' → 오류 + 비슷한 이름 첫머리에 감사규정('여비규칙'과 같은 처리)")
check((A._resolve_reg("보수지침")["cands"] or [""])[0] == "보수규정" and (A._resolve_reg("여비지침")["cands"] or [""])[0] == "여비규정",
      "'줄기+다른 끝말' 규정(보수규정·여비규정)을 비슷한 이름 맨 앞에")
_d = c.get("/api/internal/search", query_string={"query": "감사규칙 제1조"}).get_json()
check((_d.get("article_ref") or {}).get("title") != "감사자문위원회 운영규칙"
      and c.get("/api/internal/doc", query_string={"name": "감사규칙"}).status_code == 404,
      "웹 '감사규칙 제1조'·전문 '감사규칙'도 감사자문위원회 운영규칙을 열지 않음")
_keep = {"복무세칙": "복무규정 시행세칙", "인사 세칙": "인사규정 시행세칙", "감사세칙": "감사규정 시행세칙",
         "이사회 규정": "이사회 운영규정", "공용차량 규칙": "공용차량관리규칙", "계약직원 규칙": "계약직원 운영규칙",
         "법인카드 요령": "법인카드 운영요령", "청원경찰 보수지침": "청원경찰 보수등에 관한 지침",
         "치유농업사 자격시험 세칙": "치유농업사 자격시험 규칙 시행세칙"}
_bad = [(_n, (A._resolve_reg(_n)["reg"] or {}).get("title")) for _n, _w in _keep.items()
        if A._resolve_reg(_n)["how"] != "fixed" or A._resolve_reg(_n)["reg"]["title"] != _w]
check(not _bad, f"빠진 말이 '규정·시행·운영·관리'뿐인 이름은 그대로 고쳐 찾음(복무세칙·이사회 규정·공용차량 규칙 …) {_bad}")
_d = c.get("/api/internal/search", query_string={"query": "복무규정 세칙 제13조"}).get_json().get("article_ref") or {}
check(_d.get("typed") == "복무규정 세칙" and _d.get("note") == "'복무규정 세칙'을 「복무규정 시행세칙」으로 찾았습니다.",
      "웹 조문 바로가기도 고쳐 찾았으면 응답에 입력 이름과 알림(상태줄 표시)")
check("d.article_ref.note?'※ '+escHtml(d.article_ref.note)" in open(os.path.join(ROOT, "index.html"), encoding="utf-8").read(),
      "화면 상태줄이 고쳐 찾은 알림을 앞에 붙임")
# connector-2: 한 규정에만 들어 있는 줄인 이름이 낱말 중간에서 시작하면 못 찾던 것(_resolve_reg 3단계)
_mid = {"채용지침": "직원채용지침", "전결규칙": "위임전결규칙", "국외출장 관리규칙": "공무국외출장 관리규칙", "국외출장관리규칙": "공무국외출장 관리규칙",
        "출장관리규칙": "공무국외출장 관리규칙",
        "차량관리규칙": "공용차량관리규칙", "기술이전규칙": "민간기술이전규칙", "퇴직수당 지급규칙": "명예퇴직수당 지급규칙",
        "육종연구단지 운영규칙": "민간육종연구단지 운영규칙", "안전보건위원회 운영규칙": "산업안전보건위원회 운영규칙",
        "용역관리규칙": "위탁용역관리규칙", "창업규칙": "직원창업규칙", "시민감사관의 운영에 관한 규칙": "청렴시민감사관의 운영에 관한 규칙",
        "통제규칙": "내부통제규칙", "공개규칙": "정보공개규칙", "후생규칙": "복리후생규칙", "성과평가규칙": "내부성과평가규칙",
        "평가규정": "기술평가규정", "감사인선임위원회 운영지침": "회계감사인선임위원회 운영지침", "마일리지 관리지침": "청렴마일리지 관리지침",
        "충돌방지제도 운영지침": "이해충돌방지제도 운영지침", "계약직 운영지침": "전문계약직 운영지침",
        "검사기관 업무처리요령": "사료시험검사기관 업무처리요령", "스토킹 예방 및 처리지침": "성희롱·성폭력·괴롭힘·스토킹 예방 및 처리지침",
        "농업기술진흥원 정관": "한국농업기술진흥원 정관", "진흥원 정관": "한국농업기술진흥원 정관", "훈련규칙": "교육훈련규칙",
        "사무처리규칙": "민원사무처리규칙", "식당 운영지침": "후생식당 운영지침", "카드 운영요령": "법인카드 운영요령",
        "추천위원회 운영규정": "임원추천위원회 운영규정", "자문위원회 운영규칙": "감사자문위원회 운영규칙",
        "협의회 운영규칙": "노사협의회 운영규칙", "심의회 운영규칙": "예산집행심의회 운영규칙"}
_bad = [_n for _n, _w in _mid.items() if A._resolve_reg(_n)["how"] != "fixed" or A._resolve_reg(_n)["reg"]["title"] != _w]
check(not _bad, f"낱말 중간부터지만 끝말까지 적은 줄인 이름 {len(_mid)}개 → 그 규정('차량관리규칙'→공용차량관리규칙) {_bad}")
_e, _t = _tool("get_regulation_outline", {"regulation": "차량관리규칙"})
check(not _e and _t.startswith("※ '차량관리규칙'을 「공용차량관리규칙」으로 찾았습니다."), "MCP 는 고쳐 찾았다고 첫 줄에 밝힘")
_r = c.get("/api/internal/doc", query_string={"name": "채용지침"})
_d = c.get("/api/internal/search", query_string={"query": "차량관리규칙 제1조"}).get_json().get("article_ref") or {}
check(_r.status_code == 200 and _r.get_json().get("name") == "직원채용지침"
      and _d.get("title") == "공용차량관리규칙" and _d.get("typed") == "차량관리규칙",
      "웹 전문 '채용지침' → 직원채용지침, '차량관리규칙 제1조' → 공용차량관리규칙 제1조(고쳐 찾은 알림과 함께)")
_r = A._resolve_reg("보안규칙")
check(_r["how"] == "ambiguous" and _r["cands"][:2] == ["정보보안규칙", "보안업무규칙"],
      "줄기로 시작하는 다른 규정도 있으면 고르지 않고 후보 둘('보안규칙' → 정보보안규칙·보안업무규칙)")
check(all(A._resolve_reg(_n)["how"] == "none" for _n in ("출장", "전결", "책규칙")),
      "끝말이 없거나(출장·전결) 줄기가 짧은 조각('책규칙')은 그대로 이름만 알림")
# connector-4: 가운뎃점 'ㆍ'(U+318D)·'․'(U+2024)
_dot = {"직위별ㆍ직무별 청렴행동수칙 운영지침": "직위별·직무별 청렴행동수칙 운영지침", "직위별․직무별 청렴행동수칙 운영지침": "직위별·직무별 청렴행동수칙 운영지침",
        "성희롱ㆍ성폭력ㆍ괴롭힘ㆍ스토킹 예방 및 처리지침": "성희롱·성폭력·괴롭힘·스토킹 예방 및 처리지침"}
check(all(A._resolve_reg(_n)["how"] == "exact" and A._resolve_reg(_n)["reg"]["title"] == _w for _n, _w in _dot.items())
      and A._reg_key("임ㆍ직원") == A._reg_key("임․직원") == A._reg_key("임·직원") == A._reg_key("임・직원"),
      "가운뎃점 'ㆍ'·'․'·'・'·'·' 모양을 가리지 않고 같은 이름")
_e, _t = _tool("get_regulation_outline", {"regulation": "직위별ㆍ직무별 청렴행동수칙 운영지침"})
check(not _e and c.get("/api/internal/doc", query_string={"name": "성희롱ㆍ성폭력ㆍ괴롭힘ㆍ스토킹 예방 및 처리지침"}).status_code == 200,
      "MCP·웹 전문도 'ㆍ' 표기로 열림")
# security-1: 공백이 긴 검색어 하나가 검색을 수십 초 붙잡던 것
import time as _time45  # noqa: E402
_t0 = _time45.time()
_ok = all(c.get("/api/internal/search", query_string={"query": _q}).status_code == 200
          for _q in ("복무규정" + " " * 3000 + "세칙", "가" + " " * 3000 + "x", "여비규정" + " " * 3000 + "별"))
check(_ok and _time45.time() - _t0 < 10, f"공백 3000개 검색어 3개 {_time45.time() - _t0:.1f}s(예전: 하나에 40초 안팎)")
_t0 = _time45.time()
A._INT_ATT_RE.match("여비규정" + " " * 3000 + "별")
check(_time45.time() - _t0 < 0.5, "_INT_ATT_RE 는 규정명 끝 공백을 \\s* 와 나눠 갖지 않음(되돌아가기 없음)")
check([(A._int_att_ref(_q) or (None, None, None))[1:] for _q in
       ("여비규정 [별표 2]", "여비규정의 별표2", "기술평가규정 별지 제6호의2 서식", "여비규정  별표   1")]
      == [("별표", "2"), ("별표", "2"), ("별지", "6의2"), ("별표", "1")], "정규식을 고쳐도 별표·별지 지정 읽기는 그대로")
check(0 < len(c.get("/api/internal/search", query_string={"query": "여비 " * 400}).get_json().get("query", "")) <= getattr(A, "_INT_QUERY_MAX", 300),
      "웹 검색어는 공백을 하나로 줄이고 300자까지만(커넥터와 같은 상한)")
_lim0, A._SEARCH_PER_MIN = getattr(A, "_SEARCH_PER_MIN", 600), 3
_codes = [c.get("/api/internal/search", query_string={"query": "여비"}, headers={"X-Forwarded-For": "203.0.113.45"}).status_code for _ in range(5)]
A._SEARCH_PER_MIN = _lim0
check(_codes[:3] == [200] * 3 and _codes[-1] == 429, f"웹 내규 검색도 IP별 분당 상한(SEARCH_PER_MIN, 기본 600) {_codes}")
# security-2: 4300자리가 넘는 번호
import reg_attach as _ra45  # noqa: E402
def _pn45(q):
    try:
        return _ra45.parse_no(q)
    except ValueError as e:
        return f"ValueError {str(e)[:40]}"
check(_pn45("9" * 5000) == "9" * 5000 and _pn45("005") == "5" and _pn45("6의" + "0" * 5000 + "2") == "6의2",
      "번호 읽기는 자릿수가 많아도 int() 오류 없이(앞의 0 만 뗌)")
_r = c.get("/api/internal/search", query_string={"query": "여비규정 별표" + "9" * 5000})
check(_r.status_code == 200 and "annex_missing" in (_r.get_json() or {}), f"웹 '여비규정 별표9999…' → 500 이 아니라 없는 번호 안내 ({_r.status_code})")
_e, _t = _tool("get_form", {"regulation": "기술평가규정", "number": "6의" + "9" * 5000})
_e2, _t2 = _tool("get_annex", {"regulation": "여비규정", "number": "9" * 5000})
check(_e and "찾지 못했습니다" in _t and "있는 별지 서식 번호" in _t and len(_t) < 400 and _e2 and "있는 별표: 1," in _t2,
      "MCP get_form·get_annex 도 '도구 실행 중 오류' 대신 없는 번호 안내(번호는 줄여 적음)")
os.environ.pop("MCP_PER_MIN", None)

print("46) 통합 검토 2차 고침(ui) — 크게 보기 닫을 때 페이지 위치·좁은 창 머리·크게 보기 인쇄·오류 점검 자기 인용과 오탐")
_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
# buttons-1: 크게 본 창(position:fixed)이 흐름에서 빠져 잘린 페이지 스크롤을 닫을 때(⤡·Esc·최소화·닫기) 되돌림(동작: test_autocomplete 13)
_sz = _html[_html.find("function _wsSyncZoom("):_html.find("// 작업공간 창에서 바로 내규 오류 점검")]
check("if(on && !_wsPanes.some(x=>x.zoom)) _wsZoomY=window.scrollY;" in _html
      and "if(!z && _wsZoomY!=null){" in _sz and "window.scrollTo(window.scrollX, y)" in _sz,
      "크게 보기: 켜기 직전 페이지 위치를 두었다가, 어느 길로 풀려도 _wsSyncZoom 에서 되돌림(휴대폰 ⤡ 뒤 -579px 튐)")
# buttons-2: 창 머리가 한 줄 고정이라 창 폭 450px 이하에서 ⤢·✕가 창 밖으로 잘림 → 넘치면 둘째 줄로
check(".ws-pane-head{display:flex;flex-wrap:wrap;justify-content:flex-end;" in _html
      and ".ws-pane-title{font-weight:600;font-size:14px;color:var(--tx);flex:3 1 0;min-width:4em;" in _html   # 굵기는 디자인 v4(강조 600 한 단계)
      and ".ws-pane-filter{flex:1 1 72px;min-width:64px;max-width:118px;" in _html
      and ".ws-pane-filter{flex:1 1 0;order:2;min-width:56px;width:auto;max-width:none;}" in _html,   # 휴대폰 찾기 칸은 1차 고침(mobile-5)과 합침
      "창 머리: 좁으면 도구를 둘째 줄 오른쪽으로(⤢·✕가 잘리지 않음), 제목은 4글자 폭을 남김, 휴대폰은 찾기+도구 한 줄(화면: Playwright 로 확인)")
# buttons-4: 크게 보기 중 인쇄하면 뒤에 가려진 창까지 나옴 → 크게 본 창만
_pr46 = _re40.findall(r"@media print\{(.*?)\n\}", _html, _re40.S)
check(len(_pr46) == 1 and "body.ws-zoomed .ws-grid>.ws-pane:not(.ws-zoom){display:none!important;}" in _pr46[0],
      "인쇄: 크게 보기 중이면 그 창만(뒤에 가려진 창은 빼고)")
# buttons-3·6: 오류 점검에 규정 이름을 넘김 — 실제 내규 본문으로 자기 인용 미탐·오탐 2건 확인
check("_ruleCheckAnalyze(_wsPlainText(p), p.name)" in _html and "_ruleCheckAnalyze(_intCheckText||'', name)" in _html,
      "오류 점검에 규정 이름을 함께 넘김(자기를 부르는 말 '이 규칙'·'이 세칙'을 이름 끝말로)")
if not _node:
    print("  (node 가 없어 실제 내규 오류 점검 시험은 건너뜀 — CI 에서는 실행)")
else:
    _bodies46 = {m["title"]: A._reg_body_text(m["slug"]) for m in A._load_reg_manifest() if m.get("slug")}

    def _mid_insert(t, line):
        _ad = _re40.search(r"(^|\n)[ \t]*부\s*칙", t)
        _hs = [m.start(2) for m in _re40.finditer(r"(^|\n)[ \t]*(제\s*\d+\s*조\s*[(（])", t[:_ad.start() if _ad else len(t)])]
        _at = t.find("\n", _hs[len(_hs) // 2])
        return t[:_at] + "\n" + line + t[_at:]
    _mut = {"복무규정": _mid_insert(_bodies46["복무규정"], "③ 제1항의 절차는 이 규정 제97조에 따른다."),
            "안전보건관리규칙": _mid_insert(_bodies46["안전보건관리규칙"], "③ 제1항의 절차는 이 규칙 제97조에 따른다."),
            "인사규정 시행세칙": _mid_insert(_bodies46["인사규정 시행세칙"], "③ 제1항의 절차는 본 세칙 제97조에 따른다.")}
    _js46 = r"""
const fs=require('fs'), vm=require('vm');
const html=fs.readFileSync(process.argv[1],'utf8'); const st=html.indexOf('function _ruleCheckAnalyze(');
let i=html.indexOf('{',st), d=0; for(;i<html.length;i++){ if(html[i]==='{') d++; else if(html[i]==='}' && --d===0) break; }
const ctx={}; vm.createContext(ctx); vm.runInContext(html.slice(st,i+1), ctx);
const run=o=>{ const out={}; for(const [n,t] of Object.entries(o)){ ctx.T=t; ctx.N=n;
  out[n]=vm.runInContext('_ruleCheckAnalyze(T,N)',ctx).filter(x=>x.sev!=='info').map(x=>x.cat+'|'+x.msg); } return out; };
const a=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
console.log(JSON.stringify({real:run(a.real), mut:run(a.mut)}));"""
    with _tf40.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as _f:
        json.dump({"real": _bodies46, "mut": _mut}, _f, ensure_ascii=False)
    _o46 = json.loads(_sp40.run([_node, "-e", _js46, os.path.join(ROOT, "index.html"), _f.name],
                                capture_output=True, text=True, timeout=120).stdout or "{}")
    os.unlink(_f.name)
    _real, _mt = _o46.get("real", {}), _o46.get("mut", {})
    check(all(any(x.startswith("끊긴 참조|") and "제97조" in x for x in _mt.get(n, [])) for n in _mut),
          "자기 규정 인용('이 규정'·'이 규칙'·'본 세칙 제97조')이 없는 조문을 가리키면 '끊긴 참조'(예전 0/119)")
    _yb = " ".join(_real.get("여비업무 처리지침", []))
    check(len(_real) >= 100 and not _real.get("이사회 운영규정") and "위 1)" not in _yb and "Ⅳ-2-라" not in _yb,
          f"오탐 2건 없음: 이사회 운영규정 '…법률」제6조제2항의 근로자위원 또는 제26조'·여비업무 처리지침 '위 1)국내 운임'({_yb[:60]})")
    _w46 = sorted(n for n, v in _real.items() if v)
    check(len(_w46) <= 5 and "서울특별시" in _yb,
          f"남은 '주의'는 원문의 실제 문제만(닫히지 않은 괄호·「 빠진 」·없는 제17조) — {len(_w46)}개 규정")

print("43) 통합 검토 고침(server) — 커넥터 부칙 조문·'<삭제 날짜>' 조문·장 제목 뒤 개정 표기·한 호를 나눈 서식·개정문 별표")
import naegyu_chunks as _rc43  # noqa: E402  (앞 40)절이 _rc 이름을 다른 값으로 씀)
def _tool43(name, args):                              # 다른 IP 로(분당 상한 셈이 앞 시험과 섞이지 않게)
    r = c.post("/regs/mcp", data=_json.dumps({"jsonrpc": "2.0", "id": 43, "method": "tools/call", "params": {"name": name, "arguments": args}}),
               content_type="application/json", environ_base={"REMOTE_ADDR": "10.43.0.1"})
    res = (r.get_json(silent=True) or {}).get("result") or {}
    return res.get("isError"), ((res.get("content") or [{}])[0]).get("text", "")
def _q43(q):
    return c.get("/api/internal/search", query_string={"query": q}).get_json()
# articles-1: 커넥터도 '부칙 제1조'를 본칙 제1조(목적)로 바꾸지 않는다(웹 article_missing.addenda 와 같게)
_e43, _t43 = _tool43("get_article", {"regulation": "여비규정", "article": "부칙 제1조"})
_e43b, _t43b = _tool43("get_article", {"regulation": "여비규정", "article": "부칙 1조"})
check(_e43 is True and _e43b is True and "제1조(목적)" not in _t43 + _t43b and "부칙" in _t43 and "offset=" in _t43,
      "커넥터 get_article '부칙 제1조'·'부칙 1조' → 본칙 제1조(목적)가 아니라 부칙 안내(전문 위치)")
_m43 = _re.search(r"offset=(\d+)", _t43)
_off43 = int(_m43.group(1)) if _m43 else 0
_r43 = _tool43("get_regulation", {"regulation": "여비규정", "offset": _off43, "max_chars": 1000})[1]
check(_off43 > 0 and _re.sub(r"\s+", "", _r43.split("\n\n", 1)[-1])[:2] == "부칙", f"안내한 offset({_off43})이 전문의 부칙 머리")
_s43 = _tool43("search_regulations", {"query": "여비규정 부칙 제1조"})[1]
_ids43 = [x["id"] for x in _json.loads(_tool43("search", {"query": "여비규정 부칙 제1조"})[1])["results"]]
check("제1조(목적)" not in _s43 and "부칙" in _s43.split("\n", 1)[0] and _ids43 == ["여비규정"],
      "커넥터 search_regulations·search '여비규정 부칙 제1조' → 본칙 제1조가 1위인 일반 검색 대신 부칙 안내")
check(_tool43("get_article", {"regulation": "여비규정", "article": "제1조"})[1].startswith("「여비규정」 제1조(목적)"), "본칙 '제1조'는 그대로")
# articles-2: '제9조 <삭제 2023.12.14.>' 꼴도 삭제 안내 — 본문(부칙 앞)의 삭제 표기 조문 줄 전부
_am43 = {q: (_q43(q).get("article_missing") or {}) for q in ("임원보수규정 제9조", "직원채용지침 제59조")}
check(all(v.get("deleted") is True for v in _am43.values()) and _am43["임원보수규정 제9조"].get("note") == "<2023.12.14.>"
      and _am43["직원채용지침 제59조"].get("note") == "<2023.10.27.>", f"'제N조 <삭제 날짜>' → 삭제된 조문 안내(날짜) {_am43}")
_miss43 = []
for _m in A._load_reg_manifest():
    _b = A._reg_body_text(_m["slug"]) or ""
    _cut = _re.search(r"\n\s*부\s*칙", _b)
    for _mm in _re.finditer(r"(?:^|\n)[ \t　]*제\s*(\d+)\s*조(?:\s*의\s*(\d+))?\s*(?:[(（][^)）\n]{0,40}[)）]\s*)?[<〈\[〔(＜]?\s*삭\s*제",
                            _b[:_cut.start()] if _cut else _b):
        _lab = f"제{_mm.group(1)}조" + (f"의{_mm.group(2)}" if _mm.group(2) else "")
        _d = _q43(f"{_m['title']} {_lab}")
        if not _d.get("structured") and not (_d.get("article_missing") or {}).get("deleted"):
            _miss43.append(f"{_m['title']} {_lab}")
check(not _miss43, f"본문의 삭제 표기 조문 줄은 모두 조문 카드나 삭제 안내('없습니다'가 아님) {_miss43[:5]}")
check("deleted" not in (_q43("임원보수규정 제99조").get("article_missing") or {}), "없는 조문은 그대로 '없음'")
# articles-3: 다음 장 제목 뒤에 개정 표기가 있어도 앞 조문 끝에서 뗀다 — 전 규정 검사
_trail43 = []
for _m in A._load_reg_manifest():
    _p = os.path.join(ROOT, "regulations", _m["slug"], "index.html")
    if not os.path.exists(_p):
        continue
    for _a in _rc43.split_articles(_rc43.html_to_text(open(_p, encoding="utf-8").read()), _m["title"]):
        if _a["no"] and not _a["addenda"] and _re.search(r"제\s*\d+\s*[장절관편](?:\s(?:(?!다\s*\.)[^\n]){0,80})?$", _a["body"]):
            _trail43.append(f"{_m['title']} {_rc43.art_label(_a['no'])}")
check(not _trail43, f"본문 조문 끝에 다음 장·절 제목 줄('제5장 … [본장신설 …] <개정 …>')이 남지 않음(예전 10개) {_trail43[:5]}")
_e43, _t43 = _tool43("get_article", {"regulation": "계약사무규칙", "article": "23"})
_c43 = (_q43("직원채용지침 제58조").get("structured") or [{}])[0].get("content", "")
check(not _e43 and _t43.rstrip().endswith("기명날인하도록 하여야 한다.") and "제5장" not in _t43
      and _c43.rstrip().endswith("대신할 수 있다.") and "제59조" not in _c43,
      "커넥터·웹 조문 카드: 계약사무규칙 제23조·직원채용지침 제58조 끝에 다음 장 제목·삭제 조문 자리가 붙지 않음")
_e43, _t43 = _tool43("get_article", {"regulation": "소송 및 법률자문 규칙", "article": "31"})
check(not _e43 and _t43.rstrip().endswith("제3장의 관련 조항에 따른다."), "본문 속 '제3장의 … 따른다.'는 제목 줄이 아니라 그대로")
# annex-1: '[별지 제9호 서식1]~[서식5]'로 나뉜 호의 번호('별지9')는 '없음'이 아니라 그 호의 서식 목록
_ok43 = []
for _q, _want in (("감사규정 시행세칙 별지9", [f"9서식{i}" for i in range(1, 6)]), ("감사규정 시행세칙 별지 제9호 서식", [f"9서식{i}" for i in range(1, 6)]),
                  ("감사규정 시행세칙 별지17", [f"17서식{i}" for i in range(1, 4)]), ("감사규정 시행세칙 별지 제17호 서식", [f"17서식{i}" for i in range(1, 4)])):
    _d = _q43(_q)
    _fl = _d.get("form_list") or {}
    _ok43.append(not _d.get("form_missing") and [x["no"] for x in _fl.get("items", [])] == _want and _fl.get("no") == _want[0].split("서식")[0])
check(all(_ok43), f"웹 '감사규정 시행세칙 별지9'·'별지17'(한 호에 서식 여럿) → 그 호의 서식 목록(main 에선 열리던 것이 '없습니다'였음) {_ok43}")
check((_q43("감사규정 시행세칙 별지9서식2").get("form_ref") or {}).get("name") == "변상명령"
      and (_q43("감사규정 시행세칙 별지99").get("form_missing") or {}).get("no") == "99", "'별지9서식2'는 그 서식, 없는 번호는 그대로 '없음'")
_g43 = [_tool43("get_form", {"regulation": "감사규정 시행세칙", "number": _n}) for _n in ("9", "17", "별지 제17호 서식")]
check(all(not e for e, _ in _g43) and 'number="9서식2"' in _g43[0][1] and 'number="17서식3"' in _g43[1][1] and "일상감사의견서" in _g43[2][1],
      "커넥터 get_form '9'·'17'·'별지 제17호 서식' → 오류가 아니라 그 호의 서식 목록과 넣을 number")
_e43, _t43 = _tool43("get_form", {"regulation": "감사규정 시행세칙", "number": "9서식2"})
check(not _e43 and "변상명령" in _t43 and _RA.group(_slug38["감사규정 시행세칙"], "별지", "9서식2") == []
      and _RA.group(_slug38["계약사무규칙"], "별지", "5") == [], "number='9서식2'는 그 서식 하나, 나뉘지 않은 호는 group 없음")
check("원문에서 ${n}개로 나뉘어 있습니다" in _html, "화면: 한 호의 서식 목록 카드 안내(규정 전체 목록 문구와 다르게)")
# annex-3: 부칙 개정문 '[별표1]을 다음과 같이 신설한다' 뒤의 [별표1](이사회 운영규정에 넣는 것)은 이 규정 별표1의 중복이 아님
_ia43 = _RA.attachments(_slug38["임원추천위원회 운영규정"])["별표"]["1"]
_a43 = _q43("임원추천위원회 운영규정 별표1").get("annex_ref") or {}
_e43, _t43 = _tool43("get_annex", {"regulation": "임원추천위원회 운영규정", "number": "1"})
check(not _ia43.get("dups") and _ia43["basis"] == "제19조제1항 관련" and not _a43.get("dups") and _a43.get("basis") == "제19조제1항 관련"
      and not _e43 and "하나 더" not in _t43, "임원추천위원회 운영규정 별표1 — 개정문이 다른 내규에 넣는 [별표1]을 '같은 번호가 하나 더'로 알리지 않음(웹·커넥터)")
check(_RA._amend_target("[별표1]을 다음과 같이 신설한다.") == ("별표", "1") and _RA._amend_target("[별표 1] 직위별 자격요건") is None
      and _RA._amend_target("〔별지 제8호 서식〕을 아래와 같이 신설한다. <별지생략>") == ("별지", "8"), "개정문 줄 판별")

print("44) 통합 검토 고침(ui) — 카드 서식 조각 번호·이름을 서버와 같이, 같은 말 검색의 카드 조문, 좁은 창·조문 접기·목록으로(화면 함수: test_autocomplete 12)")
import re as _re44
import shutil as _sh44
import subprocess as _sp44
import tempfile as _tf44
import reg_attach as _RA44
_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
# cards-1: '보수' 는 같은 말(급여·임금·봉급)로 넓혀 찾는데, 보수규정 제34조(퇴직금)에는 같은 말만 있고 검색어는 없다 —
# 화면이 같은 말 수로 줄 세우면 이런 조문이 제목 일치 조문(제3조·제5조) 앞에 왔다(test_autocomplete 12 가 그 셈을 확인)
_d44 = c.get("/api/internal/search", query_string={"query": "보수"}).get_json()
_bs44 = next((x for x in (_d44.get("structured") or []) if x.get("title") == "보수규정"), {}).get("content", "")
_q34 = _re44.search(r"제34조\(퇴직금\)[^\n]*(?:\n(?!\s*제\d+조)[^\n]*)*", _bs44)
check(len(_d44.get("expand_terms") or []) > 1 and _q34 and "보수" not in _q34.group(0) and _re44.search("임금|급여", _q34.group(0)),
      "cards-1: '보수' 는 같은 말로 넓혀 찾고, 보수규정 제34조(퇴직금)에는 같은 말만 있음(검색어 없음)")
check("function _cardArts(" in _html and _html.count("arts=_cardArts(d, it, q,") == 2
      and "if(!d.article_ref && !terms && !it.via && !arts.total && expT)" in _html,
      "cards-1·7: 카드 조문 고르기 공용(_cardArts) — 내규 결과와 법령 검색의 '관련 내규' 카드, 같은 말은 검색어가 본문 조문에 없을 때만")
# cards-2·3·4·annex-2: 화면 _apxHead·_apxName 을 123개 규정 평문의 별표·별지 머리 줄 전부에 돌려 서버(reg_attach) 번호·이름과 대조
_rows44, _regs44 = [], []
for _m44 in A._load_reg_manifest():
    _body44 = A._reg_body_text(_m44["slug"]) or ""
    _att44 = _RA44.attachments(_m44["slug"])
    _regs44.append({"reg": _m44["title"], "text": _body44,
                    "att": [{"kind": k, "no": no, "title": it.get("title") or ""} for k in ("별표", "별지") for no, it in _att44[k].items()]})
    for _l44 in _body44.split("\n"):
        _t44 = _l44.strip()
        if not _re44.match(r"^\s*[\[〔【［(（<＜❲]?\s*별\s*[표지]", _t44):
            continue
        _h44 = _RA44._parse_head(_t44)
        _rows44.append({"reg": _m44["title"], "line": _t44,
                        "p": None if not _h44 else {"kind": _h44["kind"], "no": _h44["no"], "skip": _h44["skip"], "deleted": _h44["deleted"]}})
_js44 = r'''
import { readFileSync } from "node:fs";
import vm from "node:vm";
const [file, data] = process.argv.slice(2);
const html = readFileSync(file, "utf8");
function extract(name) {
  const start = html.indexOf(`function ${name}(`); if (start < 0) throw new Error(name);
  let i = html.indexOf("{", start), depth = 0;
  for (; i < html.length; i++) { if (html[i] === "{") depth++; else if (html[i] === "}" && --depth === 0) return html.slice(start, i + 1); }
}
const ctx = {}; vm.createContext(ctx);
vm.runInContext(["_apxHead", "_apxName", "_apxStart"].map(extract).join("\n"), ctx);
const { rows, regs } = JSON.parse(readFileSync(data, "utf8"));
const H = { live: 0, same: 0, bad: [], skip: 0, skipBad: [], none: 0, noneBad: [], delBad: [] };
for (const r of rows) {
  const j = ctx._apxHead(r.line), p = r.p;
  if (!p) { H.none++; if (j) H.noneBad.push(r.reg + " | " + r.line.slice(0, 60)); continue; }
  if (p.skip) { H.skip++; if (j) H.skipBad.push(r.reg + " | " + r.line.slice(0, 60)); continue; }
  H.live++;
  if (!j || j.kind !== p.kind || j.no !== p.no) { H.bad.push(`${r.reg} | ${r.line.slice(0, 60)} | 화면 ${j ? j.no : "머리 아님"} · 서버 ${p.no}`); continue; }
  H.same++;
  if (!!j.deleted !== p.deleted) H.delBad.push(r.reg + " | " + r.line.slice(0, 60));
}
const N = { same: 0, diff: 0, junk: [] };
const sq = s => String(s || "").replace(/\s+/g, "").slice(0, 40);
for (const g of regs) {
  const at = ctx._apxStart(g.text); if (at < 0) continue;
  const body = g.text.slice(0, at), titles = new Map(), re = /(?:^|\n)\s*제\s*(\d+)\s*조(?:\s*의\s*(\d+))?\s*[(（]([^)）\n]{1,40})[)）]/g; let m;
  while ((m = re.exec(body))) { const k = m[1] + (m[2] ? "의" + m[2] : ""); if (!titles.has(k)) titles.set(k, m[3].replace(/\s+/g, " ").trim()); }
  const srv = new Map(g.att.map(a => [a.kind + ":" + a.no, a.title])), bl = [], seen = new Set();
  for (const l of g.text.slice(at).split("\n")) { const h = ctx._apxHead(l); if (h || !bl.length) bl.push({ h, lines: [] }); bl[bl.length - 1].lines.push(l); }
  for (const b of bl) {
    if (!b.h || b.h.deleted || !b.h.no) continue;
    const k = b.h.kind + ":" + b.h.no; if (seen.has(k) || !srv.has(k)) continue; seen.add(k);
    const nm = ctx._apxName(b.h, b.lines.slice(1), no => titles.get(no) || "");
    if (sq(nm) === sq(srv.get(k))) { N.same++; continue; }
    N.diff++;
    if (/^(?:전부개정|일부개정|개정|신설|삭제)\s*\d|^[\]］）)〕】❳]|^접수번호\s*[:：]|^구분$/.test(nm)) N.junk.push(`${g.reg} ${k} '${nm}'`);
  }
}
console.log(JSON.stringify({ H, N }));
'''
_node44 = _sh44.which("node")
check(bool(_node44), "node 가 있어야 화면 함수(서식 머리 읽기)를 서버와 대조할 수 있음")
if _node44:
    _dir44 = _tf44.mkdtemp()
    open(os.path.join(_dir44, "heads.mjs"), "w", encoding="utf-8").write(_js44)
    json.dump({"rows": _rows44, "regs": _regs44}, open(os.path.join(_dir44, "data.json"), "w", encoding="utf-8"), ensure_ascii=False)
    _o44 = _sp44.run([_node44, os.path.join(_dir44, "heads.mjs"), os.path.join(ROOT, "index.html"), os.path.join(_dir44, "data.json")],
                     capture_output=True, text=True, timeout=180)
    _r44 = json.loads(_o44.stdout or "{}") if _o44.returncode == 0 else {}
    _H44, _N44 = _r44.get("H") or {}, _r44.get("N") or {}
    check(_H44.get("live", 0) >= 800 and not _H44.get("bad") and not _H44.get("delBad"),
          f"cards-2·annex-2: 살아 있는 별표·별지 머리 {_H44.get('live')}줄 모두 화면 번호 = 서버 번호(6의2·9서식2·❲❳·긴 근거·붙여 쓴 머리), 삭제 판정도 같음 "
          f"{(_H44.get('bad') or [])[:3]}{(_H44.get('delBad') or [])[:2]}{_o44.stderr[-200:] if _o44.returncode else ''}")
    check(_H44.get("skip", 0) >= 30 and not _H44.get("skipBad") and not _H44.get("noneBad"),
          f"cards-3: 부칙 개정문·'[별지1] 생 략' {_H44.get('skip')}줄과 머리 아닌 줄 {_H44.get('none')}줄은 화면도 머리로 보지 않음 {(_H44.get('skipBad') or [])[:3]}{(_H44.get('noneBad') or [])[:3]}")
    _tot44 = (_N44.get("same") or 0) + (_N44.get("diff") or 0)
    check(_tot44 >= 750 and _N44.get("same", 0) >= _tot44 * 0.93 and not _N44.get("junk"),
          f"cards-4: 서식 조각 이름이 서버 이름과 같음 {_N44.get('same')}/{_tot44}(평문·원본 표 구조 차이만 남음), 서버와 다른 이름 중 개정 날짜·괄호·'접수번호:'·칸 머리뿐인 이름 0 {(_N44.get('junk') or [])[:3]}")
# mobile-1·3·4·5: 좁은 창 머리 두 줄, 접기는 720px 이하 화면에서만(넓히면 다 보임), 접기 단추는 조문 밖에서 펼치기/접기, 휴대폰 창 머리 두 줄
check(".ws-pane.ws-narrow .ws-pane-head{flex-wrap:wrap;" in _html and "function _wsNarrowSync(" in _html and "_wsNarrowSync(grid);" in _html
      and ".ws-pane-filter{flex:1 1 72px;min-width:64px;max-width:118px;" in _html and ".ws-pane.ws-narrow .ws-pane-filter{flex:1 1 0;order:2;min-width:48px;width:auto;max-width:none;}" in _html,
      "mobile-1: 나란히 세 창(394px)처럼 좁은 창은 머리 두 줄 — 제목 0px·⤢✕ 잘림 방지, 넓은 창은 찾기 칸이 먼저 줄어듦")
check("@media screen and (max-width:720px){.art-lines:not(.art-open)>.art-l-fold{display:none!important;}}" in _html
      and "@media screen and (min-width:721px){.art-gap,.art-unfold{display:none!important;}}" in _html
      and "@media screen{.art-l-fold" not in _html and "aria-expanded" in _html[_html.index("function _artFoldAll("):_html.index("let _artFoldSeq=0;")],
      "mobile-3·4: 접기는 720px 이하에서만(돌리거나 넓히면 펼침), '조문 전체 보기'↔'조문 접기' 단추(aria-expanded)")
_m720b = _html[_html.index("/* 창 머리: 1줄 = 배지+제목, 2줄 = 찾기+아이콘"):]
_m720b = _m720b[:_m720b.index("@media(max-width:640px)")]
check(".ws-pane-filter{flex:1 1 0;order:2;min-width:56px;width:auto;max-width:none;}" in _m720b and "@media(max-width:380px){" in _m720b,
      "mobile-5: 휴대폰 창 머리는 360·375px 폭에서도 두 줄(찾기 칸 기준 0 — ✕ 가 셋째 줄로 밀리지 않음)")
check('onclick="wsBackToList({restore:true})">목록·검색으로' in _html and "_wsListY=window.scrollY" in _html,
      "mobile-2: '목록·검색으로'는 창을 열기 전 목록 자리로")
_rd44 = c.get("/").get_data(as_text=True)
check("function _cardArts(" in _rd44 and "function _addendaGo(" in _rd44 and "function _wsNarrowSync(" in _rd44, "서버가 내주는 첫 화면에도 반영")

print("47) 전문 창 별표·별지 참조 — 〔별표 N〕·［별지 …］ 인용 링크, 표 안 '별표1의 제1호' 줄은 머리 아님, 목록 = 서버 reg_attach(화면 함수: test_autocomplete 14)")
import shutil as _sh47
import subprocess as _sp47
import tempfile as _tf47
import reg_attach as _RA47
# reader-5: 전문 창(formatRuleText → buildApxIndex·linkifyApxRefs)이 '[ ]' 인용만 링크하고(여비규정 '〔 별표 2〕' 등 0곳),
# 괄호 없는 표 안 줄 '별표1의 제1호 가목'을 별표 머리로 받아 여비규정 목록에 가짜 '별표1' 칩 셋이 뜨고 별표4 가 조각났다.
# 화면 함수를 123개 규정 평문에 그대로 돌려 블록 목록을 서버 attachments·서버 머리 읽기(줄마다 _parse_head)와 대조하고 인용 링크를 센다.
_regs47 = []
for _m47 in A._load_reg_manifest():
    _body47 = A._reg_body_text(_m47["slug"]) or ""
    _att47 = _RA47.attachments(_m47["slug"])
    _live47 = [k + ("" if no.startswith("무번호") else no) for k in ("별표", "별지") for no, it in _att47[k].items() if not it["deleted"]]
    _heads47, _hk47, _intro47, _n47 = [], [], None, 0   # 평문 줄 기준 서버 머리(표 줄·개정문·삭제 머리 빼고, 개정문 바로 뒤 같은 번호도 뺌)
    for _l47 in _body47.split("\n"):
        _t47 = _l47.strip()
        if not _t47:
            continue
        _n47 += 1
        if "|" in _t47:                               # 머리 칸 뒤가 빈 칸·'(앞쪽)'뿐인 표 줄은 머리 줄로(reg_attach._head_row 와 같게)
            _cs47 = [x.strip() for x in _t47.lstrip("|").split("|")]
            if len(_cs47) > 1 and _cs47[0] and _RA47._head_row([{"text": x} for x in _cs47]):
                _t47 = _cs47[0]
            else:
                continue
        _h47 = _RA47._parse_head(_t47)
        if _h47 and not _h47["skip"] and not _h47["deleted"] and not (_intro47 and _n47 - _intro47[2] <= 2 and (_h47["kind"], _h47["no"]) == _intro47[:2]):
            _heads47.append(_h47["kind"] + _h47["no"])
            if _h47["no"] and _t47[:1] in "[〔【［(（<＜❲":
                _hk47.append([_t47[:80], _h47["kind"] + _h47["no"]])
        _tg47 = _RA47._amend_target(_t47)
        if _tg47:
            _intro47 = (*_tg47, _n47)
    # r5v-1·r5v-2: 원본 HTML 의 글 단위(서버 _Parser 블록 = 화면 _frameUnits 의 나눔 — 문단, 표 칸, 첫 행이 한 칸뿐인 표의 그 칸)와
    # 서버 attachments 가 고른 항목(근거). 검색 카드 '서식 보기'(_annexOpen)가 넘기는 라벨도 같이 본다.
    _p47 = _RA47._Parser()
    _p47.feed(open(os.path.join(ROOT, "regulations", _m47["slug"], "index.html"), encoding="utf-8", errors="replace").read())
    _p47.close()
    _units47 = []
    for _b47 in _p47.blocks:
        if _b47["t"] == "p":
            _units47.append([_b47["text"], 0, 0])
            continue
        _one47 = _RA47._head_row(_b47["rows"][0])
        for _ri47, _r47 in enumerate(_b47["rows"]):
            _units47 += [[_c47["text"].replace("<br>", " "), 1, int(_ri47 == 0 and _one47)] for _c47 in _r47]
    _srv47 = {k + no: it["basis"] for k in ("별표", "별지") for no, it in _att47[k].items() if not it["deleted"] and not no.startswith("무번호")}
    _cards47 = [[f"{k}@{it['basis']}" if no.startswith("무번호") else (f"별지제{no}호" if k == "별지" else f"별표{no}"), k + ("" if no.startswith("무번호") else no)]
                for k in ("별표", "별지") for no, it in _att47[k].items() if not it["deleted"]]
    _regs47.append({"reg": _m47["title"], "text": _body47, "live": _live47, "heads": _heads47, "hk": _hk47,
                    "units": _units47, "srv": _srv47, "cards": _cards47})
_js47 = r'''
import { readFileSync } from "node:fs";
import vm from "node:vm";
const [file, data] = process.argv.slice(2);
const html = readFileSync(file, "utf8");
function extract(name) {
  const start = html.indexOf(`function ${name}(`); if (start < 0) throw new Error(name);
  let i = html.indexOf("{", start), depth = 0;
  for (; i < html.length; i++) { if (html[i] === "{") depth++; else if (html[i] === "}" && --depth === 0) return html.slice(start, i + 1); }
}
const ctx = {}; vm.createContext(ctx);
vm.runInContext(["escHtml", "escAttr", "jsStr", "argAttr", "_dedupeLines", "_attLabel", "_apxHead", "_apxName", "_apxRefKey", "_apxLinkHtml", "_apxBest", "_annexPick", "formatRuleText"].map(extract).join("\n")
  + "\nfunction applyXref(h){ return h; } function applyTermTooltip(h){ return h; } var _intAbbrevMap={}; var _apxSeq=0;", ctx);
const regs = JSON.parse(readFileSync(data, "utf8"));
const N = x => String(x || "").replace(/[\s〈〉<>＜＞()（）]/g, "");
const PAIR = { "[": "]", "〔": "〕", "［": "］", "【": "】", "❲": "❳", "(": ")", "（": "）" };
const REF = /([\[〔［【❲(（])(\s*별\s*[표지][^\[\]〔〕［］【】❲❳()（）]{0,24}?)\s*([\]〕］】❳)）])/g;
const El = a => ({ a, getAttribute(n) { return n in this.a ? this.a[n] : null; } });
const strip = s => s.replace(/<[^>]*>/g, "");
const sig = ks => { const num = [...new Set(ks.filter(k => /\d/.test(k)))].sort(); const non = ks.filter(k => /^별[표지]$/.test(k)).sort(); return JSON.stringify([num, non]); };
const R = { regs: 0, blocks: 0, listSame: 0, headsSame: 0, superset: 0, extra: [], bad: [], keyBad: [], keyN: 0,
            refs: 0, linked: 0, nonSq: 0, nonSqLinked: 0, regsNonSq: 0, missed: [], wrongKey: [], textChanged: 0, yeobi: null,
            pickN: 0, pickOk: 0, pickHint: 0, pickBad: [], loose: [], yeobiMu: null, ngLoose: null };
for (const g of regs) {
  R.regs++;
  ctx._apxSeq = 0;
  const out = ctx.formatRuleText(g.text);
  const els = [...out.matchAll(/<div class="rf-appendix" id="(apx-\d+)" data-apx="([^"]*)" data-apx-rank="([^"]*)"(?: data-apx-go="([^"]*)")?/g)]
    .map(m => El({ id: m[1], "data-apx": m[2], "data-apx-rank": m[3], "data-apx-go": m[4] || null }));
  R.blocks += els.length;
  const chosen = ctx._apxBest(els), keys = chosen.map(e => e.a["data-apx"]).filter(k => k !== "서식");
  if (sig(keys) === sig(g.live)) R.listSame++;
  if (sig(keys) === sig(g.heads)) R.headsSame++; else R.bad.push(`${g.reg} 화면 ${sig(keys)} · 서버 머리 ${sig(g.heads)}`.slice(0, 200));
  const ks = new Set(keys), liveNum = g.live.filter(k => /\d/.test(k));
  if (liveNum.every(k => ks.has(k)) && keys.filter(k => !/\d/.test(k)).length === g.live.filter(k => !/\d/.test(k)).length) R.superset++;
  else (R.supBad = R.supBad || []).push(`${g.reg}: 화면 ${JSON.stringify(keys)} · 서버 ${JSON.stringify(g.live)}`.slice(0, 300));
  const ex = [...new Set(keys.filter(k => /\d/.test(k) && !g.live.includes(k)))]; if (ex.length) R.extra.push(`${g.reg}: ${ex.join(",")}`);
  for (const [line, k] of g.hk) {   // 머리 블록 키 = 인용 키(같은 꼴)
    R.keyN++;
    const inner = (/^\s*[\[〔【［(（<＜❲]\s*([^\]〕】］)）>＞❳]*)/.exec(line) || [])[1] || "";
    if (ctx._apxRefKey(inner) !== k) R.keyBad.push(`${g.reg} | ${line.slice(0, 40)} | ${ctx._apxRefKey(inner)} ≠ ${k}`);
  }
  const map = {}, non = {};
  chosen.forEach(e => { const k = e.a["data-apx"]; if (!/^별[표지]/.test(k)) return; if (!/\d/.test(k)) non[k] = (non[k] || 0) + 1; if (!map[k]) map[k] = { id: e.a.id, go: e.a["data-apx-go"] || k }; });
  Object.keys(non).forEach(k => { if (non[k] > 1) delete map[k]; });
  let regNonSq = 0, regLinked = 0;
  for (const m of out.matchAll(/<div class="(?:rf-p|rf-hang|rf-num|rf-ho|rf-art|rf-bul|rf-dash|rf-note|rf-label)">([\s\S]*?)<\/div>/g)) {
    const h = m[1], lh = ctx._apxLinkHtml(h, map);
    if (strip(lh) !== strip(h)) R.textChanged++;
    const spans = [...lh.matchAll(/<span class="apx-ref"[^>]*onclick="openAnnexOriginal\('([^']*)','([^']*)'\)">([^<]*)<\/span>/g)];
    R.linked += spans.length; regLinked += spans.length;
    for (const s of spans) {
      const inner = s[3].replace(/^[\[〔［【❲(（]/, "").replace(/[\]〕］】❳)）]$/, "");
      const k = ctx._apxRefKey(inner);
      if (!map[k] || map[k].id !== s[2]) R.wrongKey.push(`${g.reg} ${s[3]} → ${s[1]}/${s[2]}`);
      if (s[3][0] !== "[") { R.nonSqLinked++; regNonSq++; }
    }
    const t = strip(h), L = spans.map(s => s[3]); let r; REF.lastIndex = 0;
    while ((r = REF.exec(t))) {
      if (PAIR[r[1]] !== r[3]) continue;
      R.refs++; if (r[1] !== "[") R.nonSq++;
      if (L.length && L[0] === r[0]) { L.shift(); continue; }
      const k = ctx._apxRefKey(r[2]), tail = r[2].replace(/^\s*별\s*[표지]\s*(?:제\s*)?(?:\d+(?:\s*[-의]\s*\d+)?)?\s*(?:호)?(?:\s*의\s*\d+)?\s*(?:서\s*식(?:\s*\d{1,2}(?!\d))?)?/, "");
      // 이 문서에 그 번호 블록이 있는데 안 걸린 인용 — 「다른 규정」 뒤·괄호 안 뒷글이 긴 것만 허용
      if (map[k] && /\d/.test(k) && !/[」』]\s*$/.test(t.slice(0, r.index)) && tail.trim().length <= 12) R.missed.push(`${g.reg} ${r[0]}`);
    }
  }
  if (regNonSq) R.regsNonSq++;
  if (g.reg === "여비규정") R.yeobi = { keys, linked: regLinked };
  // 원본 서식 보기(칩·블록 단추·본문 링크 = 블록의 data-apx-go, 검색 카드 = _annexOpen 라벨)가 원본에서 고르는 머리 = 서버가 고른 그 항목
  const units = g.units.map(([t, c, f]) => ({ t, cell: !!c, first: !!f }));
  const labs = new Map();
  chosen.forEach(e => { const k = e.a["data-apx"]; if (/^별[표지]/.test(k)) labs.set(e.a["data-apx-go"] || k, k); });
  g.cards.forEach(([l, k]) => labs.set(l, k));
  for (const [l, k] of labs) {
    R.pickN++;
    const i = ctx._annexPick(units, l), h = i >= 0 ? ctx._apxHead(units[i].t, true) : null, nk = x => x.replace(/-/g, "의");
    const at = l.indexOf("@"), hint = at < 0 ? "" : l.slice(at + 1), want = /\d/.test(k) && k in g.srv ? g.srv[k] : hint;
    if (!h || h.skip || nk(h.kind + h.no) !== nk(k)) R.pickBad.push(`${g.reg} ${l} → ${i >= 0 ? units[i].t.slice(0, 60) : "못 찾음"}`);
    else if (want && N(h.basis) !== N(want) && !N(units[i].t).includes(N(want))) R.pickBad.push(`${g.reg} ${l} → 근거 '${h.basis}' ≠ 서버 '${want}' (${units[i].t.slice(0, 50)})`);
    else { R.pickOk++; if (hint) R.pickHint++; }
  }
  for (const m of out.matchAll(/<div class="rf-appendix rf-apx-loose"[^>]*>([\s\S]*?)<\/details><\/div>/g)) {
    if (/data-apx=/.test(m[0])) R.pickBad.push(`${g.reg} 접은 블록에 data-apx`);
    R.loose.push(`${g.reg}: ${(/<span class="rf-apx-tag">([^<]*)</.exec(m[1]) || [])[1]}`);
    if (g.reg === "내규관리규칙") R.ngLoose = { del: /별지 제10호 서식/.test(m[1]), table: m[1].includes("내부규정 제명 개정 일람표"), after: strip(out.slice(out.indexOf(m[0]) + m[0].length)).length };
  }
  if (g.reg === "여비업무 처리지침") {
    const at = out.indexOf('data-apx="별지"'), blk = at < 0 ? "" : out.slice(at, out.indexOf("</details></div>", at));
    R.yeobiMu = { blk: blk.length, form: blk.includes("항공마일리지 신고서"), ref: /참고자료|국외여비 할인정액|교육훈련여비지급기준/.test(blk),
                  body: ["⌜참고자료Ⅱ⌟", "국외여비 할인정액 지급 기준", "⌜참고자료Ⅲ⌟ 교육훈련여비지급기준", "실제 소요 비용이 발생하지 않는 항목"].every(s => out.slice(at).includes(s) && !blk.includes(s)) };
  }
}
console.log(JSON.stringify(R));
'''
_node47 = _sh47.which("node")
check(bool(_node47), "node 가 있어야 화면 함수(전문 창 별표·별지)를 서버와 대조할 수 있음")
if _node47:
    _dir47 = _tf47.mkdtemp()
    open(os.path.join(_dir47, "apx.mjs"), "w", encoding="utf-8").write(_js47)
    json.dump(_regs47, open(os.path.join(_dir47, "data.json"), "w", encoding="utf-8"), ensure_ascii=False)
    _o47 = _sp47.run([_node47, os.path.join(_dir47, "apx.mjs"), os.path.join(ROOT, "index.html"), os.path.join(_dir47, "data.json")],
                     capture_output=True, text=True, timeout=300)
    _R47 = json.loads(_o47.stdout or "{}") if _o47.returncode == 0 else {}
    _live47n = sum(len(g["live"]) for g in _regs47)
    check(_R47.get("regs") == len(_regs47) and _R47.get("headsSame") == len(_regs47) and _R47.get("superset") == len(_regs47),
          f"'별표·별지 목록'이 서버 머리 읽기와 {_R47.get('headsSame')}/{len(_regs47)} 같고, 서버 attachments 살아 있는 {_live47n}개를 모두 담음 "
          f"{_R47.get('superset')}/{len(_regs47)} {(_R47.get('bad') or [])[:2]}{(_R47.get('supBad') or [])[:2]}{_o47.stderr[-300:] if _o47.returncode else ''}")
    check(_R47.get("listSame", 0) == len(_regs47) and not _R47.get("extra"),
          f"목록 = 서버 attachments {_R47.get('listSame')}/{len(_regs47)} — 머리가 여러 칸 표 첫 줄('[별지 제1호 서식] | (앞쪽)')에 있는 별지도 서버가 읽음 {(_R47.get('extra') or [])[:6]}")
    check(_R47.get("keyN", 0) >= 700 and not _R47.get("keyBad"),
          f"괄호 머리 {_R47.get('keyN')}줄 모두 블록 키(_apxHead) = 인용 키(_apxRefKey) — '별지6의2'·'별지9서식2'·'별표2의2' {(_R47.get('keyBad') or [])[:3]}")
    check(_R47.get("linked", 0) >= 950 and _R47.get("nonSqLinked", 0) >= 300 and _R47.get("regsNonSq", 0) >= 35 and not _R47.get("missed") and not _R47.get("wrongKey"),
          f"본문 인용 {_R47.get('refs')}곳 중 {_R47.get('linked')}곳 링크('[' 아닌 괄호 {_R47.get('nonSq')}곳 중 {_R47.get('nonSqLinked')}곳·{_R47.get('regsNonSq')}개 규정), "
          f"이 문서에 있는 번호인데 빠진 링크 0·엉뚱한 블록 0 {(_R47.get('missed') or [])[:3]}{(_R47.get('wrongKey') or [])[:3]}")
    _y47 = _R47.get("yeobi") or {}
    check(_y47.get("keys") == ["별표1", "별표2", "별표3", "별표4", "별표5", "별표6", "별표7"] and _y47.get("linked", 0) >= 12 and _R47.get("textChanged") == 0,
          f"여비규정: 목록 별표1~7(가짜 '별표1 · 의 제1호 가목' 칩 없음), 본문 〔 별표 N 〕 {_y47.get('linked')}곳 링크, 링크는 글을 바꾸지 않음 {_y47}")
    # r5v-1·r5v-2: 원본에서 고르는 머리(_annexPick) — 부칙 개정문 줄('〔별표 2〕… 일부를 아래와 같이 한다')·다른 표 칸 인용이 아니라 서버가 고른 그 머리,
    # 개정 표기로 80자를 넘는 번호 없는 별표 머리(재무회계규정 시행세칙·직제규정)도
    check(_R47.get("pickN", 0) >= 1500 and _R47.get("pickHint", 0) >= 500 and not _R47.get("pickBad"),
          f"원본 서식 보기 라벨 {_R47.get('pickN')}개(근거 붙은 {_R47.get('pickHint')}개) 모두 서버가 고른 머리(종류·번호·근거)로 {(_R47.get('pickBad') or [])[:4]}")
    _ym47, _ng47 = _R47.get("yeobiMu") or {}, _R47.get("ngLoose") or {}
    check(_ym47.get("form") and not _ym47.get("ref") and _ym47.get("body") and _ym47.get("blk", 99999) < 1500,
          f"r5v-3: 여비업무 처리지침 '(별지서식)' 항공마일리지 신고서 블록은 '⌜참고자료Ⅰ⌟' 앞에서 끝나고, 참고자료Ⅱ·Ⅲ(할인정액·교육훈련여비 기준·비고)는 본문 {_ym47}")
    check(sorted(_R47.get("loose") or []) == ["내규관리규칙: 별지 제10호 서식", "농업실용화기술R＆D지원 관리지침: 별표 및 별지 서식"]
          and _ng47.get("del") and _ng47.get("table") and _ng47.get("after", 9999) < 200,
          f"r5-reg-3: 삭제된 별지 머리 뒤 〈붙임＃〉 일람표(내규관리규칙)·'별표 및 별지 서식' 뒤 별첨 목차는 접은 블록(목록·링크 밖) — 본문에 표 조각이 쏟아지지 않음 {_R47.get('loose')} {_ng47}")
_h47 = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
_f47 = _h47[_h47.index("function formatRuleText("):_h47.index("function formatRuleText(") + 30000]
check("isApxHeader" not in _h47 and "_apxHead(t,true)" in _f47 and "_apxHead(s,true)" in _f47 and "_apxName(h, opt.after||cells, artTitle)" in _f47,
      "전문 창 머리 판정은 검색 카드와 같은 _apxHead(옛 isApxHeader 없음), 블록 이름은 _apxName")
_rd47 = c.get("/").get_data(as_text=True)
check("function _apxLinkHtml(" in _rd47 and "function _apxRefKey(" in _rd47 and "function _apxBest(" in _rd47, "서버가 내주는 첫 화면에도 반영")


print("48) 띄어 쓴 검색어 — 붙여 쓴 말이 규정명·용어 사전 개념·흔한 규정 낱말이면 그 말로도 찾아 앞에")
_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
def _s48(q):
    return c.get("/api/internal/search", query_string={"query": q}).get_json()
_d = _s48("복지 포인트")
check(_d.get("compact") == "복지포인트" and (_d.get("structured") or [{}])[0].get("title") == "복리후생규칙" and not _d.get("terms"),
      f"'복지 포인트' → '복지포인트'로 찾아 복리후생규칙이 맨 앞(예전 4위) {[x.get('title') for x in (_d.get('structured') or [])[:3]]}")
_d1, _d2 = _s48("시간외 근무"), _s48("시간외근무")
_t1 = [x.get("title") for x in (_d1.get("structured") or [])]
_t2 = [x.get("title") for x in (_d2.get("structured") or [])]
check(_d1.get("compact") == "시간외근무" and _t1[:len(_t2)] == _t2, "'시간외 근무' 결과 앞부분 = '시간외근무' 결과(원래 결과 중 없는 규정은 뒤에)")
_d = _s48("여비 규정")
check(_d.get("compact") == "여비규정" and "여비규정" in [x.get("title") for x in (_d.get("structured") or [])], "'여비 규정' → 여비규정 카드(예전엔 결과에 없었음)")
_d = _s48("징계 종류")
check(not _d.get("compact"), "'징계 종류'(붙인 말이 2개 규정에만) → 예전처럼 낱말로 나눠 찾기")
check(not _s48("출장 숙박비 한도").get("compact") and not _s48("여비").get("compact"), "네 낱말 이상·띄어쓰기 없는 검색어는 그대로")
_bad = c.get("/api/internal/search", query_string={"query": "<img src=x> 규정"}).get_json()
check(_bad.get("compact") in (None, ""), "기호가 섞인 검색어는 붙여 찾지 않음")
check("if(d && typeof d.compact==='string' && d.compact.length>=2) q=d.compact;" in _html, "화면: 붙여 찾은 말(compact)로 카드 조문을 고르고 정렬")


print("49) 별지 머리가 여러 칸 표 첫 행에 있는 서식 — 서버 reg_attach 도 읽음(노사협의회 운영규칙·문서규칙 등 6개 규정)")
import reg_attach as _RA49
check(_RA49._head_row([{"text": "[별지 제1호 서식]"}, {"text": "(앞쪽)"}]) and _RA49._head_row([{"text": "x"}, {"text": ""}, {"text": " "}])
      and not _RA49._head_row([{"text": "[별지 제1호 서식]"}, {"text": "신청인"}]), "첫 행: 머리 칸 뒤가 빈 칸·'(앞쪽)'뿐일 때만 머리 후보")
_man49 = {m["title"]: m["slug"] for m in A._load_reg_manifest()}
_want49 = {"노사협의회 운영규칙": ["1"], "문서규칙": ["3", "5", "6", "8", "9"], "종자산업진흥센터 시험분석 의뢰 및 처리규칙": ["1"],
           "부패행위 처리 및 신고자 보호 등에 관한 지침": ["7"], "승강기 운행관리지침": ["4"], "공익신고 처리 및 신고자보호 등에 관한 지침": ["10"]}
_miss49 = [f"{t} 별지{n}" for t, ns in _want49.items() for n in ns if n not in _RA49.attachments(_man49[t])["별지"]]
check(not _miss49, f"6개 규정 별지 10개를 서버가 읽음 {_miss49}")
_jj49 = _RA49.attachments(_man49["직원채용지침"])["별지"]
check(any(it["title"].startswith("임용등록 취소") for k, it in _jj49.items() if k.startswith("무번호")) and len(_jj49["17"]["text"]) < 5500,
      "직원채용지침 '＜별지＞ 임용등록 취소 및 임용포기서'(번호 없는 별지)도 따로 — 앞 별지17에 붙지 않음")
_e49, _t49 = _tool38("get_form", {"regulation": "문서규칙", "number": "5"})
check(not _e49 and "관인대장" in _t49, f"커넥터 get_form 문서규칙 별지5 → 관인대장 ({_t49[:50]})")
_d49 = c.get("/api/internal/search", query_string={"query": "승강기 운행관리지침 별지4"}).get_json()
check(_d49.get("form_ref") and not _d49.get("form_missing"), "웹 '승강기 운행관리지침 별지4' → 서식 카드(예전 '없습니다')")


print("50) Claude에서 쓰기 안내 — ChatGPT 연결 절")
_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
_g50 = _html[_html.find('<details class="mcp-how mcp-gpt"'):]
_g50 = _g50[:_g50.find("</details>")]
check(_g50 and "ChatGPT에서 쓰기" in _g50 and "개발자 모드" in _g50 and "MCP 서버 URL" in _g50 and "No authentication" in _g50
      and 'href="https://chatgpt.com/#settings/Connectors"' in _g50 and 'rel="noopener"' in _g50,
      "안내 창: ChatGPT에서 쓰기(개발자 모드 → 만들기 → 주소·인증 없음 → 대화에서 켜기)와 설정 바로가기")
check("다른 AI에서 쓰기 (VS Code · Cursor · Claude Code · Gemini CLI)" in _html and _html.find('<details class="mcp-how mcp-gpt"') < _html.find('<details class="mcp-how mcp-other"'),
      "ChatGPT 는 접어 둔 '다른 AI' 목록이 아니라 Claude 다음 절로")


print("51) 화면 배치 — 검색 결과를 볼 때 랭킹 접기, 휴대폰 '작업공간' 단추는 아래 탭 위로")
_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
_cr51 = _html[_html.find("function clearResults("):][:400]
check("document.body.classList.toggle('is-searching', !!forSearch);" in _cr51
      and "body.is-searching .search-row.has-rank > .rk-side{display:none!important;}" in _html
      and "body.is-searching .search-row.has-rank{display:block!important;}" in _html,
      "검색 결과 화면에서는 오른쪽 랭킹을 접어 검색 카드가 늘어나지 않게(PC 첫 결과 Y 840→690, 화면: Playwright 로 확인), 첫 화면에서는 그대로")
check("@media(max-width:640px){ .ws-float{bottom:calc(72px + env(safe-area-inset-bottom, 0px));right:14px;} }" in _html
      and "color:var(--mu);font-size:11px;font-weight:600;" in _html,
      "휴대폰: '작업공간' 단추가 아래 탭 막대(60px) 위로(예전엔 '화면' 탭을 가림), 탭 글자 9px→11px")


print("52) 휴대폰 결과 칩 누르기 크기·조문 칩 대비")
_html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
check(".reg-artidx-chip,.onto-chip,.rf-chip,.nm-chip,.rs-top-chip,.reg-arts-more,.reg-tb-csv,.reg-tb-sort,.reg-card .abtn{min-height:36px;box-sizing:border-box;}" in _html,
      "휴대폰(≤640px): 결과의 조문·용어·분류 칩, 정렬·CSV·더 보기·카드 단추 높이 36px 이상(예전 20~29px, 화면: Playwright 로 확인)")
check(".reg-artidx-chip{font-size:12px;font-weight:600;color:var(--gp);background:var(--gl);" in _html,   # 글자 크기는 디자인 v4 단계(11.5→12)
      "조문 번호 칩 글자는 진한 파랑(--gp) — 대비 4.04 → 6.65(기준 4.5)")

# ── 53. 원문 띄어쓰기: HWP→HTML 의 글자 조각 <span> 경계에 빈칸을 넣지 않는다('농진 원'·'지 급한다' 방지) ──
print("\n53) 원문 띄어쓰기 — 인라인 태그 경계에 빈칸 넣지 않기")
import naegyu_chunks as _rc53
_h53 = '<p><span class="a">이 규정은 한국농업기술진흥원(이하 </span><span class="b">“</span><span>농진원</span><span>”</span><span>이라 한다)</span></p><p><span>여비의 계산</span><span>을 구분하여 지</span><span>급한다.</span></p><table><tr><td>구 분</td><td>금액</td></tr></table>'
_t53 = _rc53.html_to_text(_h53)
check("“농진원”" in _t53 and "계산을" in _t53 and "지급한다." in _t53 and "농진 원" not in _t53, f"조각 span 이 이어 붙음: {_t53[:80]!r}")
check("구 분 금액" in _t53 or ("구 분" in _t53 and "금액" in _t53 and "구 분금액" not in _t53), "표 칸(td) 경계는 그대로 띄움")
_y53 = _rc53.html_to_text(open(os.path.join(ROOT, "regulations", "여비규정", "index.html"), encoding="utf-8").read())
check(all(w not in _y53 for w in ("농진 원", "지 급한다", "계산 을", "목적 지", "방법 에")) and "농진원" in _y53,
      "여비규정 본문: '농진 원'·'지 급한다'·'계산 을'·'목적 지'·'방법 에' 없음")
_up53 = A._convert_upload("t.html", _h53.encode("utf-8"), "t", {})
check("농진원" in _up53["text"] and "계산을" in _up53["text"], "HTML 업로드 본문 추출도 같은 규칙")

# ── 내규 에이전트(/agent/api/…) — 같은 배포에 실린 규정 제·개정 에이전트 ──
import naegyu_bridge as _AB  # noqa: E402
check(_AB.status()["loaded"] and _AB.status()["error"] is None, "에이전트를 불러옴")
_r = c.get("/agent/api/law/go", query_string={"name": "민법", "art": "제3조"}, environ_base={"REMOTE_ADDR": "10.9.13.3"})
check(_r.status_code == 302 and "law.go.kr/" in _r.headers.get("Location", ""), "에이전트 법령 바로가기(/agent/api/law/go)는 법제처로 보냄")
check(sys.modules["naegyu_server"] is A and sys.modules["api_server"] is not A
      and getattr(sys.modules.get("naegyu_mcp"), "__file__", "").endswith("naegyu_mcp.py")
      and os.path.isdir(os.path.dirname(getattr(sys.modules.get("mcp_server"), "__file__", "") or "/x/y")),
      "내규똑똑(naegyu_*)과 에이전트(api_server·mcp_server 패키지)가 이름이 겹치지 않게 함께 뜸")
for _u, _who in (("/mcp", "reg-agent"), ("/regs/mcp", "-regulations")):
    _r = c.post(_u, data=_json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26",
                "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}), content_type="application/json",
                headers={"Accept": "application/json, text/event-stream"}, environ_base={"REMOTE_ADDR": "10.9.13.9"})
    check(_r.status_code == 200 and _who in ((_r.get_json() or {}).get("result") or {}).get("serverInfo", {}).get("name", ""),
          f"{_u} → {'에이전트 MCP(이미 등록한 커넥터 주소 그대로)' if _u == '/mcp' else '내규 검색 MCP'}")
_h = c.get("/").get_data(as_text=True)
check("{{" not in _h and "window.__ORG__=" in _h and A.ORG["name"] in _h, "첫 화면: 기관 이름을 기관 설정(org_config.json)에서 채움")
_r = c.get("/agent/api/regagent/catalog")
check(_r.status_code == 200 and _r.get_json()["count"] == len(json.load(open(os.path.join(ROOT, "regulations_manifest.json"), encoding="utf-8"))),
      "에이전트가 내규똑똑 내규 데이터를 함께 씀(같은 건수)")
_r = c.post("/agent/api/regagent/plan", json={"request": "여비규정 제15조의 일비를 3만원으로 올려줘"})
_pj = _r.get_json() or {}
check(_r.status_code == 200 and _pj.get("success") is not False, f"에이전트 계획(AI 없이 규칙 기반) {_r.status_code}")
for _u in ("/agent/api/regs/upload/status", "/agent/api/regs/upload", "/agent/api/internal/list", "/agent/api/../api/ping", "/agent/api/regagent/../../x"):
    _r = c.get(_u)
    check(_r.status_code == 404, f"에이전트의 열지 않은 주소는 404: {_u} → {_r.status_code}")
check(c.post("/agent/api/regs/upload", data={}).status_code == 404, "에이전트 쪽 업로드는 막힘(업로드는 /upload 한 곳)")
check(c.get("/api/law/related?name=x").status_code != 404 and c.get("/agent/api/ping").get_json().get("ok") is True,
      "내규똑똑 /api/* 는 그대로, 에이전트는 /agent/api/* 로 따로")
for _p in ("/agent", "/law"):
    _r = c.get(_p)
    check(_r.status_code == 200 and b'id="modeSwitch"' in _r.data, f"{_p} 화면 주소 → index.html")
check(all(x in _html for x in ('id="msInternal"', 'id="msAgent"', 'id="msLaw"', 'role="tablist"')), "기능 토글 세 칸(내규 조회·내규 에이전트·법령 조회)")
# 내규 목록은 상단 배지 한 곳(단계별·체계도 두 보기) — 검색창 아래 ‘체계도’·따로 뜨던 체계도 창은 없앰
check(_html.count('onclick="openInternalTree()"')==1 and 'id="listBadge"' in _html and 'id="listBadgeN"' in _html
      and 'id="stoolHier"' not in _html and "_wpModal('hierModal'" not in _html
      and 'id="itViewList"' in _html and 'id="itViewHier"' in _html,
      "내규 목록 진입점은 상단 배지 하나(단계별·체계도 보기 전환)")
_lb_css = re.findall(r"\.list-badge[^{]*\{([^}]*)\}", _html)
check(_lb_css and not any(re.search(r"border-left|inset", c) for c in _lb_css), "목록 배지 강조는 옅은 바탕·전체 테두리·건수 칩(왼쪽 색띠 없음)")
# 내규 조회 도구: 자문·용어·조직은 내규 조회 쪽, 에이전트 메뉴에서는 뺌(raHostNav)
check(all(f"openLookupTool('{k}'" in _html for k in ("advise", "terms", "org"))
      and "const _RA_LOOKUP=['advise','terms','org'];" in _html and "window.raHostNav=function" in _html,
      "내규 자문·용어 사전·조직·권한은 내규 조회 도구(에이전트 메뉴에서 뺌)")
_aj2 = open(os.path.join(ROOT, "assets", "agent", "reg_agent.js"), encoding="utf-8").read()
check("function raNavGroups()" in _aj2 and "window.raHostNav" in _aj2, "에이전트가 호스트 메뉴 훅(raHostNav)을 앎 — 동기화 판 확인")
_ac = open(os.path.join(ROOT, "assets", "agent", "reg_agent.css"), encoding="utf-8").read()
_bad = [ln for ln in _ac.splitlines() if re.match(r"^\s*[^@/\s}][^{]*\{", ln) and not all(".ra-scope" in x for x in ln.split("{")[0].split(","))]
check(not _bad, f"에이전트 CSS 는 모두 .ra-scope 안에 갇힘 {_bad[:2]}")

# ── 디자인 규칙: 왼쪽 색띠 금지(굵은 왼쪽 테두리·왼쪽 inset 그림자·왼쪽 테두리 색) — 단계 연결선(.ra-steps)만 예외 ──
def _left_stripes(css):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    bad = re.compile(r"border-left\s*:\s*(?:(\d+(?:\.\d+)?)px|var\(--rule-bar\))\s+solid|border-left-color\s*:|"
                     r"border-inline-start\s*:\s*\d|box-shadow\s*:[^;}]*inset\s+[1-9]\d*px\s+0(?:px)?\s+0(?:px)?\s")
    out = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        sel = " ".join(sel.split())
        for m in bad.finditer(body):
            if (m.group(1) is not None and float(m.group(1)) < 2) or ".ra-steps li" in sel:
                continue
            out.append(f"{sel} {{ {m.group(0)} }}")
    return out
_css_all = "".join(re.findall(r"<style>(.*?)</style>", _html, re.S)) + open(os.path.join(ROOT, "assets", "agent", "reg_agent.css"), encoding="utf-8").read()
_ls = _left_stripes(_css_all)
check(not _ls and not re.search(r"border-left\s*:\s*[2-9]px", _html), f"왼쪽 색띠 없음(디자인 규칙) {_ls[:3]}")

print("60) 코드 점검(MCP) — 이상한 입력에도 500 없이 JSON-RPC 오류로, 묶음 호출도 상한에 셈, 별표 가지 번호")
def _raw(body, ip="198.51.100.60"):                # 앞 구간들이 쓴 분당 상한과 섞이지 않게 따로 된 접속 주소로
    r = c.post("/regs/mcp", data=body, content_type="application/json", environ_base={"REMOTE_ADDR": ip})
    return r.status_code, r.get_data(as_text=True)
def _mcp60(body):
    st, b = _raw(_json.dumps(body, ensure_ascii=False))
    return st, (_json.loads(b) if b.strip() else None)
def _tool60(name, args):
    st, d = _mcp60({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})
    res = (d or {}).get("result") or {}
    return res.get("isError"), ((res.get("content") or [{}])[0]).get("text", "")
_s, _b = _raw('{"jsonrpc":"2.0","id":"\\ud800","method":"ping"}')
check(_s == 200 and _b.startswith("{"), f"짝 없는 서로게이트 id → 500 대신 JSON({_s})")
_s, _b = _raw("[" * 100000 + "]" * 100000)
check(_s == 400 and "-32700" in _b, f"아주 깊은 중첩 JSON → -32700({_s})")
_s, _b = _raw('{"x":"' + "a" * (1024 * 1024 + 10) + '"}')
check(_s == 413, f"1MB 넘는 MCP 요청 → 413({_s})")
_s, _b = _raw('{"jsonrpc":"2.0","id":NaN,"method":"ping"}')
check(_s == 400 and "-32700" in _b, f"NaN·Infinity 는 JSON 이 아님 → -32700({_s})")
_s, _b = _raw('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"list_regulations","arguments":{"limit":1e400}}}')
check(_s == 200 and '"isError": false' in _b.replace('"isError":false', '"isError": false'), "limit 1e400 → 기본값으로(일반 오류 아님)")
_s, _d = _mcp60({"jsonrpc": "2.0", "id": 1})
check(_s == 200 and (_d or {}).get("error", {}).get("code") == -32600, "method 도 result 도 없는 메시지 → -32600(202 로 삼키지 않음)")
check(_mcp60({"jsonrpc": "2.0", "id": [1, 2], "method": "ping"})[1]["error"]["code"] == -32600, "id 가 배열이면 -32600")
check(_mcp60({"jsonrpc": "2.0", "id": 1, "result": {}})[0] == 202, "클라이언트가 보낸 응답(result)은 그대로 받기만(202)")
_e, _t = _tool60("get_article", {"regulation": "여비규정", "article": "9" * 5000})
check(_e and len(_t) < 200, f"터무니없이 긴 조문 번호는 오류 문구에 그대로 싣지 않음({len(_t)}자)")
_e, _t = _tool60("get_article", {"regulation": "여비규정"})
check(_e and "빠진 인자: article" in _t and "locals" not in _t, "빠진 인자 안내(내부 함수 이름 노출 없음)")
_e, _t = _tool60("search_regulations", {"query": "연구개발비 정산 이의신청서"})
check("가리키는 별표: 별표 7-2" in _t, "조문이 가리키는 별표 — 하이픈 가지 번호(별표7-2)를 별표 7 로 자르지 않음")
os.environ["MCP_PER_MIN"] = "10"
_bat = [{"jsonrpc": "2.0", "id": k, "method": "tools/call", "params": {"name": "list_regulations", "arguments": {"limit": 1}}} for k in range(20)]
_r = c.post("/regs/mcp", data=_json.dumps(_bat), content_type="application/json", environ_base={"REMOTE_ADDR": "198.51.100.61"})
check(_r.status_code == 429, f"묶음 요청의 도구 호출 20개도 분당 상한에 셈({_r.status_code})")
os.environ.pop("MCP_PER_MIN", None)

os.environ["MCP_PER_MIN"] = "10"                    # 마지막에(분당 상한이 남아 다른 시험에 영향 주지 않게)
_codes = [_rpc("ping", mid=i)[0] for i in range(12)]
check(429 in _codes, f"IP별 분당 상한(MCP_PER_MIN) {_codes[-3:]}")
os.environ.pop("MCP_PER_MIN", None)

# ── 54. 백엔드 점검 결함 14건 회귀 시험(정규식 되돌아가기·헛조회·가지 조문·키 로그·접속 주소·CORS·별표 가지번호·저장소 경합 등) ──
print("\n54) 백엔드 점검 — 검색어 정규식·헛조회 상한·가지 조문·로그 키 가림·접속 주소·CORS·별표2의2·저장소 경합·캐시·통계·폴더 겹침")
import contextlib as _ctx54
import io as _io54
import threading as _th54
import time as _tm54
import xml.etree.ElementTree as _ET54


def _try54(label, fn):
    try:
        fn()
    except Exception as e:                           # 예전 코드로 돌려도 멈추지 않고 '실패'로 남게
        check(False, f"{label}: 예외 {type(e).__name__}: {str(e)[:120]}")


A._stats_rate.clear()


# (1) 조문 지정 정규식: 빈칸이 많은 검색어에 되돌아가기 폭주 없음 + 입구에서 빈칸 줄이고 길이 자르기
def _t54_1():
    t0 = _tm54.time()
    A._ART_REF_RE.match("법" + " " * 1500 + "1조x")
    dt = _tm54.time() - t0
    check(dt < 0.5, f"(1) '법'+빈칸1500+'1조x' 정규식 {dt:.2f}초(예전 약 16초)")
    m = A._ART_REF_RE.match("농지법 제 8 조의 2 제3항, 제34조")
    check(bool(m) and m.group("law").strip() == "농지법" and "34" in m.group("arts"), "(1) '농지법 제 8 조의 2 제3항, 제34조'는 그대로 조문 지정")
    seen, o = [], A._search_article_ref
    A._search_article_ref = lambda q: (seen.append(q), {"success": True, "mode": "article_ref", "count": 0, "laws": []})[1]
    try:
        r = c.get("/api/search/article", query_string={"query": "법" + " " * 1500 + "1조x" + "가" * 500},
                  headers={"X-Forwarded-For": "203.0.113.201"})
    finally:
        A._search_article_ref = o
    check(r.status_code == 200 and seen and seen[0].startswith("법 1조x") and len(seen[0]) <= 300,
          f"(1) /api/search/article 입구에서 빈칸을 하나로·300자까지 ({len(seen[0]) if seen else '-'}자)")


_try54("(1)", _t54_1)


# (2) '법령명 키워드' 쪼개 보기: 낱말이 수백 개여도 조회는 몇 번만, '없음'은 잠시 기억
def _t54_2():
    calls = []
    orig = A._lookup_law_live

    def _fake(name, target="law"):
        calls.append((name, target))
        return {"mst": "", "id": "", "name": "", "rank": 99}
    A._lookup_law_live = _fake
    try:
        q = "시험가법 " * 300 + "키워드"
        A._search_law_scoped(q)
        n1 = len(calls)
        A._search_law_scoped(q)
        n2 = len(calls) - n1
    finally:
        A._lookup_law_live = orig
    check(n1 <= 16, f"(2) '시험가법 '×300+'키워드' 법령 조회 {n1}번(예전 600번)")
    check(n2 == 0, f"(2) 같은 검색을 다시 하면 '없음'을 기억해 조회 0번 ({n2})")
    fails_ = []

    def _down(*a, **k):
        fails_.append(1)
        raise A.req_lib.exceptions.ConnectionError("down")
    o = A._law_get_xml
    A._law_get_xml = _down
    try:
        A._lookup_law("연결오류시험법", "law")
        A._lookup_law("연결오류시험법", "law")
    finally:
        A._law_get_xml = o
    check(len(fails_) == 2, f"(2) 연결 오류로 못 찾은 것은 '없음'으로 기억하지 않음 ({len(fails_)})")


_try54("(2)", _t54_2)


def _arts54(word):
    return [{"type": "article", "조문번호": "16", "조문가지번호": "", "조문표시번호": "제16조", "조문제목": "본조",
             "조문내용": f"{word} 제16조 본문"},
            {"type": "article", "조문번호": "16", "조문가지번호": "2", "조문표시번호": "제16조의2", "조문제목": "가지",
             "조문내용": f"{word} 제16조의2 본문"}]


# (3)·(11) 조문 키워드 검색: 가지번호 유지 / 대부분 못 읽으면 degraded·no-store / 후보 법령 미리 받기는 공용 풀·중복 없음
def _t54_3():
    _oc = A.OC
    A.OC = "test-oc"
    word = "시험낱말오사"
    keys = [f"law:{n}" for n in A.CANDIDATE_LAWS] + [f"admrul:{n}" for n in A.CANDIDATE_ADMRUL]
    try:
        for k in keys:
            A._LAW_ARTICLE_CACHE.pop(k, None)
        A._cache_set("law:특허법", "특허법", _arts54(word))
        r = c.get("/api/search/article", query_string={"query": word}, headers={"X-Forwarded-For": "203.0.113.202"})
        d = r.get_json() or {}
        law = next((x for x in d.get("laws", []) if x.get("법령명한글") == "특허법"), {})
        shown = [(a.get("조문번호"), a.get("조문가지번호"), a.get("조문표시번호")) for a in law.get("matched_articles", [])]
        check(("16", "2", "제16조의2") in shown and ("16", "", "제16조") in shown,
              f"(3) 키워드 검색 결과에 가지번호·표시번호(제16조의2) {shown}")
        check(d.get("degraded") is True and r.headers.get("Cache-Control") == "no-store" and not r.headers.get("CDN-Cache-Control"),
              f"(11) 대상 법령을 거의 못 읽은 결과는 degraded·no-store(CDN 15분 캐시 안 함) {d.get('degraded')} {r.headers.get('Cache-Control')}")
        for k in keys:
            A._cache_set(k, k.split(":", 1)[1], _arts54(word) if k == "law:특허법" else [])
        r = c.get("/api/search/article", query_string={"query": word}, headers={"X-Forwarded-For": "203.0.113.203"})
        d = r.get_json() or {}
        check(not d.get("degraded") and "s-maxage" in (r.headers.get("CDN-Cache-Control") or ""),
              f"(11) 다 읽은 결과는 그대로 CDN 캐시 {r.headers.get('CDN-Cache-Control')}")
    finally:
        A.OC = _oc
        for k in keys:
            A._LAW_ARTICLE_CACHE.pop(k, None)
    warm = getattr(A, "_warm_law_articles", None)
    check(warm is not None and isinstance(getattr(A, "_WARM_POOL", None), A._cf.ThreadPoolExecutor),
          "(11) 후보 법령 미리 받기는 모듈 공용 풀(요청마다 12개 스레드 풀을 새로 만들지 않음)")
    if warm:
        hits, gate = [], _th54.Event()
        orig = A._law_articles_cached

        def _slow(name, dt="law", info=None):
            hits.append(name)
            gate.wait(2)
            return None, None
        A._law_articles_cached = _slow
        try:
            for _ in range(5):
                warm("중복미리받기시험법", "law")
            _tm54.sleep(0.2)
        finally:
            gate.set()
            _tm54.sleep(0.1)
            A._law_articles_cached = orig
        check(hits.count("중복미리받기시험법") == 1, f"(11) 같은 법령 미리 받기는 한 번만 ({len(hits)})")


_try54("(3)(11)", _t54_3)


# (4) 조문 연혁: 가지 조문(16의2) 선택, 옛 판은 한꺼번에·전체 시간 안에서
def _t54_4():
    vers = [{"법령명한글": "가지시험법", "법령일련번호": str(100 + i), "공포일자": f"2020010{i + 1}"} for i in range(6)]
    o_json, o_xml, o_valid, o_parse = A._law_get_json, A._law_get_xml, A._is_valid_law_xml, A._parse_articles
    slow = {"103": 4.0}

    def _xml(path, params, timeout=None):
        lsi = params.get("ID") or params.get("MST")
        _tm54.sleep(slow.get(lsi, 0.4))
        root = _ET54.Element("법령", {"lsi": lsi})
        _ET54.SubElement(root, "조문")
        return root

    def _parse(root):
        v = int(root.get("lsi")) - 100
        return "가지시험법", "", [
            {"type": "article", "조문번호": "16", "조문가지번호": "", "조문내용": f"본조 판{v // 3}"},
            {"type": "article", "조문번호": "16", "조문가지번호": "2", "조문내용": f"가지 판{v}"}]
    A._law_get_json = lambda params, timeout=None: {"LawSearch": {"law": vers}}
    A._law_get_xml, A._is_valid_law_xml, A._parse_articles = _xml, (lambda r: True), _parse
    _bud = getattr(A, "_ART_HIST_BUDGET", None)
    if _bud is not None:
        A._ART_HIST_BUDGET = 1.5
    try:
        t0 = _tm54.time()
        d = c.get("/api/law/art_history", query_string={"name": "가지시험법", "art_no": "16의2"},
                  headers={"X-Forwarded-For": "203.0.113.204"}).get_json() or {}
        dt = _tm54.time() - t0
        cont = [h["content"] for h in d.get("history", [])]
        check(cont and all(x.startswith("가지") for x in cont), f"(4) art_no=16의2 → 제16조의2 연혁 {cont[:3]}")
        check(dt < 3.0 and d.get("truncated") is True,
              f"(4) 옛 판을 한꺼번에·전체 시간 안에서(느린 판은 끊음) {dt:.1f}초 truncated={d.get('truncated')}")
        slow.clear()
        d = c.get("/api/law/art_history", query_string={"name": "가지시험법", "art_no": "16", "branch": "2"},
                  headers={"X-Forwarded-For": "203.0.113.205"}).get_json() or {}
        cont = [h["content"] for h in d.get("history", [])]
        check(len(cont) == 6 and all(x.startswith("가지") for x in cont), f"(4) art_no=16&branch=2 도 가지 조문 ({len(cont)})")
        d = c.get("/api/law/art_history", query_string={"name": "가지시험법", "art_no": "16"},
                  headers={"X-Forwarded-For": "203.0.113.206"}).get_json() or {}
        cont = [h["content"] for h in d.get("history", [])]
        check(cont and all(x.startswith("본조") for x in cont), f"(4) 가지번호 없으면 제16조 그대로 {cont}")
    finally:
        A._law_get_json, A._law_get_xml, A._is_valid_law_xml, A._parse_articles = o_json, o_xml, o_valid, o_parse
        if _bud is not None:
            A._ART_HIST_BUDGET = _bud
    check("&branch=${encodeURIComponent(art['조문가지번호']||'')}" in _html, "(4) 화면의 조문 연혁 요청이 가지번호를 함께 보냄")


_try54("(4)", _t54_4)


# (5) 로그에 법제처 OC 키가 남지 않음(requests 예외 문구의 요청 주소 포함)
def _t54_5():
    o = A._law_get_xml

    def _boom(*a, **k):
        raise A.req_lib.exceptions.ConnectionError(
            "HTTPSConnectionPool(host='www.law.go.kr', port=443): Max retries exceeded with url: /DRF/lawSearch.do?OC=SECRET987&target=law")
    A._law_get_xml = _boom
    buf, ebuf = _io54.StringIO(), _io54.StringIO()
    try:
        with _ctx54.redirect_stdout(buf), _ctx54.redirect_stderr(ebuf):
            A._lookup_law_live("로그가림시험법")
            try:
                _boom()
            except Exception:
                (getattr(A, "_log_exc", None) or __import__("traceback").print_exc)()
    finally:
        A._law_get_xml = o
    out = buf.getvalue() + ebuf.getvalue()
    check("SECRET987" not in out and "OC=***" in out, f"(5) 로그의 OC 키 가림 {out[-160:]!r}")


_try54("(5)", _t54_5)


# (6) 접속 주소: Vercel 밖에서는 X-Forwarded-For 를 믿지 않음, 호출 상한 표 크기 상한
def _t54_6():
    hops, ver = os.environ.pop("TRUSTED_PROXY_HOPS", None), os.environ.pop("VERCEL", None)
    try:
        env = {"REMOTE_ADDR": "10.0.0.9"}
        with A.app.test_request_context("/", headers={"X-Forwarded-For": "1.2.3.4"}, environ_base=env):
            got = A._client_ip()
        check(got == "10.0.0.9", f"(6) 프록시 설정 없으면 위조 가능한 X-Forwarded-For 대신 remote_addr ({got})")
        os.environ["TRUSTED_PROXY_HOPS"] = "1"
        with A.app.test_request_context("/", headers={"X-Forwarded-For": "1.2.3.4, 5.6.7.8"}, environ_base=env):
            got = A._client_ip()
        check(got == "5.6.7.8", f"(6) TRUSTED_PROXY_HOPS=1 → 오른쪽에서 첫 값 ({got})")
        os.environ.pop("TRUSTED_PROXY_HOPS", None)
        os.environ["VERCEL"] = "1"
        with A.app.test_request_context("/", headers={"X-Forwarded-For": "1.2.3.4, 5.6.7.8"}, environ_base=env):
            got = A._client_ip()
        check(got == "1.2.3.4", f"(6) Vercel 은 플랫폼이 덮어쓴 X-Forwarded-For 맨 앞 ({got})")
    finally:
        os.environ.pop("VERCEL", None)
        os.environ.pop("TRUSTED_PROXY_HOPS", None)
        if hops is not None:
            os.environ["TRUSTED_PROXY_HOPS"] = hops
        if ver is not None:
            os.environ["VERCEL"] = ver
    A._stats_rate.clear()
    cap = getattr(A, "_STATS_RATE_MAX", 5000)
    for i in range(cap * 3):
        with A.app.test_request_context("/", headers={"X-Forwarded-For": f"198.18.{i // 250}.{i % 250}"}):
            A._stats_limited("fanout", 100)
    n = len(A._stats_rate)
    A._stats_rate.clear()
    check(n <= cap + 1, f"(6) 같은 1분에 주소 {cap * 3}개가 와도 상한 표는 {cap}칸까지 ({n})")


_try54("(6)", _t54_6)


# (7) CORS: 아무나 만들 수 있는 agro-law-*.vercel.app 은 막고, 운영·이 팀 미리보기·로컬만
def _t54_7():
    def _acao(origin):
        return c.get("/api/law/suggest?q=x", headers={"Origin": origin}).headers.get("Access-Control-Allow-Origin")
    check(_acao("https://agro-law-attacker.vercel.app") is None, "(7) 남의 agro-law-attacker.vercel.app 은 CORS 거부")
    check(_acao("https://reg-agent.vercel.app") == "https://reg-agent.vercel.app", "(7) 운영 주소 reg-agent.vercel.app 허용")
    pv = "https://reg-agent-git-main-kimjs3176-5164s-projects.vercel.app"
    check(_acao(pv) == pv, "(7) 이 팀 미리보기 주소 허용")
    check(_acao("https://agro-law-git-x-otherteam.vercel.app") is None, "(7) 다른 팀 미리보기는 거부")
    check(_acao("http://localhost:5000") == "http://localhost:5000", "(7) 로컬 개발은 그대로 허용")


_try54("(7)", _t54_7)


# (8) 별표 가지번호: 복리후생규칙 [별표2의2] 가 별표 2에 합쳐지지 않고, 조문 후보도 2의2 를 가리킴
def _t54_8():
    A._ANNEX_CACHE.clear()
    ax = A._reg_annexes("복리후생규칙")
    check("2의2" in ax and "출산축하금" in ax["2의2"] and "출산축하금" not in ax.get("2", ""),
          f"(8) 복리후생규칙 별표2의2 따로 읽음 {sorted(ax)}")
    cand = A._ask_cand({"reg": "복리후생규칙", "art": "11의2", "art_title": "", "src": "keyword",
                        "text": "방법, 시기 등 세부기준은〔별표2의2〕와 같다."})
    check(cand.get("annexes") == ["2의2"], f"(8) 조문 후보의 별표 바로가기 2의2 {cand.get('annexes')}")
    import reg_attach as _ra54
    check("2의2" in _ra54.attachments("복리후생규칙")["별표"], "(8) 번호 꼴이 reg_attach 별표 번호와 같음")


_try54("(8)", _t54_8)


# (9) GitHub 업로드·되돌리기: 커밋 직전 head 의 manifest 에 적용(그 사이 다른 커밋을 덮어쓰지 않음)
class _FakeGH54:
    """Git Data API 를 흉내 내는 메모리 저장소 — 커밋·트리·blob·ref(fast-forward 만)·contents."""

    def __init__(self, man):
        self.n = 0
        self.blobs, self.trees, self.commits = {}, {}, {}
        root = self._tree({"regulations_manifest.json": self._blob(json.dumps(man, ensure_ascii=False)),
                           "regulations/새규정/index.html": self._blob("<p>x</p>")})
        self.head = self._commit(root, None)
        self.hook = None

    def _id(self):
        self.n += 1
        return f"{self.n:040x}"

    def _blob(self, data):
        k = self._id()
        self.blobs[k] = data.encode("utf-8") if isinstance(data, str) else data
        return k

    def _tree(self, files):
        k = self._id()
        self.trees[k] = dict(files)
        return k

    def _commit(self, tree, parent):
        k = self._id()
        self.commits[k] = {"tree": tree, "parent": parent}
        return k

    def files(self, sha=None):
        return self.trees[self.commits[sha or self.head]["tree"]]

    def manifest(self, sha=None):
        return json.loads(self.blobs[self.files(sha)["regulations_manifest.json"]].decode("utf-8"))

    def side_commit(self, man):            # 다른 인스턴스의 업로드가 그 사이 들어옴
        fs = dict(self.files())
        fs["regulations_manifest.json"] = self._blob(json.dumps(man, ensure_ascii=False))
        self.head = self._commit(self._tree(fs), self.head)

    def __call__(self, method, path, **kw):
        import base64 as _b64
        js, params = kw.get("json") or {}, kw.get("params") or {}
        if method == "GET" and path.startswith("/git/ref/heads/"):
            if self.hook:
                h, self.hook = self.hook, None
                h()
            return {"object": {"sha": self.head}}
        if method == "GET" and path.startswith("/git/commits/"):
            return {"tree": {"sha": self.commits[path.rsplit("/", 1)[1]]["tree"]}}
        if method == "POST" and path == "/git/blobs":
            return {"sha": self._blob(_b64.b64decode(js["content"]))}
        if method == "POST" and path == "/git/trees":
            fs = dict(self.trees[js["base_tree"]])
            for t in js["tree"]:
                if t["sha"] is None:
                    fs.pop(t["path"], None)
                else:
                    fs[t["path"]] = t["sha"]
            return {"sha": self._tree(fs)}
        if method == "POST" and path == "/git/commits":
            return {"sha": self._commit(js["tree"], js["parents"][0])}
        if method == "PATCH" and path.startswith("/git/refs/heads/"):
            if self.commits[js["sha"]]["parent"] != self.head:
                e = RuntimeError("Update is not a fast forward")
                e.status = 422
                raise e
            self.head = js["sha"]
            return {}
        if method == "GET" and path == "/commits":
            return []
        if method == "GET" and path.startswith("/contents/"):
            p = path[len("/contents/"):]
            ref = params.get("ref")
            fs = self.files(ref if ref in self.commits else None)
            if p in fs:
                return {"content": _b64.b64encode(self.blobs[fs[p]]).decode(), "sha": fs[p]}
            kids = [{"name": k[len(p) + 1:], "type": "file"} for k in fs
                    if k.startswith(p + "/") and "/" not in k[len(p) + 1:]]
            if kids:
                return kids
            e = RuntimeError("Not Found")
            e.status = 404
            raise e
        raise RuntimeError(f"fake gh: {method} {path}")


def _t54_9():
    o_gh, o_en = A._gh, A._gh_enabled
    A._gh_enabled = lambda: True
    try:
        base = [{"title": "기존규정", "slug": "기존규정"},
                {"title": "새규정", "slug": "새규정", "uploaded_at": "2026-11-01 10:00", "revision": "제정"}]
        # 되돌리기(신규 등록 해제) 중에 다른 업로드(다른규정)가 먼저 커밋됨 → 그 항목이 살아 있어야
        gh = A._gh = _FakeGH54(base)
        gh.hook = lambda: gh.side_commit(base + [{"title": "다른규정", "slug": "다른규정"}])
        with A.app.test_request_context("/"):
            A._gh_revert("새규정")
        titles = [m["title"] for m in gh.manifest()]
        check("다른규정" in titles and "새규정" not in titles,
              f"(9) 되돌리기가 그 사이 들어온 다른 업로드의 manifest 항목을 지우지 않음 {titles}")
        # 커밋 직전에 head 가 움직이면(ref 갱신 거절) 새 head 에서 다시 적용
        gh = A._gh = _FakeGH54(base)
        state = {"n": 0}

        def _apply(man):
            state["n"] += 1
            if state["n"] == 1:
                gh.side_commit(man + [{"title": "끼어든규정", "slug": "끼어든규정"}])
            return man + [{"title": "올린규정", "slug": "올린규정"}]
        try:
            A._gh_commit_files({"regulations/올린규정/index.html": "<p>y</p>"}, "msg", manifest_fn=_apply)
        except TypeError as e:
            check(False, f"(9) _gh_commit_files 가 head 의 manifest 를 다시 읽지 않음({e})")
        else:
            titles = [m["title"] for m in gh.manifest()]
            check("끼어든규정" in titles and "올린규정" in titles and state["n"] == 2,
                  f"(9) 업로드 커밋이 끼어든 커밋 위에서 다시 적용 {titles} (적용 {state['n']}번)")
    finally:
        A._gh, A._gh_enabled = o_gh, o_en


_try54("(9)", _t54_9)


# (10) 서식 목록 캐시: 같은 길이의 개정 표기·시각으로 다시 올려도 새로 만든다
def _t54_10():
    orig = A._REG_MANIFEST
    try:
        A._REG_MANIFEST = [dict(m) for m in A._load_reg_manifest()]
        a = A._reg_forms_index()
        m0 = next(m for m in A._REG_MANIFEST if m.get("revision"))
        m0["revision"] = "".join("1" if ch != "1" else "2" for ch in m0["revision"])     # 글자 수는 그대로, 내용만 바꿈
        b = A._reg_forms_index()
        check(a is not b, "(10) 같은 길이로 다시 올려도 서식 목록 캐시를 새로 만듦")
    finally:
        A._REG_MANIFEST = orig
        A._REG_FORMS_CACHE.update(key=None, items=[])


_try54("(10)", _t54_10)


# (12) 낱말 빈도 캐시: 다른 요청이 그 사이 비워도 KeyError(500) 없음
def _t54_12():
    class _Forget(dict):                                   # 넣자마자 다른 스레드가 비운 것처럼
        def __setitem__(self, k, v):
            pass
    orig = A._ASK_DF
    A._ASK_DF = _Forget()
    try:
        got = A._ask_related("육아휴직 신청 절차")
        check(bool(got), f"(12) 캐시가 사이에 비워져도 관련 조문 {len(got)}건")
    finally:
        A._ASK_DF = orig


_try54("(12)", _t54_12)


# (13) 파일 통계: 접속 신호는 파일에 쓰지 않음, 방문자 목록 상한
def _t54_13():
    import tempfile as _tf54
    o = (A._STATS_FILE, A._STATS_URL, A._STATS_TOKEN, A._stats_file_save, getattr(A, "_STATS_UV_CAP", None))
    A._STATS_FILE = os.path.join(_tf54.mkdtemp(), "st54.json")
    A._STATS_URL, A._STATS_TOKEN = "", ""
    if o[4] is not None:
        A._STATS_UV_CAP = 50
    saves = []

    def _save(d):
        saves.append(1)
        o[3](d)
    A._stats_file_save = _save
    try:
        for i in range(200):
            A._stats_record_visit(f"vis{i:09d}aaaa", True)
        n_new = len(saves)
        for i in range(30):
            A._stats_record_visit("vis000000001aaaa", False)
        d = json.load(open(A._STATS_FILE, encoding="utf-8"))
        sm = A._stats_summary(2)
        check(len(saves) == n_new, f"(13) 접속 신호(heartbeat) 30번에 통계 파일 쓰기 {len(saves) - n_new}번(예전 30번)")
        today = d.get("days", {}).get(A._stats_day(), {})
        check(len(d.get("uv_all", [])) <= 50 and len(today.get("uv", [])) <= 50 and "online" not in d,
              f"(13) 파일의 방문자 목록 상한·접속 목록은 메모리에만 (누적 {len(d.get('uv_all', []))})")
        check(sm["total"]["uv"] == 200 and sm["today"]["uv"] == 200 and sm["online"] >= 1,
              f"(13) 방문자 수는 그대로 셈 {sm['total']} 오늘 {sm['today']} 접속 {sm['online']}")
    finally:
        A._STATS_FILE, A._STATS_URL, A._STATS_TOKEN, A._stats_file_save = o[:4]
        if o[4] is not None:
            A._STATS_UV_CAP = o[4]


_try54("(13)", _t54_13)


# (14) 폴더 이름이 겹치는 다른 규정명('감사 규정' ↔ '감사_규정') 업로드는 409
def _t54_14():
    import tempfile as _tf54
    o = (A._REG_MANIFEST, A.REG_DIR, A.REG_MANIFEST_PATH, A.REG_UPLOAD_TOKEN)
    tmp = _tf54.mkdtemp()
    A.REG_DIR, A.REG_MANIFEST_PATH, A.REG_UPLOAD_TOKEN = os.path.join(tmp, "regulations"), os.path.join(tmp, "m.json"), ""
    A._REG_MANIFEST = [{"title": "폴더겹침 시험규정", "slug": "폴더겹침_시험규정", "html": "", "uploaded_at": "2026-11-01"}]
    try:
        r = c.post("/api/regs/upload", data={"title": "폴더겹침_시험규정",
                                             "file": (_io54.BytesIO("<p>제1조(목적) 시험</p>".encode()), "x.html")})
        msg = (r.get_json(silent=True) or {}).get("error", "")
        check(r.status_code == 409 and "폴더겹침 시험규정" in msg, f"(14) 폴더가 겹치는 다른 규정명은 409 ({r.status_code} {msg[:60]})")
        check(not os.path.exists(os.path.join(A.REG_DIR, "폴더겹침_시험규정")), "(14) 앞 규정 폴더를 덮어쓰지 않음")
        so = getattr(A, "_slug_owner", None)
        check(so is not None and so(A._REG_MANIFEST, "폴더겹침_시험규정", "폴더겹침 시험규정") == ""
              and so(A._REG_MANIFEST, "폴더겹침_시험규정", "폴더겹침시험규정 ") == "",
              "(14) 같은 규정명(띄어쓰기만 다름)의 개정 업로드는 그대로 허용")
    finally:
        A._REG_MANIFEST, A.REG_DIR, A.REG_MANIFEST_PATH, A.REG_UPLOAD_TOKEN = o


_try54("(14)", _t54_14)


# ── 55. 내규 이전 판과 비교(신구 대비) — 이력의 이전 판 본문·/api/internal/compare·업로드 때 이전 판 저장 ──
from urllib.parse import quote as _q  # noqa: E402


def _t55_live():
    d = c.get("/api/internal/doc?name=" + _q("보수규정")).get_json() or {}
    check(any(p.get("revision") for p in d.get("prev") or []), "(55) 전문 응답에 이전 판 목록(prev)")
    r = c.get("/api/internal/compare?name=" + _q("보수규정")).get_json() or {}
    ok = r.get("success") and "중식보조비" in (r.get("old") or {}).get("text", "") and "제42조" in (r.get("new") or {}).get("text", "")
    check(bool(ok), f"(55) 보수규정 이전 판과 현행 본문 ({str(r)[:80]})")
    check(c.get("/api/internal/compare?name=" + _q("보수규정") + "&i=99").status_code == 404, "(55) 없는 이력 번호는 404")
    check(c.get("/api/internal/compare").status_code == 400, "(55) name 없으면 400")
    check(A._prev_text_rel("2025년도 12월 15일 개정", "2026-11-01T10:00:00") == "prev/2025년도_12월_15일_개정-20261101.txt",
          "(55) 이전 판 파일 이름 규칙(backfill 과 같음)")


def _t55_guard():
    m = A._find_reg_exact("보수규정")
    h = m["history"][0]
    old = h.get("text")
    try:
        h["text"] = "prev/../../../api_server.py"
        r = c.get("/api/internal/compare?name=" + _q("보수규정") + "&i=0")
        check(r.status_code == 400, f"(55) 이전 판 경로 벗어나기 차단 ({r.status_code})")
    finally:
        h["text"] = old


def _t55_upload():
    import tempfile as _tf55
    o = (A._REG_MANIFEST, A.REG_DIR, A.REG_MANIFEST_PATH, A.REG_UPLOAD_TOKEN)
    tmp = _tf55.mkdtemp()
    A.REG_DIR, A.REG_MANIFEST_PATH, A.REG_UPLOAD_TOKEN = os.path.join(tmp, "regulations"), os.path.join(tmp, "m.json"), ""
    A._REG_MANIFEST = []
    try:
        for rev, body in (("2026년 1월 제정", "제1조(목적) 이 지침은 시험한다.\n제2조(금액) 일비는 2만원으로 한다."),
                          ("2026년 2월 개정", "제1조(목적) 이 지침은 시험한다.\n제2조(금액) 일비는 3만원으로 한다.")):
            r = c.post("/api/regs/upload", data={"title": "신구비교 시험지침", "revision": rev,
                                                 "file": (_io54.BytesIO(body.encode()), "x.txt")})
            check(r.status_code == 200, f"(55) 시험 업로드 {rev} ({r.status_code} {str(r.get_json(silent=True))[:80]})")
        m = next((x for x in A._load_reg_manifest() if x.get("title") == "신구비교 시험지침"), {})
        h0 = (m.get("history") or [{}])[0]
        check(str(h0.get("text", "")).startswith("prev/"), f"(55) 개정 업로드 때 이력에 이전 판 본문 위치 ({h0.get('text')})")
        r = c.get("/api/internal/compare?name=" + _q("신구비교 시험지침")).get_json() or {}
        check("2만원" in (r.get("old") or {}).get("text", "") and "3만원" in (r.get("new") or {}).get("text", ""),
              f"(55) 업로드한 이전 판과 현행 비교 ({str(r)[:100]})")
    finally:
        A._REG_MANIFEST, A.REG_DIR, A.REG_MANIFEST_PATH, A.REG_UPLOAD_TOKEN = o


for _n55, _f55 in (("live", _t55_live), ("guard", _t55_guard), ("upload", _t55_upload)):
    _try54("(55 " + _n55 + ")", _f55)

if fails:
    sys.exit(f"\n실패 {len(fails)}건")
print("\n모두 통과")
