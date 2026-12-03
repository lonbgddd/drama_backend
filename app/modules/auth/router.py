from fastapi import APIRouter, Depends

from ...core.db import get_session
from ...core.deps import Session
from ...core.response import ok
from . import service
from .schemas import DeviceLoginIn, RefreshIn

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/device-login")
async def device_login(body: DeviceLoginIn, s: Session = Depends(get_session)):
    return ok(await service.device_login(s, body.model_dump()))


@router.post("/refresh")
async def refresh(body: RefreshIn, s: Session = Depends(get_session)):
    return ok(await service.refresh(s, body.refresh_token))
