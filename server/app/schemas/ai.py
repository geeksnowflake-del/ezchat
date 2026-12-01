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
    ai_timeout_seconds: int | None = Field(default=None, ge=3, le=120)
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
    """客户端查询自身状态（对未获 AI 回复权限用户彻底隐藏 AI 存在，且绝不暴露通知判断开关）。"""

    user_id: int
    # 是否在客户端显示“AI 自动回复”设置区（仅管理员开启 auto_reply_granted 时为 True）
    show_ai_auto_reply_ui: bool
    auto_reply_enabled: bool
    auto_reply_persona: str
    # 常规提醒偏好：允许紧急消息全屏强提醒
    fullscreen_enabled: bool
    # 仅供安卓客户端底层决定是否启动低功耗长连接守护（界面不展示任何 AI 判断开关）
    background_guard_needed: bool
    updated_at: datetime


class UpdateAiPreferencesRequest(BaseModel):
    """客户端更新个人设置：常规全屏提醒开关随时可调；自动回复开关仅获管理员授权时允许修改。"""

    fullscreen_enabled: bool | None = None
    auto_reply_enabled: bool | None = None
    auto_reply_persona: str | None = Field(default=None, max_length=500)


class AdminUpdateAiPermissionRequest(BaseModel):
    """管理员在 WebUI 手动开关用户的 AI 通知判断与 AI 自动回复权限。"""

    ai_judge_enabled: bool | None = Field(
        default=None, description="是否开启 AI 重要度判断与分级提醒（仅管理员可开关）"
    )
    auto_reply_granted: bool | None = Field(
        default=None, description="是否授予 AI 自动回复权限（关闭时客户端彻底隐藏 AI 入口）"
    )


class AdminAiPermissionResponse(BaseModel):
    """管理员视角的完整用户 AI 权限详情。"""

    model_config = ConfigDict(from_attributes=True)

    user_id: int
    ai_judge_enabled: bool
    auto_reply_granted: bool
    auto_reply_enabled: bool
    auto_reply_persona: str
    fullscreen_enabled: bool
    updated_at: datetime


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
