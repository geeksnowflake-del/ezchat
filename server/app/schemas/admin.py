"""
管理员后台（M1 阶段：登录、邀请码、用户列表、重置密码）数据契约。
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AdminLoginRequest(BaseModel):
    """管理员登录入参。"""

    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class InviteCodeCreateRequest(BaseModel):
    """新增可重复使用邀请码入参。"""

    code: str = Field(min_length=2, max_length=64, description="邀请码内容")
    note: str = Field(default="", max_length=255, description="备注用途")


class InviteCodeUpdateRequest(BaseModel):
    """修改邀请码状态或备注入参。"""

    note: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None


class InviteCodeResponse(BaseModel):
    """邀请码信息返回。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    note: str
    is_active: bool
    used_count: int
    created_at: datetime


class AdminUserItemResponse(BaseModel):
    """管理员视角的用户列表项（含邀请码来源、AI 通知判断开关与 AI 自动回复权限）。"""

    id: int
    username: str
    nickname: str
    role: str
    invite_code_used: str
    is_active: bool
    ai_judge_enabled: bool
    auto_reply_granted: bool
    auto_reply_enabled: bool
    fullscreen_enabled: bool
    created_at: datetime


class ResetPasswordRequest(BaseModel):
    """管理员重置用户密码入参（留空则自动生成 12 位随机临时密码）。"""

    new_password: str | None = Field(default=None, min_length=6, max_length=128)


class ResetPasswordResponse(BaseModel):
    """管理员重置密码后返回的新密码（由管理员发给亲友，登录后自行修改）。"""

    user_id: int
    username: str
    temporary_password: str
    message: str
