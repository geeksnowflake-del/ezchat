"""
认证与多设备管理相关的请求/响应数据结构定义。
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    """用户注册入参：账号、密码、必填邀请码（可重复使用）。"""

    username: str = Field(
        min_length=3,
        max_length=32,
        pattern=r"^[a-zA-Z0-9_]+$",
        description="登录账号，3~32位字母/数字/下划线",
    )
    password: str = Field(min_length=6, max_length=128, description="登录密码，至少6位")
    invite_code: str = Field(min_length=1, max_length=64, description="必填邀请码")
    nickname: str | None = Field(default=None, max_length=64, description="可选显示昵称")


class LoginRequest(BaseModel):
    """用户登录入参：支持传入设备标识，实现多设备同时在线。"""

    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)
    device_id: str = Field(default="default-device", min_length=1, max_length=128)
    device_name: str = Field(default="默认设备", max_length=128)
    platform: str = Field(default="android", max_length=32)


class UserProfileResponse(BaseModel):
    """当前用户对外公开资料（严禁包含 password_hash）。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    nickname: str
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    """登录/刷新会话成功后的统一返回。"""

    access_token: str
    token_type: str = "bearer"
    device_id: str
    user: UserProfileResponse


class UpdateProfileRequest(BaseModel):
    """修改个人昵称入参。"""

    nickname: str = Field(min_length=1, max_length=64)


class ChangePasswordRequest(BaseModel):
    """用户自行修改密码入参（需验证旧密码）。"""

    old_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=6, max_length=128)


class DeviceResponse(BaseModel):
    """已登录设备列表项。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: str
    device_name: str
    platform: str
    last_active_at: datetime
    created_at: datetime
    is_current: bool = False


class MessageResponse(BaseModel):
    """简单操作成功提示响应。"""

    message: str
