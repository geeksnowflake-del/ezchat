"""
好友关系业务逻辑：用户搜索、发送好友申请、展示请求列表、同意/拒绝与删除好友。
"""

from fastapi import HTTPException, status
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.friend import FriendRequest, Friendship
from app.models.message import Message
from app.models.user import User
from app.schemas.friend import (
    FriendItemResponse,
    FriendRequestCreateRequest,
    FriendRequestItemResponse,
    FriendRequestListResponse,
    UserSearchItemResponse,
)
from app.services.chat_service import make_conversation_key
from app.services.ws_manager import ws_manager


async def search_users(
    db: AsyncSession, current_user: User, query: str
) -> list[UserSearchItemResponse]:
    """按账号模糊搜索其他活跃用户，并标注当前好友与待审批状态。"""
    keyword = query.strip()
    if not keyword:
        return []

    users_res = await db.execute(
        select(User)
        .where(
            User.id != current_user.id,
            User.is_active.is_(True),
            User.username.ilike(f"%{keyword}%"),
        )
        .order_by(User.username.asc())
        .limit(20)
    )
    candidates = list(users_res.scalars().all())
    if not candidates:
        return []

    candidate_ids = [u.id for u in candidates]

    # 批量查询已是好友的集合
    friends_res = await db.execute(
        select(Friendship.friend_id).where(
            Friendship.user_id == current_user.id,
            Friendship.friend_id.in_(candidate_ids),
        )
    )
    friend_id_set = set(friends_res.scalars().all())

    # 批量查询与这些用户之间处于待处理（pending）的申请
    req_res = await db.execute(
        select(FriendRequest).where(
            FriendRequest.status == "pending",
            or_(
                and_(
                    FriendRequest.from_user_id == current_user.id,
                    FriendRequest.to_user_id.in_(candidate_ids),
                ),
                and_(
                    FriendRequest.to_user_id == current_user.id,
                    FriendRequest.from_user_id.in_(candidate_ids),
                ),
            ),
        )
    )
    outgoing_pending: set[int] = set()
    incoming_pending: set[int] = set()
    for req in req_res.scalars().all():
        if req.from_user_id == current_user.id:
            outgoing_pending.add(req.to_user_id)
        else:
            incoming_pending.add(req.from_user_id)

    return [
        UserSearchItemResponse(
            id=u.id,
            username=u.username,
            nickname=u.nickname,
            is_friend=u.id in friend_id_set,
            has_pending_outgoing=u.id in outgoing_pending,
            has_pending_incoming=u.id in incoming_pending,
        )
        for u in candidates
    ]


async def send_friend_request(
    db: AsyncSession, current_user: User, data: FriendRequestCreateRequest
) -> FriendRequestItemResponse:
    """向指定账号发送好友申请（拦截自加、已是好友、重复待处理申请）。"""
    target_res = await db.execute(
        select(User).where(
            User.username == data.target_username.strip(),
            User.is_active.is_(True),
        )
    )
    target = target_res.scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到该账号，请核对是否拼写正确",
        )

    if target.id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="不能添加自己为好友",
        )

    # 检查是否已经是好友
    existing_friend = await db.execute(
        select(Friendship).where(
            Friendship.user_id == current_user.id,
            Friendship.friend_id == target.id,
        )
    )
    if existing_friend.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="对方已经是你的好友了",
        )

    # 检查是否已存在待处理的申请（双向检查，防止双方互相卡死）
    pending_res = await db.execute(
        select(FriendRequest).where(
            FriendRequest.status == "pending",
            or_(
                and_(
                    FriendRequest.from_user_id == current_user.id,
                    FriendRequest.to_user_id == target.id,
                ),
                and_(
                    FriendRequest.from_user_id == target.id,
                    FriendRequest.to_user_id == current_user.id,
                ),
            ),
        )
    )
    pending_req = pending_res.scalar_one_or_none()
    if pending_req is not None:
        if pending_req.from_user_id == current_user.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="你已经发送过好友申请，请等待对方处理",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="对方已经向你发来好友申请，请在“好友请求”列表中直接同意",
        )

    req = FriendRequest(
        from_user_id=current_user.id,
        to_user_id=target.id,
        message=data.message.strip(),
        status="pending",
    )
    db.add(req)
    await db.commit()
    await db.refresh(req)

    item = _build_request_item(req, current_user, target)
    # 若对方在线，实时通过 WebSocket 推送新好友请求红点提醒
    await ws_manager.send_to_user(
        target.id,
        {"type": "friend.request", "data": item.model_dump(mode="json")},
    )
    return item


async def list_friend_requests(
    db: AsyncSession, current_user: User
) -> FriendRequestListResponse:
    """获取当前用户收到的和发出的全部好友请求记录。"""
    res = await db.execute(
        select(FriendRequest)
        .where(
            or_(
                FriendRequest.to_user_id == current_user.id,
                FriendRequest.from_user_id == current_user.id,
            )
        )
        .order_by(FriendRequest.created_at.desc())
    )
    requests = list(res.scalars().all())

    # 一次性查出涉及的所有用户信息，避免 N+1 查询
    user_ids: set[int] = {current_user.id}
    for req in requests:
        user_ids.add(req.from_user_id)
        user_ids.add(req.to_user_id)

    users_res = await db.execute(select(User).where(User.id.in_(user_ids)))
    user_map = {u.id: u for u in users_res.scalars().all()}

    incoming: list[FriendRequestItemResponse] = []
    outgoing: list[FriendRequestItemResponse] = []
    pending_incoming_count = 0

    for req in requests:
        from_user = user_map.get(req.from_user_id)
        to_user = user_map.get(req.to_user_id)
        if from_user is None or to_user is None:
            continue

        item = _build_request_item(req, from_user, to_user)
        if req.to_user_id == current_user.id:
            incoming.append(item)
            if req.status == "pending":
                pending_incoming_count += 1
        else:
            outgoing.append(item)

    return FriendRequestListResponse(
        pending_incoming_count=pending_incoming_count,
        incoming=incoming,
        outgoing=outgoing,
    )


async def accept_friend_request(
    db: AsyncSession, current_user: User, request_id: int
) -> FriendRequestItemResponse:
    """同意收到的好友请求，并建立双向好友关系。"""
    req = await _get_incoming_pending_request(db, current_user.id, request_id)
    req.status = "accepted"

    # 幂等写入双向好友关系 (A -> B) 与 (B -> A)
    for uid, fid in ((req.from_user_id, req.to_user_id), (req.to_user_id, req.from_user_id)):
        exists = await db.execute(
            select(Friendship).where(
                Friendship.user_id == uid, Friendship.friend_id == fid
            )
        )
        if exists.scalar_one_or_none() is None:
            db.add(Friendship(user_id=uid, friend_id=fid))

    await db.commit()
    await db.refresh(req)

    from_user_res = await db.execute(select(User).where(User.id == req.from_user_id))
    from_user = from_user_res.scalar_one()
    return _build_request_item(req, from_user, current_user)


async def reject_friend_request(
    db: AsyncSession, current_user: User, request_id: int
) -> FriendRequestItemResponse:
    """拒绝收到的好友请求。"""
    req = await _get_incoming_pending_request(db, current_user.id, request_id)
    req.status = "rejected"
    await db.commit()
    await db.refresh(req)

    from_user_res = await db.execute(select(User).where(User.id == req.from_user_id))
    from_user = from_user_res.scalar_one()
    return _build_request_item(req, from_user, current_user)


async def list_friends(db: AsyncSession, current_user: User) -> list[FriendItemResponse]:
    """获取当前用户的好友列表，附带未读消息数与最近一条消息预览。"""
    res = await db.execute(
        select(Friendship, User)
        .join(User, User.id == Friendship.friend_id)
        .where(Friendship.user_id == current_user.id)
        .order_by(Friendship.created_at.desc())
    )
    friend_pairs = list(res.all())
    if not friend_pairs:
        return []

    # 批量统计每位好友发给我的未读消息数量
    unread_res = await db.execute(
        select(Message.sender_id, func.count(Message.id))
        .where(
            Message.receiver_id == current_user.id,
            Message.is_read.is_(False),
        )
        .group_by(Message.sender_id)
    )
    unread_map = {sender_id: int(cnt) for sender_id, cnt in unread_res.all()}

    items: list[FriendItemResponse] = []
    for friendship, friend_user in friend_pairs:
        conv_key = make_conversation_key(current_user.id, friend_user.id)
        last_msg_res = await db.execute(
            select(Message)
            .where(Message.conversation_key == conv_key)
            .order_by(Message.id.desc())
            .limit(1)
        )
        last_msg = last_msg_res.scalar_one_or_none()
        items.append(
            FriendItemResponse(
                friend_id=friend_user.id,
                username=friend_user.username,
                nickname=friend_user.nickname,
                became_friends_at=friendship.created_at,
                unread_count=unread_map.get(friend_user.id, 0),
                last_message_preview=last_msg.content_text if last_msg else None,
                last_message_at=last_msg.created_at if last_msg else None,
            )
        )
    return items


async def delete_friend(
    db: AsyncSession, current_user: User, friend_id: int
) -> None:
    """删除好友（同步解除双向好友关系）。"""
    exists = await db.execute(
        select(Friendship).where(
            Friendship.user_id == current_user.id,
            Friendship.friend_id == friend_id,
        )
    )
    if exists.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="你们目前不是好友",
        )

    await db.execute(
        delete(Friendship).where(
            or_(
                and_(
                    Friendship.user_id == current_user.id,
                    Friendship.friend_id == friend_id,
                ),
                and_(
                    Friendship.user_id == friend_id,
                    Friendship.friend_id == current_user.id,
                ),
            )
        )
    )
    await db.commit()


async def _get_incoming_pending_request(
    db: AsyncSession, current_user_id: int, request_id: int
) -> FriendRequest:
    """校验好友申请存在、归属当前接收人，且仍处于待处理状态。"""
    res = await db.execute(select(FriendRequest).where(FriendRequest.id == request_id))
    req = res.scalar_one_or_none()
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="好友申请不存在")
    if req.to_user_id != current_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权处理他人的好友申请",
        )
    if req.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该好友申请已被处理过",
        )
    return req


def _build_request_item(
    req: FriendRequest, from_user: User, to_user: User
) -> FriendRequestItemResponse:
    """组装对外展示的好友申请结构。"""
    return FriendRequestItemResponse(
        id=req.id,
        from_user_id=from_user.id,
        from_username=from_user.username,
        from_nickname=from_user.nickname,
        to_user_id=to_user.id,
        to_username=to_user.username,
        to_nickname=to_user.nickname,
        message=req.message,
        status=req.status,
        created_at=req.created_at,
        updated_at=req.updated_at,
    )
