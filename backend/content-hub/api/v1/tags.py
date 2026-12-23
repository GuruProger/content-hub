from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import db_helper
from core.schemas.pagination import Page
from core.schemas.tag import TagSummarySchema
from crud import tags as tags_crud

router = APIRouter(tags=["Tags"])


@router.get("/", response_model=Page[TagSummarySchema])
async def list_tags_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    session: AsyncSession = Depends(db_helper.session_getter),
) -> Page[TagSummarySchema]:
    """Return tags on published articles sorted by article count then name."""
    items, total = await tags_crud.get_tags_page(
        session=session,
        limit=limit,
        offset=offset,
    )
    return Page[TagSummarySchema](
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )
