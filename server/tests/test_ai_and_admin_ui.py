"""
M3 自动化测试（离线 Mock OpenAI 接口，零 API 费用）：
- 管理员 WebUI (/admin/) 可正常访问；
- OpenAI 兼容配置加密与脱敏、动态拉取可用模型列表；
- 推理强度 reasoning_effort 不受支持时自动降级重试；
- AI 权限双开关（未获批禁止开启 -> 申请 -> 同意 -> 开关生效 -> 撤销自动关闭）；
- 碎消息防抖合并 + 历史上下文 + 不重要消息 AI 自动回复 + 严防 AI 互聊死循环；
- 紧急消息离线暂存与 WebSocket 重连补发（含全屏开关关闭时自动降级）；
- AI 接口报错/超时安全兜底（绝不乱发自动回复并写入评估日志）。
"""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient
from openai import BadRequestError

from app.core.config import get_settings
from app.core.database import (
    create_engine_and_sessionmaker,
    get_db,
    get_session_factory,
    init_db,
    seed_initial_data,
)
from app.main import create_app
from app.services import ai_config_service, ai_evaluator, chat_service
from app.services.ai_evaluator import ai_coordinator
from app.services.ws_manager import ws_manager


async def _admin_headers(client: AsyncClient) -> dict[str, str]:
    settings = get_settings()
    resp = await client.post(
        "/api/v1/admin/login",
        json={"username": settings.admin_username, "password": settings.admin_password},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _register_login_pair_as_friends(
    client: AsyncClient, u1: str, u2: str
) -> tuple[int, dict[str, str], int, dict[str, str]]:
    settings = get_settings()
    r1 = await client.post(
        "/api/v1/auth/register",
        json={"username": u1, "password": "password123", "invite_code": settings.default_invite_code},
    )
    r2 = await client.post(
        "/api/v1/auth/register",
        json={"username": u2, "password": "password123", "invite_code": settings.default_invite_code},
    )
    id1, id2 = r1.json()["id"], r2.json()["id"]
    t1 = (
        await client.post("/api/v1/auth/login", json={"username": u1, "password": "password123"})
    ).json()["access_token"]
    t2 = (
        await client.post("/api/v1/auth/login", json={"username": u2, "password": "password123"})
    ).json()["access_token"]
    h1, h2 = {"Authorization": f"Bearer {t1}"}, {"Authorization": f"Bearer {t2}"}

    req = await client.post(
        "/api/v1/friends/requests", json={"target_username": u2}, headers=h1
    )
    await client.post(f"/api/v1/friends/requests/{req.json()['id']}/accept", headers=h2)
    return id1, h1, id2, h2


@pytest.mark.asyncio
async def test_admin_webui_and_ai_config_models(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. 零构建管理后台可正常访问
    ui_resp = await client.get("/admin/")
    assert ui_resp.status_code == 200
    assert "EzChat 管理后台" in ui_resp.text

    headers = await _admin_headers(client)

    # 2. 保存配置并验证 API Key 脱敏且更新其他项时不覆盖原 Key
    save_resp = await client.put(
        "/api/v1/admin/ai-config",
        json={
            "openai_base_url": "https://mock.openai.local/v1",
            "openai_api_key": "sk-test-secret-key-7890",
            "openai_model": "gpt-4o-mini",
            "openai_reasoning_effort": "medium",
            "ai_debounce_seconds": 5,
            "ai_context_count": 12,
        },
        headers=headers,
    )
    assert save_resp.status_code == 200
    body = save_resp.json()
    assert body["has_api_key"] is True
    assert body["openai_api_key_masked"] == "sk-t****7890"
    assert "sk-test-secret-key-7890" not in str(body)

    # 修改模型但留空 Key，原 Key 应保留
    save_resp2 = await client.put(
        "/api/v1/admin/ai-config",
        json={"openai_model": "deepseek-chat"},
        headers=headers,
    )
    assert save_resp2.status_code == 200
    assert save_resp2.json()["has_api_key"] is True
    assert save_resp2.json()["openai_model"] == "deepseek-chat"

    # 3. 模拟拉取远程 /models 列表
    class _FakeModelsClient:
        def __init__(self, **_kwargs: Any) -> None:
            self.models = SimpleNamespace(list=self._list)

        async def _list(self) -> Any:
            return SimpleNamespace(
                data=[SimpleNamespace(id="o3-mini"), SimpleNamespace(id="deepseek-chat")]
            )

        async def close(self) -> None:
            pass

    monkeypatch.setattr(ai_config_service, "AsyncOpenAI", _FakeModelsClient)
    models_resp = await client.post("/api/v1/admin/ai-config/models", json={}, headers=headers)
    assert models_resp.status_code == 200
    assert models_resp.json()["models"] == ["deepseek-chat", "o3-mini"]


@pytest.mark.asyncio
async def test_reasoning_effort_auto_downgrade_and_online_test_box(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = await _admin_headers(client)
    await client.put(
        "/api/v1/admin/ai-config",
        json={
            "openai_base_url": "https://mock.openai.local/v1",
            "openai_api_key": "sk-mock-key-123456",
            "openai_model": "custom-non-reasoning-model",
            "openai_reasoning_effort": "high",
        },
        headers=headers,
    )

    seen_calls: list[dict[str, Any]] = []

    class _FakeDowngradeClient:
        def __init__(self, **_kwargs: Any) -> None:
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self._create)
            )

        async def _create(self, **kwargs: Any) -> Any:
            seen_calls.append(dict(kwargs))
            # 第一次带 reasoning_effort 时模拟第三方接口报 400 不支持该参数
            if "reasoning_effort" in kwargs:
                req = httpx.Request("POST", "https://mock.openai.local/v1/chat/completions")
                resp = httpx.Response(400, request=req)
                raise BadRequestError("reasoning_effort not supported", response=resp, body={})
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content='```json\n{"level": "urgent", "reason": "钥匙锁屋里急需处理", "auto_reply": ""}\n```'
                        )
                    )
                ]
            )

        async def close(self) -> None:
            pass

    monkeypatch.setattr(ai_evaluator, "AsyncOpenAI", _FakeDowngradeClient)

    test_resp = await client.post(
        "/api/v1/admin/ai-config/test",
        json={
            "context_messages": ["我出门倒个垃圾"],
            "new_messages": ["完蛋了门反锁了", "快回来给我开门！"],
            "enable_auto_reply": True,
        },
        headers=headers,
    )
    assert test_resp.status_code == 200
    data = test_resp.json()
    assert data["level"] == "urgent"
    assert data["reasoning_effort"] == "none(降级)"
    assert data["auto_reply"] == ""
    assert len(seen_calls) == 2
    assert "reasoning_effort" in seen_calls[0]
    assert "reasoning_effort" not in seen_calls[1]


@pytest.mark.asyncio
async def test_ai_dual_switch_approval_flow(client: AsyncClient) -> None:
    admin_h = await _admin_headers(client)
    uid, user_h, _uid2, _h2 = await _register_login_pair_as_friends(
        client, "perm_u1", "perm_u2"
    )

    # 1. 未审批前强行打开开关必须被 403 拦截
    blocked = await client.patch(
        "/api/v1/ai/preferences",
        json={"client_enabled": True},
        headers=user_h,
    )
    assert blocked.status_code == 403

    # 2. 提交申请 -> pending
    req_resp = await client.post("/api/v1/ai/request", headers=user_h)
    assert req_resp.status_code == 200
    assert req_resp.json()["approval_status"] == "pending"

    # 3. 管理员同意 -> approved
    approve_resp = await client.post(
        f"/api/v1/admin/ai-permissions/{uid}/approve", headers=admin_h
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["approval_status"] == "approved"

    # 4. 用户开启三项开关并设置个人回复状态
    pref_resp = await client.patch(
        "/api/v1/ai/preferences",
        json={
            "client_enabled": True,
            "fullscreen_enabled": True,
            "auto_reply_enabled": True,
            "auto_reply_persona": "正在开会，预计下午4点结束",
        },
        headers=user_h,
    )
    assert pref_resp.status_code == 200
    assert pref_resp.json()["effective_active"] is True
    assert pref_resp.json()["auto_reply_enabled"] is True

    # 5. 管理员随时撤销权限 -> 所有开关自动关闭
    revoke_resp = await client.post(
        f"/api/v1/admin/ai-permissions/{uid}/revoke",
        json={"reason": "暂停使用"},
        headers=admin_h,
    )
    assert revoke_resp.status_code == 200
    assert revoke_resp.json()["approval_status"] == "revoked"
    assert revoke_resp.json()["client_enabled"] is False
    assert revoke_resp.json()["auto_reply_enabled"] is False
    assert revoke_resp.json()["effective_active"] is False


@pytest.mark.asyncio
async def test_debounce_batch_auto_reply_and_anti_infinite_loop(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """核心场景：验证碎消息防抖合并 + 上下文拼接 + 不重要自动回复 + 绝不陷入双 AI 互聊死循环。"""
    admin_h = await _admin_headers(client)
    alice_id, alice_h, bob_id, bob_h = await _register_login_pair_as_friends(
        client, "loop_alice", "loop_bob"
    )

    # 配置短防抖（1秒）便于快速测试合并效果
    await client.put(
        "/api/v1/admin/ai-config",
        json={
            "openai_base_url": "https://mock.openai.local/v1",
            "openai_api_key": "sk-mock-loop-key",
            "openai_model": "gpt-4o-mini",
            "ai_debounce_seconds": 1,
            "ai_debounce_max_seconds": 5,
            "ai_context_count": 12,
        },
        headers=admin_h,
    )

    # 双方都获批且都打开“AI 判断 + 不重要消息自动回复”——专门检验是否防死循环！
    for uid, h in ((alice_id, alice_h), (bob_id, bob_h)):
        await client.post(f"/api/v1/admin/ai-permissions/{uid}/approve", headers=admin_h)
        await client.patch(
            "/api/v1/ai/preferences",
            json={
                "client_enabled": True,
                "auto_reply_enabled": True,
                "auto_reply_persona": "正在开车，晚点回复",
            },
            headers=h,
        )

    llm_calls: list[list[dict[str, str]]] = []

    class _FakeAutoReplyClient:
        def __init__(self, **_kwargs: Any) -> None:
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self._create)
            )

        async def _create(self, **kwargs: Any) -> Any:
            llm_calls.append(kwargs["messages"])
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content='{"level": "normal", "reason": "日常寒暄闲聊", "auto_reply": "我现在正在开车，晚点看到立刻回你哦~"}'
                        )
                    )
                ]
            )

        async def close(self) -> None:
            pass

    monkeypatch.setattr(ai_evaluator, "AsyncOpenAI", _FakeAutoReplyClient)

    # 爱丽丝在 1 秒内连发 2 条碎消息给鲍勃
    await client.post(
        "/api/v1/messages",
        json={"receiver_id": bob_id, "content_text": "在吗"},
        headers=alice_h,
    )
    await client.post(
        "/api/v1/messages",
        json={"receiver_id": bob_id, "content_text": "今天晚霞好好看呀"},
        headers=alice_h,
    )

    # 等待防抖任务执行完毕
    await ai_coordinator.flush_all_for_tests()
    await asyncio.sleep(0.05)

    # 1. 两句碎消息应被合并为【仅 1 次】大模型调用，且鲍勃的 AI 自动回复绝不再触发爱丽丝的 AI！
    assert len(llm_calls) == 1
    user_prompt = llm_calls[0][1]["content"]
    assert "在吗" in user_prompt
    assert "今天晚霞好好看呀" in user_prompt

    # 2. 聊天历史里应出现鲍勃发出的 AI 自动回复消息，且 is_ai_reply == True
    hist = await client.get(f"/api/v1/messages/{bob_id}", headers=alice_h)
    items = hist.json()["items"]
    assert len(items) == 3
    assert items[-1]["sender_id"] == bob_id
    assert items[-1]["is_ai_reply"] is True
    assert "开车" in items[-1]["content_text"]

    # 3. 管理员评估日志中已记录该次评估
    logs = await client.get("/api/v1/admin/ai-logs", headers=admin_h)
    assert len(logs.json()) == 1
    assert logs.json()[0]["level"] == "normal"


def test_offline_urgent_alert_flushed_on_ws_reconnect_and_error_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """端到端测试：离线紧急提醒暂存 + 重连补发（含全屏开关关闭降级）及 AI 报错兜底。"""
    ws_manager.reset_for_tests()
    ai_coordinator.reset_for_tests()

    db_file = tmp_path / "m3_ws.db"
    test_engine, test_session_factory = create_engine_and_sessionmaker(
        f"sqlite+aiosqlite:///{db_file}"
    )

    async def _setup() -> None:
        await init_db(test_engine)
        await seed_initial_data(test_session_factory)

    asyncio.run(_setup())
    ai_coordinator.set_session_factory_provider(lambda: test_session_factory)
    chat_service.register_message_created_hook(ai_coordinator.on_message_created)

    app = create_app(enable_lifespan=False)

    async def _override_get_db():
        async with test_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_session_factory] = lambda: test_session_factory

    settings = get_settings()

    class _FakeUrgentClient:
        def __init__(self, **_kwargs: Any) -> None:
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self._create)
            )

        async def _create(self, **_kwargs: Any) -> Any:
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content='{"level": "urgent", "reason": "突发紧急状况", "auto_reply": ""}'
                        )
                    )
                ]
            )

        async def close(self) -> None:
            pass

    monkeypatch.setattr(ai_evaluator, "AsyncOpenAI", _FakeUrgentClient)

    with TestClient(app) as tc:
        admin_tok = tc.post(
            "/api/v1/admin/login",
            json={"username": settings.admin_username, "password": settings.admin_password},
        ).json()["access_token"]
        admin_h = {"Authorization": f"Bearer {admin_tok}"}

        tc.put(
            "/api/v1/admin/ai-config",
            json={
                "openai_base_url": "https://mock.openai.local/v1",
                "openai_api_key": "sk-mock-key",
                "openai_model": "gpt-4o-mini",
                "ai_debounce_seconds": 0,
            },
            headers=admin_h,
        )

        # 注册两个好友
        a_id = tc.post(
            "/api/v1/auth/register",
            json={"username": "al_a", "password": "password123", "invite_code": settings.default_invite_code},
        ).json()["id"]
        b_id = tc.post(
            "/api/v1/auth/register",
            json={"username": "al_b", "password": "password123", "invite_code": settings.default_invite_code},
        ).json()["id"]
        a_tok = tc.post("/api/v1/auth/login", json={"username": "al_a", "password": "password123"}).json()["access_token"]
        b_tok = tc.post("/api/v1/auth/login", json={"username": "al_b", "password": "password123"}).json()["access_token"]
        a_h, b_h = {"Authorization": f"Bearer {a_tok}"}, {"Authorization": f"Bearer {b_tok}"}

        req_id = tc.post("/api/v1/friends/requests", json={"target_username": "al_b"}, headers=a_h).json()["id"]
        tc.post(f"/api/v1/friends/requests/{req_id}/accept", headers=b_h)

        # 给 Bob 授权 AI，但刻意关闭 fullscreen_enabled（验证 urgent 会安全降级为 important）
        tc.post(f"/api/v1/admin/ai-permissions/{b_id}/approve", headers=admin_h)
        tc.patch(
            "/api/v1/ai/preferences",
            json={"client_enabled": True, "fullscreen_enabled": False},
            headers=b_h,
        )

        # 此时 Bob 完全离线，Alice 发送紧急消息 -> 服务端暂存到 pending_notifications
        tc.post(
            "/api/v1/messages",
            json={"receiver_id": b_id, "content_text": "出急事了快回我电话！"},
            headers=a_h,
        )
        # 在同一事件循环中等待后台防抖任务彻底落库 pending_notifications
        tc.portal.call(ai_coordinator.flush_all_for_tests)

        # Bob 重连 WebSocket -> 立刻补发刚暂存的提醒，且 level 被降级为 important
        with tc.websocket_connect(f"/ws?token={b_tok}&device_id=b-phone") as ws_b:
            assert ws_b.receive_json()["type"] == "ws.connected"
            alert_evt = ws_b.receive_json()
            assert alert_evt["type"] == "alert.trigger"
            assert alert_evt["data"]["original_level"] == "urgent"
            assert alert_evt["data"]["level"] == "important"
            assert alert_evt["data"]["sender_id"] == a_id

        # 在同一事件循环内优雅释放测试数据库引擎，避免 aiosqlite 后台关闭任务悬空
        tc.portal.call(test_engine.dispose)

    chat_service.register_message_created_hook(None)
    ai_coordinator.reset_for_tests()
    ws_manager.reset_for_tests()


@pytest.mark.asyncio
async def test_ai_error_fallback_never_sends_auto_reply(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AI 接口崩溃/超时时必须安全兜底：按兜底等级记录日志，绝不乱发自动回复。"""
    admin_h = await _admin_headers(client)
    alice_id, alice_h, bob_id, bob_h = await _register_login_pair_as_friends(
        client, "err_alice", "err_bob"
    )

    await client.put(
        "/api/v1/admin/ai-config",
        json={
            "openai_base_url": "https://mock.openai.local/v1",
            "openai_api_key": "sk-mock-err-key",
            "openai_model": "gpt-4o-mini",
            "ai_debounce_seconds": 0,
            "ai_fallback_level": "important",
        },
        headers=admin_h,
    )
    await client.post(f"/api/v1/admin/ai-permissions/{bob_id}/approve", headers=admin_h)
    await client.patch(
        "/api/v1/ai/preferences",
        json={"client_enabled": True, "auto_reply_enabled": True},
        headers=bob_h,
    )

    class _BrokenClient:
        def __init__(self, **_kwargs: Any) -> None:
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self._create)
            )

        async def _create(self, **_kwargs: Any) -> Any:
            raise RuntimeError("模拟远程接口超时或断网")

        async def close(self) -> None:
            pass

    monkeypatch.setattr(ai_evaluator, "AsyncOpenAI", _BrokenClient)

    await client.post(
        "/api/v1/messages",
        json={"receiver_id": bob_id, "content_text": "你好，有个事问一下"},
        headers=alice_h,
    )
    await ai_coordinator.flush_all_for_tests()
    await asyncio.sleep(0.05)

    # 聊天记录中只有爱丽丝发的那 1 条，绝不能乱发自动回复
    hist = await client.get(f"/api/v1/messages/{bob_id}", headers=alice_h)
    assert len(hist.json()["items"]) == 1

    # 评估日志应忠实记录兜底等级与报错原因
    logs = await client.get("/api/v1/admin/ai-logs", headers=admin_h)
    assert len(logs.json()) == 1
    assert logs.json()[0]["is_fallback"] is True
    assert logs.json()[0]["level"] == "important"
    assert "模拟远程接口超时" in logs.json()[0]["error_message"]
