"""
应用配置模块：统一从项目根目录的 .env 文件或环境变量读取配置。
严禁在业务代码中硬编码密钥或数据库路径。
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# 项目根目录（server/ 的上一级目录）
PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """服务端运行时配置，支持通过环境变量覆盖（便于测试与 Docker 部署）。"""

    app_name: str = "EzChat"
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # SQLite 数据库路径，支持相对路径（相对项目根目录）或绝对路径
    database_path: str = "./data/ezchat.db"

    # JWT 登录凭证配置
    jwt_secret: str = "dev-only-change-me-in-production-32bytes"
    jwt_expire_days: int = 30

    # OpenAI API Key 加密密钥（留空时自动基于 jwt_secret 派生）
    api_key_encryption_key: str = ""

    # 首次启动自动初始化的管理员账号与默认可重复使用邀请码
    admin_username: str = "admin"
    admin_password: str = "admin123456"
    default_invite_code: str = "EZCHAT2026"

    # 同一账号最多允许同时在线的设备数量
    max_devices_per_user: int = 5

    # SSL 证书配置（本地开发留空走 HTTP；部署时填入服务器现有证书走 HTTPS）
    ssl_certfile: str = ""
    ssl_keyfile: str = ""

    # 免费 Web Push (VAPID) 联系名片（苹果推送要求标准公网邮箱或 https 地址，不可用 .local）
    vapid_subject: str = "mailto:geeksnowflake@gmail.com"

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def resolved_database_path(self) -> Path:
        """返回解析后的数据库绝对路径，并自动确保父目录存在。"""
        path = Path(self.database_path)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def sqlalchemy_database_url(self) -> str:
        """生成 SQLAlchemy 异步 SQLite 连接串。"""
        if self.database_path == ":memory:":
            return "sqlite+aiosqlite:///:memory:"
        return f"sqlite+aiosqlite:///{self.resolved_database_path()}"


@lru_cache
def get_settings() -> Settings:
    """获取缓存后的配置单例。"""
    return Settings()
