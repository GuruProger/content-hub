from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import Article, ArticleTag, Tag, User
from core.models.user import AccountStatus
from core.schemas.tag import TagSummarySchema


async def get_tags_page(
    session: AsyncSession,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[TagSummarySchema], int]:
    """Return tags attached to at least one published article with counts."""
    total_stmt = (
        select(func.count(func.distinct(Tag.id)))
        .select_from(Tag)
        .join(ArticleTag, ArticleTag.tag_id == Tag.id)
        .join(Article, Article.id == ArticleTag.article_id)
        .join(User, Article.user_id == User.id)
        .where(
            Article.is_published.is_(True),
            User.status == AccountStatus.ACTIVE,
        )
    )
    total = (await session.execute(total_stmt)).scalar_one()

    article_count = func.count(ArticleTag.article_id)
    stmt = (
        select(Tag.id, Tag.name, article_count.label("article_count"))
        .join(ArticleTag, ArticleTag.tag_id == Tag.id)
        .join(Article, Article.id == ArticleTag.article_id)
        .join(User, Article.user_id == User.id)
        .where(
            Article.is_published.is_(True),
            User.status == AccountStatus.ACTIVE,
        )
        .group_by(Tag.id, Tag.name)
        .order_by(article_count.desc(), Tag.name.collate("C").asc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await session.execute(stmt)).all()
    items = [
        TagSummarySchema(id=row.id, name=row.name, article_count=row.article_count)
        for row in rows
    ]
    return items, int(total)
