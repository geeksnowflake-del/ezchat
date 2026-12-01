"""
客户端通知设置与（获批后的）AI 自动回复开关路由（前缀 /api/v1/ai）：
- 未获自动回复权限时，GET /status 返回 show_ai_auto_reply_ui=False，客户端彻底隐藏 AI 入口；
- 通知判断功能开关不向客户端暴露，仅由管理员在 WebUI 控制。
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.schemas.ai import AiPermissionStatusResponse, UpdateAiPreferencesRequest
from app.services import ai_permission_service

router = APIRouter(prefix="/api/v1/ai", tags=["用户提醒与 AI 自动回复设置"])


@router.get(
    "/status",
    response_model=AiPermissionStatusResponse,
    summary="查询客户端设置状态（决定是否展示 AI 自动回复入口及常规提醒开关）",
)
async def get_ai_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiPermissionStatusResponse:
    perm = await ai_permission_service.get_or_create_permission(db, current_user.id)
    return ai_permission_service.to_client_status_response(perm)


@router.patch(
    "/preferences",
    response_model=AiPermissionStatusResponse,
    summary="更新常规全屏提醒开关或（已授权时的）AI 自动回复本地开关",
)
async def update_ai_preferences(
    payload: UpdateAiPreferencesRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiPermissionStatusResponse:
    return await ai_permission_service.update_user_ai_preferences(
        db, current_user.id, payload
    )
