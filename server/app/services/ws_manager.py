"""
多设备 WebSocket 连接管理器：
- 按 user_id -> {device_id: DeviceConnection} 维护同一账号的多台在线设备；
- 追踪每台设备的前后台状态（foreground / background）及正在查看的聊天好友；
- 负责实时广播聊天消息、好友申请提醒与未来的分级强提醒指令。
"""

from dataclasses import dataclass
from typing import Any

from fastapi import WebSocket


@dataclass
class DeviceConnection:
    """单台在线设备的实时连接与前台状态快照。"""

    user_id: int
    device_id: str
    websocket: WebSocket
    app_state: str = "foreground"
    active_friend_id: int | None = None


class ConnectionManager:
    """全局内存连接池（适用于单进程 2C2G 部署，轻巧零额外内存）。"""

    def __init__(self) -> None:
        self._connections: dict[int, dict[str, DeviceConnection]] = {}

    async def connect(
        self, user_id: int, device_id: str, websocket: WebSocket
    ) -> DeviceConnection:
        """接受新 WebSocket 连接；同设备重复连接时平滑替换旧连接。"""
        await websocket.accept()
        user_devices = self._connections.setdefault(user_id, {})

        old_conn = user_devices.get(device_id)
        if old_conn is not None and old_conn.websocket is not websocket:
            try:
                await old_conn.websocket.close(code=1000, reason="同设备已在别处重新连接")
            except Exception:
                pass

        conn = DeviceConnection(
            user_id=user_id,
            device_id=device_id,
            websocket=websocket,
        )
        user_devices[device_id] = conn
        return conn

    def disconnect(self, user_id: int, device_id: str, websocket: WebSocket) -> None:
        """断开时仅移除匹配的连接实例，防止旧连接断开误删新重连的设备。"""
        user_devices = self._connections.get(user_id)
        if not user_devices:
            return
        existing = user_devices.get(device_id)
        if existing is not None and existing.websocket is websocket:
            user_devices.pop(device_id, None)
        if not user_devices:
            self._connections.pop(user_id, None)

    def update_client_state(
        self,
        user_id: int,
        device_id: str,
        app_state: str,
        active_friend_id: int | None,
    ) -> None:
        """更新指定设备的前后台与当前打开聊天窗口状态。"""
        conn = self._connections.get(user_id, {}).get(device_id)
        if conn is None:
            return
        conn.app_state = app_state
        conn.active_friend_id = active_friend_id if app_state == "foreground" else None

    def is_user_actively_viewing_chat(self, user_id: int, friend_id: int) -> bool:
        """只要用户任意一台设备正处于前台且打开了该好友聊天窗，就视为正在看消息。"""
        user_devices = self._connections.get(user_id)
        if not user_devices:
            return False
        return any(
            conn.app_state == "foreground" and conn.active_friend_id == friend_id
            for conn in user_devices.values()
        )

    def has_online_devices(self, user_id: int) -> bool:
        """判断用户当前是否至少有一台设备保持着 WebSocket 在线。"""
        return bool(self._connections.get(user_id))

    async def send_to_user(
        self,
        user_id: int,
        event: dict[str, Any],
        *,
        exclude_device_id: str | None = None,
    ) -> int:
        """向指定用户的所有在线设备发送 JSON 事件，自动清理已失效的死连接。"""
        user_devices = self._connections.get(user_id)
        if not user_devices:
            return 0

        sent_count = 0
        dead_devices: list[tuple[str, WebSocket]] = []

        # 复制快照遍历，避免并发发送期间字典大小变化
        for device_id, conn in list(user_devices.items()):
            if exclude_device_id is not None and device_id == exclude_device_id:
                continue
            try:
                await conn.websocket.send_json(event)
                sent_count += 1
            except Exception:
                dead_devices.append((device_id, conn.websocket))

        for device_id, ws in dead_devices:
            self.disconnect(user_id, device_id, ws)

        return sent_count

    def reset_for_tests(self) -> None:
        """供自动化测试清理内存连接池使用。"""
        self._connections.clear()


# 全局单例连接管理器
ws_manager = ConnectionManager()
