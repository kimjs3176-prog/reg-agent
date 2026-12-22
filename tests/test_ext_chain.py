"""조문 점검: 앞에 적은 법령·다른 내규의 조에 이어진 인용을 '이 내규에 없는 조'로 알리지 않는다."""
import reg_agent as R


def _missing(body):
    arts = [{"no": str(n), "title": "제목", "body": "내용으로 한다.", "deleted": False} for n in range(1, 6)] + [{"no": "6", "title": "기준", "body": body, "deleted": False}]
    return [i["term"] for i in R.lint_articles(arts, "", "", "여비규정") if i["code"] == "ref"]


def test_chained_external_refs():
    for b in ("「복무규정」 제16조에 의한 육아기 단축기간 및 제16조의3에 의한 가족돌봄 단축기간은 통상임금 기준으로 지급한다.",
              "이 세칙은 복리후생규정 제9조에 의해 지급하는 자녀학자금 및 제9조의2에 의한 대여에 관한 사항을 정한다.",
              "「정부입찰계약집행기준」(「재정경제부 계약예규」를 말한다. 이하 같다) 제70조의4제1항에 따라 지급한다.",
              "「사업장 위험성평가에 관한 지침」(“고시”라 한다. 이하 이 조에서 같다) 제15조의2제1항에 따라 실시한다.",
              "「건설기술 진흥법」시행령」제98조에 따른 안전관리계획을 세운다.",
              "「임원 복무에 관한 지침」 제6조에서 제10조의 기준을 준용한다."):
        assert _missing(b) == [], b


def test_own_missing_refs_still_reported():
    for b in ("범죄혐의가 있는 경우(제7조의2제1항에 해당하는 경우를 포함한다)에는 고발한다.",
              "「복무규정」 제16조를 준용한다. 다만, 제45조에 따른 경우는 제외한다.",
              "시행령 제26조를 준용하여 위탁하는 경우에는 제49조의2에 따른 방침을 공개한다.",
              "이 규정 제65조 및 제66조를 따른다."):
        assert _missing(b), b


def test_untitled_deleted_article_glued_to_previous_line():
    t = "제 178 조 (경쟁입찰의 성립) 경쟁입찰은 2인 이상의 유효한 입찰로 성립한다.(96.3.11.개정) 제 179 조 ① (93.5.18.개정)(96.3.11.삭제)\n② (96.3.11.삭제)\n제 180 조 (입찰보증금) 입찰보증금은 100분의 5로 한다."
    a = R.parse_text(t)["articles"]
    assert [x["no"] for x in a] == ["178", "179", "180"] and "179" not in a[0]["body"]


def test_deleted_remnant_is_not_a_duplicate_number():
    def a(no, title="제목", body="내용으로 한다.", deleted=False):
        return {"no": no, "title": title, "body": body, "deleted": deleted}
    codes = lambda arts: [i["code"] for i in R.lint_articles(arts, "", "", "여비규정") if i["code"] in ("dup", "order")]
    assert codes([a("1"), a("2"), a("2", "", "", True), a("3")]) == []
    assert codes([a("1"), a("2"), a("3"), a("2"), a("4")]) == ["dup"]          # 같은 번호 둘 — 순서 오류로 거듭 알리지 않는다
    assert codes([a("1"), a("4"), a("3"), a("5")]) == ["order"]
