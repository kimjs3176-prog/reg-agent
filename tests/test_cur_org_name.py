"""기관 이름 조회가 알리오를 부르지 않는다 — 에이전트 잠금을 잡은 채 부르면 다른 요청이 모두 멈춘다."""
import json

import naegyu_orgs as o
import naegyu_server as ns


def _no_net(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("알리오를 부르면 안 된다")
    monkeypatch.setattr(o, "find_org", boom)


def test_bundled_org_uses_config_name(monkeypatch):
    _no_net(monkeypatch)
    monkeypatch.setattr(o, "bundled_id", lambda: "C0001")
    for oid in ("", "C0001"):
        monkeypatch.setattr(o, "selected", lambda oid=oid: oid)
        assert ns._cur_org_name() == ns.ORG["name"]


def test_selected_org_reads_saved_list_only(monkeypatch, tmp_path):
    _no_net(monkeypatch)
    monkeypatch.setattr(o, "bundled_id", lambda: "C0001")
    monkeypatch.setattr(o, "selected", lambda: "C0533")
    monkeypatch.setattr(o, "org_dir", lambda oid: str(tmp_path))
    assert ns._cur_org_name() == "우리 기관"             # 저장된 목록이 없어도 다른 기관 이름을 대지 않는다
    (tmp_path / "list.json").write_text(json.dumps({"org": {"name": "해양환경공단"}}), encoding="utf-8")
    assert ns._cur_org_name() == "해양환경공단"
