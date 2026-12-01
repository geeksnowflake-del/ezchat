"""
AI 权限分层管理服务：
- 通知判断开关（ai_judge_enabled）：仅管理员在 WebUI 开关，客户端不显示开关；
- AI 自动回复权限（auto_reply_granted）：仅管理员在 WebUI 开关，未授权用户客户端彻底隐藏 AI 存在；
- 客户端本地仅允许调整常规全屏提醒开关，以及（获批后的）AI 自动回复开关与个人状态说明。
"""

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai import AiPermission
from app.models.user import User
from app.schemas.ai import (
    AdminAiPermissionResponse,
    AdminUpdateAiPermissionRequest,
    AiPermissionStatusResponse,
    UpdateAiPreferencesRequest,
)
from app.services.ws_manager import ws_manager


async def get_or_create_permission(db: AsyncSession, user_id: int) -> AiPermission:
    """获取用户权限记录；若老账号缺失则自动初始化一条默认关闭记录。"""
    res = await db.execute(select(AiPermission).where(AiPermission.user_id == user_id))
    perm = res.scalar_one_or_none()
    if perm is None:
        perm = AiPermission(user_id=user_id)
        db.add(perm)
        await db.commit()
        await db.refresh(perm)
    return perm


def to_client_status_response(perm: AiPermission) -> AiPermissionStatusResponse:
    """组装返回给客户端的安全状态（未获自动回复权限时彻底隐藏 AI 相关信息）。"""
    granted = bool(perm.auto_reply_granted)
    return AiPermissionStatusResponse(
        user_id=perm.user_id,
        show_ai_auto_reply_ui=granted,
        auto_reply_enabled=bool(perm.auto_reply_enabled) if granted else False,
        auto_reply_persona=perm.auto_reply_persona if granted else "",
        fullscreen_enabled=bool(perm.fullscreen_enabled),
        background_guard_needed=bool(perm.ai_judge_enabled),
        updated_at=perm.updated_at,
    )


async def update_user_ai_preferences(
    db: AsyncSession, user_id: int, data: UpdateAiPreferencesRequest
) -> AiPermissionStatusResponse:
    """客户端更新个人偏好：无自动回复权限时严禁修改自动回复相关字段。"""
    perm = await get_or_create_permission(db, user_id)

    touches_auto_reply = (
        data.auto_reply_enabled is not None or data.auto_reply_persona is not None
    )
    if touches_auto_reply and not perm.auto_reply_granted:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前账号未开通该功能",
        )

    if data.fullscreen_enabled is not None:
        perm.fullscreen_enabled = data.fullscreen_enabled
    if data.auto_reply_enabled is not None:
        perm.auto_reply_enabled = data.auto_reply_enabled
    if data.auto_reply_persona is not None:
        perm.auto_reply_persona = data.auto_reply_persona.strip()

    await db.commit()
    await db.refresh(perm)

    resp = to_client_status_response(perm)
    await _broadcast_permission_update(user_id, resp)
    return resp


async def admin_update_permissions(
    db: AsyncSession, user_id: int, data: AdminUpdateAiPermissionRequest
) -> AdminAiPermissionResponse:
    """管理员在 WebUI 手动开关指定用户的 AI 通知判断与 AI 自动回复权限。"""
    user_res = await db.execute(select(User).where(User.id == user_id))
    if user_res.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标用户不存在")

    perm = await get_or_create_permission(db, user_id)

    if data.ai_judge_enabled is not None:
        perm.ai_judge_enabled = data.ai_judge_enabled
    if data.auto_reply_granted is not None:
        perm.auto_reply_granted = data.auto_reply_granted
        # 管理员关闭自动回复权限时，同步强制关闭该用户的本地自动回复开关
        if not data.auto_reply_granted:
            perm.auto_reply_enabled = False

    await db.commit()
    await db.refresh(perm)

    # 实时推送给该用户所有在线设备，立即刷新界面显隐与安卓后台保活状态
    await _broadcast_permission_update(user_id, to_client_status_response(perm))
    return AdminAiPermissionResponse.model_validate(perm)


async def _broadcast_permission_update(
    user_id: int, resp: AiPermissionStatusResponse
) -> None:
    await ws_manager.send_to_user(
        user_id,
        {
            "type": "ai.permission.updated",
            "data": resp.model_dump(mode="json"),
        },
    )
