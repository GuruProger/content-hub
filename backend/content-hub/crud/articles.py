import base64
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Sequence

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only, selectinload

from core.config import settings
from core.models import Article, ArticleTag, Bookmark, Comment, Follow, LikeArticle, Tag, User
from core.models.mixins.timestamp_mixin import utc_now
from core.models.user import AccountStatus
from core.schemas.article import (
    ArticleCreateSchema,
    ArticlePreviewSchema,
    ArticleReadSchema,
    ArticleUpdateSchema,
    TagReadSchema,
)
from core.schemas.common import AuthorBriefSchema
from crud.visibility import article_author_active_clause
from utils.article_utils import (
    delete_unused_tags,
    process_tags,
    sync_article_tags,
    validate_tags,
)
from utils.decorators import article_error_handler


@article_error_handler
async def create_article(
    session: AsyncSession,
    article_create: ArticleCreateSchema,
) -> Article:
    """
    Create a new article with tags in the database.
    Handles article creation, tag processing, and database transactions.

    :param session: AsyncSession for database interaction
    :param article_create: Article creation data (including tags)
    :return: The created article with loaded tags
    """
    # Extract article data excluding tags (handled separately)
    article_data = article_create.model_dump(exclude={"tags"})
    article = Article(**article_data)
    session.add(article)
    await session.flush()  # Flush to get the article ID before adding tags

    # Process tags if provided
    if article_create.tags:
        normalized_tags = validate_tags(article_create.tags, settings.article.max_tags)

        # Get or create tags and associate with article, persisting the order
        tags = await process_tags(session, normalized_tags)
        for position, tag in enumerate(tags):
            session.add(ArticleTag(article_id=article.id, tag_id=tag.id, position=position))

    # Commit transaction
    await session.commit()

    # Reload with relationships so response serialization never lazy-loads.
    return await get_article(session=session, article_id=article.id)


@article_error_handler
async def get_article(
    session: AsyncSession,
    article_id: int,
) -> Article:
    """
    Retrieve an article with its tags by ID.
    Uses eager loading for tags to avoid N+1 query problem.

    :param session: AsyncSession for database interaction
    :param article_id: ID of the article to retrieve
    :return: Article with loaded tags
    """
    # Build query with eager loading of tags
    stmt = (
        select(Article)
        .where(Article.id == article_id)
        .options(
            selectinload(Article.author),
            selectinload(Article.article_tags).selectinload(  # Load through junction table
                ArticleTag.tag
            ),  # Then load actual tags
        )
    )
    result = await session.execute(stmt)
    article = result.scalar_one_or_none()

    if not article:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found")

    return article


@article_error_handler
async def update_article(
    session: AsyncSession,
    article_id: int,
    article_update: ArticleUpdateSchema,
) -> Article:
    """
    Update an article and its tags.
    Handles partial updates and tag synchronization.

    :param session: AsyncSession for database interaction
    :param article_id: ID of the article to update
    :param article_update: Article update data (including optional tags)
    :return: Updated article with loaded tags
    """
    # Load article with tags
    stmt = (
        select(Article)
        .where(Article.id == article_id)
        .options(selectinload(Article.article_tags).selectinload(ArticleTag.tag))
    )
    result = await session.execute(stmt)
    article = result.scalar_one_or_none()

    if not article:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found")

    # Apply partial update to article fields
    update_data = article_update.model_dump(
        exclude_unset=True,  # Only include provided fields
        exclude={"tags"},  # Handle tags separately
    )
    for field, value in update_data.items():
        setattr(article, field, value)

    # Process tags if provided in update
    if article_update.tags is not None:
        normalized_tags = validate_tags(article_update.tags, settings.article.max_tags)
        existing_tag_names = [article_tag.tag.name for article_tag in article.article_tags]

        # Synchronize tags (add new, reorder, remove detached)
        removed_tag_ids = await sync_article_tags(
            session=session, article=article, new_tag_names=normalized_tags
        )
        await delete_unused_tags(session, removed_tag_ids)
        if normalized_tags != existing_tag_names:
            article.updated_at = utc_now()

    # Update the article in the database before commit
    await session.flush()

    # Commit changes
    await session.commit()

    # Expire and reload so relationships (tags, author) reflect the update.
    session.expire(article)
    return await get_article(session=session, article_id=article_id)


@article_error_handler
async def set_article_cover(
    session: AsyncSession,
    article_id: int,
    cover: bytes | None,
) -> Article:
    """Store or remove an article cover and return the reloaded article."""
    article = await get_article(session=session, article_id=article_id)
    article.cover = cover
    await session.commit()
    session.expire(article)
    return await get_article(session=session, article_id=article_id)


@article_error_handler
async def delete_article(
    session: AsyncSession,
    article_id: int,
    cleanup_unused_tags: bool = True,
) -> None:
    """
    Delete an article and optionally remove unused tags.
    Performs cleanup of orphaned tags if requested.

    :param session: AsyncSession for database interaction
    :param article_id: ID of the article to delete
    :param cleanup_unused_tags: If True, removes tags that this article
        detached and that no other article uses
    """
    stmt = (
        select(Article).where(Article.id == article_id).options(selectinload(Article.article_tags))
    )
    article = (await session.execute(stmt)).scalar_one_or_none()
    if not article:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found")
    detached_tag_ids = [article_tag.tag_id for article_tag in article.article_tags]

    await session.delete(article)
    await session.flush()

    # Clean up tags detached by this delete if requested before committing so
    # both changes are persisted atomically.
    if cleanup_unused_tags:
        await delete_unused_tags(session, detached_tag_ids)

    await session.commit()


ARTICLE_SORT_COLUMNS = {
    "created_at": Article.created_at,
    "updated_at": Article.updated_at,
    "rating": Article.rating,
}


def _escape_like(value: str) -> str:
    """Escape SQL LIKE wildcards so user input is matched literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _apply_article_ordering(query, sort_by: str, order: str):
    if sort_by == "like_count":
        like_count = (
            select(func.count(LikeArticle.user_id))
            .where(LikeArticle.article_id == Article.id)
            .scalar_subquery()
        )
        if order == "desc":
            return query.order_by(like_count.desc(), Article.created_at.desc(), Article.id.desc())
        return query.order_by(like_count.asc(), Article.created_at.asc(), Article.id.asc())
    column = ARTICLE_SORT_COLUMNS[sort_by]
    if order == "desc":
        return query.order_by(column.desc(), Article.id.desc())
    return query.order_by(column.asc(), Article.id.asc())


def _preview_load_fields(include_content: bool = False) -> list:
    fields = [
        Article.id,
        Article.title,
        Article.rating,
        Article.user_id,
        Article.created_at,
        Article.updated_at,
        Article.is_published,
        Article.cover,
    ]
    if include_content:
        fields.append(Article.content)
    return fields


async def _count_articles(session: AsyncSession, base_query) -> int:
    count_stmt = select(func.count()).select_from(base_query.subquery())
    return (await session.execute(count_stmt)).scalar_one()


@article_error_handler
async def get_user_articles_page(
    session: AsyncSession,
    user_id: int,
    published_filter: bool | None = None,
    sort_by: str = "created_at",
    order: str = "desc",
    limit: int = 20,
    offset: int = 0,
) -> tuple[Sequence[Article], int]:
    """Retrieve a page of a user's articles with tags and author."""
    base_query = select(Article).where(
        Article.user_id == user_id,
        article_author_active_clause(),
    )
    if published_filter is not None:
        base_query = base_query.where(Article.is_published.is_(published_filter))

    total = await _count_articles(session, base_query)

    query = (
        _apply_article_ordering(
            base_query.options(
                selectinload(Article.article_tags).selectinload(ArticleTag.tag),
                selectinload(Article.author),
                load_only(*_preview_load_fields(include_content=False)),
            ),
            sort_by,
            order,
        )
        .limit(limit)
        .offset(offset)
    )

    result = await session.execute(query)
    articles = result.scalars().all()
    return articles, total


@article_error_handler
async def get_suggested_articles_page(
    session: AsyncSession,
    tags: list[str] | None = None,
    search: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    user_id: int | None = None,
    include_content: bool = False,
    sort_by: str = "created_at",
    order: str = "desc",
    limit: int = 20,
    offset: int = 0,
) -> tuple[Sequence[Article], int]:
    """
    Retrieve a page of published articles with optional filters.

    ``end_date`` is an inclusive day boundary: rows are matched with a
    half-open range ``created_at < end_date + 1 day`` so sub-second timestamps
    on that day are not dropped.
    """
    base_query = select(Article).where(
        Article.is_published.is_(True),
        article_author_active_clause(),
    )

    if start_date:
        base_query = base_query.where(Article.created_at >= start_date)
    if end_date:
        base_query = base_query.where(Article.created_at < end_date + timedelta(days=1))

    if tags:
        tag_conditions = []
        for tag_name in tags:
            subquery = (
                select(ArticleTag.article_id)
                .join(Tag, ArticleTag.tag_id == Tag.id)
                .where(Tag.name == tag_name)
                .scalar_subquery()
            )
            tag_conditions.append(Article.id.in_(subquery))
        if tag_conditions:
            base_query = base_query.where(and_(*tag_conditions))

    if user_id is not None:
        base_query = base_query.where(Article.user_id == user_id)

    if search:
        pattern = f"%{_escape_like(search)}%"
        base_query = base_query.where(
            or_(
                Article.title.ilike(pattern, escape="\\"),
                Article.content.ilike(pattern, escape="\\"),
            )
        )

    total = await _count_articles(session, base_query)

    query = (
        _apply_article_ordering(
            base_query.options(
                selectinload(Article.article_tags).selectinload(ArticleTag.tag),
                selectinload(Article.author),
                load_only(*_preview_load_fields(include_content=include_content)),
            ),
            sort_by,
            order,
        )
        .limit(limit)
        .offset(offset)
    )

    result = await session.execute(query)
    articles = result.scalars().all()
    return articles, total


@article_error_handler
async def get_following_articles_page(
    session: AsyncSession,
    *,
    follower_id: int,
    sort_by: str = "created_at",
    order: str = "desc",
    limit: int = 20,
    offset: int = 0,
) -> tuple[Sequence[Article], int]:
    """Return published articles by active authors the user follows."""
    base_query = (
        select(Article)
        .join(Follow, Follow.following_id == Article.user_id)
        .where(
            Follow.follower_id == follower_id,
            Article.is_published.is_(True),
            article_author_active_clause(),
        )
    )
    total = await _count_articles(session, base_query)
    query = (
        _apply_article_ordering(
            base_query.options(
                selectinload(Article.article_tags).selectinload(ArticleTag.tag),
                selectinload(Article.author),
                load_only(*_preview_load_fields(include_content=False)),
            ),
            sort_by,
            order,
        )
        .limit(limit)
        .offset(offset)
    )
    result = await session.execute(query)
    return result.scalars().all(), total


async def get_published_article_sitemap_entries(
    session: AsyncSession,
) -> Sequence[tuple[int, datetime]]:
    """Return ``(id, updated_at)`` pairs for published articles, newest first."""
    result = await session.execute(
        select(Article.id, Article.updated_at)
        .where(
            Article.is_published.is_(True),
            article_author_active_clause(),
        )
        .order_by(Article.created_at.desc(), Article.id.desc())
    )
    return [(row.id, row.updated_at) for row in result.all()]


@article_error_handler
async def get_related_articles(
    session: AsyncSession,
    article_id: int,
    tag_ids: Sequence[int],
    limit: int = 4,
) -> tuple[Sequence[Article], int]:
    """Return published articles that share at least one tag with ``article_id``.

    Ranked by the number of shared tags (descending), then newest first, then
    highest id. The target article itself is never included.
    """
    if not tag_ids:
        return [], 0

    shared_tags = func.count(func.distinct(ArticleTag.tag_id)).label("shared_tags")
    ranked = (
        select(
            Article.id.label("id"),
            Article.created_at.label("created_at"),
            shared_tags,
        )
        .join(ArticleTag, ArticleTag.article_id == Article.id)
        .where(
            Article.is_published.is_(True),
            article_author_active_clause(),
            Article.id != article_id,
            ArticleTag.tag_id.in_(list(tag_ids)),
        )
        .group_by(Article.id, Article.created_at)
        .subquery()
    )

    total = int((await session.execute(select(func.count()).select_from(ranked))).scalar_one())

    ranked_ids = list(
        (
            await session.execute(
                select(ranked.c.id)
                .order_by(
                    ranked.c.shared_tags.desc(),
                    ranked.c.created_at.desc(),
                    ranked.c.id.desc(),
                )
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    if not ranked_ids:
        return [], total

    result = await session.execute(
        select(Article)
        .where(Article.id.in_(ranked_ids))
        .options(
            selectinload(Article.article_tags).selectinload(ArticleTag.tag),
            selectinload(Article.author),
            load_only(*_preview_load_fields(include_content=False)),
        )
    )
    articles_by_id = {article.id: article for article in result.scalars().all()}
    ordered = [
        articles_by_id[related_id] for related_id in ranked_ids if related_id in articles_by_id
    ]
    return ordered, total


@dataclass(frozen=True)
class ArticleStats:
    """Typed view-dependent like/comment/bookmark stats for an article."""

    like_count: int = 0
    comment_count: int = 0
    is_liked: bool = False
    is_saved: bool = False


async def get_article_stats(
    session: AsyncSession,
    article_ids: Sequence[int],
    viewer_id: int | None = None,
) -> dict[int, ArticleStats]:
    """Return like/comment counts and viewer like/bookmark flags for article ids."""
    ids = list(article_ids)
    if not ids:
        return {}

    counts_result = await session.execute(
        select(LikeArticle.article_id, func.count(LikeArticle.user_id))
        .where(LikeArticle.article_id.in_(ids))
        .group_by(LikeArticle.article_id)
    )
    counts = {article_id: count for article_id, count in counts_result.all()}

    comment_counts_result = await session.execute(
        select(Comment.article_id, func.count(Comment.id))
        .join(User, Comment.user_id == User.id)
        .where(
            Comment.article_id.in_(ids),
            User.status == AccountStatus.ACTIVE,
        )
        .group_by(Comment.article_id)
    )
    comment_counts = {article_id: count for article_id, count in comment_counts_result.all()}

    liked_ids: set[int] = set()
    saved_ids: set[int] = set()
    if viewer_id is not None:
        liked_result = await session.execute(
            select(LikeArticle.article_id).where(
                LikeArticle.article_id.in_(ids),
                LikeArticle.user_id == viewer_id,
            )
        )
        liked_ids = {row[0] for row in liked_result.all()}
        saved_result = await session.execute(
            select(Bookmark.article_id).where(
                Bookmark.article_id.in_(ids),
                Bookmark.user_id == viewer_id,
            )
        )
        saved_ids = {row[0] for row in saved_result.all()}

    return {
        article_id: ArticleStats(
            like_count=counts.get(article_id, 0),
            comment_count=comment_counts.get(article_id, 0),
            is_liked=article_id in liked_ids,
            is_saved=article_id in saved_ids,
        )
        for article_id in ids
    }


def _article_cover_payload(article: Article) -> str | None:
    cover = article.cover
    if not cover:
        return None
    return base64.b64encode(cover).decode("utf-8")


def _article_tags_payload(article: Article) -> list[TagReadSchema]:
    return [
        TagReadSchema(id=article_tag.tag.id, name=article_tag.tag.name)
        for article_tag in article.article_tags
    ]


def build_article_preview(
    article: Article,
    stats: ArticleStats,
    include_content: bool = False,
) -> ArticlePreviewSchema:
    """Build preview schema without touching unloaded mapped content."""
    return ArticlePreviewSchema(
        id=article.id,
        title=article.title,
        user_id=article.user_id,
        author=AuthorBriefSchema(
            id=article.author.id,
            username=article.author.username,
        ),
        created_at=article.created_at,
        updated_at=article.updated_at,
        is_published=article.is_published,
        rating=article.rating,
        like_count=stats.like_count,
        comment_count=stats.comment_count,
        is_liked=stats.is_liked,
        is_saved=stats.is_saved,
        tags=_article_tags_payload(article),
        cover=_article_cover_payload(article),
        content=article.content if include_content else None,
    )


def build_article_read(
    article: Article,
    stats: ArticleStats,
) -> ArticleReadSchema:
    """Build full article schema for single-article responses."""
    return ArticleReadSchema(
        id=article.id,
        title=article.title,
        content=article.content,
        user_id=article.user_id,
        author=AuthorBriefSchema(
            id=article.author.id,
            username=article.author.username,
        ),
        created_at=article.created_at,
        updated_at=article.updated_at,
        is_published=article.is_published,
        rating=article.rating,
        like_count=stats.like_count,
        comment_count=stats.comment_count,
        is_liked=stats.is_liked,
        is_saved=stats.is_saved,
        tags=_article_tags_payload(article),
        cover=_article_cover_payload(article),
    )
