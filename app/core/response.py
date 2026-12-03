from typing import Any

from fastapi.responses import JSONResponse


def ok(data: Any = None, *, message: str = "success", meta: dict | None = None, status: int = 200):
    body: dict[str, Any] = {"code": status, "message": message, "data": data}
    if meta is not None:
        body["meta"] = meta
    return JSONResponse(body, status_code=status)


def page_meta(page: int, limit: int, total: int) -> dict:
    return {"page": page, "limit": limit, "total": total}
