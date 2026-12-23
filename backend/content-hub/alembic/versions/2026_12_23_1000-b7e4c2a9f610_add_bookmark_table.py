"""add bookmark table

Revision ID: b7e4c2a9f610
Revises: 4f1c8b7d2e90
Create Date: 2026-12-23 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b7e4c2a9f610"
down_revision: Union[str, None] = "4f1c8b7d2e90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the bookmark table backing saved articles."""
    op.create_table(
        "bookmark",
        sa.Column("article_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("timezone('UTC', now())"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["article_id"],
            ["article.id"],
            name=op.f("fk_bookmark_article_id_article"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user.id"],
            name=op.f("fk_bookmark_user_id_user"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("article_id", "user_id", name=op.f("pk_bookmark")),
    )
    op.create_index(
        "ix_bookmark_user_id_created_at",
        "bookmark",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_bookmark_article_id",
        "bookmark",
        ["article_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop the bookmark table and its indexes."""
    op.drop_index("ix_bookmark_article_id", table_name="bookmark")
    op.drop_index("ix_bookmark_user_id_created_at", table_name="bookmark")
    op.drop_table("bookmark")
