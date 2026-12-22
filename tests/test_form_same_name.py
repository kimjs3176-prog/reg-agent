"""서식 이름: 제목 위의 안내 문장은 이름이 아니고, 이름이 다른 같은 서식도 찾는다."""
import re
from pathlib import Path

import naegyu_server as S
import reg_attach
import reg_talk


def test_notice_lines_are_not_titles():
    no = reg_attach._NOT_TITLE
    for t in ("정보공개시스템(www.open.go.kr)에서도 청구할 수 있습니다.", "아래 사항을 빠짐없이 적어 주시기 바랍니다.", "차량번호", "차 종"):
        assert no.match(t), t
    for t in ("정보공개 청구서", "차량운행일지", "차량번호 변경 신고서", "정보공개시스템 이용 신청서", "국외출장계획서"):
        assert not no.match(t), t
    html = (Path(S.__file__).parent / "index.html").read_text(encoding="utf-8")
    js = re.search(r"const NOT=/(.+)/;", html).group(1)
    assert js == no.pattern                      # 화면과 서버가 같은 규칙


def test_same_form_other_names(monkeypatch):
    def form(t):
        return {"reg": "인사규정", "kind": "별지", "no": "1", "ref": "1", "label": "별지 제1호 서식", "title": t, "basis": "", "category": "", "slug": "인사규정"}
    idx = [form(t) for t in ("퇴직원", "공무국외출장 계획서", "재심청구서", "겸직 허가 신청서")]
    monkeypatch.setattr(S, "_reg_forms_index", lambda: idx)
    monkeypatch.setattr(reg_attach, "attachments", lambda slug: {"별지": {}, "별표": {}})
    for q, want in (("사직서", "퇴직원"), ("해외출장 갈 때 내는 서류", "공무국외출장 계획서"), ("징계 이의 신청", "재심청구서"), ("다른 일 겸할 때 신청서", "겸직 허가 신청서")):
        said, got = S._match_forms_near(q)
        assert got and got[0]["title"] == want and said, (q, said, got)
    assert S._match_forms_near("소화기 점검표") == ("", [])
    assert reg_talk.form_names("소화기 점검표", lambda t: True) == []
