"""
M1 自动化测试：搜索用户、发送好友请求、查看请求列表、同意/拒绝与删除好友。
"""

import pytest
from httpx import AsyncClient

from app.core.config import get_settings


async def _register_and_login(
    client: AsyncClient, username: str, nickname: str
) -> tuple[int, dict[str, str]]:
    """测试辅助函数：快速注册并登录用户，返回 (user_id, auth_headers)。"""
    settings = get_settings()
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "password": "password123",
            "invite_code": settings.default_invite_code,
            "nickname": nickname,
        },
    )
    assert reg.status_code == 201
    login = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": "password123"},
    )
    assert login.status_code == 200
    return reg.json()["id"], {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
async def test_friend_request_accept_and_delete_flow(client: AsyncClient) -> None:
    alice_id, alice_headers = await _register_and_login(client, "alice_f", "爱丽丝")
    bob_id, bob_headers = await _register_and_login(client, "bob_f", "鲍勃")

    # 1. 搜索用户
    search_resp = await client.get(
        "/api/v1/friends/search?username=bob_f",
        headers=alice_headers,
    )
    assert search_resp.status_code == 200
    results = search_resp.json()
    assert len(results) == 1
    assert results[0]["username"] == "bob_f"
    assert results[0]["is_friend"] is False

    # 2. 不能添加自己为好友
    self_add = await client.post(
        "/api/v1/friends/requests",
        json={"target_username": "alice_f", "message": "加自己"},
        headers=alice_headers,
    )
    assert self_add.status_code == 400

    # 3. 爱丽丝向鲍勃发好友请求
    req_resp = await client.post(
        "/api/v1/friends/requests",
        json={"target_username": "bob_f", "message": "你好，我是爱丽丝"},
        headers=alice_headers,
    )
    assert req_resp.status_code == 201
    request_id = req_resp.json()["id"]

    # 重复发送应被拦截
    dup_req = await client.post(
        "/api/v1/friends/requests",
        json={"target_username": "bob_f", "message": "再发一次"},
        headers=alice_headers,
    )
    assert dup_req.status_code == 409

    # 4. 鲍勃查看收到的好友请求，待处理数为 1
    bob_reqs = await client.get("/api/v1/friends/requests", headers=bob_headers)
    assert bob_reqs.status_code == 200
    assert bob_reqs.json()["pending_incoming_count"] == 1
    assert bob_reqs.json()["incoming"][0]["message"] == "你好，我是爱丽丝"

    # 爱丽丝无权替鲍勃点同意
    illegal_accept = await client.post(
        f"/api/v1/friends/requests/{request_id}/accept",
        headers=alice_headers,
    )
    assert illegal_accept.status_code == 403

    # 5. 鲍勃同意好友申请
    accept_resp = await client.post(
        f"/api/v1/friends/requests/{request_id}/accept",
        headers=bob_headers,
    )
    assert accept_resp.status_code == 200
    assert accept_resp.json()["status"] == "accepted"

    # 6. 双方好友列表均已出现对方
    alice_friends = await client.get("/api/v1/friends", headers=alice_headers)
    bob_friends = await client.get("/api/v1/friends", headers=bob_headers)
    assert [f["friend_id"] for f in alice_friends.json()] == [bob_id]
    assert [f["friend_id"] for f in bob_friends.json()] == [alice_id]

    # 7. 删除好友后双方同步解除
    del_resp = await client.delete(f"/api/v1/friends/{bob_id}", headers=alice_headers)
    assert del_resp.status_code == 200

    alice_friends_after = await client.get("/api/v1/friends", headers=alice_headers)
    bob_friends_after = await client.get("/api/v1/friends", headers=bob_headers)
    assert alice_friends_after.json() == []
    assert bob_friends_after.json() == []


@pytest.mark.asyncio
async def test_friend_request_reject_flow(client: AsyncClient) -> None:
    _u1_id, u1_headers = await _register_and_login(client, "user_one", "用户一")
    _u2_id, u2_headers = await _register_and_login(client, "user_two", "用户二")

    req = await client.post(
        "/api/v1/friends/requests",
        json={"target_username": "user_two", "message": "加个好友"},
        headers=u1_headers,
    )
    request_id = req.json()["id"]

    reject = await client.post(
        f"/api/v1/friends/requests/{request_id}/reject",
        headers=u2_headers,
    )
    assert reject.status_code == 200
    assert reject.json()["status"] == "rejected"

    friends = await client.get("/api/v1/friends", headers=u2_headers)
    assert friends.json() == []
