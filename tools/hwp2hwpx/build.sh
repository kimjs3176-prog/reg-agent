#!/usr/bin/env bash
# HWP → HWPX 변환기 빌드 — neolord0/hwp2hwpx 를 검증한 커밋에 고정해 받아(공급망 보호) 빌드한다.
# 결과: $HWP2HWPX_HOME(기본 tools/hwp2hwpx/build)/classpath.txt 와 lib/·classes/
# 필요: git, Java 8 이상(JDK), Maven.  사용: bash tools/hwp2hwpx/build.sh
set -euo pipefail
REPO="https://github.com/neolord0/hwp2hwpx.git"
REF="62d95b980a4e3a6766877dd3fb6f7f45f4afcf3d"   # 2026-10-26 'PR#18 반영' (Apache-2.0)
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="$(mkdir -p "${HWP2HWPX_HOME:-$HERE/build}" && cd "${HWP2HWPX_HOME:-$HERE/build}" && pwd)"
if [ -f "$OUT/classpath.txt" ] && [ "$(cat "$OUT/ref.txt" 2>/dev/null)" = "$REF" ]; then
  echo "[hwp2hwpx] 이미 빌드됨: $OUT"; exit 0
fi
SRC="$(mktemp -d)/hwp2hwpx"
git clone -q "$REPO" "$SRC"
git -C "$SRC" checkout -q "$REF"
rm -rf "$OUT/lib" "$OUT/classes"; mkdir -p "$OUT/lib" "$OUT/classes"
# 원본 pom 은 Java 7 대상 — 요즘 JDK 가 지원하는 8 로 올려 빌드한다.
# 원본 시험 코드는 파일 이름이 한글이라 문자 설정에 따라 컴파일이 깨지므로 시험 컴파일까지 건너뛴다.
export LC_ALL=C.UTF-8 LANG=C.UTF-8
mvn -q -B -f "$SRC/pom.xml" -Dmaven.test.skip=true -Dmaven.compiler.source=8 -Dmaven.compiler.target=8 \
    package dependency:copy-dependencies -DincludeScope=runtime -DoutputDirectory="$OUT/lib"
cp "$SRC"/target/hwp2hwpx-*.jar "$OUT/lib/"
javac -encoding UTF-8 -d "$OUT/classes" -cp "$OUT/lib/*" "$HERE/Hwp2HwpxCli.java"
echo "$OUT/classes:$OUT/lib/*" > "$OUT/classpath.txt"
echo "$REF" > "$OUT/ref.txt"
echo "[hwp2hwpx] 빌드 완료: $OUT"
