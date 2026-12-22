from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import Article, Comment


def article_visibility_clause(viewer_id: int | None):
    """SQL condition: published articles or the viewer's own drafts."""
    clause = Article.is_published.is_(True)
    if viewer_id is not None:
        return or_(clause, Article.user_id == viewer_id)
    return clause


async def is_article_visible(
    session: AsyncSession, article_id: int, viewer_id: int | None
) -> bool:
    stmt = select(Article.id).where(
        Article.id == article_id,
        article_visibility_clause(viewer_id),
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none() is not None


async def is_comment_visible(
    session: AsyncSession, comment_id: int, viewer_id: int | None
) -> bool:
    stmt = (
        select(Comment.id)
        .join(Article, Comment.article_id == Article.id)
        .where(
            Comment.id == comment_id,
            article_visibility_clause(viewer_id),
        )
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none() is not None
