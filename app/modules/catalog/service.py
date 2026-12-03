from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.cache import cache
from ...core.config import get_settings
from ...core.errors import not_found
from ...core.wallet import apply_points, lock_user
from ...models import (
    Category, Drama, DramaCategory, DramaPerson, DramaTag, Episode, Favorite, Tag,
    UserUnlockedEpisode, WatchHistory,
)
from ..users.service import get_user, is_vip


def card(d: Drama) -> dict:
    return {
        "id": d.id, "title": d.title, "slug": d.slug,
        "cover_vertical_url": d.cover_vertical_url, "cover_horizontal_url": d.cover_horizontal_url,
        "release_year": d.release_year, "status": d.status, "total_episodes": d.total_episodes,
        "views_count": d.views_count, "likes_count": d.likes_count,
        "rating": float(d.rating or 0), "is_hot": d.is_hot, "is_recommended": d.is_recommended,
    }


async def _get_drama(session: AsyncSession, drama_id: int) -> Drama:
    d = (await session.execute(select(Drama).where(Drama.id == drama_id))).scalar_one_or_none()
    if d is None:
        raise not_found("Drama not found")
    return d


# ───────────────────────── search / list ─────────────────────────
async def search(session, q, category_id, status, sort, page, limit):
    stmt = select(Drama)
    if q:
        like = f"%{q.lower().replace('%', '').replace('_', '')}%"
        stmt = stmt.where(func.lower(Drama.title).like(like))
    if category_id:
        stmt = stmt.where(
            Drama.id.in_(select(DramaCategory.drama_id).where(DramaCategory.category_id == category_id))
        )
    if status:
        stmt = stmt.where(Drama.status == status)
    total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    order = (Drama.created_at.desc(), Drama.id.desc()) if sort == "newest" else (Drama.views_count.desc(), Drama.id.desc())
    rows = (await session.execute(stmt.order_by(*order).limit(limit).offset((page - 1) * limit))).scalars().all()
    return [card(d) for d in rows], total


# ───────────────────────── discover ─────────────────────────
async def discover(session: AsyncSession) -> dict:
    s = get_settings()
    cached = cache.get("discover")
    if cached is not None:
        return cached

    banners = (
        await session.execute(
            select(Drama).where(Drama.banner_rank.is_not(None)).order_by(Drama.banner_rank).limit(8)
        )
    ).scalars().all()
    trending = (
        await session.execute(select(Drama).order_by(Drama.is_hot.desc(), Drama.views_count.desc(), Drama.id).limit(10))
    ).scalars().all()
    new_releases = (
        await session.execute(select(Drama).order_by(Drama.created_at.desc(), Drama.id.desc()).limit(10))
    ).scalars().all()

    # top 8 dramas per category in one query (window function) instead of N+1
    rn = func.row_number().over(partition_by=DramaCategory.category_id, order_by=(Drama.views_count.desc(), Drama.id)).label("rn")
    inner = (
        select(Drama, DramaCategory.category_id.label("cid"), rn)
        .join(DramaCategory, DramaCategory.drama_id == Drama.id)
        .subquery()
    )
    cats = (await session.execute(select(Category).order_by(Category.sort_order, Category.id))).scalars().all()
    rows = (
        await session.execute(select(inner).where(inner.c.rn <= 8).order_by(inner.c.cid, inner.c.rn))
    ).all()
    by_cat: dict[int, list] = {}
    for r in rows:
        m = r._mapping
        by_cat.setdefault(m["cid"], []).append({
            "id": m["id"], "title": m["title"], "slug": m["slug"],
            "cover_vertical_url": m["cover_vertical_url"], "cover_horizontal_url": m["cover_horizontal_url"],
            "release_year": m["release_year"], "status": m["status"], "total_episodes": m["total_episodes"],
            "views_count": m["views_count"], "likes_count": m["likes_count"],
            "rating": float(m["rating"] or 0), "is_hot": m["is_hot"], "is_recommended": m["is_recommended"],
        })
    data = {
        "banners": [card(d) for d in banners],
        "trending": [card(d) for d in trending],
        "new_releases": [card(d) for d in new_releases],
        "categories": [
            {"id": c.id, "name": c.name, "slug": c.slug, "dramas": by_cat.get(c.id, [])}
            for c in cats if by_cat.get(c.id)
        ],
    }
    cache.set("discover", data, s.discover_cache_seconds)
    return data


# ───────────────────────── detail ─────────────────────────
async def detail(session: AsyncSession, user_id: int, drama_id: int) -> dict:
    d = await _get_drama(session, drama_id)
    cats = (
        await session.execute(
            select(Category).join(DramaCategory, DramaCategory.category_id == Category.id)
            .where(DramaCategory.drama_id == drama_id).order_by(Category.sort_order)
        )
    ).scalars().all()
    tags = (
        await session.execute(
            select(Tag).join(DramaTag, DramaTag.tag_id == Tag.id).where(DramaTag.drama_id == drama_id)
        )
    ).scalars().all()
    people = (
        await session.execute(select(DramaPerson).where(DramaPerson.drama_id == drama_id).order_by(DramaPerson.id))
    ).scalars().all()
    fav = (
        await session.execute(select(Favorite).where(Favorite.user_id == user_id, Favorite.drama_id == drama_id))
    ).scalar_one_or_none()
    hist = (
        await session.execute(
            select(WatchHistory, Episode.episode_number, Episode.title)
            .join(Episode, Episode.id == WatchHistory.episode_id)
            .where(WatchHistory.user_id == user_id, WatchHistory.drama_id == drama_id)
        )
    ).first()

    # related = most shared categories/tags, then popularity
    shared = (
        select(DramaCategory.drama_id.label("did"), func.count().label("n"))
        .where(
            DramaCategory.category_id.in_(select(DramaCategory.category_id).where(DramaCategory.drama_id == drama_id)),
            DramaCategory.drama_id != drama_id,
        )
        .group_by(DramaCategory.drama_id)
        .union_all(
            select(DramaTag.drama_id, func.count())
            .where(
                DramaTag.tag_id.in_(select(DramaTag.tag_id).where(DramaTag.drama_id == drama_id)),
                DramaTag.drama_id != drama_id,
            )
            .group_by(DramaTag.drama_id)
        )
        .subquery()
    )
    score = func.sum(shared.c.n).label("score")
    related_rows = (
        await session.execute(
            select(Drama, score).join(shared, shared.c.did == Drama.id)
            .group_by(Drama.id).order_by(score.desc(), Drama.views_count.desc(), Drama.id).limit(8)
        )
    ).all()

    out = card(d)
    out.update({
        "description": d.description,
        "categories": [{"id": c.id, "name": c.name, "slug": c.slug} for c in cats],
        "tags": [{"id": t.id, "name": t.name, "slug": t.slug} for t in tags],
        "directors": [p.name for p in people if p.role == "DIRECTOR"],
        "actors": [p.name for p in people if p.role == "ACTOR"],
        "is_favorited": fav is not None,
        "continue_watching": None if hist is None else {
            "episode_id": hist[0].episode_id, "episode_number": hist[1], "episode_title": hist[2],
            "watched_seconds": hist[0].watched_seconds, "total_seconds": hist[0].total_seconds,
            "updated_at": hist[0].updated_at.isoformat(),
        },
        "related_dramas": [card(r[0]) for r in related_rows],
    })
    return out


# ───────────────────────── episodes / unlock ─────────────────────────
def episode_dto(e: Episode, unlocked: bool) -> dict:
    return {
        "id": e.id, "drama_id": e.drama_id, "episode_number": e.episode_number, "title": e.title,
        "duration_seconds": e.duration_seconds, "thumbnail_url": e.thumbnail_url,
        "is_free": e.is_free, "unlock_points": 0 if e.is_free else e.unlock_points,
        "views_count": e.views_count, "is_unlocked": unlocked,
        # the stream URL is only revealed for episodes the user may watch
        "video_url": e.video_url if unlocked else None,
    }


async def unlocked_ids(session: AsyncSession, user_id: int, drama_id: int) -> set[int]:
    rows = await session.execute(
        select(UserUnlockedEpisode.episode_id).where(
            UserUnlockedEpisode.user_id == user_id, UserUnlockedEpisode.drama_id == drama_id
        )
    )
    return set(rows.scalars().all())


async def list_episodes(session: AsyncSession, user_id: int, drama_id: int) -> list[dict]:
    await _get_drama(session, drama_id)
    user = await get_user(session, user_id)
    vip = is_vip(user)
    owned = await unlocked_ids(session, user_id, drama_id)
    eps = (
        await session.execute(select(Episode).where(Episode.drama_id == drama_id).order_by(Episode.episode_number))
    ).scalars().all()
    return [episode_dto(e, vip or e.is_free or e.id in owned) for e in eps]


async def unlock_episode(session: AsyncSession, user_id: int, episode_id: int) -> dict:
    ep = (await session.execute(select(Episode).where(Episode.id == episode_id))).scalar_one_or_none()
    if ep is None:
        raise not_found("Episode not found")
    user = await lock_user(session, user_id)
    base = {"episode_id": ep.id, "video_url": ep.video_url}

    if ep.is_free or is_vip(user):
        return {**base, "points_spent": 0, "already_unlocked": True, "points_balance": user.points_balance}
    owned = (
        await session.execute(
            select(UserUnlockedEpisode.id).where(
                UserUnlockedEpisode.user_id == user_id, UserUnlockedEpisode.episode_id == episode_id
            )
        )
    ).scalar_one_or_none()
    if owned is not None:
        return {**base, "points_spent": 0, "already_unlocked": True, "points_balance": user.points_balance}

    await apply_points(session, user, -ep.unlock_points, "UNLOCK_EPISODE", reference_id=str(ep.id),
                       description=f"Unlock episode {ep.episode_number}")
    session.add(UserUnlockedEpisode(user_id=user_id, episode_id=ep.id, drama_id=ep.drama_id,
                                    points_spent=ep.unlock_points))
    await session.commit()
    return {**base, "points_spent": ep.unlock_points, "already_unlocked": False,
            "points_balance": user.points_balance}


# ───────────────────────── favorites ─────────────────────────
async def set_favorite(session: AsyncSession, user_id: int, drama_id: int, want: bool | None) -> dict:
    await _get_drama(session, drama_id)
    await lock_user(session, user_id)  # serialise this user's toggles
    row = (
        await session.execute(select(Favorite).where(Favorite.user_id == user_id, Favorite.drama_id == drama_id))
    ).scalar_one_or_none()
    target = (row is None) if want is None else want
    delta = 0
    if target and row is None:
        session.add(Favorite(user_id=user_id, drama_id=drama_id))
        delta = 1
    elif not target and row is not None:
        await session.delete(row)
        delta = -1
    if delta:
        d = await _get_drama(session, drama_id)
        d.likes_count = max(0, d.likes_count + delta)
    await session.commit()
    likes = (await session.execute(select(Drama.likes_count).where(Drama.id == drama_id))).scalar_one()
    return {"is_favorited": target, "likes_count": likes}


async def list_favorites(session: AsyncSession, user_id: int, page: int, limit: int):
    base = select(Drama).join(Favorite, Favorite.drama_id == Drama.id).where(Favorite.user_id == user_id)
    total = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        await session.execute(base.order_by(Favorite.created_at.desc()).limit(limit).offset((page - 1) * limit))
    ).scalars().all()
    return [card(d) for d in rows], total
