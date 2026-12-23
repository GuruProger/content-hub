import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Sequence

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.models import db_helper
from crud import articles as articles_crud
from crud import users as users_crud

router = APIRouter(tags=["SEO"])

SITEMAP_PATH = "/sitemap.xml"
SITEMAP_NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"
SITEMAP_CACHE_CONTROL = "public, max-age=300"
ROBOTS_CACHE_CONTROL = "public, max-age=300"

STATIC_PATHS = ("/", "/writers", "/about")
ROBOTS_DISALLOW = (
    "/login",
    "/register",
    "/saved",
    "/articles/new",
    "/api/",
)

ET.register_namespace("", SITEMAP_NAMESPACE)


def format_lastmod(timestamp: datetime) -> str:
    """Format a naive UTC timestamp as a W3C sitemap datetime."""
    if timestamp.tzinfo is None:
        aware = timestamp.replace(tzinfo=timezone.utc)
    else:
        aware = timestamp.astimezone(timezone.utc)
    return aware.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def render_sitemap(
    *,
    site_url: str,
    article_entries: Sequence[tuple[int, datetime]],
    writer_ids: Sequence[int],
) -> bytes:
    """Serialize public frontend URLs as a sitemap ``urlset`` document."""
    urlset = ET.Element(f"{{{SITEMAP_NAMESPACE}}}urlset")
    for path in STATIC_PATHS:
        url = ET.SubElement(urlset, f"{{{SITEMAP_NAMESPACE}}}url")
        ET.SubElement(url, f"{{{SITEMAP_NAMESPACE}}}loc").text = f"{site_url}{path}"
    for article_id, updated_at in article_entries:
        url = ET.SubElement(urlset, f"{{{SITEMAP_NAMESPACE}}}url")
        ET.SubElement(url, f"{{{SITEMAP_NAMESPACE}}}loc").text = (
            f"{site_url}/articles/{article_id}"
        )
        ET.SubElement(url, f"{{{SITEMAP_NAMESPACE}}}lastmod").text = format_lastmod(
            updated_at
        )
    for writer_id in writer_ids:
        url = ET.SubElement(urlset, f"{{{SITEMAP_NAMESPACE}}}url")
        ET.SubElement(url, f"{{{SITEMAP_NAMESPACE}}}loc").text = (
            f"{site_url}/users/{writer_id}"
        )
    return ET.tostring(urlset, encoding="utf-8", xml_declaration=True)


def render_robots(site_url: str) -> str:
    """Build a robots.txt that allows public content and hides private pages."""
    lines = ["User-agent: *", "Allow: /"]
    lines.extend(f"Disallow: {path}" for path in ROBOTS_DISALLOW)
    lines.extend(["", f"Sitemap: {site_url}{SITEMAP_PATH}", ""])
    return "\n".join(lines)


@router.get("/sitemap.xml", response_class=Response)
async def sitemap_endpoint(
    session: AsyncSession = Depends(db_helper.session_getter),
) -> Response:
    """Public sitemap of static pages, published stories, and active writers."""
    article_entries = await articles_crud.get_published_article_sitemap_entries(session)
    writer_ids = await users_crud.get_active_user_ids(session)
    body = render_sitemap(
        site_url=settings.site_url,
        article_entries=article_entries,
        writer_ids=writer_ids,
    )
    return Response(
        content=body,
        media_type="application/xml; charset=utf-8",
        headers={"Cache-Control": SITEMAP_CACHE_CONTROL},
    )


@router.get("/robots.txt", response_class=Response)
async def robots_endpoint() -> Response:
    """Crawler rules pointing at the sitemap."""
    return Response(
        content=render_robots(settings.site_url),
        media_type="text/plain; charset=utf-8",
        headers={"Cache-Control": ROBOTS_CACHE_CONTROL},
    )
