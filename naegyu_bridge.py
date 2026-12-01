"""규정 제·개정 에이전트(이 저장소의 api_server)를 내규똑똑(naegyu_server) 화면과 같은 배포에 싣는다.

이 저장소는 원래 에이전트 MCP 서비스였고, 내규똑똑(내규·법령 조회 화면)을 더해 넓힌 서비스가 됐다.
첫 화면(/)과 내규·법령 조회 API 는 내규똑똑이, 아래 주소는 에이전트가 받는다.

    /mcp, /api/mcp, /api/mcp/doc/…  → 에이전트 MCP(이미 등록한 커넥터 주소 그대로)
    /.well-known/…                   → 에이전트 MCP 안내(OAuth 메타데이터 등)
    /api/regagent/…                  → 에이전트 API(MCP 문서 내려받기 링크 등 예전 주소)
    /agent/api/…                     → 에이전트 API(내규똑똑 화면의 ‘내규 에이전트’ 탭 — 앞의 /agent 를 떼고 넘긴다)

내규똑똑의 내규 검색 MCP 는 /regs/mcp 에 있다(naegyu_mcp.py).
두 앱은 같은 내규 데이터(regulations/·regulations_manifest.json·regulations_vectors.*)와 기관 설정(org_config.json)을 쓴다.
"""
from __future__ import annotations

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


class AgentMount:
    """에이전트 주소만 에이전트 앱으로 보내고 나머지는 내규똑똑 앱이 받는 WSGI 미들웨어."""

    def __init__(self, main_wsgi):
        self.main = main_wsgi

    def __call__(self, environ, start_response):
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
        return app.wsgi_app(env, start_response)


def install(app) -> None:
    """내규똑똑 Flask 앱에 에이전트 주소를 붙인다."""
    _load()      # 시작할 때 미리 불러온다
    app.wsgi_app = AgentMount(app.wsgi_app)


def status() -> dict:
    return {"loaded": _state["app"] is not None, "error": _state["error"]}
