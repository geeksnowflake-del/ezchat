"""
聊天消息 HTTP 路由（前缀 /api/v1/messages）：
支持发消息、分页查历史、云端增量同步与标记已读。
"""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import AuthContext, get_auth_context, get_current_user
from app.models.user import User
from app.schemas.message import (
    MarkReadResponse,
    MessageHistoryResponse,
    MessageItemResponse,
    MessageSyncResponse,
    SendMessageRequest,
)
from app.services import chat_service

router = APIRouter(prefix="/api/v1/messages", tags=["聊天消息"])


@router.post(
    "",
    response_model=MessageItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="发送一条聊天消息（HTTP 通道，同时实时广播给在线设备）",
)
async def send_message(
    payload: SendMessageRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> MessageItemResponse:
    return await chat_service.create_and_dispatch_message(
        db=db,
        sender_id=ctx.user.id,
        receiver_id=payload.receiver_id,
        msg_type=payload.msg_type,
        content_text=payload.content_text,
        payload=payload.payload,
        client_msg_id=payload.client_msg_id,
        sender_device_id=ctx.device_id,
    )


@router.get(
    "/sync",
    response_model=MessageSyncResponse,
    summary="断线重连或多端登录增量同步云端历史消息",
)
async def sync_messages(
    after_id: int = Query(default=0, ge=0, description="本地已收到的最后一条消息 ID"),
    limit: int = Query(default=200, ge=1, le=500, description="单次最多同步条数"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageSyncResponse:
    return await chat_service.sync_messages_after(
        db, current_user.id, after_id=after_id, limit=limit
    )


@router.get(
    "/{friend_id}",
    response_model=MessageHistoryResponse,
    summary="分页拉取与某位好友的历史聊天记录",
)
async def get_history(
    friend_id: int,
    before_id: int | None = Query(default=None, gt=0, description="向上翻页游标 ID"),
    limit: int = Query(default=30, ge=1, le=100, description="每页条数"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageHistoryResponse:
    return await chat_service.get_conversation_history(
        db, current_user.id, friend_id, before_id=before_id, limit=limit
    )


@router.post(
    "/{friend_id}/read",
    response_model=MarkReadResponse,
    summary="将该好友发来的全部未读消息标记为已读",
)
async def mark_read(
    friend_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MarkReadResponse:
    return await chat_service.mark_conversation_read(db, current_user.id, friend_id)
