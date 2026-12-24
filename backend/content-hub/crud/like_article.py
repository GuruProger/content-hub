from typing import Any, cast

from fastapi import HTTPException, status
from sqlalchemy import CursorResult, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import Article
from core.models.like_article import LikeArticle
from crud.visibility import article_visibility_clause
from utils.db_errors import get_sqlstate

LIKE_ARTICLE_SORT_COLUMNS = {"created_at": LikeArticle.created_at}


def _apply_like_article_ordering(query, sort_by: str, order: str):
    column = LIKE_ARTICLE_SORT_COLUMNS[sort_by]
    if order == "desc":
        return query.order_by(
            column.desc(),
            LikeArticle.article_id.desc(),
            LikeArticle.user_id.desc(),
        )
    return query.order_by(
        column.asc(),
        LikeArticle.article_id.asc(),
        LikeArticle.user_id.asc(),
    )


class LikeManager:
    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session

    async def get_like(self, article_id: int, user_id: int) -> LikeArticle | None:
        query = select(LikeArticle).filter(
            LikeArticle.article_id == article_id, LikeArticle.user_id == user_id
        )
        result = await self.db_session.execute(query)
        return result.scalar()

    async def create_like(self, article_id: int, user_id: int) -> LikeArticle:
        new_like = LikeArticle(
            article_id=article_id,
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

    async def delete_like(self, article_id: int, user_id: int) -> None:
        """Delete a like by primary key, raising 404 when no row matches.

        Executes a single DELETE statement so a concurrent double-delete
        reports the same 404 as a missing row instead of a StaleDataError.
        """
        result = await self.db_session.execute(
            delete(LikeArticle).where(
                LikeArticle.article_id == article_id,
                LikeArticle.user_id == user_id,
            )
        )
        deleted_rows = cast(CursorResult[Any], result).rowcount
        await self.db_session.commit()
        if deleted_rows == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Like not found",
            )

    async def list_likes_by_article(
        self,
        article_id: int,
        sort_by: str = "created_at",
        order: str = "desc",
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[LikeArticle], int]:
        base = select(LikeArticle).filter(LikeArticle.article_id == article_id)
        total = (
            await self.db_session.execute(
                select(func.count()).select_from(base.subquery())
            )
        ).scalar_one()
        query = _apply_like_article_ordering(base, sort_by, order).limit(limit).offset(offset)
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
    ) -> tuple[list[LikeArticle], int]:
        base = (
            select(LikeArticle)
            .join(Article, LikeArticle.article_id == Article.id)
            .filter(
                LikeArticle.user_id == user_id,
                article_visibility_clause(viewer_id),
            )
        )
        total = (
            await self.db_session.execute(
                select(func.count()).select_from(base.subquery())
            )
        ).scalar_one()
        query = _apply_like_article_ordering(base, sort_by, order).limit(limit).offset(offset)
        result = await self.db_session.execute(query)
        return list(result.scalars().all()), total
