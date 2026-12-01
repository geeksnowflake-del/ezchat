"""
AI 权限双开关、系统配置、AI 评估日志、离线补发提醒与 Safari Web Push 订阅表模型。
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, utc_now


class AiPermission(Base):
    """用户 AI 权限分层控制表（对无自动回复权限用户彻底隐藏 AI 存在）。"""

    __tablename__ = "ai_permissions"

    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # 仅管理员在 WebUI 开关：控制 AI 重要度判断与强提醒，客户端本地不显示该开关
    ai_judge_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # 仅管理员在 WebUI 开关：是否授予 AI 自动回复权限（False 时客户端彻底隐藏 AI 入口）
    auto_reply_granted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # 仅 auto_reply_granted=True 时，客户端才显示并允许用户自由开关
    auto_reply_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    auto_reply_persona: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # 常规通知偏好：是否允许紧急提醒使用全屏强提醒（默认开启，不暴露 AI 概念）
    fullscreen_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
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


class AiEvaluationLog(Base):
    """AI 评估审计与排错日志：方便管理员查看为何某批消息被判为普通/重要/紧急。"""

    __tablename__ = "ai_evaluation_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_key: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    target_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    trigger_message_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    model_used: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    reasoning_effort: Mapped[str] = mapped_column(String(16), default="none", nullable=False)
    level: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    auto_reply_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_fallback: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True
    )


class PendingNotification(Base):
    """离线高优提醒暂存表：设备短暂断网（如进电梯）时暂存，重连后自动补发。"""

    __tablename__ = "pending_notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sender_id: Mapped[int] = mapped_column(Integer, nullable=False)
    sender_name: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    level: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    preview: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    message_id: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    delivered: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class WebPushSubscription(Base):
    """Safari / 浏览器 Web Push 订阅凭证表（为 M5 免费苹果网页锁屏推送预留）。"""

    __tablename__ = "web_push_subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    device_id: Mapped[str] = mapped_column(String(128), nullable=False)
    endpoint: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    p256dh: Mapped[str] = mapped_column(String(255), nullable=False)
    auth: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
