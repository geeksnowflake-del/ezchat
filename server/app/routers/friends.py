"""
好友关系路由（前缀 /api/v1/friends）：搜索用户、好友申请、同意/拒绝、好友列表与删除。
"""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.friend import (
    FriendItemResponse,
    FriendRequestCreateRequest,
    FriendRequestItemResponse,
    FriendRequestListResponse,
    UserSearchItemResponse,
)
from app.services import friend_service

router = APIRouter(prefix="/api/v1/friends", tags=["好友管理"])


@router.get(
    "/search",
    response_model=list[UserSearchItemResponse],
    summary="按账号搜索可添加的用户",
)
async def search_users(
    username: str = Query(min_length=1, max_length=32, description="搜索账号关键词"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[UserSearchItemResponse]:
    return await friend_service.search_users(db, current_user, username)


@router.post(
    "/requests",
    response_model=FriendRequestItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="发送好友请求",
)
async def send_friend_request(
    payload: FriendRequestCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FriendRequestItemResponse:
    return await friend_service.send_friend_request(db, current_user, payload)


@router.get(
    "/requests",
    response_model=FriendRequestListResponse,
    summary="查看收到和发出的好友请求列表",
)
async def list_friend_requests(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FriendRequestListResponse:
    return await friend_service.list_friend_requests(db, current_user)


@router.post(
    "/requests/{request_id}/accept",
    response_model=FriendRequestItemResponse,
    summary="同意好友请求",
)
async def accept_friend_request(
    request_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FriendRequestItemResponse:
    return await friend_service.accept_friend_request(db, current_user, request_id)


@router.post(
    "/requests/{request_id}/reject",
    response_model=FriendRequestItemResponse,
    summary="拒绝好友请求",
)
async def reject_friend_request(
    request_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FriendRequestItemResponse:
    return await friend_service.reject_friend_request(db, current_user, request_id)


@router.get("", response_model=list[FriendItemResponse], summary="获取好友列表")
async def list_friends(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[FriendItemResponse]:
    return await friend_service.list_friends(db, current_user)


@router.delete(
    "/{friend_id}",
    response_model=MessageResponse,
    summary="删除好友",
)
async def delete_friend(
    friend_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    await friend_service.delete_friend(db, current_user, friend_id)
    return MessageResponse(message="已删除该好友")
