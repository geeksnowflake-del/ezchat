"""
M5 自动化测试：免费 VAPID 密钥自动生成、Web Push 订阅增删、
WebPushProvider 推送与遇到苹果 410 Gone 响应时自动清理失效订阅。
"""

from types import SimpleNamespace
from typing import Any

import pytest
from httpx import AsyncClient
from pywebpush import WebPushException
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import create_engine_and_sessionmaker, init_db
from app.models.ai import WebPushSubscription
from app.services.notifier import webpush_provider
from app.services.notifier.base import AlertPayload
from app.services.notifier.webpush_provider import WebPushProvider
from app.services.notifier.webpush_service import upsert_web_push_subscription


@pytest.mark.asyncio
async def test_webpush_vapid_and_subscribe_endpoints(client: AsyncClient) -> None:
    settings = get_settings()
    await client.post(
        "/api/v1/auth/register",
        json={
            "username": "safari_u",
            "password": "password123",
            "invite_code": settings.default_invite_code,
        },
    )
    tok = (
        await client.post(
            "/api/v1/auth/login",
            json={"username": "safari_u", "password": "password123", "device_id": "iphone-1"},
        )
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {tok}"}

    # 两次拉取 VAPID 公钥应一致（首次生成并持久化）
    k1 = await client.get("/api/v1/push/web/vapid-public-key", headers=headers)
    k2 = await client.get("/api/v1/push/web/vapid-public-key", headers=headers)
    assert k1.status_code == 200
    assert len(k1.json()["public_key"]) > 40
    assert k1.json()["public_key"] == k2.json()["public_key"]

    # 上报订阅与取消订阅
    sub_resp = await client.post(
        "/api/v1/push/web/subscribe",
        json={
            "endpoint": "https://web.push.apple.com/Q_test_endpoint_123456",
            "p256dh": "BTestPublicKeyBase64Value1234567890",
            "auth": "TestAuthSecret12345",
        },
        headers=headers,
    )
    assert sub_resp.status_code == 201

    del_resp = await client.request(
        "DELETE",
        "/api/v1/push/web/subscribe",
        json={"endpoint": "https://web.push.apple.com/Q_test_endpoint_123456"},
        headers=headers,
    )
    assert del_resp.status_code == 200


@pytest.mark.asyncio
async def test_webpush_provider_sends_and_cleans_410_stale_subscriptions(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "wp.db"
    eng, sf = create_engine_and_sessionmaker(f"sqlite+aiosqlite:///{db_file}")
    await init_db(eng)

    # 插入一条有效订阅 + 一条已失效订阅（模拟 410 Gone）
    async with sf() as db:
        from app.core.security import hash_password
        from app.models.user import User

        u = User(
            username="wp_user",
            nickname="苹果用户",
            password_hash=hash_password("123456"),
        )
        db.add(u)
        await db.commit()
        await db.refresh(u)

        await upsert_web_push_subscription(
            db,
            user_id=u.id,
            device_id="ios-ok",
            endpoint="https://web.push.apple.com/valid-device",
            p256dh="ValidKey1234567890",
            auth="ValidAuth12345",
        )
        await upsert_web_push_subscription(
            db,
            user_id=u.id,
            device_id="ios-stale",
            endpoint="https://web.push.apple.com/stale-device",
            p256dh="StaleKey1234567890",
            auth="StaleAuth12345",
        )

        sent_endpoints: list[str] = []

        def _fake_webpush(**kwargs: Any) -> None:
            # 严格校验传入 pywebpush 的确实是已解析好的 Vapid 对象，且 subject 不含 .local
            from py_vapid import Vapid01

            assert isinstance(kwargs["vapid_private_key"], Vapid01)
            claims = kwargs["vapid_claims"]
            assert ".local" not in claims["sub"]
            # 验证真实 VAPID 签名计算不会报错
            signed = kwargs["vapid_private_key"].sign(
                {"sub": claims["sub"], "aud": "https://web.push.apple.com"}
            )
            assert "Authorization" in signed

            ep = kwargs["subscription_info"]["endpoint"]
            if "stale-device" in ep:
                raise WebPushException("Gone", response=SimpleNamespace(status_code=410))
            sent_endpoints.append(ep)

        monkeypatch.setattr(webpush_provider, "webpush", _fake_webpush)

        provider = WebPushProvider()
        ok = await provider.send_alert(
            u.id,
            AlertPayload(
                sender_id=99,
                sender_name="妈妈",
                level="urgent",
                reason="急事",
                preview="快回电话",
                message_id=10,
            ),
            db=db,
        )
        assert ok is True
        assert sent_endpoints == ["https://web.push.apple.com/valid-device"]

        # 410 失效订阅应已被自动清理，数据库中只剩有效订阅
        remaining = list(
            (await db.execute(select(WebPushSubscription))).scalars().all()
        )
        assert len(remaining) == 1
        assert remaining[0].device_id == "ios-ok"

    await eng.dispose()
