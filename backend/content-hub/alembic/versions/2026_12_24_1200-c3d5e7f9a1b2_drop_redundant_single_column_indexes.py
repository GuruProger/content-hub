"""drop redundant single-column indexes

Revision ID: c3d5e7f9a1b2
Revises: b7e4c2a9f610
Create Date: 2026-12-24 12:00:00.000000

The single-column indexes on foreign-key columns are redundant: the
composite indexes added in revision ``4f1c8b7d2e90`` (and the composite
primary keys on like/bookmark tables) already cover those lookups.
"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3d5e7f9a1b2"
down_revision: Union[str, None] = "b7e4c2a9f610"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

REDUNDANT_INDEXES = (
    ("ix_comment_article_id", "comment", ["article_id"]),
    ("ix_comment_user_id", "comment", ["user_id"]),
    ("ix_like_article_user_id", "like_article", ["user_id"]),
    ("ix_like_comment_user_id", "like_comment", ["user_id"]),
    ("ix_bookmark_article_id", "bookmark", ["article_id"]),
)


def upgrade() -> None:
    """Drop single-column foreign-key indexes covered by composites."""
    for index_name, table_name, _ in REDUNDANT_INDEXES:
        op.drop_index(index_name, table_name=table_name)


def downgrade() -> None:
    """Recreate the single-column foreign-key indexes."""
    for index_name, table_name, columns in REDUNDANT_INDEXES:
        op.create_index(index_name, table_name, columns, unique=False)
