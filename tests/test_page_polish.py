"""첫 화면 다듬기 — 기관이 없을 때 제목, 에이전트 첫 화면 순서."""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _title(brand):
    import naegyu_server
    path = str(ROOT / "index.html")
    body, _ = naegyu_server._org_page_render(path, ("t", brand), (("ORG_BRAND", brand),), "")
    page = body.decode("utf-8")
    return page[page.index("<title>") + 7:page.index("</title>")]


def test_title_has_no_dangling_dot_without_org():
    assert _title("") == "AI내규똑똑"
    assert _title("가나공단") == "AI내규똑똑 · 가나공단"


def test_instruction_box_comes_before_intro():
    js = (ROOT / "assets/reg_agent.js").read_text(encoding="utf-8")
    view = js[js.index("function raAgentView("):]
    assert view.index("raAgIn") < view.index("raIntroView()")
