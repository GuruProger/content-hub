from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from core.schemas.common import AuthorBriefSchema
from core.schemas.validation import (
    ARTICLE_CONTENT_MAX_LENGTH,
    ARTICLE_CONTENT_MIN_LENGTH,
    ARTICLE_TITLE_MAX_LENGTH,
    ARTICLE_TITLE_MIN_LENGTH,
    TAG_MAX_LENGTH,
    validate_no_nul,
    validate_xml_text,
)


class ConfigMixin:
    """Common Pydantic configuration for all ORM-compatible schemas."""

    class Config:
        from_attributes = True


class TagBaseSchema(BaseModel, ConfigMixin):
    """Base model for Tag, containing common fields"""

    name: str = Field(..., max_length=TAG_MAX_LENGTH)


class TagReadSchema(TagBaseSchema):
    """Model for reading tag information"""

    id: int


class ArticleBaseSchema(BaseModel, ConfigMixin):
    """Base model for Article, containing common fields"""

    title: str = Field(
        ...,
        min_length=ARTICLE_TITLE_MIN_LENGTH,
        max_length=ARTICLE_TITLE_MAX_LENGTH,
    )
    content: str = Field(
        ...,
        min_length=ARTICLE_CONTENT_MIN_LENGTH,
        max_length=ARTICLE_CONTENT_MAX_LENGTH,
    )


def _reject_blank_text(value: str) -> str:
    """
    Reject values that are empty or whitespace-only.

    The value itself is returned unchanged: write payloads are never
    stripped, so a title like "  My title  " is stored verbatim while "   "
    fails validation with a 422.
    """
    if not value.strip():
        raise ValueError("Field must not be blank or whitespace-only")
    return value


class ArticleCreateSchema(ArticleBaseSchema):
    """Model for creating a new article"""

    user_id: int
    is_published: bool = False
    tags: List[str] = []

    @field_validator("title", "content")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        """Reject blank title/content or text invalid in XML."""
        _reject_blank_text(value)
        validate_no_nul(value, "Article text")
        return validate_xml_text(value, "Article text")


class ArticleUpdateSchema(BaseModel, ConfigMixin):
    """Model for updating article fields. All fields are optional."""

    title: Optional[str] = Field(
        None,
        min_length=ARTICLE_TITLE_MIN_LENGTH,
        max_length=ARTICLE_TITLE_MAX_LENGTH,
    )
    content: Optional[str] = Field(
        None,
        min_length=ARTICLE_CONTENT_MIN_LENGTH,
        max_length=ARTICLE_CONTENT_MAX_LENGTH,
    )
    is_published: Optional[bool] = None
    tags: Optional[List[str]] = None

    @field_validator("title", "content", "is_published", "tags", mode="before")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("Field cannot be null")
        return value

    @field_validator("title", "content")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        """Reject blank title/content or text invalid in XML."""
        _reject_blank_text(value)
        validate_no_nul(value, "Article text")
        return validate_xml_text(value, "Article text")


class ArticleReadSchema(ArticleBaseSchema):
    """Model for reading article information, includes additional fields"""

    id: int
    user_id: int
    author: AuthorBriefSchema
    created_at: datetime
    updated_at: datetime
    is_published: bool
    rating: float = 0.0
    like_count: int = 0
    comment_count: int = 0
    is_liked: bool = False
    is_saved: bool = False
    tags: List[TagReadSchema] = []
    cover: Optional[str] = None


class ArticlePreviewSchema(BaseModel, ConfigMixin):
    """Model for previewing article information (without content)"""

    id: int
    title: str
    user_id: int
    author: AuthorBriefSchema
    created_at: datetime
    updated_at: datetime
    is_published: bool
    rating: float
    like_count: int = 0
    comment_count: int = 0
    is_liked: bool = False
    is_saved: bool = False
    tags: List[TagReadSchema] = []
    cover: Optional[str] = None
    content: Optional[str] = None  # Просто Optional с None по умолчанию

    class Config(ConfigMixin.Config):
        # Это позволит исключать None значения из вывода
        exclude_none = True
