"""잘못된 주소 — 사람에게는 첫 화면으로 가는 안내, 프로그램에는 짧은 글."""
import pytest


@pytest.fixture()
def site():
    import naegyu_server
    return naegyu_server.app.test_client()


def test_html_for_browser(site):
    r = site.get("/ZZZZ", headers={"Accept": "text/html,*/*"})
    assert r.status_code == 404 and r.mimetype == "text/html"
    assert 'href="/"' in r.get_data(as_text=True)


def test_plain_for_others(site):
    assert site.get("/ZZZZ", headers={"Accept": "*/*"}).mimetype == "text/plain"
    assert site.get("/wp-login.php", headers={"Accept": "text/html"}).mimetype == "text/plain"
