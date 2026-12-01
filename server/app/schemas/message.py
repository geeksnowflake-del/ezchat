"""
聊天消息相关的请求与响应数据契约。
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class SendMessageRequest(BaseModel):
    """发送消息入参（当前仅开放 text，字段结构已为未来文件/图片消息留好扩展位）。"""

    receiver_id: int = Field(gt=0, description="接收方用户 ID")
    msg_type: Literal["text"] = Field(default="text", description="消息类型（当前仅支持 text）")
    content_text: str = Field(min_length=1, max_length=4000, description="文本消息正文")
    payload: dict[str, Any] = Field(default_factory=dict, description="未来富媒体/文件扩展荷载")
    client_msg_id: str | None = Field(
        default=None, max_length=128, description="客户端本地临时消息 ID（用于回执去重）"
    )


class MessageItemResponse(BaseModel):
    """单条消息标准返回结构（HTTP 与 WebSocket 共用）。"""

    id: int
    conversation_key: str
    sender_id: int
    receiver_id: int
    msg_type: str
    content_text: str
    payload: dict[str, Any]
    is_ai_reply: bool
    is_read: bool
    created_at: datetime
    client_msg_id: str | None = None


class MessageHistoryResponse(BaseModel):
    """会话历史分页返回（按时间从旧到新排列，便于界面直接渲染）。"""

    items: list[MessageItemResponse]
    has_more: bool


class MessageSyncResponse(BaseModel):
    """断线重连/多端全量增量同步返回。"""

    items: list[MessageItemResponse]
    latest_id: int
    has_more: bool


class MarkReadResponse(BaseModel):
    """标记会话已读的返回结果。"""

    friend_id: int
    marked_count: int
