from typing import Literal

from fastapi import APIRouter, Depends, Query

from ...core.db import get_session
from ...core.deps import Session, current_user_id
from ...core.response import ok, page_meta
from . import service
from .schemas import FavoriteIn

router = APIRouter(tags=["catalog"])


@router.get("/discover")
async def discover(uid: int = Depends(current_user_id), s: Session = Depends(get_session)):
    return ok(await service.discover(s))


# NOTE: declared before /dramas/{drama_id} so "search" is not parsed as an id
@router.get("/dramas/search")
async def search(
    q: str | None = Query(None, max_length=100),
    category_id: int | None = None,
    status: Literal["ONGOING", "COMPLETED"] | None = None,
    sort: Literal["popular", "newest"] = "popular",
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=50),
    uid: int = Depends(current_user_id),
    s: Session = Depends(get_session),
):
    items, total = await service.search(s, q, category_id, status, sort, page, limit)
    return ok(items, meta=page_meta(page, limit, total))


@router.get("/dramas/{drama_id}")
async def drama_detail(drama_id: int, uid: int = Depends(current_user_id), s: Session = Depends(get_session)):
    return ok(await service.detail(s, uid, drama_id))


@router.get("/dramas/{drama_id}/episodes")
async def episodes(drama_id: int, uid: int = Depends(current_user_id), s: Session = Depends(get_session)):
    items = await service.list_episodes(s, uid, drama_id)
    return ok(items, meta={"total": len(items)})


@router.post("/episodes/{episode_id}/unlock")
async def unlock(episode_id: int, uid: int = Depends(current_user_id), s: Session = Depends(get_session)):
    return ok(await service.unlock_episode(s, uid, episode_id))


@router.post("/dramas/{drama_id}/favorite")
async def favorite(
    drama_id: int, body: FavoriteIn | None = None,
    uid: int = Depends(current_user_id), s: Session = Depends(get_session),
):
    return ok(await service.set_favorite(s, uid, drama_id, body.favorite if body else None))


@router.get("/users/me/favorites")
async def favorites(
    page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=50),
    uid: int = Depends(current_user_id), s: Session = Depends(get_session),
):
    items, total = await service.list_favorites(s, uid, page, limit)
    return ok(items, meta=page_meta(page, limit, total))
