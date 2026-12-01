"""
WebSocket 长连接提醒通道（安卓低功耗前台守护专用）：
向接收方所有在线设备各自独立下发 alert.trigger 指令，不做复杂跨端联动停响。
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.notifier.base import AlertPayload, NotificationProvider
from app.services.ws_manager import ws_manager


class WebSocketAlertProvider(NotificationProvider):
    """通过 WebSocket 长连接直接触发客户端本地系统通知或安卓全屏强提醒。"""

    name = "websocket_alert"

    async def send_alert(
        self,
        user_id: int,
        alert: AlertPayload,
        *,
        db: AsyncSession | None = None,
    ) -> bool:
        sent_count = await ws_manager.send_to_user(
            user_id,
            {
                "type": "alert.trigger",
                "data": alert.to_ws_data(),
            },
        )
        return sent_count > 0
