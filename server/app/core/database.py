"""
数据库连接模块：使用异步 SQLAlchemy + aiosqlite 操作单文件 SQLite，
并在每次建连时自动开启 WAL 模式与外键约束，兼顾 2C2G 低内存与并发稳定性。
"""

from collections.abc import AsyncGenerator
from datetime import datetime, timezone

from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.core.config import get_settings


class Base(DeclarativeBase):
    """所有 ORM 数据表的公共基类。"""


def utc_now() -> datetime:
    """返回统一 UTC 当前时间，避免跨时区混乱。"""
    return datetime.now(timezone.utc)


def create_engine_and_sessionmaker(
    database_url: str | None = None,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """创建异步数据库引擎与会话工厂（测试时可传入独立临时库路径）。"""
    url = database_url or get_settings().sqlalchemy_database_url()
    # 本地文件 SQLite 使用 NullPool：每次事务结束立刻释放 aiosqlite 后台线程，避免退出阻塞与锁争用
    engine_kwargs: dict[str, object] = {"echo": False, "future": True}
    if ":memory:" not in url:
        engine_kwargs["poolclass"] = NullPool
    engine = create_async_engine(url, **engine_kwargs)

    # SQLite 连接建立时开启 WAL 模式（大幅提升读写并发）和外键约束
    @event.listens_for(engine.sync_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA busy_timeout=5000;")
        cursor.close()

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    return engine, session_factory


engine, AsyncSessionLocal = create_engine_and_sessionmaker()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI 依赖注入：为每个 HTTP 请求提供独立的异步数据库会话。"""
    async with AsyncSessionLocal() as session:
        yield session


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """返回异步会话工厂，供 WebSocket 等长连接按消息开启短事务（便于测试替换）。"""
    return AsyncSessionLocal


async def init_db(target_engine: AsyncEngine | None = None) -> None:
    """启动时自动创建所有尚未存在的数据表。"""
    # 导入 models 包，确保所有 ORM 表都注册到 Base.metadata 中
    import app.models  # noqa: F401

    active_engine = target_engine or engine
    async with active_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def seed_initial_data(
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> None:
    """首次启动时自动初始化管理员账号与默认可重复使用的邀请码。"""
    from app.core.security import hash_password
    from app.models.ai import AiPermission
    from app.models.user import InviteCode, User

    settings = get_settings()
    factory = session_factory or AsyncSessionLocal

    async with factory() as session:
        # 1. 若不存在管理员，则按 .env 配置创建初始管理员
        admin_result = await session.execute(
            select(User).where(User.role == "admin").limit(1)
        )
        if admin_result.scalar_one_or_none() is None:
            admin_user = User(
                username=settings.admin_username,
                nickname="系统管理员",
                password_hash=hash_password(settings.admin_password),
                role="admin",
                invite_code_used="SYSTEM_INIT",
                is_active=True,
            )
            session.add(admin_user)
            await session.flush()
            session.add(
                AiPermission(
                    user_id=admin_user.id,
                    ai_judge_enabled=True,
                    auto_reply_granted=True,
                )
            )

        # 2. 若尚无任何邀请码，则创建默认可重复使用的邀请码
        code_result = await session.execute(select(InviteCode).limit(1))
        if code_result.scalar_one_or_none() is None:
            session.add(
                InviteCode(
                    code=settings.default_invite_code,
                    note="系统默认邀请码（可重复使用）",
                    is_active=True,
                )
            )

        await session.commit()
