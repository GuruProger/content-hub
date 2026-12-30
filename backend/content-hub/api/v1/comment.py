from typing import Literal, Sequence

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_config import (
    get_current_auth_user,
    get_current_auth_user_optional,
)
from core.config import settings
from core.models import Comment, User, db_helper
from core.rate_limit import enforce_rate_limit
from core.schemas.comment import CommentCreate, CommentOut, CommentUpdate
from core.schemas.pagination import Page
from core.schemas.validation import contains_nul_byte
from crud.comment import (
    CommentManager,
    attach_comment_article_titles,
    attach_comment_stats,
)
from crud.notifications import notify_comment_created
from crud.visibility import is_article_visible, is_comment_visible

router = APIRouter(tags=["Comments"])


async def _attach_comment_metadata(
    db: AsyncSession,
    comments: Sequence[Comment],
    viewer_id: int | None,
) -> None:
    """Attach like stats and article titles needed by ``CommentOut``."""
    await attach_comment_stats(db, comments, viewer_id=viewer_id)
    await attach_comment_article_titles(db, comments)


async def _serialize_comments(
    db: AsyncSession,
    comments: Sequence[Comment],
    viewer_id: int | None,
    *,
    include_replies: bool = False,
) -> list[CommentOut]:
    """Attach stats/titles and serialize comments, optionally nesting replies."""
    roots = [comment for comment in comments if comment.parent_id is None]
    replies: list[Comment] = []
    if include_replies and roots:
        replies = await CommentManager(db).list_replies_for_roots([root.id for root in roots])
    await _attach_comment_metadata(db, [*comments, *replies], viewer_id)

    replies_by_parent: dict[int, list[CommentOut]] = {}
    for reply in replies:
        if reply.parent_id is not None:
            replies_by_parent.setdefault(reply.parent_id, []).append(
                CommentOut.model_validate(reply)
            )

    serialized: list[CommentOut] = []
    for comment in comments:
        item = CommentOut.model_validate(comment)
        if include_replies and comment.parent_id is None:
            item.replies = replies_by_parent.get(comment.id, [])
            item.reply_count = len(item.replies)
        serialized.append(item)
    return serialized


def _validate_comment_content(content: str) -> None:
    """Reject blank (whitespace-only) content and NUL bytes with 422.

    Content is not modified: the submitted string is stored verbatim.
    """
    if not content.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Comment content must not be blank",
        )
    if contains_nul_byte(content):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Comment content must not contain null characters",
        )


@router.get("/article/{article_id:int}", response_model=Page[CommentOut])
async def list_comments_by_article_endpoint(
    article_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort_by: Literal["created_at"] = Query(default="created_at"),
    order: Literal["asc", "desc"] = Query(default="asc"),
    db: AsyncSession = Depends(db_helper.session_getter),
    current_user: User | None = Depends(get_current_auth_user_optional),
):
    viewer_id = current_user.id if current_user else None
    if not await is_article_visible(db, article_id, viewer_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        )
    manager = CommentManager(db)
    comments, total = await manager.list_comments_by_article(
        article_id,
        sort_by=sort_by,
        order=order,
        limit=limit,
        offset=offset,
    )
    items = await _serialize_comments(db, comments, viewer_id, include_replies=True)
    return Page[CommentOut](
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/user/{user_id:int}", response_model=Page[CommentOut])
async def list_comments_by_user_endpoint(
    user_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort_by: Literal["created_at"] = Query(default="created_at"),
    order: Literal["asc", "desc"] = Query(default="asc"),
    db: AsyncSession = Depends(db_helper.session_getter),
    current_user: User | None = Depends(get_current_auth_user_optional),
):
    viewer_id = current_user.id if current_user else None
    manager = CommentManager(db)
    comments, total = await manager.list_comments_by_user(
        user_id,
        sort_by=sort_by,
        order=order,
        limit=limit,
        offset=offset,
        viewer_id=viewer_id,
    )
    items = await _serialize_comments(db, comments, viewer_id)
    return Page[CommentOut](
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{comment_id:int}", response_model=CommentOut)
async def get_comment_endpoint(
    comment_id: int,
    db: AsyncSession = Depends(db_helper.session_getter),
    current_user: User | None = Depends(get_current_auth_user_optional),
):
    manager = CommentManager(db)
    comment = await manager.get_comment(comment_id)
    viewer_id = current_user.id if current_user else None
    if not comment or not await is_comment_visible(db, comment_id, viewer_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment not found",
        )
    items = await _serialize_comments(db, [comment], viewer_id, include_replies=True)
    return items[0]


@router.post("/", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
async def create_comment_endpoint(
    request: Request,
    comment_in: CommentCreate,
    db: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user),
):
    if current_user.id != comment_in.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access.",
        )
    _validate_comment_content(comment_in.content)
    enforce_rate_limit(
        request,
        bucket="comment",
        identity=str(current_user.id),
        limit=settings.rate_limit_comment_per_minute,
    )
    if not await is_article_visible(db, comment_in.article_id, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        )
    manager = CommentManager(db)
    if comment_in.parent_id is not None:
        parent = await manager.get_comment(comment_in.parent_id)
        if parent is None or not await is_comment_visible(
            db, comment_in.parent_id, current_user.id
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Parent comment not found",
            )
        if parent.article_id != comment_in.article_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Parent comment must belong to the same article",
            )
        if parent.parent_id is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Replies can only be one level deep",
            )
    comment = await manager.create_comment(
        content=comment_in.content,
        article_id=comment_in.article_id,
        user_id=comment_in.user_id,
        parent_id=comment_in.parent_id,
    )
    await notify_comment_created(
        db,
        comment_id=comment.id,
        article_id=comment.article_id,
        actor_id=current_user.id,
        parent_comment_id=getattr(comment, "parent_id", None),
    )
    items = await _serialize_comments(db, [comment], current_user.id)
    return items[0]


@router.put("/{comment_id:int}", response_model=CommentOut)
async def update_comment_endpoint(
    comment_id: int,
    comment_update: CommentUpdate,
    db: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user),
):
    manager = CommentManager(db)
    existing_comment = await manager.get_comment(comment_id)
    if not existing_comment or not await is_comment_visible(db, comment_id, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment not found",
        )
    if existing_comment.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access.",
        )
    _validate_comment_content(comment_update.content)
    updated_comment = await manager.update_comment(comment_id, comment_update.content)
    items = await _serialize_comments(db, [updated_comment], current_user.id, include_replies=True)
    return items[0]


@router.delete("/{comment_id:int}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment_endpoint(
    comment_id: int,
    db: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user),
):
    manager = CommentManager(db)
    existing_comment = await manager.get_comment(comment_id)
    if not existing_comment or not await is_comment_visible(db, comment_id, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment not found",
        )
    if existing_comment.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access.",
        )
    await manager.delete_comment(comment_id)
