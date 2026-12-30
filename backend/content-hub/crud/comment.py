from typing import Any, Sequence, cast

from fastapi import HTTPException, status
from sqlalchemy import CursorResult, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.models import Article, Comment, LikeComment
from crud.visibility import article_visibility_clause, comment_author_active_clause
from utils.db_errors import get_sqlstate

COMMENT_SORT_COLUMNS = {
    "created_at": Comment.created_at,
}


def _apply_comment_ordering(query, sort_by: str, order: str):
    column = COMMENT_SORT_COLUMNS[sort_by]
    if order == "desc":
        return query.order_by(column.desc(), Comment.id.desc())
    return query.order_by(column.asc(), Comment.id.asc())


async def get_comment_stats(
    session: AsyncSession,
    comment_ids: Sequence[int],
    viewer_id: int | None = None,
) -> tuple[dict[int, int], set[int]]:
    """Return like counts and comment ids liked by viewer in batched queries."""
    ids = list(comment_ids)
    if not ids:
        return {}, set()

    counts_result = await session.execute(
        select(LikeComment.comment_id, func.count(LikeComment.user_id))
        .where(LikeComment.comment_id.in_(ids))
        .group_by(LikeComment.comment_id)
    )
    counts = {comment_id: count for comment_id, count in counts_result.all()}

    liked_ids: set[int] = set()
    if viewer_id is not None:
        liked_result = await session.execute(
            select(LikeComment.comment_id).where(
                LikeComment.comment_id.in_(ids),
                LikeComment.user_id == viewer_id,
            )
        )
        liked_ids = {row[0] for row in liked_result.all()}

    return counts, liked_ids


async def attach_comment_stats(
    session: AsyncSession,
    comments: Sequence[Comment],
    viewer_id: int | None = None,
) -> None:
    counts, liked_ids = await get_comment_stats(
        session, [comment.id for comment in comments], viewer_id
    )
    for comment in comments:
        comment.like_count = counts.get(comment.id, 0)  # pyright: ignore[reportAttributeAccessIssue]
        comment.is_liked = comment.id in liked_ids  # pyright: ignore[reportAttributeAccessIssue]


async def attach_comment_article_titles(
    session: AsyncSession,
    comments: Sequence[Comment],
) -> None:
    """Attach the current title of each comment's article in one batched query."""
    article_ids = list({comment.article_id for comment in comments})
    if not article_ids:
        return
    result = await session.execute(
        select(Article.id, Article.title).where(Article.id.in_(article_ids))
    )
    titles = {article_id: title for article_id, title in result.all()}
    for comment in comments:
        comment.article_title = titles.get(comment.article_id, "")  # pyright: ignore[reportAttributeAccessIssue]


class CommentManager:
    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session

    async def get_comment(self, comment_id: int) -> Comment | None:
        query = (
            select(Comment).filter(Comment.id == comment_id).options(selectinload(Comment.user))
        )
        result = await self.db_session.execute(query)
        return result.scalar()

    async def create_comment(
        self,
        content: str,
        article_id: int,
        user_id: int,
        parent_id: int | None = None,
    ) -> Comment:
        new_comment = Comment(
            content=content,
            article_id=article_id,
            user_id=user_id,
            parent_id=parent_id,
        )
        self.db_session.add(new_comment)
        try:
            await self.db_session.commit()
        except IntegrityError as exc:
            await self.db_session.rollback()
            sqlstate = get_sqlstate(exc)
            if sqlstate == "23503":
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Related object not found",
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Database integrity error",
            )
        comment = await self.get_comment(new_comment.id)
        if comment is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
        return comment

    async def update_comment(self, comment_id: int, new_content: str) -> Comment:
        comment = await self.get_comment(comment_id)
        if not comment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
        comment.content = new_content
        await self.db_session.commit()
        updated_comment = await self.get_comment(comment_id)
        if updated_comment is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
        return updated_comment

    async def delete_comment(self, comment_id: int) -> None:
        """Delete a comment by primary key, raising 404 when no row matches.

        Executes a single DELETE statement so a concurrent double-delete
        reports the same 404 as a missing row instead of a StaleDataError.
        """
        result = await self.db_session.execute(delete(Comment).where(Comment.id == comment_id))
        deleted_rows = cast(CursorResult[Any], result).rowcount
        await self.db_session.commit()
        if deleted_rows == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Comment not found",
            )

    async def list_comments_by_article(
        self,
        article_id: int,
        sort_by: str = "created_at",
        order: str = "asc",
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Comment], int]:
        base = select(Comment).filter(
            Comment.article_id == article_id,
            Comment.parent_id.is_(None),
            comment_author_active_clause(),
        )
        total = (
            await self.db_session.execute(select(func.count()).select_from(base.subquery()))
        ).scalar_one()
        query = (
            _apply_comment_ordering(base.options(selectinload(Comment.user)), sort_by, order)
            .limit(limit)
            .offset(offset)
        )
        result = await self.db_session.execute(query)
        return list(result.scalars().all()), total

    async def list_replies_for_roots(self, root_ids: Sequence[int]) -> list[Comment]:
        ids = list(root_ids)
        if not ids:
            return []
        query = (
            select(Comment)
            .filter(
                Comment.parent_id.in_(ids),
                comment_author_active_clause(),
            )
            .options(selectinload(Comment.user))
            .order_by(Comment.created_at.asc(), Comment.id.asc())
        )
        result = await self.db_session.execute(query)
        return list(result.scalars().all())

    async def list_comments_by_user(
        self,
        user_id: int,
        sort_by: str = "created_at",
        order: str = "asc",
        limit: int = 20,
        offset: int = 0,
        viewer_id: int | None = None,
    ) -> tuple[list[Comment], int]:
        base = (
            select(Comment)
            .join(Article, Comment.article_id == Article.id)
            .filter(
                Comment.user_id == user_id,
                article_visibility_clause(viewer_id),
                comment_author_active_clause(),
            )
        )
        total = (
            await self.db_session.execute(select(func.count()).select_from(base.subquery()))
        ).scalar_one()
        query = (
            _apply_comment_ordering(base.options(selectinload(Comment.user)), sort_by, order)
            .limit(limit)
            .offset(offset)
        )
        result = await self.db_session.execute(query)
        return list(result.scalars().all()), total
