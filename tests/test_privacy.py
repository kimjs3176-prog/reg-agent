"""개인정보를 다루지 않기 — 외부 AI 로 보내는 글·서버 로그·통계 방문자 ID 에 개인정보가 남지 않는다."""
import pathlib

import pytest

from privacy import has_pii, log_safe, mask_pii

ROOT = pathlib.Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("raw,label", [
    ("900101-1234567", "주민등록번호"), ("9001011234567", "주민등록번호"),
    ("010-1234-5678", "전화번호"), ("01012345678", "전화번호"), ("02-123-4567", "전화번호"), ("031)123-4567", "전화번호"),
    ("hong@koat.or.kr", "이메일"), ("1234-5678-9012-3456", "카드번호"), ("M12345678", "여권번호"),
])
def test_masks_pii(raw, label):
    out = mask_pii(f"담당 {raw} 입니다")
    assert raw not in out and f"[{label} 가림]" in out and has_pii(raw)


@pytest.mark.parametrize("text", [
    "제5조 일비는 20,000원으로 한다.", "1000000원", "2026. 1. 1. 시행", "2026-01-01", "제3조의2 제1항 제2호",
    "123-45-67890", "별표 1-2-3", "「국가공무원법」 제78조", "20261023",
])
def test_keeps_regulation_numbers(text):
    assert mask_pii(text) == text and not has_pii(text)


class _R:
    status_code = 200

    def __init__(self, j):
        self._j = j

    def json(self):
        return self._j


def test_gemini_call_gets_masked_text(monkeypatch):
    import naegyu_server as N
    sent = []
    monkeypatch.setattr(N.req_lib, "post", lambda url, **k: sent.append(k["json"]) or _R(
        {"candidates": [{"content": {"parts": [{"text": "ok"}]}, "finishReason": "STOP"}]}))
    N._ai_generate_once("gemini", "k", "gemini-2.5-flash", "시스템", "제 번호는 010-1234-5678, 900101-1234567 입니다")
    body = str(sent[0])
    assert sent and "010-1234-5678" not in body and "900101-1234567" not in body and "[전화번호 가림]" in body


def test_agent_ai_call_gets_masked_text(monkeypatch):
    import api_server as A
    sent = []
    monkeypatch.setattr(A.req_lib, "post", lambda url, **k: sent.append(k["json"]) or _R(
        {"content": [{"text": "ok"}], "stop_reason": "end_turn"}))
    txt, err = A._ai_generate("claude", "k", "claude-x", "시스템 hong@koat.or.kr", "연락처 010-9876-5432")
    body = str(sent[0])
    assert "010-9876-5432" not in body and "hong@koat.or.kr" not in body and "[이메일 가림]" in body


def test_logs_do_not_keep_query():
    src = (ROOT / "naegyu_server.py").read_text(encoding="utf-8")
    assert "print(f\"[search] '{query}'" not in src and "'{query}' 대상" not in src and "{q[:20]}" not in src
    assert log_safe("홍길동 010-1234-5678") == "<17자>"


def test_visitor_id_is_not_stored_raw(monkeypatch):
    import naegyu_server as N
    a = N._vid_anon("abcdefghijkl1234")
    assert a != "abcdefghijkl1234" and len(a) == 24 and a == N._vid_anon("abcdefghijkl1234")
    src = (ROOT / "naegyu_server.py").read_text(encoding="utf-8")
    assert src.count("    vid = _vid_anon(vid)") == 1      # 방문 기록만 방문자 번호를 받는다(검색어 기록은 없앰)


def test_page_says_no_personal_data_and_rotates_vid():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "개인정보를 수집하지 않습니다" in html and "개인정보(이름·주민번호·연락처)는 적지 마세요." in html
    assert "if(!/^[a-z0-9]{12,40}$/.test(v) || m!==mon){" in html
