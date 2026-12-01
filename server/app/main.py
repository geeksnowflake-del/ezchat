"""
EzChat FastAPI 服务端入口：初始化数据库、挂载路由并提供健康检查接口。
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import init_db, seed_initial_data
from app.routers import admin, auth, friends, messages, ws


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """应用启动时自动建表并初始化默认管理员与邀请码。"""
    await init_db()
    await seed_initial_data()
    yield


def create_app() -> FastAPI:
    """工厂函数：创建并装配 FastAPI 应用实例（便于测试复用）。"""
    settings = get_settings()
    app = FastAPI(
        title=f"{settings.app_name} API",
        version="0.1.0",
        description="私有化 AI 智能降噪与分级强提醒聊天应用服务端",
        lifespan=lifespan,
    )

    # 开放基础跨域，便于后续 Flutter Web / 本地调试访问
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/v1/health", tags=["系统"], summary="健康检查")
    async def health_check() -> dict[str, str]:
        return {"status": "ok", "app": settings.app_name, "version": "0.1.0"}

    app.include_router(auth.router)
    app.include_router(friends.router)
    app.include_router(messages.router)
    app.include_router(admin.router)
    app.include_router(ws.router)

    return app


app = create_app()
