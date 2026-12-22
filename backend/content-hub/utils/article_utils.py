from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import Article, ArticleTag, Tag
from core.schemas.validation import TAG_MAX_LENGTH


def validate_tags(tags: List[str], max_tags: int) -> list[str]:
    """Normalize, validate and deduplicate tag names preserving input order."""
    normalized: list[str] = []
    seen: set[str] = set()
    for tag in tags:
        name = tag.strip().lower()
        if not name:
            raise ValueError("Empty tags are not allowed")
        if len(name) > TAG_MAX_LENGTH:
            raise ValueError(
                f"Tag length must not exceed {TAG_MAX_LENGTH} characters."
            )
        if name not in seen:
            seen.add(name)
            normalized.append(name)

    if len(normalized) > max_tags:
        raise ValueError(f"Maximum number of tags ({max_tags}) exceeded.")

    return normalized


async def process_tags(session: AsyncSession, tag_names: List[str]) -> List[Tag]:
    """Get or create tags by name in a single batch query, preserving order."""
    names = list(dict.fromkeys(tag_names))
    if not names:
        return []

    result = await session.execute(select(Tag).where(Tag.name.in_(names)))
    existing = {tag.name: tag for tag in result.scalars().all()}

    new_tags = [Tag(name=name) for name in names if name not in existing]
    if new_tags:
        session.add_all(new_tags)
        await session.flush()
        for tag in new_tags:
            existing[tag.name] = tag

    return [existing[name] for name in names]


async def sync_article_tags(
    session: AsyncSession, article: Article, new_tag_names: List[str]
) -> None:
    """
    Synchronize article tags with the provided list.
    Adds new tags and removes unused ones, preserving desired order.
    """
    normalized_names = list(dict.fromkeys(new_tag_names))
    new_tags = await process_tags(session, normalized_names)

    existing_by_name = {at.tag.name: at for at in article.article_tags}
    desired_names = {tag.name for tag in new_tags}

    for name, article_tag in existing_by_name.items():
        if name not in desired_names:
            await session.delete(article_tag)

    for tag in new_tags:
        if tag.name not in existing_by_name:
            session.add(ArticleTag(article_id=article.id, tag_id=tag.id))

    await session.flush()


async def delete_unused_tags(session: AsyncSession) -> int:
    """
    Delete tags that aren't associated with any articles.
    Returns the number of tags deleted.
    """
    # Находим неиспользуемые теги (без связанных статей)
    stmt = select(Tag).where(~Tag.article_tags.any())
    result = await session.execute(stmt)
    unused_tags = result.scalars().all()

    # Удаляем неиспользуемые теги
    count = 0
    for tag in unused_tags:
        await session.delete(tag)
        count += 1

    # Если были удаления, применяем изменения
    if count > 0:
        await session.flush()

    return count
