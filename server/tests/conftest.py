"""
Pytest 测试夹具：为每个测试用例创建完全隔离的临时 SQLite 数据库，
避免测试数据污染本地开发库。
"""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import (
    create_engine_and_sessionmaker,
    get_db,
    init_db,
    seed_initial_data,
)
from app.main import create_app


@pytest_asyncio.fixture
async def client(tmp_path: Path) -> AsyncGenerator[AsyncClient, None]:
    """创建挂载临时数据库的 FastAPI 异步测试客户端。"""
    db_file = tmp_path / "test_ezchat.db"
    test_engine, test_session_factory = create_engine_and_sessionmaker(
        f"sqlite+aiosqlite:///{db_file}"
    )
    await init_db(test_engine)
    await seed_initial_data(test_session_factory)

    app = create_app()

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with test_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    await test_engine.dispose()
