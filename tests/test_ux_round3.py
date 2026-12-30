# 화면 3차 개선: 같은 화면은 한 이름(내규 등록), 개발자용 문구는 접기, 쉬운 말
import re
from pathlib import Path

from test_naegyu_orgs import OID, fake_alio, ng  # noqa: F401  (픽스처)

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "index.html").read_text(encoding="utf-8")
UP = (ROOT / "upload.html").read_text(encoding="utf-8")


def test_register_screen_has_one_name():
    assert "내규 업로드" not in HTML and "개정 내규 업로드" not in UP
    assert '<h1 class="hd-t">내규 등록</h1>' in UP and HTML.count("</span>내규 등록</a>") == 2


def test_developer_words_only_in_admin_note():
    """커밋·저장소·명령어는 ‘관리자용 안내’(admNote) 안에서만 보인다."""
    js = UP[UP.index("async function loadStatus("):UP.index("/* fetch names for datalist */")]
    js = re.sub(r"/\*.*?\*/|//[^\n]*", "", js, flags=re.S)
    outside = re.sub(r"admNote\(.*?\)(?=\+'</div></div>'|\s*\+'<button)", "", js, flags=re.S)
    assert js.count("admNote(") == 4 and "admNote(" not in outside
    assert not re.search(r"커밋|푸시|저장소|regulations/|run_local|Vercel", outside)


def test_plain_words():
    for w in ("조문 매칭`", ">매칭 조문", ">CSV<", "CSV 저장<"):
        assert w not in HTML, w
    assert HTML.count(">엑셀로 저장<") == 3


def test_law_mode_hides_regulation_tools():
    assert 'body[data-app="law"] .scope-tools .lookup-tool{display:none;}' in HTML


def test_generic_deployment_has_no_register_screen(ng, fake_alio, monkeypatch):
    """범용 내규똑똑(기관을 골라 공시 내규를 쓰는 화면)에는 내규 등록이 없다."""
    c = ng.app.test_client()
    assert '"upload": true' in c.get("/").get_data(as_text=True) and c.get("/upload").status_code == 200
    c.set_cookie("ng_org", OID)                                # 기관을 고른 화면
    assert '"upload": false' in c.get("/").get_data(as_text=True)
    assert c.get("/upload").status_code == 302 and c.post("/api/regs/upload", data={}).status_code in (403, 409)   # 409: 아직 내규를 받는 중
    monkeypatch.setenv("NAEGYU_REQUIRE_ORG", "1")               # 범용 배포, 기관 고르기 전
    c = ng.app.test_client()
    assert '"upload": false' in c.get("/").get_data(as_text=True)
    assert c.get("/upload").headers["Location"] == "/" and c.post("/api/regs/upload", data={}).status_code == 409
    assert "classList.add('no-upload')" in c.get("/").get_data(as_text=True)
    assert '.no-upload a[href="/upload"]{display:none!important;}' in HTML
