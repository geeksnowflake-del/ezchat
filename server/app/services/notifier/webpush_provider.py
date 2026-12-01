"""
Safari / 浏览器 Web Push 通知通道实现（NotificationProvider 插件）：
- 零后台保活、零苹果开发者账号成本，直接通过免费 VAPID 推送到 iPhone 锁屏；
- 正确将 PEM 私钥解析为 Vapid.from_pem(...) 对象传入 pywebpush（修复字符串反序列化失败 Bug）；
- 遇到苹果推送服务器返回 404 / 410（设备已失效或卸载）时自动清理过期订阅，并输出清晰排错日志。
"""

import asyncio
import json
import logging

from py_vapid import Vapid
from pywebpush import WebPushException, webpush
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai import WebPushSubscription
from app.services.notifier.base import AlertPayload, NotificationProvider
from app.services.notifier.webpush_service import get_or_create_vapid_keys

logger = logging.getLogger("ezchat.webpush")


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
        delivered_count, _errors = await self.send_alert_detailed(
            user_id, alert, db=db
        )
        return delivered_count > 0

    async def send_alert_detailed(
        self,
        user_id: int,
        alert: AlertPayload,
        *,
        db: AsyncSession | None = None,
    ) -> tuple[int, list[str]]:
        """发送推送并返回 (成功设备数, 失败原因列表)，便于测试接口直接回显给用户。"""
        if db is None:
            return 0, ["数据库会话未初始化"]

        res = await db.execute(
            select(WebPushSubscription).where(WebPushSubscription.user_id == user_id)
        )
        subscriptions = list(res.scalars().all())
        if not subscriptions:
            return 0, ["当前账号尚未保存任何浏览器推送订阅，请先点击“重新同步”"]

        _pub_key, priv_pem, subject = await get_or_create_vapid_keys(db)
        # 关键修复：pywebpush 直接传 PEM 字符串会走 Vapid.from_string 失败，必须先用 from_pem 解析！
        vapid_key = Vapid.from_pem(priv_pem.encode("utf-8"))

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

        delivered_count = 0
        errors: list[str] = []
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
                    vapid_private_key=vapid_key,
                    vapid_claims={"sub": subject},
                    ttl=3600,
                )
                delivered_count += 1
            except WebPushException as exc:
                resp = getattr(exc, "response", None)
                status_code = getattr(resp, "status_code", None)
                body_text = getattr(resp, "text", "") or str(exc)
                err_msg = f"推送网关返回 {status_code or '异常'}: {body_text[:180]}"
                logger.warning("WebPush 发送失败 user=%s: %s", user_id, err_msg)
                errors.append(err_msg)
                if status_code in (404, 410):
                    stale_subs.append(sub)
            except Exception as exc:
                err_msg = f"{type(exc).__name__}: {exc}"
                logger.warning("WebPush 内部异常 user=%s: %s", user_id, err_msg)
                errors.append(err_msg)

        if stale_subs:
            for stale in stale_subs:
                await db.delete(stale)
            await db.commit()

        return delivered_count, errors
