"""PDF 쪽의 표를 표로 읽는다 — 그어진 선으로 칸을 찾고, 글자 위치로 칸에 나눠 담는다.

pypdf 의 기본 추출은 칸 구분 없이 글만 이어 붙여 “1 58,477,000” 다음 줄의 “2”가 “58,477,0002”로 붙는다(금액을 잘못 읽는다).
한글에서 저장한 PDF 는 표 선과 낱말 위치가 그대로 남아 있어, 선이 있는 표는 칸(합친 칸 포함)까지 되살릴 수 있다.

 · 표가 있던 자리에는 표시(TOKEN)를 넣은 글과 표 목록을 돌려준다 — 글 다듬기(쪽머리 떼기·줄 잇기)가 끝난 뒤 blocks() 로 제자리에 끼운다
 · 확실하지 않으면(선이 없거나 칸이 둘이 안 됨) 표로 만들지 않고 예전처럼 글로 둔다
"""
from __future__ import annotations

import re

TOL = 3.0                               # 이만큼(pt) 안에 있는 선은 같은 선(겹줄·선 굵기)
MIN_LINE = 8.0                          # 이은 뒤에도 이보다 짧은 선은 무늬·글머리 기호
MAX_SEG = 40000                         # 도면처럼 선이 너무 많은 쪽은 표를 찾지 않는다
_TOKEN = re.compile(r"\s*\[\[표#(\d+)\]\]\s*")


def _cluster(vals: list) -> list:
    out: list = []
    for v in sorted(vals):
        if out and v - out[-1][-1] <= TOL:
            out[-1].append(v)
        else:
            out.append([v])
    return [sum(g) / len(g) for g in out]


def _merge(lines: list) -> list:
    """[(자리, 시작, 끝)] — 같은 자리에서 이어지거나 겹친 선을 하나로."""
    pos = _cluster([ln[0] for ln in lines])
    by: dict = {}
    for p, a, b in lines:
        by.setdefault(min(pos, key=lambda q: abs(q - p)), []).append((a, b))
    out = []
    for p, segs in by.items():
        segs.sort()
        ca, cb = segs[0]
        for a, b in segs[1:]:
            if a <= cb + TOL:
                cb = max(cb, b)
            else:
                out.append((p, ca, cb))
                ca, cb = a, b
        out.append((p, ca, cb))
    return [ln for ln in out if ln[2] - ln[1] >= MIN_LINE]


def _even_pitch(gs: list) -> float:
    """낱말 사이가 모두 똑같이 벌어진 줄(양쪽 맞춤)의 글자 폭. 나아간 거리 = 글자 수 × 폭 + 사이 이므로,
    글자 수가 다른 낱말을 견주면 폭과 사이가 따로 나온다. 사이가 없거나 고르지 않으면 0."""
    ns = [n for n, _ in gs]
    if len(set(ns)) < 2:
        return 0.0
    mx, my = sum(ns) / len(gs), sum(a for _, a in gs) / len(gs)
    p = sum((n - mx) * (a - my) for n, a in gs) / sum((n - mx) ** 2 for n in ns)
    gap = my - p * mx
    if p < 4 or not 0.2 * p < gap < 0.9 * p or any(abs(a - n * p - gap) > 0.1 * p for n, a in gs):
        return 0.0
    return p


class _Page:
    """쪽 하나에서 글 조각(위치)과 실제로 그은 선을 모은다."""

    def __init__(self, page):
        self.chunks, self.h, self.v, self.path, self.cur, self.start = [], [], [], [], None, None
        self.text = page.extract_text(visitor_text=self._text, visitor_operand_before=self._op) or ""
        self.ok = "".join(c[0] for c in self.chunks) == self.text      # 조각을 이은 것이 기본 추출과 같을 때만 위치를 믿는다
        self.low, self.high = float(page.mediabox.bottom), float(page.mediabox.top)
        self._g = None
        self.drop: set = set()                           # 쪽머리·쪽번호가 놓인 줄의 높이(running_lines)
        if self.ok:
            self._spaces()

    def _text(self, t, cm, tm, _font, _size):
        self.chunks.append((t, tm[4] * cm[0] + tm[5] * cm[2] + cm[4], tm[4] * cm[1] + tm[5] * cm[3] + cm[5]))

    def _spaces(self):
        """낱말 사이를 글자 위치로만 벌린 줄(공백 글자가 없다) — 벌어진 자리에 공백을 넣는다.
        한글은 글자 폭이 같으므로, 한글만 든 조각들에서 그 줄의 글자 폭을 재고 그보다 더 벌어진 곳을 낱말 사이로 본다."""
        idx = [i for i, c in enumerate(self.chunks) if c[0].strip()]
        rows: dict = {}
        for a, b in zip(idx, idx[1:]):
            (ta, xa, ya), (tb, xb, yb) = self.chunks[a], self.chunks[b]
            if abs(ya - yb) > 0.5 or xb <= xa or any("\n" in self.chunks[k][0] for k in range(a, b)):
                continue
            core = ta.lstrip()
            if re.fullmatch(r"[가-힣]+", core) and core == ta:
                rows.setdefault(round(ya), []).append((a, b, len(core), xb - xa))
        for gs in rows.values():
            pitch = min(adv / n for _, _, n, adv in gs)  # 가장 촘촘한 조각 = 사이가 벌어지지 않은 조각
            if len(gs) < 2 or not 4 <= pitch <= 40:
                continue
            pitch = _even_pitch([(n, adv) for _, _, n, adv in gs if adv < (n + 1.5) * pitch]) or pitch      # 단 사이처럼 넓은 곳은 빼고 잰다
            for a, b, n, adv in gs:
                gap = adv - n * pitch
                if 0.12 * pitch < gap < 3 * pitch and re.match(r"[가-힣「『(（\d]", self.chunks[b][0]):
                    t, x, y = self.chunks[a]
                    self.chunks[a] = (t + " ", x, y)

    def grids(self) -> list:
        if self._g is None:
            self._g = _grids(self.h, self.v) if self.h and self.v and len(self.h) + len(self.v) <= MAX_SEG else []
        return self._g

    def lines(self) -> dict:
        """높이 → 그 줄의 글(공백 뺌)."""
        out: dict = {}
        for t, x, y in self.chunks:
            if t.strip():
                k = next((k for k in (round(y), round(y) - 1, round(y) + 1) if k in out), round(y))
                out[k] = out.get(k, "") + re.sub(r"\s+", "", t)
        return out

    def _op(self, op, args, cm, _tm):
        if op not in (b"m", b"l", b"re", b"h", b"S", b"s", b"B", b"B*", b"b", b"b*", b"f", b"F", b"f*", b"n", b"c", b"v", b"y"):
            return

        def pt(x, y):
            x, y = float(x), float(y)
            return x * cm[0] + y * cm[2] + cm[4], x * cm[1] + y * cm[3] + cm[5]
        if op == b"m":
            self.cur = self.start = pt(*args[:2])
        elif op == b"l":
            p = pt(*args[:2])
            if self.cur:
                self.path.append(("l", self.cur, p))
            self.cur = p
        elif op == b"h":
            if self.cur and self.start:
                self.path.append(("l", self.cur, self.start))
            self.cur = self.start
        elif op == b"re":
            x, y, w, h = (float(a) for a in args[:4])
            self.path.append(("r", pt(x, y), pt(x + w, y + h)))
        elif op in (b"c", b"v", b"y"):
            self.cur = pt(*args[-2:])
        else:
            if op != b"n":                               # n: 자르기(clip)에만 쓴 길 — 그은 선이 아니다
                self._draw(op in (b"f", b"F", b"f*"))
            self.path, self.cur, self.start = [], None, None

    def _line(self, a, b):
        (x0, y0), (x1, y1) = a, b
        if abs(y0 - y1) <= 1 and abs(x0 - x1) > max(0.05, 2 * abs(y0 - y1)):   # 점선은 1pt 도 안 되는 조각 수천 개로 그린다 — _merge 가 잇는다
            self.h.append(((y0 + y1) / 2, min(x0, x1), max(x0, x1)))
        elif abs(x0 - x1) <= 1 and abs(y0 - y1) > max(0.05, 2 * abs(x0 - x1)):
            self.v.append(((x0 + x1) / 2, min(y0, y1), max(y0, y1)))

    def _draw(self, fill: bool):
        pts = [p for s in self.path for p in s[1:]]
        if not pts:
            return
        if fill:                                         # 채운 도형은 가늘 때만 선(넓은 것은 칸 바탕색)
            for s in self.path if all(s[0] == "r" for s in self.path) else [("r", (min(p[0] for p in pts), min(p[1] for p in pts)),
                                                                             (max(p[0] for p in pts), max(p[1] for p in pts)))]:
                (x0, y0), (x1, y1) = s[1], s[2]
                if abs(y1 - y0) <= 2.5:
                    self._line((x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2))
                elif abs(x1 - x0) <= 2.5:
                    self._line(((x0 + x1) / 2, y0), ((x0 + x1) / 2, y1))
            return
        for s in self.path:
            (x0, y0), (x1, y1) = s[1], s[2]
            if s[0] == "l":
                self._line(s[1], s[2])
            else:
                for a, b in (((x0, y0), (x1, y0)), ((x0, y1), (x1, y1)), ((x0, y0), (x0, y1)), ((x1, y0), (x1, y1))):
                    self._line(a, b)


def _grids(h: list, v: list) -> list:
    """서로 만나는 선 묶음마다 (세로줄 x 목록, 가로줄 y 목록(위→아래), 가로선, 세로선)."""
    h, v = _merge(h), _merge(v)
    if not h or not v:
        return []
    par = list(range(len(h) + len(v)))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for i, (y, x0, x1) in enumerate(h):
        for j, (x, y0, y1) in enumerate(v):
            if x0 - TOL <= x <= x1 + TOL and y0 - TOL <= y <= y1 + TOL:
                par[find(i)] = find(len(h) + j)
    groups: dict = {}
    for i in range(len(par)):
        groups.setdefault(find(i), []).append(i)
    out = []
    for g in groups.values():
        hs, vs = [h[i] for i in g if i < len(h)], [v[i - len(h)] for i in g if i >= len(h)]
        if len(hs) < 2 or not vs:
            continue
        # 양옆 선을 긋지 않은 표가 많다 — 가로선 끝을 표의 양옆으로 본다
        xs = _cluster([ln[0] for ln in vs] + [min(ln[1] for ln in hs), max(ln[2] for ln in hs)])
        ys = _cluster([ln[0] for ln in hs])[::-1]
        if len(xs) >= 3 and len(ys) >= 3 or len(xs) >= 4 and len(ys) >= 2:
            out.append((xs, ys, hs, vs))
    out.sort(key=lambda t: (t[0][-1] - t[0][0]) * (t[1][0] - t[1][-1]), reverse=True)

    def inside(t, k):
        cx, cy = (t[0][0] + t[0][-1]) / 2, (t[1][0] + t[1][-1]) / 2
        return t is not k and k[0][0] <= cx <= k[0][-1] and k[1][-1] <= cy <= k[1][0]

    def frame(k):
        """안에 표를 품은 테두리 상자(제목 칸 + 본문 칸) — 표가 아니라 꾸밈이니 안의 표를 살린다."""
        kids = [t for t in out if inside(t, k)]
        if not kids:
            return False
        box = list(_cells(k)[1].values())
        if len(box) <= 4:
            return True
        X, Y = k[0], k[1]
        size = lambda b: (X[b[1] + b[3]] - X[b[1]]) * (Y[b[0]] - Y[b[0] + b[2]])
        has = lambda b: any(X[b[1]] <= (t[0][0] + t[0][-1]) / 2 <= X[b[1] + b[3]]
                            and Y[b[0] + b[2]] <= (t[1][0] + t[1][-1]) / 2 <= Y[b[0]] for t in kids)
        return sum(size(b) for b in box if has(b)) > 0.5 * sum(size(b) for b in box)
    keep: list = []
    for t in [t for t in out if not frame(t)]:           # 진짜 표 안의 작은 표는 바깥 표의 칸 글로 둔다
        if not any(inside(t, k) for k in keep):
            keep.append(t)
    return keep


def _slot(edges: list, v: float, desc: bool = False):
    for i in range(len(edges) - 1):
        lo, hi = (edges[i + 1], edges[i]) if desc else (edges[i], edges[i + 1])
        if lo - 1 <= v < hi - (0 if desc else 1) or (i == len(edges) - 2 and not desc and v <= hi + 1):
            return i
    return None


def _cells(grid) -> tuple:
    """선이 없는 사이를 합친 칸 → (격자 → 칸 번호, {칸 번호: (행, 열, 행수, 열수)})."""
    xs, ys, hs, vs = grid
    R, C = len(ys) - 1, len(xs) - 1
    par = {(r, c): (r, c) for r in range(R) for c in range(C)}

    def find(k):
        while par[k] != k:
            k = par[k]
        return k
    wall_v = lambda r, c: any(abs(x - xs[c]) <= TOL and y0 - TOL <= (ys[r] + ys[r + 1]) / 2 <= y1 + TOL for x, y0, y1 in vs)
    wall_h = lambda r, c: any(abs(y - ys[r]) <= TOL and x0 - TOL <= (xs[c] + xs[c + 1]) / 2 <= x1 + TOL for y, x0, x1 in hs)
    for r in range(R):
        for c in range(C):
            if c + 1 < C and not wall_v(r, c + 1):
                par[find((r, c + 1))] = find((r, c))
            if r + 1 < R and not wall_h(r + 1, c):
                par[find((r + 1, c))] = find((r, c))
    groups: dict = {}
    for k in par:
        groups.setdefault(find(k), []).append(k)
    at, box = {}, {}
    for g in groups.values():
        r0, c0 = min(k[0] for k in g), min(k[1] for k in g)
        rn, cn = max(k[0] for k in g) - r0 + 1, max(k[1] for k in g) - c0 + 1
        if rn * cn == len(g):
            box[(r0, c0)] = (r0, c0, rn, cn)
            at.update({k: (r0, c0) for k in g})
        else:                                            # 네모가 아닌 칸(선이 끊긴 곳) — 합치지 않고 칸마다 둔다
            for k in g:
                box[k], at[k] = (*k, 1, 1), k
    return at, box


def _rows(box: dict, text: dict, R: int, C: int) -> list:
    """칸 → 화면·글이 쓰는 행 목록([{t, cs, rs}]). 시작하는 칸이 하나도 없는 행·열(겹친 선)은 없앤다."""
    rs = [r for r in range(R) if any(b[0] == r for b in box.values())]
    cs = [c for c in range(C) if any(b[1] == c for b in box.values())]
    rows = [[{"t": text.get(k, ""), "cs": max(1, sum(1 for c in cs if b[1] <= c < b[1] + b[3])),
              "rs": max(1, sum(1 for x in rs if b[0] <= x < b[0] + b[2]))}
             for k, b in sorted(box.items()) if b[0] == r] for r in rs]
    while rows and not any(c["t"] for c in rows[-1]) and all(c["rs"] == 1 for c in rows[-1]) \
            and not any(c["rs"] > len(rows) - 1 - i for i, r in enumerate(rows[:-1]) for c in r):
        rows.pop()
    return rows


BR = "\ue00b"                           # 표 칸 안에서 줄이 바뀐 자리(낱말 중간일 수도 있다) — join_cells 가 푼다
_PAGE_NUM = re.compile(r"[-–—]?\d{1,4}(?:/\d{1,4})?[-–—]?")
_NAME_NUM = re.compile(r"(?<![\d.])[-–—]\d{1,4}[-–—]$|^[-–—]\d{1,4}[-–—](?![\d.])")     # “인사규정 - 2 -”가 한 줄인 것
_DASH_NUM = re.compile(r"[-–—]\d{1,4}[-–—]$")
# 쪽 맨 위에 올 수 있는 본문의 머리 — 여러 쪽에서 같은 자리에 와도 지우지 않는다
_BODY_HEAD = re.compile(r"[■□▣]?[\[［〔【<＜(（]?(?:별[표지]|붙임|부칙|서식|참고)|제\d+[조장절관편호]|[①-⑳]|\d{1,2}\.|[가-하]\.|※|\d{2,3}(?:mm|㎜)[x×X]\d")      # 끝의 것은 서식의 용지 규격(“210㎜×297㎜”)
EDGE = 0.13                             # 쪽 위·아래에서 이 안쪽만 쪽머리·꼬리말 자리로 본다


def running_lines(pages: list) -> None:
    """쪽마다 같은 높이에 되풀이되는 쪽머리(규정 이름)·꼬리말·쪽 번호를 찾아 p.drop 에 적는다.
    글만 보면 “…복귀하는 것인사규정- 2 -을 말한다”처럼 문장 가운데 끼어들어, 어디까지가 본문인지 알 수 없다.
    본문의 표 머리처럼 되풀이되는 줄을 지우지 않게, 쪽의 맨 바깥 줄이고 본문과 떨어져 있을 때만."""
    pages = [p for p in pages if p.ok]
    if len(pages) < 2:
        return
    seen: dict = {}                                      # (위·아래, 높이, 모양) → [(쪽, 줄 높이)]
    for p in pages:
        h = p.high - p.low
        for y, t in p.lines().items():
            r = (y - p.low) / h
            if r > 1 - EDGE or r < EDGE:
                num = bool(_PAGE_NUM.fullmatch(t))
                shape = "#" if num else _NAME_NUM.sub("#", t)       # 숫자를 뭉뚱그리는 것은 쪽 번호뿐 — “별지 제1호”와 “별지 제2호”는 다른 줄이다
                if num or not _BODY_HEAD.match(t):
                    seen.setdefault((r > 0.5, shape), []).append((p, y))
    base = 2 if len(pages) < 6 else 3
    for (_, shape), at in seen.items():
        if len(shape) > 60 or not ("#" in shape or re.search(r"[가-힣A-Za-z]", shape)):
            continue
        need = base if "#" in shape else max(base, 0.3 * len(pages))     # 이름만 있는 쪽머리는 문서 내내 나온다
        groups: list = []                                # 높이가 같은 것끼리 — 뒤쪽 서식부터 여백이 달라지는 문서가 있다
        for p, y in sorted(at, key=lambda a: a[1]):
            if groups and y - groups[-1][0][1] <= 8:
                groups[-1].append((p, y))
            else:
                groups.append([(p, y)])
        counts = [len({id(p) for p, _ in g}) for g in groups]
        if max(counts) < need:
            continue
        for g, n in zip(groups, counts):
            for p, y in g if n >= 2 else []:
                if shape == "#" or not any(q[1][-1] - 2 <= y <= q[1][0] + 2 for q in p.grids()):   # 쪽마다 되풀이되는 표 머리
                    p.drop.add(y)
    for p in pages:
        ys = sorted(p.lines())
        keep = [y for y in ys if y not in p.drop]
        if not keep:
            p.drop = set()
            continue
        # 본문에 붙어 있거나(쪽마다 되풀이되는 표 머리) 본문 안쪽에 있는 줄은 본문이다.
        # “- 16 -”처럼 줄표로 싼 쪽 번호는 용지 규격 줄(“210㎜×297㎜”)에 바짝 붙어 있어도 맨 바깥이면 쪽 번호다
        rows = p.lines()
        near = {y: 2 if _DASH_NUM.search(rows.get(y, "")) else 14 for y in p.drop}
        p.drop = {y for y in p.drop if y > keep[-1] + near[y] or y < keep[0] - near[y]}


def page_text(page, tables: list) -> str:
    """쪽의 글. 표는 tables 에 [행…]으로 더하고 그 자리에 표시를 넣는다. 표를 못 읽으면 글만."""
    n = len(tables)
    t = join_cells(render(_Page(page), tables), tables[n:])
    return t


def join_cells(text: str, tables: list) -> str:
    """칸 안에서 바뀐 줄(BR)을 잇는다. 그 말을 이 문서가 다른 곳에서 붙여 썼으면 붙이고(“취소 확↵정되거나”), 근거가 없으면 한 칸 띄운다."""
    cells = [c for tb in tables for row in tb for c in row]
    if BR not in text and not any(BR in c["t"] for c in cells):
        return text
    corpus = text + "\n" + "\n".join(c["t"] for c in cells)
    seen: dict = {}

    def one(m):
        left, right = m.group(1), m.group(2)
        if (left, right) not in seen:
            a = (r"(?<![가-힣])" if len(left) < 3 else "") + re.escape(left)
            seen[left, right] = len(re.findall(a + re.escape(right), corpus)) > len(re.findall(a + " " + re.escape(right), corpus))
        return left + ("" if seen[left, right] else " ")

    def fix(s):
        return re.sub(r"([가-힣]{1,3})" + BR + r"(?=([가-힣]{1,2}))", one, s).replace(BR, " ")
    for c in cells:
        c["t"] = fix(c["t"])
    return fix(text)


def render(p: "_Page", tables: list) -> str:
    if not p.ok:
        return p.text
    if p.drop:
        kept, skip = [], False
        for t, x, y in p.chunks:
            if t.strip():
                skip = any(abs(round(y) - d) <= 1 for d in p.drop)
            if not skip:
                kept.append((t, x, y))
        p.chunks, p.drop = kept, set()
    plain = "".join(c[0] for c in p.chunks)
    grids = p.grids()
    if not grids:
        return plain
    info = [(g, *_cells(g)) for g in grids]
    got: list = [{} for _ in grids]
    out: list = []                                       # 글 조각 또는 표 번호
    where = None
    for t, x, y in p.chunks:
        if t.strip():
            where = next((i for i, (g, _, _) in enumerate(info)
                          if g[0][0] - 2 <= x <= g[0][-1] + 2 and g[1][-1] - 1 <= y <= g[1][0] + 1), None)
            if where is not None:
                g, at, _ = info[where]
                r, c = _slot(g[1], y, True), _slot(g[0], x + 0.5)
                if r is None or c is None:
                    where = None
                else:
                    got[where].setdefault(at[(r, c)], []).append((t, y))
                    if where not in out:
                        out.append(where)
                    continue
        elif where is not None:                          # 표 안의 줄바꿈·빈칸
            continue
        out.append(t)
    res = []
    for o in out:
        if isinstance(o, str):
            res.append(o)
            continue
        text = {}
        for k, parts in got[o].items():
            s, last = "", None
            for t, y in parts:
                if last is not None and abs(y - last) > 3 and s and not s.endswith(" "):
                    s += BR if re.search(r"[가-힣]$", s) and re.match(r"[가-힣]", t) else " "
                s += t
                last = y
            text[k] = re.sub(r"\s+", " ", s).strip()
        g, _, box = info[o]
        if sum(1 for v in text.values() if v) < 2:       # 글이 든 칸이 하나뿐 — 테두리 상자
            res.append("\n" + "\n".join(v for v in text.values() if v) + "\n")
            continue
        tables.append(_rows(box, text, len(g[1]) - 1, len(g[0]) - 1))
        res.append(f"\n[[표#{len(tables) - 1}]]\n")
    return "".join(res)


def blocks(text: str, tables: list) -> list:
    """표시가 든 글 → 문단·표 블록(표시가 문단 가운데로 이어 붙었어도 그 자리에서 나눈다)."""
    out: list = []
    pos = 0
    for m in _TOKEN.finditer(text):
        out += [{"type": "p", "text": ln.rstrip()} for ln in text[pos:m.start()].split("\n")]
        if int(m.group(1)) < len(tables):
            out.append({"type": "table", "rows": tables[int(m.group(1))]})
        pos = m.end()
    return out + [{"type": "p", "text": ln.rstrip()} for ln in text[pos:].split("\n")]


def complete(text: str, tables: list) -> bool:
    """글을 다듬는 동안 표 자리가 하나도 사라지거나 겹치지 않았는지."""
    return sorted(int(n) for n in _TOKEN.findall(text)) == list(range(len(tables)))


def row_texts(rows: list) -> list:
    """표 → 줄마다 칸 수가 같은 글("칸 | 칸"). 아래로 합친 칸은 줄마다 되풀이하고(그 줄만 봐도 뜻이 통하게 — 열도 밀리지 않는다),
    옆으로 합친 칸의 나머지 자리는 비워 둔다."""
    held: dict = {}                                      # 열 → (남은 줄 수, 글)
    out = []
    for row in rows:
        line: dict = {}
        for c in [c for c, (n, _) in held.items() if n > 0]:
            line[c] = held[c][1]
            held[c] = (held[c][0] - 1, held[c][1])
        col = 0
        for cell in row:
            while col in line:
                col += 1
            t = cell["t"].replace("|", "/")
            for k in range(cell["cs"]):
                line[col + k] = t if k == 0 else ""
                if cell["rs"] > 1:
                    held[col + k] = (cell["rs"] - 1, line[col + k])
            col += cell["cs"]
        out.append(" | ".join(line.get(c, "") for c in range(max(line, default=-1) + 1)))
    return out


def to_text(bs: list) -> str:
    lines: list = []
    for b in bs:
        lines += row_texts(b["rows"]) if b["type"] == "table" else [b["text"]]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
