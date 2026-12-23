from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_config import get_current_auth_user
from core.models import User, db_helper
from core.schemas.article import ArticlePreviewSchema
from core.schemas.bookmark import BookmarkCreate, BookmarkOut
from core.schemas.pagination import Page
from crud import articles as articles_crud
from crud import bookmarks as bookmarks_crud
from crud.visibility import is_article_visible

router = APIRouter(tags=["Bookmarks"])


@router.get(
    "/",
    response_model=Page[ArticlePreviewSchema],
    response_model_exclude_none=True,
)
async def list_bookmarks_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user),
) -> Page[ArticlePreviewSchema]:
    """Return the authenticated user's saved stories, newest save first."""
    articles, total = await bookmarks_crud.list_bookmarked_articles(
        session=session,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )
    stats = await articles_crud.get_article_stats(
        session,
        [article.id for article in articles],
        viewer_id=current_user.id,
    )
    items = [
        articles_crud.build_article_preview(
            article,
            stats.get(article.id, articles_crud.ArticleStats()),
            include_content=False,
        )
        for article in articles
    ]
    return Page[ArticlePreviewSchema](
        items=items, total=total, limit=limit, offset=offset
    )


@router.post("/", response_model=BookmarkOut, status_code=status.HTTP_201_CREATED)
async def create_bookmark_endpoint(
    bookmark_in: BookmarkCreate,
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user),
):
    if current_user.id != bookmark_in.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access.",
        )
    if not await is_article_visible(session, bookmark_in.article_id, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        )
    existing = await bookmarks_crud.get_bookmark(
        session, bookmark_in.article_id, bookmark_in.user_id
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bookmark already exists",
        )
    return await bookmarks_crud.create_bookmark(
        session, bookmark_in.article_id, bookmark_in.user_id
    )


@router.delete("/{article_id:int}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_bookmark_endpoint(
    article_id: int,
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user),
):
    if not await is_article_visible(session, article_id, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bookmark not found",
        )
    await bookmarks_crud.delete_bookmark(session, article_id, current_user.id)
    return None
