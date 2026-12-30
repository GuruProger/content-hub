from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile, status
from fastapi.exceptions import RequestValidationError
from pydantic import EmailStr, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_config import (
    get_current_admin_user,
    get_current_auth_user,
    get_current_auth_user_for_delete,
    get_current_auth_user_optional,
)
from core.models import User, db_helper
from core.models.user import AccountStatus
from core.schemas.pagination import Page
from core.schemas.user import (
    UserPublicSchema,
    UserStatusResponseSchema,
    UserStatusUpdateSchema,
    UserUpdateSchema,
    WriterSummarySchema,
)
from core.schemas.validation import (
    BIO_MAX_LENGTH,
    EMAIL_MAX_LENGTH,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    USERNAME_MAX_LENGTH,
    USERNAME_MIN_LENGTH,
    contains_nul_byte,
)
from crud import follows as follows_crud
from crud import users as users_crud

router = APIRouter(tags=["Users"])


@router.get("/", response_model=Page[WriterSummarySchema])
async def list_writers_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    q: str | None = Query(
        default=None,
        max_length=200,
        description="Case-insensitive search in username and bio",
    ),
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User | None = Depends(get_current_auth_user_optional),
) -> Page[WriterSummarySchema]:
    """Return public active writers with published story counts."""
    if q is not None and contains_nul_byte(q):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Query parameter q must not contain NUL bytes",
        )
    search = q.strip() if q and q.strip() else None
    items, total = await users_crud.get_writers_page(
        session=session,
        limit=limit,
        offset=offset,
        search=search,
        viewer_id=current_user.id if current_user else None,
    )
    return Page[WriterSummarySchema](
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{user_id}", response_model=UserPublicSchema)
async def get_user_endpoint(
    user_id: int,
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    current_user: User | None = Depends(get_current_auth_user_optional),
) -> UserPublicSchema:
    user = await users_crud.get_user(
        session=session,
        user_id=user_id,
    )
    if user.status == AccountStatus.DELETED:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    counts = await follows_crud.get_follow_counts(
        session,
        [user.id],
        current_user.id if current_user else None,
    )
    count = counts[user.id]
    return users_crud.serialize_user(
        user,
        followers_count=count.followers_count,
        following_count=count.following_count,
        is_following=count.is_following,
    )


@router.patch("/{user_id}", response_model=UserPublicSchema)
async def update_user_endpoint(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    user_id: int,
    username: str | None = Form(
        None,
        min_length=USERNAME_MIN_LENGTH,
        max_length=USERNAME_MAX_LENGTH,
    ),
    email: EmailStr | None = Form(None, max_length=EMAIL_MAX_LENGTH),
    bio: str | None = Form(None, max_length=BIO_MAX_LENGTH),
    password: str | None = Form(
        None,
        min_length=PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
    ),
    avatar: UploadFile | None = None,
    current_password: str | None = Form(None),
    current_user: User = Depends(get_current_auth_user),
) -> UserPublicSchema:
    if current_user.id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No access.")
    user = await users_crud.get_user(session=session, user_id=user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No access for editing")
    try:
        user_update = UserUpdateSchema(
            username=username,
            email=email,
            bio=bio,
            password=password,
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors(include_input=False, include_url=False)) from exc

    updated_user = await users_crud.update_user(
        session=session,
        user_id=user_id,
        user_update=user_update,
        avatar=avatar,
        current_password=current_password,
    )
    return users_crud.serialize_user(updated_user, avatar_as_bool=True)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user_endpoint(
    user_id: int,
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    current_user: User = Depends(get_current_auth_user_for_delete),
) -> None:
    if current_user.id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No access.")
    await users_crud.delete_user(
        session=session,
        user_id=user_id,
    )
    return None


@router.patch("/{user_id}/status", response_model=UserStatusResponseSchema)
async def update_user_status_endpoint(
    user_id: int,
    status_update: UserStatusUpdateSchema,
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    current_user: User = Depends(get_current_admin_user),
) -> UserStatusResponseSchema:
    updated_user = await users_crud.update_user_status(
        session=session,
        user_id=user_id,
        new_status=AccountStatus(status_update.status),
        actor_id=current_user.id,
    )
    return UserStatusResponseSchema(
        id=updated_user.id,
        username=updated_user.username,
        status=updated_user.status,
    )
