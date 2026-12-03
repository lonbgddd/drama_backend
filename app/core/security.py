from datetime import timedelta

import jwt

from .config import get_settings
from .errors import unauthorized
from .timeutil import utcnow

ACCESS, REFRESH = "access", "refresh"


def _encode(user_id: int, kind: str, ttl: timedelta, ver: int) -> str:
    s = get_settings()
    now = utcnow()
    payload = {"sub": str(user_id), "typ": kind, "ver": ver, "iat": now, "exp": now + ttl}
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def issue_tokens(user_id: int, ver: int = 0) -> dict:
    s = get_settings()
    access_ttl = timedelta(minutes=s.access_token_minutes)
    return {
        "access_token": _encode(user_id, ACCESS, access_ttl, ver),
        "refresh_token": _encode(user_id, REFRESH, timedelta(days=s.refresh_token_days), ver),
        "token_type": "Bearer",
        "expires_in": int(access_ttl.total_seconds()),
    }


def decode_token(token: str, expected: str) -> dict:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    except jwt.ExpiredSignatureError:
        raise unauthorized("Token expired")
    except jwt.PyJWTError:
        raise unauthorized("Invalid token")
    if payload.get("typ") != expected:
        raise unauthorized("Wrong token type")
    return payload
