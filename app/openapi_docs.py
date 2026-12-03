"""Builds the OpenAPI 3.1 document: FastAPI generates paths/requests, this module adds the
response envelope, typed `data` schemas, examples, error responses and the bearer scheme."""
from copy import deepcopy

from fastapi.openapi.utils import get_openapi

PUBLIC = {("post", "/api/v1/auth/device-login"), ("post", "/api/v1/auth/refresh"), ("get", "/health")}

S = lambda **kw: {"type": "string", **kw}           # noqa: E731
I = lambda **kw: {"type": "integer", **kw}          # noqa: E731
B = {"type": "boolean"}
DT = S(format="date-time")
NS = lambda **kw: {"type": ["string", "null"], **kw}  # noqa: E731


def ref(n):
    return {"$ref": f"#/components/schemas/{n}"}


def arr(n):
    return {"type": "array", "items": ref(n)}


SCHEMAS = {
    "Meta": {"type": "object", "properties": {"page": I(example=1), "limit": I(example=20), "total": I(example=100)}},
    "Envelope": {
        "type": "object", "required": ["code", "message"],
        "properties": {"code": I(example=200), "message": S(example="success"), "data": {}, "meta": ref("Meta")},
    },
    "ErrorEnvelope": {
        "type": "object", "required": ["code", "message"],
        "properties": {"code": I(example=400), "message": S(example="Error message"), "data": {"description": "Optional details"}},
    },
    "User": {"type": "object", "properties": {
        "id": I(example=64), "device_id": S(), "nickname": S(example="User_c016"), "avatar_url": NS(),
        "gender": {"type": ["string", "null"], "enum": ["male", "female", "other", None]}, "bio": NS(),
        "points_balance": I(example=120), "vip_status": B, "vip_until": {"type": ["string", "null"], "format": "date-time"},
        "created_at": DT}},
    "LoginResult": {"type": "object", "properties": {
        "user": ref("User"), "is_new_user": B, "access_token": S(), "refresh_token": S(),
        "token_type": S(example="Bearer"), "expires_in": I(example=3600, description="Access token lifetime (s)")}},
    "Tokens": {"type": "object", "properties": {
        "access_token": S(), "refresh_token": S(), "token_type": S(example="Bearer"), "expires_in": I(example=3600)}},
    "PointsSummary": {"type": "object", "properties": {
        "points_balance": I(example=120), "total_earned": I(example=300), "total_spent": I(example=180)}},
    "PointTransaction": {"type": "object", "properties": {
        "id": I(), "amount": I(example=-20, description="+ earned / - spent"),
        "type": S(enum=["DAILY_CHECKIN", "WATCH_AD", "UNLOCK_EPISODE", "ADMIN_ADJUST"]),
        "reference_id": NS(), "description": NS(), "balance_after": I(), "created_at": DT}},
    "CheckinDay": {"type": "object", "properties": {
        "day": I(minimum=1, maximum=7), "points": I(), "status": S(enum=["CLAIMED", "AVAILABLE", "UPCOMING"])}},
    "CheckinStatus": {"type": "object", "properties": {
        "checked_in_today": B, "current_streak": I(description="0 when the streak was broken"),
        "next_day": {"type": ["integer", "null"], "description": "Day claimable now; null if already checked in"},
        "today_reward": {"type": ["integer", "null"]}, "rewards": arr("CheckinDay"),
        "server_date": S(format="date", description="Local date (UTC+7)"), "timezone": S(example="UTC+7")}},
    "CheckinResult": {"type": "object", "properties": {
        "day": I(), "points_earned": I(), "current_streak": I(), "points_balance": I(), "transaction_id": I()}},
    "AdRewardResult": {"type": "object", "properties": {
        "points_earned": I(description="0 when `duplicate` is true"), "duplicate": B, "points_balance": I(),
        "ads_today": {"type": ["integer", "null"]}, "ads_remaining_today": {"type": ["integer", "null"]}}},
    "DramaCard": {"type": "object", "properties": {
        "id": I(), "title": S(), "slug": S(), "cover_vertical_url": NS(description="9:16 poster"),
        "cover_horizontal_url": NS(), "release_year": {"type": ["integer", "null"]},
        "status": S(enum=["ONGOING", "COMPLETED"]), "total_episodes": I(), "views_count": I(), "likes_count": I(),
        "rating": {"type": "number"}, "is_hot": B, "is_recommended": B}},
    "NamedRef": {"type": "object", "properties": {"id": I(), "name": S(), "slug": S()}},
    "ContinueWatching": {"type": ["object", "null"], "properties": {
        "episode_id": I(), "episode_number": I(), "episode_title": NS(), "watched_seconds": I(),
        "total_seconds": I(), "updated_at": DT}},
    "DramaDetail": {"allOf": [ref("DramaCard"), {"type": "object", "properties": {
        "description": NS(), "categories": arr("NamedRef"), "tags": arr("NamedRef"),
        "directors": {"type": "array", "items": S()}, "actors": {"type": "array", "items": S()},
        "is_favorited": B, "continue_watching": ref("ContinueWatching"), "related_dramas": arr("DramaCard")}}]},
    "DiscoverCategory": {"type": "object", "properties": {
        "id": I(), "name": S(), "slug": S(), "dramas": {**arr("DramaCard"), "description": "Up to 8 dramas"}}},
    "Discover": {"type": "object", "properties": {
        "banners": arr("DramaCard"), "trending": arr("DramaCard"), "new_releases": arr("DramaCard"),
        "categories": arr("DiscoverCategory")}},
    "Episode": {"type": "object", "properties": {
        "id": I(), "drama_id": I(), "episode_number": I(), "title": NS(), "duration_seconds": I(),
        "thumbnail_url": NS(), "is_free": B, "unlock_points": I(), "views_count": I(),
        "is_unlocked": B, "video_url": NS(description="HLS/MP4 URL. null while the episode is locked")}},
    "UnlockResult": {"type": "object", "properties": {
        "episode_id": I(), "video_url": S(), "points_spent": I(), "already_unlocked": B, "points_balance": I()}},
    "FavoriteResult": {"type": "object", "properties": {"is_favorited": B, "likes_count": I()}},
    "ProgressResult": {"type": "object", "properties": {
        "drama_id": I(), "episode_id": I(), "watched_seconds": I(), "total_seconds": I(),
        "view_counted": B}},
    "HistoryItem": {"type": "object", "properties": {
        "drama": {"type": "object", "properties": {"id": I(), "title": S(), "cover_vertical_url": NS(), "total_episodes": I()}},
        "last_episode": {"type": "object", "properties": {"id": I(), "episode_number": I(), "title": NS()}},
        "watched_seconds": I(), "total_seconds": I(), "progress_percent": {"type": "number", "example": 25.0},
        "watched_at": DT}},
    "Deleted": {"type": "object", "properties": {"deleted": I()}},
}

# (method, path) -> (tag, summary, description, data schema, is_list/paginated, extra error codes)
OPS = {
    ("post", "/api/v1/auth/device-login"): ("Auth", "Đăng nhập / đăng ký bằng device_id",
        "Chưa có `device_id` → tạo user mới (`User_xxxx`, 0 điểm). Đã có → cập nhật `last_login_at`. Trả về cặp JWT.", "LoginResult", None, [422]),
    ("post", "/api/v1/auth/refresh"): ("Auth", "Đổi refresh token lấy access token mới", "Dùng khi access token hết hạn (401).", "Tokens", None, [401, 422]),
    ("get", "/api/v1/users/me"): ("User", "Hồ sơ cá nhân", "Gồm số dư điểm và trạng thái VIP.", "User", None, [401]),
    ("patch", "/api/v1/users/me"): ("User", "Cập nhật hồ sơ", "Chỉ gửi các trường cần đổi.", "User", None, [401, 422]),
    ("get", "/api/v1/points/summary"): ("Points", "Tổng quan điểm", "Số dư, tổng đã kiếm, tổng đã tiêu.", "PointsSummary", None, [401]),
    ("get", "/api/v1/points/transactions"): ("Points", "Lịch sử biến động điểm", "Mới nhất trước; có thể lọc theo `type`.", "PointTransaction", "list", [401, 422]),
    ("get", "/api/v1/checkin/status"): ("Check-in", "Trạng thái điểm danh 7 ngày",
        "Ngày tính theo UTC+7. Bỏ lỡ 1 ngày → chuỗi về 0; sau ngày 7 quay lại ngày 1.", "CheckinStatus", None, [401]),
    ("post", "/api/v1/checkin"): ("Check-in", "Điểm danh hôm nay", "Cộng điểm theo ngày trong chuỗi và ghi `point_transactions`. 409 nếu đã điểm danh.", "CheckinResult", None, [401, 409]),
    ("post", "/api/v1/ads/reward"): ("Check-in", "Nhận điểm sau khi xem quảng cáo",
        "Idempotent theo (`ad_network`,`transaction_id`): gửi lại trả `duplicate:true`, 0 điểm. Tối đa 10 lượt/ngày (UTC+7), cách nhau ≥ 30 giây; vi phạm → 429 kèm `data.retry_after_seconds`.",
        "AdRewardResult", None, [401, 409, 422, 429]),
    ("get", "/api/v1/discover"): ("Discover", "Dữ liệu trang Khám phá", "Banners, trending, mới cập nhật, thể loại kèm tối đa 8 phim. Cache server 60 giây.", "Discover", None, [401]),
    ("get", "/api/v1/dramas/search"): ("Discover", "Tìm kiếm & lọc phim", "Tìm theo tên, lọc thể loại/trạng thái, sắp xếp `popular|newest`.", "DramaCard", "list", [401, 422]),
    ("get", "/api/v1/dramas/{drama_id}"): ("Drama", "Chi tiết phim",
        "Thể loại, tag, đạo diễn/diễn viên, `is_favorited`, tập đang xem dở và phim liên quan.", "DramaDetail", None, [401, 404]),
    ("get", "/api/v1/dramas/{drama_id}/episodes"): ("Drama", "Danh sách tập kèm trạng thái mở khoá",
        "`video_url` chỉ có với tập miễn phí / đã mở khoá / user VIP.", "Episode", "list_all", [401, 404]),
    ("post", "/api/v1/episodes/{episode_id}/unlock"): ("Drama", "Mở khoá tập bằng điểm",
        "Trừ `unlock_points` trong một transaction (khoá dòng user). Mở lại tập đã mở / tập miễn phí không trừ. 402 nếu thiếu điểm (`data:{needed,balance}`).",
        "UnlockResult", None, [401, 402, 404]),
    ("post", "/api/v1/dramas/{drama_id}/favorite"): ("Drama", "Yêu thích / bỏ yêu thích",
        "Body rỗng = đảo trạng thái. `{\"favorite\": true|false}` để đặt cụ thể (idempotent).", "FavoriteResult", None, [401, 404]),
    ("get", "/api/v1/users/me/favorites"): ("User", "Tủ phim yêu thích", "Mới thêm trước.", "DramaCard", "list", [401]),
    ("post", "/api/v1/history/progress"): ("History", "Lưu tiến độ xem",
        "Upsert theo (user, drama). Tăng `views_count` khi xem ≥ 3 giây và chuyển sang tập mới. 403 nếu tập còn khoá.", "ProgressResult", None, [401, 403, 404, 422]),
    ("get", "/api/v1/history"): ("History", "Lịch sử đã xem", "Sắp xếp theo `watched_at` giảm dần.", "HistoryItem", "list", [401]),
    ("delete", "/api/v1/history/{drama_id}"): ("History", "Xoá lịch sử một bộ phim", "", "Deleted", None, [401]),
    ("delete", "/api/v1/history"): ("History", "Xoá toàn bộ lịch sử", "", "Deleted", None, [401]),
}

ERR_MSG = {401: "Missing bearer token", 402: "Not enough points", 403: "Episode is locked", 404: "Not found",
           409: "Already checked in today", 422: "Validation error", 429: "Daily ad reward limit reached"}
ERR_DESC = {401: "Thiếu / sai / hết hạn token", 402: "Không đủ điểm", 403: "Không được phép (tập bị khoá)",
            404: "Không tìm thấy", 409: "Trùng lặp", 422: "Dữ liệu không hợp lệ", 429: "Vượt giới hạn"}

DESCRIPTION = """\
API cho ứng dụng xem **phim drama ngắn**.

**Response chuẩn:** `{ "code": 200, "message": "success", "data": ..., "meta": {"page","limit","total"} }`. \
HTTP status luôn trùng `code`.

**Xác thực:** gọi `POST /auth/device-login` với `device_id` → nhận `access_token` (1 giờ) và `refresh_token` (30 ngày). \
Gửi `Authorization: Bearer <access_token>`; khi 401 thì gọi `/auth/refresh`.

**Điểm:** mọi biến động đi qua một transaction có khoá dòng user; điểm danh và giới hạn quảng cáo tính theo UTC+7.
"""


def build_openapi(app) -> dict:
    spec = get_openapi(title="Short Drama API", version="1.0.0", description=DESCRIPTION, routes=app.routes)
    spec["servers"] = [{"url": "http://localhost:8000", "description": "Local"}]
    comps = spec.setdefault("components", {})
    comps["schemas"] = {**SCHEMAS}  # drops FastAPI's HTTPValidationError; request schemas re-added below
    comps["securitySchemes"] = {"bearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}}
    req_schemas = {k: v for k, v in get_openapi(title="x", version="0", routes=app.routes).get("components", {}).get("schemas", {}).items()
                   if k not in ("HTTPValidationError", "ValidationError")}
    comps["schemas"].update(req_schemas)

    tags = []
    for path, item in spec["paths"].items():
        for method, op in item.items():
            key = (method, path)
            if key not in OPS:
                op["tags"] = ["System"]
                op["summary"] = "Health check"
                op["responses"] = {"200": {"description": "OK"}}
                continue
            tag, summary, desc, data_name, kind, errors = OPS[key]
            if tag not in tags:
                tags.append(tag)
            op.update(tags=[tag], summary=summary, description=desc)
            op.pop("operationId", None)
            data = ref(data_name)
            schema_data = {"type": "array", "items": data} if kind else data
            props = {"data": schema_data}
            if kind in ("list", "list_all"):
                props["meta"] = ref("Meta")
            op["responses"] = {"200": {"description": "Success", "content": {"application/json": {"schema": {
                "allOf": [ref("Envelope"), {"type": "object", "properties": props}]}}}}}
            for code in errors:
                example = {"code": code, "message": ERR_MSG[code], "data": None}
                op["responses"][str(code)] = {"description": ERR_DESC[code], "content": {"application/json": {
                    "schema": ref("ErrorEnvelope"), "example": example}}}
            if key in PUBLIC:
                op["security"] = []
            else:
                op["security"] = [{"bearerAuth": []}]
            for p in op.get("parameters", []):
                if p["name"] == "drama_id" or p["name"] == "episode_id":
                    p["description"] = "ID số nguyên"
    spec["tags"] = [{"name": t} for t in tags + ["System"]]
    # POST /dramas/{id}/favorite body is optional
    fav = spec["paths"].get("/api/v1/dramas/{drama_id}/favorite", {}).get("post")
    if fav and "requestBody" in fav:
        fav["requestBody"]["required"] = False
    return deepcopy(spec)
