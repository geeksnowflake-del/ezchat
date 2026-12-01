"""
身份鉴权依赖模块：提供普通登录用户校验与管理员权限校验。
"""

from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.user import User

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    """当前请求的认证上下文，同时携带用户对象和本次登录的设备 ID。"""

    user: User
    device_id: str


async def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> AuthContext:
    """解析 Bearer Token 并核验账号状态与 token_version（防已注销/改密旧令牌复用）。"""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="请先登录",
        )

    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录已过期或凭证无效，请重新登录",
        )

    try:
        user_id = int(payload["sub"])
        token_version = int(payload["ver"])
        device_id = str(payload.get("did", "unknown"))
    except (KeyError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录凭证格式异常，请重新登录",
        )

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="账号不存在或已被停用",
        )

    # 密码被重置或执行“退出其他设备”时 token_version 会递增，旧令牌立刻失效
    if user.token_version != token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录状态已失效（密码变更或已退出其他设备），请重新登录",
        )

    return AuthContext(user=user, device_id=device_id)


async def get_current_user(
    ctx: AuthContext = Depends(get_auth_context),
) -> User:
    """获取当前已认证的普通用户对象。"""
    return ctx.user


async def get_current_admin(
    ctx: AuthContext = Depends(get_auth_context),
) -> User:
    """校验当前用户必须是管理员，普通用户访问直接返回 403。"""
    if ctx.user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="需要管理员权限才能执行此操作",
        )
    return ctx.user
