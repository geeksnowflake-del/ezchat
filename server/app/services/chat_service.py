"""
即时聊天业务逻辑：消息落库（云端全量保存）、多设备实时广播、
历史分页查询、断线重连增量同步与已读状态同步。
"""

import json
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.friend import Friendship
from app.models.message import Message
from app.schemas.message import (
    MarkReadResponse,
    MessageHistoryResponse,
    MessageItemResponse,
    MessageSyncResponse,
)
from app.services.ws_manager import ws_manager

# 为 M3 AI 异步评估引擎预留的钩子回调签名，保持 M2 与 M3 低耦合
MessageCreatedHook = Callable[[MessageItemResponse], Awaitable[None]]
_on_message_created_hook: MessageCreatedHook | None = None


def register_message_created_hook(hook: MessageCreatedHook | None) -> None:
    """注册消息落库后的异步钩子（M3 阶段挂载 AI 防抖评估引擎）。"""
    global _on_message_created_hook
    _on_message_created_hook = hook


def make_conversation_key(user_a: int, user_b: int) -> str:
    """生成双方唯一的规范会话键，如 (8, 3) -> '3_8'。"""
    low, high = (user_a, user_b) if user_a < user_b else (user_b, user_a)
    return f"{low}_{high}"


def serialize_message(
    msg: Message, *, client_msg_id: str | None = None
) -> MessageItemResponse:
    """将数据库 Message ORM 实例转换为标准 API/WS 响应对象。"""
    try:
        payload = json.loads(msg.payload_json) if msg.payload_json else {}
        if not isinstance(payload, dict):
            payload = {}
    except json.JSONDecodeError:
        payload = {}

    return MessageItemResponse(
        id=msg.id,
        conversation_key=msg.conversation_key,
        sender_id=msg.sender_id,
        receiver_id=msg.receiver_id,
        msg_type=msg.msg_type,
        content_text=msg.content_text,
        payload=payload,
        is_ai_reply=msg.is_ai_reply,
        is_read=msg.is_read,
        created_at=msg.created_at,
        client_msg_id=client_msg_id,
    )


async def ensure_are_friends(db: AsyncSession, user_id: int, friend_id: int) -> None:
    """校验两人必须互为好友，防止陌生人越权发消息或查记录。"""
    res = await db.execute(
        select(Friendship.id).where(
            Friendship.user_id == user_id,
            Friendship.friend_id == friend_id,
        )
    )
    if res.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="你们目前不是好友，无法发送消息或查看聊天记录",
        )


async def create_and_dispatch_message(
    *,
    db: AsyncSession,
    sender_id: int,
    receiver_id: int,
    msg_type: str,
    content_text: str,
    payload: dict[str, Any] | None = None,
    is_ai_reply: bool = False,
    client_msg_id: str | None = None,
    sender_device_id: str | None = None,
) -> MessageItemResponse:
    """校验好友关系 -> 消息落库 -> 实时广播给双方所有在线设备 -> 触发后续钩子。"""
    if sender_id == receiver_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="暂不支持给自己发消息",
        )

    cleaned_text = content_text.strip()
    if not cleaned_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="消息内容不能为空",
        )

    await ensure_are_friends(db, sender_id, receiver_id)

    msg = Message(
        conversation_key=make_conversation_key(sender_id, receiver_id),
        sender_id=sender_id,
        receiver_id=receiver_id,
        msg_type=msg_type,
        content_text=cleaned_text,
        payload_json=json.dumps(payload or {}, ensure_ascii=False),
        is_ai_reply=is_ai_reply,
        is_read=False,
    )
    db.add(msg)
    await db.commit()
    await db.refresh(msg)

    item = serialize_message(msg, client_msg_id=client_msg_id)
    ws_event = {
        "type": "chat.message",
        "data": item.model_dump(mode="json"),
    }

    # 1. 实时推送给接收方的所有在线设备
    await ws_manager.send_to_user(receiver_id, ws_event)
    # 2. 同时广播给发送方的其他在线设备，实现多端聊天记录实时同步
    await ws_manager.send_to_user(
        sender_id,
        ws_event,
        exclude_device_id=sender_device_id,
    )

    # 3. 触发 M3 异步 AI 评估钩子（AI 代回消息在钩子内会被严格跳过防死循环）
    if _on_message_created_hook is not None:
        await _on_message_created_hook(item)

    return item


async def get_conversation_history(
    db: AsyncSession,
    current_user_id: int,
    friend_id: int,
    *,
    before_id: int | None = None,
    limit: int = 30,
) -> MessageHistoryResponse:
    """分页拉取与指定好友的历史消息（支持向上翻页加载更早记录）。"""
    await ensure_are_friends(db, current_user_id, friend_id)

    conv_key = make_conversation_key(current_user_id, friend_id)
    stmt = select(Message).where(Message.conversation_key == conv_key)
    if before_id is not None:
        stmt = stmt.where(Message.id < before_id)

    # 多查 1 条用来精准判断 has_more，无需再多跑一次 COUNT 查询
    stmt = stmt.order_by(Message.id.desc()).limit(limit + 1)
    rows = list((await db.execute(stmt)).scalars().all())

    has_more = len(rows) > limit
    page_rows = rows[:limit]
    # 翻转为时间从旧到新，聊天窗口直接从上到下渲染
    page_rows.reverse()

    return MessageHistoryResponse(
        items=[serialize_message(m) for m in page_rows],
        has_more=has_more,
    )


async def sync_messages_after(
    db: AsyncSession,
    current_user_id: int,
    *,
    after_id: int = 0,
    limit: int = 200,
) -> MessageSyncResponse:
    """增量同步某消息 ID 之后的所有收发消息（用于断线重连、多端登录与换机同步）。"""
    stmt = (
        select(Message)
        .where(
            Message.id > after_id,
            or_(
                Message.sender_id == current_user_id,
                Message.receiver_id == current_user_id,
            ),
        )
        .order_by(Message.id.asc())
        .limit(limit + 1)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    has_more = len(rows) > limit
    page_rows = rows[:limit]
    latest_id = page_rows[-1].id if page_rows else after_id

    return MessageSyncResponse(
        items=[serialize_message(m) for m in page_rows],
        latest_id=latest_id,
        has_more=has_more,
    )


async def mark_conversation_read(
    db: AsyncSession,
    current_user_id: int,
    friend_id: int,
) -> MarkReadResponse:
    """将指定好友发给我的全部未读消息标为已读，并通知我的其他在线设备同步消红点。"""
    await ensure_are_friends(db, current_user_id, friend_id)

    res = await db.execute(
        update(Message)
        .where(
            and_(
                Message.sender_id == friend_id,
                Message.receiver_id == current_user_id,
                Message.is_read.is_(False),
            )
        )
        .values(is_read=True)
    )
    await db.commit()
    marked_count = int(res.rowcount or 0)

    if marked_count > 0:
        await ws_manager.send_to_user(
            current_user_id,
            {
                "type": "chat.read",
                "data": {"friend_id": friend_id, "marked_count": marked_count},
            },
        )

    return MarkReadResponse(friend_id=friend_id, marked_count=marked_count)
