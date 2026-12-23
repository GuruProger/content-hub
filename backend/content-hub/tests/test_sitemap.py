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


def _url_entries(response) -> dict[str, str | None]:
    root = ET.fromstring(response.content)
    assert root.tag == f"{SITEMAP_NS}urlset"
    entries: dict[str, str | None] = {}
    for url in root.findall(f"{SITEMAP_NS}url"):
        loc = url.findtext(f"{SITEMAP_NS}loc")
        assert loc is not None
        assert loc not in entries
        entries[loc] = url.findtext(f"{SITEMAP_NS}lastmod")
    return entries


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
