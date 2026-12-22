"""add user token version

Revision ID: 7c4f1a2b9d10
Revises: 2216ab1a1b28
Create Date: 2026-12-22 12:40:05.929975

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "7c4f1a2b9d10"
down_revision: Union[str, None] = "2216ab1a1b28"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "user",
        sa.Column(
            "token_version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("user", "token_version")
