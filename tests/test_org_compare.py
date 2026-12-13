"""범용 내규똑똑 — 이전 판과 비교: ALIO 상세 페이지에 함께 올라온 예전 판 파일을 받아 현행본과 견준다."""
import io
import pathlib
import zipfile

import pytest

from test_naegyu_orgs import OID, _prep, fake_alio, ng  # noqa: F401 — 기관 흉내(fixture)를 같이 쓴다

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _older_hwpx() -> bytes:
    """저장소 보수규정 원본에서 낱말 하나를 바꾼 ‘이전 판’."""
    src = zipfile.ZipFile(io.BytesIO((ROOT / "regulations/보수규정/original.hwpx").read_bytes()))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        done = False
        for i in src.infolist():
            b = src.read(i)
            if not done and i.filename.startswith("Contents/section") and "지급한다".encode() in b:
                b, done = b.replace("지급한다".encode(), "지급하였다".encode(), 1), True
            z.writestr(i, b)
    assert done
    return out.getvalue()


@pytest.fixture
def two_versions(fake_alio, monkeypatch, tmp_path):  # noqa: F811
    import alio
    import naegyu_orgs as o
    monkeypatch.setattr(o, "ORG_ROOT", str(tmp_path))
    o._ctx.pop(OID, None)
    o._prev_files_cache.clear()
    old = _older_hwpx()
    cur = (ROOT / "regulations/보수규정/original.hwpx").read_bytes()
    files = {"1": cur, "11": old, "2": (ROOT / "regulations/재무회계규정/original.hwpx").read_bytes(), "3": b"\x00"}
    got = []

    def rule_files(r, deadline=None):
        if r["idx"] == "1":
            return [{"fileNo": "1", "fileName": "보수규정(2026년도 10월 23일 개정).hwpx"},
                    {"fileNo": "11", "fileName": "보수규정(2025년도 12월 15일 개정).hwpx"},
                    {"fileNo": "12", "fileName": "보수규정 신구대비표.hwpx"}]
        return [{"fileNo": r["idx"], "fileName": f"{r['title']}.hwpx" if r["idx"] != "3" else "깨진규정.bin"}]

    class _R:
        headers = {"content-type": "application/octet-stream"}

    def req(m, path, **k):
        no = path.rsplit("=", 1)[1]
        got.append(no)
        return _R(), files[no]
    monkeypatch.setattr(alio, "rule_files", rule_files)
    monkeypatch.setattr(alio, "pick_latest", lambda fs: fs[0] if fs else None)
    monkeypatch.setattr(alio, "_request", req)
    return got


def test_org_compare_with_alio_older_file(ng, two_versions):  # noqa: F811
    c = ng.app.test_client()
    c.set_cookie(key="ng_org", value=OID)
    assert _prep(c)["done"]
    doc = c.get("/api/internal/doc", query_string={"name": "보수규정"}).get_json()
    # 신구대비표는 이전 판이 아니다 — 본문 파일 하나만
    assert doc["prev"] == [{"i": 0, "revision": "2025년도 12월 15일 개정", "replaced_at": "", "alio": True}]
    assert c.get("/api/internal/doc", query_string={"name": "재무회계규정"}).get_json()["prev"] == []

    r = c.get("/api/internal/compare", query_string={"name": "보수규정"}).get_json()
    assert r["alio"] is True                             # 화면이 /api/org/compare 로 다시 부른다
    before = len(two_versions)
    d = c.get("/api/org/compare", query_string={"name": "보수규정", "i": "0"}).get_json()
    assert d["success"] and d["old"]["revision"] == "2025년도 12월 15일 개정"
    assert "지급하였다" in d["old"]["text"] and "지급하였다" not in d["new"]["text"]
    assert two_versions[before:] == ["11"]
    # 두 번째부터는 기관 폴더에 둔 본문을 쓴다(ALIO 를 다시 받지 않는다)
    c.get("/api/org/compare", query_string={"name": "보수규정"})
    assert two_versions[before:] == ["11"]
    assert c.get("/api/org/compare", query_string={"name": "재무회계규정"}).get_json()["versions"] == []
    assert c.get("/api/org/compare", query_string={"name": "없는규정"}).status_code == 404
    assert ng.app.test_client().get("/api/org/compare", query_string={"name": "보수규정"}).status_code == 400


def test_old_prepared_entry_lists_versions_on_demand(ng, two_versions):  # noqa: F811
    import json
    import os
    import naegyu_orgs as o
    c = ng.app.test_client()
    c.set_cookie(key="ng_org", value=OID)
    assert _prep(c)["done"]
    mp = os.path.join(o.org_dir(OID), "manifest.json")
    man = json.load(open(mp, encoding="utf-8"))
    for m in man:
        m.pop("alio_prev", None)                         # 이 기능 전에 준비한 기관
    json.dump(man, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
    o._ctx.pop(OID, None)
    doc = c.get("/api/internal/doc", query_string={"name": "보수규정"}).get_json()
    assert doc["prev"][0]["alio"] is True
    d = c.get("/api/org/compare", query_string={"name": "보수규정"}).get_json()
    assert d["success"] and d["versions"][0]["revision"] == "2025년도 12월 15일 개정"


def test_version_label_and_older_files():
    import alio
    assert alio.version_label("계약사무처리규정(2025년도 12월 23일 개정).hwp") == "2025년도 12월 23일 개정"
    assert alio.version_label("(191024) 감사규정.hwp") == "2019. 10. 24."
    assert alio.version_label("규정(20230627).hwp") == "2023. 6. 27."
    assert alio.version_label("규정(123456).hwp") == ""          # 날짜가 아닌 숫자
    assert alio.version_label("해외전문가 활용기준(11-01).hwp") == ""   # 기관 규정 번호
    assert alio.version_label("규정(개정 20200623).hwp") == "개정 2020. 6. 23."
    assert alio.version_label("규정(2024년 1월 개정).hwp") == "2024년 1월 개정"
    fs = [{"fileNo": "5", "fileName": "a(2025).hwp"}, {"fileNo": "3", "fileName": "a 신구대비표.hwp"},
          {"fileNo": "1", "fileName": "a(2020).hwp"}, {"fileNo": "4", "fileName": "a(2023).pdf"}, {"fileNo": "6", "fileName": "a.png"}]
    assert [f["fileNo"] for f in alio.older_files(fs, fs[0])] == ["4", "1"]


def test_page_calls_org_compare():
    s = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "if(d && d.alio){" in s and "fetch(`/api/org/compare?${qs}`)" in s


def test_compare_pdf_updates_only_selected_old_version_and_never_overwrites_current(ng, monkeypatch, tmp_path):  # noqa: F811
    import alio
    import naegyu_orgs as o

    monkeypatch.setattr(o, "ORG_ROOT", str(tmp_path))
    base = pathlib.Path(o.org_dir(OID))
    folder = base / "regulations" / "kara"
    (folder / "prev").mkdir(parents=True)
    text = "제1조(목적) 본문임원보수규정605-4이다. 2001년임원보수규정605-510월 1일"
    sample = "제1조(목적) 본문이다. 2001년10월 1일부터 적용한다."
    (folder / "text.txt").write_text(text, encoding="utf-8")
    (folder / "prev" / "alio-230428.txt").write_text("오래된 숫자 손실 본문", encoding="utf-8")

    o._write_json(str(base / "manifest.json"), [
        {"title": "임원보수규정", "slug": "kara", "orig_ext": ".pdf",
         "alio_prev": [{"fileNo": "230428", "fileName": "임원보수규정(2026.2.1.).pdf"}]}
    ])

    gets = []

    def download(method, path, **kwargs):
        assert method == "GET" and path.endswith("fileNo=230428")
        gets.append(path)
        return None, b"old-attachment"

    monkeypatch.setattr(alio, "_request", download)
    monkeypatch.setattr(o, "_file_conv", lambda N, title, fname, raw, meta: {"text": sample})
    # 원본을 보관하지 않은 경우 현행 판을 다시 다운로드하지 않고 끊긴 숫자를 추정하지 않는다.
    result, status = o.compare(None, OID, "임원보수규정", 0)
    assert status == 200 and "ALIO 원문을 대조" in result["warning"]
    assert result["old"]["text"] == sample
    assert len(gets) == 1

    (folder / "original.pdf").write_bytes(b"existing-public-original")
    result, status = o.compare(None, OID, "임원보수규정", 0)
    assert status == 200 and result["warning"] == ""
    assert result["new"]["text"] == result["old"]["text"] == sample
    assert len(gets) == 1
    assert (folder / "text.txt").read_text(encoding="utf-8") == text
    assert (folder / "prev" / "alio-230428.txt").read_text(encoding="utf-8") == "오래된 숫자 손실 본문"
