"""구형 HWP(바이너리, HWP 5.0) → HWPX 변환.

HWP 는 OLE 복합 문서라 본문을 바로 읽지 못한다. 한컴 공개 문서 구조를 따른 neolord0/hwp2hwpx
(Java, Apache-2.0)로 HWPX 로 바꾸면, HWPX 원본과 같은 변환기(api_server._hwpx_blocks)로
조문·표 구조를 살려 본문을 만들 수 있다(본문 추출 텍스트보다 구조가 정확하다).

변환기 찾기(먼저 찾은 것):
  1. 환경변수 HWP2HWPX_CMD — '<명령> <입력> <출력>' 꼴로 부를 명령(시험·자체 서버용)
  2. tools/hwp2hwpx/build/classpath.txt(또는 HWP2HWPX_HOME) + java — tools/hwp2hwpx/build.sh 로 만든다
변환기가 없으면(Vercel 등) available() 이 False 이고, 부르는 쪽은 예전 방식(본문 추출·원본 보관)을 쓴다.
"""
import os
import shlex
import shutil
import subprocess
import tempfile
import zipfile
from io import BytesIO

_HERE = os.path.dirname(os.path.abspath(__file__))
_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"           # HWP 5.0 은 OLE 복합 문서


def _home() -> str:
    return os.environ.get("HWP2HWPX_HOME") or os.path.join(_HERE, "tools", "hwp2hwpx", "build")


def _cmd():
    c = (os.environ.get("HWP2HWPX_CMD") or "").strip()
    if c:
        return shlex.split(c)
    cp_file = os.path.join(_home(), "classpath.txt")
    java = shutil.which("java")
    if java and os.path.exists(cp_file):
        with open(cp_file, encoding="utf-8") as f:
            cp = f.read().strip()
        if cp:
            return [java, "-Dfile.encoding=UTF-8", "-cp", cp, "Hwp2HwpxCli"]
    return None


def available() -> bool:
    """HWP → HWPX 변환기를 쓸 수 있는가."""
    return _cmd() is not None


def is_hwp(raw: bytes) -> bool:
    return bool(raw) and raw[:8] == _OLE_MAGIC


def is_hwpx(raw: bytes) -> bool:
    """HWPX(OWPML zip) 인가 — 본문 섹션이 있어야 한다."""
    try:
        with zipfile.ZipFile(BytesIO(raw)) as z:
            names = set(z.namelist())
    except (zipfile.BadZipFile, OSError, ValueError):
        return False
    return any(n.startswith("Contents/section") and n.endswith(".xml") for n in names)


def hwp_to_hwpx(raw: bytes, timeout: int = 180) -> bytes:
    """HWP 바이트 → HWPX 바이트. 변환기가 없거나, HWP 가 아니거나, 결과가 HWPX 가 아니면 예외."""
    cmd = _cmd()
    if not cmd:
        raise RuntimeError("HWP→HWPX 변환기가 없습니다(tools/hwp2hwpx/build.sh)")
    if not is_hwp(raw):
        raise ValueError("HWP 5.0 문서가 아닙니다")
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, "in.hwp"), os.path.join(d, "out.hwpx")
        with open(src, "wb") as f:
            f.write(raw)
        try:
            p = subprocess.run(cmd + [src, dst], capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"HWP→HWPX 변환 시간 초과({timeout}초)")
        if p.returncode != 0 or not os.path.exists(dst):
            msg = (p.stderr or p.stdout or b"").decode("utf-8", "replace").strip().splitlines()
            raise RuntimeError("HWP→HWPX 변환 실패: " + (msg[-1] if msg else f"종료 코드 {p.returncode}"))
        with open(dst, "rb") as f:
            out = f.read()
    if not is_hwpx(out):
        raise RuntimeError("HWP→HWPX 변환 결과가 HWPX 형식이 아닙니다")
    return out


def hwpx_name(filename: str) -> str:
    """'규정(2023년도 7월).hwp' → '규정(2023년도 7월).hwpx'."""
    base, _ = os.path.splitext(filename or "document.hwp")
    return base + ".hwpx"
