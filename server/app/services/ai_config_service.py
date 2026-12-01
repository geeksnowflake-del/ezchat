"""
服务端 AI 配置管理与远程模型列表拉取服务：
- 将 OpenAI 兼容接口地址、加密 API Key、模型、推理强度、提示词与防抖参数存入 system_settings 表；
- 所有对管理员返回的 API Key 均做脱敏处理，确保不泄漏明文密钥。
"""

from dataclasses import dataclass

from fastapi import HTTPException, status
from openai import AsyncOpenAI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_secret, encrypt_secret, mask_secret
from app.models.ai import SystemSetting
from app.schemas.ai import AiConfigResponse, AiConfigUpdateRequest, FetchModelsRequest

DEFAULT_SYSTEM_PROMPT = """你是一个私人聊天消息重要度判断助手。请结合历史聊天上下文，综合评估“对方刚刚新发的消息”对接收方的重要与紧急程度，并严格按以下三级分类：
1. normal（普通）：日常寒暄、闲聊、表情感叹（如“在吗”“哈哈”“吃了吗”）、无需立刻处理的分享。
2. important（重要）：有明确事务需要尽快回复或确认（如改时间、约见面、交代工作、帮忙办某件事、询问明确问题），但不至于立刻打断睡眠或会议。
3. urgent（紧急）：突发急事、生病就医、安全/财产紧急情况、忘带钥匙、重要故障报警、对方明确多次催促“急事/快回电话”。"""

DEFAULT_AUTO_REPLY_PROMPT = """当且仅当消息被判定为 normal（普通）且允许自动回复时，请替接收方写一句自然、简短、礼貌的中文自动回复（15~40字以内）：
- 贴合上下文语义，告知对方暂时不方便看手机，看到后会回复；
- 严禁替接收方做出任何承诺（如答应借钱、确认赴约、承诺办事时间）；
- 如果接收方提供了个人状态说明，请自然融入其中。"""


@dataclass
class RuntimeAiConfig:
    """内部使用的完整解密配置（仅限服务端内存，绝不直接序列化返回前端）。"""

    openai_base_url: str
    openai_api_key: str
    openai_model: str
    openai_reasoning_effort: str
    ai_system_prompt: str
    ai_auto_reply_prompt: str
    ai_timeout_seconds: int
    ai_fallback_level: str
    ai_debounce_seconds: int
    ai_debounce_max_seconds: int
    ai_context_count: int


_DEFAULT_MAP: dict[str, str] = {
    "openai_base_url": "https://api.openai.com/v1",
    "openai_api_key_encrypted": "",
    "openai_model": "",
    "openai_reasoning_effort": "none",
    "ai_system_prompt": DEFAULT_SYSTEM_PROMPT,
    "ai_auto_reply_prompt": DEFAULT_AUTO_REPLY_PROMPT,
    "ai_timeout_seconds": "30",
    "ai_fallback_level": "important",
    "ai_debounce_seconds": "6",
    "ai_debounce_max_seconds": "20",
    "ai_context_count": "12",
}


async def load_runtime_ai_config(db: AsyncSession) -> RuntimeAiConfig:
    """从数据库读取并解密当前生效的 AI 配置（缺省字段自动使用安全默认值）。"""
    res = await db.execute(
        select(SystemSetting).where(SystemSetting.key.in_(list(_DEFAULT_MAP.keys())))
    )
    kv = dict(_DEFAULT_MAP)
    for row in res.scalars().all():
        kv[row.key] = row.value

    return RuntimeAiConfig(
        openai_base_url=kv["openai_base_url"].strip() or "https://api.openai.com/v1",
        openai_api_key=decrypt_secret(kv["openai_api_key_encrypted"]),
        openai_model=kv["openai_model"].strip(),
        openai_reasoning_effort=kv["openai_reasoning_effort"]
        if kv["openai_reasoning_effort"] in ("none", "low", "medium", "high")
        else "none",
        ai_system_prompt=kv["ai_system_prompt"] or DEFAULT_SYSTEM_PROMPT,
        ai_auto_reply_prompt=kv["ai_auto_reply_prompt"] or DEFAULT_AUTO_REPLY_PROMPT,
        ai_timeout_seconds=_safe_int(kv["ai_timeout_seconds"], default=30, low=3, high=120),
        ai_fallback_level=kv["ai_fallback_level"]
        if kv["ai_fallback_level"] in ("normal", "important")
        else "important",
        ai_debounce_seconds=_safe_int(kv["ai_debounce_seconds"], default=6, low=0, high=30),
        ai_debounce_max_seconds=_safe_int(
            kv["ai_debounce_max_seconds"], default=20, low=1, high=120
        ),
        ai_context_count=_safe_int(kv["ai_context_count"], default=12, low=0, high=50),
    )


async def get_public_ai_config(db: AsyncSession) -> AiConfigResponse:
    """返回给管理员后台展示的脱敏配置。"""
    cfg = await load_runtime_ai_config(db)
    return AiConfigResponse(
        openai_base_url=cfg.openai_base_url,
        has_api_key=bool(cfg.openai_api_key),
        openai_api_key_masked=mask_secret(cfg.openai_api_key),
        openai_model=cfg.openai_model,
        openai_reasoning_effort=cfg.openai_reasoning_effort,  # type: ignore[arg-type]
        ai_system_prompt=cfg.ai_system_prompt,
        ai_auto_reply_prompt=cfg.ai_auto_reply_prompt,
        ai_timeout_seconds=cfg.ai_timeout_seconds,
        ai_fallback_level=cfg.ai_fallback_level,  # type: ignore[arg-type]
        ai_debounce_seconds=cfg.ai_debounce_seconds,
        ai_debounce_max_seconds=cfg.ai_debounce_max_seconds,
        ai_context_count=cfg.ai_context_count,
    )


async def update_ai_config(
    db: AsyncSession, data: AiConfigUpdateRequest
) -> AiConfigResponse:
    """保存管理员修改的 AI 配置，对新传入的 API Key 自动加密。"""
    updates: dict[str, str] = {}

    if data.openai_base_url is not None:
        updates["openai_base_url"] = data.openai_base_url.strip().rstrip("/")
    if data.openai_api_key is not None and data.openai_api_key.strip():
        updates["openai_api_key_encrypted"] = encrypt_secret(data.openai_api_key.strip())
    if data.openai_model is not None:
        updates["openai_model"] = data.openai_model.strip()
    if data.openai_reasoning_effort is not None:
        updates["openai_reasoning_effort"] = data.openai_reasoning_effort
    if data.ai_system_prompt is not None:
        updates["ai_system_prompt"] = data.ai_system_prompt.strip()
    if data.ai_auto_reply_prompt is not None:
        updates["ai_auto_reply_prompt"] = data.ai_auto_reply_prompt.strip()
    if data.ai_timeout_seconds is not None:
        updates["ai_timeout_seconds"] = str(data.ai_timeout_seconds)
    if data.ai_fallback_level is not None:
        updates["ai_fallback_level"] = data.ai_fallback_level
    if data.ai_debounce_seconds is not None:
        updates["ai_debounce_seconds"] = str(data.ai_debounce_seconds)
    if data.ai_debounce_max_seconds is not None:
        updates["ai_debounce_max_seconds"] = str(data.ai_debounce_max_seconds)
    if data.ai_context_count is not None:
        updates["ai_context_count"] = str(data.ai_context_count)

    await _upsert_settings(db, updates)
    return await get_public_ai_config(db)


async def reset_default_prompts(db: AsyncSession) -> AiConfigResponse:
    """一键恢复默认的判断提示词与自动回复提示词。"""
    await _upsert_settings(
        db,
        {
            "ai_system_prompt": DEFAULT_SYSTEM_PROMPT,
            "ai_auto_reply_prompt": DEFAULT_AUTO_REPLY_PROMPT,
        },
    )
    return await get_public_ai_config(db)


async def fetch_available_models(
    db: AsyncSession, req: FetchModelsRequest
) -> list[str]:
    """调用 OpenAI 兼容接口的 /models 端点实时拉取可用模型列表。"""
    saved = await load_runtime_ai_config(db)
    base_url = (req.openai_base_url or saved.openai_base_url).strip().rstrip("/")
    api_key = (req.openai_api_key or saved.openai_api_key).strip()

    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请先填写或保存 OpenAI 兼容 API Key 再拉取模型列表",
        )

    client = AsyncOpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=15.0,
        max_retries=0,
    )
    try:
        resp = await client.models.list()
        model_ids = sorted({m.id for m in resp.data if getattr(m, "id", None)})
        return model_ids
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"拉取模型列表失败，请检查接口地址与 API Key：{exc}",
        )
    finally:
        await client.close()


async def _upsert_settings(db: AsyncSession, updates: dict[str, str]) -> None:
    """批量写入或更新 system_settings 键值对。"""
    if not updates:
        return
    res = await db.execute(
        select(SystemSetting).where(SystemSetting.key.in_(list(updates.keys())))
    )
    existing_map = {row.key: row for row in res.scalars().all()}
    for key, val in updates.items():
        if key in existing_map:
            existing_map[key].value = val
        else:
            db.add(SystemSetting(key=key, value=val))
    await db.commit()


def _safe_int(raw: str, *, default: int, low: int, high: int) -> int:
    try:
        val = int(raw)
        return max(low, min(high, val))
    except (ValueError, TypeError):
        return default
