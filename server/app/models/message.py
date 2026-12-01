"""
聊天消息数据表模型：
原生预留 msg_type 与 payload_json 扩展位，后续升级发图片/文件/语音无需重构表结构；
同时包含 is_ai_reply 标记，用于前端展示角标并杜绝两个 AI 互相回复死循环。
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, utc_now


class Message(Base):
    """一对一单聊消息表（云端全量持久化，支持多设备与换机同步）。"""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 规范化会话键（如 "3_8"），无论谁发给谁都共用同一个键，大幅提升历史查询速度
    conversation_key: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    sender_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    receiver_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # 消息类型扩展位：当前实现 text，未来扩展 image / file / audio / video
    msg_type: Mapped[str] = mapped_column(String(16), default="text", nullable=False)
    # 文本正文或富媒体摘要（如未来文件消息存 "[文件] 报告.pdf" 方便搜索与通知预览）
    content_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # 结构化扩展荷载（JSON 字符串）：当前文本消息为 "{}"，未来存放文件 URL/大小/MIME 等
    payload_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    # 是否为 AI 自动代回的消息：为 True 时绝不再触发对方 AI 判断与回复
    is_ai_reply: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True
    )
