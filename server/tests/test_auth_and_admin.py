"""
M1 自动化测试：账号注册（可复用邀请码）、多设备登录、会话失效与管理员权限控制。
"""

import pytest
from httpx import AsyncClient

from app.core.config import get_settings


@pytest.mark.asyncio
async def test_health_check(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_register_requires_valid_reusable_invite_code(client: AsyncClient) -> None:
    settings = get_settings()

    # 1. 错误邀请码应被拦截
    bad_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "alice",
            "password": "password123",
            "invite_code": "WRONG_CODE",
        },
    )
    assert bad_resp.status_code == 400

    # 2. 同一有效邀请码可重复用于多人注册
    resp1 = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "alice",
            "password": "password123",
            "invite_code": settings.default_invite_code,
            "nickname": "爱丽丝",
        },
    )
    assert resp1.status_code == 201
    assert resp1.json()["nickname"] == "爱丽丝"
    assert "password_hash" not in resp1.json()

    resp2 = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "bob",
            "password": "password123",
            "invite_code": settings.default_invite_code,
        },
    )
    assert resp2.status_code == 201

    # 3. 重复账号名应被拒绝
    dup_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "alice",
            "password": "password456",
            "invite_code": settings.default_invite_code,
        },
    )
    assert dup_resp.status_code == 409


@pytest.mark.asyncio
async def test_multi_device_login_and_logout_others(client: AsyncClient) -> None:
    settings = get_settings()
    await client.post(
        "/api/v1/auth/register",
        json={
            "username": "multi_user",
            "password": "password123",
            "invite_code": settings.default_invite_code,
        },
    )

    # 两台设备同时登录
    login1 = await client.post(
        "/api/v1/auth/login",
        json={
            "username": "multi_user",
            "password": "password123",
            "device_id": "phone-1",
            "device_name": "小米14",
            "platform": "android",
        },
    )
    login2 = await client.post(
        "/api/v1/auth/login",
        json={
            "username": "multi_user",
            "password": "password123",
            "device_id": "iphone-safari",
            "device_name": "iPhone Safari",
            "platform": "web_pwa",
        },
    )
    assert login1.status_code == 200
    assert login2.status_code == 200

    token1 = login1.json()["access_token"]
    token2 = login2.json()["access_token"]

    # 两台设备的令牌都能正常访问接口
    devices_resp = await client.get(
        "/api/v1/auth/devices",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert devices_resp.status_code == 200
    assert len(devices_resp.json()) == 2

    # 设备2执行“退出其他设备”，设备1令牌立刻失效，设备2拿到刷新后的新令牌
    logout_resp = await client.post(
        "/api/v1/auth/logout-others",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert logout_resp.status_code == 200
    new_token2 = logout_resp.json()["access_token"]

    old_device_check = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert old_device_check.status_code == 401

    new_device_check = await client.get(
        "/api/v1/auth/devices",
        headers={"Authorization": f"Bearer {new_token2}"},
    )
    assert new_device_check.status_code == 200
    assert len(new_device_check.json()) == 1
    assert new_device_check.json()[0]["device_id"] == "iphone-safari"


@pytest.mark.asyncio
async def test_admin_permissions_invite_codes_and_reset_password(
    client: AsyncClient,
) -> None:
    settings = get_settings()

    # 注册一名普通用户并登录
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "normal_u",
            "password": "oldpassword",
            "invite_code": settings.default_invite_code,
        },
    )
    user_id = reg.json()["id"]
    user_login = await client.post(
        "/api/v1/auth/login",
        json={"username": "normal_u", "password": "oldpassword"},
    )
    user_token = user_login.json()["access_token"]

    # 普通用户访问管理员接口必须返回 403
    forbidden = await client.get(
        "/api/v1/admin/users",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert forbidden.status_code == 403

    # 管理员登录
    admin_login = await client.post(
        "/api/v1/admin/login",
        json={
            "username": settings.admin_username,
            "password": settings.admin_password,
        },
    )
    assert admin_login.status_code == 200
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    # 新增一个邀请码，然后停用，验证停用后无法注册
    created_code = await client.post(
        "/api/v1/admin/invite-codes",
        json={"code": "FAMILY888", "note": "亲友专用"},
        headers=admin_headers,
    )
    assert created_code.status_code == 201
    code_id = created_code.json()["id"]

    disable_resp = await client.patch(
        f"/api/v1/admin/invite-codes/{code_id}",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert disable_resp.status_code == 200
    assert disable_resp.json()["is_active"] is False

    blocked_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "blocked_u",
            "password": "password123",
            "invite_code": "FAMILY888",
        },
    )
    assert blocked_reg.status_code == 400

    # 管理员重置普通用户密码：旧令牌失效，临时密码可以登录
    reset_resp = await client.post(
        f"/api/v1/admin/users/{user_id}/reset-password",
        json={},
        headers=admin_headers,
    )
    assert reset_resp.status_code == 200
    temp_pwd = reset_resp.json()["temporary_password"]
    assert len(temp_pwd) >= 8

    old_token_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert old_token_resp.status_code == 401

    relogin_resp = await client.post(
        "/api/v1/auth/login",
        json={"username": "normal_u", "password": temp_pwd},
    )
    assert relogin_resp.status_code == 200
