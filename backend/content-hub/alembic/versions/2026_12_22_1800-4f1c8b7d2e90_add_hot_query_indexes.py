"""add hot query indexes

Revision ID: 4f1c8b7d2e90
Revises: 9b4e7c2a6d18
Create Date: 2026-12-22 18:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "4f1c8b7d2e90"
down_revision: Union[str, None] = "9b4e7c2a6d18"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


COMMENT_INDEXES = (
    "ix_comment_article_id_created_at",
    "ix_comment_user_id_created_at",
)
LIKE_ARTICLE_INDEXES = (
    "ix_like_article_article_id_created_at",
    "ix_like_article_user_id_created_at",
)
LIKE_COMMENT_INDEXES = (
    "ix_like_comment_comment_id_created_at",
    "ix_like_comment_user_id_created_at",
)
ARTICLE_PUBLISHED_INDEX = "ix_article_published_created_at"


def upgrade() -> None:
    """Create composite indexes backing the hot list/sort queries."""
    op.create_index(
        "ix_comment_article_id_created_at",
        "comment",
        ["article_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_comment_user_id_created_at",
        "comment",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_like_article_article_id_created_at",
        "like_article",
        ["article_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_like_article_user_id_created_at",
        "like_article",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_like_comment_comment_id_created_at",
        "like_comment",
        ["comment_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_like_comment_user_id_created_at",
        "like_comment",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        ARTICLE_PUBLISHED_INDEX,
        "article",
        ["is_published", "created_at"],
        unique=False,
        postgresql_where=sa.text("is_published"),
    )


def downgrade() -> None:
    """Drop the composite indexes added in this revision."""
    op.drop_index(ARTICLE_PUBLISHED_INDEX, table_name="article")
    for index_name in LIKE_COMMENT_INDEXES:
        op.drop_index(index_name, table_name="like_comment")
    for index_name in LIKE_ARTICLE_INDEXES:
        op.drop_index(index_name, table_name="like_article")
    for index_name in COMMENT_INDEXES:
        op.drop_index(index_name, table_name="comment")
