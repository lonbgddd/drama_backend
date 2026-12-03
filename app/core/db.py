from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from .config import get_settings

_settings = get_settings()

_kwargs: dict = {"echo": _settings.db_echo}
if _settings.database_url.startswith("postgresql"):
    _kwargs.update(pool_size=10, max_overflow=10, pool_pre_ping=True)

engine = create_async_engine(_settings.database_url, **_kwargs)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
