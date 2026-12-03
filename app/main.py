import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .core.config import get_settings
from .core.errors import AppError
from .openapi_docs import build_openapi
from .modules.auth.router import router as auth_router
from .modules.catalog.router import router as catalog_router
from .modules.history.router import router as history_router
from .modules.rewards.router import router as rewards_router
from .modules.users.router import router as users_router

log = logging.getLogger("drama")


def _err(code: int, message: str, data=None, http_status: int | None = None):
    return JSONResponse({"code": code, "message": message, "data": data}, status_code=http_status or code)


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="Short Drama API", version="1.0.0")
    origins = [o.strip() for o in s.cors_origins.split(",")]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(AppError)
    async def _app_error(_: Request, e: AppError):
        return _err(e.code, e.message, e.data, e.http_status)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, e: RequestValidationError):
        details = [{"field": ".".join(str(p) for p in x["loc"][1:]), "message": x["msg"]} for x in e.errors()]
        return _err(422, "Validation error", details)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, e: StarletteHTTPException):
        return _err(e.status_code, str(e.detail))

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, e: Exception):
        log.exception("unhandled error", exc_info=e)
        return _err(500, "Internal server error")

    @app.get("/health", tags=["system"])
    async def health():
        return {"code": 200, "message": "success", "data": {"status": "ok"}}

    for r in (auth_router, users_router, rewards_router, catalog_router, history_router):
        app.include_router(r, prefix="/api/v1")
    app.openapi = lambda: app.openapi_schema or setattr(app, "openapi_schema", build_openapi(app)) or app.openapi_schema  # type: ignore
    return app


app = create_app()
