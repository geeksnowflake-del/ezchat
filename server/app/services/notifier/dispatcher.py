"""
通知调度中心（Dispatcher）：
- 并行调用所有已注册的通知通道（当前内置 WebSocketAlertProvider，M5 挂载 WebPushProvider）；
- 若高优提醒触发时用户所有设备恰好断网（如进电梯），自动暂存到 pending_notifications 表；
- 当用户设备重新连上 WebSocket 时，立即补发未过期（默认 60 分钟内）的待送达提醒。
"""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import utc_now
from app.models.ai import AiPermission, PendingNotification
from app.services.notifier.base import AlertPayload, NotificationProvider
from app.services.notifier.webpush_provider import WebPushProvider
from app.services.notifier.ws_provider import WebSocketAlertProvider
from app.services.ws_manager import ws_manager

# 离线高优提醒默认有效期（超过 60 分钟不再补发响铃，防止半夜弹出过期提醒吓到用户）
PENDING_ALERT_TTL_MINUTES = 60


class NotificationDispatcher:
    """多通道通知调度中心（内置安卓低功耗 WS + 苹果 Safari 免费 Web Push）。"""

    def __init__(self) -> None:
        self._providers: list[NotificationProvider] = [
            WebSocketAlertProvider(),
            WebPushProvider(),
        ]

    def register_provider(self, provider: NotificationProvider) -> None:
        """动态注册扩展推送通道（避免重复注册同名通道）。"""
        if all(p.name != provider.name for p in self._providers):
            self._providers.append(provider)

    async def dispatch_alert(
        self, db: AsyncSession, user_id: int, alert: AlertPayload
    ) -> bool:
        """向所有已注册通道独立下发提醒；若 WS 通道无在线设备，则暂存以便重连补发。"""
        ws_delivered = False
        any_delivered = False

        for provider in self._providers:
            try:
                ok = await provider.send_alert(user_id, alert, db=db)
                if ok:
                    any_delivered = True
                    if provider.name == "websocket_alert":
                        ws_delivered = True
            except Exception:
                # 单个外部通道故障绝不影响其他通道与主流程
                continue

        # 若当前无在线 WS 设备收到，暂存一条带过期时间的待补发提醒
        if not ws_delivered:
            db.add(
                PendingNotification(
                    user_id=user_id,
                    sender_id=alert.sender_id,
                    sender_name=alert.sender_name,
                    level=alert.level,
                    reason=alert.reason,
                    preview=alert.preview[:300],
                    message_id=alert.message_id,
                    delivered=False,
                    expires_at=utc_now() + timedelta(minutes=PENDING_ALERT_TTL_MINUTES),
                )
            )
            await db.commit()

        return any_delivered

    async def flush_pending_for_user(
        self, db: AsyncSession, user_id: int
    ) -> int:
        """设备重连 WebSocket 时调用：补发尚未过期的离线高优提醒并标记已送达。"""
        now = utc_now()
        res = await db.execute(
            select(PendingNotification)
            .where(
                PendingNotification.user_id == user_id,
                PendingNotification.delivered.is_(False),
            )
            .order_by(PendingNotification.created_at.asc())
        )
        rows = list(res.scalars().all())
        if not rows:
            return 0

        perm_res = await db.execute(
            select(AiPermission).where(AiPermission.user_id == user_id)
        )
        perm = perm_res.scalar_one_or_none()
        fullscreen_allowed = bool(perm and perm.fullscreen_enabled)

        delivered_count = 0
        for row in rows:
            # SQLite 读取的 naive datetime 统一按 UTC 处理后比较有效期
            exp = (
                row.expires_at
                if row.expires_at.tzinfo is not None
                else row.expires_at.replace(tzinfo=now.tzinfo)
            )
            if exp < now:
                row.delivered = True
                continue

            alert = AlertPayload(
                sender_id=row.sender_id,
                sender_name=row.sender_name,
                level=row.level,
                reason=row.reason,
                preview=row.preview,
                message_id=row.message_id,
                fullscreen_allowed=fullscreen_allowed,
            )
            sent = await ws_manager.send_to_user(
                user_id,
                {"type": "alert.trigger", "data": alert.to_ws_data()},
            )
            if sent > 0:
                row.delivered = True
                delivered_count += 1

        await db.commit()
        return delivered_count


# 全局通知调度中心单例
notification_dispatcher = NotificationDispatcher()
