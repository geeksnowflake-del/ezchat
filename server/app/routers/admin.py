"""
管理员基础路由（前缀 /api/v1/admin）：管理员登录、邀请码管理、用户列表、重置密码。
所有受保护接口统一通过 get_current_admin 强校验管理员角色。
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_admin
from app.models.user import User
from app.schemas.admin import (
    AdminLoginRequest,
    AdminUserItemResponse,
    InviteCodeCreateRequest,
    InviteCodeResponse,
    InviteCodeUpdateRequest,
    ResetPasswordRequest,
    ResetPasswordResponse,
)
from app.schemas.auth import LoginRequest, MessageResponse, TokenResponse
from app.services import admin_service, auth_service

router = APIRouter(prefix="/api/v1/admin", tags=["管理员后台"])


@router.post("/login", response_model=TokenResponse, summary="管理员登录")
async def admin_login(
    payload: AdminLoginRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    login_req = LoginRequest(
        username=payload.username,
        password=payload.password,
        device_id="admin-webui",
        device_name="管理员网页后台",
        platform="web_admin",
    )
    return await auth_service.login_user(db, login_req, require_admin=True)


@router.get(
    "/invite-codes",
    response_model=list[InviteCodeResponse],
    summary="查看所有邀请码",
)
async def list_invite_codes(
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> list[InviteCodeResponse]:
    codes = await admin_service.list_invite_codes(db)
    return [InviteCodeResponse.model_validate(item) for item in codes]


@router.post(
    "/invite-codes",
    response_model=InviteCodeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="新增可重复使用邀请码",
)
async def create_invite_code(
    payload: InviteCodeCreateRequest,
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> InviteCodeResponse:
    invite = await admin_service.create_invite_code(db, payload)
    return InviteCodeResponse.model_validate(invite)


@router.patch(
    "/invite-codes/{invite_id}",
    response_model=InviteCodeResponse,
    summary="修改邀请码备注或启用/停用状态",
)
async def update_invite_code(
    invite_id: int,
    payload: InviteCodeUpdateRequest,
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> InviteCodeResponse:
    invite = await admin_service.update_invite_code(db, invite_id, payload)
    return InviteCodeResponse.model_validate(invite)


@router.delete(
    "/invite-codes/{invite_id}",
    response_model=MessageResponse,
    summary="删除邀请码",
)
async def delete_invite_code(
    invite_id: int,
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    await admin_service.delete_invite_code(db, invite_id)
    return MessageResponse(message="邀请码已删除")


@router.get(
    "/users",
    response_model=list[AdminUserItemResponse],
    summary="查看所有用户及 AI 权限状态",
)
async def list_users(
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> list[AdminUserItemResponse]:
    return await admin_service.list_all_users(db)


@router.post(
    "/users/{user_id}/reset-password",
    response_model=ResetPasswordResponse,
    summary="为忘记密码的用户一键重置密码",
)
async def reset_user_password(
    user_id: int,
    payload: ResetPasswordRequest = ResetPasswordRequest(),
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> ResetPasswordResponse:
    return await admin_service.reset_user_password(db, user_id, payload)
