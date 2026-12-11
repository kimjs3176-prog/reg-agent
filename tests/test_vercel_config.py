"""Vercel 배포 설정: 함수 실행 시간 상한이 원격 MCP 응답 제한(엔진 40초·수치 비교 45초)보다 넉넉하고,
함수가 실행 중에 읽는 파일(내규 원문·엔진·인증서 등)이 함수에 함께 실린다."""
import fnmatch
import json
import os
import pathlib
import shutil
import subprocess

import pytest

from mcp_server import core, engine

ROOT = pathlib.Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))


def test_function_max_duration_covers_mcp_limits():
    assert "framework" in CFG and CFG["framework"] is None  # API 파일 관례와 정적 빌드를 함께 사용
    assert "builds" not in CFG                      # 옛 builds 와 functions 는 함께 쓸 수 없다(Vercel)
    fn = CFG["functions"]["api/index.py"]
    assert fn["maxDuration"] >= max(engine.HTTP_TIMEOUT, core.COMPARE_BUDGET) + 10


def test_runtime_files_are_included():
    pats = CFG["functions"]["api/index.py"]["includeFiles"].strip("{}").split(",")
    need = ["assets/reg_agent.js", "certs/law_go_kr_intermediate.pem", "mcp_server/engine_core.js",
            "mcp_server/engine.mjs", "org_config.json", "regulations_manifest.json",
            "regulations_vectors.json", "regulations_vectors.bin"]
    # Earlier tests can create regulations/.backup; use a real, public runtime document.
    docs = sorted(p for p in (ROOT / "regulations").glob("*/index.html")
                  if p.is_file() and not p.parent.name.startswith("."))
    assert docs, "expected at least one bundled regulation document"
    need.append(docs[0].relative_to(ROOT).as_posix())
    for f in need:
        assert (ROOT / f).exists(), f
        assert any(fnmatch.fnmatch(f, p.replace("/**", "/*")) or f == p for p in pats), f


def test_static_asset_routes_resolve_before_function():
    routes = CFG["routes"]
    filesystem = routes.index({"handle": "filesystem"})
    dynamic = next(i for i, route in enumerate(routes) if route.get("src") == "/(.*)")
    header, filesystem_route, not_found = routes[filesystem - 1:filesystem + 2]
    assert filesystem_route == {"handle": "filesystem"}
    assert header == {
        "src": "/assets/(.*)", "headers": {"X-Content-Type-Options": "nosniff"}, "continue": True,
    }
    assert not_found == {"src": "/assets/(.*)", "status": 404}
    assert filesystem + 1 < dynamic
    for path in ("/api/(.*)", "/mcp/?", r"/\.well-known/(.*)"):
        route = next(route for route in routes[:filesystem] if route.get("src") == path)
        assert "dest" in route
    # /regulations is served statically like /assets: no "dest", the filesystem
    # handle answers staged files and unstaged ones (originals, prev) still
    # fall through to the function behind the org gate.
    reg_route = next(route for route in routes[:filesystem] if route.get("src") == "/regulations/(.*)")
    assert reg_route.get("continue") is True and "dest" not in reg_route
    assert reg_route["headers"]["Content-Security-Policy"].startswith("default-src 'self'")
    assert reg_route["headers"]["X-Content-Type-Options"] == "nosniff"


@pytest.mark.skipif(not shutil.which("node"), reason="Vercel asset staging requires Node.js")
def test_publish_only_explicit_public_assets(tmp_path):
    script = "scripts/stage_vercel_static.mjs"
    expected = {
        "assets/agent/reg_agent.css", "assets/agent/reg_agent.js",
        "assets/apple-touch-icon.png", "assets/favicon.svg", "assets/og.png", "assets/reg_agent.js",
        "regulations/감사규정/index.html", "regulations/감사규정/styles.css",
        "regulations/복무규정_시행세칙/bindata/BIN0001.png",
    }
    for path in {*expected, script}:
        dest = tmp_path / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, dest)
    # Must NOT be staged: originals, plain text, previous versions, dot-folders.
    for path in ("regulations/감사규정/original.hwpx", "regulations/감사규정/text.txt",
                 "regulations/감사규정/prev/old.txt", "regulations/.backup/secret.txt"):
        dest = tmp_path / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"must not be published")
    output = tmp_path / CFG["outputDirectory"]
    assert CFG["outputDirectory"] == "vercel-public"
    assert CFG["buildCommand"] == f"node {script}"
    output.mkdir()
    (output / "stale.txt").touch()
    (tmp_path / "org_config.json").touch()
    (tmp_path / "assets" / "private.txt").touch()

    subprocess.run(["node", script], cwd=tmp_path, check=True, timeout=15)
    assert {f.relative_to(output).as_posix() for f in output.rglob("*") if f.is_file()} == expected
    for path in expected:
        assert (output / path).read_bytes() == (ROOT / path).read_bytes()


def test_only_main_branch_deploys():
    """작업 브랜치(PR)마다 미리보기 배포가 생기지 않게 — main만 자동 배포(하루 100회 배포 한도)."""
    rules = CFG["git"]["deploymentEnabled"]
    assert rules.get("main") is True
    assert rules.get("**") is False                 # "**" 는 claude/… 처럼 / 가 든 이름도 막는다
    assert all(v is False for k, v in rules.items() if k != "main")
