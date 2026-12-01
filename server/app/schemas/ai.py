"""
AI 配置、模型拉取、在线模拟测试、评估日志与用户双开关权限数据契约。
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ReasoningEffort = Literal["none", "low", "medium", "high"]
FallbackLevel = Literal["normal", "important"]
AlertLevel = Literal["normal", "important", "urgent"]


class AiConfigResponse(BaseModel):
    """管理员查看 AI 配置（API Key 严禁返回明文，仅返回脱敏值）。"""

    openai_base_url: str
    has_api_key: bool
    openai_api_key_masked: str
    openai_model: str
    openai_reasoning_effort: ReasoningEffort
    ai_system_prompt: str
    ai_auto_reply_prompt: str
    ai_timeout_seconds: int
    ai_fallback_level: FallbackLevel
    ai_debounce_seconds: int
    ai_debounce_max_seconds: int
    ai_context_count: int


class AiConfigUpdateRequest(BaseModel):
    """管理员保存 AI 配置入参；openai_api_key 留空时保留原有已加密密钥。"""

    openai_base_url: str | None = Field(default=None, max_length=512)
    openai_api_key: str | None = Field(default=None, max_length=512)
    openai_model: str | None = Field(default=None, max_length=128)
    openai_reasoning_effort: ReasoningEffort | None = None
    ai_system_prompt: str | None = Field(default=None, max_length=6000)
    ai_auto_reply_prompt: str | None = Field(default=None, max_length=6000)
    ai_timeout_seconds: int | None = Field(default=None, ge=3, le=60)
    ai_fallback_level: FallbackLevel | None = None
    ai_debounce_seconds: int | None = Field(default=None, ge=0, le=30)
    ai_debounce_max_seconds: int | None = Field(default=None, ge=1, le=120)
    ai_context_count: int | None = Field(default=None, ge=0, le=50)


class FetchModelsRequest(BaseModel):
    """拉取可用模型列表入参（支持填入未保存的临时 URL/Key 先试拉）。"""

    openai_base_url: str | None = Field(default=None, max_length=512)
    openai_api_key: str | None = Field(default=None, max_length=512)


class FetchModelsResponse(BaseModel):
    """可用模型列表返回。"""

    models: list[str]
    count: int


class AiTestRequest(BaseModel):
    """管理员后台模拟测试 AI 判断与自动回复效果。"""

    context_messages: list[str] = Field(
        default_factory=list, description="可选历史上下文（按从旧到新排列）"
    )
    new_messages: list[str] = Field(
        min_length=1, description="模拟对方刚连发的 1~N 条新消息"
    )
    enable_auto_reply: bool = Field(default=True, description="是否同时测试不重要消息自动回复")
    auto_reply_persona: str = Field(default="", max_length=500, description="模拟用户个人状态说明")


class AiTestResponse(BaseModel):
    """模拟测试返回结果。"""

    level: AlertLevel
    reason: str
    auto_reply: str
    model_used: str
    reasoning_effort: str
    latency_ms: int
    is_fallback: bool
    error_message: str


class AiPermissionStatusResponse(BaseModel):
    """用户查询自身 AI 双开关权限状态。"""

    model_config = ConfigDict(from_attributes=True)

    user_id: int
    approval_status: str
    reject_reason: str
    client_enabled: bool
    fullscreen_enabled: bool
    auto_reply_enabled: bool
    auto_reply_persona: str
    effective_active: bool
    updated_at: datetime


class UpdateAiPreferencesRequest(BaseModel):
    """用户在服务端已同意的前提下切换客户端个人开关与回复状态说明。"""

    client_enabled: bool | None = None
    fullscreen_enabled: bool | None = None
    auto_reply_enabled: bool | None = None
    auto_reply_persona: str | None = Field(default=None, max_length=500)


class AdminReviewAiPermissionRequest(BaseModel):
    """管理员拒绝或撤销用户 AI 权限时的可选说明。"""

    reason: str = Field(default="", max_length=255)


class AiEvaluationLogItemResponse(BaseModel):
    """管理员查看最近 AI 评估日志项。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_key: str
    target_user_id: int
    trigger_message_ids_json: str
    model_used: str
    reasoning_effort: str
    level: str
    reason: str
    auto_reply_text: str
    latency_ms: int
    is_fallback: bool
    error_message: str
    created_at: datetime
