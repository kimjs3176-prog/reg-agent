"""기관 이름만 바꿔 부른 요청(X-RA-Ctx external:false + org)의 결과가 공유 캐시에 남아 다음 요청에 보이지 않는다."""
import reg_agent as ra


def test_org_override_does_not_poison_shared_cache():
    ra.all_regs()
    base = ra.entities().get("head")
    tok = ra._REQ_CTX.set({"external": False, "org": {"head": "이사장가상"}})
    try:
        assert ra._regs_key(ra.all_regs()) is None          # 이 요청은 공유 캐시를 쓰지 않는다
        ra.entities()
    finally:
        ra._REQ_CTX.reset(tok)
    assert ra.entities().get("head") == base               # 다음 평범한 요청은 원래 기관장
    assert ra._regs_key(ra.all_regs()) is not None
