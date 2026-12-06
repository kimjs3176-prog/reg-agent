"""Cloudflare R2(S3 호환) 저장소 — 기관 내규 묶음(pack)·검색 색인(derived) 같은 큰 값을 둔다.

KV(Upstash)는 값 하나 1MB·전체 256MB(무료)라 큰 묶음을 900KB 조각으로 나눠 두다가 가득 찼다(2026-12-05).
R2 는 객체 하나에 통째로(무료 10GB, 내려받기 요금 없음) 두고, KV 에는 어디 있는지(목차)만 둔다.

환경 변수(넷 다 있어야 켜진다 — 없으면 예전처럼 KV 조각):
  R2_ACCOUNT_ID         Cloudflare 계정 ID
  R2_ACCESS_KEY_ID      R2 API 토큰의 Access Key ID
  R2_SECRET_ACCESS_KEY  R2 API 토큰의 Secret Access Key
  R2_BUCKET             버킷 이름
서명은 AWS SigV4(region auto, service s3) — boto3 없이 requests 로.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import hmac
import os
import re
import urllib.parse
import xml.etree.ElementTree as ET

import requests

TIMEOUT = 20
MAX_OBJ = 64 * 1024 * 1024               # 이보다 큰 값은 두지 않는다(받는 쪽 메모리)
_NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"


def _cfg() -> dict | None:
    c = {k: (os.environ.get(k) or "").strip() for k in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET")}
    if not all(c.values()) or not re.fullmatch(r"[0-9a-f]{32}", c["R2_ACCOUNT_ID"]) \
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", c["R2_BUCKET"]):
        return None
    return c


def on() -> bool:
    return _cfg() is not None


def _sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _request(method: str, key: str = "", body: bytes = b"", query: dict | None = None) -> requests.Response:
    c = _cfg()
    if c is None:
        raise RuntimeError("R2 설정이 없습니다.")
    host = f"{c['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com"
    path = "/" + c["R2_BUCKET"] + ("/" + urllib.parse.quote(key, safe="/-_.~") if key else "")
    q = sorted((query or {}).items())
    qs = "&".join(f"{urllib.parse.quote(str(k), safe='-_.~')}={urllib.parse.quote(str(v), safe='-_.~')}" for k, v in q)
    now = _dt.datetime.now(_dt.timezone.utc)
    amz, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    payload = hashlib.sha256(body).hexdigest()
    headers = {"host": host, "x-amz-content-sha256": payload, "x-amz-date": amz}
    signed = ";".join(sorted(headers))
    canon = "\n".join([method, path, qs, "".join(f"{k}:{headers[k]}\n" for k in sorted(headers)), signed, payload])
    scope = f"{day}/auto/s3/aws4_request"
    sts = "\n".join(["AWS4-HMAC-SHA256", amz, scope, hashlib.sha256(canon.encode("utf-8")).hexdigest()])
    k = _sign(_sign(_sign(_sign(("AWS4" + c["R2_SECRET_ACCESS_KEY"]).encode("utf-8"), day), "auto"), "s3"), "aws4_request")
    sig = hmac.new(k, sts.encode("utf-8"), hashlib.sha256).hexdigest()
    headers["Authorization"] = f"AWS4-HMAC-SHA256 Credential={c['R2_ACCESS_KEY_ID']}/{scope}, SignedHeaders={signed}, Signature={sig}"
    del headers["host"]
    url = f"https://{host}{path}" + (f"?{qs}" if qs else "")
    return requests.request(method, url, data=body or None, headers=headers, timeout=TIMEOUT)


def put(key: str, raw: bytes) -> bool:
    if len(raw) > MAX_OBJ:
        return False
    r = _request("PUT", key, raw)
    if r.status_code >= 300:
        raise RuntimeError(f"R2 쓰기 실패(HTTP {r.status_code})")
    return True


def get(key: str) -> bytes | None:
    r = _request("GET", key)
    if r.status_code == 404:
        return None
    if r.status_code >= 300:
        raise RuntimeError(f"R2 읽기 실패(HTTP {r.status_code})")
    return r.content


def delete(key: str) -> None:
    r = _request("DELETE", key)
    if r.status_code >= 300 and r.status_code != 404:
        raise RuntimeError(f"R2 지우기 실패(HTTP {r.status_code})")


def listing(prefix: str, limit: int = 20000) -> list:
    """→ [(키, 크기, 고친 때(epoch 초))]."""
    out, token = [], None
    while len(out) < limit:
        q = {"list-type": "2", "prefix": prefix, "max-keys": "1000"}
        if token:
            q["continuation-token"] = token
        r = _request("GET", "", query=q)
        if r.status_code >= 300:
            raise RuntimeError(f"R2 목록 실패(HTTP {r.status_code})")
        root = ET.fromstring(r.content)
        for c in root.iter(_NS + "Contents"):
            k = c.findtext(_NS + "Key") or ""
            size = int(c.findtext(_NS + "Size") or 0)
            lm = c.findtext(_NS + "LastModified") or ""
            try:
                t = _dt.datetime.fromisoformat(lm.replace("Z", "+00:00")).timestamp()
            except ValueError:
                t = 0.0
            out.append((k, size, t))
        if (root.findtext(_NS + "IsTruncated") or "").lower() != "true":
            break
        token = root.findtext(_NS + "NextContinuationToken")
        if not token:
            break
    return out
