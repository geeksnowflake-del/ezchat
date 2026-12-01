"""
AI 异步评估与不重要消息自动回复引擎：
1. 碎消息滑动防抖合并（默认停顿 6 秒触发，最长等 20 秒），避免对方连发几句刷爆 API；
2. 拼接最近历史聊天上下文（默认 12 条），准确判断整段对话的重要与紧急程度；
3. 支持 reasoning_effort 推理强度控制，并在第三方模型不支持时自动去参数降级重试；
4. 铁律防死循环：凡 is_ai_reply=True 的消息直接跳过，绝不再触发对方 AI；
5. 超时或报错时严格兜底（不发自动回复，按兜底等级通知并落库评估日志）。
"""

import asyncio
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from openai import AsyncOpenAI, BadRequestError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import get_session_factory
from app.models.ai import AiEvaluationLog, AiPermission
from app.models.message import Message
from app.models.user import User
from app.schemas.message import MessageItemResponse
from app.services import chat_service
from app.services.ai_config_service import RuntimeAiConfig, load_runtime_ai_config
from app.services.notifier.base import AlertPayload
from app.services.notifier.dispatcher import notification_dispatcher
from app.services.ws_manager import ws_manager


@dataclass
class EvaluationOutcome:
    """单次 AI 判断（及可选自动回复）的标准结构化结果。"""

    level: str  # "normal" | "important" | "urgent"
    reason: str
    auto_reply: str
    model_used: str
    reasoning_effort: str
    latency_ms: int
    is_fallback: bool = False
    error_message: str = ""


def _build_llm_messages(
    *,
    cfg: RuntimeAiConfig,
    context_lines: list[str],
    new_message_lines: list[str],
    allow_auto_reply: bool,
    auto_reply_persona: str,
) -> list[dict[str, str]]:
    """构造发给大模型的系统提示词与对话上下文。"""
    system_parts = [cfg.ai_system_prompt]
    if allow_auto_reply:
        system_parts.append(cfg.ai_auto_reply_prompt)
        if auto_reply_persona.strip():
            system_parts.append(f"接收方当前个人状态/回复偏好：{auto_reply_persona.strip()}")
    else:
        system_parts.append("当前未开启自动回复功能，auto_reply 字段必须返回空字符串 \"\"。")

    system_parts.append(
        "你必须严格只输出一个合法 JSON 对象，不要包含额外解释文字，字段如下：\n"
        '{"level": "normal|important|urgent", "reason": "不超过40字的中文判定理由", '
        '"auto_reply": "仅当 level 为 normal 且允许自动回复时填写简短回复，否则为空字符串"}'
    )

    user_sections: list[str] = []
    if context_lines:
        user_sections.append("【近期历史聊天上下文（从旧到新）】\n" + "\n".join(context_lines))
    else:
        user_sections.append("【近期历史聊天上下文】\n（暂无更早历史消息）")

    user_sections.append("【对方刚刚新发的待判断消息】\n" + "\n".join(new_message_lines))

    return [
        {"role": "system", "content": "\n\n".join(system_parts)},
        {"role": "user", "content": "\n\n".join(user_sections)},
    ]


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """容错解析模型输出：兼容纯 JSON 与 Markdown ```json ... ``` 包裹。"""
    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fence_match:
        text = fence_match.group(1)
    elif not text.startswith("{"):
        brace_match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if brace_match:
            text = brace_match.group(0)
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("模型返回的 JSON 根节点不是对象")
    return data


async def evaluate_with_llm(
    cfg: RuntimeAiConfig,
    *,
    context_lines: list[str],
    new_message_lines: list[str],
    allow_auto_reply: bool,
    auto_reply_persona: str = "",
) -> EvaluationOutcome:
    """调用 OpenAI 兼容接口执行重要度分级与可选自动回复（内置超时与参数降级兜底）。"""
    start_ts = time.perf_counter()

    if not cfg.openai_api_key or not cfg.openai_model:
        return EvaluationOutcome(
            level=cfg.ai_fallback_level,
            reason="管理员尚未完成 AI 接口或模型配置，已按兜底策略处理",
            auto_reply="",
            model_used=cfg.openai_model or "(未配置)",
            reasoning_effort=cfg.openai_reasoning_effort,
            latency_ms=0,
            is_fallback=True,
            error_message="未配置 OpenAI API Key 或模型",
        )

    messages_payload = _build_llm_messages(
        cfg=cfg,
        context_lines=context_lines,
        new_message_lines=new_message_lines,
        allow_auto_reply=allow_auto_reply,
        auto_reply_persona=auto_reply_persona,
    )

    client = AsyncOpenAI(
        api_key=cfg.openai_api_key,
        base_url=cfg.openai_base_url,
        timeout=float(cfg.ai_timeout_seconds),
        max_retries=0,
    )
    used_effort = cfg.openai_reasoning_effort
    try:
        kwargs: dict[str, Any] = {
            "model": cfg.openai_model,
            "messages": messages_payload,
            "temperature": 0.2,
        }
        if cfg.openai_reasoning_effort != "none":
            kwargs["reasoning_effort"] = cfg.openai_reasoning_effort

        try:
            completion = await asyncio.wait_for(
                client.chat.completions.create(**kwargs),
                timeout=float(cfg.ai_timeout_seconds),
            )
        except BadRequestError as bad_req:
            # 第三方或非推理模型不支持 reasoning_effort 时，自动去掉该参数重试一次
            if "reasoning_effort" in kwargs:
                kwargs.pop("reasoning_effort", None)
                used_effort = "none(降级)"
                completion = await asyncio.wait_for(
                    client.chat.completions.create(**kwargs),
                    timeout=float(cfg.ai_timeout_seconds),
                )
            else:
                raise bad_req

        raw_content = (completion.choices[0].message.content or "").strip()
        parsed = _extract_json_object(raw_content)

        level = str(parsed.get("level", "")).strip().lower()
        if level not in ("normal", "important", "urgent"):
            raise ValueError(f"模型返回了非法等级: {level!r}")

        reason = str(parsed.get("reason", "")).strip() or "AI 已完成评估"
        auto_reply = str(parsed.get("auto_reply", "")).strip()
        # 仅当明确判定为 normal 且用户开启自动回复时，才保留自动回复文本
        if level != "normal" or not allow_auto_reply:
            auto_reply = ""

        latency_ms = int((time.perf_counter() - start_ts) * 1000)
        return EvaluationOutcome(
            level=level,
            reason=reason[:200],
            auto_reply=auto_reply[:500],
            model_used=cfg.openai_model,
            reasoning_effort=used_effort,
            latency_ms=latency_ms,
            is_fallback=False,
        )
    except Exception as exc:
        latency_ms = int((time.perf_counter() - start_ts) * 1000)
        if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
            err_text = (
                f"请求超时（超过 {cfg.ai_timeout_seconds} 秒），"
                "建议在后台适当调大超时时间或降低推理强度"
            )
        else:
            err_text = str(exc).strip() or type(exc).__name__
        return EvaluationOutcome(
            level=cfg.ai_fallback_level,
            reason="AI 服务超时或返回异常，已按安全兜底策略处理",
            auto_reply="",  # 异常兜底绝不发送自动回复
            model_used=cfg.openai_model,
            reasoning_effort=used_effort,
            latency_ms=latency_ms,
            is_fallback=True,
            error_message=err_text[:400],
        )
    finally:
        await client.close()


@dataclass
class _PendingBatch:
    """同一发送者给同一接收者的碎消息防抖缓冲批次。"""

    message_ids: list[int] = field(default_factory=list)
    first_enqueued_at: float = field(default_factory=time.monotonic)
    task: asyncio.Task[None] | None = None


class AiDebounceCoordinator:
    """碎消息滑动防抖协调器：挂载到消息创建钩子上异步运行，绝不阻塞聊天送达。"""

    def __init__(self) -> None:
        self._batches: dict[tuple[int, int], _PendingBatch] = {}
        self._active_tasks: set[asyncio.Task[None]] = set()
        self._session_factory_provider: Callable[
            [], async_sessionmaker[AsyncSession]
        ] = get_session_factory

    def set_session_factory_provider(
        self, provider: Callable[[], async_sessionmaker[AsyncSession]]
    ) -> None:
        """供测试环境注入临时 SQLite 会话工厂。"""
        self._session_factory_provider = provider

    async def on_message_created(self, msg: MessageItemResponse) -> None:
        """消息落库钩子：过滤 AI 代回与正在看窗场景后，进入滑动防抖队列。"""
        # 铁律：凡是 AI 自动回复发出的消息，绝不再触发对方 AI，杜绝死循环！
        if msg.is_ai_reply:
            return

        # 接收方任意一台设备正在前台看当前聊天窗，无需打扰或代回
        if ws_manager.is_user_actively_viewing_chat(msg.receiver_id, msg.sender_id):
            return

        session_factory = self._session_factory_provider()
        async with session_factory() as db:
            perm_res = await db.execute(
                select(AiPermission).where(AiPermission.user_id == msg.receiver_id)
            )
            perm = perm_res.scalar_one_or_none()
            # 只有管理员开启了“AI 通知判断”或“AI 自动回复已授权且本地开启”时，才进入评估队列
            if perm is None or not _needs_ai_evaluation(perm):
                return
            cfg = await load_runtime_ai_config(db)

        key = (msg.sender_id, msg.receiver_id)
        batch = self._batches.get(key)
        now = time.monotonic()

        if batch is None:
            batch = _PendingBatch(message_ids=[msg.id], first_enqueued_at=now)
            self._batches[key] = batch
        else:
            batch.message_ids.append(msg.id)
            if batch.task is not None and not batch.task.done():
                batch.task.cancel()

        # 计算本次滑动等待时间，且不超过最大等待上限（防止对方一直打字卡死）
        elapsed = now - batch.first_enqueued_at
        remaining_cap = max(0.0, float(cfg.ai_debounce_max_seconds) - elapsed)
        delay = min(float(cfg.ai_debounce_seconds), remaining_cap)

        task = asyncio.create_task(self._wait_and_evaluate(key, delay))
        batch.task = task
        self._active_tasks.add(task)
        task.add_done_callback(self._active_tasks.discard)

    async def _wait_and_evaluate(self, key: tuple[int, int], delay: float) -> None:
        try:
            if delay > 0:
                await asyncio.sleep(delay)
        except asyncio.CancelledError:
            return

        batch = self._batches.pop(key, None)
        if batch is None or not batch.message_ids:
            return

        sender_id, receiver_id = key
        await self._process_batch(sender_id, receiver_id, batch.message_ids)

    async def _process_batch(
        self, sender_id: int, receiver_id: int, message_ids: list[int]
    ) -> None:
        # 防抖等待期间，如果接收方已经打开聊天窗看了消息，直接取消调用 AI
        if ws_manager.is_user_actively_viewing_chat(receiver_id, sender_id):
            return

        session_factory = self._session_factory_provider()
        async with session_factory() as db:
            perm_res = await db.execute(
                select(AiPermission).where(AiPermission.user_id == receiver_id)
            )
            perm = perm_res.scalar_one_or_none()
            if perm is None or not _needs_ai_evaluation(perm):
                return

            allow_auto_reply = bool(perm.auto_reply_granted and perm.auto_reply_enabled)
            cfg = await load_runtime_ai_config(db)
            conv_key = chat_service.make_conversation_key(sender_id, receiver_id)

            # 1. 拉取本轮攒齐的新消息
            new_res = await db.execute(
                select(Message)
                .where(Message.id.in_(message_ids))
                .order_by(Message.id.asc())
            )
            new_msgs = list(new_res.scalars().all())
            if not new_msgs:
                return

            # 2. 拉取本轮之前最近的上下文历史消息（默认 12 条）
            context_msgs: list[Message] = []
            if cfg.ai_context_count > 0:
                min_new_id = new_msgs[0].id
                ctx_res = await db.execute(
                    select(Message)
                    .where(
                        Message.conversation_key == conv_key,
                        Message.id < min_new_id,
                    )
                    .order_by(Message.id.desc())
                    .limit(cfg.ai_context_count)
                )
                context_msgs = list(ctx_res.scalars().all())
                context_msgs.reverse()

            context_lines = [
                _format_msg_line(m, receiver_id=receiver_id) for m in context_msgs
            ]
            new_lines = [
                _format_msg_line(m, receiver_id=receiver_id) for m in new_msgs
            ]

            outcome = await evaluate_with_llm(
                cfg,
                context_lines=context_lines,
                new_message_lines=new_lines,
                allow_auto_reply=allow_auto_reply,
                auto_reply_persona=perm.auto_reply_persona if allow_auto_reply else "",
            )

            # 3. 写入评估审计日志
            db.add(
                AiEvaluationLog(
                    conversation_key=conv_key,
                    target_user_id=receiver_id,
                    trigger_message_ids_json=json.dumps([m.id for m in new_msgs]),
                    model_used=outcome.model_used,
                    reasoning_effort=outcome.reasoning_effort,
                    level=outcome.level,
                    reason=outcome.reason,
                    auto_reply_text=outcome.auto_reply,
                    latency_ms=outcome.latency_ms,
                    is_fallback=outcome.is_fallback,
                    error_message=outcome.error_message,
                )
            )
            await db.commit()

            # 4. 按等级与权限执行动作：
            #    - normal：仅当已授自动回复权限且用户本地打开时，发送带 is_ai_reply=True 的自动回复
            #    - important/urgent：仅当管理员开启了 AI 通知判断时，触发多通道分级提醒
            if outcome.level == "normal":
                if allow_auto_reply and not outcome.is_fallback and outcome.auto_reply:
                    await chat_service.create_and_dispatch_message(
                        db=db,
                        sender_id=receiver_id,
                        receiver_id=sender_id,
                        msg_type="text",
                        content_text=outcome.auto_reply,
                        is_ai_reply=True,
                    )
                return

            if not perm.ai_judge_enabled:
                return

            sender_res = await db.execute(select(User).where(User.id == sender_id))
            sender_user = sender_res.scalar_one_or_none()
            sender_name = sender_user.nickname if sender_user else f"用户{sender_id}"
            preview = " / ".join(m.content_text for m in new_msgs)[-200:]

            await notification_dispatcher.dispatch_alert(
                db,
                receiver_id,
                AlertPayload(
                    sender_id=sender_id,
                    sender_name=sender_name,
                    level=outcome.level,
                    reason=outcome.reason,
                    preview=preview,
                    message_id=new_msgs[-1].id,
                    fullscreen_allowed=perm.fullscreen_enabled,
                ),
            )

    async def flush_all_for_tests(self) -> None:
        """供自动化测试等待所有防抖及执行中的后台任务彻底完成。"""
        while True:
            pending = [t for t in list(self._active_tasks) if not t.done()]
            if not pending:
                break
            await asyncio.gather(*pending, return_exceptions=True)

    async def shutdown(self) -> None:
        """服务端优雅退出时取消所有尚未触发的防抖任务，不留孤儿后台协程。"""
        pending = [t for t in list(self._active_tasks) if not t.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        self._batches.clear()
        self._active_tasks.clear()

    def reset_for_tests(self) -> None:
        """取消残留防抖任务并重置会话工厂。"""
        for task in list(self._active_tasks):
            if not task.done():
                task.cancel()
        self._batches.clear()
        self._active_tasks.clear()
        self._session_factory_provider = get_session_factory


def _needs_ai_evaluation(perm: AiPermission) -> bool:
    """只要管理员开启了 AI 通知判断，或者用户获批且本地开启了 AI 自动回复，就需要触发评估。"""
    return bool(perm.ai_judge_enabled or (perm.auto_reply_granted and perm.auto_reply_enabled))


def _format_msg_line(msg: Message, *, receiver_id: int) -> str:
    """将数据库消息格式化为易被大模型理解的角色前缀文本。"""
    if msg.sender_id == receiver_id:
        speaker = "[我(AI自动回复)]" if msg.is_ai_reply else "[我]"
    else:
        speaker = "[对方]"
    return f"{speaker}: {msg.content_text}"


# 全局防抖协调器单例
ai_coordinator = AiDebounceCoordinator()
