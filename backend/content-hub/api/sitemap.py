import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.models import db_helper
from crud import articles as articles_crud
from crud import users as users_crud

router = APIRouter(tags=["SEO"])

SITEMAP_PATH = "/sitemap.xml"
SITEMAP_CHUNK_PATH = "/sitemap/{chunk}.xml"
SITEMAP_NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"
SITEMAP_MAX_URLS = 50_000
SITEMAP_CACHE_CONTROL = "public, max-age=300"
ROBOTS_CACHE_CONTROL = "public, max-age=300"
SITEMAP_NOT_FOUND_DETAIL = "Sitemap not found"

STATIC_PATHS = ("/", "/writers", "/about")
ROBOTS_DISALLOW = (
    "/login",
    "/register",
    "/saved",
    "/articles/new",
    "/api/",
)

ET.register_namespace("", SITEMAP_NAMESPACE)


@dataclass(frozen=True)
class SitemapUrl:
    """One public URL entry rendered into a sitemap ``urlset``."""

    loc: str
    lastmod: str | None = None


def format_lastmod(timestamp: datetime) -> str:
    """Format a naive UTC timestamp as a W3C sitemap datetime."""
    if timestamp.tzinfo is None:
        aware = timestamp.replace(tzinfo=timezone.utc)
    else:
        aware = timestamp.astimezone(timezone.utc)
    return aware.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sitemap_chunk_path(chunk_number: int) -> str:
    """Return the public path of a numbered sitemap chunk."""
    return f"/sitemap/{chunk_number}.xml"


def build_sitemap_entries(
    *,
    site_url: str,
    article_entries: Sequence[tuple[int, datetime]],
    writer_ids: Sequence[int],
) -> list[SitemapUrl]:
    """Build the ordered list of public URLs for the sitemap."""
    entries = [SitemapUrl(f"{site_url}{path}") for path in STATIC_PATHS]
    entries.extend(
        SitemapUrl(
            f"{site_url}/articles/{article_id}",
            format_lastmod(updated_at),
        )
        for article_id, updated_at in article_entries
    )
    entries.extend(
        SitemapUrl(f"{site_url}/users/{writer_id}") for writer_id in writer_ids
    )
    return entries


def split_sitemap_chunks(
    entries: Sequence[SitemapUrl],
    *,
    max_urls: int | None = None,
) -> list[list[SitemapUrl]]:
    """Split entries into ordered chunks of at most ``max_urls`` URLs."""
    limit = SITEMAP_MAX_URLS if max_urls is None else max_urls
    if limit < 1:
        raise ValueError("max_urls must be positive")
    return [
        list(entries[start : start + limit]) for start in range(0, len(entries), limit)
    ]


def render_urlset(entries: Sequence[SitemapUrl]) -> bytes:
    """Serialize URL entries as a sitemap ``urlset`` document."""
    urlset = ET.Element(f"{{{SITEMAP_NAMESPACE}}}urlset")
    for entry in entries:
        url = ET.SubElement(urlset, f"{{{SITEMAP_NAMESPACE}}}url")
        ET.SubElement(url, f"{{{SITEMAP_NAMESPACE}}}loc").text = entry.loc
        if entry.lastmod is not None:
            ET.SubElement(url, f"{{{SITEMAP_NAMESPACE}}}lastmod").text = entry.lastmod
    return ET.tostring(urlset, encoding="utf-8", xml_declaration=True)


def render_sitemap_index(*, site_url: str, chunk_count: int) -> bytes:
    """Serialize a sitemap index pointing at the numbered chunk sitemaps."""
    index = ET.Element(f"{{{SITEMAP_NAMESPACE}}}sitemapindex")
    for chunk_number in range(1, chunk_count + 1):
        sitemap = ET.SubElement(index, f"{{{SITEMAP_NAMESPACE}}}sitemap")
        ET.SubElement(sitemap, f"{{{SITEMAP_NAMESPACE}}}loc").text = (
            f"{site_url}{sitemap_chunk_path(chunk_number)}"
        )
    return ET.tostring(index, encoding="utf-8", xml_declaration=True)


def render_sitemap(
    *,
    site_url: str,
    article_entries: Sequence[tuple[int, datetime]],
    writer_ids: Sequence[int],
) -> bytes:
    """Serialize all public frontend URLs as a single sitemap ``urlset``."""
    return render_urlset(
        build_sitemap_entries(
            site_url=site_url,
            article_entries=article_entries,
            writer_ids=writer_ids,
        )
    )


def render_robots(site_url: str) -> str:
    """Build a robots.txt that allows public content and hides private pages."""
    lines = ["User-agent: *", "Allow: /"]
    lines.extend(f"Disallow: {path}" for path in ROBOTS_DISALLOW)
    lines.extend(["", f"Sitemap: {site_url}{SITEMAP_PATH}", ""])
    return "\n".join(lines)


async def _load_sitemap_entries(session: AsyncSession) -> list[SitemapUrl]:
    article_entries = await articles_crud.get_published_article_sitemap_entries(session)
    writer_ids = await users_crud.get_active_user_ids(session)
    return build_sitemap_entries(
        site_url=settings.site_url,
        article_entries=article_entries,
        writer_ids=writer_ids,
    )


def _sitemap_response(body: bytes) -> Response:
    return Response(
        content=body,
        media_type="application/xml; charset=utf-8",
        headers={"Cache-Control": SITEMAP_CACHE_CONTROL},
    )


def _parse_chunk_number(chunk: str) -> int | None:
    if not (chunk.isascii() and chunk.isdigit()):
        return None
    chunk_number = int(chunk)
    if chunk_number < 1 or str(chunk_number) != chunk:
        return None
    return chunk_number


@router.get(SITEMAP_PATH, response_class=Response)
async def sitemap_endpoint(
    session: AsyncSession = Depends(db_helper.session_getter),
) -> Response:
    """Public sitemap or sitemap index once the URL count exceeds the limit."""
    entries = await _load_sitemap_entries(session)
    if len(entries) <= SITEMAP_MAX_URLS:
        body = render_urlset(entries)
    else:
        chunks = split_sitemap_chunks(entries)
        body = render_sitemap_index(
            site_url=settings.site_url,
            chunk_count=len(chunks),
        )
    return _sitemap_response(body)


@router.get(SITEMAP_CHUNK_PATH, response_class=Response)
async def sitemap_chunk_endpoint(
    chunk: str,
    session: AsyncSession = Depends(db_helper.session_getter),
) -> Response:
    """Public sitemap chunk of at most ``SITEMAP_MAX_URLS`` URLs."""
    chunk_number = _parse_chunk_number(chunk)
    if chunk_number is None:
        raise HTTPException(status_code=404, detail=SITEMAP_NOT_FOUND_DETAIL)
    entries = await _load_sitemap_entries(session)
    chunks = split_sitemap_chunks(entries) or [[]]
    if chunk_number > len(chunks):
        raise HTTPException(status_code=404, detail=SITEMAP_NOT_FOUND_DETAIL)
    return _sitemap_response(render_urlset(chunks[chunk_number - 1]))


@router.get("/robots.txt", response_class=Response)
async def robots_endpoint() -> Response:
    """Crawler rules pointing at the sitemap."""
    return Response(
        content=render_robots(settings.site_url),
        media_type="text/plain; charset=utf-8",
        headers={"Cache-Control": ROBOTS_CACHE_CONTROL},
    )
