from pydantic import BaseModel, Field


class ProgressIn(BaseModel):
    drama_id: int
    episode_id: int
    watched_seconds: int = Field(ge=0, le=86400)
    total_seconds: int = Field(ge=0, le=86400)
