"""전체 점검(4차)에서 고친 서버 결함의 회귀 테스트."""
import naegyu_server as N


def _commit(msg, parent):
    return {"commit": {"message": msg}, "parents": [{"sha": parent}]}


def test_prev_commit_skips_reverted_upload(monkeypatch):
    """되돌린 뒤 다시 되돌리면, 이미 무른 개정이 아니라 그 앞 개정의 직전 커밋을 쓴다."""
    cs = [_commit("내규 되돌리기: 시험 → v2", "C3"), _commit("내규 개정: 시험 v3", "C2"),
          _commit("내규 개정: 시험 v2", "C1"), _commit("내규 등록: 시험", "C0")]
    monkeypatch.setattr(N, "_gh", lambda *a, **k: cs)
    assert N._gh_prev_commit("regulations/시험/index.html") == "C1"
    monkeypatch.setattr(N, "_gh", lambda *a, **k: cs[1:])
    assert N._gh_prev_commit("regulations/시험/index.html") == "C2"


def test_revert_keeps_files_when_previous_version_unreadable(monkeypatch):
    """이전 판을 못 읽었으면(일시 오류) 현재 파일을 지우지 않는다."""
    man = [{"slug": "시험", "title": "시험", "revision": "v2", "uploaded_at": "2026-01-02",
            "history": [{"entry": {"slug": "시험", "title": "시험", "revision": "v1"}}]}]
    monkeypatch.setattr(N, "_gh_get_manifest", lambda ref="": [dict(m) for m in man])
    monkeypatch.setattr(N, "_gh_dir", lambda path, ref="": [] if ref else [{"name": "index.html", "type": "file"}, {"name": "text.txt", "type": "file"}])
    monkeypatch.setattr(N, "_gh_prev_commit", lambda path: "")
    got = {}
    monkeypatch.setattr(N, "_gh_commit_files", lambda files, msg, deletes=None, manifest_fn=None: got.update(files=files, deletes=deletes) or "abcdef1234")
    with N.app.test_request_context():
        N._gh_revert("시험")
    assert got["files"] == {} and got["deletes"] == []


def test_upload_search_hit_is_excerpt(monkeypatch):
    """아주 긴 업로드 규정은 검색 결과에 발췌만 싣는다(전문 20건이면 응답이 수 MB)."""
    body = "제1조(목적) 이 규정은 시험을 위한 것이다.\n" + ("가나다라 " * 20000) + "\n제99조(출장) 출장비를 준다."
    monkeypatch.setattr(N, "_uploaded_regs", lambda: [{"slug": "시험", "title": "시험규정"}])
    monkeypatch.setattr(N, "_local_reg_text", lambda slug: body)
    hit = N._local_reg_search("출장비")[0]
    assert len(hit["content"]) <= 20000 and "출장비" in hit["content"]


def test_upload_limit_follows_platform(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    assert N._upload_max_mb() <= 4
    monkeypatch.delenv("VERCEL")
    assert N._upload_max_mb() == N.REG_UPLOAD_MAX_MB


def test_inline_spans_do_not_break_words():
    """에이전트가 읽는 현행 조문도 글자 조각 <span> 경계에 빈칸을 넣지 않는다(대비표·개정문에 그대로 나간다)."""
    import reg_chunks
    t = reg_chunks.html_to_text('<p><span>한국</span><span class="b">농업기술진흥원</span><span>(이하 </span><span>“농진원”</span></p><table><tr><td>구분</td><td>금액</td></tr></table>')
    assert "한국농업기술진흥원(이하 “농진원”" in t and "구분금액" not in t


def test_agent_parse_and_lint_guards():
    import time
    import reg_agent as R
    # 제정 예시 후보가 모두 이미 있는 기관에서도 죽지 않는다
    regs = [dict(R.all_regs()[0], title=t) for t in ("드론 운영지침", "재택근무 운영지침", "생성형 AI 활용지침")]
    assert all(x[0] != "제정" for x in R.org_examples(regs))
    # 제목 다음 위치의 “각 호 외의 부분” 띄어쓰기
    assert R._join_locs(["제5조 제목", "제5조제1항 각 호 외의 부분"]).endswith("같은 조 제1항 각 호 외의 부분")
    # “부칙 제3조”는 본칙 제3조 인용이 아니다
    s = "부칙 제3조에 따른 경과조치와 제3조에 따른 위원"
    assert R._ref_is_external(s, s.index("제3조")) and not R._ref_is_external(s, s.rindex("제3조"))
    # 긴 붙여넣기 글의 목차 걸러내기가 줄 수에 비례한다
    t0 = time.time()
    R.parse_text("제1조 목적\n제2조 정의\n제3조 범위\n가나다라마바사 한다.\n" * 4000)
    assert time.time() - t0 < 5


def test_notation_and_privacy_are_linear_and_precise():
    import time
    import notation
    import privacy
    t0 = time.time()
    notation.check("근무시간은 9:00부터 18:00까지, 1월 ~ 12월 2024. 1. 1. " * 4000)
    assert time.time() - t0 < 5
    t0 = time.time()
    privacy.mask_pii("가" * 40000 + "a." * 20000)
    assert time.time() - t0 < 2
    assert privacy.mask_pii("연도 2021 2022 2023 2024 계획") == "연도 2021 2022 2023 2024 계획"
    assert "가림" in privacy.mask_pii("카드 4111 1111 1111 1111") and "가림" in privacy.mask_pii("hong@koat.or.kr")


def test_running_foot_keeps_dates_and_hwp_keeps_wide_chars():
    import alio
    import hwp5
    s = "제1조 정한다.<개정2019-12-31>\n제2조 한다.<개정2019-12-31>\n"
    assert alio.pdf_drop_running_foot(s) == s
    assert hwp5._para_text("가😀나".encode("utf-16-le")) == "가😀나"


def test_upload_conversion_keeps_text_after_inline_controls():
    """HWPX 글자 태그 안의 탭·줄바꿈 뒤 글이 빠지지 않는다(예전 사본은 ‘문어발식 콘센트…’ 같은 호 본문을 잃었다)."""
    raw = open("regulations/에너지_관리_규칙/original.hwpx", "rb").read()
    assert "문어발식" in N._convert_upload("x.hwpx", raw, "에너지 관리 규칙", {})["text"]
