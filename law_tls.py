"""법제처(law.go.kr) TLS 검증 묶음 — 법제처는 중간 인증서(GlobalSign RSA OV SSL CA 2018)를 보내지 않아 기본 검증이 실패한다.
검증을 끄지 않고 certifi(와 사내 인증서 환경변수)에 그 중간 인증서를 더한 묶음으로 검증한다. api_server·naegyu_server 가 함께 쓴다."""
import os

LAW_INTERMEDIATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "certs", "law_go_kr_intermediate.pem")


def law_ca_bundle():
    """certifi(또는 REQUESTS_CA_BUNDLE·CURL_CA_BUNDLE·SSL_CERT_FILE — 사내망 TLS 검사 인증서) + 법제처 중간 인증서
    → 묶음 파일 경로. 내용 해시로 이름을 지어 다시 불러도 같은 파일을 쓴다. 쓸 수 없는 파일 시스템이면 certifi 로 물러선다."""
    import certifi
    import hashlib
    import sys
    import tempfile
    srcs = [certifi.where()] + [os.environ[k] for k in ("REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "SSL_CERT_FILE")
                                 if os.environ.get(k) and os.path.isfile(os.environ[k])] + [LAW_INTERMEDIATE]
    parts = []
    for f in dict.fromkeys(srcs):
        with open(f, encoding="utf-8", errors="ignore") as fh:
            parts.append(fh.read().strip())
    data = "\n".join(parts) + "\n"
    path = os.path.join(tempfile.gettempdir(),        # 서버리스(Vercel)도 /tmp 는 쓸 수 있다
                        "law_ca_" + hashlib.sha256(data.encode("utf-8")).hexdigest()[:16] + ".pem")
    try:
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                if fh.read() == data:
                    return path
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(data)
        os.replace(tmp, path)
        return path
    except OSError as e:                              # 읽기 전용 파일 시스템 — 앱 전체를 죽이지 않는다
        print(f"[warn] 법제처 인증서 묶음을 쓸 수 없어 certifi 로 검증합니다: {type(e).__name__}", file=sys.stderr)
        return certifi.where()
