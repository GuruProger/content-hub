from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import Article, Comment, User
from core.models.user import AccountStatus


def article_author_active_clause():
    """SQL condition: the article's author account is active."""
    return Article.author.has(User.status == AccountStatus.ACTIVE)


def comment_author_active_clause():
    """SQL condition: the comment's author account is active."""
    return Comment.user.has(User.status == AccountStatus.ACTIVE)


def article_visibility_clause(viewer_id: int | None):
    """SQL condition: published articles by active authors, or the viewer's own drafts."""
    clause = and_(Article.is_published.is_(True), article_author_active_clause())
    if viewer_id is not None:
        return and_(
            article_author_active_clause(),
            or_(Article.is_published.is_(True), Article.user_id == viewer_id),
        )
    return clause


def is_article_visible_to(article: Article, viewer_id: int | None) -> bool:
    """In-memory mirror of ``article_visibility_clause`` for a loaded article."""
    if article.author.status != AccountStatus.ACTIVE:
        return False
    return article.is_published or (
        viewer_id is not None and article.user_id == viewer_id
    )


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
            comment_author_active_clause(),
        )
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none() is not None
