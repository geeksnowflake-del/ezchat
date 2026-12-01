"""统一导出所有 ORM 模型，供数据库初始化自动建表使用。"""

from app.models.ai import (
    AiEvaluationLog,
    AiPermission,
    PendingNotification,
    SystemSetting,
    WebPushSubscription,
)
from app.models.friend import FriendRequest, Friendship
from app.models.message import Message
from app.models.user import InviteCode, User, UserDevice

__all__ = [
    "AiEvaluationLog",
    "AiPermission",
    "FriendRequest",
    "Friendship",
    "InviteCode",
    "Message",
    "PendingNotification",
    "SystemSetting",
    "User",
    "UserDevice",
    "WebPushSubscription",
]
