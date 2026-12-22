"""
내규 별표·별지 서식 원문 읽기 — 원본 HTML(regulations/<규정>/index.html)의 표 구조를 살려서.

평문 변환(reg_chunks.html_to_text)은 표 칸을 한 줄씩 풀어 버려 금액표·서식을 읽기 어렵다.
여기서는 HTML 을 문단·표 블록으로 나눠 별표·별지 머리('〔별표 2〕〈제10조 관련〉', '[별지 제5호 서식]')
사이를 한 덩어리로 잘라 내고, 표는 Markdown 표로 그린다(rowspan 은 아래 칸에 같은 값을 채우고,
한 칸이 줄 전체를 차지하는 행은 표 밖의 글로 뺀다).

외부 라이브러리 없이 표준 html.parser 만 쓴다(Vercel 서버리스·ALIO 동기화 스크립트 공용).
"""
from __future__ import annotations

import os
import re
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.abspath(__file__))


def _org_names() -> list:
    """서식 제목 후보에서 뺄 기관 이름(‘○○기관장 귀하’ 줄) — org_config.json 의 org_name·org_short."""
    import json
    try:
        with open(os.environ.get("ORG_CONFIG") or os.path.join(ROOT, "org_config.json"), encoding="utf-8") as f:
            c = json.load(f)
    except Exception:
        return []
    return [re.sub(r"\s+", "", x) for x in (c.get("org_name"), c.get("org_short")) if isinstance(x, str) and x.strip()]


_ORG_RE = re.compile("(" + "|".join(map(re.escape, _org_names())) + r")(장)?(\s*귀하)?") if _org_names() else None
REG_DIR = os.path.join(ROOT, "regulations")

_BLOCK_TAGS = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "br", "tr", "caption"}
_WS = re.compile(r"[ \t\r\n 　]+")


def _clean(s: str) -> str:
    return _WS.sub(" ", s or "").strip()


class _Table:
    def __init__(self):
        self.rows: list[list[dict]] = []
        self.cell: dict | None = None
        self.has_inner = False                    # 안에 표가 또 있으면(서식 틀) 칸 글을 문단으로 뺀다


class _Parser(HTMLParser):
    """문서 순서대로 블록 목록: {'t': 'p', 'text'} / {'t': 'table', 'rows': [[{'text','rs','cs'}]]}."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks: list[dict] = []
        self.buf: list[str] = []
        self.stack: list[_Table] = []
        self.skip = 0                             # <style>·<script>·<head>

    # 글 모으기 — 칸 안이면 칸 버퍼, 아니면 문단 버퍼
    def _sink(self):
        if self.stack and self.stack[-1].cell is not None and not self.stack[-1].has_inner:
            return self.stack[-1].cell["parts"]
        return self.buf

    def _flush(self):
        if self.stack and self.stack[-1].cell is not None and not self.stack[-1].has_inner:
            parts = self.stack[-1].cell["parts"]
            if parts and parts[-1] != "\n":
                parts.append("\n")
            return
        t = _clean("".join(self.buf))
        self.buf = []
        if t:
            self.blocks.append({"t": "p", "text": t})

    def _emit_lines(self, parts):
        for line in "".join(parts).split("\n"):
            t = _clean(line)
            if t:
                self.blocks.append({"t": "p", "text": t})

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "head", "title"):
            self.skip += 1
            return
        if self.skip:
            return
        a = dict(attrs)
        if tag == "table":
            self._flush()
            if self.stack:                        # 표 안의 표 → 바깥 표는 '틀'이다: 지금까지의 칸 글을 문단으로
                outer = self.stack[-1]
                if not outer.has_inner:
                    outer.has_inner = True
                    for r in outer.rows:
                        for c in r:
                            self._emit_lines(c["parts"])
                    if outer.cell is not None:
                        self._emit_lines(outer.cell["parts"])
                        outer.cell["parts"] = []
                    outer.rows = []
            self.stack.append(_Table())
            return
        if not self.stack:
            if tag in _BLOCK_TAGS:
                self._flush()
            return
        tb = self.stack[-1]
        if tag == "tr" and not tb.has_inner:
            tb.rows.append([])
        elif tag in ("td", "th") and not tb.has_inner:
            if not tb.rows:
                tb.rows.append([])

            def _n(v):
                try:
                    return max(1, min(50, int(v or 1)))
                except ValueError:
                    return 1
            tb.cell = {"parts": [], "rs": _n(a.get("rowspan")), "cs": _n(a.get("colspan"))}
            tb.rows[-1].append(tb.cell)
        elif tag in ("td", "th"):
            tb.cell = {"parts": []}               # 틀 표의 칸 — 글은 문단으로 흘려보낸다
        elif tag in _BLOCK_TAGS:
            self._flush()

    def handle_endtag(self, tag):
        if tag in ("style", "script", "head", "title"):
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if tag == "table" and self.stack:
            tb = self.stack.pop()
            if tb.has_inner:
                self._flush()
                return
            def _cell(c):
                lines = [x for x in (_clean(y) for y in "".join(c["parts"]).split("\n")) if x]
                if len(lines) >= 2 and all(len(x) == 1 for x in lines):
                    return "".join(lines)         # 세로쓰기 칸('신/청/자' → 신청자)
                return "<br>".join(lines)
            rows = [[{"text": _cell(c), "rs": c["rs"], "cs": c["cs"]} for c in r] for r in tb.rows if r]
            if rows:
                self.blocks.append({"t": "table", "rows": rows})
            if self.stack:                        # 바깥 틀 표의 칸 안이었다
                pass
            return
        if not self.stack:
            if tag in _BLOCK_TAGS:
                self._flush()
            return
        tb = self.stack[-1]
        if tag in ("td", "th"):
            if tb.has_inner:
                self._flush()
            tb.cell = None
        elif tag in _BLOCK_TAGS:
            self._flush()

    def handle_data(self, data):
        if self.skip:
            return
        if self.stack and self.stack[-1].has_inner:
            self.buf.append(data)
            return
        self._sink().append(data)

    def close(self):
        super().close()
        while self.stack:
            self.handle_endtag("table")
        self._flush()


def _grid(rows: list) -> list[list[str]]:
    """rowspan·colspan 을 펼친 격자. rowspan 은 아래 칸에 같은 값을, colspan 은 오른쪽 칸을 비운다."""
    grid: list[list[str | None]] = []
    for ri, r in enumerate(rows):
        while len(grid) <= ri:
            grid.append([])
        ci = 0
        for c in r:
            while ci < len(grid[ri]) and grid[ri][ci] is not None:
                ci += 1
            for dr in range(c["rs"]):
                rr = ri + dr
                while len(grid) <= rr:
                    grid.append([])
                for dc in range(c["cs"]):
                    cc = ci + dc
                    while len(grid[rr]) <= cc:
                        grid[rr].append(None)
                    grid[rr][cc] = c["text"] if dc == 0 else ""
            ci += c["cs"]
    width = max((len(r) for r in grid), default=0)
    return [[(x if x is not None else "") for x in r] + [""] * (width - len(r)) for r in grid]


def _sq(t: str) -> str:
    return re.sub(r"\s+|<br>", "", t or "")


def _is_merged_copy(t: str, following: list) -> bool:
    """HWP 변환에서 안쪽 표·글상자의 글 전체가 한 칸(한 문단)에 이어 붙어 먼저 나오고, 바로 뒤에
    그 칸들이 하나씩 다시 나오는 경우가 있다 — 뒤따르는 칸 글을 차례로 이어 붙인 것이 t 와 같으면 겹친 사본이다."""
    k = _sq(t)
    if len(k) < 20:
        return False
    acc, used = "", 0
    for x in following:
        y = _sq(x)
        if not y:
            continue
        acc += y
        used += 1
        if len(acc) >= len(k):
            return used >= 2 and acc.startswith(k)
        if not k.startswith(acc):
            return False
    return False


def _drop_merged_rows(rows: list) -> list:
    """표 안의 '겹친 사본' 행(한 칸에 아래 칸들의 글이 다 이어 붙은 행)을 뺀다. 안쪽 사본부터 본다."""
    drop = set()
    for ri in range(len(rows) - 1, -1, -1):
        cells = [c for c in rows[ri] if _sq(c["text"])]
        if len(cells) != 1 or cells[0]["rs"] != 1:
            continue
        following = [c["text"] for rj in range(ri + 1, len(rows)) if rj not in drop for c in rows[rj]]
        if _is_merged_copy(cells[0]["text"], following):
            drop.add(ri)
    return [r for ri, r in enumerate(rows) if ri not in drop] if drop else rows


def _drop_merged_lines(lines: list) -> list:
    """글 줄에서 같은 '겹친 사본'(뒤따르는 문단들을 한 줄에 이어 붙인 문단)을 뺀다. 표 줄은 건너뛰지 않는다."""
    drop = set()
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].startswith("| "):
            continue
        following = []
        for j in range(i + 1, len(lines)):
            if lines[j].startswith("| "):
                break
            if j not in drop:
                following.append(lines[j])
        if _is_merged_copy(lines[i], following):
            drop.add(i)
    return [x for i, x in enumerate(lines) if i not in drop] if drop else lines


def table_markdown(rows: list) -> tuple[str, list[str]]:
    """표 → (Markdown 표, 표 밖으로 뺀 줄). 한 칸이 줄 전체를 차지하는 행(제목·단위·비고)은 글로 뺀다."""
    rows = _drop_merged_rows(rows)
    g = _grid(rows)
    if not g:
        return "", []
    # 서식 칸을 그리려고 둔 빈 줄·빈 열은 뺀다(읽을 내용이 없다)
    keep_cols = [ci for ci in range(len(g[0])) if any(r[ci] for r in g)]
    if len(keep_cols) < len(g[0]):
        g = [[r[ci] for ci in keep_cols] for r in g]
        rows = [[{**c, "cs": min(c["cs"], len(keep_cols))} for c in r] for r in rows]
    keep_rows = [ri for ri, r in enumerate(g) if any(r)]
    g = [g[ri] for ri in keep_rows]
    rows = [rows[ri] if ri < len(rows) else [] for ri in keep_rows]
    if not g or not g[0]:
        return "", []
    width = len(g[0])
    lead, body, tail = [], [], []
    for ri, r in enumerate(g):
        src = rows[ri] if ri < len(rows) else []
        full = (width > 1 and len(src) == 1 and src[0]["cs"] >= width and src[0]["rs"] == 1   # 한 칸이 줄 전체
                and r[0] == src[0]["text"] and not any(r[1:]))       # 위 칸이 내려와(rowspan) 앞자리를 차지했으면 아님
        if full:
            t = r[0].replace("<br>", "\n")
            (tail if body else lead).extend(x for x in t.split("\n") if x)   # 위쪽 제목·단위 / 아래쪽 비고
            continue
        if tail:                                  # 비고 뒤에 표가 이어지면 비고도 표 안의 글로 둔다
            body.append(["<br>".join(tail)] + [""] * (width - 1))
            tail = []
        body.append(r)
    if not body:
        return "", lead + tail
    if width == 1:                                # 한 칸짜리 표 = 글 상자
        return "", lead + [y for x in body if x[0] for y in x[0].split("<br>") if y] + tail
    esc = lambda s: s.replace("|", "｜")
    out = ["| " + " | ".join(esc(x) for x in body[0]) + " |", "|" + "---|" * width]
    out += ["| " + " | ".join(esc(x) for x in r) + " |" for r in body[1:]]
    return "\n".join(out + ([""] + tail if tail else [])), lead


# ── 별표·별지 머리 ──────────────────────────────────────────────────────────
_OPEN = r"[\[〔【［(（<＜❲]"
_CLOSE = r"[\]〕】］)）>＞❳]"
# 번호: '2', '2의2', '4-1', '<별지서식 제5호>'(서식이 번호 앞), 그리고 별지의 '제6호의2'(호 뒤의 가지 번호 → '6의2')
_HEAD = re.compile(
    r"^\s*(?P<br>" + _OPEN + r")?\s*(?P<kind>별\s*표|별\s*지)(?:\s*서\s*식(?=\s*제\s*\d+\s*호))?\s*(?:제\s*)?(?P<no>\d+(?:\s*[-의]\s*\d+)?)?\s*(?:호)?"
    r"(?:\s*의\s*(?P<sub>\d+))?\s*(?:서\s*식(?:\s*(?P<fs>\d{1,2})(?=\s*" + _CLOSE + r"))?)?\s*(?P<close>" + _CLOSE + r")?")
_BASIS = re.compile(r"[〈<(（＜]\s*((?:[^〉>)）＞〔\[]|〔[^〕]*〕|\[[^\]]*\]){1,60}?관련)\s*(?:[,，][^〉>)）＞]{0,60})?[〉>)）＞]")
_BASIS_BARE = re.compile(r"^\s*(제\s*\d+\s*조[^<＜〈()（）\[\]]{0,50}?관련)")        # '[별표 1] 제9조 관련'(괄호 없이)
_AMEND = re.compile(r"(아래와\s*같이|다음과\s*같이|[와과]\s*같이\s*(?:하고|하며|한다)|를\s*신설|일부를|별표\s*생략|<\s*생\s*략|하단의|중\s*「|\s를\s*‘|[”\x22’]\s*(?:으로|로)\s*한다)")
_REV = re.compile(r"[<＜]\s*(?:개정|신설|전부개정|일부개정|삭제)[^>＞]*(?:[>＞]|$)")
_DATE = r"\d{4}\s*[.\-]\s*\d{1,2}\s*[.\-]\s*\d{1,2}\s*\.?"
_REV_BARE = re.compile(r"(?:전부개정|일부개정|개정|신설|삭제)\s*(?:" + _DATE + r"\s*,?\s*)+")   # 괄호 없이 적은 개정 표기
# 삭제 표기: '삭제 <2020.03.20.>', '<삭제 2025.03.27.>', '삭제<2026.03.26.>', '<개정 …, 삭제 2023.05.09.>', '<삭제>', 끝의 '삭제'
# ('개인정보 삭제 요청서'처럼 이름 속 '삭제'는 아니다 — 뒤에 날짜·괄호가 오거나 글이 끝나야 한다)
# 두 자리 해('삭제(’09.9.20)'·'(98.6.18.삭제)')로 적는 기관도 있다
_DATE2 = r"[’‘'`´′]?\s*\d{2}\s*\.\s*\d{1,2}(?:\s*\.\s*\d{1,2})?\s*\.?"
_DEL = re.compile(r"(?:^|[\s〕\]>＞<＜(（,.\d])삭\s*제\s*(?:$|[>＞)）]|[<＜(（]?\s*(" + _DATE + "|" + _DATE2 + r"))")
# 괄호 안에 날짜와 개정 말만 있는 표기: '(19.10.11.개정)'·'(신설 ‘23.6.30.)'·'(개정’06.3.15, ’14.8.13)'
_REV_PAREN = re.compile(r"[(（<＜](?=[^)）>＞]*\d)(?:[\d\s.,，․·\-’‘'`´′]|전부|전문|일부|제정|개정|신설|삭제|시행)+[)）>＞]")
_REV_OPEN = re.compile(r"[(（<＜](?:[\d\s.,，․·\-’‘'`´′]|전부|전문|일부|제정|개정|신설|삭제|시행)*$")       # 여러 줄로 이어지는 개정 표기의 앞부분
_REV_CONT = re.compile(r"^(?:[\d\s.,，․·\-’‘'`´′]|전부|전문|일부|제정|개정|신설|삭제|시행)+(?P<end>[)）>＞])?")
# 서식 이름이 아닌 줄: 옮긴 내력('[별지 제3호서식에서 이동 …]'), 비고·항목 머리, 표의 머리 칸
_NOT_TITLE = re.compile(r"^(?:[\[〔(<]?\s*(?:종전\s*)?별\s*[표지].{0,40}이\s*동|[^\s:：]{0,8}\s*번\s*호\s*[:：]|[※*□■○◎●▣◦☞]|구\s*분(?:\s|$)|(?:연|순|일련)\s*번(?:\s|$|호)|접\s*수\s*(?:번\s*호|일\s*자|연\s*월\s*일|일(?:\s|$)|$)|관리\s*번호|직\s*급\s*(?:직\s*위|$)"
                        r"|(?:수\s*신|발\s*신|성\s*명|소\s*속|부\s*서\s*명|사\s*업\s*명|담\s*당\s*자?|년\s*월\s*일|일\s*자|신\s*고\s*자|인\s*도\s*자|처\s*리\s*기\s*간|제\s*호|차\s*량\s*번\s*호|차\s*종)$"
                        r"|정보공개\s*시스템\s*[(（]|.{8,}(?:습니다|십시오|바랍니다)[.\s]*$)")          # 제목 위에 적은 안내 문장
_SKIP_REST = re.compile(r"^[<＜(（]?\s*(?:별\s*[표지]\s*)?생\s*략\s*[>＞)）]?$")   # 부칙의 '[별지1] 생 략'(붙임을 줄인 자리)


def _norm_no(no: str) -> str:
    return re.sub(r"\s+", "", no or "")


def _head_kind_no(m) -> tuple:
    """_HEAD 맞춤 → ('별표'·'별지', 번호)."""
    kind = "별표" if "표" in m.group("kind") else "별지"
    no = _norm_no(m.group("no") or "")
    if no and m.group("sub"):
        no = f"{no}의{m.group('sub')}"            # '별지 제6호의2 서식' → '6의2'
    if no and m.group("fs"):
        no = f"{no}서식{m.group('fs')}"           # '[별지 제17호 서식1]'·'서식2' — 같은 호에 서식이 여럿
    return kind, no


# 부칙 개정문의 '[별표1]을 다음과 같이 신설한다'·'〔별표 2〕… 일부를 아래와 같이 한다' — 바로 뒤에 오는 같은 번호의
# 머리는 개정문이 (다른 내규에) 넣는 별표·별지라 이 규정의 것이 아니다
_AMEND_INTRO = re.compile(r"^[^\n]{0,60}?(?:을|를)\s*(?:다음|아래)[과와]\s*같이\s*(?:신설|개정)?\s*한다")


def _amend_target(text: str):
    """개정문 줄이면 그것이 가리키는 (종류, 번호), 아니면 None."""
    m = _HEAD.match(text or "")
    if not m or not m.group("no") or not _AMEND_INTRO.match(text[m.end():].strip()):
        return None
    return _head_kind_no(m)


def _full_year(d: str) -> str:
    """'’09.9.20' → '2009.9.20'. 네 자리 해는 그대로."""
    d = re.sub(r"[\s’‘'`´′]+", "", d or "")
    m = re.match(r"(\d{2})\.", d)
    return (("19" if int(m.group(1)) >= 50 else "20") + d) if m else d


def _parse_head(text: str):
    """블록 글이 별표·별지 머리면 {'kind','no','basis','rest','deleted','deleted_on','skip'} 아니면 None.
    skip=True 는 별표·별지가 아니지만 앞 별표·별지의 끝으로 보는 머리(부칙 개정문·'[별지1] 생 략')."""
    m = _HEAD.match(text or "")
    if not m:
        return None
    kind, no = _head_kind_no(m)
    rest = text[m.end():].strip()
    bracketed = bool(m.group("br")) and bool(m.group("close") or rest[:1] in "〈<(（")
    basis_m = _BASIS.search(text[:160])
    if not bracketed and not (basis_m and basis_m.start() < 40) and len(text) > 40:
        return None                               # 문장 속 '별표 1에 따라' 같은 인용
    if not m.group("br") and not m.group("close") and not basis_m and not (no and len(text) <= 40):
        return None
    if rest[:1] and rest[:1] in "에의을를은는이가과와로" and not basis_m:
        return None                               # '〔별지 제1호 서식〕에 의한다' — 본문 속 인용
    skip = bool(_AMEND.search(text[:200]) or _SKIP_REST.match(rest))   # 부칙의 개정문('〔별표 2〕… 일부를 아래와 같이 한다')
    basis = _clean(basis_m.group(1)) if basis_m else ""
    if not basis:
        bm = _BASIS_BARE.match(rest)
        basis = _clean(bm.group(1)) if bm else ""
    dm = _DEL.search(rest[:90])
    deleted = bool(dm) and len(rest) < 100
    return {"kind": kind, "no": no, "basis": basis, "rest": rest, "deleted": deleted, "skip": skip,
            "deleted_on": _full_year(dm.group(1)) if deleted else ""}


def _squeeze(t: str) -> str:
    """'표 준 계 약 서' → '표준계약서'(글자마다 띄운 서식 제목)."""
    toks = t.split(" ")
    if len(toks) >= 3 and sum(1 for x in toks if len(x) == 1) >= len(toks) * 0.6:
        return re.sub(r"(?<=[가-힣]) (?=[가-힣])", "", t)
    return t


def _label(kind: str, no: str) -> str:
    """'별표 2'·'별표 2의2'·'별표'(번호 없음) / '별지 제5호 서식'·'별지 제6호의2 서식'·'별지 제1-1호 서식'."""
    if not no:
        return kind
    if kind == "별표":
        return f"별표 {no}"
    m = re.fullmatch(r"(\d+)의(\d+)", no)
    if m:
        return f"별지 제{m.group(1)}호의{m.group(2)} 서식"
    m = re.fullmatch(r"(\d+)서식(\d+)", no)
    return f"별지 제{m.group(1)}호 서식{m.group(2)}" if m else f"별지 제{no}호 서식"


# 칸 머리만 잡힌 이름('구분')은 서식 이름이 아니다 — 근거 조문 제목으로 짓는다
_GENERIC_TITLE = {"구분", "항목", "내용", "번호", "순번", "연번", "비고", "종류", "분류", "대상", "생략", "단위"}
_ART_TITLE = re.compile(r"^\s*제\s*(\d+)\s*조(?:\s*의\s*(\d+))?\s*[\(（]([^)）]{1,40})[\)）]")


def _strip_rev(s: str) -> str:
    """머리 글에서 개정·삭제 표기를 뺀다('조달물자 전문검사 수수료<삭제 2025.03.27.>' → '조달물자 전문검사 수수료')."""
    s = _REV_PAREN.sub(" ", _REV.sub(" ", s or ""))
    s = _REV_BARE.sub(" ", s)
    s = re.sub(r"(?:^|(?<=\s))삭\s*제\s*(?:[<＜(（]\s*" + _DATE + r"\s*[>＞)）])?", " ", s)
    return _clean(s.strip(" ,"))


_CACHE: dict = {}


# 서식 표 첫 행: 한 칸이거나, 첫 칸 뒤의 칸이 비었거나 쪽 표시('(앞쪽)'·'(뒤쪽)')뿐이면 첫 칸이 머리 후보
# ('[별지 제1호 서식] <제25조제2항 관련> | (앞쪽)' — 노사협의회 운영규칙·문서규칙 등 6개 규정 12개 서식을 놓쳤다).
_PAGE_MARK = re.compile(r"^[(（]\s*(?:앞|뒤|뒷)\s*(?:쪽|면)\s*[)）]$")


def _join_rev(blocks: list) -> None:
    """머리의 개정 표기가 여러 줄로 이어진 공시본(PDF)의 뒷줄을 머리에 붙인다 — '[별표 1] <개정 2010.12.28.,' / '2026.1.2.>'."""
    for i, b in enumerate(blocks):
        if b["t"] != "p" or not _HEAD.match(b["text"]) or not _REV_OPEN.search(b["text"]):
            continue
        add = []
        for j in range(i + 1, min(i + 9, len(blocks))):
            m = blocks[j]["t"] == "p" and _REV_CONT.match(blocks[j]["text"])
            if not m or not (m.group("end") or m.end() == len(blocks[j]["text"])):
                break
            add.append((j, m.end()))
            if m.group("end"):                    # 닫힌 것만 붙인다(표의 숫자 줄을 삼키지 않게)
                for k, e in add:
                    b["text"] += " " + blocks[k]["text"][:e].strip()
                    blocks[k]["text"] = blocks[k]["text"][e:].strip()
                break


_TITLE_BASIS = re.compile(r"^(?P<t>[^(（<＜〈]{2,60}?(?:\([^()]{1,20}\)[^(（<＜〈]{0,30}?)?)\s*(?=[〈<(（＜]\s*제\s*\d+\s*조)")


def _title_basis(lines: list) -> tuple:
    """머리 다음 줄에 적은 이름과 근거 — '경력인정기준표(제15조제1항 관련)', 또는 이름 / '(제16조제1항관련)' → (이름, 근거)."""
    ls = [x for x in lines if x and not x.startswith("|")][:4]
    for i, x in enumerate(ls):
        m = _BASIS.search(x[:160])
        if not m or not re.match(r"[〈<(（＜]\s*제\s*\d+\s*조", m.group(0)):
            continue
        t = _TITLE_BASIS.match(x)
        name = t.group("t") if t and t.end() == m.start() else ls[i - 1] if m.start() == 0 and i else ""
        name = _clean(_strip_rev(name))
        ok = len(re.findall(r"[가-힣]", name)) >= 2 and len(name) <= 60 and not _NOT_TITLE.match(name)
        return (_squeeze(name) if ok else ""), _clean(m.group(1))
    return "", ""


def _head_row(row: list) -> bool:
    if not row:
        return False
    rest = [re.sub(r"<br>|\s+", "", c.get("text", "")) for c in row[1:]]
    return all(not t or _PAGE_MARK.match(t) for t in rest)


def attachments(slug: str) -> dict:
    """규정의 별표·별지 → {'별표': {no: item}, '별지': {no: item}}.
    item: {kind, no, ref, label, title, basis, revision, deleted, deleted_on, text(Markdown), tables, chars[, dups]}.
    번호: '2', '2의2', '4-1', 별지 '제6호의2' → '6의2', '[별지 제9호 서식1]' → '9서식1'.
    번호가 없는 별표는 '무번호1'…로 두고, ref(검색어에 넣는 말)는 표 이름 — find 가 키·이름·근거(…관련)로 찾는다.
    삭제 표기('<삭제 2025.03.27.>', '삭제 <2020.03.20.>')가 머리에 있으면 deleted(뒤따르는 글은 그 서식이 아님),
    부칙의 개정문·'[별지1] 생 략'은 별표·별지가 아니다(앞 별표·별지의 끝으로만 쓴다)."""
    path = os.path.join(REG_DIR, slug, "index.html")
    try:
        st = os.stat(path)
    except OSError:
        return {"별표": {}, "별지": {}}
    key = (slug, st.st_size, int(st.st_mtime))
    if key in _CACHE:
        return _CACHE[key]
    with open(path, encoding="utf-8", errors="replace") as f:
        raw = f.read()
    p = _Parser()
    try:
        p.feed(raw)
        p.close()
    except Exception:
        return {"별표": {}, "별지": {}}
    blocks = p.blocks
    _join_rev(blocks)
    heads = []                                    # (블록 번호, 머리 정보, 머리가 표 첫 행에 있었는지)
    intro = None                                  # 바로 앞의 부칙 개정문 '[별표1]을 다음과 같이 신설한다' → (종류, 번호, 블록 번호)
    for i, b in enumerate(blocks):
        h, in_table = None, False
        if b["t"] == "p":
            h = _parse_head(b["text"])
        elif b["t"] == "table" and b["rows"] and _head_row(b["rows"][0]):
            h, in_table = _parse_head(b["rows"][0][0]["text"].replace("<br>", " ")), True
        if h and intro and i - intro[2] <= 2 and (h["kind"], h["no"]) == intro[:2]:
            h["skip"] = True                      # 개정문이 다른 내규에 넣는 별표(임원추천위원회 운영규정 부칙의 [별표1])
        if h:
            heads.append((i, h, in_table))
        if b["t"] == "p":
            t = _amend_target(b["text"])
            if t:
                intro = (*t, i)
    out = {"별표": {}, "별지": {}}
    nonum = 0
    art_titles = {}                               # 조문 번호 → 제목(본문의 첫 '제N조(제목)') — 이름 없는 별표에 쓴다
    for b in blocks:
        if b["t"] == "p":
            am = _ART_TITLE.match(b["text"])
            if am:
                art_titles.setdefault(am.group(1) + (f"의{am.group(2)}" if am.group(2) else ""), _clean(am.group(3)))
    for k, (i, h, in_table) in enumerate(heads):
        if h["skip"]:
            continue                              # 앞 별표·별지의 끝 표시로만 쓴다
        end = heads[k + 1][0] if k + 1 < len(heads) else len(blocks)
        if in_table and k + 1 < len(heads) and heads[k + 1][0] == i:
            end = i + 1
        lines, tables = [], 0
        seen = set()                              # 원문 HTML이 같은 표·문단을 겹쳐 담는 경우(글상자 등)가 있어 거듭 나온 것은 뺀다

        def _add(x, _seen=seen, _lines=lines):
            k = re.sub(r"\s+", "", x)
            if len(k) >= 30 or x.startswith("| "):  # 짧은 줄('년 월 일', '(서명)')은 원래 여러 번 나온다
                if k in _seen:
                    return False
                _seen.add(k)
            _lines.append(x)
            return True
        for j in range(i, end):
            b = blocks[j]
            if b["t"] == "p":
                if j == i:
                    continue                      # 머리 줄은 따로 적는다
                _add(b["text"])
            else:
                rows = b["rows"][1:] if (j == i and in_table) else b["rows"]
                md, lead = table_markdown(rows)
                for x in lead:
                    _add(x)
                if md and _add(md):
                    tables += 1
        head_text = blocks[i]["text"] if blocks[i]["t"] == "p" else blocks[i]["rows"][0][0]["text"].replace("<br>", " ")
        rev = " ".join(_REV.findall(head_text)) or " ".join(_REV_PAREN.findall(head_text)) or " ".join(x.strip(" ,") for x in _REV_BARE.findall(h["rest"]))
        rest = _BASIS.sub(" ", h["rest"])
        if h["basis"] and not _BASIS.search(h["rest"]):
            rest = _BASIS_BARE.sub(" ", rest)     # 괄호 없이 적은 '제9조 관련'
        rest = _strip_rev(re.sub(r"^\s*" + _CLOSE, "", rest))
        title, tb = "", ""
        if not h["deleted"] and len(re.findall(r"[가-힣]", rest)) < 2:   # 머리에 이름이 없으면 바로 아랫줄에서
            title, tb = _title_basis(lines)
            h["basis"] = h["basis"] or tb
        cells = []                                # 첫 표의 앞쪽 세 줄 칸(칸 안 첫 줄) — 서식 제목이 표 안에 있을 때
        for x in [x for x in lines if x.startswith("| ") and not x.startswith("|---")][:3]:
            cells += [c.strip().split("<br>")[0] for c in x.strip("|").split("|") if c.strip()]
        if h["deleted"]:                          # 삭제된 별표·별지 — 뒤따르는 글(붙임 등)은 그 서식이 아니다
            lines, tables, cells = [], 0, []
        for cand in [] if title else [rest] + [x for x in lines if not x.startswith("|")][:3] + cells:
            c = re.sub(r"\s*[(（]\s*[)）]$", "", re.sub(r"(?<=[가-힣)])\s*※.*$", "", cand or ""))   # '정보공개 청구서 ※ 색상이 어두운 칸은…'
            c = _clean(_REV_PAREN.sub(" ", _REV.sub(" ", c))).lstrip(":：.· ")
            if c[-1:] in "]〕" and not re.search(r"[\[〔(（]", c):
                c = c[:-1].strip()                # '[별표 1. 환자안전 보고체계]' — 이름까지 괄호에 넣은 머리
            if h["kind"] == "별표" and re.sub(r"\s+", "", c) in _GENERIC_TITLE:
                break                             # 표의 머리 칸부터는 이름이 아니다 — 근거 조문 제목으로 짓는다
            if (len(re.findall(r"[가-힣]", c)) >= 2 and len(c) <= 60 and "관련" not in c[-4:]
                    and not re.match(r"[<＜(\d]", c) and not _NOT_TITLE.match(c) and not re.search(r"[:：]\s*$", c)       # '건 명 :' 같은 적는 칸
                    and not (_ORG_RE and _ORG_RE.fullmatch(c.replace(" ", "")))):
                title = _squeeze(c)
                break
        if h["kind"] == "별표" and not h["deleted"] and (re.sub(r"\s+", "", title) in _GENERIC_TITLE or not title):
            am = re.search(r"제\s*(\d+)\s*조(?:\s*의\s*(\d+))?", h["basis"])
            at = art_titles.get(am.group(1) + (f"의{am.group(2)}" if am.group(2) else "")) if am else ""
            if at:
                title = at                        # 위임전결규칙 '[별표]<제6조관련>'(첫 칸 '구분') → 제6조 제목
            elif re.sub(r"\s+", "", title) in _GENERIC_TITLE:
                title = ""
        lines = _drop_merged_lines(lines)
        text = "\n".join(x for x in lines if x).strip()
        if h["deleted"] and not text:
            text = "(삭제된 " + h["kind"] + (f" — {h['deleted_on']} 삭제" if h["deleted_on"] else "") + ")"
        no = h["no"]
        if not no:
            nonum += 1
            no = f"무번호{nonum}"
        item = {"kind": h["kind"], "no": no, "label": _label(h["kind"], h["no"]), "title": title,
                "basis": h["basis"], "revision": rev, "deleted": h["deleted"], "deleted_on": h["deleted_on"],
                "text": text, "tables": tables, "chars": len(text)}
        bucket = out[h["kind"]]
        old = bucket.get(no)
        # 같은 번호가 또 나오면 '…관련'이 붙고 내용이 많은 쪽(정의)이 이긴다. 근거 조문이 다른 표였으면
        # 진 쪽을 dups 에 적어 둔다(원문에 같은 번호가 둘 — 알려 줄 수 있게)
        if old is None or (bool(item["basis"]), item["chars"]) > (bool(old["basis"]), old["chars"]):
            if old is not None:
                item["dups"] = old.get("dups", []) + ([old["basis"]] if old["basis"] and old["basis"] != item["basis"] else [])
            bucket[no] = item
        elif item["basis"] and item["basis"] != old["basis"] and item["basis"] not in old.get("dups", []):
            old.setdefault("dups", []).append(item["basis"])
    for bucket in out.values():                   # 검색어에 넣을 이름: 번호, 번호 없는 것은 표 이름(겹치면 내부 키)
        names = [it["title"] for it in bucket.values() if it["no"].startswith("무번호")]
        for it in bucket.values():
            it["ref"] = (it["title"] if it["no"].startswith("무번호") and it["title"] and names.count(it["title"]) == 1
                         and not re.match(r"\d", it["title"]) else it["no"])
    if len(_CACHE) > 300:
        _CACHE.clear()
    _CACHE[key] = out
    return out


def _k(s: str) -> str:
    """비교용: 띄어쓰기·괄호를 뺀다."""
    return re.sub(r"[\s\[\]〔〕【】［］(（)）<>＜＞〈〉❲❳「」]", "", str(s or ""))


def _num(d: str) -> str:
    """번호 숫자 → 앞의 0 을 뗀 꼴('05' → '5'). 자릿수가 터무니없이 많으면 int() 를 쓰지 않는다 —
    4300자리가 넘으면 ValueError 라 '여비규정 별표9999…'가 500·'도구 실행 중 오류'가 되던 것(그런 번호는 없음 안내로)."""
    return str(int(d)) if len(d) <= 9 else (d.lstrip("0") or "0")


def parse_no(q: str) -> str:
    """사람이 쓴 번호 → 원문 번호 꼴: '2'·'별표 2'·'제5호'·'5호 서식' → '5', '2의2'·'2-2', '제6호의2'·'별지 제6호의2 서식' → '6의2'.
    번호가 아니면 ''."""
    s = re.sub(r"\s+", "", str(q or ""))
    s = re.sub(r"^[\[〔【［(（<＜❲]?(?:별[표지])?", "", s)
    m = re.fullmatch(r"제?(\d+)(?:([-의])(\d+))?호?(?:의(\d+))?(?:서식(\d+)?)?[\]〕】］)）>＞❳]?", s)
    if not m:
        return ""
    a = _num(m.group(1))
    if m.group(5):
        return f"{a}서식{_num(m.group(5))}"        # '별지 제17호 서식1'

    if m.group(3):
        return f"{a}{m.group(2)}{_num(m.group(3))}"
    if m.group(4):
        return f"{a}의{_num(m.group(4))}"
    return a


def _no_alts(no: str) -> list:
    """'1의1' ↔ '1-1'(같은 가지 번호를 문서마다 다르게 적는다)."""
    return list(dict.fromkeys([no, no.replace("-", "의"), no.replace("의", "-")]))


def group(slug: str, kind: str, number: str, items: dict | None = None) -> list:
    """호 번호만 적었는데('별지9'·'별지 제9호 서식') 원문이 그 호를 '[별지 제9호 서식1]'~'[서식5]'로 나눠 둔 경우
    → 그 호의 서식들(서식 번호 순, 삭제 제외). 그런 호가 아니면 []. 원문 조문은 '[별지 제9호 서식]'처럼
    호 단위로 가리키므로 '없다'가 아니다 — find 가 None 일 때 부른다."""
    att = items if items is not None else (attachments(slug).get(kind) or {})
    no = parse_no(number)
    if not no or "서식" in no:
        return []
    for cand in _no_alts(no):
        pat = re.compile(re.escape(cand) + r"서식(\d+)")
        subs = [(int(m.group(1)), it) for k, it in att.items() if (m := pat.fullmatch(k)) and not it.get("deleted")]
        if subs:
            return [it for _, it in sorted(subs, key=lambda x: x[0])]
    return []


def find(slug: str, kind: str, number: str, loose: bool = True, items: dict | None = None):
    """번호·표기로 별표/별지 하나를 찾는다: '2', '별표 2', '1의2', '1-1'(='1의1'), '제3호', '별지 제6호의2 서식',
    번호 없는 별표의 키('무번호1', '별표무번호1')·표 이름('일상경비의 범위')·근거 조문('제24조 관련', '〔별표 1〕관련').
    번호 없는 별표 하나뿐인 규정은 '1'·'별표'도 그것. loose=False 면 이름·근거는 똑같을 때만(웹 검색창 — 낱말 검색과 헷갈리지 않게)."""
    att = items if items is not None else (attachments(slug).get(kind) or {})
    q = _clean(str(number or ""))
    if not q or not att:
        return None
    k = re.sub(r"^별\s*[표지]\s*", "", _k(q))
    if k in att:                                  # 내부 키 그대로('무번호1', '2의2')
        return att[k]
    live = [it for it in att.values() if not it.get("deleted")]
    only = live[0] if len(live) == 1 and live[0]["no"].startswith("무번호") else None
    if not k:                                     # '별표'만 — 하나뿐이면 그것
        return live[0] if len(live) == 1 else None
    no = whole = parse_no(q)
    if not no and loose and not re.search(r"조", q):     # '별표 2 국내여비'처럼 뒤에 말이 붙어도 번호로
        m = re.search(r"(\d+)\s*(?:([-의])\s*(\d+))?\s*(호)?(?:\s*의\s*(\d+))?", re.sub(r"^(별\s*[표지])\s*(제)?", "", q))
        if m and m.start() == 0:
            no = _num(m.group(1)) + (f"{m.group(2)}{_num(m.group(3))}" if m.group(3) else
                                      (f"의{_num(m.group(5))}" if m.group(5) else ""))
    if no:
        for cand in _no_alts(no):
            if cand in att:
                return att[cand]
        if no == "1" and only:
            return only                           # 번호 없는 별표 하나뿐인 규정의 '별표 1'
        if whole:
            return None                           # 번호만 적었는데 그 번호가 없음
    kq = _k(q)
    by = [it for it in att.values() if {k, kq} & {_k(it.get("title")), _k(it.get("basis")), _k(it.get("ref"))} - {""}]
    if by:
        return by[0]
    if not loose:
        return None
    am = re.search(r"제\s*(\d+)\s*조(?:\s*의\s*(\d+))?", q)            # '제24조 관련' → basis 로
    if am:
        want = f"제{am.group(1)}조" + (f"의{am.group(2)}" if am.group(2) else "")
        for it in att.values():
            if re.search(re.escape(want) + r"(?!\d|의)", it["basis"].replace(" ", "")):
                return it
    if len(k) >= 3:                               # 표 이름 일부('분임 지출원인행위') — 하나만 맞을 때
        part = [it for it in att.values() if k in _k(it.get("title"))]
        if len(part) == 1:
            return part[0]
    return None
