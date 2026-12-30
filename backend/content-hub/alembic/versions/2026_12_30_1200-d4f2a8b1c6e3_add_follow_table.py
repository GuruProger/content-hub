"""add follow table

Revision ID: d4f2a8b1c6e3
Revises: 8a2c4e6f9b10
Create Date: 2026-12-30 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4f2a8b1c6e3"
down_revision: Union[str, None] = "8a2c4e6f9b10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FOLLOW_INDEXES = (
    "ix_follow_follower_id_created_at",
    "ix_follow_following_id_created_at",
)


def upgrade() -> None:
    """Create the directed follow table."""
    op.create_table(
        "follow",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("follower_id", sa.Integer(), nullable=False),
        sa.Column("following_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("timezone('UTC', now())"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "follower_id <> following_id",
            name="ck_follow_not_self",
        ),
        sa.ForeignKeyConstraint(
            ["follower_id"],
            ["user.id"],
            name=op.f("fk_follow_follower_id_user"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["following_id"],
            ["user.id"],
            name=op.f("fk_follow_following_id_user"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_follow")),
        sa.UniqueConstraint(
            "follower_id",
            "following_id",
            name="uq_follow_follower_following",
        ),
    )
    for index_name in FOLLOW_INDEXES:
        columns = (
            ["follower_id", "created_at"]
            if index_name.startswith("ix_follow_follower_id")
            else ["following_id", "created_at"]
        )
        op.create_index(index_name, "follow", columns, unique=False)


def downgrade() -> None:
    """Drop the follow table and its indexes."""
    for index_name in reversed(FOLLOW_INDEXES):
        op.drop_index(index_name, table_name="follow")
    op.drop_table("follow")
