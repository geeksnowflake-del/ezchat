"""
Pytest 测试夹具：为每个测试用例创建完全隔离的临时 SQLite 数据库，
同时覆盖 HTTP 的 get_db、WebSocket 的 get_session_factory 以及 AI 防抖协调器的会话工厂。
"""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import (
    create_engine_and_sessionmaker,
    get_db,
    get_session_factory,
    init_db,
    seed_initial_data,
)
from app.main import create_app
from app.services import chat_service
from app.services.ai_evaluator import ai_coordinator
from app.services.ws_manager import ws_manager


@pytest_asyncio.fixture
async def test_app(tmp_path: Path) -> AsyncGenerator[FastAPI, None]:
    """构建挂载独立临时 SQLite 的 FastAPI 应用实例（HTTP、WS 与 AI 后台任务共用）。"""
    ws_manager.reset_for_tests()
    ai_coordinator.reset_for_tests()

    db_file = tmp_path / "test_ezchat.db"
    test_engine, test_session_factory = create_engine_and_sessionmaker(
        f"sqlite+aiosqlite:///{db_file}"
    )
    await init_db(test_engine)
    await seed_initial_data(test_session_factory)

    ai_coordinator.set_session_factory_provider(lambda: test_session_factory)
    chat_service.register_message_created_hook(ai_coordinator.on_message_created)

    app = create_app()

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with test_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_session_factory] = lambda: test_session_factory

    yield app

    chat_service.register_message_created_hook(None)
    ai_coordinator.reset_for_tests()
    ws_manager.reset_for_tests()
    await test_engine.dispose()


@pytest_asyncio.fixture
async def client(test_app: FastAPI) -> AsyncGenerator[AsyncClient, None]:
    """创建挂载临时数据库的异步 HTTP 测试客户端。"""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
