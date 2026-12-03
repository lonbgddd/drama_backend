from fastapi import APIRouter, Depends

from ...core.deps import Session, current_user_id
from ...core.db import get_session
from ...core.response import ok
from .schemas import ProfilePatch
from .service import get_user, update_profile, user_dto

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me")
async def me(uid: int = Depends(current_user_id), s: Session = Depends(get_session)):
    return ok(user_dto(await get_user(s, uid)))


@router.patch("/me")
async def patch_me(body: ProfilePatch, uid: int = Depends(current_user_id), s: Session = Depends(get_session)):
    user = await update_profile(s, uid, body.model_dump(exclude_unset=True))
    return ok(user_dto(user))
