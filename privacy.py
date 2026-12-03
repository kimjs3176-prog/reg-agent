"""개인정보를 다루지 않기 — 사용자가 적은 글에서 개인정보 형태를 가린다.

AI(외부 API)로 보내는 글, 서버 로그에 남는 글은 이 함수를 거친다. 규정 개정 작업에 쓰는 금액·날짜·조문 번호는
건드리지 않도록 틀린 판정이 드문 형태만 고른다(주민·외국인등록번호, 휴대·유선 전화, 이메일, 카드번호, 여권번호).
"""
import re

_PII = [
    ("주민등록번호", re.compile(r"(?<!\d)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\s*[-–]?\s*[1-8]\d{6}(?!\d)")),
    ("카드번호", re.compile(r"(?<!\d)\d{4}[- ]\d{4}[- ]\d{4}[- ]\d{3,4}(?!\d)")),
    ("전화번호", re.compile(r"(?<![\d-])(?:\+82[-\s]?)?0(?:1[016789]|2|[3-6][1-5]|70|50\d?)[-.\s)]\s?\d{3,4}[-.\s]\d{4}(?![\d-])")),
    ("전화번호", re.compile(r"(?<!\d)01[016789]\d{7,8}(?!\d)")),
    ("이메일", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("여권번호", re.compile(r"(?<![A-Za-z\d])[MSRODGmsrodg]\d{8}(?![A-Za-z\d])")),
]


def mask_pii(text):
    """개인정보 형태를 '[전화번호 가림]' 처럼 바꾼다. 문자열이 아니면 그대로."""
    if not isinstance(text, str) or not text:
        return text
    for label, rx in _PII:
        text = rx.sub(f"[{label} 가림]", text)
    return text


def has_pii(text) -> bool:
    return isinstance(text, str) and any(rx.search(text) for _, rx in _PII)


def log_safe(text) -> str:
    """로그에 남길 글 — 사용자가 적은 내용 대신 길이만."""
    return f"<{len(text or '')}자>" if text else "<빈 글>"
