from fastapi import APIRouter, Depends, Query

from ...core.db import get_session
from ...core.deps import Session, current_user_id
from ...core.response import ok, page_meta
from . import service
from .schemas import ProgressIn

router = APIRouter(prefix="/history", tags=["history"])


@router.post("/progress")
async def progress(body: ProgressIn, uid: int = Depends(current_user_id), s: Session = Depends(get_session)):
    return ok(await service.save_progress(s, uid, body.model_dump()))


@router.get("")
async def history(
    page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=50),
    uid: int = Depends(current_user_id), s: Session = Depends(get_session),
):
    items, total = await service.list_history(s, uid, page, limit)
    return ok(items, meta=page_meta(page, limit, total))


@router.delete("/{drama_id}")
async def delete_one(drama_id: int, uid: int = Depends(current_user_id), s: Session = Depends(get_session)):
    return ok({"deleted": await service.delete_one(s, uid, drama_id)})


@router.delete("")
async def delete_all(uid: int = Depends(current_user_id), s: Session = Depends(get_session)):
    return ok({"deleted": await service.delete_all(s, uid)})
