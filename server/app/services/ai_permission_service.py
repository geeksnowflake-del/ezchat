"""
AI 权限“双开关”管理服务：
- 服务端总闸：管理员审批（approved / rejected / revoked）；
- 客户端开关：仅获批用户可自由控制总开关、全屏强提醒、不重要消息自动回复及个人状态说明；
- 权限状态变动时实时通过 WebSocket 通知该用户所有在线设备（便于客户端启停后台保活）。
"""

from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai import AiPermission
from app.models.user import User
from app.schemas.ai import AiPermissionStatusResponse, UpdateAiPreferencesRequest
from app.services.ws_manager import ws_manager


async def get_or_create_permission(db: AsyncSession, user_id: int) -> AiPermission:
    """获取用户 AI 权限记录；老账号若缺失则自动初始化一条默认记录。"""
    res = await db.execute(select(AiPermission).where(AiPermission.user_id == user_id))
    perm = res.scalar_one_or_none()
    if perm is None:
        perm = AiPermission(user_id=user_id, approval_status="none")
        db.add(perm)
        await db.commit()
        await db.refresh(perm)
    return perm


def to_permission_response(perm: AiPermission) -> AiPermissionStatusResponse:
    """组装用户 AI 权限状态响应，计算最终是否生效（双开关均开才生效）。"""
    effective_active = perm.approval_status == "approved" and perm.client_enabled
    return AiPermissionStatusResponse(
        user_id=perm.user_id,
        approval_status=perm.approval_status,
        reject_reason=perm.reject_reason,
        client_enabled=perm.client_enabled,
        fullscreen_enabled=perm.fullscreen_enabled,
        auto_reply_enabled=perm.auto_reply_enabled,
        auto_reply_persona=perm.auto_reply_persona,
        effective_active=effective_active,
        updated_at=perm.updated_at,
    )


async def request_ai_permission(
    db: AsyncSession, user_id: int
) -> AiPermissionStatusResponse:
    """普通用户在客户端提交“申请开启 AI 功能”。"""
    perm = await get_or_create_permission(db, user_id)
    if perm.approval_status == "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="你的账号已获得 AI 功能授权，无需重复申请",
        )
    if perm.approval_status == "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="申请正在等待管理员审批，请勿重复提交",
        )

    perm.approval_status = "pending"
    perm.reject_reason = ""
    await db.commit()
    await db.refresh(perm)
    return to_permission_response(perm)


async def update_user_ai_preferences(
    db: AsyncSession, user_id: int, data: UpdateAiPreferencesRequest
) -> AiPermissionStatusResponse:
    """用户切换客户端个人开关；未获管理员批准前禁止开启任何 AI 开关。"""
    perm = await get_or_create_permission(db, user_id)

    wants_enable = any(
        flag is True
        for flag in (data.client_enabled, data.fullscreen_enabled, data.auto_reply_enabled)
    )
    if wants_enable and perm.approval_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="管理员尚未同意你的 AI 功能申请，请先提交申请并等待审核通过",
        )

    if data.client_enabled is not None:
        perm.client_enabled = data.client_enabled
    if data.fullscreen_enabled is not None:
        perm.fullscreen_enabled = data.fullscreen_enabled
    if data.auto_reply_enabled is not None:
        perm.auto_reply_enabled = data.auto_reply_enabled
    if data.auto_reply_persona is not None:
        perm.auto_reply_persona = data.auto_reply_persona.strip()

    await db.commit()
    await db.refresh(perm)

    resp = to_permission_response(perm)
    await _broadcast_permission_update(user_id, resp)
    return resp


async def admin_review_permission(
    db: AsyncSession,
    user_id: int,
    action: Literal["approve", "reject", "revoke"],
    reason: str = "",
) -> AiPermissionStatusResponse:
    """管理员审批用户 AI 申请或随时撤销已授权用户的权限。"""
    user_res = await db.execute(select(User).where(User.id == user_id))
    if user_res.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标用户不存在")

    perm = await get_or_create_permission(db, user_id)

    if action == "approve":
        perm.approval_status = "approved"
        perm.reject_reason = ""
    elif action == "reject":
        perm.approval_status = "rejected"
        perm.reject_reason = reason.strip() or "管理员拒绝了本次申请"
        perm.client_enabled = False
        perm.fullscreen_enabled = False
        perm.auto_reply_enabled = False
    elif action == "revoke":
        perm.approval_status = "revoked"
        perm.reject_reason = reason.strip() or "管理员已收回 AI 使用权限"
        perm.client_enabled = False
        perm.fullscreen_enabled = False
        perm.auto_reply_enabled = False

    await db.commit()
    await db.refresh(perm)

    resp = to_permission_response(perm)
    await _broadcast_permission_update(user_id, resp)
    return resp


async def _broadcast_permission_update(
    user_id: int, resp: AiPermissionStatusResponse
) -> None:
    """将最新 AI 权限状态实时同步给用户所有在线设备，便于安卓客户端立即启停保活。"""
    await ws_manager.send_to_user(
        user_id,
        {
            "type": "ai.permission.updated",
            "data": resp.model_dump(mode="json"),
        },
    )
