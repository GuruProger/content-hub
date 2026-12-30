from datetime import date, datetime, timedelta
from typing import Annotated, List, Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_config import (
    get_current_auth_user,
    get_current_auth_user_optional,
)
from core.config import settings
from core.models import User, db_helper
from core.schemas.article import (
    ArticleCreateSchema,
    ArticlePreviewSchema,
    ArticleReadSchema,
    ArticleUpdateSchema,
)
from core.schemas.pagination import Page
from core.schemas.validation import TAG_MAX_LENGTH, contains_nul_byte
from crud import articles as articles_crud
from crud.visibility import is_article_visible_to
from utils.article_utils import process_cover

router = APIRouter(tags=["Articles"])

ArticleSortBy = Literal["created_at", "updated_at", "rating", "like_count"]
SortOrder = Literal["asc", "desc"]


@router.post("/", response_model=ArticleReadSchema, status_code=status.HTTP_201_CREATED)
async def create_article_endpoint(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    article_create: ArticleCreateSchema,
    current_user: User = Depends(get_current_auth_user),
) -> ArticleReadSchema:
    if current_user.id != article_create.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access.",
        )
    article = await articles_crud.create_article(
        session=session,
        article_create=article_create,
    )
    stats = await articles_crud.get_article_stats(session, [article.id], viewer_id=current_user.id)
    return articles_crud.build_article_read(
        article, stats.get(article.id, articles_crud.ArticleStats())
    )


@router.get(
    "/suggested/",
    response_model=Page[ArticlePreviewSchema],
    response_model_exclude_none=True,
)
async def get_suggested_articles_endpoint(
    limit: int = Query(description="Maximum number of articles", default=20, ge=1, le=100),
    offset: int = Query(description="Pagination offset", default=0, ge=0, le=1_000_000),
    sort_by: ArticleSortBy = Query(description="Sort field", default="created_at"),
    order: SortOrder = Query(description="Sort order", default="desc"),
    tags: List[str] = Query(default=None, description="Filter by tag names"),
    q: Optional[str] = Query(
        default=None,
        max_length=200,
        description="Case-insensitive search in article title and content",
    ),
    start_date: Optional[str] = Query(
        default=None,
        description="Filter articles created after this date (format: yyyy-mm-dd)",
        example=(date.today() - timedelta(days=365)).isoformat(),
    ),
    end_date: Optional[str] = Query(
        default=None,
        description=("Filter articles created on or before this date (format: yyyy-mm-dd)"),
        example=date.today().isoformat(),
    ),
    user_id: Optional[int] = Query(
        default=None,
        description="Filter articles by user_id",
    ),
    include_content: bool = Query(
        default=False,
        description="Include article content in response",
    ),
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User | None = Depends(get_current_auth_user_optional),
):
    """Get a page of published articles with optional filters."""
    if q is not None and contains_nul_byte(q):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Query parameter q must not contain NUL bytes",
        )
    normalized_tags: list[str] | None = None
    if tags:
        if len(tags) > settings.article.max_tags:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Query parameter tags accepts at most {settings.article.max_tags} values"
                ),
            )
        normalized_tags = []
        for raw_tag in tags:
            if contains_nul_byte(raw_tag):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Query parameter tags must not contain NUL bytes",
                )
            tag_name = raw_tag.strip()
            if not tag_name:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Query parameter tags must not contain empty values",
                )
            if len(tag_name) > TAG_MAX_LENGTH:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        f"Query parameter tags values must be at most {TAG_MAX_LENGTH} characters"
                    ),
                )
            if tag_name not in normalized_tags:
                normalized_tags.append(tag_name)

    parsed_start_date = None
    parsed_end_date = None

    if start_date:
        try:
            parsed_start_date = datetime.strptime(start_date, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid start_date format. Use yyyy-mm-dd (e.g., 2022-02-22)",
            )

    if end_date:
        try:
            parsed_end_date = datetime.strptime(end_date, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid end_date format. Use yyyy-mm-dd (e.g., 2022-02-22)",
            )
        if parsed_end_date.date() == date.max:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=("end_date is out of range; the latest supported date is 9999-12-30"),
            )

    search = q.strip() if q and q.strip() else None
    articles, total = await articles_crud.get_suggested_articles_page(
        session=session,
        tags=normalized_tags,
        search=search,
        start_date=parsed_start_date,
        end_date=parsed_end_date,
        user_id=user_id,
        include_content=include_content,
        sort_by=sort_by,
        order=order,
        limit=limit,
        offset=offset,
    )
    stats = await articles_crud.get_article_stats(
        session,
        [article.id for article in articles],
        viewer_id=current_user.id if current_user else None,
    )
    items = [
        articles_crud.build_article_preview(
            article,
            stats.get(article.id, articles_crud.ArticleStats()),
            include_content=include_content,
        )
        for article in articles
    ]
    return Page[ArticlePreviewSchema](items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/following/",
    response_model=Page[ArticlePreviewSchema],
    response_model_exclude_none=True,
)
async def get_following_articles_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    sort_by: ArticleSortBy = Query(default="created_at"),
    order: SortOrder = Query(default="desc"),
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user),
) -> Page[ArticlePreviewSchema]:
    """Return a page of published stories from authors the user follows."""
    articles, total = await articles_crud.get_following_articles_page(
        session=session,
        follower_id=current_user.id,
        sort_by=sort_by,
        order=order,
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
    return Page[ArticlePreviewSchema](items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/user/{user_id}",
    response_model=Page[ArticlePreviewSchema],
    response_model_exclude_none=True,
)
async def get_user_articles_endpoint(
    user_id: int,
    published: Optional[bool] = Query(
        default=None,
        description="Filter by publication status (owner only for drafts)",
    ),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    sort_by: ArticleSortBy = Query(default="created_at"),
    order: SortOrder = Query(default="desc"),
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User | None = Depends(get_current_auth_user_optional),
):
    is_owner = current_user is not None and current_user.id == user_id
    if not is_owner:
        if published is False:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No access.",
            )
        published_filter = True
    else:
        published_filter = published

    articles, total = await articles_crud.get_user_articles_page(
        session=session,
        user_id=user_id,
        published_filter=published_filter,
        sort_by=sort_by,
        order=order,
        limit=limit,
        offset=offset,
    )
    stats = await articles_crud.get_article_stats(
        session,
        [article.id for article in articles],
        viewer_id=current_user.id if current_user else None,
    )
    items = [
        articles_crud.build_article_preview(
            article,
            stats.get(article.id, articles_crud.ArticleStats()),
            include_content=False,
        )
        for article in articles
    ]
    return Page[ArticlePreviewSchema](items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/{article_id:int}/related",
    response_model=Page[ArticlePreviewSchema],
    response_model_exclude_none=True,
)
async def get_related_articles_endpoint(
    article_id: int,
    limit: int = Query(default=4, ge=1, le=10),
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User | None = Depends(get_current_auth_user_optional),
) -> Page[ArticlePreviewSchema]:
    """Return published stories sharing tags with the given article."""
    article = await articles_crud.get_article(
        session=session,
        article_id=article_id,
    )
    viewer_id = current_user.id if current_user else None
    if not is_article_visible_to(article, viewer_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        )
    tag_ids = [article_tag.tag_id for article_tag in article.article_tags]
    articles, total = await articles_crud.get_related_articles(
        session=session,
        article_id=article.id,
        tag_ids=tag_ids,
        limit=limit,
    )
    stats = await articles_crud.get_article_stats(
        session,
        [related_article.id for related_article in articles],
        viewer_id=current_user.id if current_user else None,
    )
    items = [
        articles_crud.build_article_preview(
            related_article,
            stats.get(related_article.id, articles_crud.ArticleStats()),
            include_content=False,
        )
        for related_article in articles
    ]
    return Page[ArticlePreviewSchema](items=items, total=total, limit=limit, offset=0)


@router.get("/{article_id:int}", response_model=ArticleReadSchema)
async def get_article_endpoint(
    article_id: int,
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    current_user: User | None = Depends(get_current_auth_user_optional),
) -> ArticleReadSchema:
    article = await articles_crud.get_article(
        session=session,
        article_id=article_id,
    )
    viewer_id = current_user.id if current_user else None
    if not is_article_visible_to(article, viewer_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        )
    stats = await articles_crud.get_article_stats(
        session,
        [article.id],
        viewer_id=current_user.id if current_user else None,
    )
    return articles_crud.build_article_read(
        article, stats.get(article.id, articles_crud.ArticleStats())
    )


@router.patch("/{article_id:int}", response_model=ArticleReadSchema)
async def update_article_endpoint(
    article_id: int,
    article_update: ArticleUpdateSchema,
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    current_user: User = Depends(get_current_auth_user),
) -> ArticleReadSchema:
    article1 = await articles_crud.get_article(session, article_id)
    if not is_article_visible_to(article1, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        )
    if article1.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access.",
        )

    article = await articles_crud.update_article(
        session=session,
        article_id=article_id,
        article_update=article_update,
    )
    stats = await articles_crud.get_article_stats(session, [article.id], viewer_id=current_user.id)
    return articles_crud.build_article_read(
        article, stats.get(article.id, articles_crud.ArticleStats())
    )


@router.delete("/{article_id:int}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_article_endpoint(
    article_id: int,
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    current_user: User = Depends(get_current_auth_user),
) -> None:
    article1 = await articles_crud.get_article(session, article_id)
    if not is_article_visible_to(article1, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        )
    if article1.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access.",
        )

    await articles_crud.delete_article(
        session=session,
        article_id=article_id,
    )


@router.put("/{article_id:int}/cover", response_model=ArticleReadSchema)
async def upload_article_cover_endpoint(
    article_id: int,
    cover: UploadFile = File(...),
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)] = None,
    current_user: User = Depends(get_current_auth_user),
) -> ArticleReadSchema:
    article = await articles_crud.get_article(session=session, article_id=article_id)
    if not is_article_visible_to(article, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        )
    if article.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access.",
        )
    processed = await process_cover(cover)
    if processed is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"loc": "cover", "msg": "File must be an image"},
        )
    updated = await articles_crud.set_article_cover(
        session=session,
        article_id=article_id,
        cover=processed,
    )
    stats = await articles_crud.get_article_stats(session, [updated.id], viewer_id=current_user.id)
    return articles_crud.build_article_read(
        updated, stats.get(updated.id, articles_crud.ArticleStats())
    )


@router.delete("/{article_id:int}/cover", response_model=ArticleReadSchema)
async def delete_article_cover_endpoint(
    article_id: int,
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)] = None,
    current_user: User = Depends(get_current_auth_user),
) -> ArticleReadSchema:
    article = await articles_crud.get_article(session=session, article_id=article_id)
    if not is_article_visible_to(article, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        )
    if article.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access.",
        )
    updated = await articles_crud.set_article_cover(
        session=session,
        article_id=article_id,
        cover=None,
    )
    stats = await articles_crud.get_article_stats(session, [updated.id], viewer_id=current_user.id)
    return articles_crud.build_article_read(
        updated, stats.get(updated.id, articles_crud.ArticleStats())
    )
