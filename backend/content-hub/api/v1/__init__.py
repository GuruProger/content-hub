from fastapi import APIRouter

from core.config import settings

from .admin import router as admin_router
from .articles import router as articles_router
from .bookmarks import router as bookmarks_router
from .comment import router as comments_router
from .follows import router as follows_router
from .like_article import router as like_articles_router
from .like_comment import router as like_comments_router
from .notifications import router as notifications_router
from .tags import router as tags_router
from .users import router as users_router

router = APIRouter(
    prefix=settings.api.v1.prefix,
)
router.include_router(
    users_router,
    prefix=settings.api.v1.users,
)
router.include_router(
    articles_router,
    prefix=settings.api.v1.articles,
)
router.include_router(
    like_articles_router,
    prefix=settings.api.v1.like_articles,
)
router.include_router(
    comments_router,
    prefix=settings.api.v1.comments,
)

router.include_router(
    like_comments_router,
    prefix=settings.api.v1.like_comments,
)
router.include_router(
    tags_router,
    prefix=settings.api.v1.tags,
)
router.include_router(
    bookmarks_router,
    prefix=settings.api.v1.bookmarks,
)
router.include_router(
    admin_router,
    prefix=settings.api.v1.admin,
)
router.include_router(
    follows_router,
    prefix=settings.api.v1.follows,
)
router.include_router(
    notifications_router,
    prefix=settings.api.v1.notifications,
)
