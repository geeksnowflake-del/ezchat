"""
管理员后台全套路由（前缀 /api/v1/admin）：
- 管理员登录、邀请码管理、用户列表、重置忘记的密码；
- 用户 AI 权限审批（同意 / 拒绝 / 撤销）；
- OpenAI 兼容 API 配置、动态拉取模型列表、Prompt 恢复默认、在线模拟测试与评估日志查询。
"""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_admin
from app.models.ai import AiEvaluationLog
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
from app.schemas.ai import (
    AdminReviewAiPermissionRequest,
    AiConfigResponse,
    AiConfigUpdateRequest,
    AiEvaluationLogItemResponse,
    AiPermissionStatusResponse,
    AiTestRequest,
    AiTestResponse,
    FetchModelsRequest,
    FetchModelsResponse,
)
from app.schemas.auth import LoginRequest, MessageResponse, TokenResponse
from app.services import (
    admin_service,
    ai_config_service,
    ai_evaluator,
    ai_permission_service,
    auth_service,
)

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


@router.get("/invite-codes", response_model=list[InviteCodeResponse], summary="查看所有邀请码")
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


@router.delete("/invite-codes/{invite_id}", response_model=MessageResponse, summary="删除邀请码")
async def delete_invite_code(
    invite_id: int,
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    await admin_service.delete_invite_code(db, invite_id)
    return MessageResponse(message="邀请码已删除")


@router.get("/users", response_model=list[AdminUserItemResponse], summary="查看所有用户及 AI 权限")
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


@router.post(
    "/ai-permissions/{user_id}/approve",
    response_model=AiPermissionStatusResponse,
    summary="同意用户的 AI 功能申请",
)
async def approve_ai_permission(
    user_id: int,
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> AiPermissionStatusResponse:
    return await ai_permission_service.admin_review_permission(db, user_id, "approve")


@router.post(
    "/ai-permissions/{user_id}/reject",
    response_model=AiPermissionStatusResponse,
    summary="拒绝用户的 AI 功能申请",
)
async def reject_ai_permission(
    user_id: int,
    payload: AdminReviewAiPermissionRequest = AdminReviewAiPermissionRequest(),
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> AiPermissionStatusResponse:
    return await ai_permission_service.admin_review_permission(
        db, user_id, "reject", payload.reason
    )


@router.post(
    "/ai-permissions/{user_id}/revoke",
    response_model=AiPermissionStatusResponse,
    summary="撤销已授权用户的 AI 功能权限",
)
async def revoke_ai_permission(
    user_id: int,
    payload: AdminReviewAiPermissionRequest = AdminReviewAiPermissionRequest(),
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> AiPermissionStatusResponse:
    return await ai_permission_service.admin_review_permission(
        db, user_id, "revoke", payload.reason
    )


@router.get("/ai-config", response_model=AiConfigResponse, summary="获取当前脱敏后的 AI 配置")
async def get_ai_config(
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> AiConfigResponse:
    return await ai_config_service.get_public_ai_config(db)


@router.put("/ai-config", response_model=AiConfigResponse, summary="保存 OpenAI 接口与提示词配置")
async def save_ai_config(
    payload: AiConfigUpdateRequest,
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> AiConfigResponse:
    return await ai_config_service.update_ai_config(db, payload)


@router.post(
    "/ai-config/reset-prompts",
    response_model=AiConfigResponse,
    summary="一键恢复默认的判断与自动回复提示词",
)
async def reset_prompts(
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> AiConfigResponse:
    return await ai_config_service.reset_default_prompts(db)


@router.post(
    "/ai-config/models",
    response_model=FetchModelsResponse,
    summary="从 OpenAI 兼容接口实时拉取可用模型列表",
)
async def fetch_models(
    payload: FetchModelsRequest = FetchModelsRequest(),
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> FetchModelsResponse:
    models = await ai_config_service.fetch_available_models(db, payload)
    return FetchModelsResponse(models=models, count=len(models))


@router.post(
    "/ai-config/test",
    response_model=AiTestResponse,
    summary="在线模拟测试 AI 分级判断与不重要消息自动回复效果",
)
async def test_ai_evaluation(
    payload: AiTestRequest,
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> AiTestResponse:
    cfg = await ai_config_service.load_runtime_ai_config(db)
    outcome = await ai_evaluator.evaluate_with_llm(
        cfg,
        context_lines=[f"[历史]: {line}" for line in payload.context_messages if line.strip()],
        new_message_lines=[f"[对方]: {line}" for line in payload.new_messages if line.strip()],
        allow_auto_reply=payload.enable_auto_reply,
        auto_reply_persona=payload.auto_reply_persona,
    )
    return AiTestResponse(
        level=outcome.level,  # type: ignore[arg-type]
        reason=outcome.reason,
        auto_reply=outcome.auto_reply,
        model_used=outcome.model_used,
        reasoning_effort=outcome.reasoning_effort,
        latency_ms=outcome.latency_ms,
        is_fallback=outcome.is_fallback,
        error_message=outcome.error_message,
    )


@router.get(
    "/ai-logs",
    response_model=list[AiEvaluationLogItemResponse],
    summary="查看最近 AI 消息评估日志",
)
async def list_ai_logs(
    limit: int = Query(default=50, ge=1, le=200),
    _admin: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> list[AiEvaluationLogItemResponse]:
    res = await db.execute(
        select(AiEvaluationLog).order_by(AiEvaluationLog.id.desc()).limit(limit)
    )
    return [AiEvaluationLogItemResponse.model_validate(row) for row in res.scalars().all()]
