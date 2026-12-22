"""한/글 HWP 5.0(바이너리)·PDF 본문 추출 — 외부 변환 엔진 없이.

HWP 5.0 은 OLE 복합 문서다. BodyText/Section{n} 스트림(대개 zlib raw deflate 압축) 안의
레코드 가운데 HWPTAG_PARA_TEXT(67)가 문단 글자(UTF-16LE)를 담는다. 표 셀의 문단도 같은
레코드로 차례대로 나오므로 문단 단위 줄 목록이면 조문 파싱에 충분하다.
참고: 한글과컴퓨터 「한글 문서 파일 형식 5.0」 공개 문서.
"""
from __future__ import annotations

import io
import re
import struct
import zlib

HWPTAG_PARA_TEXT = 16 + 51
HWPTAG_CTRL_HEADER = 16 + 55
# 본문 흐름이 아닌 컨트롤(머리말·꼬리말·각주·미주): 컨트롤 ID 는 4바이트 역순 저장("head" → b"daeh")
_SKIP_CTRL = {b"daeh", b"toof", b"  nf", b"  ne"}
_MAX_SECTIONS = 200
_MAX_STREAM = 64 * 1024 * 1024          # 압축 해제 후 섹션 하나 상한

# 글자 컨트롤: 1 WCHAR 로 끝나는 것(그 밖의 0~31 은 8 WCHAR 확장·인라인 컨트롤)
_CHAR_CTRL = {0, 10, 13, 24, 25, 26, 27, 28, 29, 30, 31}


def _para_text(data: bytes) -> str:
    out, i, n = [], 0, len(data) // 2
    while i < n:
        c = struct.unpack_from("<H", data, i * 2)[0]
        if c >= 32:
            out.append(chr(c))
            i += 1
        elif c == 9:                          # 탭(인라인 컨트롤 8 WCHAR)
            out.append("\t")
            i += 8
        elif c in _CHAR_CTRL:
            if c in (10,):
                out.append("\n")
            elif c in (24, 30, 31):           # 하이픈·묶음 빈칸·고정폭 빈칸
                out.append("-" if c == 24 else " ")
            i += 1
        else:
            i += 8                            # 인라인·확장 컨트롤(표·그림·각주 등 자리표시)
    s = "".join(out).replace("\r", "")
    return s.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "ignore")   # 대행 쌍은 한 글자로(확장 한자·기호), 짝 없는 것은 버린다


def _records(buf: bytes):
    pos, n = 0, len(buf)
    while pos + 4 <= n:
        h = struct.unpack_from("<I", buf, pos)[0]
        pos += 4
        tag, level, size = h & 0x3FF, (h >> 10) & 0x3FF, (h >> 20) & 0xFFF
        if size == 0xFFF:
            if pos + 4 > n:
                break
            size = struct.unpack_from("<I", buf, pos)[0]
            pos += 4
        if pos + size > n:
            break
        yield tag, level, buf[pos:pos + size]
        pos += size


def hwp_paragraphs(raw: bytes) -> list:
    """HWP 5.0 바이트 → 문단 글자 목록. 암호·배포용·손상 문서나 HWP 3.x 는 ValueError."""
    try:
        return _hwp_paragraphs(raw)
    except ValueError:
        raise
    except Exception as e:                     # olefile(OSError)·zlib.error·struct.error 등 손상 파일
        raise ValueError("HWP 파일이 손상되었거나 읽을 수 없는 형식입니다.") from e


def _hwp_paragraphs(raw: bytes) -> list:
    try:
        import olefile
    except ImportError as e:                  # requirements.txt 의 olefile
        raise ValueError("HWP 변환 모듈(olefile)이 설치되어 있지 않습니다.") from e
    if not olefile.isOleFile(io.BytesIO(raw)):
        if raw[:17] == b"HWP Document File":
            raise ValueError("HWP 3.x 문서는 본문 변환을 지원하지 않습니다. 한/글에서 HWPX로 저장해 주세요.")
        raise ValueError("HWP 5.0 문서가 아닙니다.")
    ole = olefile.OleFileIO(io.BytesIO(raw))
    try:
        if not ole.exists("FileHeader"):
            raise ValueError("한/글(HWP) 문서가 아닙니다(옛 Word 문서 등).")
        head = ole.openstream("FileHeader").read(256)
        if head[:17] != b"HWP Document File" or len(head) < 40:
            raise ValueError("HWP 5.0 문서가 아닙니다.")
        flags = struct.unpack_from("<I", head, 36)[0]
        if flags & 0x2:
            raise ValueError("암호가 걸린 HWP 문서입니다.")
        if flags & 0x4:
            raise ValueError("배포용 HWP 문서라 본문을 읽을 수 없습니다.")
        compressed = bool(flags & 0x1)
        secs = sorted((e for e in ole.listdir() if len(e) == 2 and e[0] == "BodyText" and re.fullmatch(r"Section\d+", e[1])),
                      key=lambda e: int(e[1][7:]))[:_MAX_SECTIONS]
        if not secs:
            raise ValueError("HWP 본문(BodyText)을 찾지 못했습니다.")
        paras, total = [], 0
        for e in secs:
            data = ole.openstream(e).read()
            if compressed:
                d = zlib.decompressobj(-15)
                data = d.decompress(data, _MAX_STREAM)
                if d.unconsumed_tail:
                    raise ValueError("HWP 본문이 너무 큽니다.")
            total += len(data)
            if total > _MAX_STREAM * 2:
                raise ValueError("HWP 본문이 너무 큽니다.")
            skip_at = None                    # 머리말·꼬리말·각주·미주 컨트롤의 레벨 — 그 아래 레코드는 건너뛴다
            for tag, level, rec in _records(data):
                if skip_at is not None:
                    if level > skip_at:
                        continue
                    skip_at = None
                if tag == HWPTAG_CTRL_HEADER and rec[:4] in _SKIP_CTRL:
                    skip_at = level
                    continue
                if tag == HWPTAG_PARA_TEXT:
                    paras.extend(_para_text(rec).split("\n"))
        return paras
    finally:
        ole.close()


def hwp_text(raw: bytes) -> str:
    lines = [re.sub(r"[ \t ]+", " ", p).strip() for p in hwp_paragraphs(raw)]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


# ── PDF 띄어쓰기 되살리기 ─────────────────────────────────────────────────────────────
#  한글 PDF(Hancom PDF) 중에는 양쪽 정렬을 하느라 낱말마다 글자 위치만 옮기고 공백 문자를 넣지 않는 것이 있다.
#  기본 추출은 줄·단 순서는 맞지만 '경주마관계자의준수의무'처럼 붙고, 위치를 보는 layout 추출은 띄어쓰기는 맞지만
#  두 단을 한 줄에 섞는다. layout 추출에서 '낱말 사이'(앞뒤 글자 몇 개)를 모아 두고, 기본 추출의 같은 자리에만 공백을 넣는다.
#  (운영: 한국마사회 경마시행규정 — '제재에관한사항을심의.의결하기위하여')
_HANGUL = re.compile(r"[가-힣]")


def _space_starved(t: str) -> bool:
    """한글이 많은데 공백이 드문 쪽 — 보통 한국어는 3~4글자마다 공백이 있다(한글÷공백이 5를 넘으면)."""
    h = len(_HANGUL.findall(t))
    return h >= 40 and h > 5 * (t.count(" ") + 1)


def _gaps(seg: str):
    """글자열 → (공백 뺀 글자들, 공백이 있던 자리(그 앞 글자 수) 집합)."""
    chars, gaps = [], set()
    for ch in seg:
        if ch.isspace():
            if chars:
                gaps.add(len(chars))
        else:
            chars.append(ch)
    return "".join(chars), gaps


_PAIRS = ((3, 3), (3, 2), (2, 3), (3, 1), (1, 3), (2, 2))


def pdf_gap_keys(ref: str, ctx: int = 3) -> set:
    """layout 추출(ref)의 낱말 사이 → {(앞 글자들, 뒤 글자들)}(공백 뺀 글자 1~3개씩, 합쳐 4개 이상)."""
    keys = set()
    for ln in (ref or "").split("\n"):
        for seg in re.split(r" {6,}", ln):           # 단 사이(넓은 빈칸)는 낱말 사이가 아니다
            if re.fullmatch(r"\s*[가-힣](?: {1,5}[가-힣]){3,}\s*", seg):
                continue                             # 글자마다 띄운 제목(“차 량 관 리 규 정”) — 낱말 사이가 아니다
            s, gaps = _gaps(seg)
            for i in gaps:
                if 0 < i < len(s):
                    for a in range(1, ctx + 1):
                        for b in range(1, ctx + 1):
                            if a + b >= 4 and i - a >= 0 and i + b <= len(s):
                                keys.add((s[i - a:i], s[i:i + b]))
    return keys


def _is_gap(s: str, i: int, keys: set) -> bool:
    return any(i - a >= 0 and i + b <= len(s) and (s[i - a:i], s[i:i + b]) in keys for a, b in _PAIRS)


# 줄 끝이 이런 말로 끝나면 낱말 끝(조사·어미)이다 — 기준에 없는 자리도 띄운다('면허시험을↵합격한', '위하여↵비상대책위원회')
_WORD_END = re.compile(r"(?:[을를]|하여|하고|하며|하는|하기|하거나|에게|에서|으로|위한|따른|따라|관한|대한|의한|있는|없는|되는|및|등)$")


def pdf_resolve_joins(text: str, keys: set, mark: str) -> str:
    """줄을 이어 붙인 자리(mark)마다 — 그 자리가 다른 곳에서 낱말 사이였으면 한 칸, 아니면 붙인다('운영에↵관한' → '운영에 관한')."""
    if mark not in text:
        return text
    out = []
    for ln in text.split("\n"):
        if mark not in ln:
            out.append(ln)
            continue
        parts = ln.split(mark)
        buf = parts[0]
        for nxt in parts[1:]:
            left = re.sub(r"\s+", "", buf[-12:])
            right = re.sub(r"\s+", "", nxt[:12].replace(mark, ""))
            gap = bool(left) and bool(right) and (_is_gap(left + right, len(left), keys)
                                                  or bool(re.match(r"및(?:\s|$)", nxt.replace(mark, "")))
                                                  or bool(_WORD_END.search(left)) and bool(re.match(r"[가-힣]", right))
                                                  and not re.match(r"[야서는은도의로]", right))   # '하여↵야', '에서↵는'은 한 낱말
            buf = buf + (" " if gap else "") + nxt
        out.append(buf)
    return "\n".join(out)


def pdf_respace(text: str, ref: str, keys: set | None = None) -> str:
    """기본 추출(text)에 빠진 띄어쓰기를 layout 추출(ref)에서 찾아 넣는다. 맞는 자리가 없으면 그대로."""
    if keys is None:
        keys = pdf_gap_keys(ref)
    if not keys:
        return text
    out = []
    for ln in text.split("\n"):
        s, gaps = _gaps(ln)
        if not s:
            out.append(ln)
            continue
        cut = set(gaps)
        for i in range(1, len(s)):
            if i in cut:
                continue
            if _is_gap(s, i, keys):
                cut.add(i)
        # 원래 있던 공백 자리와 새 자리에 공백 하나씩
        buf, last = [], 0
        for i in sorted(c for c in cut if 0 < c < len(s)):
            buf.append(s[last:i])
            last = i
        buf.append(s[last:])
        lead = ln[:len(ln) - len(ln.lstrip())]
        out.append(lead + " ".join(buf))
    return "\n".join(out)


def pdf_text(raw: bytes, max_pages: int = 300) -> str:
    """PDF 글자 추출(글자 층이 있는 PDF만, 스캔 이미지는 빈 문자열)."""
    return pdf_text_ref(raw, max_pages)[0]


def pdf_text_ref(raw: bytes, max_pages: int = 300) -> tuple:
    """→ (글, 띄어쓰기 기준 낱말 사이 집합). 공백이 드문 쪽만 layout 추출로 띄어쓰기를 되살리고, 그 낱말 사이를 모아 돌려준다
    (줄을 이어 붙일 때 낱말 사이였는지 보는 데 쓴다 — alio.file_text). 공백이 넉넉한 PDF 는 빈 집합."""
    keys: set = set()
    try:
        from pypdf import PdfReader
    except ImportError:
        return "", set()
    try:
        r = PdfReader(io.BytesIO(raw))
        if r.is_encrypted and not r.decrypt(""):   # 열기 암호 없이 권한만 잠근 PDF 는 읽는다
            return "", set()
        parts = []
        for p in r.pages[:max_pages]:
            t = p.extract_text() or ""
            if _space_starved(t):
                try:
                    pk = pdf_gap_keys(p.extract_text(extraction_mode="layout") or "")
                    t = pdf_respace(t, "", pk)
                    t = re.sub(r"(?m)^(\s*\d{1,2}\.)(?=[가-힣])", r"\1 ", t)   # 호 번호 뒤('1.한국마사회법령' → '1. 한국…')
                    t = re.sub(r"(?<=[가-힣)]),(?=[가-힣])", ", ", t)            # '다만,다음' → '다만, 다음'
                    keys |= pk
                except Exception:                 # noqa: BLE001 — 기준을 못 만들면 그대로
                    pass
            parts.append(t)
    except Exception:
        return "", set()
    t = "\n".join(parts)
    t = "\n".join(re.sub(r"[ \t ]+", " ", ln).strip() for ln in t.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", t).strip(), keys
