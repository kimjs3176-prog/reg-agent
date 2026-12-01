"""저장소 내규의 저장 색인(regulations.derived.json.gz)을 만든다 — 배포본에 실어 새 서버의 첫 검색을 빠르게.

새 서버(콜드 스타트)는 첫 검색 때 별표·별지 목록(원본 HTML 파싱)·조문 색인·낱말 사전을 다시 만들어
수 초가 걸렸다. 이 파일이 있고 지문(파서 소스·목록·규정 파일 내용)이 맞으면 그대로 불러 쓴다.
규정(regulations/·regulations_manifest.json)이나 naegyu_chunks.py·reg_attach.py 를 바꾸면 다시 실행한다
(낡은 파일은 지문이 달라 쓰이지 않을 뿐 — 서버가 그 자리에서 만든다).

사용법:
    python scripts/build_derived.py                     # 저장소 내규
    python scripts/build_derived.py <기관 폴더>/regulations
"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    import naegyu_server as N
    reg_dir = os.path.abspath(argv[0]) if argv else N.REG_DIR
    t = time.time()
    path = N.build_and_save_derived(reg_dir)
    if not path:
        print(f"저장 색인을 쓰지 못했습니다: {N.derived_path(reg_dir)}", file=sys.stderr)
        return 1
    print(f"{path} ({os.path.getsize(path) / 1e6:.2f}MB, {time.time() - t:.1f}초)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
