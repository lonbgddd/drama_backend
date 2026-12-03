from typing import Literal

from pydantic import BaseModel, Field


class DeviceLoginIn(BaseModel):
    device_id: str = Field(min_length=8, max_length=128)
    platform: Literal["android", "ios"]
    device_model: str | None = Field(default=None, max_length=128)
    app_version: str | None = Field(default=None, max_length=32)


class RefreshIn(BaseModel):
    refresh_token: str
