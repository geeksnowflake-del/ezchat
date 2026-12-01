"""
通知通道抽象基类与标准提醒数据结构：
新增任何推送通道（如 M5 Safari Web Push、企业微信 Webhook、华为 HMS）
只需实现 NotificationProvider.send_alert 并注册到 dispatcher 即可，零侵入业务代码。
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class AlertPayload:
    """高优提醒标准荷载（important 或 urgent）。"""

    sender_id: int
    sender_name: str
    level: str  # "important" | "urgent"
    reason: str
    preview: str
    message_id: int
    fullscreen_allowed: bool = False

    def effective_level(self) -> str:
        """若用户关闭了全屏强提醒子开关，将 urgent 自动降级为 important 标准通知。"""
        if self.level == "urgent" and not self.fullscreen_allowed:
            return "important"
        return self.level

    def to_ws_data(self) -> dict[str, Any]:
        return {
            "sender_id": self.sender_id,
            "sender_name": self.sender_name,
            "level": self.effective_level(),
            "original_level": self.level,
            "reason": self.reason,
            "preview": self.preview,
            "message_id": self.message_id,
        }


class NotificationProvider(ABC):
    """可插拔通知通道基类。"""

    name: str = "base"

    @abstractmethod
    async def send_alert(
        self,
        user_id: int,
        alert: AlertPayload,
        *,
        db: AsyncSession | None = None,
    ) -> bool:
        """向指定用户发送高优提醒；至少送达 1 台设备时返回 True。"""
