"""요청에 적은 이름과 적용 대상이 다른 내규를 골랐으면 알린다(보수규정 → 임원보수규정)."""
import reg_agent as RA


def _plan(monkeypatch, titles, req):
    regs = [{"slug": t, "title": t, "category": "규정", "revision": "", "appendix": "",
             "articles": [{"no": "5", "title": "보수의 지급", "body": "보수는 매월 지급한다.", "deleted": False, "chapter": ""}]} for t in titles]
    monkeypatch.setattr(RA, "all_regs", lambda: regs)
    monkeypatch.setattr(RA, "similar_search", lambda *a, **k: {"regs": []})
    plan = {"intent": req, "reasoning": []}
    RA._resolve_targets(plan, req)
    return plan


def test_alias_flagged_only_when_audience_differs(monkeypatch):
    p = _plan(monkeypatch, ["임원보수규정"], "보수규정 제5조를 고쳐줘")
    assert p["reg"]["title"] == "임원보수규정" and p["reg_alias"] == "보수규정"
    assert "reg_alias" not in _plan(monkeypatch, ["보수규정(4300)"], "보수규정 제5조를 고쳐줘")
    assert "reg_alias" not in _plan(monkeypatch, ["임원보수규정"], "임원보수규정 제5조를 고쳐줘")


def _regs(*rows):
    return [{"slug": t, "title": t, "category": "규정", "revision": "", "appendix": "",
             "articles": [{"no": n, "title": a, "body": b, "deleted": False, "chapter": ""} for n, a, b in arts]} for t, arts in rows]


def test_committee_item_goes_to_that_committee():
    """이름을 적은 위원회의 임기·정족수는 그 위원회를 둔 내규에서만 — 비슷한 다른 위원회나 직위 임용기간을 고르지 않는다."""
    regs = _regs(("직위공모 지침", [("14", "임용기간", "임용기간은 2년으로 하며, 임기만료 후 인사위원회 심의를 거친다.")]),
                 ("규제입증위원회 운영지침", [("5", "위원의 임기", "위원의 임기는 2년으로 한다.")]),
                 ("인사규정", [("6", "인사위원회의 구성", "인사위원회는 위원 5명으로 구성한다."),
                            ("7", "인사위원회의 회의", "재적위원 과반수의 출석과 출석위원 과반수의 찬성으로 의결한다.")]))
    pick = lambda q: (lambda r: r and (r[0]["title"], r[1]["no"]))(RA._committee_target(q, regs))
    assert pick("인사위원회 위원 임기를 3년으로")[0] == "인사규정"
    assert pick("인사위원회 의결정족수를 3분의 2로") == ("인사규정", "7")
    assert pick("규제입증위원회 위원 임기를 3년으로") == ("규제입증위원회 운영지침", "5")
    assert pick("위원 임기를 3년으로") is None and pick("인사위원회 이름을 바꿔줘") is None


def test_mcp_change_text_alias():
    from mcp_server import core
    ch, warn = core._norm_changes([{"article": "제1조", "text": "제1조(목적) 이 규정은 복무를 정한다."}])
    assert ch[0]["body"] == "이 규정은 복무를 정한다." and ch[0]["title"] == "목적"


def test_value_ends_request_is_an_edit(monkeypatch):
    """“법인카드 사용 한도를 50만원으로” — 동사가 없어도 값을 바꾸라는 지시다. 묻는 말은 그대로 자문."""
    monkeypatch.setattr(RA, "all_regs", lambda: [])
    mode = lambda q: RA.heuristic_plan(q)["mode"]
    assert mode("법인카드 사용 한도를 50만원으로") == "amend"
    assert mode("출장비 한도는 월 30만원으로") == "amend"
    assert mode("병가는 60일까지 되나요") == "advise" and mode("연차는 15일로 되어 있나요?") == "advise"


def test_value_home_prefers_article_with_that_value():
    regs = _regs(("기부금 운영규칙", [("21", "회의록", "위원회는 회의록을 작성한다.")]),
                 ("노사협의회 운영규정", [("24", "비치", "회의록은 작성일부터 3년간 보존한다.")]))
    top = [{"slug": "기부금 운영규칙", "no": "21", "title": "회의록", "body": "위원회는 회의록을 작성한다."}]
    v = RA._value_home("회의록은 10년간 보존하도록", "년", list(top), regs)
    assert v["slug"] == "노사협의회 운영규정" and v["no"] == "24"
    # 1위 조문에 같은 단위의 값이 있으면 그대로 둔다
    top[0]["body"] = "위원회는 회의록을 작성하여 5년간 둔다."
    assert RA._value_home("회의록은 10년간 보존하도록", "년", list(top), regs) is None


def test_list_add_goes_to_the_article_that_lists_reasons():
    body = "다음 각 호의 어느 하나에 해당하는 직원의 직위를 해제할 수 있다.\n1. 능력이 부족한 자\n2. 기소된 자"
    regs = _regs(("보수규정", [("16의2", "직위해제기간 중의 보수", "1. 가\n2. 나")]), ("인사규정", [("32", "직위해제", body)]),
                 ("옴부즈만 운영지침", [("8", "결격사유", "다음 각 호에 해당하는 사람은 옴부즈만이 될 수 없다.\n1. 의원\n2. 정당인")]))
    r = RA._list_home("직위해제 사유에 성비위를 추가해줘", regs)
    assert r[0]["title"] == "인사규정" and r[1]["no"] == "32"
    assert RA._list_home("채용 결격사유에 스토킹범죄를 추가해줘", regs) is None
    assert RA._edit_core("휴직 사유에 난임치료를 추가해줘") == "휴직 사유에"


def test_given_text_is_not_read_as_instruction():
    """고칠 글을 적어 준 지시 — 대상과 모드는 앞부분만으로 정한다."""
    assert RA._given_head("인사규정 제5조를 다음과 같이 바꿔줘: 직원은 근로기준법이 개정되면 어떻게 하는지 정한다.") == "인사규정 제5조를 다음과 같이 바꿔줘"
    assert RA._given_head("드론 운영지침을 만들어줘: 목적은 안전이다.") == "드론 운영지침을 만들어줘: 목적은 안전이다."
    assert RA._given_head("여비규정 제15조의 일비를 3만원으로") == "여비규정 제15조의 일비를 3만원으로"


def test_who_swap_is_not_a_bulk_rename(monkeypatch):
    """“위원장을 A에서 B로” 를 “위원장” 낱말 일괄 정비로 읽지 않는다. “부서명을 A에서 B로”는 일괄 정비다."""
    regs = _regs(("인사규정", [("39", "인사위원회", "위원장은 부원장으로 한다."), ("40", "간사", "간사는 경영지원팀장이 되고 경영지원팀에서 돕는다.")]))
    monkeypatch.setattr(RA, "all_regs", lambda: regs)
    assert RA.heuristic_plan("위원장을 부원장에서 외부위원으로 바꿔줘")["mode"] == "amend"
    p = RA.heuristic_plan("부서명을 경영지원팀에서 경영관리팀으로 바꿔줘")
    assert (p["mode"], p["old"], p["new"]) == ("bulk", "경영지원팀", "경영관리팀")
    assert RA.heuristic_plan("경영지원팀을 경영관리팀으로 바꿔줘")["mode"] == "bulk"


def test_appendix_number_is_not_the_value_name():
    assert RA._edit_core("별표 1의 일비를 2만원에서 3만원으로 올려줘").startswith("일비를")
    regs = _regs(("안전지침", [("1", "계상", "별표 1에 따라 100원으로 한다.")]))
    src = [{"slug": "x", "no": "15", "title": "일비", "body": "별표에 따른다."}, {"slug": "y", "no": "1", "title": "계상", "body": "별표 1에 따라 100원으로 한다."}]
    assert RA._value_home("별표 1의 일비를 2만원에서 3만원으로 올려줘", "원", src, regs) is None


def test_instruction_without_any_topic_asks_for_the_regulation(monkeypatch):
    """조 번호만 적은 지시로 아무 내규나 골라 조를 지우지 않는다."""
    regs = _regs(("인사규정", [("5", "채용", "채용한다."), ("7", "승진", "승진한다.")]))
    monkeypatch.setattr(RA, "all_regs", lambda: regs)
    for q in ("제5조부터 제7조까지 삭제해줘", "시행일을 2027년 1월 1일로 해줘", "제5조의 14일을 7일로 바꿔줘", "내용을 최신 법령에 맞게 정비해줘"):
        p = {"reasoning": []}
        RA._resolve_targets(p, q)
        assert p.get("reg_need") and not p.get("reg"), q
    for q in ("일비를 3만원으로", "휴가 삭제해줘", "정년 60세로", "제15조의 여비를 올려줘", "직원의 정의에 계약직을 포함해줘"):
        assert not RA._topicless(q), q
    p = {"reasoning": []}
    RA._resolve_targets(p, "인사규정 제5조부터 제7조까지 삭제해줘")
    assert p["reg"]["title"] == "인사규정"


def test_missing_name_prefers_the_closest_title(monkeypatch):
    regs = _regs(("직원 복무관리지침", [("1", "복무", "복무한다.")]), ("복무관리규정", [("1", "근무", "근무한다.")]))
    monkeypatch.setattr(RA, "all_regs", lambda: regs)
    monkeypatch.setattr(RA, "similar_search", lambda *a, **k: {"semantic": False, "regs": [{"slug": regs[0]["slug"], "articles": [{"no": "1", "score": 1.0}]}]})
    p = {"reasoning": []}
    RA._resolve_targets(p, "복무규정을 개정하고 싶어")
    assert p["reg"]["title"] == "복무관리규정" and p["reg_missing"] == "복무규정"
