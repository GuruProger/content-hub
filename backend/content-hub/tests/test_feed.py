import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from uuid import uuid4

import pytest
from sqlalchemy import update

from api.auth.auth_utils import decode_jwt
from api.feed import build_excerpt
from core.config import settings
from core.models import Article, Tag

ARTICLES_URL = "/api/v1/articles/"
FEED_URL = "/feed.xml"
ATOM_NS = "{http://www.w3.org/2005/Atom}"
DC_NS = "{http://purl.org/dc/elements/1.1/}"


async def _create_user(async_client) -> tuple[int, str]:
    suffix = uuid4().hex[:10]
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": f"feed_{suffix}",
            "email": f"feed_{suffix}@example.com",
            "password": "FeedPass123!",
        },
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    return int(decode_jwt(token)["sub"]), token


async def _create_article(
    async_client,
    user_id: int,
    token: str,
    *,
    title: str,
    content: str = "Feed test content.",
    tags: list[str] | None = None,
    is_published: bool = True,
) -> dict:
    response = await async_client.post(
        ARTICLES_URL,
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": title,
            "content": content,
            "user_id": user_id,
            "is_published": is_published,
            "tags": tags or [],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _channel(root: ET.Element) -> ET.Element:
    assert root.tag == "rss"
    assert root.attrib.get("version") == "2.0"
    channel = root.find("channel")
    assert channel is not None
    return channel


def _item_links(channel: ET.Element) -> list[str]:
    return [item.findtext("link") or "" for item in channel.findall("item")]


@pytest.mark.asyncio
async def test_feed_lists_published_articles_newest_first_and_excludes_drafts(
    async_client,
):
    user_id, token = await _create_user(async_client)
    suffix = uuid4().hex[:10]
    tag_name = f"feedtag-{suffix}"

    first = await _create_article(
        async_client,
        user_id,
        token,
        title=f"Feed one {suffix}",
        content=f"First body with {suffix}.",
        tags=[tag_name],
    )
    second = await _create_article(
        async_client,
        user_id,
        token,
        title=f"Feed two {suffix}",
        content=f"Second body with {suffix}.",
        tags=[tag_name],
    )
    draft = await _create_article(
        async_client,
        user_id,
        token,
        title=f"Feed draft {suffix}",
        content=f"Draft body with {suffix}.",
        tags=[tag_name],
        is_published=False,
    )

    response = await async_client.get(FEED_URL)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/rss+xml")
    assert response.headers["cache-control"] == "public, max-age=300"

    root = ET.fromstring(response.content)
    channel = _channel(root)
    assert channel.findtext("title") == "Content Hub"
    assert channel.findtext("link") == settings.site_url
    assert channel.findtext("description")
    assert channel.findtext("language") == "en"
    last_build = channel.findtext("lastBuildDate")
    assert last_build is not None
    parsedate_to_datetime(last_build)

    self_link = channel.find(f"{ATOM_NS}link")
    assert self_link is not None
    assert self_link.attrib.get("rel") == "self"
    assert self_link.attrib.get("type") == "application/rss+xml"
    assert self_link.attrib.get("href") == "http://test/feed.xml"

    links = _item_links(channel)
    first_link = f"{settings.site_url}/articles/{first['id']}"
    second_link = f"{settings.site_url}/articles/{second['id']}"
    draft_link = f"{settings.site_url}/articles/{draft['id']}"
    assert first_link in links
    assert second_link in links
    assert draft_link not in links
    assert links.index(second_link) < links.index(first_link)

    items_by_link = {
        item.findtext("link"): item for item in channel.findall("item")
    }
    our_item = items_by_link[second_link]
    assert our_item.findtext("title") == f"Feed two {suffix}"
    guid = our_item.find("guid")
    assert guid is not None
    assert guid.text == second_link
    assert guid.attrib.get("isPermaLink") == "true"
    pub_date = our_item.findtext("pubDate")
    assert pub_date is not None
    published_at = datetime.fromisoformat(second["created_at"]).replace(
        tzinfo=timezone.utc
    )
    parsed_date = parsedate_to_datetime(pub_date)
    assert abs((parsed_date - published_at).total_seconds()) < 1
    assert our_item.findtext(f"{DC_NS}creator")
    author_username = our_item.findtext(f"{DC_NS}creator")
    assert author_username is not None
    assert author_username.startswith("feed_")
    categories = [c.text for c in our_item.findall("category")]
    assert tag_name in categories
    description = our_item.findtext("description") or ""
    assert suffix in description

    # Feed is public: even the author's token never exposes drafts.
    with_auth = await async_client.get(
        FEED_URL, headers={"Authorization": f"Bearer {token}"}
    )
    assert with_auth.status_code == 200
    auth_links = _item_links(_channel(ET.fromstring(with_auth.content)))
    assert draft_link not in auth_links


@pytest.mark.asyncio
async def test_feed_escapes_xml_special_characters(async_client):
    user_id, token = await _create_user(async_client)
    suffix = uuid4().hex[:10]
    title = f'R&D <script>alert("x")</script> {suffix}'
    content = f'5 < 6 & "quoted" > 2 for {suffix}.'
    article = await _create_article(
        async_client, user_id, token, title=title, content=content
    )

    response = await async_client.get(FEED_URL)
    assert response.status_code == 200
    raw = response.text
    assert "<script>alert" not in raw
    assert "&lt;script&gt;" in raw

    channel = _channel(ET.fromstring(response.content))
    link = f"{settings.site_url}/articles/{article['id']}"
    items_by_link = {
        item.findtext("link"): item for item in channel.findall("item")
    }
    item = items_by_link[link]
    assert item.findtext("title") == title
    assert content in (item.findtext("description") or "")


def test_build_excerpt_strips_markup_and_truncates():
    content = (
        "## Heading\n\n"
        "> Pull quote here.\n\n"
        "```python\nprint('hello')\n```\n\n"
        "Final   paragraph & details."
    )
    excerpt = build_excerpt(content, max_length=120)
    assert "##" not in excerpt
    assert "> Pull" not in excerpt
    assert "```" not in excerpt
    assert "  " not in excerpt
    assert excerpt.startswith("Heading Pull quote here.")
    assert "Final paragraph & details." in excerpt

    long_excerpt = build_excerpt("word " * 100, max_length=40)
    assert len(long_excerpt) <= 40
    assert long_excerpt.endswith("…")
    assert not long_excerpt[:-1].endswith(" ")


@pytest.mark.asyncio
async def test_feed_tag_filter_and_limit_validation(async_client):
    user_id, token = await _create_user(async_client)
    suffix = uuid4().hex[:10]
    tag_a = f"feed-a-{suffix}"
    tag_b = f"feed-b-{suffix}"
    article_a = await _create_article(
        async_client, user_id, token, title=f"A {suffix}", tags=[tag_a]
    )
    article_b = await _create_article(
        async_client, user_id, token, title=f"B {suffix}", tags=[tag_b]
    )
    draft_a = await _create_article(
        async_client,
        user_id,
        token,
        title=f"Draft A {suffix}",
        tags=[tag_a],
        is_published=False,
    )

    filtered = await async_client.get(FEED_URL, params={"tag": tag_a.upper()})
    assert filtered.status_code == 200
    channel = _channel(ET.fromstring(filtered.content))
    links = _item_links(channel)
    link_a = f"{settings.site_url}/articles/{article_a['id']}"
    link_b = f"{settings.site_url}/articles/{article_b['id']}"
    draft_link = f"{settings.site_url}/articles/{draft_a['id']}"
    assert links == [link_a]
    assert link_b not in links
    assert draft_link not in links

    missing = await async_client.get(
        FEED_URL, params={"tag": f"no-such-feed-tag-{suffix}"}
    )
    assert missing.status_code == 200
    missing_channel = _channel(ET.fromstring(missing.content))
    assert missing_channel.findall("item") == []

    limited = await async_client.get(FEED_URL, params={"limit": 1})
    assert limited.status_code == 200
    limited_channel = _channel(ET.fromstring(limited.content))
    assert len(limited_channel.findall("item")) == 1

    for params in (
        {"limit": 0},
        {"limit": 51},
        {"limit": "abc"},
        {"tag": "x" * 51},
    ):
        invalid = await async_client.get(FEED_URL, params=params)
        assert invalid.status_code == 422, (params, invalid.text)


@pytest.mark.asyncio
async def test_feed_author_filter_and_validation(async_client):
    first_id, first_token = await _create_user(async_client)
    second_id, second_token = await _create_user(async_client)
    suffix = uuid4().hex[:10]
    shared_tag = f"feed-author-{suffix}"

    first_published = await _create_article(
        async_client,
        first_id,
        first_token,
        title=f"Author one {suffix}",
        tags=[shared_tag],
    )
    first_draft = await _create_article(
        async_client,
        first_id,
        first_token,
        title=f"Author one draft {suffix}",
        tags=[shared_tag],
        is_published=False,
    )
    second_published = await _create_article(
        async_client,
        second_id,
        second_token,
        title=f"Author two {suffix}",
        tags=[shared_tag],
    )

    by_author = await async_client.get(FEED_URL, params={"user_id": first_id})
    assert by_author.status_code == 200, by_author.text
    assert by_author.headers["content-type"].startswith("application/rss+xml")
    links = _item_links(_channel(ET.fromstring(by_author.content)))
    first_link = f"{settings.site_url}/articles/{first_published['id']}"
    assert links == [first_link]
    assert f"{settings.site_url}/articles/{first_draft['id']}" not in links
    assert f"{settings.site_url}/articles/{second_published['id']}" not in links

    combined = await async_client.get(
        FEED_URL, params={"user_id": first_id, "tag": shared_tag.upper()}
    )
    assert combined.status_code == 200, combined.text
    assert _item_links(_channel(ET.fromstring(combined.content))) == [first_link]

    mismatched = await async_client.get(
        FEED_URL, params={"user_id": second_id, "tag": f"no-such-tag-{suffix}"}
    )
    assert mismatched.status_code == 200, mismatched.text
    assert _channel(ET.fromstring(mismatched.content)).findall("item") == []

    missing = await async_client.get(FEED_URL, params={"user_id": 999_999_999})
    assert missing.status_code == 200, missing.text
    assert _channel(ET.fromstring(missing.content)).findall("item") == []

    for value in ("0", "-1", "abc"):
        invalid = await async_client.get(FEED_URL, params={"user_id": value})
        assert invalid.status_code == 422, (value, invalid.text)


@pytest.mark.asyncio
async def test_feed_sanitizes_legacy_invalid_xml_characters(
    async_client, get_async_session
):
    user_id, token = await _create_user(async_client)
    suffix = uuid4().hex[:10]
    tag_name = f"legacy-tag-{suffix}"
    article = await _create_article(
        async_client,
        user_id,
        token,
        title=f"Legacy title {suffix}",
        content=f"Legacy body {suffix}.",
        tags=[tag_name],
    )
    bad_title = f"Legacy\x01\x0b title <{suffix}> & more"
    bad_content = f"Legacy\x02\x1f body {suffix} <script>"
    bad_tag = f"legacy\x0c-tag-{suffix}"

    # Simulate rows persisted before validation rejected XML-invalid text.
    async with get_async_session as session:
        await session.execute(
            update(Article)
            .where(Article.id == article["id"])
            .values(title=bad_title, content=bad_content)
        )
        await session.execute(
            update(Tag).where(Tag.name == tag_name).values(name=bad_tag)
        )
        await session.commit()

    response = await async_client.get(FEED_URL)
    assert response.status_code == 200, response.text
    for forbidden in (b"\x01", b"\x02", b"\x0b", b"\x0c", b"\x1f"):
        assert forbidden not in response.content

    channel = _channel(ET.fromstring(response.content))
    link = f"{settings.site_url}/articles/{article['id']}"
    item = next(
        item for item in channel.findall("item") if item.findtext("link") == link
    )
    assert item.findtext("title") == bad_title.replace("\x01", "").replace("\x0b", "")
    categories = [category.text for category in item.findall("category")]
    assert bad_tag.replace("\x0c", "") in categories
    description = item.findtext("description") or ""
    assert "\x02" not in description and "\x1f" not in description
    assert f"body {suffix}" in description
