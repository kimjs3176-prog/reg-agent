"""한 줄로 이어진 조문을 항·호·목으로 나누기 — MCP 조회 결과를 고쳐 개정안에 넣을 때 현행과 맞대어지게."""
import pytest

from mcp_server import core
from reg_lines import split_clauses


@pytest.mark.parametrize("one,lines", [
    ("① 가를 한다. ② 나를 한다. 다만, 제1항 및 ①의 경우는 뺀다. ③ 다를 한다.", 3),
    ("① 휴직기간은 다음 각 호와 같다. <개정 2023. 1. 28.> 1. 제1호는 1년으로 한다. 2. 제2호는 2년으로 한다. ② 그 밖은 원장이 정한다.", 4),
    ("위원회는 다음 사항을 심의한다. 1. 예산 2. 결산에 관한 사항 가. 결산서 나. 부속서류", 5),
    ("이 규정은 2012. 1. 1. 및 2013. 2. 1. 시행한다.", 1),
    ("다음 각 호의 서류를 낸다. 1. 신청서", 1),
    ("원장은 제1항, ② 및 ③에 따른다.", 1),
    ("이미\n줄로 나뉜\n글", 3),
])
def test_split(one, lines):
    got = split_clauses(one)
    assert len(got.split("\n")) == lines, got
    assert got.replace("\n", " ").split() == one.split()             # 글자는 그대로


def test_mcp_change_body_lines_up_with_current():
    """get_article 이 준 그대로(머리·한 줄·지난 개정 표기) 고쳐 보내도 항마다 맞대어진다."""
    ch, warn = core._norm_changes([{"article": "제19조", "body": "제19조(이전비의 지급) ① 이전비는 별표 5에 따라 지급한다. <개정 ’19. 9. 27.> ② 6개월 이내에 신청한다."}])
    assert not warn and ch[0]["title"] == "이전비의 지급"
    assert ch[0]["body"] == "① 이전비는 별표 5에 따라 지급한다.\n② 6개월 이내에 신청한다."
