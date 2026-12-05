"""표가 많은 PDF는 이어 붙인 줄이 매우 길어진다. 줄 끝을 보는 검사가 줄 전체를 훑으면
줄 수 × 줄 길이로 느려져(한국도로공사 위임전결규정 1MB PDF: 20초) 기관 내규 받기 시간을 넘겼다."""
import time

import alio as A


def test_reflow_long_joined_lines_is_fast():
    # 마침표 없이 이어지는 짧은 줄 수천 개 → 한 줄로 길게 이어 붙는다
    body = "\n".join(f"부서장 전결 사항 항목{i} 처리 기준" for i in range(6000))
    text = "위임전결규정\n제1조(목적) 이 규정은 위임 전결에 관하여 정한다.\n" + body
    t = time.time()
    out = A.pdf_reflow(text)
    took = time.time() - t
    assert "항목5999" in out
    assert took < 2.0, f"pdf_reflow took {took:.1f}s"
