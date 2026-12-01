"""
免费 Web Push（VAPID）密钥管理与浏览器订阅维护服务：
- 首次调用时自动通过 cryptography 生成一对免费 EC P-256 VAPID 公私钥并存入数据库；
- 支持 iPhone Safari 16.4+ PWA 离线锁屏推送，完全不需要苹果开发者账号。
"""

import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decrypt_secret, encrypt_secret
from app.models.ai import SystemSetting, WebPushSubscription

_VAPID_PUB_KEY = "vapid_public_key"
_VAPID_PRIV_KEY = "vapid_private_key_encrypted"


def _generate_vapid_keypair() -> tuple[str, str]:
    """生成符合 RFC 8292 标准的 VAPID 公私钥（URL-safe Base64 公钥 + PEM 私钥）。"""
    private_key = ec.generate_private_key(ec.SECP256R1())
    raw_public = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    public_b64 = base64.urlsafe_b64encode(raw_public).rstrip(b"=").decode("ascii")
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    return public_b64, private_pem


async def get_or_create_vapid_keys(db: AsyncSession) -> tuple[str, str, str]:
    """返回 (public_key_b64, private_key_pem, subject)；若尚未初始化则自动生成并保存。"""
    subject = get_settings().vapid_subject.strip() or "mailto:geeksnowflake@gmail.com"
    res = await db.execute(
        select(SystemSetting).where(
            SystemSetting.key.in_([_VAPID_PUB_KEY, _VAPID_PRIV_KEY])
        )
    )
    kv = {row.key: row.value for row in res.scalars().all()}
    pub = kv.get(_VAPID_PUB_KEY, "").strip()
    priv = decrypt_secret(kv.get(_VAPID_PRIV_KEY, ""))

    if pub and priv:
        return pub, priv, subject

    pub, priv = _generate_vapid_keypair()
    enc_priv = encrypt_secret(priv)

    for key, val in ((_VAPID_PUB_KEY, pub), (_VAPID_PRIV_KEY, enc_priv)):
        existing = await db.execute(select(SystemSetting).where(SystemSetting.key == key))
        row = existing.scalar_one_or_none()
        if row is not None:
            row.value = val
        else:
            db.add(SystemSetting(key=key, value=val))
    await db.commit()
    return pub, priv, subject


async def upsert_web_push_subscription(
    db: AsyncSession,
    *,
    user_id: int,
    device_id: str,
    endpoint: str,
    p256dh: str,
    auth: str,
) -> WebPushSubscription:
    """保存或更新某台浏览器设备的 Web Push 订阅凭证。"""
    clean_endpoint = endpoint.strip()
    res = await db.execute(
        select(WebPushSubscription).where(
            WebPushSubscription.endpoint == clean_endpoint
        )
    )
    sub = res.scalar_one_or_none()
    if sub is not None:
        sub.user_id = user_id
        sub.device_id = device_id
        sub.p256dh = p256dh.strip()
        sub.auth = auth.strip()
    else:
        sub = WebPushSubscription(
            user_id=user_id,
            device_id=device_id,
            endpoint=clean_endpoint,
            p256dh=p256dh.strip(),
            auth=auth.strip(),
        )
        db.add(sub)
    await db.commit()
    await db.refresh(sub)
    return sub


async def delete_web_push_subscription(
    db: AsyncSession, *, user_id: int, endpoint: str
) -> int:
    """取消指定浏览器的 Web Push 订阅。"""
    res = await db.execute(
        delete(WebPushSubscription).where(
            WebPushSubscription.user_id == user_id,
            WebPushSubscription.endpoint == endpoint.strip(),
        )
    )
    await db.commit()
    return int(res.rowcount or 0)
