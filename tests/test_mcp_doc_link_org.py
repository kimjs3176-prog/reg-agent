"""기관 주소(/mcp/기관코드)로 고친 내규의 문서 내려받기 링크 — 링크도 그 기관 내규로 만든다(코드 점검).
기관 코드를 링크에 적지 않으면 저장소 내규(또는 쿠키 기관)로 만들어 '내규를 찾을 수 없음'·다른 기관 글이 된다."""
import json
import os
import shutil

from test_naegyu_orgs import OID, ROOT, _prep, fake_alio, ng  # noqa: F401  (픽스처)


def test_doc_link_keeps_org(ng, fake_alio):
    c = ng.app.test_client()
    _prep(c)
    import naegyu_orgs
    d = naegyu_orgs.org_dir(OID)
    slug = os.path.join(d, "regulations", "시험전용규정")
    shutil.copytree(ROOT / "regulations/보수규정", slug, dirs_exist_ok=True)
    mp = os.path.join(d, "manifest.json")
    man = json.load(open(mp, encoding="utf-8"))
    man.append({"title": "시험전용규정", "slug": "시험전용규정", "category": "규정", "revision": "x"})
    json.dump(man, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
    naegyu_orgs._ctx.pop(OID, None)
    naegyu_orgs._agent["ctx"].pop(OID, None)
    try:
        rpc = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "amend_regulation", "arguments": {
            "regulation": "시험전용규정",
            "changes": [{"article": "제1조", "body": "이 규정은 시험공단 직원의 보수에 관한 사항을 정함을 목적으로 한다."}]}}}
        r = ng.app.test_client().post(f"/mcp/{OID}", json=rpc).get_json()
        link = r["result"]["structuredContent"]["download"]["hwpx"]
        assert link.endswith(f"?org={OID}")
        path = "/" + link.split("://", 1)[1].split("/", 1)[1]
        other = ng.app.test_client()
        other.set_cookie(key="ng_org", value="C0001")       # 다른 탭에서 고른 기관 쿠키는 따르지 않는다
        rr = other.get(path)
        assert rr.status_code == 200 and len(rr.data) > 1000
    finally:
        man[:] = [m for m in man if m["slug"] != "시험전용규정"]
        json.dump(man, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
        shutil.rmtree(slug, ignore_errors=True)
        naegyu_orgs._ctx.pop(OID, None)
        naegyu_orgs._agent["ctx"].pop(OID, None)
