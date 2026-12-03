from typing import Literal

from fastapi import APIRouter, Depends, Query

from ...core.db import get_session
from ...core.deps import Session, current_user_id
from ...core.response import ok, page_meta
from . import service
from .schemas import AdRewardIn

router = APIRouter(tags=["rewards"])


@router.get("/points/summary")
async def points_summary(uid: int = Depends(current_user_id), s: Session = Depends(get_session)):
    return ok(await service.summary(s, uid))


@router.get("/points/transactions")
async def points_transactions(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    type: Literal["DAILY_CHECKIN", "WATCH_AD", "UNLOCK_EPISODE", "ADMIN_ADJUST"] | None = None,
    uid: int = Depends(current_user_id),
    s: Session = Depends(get_session),
):
    items, total = await service.transactions(s, uid, page, limit, type)
    return ok(items, meta=page_meta(page, limit, total))


@router.get("/checkin/status")
async def checkin_status(uid: int = Depends(current_user_id), s: Session = Depends(get_session)):
    return ok(await service.checkin_status(s, uid))


@router.post("/checkin")
async def checkin(uid: int = Depends(current_user_id), s: Session = Depends(get_session)):
    return ok(await service.do_checkin(s, uid))


@router.post("/ads/reward")
async def ads_reward(body: AdRewardIn, uid: int = Depends(current_user_id), s: Session = Depends(get_session)):
    return ok(await service.reward_ad(s, uid, body.model_dump()))
