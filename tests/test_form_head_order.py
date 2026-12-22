"""'<별지서식 제5호>'처럼 '서식'이 번호 앞에 오는 별지도 번호로 읽는다(웹·커넥터 공용 목록)."""
import json
import os

import reg_attach as att

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_form_word_before_number():
    for t, no in [("<별지서식 제5호>", "5"), ("<별지 서식 제10호>", "10"), ("[별지 서식 제3호의2]", "3의2"),
                  ("[별지 제5호 서식]", "5"), ("〔별지 제17호 서식1〕", "17서식1")]:
        h = att._parse_head(t)
        assert h and (h["kind"], h["no"], h["rest"]) == ("별지", no, ""), t
    assert att._parse_head("별지 서식") is None


def test_ontology_terms_unique_and_overtime_pay():
    cs = json.load(open(os.path.join(ROOT, "ontology.json"), encoding="utf-8"))["concepts"]
    ids = {c["id"] for c in cs}
    seen = {}
    for c in cs:
        assert not c.get("broader") or c["broader"] in ids
        assert all(r in ids for r in c.get("related", []))
        for t in [c["label"]] + c.get("synonyms", []):
            assert t.replace(" ", "") not in seen, (t, seen.get(t))
            seen[t.replace(" ", "")] = c["label"]
    assert seen["시간외수당"] == "시간외근무수당"
