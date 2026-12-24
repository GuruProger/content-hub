from typing import Any, cast

from fastapi import HTTPException, status
from sqlalchemy import CursorResult, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.models import Article, ArticleTag, Bookmark
from crud.visibility import article_visibility_clause
from utils.db_errors import get_sqlstate


async def get_bookmark(
    session: AsyncSession,
    article_id: int,
    user_id: int,
) -> Bookmark | None:
    result = await session.execute(
        select(Bookmark).where(
            Bookmark.article_id == article_id,
            Bookmark.user_id == user_id,
        )
    )
    return result.scalar_one_or_none()


async def create_bookmark(
    session: AsyncSession,
    article_id: int,
    user_id: int,
) -> Bookmark:
    bookmark = Bookmark(article_id=article_id, user_id=user_id)
    session.add(bookmark)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        sqlstate = get_sqlstate(exc)
        if sqlstate == "23505":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Bookmark already exists",
            )
        if sqlstate == "23503":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Article not found",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Database integrity error",
        )
    await session.refresh(bookmark)
    return bookmark


async def delete_bookmark(
    session: AsyncSession,
    article_id: int,
    user_id: int,
) -> None:
    """Delete a bookmark with a single DELETE; missing row raises 404."""
    result = await session.execute(
        delete(Bookmark).where(
            Bookmark.article_id == article_id,
            Bookmark.user_id == user_id,
        )
    )
    deleted_rows = cast(CursorResult[Any], result).rowcount
    await session.commit()
    if deleted_rows == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bookmark not found",
        )


async def list_bookmarked_articles(
    session: AsyncSession,
    user_id: int,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Article], int]:
    """Return visible articles bookmarked by ``user_id``, newest save first."""
    visible = article_visibility_clause(user_id)
    base = (
        select(Article.id)
        .join(Bookmark, Bookmark.article_id == Article.id)
        .where(Bookmark.user_id == user_id, visible)
    )
    total = (
        await session.execute(select(func.count()).select_from(base.subquery()))
    ).scalar_one()

    query = (
        select(Article)
        .join(Bookmark, Bookmark.article_id == Article.id)
        .where(Bookmark.user_id == user_id, visible)
        .options(
            selectinload(Article.article_tags).selectinload(ArticleTag.tag),
            selectinload(Article.author),
        )
        .order_by(Bookmark.created_at.desc(), Bookmark.article_id.desc())
        .limit(limit)
        .offset(offset)
    )
    result = await session.execute(query)
    return list(result.scalars().all()), int(total)
