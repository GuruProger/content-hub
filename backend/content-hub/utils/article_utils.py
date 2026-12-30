from typing import Any, Iterable, List, cast

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import CursorResult, delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import Article, ArticleTag, Tag
from core.schemas.validation import (
    TAG_MAX_LENGTH,
    contains_invalid_xml_char,
    contains_nul_byte,
)
from utils.image_utils import process_image


def validate_tags(tags: List[str], max_tags: int) -> list[str]:
    """Normalize, validate and deduplicate tag names preserving input order."""
    normalized: list[str] = []
    seen: set[str] = set()
    for tag in tags:
        name = tag.strip().lower()
        if not name:
            raise ValueError("Empty tags are not allowed")
        if contains_nul_byte(name):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Tag name must not contain NUL bytes",
            )
        if contains_invalid_xml_char(name):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Tag name contains characters that are invalid in XML",
            )
        if len(name) > TAG_MAX_LENGTH:
            raise ValueError(f"Tag length must not exceed {TAG_MAX_LENGTH} characters.")
        if name not in seen:
            seen.add(name)
            normalized.append(name)

    if len(normalized) > max_tags:
        raise ValueError(f"Maximum number of tags ({max_tags}) exceeded.")

    return normalized


async def process_tags(session: AsyncSession, tag_names: List[str]) -> List[Tag]:
    """
    Get or create tags by name, preserving input order.

    Missing names are inserted with ``INSERT ... ON CONFLICT (name) DO NOTHING``
    so two concurrent requests creating the same new tag cannot fail on the
    unique constraint: one inserts the row, the other reuses it. The full
    requested name set is then re-selected in a single query, so every returned
    ``Tag`` is a persisted row.
    """
    names = list(dict.fromkeys(tag_names))
    if not names:
        return []

    upsert_stmt = pg_insert(Tag).values([{"name": name} for name in names])
    await session.execute(upsert_stmt.on_conflict_do_nothing(index_elements=["name"]))

    result = await session.execute(select(Tag).where(Tag.name.in_(names)))
    existing = {tag.name: tag for tag in result.scalars().all()}
    return [existing[name] for name in names]


async def sync_article_tags(
    session: AsyncSession, article: Article, new_tag_names: List[str]
) -> list[int]:
    """
    Synchronize article tags with the provided list, persisting tag order.

    Tags that stay keep their association (with ``position`` rewritten to the
    index in ``new_tag_names``); associations for tags that are no longer
    requested are deleted. Returns the ids of the detached tags so the caller
    can run the scoped orphan cleanup on them.
    """
    normalized_names = list(dict.fromkeys(new_tag_names))
    new_tags = await process_tags(session, normalized_names)
    desired_ids = {tag.id for tag in new_tags}

    existing_by_tag_id = {at.tag_id: at for at in article.article_tags}
    removed_tag_ids = [at.tag_id for at in article.article_tags if at.tag_id not in desired_ids]
    for tag_id in removed_tag_ids:
        await session.delete(existing_by_tag_id[tag_id])

    for position, tag in enumerate(new_tags):
        article_tag = existing_by_tag_id.get(tag.id)
        if article_tag is None:
            session.add(ArticleTag(article_id=article.id, tag_id=tag.id, position=position))
        else:
            article_tag.position = position

    await session.flush()
    return removed_tag_ids


async def delete_unused_tags(session: AsyncSession, tag_ids: Iterable[int]) -> int:
    """
    Delete the given tags if no article references them anymore.

    Only the tag ids detached by the current operation are considered, and the
    "still referenced" check runs atomically inside a single ``DELETE ... WHERE
    NOT EXISTS`` statement, so a tag another transaction is attaching is never
    removed. Returns the number of tags deleted.
    """
    ids = list(dict.fromkeys(tag_ids))
    if not ids:
        return 0

    stmt = (
        delete(Tag)
        .where(
            Tag.id.in_(ids),
            ~select(ArticleTag.tag_id).where(ArticleTag.tag_id == Tag.id).exists(),
        )
        .execution_options(synchronize_session=False)
    )
    result = await session.execute(stmt)
    return cast(CursorResult[Any], result).rowcount or 0


async def process_cover(
    cover: UploadFile | None,
    max_size_mb: int = 5,
    max_dimensions: tuple[int, int] = (2000, 2000),
) -> bytes | None:
    """Validate and re-encode an uploaded article cover image."""
    return await process_image(
        cover,
        field="cover",
        label="Cover",
        max_size_mb=max_size_mb,
        max_dimensions=max_dimensions,
    )
