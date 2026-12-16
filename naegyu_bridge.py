"""규정 제·개정 에이전트(이 저장소의 api_server)를 내규똑똑(naegyu_server) 화면과 같은 배포에 싣는다.

이 저장소는 원래 에이전트 MCP 서비스였고, 내규똑똑(내규·법령 조회 화면)을 더해 넓힌 서비스가 됐다.
첫 화면(/)과 내규·법령 조회 API 는 내규똑똑이, 아래 주소는 에이전트가 받는다.

    /mcp, /api/mcp                   → 하나로 합친 MCP: 내규 조회 도구(내규똑똑 naegyu_mcp — 알리오 공시 기관 누구든 agency 로)와
                                       제·개정·점검 도구(에이전트 mcp_server)를 한 주소에서. /mcp/기관코드 는 그 기관 전용
    /api/mcp/doc/…                   → 에이전트 MCP 문서 내려받기 링크
    /.well-known/…                   → 에이전트 MCP 안내(OAuth 메타데이터 등)
    /api/regagent/…                  → 에이전트 API(MCP 문서 내려받기 링크 등 예전 주소)
    /agent/api/…                     → 에이전트 API(내규똑똑 화면의 ‘내규 에이전트’ 탭 — 앞의 /agent 를 떼고 넘긴다)

두 서비스를 합칠 때 MCP 가 /mcp(에이전트)·/regs/mcp(내규 조회)로 나뉘었던 것을 /mcp 하나로 묶었다(옛 /regs/mcp 는 없앰) —
메시지마다 도구 이름으로 어느 쪽이 답할지 정하고, initialize·tools/list 는 두 쪽 답을 합친다.
조회 도구는 내규똑똑 앱의 내부 경로(naegyu_mcp.INTERNAL_PATH)로 넘기고, 그 경로를 바깥에서 부르면 404 다.
두 앱은 같은 내규 데이터(regulations/·regulations_manifest.json·regulations_vectors.*)와 기관 설정(org_config.json)을 쓴다.
"""
from __future__ import annotations

import io
import json
import re
import threading

PREFIX = "/agent"
_ROOT_PATHS = re.compile(r"^/(?:mcp/?|api/mcp(?:/doc/.*)?/?|\.well-known/.*|api/regagent/.*)$")
_ALLOW = re.compile(r"^/api/(regagent/[A-Za-z0-9_/\-]*|ai/models|law/articles|law/related|law/go|ping)$")

_lock = threading.Lock()
_state: dict = {"app": None, "error": None}


def _load():
    """에이전트 Flask 앱을 한 번만 불러온다. 실패하면 이유를 남기고 None(내규똑똑 조회는 그대로 돈다)."""
    if _state["app"] is not None or _state["error"] is not None:
        return _state["app"]
    with _lock:
        if _state["app"] is None and _state["error"] is None:
            try:
                import api_server as _agent        # 이 저장소의 에이전트(모듈 이름이 내규똑똑 것과 겹치지 않게 naegyu_* 로 나눴다)
                _state["app"] = _agent.app
            except Exception as e:                 # noqa: BLE001
                import traceback
                traceback.print_exc()
                _state["error"] = f"{type(e).__name__}: {e}"
    return _state["app"]


def _json(start_response, status: str, body: str):
    data = body.encode("utf-8")
    start_response(status, [("Content-Type", "application/json; charset=utf-8"),
                            ("Content-Length", str(len(data))), ("X-Content-Type-Options", "nosniff"),
                            ("Cache-Control", "no-store")])
    return [data]


_MCP_PATHS = re.compile(r"^/(?:api/)?mcp/?$")
# 자기 기관 전용 주소 — /mcp/C0046 은 /mcp?org=C0046 과 같다(agency 를 비우면 그 기관 내규, 제·개정 도구도 그 기관 내규로)
_MCP_ORG_PATH = re.compile(r"^(/(?:api/)?mcp)/([A-Za-z]\d{3,6})/?$")
_MCP_MAX = 1_000_000
_REGS_METHODS = ("prompts/list", "prompts/get", "resources/list", "resources/templates/list")
# 내규똑똑 커넥터(/mcp)에서 뺀 도구 — search·fetch(ChatGPT 커넥터 규격, search_regulations·get_article 과 겹침),
# run_agent·advise(AI 없이 규칙으로 하는 한 문장 처리·자문 — AI 가 부르는 MCP 에서는 amend_regulation·조회 도구가 맞다).
# 웹 화면·내 컴퓨터 연결(stdio)의 기능은 그대로 둔다.
RETIRED_TOOLS = ("search", "fetch", "run_agent", "advise")


def _regs_path() -> str:
    import naegyu_mcp
    return naegyu_mcp.INTERNAL_PATH


def _regs_tool_names() -> set:
    import naegyu_mcp
    return set(naegyu_mcp._TOOL_NAMES)


def _call_wsgi(app, environ, path: str, body: bytes):
    """같은 요청을 다른 앱·경로로 한 번 더 부른다(본문만 바꿔서) — (상태 번호, 머리글, 본문)."""
    env = dict(environ)
    env["PATH_INFO"] = path
    env["wsgi.input"] = io.BytesIO(body)
    env["CONTENT_LENGTH"] = str(len(body))
    env["CONTENT_TYPE"] = "application/json"
    env["HTTP_ACCEPT"] = "application/json, text/event-stream"
    st: dict = {}

    def sr(status, headers, exc_info=None):
        st["status"], st["headers"] = status, list(headers)
        return lambda _d: None
    it = app(env, sr)
    try:
        data = b"".join(it)
    finally:
        if hasattr(it, "close"):
            it.close()
    try:
        code = int(str(st.get("status", "500"))[:3])
    except ValueError:
        code = 500
    return code, st.get("headers", []), data


def _no_constant(c):
    raise ValueError(f"JSON 이 아닌 값: {c}")


def _read_body(environ) -> bytes:
    stream = environ.get("wsgi.input")
    try:
        n = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        n = 0
    return stream.read(n) if stream is not None and 0 < n <= _MCP_MAX else b""


def _mcp_not_ready(body, start_response, oid: str):
    """기관 내규가 이 서버에 아직 없을 때 MCP 요청마다 '먼저 불러오라'는 도구 결과(isError)를 돌려준다."""
    text = (f"이 서버에 {oid} 내규가 아직 준비되지 않았습니다. 먼저 list_regulations(agency=\"{oid}\") 로 내규를 불러온 뒤 "
            "같은 도구를 같은 인자로 다시 부르세요.")
    out = []
    for m in (body if isinstance(body, list) else [body]):
        if not isinstance(m, dict) or "id" not in m:
            continue
        if m.get("method") == "tools/call":
            out.append({"jsonrpc": "2.0", "id": m["id"], "result": {"content": [{"type": "text", "text": text}], "isError": True}})
        else:
            out.append({"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32002, "message": text}})
    if not out:
        start_response("202 Accepted", [("Content-Length", "0"), ("Cache-Control", "no-store")])
        return [b""]
    return _json(start_response, "200 OK", json.dumps(out if isinstance(body, list) else out[0], ensure_ascii=False))


def _jload(data: bytes):
    try:
        return json.loads(data.decode("utf-8"), parse_constant=_no_constant) if data else None
    except (ValueError, UnicodeDecodeError, RecursionError):   # 깨진 JSON·아주 깊은 중첩 — 에이전트가 Parse error 로 답한다
        return None


class AgentMount:
    """에이전트 주소만 에이전트 앱으로 보내고 나머지는 내규똑똑 앱이 받는 WSGI 미들웨어."""

    def __init__(self, main_wsgi):
        self.main = main_wsgi

    def __call__(self, environ, start_response):
        path = environ.get("PATH_INFO", "") or ""
        if path.startswith("/_mcp/") or re.match(r"^/(?:api/)?regs/mcp(?:/|$)", path):   # 내부 경로·없앤 옛 주소
            return _json(start_response, "404 NOT FOUND", '{"success":false,"error":"없는 주소입니다. MCP 주소는 /mcp 입니다."}')
        m = _MCP_ORG_PATH.match(path)
        if m:                                            # /mcp/기관코드 → /mcp?org=기관코드(주소의 기관이 앞서게)
            qs = environ.get("QUERY_STRING") or ""
            path = m.group(1)
            environ = dict(environ, PATH_INFO=path, QUERY_STRING=f"org={m.group(2).upper()}" + (f"&{qs}" if qs else ""))
        if (environ.get("REQUEST_METHOD") or "").upper() == "POST" and _MCP_PATHS.match(path):
            return self._mcp(environ, start_response)
        return self._agent(environ, start_response)

    # ── 하나로 합친 MCP ────────────────────────────────────────────────────
    def _target(self, m, regs: set) -> str:
        """메시지 하나를 받을 쪽 — 조회 도구(이름이 같은 에이전트 도구 search_regulations·get_regulation·list_regulations·
        search·fetch 도 내규똑똑 것으로)는 regs, 연결·도구 목록은 둘 다(both), 나머지는 에이전트."""
        if not isinstance(m, dict):
            return "agent"
        method = m.get("method")
        if method == "tools/call":
            p = m.get("params") if isinstance(m.get("params"), dict) else {}
            name = p.get("name")
            if isinstance(name, str) and name in RETIRED_TOOLS:
                return "retired"
            return "regs" if isinstance(name, str) and name in regs else "agent"   # 이름이 글이 아니면 에이전트가 Invalid params 로
        if method in ("initialize", "tools/list"):
            return "both"
        return "regs" if method in _REGS_METHODS else "agent"

    def _send(self, environ, which: str, body: bytes):
        if which == "regs":
            return _call_wsgi(self.main, environ, _regs_path(), body)
        return _call_wsgi(self._agent, environ, "/mcp", body)

    def _both(self, environ, m):
        """initialize·tools/list — 두 쪽 답을 합친다(에이전트가 막으면(출처·토큰·호출 상한) 그 답 그대로)."""
        body = json.dumps(m, ensure_ascii=False).encode("utf-8")
        ac, ah, ad = self._send(environ, "agent", body)
        a = _jload(ad)
        if ac != 200 or not isinstance(a, dict) or "result" not in a:
            return ac, ah, ad
        rc, _rh, rd = self._send(environ, "regs", body)
        r = _jload(rd)
        if rc != 200 or not isinstance(r, dict) or not isinstance(r.get("result"), dict):
            return ac, ah, ad
        ar, rr = a["result"], r["result"]
        if m.get("method") == "tools/list":
            mine = rr.get("tools") or []
            names = {t.get("name") for t in mine}
            ar = {**ar, "tools": [t for t in mine + [t for t in ar.get("tools") or [] if t.get("name") not in names]
                                  if t.get("name") not in RETIRED_TOOLS]}
        else:
            info = rr.get("serverInfo") or {}
            org_url = "org=" in (environ.get("QUERY_STRING") or "")
            ar = {**ar,
                  "capabilities": {**(rr.get("capabilities") or {}), **(ar.get("capabilities") or {})},
                  "serverInfo": {**(ar.get("serverInfo") or {}),
                                 # 기관 주소(/mcp/기관코드·?org=)면 그 기관 이름(c0046-regulations), 아니면 reg-agent
                                 "name": (info.get("name") if org_url else "") or "reg-agent",
                                 # 커넥터 이름은 ‘내규똑똑’ — 기관 세부 주소면 ‘내규똑똑 — ○○ 내규’
                                 "title": (info.get("title") if org_url else "") or "내규똑똑"},
                  "instructions": (f"{rr.get('instructions', '')}\n\n[제·개정·점검 도구]\n{ar.get('instructions', '')}\n"
                                   "내규 조회(검색·조문·별표·서식·목록·전문)는 위 조회 도구를 쓰세요. "
                                   "다른 기관 내규를 고칠 때는 조회 도구(agency)로 현행 조문을 읽거나 alio_get_regulation 을 쓰고, "
                                   "amend_regulation·check_regulation·enact_regulation 도 agency(기관명·기관코드)를 받습니다 — 다른 기관 규정은 agency 와 regulation(규정명)만 주면 그 기관 알리오 공시본으로 개정·점검합니다. "
                                   "‘개정안 서류(세트) 만들어 줘’는 직접 문서를 쓰지 말고 amend_regulation(제정은 enact_regulation)의 download 링크(한글 hwpx 문서 세트)를 주세요.").strip()}
        return 200, ah, json.dumps({**a, "result": ar}, ensure_ascii=False).encode("utf-8")

    def _mcp(self, environ, start_response):
        try:
            n = int(environ.get("CONTENT_LENGTH") or 0)
        except ValueError:
            n = 0
        stream = environ.get("wsgi.input")
        if n > _MCP_MAX:
            raw = b"x" * (_MCP_MAX + 1)                  # 읽지 않고 413 으로(아래에서 에이전트가 답한다)
        elif n > 0:
            raw = stream.read(n) if stream else b""
        elif environ.get("wsgi.input_terminated") and stream:
            raw = stream.read(_MCP_MAX + 1)
        else:
            raw = b""
        body = _jload(raw) if len(raw) <= _MCP_MAX else None
        msgs = body if isinstance(body, list) else [body]
        regs = _regs_tool_names()
        targets = [self._target(m, regs) for m in msgs] if body is not None and msgs else ["agent"]
        if body is None or (isinstance(body, list) and not body) or set(targets) == {"agent"}:
            if n > _MCP_MAX:                             # 너무 큰 본문 — 에이전트가 읽지 않고 413 으로 답한다
                return self._agent(environ, start_response)
            env = dict(environ, **{"wsgi.input": io.BytesIO(raw), "CONTENT_LENGTH": str(len(raw))})
            return self._agent(env, start_response)
        if set(targets) == {"regs"}:
            env = dict(environ, **{"wsgi.input": io.BytesIO(raw), "CONTENT_LENGTH": str(len(raw)), "PATH_INFO": _regs_path()})
            return self.main(env, start_response)
        out, cors = [], []
        for m, t in zip(msgs, targets):
            if t == "retired":
                if "id" not in m:                        # 알림이면 답하지 않는다
                    continue
                name = m["params"]["name"]
                out.append({"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32602, "message": f"모르는 도구: {name} — 내규똑똑에서 뺀 도구입니다. "
                            + ("search_regulations·get_article 을 쓰세요." if name in ("search", "fetch") else
                               "amend_regulation(개정)·search_regulations(조회)를 쓰세요.")}})
                continue
            if t == "both":
                code, hdrs, data = self._both(environ, m)
            else:
                code, hdrs, data = self._send(environ, t, json.dumps(m, ensure_ascii=False).encode("utf-8"))
            if not cors:
                cors = [(k, v) for k, v in hdrs if k.lower().startswith("access-control-") or k.lower() == "vary"]
            if code not in (200, 202) and not isinstance(body, list):
                start_response(f"{code} ERROR", [(k, v) for k, v in hdrs if k.lower() != "content-length"]
                               + [("Content-Length", str(len(data)))])
                return [data]
            if isinstance(m, dict) and "id" not in m:     # 알림에는 답하지 않는다(오류가 나도)
                continue
            obj = _jload(data)
            if isinstance(obj, dict) and "error" in obj and isinstance(m, dict) and "id" in m and obj.get("id") is None:
                obj["id"] = m["id"]                      # 상태 오류(429 등)는 id 가 비어 온다 — 묶음 안에서 어느 요청인지 알게
            if obj is not None:
                out.append(obj)
        if not out:
            start_response("202 Accepted", [("Cache-Control", "no-store"), ("Content-Length", "0")] + cors)
            return [b""]
        res = out if isinstance(body, list) else out[0]
        txt = json.dumps(res, ensure_ascii=False)
        try:
            txt.encode("utf-8")
        except UnicodeEncodeError:
            txt = json.dumps(res)
        acc = (environ.get("HTTP_ACCEPT") or "")
        if "text/event-stream" in acc and "application/json" not in acc and "*/*" not in acc:
            data, ctype = f"event: message\ndata: {txt}\n\n".encode("utf-8"), "text/event-stream"
        else:
            data, ctype = txt.encode("utf-8"), "application/json"
        start_response("200 OK", [("Content-Type", ctype), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"),
                                  ("X-Content-Type-Options", "nosniff")] + cors)
        return [data]

    # ── 에이전트 주소 ──────────────────────────────────────────────────────
    def _agent(self, environ, start_response):
        path = environ.get("PATH_INFO", "") or ""
        env = environ
        if path.startswith(PREFIX + "/api/"):
            sub = path[len(PREFIX):]
            if not _ALLOW.match(sub):
                return _json(start_response, "404 NOT FOUND", '{"success":false,"error":"없는 주소입니다."}')
            env = dict(environ)
            env["SCRIPT_NAME"] = (environ.get("SCRIPT_NAME", "") or "") + PREFIX
            env["PATH_INFO"] = sub
        elif not _ROOT_PATHS.match(path):
            return self.main(environ, start_response)
        app = _load()
        if app is None:
            return _json(start_response, "503 SERVICE UNAVAILABLE",
                         '{"success":false,"error":"규정 제·개정 에이전트를 불러오지 못했습니다. 관리자에게 알려 주세요."}')
        # 화면에서 고른 기관(쿠키 ng_org, MCP 는 ?org=)이 있으면 그 기관 내규로 답한다(naegyu_orgs)
        import naegyu_orgs as _o
        oid = _o.agent_org(environ)
        # 기관 내규가 필요 없는 요청(살아 있나 확인·연결 안내 화면·CORS 사전 확인)은 새 서버가 기관 내규를 채우는 것을 기다리지 않는다
        method = (environ.get("REQUEST_METHOD") or "GET").upper()
        doc = path.startswith("/api/mcp/doc/")
        if doc:                                          # 문서 내려받기 링크 — 링크에 적힌 기관(?org=)으로만 만든다(쿠키·다른 탭 기관이 아니라)
            from urllib.parse import parse_qs
            oid = _o.valid_id((parse_qs(environ.get("QUERY_STRING") or "").get("org") or [""])[0])
            oid = "" if not oid or oid == _o.bundled_id() else oid
        elif oid and (path == PREFIX + "/api/ping" or (method in ("GET", "HEAD", "OPTIONS") and not path.startswith(PREFIX + "/api/"))):
            oid = ""
        if oid:
            if not _o.ready(oid) and not _o.warm(oid):         # 다른 서버가 KV 에 남긴 것이 있으면 그 자리에서 불러온다
                if path.startswith(PREFIX + "/api/"):
                    return _json(start_response, "409 CONFLICT",
                                 '{"success":false,"org_not_ready":true,"error":"기관 내규를 준비하는 중입니다. 잠시 뒤 다시 시도하세요."}')
                if method == "POST":                     # MCP 제·개정 도구 호출 — 저장소 내규로 대신 답하지 않는다(연결·목록은 그대로)
                    raw = _read_body(env)
                    env = dict(env, **{"wsgi.input": io.BytesIO(raw), "CONTENT_LENGTH": str(len(raw))})
                    msgs = _jload(raw)
                    if any(isinstance(m, dict) and m.get("method") == "tools/call"
                           for m in (msgs if isinstance(msgs, list) else [msgs])):
                        return _mcp_not_ready(msgs, start_response, oid)
                if doc:
                    data = "이 서버에 기관 내규가 아직 준비되지 않았습니다. 잠시 뒤 링크를 다시 여세요.".encode("utf-8")
                    start_response("503 SERVICE UNAVAILABLE", [("Content-Type", "text/plain; charset=utf-8"),
                                                               ("Content-Length", str(len(data))), ("Retry-After", "20")])
                    return [data]
            else:
                env = dict(env, **{"naegyu.org": oid})   # 문서 링크에 기관을 적도록(mcp_server.core)
                return _o.agent_call(oid, lambda: list(app.wsgi_app(env, start_response)))
        return _o.agent_call_bundled(lambda: list(app.wsgi_app(env, start_response)))


def install(app) -> None:
    """내규똑똑 Flask 앱에 에이전트 주소를 붙인다."""
    if _load() is not None:      # 시작할 때 미리 불러온다(데이터를 읽기 전 캐시 모양을 기관 선택용으로 남긴다)
        try:
            import naegyu_orgs
            naegyu_orgs.agent_install()
        except Exception as e:      # noqa: BLE001 — 기관 선택만 못 쓸 뿐 나머지는 돈다
            print(f"[naegyu] 에이전트 기관 전환 준비 실패: {type(e).__name__}: {e}")
    app.wsgi_app = AgentMount(app.wsgi_app)


def status() -> dict:
    return {"loaded": _state["app"] is not None, "error": _state["error"]}
