from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.errors import bad_request, forbidden, not_found
from ...core.timeutil import utcnow
from ...core.wallet import lock_user
from ...models import Drama, Episode, UserUnlockedEpisode, WatchHistory
from ..users.service import is_vip

MIN_VALID_VIEW_SECONDS = 3


async def save_progress(session: AsyncSession, user_id: int, data: dict) -> dict:
    ep = (await session.execute(select(Episode).where(Episode.id == data["episode_id"]))).scalar_one_or_none()
    if ep is None or ep.drama_id != data["drama_id"]:
        raise not_found("Episode not found in this drama")
    user = await lock_user(session, user_id)  # serialises this user's progress writes (upsert race)

    if not (ep.is_free or is_vip(user)):
        owned = (
            await session.execute(
                select(UserUnlockedEpisode.id).where(
                    UserUnlockedEpisode.user_id == user_id, UserUnlockedEpisode.episode_id == ep.id
                )
            )
        ).scalar_one_or_none()
        if owned is None:
            raise forbidden("Episode is locked")

    total = data["total_seconds"] or ep.duration_seconds
    watched = min(data["watched_seconds"], total) if total else data["watched_seconds"]
    if total and data["watched_seconds"] > total + 5:
        raise bad_request("watched_seconds exceeds total_seconds")

    row = (
        await session.execute(
            select(WatchHistory).where(WatchHistory.user_id == user_id, WatchHistory.drama_id == ep.drama_id)
        )
    ).scalar_one_or_none()
    if row is None:
        row = WatchHistory(user_id=user_id, drama_id=ep.drama_id, episode_id=ep.id)
        session.add(row)
    row.episode_id = ep.id
    row.watched_seconds = watched
    row.total_seconds = total
    row.updated_at = utcnow()

    counted = False
    # a view is counted once per (user, episode switch) and only after a few real seconds
    if watched >= MIN_VALID_VIEW_SECONDS and row.view_counted_episode_id != ep.id:
        row.view_counted_episode_id = ep.id
        await session.execute(update(Episode).where(Episode.id == ep.id).values(views_count=Episode.views_count + 1))
        await session.execute(update(Drama).where(Drama.id == ep.drama_id).values(views_count=Drama.views_count + 1))
        counted = True
    await session.commit()
    return {"drama_id": ep.drama_id, "episode_id": ep.id, "watched_seconds": watched,
            "total_seconds": total, "view_counted": counted}


async def list_history(session: AsyncSession, user_id: int, page: int, limit: int):
    total = (
        await session.execute(select(func.count()).select_from(WatchHistory).where(WatchHistory.user_id == user_id))
    ).scalar_one()
    rows = (
        await session.execute(
            select(WatchHistory, Drama, Episode)
            .join(Drama, Drama.id == WatchHistory.drama_id)
            .join(Episode, Episode.id == WatchHistory.episode_id)
            .where(WatchHistory.user_id == user_id)
            .order_by(WatchHistory.updated_at.desc(), WatchHistory.id.desc())
            .limit(limit).offset((page - 1) * limit)
        )
    ).all()
    items = []
    for h, d, e in rows:
        pct = round(100 * h.watched_seconds / h.total_seconds, 1) if h.total_seconds else 0.0
        items.append({
            "drama": {"id": d.id, "title": d.title, "cover_vertical_url": d.cover_vertical_url,
                      "total_episodes": d.total_episodes},
            "last_episode": {"id": e.id, "episode_number": e.episode_number, "title": e.title},
            "watched_seconds": h.watched_seconds, "total_seconds": h.total_seconds,
            "progress_percent": min(100.0, pct), "watched_at": h.updated_at.isoformat(),
        })
    return items, total


async def delete_one(session: AsyncSession, user_id: int, drama_id: int) -> int:
    res = await session.execute(
        delete(WatchHistory).where(WatchHistory.user_id == user_id, WatchHistory.drama_id == drama_id)
    )
    await session.commit()
    return res.rowcount or 0


async def delete_all(session: AsyncSession, user_id: int) -> int:
    res = await session.execute(delete(WatchHistory).where(WatchHistory.user_id == user_id))
    await session.commit()
    return res.rowcount or 0
