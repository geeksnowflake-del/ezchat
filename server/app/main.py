"""
EzChat FastAPI 服务端入口：初始化数据库、挂载 AI 防抖钩子、路由与零构建管理员 WebUI。
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.core.database import engine, init_db, seed_initial_data
from app.routers import admin, ai_user, auth, friends, messages, push, ws
from app.services import chat_service
from app.services.ai_evaluator import ai_coordinator

ADMIN_STATIC_DIR = Path(__file__).resolve().parent / "static" / "admin"
WEB_APP_STATIC_DIR = Path(__file__).resolve().parent / "static" / "app"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """应用启动时自动建表、初始化管理员与邀请码，并挂载消息 AI 评估钩子。"""
    await init_db()
    await seed_initial_data()
    chat_service.register_message_created_hook(ai_coordinator.on_message_created)
    yield
    chat_service.register_message_created_hook(None)
    await ai_coordinator.shutdown()
    await engine.dispose()


def create_app(*, enable_lifespan: bool = True) -> FastAPI:
    """工厂函数：创建并装配 FastAPI 应用实例（测试时可关闭默认 lifespan 避免触碰开发库）。"""
    settings = get_settings()
    app = FastAPI(
        title=f"{settings.app_name} API",
        version="0.3.0",
        description="私有化 AI 智能降噪与分级强提醒聊天应用服务端",
        lifespan=lifespan if enable_lifespan else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/v1/health", tags=["系统"], summary="健康检查")
    async def health_check() -> dict[str, str]:
        return {"status": "ok", "app": settings.app_name, "version": "0.3.0"}

    @app.get("/", include_in_schema=False)
    async def root_redirect() -> RedirectResponse:
        return RedirectResponse(url="/admin/")

    app.include_router(auth.router)
    app.include_router(friends.router)
    app.include_router(messages.router)
    app.include_router(ai_user.router)
    app.include_router(push.router)
    app.include_router(admin.router)
    app.include_router(ws.router)

    # 挂载零构建管理员 WebUI 静态页（访问 /admin/）
    if ADMIN_STATIC_DIR.exists():
        app.mount(
            "/admin",
            StaticFiles(directory=str(ADMIN_STATIC_DIR), html=True),
            name="admin_ui",
        )

    # 挂载预编译后的 Flutter Web 苹果 Safari 网页端（访问 /app/，部署免编译）
    if WEB_APP_STATIC_DIR.exists():
        app.mount(
            "/app",
            StaticFiles(directory=str(WEB_APP_STATIC_DIR), html=True),
            name="flutter_web_app",
        )

    return app


app = create_app()
