"""법제처 공식 국가법령정보 MCP(https://www.law.go.kr/lawmcp) — 법제처 Open API(LAW_OC)가 실패할 때 보완한다.

기본은 Open API(LAW_OC). 아이디가 없거나, 법제처 Open API 가 오류·빈 결과를 줄 때만 이 모듈로 다시 찾는다.
공식 MCP 는 인증이 필요 없고 국가법령(법률·대통령령·부령)·자치법규·판례를 다룬다(행정규칙은 범위 밖).
응답은 내규똑똑·에이전트가 쓰던 Open API 모양으로 바꿔 돌려준다 — 화면은 그대로.

  · lookup(name)            → {mst, id, name, rank, status, ef, next, via}         (법령 하나의 현행·시행예정)
  · search(query)           → [{법령명한글, 법령일련번호, 시행일자, …}]              (법령명 검색)
  · articles(name, budget)  → {law_name, law_date, articles:[…], complete, via}    (조문 전체 — 시간 안에 받은 만큼)

LAW_MCP_URL 로 주소를 바꾸고, LAW_MCP_OFF=1 이면 쓰지 않는다.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import os
import re
import threading
import time

import requests

from law_tls import law_ca_bundle

URL = (os.environ.get("LAW_MCP_URL") or "https://www.law.go.kr/lawmcp").strip()
TIMEOUT = float(os.environ.get("LAW_MCP_TIMEOUT", "20"))
_S = requests.Session()
_CA = law_ca_bundle()                 # 법제처는 중간 인증서를 보내지 않는다 — 요청마다 넘긴다(환경 변수가 session.verify 를 덮어쓴다)
_lock = threading.Lock()
_cache: dict = {}
_TTL = 6 * 3600


class LawMcpError(RuntimeError):
    pass


def enabled() -> bool:
    return (os.environ.get("LAW_MCP_OFF") or "").strip().lower() not in ("1", "true", "yes", "on") and bool(URL)


def call(tool: str, args: dict, timeout: float | None = None, tries: int = 2):
    """도구 하나를 부른다 → 결과 글(JSON 이면 dict). 연결이 끊기면 한 번 더 시도한다."""
    if not enabled():
        raise LawMcpError("법제처 MCP 보완을 끄도록 설정했습니다.")
    key = (tool, json.dumps(args, ensure_ascii=False, sort_keys=True))
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < _TTL:
            return hit[1]
    last = None
    for i in range(tries):
        try:
            r = _S.post(URL, verify=_CA, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}},
                        headers={"Accept": "application/json, text/event-stream"}, timeout=timeout or TIMEOUT)
            r.raise_for_status()
            d = r.json()
            res = d.get("result") or {}
            if d.get("error") or res.get("isError"):
                txt = "".join(c.get("text", "") for c in res.get("content") or []) or str(d.get("error"))
                raise LawMcpError(txt[:200])
            txt = "".join(c.get("text", "") for c in res.get("content") or [])
            try:
                out = json.loads(txt)
            except ValueError:
                out = txt
            # 빈 목차·본문은 일시 장애일 수 있다. 다음 조회에서 다시 확인한다.
            present = {"get_article_list": ("조문목록",), "get_article": ("본문", "항")}.get(tool)
            if not present or (isinstance(out, dict) and any(out.get(k) for k in present)):
                with _lock:
                    _cache[key] = (time.time(), out)
                    if len(_cache) > 2000:
                        _cache.clear()
            return out
        except LawMcpError:
            raise
        except Exception as e:                          # noqa: BLE001 — 연결 끊김·시간 초과
            last = e
            if i < tries - 1:                           # 마지막 시도 뒤에는 기다리지 않는다
                time.sleep(0.8 * (i + 1))
    raise LawMcpError(f"법제처 MCP 에 연결하지 못했습니다({type(last).__name__}).")


def _nk(s: str) -> str:
    return re.sub(r"[\s·ㆍ‧･・∙•]+", "", s or "").lower()


def lookup(name: str) -> dict:
    """법령 하나의 현행 시행본·시행예정 → Open API _lookup_law 와 같은 모양(못 찾으면 {})."""
    info = call("get_law_info", {"law_name": name})
    if not isinstance(info, dict) or not info.get("법령명"):
        return {}
    cur = info.get("현행_시행본") or {}
    nxt = None
    for x in info.get("시행예정") or []:
        if isinstance(x, dict) and x.get("시행일자") and (nxt is None or x["시행일자"] < nxt["ef"]):
            nxt = {"ef": str(x.get("시행일자")), "anc": str(x.get("공포일자") or ""), "type": str(x.get("제개정구분") or ""),
                   "status": "시행예정", "name": info["법령명"]}
    out = {"mst": str(cur.get("mst") or ""), "id": str(info.get("법령ID") or ""), "name": info["법령명"],
           "rank": 0 if _nk(info["법령명"]) == _nk(name) else 2, "status": "현행", "ef": str(cur.get("시행일자") or ""),
           "anc": str(cur.get("공포일자") or ""), "type": info.get("법종구분", ""), "org": info.get("소관부처", ""), "via": "mcp"}
    if nxt:
        out["next"] = nxt
    return out


def or_lookup(primary, name: str, have_oc: bool) -> dict:
    """Open API 조회(primary) 먼저 — 아이디가 없거나 연결 실패·못 찾음이면 공식 MCP 로 다시 찾는다."""
    v = {}
    if have_oc:
        try:
            v = primary(name) or {}
        except Exception as e:                          # noqa: BLE001
            v = {"error": str(e)[:120]}
        if (v.get("mst") or v.get("id")) and v.get("rank", 99) <= 1:
            return v
    if not enabled():
        return v or {"error": "법제처 OC(LAW_OC)가 설정되지 않았습니다."}
    try:
        m = lookup(name)
    except Exception as e:                              # noqa: BLE001
        return v or {"error": str(e)[:120]}
    return m if m and m.get("rank", 99) <= 1 else (v or m or {"mst": "", "id": "", "name": "", "rank": 99})


def search(query: str, display: int = 20) -> list:
    """법령명 검색 → Open API lawSearch 의 law 항목 모양."""
    d = call("search_law_name", {"query": query, "display": max(1, min(int(display or 20), 100))})
    rows = d.get("결과") if isinstance(d, dict) else None
    out = []
    for i, x in enumerate(rows or [], 1):
        if not isinstance(x, dict) or not x.get("법령명"):
            continue
        out.append({"id": str(i), "법령명한글": x["법령명"], "법령일련번호": str(x.get("MST") or ""), "법령ID": "",
                    "시행일자": str(x.get("시행일자") or ""), "공포일자": str(x.get("공포일자") or ""),
                    "법령구분명": x.get("법령구분", ""), "소관부처명": x.get("소관부처", ""), "제개정구분명": x.get("제개정", ""),
                    "현행연혁코드": "현행", "_via": "mcp"})
    return out


_NO = re.compile(r"제\s*(\d+)\s*조(?:\s*의\s*(\d+))?")


def _article(a: dict) -> dict:
    """get_article 결과 → 조문 항목(조문번호·조문가지번호·조문제목·조문내용·조문구조)."""
    no, br = str(a.get("조문번호") or ""), str(a.get("가지번호") or "")
    body = (a.get("본문") or "").strip()
    lines, struct = [body] if body else [], [{"depth": 0, "no": "", "text": body}] if body else []

    def add(depth, n, t):
        t = (t or "").strip()
        if not t:
            return
        lines.append("  " * depth + t)
        struct.append({"depth": depth, "no": n or "", "text": re.sub(r"^" + re.escape(n or "") + r"\s*", "", t) if n else t})
    for h in a.get("항") or []:
        add(1, h.get("항번호"), h.get("내용"))
        for ho in h.get("호") or []:
            add(2, ho.get("호번호"), ho.get("내용"))
            for m in ho.get("목") or []:
                add(3, m.get("목번호"), m.get("내용"))
    label = f"제{no}조" + (f"의{br}" if br else "")
    return {"type": "article", "조문번호": no, "조문가지번호": br, "조문제목": a.get("제목", ""), "조문표시번호": label,
            "조문내용": "\n".join(lines), "조문구조": struct}


def articles(name: str, budget: float = 25.0, workers: int = 8) -> dict:
    """조문 전체 — 목차(get_article_list)를 받고 조문 본문(get_article)을 시간 안에 받은 만큼 채운다."""
    deadline = time.time() + budget
    def page(offset):
        remaining = deadline - time.time()
        if remaining <= 0:
            return None
        return call("get_article_list", {"law_name": name, "offset": offset, "limit": 100},
                    timeout=min(8.0, remaining), tries=1)

    first = page(0)
    if not isinstance(first, dict) or not isinstance(first.get("조문목록"), list) or not first["조문목록"]:
        return {}
    toc = list(first["조문목록"])
    try:
        total = int(first.get("조문수"))
    except (TypeError, ValueError):
        total = None
    while total is not None and len(toc) < total and time.time() < deadline - 5:
        try:
            more = page(len(toc))
        except LawMcpError:    # 이미 받은 목차와 조문은 살리되, 아래에서 불완전으로 표시
            break
        rows = more.get("조문목록") if isinstance(more, dict) else None
        if not isinstance(rows, list) or not rows:
            break
        toc.extend(rows)
    lname = first.get("법령명") or name
    keys, seen = [], set()
    for t in toc:
        if not isinstance(t, dict):
            continue
        m = _NO.search(str(t.get("조문") or ""))
        if m:
            ident = (m.group(1), m.group(2) or "")
            if ident not in seen:
                seen.add(ident)
                keys.append((*ident, t.get("제목") or ""))
    toc_complete = total is not None and len(keys) == len(toc) == total
    got: dict = {}
    ex = cf.ThreadPoolExecutor(max_workers=workers)

    def one(k):
        no, br, _ = k
        args = {"law_name": lname, "no": int(no)}
        if br:
            args["branch"] = br
        return k, call("get_article", args, timeout=min(8.0, max(3.0, deadline - time.time())), tries=1)
    todo = list(keys)
    for _round in range(3):                             # 연결이 잠깐 끊겨 못 받은 조문은 남은 시간 안에서 다시 받는다
        if not todo or time.time() > deadline - 1:
            break
        futs = [ex.submit(one, k) for k in todo]
        done, _ = cf.wait(futs, timeout=max(1.0, min(deadline - time.time(), 9.0)))
        for f in done:
            try:
                k, a = f.result()
                if isinstance(a, dict) and (a.get("본문") or a.get("항")):
                    got[k] = _article(a)
            except Exception:                           # noqa: BLE001 — 못 받은 조문은 다음 차례에
                pass
        todo = [k for k in keys if k not in got]
    ex.shutdown(wait=False, cancel_futures=True)
    arts = []
    for k in keys:
        a = got.get(k)
        if not a:
            no, br, title = k
            a = {"type": "article", "조문번호": no, "조문가지번호": br, "조문제목": title,
                 "조문표시번호": f"제{no}조" + (f"의{br}" if br else ""),
                 "조문내용": "(본문을 받지 못했습니다 — 법제처에서 확인하세요)", "조문구조": []}
        arts.append(a)
    return {"law_name": lname, "law_date": str(first.get("시행일자") or ""), "articles": arts,
            "complete": toc_complete and len(got) == len(keys), "expected_count": total,
            "body_count": len(got), "via": "mcp", "source": first.get("출처", "")}


def ping() -> bool:
    try:
        return bool(search("농지법", 1))
    except Exception:                                   # noqa: BLE001
        return False


# ── Flask 화면 주소 감싸기 — Open API 가 실패(5xx)하거나 조문을 못 받았을 때만 MCP 로 다시 ────────────────
def install(app, oc: str, articles_view: str = "get_law_articles", search_view: str = "", check_view: str = "") -> None:
    from flask import jsonify, request

    def _json(resp):
        try:
            return resp.get_json(silent=True) or {}
        except Exception:                               # noqa: BLE001
            return {}

    def _status(resp):
        return getattr(resp, "status_code", 200)

    def wrap_articles(orig):
        def view(*a, **k):
            resp = app.make_response(orig(*a, **k))
            d = _json(resp)
            bad = _status(resp) >= 500 or (d.get("count") == 0 and not d.get("articles"))
            if not bad or not enabled():
                return resp
            name = (request.args.get("name") or "").strip()
            try:
                r = articles(name)
            except Exception as e:                      # noqa: BLE001
                print(f"[law-mcp] 조문 보완 실패({name}): {e}")
                return resp
            if not r or not r.get("articles"):
                return resp
            resp = jsonify({"success": True, "law_name": r["law_name"], "law_date": r["law_date"], "doc_type": "law",
                            "version": {"status": "현행", "ef": r["law_date"]}, "count": len(r["articles"]),
                            "articles": r["articles"], "via": "law-mcp", "complete": r["complete"],
                            "expected_count": r["expected_count"], "body_count": r["body_count"],
                            **({} if r["complete"] else {"message": "일부 조문 목록 또는 본문을 받지 못했습니다. 법제처 원문에서 확인하세요."})})
            if not r["complete"]:
                resp.headers["Cache-Control"] = "no-store"
            return resp
        view.__name__ = orig.__name__
        return view

    def wrap_search(orig):
        def view(*a, **k):
            resp = app.make_response(orig(*a, **k))
            d = _json(resp)
            if (_status(resp) < 500 and (d.get("laws") or oc)) or not enabled():   # OC 로 정상 조회된 빈 결과는 그대로
                return resp
            q = (request.args.get("query") or "").strip()
            if len(q) < 2:
                return resp
            try:
                laws = search(q, int(request.args.get("display", "20") or 20))
            except Exception as e:                      # noqa: BLE001
                print(f"[law-mcp] 검색 보완 실패({q}): {e}")
                return resp
            if not laws and _status(resp) < 500:
                return resp
            return jsonify({"success": True, "count": len(laws), "laws": laws, "via": "law-mcp"})
        view.__name__ = orig.__name__
        return view

    def wrap_check(orig):
        def view(*a, **k):
            resp = app.make_response(orig(*a, **k))
            d = _json(resp)
            if d.get("law_api") or not enabled():
                return resp
            ok = ping()
            return jsonify({"law_api": ok, "via": "law-mcp" if ok else "", "oc": bool(oc),
                            "message": ("법제처 Open API 대신 법제처 공식 MCP 로 조회합니다." if ok else d.get("message", ""))})
        view.__name__ = orig.__name__
        return view

    for name, wrap in ((articles_view, wrap_articles), (search_view, wrap_search), (check_view, wrap_check)):
        if name and name in app.view_functions:
            app.view_functions[name] = wrap(app.view_functions[name])
