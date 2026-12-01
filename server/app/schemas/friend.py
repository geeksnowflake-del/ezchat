"""
好友搜索、好友申请与好友列表数据契约。
"""

from datetime import datetime

from pydantic import BaseModel, Field


class UserSearchItemResponse(BaseModel):
    """搜索用户结果项，附带当前关系状态方便客户端展示对应按钮。"""

    id: int
    username: str
    nickname: str
    is_friend: bool
    has_pending_outgoing: bool
    has_pending_incoming: bool


class FriendRequestCreateRequest(BaseModel):
    """发起好友申请入参。"""

    target_username: str = Field(min_length=1, max_length=32, description="对方登录账号")
    message: str = Field(default="", max_length=200, description="验证附言（选填）")


class FriendRequestItemResponse(BaseModel):
    """好友申请详情项（供“收到的申请”与“发出的申请”列表复用）。"""

    id: int
    from_user_id: int
    from_username: str
    from_nickname: str
    to_user_id: int
    to_username: str
    to_nickname: str
    message: str
    status: str
    created_at: datetime
    updated_at: datetime


class FriendRequestListResponse(BaseModel):
    """好友申请汇总响应，包含未处理的收到请求数量（用于小红点提示）。"""

    pending_incoming_count: int
    incoming: list[FriendRequestItemResponse]
    outgoing: list[FriendRequestItemResponse]


class FriendItemResponse(BaseModel):
    """好友列表项（附带未读消息数与最近一条消息预览）。"""

    friend_id: int
    username: str
    nickname: str
    became_friends_at: datetime
    unread_count: int = 0
    last_message_preview: str | None = None
    last_message_at: datetime | None = None
