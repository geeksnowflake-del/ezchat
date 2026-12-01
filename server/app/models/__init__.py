"""统一导出所有 ORM 模型，供数据库初始化自动建表使用。"""

from app.models.ai import AiPermission, SystemSetting
from app.models.friend import FriendRequest, Friendship
from app.models.message import Message
from app.models.user import InviteCode, User, UserDevice

__all__ = [
    "AiPermission",
    "FriendRequest",
    "Friendship",
    "InviteCode",
    "Message",
    "SystemSetting",
    "User",
    "UserDevice",
]
