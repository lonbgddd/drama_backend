import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.errors import unauthorized
from ...core.security import REFRESH, decode_token, issue_tokens
from ...core.timeutil import utcnow
from ...models import User
from ..users.service import user_dto


async def device_login(session: AsyncSession, data: dict) -> dict:
    user = (await session.execute(select(User).where(User.device_id == data["device_id"]))).scalar_one_or_none()
    created = False
    if user is None:
        user = User(
            **data,
            nickname=f"User_{secrets.token_hex(2)}",
            avatar_url=None,
            points_balance=0,
        )
        session.add(user)
        try:
            await session.flush()
            created = True
        except IntegrityError:  # two first-logins of the same device raced
            await session.rollback()
            user = (await session.execute(select(User).where(User.device_id == data["device_id"]))).scalar_one()
    if not created:
        user.last_login_at = utcnow()
        user.platform = data["platform"]
        user.device_model = data.get("device_model") or user.device_model
        user.app_version = data.get("app_version") or user.app_version
    await session.commit()
    return {"user": user_dto(user), "is_new_user": created, **issue_tokens(user.id, user.token_version)}


async def refresh(session: AsyncSession, refresh_token: str) -> dict:
    payload = decode_token(refresh_token, REFRESH)
    user = (await session.execute(select(User).where(User.id == int(payload["sub"])))).scalar_one_or_none()
    if user is None or user.token_version != payload.get("ver"):
        raise unauthorized("Refresh token revoked")
    return issue_tokens(user.id, user.token_version)
