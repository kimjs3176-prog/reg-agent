"""기관 내규 관리 규정(사규관리규정·내규관리규칙 등) 조문에서 제·개정 절차를 뽑아 단계별로 정리한다.

기관마다 절차(사전예고·일상감사·심의·결재)가 달라 고정된 절차표를 줄 수 없다. 대신 그 기관 규정의 조문을
제목·본문 낱말로 단계(입안 → 검토·협의 → 의견수렴 → 일상감사 → 심의 → 확정 → 공포·시행)에 나눠 담고,
조문마다 기간(7일 전까지·20일 이상)·담당(주무부서의 장·내규심의위원회)·요지를 붙인다.
AI 를 쓰지 않는 규칙 기반 추출이라 근거 조문 번호를 항상 함께 낸다 — 에이전트는 이 정리를 뼈대로 원문을 확인한다.
"""
import re

# (키, 이름, 조문 제목 낱말, 본문 낱말 — 제목이 없을 때만)
PHASES = [
    ("draft", "입안", r"입안|기안|발의|제안(?!\s*설명)|제[·․ㆍ]?개정\s*(?:요청|신청|절차)|개정\s*절차|제정\s*절차|작성\s*및\s*제출|제출",
     r"(?:내규|사규|원규|규정)안을?\s*(?:작성|입안)"),
    ("review", "사전검토·협의", r"사전\s*검토|검토|심사|협의|법률\s*자문|법무|부패\s*영향|규제\s*심사|영향\s*평가|인권|성별",
     r"사전검토|협의하여야|부패영향평가"),
    ("opinion", "의견수렴·사전예고", r"예고|의견|노동조합|노조|공청|게시\s*및\s*의견",
     r"사전예고|의견을\s*(?:수렴|들어|조회)"),
    ("audit", "일상감사", r"일상\s*감사|감사", r"일상감사"),
    ("deliberate", "심의·의결", r"심의|의결|부의|제안\s*설명|위원회의?\s*(?:개최|소집|회의|운영|기능|설치)|회의$|개최|소집",
     r"위원회에\s*(?:부의|심의)|심의를\s*(?:거|요청)"),
    ("confirm", "확정·결재·승인", r"확정|결재|승인|재가|보고|주무\s*기관|이사회|제정\s*권자|권한", r"결재를\s*받아|승인을\s*받"),
    ("enforce", "공포·시행·공개", r"공포|공고|시행|게시|공시|통보|배포|등재|등록|효력의?\s*발생|공개", r"공포|시행일"),
]
# 이보다 적은 단계만 찾으면 '일부만 정리됨'으로 알린다(입안·심의·확정·시행 중 몇 개는 대개 있다)
PARTIAL_MIN = 3
# 제목에 여러 단계 낱말이 섞이면 더 좁은 단계를 먼저(입안은 마지막)
_MATCH_ORDER = ("opinion", "audit", "review", "deliberate", "confirm", "enforce", "draft")
# 절차가 아니라 형식·조직·관리 조문 — 단계에 넣지 않는다
_SKIP = re.compile(r"목적|(?<!규)정의|적용\s*범위|해석|체제|체계|형식|용어|고유\s*번호|명칭|원본|편철|대장|효력|구성|임기|간사|"
                   r"회의록|수당|비공개|부분\s*공개|편람|정보\s*시스템|단계|순위|번호|기재|표기|문체|약칭|분류|위원의|위원장의?\s*직무|"
                   r"제척|기피|회피|보안|서식|관리\s*책임|정비|준용|위임|세칙|시행\s*세칙|규제\s*입증|입증\s*위원회|교육|발간|배부|편집")
# 생략·특례 — 따로 모은다(경미한 변경·긴급·적용 배제)
_SPECIAL = re.compile(r"특례|생략|경미|적용\s*배제|긴급|예외|간이|서면\s*심의")

_DUR = re.compile(r"(?:(\d+)\s*(일|개월|주|시간)\s*(이상|이내|전까지|전에|전|간|까지|안에|내)?)|(지체\s*없이|즉시)")
_ACTOR = re.compile(r"(?<![가-힣])((?:[가-힣]{1,10}부서의\s*장|결재권자|[가-힣]{1,10}부서장|[가-힣]{1,12}위원회|이사회|"
                    r"[가-힣]{0,4}(?:원장|사장|이사장|대표이사|기관장|본부장|실장|감사실장|상임감사|감사인|감사)|주무기관(?:의\s*장)?))"
                    r"(?:은|는|이|가|에게|에|의|과|와|로부터)")
_NOTE = re.compile(r"<\s*(?:개정|신설|전문개정|본조신설|삭제)[^>]*>|\[[^\]]*(?:개정|신설|제목변경|이동)\s*\d[^\]]*\]")


def _norm(s):
    return re.sub(r"\s+", "", s or "")


def body_of(text: str) -> str:
    """'규정명 제N조(제목) 본문' → 본문."""
    m = re.search(r"제\s*\d+\s*조(?:\s*의\s*\d+)?\s*(?:\([^)]*\))?\s*", text or "")
    return (text[m.end():] if m else text or "").strip()


def _clean(t: str) -> str:
    return re.sub(r"\s+", " ", _NOTE.sub("", t or "")).strip()


def phase_of(art_title: str, body: str):
    """조문 → 단계 키(또는 'special', None)."""
    t = _norm(art_title)
    if t:
        if _SPECIAL.search(t):
            return "special"
        if _SKIP.search(t) and (re.search(r"규제입증|입증위원회", t) or
                                not re.search(r"입안|심의|예고|감사|공포|시행$|확정|의견|개최|소집|효력의?발생", t)):
            return None
        rts = {k: rt for k, _n, rt, _rb in PHASES}
        for key in _MATCH_ORDER:                      # '입안예고'는 입안이 아니라 예고, '입안 등'만 입안
            if re.search(rts[key], t):
                return key
        return None
    head = _clean(body)[:200]
    for key, _name, _rt, rb in PHASES:
        if re.search(rb, head):
            return key
    return None


def durations(body: str) -> list:
    out = []
    for m in _DUR.finditer(_clean(body)):
        s = m.group(4) or f"{m.group(1)}{m.group(2)}" + (f" {m.group(3)}" if m.group(3) else "")
        s = re.sub(r"\s+", " ", s)
        if m.group(1) and not m.group(3) and m.group(2) == "일":
            continue                       # '3일'만 있으면 날짜·횟수일 수 있다 — 기한 꼴만
        if s not in out:
            out.append(s)
    return out[:4]


def actors(body: str) -> list:
    out = []
    for m in _ACTOR.finditer(_clean(body)):
        a = re.sub(r"\s+", " ", m.group(1)).strip()
        a = re.sub(r"^(?:다만|이|그|해당|각|및|또는|이하|같은|따른|의한)\s", "", a)
        if len(a) < 2 or a.endswith("일상감사") or re.search(r"(?:에는|에서|하는|하고|경우)[가-힣]", a) or re.fullmatch(r"감사", a) and "일상감사" in body:
            continue
        if a not in out and not any(a in x for x in out):
            out.append(a)
    return out[:3]


_END = r"(?:한다|된다|있다|없다|아니한다|않는다|따른다|둔다|정한다)"


def _first(t: str, limit: int) -> str:
    m = re.search(r"^(.+?" + _END + r")\.", t)
    s = m.group(1) + "." if m else t
    return s if len(s) <= limit else s[:limit].rstrip() + "…"


def gist(body: str, limit: int = 170, paras: int = 3) -> str:
    """항마다 첫 문장(최대 paras 항) — '규정은 이사회 의결… ② 규칙은 이사장 결재…'처럼 뒤 항의 갈래도 보이게."""
    t = _clean(body)
    parts = [p.strip() for p in re.split(r"(?:^|\s)(?=[①-⑳])", t) if p.strip()]
    if len(parts) <= 1:
        return _first(re.sub(r"^①\s*", "", t), limit)
    out, used = [], 0
    for p in parts[:paras]:
        s = p[0] + " " + _first(p[1:].strip(), limit)
        if out and used + len(s) > limit * 2.5:       # 너무 길면 앞 항까지만
            break
        out.append(s)
        used += len(s)
    more = f" (외 {len(parts) - len(out)}개 항)" if len(parts) > len(out) else ""
    return " ".join(out) + more


# 따로 조문이 없을 때 본문에서 찾아 줄 단계·낱말
MENTION = {"audit": r"일상\s*감사", "opinion": r"사전\s*예고|의견\s*(?:수렴|조회)", "minor": r"경미한"}
_DEFN = re.compile(r"목적|(?<!규)정의|용어|적용범위")         # 정의 조문의 '경미한 사항'·'이사회 의결' 같은 말은 절차가 아니다
# '이 규정에 정하지 아니한 사항과 시행에 필요한 사항은 …' 같은 맺음 조문은 절차가 아니다
_TAIL = re.compile(r"^(?:①\s*)?(?:이|본)\s*(?:규정|규칙|세칙|지침|요령)에\s*(?:서\s*)?(?:정하지|규정하지|정한\s*것\s*외)")


def snippet(body: str, rx: str, width: int = 70) -> str:
    t = _clean(body)
    m = re.search(rx, t)
    if not m:
        return ""
    a, b = max(0, m.start() - width), min(len(t), m.end() + width)
    return ("…" if a else "") + t[a:b] + ("…" if b < len(t) else "")


def extract(articles: list) -> dict:
    """articles: [{reg, no, label, art_title, body}] → {phase_key: [item…], 'special': [...]}.
    item: {reg, label, art_title, days, who, gist}"""
    res = {k: [] for k, *_ in PHASES}
    res["special"] = []
    res["mentions"] = {k: [] for k in MENTION}
    for a in articles:
        body = a.get("body") or ""
        if not _clean(body) or re.fullmatch(r"삭제.*", _clean(body)):
            continue
        k = None if _TAIL.search(_clean(body)) else phase_of(a.get("art_title", ""), body)
        for mk, rx in MENTION.items():                 # 단계 조문이 따로 없어도 다른 조문 본문에 들어 있을 수 있다
            if mk != k and not _DEFN.search(_norm(a.get("art_title", ""))) and re.search(rx, _clean(body)):
                res["mentions"][mk].append({"reg": a.get("reg", ""), "label": a.get("label", ""),
                                            "art_title": a.get("art_title", ""), "snip": snippet(body, rx)})
        if not k:
            continue
        res[k].append({"reg": a.get("reg", ""), "label": a.get("label", ""), "art_title": a.get("art_title", ""),
                       "days": durations(body), "who": actors(body), "gist": gist(body), "body": _clean(body)})
    return res


def render(org_name: str, regs: list, res: dict, link=None, minor=None, public=None, target=None, hints=None) -> str:
    """정리 결과를 에이전트가 읽기 좋은 글로."""
    regs_s = ", ".join(f"「{r}」" for r in regs)
    out = [f"## {org_name} 내규 제·개정 절차 — {regs_s} 조문에서 정리",
           "※ 규정 원문의 조문을 단계별로 모은 자동 정리입니다. 기간·담당·심의 방식은 반드시 근거 조문 원문(get_article)으로 "
           "확인한 뒤 답하세요. 이 규정에 없는 단계는 다른 내규(감사·이사회 규정 등)에 있을 수 있습니다."]
    if target:
        out.insert(1, target)
    found = [nm for k, nm, *_ in PHASES if res.get(k) or (res.get("mentions") or {}).get(k)]
    if len(found) < PARTIAL_MIN:                       # 단계를 몇 개밖에 못 찾았으면 맨 앞에 알린다
        out.insert(1, f"⚠ 절차 일부만 정리됨 — 이 규정에서 찾은 단계는 {'·'.join(found) or '없음'}뿐입니다. "
                      "빠진 단계는 원문(get_regulation)이나 다른 내규에서 확인해야 하며, 사용자에게 일부만 정리됐다고 알려 주세요.")

    def ref(it):
        return f"「{it['reg']}」 {it['label']}" + (f"({it['art_title']})" if it["art_title"] else "")

    def item(it):
        bits = [f"- {ref(it)}: {it['gist']}"]
        meta = []
        if it["days"]:
            meta.append("기간 " + "·".join(it["days"]))
        if it["who"]:
            meta.append("담당 " + "·".join(it["who"]))
        if meta:
            bits.append(f"  ({' / '.join(meta)})")
        return "".join(bits)

    n, missing = 0, []
    for key, name, *_ in PHASES:
        items = res.get(key) or []
        if public is False and key == "opinion":
            items = [x for x in items if not re.search(r"대국민|국민", x["art_title"] + x["gist"])] or items
        if not items:
            men = (res.get("mentions") or {}).get(key) or []
            if men:
                n += 1
                out.append(f"\n### {n}. {name} (따로 정한 조문은 없고 다른 조문 본문에 나옵니다)")
                out += [f"- {ref(x)}: {x['snip']}" for x in men[:3]]
            else:
                missing.append(name)
            continue
        n += 1
        out.append(f"\n### {n}. {name}")
        out += [item(x) for x in items[:5]]
        if len(items) > 5:
            out.append(f"- …외 {len(items) - 5}개 조문")
    sp = res.get("special") or []
    if minor:
        mm = [x for x in sp if re.search(r"경미|생략|간이", x["art_title"] + x["body"])]
        out.append("\n### 경미한 변경일 때")
        men = [x for x in (res.get("mentions") or {}).get("minor") or [] if (x["reg"], x["label"]) not in {(y["reg"], y["label"]) for y in mm}]
        out += [item(x) for x in mm[:5]] + [f"- {ref(x)}: {x['snip']}" for x in men[:4]]
        if not mm and not men:
            out.append("- 이 규정에서 경미한 변경의 생략·특례 조문을 찾지 못했습니다 — 위 절차를 모두 거치는 것으로 보고 원문을 확인하세요.")
        sp = [x for x in sp if x not in mm]
    if sp:
        out.append("\n### 생략·특례(해당할 때만)")
        out += [item(x) for x in sp[:5]]
    if public:
        pub = [x for x in res.get("opinion") or [] if re.search(r"대국민|국민|홈페이지|외부", x["body"])]
        if not pub:
            out.append("\n※ 국민 권리·의무 관련 내규의 대국민 사전예고 조문은 이 규정에서 찾지 못했습니다 — 다른 내규를 확인하세요.")
    if missing:
        out.append(f"\n이 규정에서 찾지 못한 단계: {'·'.join(missing)} — 다른 내규에 있거나 거치지 않는 단계일 수 있습니다.")
    for name, line in (hints or {}).items():          # 단계 이름 → 이 규정에 그 단계 조문이 없을 때 덧붙일 안내
        if name in missing or not res.get(next((k for k, nm, *_ in PHASES if nm == name), ""), []):
            out.append(line)
    if link:
        out.append("\n원문: " + " · ".join(f"「{r}」 {link(r)}" for r in regs))
    return "\n".join(out)
