from typing import Any, cast

from fastapi import HTTPException, status
from sqlalchemy import CursorResult, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import Article, Comment
from core.models.like_comment import LikeComment
from crud.visibility import article_visibility_clause, comment_author_active_clause
from utils.db_errors import get_sqlstate

LIKE_COMMENT_SORT_COLUMNS = {"created_at": LikeComment.created_at}


def _apply_like_comment_ordering(query, sort_by: str, order: str):
    column = LIKE_COMMENT_SORT_COLUMNS[sort_by]
    if order == "desc":
        return query.order_by(
            column.desc(),
            LikeComment.comment_id.desc(),
            LikeComment.user_id.desc(),
        )
    return query.order_by(
        column.asc(),
        LikeComment.comment_id.asc(),
        LikeComment.user_id.asc(),
    )

class LikeCommentManager:
    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session

    async def get_like(self, comment_id: int, user_id: int) -> LikeComment | None:
        query = select(LikeComment).filter(
            LikeComment.comment_id == comment_id,
            LikeComment.user_id == user_id
        )
        result = await self.db_session.execute(query)
        return result.scalar()

    async def create_like(self, comment_id: int, user_id: int) -> LikeComment:
        new_like = LikeComment(
            comment_id=comment_id,
            user_id=user_id,
        )
        self.db_session.add(new_like)
        try:
            await self.db_session.commit()
        except IntegrityError as exc:
            await self.db_session.rollback()
            sqlstate = get_sqlstate(exc)
            if sqlstate == "23505":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Like already exists",
                )
            if sqlstate == "23503":
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Related object not found",
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Database integrity error",
            )
        await self.db_session.refresh(new_like)
        return new_like

    async def delete_like(self, comment_id: int, user_id: int) -> None:
        """Delete a comment like by primary key, raising 404 when no row matches.

        Executes a single DELETE statement so a concurrent double-delete
        reports the same 404 as a missing row instead of a StaleDataError.
        """
        result = await self.db_session.execute(
            delete(LikeComment).where(
                LikeComment.comment_id == comment_id,
                LikeComment.user_id == user_id,
            )
        )
        deleted_rows = cast(CursorResult[Any], result).rowcount
        await self.db_session.commit()
        if deleted_rows == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Like not found",
            )

    async def list_likes_by_comment(
        self,
        comment_id: int,
        sort_by: str = "created_at",
        order: str = "desc",
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[LikeComment], int]:
        base = select(LikeComment).filter(LikeComment.comment_id == comment_id)
        total = (
            await self.db_session.execute(
                select(func.count()).select_from(base.subquery())
            )
        ).scalar_one()
        query = _apply_like_comment_ordering(base, sort_by, order).limit(limit).offset(offset)
        result = await self.db_session.execute(query)
        return list(result.scalars().all()), total

    async def list_likes_by_user(
        self,
        user_id: int,
        sort_by: str = "created_at",
        order: str = "desc",
        limit: int = 20,
        offset: int = 0,
        viewer_id: int | None = None,
    ) -> tuple[list[LikeComment], int]:
        base = (
            select(LikeComment)
            .join(Comment, LikeComment.comment_id == Comment.id)
            .join(Article, Comment.article_id == Article.id)
            .filter(
                LikeComment.user_id == user_id,
                article_visibility_clause(viewer_id),
                comment_author_active_clause(),
            )
        )
        total = (
            await self.db_session.execute(
                select(func.count()).select_from(base.subquery())
            )
        ).scalar_one()
        query = _apply_like_comment_ordering(base, sort_by, order).limit(limit).offset(offset)
        result = await self.db_session.execute(query)
        return list(result.scalars().all()), total
