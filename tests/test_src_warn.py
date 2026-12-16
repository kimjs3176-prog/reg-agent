"""원본 파일 문제는 고치지 않고 알림만 — 본문 없음·조 제목만·깨진 글자."""
import alio


def test_src_warn_cases():
    assert "읽지 못했습니다" in alio.src_warn("")
    heads = "\n".join(f"제{i}조(제목{i})" for i in range(1, 8))
    assert "조문 제목만" in alio.src_warn(heads)
    assert "깨져" in alio.src_warn("@#$%^&*()!" * 40)
    assert alio.src_warn("제1조(목적) 이 규정은 여비를 정한다.\n제2조(정의) 이 규정에서 쓰는 말은 다음과 같다.") == ""


def test_heading_then_body_on_next_line_is_not_toc():
    """한국스포츠레저 「법인카드 사용 및 관리기준」 — 조 제목 다음 줄에 본문이 오는 형식."""
    t = "\n".join(f"제{i}조(제목{i})\n이 기준은 회사의 법인카드 사용에 관한 사항을 정한다." for i in range(1, 8))
    assert alio.src_warn(t) == "" and not alio.toc_only(t)


def test_scrambled_pdf_with_numberless_refs_is_flagged():
    """숫자를 줄 끝으로 따로 뽑는 PDF — 본문 곳곳에 번호 빠진 “제 조”가 남는다(한국산업은행 인사세칙)."""
    body = "승진심사대상 제 조 제 항 제 호의 근속기간은 재직기간 32 ( ) 1 5 으로 한다. " * 4
    assert "뒤섞여" in alio.src_warn("제1조(목적) 이 세칙은 인사에 관한 사항을 정한다.\n" + body)
    one = "제1조(목적) 이 세칙은 인사에 관한 사항을 정한다. 휴가세칙 제 조에 따른다. " + "정상 문장이다. " * 200
    assert alio.src_warn(one) == ""                                  # 한두 번은 알리지 않는다
