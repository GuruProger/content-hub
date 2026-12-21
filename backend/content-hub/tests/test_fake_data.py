import pytest
from sqlalchemy import func, select

import fake_data
from core.models import ArticleTag, Tag, User

from .conftest import get_async_session  # noqa: F401


@pytest.mark.asyncio
async def test_create_fake_tags_returns_full_pool_and_is_idempotent(
    get_async_session,
):
    async with get_async_session as session:
        first = await fake_data.create_fake_tags(session)
        assert [tag.name for tag in first] == fake_data.TAG_POOL
        assert len({tag.id for tag in first}) == len(fake_data.TAG_POOL)
        assert all(tag.id is not None for tag in first)

        second = await fake_data.create_fake_tags(session)
        assert [tag.id for tag in second] == [tag.id for tag in first]

        count = await session.execute(
            select(func.count())
            .select_from(Tag)
            .where(Tag.name.in_(fake_data.TAG_POOL))
        )
        assert count.scalar_one() == len(fake_data.TAG_POOL)


@pytest.mark.asyncio
async def test_create_fake_users_reuses_deterministic_identities(
    get_async_session,
):
    async with get_async_session as session:
        first = await fake_data.create_fake_users(session)
        expected_usernames = [
            f"fake_user_{index}"
            for index in range(1, fake_data.NUM_USERS + 1)
        ]
        assert [user.username for user in first] == expected_usernames
        assert len({user.id for user in first}) == fake_data.NUM_USERS

        second = await fake_data.create_fake_users(session)
        assert [user.id for user in second] == [user.id for user in first]

        count = await session.execute(
            select(func.count())
            .select_from(User)
            .where(User.username.in_(expected_usernames))
        )
        assert count.scalar_one() == fake_data.NUM_USERS


@pytest.mark.asyncio
async def test_create_fake_articles_links_existing_tags(
    get_async_session, monkeypatch
):
    monkeypatch.setattr(fake_data, "NUM_ARTICLES_PER_USER", (1, 1))
    async with get_async_session as session:
        await fake_data.create_fake_tags(session)
        existing_tags = await fake_data.create_fake_tags(session)
        users = await fake_data.create_fake_users(session)
        articles = await fake_data.create_fake_articles(
            session, users, existing_tags
        )
        assert len(articles) == fake_data.NUM_USERS

        for article in articles:
            tag_count = await session.execute(
                select(func.count())
                .select_from(ArticleTag)
                .where(ArticleTag.article_id == article.id)
            )
            assert tag_count.scalar_one() > 0
