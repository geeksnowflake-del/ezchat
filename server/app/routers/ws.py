"""
WebSocket 实时网关路由（/ws）：
- 连接前强校验 JWT 与 token_version；
- 支持低功耗心跳（ping/pong）、设备前后台状态上报（client.state）与实时聊天（chat.send）；
- 每条消息开启短生命周期数据库事务，避免长连接长时间占用数据库会话。
"""

import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import get_session_factory
from app.core.security import decode_access_token
from app.models.user import User
from app.schemas.message import SendMessageRequest
from app.services import chat_service
from app.services.notifier.dispatcher import notification_dispatcher
from app.services.ws_manager import ws_manager

router = APIRouter(tags=["WebSocket 实时网关"])


async def _authenticate_ws(
    token: str,
    device_id_param: str | None,
    session_factory: async_sessionmaker[AsyncSession],
) -> tuple[int, str] | None:
    """校验 WebSocket 握手令牌，合法时返回 (user_id, device_id)，否则返回 None。"""
    payload = decode_access_token(token)
    if payload is None:
        return None
    try:
        user_id = int(payload["sub"])
        token_version = int(payload["ver"])
        token_device_id = str(payload.get("did", "default-device"))
    except (KeyError, ValueError, TypeError):
        return None

    async with session_factory() as db:
        res = await db.execute(select(User).where(User.id == user_id))
        user = res.scalar_one_or_none()
        if user is None or not user.is_active or user.token_version != token_version:
            return None

    effective_device_id = (device_id_param or token_device_id).strip() or token_device_id
    return user_id, effective_device_id


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    token: str = Query(..., description="JWT 登录令牌"),
    device_id: str | None = Query(default=None, description="当前设备唯一 ID"),
    session_factory: async_sessionmaker[AsyncSession] = Depends(get_session_factory),
) -> None:
    auth_info = await _authenticate_ws(token, device_id, session_factory)
    if auth_info is None:
        await websocket.close(code=4001, reason="登录凭证无效或已过期")
        return

    user_id, effective_device_id = auth_info
    await ws_manager.connect(user_id, effective_device_id, websocket)

    try:
        await websocket.send_json(
            {
                "type": "ws.connected",
                "data": {"user_id": user_id, "device_id": effective_device_id},
            }
        )

        # 重连成功瞬间，自动补发断网期间暂存且未过期的高优提醒
        async with session_factory() as db:
            await notification_dispatcher.flush_pending_for_user(db, user_id)

        while True:
            try:
                raw: Any = await websocket.receive_json()
            except ValueError:
                await websocket.send_json(
                    {"type": "error", "detail": "消息格式必须为合法 JSON"}
                )
                continue

            if not isinstance(raw, dict):
                await websocket.send_json(
                    {"type": "error", "detail": "事件数据必须为 JSON 对象"}
                )
                continue

            await _handle_ws_event(
                websocket=websocket,
                user_id=user_id,
                device_id=effective_device_id,
                raw=raw,
                session_factory=session_factory,
            )
    except WebSocketDisconnect:
        pass
    finally:
        ws_manager.disconnect(user_id, effective_device_id, websocket)


async def _handle_ws_event(
    *,
    websocket: WebSocket,
    user_id: int,
    device_id: str,
    raw: dict[str, Any],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """分发客户端发来的各类 WebSocket 指令。"""
    event_type = raw.get("type")

    if event_type == "ping":
        await websocket.send_json({"type": "pong", "ts": int(time.time())})
        return

    if event_type == "client.state":
        app_state = raw.get("app_state", "foreground")
        if app_state not in ("foreground", "background"):
            await websocket.send_json(
                {"type": "error", "detail": "app_state 必须为 foreground 或 background"}
            )
            return
        active_friend_id = raw.get("active_friend_id")
        if active_friend_id is not None and not isinstance(active_friend_id, int):
            await websocket.send_json(
                {"type": "error", "detail": "active_friend_id 必须为整数或 null"}
            )
            return

        ws_manager.update_client_state(user_id, device_id, app_state, active_friend_id)
        await websocket.send_json(
            {
                "type": "client.state.ack",
                "data": {
                    "app_state": app_state,
                    "active_friend_id": (
                        active_friend_id if app_state == "foreground" else None
                    ),
                },
            }
        )
        return

    if event_type == "chat.send":
        try:
            req = SendMessageRequest.model_validate(raw)
        except ValidationError as exc:
            await websocket.send_json(
                {"type": "error", "detail": f"消息参数不合法: {exc.errors()[0]['msg']}"}
            )
            return

        try:
            async with session_factory() as db:
                item = await chat_service.create_and_dispatch_message(
                    db=db,
                    sender_id=user_id,
                    receiver_id=req.receiver_id,
                    msg_type=req.msg_type,
                    content_text=req.content_text,
                    payload=req.payload,
                    client_msg_id=req.client_msg_id,
                    sender_device_id=device_id,
                )
        except HTTPException as exc:
            await websocket.send_json(
                {
                    "type": "error",
                    "detail": exc.detail,
                    "status_code": exc.status_code,
                    "client_msg_id": req.client_msg_id,
                }
            )
            return

        await websocket.send_json(
            {
                "type": "chat.ack",
                "client_msg_id": item.client_msg_id,
                "data": item.model_dump(mode="json"),
            }
        )
        return

    await websocket.send_json(
        {"type": "error", "detail": f"不支持的事件类型: {event_type}"}
    )
