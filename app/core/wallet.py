"""Single place that moves points. Every caller runs inside one DB transaction;
the user row is locked (SELECT ... FOR UPDATE) so concurrent requests serialize."""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import PointTransaction, User
from .errors import insufficient_points, unauthorized


async def lock_user(session: AsyncSession, user_id: int) -> User:
    user = (
        await session.execute(select(User).where(User.id == user_id).with_for_update())
    ).scalar_one_or_none()
    if user is None:
        raise unauthorized("User no longer exists")
    return user


async def apply_points(
    session: AsyncSession,
    user: User,  # must come from lock_user() in the same transaction
    amount: int,
    tx_type: str,
    *,
    reference_id: str | None = None,
    description: str | None = None,
) -> PointTransaction:
    if amount < 0 and user.points_balance + amount < 0:
        raise insufficient_points(-amount, user.points_balance)
    user.points_balance += amount
    if amount > 0:
        user.total_earned += amount
    else:
        user.total_spent += -amount
    tx = PointTransaction(
        user_id=user.id, amount=amount, type=tx_type, reference_id=reference_id,
        description=description, balance_after=user.points_balance,
    )
    session.add(tx)
    await session.flush()
    return tx
