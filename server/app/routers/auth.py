"""
用户认证与多设备管理路由（前缀 /api/v1/auth）。
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import AuthContext, get_auth_context, get_current_user
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    DeviceResponse,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UpdateProfileRequest,
    UserProfileResponse,
)
from app.services import auth_service

router = APIRouter(prefix="/api/v1/auth", tags=["认证与账号"])


@router.post(
    "/register",
    response_model=UserProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="使用账号密码与可重复邀请码注册",
)
async def register(
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    user = await auth_service.register_user(db, payload)
    return UserProfileResponse.model_validate(user)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="账号密码登录（支持多设备同时在线）",
)
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    return await auth_service.login_user(db, payload, require_admin=False)


@router.get("/me", response_model=UserProfileResponse, summary="获取当前登录用户信息")
async def get_me(current_user: User = Depends(get_current_user)) -> UserProfileResponse:
    return UserProfileResponse.model_validate(current_user)


@router.patch("/me", response_model=UserProfileResponse, summary="修改个人昵称")
async def update_me(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    updated = await auth_service.update_user_profile(db, current_user, payload)
    return UserProfileResponse.model_validate(updated)


@router.post(
    "/password",
    response_model=TokenResponse,
    summary="修改密码（自动使其他设备旧令牌失效）",
)
async def change_password(
    payload: ChangePasswordRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    return await auth_service.change_user_password(db, ctx.user, ctx.device_id, payload)


@router.get("/devices", response_model=list[DeviceResponse], summary="查看已登录设备列表")
async def list_devices(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[DeviceResponse]:
    return await auth_service.list_user_devices(db, ctx.user.id, ctx.device_id)


@router.post(
    "/logout-others",
    response_model=TokenResponse,
    summary="一键退出其他所有设备并刷新当前令牌",
)
async def logout_others(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    return await auth_service.logout_other_devices(db, ctx.user, ctx.device_id)
