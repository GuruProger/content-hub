from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_config import (
    get_current_auth_user,
    get_current_auth_user_optional,
)
from core.models import User, db_helper
from core.schemas.like_comment import LikeCommentBase, LikeCommentCreate, LikeCommentOut
from core.schemas.pagination import Page
from crud.like_comment import LikeCommentManager
from crud.visibility import is_comment_visible

router = APIRouter(tags=["LikeComments"])


@router.get("/{comment_id:int}/{user_id:int}", response_model=LikeCommentOut)
async def get_like_endpoint(
    comment_id: int,
    user_id: int,
    db: AsyncSession = Depends(db_helper.session_getter),
    current_user: User | None = Depends(get_current_auth_user_optional),
):
    viewer_id = current_user.id if current_user else None
    if not await is_comment_visible(db, comment_id, viewer_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Like not found"
        )
    manager = LikeCommentManager(db)
    like = await manager.get_like(comment_id, user_id)
    if not like:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Like not found"
        )
    return like


@router.post("/", response_model=LikeCommentBase, status_code=status.HTTP_201_CREATED)
async def create_like_endpoint(
    like_in: LikeCommentCreate,
    db: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user)
):
    if like_in.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access."
        )
    if not await is_comment_visible(db, like_in.comment_id, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment not found",
        )
    manager = LikeCommentManager(db)
    existing_like = await manager.get_like(like_in.comment_id, like_in.user_id)
    if existing_like:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Like already exists"
        )
    like = await manager.create_like(like_in.comment_id, like_in.user_id)
    return like


@router.delete("/{comment_id:int}/{user_id:int}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_like_endpoint(
    comment_id: int,
    user_id: int,
    db: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user)
):
    if user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access."
        )
    if not await is_comment_visible(db, comment_id, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Like not found"
        )
    manager = LikeCommentManager(db)
    existing_like = await manager.get_like(comment_id, user_id)
    if not existing_like:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Like not found"
        )
    await manager.delete_like(comment_id, user_id)
    return None


@router.get("/comment/{comment_id:int}", response_model=Page[LikeCommentOut])
async def list_likes_by_comment_endpoint(
    comment_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort_by: Literal["created_at"] = Query(default="created_at"),
    order: Literal["asc", "desc"] = Query(default="desc"),
    db: AsyncSession = Depends(db_helper.session_getter),
    current_user: User | None = Depends(get_current_auth_user_optional),
):
    viewer_id = current_user.id if current_user else None
    if not await is_comment_visible(db, comment_id, viewer_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment not found",
        )
    manager = LikeCommentManager(db)
    likes, total = await manager.list_likes_by_comment(
        comment_id,
        sort_by=sort_by,
        order=order,
        limit=limit,
        offset=offset,
    )
    return Page[LikeCommentOut](
        items=[LikeCommentOut.model_validate(like) for like in likes],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/user/{user_id:int}", response_model=Page[LikeCommentOut])
async def list_likes_by_user_endpoint(
    user_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort_by: Literal["created_at"] = Query(default="created_at"),
    order: Literal["asc", "desc"] = Query(default="desc"),
    db: AsyncSession = Depends(db_helper.session_getter),
    current_user: User | None = Depends(get_current_auth_user_optional),
):
    viewer_id = current_user.id if current_user else None
    manager = LikeCommentManager(db)
    likes, total = await manager.list_likes_by_user(
        user_id,
        sort_by=sort_by,
        order=order,
        limit=limit,
        offset=offset,
        viewer_id=viewer_id,
    )
    return Page[LikeCommentOut](
        items=[LikeCommentOut.model_validate(like) for like in likes],
        total=total,
        limit=limit,
        offset=offset,
    )
