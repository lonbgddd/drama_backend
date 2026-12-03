# Short Drama API (FastAPI + SQLAlchemy async + PostgreSQL)

Backend cho app xem phim drama ngắn. Modular: mỗi phân hệ có `router.py` (HTTP) → `service.py` (nghiệp vụ) → `models.py` (ORM). JWT access + refresh, response chuẩn
`{"code","message","data","meta"}`.

## Chạy nhanh

```bash
# Docker (Postgres tự chạy sql/schema.sql ở lần đầu)
docker compose up -d --build
docker compose exec api python -m scripts.seed          # dữ liệu mẫu
# -> http://localhost:8000/docs

# hoặc chạy tay
cp .env.example .env && pip install -r requirements.txt
psql "$PGURL" -f sql/schema.sql
export DATABASE_URL=postgresql+asyncpg://drama:drama@localhost:5432/drama
python -m scripts.seed            # --reset để xoá và seed lại
uvicorn app.main:app --reload
```

Tài liệu API: `docs/openapi.yaml` / `docs/openapi.json` (OpenAPI 3.1), mở `docs/swagger.html` hoặc `/docs` khi server chạy. Xuất lại: `python -m scripts.export_openapi`.

Test (cần DB đã có schema + seed, khuyến nghị Postgres vì test race cần `SELECT FOR UPDATE` thật):
`DATABASE_URL=... pytest -q` → 21 test e2e, gồm 5 test song song (điểm danh, quảng cáo, mở khoá, trừ điểm quá số dư, upsert lịch sử).

## Cấu trúc

```
app/core/      config, db, security(JWT), deps(auth), response envelope, errors, wallet(cộng/trừ điểm), cache, timeutil
app/models.py  ORM (khớp sql/schema.sql)
app/modules/   auth | users | rewards (points, checkin, ads) | catalog (discover, dramas, episodes, favorites) | history
sql/schema.sql DDL production: khoá, FK, CHECK, index, pg_trgm
scripts/seed.py   8 phim, 5 thể loại, 6 tag, 16–30 tập/phim, 7 mức điểm danh
```

## Database (rút gọn)

```
users 1─* point_transactions        users 1─* checkins (unique user+date)     checkin_rewards(day 1..7 → points)
users 1─* ad_rewards (unique network+transaction_id)
users 1─* user_unlocked_episodes (unique user+episode) *─1 episodes *─1 dramas
users *─* dramas qua favorites     users *─* dramas qua watch_histories (unique user+drama)
dramas *─* categories (drama_categories)   dramas *─* tags (drama_tags)   dramas 1─* drama_people(ACTOR|DIRECTOR)
```

Index chính: `point_transactions(user_id, created_at DESC, id DESC)`, `watch_histories(user_id, updated_at DESC)`, `dramas(views_count DESC)`, `dramas(created_at DESC)`, `drama_categories(category_id, drama_id)`, trigram trên `lower(title)` cho tìm kiếm, `episodes unique(drama_id, episode_number)`.

## Quy ước

- Mọi endpoint (trừ `/health`, `/auth/*`) cần `Authorization: Bearer <access_token>`.
- Lỗi: HTTP status trùng `code`. 401 token sai/hết hạn, 402 không đủ điểm (`data:{needed,balance}`), 403 tập bị khoá, 404, 409 trùng (điểm danh/transaction_id), 422 validate, 429 giới hạn quảng cáo (`data.retry_after_seconds`).
- Phân trang: `?page=1&limit=20` → `meta:{page,limit,total}`.
- Điểm: mọi thay đổi đi qua `core/wallet.py`: khoá dòng user (`SELECT … FOR UPDATE`), kiểm tra số dư, cập nhật `points_balance/total_earned/total_spent`, ghi `point_transactions` (kèm `balance_after`) trong **một transaction**. DB có thêm `CHECK (points_balance >= 0)`.
- Điểm danh và giới hạn quảng cáo tính theo ngày UTC+7. Bỏ lỡ 1 ngày → chuỗi về ngày 1; sau ngày 7 quay lại ngày 1.
- `video_url` chỉ trả về cho tập miễn phí / đã mở khoá / user VIP (`vip_until` còn hạn). VIP mặc định mở mọi tập (tự thêm, bỏ nếu không cần).
- Discover được cache trong RAM `DISCOVER_CACHE_SECONDS` (60s) vì không phụ thuộc user; nhiều worker thì mỗi worker một cache (đổi sang Redis nếu cần chính xác tuyệt đối).

## Endpoints

| Method | Path | Auth | Request | Ghi chú / response `data` |
|---|---|---|---|---|
| POST | /api/v1/auth/device-login | – | `{device_id, platform: android\|ios, device_model?, app_version?}` | `{user, is_new_user, access_token, refresh_token, token_type, expires_in}`; tạo user `User_xxxx` nếu mới |
| POST | /api/v1/auth/refresh | – | `{refresh_token}` | token mới |
| GET | /api/v1/users/me | ✔ | | `id, device_id, nickname, avatar_url, gender, bio, points_balance, vip_status, created_at` |
| PATCH | /api/v1/users/me | ✔ | `{nickname?, avatar_url?, gender?: male\|female\|other, bio?}` | user đã cập nhật |
| GET | /api/v1/points/summary | ✔ | | `{points_balance, total_earned, total_spent}` |
| GET | /api/v1/points/transactions | ✔ | `page, limit, type?` | list giao dịch + meta |
| GET | /api/v1/checkin/status | ✔ | | `{checked_in_today, current_streak, next_day, today_reward, rewards:[{day,points,status}]}` |
| POST | /api/v1/checkin | ✔ | | `{day, points_earned, current_streak, points_balance}`; 409 nếu đã điểm danh |
| POST | /api/v1/ads/reward | ✔ | `{ad_network, ad_unit_id, transaction_id}` | `{points_earned, duplicate, points_balance, ads_today, ads_remaining_today}`; gửi lại cùng id → `duplicate:true`, 0 điểm; 429 vượt 10 lượt/ngày hoặc <30s |
| GET | /api/v1/discover | ✔ | | `{banners, trending, new_releases, categories:[{id,name,slug,dramas}]}` |
| GET | /api/v1/dramas/search | ✔ | `q, category_id, status: ONGOING\|COMPLETED, sort: popular\|newest, page, limit` | list phim + meta |
| GET | /api/v1/dramas/{id} | ✔ | | phim + categories, tags, directors, actors, `is_favorited`, `continue_watching`, `related_dramas` |
| POST | /api/v1/dramas/{id}/favorite | ✔ | `{favorite?: bool}` (bỏ trống = đảo trạng thái) | `{is_favorited, likes_count}` |
| GET | /api/v1/users/me/favorites | ✔ | `page, limit` | list phim + meta |
| GET | /api/v1/dramas/{id}/episodes | ✔ | | list tập: `is_unlocked`, `video_url` (null nếu khoá) |
| POST | /api/v1/episodes/{id}/unlock | ✔ | | `{video_url, points_spent, already_unlocked, points_balance}`; 402 thiếu điểm; mở lại không trừ thêm |
| POST | /api/v1/history/progress | ✔ | `{drama_id, episode_id, watched_seconds, total_seconds}` | upsert theo (user, drama); `view_counted` |
| GET | /api/v1/history | ✔ | `page, limit` | `{drama, last_episode, watched_seconds, total_seconds, progress_percent, watched_at}` |
| DELETE | /api/v1/history/{drama_id} | ✔ | | `{deleted}` |
| DELETE | /api/v1/history | ✔ | | `{deleted}` |
| GET | /health | – | | |

Lượt xem (`views_count`) chỉ tăng khi đã xem ≥ 3 giây và mỗi lần chuyển sang một tập mới (không tăng khi báo tiến độ liên tục cùng một tập).

## Ví dụ

```json
POST /api/v1/auth/device-login
{ "code": 200, "message": "success", "data": {
  "user": {"id": 64, "device_id": "sample-device-0001", "nickname": "User_c016", "avatar_url": null,
           "points_balance": 0, "vip_status": false, "created_at": "2026-11-30T11:45:57+00:00"},
  "is_new_user": true, "access_token": "eyJ...", "refresh_token": "eyJ...", "token_type": "Bearer", "expires_in": 3600 } }

GET /api/v1/dramas/2/episodes   (tập khoá)
{ "code": 200, "message": "success", "meta": {"total": 30}, "data": [
  {"id": 25, "episode_number": 1, "is_free": true,  "unlock_points": 0,  "is_unlocked": true,  "video_url": "https://…mp4"},
  {"id": 30, "episode_number": 6, "is_free": false, "unlock_points": 20, "is_unlocked": false, "video_url": null} ] }

POST /api/v1/episodes/30/unlock   (không đủ điểm)  → HTTP 402
{ "code": 402, "message": "Not enough points", "data": {"needed": 20, "balance": 0} }
```

## Production

Đặt `JWT_SECRET` dài ≥ 32 ký tự; `CORS_ORIGINS`; chạy sau reverse proxy HTTPS. `ads/reward` hiện tin `transaction_id` do client gửi: để chống gian lận hãy bật server-side verification của AdMob/Unity (callback ký số) rồi gọi cùng hàm `reward_ad`. Thêm rate-limit ở proxy cho `/auth/device-login`. Migration: dùng `sql/schema.sql` làm baseline, về sau thêm Alembic nếu schema thay đổi.
