"""FastAPI 入口。开发：uvicorn app.main:app --reload --port 8000"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import api_router
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.request_limits import RequestBodyLimitMiddleware
from app.db.session import get_session_factory
from app.services.verification_service import cleanup_retained_materials

logger = logging.getLogger("aoxiang")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logging.basicConfig(
            level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
        )
        try:
            factory = get_session_factory(settings.database_url)
            async with factory() as session:
                result = await cleanup_retained_materials(session, settings)
            logger.info(
                "认证材料启动清理完成 expired_requests=%s deleted_materials=%s deleted_users=%s",
                result.expired_requests,
                result.deleted_materials,
                result.deleted_users,
            )
        except Exception as exc:
            # 不输出异常链，避免底层 OSError 将私有材料路径带入日志。
            logger.error(
                "认证材料启动清理失败 error_type=%s；请确认数据库迁移和私有存储配置",
                type(exc).__name__,
            )
        yield

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="西北工业大学二手教材交易平台 API",
        lifespan=lifespan,
    )
    # 测试注入独立 Settings
    app.dependency_overrides[get_settings] = lambda: settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(
        RequestBodyLimitMiddleware,
        max_body_bytes=settings.max_request_body_bytes,
    )

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else None
        message = "请求参数不合法"
        if first:
            location = ".".join(str(part) for part in first.get("loc", ()) if part != "body")
            detail = first.get("msg", "参数不合法")
            message = f"{location}：{detail}" if location else str(detail)
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "validation_error", "message": message}},
        )

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
        del request, exc
        return JSONResponse(
            status_code=409,
            content={
                "error": {
                    "code": "conflict",
                    "message": "数据已存在或与当前状态冲突",
                }
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        del request
        message = exc.detail if isinstance(exc.detail, str) else "请求处理失败"
        code = "upload_too_large" if exc.status_code == 413 else "http_error"
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": code, "message": message}},
        )

    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=str(upload_dir)), name="uploads")

    app.include_router(api_router, prefix="/api/v1")

    @app.get("/api/v1/health", tags=["系统"])
    async def health() -> dict:
        return {"status": "ok", "app": settings.app_name, "env": settings.app_env}

    return app


app = create_app()
