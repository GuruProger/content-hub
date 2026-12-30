"""add comment parent id

Revision ID: f3c5d7a9b1e2
Revises: e7a1c3d5f9b2
Create Date: 2026-12-30 14:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f3c5d7a9b1e2"
down_revision: Union[str, None] = "e7a1c3d5f9b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COMMENT_REPLY_INDEX = "ix_comment_parent_id_created_at"


def upgrade() -> None:
    """Add self-referencing parent_id to comments for one-level replies."""
    op.add_column("comment", sa.Column("parent_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_comment_parent_id_comment",
        "comment",
        "comment",
        ["parent_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(
        COMMENT_REPLY_INDEX,
        "comment",
        ["parent_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    """Remove the comment reply column, foreign key and index."""
    op.drop_index(COMMENT_REPLY_INDEX, table_name="comment")
    op.drop_constraint("fk_comment_parent_id_comment", "comment", type_="foreignkey")
    op.drop_column("comment", "parent_id")
