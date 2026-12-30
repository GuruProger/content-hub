from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_config import get_current_admin_user
from core.models import User, db_helper
from core.models.user import AccountStatus
from core.schemas.pagination import Page
from core.schemas.user import AdminUserSchema
from core.schemas.validation import contains_nul_byte
from crud import users as users_crud

router = APIRouter(tags=["Admin"])

AdminStatusFilter = Literal["active", "banned", "deleted"]


@router.get("/users/", response_model=Page[AdminUserSchema])
async def list_admin_users_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    q: str | None = Query(
        default=None,
        max_length=200,
        description="Case-insensitive search in username and email",
    ),
    status_filter: AdminStatusFilter | None = Query(default=None, alias="status"),
    session: AsyncSession = Depends(db_helper.session_getter),
    _current_user: User = Depends(get_current_admin_user),
) -> Page[AdminUserSchema]:
    """Return accounts for administrator moderation."""
    if q is not None and contains_nul_byte(q):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Query parameter q must not contain NUL bytes",
        )
    search = q.strip() if q and q.strip() else None
    status_enum = AccountStatus(status_filter) if status_filter is not None else None
    items, total = await users_crud.get_admin_users_page(
        session=session,
        limit=limit,
        offset=offset,
        search=search,
        status=status_enum,
    )
    return Page[AdminUserSchema](
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )
