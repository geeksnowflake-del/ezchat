"""
认证与多设备业务逻辑：处理邀请码注册、多设备同时登录、改密与踢出其他设备。
"""

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import utc_now
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.models.ai import AiPermission
from app.models.user import InviteCode, User, UserDevice
from app.schemas.auth import (
    ChangePasswordRequest,
    DeviceResponse,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UpdateProfileRequest,
    UserProfileResponse,
)


async def register_user(db: AsyncSession, data: RegisterRequest) -> User:
    """校验必填可复用邀请码并创建普通用户账号。"""
    # 1. 校验邀请码存在且处于启用状态（可重复使用，不标记作废）
    code_text = data.invite_code.strip()
    invite_res = await db.execute(
        select(InviteCode).where(InviteCode.code == code_text)
    )
    invite = invite_res.scalar_one_or_none()
    if invite is None or not invite.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="邀请码无效或已停用，请向管理员获取有效邀请码",
        )

    # 2. 校验账号唯一性
    existing_res = await db.execute(
        select(User).where(User.username == data.username)
    )
    if existing_res.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="该账号已被注册，请换一个账号名",
        )

    # 3. 写入用户表、初始化 AI 权限记录（默认未申请）并累加邀请码使用次数
    user = User(
        username=data.username,
        nickname=(data.nickname or data.username).strip(),
        password_hash=hash_password(data.password),
        role="user",
        invite_code_used=invite.code,
        is_active=True,
    )
    db.add(user)
    await db.flush()

    db.add(AiPermission(user_id=user.id, approval_status="none"))
    invite.used_count += 1

    await db.commit()
    await db.refresh(user)
    return user


async def login_user(
    db: AsyncSession,
    data: LoginRequest,
    *,
    require_admin: bool = False,
) -> TokenResponse:
    """校验账号密码、记录多设备登录信息并签发 JWT 令牌。"""
    result = await db.execute(select(User).where(User.username == data.username))
    user = result.scalar_one_or_none()

    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="账号或密码错误",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="该账号已被停用，请联系管理员",
        )

    if require_admin and user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="该账号没有管理员权限",
        )

    # 记录或更新当前登录设备；超出上限时自动淘汰最久未活跃的旧设备
    await _upsert_user_device(
        db=db,
        user_id=user.id,
        device_id=data.device_id,
        device_name=data.device_name,
        platform=data.platform,
    )
    await db.commit()

    token = create_access_token(
        user_id=user.id,
        role=user.role,
        token_version=user.token_version,
        device_id=data.device_id,
    )
    return TokenResponse(
        access_token=token,
        device_id=data.device_id,
        user=UserProfileResponse.model_validate(user),
    )


async def _upsert_user_device(
    *,
    db: AsyncSession,
    user_id: int,
    device_id: str,
    device_name: str,
    platform: str,
) -> None:
    """维护多设备记录，确保同一账号设备数不超过配置上限。"""
    settings = get_settings()
    existing_res = await db.execute(
        select(UserDevice).where(
            UserDevice.user_id == user_id,
            UserDevice.device_id == device_id,
        )
    )
    device = existing_res.scalar_one_or_none()
    now = utc_now()

    if device is not None:
        device.device_name = device_name
        device.platform = platform
        device.last_active_at = now
        return

    # 新设备登录前，若已达到设备数量上限，则移除最久未活跃设备
    all_res = await db.execute(
        select(UserDevice)
        .where(UserDevice.user_id == user_id)
        .order_by(UserDevice.last_active_at.asc())
    )
    existing_devices = list(all_res.scalars().all())
    overflow = len(existing_devices) - settings.max_devices_per_user + 1
    if overflow > 0:
        for old_device in existing_devices[:overflow]:
            await db.delete(old_device)

    db.add(
        UserDevice(
            user_id=user_id,
            device_id=device_id,
            device_name=device_name,
            platform=platform,
            last_active_at=now,
        )
    )


async def update_user_profile(
    db: AsyncSession, user: User, data: UpdateProfileRequest
) -> User:
    """更新个人昵称。"""
    user.nickname = data.nickname.strip()
    await db.commit()
    await db.refresh(user)
    return user


async def change_user_password(
    db: AsyncSession,
    user: User,
    current_device_id: str,
    data: ChangePasswordRequest,
) -> TokenResponse:
    """用户修改密码：递增 token_version 让其他设备立刻失效，并为当前设备颁发新令牌。"""
    if not verify_password(data.old_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="原密码不正确",
        )

    user.password_hash = hash_password(data.new_password)
    user.token_version += 1
    await db.commit()
    await db.refresh(user)

    new_token = create_access_token(
        user_id=user.id,
        role=user.role,
        token_version=user.token_version,
        device_id=current_device_id,
    )
    return TokenResponse(
        access_token=new_token,
        device_id=current_device_id,
        user=UserProfileResponse.model_validate(user),
    )


async def list_user_devices(
    db: AsyncSession, user_id: int, current_device_id: str
) -> list[DeviceResponse]:
    """列出当前账号下已登录的所有设备。"""
    res = await db.execute(
        select(UserDevice)
        .where(UserDevice.user_id == user_id)
        .order_by(UserDevice.last_active_at.desc())
    )
    items: list[DeviceResponse] = []
    for dev in res.scalars().all():
        item = DeviceResponse.model_validate(dev)
        item.is_current = dev.device_id == current_device_id
        items.append(item)
    return items


async def logout_other_devices(
    db: AsyncSession, user: User, current_device_id: str
) -> TokenResponse:
    """一键退出其他所有设备：删除其他设备记录、递增 token_version 并为当前设备换发新 Token。"""
    await db.execute(
        delete(UserDevice).where(
            UserDevice.user_id == user.id,
            UserDevice.device_id != current_device_id,
        )
    )
    user.token_version += 1
    await db.commit()
    await db.refresh(user)

    new_token = create_access_token(
        user_id=user.id,
        role=user.role,
        token_version=user.token_version,
        device_id=current_device_id,
    )
    return TokenResponse(
        access_token=new_token,
        device_id=current_device_id,
        user=UserProfileResponse.model_validate(user),
    )
