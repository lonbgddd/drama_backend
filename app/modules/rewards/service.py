from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import get_settings
from ...core.errors import conflict, too_many
from ...core.timeutil import as_utc, start_of_day_vn_utc, today_vn, utcnow
from ...core.wallet import apply_points, lock_user
from ...models import AdReward, Checkin, CheckinReward, PointTransaction, User
from ..users.service import get_user


def tx_dto(t: PointTransaction) -> dict:
    return {
        "id": t.id, "amount": t.amount, "type": t.type, "reference_id": t.reference_id,
        "description": t.description, "balance_after": t.balance_after,
        "created_at": t.created_at.isoformat(),
    }


# ───────────────────────── points ─────────────────────────
async def summary(session: AsyncSession, user_id: int) -> dict:
    u = await get_user(session, user_id)
    return {"points_balance": u.points_balance, "total_earned": u.total_earned, "total_spent": u.total_spent}


async def transactions(session: AsyncSession, user_id: int, page: int, limit: int, tx_type: str | None):
    q = select(PointTransaction).where(PointTransaction.user_id == user_id)
    if tx_type:
        q = q.where(PointTransaction.type == tx_type)
    total = (await session.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (
        await session.execute(
            q.order_by(PointTransaction.created_at.desc(), PointTransaction.id.desc())
            .limit(limit).offset((page - 1) * limit)
        )
    ).scalars().all()
    return [tx_dto(t) for t in rows], total


# ───────────────────────── check-in ─────────────────────────
async def _reward_table(session: AsyncSession) -> dict[int, int]:
    rows = (await session.execute(select(CheckinReward).order_by(CheckinReward.day))).scalars().all()
    return {r.day: r.points for r in rows}


async def _last_checkin(session: AsyncSession, user_id: int) -> Checkin | None:
    return (
        await session.execute(
            select(Checkin).where(Checkin.user_id == user_id).order_by(Checkin.checkin_date.desc()).limit(1)
        )
    ).scalar_one_or_none()


def _streak_state(last: Checkin | None, today):
    """-> (checked_in_today, current_streak). A gap of >1 day resets the streak to 0."""
    if last is None:
        return False, 0
    if last.checkin_date == today:
        return True, last.streak_day
    if last.checkin_date == today - timedelta(days=1):
        return False, last.streak_day
    return False, 0


async def checkin_status(session: AsyncSession, user_id: int) -> dict:
    today = today_vn()
    rewards = await _reward_table(session)
    last = await _last_checkin(session, user_id)
    done, streak = _streak_state(last, today)
    next_day = (streak % 7) + 1 if not done else streak  # day that is claimable (or was just claimed)
    days = []
    for day, pts in rewards.items():
        if day < next_day or (done and day == next_day):
            st = "CLAIMED"
        elif day == next_day:
            st = "AVAILABLE"
        else:
            st = "UPCOMING"
        days.append({"day": day, "points": pts, "status": st})
    return {
        "checked_in_today": done,
        "current_streak": streak,
        "next_day": None if done else next_day,
        "today_reward": None if done else rewards.get(next_day),
        "rewards": days,
        "server_date": today.isoformat(),
        "timezone": "UTC+7",
    }


async def do_checkin(session: AsyncSession, user_id: int) -> dict:
    user = await lock_user(session, user_id)  # serialises double taps
    today = today_vn()
    last = await _last_checkin(session, user_id)
    done, streak = _streak_state(last, today)
    if done:
        raise conflict("Already checked in today", data={"current_streak": streak})
    rewards = await _reward_table(session)
    day = (streak % 7) + 1
    points = rewards[day]
    session.add(Checkin(user_id=user_id, checkin_date=today, streak_day=day, points=points))
    tx = await apply_points(session, user, points, "DAILY_CHECKIN", reference_id=today.isoformat(),
                            description=f"Daily check-in day {day}")
    try:
        await session.commit()
    except IntegrityError:  # unique(user_id, date) is the last line of defence
        await session.rollback()
        raise conflict("Already checked in today")
    return {"day": day, "points_earned": points, "current_streak": day,
            "points_balance": user.points_balance, "transaction_id": tx.id}


# ───────────────────────── rewarded ads ─────────────────────────
async def reward_ad(session: AsyncSession, user_id: int, data: dict) -> dict:
    s = get_settings()
    user: User = await lock_user(session, user_id)

    existing = (
        await session.execute(
            select(AdReward).where(
                AdReward.ad_network == data["ad_network"], AdReward.transaction_id == data["transaction_id"]
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        # Idempotent replay: same user gets the original answer, nobody gets paid twice.
        if existing.user_id != user_id:
            raise conflict("transaction_id already used")
        return {"points_earned": 0, "duplicate": True, "points_balance": user.points_balance,
                "ads_today": None, "ads_remaining_today": None}

    since = start_of_day_vn_utc()
    count, last_at = (
        await session.execute(
            select(func.count(AdReward.id), func.max(AdReward.created_at))
            .where(AdReward.user_id == user_id, AdReward.created_at >= since)
        )
    ).one()
    if count >= s.ad_daily_limit:
        raise too_many("Daily ad reward limit reached", data={"limit": s.ad_daily_limit})
    if last_at is not None:
        wait = s.ad_min_interval_seconds - (utcnow() - as_utc(last_at)).total_seconds()
        if wait > 0:
            raise too_many("Please wait before watching the next ad", data={"retry_after_seconds": int(wait) + 1})

    points = s.ad_reward_points
    session.add(AdReward(user_id=user_id, ad_network=data["ad_network"], ad_unit_id=data["ad_unit_id"],
                         transaction_id=data["transaction_id"], points=points))
    await apply_points(session, user, points, "WATCH_AD", reference_id=data["transaction_id"],
                       description=f"Rewarded ad ({data['ad_network']})")
    await session.commit()
    return {"points_earned": points, "duplicate": False, "points_balance": user.points_balance,
            "ads_today": count + 1, "ads_remaining_today": s.ad_daily_limit - count - 1}
