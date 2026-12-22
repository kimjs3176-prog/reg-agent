"""풀어 말한 질문을 내규 용어로 — “부모님 돌아가시면 휴가 며칠” → “경조사 휴가 며칠”.

내규에는 “다른 일을 겸해서”·“억울하면” 같은 말이 없어 낱말로 찾으면 엉뚱한 조문이 나온다.
자문(reg_agent)·웹 답변(naegyu_server)·MCP 검색(naegyu_mcp)이 함께 쓴다. 기관마다 쓰는 말이 달라
용어 여럿을 적어 두고, 그 기관 원문에 있는 것만 쓴다.
"""
import re

# 풀어 말한 표현 → 내규 용어(앞의 것부터 원문에 있는 말을 쓰고, 나머지는 같은 말로 함께 찾는다)
_KIN = r"(?:부모님?|아버지|어머니|아버님|어머님|할머니|할아버지|조부모님?|외조부모님?|장인|장모|시부모님?|시아버지|시어머니|배우자|남편|아내|형제|자매|가족|친척)"
PHRASES = [(re.compile(p), t) for p, t in (
    (r"(?:아내|와이프|배우자|집사람)\S{0,2}\s*(?:아이|아기|애)?\S{0,1}\s*(?:출산(?:하|했|해)|낳)\S*", ["배우자출산", "배우자 출산", "출산휴가", "출산", "경조사", "특별휴가"]),
    (r"(?<![가-힣])(?:아이|아기|애기|애|자녀|쌍둥이)\S{0,2}\s*(?:태어나|낳)\S*", ["배우자출산", "배우자 출산", "출산휴가", "출산", "경조사", "특별휴가"]),
    (_KIN + r"\S{0,2}\s*(?:상을?\s*당|돌아가|세상을?\s*(?:떠|뜨)|별세)\S*|(?<![가-힣])상을?\s*당(?:하|했)\S*|(?<![가-힣])초상(?:집|\s*났|\s*나)\S*", ["경조사", "경조휴가", "특별휴가", "청원휴가", "경조", "사망"]),
    (r"(?:결혼|장가|시집)\s*(?:하면|하게|할\s*때|가면|갈\s*때|식)\S*", ["경조사", "경조휴가", "특별휴가", "청원휴가", "경조", "결혼"]),
    (r"(?:다른|딴)\s*(?:일(?![자정반부시])|직업|회사\s*일|직장)\S{0,2}\s*(?:도|을|를)?\s*(?:겸|같이|함께|병행|해도|하면|할|가져|다녀)\S*|투\s*잡\S*|(?<![가-힣])(?:부업(?!무)|(?:알바|아르바이트)(?!생|\s*채용))\S*|개인\s*사업(?:도|을|해도|하면|할)\S*", ["겸직", "겸업", "영리업무", "영리행위", "겸무"]),
    (r"(?:징계\S{0,3}\s*(?:받\S*)?\s*)?(?:억울|불복)\S*", ["재심", "재심의", "재심청구", "이의신청", "소청"]),
    (r"(?:회사|직장)?\S{0,2}\s*(?:그만\s*두|퇴사\s*(?:하|할|를))\S*", ["의원면직", "사직", "퇴직", "면직"]),
    (r"(?:월급|급여일|월급날)\S{0,2}\s*(?:언제|며칠)\S*|(?<![가-힣])(?:월급날|월급\s*(?:주는|나오는|받는)\s*날)\S{0,2}", ["보수지급일", "보수의 지급", "급여지급일", "지급일"]),
    (r"(?<![가-힣])술\S{0,1}\s*(?:마시|마셔|먹|사|결제)\S*", ["유흥업소", "유흥업종", "유흥", "주류"]),
    (r"(?:회사|직장|사무실|근무|일하|출근|퇴근|출퇴근|작업|업무)\S{0,4}\s*(?:길에|중에|다가|하다가)?\s*다(?:치|쳤|쳐)\S*", ["재해보상", "업무상 재해", "업무상재해", "산업재해", "재해"]),
    (r"(?:몸이|몸도|배가|머리가)?\s*(?<![가-힣])(?:아파|아프|아플)\S*|(?<![가-힣])(?:몸살|감기)\S*", ["병가", "인병휴가", "질병휴가"]),
    (r"명절\S{0,1}\s*(?:에|마다)?\s*(?:돈|보너스|떡값|선물비)\S*|떡값\S*", ["명절복리비", "명절상여금", "명절휴가비", "명절지원비", "명절수당", "명절"]),
    (r"(?:주말|휴일|토요일|일요일|공휴일|쉬는\s*날)\S{0,2}\s*(?:일하|일해|일했|나와서\s*일|출근하|출근해)\S*", ["휴일근무", "대체휴무", "대체휴일", "보상휴가", "휴일근로"]),
    (r"(?<![가-힣])이사(?:를|\s)?\s*(?:가면|가게|갈\s*때|하면|할\s*때|비용|비(?!위))\S*(?:\s*이사비\S*)?", ["이전비", "부임"]),
    (r"(?<![가-힣])(?:군대|입대)\S*(?:\s*(?:가면|가게|갈|가야)\S*)?", ["병역", "군복무", "입영"]),
    (r"(?:잃어\s*버리|잃어\s*버렸|잃어\s*버려)\S*", ["분실", "망실"]),
    (r"물어\s*내(?:야|라|나|면)\S*", ["변상", "배상"]),
    (r"(?:친척|가족|친구|지인|배우자|남편|아내)\S{0,2}\s*(?=(?:\S+\s+){0,2}\S*(?:입찰|계약|납품|거래))", ["사적이해관계자", "이해관계자"]),
    (r"임신(?![기부])\S{0,3}\s*(?=(?:\S+\s+){0,2}(?:줄|단축|일찍|덜))", ["모성보호시간", "임신기", "모성보호"]),
    (r"출장비\S{0,1}\s*(?=언제까지|언제|정산|며칠)", ["여비"]),
    (r"(?<![가-힣])(?:내\s*차|자가용|개인\s*차\S{0,1}|자차)\S{0,2}(?=\s|$)", ["자가용", "자가운전", "자기차량", "개인차량"]),
)]


def to_terms(q: str, has):
    """(바꾼 질문, [[쓴 용어, 같은 뜻의 다른 용어…], …]). has(용어) — 그 기관 원문에 있는 말인지."""
    q, said = str(q or "")[:1000], []
    for rx, terms in PHRASES:
        if rx.search(q):
            have = [t for t in terms if has(t)]
            w = next((t for t in have if " " not in t), None)
            if w:
                q = rx.sub(f" {w} ", q, count=1)
                said.append([w] + [t for t in have if t != w])
    return re.sub(r"\s+", " ", q).strip() if said else q, said


# 서식 이름 — 같은 서식을 기관마다 달리 부른다
_FORM_SAME = [("해외출장", "국외출장", "공무국외", "국외여행"), ("사직서", "사직원", "퇴직원", "퇴직신청"),
              ("휴가신청", "휴가원", "휴가계"), ("육아휴직", "휴직신청", "휴직원", "휴직계", "휴직"),
              ("이의신청", "재심청구", "재심신청", "재심의"), ("겸직", "겸업", "영리업무")]
_FORM_FILL = re.compile(r"(?<![가-힣])(?:갈|할|쓸|낼|받을|하는|내는|쓰는|제출하는|제출할|필요한|때|관련|서류|양식|서식)(?![가-힣])")


def form_names(q: str, has) -> list:
    """서식 이름으로 못 찾은 말 → 그 기관 서식 이름에 있는 비슷한 말들. has(말) — 이름에 그 말이 든 서식이 있는지."""
    q2, said = to_terms(q, has)
    out = [t for ts in said for t in ts]
    q2 = re.sub(r"\s+", " ", _FORM_FILL.sub(" ", q2)).strip()
    sq = q2.replace(" ", "")
    for g in _FORM_SAME:
        if any(w in sq for w in g):
            out += [w for w in g if w not in sq and has(w)]
    if q2 != str(q or "").strip() and len(q2) >= 2:
        out.append(q2)
    return list(dict.fromkeys(out))


# ── 잘못 친 말·붙여 쓴 말 바로잡기 — 이 기관 내규에 한 번도 없는 낱말만 본다 ──
_CONFUSE = [set("ㅔㅐㅖㅒ"), set("ㅣㅢㅟ"), set("ㅚㅙㅞ")]       # 소리가 같거나 비슷해 흔히 헷갈리는 홀소리
_JOSA_END = re.compile(r"(?:에서|으로|까지|부터|에게|을|를|은|는|이|가|의|에|로|와|과|도)$")


def word_freq(texts) -> dict:
    """글 여럿 → {낱말: 나온 횟수} (두 글자 이상 한글 낱말)."""
    from collections import Counter
    c = Counter()
    for t in texts:
        c.update(re.findall(r"[가-힣]{2,12}", t or ""))
    for w, n in list(c.items()):                     # '상한액은' → '상한액'도 있는 말로
        b = re.sub(r"(?:에서|으로|을|를|은|는|에)$", "", w)
        if b != w and len(b) >= 3:
            c[b] += n
    return {w: n for w, n in c.items() if n >= 2}     # 한 번만 나온 말은 쓰지 않는다(메모리)


def _jamo(ch: str):
    n = ord(ch) - 0xAC00
    return n // 588, "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"[n // 28 % 21], n % 28


def _typo_of(w: str, v: str, rare) -> bool:
    """v 를 한 글자 안에서 자모 하나 잘못 친 것이 w 인가. '소비자'·'소지자', '이사장'·'지사장'처럼 다른 낱말일 때가 많아
    헷갈리는 홀소리('징게')이거나, 내규에서 거의 안 쓰는 글자('재탱근무'의 탱)일 때만 잘못 친 것으로 본다."""
    d = [(a, b) for a, b in zip(w, v) if a != b]
    if len(d) != 1:
        return False
    a, b = map(_jamo, d[0])
    if sum(x != y for x, y in zip(a, b)) != 1:
        return False
    if a[1] != b[1] and any(a[1] in g and b[1] in g for g in _CONFUSE):
        return True
    return len(w) >= 3 and rare(d[0][0])


def _split(w: str, freq) -> list:
    """붙여 쓴 말을 내규에 있는 낱말 2~3개로 — '법인카드사용제한' → 법인카드·사용제한. 못 나누면 []."""
    n, ok = len(w), lambda x: freq.get(x, 0) >= 2
    two = [(w[:i], w[i:]) for i in range(2, n - 1)]
    three = [(w[:i], w[i:j], w[j:]) for i in range(2, n - 3) for j in range(i + 2, n - 1)]
    for cands in (two, three):
        got = [c for c in cands if all(map(ok, c))]
        if got:
            return list(max(got, key=lambda c: min(freq[x] for x in c)))
    return []


# 풀이말('궁금합니다'·'가능한가')은 낱말로 보지 않는다
VERBISH = re.compile(r"(?:다|요|까|죠|해|돼|나|면|니|려고|는지|한가|인가|은가|던데|거나|아서|어서|해서)$")


def fix_words(q: str, freq, absent) -> tuple:
    """(고친 질문, [(적은 말, 찾은 말)…]). freq — 이 기관 내규의 낱말 횟수, absent(말) — 내규에 없는 말인지."""
    q, notes, seen, total = str(q or "")[:1000], [], {}, sum(freq.values())

    def rare(ch):                                    # 낱말 1만 개에 한 번도 안 나오는 글자(내규가 적으면 판단하지 않는다)
        if ch not in seen:
            seen[ch] = total >= 20000 and sum(n for v, n in freq.items() if ch in v) * 10000 < total
        return seen[ch]
    for w0 in dict.fromkeys(re.findall(r"(?<![가-힣])[가-힣]{2,16}(?![가-힣])", q)):
        w = w0
        if VERBISH.search(w) or not absent(w):
            continue
        m = _JOSA_END.search(w)
        if m and len(w) - len(m.group(0)) >= 2:
            if not absent(w[:m.start()]):
                continue
            if len(w) - len(m.group(0)) >= 3 or freq.get(w[:m.start()]):
                w = w[:m.start()]
        to = " ".join(_split(w, freq)) if len(w) >= 5 else ""
        if not to:
            c = sorted(((n, v) for v, n in freq.items() if len(v) == len(w) and n >= 3 and _typo_of(w, v, rare)), reverse=True)
            if c and (len(c) == 1 or c[0][0] >= 3 * c[1][0]):     # 비슷한 말이 여럿이면 짐작하지 않는다
                to = c[0][1]
        if to:
            q = re.sub(r"(?<![가-힣])" + w + r"(?=" + re.escape(w0[len(w):]) + r"(?![가-힣]))", to, q)
            notes.append((w, to))
        if len(notes) >= 3:
            break
    return q, notes
