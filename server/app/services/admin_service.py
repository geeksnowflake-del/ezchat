"""
管理员基础业务逻辑（M1 阶段）：邀请码增删改启停、用户列表查看、忘记密码重置。
"""

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import generate_temp_password, hash_password
from app.models.ai import AiPermission
from app.models.user import InviteCode, User, UserDevice
from app.schemas.admin import (
    AdminUserItemResponse,
    InviteCodeCreateRequest,
    InviteCodeUpdateRequest,
    ResetPasswordRequest,
    ResetPasswordResponse,
)


async def list_invite_codes(db: AsyncSession) -> list[InviteCode]:
    """获取所有邀请码列表（按创建时间倒序）。"""
    res = await db.execute(select(InviteCode).order_by(InviteCode.created_at.desc()))
    return list(res.scalars().all())


async def create_invite_code(
    db: AsyncSession, data: InviteCodeCreateRequest
) -> InviteCode:
    """创建新的可重复使用邀请码。"""
    code_text = data.code.strip()
    existing = await db.execute(select(InviteCode).where(InviteCode.code == code_text))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="该邀请码已存在，请更换其他名称",
        )

    invite = InviteCode(code=code_text, note=data.note.strip(), is_active=True)
    db.add(invite)
    await db.commit()
    await db.refresh(invite)
    return invite


async def update_invite_code(
    db: AsyncSession, invite_id: int, data: InviteCodeUpdateRequest
) -> InviteCode:
    """启停邀请码或修改备注。"""
    res = await db.execute(select(InviteCode).where(InviteCode.id == invite_id))
    invite = res.scalar_one_or_none()
    if invite is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="邀请码不存在")

    if data.note is not None:
        invite.note = data.note.strip()
    if data.is_active is not None:
        invite.is_active = data.is_active

    await db.commit()
    await db.refresh(invite)
    return invite


async def delete_invite_code(db: AsyncSession, invite_id: int) -> None:
    """删除指定邀请码（不影响已用它注册的老用户）。"""
    res = await db.execute(select(InviteCode).where(InviteCode.id == invite_id))
    invite = res.scalar_one_or_none()
    if invite is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="邀请码不存在")

    await db.delete(invite)
    await db.commit()


async def list_all_users(db: AsyncSession) -> list[AdminUserItemResponse]:
    """管理员查看所有注册用户及其 AI 权限状态。"""
    res = await db.execute(
        select(User, AiPermission)
        .outerjoin(AiPermission, AiPermission.user_id == User.id)
        .order_by(User.created_at.desc())
    )
    items: list[AdminUserItemResponse] = []
    for user, perm in res.all():
        items.append(
            AdminUserItemResponse(
                id=user.id,
                username=user.username,
                nickname=user.nickname,
                role=user.role,
                invite_code_used=user.invite_code_used,
                is_active=user.is_active,
                ai_judge_enabled=perm.ai_judge_enabled if perm else False,
                auto_reply_granted=perm.auto_reply_granted if perm else False,
                auto_reply_enabled=(
                    perm.auto_reply_enabled if (perm and perm.auto_reply_granted) else False
                ),
                fullscreen_enabled=perm.fullscreen_enabled if perm else True,
                created_at=user.created_at,
            )
        )
    return items


async def reset_user_password(
    db: AsyncSession, user_id: int, data: ResetPasswordRequest
) -> ResetPasswordResponse:
    """管理员重置指定用户密码，同时强制该用户所有旧设备下线。"""
    res = await db.execute(select(User).where(User.id == user_id))
    user = res.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标用户不存在")

    temp_password = data.new_password or generate_temp_password()
    user.password_hash = hash_password(temp_password)
    # 递增会话版本号并清空旧设备记录，确保旧登录凭证立刻失效
    user.token_version += 1
    await db.execute(delete(UserDevice).where(UserDevice.user_id == user.id))

    await db.commit()
    return ResetPasswordResponse(
        user_id=user.id,
        username=user.username,
        temporary_password=temp_password,
        message="密码已重置并强制旧设备下线，请将临时密码安全发给对方并提醒其尽快修改",
    )
