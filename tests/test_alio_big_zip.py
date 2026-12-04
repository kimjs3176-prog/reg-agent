"""별표·서식을 함께 묶은 큰 zip(국민건강보험공단 「직제규정 시행규칙」 > 25MB)도 받아 본문 파일을 읽는다."""
import io
import zipfile

import pytest


class _R:
    def __init__(self, body: bytes, size=None):
        self.status_code = 200
        self.headers = {"content-type": "application/octet-stream"}
        if size is not None:
            self.headers["content-length"] = str(size)
        self._b = body

    def iter_content(self, n):
        for i in range(0, len(self._b), n):
            yield self._b[i:i + n]

    def close(self):
        pass


def _zip(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_zip_body_file_preferred_over_bigger_annex(ra):
    import alio
    body = ra.build_hwpx([{"t": "p", "text": "직제규정 시행규칙\n제1조(목적) 이 규칙은 직제에 관한 사항을 정한다."}])
    annex = ra.build_hwpx([{"t": "p", "text": "별표 1 지사 현황\n" + "가나다라 " * 5000}])
    assert len(annex) > len(body)
    raw = _zip({"직제규정 시행규칙(일부개정).hwpx": body, "[별표 1] 지사 현황.hwpx": annex})
    t = alio.file_text("직제규정 시행규칙.zip", raw)
    assert "제1조(목적)" in t and "지사 현황" not in t


def test_download_cap_is_for_whole_file_not_25mb(monkeypatch):
    import alio
    big = b"PK\x03\x04" + b"\0" * (alio.MAX_FILE + 1024)           # 25MB 를 넘는 묶음도 받는다
    monkeypatch.setattr(alio._S, "request", lambda *a, **k: _R(big))
    _, raw = alio._request("GET", "/download/rulefiledown.json?fileNo=1", binary=True)
    assert len(raw) == len(big)


def test_too_big_is_final_not_retried(monkeypatch):
    import alio
    import naegyu_orgs as o
    n = {"calls": 0}

    def req(*a, **k):
        n["calls"] += 1
        return _R(b"", size=alio.MAX_DOWNLOAD + 1)
    monkeypatch.setattr(alio._S, "request", req)
    with pytest.raises(alio.AlioError) as e:
        alio._request("GET", "/download/rulefiledown.json?fileNo=1", binary=True)
    assert e.value.kind == "BIG" and n["calls"] == 1 and "MB" in str(e.value)
    assert not o._transient(e.value)                              # ‘읽지 못한 파일’로 바로(세 번 다시 받지 않음)
