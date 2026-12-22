"""첫 그림의 폭·배치 — 큰 스크립트가 돌기 전에 화면 종류가 정해져 있어야 내용이 밀리지 않는다."""
import pathlib
import re

H = (pathlib.Path(__file__).parents[1] / "index.html").read_text(encoding="utf-8")


def test_boot_script_runs_right_after_body():
    m = re.search(r'\n<body class="boot">\n<script>(.*?)</script>', H, re.S)
    assert m and "b.dataset.app=m" in m.group(1) and "_locPath()" in m.group(1)


def test_boot_always_ends():
    # 정상일 때 바로, 스크립트가 멈춰도 4초 뒤에는 내용이 보인다. 스크립트를 끈 브라우저에서도 보인다
    assert "document.body.classList.remove('boot','boot-hide');" in H
    assert re.search(r"setTimeout\(function\(\)\{ b\.classList\.remove\('boot','boot-hide'\); \}, 4000\)", H)
    assert "<noscript><style>.boot-hide .main{visibility:visible!important;}</style></noscript>" in H
