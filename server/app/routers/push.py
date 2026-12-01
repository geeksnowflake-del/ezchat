"""
Safari / 浏览器 Web Push 订阅管理路由（前缀 /api/v1/push/web）。
"""

import asyncio

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import AuthContext, get_auth_context, get_current_user
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.services.notifier import webpush_service
from app.services.notifier.base import AlertPayload
from app.services.notifier.webpush_provider import WebPushProvider

router = APIRouter(prefix="/api/v1/push/web", tags=["Web Push 推送（Safari PWA）"])


class VapidPublicKeyResponse(BaseModel):
    public_key: str


class WebPushSubscribeRequest(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2000)
    p256dh: str = Field(min_length=10, max_length=255)
    auth: str = Field(min_length=10, max_length=255)


class WebPushUnsubscribeRequest(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2000)


class WebPushTestRequest(BaseModel):
    delay_seconds: int = Field(default=3, ge=0, le=15, description="延迟几秒后发送，方便用户先锁屏")


@router.get(
    "/vapid-public-key",
    response_model=VapidPublicKeyResponse,
    summary="获取服务端免费 VAPID 公钥（用于浏览器订阅 Web Push）",
)
async def get_vapid_public_key(
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VapidPublicKeyResponse:
    pub_key, _priv, _sub = await webpush_service.get_or_create_vapid_keys(db)
    return VapidPublicKeyResponse(public_key=pub_key)


@router.post(
    "/subscribe",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="上报保存 Safari / 浏览器的 Web Push 订阅凭证",
)
async def subscribe_web_push(
    payload: WebPushSubscribeRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    await webpush_service.upsert_web_push_subscription(
        db,
        user_id=ctx.user.id,
        device_id=ctx.device_id,
        endpoint=payload.endpoint,
        p256dh=payload.p256dh,
        auth=payload.auth,
    )
    return MessageResponse(message="网页离线锁屏通知已开启")


@router.delete(
    "/subscribe",
    response_model=MessageResponse,
    summary="取消当前浏览器的 Web Push 订阅",
)
async def unsubscribe_web_push(
    payload: WebPushUnsubscribeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    await webpush_service.delete_web_push_subscription(
        db, user_id=current_user.id, endpoint=payload.endpoint
    )
    return MessageResponse(message="已取消该浏览器的推送订阅")


@router.post(
    "/test",
    response_model=MessageResponse,
    summary="向当前账号已绑定的浏览器发送一条测试锁屏通知",
)
async def test_web_push(
    payload: WebPushTestRequest = WebPushTestRequest(),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    if payload.delay_seconds > 0:
        await asyncio.sleep(payload.delay_seconds)

    provider = WebPushProvider()
    sent_count, errors = await provider.send_alert_detailed(
        current_user.id,
        AlertPayload(
            sender_id=0,
            sender_name="EzChat 测试",
            level="important",
            reason="锁屏通知测试",
            preview="如果你在锁屏看到了这条通知，说明 Safari 离线推送已彻底打通！",
            message_id=0,
        ),
        db=db,
    )
    if sent_count == 0:
        detail = errors[0] if errors else "推送发送失败，请重试"
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=detail)
    return MessageResponse(message=f"已成功向 {sent_count} 台浏览器设备发出测试推送")
