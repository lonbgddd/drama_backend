from typing import Literal

from pydantic import BaseModel, Field


class ProfilePatch(BaseModel):
    nickname: str | None = Field(default=None, min_length=1, max_length=32)
    avatar_url: str | None = Field(default=None, max_length=512)
    gender: Literal["male", "female", "other"] | None = None
    bio: str | None = Field(default=None, max_length=200)
