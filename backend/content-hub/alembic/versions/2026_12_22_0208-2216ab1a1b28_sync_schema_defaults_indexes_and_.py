"""sync schema defaults indexes and cascades

Revision ID: 2216ab1a1b28
Revises: d692800f8637
Create Date: 2026-12-22 02:08:52.348608

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "2216ab1a1b28"
down_revision: Union[str, None] = "d692800f8637"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ACCOUNT_STATUS_ENUM = sa.Enum("ACTIVE", "DELETED", "BANNED", name="account_status")


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column(
        "user",
        "status",
        existing_type=ACCOUNT_STATUS_ENUM,
        existing_nullable=False,
        server_default=sa.text("'ACTIVE'::account_status"),
    )
    for table_name in ("user", "article"):
        columns = ("created_at", "updated_at") if table_name == "article" else ("created_at",)
        for column_name in columns:
            op.alter_column(
                table_name,
                column_name,
                existing_type=sa.DateTime(),
                existing_nullable=False,
                server_default=sa.text("now()"),
            )


def downgrade() -> None:
    """Downgrade schema."""
    for table_name in ("article", "user"):
        columns = ("updated_at", "created_at") if table_name == "article" else ("created_at",)
        for column_name in columns:
            op.alter_column(
                table_name,
                column_name,
                existing_type=sa.DateTime(),
                existing_nullable=False,
                server_default=None,
            )
    op.alter_column(
        "user",
        "status",
        existing_type=ACCOUNT_STATUS_ENUM,
        existing_nullable=False,
        server_default=None,
    )
