"""글자 크기·모서리 값은 정한 단계만 쓴다 — 화면마다 0.5px 씩 다른 값이 다시 늘지 않게."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FONT = {"0", "11px", "12px", "13px", "14px", "15px", "16px", "18px", "20px", "24px", "30px"}
RADIUS = {"0", "4px", "10px", "16px", "24px", "999px", "50%"}          # 표시 · 단추/칸 · 카드 · 큰 판 · 알약 · 원


@pytest.mark.parametrize("name", ["index.html", "upload.html", "assets/agent/reg_agent.css"])
def test_only_scale_values(name):
    css = re.sub(r"/\*.*?\*/", "", (ROOT / name).read_text(encoding="utf-8"), flags=re.S)
    sizes = [v.replace("!important", "").strip() for v in re.findall(r"(?<![\w-])font-size:([^;}\"'`]+)", css)]
    sizes += re.findall(r"(?<![\w-])font:[^;}\"'`/]*?([\d.]+px)", css)
    bad = {v for v in sizes if re.fullmatch(r"[\d.]+(px)?", v)} - FONT
    assert not bad, f"정하지 않은 글자 크기: {sorted(bad)}"
    corners = [w for v in re.findall(r"border(?:-\w+-\w+)?-radius:([^;}\"'`]+)", css) for w in v.replace("!important", "").split()]
    bad = {w for w in corners if re.fullmatch(r"[\d.]+(px|%)?", w)} - RADIUS
    assert not bad, f"정하지 않은 모서리 값: {sorted(bad)}"


def test_radius_tokens_agree():
    """같은 이름의 모서리 토큰은 어디서나 같은 값 — 결과 카드와 옆 분류 카드가 다르게 보이던 것."""
    css = "".join((ROOT / n).read_text(encoding="utf-8") for n in ("index.html", "upload.html", "assets/agent/reg_agent.css"))
    assert set(re.findall(r"--radius-card:([^;}]+)", css)) == {"16px"}
    assert set(re.findall(r"--radius-ctl:([^;}]+)", css)) == {"10px"}


def test_korean_type_rules():
    """한글: 본문 크기 글자는 자간 0, 큰 제목도 -0.03em 까지. 제목·단추의 낱말은 줄 끝에서 쪼개지 않는다."""
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert re.search(r"h1,h2,h3,h4,button,[^{]*\{word-break:keep-all;overflow-wrap:break-word;\}", html)
    tight = [float(v) for v in re.findall(r"letter-spacing:-(0?\.\d+)em", html)]
    assert max(tight) <= 0.03
    # 글자 단위로 끊는 규칙은 띄어쓰기 없는 주소 칸(.mcp-url)에만
    both = (html + (ROOT / "upload.html").read_text(encoding="utf-8")).splitlines()
    assert not [ln[:80] for ln in both if "word-break:break-all" in ln and ".mcp-url" not in ln]


def test_formal_tone_in_screens():
    """화면 안내는 ‘-습니다’로 통일(‘-어요’를 섞지 않는다)."""
    for name in ("index.html", "upload.html", "assets/reg_agent.js"):
        s = (ROOT / name).read_text(encoding="utf-8")
        assert not re.findall(r"(?:있|했|넓|없)어요", s), name
