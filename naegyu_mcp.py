"""
내규똑똑 MCP 서버 — 직원이 각자 쓰는 AI(Claude·ChatGPT·Gemini·Copilot 등)에서 기관 내규를 찾아 쓰게 한다.
  (기관 이름은 org_config.json — 아래 문구의 __ORG__·__SHORT__ 는 register 때 바뀐다)

· 전송: MCP Streamable HTTP(무상태, JSON 응답). 공개 주소는 https://<서비스 주소>/mcp 하나 — 제·개정 에이전트 도구와 함께
  (naegyu_bridge 가 조회 도구 호출을 내부 경로 INTERNAL_PATH 로 넘긴다. 바깥에서는 이 경로를 부를 수 없다)
  (Vercel 서버리스에서도 동작하도록 세션·SSE 스트림 없이 요청마다 바로 답한다)
· 도구: 모두 읽기 전용. 내규 검색·조문·별표·목차·전문·목록 + ChatGPT 호환 search/fetch
· 접근: 기본은 누구나(내규는 ALIO 공개 자료). MCP_TOKEN 을 두면 그 토큰이 있어야 한다
  (Authorization: Bearer <토큰> 또는 주소 뒤 ?token=<토큰> — 헤더를 못 넣는 AI 커넥터용)
· 남용 방지: IP별 분당 호출 상한 MCP_PER_MIN(기본 120)

AI 키가 필요 없다 — 답을 쓰는 것은 직원의 AI 이고, 이 서버는 근거 조문만 돌려준다.
"""
from __future__ import annotations

import contextvars
import hmac
import json
import os
import re
import unicodedata
from urllib.parse import quote

from flask import Response, jsonify, request

from reg_lines import split_clauses

SERVER_NAME = "org-regulations"
INTERNAL_PATH = "/_mcp/regs"                        # 합친 MCP(/mcp)가 조회 도구를 넘기는 내부 경로 — 바깥 요청은 naegyu_bridge 가 404
SERVER_TITLE = "내규똑똑 — __ORG__ 내규"
SERVER_VERSION = "1.2.0"
# 지원하는 프로토콜 판(새 것 먼저). 클라이언트가 이 중 하나를 요청하면 그대로, 아니면 가장 새 판으로 답한다.
PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")

INSTRUCTIONS = (
    "__ORG__(__SHORT__) 내규(규정·규칙·세칙·지침) 검색 도구입니다.\n"
    "- 질문을 받으면 먼저 search_regulations 로 관련 조문을 찾고, 필요하면 get_article·get_annex·"
    "get_regulation 으로 원문을 확인한 뒤 답하세요.\n"
    "- 금액표·기준표는 get_annex(별표), 신청서·확인서 같은 서식은 get_form(별지)으로 원문(표 모양 그대로)을 읽고, "
    "서식 이름만 알면 find_forms 로 찾으세요.\n"
    "- 내규를 만들거나 고치는 절차(사전예고·일상감사·심의 방식·기간)를 물으면 get_procedure 로 확인하세요.\n"
    "- 답에는 근거를 「규정명」 제N조(또는 별표 N) 형태로 밝히고, 결과에 있는 링크를 함께 주세요.\n"
    "- 금액·기한·한도는 반드시 원문(조문·별표)에서 확인한 값만 쓰세요. 원문에 없으면 없다고 말하세요.\n"
    "- 내규는 ALIO 공시본 기준이며 각 결과의 개정 표기(revision)를 함께 알려 주세요. "
    "법령(국가법령)은 이 도구의 범위가 아닙니다.\n"
    "- 다른 공공기관(알리오 공시 기관) 내규도 찾습니다: 도구의 agency 에 기관명(예: 한국마사회)이나 기관코드를 넣으세요. "
    "agency 를 비우면 __ORG__ 내규입니다. 기관명이 헷갈리면 find_org 로 먼저 찾으세요. 처음 찾는 기관은 알리오에서 내규를 "
    "불러오느라 '불러오는 중'이라고 답할 수 있으니, 그때는 같은 도구를 같은 인자로 다시 부르세요.\n"
    "- 규정명은 정확히 적는 것이 가장 좋습니다. 줄인 이름은 한 규정으로 정해질 때만 찾고 결과 첫 줄에 "
    "'※ …(으)로 찾았습니다'로 밝히며, 후보가 여럿이면 후보 이름을 알려 주니 그중 맞는 이름으로 다시 부르세요."
)

_RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}

TOOLS = [
    {
        "name": "search_regulations",
        "title": "내규 검색",
        "description": (
            "__SHORT__ 내규에서 질문·키워드와 관련된 조문을 찾습니다. 문장으로 물어도 됩니다"
            "(예: '출장 숙박비 한도', '1,600만원 용역 수의계약 절차', '육아휴직 기간'). "
            "'여비규정 제5조'처럼 조문을, '여비규정 별표2'처럼 별표를 바로 지정할 수도 있습니다. "
            "결과마다 규정명·조문 번호·제목·본문 일부·개정 표기·링크를 줍니다."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "질문 또는 검색어(2자 이상)"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 8,
                          "description": "돌려받을 조문·별표 수(기본 8, 최대 20)"},
            },
            "required": ["query"],
        },
        "annotations": {"title": "내규 검색", **_RO},
    },
    {
        "name": "get_article",
        "title": "조문 원문",
        "description": "내규의 특정 조문(본칙) 전체를 돌려줍니다. article 은 '5', '제5조', '5조의2' 모두 됩니다. 부칙 조문은 get_regulation 으로 전문 끝을 읽으세요.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "regulation": {"type": "string", "description": "규정명(예: 여비규정, 계약사무규칙)"},
                "article": {"type": "string", "description": "조문 번호(예: 5, 제5조, 제16조의2)"},
            },
            "required": ["regulation", "article"],
        },
        "annotations": {"title": "조문 원문", **_RO},
    },
    {
        "name": "get_annex",
        "title": "별표 원문",
        "description": (
            "내규의 별표(금액표·기준표 등) 원문을 표 모양 그대로(Markdown 표) 돌려줍니다. "
            "number 는 '2', '별표 2', '1의2', '1-1'(='1의1') 모두 되고, 번호가 없는 별표는 표 이름(예: '일상경비의 범위')이나 "
            "'제24조 관련'처럼 근거 조문으로 찾습니다(번호 없는 별표가 하나뿐이면 '1'도 됨). "
            "number 를 비우면 그 규정의 별표·별지 서식 목록을 줍니다(번호 없는 별표는 넣을 값을 함께 알려 줌)."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "regulation": {"type": "string", "description": "규정명"},
                "number": {"type": "string", "description": "별표 번호(예: 2, 2의2), 번호 없는 별표의 표 이름 또는 근거 조문(예: 제24조 관련). 비우면 목록"},
            },
            "required": ["regulation"],
        },
        "annotations": {"title": "별표 원문", **_RO},
    },
    {
        "name": "get_form",
        "title": "별지 서식 원문",
        "description": (
            "내규의 별지 서식(신청서·확인서·계약서 등) 원문을 칸 구성 그대로(Markdown 표) 돌려줍니다 — "
            "적어야 할 항목·첨부 서류·서명란을 확인할 때 씁니다. number 는 '5', '제5호', '별지 제5호 서식', '1-1', "
            "'제6호의2'(호 뒤 가지 번호) 모두 됩니다. 한 호가 서식1·서식2…로 나뉜 번호는 그 목록을 돌려주고, '9서식2'처럼 하나를 엽니다."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "regulation": {"type": "string", "description": "규정명"},
                "number": {"type": "string", "description": "별지 번호(예: 5, 제5호, 제6호의2)"},
            },
            "required": ["regulation", "number"],
        },
        "annotations": {"title": "별지 서식 원문", **_RO},
    },
    {
        "name": "find_forms",
        "title": "서식 찾기",
        "description": (
            "모든 내규에서 별지 서식·별표를 이름으로 찾습니다(예: '휴가 신청서', '출장', '수의계약', '연봉계약서'). "
            "결과의 규정명·번호를 get_form / get_annex 에 넘기면 원문을 받습니다."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "서식·표 이름에 들어간 말"},
                "kind": {"type": "string", "enum": ["all", "별지", "별표"], "default": "all",
                         "description": "별지 서식만·별표만 찾기(기본: 둘 다)"},
            },
            "required": ["keyword"],
        },
        "annotations": {"title": "서식 찾기", **_RO},
    },
    {
        "name": "get_regulation_outline",
        "title": "내규 목차",
        "description": "규정의 개정 표기·분류와 조문 목록(번호·제목), 별표·별지 서식 목록을 돌려줍니다. 어느 조문을 읽을지 고를 때 씁니다.",
        "inputSchema": {
            "type": "object",
            "properties": {"regulation": {"type": "string", "description": "규정명"}},
            "required": ["regulation"],
        },
        "annotations": {"title": "내규 목차", **_RO},
    },
    {
        "name": "get_regulation",
        "title": "내규 전문",
        "description": "규정 전문(평문)을 나눠서 돌려줍니다. 길면 결과 끝의 next_offset 으로 이어 읽습니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "regulation": {"type": "string", "description": "규정명"},
                "offset": {"type": "integer", "minimum": 0, "default": 0, "description": "읽기 시작 위치(글자)"},
                "max_chars": {"type": "integer", "minimum": 1000, "maximum": 30000, "default": 15000,
                              "description": "한 번에 읽을 글자 수"},
            },
            "required": ["regulation"],
        },
        "annotations": {"title": "내규 전문", **_RO},
    },
    {
        "name": "list_regulations",
        "title": "내규 목록",
        "description": "내규 목록(규정명·분류·개정 표기)을 돌려줍니다. keyword 로 이름을, category 로 분류(정관·규정·규칙·세칙·지침 등)를 거를 수 있습니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "규정명에 들어간 말(선택)"},
                "category": {"type": "string", "description": "분류(선택)"},
            },
        },
        "annotations": {"title": "내규 목록", **_RO},
    },
    {
        "name": "get_procedure",
        "title": "제·개정 절차 안내",
        "description": "내규를 제정·개정·폐지할 때 거칠 절차(입안 → 의견수렴 → 일상감사 → 심의 → 시행)를 단계별 기간·담당·근거 조문과 함께 돌려줍니다. "
                       "regulation 을 주면 그 내규의 심의 방식(상급위원회 심의·전문 위원회 심의로 대신·내규심의위원회·원장 결재)을 판단하고, "
                       "minor(문구·자구 수정 등 경미한 변경)·public(국민 권리·의무 관련)을 주면 해당 단계만 고릅니다. 근거는 「내규관리규칙」. "
                       "agency(기관명·기관코드)를 주거나 기관 주소(/mcp/기관코드)로 부르면 그 기관의 내규 관리 규정(사규관리규정 등) 조문을 읽어 단계·기간·담당·근거 조문으로 정리해 돌려줍니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "regulation": {"type": "string", "description": "고치려는 내규 이름(선택, 예: 인사규정 시행세칙)"},
                "minor": {"type": "boolean", "description": "문구·자구 수정, 법령 단순 집행, 직제 개정에 따른 명칭 변경 등 경미한 변경인가(선택)"},
                "public": {"type": "boolean", "description": "국민 권리·의무와 직접 관련되는가(선택 — 시험·인증·수수료, 농업인 지원 등)"},
            },
        },
        "annotations": {"title": "제·개정 절차 안내", **_RO},
    },
    {
        "name": "search",
        "title": "검색(ChatGPT 호환)",
        "description": "ChatGPT 커넥터·딥리서치용 검색. 결과 id 를 fetch 에 넘기면 원문을 받습니다. 다른 AI 에서는 search_regulations 를 쓰세요.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "질문 또는 검색어"}},
            "required": ["query"],
        },
        "annotations": {"title": "검색", **_RO},
    },
    {
        "name": "fetch",
        "title": "원문 가져오기(ChatGPT 호환)",
        "description": "search 결과의 id(예: '여비규정#제12조', '여비규정#별표2', '계약사무규칙#별지5', '여비규정')로 원문을 가져옵니다.",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string", "description": "search 결과의 id"}},
            "required": ["id"],
        },
        "annotations": {"title": "원문 가져오기", **_RO},
    },
]
_AGENCY = {"type": "string",
           "description": "다른 공공기관 내규를 볼 때: 알리오 공시 기관명(예: 한국마사회) 또는 기관코드(예: C0046). "
                          "비우면 __ORG__ 내규. 이름이 헷갈리면 find_org 로 먼저 찾으세요"}
for _t in TOOLS:
    if _t["name"] != "fetch":                         # fetch 는 search 결과 id 에 기관이 들어 있다
        _t["inputSchema"]["properties"]["agency"] = _AGENCY
TOOLS.append({
    "name": "find_org",
    "title": "기관 찾기(알리오)",
    "description": "알리오에 내규를 공시한 공공기관을 이름으로 찾아 기관명·기관코드·유형·주무부처를 돌려줍니다. "
                   "다른 도구의 agency 에 기관명이나 기관코드를 넣으면 그 기관 내규를 찾습니다. "
                   "처음 찾는 기관은 알리오에서 내규를 불러오느라 '불러오는 중'이라고 답할 수 있으니 그때는 같은 호출을 다시 하세요.",
    "inputSchema": {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "기관명 또는 그 일부(예: 마사회, 국민건강보험)"}},
        "required": ["query"],
    },
    "annotations": {"title": "기관 찾기(알리오)", **_RO, "openWorldHint": True},
})
_TOOL_NAMES = {t["name"] for t in TOOLS}

# 프롬프트 — AI 화면(Claude 의 + 메뉴, VS Code·Claude Code 의 '/' 명령 등)에서 골라 쓰는 질문 틀.
# 직원이 도구 이름을 몰라도 '내규로 답하기'를 고르고 질문만 적으면 된다.
_ANSWER_RULES = (
    "__SHORT__ 내규(내규똑똑 도구)만 근거로 답해 줘.\n"
    "1. search_regulations 로 관련 조문·별표를 찾고, 답에 쓰는 조문은 get_article, 금액·기준표는 get_annex 로 원문을 확인해.\n"
    "2. 형식: ① 결론 한두 줄 → ② 근거(「규정명」 제N조·별표 N, 핵심 문장 인용, 링크) → ③ 해야 할 일·필요한 서류 → ④ 확인할 점.\n"
    "3. 금액·기한·한도는 원문에 있는 값만 쓰고, 원문에 없으면 '내규에서 찾지 못함'이라고 밝혀.\n"
    "4. 각 근거의 개정 표기(revision)를 함께 적어 줘.")
PROMPTS = [
    {"name": "regulation_answer", "title": "내규로 답하기",
     "description": "질문에 __SHORT__ 내규 조문·별표를 근거로 답합니다.",
     "arguments": [{"name": "question", "description": "궁금한 점(예: 국내 출장 숙박비 상한은?)", "required": True}]},
    {"name": "procedure_checklist", "title": "업무 절차 체크리스트",
     "description": "업무(계약·출장·휴가 등)에 필요한 절차·서류·결재·기한을 내규 근거와 함께 정리합니다.",
     "arguments": [{"name": "task", "description": "하려는 업무(예: 한 달짜리 용역 계약)", "required": True},
                   {"name": "amount", "description": "금액(예: 1,600만원) — 금액 기준이 있으면 정확해집니다", "required": False},
                   {"name": "period", "description": "기간·일정(예: 1개월)", "required": False}]},
    {"name": "regulation_summary", "title": "내규 요약",
     "description": "한 규정의 목적·주요 내용·자주 묻는 조문·별표를 요약합니다.",
     "arguments": [{"name": "regulation", "description": "규정명(예: 여비규정)", "required": True}]},
]
_PROMPT_NAMES = {x["name"] for x in PROMPTS}


def _prompt_text(name: str, args: dict, rules: str | None = None) -> str:
    _ANSWER_RULES = rules or globals()["_ANSWER_RULES"]  # 요청한 기관(?org=)의 문구 — 없으면 기본 기관
    a = {k: str(v).strip()[:500] for k, v in (args or {}).items() if isinstance(k, str) and v is not None}
    if name == "regulation_answer":
        return f"{_ANSWER_RULES}\n\n질문: {a.get('question', '')}"
    if name == "procedure_checklist":
        extra = "".join(f"\n- {lab}: {a[k]}" for k, lab in (("amount", "금액"), ("period", "기간")) if a.get(k))
        return (f"{_ANSWER_RULES}\n"
                "5. 금액이 있으면 금액 기준(…만원 이상·미만)이 걸리는 곳(전결권자·계약 방법·일상감사·서류 생략 등)을 빠짐없이 찾아 표로 정리해.\n"
                "6. 마지막에 준비 서류 체크리스트와 순서(일정)를 적어 줘.\n\n"
                f"업무: {a.get('task', '')}{extra}")
    if name == "regulation_summary":
        return (f"{_ANSWER_RULES}\n"
                f"get_regulation_outline 으로 「{a.get('regulation', '')}」의 목차를 보고, 목적·적용 범위·주요 조문·별표를 "
                "직원이 알아야 할 순서로 요약해 줘(조문 번호 포함).")
    return ""


class ToolError(Exception):
    """도구 실행은 됐지만 결과가 오류(규정 없음 등) — isError 로 돌려 AI 가 고쳐 부르게 한다."""


# 도구 한 번 부르는 동안 모은 알림('※ …으로 찾았습니다', '※ 제99조가 없습니다 — 아래는 낱말 검색 결과') — 결과 첫 줄에 붙인다
_NOTES: contextvars.ContextVar = contextvars.ContextVar("koat_mcp_notes", default=None)
_JSON_TOOLS = {"search", "fetch"}                     # 결과가 JSON 인 도구(알림은 fetch 의 text 안에)


def _note(msg: str) -> None:
    lst = _NOTES.get()
    if lst is not None and msg and msg not in lst:
        lst.append(msg)


def _josa(word: str, a: str, b: str) -> str:
    """받침에 맞는 조사 — _josa('세칙', '을', '를') → '을', _josa('시행세칙', '으로', '로') → '으로'."""
    ch = str(word or "").rstrip()[-1:]
    if "가" <= ch <= "힣":
        jong = (ord(ch) - 0xAC00) % 28
        if a == "으로":
            return "로" if jong in (0, 8) else "으로"     # ㄹ 받침도 '로'
        return a if jong else b
    return f"({a[:1]}){a[1:]}" if a == "으로" else f"{a}({b})"


def _short(s, n: int = 100) -> str:
    """결과에 되돌려 적는 질문은 짧게(10,000자 질문이 머리줄에 그대로 실리지 않게)."""
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[:n] + "…"


_TPL: dict = {}                                       # __ORG__·__SHORT__ 를 바꾸기 전 원문(기관마다 다시 채운다)
_TEXTS: dict = {}


def _sub_org(v, org: dict):
    if isinstance(v, str):
        return v.replace("__ORG__", org.get("name", "")).replace("__SHORT__", org.get("short", ""))
    if isinstance(v, list):
        return [_sub_org(x, org) for x in v]
    if isinstance(v, dict):
        return {k: _sub_org(x, org) for k, x in v.items()}
    return v


def org_texts(org: dict) -> dict:
    """기관에 맞춘 서버 이름·제목·안내·도구·프롬프트 — ?org= 로 부른 기관이 소개에도 그대로 나오게(기관마다 한 번 만들어 둔다)."""
    key = (org.get("id", ""), org.get("name", ""), org.get("short", ""), org.get("brand", ""), bool(org.get("pick")))
    hit = _TEXTS.get(key)
    if hit:
        return hit
    if not _TPL:
        return {"name": SERVER_NAME, "title": SERVER_TITLE, "instructions": INSTRUCTIONS, "rules": _ANSWER_RULES,
                "tools": TOOLS, "prompts": PROMPTS}
    slug = re.sub(r"[^a-z0-9]+", "-", str(org.get("brand") or "").lower()).strip("-") \
        or re.sub(r"[^a-z0-9]+", "-", str(org.get("id") or "").lower()).strip("-")
    out = {"name": f"{slug}-regulations" if slug else "org-regulations",
           "title": _sub_org(_TPL["title"], org), "instructions": _sub_org(_TPL["instructions"], org),
           "rules": _sub_org(_TPL["rules"], org), "tools": _sub_org(_TPL["tools"], org),
           "prompts": _sub_org(_TPL["prompts"], org)}
    if org.get("pick"):                                   # 범용 배포 — 기본 기관이 없어 agency 를 비우면 찾지 않는다
        out["instructions"] = out["instructions"].replace(
            f"agency 를 비우면 {org.get('name', '')} 내규입니다.",
            "agency 는 꼭 넣으세요 — 비우면 어느 기관 내규인지 몰라 찾지 않습니다(기관 주소 /mcp/기관코드 로 연결했으면 비워도 그 기관입니다).")
        out["tools"] = json.loads(json.dumps(out["tools"], ensure_ascii=False).replace(
            f"비우면 {org.get('name', '')} 내규.", "꼭 넣으세요(기관 주소 /mcp/기관코드 로 연결했으면 비워도 됨)."))
    if len(_TEXTS) > 200:
        _TEXTS.clear()
    _TEXTS[key] = out
    return out


def _apply_org(org: dict) -> None:
    """문구 속 __ORG__·__SHORT__ 를 기관 설정(org_config.json)으로 바꾸고 서버 이름을 기관 약칭으로 정한다."""
    global SERVER_NAME, SERVER_TITLE, INSTRUCTIONS, _ANSWER_RULES
    if not _TPL:
        import copy
        _TPL.update({"title": SERVER_TITLE, "instructions": INSTRUCTIONS, "rules": _ANSWER_RULES,
                     "tools": copy.deepcopy(TOOLS), "prompts": copy.deepcopy(PROMPTS)})

    def sub(v):
        if isinstance(v, str):
            return v.replace("__ORG__", org.get("name", "")).replace("__SHORT__", org.get("short", ""))
        if isinstance(v, list):
            return [sub(x) for x in v]
        if isinstance(v, dict):
            return {k: sub(x) for k, x in v.items()}
        return v
    slug = re.sub(r"[^a-z0-9]+", "-", str(org.get("brand") or "").lower()).strip("-")
    SERVER_NAME = f"{slug}-regulations" if slug else "org-regulations"
    SERVER_TITLE, INSTRUCTIONS, _ANSWER_RULES = sub(SERVER_TITLE), sub(INSTRUCTIONS), sub(_ANSWER_RULES)
    TOOLS[:] = sub(TOOLS)
    PROMPTS[:] = sub(PROMPTS)


def register(app, A):
    """내규똑똑 서버 모듈(A)의 검색 함수를 써서 내부 경로(INTERNAL_PATH)에 조회 MCP 를 붙인다(공개 주소는 /mcp)."""
    _apply_org(getattr(A, "ORG", {}) or {})

    # ── 공통 ──────────────────────────────────────────────────────────────
    def _req_org() -> dict:
        """이 요청의 기관 — ?org=(ALIO 기관)이면 그 기관, 아니면 기본 기관(org_config.json)."""
        try:
            o = A._page_org()
        except Exception:
            o = None
        if o and o.get("mode") == "org" and o.get("name"):
            return {"id": o.get("id", ""), "name": o["name"], "short": o.get("short") or o["name"], "brand": "", "other": True}
        if o and o.get("mode") == "pick":                # 범용 배포 — 기본 기관이 없다(도구마다 agency 로 정한다)
            return {"id": "", "name": "알리오 공시 공공기관", "short": "공공기관", "brand": "", "other": True, "pick": True}
        b = getattr(A, "ORG", {}) or {}
        return {"id": "", "name": b.get("name", ""), "short": b.get("short", ""), "brand": b.get("brand", ""), "other": False}

    def _cur() -> dict:
        return org_texts(_req_org())

    def _base_url() -> str:
        env = (os.environ.get("PUBLIC_BASE_URL") or "").strip().rstrip("/")
        if env:
            return env
        proto = (request.headers.get("X-Forwarded-Proto") or request.scheme or "https").split(",")[0].strip()
        host = (request.headers.get("X-Forwarded-Host") or request.host or "").split(",")[0].strip()
        return f"{proto}://{host}" if host else ""

    def _link(q: str) -> str:
        # 고른 기관(/mcp/기관코드·agency)으로 부른 결과면 링크도 그 기관 화면으로 연다
        import naegyu_orgs
        oid = naegyu_orgs.selected()
        org = f"&org={oid}" if oid and oid != naegyu_orgs.bundled_id() else ""
        return f"{_base_url()}/?q={quote(q)}&mode=internal{org}"

    def _art_label(no: str) -> str:
        m = re.match(r"^(\d+)의(\d+)$", str(no))
        return f"제{m.group(1)}조의{m.group(2)}" if m else f"제{no}조"

    def _norm_art(s) -> str:
        """'제5조', '5조의2', '제 16 조의 2', '5', '67-2'·'67－2' → '5' / '16의2' / '67의2'."""
        s = str(s) if isinstance(s, int) and not isinstance(s, bool) else s if isinstance(s, str) else ""   # 글·숫자가 아니면 번호 없음
        s = unicodedata.normalize("NFKC", s)[:200]
        # “제2장 제5조”의 2를 조 번호로 읽지 않게 ‘N조’ 꼴을 먼저 찾고, 없으면 첫 숫자
        m = re.search(r"(\d+)\s*조\s*(?:(?:의|[-‐‑‒–—―])\s*(\d+))?", s) or re.search(r"(\d+)\s*조?\s*(?:(?:의|[-‐‑‒–—―])\s*(\d+))?", s)
        if m and re.match(r"\s*(?:항|호|목|장|절|관|편)", s[m.end():]):       # '제2항'·'제2장'만 온 것은 조 번호가 아니다
            return ""
        if not m or len(m.group(1)) > 4 or len(m.group(2) or "") > 3:    # 조 번호는 네 자리 안 — 터무니없는 수는 번호로 보지 않는다
            return ""
        return m.group(1) + (f"의{m.group(2)}" if m.group(2) else "")

    def _reg(name: str) -> dict:
        """규정명 → 항목. 줄인 이름은 한 규정으로 정해질 때만(결과 첫 줄에 '※ …으로 찾았습니다'),
        후보가 여럿이거나 없는 규정이면 ToolError 와 후보·비슷한 이름('복무규정 세칙'이 복무규정으로 가지 않게)."""
        name = re.sub(r"\s+", " ", str(name or "")).strip()[:120]
        if not name:
            raise ToolError("규정명을 입력하세요.")
        r = A._resolve_reg(name)
        reg = r["reg"]
        if reg:
            if r["how"] == "fixed":
                t = reg.get("title", "")
                oth = f" (이름이 비슷한 다른 내규: {', '.join(r['others'][:4])})" if r["others"] else ""
                _note(f"※ '{name}'{_josa(name, '을', '를')} 「{t}」{_josa(t, '으로', '로')} 찾았습니다.{oth}")
                if A._ask_subgroup(t, name) < 1:       # '복무규정' → 「임원복무규정」 — 직원에게 적용하는 규정으로 잘못 읽지 않게
                    _note(f"※ 「{t}」{_josa(t, '은', '는')} {A._ASK_SUBGROUP.search(re.sub(r'[ ]+', '', t)).group(0)} 등 일부에게만 적용하는 내규일 수 있습니다. 전 직원 기준은 search_regulations 로 찾으세요.")
            return reg
        c = r["cands"]
        if r["how"] == "ambiguous":
            more = f" 등 {len(c)}개" if len(c) > 10 else ""
            raise ToolError(f"'{name}'{_josa(name, '으로', '로')} 찾은 내규가 여러 개입니다: {', '.join(c[:10])}{more}. "
                            "이 중 맞는 규정명으로 다시 부르세요.")
        hint = f" 비슷한 이름: {', '.join(c)}." if c else ""
        hint = hint + _topic_hint(name) or " list_regulations 로 이름을 확인하세요."
        raise ToolError(f"'{name}' 내규를 찾지 못했습니다.{hint}")

    def _topic_hint(name: str) -> str:
        """그 이름의 규정이 없어도 같은 일을 정한 조문이 있으면 알려 준다('여비규정' 없음 → 「복무요령」 제60조(국내여비))."""
        stem = re.sub(r"\s*(?:에\s*관한\s*)?(?:규정|규칙|세칙|내규|요령|지침|기준|예규|매뉴얼)$", "", name).strip()
        if len(stem) < 2 or stem == name:
            return ""
        try:
            rows = [x for x in A._ask_related(stem, 12) if stem in str(x.get("art_title") or "")]
            regs = [x["reg"] for x in rows]
            rows = sorted(rows, key=lambda x: (-regs.count(x["reg"]) * A._ask_subgroup(x["reg"], stem), regs.index(x["reg"])))[:3]   # 그 일을 많이 정한 규정부터
        except Exception as e:
            print(f"[mcp] 관련 조문 안내 실패: {e}")
            return ""
        if not rows:
            return ""
        return (f" 같은 이름의 규정은 없지만 '{stem}'{_josa(stem, '은', '는')} 다음 조문에 있습니다: "
                + ", ".join(f"「{x['reg']}」 제{x['art'].replace('의', '조의', 1) if '의' in x['art'] else x['art'] + '조'}({x['art_title']})" for x in rows) + ".")

    def _meta_line(reg: dict) -> str:
        bits = [x for x in (reg.get("category", ""), reg.get("revision", "")) if x]
        return " · ".join(bits)

    def _articles(reg: dict, max_chars: int = 12000) -> list:
        import naegyu_chunks as reg_chunks
        return list(reg_chunks.iter_chunks([reg.get("slug", "")], max_chars=max_chars))

    def _strip_head(title: str, text: str) -> str:
        return text[len(title):].strip() if text.startswith(title) else text

    def _int(v, default, lo, hi):
        try:
            v = int(v)
        except (TypeError, ValueError, OverflowError):     # NaN·Infinity·1e400 도 기본값으로
            v = default
        return max(lo, min(hi, v))

    def _addenda_note(reg: dict) -> str:
        """'부칙 제1조' 안내 — 부칙은 개정할 때마다 따로 있어 제1조가 여럿이다(웹 article_missing.addenda 와 같은 뜻).
        본칙 제1조로 바꿔 주지 않고, 부칙이 시작하는 전문 위치(get_regulation offset)를 알려 준다."""
        title = reg.get("title", "")
        body = A._reg_body_text(reg.get("slug", "")) or ""
        cut = re.search(r"\n\s*부\s*칙", body)
        where = (f"get_regulation(regulation=\"{title}\", offset={cut.start() + 1}) 로 전문 끝의 부칙을 읽으세요"
                 if cut else f"get_regulation(regulation=\"{title}\") 로 전문을 확인하세요")
        return (f"「{title}」 부칙은 개정할 때마다 따로 있어 '제1조'가 여럿이라 하나로 정할 수 없습니다"
                f"(get_article 은 본칙 조문만 돌려줍니다). {where}.")

    # ── 도구 ──────────────────────────────────────────────────────────────
    def t_get_article(regulation, article, **_):
        reg = _reg(regulation)
        if re.search(r"부\s*칙", str(article or "")):   # '부칙 제1조'를 본칙 제1조(목적)로 바꿔 주지 않는다
            raise ToolError(_addenda_note(reg))
        if re.match(r"\s*[\[［〔【<＜(（「]?\s*(?:별\s*[표지]|서\s*식)", str(article or "")):   # '별표 2'를 제2조로 읽지 않는다
            raise ToolError("별표·별지는 조문이 아닙니다. 별표는 get_annex, 별지 서식은 get_form 으로 읽으세요.")
        no = _norm_art(article)
        if not no:
            raise ToolError("조문 번호를 입력하세요(예: 5, 제5조, 제16조의2).")
        title = reg.get("title", "")
        # 부칙 머리 뒤의 '제N조(…)'(부칙 조문·다른 내규 개정문·별지 계약서 조항)는 이 규정의 조문이 아니다
        arts = [x for x in _articles(reg) if x["no"] and not x.get("addenda")]
        for c in arts:
            if str(c["no"]) == no and not c["boiler"]:
                break
        else:
            c = next((c for c in arts if str(c["no"]) == no), None)
            if not c:
                gone = A._int_deleted_article(reg, no)      # '제32조 삭제 <개정 2023.07.26.>' — 없다가 아니라 삭제됐다고(웹과 같은 안내)
                if gone:
                    note = f" {gone['note']}" if gone.get("note") else ""
                    raise ToolError(f"「{title}」 {_art_label(no)}는 삭제된 조문입니다{note}. 지금은 내용이 없습니다.")
                have = [str(x["no"]) for x in arts if not x["boiler"]]
                rng = f" (이 규정의 조문: {_art_label(have[0])}~{_art_label(have[-1])})" if have else ""
                raise ToolError(f"「{title}」에 {_art_label(no)}가 없습니다.{rng}")
        q = f"{title} {_art_label(no)}"
        return (f"「{title}」 {_art_label(no)}" + (f"({c['art_title']})" if c["art_title"] else "")
                + f"\n[{_meta_line(reg)}] {_link(q)}\n\n{split_clauses(_strip_head(title, c['text']))}")

    def _orig_link(reg: dict) -> str:
        """원본 원문 페이지 — 저장소 내규는 /regulations/, 알리오에서 받은 기관은 /org-regs/<기관코드>/(A.REG_URL_PREFIX)."""
        prefix = getattr(A, "REG_URL_PREFIX", "/regulations") or "/regulations"
        return f"{_base_url()}{prefix}/{quote(reg.get('slug', ''))}/index.html"

    def _att(reg: dict) -> dict:
        """별표·별지 목록 — 웹 별표 카드·서식 라이브러리와 같은 것(A._att_items: 원본 HTML, 없으면 본문 평문)."""
        try:
            return {"별표": A._att_items(reg, "별표"), "별지": A._att_items(reg, "별지")}
        except Exception as e:
            print(f"[mcp] 별표·별지 읽기 실패: {e}")
            return {"별표": {}, "별지": {}}

    def _nat(k: str):
        return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", str(k))]

    def _att_num(it: dict) -> str:
        """get_annex·get_form 의 number 에 넣을 값 — 번호, 번호 없는 별표는 표 이름(그대로 넣으면 열린다)."""
        return it.get("ref") or it["no"]

    def _find_att(reg: dict, kind: str, q: str, items: dict):
        """별표·별지 하나 — 가지 번호는 '6의2'·'6-2'·'6－2' 어느 표기로 적어도 찾는다(원본 표기는 규정마다 다름).
        items 는 _att(reg)[kind](웹·커넥터가 함께 쓰는 목록)."""
        import reg_attach
        q = unicodedata.normalize("NFKC", str(q or ""))
        slug = reg.get("slug", "")
        it = reg_attach.find(slug, kind, q, items=items)
        if not it:
            alt = re.sub(r"(\d)\s*의\s*(\d)", r"\1-\2", q)
            if alt == q:
                alt = re.sub(r"(\d)\s*[-‐‑‒–—―]\s*(\d)", r"\1의\2", q)
            if alt != q:
                it = reg_attach.find(slug, kind, alt, items=items)
        return it

    def _att_line(it: dict) -> str:
        gone = (" — 삭제됨" + (f"({it['deleted_on']})" if it.get("deleted_on") else "")) if it["deleted"] else ""
        nonum = f" → number=\"{_att_num(it)}\"" if it["no"].startswith("무번호") and not it["deleted"] else ""
        return (f"- {it['label']}" + (" (번호 없음)" if it["no"].startswith("무번호") else "")
                + (f" {it['title']}" if it["title"] else "") + (f" ({it['basis']})" if it["basis"] else "") + gone + nonum)

    def _att_have(items: dict) -> str:
        """오류 안내에 쓰는 '있는 번호' — 삭제된 것은 빼고, 번호 없는 별표는 표 이름으로."""
        live = [it for it in sorted(items.values(), key=lambda x: _nat(x["no"])) if not it["deleted"]]
        return ", ".join(f"\"{_att_num(it)}\"(번호 없음)" if it["no"].startswith("무번호") else it["no"] for it in live) or "없음"

    def _att_list(reg: dict) -> str:
        att = _att(reg)
        out = []
        for kind in ("별표", "별지"):
            items = att[kind]
            if items:
                out.append(f"{'별표' if kind == '별표' else '별지 서식'} {len(items)}개")
                out += [_att_line(items[k]) for k in sorted(items, key=_nat)]
        return "\n".join(out)

    def _att_text(reg: dict, it: dict, q: str) -> str:
        title = reg.get("title", "")
        body = it["text"] or "(내용 없음)"
        if len(body) > 20000:
            body = body[:20000] + "\n…(길어서 앞부분만 — 전체는 원본 링크에서)"
        head = (f"「{title}」 {it['label']}" + (f" {it['title']}" if it["title"] else "")
                + (f" ({it['basis']})" if it["basis"] else ""))
        links = (f"내규똑똑: {_link(q)} · 원본: {_orig_link(reg)}" if it["kind"] == "별표"
                 else f"원본(서식 모양 그대로): {_orig_link(reg)}")
        notes = []
        if it["revision"]:
            notes.append(f"개정 표기: {it['revision']}")
        if it["deleted"]:
            notes.append("이 " + it["kind"] + "는 삭제되었습니다" + (f"({it['deleted_on']} 삭제)." if it.get("deleted_on") else "."))
        if it.get("dups"):
            notes.append(f"원문에 같은 번호의 {it['kind']}가 하나 더 있습니다(" + ", ".join(it["dups"]) + ") — 원본에서 함께 확인하세요.")
        if it.get("tables"):
            notes.append("표는 원본의 칸 구성을 Markdown 표로 옮긴 것입니다(합친 칸은 아래 줄에 같은 값을 채움, <br>는 칸 안 줄바꿈).")
        return f"{head}\n[{_meta_line(reg)}] {links}\n" + "\n".join("※ " + x for x in notes) + "\n\n" + body

    def _att_group(reg: dict, kind: str, q: str, items: dict):
        """호 번호만 적었는데 원문이 그 호를 서식1~k 로 나눠 둔 경우('감사규정 시행세칙' 별지 9) → (항목, None)
        (하나뿐이면 그것) 또는 (None, 그 호의 서식 목록 안내). 그런 호가 아니면 (None, None)."""
        import reg_attach
        subs = reg_attach.group(reg.get("slug", ""), kind, q, items=items)
        if len(subs) == 1:
            return subs[0], None
        if not subs:
            return None, None
        title = reg.get("title", "")
        lab = reg_attach._label(kind, reg_attach.parse_no(q))
        tool = "get_form" if kind == "별지" else "get_annex"
        lines = [f"「{title}」 {lab}은(는) 원문에서 {len(subs)}개로 나뉘어 있습니다 — 보려는 것의 number 로 {tool} 을(를) 다시 부르세요.",
                 f"[{_meta_line(reg)}] 원본: {_orig_link(reg)}"]
        lines += [_att_line(it) + f" → {tool}(regulation=\"{title}\", number=\"{_att_num(it)}\")" for it in subs]
        return None, "\n".join(lines)

    def t_get_annex(regulation, number=None, **_):
        import reg_attach
        reg = _reg(regulation)
        title = reg.get("title", "")
        q = str(number or "").strip()
        if not q or re.fullmatch(r"별\s*표", q):
            lst = _att_list(reg)
            if not lst:
                return f"「{title}」에서 별표·별지 서식을 찾지 못했습니다(없거나 원본에서 읽지 못함). get_regulation 으로 전문을 확인하세요."
            return f"「{title}」 [{_meta_line(reg)}]\n{lst}\n\n번호를 get_annex(별표) / get_form(별지 서식)에 넘기면 원문을 받습니다."
        if re.match(r"\s*별\s*지", q):
            return t_get_form(regulation, q)
        items = _att(reg)["별표"]
        it = _find_att(reg, "별표", q, items)
        if not it:
            it, lst = _att_group(reg, "별표", q, items)
            if lst:
                return lst
        if it:
            return _att_text(reg, it, A._att_query(title, it))
        raise ToolError(f"「{title}」에서 별표 '{_short(q, 40)}'을(를) 찾지 못했습니다. 있는 별표: {_att_have(items)}")

    def t_get_form(regulation, number=None, **_):
        import reg_attach
        reg = _reg(regulation)
        title = reg.get("title", "")
        q = str(number or "").strip()
        if not q:
            raise ToolError("별지 번호를 입력하세요(예: 5, 제5호). 목록은 get_annex 에 번호 없이 부르면 됩니다.")
        if re.match(r"\s*[\[〔【(（<]?\s*별\s*표", q):           # “별표 3”을 같은 번호의 별지로 답하지 않는다
            return t_get_annex(regulation, q)
        items = _att(reg)["별지"]
        it = _find_att(reg, "별지", q, items)
        if not it:
            it, lst = _att_group(reg, "별지", q, items)
            if lst:
                return lst
        if not it:
            raise ToolError(f"「{title}」에서 별지 '{_short(q, 40)}'을(를) 찾지 못했습니다. 있는 별지 서식 번호: {_att_have(items)}")
        return _att_text(reg, it, title)

    def t_find_forms(keyword, kind="all", **_):
        kw = _clean_kw(keyword)
        if not kw:
            raise ToolError("찾을 서식 이름을 입력하세요(예: 휴가 신청서).")
        kinds = ("별지", "별표") if kind not in ("별지", "별표") else (kind,)
        hits = A._match_forms(kw, kinds=kinds)          # 웹 서식 라이브러리와 같은 셈법
        said = ""
        if not hits:
            said, hits = A._match_forms_near(kw, kinds)
        if not hits:
            raise ToolError(f"'{_short(kw)}' 이름의 서식·별표를 찾지 못했습니다." + _form_near(kw, kinds))
        lines = [f"'{_short(kw)}' 서식·별표 {min(len(hits), 20)}개" + (f"(전체 {len(hits)}개 중)" if len(hits) > 20 else "")]
        if said:
            lines.insert(0, f"※ '{_short(kw)}' 이름의 서식은 없어 '{said}'(으)로 찾았습니다.")
        for it in hits[:20]:
            tool = "get_form" if it["kind"] == "별지" else "get_annex"
            lines.append(f"- 「{it['reg']}」 {it['label']}" + (f" {it['title']}" if it["title"] else "")
                         + (f" ({it['basis']})" if it["basis"] else "") + f" → {tool}(regulation=\"{it['reg']}\", number=\"{it.get('ref') or it['no']}\")")
        return "\n".join(lines)

    def _form_near(kw, kinds) -> str:
        """이름이 맞는 서식이 없을 때 — 줄인 말로 찾은 서식('휴가신청서' → '휴가')이나 그 말을 다룬 조문을 알려 준다."""
        core = re.sub(r"\s*(?:신청서|신고서|확인서|동의서|보고서|서약서|계획서|요청서|명세서|의뢰서|양식|서식|대장)$", "", kw).strip()
        words = [w for w in dict.fromkeys([core, *core.split(" ")]) if len(w) >= 2 and w != kw and w not in ("허가", "신청", "승인", "신고", "보고", "관리", "사용")]
        for w in words:
            near = A._match_forms(w, kinds=kinds)[:5]
            if near:
                return f" '{w}'{_josa(w, '이', '가')} 든 서식: " + ", ".join(f"「{x['reg']}」 {x['label']} {x['title']}".strip() for x in near) + "."
        return " 이 기관 공시 내규에는 없을 수 있습니다. 관련 조문은 search_regulations 로 찾아보세요."

    def _clean_kw(v) -> str:
        return re.sub(r"\s+", " ", str(v or "")).strip()[:100]

    def t_outline(regulation, **_):
        reg = _reg(regulation)
        title = reg.get("title", "")
        arts = [c for c in _articles(reg, 200) if not c["boiler"]]
        lines = [f"「{title}」 [{_meta_line(reg)}] {_link(title)}", f"조문 {len(arts)}개"]
        lines += [f"- {_art_label(c['no'])}" + (f"({c['art_title']})" if c["art_title"] else "") for c in arts]
        lst = _att_list(reg)
        if lst:
            lines.append(lst)
        return "\n".join(lines)

    def t_get_regulation(regulation, offset=0, max_chars=15000, **_):
        reg = _reg(regulation)
        title = reg.get("title", "")
        body = A._reg_body_text(reg.get("slug", "")) or ""
        off = _int(offset, 0, 0, max(0, len(body)))
        size = _int(max_chars, 15000, 1000, 30000)
        part = body[off:off + size]
        nxt = off + len(part)
        tail = (f"\n\n…(이어서 읽기: offset={nxt}, 전체 {len(body):,}자)" if nxt < len(body)
                else f"\n\n(끝 — 전체 {len(body):,}자)")
        warn = A._src_warn(body) if off == 0 else ""      # 원본 파일 문제(스캔본·조 제목만·깨진 글자)는 알리기만
        return (f"「{title}」 전문 [{_meta_line(reg)}] {_link(title)}\n" + (f"※ {warn}\n" if warn else "")
                + f"{off:,}~{nxt:,}자\n\n{part}{tail}")

    def t_list(keyword=None, category=None, **_):
        man = A._load_reg_manifest()
        kw = A._norm_key(keyword or "")
        cat = str(category or "").strip()
        rows = [m for m in man if m.get("title")
                and (not kw or kw in A._norm_key(m["title"]))
                and (not cat or cat in str(m.get("category", "")))]
        if not rows:
            raise ToolError("조건에 맞는 내규가 없습니다." + (f" (전체 {len(man)}개)" if man else ""))
        cats = {}
        for m in rows:
            cats.setdefault(m.get("category") or "기타", []).append(m)
        out = [f"내규 {len(rows)}개" + (f" (전체 {len(man)}개 중)" if len(rows) != len(man) else "")]
        for c, ms in cats.items():
            out.append(f"\n[{c}] {len(ms)}개")
            out += [f"- {m['title']}" + (f" · {m['revision']}" if m.get("revision") else "") for m in ms]
        return "\n".join(out)

    def _ref_miss(typed: str, miss: str) -> None:
        """'규정명 제N조·별표N·별지N'의 규정명이 모호하거나 없는 규정일 때 — 알림을 붙이고 낱말 검색으로."""
        r = A._resolve_reg(typed)
        if r["how"] == "ambiguous" or (r["how"] == "none" and A._REG_KIND_TAIL.search(A._reg_key(typed))):
            try:
                _reg(typed)
            except ToolError as e:
                _note(f"※ {str(e).rstrip('. ')}{miss}")

    def _search_hits(query: str, limit: int) -> list:
        """[{id, reg, art|annex, title, text, link, revision}]"""
        q = re.sub(r"\s+", " ", str(query or "")).strip()[:300]     # 웹 검색(internal_search)과 같은 공백·길이 처리
        if len(q) < 2:
            raise ToolError("검색어를 2자 이상 입력하세요.")
        miss = " — 아래는 낱말 검색 결과입니다."
        areg = A._int_addenda_ref(q)
        if areg:                                         # '여비규정 부칙 제1조' → 본칙 제1조·일반 검색 대신 부칙 안내(웹과 같게)
            return [{"id": areg["title"], "reg": areg["title"], "label": "부칙", "text": _addenda_note(areg),
                     "full": True, "revision": areg.get("revision", ""), "link": _link(areg["title"])}]
        ref = A._int_article_ref(q)
        m_art = A._INT_ART_RE.match(q)
        if ref:                                          # '여비규정 제5조' → 그 조문
            reg, no, _rest = ref
            try:
                _reg(m_art.group("reg") if m_art else reg["title"])   # 줄인 이름을 고쳐 찾았으면 첫 줄에 밝힘
                txt = t_get_article(reg["title"], no)
                return [{"id": f"{reg['title']}#{_art_label(no)}", "reg": reg["title"], "label": _art_label(no),
                         "text": txt, "full": True, "revision": reg.get("revision", ""),
                         "link": _link(f"{reg['title']} {_art_label(no)}")}]
            except ToolError as e:                       # 없는 조문('여비규정 제99조') — 조용히 다른 조문을 주지 않고 알림
                _note(f"※ {str(e).rstrip('. ')}{miss}")
        elif m_art and m_art.group("je"):
            _ref_miss(m_art.group("reg"), miss)
        aref = A._int_att_ref(q)
        if not aref:                                     # '복무규정 세칙 별지3'처럼 줄인 이름 — 번호까지 적었으면 고쳐 찾고 첫 줄에 밝힘
            ma = A._INT_ATT_RE.match(q)
            if ma and re.search(r"\d", ma.group("tail") or ""):
                if A._resolve_reg(ma.group("reg"))["reg"]:
                    try:
                        import reg_attach
                        reg = _reg(ma.group("reg"))
                        tail = re.sub(r"^[\s\]〕】)）❳]+|[\s\]〕】)）❳]+$", "", ma.group("tail") or "")
                        aref = (reg, "별표" if "표" in ma.group("kind") else "별지", reg_attach.parse_no(tail) or tail)
                    except ToolError:
                        aref = None
                else:
                    _ref_miss(ma.group("reg"), miss)
        if aref:                                         # '여비규정 별표2'·'기술평가규정 별지6의2' → 그것, '여비규정 별표' → 목록
            reg, kd, n = aref
            try:
                txt = t_get_annex(reg["title"], (n if kd == "별표" else f"별지 {n}") if n else None)
                return [{"id": f"{reg['title']}#{kd if n else '별표'}{n}", "reg": reg["title"], "label": f"{kd} {n}".strip(),
                         "text": txt, "full": True, "revision": reg.get("revision", ""),
                         "link": _link(f"{reg['title']} {kd}{n}" if re.match(r"\d", n) or not n else f"{reg['title']} {kd} {n}")}]
            except ToolError as e:                       # 없는 번호('여비규정 별표99')
                _note(f"※ {str(e).rstrip('. ')}{miss}")
        man = {A._norm_key(m.get("title", "")): m for m in A._load_reg_manifest()}
        q, fixed = A._ask_fix(q)                         # '징게 기준' → '징계 기준', '법인카드사용제한' → '법인카드 사용제한'
        for a, b in fixed:
            _note(f"※ '{a}'{_josa(a, '은', '는')} 이 기관 내규에 없는 말이라 '{b}'{_josa(b, '으로', '로')} 찾았습니다.")
        picks = A._ask_related(q, n=limit)
        q, said = A._ask_talk(q)                         # '부모님 돌아가시면 휴가' → '경조사 휴가'(이 기관 내규에 있는 용어로)
        terms = A._ask_search_terms(q)
        terms += [t for t in said if t not in terms]
        if said:
            _note(f"※ 풀어 쓴 말을 내규 용어 '{said[0]}'{_josa(said[0], '으로', '로')} 바꿔 찾았습니다.")
        idf = {t: w * A._ask_syn_weight(t, q) for t, w in _idf(terms).items()}
        # 가장 드문 낱말(핵심어)이 없는 조문은 낮춘다 — '재택근무 신청 방법'에 아무 '신청' 조문이 앞서지 않게
        anchors = A._ask_anchors(terms, {t: _DF["df"].get(t, 0) for t in terms}, max(1, len(A._ask_chunks()) + len(_annex_rows())))
        anchors |= set(said) if anchors & set(said) else set()
        off = lambda *ts: 1.0 if not anchors or any(A._ask_count(a, t) for a in anchors for t in ts) else A._ASK_OFF_ANCHOR
        gone = A._absent_words(q)
        if gone and any(idf.values()):                # 없는 말을 빼고 찾았으면 밝힌다(다른 낱말의 결과를 그 말의 근거로 읽지 않게)
            _note(f"※ {', '.join(chr(39) + w + chr(39) for w in gone[:3])}{_josa(gone[:3][-1], '은', '는')} 이 기관 내규에 나오지 않는 말이라 나머지 낱말로 찾은 결과입니다.")
        out = []
        for x in picks:
            m = man.get(A._norm_key(x["reg"])) or {}
            lab = _art_label(x["art"])
            body = _strip_head(x["reg"], x["text"])
            found = {(a, b or "") for a, b in re.findall(r"별\s*표\s*(\d+)(?:\s*(?:의|[-‐‑‒–—―])\s*(\d+))?", body)}
            refs = []
            if found:
                have = {k for k, v in _att(m)["별표"].items() if not v["deleted"]} if m else set()
                for a, b in found:                    # 목록 키는 규정마다 '4-1' 또는 '2의2' — 있는 쪽으로
                    k = next((c for c in ((f"{a}의{b}", f"{a}-{b}") if b else (a,)) if c in have), None)
                    if k:
                        refs.append(k)
                refs = sorted(set(refs), key=_nat)
            out.append({"id": f"{x['reg']}#{lab}", "reg": x["reg"], "label": lab + (f"({x['art_title']})" if x["art_title"] else ""),
                        "text": body, "full": False, "revision": m.get("revision", ""),
                        "link": _link(f"{x['reg']} {lab}"), "src": x.get("src", ""),
                        "score": _score(terms, idf, x["reg"] + " " + x["art_title"], x["text"]) * _amt_boost(q, x["text"]) * off(x["reg"], x["art_title"], x["text"]) * A._ask_subgroup(x["reg"], q)
                        * A._ask_days_boost(q, x["art_title"], x["text"]) * A._ask_title_fit(q, x["art_title"], x["text"], x["reg"]),
                        "annex_refs": refs})
        for sc, r in _annex_hits(q, terms, idf, n=max(3, limit // 3)):   # limit 를 올리면 별표·별지도 더
            kd = r.get("kind", "별표")
            no = r["no"]
            rid = f"{r['reg']}#{'별표' if kd == '별표' else '별지'}{_att_num(r['item'])}"   # 번호 없는 별표는 표 이름(fetch 가 그대로 받음)
            link = _link(A._att_query(r["reg"], r["item"])) if kd == "별표" else _link(r["reg"])
            sc *= off(r["reg"], r["name"], r["basis"], r["text"]) * A._ask_subgroup(r["reg"], q)
            if kd != "별표" and not A._ASK_FORM_Q.search(q):
                sc *= 0.4                                # 서식을 찾는 말이 없으면 빈 서식보다 내용을 정한 조문을 먼저
            if len(r["text"]) > 2500 and not any(t in r["name"] for t in terms if idf.get(t)):
                sc *= 0.5                                # 온갖 항목을 담은 긴 표(전결표·불인정 기준)는 이름이 맞지 않으면 맞는 조문보다 뒤로
            out.append({"id": rid, "reg": r["reg"],
                        "label": r.get("label", f"별표 {no}") + (f" {r['name']}" if r["name"] else "") + (f" ({r['basis']})" if r["basis"] else ""),
                        "text": r["text"], "full": False, "revision": r["revision"],
                        "link": link, "src": "annex" if kd == "별표" else "form", "score": sc, "annex_refs": [],
                        "next": (f"get_annex(regulation=\"{r['reg']}\", number=\"{_att_num(r['item'])}\")" if kd == "별표"
                                 else f"get_form(regulation=\"{r['reg']}\", number=\"{_att_num(r['item'])}\")")})
        # 키워드 점수 순(의미 검색으로만 찾은 조문은 점수 0 — 원래 자리 근처에 남도록 안정 정렬)
        kw = sorted([h for h in out if h["score"] > 0], key=lambda h: -h["score"])
        rest = [h for h in out if h["score"] <= 0]
        merged = kw[:max(1, limit - len(rest[:limit // 3]))] + rest
        return merged[:limit]

    # 별표도 찾는다 — 금액·대상 기준이 별표에만 있는 경우가 많다('일상감사 대상' → 감사규정 시행세칙 별표2)
    _ANNEX_IDX = {"key": None, "rows": []}

    def _annex_rows() -> list:
        man = A._load_reg_manifest()
        # 기관마다 규정 폴더가 다르다(naegyu_orgs 가 REG_DIR·목록을 바꿔 끼움) — 같은 건수의 다른 기관 표를 주지 않게
        key = (A.REG_DIR, id(man), len(man), sum(len(m.get("revision", "")) for m in man))
        if _ANNEX_IDX["key"] != key:
            rows = []
            for m in man:
                t = m.get("title", "")
                if not t:
                    continue
                att = _att(m)                            # 원본 HTML(없으면 본문 평문) — 웹과 같은 목록
                for kd in ("별표", "별지"):
                    for it in att[kd].values():
                        if it["deleted"] or not it["text"]:
                            continue
                        rows.append({"reg": t, "kind": kd, "no": it["no"], "label": it["label"], "name": it["title"],
                                     "basis": it["basis"], "text": it["text"], "revision": m.get("revision", ""), "item": it})
            _ANNEX_IDX.update(key=key, rows=rows)
        return _ANNEX_IDX["rows"]

    _DF = {"key": None, "df": {}}

    def _idf(terms: list) -> dict:
        """조문과 별표·별지를 한 묶음으로 본 IDF — 서식에만 나오는 말('연차저축')도 셈에 들어간다."""
        import math
        chunks = A._ask_chunks()
        rows = _annex_rows()
        key = (id(chunks), len(chunks), id(rows), len(rows))
        if _DF["key"] != key or len(_DF["df"]) > 5000:
            _DF.update(key=key, df={})
        cache = _DF["df"]
        n_all = max(1, len(chunks) + len(rows))
        out = {}
        for t in terms:
            if t not in cache:
                has = lambda *xs: any(A._ask_count(t, x) for x in xs)
                cache[t] = (sum(1 for _, _, at, text in chunks if has(text, at))
                            + sum(1 for r in rows if has(r["text"], r["name"], r["basis"])))
            df = cache[t]
            out[t] = math.log((n_all + 1) / (df + 1)) if df else 0.0
        return out

    def _score(terms, idf, head, text) -> float:
        lt = A._ask_loose(text) if any(len(t) >= A._ASK_LOOSE_MIN for t in terms) else ""
        sc, hit = 0.0, 0                               # _ask_related 와 같은 셈법(제목에 있으면 가산)
        for t in terms:
            w = idf.get(t, 0.0)
            got = (3 if A._ask_count(t, head) else 0) + min(A._ask_count(t, text, lt), 4) if w else 0
            if got:
                sc += w * got
                hit += 1
        return sc * (1 + 0.5 * (hit - 1)) if sc else 0.0

    # 질문에 금액이 있으면('1,600만원', '3천만원', '2억') 금액 기준(…만원 이상·미만·이하·초과)이 적힌 곳을 위로
    _AMT_Q = re.compile(r"\d[\d,]*\s*(?:천|백)?\s*(?:만\s*원|억)|[일이삼사오육칠팔구십백천]+\s*만\s*원")
    _AMT_RULE = re.compile(r"(?:\d[\d,]*|[일이삼사오육칠팔구십])\s*(?:천|백)?\s*(?:만\s*원|억\s*원?)\s*(?:\(부가세[^)]*\)\s*)?(?:이상|미만|이하|초과)")

    def _amt_boost(q: str, text: str) -> float:
        return 1.6 if _AMT_Q.search(q) and _AMT_RULE.search(text) else 1.0

    def _annex_hits(q: str, terms: list, idf: dict, n: int = 3) -> list:
        live = [t for t in terms if idf.get(t)]        # 내규에 한 번도 안 나오는 말('1600만원')은 빼고
        need = max(1, (len(live) + 1) // 2)            # 낱말 절반 이상이 맞는 별표만
        out = []
        for r in _annex_rows():
            head = f"{r['reg']} {r.get('label', '별표')} {r['name']} {r['basis']}"
            sc = _score(terms, idf, head, r["text"]) * _amt_boost(q, r["text"])
            if sc and sum(1 for t in terms if idf.get(t) and (A._ask_count(t, head) or A._ask_count(t, r["text"]))) >= need:
                out.append((sc, r))
        out.sort(key=lambda x: -x[0])
        return out[:n]

    def t_search_regulations(query, limit=8, **_):
        n = _int(limit, 8, 1, 20)
        hits = _search_hits(query, n)
        qs = _short(query)
        if not hits:
            qq = str(query or "").strip()
            names = A._reg_similar(qq, limit=5) if len(qq) <= 40 else [x["title"] for x in A._name_match_regs(qq, 5)]
            tip = f" 이름이 비슷한 내규: {', '.join(names)}" if names else " 다른 낱말로 다시 찾아 보세요."
            return f"'{qs}'{_josa(qs, '과', '와')} 관련된 조문을 찾지 못했습니다.{tip}"
        if hits[0]["full"]:
            return hits[0]["text"]
        lines = [f"'{qs}' 관련 조문·별표 {len(hits)}개 (관련도 순). 1~3위는 전문, 나머지는 앞부분입니다 — "
                 "더 필요하면 get_article(조문)·get_annex(별표)로 확인하세요."]
        for i, h in enumerate(hits, 1):
            body = h["text"] if h["label"].startswith("별") else split_clauses(h["text"])      # 항·호마다 줄로 — 그대로 고쳐 개정안에 넣기 좋게
            cap = 3000 if i <= 3 else 400                 # 상위 결과는 전문 — 도구를 다시 부르는 수를 줄인다
            if len(body) > cap:
                body = body[:cap] + ("…(이어서 get_article/get_annex)" if i <= 3 else "…")
            more = ("\n   → 이 조문이 가리키는 별표: " + ", ".join(f"별표 {r}" for r in h["annex_refs"])
                    + " (get_annex 로 확인)") if h.get("annex_refs") else ""
            if h.get("next") and i > 3:
                more += f"\n   → 원문: {h['next']}"
            lines.append(f"\n{i}. 「{h['reg']}」 {h['label']}" + (f" [{h['revision']}]" if h["revision"] else "")
                         + f"\n   {h['link']}\n   {body}{more}")
        return "\n".join(lines)

    def _id_prefix() -> str:
        """다른 기관(agency·?org=)의 search 결과 id 앞에 기관코드를 붙인다 — fetch 가 id 만으로 같은 기관을 연다."""
        import naegyu_orgs
        oid = naegyu_orgs.selected()
        return f"{oid}::" if oid and oid != naegyu_orgs.bundled_id() else ""

    def t_search(query, **_):
        hits = _search_hits(query, 10)
        pre = _id_prefix()
        return json.dumps({"results": [{"id": pre + h["id"], "title": f"{h['reg']} {h['label']}", "url": h["link"]}
                                       for h in hits]}, ensure_ascii=False)

    def t_fetch(id, **_):
        rid = str(id or "").strip()
        reg_name, _, part = re.sub(r"^[A-Z]\d{3,6}::", "", rid).partition("#")
        if not reg_name:
            raise ToolError("id 가 비었습니다.")
        if part.startswith("별표"):
            text = t_get_annex(reg_name, part)
            q = f"{reg_name} {part}"
        elif part.startswith("별지"):
            text = t_get_form(reg_name, part)
            q = reg_name
        elif part:
            text = t_get_article(reg_name, part)
            q = f"{reg_name} {part}"
        else:
            text = t_get_regulation(reg_name, 0, 30000)
            q = reg_name
        reg = _reg(reg_name)
        notes = _NOTES.get() or []
        if notes:                                     # JSON 결과라 알림은 text 첫 줄에
            text = "\n".join(notes) + "\n" + text
        return json.dumps({"id": rid, "title": f"{reg.get('title', reg_name)} {part}".strip(), "text": text,
                           "url": _link(q), "metadata": {"category": reg.get("category", ""),
                                                          "revision": reg.get("revision", "")}},
                          ensure_ascii=False)

    # ── 제·개정 절차 안내: 내규 에이전트의 기관 프로필(org_config.json 의 procedure)로 답한다 ──
    def _org():
        try:
            with open(os.environ.get("ORG_CONFIG") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "org_config.json"), encoding="utf-8") as f:
                o = json.load(f)
        except Exception:
            raise ToolError("절차 정보(기관 프로필)를 읽지 못했습니다.")
        rep_ = {"{org}": o.get("org_name", ""), "{short}": o.get("org_short", ""), "{head}": o.get("head", "기관장"),
                "{deputy}": o.get("deputy", ""), "{rules}": o.get("rules_name", ""), "{reg}": o.get("reg_word", "내규"),
                "{notice_days}": str(o.get("notice_days", "")), "{staff_days}": str(o.get("staff_days", ""))}

        def fmt(v):
            if isinstance(v, str):
                for k, x in rep_.items():
                    v = v.replace(k, x)
                return v
            if isinstance(v, list):
                return [fmt(x) for x in v]
            if isinstance(v, dict):
                return {k: fmt(x) for k, x in v.items()}
            return v
        return fmt(o)

    def _org_procedure(ro, hits, regulation, minor, public):
        """그 기관의 내규 관리 규정 조문을 읽어 단계별 절차로 정리한다(naegyu_procedure).
        정리하지 못하면 (사유 코드, 읽은 규정) — 'unreadable'(조문을 못 읽음)·'no_phase'(절차 조문이 없음)."""
        import naegyu_chunks as reg_chunks
        import naegyu_procedure as P

        def rank(t):                                    # 관리 규정 본체 → 그 세칙·지침 → 심의위원회 운영규정
            k = re.sub(r"\s+", "", A._reg_plain(t))
            return (0 if re.search(r"관리(?:규정|규칙)$", k) else 1 if "관리" in k else 2, len(k))
        regs, arts = [], []
        for t in sorted(hits, key=rank)[:3]:
            try:
                reg = A._resolve_reg(t)["reg"]
            except Exception:
                reg = None
            if not reg:
                continue
            title = reg.get("title", t)
            got = [x for x in _articles(reg, 4000) if x["no"] and not x.get("addenda") and not x["boiler"]]
            if not got:
                continue
            regs.append(title)
            arts += [{"reg": title, "label": _art_label(x["no"]), "art_title": x["art_title"],
                      "body": P.body_of(x["text"])} for x in got]
        if not arts:
            return ("unreadable", [])
        res = P.extract(arts)
        if not any(v for k, v in res.items() if k not in ("mentions", "special")):
            return ("no_phase", regs)
        target = None
        if regulation:
            reg = _reg(regulation)
            title = reg.get("title", "")
            kind = next((w for w in ("시행세칙", "세칙", "규칙", "지침", "요령", "기준", "예규", "규정")
                         if re.sub(r"\s+", "", title).endswith(w)), reg.get("category", ""))
            target = (f"고치려는 내규: 「{title}」 [{_meta_line(reg)}] {_link(title)} — 종류 '{kind}'. "
                      f"아래 심의·확정 단계 조문에서 이 종류(또는 이사회 의결 대상)의 내규가 거치는 심의·결재를 확인하세요.")
        hints = {}
        man = A._load_reg_manifest() or []
        # 감사 업무 자체를 정한 규정만(감사규정·감사 운영규정 시행세칙·일상감사 지침) — '감사소명 제도 운영지침' 같은 건 빼고
        audit = sorted({m["title"] for m in man if m.get("title")
                        and re.search(r"(?:^|일상)감사(?:업무|운영|사무|직무)?(?:처리)?(?:규정|규칙|세칙|지침|기준|요령)",
                                      re.sub(r"\s+|^" + re.escape(re.sub(r"\s+", "", ro.get("name", ""))), "", m["title"]))},
                       key=len)[:3]
        if audit:
            hints["일상감사"] = ("일상감사 대상(내규 제·개정이 대상인지, 제외 사유)은 감사 규정에서 정하는 경우가 많습니다 — "
                              + ", ".join(f"「{t}」" for t in audit) + " 에서 search_regulations(\"일상감사 대상 내규 제정\") 로 확인하세요.")
        return P.render(ro["name"], regs, res, link=_link, minor=minor, public=public, target=target, hints=hints)

    def t_procedure(regulation=None, minor=None, public=None, **_):
        ro = _req_org()
        if ro.get("other"):
            # 이 절차표는 기본 기관(org_config.json)의 「내규관리규칙」 것 — 다른 기관에 그대로 주면 틀린 안내가 된다.
            # 그 기관의 내규 관리 규정을 찾아 원문으로 확인하게 한다.
            man = A._load_reg_manifest() or []
            # 규정 자체를 관리하는 규정만(사규관리규정·내규관리규칙·규정관리지침·제규정 운영규정 등) — '경영관리규정'처럼
            # 이름이 '관리규정'으로 끝나기만 한 규정은 고르지 않는다
            rx = re.compile(r"^(?:원규|[가-힣]{0,6}?(?:내규|사규|제규정|규정|규칙))([가-힣·]{0,14})(?:규정|규칙|지침|세칙|요령)$")

            org_key = re.sub(r"\s+", "", ro.get("name", ""))

            def _rules_reg(t):
                k = re.sub(r"^\d+(?:[.\-]\d+)*\.?", "", re.sub(r"\s+", "", A._reg_plain(t)))   # 규정 번호('203. 제규정관리규정'·'내규관리규정(1200)')는 떼고 본다
                if org_key and k.startswith(org_key):        # 이름 앞의 기관명은 떼고 본다('…공사 규제…'가 '사규'로 읽히지 않게)
                    k = k[len(org_key):]
                if re.fullmatch(r"(?:사규|내규|원규|제규정)(?:에관한)?(?:규정|규칙)", k):   # '사규규정'처럼 이름이 곧 규정 관리 규정인 것
                    return True
                m = rx.match(k)
                return bool(m and re.search(r"관리|제정|운영|심의|개폐", m.group(1))) and not re.search(r"기록물|문서|자료", t)
            hits = [m["title"] for m in man if m.get("title") and _rules_reg(m["title"])][:5]
            done = _org_procedure(ro, hits, regulation, minor, public) if hits else ("none", [])
            lost = []                                    # 원본이 스캔본이라 불러오지 못한 규정 관리 규정(한국산업은행 내규관리세칙)
            if not hits:
                try:
                    import naegyu_orgs
                    lost = [f for f in (naegyu_orgs.status(ro.get("id") or naegyu_orgs.selected()).get("failed") or [])
                            if f.get("title") and _rules_reg(f["title"])][:3]
                except Exception:                        # noqa: BLE001 — 안내 덤
                    lost = []
                if lost:
                    done = ("unreadable", [])
            if isinstance(done, str):
                return done
            why, read = done
            reason = {
                "none": "이 기관 공시 내규에서 제·개정 절차를 정한 규정(사규관리규정·내규관리규칙·제규정관리규정 등)을 찾지 못했습니다.",
                "unreadable": "절차를 정한 것으로 보이는 규정은 찾았지만 원문 조문을 읽지 못했습니다(스캔 문서·변환 실패 등).",
                "no_phase": f"{', '.join(f'「{t}」' for t in read)}에서 입안·심의·확정·시행 같은 절차 조문을 찾지 못했습니다.",
            }[why]
            out = [f"⚠ 절차 자동 정리 불가 — {ro['name']}",
                   f"사유: {reason}",
                   "이 기관의 제·개정 절차는 이 도구가 정리해 드릴 수 없습니다. 사용자에게 이 사실을 먼저 알리고, 아래 방법으로 원문을 직접 확인해 답하세요. "
                   "다른 기관(기본 기관)의 절차를 대신 안내하지 마세요 — 기관마다 사전예고·일상감사·심의 절차가 다릅니다."]
            if lost:
                out.append("\n절차를 정한 것으로 보이는 규정(원본 파일에서 글자를 읽지 못함 — 알리오 원본으로 확인):")
                out += [f"- 「{f['title']}」 {f.get('url') or ''} ({f.get('error') or '읽기 실패'})".rstrip() for f in lost]
            elif hits:
                out.append("\n이 기관 내규 중 절차를 정한 것으로 보이는 규정:")
                out += [f"- 「{t}」 {_link(t)}" for t in hits]
                out.append("\nget_regulation_outline 으로 목차를 보고 get_article 로 입안·의견수렴·심의·공포 조문을 읽어 단계·기간·담당을 정리하세요.")
            else:
                out.append("\nlist_regulations(keyword='관리' 또는 '규정') 로 내규 관리 규정을 찾아 get_regulation_outline·get_article 로 읽으세요.")
            return "\n".join(out)
        o = _org()
        pr = o.get("procedure") or {}
        rules = o.get("rules_name", "내규관리규칙")
        sp = pr.get("special") or {}
        ans, head, why = {}, [], ""
        if isinstance(minor, bool):
            ans["minor"] = "y" if minor else "n"
        if isinstance(public, bool):
            ans["public"] = "y" if public else "n"
        if regulation:
            reg = _reg(regulation)
            title, cat = reg.get("title", ""), reg.get("category", "")
            key = re.sub(r"\s+", "", title)
            upper = [g for g in (sp.get("upper") or {}).get("groups") or [] if key in {re.sub(r"\s+", "", x) for x in g.get("regs") or []}]
            dele = [r for r in (sp.get("delegate") or {}).get("rows") or [] if key in {re.sub(r"\s+", "", x) for x in (r[1] if len(r) > 1 else [])}]
            head.append(f"「{title}」 [{_meta_line(reg)}] {_link(title)}")
            if upper:
                ans["level"] = "reg"
                why = (f"심의 방식: **상급위원회 심의** — {(sp.get('upper') or {}).get('d', '')} "
                       f"({upper[0].get('t', '')}{', ' + upper[0]['ref'] if upper[0].get('ref') else ''}; 「{rules}」 {(sp.get('upper') or {}).get('ref', '')})")
            elif dele:
                ans["level"] = "rule"
                why = (f"심의 방식: **{dele[0][0]} 심의로 {o.get('reg_word', '내규')}심의를 대신**할 수 있습니다 "
                       f"(「{rules}」 {(sp.get('delegate') or {}).get('ref', '')}). 아래 ‘{o.get('reg_word', '내규')}심의위원회 심의 요청’ 단계가 이 위원회 심의가 됩니다.")
            elif cat == "예규":
                ans["level"] = "ye"
                why = f"심의 방식: **{o.get('head', '기관장')} 결재**(예규)."
            elif cat in ("규칙", "세칙", "지침", "요령", "기준"):
                ans["level"] = "rule"
                why = f"심의 방식: **{o.get('reg_word', '내규')}심의위원회 심의**({cat})."
            else:
                why = (f"심의 방식: {cat or '분류 미상'} — 이사회 의결 대상(「이사회 운영규정」 제9조제1항제6호)이면 상급위원회 심의, "
                       f"아니면 {o.get('reg_word', '내규')}심의위원회 심의입니다. 확인하세요.")
            head.append(why)
        Q = {q["k"]: q for q in pr.get("questions") or []}

        def lab(k, v):
            q = Q.get(k) or {}
            opt = dict(q.get("opts") or [["y", "예"], ["n", "아니오"]])
            return f"{q.get('s') or k}: {opt.get(v, v)}"

        def vm(v, x):
            return x in v if isinstance(v, list) else x == v
        chosen = {}                                           # 단계 id → [(단계, 남은 조건)] — 같은 단계의 대안 경로
        for st in pr.get("steps") or []:
            W, Uu = (st.get("when") or {}).items(), (st.get("unless") or {}).items()
            if any(k in ans and not vm(v, ans[k]) for k, v in W) or any(k in ans and vm(v, ans[k]) for k, v in Uu):
                continue                                      # 답에 따라 해당 없음
            cond = [lab(k, v if not isinstance(v, list) else v[0]) for k, v in W if k not in ans]
            for k, v in Uu:                                   # 제외 조건은 반대로 적는다: 경미한 변경: 아니오 / 내규 단계: 규정(이사회 의결) 외
                if k in ans:
                    continue
                vv = v if isinstance(v, list) else [v]
                yn = {o_[0] for o_ in (Q.get(k) or {}).get("opts") or [["y", ""], ["n", ""]]} == {"y", "n"}
                cond.append(lab(k, "n" if vv == ["y"] else "y") if yn else
                            f"{(Q.get(k) or {}).get('s') or k}: " + "·".join(lab(k, x).split(": ", 1)[1] for x in vv) + " 외")
            chosen.setdefault(st.get("id"), []).append((st, cond))
        for k, vs in chosen.items():                          # 조건 없이 정해진 경로가 있으면 그 하나만
            sure = [x for x in vs if not x[1]]
            if sure:
                chosen[k] = sure[:1]
        phases = pr.get("phases") or []
        out = head + [f"## {o.get('reg_word', '내규')} 제·개정 절차 — 「{rules}」 기준"]
        if not ans:
            out.append("(regulation·minor·public 을 주면 해당 단계만 고릅니다. 지금은 가능한 단계를 모두 보입니다 — ‘해당 시’는 조건이 맞을 때만.)")
        n = 0
        def line(st, cond):
            days = st.get("days")
            dd = ""
            if str(days or "0") not in ("0", "") and not re.search(r"\d+일", st.get("t", "")):
                dd = f" · {st.get('days_note') or (str(days) + '일 이상')}"
            ref = st.get("ref", "")
            ref = ref if ref.startswith("「") else (f"「{rules}」 {ref}" if ref else "")
            return (f"**{st.get('t')}**{' (선택)' if st.get('optional') else ''}{' (해당 시: ' + ', '.join(cond) + ')' if cond else ''}"
                    f" — {st.get('who', '')}{dd}" + (f" [{ref}]" if ref else ""))
        for ph in phases:
            groups = [vs for vs in chosen.values() if vs[0][0].get("phase") == ph.get("id")]
            if not groups:
                continue
            out.append(f"\n### {ph.get('t')}" + (f" — {ph.get('d')}" if ph.get("d") else "") + (" (단계를 같은 기간에 진행할 수 있음)" if ph.get("parallel") else ""))
            for vs in groups:
                n += 1
                if len(vs) == 1:
                    st, cond = vs[0]
                    out.append(f"{n}. " + line(st, cond))
                    if st.get("d"):
                        out.append(f"   {st['d']}")
                else:                                         # 아직 답하지 않은 조건에 따라 갈리는 단계
                    out.append(f"{n}. 다음 중 하나:")
                    for st, cond in vs:
                        out.append("   - " + line(st, cond))
        if sp:
            ups = (sp.get("upper") or {}).get("groups") or []
            if ups and not regulation:
                out.append(f"\n### {o.get('reg_word', '내규')}심의 특례(「{rules}」 {sp.get('ref', '')})")
                for g in ups:
                    regs = ", ".join(f"「{x}」" for x in g.get("regs") or [])
                    out.append(f"- 상급위원회 심의 — {g.get('t')}: {regs or g.get('d', '')}{' 등 ' + g['more'] if g.get('more') else ''}")
                for r in (sp.get("delegate") or {}).get("rows") or []:
                    out.append(f"- {r[0]} 심의로 대신: " + ", ".join(f"「{x}」" for x in r[1]) + (" " + r[2] if len(r) > 2 else ""))
            for x in sp.get("notes") or []:
                out.append(f"- 유의: {x.get('t')}" + (f" (「{rules}」 {x['ref']})" if x.get("ref") else ""))
        return "\n".join(out)

    def t_find_org(query, **_):
        import naegyu_orgs
        q = re.sub(r"\s+", " ", str(query or "")).strip()[:40]
        if not q:
            raise ToolError("기관명을 입력하세요(예: 한국마사회).")
        try:
            hits = naegyu_orgs.search_orgs(q, 15)
        except Exception as e:                        # noqa: BLE001 — 알리오 연결 오류
            raise ToolError(f"알리오 기관 목록을 받지 못했습니다({type(e).__name__}). 잠시 뒤 다시 시도하세요.") from e
        if not hits:
            raise ToolError(f"알리오 공시 기관에서 '{_short(q, 40)}'{_josa(q, '을', '를')} 찾지 못했습니다. 이름 일부만 넣어 보세요(예: 마사회).")
        lines = [f"알리오 공시 기관 {len(hits)}곳 — 다른 도구의 agency 에 기관명이나 기관코드를 넣으세요."]
        for h in hits:
            bits = " · ".join(x for x in (h.get("type", ""), h.get("dept", "")) if x)
            lines.append(f"- {h['name']} (기관코드 {h['id']})" + (f" — {bits}" if bits else ""))
        return "\n".join(lines)

    HANDLERS = {
        "find_org": t_find_org,
        "search_regulations": t_search_regulations, "get_article": t_get_article, "get_annex": t_get_annex,
        "get_form": t_get_form, "find_forms": t_find_forms,
        "get_regulation_outline": t_outline, "get_regulation": t_get_regulation, "list_regulations": t_list,
        "search": t_search, "fetch": t_fetch, "get_procedure": t_procedure,
    }

    # 흔히 바꿔 부르는 인자 이름 — 모르는 이름이라고 버리면 엉뚱한 결과(전체 목록)가 맞는 답처럼 돌아간다
    _ARG_ALIAS = {"number": ("annex", "form", "no", "num", "annex_no", "form_no"), "keyword": ("query", "q"), "query": ("q", "question", "keyword"),
                  "regulation": ("title", "reg", "regulation_name"), "article": ("no", "number", "article_no")}

    def _alias_args(name: str, args: dict) -> dict:
        props = next((t["inputSchema"].get("properties") or {} for t in TOOLS if t["name"] == name), {})
        out = dict(args)
        for want, alts in _ARG_ALIAS.items():
            if want in props and out.get(want) in (None, ""):
                hit = next((a for a in alts if a not in props and out.get(a) not in (None, "")), None)
                if hit:
                    out[want] = out.pop(hit)
        return out

    def _agency_note() -> str:
        """agency 로 다른 기관을 정한 호출이면 결과 첫 줄에 어느 기관 내규인지 밝힌다."""
        from flask import g
        if not g.get("_mcp_org_arg"):
            return ""
        o = _req_org()
        oid = g.get("_mcp_org") or ""
        return f"※ {o['name']}({oid}) 내규입니다." if o.get("name") and oid else ""

    # ── JSON-RPC ──────────────────────────────────────────────────────────
    def _err(mid, code, msg):
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": msg}}

    def _handle(msg):
        """메시지 하나 → 응답(dict) 또는 None(알림·응답이면 답하지 않음)."""
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return _err(None, -32600, "Invalid Request")
        if "id" in msg and not (msg["id"] is None or isinstance(msg["id"], str)
                                or (isinstance(msg["id"], int) and not isinstance(msg["id"], bool))):
            return _err(None, -32600, "Invalid Request: id 는 문자열·정수·null 이어야 합니다.")
        if "method" not in msg:
            if "result" in msg or "error" in msg:    # 클라이언트가 보낸 응답 — 받기만
                return None
            return _err(msg.get("id"), -32600, "Invalid Request: method 가 없습니다.")
        if not isinstance(msg.get("method"), str):
            return _err(msg.get("id"), -32600, "Invalid Request: method 는 문자열이어야 합니다.")
        method, mid = msg.get("method"), msg.get("id")
        is_note = "id" not in msg
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        if is_note:
            return None                              # notifications/initialized 등
        if method == "initialize":
            want = str(params.get("protocolVersion") or "")
            ver = want if want in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "protocolVersion": ver,
                "capabilities": {"tools": {"listChanged": False}, "prompts": {"listChanged": False}},
                "serverInfo": {"name": _cur()["name"], "title": _cur()["title"], "version": SERVER_VERSION},
                "instructions": _cur()["instructions"]}}
        if method == "ping":
            return {"jsonrpc": "2.0", "id": mid, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": mid, "result": {"tools": _cur()["tools"]}}
        if method == "tools/call":
            name = params.get("name")
            args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
            if not isinstance(name, str):              # 배열·객체 이름 — 500 이 아니라 Invalid params
                return _err(mid, -32602, "Invalid params: name 은 도구 이름(문자열)이어야 합니다.")
            if name not in _TOOL_NAMES:
                return _err(mid, -32602, f"Unknown tool: {name[:80]}")
            tok = _NOTES.set([])
            try:
                if name != "find_org" and _agency_note():
                    _note(_agency_note())
                args = _alias_args(name, args)
                text = HANDLERS[name](**{k: v for k, v in args.items() if isinstance(k, str) and k != "agency"})
                notes = _NOTES.get() or []
                if notes and name not in _JSON_TOOLS:    # '※ …으로 찾았습니다' 같은 알림은 결과 첫 줄에
                    text = "\n".join(notes) + "\n" + text
                return {"jsonrpc": "2.0", "id": mid,
                        "result": {"content": [{"type": "text", "text": text}], "isError": False}}
            except ToolError as e:
                notes = _NOTES.get() or []
                msg = "\n".join(notes + [str(e)]) if name not in _JSON_TOOLS else str(e)
                return {"jsonrpc": "2.0", "id": mid,
                        "result": {"content": [{"type": "text", "text": msg}], "isError": True}}
            except TypeError as e:                   # 필수 인자 빠짐·형식이 다른 값(숫자 자리에 글 등) — 내부 함수 이름은 알리지 않는다
                miss = re.findall(r"'(\w+)'", str(e)) if "missing" in str(e) else []
                hint = f" 빠진 인자: {', '.join(miss)}." if miss else " 인자 이름과 형식(글·숫자)을 확인하세요."
                return {"jsonrpc": "2.0", "id": mid,
                        "result": {"content": [{"type": "text", "text": "인자가 올바르지 않습니다." + hint}], "isError": True}}
            except Exception as e:
                print(f"[mcp] {name} 실패: {e}")
                return {"jsonrpc": "2.0", "id": mid,
                        "result": {"content": [{"type": "text", "text": "도구 실행 중 오류가 났습니다. 잠시 후 다시 시도하세요."}],
                                   "isError": True}}
            finally:
                _NOTES.reset(tok)
        if method in ("resources/list", "resources/templates/list"):
            return {"jsonrpc": "2.0", "id": mid, "result": {"resources" if method == "resources/list" else "resourceTemplates": []}}
        if method == "prompts/list":
            return {"jsonrpc": "2.0", "id": mid, "result": {"prompts": _cur()["prompts"]}}
        if method == "prompts/get":
            name = params.get("name")
            if not isinstance(name, str):
                return _err(mid, -32602, "Invalid params: name 은 프롬프트 이름(문자열)이어야 합니다.")
            if name not in _PROMPT_NAMES:
                return _err(mid, -32602, f"Unknown prompt: {name[:80]}")
            args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
            need = [x["name"] for x in next(p for p in PROMPTS if p["name"] == name)["arguments"] if x.get("required")]
            if any(not str(args.get(k) or "").strip() for k in need):
                return _err(mid, -32602, f"필수 인자가 없습니다: {', '.join(need)}")
            title = next(p["title"] for p in PROMPTS if p["name"] == name)
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "description": title,
                "messages": [{"role": "user", "content": {"type": "text", "text": _prompt_text(name, args, _cur()["rules"])}}]}}
        return _err(mid, -32601, f"Method not found: {method}")

    def _handle_safe(msg):
        """메시지 하나의 뜻밖의 오류는 그 메시지만 -32603 으로 — 묶음의 다른 응답(ping 등)은 그대로 돌려준다."""
        try:
            return _handle(msg)
        except Exception as e:
            print(f"[mcp] 메시지 처리 실패: {type(e).__name__}: {e}")
            mid = msg.get("id") if isinstance(msg, dict) else None
            if isinstance(msg, dict) and "id" not in msg:
                return None                          # 알림은 답하지 않는다
            return _err(mid, -32603, "Internal error")

    def _authorized() -> bool:
        tok = (os.environ.get("MCP_TOKEN") or "").strip()
        if not tok:
            return True
        got = request.headers.get("Authorization", "")
        got = got[7:].strip() if got.lower().startswith("bearer ") else ""
        got = got or (request.headers.get("X-MCP-Token") or "").strip() or (request.args.get("token") or "").strip()
        # bytes 로 비교 — str 비교는 비ASCII 토큰에서 TypeError(500)가 난다
        return bool(got) and hmac.compare_digest(got.encode("utf-8"), tok.encode("utf-8"))

    def _cors(resp):
        resp.headers["Access-Control-Allow-Origin"] = "*"      # 공개 자료·쿠키 없음 — 브라우저형 MCP 도구(Inspector 등) 허용
        resp.headers["Access-Control-Allow-Methods"] = "POST, GET, OPTIONS"
        resp.headers["Access-Control-Allow-Headers"] = ("Content-Type, Authorization, Accept, Mcp-Session-Id, "
                                                        "Mcp-Protocol-Version, Last-Event-ID, X-MCP-Token")
        resp.headers["Access-Control-Expose-Headers"] = "Mcp-Session-Id"
        resp.headers["Cache-Control"] = "no-store"
        return resp

    def _per_min() -> int:
        try:
            return max(10, int(os.environ.get("MCP_PER_MIN") or 120))
        except ValueError:
            return 120

    _MAX_BODY = 1024 * 1024

    def _no_constant(c):
        raise ValueError(f"JSON 이 아닌 값: {c}")

    def mcp_endpoint():
        if request.method == "OPTIONS":
            return _cors(Response(status=204))
        if request.method == "GET":                   # 서버→클라이언트 SSE 스트림은 두지 않는다(무상태)
            acc = (request.headers.get("Accept") or "").lower()
            if "text/html" in acc and "text/event-stream" not in acc:
                # 사람이 브라우저로 연 경우 — 내규똑똑 화면의 'AI에서 쓰기' 안내를 바로 연다
                r = Response(status=302)
                r.headers["Location"] = "/?guide=mcp"
                return r
            r = jsonify({"name": _cur()["name"], "transport": "streamable-http",
                         "message": "MCP 클라이언트(AI)에서 이 주소를 POST 로 씁니다. 연결 방법은 내규똑똑 화면의 'AI에서 쓰기'를 보세요."})
            r.status_code = 405
            r.headers["Allow"] = "POST, OPTIONS"
            return _cors(r)
        # 호출 상한을 토큰 확인보다 먼저 — 틀린 토큰 요청도 세어 MCP_TOKEN 무차별 대입을 늦춘다
        if A._stats_limited("mcp", _per_min()):
            r = jsonify(_err(None, -32000, "요청이 너무 많습니다. 잠시 후 다시 시도하세요."))
            r.status_code = 429
            return _cors(r)
        if not _authorized():
            r = jsonify(_err(None, -32001, "접근 토큰이 필요합니다(MCP_TOKEN)."))
            r.status_code = 401
            r.headers["WWW-Authenticate"] = f'Bearer realm="{SERVER_NAME}"'
            return _cors(r)
        if (request.content_length or 0) > _MAX_BODY:  # 업로드용 상한(45MB)이 아니라 MCP 메시지 크기로
            r = jsonify(_err(None, -32600, "요청이 너무 큽니다(1MB 이하)."))
            r.status_code = 413
            return _cors(r)
        raw = request.get_data(cache=False, as_text=True) or ""
        if len(raw) > _MAX_BODY:
            r = jsonify(_err(None, -32600, "요청이 너무 큽니다(1MB 이하)."))
            r.status_code = 413
            return _cors(r)
        try:
            data = json.loads(raw, parse_constant=_no_constant)      # NaN·Infinity 는 JSON 이 아니다
        except (ValueError, RecursionError):          # 깨진 JSON·아주 깊은 중첩
            r = jsonify(_err(None, -32700, "Parse error"))
            r.status_code = 400
            return _cors(r)
        if isinstance(data, list):                    # 묶음 요청(2025-03-26)
            if not data or len(data) > 20:
                r = jsonify(_err(None, -32600, "Invalid Request"))
                r.status_code = 400
                return _cors(r)
            # 호출 상한은 HTTP 요청이 아니라 도구 호출 수로 — 묶음 하나에 tools/call 20개를 담아 상한을 20배로 넘지 못하게
            calls = sum(1 for m in data if isinstance(m, dict) and m.get("method") == "tools/call")
            if any(A._stats_limited("mcp", _per_min()) for _ in range(max(0, calls - 1))):
                r = jsonify(_err(None, -32000, "요청이 너무 많습니다. 잠시 후 다시 시도하세요."))
                r.status_code = 429
                return _cors(r)
            out = [x for x in (_handle_safe(m) for m in data) if x is not None]
        else:
            out = _handle_safe(data)
        if not out:                                   # 알림·응답만 왔음
            return _cors(Response(status=202))
        body = json.dumps(out, ensure_ascii=False)
        try:
            body.encode("utf-8")
        except UnicodeEncodeError:                    # 짝 없는 서로게이트(\ud800 등)가 되돌아온 경우 — 500 대신 \u 꼴로
            body = json.dumps(out)
        return _cors(Response(body, status=200, mimetype="application/json"))

    @app.route("/api/mcp/info")
    def mcp_info():
        """화면의 'AI에서 쓰기' 안내용 — 주소 경로와 토큰 필요 여부(토큰 값은 주지 않는다)."""
        return jsonify({"path": "/mcp", "name": SERVER_NAME, "version": SERVER_VERSION,
                        "token_required": bool((os.environ.get("MCP_TOKEN") or "").strip()),
                        "tools": [t["name"] for t in TOOLS]})

    app.add_url_rule(INTERNAL_PATH, "mcp_endpoint_internal", mcp_endpoint, methods=["GET", "POST", "OPTIONS"], strict_slashes=False)
    app.extensions["koat_mcp_tools"] = HANDLERS          # 시험용
