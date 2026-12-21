from typing import Annotated, Type

from fastapi import APIRouter, Depends, status, UploadFile, Form, HTTPException
from pydantic import EmailStr
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import Response

from core.models import User, db_helper
from core.models.user import AccountStatus
from core.schemas.user import (
    UserCreateSchema,
    UserPublicSchema,
    UserStatusResponseSchema,
    UserStatusUpdateSchema,
    UserUpdateSchema,
)
from core.schemas.validation import (
    BIO_MAX_LENGTH,
    EMAIL_MAX_LENGTH,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    USERNAME_MAX_LENGTH,
    USERNAME_MIN_LENGTH,
)
from crud import users as users_crud
from api.auth.auth_config import get_current_admin_user, get_current_auth_user

router = APIRouter(tags=["Users"])


@router.post("/", response_model=UserPublicSchema, status_code=status.HTTP_201_CREATED)
async def create_user_endpoint(
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    username: str = Form(
        ...,
        min_length=USERNAME_MIN_LENGTH,
        max_length=USERNAME_MAX_LENGTH,
    ),
    email: EmailStr = Form(..., max_length=EMAIL_MAX_LENGTH),
    bio: str | None = Form(None, max_length=BIO_MAX_LENGTH),
    password: str = Form(
        ...,
        min_length=PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
    ),
    avatar: UploadFile | None = None,
) -> UserPublicSchema:
    user = await users_crud.create_user(
        session=session,
        user_create=UserCreateSchema(
            username=username, email=email, bio=bio, password=password
        ),
        avatar=avatar,
    )
    return users_crud.serialize_user(user, avatar_as_bool=True)


@router.get("/{user_id}", response_model=UserPublicSchema)
async def get_user_endpoint(
    user_id: int,
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
) -> UserPublicSchema:
    user = await users_crud.get_user(
        session=session,
        user_id=user_id,
    )
    return users_crud.serialize_user(user)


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
    current_user: User = Depends(get_current_auth_user)
) -> UserPublicSchema:
    if current_user.id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access."
        )
    user = await users_crud.get_user(session=session, user_id=user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access for editing"
        )
    updated_user = await users_crud.update_user(
        session=session,
        user_id=user_id,
        user_update=UserUpdateSchema(
            username=username,
            email=email,
            bio=bio,
            password=password,
        ),
        avatar=avatar,
    )
    return users_crud.serialize_user(updated_user, avatar_as_bool=True)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user_endpoint(
    user_id: int,
    session: Annotated[AsyncSession, Depends(db_helper.session_getter)],
    current_user: User = Depends(get_current_auth_user)
) -> None:
    if current_user.id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access."
        )
    user = await users_crud.get_user(session=session, user_id=user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access for deleting"
        )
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