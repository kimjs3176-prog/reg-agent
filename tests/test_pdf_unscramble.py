"""한/글에서 인쇄한 PDF — 번호·괄호 글꼴이 줄 끝으로 밀려 “제 조 목적1 ( )”로 뽑힌 글을 제1조(목적)으로(alio.pdf_unscramble).
한국임업진흥원 ALIO 공시본(계약사무 운영지침·해외사무소 예산집행 및 회계처리지침)에서 나온 모양 그대로다."""
import alio

SCR = """계약사무 운영지침
제 정 2021. 12. 13.
제 장 총 칙1
제 조 목적1 ( ) 이 규정은 진흥원의 계약 사무에 관하여 정한다.
제 조 적용범위3 ( ) 이 규정은 계약 사무에 적용한다. ①
이 규정에서 정하지 않은 사항은 운영규정을 따른다. ②
제 조 계약사무의 위임4 ( ) ① 원장은 계약 사무를 위임할 수 있다.
해외사무소 인력 현황 1.
해외사무소 자산현황 2.
제 조의 책임 있는 공급망 관리6 2( ) 진흥원은 협력사를 지원한다.
제 조 계약심의위원회의 설치 운영25 ( · ) 원장은 위원회를 둔다. ①
제 조12 (인증 요청) ① 센터장은 인증을 요청한다.
제6조 인증( 심사팀 구성) ① 센터장은 심사팀을 구성한다.
제 조에 따라6 계약사무와 관련한 임직원이"""


def test_unscramble_heads():
    assert alio.pdf_scrambled(SCR)
    u = alio.pdf_unscramble(SCR).split("\n")
    assert "제1장 총칙" in u
    assert "제1조(목적) 이 규정은 진흥원의 계약 사무에 관하여 정한다." in u
    assert "제3조(적용범위) ① 이 규정은 계약 사무에 적용한다." in u
    assert "② 이 규정에서 정하지 않은 사항은 운영규정을 따른다." in u
    assert "1. 해외사무소 인력 현황" in u
    assert "제6조의2(책임 있는 공급망 관리) 진흥원은 협력사를 지원한다." in u
    assert "제25조(계약심의위원회의 설치 운영) ① 원장은 위원회를 둔다." in u
    assert "제12조(인증 요청) ① 센터장은 인증을 요청한다." in u
    assert "제6조(인증 심사팀 구성) ① 센터장은 심사팀을 구성한다." in u
    assert "제 조에 따라6 계약사무와 관련한 임직원이" in u          # 본문 속 인용은 건드리지 않는다


def test_normal_text_untouched():
    t = "제1조(목적) 이 규정은 ①\n제2조(정의) 다음과 같다 1.\n제 조 목적1 ( ) 한 줄뿐"
    assert not alio.pdf_scrambled(t) and alio.pdf_unscramble(t) == t
    u = alio.pdf_unscramble(SCR)
    assert alio.pdf_unscramble(u) == u


def test_parse_after_unscramble(ra):
    p = ra.parse_text(alio.pdf_unscramble(SCR))
    assert [a["no"] for a in p["articles"]][:3] == ["1", "3", "4"]


def test_org_store_repairs_old_items(tmp_path, monkeypatch):
    import naegyu_orgs as O
    monkeypatch.setattr(O, "org_dir", lambda oid: str(tmp_path))
    e = O._store("C0857", "계약", {"entry": {"title": "계약사무 운영지침", "orig_ext": ".pdf"}, "html": "<p>옛</p>", "text": SCR, "orig": b""})
    t = (tmp_path / "regulations" / "계약" / "text.txt").read_text(encoding="utf-8")
    assert "제1조(목적)" in t and e["slug"] == "계약"


def test_health_noart_not_unread(ra):
    r = {"slug": "헌장", "title": "고객헌장", "category": "", "revision": "", "articles": [], "chapters": [],
         "addenda": [], "appendix": [], "noart": True}
    row = ra.health_row(r, {}, "20261201")
    assert row["grade"] == "-" and row["score"] is None and row["reasons"] == [] and row["counts"] == {"noart": 1}
