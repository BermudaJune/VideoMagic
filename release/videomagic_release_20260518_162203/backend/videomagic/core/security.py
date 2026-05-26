from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any, Dict


class TokenError(ValueError):
    pass


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + pad).encode("ascii"))


def hash_password(password: str, iterations: int = 100_000) -> str:
    if not password:
        raise ValueError("password cannot be empty")
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "pbkdf2_sha256${}${}${}".format(
        iterations,
        _b64url_encode(salt),
        _b64url_encode(digest),
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        algo, iter_text, salt_text, digest_text = encoded.split("$")
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_text)
        salt = _b64url_decode(salt_text)
        expected = _b64url_decode(digest_text)
    except Exception:
        return False

    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(expected, actual)


def create_access_token(payload: Dict[str, Any], secret: str, expires_in_seconds: int) -> str:
    if not secret:
        raise TokenError("missing jwt secret")

    now = int(time.time())
    data = dict(payload)
    data["iat"] = now
    data["exp"] = now + expires_in_seconds

    header = {"alg": "HS256", "typ": "JWT"}
    h = _b64url_encode(json.dumps(header, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    p = _b64url_encode(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))

    signing_input = f"{h}.{p}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    s = _b64url_encode(sig)
    return f"{h}.{p}.{s}"


def decode_access_token(token: str, secret: str) -> Dict[str, Any]:
    if not secret:
        raise TokenError("missing jwt secret")

    try:
        h, p, s = token.split(".")
    except ValueError as exc:
        raise TokenError("malformed token") from exc

    signing_input = f"{h}.{p}".encode("ascii")
    expected_sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    given_sig = _b64url_decode(s)
    if not hmac.compare_digest(expected_sig, given_sig):
        raise TokenError("invalid signature")

    payload = json.loads(_b64url_decode(p).decode("utf-8"))
    exp = int(payload.get("exp", 0))
    now = int(time.time())
    if exp <= now:
        raise TokenError("token expired")
    return payload
