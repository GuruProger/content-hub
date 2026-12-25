import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import update

from api.auth.auth_utils import decode_jwt
from core.config import settings
from core.models import User
from core.models.user import AccountStatus

SITEMAP_URL = "/sitemap.xml"
ROBOTS_URL = "/robots.txt"
SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


async def _register(async_client, prefix: str) -> tuple[int, str]:
    suffix = uuid4().hex[:10]
    username = f"{prefix}_{suffix}"
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": "SitemapPass123!",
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
    is_published: bool = True,
) -> dict:
    response = await async_client.post(
        "/api/v1/articles/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": title,
            "content": f"Body for {title}.",
            "user_id": user_id,
            "is_published": is_published,
            "tags": [],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _ordered_url_entries(response) -> list[tuple[str, str | None]]:
    root = ET.fromstring(response.content)
    assert root.tag == f"{SITEMAP_NS}urlset"
    entries: list[tuple[str, str | None]] = []
    for url in root.findall(f"{SITEMAP_NS}url"):
        loc = url.findtext(f"{SITEMAP_NS}loc")
        assert loc is not None
        entries.append((loc, url.findtext(f"{SITEMAP_NS}lastmod")))
    return entries


def _url_entries(response) -> dict[str, str | None]:
    entries = _ordered_url_entries(response)
    locs = [loc for loc, _ in entries]
    assert len(locs) == len(set(locs))
    return dict(entries)


def _expected_lastmod(article: dict) -> str:
    updated_at = datetime.fromisoformat(article["updated_at"]).replace(
        tzinfo=timezone.utc
    )
    return updated_at.replace(microsecond=0).isoformat().replace("+00:00", "Z")


@pytest.mark.asyncio
async def test_sitemap_lists_static_pages_published_articles_and_active_writers(
    async_client, get_async_session
):
    owner_id, owner_token = await _register(async_client, "sitemapown")
    deleted_id, deleted_token = await _register(async_client, "sitemapdel")
    banned_id, _ = await _register(async_client, "sitemapban")

    published = await _create_article(
        async_client, owner_id, owner_token, title="Sitemap published"
    )
    draft = await _create_article(
        async_client,
        owner_id,
        owner_token,
        title="Sitemap draft",
        is_published=False,
    )

    deleted = await async_client.delete(
        f"/api/v1/users/{deleted_id}",
        headers={"Authorization": f"Bearer {deleted_token}"},
    )
    assert deleted.status_code == 204, deleted.text

    async with get_async_session as session:
        await session.execute(
            update(User)
            .where(User.id == banned_id)
            .values(status=AccountStatus.BANNED)
        )
        await session.commit()

    response = await async_client.get(SITEMAP_URL)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/xml")
    assert response.headers["cache-control"] == "public, max-age=300"

    entries = _url_entries(response)
    site_url = settings.site_url
    for static_path in ("/", "/writers", "/about"):
        assert f"{site_url}{static_path}" in entries

    article_loc = f"{site_url}/articles/{published['id']}"
    assert article_loc in entries
    assert f"{site_url}/articles/{draft['id']}" not in entries
    lastmod = entries[article_loc]
    assert lastmod is not None
    assert lastmod.endswith("Z")
    parsed = datetime.fromisoformat(lastmod.replace("Z", "+00:00"))
    updated_at = datetime.fromisoformat(published["updated_at"]).replace(
        tzinfo=timezone.utc
    )
    assert abs((parsed - updated_at).total_seconds()) < 1

    assert f"{site_url}/users/{owner_id}" in entries
    assert f"{site_url}/users/{deleted_id}" not in entries
    assert f"{site_url}/users/{banned_id}" not in entries
    assert f"{site_url}/articles/new" not in entries
    assert f"{site_url}/login" not in entries
    assert f"{site_url}/saved" not in entries


@pytest.mark.asyncio
async def test_sitemap_index_chunks_when_url_limit_exceeded(
    async_client, monkeypatch
):
    monkeypatch.setattr("api.sitemap.SITEMAP_MAX_URLS", 4)
    owner_id, owner_token = await _register(async_client, "sitemapidx")
    articles = []
    for index in range(3):
        articles.append(
            await _create_article(
                async_client,
                owner_id,
                owner_token,
                title=f"Sitemap chunk {index}",
            )
        )

    site_url = settings.site_url
    article_locs = [
        f"{site_url}/articles/{article['id']}" for article in reversed(articles)
    ]
    expected_locs = [
        f"{site_url}/",
        f"{site_url}/writers",
        f"{site_url}/about",
        *article_locs,
        f"{site_url}/users/{owner_id}",
    ]

    response = await async_client.get(SITEMAP_URL)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/xml")
    assert response.headers["cache-control"] == "public, max-age=300"

    root = ET.fromstring(response.content)
    assert root.tag == f"{SITEMAP_NS}sitemapindex"
    index_locs = [
        sitemap.findtext(f"{SITEMAP_NS}loc")
        for sitemap in root.findall(f"{SITEMAP_NS}sitemap")
    ]
    assert index_locs == [
        f"{site_url}/sitemap/1.xml",
        f"{site_url}/sitemap/2.xml",
    ]

    chunks: list[list[tuple[str, str | None]]] = []
    for chunk_number in (1, 2):
        chunk_response = await async_client.get(f"/sitemap/{chunk_number}.xml")
        assert chunk_response.status_code == 200, chunk_response.text
        assert chunk_response.headers["content-type"].startswith("application/xml")
        assert chunk_response.headers["cache-control"] == "public, max-age=300"
        chunk_entries = _ordered_url_entries(chunk_response)
        assert len(chunk_entries) <= 4
        chunks.append(chunk_entries)

    assert [len(chunk) for chunk in chunks] == [4, 3]
    combined = [entry for chunk in chunks for entry in chunk]
    combined_locs = [loc for loc, _ in combined]
    assert combined_locs == expected_locs
    assert len(set(combined_locs)) == len(combined_locs)

    lastmods = dict(combined)
    for article, article_loc in zip(reversed(articles), article_locs, strict=True):
        assert lastmods[article_loc] == _expected_lastmod(article)
    for non_article_loc in (
        f"{site_url}/",
        f"{site_url}/writers",
        f"{site_url}/about",
        f"{site_url}/users/{owner_id}",
    ):
        assert lastmods[non_article_loc] is None


@pytest.mark.asyncio
async def test_sitemap_chunk_rejects_invalid_ids_and_methods(
    async_client, monkeypatch
):
    monkeypatch.setattr("api.sitemap.SITEMAP_MAX_URLS", 4)
    owner_id, owner_token = await _register(async_client, "sitemapbad")
    for index in range(2):
        await _create_article(
            async_client,
            owner_id,
            owner_token,
            title=f"Sitemap invalid {index}",
        )

    for path in (
        "/sitemap/0.xml",
        "/sitemap/3.xml",
        "/sitemap/99.xml",
        "/sitemap/abc.xml",
        "/sitemap/-1.xml",
        "/sitemap/01.xml",
    ):
        response = await async_client.get(path)
        assert response.status_code == 404, (path, response.text)

    post_response = await async_client.post("/sitemap/1.xml")
    assert post_response.status_code == 405, post_response.text


@pytest.mark.asyncio
async def test_sitemap_single_mode_serves_chunk_one_and_rejects_others(
    async_client, monkeypatch
):
    owner_id, owner_token = await _register(async_client, "sitemapsing")
    await _create_article(
        async_client,
        owner_id,
        owner_token,
        title="Sitemap single mode",
    )
    # Static pages (3) + one article + one active writer = 5 URLs.
    monkeypatch.setattr("api.sitemap.SITEMAP_MAX_URLS", 5)

    full_response = await async_client.get(SITEMAP_URL)
    assert full_response.status_code == 200, full_response.text
    assert full_response.headers["content-type"].startswith("application/xml")
    full_root = ET.fromstring(full_response.content)
    assert full_root.tag == f"{SITEMAP_NS}urlset"
    assert len(full_root.findall(f"{SITEMAP_NS}url")) == 5

    chunk_response = await async_client.get("/sitemap/1.xml")
    assert chunk_response.status_code == 200, chunk_response.text
    assert chunk_response.headers["content-type"].startswith("application/xml")
    assert chunk_response.headers["cache-control"] == "public, max-age=300"
    assert chunk_response.content == full_response.content

    missing_response = await async_client.get("/sitemap/2.xml")
    assert missing_response.status_code == 404, missing_response.text


@pytest.mark.asyncio
async def test_robots_txt_points_to_sitemap_and_blocks_private_paths(async_client):
    response = await async_client.get(ROBOTS_URL)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/plain")
    assert response.headers["cache-control"] == "public, max-age=300"

    lines = response.text.strip().splitlines()
    assert lines[0] == "User-agent: *"
    assert "Allow: /" in lines
    for path in ("/login", "/register", "/saved", "/articles/new", "/api/"):
        assert f"Disallow: {path}" in lines
    assert f"Sitemap: {settings.site_url}{SITEMAP_URL}" in lines

    post_resp = await async_client.post(ROBOTS_URL)
    assert post_resp.status_code == 405, post_resp.text
    post_sitemap = await async_client.post(SITEMAP_URL)
    assert post_sitemap.status_code == 405, post_sitemap.text
