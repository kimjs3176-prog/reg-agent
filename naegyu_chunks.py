"""내규 조문 청킹 + 상용구 필터.

regulations/<slug>/index.html 을 조(條) 단위로 쪼개고, 검색 가치가 없는
상용구 조문(부칙·경과조치·다른 내규의 개정·시행일 등)을 걸러낸다.

빌드 스크립트(임베딩 생성)와 런타임(하이브리드 검색)이 같은 규칙을 쓰도록
한 곳에 모아둔다.
"""
from __future__ import annotations

import html as _html
import json
import os
import re

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REG_DIR = os.path.join(BASE_DIR, "regulations")
MANIFEST = os.path.join(BASE_DIR, "regulations_manifest.json")

# 조문 시작 위치(제N조 / 제N조의M)
_ART_SPLIT = re.compile(r"(?=제\s*\d+\s*조(?:의\s*\d+)?\s*[(（])")
_ART_HEAD = re.compile(r"^제\s*(\d+)\s*조(?:의\s*(\d+))?\s*[(（]([^)）]{0,60})[)）]")
_TAG = re.compile(r"<[^>]+>")
# 글자 꾸밈(인라인) 태그 — 브라우저처럼 경계에 빈칸을 넣지 않는다.
# HWP→HTML 원문은 한 낱말을 글꼴·언어 조각 <span> 여러 개로 나누기도 해서('농진</span><span>원',
# '지</span><span>급한다'), 태그마다 빈칸을 넣으면 '농진 원'·'지 급한다'처럼 띄어쓰기가 깨졌다.
_INLINE_TAG = re.compile(r"(?i)<\s*/?\s*(?:span|a|b|i|u|s|em|strong|small|big|sup|sub|font|mark|abbr|code|ins|del|q|nobr|wbr)\b[^>]*>")
_WS = re.compile(r"\s+")

# ── 상용구(검색 노이즈) 판정 ──────────────────────────────────────────────
# 조문제목이 아래에 해당하면 본문 검색 대상에서 제외한다.
# 실제 내용이 없는 형식 조항이라 흔한 어절을 많이 공유해 상위에 잘못 올라온다.
_BOILER_TITLE = (
    "시행일", "경과조치", "적용례", "다른 내규의 개정", "다른 규정의 개정",
    "다른 법령의 개정", "폐지규정", "재검토기한", "유효기간",
)
# 제목이 이걸로 '시작'하면 상용구 (예: "다른 내규의 개정에 따른 …")
_BOILER_PREFIX = ("다른 내규의 개정", "다른 규정의 개정", "경과조치", "적용례")
# 부칙 영역 표식
_ADDENDA = re.compile(r"^\s*부\s*칙")
# 줄 머리의 별표·별지 머리('[별표 1]', '〔별지 제5호 서식〕') — 본문 조문은 여기서 끝난다.
# 본문 속 인용('〔별표 1〕에 의한', '[별지 제1호 서식]을 제출')은 머리로 보지 않는다.
_ATTACH_AT = re.compile(
    r"\n[ \t\r\u00a0\u3000\ufeff]*[\[〔【［<＜]\s*별\s*[표지][^\]〕】］>＞\n]{0,20}[\]〕】］>＞]"
    r"(?![ \t]*(?:에서|에|의|을|를|은|는|이|가|과|와|로|및)(?![가-힣]))")
# 조문 끝에 붙은 다음 장·절 제목 줄('제2장 계약의 원칙 및 방법') — 앞 조문 본문이 아니다.
# 제목 뒤 개정 표기('[본장신설 2021.10.28.]'·'<개정 …>'·'＜ 신설 … ＞'·'개정 2023.05.09.')도 제목 줄로 본다.
# 제목 줄 앞뒤의 삭제·이동된 조문 자리('제59조 <삭제 2023.10.27.>'·'제16조 〔 종전 …이동 〕')도 앞 조문 본문이
# 아니다(제목 줄이 함께 있을 때만 뗀다 — 삭제 안내는 원문 평문에서 따로 읽는다).
_TH_SP = r"[ \t\r\u00a0\u3000]"
_TH_NOTE = (r"(?:[\[<＜〔〈][^\]>＞〕〉\n]{0,40}[\]>＞〕〉]"
            r"|(?:본[장절]\s*)?(?:전부\s*)?(?:개정|신설|이동|삭제)\s*\d{4}\s*\.\s*\d{1,2}\s*\.\s*\d{1,2}\s*\.?)")
_TH_HEAD = (r"제\s*\d+\s*[장절관편](?:[ \t\u00a0\u3000][^\n.。「」\[<＜〔〈]{0,40})?"
            r"(?:" + _TH_SP + r"*" + _TH_NOTE + r")*")
_TH_STUB = (r"제\s*\d+\s*조(?:\s*의\s*\d+)?" + _TH_SP + r"*"
            r"(?:삭\s*제(?:" + _TH_SP + r"*" + _TH_NOTE + r")*|" + _TH_NOTE + r"(?:" + _TH_SP + r"*" + _TH_NOTE + r")*)")
_TH_LINE = r"\s*\n" + _TH_SP + r"*"
_TRAIL_HEADINGS = re.compile(
    r"(?:" + _TH_LINE + _TH_STUB + _TH_SP + r"*)*" + _TH_LINE + _TH_HEAD
    + r"(?:" + _TH_LINE + r"(?:" + _TH_HEAD + r"|" + _TH_STUB + r")" + _TH_SP + r"*)*\s*$")


def _norm(s: str) -> str:
    return _WS.sub(" ", s or "").strip()


def art_label(no) -> str:
    """조문 번호 → 표기. '5' → '제5조', '32의2' → '제32조의2'(가지 조문은 '조' 뒤에 '의N')."""
    m = re.match(r"^(\d+)의(\d+)$", str(no or ""))
    return f"제{m.group(1)}조의{m.group(2)}" if m else f"제{no}조"


def html_to_text(h: str) -> str:
    """규정 HTML → 평문. 블록 경계를 줄바꿈으로 남긴다."""
    t = re.sub(r"(?i)<\s*(script|style)\b.*?<\s*/\s*\1\s*>", " ", h, flags=re.S)
    t = re.sub(r"(?i)<\s*(br|/p|/div|/tr|/h[1-6])\s*/?>", "\n", t)
    t = _INLINE_TAG.sub("", t)
    t = _TAG.sub(" ", t)
    t = _html.unescape(t)
    t = re.sub(r"[ \t ]+", " ", t)
    return re.sub(r"\n{3,}", "\n\n", t)


def is_boilerplate(title: str, body: str) -> bool:
    """상용구 조문인지. 제목 우선, 없으면 본문 길이/내용으로 보수적 판정."""
    t = _norm(title)
    if t:
        if t in _BOILER_TITLE:
            return True
        if any(t.startswith(p) for p in _BOILER_PREFIX):
            return True
    b = _norm(body)
    # "이 규정은 ○○부터 시행한다" 한 문장짜리 시행일 조항
    if len(b) <= 120 and re.search(r"부터\s*시행한다", b):
        return True
    # 내용이 사실상 없는 조각('삭제 <2025.04.07.>' 등). '…한다.'로 끝나는 짧은 문장은 실제 조문이다
    # ('모든 거래는 전표에 따라 처리하여야 한다.', '각 부서의 분장업무는 시행세칙으로 정한다.')
    if len(b) < 25 and not re.search(r"다\s*\.?\s*(?:[<〈＜\[][^>〉＞\]]*[>〉＞\]]\s*)*$", b):
        return True
    return False


# 조문 시작 후보(본문 어디서나) — 유효성은 _valid_start 로 따로 판정
_ART_AT = re.compile(r"제\s*(\d+)\s*조(?:의\s*(\d+))?\s*[(（]([^)）\n]{0,60})[)）]")


def _valid_start(text: str, pos: int) -> bool:
    """이 위치의 '제N조(...)'가 실제 조문 시작인지.

    본문에 인용된 다른 법령 조문(「상법」제391조(이사회의 결의 방법), 동법 제391조의3 …)을
    조문 시작으로 오인하지 않도록, 같은 줄의 앞 문맥을 보고 판정한다.
    줄 머리와 장·절 제목 줄 바로 뒤는 인용 검사보다 먼저 조문 시작으로 본다 — 앞 줄이
    '제2장 계약의 원칙 및 방법', '제1절 윤리헌장과 윤리강령', '제5장 협약'처럼 '법·령·강령·협약'으로
    끝나도 그 뒤 '제7조(계약의 원칙)'는 인용이 아니다.
    """
    m = _ART_AT.match(text, pos)
    if m and re.search(r"(?<![가-힣])제\s+조", m.group(3)):    # 번호 빠진 “제 조”가 든 제목 — 뒤섞인 PDF 본문 속 인용(“제5조(공가 제 조 특별휴가 …)”)
        return False
    if pos == 0:
        return True
    line = text[text.rfind("\n", 0, pos) + 1:pos]      # 같은 줄에서 이 조문 앞에 있는 글
    # 줄 시작(앞에 공백만 있어도 줄 시작으로 본다)
    if not line.strip():
        return True
    # 줄 머리 장·절·관 제목 바로 뒤 (예: "제1장 총 칙  제1조(목적) …", "제5장 협약 제14조(협약의 체결)")
    if re.match(r"\s*제\s*\d+\s*[장절관편](?:\s[^\n「」『』.。]{0,40})?$", line):
        return True
    before = line[-24:]
    # 법령 인용 표기 뒤 → 인용
    if re.search(r"[「」『』]\s*$", before):
        return False
    if re.search(r"(?:법|령|규칙|규정|정관|조례|협약|지침)\s*$", before):
        return False
    if re.search(r"(?:동법|같은\s*법|이\s*법|해당\s*법)\s*$", before):
        return False
    # 법령 공포 번호 뒤 → 인용 ('농촌진흥법 부칙<법률 제9957호, 2010. 1. 25>제2조(…)에 따라')
    if re.search(r"[<〈＜(（]\s*(?:법률|[가-힣]*령|[가-힣]*규칙|[가-힣]*조례)\s*제\s*\d+\s*호[^>〉＞)）\n]{0,30}[>〉＞)）]\s*$",
                 line[-80:]):
        return False
    tail = before.rstrip()
    # 장·절·관 제목 바로 뒤 (줄 중간에 제목이 이어 붙은 경우)
    if re.search(r"제\s*\d+\s*[장절관편]\s*[^\n]{0,12}$", tail):
        return True
    # 문장이 끝난 자리
    if re.search(r"[.。:：]$", tail):
        return True
    if tail.endswith((">", "】", "]")):
        return True
    return False


def _addenda_head(text: str):
    """부칙 머리 위치(match). 첫 조문 앞의 '부칙'은 목차 줄이라 건너뛴다 — PDF 공시본은
    맨 앞에 '제1조 목적제2조 …부칙' 같은 목차가 있어, 그걸 부칙으로 보면 모든 조문이 부칙이 된다."""
    m = _ADDENDA.search(text)
    if m:
        return m
    first = next((a.start() for a in _ART_AT.finditer(text) if _valid_start(text, a.start())), 0)
    return next((m for m in re.finditer(r"\n\s*부\s*칙", text) if m.start() >= first), None)


def split_articles(text: str, title: str = ""):
    """평문 → 조문 청크 목록. [{no, art_title, body, boiler, addenda}]

    addenda: 부칙 머리 뒤(부칙 조문, 별지 계약서·협약서 안의 '제N조(…)')면 True — 이 규정의 조문이 아니다.
    본문 마지막 조문은 부칙 머리나 줄 머리 별표·별지 머리에서 끝낸다. 그 뒤 글(부칙·별표·서식)은
    번호 없는(no='') 상용구 청크로 따로 둔다 — 마지막 조문이 부칙·서식 글로 검색 1위를 차지하지 않게.
    """
    # 부칙 시작 위치(있으면 그 이후 조문은 개정 이력 영역)
    m_add = _addenda_head(text)
    add_pos = m_add.start() if m_add else len(text) + 1
    # 본문 조문이 끝나는 곳: 부칙 머리, 줄 머리 별표·별지 머리
    cuts = sorted(([add_pos] if m_add else []) + [m.start() for m in _ATTACH_AT.finditer(text)])

    starts = [m for m in _ART_AT.finditer(text) if _valid_start(text, m.start())]
    out = []
    for i, m in enumerate(starts):
        nxt = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        end = nxt
        if m.start() < add_pos:                       # 본문 조문 — 다음 조문 전의 부칙·별표·별지 머리에서 끝
            end = next((c for c in cuts if m.end() <= c < nxt), nxt)
        no = m.group(1) + (("의" + m.group(2)) if m.group(2) else "")
        art_title = _norm(m.group(3))
        # 머리말(제N조(제목))은 head 로 따로 붙이므로 본문에서는 제거, 끝에 붙은 다음 장·절 제목도 뗀다
        seg = text[m.end():end]
        th = _TRAIL_HEADINGS.search(seg) if m.start() < add_pos else None
        body = _norm(seg[:th.start()] if th else seg)
        out.append({
            "no": no,
            "art_title": art_title,
            "body": body,
            "boiler": bool(m.start() >= add_pos or is_boilerplate(art_title, body)),
            "addenda": m.start() >= add_pos,
        })
        tail = _norm(text[end:nxt])
        if tail:                                      # 본문 뒤 부칙·별표·서식 글(검색 낱말 사전 등에는 남긴다)
            kind = re.match(r"\W*(부\s*칙|별\s*표|별\s*지)", tail)
            out.append({
                "no": "",
                "art_title": re.sub(r"\s+", "", kind.group(1)) if kind else "",
                "body": tail,
                "boiler": True,
                "addenda": True,
            })
    return out


def load_manifest():
    try:
        with open(MANIFEST, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def iter_chunks(slugs=None, max_chars: int = 1800):
    """전체(또는 지정 slug)의 조문 청크를 순회.

    반환: {slug, title, no, art_title, text, boiler, addenda}
    text 는 '규정명 제N조(제목) 본문' 형태 — 임베딩 시 문맥을 주기 위해 제목을 포함.
    가지 조문은 '규정명 제32조의2(제목) …'. 본문 뒤 부칙·별표·서식 글은 no='' 상용구('규정명 부칙 …').
    """
    man = {m.get("slug"): m for m in load_manifest() if m.get("slug")}
    targets = slugs if slugs else list(man.keys())
    for slug in targets:
        meta = man.get(slug) or {}
        title = meta.get("title") or slug.replace("_", " ")
        path = os.path.join(REG_DIR, slug, "index.html")
        if not os.path.exists(path):
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = html_to_text(f.read())
        except Exception:
            continue
        for a in split_articles(text, title):
            if a["no"]:
                head = f"{title} {art_label(a['no'])}"
                if a["art_title"]:
                    head += f"({a['art_title']})"
            else:                              # 본문 뒤 부칙·별표·서식 글
                head = title
            body = a["body"]
            if len(body) > max_chars:          # 과도하게 긴 조문은 잘라 임베딩
                body = body[:max_chars] + "…"
            yield {
                "slug": slug, "title": title, "no": a["no"],
                "art_title": a["art_title"], "boiler": a["boiler"], "addenda": a["addenda"],
                "text": f"{head} {body}",
            }


def stats():
    tot = boiler = 0
    for c in iter_chunks():
        tot += 1
        boiler += 1 if c["boiler"] else 0
    return {"total": tot, "boilerplate": boiler, "searchable": tot - boiler}


if __name__ == "__main__":
    s = stats()
    print(f"조문 청크 {s['total']:,}개 · 상용구 {s['boilerplate']:,}개 제외 "
          f"→ 검색 대상 {s['searchable']:,}개")
