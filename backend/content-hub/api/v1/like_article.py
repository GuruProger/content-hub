from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_config import (
    get_current_auth_user,
    get_current_auth_user_optional,
)
from core.models import User, db_helper
from core.schemas.like_article import LikeCreate, LikeOut
from core.schemas.pagination import Page
from crud.like_article import LikeManager
from crud.visibility import is_article_visible

router = APIRouter(tags=["Likearticles"])


@router.get("/{article_id:int}/{user_id:int}", response_model=LikeOut)
async def get_like_endpoint(
    article_id: int,
    user_id: int,
    db: AsyncSession = Depends(db_helper.session_getter),
    current_user: User | None = Depends(get_current_auth_user_optional),
):
    viewer_id = current_user.id if current_user else None
    if not await is_article_visible(db, article_id, viewer_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Like not found"
        )
    manager = LikeManager(db)
    like = await manager.get_like(article_id, user_id)
    if not like:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Like not found"
        )
    return like


@router.post("/", response_model=LikeOut, status_code=status.HTTP_201_CREATED)
async def create_like_endpoint(
    like_in: LikeCreate,
    db: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user)
):
    manager = LikeManager(db)
    if current_user.id != like_in.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access."
        )
    if not await is_article_visible(db, like_in.article_id, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        )
    existing_like = await manager.get_like(like_in.article_id, like_in.user_id)
    if existing_like:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Like already exists"
        )
    like = await manager.create_like(like_in.article_id, like_in.user_id)
    return like


@router.delete(
    "/{article_id:int}/{user_id:int}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_like_endpoint(
    article_id: int, user_id: int,
    db: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user)
):
    manager = LikeManager(db)
    if current_user.id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access."
        )
    if not await is_article_visible(db, article_id, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Like not found"
        )
    existing_like = await manager.get_like(article_id, user_id)
    if not existing_like:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Like not found"
        )
    await manager.delete_like(article_id, user_id)
    return None


@router.get("/article/{article_id:int}", response_model=Page[LikeOut])
async def list_likes_by_article_endpoint(
    article_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort_by: Literal["created_at"] = Query(default="created_at"),
    order: Literal["asc", "desc"] = Query(default="desc"),
    db: AsyncSession = Depends(db_helper.session_getter),
    current_user: User | None = Depends(get_current_auth_user_optional),
):
    viewer_id = current_user.id if current_user else None
    if not await is_article_visible(db, article_id, viewer_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        )
    manager = LikeManager(db)
    likes, total = await manager.list_likes_by_article(
        article_id,
        sort_by=sort_by,
        order=order,
        limit=limit,
        offset=offset,
    )
    return Page[LikeOut](
        items=[LikeOut.model_validate(like) for like in likes],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/user/{user_id:int}", response_model=Page[LikeOut])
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
    manager = LikeManager(db)
    likes, total = await manager.list_likes_by_user(
        user_id,
        sort_by=sort_by,
        order=order,
        limit=limit,
        offset=offset,
        viewer_id=viewer_id,
    )
    return Page[LikeOut](
        items=[LikeOut.model_validate(like) for like in likes],
        total=total,
        limit=limit,
        offset=offset,
    )
