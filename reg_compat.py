"""내규 원본 파일 형식의 호환성 판정 — 형식(HWPX·DOCX·HWP·PDF·HTML·텍스트)과 뽑아낸 본문 상태로
‘높음·보통·낮음’을 매기고, 왜 그런지와 어떻게 하면 되는지를 함께 돌려준다.

업로드 결과, 에이전트의 내규 목록·개정 화면, 운영 문서가 모두 이 판정 하나를 쓴다(안내 문구가 곳곳에서 달라지지 않게).
원본을 고치려 들지 않는다 — 무엇이 되고 안 되는지 알리고, 사용자가 할 수 있는 조치(다시 저장·글자 인식)를 안내한다.
"""
from __future__ import annotations

import os
import re

LABEL = {"high": "호환 높음", "mid": "호환 보통", "low": "호환 낮음"}
FORMAT = {".hwpx": "HWPX", ".docx": "DOCX", ".hwp": "HWP(구버전)", ".pdf": "PDF", ".html": "HTML", ".htm": "HTML",
          ".txt": "텍스트", ".md": "텍스트", ".zip": "압축 파일(ZIP)"}
_STRUCTURED = (".hwpx", ".docx")                     # 문단·표 구조가 그대로 남는 형식
_ART = re.compile(r"(?m)^\s*제\s*\d+\s*조")

FIX_HWPX = "한/글에서 원본을 열어 ‘파일 → 다른 이름으로 저장 → HWPX’로 저장해 다시 올리세요."
FIX_OCR = "원본 한글 파일이 없으면 스캔본에 글자 인식(OCR)을 해 글자가 선택되는 PDF로 만든 뒤 다시 올리세요."
FIX_CHECK = "그대로 쓸 때는 개정문·신구조문대비표를 원본과 한 번 대조하세요."
FIX_ALIO = "알리오 공시 원본을 그대로 불러온 것이라 다시 올릴 수 없습니다. 표·별표와 개정 결과는 원문 화면의 원본 파일로 확인하세요."
FIX_NUM = "조 번호를 자동 번호(1조, 2조…)로 넣은 문서라면 번호를 글자(“제1조”)로 바꿔 저장해 다시 올리세요."


def entry_ext(m: dict) -> str:
    """목록 항목에서 ‘본문을 뽑은 파일’의 확장자를 찾는다(기관 반영분 orig_ext · 업로드분 original).
    기본 탑재분(src 만 있음)은 변환기로 HWPX 구조까지 살려 넣은 것이라 HWP 여도 HWPX 로 본다."""
    m = m or {}
    e = str(m.get("orig_ext") or "").lower()
    if e in FORMAT:
        return e
    e = os.path.splitext(str(m.get("original") or ""))[1].lower()
    if e in FORMAT:
        return e
    e = os.path.splitext(str(m.get("src") or ""))[1].lower()
    return ".hwpx" if e == ".hwp" else e if e in FORMAT else ""


def _src_problem(text: str) -> str:
    try:
        import alio
        return alio.src_warn(text)
    except Exception:                                    # 판정이 화면을 막지 않게
        return ""


def assess(ext: str, text: str, failed: bool = False, source: str = "") -> dict:
    """→ {grade, label, ext, format, why:[…], fix:[…], can:{view, search, amend}}
    grade: high=조문·표 구조까지 온전 / mid=쓸 수 있지만 원본 대조 필요 / low=본문을 못 읽었거나 조문으로 못 나눔.
    source="alio" 면 알리오 공시본 — 사용자가 다시 올릴 수 없으므로 조치는 ‘원본 파일로 확인’ 하나로 바꾼다."""
    ext = (ext or "").lower()
    t = (text or "").strip()
    fmt = FORMAT.get(ext, "알 수 없는 형식")
    why, fix = [], []
    can = {"view": True, "search": bool(t), "amend": False}
    if failed or not t:
        grade = "low"
        if ext == ".pdf":
            why.append("PDF에 글자 층이 없어 본문을 읽지 못했습니다(스캔본·이미지 PDF).")
            fix += [FIX_HWPX, FIX_OCR]
        elif ext == ".hwp":
            why.append("구버전 HWP의 본문을 읽지 못했습니다(암호가 걸렸거나 배포용 문서, 아주 오래된 HWP).")
            fix += [FIX_HWPX, "배포용(읽기 전용) 문서는 편집할 수 있는 원본에서 다시 저장해야 합니다."]
        else:
            why.append("원본에서 본문을 읽지 못했습니다(빈 문서·손상된 파일).")
            fix.append(FIX_HWPX)
        why.append("원본 열기·내려받기만 되고, 검색·조문 보기·개정은 되지 않습니다.")
    else:
        prob = _src_problem(t)
        arts = len(_ART.findall(t))
        if prob:
            grade = "low"
            why.append(prob)
            fix.append(FIX_HWPX)
            if ext == ".pdf":
                fix.append("PDF로만 있다면 한/글·워드에서 다시 ‘PDF로 저장’(인쇄 방식이 아닌 저장)해 올리면 글자 순서가 바로잡히는 경우가 많습니다.")
        elif not arts:
            # 헌장·선언문처럼 처음부터 조 체계가 아닌 문서도 있다 — 구조 형식이면 ‘보통’, 아니면 조문을 못 나눈 것으로 본다
            grade = "mid" if ext in _STRUCTURED else "low"
            why.append("본문에서 “제N조”로 시작하는 조문을 찾지 못해 조문 단위로 나누지 못했습니다.")
            why.append("전문 보기·검색은 되지만 조문 보기·개정·점검에는 쓰이지 않습니다.")
            fix.append(FIX_NUM)
            if ext not in _STRUCTURED:
                fix.append(FIX_HWPX)
        elif ext in _STRUCTURED:
            grade = "high"
            can["amend"] = True
        else:
            grade = "mid"
            can["amend"] = True
            if ext == ".pdf":
                why.append("PDF의 글자 층에서 본문을 뽑았습니다. 줄바꿈·표·쪽머리가 섞여 조문이 어긋날 수 있습니다.")
            elif ext == ".hwp":
                why.append("구버전 HWP에서 본문과 표를 뽑았습니다. 각주·그림·글상자의 배치가 원본과 다를 수 있습니다.")
            elif ext in (".html", ".htm"):
                why.append("HTML은 작성 방식에 따라 표·번호 서식이 일부 빠질 수 있습니다.")
            elif ext in (".txt", ".md"):
                why.append("텍스트 파일에는 표·별표 서식이 없어 별표·서식은 글자로만 보입니다.")
            elif ext == ".zip":
                why.append("압축 파일에서 본문 문서 하나를 골라 읽었습니다. 함께 든 별표·서식 파일은 원본에서 확인하세요.")
            else:
                why.append("원본 형식을 알 수 없어 본문 글자만 사용합니다.")
            fix += [FIX_HWPX, FIX_CHECK]
    if source == "alio" and fix:
        fix = [FIX_ALIO]
    return {"grade": grade, "label": LABEL[grade], "ext": ext, "format": fmt, "why": why, "fix": fix, "can": can}


def summarize(rows: list) -> dict:
    n = {"high": 0, "mid": 0, "low": 0}
    for r in rows:
        n[r["grade"]] = n.get(r["grade"], 0) + 1
    return n
