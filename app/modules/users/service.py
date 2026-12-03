from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.errors import unauthorized
from ...core.timeutil import as_utc, utcnow
from ...models import User


def user_dto(u: User) -> dict:
    return {
        "id": u.id,
        "device_id": u.device_id,
        "nickname": u.nickname,
        "avatar_url": u.avatar_url,
        "gender": u.gender,
        "bio": u.bio,
        "points_balance": u.points_balance,
        "vip_status": is_vip(u),
        "vip_until": u.vip_until.isoformat() if u.vip_until else None,
        "created_at": u.created_at.isoformat(),
    }


def is_vip(u: User) -> bool:
    return u.vip_until is not None and as_utc(u.vip_until) > utcnow()


async def get_user(session: AsyncSession, user_id: int) -> User:
    user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise unauthorized("User no longer exists")
    return user


async def update_profile(session: AsyncSession, user_id: int, patch: dict) -> User:
    user = await get_user(session, user_id)
    for k, v in patch.items():
        setattr(user, k, v)
    await session.commit()
    return user
