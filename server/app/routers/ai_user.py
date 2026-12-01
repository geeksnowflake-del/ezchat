"""
普通用户 AI 权限与个人开关路由（前缀 /api/v1/ai）：
查询状态、提交审批申请、切换总开关/全屏强提醒/不重要消息自动回复及个人状态说明。
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.schemas.ai import AiPermissionStatusResponse, UpdateAiPreferencesRequest
from app.services import ai_permission_service

router = APIRouter(prefix="/api/v1/ai", tags=["用户 AI 提醒开关"])


@router.get(
    "/status",
    response_model=AiPermissionStatusResponse,
    summary="查询自己的 AI 审批状态与个人开关状态",
)
async def get_ai_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiPermissionStatusResponse:
    perm = await ai_permission_service.get_or_create_permission(db, current_user.id)
    return ai_permission_service.to_permission_response(perm)


@router.post(
    "/request",
    response_model=AiPermissionStatusResponse,
    summary="向管理员提交开启 AI 智能判断功能的申请",
)
async def request_ai(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiPermissionStatusResponse:
    return await ai_permission_service.request_ai_permission(db, current_user.id)


@router.patch(
    "/preferences",
    response_model=AiPermissionStatusResponse,
    summary="更新客户端 AI 开关（需先获得管理员审批同意）",
)
async def update_ai_preferences(
    payload: UpdateAiPreferencesRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiPermissionStatusResponse:
    return await ai_permission_service.update_user_ai_preferences(
        db, current_user.id, payload
    )
