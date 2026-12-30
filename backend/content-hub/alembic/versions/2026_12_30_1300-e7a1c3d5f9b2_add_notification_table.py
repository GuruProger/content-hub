"""add notification table

Revision ID: e7a1c3d5f9b2
Revises: d4f2a8b1c6e3
Create Date: 2026-12-30 13:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e7a1c3d5f9b2"
down_revision: Union[str, None] = "d4f2a8b1c6e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NOTIFICATION_TYPE_VALUES = (
    "comment",
    "reply",
    "like_article",
    "like_comment",
    "follow",
)
NOTIFICATION_INDEXES = (
    "ix_notification_user_id_created_at",
    "ix_notification_user_id_read_at",
)


def upgrade() -> None:
    """Create the notification table and its enum type."""
    notification_type = postgresql.ENUM(
        *NOTIFICATION_TYPE_VALUES,
        name="notification_type",
        create_type=False,
    )
    notification_type.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "notification",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=False),
        sa.Column(
            "type",
            postgresql.ENUM(
                *NOTIFICATION_TYPE_VALUES,
                name="notification_type",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("article_id", sa.Integer(), nullable=True),
        sa.Column("comment_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("timezone('UTC', now())"),
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user.id"],
            name=op.f("fk_notification_user_id_user"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["user.id"],
            name=op.f("fk_notification_actor_id_user"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["article_id"],
            ["article.id"],
            name=op.f("fk_notification_article_id_article"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["comment_id"],
            ["comment.id"],
            name=op.f("fk_notification_comment_id_comment"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification")),
    )
    op.create_index(
        "ix_notification_user_id_created_at",
        "notification",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_notification_user_id_read_at",
        "notification",
        ["user_id", "read_at"],
        unique=False,
    )


def downgrade() -> None:
    """Drop the notification table, indexes and enum type."""
    for index_name in reversed(NOTIFICATION_INDEXES):
        op.drop_index(index_name, table_name="notification")
    op.drop_table("notification")
    postgresql.ENUM(
        *NOTIFICATION_TYPE_VALUES,
        name="notification_type",
        create_type=False,
    ).drop(op.get_bind(), checkfirst=True)
