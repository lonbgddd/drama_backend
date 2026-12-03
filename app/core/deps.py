from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from .db import get_session
from .errors import unauthorized
from .security import ACCESS, decode_token

_bearer = HTTPBearer(auto_error=False)


async def current_user_id(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> int:
    """JWT middleware as a dependency: validates the access token only (no DB hit)."""
    if cred is None:
        raise unauthorized("Missing bearer token")
    payload = decode_token(cred.credentials, ACCESS)
    return int(payload["sub"])


Session = AsyncSession
