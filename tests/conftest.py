"""E2E tests against a real database.  DATABASE_URL must point at a seeded DB
(psql -f sql/schema.sql && python -m scripts.seed).  Postgres is recommended: it is the
only backend where SELECT ... FOR UPDATE really serialises the concurrency tests."""
import uuid

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import update

from app.core.cache import cache
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.main import app
from app.models import User


@pytest_asyncio.fixture(scope="session")
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    cache.clear()
    s = get_settings()
    monkeypatch.setattr(s, "ad_min_interval_seconds", 30)
    monkeypatch.setattr(s, "ad_daily_limit", 10)


class Auth:
    def __init__(self, client, tokens, user):
        self.client, self.tokens, self.user = client, tokens, user
        self.h = {"Authorization": f"Bearer {tokens['access_token']}"}

    async def get(self, url, **kw):
        return await self.client.get("/api/v1" + url, headers=self.h, **kw)

    async def post(self, url, json=None):
        return await self.client.post("/api/v1" + url, headers=self.h, json=json)

    async def patch(self, url, json=None):
        return await self.client.patch("/api/v1" + url, headers=self.h, json=json)

    async def delete(self, url):
        return await self.client.delete("/api/v1" + url, headers=self.h)

    async def give_points(self, n):
        async with SessionLocal() as s:
            await s.execute(update(User).where(User.id == self.user["id"]).values(points_balance=User.points_balance + n))
            await s.commit()


@pytest_asyncio.fixture
async def user(client):
    r = await client.post("/api/v1/auth/device-login", json={
        "device_id": f"dev-{uuid.uuid4()}", "platform": "android", "device_model": "Pixel", "app_version": "1.0.0"})
    d = r.json()["data"]
    return Auth(client, d, d["user"])
