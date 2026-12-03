import asyncio
import uuid
from datetime import timedelta

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.timeutil import today_vn
from app.models import Checkin


# ───────── auth / profile ─────────
async def test_device_login_creates_then_reuses_user(client):
    body = {"device_id": f"dev-{uuid.uuid4()}", "platform": "ios", "app_version": "1.0"}
    a = (await client.post("/api/v1/auth/device-login", json=body)).json()
    assert a["code"] == 200 and a["data"]["is_new_user"] is True
    assert a["data"]["user"]["nickname"].startswith("User_") and a["data"]["user"]["points_balance"] == 0
    b = (await client.post("/api/v1/auth/device-login", json=body)).json()
    assert b["data"]["is_new_user"] is False and b["data"]["user"]["id"] == a["data"]["user"]["id"]


async def test_refresh_and_token_types(client, user):
    r = await client.post("/api/v1/auth/refresh", json={"refresh_token": user.tokens["refresh_token"]})
    assert r.status_code == 200 and r.json()["data"]["access_token"]
    bad = await client.post("/api/v1/auth/refresh", json={"refresh_token": user.tokens["access_token"]})
    assert bad.status_code == 401
    as_refresh = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {user.tokens['refresh_token']}"})
    assert as_refresh.status_code == 401


async def test_auth_required_and_validation_envelope(client):
    r = await client.get("/api/v1/users/me")
    assert r.status_code == 401 and r.json()["code"] == 401
    v = await client.post("/api/v1/auth/device-login", json={"device_id": "x", "platform": "web"})
    assert v.status_code == 422 and v.json()["code"] == 422 and v.json()["data"]


async def test_profile_get_patch(user):
    me = (await user.get("/users/me")).json()["data"]
    assert me["vip_status"] is False and me["device_id"] == user.user["device_id"]
    p = await user.patch("/users/me", {"nickname": "Lan", "gender": "female", "bio": "hi"})
    assert p.json()["data"]["nickname"] == "Lan" and p.json()["data"]["gender"] == "female"
    assert (await user.patch("/users/me", {"gender": "robot"})).status_code == 422
    assert (await user.patch("/users/me", {"nickname": ""})).status_code == 422


# ───────── check-in ─────────
async def test_checkin_flow_and_duplicate(user):
    st = (await user.get("/checkin/status")).json()["data"]
    assert st["checked_in_today"] is False and st["current_streak"] == 0 and len(st["rewards"]) == 7
    assert st["next_day"] == 1 and st["today_reward"] == 10
    r = (await user.post("/checkin")).json()
    assert r["data"]["points_earned"] == 10 and r["data"]["points_balance"] == 10
    dup = await user.post("/checkin")
    assert dup.status_code == 409
    st = (await user.get("/checkin/status")).json()["data"]
    assert st["checked_in_today"] is True and st["current_streak"] == 1
    assert st["rewards"][0]["status"] == "CLAIMED"
    tx = (await user.get("/points/transactions")).json()
    assert tx["meta"]["total"] == 1 and tx["data"][0]["type"] == "DAILY_CHECKIN"


async def _seed_checkin(uid, days_ago, streak_day):
    async with SessionLocal() as s:
        s.add(Checkin(user_id=uid, checkin_date=today_vn() - timedelta(days=days_ago), streak_day=streak_day, points=1))
        await s.commit()


async def test_streak_continues_when_yesterday_checked(user):
    await _seed_checkin(user.user["id"], 1, 3)
    st = (await user.get("/checkin/status")).json()["data"]
    assert st["current_streak"] == 3 and st["next_day"] == 4
    r = (await user.post("/checkin")).json()["data"]
    assert r["day"] == 4 and r["points_earned"] == 25


async def test_streak_resets_after_missed_day(user):
    await _seed_checkin(user.user["id"], 2, 6)
    st = (await user.get("/checkin/status")).json()["data"]
    assert st["current_streak"] == 0 and st["next_day"] == 1
    assert (await user.post("/checkin")).json()["data"]["day"] == 1


async def test_streak_wraps_after_day_7(user):
    await _seed_checkin(user.user["id"], 1, 7)
    assert (await user.post("/checkin")).json()["data"]["day"] == 1


async def test_concurrent_checkins_pay_once(user):
    rs = await asyncio.gather(*[user.post("/checkin") for _ in range(8)])
    assert sorted(r.status_code for r in rs).count(200) == 1
    assert (await user.get("/points/summary")).json()["data"]["points_balance"] == 10


# ───────── ads ─────────
async def test_ad_reward_idempotent_and_interval(user):
    body = {"ad_network": "AdMob", "ad_unit_id": "unit-1", "transaction_id": "txn-" + uuid.uuid4().hex}
    r = (await user.post("/ads/reward", body)).json()["data"]
    assert r["points_earned"] == 20 and r["points_balance"] == 20 and r["ads_remaining_today"] == 9
    again = (await user.post("/ads/reward", body)).json()["data"]
    assert again["duplicate"] is True and again["points_earned"] == 0 and again["points_balance"] == 20
    nxt = await user.post("/ads/reward", {**body, "transaction_id": "txn-" + uuid.uuid4().hex})
    assert nxt.status_code == 429 and nxt.json()["data"]["retry_after_seconds"] > 0


async def test_ad_other_users_txn_rejected(client, user):
    body = {"ad_network": "Unity", "ad_unit_id": "u", "transaction_id": "shared-" + uuid.uuid4().hex}
    assert (await user.post("/ads/reward", body)).status_code == 200
    other = (await client.post("/api/v1/auth/device-login", json={"device_id": f"dev-{uuid.uuid4()}", "platform": "android"})).json()["data"]
    r = await client.post("/api/v1/ads/reward", json=body, headers={"Authorization": f"Bearer {other['access_token']}"})
    assert r.status_code == 409


async def test_ad_daily_limit(user, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "ad_min_interval_seconds", 0)
    monkeypatch.setattr(s, "ad_daily_limit", 3)
    codes = [(await user.post("/ads/reward", {"ad_network": "AdMob", "ad_unit_id": "u", "transaction_id": f"t-{uuid.uuid4().hex}"})).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    assert (await user.get("/points/summary")).json()["data"]["points_balance"] == 60


async def test_concurrent_same_ad_txn_pays_once(user, monkeypatch):
    monkeypatch.setattr(get_settings(), "ad_min_interval_seconds", 0)
    body = {"ad_network": "AdMob", "ad_unit_id": "u", "transaction_id": "race-" + uuid.uuid4().hex}
    await asyncio.gather(*[user.post("/ads/reward", body) for _ in range(6)])
    assert (await user.get("/points/summary")).json()["data"]["points_balance"] == 20


# ───────── catalog ─────────
async def test_discover_shape(user):
    d = (await user.get("/discover")).json()["data"]
    assert len(d["banners"]) == 3 and d["banners"][0]["title"]
    assert d["trending"][0]["views_count"] >= d["trending"][-1]["views_count"] or d["trending"][0]["is_hot"]
    assert len(d["new_releases"]) == 8
    assert d["categories"] and all(1 <= len(c["dramas"]) <= 8 for c in d["categories"])


async def test_search_filters_and_paging(user):
    r = (await user.get("/dramas/search", params={"q": "tổng tài"})).json()
    assert r["meta"]["total"] >= 1 and "Tổng Tài" in r["data"][0]["title"]
    cats = (await user.get("/discover")).json()["data"]["categories"]
    cid = next(c["id"] for c in cats if c["slug"] == "co-trang")
    r = (await user.get("/dramas/search", params={"category_id": cid, "status": "COMPLETED", "sort": "newest"})).json()
    assert r["meta"]["total"] == 2
    p = (await user.get("/dramas/search", params={"limit": 3, "page": 3})).json()
    assert p["meta"] == {"page": 3, "limit": 3, "total": 8} and len(p["data"]) == 2
    assert (await user.get("/dramas/search", params={"sort": "bogus"})).status_code == 422


async def _first_drama(user, slug="trong-sinh-bao-thu"):
    r = (await user.get("/dramas/search", params={"q": slug.replace("-", " ")})).json()["data"]
    if not r:
        all_ = (await user.get("/dramas/search", params={"limit": 50})).json()["data"]
        return next(d for d in all_ if d["slug"] == slug)
    return r[0]


async def test_detail_related_favorite(user):
    d = await _first_drama(user)
    det = (await user.get(f"/dramas/{d['id']}")).json()["data"]
    assert det["is_favorited"] is False and det["continue_watching"] is None
    assert det["categories"] and det["tags"] and det["directors"] and det["actors"]
    rel = det["related_dramas"]
    assert 1 <= len(rel) <= 8 and all(x["id"] != d["id"] for x in rel)
    f1 = (await user.post(f"/dramas/{d['id']}/favorite")).json()["data"]
    assert f1["is_favorited"] is True
    f_same = (await user.post(f"/dramas/{d['id']}/favorite", {"favorite": True})).json()["data"]
    assert f_same["likes_count"] == f1["likes_count"]  # idempotent when explicit
    favs = (await user.get("/users/me/favorites")).json()
    assert favs["meta"]["total"] == 1 and favs["data"][0]["id"] == d["id"]
    f2 = (await user.post(f"/dramas/{d['id']}/favorite")).json()["data"]  # toggle off
    assert f2["is_favorited"] is False and f2["likes_count"] == f1["likes_count"] - 1
    assert (await user.get("/dramas/999999")).status_code == 404


async def test_episodes_hide_locked_urls_and_unlock(user):
    d = await _first_drama(user)
    eps = (await user.get(f"/dramas/{d['id']}/episodes")).json()["data"]
    assert len(eps) == d["total_episodes"]
    free, locked = eps[0], next(e for e in eps if not e["is_free"])
    assert free["is_unlocked"] and free["video_url"] and not locked["is_unlocked"] and locked["video_url"] is None

    r = await user.post(f"/episodes/{locked['id']}/unlock")
    assert r.status_code == 402 and r.json()["data"]["needed"] == 20

    await user.give_points(50)
    u = (await user.post(f"/episodes/{locked['id']}/unlock")).json()["data"]
    assert u["video_url"] and u["points_spent"] == 20 and u["points_balance"] == 30 and not u["already_unlocked"]
    u2 = (await user.post(f"/episodes/{locked['id']}/unlock")).json()["data"]
    assert u2["points_spent"] == 0 and u2["already_unlocked"] and u2["points_balance"] == 30
    fr = (await user.post(f"/episodes/{free['id']}/unlock")).json()["data"]
    assert fr["points_spent"] == 0 and fr["points_balance"] == 30
    after = (await user.get(f"/dramas/{d['id']}/episodes")).json()["data"]
    assert next(e for e in after if e["id"] == locked["id"])["video_url"]
    summ = (await user.get("/points/summary")).json()["data"]
    assert summ["total_spent"] == 20
    t = (await user.get("/points/transactions", params={"type": "UNLOCK_EPISODE"})).json()
    assert t["meta"]["total"] == 1 and t["data"][0]["amount"] == -20
    assert (await user.post("/episodes/999999/unlock")).status_code == 404


async def test_concurrent_unlock_charges_once(user):
    d = await _first_drama(user)
    eps = (await user.get(f"/dramas/{d['id']}/episodes")).json()["data"]
    locked = next(e for e in eps if not e["is_free"])
    await user.give_points(100)
    rs = await asyncio.gather(*[user.post(f"/episodes/{locked['id']}/unlock") for _ in range(6)])
    assert all(r.status_code == 200 for r in rs)
    assert (await user.get("/points/summary")).json()["data"]["points_balance"] == 80


async def test_cannot_overspend_concurrently(user):
    d = await _first_drama(user)
    eps = (await user.get(f"/dramas/{d['id']}/episodes")).json()["data"]
    locked = [e for e in eps if not e["is_free"]][:4]
    await user.give_points(40)  # enough for exactly two unlocks
    rs = await asyncio.gather(*[user.post(f"/episodes/{e['id']}/unlock") for e in locked])
    assert sorted(r.status_code for r in rs) == [200, 200, 402, 402]
    assert (await user.get("/points/summary")).json()["data"]["points_balance"] == 0


# ───────── history ─────────
async def test_history_progress_list_delete(user):
    d = await _first_drama(user)
    eps = (await user.get(f"/dramas/{d['id']}/episodes")).json()["data"]
    e1, e2 = eps[0], eps[1]
    locked = next(e for e in eps if not e["is_free"])
    assert (await user.post("/history/progress", {"drama_id": d["id"], "episode_id": locked["id"], "watched_seconds": 5, "total_seconds": 60})).status_code == 403
    assert (await user.post("/history/progress", {"drama_id": d["id"] + 1, "episode_id": e1["id"], "watched_seconds": 5, "total_seconds": 60})).status_code == 404

    before = (await user.get(f"/dramas/{d['id']}")).json()["data"]["views_count"]
    r = (await user.post("/history/progress", {"drama_id": d["id"], "episode_id": e1["id"], "watched_seconds": 1, "total_seconds": 60})).json()["data"]
    assert r["view_counted"] is False  # < 3s is not a valid view
    r = (await user.post("/history/progress", {"drama_id": d["id"], "episode_id": e1["id"], "watched_seconds": 20, "total_seconds": 60})).json()["data"]
    assert r["view_counted"] is True
    r = (await user.post("/history/progress", {"drama_id": d["id"], "episode_id": e1["id"], "watched_seconds": 30, "total_seconds": 60})).json()["data"]
    assert r["view_counted"] is False  # same episode: counted once
    r = (await user.post("/history/progress", {"drama_id": d["id"], "episode_id": e2["id"], "watched_seconds": 15, "total_seconds": 60})).json()["data"]
    assert r["view_counted"] is True
    assert (await user.get(f"/dramas/{d['id']}")).json()["data"]["views_count"] == before + 2

    h = (await user.get("/history")).json()
    assert h["meta"]["total"] == 1  # one row per drama (upsert)
    item = h["data"][0]
    assert item["last_episode"]["episode_number"] == 2 and item["progress_percent"] == 25.0
    assert item["drama"]["id"] == d["id"] and item["watched_at"]
    cw = (await user.get(f"/dramas/{d['id']}")).json()["data"]["continue_watching"]
    assert cw["episode_number"] == 2 and cw["watched_seconds"] == 15

    assert (await user.delete(f"/history/{d['id']}")).json()["data"]["deleted"] == 1
    assert (await user.get("/history")).json()["meta"]["total"] == 0
    await user.post("/history/progress", {"drama_id": d["id"], "episode_id": e1["id"], "watched_seconds": 5, "total_seconds": 60})
    assert (await user.delete("/history")).json()["data"]["deleted"] == 1


async def test_concurrent_progress_single_row(user):
    d = await _first_drama(user)
    e1 = (await user.get(f"/dramas/{d['id']}/episodes")).json()["data"][0]
    rs = await asyncio.gather(*[user.post("/history/progress", {"drama_id": d["id"], "episode_id": e1["id"], "watched_seconds": 10 + i, "total_seconds": 60}) for i in range(6)])
    assert all(r.status_code == 200 for r in rs)
    assert (await user.get("/history")).json()["meta"]["total"] == 1
