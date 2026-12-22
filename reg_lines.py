"""한 줄로 이어진 조문(“① … ② … 1. … 2. … 가. … 나. …”)을 항·호·목마다 줄로 나눈다.

조회 자료의 조문은 빈칸으로 이어진 한 줄이라, 이를 그대로 고쳐 개정안에 넣으면 현행(줄마다 항·호)과 맞대어지지 않는다.
번호가 차례대로 이어질 때만 나눈다 — 날짜(“2023. 12. 28.”)나 인용(“제1항 및 ②”)을 항·호로 잘못 자르지 않게.
"""
import re

_HANG = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
_MOK = "가나다라마바사아자차카타파하"


def _seq(s: str, marks) -> list:
    """marks(k) = k번째 표시의 정규식 → 차례대로 이어지는 자리. 첫 표시가 없으면 빈 목록."""
    out, at, k = [], 0, 0
    while True:
        rx = marks(k)
        m = rx.search(s, at) if rx else None
        if not m:
            return out
        out.append(m.start(1))
        at, k = m.end(1), k + 1


def _cut(s: str, pos: list) -> list:
    pos = [p for p in pos if s[:p].strip()]
    return [x.strip() for x in (s[a:b] for a, b in zip([0] + pos, pos + [len(s)])) if x.strip()]


_RX_HANG = [re.compile(r"(?:^|(?<=[.。>＞)）\]］〕])\s*|(?<=\s))(" + c + r")(?!\s*(?:[.,，·~∼①-⑳]|항|및\s|내지|또는\s|[와과의은는]\s))") for c in _HANG]
_RX_HO = [re.compile(r"(?:^|(?<=\s)(?<!\d\.\s))(" + str(n) + r"\s?\.)(?=\s*[^\s.])(?!\s*\d{1,2}\s?\.)") for n in range(1, 61)]
_RX_MOK = [re.compile(r"(?:^|(?<=\s))(" + c + r"\s?\.)(?=\s*\S)") for c in _MOK]


_LEAD_HO = re.compile(r"(?:각|다음)\s*(?:각\s*)?호|다음|아래")
_LEAD_MOK = re.compile(r"(?:각|다음)\s*(?:각\s*)?목|다음|아래")
_HO_1 = re.compile(r"[.。:：)）>＞\]］〕]\s+(?=1\s?\.\s*[^\d\s.])")          # 이끄는 말이 없어도 문장이 끝난 뒤의 “1.”


def _sub(s: str, lead, first, rxs) -> list:
    """s 안의 호(목) 자리 — 이끄는 말(“다음 각 호”) 뒤나 문장이 끝난 자리에서 시작해 둘 이상 이어질 때만."""
    m = lead.search(s)
    st = m.end() if m else (first.search(s).end() if first and first.search(s) else None)
    if st is None:
        return []
    pos = _seq(s[st:], lambda k: rxs[k] if k < len(rxs) else None)
    return [p + st for p in pos] if len(pos) > 1 else []


def split_clauses(text: str) -> str:
    out = []
    for ln in str(text or "").split("\n"):
        for h in _cut(ln, _seq(ln, lambda k: _RX_HANG[k] if k < len(_RX_HANG) else None)) or [ln]:
            for x in _cut(h, _sub(h, _LEAD_HO, _HO_1, _RX_HO)):
                body = re.match(r"\d{1,2}\s?\.\s*", x)                      # 호 안에서는 이끄는 말 없이도 “가. … 나. …”가 목이다
                at = body.end() if body else 0
                mok = _seq(x[at:], lambda k: _RX_MOK[k] if k < len(_RX_MOK) else None) if body else None
                out += _cut(x, [p + at for p in mok] if body and len(mok) > 1 else [] if body else _sub(x, _LEAD_MOK, None, _RX_MOK))
    return "\n".join(out)


_ART_IN = re.compile(r"(?<=[.。>＞)）\]］])[^\S\n]+(?=제\s*(\d+)\s*조(?:\s*의\s*\d+)?\s*[(（][^()（）\n]{1,40}[)）])")
_ART_HEAD = re.compile(r"^[^\S\n]*제\s*(\d+)\s*조(?:\s*의\s*\d+)?\s*[(（]", re.M)
_CHAP_IN = re.compile(r"(?:(?<=[.。>＞)）\]］])|(?<=^))[^\S\n]*(제\s*\d+\s*[장절]\s*[가-힣·\s]{1,24}?)[^\S\n]+(?=제\s*\d+\s*조(?:\s*의\s*\d+)?\s*[(（])", re.M)
_ADD_IN = re.compile(r"(?<=[.。>＞)）\]］])[^\S\n]+(부\s*칙)(?=[^\S\n]+(?:이\s|제\s*1\s*조|[<＜(（①]))")


def split_text(text: str) -> str:
    """한 줄로 이어 쓴 규정 전문(“제1조(목적) … 한다. 제2조(정의) …  부칙 이 규정은 …”)을 조·부칙·항·호마다 줄로 나눈다."""
    s = _CHAP_IN.sub(lambda m: "\n" + m.group(1) + "\n", str(text or ""))
    out, at, prev = [], 0, 0
    heads = {m.start(): int(m.group(1)) for m in _ART_HEAD.finditer(s)}
    for m in sorted([*_ART_IN.finditer(s), *_ART_HEAD.finditer(s)], key=lambda m: m.start()):
        n = int(m.group(1))
        if m.start() in heads and m.re is _ART_HEAD:
            prev = n
        elif prev <= n <= prev + 5:                     # 차례가 이어질 때만 새 조 — 건너뛴 번호는 다른 규정·법령을 인용한 것
            out += [s[at:m.start()], "\n"]
            at, prev = m.end(), n
    s = "".join(out) + s[at:]
    s = _ADD_IN.sub(r"\n\1\n", s)
    return "\n".join(split_clauses(ln) for ln in s.strip("\n").split("\n"))
