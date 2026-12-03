from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://drama:drama@localhost:5432/drama"
    db_echo: bool = False

    jwt_secret: str = "dev-secret-change-me-dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60
    refresh_token_days: int = 30

    # watch-ad rewards
    ad_daily_limit: int = 10
    ad_min_interval_seconds: int = 30
    ad_reward_points: int = 20

    discover_cache_seconds: int = 60
    cors_origins: str = "*"


@lru_cache
def get_settings() -> Settings:
    return Settings()
