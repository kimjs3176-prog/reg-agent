"""조 머리 판정 — 본문이 ‘은행은’·‘과장은’으로 시작해도 조 머리, 번호 빠진 ‘제 조’가 든 제목은 인용(운영 점검: 한국산업은행)."""
import naegyu_chunks
import reg_agent as R
import reg_chunks


def test_body_starting_with_particle_like_word_keeps_head():
    t = ("제9조(안식년휴가) ① 삭제\n제9조의2(명령휴가) 은행은 명령휴가를 실시할 수 있다.\n"
         "제9조의3(보상휴가) 과장은 보상휴가를 줄 수 있다.\n제10조(휴가) 제9조의2(명령휴가)에 따라 쓴다.\n"
         "제11조(준용) 제2조(정의)를 준용한다.")
    assert [a["no"] for a in R.parse_text(t)["articles"]] == ["9", "9의2", "9의3", "10", "11"]


def test_numberless_ref_title_is_not_article_head():
    t = "제42조(부임) 휴가세칙 제 조 청원휴가\n제5조(공가 제 조 특별휴가 에 정한 1.) 사유가 있을 때\n제43조(승진) 본문"
    for mod in (reg_chunks, naegyu_chunks):
        heads = [m.group(0) for m in mod._ART_AT.finditer(t) if mod._valid_start(t, m.start())]
        assert heads == ["제42조(부임)", "제43조(승진)"]
    assert [a["no"] for a in R.parse_text(t)["articles"]] == ["42", "43"]
