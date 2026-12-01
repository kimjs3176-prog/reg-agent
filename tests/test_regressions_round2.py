"""2차 회귀 점검: 법제처 TLS 묶음·원격 MCP 상한·서로게이트·본문 읽기·알림 비밀·금액 표기·원문 가져오기."""
import importlib.util
import io
import os
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

import certifi
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import api_server  # noqa: E402
import notation  # noqa: E402
import reg_import as ri  # noqa: E402
from mcp_server import core, remote  # noqa: E402


# ── 1. 법제처 TLS ──────────────────────────────────────────────────────────
def _seen_verify(monkeypatch):
    from requests.adapters import HTTPAdapter
    seen = {}

    def send(self, req, **kw):
        seen["verify"] = kw.get("verify")
        raise api_server.req_lib.exceptions.SSLError("x")
    monkeypatch.setattr(HTTPAdapter, "send", send)
    return seen


def test_law_bundle_used_even_with_requests_ca_bundle_env(monkeypatch):
    monkeypatch.setattr(api_server, "OC", "test")
    monkeypatch.setenv("REQUESTS_CA_BUNDLE", certifi.where())
    monkeypatch.setenv("CURL_CA_BUNDLE", certifi.where())
    seen = _seen_verify(monkeypatch)
    with pytest.raises(api_server.req_lib.exceptions.SSLError):
        api_server._law_get_xml("lawService.do", {"ID": "1"})
    assert seen["verify"] == api_server._LAW_SESSION.verify != certifi.where()
    seen.clear()
    with pytest.raises(Exception):
        api_server._law_get_json({"query": "x"})
    assert seen["verify"] == api_server._LAW_SESSION.verify


def test_law_bundle_includes_curl_ca_bundle(monkeypatch, tmp_path):
    corp = tmp_path / "corp.pem"
    corp.write_text(open(api_server._LAW_INTERMEDIATE, encoding="utf-8").read().replace("법제처", "사내컬"), encoding="utf-8")
    monkeypatch.delenv("REQUESTS_CA_BUNDLE", raising=False)
    monkeypatch.setenv("CURL_CA_BUNDLE", str(corp))
    assert "사내컬" in open(api_server._law_ca_bundle(), encoding="utf-8").read()


def test_law_bundle_reuses_file():
    assert api_server._law_ca_bundle() == api_server._law_ca_bundle()


def test_law_bundle_read_only_fs_falls_back(monkeypatch, tmp_path):
    import builtins
    real_open = builtins.open

    def ro_open(f, mode="r", *a, **k):
        if "w" in mode:
            raise OSError(30, "Read-only file system")
        return real_open(f, mode, *a, **k)
    monkeypatch.setattr(builtins, "open", ro_open)
    monkeypatch.setattr("tempfile.gettempdir", lambda: str(tmp_path / "none"))
    assert api_server._law_ca_bundle() == certifi.where()


# ── 2·4. 원격 MCP: 상한 표가 차도 새 사용자를 막지 않는다 / 본문을 끝까지 읽는다 ─────────────
@pytest.fixture
def mcp_client(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("MCP_TOKEN", raising=False)
    monkeypatch.delenv("MCP_HTTP", raising=False)
    monkeypatch.setattr(remote, "_RATE", {})
    return api_server.app.test_client()


def test_rate_table_full_does_not_block_new_client(mcp_client, monkeypatch):
    monkeypatch.setattr(remote, "_RATE_MAX", 50)
    body = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    for i in range(60):
        mcp_client.post("/mcp", json=body, headers={"X-Forwarded-For": f"198.51.100.{i}"})
    assert len(remote._RATE) <= 50
    r = mcp_client.post("/mcp", json=body, headers={"X-Forwarded-For": "203.0.113.9"})
    assert r.status_code == 200


def test_rate_ipv6_keyed_by_64(mcp_client, monkeypatch):
    monkeypatch.setenv("MCP_PER_MIN", "10")
    body = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    codes = [mcp_client.post("/mcp", json=body, headers={"X-Forwarded-For": f"2001:db8::{i:x}"}).status_code
             for i in range(12)]
    assert codes[:10] == [200] * 10 and codes[-1] == 429
    assert len(remote._RATE) == 1
    assert remote._rate_key("2001:db8:0:0:ffff::1") == "2001:db8::/64"
    assert remote._rate_key("::ffff:203.0.113.9") == "203.0.113.9"


def test_body_short_reads_are_joined(mcp_client):
    class Short(io.BytesIO):                         # WSGI 서버처럼 한 번에 7바이트씩만 준다
        def read(self, n=-1):
            return super().read(7 if n is None or n < 0 else min(n, 7))

        def read1(self, n=-1):
            return self.read(n)

        def readinto(self, b):
            d = self.read(len(b))
            b[:len(d)] = d
            return len(d)

    data = b'{"jsonrpc": "2.0", "id": 5, "method": "ping"}'
    r = mcp_client.post("/mcp", input_stream=Short(data), content_type="application/json",
                        headers={"Content-Length": str(len(data))})
    assert r.status_code == 200 and r.get_json()["id"] == 5


# ── 3. 모든 도구 입력의 서로게이트 ──────────────────────────────────────────
def test_call_scrubs_surrogates_for_every_tool(monkeypatch):
    got = {}
    name = next(n for n in core._BY if n in ("search_regulations", "search"))
    t = core._BY[name]
    monkeypatch.setitem(core._BY, name, t[:2] + ((lambda **k: got.update(k) or {"ok": 1}),) + t[3:])
    monkeypatch.setattr(core, "mcp_only", lambda: False)
    out = core._call(name, {"query": "\ud800여비"})
    assert not out["isError"]
    got["query"].encode("utf-8")
    assert got["query"].endswith("여비")


# ── 5. 알림 실패 문구에 webhook 주소를 남기지 않는다 ─────────────────────────
def test_watch_laws_hides_webhook_secret(tmp_path, monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location("watch_laws_r2", os.path.join(ROOT, "scripts", "watch_laws.py"))
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    import reg_agent as ra
    import requests
    monkeypatch.setattr(ra, "law_cite_index", lambda: {"가법": ["복무규정"]})
    monkeypatch.setattr(ra, "law_watch_diff", lambda prev, cur, idx: {"changes": [{"law": "가법"}], "snapshot": cur})
    monkeypatch.setattr(w, "collect", lambda a, b, names: ({"가법": {"ef": "20250101"}}, 0))
    monkeypatch.setattr(w, "report", lambda *a: "보고")

    def boom(url, **k):
        raise requests.exceptions.ConnectionError(f"HTTPSConnectionPool: Max retries exceeded with url: {url}")
    monkeypatch.setattr(requests, "post", boom)
    rc = w.main(["--state", str(tmp_path / "s.json"), "--webhook", "https://hooks.example/services/T0/B0/SECRETTOKEN"],
                look_law=lambda n: {}, look_rule=lambda n: {})
    out = capsys.readouterr().out
    assert rc == 4 and "SECRETTOKEN" not in out and "ConnectionError" in out


# ── 6. 붙여 쓴 금액 ────────────────────────────────────────────────────────
@pytest.mark.parametrize("s", ["20000원이내", "50000원인 경우", "금10000원정", "10000원마다", "300000원상당",
                               "20000원한도", "5000원대", "10000원이면"])
def test_money_attached_won_flagged(s):
    assert any(f["rule"] == "MONEY" for f in notation.check(s))


@pytest.mark.parametrize("s", ["2026 원장은 정한다.", "1000 원칙에 따라", "계약금 30,000원(금삼만원)"])
def test_money_spaced_won_not_flagged(s):
    assert not any(f["rule"] == "MONEY" for f in notation.check(s))


# ── 7. 원문 가져오기 ───────────────────────────────────────────────────────
HP = 'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section"'


def _hwpx(body):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("Contents/section0.xml", f"<hs:sec {HP}>{body}</hs:sec>")
    return b.getvalue()


def P(t):
    return f"<hp:p><hp:run><hp:t>{t}</hp:t></hp:run></hp:p>"


def TC(inner):
    return f'<hp:tc><hp:cellSpan colSpan="1" rowSpan="1"/><hp:subList>{inner}</hp:subList></hp:tc>'


def TBL(*rows):
    return "<hp:p><hp:run><hp:tbl>" + "".join(f"<hp:tr>{''.join(r)}</hp:tr>" for r in rows) + "</hp:tbl></hp:run></hp:p>"


def test_text_output_keeps_inner_table_rows():
    inner = TBL([TC(P("구분")), TC(P("한도"))], [TC(P("숙박비")), TC(P("월100만원"))])
    text = ri._blocks_to_text(ri._hwpx_blocks(_hwpx(TBL([TC(P("항목")), TC(P("기준") + inner)]))))
    lines = text.split("\n")
    assert "구분 | 한도" in lines and "숙박비 | 월100만원" in lines
    assert lines[0] == "항목 | 기준"


def test_nested_wrapper_tables_linear_time():
    body = TBL([TC(P("구분")), TC(P("금액"))], [TC(P("일비")), TC(P("2만원"))])
    for _ in range(20):
        body = TBL([TC(body)])
    t0 = time.time()
    blocks = ri._hwpx_blocks(_hwpx(body))
    assert time.time() - t0 < 1
    assert [b["rows"][1][1]["t"] for b in blocks if b["type"] == "table"] == ["2만원"]


@pytest.mark.parametrize("s", ["제59조 <삭제 2023.10.27.>", "제5조【목적】", "제5조 목적", "제2조 용어의 정의",
                               "제1조(목적)", "제3조 삭제", "제4조의2"])
def test_article_heading_forms(s):
    assert ri._ART_HEAD_RE.match(s)


@pytest.mark.parametrize("s", ["제3조 및 제4조의 개정규정은 2024년 1월 1일부터 시행한다.", "제5조에 따른 위원회",
                               "제5조 제1항에 따라", "제10조 단서에 따른다."])
def test_article_citations_are_body(s):
    assert not ri._ART_HEAD_RE.match(s)


@pytest.mark.parametrize("s", ["제2절차에 따라 처리한다.", "제1관리자는 다음 각 호를 지킨다.", "제3장비를 갖춘다.", "제2편의시설",
                               "제1장에서 정한 바에 따른다.", "제2장 및 제3장"])
def test_chapter_regex_rejects_body(s):
    assert not ri._CHAP_HEAD_RE.match(s)


@pytest.mark.parametrize("s", ["제1장총칙", "제1장 총칙", "제2절 위원회", "제3관", "제1장의2 보칙"])
def test_chapter_regex_accepts_headings(s):
    assert ri._CHAP_HEAD_RE.match(s)


def test_norm_key_nfc_and_slug_collision():
    t = "여비규정"
    assert ri.norm_key(unicodedata.normalize("NFD", t)) == ri.norm_key(t)
    man = [{"title": t, "slug": "여비규정"}]
    assert ri.slug_for(man, unicodedata.normalize("NFD", t)) == "여비규정"
    man = [{"title": "A/B규정", "slug": ri.reg_slug("A/B규정")}]
    assert ri.slug_for(man, "AB규정") == "AB규정_2"


def test_textbox_paragraphs_not_glued():
    xml = (f"<hs:sec {HP}><hp:p><hp:run><hp:t>앞글</hp:t></hp:run><hp:run><hp:rect><hp:drawText><hp:subList>"
           f"{P('글상자1')}{P('글상자2')}</hp:subList></hp:drawText></hp:rect></hp:run><hp:run><hp:t>뒷글</hp:t></hp:run></hp:p></hs:sec>")
    blocks = ri._xml_blocks(ET.fromstring(xml), "p", "tbl", "tr", "tc", {"t"}, {"lineBreak"})
    assert [b["text"] for b in blocks] == ["앞글", "글상자1", "글상자2", "뒷글"]
