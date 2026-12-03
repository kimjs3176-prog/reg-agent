"""화면에 실린 엔진 사본(assets/agent/reg_agent.js)도 건강검진 등급을 모두 안다 —
'-'(조 체계가 아닌 문서, 점검 제외)가 없어 건강검진 표가 오류로 그려지지 않던 것(기관 테스트에서 확인)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_both_engines_know_every_health_grade():
    import reg_agent
    src = Path(reg_agent.__file__).read_text(encoding="utf-8")
    grades = set(re.findall(r'"grade":\s*"([A-E?\-])"', src)) | set("ABCDE?-")
    for p in ("assets/reg_agent.js", "assets/agent/reg_agent.js"):
        s = (ROOT / p).read_text(encoding="utf-8")
        m = re.search(r"const RA_GRADE=\{(.*?)\};", s)
        keys = set(re.findall(r"(?:^|,)\s*'?([A-E?\-])'?\s*:", m.group(1)))
        assert grades <= keys, (p, grades - keys)
        assert "noart:'조 체계가 아닌 문서'" in s and "(d.noart?" in s, p
