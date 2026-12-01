"""
M2 自动化测试：
- 非好友越权发消息拦截；
- 云端全量存储、历史分页、未读红点与标记已读；
- 断线重连/多端增量同步（/messages/sync?after_id=...）；
- WebSocket 鉴权、低功耗 ping/pong、前后台状态追踪、多设备实时聊天广播与好友请求实时提醒。
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import get_settings
from app.core.database import (
    create_engine_and_sessionmaker,
    get_db,
    get_session_factory,
    init_db,
    seed_initial_data,
)
from app.main import create_app
from app.services.ws_manager import ws_manager


async def _make_friends(client: AsyncClient) -> tuple[int, str, int, str]:
    """辅助函数：注册并登录两个账号，完成好友申请并互相成为好友。"""
    settings = get_settings()
    u1_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "chat_alice",
            "password": "password123",
            "invite_code": settings.default_invite_code,
            "nickname": "爱丽丝",
        },
    )
    u2_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "chat_bob",
            "password": "password123",
            "invite_code": settings.default_invite_code,
            "nickname": "鲍勃",
        },
    )
    alice_id = u1_reg.json()["id"]
    bob_id = u2_reg.json()["id"]

    l1 = await client.post(
        "/api/v1/auth/login",
        json={"username": "chat_alice", "password": "password123", "device_id": "a-phone"},
    )
    l2 = await client.post(
        "/api/v1/auth/login",
        json={"username": "chat_bob", "password": "password123", "device_id": "b-phone"},
    )
    t1 = l1.json()["access_token"]
    t2 = l2.json()["access_token"]

    req = await client.post(
        "/api/v1/friends/requests",
        json={"target_username": "chat_bob", "message": "加好友测试"},
        headers={"Authorization": f"Bearer {t1}"},
    )
    req_id = req.json()["id"]
    await client.post(
        f"/api/v1/friends/requests/{req_id}/accept",
        headers={"Authorization": f"Bearer {t2}"},
    )
    return alice_id, t1, bob_id, t2


@pytest.mark.asyncio
async def test_non_friend_cannot_send_or_read_messages(client: AsyncClient) -> None:
    settings = get_settings()
    r1 = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "stranger_a",
            "password": "password123",
            "invite_code": settings.default_invite_code,
        },
    )
    r2 = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "stranger_b",
            "password": "password123",
            "invite_code": settings.default_invite_code,
        },
    )
    _a_id, b_id = r1.json()["id"], r2.json()["id"]
    login = await client.post(
        "/api/v1/auth/login",
        json={"username": "stranger_a", "password": "password123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    send_resp = await client.post(
        "/api/v1/messages",
        json={"receiver_id": b_id, "content_text": "陌生人搭讪"},
        headers=headers,
    )
    assert send_resp.status_code == 403

    hist_resp = await client.get(f"/api/v1/messages/{b_id}", headers=headers)
    assert hist_resp.status_code == 403


@pytest.mark.asyncio
async def test_http_chat_pagination_unread_and_incremental_sync(
    client: AsyncClient,
) -> None:
    alice_id, alice_token, bob_id, bob_token = await _make_friends(client)
    alice_headers = {"Authorization": f"Bearer {alice_token}"}
    bob_headers = {"Authorization": f"Bearer {bob_token}"}

    # 爱丽丝连发 4 条消息（验证可扩展 payload 字段正常落库）
    sent_ids: list[int] = []
    for idx in range(1, 5):
        resp = await client.post(
            "/api/v1/messages",
            json={
                "receiver_id": bob_id,
                "msg_type": "text",
                "content_text": f"第 {idx} 条消息",
                "payload": {"client_hint": f"m{idx}"},
            },
            headers=alice_headers,
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["msg_type"] == "text"
        assert body["is_ai_reply"] is False
        assert body["payload"] == {"client_hint": f"m{idx}"}
        sent_ids.append(body["id"])

    # 鲍勃的好友列表应显示 4 条未读与最新预览
    bob_friends = await client.get("/api/v1/friends", headers=bob_headers)
    assert bob_friends.status_code == 200
    assert bob_friends.json()[0]["unread_count"] == 4
    assert bob_friends.json()[0]["last_message_preview"] == "第 4 条消息"

    # 分页查询：先查最近 2 条，再用 before_id 向上翻页查更早 2 条
    page1 = await client.get(
        f"/api/v1/messages/{alice_id}?limit=2", headers=bob_headers
    )
    assert page1.status_code == 200
    assert page1.json()["has_more"] is True
    assert [m["content_text"] for m in page1.json()["items"]] == ["第 3 条消息", "第 4 条消息"]

    first_id_in_page1 = page1.json()["items"][0]["id"]
    page2 = await client.get(
        f"/api/v1/messages/{alice_id}?before_id={first_id_in_page1}&limit=2",
        headers=bob_headers,
    )
    assert page2.status_code == 200
    assert page2.json()["has_more"] is False
    assert [m["content_text"] for m in page2.json()["items"]] == ["第 1 条消息", "第 2 条消息"]

    # 增量同步：假设鲍勃换了新设备，只同步过第 2 条，拉取之后的所有新消息
    sync_resp = await client.get(
        f"/api/v1/messages/sync?after_id={sent_ids[1]}",
        headers=bob_headers,
    )
    assert sync_resp.status_code == 200
    assert [m["id"] for m in sync_resp.json()["items"]] == [sent_ids[2], sent_ids[3]]
    assert sync_resp.json()["latest_id"] == sent_ids[3]

    # 标记已读后，好友列表未读红点归零
    read_resp = await client.post(
        f"/api/v1/messages/{alice_id}/read", headers=bob_headers
    )
    assert read_resp.status_code == 200
    assert read_resp.json()["marked_count"] == 4

    bob_friends_after = await client.get("/api/v1/friends", headers=bob_headers)
    assert bob_friends_after.json()[0]["unread_count"] == 0


def test_websocket_multi_device_realtime_and_client_state(tmp_path: Path) -> None:
    """端到端测试 WebSocket：鉴权拒绝、ping/pong、前后台状态与多设备实时同步。"""
    import asyncio

    ws_manager.reset_for_tests()
    db_file = tmp_path / "ws_test.db"
    test_engine, test_session_factory = create_engine_and_sessionmaker(
        f"sqlite+aiosqlite:///{db_file}"
    )

    async def _setup() -> None:
        await init_db(test_engine)
        await seed_initial_data(test_session_factory)

    asyncio.run(_setup())

    app = create_app(enable_lifespan=False)

    async def _override_get_db():
        async with test_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_session_factory] = lambda: test_session_factory

    settings = get_settings()

    with TestClient(app) as tc:
        # 1. 无效 Token 连接 WS 必须被 4001 拒绝
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with tc.websocket_connect("/ws?token=invalid-token"):
                pass
        assert exc_info.value.code == 4001

        # 2. 注册并登录 Alice（两台设备）与 Bob（一台设备），互加好友
        a_reg = tc.post(
            "/api/v1/auth/register",
            json={
                "username": "ws_alice",
                "password": "password123",
                "invite_code": settings.default_invite_code,
            },
        )
        b_reg = tc.post(
            "/api/v1/auth/register",
            json={
                "username": "ws_bob",
                "password": "password123",
                "invite_code": settings.default_invite_code,
            },
        )
        alice_id, bob_id = a_reg.json()["id"], b_reg.json()["id"]

        a_dev1_token = tc.post(
            "/api/v1/auth/login",
            json={"username": "ws_alice", "password": "password123", "device_id": "a-android"},
        ).json()["access_token"]
        a_dev2_token = tc.post(
            "/api/v1/auth/login",
            json={"username": "ws_alice", "password": "password123", "device_id": "a-safari"},
        ).json()["access_token"]
        b_token = tc.post(
            "/api/v1/auth/login",
            json={"username": "ws_bob", "password": "password123", "device_id": "b-android"},
        ).json()["access_token"]

        req_id = tc.post(
            "/api/v1/friends/requests",
            json={"target_username": "ws_bob", "message": "ws 测试"},
            headers={"Authorization": f"Bearer {a_dev1_token}"},
        ).json()["id"]
        tc.post(
            f"/api/v1/friends/requests/{req_id}/accept",
            headers={"Authorization": f"Bearer {b_token}"},
        )

        # 3. 三台设备同时建立 WebSocket 长连接
        with (
            tc.websocket_connect(f"/ws?token={a_dev1_token}&device_id=a-android") as ws_a1,
            tc.websocket_connect(f"/ws?token={a_dev2_token}&device_id=a-safari") as ws_a2,
            tc.websocket_connect(f"/ws?token={b_token}&device_id=b-android") as ws_b,
        ):
            assert ws_a1.receive_json()["type"] == "ws.connected"
            assert ws_a2.receive_json()["type"] == "ws.connected"
            assert ws_b.receive_json()["type"] == "ws.connected"

            # 测试心跳 ping/pong
            ws_a1.send_json({"type": "ping"})
            assert ws_a1.receive_json()["type"] == "pong"

            # 测试前后台状态追踪（为 M3 是否跳过 AI 评估打地基）
            ws_b.send_json(
                {"type": "client.state", "app_state": "foreground", "active_friend_id": alice_id}
            )
            assert ws_b.receive_json()["type"] == "client.state.ack"
            assert ws_manager.is_user_actively_viewing_chat(bob_id, alice_id) is True

            ws_b.send_json({"type": "client.state", "app_state": "background"})
            assert ws_b.receive_json()["type"] == "client.state.ack"
            assert ws_manager.is_user_actively_viewing_chat(bob_id, alice_id) is False

            # Alice 设备1发消息 -> 设备1收到 chat.ack，Alice 设备2和 Bob 均实时收到 chat.message
            ws_a1.send_json(
                {
                    "type": "chat.send",
                    "receiver_id": bob_id,
                    "msg_type": "text",
                    "content_text": "你好鲍勃，多端同步测试！",
                    "client_msg_id": "local-001",
                }
            )
            ack = ws_a1.receive_json()
            assert ack["type"] == "chat.ack"
            assert ack["client_msg_id"] == "local-001"
            assert ack["data"]["content_text"] == "你好鲍勃，多端同步测试！"

            bob_event = ws_b.receive_json()
            assert bob_event["type"] == "chat.message"
            assert bob_event["data"]["content_text"] == "你好鲍勃，多端同步测试！"

            alice_other_device_event = ws_a2.receive_json()
            assert alice_other_device_event["type"] == "chat.message"
            assert alice_other_device_event["data"]["id"] == ack["data"]["id"]

    ws_manager.reset_for_tests()
    asyncio.run(test_engine.dispose())
