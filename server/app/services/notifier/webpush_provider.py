"""
Safari / 浏览器 Web Push 通知通道实现（NotificationProvider 插件）：
- 零后台保活、零苹果开发者账号成本，直接通过免费 VAPID 推送到 iPhone 锁屏；
- 在线程池中异步调用 pywebpush，绝不阻塞 FastAPI 事件循环；
- 遇到苹果推送服务器返回 404 / 410（设备已失效或卸载）时自动清理过期订阅。
"""

import asyncio
import json

from pywebpush import WebPushException, webpush
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai import WebPushSubscription
from app.services.notifier.base import AlertPayload, NotificationProvider
from app.services.notifier.webpush_service import get_or_create_vapid_keys


class WebPushProvider(NotificationProvider):
    """基于标准 Web Push (VAPID) 的跨浏览器离线锁屏通知通道。"""

    name = "web_push"

    async def send_alert(
        self,
        user_id: int,
        alert: AlertPayload,
        *,
        db: AsyncSession | None = None,
    ) -> bool:
        if db is None:
            return False

        res = await db.execute(
            select(WebPushSubscription).where(WebPushSubscription.user_id == user_id)
        )
        subscriptions = list(res.scalars().all())
        if not subscriptions:
            return False

        _pub_key, priv_pem, subject = await get_or_create_vapid_keys(db)
        title = (
            f"【紧急提醒】{alert.sender_name}"
            if alert.level == "urgent"
            else f"【重要消息】{alert.sender_name}"
        )
        payload_str = json.dumps(
            {
                "title": title,
                "body": alert.preview or alert.reason or "你有一条重要消息",
                "sender_id": alert.sender_id,
                "level": alert.level,
                "url": "/app/",
            },
            ensure_ascii=False,
        )

        delivered_any = False
        stale_subs: list[WebPushSubscription] = []

        for sub in subscriptions:
            sub_info = {
                "endpoint": sub.endpoint,
                "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
            }
            try:
                await asyncio.to_thread(
                    webpush,
                    subscription_info=sub_info,
                    data=payload_str,
                    vapid_private_key=priv_pem,
                    vapid_claims={"sub": subject},
                    ttl=3600,
                )
                delivered_any = True
            except WebPushException as exc:
                resp = getattr(exc, "response", None)
                status_code = getattr(resp, "status_code", None)
                if status_code in (404, 410):
                    stale_subs.append(sub)
            except Exception:
                continue

        if stale_subs:
            for stale in stale_subs:
                await db.delete(stale)
            await db.commit()

        return delivered_any
