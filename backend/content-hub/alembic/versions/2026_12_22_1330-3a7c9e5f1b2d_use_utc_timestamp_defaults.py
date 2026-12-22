"""use utc timestamp defaults

Revision ID: 3a7c9e5f1b2d
Revises: 7c4f1a2b9d10
Create Date: 2026-12-22 13:30:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "3a7c9e5f1b2d"
down_revision: Union[str, None] = "7c4f1a2b9d10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TIMESTAMP_COLUMNS = {
    "user": ("created_at",),
    "article": ("created_at", "updated_at"),
    "comment": ("created_at",),
    "like_article": ("created_at",),
    "like_comment": ("created_at",),
}
UTC_NOW = "timezone('UTC', now())"


def upgrade() -> None:
    """Upgrade schema."""
    for table_name, columns in TIMESTAMP_COLUMNS.items():
        for column_name in columns:
            op.alter_column(
                table_name,
                column_name,
                existing_type=sa.DateTime(),
                existing_nullable=False,
                server_default=sa.text(UTC_NOW),
            )


def downgrade() -> None:
    """Downgrade schema."""
    for table_name, columns in TIMESTAMP_COLUMNS.items():
        for column_name in columns:
            op.alter_column(
                table_name,
                column_name,
                existing_type=sa.DateTime(),
                existing_nullable=False,
                server_default=sa.text("now()"),
            )
