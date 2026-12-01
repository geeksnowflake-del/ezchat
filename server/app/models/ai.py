"""
AI 权限双开关与系统配置数据表模型（M1 预先建表，便于 M3 平滑衔接）。
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, utc_now


class AiPermission(Base):
    """每个用户的 AI 审批状态与客户端个人开关表。"""

    __tablename__ = "ai_permissions"

    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # 服务端审批状态：none / pending / approved / rejected / revoked
    approval_status: Mapped[str] = mapped_column(String(16), default="none", nullable=False)
    reject_reason: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    # 仅在 approval_status == "approved" 时，以下客户端开关才会生效
    client_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    fullscreen_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    auto_reply_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    auto_reply_persona: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class SystemSetting(Base):
    """服务端动态配置键值对表（存 OpenAI 接口、模型、提示词等，改完即生效）。"""

    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
