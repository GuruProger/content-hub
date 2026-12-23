import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import format_datetime
from typing import Optional, Sequence

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.models import Article, db_helper
from core.schemas.validation import (
    TAG_MAX_LENGTH,
    contains_nul_byte,
    sanitize_xml_text,
)
from crud import articles as articles_crud

router = APIRouter(tags=["Feed"])

FEED_TITLE = "Content Hub"
FEED_DESCRIPTION = (
    "Independent journal of software craft — engineering, design, and the "
    "daily practice of shipping work that lasts."
)
FEED_LANGUAGE = "en"
FEED_DEFAULT_LIMIT = 20
FEED_MAX_LIMIT = 50
EXCERPT_MAX_LENGTH = 280
FEED_CACHE_CONTROL = "public, max-age=300"

ATOM_NAMESPACE = "http://www.w3.org/2005/Atom"
DC_NAMESPACE = "http://purl.org/dc/elements/1.1/"

ET.register_namespace("atom", ATOM_NAMESPACE)
ET.register_namespace("dc", DC_NAMESPACE)


def build_excerpt(content: str, max_length: int = EXCERPT_MAX_LENGTH) -> str:
    """Convert markdown-like article content into a single-line plain excerpt."""
    parts: list[str] = []
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("```"):
            continue
        while line[:1] in {"#", ">"}:
            line = line[1:].lstrip()
        if line:
            parts.append(line)
    text = " ".join(" ".join(parts).split())
    if len(text) <= max_length or max_length <= 1:
        return text[:max_length]
    return text[: max_length - 1].rstrip() + "…"


def format_rfc822(timestamp: datetime) -> str:
    """Format a naive UTC timestamp (or aware datetime) as an RFC 822 date."""
    if timestamp.tzinfo is None:
        aware = timestamp.replace(tzinfo=timezone.utc)
    else:
        aware = timestamp.astimezone(timezone.utc)
    return format_datetime(aware, usegmt=True)


def article_link(site_url: str, article_id: int) -> str:
    """Build the public frontend URL for an article."""
    return f"{site_url}/articles/{article_id}"


def render_rss(
    articles: Sequence[Article],
    *,
    site_url: str,
    self_url: str,
    last_build: datetime,
) -> bytes:
    """Serialize published articles as an RSS 2.0 document."""
    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = sanitize_xml_text(FEED_TITLE)
    ET.SubElement(channel, "link").text = sanitize_xml_text(site_url)
    ET.SubElement(channel, "description").text = sanitize_xml_text(
        FEED_DESCRIPTION
    )
    ET.SubElement(channel, "language").text = FEED_LANGUAGE
    ET.SubElement(channel, "lastBuildDate").text = format_rfc822(last_build)
    ET.SubElement(
        channel,
        f"{{{ATOM_NAMESPACE}}}link",
        {
            "href": sanitize_xml_text(self_url),
            "rel": "self",
            "type": "application/rss+xml",
        },
    )

    for article in articles:
        item = ET.SubElement(channel, "item")
        link = article_link(site_url, article.id)
        ET.SubElement(item, "title").text = sanitize_xml_text(article.title)
        ET.SubElement(item, "link").text = sanitize_xml_text(link)
        ET.SubElement(item, "guid", {"isPermaLink": "true"}).text = (
            sanitize_xml_text(link)
        )
        ET.SubElement(item, "pubDate").text = format_rfc822(article.created_at)
        ET.SubElement(item, f"{{{DC_NAMESPACE}}}creator").text = (
            sanitize_xml_text(article.author.username)
        )
        for tag_name in sorted(
            article_tag.tag.name for article_tag in article.article_tags
        ):
            ET.SubElement(item, "category").text = sanitize_xml_text(tag_name)
        ET.SubElement(item, "description").text = sanitize_xml_text(
            build_excerpt(article.content)
        )

    return ET.tostring(rss, encoding="utf-8", xml_declaration=True)


@router.get("/feed.xml", response_class=Response)
async def rss_feed_endpoint(
    request: Request,
    limit: int = Query(default=FEED_DEFAULT_LIMIT, ge=1, le=FEED_MAX_LIMIT),
    tag: Optional[str] = Query(default=None, max_length=TAG_MAX_LENGTH),
    user_id: Optional[int] = Query(default=None, ge=1),
    session: AsyncSession = Depends(db_helper.session_getter),
) -> Response:
    """Public RSS 2.0 feed of published articles, newest first."""
    if tag is not None and contains_nul_byte(tag):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Query parameter tag must not contain NUL bytes",
        )
    tag_name = tag.strip().lower() if tag else None
    articles, _ = await articles_crud.get_suggested_articles_page(
        session=session,
        tags=[tag_name] if tag_name else None,
        user_id=user_id,
        include_content=True,
        sort_by="created_at",
        order="desc",
        limit=limit,
        offset=0,
    )
    last_build = (
        articles[0].created_at if articles else datetime.now(timezone.utc)
    )
    body = render_rss(
        articles,
        site_url=settings.site_url,
        self_url=str(request.url),
        last_build=last_build,
    )
    return Response(
        content=body,
        media_type="application/rss+xml; charset=utf-8",
        headers={"Cache-Control": FEED_CACHE_CONTROL},
    )
